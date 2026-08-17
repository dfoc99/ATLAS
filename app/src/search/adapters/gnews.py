from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.search_models import SearchRequest, SearchResult

from .base import BaseSearchAdapter


class GoogleNewsSearchAdapter(BaseSearchAdapter):
    """
    Adapter for the GNews FastMCP tools.

    Converts GNews API responses into the application's SearchResult model.
    """

    family = "gnews"
    def __init__(
        self,
        search_tool: Any,
        top_headlines_tool:Any
    ):
        self.search_tool = search_tool
        self.top_headlines_tool = top_headlines_tool
        
    def search(self, request: SearchRequest) -> list[SearchResult]:
        tool = self._find_tool(
            "gnews",
            "google_news",
            "news_search",
            "search_news",
        )

        if tool is None:
            return []

        args: dict[str, Any] = {
            "q": request.query,
            "max": request.result_limit,
            "page": request.page,
        }

        if request.published_after:
            args["from"] = _format_gnews_datetime(request.published_after)

        if request.published_before:
            args["to"] = _format_gnews_datetime(request.published_before)

        raw = self._invoke_tool(tool, {"params": args})

        return self._normalize(raw, request)

    def _normalize(
        self,
        raw: Any,
        request: SearchRequest,
    ) -> list[SearchResult]:
        items = _as_list(raw)

        results: list[SearchResult] = []

        page_offset = (request.page - 1) * request.result_limit

        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue

            title = _as_string(item.get("title"))
            url = (
                _as_string(item.get("url"))
                or _as_string(item.get("link"))
            )

            snippet = (
                _as_string(item.get("description"))
                or _as_string(item.get("content"))
                or _as_string(item.get("snippet"))
            )

            published = _parse_dt(
                item.get("publishedAt")
                or item.get("published_at")
                or item.get("pubDate")
            )

            publisher = _extract_publisher(item.get("source"))

            results.append(
                self._make_result(
                    request,
                    title=title,
                    url=url,
                    snippet=snippet,
                    publisher=publisher,
                    published_at=published,
                    raw_rank=idx + 1 + page_offset,
                )
            )

        return results


def _as_list(raw: Any) -> list[Any]:
    """
    Extract an article list from the different response shapes that can be
    returned by the MCP invocation layer.
    """
    if raw is None:
        return []

    if isinstance(raw, list):
        return raw

    if isinstance(raw, dict):
        articles = raw.get("articles")

        if isinstance(articles, list):
            return articles

        for key in ("results", "items", "data"):
            value = raw.get(key)

            if isinstance(value, list):
                return value

        # A single article object is also accepted.
        if "title" in raw or "url" in raw or "link" in raw:
            return [raw]

        return []

    # Some MCP clients may serialize the structured result to JSON.
    if isinstance(raw, str):
        parsed = _parse_json(raw)

        if parsed is not None:
            return _as_list(parsed)

        return [
            {
                "title": raw[:120],
                "description": raw,
            }
        ]

    return []


def _parse_json(value: str) -> Any | None:
    """Best-effort JSON parsing for serialized MCP responses."""
    import json

    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None


def _as_string(value: Any) -> str:
    """Convert a value to a non-null string."""
    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    return str(value).strip()


def _extract_publisher(source: Any) -> str | None:
    """Extract the publisher name from a GNews source object."""
    if isinstance(source, dict):
        name = source.get("name")

        if name:
            return _as_string(name)

    if isinstance(source, str):
        return source.strip() or None

    return None


def _parse_dt(value: Any) -> datetime | None:
    """Parse an ISO-8601 publication timestamp."""
    if value is None:
        return None

    if isinstance(value, datetime):
        return value

    try:
        return datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )
    except (TypeError, ValueError):
        return None


def _format_gnews_datetime(value: datetime) -> str:
    """
    Format a datetime for GNews.

    GNews accepts ISO-8601 timestamps, so preserve the time component instead
    of reducing the filter to a date and unintentionally widening the query.
    """
    return value.isoformat()