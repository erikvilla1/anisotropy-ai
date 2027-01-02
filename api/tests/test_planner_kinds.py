"""The planner on a wing and on a repair (ADR-0144, build step 5): an engineer's sentence read by one call to the model into a plan of
the wing's or the repair's own tools, the checks that keep it or refuse it (the sweep's pick is the sweep's own, never a number the
model writes), the day's planned requests counted across every kind, and one approval that makes the changes and carries the runs.
The contract with the page is `tests/fixtures/planner/` (`wing-plan-proposed.json`, `wing-approve.json`, `repair-plan-proposed.json`,
`repair-approve.json`), written from these tests' answers with ANISOTROPY_WRITE_PLANNER_FIXTURES=1. A scripted client plays the
model, as api/tests/test_planner.py does, and a stand-in plays the fea package's repair tools, which need CalculiX: nothing here calls a
model or a solver."""

import dataclasses
import json
import os
import re
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from anisotropy_engine.repair import RepairChange, RepairSweep, preview_change as preview_repair_change, repair_from_dict, sweep_repair
from anisotropy_engine.repair.changes import STATED_PATHS, Stated
from anisotropy_engine.wing import analyze_wing, wing_from_dict
from anisotropy_engine.wing.changes import PlyChange, change_wing, preview_change
from anisotropy_api import access, main
from anisotropy_api import planner_kinds as kinds
from anisotropy_api import safety_words
from anisotropy_api import setup_tools as tools
from anisotropy_api.planner import MAX_QUESTION
from anisotropy_api.coupon_jobs import CouponJobs
from anisotropy_api.main import ENQUEUE_HEADER, RUN_ID_HEADER, SOLVER_ABSENT, STALE_WING, app, job_recorder
from anisotropy_api.records import STALE_REPAIR
from anisotropy_api.settings import ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, DATABASE_VARIABLE, RECORDING_VARIABLE, AccessSettings

import repair_card_reader
import wing_card_reader
from access_tokens import AUDIENCE, EMAIL, TEAM, key_for, service_token, token
from conftest import TEST_URL, needs_test_database, instructions
from memory_store import MemoryStore
from test_planner import GOOD, PLATE, calls, has_keys, project, scripted, whole
from test_repairs_api import close
from test_repairs_api import example as repair_example
from test_wings_api import capped
from schema_limits import assert_within_limits
from test_wings_api import example as wing_example

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "planner"
WRITE = "ANISOTROPY_WRITE_PLANNER_FIXTURES"
REPAIR_FIXTURES = ROOT / "tests" / "fixtures" / "repair"
PLANS = "/v1/workspace/repair-plans"

WING_ASK = "add 2 0-degree plies to the spar caps and run the check"  # the founder's
REPAIR_ASK = "find the smallest repair that stays elastic at 300 N/mm, then solve it"  # the founder's


def repair() -> dict:
    """The example repair with a thinner, stronger adhesive: the example itself keeps no step length elastic at 300 N/mm, so its sweep
    picks nothing there; this one's picks 4 mm."""
    return repair_example(adhesive__thickness=0.12, adhesive__shear_strength=36.0)


def args(names: tuple[str, ...], **given) -> dict:
    """A step's arguments as the schema has the model write them: every one, null where the tool takes none."""
    return {name: given.get(name) for name in names}


def wing_step(tool: str, quote: str, **given) -> dict:
    return {"tool": tool, "args": args(kinds.WING_ARGS, **given), "quote": quote}


def repair_step(tool: str, quote: str, **given) -> dict:
    return {"tool": tool, "args": args(kinds.REPAIR_ARGS, **given), "quote": quote}


def plan(*steps, question=None, unread=()) -> dict:
    return {"steps": list(steps), "question": question, "unread": list(unread)}


WING_GOOD = plan(wing_step("add_plies", "add 2 0-degree plies to the spar caps", part="spar_caps", angle="0", count="2"),
                 wing_step("check", "run the check"))
REPAIR_GOOD = plan(repair_step("sweep", "find the smallest repair that stays elastic at 300 N/mm", quantity="step_length", load="300",
                               load_unit="N/mm"),
                   repair_step("use_pick", "the smallest repair"),
                   repair_step("solve", "then solve it"))


def _refusal(work) -> Exception:
    """The engine's refusal of a piece of work, raised as its own route would read it."""
    try:
        work()
    except kinds.REFUSALS as exc:
        return exc
    raise AssertionError("the engine took it")


def with_args(raw: dict, n: int, **changed) -> dict:
    """The plan with step n's arguments changed (n from 1)."""
    copied = json.loads(json.dumps(raw))
    copied["steps"][n - 1]["args"].update(changed)
    return copied


# ------------------------------------------------------------------------------------------- what the model is shown and asked for

def test_the_wings_and_the_repairs_schemas_stay_within_what_the_api_compiles():
    """At most 16 parameters of a union type and 24 optional ones over a schema, or the API refuses every request (`schema_limits`)."""
    for schema in (kinds.wing_schema(capped()), kinds.wing_schema(wing_example()), kinds.repair_schema()):
        assert_within_limits(schema)


def test_the_model_sees_the_wings_parts_and_the_repairs_quantities_and_never_their_titles():
    wing = capped()
    view = kinds.wing_view(WING_ASK, wing)
    assert view["sentence"] == WING_ASK and [tool["name"] for tool in view["tools"]] == list(kinds.WING_TOOLS)
    assert [part["part"] for part in view["wing"]["parts"]] == ["skin", "spar", "spar_caps"]
    assert view["wing"]["parts"][2]["half_stack"] == [0, 0, 45, -45, 0] and wing["title"] not in json.dumps(view)
    assert [part["part"] for part in kinds.wing_view(WING_ASK, wing_example())["wing"]["parts"]] == ["skin", "spar"], "no caps, none on offer"
    item = kinds.wing_schema(wing)["properties"]["steps"]["items"]
    assert item["properties"]["tool"]["enum"] == list(kinds.WING_TOOLS)
    assert item["properties"]["args"]["properties"]["part"]["anyOf"][0]["enum"] == ["skin", "spar", "spar_caps"]
    assert item["properties"]["args"]["required"] == list(kinds.WING_ARGS)

    shown = kinds.repair_view(REPAIR_ASK, repair())
    assert [tool["name"] for tool in shown["tools"]] == list(kinds.REPAIR_TOOLS) and repair()["title"] not in json.dumps(shown)
    quantities = {q["quantity"]: q for q in shown["repair"]["quantities"]}
    assert quantities["step_length"]["value"] == 12.5 and quantities["step_length"]["unit"] == "mm"
    assert shown["repair"]["patch"] == "flush" and "source" not in json.dumps(shown)
    schema = kinds.repair_schema()
    assert schema["properties"]["steps"]["items"]["properties"]["args"]["required"] == list(kinds.REPAIR_ARGS)
    assert "minimum" not in json.dumps(schema) and "maxItems" not in json.dumps(schema)  # structured outputs take neither


# ------------------------------------------------------------------------------------------- a wing's plan

def test_the_founders_wing_sentence_is_the_engines_change_and_the_check():
    checked = kinds.check_wing_plan(WING_GOOD, WING_ASK, capped())
    assert checked.ok and checked.question is None
    change = PlyChange(action="add_plies", part="spar_caps", angle=0, count=2, start=0, end=1)
    assert [(s["n"], s["role"], s["tool"], s["regions"]) for s in checked.steps] == [(1, "Setup", "add_plies", ["spar_caps"]), (2, "Solver", "check", [])]
    assert checked.steps[0]["line"] == preview_change(capped(), change)["words"], "the line is the engine's own sentence"
    assert checked.steps[0]["change"] == change.model_dump(mode="json") and checked.steps[1]["change"] is None
    assert kinds.changed_wing(capped(), checked.steps) == change_wing(capped(), change)
    assert kinds.changed_wing(capped(), checked.steps[1:]) is None, "a plan with no change leaves the wing as it is"


def test_a_wing_or_a_repair_worked_as_it_stands_while_the_sentence_asks_for_a_change_no_step_makes_is_refused():
    """Found on the live site, 2026-12-09: a wing with no spar caps was asked for plies on them and then its lowest margin; the plan
    listed the change as not on offer, worked the wing as it stood, and the answer was read as the changed wing's. As a coupon's plan
    (`planner.run_leaves_out`), a plan that works or answers with no change, while the sentence asks for one no step makes, is refused
    in words that name it; a change beside it, or nothing unread, leaves the plan as it was."""
    ask = "add 2 0-degree plies to the spar caps, then run the analysis and tell me the lowest margin"
    left = [{"quote": "add 2 0-degree plies to the spar caps", "reason": "not_offered"}]
    worked = plan(wing_step("analyze", "run the analysis"), wing_step("answer", "tell me the lowest margin", question="What is the lowest margin?"),
                  unread=left)
    assert kinds.check_wing_plan(worked, ask, wing_example()).reasons == [
        "the plan would run the setup as it stands, though the sentence asks for a change no step makes (“add 2 0-degree plies to the spar caps”)"]
    assert kinds.check_wing_plan(plan(*worked["steps"]), "run the analysis and tell me the lowest margin", wing_example()).ok
    ask = "paint the patch red, then solve it and tell me the peak shear stress in the bondline"
    answered = plan(repair_step("solve", "solve it"),
                    repair_step("answer", "tell me the peak shear stress in the bondline", question="What is the peak shear stress in the bondline?"),
                    unread=[{"quote": "paint the patch red", "reason": "not_offered"}])
    assert kinds.check_repair_plan(answered, ask, repair_example()).reasons == [
        "the plan would run the setup as it stands, though the sentence asks for a change no step makes (“paint the patch red”)"]
    assert kinds.check_repair_plan(plan(*answered["steps"]), "solve it and tell me the peak shear stress in the bondline", repair_example()).ok


def test_a_wing_number_not_in_the_sentence_is_refused():
    assert kinds.check_wing_plan(with_args(WING_GOOD, 1, count="4"), WING_ASK, capped()).reasons == [
        "step 1: 4 is not a number the sentence writes; a value is copied as written and the tools convert it"]
    assert kinds.check_wing_plan(with_args(WING_GOOD, 1, angle="90"), WING_ASK, capped()).reasons == [
        "step 1: 90 is not a number the sentence writes; a value is copied as written and the tools convert it"]
    assert kinds.check_wing_plan(with_args(WING_GOOD, 1, to="40"), WING_ASK, capped()).reasons == [
        "step 1: 40 is not a number the sentence writes; a value is copied as written and the tools convert it"]
    worded = "add two 0-degree plies to the spar caps from the root to 40% span"
    words = plan(wing_step("add_plies", "add two 0-degree plies to the spar caps from the root to 40% span", part="spar_caps", angle="0",
                           count="two", to="40"))
    kept = kinds.check_wing_plan(words, worded, capped())
    assert kept.ok and (kept.steps[0]["change"]["count"], kept.steps[0]["change"]["end"]) == (2, 0.4), "a count in words, a span in percent"


def test_an_unknown_part_and_a_change_after_the_check_are_refused():
    assert kinds.check_wing_plan(WING_GOOD, WING_ASK, wing_example()).reasons == [
        "step 1: spar_caps is not a part of this wing; it has skin, spar"]
    assert kinds.check_wing_plan(with_args(WING_GOOD, 1, part="ribs"), WING_ASK, capped()).reasons == [
        "step 1: ribs is not a part of this wing; it has skin, spar, spar_caps"]
    late = plan(WING_GOOD["steps"][1], WING_GOOD["steps"][0])
    assert kinds.check_wing_plan(late, WING_ASK, capped()).reasons == [
        "step 2: a change after the hand calculation or the check would not be in it: the changes come first"]
    twice = plan(*WING_GOOD["steps"], WING_GOOD["steps"][1])
    assert kinds.check_wing_plan(twice, WING_ASK, capped()).reasons == ["step 3: the plan runs the check once"]
    coupon = plan(wing_step("run", "run the check"))
    assert "'run' is not a tool on offer here" in kinds.check_wing_plan(coupon, WING_ASK, capped()).reasons[0]
    too_many = "take 12 0-degree plies out of the spar"
    removed = plan(wing_step("remove_plies", too_many, part="spar", angle="0", count="12"))
    refused = kinds.check_wing_plan(removed, too_many, capped()).reasons
    expected = str(_refusal(lambda: preview_change(capped(), PlyChange(action="remove_plies", part="spar", angle=0, count=12, start=0, end=1))))
    assert refused == [f"step 1: {expected}"], "the engine's own refusal: the spar has four 0° plies"


@pytest.mark.parametrize("words, given, ends", [
    ("from 0.2 to 0.6 of the half span", ("0.2", "0.6"), (0.2, 0.6)), ("from 0.5 to 1", ("0.5", "1"), (0.5, 1.0)),
    ("between 20 and 60%", ("20", "60"), (0.2, 0.6)), ("from 2 to 40%", ("2", "40"), (0.02, 0.4)), ("from 0.5% to 40%", ("0.5", "40"), (0.005, 0.4)),
    ("from 1 m to 1.5 m", ("1", "1.5"), (0.5, 0.75)), ("from 1 to 1.5 m", ("1 m", "1.5 m"), (0.5, 0.75)), ("from 500 mm to the tip", ("500", "tip"), (0.25, 1.0)),
    ("over the outer 30%", ("30", None), (0.7, 1.0)), ("from the root to 0.5 m from the tip", ("root", "0.5"), (0.0, 0.75)),
])
def test_a_stretch_of_the_wing_is_read_by_how_the_sentence_writes_it(words, given, ends):
    """ADR-0128 amendment 4: a percentage, a share of the span or a length on the wing's own half span (2 m here)."""
    ask = f"add 2 0-degree plies to the spar caps {words} and run the check"
    checked = kinds.check_wing_plan(plan(wing_step("add_plies", ask.removesuffix(" and run the check"), part="spar_caps", angle="0", count="2",
                                                   **{"from": given[0], "to": given[1]}), wing_step("check", "run the check")), ask, capped())
    assert checked.ok, checked.reasons
    change = checked.steps[0]["change"]
    assert (change["start"], change["end"]) == pytest.approx(ends)


@pytest.mark.parametrize("words, given, reason", [
    ("from 1 m to 3 m", ("1", "3"), "past the tip: the half span is 2 m"), ("from 2 ft to the tip", ("2", "tip"), "the other unit system"),
    ("from the root to 150%", ("root", "150"), "not on the half span"),
])
def test_a_place_off_the_wing_is_refused(words, given, reason):
    ask = f"add 2 0-degree plies to the spar caps {words} and run the check"
    checked = kinds.check_wing_plan(plan(wing_step("add_plies", ask.removesuffix(" and run the check"), part="spar_caps", angle="0", count="2",
                                                   **{"from": given[0], "to": given[1]}), wing_step("check", "run the check")), ask, capped())
    assert not checked.ok and any(reason in r for r in checked.reasons), checked.reasons


def test_a_ply_step_goes_the_way_its_words_say_and_both_signs_of_an_angle_are_planned():
    def made(ask: str, *steps):
        return kinds.check_wing_plan(plan(*steps, wing_step("check", "run the check")), f"{ask} and run the check", capped())
    out = "remove 2 0-degree plies from the spar caps"
    wrong = made(out, wing_step("add_plies", out, part="spar_caps", angle="0", count="2"))
    assert any("use remove_plies" in r for r in wrong.reasons)
    by_adding = "reduce the skin stress by adding 2 0-degree plies to the skin"
    assert any("use add_plies" in r for r in made(by_adding, wing_step("remove_plies", by_adding, part="skin", angle="0", count="2")).reasons)
    assert made(by_adding, wing_step("add_plies", by_adding, part="skin", angle="0", count="2")).ok
    both = "add 2 ±45 plies to the skin"
    plus, minus = (wing_step("add_plies", both, part="skin", angle=a, count="2") for a in ("45", "-45"))
    assert any("both signs" in r for r in made(both, plus).reasons)
    assert made(both, plus, minus).ok


def test_a_wing_or_repair_problem_stated_whole_is_seen_and_checked_whole():
    for ask, view, check, good, model in ((WING_ASK, kinds.wing_view, kinds.check_wing_plan, WING_GOOD, capped()),
                                          (REPAIR_ASK, kinds.repair_view, kinds.check_repair_plan, REPAIR_GOOD, repair())):
        long = whole(ask)
        assert view(long, model)["sentence"] == long
        assert check(good, long, model).steps == check(good, ask, model).steps != []


# ------------------------------------------------------------------------------------------- a repair's plan

def test_the_founders_repair_sentence_is_a_sweep_its_own_pick_and_the_solve():
    checked = kinds.check_repair_plan(REPAIR_GOOD, REPAIR_ASK, repair())
    assert checked.ok, checked.reasons
    found = sweep_repair(repair(), RepairSweep(quantity="step_length", load=300, load_unit="N/mm"))
    pick = found["rows"][found["pick"]]
    assert pick["value"] == 4.0 and pick["elastic"] is True and found["picked"]["steps"]["length"] == 4.0
    assert [(s["role"], s["tool"]) for s in checked.steps] == [("Solver", "sweep"), ("Geometry", "use_pick"), ("Solver", "solve")]
    sweep, use, solve = checked.steps
    assert sweep["line"] == "Sweep the step length, picking by its rule the smallest repair whose adhesive is still elastic at 300 N/mm"
    assert sweep["change"] == RepairSweep(quantity="step_length", load=300, load_unit="N/mm").model_dump(mode="json")
    assert use["line"] == "Use the sweep's pick: the step length goes from 12.5 mm to 4 mm."
    assert use["change"] == {"action": "set", "quantity": "step_length", "value": pick["value"], "unit": None, "count": None, "angles": None}
    assert solve["line"] == "Solve the slice of the repair as it then stands, and hold the sweep's pick to the load it names"
    assert solve["change"] == {"cut_faces": "open"}


@pytest.mark.parametrize("sentence", [
    "find the smallest repair that stays elastic at 150 N/mm with a factor of safety of 2, then solve it",
    "The factor of safety is 2. find the smallest repair that stays elastic at 150 N/mm, then solve it",
    "find the smallest repair that stays elastic at 150 N/mm, then solve it. Use a factor of safety of 2."])
def test_a_factor_of_safety_is_read_in_code_and_held_by_the_sweep_and_its_pick(sentence):
    """ADR-0136 amendment 14: 150 N/mm at a factor of 2 picks what 300 N/mm picks, and the factor's words are read, wherever they stand."""
    steps = [repair_step("sweep", "find the smallest repair that stays elastic at 150 N/mm", quantity="step_length", load="150", load_unit="N/mm"),
             repair_step("use_pick", "the smallest repair"), repair_step("solve", "then solve it")]
    unread = [{"quote": quote, "reason": "not_offered"} for quote in ("with a factor of safety of 2", "The factor of safety is 2.", "Use a factor of safety of 2") if quote in sentence]
    for left in (unread, []):
        checked = kinds.check_repair_plan(plan(*steps, unread=left), sentence, repair())
        assert checked.reasons == [] and checked.unread == [], checked.reasons
        sweep, use, solve = checked.steps
        assert sweep["change"]["factor"] == 2 and sweep["change"]["load"] == 150
        assert sweep["line"].endswith("whose adhesive is still elastic at 150 N/mm times the factor of safety of 2")
        assert use["line"] == "Use the sweep's pick: the step length goes from 12.5 mm to 4 mm.", "the pick of 300 N/mm"
        assert solve["line"].endswith("hold the sweep's pick to the load it names times the factor of safety")


SMALLEST = repair_step("sweep", "find the smallest repair that stays elastic at 150 N/mm", quantity="step_length", load="150", load_unit="N/mm")
NAMED_FACTORS = json.loads((Path(__file__).parents[2] / "tests/fixtures/repair/factor-phrases.json").read_text())


@pytest.mark.parametrize("named", [row["message"] for row in NAMED_FACTORS if row["factor"] == "named"])
def test_a_sweep_whose_factor_is_not_read_asks_for_it_plans_nothing_and_goes_on_with_the_answer(named):
    """ADR-0136 amendment 14: every row and the pick hang on the factor, so none is worked while it is not read, and "2" to the question
    settles it, whatever the sentence names: the page writes the settling sentence after the one it asked about."""
    asked = f"find the smallest repair that stays elastic at 150 N/mm. {named}"
    checked = kinds.check_repair_plan(plan(SMALLEST, repair_step("use_pick", "the smallest repair")), asked, repair())
    assert (checked.steps, checked.reasons, checked.question) == ([], [], safety_words.WHICH_FACTOR)
    for reply, factor in (("Count a factor of safety of 2 and no other.", 2), ("Count no factor of safety.", None)):
        settled = kinds.check_repair_plan(plan(SMALLEST), f"{asked}. {reply}", repair())
        assert settled.question is None
        if settled.steps:
            assert settled.steps[0]["change"].get("factor") == factor and settled.steps[0]["change"]["load"] == 150
        else:
            assert settled.reasons, "words that ask for more than the factor refuse the plan, and are named"


def test_the_words_beside_a_settled_factor_are_read_and_a_further_change_is_not():
    settle = "Count a factor of safety of 2 and no other."
    asked = "find the smallest repair that stays elastic at 150 N/mm with a safety factor of 2 on the adhesive and 1.5 on the plies"
    for quote in ("with a safety factor of 2 on the adhesive and 1.5 on the plies", "1.5 on the plies", settle):
        kept = kinds.check_repair_plan(plan(SMALLEST, unread=[{"quote": quote, "reason": "not_offered"}]), f"{asked}. {settle}", repair())
        assert kept.reasons == [] and kept.steps[0]["change"]["factor"] == 2, (quote, kept.reasons)
    for more, quote in ((" and make the patch wider", "make the patch wider"), (" at twice the load", "at twice the load"), (" and a 9 mm patch", "a 9 mm patch")):
        left = kinds.check_repair_plan(plan(SMALLEST, unread=[{"quote": quote, "reason": "not_offered"}]), f"{asked}{more}. {settle}", repair())
        assert left.steps == [] and quote in " ".join(left.reasons), more


def test_a_factors_figure_is_never_the_load_of_a_sweep_and_one_not_read_is_asked_for():
    sentence = "find the smallest repair that stays elastic with a factor of safety of 2"
    as_load = kinds.check_repair_plan(plan(repair_step("sweep", "find the smallest repair that stays elastic", quantity="step_length", load="2")), sentence, repair())
    assert as_load.reasons == ["step 1: 2 is not a number the sentence writes; a value is copied as written and the tools convert it"]
    alone = kinds.check_repair_plan(plan(repair_step("sweep", "find the smallest repair that stays elastic", quantity="step_length")), sentence, repair())
    assert alone.reasons == [] and alone.steps[0]["line"] == "Sweep the step length, with the load each allows at the factor of safety of 2"
    named = "find the smallest repair that stays elastic at 300 N/mm with a 50 % margin"
    left = kinds.check_repair_plan(plan(repair_step("sweep", "find the smallest repair that stays elastic at 300 N/mm", quantity="step_length", load="300", load_unit="N/mm"),
                                        repair_step("use_pick", "the smallest repair"), unread=[{"quote": "with a 50 % margin", "reason": "not_offered"}]), named, repair())
    assert left.steps == [] and left.question == safety_words.WHICH_FACTOR, "a margin is no factor of safety, and no size is picked without knowing which is meant"
    more = "find the smallest repair that stays elastic at 150 N/mm. Use a factor of safety of 2 and make the patch wider."
    kept = kinds.check_repair_plan(plan(repair_step("sweep", "find the smallest repair that stays elastic at 150 N/mm", quantity="step_length", load="150", load_unit="N/mm")), more, repair())
    assert kept.reasons and "make the patch wider" in kept.reasons[0], "only the factor's own words are taken as read"


@pytest.mark.parametrize("said, load, unit, owed", [
    ("Set the load to 120 N/mm with a factor of safety of 1.5 and solve the slice.", "120", "N/mm", True),
    ("Set the load to 120 N/mm with a factor of safety of 1.5 and solve the slice.", "1.5", None, False),
    ("Set the load to 120 N/mm with a factor of safety of 1.5 and solve the slice.", "1.5", "N/mm", False),  # the unit written beside another number
    ("Use 1.5 each for heat and for the fitting as a factor of safety and solve the slice.", "1.5", None, False),
    ("Set the load to 1.5 kN/mm with a factor of safety of 1.5 and solve the slice.", "1.5", "kN/mm", True),
    ("Set the load to 1.5 kN/mm with a factor of safety of 1.5 and solve the slice.", "1.5", None, False),
    ("Set the load to 130. Use a factor of safety of 1.5 and solve the slice.", "130", None, True),
    ("Allow 1.5 for heat, set the load to 120 N/mm and solve the slice.", "1.5", None, False),
    ("Set the load to 800 lb./in. with SF 2 and solve the slice.", "800", "lb./in.", True),
    ("Set the load to 800 lb/in, reserve factor 2, and solve the slice.", "2", "lb/in", False),
    ("Set the load to 2 and solve the slice.", "2", None, True),  # no factor is spoken of, so nothing changes
])
def test_a_factor_never_passes_as_a_load_in_a_plan(said, load, unit, owed):
    """By the page's own rule (lib/repair-load.ts), wherever a step takes a load: set, described, or the one a sweep picks at (ADR-0136 amendment 14)."""
    tried = {"set": kinds._repair_change("set", {"quantity": "load", "value": load, "unit": unit}, said),
             "describe": kinds._repair_change("describe", {"stated": [{"path": "applied.load", "value": load, "unit": unit}]}, said),
             "sweep": kinds._sweep({"quantity": "step_length", "load": load, "load_unit": unit}, said)}
    for tool, (change, reasons) in tried.items():
        assert (change is not None) == owed, (tool, reasons)
        assert owed or reasons, tool
    whole_plan = kinds.check_repair_plan(plan(repair_step("set", "solve the slice", quantity="load", value=load, unit=unit), repair_step("solve", "solve the slice")), said, repair())
    assert owed or (whole_plan.reasons and not whole_plan.steps), "a load that may be a factor plans nothing"


def test_a_sweep_takes_the_values_the_sentence_lists_and_no_other():
    ask = "Compare step lengths of 8, 10 and 15 mm"
    listed = plan(repair_step("sweep", "Compare step lengths of 8, 10 and 15 mm", quantity="step_length", values=["8", "10", "15"], unit="mm"))
    checked = kinds.check_repair_plan(listed, ask, repair())
    assert not checked.reasons, checked.reasons
    [sweep] = checked.steps
    assert sweep["line"] == "Sweep the step length at 8, 10 and 15 mm"
    assert sweep["change"] == RepairSweep(quantity="step_length", values=(8, 10, 15), unit="mm").model_dump(mode="json")
    invented = with_args(listed, 1, values=["8", "10", "12", "15"])
    assert any("12" in reason for reason in kinds.check_repair_plan(invented, ask, repair()).reasons), "a value the sentence does not have is refused"
    unsaid = with_args(listed, 1, unit=None)
    assert kinds.check_repair_plan(unsaid, ask, repair()).reasons, "a unit the sentence has is not left out"


def test_the_pick_is_the_sweeps_own_and_never_a_value_the_model_writes():
    given = with_args(REPAIR_GOOD, 2, quantity="step_length", value="300", unit="mm")
    assert kinds.check_repair_plan(given, REPAIR_ASK, repair()).reasons == [
        "step 2: the pick is the sweep's own: use_pick takes no value, and this one gives value, unit"]
    alone = plan(repair_step("use_pick", "the smallest repair"), repair_step("solve", "then solve it"))
    assert kinds.check_repair_plan(alone, REPAIR_ASK, repair()).reasons == [
        "step 1: use_pick takes the pick of the sweep just before it, and there is none"]
    unloaded = with_args(REPAIR_GOOD, 1, load=None, load_unit=None)
    assert kinds.check_repair_plan(unloaded, REPAIR_ASK, repair()).reasons == [
        "step 2: the sweep before it names no load, so it picks nothing: a pick is the smallest repair whose adhesive stays elastic at a load"]
    invented = plan(repair_step("set", "find the smallest repair", quantity="step_length", value="4", unit="mm"), repair_step("solve", "then solve it"))
    assert kinds.check_repair_plan(invented, REPAIR_ASK, repair()).reasons == [
        "step 1: 4 is not a number the sentence writes; a value is copied as written and the tools convert it"]
    nothing = kinds.check_repair_plan(REPAIR_GOOD, REPAIR_ASK, repair_example())  # the example keeps no step length elastic at 300 N/mm
    answer = sweep_repair(repair_example(), RepairSweep(quantity="step_length", load=300, load_unit="N/mm"))["answer"]
    assert nothing.reasons == [f"step 2: the sweep picks nothing to use: {' '.join(answer)}"] and answer[0].startswith("None of these keeps")


def test_a_repair_number_or_unit_not_in_the_sentence_and_a_solve_that_needs_a_value_are_refused():
    assert kinds.check_repair_plan(with_args(REPAIR_GOOD, 1, load="0.3", load_unit="kN/mm"), REPAIR_ASK, repair()).reasons == [
        "step 1: 0.3 is not a number the sentence writes; a value is copied as written and the tools convert it",
        "step 1: the unit kN/mm is not written in the sentence"]
    assert kinds.check_repair_plan(with_args(REPAIR_GOOD, 1, load_unit=None), REPAIR_ASK, repair()).reasons == [
        "step 1: the sentence writes 300 N/mm, and the step gives it with no unit"]
    loose = repair()
    loose["adhesive"].pop("poisson")
    asked = kinds.check_repair_plan(REPAIR_GOOD, REPAIR_ASK, loose)  # a value the sentence does not name either: asked back, the steps
    assert asked.ok and asked.question == (  # read kept beside the question (ADR-0144 amendment 7, as built)
        "The solve of the slice needs: the adhesive's Poisson's ratio, which the sentence does not give. What is it?")
    assert [step["tool"] for step in asked.steps] == [step["tool"] for step in REPAIR_GOOD["steps"][:2]]
    assert kinds.check_repair_plan(REPAIR_GOOD, REPAIR_ASK + " with a Poisson's ratio of 0.3", loose).reasons == [
        "step 3: The solve of the slice needs: the adhesive's Poisson's ratio."]
    after = plan(*REPAIR_GOOD["steps"], repair_step("sweep", "find the smallest repair", quantity="bondline"))
    assert kinds.check_repair_plan(after, REPAIR_ASK, repair()).reasons == [
        "step 4: a change or a sweep after the solve, the bond or the plies' run would not be in it: they come first"]


DESCRIBE_ASK = ("Make the laminate glass-epoxy plies 0.2 mm thick, E = 20 GPa and Poisson's ratio 0.25 in its plane, six plies, cut in "
                "three steps of 10 mm, with the adhesive's allowable shear stress at 4,500 psi, and what load does it stay elastic to?")


def entry(path: str, value: str, unit: str = "") -> dict:
    return {"path": path, "value": value, "unit": unit}


DESCRIBED = [entry("parent.name", "glass-epoxy"), entry("parent.ply_thickness", "0.2", "mm"), entry("parent.E", "20", "GPa"),
             entry("parent.nu", "0.25"), entry("parent.plies", "six"), entry("steps.count", "three"), entry("steps.length", "10", "mm"),
             entry("adhesive.shear_strength", "4,500", "psi")]
DESCRIBE_GOOD = plan(repair_step("describe", "Make the laminate glass-epoxy plies 0.2 mm thick", stated=DESCRIBED),
                     repair_step("answer", "what load does it stay elastic to?", question="What load does the adhesive stay elastic to?"))


def test_a_repair_described_in_words_is_one_step_the_engine_writes_and_an_answer_may_follow_it():
    checked = kinds.check_repair_plan(DESCRIBE_GOOD, DESCRIBE_ASK, repair())
    assert checked.ok, checked.reasons
    describe, answer = checked.steps
    assert (describe["role"], describe["tool"], answer["role"], answer["tool"]) == ("Setup", "describe", "Report", "answer")
    assert describe["line"] == (
        "The laminate: glass-epoxy, isotropic in its plane: E 20 GPa (20,000 MPa), ν 0.25, G12 8,000 MPa worked as E / 2 (1 + ν), 0.2 mm thick; "
        "six plies at 0°, an isotropic ply's angle changing nothing. Three steps of one ply, each 10 mm wider all round than the one below it. "
        "The adhesive: shear modulus 1,000 MPa, bondline 0.12 mm, shear strength 4,500 psi (31.03 MPa), Poisson's ratio 0.35, peel strength 40 MPa. "
        "Not used, as given for the material before: the laminate, nu23 0.45, fibre tension energy 80 N/mm, fibre compression energy 80 N/mm, matrix tension energy 0.3 N/mm, matrix shear energy 0.8 N/mm.")
    change = RepairChange(**describe["change"])
    assert change.action == "describe" and change.stated[-1] == Stated(path="adhesive.shear_strength", value=4500.0, unit="psi")
    left = preview_repair_change(repair(), change)["repair"]
    assert left["parent"]["layup"] == [0.0] * 6 and left["steps"] == {"count": 3, "length": 10.0}
    view = kinds.repair_view(DESCRIBE_ASK, repair())
    assert view["repair"]["materials"] == {"parent": {"material": "the library's im7-8552", "plies": 8, "weave": "tape", "ply_thickness": "0.18288 mm"},
                                           "patch": None, "cover": {"material": "the laminate's", "plies": 1, "weave": None, "ply_thickness": "0.18288 mm"}}
    assert view["repair"]["panel"] == {"shape": "round", "held": "flat", "gauge": None, "gauge_face": None}  # only a strip is gripped (ADR-0219)
    assert {p["path"] for p in view["paths"]} == set(STATED_PATHS) - {"adhesive.library"} and "glass" not in json.dumps(view["repair"])  # that one only where typical values are asked for (ADR-0240)


def test_the_bond_is_followed_only_when_the_sentence_asks_past_the_adhesives_elastic_limit():
    # ADR-0144 amendment 6: the load where the adhesive's shear reaches its allowable is the hand calculation's own answer, and a finite
    # element check of it is the solve of the slice; a bond step for it is refused, so the model's second try drops it
    ask = "steps of 12 mm, a bondline 0.15 mm thick, the load where the adhesive's shear stress reaches its allowable, and a finite element check"
    stated = [entry("steps.length", "12", "mm"), entry("adhesive.thickness", "0.15", "mm")]
    describe = repair_step("describe", "steps of 12 mm, a bondline 0.15 mm thick", stated=stated)
    overreach = kinds.check_repair_plan(plan(describe, repair_step("bond", "the load where the adhesive's shear stress reaches its allowable")),
                                        ask, repair())
    assert overreach.reasons == [f"step 2: {kinds.NO_BOND_ASKED}"]
    checked = kinds.check_repair_plan(plan(describe, repair_step("solve", "a finite element check")), ask, repair())
    assert checked.ok, checked.reasons
    assert [step["tool"] for step in checked.steps] == ["describe", "solve"]
    for asked in ("add a step and follow the bond", "add a step, then tell me where it lets go", "add a step: where does the bond soften?",
                  "add a step and give me its ultimate load"):
        assert kinds.PAST_ELASTIC.search(asked), asked
    assert not kinds.PAST_ELASTIC.search("the joint's elastic strength: the load at which the adhesive's shear stress reaches its allowable")
    answered = kinds.check_repair_plan(plan(describe, repair_step("answer", "the load where the adhesive's shear stress reaches its allowable",
                                                                  question="What is the load where the adhesive's shear stress reaches its allowable?")),
                                       ask, repair())
    assert answered.ok and [step["tool"] for step in answered.steps] == ["describe", "answer"], "the hand calculation answers it after the change"


def test_the_plies_are_carried_only_past_the_elastic_limit_once_after_the_changes_and_the_page_carries_them():
    # ADR-0144 amendment 8: the plies' run (ADR-0141) is planned as the bond is, only past the adhesive's elastic limit, once, after every
    # change and the sweep; the server leaves it to the page, which starts it as a job and reports it as it starts and ends
    ask = "steps of 12 mm, then carry the repair until it cannot hold the load and tell me what had failed"
    describe = repair_step("describe", "steps of 12 mm", stated=[entry("steps.length", "12", "mm")])
    carried = repair_step("plies", "carry the repair until it cannot hold the load")
    checked = kinds.check_repair_plan(plan(describe, carried, repair_step("answer", "tell me what had failed", question="What had failed?")), ask, repair())
    assert checked.ok, checked.reasons
    assert [(s["role"], s["tool"]) for s in checked.steps] == [("Setup", "describe"), ("Solver", "plies"), ("Report", "answer")]
    assert checked.steps[1]["line"] == "Carry the repair until its plies and its bond cannot hold the load"
    assert "plies" in kinds.REPAIR_REPORTED and "plies" in kinds.REPORTED["repair"] and "plies" in kinds.REPAIR_RUNS
    elastic = kinds.check_repair_plan(plan(describe, repair_step("plies", "steps of 12 mm")), "steps of 12 mm and what load does it stay elastic to",
                                      repair())
    assert elastic.reasons == [f"step 2: {kinds.NO_PLIES_ASKED}"]
    assert kinds.check_repair_plan(plan(describe, carried, carried), ask, repair()).reasons == [
        "step 3: the plan carries the repair until it cannot hold the load once"]
    assert kinds.check_repair_plan(plan(carried, describe), ask, repair()).reasons == [
        "step 2: a change or a sweep after the solve, the bond or the plies' run would not be in it: they come first"]
    for asked in ("carry it until it cannot hold the load", "what does it carry until it can't hold any more?", "does the bond or the plies fail first?",
                  "show me the ply damage", "where do the plies crack?", "what is its ultimate load?"):
        assert kinds.PAST_ELASTIC.search(asked), asked
    for elastic_only in ("set the damage to 20 mm", "what load does the adhesive stay elastic to?", "how many plies does each step cut?"):
        assert not kinds.PAST_ELASTIC.search(elastic_only), elastic_only


def test_a_pushed_repair_is_asked_back_and_never_followed_to_its_end():
    # the runs that follow a repair to its end raise a pull (ADR-0141 amendment 11): under a push the plan asks which is wanted
    for tool, ask in (("plies", "carry it until it cannot hold the load"), ("bond", "follow the bond until it lets go")):
        pushed = {**repair_example(), "applied": {"load": -100}}
        asked = kinds.check_repair_plan(plan(repair_step(tool, ask)), ask, pushed)
        assert asked.question is not None and asked.question.endswith(kinds.PULL_OR_PUSH), asked.reasons
        assert "a pull, since this run follows a pull alone" in asked.question
        assert kinds.check_repair_plan(plan(repair_step(tool, ask)), ask, {**pushed, "applied": {"load": 100}}).question is None


def test_a_repair_in_a_laminate_that_shears_as_it_is_pulled_is_asked_back_and_never_followed_to_its_end():
    # both runs keep the laminate from shearing (ADR-0141 amendment 12): the plan asks for another layup or the elastic answer
    for tool, ask in (("plies", "carry it until it cannot hold the load"), ("bond", "follow the bond until it lets go")):
        one_way = {**repair_example(), "parent": {**repair_example()["parent"], "layup": [45] * 8}}
        asked = kinds.check_repair_plan(plan(repair_step(tool, ask)), ask, one_way)
        assert asked.question is not None and asked.question.endswith(kinds.ANOTHER_LAYUP), asked.reasons
        assert "a balanced laminate, with as many plies at each angle as at its opposite" in asked.question


def test_a_plies_run_on_a_new_laminate_waits_for_its_strengths_and_the_laminate_is_made():
    # a laminate described in words has no strengths or fracture energies, and no message states them: the laminate is made, the run left out and
    # said so (ADR-0136 amendment 19), never carrying another material's values over
    ask = DESCRIBE_ASK.replace(", and what load does it stay elastic to?", ", then carry it until it cannot hold the load")
    described = repair_step("describe", "Make the laminate glass-epoxy plies 0.2 mm thick", stated=DESCRIBED)
    asked = kinds.check_repair_plan(plan(described, repair_step("plies", "carry it until it cannot hold the load")), ask, repair())
    assert asked.ok and asked.question is None, asked.reasons
    assert [step["tool"] for step in asked.steps] == ["describe"] and asked.unread[-1] == {"quote": "carry it until it cannot hold the load", "reason": kinds.NO_STRENGTHS}


def test_a_question_back_may_name_a_plys_thickness_the_repair_was_shown_with():
    # a flush patch's plies are as thick as the laminate's: the model is shown each material's ply thickness in the repair's units, so
    # the question back that names the rule may write it (ADR-0144 amendment 6); a number the view never showed is still refused
    materials = kinds.repair_view(REPAIR_ASK, repair())["repair"]["materials"]
    thickness = materials["parent"]["ply_thickness"]
    assert thickness.endswith(" mm") and materials["patch"] is None, materials  # the patch is the laminate's plies until said
    ask = "The patch is aluminium plies 0.2 mm thick, isotropic, E 70 GPa and Poisson's ratio 0.33"
    asked = f"A flush patch's plies must be as thick as the laminate's, {thickness}: make the plies {thickness} thick, or bond the patch on top?"
    assert kinds.check_repair_plan(plan(question=asked), ask, repair()).question == asked
    stray = kinds.check_repair_plan(plan(question="Make the plies 0.25 mm thick, or bond the patch on top?"), ask, repair())
    assert stray.question is None and stray.reasons == ["the question back writes 0.25, which the sentence does not"]
    # the model is told the limit the server checks, so a question back that names the rule and both ways forward is not refused for
    # its length alone (the real-model check of 2026-12-08)
    assert f"at most {MAX_QUESTION} characters" in kinds.REPAIR.instructions and len(asked) <= MAX_QUESTION
    long = kinds.check_repair_plan(plan(question=f"{asked[:-1]}, {'or keep the laminate as it is and say so, ' * 4}or something else?"), ask, repair())
    assert long.question is None and long.reasons == [f"the question back is longer than {MAX_QUESTION} characters"]
    unread = {**repair(), "units": "US"}  # the same numbers in inches: a repair the engine refuses shows no thickness rather than a guess
    with pytest.raises(ValueError):
        repair_from_dict(unread)
    assert "ply_thickness" not in kinds.repair_view(REPAIR_ASK, unread)["repair"]["materials"]["parent"]


def test_a_description_writes_only_the_sentences_numbers_units_words_and_the_librarys_materials():
    def reasons(*stated, tool="describe", ask=DESCRIBE_ASK):
        return kinds.check_repair_plan(plan(repair_step(tool, "Make the laminate glass-epoxy plies 0.2 mm thick", stated=list(stated))), ask,
                                       repair()).reasons
    assert reasons(entry("parent.E", "21", "GPa")) == [
        "step 1: 21 is not a number the sentence writes; a value is copied as written and the tools convert it"]
    assert reasons(entry("parent.E", "20", "Msi")) == ["step 1: the unit Msi is not written in the sentence"]
    assert reasons(entry("parent.ply_thickness", "0.2")) == ["step 1: the sentence writes 0.2 mm, and the step gives it with no unit"]
    assert reasons(entry("parent.name", "carbon")) == ["step 1: the laminate's typed material's name 'carbon' is not words the sentence writes"]
    assert reasons(entry("kind", "bonded")) == ["step 1: whether the patch is flush or bonded on top is one of flush, external, not 'bonded'"]
    assert reasons(entry("steps.count", "four")) == ["step 1: the number of steps 'four' is not written in the sentence"]
    assert reasons(entry("parent.nu", "0.25", "MPa")) == ["step 1: the laminate's Poisson's ratio takes no unit"]
    assert reasons(entry("parent.library", "glass-epoxy")) == [
        "step 1: glass-epoxy is not a material in the library; a material not in it is typed by its constants"]
    assert reasons(entry("parent.E", "20", "GPa"), tool="set") == ["step 1: only a description states values; this step's are an empty list"]
    assert reasons() == ["step 1: a description states at least one value"]
    assert reasons(entry("parent.E", "20", "GPa")) == [
        "step 1: The laminate: a ply isotropic in its plane needs E and its Poisson's ratio, from which its shear modulus is worked; the "
        "description gives E alone"], "the engine's own words"
    library = "Lay up the laminate in IM7/8552 and solve it"
    assert kinds._library_id("IM7/8552") == "im7-8552"
    assert kinds.check_repair_plan(plan(repair_step("describe", "Lay up the laminate in IM7/8552", stated=[entry("parent.library", "IM7/8552")]),
                                        repair_step("solve", "solve it")), library, repair()).ok
    lone = plan(repair_step("answer", "what load does it stay elastic to?", question="What load does the adhesive stay elastic to?"))
    assert kinds.check_repair_plan(lone, DESCRIBE_ASK, repair()).reasons == [
        "step 1: an answer reads the result of a change worked by hand, the sweep, the solve, the bond or the plies' run, so it comes after one of them"]


PATCH_ASK = "The patch is aluminium plies 0.2 mm thick, isotropic, E 70 GPa and Poisson's ratio 0.33"


def test_what_the_reader_finds_missing_is_refused_in_the_offers_words_never_a_key():
    no_thickness = plan(repair_step("describe", "The patch is aluminium plies 0.2 mm thick", stated=[
        entry("patch.name", "aluminium"), entry("patch.isotropic", "in every direction"), entry("patch.E", "70", "GPa"), entry("patch.nu", "0.33")]))
    reasons = kinds.check_repair_plan(no_thickness, PATCH_ASK, repair()).reasons
    assert reasons == ["step 1: The patch's ply thickness is not stated"], "the offer's words for patch.ply_thickness, which the model reads too"
    stated = plan(repair_step("describe", "The patch is aluminium plies 0.2 mm thick", stated=[
        entry("patch.name", "aluminium"), entry("patch.isotropic", "in every direction"), entry("patch.E", "70", "GPa"), entry("patch.nu", "0.33"),
        entry("patch.ply_thickness", "0.2", "mm")]))
    assert kinds.check_repair_plan(stated, PATCH_ASK, repair()).reasons == [
        "step 1: The patch's plies must be as thick as the laminate's: each group of patch plies fills the step cut for it (patch 0.2 mm, "
        "laminate 0.1829 mm)"], "a flush patch's plies fill the cuts: the engine's own words"
    assert kinds.in_words("[parent] is missing: E2, nu12") == "The laminate's modulus across the fibres and the laminate's major Poisson's ratio are not stated"
    assert kinds.in_words("[adhesive] is missing: shear_strength") == "The adhesive's shear strength or allowable shear stress is not stated"
    assert kinds.in_words("The repair has no cover plies") == "The repair has no cover plies", "other reasons as they are"
    assert "ply thickness" in kinds.REPAIR_TOOL_WORDS["describe"][0] and '"plies ... thick"' in kinds.PATH_WORDS["patch.ply_thickness"]


def test_a_repairs_digest_is_the_same_description_through_the_browsers_json():
    stated = repair()
    assert kinds.repair_digest(stated) == kinds.repair_digest(json.loads(json.dumps(stated)))
    floated = json.loads(json.dumps(stated))
    floated["applied"]["load"] = float(floated["applied"]["load"])
    assert kinds.repair_digest(floated) == kinds.repair_digest(stated), "100.0 is 100"
    floated["applied"]["load"] += 1
    assert kinds.repair_digest(floated) != kinds.repair_digest(stated)


# ------------------------------------------------------------------------------------------- the routes

STAND_IN = r'''
"""A stand-in for the fea package's repair tools, which need CalculiX: the slice's solve answers the example's real solve
(tests/fixtures/repair/example-solve.json) and the bond the example's real bond (example-bond.json), whatever repair it is given, with
the cut faces it is given; what it was given is written down for the test."""
import json, pathlib, sys
stated = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
with open(SEEN, "a", encoding="utf-8") as seen:
    seen.write(json.dumps({"repair": stated, "options": sys.argv[2:]}) + "\n")
out = pathlib.Path(sys.argv[sys.argv.index("--out") + 1])
out.mkdir(parents=True)
solve = "--cut-faces" in sys.argv
kept = json.loads((pathlib.Path(FIXTURES) / ("example-solve.json" if solve else "example-bond.json")).read_text(encoding="utf-8"))
report = {"headline": kept["headline"], **kept["report"]}
if solve:
    report["model"]["cut_faces"] = sys.argv[sys.argv.index("--cut-faces") + 1]
(out / ("repair-solve.json" if solve else "repair-bond.json")).write_text(json.dumps(report), encoding="utf-8")
'''


@pytest.fixture
def kinds_api(empty_runs, monkeypatch, tmp_path):
    """The API behind Cloudflare Access with run records on, the job queue's front (a wing's check waits there for a solver), a
    stand-in for the repair tools, and no model until a test scripts one."""
    import anisotropy_api.main as main_module
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    monkeypatch.setenv(ACCESS_TEAM_DOMAIN_VARIABLE, TEAM)
    monkeypatch.setenv(ACCESS_AUDIENCE_VARIABLE, AUDIENCE)
    seen = tmp_path / "seen.jsonl"
    stand_in = tmp_path / "repair_tools.py"
    stand_in.write_text(STAND_IN.replace("SEEN", repr(str(seen)), 1).replace("FIXTURES)", f"{str(REPAIR_FIXTURES)!r})", 1), encoding="utf-8")
    for name in ("repair_model_command", "repair_bond_command"):
        monkeypatch.setattr(main_module, name, lambda: [sys.executable, str(stand_in)])
    from anisotropy_api.assistant import TemplateAssistant
    with TestClient(app, headers={"X-Anisotropy-Actor": "browser", access.HEADER: token()}) as client:
        app.state.access_verifier = access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for)
        jobs = CouponJobs([sys.executable, "-c", "pass"], job_recorder(app), tmp_path / "jobs", store=MemoryStore(), table=empty_runs, role="queue")
        monkeypatch.setattr(app.state, "coupon_jobs", jobs, raising=False)
        monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
        yield SimpleNamespace(client=client, jobs=jobs, engine=empty_runs, seen=seen, main=main_module)


def solved(seen: Path) -> list[dict]:
    """What the stand-in was given, in order."""
    return [json.loads(line) for line in seen.read_text(encoding="utf-8").splitlines()] if seen.exists() else []


def run_of(engine, run_id: str):
    with engine.connect() as connection:
        return connection.execute(text("SELECT endpoint, status, inputs, response, llm_provider FROM runs WHERE id = :id"), {"id": run_id}).one()


_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def fixed(body: dict) -> dict:
    """An answer as the contract keeps it: each id another fixed one by its order, and each time one time, so the file holds still."""
    ids: dict[str, str] = {}

    def walk(value):
        if isinstance(value, dict):
            return {key: walk(item) for key, item in value.items()}
        if isinstance(value, list):
            return [walk(item) for item in value]
        if isinstance(value, str) and _ID.match(value):
            return ids.setdefault(value, f"5d1f2c3a-7777-4888-9999-{len(ids) + 1:012d}")
        if isinstance(value, str) and _TIME.match(value):
            return "2026-11-26T09:00:00+00:00"
        return value

    return walk(body)


def contract(name: str, body: dict) -> dict:
    """The contract's file for this answer, written from it with ANISOTROPY_WRITE_PLANNER_FIXTURES=1, and held to it otherwise: the same
    keys and values (numbers to a part in a billion), every id and time aside, the engine's version, which moves with each release, and
    how long a hand calculation took (`seconds`), which differs each time."""
    path, ours = FIXTURES / name, fixed(body)
    if os.environ.get(WRITE) == "1":
        path.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assert path.exists(), f"no {name}: run these tests with {WRITE}=1"
    kept = json.loads(path.read_text(encoding="utf-8"))

    def aside(value):
        if isinstance(value, dict):
            return {key: aside(item) for key, item in value.items() if key not in ("engine_version", "seconds")}
        if isinstance(value, list):
            return [aside(item) for item in value]
        return value

    assert close(aside(ours), aside(kept)), f"{name} is not this answer: if the change is meant, run these tests with {WRITE}=1"
    return kept


def a_wing_plan(client, pid: str, ask: str = WING_ASK, **headers):
    asked = client.post(f"/v1/projects/{pid}/plans", json={"ask": ask}, headers=headers)
    assert asked.status_code == 200, asked.text
    return asked


def a_repair_plan(client, stated: dict | None = None, ask: str = REPAIR_ASK, **headers):
    asked = client.post(PLANS, json={"ask": ask, "repair": repair() if stated is None else stated}, headers=headers)
    assert asked.status_code == 200, asked.text
    return asked


@needs_test_database
def test_a_wings_plan_is_kept_with_the_values_its_run_is_sent_and_the_solver_is_sent_those(kinds_api, monkeypatch):
    """ADR-0251: the run card is on the plan the API answers and keeps, and the approval sends the check the changed wing alone."""
    ask = "Add 2 0-degree plies to the spar caps near the root and run the check at a gross weight of 3000 N"
    scripted(monkeypatch, plan(wing_step("add_plies", "Add 2 0-degree plies to the spar caps near the root", part="spar_caps", angle="0", count="2"),
                               wing_step("check", "run the check at a gross weight of 3000 N")))
    client = kinds_api.client
    pid = project(client, {"wing": capped()}, kind="wing")
    body = a_wing_plan(client, pid, ask).json()
    contract("wing-plan-run-card.json", body)
    [changed] = body["run_card"]["changes"]
    assert changed["what"] == "Spar caps, all four" and changed["now"].endswith("along the whole half span")
    again = client.get(f"/v1/projects/{pid}/plans/{body['id']}").json()
    assert again["run_card"] == body["run_card"]
    approved = client.post(f"/v1/projects/{pid}/plans/{body['id']}/approve", json={"base": body["base"]})
    assert approved.status_code == 200, approved.text
    assert approved.json()["project"]["content"]["wing"] == kinds.changed_wing(capped(), body["steps"])
    with kinds_api.engine.connect() as connection:
        described = connection.execute(text("SELECT inputs FROM jobs ORDER BY started_at DESC LIMIT 1")).scalar_one()
    wrong, n = wing_card_reader.wrong_in(body["run_card"], *wing_from_dict(described["description"]))
    assert wrong == [] and n > 60, "the check's job holds the card's own values"


@needs_test_database
def test_the_founders_wing_example_end_to_end(kinds_api, monkeypatch):
    model = scripted(monkeypatch, WING_GOOD)
    client = kinds_api.client
    pid = project(client, {"wing": capped()}, kind="wing")
    asked = a_wing_plan(client, pid)
    body = asked.json()
    kept = contract("wing-plan-proposed.json", body)
    has_keys(body, kept)
    assert (body["state"], body["kind"], body["project"], body["ask"], body["writer"]) == ("proposed", "wing", pid, WING_ASK, "anthropic")
    assert body["base"] == tools.content_digest({"wing": capped()}) and body["requests_left"] == 29 and body["run_id"] == asked.headers[RUN_ID_HEADER]
    assert body["steps"] == kinds.check_wing_plan(WING_GOOD, WING_ASK, capped()).steps and body["done"] == [body["steps"][0]["line"]]
    [request] = model.asked
    assert instructions(request) == kinds.WING.instructions and request["output_config"]["format"]["schema"] == kinds.wing_schema(capped())
    shown = request["messages"][0]["content"]
    assert "spar_caps" in shown and capped()["title"] not in shown and EMAIL not in shown and pid not in shown  # R-11
    [call] = calls(kinds_api.engine)
    assert (call.feature, call.user_email, str(call.run_id)) == ("plan_steps", EMAIL, body["run_id"])
    with kinds_api.engine.connect() as connection:  # the words its model was given (ADR-0185 amendment 4)
        named = connection.execute(text("SELECT planner, planner_version, agents FROM agent_plans WHERE id = :id"), {"id": body["id"]}).one()
    assert tuple(named) == tuple(kinds.WING.record().values())

    approved = client.post(f"/v1/projects/{pid}/plans/{body['id']}/approve", json={"base": body["base"]})
    assert approved.status_code == 200, approved.text
    done = approved.json()
    kept = contract("wing-approve.json", done)
    has_keys(done, kept)
    for part in ("plan", "project"):
        has_keys(done[part], kept[part])
    change = PlyChange(**body["steps"][0]["change"])
    assert done["project"]["content"]["wing"] == change_wing(capped(), change), "the project's wing is the engine's change of it"
    assert client.get(f"/v1/projects/{pid}").json()["content"]["wing"] == change_wing(capped(), change)
    assert done["version"] is None and done["job"] is None and done["check"] is None, "a wing's versions are the browser's (ADR-0122)"
    [run] = done["runs"]
    job = run["answer"]
    assert (run["n"], run["tool"], job["state"]) == (2, "check", "queued") and done["plan"]["job"] == job["job_id"]
    assert approved.headers["Location"] == f"/v1/wings/checks/{job['job_id']}" and approved.headers[ENQUEUE_HEADER] == job["job_id"]
    listed = client.get(f"/v1/projects/{pid}").json()["jobs"]
    assert [(j["job_id"], j["state"]) for j in listed] == [(job["job_id"], "queued")], "the check is the project's"
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "running"] and done["plan"]["state"] == "running"
    record = run_of(kinds_api.engine, done["run_id"])
    assert record.endpoint == "/v1/projects/{project_id}/plans/{plan_id}/approve" and record.status == "solved"
    assert record.response["runs"] == [{"n": 2, "tool": "check", "answer": {"job_id": job["job_id"], "state": "queued", "message": job["message"]}}]

    again = client.post(f"/v1/projects/{pid}/plans/{body['id']}/approve", json={"base": body["base"]})
    assert again.status_code == 409, "approved once"
    server = client.post(f"/v1/projects/{pid}/plans/{body['id']}/steps/1", json={"state": "done"})
    assert server.status_code == 409 and "the server's to carry out" in server.json()["detail"]
    reported = client.post(f"/v1/projects/{pid}/plans/{body['id']}/steps/2", json={"state": "done", "note": "lowest margin 0.146 in case 6"})
    assert reported.status_code == 200 and reported.json()["state"] == "done" and reported.json()["steps"][1]["note"] == "lowest margin 0.146 in case 6"


@needs_test_database
def test_a_wing_worked_by_hand_answers_the_routes_own_answer_and_needs_no_solver(kinds_api, monkeypatch):
    ask = "add 2 0-degree plies to the spar caps and work it by hand"
    scripted(monkeypatch, plan(wing_step("add_plies", "add 2 0-degree plies to the spar caps", part="spar_caps", angle="0", count="2"),
                               wing_step("analyze", "work it by hand")))
    monkeypatch.setattr(app.state, "coupon_jobs", None)  # no solver here: the hand calculation runs all the same
    client = kinds_api.client
    pid = project(client, {"wing": capped()}, kind="wing")
    body = a_wing_plan(client, pid, ask).json()
    worked = []
    monkeypatch.setattr(main, "analyze_wing", lambda stated, envelope: worked.append((stated, envelope)) or analyze_wing(stated, envelope))
    done = client.post(f"/v1/projects/{pid}/plans/{body['id']}/approve", json={"base": body["base"]})
    assert done.status_code == 200, done.text
    wrong, n = wing_card_reader.wrong_in(body["run_card"], *worked[0])
    assert wrong == [] and n > 60, "the hand calculation is given the card's own values"
    [run] = done.json()["runs"]
    wing = done.json()["project"]["content"]["wing"]
    direct = client.post("/v1/wings/analyze", json={"wing": wing}).json()
    assert run["tool"] == "analyze" and set(run["answer"]) == {"engine_version", "wing", "report", "views", "situations", "skills"}
    timed = lambda report: {key: value for key, value in report.items() if key != "seconds"}  # noqa: E731 - how long it took differs
    assert run["answer"]["wing"] == wing and close(timed(run["answer"]["report"]), timed(direct["report"])), "the hand calculation of the changed wing"
    assert done.json()["plan"]["state"] == "done" and [s["state"] for s in done.json()["plan"]["steps"]] == ["done", "done"]
    record = run_of(kinds_api.engine, done.json()["run_id"])
    assert record.response["runs"][0]["answer"]["passes"] == direct["report"]["passes"] and "views" not in json.dumps(record.response)


@needs_test_database
def test_a_wing_changed_since_its_plan_is_not_changed_again(kinds_api, monkeypatch):
    scripted(monkeypatch, WING_GOOD)
    client = kinds_api.client
    pid = project(client, {"wing": capped()}, kind="wing")
    body = a_wing_plan(client, pid).json()
    assert client.post(f"/v1/projects/{pid}/plans/{body['id']}/approve", json={"base": "0" * 64}).status_code == 409
    edited = {**capped(), "spar_caps": {"front_width": 0.05, "rear_width": 0.045, "half_stack": [0, 0, 45, -45, 0]}}
    assert client.put(f"/v1/projects/{pid}", json={"kind": "wing", "name": "Wing", "content": {"wing": edited}}).status_code == 200
    stale = client.post(f"/v1/projects/{pid}/plans/{body['id']}/approve", json={"base": body["base"]})
    assert stale.status_code == 409 and stale.json()["detail"] == STALE_WING
    assert client.get(f"/v1/projects/{pid}").json()["content"]["wing"] == edited and kinds_api.jobs.jobs == {}
    assert client.get(f"/v1/projects/{pid}/plans/{body['id']}").json()["state"] == "proposed"


@needs_test_database
def test_a_wing_check_past_the_days_analyses_stops_the_plan_at_its_step(kinds_api, monkeypatch):
    scripted(monkeypatch, WING_GOOD)
    monkeypatch.setattr(kinds_api.jobs, "per_day", 0)
    client = kinds_api.client
    pid = project(client, {"wing": capped()}, kind="wing")
    body = a_wing_plan(client, pid).json()
    done = client.post(f"/v1/projects/{pid}/plans/{body['id']}/approve", json={"base": body["base"]})
    assert done.status_code == 200, done.text
    plan_now = done.json()["plan"]
    assert plan_now["state"] == "stopped" and [s["state"] for s in plan_now["steps"]] == ["done", "failed"] and plan_now["steps"][1]["note"]
    assert done.json()["runs"] == [] and plan_now["job"] is None


@needs_test_database
def test_a_wing_the_engine_cannot_read_is_not_planned(kinds_api, monkeypatch):
    model = scripted(monkeypatch, WING_GOOD)
    pid = project(kinds_api.client, {"wing": {**capped(), "units": "furlongs"}}, kind="wing")
    refused = kinds_api.client.post(f"/v1/projects/{pid}/plans", json={"ask": WING_ASK})
    assert refused.status_code == 422 and refused.json()["detail"].startswith("The wing cannot be read") and model.asked == []
    laminate = project(kinds_api.client, {"form": {"title": "a laminate"}}, kind="laminate")
    assert kinds_api.client.post(f"/v1/projects/{laminate}/plans", json={"ask": WING_ASK}).status_code == 422


@needs_test_database
def test_the_wing_cards_contract_a_change_worked_by_hand_checked_and_answered(kinds_api, monkeypatch):
    """The wing page's plan card (ADR-0144, step 5, page) is mocked from this plan: a change, the hand calculation, the check and an
    answer, proposed and approved."""
    ask = "add 2 0-degree plies to the spar caps, work it by hand, run the check and tell me the lowest margin"
    scripted(monkeypatch, plan(wing_step("add_plies", "add 2 0-degree plies to the spar caps", part="spar_caps", angle="0", count="2"),
                               wing_step("analyze", "work it by hand"), wing_step("check", "run the check"),
                               wing_step("answer", "tell me the lowest margin", question="What is the lowest margin?")))
    client = kinds_api.client
    pid = project(client, {"wing": capped()}, kind="wing")
    body = a_wing_plan(client, pid, ask).json()
    contract("wing-plan-answered.json", body)
    assert body["state"] == "proposed", body["reason"]
    assert [(s["role"], s["tool"]) for s in body["steps"]] == [("Setup", "add_plies"), ("Solver", "analyze"), ("Solver", "check"), ("Report", "answer")]
    assert body["steps"][3]["line"] == "Answer: what is the lowest margin?"
    approved = client.post(f"/v1/projects/{pid}/plans/{body['id']}/approve", json={"base": body["base"]})
    assert approved.status_code == 200, approved.text
    done = approved.json()
    contract("wing-approve-answered.json", done)
    analyze, check = done["runs"]
    assert (analyze["n"], analyze["tool"], check["n"], check["tool"]) == (2, "analyze", 3, "check")
    assert analyze["answer"]["wing"] == done["project"]["content"]["wing"], "the hand calculation is of the wing the plan leaves"
    assert check["answer"]["state"] == "queued" and done["plan"]["job"] == check["answer"]["job_id"]
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "done", "running", "planned"] and done["plan"]["state"] == "running"


@needs_test_database
def test_a_wing_plan_the_engine_cannot_make_is_refused_in_its_words(kinds_api, monkeypatch):
    """The wing page shows a refused plan's reason (ADR-0144, step 5, page): the engine's own words for the change it cannot make."""
    ask = "remove 2 90-degree plies from the skin and run the check"
    steps = plan(wing_step("remove_plies", "remove 2 90-degree plies from the skin", part="skin", angle="90", count="2"), wing_step("check", "run the check"))
    model = scripted(monkeypatch, steps, steps)
    client = kinds_api.client
    pid = project(client, {"wing": capped()}, kind="wing")
    body = a_wing_plan(client, pid, ask).json()
    contract("wing-plan-refused.json", body)
    assert (body["state"], body["kind"], body["steps"]) == ("refused", "wing", []) and len(model.asked) == 2, "asked again with the reasons, then refused"
    assert body["reason"] == "step 1: [0/45/-45/0]s has 0 plies at 90°: 2 cannot be taken out."
    assert client.get(f"/v1/projects/{pid}").json()["content"]["wing"] == capped(), "nothing changes"


@needs_test_database
def test_a_plans_sweep_and_its_solved_pick_are_held_to_the_factor_of_safety(kinds_api, monkeypatch):
    """ADR-0136 amendment 14: 150 N/mm at a factor of 2 gives the pick and the check of 300 N/mm, each in words that name the factor."""
    sentence = "The factor of safety is 2. find the smallest repair that stays elastic at 150 N/mm, then solve it"
    scripted(monkeypatch, plan(repair_step("sweep", "find the smallest repair that stays elastic at 150 N/mm", quantity="step_length", load="150", load_unit="N/mm"),
                               repair_step("use_pick", "the smallest repair"), repair_step("solve", "then solve it")))
    client = kinds_api.client
    body = a_repair_plan(client, ask=sentence).json()
    done = client.post(f"{PLANS}/{body['id']}/approve", json={"repair": repair(), "base": body["base"]}).json()
    sweep, solve = done["runs"]
    assert sweep["answer"]["target"] == 300 and sweep["answer"]["sweep"]["factor"] == 2 and done["repair"]["steps"]["length"] == 4.0
    assert "300 N/mm, the 150 N/mm named times the factor of safety of 2" in sweep["answer"]["answer"][0]
    assert "300 N/mm that keep the factor of safety of 2" in " ".join(solve["answer"]["check"]["words"])


@needs_test_database
def test_the_founders_repair_example_end_to_end(kinds_api, monkeypatch):
    model = scripted(monkeypatch, REPAIR_GOOD)
    client = kinds_api.client
    asked = a_repair_plan(client)
    body = asked.json()
    kept = contract("repair-plan-proposed.json", body)
    has_keys(body, kept)
    assert (body["state"], body["kind"], body["project"], body["ask"], body["writer"]) == ("proposed", "repair", None, REPAIR_ASK, "anthropic")
    assert body["base"] == kinds.repair_digest(repair()) and body["requests_left"] == 29 and body["run_id"] == asked.headers[RUN_ID_HEADER]
    assert body["steps"] == kinds.check_repair_plan(REPAIR_GOOD, REPAIR_ASK, repair()).steps
    assert body["done"] == [body["steps"][1]["line"]], "the pick is the plan's one change"
    [request] = model.asked
    assert instructions(request) == kinds.REPAIR.instructions and request["output_config"]["format"]["schema"] == kinds.repair_schema()
    assert repair()["title"] not in request["messages"][0]["content"] and EMAIL not in request["messages"][0]["content"]
    record = run_of(kinds_api.engine, body["run_id"])
    assert (record.endpoint, record.llm_provider) == (PLANS, "anthropic") and record.inputs["ask"] == REPAIR_ASK
    assert client.get(f"{PLANS}/{body['id']}").json()["steps"] == body["steps"]
    assert solved(kinds_api.seen) == [], "nothing runs before the approval"

    approved = client.post(f"{PLANS}/{body['id']}/approve", json={"repair": repair(), "base": body["base"]})
    assert approved.status_code == 200, approved.text
    done = approved.json()
    kept = contract("repair-approve.json", done)
    has_keys(done, kept)
    has_keys(done["plan"], kept["plan"])
    found = sweep_repair(repair(), RepairSweep(quantity="step_length", load=300, load_unit="N/mm"))
    assert done["repair"] == found["picked"] and done["repair"]["steps"]["length"] == 4.0, "the repair is the sweep's own pick"
    [given] = solved(kinds_api.seen)
    assert given["repair"] == found["picked"] and given["options"][-2:] == ["--cut-faces", "open"], "the slice solved is the pick"
    sweep, solve = done["runs"]
    assert (sweep["n"], sweep["tool"], solve["n"], solve["tool"]) == (1, "sweep", 3, "solve")
    assert close(sweep["answer"]["rows"], found["rows"]) and sweep["answer"]["pick"] == found["pick"] and sweep["answer"]["check"] is None
    assert sweep["answer"]["answer"] == found["answer"] and sweep["answer"]["target"] == 300.0
    solve_kept = json.loads((REPAIR_FIXTURES / "example-solve.json").read_text(encoding="utf-8"))
    assert solve["answer"]["headline"] == solve_kept["headline"] and "headline" not in solve["answer"]["report"]
    check = solve["answer"]["check"]
    assert check["state"] == "solved" and check["headline"] == solve_kept["headline"]
    assert check["holds"] is (solve_kept["report"]["first"]["load"] >= 300.0), "the sweep's own check of its pick, at the load it named"
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "done", "done"] and done["plan"]["state"] == "done"
    assert done["run_id"] == approved.headers[RUN_ID_HEADER]
    record = run_of(kinds_api.engine, done["run_id"])
    assert record.endpoint == PLANS + "/{plan_id}/approve" and record.status == "solved"
    runs = record.response["runs"]
    assert runs[0]["answer"]["rows"] == len(found["rows"]) and runs[0]["answer"]["pick"]["value"] == 4.0, "a sweep's record keeps its pick, not every row"
    assert runs[1]["answer"]["check"]["state"] == "solved" and "lines" not in json.dumps(runs[1]), "a solve's record keeps its headline numbers"
    assert client.post(f"{PLANS}/{body['id']}/approve", json={"repair": repair(), "base": body["base"]}).status_code == 409, "approved once"


@needs_test_database
def test_a_repair_described_in_words_is_planned_and_approved_through_the_route(kinds_api, monkeypatch):
    """A plan whose step is a description (ADR-0136 amendment 2) is answered by the route and applied by its approval: the plan's step
    schema did not list `describe`, so the route failed on such a plan with a 500 although the checks had kept it (found 2026-12-07)."""
    scripted(monkeypatch, DESCRIBE_GOOD)
    body = a_repair_plan(kinds_api.client, ask=DESCRIBE_ASK).json()
    assert body["state"] == "proposed" and [s["tool"] for s in body["steps"]] == ["describe", "answer"]
    assert body["done"] == [body["steps"][0]["line"]], "a description is a change the History says"
    approved = kinds_api.client.post(f"{PLANS}/{body['id']}/approve", json={"repair": repair(), "base": body["base"]})
    assert approved.status_code == 200, approved.text
    done = approved.json()
    stated = done["repair"]
    assert (stated["parent"]["E1"], stated["parent"]["ply_thickness"], len(stated["parent"]["layup"])) == (20000.0, 0.2, 6)
    assert (stated["steps"]["count"], stated["steps"]["length"]) == (3, 10.0) and round(stated["adhesive"]["shear_strength"], 2) == 31.03
    assert done["plan"]["steps"][0]["state"] == "done" and done["runs"] == []


@needs_test_database
def test_the_repair_cards_contract_a_sweep_its_pick_the_solve_the_bond_and_an_answer(kinds_api, monkeypatch):
    """The repair page's plan card (ADR-0144, step 5, page) is mocked from this plan: every run a repair's approval carries, and an answer
    the page gives, proposed and approved."""
    ask = "find the smallest repair that stays elastic at 300 N/mm, solve it, follow the bond and tell me what fails first"
    scripted(monkeypatch, plan(REPAIR_GOOD["steps"][0], REPAIR_GOOD["steps"][1], repair_step("solve", "solve it"), repair_step("bond", "follow the bond"),
                               repair_step("answer", "tell me what fails first", question="What fails first?")))
    client = kinds_api.client
    body = a_repair_plan(client, ask=ask).json()
    contract("repair-plan-answered.json", body)
    assert body["state"] == "proposed", body["reason"]
    assert [(s["role"], s["tool"]) for s in body["steps"]] == [("Solver", "sweep"), ("Geometry", "use_pick"), ("Solver", "solve"), ("Solver", "bond"),
                                                               ("Report", "answer")]
    approved = client.post(f"{PLANS}/{body['id']}/approve", json={"repair": repair(), "base": body["base"]})
    assert approved.status_code == 200, approved.text
    done = approved.json()
    contract("repair-approve-answered.json", done)
    assert [(r["n"], r["tool"]) for r in done["runs"]] == [(1, "sweep"), (3, "solve"), (4, "bond")]
    assert done["repair"] == done["runs"][0]["answer"]["picked"] and [given["repair"] for given in solved(kinds_api.seen)] == [done["repair"]] * 2
    for given in solved(kinds_api.seen):  # ADR-0251: the card, made with the plan and kept with it, holds the values the solve and the bond's run are given
        wrong, n = repair_card_reader.wrong_in(body["run_card"], *repair_from_dict(given["repair"]))
        assert wrong == [] and n > 40, wrong
    assert client.get(f"{PLANS}/{body['id']}").json()["run_card"] == body["run_card"]
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "done", "done", "done", "planned"] and done["plan"]["state"] == "running"


@needs_test_database
def test_a_repair_plan_whose_sweep_picks_nothing_is_refused_in_the_engines_words(kinds_api, monkeypatch):
    """The founder's sentence on the stock example (ADR-0144, step 5, page): no step length keeps its adhesive elastic at 300 N/mm, so
    the plan is refused with the sweep's own answer, and the page shows it."""
    ask = "find the shortest step length that stays elastic at 300 N/mm and solve it"
    steps = plan(repair_step("sweep", "find the shortest step length that stays elastic at 300 N/mm", quantity="step_length", load="300", load_unit="N/mm"),
                 repair_step("use_pick", "the shortest step length"), repair_step("solve", "solve it"))
    model = scripted(monkeypatch, steps, steps)
    body = a_repair_plan(kinds_api.client, repair_example(), ask).json()
    contract("repair-plan-refused.json", body)
    found = sweep_repair(repair_example(), RepairSweep(quantity="step_length", load=300, load_unit="N/mm"))
    assert found["pick"] is None and found["answer"][0].startswith("None of these keeps")
    assert (body["state"], body["kind"], body["project"], body["steps"]) == ("refused", "repair", None, []) and len(model.asked) == 2
    assert body["reason"] == f"step 2: the sweep picks nothing to use: {' '.join(found['answer'])}"
    assert solved(kinds_api.seen) == [], "nothing runs"


@needs_test_database
def test_a_repair_changed_since_its_plan_is_409_and_nothing_runs(kinds_api, monkeypatch):
    scripted(monkeypatch, REPAIR_GOOD)
    client = kinds_api.client
    body = a_repair_plan(client).json()
    changed = repair()
    changed["steps"]["length"] = 10.0
    stale = client.post(f"{PLANS}/{body['id']}/approve", json={"repair": changed, "base": body["base"]})
    assert stale.status_code == 409 and stale.json()["detail"] == STALE_REPAIR
    other = client.post(f"{PLANS}/{body['id']}/approve", json={"repair": repair(), "base": kinds.repair_digest(changed)})
    assert other.status_code == 409 and other.json()["detail"] == STALE_REPAIR
    assert solved(kinds_api.seen) == [] and client.get(f"{PLANS}/{body['id']}").json()["state"] == "proposed"
    browsers = json.loads(json.dumps(repair()))
    browsers["applied"]["load"] = float(browsers["applied"]["load"])  # 100.0 from the browser is the plan's 100
    assert client.post(f"{PLANS}/{body['id']}/approve", json={"repair": browsers, "base": body["base"]}).status_code == 200


@needs_test_database
def test_a_repair_plans_answer_is_reported_by_the_page_and_the_plan_is_its_owners(kinds_api, monkeypatch):
    ask = "find the smallest repair that stays elastic at 300 N/mm, solve it and tell me what fails first"
    scripted(monkeypatch, plan(*REPAIR_GOOD["steps"][:2], repair_step("solve", "solve it"),
                               repair_step("answer", "tell me what fails first", question="What fails first?")))
    client = kinds_api.client
    body = a_repair_plan(client, ask=ask).json()
    assert body["state"] == "proposed", body["reason"]
    with kinds_api.engine.connect() as connection:  # the words its model was given (ADR-0185 amendment 4)
        named = connection.execute(text("SELECT planner, planner_version, agents FROM agent_plans WHERE id = :id"), {"id": body["id"]}).one()
    assert tuple(named) == tuple(kinds.REPAIR.record().values())
    theirs = {access.HEADER: token(email="other@example.com")}
    assert client.get(f"{PLANS}/{body['id']}", headers=theirs).status_code == 404
    assert client.post(f"{PLANS}/{body['id']}/approve", json={"repair": repair(), "base": body["base"]}, headers=theirs).status_code == 404
    assert client.post(f"{PLANS}/{body['id']}/steps/4", json={"state": "done"}).status_code == 409, "not approved yet"
    done = client.post(f"{PLANS}/{body['id']}/approve", json={"repair": repair(), "base": body["base"]}).json()
    assert done["plan"]["state"] == "running" and [s["state"] for s in done["plan"]["steps"]] == ["done", "done", "done", "planned"]
    assert client.post(f"{PLANS}/{body['id']}/steps/1", json={"state": "done"}).status_code == 409, "the sweep is the server's"
    answered = client.post(f"{PLANS}/{body['id']}/steps/4", json={"state": "done", "note": "the adhesive, in shear"})
    assert answered.status_code == 200 and answered.json()["state"] == "done"
    project_route = client.get(f"/v1/projects/{uuid.uuid4()}/plans/{body['id']}")
    assert project_route.status_code == 404, "a repair's plan is read at its own route"


@needs_test_database
def test_a_repair_plans_plies_run_is_left_to_the_page_which_reports_it_as_it_starts_and_ends(kinds_api, monkeypatch):
    """ADR-0144 amendment 8: the approval makes the change and leaves the plies' run planned, a job of minutes the page starts on the
    repair the plan left; the page reports it running (no note: its job is its own), then done with its line, then the answer."""
    ask = "steps of 12 mm, then carry the repair until it cannot hold the load and tell me what had failed"
    scripted(monkeypatch, plan(repair_step("describe", "steps of 12 mm", stated=[entry("steps.length", "12", "mm")]),
                               repair_step("plies", "carry the repair until it cannot hold the load"),
                               repair_step("answer", "tell me what had failed", question="What had failed?")))
    client = kinds_api.client
    body = a_repair_plan(client, ask=ask).json()
    assert body["state"] == "proposed", body["reason"]
    assert [(s["role"], s["tool"]) for s in body["steps"]] == [("Setup", "describe"), ("Solver", "plies"), ("Report", "answer")]
    done = client.post(f"{PLANS}/{body['id']}/approve", json={"repair": repair(), "base": body["base"]}).json()
    assert done["runs"] == [] and done["repair"]["steps"]["length"] == 12.0 and solved(kinds_api.seen) == [], "nothing is solved at the approval"
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "planned", "planned"] and done["plan"]["state"] == "running"
    running = client.post(f"{PLANS}/{body['id']}/steps/2", json={"state": "running"})
    assert running.status_code == 200 and [s["state"] for s in running.json()["steps"]] == ["done", "running", "planned"]
    line = "The slice carries 1,188 N/mm in this model. Not the repair's strength."
    ended = client.post(f"{PLANS}/{body['id']}/steps/2", json={"state": "done", "note": line}).json()
    assert ended["steps"][1]["state"] == "done" and ended["steps"][1]["note"] == line
    assert client.post(f"{PLANS}/{body['id']}/steps/1", json={"state": "done"}).status_code == 409, "the change is the server's"
    answered = client.post(f"{PLANS}/{body['id']}/steps/3", json={"state": "done", "note": "the bond had parted"})
    assert answered.status_code == 200 and answered.json()["state"] == "done"


@needs_test_database
def test_a_repair_the_engine_refuses_and_a_server_with_no_solver(kinds_api, monkeypatch):
    model = scripted(monkeypatch, REPAIR_GOOD)
    client = kinds_api.client
    unread = repair()
    unread["steps"]["length"] = -1
    refused = client.post(PLANS, json={"ask": REPAIR_ASK, "repair": unread})
    assert refused.status_code == 422 and model.asked == [] and RUN_ID_HEADER in refused.headers
    assert client.post(PLANS, json={"ask": REPAIR_ASK, "repair": {"units": "mm-MPa", "steps": {}}}).status_code == 422
    body = a_repair_plan(client).json()
    monkeypatch.setattr(kinds_api.main, "repair_model_command", lambda: None)
    absent = client.post(f"{PLANS}/{body['id']}/approve", json={"repair": repair(), "base": body["base"]})
    assert absent.status_code == 503 and absent.json()["detail"] == SOLVER_ABSENT
    assert client.get(f"{PLANS}/{body['id']}").json()["state"] == "proposed", "nothing is approved before a planned solve can run"


@needs_test_database
def test_the_days_planned_requests_are_counted_across_every_kind(kinds_api, monkeypatch):
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, agent_requests_per_user_per_day=2))
    model = scripted(monkeypatch, GOOD, WING_GOOD, REPAIR_GOOD)
    client = kinds_api.client
    plate = project(client, PLATE)
    assert client.post(f"/v1/projects/{plate}/plans", json={"ask": "clamp the bottom edge, pull the top edge with 2 kN and tell me if it holds"}) \
        .json()["requests_left"] == 1
    wing = a_wing_plan(client, project(client, {"wing": capped()}, kind="wing")).json()
    assert (wing["state"], wing["requests_left"]) == ("proposed", 0)
    capped_plan = a_repair_plan(client).json()
    assert (capped_plan["state"], capped_plan["kind"], capped_plan["requests_left"], capped_plan["steps"]) == ("capped", "repair", 0, [])
    assert len(model.asked) == 2 and len(calls(kinds_api.engine)) == 2, "past the cap no model is called"
    with kinds_api.engine.connect() as connection:
        rows = connection.execute(text("SELECT kind, state FROM agent_plans ORDER BY created_at")).all()
    assert [tuple(row) for row in rows] == [("plate", "proposed"), ("wing", "proposed"), ("repair", "capped")]


@needs_test_database
def test_with_no_model_a_repair_plan_is_unavailable_and_a_service_tokens_are_not_counted(kinds_api, monkeypatch):
    body = a_repair_plan(kinds_api.client).json()
    assert (body["state"], body["writer"], body["model"], body["requests_left"]) == ("unavailable", "template", None, 30)
    assert calls(kinds_api.engine) == []
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, agent_requests_per_user_per_day=1))
    scripted(monkeypatch, REPAIR_GOOD, REPAIR_GOOD)
    service = {access.HEADER: service_token()}
    first, second = a_repair_plan(kinds_api.client, **service).json(), a_repair_plan(kinds_api.client, **service).json()
    assert (first["state"], second["state"], first["requests_left"], second["requests_left"]) == ("proposed", "proposed", None, None)
    assert kinds_api.client.get(f"{PLANS}/{first['id']}", headers=service).status_code == 200
    assert kinds_api.client.get(f"{PLANS}/{first['id']}").status_code == 404, "a service token's plan is not a person's"


@needs_test_database
def test_a_repairs_plan_has_no_project_and_a_projects_plan_has_one(kinds_api):
    insert = text("INSERT INTO agent_plans (id, kind, project_id, actor, ask, state, steps, base, unread, writer, created_at, updated_at) "
                  "VALUES (:id, :kind, NULL, 'browser', 'x', 'proposed', '[]', :base, '[]', 'template', now(), now())")
    with kinds_api.engine.begin() as connection:
        connection.execute(insert, {"id": str(uuid.uuid4()), "kind": "repair", "base": "0" * 64})
    for kind in ("wing", "beam"):
        with pytest.raises(IntegrityError), kinds_api.engine.begin() as connection:
            connection.execute(insert, {"id": str(uuid.uuid4()), "kind": kind, "base": "0" * 64})


GRIPPED_ASK = "Grip the strip at its ends 200 mm apart, read the strain over a 40 mm gauge on the back face, and carry it until it cannot hold the load"


def test_a_strips_grips_and_gauge_are_typed_steps_kept_before_the_plies_run_and_never_dropped():
    # ADR-0219: how the panel is held and the gauge a test reads are the hold and gauge steps, each the engine's own description of its
    # paths, their numbers the sentence's; a sentence that states them and asks for a run keeps them before it
    strip = repair()
    strip.setdefault("patch", {})["shape"] = "strip"
    strip["panel"]["width"] = 26.0
    hold = repair_step("hold", "Grip the strip at its ends 200 mm apart", choice="ends", value="200", unit="mm")
    gauge = repair_step("gauge", "read the strain over a 40 mm gauge on the back face", value="40", unit="mm", choice="back")
    carried = repair_step("plies", "carry it until it cannot hold the load")
    checked = kinds.check_repair_plan(plan(hold, gauge, carried), GRIPPED_ASK, strip)
    assert checked.ok, checked.reasons
    assert [(s["role"], s["tool"]) for s in checked.steps] == [("Setup", "hold"), ("Setup", "gauge"), ("Solver", "plies")]
    assert checked.steps[0]["line"] == "The panel's length 200 mm. The panel gripped at its ends, free to bend between them."
    assert checked.steps[1]["line"] == "A gauge 40 mm long on the back face, centred on the repair."
    held = RepairChange(**checked.steps[0]["change"])
    assert held.action == "describe" and {s.path for s in held.stated} == {"panel.held", "panel.length"}
    after = preview_repair_change(preview_repair_change(strip, held)["repair"], RepairChange(**checked.steps[1]["change"]))["repair"]
    assert after["panel"]["held"] == "ends" and after["panel"]["gauge"] == 40.0 and after["panel"]["length"] == 200.0
    made = repair_from_dict(after)[0]
    assert made.panel_held == "ends" and made.gauge_length_m == pytest.approx(0.04) and made.gauge_face == "back"
    # a number the sentence does not write, a gauge with no length and a face that is no face are refused in words
    assert not kinds.check_repair_plan(plan(hold, repair_step("gauge", "a 40 mm gauge", value="45", unit="mm"), carried), GRIPPED_ASK, strip).ok
    assert "a gauge is stated by its length" in kinds.check_repair_plan(plan(repair_step("gauge", "read the strain over a 40 mm gauge on the back face",
                                                                                         value=None, choice="back")), GRIPPED_ASK, strip).reasons[0]
    assert "is one of back, front" in kinds.check_repair_plan(plan(repair_step("gauge", "a 40 mm gauge", value="40", unit="mm", choice="ends")),
                                                             GRIPPED_ASK, strip).reasons[0]
    # a round repair is gripped by no test: the engine's own words refuse it, never a dropped grip
    round_ = kinds.check_repair_plan(plan(hold, carried), GRIPPED_ASK, repair())
    assert not round_.ok and "strip" in " ".join(round_.reasons)


def test_a_plys_weave_is_a_typed_step_and_a_library_record_says_its_own():
    # ADR-0219: the weave step states how a table's fibres run; the library's record holds its own, so a woven im7-8552 is refused in words
    ask = "make the laminate a woven fabric"
    woven = repair_step("weave", "make the laminate a woven fabric", table="parent", choice="woven")
    refused = kinds.check_repair_plan(plan(woven), ask, repair())
    assert not refused.ok and "a unidirectional tape by its record: a woven fabric is another material" in " ".join(refused.reasons)
    patch = kinds.check_repair_plan(plan(repair_step("weave", "make the patch plies a woven fabric", table="patch", choice="woven")),
                                    "make the patch plies a woven fabric", repair())
    assert patch.reasons == ["step 1: The patch's plies are the laminate's ply, so their weave is that ply's: a woven fabric for the patch is a "
                             "material of its own, a library one of that weave or one typed by its constants"]
    typed = repair()
    typed["parent"] = {"name": "glass-epoxy", "E1": 25000.0, "E2": 24000.0, "G12": 4000.0, "nu12": 0.12, "ply_thickness": 0.2, "E3": 9000.0,
                       "G13": 3500.0, "G23": 3500.0, "nu13": 0.3, "nu23": 0.3, "layup": typed["parent"]["layup"]}
    checked = kinds.check_repair_plan(plan(woven), ask, typed)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["tool"] == "weave" and checked.steps[0]["line"].startswith("The laminate: a woven fabric, its fibres running both ways")
    assert "is the laminate's (parent)" in kinds.check_repair_plan(plan(repair_step("weave", "make the laminate a woven fabric", table="skin", choice="woven")),
                                                                   ask, typed).reasons[0]


@pytest.mark.parametrize("sentence, quote", [
    ("Set step 2 to 15 mm and solve it.", "Set step 2 to 15 mm"), ("Set step 2 to 15 mm and solve it.", "to 15 mm"),
    ("Make the deepest ledge 15 mm, then solve it.", "Make the deepest ledge 15 mm"), ("Make each step 15 mm except the first and solve it.", "Make each step 15 mm")])
def test_one_steps_own_length_is_not_set_on_every_step(sentence, quote):
    """ADR-0136 amendment 8: `set` and a description of one length give every step that length, so a sentence of one step is refused."""
    for first in (repair_step("set", quote, quantity="step_length", value="15", unit="mm"),
                  repair_step("describe", quote, stated=[{"path": "steps.length", "value": "15", "unit": "mm"}])):
        checked = kinds.check_repair_plan(plan(first, repair_step("solve", "solve it")), sentence, repair_example())
        assert any(kinds.ONE_STEP_REASON in r for r in checked.reasons), checked


@pytest.mark.parametrize("sentence", ["Make each step 15 mm and solve it.", "Set the step length to 15 mm and solve it.", "Make the steps 15 mm long and solve it.",
                                      "Make all the steps 15 mm and solve it."])
def test_every_steps_length_is_still_set(sentence):
    checked = kinds.check_repair_plan(plan(repair_step("set", sentence.split(" and ")[0], quantity="step_length", value="15", unit="mm"), repair_step("solve", "solve it")),
                                 sentence, repair_example())
    assert checked.ok, checked.reasons


@pytest.mark.parametrize(("sentence", "load", "unit", "stands"), [
    ("Set the load to 1.5 kN/mm with a factor of safety of 1.5 and solve the slice.", "1.5", "kN/mm", True),
    ("Set the load to 120 N/mm with a factor of safety of 1.5 and solve the slice.", "1.5", "N/mm", False),
    ("Set the load to 120 N/mm with a factor of safety of 1.5 and solve the slice.", "120", "N/mm", True),
    ("Use a factor of safety of 1.5 and solve the slice.", "1.5", None, False),
])
def test_a_planned_loads_unit_is_kept_and_a_factors_figure_is_no_load_in_any_unit(sentence, load, unit, stands):
    """ADR-0136 amendments 14 and 16 together: whether a number is a factor's is asked of it as written, before its unit is converted."""
    step = repair_step("set", sentence.split(" with ")[0].split(" and ")[0], quantity="load", value=load, **({"unit": unit} if unit else {}))
    checked = kinds.check_repair_plan(plan(step, repair_step("solve", "solve the slice")), sentence, repair())
    assert bool(checked.steps) == stands, (checked.reasons, checked.question)
