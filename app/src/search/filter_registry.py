from pathlib import Path
import logging

from src.config.config import config, get_knowledge_path, get_pdfs_path
from src.logger import setup_logger
from src.search.filtering_arxiv import ArXivFilterEngine
from src.search.filtering_openalex import OpenAlexFilterEngine


setup_logger(default_level=logging.DEBUG)
logger = logging.getLogger(__name__)


class FilterEngineRegistry:
    """Dispatch saved MCP results to the filter registered for each tool."""

    def __init__(self, knowledge_dir=None, pdf_dir=None):
        self.path_to_knowledge = (
            Path(knowledge_dir) if knowledge_dir else get_knowledge_path()
        )
        self.pdf_dir = Path(pdf_dir) if pdf_dir else get_pdfs_path()
        self.path_to_knowledge.mkdir(parents=True, exist_ok=True)
        self.pdf_dir.mkdir(parents=True, exist_ok=True)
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
                engine = self.get(tool_name)(
                    data_files=[file],
                    knowledge_dir=self.path_to_knowledge,
                    pdf_dir=self.pdf_dir,
                )
            except KeyError:
                logger.debug("No filter engine registered for MCP tool: %s", tool_name)
                continue

            logger.info("Filtering results produced by MCP tool: %s", tool_name)
            engine.execution_all()