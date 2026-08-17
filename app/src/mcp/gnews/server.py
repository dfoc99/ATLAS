from __future__ import annotations

import asyncio
import os
import random
import time
from email.utils import parsedate_to_datetime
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

# Rate limiting / retry configuration.
#
# GNews publishes daily request quotas rather than a documented fixed
# requests-per-second limit. These settings therefore provide conservative
# client-side pacing and specifically handle transient HTTP 429 responses.
GNEWS_MIN_INTERVAL = float(
    mcp_gnews.get("MIN_REQUEST_INTERVAL", 1.0)
)
GNEWS_MAX_RETRIES = int(
    mcp_gnews.get("MAX_RETRIES", 3)
)
GNEWS_BACKOFF_BASE = float(
    mcp_gnews.get("BACKOFF_BASE", 2.0)
)
GNEWS_BACKOFF_MAX = float(
    mcp_gnews.get("BACKOFF_MAX", 30.0)
)

# This should normally be "GNEWS_API_KEY".
API_KEY_ENV = config.get("GNEWS_API_KEY")


# ---------------------------------------------------------------------------
# FastMCP instance
# ---------------------------------------------------------------------------

gnews_mcp = FastMCP("GNews Tools")


# ---------------------------------------------------------------------------
# Process-local rate limiter
# ---------------------------------------------------------------------------

_gnews_rate_lock = asyncio.Lock()
_gnews_last_request_at = 0.0


async def _wait_for_rate_limit() -> None:
    """
    Serialize GNews requests and enforce a minimum interval between them.

    This is intentionally process-local. It protects against concurrent
    requests from multiple MCP tool invocations within this application.
    """
    global _gnews_last_request_at

    async with _gnews_rate_lock:
        now = time.monotonic()
        elapsed = now - _gnews_last_request_at
        remaining = GNEWS_MIN_INTERVAL - elapsed

        if remaining > 0:
            await asyncio.sleep(remaining)

        _gnews_last_request_at = time.monotonic()


def _retry_after_seconds(response: httpx.Response) -> float | None:
    """
    Parse Retry-After from a GNews response.

    Supports both:
      Retry-After: <seconds>
      Retry-After: <HTTP-date>
    """
    value = response.headers.get("Retry-After")

    if not value:
        return None

    # Retry-After: 5
    try:
        seconds = float(value)
        return max(0.0, seconds)
    except ValueError:
        pass

    # Retry-After: Wed, 21 Oct 2015 07:28:00 GMT
    try:
        retry_at = parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            return None

        from datetime import datetime, timezone

        seconds = (
            retry_at - datetime.now(timezone.utc)
        ).total_seconds()

        return max(0.0, seconds)

    except (TypeError, ValueError, OverflowError):
        return None


def _backoff_seconds(attempt: int) -> float:
    """
    Exponential backoff with jitter.

    attempt=1 -> approximately 2s
    attempt=2 -> approximately 4s
    attempt=3 -> approximately 8s

    Values are capped at GNEWS_BACKOFF_MAX.
    """
    exponential = min(
        GNEWS_BACKOFF_BASE * (2 ** (attempt - 1)),
        GNEWS_BACKOFF_MAX,
    )

    # Add up to 25% jitter to avoid synchronized retries.
    jitter = random.uniform(0.0, exponential * 0.25)

    return min(exponential + jitter, GNEWS_BACKOFF_MAX)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_api_key() -> str:
    """Return the GNews API key from the configured environment variable."""
    key = API_KEY_ENV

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


# ---------------------------------------------------------------------------
# GNews request
# ---------------------------------------------------------------------------

async def _gnews_request(
    endpoint: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    """
    Perform an authenticated GET request against the GNews API.

    Rate limiting:
      - Serializes requests within this process.
      - Enforces MIN_REQUEST_INTERVAL.
      - Retries transient HTTP 429 responses.
      - Honors Retry-After when supplied.
      - Uses exponential backoff with jitter otherwise.

    Non-retryable:
      - 403: daily quota / authorization issue.
      - Other HTTP errors.

    Raises:
        ValueError: if the API key is not configured.
        httpx.HTTPStatusError: for non-2xx responses after retry handling.
    """
    request_params = _clean_params(params)
    request_params["apikey"] = _get_api_key()

    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
        for attempt in range(1, GNEWS_MAX_RETRIES + 2):
            await _wait_for_rate_limit()

            response = await client.get(
                f"{BASE_URL.rstrip('/')}/{endpoint.lstrip('/')}",
                params=request_params,
            )

            # Success.
            if response.is_success:
                data = response.json()

                if not isinstance(data, dict):
                    raise ValueError(
                        "GNews API returned an unexpected response."
                    )
                print("Number of Data: \n", len(data))

                return data

            # 429 = transient rate limiting.
            if response.status_code == 429:
                if attempt > GNEWS_MAX_RETRIES:
                    response.raise_for_status()

                retry_after = _retry_after_seconds(response)

                if retry_after is None:
                    retry_after = _backoff_seconds(attempt)

                retry_after = min(
                    retry_after,
                    GNEWS_BACKOFF_MAX,
                )

                # Never log request_params because it contains the API key.
                print(
                    f"GNews rate limited request "
                    f"(429); retrying in {retry_after:.2f}s "
                    f"(attempt {attempt}/{GNEWS_MAX_RETRIES + 1})"
                )

                await asyncio.sleep(retry_after)
                continue

            # GNews documents 403 as the response used when the daily
            # request quota has been reached. Retrying immediately won't help.
            if response.status_code == 403:
                response.raise_for_status()

            # All other errors are not automatically retried.
            response.raise_for_status()

        
        # Defensive; the loop either returns or raises.
        raise RuntimeError("GNews request loop exited unexpectedly.")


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
    print(query_params)
    return await _gnews_request("top-headlines", query_params)