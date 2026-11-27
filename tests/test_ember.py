"""
tests/test_ember.py — Session 2 Ember extraction loop tests (fixture mode, $0).

Verifies:
  - A fabricated (non-substring) source_quote is rejected: no row, logged.
  - A verbatim source_quote is accepted (control case).
  - An unparseable due_date_text routes to needs_review with raw preserved.
  - A parseable due_date_text routes to ok with the parsed ISO date (control).
  - The real lease fixture yields needs_review rows end-to-end (no monkeypatch).
  - Every recorded fixture has the Ember response shape live calls must match.
"""

import json
import os
import sys
from pathlib import Path

import pytest

# Force fixture mode — no live API calls during tests.
os.environ.setdefault("DOCKET_MODE", "fixture")

sys.path.insert(0, str(Path(__file__).parent.parent))

import ingest
from db import get_db
from ingest import ingest_document

CORPUS_DIR = Path(__file__).parent.parent / "corpus"
FIXTURES_DIR = Path(__file__).parent.parent / "fixtures"

DOC_TEXT = "Hello world. Pay the bill of $10.00 by January 1, 2027."


def _ember_response(*, quote: str, due_text: str) -> dict:
    """Build a minimal Ember-style response with one summary + one obligation."""
    return {
        "model": "test",
        "choices": [
            {
                "message": {
                    "tool_calls": [
                        {
                            "function": {
                                "name": "record_document_summary",
                                "arguments": json.dumps(
                                    {"summary": "s", "doc_type": "other"}
                                ),
                            }
                        },
                        {
                            "function": {
                                "name": "record_obligation",
                                "arguments": json.dumps(
                                    {
                                        "title": "Test obligation",
                                        "due_date_text": due_text,
                                        "action_required": "do the thing",
                                        "source_quote": quote,
                                    }
                                ),
                            }
                        },
                    ]
                }
            }
        ],
    }


def _write_doc(tmp_path: Path) -> Path:
    doc = tmp_path / "hello.txt"
    doc.write_text(DOC_TEXT, encoding="utf-8")
    return doc


def _obligations(db_path: Path) -> list:
    with get_db(db_path) as conn:
        return conn.execute("SELECT * FROM obligations").fetchall()


# ── quote-substring verification ──────────────────────────────────────────────

class TestQuoteVerification:
    def test_fabricated_quote_rejected_no_row(self, tmp_db, tmp_path, monkeypatch):
        """A quote that is not a substring of the source text writes no row."""
        monkeypatch.setattr(
            ingest, "call_ember",
            lambda **kw: _ember_response(
                quote="this sentence was never in the document",
                due_text="January 1, 2027",
            ),
        )
        ingest_document(_write_doc(tmp_path), db_path=tmp_db)
        assert _obligations(tmp_db) == []

    def test_fabricated_quote_logged(self, tmp_db, tmp_path, monkeypatch, capsys):
        """Rejections are logged (visible, never silent)."""
        monkeypatch.setattr(
            ingest, "call_ember",
            lambda **kw: _ember_response(
                quote="this sentence was never in the document",
                due_text="January 1, 2027",
            ),
        )
        ingest_document(_write_doc(tmp_path), db_path=tmp_db)
        assert "[REJECTED]" in capsys.readouterr().out

    def test_verbatim_quote_accepted(self, tmp_db, tmp_path, monkeypatch):
        """Control: a genuine substring quote produces exactly one row."""
        monkeypatch.setattr(
            ingest, "call_ember",
            lambda **kw: _ember_response(
                quote="Pay the bill of $10.00 by January 1, 2027",
                due_text="January 1, 2027",
            ),
        )
        ingest_document(_write_doc(tmp_path), db_path=tmp_db)
        rows = _obligations(tmp_db)
        assert len(rows) == 1
        assert rows[0]["source_quote"] == "Pay the bill of $10.00 by January 1, 2027"


# ── needs_review routing ──────────────────────────────────────────────────────

class TestNeedsReview:
    def test_unparseable_date_routes_to_needs_review(self, tmp_db, tmp_path, monkeypatch):
        """Unparseable due_date_text → status needs_review, NULL date, raw kept."""
        monkeypatch.setattr(
            ingest, "call_ember",
            lambda **kw: _ember_response(
                quote="Pay the bill of $10.00 by January 1, 2027",
                due_text="whenever you feel like it",
            ),
        )
        ingest_document(_write_doc(tmp_path), db_path=tmp_db)
        rows = _obligations(tmp_db)
        assert len(rows) == 1
        assert rows[0]["status"] == "needs_review"
        assert rows[0]["due_date"] is None
        assert rows[0]["due_date_raw"] == "whenever you feel like it"

    def test_parseable_date_routes_to_ok(self, tmp_db, tmp_path, monkeypatch):
        """Control: a parseable due_date_text → status ok with ISO date."""
        monkeypatch.setattr(
            ingest, "call_ember",
            lambda **kw: _ember_response(
                quote="Pay the bill of $10.00 by January 1, 2027",
                due_text="January 1, 2027",
            ),
        )
        ingest_document(_write_doc(tmp_path), db_path=tmp_db)
        rows = _obligations(tmp_db)
        assert len(rows) == 1
        assert rows[0]["status"] == "ok"
        assert rows[0]["due_date"] == "2027-01-01"
        assert rows[0]["due_date_raw"] == "January 1, 2027"

    def test_lease_fixture_yields_needs_review_end_to_end(self, tmp_db):
        """Real recorded fixture (no monkeypatch): recurring dates need review."""
        ingest_document(CORPUS_DIR / "lease-excerpt.txt", db_path=tmp_db)
        rows = _obligations(tmp_db)
        raws = {r["due_date_raw"] for r in rows if r["status"] == "needs_review"}
        assert "1st of each month" in raws
        assert "5th of the month" in raws


# ── computed dates (Session 5: resolver output stored ok + logged) ───────────────

class TestComputedDates:
    def test_arithmetic_raw_stored_ok_with_derivation_logged(
        self, tmp_db, tmp_path, monkeypatch, capsys
    ):
        """'within 21 days of …, January 31, 2028' → 2028-02-21, status ok."""
        doc = tmp_path / "arith.txt"
        doc.write_text(
            "Deposit back within 21 days of the lease end date, January 31, 2028.",
            encoding="utf-8",
        )
        monkeypatch.setattr(
            ingest, "call_ember",
            lambda **kw: {
                "model": "test",
                "choices": [{
                    "message": {"tool_calls": [
                        {"function": {"name": "record_document_summary",
                                      "arguments": json.dumps(
                                          {"summary": "s", "doc_type": "other"})}},
                        {"function": {"name": "record_obligation",
                                      "arguments": json.dumps({
                                          "title": "Deposit return",
                                          "due_date_text": "within 21 days of the "
                                                           "lease end date, "
                                                           "January 31, 2028",
                                          "action_required": "wait",
                                          "source_quote": "within 21 days of the lease "
                                                          "end date, January 31, 2028"})}},
                    ]}}],
            },
        )
        ingest_document(doc, db_path=tmp_db)
        with get_db(tmp_db) as conn:
            row = conn.execute("SELECT due_date, due_date_raw, status "
                               "FROM obligations").fetchone()
        assert row["due_date"] == "2028-02-21"
        assert row["status"] == "ok"
        assert row["due_date_raw"] == ("within 21 days of the lease end date, "
                                       "January 31, 2028")
        out = capsys.readouterr().out
        assert "[COMPUTED]" in out
        assert "computed: 2028-01-31 + 21 days" in out


# ── multi-turn tool loop (live path, httpx mocked — $0) ──────────────────────────

def _turn(*, tool_calls, finish_reason, in_tok=10, out_tok=20):
    """Build one canned chat-completion turn."""
    return {
        "model": "test",
        "choices": [
            {
                "message": {"role": "assistant", "content": None, "tool_calls": tool_calls},
                "finish_reason": finish_reason,
            }
        ],
        "usage": {"prompt_tokens": in_tok, "completion_tokens": out_tok},
    }


def _tc(*, call_id, name, args):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(args)},
    }


class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class _FakeClient:
    """Drop-in for httpx.Client serving canned turns and recording posts."""

    def __init__(self, turns):
        self._turns = list(turns)
        self.posts = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def post(self, url, headers=None, json=None):
        self.posts.append({"url": url, "headers": headers, "json": json})
        return _FakeResp(self._turns.pop(0))


def _loop_monkeypatch(monkeypatch, tmp_path, turns, records):
    import ember as ember_mod

    client = _FakeClient(turns)
    monkeypatch.setattr(ember_mod, "USE_FIXTURES", False)
    monkeypatch.setattr(ember_mod.httpx, "Client", lambda **kw: client)
    monkeypatch.setattr(ember_mod, "FIXTURES_DIR", tmp_path)
    monkeypatch.setattr(
        ember_mod, "record_api_call", lambda **kw: records.append(kw) or len(records)
    )
    return client


class TestToolLoop:
    def test_two_turns_merged(self, tmp_path, monkeypatch):
        """Summary on turn 1 + obligation on turn 2 → one merged response."""
        import ember as ember_mod

        turn1 = _turn(
            tool_calls=[
                _tc(call_id="call_1", name="record_document_summary",
                    args={"summary": "s", "doc_type": "other"})
            ],
            finish_reason="tool_calls",
        )
        turn2 = _turn(
            tool_calls=[
                _tc(call_id="call_2", name="record_obligation",
                    args={"title": "T", "due_date_text": "January 1, 2027",
                          "action_required": "a", "source_quote": "q"})
            ],
            finish_reason="stop",
        )
        records = []
        client = _loop_monkeypatch(monkeypatch, tmp_path, [turn1, turn2], records)

        merged = ember_mod.call_ember(document_text="doc", filename="loop.txt",
                                      db_path=tmp_path / "loop.db")

        assert len(client.posts) == 2, "expected a follow-up POST for turn 2"
        names = [tc["function"]["name"]
                 for tc in merged["choices"][0]["message"]["tool_calls"]]
        assert names == ["record_document_summary", "record_obligation"]
        # Turn 2 request echoes the assistant message + tool result.
        turn2_roles = [m.get("role") for m in client.posts[1]["json"]["messages"]]
        assert turn2_roles[-2:] == ["assistant", "tool"]
        assert client.posts[1]["json"]["messages"][-1]["tool_call_id"] == "call_1"
        # Both turns traced, usage summed.
        assert len(records) == 2
        assert all(r["mode"] == "live" for r in records)
        assert merged["usage"]["prompt_tokens"] == 20
        assert merged["usage"]["completion_tokens"] == 40

    def test_single_turn_no_followup(self, tmp_path, monkeypatch):
        """finish_reason stop → exactly one POST (no wasted call)."""
        import ember as ember_mod

        one = _turn(tool_calls=[], finish_reason="stop")
        records = []
        client = _loop_monkeypatch(monkeypatch, tmp_path, [one], records)
        ember_mod.call_ember(document_text="doc", filename="once.txt",
                             db_path=tmp_path / "once.db")
        assert len(client.posts) == 1
        assert len(records) == 1

    def test_loop_capped(self, tmp_path, monkeypatch):
        """A model that never stops still terminates (spend guard)."""
        import ember as ember_mod

        endless = _turn(
            tool_calls=[_tc(call_id="c", name="record_obligation",
                            args={"title": "T", "due_date_text": "d",
                                  "action_required": "a", "source_quote": "q"})],
            finish_reason="tool_calls",
        )
        records = []
        client = _loop_monkeypatch(
            monkeypatch, tmp_path, [dict(endless) for _ in range(10)], records)
        ember_mod.call_ember(document_text="doc", filename="cap.txt",
                             db_path=tmp_path / "cap.db")
        assert len(client.posts) == ember_mod.MAX_TOOL_TURNS


# ── recorded-fixture shape (baseline for live-vs-fixture comparison) ──────────

class TestFixtureShape:
    @pytest.mark.parametrize(
        "name", sorted(p.name for p in FIXTURES_DIR.glob("*.json"))
    )
    def test_fixture_has_ember_response_shape(self, name):
        """Each fixture must look like a real tool-calling chat completion."""
        response = json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))
        choices = response["choices"]
        assert len(choices) >= 1
        tool_calls = choices[0]["message"]["tool_calls"]
        names = [
            tc["function"]["name"]
            for tc in tool_calls
            if "function" in tc and "name" in tc["function"]
        ]
        assert "record_document_summary" in names, f"{name}: missing summary call"
        assert "record_obligation" in names, f"{name}: missing obligation call"
        # Every obligation call carries the required fields as valid JSON.
        for tc in tool_calls:
            if tc["function"]["name"] != "record_obligation":
                continue
            args = json.loads(tc["function"]["arguments"])
            for field in ("title", "due_date_text", "source_quote", "action_required"):
                assert field in args, f"{name}: obligation missing {field!r}"
        usage = response["usage"]
        assert usage["prompt_tokens"] > 0
        assert usage["completion_tokens"] > 0
