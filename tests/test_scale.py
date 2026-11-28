"""
tests/test_scale.py — Session 6 scale-tooling unit tests (no network, $0).

Covers only pure helpers: manifest ordering, scorer matching, sample
selection, and runner accounting helpers. The batch runner itself is
exercised by `python scale_run.py --dry-run` (fixture mode, scratch DB).
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from scale_fetch import priority_order
from scale_score import doc_matches, sample_indices, structured_dates
from scale_run import run_spend, trace_live_spend


class TestPriorityOrder:
    def test_comments_first_then_newest(self):
        docs = [
            {"document_number": "2026-1", "publication_date": "2026-11-20",
             "comments_close_on": None, "effective_on": "2026-12-01"},
            {"document_number": "2026-3", "publication_date": "2026-11-27",
             "comments_close_on": "2027-01-15", "effective_on": None},
            {"document_number": "2026-2", "publication_date": "2026-11-25",
             "comments_close_on": "2027-01-10", "effective_on": None},
        ]
        assert [d["document_number"] for d in priority_order(docs)] == [
            "2026-3", "2026-2", "2026-1"]


class TestStructuredDates:
    def test_collects_both_fields(self):
        entry = {"comments_close_on": "2027-01-15",
                 "effective_on": "2026-12-01"}
        assert structured_dates(entry) == {"2027-01-15", "2026-12-01"}

    def test_skips_nulls(self):
        assert structured_dates(
            {"comments_close_on": None, "effective_on": None}) == set()


class TestDocMatches:
    def test_anyEquality_matches(self):
        assert doc_matches(["2027-01-15", None], {"2027-01-15"}) is True

    def test_no_overlap_misses(self):
        assert doc_matches(["2027-02-01"], {"2027-01-15"}) is False

    def test_empty_stored_misses(self):
        assert doc_matches([], {"2027-01-15"}) is False
        assert doc_matches([None], {"2027-01-15"}) is False


class TestSampleIndices:
    def test_every_tenth(self):
        assert sample_indices(500) == list(range(0, 500, 10))
        assert len(sample_indices(500)) == 50

    def test_short_list(self):
        assert sample_indices(5) == [0]


class TestAccounting:
    def test_trace_live_spend_sums_live_only(self, tmp_path):
        trace = tmp_path / "t.jsonl"
        trace.write_text(
            json.dumps({"mode": "live", "cost_usd": 0.01}) + "\n"
            + json.dumps({"mode": "fixture", "cost_usd": 0.0}) + "\n"
            + json.dumps({"mode": "live", "cost_usd": 0.02}) + "\n")
        assert trace_live_spend(trace) == 0.03

    def test_trace_live_spend_missing_file(self, tmp_path):
        assert trace_live_spend(tmp_path / "nope.jsonl") == 0.0

    def test_run_spend_missing_db(self, tmp_path):
        assert run_spend(tmp_path / "nope.db") == (0, 0, 0, 0.0)

    def test_run_spend_sums_live_rows(self, tmp_path):
        import sqlite3
        db = tmp_path / "s.db"
        conn = sqlite3.connect(str(db))
        conn.execute("CREATE TABLE api_calls (mode TEXT, input_tokens INT,"
                     " output_tokens INT, cost_usd REAL)")
        conn.execute("INSERT INTO api_calls VALUES ('live', 100, 50, 0.01)")
        conn.execute("INSERT INTO api_calls VALUES ('fixture', 10, 5, 0.0)")
        conn.execute("INSERT INTO api_calls VALUES ('live', 200, 50, 0.03)")
        conn.commit()
        conn.close()
        assert run_spend(db) == (300, 100, 2, 0.04)
