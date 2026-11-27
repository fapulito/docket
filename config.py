"""
config.py — central configuration for Docket.
All live-API behaviour, model IDs, and pricing live here.
Confirm EMBER_MODEL and pricing at dev.meta.ai before any bulk live run.
"""

import os
from pathlib import Path

# ── directories ────────────────────────────────────────────────────────────────
BASE_DIR    = Path(__file__).parent
INBOX_DIR   = BASE_DIR / "inbox"
CORPUS_DIR  = BASE_DIR / "corpus"
FIXTURES_DIR = BASE_DIR / "fixtures"

# ── database ───────────────────────────────────────────────────────────────────
DB_PATH     = BASE_DIR / "docket.db"

# ── trace ─────────────────────────────────────────────────────────────────────
TRACE_PATH  = BASE_DIR / "trace.jsonl"

# ── Ember / Meta Model API ─────────────────────────────────────────────────────
# Confirm the exact model string at dev.meta.ai before any live run.
EMBER_MODEL              = os.environ.get("EMBER_MODEL", "meta-llama/Llama-4-Scout-17B-16E-Instruct")
EMBER_BASE_URL           = os.environ.get("EMBER_BASE_URL", "https://api.meta.ai/v1")
MODEL_API_KEY            = os.environ.get("MODEL_API_KEY", "")

# Pricing per million tokens — update from dev.meta.ai before bulk runs.
EMBER_PRICE_IN_PER_MTOK  = float(os.environ.get("EMBER_PRICE_IN_PER_MTOK",  "0.18"))
EMBER_PRICE_OUT_PER_MTOK = float(os.environ.get("EMBER_PRICE_OUT_PER_MTOK", "0.60"))

# ── budget ─────────────────────────────────────────────────────────────────────
# Hard stop: refuse live calls once cumulative live spend reaches this amount.
# Keeps the total event spend comfortably under the $10 cap.
BUDGET_HARD_STOP_USD     = float(os.environ.get("BUDGET_HARD_STOP_USD", "8.00"))

# ── fixture / live mode ────────────────────────────────────────────────────────
# Set DOCKET_MODE=live to make real API calls; default is "fixture".
DOCKET_MODE              = os.environ.get("DOCKET_MODE", "fixture").lower()
USE_FIXTURES             = DOCKET_MODE != "live"

def cost_usd(input_tokens: int, output_tokens: int) -> float:
    """Return the dollar cost for a single API call given token counts."""
    return (
        input_tokens  / 1_000_000 * EMBER_PRICE_IN_PER_MTOK +
        output_tokens / 1_000_000 * EMBER_PRICE_OUT_PER_MTOK
    )
