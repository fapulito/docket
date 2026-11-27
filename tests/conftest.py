# tests/conftest.py — shared fixtures for pytest
import os
import tempfile
from pathlib import Path

import pytest

# Force fixture mode for all tests — never make live API calls.
os.environ.setdefault("DOCKET_MODE", "fixture")


@pytest.fixture()
def tmp_db(tmp_path):
    """Return a fresh temporary SQLite DB path and initialise its schema."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from db import init_db
    db_path = tmp_path / "test_docket.db"
    init_db(db_path)
    return db_path


@pytest.fixture()
def tmp_trace(tmp_path):
    """Return a temporary trace.jsonl path."""
    return tmp_path / "test_trace.jsonl"
