from __future__ import annotations

from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from .service import (
    DevError,
    DevValidationError,
    get_article,
    search,
)

dev_mcp = FastMCP("DEV Community Tools")

@dev_mcp.tool
async def search_dev_articles(
    query: str,
    limit: int = 10,
    page: int = 1,
) -> list[dict]:
    """Search DEV Community / Forem articles."""
    return await search(
        query=query,
        per_page=limit,
        page=page,
    )


@dev_mcp.tool
async def get_dev_article(
    article_id: int | None = None,
    username: str | None = None,
    slug: str | None = None,
):
    """Retrieve a DEV article including Markdown/HTML content."""
    return await get_article(
        article_id=article_id,
        username=username,
        slug=slug,
    )


@dev_mcp.custom_route(
    "/api/dev/search",
    methods=["GET"],
)

async def search_dev_route(request: Request) -> JSONResponse:
    """HTTP endpoint equivalent of search_dev_articles."""
    params = request.query_params
    query = params.get("query", "").strip()

    try:
        limit = int(params.get("limit", "10"))
        page = int(params.get("page", "1"))
    except ValueError:
        return JSONResponse(
            {"error": "Numeric parameters are invalid."},
            status_code=400,
        )

    try:
        results = await search(
            query=query,
            per_page=limit,
            page=page,
        )
        return JSONResponse(results)

    except DevValidationError as exc:
        return JSONResponse(
            {"error": str(exc)},
            status_code=400,
        )

    except DevError as exc:
        return JSONResponse(
            {"error": str(exc)},
            status_code=502,
        )

    except Exception:
        return JSONResponse(
            {"error": "Unexpected server error."},
            status_code=500,
        )