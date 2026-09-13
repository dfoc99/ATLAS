import json
from functools import lru_cache

from crewai import LLM
from crewai.flow.flow import Flow, start, listen
from langfuse import observe
import logging
import yaml
from src.logger import setup_logger
from src.config.config import config
from src.search.filter_registry import FilterEngineRegistry
from src.search.executor import MCPExecutor
from src.models.state_models import (
    ResearchFlowState,
    ResearchInstructions,
    Tool,
    ToolsList,
    ListPlans,
    PreviousInput
)
from src.config.config import config

setup_logger(default_level=logging.DEBUG)
logger = logging.getLogger(__name__)


prompts_path = config.get("PROMPTS_PATH")
@lru_cache
def _load_prompts() -> dict:
    with open(prompts_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)
    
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

    def __init__(
            self,
            space: str,
            mcp_tools: list[Tool],
            research_instructions: ResearchInstructions,
            mcp_url: str = "http://127.0.0.1:8000/mcp",
            output_dir=None,
            pdf_dir=None,
        ):
        super().__init__()

        self.space = space
        self.mcp_executor = MCPExecutor(mcp_url=mcp_url, output_dir=output_dir)
        self.output_dir = output_dir
        self.pdf_dir = pdf_dir
        self.mcp_tools = mcp_tools

        self.state.tools = ToolsList(
            tools_list=mcp_tools
        )

        logger.info(f"Number of STATE TOOLS: {len(self.state.tools)}")
        self.state.research_instructions = research_instructions

    @start()
    @observe()
    async def planner(self):
        """
        Generates one Plan per tool in this space, concurrently.
        """

        previous_messages = PreviousInput(
            previous_message=self._render_previous_results()
        )

        valid_plans = await self._plan_for_tool(
            list_tools = self.state.tools,
            previous_messages=previous_messages
        )
        
        self.state.list_plans = valid_plans
        return valid_plans

    @observe()
    async def _plan_for_tool(
            self,
            list_tools: ToolsList,
            previous_messages: PreviousInput,
        ) -> ListPlans:

        tools = "\n\n".join(
            f"""
                TOOL DEFINITION

                Name: {tool.name}

                Description:
                {tool.description}

                Parameters and available filters:
                {json.dumps(tool.tool_schema, indent=2)}
            """
            for tool in list_tools.tools_list
        )

        research_instructions = (
            self.state.research_instructions.to_prompt()
            or "No additional research instructions."
        )

        prompts = _load_prompts()["plan_for_tool"]
        messages = [
            {"role": "system", "content": prompts["system"]},
            {
                "role": "user",
                "content": prompts["user"].format(
                    tools=tools,
                    research_instructions=research_instructions,
                    previous_messages=previous_messages.to_prompt(),
                ),
            },
        ]
        response = self.llm.call(messages=messages)
        
        try:
            plans = ListPlans.model_validate_json(response)
        except Exception:
            cleaned = (
                response
                .strip()
                .removeprefix("```json")
                .removeprefix("```")
                .removesuffix("```")
                .strip()
            )

            plans = ListPlans.model_validate_json(cleaned)

        if not plans.plans:
            raise ValueError(
                f"LLM returned no plans, raw response: {response}"
            )
        return plans
 
    @listen(planner)
    @observe()
    async def search_layer(self):
        logger.info("=== SEARCH LAYER ===")
        logger.info(f"state.list_plans: {self.state.list_plans!r}")
        await self.mcp_executor.execute_search_for_all_tools(self.state.list_plans)
        logger.info("Done")
        
    @listen(search_layer)
    @observe()
    async def filtering_layer(self):
        logger.info("=== FILTER LAYER ===")
        FilterEngineRegistry(
            knowledge_dir=self.output_dir,
            pdf_dir=self.pdf_dir,
        ).execution_all()


    def _render_previous_results(self) -> str:
        if not self.state.results:
            return ""

        return "\n\n".join(
            f"[{r.namespace}] query={r.query!r} "
            f"success={r.success} "
            f"results={len(r.results)}"
            for r in self.state.results
        )