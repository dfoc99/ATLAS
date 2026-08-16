"""GitHub source adapter."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.search_models import SearchRequest, SearchResult
from .base import BaseSearchAdapter


class GithubSearchAdapter(BaseSearchAdapter):
    family = "github"

    def search(self, request: SearchRequest) -> list[SearchResult]:
        tool = self._find_tool("github", "search_github", "github_search", "gh_search")
        if tool is None:
            return []

        args: dict[str, Any] = {
            "query": request.query,
            "per_page": request.result_limit,
            "page": request.page,
        }
        if request.published_after:
            # GitHub search syntax: created:>YYYY-MM-DD
            args["query"] = f"{request.query} created:>{request.published_after.date().isoformat()}"

        raw = self._invoke_tool(tool, args)
        return self._normalize(raw, request)

    def _normalize(self, raw: Any, request: SearchRequest) -> list[SearchResult]:
        items = _as_list(raw)
        results: list[SearchResult] = []
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            title = item.get("full_name") or item.get("name") or item.get("title") or ""
            url = item.get("html_url") or item.get("url") or ""
            snippet = item.get("description") or item.get("snippet")
            published = _parse_dt(
                item.get("created_at") or item.get("pushed_at") or item.get("updated_at")
            )
            results.append(
                self._make_result(
                    request,
                    title=title,
                    url=url,
                    snippet=snippet,
                    publisher=item.get("owner", {}).get("login") if isinstance(item.get("owner"), dict) else None,
                    published_at=published,
                    raw_rank=idx + 1 + (request.page - 1) * request.result_limit,
                    domain="github.com",
                )
            )
        return results


def _as_list(raw: Any) -> list:
    if raw is None:
        return []
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        for key in ("items", "results", "repositories", "data"):
            if key in raw and isinstance(raw[key], list):
                return raw[key]
        return [raw]
    if isinstance(raw, str):
        return [{"name": raw[:120], "description": raw, "html_url": ""}]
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
