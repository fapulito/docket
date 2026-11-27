"""
tests/test_budget.py — BudgetGuard unit tests.

Verifies:
  - Guard allows calls when spend is below the cap
  - Guard raises BudgetExceededError when spend >= cap
  - Fixture calls (cost_usd=0.0) never count toward the budget
  - Guard still trips at the cap after multiple partial spends
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from budget import BudgetExceededError, BudgetGuard
from trace import record_api_call
from config import EMBER_MODEL


def _spend(db_path: Path, trace_path: Path, amount: float) -> None:
    """Record a live call that cost `amount` USD."""
    # Reverse-engineer token counts from amount using default pricing.
    record_api_call(
        mode="live",
        model=EMBER_MODEL,
        purpose="test",
        input_tokens=0,
        output_tokens=0,
        cost_usd=amount,
        prompt_summary="test spend",
        db_path=db_path,
        trace_path=trace_path,
    )


def _fixture_spend(db_path: Path, trace_path: Path) -> None:
    """Record a fixture call — should NEVER count toward budget."""
    record_api_call(
        mode="fixture",
        model=EMBER_MODEL,
        purpose="test",
        input_tokens=1000,
        output_tokens=500,
        cost_usd=0.0,
        prompt_summary="fixture spend",
        db_path=db_path,
        trace_path=trace_path,
    )


# ── tests ─────────────────────────────────────────────────────────────────────

def test_guard_allows_below_cap(tmp_db, tmp_trace):
    guard = BudgetGuard(cap_usd=8.00, db_path=tmp_db)
    _spend(tmp_db, tmp_trace, 2.00)
    # Should not raise
    guard.check(estimated_cost=0.50)


def test_guard_trips_at_cap(tmp_db, tmp_trace):
    guard = BudgetGuard(cap_usd=8.00, db_path=tmp_db)
    _spend(tmp_db, tmp_trace, 8.00)
    with pytest.raises(BudgetExceededError) as exc_info:
        guard.check()
    assert exc_info.value.spent >= 8.00
    assert exc_info.value.cap == 8.00


def test_guard_trips_when_estimate_would_exceed(tmp_db, tmp_trace):
    """Guard should refuse when already-spent + estimated > cap."""
    guard = BudgetGuard(cap_usd=8.00, db_path=tmp_db)
    _spend(tmp_db, tmp_trace, 7.90)
    with pytest.raises(BudgetExceededError):
        guard.check(estimated_cost=0.20)   # 7.90 + 0.20 = 8.10 > 8.00


def test_guard_allows_exactly_at_zero(tmp_db, tmp_trace):
    guard = BudgetGuard(cap_usd=8.00, db_path=tmp_db)
    # Fresh DB, no spend yet
    guard.check()   # must not raise


def test_fixture_calls_never_count(tmp_db, tmp_trace):
    """Fixture calls must not contribute to live spend."""
    guard = BudgetGuard(cap_usd=8.00, db_path=tmp_db)
    # Even massive fixture "spend" — zero cost_usd — doesn't trip the guard.
    for _ in range(100):
        _fixture_spend(tmp_db, tmp_trace)
    guard.check()   # must not raise


def test_callable_interface(tmp_db, tmp_trace):
    """BudgetGuard can be used as a callable (guard())."""
    guard = BudgetGuard(cap_usd=8.00, db_path=tmp_db)
    _spend(tmp_db, tmp_trace, 9.00)
    with pytest.raises(BudgetExceededError):
        guard()


def test_error_message_contains_amounts(tmp_db, tmp_trace):
    guard = BudgetGuard(cap_usd=8.00, db_path=tmp_db)
    _spend(tmp_db, tmp_trace, 8.01)
    with pytest.raises(BudgetExceededError) as exc_info:
        guard.check()
    msg = str(exc_info.value)
    assert "8.00" in msg


def test_multiple_partial_spends_accumulate(tmp_db, tmp_trace):
    guard = BudgetGuard(cap_usd=8.00, db_path=tmp_db)
    _spend(tmp_db, tmp_trace, 3.00)
    _spend(tmp_db, tmp_trace, 3.00)
    _spend(tmp_db, tmp_trace, 2.01)   # total = 8.01
    with pytest.raises(BudgetExceededError):
        guard.check()
