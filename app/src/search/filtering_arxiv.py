from src.config.config import config
from src.config.config import get_knowledge_path, get_pdfs_path
from src.logger import setup_logger
from pathlib import Path

import requests
import logging
import json

setup_logger(default_level=logging.DEBUG)
logger = logging.getLogger(__name__)

class ArXivFilterEngine:
    def __init__(self, data_files=None, knowledge_dir=None, pdf_dir=None):
        self.path_to_knowledge = (
            Path(knowledge_dir) if knowledge_dir else get_knowledge_path()
        )
        self.path_to_pdfs = Path(pdf_dir) if pdf_dir else get_pdfs_path()
        self.check_folders_exist()
        self.data_files = data_files or [
            file for file in self.path_to_knowledge.iterdir()
            if file.is_file()
        ]
    
    def execution_all(self):
        self.show_how_many_files()
        for file in self.data_files:
            logger.info(f"A executar a pipeline para: '{file.name}'")
            self.filtering_pipeline_for_file(file)
            logger.info(f"Pipeline concluída para: '{file.name}'")
            
    def check_folders_exist(self):
        "Checks if folders exist"
        if not self.path_to_knowledge:
                    logger.warning(f"Knowledge Folder doesn't exist")
        if not self.path_to_pdfs:
                    logger.warning(f"PDFs Folder doesn't exist")
        self.path_to_knowledge.mkdir(parents=True, exist_ok=True)
        self.path_to_pdfs.mkdir(parents=True, exist_ok=True)
        
    def show_how_many_files(self):
        N = len(self.data_files)
        return f"There are {N} files from the Search Layer, in {self.path_to_knowledge}"
    

    def remove_duplicate_entries(self, data):
        """
        Identifies unique ID entries and returns a list with unique IDs
        """
        seen = set()
        unique_data = []

        for entry in data:
            arxiv_id = entry["arxiv_id"]
            if arxiv_id not in seen:
                seen.add(arxiv_id)
                unique_data.append(entry)

        return unique_data
    
    def filtering_pipeline_for_file(self, file):
            """
            Removes duplicated ids from results
            Saves PDFs locally 
            """
            with open(file, "r", encoding="utf-8") as f:
                results = json.load(f)
            logger.info(f"Entradas no ficheiro '{file.name}': {len(results)}")
            for result in results:
                entries = result['result']['structured_content']['result']
                result["result"]["structured_content"]["result"] = self.remove_duplicate_entries(entries)
                unique_json = result
            self.save_arxiv_pdf_locally(unique_json["result"]["structured_content"]["result"])
        
    
    def save_arxiv_pdf_locally(self, data):
        "Saves all ArXiv PDFs locally in a given folder"
        for number in range(0, len(data)):
            id = data[number]['arxiv_id']
            url = data[number]['pdf_url']
            response = requests.get(url)
            response.raise_for_status()
            file_name = self.path_to_pdfs / f"{id}.pdf"
            with open(file_name, "wb") as f:
                f.write(response.content)
        message = f"Saved {len(data)} article(s)"
        return message


def main():
    filter_engine = ArXivFilterEngine()
    filter_engine.execution_all()


if __name__ == "__main__":
    main()
    
    