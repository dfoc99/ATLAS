"""Developer resources (docs, tutorials, DX) source adapter."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.search_models import SearchRequest, SearchResult
from .base import BaseSearchAdapter


class DevSearchAdapter(BaseSearchAdapter):
    family = "dev"

    def search(self, request: SearchRequest) -> list[SearchResult]:
        tool = self._find_tool("dev", "devto", "dev_search", "docs_search", "web_search")
        if tool is None:
            return []

        args: dict[str, Any] = {
            "query": request.query,
            "limit": request.result_limit,
            "page": request.page,
        }
        if request.target_source_domains:
            args["domains"] = request.target_source_domains

        raw = self._invoke_tool(tool, args)
        return self._normalize(raw, request)

    def _normalize(self, raw: Any, request: SearchRequest) -> list[SearchResult]:
        items = _as_list(raw)
        results: list[SearchResult] = []
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            title = item.get("title") or item.get("name") or ""
            url = item.get("url") or item.get("link") or item.get("html_url") or ""
            snippet = item.get("description") or item.get("snippet") or item.get("body")
            published = _parse_dt(item.get("published_at") or item.get("created_at") or item.get("date"))
            results.append(
                self._make_result(
                    request,
                    title=title,
                    url=url,
                    snippet=snippet,
                    publisher=item.get("publisher") or item.get("site"),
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
        for key in ("results", "articles", "items", "data", "posts"):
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
