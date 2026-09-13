from __future__ import annotations

import asyncio
import os
import time
from collections import deque

import httpx
from fastmcp import FastMCP

OPENALEX_BASE_URL = "https://api.openalex.org"
# Optional but recommended by OpenAlex: puts requests in the "polite pool"
# for faster, more reliable responses. No registration required.
# https://docs.openalex.org/how-to-use-the-api/rate-limits-and-authentication
OPENALEX_MAILTO = os.environ.get("OPENALEX_MAILTO", "")

openalex_mcp = FastMCP("OpenAlex")


class RateLimiter:
    """Sliding-window limiter: at most `rate` calls per `period` seconds.

    Used to cap each tool at 20 requests/second regardless of how many
    concurrent callers invoke it.
    """

    def __init__(self, rate: int, period: float = 1.0) -> None:
        self.rate = rate
        self.period = period
        self._timestamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            while self._timestamps and now - self._timestamps[0] > self.period:
                self._timestamps.popleft()

            if len(self._timestamps) >= self.rate:
                sleep_for = self.period - (now - self._timestamps[0])
                if sleep_for > 0:
                    await asyncio.sleep(sleep_for)
                now = time.monotonic()
                while self._timestamps and now - self._timestamps[0] > self.period:
                    self._timestamps.popleft()

            self._timestamps.append(time.monotonic())


# One limiter per tool -> each tool gets its own 20 req/s budget.
_search_limiter = RateLimiter(rate=20, period=1.0)
_query_limiter = RateLimiter(rate=20, period=1.0)


def _clean_params(raw: dict) -> dict:
    params = {k: v for k, v in raw.items() if v is not None}
    if OPENALEX_MAILTO:
        params["mailto"] = OPENALEX_MAILTO
    return params


async def _get(path: str, params: dict) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(f"{OPENALEX_BASE_URL}{path}", params=params)
        resp.raise_for_status()
        return resp.json()


def _summarize_work(w: dict) -> dict:
    primary_location = w.get("primary_location") or {}
    source = primary_location.get("source") or {}
    return {
        "id": w.get("id"),
        "title": w.get("title"),
        "publication_year": w.get("publication_year"),
        "doi": w.get("doi"),
        "cited_by_count": w.get("cited_by_count"),
        "type": w.get("type"),
        "authors": [
            a.get("author", {}).get("display_name")
            for a in w.get("authorships", [])
        ],
        "venue": source.get("display_name"),
        "open_access_url": (w.get("open_access") or {}).get("oa_url"),
    }


@openalex_mcp.tool
async def search_works(
    query: str,
    sort: str | None = None,
    group_by: str | None = None,
    per_page: int = 10,
    page: int = 1,
) -> dict:
    """Simple URL-style search over OpenAlex works.

    Covers the core "simple URL" parameter surface: `search` (full-text,
    relevance-ranked matching across title/abstract/fulltext), `sort`
    (order results), and `group_by` (aggregate into buckets instead of
    returning individual works). Combine `sort` with `query` for
    ranked lists; use `group_by` alone or with `query` for aggregate counts.

    Args:
        query: Free-text search string, e.g. "microplastics".
        sort: Optional sort key, e.g. "cited_by_count:desc",
            "publication_date:desc". See:
            https://help.openalex.org/api/sorting
        group_by: Optional field to aggregate by instead of listing works,
            e.g. "publication_year", "type", "open_access.oa_status". See:
            https://help.openalex.org/api/grouping
            When set, the response returns bucket counts under "groups"
            instead of individual work summaries under "results".
        per_page: Results per page (max 200). Ignored when group_by is set.
        page: Page number, 1-indexed. Ignored when group_by is set.

    Docs: https://help.openalex.org/api/searching
    Rate limit: capped at 20 requests/second for this tool.
    """
    await _search_limiter.acquire()
    params = _clean_params(
        {
            "search": query,
            "sort": sort,
            "group_by": group_by,
            "per_page": per_page if not group_by else None,
            "page": page if not group_by else None,
        }
    )
    data = await _get("/works", params)

    if group_by:
        return {
            "count": data.get("meta", {}).get("count"),
            "group_by": group_by,
            "groups": data.get("group_by", []),
        }

    return {
        "count": data.get("meta", {}).get("count"),
        "page": page,
        "per_page": per_page,
        "results": [_summarize_work(w) for w in data.get("results", [])],
    }


@openalex_mcp.tool
async def query_works(
    filters: str | None = None,
    from_publication_date: str | None = None,
    to_publication_date: str | None = None,
    sort: str | None = None,
    per_page: int = 10,
    page: int = 1,
) -> dict:
    """Advanced structured query over OpenAlex works using filter expressions.

    Uses OpenAlex's `filter=` query language: comma-separated conditions are
    ANDed, pipe-separated values within one field are ORed, and numeric/date
    fields support comparison operators (>, <). Combine with `sort` to order
    results and `per_page`/`page` to paginate.

    Args:
        filters: Raw filter expression string, ANDed with the date-range
            params below if both are given. Examples:
            - "type:article"
            - "authorships.author.id:A5023888391"
            - "concepts.id:C41008148|C121332964"   (OR across concepts)
            - "cited_by_count:>100"
        from_publication_date: Convenience shortcut for
            "from_publication_date:YYYY-MM-DD" (inclusive lower bound).
        to_publication_date: Convenience shortcut for
            "to_publication_date:YYYY-MM-DD" (inclusive upper bound).
            Example combining both:
            https://api.openalex.org/works?filter=from_publication_date:2022-01-01,to_publication_date:2022-01-26
        sort: Sort key, e.g.:
            - "cited_by_count:desc"  -> highest citation count first
            - "publication_date:desc" -> most recent first
        per_page: Results per page (max 200).
        page: Page number, 1-indexed, for paging through results.

    Docs: https://help.openalex.org/api/filtering/
          https://help.openalex.org/api/sorting/
    Rate limit: capped at 20 requests/second for this tool.
    """
    await _query_limiter.acquire()

    filter_parts = []
    if filters:
        filter_parts.append(filters)
    if from_publication_date:
        filter_parts.append(f"from_publication_date:{from_publication_date}")
    if to_publication_date:
        filter_parts.append(f"to_publication_date:{to_publication_date}")

    if not filter_parts:
        raise ValueError(
            "Provide at least one of: filters, from_publication_date, "
            "to_publication_date."
        )

    params = _clean_params(
        {
            "filter": ",".join(filter_parts),
            "sort": sort,
            "per_page": per_page,
            "page": page,
        }
    )
    data = await _get("/works", params)
    return {
        "count": data.get("meta", {}).get("count"),
        "page": page,
        "per_page": per_page,
        "results": [_summarize_work(w) for w in data.get("results", [])],
    }


if __name__ == "__main__":
    openalex_mcp.run(transport="http")