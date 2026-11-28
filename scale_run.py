"""
scale_run.py — resumable batch runner over the UNCHANGED ingest -> extract -> verify path.

  Dry-run (fixture mode, 5 docs, $0, scratch DB + scratch trace):
      python scale_run.py --dry-run

  Live (the single pre-committed scale run):
      python scale_run.py --live

  Fixture restore after a live run (delete live-written fixtures, verify the
  5 proof fixtures byte-identical):
      python scale_run.py --restore-fixtures

Live behavior:
  - Reads scale_manifest.json eligible entries in order; each document goes
    through ingest_document() with db_path=scale.db (the production demo
    ledger is never touched).
  - Every API turn appends to the project's single trace.jsonl, so the
    spend audit stays unified.
  - Gates checked before every document: this run's spend (scale.db live
    sum) must stay under RUN_GATE_USD ($4.00), and total event spend
    (trace baseline + run spend) under EVENT_GATE_USD ($8.00, the same
    value BudgetGuard enforces). The first breach stops the run cleanly;
    stopping at the gate is a successful outcome.
  - Per-document failures (timeouts, API errors, unparseable documents)
    are retried at most once, then recorded in the state file and counted.
  - Cumulative docs / tokens / dollars print after every tranche of 50
    documents and at the end.
  - Progress lives in scale_progress.json (gitignored); re-running resumes.

No pipeline code is modified or monkeypatched on the live path: the only
difference from app ingestion is the db_path argument.
"""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).parent
MANIFEST_PATH = BASE_DIR / "scale_manifest.json"
CORPUS_DIR = BASE_DIR / "scale_corpus"
SCALE_DB = BASE_DIR / "scale.db"
STATE_PATH = BASE_DIR / "scale_progress.json"
TRACE_PATH = BASE_DIR / "trace.jsonl"
FIXTURES_DIR = BASE_DIR / "fixtures"
DOTENV_PATH = BASE_DIR / ".env"

RUN_GATE_USD = 4.00
EVENT_GATE_USD = 8.00
TRANCHE_SIZE = 50
MAX_ATTEMPTS = 2  # initial try + at most one retry
DRY_RUN_DOCS = 5


# ── pure helpers (no docket imports; safe for tests) ──────────────────────────

def load_dotenv_key(dotenv_path: Path = DOTENV_PATH) -> str:
    """Read MODEL_API_KEY from the environment or the .env file (never printed)."""
    key = os.environ.get("MODEL_API_KEY", "")
    if key:
        return key
    if dotenv_path.exists():
        for line in dotenv_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("MODEL_API_KEY="):
                return line.split("=", 1)[1].strip()
    return ""


def trace_live_spend(trace_path: Path = TRACE_PATH) -> float:
    """Sum cost_usd over mode=='live' rows in trace.jsonl (the audit source)."""
    total = 0.0
    if not trace_path.exists():
        return total
    with open(trace_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("mode") == "live":
                total += float(row.get("cost_usd") or 0.0)
    return total


def run_spend(db_path: Path) -> tuple[int, int, int, float]:
    """(input_tokens, output_tokens, turns, dollars) of live rows in a DB."""
    import sqlite3

    if not db_path.exists():
        return (0, 0, 0, 0.0)
    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute(
            "SELECT COUNT(1), COALESCE(SUM(input_tokens),0),"
            " COALESCE(SUM(output_tokens),0), COALESCE(SUM(cost_usd),0.0)"
            " FROM api_calls WHERE mode='live'"
        ).fetchone()
    except Exception:
        return (0, 0, 0, 0.0)
    finally:
        conn.close()
    turns, in_tok, out_tok, dollars = row
    return (int(in_tok), int(out_tok), int(turns), float(dollars))


def fixture_snapshot(fixtures_dir: Path = FIXTURES_DIR) -> dict[str, str]:
    """Map fixture filename -> sha256 (pre-run; newcomers are removed after)."""
    snap = {}
    if not fixtures_dir.exists():
        return snap
    for path in sorted(fixtures_dir.glob("*.json")):
        snap[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return snap


def load_state(state_path: Path) -> dict:
    if state_path.exists():
        try:
            return json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"docs": {}}


def save_state(state_path: Path, state: dict) -> None:
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    state_path.write_text(json.dumps(state, indent=1), encoding="utf-8")


def eligible_entries(manifest_path: Path = MANIFEST_PATH) -> list[dict]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return [e for e in manifest["entries"] if e["eligible"]]


def db_filenames(db_path: Path) -> set[str]:
    """Filenames already ingested into a DB (resume safety net)."""
    import sqlite3

    if not db_path.exists():
        return set()
    conn = sqlite3.connect(str(db_path))
    try:
        return {r[0] for r in conn.execute("SELECT filename FROM documents")}
    except Exception:
        return set()
    finally:
        conn.close()


def print_status(tag: str, attempted: int, processed: int, failed: int,
                 db_path: Path, trace_baseline: float) -> None:
    in_tok, out_tok, turns, dollars = run_spend(db_path)
    event = trace_baseline + dollars
    print(f"[{tag}] docs={attempted} processed={processed} failed={failed} "
          f"| turns={turns} tokens in={in_tok} out={out_tok} "
          f"| run=${dollars:.4f} event=${event:.4f}", flush=True)


# ── dry-run scaffolding (fixture mode only; never used live) ─────────────────

def _synthetic_fixture(doc_text: str, model: str = "muse-ember-1.0") -> dict:
    """A minimal valid extraction response whose quote is a real substring."""
    quote = doc_text[:160]
    return {
        "model": model,
        "choices": [{
            "finish_reason": "tool_calls",
            "message": {
                "tool_calls": [
                    {"id": "dry_summary", "type": "function", "function": {
                        "name": "record_document_summary",
                        "arguments": json.dumps({
                            "summary": "Dry-run summary.",
                            "doc_type": "notice",
                        }),
                    }},
                    {"id": "dry_ob0", "type": "function", "function": {
                        "name": "record_obligation",
                        "arguments": json.dumps({
                            "title": "Dry-run obligation",
                            "due_date_text": "January 15, 2027",
                            "source_quote": quote,
                            "action_required": "Dry-run action.",
                        }),
                    }},
                ],
            },
        }],
        "usage": {
            "prompt_tokens": max(1, len(doc_text) // 4),
            "completion_tokens": 200,
            "total_tokens": max(1, len(doc_text) // 4) + 200,
        },
    }


def cmd_dry_run() -> int:
    """Fixture-mode plumbing check on DRY_RUN_DOCS docs: $0, scratch DB/trace."""
    import shutil

    os.environ["DOCKET_MODE"] = "fixture"
    import ember  # noqa: E402  (imported after DOCKET_MODE is set)
    import trace as trace_mod  # noqa: E402
    from ingest import ingest_document  # noqa: E402

    scratch = BASE_DIR / "bobsessions" / "112726" / "scale_dryrun"
    if scratch.exists():
        shutil.rmtree(scratch)
    fixture_dir = scratch / "fixtures"
    fixture_dir.mkdir(parents=True, exist_ok=True)
    dry_db = scratch / "dryrun.db"
    dry_trace = scratch / "dryrun_trace.jsonl"
    dry_trace.write_text("", encoding="utf-8")

    entries = eligible_entries()[:DRY_RUN_DOCS]
    if len(entries) < DRY_RUN_DOCS:
        print(f"dry-run needs {DRY_RUN_DOCS} eligible texts; "
              f"manifest has {len(entries)}", file=sys.stderr)
        return 1

    for entry in entries:
        text = (CORPUS_DIR / f"{entry['document_number']}.txt").read_text(
            encoding="utf-8")
        slug = "".join(c if (c.isalnum() or c in "-_") else "_"
                       for c in f"{entry['document_number']}.txt")
        (fixture_dir / f"{slug}.json").write_text(
            json.dumps(_synthetic_fixture(text)), encoding="utf-8")

    # Redirect fixture reads + trace writes to scratch (dry-run only).
    ember.FIXTURES_DIR = fixture_dir
    real_record = trace_mod.record_api_call

    def dry_record(*args, **kwargs):
        kwargs["trace_path"] = dry_trace
        return real_record(*args, **kwargs)

    ember.record_api_call = dry_record

    processed = failed = 0
    for i, entry in enumerate(entries, 1):
        docnum = entry["document_number"]
        try:
            ingest_document(CORPUS_DIR / f"{docnum}.txt", db_path=dry_db)
            processed += 1
            print(f"[dry {i}/{len(entries)}] {docnum} processed", flush=True)
        except Exception as exc:  # noqa: BLE001 — dry-run reports, never raises
            failed += 1
            print(f"[dry {i}/{len(entries)}] {docnum} FAILED: {exc}", flush=True)

    in_tok, out_tok, turns, dollars = run_spend(dry_db)
    print(f"[DRY DONE] docs={len(entries)} processed={processed} "
          f"failed={failed} | live spend=${dollars:.4f} (must be $0) "
          f"(trace scratch rows: "
          f"{sum(1 for _ in dry_trace.read_text(encoding='utf-8').splitlines())})",
          flush=True)
    assert dollars == 0.0, "dry-run must spend $0"
    print("[DRY DONE] scratch trace holds the dry-run rows; the real "
          "trace.jsonl and production DB were never opened for write.",
          flush=True)
    return 0 if failed == 0 else 1


# ── live run (unchanged pipeline; db_path is the only difference) ─────────────

def cmd_live() -> int:
    key = load_dotenv_key()
    if not key:
        print("live run needs MODEL_API_KEY (env or .env)", file=sys.stderr)
        return 1
    os.environ["MODEL_API_KEY"] = key
    os.environ["DOCKET_MODE"] = "live"
    from ingest import ingest_document  # noqa: E402
    from budget import BudgetExceededError  # noqa: E402

    entries = eligible_entries()
    state = load_state(STATE_PATH)
    docs_state: dict = state.setdefault("docs", {})
    if "_fixture_snapshot" not in state:
        state["_fixture_snapshot"] = fixture_snapshot()
    if "_trace_baseline" not in state:
        state["_trace_baseline"] = trace_live_spend()
    trace_baseline = float(state["_trace_baseline"])
    already_in_db = db_filenames(SCALE_DB)
    save_state(STATE_PATH, state)

    total = len(entries)
    attempted = processed = failed = 0
    pending = []
    for entry in entries:
        docnum = entry["document_number"]
        filename = f"{docnum}.txt"
        st = docs_state.get(docnum, {}).get("status")
        if st in {"processed", "failed"} or filename in already_in_db:
            attempted += 1
            if st == "failed" and filename not in already_in_db:
                failed += 1
            else:
                processed += 1
                docs_state.setdefault(docnum, {})["status"] = "processed"
        else:
            pending.append(entry)
    print(f"[LIVE] manifest eligible={total} resume_skip={attempted} "
          f"pending={len(pending)} trace_baseline=${trace_baseline:.4f} "
          f"run_gate=${RUN_GATE_USD:.2f} event_gate=${EVENT_GATE_USD:.2f}",
          flush=True)

    stop_reason = "complete"
    try:
        for entry in pending:
            _, _, _, run_dollars = run_spend(SCALE_DB)
            event_spend = trace_baseline + run_dollars
            if run_dollars >= RUN_GATE_USD:
                stop_reason = (f"run gate reached (${run_dollars:.4f} >= "
                               f"${RUN_GATE_USD:.2f})")
                break
            if event_spend >= EVENT_GATE_USD:
                stop_reason = (f"event gate reached (${event_spend:.4f} >= "
                               f"${EVENT_GATE_USD:.2f})")
                break
            docnum = entry["document_number"]
            path = CORPUS_DIR / f"{docnum}.txt"
            if not path.exists():
                docs_state[docnum] = {"status": "failed", "attempts": 0,
                                      "error": "corpus text missing"}
                attempted += 1
                failed += 1
                print(f"[{attempted}/{total}] {docnum} FAILED: text missing",
                      flush=True)
                continue
            error = None
            for attempt in range(1, MAX_ATTEMPTS + 1):
                try:
                    ingest_document(path, db_path=SCALE_DB)
                    error = None
                    break
                except BudgetExceededError as exc:
                    save_state(STATE_PATH, state)
                    print(f"[LIVE] BudgetGuard tripped: {exc}", flush=True)
                    return 0
                except KeyboardInterrupt:
                    save_state(STATE_PATH, state)
                    print("[LIVE] interrupted; state saved, resume by re-running",
                          flush=True)
                    raise
                except Exception as exc:  # noqa: BLE001 — counted, reported
                    error = f"{type(exc).__name__}: {exc}"[:300]
                    if attempt < MAX_ATTEMPTS:
                        print(f"[{attempted + 1}/{total}] {docnum} "
                              f"attempt {attempt} failed, retrying: {error}",
                              flush=True)
            attempted += 1
            if error is None:
                processed += 1
                docs_state[docnum] = {"status": "processed",
                                      "attempts": attempt}
                print(f"[{attempted}/{total}] {docnum} processed", flush=True)
            else:
                failed += 1
                docs_state[docnum] = {"status": "failed",
                                      "attempts": MAX_ATTEMPTS, "error": error}
                print(f"[{attempted}/{total}] {docnum} FAILED: {error}",
                      flush=True)
            save_state(STATE_PATH, state)
            if attempted % TRANCHE_SIZE == 0:
                print_status(f"TRANCHE {attempted // TRANCHE_SIZE}",
                             attempted, processed, failed,
                             SCALE_DB, trace_baseline)
    finally:
        save_state(STATE_PATH, state)

    print(f"[LIVE] {stop_reason}: attempted={attempted}/{total}", flush=True)
    print_status("FINAL", attempted, processed, failed, SCALE_DB, trace_baseline)
    return 0


# ── fixture restore (post-run cleanup; Sessions 4/5 tradition) ────────────────

def cmd_restore_fixtures() -> int:
    state = load_state(STATE_PATH)
    snapshot = state.get("_fixture_snapshot")
    if not snapshot:
        print("no fixture snapshot in state; refusing to guess", file=sys.stderr)
        return 1
    removed, verified, altered = [], [], []
    for path in sorted(FIXTURES_DIR.glob("*.json")):
        if path.name not in snapshot:
            path.unlink()
            removed.append(path.name)
        elif hashlib.sha256(path.read_bytes()).hexdigest() == snapshot[path.name]:
            verified.append(path.name)
        else:
            altered.append(path.name)
    print(f"removed {len(removed)} live-written fixture(s); "
          f"verified {len(verified)} byte-identical; altered: {altered}",
          flush=True)
    for name in removed[:10]:
        print(f"  - {name}", flush=True)
    if len(removed) > 10:
        print(f"  ... and {len(removed) - 10} more", flush=True)
    return 0 if not altered else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true",
                       help="fixture-mode check on 5 docs ($0)")
    group.add_argument("--live", action="store_true",
                       help="the single pre-committed live batch run")
    group.add_argument("--restore-fixtures", action="store_true",
                       help="remove live-written fixtures; verify proof set")
    args = parser.parse_args(argv)
    if args.dry_run:
        return cmd_dry_run()
    if args.live:
        return cmd_live()
    return cmd_restore_fixtures()


if __name__ == "__main__":
    sys.exit(main())
