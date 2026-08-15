from typing import Dict, List
from pydantic import BaseModel, Field
from crewai import Agent, LLM
from crewai.flow.flow import Flow, listen, start, and_
from crewai_tools import MCPServerAdapter
from app.src.config.config import config


TOPIC = "Agentic Frameworks, Agents, LLMs, Generative AI"

# ---------- State ----------
class ResearchState(BaseModel):
    topic: str = TOPIC

    # Per-source raw outputs
    arxiv: str = ""
    github: str = ""
    reddit: str = ""
    hackernews: str = ""
    gnews: str = ""
    dev: str = ""

    # Downstream
    analysis: str = ""
    report: str = ""


# ---------- Flow ----------
class MultiSourceResearchFlow(Flow[ResearchState]):

    llm = LLM(
        model="gpt-5-nano",
        timeout=120,
        max_retries=3,
        api_key=config.get("OPENAI_API_KEY"),
    )

    def __init__(self, mcp_tools: list):
        super().__init__()
        self.mcp_tools = mcp_tools
        # Pre-group tools by namespace for convenience
        self.tools_by_ns = self._group_tools(mcp_tools)

    def _group_tools(self, tools: list) -> Dict[str, list]:
        groups = {
            "arxiv": [], "github": [], "reddit": [],
            "hackernews": [], "gnews": [], "dev": []
        }
        for t in tools:
            name = t.name.lower()
            for ns in groups:
                if name.startswith(f"{ns}_") or ns in name:
                    groups[ns].append(t)
                    break
        return groups

    def _make_source_agent(self, namespace: str, role: str, focus: str) -> Agent:
        """Factory for a specialized source agent."""
        return Agent(
            role=role,
            goal=f"Extract the most relevant insights about '{self.state.topic}' from {namespace} sources. Focus: {focus}",
            backstory=(
                f"You are a specialist researcher who only uses {namespace} tools. "
                f"You understand the unique signal of this source and ignore noise."
            ),
            tools=self.tools_by_ns.get(namespace, []),
            llm=self.llm,
            verbose=True,
        )

    # ------------------------------------------------------------------
    # PARALLEL SOURCE LANES
    # ------------------------------------------------------------------

    @start()
    def arxiv_lane(self):
        agent = self._make_source_agent(
            "arxiv",
            "Academic Research Specialist",
            "theoretical advances, papers, benchmarks, and novel architectures"
        )
        result = agent.kickoff(
            f"Research the latest academic work on: {self.state.topic}\n"
            "Prioritize 2024–2026 papers. Summarize key contributions, methods, and open problems."
        )
        self.state.arxiv = result.raw
        return "arxiv_done"

    @start()
    def github_lane(self):
        agent = self._make_source_agent(
            "github",
            "Open Source Intelligence Analyst",
            "repositories, frameworks, stars, recent commits, and implementation patterns"
        )
        result = agent.kickoff(
            f"Find the most important GitHub activity related to: {self.state.topic}\n"
            "Focus on popular frameworks, emerging libraries, and notable code patterns."
        )
        self.state.github = result.raw
        return "github_done"

    @start()
    def reddit_lane(self):
        agent = self._make_source_agent(
            "reddit",
            "Practitioner Community Analyst",
            "real-world usage, pain points, comparisons, and practitioner opinions"
        )
        result = agent.kickoff(
            f"Gather practitioner discussions about: {self.state.topic}\n"
            "Focus on what developers actually struggle with, prefer, and recommend."
        )
        self.state.reddit = result.raw
        return "reddit_done"

    @start()
    def hackernews_lane(self):
        agent = self._make_source_agent(
            "hackernews",
            "Tech Trend Scout",
            "high-signal tech community discussions and emerging narratives"
        )
        result = agent.kickoff(
            f"Find the strongest Hacker News signal around: {self.state.topic}\n"
            "Capture recurring themes, controversies, and early trend indicators."
        )
        self.state.hackernews = result.raw
        return "hackernews_done"

    @start()
    def gnews_lane(self):
        agent = self._make_source_agent(
            "gnews",
            "Industry & Societal Impact Analyst",
            "business adoption, regulation, economic and societal implications"
        )
        result = agent.kickoff(
            f"Research mainstream and industry news about: {self.state.topic}\n"
            "Focus on business impact, regulation, funding, and real-world consequences."
        )
        self.state.gnews = result.raw
        return "gnews_done"

    @start()
    def dev_lane(self):
        agent = self._make_source_agent(
            "dev",
            "Developer Experience Researcher",
            "documentation, tutorials, tooling, and practical developer resources"
        )
        result = agent.kickoff(
            f"Find the best developer-facing material on: {self.state.topic}\n"
            "Focus on docs quality, tutorials, and tools that improve DX."
        )
        self.state.dev = result.raw
        return "dev_done"

    # ------------------------------------------------------------------
    # CONVERGENCE
    # ------------------------------------------------------------------

    @listen(and_(arxiv_lane, github_lane, reddit_lane, hackernews_lane, gnews_lane, dev_lane))
    def analyze(self):
        """All lanes finished → synthesize."""
        analyst = Agent(
            role="Senior Research Analyst",
            goal="Synthesize multi-source research into coherent, non-redundant insights",
            backstory=(
                "You excel at combining academic, code, community, and industry signals "
                "into a single clear narrative. You highlight agreements, contradictions, "
                "and the strongest evidence."
            ),
            llm=self.llm,
            verbose=True,
        )

        prompt = f"""
            Topic: {self.state.topic}

            === arXiv (academic) ===
            {self.state.arxiv}

            === GitHub (code & implementations) ===
            {self.state.github}

            === Reddit (practitioners) ===
            {self.state.reddit}

            === Hacker News (tech community) ===
            {self.state.hackernews}

            === Google News (industry & society) ===
            {self.state.gnews}

            === Developer resources ===
            {self.state.dev}

            Synthesize the above into a structured analysis:
            1. Key technical advances
            2. Most important open-source projects / frameworks
            3. Practitioner pain points & consensus
            4. Industry / societal implications
            5. Emerging trends & open questions
            6. Notable contradictions between sources
        """
        result = analyst.kickoff(prompt)
        self.state.analysis = result.raw
        return self.state.analysis

    @listen(analyze)
    def edit(self):
        editor = Agent(
            role="Technical Editor & Report Writer",
            goal="Produce a polished, well-structured final research report",
            backstory="You turn dense analysis into clear, scannable reports for technical audiences.",
            llm=self.llm,
            verbose=True,
        )

        result = editor.kickoff(
            f"Write a final research report on '{self.state.topic}' based on this analysis:\n\n"
            f"{self.state.analysis}\n\n"
            "Use clear headings, bullet points where helpful, and a short executive summary."
        )
        self.state.report = result.raw
        return self.state.report


# ---------- Runner ----------
def run_multi_source_research():
    server_params = {
        "url": "http://localhost:8000/mcp",
        "transport": "streamable-http",
    }

    with MCPServerAdapter(server_params, connect_timeout=60) as mcp_tools:
        print("Available tools:", [t.name for t in mcp_tools])

        flow = MultiSourceResearchFlow(mcp_tools=list(mcp_tools))
        result = flow.kickoff()
        return result