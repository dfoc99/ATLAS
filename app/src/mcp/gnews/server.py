from __future__ import annotations

import os
from typing import Any

import httpx
from fastmcp import FastMCP

from src.config.config import config
from src.models.mcp_models import SearchNewsInput, TopHeadlinesInput


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

mcp = config.get("MCP") or {}
mcp_gnews = mcp.get("GNEWS") or {}

BASE_URL = mcp_gnews.get("BASE_URL", "https://gnews.io/api/v4")
DEFAULT_TIMEOUT = float(mcp_gnews.get("DEFAULT_TIMEOUT", 30.0))
MAX_ARTICLES = int(mcp_gnews.get("MAX_ARTICLES", 100))

# This should normally be "GNEWS_API_KEY".
API_KEY_ENV = config.get("GNEWS_API_KEY")


# ---------------------------------------------------------------------------
# FastMCP instance
# ---------------------------------------------------------------------------

gnews_mcp = FastMCP("GNews Tools")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_api_key() -> str:
    """Return the GNews API key from the configured environment variable."""
    key = os.getenv(API_KEY_ENV)

    if not key:
        raise ValueError(
            f"{API_KEY_ENV} environment variable is not set. "
            "Obtain a free key at https://gnews.io and export it."
        )

    return key


def _clean_params(params: dict[str, Any]) -> dict[str, Any]:
    """Remove unset parameters and clamp the article limit."""
    cleaned = {
        key: value
        for key, value in params.items()
        if value is not None
    }

    if "max" in cleaned:
        cleaned["max"] = min(int(cleaned["max"]), MAX_ARTICLES)

    return cleaned


async def _gnews_request(
    endpoint: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    """
    Perform an authenticated GET request against the GNews API.

    Raises:
        ValueError: if the API key is not configured.
        httpx.HTTPStatusError: for non-2xx responses.
    """
    request_params = _clean_params(params)
    request_params["apikey"] = _get_api_key()

    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
        response = await client.get(
            f"{BASE_URL.rstrip('/')}/{endpoint.lstrip('/')}",
            params=request_params,
        )
        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict):
            raise ValueError("GNews API returned an unexpected response.")

        return data


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@gnews_mcp.tool()
async def search_news(params: SearchNewsInput) -> dict[str, Any]:
    """
    Search news articles using the GNews API.

    Returns the raw structured GNews response so callers can normalize the
    articles into their own result models.
    """
    query_params = {
        "q": params.q,
        "lang": params.lang,
        "country": params.country,
        "max": params.max,
        "in": params.in_,
        "from": params.from_,
        "to": params.to,
        "sortby": params.sortby.value if params.sortby else None,
        "page": params.page,
    }

    return await _gnews_request("search", query_params)


@gnews_mcp.tool()
async def top_headlines(params: TopHeadlinesInput) -> dict[str, Any]:
    """
    Retrieve current top headlines from the GNews API.

    Returns the raw structured GNews response.
    """
    query_params = {
        "category": params.category.value if params.category else None,
        "lang": params.lang,
        "country": params.country,
        "max": params.max,
        "q": params.q,
        "from": params.from_,
        "to": params.to,
        "page": params.page,
    }

    return await _gnews_request("top-headlines", query_params)