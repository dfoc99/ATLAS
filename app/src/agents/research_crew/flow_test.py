import asyncio
from typing import Dict
from pydantic import BaseModel, Field
from crewai import Agent, LLM
from crewai.flow.flow import Flow, listen, start
from src.config.config import config
from langfuse import observe
import json

# ---------- State ----------
from dataclasses import dataclass
from typing import Optional


@dataclass
class ResearchInstructions:
    """
    Additional instructions supplied independently from the planner's
    base system prompt.
    """
    focus: list[str] = None
    constraints: list[str] | None = None
    priorities: list[str] | None = None
    excluded_topics: list[str] | None = None

    def to_prompt(self) -> str:
        sections = []

        if self.focus:
            sections.append(
                f"Additional research focus:\n{self.focus}"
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

        return "\n\n".join(sections)
    
class PreviousInput(BaseModel):
    previous_message: str = ""


class Query(BaseModel):
    text: str
    fallbacks: list[str] = Field(default_factory=list)


class Plan(BaseModel):
    queries: list[Query] = Field(default_factory=list)
    namespaces: list[str] = Field(default_factory=list)
    budget: dict[str, int] = Field(default_factory=dict)

class ToolsRegistry(BaseModel):
    available_tools: dict[str, list[str]] = Field(default_factory=dict)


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
    research_instructions: ResearchInstructions = Field(default_factory=ResearchInstructions)
    plan: Plan = Field(default_factory=Plan)
    tools: ToolsRegistry = Field(default_factory=ToolsRegistry)
    results: list[SearchResult] = Field(default_factory=list)
    feedback: Feedback = Field(default_factory=Feedback)
    


# ---------- Flow ----------

class MultiSourceResearchFlow(Flow[ResearchFlowState]):

    llm = LLM(
        model="gpt-5-nano",
        timeout=120,
        max_retries=3,
        api_key=config.get("OPENAI_API_KEY"),
    )

    def __init__(self, mcp_tools: list):
        super().__init__()

        self.mcp_tools = mcp_tools
        self.tools_by_ns = self._group_tools(mcp_tools)

        self.state.tools = ToolsRegistry(
            available_tools={
                namespace: [tool.name for tool in tools]
                for namespace, tools in self.tools_by_ns.items()
                if tools
            }
        )
        
        self.state.research_instructions = ResearchInstructions(
            focus=["Agentic, AI, LLMs, OpenAI, Anthropic, Gemini"],
            constraints=[],
            priorities=[],
            excluded_topics=[]
        )

    def _group_tools(self, tools: list) -> Dict[str, list]:
        groups = {
            "arxiv": [],
            "github": [],
            "hackernews": [],
            "gnews": [],
            "dev": [],
        }
        for tool in tools:
            name = tool.name.lower()
            for namespace in groups:
                if name.startswith(f"{namespace}_") or namespace in name:
                    groups[namespace].append(tool)
                    break
        return groups
        

plan = Plan(
    queries=[
        Query(
            text="agentic AI LLM autonomy definitions and examples",
            fallbacks=[
                "definition of agentic AI in language models",
                "autonomous LLMs and goal-directed action",
            ],
        ),
        Query(
            text="OpenAI agentic AI tool-use LLMs planning architecture",
            fallbacks=[
                "OpenAI papers on agents and planning in LLMs",
                "OpenAI tool-use LLM architecture",
            ],
        ),
        Query(
            text="Anthropic Constitutional AI agentic safety and capabilities arXiv",
            fallbacks=[
                "Anthropic safety papers agentic AI",
                "Constitutional AI arXiv",
            ],
        ),
        Query(
            text="Gemini AI agent capabilities planning tool use arXiv blog",
            fallbacks=[
                "Google Gemini agent capabilities",
                "Gemini AI architecture",
            ],
        ),
        Query(
            text="Evaluation benchmarks for agentic LLMs, safety risk assessment",
            fallbacks=[
                "agentic LLM benchmarks",
                "AI alignment evaluation frameworks",
            ],
        ),
        Query(
            text="Tool-using LLM agents: Auto-GPT LangChain Agents Toolformer comparative review",
            fallbacks=[
                "Auto-GPT",
                "LangChain Agents",
                "Toolformer",
            ],
        ),
    ],
    namespaces=["web"],
    budget={"web": 8},
)

print(plan.queries)
print(plan.namespaces)

from src.models.mcp_models import ArxivSearchInput
from datetime import date
    
archive_search_input = ArxivSearchInput(
    query="agentic AI LLM autonomy definitions and examples",
    max_results=10,
    published_after=date(2026, 8, 1)
)

print(archive_search_input.query)
from src.mcp.arxiv.server import search_arxiv

results = search_arxiv(archive_search_input)
print(json.dumps(results,indent=4))
print("!")

final = [result["title"] for result in results]
print("\n-".join(final))

# from typing import Any

# class AdapterArxhiv:
#     def __init__(self, arxive_search_input: ArxivSearchInput):
#         self.arxive_search_input = arxive_search_input
#         self.results: list[dict[str, Any]]
#         self.titles: list[str]
#         self.urls: list[str]
        
#     def search_adapter(self)->list[dict[str, Any]]:
#         _results = search_arxiv(self.arxive_search_input)
#         self.results = _results
#         print(json.dumps(_results,indent=4))
#         return _results
        
#     def _show_titles(self):
#         titles = [result["title"] for result in self.results]
#         self.titles = titles
#         message = "\n".join(titles)
#         print("Titles: \n",message,"\n")

#     def _show_urls(self):
#         urls = [result["pdf_url"] for result in self.results]
#         self.urls = urls
#         message = "\n".join(urls)
#         print("Urls: \n",message,"\n")
        
#     def _get_pages(self):
#         self._show_titles()
#         self._show_urls()

# adapter = AdapterArxhiv(archive_search_input)
# adapter.search_adapter()
# adapter._get_pages()