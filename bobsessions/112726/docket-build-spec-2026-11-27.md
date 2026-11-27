# Docket — build spec and session pack (written Fri 2026-11-27)

Muse Ember Micro-Hackathon. Submission due **Wed Dec 2, 2026, 9:00 PM ET / 6:00 PM PT** at cerebralvalley.ai/e/muse-ember-hackathon/hackathon/submit. Prize lane: **Scale the Real World**. Hard rule: total Meta Model API spend for the event (experimentation + testing + submitted build) **≤ $10, Ember only, through the Meta Model API**. Submission package: public GitHub repo + 3-minute demo video + prompt/token trace.

## 1. Product

Docket is a deadline clerk for people buried in paperwork. The user drops documents (PDF, .eml, .txt) into an inbox folder. Docket extracts the text, sends it to Muse Ember with tool definitions, and Ember calls tools to record (a) a document summary and (b) every obligation it finds — dates, deadlines, amounts, required actions — each obligation carrying the **verbatim source quote** it came from. Deterministic code validates and normalizes every date, stores everything in SQLite, and renders a deadline ledger sorted by due date with overdue highlighting. A cost meter in the header shows total tokens, total dollars, and per-document unit cost, live. The pitch the judges should take away: *a stack of paperwork became a verified deadline ledger for cents.*

Design principles:
- **The model proposes, code disposes.** Ember never does date arithmetic. It extracts candidate strings; code parses, validates, and rejects anything unparseable (rejected extractions are logged and shown — that honesty is part of the demo).
- **Every obligation is checkable.** Each ledger row links to its source quote in the document. No quote, no row.
- **Fixture-first.** All development and tests run against recorded Ember responses. Live calls happen only at named checkpoints (Section 5). This is what makes the $10 cap a non-issue.
- **The trace is a feature.** Every API call (fixture or live) appends to `trace.jsonl`. The trace powers the cost meter in-app and is exported verbatim as the submission's required prompt/token trace.

## 2. Stack

- Python 3.12, FastAPI + uvicorn, SQLite (stdlib `sqlite3`), one static HTML page (no build step, no framework).
- PDF text: `pypdf`. Email: stdlib `email`. Plain text/Markdown: direct read.
- Ember client: `httpx` against the Meta Model API (OpenAI-compatible chat completions shape, same base URL pattern as the CaliMojo wrapper: `https://api.meta.ai/v1`). API key from `MODEL_API_KEY` env. Model ID and per-token pricing are **config values** (`EMBER_MODEL`, `EMBER_PRICE_IN_PER_MTOK`, `EMBER_PRICE_OUT_PER_MTOK`) — confirm both from dev.meta.ai at the first live checkpoint before any bulk run; do not hardcode a guessed model string.
- Repo: new public repo `docket` under github.com/fapulito (create at Session 0). No CaliMojo code; patterns only.

## 3. Data model (SQLite)

- `documents(id, filename, kind, sender, doc_date, received_at, raw_text, summary, status)`
- `obligations(id, document_id, title, counterparty, due_date, due_date_raw, amount, action_required, source_quote, confidence, status)` — `status` in {ok, needs_review}; anything with an unparseable date lands as needs_review with the raw string preserved, never silently dropped.
- `api_calls(id, ts, mode, model, purpose, input_tokens, output_tokens, cost_usd, prompt_summary)` — mirrored to `trace.jsonl`.

## 4. Ember tool schemas

Two tools, defined once in `tools.py`:

1. `record_document_summary(summary, doc_type, sender, doc_date)` — one call per document.
2. `record_obligation(title, counterparty, due_date_text, amount, action_required, source_quote)` — called once per obligation found; `source_quote` must be a verbatim substring of the document text (code verifies the substring; a quote that does not match the source text is rejected and logged).

System prompt (short, fixed): instruct extraction only, no inference of dates not present, quote exactly, prefer missing an obligation over inventing one. Prompt text lives in `prompts.py` and is versioned in the repo — it is part of the submitted trace story.

## 5. Budget — the $10, enforced in code

- A `BudgetGuard` wraps every live call: it reads cumulative live spend from `api_calls` and **refuses a live call when cumulative spend ≥ $8.00** (hard stop below the $10 cap; fixture calls never count).
- Allocation: Session 2 smoke tests ≤ $0.25 · Session 4 full live corpus run ≤ $1.50 · demo-day rerun ≤ $0.50 · unallocated reserve ≈ $7.75. If the corpus run projects above its allocation, shrink the corpus, never raise the allocation.
- The $10 Ember claim was submitted Fri Nov 27 (~08:52 AM PT). Credits land in batches; **building does not wait for them** — Sessions 0–1 and all fixture work burn $0. First live checkpoint is Session 2's smoke test, and only after (a) the free-credits entry is visible in dev.meta.ai Billing and (b) no billing-restriction banner is showing (the claim form warns credits can appear while calls stay blocked; a ~$20 card hold is a hold, not a charge).

## 6. Fixture corpus (synthetic — no real paperwork, no PII, safe for a public repo and demo)

Five documents in `corpus/`, each with a `ground_truth.json` of expected obligations:

1. `lease-excerpt.txt` — rent due the 1st, late fee after the 5th, lease end date.
2. `utility-shutoff.txt` — shutoff date, amount due, payment deadline.
3. `hearing-notice.txt` — hearing date/time, response deadline 14 days prior (tests raw-string capture; the *code* computes nothing — the notice states both dates).
4. `insurance-renewal.pdf` — renewal date, premium amount, auto-renew opt-out deadline.
5. `benefits-letter.eml` — recertification deadline, documents required, appeal window.

Acceptance metric for Session 4: ≥ 90% of ground-truth obligations extracted with correct parsed dates, zero obligations without a matching source quote.

## 7. Builder sessions (Muse, in order; each ends with tests green + a commit)

- **Session 0 — Scaffold.** Repo, FastAPI skeleton, config, SQLite schema, `trace.jsonl` logger, BudgetGuard, fixture-mode plumbing (recorded responses replayed from `fixtures/`), cost-meter math. Tests: budget guard trips at the cap; trace rows written; cost math on known token counts.
- **Session 1 — Ingestion.** Inbox watcher/manual ingest endpoint; extractors for txt/pdf/eml; documents stored with raw text; ledger page renders documents + empty state. Tests: all five corpus files ingest; extraction text contains known strings.
- **Session 2 — Ember extraction loop.** Tool schemas, system prompt, extraction pipeline in fixture mode end-to-end; **live checkpoint A**: one document, live, after the credits/restriction check; compare live vs fixture output shape. Tests: quote-substring verification rejects a fabricated quote; unparseable date routes to needs_review.
- **Session 3 — Ledger UI + cost meter.** Sorted ledger, overdue highlighting, click a row → source quote in context, header cost meter (total spend, per-doc unit cost, call count), trace export button (downloads `trace.jsonl`). Tests: ordering, overdue flag on a past-due fixture.
- **Session 4 — Proof run + packaging.** Ground-truth scoring against the corpus; **live checkpoint B**: full corpus live run inside its allocation; README (what it is, the cap, how the trace proves spend); submission writeup draft; demo recording (Section 8).

## 8. Demo (3 minutes, narrated — record by Mon Nov 30)

1. (0:00) The problem in one line; show the inbox folder with five ugly documents.
2. (0:30) Ingest; ledger fills. Click two rows; source quotes highlight — "no quote, no row."
3. (1:30) The needs_review row: Docket shows what it could not parse instead of guessing.
4. (2:00) Cost meter close-up: total spend for the whole stack, per-document unit cost. "This is the entire point of Ember."
5. (2:30) Show `trace.jsonl` — the same file submitted as proof. Close on the Dec 2 deadline Docket extracted from a document about deadlines.

## 9. Schedule against David's actual week

- **Fri Nov 27 (today, between AWS migration work):** Session 0, Session 1. ($0 live spend.)
- **Sat Nov 28 (daytime only — CompTIA Core 1, 9:15 PM PT):** Session 2 incl. live checkpoint A if credits are visible.
- **Sun Nov 29:** Session 3. Functionally complete by end of day — this is the plan's hard line.
- **Mon Nov 30:** Session 4, record the demo.
- **Tue Dec 1 (HGV starts) – Wed Dec 2:** packaging and submission only. Submit by Wed Dec 2, 6:00 PM PT — target Tue evening if the package is ready.

## 10. Open items / risks

- Ember model ID + pricing unconfirmed until dev.meta.ai is checked at live checkpoint A. If Ember pricing is higher than expected, the corpus shrinks; the cap math is in code, not in hope.
- $10 credit landing time unknown (batched). Fixture-first means this only gates checkpoints A and B.
- The pending $150 credit (separate case) does not relax this budget: the event cap is $10 of tracked spend regardless of account balance, and the trace is the proof.
- Optional garnish (Pi + e-ink deadline display) only if Session 3 lands early on Nov 29. Software first; the display is a front-end, all AI stays on Ember via the API per the Terms.
