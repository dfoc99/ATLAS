from fastmcp import FastMCP
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import time
import threading
from app.src.models.mcp_models import ArxivSearchInput
from app.src.config.config import config

arxiv_mcp = FastMCP("ArXiv Search Server")

# ---------- Rate limiting (1 request every 3 seconds) ----------
_last_request_time = 0.0
_rate_limit_lock = threading.Lock()
MIN_INTERVAL = 3.0  # seconds


def _wait_for_rate_limit():
    """Ensure at least MIN_INTERVAL seconds between requests."""
    global _last_request_time
    with _rate_limit_lock:
        now = time.time()
        elapsed = now - _last_request_time
        if elapsed < MIN_INTERVAL:
            time.sleep(MIN_INTERVAL - elapsed)
        _last_request_time = time.time()
# ---------------------------------------------------------------

mcp = config.get("MCP")

@arxiv_mcp.tool()
def search_arxiv(input: ArxivSearchInput) -> str:
    """
        Search arXiv for academic papers using the official ArXiv API.
        Rate-limited to 1 request every 3 seconds.
        Returns titles, authors, abstracts, arXiv IDs, categories and PDF links.
    """
    _wait_for_rate_limit()

    base_url = "https://export.arxiv.org/api/query"
    params = {
            "search_query": input.query,
            "start": 0,
            "max_results": input.max_results,
            "sortBy": input.sort_by,
            "sortOrder": input.sort_order,
        }
    
    url = f"{base_url}?{urllib.parse.urlencode(params)}"

    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            xml_data = response.read()
    except Exception as e:
        return f"Error fetching from ArXiv API: {str(e)}"

    # ---------- XML Parsing ----------
    root = ET.fromstring(xml_data)

    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "arxiv": "http://arxiv.org/schemas/atom",
    }

    entries = root.findall("atom:entry", ns)

    if not entries:
        return "No papers found for the given query."

    results = []
    for i, entry in enumerate(entries, 1):
        # Title
        title_elem = entry.find("atom:title", ns)
        title = title_elem.text.strip().replace("\n", " ") if title_elem is not None else "No title"

        # Abstract / Summary
        summary_elem = entry.find("atom:summary", ns)
        summary = (
            summary_elem.text.strip().replace("\n", " ")
            if summary_elem is not None
            else "No abstract available"
        )

        # Published date
        published_elem = entry.find("atom:published", ns)
        published = published_elem.text[:10] if published_elem is not None else "Unknown"

        # Authors
        authors = [
            a.find("atom:name", ns).text
            for a in entry.findall("atom:author", ns)
            if a.find("atom:name", ns) is not None
        ]
        authors_str = ", ".join(authors[:6])
        if len(authors) > 6:
            authors_str += " et al."

        # arXiv ID and links
        id_elem = entry.find("atom:id", ns)
        id_url = id_elem.text if id_elem is not None else ""
        arxiv_id = id_url.split("/abs/")[-1] if "/abs/" in id_url else "unknown"
        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"

        # Categories
        categories = [
            c.get("term")
            for c in entry.findall("atom:category", ns)
            if c.get("term")
        ]
        cats_str = ", ".join(categories) if categories else "N/A"

        # Build readable result
        results.append(
            f"**{i}. {title}**\n"
            f"Authors: {authors_str}\n"
            f"Published: {published} | Categories: {cats_str}\n"
            f"arXiv ID: {arxiv_id}\n"
            f"Abstract: {summary[:450]}{'...' if len(summary) > 450 else ''}\n"
            f"PDF: {pdf_url}\n"
            f"Abstract page: {id_url}\n"
        )

    return "\n---\n".join(results)
