"""The practice run works a request as the live site does (ADR-0212, ADR-0225 amendment 1): it takes the site's request cap and its
fast-mode calls from the site's own settings (`wrangler.jsonc`), unless the run says otherwise. Nothing here calls a model."""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("practice_run", ROOT / "scripts" / "practice-run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

MADE_UP = """{
  // a comment that names "ANISOTROPY_FAST_FEATURES": "not this one"
  "vars": { "ANISOTROPY_ORCHESTRATOR": "on",
            "ANISOTROPY_FAST_FEATURES": "plan_stages",
            "ANISOTROPY_ORCHESTRATOR_COST_CAP_USD": "0.45" }
}"""


def test_a_site_setting_is_read_from_its_own_line_and_a_comment_is_not_one():
    assert run.site_setting("ANISOTROPY_FAST_FEATURES", MADE_UP) == "plan_stages"
    assert run.site_setting("ANISOTROPY_ORCHESTRATOR_COST_CAP_USD", MADE_UP) == "0.45"
    assert run.site_setting("ANISOTROPY_NOT_SET", MADE_UP) is None


def test_the_run_asks_the_sites_planning_model_only_when_it_asks_the_sites_own_model():
    """ADR-0225 amendment 3: a run as the site plans as the site does, at the site's cap; a run of a model it names asks it every call."""
    named = run.site_setting("ANISOTROPY_FEATURE_MODELS") or ""
    site = run.as_the_site(argparse.Namespace(model=run.SITE_MODEL, cost_cap=None, fast_features=None, batch=False))
    assert site.models == dict(pair.split("=") for pair in named.split(",") if pair)
    batch = run.as_the_site(argparse.Namespace(model=run.SITE_MODEL, cost_cap=None, fast_features=None, batch=True))
    assert batch.models == site.models and batch.fast == () and batch.cost_cap == pytest.approx(site.cost_cap / (2 if site.fast else 1))
    assert run.as_the_site(argparse.Namespace(model="claude-opus-5-5", cost_cap=None, fast_features=None, batch=False)).models == {}


def test_the_run_takes_the_sites_cap_and_fast_calls_unless_it_says_otherwise():
    site = run.as_the_site(argparse.Namespace(model="claude-opus-5-5", cost_cap=None, fast_features=None, batch=False))
    cap, fast = run.site_setting("ANISOTROPY_ORCHESTRATOR_COST_CAP_USD"), run.site_setting("ANISOTROPY_FAST_FEATURES")
    assert site.cost_cap == pytest.approx(float(cap or 0.30))
    assert site.fast == tuple(n.strip() for n in (fast or "").split(",") if n.strip())
    if fast:  # a batch asks at standard speed, with the site's cap at standard prices: the same calls stop a request
        batch = run.as_the_site(argparse.Namespace(model="claude-opus-5-5", cost_cap=None, fast_features=None, batch=True))
        assert batch.fast == () and batch.cost_cap == pytest.approx(float(cap or 0.30) / 2) and batch.standard_for_batch
    own = run.as_the_site(argparse.Namespace(model="claude-opus-5-5", cost_cap=0.2, fast_features="", batch=True))
    assert own.cost_cap == 0.2 and own.fast == ()
    with pytest.raises(RuntimeError):  # a feature that is not one is refused, as the site refuses it at startup
        run.as_the_site(argparse.Namespace(model="claude-opus-5-5", cost_cap=None, fast_features="plan_everything"))


def test_an_attempt_stopped_at_the_budget_is_reported_as_not_ended():
    problems = [{"id": "made-up-stopped"}]
    tried = {"made-up-stopped": {"id": "made-up-stopped", "ungraded": "stopped at the budget before it ended (a made-up reason)"}}
    text = run.report(problems, {}, tried, run.bank.score({}), ["# A made-up run"])
    attempt = text.split("### made-up-stopped", 1)[1]
    assert "Not ended: stopped at the budget" in attempt
    assert "every stage ended" not in attempt


def test_the_spend_line_names_no_problem_and_rounds_to_cents():
    line = run.spent_line(0.4567, 0.8, 34, 5)
    assert line == "Spent $0.46 of $0.80: 34 requests sent, 5 answered from the store."


def test_a_buckling_step_is_solved_as_the_parts_chat_sends_it_and_any_other_with_the_setup_as_it_stands():
    from anisotropy_api.part_planner import buckling_setup

    setup = {"regions": [], "supports": [], "loads": []}
    assert run.solved_setup(setup, {"tool": "solve", "analysis": "buckling"}) == buckling_setup(setup)
    assert run.solved_setup(setup, {"tool": "solve", "analysis": "buckling"})["analysis"] == "buckling"
    assert run.solved_setup(setup, {"tool": "solve"}) is setup
    chat = (ROOT / "components" / "workspace" / "part-chat.tsx").read_text(encoding="utf-8")
    assert 'solveStep.analysis === "buckling" ? { ...approved.setup, analysis: "buckling", modes: BUCKLING_MODES }' in chat, \
        "the page sends a buckling step so: the runner mirrors it"


def test_an_answer_the_judge_should_grade_and_did_not_is_not_graded_never_passed():
    judged_problem = {"id": "made-up-judged", "key": {"judge": "A good answer says how far the number can be trusted."}}
    shown = {"id": "made-up-judged", "answers": [{"state": "done", "heading": "W1 has the lowest strength ratio, 7.9."}]}
    assert run.judge_wanted(judged_problem, shown)
    assert not run.judge_wanted({"id": "plain", "key": {}}, shown)
    assert not run.judge_wanted(judged_problem, {"answers": [{"state": "failed", "heading": "Not answered"}]})
    tried = {"made-up-judged": dict(shown)}
    assert run.grades_of([judged_problem], tried, {}, {}, {}) == {}, "the budget ran out before the judge: no grade"
    assert tried["made-up-judged"]["ungraded"] == run.JUDGE_NOT_ASKED
    text = run.report([judged_problem], {}, tried, run.bank.score({}), ["# A made-up run"])
    assert "Not graded: the judge was not asked" in text.split("### made-up-judged", 1)[1]


def test_the_judge_is_shown_what_the_scorer_checked_only_where_the_solve_ended_done():
    problem = {"id": "made-up-judged", "ask": "How far does the tip move?", "replies": ["The load is 10 N."],
               "key": {"answers": ["displacement"], "judge": "A good answer gives the tip's movement in mm."}}
    reference = {"numbers": {"displacement": [2.0]}, "unsettled": [], "flagged": []}
    model = {"setup": {"regions": [{"plies": [{}] * 8}]}}
    attempt = {"answers": [{"state": "done", "heading": "The tip moves 2.0 mm.", "more": [], "note": None}], "job": {"state": "done"}}
    item = run.judge_item(problem, attempt, model, reference)
    assert item["question"] == "How far does the tip move? The load is 10 N." and item["a good answer"] == problem["key"]["judge"]
    assert item["checked by the scorer"]["results"] == [{"what": "the displacement", "value": "2 mm", "given": True}]
    assert "do not work the physics" in item["checked by the scorer"]["what this is"] and item["checked by the scorer"]["within"] == "1%"
    assert "checked by the scorer" not in run.judge_item(problem, {**attempt, "job": {"state": "failed"}}, model, reference), "no solve, no check"
    assert "checked by the scorer" not in run.judge_item(problem, attempt), "without the key's model and reference, as before"


def test_the_code_behind_a_tool_is_marked_by_its_files_and_a_cache_is_not():
    assert set(run.CODE_BEHIND) == {"draw", "map", "solve", "named", "shown", "plate", "run", "at"}
    page = run.code_mark(("scripts/practice-shown.ts",))
    assert page == run.code_mark(("scripts/practice-shown.ts",)) and page != run.code_mark(("lib",))


def test_outside_git_the_mark_reads_every_file_but_a_cache(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "solve.py").write_text("ratio = 1.0\n", encoding="utf-8")
    first = run.code_mark(("src",), tmp_path)
    (tmp_path / "src" / "__pycache__").mkdir()
    (tmp_path / "src" / "__pycache__" / "solve.cpython-312.pyc").write_bytes(b"\x00compiled")
    assert run.code_mark(("src",), tmp_path) == first, "a cache is not code"
    (tmp_path / "src" / "solve.py").write_text("ratio = 2.0\n", encoding="utf-8")
    assert run.code_mark(("src",), tmp_path) != first


def test_a_kept_answer_is_made_again_once_the_code_behind_it_changes(tmp_path):
    import threading

    tools = object.__new__(run.Tools)
    tools.folder, tools.locks, tools.lock = tmp_path / "tools", {}, threading.Lock()
    made = []

    def make():
        made.append(1)
        return {"ratio": len(made)}

    tools.code = {"solve": "old"}
    assert tools._kept("solve", {"setup": "same"}, make) == {"ratio": 1}
    assert tools._kept("solve", {"setup": "same"}, make) == {"ratio": 1}, "the same code: kept"
    tools.code = {"solve": "fixed"}
    assert tools._kept("solve", {"setup": "same"}, make) == {"ratio": 2}, "a fix to the solver: made again"



SWITCHED = """{
  "vars": { "ANISOTROPY_ORCHESTRATOR": "on",
            "ANISOTROPY_PLATES_ON_MODEL": "on",
            "ANISOTROPY_AGENTS_PLAN": "off" }
}"""


def test_the_run_takes_the_sites_switches_unless_it_names_them(monkeypatch):
    real = run.site_setting
    monkeypatch.setattr(run, "site_setting", lambda name, text=None: real(name, SWITCHED))
    site = run.as_the_site(argparse.Namespace(model="claude-opus-5-5", cost_cap=0.3, fast_features="", batch=False))
    assert (site.agents_plan, site.plates_on_model, site.start_on_model) == (False, True, False), "each switch as the site sets it"
    own = run.as_the_site(argparse.Namespace(model="claude-opus-5-5", cost_cap=0.3, fast_features="", batch=False,
                                             agents_plan=True, plates_on_model=False))
    assert (own.agents_plan, own.plates_on_model, own.start_on_model) == (True, False, False), "a switch the run names is the run's"
    monkeypatch.setattr(run, "site_setting", lambda name, text=None: real(name, SWITCHED.replace('"off"', '"yes"')))
    with pytest.raises(RuntimeError):  # a word the site would refuse at startup is refused here too
        run.as_the_site(argparse.Namespace(model="claude-opus-5-5", cost_cap=0.3, fast_features="", batch=False))


class StartBox:
    """The start box's reading, as `practice-shown.ts` gives it for a plate stated with its sizes (drafted on the plate's page unless
    the deployment starts plates on the one model), and the asks it was handed."""

    def __init__(self):
        self.asked = []

    def named(self, words):
        return None

    def shown(self, ask):
        self.asked.append(ask)
        return {"route": "draft", "page": "coupon", "statesSizes": True, "startsAPart": False, "namedDesign": False, "needsAPart": False,
                "way": "part-or-draft" if ask.get("platesOnModel") else "draft", "asBefore": None}


def test_a_plate_with_its_sizes_goes_whole_to_the_parts_page_where_the_deployment_starts_plates_on_the_one_model():
    box = StartBox()
    attempt = run.Attempt({"id": "made-up-plate", "ask": "A 400 x 300 mm plate ..."}, None, box, False, 0.3, {"platesOnModel": True})
    assert attempt._front_door("A 400 x 300 mm plate ...", []) == "A 400 x 300 mm plate ..."
    assert attempt.record["start"] == {"plate on the one model": True} and box.asked[0]["platesOnModel"] is True
    drafted = run.Attempt({"id": "made-up-plate", "ask": "A 400 x 300 mm plate ..."}, None, box, False, 0.3)
    drafted._draft = lambda sentence: {"made": "up"}  # the drafter's plan, which the start box opens on the plate's page
    box.shown = lambda ask, shown=box.shown: {"show": "open", "page": "coupon"} if ask["kind"] == "draft" else shown(ask)
    with pytest.raises(run.Ended, match="first draft"):  # the switch off: a first draft on the plate's page, as before
        drafted._front_door("A 400 x 300 mm plate ...", [])
    assert box.asked[-1]["platesOnModel"] is False


def made_up_request(words: int) -> dict:
    return {"model": "claude-opus-5-5", "max_tokens": 800, "messages": [{"role": "user", "content": "word " * words}]}


def test_a_round_that_does_not_fit_the_budget_whole_asks_the_requests_that_fit_cheapest_first(tmp_path):
    from assistant_live_common import Spend, Store

    store = Store(tmp_path)
    wanted = {"long": made_up_request(4000), "short": made_up_request(10), "middle": made_up_request(1500)}
    each = {key: Spend.estimate(params, True) for key, params in wanted.items()}
    spend = Spend(each["short"] + each["middle"] + 0.001)
    assert list(run.fitting(wanted, store, spend, True)) == ["short", "middle"], "the cheapest that fit, never the whole round"
    store.put("short", {"made": "up"})
    assert list(run.fitting(wanted, store, Spend(each["middle"] + 0.001), True)) == [], "one request alone is held to its full price"
    assert run.fitting(wanted, store, Spend(100.0), True) == {}, "a round that fits whole is not cut"


def test_the_runner_asks_what_fits_works_on_and_names_the_attempt_that_never_fits(tmp_path, monkeypatch):
    from assistant_live_common import Capture, Spend, Store

    store = Store(tmp_path)
    requests = {"one": made_up_request(10), "two": made_up_request(6000)}

    class Asking(run.Attempt):
        def run(self):
            key = self.problem["id"]
            if store.get(key) is None:
                raise Capture(key, requests[key])
            return {"id": key, "ended": "answered"}

    def resolve(client, wanted, store, spend, *, batch):  # as the real one, with each answer costing a part of its estimate
        missing = {k: p for k, p in wanted.items() if store.get(k) is None}
        estimate = sum(Spend.estimate(p, batch and len(missing) > 1) for p in missing.values())
        spend.reserve(estimate, len(missing))
        spend.release(estimate)
        for key in missing:
            store.put(key, {"made": "up"})
        spend.dollars += estimate / 3

    monkeypatch.setattr(run, "resolve", resolve)
    budget = Spend.estimate(requests["one"], False) + 0.0001
    assert Spend.estimate(requests["one"], True) + Spend.estimate(requests["two"], True) > budget, "the whole round does not fit"
    args = argparse.Namespace(model="claude-opus-5-5", cost_cap=0.3, fast_features="", agents_plan=False, plates_on_model=False,
                              start_on_model=False, jobs=1, dry_run=False, batch=True)
    done, _ = run.attempts([{"id": "one"}, {"id": "two"}], store, Spend(budget), None, None, args, Asking)
    assert done["one"] == {"id": "one", "ended": "answered"}, "the request that fits is asked and its attempt works on"
    assert "stopped at the budget" in done["two"]["ungraded"], "the one that never fits is named, not scored"
