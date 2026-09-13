"""ArXiv MCP search server."""

from __future__ import annotations

import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.error import HTTPError

from fastmcp import FastMCP
from src.config.config import config
from src.models.mcp_models import ArxivSearchInput


arxiv_mcp = FastMCP("ArXiv Search Server")
config_mcp = config.get("MCP")
arxiv_config = config_mcp.get("ARXIV")

# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------

_last_request_time = 0.0
_rate_limit_lock = threading.Lock()

MIN_INTERVAL = int(arxiv_config.get("MIN_INTERVAL"))
MAX_RETRIES = int(arxiv_config.get("MAX_RETRIES", 3))
BACKOFF_BASE = float(arxiv_config.get("BACKOFF_BASE", 3.0))
BACKOFF_MAX = float(arxiv_config.get("BACKOFF_MAX", 30.0))
REQUEST_TIMEOUT = float(arxiv_config.get("REQUEST_TIMEOUT", 240.0))


def _wait_for_rate_limit() -> None:
    """Ensure at least MIN_INTERVAL seconds between ArXiv API requests."""
    global _last_request_time

    with _rate_limit_lock:
        now = time.monotonic()
        elapsed = now - _last_request_time

        if elapsed < MIN_INTERVAL:
            time.sleep(MIN_INTERVAL - elapsed)

        _last_request_time = time.monotonic()


def _retry_after_seconds(error: HTTPError) -> float | None:
    """Parse Retry-After as seconds or an HTTP date."""
    value = error.headers.get("Retry-After") if error.headers else None

    if not value:
        return None

    try:
        return max(0.0, float(value))
    except ValueError:
        pass

    try:
        retry_at = parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            return None

        return max(
            0.0,
            (retry_at - datetime.now(timezone.utc)).total_seconds(),
        )
    except (TypeError, ValueError, OverflowError):
        return None


def _backoff_seconds(attempt: int) -> float:
    """Return capped exponential backoff for a retry attempt."""
    return min(
        BACKOFF_BASE * (2 ** (attempt - 1)),
        BACKOFF_MAX,
    )


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ARXIV_API_URL = arxiv_config.get("ARXIV_API_URL")
ATOM_NS = arxiv_config.get("ATOM_NS")
ARXIV_NS = arxiv_config.get("ARXIV_NS")


NS = {
    "atom": ATOM_NS,
    "arxiv": ARXIV_NS,
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _format_arxiv_date(value: Any, *, end_of_day: bool = False) -> str | None:
    """
    Convert a date-like value to ArXiv's submittedDate format.

    ArXiv expects:
        YYYYMMDDHHMMSS

    Examples:
        2025-01-01 -> 20250101000000
        2025-01-01 (upper bound) -> 20250101235959
    """
    if value is None:
        return None

    value = str(value).strip()

    if not value:
        return None

    # datetime/date ISO representation
    if "T" in value:
        value = value.split("T", 1)[0]

    if " " in value:
        value = value.split(" ", 1)[0]

    # Already YYYY-MM-DD
    if len(value) == 10 and value[4] == "-" and value[7] == "-":
        date_part = value.replace("-", "")

        if end_of_day:
            return f"{date_part}235959"

        return f"{date_part}000000"

    # Already YYYYMMDD
    if len(value) == 8 and value.isdigit():
        if end_of_day:
            return f"{value}235959"

        return f"{value}000000"

    return None


def _add_date_filters(
    query: str,
    published_after: Any = None,
    published_before: Any = None,
) -> str:
    """
    Add ArXiv submittedDate range filters to an existing search query.
    """
    filters: list[str] = []

    after = _format_arxiv_date(published_after)
    before = _format_arxiv_date(published_before, end_of_day=True)

    if after:
        filters.append(f"submittedDate:[{after} TO 99991231235959]")

    if before:
        filters.append(f"submittedDate:[00000101000000 TO {before}]")

    if not filters:
        return query

    # A single range is enough, but using AND keeps the logic explicit.
    return f"({query}) AND " + " AND ".join(filters)


def _text(
    element: ET.Element | None,
    default: str = "",
) -> str:
    """Safely extract and normalize XML text."""
    if element is None or element.text is None:
        return default

    return " ".join(element.text.split())


def _extract_links(entry: ET.Element) -> tuple[str, str]:
    """
    Extract the canonical abstract page and PDF URL from an ArXiv entry.
    """
    abstract_url = ""
    pdf_url = ""

    for link in entry.findall("atom:link", NS):
        href = link.get("href", "")
        rel = link.get("rel", "")
        link_type = link.get("type", "")

        if not href:
            continue

        if rel == "alternate":
            abstract_url = href

        elif link_type == "application/pdf" or "pdf" in rel.lower():
            pdf_url = href

    return abstract_url, pdf_url


def _extract_arxiv_id(id_url: str) -> str:
    """Extract the ArXiv identifier from the Atom id URL."""
    if not id_url:
        return ""

    marker = "/abs/"

    if marker in id_url:
        return id_url.split(marker, 1)[1]

    return id_url.rstrip("/").split("/")[-1]


def _parse_entry(entry: ET.Element) -> dict[str, Any]:
    """Convert an ArXiv Atom entry into a structured dictionary."""
    title = _text(entry.find("atom:title", NS), "No title")
    summary = _text(entry.find("atom:summary", NS), "No abstract available")

    published_raw = _text(entry.find("atom:published", NS))
    updated_raw = _text(entry.find("atom:updated", NS))

    published = published_raw[:10] if published_raw else None
    updated = updated_raw[:10] if updated_raw else None

    authors: list[str] = []

    for author in entry.findall("atom:author", NS):
        name = _text(author.find("atom:name", NS))

        if name:
            authors.append(name)

    categories = [
        category.get("term")
        for category in entry.findall("atom:category", NS)
        if category.get("term")
    ]

    id_url = _text(entry.find("atom:id", NS))
    arxiv_id = _extract_arxiv_id(id_url)

    abstract_url, pdf_url = _extract_links(entry)

    # Fallbacks for malformed/incomplete Atom responses.
    if not abstract_url and arxiv_id:
        abstract_url = f"https://arxiv.org/abs/{arxiv_id}"

    if not pdf_url and arxiv_id:
        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"

    return {
        "title": title,
        "authors": authors,
        "summary": summary,
        "abstract": summary,
        "published": published,
        "published_at": published_raw or None,
        "updated": updated,
        "arxiv_id": arxiv_id,
        "id": abstract_url or id_url,
        "url": abstract_url or id_url,
        "pdf_url": pdf_url,
        "categories": categories,
    }


# ---------------------------------------------------------------------------
# MCP tool
# ---------------------------------------------------------------------------


@arxiv_mcp.tool()
def search_arxiv(input: ArxivSearchInput) -> list[dict[str, Any]]:
    """
    Search ArXiv using the official ArXiv API.

    Returns structured paper records containing:
    - title
    - authors
    - abstract
    - publication date
    - ArXiv ID
    - categories
    - abstract URL
    - PDF URL

    Requests are rate-limited to one request every three seconds.
    """
    _wait_for_rate_limit()

    query = input.query.strip()

    if not query:
        return []

    max_results = max(1, min(int(input.max_results), 20))

    start = max(0, int(getattr(input, "start", 0)))

    sort_by = getattr(input, "sort_by", "relevance") or "relevance"
    sort_order = getattr(input, "sort_order", "descending") or "descending"

    # Protect the API from unsupported values.
    allowed_sort_by = {
        "relevance",
        "lastUpdatedDate",
        "submittedDate",
    }

    allowed_sort_order = {
        "ascending",
        "descending",
    }

    if sort_by not in allowed_sort_by:
        sort_by = "relevance"

    if sort_order not in allowed_sort_order:
        sort_order = "descending"

    query = _add_date_filters(
        query,
        published_after=getattr(input, "published_after", None),
        published_before=getattr(input, "published_before", None),
    )

    params = {
        "search_query": query,
        "start": start,
        "max_results": max_results,
        "sortBy": sort_by,
        "sortOrder": sort_order,
    }

    url = f"{ARXIV_API_URL}?{urllib.parse.urlencode(params)}"

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "ArxivSearchMCP/1.0",
            "Accept": "application/atom+xml",
        },
    )

    for attempt in range(1, MAX_RETRIES + 2):
        try:
            with urllib.request.urlopen(
                request,
                timeout=REQUEST_TIMEOUT,
            ) as response:
                xml_data = response.read()
            break
        except HTTPError as exc:
            if exc.code != 429 or attempt > MAX_RETRIES:
                return [
                    {
                        "error": (
                            "Error fetching from ArXiv API: "
                            f"HTTP Error {exc.code}: {exc.reason}"
                        ),
                        "query": query,
                    }
                ]

            delay = _retry_after_seconds(exc)
            if delay is None:
                delay = _backoff_seconds(attempt)

            time.sleep(min(delay, BACKOFF_MAX))
        except TimeoutError as exc:
            return [
                {
                    "error": (
                        "Error fetching from ArXiv API: "
                        f"request timed out after {REQUEST_TIMEOUT:.0f} seconds"
                    ),
                    "query": query,
                }
            ]
        except Exception as exc:
            return [
                {
                    "error": f"Error fetching from ArXiv API: {exc}",
                    "query": query,
                }
            ]
    else:
        return [
            {
                "error": "Error fetching from ArXiv API: retries exhausted.",
                "query": query,
            }
        ]

    try:
        root = ET.fromstring(xml_data)

    except ET.ParseError as exc:
        return [
            {
                "error": f"Invalid XML returned by ArXiv API: {exc}",
                "query": query,
            }
        ]

    entries = root.findall("atom:entry", NS)
    print("Number of Entries: \n", len(entries))

    if not entries:
        return []

    return [_parse_entry(entry) for entry in entries]