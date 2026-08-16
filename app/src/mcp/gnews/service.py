from __future__ import annotations

import os
from typing import Any

import httpx

from src.config.config import config


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

mcp = config.get("MCP") or {}
mcp_gnews = mcp.get("GNEWS") or {}

BASE_URL = mcp_gnews.get(
    "BASE_URL",
    "https://gnews.io/api/v4",
)
DEFAULT_TIMEOUT = float(
    mcp_gnews.get("DEFAULT_TIMEOUT", 10.0)
)
MAX_ARTICLES = int(
    mcp_gnews.get("MAX_ARTICLES", 30)
)
API_KEY_ENV = mcp_gnews.get(
    "GNEWS_API_KEY",
    "GNEWS_API_KEY",
)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class GNewsError(Exception):
    """Base exception for GNews service errors."""


class GNewsValidationError(GNewsError):
    """Raised when a GNews request contains invalid parameters."""


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

def _get_api_key() -> str:
    """Return the configured GNews API key."""
    api_key = os.getenv(API_KEY_ENV)

    if not api_key:
        raise GNewsValidationError(
            f"{API_KEY_ENV} is not configured."
        )

    return api_key


# ---------------------------------------------------------------------------
# HTTP client
# ---------------------------------------------------------------------------

async def _request(
    endpoint: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    """
    Execute an authenticated GNews API request.

    Converts transport and HTTP failures into GNewsError so callers do not
    need to depend on httpx-specific exceptions.
    """
    request_params = {
        key: value
        for key, value in params.items()
        if value is not None
    }

    request_params["apikey"] = _get_api_key()

    try:
        async with httpx.AsyncClient(
            base_url=BASE_URL.rstrip("/"),
            timeout=DEFAULT_TIMEOUT,
        ) as client:
            response = await client.get(
                endpoint,
                params=request_params,
            )

            response.raise_for_status()

            data = response.json()

    except httpx.HTTPStatusError as exc:
        raise GNewsError(
            f"GNews API returned HTTP {exc.response.status_code}."
        ) from exc

    except httpx.HTTPError as exc:
        raise GNewsError(
            "GNews API request failed."
        ) from exc

    except ValueError as exc:
        raise GNewsError(
            "GNews API returned invalid JSON."
        ) from exc

    if not isinstance(data, dict):
        raise GNewsError(
            "GNews API returned an unexpected response."
        )

    return data


# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------

def _normalize(data: dict[str, Any]) -> dict[str, Any]:
    """
    Normalize a GNews API response into the application's service format.
    """
    articles = data.get("articles") or []

    if not isinstance(articles, list):
        articles = []

    results: list[dict[str, Any]] = []

    for article in articles:
        if not isinstance(article, dict):
            continue

        results.append(
            {
                "id": article.get("id"),
                "title": article.get("title"),
                "description": article.get("description"),
                "content": article.get("content"),
                "url": article.get("url"),
                "image": article.get("image"),
                "published_at": article.get("publishedAt"),
                "lang": article.get("lang"),
                "source": article.get("source"),
            }
        )

    return {
        "total_articles": data.get("totalArticles", 0),
        "results": results,
    }


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _validate_max_results(max_results: int) -> None:
    """
    Validate and enforce the configured article limit.

    GNews plans may impose a lower limit than the configured application
    maximum, so the service always respects MAX_ARTICLES.
    """
    if not isinstance(max_results, int):
        raise GNewsValidationError(
            "max_results must be an integer."
        )

    if not 1 <= max_results <= min(MAX_ARTICLES, 100):
        raise GNewsValidationError(
            f"max_results must be 1..{min(MAX_ARTICLES, 100)}."
        )


def _validate_sortby(sortby: str) -> None:
    if sortby not in {"relevance", "publishedAt"}:
        raise GNewsValidationError(
            "sortby must be relevance or publishedAt."
        )


# ---------------------------------------------------------------------------
# Public service API
# ---------------------------------------------------------------------------

async def search(
    query: str,
    lang: str = "en",
    country: str | None = None,
    max_results: int = 10,
    sortby: str = "relevance",
    from_date: str | None = None,
    to_date: str | None = None,
) -> dict[str, Any]:
    """
    Search GNews articles.

    Args:
        query: Search query. Must not be empty.
        lang: Two-letter language code.
        country: Optional two-letter country code.
        max_results: Number of results to return.
        sortby: ``relevance`` or ``publishedAt``.
        from_date: Optional ISO-8601 start timestamp.
        to_date: Optional ISO-8601 end timestamp.
    """
    if not isinstance(query, str) or not query.strip():
        raise GNewsValidationError(
            "query must be non-empty."
        )

    _validate_max_results(max_results)
    _validate_sortby(sortby)

    normalized_query = query.strip()

    params: dict[str, Any] = {
        "q": normalized_query,
        "lang": lang,
        "max": max_results,
        "sortby": sortby,
        "country": country,
        "from": from_date,
        "to": to_date,
    }

    data = await _request("/search", params)

    return {
        "source": "GNews",
        "query": normalized_query,
        **_normalize(data),
    }


async def top_headlines(
    category: str = "technology",
    lang: str = "en",
    country: str | None = None,
    max_results: int = 10,
) -> dict[str, Any]:
    """
    Retrieve top GNews headlines.

    Args:
        category: GNews headline category.
        lang: Two-letter language code.
        country: Optional two-letter country code.
        max_results: Number of results to return.
    """
    valid_categories = {
        "general",
        "world",
        "nation",
        "business",
        "technology",
        "entertainment",
        "sports",
        "science",
        "health",
    }

    if category not in valid_categories:
        raise GNewsValidationError(
            f"Unsupported category: {category}"
        )

    _validate_max_results(max_results)

    params: dict[str, Any] = {
        "category": category,
        "lang": lang,
        "max": max_results,
        "country": country,
    }

    data = await _request("/top-headlines", params)

    return {
        "source": "GNews",
        "category": category,
        **_normalize(data),
    }