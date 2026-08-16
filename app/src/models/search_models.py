"""
Data contracts for the multi-source research pipeline.

These models enforce a clean separation between:
- Agent decisions (ResearchPlan / SearchTask)
- Deterministic execution (SearchRequest → SearchExecutionReport)
- Downstream processing (SearchResult lists)
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator
from src.config.config import config

search_config = config.get("SEARCH_PARAMETERS")
# ---------------------------------------------------------------------------
# SearchTask – produced by the Planner Agent
# ---------------------------------------------------------------------------

class SearchTask(BaseModel):
    """A single unit of work decided by the Planner."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    category_id: str = Field(
        default="general",
        description="Logical grouping of related tasks (e.g. 'theoretical', 'implementation')",
    )
    family: str = Field(
        ...,
        description="Source family the executor should target (arxiv, github, reddit, ...)",
    )
    query: str = Field(..., min_length=1)
    priority: str = Field(
        default="MEDIUM",
        description="HIGH | MEDIUM | LOW – used for ordering and budget allocation",
    )
    information_gain: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Estimated value of the information this task is expected to yield",
    )
    purpose: str = Field(
        default="",
        description="Why this search is needed (helps the Analyst later)",
    )
    expected_information: str = Field(
        default="",
        description="What the Planner hopes to learn from this task",
    )
    freshness_window: str = Field(
        default="1y",
        description="Relative window (e.g. '30d', '1y', '2024-01-01') converted to absolute timestamps by the executor",
    )
    target_source_domains: list[str] = Field(
        default_factory=list,
        description="Optional domain allow-list (e.g. ['arxiv.org'])",
    )

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str) -> str:
        allowed = {"HIGH", "MEDIUM", "LOW"}
        upper = v.upper()
        if upper not in allowed:
            raise ValueError(f"priority must be one of {allowed}, got {v}")
        return upper

    @field_validator("family")
    @classmethod
    def normalize_family(cls, v: str) -> str:
        return v.lower().strip()


# ---------------------------------------------------------------------------
# ResearchPlan – the Planner's sole structured output
# ---------------------------------------------------------------------------

class ResearchPlan(BaseModel):
    """Validated plan handed from the Planner to the Search Executor."""

    topic: str
    search_tasks: list[SearchTask] = Field(default_factory=list)
    # Future extensions (kept optional for Phase 1)
    research_questions: list[str] = Field(default_factory=list)
    planning_reason: str = ""
    constraints: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# SearchRequest – deterministic, absolute representation of a SearchTask
# ---------------------------------------------------------------------------

class SearchRequest(BaseModel):
    """Executable request derived from a SearchTask.

    freshness_window is converted to absolute published_after / published_before
    before this object is created.
    """

    request_id: str = Field(default_factory=lambda: str(uuid4()))
    run_id: str
    task_id: str
    query: str
    family: str
    published_after: Optional[datetime] = None
    published_before: Optional[datetime] = None
    target_source_domains: list[str] = Field(default_factory=list)
    result_limit: int = 20
    page: int = 1


# ---------------------------------------------------------------------------
# SearchResult – normalized provider output
# ---------------------------------------------------------------------------

class SearchResult(BaseModel):
    """Provider-agnostic result. No semantic scores belong here."""

    result_id: str = Field(default_factory=lambda: str(uuid4()))
    run_id: str
    task_id: str
    request_id: str
    query: str
    title: str
    url: str
    snippet: Optional[str] = None
    publisher: Optional[str] = None
    domain: str
    published_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    retrieved_at: datetime = Field(default_factory=datetime.utcnow)
    raw_rank: Optional[int] = None
    # Provenance helpers
    family: str = ""
    canonical_url: str = ""  # filled by technical deduplication


# ---------------------------------------------------------------------------
# Execution status & report
# ---------------------------------------------------------------------------

class SearchExecutionStatus(str, Enum):
    SUCCESS = "SUCCESS"
    NO_RESULTS = "NO_RESULTS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class SearchExecution(BaseModel):
    """Outcome of executing a single SearchRequest (possibly multi-page)."""

    task_id: str
    request_id: str
    family: str
    status: SearchExecutionStatus
    started_at: datetime
    completed_at: datetime
    result_count: int = 0
    results: list[SearchResult] = Field(default_factory=list)
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    pages_fetched: int = 0


class SearchExecutionReport(BaseModel):
    """Contract between Search layer and Retrieval Processing."""

    run_id: str
    executions: list[SearchExecution] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)

    @property
    def all_results(self) -> list[SearchResult]:
        return [r for e in self.executions for r in e.results]

    @property
    def successful_count(self) -> int:
        return sum(1 for e in self.executions if e.status == SearchExecutionStatus.SUCCESS)

    @property
    def failed_count(self) -> int:
        return sum(1 for e in self.executions if e.status == SearchExecutionStatus.FAILED)


# ---------------------------------------------------------------------------
# Execution configuration (policy limits)
# ---------------------------------------------------------------------------

class SearchExecutionConfig(BaseModel):
    """Hard limits that the Planner cannot override."""

    max_search_tasks: int = search_config.get("MAX_SEARCH_TASKS", 30)
    max_results_per_task: int = search_config.get("MAX_RESULTS_PER_TASK", 20)
    max_pages_per_task: int = search_config.get("MAX_PAGES_PER_TASK", 3)
    max_concurrent_tasks: int = search_config.get("MAX_CONCURRENT_TASKS", 6)
    request_timeout_seconds: int = search_config.get("REQUEST_TIMEOUT_SECONDS", 60)
    max_retries: int = search_config.get("MAX_RETRIES", 2)