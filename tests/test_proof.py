"""
tests/test_proof.py — Session 4 ground-truth proof tests (fixture mode, $0).

Verifies the Session 4 acceptance metric against the recorded fixtures:
  - recall ≥ 90% of ground-truth obligations extracted
  - parsed-date accuracy ≥ 90% on dated obligations
  - zero obligations without a matching source quote
"""

import os
import sys
from pathlib import Path

# Force fixture mode — no live API calls during tests.
os.environ.setdefault("DOCKET_MODE", "fixture")

sys.path.insert(0, str(Path(__file__).parent.parent))

from ingest import ingest_document
from score import format_report, match_expected, quote_valid, score_corpus
from config import CORPUS_DIR

CORPUS_FILES = [
    "lease-excerpt.txt",
    "utility-shutoff.txt",
    "hearing-notice.txt",
    "insurance-renewal.txt",
    "benefits-letter.eml",
]


def _ingest_all(db_path: Path) -> None:
    for filename in CORPUS_FILES:
        ingest_document(CORPUS_DIR / filename, db_path=db_path)


# ── corpus proof (fixture mode) ───────────────────────────────────────────────

class TestFixtureProof:
    def test_meets_acceptance_metric(self, tmp_db):
        _ingest_all(tmp_db)
        report = score_corpus(tmp_db)
        assert report["recall"] >= 0.90, format_report(report)
        assert report["parsed_accuracy"] >= 0.90, format_report(report)
        assert report["quoteless"] == 0, format_report(report)
        assert report["passes"] is True

    def test_every_document_scores(self, tmp_db):
        _ingest_all(tmp_db)
        report = score_corpus(tmp_db)
        assert len(report["per_doc"]) == 5
        for filename, doc in report["per_doc"].items():
            assert doc["hits"] == doc["expected"], (
                f"{filename}: {doc['hits']}/{doc['expected']} hits\n"
                + format_report(report)
            )


# ── matcher units ─────────────────────────────────────────────────────────────

class TestMatcher:
    def test_raw_substring_matches(self):
        row = {"due_date_raw": "due on the 1st of each month."}
        assert match_expected({"due_date_raw_contains": "1st of each month"}, [row]) == row

    def test_raw_mismatch_returns_none(self):
        row = {"due_date_raw": "January 1, 2027"}
        assert match_expected({"due_date_raw_contains": "March 3, 2027"}, [row]) is None

    def test_quote_must_be_substring(self):
        assert quote_valid("Pay up.", "Pay up. Or else.") is True
        assert quote_valid("", "Pay up. Or else.") is False
        assert quote_valid("invented", "Pay up. Or else.") is False
