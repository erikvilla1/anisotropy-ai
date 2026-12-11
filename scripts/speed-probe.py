"""Time the agents' own requests at standard speed and in fast mode, side by side (ADR-0225).

The site's slowest waits are the orchestrator listing a sentence's stages (`plan_stages`) and a planner planning a stage (`plan_steps`):
each is one call that writes a few hundred to a few thousand tokens, and a request makes them one after another. Fast mode asks the same
model to write up to 2.5 times faster, at twice the price. This takes the two requests exactly as the API builds them for one sentence
(the orchestrator's list on a part not yet drawn, and the part planner's plan on a flat panel), sends each `--runs` times at each speed,
alternating which goes first, and prints each one's seconds, output tokens, output tokens per second and cost, and how much faster fast
mode was. Nothing is kept, planned or solved. It stops before the run would pass `--budget`. Of the plan it reads only what it wrote
and whether the planner's own checks would keep it: its steps, the arguments written per step and the first reason a plan was refused,
so a change to the plan's form is timed beside whether it still plans (ADR-0171 amendment 14).

    uv run --project api python scripts/speed-probe.py [--sentence "..."] [--part skin-panel-surface] [--runs 3] [--budget 0.9]
    uv run --project api python scripts/speed-probe.py --speeds standard   # standard speed only, at about a third of the cost
    uv run --project api python scripts/speed-probe.py --dry-run     # build the two requests and say what they would cost; send nothing

It needs ANTHROPIC_API_KEY. The GitHub workflow "Speed probe" runs it by hand. It writes `speed-probe/report.md`, `speed-probe/times.json`
and `speed-probe/spend.json` (each call's usage, for `scripts/record-check-spend.py`).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "api" / "src"))

from assistant_live_common import Spend  # noqa: E402

MODEL = "claude-opus-5-5"  # the hosted site's
# A made-up statement of the shape engineers write: a flat panel, its ply data, a support, a load and the values asked.
SENTENCE = ("A flat panel 200 mm by 80 mm, [0/45/-45/90]s of a tape 0.125 mm per ply, E1 140 GPa, E2 10 GPa, G12 5 GPa, v12 0.3, "
            "Xt 1900, Xc 1200, Yt 50, Yc 200, S 80 MPa. Clamp the short edge at x = 0 and push the other short edge up with 20 N spread "
            "evenly along it. What's the tip deflection and the lowest Tsai-Hill strength ratio, and in which ply?")
FAST_FACTOR = 2.0  # fast mode's prices are twice the standard ones for this model (model_costs.FAST_PRICES)
SPEEDS = {"both": (False, True), "standard": (False,), "fast": (True,)}  # `--speeds`: whether each call is fast


class Captured(Exception):
    def __init__(self, params: dict[str, Any]):
        super().__init__("captured")
        self.params = params


class Catcher:
    """Stands in for the Anthropic client inside the API's code: the first request it is asked is the one wanted, and stops the code."""

    def __init__(self) -> None:
        self.messages = self

    @property
    def beta(self) -> "Catcher":
        return self

    def create(self, **params: Any) -> Any:
        raise Captured(params)


def requests_of(sentence: str, part: str) -> dict[str, dict[str, Any]]:
    """The orchestrator's and the part planner's first requests for the sentence, as the API sends them."""
    return requested(sentence, part)[0]


def requested(sentence: str, part: str) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """The two requests, and the planner's own check of a plan answered to its request (`part_planner.check_part_plan` on the same
    sentence, part and empty setup)."""
    from anisotropy_api import orchestrator, part_planner
    from anisotropy_api.assistant import ClaudeAssistant
    from part_setup_check import checker

    assistant = ClaudeAssistant(MODEL, client=Catcher())
    wanted: dict[str, dict[str, Any]] = {}
    try:
        orchestrator.make_stages(assistant, sentence, "part", [], part_held=False)
    except Captured as caught:
        wanted["plan_stages"] = caught.params
    part_map = json.loads((ROOT / "tests" / "fixtures" / "part-agent" / f"{part}.json").read_text(encoding="utf-8"))
    setup = {"schema": "anisotropy.part-setup.v1", "regions": [], "supports": [], "loads": []}
    offer = part_planner.read_offer(part_map, setup)
    try:
        part_planner.make_part_plan(assistant, sentence, offer, checker, [])
    except Captured as caught:
        wanted["plan_steps"] = caught.params
    missing = {"plan_stages", "plan_steps"} - set(wanted)
    if missing:
        raise RuntimeError(f"the API asked no model for {', '.join(sorted(missing))} on this sentence; give a sentence it plans")
    return wanted, {"plan_steps": lambda raw: part_planner.check_part_plan(raw, sentence, offer, checker)}


def written(answer: Any, check: Any = None) -> dict[str, Any]:
    """What a plan wrote: its steps, the arguments it wrote per step, and whether the planner's checks keep it (with the first reason
    when they do not); nothing for an answer that is not a plan."""
    text = "".join(getattr(block, "text", "") for block in getattr(answer, "content", []) if getattr(block, "type", "") == "text")
    try:
        raw = json.loads(text)
    except ValueError:
        return {"plan": "not JSON"}
    steps = raw.get("steps") if isinstance(raw, dict) else None
    if not isinstance(steps, list):
        return {}
    read: dict[str, Any] = {"steps": len(steps), "tools": [s.get("tool") for s in steps if isinstance(s, dict)],
                            "args_per_step": round(sum(len(s.get("args") or {}) for s in steps if isinstance(s, dict)) / len(steps), 1)
                            if steps else 0}
    if check is not None:
        checked = check(raw)
        read["kept"] = "asks back" if checked.question else "yes" if checked.ok else "no"
        if checked.reasons:
            read["first_reason"] = checked.reasons[0][:300]
    return read


def cost_of(params: dict[str, Any], usage: Any) -> Decimal | None:
    """The call's cost at the list, the fast list when its usage says fast mode answered (`model_costs.measure`)."""
    from anisotropy_api.model_costs import measure

    reply = type("Reply", (), {"model": params["model"], "stop_reason": None, "usage": usage})()
    call = measure("check_reader", params["model"], None, reply, "", 0.0)
    return None if call is None else call.cost_usd


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sentence", default=SENTENCE, help="the engineer's sentence (default: a made-up flat panel)")
    parser.add_argument("--part", default="skin-panel-surface", help="the part the planner plans on, a map of tests/fixtures/part-agent/")
    parser.add_argument("--runs", type=int, default=3, help="how many times each request is sent at each speed")
    parser.add_argument("--budget", type=float, default=0.9, help="the most this run may spend, in dollars")
    parser.add_argument("--out", type=Path, default=ROOT / "speed-probe", help="where the report and the spend are written")
    parser.add_argument("--speeds", choices=list(SPEEDS), default="both", help="both speeds side by side (default), or one")
    parser.add_argument("--dry-run", action="store_true", help="build the requests and say what they would cost; send nothing")
    args = parser.parse_args(argv)
    if not 1 <= args.runs <= 5 or not 0 < args.budget <= 1:
        print("refused:\n  --runs is 1 to 5 and --budget above 0 and at most 1 dollar", file=sys.stderr)
        return 2
    wanted, checks = requested(args.sentence.strip(), args.part)
    speeds = SPEEDS[args.speeds]
    estimates = {name: Spend.estimate(params, batch=False) for name, params in wanted.items()}
    whole = sum(estimates.values()) * args.runs * sum(FAST_FACTOR if fast else 1 for fast in speeds)
    for name, params in wanted.items():
        print(f"{name}: {len(json.dumps(params, ensure_ascii=False))} characters sent, up to {params['max_tokens']} tokens back, "
              f"about ${estimates[name]:.3f} a call at standard speed")
    print(f"{len(wanted)} requests, {args.runs} time(s) at each speed: at most about ${whole:.2f} (budget ${args.budget:.2f}).")
    if args.dry_run:
        return 0

    import anthropic

    client = anthropic.Anthropic(max_retries=0)  # a rate limit is reported, never waited out inside a timing
    args.out.mkdir(parents=True, exist_ok=True)
    spent, times, spend = Decimal(0), [], []
    for run in range(args.runs):
        for name, params in wanted.items():
            for fast in (speeds if run % 2 == 0 else speeds[::-1]):
                guess = estimates[name] * (FAST_FACTOR if fast else 1.0)
                if float(spent) + guess > args.budget:
                    print(f"Stopped before run {run + 1} of {name} ({'fast' if fast else 'standard'}): about ${guess:.2f} more would pass the budget.")
                    break
                started = time.monotonic()
                try:
                    answer = client.beta.messages.create(**params, **({"speed": "fast"} if fast else {}))
                except anthropic.APIStatusError as exc:
                    times.append({"request": name, "speed": "fast" if fast else "standard", "run": run + 1, "error": f"{exc.status_code}: {exc.message}"})
                    continue
                seconds = time.monotonic() - started
                usage = answer.usage
                cost = cost_of(params, usage) or Decimal(0)
                spent += cost
                out = int(getattr(usage, "output_tokens", 0) or 0)
                times.append({"request": name, "speed": str(getattr(usage, "speed", None) or "standard"), "asked": "fast" if fast else "standard",
                              "run": run + 1, "seconds": round(seconds, 2), "output_tokens": out, "per_second": round(out / seconds, 1) if seconds else None,
                              "cache_read": int(getattr(usage, "cache_read_input_tokens", 0) or 0), "cost_usd": float(cost),
                              **written(answer, checks.get(name))})
                print(json.dumps(times[-1]))  # each call as it ends, in the run's log
                spend.append({"feature": "check_reader", "model": params["model"], "usage": usage.model_dump(mode="json"), "batch": False,
                              "at": datetime.now(timezone.utc).isoformat()})
    report = summary(times, spent)
    print(report)
    (args.out / "report.md").write_text(report + "\n", encoding="utf-8")
    (args.out / "times.json").write_text(json.dumps(times, indent=1) + "\n", encoding="utf-8")
    if spend:
        (args.out / "spend.json").write_text(json.dumps(spend, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def summary(times: list[dict[str, Any]], spent: Decimal) -> str:
    """Each request's median seconds, output tokens and output tokens per second at each speed, and fast mode's gain."""
    lines = ["| request | speed | calls | median s | each run s | median output tokens | median output per s |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    gains = []
    for name in dict.fromkeys(t["request"] for t in times):
        medians = {}
        for speed in ("standard", "fast"):
            done = [t for t in times if t["request"] == name and t.get("asked") == speed and "seconds" in t]
            if not done:
                continue
            medians[speed] = statistics.median(t["seconds"] for t in done)
            each = ", ".join(f"{t['seconds']:.1f}" for t in done)
            lines.append(f"| {name} | {speed} | {len(done)} | {medians[speed]:.1f} | {each} | "
                         f"{statistics.median(t['output_tokens'] for t in done):.0f} | {statistics.median(t['per_second'] or 0 for t in done):.0f} |")
        if len(medians) == 2:
            gains.append(f"{name}: fast took {medians['fast'] / medians['standard']:.0%} of the standard time")
    plans = [f"{t['request']} {t['asked']} run {t['run']}: {t['steps']} steps ({', '.join(map(str, t.get('tools', [])))}), "
             f"{t['args_per_step']} arguments a step, kept: {t.get('kept', 'not checked')}" + (f" ({t['first_reason']})" if t.get("first_reason") else "")
             for t in times if "steps" in t]
    errors = [f"{t['request']} {t['speed']} run {t['run']}: {t['error']}" for t in times if "error" in t]
    downgraded = [t for t in times if t.get("asked") == "fast" and t.get("speed") != "fast" and "seconds" in t]
    return "\n".join(["Speed probe: the same requests at standard speed and in fast mode (ADR-0225)", "", *lines, "", *gains,
                      *(["", "What each plan wrote:", *plans, ""] if plans else []),
                      *([f"{len(downgraded)} fast call(s) were answered at standard speed."] if downgraded else []),
                      *(["Not answered:", *errors] if errors else []), f"Spent ${spent:.4f} at the list prices."])


if __name__ == "__main__":
    sys.exit(main())
