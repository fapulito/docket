# Docket

**Deadline clerk for people buried in paperwork.**

Drop a document → Ember extracts obligations → code validates dates → sorted deadline ledger with overdue highlighting.

Hackathon: Muse Ember Micro-Hackathon · Prize lane: Scale the Real World  
Submission due: Wed Dec 2, 2026, 9:00 PM ET

---

## Quick start

```bash
pip install -r requirements.txt

# Run against fixtures (no API key required, $0 spend)
uvicorn main:app --reload
# → open http://localhost:8000
```

## Live mode (Session 2+)

```bash
export MODEL_API_KEY=<your key>
export DOCKET_MODE=live
uvicorn main:app --reload
```

Confirm `EMBER_MODEL` and pricing at [dev.meta.ai](https://dev.meta.ai) before any bulk run — do not use the default model string in production without verifying it.

## Tests

```bash
pytest tests/ -v
```

All tests run in fixture mode ($0 spend).

## Configuration

| Variable | Default | Description |
|---|---|---|
| `DOCKET_MODE` | `fixture` | `fixture` or `live` |
| `MODEL_API_KEY` | — | Meta Model API key |
| `EMBER_MODEL` | `muse-ember-1.0` | Confirmed via `GET /v1/models`, Session 2 |
| `EMBER_BASE_URL` | `https://api.meta.ai/v1` | API base URL |
| `EMBER_PRICE_IN_PER_MTOK` | `0.18` | Input price per million tokens (USD) |
| `EMBER_PRICE_OUT_PER_MTOK` | `0.60` | Output price per million tokens (USD) |
| `BUDGET_HARD_STOP_USD` | `8.00` | Hard cap on live spend |

## Design principles

- **The model proposes, code disposes.** Ember extracts candidate date strings; Python parses and validates them. Unparseable dates land as `needs_review` — never silently dropped.
- **Every obligation is checkable.** Each row carries a verbatim `source_quote` verified as a substring of the source document. No quote → row rejected and logged.
- **Fixture-first.** All dev and tests replay recorded responses. Live calls only at named checkpoints.
- **The trace is a feature.** Every call appends to `trace.jsonl` — the submission's required prompt/token trace and the source for the in-app cost meter.

## Budget allocation (total event ≤ $10 Ember)

| Checkpoint | Allocation |
|---|---|
| Session 2 smoke tests | ≤ $0.25 |
| Session 4 full corpus | ≤ $1.50 |
| Demo-day rerun | ≤ $0.50 |
| Reserve | ≈ $7.75 |

Hard stop enforced in code: `BudgetGuard` refuses live calls once cumulative live spend ≥ $8.00.

## Spend audit: how the trace proves the cap

Every API call — fixture or live — appends one JSON line to `trace.jsonl` with
`mode`, `model`, `input_tokens`, `output_tokens`, and `cost_usd` (fixture rows
are always `$0`). The same rows mirror into SQLite `api_calls`, which powers
the in-app cost meter (`/api/cost`) and the `BudgetGuard` check. To audit:

```bash
python -c "import json; rows=[json.loads(l) for l in open('trace.jsonl')]; print('live spend: $%.4f' % sum(r['cost_usd'] for r in rows if r['mode']=='live'))"
```

Tokens are exact; dollars follow the configured per-MTok pricing. Export the
trace anytime from the UI (**Export trace**) or `GET /api/trace/export`.

## Proof run (Session 4)

`score.py` scores the corpus against `corpus/*.ground_truth.json`
(recall ≥ 90%, parsed-date accuracy ≥ 90%, zero quoteless rows):

| Run | Recall | Parsed | Quoteless | Cost |
|---|---|---|---|---|
| Fixture | 12/12 (100%) | 10/11 (90.9%) | 0 | $0 |
| Live run 3 | 12/12 (100%) | 9/11 (81.8%) | 0 | $0.0184 |

Both live parsed-misses are correct `needs_review` outcomes, not errors: a
recurring phrase ("the 1st of each month", no year exists to parse) and a
window requiring date arithmetic ("within 21 days of …"). The pipeline refuses
to guess dates — that refusal is the design, and the raw strings are preserved
in the ledger for review.

## Project layout

```
config.py        — env-driven configuration, pricing math
db.py            — SQLite schema + get_db context manager
trace.py         — trace.jsonl writer + cost_summary
budget.py        — BudgetGuard (hard spend cap)
prompts.py       — versioned Ember system prompt
tools.py         — Ember tool schemas (record_document_summary, record_obligation)
ember.py         — API client with fixture replay + multi-turn tool loop
ingest.py        — text extraction, date parsing, obligation pipeline
score.py         — ground-truth scorer for proof runs
main.py          — FastAPI app + API routes
static/          — single-page UI (cost meter + deadline ledger)
corpus/          — synthetic fixture documents + ground_truth.json
fixtures/        — recorded Ember responses (replayed in fixture mode)
tests/           — pytest suite (runs at $0)
trace.jsonl      — append-only API call log (gitignored at runtime)
SUBMISSION.md    — hackathon submission writeup draft
DEMO.md          — 3-minute demo video script + shot list
```
