from __future__ import annotations

import asyncio
import os
import time
from collections import deque

import httpx
from fastmcp import FastMCP

SEMANTIC_SCHOLAR_BASE_URL = "https://api.semanticscholar.org/graph/v1"
# Optional but recommended by Semantic Scholar: an API key raises your rate
# limit substantially (from a shared, low, unauthenticated pool to a
# dedicated per-key allowance). Request one at:
# https://www.semanticscholar.org/product/api#api-key
SEMANTIC_SCHOLAR_API_KEY = os.environ.get("SEMANTIC_SCHOLAR_API_KEY", "")

# Without a key, S2 asks for roughly 1 request/second, shared across all
# unauthenticated traffic. With a key you can safely go faster (their docs
# mention up to 10 req/s on some endpoints). We default conservatively and
# let an operator with a key raise this via env var.
_DEFAULT_RATE = 10 if SEMANTIC_SCHOLAR_API_KEY else 20
SEMANTIC_SCHOLAR_RATE = int(os.environ.get("SEMANTIC_SCHOLAR_RATE", _DEFAULT_RATE))

DEFAULT_FIELDS = (
    "title,year,authors,venue,externalIds,citationCount,"
    "publicationDate,abstract,openAccessPdf,fieldsOfStudy"
)

semantic_scholar_mcp = FastMCP("SemanticScholar")


class RateLimiter:
    """Sliding-window limiter: at most `rate` calls per `period` seconds.

    Used to cap each tool at SEMANTIC_SCHOLAR_RATE requests/second regardless
    of how many concurrent callers invoke it.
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


# One limiter per tool -> each tool gets its own req/s budget.
_search_limiter = RateLimiter(rate=SEMANTIC_SCHOLAR_RATE, period=10.0)
_query_limiter = RateLimiter(rate=SEMANTIC_SCHOLAR_RATE, period=10.0)


def _clean_params(raw: dict) -> dict:
    return {k: v for k, v in raw.items() if v is not None}


def _headers() -> dict:
    headers = {}
    if SEMANTIC_SCHOLAR_API_KEY:
        headers["x-api-key"] = SEMANTIC_SCHOLAR_API_KEY
    return headers


async def _get(path: str, params: dict) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            f"{SEMANTIC_SCHOLAR_BASE_URL}{path}",
            params=params,
            headers=_headers(),
        )
        resp.raise_for_status()
        return resp.json()


def _summarize_paper(p: dict) -> dict:
    external_ids = p.get("externalIds") or {}
    open_access = p.get("openAccessPdf") or {}
    return {
        "id": p.get("paperId"),
        "title": p.get("title"),
        "year": p.get("year"),
        "publication_date": p.get("publicationDate"),
        "doi": external_ids.get("DOI"),
        "arxiv_id": external_ids.get("ArXiv"),
        "cited_by_count": p.get("citationCount"),
        "authors": [a.get("name") for a in (p.get("authors") or [])],
        "venue": p.get("venue"),
        "fields_of_study": p.get("fieldsOfStudy"),
        "abstract": p.get("abstract"),
        "open_access_url": open_access.get("url"),
    }


@semantic_scholar_mcp.tool
async def search_papers(
    query: str,
    year: str | None = None,
    fields_of_study: str | None = None,
    sort: str | None = None,
    fields: str | None = None,
    limit: int = 10,
    offset: int = 0,
) -> dict:
    """Relevance-ranked keyword search over Semantic Scholar papers.

    Wraps `GET /paper/search`, S2's standard search endpoint: free-text
    `query` matched against title/abstract, ranked by relevance (or by
    `sort` if given). Good for "find papers about X" style lookups.

    Args:
        query: Free-text search string, e.g. "large language model reasoning".
        year: Optional year filter, either a single year "2023" or a range
            "2020-2023" (open-ended ranges like "2020-" are also allowed).
        fields_of_study: Optional comma-separated S2 field-of-study filter,
            e.g. "Computer Science,Mathematics".
        sort: Optional sort key, e.g. "citationCount:desc",
            "publicationDate:desc". Omit for plain relevance ranking.
        fields: Comma-separated response fields. Defaults to a useful
            summary set (title, year, authors, venue, citation count,
            abstract, open-access PDF link, etc). See:
            https://api.semanticscholar.org/api-docs/graph#tag/Paper-Data/operation/get_graph_paper_search
        limit: Results per page (max 100).
        offset: Pagination offset into the result set.

    Docs: https://api.semanticscholar.org/api-docs/graph
    Rate limit: capped at SEMANTIC_SCHOLAR_RATE requests/second for this tool
    (1/s without an API key, higher with one).
    """
    await _search_limiter.acquire()
    params = _clean_params(
        {
            "query": query,
            "year": year,
            "fieldsOfStudy": fields_of_study,
            "sort": sort,
            "fields": fields or DEFAULT_FIELDS,
            "limit": limit,
            "offset": offset,
        }
    )
    data = await _get("/paper/search", params)
    return {
        "total": data.get("total"),
        "offset": data.get("offset", offset),
        "next": data.get("next"),
        "results": [_summarize_paper(p) for p in data.get("data", [])],
    }


@semantic_scholar_mcp.tool
async def query_papers(
    query: str,
    publication_date_start: str | None = None,
    publication_date_end: str | None = None,
    venue: str | None = None,
    fields_of_study: str | None = None,
    min_citation_count: int | None = None,
    open_access_pdf: bool | None = None,
    sort: str | None = None,
    fields: str | None = None,
    limit: int = 100,
    token: str | None = None,
) -> dict:
    """Advanced bulk query over Semantic Scholar papers with structured filters.

    Wraps `GET /paper/search/bulk`, S2's filterable bulk-retrieval endpoint.
    `query` supports boolean search syntax (+required, -excluded, "exact
    phrase", | for OR, * for prefix match) rather than plain relevance
    ranking, and results can be filtered and sorted before paging with a
    continuation `token`. This is the endpoint to reach for "give me
    everything matching these conditions, most recent first" style needs,
    e.g. tracking new papers on a topic.

    Args:
        query: Boolean-syntax search string, e.g.
            '"large language model" + (reasoning | alignment)'.
        publication_date_start: Inclusive lower bound, "YYYY-MM-DD" (also
            accepts "YYYY-MM" or "YYYY").
        publication_date_end: Inclusive upper bound, same format.
        venue: Optional comma-separated venue filter, e.g.
            "Nature,NeurIPS".
        fields_of_study: Optional comma-separated field-of-study filter,
            e.g. "Computer Science".
        min_citation_count: Optional minimum citation count.
        open_access_pdf: If true, only return papers with a free PDF.
        sort: Sort key, one of "paperId", "publicationDate", or
            "citationCount", each optionally suffixed ":asc" or ":desc",
            e.g. "publicationDate:desc" for newest first.
        fields: Comma-separated response fields. Defaults to a useful
            summary set. See:
            https://api.semanticscholar.org/api-docs/graph#tag/Paper-Data/operation/get_graph_paper_search_bulk
        limit: Max results to return in this call (endpoint returns up to
            1000 per page internally; this trims the page down if smaller).
        token: Continuation token from a previous call's response, used to
            fetch the next page of the same query.

    Docs: https://api.semanticscholar.org/api-docs/graph
    Rate limit: capped at SEMANTIC_SCHOLAR_RATE requests/second for this tool
    (1/s without an API key, higher with one).
    """
    await _query_limiter.acquire()

    publication_date_filter = None
    if publication_date_start or publication_date_end:
        publication_date_filter = (
            f"{publication_date_start or ''}:{publication_date_end or ''}"
        )

    params = _clean_params(
        {
            "query": query,
            "publicationDateOrYear": publication_date_filter,
            "venue": venue,
            "fieldsOfStudy": fields_of_study,
            "minCitationCount": min_citation_count,
            "openAccessPdf": "" if open_access_pdf else None,
            "sort": sort,
            "fields": fields or DEFAULT_FIELDS,
            "token": token,
        }
    )
    data = await _get("/paper/search/bulk", params)
    results = [_summarize_paper(p) for p in data.get("data", [])][:limit]
    return {
        "total": data.get("total"),
        "next_token": data.get("token"),
        "results": results,
    }


if __name__ == "__main__":
    semantic_scholar_mcp.run(transport="http")