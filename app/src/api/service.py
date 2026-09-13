import asyncio
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastmcp import Client

from src.agents.research_crew.flow import MultiSourceResearchFlow
from src.config.config import config, get_knowledge_path, get_pdfs_path
from src.models.state_models import ResearchInstructions, Tool

from .models import IngestionRunResults, IngestionRunSummary, ToolInfo


class IngestionRun:
    def __init__(self, run_id: str, tool_names: list[str], output_dir: Path):
        now = datetime.now(timezone.utc)
        self.summary = IngestionRunSummary(
            run_id=run_id,
            status="queued",
            tool_names=tool_names,
            created_at=now,
            output_dir=str(output_dir),
        )
        self.results: list[dict] = []
        self.task: asyncio.Task | None = None


class IngestionService:
    def __init__(self):
        self.mcp_url = config.get("MCP_URL", "http://127.0.0.1:8000/mcp")
        self.runs: dict[str, IngestionRun] = {}
        self._tools: list[ToolInfo] = []

    async def discover_tools(self) -> list[ToolInfo]:
        async with Client(self.mcp_url) as client:
            tools = await client.list_tools()

        self._tools = [
            ToolInfo(
                name=tool.name,
                description=tool.description or "",
                input_schema=tool.inputSchema or {},
            )
            for tool in tools
        ]
        return self._tools

    async def create_run(
        self,
        requested_tools: list[str] | None,
        instructions: ResearchInstructions,
    ) -> IngestionRunSummary:
        tools = await self.discover_tools()
        available = {tool.name.lower(): tool for tool in tools}

        if requested_tools is None:
            selected = tools
        else:
            unknown = [name for name in requested_tools if name.lower() not in available]
            if unknown:
                raise ValueError(f"Unknown MCP tools: {', '.join(unknown)}")
            selected = [available[name.lower()] for name in requested_tools]

        if not selected:
            raise ValueError("No MCP tools are available for ingestion")

        run_id = uuid4().hex
        output_root = get_knowledge_path()
        pdf_root = get_pdfs_path()
        output_dir = output_root / "runs" / run_id
        pdf_dir = pdf_root / "runs" / run_id
        output_dir.mkdir(parents=True, exist_ok=True)
        pdf_dir.mkdir(parents=True, exist_ok=True)

        run = IngestionRun(run_id, [tool.name for tool in selected], output_dir)
        self.runs[run_id] = run
        run.task = asyncio.create_task(
            self._execute_run(run, selected, instructions, output_dir, pdf_dir)
        )
        return run.summary

    async def _execute_run(
        self,
        run: IngestionRun,
        tools: list[ToolInfo],
        instructions: ResearchInstructions,
        output_dir: Path,
        pdf_dir: Path,
    ) -> None:
        run.summary.status = "running"
        run.summary.started_at = datetime.now(timezone.utc)
        try:
            flow = MultiSourceResearchFlow(
                space="all",
                mcp_tools=[
                    Tool(
                        name=tool.name,
                        description=tool.description,
                        tool_schema=tool.input_schema,
                    )
                    for tool in tools
                ],
                research_instructions=instructions,
                mcp_url=self.mcp_url,
                output_dir=output_dir,
                pdf_dir=pdf_dir,
            )
            await flow.kickoff_async()
            run.results = flow.mcp_executor.results
            run.summary.result_count = len(run.results)
            run.summary.status = "completed"
        except Exception as exc:
            run.summary.status = "failed"
            run.summary.error = str(exc)
        finally:
            run.summary.finished_at = datetime.now(timezone.utc)

    def get_run(self, run_id: str) -> IngestionRun:
        try:
            return self.runs[run_id]
        except KeyError:
            raise KeyError(f"Ingestion run not found: {run_id}") from None

    def get_results(self, run_id: str) -> IngestionRunResults:
        run = self.get_run(run_id)
        return IngestionRunResults(
            run_id=run_id,
            status=run.summary.status,
            results=run.results,
        )
