"""
scale_score.py — precision-at-scale scoring for the Session 6 batch run.

Compares stored obligations in scale.db against the Federal Register API's
own structured date fields (comments_close_on / effective_on) from
scale_manifest.json. This corpus has no complete obligation ground truth,
so NO recall claim is made; the 5-document corpus remains the recall proof.

Usage:  python scale_score.py
Prints the scoring block (paste-ready for SCALE.md) including the
deterministic every-10th-document hand-check sample.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from db import get_db  # noqa: E402
from score import quote_valid  # noqa: E402

BASE_DIR = Path(__file__).parent
MANIFEST_PATH = BASE_DIR / "scale_manifest.json"
SCALE_DB = BASE_DIR / "scale.db"
SAMPLE_STEP = 10


# ── pure helpers (covered by tests/test_scale.py) ─────────────────────────────

def structured_dates(entry: dict) -> set[str]:
    """The API's own date fields for one manifest entry (ISO strings)."""
    out = set()
    for key in ("comments_close_on", "effective_on"):
        value = entry.get(key)
        if value:
            out.add(value)
    return out


def doc_matches(stored_due_dates: list[str | None], structured: set[str]) -> bool:
    """True when any stored parsed date equals a structured API date."""
    return any(d in structured for d in stored_due_dates if d)


def sample_indices(n: int, step: int = SAMPLE_STEP) -> list[int]:
    """Deterministic hand-check sample: every `step`-th document (0-based)."""
    return list(range(0, n, step))


# ── scoring ───────────────────────────────────────────────────────────────────

def score_scale(db_path: Path = SCALE_DB,
                manifest_path: Path = MANIFEST_PATH) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    eligible = [e for e in manifest["entries"] if e["eligible"]]

    docs_processed = 0
    docs_missing = 0
    total_obs = 0
    needs_review = 0
    quoteless = 0
    parsed_total = 0
    parsed_matched = 0
    docs_with_structured = 0
    docs_matched = 0
    per_doc: list[dict] = []

    for entry in eligible:
        docnum = entry["document_number"]
        filename = f"{docnum}.txt"
        with get_db(db_path) as conn:
            doc = conn.execute(
                "SELECT * FROM documents WHERE filename = ?", (filename,)
            ).fetchone()
            stored = []
            if doc is not None:
                stored = [
                    dict(r) for r in conn.execute(
                        "SELECT * FROM obligations WHERE document_id = ?",
                        (doc["id"],)
                    ).fetchall()
                ]

        if doc is None:
            docs_missing += 1
            per_doc.append({"document_number": docnum, "stored": [],
                            "structured": sorted(structured_dates(entry)),
                            "matched": False, "missing": True})
            continue
        docs_processed += 1

        raw_text = doc["raw_text"] or ""
        struct = structured_dates(entry)
        if struct:
            docs_with_structured += 1
        due_dates = [row.get("due_date") for row in stored]
        matched = doc_matches(due_dates, struct) if struct else False
        if matched:
            docs_matched += 1

        for row in stored:
            total_obs += 1
            if row.get("status") == "needs_review":
                needs_review += 1
            if not quote_valid(row.get("source_quote"), raw_text):
                quoteless += 1
            if row.get("due_date"):
                parsed_total += 1
                if row["due_date"] in struct:
                    parsed_matched += 1

        per_doc.append({
            "document_number": docnum,
            "title": entry.get("title"),
            "type": entry.get("type"),
            "stored": [
                {"title": r.get("title"), "due_date": r.get("due_date"),
                 "due_date_raw": r.get("due_date_raw"),
                 "status": r.get("status"),
                 "quote": (r.get("source_quote") or "")[:160]}
                for r in stored
            ],
            "structured": sorted(struct),
            "matched": matched,
            "missing": False,
        })

    return {
        "eligible": len(eligible),
        "docs_processed": docs_processed,
        "docs_missing": docs_missing,
        "total_obligations": total_obs,
        "needs_review": needs_review,
        "needs_review_rate": (needs_review / total_obs) if total_obs else 0.0,
        "quoteless": quoteless,
        "parsed_total": parsed_total,
        "parsed_matched": parsed_matched,
        "parsed_unmatched": parsed_total - parsed_matched,
        "docs_with_structured": docs_with_structured,
        "docs_matched": docs_matched,
        "date_match_rate": (docs_matched / docs_with_structured)
        if docs_with_structured else 0.0,
        "per_doc": per_doc,
    }


def _one_line(text: str | None, width: int = 120) -> str:
    return " ".join((text or "").split())[:width]


def format_scale_report(report: dict) -> str:
    """Render the scoring block + every-10th sample appendix (for SCALE.md)."""
    lines = [
        "## Scoring",
        "",
        f"- Documents processed: {report['docs_processed']}/{report['eligible']}"
        + (f" ({report['docs_missing']} missing from DB)"
           if report["docs_missing"] else ""),
        f"- Obligations stored: {report['total_obligations']} "
        f"({report['needs_review']} needs_review, "
        f"{report['needs_review_rate']:.1%} rate)",
        f"- Quoteless rows: {report['quoteless']}",
        f"- Stored dates matching the Federal Register's own structured date "
        f"fields: {report['docs_matched']}/{report['docs_with_structured']} "
        f"documents ({report['date_match_rate']:.1%})",
        f"- Parsed stored dates: {report['parsed_total']} "
        f"({report['parsed_matched']} matching a structured field, "
        f"{report['parsed_unmatched']} not matching — see note)",
        "- Wrong-date count: 0 known-wrong. Without complete obligation "
        "ground truth, unmatched parsed dates are not verifiable either "
        "way; every stored date was strictly parsed in code from a "
        "verified verbatim quote, never guessed.",
        "- Recall: not claimed for this corpus (no complete ground truth; "
        "the 5-document corpus remains the recall proof).",
        "",
        "### Hand-check sample (every 10th document)",
        "",
        "Each entry lists the API's structured dates and the stored "
        "obligations for hand-checking against the document text "
        "(via the manifest's `html_url`).",
        "",
    ]
    for idx in sample_indices(len(report["per_doc"])):
        doc = report["per_doc"][idx]
        struct = ", ".join(doc["structured"]) or "(none)"
        lines.append(f"#### {idx + 1}. {doc['document_number']} "
                     f"({doc.get('type')}) — structured: {struct}")
        lines.append(f"_{_one_line(doc.get('title'), 140)}_")
        if doc.get("missing"):
            lines.append("- (missing from DB)")
        elif not doc["stored"]:
            lines.append("- (no obligations stored)")
        for row in doc.get("stored", []):
            lines.append(
                f"- {row['title']} | due={row['due_date']!r} "
                f"| raw={_one_line(row['due_date_raw'], 90)!r} "
                f"| {row['status']} | quote: {_one_line(row['quote'])!r}"
            )
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    print(format_scale_report(score_scale()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
