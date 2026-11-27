"""
tests/test_ingest.py — Session 1 ingestion tests.

Verifies:
  - All five corpus documents ingest through the fixture pipeline without error.
  - Each document is stored in SQLite with the correct kind and non-empty raw_text.
  - raw_text for each corpus file contains a known distinguishing substring.
  - Obligations are created for every processed document.
  - Every stored obligation has a non-empty source_quote.
"""

import os
import sys
from pathlib import Path

import pytest

# Force fixture mode — no live API calls during tests.
os.environ.setdefault("DOCKET_MODE", "fixture")

sys.path.insert(0, str(Path(__file__).parent.parent))

from db import get_db, init_db
from ingest import ingest_document

CORPUS_DIR = Path(__file__).parent.parent / "corpus"


# ── corpus manifest ────────────────────────────────────────────────────────────
# (filename, kind, known_substring_in_raw_text)
CORPUS_FILES = [
    (
        "lease-excerpt.txt",
        "txt",
        "Greenfield Property Management LLC",
    ),
    (
        "utility-shutoff.txt",
        "txt",
        "Superior Energy Services",
    ),
    (
        "hearing-notice.txt",
        "txt",
        "Springfield Zoning Board of Appeals",
    ),
    (
        "insurance-renewal.txt",
        "txt",
        "Lakeview Mutual Insurance Company",
    ),
    (
        "benefits-letter.eml",
        "eml",
        "annual recertification",
    ),
]


# ── helpers ────────────────────────────────────────────────────────────────────

def _ingest_all(db_path: Path) -> list[int]:
    """Ingest every corpus file and return the list of doc_ids."""
    doc_ids = []
    for filename, _kind, _known in CORPUS_FILES:
        path = CORPUS_DIR / filename
        doc_id = ingest_document(path, db_path=db_path)
        doc_ids.append(doc_id)
    return doc_ids


# ── tests ──────────────────────────────────────────────────────────────────────

class TestCorpusIngestion:
    """Each corpus document must pass end-to-end through the fixture pipeline."""

    @pytest.mark.parametrize("filename,kind,known", CORPUS_FILES)
    def test_ingest_returns_positive_doc_id(self, tmp_db, filename, kind, known):
        path = CORPUS_DIR / filename
        doc_id = ingest_document(path, db_path=tmp_db)
        assert isinstance(doc_id, int)
        assert doc_id > 0, f"Expected a positive doc_id for {filename}, got {doc_id}"

    @pytest.mark.parametrize("filename,kind,known", CORPUS_FILES)
    def test_document_stored_in_db(self, tmp_db, filename, kind, known):
        """Document row must exist with the correct kind after ingestion."""
        path = CORPUS_DIR / filename
        doc_id = ingest_document(path, db_path=tmp_db)
        with get_db(tmp_db) as conn:
            row = conn.execute(
                "SELECT * FROM documents WHERE id = ?", (doc_id,)
            ).fetchone()
        assert row is not None, f"No document row found for {filename}"
        assert row["kind"] == kind, f"Expected kind={kind!r}, got {row['kind']!r}"
        assert row["filename"] == filename

    @pytest.mark.parametrize("filename,kind,known", CORPUS_FILES)
    def test_raw_text_non_empty(self, tmp_db, filename, kind, known):
        """raw_text column must be non-empty after ingestion."""
        path = CORPUS_DIR / filename
        doc_id = ingest_document(path, db_path=tmp_db)
        with get_db(tmp_db) as conn:
            row = conn.execute(
                "SELECT raw_text FROM documents WHERE id = ?", (doc_id,)
            ).fetchone()
        assert row["raw_text"], f"raw_text is empty for {filename}"

    @pytest.mark.parametrize("filename,kind,known", CORPUS_FILES)
    def test_raw_text_contains_known_string(self, tmp_db, filename, kind, known):
        """raw_text must contain the expected distinguishing substring."""
        path = CORPUS_DIR / filename
        doc_id = ingest_document(path, db_path=tmp_db)
        with get_db(tmp_db) as conn:
            row = conn.execute(
                "SELECT raw_text FROM documents WHERE id = ?", (doc_id,)
            ).fetchone()
        assert known in row["raw_text"], (
            f"Expected {known!r} in raw_text for {filename}"
        )

    @pytest.mark.parametrize("filename,kind,known", CORPUS_FILES)
    def test_document_status_processed(self, tmp_db, filename, kind, known):
        """status must be 'processed' after a successful fixture run."""
        path = CORPUS_DIR / filename
        doc_id = ingest_document(path, db_path=tmp_db)
        with get_db(tmp_db) as conn:
            row = conn.execute(
                "SELECT status FROM documents WHERE id = ?", (doc_id,)
            ).fetchone()
        assert row["status"] == "processed", (
            f"Expected status=processed for {filename}, got {row['status']!r}"
        )

    @pytest.mark.parametrize("filename,kind,known", CORPUS_FILES)
    def test_obligations_created(self, tmp_db, filename, kind, known):
        """Each corpus document must yield at least one obligation."""
        path = CORPUS_DIR / filename
        doc_id = ingest_document(path, db_path=tmp_db)
        with get_db(tmp_db) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM obligations WHERE document_id = ?", (doc_id,)
            ).fetchone()[0]
        assert count >= 1, (
            f"Expected ≥1 obligations for {filename}, got {count}"
        )

    @pytest.mark.parametrize("filename,kind,known", CORPUS_FILES)
    def test_all_obligations_have_source_quote(self, tmp_db, filename, kind, known):
        """Every obligation row must have a non-empty source_quote (no quote = no row)."""
        path = CORPUS_DIR / filename
        doc_id = ingest_document(path, db_path=tmp_db)
        with get_db(tmp_db) as conn:
            rows = conn.execute(
                "SELECT source_quote FROM obligations WHERE document_id = ?", (doc_id,)
            ).fetchall()
        for row in rows:
            assert row["source_quote"], (
                f"Found obligation with empty source_quote in {filename}"
            )


class TestFullCorpusRun:
    """Integration: ingest all five files in one pass, check aggregate counts."""

    def test_all_five_documents_ingested(self, tmp_db):
        doc_ids = _ingest_all(tmp_db)
        assert len(doc_ids) == 5
        with get_db(tmp_db) as conn:
            count = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        assert count == 5

    def test_total_obligations_non_zero(self, tmp_db):
        _ingest_all(tmp_db)
        with get_db(tmp_db) as conn:
            count = conn.execute("SELECT COUNT(*) FROM obligations").fetchone()[0]
        assert count >= 5, f"Expected ≥5 total obligations across corpus, got {count}"

    def test_fixture_api_calls_recorded(self, tmp_db):
        """Five fixture ingestions must each produce exactly one api_calls row."""
        _ingest_all(tmp_db)
        with get_db(tmp_db) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM api_calls WHERE mode = 'fixture'"
            ).fetchone()[0]
        assert count == 5

    def test_fixture_calls_have_zero_cost(self, tmp_db):
        """Fixture calls must never accumulate live spend."""
        _ingest_all(tmp_db)
        with get_db(tmp_db) as conn:
            live_cost = conn.execute(
                "SELECT COALESCE(SUM(cost_usd), 0.0) FROM api_calls WHERE mode = 'live'"
            ).fetchone()[0]
        assert float(live_cost) == 0.0
