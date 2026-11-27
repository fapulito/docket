"""
ember.py — Ember / Meta Model API client with fixture replay.

In fixture mode (default) responses are read from fixtures/<slug>.json and
no HTTP calls are made.  In live mode a real httpx call is issued, the
BudgetGuard is checked first, and the response is recorded in the trace.
"""

import copy
import json
import re
from pathlib import Path
from typing import Any

import httpx

from budget import BudgetGuard
from config import (
    DB_PATH,
    DOCKET_MODE,
    EMBER_BASE_URL,
    EMBER_MODEL,
    FIXTURES_DIR,
    MODEL_API_KEY,
    USE_FIXTURES,
    cost_usd,
)
from prompts import SYSTEM_PROMPT
from tools import TOOLS
from trace import record_api_call

_guard = BudgetGuard()

# Hard cap on follow-up turns per document in live mode (spend guard).
# The model may split tool calls across turns (e.g. summary first, then
# obligations); each turn is a billed call, so the loop must terminate.
MAX_TOOL_TURNS = 5


def _slug(filename: str) -> str:
    """Turn a filename into a safe fixture slug, e.g. 'lease-excerpt.txt' → 'lease-excerpt_txt'."""
    return re.sub(r"[^a-zA-Z0-9_-]", "_", Path(filename).name)


def _fixture_path(filename: str) -> Path:
    return FIXTURES_DIR / f"{_slug(filename)}.json"


def _load_fixture(filename: str) -> dict[str, Any]:
    path = _fixture_path(filename)
    if not path.exists():
        raise FileNotFoundError(
            f"Fixture not found: {path}. "
            "Run with DOCKET_MODE=live to generate it, or add the fixture manually."
        )
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _save_fixture(filename: str, response: dict[str, Any]) -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    path = _fixture_path(filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(response, fh, indent=2)


def _extract_usage(response: dict[str, Any]) -> tuple[int, int]:
    usage = response.get("usage", {})
    return int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))


def call_ember(
    *,
    document_text: str,
    filename: str,
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    """
    Send document_text to Ember with the extraction tool schemas.

    Returns the full API response dict (real or replayed).
    Side-effects: appends to trace.jsonl and api_calls table.
    """
    if USE_FIXTURES:
        response = _load_fixture(filename)
        in_tok, out_tok = _extract_usage(response)
        record_api_call(
            mode="fixture",
            model=response.get("model", EMBER_MODEL),
            purpose=f"extract:{filename}",
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=0.0,          # fixture calls never cost money
            prompt_summary=f"[fixture] {filename}",
            db_path=db_path,
        )
        return response

    # ── live calls (multi-turn tool loop) ───────────────────────────────────────
    # The model may split tool calls across turns, so follow up until it stops
    # calling tools. Every turn is traced and billed separately.
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": document_text},
    ]
    merged_tool_calls: list[dict[str, Any]] = []
    total_in_tok = 0
    total_out_tok = 0
    response: dict[str, Any] = {}

    for turn in range(MAX_TOOL_TURNS):
        _guard.check()   # raises BudgetExceededError before any HTTP is issued
        payload = {
            "model":       EMBER_MODEL,
            "messages":    messages,
            "tools":       TOOLS,
            "tool_choice": "auto",
        }

        with httpx.Client(timeout=120) as client:
            resp = client.post(
                f"{EMBER_BASE_URL}/chat/completions",
                headers={
                    "Authorization": f"Bearer {MODEL_API_KEY}",
                    "Content-Type":  "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            response = resp.json()

        in_tok, out_tok = _extract_usage(response)
        total_in_tok += in_tok
        total_out_tok += out_tok

        record_api_call(
            mode="live",
            model=response.get("model", EMBER_MODEL),
            purpose=f"extract:{filename}",
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=cost_usd(in_tok, out_tok),
            prompt_summary=f"{filename} ({len(document_text)} chars) turn {turn + 1}",
            db_path=db_path,
        )

        msg = response["choices"][0]["message"]
        tool_calls = msg.get("tool_calls") or []
        merged_tool_calls.extend(tool_calls)

        finish = response["choices"][0].get("finish_reason")
        if finish != "tool_calls" or not tool_calls:
            break

        messages.append(msg)
        for i, tc in enumerate(tool_calls):
            messages.append({
                "role":         "tool",
                "tool_call_id": tc.get("id", f"synth_{turn}_{i}"),
                "content":      "ok",
            })

    # Merge all turns into one response so downstream harvesting and the saved
    # fixture see the full tool-call set (fixture replays stay single-turn).
    merged = copy.deepcopy(response)
    merged["choices"][0]["message"]["tool_calls"] = merged_tool_calls
    merged["usage"] = {
        "prompt_tokens":     total_in_tok,
        "completion_tokens": total_out_tok,
        "total_tokens":      total_in_tok + total_out_tok,
    }
    _save_fixture(filename, merged)      # cache for future fixture runs

    return merged
