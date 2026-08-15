import asyncio

from fastmcp import Client
from crewai_tools import MCPServerAdapter
from langfuse import get_client

from app.src.agents.research_crew.flow import MultiSourceResearchFlow
from app.src.config import config
import os

os.environ["LANGFUSE_PUBLIC_KEY"] = config.get("LANGFUSE_PUBLIC_KEY")
os.environ["LANGFUSE_SECRET_KEY"] = config.get("LANGFUSE_SECRET_KEY")
os.environ["LANGFUSE_BASE_URL"] = "http://localhost:3000"

langfuse = get_client()


async def run_multi_source_research():
    trace = langfuse.start_span(
        name="multi-source-research"
    )

    try:
        server_params = {
            "url": "http://localhost:8000/mcp",
            "transport": "streamable-http",
        }

        with MCPServerAdapter(
            server_params,
            connect_timeout=60,
        ) as mcp_tools:

            print(
                "Available tools:",
                [tool.name for tool in mcp_tools],
            )

            flow = MultiSourceResearchFlow(
                mcp_tools=list(mcp_tools)
            )

            result = flow.kickoff()

            trace.update(
                output=result,
            )

            return result

    except Exception as exc:
        trace.update(
            level="ERROR",
            status_message=str(exc),
        )
        raise

    finally:
        trace.end()
        langfuse.flush()


if __name__ == "__main__":
    asyncio.run(run_multi_source_research())