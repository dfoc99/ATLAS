# src/mcp/server.py

from typing import Any

from fastmcp import FastMCP


mcp = FastMCP(
    "Technical Content",
    instructions=(
        "Tools for searching and retrieving technical "
        "and educational content."
    ),
)


@mcp.tool
async def search_arxiv(
    query: str,
    max_results: int = 10,
    start: int = 0,
) -> dict[str, Any]:
    """
    Search arXiv for technical and academic papers.

    Supports normal arXiv query syntax such as:
    - cat:cs.AI
    - au:"Yann LeCun"
    - ti:transformer
    - cat:cs.AI AND transformer
    """

    # Your existing implementation goes here.
    return {
        "query": query,
        "max_results": max_results,
        "start": start,
        "results": [],
    }


if __name__ == "__main__":
    mcp.run(
        transport="http",
        host="127.0.0.1",
        port=8000,
    )