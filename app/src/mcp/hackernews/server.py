from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from .service import HackerNewsError, item, search, stories


hackernews_mcp = FastMCP("Hacker News Tools")


@hackernews_mcp.tool
async def search_hackernews(
    query: str,
    hits_per_page: int = 10,
    page: int = 1,
    published_after: int | None = None,
) -> dict:
    """Search Hacker News stories and comments.

    Args:
        query: Search query.
        hits_per_page: Number of results to return.
        page: 1-based result page.
        published_after: Optional Unix timestamp. Only return items
            created after this timestamp.
    """
    if not query.strip():
        raise ValueError("query must not be empty")

    if hits_per_page < 1 or hits_per_page > 100:
        raise ValueError("hits_per_page must be between 1 and 100")

    if page < 1:
        raise ValueError("page must be >= 1")

    return await search(
        query=query,
        hits_per_page=hits_per_page,
        page=page,
        published_after=published_after,
    )


@hackernews_mcp.tool
async def get_hackernews_stories(
    kind: str = "new",
    limit: int = 10,
) -> list:
    """Get new, top, best, Ask HN, or Show HN stories."""
    return await stories(kind, limit)


@hackernews_mcp.tool
async def get_hackernews_item(item_id: int) -> dict:
    """Retrieve a Hacker News story or comment by ID."""
    return await item(item_id)


@hackernews_mcp.custom_route(
    "/api/hackernews/stories",
    methods=["GET"],
)
async def stories_route(request: Request) -> JSONResponse:
    try:
        params = request.query_params

        kind = params.get("kind", "new")
        limit = int(params.get("limit", "10"))

        return JSONResponse(
            await stories(kind, limit)
        )

    except ValueError as exc:
        return JSONResponse(
            {"error": str(exc)},
            status_code=400,
        )

    except HackerNewsError as exc:
        return JSONResponse(
            {"error": str(exc)},
            status_code=502,
        )

    except Exception:
        return JSONResponse(
            {"error": "Unexpected server error."},
            status_code=500,
        )


@hackernews_mcp.custom_route(
    "/api/hackernews/search",
    methods=["GET"],
)
async def search_route(request: Request) -> JSONResponse:
    try:
        params = request.query_params

        query = params.get("query", "").strip()
        hits_per_page = int(params.get("hitsPerPage", "10"))
        page = int(params.get("page", "1"))

        published_after_raw = params.get("publishedAfter")
        published_after = (
            int(published_after_raw)
            if published_after_raw is not None
            else None
        )

        if not query:
            return JSONResponse(
                {"error": "query must not be empty"},
                status_code=400,
            )

        if hits_per_page < 1 or hits_per_page > 100:
            return JSONResponse(
                {"error": "hitsPerPage must be between 1 and 100"},
                status_code=400,
            )

        if page < 1:
            return JSONResponse(
                {"error": "page must be >= 1"},
                status_code=400,
            )

        return JSONResponse(
            await search(
                query=query,
                hits_per_page=hits_per_page,
                page=page,
                published_after=published_after,
            )
        )

    except ValueError as exc:
        return JSONResponse(
            {"error": str(exc)},
            status_code=400,
        )

    except HackerNewsError as exc:
        return JSONResponse(
            {"error": str(exc)},
            status_code=502,
        )

    except Exception:
        return JSONResponse(
            {"error": "Unexpected server error."},
            status_code=500,
        )