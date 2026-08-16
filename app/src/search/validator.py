"""Deterministic plan validation – no LLM involved."""

from __future__ import annotations

from src.models.search_models import ResearchPlan, SearchExecutionConfig


class PlanValidationError(ValueError):
    """Raised when a ResearchPlan violates policy or schema constraints."""


def validate_plan(
    plan: ResearchPlan,
    config: SearchExecutionConfig | None = None,
) -> ResearchPlan:
    """
    Validate a ResearchPlan before it reaches the Search Executor.

    Checks:
    - At least one search task
    - Non-empty queries
    - Valid priorities
    - information_gain in [0, 1]
    - Task count under MAX_SEARCH_TASKS
    - Known source families (soft warning → hard fail for unknown)
    """
    cfg = config or SearchExecutionConfig()

    if not plan.search_tasks:
        raise PlanValidationError("Research plan contains no search tasks")

    if len(plan.search_tasks) > cfg.max_search_tasks:
        raise PlanValidationError(
            f"Too many search tasks: {len(plan.search_tasks)} > {cfg.max_search_tasks}"
        )

    allowed_families = {
        "arxiv",
        "github",
        "reddit",
        "hackernews",
        "gnews",
        "dev",
        "web",  # generic fallback
    }

    seen_ids: set[str] = set()
    for task in plan.search_tasks:
        if not task.query or not task.query.strip():
            raise PlanValidationError(f"Empty query for task {task.id}")

        if task.priority not in {"HIGH", "MEDIUM", "LOW"}:
            raise PlanValidationError(
                f"Invalid priority '{task.priority}' for task {task.id}"
            )

        if not (0.0 <= task.information_gain <= 1.0):
            raise PlanValidationError(
                f"Invalid information_gain {task.information_gain} for task {task.id}"
            )

        if task.family not in allowed_families:
            raise PlanValidationError(
                f"Unknown source family '{task.family}' for task {task.id}. "
                f"Allowed: {sorted(allowed_families)}"
            )

        if task.id in seen_ids:
            raise PlanValidationError(f"Duplicate task id: {task.id}")
        seen_ids.add(task.id)

    return plan