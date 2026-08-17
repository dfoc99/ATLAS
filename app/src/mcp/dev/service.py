from __future__ import annotations

from typing import Any
from src.config.config import config
import httpx

mcp_config = config.get("MCP")
dev_config = mcp_config.get("DEV")

BASE_URL         = dev_config.get("BASE_URL")
DEFAULT_PER_PAGE = dev_config.get("DEFAULT_PER_PAGE")
MAX_PER_PAGE     = dev_config.get("MAX_PER_PAGE")
DEFAULT_TIMEOUT  = dev_config.get("DEFAULT_TIMEOUT")

class DevValidationError(ValueError):
    """Raised when a DEV API request contains invalid parameters."""


class DevError(RuntimeError):
    """Raised when the DEV API cannot fulfill a request."""


async def search(
    query: str,
    per_page: int = DEFAULT_PER_PAGE,
    page: int = 1,
    top: int | None = None,
) -> list[dict[str, Any]]:
    """Search DEV/Forem articles."""

    query = query.strip()

    if not query:
        raise DevValidationError("Query must not be empty.")

    if per_page < 1 or per_page > MAX_PER_PAGE:
        raise DevValidationError(
            f"per_page must be between 1 and {MAX_PER_PAGE}."
        )

    if page < 1:
        raise DevValidationError("page must be greater than or equal to 1.")

    if top is not None and top < 1:
        raise DevValidationError("top must be greater than or equal to 1.")

    params: dict[str, Any] = {
        "q": query,
        "per_page": per_page,
        "page": page,
    }

    try:
        payload = await _get("/articles", params=params)
    except DevError:
        raise

    articles = _extract_articles(payload)
    print("Number of Articles: \n", len(articles))
    if top is not None:
        articles = articles[:top]

    return [
        _normalize_article(article)
        for article in articles
        if isinstance(article, dict)
    ]


async def get_article(
    article_id: int | None = None,
    username: str | None = None,
    slug: str | None = None,
) -> dict[str, Any]:
    """Retrieve a single DEV article."""

    identifiers = sum(
        value is not None
        for value in (article_id, username, slug)
    )

    if identifiers != 1:
        raise DevValidationError(
            "Provide exactly one of article_id, username, or slug."
        )

    if article_id is not None:
        if article_id < 1:
            raise DevValidationError(
                "article_id must be greater than or equal to 1."
            )

        path = f"/articles/{article_id}"

    else:
        if not username or not username.strip():
            raise DevValidationError("username must not be empty.")

        if not slug or not slug.strip():
            raise DevValidationError("slug must not be empty.")

        path = f"/articles/{username.strip()}/{slug.strip()}"

    payload = await _get(path)

    if not isinstance(payload, dict):
        raise DevError("DEV API returned an invalid article response.")

    return _normalize_article(payload, include_content=True)


async def _get(
    path: str,
    *,
    params: dict[str, Any] | None = None,
) -> Any:
    """Perform a GET request against the DEV API."""

    url = f"{BASE_URL.rstrip('/')}/{path.lstrip('/')}"

    try:
        async with httpx.AsyncClient(
            timeout=DEFAULT_TIMEOUT,
            follow_redirects=True,
        ) as client:
            response = await client.get(url, params=params)

    except httpx.HTTPError as exc:
        raise DevError("Unable to reach the DEV API.") from exc

    if response.status_code == 404:
        raise DevError("DEV resource was not found.")

    if response.status_code >= 400:
        detail = _error_detail(response)

        raise DevError(
            f"DEV API request failed with status "
            f"{response.status_code}: {detail}"
        )

    try:
        return response.json()
    except ValueError as exc:
        raise DevError(
            "DEV API returned invalid JSON."
        ) from exc


def _extract_articles(payload: Any) -> list[Any]:
    """Normalize common DEV/Forem response envelopes."""

    if isinstance(payload, list):
        return payload

    if isinstance(payload, dict):
        for key in ("articles", "results", "items", "data"):
            value = payload.get(key)

            if isinstance(value, list):
                return value

    raise DevError("DEV API returned an unexpected search response.")


def _normalize_article(
    article: dict[str, Any],
    *,
    include_content: bool = False,
) -> dict[str, Any]:
    """Return a stable representation consumed by the adapter."""

    result: dict[str, Any] = {
        "id": article.get("id"),
        "title": article.get("title") or "",
        "description": (
            article.get("description")
            or article.get("body_markdown")
            or ""
        ),
        "url": (
            article.get("url")
            or article.get("canonical_url")
            or ""
        ),
        "published_at": (
            article.get("published_at")
            or article.get("published_timestamp")
            or article.get("created_at")
        ),
        "created_at": article.get("created_at"),
        "updated_at": article.get("updated_at"),
        "publisher": "DEV Community",
        "site": "DEV Community",
        "author": article.get("user"),
        "tags": article.get("tag_list", []),
    }

    if include_content:
        result.update(
            {
                "body_markdown": article.get("body_markdown"),
                "body_html": article.get("body_html"),
                "reading_time_minutes": article.get(
                    "reading_time_minutes"
                ),
            }
        )

    return result


def _error_detail(response: httpx.Response) -> str:
    """Extract a useful error message without exposing response internals."""

    try:
        payload = response.json()
    except ValueError:
        text = response.text.strip()
        return text[:300] if text else "Unknown error"

    if isinstance(payload, dict):
        for key in ("error", "message", "detail"):
            value = payload.get(key)

            if value:
                return str(value)[:300]

    return "Unknown error"