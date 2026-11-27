"""
tests/test_trace.py — trace.py unit tests.

Verifies:
  - record_api_call writes a row to both SQLite and trace.jsonl
  - trace.jsonl rows are valid JSON with expected fields
  - cost_summary returns correct aggregates
  - cumulative_live_cost only sums live rows
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from trace import record_api_call, cumulative_live_cost, cost_summary
from db import get_db
from config import EMBER_MODEL


def _add_call(db_path, trace_path, *, mode, cost_usd, in_tok=100, out_tok=50):
    return record_api_call(
        mode=mode,
        model=EMBER_MODEL,
        purpose="test",
        input_tokens=in_tok,
        output_tokens=out_tok,
        cost_usd=cost_usd,
        prompt_summary="test call",
        db_path=db_path,
        trace_path=trace_path,
    )


# ── tests ─────────────────────────────────────────────────────────────────────

def test_record_writes_to_sqlite(tmp_db, tmp_trace):
    row_id = _add_call(tmp_db, tmp_trace, mode="live", cost_usd=0.001)
    with get_db(tmp_db) as conn:
        row = conn.execute("SELECT * FROM api_calls WHERE id=?", (row_id,)).fetchone()
    assert row is not None
    assert row["mode"] == "live"
    assert float(row["cost_usd"]) == pytest.approx(0.001)


def test_record_writes_to_jsonl(tmp_db, tmp_trace):
    _add_call(tmp_db, tmp_trace, mode="fixture", cost_usd=0.0)
    lines = tmp_trace.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    obj = json.loads(lines[0])
    assert obj["mode"] == "fixture"
    assert obj["cost_usd"] == 0.0
    # Required fields present
    for field in ("ts", "mode", "model", "purpose", "input_tokens", "output_tokens", "cost_usd"):
        assert field in obj, f"Missing field: {field}"


def test_multiple_calls_append_to_jsonl(tmp_db, tmp_trace):
    _add_call(tmp_db, tmp_trace, mode="live",    cost_usd=0.01)
    _add_call(tmp_db, tmp_trace, mode="fixture", cost_usd=0.0)
    _add_call(tmp_db, tmp_trace, mode="live",    cost_usd=0.02)
    lines = tmp_trace.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 3
    # Each line is valid JSON
    for line in lines:
        json.loads(line)


def test_cumulative_live_cost_sums_only_live(tmp_db, tmp_trace):
    _add_call(tmp_db, tmp_trace, mode="live",    cost_usd=1.00)
    _add_call(tmp_db, tmp_trace, mode="fixture", cost_usd=99.0)   # should NOT be counted
    _add_call(tmp_db, tmp_trace, mode="live",    cost_usd=0.50)
    total = cumulative_live_cost(tmp_db)
    assert total == pytest.approx(1.50)


def test_cumulative_live_cost_zero_when_empty(tmp_db, tmp_trace):
    assert cumulative_live_cost(tmp_db) == 0.0


def test_cost_summary_structure(tmp_db, tmp_trace):
    _add_call(tmp_db, tmp_trace, mode="live",    cost_usd=0.10, in_tok=400, out_tok=200)
    _add_call(tmp_db, tmp_trace, mode="fixture", cost_usd=0.00, in_tok=300, out_tok=100)
    summary = cost_summary(tmp_db)
    assert summary["total_calls"] == 2
    assert summary["live_calls"]  == 1
    assert summary["total_input_tokens"]  == 700
    assert summary["total_output_tokens"] == 300
    assert summary["live_cost_usd"] == pytest.approx(0.10)
    assert "per_doc_cost_usd" in summary
