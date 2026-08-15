from __future__ import annotations

from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.src.mcp.arxiv.server import arxiv_mcp
from app.src.mcp.dev.server import dev_mcp
from app.src.mcp.github.server import github_mcp
from app.src.mcp.hackernews.server import hackernews_mcp
from app.src.mcp.reddit.server import reddit_mcp
from app.src.mcp.gnews.server import gnews_mcp


mcp = FastMCP(
    "Research Content MCP",
    instructions=(
        "A modular research-content MCP server. Search domain-specific "
        "sources through the namespaced tool groups."
    ),
)

mcp.mount(arxiv_mcp, namespace="arxiv")
mcp.mount(dev_mcp, namespace="dev")
mcp.mount(github_mcp, namespace="github")
mcp.mount(hackernews_mcp, namespace="hackernews")
mcp.mount(reddit_mcp, namespace="reddit")
mcp.mount(gnews_mcp, namespace="gnews")

@mcp.custom_route("/health", methods=["GET"])
async def health_check(request: Request) -> JSONResponse:
    return JSONResponse(
        {
            "status": "healthy",
            "service": "research-content-mcp",
        },
        status_code=200,
    )


if __name__ == "__main__":
    mcp.run(transport="http")
