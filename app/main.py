
import asyncio
from fastmcp import Client
from typing import Dict, List
from pydantic import BaseModel, Field
from crewai import Agent, LLM
from crewai.flow.flow import Flow, listen, start, and_
from crewai_tools import MCPServerAdapter
from app.src.agents.research_crew.flow import MultiSourceResearchFlow
from app.src.config import config
from pathlib import Path

def find_project_root(start: Path) -> Path:
    """Walk up from *start* until a directory containing pyproject.toml is found."""
    for parent in start.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    raise FileNotFoundError("Could not locate project root (no pyproject.toml found).")


PROJECT_ROOT = find_project_root(Path(__file__).resolve())

async def run_multi_source_research():
    server_params = {
        "url": "http://localhost:8000/mcp",
        "transport": "streamable-http",
    }

    with MCPServerAdapter(server_params, connect_timeout=60) as mcp_tools:
        print("Available tools:", [t.name for t in mcp_tools])

        flow = MultiSourceResearchFlow(mcp_tools=list(mcp_tools))
        result = flow.kickoff()
        return result

if __name__ == "__main__":
    asyncio.run(run_multi_source_research())