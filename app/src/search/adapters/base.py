"""Base adapter interface for source-specific MCP tool invocation."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Optional
from urllib.parse import urlparse

from src.models.search_models import SearchRequest, SearchResult
from src.search.dedup import canonicalize_url


class BaseSearchAdapter(ABC):
    """
    One adapter per source family.

    Responsibilities:
    - Select the correct MCP tool(s)
    - Map SearchRequest → tool arguments
    - Normalize raw tool output → list[SearchResult]
    - Handle provider-specific quirks (pagination params, date formats, …)
    """

    family: str = "base"

    def __init__(self, tools: list[Any]):
        """
        tools: list of MCP tool objects (from MCPServerAdapter).
        Each tool is expected to have .name and a callable interface
        compatible with CrewAI / LangChain style (.run / .invoke / __call__).
        """
        self.tools = tools
        self._tool_by_name = {getattr(t, "name", "").lower(): t for t in tools}

    def _find_tool(self, *name_fragments: str) -> Any | None:
        """Return the first tool whose name contains any of the fragments."""
        for frag in name_fragments:
            frag = frag.lower()
            for name, tool in self._tool_by_name.items():
                if frag in name:
                    return tool
        return None

    def _invoke_tool(self, tool: Any, arguments: dict[str, Any]) -> Any:
        """Best-effort invocation across common tool interfaces."""
        if tool is None:
            raise RuntimeError(f"No tool available for family={self.family}")

        # CrewAI / LangChain style
        if hasattr(tool, "run"):
            return tool.run(**arguments)
        if hasattr(tool, "invoke"):
            return tool.invoke(**arguments)
        if callable(tool):
            return tool(**arguments)
        raise RuntimeError(f"Tool {getattr(tool, 'name', tool)} is not callable")

    @abstractmethod
    def search(self, request: SearchRequest) -> list[SearchResult]:
        """Execute one page of search and return normalized results."""
        ...

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    def _make_result(
        self,
        request: SearchRequest,
        *,
        title: str,
        url: str,
        snippet: Optional[str] = None,
        publisher: Optional[str] = None,
        published_at: Optional[datetime] = None,
        raw_rank: Optional[int] = None,
        domain: Optional[str] = None,
    ) -> SearchResult:
        if not domain and url:
            try:
                domain = urlparse(url).netloc.lower()
            except Exception:
                domain = ""

        return SearchResult(
            run_id=request.run_id,
            task_id=request.task_id,
            request_id=request.request_id,
            query=request.query,
            title=title or "(no title)",
            url=url or "",
            snippet=snippet,
            publisher=publisher,
            domain=domain or "",
            published_at=published_at,
            retrieved_at=datetime.utcnow(),
            raw_rank=raw_rank,
            family=self.family,
            canonical_url=canonicalize_url(url) if url else "",
        )
