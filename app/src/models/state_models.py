"""Flow state for the multi-source research pipeline."""

from __future__ import annotations
from typing import Any
from pydantic import BaseModel, Field

TOPIC = "Agentic Frameworks, Agents, LLMs, Generative AI"


class ResearchInstructions(BaseModel):
    focus: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    priorities: list[str] = Field(default_factory=list)
    excluded_topics: list[str] = Field(default_factory=list)
    results_per_search: int = Field(default=10, ge=1)
    
    def to_prompt(self) -> str:
        sections = []

        if self.focus:
            sections.append(
                "Additional research focus:\n"
                + "\n".join(f"- {x}" for x in self.focus)
            )

        if self.constraints:
            sections.append(
                "Additional constraints:\n"
                + "\n".join(f"- {x}" for x in self.constraints)
            )

        if self.priorities:
            sections.append(
                "Additional priorities:\n"
                + "\n".join(f"- {x}" for x in self.priorities)
            )

        if self.excluded_topics:
            sections.append(
                "Topics to avoid:\n"
                + "\n".join(f"- {x}" for x in self.excluded_topics)
            )

        sections.append(
            f"Number of search results:\n"
            f"- The Plan should only return up to {self.results_per_search} search results."
        )

        return "\n\n".join(sections)


class PreviousInput(BaseModel):
    previous_message: str = ""

    def to_prompt(self) -> str:
        return self.previous_message


class Plan(BaseModel):
    tool_name: str = Field(default_factory=str)
    parameters: dict[str, Any] = Field(default_factory=dict)


class ListPlans(BaseModel):
    plans: list[Plan] = Field(default_factory=list)


class Tool(BaseModel):
    name: str
    description: str
    tool_schema: dict[str, Any]


class ToolsList(BaseModel):
    tools_list: list[Tool] = Field(default_factory=list)
    def __len__(self) -> int:
        return len(self.tools_list)

class SearchResult(BaseModel):
    namespace: str
    query: str
    results: list[dict] = Field(default_factory=list)

    success: bool
    attempts: int = 1
    fallback_used: bool = False
    error: str | None = None


class Feedback(BaseModel):
    feedback: str = ""


class ResearchFlowState(BaseModel):
    research_instructions: ResearchInstructions = Field(
        default_factory=ResearchInstructions
    )
    list_plans: ListPlans = Field(default_factory=ListPlans)
    tools: ToolsList = Field(default_factory=ToolsList)
    results: list[SearchResult] = Field(default_factory=list)
    feedback: Feedback = Field(default_factory=Feedback)
