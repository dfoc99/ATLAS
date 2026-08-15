from crewai import Agent, Crew, Process, Task, LLM
from crewai.project import CrewBase, agent, crew, task
from crewai_tools import MCPServerAdapter
from app.src.mcp import StdioServerParameters   # only needed for stdio servers
from app.src.config import config
import os


@CrewBase
class ResearchCrew:
    """Research crew: search -> scrape -> academic research -> analyze -> write."""

    agents_config = "config/agent.yaml"
    tasks_config = "config/tasks.yaml"

    llm = LLM(
        model="gpt-5-nano",
        timeout=120,
        max_retries=3,
        api_key=config.get("OPENAI_API_KEY"),
    )

    # ------------------------------------------------------------------
    # Agents – accept optional tools so we can inject MCP tools later
    # ------------------------------------------------------------------

    @agent
    def search_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["search_agent"],
            tools=[],          # will be overwritten / extended at runtime
            llm=self.llm,
        )

    @agent
    def arxiv_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["arxiv_agent"],
            tools=[],
            llm=self.llm,
        )

    @agent
    def scraper_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["scraper_agent"],
            tools=[],
            llm=self.llm,
        )

    @agent
    def analyst_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["analyst_agent"],
            llm=self.llm,
        )

    @agent
    def editor_agent(self) -> Agent:
        return Agent(
            config=self.agents_config["editor_agent"],
            llm=self.llm,
        )

    # ------------------------------------------------------------------
    # Tasks (unchanged)
    # ------------------------------------------------------------------

    @task
    def search_task(self) -> Task:
        return Task(config=self.tasks_config["search_task"])

    @task
    def scrape_task(self) -> Task:
        return Task(config=self.tasks_config["scrape_task"])

    @task
    def arxiv_task(self) -> Task:
        return Task(config=self.tasks_config["arxiv_task"])

    @task
    def analysis_task(self) -> Task:
        return Task(config=self.tasks_config["analysis_task"])

    @task
    def editor_task(self) -> Task:
        return Task(config=self.tasks_config["editor_task"])

    # ------------------------------------------------------------------
    # Crew
    # ------------------------------------------------------------------

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )

    def run_crew(self, inputs: dict, server_params=None, connect_timeout: int = 60):
        """
        Connect to MCP server(s), inject tools into the relevant agents,
        then kick off the crew.
        """
        if server_params is None:
            server_params = {
                "url": "http://localhost:8000/mcp",
                "transport": "streamable-http",
            }

        with MCPServerAdapter(server_params, connect_timeout=connect_timeout) as mcp_tools:
            print(f"Available tools: {[tool.name for tool in mcp_tools]}")
            self.search_agent().tools = [t for t in mcp_tools if "arxiv" in t.name.lower()]
            self.scraper_agent().tools = [t for t in mcp_tools if "arxiv" in t.name.lower()]
            return self.crew().kickoff(inputs=inputs)