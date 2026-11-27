"""
budget.py — BudgetGuard enforces the hard spend cap on live Ember calls.
Fixture calls never count toward the budget.
"""

from pathlib import Path

from config import BUDGET_HARD_STOP_USD, DB_PATH
from trace import cumulative_live_cost


class BudgetExceededError(Exception):
    """Raised by BudgetGuard when the live spend cap has been reached."""

    def __init__(self, spent: float, cap: float):
        self.spent = spent
        self.cap   = cap
        super().__init__(
            f"Budget cap reached: ${spent:.4f} spent ≥ ${cap:.2f} limit. "
            "Switch to fixture mode or add credits."
        )


class BudgetGuard:
    """
    Call guard(estimated_cost) before every live Ember request.
    Raises BudgetExceededError if cumulative live spend would exceed the cap.

    Parameters
    ----------
    cap_usd : float
        Hard stop threshold in USD.  Defaults to BUDGET_HARD_STOP_USD from config.
    db_path : Path
        SQLite database path.  Defaults to the production DB.
    """

    def __init__(
        self,
        cap_usd: float = BUDGET_HARD_STOP_USD,
        db_path: Path = DB_PATH,
    ):
        self.cap_usd = cap_usd
        self.db_path = db_path

    def check(self, estimated_cost: float = 0.0) -> None:
        """
        Check whether the next call is permissible.

        Parameters
        ----------
        estimated_cost : float
            Upper-bound estimate for the upcoming call (USD).
            The guard refuses if already-spent + estimated_cost > cap.
        """
        spent = cumulative_live_cost(self.db_path)
        if spent + estimated_cost >= self.cap_usd:
            raise BudgetExceededError(spent=spent, cap=self.cap_usd)

    # Convenience: allow use as a callable.
    def __call__(self, estimated_cost: float = 0.0) -> None:
        self.check(estimated_cost)
