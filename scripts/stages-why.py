"""Scratch diagnostic (never merged): why the orchestrator's first list of stages is refused.

Every request timed on the site since 2026-12-11 made the stage call twice: the first list failed the orchestrator's own checks and the
model was asked once more with the reasons. Those reasons are kept nowhere. This sends the stage call exactly as the API builds it for a
few made-up sentences, reads each list with the same checks (`check_stages`, then `check_carried`) and prints what they say, how many
quotes each stage carries, and what each call cost. Nothing is kept, planned or solved.

    uv run --project api python scripts/stages-why.py [--runs 3] [--budget 0.25]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api" / "src"))

MODEL = "claude-opus-5-5"
# Made-up statements of the shape engineers write: many quantities, some questions. None is a benchmark's.
CASES = [
    ("coupon", True, "Static check of a composite strip in three-point bending. The strip is flat, 60 mm long and 12 mm wide, resting "
     "on two line supports 40 mm apart, each 10 mm from an end. A line load of 8 N per mm of width (96 N in total) presses down at "
     "mid-length across the full width. The laminate is 1.2 mm thick, eight plies from the bottom face up: 0, 90, 0, 90, 90, 0, 90, 0 "
     "degrees. The plies are E1 = 120 GPa, E2 = E3 = 6 GPa, G12 = 4 GPa, G13 = G23 = 2.5 GPa, nu12 = 0.3, nu23 = 0.35. Report the "
     "bending stress along the fibres at the bottom face at mid-length, the largest interlaminar shear stress, and the vertical "
     "deflection at mid-length."),
    ("coupon", True, "Tension coupon 250 mm long and 25 mm wide, [0/90]2s, 0.15 mm plies, E1 135 GPa, E2 9 GPa, G12 5 GPa, v12 0.3, "
     "Xt 2000 MPa, Xc 1100 MPa, Yt 60 MPa, Yc 190 MPa, S 90 MPa, pulled to 10 kN. What is the strain and does any ply fail?"),
    ("part", False, "A flat panel 200 mm by 80 mm, [0/45/-45/90]s of a tape 0.125 mm per ply, E1 140 GPa, E2 10 GPa, G12 5 GPa, v12 0.3, "
     "Xt 1900, Xc 1200, Yt 50, Yc 200, S 80 MPa. Clamp the short edge at x = 0 and push the other short edge up with 20 N spread "
     "evenly along it. What's the tip deflection and the lowest Tsai-Hill strength ratio, and in which ply?"),
]


# The coupon planner's first plan, on a fresh bending or tension coupon (the content a new project's form starts from).
PLANS = [({"form": {"test": "three-point bending"}, "plate": None}, CASES[0][2]),
         ({"form": {"test": "tension"}, "plate": None}, CASES[1][2])]


class Keeper:
    """The real client, keeping each answer's usage for the spend record."""

    def __init__(self, real: Any) -> None:
        self.real, self.usages = real, []

    @property
    def beta(self) -> "Keeper":
        return self

    @property
    def messages(self) -> "Keeper":
        return self

    def with_options(self, **_: Any) -> "Keeper":
        return self

    def create(self, **params: Any) -> Any:
        answer = self.real.beta.messages.create(**params)
        self.usages.append(answer.usage.model_dump(mode="json"))
        return answer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--budget", type=float, default=0.25)
    parser.add_argument("--out", type=Path, default=ROOT / "speed-probe")
    parser.add_argument("--plans", action="store_true", help="the coupon planner's first plan instead of the stage list")
    args = parser.parse_args(argv)
    import anthropic

    from anisotropy_api import orchestrator, specialists
    from anisotropy_api.assistant import ClaudeAssistant

    keeper = Keeper(anthropic.Anthropic(max_retries=1))
    assistant = ClaudeAssistant(MODEL, client=keeper)
    system = specialists.orchestrator().instructions("stages")
    spent = Decimal(0)
    args.out.mkdir(parents=True, exist_ok=True)
    lines, refused = [], 0
    if args.plans:
        from anisotropy_api import planner
        for n, (content, sentence) in enumerate(PLANS, 1):
            if spent > Decimal(str(args.budget)) * Decimal("0.6"):
                lines.append(f"stopped before plan case {n}: ${spent:.3f} spent")
                break
            reading = assistant.plan(planner.plan_view(sentence, content, None, None), planner.plan_schema(content))
            if reading.call is not None and reading.call.cost_usd is not None:
                spent += reading.call.cost_usd
            if reading.raw is None:
                lines.append(f"plan case {n}: no reading ({reading.reason})")
                continue
            checked = planner.check_plan(reading.raw, sentence, content, None)
            refused += not checked.ok
            lines.append(f"plan case {n}: {'KEPT' if checked.ok else 'REFUSED'}; "
                         f"{len(reading.raw.get('steps') or [])} steps; {reading.call.output_tokens if reading.call else '?'} output tokens")
            for reason in checked.reasons:
                lines.append(f"    reason: {reason}")
            lines.append("    plan: " + json.dumps(reading.raw, ensure_ascii=False)[:3000])
        args.runs = 0
    for run in range(args.runs):
        for n, (kind, held, sentence) in enumerate(CASES, 1):
            if spent > Decimal(str(args.budget)) * Decimal("0.85"):
                lines.append(f"stopped before case {n} run {run + 1}: ${spent:.3f} spent")
                break
            reading = assistant.stages(orchestrator.stages_view(sentence, kind, None, held, False),
                                       orchestrator.stages_schema(kind, held, False), system)
            if reading.call is not None and reading.call.cost_usd is not None:
                spent += reading.call.cost_usd
            raw = reading.raw
            if raw is None:
                lines.append(f"case {n} run {run + 1}: no reading ({reading.reason})")
                continue
            checked = orchestrator.check_carried(orchestrator.check_stages(raw, sentence, kind, held, False), sentence)
            refused += not checked.ok
            quotes = [len(s.get("words") or []) for s in raw.get("stages") or []]
            lines.append(f"case {n} ({kind}) run {run + 1}: {'KEPT' if checked.ok else 'REFUSED'}; quotes per stage {quotes}; "
                         f"{reading.call.output_tokens if reading.call else '?'} output tokens")
            for reason in checked.reasons:
                lines.append(f"    reason: {reason}")
            lines.append("    list: " + json.dumps(raw, ensure_ascii=False)[:1500])
    lines.append(f"{refused} refused; spent ${spent:.4f}")
    print("\n".join(lines))
    spend = [{"feature": "check_reader", "model": MODEL, "usage": usage, "batch": False, "at": datetime.now(timezone.utc).isoformat()}
             for usage in keeper.usages]
    if spend:
        (args.out / "spend.json").write_text(json.dumps(spend, ensure_ascii=False) + "\n", encoding="utf-8")
    (args.out / "report.md").write_text("```\n" + "\n".join(lines) + "\n```\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
