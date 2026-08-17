"""Hacker News search adapter."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.models.search_models import SearchRequest, SearchResult

from .base import BaseSearchAdapter


class HackerNewsSearchAdapter(BaseSearchAdapter):
    family = "hackernews"
    def __init__(
        self, 
        search_tool: Any,
        get_stories_tool: Any,
        get_item_tool: Any
    ):
        self.search_tool = search_tool
        self.get_stories_tool = get_stories_tool
        self.get_item_tool = get_item_tool

    def search(self, request: SearchRequest) -> list[SearchResult]:
        tool = self._find_tool(
            "hackernews",
            "hacker_news",
            "search_hackernews",
            "hn_search",
            "search_hn",
            "algolia",
        )

        if tool is None:
            return []

        args: dict[str, Any] = {
            "query": request.query,
            "hits_per_page": request.result_limit,
            "page": request.page,
        }

        if request.published_after:
            args["published_after"] = int(
                request.published_after.timestamp()
            )

        raw = self._invoke_tool(tool, args)

        return self._normalize(raw, request)

    def _normalize(
        self,
        raw: Any,
        request: SearchRequest,
    ) -> list[SearchResult]:
        items = _as_list(raw)

        results: list[SearchResult] = []

        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue

            title = (
                item.get("title")
                or item.get("story_title")
                or ""
            )

            url = (
                item.get("url")
                or item.get("story_url")
                or ""
            )

            object_id = item.get("objectID") or item.get("id")

            if not url and object_id:
                url = (
                    "https://news.ycombinator.com/"
                    f"item?id={object_id}"
                )

            snippet = (
                item.get("comment_text")
                or item.get("story_text")
                or item.get("snippet")
                or ""
            )

            published = _parse_dt(
                item.get("created_at")
                or item.get("created_at_i")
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
                    snippet=snippet[:500] or None,
                    publisher="Hacker News",
                    published_at=published,
                    raw_rank=raw_rank,
                    domain="news.ycombinator.com",
                )
            )

        return results


def _as_list(raw: Any) -> list[dict[str, Any]]:
    """Normalize common MCP/search response shapes."""

    if raw is None:
        return []

    if isinstance(raw, list):
        return [
            item
            for item in raw
            if isinstance(item, dict)
        ]

    if isinstance(raw, dict):
        for key in ("hits", "results", "items", "data"):
            value = raw.get(key)

            if isinstance(value, list):
                return [
                    item
                    for item in value
                    if isinstance(item, dict)
                ]

        return [raw]

    return []


def _parse_dt(value: Any) -> datetime | None:
    """Convert Hacker News/Algolia timestamps to UTC datetimes."""

    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)

        return value.astimezone(timezone.utc)

    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(
                value,
                tz=timezone.utc,
            )
        except (OverflowError, OSError, ValueError):
            return None

    try:
        parsed = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed.astimezone(timezone.utc)

    except ValueError:
        return None