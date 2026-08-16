"""Hacker News source adapter."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.search_models import SearchRequest, SearchResult
from .base import BaseSearchAdapter


class HackerNewsSearchAdapter(BaseSearchAdapter):
    family = "hackernews"

    def search(self, request: SearchRequest) -> list[SearchResult]:
        tool = self._find_tool(
            "hackernews", "hacker_news", "hn_search", "search_hn", "algolia"
        )
        if tool is None:
            return []

        args: dict[str, Any] = {
            "query": request.query,
            "hitsPerPage": request.result_limit,
            "page": request.page - 1,  # Algolia is 0-based
        }
        if request.published_after:
            # Algolia numericFilters: created_at_i > timestamp
            args["numericFilters"] = f"created_at_i>{int(request.published_after.timestamp())}"

        raw = self._invoke_tool(tool, args)
        return self._normalize(raw, request)

    def _normalize(self, raw: Any, request: SearchRequest) -> list[SearchResult]:
        items = _as_list(raw)
        results: list[SearchResult] = []
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            title = item.get("title") or item.get("story_title") or ""
            url = item.get("url") or item.get("story_url") or ""
            if not url and item.get("objectID"):
                url = f"https://news.ycombinator.com/item?id={item['objectID']}"
            snippet = item.get("comment_text") or item.get("story_text") or item.get("snippet")
            published = _parse_dt(item.get("created_at") or item.get("created_at_i"))
            results.append(
                self._make_result(
                    request,
                    title=title,
                    url=url,
                    snippet=(snippet or "")[:500] or None,
                    publisher="Hacker News",
                    published_at=published,
                    raw_rank=idx + 1 + (request.page - 1) * request.result_limit,
                    domain="news.ycombinator.com",
                )
            )
        return results


def _as_list(raw: Any) -> list:
    if raw is None:
        return []
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        for key in ("hits", "results", "items", "data"):
            if key in raw and isinstance(raw[key], list):
                return raw[key]
        return [raw]
    if isinstance(raw, str):
        return [{"title": raw[:120], "story_text": raw}]
    return []


def _parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)):
        try:
            return datetime.utcfromtimestamp(value)
        except Exception:
            return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None
