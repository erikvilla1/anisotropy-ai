"""The planner on a bonded joint (ADR-0184 amendment 2): an engineer's sentence on the joint's page read by one call to the model into a
plan of the joint's own tools (the joint described in values, then answers), the checks that keep it or refuse it (every number the
sentence's, with its unit as written; a thickness in plies multiplied out by the engine, never by the model), and one approval that
makes the description on the joint the page holds and works it by hand. The contract with the page is `tests/fixtures/planner/`
(`joint-plan-proposed.json`, `joint-approve.json`), written from these answers with ANISOTROPY_WRITE_PLANNER_FIXTURES=1. A scripted
client plays the model, as api/tests/test_planner.py does: nothing here calls a model. Every joint and sentence here is our own."""

import json
import math
import re
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from anisotropy_engine.joint import describe_joint, described_words, joint_from_dict, joint_report
from anisotropy_api import access
from anisotropy_api import joint_planner as jp
from anisotropy_api.main import JOINT_PLANS, RUN_ID_HEADER, app
from anisotropy_api.new_plies import one_angle_written
from anisotropy_api.records import STALE_JOINT
from anisotropy_api.settings import ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, DATABASE_VARIABLE, RECORDING_VARIABLE, AccessSettings

from access_tokens import AUDIENCE, TEAM, key_for, token
from conftest import TEST_URL, needs_test_database, instructions
from schema_limits import assert_within_limits
from anisotropy_api.assistant import ClaudeAssistant
from test_planner import Scripted, calls, scripted
from test_planner_kinds import contract, run_of


def held() -> dict:
    """The joint on the page: our own aluminium doubler stepped onto a glass laminate, in mm-MPa."""
    return {"units": "mm-MPa",
            "adherends": {"load_in": {"name": "glass laminate", "modulus": 25000}, "load_out": {"name": "aluminium doubler", "modulus": 70000}},
            "steps": [{"length": 12, "load_in_thickness": 2.0, "load_out_thickness": 0.6},
                      {"length": 12, "load_in_thickness": 1.2, "load_out_thickness": 1.4}],
            "adhesives": [{"name": "paste", "shear_modulus": 600, "thickness": 0.25, "shear_strength": 30}],
            "applied": {"load": 150}}


WHOLE_ASK = ("A steel strap 0.04 in thick at its tip is stepped into a carbon panel over three steps 0.4 in long. In step 1 the panel is "
             "0.12 in and the strap 0.04 in, in step 2 the panel is 0.08 in and the strap 0.08 in, in step 3 the panel is 0.04 in and "
             "the strap 0.12 in. Steel 29 Msi, the panel 7.5 Msi. The adhesive: shear modulus 65 ksi, 0.006 in thick, shear strength 5.5 ksi. "
             "The load is 2500 lb/in. Where is the shear stress highest?")
PLIES_ASK = "make the panel 0.01 in plies: 7 plies in step 1 and 2 plies in step 3"


def said(path: str, value: str, unit: str = "") -> dict:
    return {"path": path, "value": value, "unit": unit}


def step(tool: str, quote: str, **given) -> dict:
    # an answer says what its question asks for (amendment 15): the largest shear stress unless a test says another
    asks = given.get("asks", "peak" if tool == "answer" else None)
    return {"tool": tool, "args": {"stated": given.get("stated", []), "whole": given.get("whole"), "question": given.get("question"), "asks": asks,
                                   "form": given.get("form"), "between": given.get("between"), "cases": given.get("cases")},
            "quote": quote}


def plan(*steps, question=None, unread=()) -> dict:
    return {"steps": list(steps), "question": question, "unread": list(unread)}


WHOLE = [said("units", "US"), said("adherends.load_out.modulus", "29", "Msi"), said("adherends.load_out.name", "steel strap"),
         said("adherends.load_in.modulus", "7.5", "Msi"), said("adherends.load_in.name", "carbon panel"), said("steps.count", "three"),
         said("steps.all.length", "0.4", "in"),
         said("steps.1.load_in_thickness", "0.12", "in"), said("steps.1.load_out_thickness", "0.04", "in"),
         said("steps.2.load_in_thickness", "0.08", "in"), said("steps.2.load_out_thickness", "0.08", "in"),
         said("steps.3.load_in_thickness", "0.04", "in"), said("steps.3.load_out_thickness", "0.12", "in"),
         said("adhesives.1.shear_modulus", "65", "ksi"), said("adhesives.1.thickness", "0.006", "in"), said("adhesives.1.shear_strength", "5.5", "ksi"),
         said("applied.load", "2500", "lb/in")]
GOOD = plan(step("describe", "A steel strap 0.04 in thick at its tip is stepped into a carbon panel over three steps 0.4 in long", stated=WHOLE, whole=True),
            step("answer", "Where is the shear stress highest?", question="Where is the shear stress highest?"))


def checked(raw: dict, ask: str = WHOLE_ASK, joint: dict | None = None):
    return jp.check_joint_plan(raw, ask, held() if joint is None else joint)


def with_entry(raw: dict, n: int, **changed) -> dict:
    """The plan with entry n of its description changed (n from 1)."""
    copied = json.loads(json.dumps(raw))
    copied["steps"][0]["args"]["stated"][n - 1].update(changed)
    return copied


# ------------------------------------------------------------------------------------------- what the model is shown and asked for

def test_the_model_sees_the_joints_values_and_never_its_names():
    view = jp.joint_view(WHOLE_ASK, held())
    assert view["sentence"] == WHOLE_ASK and [tool["name"] for tool in view["tools"]] == list(jp.JOINT_TOOLS)
    assert view["joint"]["steps"][1] == {"length": "12 mm", "load_in_thickness": "1.2 mm", "load_out_thickness": "1.4 mm"}
    assert view["joint"]["load"] == "150 N/mm" and view["joint"]["divisions"] == 1
    assert view["joint"]["adherends"]["load_in"] == {"modulus": "25000 MPa", "named": True}
    assert view["joint"]["adhesives"] == [{"shear_modulus": "600 MPa", "thickness": "0.25 mm", "shear_strength": "30 MPa", "named": True}]
    shown = json.dumps(view)
    assert "glass laminate" not in shown and "paste" not in shown and "aluminium" not in shown
    assert {path["path"] for path in view["paths"]} >= {"units", "steps.<n>.load_in_plies", "adherends.load_out.ply_thickness", "applied.load"}
    schema = jp.joint_schema()
    assert_within_limits(schema)
    assert schema["properties"]["steps"]["items"]["properties"]["args"]["required"] == list(jp.JOINT_ARGS)
    assert "minimum" not in json.dumps(schema) and "maxItems" not in json.dumps(schema)  # structured outputs take neither
    for words in ("load comes in through", "numbered from the joint's start", "never convert", "plies"):
        assert words in jp.SPECIALIST.instructions


def test_the_sentences_own_words_say_which_adherend_and_adhesive_it_means():
    """ADR-0184 amendment 25: a joint's names stay out of the view, and the words a sentence shares with one of them go in."""
    table = held()
    table["adherends"]["load_in"]["name"], table["adherends"]["load_out"]["name"] = "right laminate", "left laminate"
    table["adhesives"].append({**table["adhesives"][0], "name": "film FM-300"})
    called = lambda ask: [row.get("called_in_the_sentence") for part in (jp._held(table, ask),)  # noqa: E731
                          for row in (*part["adherends"].values(), *part["adhesives"])]
    assert called("G13 is 3.2 GPa in the Left one and 2.8 GPa in the right one") == [["right"], ["left"], None, None]
    assert called("both laminates are 2 mm thick") == [None, None, None, None], "a word both names hold names neither"
    assert called("the film's strength is 40 MPa and the paste's 28 MPa") == [None, None, ["paste"], ["film"]]
    shown = json.dumps(jp.joint_view("the film is 0.2 mm thick", table))
    assert "laminate\"" not in shown and "300" not in json.dumps(jp._held(table, "the film is 0.2 mm thick")), "only the sentence's own words"
    # a letter or a number is a name only with the word before it: "a plate" is not plate A, nor a load of 300 the film FM-300
    assert called("raise the load to 300 N/mm") == [None] * 4 and called("the FM 300 is 0.2 mm thick")[3] == ["fm", "fm 300"]
    table["adherends"]["load_in"]["name"], table["adherends"]["load_out"]["name"] = "plate A", "plate B"
    assert called("a load of 90 N/mm on a plate")[:2] == [None, None] and called("plate B is 3 mm thick")[:2] == [None, ["plate b"]]
    # an order's word alone, or a name that is not text, names nothing
    table["adherends"]["load_in"]["name"], table["adherends"]["load_out"]["name"] = "load in", None
    assert called("put the load in at 90 N/mm")[:2] == [None, None]
    for words in ("called_in_the_sentence", "on the left and the other on the right"):
        assert words in " ".join(jp.SPECIALIST.instructions.split())


# ------------------------------------------------------------------------------------------- the checks a plan passes

def test_an_answer_says_what_its_question_asks_for_and_the_step_carries_it_to_the_page():
    """ADR-0184 amendment 15: the reader of the sentence names what each question asks, so the page answers by that, not by its words."""
    ask = "How hard is the film worked at the two ends of each land?"
    out = checked(plan(step("answer", ask, question=ask, asks="stations")), ask)
    assert out.ok and out.steps[0]["change"] == {"asks": "stations", "form": "curve"} and out.steps[0]["question"] == ask
    assert out.steps[0]["line"] == "Answer: how hard is the film worked at the two ends of each land? (read as: the adhesive's shear stress along each step, its start and end included)"
    assert set(jp.ASKS_WORDS) == set(jp.JOINT_ASKS)
    for words in ("states nothing: it is an answer alone", "plan nothing, ask nothing"):
        assert words in jp.SPECIALIST.instructions
    for missing in (None, "", "shear", "Stations"):
        refused = checked(plan(step("answer", ask, question=ask, asks=missing)), ask)
        assert not refused.ok and "asks is one of limit, failure, breaks, yielded, combined, transverse, bondline, temperature, peak, stations, forces, steps, equations, design, place, outside, whole" in refused.reasons[0]
    assert jp.joint_schema()["properties"]["steps"]["items"]["properties"]["args"]["properties"]["asks"]["anyOf"][0]["enum"] == list(jp.JOINT_ASKS)
    assert "chosen by what the question wants and not by its words" in jp.SPECIALIST.instructions
    assert all(kind in jp.JOINT_TOOL_WORDS["answer"][1]["asks"] for kind in jp.JOINT_ASKS)


def test_a_joint_stated_whole_is_described_by_the_engine_in_the_units_it_was_written_in():
    out = checked(GOOD)
    assert out.ok, out.reasons
    describe, answer = out.steps
    assert (describe["n"], describe["role"], describe["tool"], answer["tool"], answer["role"]) == (1, "Setup", "describe", "answer", "Report")
    assert describe["line"] == ("State the joint anew: in US (in, Msi, ksi, lb/in); the load-out adherend: 29 Msi, “steel strap”; the load-in "
                                "adherend: 7.5 Msi, “carbon panel”; 3 steps; every step: 0.4 in long; step 1: load-in 0.12 in, load-out 0.04 in; "
                                "step 2: load-in 0.08 in, load-out 0.08 in; step 3: load-in 0.04 in, load-out 0.12 in; adhesive 1: shear modulus "
                                "65 ksi, 0.006 in thick, shear strength 5.5 ksi; the load 2500 lb/in")
    assert describe["change"]["whole"] is True and describe["change"]["stated"][5] == {"path": "steps.count", "value": 3, "unit": None}
    assert describe["change"]["stated"][1] == {"path": "adherends.load_out.modulus", "value": 29.0, "unit": "Msi"}
    assert answer["question"] == "Where is the shear stress highest?" and answer["line"] == "Answer: where is the shear stress highest? (read as: the largest shear stress)"
    table = describe_joint(held(), describe["change"]["stated"], True)
    assert table["adherends"]["load_out"] == {"modulus": 29.0, "name": "steel strap"} and len(table["steps"]) == 3
    assert joint_report(joint_from_dict(table))["adhesives"][0]["elastic_limit_load"] is not None


def test_a_change_keeps_the_rest_and_a_thickness_in_plies_is_multiplied_out_by_the_engine():
    raw = plan(step("describe", PLIES_ASK, stated=[said("units", "US"), said("adherends.load_in.ply_thickness", "0.01", "in"),
                                                   said("steps.1.load_in_plies", "7"), said("steps.3.load_in_plies", "2")], whole=False))
    third = [{"path": "steps.3.length", "value": 5, "unit": None}, {"path": "steps.3.load_in_thickness", "value": 1, "unit": None},
             {"path": "steps.3.load_out_thickness", "value": 2, "unit": None}]
    joint = describe_joint(held(), third)  # a third step on the page
    out = checked(raw, PLIES_ASK, joint)
    assert out.ok, out.reasons
    line = out.steps[0]["line"]
    assert line == "Describe the joint: in US (in, Msi, ksi, lb/in); the load-in adherend: plies 0.01 in thick; step 1: load-in 0.07 in (7 plies); " \
                   "step 3: load-in 0.02 in (2 plies)"


PLACES_ASK = "report the bondline's shear at the ends and the middle of each step, and at the quarter points if that is easy"


@pytest.mark.parametrize("written", ["mid-length", "midway", "half-way"])
def test_other_words_for_the_middle_of_every_step_set_its_two_parts(written):
    # amendment 10: "at its mid-length" is the middle of every step, as "the middle" is; the word is still the sentence's
    ask = f"give the shear stress at both ends of each step and at its {written}"
    raw = plan(step("describe", ask, stated=[said("stations.divisions", written)], whole=False))
    out = checked(raw, ask)
    assert out.ok, out.reasons
    assert out.steps[0]["change"]["stated"] == [{"path": "stations.divisions", "value": 2, "unit": None}]
    assert not checked(raw, "give the shear stress at both ends of each step").ok


@pytest.mark.parametrize("written, parts", [("middle", 2), ("quarter points", 4), ("two", None), ("3", None), ("thirds", None)])
def test_places_along_every_step_are_set_from_the_word_the_sentence_writes_for_them(written, parts):
    # "the middle of each step" is each step in two parts, as "each step in two" is (ADR-0184 amendment 7): the word is the sentence's,
    # and a count or a place word it does not write is refused with what may be written instead
    raw = plan(step("describe", PLACES_ASK, stated=[said("stations.divisions", written)], whole=False))
    out = checked(raw, PLACES_ASK)
    if parts is None:
        assert not out.ok and any("stations.divisions" in r for r in out.reasons), out.reasons
        if written != "thirds":
            assert any("middle" in r and "quarter" in r for r in out.reasons), out.reasons
    else:
        assert out.ok, out.reasons
        assert out.steps[0]["change"]["stated"] == [{"path": "stations.divisions", "value": parts, "unit": None}]
    assert any(p["path"] == "stations.divisions" and "middle, mid-length or halfway (2 parts)" in p["is"] for p in jp.joint_view(PLACES_ASK, held())["paths"])


def test_a_value_typed_in_another_unit_is_shown_as_typed_beside_the_joints_own():
    # the engineer sees what they typed, and what the joint holds (the check of 2026-12-08: a line showing only "525.381 N/mm" dropped it)
    ask = "the load is 2500 lb/in and the strap is 200 GPa"
    raw = plan(step("describe", ask, stated=[said("applied.load", "2500", "lb/in"), said("adherends.load_out.modulus", "200", "GPa")], whole=False))
    out = checked(raw, ask, held())
    assert out.ok, out.reasons
    assert out.steps[0]["line"] == "Describe the joint: the load 2500 lb/in (437.817 N/mm); the load-out adherend: 200 GPa (200000 MPa)"


@pytest.mark.parametrize("raw, words", [
    (with_entry(GOOD, 2, value="200"), "200 is not a number the sentence writes"),  # the model converted 29 Msi
    (with_entry(GOOD, 2, unit="GPa"), "the unit GPa is not written in the sentence"),
    (with_entry(GOOD, 2, unit=""), "the sentence writes 29 Msi, and the step gives it with no unit"),
    (with_entry(GOOD, 3, value="titanium strap"), "'titanium strap' is not words the sentence writes"),
    (with_entry(GOOD, 6, value="4"), "4 is not a number the sentence writes"),
    (with_entry(GOOD, 1, value="imperial"), "units is one of"),
    (with_entry(GOOD, 7, path="steps.all.width"), "'steps.all.width' is not a path a description states"),
    (plan(step("answer", "Where is the shear stress highest?", question="Where is the shear stress highest?"), GOOD["steps"][0]),
     "the joint is described once, in one step, before any answer"),
    (plan(step("describe", "The load is 2500 lb/in", stated=[said("applied.load", "2500", "lb/in")], question="What is the load?")),
     "a description asks no question"),
    (plan(step("rotate", "The load is 2500 lb/in")), "'rotate' is not a tool on offer here"),
    (plan(step("answer", "Where is the shear stress highest?", question="Where is it highest at 3000 lb/in?")), "3000"),
])
def test_a_plan_that_does_not_keep_to_the_sentence_is_refused_with_its_reason(raw, words):
    out = checked(raw)
    assert not out.ok and words in " ".join(out.reasons), out.reasons


FORCE_ASK = "The doubler is 40 mm wide and is pulled with 6 kN. Is the adhesive still elastic?"


def test_a_pull_given_as_a_force_on_a_width_is_stated_as_written_and_divided_out_by_the_engine():
    # ADR-0184 amendment 9: the model copies the force and the width; the engine makes the load per unit width and keeps the width
    raw = plan(step("describe", "The doubler is 40 mm wide and is pulled with 6 kN", whole=False,
                    stated=[said("applied.force", "6", "kN"), said("applied.width", "40", "mm")]),
               step("answer", "Is the adhesive still elastic?", question="Is the adhesive still elastic?"))
    out = checked(raw, FORCE_ASK)
    assert out.ok, out.reasons
    assert out.steps[0]["line"] == "Describe the joint: the load 6 kN on a width of 40 mm (150 N/mm)"
    table = jp.described(held(), [{**out.steps[0], "state": "planned"}])
    assert table["applied"] == {"load": 150.0, "width": 40.0}
    assert jp.joint_view(FORCE_ASK, table)["joint"]["load_width"] == "40 mm" and "load_width" not in jp.joint_view(FORCE_ASK, held())["joint"]
    paths = {p["path"]: p["is"] for p in jp.joint_view(FORCE_ASK, held())["paths"]}
    assert "total force" in paths["applied.force"] and "width" in paths["applied.width"]
    # a number the sentence does not write is still refused: the load per unit width worked out by the model is not the sentence's
    worked = plan(step("describe", "The doubler is 40 mm wide and is pulled with 6 kN", whole=False, stated=[said("applied.load", "150", "N/mm")]))
    assert not checked(worked, FORCE_ASK).ok
    # a force with no width is refused in the engine's words, which the model is given back to ask for it
    alone = plan(step("describe", "is pulled with 6 kN", whole=False, stated=[said("applied.force", "6", "kN")]))
    assert any("the width it acts on is stated with it" in r for r in checked(alone, FORCE_ASK).reasons)


@pytest.mark.parametrize("written, unit, held_as", [
    ("180 N per mm of width", "N per mm", "180 N/mm"), ("180 N per mm of width", "N per mm of width", "180 N/mm"),
    ("180 N for every millimetre of width", "N for every millimetre", "180 N/mm"), ("90 kN per m", "kN per m", "90 kN/m (90 N/mm)"),
    ("700 lb per inch", "lb per inch", "700 lb/in (122.589 N/mm)"), ("700 pounds per inch of width", "pounds per inch", "700 lb/in (122.589 N/mm)"),
])
def test_a_load_per_unit_width_whose_unit_is_written_in_words_is_read_as_its_unit(written, unit, held_as):
    # amendment 9: "N per mm" is N/mm; the words are still the sentence's, and a unit it does not write is still refused
    ask = f"set the load to {written} and tell me the largest shear stress"
    number = written.split()[0]
    raw = plan(step("describe", f"set the load to {written}", whole=False, stated=[said("applied.load", number, unit)]),
               step("answer", "tell me the largest shear stress", question="What is the largest shear stress?"))
    out = checked(raw, ask)
    assert out.ok, out.reasons
    assert out.steps[0]["line"] == f"Describe the joint: the load {held_as}"
    other = plan(step("describe", f"set the load to {written}", whole=False, stated=[said("applied.load", number, "kip per foot")]))
    assert any("is not written in the sentence" in r for r in checked(other, ask).reasons)


@pytest.mark.parametrize("unit, newtons", [("lbf", 4448.2216152605), ("pounds", 4448.2216152605), ("N", 1000.0), ("kips", 4448221.6152605)])
def test_a_total_forces_unit_is_read_as_it_is_written(unit, newtons):
    ask = f"it is 25 mm wide and carries 1000 {unit}"
    raw = plan(step("describe", ask, whole=False, stated=[said("applied.force", "1000", unit), said("applied.width", "25", "mm")]))
    out = checked(raw, ask)
    assert out.ok, out.reasons
    assert jp.described(held(), [{**out.steps[0], "state": "planned"}])["applied"]["load"] == pytest.approx(newtons / 25, rel=1e-9)


def test_a_change_that_names_an_adherend_without_what_it_is_made_of_is_refused():
    ask = "make the doubler a titanium doubler"
    out = checked(plan(step("describe", ask, stated=[said("adherends.load_out.name", "titanium doubler")], whole=False)), ask)
    assert out.reasons == ["step 1: the load-out adherend is named, and its modulus is not stated: a new one states what it is made of, or "
                           "the plan asks for it"]


YIELD_ASK = ("The paste holds 30 MPa until a plastic shear strain of 40 %. What is the elastic limit load, at what load does it fail, "
             "and how much of it has yielded then?")


def test_a_plastic_strain_is_stated_as_written_and_the_three_questions_of_it_are_three_answers():
    """ADR-0184 amendment 21: a strain is a ratio or a percentage as the sentence writes it, and the elastic limit, the load the adhesive
    fails at and the yielded length are asked for apart."""
    stated = [said("adhesives.1.shear_strength", "30", "MPa"), said("adhesives.1.plastic_strain", "40", "%")]
    answers = [step("answer", "What is the elastic limit load", question="What is the elastic limit load?", asks="limit"),
               step("answer", "at what load does it fail", question="At what load does it fail?", asks="failure"),
               step("answer", "how much of it has yielded then", question="How much of it has yielded at failure?", asks="yielded")]
    out = checked(plan(step("describe", "The paste holds 30 MPa until a plastic shear strain of 40 %", stated=stated, whole=False), *answers), YIELD_ASK)
    assert out.ok, out.reasons
    assert out.steps[0]["line"] == "Describe the joint: adhesive 1: shear strength 30 MPa, plastic strain 40 % (0.4)"
    assert [s["change"] for s in out.steps[1:]] == [{"asks": "limit", "form": "number"}, {"asks": "failure", "form": "number"}, {"asks": "yielded", "form": "number"}]
    assert out.steps[2]["line"].endswith("(read as: the load the adhesive fails at)")
    table = jp.described(held(), [{**s, "state": "planned"} for s in out.steps])
    assert table["adhesives"][0]["plastic_strain"] == 0.4
    assert joint_report(joint_from_dict(table))["adhesives"][0]["failure_load"] > 0
    assert jp._held(table)["adhesives"][0]["plastic_strain"] == 0.4  # shown to the model as the ratio it is
    # the percentage left off reads a hundred times too much: refused with its reason, for the second try
    bare = [stated[0], said("adhesives.1.plastic_strain", "40")]
    refused = checked(plan(step("describe", "The paste holds 30 MPa until a plastic shear strain of 40 %", stated=bare, whole=False), *answers), YIELD_ASK)
    assert not refused.ok and "its unit is %" in " ".join(refused.reasons)


@pytest.mark.parametrize(("ask", "path", "value", "unit", "held_as"), [
    ("the adhesive has gamma_p/gamma_e = 14", "plastic_ratio", "14", "", 14 * 30 / 600),
    ("the adhesive breaks at a shear strain of 0.65", "failure_strain", "0.65", "", 0.65 - 30 / 600),
    ("the adhesive breaks at a shear strain of 65 percent", "failure_strain", "65", "percent", 0.65 - 30 / 600),
    ("plastic strain 0.3 in/in for the paste", "plastic_strain", "0.3", "in/in", 0.3)])
def test_a_plastic_strain_given_another_way_is_worked_out_by_the_engine(ask, path, value, unit, held_as):
    out = checked(plan(step("describe", ask, stated=[said(f"adhesives.1.{path}", value, unit)], whole=False)), ask)
    assert out.ok, out.reasons
    table = jp.described(held(), [{**s, "state": "planned"} for s in out.steps])
    assert table["adhesives"][0]["plastic_strain"] == pytest.approx(held_as)


BOTH_ASK = ("Single lap, overlap 20 mm. The skin (load comes in) is 2 mm thick with Ex = 60 GPa and Gxy = 5 GPa, the doubler is 1.6 mm with "
            "Ex = 45 GPa and Gxy = 18 GPa. Film: G = 800 MPa, 0.2 mm, yield 35 MPa in shear. Find the in-plane shear elastic limit Nxy, and Nxy when "
            "Nx = 0.3 (Nx) at its elastic limit and when Nx is held at 90 N/mm. Which end yields first in each case?")


def test_a_shear_load_and_a_load_held_are_stated_as_written_and_asked_together():
    """ADR-0184 amendment 22: the in-plane shear moduli, and each load held as the value or the share the sentence gives, never worked out."""
    stated = [said("adherends.load_in.modulus", "60", "GPa"), said("adherends.load_in.shear_modulus", "5", "GPa"),
              said("adherends.load_out.modulus", "45", "GPa"), said("adherends.load_out.shear_modulus", "18", "GPa"),
              said("steps.1.length", "20", "mm"), said("steps.1.load_in_thickness", "2", "mm"), said("steps.1.load_out_thickness", "1.6", "mm"),
              said("adhesives.1.shear_modulus", "800", "MPa"), said("adhesives.1.thickness", "0.2", "mm"), said("adhesives.1.shear_strength", "35", "MPa"),
              said("held.1.load_share", "0.3"), said("held.2.load", "90", "N/mm")]
    ask = step("answer", BOTH_ASK[BOTH_ASK.index("Find"):], question="What is the in-plane shear elastic limit in each case and which end yields first?", asks="combined")
    out = checked(plan(step("describe", "Single lap, overlap 20 mm", stated=stated, whole=True), ask), BOTH_ASK)
    assert out.ok, out.reasons
    assert "the load along the joint held at 0.3 times its own elastic limit; the load along the joint held at 90 N/mm" in out.steps[0]["line"]
    assert out.steps[1]["change"] == {"asks": "combined", "form": "comparison"} and out.steps[1]["line"].endswith("(read as: the load along the joint and the shear load in its plane together)")
    table = jp.described(held(), [{**s, "state": "planned"} for s in out.steps])
    assert table["held"] == [{"load_share": 0.3}, {"load": 90}]
    both = joint_report(joint_from_dict(table))["adhesives"][0]["interaction"]
    assert [row["from"] for row in both["held"]] == ["held", "held"] and both["held"][0]["value"] == pytest.approx(0.3 * both["alone"]["load"]["limit"])
    shown = jp._held(table)  # the model sees them with their units
    assert shown["held"] == [{"load_share": 0.3}, {"load": "90 N/mm"}] and shown["adherends"]["load_in"]["shear_modulus"] == "5000 MPa"


def test_transverse_shear_moduli_their_share_and_a_range_of_bondlines_are_stated_as_written():
    """ADR-0184 amendment 23: the moduli through the thickness go under their own paths, and a range is its two ends."""
    ask = ("The laminates shear through their thickness: G13 is 3.5 GPa for the skin and 0.6 Msi for the doubler. Use alpha^2 = 1 + G/(4 eta) (t/G13 summed). "
           "How much does the peak shear drop because of it, and how does the ratio change for bondlines from 0.05 mm to 1 mm?")
    stated = [said("adherends.load_in.transverse_shear_modulus", "3.5", "GPa"), said("adherends.load_out.transverse_shear_modulus", "0.6", "Msi"), said("transverse.divisor", "4"),
              said("bondline.from", "0.05", "mm"), said("bondline.to", "1", "mm")]
    out = checked(plan(step("describe", ask, stated=stated, whole=False), step("answer", ask, question="How much does the peak shear drop because of the transverse shear?", asks="transverse"),
                       step("answer", ask, question="How does the ratio change with the bondline thickness?", asks="bondline")), ask)
    assert out.ok, out.reasons
    line = out.steps[0]["line"]
    assert "transverse shear modulus 3.5 GPa (3500 MPa)" in line and "1/4 of each adherend's thickness shears with the bond" in line
    assert "worked at 25 bondline thicknesses from 0.05 mm to 1 mm" in line
    table = jp.described(held(), [{**s, "state": "planned"} for s in out.steps])
    assert table["transverse"] == {"share": 0.25} and table["bondline"] == {"from": 0.05, "to": 1}
    answer = joint_report(joint_from_dict(table))["adhesives"][0]
    assert len(answer["bondline"]) == 25 and answer["transverse"]["with"]["ratio"] < 1
    shown = jp._held(table)
    assert shown["transverse_share"] == 0.25 and shown["bondline_thicknesses"] == {"from": "0.05 mm", "to": "1 mm"}
    # one adherend's alone is asked for in the engine's words
    half = checked(plan(step("describe", ask, stated=[stated[0]], whole=False)), ask)
    assert not half.ok and "transverse_shear_modulus" in " ".join(half.reasons)


def test_a_temperature_change_is_stated_as_written_and_never_worked_out():
    """ADR-0184 amendment 24: both coefficients with their powers of ten, the two temperatures or the change, and the change's sign."""
    ask = ("The skin's CTE is 23.4x10-6 mm/mm/°C and the doubler's is 1.3 x 10^-6 per °F. The film is cured at 250 °F and the joint is used at -67 °F. "
           "What is the peak shear with no load applied, and what loads can it take in tension and in compression?")
    stated = [said("adherends.load_in.thermal_expansion", "23.4x10^-6", "mm/mm/°C"), said("adherends.load_out.thermal_expansion", "1.3 x 10^-6", "per °F"),
              said("temperature.cure", "250", "°F"), said("temperature.service", "-67", "°F"), said("applied.load", "0")]
    out = checked(plan(step("describe", "The film is cured at 250 °F", stated=stated, whole=False), step("answer", "peak shear with no load applied", question="What is the peak shear with no load applied?", asks="temperature")), ask.replace("x10-6", "x10^-6"))
    assert out.ok, out.reasons
    line = out.steps[0]["line"]
    assert "thermal expansion 23.4 x 10^-6 per °C" in line and "1.3 x 10^-6 per °F (2.34 x 10^-6 per °C)" in line
    assert "free of stress at 250 °F (121.111 °C) and used at -67 °F (-55 °C), a change of -176.111 °C" in line
    assert out.steps[1]["line"].endswith("(read as: the temperature change alone, and with the load in tension and in compression)")
    table = jp.described(held(), [{**s, "state": "planned"} for s in out.steps])
    answer = joint_report(joint_from_dict(table))["adhesives"][0]
    assert answer["at_load"]["load"] == 0 and answer["at_load"]["peak_shear"]["value"] == pytest.approx(answer["temperature"]["peak"]["value"])
    assert jp._held(table)["temperature"] == {"cure": "121.111 °C", "service": "-55 °C"} and jp._held(table)["adherends"]["load_in"]["thermal_expansion"] == "2.34e-05 1/degC"


@pytest.mark.parametrize(("ask", "path", "value", "unit", "reason"), [
    ("Cool the joint by 180 °F.", "temperature.change", "-180", "°F", None), ("Cool the joint by 180 °F.", "temperature.change", "180", "°F", "its change is negative: -180"),
    ("It is heated by 40 deg C in service.", "temperature.change", "-40", "deg C", "its change is positive: 40"), ("Take dT = -230 F.", "temperature.change", "-230", "F", None),
    ("Take dT = -230 F.", "temperature.change", "230", "F", "-230"), ("Cool it by 180 °F, not 100 °C.", "temperature.change", "-180", "°C", "writes 180 °F"),
    ("Cool the joint by 180 °F.", "temperature.change", "-180", "", "given with no unit"), ("Cool the joint by 180 °F.", "temperature.change", "-180", "K", "writes no K"),
    ("The skin's alpha is 9 ppm/°C.", "adherends.load_in.thermal_expansion", "9", "ppm/°C", None), ("The skin's alpha is 5e-6/°F.", "adherends.load_in.thermal_expansion", "5e-6", "/°F", None),
    ("The skin's alpha is 5 x 10^-6 per °F.", "adherends.load_in.thermal_expansion", "5 x 10^-6", "x 10^-6 per °F", None),
    ("The skin's alpha is 5 x 10^-6 per °F.", "adherends.load_in.thermal_expansion", "5 x 10^-6", "°F", "is not a unit it takes"),
    ("The skin's alpha is 5 x 10^-6 per °F.", "adherends.load_in.thermal_expansion", "5", "per °F", "5 is not a number")])
def test_a_temperature_and_an_expansion_take_the_sentences_degrees_and_sign(ask, path, value, unit, reason):
    entries, reasons = jp._stated([said(path, value, unit)], ask)
    assert (not reasons and entries[0]["unit"].split("/")[-1] in ("degF", "degC")) if reason is None else reason in " ".join(reasons), reasons
    if reason is None and "expansion" in path:  # the millionth is counted once
        assert entries[0]["value"] * (1e-6 if entries[0]["unit"].startswith("1e-6") else 1) == pytest.approx({"9": 9e-6}.get(value, 5e-6))


def test_a_shear_load_alone_needs_no_modulus_and_a_share_in_percent_keeps_its_sign():
    ask = "Gxy is 5 GPa for the skin and 18 GPa for the doubler. Hold Nxy at 40 % of its limit; what Nx can it take? Then apply an in-plane shear of 60 N/mm."
    stated = [said("adherends.load_in.shear_modulus", "5", "GPa"), said("adherends.load_out.shear_modulus", "18", "GPa"), said("held.1.shear_share", "40", "%"),
              said("applied.shear", "60", "N/mm")]
    out = checked(plan(step("describe", ask, stated=stated, whole=False), step("answer", ask, question="What Nx can it take?", asks="combined")), ask)
    assert out.ok, out.reasons
    table = jp.described(held(), [{**s, "state": "planned"} for s in out.steps])
    assert table["held"] == [{"shear_share": 0.4}] and table["applied"]["shear"] == 60 and "load" in table["applied"]
    assert jp._held(table)["shear_load"] == "60 N/mm"
    refused = checked(plan(step("describe", ask, stated=[*stated[:2], said("held.1.shear_share", "40")], whole=False)), ask)
    assert not refused.ok and "its unit is %" in " ".join(refused.reasons)


def test_a_joint_stated_whole_with_a_value_missing_is_refused_in_the_engines_words():
    stated = [entry for entry in WHOLE if entry["path"] != "adhesives.1.thickness"]
    out = checked(plan(step("describe", GOOD["steps"][0]["quote"], stated=stated, whole=True)))
    assert out.reasons == ["step 1: Adhesive 1 is missing: thickness. The joint still needs the adhesive's thickness: state each one the sentence writes, or ask for it"]
    assert out.asking == "What is the adhesive's thickness?"


# ------------------------------------------------------------------------------------------- a double lap stated whole (amendment 34)

DOUBLE_ASK = ("A double lap joint: a 5 mm titanium plate, E = 110 GPa, between two 2 mm carbon straps, E = 60 GPa, over a 35 mm overlap. The film is 0.2 mm thick, "
              "G = 750 MPa, and yields at 38 MPa in shear. The plate is pulled at 900 N/mm. What is the peak shear?")
DOUBLE = [said("middle", "load_in"), said("adherends.load_in.modulus", "110", "GPa"), said("adherends.load_out.modulus", "60", "GPa"), said("steps.1.length", "35", "mm"),
          said("steps.1.load_in_thickness", "5", "mm"), said("steps.1.load_out_thickness", "2", "mm"), said("adhesives.1.thickness", "0.2", "mm"),
          said("adhesives.1.shear_modulus", "750", "MPa"), said("adhesives.1.shear_strength", "38", "MPa"), said("applied.load", "900", "N/mm")]


def test_a_double_lap_is_stated_whole_in_one_sentence_and_nothing_of_it_is_halved():
    quote = DOUBLE_ASK.split(" What is")[0]
    out = jp.check_joint_plan(plan(step("describe", quote, stated=DOUBLE, whole=True), step("answer", "What is the peak shear?", question="What is the peak shear?")), DOUBLE_ASK, {})
    assert out.ok, out.reasons
    assert out.steps[0]["line"].startswith("State the joint: a double lap, the load-in adherend in the middle, bonded on both faces; the load-in adherend: 110 GPa (110000 MPa)")
    table = describe_joint(None, out.steps[0]["change"]["stated"], True)
    assert table["middle"] == "load_in" and table["steps"][0]["load_in_thickness"] == 5 and table["applied"]["load"] == 900
    # the page's joint as it stands is then shown as one, and a change keeps it
    view = jp.joint_view("make the overlap 50 mm", table)
    assert view["joint"]["middle"] == "load_in" and "middle" not in jp.joint_view("make the overlap 50 mm", held())["joint"]
    longer = jp.check_joint_plan(plan(step("describe", "make the overlap 50 mm", stated=[said("steps.1.length", "50", "mm")])), "make the overlap 50 mm", table)
    assert longer.ok and describe_joint(table, longer.steps[0]["change"]["stated"], False)["middle"] == "load_in"


def test_what_is_in_the_middle_is_one_of_the_two_adherends():
    stated = [said("middle", "the titanium plate"), *DOUBLE[1:]]
    out = jp.check_joint_plan(plan(step("describe", "A double lap joint", stated=stated, whole=True)), DOUBLE_ASK, {})
    assert out.reasons == ["step 1: middle is one of load_in, load_out or none, with no unit, not 'the titanium plate'"]


def test_what_a_double_lap_leaves_out_is_asked_for_by_the_middle_and_the_outer_adherends():
    stated = [entry for entry in DOUBLE if entry["path"] not in ("adherends.load_out.modulus", "steps.1.load_in_thickness")]
    out = jp.check_joint_plan(plan(step("describe", "A double lap joint", stated=stated, whole=True), step("answer", "What is the peak shear?", question="What is the peak shear?")), DOUBLE_ASK, {})
    assert out.asking == "What are the modulus of each outer adherend and the thickness of the middle adherend?"


# ------------------------------------------------------------------------------------------- a doubler on a part that is not cut (amendment 40)

DOUBLER_ASK = ("A 0.04 in skin, E = 10 Msi, runs unbroken under a bonded doubler 0.025 in thick and 3.5 in long of the same metal. The film is 0.006 in thick, G = 80 ksi, and "
               "yields at 5 ksi. The skin carries 1200 lb/in. How much load goes into the doubler?")
ON_THE_SKIN = [said("doubler", "load_out"), said("units", "psi"), said("adherends.load_in.modulus", "10", "Msi"), said("adherends.load_out.modulus", "10", "Msi"), said("steps.1.length", "3.5", "in"),
               said("steps.1.load_in_thickness", "0.04", "in"), said("steps.1.load_out_thickness", "0.025", "in"), said("adhesives.1.thickness", "0.006", "in"),
               said("adhesives.1.shear_modulus", "80", "ksi"), said("adhesives.1.shear_strength", "5", "ksi"), said("applied.load", "1200", "lb/in")]


def on_the_skin(stated: list, joint: dict | None = None):
    ask = "How much load goes into the doubler?"
    return jp.check_joint_plan(plan(step("describe", DOUBLER_ASK.split(" How")[0], stated=stated, whole=True), step("answer", ask, question=ask, asks="steps")), DOUBLER_ASK, joint or {})


def test_a_doubler_on_a_skin_that_runs_on_takes_its_share_and_not_the_whole_load():
    out = on_the_skin(ON_THE_SKIN)
    assert out.ok, out.reasons
    table = describe_joint(None, out.steps[0]["change"]["stated"], True)
    assert table["doubler"] == "load_out"
    state = joint_report(joint_from_dict(table))["adhesives"][0]["at_load"]
    assert state["doubler_load"]["load"] == pytest.approx(1200 * 0.025 / 0.065, rel=1e-3) and "step_loads" not in state
    # it is then shown as one, a change keeps it, and none makes it a lap again
    ask = "make the doubler 4 in long, not a lap"
    assert jp.joint_view(ask, table)["joint"]["doubler"] == "load_out" and "doubler" not in jp.joint_view(ask, held())["joint"]
    longer = jp.check_joint_plan(plan(step("describe", ask, stated=[said("steps.1.length", "4", "in")])), ask, table)
    assert longer.ok and describe_joint(table, longer.steps[0]["change"]["stated"], False)["doubler"] == "load_out"
    lap = jp.check_joint_plan(plan(step("describe", ask, stated=[said("doubler", "none")])), ask, table)
    assert lap.ok and "doubler" not in describe_joint(table, lap.steps[0]["change"]["stated"], False)


def test_a_sentence_that_says_doubler_is_never_worked_as_a_lap_without_saying_so():
    out = on_the_skin(ON_THE_SKIN[1:])
    assert not out.ok and out.asking is None
    assert out.reasons[0].startswith("step 1: the sentence says doubler, and the description does not say whether the adherend under it runs on past both its ends")
    assert on_the_skin([said("doubler", "none"), *ON_THE_SKIN[1:]]).ok, "a doubler that takes the whole load over is said to be a lap"
    assert jp._doubler_unsaid([], "A single lap between the skin and the doubler") == [], "the sentence says itself that it is a lap"
    wrong = on_the_skin([said("doubler", "the strip"), *ON_THE_SKIN[1:]])
    assert wrong.reasons == ["step 1: doubler is load_out or none, with no unit, not 'the strip': the doubler is stated as the load-out adherend"]


BUILT_UP = ("A 3 mm steel sheet, 200 GPa, carries a bonded glass patch, 45 GPa: 10 plies of 0.25 mm in 5 steps of 2 plies each, every step 16 mm long. The adhesive is 0.2 mm thick, G = 800 MPa, 30 MPa in "
            "shear. What load does the adhesive stay elastic to?")


def built_up(ask: str = BUILT_UP, *more: dict):
    stated = [*more, said("doubler", "load_out"), said("adherends.load_in.modulus", "200", "GPa"), said("adherends.load_out.modulus", "45", "GPa"), said("adherends.load_out.ply_thickness", "0.25", "mm"),
              said("adherends.load_out.plies_per_step", "2"), said("steps.count", "5"), said("steps.all.length", "16", "mm"), said("steps.all.load_in_thickness", "3", "mm"), said("adhesives.1.thickness", "0.2", "mm"),
              said("adhesives.1.shear_modulus", "800", "MPa"), said("adhesives.1.shear_strength", "30", "MPa")]
    asked = "What load does the adhesive stay elastic to?"
    return checked(plan(step("describe", ask.split(" What")[0], stated=stated, whole=True), step("answer", asked, question=asked, asks="limit")), ask, {})


def test_a_patch_built_up_by_plies_in_each_step_is_a_lap_from_its_tip_though_its_plan_says_doubler():
    out = built_up()
    assert out.ok, out.reasons
    table = describe_joint(None, out.steps[0]["change"]["stated"], True)
    assert "doubler" not in table and [one["load_out_thickness"] for one in table["steps"]] == [0.5, 1.0, 1.5, 2.0, 2.5]
    assert out.steps[0]["line"].endswith("; the load-out adherend is built up from its tip and takes the whole load over"), "and the step says so"
    # one the sentence itself calls a doubler has two tips, and is asked for by its steps
    told = built_up(BUILT_UP.replace("a bonded glass patch", "a bonded glass doubler"))
    assert "takes the whole load over: a lap, with no doubler stated" in " ".join(told.reasons)


def test_a_joint_in_millimetres_whose_plan_names_si_is_answered_in_newtons_a_millimetre():
    units = lambda out: describe_joint(None, out.steps[0]["change"]["stated"], True)["units"]
    assert units(built_up(BUILT_UP, said("units", "SI"))) == "mm-MPa"
    assert units(built_up(BUILT_UP.replace(" What", " Work in SI units. What"), said("units", "SI"))) == "SI", "asked for, it is kept"


def test_what_a_doubler_leaves_out_is_asked_for_by_the_doubler_and_the_part_under_it():
    out = on_the_skin([entry for entry in ON_THE_SKIN if entry["path"] not in ("steps.1.length", "adherends.load_in.modulus")])
    assert out.asking == "What are the modulus of the adherend that runs on under the doubler and the doubler's length?"


# ------------------------------------------------------------------------------------------- a joint of letters beside a joint of values (amendment 40)

@pytest.mark.parametrize("sentence, letters", [
    ("Two plates of moduli E1 and E2 and thicknesses t1 and t2 are bonded over 2c with an adhesive Ga, ta. What is the shear stress?", True),
    ("Derive the load in the strap for adherends E_o, t_o and E_i, t_i, bondline G_a and t_a, load N_x.", True),
    ("Where is the shear stress highest?", False), ("What is E1 of the skin, and what is t1?", False),
    ("Use E1 = 10 Msi, E2 = 8 Msi, t1 = 0.1 in and Ga = 60 ksi. What is the peak?", False), ("What if the load N doubles?", False)])
def test_a_joint_stated_in_letters_is_never_answered_from_the_joint_the_page_holds(sentence, letters):
    assert jp.symbols_only(sentence) is letters
    out = checked(plan(step("answer", sentence, question="What is asked?")), sentence)
    assert out.ok is not letters, out.reasons
    if letters:
        assert "the joint as it stands is another" in " ".join(out.reasons) and "Its formula is a derive step" in " ".join(out.reasons)
        assert out.asking.startswith("What are each adherend's modulus")


# ------------------------------------------------------------------------------------------- the formula of a joint in letters (amendment 38)

LETTERS_ASK = ("A strap of modulus E_s and thickness t_s is bonded along its whole length 2a on a skin of modulus E_p and thickness t_p that carries a load Nx past it. "
               "The adhesive has a shear modulus Ga and a thickness ta. Derive the governing equation for the load in the strap and the adhesive's shear stress. Where is the stress highest, and why?")
LETTERS = [said("symbol.ends", "doubler"), said("symbol.load_in.modulus", "E_p"), said("symbol.load_in.thickness", "t_p"), said("symbol.load_in.name", "skin"),
           said("symbol.load_out.modulus", "E_s"), said("symbol.load_out.thickness", "t_s"), said("symbol.load_out.name", "strap"), said("symbol.load", "Nx"),
           said("symbol.length", "2a"), said("symbol.adhesive.shear_modulus", "Ga"), said("symbol.adhesive.thickness", "ta")]


def derived(stated: list = LETTERS, ask: str = LETTERS_ASK, joint: dict | None = None, *more):
    return checked(plan(step("derive", ask, stated=stated, question="What is the shear stress along the bond?"), *more), ask, joint)


@pytest.mark.parametrize("joint", [{}, None])  # with no joint stated yet, and beside the one the page holds
def test_a_joint_in_letters_is_answered_by_its_formula_in_those_letters(joint):
    out = derived(joint=joint)
    assert out.ok, out.reasons
    made, = out.steps
    assert made["tool"] == "derive" and made["line"].startswith("Write the formula for the shear stress and the loads in a doubler on a part that runs on past both its ends: E_p is the skin's modulus; ")
    formula = made["change"]
    assert formula["results"][0] == {"label": "Load in the strap", "latex": [r"N_{s}(x) = N_{x}\,\frac{E_{s}\,t_{s}}{E_{s}\,t_{s} + E_{p}\,t_{p}}\,\left(1 - \frac{\cosh{\lambda x}}{\cosh{\lambda a}}\right)"]}
    assert formula["lead"] == "The adhesive's shear stress is largest at both ends of the strap" and "trees" not in formula
    assert [row["latex"] for row in formula["given"] if row["ours"]] == [r"\tau_{a}", "N_{s}", "N_{p}"], "only what the sentence gives no letter for is ours"
    assert jp.described({}, out.steps) == {}


@pytest.mark.parametrize("change, words", [
    ({"path": "symbol.load", "value": "P"}, "is not a letter the sentence writes: leave it out"),
    ({"path": "symbol.load", "value": "250"}, "is not one letter with its index"),
    ({"path": "symbol.load", "value": "Nx", "unit": "N/mm"}, "takes no unit"),
    ({"path": "adherends.load_in.modulus", "value": "E_p"}, "begin with symbol."),
    ({"path": "symbol.ends", "value": "scarf"}, "symbol.ends is one of lap, doubler, anchor"),
    ({"path": "symbol.load_in.name", "value": "wing cover"}, "is not words the sentence writes")])
def test_a_letter_that_is_not_the_sentences_is_refused(change, words):
    kept = [entry for entry in LETTERS if entry["path"] != change["path"]]
    out = derived([*kept, said(**change)])
    assert not out.ok and words in " ".join(out.reasons), out.reasons


def test_which_joint_it_is_is_said_and_the_joint_on_the_page_has_its_formula_or_its_steps_equations():
    out = derived([entry for entry in LETTERS if entry["path"] != "symbol.ends"])
    assert "says how the joint's adherends end" in " ".join(out.reasons)
    ask = "Which formula gives the shear stress here?"
    stepped = derived([], ask)  # of the joint held, of two steps: its equations (ADR-0238)
    assert stepped.ok and stepped.steps[0]["line"] == "Write the equations of the loads where the steps meet, for 2 steps, in a lap, in the usual letters", stepped.reasons
    single = held()
    single["steps"] = single["steps"][:1]
    out = derived([], ask, single)
    assert out.ok and out.steps[0]["change"]["ends"] == "lap" and out.steps[0]["line"].endswith("in a lap, in the usual letters")
    single["doubler"] = "load_out"
    assert derived([], ask, single).steps[0]["change"]["ends"] == "doubler"
    assert "no joint is stated yet" in " ".join(derived([], ask, {}).reasons)


STEPPED_ASK = ("A strap of modulus Es and thickness tsk is bonded to a plate of modulus Ep and thickness tpk over four steps, each 2ck long. The adhesive has shear modulus Ga and thickness ta, and the "
               "load is Nx. The steps' ends are P, Q, R, S and T. What does the 2nd row of the matrix say, and what are its terms when every step is long?")
STEPPED = [said("symbol.ends", "lap"), said("symbol.steps", "four"), said("symbol.places", "P, Q, R, S, T"), said("symbol.load_in.modulus", "Ep"), said("symbol.load_in.thickness", "tpk"),
           said("symbol.load_in.name", "plate"), said("symbol.load_out.modulus", "Es"), said("symbol.load_out.thickness", "tsk"), said("symbol.load_out.name", "strap"),
           said("symbol.length", "2ck"), said("symbol.adhesive.shear_modulus", "Ga"), said("symbol.adhesive.thickness", "ta"), said("symbol.load", "Nx")]


@pytest.mark.parametrize("joint", [{}, None])
def test_a_joint_of_several_steps_in_letters_has_the_equations_of_the_loads_where_they_meet(joint):
    """ADR-0238: what each row of the matrix says, at the sentence's own places, and its entries."""
    out = derived(STEPPED, STEPPED_ASK, joint)
    assert out.ok, out.reasons
    made, = out.steps
    assert made["line"].startswith("Write the equations of the loads where the steps meet, for 4 steps, in a lap: Ep is the plate's modulus; ")
    rows = {part["label"]: part for part in made["change"]["results"]}
    assert "neither adherend's displacement jumps at R" in rows["Row 2, at R, where steps 2 and 3 meet"]["text"] and "trees" not in made["change"]
    assert r"M_{22} = \lambda_{2} + \lambda_{3}" in next(part for label, part in rows.items() if "long" in label)["latex"][1]
    # letters the sentence does not give the places, and one too few of them, are refused; the second reading goes on without them
    from anisotropy_api.planner import results_left
    for places, words in (("P, Q, U, S, T", "names U, which the sentence does not write"), ("P, Q, R, S", "4 steps have 5 ends")):
        wrong = [entry if entry["path"] != "symbol.places" else said("symbol.places", places) for entry in STEPPED]
        assert words in " ".join(derived(wrong, STEPPED_ASK, joint).reasons)
        with results_left():
            assert derived(wrong, STEPPED_ASK, joint).steps[0]["change"]["results"][1]["label"] == "In step $k$"
    # a problem's own parts, each asking for what the equations give, are that one step; a graph of them is not
    parts = STEPPED_ASK.split(" What does")[0] + " (a) What are the strap's loads Ns1 and Ns5 at P and T? (b) State what condition the 2nd row enforces. (c) Give its coefficients."
    given = step("derive", parts.split(" (a)")[0], stated=STEPPED, question="What does the 2nd row of the matrix say?")
    assert checked(plan(given), parts, joint).ok, checked(plan(given), parts, joint).reasons
    assert "Plot the shear stress" in " ".join(checked(plan(given), parts + " (d) Plot the shear stress for each load.", joint).reasons)
    anchor = [entry if entry["path"] != "symbol.ends" else said("symbol.ends", "anchor") for entry in STEPPED]
    assert "written for one step" in " ".join(derived(anchor, STEPPED_ASK, joint).reasons)


# ------------------------------------------------------------------------------------------- several joints side by side (ADR-0238)

CASES_ASK = ("Joint P is a lap of two 5 mm aluminium plates, E = 70 GPa, 30 mm long, with a paste 0.2 mm thick, G = 900 MPa, shear strength 32 MPa. Joint Q is the same with an outer plate of 8 mm. "
             "What load does each joint take, and what is the ratio? Then work both again with the paste from 0.05 mm to 1 mm thick.")
CASES_LAP = [said("adherends.load_in.modulus", "70", "GPa"), said("adherends.load_out.modulus", "70", "GPa"), said("steps.1.length", "30", "mm"), said("steps.1.load_in_thickness", "5", "mm"),
             said("steps.1.load_out_thickness", "5", "mm"), said("adhesives.1.thickness", "0.2", "mm"), said("adhesives.1.shear_modulus", "900", "MPa"), said("adhesives.1.shear_strength", "32", "MPa")]
CASES_STATE = "Joint P is a lap of two 5 mm aluminium plates, E = 70 GPa, 30 mm long, with a paste 0.2 mm thick, G = 900 MPa, shear strength 32 MPa"
CASES = [{"name": "Joint P", "stated": []}, {"name": "Joint Q", "stated": [said("steps.1.load_out_thickness", "8", "mm")]}]
EACH, RANGE = "What load does each joint take, and what is the ratio?", "Then work both again with the paste from 0.05 mm to 1 mm thick"


def side_by_side(cases: list = CASES, over: tuple = (), **more):
    return checked(plan(step("describe", CASES_STATE, stated=CASES_LAP, whole=True), step("cases", EACH, question=EACH, asks="limit", cases=cases),
                        step("cases", RANGE, question="How does each change with the paste's thickness?", asks="limit", cases=cases,
                             stated=list(over) or [said("adhesives.1.thickness", "0.05", "mm"), said("adhesives.1.thickness", "1", "mm")])), CASES_ASK, {})


def test_two_joints_in_one_message_are_worked_side_by_side():
    out = side_by_side()
    assert out.ok, out.reasons
    _, each, over = out.steps
    assert (each["role"], each["tool"], each["line"]) == ("Solver", "cases", "Work 2 joints side by side: 1. “Joint P” (as described); 2. “Joint Q” (step 1: load-out 8 mm)")
    assert each["change"] == {"action": "cases", "asks": "limit", "against": None,
                              "cases": [{"name": "Joint P", "stated": []}, {"name": "Joint Q", "stated": [{"path": "steps.1.load_out_thickness", "value": 8.0, "unit": "mm"}]}]}
    assert over["line"].endswith("over the adhesive thickness from 0.05 to 1 mm") and over["change"]["against"] == {"path": "adhesives.1.thickness", "from": {"value": 0.05, "unit": "mm"}, "to": {"value": 1.0, "unit": "mm"}}
    assert jp.described({}, out.steps)["steps"][0]["load_out_thickness"] == 5, "the joint described is the one left"


def test_a_case_holds_only_what_the_sentence_writes_and_one_the_engine_can_work():
    made_up = [CASES[0], {"name": "Joint Q", "stated": [said("steps.1.load_out_thickness", "9", "mm")]}]
    assert "its case 2: " in " ".join(side_by_side(made_up).reasons) and "9" in " ".join(side_by_side(made_up).reasons)
    # a name the sentence does not write is left out, and the joint is told by what differs in it
    unnamed = [CASES[0], {"name": "thicker joint", "stated": CASES[1]["stated"]}]
    assert side_by_side(unnamed).steps[1]["change"]["cases"][1]["name"] is None
    assert "are its cases" in " ".join(side_by_side([]).reasons)
    short = [CASES[0], {"name": "Joint Q", "stated": [said("steps.count", "two")]}]
    assert "case 2 cannot be worked" in " ".join(side_by_side(short).reasons)
    assert "that input's path twice" in " ".join(side_by_side(over=(said("adhesives.1.thickness", "0.05", "mm"),)).reasons)


COUNTED_ASK = ("A patch, 48 GPa, of 0.3 mm plies is bonded on a 2 mm skin, 60 GPa, in two steps of 15 mm: 3 plies, then 6. The film is 0.2 mm thick, G = 700 MPa, with a shear strength of 35 MPa, and is "
             "linear to failure. What load does it carry, and with 8 plies in the second step?")
COUNTED = [said("adherends.load_out.name", "patch"), said("adherends.load_out.modulus", "48", "GPa"), said("adherends.load_out.ply_thickness", "0.3", "mm"), said("adherends.load_in.name", "skin"),
         said("adherends.load_in.modulus", "60", "GPa"), said("steps.count", "two"), said("steps.all.length", "15", "mm"), said("steps.all.load_in_thickness", "2", "mm"), said("steps.1.load_out_plies", "3"),
         said("steps.2.load_out_plies", "6"), said("adhesives.1.name", "film"), said("adhesives.1.thickness", "0.2", "mm"), said("adhesives.1.shear_modulus", "700", "MPa"), said("adhesives.1.shear_strength", "35", "MPa"),
         said("adhesives.1.plastic_strain", "0")]


def test_a_case_counted_in_plies_is_worked_with_the_ply_the_description_states_and_a_linear_adhesive_has_no_plastic_strain():
    asked = "What load does it carry, and with 8 plies in the second step?"
    made = plan(step("describe", COUNTED_ASK.split(" The film")[0], stated=COUNTED, whole=True), step("cases", asked, question=asked, asks="failure", cases=[{"name": "8 plies", "stated": [said("steps.2.load_out_plies", "8")]}]))
    out = checked(made, COUNTED_ASK, {})
    assert out.ok, out.reasons
    assert out.steps[1]["line"] == "Work 2 joints side by side: 1. as described; 2. “8 plies” (step 2: load-out 2.4 mm (8 plies))"
    assert out.steps[1]["change"]["cases"][0]["stated"][0] == {"path": "adherends.load_out.ply_thickness", "value": 0.3, "unit": "mm"}
    assert jp.described({}, out.steps)["adhesives"][0]["plastic_strain"] == 0
    # the nought is the words' own: with none of them, nobody stated it
    yields = checked(made, COUNTED_ASK.replace("linear to failure", "a paste"), {})
    assert "0 is not a number the sentence writes" in " ".join(yields.reasons)


@pytest.mark.parametrize(("words", "brittle"), [("The film is linear elastic up to failure", True), ("Treat the paste as behaving linearly to failure", True), ("it stays elastic until it fails", True), ("a brittle paste", True),
                                                ("with no plasticity in the adhesive", True), ("elastic to 32 MPa, then plastic to failure", False), ("Use a linear elastic model. What load does it take to failure?", False)])
def test_the_words_that_say_an_adhesive_takes_no_plastic_strain(words, brittle):
    assert bool(jp._BRITTLE.search(words)) is brittle


def test_how_a_joint_set_beside_another_is_built_is_its_cases_and_asks_for_no_step():
    built = "I could also make it with a 45 mm overlap."
    asked = "Which stays elastic to the higher load?"
    case = step("cases", asked, question=asked, asks="limit", cases=[{"name": None, "stated": []}, {"name": None, "stated": [said("steps.all.length", "45", "mm")]}])
    assert checked(plan(case), f"{built} {asked}").ok, checked(plan(case), f"{built} {asked}").reasons
    # what no case states is still a step left out, and so is a model
    for other in ("I could also make it with a 60 mm overlap.", "Then add a graph of the peel in the 45 mm one."):
        assert "leaves out words that ask for a step" in " ".join(checked(plan(case), f"{built} {other} {asked}").reasons), other


def test_the_steps_of_a_joint_set_beside_a_plain_one_are_not_the_plain_ones():
    told = "Two steel plates, 200 GPa and 3 mm thick each, overlap by 36 mm with 0.15 mm of an adhesive, G = 1.1 GPa, 32 MPa in shear."
    stated = [said("adherends.load_in.modulus", "200", "GPa"), said("adherends.load_out.modulus", "200", "GPa"), said("steps.all.length", "36", "mm"), said("steps.all.load_in_thickness", "3", "mm"),
              said("steps.all.load_out_thickness", "3", "mm"), said("adhesives.1.thickness", "0.15", "mm"), said("adhesives.1.shear_modulus", "1.1", "GPa"), said("adhesives.1.shear_strength", "32", "MPa")]
    asked = "Machined as two steps of 18 mm, 2 mm and then 1 mm of the first plate and the other way round in the second, how much more would it carry before it yields?"
    steps = [said("steps.count", "two"), said("steps.all.length", "18", "mm"), said("steps.1.load_in_thickness", "2", "mm"), said("steps.2.load_in_thickness", "1", "mm"), said("steps.1.load_out_thickness", "1", "mm"),
             said("steps.2.load_out_thickness", "2", "mm")]
    out = checked(plan(step("describe", told, stated=stated, whole=True), step("cases", asked, question=asked, asks="limit", cases=[{"name": None, "stated": []}, {"name": None, "stated": steps}])), f"{told} {asked}", {})
    assert out.ok and [one["length"] for one in jp.described({}, out.steps)["steps"]] == [36], out.reasons


def test_a_value_given_only_as_the_ones_to_compare_is_not_asked_for():
    told = "Two steel plates, 200 GPa and 2.5 mm thick each, are bonded with 0.15 mm of an adhesive, G = 1.1 GPa, 32 MPa in shear."
    one = [said("adherends.load_in.modulus", "200", "GPa"), said("adherends.load_out.modulus", "200", "GPa"), said("steps.all.load_in_thickness", "2.5", "mm"), said("steps.all.load_out_thickness", "2.5", "mm"),
           said("adhesives.1.thickness", "0.15", "mm"), said("adhesives.1.shear_modulus", "1.1", "GPa"), said("adhesives.1.shear_strength", "32", "MPa")]
    asked = "How does its elastic limit change for overlaps of 20, 30 and 40 mm?"
    compares = step("compare", asked, question=asked, asks="limit", stated=[said("steps.all.length", value, "mm") for value in ("20", "30", "40")])
    out = checked(plan(step("describe", told, stated=one, whole=True), compares), f"{told} {asked}", {})
    assert out.ok and jp.described({}, out.steps)["steps"][0]["length"] == 20, out.reasons
    assert out.steps[0]["line"].endswith("; the overlap is given as values to compare, and stands at the first") and out.steps[1]["line"] == "Compare the overlap at 20, 30 and 40 mm"
    # a range the joints are worked over is the same; one end of it is the joint's
    ranged = "How does its elastic limit change with a film from 0.1 to 0.6 mm thick, with a 30 mm overlap and with a 50 mm one?"
    whole = [entry for entry in one if entry["path"] != "adhesives.1.thickness"] + [said("steps.all.length", "30", "mm")]
    cases = step("cases", ranged, question=ranged, asks="limit", cases=[{"name": None, "stated": []}, {"name": None, "stated": [said("steps.all.length", "50", "mm")]}],
                 stated=[said("adhesives.1.thickness", "0.1", "mm"), said("adhesives.1.thickness", "0.6", "mm")])
    words = told.replace("0.15 mm of ", "")
    out = checked(plan(step("describe", words, stated=whole, whole=True), cases), f"{words} {ranged}", {})
    assert out.ok and jp.described({}, out.steps)["adhesives"][0]["thickness"] == 0.1, out.reasons
    # asked of the joint itself too, or with another value missing, it is asked for as before
    peak = "What load does it stay elastic to?"
    out = checked(plan(step("describe", told, stated=one, whole=True), compares, step("answer", peak, question=peak, asks="limit")), f"{told} {asked} {peak}", {})
    assert not out.ok and out.asking == "What is the overlap's length?"
    assert not checked(plan(step("describe", told, stated=one[1:], whole=True), compares), f"{told} {asked}", {}).ok


def test_the_joint_alone_is_worked_over_a_range():
    asked = "How does its elastic limit change with a paste from 0.1 mm to 0.9 mm thick?"
    ends = [said("adhesives.1.thickness", "0.1", "mm"), said("adhesives.1.thickness", "0.9", "mm")]
    out = checked(plan(step("cases", asked, question=asked, asks="limit", cases=[{"name": None, "stated": []}], stated=ends)), asked)
    assert out.ok and out.steps[0]["line"].startswith("Work the joint, over the adhesive thickness from "), out.reasons or out.steps[0]["line"]
    assert "worked over a range" in " ".join(checked(plan(step("cases", asked, question=asked, asks="limit", cases=[{"name": None, "stated": []}])), asked).reasons)


LETTERED = ("Two laps of aluminium, E = 71 GPa, are bonded over 28 mm with 0.18 mm of a paste, G = 850 MPa, 30 MPa in shear, with a plastic shear strain of 0.4. Lap M has two plates of 4 mm. "
            "Lap N has an outer plate of 6 mm. Find what each lap carries.\n(a) What load does each lap fail at?\n(b) Plot the shear stress along the overlap in each.\n"
            "(c) What is the ratio of the two failure loads?")
LAP_M = [said("adherends.load_in.modulus", "71", "GPa"), said("adherends.load_out.modulus", "71", "GPa"), said("steps.1.length", "28", "mm"), said("steps.1.load_in_thickness", "4", "mm"),
         said("steps.1.load_out_thickness", "4", "mm"), said("adhesives.1.thickness", "0.18", "mm"), said("adhesives.1.shear_modulus", "850", "MPa"), said("adhesives.1.shear_strength", "30", "MPa"),
         said("adhesives.1.plastic_strain", "0.4")]
LAPS = [{"name": "Lap M", "stated": []}, {"name": "Lap N", "stated": [said("steps.1.load_out_thickness", "6", "mm")]}]
FIRST = "What load does each lap fail at?"


def lettered(more: str = "", *steps, asks: str = "whole", stated: tuple = (), unread=()):
    return checked(plan(step("describe", LETTERED.split(" Find")[0], stated=LAP_M, whole=True), step("cases", FIRST, question=FIRST, asks=asks, cases=LAPS, stated=list(stated)), *steps, unread=unread),
                   LETTERED + more, {})


def test_joints_side_by_side_take_every_part_that_asks_for_what_they_show():
    out = lettered()  # the load in (a), its plot in (b), the ratio of the two in (c), and the words before (a)
    assert out.ok and [s["tool"] for s in out.steps] == ["describe", "cases"] and not out.unread, out.reasons
    # what the plan itself lists as not read, and its step draws, is not said to be missing from the answer
    drawn = {"quote": "Plot the shear stress along the overlap in each", "reason": "not_offered"}
    assert not lettered("", step("cases", "What is the ratio of the two failure loads?", question=FIRST, asks="failure", cases=LAPS), unread=[drawn]).unread
    # another joint, another calculation or a formula is still a part of its own
    for part in ("(d) Find the load each lap fails at with an overlap of 44 mm.", "(d) Find the load each lap fails at if the paste is made softer.", "(d) Find the peel stress at the ends of each lap.",
                 "(d) Find a formula for the shear stress in each lap.", "(d) Plot the shear stress in each lap at failure."):
        assert "leaves out words that ask for a step" in " ".join(lettered("\n" + part).reasons), part


GROWN = ("A 2 mm steel skin, 200 GPa, is cracked right through and gets a bonded steel patch of 0.4 mm plies, 200 GPa, in 3 steps of 1 ply each: 15 mm, 15 mm and 40 mm long. The adhesive is 0.2 mm thick, G = 800 MPa, 32 MPa in "
         "shear, and is linear to failure. The skin breaks at 420 MPa and the patch at 390 MPa. The load is 180 N/mm.\n"
         "(a) Analyze half of the joint by symmetry (0 < x < 70 mm) and solve for the unknown loads. Plot the load in the patch.\n(b) Solve by hand. What load does the joint fail at, and what is the failure mode?\n"
         "(c) Work it with a 4th ply too, a step of 15 mm more at the tip.")
GROWN_STATED = [said("adherends.load_in.modulus", "200", "GPa"), said("adherends.load_out.modulus", "200", "GPa"), said("adherends.load_in.tension_strength", "420", "MPa"), said("adherends.load_out.tension_strength", "390", "MPa"),
                said("adherends.load_out.ply_thickness", "0.4", "mm"), said("adherends.load_out.plies_per_step", "1"), said("steps.count", "3"), said("steps.1.length", "15", "mm"), said("steps.2.length", "15", "mm"),
                said("steps.3.length", "40", "mm"), said("steps.all.load_in_thickness", "2", "mm"), said("adhesives.1.thickness", "0.2", "mm"), said("adhesives.1.shear_modulus", "800", "MPa"),
                said("adhesives.1.shear_strength", "32", "MPa"), said("adhesives.1.plastic_strain", "0"), said("applied.load", "180", "N/mm")]
MORE = [said("steps.count", "4"), said("steps.1.length", "15", "mm"), said("steps.2.length", "15", "mm"), said("steps.3.length", "15", "mm"), said("steps.4.length", "40", "mm"), said("steps.all.load_in_thickness", "2", "mm")]


def grown(*asks: str, ask: str = GROWN):
    quotes = {"forces": "Plot the load in the patch", "breaks": "What load does the joint fail at", "limit": "What load does the joint fail at"}
    return checked(plan(step("describe", ask.split("\n")[0], stated=GROWN_STATED, whole=True), *(step("answer", quotes[one], question=quotes[one] + "?", asks=one) for one in asks),
                        step("cases", "Work it with a 4th ply too", question="What does a 4th ply change?", asks="stations", cases=[{"name": None, "stated": []}, {"name": "4th ply", "stated": MORE}])), ask, {})


def test_how_a_problem_is_solved_its_unknowns_and_which_part_fails_first_are_in_the_answers_beside_them():
    out = grown("forces", "breaks")
    assert out.ok and not out.unread, out.reasons or out.unread
    # an answer on the adhesive alone does not say which part fails first, and half a joint of other values is another joint
    assert "what is the failure mode" in " ".join(grown("forces", "limit").reasons)
    other = grown("forces", "breaks", ask=GROWN.replace("Analyze half of the joint by symmetry", "Analyze half of the joint by symmetry with a 5 mm skin"))
    assert "5 mm skin" in " ".join(other.reasons)


def test_the_unknowns_no_step_solves_for_are_named_and_cost_no_answer_beside_them(monkeypatch):
    ask = PARTS_ASK.split(" (b)")[0].replace("What is the largest", "Solve for the unknown end loads. What is the largest")
    raw = plan(step("describe", ask.split(" The pull")[0], stated=LAP, whole=True), PEAK_ASKED)
    made = planned(monkeypatch, raw, raw, ask=ask)
    assert made.state == "proposed" and [u["quote"] for u in made.unread] == ["Solve for the unknown end loads"], made.reason


def test_a_case_with_a_step_more_gains_its_plies_as_the_patch_described_does():
    out = grown("forces", "breaks")
    case = out.steps[-1]["change"]["cases"][1]
    table = describe_joint(jp.described({}, out.steps), case["stated"], False)
    assert [one["load_out_thickness"] for one in table["steps"]] == [0.4, 0.8, 1.2, 1.6]


def test_a_case_with_a_step_more_that_says_every_step_again_keeps_the_skin_it_does_not_say(monkeypatch):
    # the plies counted step by step, and the skin's one thickness said of the joint described only (amendment 3)
    counted = [entry for entry in GROWN_STATED if not entry["path"].endswith("plies_per_step")] + [said(f"steps.{n}.load_out_plies", str(n)) for n in (1, 2, 3)]
    more = [entry for entry in MORE if entry["path"] != "steps.all.load_in_thickness"] + [said(f"steps.{n}.load_out_plies", str(n)) for n in (1, 2, 3, 4)]
    monkeypatch.setitem(globals(), "GROWN_STATED", counted)
    monkeypatch.setitem(globals(), "MORE", more)
    out = grown("forces", "breaks")
    assert out.ok and not out.unread, out.reasons or out.unread
    table = describe_joint(jp.described({}, out.steps), out.steps[-1]["change"]["cases"][1]["stated"], False)
    assert [(one["length"], one["load_in_thickness"], one["load_out_thickness"]) for one in table["steps"]] == [(15, 2, 0.4), (15, 2, 0.8), (15, 2, 1.2), (40, 2, 1.6)]


@pytest.mark.parametrize("stated", [[], [said("adherends.load_out.plies", "3")], [said("steps.1.length", "70", "mm"), said("steps.1.load_out_plies", "3")]])
@pytest.mark.parametrize("counted", [False, True])
def test_a_patch_beside_the_same_with_no_steps_has_all_its_plies_however_they_are_said(monkeypatch, stated, counted):
    if counted:
        monkeypatch.setitem(globals(), "GROWN_STATED", [entry for entry in GROWN_STATED if not entry["path"].endswith("plies_per_step")] + [said(f"steps.{n}.load_out_plies", str(n)) for n in (1, 2, 3)])
    monkeypatch.setitem(globals(), "MORE", [said("steps.count", "one"), *stated])
    ask = GROWN.replace("Work it with a 4th ply too, a step of 15 mm more at the tip", "Work it with a 4th ply too, or rather with its 3 plies in one step of 70 mm")
    out = grown("forces", "breaks", ask=ask)
    assert out.ok, out.reasons
    table = describe_joint(jp.described({}, out.steps), out.steps[-1]["change"]["cases"][1]["stated"], False)
    assert table["steps"] == [{"length": 70, "load_in_thickness": 2, "load_out_thickness": 1.2}]


BUILT_IN_STEPS = ("A 2 mm aluminium panel, E = 71 GPa, is cracked right through and carries 160 N/mm. Its bonded carbon patch, 130 GPa, is built up in 3 steps from the tip: 2 plies over 12 mm, 4 plies over 12 mm, then 6 plies "
                  "over 30 mm, 0.3 mm a ply. The paste is 0.15 mm thick, G = 900 MPa, 35 MPa in shear. Compare its largest shear stress with that of the same patch without the steps. What would a fourth step give, 8 plies over the last "
                  "30 mm, with the third step then 12 mm long?")


def beside_no_steps(ask: str = BUILT_IN_STEPS, plain: str = "without the steps"):
    stated = [said("adherends.load_in.modulus", "71", "GPa"), said("adherends.load_out.modulus", "130", "GPa"), said("adherends.load_out.ply_thickness", "0.3", "mm"), said("steps.count", "3"), said("steps.1.length", "12", "mm"),
              said("steps.2.length", "12", "mm"), said("steps.3.length", "30", "mm"), *(said(f"steps.{n}.load_out_plies", str(2 * n)) for n in (1, 2, 3)), said("steps.all.load_in_thickness", "2", "mm"),
              said("adhesives.1.thickness", "0.15", "mm"), said("adhesives.1.shear_modulus", "900", "MPa"), said("adhesives.1.shear_strength", "35", "MPa"), said("applied.load", "160", "N/mm")]
    cases = [{"name": None, "stated": []}, {"name": plain, "stated": [said("steps.count", "1")]},
             {"name": "fourth step", "stated": [said("steps.count", "4"), said("steps.3.length", "12", "mm"), said("steps.4.length", "30", "mm"), said("steps.4.load_out_plies", "8")]}]
    return checked(plan(step("describe", ask.split(" Compare")[0], stated=stated, whole=True), step("cases", "Compare its largest shear stress", question="How do the three compare?", asks="peak", cases=cases)), ask, {})


@pytest.mark.parametrize("plain", ["without the steps", "without any steps", "of constant thickness", "with no steps", "in a plain lap"])
def test_a_joint_with_no_steps_is_one_step_though_the_sentence_writes_no_1(plain):
    out = beside_no_steps(BUILT_IN_STEPS.replace("without the steps", plain), plain)
    assert out.ok, out.reasons
    table = describe_joint(jp.described({}, out.steps), out.steps[1]["change"]["cases"][1]["stated"], False)
    assert table["steps"] == [{"length": 54, "load_in_thickness": 2, "load_out_thickness": 1.8}]


def test_a_count_of_one_is_still_the_sentences_words():
    out = beside_no_steps(BUILT_IN_STEPS.replace("without the steps", "with a softer paste"), "with a softer paste")
    assert "1 is not a number the sentence writes" in " ".join(out.reasons)


def test_a_question_that_names_a_joint_the_step_works_is_answered_by_it():
    assert beside_no_steps().ok, "what a fourth step gives is in the table of the three"
    # what else is asked of that joint is not
    for asked in ("What would a fourth step weigh, 8 plies", "What is the best length of a fourth step, 8 plies", "What would a fourth step give at 120 °C, 8 plies", "What would a fourth step cost, 8 plies"):
        assert "leaves out words that ask for a step" in " ".join(beside_no_steps(BUILT_IN_STEPS.replace("What would a fourth step give, 8 plies", asked)).reasons), asked


def test_joints_side_by_side_are_drawn_at_one_load_and_a_part_that_names_another_is_its_own():
    failed = "\n(d) Plot the shear stress in each lap at failure."
    assert not lettered(failed, asks="failure").reasons, "asked what they fail at, they are drawn there"
    for part in ("(d) Plot the shear stress in each lap at its elastic limit.", "(d) Plot the load each plate carries along the overlap."):
        assert "leaves out words that ask for a step" in " ".join(lettered("\n" + part, asks="failure").reasons), part
        assert not lettered("\n" + part).reasons, part


def test_joints_worked_over_a_range_do_not_draw_how_each_runs_along_its_bond():
    ends = (said("adhesives.1.thickness", "0.1", "mm"), said("adhesives.1.thickness", "0.5", "mm"))
    told = "\n(d) Work each with the paste from 0.1 mm to 0.5 mm."
    out = lettered(told, stated=ends)
    assert "Plot the shear stress along the overlap in each" in " ".join(out.reasons), "its graph is against the paste's thickness"


def test_the_most_a_longer_bond_carries_is_part_of_the_load_it_fails_at():
    quote = {"quote": "Compare the load with the simplified solution for a long overlap (tanh = 1)", "reason": "not_offered"}
    asked = f"{LETTERED.split(' Find')[0]} What load does lap M fail at? {quote['quote']}."
    one = plan(step("describe", LETTERED.split(" Find")[0], stated=LAP_M, whole=True), step("answer", "What load does lap M fail at?", question="What load does lap M fail at?", asks="failure"), unread=[quote])
    out = checked(one, asked, {})
    assert out.ok and not out.unread, out.reasons or out.unread
    limit = plan(one["steps"][0], one["steps"][1] | {"args": one["steps"][1]["args"] | {"asks": "limit"}}, unread=[quote])
    assert [u["quote"] for u in checked(limit, asked, {}).unread] == [quote["quote"]], "an answer that does not hold it leaves it out"


def test_a_comparison_whose_part_asks_for_each_profile_is_joints_side_by_side():
    told = LETTERED.split(" Lap N")[0]
    asked = "Work it for overlaps of 18, 28 and 40 mm: what load does each fail at, and how long is the plastic zone?"
    compares = step("compare", asked, question=asked, asks="failure", stated=[said("steps.all.length", value, "mm") for value in ("18", "28", "40")])
    described = step("describe", told, stated=LAP_M, whole=True)
    out = checked(plan(described, compares), f"{told} {asked}", {})
    assert out.ok, out.reasons
    assert out.steps[1]["tool"] == "cases" and [case["name"] for case in out.steps[1]["change"]["cases"]] == ["18 mm overlap", "28 mm overlap", "40 mm overlap"]
    assert out.steps[1]["change"]["cases"][2]["stated"] == [{"path": "steps.1.length", "value": 40.0, "unit": "mm"}] and out.steps[1]["change"]["asks"] == "failure"
    # with no such words it is the comparison it was, and so is one of more values than stand side by side
    plain = "What load does it fail at for overlaps of 18, 28 and 40 mm?"
    assert checked(plan(described, compares | {"quote": plain} | {"args": compares["args"] | {"question": plain}}), f"{told} {plain}", {}).steps[1]["tool"] == "compare"
    many = "For overlaps of 18, 22, 28, 34 and 40 mm, how long is the plastic zone?"
    five = step("compare", many, question=many, asks="failure", stated=[said("steps.all.length", value, "mm") for value in ("18", "22", "28", "34", "40")])
    assert checked(plan(described, five), f"{told} {many}", {}).steps[1]["tool"] == "compare"


def test_a_range_of_the_paste_said_as_the_descriptions_own_is_the_cases_range():
    asked = "What load does each lap stay elastic to with the paste from 0.1 to 0.5 mm?"
    words = LETTERED.split(" Find")[0] + " " + asked
    made = plan(step("describe", LETTERED.split(" Find")[0], stated=LAP_M, whole=True),
                step("cases", asked, question=asked, asks="limit", cases=LAPS, stated=[said("bondline.from", "0.1"), said("bondline.to", "0.5", "mm")]))
    out = checked(made, words, {})
    assert out.ok, out.reasons
    assert out.steps[1]["change"]["against"] == {"path": "adhesives.all.thickness", "from": {"value": 0.1, "unit": "mm"}, "to": {"value": 0.5, "unit": "mm"}}


DESIGN_ASK = "The paste takes a plastic shear strain of 0.3. What load brings it to its elastic strain and 25% of the plastic one, and what load to a shear strain of 0.2?"


@pytest.mark.parametrize(("path", "value", "unit", "words"), [("adhesives.1.design_share", "25", "%", "its load at the elastic strain and 25 % of the plastic one"), ("adhesives.1.design_strain", "0.2", "", "its load at a shear strain of 0.2")])
def test_a_strain_to_find_the_load_at_is_stated_as_the_sentence_writes_it(path, value, unit, words):
    asks = "What load brings it to its elastic strain and 25% of the plastic one, and what load to a shear strain of 0.2?"
    out = checked(plan(step("describe", "The paste takes a plastic shear strain of 0.3", stated=[said("adhesives.1.plastic_strain", "0.3"), said(path, value, unit)]), step("answer", asks, question=asks, asks="design")), DESIGN_ASK)
    assert out.ok and words in out.steps[0]["line"] and out.steps[1]["line"].endswith("(read as: the load at the shear strain stated)"), (out.reasons, out.steps)
    unread = checked(plan(step("describe", "The paste takes a plastic shear strain of 0.3", stated=[said("adhesives.1.plastic_strain", "0.3"), said("adhesives.1.design_share", "25")])), DESIGN_ASK)
    assert "its unit is %" in " ".join(unread.reasons)


def test_an_answer_from_a_joint_in_values_is_no_answer_to_one_in_letters_and_the_formula_stands_without_it():
    from anisotropy_api.planner import results_left
    peak = step("answer", "Where is the stress highest", question="Where is the stress highest?")
    for joint in ({}, None):
        assert not derived(LETTERS, LETTERS_ASK, joint, peak).ok
        with results_left() as left:
            out = derived(LETTERS, LETTERS_ASK, joint, peak)
        assert out.ok and [s["tool"] for s in out.steps] == ["derive"] and left == ["Where is the stress highest"]


def test_two_joints_in_letters_or_one_warmed_have_a_formula_each():
    ask = LETTERS_ASK + " Then give the shear stress when the joint is also cooled by ΔT, with expansions αp and αs."
    warm = [*LETTERS, said("symbol.temperature_change", "ΔT"), said("symbol.load_in.expansion", "αp"), said("symbol.load_out.expansion", "αs")]
    out = checked(plan(step("derive", LETTERS_ASK, stated=LETTERS, question="What is the shear stress?"),
                       step("derive", "give the shear stress when the joint is also cooled by ΔT", stated=warm, question="What is the shear stress then?")), ask, {})
    assert out.ok, out.reasons
    assert [r"\Delta T" in json.dumps(s["change"]["results"]).replace("\\\\", "\\") for s in out.steps] == [False, True]


# ------------------------------------------------------------------------------------------- a joint not stated yet (amendment 31)

@pytest.mark.parametrize("left_out, asked", [
    (("adhesives.1.thickness",), "What is the adhesive's thickness?"),
    (("adhesives.1.thickness", "adhesives.1.shear_modulus"), "What are the adhesive's shear modulus and the adhesive's thickness?"),
    (("adherends.load_in.modulus", "adherends.load_in.name"), "What is the modulus of the adherend the load comes in through?"),
    (("steps.2.load_in_thickness", "steps.2.load_out_thickness"), "What is each adherend's thickness in step 2?"),
    (("applied.load", "adhesives.1.shear_strength"), "What is the load, or the adhesive's shear strength to find the load it takes?"),
])
def test_every_value_a_stated_joint_leaves_out_is_asked_for_and_none_is_filled_in(left_out, asked):
    stated = [entry for entry in WHOLE if entry["path"] not in left_out]
    raw = plan(step("describe", GOOD["steps"][0]["quote"], stated=stated, whole=False), GOOD["steps"][1])
    out = checked(raw, joint={})
    assert not out.ok and not out.steps and out.asking == asked


def test_with_no_joint_stated_yet_the_sentence_states_one_of_its_own_and_the_model_is_shown_none():
    assert jp.joint_view(WHOLE_ASK, {})["joint"] is None
    raw = json.loads(json.dumps(GOOD))
    raw["steps"][0]["args"]["whole"] = False
    out = checked(raw, joint={})
    assert out.ok and out.steps[0]["change"]["whole"] is True and out.steps[0]["line"].startswith("State the joint: ")
    assert jp.described({}, [{**s, "state": "planned"} for s in out.steps]) == jp.described(held(), [{**s, "state": "planned"} for s in checked(GOOD).steps])


@pytest.mark.parametrize("asks, form, held_as", [("peak", "curve", "curve"), ("peak", None, "number"), ("stations", None, "curve"), ("outside", "number", "explanation"),
                                                 ("limit", "comparison", "comparison"), ("place", "curve", "number")])
def test_an_answer_carries_its_form_and_one_its_question_cannot_take_is_put_right_not_refused(asks, form, held_as):
    ask = "how does the shear stress run along the overlap?"
    out = checked(plan(step("answer", ask, question="How does the shear stress run along the overlap?", asks=asks, form=form)), ask)
    assert out.ok and out.steps[0]["change"] == {"asks": asks, "form": held_as}
    assert set(jp.FORMS_OF) == set(jp.JOINT_ASKS) and {f for forms in jp.FORMS_OF.values() for f in forms} == set(jp.JOINT_FORMS)


def test_a_question_of_the_result_with_no_joint_stated_asks_for_the_joint():
    ask = "where is the shear stress highest?"
    out = checked(plan(step("answer", ask, question="Where is the shear stress highest?")), ask, joint={})
    assert not out.ok and out.asking == ("What are each adherend's modulus; the overlap's length, or each step's; each adherend's thickness; the adhesive's shear modulus; "
                                         "the adhesive's thickness; and the load, or the adhesive's shear strength to find the load it takes?")


def test_a_question_back_may_name_a_value_the_joint_was_shown_with_but_no_other():
    ask = "make the bondline thinner"
    asked = checked(plan(question="How thin should the bondline be: it is 0.25 mm now?"), ask)
    assert asked.ok and asked.question == "How thin should the bondline be: it is 0.25 mm now?"
    stray = checked(plan(question="Should the bondline be 0.1 mm?"), ask)
    assert not stray.ok and "0.1" in stray.reasons[0]


def test_an_answer_alone_asks_of_the_joint_on_the_page():
    ask = "what is the elastic limit load?"
    out = checked(plan(step("answer", ask, question="What is the elastic limit load?")), ask)
    assert out.ok and [s["tool"] for s in out.steps] == ["answer"]


# ------------------------------------------------------------------------------------------- the check by the solid model (ADR-0231 amendment 4)

CHECK_ASK = ("check the hand answer with a finite element model of the joint: 20 mm wide, Poisson's ratio 0.28 for the laminate, "
             "0.33 for the doubler and 0.4 for the adhesive")
CHECK_QUOTE = "check the hand answer with a finite element model of the joint"
SOLID = [said("solid.width", "20", "mm"), said("solid.poisson_load_in", "0.28"), said("solid.poisson_load_out", "0.33"), said("solid.poisson_adhesive", "0.4")]


def test_a_check_is_planned_with_the_width_and_the_poissons_ratios_the_sentence_writes_in_the_joints_own_units():
    out = checked(plan(step("check", CHECK_QUOTE, stated=SOLID)), CHECK_ASK)
    assert out.ok, out.reasons
    (only,) = out.steps
    assert (only["tool"], only["role"], only["question"]) == ("check", "Solver", None)
    assert only["change"] == {"action": "check", "adhesive": 1, "width": 20.0, "poisson_load_in": 0.28, "poisson_load_out": 0.33, "poisson_adhesive": 0.4}
    assert only["line"] == ("Check the hand answer by a solid finite element model of the joint: the adhesive; width 20 mm; Poisson's ratios "
                            "0.28 (load-in adherend), 0.33 (load-out adherend), 0.4 (adhesive)")
    # a width written in another unit is the engine's conversion to the joint's own, and the joint a check is made of is the one the
    # description leaves: stated in inches, 0.8 in stays 0.8 in
    inches = checked(plan(step("check", CHECK_QUOTE, stated=[said("solid.width", "2", "cm"), *SOLID[1:]])), CHECK_ASK.replace("20 mm", "2 cm"))
    assert inches.ok and inches.steps[0]["change"]["width"] == pytest.approx(20.0)
    ask = WHOLE_ASK + " Then check it with a 3D model 0.8 in wide, Poisson's ratio 0.3 for the strap, 0.31 for the panel and 0.35 for the adhesive."
    after = checked(plan(GOOD["steps"][0], step("check", "check it with a 3D model 0.8 in wide", stated=[
        said("solid.width", "0.8", "in"), said("solid.poisson_load_out", "0.3"), said("solid.poisson_load_in", "0.31"), said("solid.poisson_adhesive", "0.35")]),
        GOOD["steps"][1]), ask)
    assert after.ok, after.reasons
    assert [s["tool"] for s in after.steps] == ["describe", "check", "answer"] and after.steps[1]["change"]["width"] == pytest.approx(0.8)
    assert "width 0.8 in" in after.steps[1]["line"]


@pytest.mark.parametrize("stated, ask, words", [
    (SOLID[:1], CHECK_ASK, "needs the load-in adherend's Poisson's ratio, the load-out adherend's Poisson's ratio, the adhesive's Poisson's ratio, which the sentence does not state: ask for them, none is assumed"),
    (SOLID[1:], CHECK_ASK, "needs the width modelled, which the sentence does not state: ask for it, none is assumed"),
    ([said("solid.width", "25", "mm"), *SOLID[1:]], CHECK_ASK, "25"),
    ([said("solid.width", "20"), *SOLID[1:]], CHECK_ASK, "with no unit"),
    ([SOLID[0], said("solid.poisson_load_in", "0.28", "mm"), *SOLID[2:]], CHECK_ASK, "is a ratio, and takes no unit"),
    ([*SOLID[:3], said("solid.poisson_adhesive", "0.5")], CHECK_ASK.replace("0.4 for", "0.5 for"), "must be from 0 to less than 0.5"),
    ([*SOLID, said("solid.thickness", "20", "mm")], CHECK_ASK, "is not a value a check states"),
    ([*SOLID, SOLID[0]], CHECK_ASK, "solid.width is stated twice"),
    ([*SOLID, said("solid.adhesive", "2")], CHECK_ASK + " for adhesive 2", "adhesive 2 is not one of them"),
])
def test_a_check_missing_a_value_or_not_keeping_to_the_sentence_is_refused_and_nothing_is_assumed(stated, ask, words):
    out = checked(plan(step("check", CHECK_QUOTE, stated=stated)), ask)
    assert not out.ok and any(words in reason for reason in out.reasons), out.reasons


@pytest.mark.parametrize("stated", [SOLID[:1], SOLID[1:], []])
def test_a_check_that_lacks_a_value_holds_back_no_answer_and_is_said_to_need_it(stated):
    ask = WHOLE_ASK + " " + CHECK_ASK.replace("doubler", "strap")
    out = checked(plan(*GOOD["steps"], step("check", CHECK_QUOTE, stated=stated)), ask, joint={})
    assert out.ok, out.reasons
    assert [s["tool"] for s in out.steps] == [s["tool"] for s in GOOD["steps"]]
    assert out.unread == [{"quote": CHECK_QUOTE, "reason": "check_values"}]
    # a value the sentence does not write is still refused, and never listed as a gap
    invented = checked(plan(*GOOD["steps"], step("check", CHECK_QUOTE, stated=[*SOLID[:3], said("solid.poisson_adhesive", "0.37")])), ask, joint={})
    assert not invented.ok and "0.37" in invented.reasons[0]


def test_a_question_back_for_the_checks_values_alone_is_sent_back_once_where_the_sentence_states_a_joint():
    ask = WHOLE_ASK + " Check it with a finite element model too."
    question = "The finite element check needs the width of the joint to model and the adhesive's Poisson's ratio. What are they?"
    out = checked(plan(question=question), ask, joint={})
    assert out.question is None and out.reasons == [jp.CHECK_ALONE]
    asked = ClaudeAssistant("claude-opus-5-5", client=Scripted(plan(question=question), plan(*GOOD["steps"], step("check", "Check it with a finite element model too", stated=[]))))
    made = jp.make_joint_plan(asked, ask, {}, [])
    assert made.state == "proposed" and made.unread == [{"quote": "Check it with a finite element model too", "reason": "check_values"}]
    asked = ClaudeAssistant("claude-opus-5-5", client=Scripted(plan(question=question), plan(question=question)))
    again = jp.make_joint_plan(asked, ask, {}, [])
    assert again.state == "question" and again.question == question  # the same question twice is asked
    # of the joint as it stands, the check may be all that is asked; a question for a value is sent back once too, as the server asks for what is missing (ADR-0207 amendment 3)
    assert checked(plan(question=question), "Check it with a finite element model").question == question
    both = "What are the overlap's length, and the width for the finite element check?"
    asked = checked(plan(question=both), ask, joint={})
    assert asked.question is None and asked.reasons == [jp.VALUES_FIRST]


def test_a_question_back_may_say_after_it_why_it_is_asked():
    ask = "A strap is bonded on a plate that runs on under it. What does the bond carry?"
    question = "How long is the strap from end to end? Its length is needed to work the bond."
    out = checked(plan(question=question), ask, joint={})
    assert out.ok and out.question == question
    decided = checked(plan(question="How long is the strap? It is safe at any length."), ask, joint={})
    assert not decided.ok and "decides" in decided.reasons[0]
    stray = checked(plan(question="How long is the strap? A usual one is 40 mm."), ask, joint={})
    assert not stray.ok and "40" in stray.reasons[0]


def test_a_check_asks_no_question_is_planned_once_and_a_description_cannot_state_its_values():
    twice = checked(plan(step("check", CHECK_QUOTE, stated=SOLID), step("check", "20 mm wide", stated=SOLID)), CHECK_ASK)
    assert not twice.ok and "checked once" in twice.reasons[0]
    asking = checked(plan(step("check", CHECK_QUOTE, stated=SOLID, question="Is it right?")), CHECK_ASK)
    assert not asking.ok and "a check asks no question" in asking.reasons[0]
    misplaced = checked(plan(step("describe", "20 mm wide", stated=[said("solid.width", "20", "mm")])), CHECK_ASK)
    assert not misplaced.ok and "is not a path a description states" in misplaced.reasons[0]
    assert jp.JOINT_REPORTED == ("answer", "compare", "cases", "check") and "check" in jp.JOINT_TOOLS
    shown = jp.joint_view(CHECK_ASK, held())
    assert {"solid.width", "solid.poisson_adhesive"} <= {path["path"] for path in shown["paths"]}
    assert [tool["name"] for tool in shown["tools"]] == ["describe", "answer", "compare", "cases", "improve", "design", "derive", "check"]


# ------------------------------------------------------------------------- one input compared at several values (amendment 32)

def length_of(step_number: object, *values: str, unit: str = "mm") -> list[dict]:
    return [said(f"steps.{step_number}.length", value, unit) for value in values]


def test_a_comparison_keeps_the_values_as_written_and_shows_every_value_it_works():
    ask = "Which length of step 2 is better, 8, 15 or 20 mm?"
    out = checked(plan(step("compare", ask, stated=length_of(2, "8", "15", "20"), question=ask, asks="limit")), ask)
    assert out.ok, out.reasons
    only, = out.steps
    assert (only["tool"], only["role"], only["question"]) == ("compare", "Solver", ask)
    assert only["line"] == "Compare the length of step 2 at 8, 15 and 20 mm, beside the joint's own 12 mm"
    assert only["change"] == {"action": "compare", "path": "steps.2.length", "values": [{"value": v, "unit": "mm"} for v in (8.0, 15.0, 20.0)], "between": False, "asks": "limit"}


def test_a_comparison_that_names_no_value_has_none_and_the_engine_looks_about_the_joints_own():
    ask = "What would a thicker bondline do?"
    out = checked(plan(step("compare", ask, stated=[said("adhesives.1.thickness", "")], question=ask)), ask)
    assert out.ok and out.steps[0]["change"]["values"] == [] and out.steps[0]["line"].endswith("mm, values about its own"), out.reasons
    range_ask = "How does the peak change with step 1 from 0.4 to 1 in?"
    ranged = checked(plan(step("compare", range_ask, stated=length_of(1, "0.4", "1", unit="in"), question="How does the peak change?", between=True)), range_ask)
    assert ranged.ok and ranged.steps[0]["change"]["between"] is True and "10.16 (0.4 in)" in ranged.steps[0]["line"], ranged.reasons


def test_a_comparison_of_a_joint_stated_in_the_same_sentence_is_worked_on_that_joint():
    ask = "make step 1 10 mm long, then compare loads of 100 and 200 N/mm"
    out = checked(plan(step("describe", "make step 1 10 mm long", stated=length_of(1, "10")),
                       step("compare", "compare loads of 100 and 200 N/mm", stated=[said("applied.load", "100", "N/mm"), said("applied.load", "200", "N/mm")], question="How do they compare?")), ask)
    assert out.ok and out.steps[1]["line"] == "Compare the load at 100 and 200 N/mm, beside the joint's own 150 N/mm", out.reasons


@pytest.mark.parametrize(("ask", "given", "reason"), [
    ("compare steps of 8 and 15 mm", {"stated": length_of(1, "8", "16")}, "16 is not a number the sentence writes"),
    ("compare 8 mm in step 1 and 15 mm in step 2", {"stated": [*length_of(1, "8"), *length_of(2, "15")]}, "every entry of its stated has the same path"),
    ("compare one step with two", {"stated": [said("steps.count", "one")]}, "is not a value a comparison varies"),
    ("compare a third step of 8 or 15 mm", {"stated": length_of(3, "8", "15")}, "step 3 is not one of them"),
    ("compare steps from 8 mm", {"stated": length_of(1, "8"), "between": True}, "between its two ends"),
    ("compare the steps at 12 mm", {"stated": length_of(1, "12")}, "two different values"),
    ("compare the steps", {"stated": []}, "varies one value of the joint")])
def test_a_comparison_the_sentence_does_not_carry_is_refused_with_the_reason(ask, given, reason):
    out = checked(plan(step("compare", ask, question="Which is better?", **given)), ask)
    assert not out.ok and reason in " ".join(out.reasons), out.reasons


def test_a_comparison_asks_its_question_and_stands_after_the_description():
    ask = "compare steps of 8 and 15 mm"
    unasked = checked(plan(step("compare", ask, stated=length_of(1, "8", "15"))), ask)
    assert not unasked.ok and "names the question it answers" in unasked.reasons[0]
    late = checked(plan(step("compare", ask, stated=length_of(1, "8", "15"), question="Which is better?"), step("describe", ask, stated=length_of(1, "8"))), ask)
    assert not late.ok and "before any answer, comparison or check" in late.reasons[0]


# ------------------------------------------------------------------------------------------- the routes

@pytest.fixture
def joints_api(empty_runs, monkeypatch):
    """The API behind Cloudflare Access with run records on, and no model until a test scripts one."""
    from anisotropy_api.assistant import TemplateAssistant
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    monkeypatch.setenv(ACCESS_TEAM_DOMAIN_VARIABLE, TEAM)
    monkeypatch.setenv(ACCESS_AUDIENCE_VARIABLE, AUDIENCE)
    with TestClient(app, headers={"X-Anisotropy-Actor": "browser", access.HEADER: token()}) as client:
        app.state.access_verifier = access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for)
        monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
        yield SimpleNamespace(client=client, engine=empty_runs)


def a_joint_plan(client, joint: dict | None = None, ask: str = WHOLE_ASK, **headers):
    asked = client.post(JOINT_PLANS, json={"ask": ask, "joint": held() if joint is None else joint}, headers=headers)
    assert asked.status_code == 200, asked.text
    return asked


@needs_test_database
def test_a_joint_is_planned_approved_and_worked_and_its_answer_reported_by_the_page(joints_api, monkeypatch):
    model = scripted(monkeypatch, GOOD)
    client = joints_api.client
    body = a_joint_plan(client).json()
    contract("joint-plan-proposed.json", body)
    assert (body["state"], body["kind"], body["project"], [s["tool"] for s in body["steps"]]) == ("proposed", "joint", None, ["describe", "answer"])
    assert body["done"] == [body["steps"][0]["line"]] and body["base"] == jp.joint_digest(held())
    assert len(model.asked) == 1 and len(calls(joints_api.engine)) == 1
    assert json.loads(model.asked[0]["messages"][0]["content"])["joint"]["units"] == "mm-MPa"
    assert instructions(model.asked[0]) == jp.SPECIALIST.instructions  # the planner's file (ADR-0185 amendment 5)
    with joints_api.engine.connect() as connection:  # the words its model was given, named on the plan's row (amendment 4)
        named = connection.execute(text("SELECT planner, planner_version, agents FROM agent_plans WHERE id = :id"), {"id": body["id"]}).one()
    assert tuple(named) == tuple(jp.SPECIALIST.record().values()) and named[0] == "joint"

    theirs = {access.HEADER: token(email="other@example.com")}
    assert client.get(f"{JOINT_PLANS}/{body['id']}", headers=theirs).status_code == 404
    assert client.post(f"{JOINT_PLANS}/{body['id']}/steps/2", json={"state": "done"}).status_code == 409, "not approved yet"
    done = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": held(), "base": body["base"]})
    assert done.status_code == 200, done.text
    approved = done.json()
    contract("joint-approve.json", approved)
    assert approved["joint"]["units"] == "US" and approved["joint"]["adherends"]["load_out"]["name"] == "steel strap"
    assert approved["report"] == joint_report(joint_from_dict(approved["joint"]))
    assert approved["plan"]["state"] == "running" and [s["state"] for s in approved["plan"]["steps"]] == ["done", "planned"]
    assert client.post(f"{JOINT_PLANS}/{body['id']}/steps/1", json={"state": "done"}).status_code == 409, "the description is the server's"
    answered = client.post(f"{JOINT_PLANS}/{body['id']}/steps/2", json={"state": "done", "note": "at the joint's start"})
    assert answered.status_code == 200 and answered.json()["state"] == "done"
    again = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": held(), "base": body["base"]})
    assert again.status_code == 409, "approved once"
    record = run_of(joints_api.engine, done.headers[RUN_ID_HEADER])
    assert record.endpoint == f"{JOINT_PLANS}/{{plan_id}}/approve" and "stations" not in json.dumps(record.response)


@needs_test_database
def test_a_check_is_the_pages_to_run_and_report_after_the_approval(joints_api, monkeypatch):
    scripted(monkeypatch, plan(step("check", CHECK_QUOTE, stated=SOLID), step("answer", "the hand answer", question="What does the hand answer leave out?")))
    client = joints_api.client
    body = a_joint_plan(client, ask=CHECK_ASK).json()
    contract("joint-plan-check.json", body)
    assert (body["state"], [s["tool"] for s in body["steps"]]) == ("proposed", ["check", "answer"])
    approved = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": held(), "base": body["base"]}).json()
    contract("joint-approve-check.json", approved)
    assert approved["joint"] == held() and [s["state"] for s in approved["plan"]["steps"]] == ["planned", "planned"], "the check is not the server's"
    running = client.post(f"{JOINT_PLANS}/{body['id']}/steps/1", json={"state": "running"})
    assert running.status_code == 200, running.text
    ended = client.post(f"{JOINT_PLANS}/{body['id']}/steps/1", json={"state": "done", "note": "Under the hand calculation's assumptions the solid agrees with it within 0.1 %."})
    assert ended.status_code == 200 and ended.json()["steps"][0]["state"] == "done"


@needs_test_database
def test_a_formula_needs_no_joint_in_values_and_is_done_at_the_approval(joints_api, monkeypatch):
    raw = plan(step("derive", LETTERS_ASK, stated=LETTERS, question="What is the shear stress along the bond?"))
    client = joints_api.client
    for joint in ({}, held()):
        scripted(monkeypatch, raw)
        body = a_joint_plan(client, ask=LETTERS_ASK, joint=joint).json()
        assert (body["state"], [s["tool"] for s in body["steps"]]) == ("proposed", ["derive"]), body
        done = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": joint, "base": body["base"]})
        assert done.status_code == 200, done.text
        approved = done.json()
        assert approved["joint"] == joint and approved["plan"]["state"] == "done" and (approved["report"] is None) is (joint == {})
        assert approved["plan"]["steps"][0]["change"]["results"] == body["steps"][0]["change"]["results"]
        if not joint:
            contract("joint-formula.json", {"proposed": body, "approved": approved})


@needs_test_database
def test_a_joint_changed_since_its_plan_is_409_and_an_unreadable_one_422(joints_api, monkeypatch):
    model = scripted(monkeypatch, GOOD)
    client = joints_api.client
    body = a_joint_plan(client).json()
    changed = held()
    changed["applied"]["load"] = 175
    stale = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": changed, "base": body["base"]})
    assert stale.status_code == 409 and stale.json()["detail"] == STALE_JOINT
    browsers = held()
    browsers["applied"]["load"] = 150.0  # the browser's 150.0 is the plan's 150
    assert client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": browsers, "base": body["base"]}).status_code == 200
    unread = held()
    unread["steps"][0]["length"] = -1
    refused = client.post(JOINT_PLANS, json={"ask": WHOLE_ASK, "joint": unread})
    assert refused.status_code == 422 and len(model.asked) == 1 and RUN_ID_HEADER in refused.headers
    huge = held()
    huge["notes"] = "x" * 200_001  # refused by its size before it is digested, on approval as on asking
    assert client.post(JOINT_PLANS, json={"ask": WHOLE_ASK, "joint": huge}).status_code == 422
    assert client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": huge, "base": body["base"]}).status_code == 422
    assert client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": {}, "base": body["base"]}).status_code == 409, "not the joint it was planned on"


@needs_test_database
def test_a_joint_is_stated_from_nothing_and_a_value_left_out_twice_is_a_question(joints_api, monkeypatch):
    client = joints_api.client
    lacking = plan(step("describe", GOOD["steps"][0]["quote"], stated=[e for e in WHOLE if e["path"] != "adhesives.1.thickness"], whole=True), GOOD["steps"][1])
    model = scripted(monkeypatch, lacking, lacking)
    asked = a_joint_plan(client, joint={}).json()
    assert (asked["state"], asked["question"], asked["steps"]) == ("question", "What is the adhesive's thickness?", [])
    assert len(model.asked) == 2, "the model is asked once more: the sentence may write it"
    scripted(monkeypatch, GOOD)
    body = a_joint_plan(client, joint={}).json()
    contract("joint-plan-first.json", body)
    done = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": {}, "base": body["base"]})
    assert done.status_code == 200, done.text
    assert done.json()["joint"]["units"] == "US" and done.json()["report"] == joint_report(joint_from_dict(done.json()["joint"]))


TALK_ASK = ("An aluminium strap is bonded to an aluminium plate over an overlap of 40 mm. Both are 3 mm thick, E = 70 GPa. The adhesive has a shear modulus of "
            "800 MPa and yields at 35 MPa in shear. The load is 300 N/mm. What is the largest shear stress?")
TALK = [said("units", "mm-MPa"), said("adherends.load_out.name", "aluminium strap"), said("adherends.load_in.name", "aluminium plate"),
        said("adherends.load_in.modulus", "70", "GPa"), said("adherends.load_out.modulus", "70", "GPa"), said("steps.count", "an"),
        said("steps.1.length", "40", "mm"), said("steps.1.load_in_thickness", "3", "mm"), said("steps.1.load_out_thickness", "3", "mm"),
        said("adhesives.1.shear_modulus", "800", "MPa"), said("adhesives.1.shear_strength", "35", "MPa"), said("applied.load", "300", "N/mm")]


@needs_test_database
def test_a_conversation_asks_for_what_is_missing_then_answers_changes_explains_and_checks(joints_api, monkeypatch):
    """The conversation's contract with the page (amendment 31): a joint stated from nothing with a value left out, the value given, a
    change, a why, and the check, each planned on the joint the last one left."""
    client = joints_api.client
    quote, why = "An aluminium strap is bonded to an aluminium plate over an overlap of 40 mm", "Why is the shear stress highest at the ends of the bond?"
    across = "Which overlap is better, 20, 30 or 60 mm?"
    peak = step("answer", "What is the largest shear stress?", question="What is the largest shear stress?", form="number")
    whole = f"{TALK_ASK}. 0.2 mm"  # as the page joins an answer to the sentence it completes
    turns = [
        ("question", TALK_ASK, [plan(step("describe", quote, stated=TALK, whole=True), peak)] * 2),
        ("stated", whole, [plan(step("describe", quote, stated=[*TALK, said("adhesives.1.thickness", "0.2", "mm")], whole=True), peak)]),
        ("changed", "make the overlap 50 mm", [plan(step("describe", "make the overlap 50 mm", stated=[said("steps.1.length", "50", "mm")]))]),
        ("why", why, [plan(step("answer", why, question=why, form="explanation"))]),
        ("compared", across, [plan(step("compare", across, stated=length_of("all", "20", "30", "60"), question="Which overlap is better?"))]),
    ]
    joint: dict = {}
    talk = {}
    for name, ask, replies in turns:
        scripted(monkeypatch, *replies)
        body = a_joint_plan(client, joint=joint, ask=ask).json()
        if name == "question":
            assert (body["state"], body["question"]) == ("question", "What is the adhesive's thickness?")
            talk[name] = {"plan": body}
            continue
        assert body["state"] == "proposed", body["reason"]
        done = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": joint, "base": body["base"]})
        assert done.status_code == 200, done.text
        talk[name] = {"plan": body, "approved": done.json()}
        joint = done.json()["joint"]
        assert done.json()["report"] == joint_report(joint_from_dict(joint)), "every number is the engine's own"
    assert talk["changed"]["approved"]["joint"]["steps"] == [{"length": 50, "load_in_thickness": 3, "load_out_thickness": 3}]
    assert talk["why"]["plan"]["steps"][0]["change"] == {"asks": "peak", "form": "explanation"}
    # a comparison is the page's own run on the joint the plan left; with no value named it needs no plan (amendment 32)
    change = talk["compared"]["plan"]["steps"][0]["change"]
    for name, on, ask in (("compared", joint, {key: change[key] for key in ("path", "values", "between")}), ("about", talk["stated"]["approved"]["joint"], {"path": "steps.all.length"})):
        found = client.post("/v1/joints/compare", json={"joint": on, **ask})
        assert found.status_code == 200, found.text
        talk.setdefault(name, {})["comparison"] = {**found.json(), "run_id": None}
    assert [row["value"] for row in talk["compared"]["comparison"]["comparison"]["rows"]] == [20, 30, 50, 60]
    contract("joint-talk.json", talk)


DRAWN_ASK = ("Double lap joint pulled at 600 N/mm. Inner plate 6 mm, outer plates 3 mm each, all aluminium, E = 70 GPa. Overlap 40 mm. Adhesive 0.2 mm thick, "
             "G = 800 MPa, yields at 35 MPa in shear. What is the peak shear in the bond, and does it yield?")
DRAWN = [said("middle", "load_in"), said("adherends.load_in.name", "Inner plate"), said("adherends.load_out.name", "outer plates"), said("adherends.load_in.modulus", "70", "GPa"),
         said("adherends.load_out.modulus", "70", "GPa"), said("steps.1.length", "40", "mm"), said("steps.1.load_in_thickness", "6", "mm"), said("steps.1.load_out_thickness", "3", "mm"),
         said("adhesives.1.thickness", "0.2", "mm"), said("adhesives.1.shear_modulus", "800", "MPa"), said("adhesives.1.shear_strength", "35", "MPa"), said("applied.load", "600", "N/mm")]


@needs_test_database
def test_a_double_lap_told_whole_is_worked_then_checked_then_changed(joints_api, monkeypatch):
    """A double lap's conversation (amendment 34): stated in one message as it is drawn, its loads the whole joint's; its 3D check planned;
    and its overlap changed. The answers the page's own tests play."""
    client = joints_api.client
    peak, check, longer = "What is the peak shear in the bond, and does it yield?", "25 mm wide, Poisson's ratio 0.33 for the plates and 0.35 for the adhesive", "make the overlap 50 mm"
    turns = [
        ("stated", DRAWN_ASK, plan(step("describe", DRAWN_ASK.split(" What")[0], stated=DRAWN, whole=True), step("answer", peak, question=peak, form="number"))),
        ("check", f"Check the hand answer with a 3D solid model: {check}", plan(step("check", check, stated=[said("solid.width", "25", "mm"), said("solid.poisson_load_in", "0.33"),
                                                                                  said("solid.poisson_load_out", "0.33"), said("solid.poisson_adhesive", "0.35")]))),
        ("longer", longer, plan(step("describe", longer, stated=[said("steps.1.length", "50", "mm")]))),
    ]
    joint, talk = {}, {}
    for name, ask, reply in turns:
        scripted(monkeypatch, reply)
        body = a_joint_plan(client, joint=joint, ask=ask).json()
        assert body["state"] == "proposed", body["reason"]
        done = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": joint, "base": body["base"]})
        assert done.status_code == 200, done.text
        talk[name] = {"plan": body, "approved": done.json()}
        joint = done.json()["joint"]
        assert joint["middle"] == "load_in" and done.json()["report"] == joint_report(joint_from_dict(joint))
    report = talk["stated"]["approved"]["report"]
    assert (report["bonds"], report["load_each"]) == (2, 300)
    assert round(report["adhesives"][0]["at_load"]["peak_shear"]["value"], 1) == 29.3 and round(report["adhesives"][0]["elastic_limit_load"]) == 717
    assert joint["steps"] == [{"length": 50, "load_in_thickness": 6, "load_out_thickness": 3}]
    contract("joint-double.json", talk)


THREE_ASK = ("A titanium plate, 110 GPa, meets a carbon laminate, 65 GPa, in three steps of 12 mm each. The plate is 4, 2.5 and 1 mm thick in steps 1 to 3, and the laminate 1, 2.5 and 4 mm. The film is 0.15 mm "
             "thick, G = 600 MPa, with a shear strength of 38 MPa and a plastic shear strain of 0.4. Give the loads where the steps meet with the equations they come from, and the load that brings the film to its "
             "elastic strain and 25% of its plastic one.")
THREE = [said("adherends.load_in.name", "titanium plate"), said("adherends.load_out.name", "carbon laminate"), said("adherends.load_in.modulus", "110", "GPa"), said("adherends.load_out.modulus", "65", "GPa"),
         said("steps.count", "three"), said("steps.all.length", "12", "mm"), *(said(f"steps.{k}.load_in_thickness", t, "mm") for k, t in enumerate(("4", "2.5", "1"), start=1)),
         *(said(f"steps.{k}.load_out_thickness", t, "mm") for k, t in enumerate(("1", "2.5", "4"), start=1)), said("adhesives.1.name", "film"), said("adhesives.1.thickness", "0.15", "mm"),
         said("adhesives.1.shear_modulus", "600", "MPa"), said("adhesives.1.shear_strength", "38", "MPa"), said("adhesives.1.plastic_strain", "0.4"), said("adhesives.1.design_share", "25", "%")]


@needs_test_database
def test_two_joints_a_joint_in_steps_and_one_in_letters_as_the_page_shows_them(joints_api, monkeypatch):
    """ADR-0238: two joints in one message, worked side by side and over a range; a joint of three steps with its equations and the load at a strain; and
    a joint of four steps in letters. The answers the page's own tests play."""
    client, talk = joints_api.client, {}
    equations, design = "Give the loads where the steps meet with the equations they come from", "the load that brings the film to its elastic strain and 25% of its plastic one"
    letters = [said(entry["path"], entry["value"], entry["unit"]) for entry in STEPPED]
    turns = [
        ("cases", CASES_ASK, plan(step("describe", CASES_STATE, stated=CASES_LAP, whole=True), step("cases", EACH, question=EACH, asks="limit", cases=CASES),
                                  step("cases", RANGE, question="How does each change with the paste's thickness?", asks="limit", cases=CASES,
                                       stated=[said("adhesives.1.thickness", "0.05", "mm"), said("adhesives.1.thickness", "1", "mm")]))),
        ("steps", THREE_ASK, plan(step("describe", THREE_ASK.split(" Give")[0], stated=THREE, whole=True), step("answer", equations, question="What are the loads where the steps meet, and the equations they come from?", asks="equations"),
                                  step("answer", design, question=f"What is {design}?", asks="design"))),
        ("letters", STEPPED_ASK, plan(step("derive", STEPPED_ASK, stated=letters, question="What are the equations of the loads where the steps meet?"))),
    ]
    for name, ask, reply in turns:
        scripted(monkeypatch, reply)
        body = a_joint_plan(client, joint={}, ask=ask).json()
        assert body["state"] == "proposed", body["reason"]
        done = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": {}, "base": body["base"]})
        assert done.status_code == 200, done.text
        talk[name] = {"plan": body, "approved": done.json()}
    joint = talk["cases"]["approved"]["joint"]
    talk["cases"]["found"] = []
    for made in talk["cases"]["plan"]["steps"][1:]:
        worked = client.post("/v1/joints/cases", json={"joint": joint, "cases": made["change"]["cases"], "against": made["change"]["against"]})
        assert worked.status_code == 200, worked.text
        talk["cases"]["found"].append({**worked.json(), "run_id": None})
    each, over = (one["found"] for one in talk["cases"]["found"])
    assert [case["name"] for case in each["cases"]] == ["Joint P", "Joint Q"] and each["against"] is None and over["against"]["name"] == "adhesive thickness"
    film = talk["steps"]["approved"]["report"]["adhesives"][0]
    assert film["elastic_limit_load"] < film["design"]["load"] < film["failure_load"] and round(film["design"]["share"], 9) == 0.25 and len(film["equations"]["rows"]) == 2
    contract("joint-cases.json", talk)


STRIP_ASK = ("A 2.5 mm aluminium panel, 72 GPa, runs on unbroken under a bonded reinforcing strip of the same metal, 1.6 mm thick and 90 mm long. The paste is 0.2 mm thick, "
             "G 900 MPa. The panel carries 220 N/mm. How much of that goes into the strip?")
STRIP = [said("units", "mm-MPa"), said("doubler", "load_out"), said("adherends.load_in.name", "aluminium panel"), said("adherends.load_out.name", "reinforcing strip"),
         said("adherends.load_in.modulus", "72", "GPa"), said("adherends.load_out.modulus", "72", "GPa"), said("steps.1.length", "90", "mm"),
         said("steps.1.load_in_thickness", "2.5", "mm"), said("steps.1.load_out_thickness", "1.6", "mm"), said("adhesives.1.thickness", "0.2", "mm"),
         said("adhesives.1.shear_modulus", "900", "MPa"), said("applied.load", "220", "N/mm")]


@needs_test_database
def test_a_doubler_told_in_a_conversation_is_answered_with_the_share_it_takes(joints_api, monkeypatch):
    """A doubler's conversation (amendment 40): the panel runs on past both ends of the strip. The answers the page's own tests play."""
    asked = "How much of that goes into the strip?"
    scripted(monkeypatch, plan(step("describe", STRIP_ASK.split(" How")[0], stated=STRIP, whole=True), step("answer", asked, question=asked, asks="steps")))
    body = a_joint_plan(joints_api.client, joint={}, ask=STRIP_ASK).json()
    assert body["state"] == "proposed", body["reason"]
    done = joints_api.client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": {}, "base": body["base"]})
    assert done.status_code == 200, done.text
    joint = done.json()["joint"]
    assert joint["doubler"] == "load_out" and done.json()["report"] == joint_report(joint_from_dict(joint))
    assert done.json()["report"]["adhesives"][0]["at_load"]["doubler_load"]["load"] == pytest.approx(220 * 1.6 / 4.1, rel=1e-3)
    contract("joint-doubler.json", {"stated": {"plan": body, "approved": done.json()}})


@needs_test_database
def test_with_no_model_a_joint_plan_is_unavailable_and_a_joints_plan_has_no_project(joints_api):
    body = a_joint_plan(joints_api.client).json()
    assert (body["state"], body["kind"], body["writer"]) == ("unavailable", "joint", "template")
    with joints_api.engine.begin() as connection:
        rows = connection.execute(text("SELECT kind, project_id FROM agent_plans")).all()
    assert [tuple(row) for row in rows] == [("joint", None)]
    assert joints_api.client.get(f"/v1/workspace/repair-plans/{body['id']}").status_code == 404, "a joint's plan is read at its own route"
    assert joints_api.client.get(f"{JOINT_PLANS}/{uuid.uuid4()}").status_code == 404


def test_a_name_is_the_words_before_the_clause_that_describes_it():
    # amendment 11: a model quoting "Adhesive A is a film" as the name made every answer read "Adhesive A is a film has the highest ..."
    sentence = "Adhesive A is a film: bondline 0.3 mm. The strap, a titanium fitting, is 200 GPa. Use Epoxy Film (cured) too."
    entries = [{"path": "adhesives.1.name", "value": "Adhesive A is a film"}, {"path": "adherends.load_out.name", "value": "The strap, a titanium fitting"},
               {"path": "adhesives.2.name", "value": "Epoxy Film (cured)"}, {"path": "adherends.load_in.name", "value": "titanium fitting"}]
    out, reasons = jp._stated(entries, sentence)
    assert not reasons
    assert [entry["value"] for entry in out] == ["Adhesive A", "The strap", "Epoxy Film", "titanium fitting"]
    assert jp._name_only("is a paste") == "is a paste"  # nothing before the clause: left as written


def test_a_step_given_by_half_its_length_is_stated_so_and_the_engine_doubles_it():
    ask = "make step 1 of length 2c with c = 8 mm"
    out = checked(plan(step("describe", ask, stated=[said("steps.1.half_length", "8", "mm")])), ask)
    assert out.ok and "step 1: half length 8 mm, so 16 mm long" in out.steps[0]["line"], out.reasons
    doubled = checked(plan(step("describe", ask, stated=[said("steps.1.length", "16", "mm")])), ask)
    assert not doubled.ok and "16 is not a number the sentence writes" in doubled.reasons[0]
    assert "steps.<n>.half_length" in {p["path"] for p in jp.joint_view(ask, held())["paths"]}


def test_a_plate_twice_a_thickness_the_sentence_writes_is_stated_by_that_thickness_and_the_engine_doubles_it():
    # ADR-0238: "2t thick, t = 1.8 mm" states 1.8, and 3.6 is a number nobody wrote
    ask = "make the load-in adherend 2t thick with t = 1.8 mm"
    out = checked(plan(step("describe", ask, stated=[said("steps.all.load_in_half_thickness", "1.8", "mm")])), ask)
    assert out.ok and "every step: load-in twice 1.8 mm, so 3.6 mm" in out.steps[0]["line"], out.reasons or out.steps[0]["line"]
    doubled = checked(plan(step("describe", ask, stated=[said("steps.all.load_in_thickness", "3.6", "mm")])), ask)
    assert not doubled.ok and "3.6 is not a number the sentence writes" in doubled.reasons[0]


def test_steps_given_by_positions_are_stated_as_written_and_the_engine_works_the_lengths_out():
    # amendment 12 (test values only): a joint dimensioned from the load-out adherend's full-load end, its steps as ranges; and one
    # whose steps are given by where each finishes. No length here is a number the sentence writes, and none is asked for.
    ask = ("A strap of 70 GPa is bonded into a fitting of 200 GPa over two steps, x measured from the fitting's root. From x = 0 to 9 mm: "
           "fitting 3 mm, strap 1 mm. From x = 9 to 23 mm: fitting 1 mm, strap 3 mm. Adhesive 0.2 mm thick, 1000 MPa in shear. Load 80 N/mm.")
    stated = [said("axis.from", "load_out", ""), said("adherends.load_in.modulus", "70", "GPa"), said("adherends.load_out.modulus", "200", "GPa"),
              said("steps.count", "two", ""),
              said("steps.2.from", "0", ""), said("steps.2.to", "9", "mm"), said("steps.2.load_out_thickness", "3", "mm"), said("steps.2.load_in_thickness", "1", "mm"),
              said("steps.1.from", "9", ""), said("steps.1.to", "23", "mm"), said("steps.1.load_out_thickness", "1", "mm"), said("steps.1.load_in_thickness", "3", "mm"),
              said("adhesives.count", "1", ""), said("adhesives.1.thickness", "0.2", "mm"), said("adhesives.1.shear_modulus", "1000", "MPa"),
              said("applied.load", "80", "N/mm")]
    out = checked(plan(step("describe", ask, whole=True, stated=stated)), ask)
    assert out.ok, out.reasons
    table = jp.described(held(), [{**out.steps[0], "state": "planned"}])
    assert [row["length"] for row in table["steps"]] == [14, 9] and table["axis"] == {"from": "load_out"}
    assert "step 1: from 9 mm, to 23 mm, so 14 mm long" in out.steps[0]["line"] and "positions measured from the load-out end" in out.steps[0]["line"]
    assert jp._held(table)["positions"] == {"measured_from": "load_out"}
    # a length worked out by the model is still not a number the sentence writes
    worked = [entry for entry in stated if ".from" not in entry["path"] and ".to" not in entry["path"]] + [said("steps.1.length", "14", "mm"), said("steps.2.length", "9", "mm")]
    refused = checked(plan(step("describe", ask, whole=True, stated=worked)), ask)
    assert not refused.ok and any("14 is not a number the sentence writes" in reason for reason in refused.reasons)
    assert not checked(plan(step("describe", ask, whole=True, stated=[said("axis.from", "the root", "")] + stated[1:])), ask).ok

    ends = "Make the two steps finish at 5 and 12 mm from the start."
    out = checked(plan(step("describe", ends, whole=False, stated=[said("steps.1.to", "5", ""), said("steps.2.to", "12", "mm")])), ends)
    assert out.ok, out.reasons
    assert [row["length"] for row in jp.described(held(), [{**out.steps[0], "state": "planned"}])["steps"]] == [5, 7]


def test_the_units_asked_for_an_answer_that_is_in_them_are_not_said_to_be_left_out():
    """ADR-0184 amendment 26: "give the stresses in MPa" is met by an answer in MPa; a unit the answer is not in, or an ask with more
    in it, is still said."""
    ask = "Where is the shear stress highest? Report the stresses in MPa and the loads in N/mm."
    units, answer = "Report the stresses in MPa and the loads in N/mm.", step("answer", "Where is the shear stress highest?",
                                                                              question="Where is the shear stress highest?", asks="peak")
    out = checked(plan(answer, unread=[{"quote": units, "reason": "not_offered"}]), ask)
    assert out.ok and out.unread == []
    for left in ("Report the stresses in ksi.", "Report the stress at 3 mm in MPa.", "Report the failure load in N/mm.", "Report the stresses."):
        out = checked(plan(answer, unread=[{"quote": left, "reason": "not_offered"}]), f"Where is the shear stress highest? {left}")
        assert out.ok and [u["quote"] for u in out.unread] == [left], left


def test_a_repair_with_its_parts_strengths_is_stated_and_asked_what_breaks_first():
    """ADR-0184 amendment 28: each adherend's strength goes on the joint as written, and the question is the joint's failure, not its adhesive's."""
    ask = ("The panel breaks at 62 ksi in tension and the patch at 48 ksi. At what load does the repair fail, and which part goes first?")
    strengths = lambda unit: [said("adherends.load_in.tension_strength", "62", unit), said("adherends.load_out.tension_strength", "48", "ksi")]  # noqa: E731
    question = "At what load does the repair fail, and which part goes first?"
    out = checked(plan(step("describe", "The panel breaks at 62 ksi in tension and the patch at 48 ksi", stated=strengths("ksi")), step("answer", question, question=question, asks="breaks")), ask)
    assert out.ok, out.reasons
    assert out.steps[1]["change"] == {"asks": "breaks", "form": "number"} and "(read as: the load the joint is expected to fail at, and what breaks first)" in out.steps[1]["line"]
    assert not checked(plan(step("describe", "The panel breaks at 62 ksi in tension and the patch at 48 ksi", stated=strengths("MPa"))), ask).ok


PLIED_ASK = ("The patch is a [0/45/-45/90]s laminate of 0.125 mm plies: E1 = 140 GPa, E2 = 9 GPa, G12 = 5 GPa, nu12 = 0.3, with ply strengths Xt = 1800 MPa, "
             "Xc = 1200 MPa, Yt = 50 MPa, Yc = 180 MPa and S = 80 MPa. The plies next to the adhesive end first from step to step. Check the plies by Tsai-Hill. "
             "Which ply fails first?")


def plied(**other) -> list[dict]:
    values = {"layup": ("[0/45/-45/90]s", ""), "ply_thickness": ("0.125", "mm"), "E1": ("140", "GPa"), "E2": ("9", "GPa"), "G12": ("5", "GPa"), "nu12": ("0.3", ""),
              "F1t": ("1800", "MPa"), "F1c": ("1200", "MPa"), "F2t": ("50", "MPa"), "F2c": ("180", "MPa"), "F6": ("80", "MPa"), "plies_dropped_at": ("bond", ""), **other}
    return [said(f"adherends.load_out.{key}", *value) for key, value in values.items() if value] + [said("check.criterion", "tsai_hill")] \
        + [said("steps.1.load_out_plies", "4"), said("steps.2.load_out_plies", "8")]


def plied_plan(ask: str = PLIED_ASK, stated: list[dict] | None = None):
    ask = ask + " It has 4 plies in step 1 and 8 plies in step 2."
    return checked(plan(step("describe", "The patch is a", stated=plied() if stated is None else stated),
                        step("answer", "Which ply fails first?", question="Which ply fails first?", asks="breaks")), ask)


def test_an_adherend_is_stated_by_its_plies_and_asked_which_fails_first():
    """Amendment 29: the layup copied and read by the engine, the ply's values with their units, and no modulus worked out by the model."""
    out = plied_plan()
    assert out.ok, out.reasons
    table = describe_joint(held(), out.steps[0]["change"]["stated"], False)
    patch = table["adherends"]["load_out"]
    assert patch["layup"] == "[0/45/-45/90]s" and patch["E1"] == 140000 and patch["nu12"] == 0.3 and "modulus" not in patch
    assert table["check"] == {"criterion": "tsai_hill"} and [s["load_out_thickness"] for s in table["steps"]] == [0.5, 1.0]
    rows = joint_report(joint_from_dict(table))["adhesives"][0]["breaks"]["adherends"]
    assert rows["load_out"]["ply"]["of"] == 4 or rows["load_out"]["ply"]["of"] == 8


@pytest.mark.parametrize("change, reason", [
    ({"layup": ("[0/45/-45/90]", "")}, "is not a layup the sentence writes"),  # its s left out: half the laminate
    ({"layup": ("[0/90]s", "")}, "is not a layup the sentence writes"),
    ({"layup": ("quasi-isotropic", "")}, "is not a layup that can be read"),
    ({"layup": ("0", "")}, "is not a layup the sentence writes"),
    ({"E1": ("140000", "MPa")}, "140000"),
    ({"nu12": ("0.3", "MPa")}, "takes no unit"),
    ({"plies_dropped_at": ("top", "")}, "is one of bond, outside"),
])
def test_a_ply_value_that_is_not_the_sentences_is_refused(change, reason):
    out = plied_plan(stated=plied(**change))
    assert not out.ok and any(reason in r for r in out.reasons), out.reasons


def test_what_the_sentence_does_not_say_of_its_plies_is_not_stated():
    silent = PLIED_ASK.replace("The plies next to the adhesive end first from step to step. ", "")
    assert any("on which side the plies end" in r for r in plied_plan(silent).reasons)
    unnamed = PLIED_ASK.replace(" Check the plies by Tsai-Hill.", "")
    assert any("does not name tsai_hill" in r for r in plied_plan(unnamed).reasons)


@pytest.mark.parametrize("words, value, kept", [
    ("[0/45/-45/90] symmetric", "[0/45/-45/90]s", True), ("[0/45/-45/90] symmetric", "[0/45/-45/90]", False),
    ("0/45/-45/90", "0/45/-45/90", True), ("0/45/-45/90", "[0/45/-45/90]s", False), ("[0/±45/90]2s", "[0/45/-45/90]2s", True),
    ("[0 / 90]4", "[0/90]4", True), ("[0/90]4", "[0/90]2", False), ("8 plies, all at 0 degrees", "0", True), ("8 plies at 45°", "45", True),
    ("8 plies at 0° and 90°", "0", False), ("a unidirectional laminate", "0", True), ("a unidirectional laminate", "90", False), ("a ply cured at 90 deg F", "90", False)])
def test_a_layup_is_the_sentences_ply_for_ply(words, value, kept):
    assert (jp.layup_written(value, f"The patch is {words}, bonded on.", "adherends.load_out.layup") is None) is kept


def test_a_joint_of_plies_is_shown_with_its_layup_and_no_material_name():
    joint = held()
    joint["adherends"]["load_out"] = {"name": "secret", "layup": "0", "library": "ply-id", "dataset": "d", "ply_thickness": 0.2, "nu12": 0.3}
    row = jp.joint_view("which ply fails first?", joint)["joint"]["adherends"]["load_out"]
    assert row["layup"] == "0" and row["ply_from_the_library"] is True and row["ply_thickness"] == "0.2 mm" and row["nu12"] == 0.3 and "ply-id" not in str(row)


def test_a_ply_only_named_is_asked_for_and_the_page_says_where_its_library_is():
    """The model asks and says nothing after its question, which would be refused; the server says before it where the page has the ply."""
    ask = "Swap the right laminate for [0/90]4 made of T800 prepreg and tell me which ply cracks first."
    out = checked(plan(question="What are the T800 ply's thickness, E1, E2, G12 and nu12?"), ask)
    assert out.ok and out.question == f"{jp.PLY_ON_THE_PAGE} What are the T800 ply's thickness, E1, E2, G12 and nu12?"
    assert checked(plan(question="Which laminate is meant?"), ask).question == "Which laminate is meant?"
    adherends = "What are E1, t1, E2 and t2 of the two adherends?"  # no ply's: the library's plies are no help here
    assert checked(plan(question=adherends), "Two adherends of E1 and E2 are bonded. What is the shear stress?").question == adherends
    assert "nothing after it" in jp.SPECIALIST.instructions


POWER_ASK = ("A 0.030 in 7075-T6 skin has a doubler bonded to it over 4 in, with E = 10^7 psi for both. The doubler is 0.020 in thick. The adhesive is 0.005 in thick, "
             "G = 6.0 x 10^4 psi, its shear strength is 6000 psi. What load does the bond stay elastic to?")


def powered(modulus: str = "10^7", overlap: str = "4"):
    stated = [said("units", "psi"), said("adherends.load_in.modulus", modulus, "psi"), said("adherends.load_out.modulus", modulus, "psi"), said("steps.1.length", overlap, "in"),
              said("steps.1.load_in_thickness", "0.030", "in"), said("steps.1.load_out_thickness", "0.020", "in"), said("adhesives.1.thickness", "0.005", "in"),
              said("adhesives.1.shear_modulus", "6.0 x 10^4", "psi"), said("adhesives.1.shear_strength", "6000", "psi"), said("doubler", "load_out")]
    ask = "What load does the bond stay elastic to?"
    return checked(plan(step("describe", "A 0.030 in 7075-T6 skin has a doubler bonded to it over 4 in", stated=stated, whole=True), step("answer", ask, question=ask, asks="limit")),
                   POWER_ASK, joint={})


def test_a_power_of_ten_on_its_own_is_one_number():
    """"E = 10^7 psi" names no number before the power: it is still one value, as "6.0 x 10^4 psi" is."""
    out = powered()
    assert out.ok, out.reasons
    table = describe_joint({}, out.steps[0]["change"]["stated"], True)
    assert {side["modulus"] for side in table["adherends"].values()} == {1e7} and table["adhesives"][0]["shear_modulus"] == 60000
    assert "10^7 psi" in " ".join(described_words(table, out.steps[0]["change"]["stated"])) and "e+" not in json.dumps(described_words(table, out.steps[0]["change"]["stated"]))


def test_a_description_refused_for_one_value_says_which_and_never_asks_for_every_value():
    """With no joint stated yet, a description that states the joint with one value misread is not a joint left unstated: the engineer gave
    every value, so the reason is the one value's and nothing is asked."""
    out = powered(overlap="4.5")
    assert not out.ok and out.asking is None
    assert out.reasons == ["step 1: 4.5 is not a number the sentence writes; a value is copied as written and the tools convert it"]


OVERLAP_ASK = ("Two steel plates, 200 GPa and 2.5 mm thick each, are bonded over a 30 mm overlap. The adhesive is 0.15 mm thick with a shear modulus of 1.1 GPa and it yields at "
               "32 MPa in shear. The pull is 260 N/mm. What is the largest shear stress in the bond?")


def every_row(ask: str, *more: dict, step_row: str = "all"):
    stated = [said("units", "mm-MPa"), said("adherends.load_in.modulus", "200", "GPa"), said("adherends.load_out.modulus", "200", "GPa"), said(f"steps.{step_row}.length", "30", "mm"),
              said(f"steps.{step_row}.load_in_thickness", "2.5", "mm"), said(f"steps.{step_row}.load_out_thickness", "2.5", "mm"), said("adhesives.all.thickness", "0.15", "mm"),
              said("adhesives.all.shear_modulus", "1.1", "GPa"), said("adhesives.all.shear_strength", "32", "MPa"), said("applied.load", "260", "N/mm"), *more]
    last = "What is the largest shear stress in the bond?"
    return checked(plan(step("describe", ask.split(".")[0], stated=stated, whole=True), step("answer", last, question=last)), ask, joint={})


def test_a_joint_of_one_overlap_written_as_every_step_is_that_overlap_and_its_adhesive():
    """With no step or adhesive there yet, "all" was nothing, and the engineer was asked for every value the sentence gives."""
    out = every_row(OVERLAP_ASK)
    assert out.ok, out.reasons
    table = describe_joint({}, out.steps[0]["change"]["stated"], True)
    assert table == describe_joint({}, every_row(OVERLAP_ASK, step_row="1").steps[0]["change"]["stated"], True)
    assert table["steps"] == [{"length": 30, "load_in_thickness": 2.5, "load_out_thickness": 2.5}] and len(table["adhesives"]) == 1


def test_a_stepped_joint_that_does_not_say_how_many_steps_it_has_is_asked_that_alone():
    ask = OVERLAP_ASK.replace("bonded over a 30 mm overlap", "bonded in steps of 30 mm")
    out = every_row(ask)
    assert not out.ok and out.asking == "What is the number of steps?"
    counted = every_row(ask.replace("in steps", "in 3 steps"), said("steps.count", "3"))
    assert counted.ok, counted.reasons
    assert len(describe_joint({}, counted.steps[0]["change"]["stated"], True)["steps"]) == 3


# ------------------------------------------------------------------------------------------- what can be answered is, and the rest is named (ADR-0144 amendment 36)

PARTS_ASK = ("A single-step lap: two steel plates, 200 GPa and 2.5 mm thick each, are bonded over 30 mm. The adhesive is 0.15 mm thick with a shear modulus of 1.1 GPa and it yields at "
             "32 MPa in shear. The pull is 260 N/mm. (a) What is the largest shear stress in the bond? (b) Apply 40 N/mm of bending at the edge and find the new peel. "
             "(c) Analyze the plates' own bending for a pull of 410 N/mm")
LAP = [said("units", "mm-MPa"), said("steps.count", "1"), said("adhesives.count", "1"), said("adherends.load_in.modulus", "200", "GPa"), said("adherends.load_out.modulus", "200", "GPa"),
       said("steps.1.length", "30", "mm"), said("steps.1.load_in_thickness", "2.5", "mm"), said("steps.1.load_out_thickness", "2.5", "mm"), said("adhesives.1.thickness", "0.15", "mm"),
       said("adhesives.1.shear_modulus", "1.1", "GPa"), said("adhesives.1.shear_strength", "32", "MPa"), said("applied.load", "260", "N/mm")]
STATED = step("describe", PARTS_ASK.split(" (a)")[0], stated=LAP, whole=True)
PEAK_ASKED = step("answer", "What is the largest shear stress in the bond?", question="What is the largest shear stress in the bond?")


def planned(monkeypatch, *replies: dict, ask: str = PARTS_ASK, joint: dict | None = None):
    given = iter(replies)
    assistant = SimpleNamespace(plan=lambda view, schema, system=None: SimpleNamespace(raw=next(given), reason=None, writer="anthropic", model="scripted", usage=None))
    monkeypatch.setattr("anisotropy_api.planner._billed", lambda calls, reading: reading)
    return jp.make_joint_plan(assistant, ask, joint or {}, [])


def test_a_part_no_step_plans_is_named_and_the_parts_before_it_are_answered(monkeypatch):
    raw = plan(STATED, PEAK_ASKED)
    first = jp.check_joint_plan(raw, PARTS_ASK, {})
    assert not first.ok and "leaves out words that ask for a step" in first.reasons[0], "asked once more first"
    made = planned(monkeypatch, raw, raw)
    assert made.state == "proposed" and [s["tool"] for s in made.steps] == ["describe", "answer"]
    assert [u["quote"] for u in made.unread if u["reason"] == "not_planned"] == ["Apply 40 N/mm of bending at the edge", "find the new peel", "Analyze the plates' own bending for a pull of 410 N/mm"]


def test_what_sets_the_joint_up_before_anything_is_asked_is_never_left_out(monkeypatch):
    ask = PARTS_ASK.split(" (b)")[0].replace("The pull is 260 N/mm.", "The pull is 260 N/mm. Apply 40 N/mm of shear too.")
    raw = plan(step("describe", ask.split(" The pull")[0], stated=LAP, whole=True), PEAK_ASKED)
    made = planned(monkeypatch, raw, raw, ask=ask)
    assert made.state == "refused" and "Apply 40 N/mm of shear too" in made.reason


@pytest.mark.parametrize("wrong", [
    step("answer", "find the new peel", question="Will it say the peel is fine at 77 MPa?"),
    step("compare", "find the new peel", question="What is the peel at 55 N/mm?"),
    step("check", "find the new peel", stated=[said("solid.width", "25", "mm")])])
def test_one_step_that_cannot_stand_costs_no_other_its_answer(monkeypatch, wrong):
    raw = plan(STATED, PEAK_ASKED, wrong)
    made = planned(monkeypatch, raw, raw)
    assert made.state == "proposed" and [s["tool"] for s in made.steps] == ["describe", "answer"]
    assert "find the new peel" in [u["quote"] for u in made.unread]
    alone = planned(monkeypatch, plan(wrong), plan(wrong), joint=held())
    assert alone.state != "proposed", "a plan with nothing left to answer is none"


def test_a_long_question_back_is_asked_once_the_planner_has_had_its_second_try(monkeypatch):
    long = "What are the overlap's length, the adhesive's thickness, its shear modulus and its shear strength, " * 2 + "and the load on the joint?"
    assert 200 < len(long) < 500
    assert not checked(plan(question=long)).ok
    made = planned(monkeypatch, plan(question=long), plan(question=long))
    assert made.state == "question" and made.question == long
    assert planned(monkeypatch, plan(question=long * 3), plan(question=long * 3)).state == "refused"


def test_one_step_and_one_adhesive_are_counts_the_sentence_need_not_write():
    out = jp.check_joint_plan(plan(STATED, PEAK_ASKED), PARTS_ASK.split(" (b)")[0], {})
    assert out.ok, out.reasons
    ask = PARTS_ASK.split(" (b)")[0].replace("A single-step lap:", "A lap in steps:")
    many = jp.check_joint_plan(plan(step("describe", ask.split(" (a)")[0], stated=LAP, whole=True), PEAK_ASKED), ask, {})
    assert many.reasons == ["step 1: 1 is not a number the sentence writes; a value is copied as written and the tools convert it"]


def test_a_unit_written_with_a_full_stop_is_that_unit():
    ask = ("Two plates, 10 Msi, 0.08 in. and 0.063 in. thick, are bonded over 1.2 in. The film is 0.007 in. thick, G = 110 ksi. The pull is 900 lb./in. What is the largest shear stress?")
    stated = [said("units", "psi"), said("adherends.load_in.modulus", "10", "Msi"), said("adherends.load_out.modulus", "10", "Msi"), said("steps.1.length", "1.2", "in."),
              said("steps.1.load_in_thickness", "0.08", "in."), said("steps.1.load_out_thickness", "0.063", "in"), said("adhesives.1.thickness", "0.007", "in."),
              said("adhesives.1.shear_modulus", "110", "ksi"), said("applied.load", "900", "lb./in.")]
    asked = "What is the largest shear stress?"
    out = jp.check_joint_plan(plan(step("describe", ask.split(" What")[0], stated=stated, whole=True), step("answer", asked, question=asked)), ask, {})
    assert out.ok, out.reasons
    table = describe_joint({}, out.steps[0]["change"]["stated"], True)
    assert table["steps"] == [{"length": 1.2, "load_in_thickness": 0.08, "load_out_thickness": 0.063}] and table["applied"]["load"] == 900
    wrong = [entry if entry["path"] != "steps.1.length" else said("steps.1.length", "1.2", "mm.") for entry in stated]
    assert not jp.check_joint_plan(plan(step("describe", ask.split(" What")[0], stated=wrong, whole=True)), ask, {}).ok, "a unit the sentence does not write is still refused"


# ------------------------------------------------------------------------------------------- what a recheck found (amendment 41)

LAP_WORDS = "A 1.6 mm steel strip (200 GPa) is bonded to a 2.4 mm titanium one (110 GPa) over 30 mm with 0.25 mm of a film of G 750 MPa. The pull is 180 N/mm."
LAP_STATED = [said("adherends.load_out.modulus", "200", "GPa"), said("adherends.load_in.modulus", "110", "GPa"), said("steps.1.length", "30", "mm"), said("steps.1.load_out_thickness", "1.6", "mm"),
              said("steps.1.load_in_thickness", "2.4", "mm"), said("adhesives.1.thickness", "0.25", "mm"), said("adhesives.1.shear_modulus", "750", "MPa"), said("applied.load", "180", "N/mm")]


def test_a_formula_written_before_the_description_costs_no_part_of_the_plan():
    ask = f"(a) {LETTERS_ASK} Show all derivation steps clearly. (b) {LAP_WORDS} What is the largest shear stress?"
    derive, describe = step("derive", LETTERS_ASK, stated=LETTERS, question="What is the shear stress along the bond?"), step("describe", LAP_WORDS, stated=LAP_STATED, whole=True)
    peak = step("answer", "What is the largest shear stress?", question="What is the largest shear stress?")
    out = checked(plan(derive, describe, peak), ask, {})
    assert out.ok, out.reasons
    assert [s["tool"] for s in out.steps] == ["describe", "derive", "answer"] and out.unread == []
    # an answer before the description is still of no joint
    assert "described once, in one step, before any answer" in " ".join(checked(plan(peak, describe, derive), ask, {}).reasons)


@pytest.mark.parametrize("words, stands", [
    ("Show your work.", True), ("Show each step.", True), ("Add to this an applied load of 180 N/mm.", True),
    ("Show the load each step carries.", False), ("Add to this an applied load of 95 N/mm.", False), ("Find the elastic limit load.", False)])
def test_how_an_answer_is_set_out_and_a_load_that_is_stated_ask_for_no_step(words, stands):
    ask = f"{LAP_WORDS} What is the largest shear stress? {words}"
    out = checked(plan(step("describe", LAP_WORDS, stated=LAP_STATED, whole=True), step("answer", "What is the largest shear stress?", question="What is the largest shear stress?")), ask, {})
    assert out.ok is stands, out.reasons


INCHES = "A 0.05 in skin and a 0.04 in strap, both 10.5 Msi, are bonded over 1.5 in with 0.006 in of a film of G 95 ksi. The pull is 640 lb/in. What is the largest shear stress?"
INCHES_STATED = [said("adherends.load_in.modulus", "10.5", "Msi"), said("adherends.load_out.modulus", "10.5", "Msi"), said("steps.1.length", "1.5", "in"), said("steps.1.load_in_thickness", "0.05", "in"),
                 said("steps.1.load_out_thickness", "0.04", "in"), said("adhesives.1.thickness", "0.006", "in"), said("adhesives.1.shear_modulus", "95", "ksi"), said("applied.load", "640", "lb/in")]


def test_a_joint_stated_in_inches_with_no_unit_system_named_is_answered_in_inches():
    asked = "What is the largest shear stress?"

    def units(stated, ask=INCHES, joint=None, whole=True):
        out = checked(plan(step("describe", ask.split(" What")[0], stated=stated, whole=whole), step("answer", asked, question=asked)), ask, joint or {})
        assert out.ok, out.reasons
        return describe_joint(joint or {}, out.steps[0]["change"]["stated"], out.steps[0]["change"]["whole"])["units"]
    assert units(INCHES_STATED) == "US"
    assert units([said("units", "psi"), *INCHES_STATED]) == "psi"  # one that is named stands
    assert units(LAP_STATED, f"{LAP_WORDS} {asked}") == "mm-MPa"
    mixed = INCHES.replace("1.5 in", "38 mm")
    assert units([said("steps.1.length", "38", "mm") if entry["path"] == "steps.1.length" else entry for entry in INCHES_STATED], mixed) == "mm-MPa"
    assert units([said("applied.load", "640", "lb/in")], INCHES, held(), whole=False) == held()["units"]  # a change keeps the joint's own


THROUGH = ("A 2.8 mm laminate has a 1.7 mm laminate bonded on each of its faces with 0.2 mm of a film of G 880 MPa. The laminates' transverse shear modulus is 4100 MPa. "
           "By what factor does the laminates' own shear lower the largest shear stress in the film?")
THROUGH_ASKED = "By what factor does the laminates' own shear lower the largest shear stress in the film?"
THROUGH_STATED = [said("middle", "load_in"), said("steps.1.load_in_thickness", "2.8", "mm"), said("steps.1.load_out_thickness", "1.7", "mm"), said("adhesives.1.thickness", "0.2", "mm"),
                  said("adhesives.1.shear_modulus", "880", "MPa"), said("adherends.load_in.transverse_shear_modulus", "4100", "MPa"), said("adherends.load_out.transverse_shear_modulus", "4100", "MPa")]


def through(*more, stated=THROUGH_STATED):
    return plan(step("describe", THROUGH.split(" By what")[0], stated=stated, whole=True), step("answer", THROUGH_ASKED, question=THROUGH_ASKED, asks="transverse"), *more)


def test_the_ratio_the_adherends_shear_makes_is_given_without_the_values_it_does_not_need():
    out = checked(through(), THROUGH, {})
    assert out.ok and [s["tool"] for s in out.steps] == ["derive"], out.reasons
    change = out.steps[0]["change"]
    ratio = 1 / (1 + 880 / 0.2 * (1.4 + 1.7) / 4100 / 3) ** 0.5
    assert f"falls to {ratio:.4g} of what it is" in change["lead"] and "from the values stated" in change["method"]
    # a value the ratio itself needs is asked for, and so is every value where something else is asked too
    for raw in (through(stated=THROUGH_STATED[:4] + THROUGH_STATED[5:]), through(step("answer", THROUGH_ASKED, question="What is the largest shear stress?"))):
        asked = checked(raw, THROUGH, {})
        assert not asked.ok and asked.asking


@needs_test_database
def test_a_ratio_with_values_missing_is_planned_and_done_with_no_joint_made(joints_api, monkeypatch):
    scripted(monkeypatch, through())
    client = joints_api.client
    body = a_joint_plan(client, ask=THROUGH, joint={}).json()
    done = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": {}, "base": body["base"]}).json()
    assert done["joint"] == {} and done["plan"]["state"] == "done"
    contract("joint-shear-effect.json", {"proposed": body, "approved": done})


PATCH_ASK = ("Design a bonded patch for a carbon panel, 2.4 mm thick, E = 60 GPa, 500 MPa in tension, with a hole 40 mm long. The patch is wet layup glass at 0.25 mm a ply, either all 0°, 24 GPa "
             "and 380 MPa in tension, or half at 45°, 19 GPa and 260 MPa in tension. The paste is 0.2 mm thick, G = 800 MPa, 35 MPa in shear. The smallest ply must reach at least 15 thicknesses of the "
             "panel past the hole, each ply drop takes at least 8 mm, and the patch may be 300 mm long at most. It has to carry 150 N/mm. Give the number of plies, the steps and their lengths and the total "
             "size. Predict the failure load and state the failure mode.")
PATCH_PANEL = [said("adherends.load_in.name", "carbon panel"), said("adherends.load_in.modulus", "60", "GPa"), said("adherends.load_in.tension_strength", "500", "MPa"), said("steps.all.load_in_thickness", "2.4", "mm"),
               said("adherends.load_out.name", "patch"), said("adherends.load_out.ply_thickness", "0.25", "mm"), said("adhesives.1.thickness", "0.2", "mm"), said("adhesives.1.shear_modulus", "800", "MPa"),
               said("adhesives.1.shear_strength", "35", "MPa")]
PATCH_CHOICES = [{"name": name, "stated": [said("adherends.load_out.modulus", modulus, "GPa"), said("adherends.load_out.tension_strength", strength, "MPa")]} for name, modulus, strength in (("all 0°", "24", "380"), ("half at 45°", "19", "260"))]
PATCH_RULES = [said("design.damage", "40", "mm"), said("design.ledge_thicknesses", "15"), said("design.drop", "8", "mm"), said("design.longest", "300", "mm"), said("design.load", "150", "N/mm")]
BREAKS_ASK, PATCH_STATE = "Predict the failure load and state the failure mode", "Design a bonded patch for a carbon panel, 2.4 mm thick"
RAISE_ASK = ("Two aluminium plates, 70 GPa and 3 mm thick, are lapped over 25 mm with 0.2 mm of a paste, G = 900 MPa, 30 MPa in shear. (a) What load does it fail at? (b) How could I "
             "raise it? Explain. Demonstrate with some numbers.")
RAISE_LAP = [said("adherends.load_in.modulus", "70", "GPa"), said("adherends.load_out.modulus", "70", "GPa"), said("steps.1.length", "25", "mm"), said("steps.1.load_in_thickness", "3", "mm"), said("steps.1.load_out_thickness", "3", "mm"),
             said("adhesives.1.thickness", "0.2", "mm"), said("adhesives.1.shear_modulus", "900", "MPa"), said("adhesives.1.shear_strength", "30", "MPa")]


def patch_plan(**changed):
    given = {"stated": PATCH_PANEL, "cases": PATCH_CHOICES, "held": PATCH_RULES} | changed
    return plan(step("describe", PATCH_STATE, stated=given["stated"], whole=True), step("design", "Give the number of plies", question="Which patch should it be?", stated=given["held"], cases=given["cases"]),
                step("answer", BREAKS_ASK, question="What load does it fail at, and how?", asks="breaks"))


def test_a_patch_left_open_is_chosen_and_becomes_the_joint_every_answer_is_of():
    """ADR-0238 amendment 4: the description is the whole joint the design chose, and what it was chosen from is kept in its step."""
    made = jp.check_joint_plan(patch_plan(), PATCH_ASK, {})
    assert not made.reasons and not made.unread and [s["tool"] for s in made.steps] == ["describe", "design", "answer"]
    table, found = jp.described({}, made.steps), made.steps[1]["change"]["found"]
    assert len(table["steps"]) == found["chosen"]["plies"] == 9 and found["aim"] == "lightest" and table["adherends"]["load_out"]["modulus"] == 24000 and found["need"]["met"] is True
    assert "15 thicknesses past the damage" in made.steps[1]["line"] and "choose from all 0°, half at 45°" in made.steps[1]["line"]
    # a value the design needs and the sentence leaves out is asked for, and no number is made up for it
    short = [entry for entry in PATCH_PANEL if entry["path"] != "adhesives.1.shear_strength"]
    asked = jp.check_joint_plan(patch_plan(stated=short), PATCH_ASK, {})
    assert asked.reasons and "shear strength" in asked.asking
    wrong = jp.check_joint_plan(patch_plan(held=[*PATCH_RULES[:2], said("design.drop", "9", "mm")]), PATCH_ASK, {})
    assert any("9" in reason for reason in wrong.reasons)


RULED_ASK = ("A 1.6 mm steel sheet has a 1.0 mm steel doubler bonded on it, both 200 GPa and 400 MPa in tension. The adhesive is 0.2 mm thick, G = 500 MPa, 30 MPa in shear, and takes 12 times its elastic "
             "strain past yield. (a) How much load does the bond pass into the doubler at most? (b) What is the smallest doubler, from its middle to its edge, that develops it? Take 3/lambda for the elastic zone and add the plastic zone.")
RULED = [said("doubler", "load_out"), said("adherends.load_in.modulus", "200", "GPa"), said("adherends.load_out.modulus", "200", "GPa"), said("adherends.load_in.tension_strength", "400", "MPa"),
         said("adherends.load_out.tension_strength", "400", "MPa"), said("steps.1.load_in_thickness", "1.6", "mm"), said("steps.1.load_out_thickness", "1.0", "mm"), said("adhesives.1.thickness", "0.2", "mm"),
         said("adhesives.1.shear_modulus", "500", "MPa"), said("adhesives.1.shear_strength", "30", "MPa"), said("adhesives.1.plastic_ratio", "12")]


def test_a_doubler_with_no_length_is_sized_by_the_rule_the_sentence_gives():
    """ADR-0238 amendment 5: the smallest one is what is asked for, so no length is asked back."""
    ruled = lambda *held: plan(step("describe", RULED_ASK.split(" (a)")[0], stated=RULED, whole=True), step("answer", "How much load does the bond pass into the doubler at most", question="How much load does the bond pass into the doubler?", asks="breaks"),  # noqa: E731
                               step("design", "What is the smallest doubler, from its middle to its edge, that develops it", question="What is the smallest doubler that develops it?", stated=list(held)))
    made = jp.check_joint_plan(ruled(said("design.transfer_lengths", "3")), RULED_ASK, {})
    assert not made.reasons and not made.unread and [s["tool"] for s in made.steps] == ["describe", "design", "answer"]
    rule = made.steps[1]["change"]["found"]["rule"]
    assert rule["each"] == pytest.approx(400 * 1.6 / 2.6 / 30 + 3 / math.sqrt(500 / 0.2 / 200000 * (1 / 1.6 + 1)), rel=1e-5)
    assert jp.described({}, made.steps)["steps"][0]["length"] == pytest.approx(2 * rule["each"], rel=1e-5) and "3/λ" in made.steps[1]["line"]
    assert any("4" in reason for reason in jp.check_joint_plan(ruled(said("design.transfer_lengths", "4.5")), RULED_ASK, {}).reasons), "a rule the sentence does not give is refused"


def test_what_would_raise_the_load_is_every_input_tried_and_takes_the_reasons_it_asks_for():
    made = jp.check_joint_plan(plan(step("describe", RAISE_ASK.split(" (a)")[0], stated=RAISE_LAP, whole=True), step("answer", "What load does it fail at", question="What load does it fail at?", asks="failure"),
                                 step("improve", "How could I raise it?", question="How could I raise the load it fails at?", asks="failure")), RAISE_ASK, {})
    assert not made.reasons and not made.unread and [s["tool"] for s in made.steps] == ["describe", "answer", "improve"]
    found = made.steps[2]["change"]["found"]
    assert found["kind"] == "improve" and found["goal"] == "limit" and {"adhesives.1.thickness", "steps.1.length", "steps.count"} <= {row["path"] for row in found["rows"]}
    # with no strength there is no load to raise, and the step says which value is missing
    bare = jp.check_joint_plan(plan(step("describe", RAISE_ASK.split(", 70 GPa")[0], stated=[*RAISE_LAP[:-1], said("applied.load", "90", "N/mm")], whole=True), step("improve", "How could I raise the load it fails at", question="How could I raise the load it fails at?", asks="failure")),
                               RAISE_ASK.replace(", 30 MPa in shear", "").split(" (a)")[0] + " The load is 90 N/mm. How could I raise the load it fails at?", {})
    assert "shear strength" in bare.steps[1]["change"]["found"]["refused"]


@pytest.mark.parametrize("ask, steps, left", [
    # one answer on the two loads together gives each part its case, and the envelope
    ("Two plates carry tension and shear at once. (a) Find the in-plane shear elastic limit load Nxy. (b) Find the tension elastic limit load Nx. (c) Calculate the shear limit with 30% of (b) held. State where yielding begins. (d) Plot the envelope of the two.",
     [("answer", "Find the in-plane shear elastic limit load Nxy", "combined", ["30"])], []),
    # one derivation in letters gives the equation, the ends, the stress and its largest, and the diagram it starts from
    ("Show free-body diagrams. (a) Derive the governing equation. (b) State the boundary conditions. (c) Give the shear stress profile. (d) Where is it largest? Give an expression for the maximum.", [("derive", "Derive the governing equation", "", [])], []),
    # and neither gives another joint, a temperature or a value nobody works with
    ("(a) Derive the governing equation. (b) Give an expression for the stress a temperature change adds.", [("derive", "Derive the governing equation", "", [])], ["Give an expression for the stress a temperature change adds"]),
    ("(a) Find the shear limit with the tension held. (b) Calculate the limit for a load of 75 N/mm held.", [("answer", "Find the shear limit with the tension held", "combined", [])], ["Calculate the limit for a load of 75 N/mm held"]),
])
def test_a_step_that_answers_for_its_whole_joint_gives_every_part_that_asks_for_it(ask, steps, left):
    from anisotropy_api.joint_parts import Parts
    from anisotropy_api.planner import asked_unplanned
    raw = [step(tool, quote, asks=asks or None, question="?", stated=[said("held.1.load_share", value) for value in numbers]) for tool, quote, asks, numbers in steps]
    said_left = asked_unplanned(ask, [s["quote"] for s in raw], [], (), parts=True, given=Parts(raw, ask).given) or ""
    assert re.findall("“([^”]+)”", said_left) == left


@needs_test_database
def test_a_patch_designed_and_a_joint_made_stronger_as_the_page_shows_them(joints_api, monkeypatch):
    client, talk = joints_api.client, {}
    for name, ask, reply in (("design", PATCH_ASK, patch_plan()),
                             ("improve", RAISE_ASK, plan(step("describe", RAISE_ASK.split(" (a)")[0], stated=RAISE_LAP, whole=True), step("answer", "What load does it fail at", question="What load does it fail at?", asks="failure"),
                                                         step("improve", "How could I raise it?", question="How could I raise the load it fails at?", asks="failure")))):
        scripted(monkeypatch, reply)
        body = a_joint_plan(client, joint={}, ask=ask).json()
        assert body["state"] == "proposed", body["reason"]
        done = client.post(f"{JOINT_PLANS}/{body['id']}/approve", json={"joint": {}, "base": body["base"]})
        assert done.status_code == 200, done.text
        talk[name] = {"plan": body, "approved": done.json()}
        states = {s["tool"]: s["state"] for s in done.json()["plan"]["steps"]}
        assert states[name] == "done" and states["answer"] == "planned", "worked with the plan, so there is nothing for the page to run"
    report, found = talk["design"]["approved"]["report"], talk["design"]["plan"]["steps"][1]["change"]["found"]
    assert report["adhesives"][0]["elastic_limit_load"] == pytest.approx(found["chosen"]["load"])
    contract("joint-design.json", talk)


# ------------------------------------------------------------------ sizes given indirectly, and nothing asked for in vain (ADR-0207 amendment 3)

INDIRECT_ASK = ("Two glass laminates, each 2.2 mm thick and 26 GPa, are 140 mm long and make a specimen 245 mm long when bonded in a single lap. The paste is 0.25 mm thick, G = 850 MPa, 24 MPa strong in shear. "
                "The laminates are stressed to 60 MPa. What are the average and the largest shear stress in the bond?")
INDIRECT = [said("adherends.load_in.modulus", "26", "GPa"), said("adherends.load_out.modulus", "26", "GPa"), said("steps.1.load_in_thickness", "2.2", "mm"), said("steps.1.load_out_thickness", "2.2", "mm"),
            said("adhesives.1.shear_modulus", "850", "MPa"), said("adhesives.1.thickness", "0.25", "mm"), said("adhesives.1.shear_strength", "24", "MPa")]
OVERLAP, STRESSED = said("steps.1.length", "=140 mm + 140 mm - 245 mm"), said("applied.load", "=60 MPa*2.2 mm")
PEAK = "What are the average and the largest shear stress in the bond?"


def indirect(*more, question=None):
    return plan(step("describe", "Two glass laminates, each 2.2 mm thick and 26 GPa", stated=[*INDIRECT, *more], whole=True), step("answer", PEAK, question=PEAK), question=question)


def test_an_overlap_and_a_load_given_indirectly_are_worked_out_and_shown():
    out = checked(indirect(OVERLAP, STRESSED), INDIRECT_ASK, {})
    assert out.reasons == [] and out.steps[0]["line"].endswith("Worked out from your message: 140 mm + 140 mm − 245 mm = 35 mm; 60 MPa × 2.2 mm = 132 N/mm")
    report = joint_report(joint_from_dict(describe_joint({}, out.steps[0]["change"]["stated"], True)))
    assert report["length"] == 35 and report["adhesives"][0]["at_load"]["average"]["shear"] == pytest.approx(132 / 35)
    wrong = checked(indirect(said("steps.1.length", "=140 mm + 140 mm - 250 mm"), STRESSED), INDIRECT_ASK, {})
    assert any("250 mm in it is not a value the sentence writes" in reason for reason in wrong.reasons)


@pytest.mark.parametrize(("value", "unit", "reason"), [
    ("=60 °C - 20 °C", "", "temperature.cure and temperature.service"), ("=68 °F - 60 °C", "", "68 °F in it is not a value the sentence writes"),
    ("=40 °C", "", "40 is not a number the sentence writes"), ("=60 °C", "", None)])
def test_a_change_of_temperature_is_no_sum_of_two_temperatures(value, unit, reason):
    """ADR-0207 amendment 6: a cure at 60 and a use at 20 is a change of -40, and the sum written the other way round reads +40."""
    ask = "Each skin's alpha is 5e-6/°C. It cools from its cure at 60 °C to 20 °C, where it is used. What is the peak shear with no load applied?"
    out = checked(plan(step("describe", "It cools from its cure at 60 °C to 20 °C", stated=[said("temperature.change", value, unit)], whole=False)), ask)
    assert not out.ok and any((reason or "its change is negative: -60") in said_ for said_ in out.reasons), out.reasons


def test_one_number_written_as_a_sum_is_held_to_the_sentence_as_any_value():
    """ADR-0207 amendment 6: "=140 mm*1" is the 140 mm the sentence writes, and "=2 mm" nothing it writes."""
    for value, unit in (("=140 mm*1", ""), ("=140", "mm")):
        out = checked(indirect(said("steps.1.length", value, unit), STRESSED), INDIRECT_ASK, {})
        assert out.reasons == [] and "140 mm" not in out.steps[0]["line"].partition("Worked out")[2]
    for value in ("=2 mm", "=4 mm", "=141 mm"):
        assert any("not a number the sentence writes" in reason for reason in checked(indirect(said("steps.1.length", value), STRESSED), INDIRECT_ASK, {}).reasons)


def test_a_question_for_a_value_is_sent_back_once_and_the_server_asks_only_for_what_is_missing():
    asked = "What is the overlap length, and what load is applied?"
    model = ClaudeAssistant("claude-opus-5-5", client=Scripted(plan(question=asked), indirect(OVERLAP, STRESSED)))
    assert jp.make_joint_plan(model, INDIRECT_ASK, {}, []).state == "proposed"
    left = INDIRECT_ASK.replace(" and make a specimen 245 mm long when bonded", " and are bonded")
    model = ClaudeAssistant("claude-opus-5-5", client=Scripted(plan(question=asked), indirect(STRESSED)))
    made = jp.make_joint_plan(model, left, {}, [])
    assert made.state == "question" and "length" in made.question and "load" not in made.question.replace("load-in", "").replace("load-out", "")


def test_a_bond_said_to_be_long_needs_no_length():
    long = INDIRECT_ASK.replace("are 140 mm long and make a specimen 245 mm long when bonded in a single lap", "are bonded over a very long overlap")
    out = checked(indirect(said("steps.1.length", "long"), STRESSED), long, {})
    assert out.reasons == [] and "long, worked at" in out.steps[0]["line"]
    assert any("only where the sentence says that the bond is long" in reason for reason in checked(indirect(said("steps.1.length", "long"), STRESSED), INDIRECT_ASK, {}).reasons)


def test_how_an_answer_is_set_out_is_no_result_left_out():
    ask = INDIRECT_ASK + " Put both in a small table with units, to three significant figures."
    assert checked(indirect(OVERLAP, STRESSED), ask, {}).reasons == []
    assert checked(indirect(OVERLAP, STRESSED), INDIRECT_ASK + " Report the elastic limit load too.", {}).reasons != []


# ------------------------------------------------- plies along the load, a width with no load, a count by a rule (ADR-0184 amendment 47)

STIFF_ASK = ("A 2 mm steel strip of 200 GPa is cut right through and gets a one-sided patch of 0.2 mm plies, all along the load, with E1 = 140 GPa and F1t = 1900 MPa. The bond is 30 mm long "
            "on each side with a paste 7 mils thick of 850 MPa shear modulus and 28 MPa shear strength, and the strip is 45 mm wide. How many plies make the patch at least as stiff as the strip? "
            "What load does the paste take? What is the stress in the patch at that load?")
STIFF_RULE = [said("units", "mm-MPa"), said("adherends.load_in.modulus", "200", "GPa"), said("steps.all.load_in_thickness", "2", "mm"), said("adherends.load_out.layup", "0"),
         said("adherends.load_out.ply_thickness", "0.2", "mm"), said("adherends.load_out.E1", "140", "GPa"), said("adherends.load_out.F1t", "1900", "MPa"), said("steps.1.length", "30", "mm"),
         said("steps.all.load_out_plies", "=ceil(200 GPa*2 mm/(140 GPa*0.2 mm))"), said("adhesives.1.thickness", "7", "mils"), said("adhesives.1.shear_modulus", "850", "MPa"),
         said("adhesives.1.shear_strength", "28", "MPa"), said("applied.width", "45", "mm")]


def test_plies_along_the_load_need_no_more_than_their_own_modulus_and_a_rule_gives_their_number():
    raw = plan(step("describe", STIFF_ASK.split(". ")[0], stated=STIFF_RULE, whole=True),
               step("answer", "How many plies make the patch at least as stiff as the strip?", question="How many plies make the patch at least as stiff as the strip?", asks="stiffness"),
               step("answer", "What load does the paste take?", question="What load does the paste take?", asks="limit"),
               step("answer", "What is the stress in the patch at that load?", question="What is the stress in the patch at that load?", asks="stress"))
    result = checked(raw, STIFF_ASK, {})
    assert result.ok, result.reasons
    entries = {entry["path"]: entry for entry in result.steps[0]["change"]["stated"]}
    assert (entries["adherends.load_out.modulus"]["value"], entries["adherends.load_out.tension_strength"]["value"]) == (140, 1900)
    assert not {"adherends.load_out.layup", "adherends.load_out.E1"} & set(entries)
    assert entries["steps.all.load_out_plies"]["value"] == 15 and "rounded up to 15 plies" in result.steps[0]["line"]
    assert entries["applied.width"]["value"] == 45 and result.question is None
    table = jp.described({}, result.steps)
    assert table["steps"][0]["load_out_thickness"] == pytest.approx(3.0) and table["adhesives"][0]["thickness"] == pytest.approx(0.007 * 25.4) and table["applied"] == {"width": 45.0}


@pytest.mark.parametrize("said_so, every", [
    ("The patch has 8 plies, all along the load.", True), ("0.2 mm plies along the load", True), ("All of the plies lie along the load.", True), ("Its 12 plies run in the load direction", True),
    ("Every fibre in the load direction", True), ("carbon plies with their fibres along the load", True),
    ("A quarter of the plies lie along the load.", False), ("Two of the eight plies lie along the load.", False), ("Only the outer plies are parallel to the load.", False),
    ("The surface ply is along the load.", False), ("The plies drop off along the load.", False), ("The plies step down 5 mm at a time in the load direction.", False),
    ("The 45 degree plies carry little and the fibres along the load carry most.", False),
    ("Four plies lie along the load and four across it.", False), ("Five plies along the load and three at right angles.", False), ("The plies lie along the load, except two.", False),
    ("Every second ply lies along the load.", False), ("Alternate plies lie along the load.", False), ("Woven plies along the load", False), ("The plies lie along the load and the rest are perpendicular to it.", False),
    ("The 8 plies along the load run across the whole joint.", True),
])
def test_plies_are_all_along_the_load_only_where_every_one_is_said_to_be(said_so, every):
    assert one_angle_written(0, said_so) is every


def test_a_layup_and_another_count_of_plies_are_left_for_the_engine_to_refuse():
    ask = "The patch is [0/0] and 8 plies of 0.2 mm with E1 = 140 GPa."
    stated = [said("adherends.load_out.layup", "[0/0]"), said("adherends.load_out.ply_thickness", "0.2", "mm"), said("adherends.load_out.E1", "140", "GPa"), said("steps.all.load_out_plies", "8")]
    out, reasons = jp._stated(stated, ask)
    assert not reasons and {entry["path"] for entry in out} >= {"adherends.load_out.layup", "adherends.load_out.E1"}
    alike, _ = jp._stated([*stated[1:3], said("adherends.load_out.layup", "[0]8"), stated[3]], "The patch is [0]8, 8 plies of 0.2 mm with E1 = 140 GPa.")
    assert "adherends.load_out.modulus" in {entry["path"] for entry in alike}


@pytest.mark.parametrize("layup, more, kept", [
    ("[0]8", [], False), ("0", [], False), ("[0/90]s", [], True),
    ("0", [said("adherends.load_out.E2", "9", "GPa"), said("adherends.load_out.G12", "5", "GPa"), said("adherends.load_out.nu12", "0.3")], True),  # its whole ply is there: worked by its plies, as before
])
def test_an_adherend_is_left_in_its_plies_where_its_modulus_is_not_e1_alone(layup, more, kept):
    ask = f"The patch is {'an all-zero laminate' if layup == '0' else layup} of 0.125 mm plies with E1 = 140 GPa, E2 = 9 GPa, G12 = 5 GPa, nu12 = 0.3."
    out, reasons = jp._stated([said("adherends.load_out.layup", layup), said("adherends.load_out.ply_thickness", "0.125", "mm"), said("adherends.load_out.E1", "140", "GPa"), *more], ask)
    assert not reasons, reasons
    paths = {entry["path"]: entry["value"] for entry in out}
    assert ("adherends.load_out.layup" in paths) is kept and ("adherends.load_out.modulus" in paths) is not kept
    assert paths.get("steps.all.load_out_plies") == (8 if layup == "[0]8" else None)
    sheared, _ = jp._stated([said("adherends.load_out.layup", "0"), said("adherends.load_out.E1", "140", "GPa"), said("applied.shear", "100", "N/mm")], "Plies along the load with E1 = 140 GPa under a shear flow of 100 N/mm.")
    assert "adherends.load_out.layup" in {entry["path"] for entry in sheared}, "a load in its plane shears it, so its shear modulus is needed"
