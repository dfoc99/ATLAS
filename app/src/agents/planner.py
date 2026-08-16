"""
Research Planner Agent.

Produces a structured ResearchPlan. Does NOT call any MCP tools.
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional
from uuid import uuid4

from crewai import Agent, LLM

from src.models.search_models import ResearchPlan, SearchTask


PLANNER_SYSTEM_HINT = """
    You are a Research Planner. Your only job is to design an efficient research plan.

    You must output a JSON object that matches this schema exactly:

    {
    "topic": "<string>",
    "planning_reason": "<short explanation of your overall approach>",
    "research_questions": ["<q1>", "<q2>", ...],
    "search_tasks": [
        {
        "id": "<uuid or short unique id>",
        "category_id": "<e.g. theoretical | implementation | community | industry | dx>",
        "family": "<one of: arxiv | github | reddit | hackernews | gnews | dev>",
        "query": "<concrete search query>",
        "priority": "<HIGH | MEDIUM | LOW>",
        "information_gain": <float 0-1>,
        "purpose": "<why this task exists>",
        "expected_information": "<what you hope to learn>",
        "freshness_window": "<e.g. 1y | 6m | 30d | 2024-01-01>",
        "target_source_domains": []
        }
    ]
    }

    Rules:
    - Prefer 6–18 tasks. Never exceed 25.
    - Cover multiple source families when the topic benefits from them.
    - Queries must be concrete and searchable (not vague).
    - Use HIGH only for the most critical information needs.
    - Do NOT invent results. Do NOT call tools. Only plan.
    - Output ONLY valid JSON. No markdown fences, no commentary.
    """


def create_planner_agent(llm: LLM) -> Agent:
    return Agent(
        role="Research Planner",
        goal="Design an efficient, multi-source research plan for the requested topic",
        backstory=(
            "You identify the information needed to answer a research question "
            "and translate those needs into concrete search tasks across academic, "
            "code, community, news, and developer-experience sources. "
            "You never execute searches yourself."
        ),
        llm=llm,
        verbose=True,
        allow_delegation=False,
    )


def build_planner_prompt(topic: str) -> str:
    return (
        f"{PLANNER_SYSTEM_HINT}\n\n"
        f"Topic to research: {topic}\n\n"
        "Produce the ResearchPlan JSON now."
    )


def plan_to_research_plan(raw: Any, topic: str) -> ResearchPlan:
    """
    Parse the Planner agent's raw output into a ResearchPlan.

    Tolerates common LLM formatting quirks (markdown fences, leading text).
    """
    text = _extract_text(raw)
    data = _parse_json(text)

    if not isinstance(data, dict):
        raise ValueError("Planner output is not a JSON object")

    tasks_raw = data.get("search_tasks") or data.get("tasks") or []
    tasks: list[SearchTask] = []
    for t in tasks_raw:
        if not isinstance(t, dict):
            continue
        try:
            tasks.append(
                SearchTask(
                    id=str(t.get("id") or uuid4()),
                    category_id=str(t.get("category_id") or "general"),
                    family=str(t.get("family") or "web").lower(),
                    query=str(t.get("query") or "").strip(),
                    priority=str(t.get("priority") or "MEDIUM"),
                    information_gain=float(t.get("information_gain") or 0.5),
                    purpose=str(t.get("purpose") or ""),
                    expected_information=str(t.get("expected_information") or ""),
                    freshness_window=str(t.get("freshness_window") or "1y"),
                    target_source_domains=list(t.get("target_source_domains") or []),
                )
            )
        except Exception:
            # Skip malformed individual tasks rather than failing the whole plan
            continue

    return ResearchPlan(
        topic=str(data.get("topic") or topic),
        search_tasks=tasks,
        research_questions=list(data.get("research_questions") or []),
        planning_reason=str(data.get("planning_reason") or ""),
        constraints=list(data.get("constraints") or []),
    )


def _extract_text(raw: Any) -> str:
    if raw is None:
        return ""
    if hasattr(raw, "raw"):
        return str(raw.raw)
    if hasattr(raw, "content"):
        return str(raw.content)
    return str(raw)


def _parse_json(text: str) -> Any:
    text = text.strip()
    # Strip markdown code fences if present
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    # Find the outermost { ... }
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    return json.loads(text)