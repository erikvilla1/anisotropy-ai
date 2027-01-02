"""The workspace's planner (ADR-0144, build step 2): an engineer's sentence read by one call to the model into a plan of typed tool steps,
the checks that keep a plan or refuse it, the day's planned requests, and one approval that applies the changes as a version, checks
the setup and starts the run. The contract with the page is `tests/fixtures/planner/`: every answer here carries the keys of those
files. A scripted client plays the model, as api/tests/test_model_costs.py does; nothing here calls one."""

import dataclasses
import json
import os
import sys
import uuid
from importlib import util
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from anisotropy_api import access, planner
from anisotropy_api import setup_tools as tools
from anisotropy_api.assistant import ClaudeAssistant, LimitedAssistant, Reading, TemplateAssistant
from anisotropy_api.coupon_jobs import CouponJobs, JobBusy
from anisotropy_api.main import ENQUEUE_HEADER, RUN_ID_HEADER, app, job_recorder
from anisotropy_api.model_costs import FEATURES
from anisotropy_api.records import PLAN_STATES, PLANS_UNCOUNTED, AgentPlanRow, ModelCallRow, update_plan
from anisotropy_api.schemas import MAX_MESSAGE, PlanRequest
from anisotropy_api.settings import (ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, AGENT_REQUESTS_PER_DAY_VARIABLE, DATABASE_VARIABLE,
                                     RECORDING_VARIABLE, AccessSettings, load_settings)

from access_tokens import AUDIENCE, EMAIL, TEAM, key_for, service_token, token
from schema_limits import assert_within_limits
from conftest import TEST_URL, needs_test_database
from memory_store import MemoryStore
from test_model_costs import answer

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "planner"
PROPOSED = json.loads((FIXTURES / "plan-proposed.json").read_text(encoding="utf-8"))
QUESTION = json.loads((FIXTURES / "plan-question.json").read_text(encoding="utf-8"))
RUNNING = json.loads((FIXTURES / "approve-running.json").read_text(encoding="utf-8"))
PLATE_SETUP = json.loads((ROOT / "tests" / "fixtures" / "setup-tools" / "plate-setup.json").read_text(encoding="utf-8"))

PLATE = {"form": {"test": "plate", "units": "mm-MPa", "length": "250", "width": "25", "library": "im7-8552", "ply_1": "45", "ply_2": "0",
                  "ply_3": "-45", "ply_4": "90", "symmetric": "yes", "element_size": "", "date": "2026-11-26", "filled_by": "A. Engineer",
                  "notes": "the bracket for the north site"},
         "plate": {"supports": [], "loads": [], "regions": []}}
PULLED = {**PLATE, "plate": {"supports": [{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6], "value": ""}],
                             "loads": [{"region": "Edge-Top", "kind": "force", "dof": 2, "total": "2000"}], "regions": []}}
COUPON = {"form": {"test": "unnotched tension", "units": "mm-MPa", "length": "250", "width": "25", "library": "im7-8552", "ply_1": "0",
                   "ply_2": "90", "symmetric": "yes", "control": "displacement", "value": "1", "filled_by": ""},
          "plate": {"supports": [], "loads": [], "regions": []}}
ASK = PROPOSED["ask"]  # "clamp the bottom edge, pull the top edge with 2 kN and tell me if it holds"


def whole(ask: str) -> str:
    """`ask` as the start of a problem stated whole, `MAX_MESSAGE` characters long, its last words a mark that the model saw them."""
    said = ask + "." + " The rest of the message restates the problem in other words, as an engineer stating it whole might." * 80
    return said[:MAX_MESSAGE - len(" THE END")] + " THE END"


def args(**given):
    """A step's arguments as the schema has the model write them: every one, null where the tool takes none."""
    return {name: given.get(name) for name in planner.ARGS}


def step(tool: str, quote: str, **given):
    return {"tool": tool, "args": args(**given), "quote": quote}


def plan(*steps, question=None, unread=()):
    return {"steps": list(steps), "question": question, "unread": list(unread)}


GOOD = plan(step("hold", "clamp the bottom edge", region="Edge-Bottom", dofs=[1, 2, 3, 4, 5, 6]),
            step("force", "pull the top edge with 2 kN", region="Edge-Top", sense="tension", value="2", unit="kN"),
            step("run", "tell me if it holds"),
            step("answer", "tell me if it holds", question="Does it hold at 2 kN?"))


def with_args(raw: dict, n: int, **changed) -> dict:
    """The plan with step n's arguments changed (n from 1)."""
    copied = json.loads(json.dumps(raw))
    copied["steps"][n - 1]["args"].update(changed)
    return copied


# ------------------------------------------------------------------------------------------- what the model is shown and asked for

def test_the_model_sees_the_sentence_the_setup_the_rows_and_the_tools_and_no_name_note_or_email():
    view = planner.plan_view(ASK, PLATE)
    assert view["sentence"] == ASK and view["setup"]["regions"][0]["name"] == "Edge-Bottom" and "digest" not in view["setup"]
    assert [tool["name"] for tool in view["tools"]] == ["hold", "move", "force", "pressure", "free", "unload", "setting", "size", "material", "stack", "layup", "run", "answer"]
    assert view["cases_done"] == []
    keys = [row["key"] for row in view["rows"]]
    assert "width" in keys and "library" in keys and "ply_1" in keys
    assert not {"filled_by", "notes", "date", "test", "units", "name_part", "own_name", "own_source"} & set(keys)
    shown = json.dumps(view)
    assert "A. Engineer" not in shown and "north site" not in shown and "@" not in shown
    assert "check" not in [tool["name"] for tool in view["tools"]] and "qa" not in [tool["name"] for tool in view["tools"]]
    coupon = planner.plan_view("set the width to 20 mm and run it", COUPON)
    assert [tool["name"] for tool in coupon["tools"]] == ["setting", "size", "material", "stack", "layup", "run", "answer"]  # a coupon is held and loaded by its test's grips


def test_the_schemas_stay_within_what_the_api_compiles_so_no_request_is_refused_for_them():
    """At most 16 parameters of a union type and 24 optional ones over a schema, or the API refuses every request (`schema_limits`)."""
    for content in (PLATE, COUPON):
        assert_within_limits(planner.plan_schema(content))


def test_the_schema_names_only_the_tools_regions_and_rows_on_offer():
    schema = planner.plan_schema(PLATE)
    item = schema["properties"]["steps"]["items"]
    assert item["properties"]["tool"]["enum"] == planner.tool_names(PLATE)
    regions = item["properties"]["args"]["properties"]["region"]["anyOf"][0]["enum"]
    assert regions == ["Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right", "Face"]
    assert item["properties"]["args"]["required"] == list(planner.ARGS) and item["properties"]["args"]["additionalProperties"] is False
    assert schema["required"] == ["cases", "case", "steps", "question", "unread"] and schema["additionalProperties"] is False
    assert "minimum" not in json.dumps(schema) and "maxItems" not in json.dumps(schema)  # structured outputs take neither
    assert planner.plan_schema(COUPON)["properties"]["steps"]["items"]["properties"]["args"]["properties"]["region"] == {"type": "null"}


# ------------------------------------------------------------------------------------------- the checks before a plan is kept

def test_a_good_plan_is_the_contracts_steps_with_the_checks_the_server_adds():
    checked = planner.check_plan(GOOD, ASK, PLATE)
    assert checked.ok and checked.question is None
    assert checked.steps == PROPOSED["steps"]
    assert planner.done_lines(checked.steps) == PROPOSED["done"]
    assert [s["role"] for s in checked.steps] == ["Setup", "Setup", "Solver", "Solver", "QA", "Report"]


def test_a_number_the_sentence_does_not_write_is_refused():
    converted = with_args(GOOD, 2, value="2000", unit="N")
    assert planner.check_plan(converted, ASK, PLATE).reasons == [
        "step 2: 2000 is not a number the sentence writes; a value is copied as written and the tools convert it"]
    no_unit = with_args(GOOD, 2, unit=None)  # 2 with no unit would be 2 N: the sentence wrote kN
    assert planner.check_plan(no_unit, ASK, PLATE).reasons == ["step 2: the sentence writes 2 kN, and the step gives it with no unit"]
    other_unit = with_args(GOOD, 2, unit="lbf")
    assert planner.check_plan(other_unit, ASK, PLATE).reasons == ["step 2: the unit lbf is not written in the sentence"]
    asked = with_args(GOOD, 4, question="Does it hold at 3 kN?")
    assert planner.check_plan(asked, ASK, PLATE).reasons == ["step 4: its question writes 3, which the sentence does not"]


def test_a_load_per_unit_of_width_is_given_as_written_never_as_the_force_it_starts_with():
    """ "3 N per mm of width" is not 3 N (ADR-0088 amendment 8): a step gives it with the unit as written, and the tools multiply it by the
    width; a step that gives it in N is refused with what the sentence writes."""
    sentence = "set it to force loading with 3 N per mm of width and run it"
    reasons = planner._value_reasons
    assert reasons({"value": "3", "unit": "N"}, sentence) == ["the sentence writes 3 N/mm, and the step gives it in N"]
    assert reasons({"value": "3", "unit": "N per mm"}, sentence) == []
    assert reasons({"value": "3", "unit": "N/mm"}, "a 3 N/mm line load, run it") == []
    assert reasons({"value": "3", "unit": "N"}, "pull it with 3 N and run it") == []
    assert planner.units_beside("pushed with 3 N per mm of width, 2 kN in all", planner.Decimal(3)) == ["N/mm"]


# a load per unit of width as engineers write it: the force unit, "/" or "per", the length unit, and words about the width or none
LINE_LOAD_PHRASINGS = [
    ("N", "mm", ["N per mm of the width", "N/mm of width", "N per mm width", "N per mm", "N/mm", "N / mm", "N per millimetre of width",
                 "N per millimeter of width", "newtons per millimetre", "N per mm across the width", "N per unit of mm",
                 "N per mm per unit width", "N/mm along the width"]),
    ("kN", "m", ["kN/m", "kN per m", "kN per metre of width", "kN per meter", "kN per metre run"]),
    ("lbf", "in", ["lbf per in", "lbf/in", "lbf per inch of width", "lbf/in of width", "lb per inch"]),
]


@pytest.mark.parametrize("force, length, unit", [(f, l, u) for f, l, units in LINE_LOAD_PHRASINGS for u in units])
def test_a_load_per_unit_of_width_is_read_by_what_its_unit_means_however_it_is_worded(force, length, unit):
    """ADR-0144 amendment 12 (found by a live check where a load per unit of width in words, 17 characters, refused a whole plan): a unit is read by what
    it means, a force per length with or without words about the width, never held to a length; the step keeps the unit as written and
    the tools multiply it by the width (ADR-0088 amendment 8)."""
    sentence = f"set it to force loading, a line load of 12 {unit} across the strip, and run it"
    assert planner.reads_as_unit(unit) and planner.line_load_unit(unit) == (force, length)
    assert planner._value_reasons({"value": "12", "unit": unit}, sentence) == []
    assert planner._value_reasons({"value": "12", "unit": force}, sentence), "a force read from a load per width is not that force"


@pytest.mark.parametrize("unit", ["of whatever the test needs to break it", "units the engineer will choose later on", "x" * 17])
def test_a_long_unit_that_reads_as_none_is_still_too_long(unit):
    assert not planner.reads_as_unit(unit)
    assert planner._value_reasons({"value": "12", "unit": unit}, f"pull it with 12 {unit} and run it") == [planner.TOO_LONG]


def test_a_coupon_plan_with_a_load_per_unit_of_width_in_words_is_kept_whole():
    """The whole plan, not one row: a bending strip's sizes, a line load written out in words and its run are kept, the value row
    keeping the unit as written (a made-up strip)."""
    sentence = ("A strip 80 mm long and 20 mm wide in three-point bending over a 60 mm span, pushed down at mid-span by a line load "
                "of 3 N per millimetre of width (60 N in total). Run it and tell me the deflection.")
    raw = plan(step("size", "80 mm long", key="length", value="80", unit="mm"), step("size", "20 mm wide", key="width", value="20", unit="mm"),
               step("size", "a 60 mm span", key="span", value="60", unit="mm"), step("setting", "a line load", key="control", value="force"),
               step("setting", "a line load of 3 N per millimetre of width", key="value", value="3", unit="N per millimetre of width"),
               step("run", "Run it"), step("answer", "tell me the deflection", question="What is the deflection at mid-span?"))
    checked = planner.check_plan(raw, sentence, {"form": {"test": "three-point bending"}, "plate": None})
    assert checked.ok, checked.reasons
    assert [s["change"]["unit"] for s in checked.steps if s.get("change") and s["change"].get("key") == "value"] == ["N per millimetre of width"]
    assert [s["tool"] for s in checked.steps][-4:] == ["check", "run", "qa", "answer"] and checked.unread == []


def test_a_coupons_test_is_offered_with_the_rows_only_another_test_shows():
    """ADR-0144 amendment 20: a coupon's plan may set its test, so the model is offered the test with the coupon tests the workspace runs,
    and the rows only another of them shows, each with the tests that show it; a plate is offered neither."""
    rows = {r["key"]: r for r in planner.offered_rows(COUPON)}
    assert rows["test"]["choices"] == ["unnotched tension", "open-hole tension", "three-point bending"] and rows["test"]["value"] == "unnotched tension"
    assert rows["span"]["shown_for"] == ["three-point bending"] and rows["hole_diameter"]["shown_for"] == ["open-hole tension"]
    assert "shown_for" not in rows["width"] and "shown_for" not in rows["tab_length"]
    assert "load_span" not in rows, "four-point bending is not run by the workspace, so its rows are not offered"
    plate = {r["key"] for r in planner.offered_rows(PLATE)}
    assert "test" not in plate and "span" not in plate
    keys = planner.plan_schema(COUPON)["properties"]["steps"]["items"]["properties"]["args"]["properties"]["key"]["anyOf"][0]["enum"]
    assert "test" in keys and "span" in keys


BENT = ("A strip 96 mm long and 14 mm wide rests on two supports 72 mm apart and is pushed down halfway between them with 120 N. "
        "Run it and tell me the deflection.")


def bent(test_step: dict) -> dict:
    """A plan of `BENT` on a tension coupon, its test step after the span it shows (a made-up strip)."""
    return plan(step("size", "96 mm long", key="length", value="96", unit="mm"), step("size", "14 mm wide", key="width", value="14", unit="mm"),
                step("size", "two supports 72 mm apart", key="span", value="72", unit="mm"), test_step,
                step("setting", "pushed down halfway between them with 120 N", key="control", value="force"),
                step("setting", "with 120 N", key="value", value="120", unit="N"),
                step("run", "Run it"), step("answer", "tell me the deflection", question="What is the deflection under the load?"))


def test_a_test_the_sentence_describes_by_its_supports_is_set_first_and_its_rows_after_it():
    """ADR-0144 amendment 20: a bending strip stated on a tension coupon names no test, but its supports a span apart are a support span,
    which only the bending coupon has: the plan sets the test first, wherever the model put it, and the span is a row once it is set."""
    raw = bent(step("setting", "rests on two supports 72 mm apart and is pushed down halfway between them", key="test", value="three-point bending"))
    checked = planner.check_plan(raw, BENT, COUPON)
    assert checked.ok, checked.reasons
    changes = [s["change"]["key"] for s in checked.steps if s.get("change")]
    assert changes[0] == "test" and changes.index("span") > 0
    assert checked.steps[0]["line"] == "Test: unnotched tension → three-point bending"
    assert [s["tool"] for s in checked.steps][-4:] == ["check", "run", "qa", "answer"]
    # the span alone, with no test, is refused with what to do
    alone = planner.check_plan(plan(*bent(step("run", "Run it"))["steps"][:3], step("run", "Run it")), BENT, COUPON)
    assert not alone.ok and any("set the Test first" in r for r in alone.reasons), alone.reasons


def test_a_test_neither_named_nor_given_by_the_plans_rows_is_refused():
    """A test is set only when the sentence names it or the plan's own rows give it: an open-hole test with no hole row, or the test set
    twice, is refused; a test the sentence names stands with no row of its own."""
    raw = bent(step("setting", "rests on two supports 72 mm apart", key="test", value="open-hole tension"))
    checked = planner.check_plan(raw, BENT, COUPON)
    assert not checked.ok and any("does not name open-hole tension" in r for r in checked.reasons), checked.reasons
    twice = bent(step("setting", "rests on two supports 72 mm apart", key="test", value="three-point bending"))
    twice["steps"].insert(0, step("setting", "pushed down halfway between them", key="test", value="three-point bending"))
    assert any("sets the test once" in r for r in planner.check_plan(twice, BENT, COUPON).reasons)
    named = "Make it a three-point bending coupon 90 mm long and run it."
    kept = planner.check_plan(plan(step("setting", "Make it a three-point bending coupon", key="test", value="three-point bending"),
                                   step("size", "90 mm long", key="length", value="90", unit="mm"), step("run", "run it")), named, COUPON)
    assert kept.ok, kept.reasons


def test_the_load_row_says_how_it_takes_a_load_per_unit_of_width():
    """The model is told with the loading's row that a load per unit of width is given as written and multiplied by the width (ADR-0144
    amendment 11): on a bending coupon the real-model check found it dropped, with no row it knew to take it."""
    rows = {r["key"]: r for r in planner.offered_rows({"form": {"test": "three-point bending"}, "plate": None})}
    assert "span" in rows and rows["value"]["takes"] == planner.ROW_TAKES["value"]
    assert "per unit of width" in rows["value"]["takes"] and "multiplied by the width" in rows["value"]["takes"]


def test_an_unknown_region_a_tool_not_on_offer_and_a_quote_not_in_the_sentence_are_refused():
    assert planner.check_plan(with_args(GOOD, 1, region="Edge-Middle"), ASK, PLATE).reasons == [
        "step 1: Edge-Middle is not a region of this model; it has Edge-Bottom, Edge-Left, Edge-Right, Edge-Top, Face"]
    shell = plan(step("bash", "clamp the bottom edge"))
    assert "'bash' is not a tool on offer here" in planner.check_plan(shell, ASK, PLATE).reasons[0]
    server = plan(step("check", "clamp the bottom edge"))
    assert "'check' is not a tool on offer here" in planner.check_plan(server, ASK, PLATE).reasons[0]  # the server adds it
    quoted = json.loads(json.dumps(GOOD))
    quoted["steps"][0]["quote"] = "clamp the left edge"
    assert planner.check_plan(quoted, ASK, PLATE).reasons == ["step 1: its quote is not words of the sentence"]
    coupon = plan(step("hold", "set the width", region="Edge-Bottom", dofs=[1]))
    assert "'hold' is not a tool on offer here" in planner.check_plan(coupon, "set the width to 20 mm and run it", COUPON).reasons[0]


def test_too_many_steps_are_refused():
    sentence = "hold the bottom edge and the top edge and the left edge and the right edge, free them, run it"
    holds = [step("hold", "hold the bottom edge", region=r, dofs=[1, 2, 3]) for r in ("Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right")]
    frees = [step("free", "free them", region=r) for r in ("Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right")]
    most = plan(*holds, *frees, *holds, *frees, *holds, frees[0], step("run", "run it"))  # 22 steps, 24 with the check and the QA: kept
    assert planner.check_plan(most, sentence, PLATE).reasons == []
    more = plan(*holds, *frees, *holds, *frees, *holds, *frees[:2], step("run", "run it"))  # 23 steps, 25 with the check and the QA
    assert planner.check_plan(more, sentence, PLATE).reasons == [
        "the plan has 25 steps with the checks the software adds; a plan has at most 24"]


def test_the_order_of_a_plan_is_changes_one_run_and_answers():
    after = plan(step("run", "tell me if it holds"), step("hold", "clamp the bottom edge", region="Edge-Bottom", dofs=[1, 2, 3, 4, 5, 6]))
    assert planner.check_plan(after, ASK, PLATE).reasons == [
        "step 2: a change after the run would not be in it: the changes come before the run"]
    early = plan(step("answer", "tell me if it holds", question="Does it hold?"))
    assert planner.check_plan(early, ASK, PLATE).reasons == [
        "step 1: an answer reads the result of the plan's run, so it comes after a run"]
    twice = plan(step("run", "tell me if it holds"), step("run", "tell me if it holds"))
    assert planner.check_plan(twice, ASK, PLATE).reasons == ["step 2: the plan runs the analysis once"]
    assert planner.check_plan(plan(), ASK, PLATE).reasons == ["the plan has no step and asks no question"]
    none = planner.check_plan(plan(unread=[{"quote": "clamp Edge-Middle", "reason": "not_offered"}]), "clamp Edge-Middle and run it", PLATE)
    assert none.reasons == ["no step on offer does what the sentence asks"]  # the card lists the words under it


def test_a_change_the_tools_refuse_makes_no_plan():
    refused = planner.check_plan(plan(step("free", "clamp the bottom edge", region="Edge-Top"), step("run", "tell me if it holds")), ASK, PLATE)
    assert not refused.ok and refused.reasons[0].startswith("step 1: ") and refused.steps == []


def test_a_pressure_is_spread_as_a_sine_only_when_the_sentence_says_so():
    """A pressure given as a sine over the area is the pressure tool's `distribution` (ADR-0054 amendment 2); the model may not suppose
    one the sentence does not give."""
    sentence = "press the face with 1 kPa as p0 sin(pi x / a) sin(pi y / b) and run it"
    raw = plan(step("pressure", "press the face with 1 kPa", region="Face", value="1", unit="kPa", distribution="sine"), step("run", "run it"))
    checked = planner.check_plan(raw, sentence, PLATE)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"] == {"action": "pressure", "region": "Face", "value": "1", "unit": "kPa", "distribution": "sine"}
    assert checked.steps[0]["line"] == ("Face: pressure of 0.001 MPa at its middle, falling as a double half-sine to nothing on its sides, "
                                        "pressing down on the plate (1 kPa as given), on the whole face")
    plain = "press the face with 1 kPa and run it"
    assert planner.check_plan(raw, plain, PLATE).reasons == [
        "step 1: the sentence does not give the pressure as a sine; a pressure is spread that way only when the sentence says so"]
    assert planner.check_plan(with_args(raw, 1, distribution=None), plain, PLATE).ok
    assert planner.plan_schema(PLATE)["properties"]["steps"]["items"]["properties"]["args"]["properties"]["distribution"] == {
        "anyOf": [{"type": "string", "enum": ["uniform", "sine"]}, {"type": "null"}]}


def test_a_coupons_size_is_the_geometrys_and_its_material_the_setups():
    sentence = "set the width to 20 mm, use AS4/8552 and run it"
    raw = plan(step("size", "set the width to 20 mm", key="width", value="20", unit="mm"),
               step("material", "use AS4/8552", key="library", value="as4-8552"), step("run", "run it"))
    checked = planner.check_plan(raw, sentence, COUPON)
    assert checked.ok, checked.reasons
    assert [(s["role"], s["tool"]) for s in checked.steps] == [("Geometry", "size"), ("Setup", "material"), ("Solver", "check"), ("Solver", "run"),
                                                               ("QA", "qa")]
    assert checked.steps[4]["line"] == planner.QA_LINES[False]  # a coupon is held by its grips: no held corners to look at
    assert checked.steps[0]["regions"] == [] and checked.steps[0]["change"] == {"action": "row", "key": "width", "value": "20", "unit": "mm"}


def test_a_question_back_stands_alone_and_the_unread_words_are_kept():
    sentence = "fix the end and pull it with 2 kN"
    asked = plan(question=QUESTION["question"], unread=[{"quote": "pull it with 2 kN", "reason": "refers_back"},
                                                        {"quote": "words not there", "reason": "not_offered"}])
    checked = planner.check_plan(asked, sentence, PLATE)
    assert checked.ok and checked.steps == [] and checked.question == QUESTION["question"]
    assert checked.unread == [{"quote": "pull it with 2 kN", "reason": "refers_back"}]  # words not in the sentence are left out


def test_an_answers_line_keeps_a_name_in_capitals():
    assert planner.answer_line("Does it hold at 2 kN?") == "Answer: does it hold at 2 kN?"
    assert planner.answer_line("Edge-Top reaction?") == "Answer: Edge-Top reaction?"
    assert planner.answer_line("Tsai-Wu margin?") == "Answer: Tsai-Wu margin?"


# ------------------------------------------------------------------------------------------- one call, one more try

class FakeWriter:
    """A writer that answers each plan with the next one scripted (a dict), or with no reading (None); never a model."""

    name = "anthropic"

    def __init__(self, *raws):
        self.raws, self.views = list(raws), []

    def plan(self, view, schema):
        self.views.append(view)
        raw = self.raws.pop(0)
        return Reading(None, "template", None, "the model could not be reached") if raw is None else Reading(raw, "anthropic", "claude-opus-5-5")


def test_a_plan_that_fails_the_checks_is_tried_once_more_with_the_reasons():
    writer = FakeWriter(with_args(GOOD, 2, value="2000", unit="N"), GOOD)
    made = planner.make_plan(writer, ASK, PLATE, [])
    assert made.state == "proposed" and made.steps == PROPOSED["steps"] and (made.writer, made.model) == ("anthropic", "claude-opus-5-5")
    assert "refused" not in writer.views[0]
    assert writer.views[1]["refused"]["reasons"] == [
        "step 2: 2000 is not a number the sentence writes; a value is copied as written and the tools convert it"]


def test_a_plan_that_fails_twice_is_refused_with_the_reasons():
    bad = with_args(GOOD, 2, value="2000", unit="N")
    made = planner.make_plan(FakeWriter(bad, bad), ASK, PLATE, [])
    assert made.state == "refused" and made.steps == [] and made.writer == "template" and made.model is None
    # the engineer's reason names the step by its quote, since the plan it numbers is never shown (ADR-0144 amendment 12)
    assert made.reason == "“pull the top edge with 2 kN”: 2000 is not a number the sentence writes; a value is copied as written and the tools convert it"
    retry = FakeWriter(bad, bad)
    planner.make_plan(retry, ASK, PLATE, [])
    assert retry.views[1]["refused"]["reasons"] == [  # the model's one more try is given the numbered reasons
        "step 2: 2000 is not a number the sentence writes; a value is copied as written and the tools convert it"]
    gone = planner.make_plan(FakeWriter(bad, None), ASK, PLATE, [])
    assert gone.state == "refused" and "2000" in gone.reason


def test_a_problem_stated_whole_is_one_request_and_the_model_sees_all_of_it_on_both_tries():
    long = whole(ASK)
    assert len(long) == MAX_MESSAGE and PlanRequest(ask=long).ask == long
    with pytest.raises(ValueError, match="at most 6000 characters"):
        PlanRequest(ask=long + "x")
    writer = FakeWriter(with_args(GOOD, 2, value="2000", unit="N"), GOOD)
    made = planner.make_plan(writer, long, PLATE, [])
    assert made.state == "proposed" and [view["sentence"] for view in writer.views] == [long, long]


def test_no_model_is_unavailable_and_the_cap_on_calls_says_so():
    assert planner.make_plan(TemplateAssistant(), ASK, PLATE, []).state == "unavailable"
    limited = planner.make_plan(LimitedAssistant(5), ASK, PLATE, [])
    assert limited.state == "unavailable" and limited.reason == "the day's limit of free-text readings for this sign-in is reached"


# ------------------------------------------------------------------------------------------- the values a run takes and the steps as they go

@pytest.mark.parametrize("case", PLATE_SETUP["values"], ids=lambda c: c["name"])
def test_a_plates_run_values_are_the_pages(case):
    assert planner.run_values({"form": case["form"], "plate": case["plate"]}, False) == case["values"]


@pytest.mark.parametrize("case", PLATE_SETUP["coupons"], ids=lambda c: c["name"])
def test_a_coupons_run_values_are_the_pages(case):
    """What the page sends for a coupon's run (`workspaceValues`), held by `tests/setup-tools.test.ts` to the same cases."""
    assert planner.run_values({"form": case["form"], "plate": {}}, False) == case["values"]


def test_a_coupons_run_values_are_the_tension_screens():
    form = {**COUPON["form"], "element_size": "1.5", "own_E1": "160000", "G13": "5000", "standard": "none"}
    assert planner.run_values({"form": form, "plate": {}}, False) == {
        "form_version": tools.form_definition()["form_version"], "input": "tension", "library": "im7-8552", "ply_1": 0, "ply_2": 90,
        "symmetric": "yes", "standard": "none", "G13": 5000, "control": "displacement", "value": 1, "length": 250, "width": 25,
        "element_size": 1.5}  # no own constant beside a library material; an element size that is not the blank form's is sent
    assert "element_size" not in planner.run_values({"form": {**form, "element_size": "2"}, "plate": {}}, False)  # the blank form's 2.0
    assert planner.run_values({"form": {**form, "units": "in-psi"}, "plate": {}}, False)["units"] == "in-psi"
    assert planner.run_values({"form": form, "plate": {}}, True) == tools.form_values(form)
    assert planner.run_by({"form": form}) == "studio" and planner.run_by({"form": {**form, "filled_by": "A. Engineer"}}) == "A. Engineer"


def test_steps_are_reported_until_the_plan_is_done_or_stopped():
    steps = json.loads(json.dumps(RUNNING["plan"]["steps"]))
    assert planner.report_step(steps, 4, "done", None) == "running"
    assert planner.report_step(steps, 5, "done", "every check passes") == "running"
    assert planner.report_step(steps, 6, "done", None) == "done" and steps[4]["note"] == "every check passes"
    assert planner.report_step(steps, 6, "done", None) == "done"  # the same report twice changes nothing
    with pytest.raises(planner.StepRefused, match="has ended"):
        planner.report_step(steps, 6, "failed", "late")
    with pytest.raises(planner.StepRefused, match="the server's"):
        planner.report_step(steps, 3, "done", None)
    with pytest.raises(LookupError):
        planner.report_step(steps, 9, "done", None)
    stopped = json.loads(json.dumps(RUNNING["plan"]["steps"]))
    assert planner.report_step(stopped, 4, "failed", "the solver stopped") == "stopped"
    assert [s["state"] for s in stopped] == ["done", "done", "done", "failed", "skipped", "skipped"]


def test_the_states_and_features_are_the_ones_the_migration_allows():
    spec = util.spec_from_file_location("m0017", ROOT / "api" / "alembic" / "versions" / "0017_agent_plans.py")
    migration = util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    # 0024 added the orchestrator's `plan_stages` (ADR-0191), 0025 the Report agent's `write_report` (ADR-0192), 0029 the answer checks' three (ADR-0120 amendment 3)
    assert migration.FEATURES == tuple(f for f in FEATURES if f not in ("plan_stages", "write_report", "check_reader", "check_judge", "check_mcp")) and "plan_steps" in FEATURES
    assert migration.STATES == PLAN_STATES == planner.STATES and PLANS_UNCOUNTED == planner.UNCOUNTED


def test_the_days_planned_requests_are_thirty_unless_set():
    assert load_settings({RECORDING_VARIABLE: "off"}).agent_requests_per_user_per_day == 30
    assert load_settings({DATABASE_VARIABLE: "postgresql://x@y/z", AGENT_REQUESTS_PER_DAY_VARIABLE: "5"}).agent_requests_per_user_per_day == 5
    for bad in ("0", "many", "-3"):
        with pytest.raises(RuntimeError, match=AGENT_REQUESTS_PER_DAY_VARIABLE):
            load_settings({DATABASE_VARIABLE: "postgresql://x@y/z", AGENT_REQUESTS_PER_DAY_VARIABLE: bad})
    with pytest.raises(RuntimeError, match="needs run records on"):
        load_settings({RECORDING_VARIABLE: "off", AGENT_REQUESTS_PER_DAY_VARIABLE: "5"})


# ------------------------------------------------------------------------------------------- the routes

STUDIO = r'''
"""A stand-in for fea/tools/studio_tool.py's check: a plate held nowhere, or a coupon with no length, is blocked; the values it was
given are written down for the test."""
import argparse, json, pathlib
parser = argparse.ArgumentParser()
parser.add_argument("--every-test", action="store_true")
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("check"); p.add_argument("values"); p.add_argument("--out", required=True)
args = parser.parse_args()
values = json.loads(pathlib.Path(args.values).read_text(encoding="utf-8"))
with open(SEEN, "a", encoding="utf-8") as seen:
    seen.write(json.dumps({"values": values, "every": args.every_test}) + "\n")
out = pathlib.Path(args.out)
out.mkdir(parents=True)
problems = []
if values.get("test") == "plate" and not values.get("supports"):
    problems.append("values.json: the plate is held nowhere, so it can move freely")
if "length" not in values:
    problems.append("values.json: Length (mm): required")
items = [{"id": "supports", "label": "Supports", "state": "fail" if problems else "pass", "message": problems[0] if problems else "held", "rows": []}]
(out / "checklist.json").write_text(json.dumps({"items": items, "designation": "IM7-PLT-L1", "coupon_exists": False, "attempts": 0,
                                                "state": "blocked" if problems else "ready", "problems": problems}))
if not problems:
    (out / "preview.json").write_text(json.dumps({"units": "mm-MPa", "mesh": {"element_count": 1200}}))
'''


class Scripted:
    """The client the Claude writer calls: each call is answered with the next plan scripted, as JSON, and what it was asked is kept."""

    def __init__(self, *plans):
        self.plans, self.asked = list(plans), []
        outer = self

        class Messages:
            def create(self, **kwargs):
                outer.asked.append(kwargs)
                return answer(json.dumps(outer.plans.pop(0)))

        self.beta = SimpleNamespace(messages=Messages())


@pytest.fixture
def planning(empty_runs, monkeypatch, tmp_path):
    """The API behind Cloudflare Access with run records on, the job queue's front with a stand-in check, and no model until a test
    scripts one."""
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    monkeypatch.setenv(ACCESS_TEAM_DOMAIN_VARIABLE, TEAM)
    monkeypatch.setenv(ACCESS_AUDIENCE_VARIABLE, AUDIENCE)
    seen = tmp_path / "seen.jsonl"
    studio = tmp_path / "studio.py"
    studio.write_text(STUDIO.replace("SEEN", repr(str(seen))), encoding="utf-8")
    store = MemoryStore()
    with TestClient(app, headers={"X-Anisotropy-Actor": "browser", access.HEADER: token()}) as client:
        app.state.access_verifier = access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for)
        jobs = CouponJobs([sys.executable, "-c", "pass"], job_recorder(app), tmp_path / "jobs", studio=[sys.executable, str(studio)], store=store,
                          table=empty_runs, role="queue")
        monkeypatch.setattr(app.state, "coupon_jobs", jobs, raising=False)
        monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
        yield SimpleNamespace(client=client, jobs=jobs, engine=empty_runs, seen=seen, store=store)


def scripted(monkeypatch, *plans) -> Scripted:
    client = Scripted(*plans)
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=client))
    return client


def project(client, content: dict = PLATE, kind: str = "fea", headers: dict | None = None) -> str:
    pid = str(uuid.uuid4())
    made = client.put(f"/v1/projects/{pid}", json={"kind": kind, "name": "Bracket for the north site", "content": content}, headers=headers or {})
    assert made.status_code == 201, made.text
    return pid


def calls(engine) -> list[ModelCallRow]:
    with Session(engine) as session:
        return list(session.scalars(select(ModelCallRow).order_by(ModelCallRow.called_at)))


def has_keys(ours: dict, theirs: dict) -> None:
    """Every key of the contract's answer is in ours (ours may add keys, never drop or rename one)."""
    missing = set(theirs) - set(ours)
    assert not missing, f"missing keys {sorted(missing)}"


def a_plan(client, pid: str, ask: str = ASK, **headers):
    asked = client.post(f"/v1/projects/{pid}/plans", json={"ask": ask}, headers=headers)
    assert asked.status_code == 200, asked.text
    return asked


@needs_test_database
def test_a_plan_is_proposed_in_the_contracts_shape_and_its_call_kept(planning, monkeypatch):
    model = scripted(monkeypatch, GOOD)
    pid = project(planning.client)
    asked = a_plan(planning.client, pid)
    body = asked.json()
    has_keys(body, PROPOSED)
    for ours, theirs in zip(body["steps"], PROPOSED["steps"]):
        assert set(ours) == set(theirs)
    assert body["steps"] == PROPOSED["steps"] and body["done"] == PROPOSED["done"]
    if os.environ.get("ANISOTROPY_WRITE_PLANNER_FIXTURES") == "1":
        (FIXTURES / "plan-proposed.json").write_text(json.dumps({**PROPOSED, "run_card": body["run_card"]}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        assert body["run_card"] == PROPOSED["run_card"]  # what the card says of its run (ADR-0251 amendment 2)
    assert (body["state"], body["project"], body["ask"], body["writer"], body["model"]) == ("proposed", pid, ASK, "anthropic", "claude-opus-5-5")
    assert body["base"] == tools.content_digest(PLATE) and body["requests_left"] == 29 and body["job"] is None and body["version"] is None
    assert body["question"] is None and body["reason"] is None and body["approved_at"] is None and body["withheld"] is False
    assert body["run_id"] == asked.headers[RUN_ID_HEADER]
    with planning.engine.connect() as connection:
        run = connection.execute(text("SELECT endpoint, llm_provider, llm_model_version, user_email, inputs FROM runs WHERE id = :id"),
                                 {"id": body["run_id"]}).one()
    # the route's template, not its path: the ids would not fit the column, and the weekly views would split by project
    assert tuple(run) == ("/v1/projects/{project_id}/plans", "anthropic", "claude-opus-5-5", EMAIL, {"ask": ASK})
    [call] = calls(planning.engine)
    assert (call.feature, call.user_email, call.actor, str(call.run_id)) == ("plan_steps", EMAIL, "browser", body["run_id"])
    [request] = model.asked
    shown = request["messages"][0]["content"]
    assert ASK in shown and "Edge-Bottom" in shown
    assert EMAIL not in shown and "north site" not in shown and "A. Engineer" not in shown and pid not in shown  # R-11
    assert request["output_config"]["format"]["schema"] == planner.plan_schema(PLATE)
    again = planning.client.get(f"/v1/projects/{pid}/plans/{body['id']}").json()
    assert again["steps"] == body["steps"] and again["requests_left"] == 29 and again["run_id"] is None


@needs_test_database
def test_a_number_not_in_the_sentence_is_tried_again_then_refused(planning, monkeypatch):
    bad = with_args(GOOD, 2, value="2000", unit="N")
    model = scripted(monkeypatch, bad, bad)
    body = a_plan(planning.client, project(planning.client)).json()
    assert body["state"] == "refused" and body["steps"] == [] and body["withheld"] is True and body["model"] is None
    # the page never shows the plan's steps, so a refused step is named by its quote (ADR-0144 amendment 12)
    assert body["reason"] == "“pull the top edge with 2 kN”: 2000 is not a number the sentence writes; a value is copied as written and the tools convert it"
    assert body["requests_left"] == 29  # a model was asked: it counts
    assert len(model.asked) == 2 and "refused" in json.loads(model.asked[1]["messages"][0]["content"])
    assert [c.feature for c in calls(planning.engine)] == ["plan_steps", "plan_steps"]


@needs_test_database
def test_an_unknown_region_or_too_many_steps_is_refused_and_a_fixed_plan_is_kept(planning, monkeypatch):
    nowhere = with_args(GOOD, 1, region="Edge-Middle")
    scripted(monkeypatch, nowhere, GOOD)
    kept = a_plan(planning.client, project(planning.client)).json()
    assert kept["state"] == "proposed" and kept["steps"] == PROPOSED["steps"]
    long = plan(*[step("hold", "clamp the bottom edge", region="Edge-Bottom", dofs=[1, 2, 3])] * 22, step("run", "tell me if it holds"))
    scripted(monkeypatch, long, nowhere)
    refused = a_plan(planning.client, project(planning.client)).json()
    assert refused["state"] == "refused" and "Edge-Middle is not a region of this model" in refused["reason"]


@needs_test_database
def test_a_question_back_is_answered_in_the_contracts_shape(planning, monkeypatch):
    scripted(monkeypatch, plan(question=QUESTION["question"]))
    body = a_plan(planning.client, project(planning.client), QUESTION["ask"]).json()
    has_keys(body, QUESTION)
    assert (body["state"], body["steps"], body["done"], body["question"]) == ("question", [], [], QUESTION["question"])
    assert body["requests_left"] == 29


@needs_test_database
def test_with_no_model_the_plan_is_unavailable_and_not_counted(planning):
    body = a_plan(planning.client, project(planning.client)).json()
    assert (body["state"], body["writer"], body["model"], body["requests_left"]) == ("unavailable", "template", None, 30)
    assert calls(planning.engine) == []


@needs_test_database
def test_past_the_days_planned_requests_no_model_is_called(planning, monkeypatch):
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, agent_requests_per_user_per_day=1))
    model = scripted(monkeypatch, GOOD)
    pid = project(planning.client)
    assert a_plan(planning.client, pid).json()["requests_left"] == 0
    capped = a_plan(planning.client, pid).json()
    assert (capped["state"], capped["reason"], capped["requests_left"], capped["steps"]) == ("capped", planner.PLAN_LIMIT_REASON, 0, [])
    assert len(model.asked) == 1 and len(calls(planning.engine)) == 1
    with Session(planning.engine) as session:
        assert [row.state for row in session.scalars(select(AgentPlanRow).order_by(AgentPlanRow.created_at))] == ["proposed", "capped"]
    other = project(planning.client, headers={access.HEADER: token(email="other@example.com")})
    scripted(monkeypatch, GOOD)
    assert a_plan(planning.client, other, **{access.HEADER: token(email="other@example.com")}).json()["state"] == "proposed"  # per person


def _named(engine) -> list[tuple]:
    with Session(engine) as session:
        rows = session.scalars(select(AgentPlanRow).order_by(AgentPlanRow.created_at))
        return [(row.state, row.planner, row.planner_version, row.agents) for row in rows]


@needs_test_database
def test_a_plan_names_the_planner_and_agents_whose_words_its_model_was_given(planning, monkeypatch):
    """ADR-0185 amendment 4: a model asked, the row names the planner, its version and each agent's; no model asked, none."""
    from anisotropy_api import specialists

    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, agent_requests_per_user_per_day=2))
    words = planner.SPECIALIST
    agents = {name: specialists.agent(name).version for name in words.agents}
    assert set(agents) == {"composite", "cad", "fea", "layup"} and all(len(v) == 12 for v in agents.values())
    pid = project(planning.client)
    a_plan(planning.client, pid)  # no model: unavailable
    bad = with_args(GOOD, 2, value="2000", unit="N")
    scripted(monkeypatch, GOOD, bad, bad)
    a_plan(planning.client, pid)  # proposed
    a_plan(planning.client, pid)  # tried again, refused: a model was asked all the same
    a_plan(planning.client, pid)  # capped: no model asked
    named = ("coupon-plate", words.version, agents)
    assert _named(planning.engine) == [("unavailable", None, None, {}), ("proposed", *named), ("refused", *named), ("capped", None, None, {})]


@needs_test_database
def test_the_planner_and_its_version_are_named_together(planning):
    insert = text("INSERT INTO agent_plans (id, kind, project_id, actor, ask, state, steps, base, unread, writer, planner, planner_version, "
                  "created_at, updated_at) VALUES (:id, 'repair', NULL, 'browser', 'x', 'proposed', '[]', :base, '[]', 'template', :planner, "
                  ":version, now(), now())")
    with pytest.raises(IntegrityError), planning.engine.begin() as connection:
        connection.execute(insert, {"id": str(uuid.uuid4()), "base": "0" * 64, "planner": "repair", "version": None})
    with planning.engine.begin() as connection:
        connection.execute(insert, {"id": str(uuid.uuid4()), "base": "0" * 64, "planner": "repair", "version": "0" * 12})
        assert connection.execute(text("SELECT agents FROM agent_plans")).scalar_one() == {}


@needs_test_database
def test_the_migration_naming_the_planner_goes_down_and_up(planning):
    from alembic import command

    from conftest import alembic_config

    config = alembic_config(TEST_URL)
    command.downgrade(config, "0021")
    try:
        with planning.engine.connect() as connection:
            columns = connection.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'agent_plans'")).scalars()
            assert not {"planner", "planner_version", "agents"} & set(columns)
    finally:
        command.upgrade(config, "head")


@needs_test_database
def test_a_service_tokens_plans_are_not_counted(planning, monkeypatch):
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, agent_requests_per_user_per_day=1))
    service = {access.HEADER: service_token()}
    pid = project(planning.client, headers=service)
    scripted(monkeypatch, GOOD, GOOD)
    first, second = a_plan(planning.client, pid, **service).json(), a_plan(planning.client, pid, **service).json()
    assert (first["state"], second["state"], first["requests_left"], second["requests_left"]) == ("proposed", "proposed", None, None)
    assert [c.user_email for c in calls(planning.engine)] == [None, None]


@needs_test_database
def test_only_a_models_project_is_planned(planning):
    pid = project(planning.client, {"form": {"title": "a laminate"}}, kind="laminate")
    refused = planning.client.post(f"/v1/projects/{pid}/plans", json={"ask": ASK})
    assert refused.status_code == 422 and "no model to plan on" in refused.json()["detail"] and RUN_ID_HEADER in refused.headers
    for ask in ("", "   ", "x" * (MAX_MESSAGE + 1)):
        assert planning.client.post(f"/v1/projects/{pid}/plans", json={"ask": ask}).status_code == 422


@needs_test_database
def test_an_approval_applies_the_changes_as_a_version_checks_and_starts_the_run(planning, monkeypatch):
    scripted(monkeypatch, GOOD)
    pid = project(planning.client)
    proposed = a_plan(planning.client, pid).json()
    approved = planning.client.post(f"/v1/projects/{pid}/plans/{proposed['id']}/approve", json={"base": proposed["base"]})
    assert approved.status_code == 200, approved.text
    body = approved.json()
    has_keys(body, RUNNING)
    for part in ("plan", "project", "version", "job"):
        has_keys(body[part], RUNNING[part])
    has_keys(body["version"]["run"], RUNNING["version"]["run"])
    assert [s["state"] for s in body["plan"]["steps"]] == ["done", "done", "done", "running", "planned", "planned"]
    assert body["plan"]["state"] == "running" and body["plan"]["approved_at"] is not None and body["plan"]["requests_left"] == 29
    job = body["job"]
    assert job["state"] == "queued" and job["project_id"] == pid and job["user_email"] == EMAIL
    assert body["plan"]["job"] == job["job_id"] and approved.headers[ENQUEUE_HEADER] == job["job_id"]
    assert approved.headers["Location"] == f"/v1/coupon-jobs/{job['job_id']}" and approved.headers[RUN_ID_HEADER] == body["run_id"]
    version = body["version"]
    assert (version["n"], version["by"], version["why"], version["changes"]) == (1, "assistant", ASK, PROPOSED["done"])
    assert version["run"] == {"job": job["job_id"], "result": None} and body["plan"]["version"] == version
    assert version["plate"] == RUNNING["version"]["plate"] and body["project"]["content"]["plate"] == RUNNING["project"]["content"]["plate"]
    assert body["check"]["state"] == "ready" and body["project"]["designation"] == "IM7-PLT-L1"
    # the run is the one the page would start: its values as `workspaceValues` writes them, by "studio", no PDF, and every test for a plate
    values = planner.run_values(body["project"]["content"], app.state.settings.all_tests)
    assert values["supports"] == [{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}] and values["loads"] == [{"region": "Edge-Top", "dof": 2, "total": 2000}]
    [seen] = [json.loads(line) for line in planning.seen.read_text(encoding="utf-8").splitlines()]
    assert seen == {"values": values, "every": True}
    with planning.engine.connect() as connection:
        source, options = connection.execute(text("SELECT source, options FROM jobs WHERE id = :id"), {"id": job["job_id"]}).one()
    assert json.loads(planning.store.objects[source][0]) == values
    assert options == ["--run-by", "A. Engineer", "--no-pdf", "--every-test"]  # a plate is offered every test (ADR-0089 amendment 8)
    assert planning.client.get(f"/v1/projects/{pid}/versions").json()[-1]["run"]["job"] == job["job_id"]


@needs_test_database
def test_a_plan_is_approved_once_and_never_over_a_changed_model(planning, monkeypatch):
    scripted(monkeypatch, GOOD, GOOD)
    pid = project(planning.client)
    first = a_plan(planning.client, pid).json()
    wrong = planning.client.post(f"/v1/projects/{pid}/plans/{first['id']}/approve", json={"base": "0" * 64})
    assert wrong.status_code == 409 and "changed since" in wrong.json()["detail"]
    assert planning.client.post(f"/v1/projects/{pid}/plans/{first['id']}/approve", json={"base": first["base"]}).status_code == 200
    twice = planning.client.post(f"/v1/projects/{pid}/plans/{first['id']}/approve", json={"base": first["base"]})
    assert twice.status_code == 409 and "approved already" in twice.json()["detail"]
    second = a_plan(planning.client, pid).json()  # worked out on the setup the first one made
    edited = planning.client.put(f"/v1/projects/{pid}", json={"kind": "fea", "name": "Bracket", "content": PLATE})
    assert edited.status_code == 200
    stale = planning.client.post(f"/v1/projects/{pid}/plans/{second['id']}/approve", json={"base": second["base"]})
    assert stale.status_code == 409 and "changed since" in stale.json()["detail"]
    assert planning.client.get(f"/v1/projects/{pid}/plans/{second['id']}").json()["state"] == "proposed"
    assert len(planning.client.get(f"/v1/projects/{pid}/versions").json()) == 1


@needs_test_database
def test_a_plan_kept_before_its_changes_were_held_to_the_run_is_not_applied(planning, monkeypatch):
    """ADR-0144 amendment 43: an own strength beside the library's material, planned before plans were refused for it, changes nothing."""
    scripted(monkeypatch, GOOD, GOOD)
    coupon = {"form": {"test": "unnotched tension", "units": "mm-MPa", "length": "250", "width": "25", "library": "im7-8552", "ply_1": "0", "symmetric": "yes",
                       "control": "displacement", "value": "1"}, "plate": {"supports": [], "loads": [], "regions": []}}
    pid = project(planning.client, coupon)
    kept = a_plan(planning.client, pid).json()
    steps = [{"n": 1, "tool": "material", "agent": "fea", "state": "planned", "say": "F1t", "note": None, "quote": "F1t 1800 MPa",
              "change": {"action": "row", "key": "own_F1t", "value": "1800", "unit": "MPa"}}]
    base = tools.content_digest(planning.client.get(f"/v1/projects/{pid}").json()["content"])
    update_plan(planning.engine, uuid.UUID(kept["id"]), state="proposed", steps=steps, base=base)
    refused = planning.client.post(f"/v1/projects/{pid}/plans/{kept['id']}/approve", json={"base": base})
    assert refused.status_code == 409 and "Nothing was changed" in refused.json()["detail"] and "F1t" in refused.json()["detail"], refused.text
    assert "own_F1t" not in planning.client.get(f"/v1/projects/{pid}").json()["content"]["form"]
    assert planning.client.get(f"/v1/projects/{pid}/versions").json() == []


@needs_test_database
def test_an_own_plys_old_strengths_are_asked_about_and_kept_only_when_said(planning, monkeypatch):
    """ADR-0144 amendment 45, through the routes: the question, the answer sent after the sentence, an approval that cannot ask, and typed changes."""
    own = {"test": "unnotched tension", "units": "mm-MPa", "length": "250", "width": "25", "ply_1": "0", "symmetric": "yes", "control": "displacement", "value": "1",
           "own_E1": "165000", "own_E2": "9000", "own_G12": "5000", "own_nu12": "0.3", "own_F1t": "2501"}
    ask, change = "Set E1 to 60 GPa", {"tool": "material", "args": {**dict.fromkeys(planner.ARGS), "key": "own_E1", "value": "60", "unit": "GPa"}, "quote": "Set E1 to 60 GPa"}
    plan = {"question": None, "unread": [], "steps": [change]}
    scripted(monkeypatch, plan, plan, plan)
    pid = project(planning.client, {"form": own, "plate": {"supports": [], "loads": [], "regions": []}})
    first = a_plan(planning.client, pid, ask).json()
    assert first["state"] == "question" and "F1t of 2501 MPa was given for the ply before" in first["question"], first
    kept, gone = (a_plan(planning.client, pid, f"{ask}. {said}").json() for said in ("the same", "not known"))
    rows = lambda made: {s["change"]["key"]: s["change"]["value"] for s in made["steps"]}  # noqa: E731
    assert rows(kept) == {"own_E1": "60", "own_F1t": "2501"} and rows(gone) == {"own_E1": "60", "own_F1t": ""}, (kept, gone)
    typed = {"changes": [{"action": "row", "key": "own_E1", "value": "60000"}], "apply": False}
    refused = planning.client.post(f"/v1/projects/{pid}/setup-changes", json=typed).json()
    assert not refused["ok"] and "ask the engineer" in refused["refused"][0]["reason"], refused
    old = [s for s in kept["steps"] if s["change"]["key"] == "own_E1"]  # a plan kept from before plans were held to this
    update_plan(planning.engine, uuid.UUID(kept["id"]), state="proposed", steps=old)
    stopped = planning.client.post(f"/v1/projects/{pid}/plans/{kept['id']}/approve", json={"base": kept["base"]})
    assert stopped.status_code == 409 and "F1t of 2501 MPa was given for the ply before" in stopped.json()["detail"], stopped.text
    done = planning.client.post(f"/v1/projects/{pid}/plans/{gone['id']}/approve", json={"base": gone["base"]})
    assert done.status_code == 200 and not done.json()["project"]["content"]["form"].get("own_F1t"), done.text


@needs_test_database
def test_a_setup_check_that_does_not_pass_stops_the_plan_before_its_run(planning, monkeypatch):
    sentence = "free the bottom edge and run it"
    scripted(monkeypatch, plan(step("free", "free the bottom edge", region="Edge-Bottom"), step("run", "run it")))
    pid = project(planning.client, PULLED)
    proposed = a_plan(planning.client, pid, sentence).json()
    body = planning.client.post(f"/v1/projects/{pid}/plans/{proposed['id']}/approve", json={"base": proposed["base"]}).json()
    assert body["plan"]["state"] == "stopped" and body["job"] is None and body["check"]["state"] == "blocked"
    assert [(s["tool"], s["state"]) for s in body["plan"]["steps"]] == [("free", "done"), ("check", "failed"), ("run", "skipped"), ("qa", "skipped")]
    assert body["plan"]["steps"][1]["note"] == "values.json: the plate is held nowhere, so it can move freely"
    assert body["version"]["n"] == 1 and body["version"]["run"] is None  # the change stands as a version; nothing ran


@needs_test_database
def test_a_busy_solver_or_the_days_cap_on_analyses_stops_the_plan_at_its_run(planning, monkeypatch):
    scripted(monkeypatch, GOOD)
    pid = project(planning.client)
    proposed = a_plan(planning.client, pid).json()

    def busy(*_args, **_kwargs):
        raise JobBusy(uuid.uuid4())

    monkeypatch.setattr(planning.jobs, "start", busy)
    stopped = planning.client.post(f"/v1/projects/{pid}/plans/{proposed['id']}/approve", json={"base": proposed["base"]})
    assert stopped.status_code == 200 and ENQUEUE_HEADER not in stopped.headers
    body = stopped.json()
    assert body["plan"]["state"] == "stopped" and body["job"] is None and body["check"]["state"] == "ready"
    assert [s["state"] for s in body["plan"]["steps"]] == ["done", "done", "done", "failed", "skipped", "skipped"]
    assert body["plan"]["steps"][3]["note"] == "Another analysis is running. Wait for it to finish, then run this one."


@needs_test_database
def test_a_persons_running_analysis_stops_the_next_plan_at_its_run(planning, monkeypatch):
    planning.jobs.per_day = 5  # the hosted tier's per-user limits: one running job a person
    scripted(monkeypatch, GOOD, GOOD)
    pid = project(planning.client)
    first = a_plan(planning.client, pid).json()
    assert planning.client.post(f"/v1/projects/{pid}/plans/{first['id']}/approve", json={"base": first["base"]}).json()["job"] is not None
    second = a_plan(planning.client, pid).json()
    body = planning.client.post(f"/v1/projects/{pid}/plans/{second['id']}/approve", json={"base": second["base"]}).json()
    assert body["plan"]["state"] == "stopped" and body["job"] is None and "still waiting to start" in body["plan"]["steps"][3]["note"]


@needs_test_database
def test_the_steps_the_page_carries_are_reported_until_the_plan_is_done(planning, monkeypatch):
    scripted(monkeypatch, GOOD)
    pid = project(planning.client)
    proposed = a_plan(planning.client, pid).json()
    route = f"/v1/projects/{pid}/plans/{proposed['id']}/steps"
    early = planning.client.post(f"{route}/4", json={"state": "done"})
    assert early.status_code == 409 and "not approved" in early.json()["detail"]
    planning.client.post(f"/v1/projects/{pid}/plans/{proposed['id']}/approve", json={"base": proposed["base"]})
    assert planning.client.post(f"{route}/4", json={"state": "done"}).json()["state"] == "running"
    assert planning.client.post(f"{route}/5", json={"state": "done", "note": "every check passes"}).json()["state"] == "running"
    done = planning.client.post(f"{route}/6", json={"state": "done"})
    assert done.status_code == 200 and done.json()["state"] == "done" and done.json()["steps"][4]["note"] == "every check passes"
    assert planning.client.post(f"{route}/6", json={"state": "done"}).status_code == 200  # the same report twice
    server = planning.client.post(f"{route}/3", json={"state": "done"})
    assert server.status_code == 409 and "the server's" in server.json()["detail"]
    assert planning.client.post(f"{route}/9", json={"state": "done"}).status_code == 404
    assert planning.client.post(f"{route}/6", json={"state": "planned"}).status_code == 422
    assert planning.client.get(f"/v1/projects/{pid}/plans/{proposed['id']}").json()["state"] == "done"


@needs_test_database
def test_a_failed_answer_stops_the_plan(planning, monkeypatch):
    scripted(monkeypatch, GOOD)
    pid = project(planning.client)
    proposed = a_plan(planning.client, pid).json()
    planning.client.post(f"/v1/projects/{pid}/plans/{proposed['id']}/approve", json={"base": proposed["base"]})
    route = f"/v1/projects/{pid}/plans/{proposed['id']}/steps"
    planning.client.post(f"{route}/4", json={"state": "done"})
    planning.client.post(f"{route}/5", json={"state": "done"})
    failed = planning.client.post(f"{route}/6", json={"state": "failed", "note": "the answer was set aside by its number guard"}).json()
    assert failed["state"] == "stopped" and failed["steps"][5]["note"] == "the answer was set aside by its number guard"


@needs_test_database
def test_a_coupons_plan_runs_the_tension_screens_values(planning, monkeypatch):
    sentence = "set the width to 20 mm and run it"
    scripted(monkeypatch, plan(step("size", "set the width to 20 mm", key="width", value="20", unit="mm"), step("run", "run it")))
    pid = project(planning.client, COUPON)
    proposed = a_plan(planning.client, pid, sentence).json()
    assert [s["role"] for s in proposed["steps"]] == ["Geometry", "Solver", "Solver", "QA"]
    body = planning.client.post(f"/v1/projects/{pid}/plans/{proposed['id']}/approve", json={"base": proposed["base"]}).json()
    assert body["plan"]["state"] == "running" and body["project"]["content"]["form"]["width"] == "20"
    with planning.engine.connect() as connection:
        source, options = connection.execute(text("SELECT source, options FROM jobs WHERE id = :id"), {"id": body["job"]["job_id"]}).one()
    content = body["project"]["content"]
    sent = json.loads(planning.store.objects[source][0])
    assert sent == planner.run_values(content, app.state.settings.all_tests)
    if not app.state.settings.all_tests:  # the tension screen's own rows, as the page sends them
        assert sent == planner.tension_values(content["form"]) and sent["width"] == 20 and options == ["--run-by", "studio", "--no-pdf"]


@needs_test_database
def test_another_persons_plan_is_not_found(planning, monkeypatch):
    scripted(monkeypatch, GOOD)
    pid = project(planning.client)
    proposed = a_plan(planning.client, pid).json()
    other = {access.HEADER: token(email="other@example.com")}
    for answered in (planning.client.get(f"/v1/projects/{pid}/plans/{proposed['id']}", headers=other),
                     planning.client.post(f"/v1/projects/{pid}/plans/{proposed['id']}/approve", json={"base": proposed["base"]}, headers=other),
                     planning.client.post(f"/v1/projects/{pid}/plans/{proposed['id']}/steps/4", json={"state": "done"}, headers=other),
                     planning.client.post(f"/v1/projects/{pid}/plans", json={"ask": ASK}, headers=other)):
        assert answered.status_code == 404
    elsewhere = project(planning.client)
    assert planning.client.get(f"/v1/projects/{elsewhere}/plans/{proposed['id']}").status_code == 404  # a plan is its own project's
    assert planning.client.get(f"/v1/projects/{pid}/plans/{uuid.uuid4()}").status_code == 404
    assert planning.client.get(f"/v1/projects/{pid}/plans/{proposed['id']}").json()["state"] == "proposed"


def test_each_row_is_set_by_its_owners_step_and_another_owners_step_is_refused():
    """ADR-0210 amendment 3: the material is the Composite agent's step, a size the CAD agent's, a ply the Layup agent's and every other
    row the FEA agent's; a step that sets another owner's row is refused, naming the step that sets it. Each is a row change on the page."""
    assert [planner.row_tool(k) for k in ("library", "criteria", "own_E1", "width", "span", "hole_diameter", "ply_3", "symmetric",
                                          "ply_thickness", "test", "control", "value", "element_size")] == [
        "material", "material", "material", "size", "size", "size", "stack", "stack", "stack", "setting", "setting", "setting", "setting"]
    for row in planner.offered_rows(COUPON) + planner.offered_rows(PLATE):
        assert row["tool"] == planner.row_tool(row["key"]) and row["tool"] in planner.tool_names(COUPON)
    wrong = planner.check_plan(plan(step("size", "use AS4/8552", key="library", value="as4-8552"), step("run", "run it")),
                               "use AS4/8552 and run it", COUPON)
    assert wrong.reasons == ["step 1: the row library is set by a material step, not a size step"]
    right = planner.check_plan(plan(step("material", "use AS4/8552", key="library", value="as4-8552"), step("run", "run it")),
                               "use AS4/8552 and run it", COUPON)
    assert right.ok and right.steps[0]["tool"] == "material" and right.steps[0]["change"] == {"action": "row", "key": "library",
                                                                                               "value": "as4-8552"}
