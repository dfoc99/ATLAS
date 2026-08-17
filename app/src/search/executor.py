"""
Deterministic MCP Search Executor.

Receives a validated ResearchPlan, converts each SearchTask into
SearchRequest(s), invokes the appropriate source adapter (with pagination,
retries, timeouts), normalizes results, performs technical deduplication,
and returns a SearchExecutionReport.
"""

from __future__ import annotations

import concurrent.futures
import logging
import time
import uuid
from datetime import datetime
from typing import Any, Optional

from src.models.search_models import (
    ResearchPlan,
    SearchExecution,
    SearchExecutionConfig,
    SearchExecutionReport,
    SearchExecutionStatus,
    SearchRequest,
    SearchResult,
    SearchTask,
)


from src.search.adapters import (
    ArxivSearchAdapter,
    DevSearchAdapter,
    GithubSearchAdapter,
    GoogleNewsSearchAdapter,
    HackerNewsSearchAdapter
)

from src.search.adapters import SOURCE_ADAPTERS, BaseSearchAdapter
from src.search.dedup import technical_deduplicate
from src.search.freshness import parse_freshness_window
from src.search.tool_registry import ToolRegistry
logger = logging.getLogger(__name__)

import sys

class MCPSearchExecutor:
    def __init__(
        self,
        tools: list[Any],
        config: Optional[SearchExecutionConfig] = None,
    ):
        self.tools = tools
        self.tool_registry = ToolRegistry(tools)
        self.config = config or SearchExecutionConfig()
        self._adapters: dict[str, BaseSearchAdapter] = {}
        self._build_adapters()
        print(50*"#")
        print("Tools Registry: \n\n",self.tool_registry)
        print("Adapters: \n\n",self._adapters['arxiv'])
        print(50*"#")
        sys.exit(0)
    
    def _build_adapters(self) -> None:
        registry = self.tool_registry

        self._adapters["arxiv"] = ArxivSearchAdapter(
            search_tool=registry.get("arxiv_search_arxiv"),
        )

        self._adapters["dev"] = DevSearchAdapter(
            search_tool=registry.get("dev_search_dev_articles"),
            get_article_tool=registry.get("dev_get_dev_article"),
        )

        self._adapters["github"] = GithubSearchAdapter(
            search_tool=registry.get("github_search_github_repositories"),
            get_file_tool=registry.get("github_get_github_file"),
        )

        self._adapters["gnews"] = GoogleNewsSearchAdapter(
            search_tool=registry.get("gnews_search_news"),
            top_headlines_tool=registry.get("gnews_top_headlines"),
        )

        self._adapters["hackernews"] = HackerNewsSearchAdapter(
            search_tool=registry.get("hackernews_search_hackernews"),
            get_stories_tool=registry.get(
                "hackernews_get_hackernews_stories"
            ),
            get_item_tool=registry.get(
                "hackernews_get_hackernews_item"
            ),
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def execute_plan(self, plan: ResearchPlan, run_id: Optional[str] = None) -> SearchExecutionReport:
        """Execute every SearchTask in the plan (parallel where independent)."""
        run_id = run_id or str(uuid.uuid4())
        tasks = plan.search_tasks

        # Sort by priority for nicer observability (execution still parallel)
        priority_order = {
            "HIGH": 0,
            "MEDIUM": 1,
            "LOW": 2
        }
        tasks = sorted(tasks, key=lambda t: priority_order.get(t.priority, 9))

        executions: list[SearchExecution] = []
        max_workers = min(self.config.max_concurrent_tasks, len(tasks) or 1)

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            future_map = {
                pool.submit(self._execute_task, task, run_id): task
                for task in tasks
            }
            for future in concurrent.futures.as_completed(future_map):
                task = future_map[future]
                try:
                    executions.append(future.result())
                except Exception as exc:
                    logger.exception("Unhandled error for task %s", task.id)
                    now = datetime.utcnow()
                    executions.append(
                        SearchExecution(
                            task_id=task.id,
                            request_id=str(uuid.uuid4()),
                            family=task.family,
                            status=SearchExecutionStatus.FAILED,
                            started_at=now,
                            completed_at=now,
                            error_code="UNHANDLED",
                            error_message=str(exc),
                        )
                    )

        return SearchExecutionReport(run_id=run_id, executions=executions)

    def execute_request(self, request: SearchRequest) -> SearchExecution:
        """Execute a single already-built SearchRequest (useful for tests)."""
        return self._run_with_pagination(request)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _execute_task(self, task: SearchTask, run_id: str) -> SearchExecution:
        request = self._task_to_request(task, run_id)
        return self._run_with_pagination(request)

    def _task_to_request(self, task: SearchTask, run_id: str) -> SearchRequest:
        published_after, published_before = parse_freshness_window(task.freshness_window)
        return SearchRequest(
            run_id=run_id,
            task_id=task.id,
            query=task.query.strip(),
            family=task.family,
            published_after=published_after,
            published_before=published_before,
            target_source_domains=list(task.target_source_domains),
            result_limit=self.config.max_results_per_task,
            page=1,
        )

    def _run_with_pagination(self, base_request: SearchRequest) -> SearchExecution:
        started = datetime.utcnow()
        all_results: list[SearchResult] = []
        pages_fetched = 0
        last_error: Optional[str] = None
        last_error_code: Optional[str] = None
        request_id = base_request.request_id

        adapter = self._adapters.get(base_request.family)
        if adapter is None:
            completed = datetime.utcnow()
            return SearchExecution(
                task_id=base_request.task_id,
                request_id=request_id,
                family=base_request.family,
                status=SearchExecutionStatus.FAILED,
                started_at=started,
                completed_at=completed,
                error_code="NO_ADAPTER",
                error_message=f"No adapter registered for family={base_request.family}",
            )

        for page in range(1, self.config.max_pages_per_task + 1):
            req = base_request.model_copy(update={"page": page, "request_id": request_id})
            page_results, err_code, err_msg = self._call_adapter_with_retry(adapter, req)
            pages_fetched += 1

            if err_code:
                last_error_code = err_code
                last_error = err_msg
                # On first-page hard failure → FAILED; later pages → PARTIAL
                if page == 1 and not all_results:
                    completed = datetime.utcnow()
                    return SearchExecution(
                        task_id=base_request.task_id,
                        request_id=request_id,
                        family=base_request.family,
                        status=SearchExecutionStatus.FAILED,
                        started_at=started,
                        completed_at=completed,
                        pages_fetched=pages_fetched,
                        error_code=err_code,
                        error_message=err_msg,
                    )
                break  # stop paging on error after we already have something

            if not page_results:
                break  # no more results

            all_results.extend(page_results)

            if len(all_results) >= self.config.max_results_per_task:
                all_results = all_results[: self.config.max_results_per_task]
                break

            # If the provider returned fewer than a full page, assume end
            if len(page_results) < self.config.max_results_per_task:
                break

        # Technical deduplication across pages
        all_results = technical_deduplicate(all_results)

        completed = datetime.utcnow()
        if not all_results:
            status = (
                SearchExecutionStatus.FAILED
                if last_error_code
                else SearchExecutionStatus.NO_RESULTS
            )
        elif last_error_code:
            status = SearchExecutionStatus.PARTIAL
        else:
            status = SearchExecutionStatus.SUCCESS

        return SearchExecution(
            task_id=base_request.task_id,
            request_id=request_id,
            family=base_request.family,
            status=status,
            started_at=started,
            completed_at=completed,
            result_count=len(all_results),
            results=all_results,
            pages_fetched=pages_fetched,
            error_code=last_error_code,
            error_message=last_error,
        )

    def _call_adapter_with_retry(
        self,
        adapter: BaseSearchAdapter,
        request: SearchRequest,
    ) -> tuple[list[SearchResult], Optional[str], Optional[str]]:
        last_exc: Optional[Exception] = None
        for attempt in range(1, self.config.max_retries + 2):  # +1 for the first try
            try:
                results = adapter.search(request)
                return results or [], None, None
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Adapter %s page %s attempt %s failed: %s",
                    adapter.family,
                    request.page,
                    attempt,
                    exc,
                )
                if attempt <= self.config.max_retries:
                    time.sleep(0.5 * attempt)  # simple linear back-off
        return [], "ADAPTER_ERROR", str(last_exc)