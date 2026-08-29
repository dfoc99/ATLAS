import asyncio
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from fastmcp import Client
from pydantic import BaseModel, Field
from crewai import LLM
from crewai.flow.flow import Flow, start, listen
from langfuse import observe
from pathlib import Path
from src.config.config import config
# from src.mcp.server import mcp
import logging
from src.logger import setup_logger

setup_logger(default_level=logging.DEBUG)
logger = logging.getLogger(__name__)

# ---------------------------------------
# MCP Client
# ---------------------------------------

mcp_client = Client("http://127.0.0.1:8000/mcp")

    
# ---------------------------------------
# Models
# ---------------------------------------




# ---------------------------------------
# plan_1 = DEV Community article search
# plan_2 = Hacker News search
# plan_3 = GNews news search
# plan_4 = Hacker News search
# plan_5 = arXiv paper search
# ---------------------------------------

# First execution — dev articles
# result_1 = ListPlans(
#     plans=[
#         Plan(
#             tool_name="dev_search_dev_articles",
#             parameters={
#                 "query": '"agentic AI" OR "AI agent" OR agentic OR "AI agency" OR OpenAI OR Anthropic OR Gemini',
#                 "limit": 10,
#                 "page": 1,
#             },
#         ),
#     ]
# )


# # Second execution — GitHub
# result_2 = ListPlans(
#     plans=[
#         Plan(
#             tool_name="github_search_github_repositories",
#             parameters={
#                 "query": '"agentic AI" LLM OpenAI Anthropic Gemini',
#                 "per_page": 20,
#                 "page": 1,
#                 "sort": "best-match",
#             },
#         ),
#         Plan(
#             tool_name="github_search_github_repositories",
#             parameters={
#                 "query": '"multi-agent" AI LLM documentation OpenAI Anthropic Gemini',
#                 "per_page": 20,
#                 "page": 1,
#                 "sort": "best-match",
#             },
#         ),
#     ]
# )


# # Third execution — arXiv
# result_3 = ListPlans(
#     plans=[
#         Plan(
#             tool_name="arxiv_search_arxiv",
#             parameters={
#                 "input": {
#                     "query": "agentic AI",
#                     "max_results": 20,
#                     "start": 0,
#                     "sort_by": "relevance",
#                     "sort_order": "descending",
#                     "published_after": "2015-01-01",
#                     "published_before": None,
#                 }
#             },
#         ),
#         Plan(
#             tool_name="arxiv_search_arxiv",
#             parameters={
#                 "input": {
#                     "query": "autonomous AI agents",
#                     "max_results": 20,
#                     "start": 0,
#                     "sort_by": "relevance",
#                     "sort_order": "descending",
#                     "published_after": "2015-01-01",
#                     "published_before": None,
#                 }
#             },
#         ),
#         Plan(
#             tool_name="arxiv_search_arxiv",
#             parameters={
#                 "input": {
#                     "query": "LLMs as agents",
#                     "max_results": 20,
#                     "start": 0,
#                     "sort_by": "relevance",
#                     "sort_order": "descending",
#                     "published_after": "2019-01-01",
#                     "published_before": None,
#                 }
#             },
#         ),
#         Plan(
#             tool_name="arxiv_search_arxiv",
#             parameters={
#                 "input": {
#                     "query": "Anthropic AI agents",
#                     "max_results": 20,
#                     "start": 0,
#                     "sort_by": "relevance",
#                     "sort_order": "descending",
#                     "published_after": "2015-01-01",
#                     "published_before": None,
#                 }
#             },
#         ),
#     ]
# )


# # Fourth execution — Google News
# result_4 = ListPlans(
#     plans=[
#         Plan(
#             tool_name="gnews_search_news",
#             parameters={
#                 "params": {
#                     "q": '(OpenAI OR Anthropic OR Gemini OR "Google Gemini") AND (agent OR autonomous OR "LLM agent" OR agentic OR "AI agent")',
#                     "from": "2024-01-01T00:00:00Z",
#                     "lang": "en",
#                     "max": 8,
#                     "sortby": "publishedAt",
#                 }
#             },
#         ),
#         Plan(
#             tool_name="gnews_search_news",
#             parameters={
#                 "params": {
#                     "q": '(OpenAI OR Anthropic OR Gemini OR "Google Gemini") AND (agent OR autonomous OR agentic) AND (LLM OR "large language model")',
#                     "from": "2024-01-01T00:00:00Z",
#                     "lang": "en",
#                     "max": 8,
#                     "sortby": "publishedAt",
#                 }
#             },
#         ),
#     ]
# )


# # Fifth execution — Hacker News
# result_5 = ListPlans(
#     plans=[
#         Plan(
#             tool_name="hackernews_search_hackernews",
#             parameters={
#                 "query": "agentic AI",
#                 "hits_per_page": 15,
#                 "page": 1,
#             },
#         ),
#         Plan(
#             tool_name="hackernews_search_hackernews",
#             parameters={
#                 "query": "LLMs OpenAI Anthropic Gemini",
#                 "hits_per_page": 15,
#                 "page": 1,
#             },
#         ),
#         Plan(
#             tool_name="hackernews_get_hackernews_stories",
#             parameters={
#                 "kind": "new",
#                 "limit": 10,
#             },
#         ),
#     ]
# )

# results = [result_1, result_2 , result_3, result_4, result_5]
# def serialize(obj):
#     if hasattr(obj, "model_dump"):
#         return obj.model_dump()
#     if hasattr(obj, "__dict__"):
#         return {
#             key: serialize(value)
#             for key, value in vars(obj).items()
#         }
#     if isinstance(obj, dict):
#         return {key: serialize(value) for key, value in obj.items()}
#     if isinstance(obj, (list, tuple)):
#         return [serialize(value) for value in obj]
#     if isinstance(obj, (str, int, float, bool)) or obj is None:
#         return obj

#     return str(obj)


# from src.models.mcp_models import ArxivSearchInput
# from datetime import date
    
# archive_search_input = ArxivSearchInput(
#     query="agentic AI LLM autonomy definitions and examples",
#     max_results=10,
#     published_after=date(2026, 8, 1)
# )

# print(archive_search_input.query)
# from src.mcp.arxiv.server import search_arxiv

# results = search_arxiv(archive_search_input)
# print(json.dumps(results,indent=4))
# print("!")

# final = [result["title"] for result in results]
# print("\n-".join(final))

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

# async def main():
#     mcp_client = Client("http://127.0.0.1:8000/mcp")
#     async with mcp_client:
#         tools = await mcp_client.list_tools()

#         mapping = [
#             "github",
#             "arxiv",
#             "dev",
#             "hackernews",
#             "gnews",
#         ]

#         tools_spaces = {
#             space: [
#                 Tool(
#                     name=tool.name,
#                     description=tool.description or "",
#                     tool_schema=tool.inputSchema,
#                 )
#                 for tool in tools
#                 if space in tool.name.lower()
#             ]
#             for space in mapping
#         }

#         print("Tool schemas:\n")
#         for space, space_tools in tools_spaces.items():
#             print(f"=== {space} ===")
#             for tool in space_tools:
#                 print(f"\nTool: {tool.name}")
#                 print(f"Description: {tool.description}")
#                 print("Schema:")
#                 pprint(tool.tool_schema, sort_dicts=False)
#                 print()

#         results = tools_spaces

#         print("Results:\n\n", results)





# # ---------------------------------------
# # Async Execution
# # ---------------------------------------
# import asyncio
# from pprint import pprint

# async def run_space(
#         space: str,
#         tools: list[Tool],
#     )-> tuple[str,dict]:
    
#     flow = MultiSourceResearchFlow(
#         space=space,
#         mcp_tools=tools,
#     )
#     try:
#         result = await flow.kickoff_async()
#         return space, result
#     except Exception as exc:
#         return space, {"error": str(exc)}

# async def run_spaces(tools_spaces: dict[str,list[Tool]])-> dict:
    
#     tasks = [
#         run_space(space,tools)
#         for space, tools in tools_spaces.items()
#         if tools
#     ]
#     results = await asyncio.gather(*tasks)
#     return dict(results)


# # ---------------------------------------
# # Main
# # ---------------------------------------

# async def main():
#     async with mcp_client:
#         tools = await mcp_client.list_tools()

#         mapping = [
#             "github",
#             "arxiv",
#             "dev",
#             "hackernews",
#             "gnews",
#         ]
#         tools_spaces = {
#             space: [
#                 Tool(
#                     name=tool.name,
#                     description=tool.description or "",
#                     tool_schema=tool.inputSchema,
#                 )
#                 for tool in tools
#                 if space in tool.name.lower()
#             ]
#             for space in mapping
#         }
#         results = await run_spaces(tools_spaces)
#         logger.info("Results:\n\n", results)
