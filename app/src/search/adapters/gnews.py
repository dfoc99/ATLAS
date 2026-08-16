"""Google News / industry news source adapter."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.search_models import SearchRequest, SearchResult
from .base import BaseSearchAdapter


class GoogleNewsSearchAdapter(BaseSearchAdapter):
    family = "gnews"

    def search(self, request: SearchRequest) -> list[SearchResult]:
        tool = self._find_tool("gnews", "google_news", "news_search", "search_news")
        if tool is None:
            return []

        args: dict[str, Any] = {
            "query": request.query,
            "max": request.result_limit,
            "page": request.page,
        }
        if request.published_after:
            args["from"] = request.published_after.date().isoformat()
        if request.published_before:
            args["to"] = request.published_before.date().isoformat()

        raw = self._invoke_tool(tool, args)
        return self._normalize(raw, request)

    def _normalize(self, raw: Any, request: SearchRequest) -> list[SearchResult]:
        items = _as_list(raw)
        results: list[SearchResult] = []
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            title = item.get("title") or ""
            url = item.get("url") or item.get("link") or ""
            snippet = item.get("description") or item.get("content") or item.get("snippet")
            published = _parse_dt(item.get("publishedAt") or item.get("published_at") or item.get("pubDate"))
            publisher = None
            src = item.get("source")
            if isinstance(src, dict):
                publisher = src.get("name")
            elif isinstance(src, str):
                publisher = src
            results.append(
                self._make_result(
                    request,
                    title=title,
                    url=url,
                    snippet=snippet,
                    publisher=publisher,
                    published_at=published,
                    raw_rank=idx + 1 + (request.page - 1) * request.result_limit,
                )
            )
        return results


def _as_list(raw: Any) -> list:
    if raw is None:
        return []
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        for key in ("articles", "results", "items", "data"):
            if key in raw and isinstance(raw[key], list):
                return raw[key]
        return [raw]
    if isinstance(raw, str):
        return [{"title": raw[:120], "description": raw}]
    return []


def _parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None
