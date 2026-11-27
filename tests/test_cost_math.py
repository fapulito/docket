"""
tests/test_cost_math.py — cost calculation unit tests.

Verifies:
  - cost_usd(input, output) is correct at known token counts
  - Zero-token calls cost $0
  - Per-million-token pricing is applied independently for input and output
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import config as cfg
from config import cost_usd


# Default pricing (may be overridden by env vars; we snapshot them here).
PRICE_IN  = cfg.EMBER_PRICE_IN_PER_MTOK
PRICE_OUT = cfg.EMBER_PRICE_OUT_PER_MTOK


def expected(in_tok: int, out_tok: int) -> float:
    return in_tok / 1_000_000 * PRICE_IN + out_tok / 1_000_000 * PRICE_OUT


# ── tests ─────────────────────────────────────────────────────────────────────

def test_zero_tokens():
    assert cost_usd(0, 0) == 0.0


def test_input_only():
    result = cost_usd(1_000_000, 0)
    assert result == pytest.approx(PRICE_IN)


def test_output_only():
    result = cost_usd(0, 1_000_000)
    assert result == pytest.approx(PRICE_OUT)


def test_mixed_tokens():
    result = cost_usd(500_000, 250_000)
    assert result == pytest.approx(expected(500_000, 250_000))


def test_typical_call():
    """Typical extraction call: ~500 input, ~300 output tokens."""
    result = cost_usd(500, 300)
    assert result == pytest.approx(expected(500, 300))


def test_large_corpus_run():
    """5 documents × ~550 avg input, ~280 avg output tokens per call."""
    total_in  = 5 * 550
    total_out = 5 * 280
    result = cost_usd(total_in, total_out)
    expected_cost = expected(total_in, total_out)
    assert result == pytest.approx(expected_cost)
    # Sanity: at default pricing this should be well under $0.01
    assert result < 0.01, (
        f"Corpus run projected at ${result:.6f} — pricing config may be wrong"
    )


def test_input_and_output_priced_independently():
    """Input and output rates must be applied to their respective token counts, not mixed."""
    cost_in_only  = cost_usd(1_000_000, 0)
    cost_out_only = cost_usd(0, 1_000_000)
    cost_both     = cost_usd(1_000_000, 1_000_000)
    assert cost_both == pytest.approx(cost_in_only + cost_out_only)


def test_fractional_tokens_handled():
    """Shouldn't raise for token counts that aren't multiples of 1M."""
    result = cost_usd(123, 456)
    assert result >= 0.0
