"""arXiv source adapter."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.search_models import SearchRequest, SearchResult

from .base import BaseSearchAdapter


class ArxivSearchAdapter(BaseSearchAdapter):
    family = "arxiv"
    def __init__(self, search_tool: Any):
        self.search_tool = search_tool

    def search(self, request: SearchRequest) -> list[SearchResult]:
        tool = self._find_tool(
            "arxiv",
            "search_arxiv",
            "arxiv_search",
        )

        if tool is None:
            # Graceful degradation: don't crash the entire search plan.
            return []

        input_args: dict[str, Any] = {
            "query": request.query,
            "max_results": request.result_limit,
            "start": (request.page - 1) * request.result_limit,
            "sort_by": "relevance",
            "sort_order": "descending",
        }

        if request.published_after:
            input_args["published_after"] = request.published_after.date().isoformat()

        if request.published_before:
            input_args["published_before"] = request.published_before.date().isoformat()

        # search_arxiv(input: ArxivSearchInput)
        raw = self._invoke_tool(
            tool,
            {
                "input": input_args,
            },
        )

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

            # Skip structured API errors.
            if item.get("error"):
                continue

            title = (
                item.get("title")
                or item.get("name")
                or ""
            ).strip()

            if not title:
                continue

            # Prefer the abstract page as the canonical SearchResult URL.
            # The PDF remains available in raw data.
            url = (
                item.get("url")
                or item.get("id")
                or item.get("pdf_url")
                or item.get("link")
                or ""
            )

            snippet = (
                item.get("summary")
                or item.get("abstract")
                or item.get("snippet")
            )

            published = _parse_dt(
                item.get("published_at")
                or item.get("published")
                or item.get("updated")
            )

            results.append(
                self._make_result(
                    request,
                    title=title,
                    url=url,
                    snippet=snippet,
                    publisher="arXiv",
                    published_at=published,
                    raw_rank=(
                        idx
                        + 1
                        + (request.page - 1) * request.result_limit
                    ),
                    domain="arxiv.org",
                )
            )

        return results


def _as_list(raw: Any) -> list[dict[str, Any]]:
    """
    Normalize the MCP result into a list of dictionaries.

    The ArXiv MCP tool should return a list directly, but this remains
    defensive in case the MCP transport wraps it.
    """
    if raw is None:
        return []

    if isinstance(raw, list):
        return [
            item
            for item in raw
            if isinstance(item, dict)
        ]

    if isinstance(raw, dict):
        # Handle common MCP/result wrappers.
        for key in (
            "results",
            "entries",
            "papers",
            "items",
            "data",
        ):
            value = raw.get(key)

            if isinstance(value, list):
                return [
                    item
                    for item in value
                    if isinstance(item, dict)
                ]

        # A single result.
        if "title" in raw:
            return [raw]

    return []


def _parse_dt(value: Any) -> datetime | None:
    """Parse ISO/date values into datetime objects."""
    if value is None:
        return None

    if isinstance(value, datetime):
        return value

    text = str(value).strip()

    if not text:
        return None

    try:
        return datetime.fromisoformat(
            text.replace("Z", "+00:00")
        )
    except ValueError:
        pass

    # ArXiv commonly gives dates such as:
    # 2025-01-15
    try:
        return datetime.strptime(
            text[:10],
            "%Y-%m-%d",
        )
    except ValueError:
        return None