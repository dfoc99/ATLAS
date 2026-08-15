"""
GNews FastMCP sub-server module.

Exposes the GNews API[](https://gnews.io) as MCP tools for searching
news articles and retrieving top headlines.

Requires the environment variable GNEWS_API_KEY to be set.
Get a free key at https://gnews.io (100 requests/day on the free tier).
"""

from __future__ import annotations

import os
from enum import Enum
from typing import Any, Optional

import httpx
from pydantic import BaseModel, Field, field_validator
from fastmcp import FastMCP
from app.src.models.mcp_models import SearchNewsInput, TopHeadlinesInput
from app.src.config.config import config
# ---------------------------------------------------------------------------
# Constants & configuration
# ---------------------------------------------------------------------------

BASE_URL = "https://gnews.io/api/v4"
DEFAULT_TIMEOUT = 30.0
MAX_ARTICLES = 100  # API hard limit (plan-dependent)

mcp = config.get("MCP")
mcp_gnews = mcp.get("GNEWS")

BASE_URL       = mcp_gnews.get("BASE_URL")
DEFAULT_TIMEOUT = float(mcp_gnews.get("DEFAULT_TIMEOUT"))
MAX_ARTICLES   = int(mcp_gnews.get("MAX_ARTICLES"))
API_KEY_ENV    = mcp_gnews.get("GNEWS_API_KEY")
# ---------------------------------------------------------------------------
# FastMCP instance (parent will mount this)
# ---------------------------------------------------------------------------

gnews_mcp = FastMCP("GNews Tools")

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _get_api_key() -> str:
    """Return the GNews API key from the environment or raise a clear error."""
    key = config.get("GNEWS_API_KEY")
    if not key:
        raise ValueError(
            "GNEWS_API_KEY environment variable is not set. "
            "Obtain a free key at https://gnews.io and export it."
        )
    return key


async def _gnews_request(
    endpoint: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    """
    Perform an authenticated GET request against the GNews API.

    Raises httpx.HTTPStatusError on non-2xx responses and ValueError
    when the API key is missing.
    """
    params = {k: v for k, v in params.items() if v is not None}
    params["apikey"] = _get_api_key()

    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
        response = await client.get(f"{BASE_URL}/{endpoint}", params=params)
        response.raise_for_status()
        return response.json()


def _format_articles(data: dict[str, Any]) -> str:
    """Turn the raw GNews JSON response into a readable string for the LLM."""
    total = data.get("totalArticles", 0)
    articles = data.get("articles") or []

    if not articles:
        return f"No articles found (totalArticles={total})."

    lines: list[str] = [f"Found {total} total articles. Showing {len(articles)}:\n"]

    for i, art in enumerate(articles, 1):
        source = art.get("source") or {}
        lines.append(
            f"{i}. **{art.get('title', 'Untitled')}**\n"
            f"   Source: {source.get('name', 'Unknown')} ({source.get('country', '?')})\n"
            f"   Published: {art.get('publishedAt', 'N/A')}\n"
            f"   URL: {art.get('url', 'N/A')}\n"
            f"   Description: {art.get('description') or 'N/A'}\n"
        )
        # Include a short content snippet when present
        content = art.get("content")
        if content:
            snippet = content[:300] + ("…" if len(content) > 300 else "")
            lines.append(f"   Content: {snippet}\n")

    return "\n".join(lines)

# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


@gnews_mcp.tool()
async def search_news(params: SearchNewsInput) -> str:
    """
    Search news articles from 80 000+ worldwide sources via the GNews API.

    Supports advanced query operators (AND, OR, NOT, phrase search),
    language/country filters, date ranges, and sorting by date or relevance.

    Returns a formatted list of matching articles including title, source,
    publication date, URL, description and a short content snippet.
    """
    query_params = {
        "q": params.q,
        "lang": params.lang,
        "country": params.country,
        "max": params.max,
        "in": params.in_,
        "from": params.from_,
        "to": params.to,
        "sortby": params.sortby.value,
        "page": params.page,
    }
    data = await _gnews_request("search", query_params)
    return _format_articles(data)


@gnews_mcp.tool()
async def top_headlines(params: TopHeadlinesInput) -> str:
    """
    Retrieve current top headlines ranked by Google News.

    Filter by one of nine categories (general, world, nation, business,
    technology, entertainment, sports, science, health), language, country,
    optional keywords, and date range.

    Returns a formatted list of trending articles with title, source,
    publication date, URL and description.
    """
    query_params = {
        "category": params.category.value,
        "lang": params.lang,
        "country": params.country,
        "max": params.max,
        "q": params.q,
        "from": params.from_,
        "to": params.to,
        "page": params.page,
    }
    data = await _gnews_request("top-headlines", query_params)
    return _format_articles(data)

