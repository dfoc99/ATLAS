from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from urllib.parse import urlparse

import requests

from src.config.config import config

logger = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (PDFResolver; +research pipeline)"

UNPAYWALL_EMAIL = config.get("UNPAYWALL_EMAIL", "")
CORE_API_KEY = config.get("CORE_API_KEY", "")

CORE_BASE_URL = "https://api.core.ac.uk/v3"
UNPAYWALL_BASE_URL = "https://api.unpaywall.org/v2"


@dataclass
class ResolvedPDF:
    content: bytes
    source: str  # which strategy found it, for logging/debugging


class PDFNotFoundError(Exception):
    pass


class PDFResolver:
    """Resolve a downloadable PDF for a work, trying strategies in order:

    1. Known direct-download host patterns (arXiv, bioRxiv/medRxiv, Zenodo,
       or any URL that already ends in .pdf) applied to the OpenAlex OA URL.
    2. Unpaywall, keyed by DOI -> best_oa_location.url_for_pdf.
    3. CORE API, keyed by DOI -> /works/{id}/download.
    4. Last resort: fetch the raw OpenAlex oa_url as-is (may be a landing
       page rather than a PDF; caller should sanity-check the bytes).

    Raises PDFNotFoundError if nothing worked.
    """

    def __init__(self, session: requests.Session | None = None, timeout: int = 60):
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        self.timeout = timeout

    # ---------- public entry point ----------

    def resolve(self, doi: str | None, oa_url: str | None) -> ResolvedPDF:
        doi = self._normalize_doi(doi)

        if oa_url:
            direct_url = self._resolve_direct_pdf_url(oa_url)
            if direct_url:
                pdf = self._try_fetch(direct_url)
                if pdf:
                    return ResolvedPDF(pdf, "direct-host-pattern")

        if doi:
            pdf_url = self._unpaywall_pdf_url(doi)
            if pdf_url:
                pdf = self._try_fetch(pdf_url)
                if pdf:
                    return ResolvedPDF(pdf, "unpaywall")

        if doi:
            pdf = self._core_download(doi)
            if pdf:
                return ResolvedPDF(pdf, "core")

        if oa_url:
            pdf = self._try_fetch(oa_url)
            if pdf:
                return ResolvedPDF(pdf, "oa_url-fallback")

        raise PDFNotFoundError(f"No PDF found for doi={doi!r} oa_url={oa_url!r}")

    # ---------- strategy 1: known host patterns ----------

    def _resolve_direct_pdf_url(self, oa_url: str) -> str | None:
        """Try pattern-matching oa_url as-is, then again after following
        redirects (many OpenAlex oa_urls are doi.org links that redirect
        to the real host, e.g. doi.org/... -> zenodo.org/records/...).
        """
        direct = self._known_host_pdf_url(oa_url)
        if direct:
            return direct

        final_url = self._resolve_redirect_url(oa_url)
        if final_url and final_url != oa_url:
            direct = self._known_host_pdf_url(final_url)
            if direct:
                return direct
        return None

    def _resolve_redirect_url(self, url: str) -> str | None:
        """Follow redirects without downloading the body, return final URL."""
        try:
            resp = self.session.get(
                url, timeout=self.timeout, allow_redirects=True, stream=True
            )
            resp.close()
            return resp.url
        except requests.RequestException as exc:
            logger.debug(f"Redirect resolution failed for {url}: {exc}")
            return None

    def _known_host_pdf_url(self, url: str) -> str | None:
        host = urlparse(url).netloc.lower()

        if url.lower().endswith(".pdf"):
            return url

        if "arxiv.org" in host:
            m = re.search(r"arxiv\.org/(?:abs|pdf)/([\w.\-/]+?)(?:v\d+)?/?$", url)
            if m:
                return f"https://arxiv.org/pdf/{m.group(1)}.pdf"

        if "biorxiv.org" in host or "medrxiv.org" in host:
            m = re.search(r"content/(10\.\d{4,9}/[^v/?#]+)(v\d+)?", url)
            if m:
                doi_part = m.group(1)
                version = m.group(2) or "v1"
                domain = "biorxiv.org" if "biorxiv" in host else "medrxiv.org"
                return f"https://www.{domain}/content/{doi_part}{version}.full.pdf"

        if "zenodo.org" in host:
            m = re.search(r"zenodo\.org/records?/(\d+)", url)
            if m:
                record = self._zenodo_record_pdf(m.group(1))
                if record:
                    return record

        return None

    def _zenodo_record_pdf(self, record_id: str) -> str | None:
        try:
            resp = self.session.get(
                f"https://zenodo.org/api/records/{record_id}", timeout=self.timeout
            )
            resp.raise_for_status()
            files = resp.json().get("files", [])
            for f in files:
                key = f.get("key", "")
                if key.lower().endswith(".pdf"):
                    return f.get("links", {}).get("self")
        except requests.RequestException as exc:
            logger.debug(f"Zenodo lookup failed for {record_id}: {exc}")
        return None

    # ---------- strategy 2: Unpaywall ----------

    def _unpaywall_pdf_url(self, doi: str) -> str | None:
        if not UNPAYWALL_EMAIL:
            logger.warning("UNPAYWALL_EMAIL not configured; skipping Unpaywall")
            return None
        try:
            resp = self.session.get(
                f"{UNPAYWALL_BASE_URL}/{doi}",
                params={"email": UNPAYWALL_EMAIL},
                timeout=self.timeout,
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            data = resp.json()
            best = data.get("best_oa_location") or {}
            if best.get("url_for_pdf"):
                return best["url_for_pdf"]
            for loc in data.get("oa_locations", []) or []:
                if loc.get("url_for_pdf"):
                    return loc["url_for_pdf"]
        except requests.RequestException as exc:
            logger.debug(f"Unpaywall lookup failed for {doi}: {exc}")
        return None

    # ---------- strategy 3: CORE ----------

    def _core_download(self, doi: str) -> bytes | None:
        if not CORE_API_KEY:
            logger.warning("CORE_API_KEY not configured; skipping CORE")
            return None
        headers = {"Authorization": f"Bearer {CORE_API_KEY}"}
        try:
            search_resp = self.session.get(
                f"{CORE_BASE_URL}/search/works",
                params={"q": f'doi:"{doi}"', "limit": 1},
                headers=headers,
                timeout=self.timeout,
            )
            search_resp.raise_for_status()
            results = search_resp.json().get("results", [])
            if not results:
                return None
            core_id = results[0].get("id")
            if not core_id:
                return None

            download_resp = self.session.get(
                f"{CORE_BASE_URL}/works/{core_id}/download",
                headers=headers,
                timeout=self.timeout,
            )
            download_resp.raise_for_status()
            if self._looks_like_pdf(download_resp.content):
                return download_resp.content
        except requests.RequestException as exc:
            logger.debug(f"CORE lookup failed for {doi}: {exc}")
        return None

    # ---------- helpers ----------

    def _try_fetch(self, url: str) -> bytes | None:
        try:
            resp = self.session.get(url, timeout=self.timeout, allow_redirects=True)
            resp.raise_for_status()
            if self._looks_like_pdf(resp.content):
                return resp.content
            logger.debug(f"Fetched {url} but content is not a PDF")
        except requests.RequestException as exc:
            logger.debug(f"Fetch failed for {url}: {exc}")
        return None

    @staticmethod
    def _looks_like_pdf(content: bytes) -> bool:
        return content[:5] == b"%PDF-"

    @staticmethod
    def _normalize_doi(doi: str | None) -> str | None:
        if not doi:
            return None
        return doi.replace("https://doi.org/", "").replace("http://doi.org/", "").strip()