"""Flow state for the multi-source research pipeline."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from src.models.search_models import ResearchPlan, SearchExecutionReport, SearchResult

TOPIC = "Agentic Frameworks, Agents, LLMs, Generative AI"


class ResearchState(BaseModel):
    topic: str = TOPIC

    # Planning
    research_plan: Optional[ResearchPlan] = None

    # Deterministic search layer
    search_report: Optional[SearchExecutionReport] = None

    # Retrieval processing output
    retrieval_results: list[SearchResult] = Field(default_factory=list)

    # Downstream agent outputs
    analysis: str = ""
    report: str = ""

    # Observability
    run_id: str = ""