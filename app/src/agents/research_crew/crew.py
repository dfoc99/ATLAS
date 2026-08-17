"""
Multi-Source Research Flow (refactored).

Architecture:

    Topic
      → Planner Agent          (LLM)
      → ResearchPlan
      → Plan Validator         (deterministic)
      → MCP Search Executor    (deterministic, parallel)
      → SearchExecutionReport
      → Retrieval Processor    (deterministic)
      → Analyst Agent          (LLM)
      → Editor Agent           (LLM)
      → Final Report
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Optional

from crewai import Agent, LLM
from crewai.flow.flow import Flow, listen, start

from src.agents.planner import (
    build_planner_prompt,
    create_planner_agent,
    plan_to_research_plan,
)
from src.models.search_models import SearchExecutionConfig
from src.models.state_models import ResearchState, TOPIC
from src.retrieval.processor import RetrievalProcessor
from src.search.executor import MCPSearchExecutor
from src.search.validator import validate_plan
from src.config.config import config
from langfuse import observe

logger = logging.getLogger(__name__)


class MultiSourceResearchFlow(Flow[ResearchState]):
    """CrewAI Flow implementing Planner → Deterministic Search → Analyst → Editor."""

    def __init__(
        self,
        mcp_tools: list[Any],
        llm: Optional[LLM] = None,
        search_config: Optional[SearchExecutionConfig] = None,
        openai_api_key: Optional[str] = None,
    ):
        super().__init__()
        self.mcp_tools = mcp_tools
        self.search_config = search_config or SearchExecutionConfig()

        if llm is not None:
            self.llm = llm
        else:
            self.llm = LLM(
            model="gpt-5-nano",
            timeout=120,
            max_retries=3,
            api_key=openai_api_key,
            )

        self.search_executor = MCPSearchExecutor(
            tools=mcp_tools,
            config=self.search_config,
        )
        self.retrieval_processor = RetrievalProcessor()

    # ------------------------------------------------------------------
    # 1. PLAN
    # ------------------------------------------------------------------

    @start()
    @observe(name="plan_research")
    def plan_research(self):
        """Planner Agent designs the ResearchPlan. No MCP tools."""
        if not self.state.run_id:
            self.state.run_id = str(uuid.uuid4())

        planner = create_planner_agent(self.llm)
        prompt = build_planner_prompt(self.state.topic)

        result = planner.kickoff(prompt)
        plan = plan_to_research_plan(result, topic=self.state.topic)

        # Deterministic validation (may raise PlanValidationError)
        plan = validate_plan(plan, self.search_config)
        self.state.research_plan = plan

        logger.info(
            "Plan ready: %d tasks across families %s",
            len(plan.search_tasks),
            sorted({t.family for t in plan.search_tasks}),
        )
        return "plan_done"

    # ------------------------------------------------------------------
    # 2. EXECUTE SEARCHES (deterministic)
    # ------------------------------------------------------------------

    @listen(plan_research)
    @observe(name="execute_searches")
    def execute_searches(self):
        """Convert ResearchPlan → SearchExecutionReport via MCP adapters."""
        assert self.state.research_plan is not None

        report = self.search_executor.execute_plan(
            plan=self.state.research_plan,
            run_id=self.state.run_id,
        )
        self.state.search_report = report

        logger.info(
            "Search complete: %d executions, %d total results",
            len(report.executions),
            len(report.all_results),
        )
        return "search_done"

    # ------------------------------------------------------------------
    # 3. RETRIEVAL PROCESSING
    # ------------------------------------------------------------------

    @listen(execute_searches)
    @observe(name="process_retrieval")
    def process_retrieval(self):
        """Flatten, dedup, rank → retrieval_results."""
        assert self.state.search_report is not None

        results = self.retrieval_processor.process(
            report=self.state.search_report,
            plan=self.state.research_plan,
        )
        self.state.retrieval_results = results

        logger.info("Retrieval processing produced %d results", len(results))
        return "retrieval_done"

    # ------------------------------------------------------------------
    # 4. ANALYZE
    # ------------------------------------------------------------------

    @listen(process_retrieval)
    @observe(name="analyze")
    def analyze(self):
        """Analyst Agent synthesizes structured evidence into insights."""
        analyst = Agent(
            role="Senior Research Analyst",
            goal="Synthesize multi-source research into coherent, non-redundant insights",
            backstory=(
                "You excel at combining academic, code, community, and industry signals "
                "into a single clear narrative. You highlight agreements, contradictions, "
                "and the strongest evidence. You always distinguish 'no results' from "
                "'search failed'."
            ),
            llm=self.llm,
            verbose=True,
            allow_delegation=False,
        )

        evidence_block = self._format_evidence_for_analyst()
        exec_summary = (
            self.retrieval_processor.summary(self.state.search_report)
            if self.state.search_report
            else "(no search report)"
        )

        prompt = f"""
            Topic: {self.state.topic}

            === Execution Summary ===
            {exec_summary}

            === Structured Evidence ({len(self.state.retrieval_results)} results) ===
            {evidence_block}

            Synthesize the above into a structured analysis:
            1. Key technical advances
            2. Most important open-source projects / frameworks
            3. Practitioner pain points & consensus
            4. Industry / societal implications
            5. Emerging trends & open questions
            6. Notable contradictions between sources
            7. Coverage gaps (families that returned no results or failed)

            Be explicit when evidence is thin or absent for a section.
            """
        result = analyst.kickoff(prompt)
        self.state.analysis = getattr(result, "raw", None) or str(result)
        return self.state.analysis

    # ------------------------------------------------------------------
    # 5. EDIT
    # ------------------------------------------------------------------

    @listen(analyze)
    @observe(name="edit")
    def edit(self):
        """Editor Agent produces the polished final report."""
        editor = Agent(
            role="Technical Editor & Report Writer",
            goal="Produce a polished, well-structured final research report",
            backstory=(
                "You turn dense analysis into clear, scannable reports for technical audiences."
            ),
            llm=self.llm,
            verbose=True,
            allow_delegation=False,
        )

        result = editor.kickoff(
            f"Write a final research report on '{self.state.topic}' based on this analysis:\n\n"
            f"{self.state.analysis}\n\n"
            "Use clear headings, bullet points where helpful, and a short executive summary."
        )
        self.state.report = getattr(result, "raw", None) or str(result)
        return self.state.report

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _format_evidence_for_analyst(self, max_per_family: int = 15) -> str:
        """Compact, provenance-preserving view of retrieval results."""
        if not self.state.retrieval_results:
            return "(no results retrieved)"

        by_family: dict[str, list] = {}
        for r in self.state.retrieval_results:
            by_family.setdefault(r.family or "unknown", []).append(r)

        sections: list[str] = []
        for family, items in sorted(by_family.items()):
            lines = [f"--- {family.upper()} ({len(items)} results) ---"]
            for r in items[:max_per_family]:
                lines.append(
                    f"• [{r.raw_rank or '-'}] {r.title}\n"
                    f"  URL: {r.url}\n"
                    f"  task_id={r.task_id[:8]}… request_id={r.request_id[:8]}…\n"
                    f"  snippet: {(r.snippet or '')[:240]}"
                )
            if len(items) > max_per_family:
                lines.append(f"  … and {len(items) - max_per_family} more")
            sections.append("\n".join(lines))

        return "\n\n".join(sections)