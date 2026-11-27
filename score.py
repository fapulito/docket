"""
score.py — ground-truth scoring for proof runs (Sessions 4+).

Compares stored obligations in a SQLite DB against corpus/*.ground_truth.json.

Matching rule (per expected obligation):
  - a stored row matches if the expected `due_date_raw_contains` string is a
    substring of the row's `due_date_raw`;
  - the match has a correct parsed date if the expected `due_date` (when
    present) equals the row's parsed `due_date`.
Recurring phrases ("1st of each month") match on raw text but are reported as
unparsed — by design they route to needs_review, never to a guessed date.

Reported metrics:
  - recall: expected obligations with a raw match / total expected (≥ 0.90)
  - parsed_accuracy: raw-matched obligations with a correct parsed date /
    raw-matched obligations that carry an expected due_date (≥ 0.90)
  - quoteless: stored obligations whose source_quote is empty or not a
    substring of the document raw_text (must be 0)
"""

from pathlib import Path
from typing import Any

from config import CORPUS_DIR
from db import get_db


def match_expected(expected: dict[str, Any], stored: list[dict[str, Any]]) -> dict | None:
    """Return the first stored row whose due_date_raw contains the expected raw."""
    needle = expected.get("due_date_raw_contains", "")
    for row in stored:
        if needle and needle in (row.get("due_date_raw") or ""):
            return row
    return None


def quote_valid(source_quote: str | None, raw_text: str) -> bool:
    """A quote is valid iff non-empty and a verbatim substring of the source."""
    return bool(source_quote) and source_quote in raw_text


def score_corpus(db_path: Path, corpus_dir: Path = CORPUS_DIR) -> dict[str, Any]:
    """Score every ground_truth.json file against the documents/obligations in db."""
    per_doc: dict[str, Any] = {}
    total_expected = 0
    total_hits = 0
    dated_matched = 0
    dated_correct = 0
    quoteless = 0

    import json

    for gt_file in sorted(corpus_dir.glob("*.ground_truth.json")):
        gt = json.loads(gt_file.read_text(encoding="utf-8"))
        filename = gt["document"]
        expected = gt["obligations"]

        with get_db(db_path) as conn:
            doc = conn.execute(
                "SELECT * FROM documents WHERE filename = ?", (filename,)
            ).fetchone()
            stored = []
            if doc is not None:
                stored = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM obligations WHERE document_id = ?", (doc["id"],)
                    ).fetchall()
                ]

        raw_text = doc["raw_text"] if doc is not None else ""
        for row in stored:
            if not quote_valid(row.get("source_quote"), raw_text):
                quoteless += 1

        hits = 0
        details = []
        for exp in expected:
            row = match_expected(exp, stored)
            hit = row is not None
            parsed_ok = (
                hit
                and exp.get("due_date") is not None
                and row["due_date"] == exp["due_date"]
            )
            if hit:
                hits += 1
                if exp.get("due_date") is not None:
                    dated_matched += 1
                    if parsed_ok:
                        dated_correct += 1
            details.append({
                "title": exp.get("title"),
                "hit": hit,
                "parsed_ok": parsed_ok,
                "stored_due_date": row["due_date"] if row else None,
                "stored_status": row["status"] if row else None,
            })

        total_expected += len(expected)
        total_hits += hits
        per_doc[filename] = {
            "expected": len(expected),
            "hits": hits,
            "stored": len(stored),
            "details": details,
        }

    recall = (total_hits / total_expected) if total_expected else 0.0
    parsed_accuracy = (dated_correct / dated_matched) if dated_matched else 0.0
    return {
        "recall": recall,
        "parsed_accuracy": parsed_accuracy,
        "quoteless": quoteless,
        "total_expected": total_expected,
        "total_hits": total_hits,
        "dated_matched": dated_matched,
        "dated_correct": dated_correct,
        "passes": recall >= 0.90 and parsed_accuracy >= 0.90 and quoteless == 0,
        "per_doc": per_doc,
    }


def format_report(report: dict[str, Any]) -> str:
    """Render a one-screen human-readable scoring report."""
    lines = [
        f"recall:          {report['total_hits']}/{report['total_expected']} "
        f"({report['recall']:.1%})",
        f"parsed accuracy: {report['dated_correct']}/{report['dated_matched']} "
        f"({report['parsed_accuracy']:.1%})",
        f"quoteless rows:  {report['quoteless']}",
        f"verdict:         {'PASS' if report['passes'] else 'FAIL'}",
    ]
    for filename, doc in report["per_doc"].items():
        lines.append(f"  {filename}: {doc['hits']}/{doc['expected']} hits, "
                     f"{doc['stored']} stored")
        for d in doc["details"]:
            mark = "ok " if d["hit"] and (d["parsed_ok"] or d["stored_due_date"] is None and d["stored_status"] == "needs_review") else ("RAW" if d["hit"] else "MISS")
            lines.append(f"    [{mark}] {d['title']} "
                         f"(stored due={d['stored_due_date']!r} status={d['stored_status']})")
    return "\n".join(lines)
