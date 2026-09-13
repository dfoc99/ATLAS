from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.models.state_models import ResearchInstructions


RunStatus = Literal["queued", "running", "completed", "failed"]


class IngestionRunRequest(BaseModel):
    tool_names: list[str] | None = Field(
        default=None,
        description="MCP tools to use. When omitted, all discovered tools are used.",
    )
    instructions: ResearchInstructions = Field(default_factory=ResearchInstructions)


class ToolInfo(BaseModel):
    name: str
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=dict)


class IngestionRunSummary(BaseModel):
    run_id: str
    status: RunStatus
    tool_names: list[str] = Field(default_factory=list)
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    result_count: int = 0
    output_dir: str | None = None


class IngestionRunResults(BaseModel):
    run_id: str
    status: RunStatus
    results: list[dict[str, Any]] = Field(default_factory=list)
