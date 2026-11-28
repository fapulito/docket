<div align="center">

# 📒 Docket

### The deadline clerk for people buried in paperwork

**Drop a document → Ember extracts the obligations → code validates every date → you get a sorted deadline ledger.**

![Muse Ember](https://img.shields.io/badge/model-Muse%20Ember%201.0-orange)
![Tests](https://img.shields.io/badge/tests-166%20passing-brightgreen)
![Live spend](https://img.shields.io/badge/live%20spend-%242.2107%20of%20%2410%20cap-blue)
![Unverified rows](https://img.shields.io/badge/unverified%20rows-0-brightgreen)

🏆 **Muse Ember Micro-Hackathon** · Prize lane: **Scale the Real World**
📅 Submission due: Wed Dec 2, 2026, 9:00 PM ET

</div>

---

## 😩 The problem

Buried in letters, leases, and notices, the dates that matter — *respond by*, *due on*, *effective* — hide in prose. Miss one and the consequences are real: a lapsed benefit, a defaulted lease, a blown deadline. Existing tools summarize. **Docket extracts, verifies, and keeps receipts.**


<p align="center">
  <img src="screenshot_docket.png" width="900" alt="Docket deadline ledger: obligations extracted from five documents, every row backed by a verified source quote">
</p>


## ⚙️ How it works

| Step | What happens |
|---|---|
| 📥 **Ingest** | Drop a `.txt`, `.pdf`, or `.eml` — the document is stored with its full raw text |
| ✨ **Extract** | Muse Ember reads it and proposes obligations via tool calls |
| ✅ **Verify** | Every obligation must carry a **verbatim source quote** — code checks it as a substring of the document. No quote → the row is rejected and logged |
| 🗓️ **Parse** | Code — never the model — parses dates. Anything unparseable becomes `needs_review` with the raw wording preserved. **Nothing is silently dropped, nothing is guessed** |
| 📒 **Ledger** | Obligations land in a ledger sorted by due date, overdue rows highlighted, every row one click from its quote in context |
| 💸 **Meter** | A live cost meter reads the same trace that proves the $10 hackathon cap |

> [!IMPORTANT]
> **Caught live:** during the Session 4 proof runs, the model hallucinated two insurance quotes that do not exist in the source document. The verifier rejected both. Zero unverified rows were stored in any run — fixture or live. That rejection log is the product working as designed.


## 🚀 Quick start

```bash
pip install -r requirements.txt

# Run against fixtures (no API key required, $0 spend)
uvicorn main:app --reload
# → open http://localhost:8000
```

## 🔴 Live mode

```bash
export MODEL_API_KEY=<your key>
export DOCKET_MODE=live
uvicorn main:app --reload
```

Confirm `EMBER_MODEL` and pricing at [dev.meta.ai](https://dev.meta.ai) before any bulk run — do not use the default model string in production without verifying it.

## 🧪 Tests

```bash
pytest tests/ -v
```

**166 tests, all in fixture mode — the entire suite runs at $0 spend.**

## 🧭 Design principles

- 🤖➡️⚖️ **The model proposes, code disposes.** Ember extracts candidate date strings; Python parses and validates them. Unparseable dates land as `needs_review` — never silently dropped.
- 🔍 **Every obligation is checkable.** Each row carries a verbatim `source_quote` verified as a substring of the source document. No quote → row rejected and logged.
- 🎞️ **Fixture-first.** All dev and tests replay recorded responses. Live calls happen only at named checkpoints.
- 🧾 **The trace is a feature.** Every call appends to `trace.jsonl` — the submission's required prompt/token trace and the source for the in-app cost meter.

## 💰 Budget allocation (total event ≤ $10 Ember)

| Checkpoint | Allocation |
|---|---|
| Session 2 smoke tests | ≤ $0.25 |
| Session 4 full corpus | ≤ $1.50 |
| Demo-day rerun | ≤ $0.50 |
| Session 6 scale proof (500 docs, actual) | $2.13 |
| Reserve | ≈ $5.60 |

🛡️ Hard stop enforced in code: `BudgetGuard` refuses live calls once cumulative live spend ≥ $8.00.

## 🔎 Spend audit: how the trace proves the cap

Every API call — fixture or live — appends one JSON line to `trace.jsonl` with
`mode`, `model`, `input_tokens`, `output_tokens`, and `cost_usd` (fixture rows
are always `$0`). The same rows mirror into SQLite `api_calls`, which powers
the in-app cost meter (`/api/cost`) and the `BudgetGuard` check. To audit:

```bash
python -c "import json; rows=[json.loads(l) for l in open('trace.jsonl')]; print('live spend: $%.4f' % sum(r['cost_usd'] for r in rows if r['mode']=='live'))"
```

Tokens are exact; dollars follow the configured per-MTok pricing. Export the
trace anytime from the UI (**Export trace**) or `GET /api/trace/export`.

## 📊 Proof run (Session 4)

`score.py` scores the corpus against `corpus/*.ground_truth.json`
(recall ≥ 90%, parsed-date accuracy ≥ 90%, zero quoteless rows):

| Run | Recall | Parsed | Quoteless | Cost |
|---|---|---|---|---|
| 🎞️ Fixture | 12/12 (100%) | 10/11 (90.9%) | 0 | $0 |
| 🔴 Live run 3 (S4) | 12/12 (100%) | 9/11 (81.8%) | 0 | $0.0184 |
| 🔴 Live run 4 (S5, pre-committed) | 9/12 (75.0%) | 8/9 (88.9%) | 0 | $0.0194 |

Session 5 added a deterministic relative-date resolver (`within N days of` /
`N days after|before <anchor>`, computed in code with an auditable
derivation), but run 4's misses are model-side variance, not parse failures:
two obligations not extracted and one fabricated quote correctly rejected by
the verifier. Zero wrong dates stored in any run; quoteless rows 0 throughout.
Total event live spend: $2.2107 (see Scale proof below). The pipeline refuses
to guess dates — **that refusal is the design**, and the raw strings are preserved
in the ledger for review.

## 📈 Scale proof (Session 6)

The unchanged pipeline processed 500 real Federal Register documents live —
see [SCALE.md](SCALE.md) for the corpus manifest, per-tranche run table, and
the every-10th-document hand-check sample:

**500 public documents processed live for $2.1298 total ($0.0043 per
document); zero unverified rows; stored dates matched the Federal Register's
own structured date fields in 95.4% of documents that carry them.**

645 obligations stored (19.5% needs_review, all by-design refusals), 32
hallucinated quotes rejected by the verifier across 24 documents, 0 failures.
No recall is claimed for this corpus (no complete ground truth); the
5-document corpus above remains the recall proof.

## ⚙️ Configuration

| Variable | Default | Description |
|---|---|---|
| `DOCKET_MODE` | `fixture` | `fixture` or `live` |
| `MODEL_API_KEY` | — | Meta Model API key |
| `EMBER_MODEL` | `muse-ember-1.0` | Confirmed via `GET /v1/models`, Session 2 |
| `EMBER_BASE_URL` | `https://api.meta.ai/v1` | API base URL |
| `EMBER_PRICE_IN_PER_MTOK` | `0.18` | Input price per million tokens (USD) |
| `EMBER_PRICE_OUT_PER_MTOK` | `0.60` | Output price per million tokens (USD) |
| `BUDGET_HARD_STOP_USD` | `8.00` | Hard cap on live spend |

## 🗂️ Project layout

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
scale_fetch.py   — Federal Register manifest builder + corpus fetcher
scale_run.py     — resumable batch runner (tranches of 50, $4 run gate)
scale_score.py   — date-match scorer + every-10th hand-check sample
scale_manifest.json — reproducible 500-document corpus manifest
SCALE.md         — scale proof report (cost per doc, date-match rate)
main.py          — FastAPI app + API routes
static/          — single-page UI (cost meter + deadline ledger)
corpus/          — synthetic fixture documents + ground_truth.json
fixtures/        — recorded Ember responses (replayed in fixture mode)
tests/           — pytest suite (runs at $0)
trace.jsonl      — append-only API call log (gitignored at runtime)
SUBMISSION.md    — hackathon submission writeup draft
DEMO.md          — 3-minute demo video script + shot list
```
