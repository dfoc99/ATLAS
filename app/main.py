
# # ---------------------------------------
# # Async Execution
# # ---------------------------------------
import asyncio
from pprint import pprint
from src.agents.research_crew.flow import MultiSourceResearchFlow
from src.models.state_models import Tool
import logging
from src.logger import setup_logger
from fastmcp import Client

setup_logger(default_level=logging.DEBUG)
logger = logging.getLogger(__name__)

# ---------------------------------------
# MCP Client
# ---------------------------------------

mcp_client = Client("http://127.0.0.1:8000/mcp")

async def run_space(
        space: str,
        tools: list[Tool],
    )-> tuple[str,dict]:
    
    flow = MultiSourceResearchFlow(
        space=space,
        mcp_tools=tools,
    )
    try:
        result = await flow.kickoff_async()
        return space, result
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise
        # return space, {"error": str(exc)}

async def run_spaces(tools_spaces: dict[str,list[Tool]])-> dict:
    
    tasks = [
        run_space(space,tools)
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
            "github",
            "arxiv",
            "dev",
            "hackernews",
            "gnews",
        ]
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
    results = await run_spaces(tools_spaces)
    logger.info("Results:\n\n", results)

# def main():
#     folder = Path("./knowledge")
#     for file in folder.iterdir():
#         print(file)
#         file = json.loads(Path(file).read_text())
#         print(f"loaded {len(file)} raw results")
        # deduped = dedupe(file)
        # print(f"after dedupe: {len(deduped)} ({len(file) - len(deduped)} version-duplicates removed)")
        
    # deduped = dedupe(papers)
    # print(f"after dedupe: {len(deduped)} ({len(papers) - len(deduped)} version-duplicates removed)")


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