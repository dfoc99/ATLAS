import asyncio

from fastmcp import Client
from crewai_tools import MCPServerAdapter
from langfuse import get_client

from src.agents.research_crew.flow import MultiSourceResearchFlow
from src.config import config
import os
import resend

os.environ["LANGFUSE_PUBLIC_KEY"] = config.get("LANGFUSE_PUBLIC_KEY")
os.environ["LANGFUSE_SECRET_KEY"] = config.get("LANGFUSE_SECRET_KEY")
os.environ["LANGFUSE_BASE_URL"] = config.get("LANGFUSE_BASE_URL")

resend.api_key = config.get("RESEND_API_KEY")

def send_email(targets: list[str])-> resend.Emails.send:
    params: resend.Emails.SendParams = {
      "from": "onboarding@resend.dev",
      "to": [targets],
      "subject": "Olá",
      "html": "<p>Congrats on sending your <strong>first email</strong>!</p>"
    }
    email = resend.Emails.send(params)
    print(email)
    return "Email sent"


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