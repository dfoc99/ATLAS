from __future__ import annotations

import os
from datetime import datetime
from typing import Any
from xml.etree import ElementTree as ET

import httpx


ARXIV_API_URL = "https://export.arxiv.org/api/query"
ATOM_NS = "http://www.w3.org/2005/Atom"

DEFAULT_MAX_RESULTS = 10
DEFAULT_MAX_ALLOWED_RESULTS = 50
DEFAULT_TIMEOUT_SECONDS = 20.0
DEFAULT_USER_AGENT = "technical-content-mcp/0.3.0"


class ArxivError(Exception):
    """Base exception for ArXiv service errors."""


class ArxivValidationError(ArxivError):
    """Raised when an ArXiv request contains invalid parameters."""


class ArxivUpstreamError(ArxivError):
    """Raised when the ArXiv API cannot fulfill a request."""


def _text(element: ET.Element | None) -> str | None:
    """Extract normalized text from an XML element."""

    if element is None:
        return None

    value = " ".join(
        "".join(element.itertext()).split()
    )

    return value or None


def _date(value: str | None) -> str | None:
    """Normalize an ISO-8601 date/datetime."""

    if not value:
        return None

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        ).isoformat()

    except ValueError:
        # Preserve the original value if ArXiv changes
        # the date representation.
        return value


def _parse_entry(entry: ET.Element) -> dict[str, Any]:
    """Convert one ArXiv Atom entry into a stable dictionary."""

    entry_id = _text(
        entry.find(
            f"{{{ATOM_NS}}}id"
        )
    )

    abstract_url = entry_id
    pdf_url: str | None = None

    for link in entry.findall(
        f"{{{ATOM_NS}}}link"
    ):
        href = link.attrib.get("href")

        if not href:
            continue

        if link.attrib.get("rel") == "alternate":
            abstract_url = href

        if (
            link.attrib.get("title") == "pdf"
            or link.attrib.get("type") == "application/pdf"
        ):
            pdf_url = href

    arxiv_id = (
        entry_id.rstrip("/").rsplit("/", 1)[-1]
        if entry_id
        else None
    )

    authors = [
        author
        for author in (
            _text(
                element.find(
                    f"{{{ATOM_NS}}}name"
                )
            )
            for element in entry.findall(
                f"{{{ATOM_NS}}}author"
            )
        )
        if author
    ]

    categories = [
        category
        for category in (
            element.attrib.get("term")
            for element in entry.findall(
                f"{{{ATOM_NS}}}category"
            )
        )
        if category
    ]

    abstract = _text(
        entry.find(
            f"{{{ATOM_NS}}}summary"
        )
    )

    return {
        "arxiv_id": arxiv_id,
        "title": _text(
            entry.find(
                f"{{{ATOM_NS}}}title"
            )
        ),
        "abstract": abstract,
        "summary": abstract,
        "authors": authors,
        "published": _date(
            _text(
                entry.find(
                    f"{{{ATOM_NS}}}published"
                )
            )
        ),
        "updated": _date(
            _text(
                entry.find(
                    f"{{{ATOM_NS}}}updated"
                )
            )
        ),
        "arxiv_url": abstract_url,
        "url": abstract_url,
        "pdf_url": pdf_url,
        "categories": categories,
        "publisher": "arXiv",
    }


def _get_int_env(
    name: str,
    default: int,
) -> int:
    """Read a positive integer configuration value."""

    value = os.getenv(name)

    if value is None:
        return default

    try:
        parsed = int(value)
    except ValueError as exc:
        raise ArxivValidationError(
            f"{name} must be an integer."
        ) from exc

    if parsed < 1:
        raise ArxivValidationError(
            f"{name} must be greater than 0."
        )

    return parsed


def _get_float_env(
    name: str,
    default: float,
) -> float:
    """Read a positive float configuration value."""

    value = os.getenv(name)

    if value is None:
        return default

    try:
        parsed = float(value)
    except ValueError as exc:
        raise ArxivValidationError(
            f"{name} must be a number."
        ) from exc

    if parsed <= 0:
        raise ArxivValidationError(
            f"{name} must be greater than 0."
        )

    return parsed


async def search(
    query: str,
    *,
    max_results: int = DEFAULT_MAX_RESULTS,
    start: int = 0,
    sort_by: str = "relevance",
    sort_order: str = "descending",
) -> dict[str, Any]:
    """
    Search the official ArXiv API.

    Returns a stable structured response:

        {
            "source": "arXiv",
            "query": "...",
            "start": 0,
            "max_results": 10,
            "results": [...]
        }
    """

    maximum = _get_int_env(
        "ARXIV_MAX_RESULTS",
        DEFAULT_MAX_ALLOWED_RESULTS,
    )

    _validate_search_params(
        query=query,
        max_results=max_results,
        start=start,
        maximum=maximum,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    normalized_query = query.strip()

    params = {
        "search_query": normalized_query,
        "start": start,
        "max_results": max_results,
        "sortBy": sort_by,
        "sortOrder": sort_order,
    }

    timeout = _get_float_env(
        "ARXIV_TIMEOUT_SECONDS",
        DEFAULT_TIMEOUT_SECONDS,
    )

    user_agent = os.getenv(
        "ARXIV_USER_AGENT",
        DEFAULT_USER_AGENT,
    )

    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            headers={
                "User-Agent": user_agent,
            },
        ) as client:
            response = await client.get(
                ARXIV_API_URL,
                params=params,
            )

            response.raise_for_status()

    except httpx.TimeoutException as exc:
        raise ArxivUpstreamError(
            "Timed out contacting arXiv."
        ) from exc

    except httpx.HTTPStatusError as exc:
        raise ArxivUpstreamError(
            "arXiv returned HTTP "
            f"{exc.response.status_code}."
        ) from exc

    except httpx.RequestError as exc:
        raise ArxivUpstreamError(
            "Could not connect to arXiv."
        ) from exc

    try:
        root = ET.fromstring(
            response.content
        )

    except ET.ParseError as exc:
        raise ArxivUpstreamError(
            "arXiv returned malformed XML."
        ) from exc

    entries = root.findall(
        f"{{{ATOM_NS}}}entry"
    )

    return {
        "source": "arXiv",
        "query": normalized_query,
        "start": start,
        "max_results": max_results,
        "sort_by": sort_by,
        "sort_order": sort_order,
        "count": len(entries),
        "results": [
            _parse_entry(entry)
            for entry in entries
        ],
    }


def _validate_search_params(
    *,
    query: str,
    max_results: int,
    start: int,
    maximum: int,
    sort_by: str,
    sort_order: str,
) -> None:
    """Validate ArXiv search parameters."""

    if not isinstance(query, str) or not query.strip():
        raise ArxivValidationError(
            "query must be non-empty."
        )

    if (
        not isinstance(max_results, int)
        or isinstance(max_results, bool)
        or not 1 <= max_results <= maximum
    ):
        raise ArxivValidationError(
            "max_results must be between "
            f"1 and {maximum}."
        )

    if (
        not isinstance(start, int)
        or isinstance(start, bool)
        or start < 0
    ):
        raise ArxivValidationError(
            "start must be >= 0."
        )

    valid_sort_by = {
        "relevance",
        "lastUpdatedDate",
        "submittedDate",
    }

    if sort_by not in valid_sort_by:
        raise ArxivValidationError(
            "sort_by must be one of: "
            + ", ".join(sorted(valid_sort_by))
        )

    valid_sort_orders = {
        "ascending",
        "descending",
    }

    if sort_order not in valid_sort_orders:
        raise ArxivValidationError(
            "sort_order must be either "
            "'ascending' or 'descending'."
        )