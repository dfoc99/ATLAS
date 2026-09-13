from pathlib import Path
import json
import logging

from src.config.config import config, get_knowledge_path, get_pdfs_path
from src.logger import setup_logger
from src.search.pdf_resolver import PDFResolver, PDFNotFoundError


setup_logger(default_level=logging.DEBUG)
logger = logging.getLogger(__name__)


class OpenAlexFilterEngine:
    def __init__(self, data_files=None, knowledge_dir=None, pdf_dir=None):
        self.path_to_knowledge = (
            Path(knowledge_dir) if knowledge_dir else get_knowledge_path()
        )
        self.path_to_pdfs = Path(pdf_dir) if pdf_dir else get_pdfs_path()
        self.check_folders_exist()
        self.resolver = PDFResolver()
        self.data_files = data_files or [
            file
            for file in self.path_to_knowledge.iterdir()
            if file.is_file() and "openalex" in file.name.lower()
        ]

    def execution_all(self):
        self.show_how_many_files()
        for file in self.data_files:
            logger.info(f"A executar a pipeline para: '{file.name}'")
            self.filtering_pipeline_for_file(file)
            logger.info(f"Pipeline concluída para: '{file.name}'")

    def check_folders_exist(self):
        self.path_to_knowledge.mkdir(parents=True, exist_ok=True)
        self.path_to_pdfs.mkdir(parents=True, exist_ok=True)

    def show_how_many_files(self):
        count = len(self.data_files)
        return f"There are {count} OpenAlex files in {self.path_to_knowledge}"

    def remove_duplicate_entries(self, data):
        """Return entries with unique OpenAlex work IDs, preserving order."""
        seen = set()
        unique_data = []

        for entry in data:
            work_id = entry.get("id")
            if work_id and work_id not in seen:
                seen.add(work_id)
                unique_data.append(entry)

        return unique_data

    def filtering_pipeline_for_file(self, file):
        """Remove duplicate works and save their open-access documents locally."""
        with open(file, "r", encoding="utf-8") as stream:
            results = json.load(stream)

        entries = []
        for result in results:
            structured_content = result["result"]["structured_content"]
            entries.extend(structured_content.get("results", []))

        unique_entries = self.remove_duplicate_entries(entries)
        self.save_openalex_pdf_locally(unique_entries)
        return unique_entries

    def save_openalex_pdf_locally(self, data):
        """Resolve and save a real PDF for each OpenAlex work.

        Tries direct-host patterns (arXiv/bioRxiv/medRxiv/Zenodo), then
        Unpaywall, then CORE, then the raw OpenAlex oa_url as a last resort.
        Files are named by OpenAlex work ID.
        """
        saved_count = 0
        skipped = []

        for entry in data:
            work_id = entry.get("id", "").rstrip("/").split("/")[-1]
            doi = entry.get("doi")
            oa_url = entry.get("open_access_url")

            if not work_id or (not doi and not oa_url):
                logger.warning(
                    f"Skipping OpenAlex work without ID or any resolvable source: {entry.get('id')}"
                )
                continue

            try:
                resolved = self.resolver.resolve(doi=doi, oa_url=oa_url)
            except PDFNotFoundError:
                logger.warning(f"No PDF resolved for {work_id} (doi={doi})")
                skipped.append(work_id)
                continue

            file_name = self.path_to_pdfs / f"{work_id}.pdf"
            with open(file_name, "wb") as stream:
                stream.write(resolved.content)
            logger.debug(f"Saved {work_id}.pdf via {resolved.source}")
            saved_count += 1

        logger.info(f"Saved {saved_count} article(s); {len(skipped)} unresolved")
        return f"Saved {saved_count} article(s), {len(skipped)} unresolved: {skipped}"


def main():
    filter_engine = OpenAlexFilterEngine()
    filter_engine.execution_all()


if __name__ == "__main__":
    main()