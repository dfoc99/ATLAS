from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.search_models import SearchRequest, SearchResult

from .base import BaseSearchAdapter


class DevSearchAdapter(BaseSearchAdapter):
    """Search adapter for DEV Community / Forem developer resources."""

    family = "dev"
    def __init__(
        self,
        search_tool: Any,
        get_article_tool: Any,
    ):
        self.search_tool = search_tool
        self.get_article_tool = get_article_tool
        
    def search(self, request: SearchRequest) -> list[SearchResult]:
        tool = self._find_tool(
            "search_dev_articles",
            "dev",
            "devto",
            "dev_search",
            "docs_search",
            "web_search",
        )

        if tool is None:
            return []

        args: dict[str, Any] = {
            "query": request.query,
            "limit": request.result_limit,
            "page": request.page,
        }

        raw = self._invoke_tool(tool, args)
        return self._normalize(raw, request)

    def _normalize(
        self,
        raw: Any,
        request: SearchRequest,
    ) -> list[SearchResult]:
        results: list[SearchResult] = []

        for idx, item in enumerate(_as_list(raw)):
            if not isinstance(item, dict):
                continue

            title = _first_non_empty(
                item.get("title"),
                item.get("name"),
            )

            url = _first_non_empty(
                item.get("url"),
                item.get("link"),
                item.get("html_url"),
            )

            snippet = _first_non_empty(
                item.get("description"),
                item.get("snippet"),
                item.get("body"),
            )

            published_at = _parse_dt(
                item.get("published_at")
                or item.get("publishedAt")
                or item.get("created_at")
                or item.get("createdAt")
                or item.get("date")
            )

            raw_rank = (
                idx
                + 1
                + (request.page - 1) * request.result_limit
            )

            results.append(
                self._make_result(
                    request,
                    title=title,
                    url=url,
                    snippet=snippet,
                    publisher=_first_non_empty(
                        item.get("publisher"),
                        item.get("site"),
                        item.get("organization"),
                    ),
                    published_at=published_at,
                    raw_rank=raw_rank,
                )
            )

        return results


def _as_list(raw: Any) -> list[Any]:
    """Normalize common search response shapes into a list."""
    if raw is None:
        return []

    if isinstance(raw, list):
        return raw

    if isinstance(raw, dict):
        for key in (
            "results",
            "articles",
            "items",
            "data",
            "posts",
        ):
            value = raw.get(key)
            if isinstance(value, list):
                return value

        # A single article/result object.
        return [raw]

    if isinstance(raw, str):
        return [
            {
                "title": raw[:120],
                "description": raw,
            }
        ]

    return []


def _first_non_empty(*values: Any) -> str:
    """Return the first non-empty value as a string."""
    for value in values:
        if value is None:
            continue

        text = str(value).strip()
        if text:
            return text

    return ""


def _parse_dt(value: Any) -> datetime | None:
    """Parse an ISO-8601 datetime without failing the whole result."""
    if value is None:
        return None

    if isinstance(value, datetime):
        return value

    text = str(value).strip()

    if not text:
        return None

    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"

    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None