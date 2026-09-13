import json
from pathlib import Path
from fastmcp import Client
from src.config.config import config, get_knowledge_path
import logging
from src.logger import setup_logger
from src.models.state_models import ListPlans

setup_logger(default_level=logging.DEBUG)
logger = logging.getLogger(__name__)

mcp_client = Client("http://127.0.0.1:8000/mcp")


def serialize(obj):
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "__dict__"):
        return {
            key: serialize(value)
            for key, value in vars(obj).items()
        }
    if isinstance(obj, dict):
        return {key: serialize(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [serialize(value) for value in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj

    return str(obj)
        

class MCPExecutor:
    def __init__(self, mcp_url="http://127.0.0.1:8000/mcp", output_dir=None):
        self.client = Client(mcp_url)
        self.results = []
        self.search = config.get("SEARCH")
        self.output_dir = Path(output_dir) if output_dir else get_knowledge_path()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
    def save_result(self, tool_name: str = "unknown_tool"):
        file = f"{tool_name}.json"
        file_path = self.output_dir / file
        logger.info("FILE PATH: %s", file_path)        
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(self.results, f, indent=4, default=str)
            
    async def execute_search_for_all_tools(self, plan_results: ListPlans):
        async with self.client:
            for plan in plan_results.plans:
                logger.info(f"Plan:\n{plan}")
                tool_result = await self.client.call_tool(
                    plan.tool_name,
                    plan.parameters,
                )
                self.results.append({
                    "tool_name": serialize(plan.tool_name),
                    "result": serialize(tool_result),
                })
                self.save_result(tool_name=plan.tool_name)
                logger.info("Result: %s", tool_result)
            return self.results