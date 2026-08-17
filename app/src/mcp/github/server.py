from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from .service import GitHubError, GitHubValidationError, get_file, search


github_mcp = FastMCP("GitHub Tools")


@github_mcp.tool
async def search_github_repositories(
    query: str,
    language: str | None = None,
    sort: str = "best-match",
    per_page: int = 10,
    page: int = 1,
):
    """Search GitHub repositories for projects and documentation."""
    return await search(
        query=query,
        language=language,
        sort=sort,
        per_page=per_page,
        page=page,
    )


@github_mcp.tool
async def get_github_file(
    owner: str,
    repo: str,
    path: str,
    ref: str | None = None,
):
    """Retrieve a GitHub file or directory, including Markdown documentation."""
    return await get_file(
        owner=owner,
        repo=repo,
        path=path,
        ref=ref,
    )


@github_mcp.custom_route("/api/github/search", methods=["GET"])
async def github_search_route(request: Request):
    params = request.query_params

    try:
        per_page = int(params.get("per_page", "10"))
        page = int(params.get("page", "1"))

        result = await search(
            query=params.get("query", ""),
            language=params.get("language"),
            sort=params.get("sort", "best-match"),
            per_page=per_page,
            page=page,
        )
        
        print("Number of Results: \n", len(result))


        return JSONResponse(result)

    except GitHubValidationError as exc:
        return JSONResponse(
            {"error": str(exc)},
            status_code=400,
        )

    except GitHubError as exc:
        return JSONResponse(
            {"error": str(exc)},
            status_code=502,
        )

    except ValueError:
        return JSONResponse(
            {"error": "per_page and page must be integers."},
            status_code=400,
        )

    except Exception:
        return JSONResponse(
            {"error": "Unexpected server error."},
            status_code=500,
        )