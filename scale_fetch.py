"""
scale_fetch.py — Federal Register scale-corpus tooling (Session 6).

Two subcommands:

  python scale_fetch.py build   Scan the Federal Register API (newest first),
                                select deadline-dense documents, download raw
                                texts into scale_corpus/, and write
                                scale_manifest.json. Raw texts stay out of git;
                                the manifest + this script are the reproducible
                                artifact.

  python scale_fetch.py fetch   Rebuild scale_corpus/ from scale_manifest.json
                                alone (no API search needed).

Selection rule (deterministic, recorded in the manifest):
  1. Candidate pool: newest-first documents with full raw text available
     (raw_text_url present) AND at least one structured date field
     (comments_close_on and/or effective_on).
  2. Priority order: documents carrying comments_close_on first (newest
     first), then effective_on-only documents (newest first). Within the
     same publication date, higher document_number first.
  3. Size filter: raw-text length <= SIZE_LIMIT_CHARS (~48k chars).
     Oversize documents are recorded in the manifest as skipped (with
     their URL + char count) and counted — never chunked.
  4. Stop downloading once TARGET_ELIGIBLE eligible documents are found.
     Documents never downloaded are not in the manifest.

Manifest accounting invariant:
  len(entries) == eligible + skipped_oversize
"""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

BASE_DIR = Path(__file__).parent
MANIFEST_PATH = BASE_DIR / "scale_manifest.json"
CORPUS_DIR = BASE_DIR / "scale_corpus"

FR_LIST_URL = "https://www.federalregister.gov/api/v1/documents.json"
PER_PAGE = 1000
MAX_PAGES = 6
SIZE_LIMIT_CHARS = 48_000
TARGET_ELIGIBLE = 500

LIST_FIELDS = [
    "document_number", "title", "type", "publication_date", "citation",
    "html_url", "raw_text_url", "comments_close_on", "effective_on",
]

REQUEST_SLEEP_S = 0.2
REQUEST_RETRIES = 2


def _get(client: httpx.Client, url: str, params=None) -> httpx.Response:
    """GET with retries on transient errors; raises on final failure."""
    last = None
    for attempt in range(REQUEST_RETRIES + 1):
        try:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            return resp
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            last = exc
            time.sleep(1.0 + attempt)
    raise last


def _list_params(page: int) -> list[tuple[str, str]]:
    params: list[tuple[str, str]] = [
        ("per_page", str(PER_PAGE)),
        ("page", str(page)),
        ("order", "newest"),
    ]
    for field in LIST_FIELDS:
        params.append(("fields[]", field))
    return params


def collect_candidates(client: httpx.Client) -> tuple[list[dict], int]:
    """Scan list pages newest-first; return (date-bearing candidates, scanned)."""
    candidates: list[dict] = []
    scanned = 0
    for page in range(1, MAX_PAGES + 1):
        resp = _get(client, FR_LIST_URL, params=_list_params(page))
        results = resp.json().get("results", [])
        if not results:
            break
        scanned += len(results)
        for doc in results:
            if not doc.get("raw_text_url"):
                continue
            if not (doc.get("comments_close_on") or doc.get("effective_on")):
                continue
            candidates.append(doc)
        time.sleep(REQUEST_SLEEP_S)
    return candidates, scanned


def priority_order(candidates: list[dict]) -> list[dict]:
    """comments_close_on carriers first, then effective_on-only; newest first."""

    def key(doc: dict):
        has_comments = 1 if doc.get("comments_close_on") else 0
        return (
            has_comments,
            doc.get("publication_date") or "",
            doc.get("document_number") or "",
        )

    return sorted(candidates, key=key, reverse=True)


def download_text(client: httpx.Client, url: str) -> str:
    return _get(client, url).text


def cmd_build() -> int:
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=60) as client:
        candidates, scanned = collect_candidates(client)
        ordered = priority_order(candidates)
        print(f"scanned={scanned} date_bearing={len(candidates)}", flush=True)

        entries: list[dict] = []
        eligible = 0
        for doc in ordered:
            if eligible >= TARGET_ELIGIBLE:
                break
            docnum = doc["document_number"]
            try:
                text = download_text(client, doc["raw_text_url"])
            except httpx.HTTPError as exc:
                print(f"[UNFETCHABLE] {docnum}: {exc}", flush=True)
                continue
            char_count = len(text)
            ok = char_count <= SIZE_LIMIT_CHARS
            entries.append({
                "document_number": docnum,
                "title": doc.get("title"),
                "type": doc.get("type"),
                "publication_date": doc.get("publication_date"),
                "citation": doc.get("citation"),
                "html_url": doc.get("html_url"),
                "raw_text_url": doc.get("raw_text_url"),
                "comments_close_on": doc.get("comments_close_on"),
                "effective_on": doc.get("effective_on"),
                "char_count": char_count,
                "eligible": ok,
                "skip_reason": None if ok else "oversize",
            })
            if ok:
                (CORPUS_DIR / f"{docnum}.txt").write_text(text, encoding="utf-8")
                eligible += 1
            else:
                print(f"[OVERSIZE] {docnum}: {char_count} chars", flush=True)
            time.sleep(REQUEST_SLEEP_S)

    skipped = len(entries) - eligible
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": FR_LIST_URL,
        "ordering_rule": "comments_close_on carriers first, then effective_on-only; newest first",
        "size_limit_chars": SIZE_LIMIT_CHARS,
        "target_eligible": TARGET_ELIGIBLE,
        "scanned": scanned,
        "eligible": eligible,
        "skipped_oversize": skipped,
        "entries": entries,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"manifest: {MANIFEST_PATH} eligible={eligible} skipped_oversize={skipped} "
          f"entries={len(entries)}", flush=True)
    return 0


def cmd_fetch() -> int:
    """Rebuild scale_corpus/ from the manifest alone (eligible entries)."""
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    wanted = [e for e in manifest["entries"] if e["eligible"]]
    done = 0
    with httpx.Client(timeout=60) as client:
        for entry in wanted:
            dest = CORPUS_DIR / f"{entry['document_number']}.txt"
            if dest.exists():
                done += 1
                continue
            text = download_text(client, entry["raw_text_url"])
            if len(text) != entry["char_count"]:
                print(f"[WARN] {entry['document_number']}: char_count now "
                      f"{len(text)}, manifest says {entry['char_count']}", flush=True)
            dest.write_text(text, encoding="utf-8")
            done += 1
            time.sleep(REQUEST_SLEEP_S)
    print(f"corpus: {done}/{len(wanted)} texts present in {CORPUS_DIR}", flush=True)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"build", "fetch"}:
        print("usage: python scale_fetch.py {build|fetch}", file=sys.stderr)
        sys.exit(2)
    sys.exit(cmd_build() if sys.argv[1] == "build" else cmd_fetch())
