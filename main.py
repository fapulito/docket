"""
main.py — FastAPI application for Docket.
Run:  uvicorn main:app --reload
"""

import shutil
import tempfile
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from config import BASE_DIR, DB_PATH, INBOX_DIR, TRACE_PATH
from db import get_db, init_db
from ingest import ingest_document
from trace import cost_summary

app = FastAPI(title="Docket", version="0.1.0")

# ── startup ───────────────────────────────────────────────────────────────────

@app.on_event("startup")
def startup() -> None:
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    init_db(DB_PATH)


# ── static files ──────────────────────────────────────────────────────────────

STATIC_DIR = BASE_DIR / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(str(STATIC_DIR / "index.html"))


# ── API routes ────────────────────────────────────────────────────────────────

@app.post("/api/ingest")
async def api_ingest(file: UploadFile):
    """Upload a document and run the full extraction pipeline."""
    suffix = Path(file.filename).suffix.lower()
    if suffix not in {".pdf", ".eml", ".txt", ".md"}:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {suffix}")

    with tempfile.NamedTemporaryFile(
        delete=False, suffix=suffix, dir=INBOX_DIR
    ) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = Path(tmp.name)

    # Rename to the original filename (clobbers if duplicate).
    dest = INBOX_DIR / file.filename
    tmp_path.rename(dest)

    doc_id = ingest_document(dest, db_path=DB_PATH)
    return {"doc_id": doc_id, "filename": file.filename}


@app.post("/api/ingest/path")
def api_ingest_path(payload: dict):
    """Ingest a file already on-disk by absolute or relative path (for CLI/testing)."""
    path = Path(payload.get("path", ""))
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {path}")
    doc_id = ingest_document(path, db_path=DB_PATH)
    return {"doc_id": doc_id, "filename": path.name}


@app.get("/api/obligations")
def api_obligations():
    """Return all obligations sorted by due_date (NULLs last), with document info."""
    today = date.today().isoformat()   # ISO-8601 strings compare chronologically
    with get_db(DB_PATH) as conn:
        rows = conn.execute(
            """
            SELECT
                o.id, o.document_id, o.title, o.counterparty,
                o.due_date, o.due_date_raw, o.amount, o.action_required,
                o.source_quote, o.confidence, o.status,
                d.filename, d.summary
            FROM obligations o
            JOIN documents d ON d.id = o.document_id
            ORDER BY
                CASE WHEN o.due_date IS NULL THEN 1 ELSE 0 END,
                o.due_date ASC
            """
        ).fetchall()
    result = []
    for r in rows:
        row = dict(r)
        row["overdue"] = row["due_date"] is not None and row["due_date"] < today
        result.append(row)
    return result


@app.get("/api/documents")
def api_documents():
    """Return all documents."""
    with get_db(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT id, filename, kind, sender, doc_date, received_at, summary, status "
            "FROM documents ORDER BY received_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/documents/{doc_id}")
def api_document(doc_id: int):
    """Return one document including raw_text (for quote-in-context view)."""
    with get_db(DB_PATH) as conn:
        row = conn.execute(
            "SELECT * FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Document not found: {doc_id}")
    return dict(row)


@app.get("/api/cost")
def api_cost():
    """Return the cost-meter summary for the UI header."""
    return cost_summary(DB_PATH)


@app.get("/api/trace/export")
def api_trace_export():
    """Download the append-only prompt/token trace."""
    if not TRACE_PATH.exists():
        raise HTTPException(status_code=404, detail="No trace recorded yet")
    return FileResponse(
        str(TRACE_PATH),
        filename="trace.jsonl",
        media_type="application/x-ndjson",
    )


@app.delete("/api/documents/{doc_id}")
def api_delete_document(doc_id: int):
    """Remove a document and its obligations (for demo resets)."""
    with get_db(DB_PATH) as conn:
        conn.execute("DELETE FROM obligations WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    return {"deleted": doc_id}
