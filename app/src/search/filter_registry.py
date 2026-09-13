from pathlib import Path
import logging

from src.config.config import config
from src.logger import setup_logger
from src.search.filtering_arxiv import ArXivFilterEngine
from src.search.filtering_openalex import OpenAlexFilterEngine


setup_logger(default_level=logging.DEBUG)
logger = logging.getLogger(__name__)


class FilterEngineRegistry:
    """Dispatch saved MCP results to the filter registered for each tool."""

    def __init__(self):
        self.path_to_knowledge = Path(config.get("SEARCH").get("OUTPUT"))
        self.path_to_knowledge.mkdir(parents=True, exist_ok=True)
        self._engines = {
            "arxiv_search_arxiv": ArXivFilterEngine,
            "openalex_search_works": OpenAlexFilterEngine,
        }

    def register(self, tool_name, engine):
        self._engines[tool_name.lower()] = engine

    def get(self, tool_name):
        try:
            return self._engines[tool_name.lower()]
        except KeyError:
            raise KeyError(f"Filter engine not found for MCP tool: {tool_name}") from None

    def execution_all(self):
        for file in self.path_to_knowledge.iterdir():
            if not file.is_file() or file.suffix.lower() != ".json":
                continue

            tool_name = file.stem.lower()
            try:
                engine = self.get(tool_name)(data_files=[file])
            except KeyError:
                logger.debug("No filter engine registered for MCP tool: %s", tool_name)
                continue

            logger.info("Filtering results produced by MCP tool: %s", tool_name)
            engine.execution_all()