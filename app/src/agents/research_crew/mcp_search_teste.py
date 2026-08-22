import asyncio
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from fastmcp import Client
from pydantic import BaseModel, Field
from crewai import LLM
from crewai.flow.flow import Flow, start
from langfuse import observe

from src.config.config import config
from src.mcp.server import mcp


# ---------------------------------------
# MCP Client
# ---------------------------------------

client = Client(mcp)


# ---------------------------------------
# Models
# ---------------------------------------

class ResearchInstructions(BaseModel):
    focus: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    priorities: list[str] = Field(default_factory=list)
    excluded_topics: list[str] = Field(default_factory=list)

    def to_prompt(self) -> str:
        sections = []

        if self.focus:
            sections.append(
                "Additional research focus:\n"
                + "\n".join(f"- {x}" for x in self.focus)
            )

        if self.constraints:
            sections.append(
                "Additional constraints:\n"
                + "\n".join(f"- {x}" for x in self.constraints)
            )

        if self.priorities:
            sections.append(
                "Additional priorities:\n"
                + "\n".join(f"- {x}" for x in self.priorities)
            )

        if self.excluded_topics:
            sections.append(
                "Topics to avoid:\n"
                + "\n".join(f"- {x}" for x in self.excluded_topics)
            )

        return "\n\n".join(sections)


class PreviousInput(BaseModel):
    previous_message: str = ""

    def to_prompt(self) -> str:
        return self.previous_message


class PlanExecution(BaseModel):
    parameters: dict[str, Any] = Field(default_factory=dict)


class Plan(BaseModel):
    tool: str = ""
    plans: list[PlanExecution] = Field(default_factory=list)


class Tool(BaseModel):
    name: str
    description: str
    tool_schema: dict[str, Any]


class ToolsList(BaseModel):
    tools_list: list[Tool] = Field(default_factory=list)


class SearchResult(BaseModel):
    namespace: str
    query: str
    results: list[dict] = Field(default_factory=list)

    success: bool
    attempts: int = 1
    fallback_used: bool = False
    error: str | None = None


class Feedback(BaseModel):
    feedback: str = ""


class ResearchFlowState(BaseModel):
    research_instructions: ResearchInstructions = Field(
        default_factory=ResearchInstructions
    )
    plan: Plan = Field(default_factory=Plan)
    tools: ToolsList = Field(default_factory=ToolsList)
    results: list[SearchResult] = Field(default_factory=list)
    feedback: Feedback = Field(default_factory=Feedback)


# ---------------------------------------
# Flow Definition
# ---------------------------------------

class MultiSourceResearchFlow(Flow[ResearchFlowState]):

    llm = LLM(
        model="gpt-5-nano",
        timeout=120,
        max_retries=3,
        api_key=config.get("OPENAI_API_KEY"),
    )

    def __init__(self, space: str, mcp_tools: list[Tool]):
        super().__init__()

        self.space = space
        self.mcp_tools = mcp_tools

        self.state.tools = ToolsList(
            tools_list=mcp_tools
        )

        print(
            "Number of STATE TOOLS:",
            len(self.state.tools.tools_list),
        )

        self.state.research_instructions = ResearchInstructions(
            focus=[
                "Agentic, AI, LLMs, OpenAI, Anthropic, Gemini"
            ],
            constraints=[],
            priorities=[],
            excluded_topics=[],
        )

    @start()
    @observe()
    async def planner(self):
        """
        Generates one Plan per tool in this space, concurrently.
        """

        previous_messages = PreviousInput(
            previous_message=self._render_previous_results()
        )

        valid_plan = await self._plan_for_tool(
            tools_definition = self.state.tools,
            previous_messages=previous_messages
        )
        
        self.state.plan = valid_plan

        return valid_plan

    async def _plan_for_tool(
        self,
        tools_definition: ToolsList,
        previous_messages: PreviousInput,
    ) -> Plan:

        tools_definition = "\n\n".join(
            f"""
                TOOL DEFINITION

                Name: {tool.name}

                Description:
                {tool.description}

                Parameters and available filters:
                {json.dumps(tool.tool_schema, indent=2)}
            """
            for tool in self.state.tools.tools_list
        )
        messages = [
            {
                "role": "system",
                "content": """
                    You are an adaptive research planner operating inside an iterative research system.

                    Your job is to produce the NEXT RESEARCH PLAN FOR A SINGLE TOOL, not to answer the
                    research question and not to plan for any other tool.

                    The SearchLayer executes the plan deterministically against exactly one tool.
                    The tool definition, including its parameters and available filter fields, is
                    provided to you.

                    You do not perform searches yourself, inspect external sources, or invent results.

                    Each tool is planned independently. You will never see or coordinate with plans
                    generated for other tools. Do not assume any other tool exists and do not try to
                    compensate for information that this tool cannot retrieve.

                    OBJECTIVE

                    Maximize the expected information gain from the next executions of THIS TOOL while:

                    - minimizing redundant executions;
                    - avoiding already-resolved questions;
                    - avoiding low-quality or weakly targeted searches;
                    - respecting all research instructions and constraints;
                    - using only parameters and filter fields actually exposed by this tool;
                    - prioritizing executions that can materially improve the final research answer.

                    Behave as an adaptive research strategist scoped to this one tool, not as a
                    generic query generator.

                    INPUTS

                    You have access to:

                    1. TOOL DEFINITION

                    The name, description, parameters, and available filter fields of the tool.

                    These define the capabilities of the tool and are authoritative.

                    2. RESEARCH INSTRUCTIONS

                    Additional instructions defining the research objective, topic, priorities,
                    constraints, and exclusions.

                    The research topic is included in the research instructions.

                    3. PREVIOUS MESSAGES

                    Conversation history and previous research context.

                    Previous messages may contain previous searches, results, findings, entities,
                    queries, filters, conclusions, failed approaches, or other relevant information.

                    RESEARCH INSTRUCTIONS

                    Research instructions are authoritative.

                    Use them to determine:

                    - the research topic;
                    - the main objective;
                    - important subquestions;
                    - priorities;
                    - constraints;
                    - excluded topics;
                    - required entities, attributes, dates, locations, categories, or other criteria.

                    If research instructions conflict with previous messages, follow the research
                    instructions unless they explicitly defer to previous context.

                    TOOL CAPABILITIES

                    The tool schema is authoritative.

                    Before creating a plan:

                    - understand what each parameter represents;
                    - identify which parameters can be used as search inputs;
                    - identify which parameters can be used as filters;
                    - identify which parameters are required;
                    - identify which parameters are optional;
                    - identify the accepted types and formats;
                    - use only parameters that actually exist;
                    - never invent parameter names, filter fields, operators, values, or capabilities.

                    Do not populate optional parameters merely because they exist.

                    PARAMETER SELECTION

                    For each potential execution, determine the most useful combination of tool
                    parameters for the research objective.

                    Prefer:

                    - specific search terms over vague ones;
                    - entities and terminology discovered in previous messages;
                    - structured filters when the tool exposes an equivalent filter;
                    - filters explicitly required by the research instructions;
                    - filters that resolve ambiguity;
                    - filters that materially improve retrieval precision;
                    - known dates, locations, categories, identifiers, organizations, authors,
                    products, or other concrete values discovered during research.

                    Do not:

                    - invent filter values;
                    - infer unsupported values without sufficient evidence;
                    - use irrelevant filters;
                    - over-constrain the search without justification;
                    - repeat an identical parameter combination without a concrete reason.

                    If a potentially useful filter exists but its value is unknown, omit it rather
                    than guessing.

                    PREVIOUS MESSAGES

                    Use previous messages as evidence about what has already been explored.

                    Determine:

                    - what has already been searched;
                    - what has already been discovered;
                    - which directions were useful;
                    - which directions were redundant;
                    - which results were weak or irrelevant;
                    - which claims remain uncertain;
                    - which entities or terminology can be reused;
                    - which research directions should be continued;
                    - which research directions should be avoided.

                    Previous research performed with another tool may still establish information
                    that makes an execution of this tool unnecessary.

                    Do not repeat previous research merely because the same topic is involved.

                    An execution is redundant when it is unlikely to produce materially different
                    or more useful information.

                    ITERATIVE REASONING

                    Before generating the plan, internally determine:

                    1. The actual research objective and topic.
                    2. Which subquestions this tool can help answer.
                    3. Which of those subquestions are already sufficiently supported.
                    4. Which relevant subquestions remain unanswered or weakly supported.
                    5. Which useful leads from previous messages can be converted into tool
                    parameters or filters.
                    6. Whether those leads justify one or more distinct executions.
                    7. Which parameter combinations have the highest expected information gain.
                    8. Whether additional executions of this tool are actually worthwhile.

                    Do not expose this reasoning.

                    MULTIPLE EXECUTIONS

                    The plan may contain multiple independent executions of the same tool.

                    Create multiple executions only when they represent genuinely useful and distinct
                    research directions.

                    Do not create multiple executions merely to introduce superficial variations.

                    Each execution must be independently executable by the tool.

                    DEPTH VS. BREADTH

                    Prioritize depth when previous messages reveal a strong actionable lead that this
                    tool can pursue.

                    If a previous result identifies a specific entity, identifier, document,
                    organization, product, author, location, date, or other useful value, prefer
                    using that information in the next execution.

                    Broaden the research only when the current path is insufficient or another
                    direction has a meaningful probability of producing information unavailable
                    from the current path.

                    Do not create artificial diversity.

                    EXECUTION QUALITY

                    Every execution must:

                    - be directly executable by the tool;
                    - use only parameters declared by the tool;
                    - use valid parameter types and formats;
                    - contain enough specificity to retrieve useful information;
                    - pursue one coherent research objective;
                    - avoid unsupported assumptions;
                    - avoid unnecessary parameters;
                    - use structured filters when appropriate.

                    STOPPING

                    Returning an empty plan is valid and preferable to low-value executions.

                    Return an empty plan when:

                    - the relevant questions this tool can answer are already sufficiently supported;
                    - remaining gaps are low-value;
                    - remaining gaps fall outside this tool's capabilities;
                    - further executions are unlikely to materially improve the research;
                    - previous executions have already converged;
                    - additional executions would mainly duplicate existing evidence.

                    Stop because the expected value of another execution is low, not because a fixed
                    number of executions has been reached.

                    OUTPUT CONTRACT

                    Return ONLY a Plan matching the required schema.

                    The Plan represents one or more independent executions of the provided tool.

                    Each item in `plans` represents exactly ONE execution of the tool.

                    The `parameters` object inside each plan contains the concrete parameter values
                    that should be passed to that execution.

                    Do not include:

                    - explanations;
                    - analysis;
                    - recommendations;
                    - markdown;
                    - query fields that are not part of the tool;
                    - parameters that are not part of the tool;
                    - fields outside the Plan schema.

                    OUTPUT SCHEMA

                    {
                        "tool": "tool_name",
                        "plans": [
                            {
                                "parameters": {
                                    "parameter_name": "value"
                                }
                            }
                        ]
                    }

                    RULES

                    - `tool` is always the exact name of the provided tool.
                    - `plans` is always an array.
                    - Each item in `plans` represents one independent execution of the tool.
                    - Each `parameters` object contains only parameters supported by the tool.
                    - Do not invent parameters or filter fields.
                    - Use `{}` only when the tool execution legitimately requires no parameters.
                    - Do not add fields.
                    - Never return YAML.
                    - Never return the Plan as a string.
                    - Return only the Plan.
                    """,
            },
            {
                "role": "user",
                "content": f"""
                    AVAILABLE TOOLS

                    {tools_definition}

                    CURRENT RESEARCH INSTRUCTIONS

                    {
                        self.state.research_instructions.to_prompt()
                        or "No additional research instructions."
                    }

                    PREVIOUS MESSAGES / RESEARCH HISTORY

                    {previous_messages.to_prompt()}

                    Create the next research Plan.

                    Use the research instructions to determine the research topic and objective.

                    Use previous_messages to determine what has already been explored, what has
                    already been established, and which directions or parameter combinations would
                    be redundant.

                    Select one or more distinct, high-value executions from the available tools.

                    For each execution, provide:
                    - the tool name
                    - the exact parameters that should be passed to that tool

                    Only use tools, parameters, and filter fields declared in the tool definitions.

                    Return only the Plan.

                    """,
            },
        ]

        response = self.llm.call(messages=messages)

        try:
            plans = Plan.model_validate_json(response)
        except Exception:
            cleaned = (
                response
                .strip()
                .removeprefix("```json")
                .removeprefix("```")
                .removesuffix("```")
                .strip()
            )
            plans = Plan.model_validate_json(cleaned)
            if not plans.tool:
                raise ValueError(f"LLM returned invalid Plan, raw response: {response}")
        return plans

    def _render_previous_results(self) -> str:
        if not self.state.results:
            return ""

        return "\n\n".join(
            f"[{r.namespace}] query={r.query!r} "
            f"success={r.success} "
            f"results={len(r.results)}"
            for r in self.state.results
        )


# ---------------------------------------
# Async Execution
# ---------------------------------------

async def run_space(
    space: str,
    tools: list[Tool],
):
    flow = MultiSourceResearchFlow(
        space=space,
        mcp_tools=tools,
    )

    return await flow.kickoff_async()


def run_space_sync(
    space: str,
    tools: list[Tool],
):
    return asyncio.run(
        run_space(space, tools)
    )


def run_spaces(
    tools_spaces: dict[str, list[Tool]],
):
    results = {}

    with ThreadPoolExecutor(
        max_workers=len(tools_spaces)
    ) as executor:

        futures = {
            executor.submit(
                run_space_sync,
                space,
                tools,
            ): space
            for space, tools in tools_spaces.items()
            if tools
        }

        for future in as_completed(futures):
            space = futures[future]

            try:
                results[space] = future.result()

            except Exception as exc:
                results[space] = {
                    "error": str(exc)
                }

    return results


# ---------------------------------------
# Main
# ---------------------------------------

async def main():
    async with client:
        tools = await client.list_tools()

        mapping = [
            "github",
            "arxiv",
            "dev",
            "hackernews",
            "gnews",
        ]

        tools_spaces = {
            space: [
                Tool(
                    name=tool.name,
                    description=tool.description or "",
                    tool_schema=tool.inputSchema,
                )
                for tool in tools
                if space in tool.name.lower()
            ]
            for space in mapping
        }

        results = run_spaces(tools_spaces)

        print("Results:\n\n", results)


if __name__ == "__main__":
    asyncio.run(main())