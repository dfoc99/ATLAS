"""Technical URL canonicalization and deduplication (Search layer only)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from src.models.search_models import SearchResult

# Tracking / noise parameters that should not affect identity
_STRIP_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "source",
    "si",  # Spotify etc.
}


def canonicalize_url(url: str) -> str:
    """
    Produce a stable canonical form of a URL for technical deduplication.

    - Lowercases scheme + host
    - Removes trailing slash (except root)
    - Strips common tracking query parameters
    - Sorts remaining query parameters
    - Drops fragment
    """
    if not url:
        return ""

    try:
        parsed = urlparse(url.strip())
    except Exception:
        return url.strip().lower()

    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    # Filter & sort query
    qs = parse_qs(parsed.query, keep_blank_values=False)
    cleaned = {
        k: v
        for k, v in qs.items()
        if k.lower() not in _STRIP_PARAMS
    }
    query = urlencode(sorted(cleaned.items()), doseq=True)

    return urlunparse((scheme, netloc, path, "", query, ""))


def technical_deduplicate(results: list[SearchResult]) -> list[SearchResult]:
    """
    Remove exact technical duplicates while preserving order (first wins).

    Identity key = canonical_url (falls back to raw url).
    Does NOT perform semantic / story-level clustering.
    """
    seen: set[str] = set()
    unique: list[SearchResult] = []

    for r in results:
        key = r.canonical_url or canonicalize_url(r.url) or r.url
        if not key:
            unique.append(r)
            continue
        if key in seen:
            continue
        seen.add(key)
        # Ensure the field is populated for downstream
        if not r.canonical_url:
            r.canonical_url = key
        unique.append(r)

    return unique