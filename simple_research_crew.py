import os

from crewai import Agent, Crew, LLM, Process, Task
from crewai_tools import MCPServerAdapter
from app.src.config.config import config

class SimpleResearchCrew:
    """
    Minimal CrewAI -> MCP -> arXiv demonstration.

    Architecture:

        User
          |
          v
        CrewAI
          |
          v
        Research Agent
          |
          v
      MCPServerAdapter
          |
          v
    Technical Content MCP
          |
          v
       arXiv API
    """

    def __init__(self):
        self.llm = LLM(
            model="gpt-5-nano",
            timeout=120,
            max_retries=3,
            api_key=config.get("OPENAI_API_KEY"),
        )

    def run(self, topic: str):
        server_params = {
            "url": "http://localhost:8000/mcp",
            "transport": "streamable-http",
        }

        with MCPServerAdapter(server_params) as mcp_tools:

            print(
                "Available MCP tools:",
                [tool.name for tool in mcp_tools],
            )

            researcher = Agent(
                role="Technical Researcher",
                goal=(
                    "Find high-quality technical research relevant to the "
                    "user's topic and produce an accurate concise explanation."
                ),
                backstory=(
                    "You are a technical researcher. You use the available "
                    "arXiv MCP tools to discover relevant academic papers. "
                    "You evaluate search results before selecting papers. "
                    "You never invent papers or citations."
                ),
                tools=mcp_tools,
                llm=self.llm,
                verbose=True,
            )

            research_task = Task(
                description=f"""
                    Research the following technical topic:

                    {topic}

                    Use the available arXiv MCP tools.

                    Your workflow must be:

                    1. Search arXiv for relevant papers.
                    2. Evaluate the returned papers for relevance to the topic.
                    3. Select the most useful papers.
                    4. Use the information returned by the MCP tool to understand the papers.
                    5. Produce a concise technical explanation.

                    Prefer recent and highly relevant papers.

                    For every paper you mention, provide:
                    - title
                    - authors
                    - publication date
                    - arXiv URL

                    Do not invent information that is not present in the tool results.
                    """,
                expected_output="""
                    A concise technical research summary containing:

                    1. Overview of the topic
                    2. Most relevant papers
                    3. For each selected paper:
                    - title
                    - authors
                    - publication date
                    - arXiv URL
                    - why it is relevant
                    4. Key technical conclusions
                    """,
                agent=researcher,
            )

            crew = Crew(
                agents=[researcher],
                tasks=[research_task],
                process=Process.sequential,
                verbose=True,
            )

            return crew.kickoff()
        
