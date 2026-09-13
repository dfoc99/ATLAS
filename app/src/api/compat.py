from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.config.config import get_pdfs_path


router = APIRouter()
pdf_root = get_pdfs_path()
pdf_root.mkdir(parents=True, exist_ok=True)
sessions: dict[str, dict] = {}


class SessionRequest(BaseModel):
    title: str = "Untitled session"


class SessionPatch(BaseModel):
    title: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _pdf_record(path: Path) -> dict:
    stat = path.stat()
    uploaded_at = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
    return {
        "id": path.name,
        "original_name": path.name,
        "uploaded_at": uploaded_at,
        "page_count": None,
        "size": stat.st_size,
    }


def _find_pdf(pdf_id: str) -> Path:
    candidate = (pdf_root / pdf_id).resolve()
    if candidate.parent != pdf_root.resolve() or candidate.suffix.lower() != ".pdf":
        raise HTTPException(status_code=404, detail="PDF not found")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail="PDF not found")
    return candidate


@router.get("/api/sessions")
async def list_sessions():
    return list(sessions.values())


@router.post("/api/sessions")
async def create_session(request: SessionRequest):
    session_id = uuid4().hex
    session = {
        "id": session_id,
        "title": request.title,
        "created_at": _now(),
    }
    sessions[session_id] = session
    return session


@router.patch("/api/sessions/{session_id}")
async def rename_session(session_id: str, request: SessionPatch):
    session = sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    session["title"] = request.title
    return session


@router.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    if sessions.pop(session_id, None) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"deleted": True}


@router.get("/api/sessions/{session_id}/messages")
async def get_messages(session_id: str):
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    return []


@router.get("/api/pdfs")
async def list_pdfs():
    records = [_pdf_record(path) for path in sorted(pdf_root.glob("*.pdf"))]
    folders: dict[str, list[dict]] = {}
    for record in records:
        folder = record["uploaded_at"][:7]
        folders.setdefault(folder, []).append(record)
    return {"folders": folders, "flat": records}


@router.post("/api/pdfs")
async def upload_pdf(file: UploadFile = File(...)):
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    filename = Path(file.filename or "upload.pdf").name
    if Path(filename).suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    target = pdf_root / filename
    if target.exists():
        target = pdf_root / f"{Path(filename).stem}-{uuid4().hex[:8]}.pdf"
    target.write_bytes(await file.read())
    return _pdf_record(target)


@router.delete("/api/pdfs/{pdf_id}")
async def delete_pdf(pdf_id: str):
    path = _find_pdf(pdf_id)
    path.unlink()
    return {"deleted": True}


@router.get("/api/pdfs/{pdf_id}/file")
async def get_pdf_file(pdf_id: str):
    return FileResponse(_find_pdf(pdf_id), media_type="application/pdf")