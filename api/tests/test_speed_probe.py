"""The speed probe (`scripts/speed-probe.py`, ADR-0225): it takes the orchestrator's and the part planner's first requests exactly as the
API builds them, sends nothing on a dry run, and sums each request's times at each speed. Nothing here calls a model."""

from __future__ import annotations

import importlib.util
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("speed_probe", ROOT / "scripts" / "speed-probe.py")
probe = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = probe
spec.loader.exec_module(probe)


def test_the_two_requests_are_the_apis_own_and_a_dry_run_sends_nothing(capsys):
    wanted = probe.requests_of(probe.SENTENCE, "skin-panel-surface")
    assert list(wanted) == ["plan_stages", "plan_steps"]
    for params in wanted.values():
        assert params["model"] == probe.MODEL and "speed" not in params and params["output_config"]["effort"] == "low"
        assert probe.SENTENCE in params["messages"][0]["content"]
    assert probe.main(["--dry-run"]) == 0
    printed = capsys.readouterr().out
    assert "plan_stages:" in printed and "plan_steps:" in printed and "at most about $" in printed


def test_the_report_sets_each_speed_beside_the_other_and_names_what_was_not_answered():
    times = [{"request": "plan_steps", "asked": "standard", "speed": "standard", "run": 1, "seconds": 30.0, "output_tokens": 1200, "per_second": 40.0},
             {"request": "plan_steps", "asked": "fast", "speed": "fast", "run": 1, "seconds": 12.0, "output_tokens": 1200, "per_second": 100.0},
             {"request": "plan_steps", "asked": "fast", "speed": "fast", "run": 2, "error": "429: fast mode is busy"}]
    text = probe.summary(times, Decimal("0.1234"))
    assert "| plan_steps | standard | 1 | 30.0 | 30.0 | 1200 | 40 |" in text and "| plan_steps | fast | 1 | 12.0 | 12.0 | 1200 | 100 |" in text
    assert "plan_steps: fast took 40% of the standard time" in text and "plan_steps fast run 2: 429: fast mode is busy" in text
    assert text.endswith("Spent $0.1234 at the list prices.")


def test_the_command_refuses_runs_or_a_budget_outside_its_bounds():
    assert probe.main(["--runs", "9", "--dry-run"]) == 2 and probe.main(["--budget", "2", "--dry-run"]) == 2


def test_one_speed_costs_its_own_share_and_a_plan_is_read_by_the_planners_own_checks(capsys):
    """`--speeds standard` sends each request at standard speed alone; of a plan answered, the probe reports its steps, the arguments
    written per step and whether the part planner's checks keep it (ADR-0171 amendment 14), and nothing of any other answer."""
    assert probe.main(["--dry-run", "--speeds", "standard", "--runs", "1"]) == 0
    one = float(capsys.readouterr().out.split("at most about $")[1].split()[0])
    assert probe.main(["--dry-run", "--runs", "1"]) == 0
    both = float(capsys.readouterr().out.split("at most about $")[1].split()[0])
    assert abs(both - 3 * one) <= 0.02, "standard alone is a third of both speeds"
    _, checks = probe.requested(probe.SENTENCE, "skin-panel-surface")
    text = '{"steps": [{"tool": "solve", "args": {}, "quote": "What\'s the tip deflection"}], "question": null, "unread": [], "service": null}'
    answer = type("Answer", (), {"content": [type("Block", (), {"type": "text", "text": text})()]})()
    read = probe.written(answer, checks["plan_steps"])
    assert read["steps"] == 1 and read["tools"] == ["solve"] and read["args_per_step"] == 0 and read["kept"] in ("yes", "no", "asks back")
    assert probe.written(type("Answer", (), {"content": []})()) == {"plan": "not JSON"}
    line = probe.summary([{"request": "plan_steps", "asked": "standard", "speed": "standard", "run": 1, "seconds": 8.0, "output_tokens": 700,
                           "per_second": 87.5, **read}], Decimal("0.05"))
    assert "plan_steps standard run 1: 1 steps (solve), 0.0 arguments a step, kept: " in line
