"""
Retrieval Processing stage.

Takes a SearchExecutionReport and produces a cleaned, ranked list of
SearchResult objects ready for the Analyst.

Initial responsibilities (Phase 11):
- Flatten results
- Technical canonicalization (already done in Search layer, re-applied defensively)
- Simple ranking by priority of originating task + raw_rank
- Filter out FAILED executions' empty shells
"""

from __future__ import annotations

from collections import defaultdict
from typing import Optional

from src.models.search_models import (
    ResearchPlan,
    SearchExecutionReport,
    SearchExecutionStatus,
    SearchResult,
)
from src.search.dedup import technical_deduplicate


class RetrievalProcessor:
    """Deterministic post-retrieval processing."""

    def process(
        self,
        report: SearchExecutionReport,
        plan: Optional[ResearchPlan] = None,
    ) -> list[SearchResult]:
        # 1. Flatten successful / partial / no-result executions
        results: list[SearchResult] = []
        for execution in report.executions:
            if execution.status == SearchExecutionStatus.FAILED and not execution.results:
                continue
            results.extend(execution.results)

        # 2. Defensive technical dedup
        results = technical_deduplicate(results)

        # 3. Optional ranking boost from plan priorities
        if plan:
            priority_weight = {"HIGH": 0, "MEDIUM": 1000, "LOW": 2000}
            task_priority = {t.id: t.priority for t in plan.search_tasks}

            def sort_key(r: SearchResult) -> tuple:
                prio = task_priority.get(r.task_id, "MEDIUM")
                return (
                    priority_weight.get(prio, 1000),
                    r.raw_rank if r.raw_rank is not None else 9999,
                    r.retrieved_at.timestamp() if r.retrieved_at else 0,
                )

            results = sorted(results, key=sort_key)

        return results

    def group_by_family(
        self, results: list[SearchResult]
    ) -> dict[str, list[SearchResult]]:
        groups: dict[str, list[SearchResult]] = defaultdict(list)
        for r in results:
            groups[r.family or "unknown"].append(r)
        return dict(groups)

    def summary(self, report: SearchExecutionReport) -> str:
        """Human-readable execution summary for the Analyst prompt."""
        lines = [
            f"Run ID: {report.run_id}",
            f"Executions: {len(report.executions)} "
            f"(success={report.successful_count}, failed={report.failed_count})",
            "",
        ]
        for e in report.executions:
            lines.append(
                f"- [{e.family}] task={e.task_id[:8]}… "
                f"status={e.status.value} results={e.result_count} "
                f"pages={e.pages_fetched}"
                + (f" error={e.error_code}" if e.error_code else "")
            )
        return "\n".join(lines)