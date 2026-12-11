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


def test_a_lean_request_takes_only_the_arguments_each_step_takes_and_says_so():
    from schema_limits import assert_within_limits

    site = probe.requests_of(probe.SENTENCE, "skin-panel-surface")["plan_steps"]
    leaned = probe.lean(site)
    args = leaned["output_config"]["format"]["schema"]["properties"]["steps"]["items"]["properties"]["args"]
    assert args["required"] == [] and all("anyOf" not in s and s != {"type": "null"} for s in args["properties"].values())
    assert_within_limits(leaned["output_config"]["format"]["schema"])
    told = " ".join(block["text"] for block in leaned["system"])
    assert "Leave out every argument a step does not take." in told and "as null," not in told and "are never null" not in told
    assert site["output_config"]["format"]["schema"]["properties"]["steps"]["items"]["properties"]["args"]["required"], "the site's is untouched"
    assert {k: v for k, v in leaned.items() if k not in ("system", "output_config")} == {k: v for k, v in site.items() if k not in ("system", "output_config")}


def test_the_report_sets_a_lean_plan_beside_the_sites():
    times = [{"request": "plan_steps", "asked": "standard", "speed": "standard", "run": 1, "seconds": 30.0, "output_tokens": 1000, "per_second": 33.3,
              "args_per_step": 18.0},
             {"request": probe.LEAN, "asked": "standard", "speed": "standard", "run": 1, "seconds": 21.0, "output_tokens": 600, "per_second": 28.6,
              "args_per_step": 3.5}]
    assert "plan_steps lean: took 70% of plan_steps' standard time, 600 output tokens against 1000, 3.5 arguments a step against 18.0" in probe.summary(times, Decimal(0))


def test_the_command_refuses_runs_or_a_budget_outside_its_bounds():
    assert probe.main(["--runs", "9", "--dry-run"]) == 2 and probe.main(["--budget", "2", "--dry-run"]) == 2
