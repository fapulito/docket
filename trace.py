"""
trace.py — append every API call to trace.jsonl and to the api_calls table.
trace.jsonl is the submission's required prompt/token trace; never truncate it.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from config import TRACE_PATH, DB_PATH
from db import get_db


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_api_call(
    *,
    mode: str,
    model: str,
    purpose: str,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
    prompt_summary: str = "",
    db_path: Path = DB_PATH,
    trace_path: Path = TRACE_PATH,
) -> int:
    """
    Persist one API-call record to both SQLite and trace.jsonl.
    Returns the new row id.
    """
    ts = _now_iso()
    row = {
        "ts":             ts,
        "mode":           mode,
        "model":          model,
        "purpose":        purpose,
        "input_tokens":   input_tokens,
        "output_tokens":  output_tokens,
        "cost_usd":       cost_usd,
        "prompt_summary": prompt_summary,
    }

    # ── write to trace.jsonl ────────────────────────────────────────────────
    with open(trace_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")

    # ── write to sqlite ─────────────────────────────────────────────────────
    with get_db(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO api_calls
                (ts, mode, model, purpose, input_tokens, output_tokens, cost_usd, prompt_summary)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (ts, mode, model, purpose, input_tokens, output_tokens, cost_usd, prompt_summary),
        )
        return cur.lastrowid


def cumulative_live_cost(db_path: Path = DB_PATH) -> float:
    """Return total USD spent on live (non-fixture) calls recorded so far."""
    with get_db(db_path) as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0.0) FROM api_calls WHERE mode = 'live'"
        ).fetchone()
        return float(row[0])


def cost_summary(db_path: Path = DB_PATH) -> dict:
    """
    Return a dict suitable for the cost-meter widget:
      total_calls, live_calls, total_input_tokens, total_output_tokens,
      total_cost_usd, live_cost_usd, per_doc_cost_usd (live calls only)
    """
    with get_db(db_path) as conn:
        totals = conn.execute(
            """
            SELECT
                COUNT(*)                   AS total_calls,
                SUM(input_tokens)          AS total_in,
                SUM(output_tokens)         AS total_out,
                SUM(cost_usd)              AS total_cost
            FROM api_calls
            """
        ).fetchone()

        live = conn.execute(
            """
            SELECT
                COUNT(*)        AS live_calls,
                SUM(cost_usd)   AS live_cost
            FROM api_calls
            WHERE mode = 'live'
            """
        ).fetchone()

        doc_count = conn.execute(
            "SELECT COUNT(*) FROM documents WHERE status = 'processed'"
        ).fetchone()[0]

    live_cost = float(live["live_cost"] or 0.0)
    per_doc   = (live_cost / doc_count) if doc_count else 0.0

    return {
        "total_calls":       int(totals["total_calls"] or 0),
        "live_calls":        int(live["live_calls"]    or 0),
        "total_input_tokens":  int(totals["total_in"]  or 0),
        "total_output_tokens": int(totals["total_out"] or 0),
        "total_cost_usd":    float(totals["total_cost"] or 0.0),
        "live_cost_usd":     live_cost,
        "per_doc_cost_usd":  per_doc,
        "processed_docs":    doc_count,
    }
