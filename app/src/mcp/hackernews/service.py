"""Hacker News API service layer."""

from __future__ import annotations

from typing import Any

import httpx
from src.config.config import config

mcp_config = config.get("MCP")
hackernews_config = mcp_config.get("HACKERNEWS")

BASE_URL   = hackernews_config.get("BASE_URL")
SEARCH_URL = hackernews_config.get("SEARCH_URL")
DEFAULT_TIMEOUT  = hackernews_config.get("DEFAULT_TIMEOUT")
MAX_STORY_LIMIT  = hackernews_config.get("MAX_STORY_LIMIT")
MAX_SEARCH_LIMIT = hackernews_config.get("MAX_SEARCH_LIMIT")


class HackerNewsError(Exception):
    """Raised when a Hacker News API request fails."""


async def _get(
    path: str,
    *,
    base_url: str = BASE_URL,
    params: dict[str, Any] | None = None,
) -> Any:
    """Perform a GET request against a Hacker News API."""

    try:
        async with httpx.AsyncClient(
            base_url=base_url,
            timeout=DEFAULT_TIMEOUT,
        ) as client:
            response = await client.get(
                path,
                params=params,
            )
            response.raise_for_status()
            print("Number of Articles: \n", len(response.json()))
            return response.json()

    except httpx.HTTPError as exc:
        raise HackerNewsError(
            "Hacker News API request failed."
        ) from exc


async def stories(
    kind: str = "new",
    limit: int = 10,
) -> dict[str, Any]:
    """Return Hacker News stories from a feed."""

    valid_kinds = {
        "new",
        "top",
        "best",
        "ask",
        "show",
    }

    if kind not in valid_kinds:
        raise ValueError(
            "kind must be new, top, best, ask, or show."
        )

    if not 1 <= limit <= MAX_STORY_LIMIT:
        raise ValueError(
            f"limit must be 1..{MAX_STORY_LIMIT}."
        )

    ids = await _get(f"/{kind}stories.json")

    results = []

    for story_id in ids[:limit]:
        story = await _get(f"/item/{story_id}.json")

        if story:
            results.append(story)

    return {
        "source": "Hacker News",
        "kind": kind,
        "results": results,
    }


async def item(item_id: int) -> dict[str, Any]:
    """Return a Hacker News item by ID."""

    if item_id <= 0:
        raise ValueError("item_id must be positive.")

    result = await _get(f"/item/{item_id}.json")

    return {
        "source": "Hacker News",
        "item": result,
    }


async def search(
    query: str,
    hits_per_page: int = 10,
    page: int = 1,
    published_after: int | None = None,
) -> dict[str, Any]:
    """Search Hacker News using the Algolia search API."""

    query = query.strip()

    if not query:
        raise ValueError("query must not be empty.")

    if not 1 <= hits_per_page <= MAX_SEARCH_LIMIT:
        raise ValueError(
            f"hits_per_page must be 1..{MAX_SEARCH_LIMIT}."
        )

    if page < 1:
        raise ValueError("page must be >= 1.")

    params: dict[str, Any] = {
        "query": query,
        "hitsPerPage": hits_per_page,
        "page": page - 1,
    }

    if published_after is not None:
        if published_after < 0:
            raise ValueError(
                "published_after must be a valid Unix timestamp."
            )

        params["numericFilters"] = (
            f"created_at_i>{published_after}"
        )

    return await _get(
        "/search",
        base_url=SEARCH_URL,
        params=params,
    )