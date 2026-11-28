# Docket — submission writeup (draft)

**Muse Ember Micro-Hackathon · Prize lane: Scale the Real World**

## The pitch

A stack of paperwork became a verified deadline ledger for cents. Docket is a
deadline clerk for people buried in paperwork: drop in documents, get back a
sorted ledger where every row links to the exact sentence it came from — with a
live cost meter proving the whole run cost less than a postage stamp.

## What it does

1. **Ingest** — PDF, `.eml`, `.txt`/`.md` dropped into the app; text extracted
   (`pypdf`, stdlib `email`, direct read).
2. **Extract** — Muse Ember (`muse-ember-1.0`) receives the text with two tool
   schemas: `record_document_summary` (once per doc) and `record_obligation`
   (once per deadline found). Multi-turn tool loop follows up until the model
   stops calling tools.
3. **Verify (code, not vibes)** — deterministic Python validates everything:
   - `source_quote` must be a verbatim substring of the source, or the row is
     rejected and logged. No quote, no row.
   - Dates are strictly parsed; relative phrases (`within N days of` /
     `N days after|before` a stated anchor date) are computed deterministically
     in code with an auditable derivation. Anything else unparseable —
     recurring phrases, anchorless windows — lands as `needs_review` with the
     raw string preserved. The pipeline never guesses a date.
4. **Render** — deadline ledger sorted by due date with overdue highlighting;
   click any row to see its quote in document context; header cost meter shows
   tokens, spend, per-doc unit cost, and call count; one-click `trace.jsonl`
   export.

## Why it fits Scale the Real World

The bottleneck on real-world AI products isn't model quality — it's trust and
unit economics. Docket answers both structurally: every output is checkable
against its source sentence, and every cent is accounted for in an append-only
trace that doubles as the audit trail. The full 5-document corpus processes for
~$0.02 per run (100% fixture recall; live recall varies with model
extraction — every miss logged, zero wrong dates stored).

## The $10 story

Total event budget: ≤ $10 of Ember through the Meta Model API. Enforcement is
in code, not discipline: `BudgetGuard` refuses live calls once cumulative live
spend reaches $8.00, and fixture mode (recorded responses, $0) covers all
development and all 166 tests. Spend to date: $2.2107 across all live
checkpoints (see `trace.jsonl`, exported verbatim with this submission).

## Proof

`score.py` vs `corpus/*.ground_truth.json`: fixture run 12/12 recall, 10/11
parsed dates, 0 quoteless rows; final pre-committed live run 9/12 recall, 8/9
parsed, 0 quoteless — misses from model-side variance (two obligations not
extracted, one fabricated quote correctly rejected), with zero wrong dates
stored in any run.

At scale (Session 6, unchanged pipeline): 500 public documents processed live
for $2.1298 total ($0.0043 per document); zero unverified rows; stored dates
matched the Federal Register's own structured date fields in 95.4% of
documents that carry them (see `SCALE.md`).

## Links

- Repo: `github.com/fapulito/docket` (public)
- Demo video: (3-minute recording — link TBD)
- Trace: `trace.jsonl` export attached
