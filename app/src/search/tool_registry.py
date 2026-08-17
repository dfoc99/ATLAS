from typing import Any


class ToolRegistry:
    def __init__(self, tools: list[Any]):
        self._tools = {
            tool.name.lower(): tool
            for tool in tools
            if getattr(tool, "name", None)
        }

    def get(self, name: str) -> Any:
        try:
            return self._tools[name.lower()]
        except KeyError:
            raise KeyError(
                f"MCP tool not found: {name}"
            ) from None

    def has(self, name: str) -> bool:
        return name.lower() in self._tools