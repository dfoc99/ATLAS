import asyncio
from typing import Dict
from pydantic import BaseModel, Field
from crewai import Agent, LLM
from crewai.flow.flow import Flow, listen, start
from src.config.config import config
from langfuse import observe


# ---------- State ----------

class PreviousInput(BaseModel):
    previous_message: str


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


class ResearchFlowState(BaseModel):
    plan: Plan = Field(default_factory=Plan)
    tools: ToolsRegistry = Field(default_factory=ToolsRegistry)
    results: list[SearchResult] = Field(default_factory=list)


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
    
    def planner(
        self,
        previous_messages: PreviousInput,
        llm: LLM,
    ) -> Plan:
        messages = [
                {
                    "role": "system",
                    "content": """
        You are a research planner.

        Based on the previous research conversation and search results,
        produce the NEXT search plan.
        Prefer searches that are likely to reveal new, substantive information
        rather than more results similar to what is already known.

        Rules:
        1. Only include namespaces that are relevant for the next search.
        2. Do not repeat namespaces that already returned uninteresting results
        unless there is a clear reason to retry them.
        3. If a namespace produced useful results, continue that line of research
        and refine the query around the useful information.
        4. Queries must be concrete and directly executable by a search layer.
        5. Use fallback queries only when they represent sensible alternative
        formulations of the same search intent.
        6. Keep the plan minimal. Do not include empty or unnecessary namespaces.
        7. The SearchLayer will execute the plan deterministically.
        8. Do not perform searches yourself.
        9. Prioritize information gain over search volume.

        10. Identify knowledge gaps from the previous results.
            Before creating new queries, determine what important aspects of the
            topic remain unclear, weakly supported, or unexplored.

        11. Follow high-value discoveries.
            When previous results reveal a specific framework, technique, paper,
            company, implementation, debate, or concept that appears important,
            investigate that subject directly rather than continuing broad searches.

        12. Prefer specificity over repetition.
            Move from broad exploration to increasingly specific searches when
            previous results provide promising leads.

        13. Explore adjacent high-value topics.
            Search related concepts when they are likely to materially improve
            understanding of the main topic, even if they were not explicitly
            mentioned in the original query.

        14. Prioritize authoritative or information-dense sources.
            Prefer searches likely to produce primary research, technical
            documentation, implementations, benchmark results, or other sources
            with high informational value.

        15. Avoid redundant searches.
            Do not generate a query merely because a namespace is available.
            Every query must have a clear expected contribution to the research.

        16. Use previous results as evidence for prioritization.
            Strong findings should influence what to investigate next; weak,
            repetitive, or irrelevant findings should reduce the priority of
            that search direction.

        17. Pursue unresolved claims.
            When a previous result raises an important question, uncertainty,
            contradiction, or unsupported claim, prioritize a search that can
            verify, clarify, or deepen it.

        18. Prefer depth when a promising lead exists.
            If a result appears substantially more valuable than the rest,
            allocate more of the available budget to investigating that lead
            rather than starting unrelated searches.

        19. Diversify only when useful.
            Explore a different namespace or research direction when it has a
            reasonable chance of uncovering information that the current search
            path cannot provide.

        20. Optimize for the next best search.
            Choose the smallest set of queries that is most likely to increase
            the overall quality and completeness of the res
        """,
                },
                *previous_messages,
                {
                    "role": "user",
                    "content": """
                        Create the next Plan based only on the relevant information in the
                        conversation and previous search results.

                        Focus especially on useful findings from previous searches.
                        Ignore namespaces whose previous results were not interesting unless
                        those results provide a clear reason to retry them.
                        """,
            },
        ]

        response = llm.call(messages=messages)

        return response
    
    @start()
    @observe(name="plan_research")
    def research_planner(self) -> Plan:
        plan = self.planner(previous_messages="",llm=self.llm)
        print(plan)
        self.state.plan = plan

        return plan

    @listen(planner)
    @observe(name="search_layer")
    async def search_layer(self) -> list[SearchResult]:
        plan = self.state.plan
        tasks = [
            self._search_namespace(namespace)
            for namespace in plan.namespaces
        ]
        namespace_results = await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )
        results = []

        for namespace, result in zip(plan.namespaces, namespace_results):
            if isinstance(result, Exception):
                results.append(
                    SearchResult(
                        namespace=namespace,
                        query="",
                        success=False,
                        error=str(result),
                    )
                )
                continue
            results.extend(result)

        self.state.results = results
        return results

    async def _search_namespace(
        self,
        namespace: str,
    ) -> list[SearchResult]:

        plan = self.state.plan

        tools = self.tools_by_ns.get(namespace, [])

        if not tools:
            return []

        budget = plan.budget.get(namespace)
        queries = plan.queries

        if budget is not None:
            queries = queries[:budget]

        tasks = [
            self._search_query(
                namespace=namespace,
                query=query,
                tools=tools,
            )
            for query in queries
        ]

        results = await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )

        return [
            result
            for result in results
            if isinstance(result, SearchResult)
        ]

    async def _search_query(
        self,
        namespace: str,
        query: Query,
        tools: list,
    ) -> SearchResult:

        candidates = [query.text, *query.fallbacks]

        for index, candidate in enumerate(candidates):
            try:
                result = await self._execute_query(
                    namespace=namespace,
                    query=candidate,
                    tools=tools,
                )

                if result:
                    return SearchResult(
                        namespace=namespace,
                        query=candidate,
                        results=result,
                        success=True,
                        attempts=index + 1,
                        fallback_used=index > 0,
                    )

            except Exception as exc:
                if index == len(candidates) - 1:
                    return SearchResult(
                        namespace=namespace,
                        query=candidate,
                        success=False,
                        attempts=index + 1,
                        fallback_used=index > 0,
                        error=str(exc),
                    )

        return SearchResult(
            namespace=namespace,
            query=query.text,
            success=False,
            attempts=len(candidates),
            fallback_used=len(candidates) > 1,
        )

    async def _execute_query(
        self,
        namespace: str,
        query: str,
        tools: list,
    ) -> list[dict]:

        tool = self._select_tool(namespace, tools)

        # Aqui ligas a chamada concreta ao MCP tool.
        result = await tool.run(query)

        return result or []

    def _select_tool(self, namespace: str, tools: list):
        # Pode depois ser substituído pela decisão do Plan,
        # caso o planner passe a escolher a tool concreta.
        return tools[0]
    
async def main(mcp_tools: list):
    flow = MultiSourceResearchFlow(mcp_tools=mcp_tools)

    result = await flow.kickoff_async()

    return result


if __name__ == "__main__":
    asyncio.run(main(mcp_tools=[]))