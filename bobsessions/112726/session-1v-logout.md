**Session 1V is complete. 98/98 tests green before and after. No new features built.**

Mode: fixture only. No live API calls made; no API key entered. `trace.jsonl` census: 121 rows, all `mode=fixture`, $0.00 live spend.

---

## Test counts

- Before fixes: **98 passed, 0 failed** (8 BudgetGuard / 8 cost math / 6 trace / 39 ingest / 37 extraction).
- After fixes: **98 passed, 0 failed** (identical — the only fix was committing `.gitignore`, no code changed).
- On the Session 0 claim of 22/22: **confirmed**. The Session 0 subset (8 + 8 + 6 = 22) is green; Session 1 added 76 more, all green.
- Env note: `pypdf` is not installed in this environment, so `test_pdf_import_graceful` PASSED via the graceful-`RuntimeError` branch (Session 1 reported it skipped with `pypdf` installed). Total collected is 98 either way.

## Acceptance inventory

| # | Criterion | Verdict | Evidence |
|---|---|---|---|
| S1.1 | All five corpus files ingest through the ingest endpoint | MET | Probe 1V-A: `api_ingest` × 5 → doc_ids 1–5; `tests/test_ingest.py::TestCorpusIngestion` (35 cases) + `TestFullCorpusRun` (4) |
| S1.2 | Extracted text contains ground-truth strings per doc | MET | Probe 1V-B/D: every `due_date_raw_contains` / `source_quote_contains` from all five `corpus/*.ground_truth.json` present in `extract_text()` output; `test_raw_text_contains_known_string` (5) |
| S1.3 | Documents stored with raw text | MET | `test_document_stored_in_db` (5), `test_raw_text_non_empty` (5) |
| S2.1 | Extraction pipeline end-to-end in fixture mode, all five docs | MET | Probe 1V-A: 5 docs → 12 obligations, 5 fixture `api_calls` rows; `test_ingest.py` full file (39) |
| S2.2 | Quote verifier rejects fabricated quote | MET | Probe 1V-B/A: fabricated quote → 0 rows + `[REJECTED]` logged; code `ingest.py:160-166` |
| S2.3 | Unparseable date → `needs_review`, raw preserved | MET | Probe 1V-B/B (synthetic: `'whenever you feel like it'` → `needs_review`, raw preserved) and 1V-B/C (real `lease-excerpt.txt` fixture: `'1st of each month'`, `'5th of the month'` → `needs_review`); `parse_date` None-tests (7) |
| S3.1 | Ledger sorts by due date | MET | Probe 1V-A sort check: 10 dated rows ASC + 2 NULLs last from live `api_obligations`; `main.py:77-91` |
| S3.2 | Past-due obligation flagged overdue | MET | Probe 1V-C executed the **shipped** `isOverdue`/`fmtDate` from `static/index.html` under node: past → `true`, future/`null`/empty → `false`; badge render `static/index.html:280-282`. Qualifier: fixture corpus holds no past-due dates (all 2027+), so shown against the shipped function, not ledger data |
| S3.3 | Cost meter reads `trace.jsonl`/`api_calls`, $0 live in fixture | MET | Probe 1V-A: `api_cost` → 5 calls, 2610 in / 1365 out tokens, `live_cost_usd=0.0`; Probe 1V-D: `trace.jsonl` holds the 5 fixture rows; `test_trace.py` (6) + `test_cost_math.py` (8) |
| S0.1 | BudgetGuard refuses at cumulative ≥ $8.00 | MET | `test_guard_trips_at_cap`, `test_multiple_partial_spends_accumulate` (+6 more in `tests/test_budget.py`); `budget.py:56` (`>=`) |
| S0.2 | `.env` listed in `.gitignore` | MET | `git check-ignore -v .env` → `.gitignore:28:.env` (committed this session, was a dangling working-tree change) |
| S0.3 | No API key/secret in tracked tree | MET | Scan of all 38 tracked files — counts only: `MODEL_API_KEY=<value>` ×3 (code assignment in `config.py`, docs in `README.md`, dummy placeholder in `.env.example`), `sk-` ×0, `api.meta.ai` ×3 (public endpoint/docs). No credential values present |

Probe scripts (throwaway, outside repo): `probe_endpoint.py` (1V-A), `probe_verify.py` (1V-B), `probe_overdue.py` + `check-overdue.js` (1V-C), `probe_secrets.py` (1V-D), `probe_env.py` (1V-E), `probe_envshape.py` (1V-F).

Caveat: the sandbox forbids socket creation, so HTTP transport (`TestClient`/live `uvicorn`) could not run; 1V-A calls the shipped FastAPI handlers directly with in-memory `UploadFile`s. Routing/multipart parsing remain framework concerns.

## Fixes (one commit)

- `.gitignore`: committed the `+.env` entry (`git check-ignore -v .env` proves it; full suite re-run 98/98 proves nothing regressed).

## Gaps (unbuilt)

- None. Every criterion is MET; no Session 2–4 feature work was needed or done.

## Observations (not criterion failures — for David)

- **Local `.env` (untracked, gitignored, will NOT push) holds a 48-char key-shaped value, not the placeholder.** Treat as a possible live credential: never `git add` it; rotate it if it was pasted anywhere shared. Value never printed.
- `api_ingest` (`main.py:56-57`) claims duplicate filenames clobber, but `Path.rename` raises on Windows when the target exists. Re-uploading the same filename will 500 on Windows. Left untouched (out of scope).
- `requirements.txt` lists `pypdf` but it is not installed here; PDF ingest raises the graceful `RuntimeError`. `pip install -r requirements.txt` before demo.
- Left untracked for David to decide: `bobsessions/112726/session-1-logout.md`, `bobsessions/112726/session-1v-verification-pack.md`, `pytest-of-fapul/` (stray test-output dir, safe to delete).

## Push command for David (VS Code terminal)

No remote is configured yet. Create the empty repo `fapulito/docket` on GitHub first (no README/license), then run:

```bash
git remote add origin https://github.com/fapulito/docket.git
git push -u origin main
```
