set PYTHONPATH=%CD%
uv run src\mcp\server.py

uv run main.py
uv run uvicorn src.api.main:app --reload --port 8787