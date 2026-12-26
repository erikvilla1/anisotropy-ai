"""A pull request is asked each question of the real-model check once, right before it ships, and what did not hold is asked again alone (ADR-0121
amendment 21); and every paid check here asks with the testing key alone, whose monthly limit is its own (ADR-0138 amendment 8). Nothing
here calls a model."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"


@pytest.fixture
def live(monkeypatch):
    """The check's script, with no question of a page's own (those need Node) and a key that reaches nothing."""
    spec = importlib.util.spec_from_file_location("assistant_live_once", ROOT / "scripts" / "assistant-live.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "node", lambda *_: [])
    monkeypatch.setenv("ANTHROPIC_API_KEY", "reaches-nothing")
    return module


def ran(live, monkeypatch, store, *words) -> int:
    monkeypatch.setattr("sys.argv", ["assistant-live.py", "--store", str(store), "--no-mcp", *words])
    return live.run()


def test_a_question_is_asked_again_when_an_answer_of_it_did_not_hold_or_it_was_never_asked(live):
    verdicts = {"bond#1:chat": "holds", "bond#1:mcp": "holds", "bond#2:chat": "holds", "bond#2:mcp": "weak", "bond#3:chat": "fails", "bond#11:chat": "fails"}
    assert [q for q in ("bond#1", "bond#2", "bond#3", "bond#4", "bond#11") if live.to_ask_again(q, verdicts)] == ["bond#2", "bond#3", "bond#4", "bond#11"]


def test_a_pull_request_is_asked_a_question_once_and_a_later_run_only_what_did_not_hold(live, monkeypatch, tmp_path, capsys):
    bank = live.plate_reading_bank.FEATURE
    every = [{"id": f"{bank}#1", "feature": bank}, {"id": f"{bank}#2", "feature": bank}, {"id": f"{bank}#3", "feature": bank}]
    monkeypatch.setattr(live.plate_reading_bank, "questions", lambda *_: list(every))
    asked = []

    def ask(questions, *_, **__):
        asked.append([q["id"] for q in questions])
        raise live.OverBudget("the test asks nothing")
    monkeypatch.setattr(live, "ask_plate_readings", ask)
    assert ran(live, monkeypatch, tmp_path, "--features", bank, "--pull", "12") == 3 and asked == [[q["id"] for q in every]]
    assert not (tmp_path / "pulls.json").exists()  # stopped before its report: the pull request has not had its check

    had = {f"{q['id']}:reader": "2026-12-25" for q in every}
    (tmp_path / "pulls.json").write_text(json.dumps({"12": had}), encoding="utf-8")
    assert ran(live, monkeypatch, tmp_path, "--features", bank, "--pull", "12") == 2 and len(asked) == 1
    assert "Pull request 12 had these questions on 2026-12-25" in capsys.readouterr().err
    assert ran(live, monkeypatch, tmp_path, "--features", bank, "--pull", "13") == 3 and len(asked) == 2  # another pull request has its own

    (tmp_path / "summary.json").write_text(json.dumps({f"{bank}#1:reader": "holds", f"{bank}#2:reader": "fails"}), encoding="utf-8")
    assert ran(live, monkeypatch, tmp_path, "--features", bank, "--pull", "12", "--missed") == 3 and asked[-1] == [f"{bank}#2", f"{bank}#3"]
    (tmp_path / "summary.json").write_text(json.dumps({f"{q['id']}:reader": "holds" for q in every}), encoding="utf-8")
    assert ran(live, monkeypatch, tmp_path, "--features", bank, "--pull", "12", "--missed") == 0 and len(asked) == 3  # nothing left to ask

    # a check cut in two: what the first run asked is left out of the second, whatever an earlier pull request's answers were judged
    (tmp_path / "pulls.json").write_text(json.dumps({"12": {f"{bank}#2:reader": "2026-12-25"}}), encoding="utf-8")
    assert ran(live, monkeypatch, tmp_path, "--features", bank, "--pull", "12") == 3 and asked[-1] == [f"{bank}#1", f"{bank}#3"]


def test_the_mcp_client_answers_a_question_for_itself(live):
    both, chat, neither = ({"id": "bond#1", "requests": [1], "mcp": {"tool": "x"}}, {"id": "bond#2", "requests": [1], "mcp": None},
                           {"id": "bond#3", "requests": [], "mcp": None})
    had = {"bond#1:chat": "2026-12-25"}
    assert [live.not_asked_for(q, had, False) for q in (both, chat, neither)] == [False, True, False]
    assert [live.not_asked_for(q, had, True) for q in (both, chat, neither)] == [True, True, False]
    assert not live.not_asked_for(both, {**had, "bond#1:mcp": "2026-12-25"}, True)


def test_a_run_that_reached_its_report_keeps_what_the_pull_request_was_asked(live, monkeypatch, tmp_path):
    bank = live.plate_reading_bank
    questions = [{"id": f"{bank.FEATURE}#{n}", "feature": bank.FEATURE, "ask": "a plate", "page": "part"} for n in (1, 2)]
    monkeypatch.setattr(bank, "questions", lambda *_: list(questions))
    monkeypatch.setattr(live, "ask_plate_readings", lambda asked, *_, **__: ({q["id"]: {} for q in asked}, {}))
    monkeypatch.setattr(bank, "shown", lambda got: "read")
    monkeypatch.setattr(bank, "faults", lambda *_: ["misread"])
    (tmp_path / "pulls.json").write_text(json.dumps({"11": {"bond#1:chat": "2026-12-24"}, "12": {"bond#1:chat": "2026-12-25"}}), encoding="utf-8")
    assert ran(live, monkeypatch, tmp_path, "--features", bank.FEATURE, "--pull", "12") == 0
    kept = json.loads((tmp_path / "pulls.json").read_text(encoding="utf-8"))
    assert kept["11"] == {"bond#1:chat": "2026-12-24"} and set(kept["12"]) == {"bond#1:chat", *(f"{q['id']}:plate-reading" for q in questions)}
    assert all(re.fullmatch(r"20\d\d-\d\d-\d\d", day) for day in kept["12"].values())
    assert ran(live, monkeypatch, tmp_path, "--features", bank.FEATURE, "--pull", "12") == 2  # a second run asks nothing


def test_every_paid_check_asks_with_the_testing_key_alone():
    """A fallback to another key would spend what customers' questions use, past the limit testing has of its own."""
    asking = {path.name for path in WORKFLOWS.glob("*.yml") if "ANTHROPIC_API_KEY" in path.read_text(encoding="utf-8")}
    assert asking == {"assistant-live.yml", "benchmark-run.yml", "deploy.yml", "site-check.yml", "speed-probe.yml"}
    for name in asking:
        named = set(re.findall(r"secrets\.(ANTHROPIC\w*)", (WORKFLOWS / name).read_text(encoding="utf-8")))
        assert named == {"ANTHROPIC_API_KEY_QUESTION_CHECKER"}, name


def test_the_mcp_half_leaves_the_judge_its_part_of_the_budget_and_a_dry_run_says_what_it_may_cost(live, monkeypatch, tmp_path, capsys):
    """A run whose MCP half stopped at the budget had nothing left for the judge, so it ended with no report (ADR-0121 amendment 22)."""
    commands = []

    def run(command, **_):
        commands.append(command)
        out = Path(command[command.index("--out") + 1])
        assert not out.exists()  # an earlier run's answers are not taken for this one's
        out.write_text(json.dumps({"waiting": 1, "dollars": 0.21} if "--dry-run" in command else {"spent": 0.3, "results": [], "stopped": None}), encoding="utf-8")
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(live.subprocess, "run", run)
    spend = live.Spend(1.0, spent=0.2)
    for _ in range(2):
        assert live.ask_mcp([{"id": "bond#1"}], tmp_path, spend, keep=0.045)["spent"] == 0.3
    assert commands[-1][commands[-1].index("--budget") + 1] == "0.9550" and commands[-1][commands[-1].index("--spent") + 1] == "0.200000"

    monkeypatch.setattr(live, "node", lambda *_: [{"id": "bond#1", "feature": "bond", "requests": [], "mcp": {"tool": "search_theory", "args": {}}, "live": {}}])
    monkeypatch.setattr("sys.argv", ["assistant-live.py", "--store", str(tmp_path), "--features", "bond", "--dry-run"])
    assert live.run() == 0 and "--dry-run" in commands[-1]
    assert "1 of the MCP questions are not answered from the store, about $0.21 at three turns a question. Nothing was sent." in capsys.readouterr().out
