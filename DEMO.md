# Docket — 3-minute demo script + shot list

Target: 3:00 max. Record at 1080p, app at ~1280×800. Narrate while doing.
Prep: fresh DB (`rm docket.db`), server running (`uvicorn main:app --reload`),
corpus files handy. Fixture mode is fine for the demo (say so on camera).

## 0:00–0:25 — The problem (face or paperwork B-roll)

> "Everyone has a pile like this — a lease, a shutoff notice, a court date, a
> renewal, a benefits letter. The deadlines that matter are buried inside.
> Miss one and it costs real money. Docket turns the pile into a verified
> deadline ledger — for cents."

## 0:25–1:10 — Drop documents, watch the ledger (screen: app)

- Show empty ledger + cost meter at $0.
- Drag in all five `corpus/` files one by one (or via the file picker).
- Narrate: "Each document goes to Muse Ember, which extracts deadlines as
  tool calls — then deterministic code checks every quote and every date."
- Land on the full sorted ledger, ~12+ rows. Point at the meter: tokens,
  $0.00 live in fixture mode.

## 1:10–1:50 — Trust: quotes + needs_review (screen: app)

- Click a row → quote highlighted in document context. "Every row links to
  the exact sentence it came from. No quote, no row — the code rejects
  anything it can't verify."
- Scroll to the amber `review` rows ("1st of each month"). "When a date
  can't be parsed without guessing, Docket says so instead of inventing one.
  The raw words are preserved for review. That honesty is the feature."

## 1:50–2:25 — Money: the trace (screen: app + terminal)

- Click **Export trace**. Open `trace.jsonl`: "Every call, fixture or live,
  lands here with tokens and cost. This file IS the budget audit."
- Terminal one-liner: live spend total. "Full live corpus run: under two
  cents. BudgetGuard hard-stops at $8 of a $10 event cap — in code."

## 2:25–3:00 — Close (face)

> "Paperwork in, verified deadlines out, every cent accounted for. Docket —
> scale the real world, one deadline at a time."
- End card: repo URL + lane name.

## Shot checklist

- [ ] Empty ledger + $0 meter
- [ ] File ingest (≥1 visible)
- [ ] Full sorted ledger
- [ ] Quote-in-context modal
- [ ] `needs_review` rows
- [ ] Trace export + `trace.jsonl` contents
- [ ] Spend one-liner in terminal
- [ ] Repo URL end card
