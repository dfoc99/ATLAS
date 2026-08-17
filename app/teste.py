"""
Entry point for the refactored multi-source research flow.

Usage:
    python run_research.py

Requires:
    - MCP server running at http://localhost:8000/mcp
    - OPENAI_API_KEY
    - Langfuse configuration
    - SMTP configuration for sending the final report
"""

from __future__ import annotations

import asyncio
import logging
import os
import smtplib
from email.message import EmailMessage
from typing import Optional

from crewai_tools import MCPServerAdapter
from langfuse import get_client, observe

from src.config.config import config
from src.agents.research_crew.crew import MultiSourceResearchFlow
from src.models.search_models import SearchExecutionConfig
from openinference.instrumentation.crewai import CrewAIInstrumentor

CrewAIInstrumentor().instrument()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

logger = logging.getLogger("run_research")


# ---------------------------------------------------------------------------
# Langfuse
# ---------------------------------------------------------------------------
os.environ["LANGFUSE_PUBLIC_KEY"] = config.get("LANGFUSE_PUBLIC_KEY")
os.environ["LANGFUSE_SECRET_KEY"] = config.get("LANGFUSE_SECRET_KEY")
os.environ["LANGFUSE_BASE_URL"] = config.get("LANGFUSE_BASE_URL")

langfuse = get_client()

if not langfuse.auth_check():
    raise RuntimeError("Langfuse authentication failed")

# ---------------------------------------------------------------------------
# Email configuration
# ---------------------------------------------------------------------------

# SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
# SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
# SMTP_USERNAME = os.getenv("SMTP_USERNAME")
# SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
# RESEARCH_EMAIL_TO = os.getenv("RESEARCH_EMAIL_TO")


# def send_research_email(
#     report: str,
#     topic: Optional[str] = None,
# ) -> None:
#     """
#     Send the final research report by email.
#     """

#     if not SMTP_USERNAME:
#         raise RuntimeError("SMTP_USERNAME is not configured")

#     if not SMTP_PASSWORD:
#         raise RuntimeError("SMTP_PASSWORD is not configured")

#     if not RESEARCH_EMAIL_TO:
#         raise RuntimeError("RESEARCH_EMAIL_TO is not configured")

#     subject = (
#         f"Research Report: {topic}"
#         if topic
#         else "Research Report"
#     )

#     message = EmailMessage()
#     message["From"] = SMTP_USERNAME
#     message["To"] = RESEARCH_EMAIL_TO
#     message["Subject"] = subject

#     message.set_content(report)

#     logger.info(
#         "Sending research report to %s",
#         RESEARCH_EMAIL_TO,
#     )

#     with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=60) as smtp:
#         smtp.ehlo()
#         smtp.starttls()
#         smtp.ehlo()
#         smtp.login(SMTP_USERNAME, SMTP_PASSWORD)
#         smtp.send_message(message)

#     logger.info("Research report email sent successfully")


# ---------------------------------------------------------------------------
# Research flow
# ---------------------------------------------------------------------------

@observe(name="multi-source-research")
def run_multi_source_research(
    topic: Optional[str] = None,
    mcp_url: str = "http://localhost:8000/mcp",
) -> str:
    """
    Execute the multi-source research flow, send the final report by email,
    and return the report.

    The function is instrumented with Langfuse.
    """
    

    # Add useful metadata to the current Langfuse trace.
    langfuse.update_current_span(
        name="multi-source-research",
        input={
            "topic": topic,
            "mcp_url": mcp_url,
        },
        metadata={
            "max_search_tasks": 25,
            "max_results_per_task": 15,
            "max_pages_per_task": 2,
            "max_concurrent_tasks": 6,
        }
    )

    server_params = {
        "url": mcp_url,
        "transport": "streamable-http",
    }

    with MCPServerAdapter(
        server_params,
        connect_timeout=60,
    ) as mcp_tools:

        tool_names = [
            getattr(tool, "name", str(tool))
            for tool in mcp_tools
        ]

        logger.info(
            "Available MCP tools: %s",
            tool_names,
        )

        # Record the MCP tools in the Langfuse trace.
        langfuse.update_current_span(
            metadata={
                "mcp_tools": tool_names,
            },
        )

        flow = MultiSourceResearchFlow(
            mcp_tools=list(mcp_tools),
            openai_api_key=config.get("OPENAI_API_KEY"),
            search_config=SearchExecutionConfig(
                max_search_tasks=25,
                max_results_per_task=15,
                max_pages_per_task=2,
                max_concurrent_tasks=6,
            ),
        )

        if topic:
            flow.state.topic = topic

        logger.info(
            "Starting research%s",
            f" for topic: {topic}" if topic else "",
        )

        # The actual research execution.
        result = flow.kickoff()

        if result is None:
            raise RuntimeError(
                "Research flow returned no result"
            )

        report = str(result)

        logger.info(
            "Research completed. Report length: %d characters",
            len(report),
        )

        # -------------------------------------------------------------------
        # Email the final report
        # -------------------------------------------------------------------

        # send_research_email(
        #     report=report,
        #     topic=topic,
        # )

        # Add the final result to the Langfuse trace.
        #
        # Avoid putting the complete report into metadata if reports can
        # become very large. The output is recorded here for observability.
        langfuse.update_current_span(
            output={
                "report": report,
                "report_length": len(report),
                # "email_sent_to": RESEARCH_EMAIL_TO,
            },
        )

        return report


# ---------------------------------------------------------------------------
# Async compatibility wrapper
# ---------------------------------------------------------------------------

async def run_multi_source_research_async(
    topic: Optional[str] = None,
) -> str:
    """
    Async wrapper for compatibility with the original caller.
    """

    return await asyncio.to_thread(
        run_multi_source_research,
        topic,
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    try:
        report = run_multi_source_research()

        print("\n" + "=" * 72)
        print("FINAL REPORT")
        print("=" * 72)
        print(report)

    except Exception:
        logger.exception(
            "Research execution failed",
        )
        raise

    finally:
        # Make sure pending Langfuse events are transmitted before the
        # Python process terminates.
        langfuse.flush()