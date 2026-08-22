import asyncio
from typing import Dict
from pydantic import BaseModel, Field
from crewai import Agent, LLM
from crewai.flow.flow import Flow, listen, start
from src.config.config import config
from langfuse import observe
import json
from typing import Any

# ---------- State ----------
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ResearchInstructions:
    """
    Additional instructions supplied independently from the planner's
    base system prompt.
    """
    focus: list[str] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    priorities: list[str] = field(default_factory=list)
    excluded_topics: list[str] = field(default_factory=list)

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


class PlanExecution(BaseModel):
    parameters: dict[str, Any] = Field(default_factory=dict)
    
class Plan(BaseModel):
    tool: str
    plans: list[PlanExecution] = Field(default_factory=list)

    
class ToolsRegistry(BaseModel):
    available_tools: dict[str, list[str]] = Field(default_factory=dict)

class Tool(BaseModel):
    name: str
    description: str
    schema: dict[str, Any]

class NameSpaceTool(BaseModel):
    namespace: str
    tools: list[Tool]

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
    research_instructions: ResearchInstructions = Field(default_factory=ResearchInstructions)
    plan: Plan = Field(default_factory=Plan)
    tools: ToolsRegistry = Field(default_factory=ToolsRegistry)
    results: list[SearchResult] = Field(default_factory=list)
    feedback: Feedback = Field(default_factory=Feedback)
    
import sys

# ---------- Flow ----------

class MultiSourceResearchFlow(Flow[ResearchFlowState]):

    llm = LLM(
        model="gpt-5-nano",
        timeout=120,
        max_retries=3,
        api_key=config.get("OPENAI_API_KEY"),
    )

    def __init__(self, mcp_tools: list):
        super().__init__()

        self.mcp_tools = mcp_tools
        self.tools_by_ns = self._group_tools(mcp_tools)

        self.state.tools = ToolsRegistry(
            available_tools={
                namespace: [tool.name for tool in tools]
                for namespace, tools in self.tools_by_ns.items()
                if tools
            }
        )
        
        print("STATE.TOOLS: \n\n\n",self.state.tools)
        sys.exit(1)
        
        self.state.research_instructions = ResearchInstructions(
            focus=["Agentic, AI, LLMs, OpenAI, Anthropic, Gemini"],
            constraints=[],
            priorities=[],
            excluded_topics=[]
        )

    def _group_tools(self, tools: list) -> Dict[str, list]:
        groups = {
            "arxiv": [],
            "github": [],
            "hackernews": [],
            "gnews": [],
            "dev": [],
        }
        for tool in tools:
            name = tool.name.lower()
            for namespace in groups:
                if name.startswith(f"{namespace}_") or namespace in name:
                    groups[namespace].append(tool)
                    break
        return groups
        
    def planner(
        self,
        tool: Tool,
        previous_messages: PreviousInput,
        research_instructions: ResearchInstructions,
        llm: LLM,
    ) -> Plan:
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

            For example, separate executions may be appropriate when:

            - different known entities need to be investigated;
            - different filter combinations answer different subquestions;
            - one execution investigates a primary lead and another investigates a meaningful
            alternative;
            - different date, location, category, or other structured constraints are
            necessary to answer distinct parts of the research objective.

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

            Return exactly:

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
            TOOL DEFINITION

            Name: {tool.name}

            Description:
            {tool.description}

            Parameters and available filters:
            {tool.parameters_to_prompt()}

            CURRENT RESEARCH INSTRUCTIONS

            {research_instructions.to_prompt() or "No additional research instructions."}

            PREVIOUS MESSAGES / RESEARCH HISTORY

            {previous_messages}

            Create the next research Plan for the "{tool.name}" tool only.

            Use the research instructions to determine the research topic and objective.

            Use previous_messages to determine what has already been explored, what has
            already been established, and which directions or parameter combinations would
            be redundant.

            Select one or more distinct, high-value executions of this tool.

            For each execution, provide the exact parameters that should be passed to the
            tool.

            Only use parameters and filter fields declared in the tool definition above.

            Return only the Plan.
            """,
            },
        ]
        response = llm.call(messages=messages, response_format={"type": "json_object"})
        plan = Plan.model_validate_json(response)
        return plan
        
    def evaluator(
        self,
        plan: Plan,
        results: list[SearchResult],
        llm: LLM,
    ) -> Feedback:
        
        system_prompt = """
        You are a Search Plan Evaluator. Evaluate whether the executed search plan produced enough reliable, relevant evidence to answer the original research goal.
        You do NOT search, execute tools, or redesign the plan. You only assess the plan/results and provide concrete feedback for the next iteration.

        ## Inputs
        - Original research goal / user intent
        - Executed plan: queries, parameters, tools
        - Results returned by each query

        ## Evaluate
        1. Coverage: fully, partially, or not answered?
        2. Relevance: useful evidence vs noise?
        3. Evidence quality: sufficiently direct, authoritative, current, or otherwise appropriate?
        4. Query quality: too broad/narrow, malformed, or wrong tool/parameters?
        5. Redundancy: overlapping results that add no meaningful coverage?
        6. Gaps: which explicit or clearly implied parts of the goal remain unanswered?

        ## Rules
        - Judge the evidence against the original goal, not against an ideal search strategy.
        - Base conclusions ONLY on the supplied plan and results. Do not invent facts or requirements.
        - Do not introduce research dimensions that are merely related to the topic; only explicit or clearly implied sub-questions count as required.
        - `sufficient=true` only when the evidence as returned is enough to answer every meaningful part of the goal without further searching.
        - Do not mark a plan insufficient merely because its queries were imperfect if the results nevertheless provide complete, adequate evidence.
        - Do not mark it sufficient merely because the queries were well designed if important evidence is missing.
        - A zero-result query does not prove that something does not exist. Treat it as a failed search unless the supplied evidence or tool semantics justify non-existence.
        - If a query failed or was incomplete, recommend the smallest concrete retry likely to resolve the gap. Do not retry successful queries or redesign successful parts of the plan.
        - Do not recommend abandoning an angle solely because it returned zero/irrelevant results unless the evidence clearly shows the angle/source/tool cannot work.
        - Treat queries as redundant only when they provide substantially overlapping evidence without adding coverage, confidence, or useful source diversity.
        - Explicitly identify strong successful query/tool patterns worth repeating.
        - Keep `reasoning` concise: 2–4 sentences, no filler.

        ## Score
        `score` = how completely and reliably the supplied evidence answers the goal:
        - 0.90–1.00: complete
        - 0.70–0.89: essentially complete, minor gap
        - 0.40–0.69: partially answered, important gap
        - 0.10–0.39: little useful coverage
        - 0.00–0.09: no meaningful coverage

        Normally, `sufficient=true` implies `score >= 0.90`; `sufficient=false` implies `score < 0.90`.

        ## Output
        Return ONLY valid JSON matching this schema:
        {
        "sufficient": bool,
        "score": float,
        "reasoning": str,
        "gaps": [str],
        "retry_queries": [
            {"query": str, "tool": str, "why": str}
        ],
        "avoid_patterns": [
            {"pattern": str, "why": str}
        ],
        "keep_patterns": [str]
        }

        `gaps` must contain specific unanswered sub-questions.
        `retry_queries` must be directly actionable and target only identified gaps.
        `avoid_patterns` must describe concrete failed patterns, not generic advice.
        `keep_patterns` must identify successful query/tool patterns worth reusing.
        """

        messages = [
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content": f"""
                Executed plan:
                {plan.model_dump_json(indent=2)}

                Search results:
                {json.dumps(
                    [r.model_dump() for r in results],
                    indent=2,
                    ensure_ascii=False,
                )}

                Evaluate the executed plan and its combined search results according
                to the rules above.

                Return only the JSON object.
                """,
            },
        ]

        response = llm.call(messages=messages)

        return Feedback(**json.loads(response))
    
    # ------------------------------------------------------
    # Triggers 
    # ------------------------------------------------------
    @start()
    @observe(name="plan_research")
    def research_planner(self) -> Plan:
        plan = self.planner(previous_messages="",research_instructions=self.state.research_instructions, llm=self.llm)
        print("PLAN: \n\n", plan)
        self.state.plan = plan

        return plan

    @listen(research_planner)
    @observe(name="search_layer")
    async def search_layer(self) -> list[SearchResult]:
        plan = self.state.plan
        tasks = [
            self._search_namespace(namespace)
            for namespace in plan.namespaces
        ]
        print("tasks: \n\n", tasks)
        namespace_results = await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )
        print("namespace_results: \n\n",namespace_results)
        results = []

        for namespace, result in zip(plan.namespaces, namespace_results):
            if isinstance(result, Exception):
                results.append(
                    SearchResult(
                        namespace=namespace,
                        query="",
                        success=False,
                        error=str(result),
                    )
                )
                continue
            results.extend(result)
        print("RESULTS: \n\n",results)
        self.state.results = results
        return results
    
    # @listen(search_layer)
    # @observe(name="plan_evaluator")
    # def plan_evaluator(self):
    #     feedback = self.evaluator(
    #         plan=self.state.plan,
    #         results=self.state.results,
    #         llm=self.llm,
    #     )        
    #     self.state.feedback = feedback
    #     print("State Feedback: \n\n",self.state.feedback)
    #     return feedback

    # async def _search_query(
    #     self,
    #     namespace: str,
    #     query: Query,
    #     tools: list,
    # ) -> SearchResult:
    #     candidates = [query.text, *query.fallbacks]
    #     for index, candidate in enumerate(candidates):
    #         try:
    #             result = await self._execute_query(
    #                 namespace=namespace,
    #                 query=candidate,
    #                 tools=tools,
    #             )
    #             if result:
    #                 return SearchResult(
    #                     namespace=namespace,
    #                     query=candidate,
    #                     results=result,
    #                     success=True,
    #                     attempts=index + 1,
    #                     fallback_used=index > 0,
    #                 )
    #         except Exception as exc:
    #             if index == len(candidates) - 1:
    #                 return SearchResult(
    #                     namespace=namespace,
    #                     query=candidate,
    #                     success=False,
    #                     attempts=index + 1,
    #                     fallback_used=index > 0,
    #                     error=str(exc),
    #                 )
    #     return SearchResult(
    #         namespace=namespace,
    #         query=query.text,
    #         success=False,
    #         attempts=len(candidates),
    #         fallback_used=len(candidates) > 1,
    #     )
    # async def _execute_query(
    #     self,
    #     namespace: str,
    #     query: str,
    #     tools: list,
    # ) -> list[dict]:
    #     tool = self._select_tool(namespace, tools)
    #     result = await tool.run(query)
    #     return result or []
    
    # def _select_tool(self, namespace: str, tools: list):
    #     return tools[0]

    # async def _search_namespace(
    #             self,
    #             namespace: str,
    #         ) -> list[SearchResult]:

    #             plan = self.state.plan
    #             tools = self.tools_by_ns.get(namespace, [])

    #             if not tools:
    #                 return []

    #             budget = plan.budget.get(namespace)
    #             queries = plan.queries

    #             if budget is not None:
    #                 queries = queries[:budget]

    #             tasks = [
    #                 self._search_query(
    #                     namespace=namespace,
    #                     query=query,
    #                     tools=tools,
    #                 )
    #                 for query in queries
    #             ]

    #             results = await asyncio.gather(
    #                 *tasks,
    #                 return_exceptions=True,
    #             )

    #             return [
    #                 result
    #                 for result in results
    #                 if isinstance(result, SearchResult)
    #             ]
   

async def main(mcp_tools: list):
        flow = MultiSourceResearchFlow(mcp_tools=mcp_tools)

        result = await flow.kickoff_async()

        return result
        

if __name__ == "__main__":
    asyncio.run(main(mcp_tools=[]))