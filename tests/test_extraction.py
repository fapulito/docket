"""
tests/test_extraction.py — Session 1 extractor unit tests.

Verifies:
  - extract_text() returns correct (text, kind, sender) for txt, eml, and pdf.
  - parse_date() correctly parses all supported formats.
  - parse_date() returns None for unparseable strings (routes to needs_review).
  - Ordinal suffixes (1st, 2nd, 3rd, 4th) are stripped before parsing.
"""

import os
import sys
import textwrap
from pathlib import Path

import pytest

os.environ.setdefault("DOCKET_MODE", "fixture")

sys.path.insert(0, str(Path(__file__).parent.parent))

from ingest import extract_text, parse_date

CORPUS_DIR = Path(__file__).parent.parent / "corpus"


# ── extract_text — txt ─────────────────────────────────────────────────────────

class TestExtractTxt:
    def test_lease_kind_is_txt(self):
        _, kind, _ = extract_text(CORPUS_DIR / "lease-excerpt.txt")
        assert kind == "txt"

    def test_lease_sender_is_none(self):
        _, _, sender = extract_text(CORPUS_DIR / "lease-excerpt.txt")
        assert sender is None

    def test_lease_text_contains_landlord(self):
        text, _, _ = extract_text(CORPUS_DIR / "lease-excerpt.txt")
        assert "Greenfield Property Management LLC" in text

    def test_lease_text_contains_rent_amount(self):
        text, _, _ = extract_text(CORPUS_DIR / "lease-excerpt.txt")
        assert "$1,350.00" in text

    def test_hearing_text_contains_case_number(self):
        text, kind, _ = extract_text(CORPUS_DIR / "hearing-notice.txt")
        assert kind == "txt"
        assert "ADM-2027-0441" in text

    def test_utility_text_contains_amount(self):
        text, _, _ = extract_text(CORPUS_DIR / "utility-shutoff.txt")
        assert "$218.47" in text

    def test_insurance_text_contains_policy_number(self):
        text, _, _ = extract_text(CORPUS_DIR / "insurance-renewal.txt")
        assert "HO-7712-884-2027" in text


# ── extract_text — eml ────────────────────────────────────────────────────────

class TestExtractEml:
    def test_benefits_kind_is_eml(self):
        _, kind, _ = extract_text(CORPUS_DIR / "benefits-letter.eml")
        assert kind == "eml"

    def test_benefits_sender_captured(self):
        _, _, sender = extract_text(CORPUS_DIR / "benefits-letter.eml")
        assert sender is not None
        assert "springfield-hr.gov" in sender

    def test_benefits_text_contains_deadline(self):
        text, _, _ = extract_text(CORPUS_DIR / "benefits-letter.eml")
        assert "March 31, 2027" in text

    def test_benefits_text_contains_appeal_window(self):
        text, _, _ = extract_text(CORPUS_DIR / "benefits-letter.eml")
        assert "February 28, 2027" in text

    def test_eml_text_non_empty(self):
        text, _, _ = extract_text(CORPUS_DIR / "benefits-letter.eml")
        assert len(text.strip()) > 0


# ── extract_text — pdf (skip if pypdf not available) ──────────────────────────

class TestExtractPdf:
    def test_pdf_import_graceful(self, tmp_path):
        """extract_text raises RuntimeError (not ImportError) for PDF when pypdf absent."""
        # This test only runs to validate the guard path; we don't need a real PDF.
        import ingest as _ingest_mod
        if not _ingest_mod._PYPDF_AVAILABLE:
            fake_pdf = tmp_path / "fake.pdf"
            fake_pdf.write_bytes(b"%PDF-1.4 fake")
            with pytest.raises(RuntimeError, match="pypdf"):
                extract_text(fake_pdf)
        else:
            pytest.skip("pypdf is installed; RuntimeError path not reachable")


# ── parse_date ─────────────────────────────────────────────────────────────────

class TestParseDate:
    # ── parseable formats ──────────────────────────────────────────────────────

    def test_full_month_name(self):
        d = parse_date("January 15, 2027")
        assert d is not None
        assert d.isoformat() == "2027-01-15"

    def test_abbreviated_month(self):
        d = parse_date("Jan 15, 2027")
        assert d is not None
        assert d.isoformat() == "2027-01-15"

    def test_iso_format(self):
        d = parse_date("2027-01-15")
        assert d is not None
        assert d.isoformat() == "2027-01-15"

    def test_slash_format(self):
        d = parse_date("01/15/2027")
        assert d is not None
        assert d.isoformat() == "2027-01-15"

    def test_dash_format(self):
        d = parse_date("01-15-2027")
        assert d is not None
        assert d.isoformat() == "2027-01-15"

    def test_day_first_format(self):
        d = parse_date("15 January 2027")
        assert d is not None
        assert d.isoformat() == "2027-01-15"

    def test_day_first_abbreviated(self):
        d = parse_date("15 Jan 2027")
        assert d is not None
        assert d.isoformat() == "2027-01-15"

    # ── ordinal stripping ──────────────────────────────────────────────────────

    def test_ordinal_1st(self):
        # "March 1st, 2027" → March 1, 2027
        d = parse_date("March 1st, 2027")
        assert d is not None
        assert d.isoformat() == "2027-03-01"

    def test_ordinal_2nd(self):
        d = parse_date("March 2nd, 2027")
        assert d is not None
        assert d.isoformat() == "2027-03-02"

    def test_ordinal_3rd(self):
        d = parse_date("March 3rd, 2027")
        assert d is not None
        assert d.isoformat() == "2027-03-03"

    def test_ordinal_4th(self):
        d = parse_date("March 4th, 2027")
        assert d is not None
        assert d.isoformat() == "2027-03-04"

    # ── corpus dates ──────────────────────────────────────────────────────────

    def test_corpus_lease_end(self):
        assert parse_date("January 31, 2028").isoformat() == "2028-01-31"

    def test_corpus_vacate_notice(self):
        assert parse_date("December 1, 2027").isoformat() == "2027-12-01"

    def test_corpus_utility_payment(self):
        assert parse_date("February 12, 2027").isoformat() == "2027-02-12"

    def test_corpus_hearing_date(self):
        assert parse_date("March 15, 2027").isoformat() == "2027-03-15"

    def test_corpus_insurance_opt_out(self):
        assert parse_date("April 15, 2027").isoformat() == "2027-04-15"

    def test_corpus_benefits_recert(self):
        assert parse_date("March 31, 2027").isoformat() == "2027-03-31"

    # ── leading qualifiers (Session 4: live model writes "by March 31, 2027") ──

    def test_leading_by(self):
        assert parse_date("by March 31, 2027").isoformat() == "2027-03-31"

    def test_leading_no_later_than(self):
        assert parse_date("no later than February 28, 2027").isoformat() == "2027-02-28"

    def test_leading_on(self):
        assert parse_date("on January 15, 2027").isoformat() == "2027-01-15"

    def test_leading_due_on(self):
        assert parse_date("due on April 30, 2027").isoformat() == "2027-04-30"

    def test_qualifier_case_insensitive(self):
        assert parse_date("By March 31, 2027").isoformat() == "2027-03-31"

    def test_newline_between_qualifier_and_date(self):
        """Live model copies source line-breaks: 'on or before\\nFebruary 12, 2027'."""
        assert parse_date("on or before\nFebruary 12, 2027").isoformat() == "2027-02-12"

    def test_collapses_internal_whitespace(self):
        assert parse_date("  March  15,   2027  ").isoformat() == "2027-03-15"

    def test_within_days_still_unparseable(self):
        """'within 21 days of X' needs arithmetic — must stay None, not X."""
        assert parse_date("within 21 days of the lease end date, January 31, 2028") is None

    def test_business_days_window_still_unparseable(self):
        assert parse_date("within 5 business days of this notice, dated January 28, 2027") is None

    # ── unparseable → None (routes to needs_review) ───────────────────────────

    def test_empty_string_returns_none(self):
        assert parse_date("") is None

    def test_none_equivalent_returns_none(self):
        assert parse_date(None) is None  # type: ignore[arg-type]

    def test_vague_phrase_returns_none(self):
        """'1st of each month' has no year — must return None, not raise."""
        assert parse_date("1st of each month") is None

    def test_relative_phrase_returns_none(self):
        assert parse_date("14 days before the hearing date of March 15, 2027") is None

    def test_garbage_returns_none(self):
        assert parse_date("not a date at all") is None

    def test_partial_date_returns_none(self):
        assert parse_date("March 2027") is None

    def test_whitespace_only_returns_none(self):
        assert parse_date("   ") is None
