"""Reddit source adapter."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.search_models import SearchRequest, SearchResult
from .base import BaseSearchAdapter


class RedditSearchAdapter(BaseSearchAdapter):
    family = "reddit"

    def search(self, request: SearchRequest) -> list[SearchResult]:
        tool = self._find_tool("reddit", "search_reddit", "reddit_search")
        if tool is None:
            return []

        args: dict[str, Any] = {
            "query": request.query,
            "limit": request.result_limit,
            "page": request.page,
        }
        raw = self._invoke_tool(tool, args)
        return self._normalize(raw, request)

    def _normalize(self, raw: Any, request: SearchRequest) -> list[SearchResult]:
        items = _as_list(raw)
        results: list[SearchResult] = []
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            title = item.get("title") or ""
            url = item.get("url") or item.get("permalink") or item.get("link") or ""
            if url and url.startswith("/"):
                url = f"https://reddit.com{url}"
            snippet = item.get("selftext") or item.get("body") or item.get("snippet")
            published = _parse_dt(item.get("created_utc") or item.get("created") or item.get("published_at"))
            subreddit = item.get("subreddit") or item.get("subreddit_name_prefixed")
            results.append(
                self._make_result(
                    request,
                    title=title,
                    url=url,
                    snippet=(snippet or "")[:500] or None,
                    publisher=f"r/{subreddit}" if subreddit else "reddit",
                    published_at=published,
                    raw_rank=idx + 1 + (request.page - 1) * request.result_limit,
                    domain="reddit.com",
                )
            )
        return results


def _as_list(raw: Any) -> list:
    if raw is None:
        return []
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        for key in ("data", "posts", "results", "children", "items"):
            if key in raw and isinstance(raw[key], list):
                return raw[key]
        return [raw]
    if isinstance(raw, str):
        return [{"title": raw[:120], "selftext": raw, "url": ""}]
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
