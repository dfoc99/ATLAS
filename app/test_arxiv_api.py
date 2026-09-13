"""Make one simple request to the arXiv API for connectivity checks."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path


DEFAULT_URL = "https://export.arxiv.org/api/query"
DEFAULT_QUERY = "all:electron"
DEFAULT_TIMEOUT = 60.0
ATOM_NS = "http://www.w3.org/2005/Atom"


def load_config() -> tuple[str, float]:
    """Read the arXiv endpoint and timeout from the project config."""
    config_path = Path(__file__).parent / "config" / "config.json"

    try:
        with config_path.open(encoding="utf-8") as config_file:
            config = json.load(config_file)
        arxiv = config["MCP"]["ARXIV"]
        return (
            arxiv.get("ARXIV_API_URL", DEFAULT_URL),
            float(arxiv.get("REQUEST_TIMEOUT", DEFAULT_TIMEOUT)),
        )
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return DEFAULT_URL, DEFAULT_TIMEOUT


def test_api(query: str, max_results: int, timeout: float, url: str) -> int:
    """Make one request and print a diagnostic summary."""
    params = urllib.parse.urlencode(
        {
            "search_query": query,
            "start": 0,
            "max_results": max_results,
            "sortBy": "relevance",
            "sortOrder": "descending",
        }
    )
    request = urllib.request.Request(
        f"{url}?{params}",
        headers={
            "User-Agent": "ATLAS-ArXiv-API-Test/1.0",
            "Accept": "application/atom+xml",
        },
    )

    print(f"Request: {request.full_url}")
    print(f"Timeout: {timeout:g}s")

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
            status = response.status
            content_type = response.headers.get("Content-Type", "unknown")
    except urllib.error.HTTPError as error:
        print(f"HTTP error: {error.code} {error.reason}")
        retry_after = error.headers.get("Retry-After")
        if retry_after:
            print(f"Retry-After: {retry_after}")
        return 1
    except urllib.error.URLError as error:
        print(f"Connection error: {error.reason}")
        return 1
    except TimeoutError:
        print(f"Timeout after {timeout:g}s")
        return 1

    try:
        root = ET.fromstring(body)
    except ET.ParseError as error:
        print(f"Invalid XML response: {error}")
        return 1

    entries = root.findall(f"{{{ATOM_NS}}}entry")
    print(f"HTTP status: {status}")
    print(f"Content-Type: {content_type}")
    print(f"Results: {len(entries)}")

    for entry in entries[:3]:
        title = entry.findtext(f"{{{ATOM_NS}}}title", default="")
        print(f"- {' '.join(title.split())}")

    return 0


def main() -> int:
    config_url, config_timeout = load_config()

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", default=DEFAULT_QUERY)
    parser.add_argument("--max-results", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=config_timeout)
    parser.add_argument("--url", default=config_url)
    args = parser.parse_args()

    if args.max_results < 1:
        parser.error("--max-results must be greater than zero")
    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero")

    return test_api(
        query=args.query,
        max_results=args.max_results,
        timeout=args.timeout,
        url=args.url,
    )


if __name__ == "__main__":
    sys.exit(main())
