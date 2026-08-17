"""GitHub source adapter."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.search_models import SearchRequest, SearchResult

from .base import BaseSearchAdapter


class GithubSearchAdapter(BaseSearchAdapter):
    family = "github"
    def __init__(
        self,
        search_tool: Any,
        get_file_tool: Any
    ):
        self.search_tool = search_tool
        self.get_file_tool = get_file_tool
        
    def search(self, request: SearchRequest) -> list[SearchResult]:
        tool = self._find_tool(
            "github",
            "search_github_repositories",
            "search_github",
            "github_search",
            "gh_search",
        )

        if tool is None:
            return []

        query = request.query

        if request.published_after:
            # GitHub repository search syntax.
            query = (
                f"{query} "
                f"created:>{request.published_after.date().isoformat()}"
            )

        args: dict[str, Any] = {
            "query": query,
            "per_page": request.result_limit,
            "page": request.page,
        }

        # Pass these through when SearchRequest exposes them.
        language = getattr(request, "language", None)
        if language:
            args["language"] = language

        sort = getattr(request, "sort", None)
        if sort:
            args["sort"] = sort

        raw = self._invoke_tool(tool, args)

        return self._normalize(raw, request)

    def _normalize(
        self,
        raw: Any,
        request: SearchRequest,
    ) -> list[SearchResult]:
        items = _as_list(raw)

        results: list[SearchResult] = []

        for index, item in enumerate(items):
            if not isinstance(item, dict):
                continue

            title = (
                item.get("full_name")
                or item.get("name")
                or item.get("title")
                or ""
            )

            url = item.get("html_url") or item.get("url") or ""

            # Don't expose malformed results with no usable title/URL.
            if not title or not url:
                continue

            snippet = item.get("description") or item.get("snippet")

            published = _parse_dt(
                item.get("created_at")
                or item.get("published_at")
            )

            owner = item.get("owner")
            publisher = (
                owner.get("login")
                if isinstance(owner, dict)
                else None
            )

            raw_rank = (
                index
                + 1
                + (request.page - 1) * request.result_limit
            )

            results.append(
                self._make_result(
                    request,
                    title=title,
                    url=url,
                    snippet=snippet,
                    publisher=publisher,
                    published_at=published,
                    raw_rank=raw_rank,
                    domain="github.com",
                )
            )

        return results


def _as_list(raw: Any) -> list[dict[str, Any]]:
    """Normalize supported GitHub search response shapes."""

    if raw is None:
        return []

    if isinstance(raw, list):
        return [
            item
            for item in raw
            if isinstance(item, dict)
        ]

    if not isinstance(raw, dict):
        return []

    for key in ("items", "results", "repositories"):
        value = raw.get(key)

        if isinstance(value, list):
            return [
                item
                for item in value
                if isinstance(item, dict)
            ]

    # Some service implementations may return {"data": {"items": [...]}}.
    data = raw.get("data")

    if isinstance(data, dict):
        for key in ("items", "results", "repositories"):
            value = data.get(key)

            if isinstance(value, list):
                return [
                    item
                    for item in value
                    if isinstance(item, dict)
                ]

    return []


def _parse_dt(value: Any) -> datetime | None:
    """Parse an ISO-8601 datetime without allowing malformed values through."""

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