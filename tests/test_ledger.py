"""
tests/test_ledger.py — Session 3 ledger UI + cost meter tests (fixture mode, $0).

Verifies:
  - /api/obligations returns rows sorted by due_date ASC with NULLs last.
  - A past-due obligation is flagged overdue; future/NULL dates are not.
  - /api/documents/{id} returns the document including raw_text (quote context).
  - /api/trace/export serves the trace file; 404 when no trace exists yet.
  - /api/cost exposes the call counts the header meter displays.
  - static/index.html wires the meter, export, and quote-in-context view.
"""

import os
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.responses import FileResponse

# Force fixture mode — no live API calls during tests.
os.environ.setdefault("DOCKET_MODE", "fixture")

sys.path.insert(0, str(Path(__file__).parent.parent))

import main as main_mod
from db import get_db

STATIC_DIR = Path(__file__).parent.parent / "static"

PAST = "2020-01-15"
FUTURE = "2099-12-31"


def _seed_ledger(db_path: Path) -> int:
    """Insert one document with past/future/NULL-due obligations. Returns doc id."""
    with get_db(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO documents (filename, kind, received_at, raw_text, status)
            VALUES ('past.txt', 'txt', '2026-01-01T00:00:00+00:00',
                    'Pay up. Or else. Signed, the past.', 'processed')
            """
        )
        doc_id = cur.lastrowid
        conn.execute(
            """
            INSERT INTO obligations
                (document_id, title, due_date, due_date_raw,
                 action_required, source_quote, status)
            VALUES
                (?, 'Future item', ?, 'Dec 31, 2099', 'wait', 'Or else.', 'ok'),
                (?, 'Past item',   ?, 'Jan 15, 2020', 'hurry', 'Pay up.', 'ok'),
                (?, 'No date item', NULL, 'someday', 'shrug', 'Signed.', 'needs_review')
            """,
            (doc_id, FUTURE, doc_id, PAST, doc_id),
        )
    return doc_id


# ── ordering ──────────────────────────────────────────────────────────────────

class TestOrdering:
    def test_obligations_sorted_nulls_last(self, tmp_db, monkeypatch):
        monkeypatch.setattr(main_mod, "DB_PATH", tmp_db)
        _seed_ledger(tmp_db)
        rows = main_mod.api_obligations()
        assert [r["due_date"] for r in rows] == [PAST, FUTURE, None]
        assert rows[0]["title"] == "Past item"


# ── overdue flag ──────────────────────────────────────────────────────────────

class TestOverdueFlag:
    def test_past_due_flagged_overdue(self, tmp_db, monkeypatch):
        """A past-due fixture obligation must carry overdue=True."""
        monkeypatch.setattr(main_mod, "DB_PATH", tmp_db)
        _seed_ledger(tmp_db)
        rows = {r["title"]: r for r in main_mod.api_obligations()}
        assert rows["Past item"]["overdue"] is True

    def test_future_and_null_not_overdue(self, tmp_db, monkeypatch):
        monkeypatch.setattr(main_mod, "DB_PATH", tmp_db)
        _seed_ledger(tmp_db)
        rows = {r["title"]: r for r in main_mod.api_obligations()}
        assert rows["Future item"]["overdue"] is False
        assert rows["No date item"]["overdue"] is False


# ── quote-in-context document endpoint ─────────────────────────────────────────

class TestDocumentDetail:
    def test_returns_raw_text(self, tmp_db, monkeypatch):
        monkeypatch.setattr(main_mod, "DB_PATH", tmp_db)
        doc_id = _seed_ledger(tmp_db)
        doc = main_mod.api_document(doc_id)
        assert doc["filename"] == "past.txt"
        assert "Pay up." in doc["raw_text"]

    def test_missing_document_404(self, tmp_db, monkeypatch):
        monkeypatch.setattr(main_mod, "DB_PATH", tmp_db)
        with pytest.raises(HTTPException) as exc_info:
            main_mod.api_document(9999)
        assert exc_info.value.status_code == 404


# ── trace export ──────────────────────────────────────────────────────────────

class TestTraceExport:
    def test_serves_trace_file(self, tmp_path, monkeypatch):
        trace = tmp_path / "trace.jsonl"
        trace.write_text('{"mode": "fixture"}\n', encoding="utf-8")
        monkeypatch.setattr(main_mod, "TRACE_PATH", trace)
        resp = main_mod.api_trace_export()
        assert isinstance(resp, FileResponse)
        assert resp.path == str(trace)

    def test_missing_trace_404(self, tmp_path, monkeypatch):
        monkeypatch.setattr(main_mod, "TRACE_PATH", tmp_path / "nope.jsonl")
        with pytest.raises(HTTPException) as exc_info:
            main_mod.api_trace_export()
        assert exc_info.value.status_code == 404


# ── cost meter data ───────────────────────────────────────────────────────────

class TestCostMeter:
    def test_cost_exposes_call_counts(self, tmp_db, monkeypatch):
        from trace import record_api_call

        monkeypatch.setattr(main_mod, "DB_PATH", tmp_db)
        tmp_trace = tmp_db.parent / "meter.jsonl"
        record_api_call(mode="fixture", model="m", purpose="p",
                        input_tokens=10, output_tokens=5, cost_usd=0.0,
                        db_path=tmp_db, trace_path=tmp_trace)
        cost = main_mod.api_cost()
        assert cost["total_calls"] == 1
        assert cost["live_calls"] == 0
        assert cost["live_cost_usd"] == 0.0
        assert "per_doc_cost_usd" in cost


# ── static page wiring ────────────────────────────────────────────────────────

class TestStaticWiring:
    @pytest.fixture()
    def page(self):
        return (STATIC_DIR / "index.html").read_text(encoding="utf-8")

    def test_cost_meter_has_call_count(self, page):
        assert 'id="cm-calls"' in page

    def test_trace_export_button(self, page):
        assert "/api/trace/export" in page

    def test_row_click_opens_quote_context(self, page):
        assert "showContextById" in page
        assert "/api/documents/" in page

    def test_uses_server_overdue_flag(self, page):
        assert "ob.overdue" in page
