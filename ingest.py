"""
ingest.py — document ingestion pipeline.

Reads a file from disk, extracts text, calls Ember (fixture or live),
validates tool-call results, and writes to SQLite.
"""

import json
import re
from datetime import date, datetime, timezone
from email import message_from_bytes
from pathlib import Path
from typing import Any

from db import get_db
from ember import call_ember
from config import DB_PATH

# Optional: pypdf for PDF extraction (graceful fallback if not installed)
try:
    from pypdf import PdfReader
    _PYPDF_AVAILABLE = True
except ImportError:
    _PYPDF_AVAILABLE = False


# ── text extraction ──────────────────────────────────────────────────────────

def extract_text(path: Path) -> tuple[str, str, str | None]:
    """
    Return (raw_text, kind, sender).
    kind ∈ {'pdf', 'eml', 'txt'}
    """
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        if not _PYPDF_AVAILABLE:
            raise RuntimeError("pypdf is not installed; cannot read PDF files.")
        reader = PdfReader(str(path))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        return text, "pdf", None

    if suffix == ".eml":
        raw = path.read_bytes()
        msg = message_from_bytes(raw)
        sender = msg.get("From", "")
        parts = []
        if msg.is_multipart():
            for part in msg.walk():
                ct = part.get_content_type()
                if ct == "text/plain":
                    parts.append(part.get_payload(decode=True).decode("utf-8", errors="replace"))
        else:
            parts.append(msg.get_payload(decode=True).decode("utf-8", errors="replace"))
        return "\n".join(parts), "eml", sender

    # Default: plain text / markdown
    text = path.read_text(encoding="utf-8", errors="replace")
    return text, "txt", None


# ── date parsing ─────────────────────────────────────────────────────────────

_DATE_FORMATS = [
    "%B %d, %Y",      # January 15, 2027
    "%b %d, %Y",      # Jan 15, 2027
    "%B %dst, %Y",    # March 1st, 2027
    "%B %dnd, %Y",
    "%B %drd, %Y",
    "%B %dth, %Y",
    "%m/%d/%Y",        # 01/15/2027
    "%m-%d-%Y",
    "%Y-%m-%d",        # 2027-01-15
    "%d %B %Y",        # 15 January 2027
    "%d %b %Y",        # 15 Jan 2027
]

_ORDINAL_RE = re.compile(r"(\d+)(st|nd|rd|th)")

# Leading prepositions the live model emits ("by March 31, 2027").
# Stripped only when the ENTIRE remainder strictly parses — phrases that need
# arithmetic ("within 21 days of X", "14 days before X") never match.
# Longest first so "on or before" wins over "on".
_LEADING_QUALIFIERS = (
    "on or before", "no later than", "due on", "due by",
    "by", "on", "before", "due",
)


def _strip_ordinal(s: str) -> str:
    return _ORDINAL_RE.sub(r"\1", s)


def _strip_qualifier(s: str) -> str:
    low = s.lower()
    for q in _LEADING_QUALIFIERS:
        if low.startswith(q + " "):
            return s[len(q) + 1:]
    return s


def parse_date(raw: str) -> date | None:
    """
    Try to parse a raw date string into a Python date.
    Returns None if no supported format matches.
    The model extracts; code parses — never the reverse.
    """
    if not raw:
        return None
    # Collapse all whitespace (the model copies source line-breaks into raws).
    cleaned = _strip_ordinal(_strip_qualifier(" ".join(raw.split())))
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


# ── tool-call dispatch ───────────────────────────────────────────────────────

def _iter_tool_calls(response: dict[str, Any]):
    """Yield (function_name, arguments_dict) for every tool call in the response."""
    for choice in response.get("choices", []):
        msg = choice.get("message", {})
        for tc in msg.get("tool_calls", []):
            fn   = tc.get("function", {})
            name = fn.get("name", "")
            try:
                args = json.loads(fn.get("arguments", "{}"))
            except json.JSONDecodeError:
                args = {}
            yield name, args


# ── ingestion entry-point ────────────────────────────────────────────────────

def ingest_document(path: Path, db_path: Path = DB_PATH) -> int:
    """
    Full pipeline for one document:
      1. Extract text
      2. Call Ember (fixture or live)
      3. Validate and store results
    Returns the new document id.
    """
    raw_text, kind, sender_from_file = extract_text(path)
    received_at = datetime.now(timezone.utc).isoformat()

    # Insert document row in pending state.
    with get_db(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO documents (filename, kind, sender, received_at, raw_text, status)
            VALUES (?, ?, ?, ?, ?, 'pending')
            """,
            (path.name, kind, sender_from_file, received_at, raw_text),
        )
        doc_id = cur.lastrowid

    # Call Ember.
    response = call_ember(document_text=raw_text, filename=path.name, db_path=db_path)

    summary      = None
    sender       = sender_from_file
    doc_date_raw = None
    obligations  = []
    rejected     = []

    for fn_name, args in _iter_tool_calls(response):
        if fn_name == "record_document_summary":
            summary      = args.get("summary")
            sender       = args.get("sender") or sender
            doc_date_raw = args.get("doc_date")

        elif fn_name == "record_obligation":
            source_quote = args.get("source_quote", "")
            # Validate: source_quote must be a verbatim substring.
            if source_quote and source_quote in raw_text:
                obligations.append(args)
            else:
                rejected.append({
                    "reason": "source_quote not found in document text",
                    "args":   args,
                })

    # Parse and store obligations.
    with get_db(db_path) as conn:
        for ob in obligations:
            due_raw  = ob.get("due_date_text", "")
            due_date = parse_date(due_raw)
            status   = "ok" if due_date is not None else "needs_review"

            conn.execute(
                """
                INSERT INTO obligations
                    (document_id, title, counterparty, due_date, due_date_raw,
                     amount, action_required, source_quote, confidence, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    ob.get("title", "Untitled"),
                    ob.get("counterparty"),
                    due_date.isoformat() if due_date else None,
                    due_raw,
                    ob.get("amount"),
                    ob.get("action_required"),
                    ob.get("source_quote"),
                    ob.get("confidence"),
                    status,
                ),
            )

        # Update document row with summary + status.
        doc_date = parse_date(doc_date_raw) if doc_date_raw else None
        conn.execute(
            """
            UPDATE documents
               SET summary = ?, sender = ?, doc_date = ?, status = 'processed'
             WHERE id = ?
            """,
            (summary, sender, doc_date.isoformat() if doc_date else None, doc_id),
        )

    # Log any rejected extractions (stdout for now; visible in demo).
    for r in rejected:
        print(f"[REJECTED] doc_id={doc_id} reason={r['reason']} title={r['args'].get('title')}")

    return doc_id
