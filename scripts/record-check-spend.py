"""Keep what an answer-check run was billed for as rows of `model_calls`, source `check` (ADR-0120 amendment 3).

The run (`scripts/assistant-live.py`) writes `spend.json` in its store: each call's model and usage block, whether it was in a half-price
batch, and which of the check's three features it was (`check_reader`, `check_judge`, `check_mcp`). This prices each call at the list in
`anisotropy_api.model_costs` (a batch at half), or keeps the cost the entry states, as a benchmark run's calls do (each priced by the API
that made it), and writes one row each, with no person and the actor `check`. The database is the one
the cost report reads: the address is the variable `CHECK_COST_DATABASE_URL`, a secret of the workflow. Without it nothing is written
and the run says so; a database that cannot be reached is a warning, never a failed check.

    uv run --project api python scripts/record-check-spend.py assistant-live/spend.json
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api" / "src"))

VARIABLE = "CHECK_COST_DATABASE_URL"
BATCH_FACTOR = Decimal("0.5")  # a request answered through the batch interface is billed at half


def calls_of(entries: list[dict]) -> list:
    """The `ModelCall` of each entry of spend.json, priced."""
    from anisotropy_api.model_costs import CENT_FRACTION, PRICES_AS_OF, ModelCall, Tokens, price

    calls = []
    for entry in entries:
        usage = entry.get("usage") or {}
        split = usage.get("cache_creation") or {}
        written = int(usage.get("cache_creation_input_tokens") or 0)
        hour = min(int(split.get("ephemeral_1h_input_tokens") or 0), written)
        model = str(entry["model"])
        tokens = Tokens(model=model, input=int(usage.get("input_tokens") or 0), cache_write_5m=written - hour, cache_write_1h=hour,
                        cache_read=int(usage.get("cache_read_input_tokens") or 0), output=int(usage.get("output_tokens") or 0))
        cost = price(tokens, fast=str(usage.get("speed") or "").lower() == "fast")  # a call in fast mode at the fast list (ADR-0225)
        if cost is not None and entry.get("batch"):
            cost *= BATCH_FACTOR
        if entry.get("cost_usd") is not None:
            cost = Decimal(str(entry["cost_usd"]))
        calls.append(ModelCall(
            feature=str(entry["feature"]), answered_at=dt.datetime.fromisoformat(entry["at"]), model=model, effort=None,
            input_tokens=tokens.input, output_tokens=tokens.output, thinking_tokens=None, cache_read_tokens=tokens.cache_read,
            cache_write_tokens=written, answer_characters=0, stop_reason=None, seconds=0.0,
            cost_usd=cost.quantize(CENT_FRACTION) if cost is not None else None, prices_as_of=PRICES_AS_OF if cost is not None else None))
    return calls


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: record-check-spend.py <spend.json>", file=sys.stderr)
        return 2
    path = Path(args[0])
    if not path.exists():
        print("The run billed nothing, so there is nothing to keep.")
        return 0
    address = os.environ.get(VARIABLE)
    if not address:
        print(f"{VARIABLE} is not set: this run's calls are not kept in model_calls.")
        return 0
    calls = calls_of(json.loads(path.read_text(encoding="utf-8")))
    from anisotropy_api.records import connect, record_model_calls

    engine = connect(address)
    try:
        written = record_model_calls(engine, calls, actor="check", user_email=None, run_id=None, source="check")
    except Exception as exc:  # a cost record that cannot be written must not fail the check
        print(f"::warning::The run's {len(calls)} call(s) could not be kept in model_calls: {type(exc).__name__}")
        return 0
    finally:
        engine.dispose()
    dollars = sum((c.cost_usd or Decimal(0) for c in calls), Decimal(0))
    path.unlink(missing_ok=True)
    print(f"Kept {written} call(s) of this run in model_calls, {dollars:.4f} USD at the list prices.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
