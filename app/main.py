
# # ---------------------------------------
# # Async Execution
# # ---------------------------------------
import asyncio
from pprint import pprint
from src.agents.research_crew.flow import MultiSourceResearchFlow
from src.models.state_models import Tool, ResearchInstructions
import logging
from src.logger import setup_logger
from fastmcp import Client
import os

setup_logger(default_level=logging.DEBUG)
logger = logging.getLogger(__name__)

project_root = os.getcwd()
print("Project Root: ", project_root)

# ---------------------------------------
# MCP Client
# ---------------------------------------

mcp_client = Client("http://127.0.0.1:8000/mcp")

async def run_space(
        space: str,
        tools: list[Tool],
        research_instructions: ResearchInstructions,
    )-> tuple[str,dict]:
    
    flow = MultiSourceResearchFlow(
        space=space,
        mcp_tools=tools,
        research_instructions=research_instructions,

    )
    try:
        result = await flow.kickoff_async()
        return space, result
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise
        # return space, {"error": str(exc)}

async def run_spaces(
        tools_spaces: dict[str, list[Tool]],
        research_instructions: dict[str, ResearchInstructions],
    ) -> dict:

    tasks = [
        run_space(
            space=space,
            tools=tools,
            research_instructions=research_instructions.get(
                space,
                ResearchInstructions(),
            ),
        )
        for space, tools in tools_spaces.items()
        if tools
    ]

    results = await asyncio.gather(*tasks)
    return dict(results)

# ---------------------------------------
# Main
# ---------------------------------------

async def main():
    async with mcp_client:
        tools = await mcp_client.list_tools()

        mapping = [
            # "arxiv",
            # "github",
            # "dev",
            # "hackernews",
            # "gnews",
            # "openalex",
            "scholar"
        ]

        research_instructions = {
            "scholar":ResearchInstructions(
                            focus=[
                                "Agentic AI",
                                "LLMs",
                                "AI agents",
                                "LLM reasoning",
                                "Tool use in AI",
                            ],
                            constraints=[
                                "Focus on recent research",
                            ],
                            priorities=[
                                "Prefer primary research",
                                "Prefer highly relevant papers",
                            ],
                            excluded_topics=[],
                        ),
            "openalex":ResearchInstructions(
                focus=[
                    "Agentic AI",
                    "LLMs",
                    "AI agents",
                    "LLM reasoning",
                    "Tool use in AI",
                ],
                constraints=[
                    "Focus on recent research",
                ],
                priorities=[
                    "Prefer primary research",
                    "Prefer highly relevant papers",
                ],
                excluded_topics=[],
            ),
            "arxiv": ResearchInstructions(
                focus=[
                    "Agentic AI",
                    "LLMs",
                    "AI agents",
                    "LLM reasoning",
                    "Tool use in AI",
                ],
                constraints=[
                    "Focus on recent research",
                ],
                priorities=[
                    "Prefer primary research",
                    "Prefer highly relevant papers",
                ],
                excluded_topics=[],
            ),

            "github": ResearchInstructions(
                focus=[
                    "Agentic AI",
                    "LLM frameworks",
                    "AI agent implementations",
                ],
                constraints=[],
                priorities=[
                    "Prefer actively maintained repositories",
                    "Prefer official repositories",
                ],
                excluded_topics=[],
            ),
            "dev": ResearchInstructions(
                            focus=[
                                "Agentic AI",
                                "LLMs",
                                "AI agents",
                                "LLM reasoning",
                                "Tool use in AI",
                            ],
                            constraints=[
                                "Focus on recent research",
                            ],
                            priorities=[
                                "Prefer primary research",
                                "Prefer highly relevant papers",
                            ],
                            excluded_topics=[],
                        ),
        }

        tools_spaces = {
            space: [
                Tool(
                    name=tool.name,
                    description=tool.description or "",
                    tool_schema=tool.inputSchema,
                )
                for tool in tools
                if space in tool.name.lower()
            ]
            for space in mapping
        }

    results = await run_spaces(
        tools_spaces,
        research_instructions,
    )

    logger.info("Results:\n\n%s", results)
    
import re
import os
import sys
import json
from pathlib import Path

def _base_id(_id: str) -> str:
    """Strip the version suffix: '2605.23989v2' -> '2605.23989'."""
    return re.sub(r"v\d+$", "", _id)
 
 
def dedupe(papers: list[dict]) -> list[dict]:
    """Keep one record per arXiv base id. Prefer the highest version number
    (later versions are the ones the authors want you to cite/read)."""
    best: dict[str, dict] = {}
    for p in papers:
        base = _base_id(p["_id"])
        version = int(re.search(r"v(\d+)$", p["_id"]).group(1)) if re.search(r"v(\d+)$", p["_id"]) else 1
        if base not in best or version > best[base]["_version"]:
            p = {**p, "_version": version}
            best[base] = p
    out = list(best.values())
    for p in out:
        p.pop("_version", None)
    return out


if __name__ == "__main__":
    # main()
    asyncio.run(main())