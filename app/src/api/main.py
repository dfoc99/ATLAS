from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from .models import (
    IngestionRunRequest,
    IngestionRunResults,
    IngestionRunSummary,
    ToolInfo,
)
from .service import IngestionService
from .compat import router as compatibility_router


app = FastAPI(title="ATLAS Ingestion API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
service = IngestionService()
app.include_router(compatibility_router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "atlas-ingestion"}


@app.get("/api/ingestion/tools", response_model=list[ToolInfo])
async def list_tools():
    try:
        return await service.discover_tools()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"MCP unavailable: {exc}") from exc


@app.post(
    "/api/ingestion/runs",
    response_model=IngestionRunSummary,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_run(request: IngestionRunRequest):
    try:
        return await service.create_run(request.tool_names, request.instructions)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"MCP unavailable: {exc}") from exc


@app.get("/api/ingestion/runs/{run_id}", response_model=IngestionRunSummary)
async def get_run(run_id: str):
    try:
        return service.get_run(run_id).summary
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/ingestion/runs/{run_id}/results", response_model=IngestionRunResults)
async def get_results(run_id: str):
    try:
        return service.get_results(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
