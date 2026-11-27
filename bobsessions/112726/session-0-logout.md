**Session 0 is complete. 22/22 tests green.**

---

Here's what was built:

## What's in the repo

| File | Purpose |
|---|---|
| [`config.py`](config.py) | Env-driven config — model ID, pricing, budget cap, `cost_usd()` |
| [`db.py`](db.py) | SQLite schema (`documents`, `obligations`, `api_calls`) + `get_db` context manager |
| [`trace.py`](trace.py) | Appends every API call to both `trace.jsonl` and SQLite; `cost_summary()` for the UI |
| [`budget.py`](budget.py) | `BudgetGuard` — refuses live calls once cumulative spend ≥ $8.00 |
| [`prompts.py`](prompts.py) | Versioned Ember system prompt (extract-only, no inference, verbatim quotes) |
| [`tools.py`](tools.py) | `record_document_summary` + `record_obligation` JSON schemas |
| [`ember.py`](ember.py) | API client — replays `fixtures/<slug>.json` in fixture mode; real `httpx` in live mode; auto-saves fixtures from live calls |
| [`ingest.py`](ingest.py) | Text extraction (PDF/EML/TXT), date parser, source-quote verifier, obligation writer |
| [`main.py`](main.py) | FastAPI app — `/api/ingest`, `/api/obligations`, `/api/documents`, `/api/cost` |
| [`static/index.html`](static/index.html) | Single-page UI: cost meter header + sortable deadline ledger with overdue highlighting + source-quote popover |
| [`corpus/`](corpus/) | 5 synthetic documents + 5 `ground_truth.json` files |
| [`fixtures/`](fixtures/) | 5 handcrafted Ember responses (the whole dev cycle costs $0) |
| [`tests/`](tests/) | 22 pytest tests: BudgetGuard (8), trace (6), cost math (8) |

## Key design decisions confirmed in code

- **`≥` semantics on the cap** — guard trips at exactly $8.00 spent, not just above it
- **Path-keyed DB connections** — each `get_db(db_path)` call correctly isolates to its own DB; tests don't bleed into each other
- **`needs_review` on unparseable dates** — "1st of each month" and "5th of the month" land as `needs_review` with the raw string preserved; zero silent drops
- **Source-quote validation** — any `source_quote` that isn't a verbatim substring of the document is rejected and printed; the row is never written
- **Fixture auto-caching** — a successful live call saves its response to `fixtures/` automatically, so it's free on every subsequent replay