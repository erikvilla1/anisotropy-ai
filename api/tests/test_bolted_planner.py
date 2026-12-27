"""The planner on a bolted joint or patch (ADR-0236): an engineer's sentence read by one call to the model into a plan of the joint's own
tools, the checks that keep it or refuse it (every number the sentence's, with its unit as written; bolt, hole and covered hole kept
apart), what is missing asked for by code all at once with what was stated kept, and the approval that works the joint. The contract with
the page is `tests/fixtures/planner/bolted-*.json`, written from these answers with ANISOTROPY_WRITE_PLANNER_FIXTURES=1. A scripted client
plays the model: nothing here calls one. Every joint and sentence here is our own."""

import json
import uuid

import pytest
from sqlalchemy import text

from anisotropy_engine.bolted import Bolted, bolted_report
from anisotropy_api import access
from anisotropy_api import bolted_planner as bp
from anisotropy_api import planner, planner_kinds
from anisotropy_api.main import BOLTED_PLANS, RUN_ID_HEADER
from anisotropy_api.planner import decimal_points
from anisotropy_api.records import STALE_JOINT

from access_tokens import token
from conftest import instructions, needs_test_database
from schema_limits import assert_within_limits
from test_joint_planner import joints_api  # noqa: F401
from test_planner import calls, scripted
from test_planner_kinds import contract, run_of


def said(path: str, value: str, unit: str = "") -> dict:
    return {"path": path, "value": value, "unit": unit}


def step(tool: str, quote: str, stated=(), whole=None, question=None, asks=None, cases=None) -> dict:
    return {"tool": tool, "args": {"stated": list(stated), "whole": whole, "question": question, "asks": asks, "cases": cases}, "quote": quote}


def plan(*steps, question=None, unread=()) -> dict:
    return {"steps": list(steps), "question": question, "unread": list(unread)}


ROW_ASK = ("An aluminium plate 7 mm thick is held between two aluminium straps 4 mm thick by one row of 8 mm bolts in 8.2 mm holes, spaced 36 mm across the load, "
           "20 mm from the plate ends. The plates' strengths are 450 MPa in tension, 850 MPa in bearing and 270 MPa in shear, the bolts' shear strength is 640 MPa. "
           "What load does it fail at?")
ROW = [said("shear", "double"), said("members.inner.name", "plate"), said("members.outer.name", "straps"), said("members.inner.thickness", "7", "mm"),
       said("members.outer.thickness", "4", "mm"), said("members.all.material", "metal"), said("rows.count", "one"), said("bolt.diameter", "8", "mm"),
       said("bolt.hole_diameter", "8.2", "mm"), said("layout.pitch", "36", "mm"), said("layout.edge_distance", "20", "mm"),
       said("members.all.tension_strength", "450", "MPa"), said("members.all.bearing_strength", "850", "MPa"), said("members.all.shear_strength", "270", "MPa"),
       said("bolt.shear_strength", "640", "MPa")]
ROW_PLAN = plan(step("describe", "An aluminium plate 7 mm thick is held between two aluminium straps 4 mm thick by one row of 8 mm bolts", ROW, True),
                step("answer", "What load does it fail at?", question="What load does the joint fail at?", asks="failure"))

ROWS_ASK = ("Two titanium straps 0.15 in thick clamp a titanium plate 0.3 in thick with four rows of 5/16 in steel bolts, 5D apart across and 4D along the load. "
            "Titanium is 16 Msi, the bolts 29 Msi. The load is 3000 lb/in. How do the bolts share it?")
ROWS = [said("shear", "double"), said("members.outer.name", "titanium straps"), said("members.outer.thickness", "0.15", "in"), said("members.inner.thickness", "0.3", "in"),
        said("members.inner.name", "titanium plate"), said("members.all.material", "metal"), said("rows.count", "four"), said("bolt.diameter", "0.3125", "in"),
        said("layout.pitch", "5", "D"), said("rows.all.spacing", "4", "D"), said("members.all.modulus", "16", "Msi"), said("bolt.modulus", "29", "Msi"),
        said("applied.load", "3000", "lb/in")]
ROWS_PLAN = plan(step("describe", "Two titanium straps 0.15 in thick clamp a titanium plate 0.3 in thick with four rows of 0.3125 in steel bolts", ROWS, True),
                 step("answer", "How do the bolts share it?", question="How do the bolts share the load?", asks="bolts"))

# one plate alone, its bolt loads given row by row from the loaded end, and a width worked out of the message (amendment 3)
LOADS_ASK = ("The bolt loads of a three-row splice are known: 4.6 kN, 2.9 kN and 3.5 kN from the loaded end inwards, 7 mm bolts, one in each row. The strip is a quarter of a 128 mm panel. "
             "The skin is 3.5 mm thick, 460 MPa in bearing. For each row give the bearing stress in the skin and the load left in it. What is the margin of safety?")
LOADS_PLAN = plan(step("describe", "The bolt loads of a three-row splice are known: 4.6 kN, 2.9 kN and 3.5 kN from the loaded end inwards", [
                          said("rows.count", "three"), said("rows.all.bolts", "1"), *(said(f"rows.{n}.bolt_load", load, "kN") for n, load in enumerate(("4.6", "2.9", "3.5"), 1)), said("bolt.diameter", "7", "mm"),
                          said("layout.pitch", "=128 mm/4"), said("members.inner.thickness", "3.5", "mm"), said("members.inner.bearing_strength", "460", "MPa")], True),
                  step("answer", "For each row give the bearing stress in the skin and the load left in it", question="What are the bearing stress and the load left in the skin at each row?", asks="stress"),
                  step("answer", "What is the margin of safety?", question="What is the margin of safety?", asks="failure"))

READ_ROWS = decimal_points(ROWS_ASK)  # as every planner is shown a sentence: a fraction of an inch written out

PATCH_ASK = ("A 2.5 mm aluminium skin has a 25 mm hole covered by a 3 mm aluminium patch on one face, held by two rows of 5 mm bolts on each side of the hole, 25 mm apart "
             "both ways, 12 mm from the patch end. Skin and patch are 71 GPa, the bolts 205 GPa. Does the layout meet the design rules?")
PATCH = [said("kind", "patch"), said("shear", "single"), said("members.inner.name", "skin"), said("members.outer.name", "patch"), said("members.inner.thickness", "2.5", "mm"),
         said("members.outer.thickness", "3", "mm"), said("members.all.material", "metal"), said("patch.hole_diameter", "25", "mm"), said("rows.count", "two"),
         said("bolt.diameter", "5", "mm"), said("layout.pitch", "25", "mm"), said("rows.all.spacing", "25", "mm"), said("layout.edge_distance", "12", "mm"),
         said("members.all.modulus", "71", "GPa"), said("bolt.modulus", "205", "GPa")]
PATCH_PLAN = plan(step("describe", "A 2.5 mm aluminium skin has a 25 mm hole covered by a 3 mm aluminium patch on one face", PATCH, True),
                  step("answer", "Does the layout meet the design rules?", question="Does the layout meet the design rules?", asks="rules"))

HALF_ASK = ("A steel middle plate, 2t = 9 mm thick, sits between two steel cover plates of 3.2 mm, 205 GPa all, with three rows of 10 mm titanium bolts, 114 GPa, 45 mm apart across the load "
            "and 42 mm between rows. The load on the half joint is 700 N on each line of bolts. (a) Write the joint's stiffness matrix with the load end held. (b) What load does each bolt "
            "carry? (c) How could the load on the end bolts be lowered, and what matters most?")
HALF = [said("shear", "double"), said("members.inner.name", "middle plate"), said("members.outer.name", "cover plates"), said("members.inner.thickness", "9", "mm"),
        said("members.outer.thickness", "3.2", "mm"), said("members.all.material", "metal"), said("members.all.modulus", "205", "GPa"), said("rows.count", "three"),
        said("bolt.diameter", "10", "mm"), said("bolt.modulus", "114", "GPa"), said("layout.pitch", "45", "mm"), said("rows.all.spacing", "42", "mm"),
        said("applied.force", "700", "N"), said("applied.on", "half"), said("stiffness.held", "first_inner")]
HALF_PLAN = plan(step("describe", "A steel middle plate, 2t = 9 mm thick, sits between two steel cover plates of 3.2 mm", HALF, True),
                 step("answer", "Write the joint's stiffness matrix with the load end held", question="What is the joint's stiffness matrix?", asks="movement"),
                 step("answer", "What load does each bolt carry?", question="What load does each bolt carry?", asks="bolts"),
                 step("improve", "How could the load on the end bolts be lowered, and what matters most?", question="What lowers the load on the end bolts?", asks="bolts"))

DESIGN_ASK = ("Design a bolted patch for a carbon/epoxy skin 3.2 mm thick and 160 mm wide with a 40 mm hole: E 56 GPa, 480 MPa in tension and 510 MPa in bearing. Use 6 mm steel bolts, "
              "200 GPa and 660 MPa in shear, and a patch on one face, either of the same laminate or of titanium, E 114 GPa, 880 MPa in tension and 1300 MPa in bearing, in 1.6, 2.0 or 2.5 mm. "
              "The patch may be 260 mm long at most. The rows and the layout are yours to choose. What load does it fail at, and how?")
DESIGN = [said("kind", "patch"), said("shear", "single"), said("members.inner.name", "skin"), said("members.inner.material", "composite"), said("members.inner.thickness", "3.2", "mm"),
          said("layout.width", "160", "mm"), said("patch.hole_diameter", "40", "mm"), said("members.inner.modulus", "56", "GPa"), said("members.inner.tension_strength", "480", "MPa"),
          said("members.inner.bearing_strength", "510", "MPa"), said("bolt.diameter", "6", "mm"), said("bolt.modulus", "200", "GPa"), said("bolt.shear_strength", "660", "MPa")]
CHOICES = [{"name": "the same laminate", "stated": []},
           {"name": "titanium", "stated": [said("members.outer.material", "metal"), said("members.outer.modulus", "114", "GPa"), said("members.outer.tension_strength", "880", "MPa"),
                                           said("members.outer.bearing_strength", "1300", "MPa"), *(said("members.outer.thickness", size, "mm") for size in ("1.6", "2.0", "2.5"))]}]
DESIGN_PLAN = plan(step("describe", "a carbon/epoxy skin 3.2 mm thick and 160 mm wide with a 40 mm hole", DESIGN, True),
                   step("design", "The rows and the layout are yours to choose", [said("design.longest", "260", "mm")], question="Which patch and layout are best?", cases=CHOICES),
                   step("answer", "What load does it fail at, and how?", question="What load does the patch fail at, and how?", asks="failure"))


# a composite with its relief beside a stated Kte, and bolts compared in holes with a clearance (amendment 6)
WIDTH_ASK = ("Two 2 mm plates are lapped in single shear with one row of two 10 mm bolts, 60 mm apart across the load and 20 mm from each side of the plates, 40 mm to the end. The plates take 100 MPa in tension, "
             "900 MPa in bearing and 260 MPa in shear, the bolts 600 MPa in shear, and there is no stress concentration. It carries 18 kN in all. Does it hold?")  # no width: the engine takes 120 mm, and 60 + 2 x 20 is 100
WIDTH = [said("shear", "single"), said("rows.count", "one"), said("rows.all.bolts", "two"), said("members.all.thickness", "2", "mm"), said("bolt.diameter", "10", "mm"), said("layout.pitch", "60", "mm"), said("layout.side_distance", "20", "mm"),
         said("layout.edge_distance", "40", "mm"), said("members.all.tension_strength", "100", "MPa"), said("members.all.bearing_strength", "900", "MPa"), said("members.all.shear_strength", "260", "MPa"), said("bolt.shear_strength", "600", "MPa"),
         said("concentration.method", "none"), said("applied.force", "18", "kN")]
WIDTH_PLAN = plan(step("describe", "Two 2 mm plates are lapped in single shear with one row of two 10 mm bolts", WIDTH, True), step("answer", "Does it hold?", question="Does it hold?", asks="failure"))
LAST_ASK = ("Two 5 mm plates are lapped in single shear with three rows of 10 mm bolts, the rows 40 mm apart, the bolts 60 mm across the load. The plates take 2000 MPa in tension, 3000 MPa in bearing and 900 MPa in shear, "
            "the bolts 2000 MPa in shear, and there is no stress concentration. The plates have a modulus of 70 GPa and the bolts of 200 GPa. What load does each way of failing take?")  # no distance to the end: the last holes' shear-out is not worked
LAST = [said("shear", "single"), said("rows.count", "three"), said("members.all.thickness", "5", "mm"), said("bolt.diameter", "10", "mm"), said("rows.all.spacing", "40", "mm"), said("layout.pitch", "60", "mm"),
        said("members.all.tension_strength", "2000", "MPa"), said("members.all.bearing_strength", "3000", "MPa"), said("members.all.shear_strength", "900", "MPa"), said("bolt.shear_strength", "2000", "MPa"), said("concentration.method", "none"),
        said("members.all.modulus", "70", "GPa"), said("bolt.modulus", "200", "GPa")]
LAST_PLAN = plan(step("describe", "Two 5 mm plates are lapped in single shear with three rows of 10 mm bolts", LAST, True),
                 step("answer", "What load does each way of failing take?", question="What load does each way of failing take?", asks="modes"))
HOLES_ASK = ("A carbon/epoxy bar 7 mm thick sits between two 5 mm steel cover plates, one row of 8 mm bolts in 8.3 mm holes, 42 mm apart, 48 mm to the ends. The carbon bar takes 410 MPa in tension and "
             "820 MPa in bearing, with Kte = 3.8 and C = 0.3; the steel takes 520 MPa in tension and 900 MPa in bearing, Kte = 3.8 too. The bolts take 690 MPa in shear. Which is best, 6, 8 or 10 mm bolts?")
HOLES = [said("shear", "double"), said("members.inner.name", "carbon/epoxy bar"), said("members.inner.material", "composite"), said("members.outer.name", "steel cover plates"), said("members.outer.material", "metal"),
         said("members.inner.thickness", "7", "mm"), said("members.outer.thickness", "5", "mm"), said("rows.count", "one"), said("bolt.diameter", "8", "mm"), said("bolt.hole_diameter", "8.3", "mm"),
         said("layout.pitch", "42", "mm"), said("layout.edge_distance", "48", "mm"), said("members.inner.tension_strength", "410", "MPa"), said("members.inner.bearing_strength", "820", "MPa"),
         said("members.all.concentration", "3.8"), said("concentration.relief", "0.3"), said("members.outer.tension_strength", "520", "MPa"), said("members.outer.bearing_strength", "900", "MPa"),
         said("bolt.shear_strength", "690", "MPa")]
HOLES_PLAN = plan(step("describe", "A carbon/epoxy bar 7 mm thick sits between two 5 mm steel cover plates", HOLES, True),
                  step("compare", "Which is best, 6, 8 or 10 mm bolts?", [said("bolt.diameter", size, "mm") for size in ("6", "8", "10")], question="Which bolt diameter is best?"))
# an open layout with the load told as a total force
FORCE_ASK = ("Two aluminium bars, each 5 mm thick and 140 mm wide, are lapped with 6 mm steel bolts, one bar on the other. The bars are 70 GPa, 430 MPa in tension and 760 MPa in bearing, the bolts 200 GPa and "
             "580 MPa in shear. The lap has to carry 38 kN. Lay out the bolts for me.")
FORCE = [said("shear", "single"), said("members.all.material", "metal"), said("members.all.thickness", "5", "mm"), said("layout.width", "140", "mm"), said("bolt.diameter", "6", "mm"), said("members.all.modulus", "70", "GPa"),
         said("members.all.tension_strength", "430", "MPa"), said("members.all.bearing_strength", "760", "MPa"), said("bolt.modulus", "200", "GPa"), said("bolt.shear_strength", "580", "MPa")]
FORCE_PLAN = plan(step("describe", "Two aluminium bars, each 5 mm thick and 140 mm wide, are lapped with 6 mm steel bolts", FORCE, True),
                  step("design", "Lay out the bolts for me", [said("design.force", "38", "kN")], question="How should the bolts be laid out?"))


def with_entry(raw: dict, at: str, **changed) -> dict:
    copied = json.loads(json.dumps(raw))
    entry = next(e for e in copied["steps"][0]["args"]["stated"] if e["path"] == at)
    entry.update(changed)
    return copied


def without(raw: dict, *paths: str) -> dict:
    copied = json.loads(json.dumps(raw))
    copied["steps"][0]["args"]["stated"] = [e for e in copied["steps"][0]["args"]["stated"] if e["path"] not in paths]
    return copied


def table_of(raw: dict, ask: str, table: dict | None = None) -> dict:
    checked = bp.check_bolted_plan(raw, ask, table or {})
    assert not checked.reasons, checked.reasons
    return bp.worked(table or {}, checked.steps)


# ------------------------------------------------------------------------------------------- what the model is shown and asked for

def test_the_model_sees_the_joints_values_and_never_its_names():
    table = table_of(ROW_PLAN, ROW_ASK)["table"]
    view = bp.bolted_view("What fails first?", table)
    shown = json.dumps(view["joint"])
    assert "straps" not in shown and view["joint"]["bolt"]["diameter"] == "8 mm" and view["joint"]["members"]["inner"]["tension_strength"] == "450 MPa"
    assert [tool["name"] for tool in view["tools"]] == ["describe", "answer", "compare", "improve", "design"] == list(bp.BOLTED_TOOLS)
    assert bp.bolted_view("x", {})["joint"] is None
    schema = bp.bolted_schema()
    assert_within_limits(schema)
    assert schema["properties"]["steps"]["items"]["properties"]["args"]["required"] == list(bp.BOLTED_ARGS)


def test_every_path_the_model_is_shown_is_one_the_engine_takes_and_the_other_way_round():
    from anisotropy_engine import bolted
    for path in bp.PATH_WORDS:
        for plate in ("inner", "outer", "all"):
            assert bolted.bolted_path(path.replace("<plate>", plate).replace("<n>", "1")) is not None, path
    from anisotropy_engine.bolted_design import DESIGN_PATHS
    assert set(bp.DESIGN_WORDS) == set(DESIGN_PATHS) and [row["path"] for row in bp.bolted_view("x", {})["design_paths"]] == list(bp.DESIGN_WORDS)


# ------------------------------------------------------------------------------------------- sentences read whole

def test_one_row_is_read_and_its_failure_worked():
    found = table_of(ROW_PLAN, ROW_ASK)
    assert found["missing"] == [] and found["table"]["units"] == "mm-MPa"
    failure = found["report"]["failure"]
    loads = {(check["mode"], check["member"]): check["load"] for check in found["report"]["checks"]}
    # by hand: two shear planes of 640 on 8 mm over 36 mm; bearing 850 on 8 x 7 over 36
    assert loads[("bolt_shear", None)] == pytest.approx(2 * 640 * 3.14159265 * 16 / 36, rel=1e-6)
    assert loads[("bearing", "inner")] == pytest.approx(850 * 8 * 7 / 36)
    assert failure["load"] == min(loads.values())


@pytest.mark.parametrize("words, reads", [
    ("Three 8 mm bolts in a line, 40 mm apart along the load, hold two plates 50 mm wide.", True),
    ("Three 8 mm bolts, one behind the other, hold two plates 50 mm wide.", True),
    ("Two rows of three 8 mm bolts hold two plates 120 mm wide.", False)])
def test_one_bolt_across_is_read_where_the_bolts_stand_in_one_line(words, reads):
    out, reasons = bp._stated([said("rows.all.bolts", "1")], words)
    assert (out == [{"path": "rows.all.bolts", "value": 1, "unit": None}]) is reads and bool(reasons) is not reads


def test_rivets_alone_do_not_make_the_plates_metal():
    riveted, other = {"path": "stiffness.constants", "value": "riveted_metal", "unit": None}, {"path": "rows.count", "value": 1, "unit": None}
    metal = {"path": "members.all.material", "value": "metal", "unit": None}
    assert bp._constants_said([riveted, other], "Two plates with one row of rivets", {}) == [other]
    assert bp._constants_said([riveted, other, metal], "Two aluminium plates with one row of rivets", {}) == [riveted, other, metal]
    assert riveted in bp._constants_said([riveted, other], "Rivets, one row", {"members": {"inner": {"material": "metal"}}})
    assert riveted in bp._constants_said([riveted, other], "Use Huth's constants for riveted plates", {})
    composite = riveted | {"value": "bolted_composite"}
    assert bp._constants_said([composite, other], "one row of bolts", {}) == [composite, other]


def test_rows_in_bolt_diameters_and_a_fraction_are_read():
    found = table_of(ROWS_PLAN, READ_ROWS)
    table = found["table"]
    assert table["units"] == "US" and table["bolt"]["diameter"] == pytest.approx(0.3125)
    assert table["layout"]["pitch"] == pytest.approx(5 * 0.3125) and table["rows"][0]["spacing"] == pytest.approx(1.25)
    assert sum(row["share"] for row in found["report"]["rows"]) == pytest.approx(1) and found["report"]["failure"] is None


def test_a_patch_keeps_its_three_diameters_apart_and_is_checked_against_the_rules():
    found = table_of(PATCH_PLAN, PATCH_ASK)
    assert found["table"]["patch"]["hole_diameter"] == 25 and found["table"]["bolt"]["diameter"] == 5 and found["report"]["kind"] == "patch"
    assert 12 / 5 in [pytest.approx(rule["value"]) for rule in found["report"]["rules"]]


# ------------------------------------------------------------------------------------------- values left out

def test_a_value_left_out_is_asked_for_by_code_with_the_rest_kept():
    raw = without(ROW_PLAN, "bolt.shear_strength", "layout.pitch")
    found = table_of(raw, ROW_ASK)
    assert found["report"] is None and found["question"].endswith("?")
    assert len(found["missing"]) >= 1 and "bolt" in found["question"] and found["table"]["members"]["inner"]["thickness"] == 7
    then = plan(step("describe", "The spacing across the load is 36 mm", [said("layout.pitch", "36", "mm")], False))
    now = table_of(then, "The spacing across the load is 36 mm", found["table"])
    assert now["report"] is not None and now["table"]["layout"]["pitch"] == 36
    assert any("shear" in ask for ask in map(str, now["report"]["asks"])), "a strength still missing is asked for, never assumed"


# ------------------------------------------------------------------------------------------- what is refused

@pytest.mark.parametrize("raw, ask, word", [
    (with_entry(ROW_PLAN, "bolt.diameter", value="9"), ROW_ASK, "9"),
    (with_entry(ROW_PLAN, "bolt.diameter", unit="in"), ROW_ASK, "in"),
    (with_entry(ROW_PLAN, "shear", value="triple"), ROW_ASK, "single, double"),
    (with_entry(ROW_PLAN, "shear", path="members.inner.colour"), ROW_ASK, "not a path"),
    (with_entry(ROWS_PLAN, "layout.pitch", value="5", unit=""), READ_ROWS, "bolt diameters"),
    (with_entry(ROWS_PLAN, "layout.pitch", value="16", unit="D"), READ_ROWS, "bolt diameters"),
    (with_entry(ROWS_PLAN, "rows.count", value="five"), READ_ROWS, "five"),
    (plan(ROW_PLAN["steps"][1], ROW_PLAN["steps"][0]), ROW_ASK, "before"),
    (plan(ROW_PLAN["steps"][1]), ROW_ASK, "no bolted joint is stated"),
    (plan({**ROW_PLAN["steps"][0], "tool": "solve"}), ROW_ASK, "not a tool"),
])
def test_a_plan_that_is_not_the_sentences_is_refused(raw, ask, word):
    checked = bp.check_bolted_plan(raw, ask, {})
    assert checked.reasons and any(word in reason for reason in checked.reasons), checked.reasons


def test_values_without_units_are_asked_about():
    ask = "A plate 7 thick between two straps 4 thick, one row of 8 bolts"
    raw = plan(step("describe", "A plate 7 thick between two straps 4 thick", [said("shear", "double"), said("members.inner.thickness", "7"), said("members.outer.thickness", "4")], True))
    assert bp.check_bolted_plan(raw, ask, {}).asking == "Which units are these values in?"


def test_a_comparison_is_worked_and_the_joint_not_changed():
    ask = "How does the load it fails at change with 30, 40 and 50 mm between the bolts?"
    table = table_of(ROW_PLAN, ROW_ASK)["table"]
    raw = plan(step("compare", ask, [said("layout.pitch", n, "mm") for n in ("30", "40", "50")], question="How does the failure load change with the spacing?"))
    found = table_of(raw, ask, table)
    assert found["table"] == table and len(found["compared"][1]["rows"]) == 3


def test_a_joint_on_half_gives_its_matrix_and_what_lowers_the_end_bolts():
    found = table_of(HALF_PLAN, HALF_ASK)
    report, tried = found["report"], found["compared"][4]
    assert report["half"] and sum(row["bolt_load"] for row in report["rows"]) == pytest.approx(700)
    assert len(report["matrix"]["points"]) == 5 and report["matrix"]["held"] == "first_inner" and report["matrix"]["points"][0] == {"member": "outer", "row": 1}
    assert tried["kind"] == "improve" and tried["present"] == pytest.approx(max(row["bolt_load"] for row in report["rows"])) and tried["rows"][0]["gain"] > 0
    lacking = table_of(plan(HALF_PLAN["steps"][0], step("improve", "How could the load on the end bolts be lowered", question="What makes it stronger?", asks="failure"),
                            unread=[{"quote": "Write the joint's stiffness matrix with the load end held", "reason": "not_offered"}, {"quote": "What load does each bolt carry?", "reason": "not_offered"}]), HALF_ASK)
    assert "shear strength" in lacking["compared"][2]["refused"]


def test_a_layout_left_open_is_designed_and_becomes_the_joint():
    checked = bp.check_bolted_plan(DESIGN_PLAN, DESIGN_ASK, {})
    assert not checked.reasons and checked.steps[1]["line"] == ("Lay out the rows, the bolts across and the distances by the design rules; choose from the same laminate; or titanium, 1.6, 2 or 2.5 mm thick; no longer than 260 mm")
    found = bp.worked({}, checked.steps)
    design = found["compared"][2]
    assert found["missing"] == [] and design["kind"] == "design" and "table" not in design
    assert found["table"]["members"]["outer"]["thickness"] == design["chosen"]["thickness"] and len(found["table"]["rows"]) == design["chosen"]["rows"]
    assert found["report"]["failure"]["load"] == pytest.approx(design["chosen"]["load"]) and design["chosen"]["length"] <= 260 + 1e-6
    assert len(design["options"]) == 4 and all(rule["meets"] for rule in found["report"]["rules"] if rule["rule"] != "bolt_diameter")
    # what a design needs and nobody stated is asked for, with the rest kept
    short = json.loads(json.dumps(DESIGN_PLAN))
    short["steps"][0]["args"]["stated"] = [entry for entry in DESIGN if entry["path"] != "layout.width"]
    asked = bp.worked({}, bp.check_bolted_plan(short, DESIGN_ASK, {}).steps)
    assert asked["report"] is None and asked["missing"] == ["the width of the skin"] and asked["table"]["bolt"]["diameter"] == 6


OF_ALL = [said("shear", "double"), said("members.inner.thickness", "9", "mm"), said("members.outer.thickness", "5", "mm"), said("members.all.material", "metal"), said("members.all.modulus", "207", "GPa"),
          said("rows.count", "three"), said("bolt.diameter", "14", "mm"), said("layout.pitch", "60", "mm"), said("rows.all.spacing", "60", "mm"), said("applied.load", "250", "N/mm")]


@pytest.mark.parametrize("words, bolts", [
    ("A steel plate of 9 mm between two steel straps of 5 mm, 207 GPa all, with three rows of 14 mm steel bolts 60 mm apart both ways, 250 N/mm on it.", True),
    ("A plate of 9 mm between two straps of 5 mm with three rows of 14 mm bolts 60 mm apart both ways, 250 N/mm on it. All steel, 207 GPa.", True),
    ("A plate of 9 mm between two straps of 5 mm with three rows of 14 mm bolts 60 mm apart both ways, 250 N/mm on it, 207 GPa throughout.", True),
    ("A steel plate of 9 mm between two steel straps of 5 mm, 207 GPa all, with three rows of 14 mm titanium bolts 60 mm apart both ways, 250 N/mm on it.", False),
    ("A steel plate of 9 mm between two steel straps of 5 mm, 207 GPa all, with three rows of 14 mm bolts 60 mm apart both ways, 250 N/mm on it.", False),
    ("A steel plate of 9 mm between two straps of 5 mm, all three plates 207 GPa, with three rows of 14 mm steel bolts 60 mm apart both ways, 250 N/mm on it.", False),
    ("A steel plate of 9 mm between two steel straps of 5 mm, 207 GPa for all the plates, with three rows of 14 mm steel bolts 60 mm apart both ways, 250 N/mm on it.", False)])
def test_a_modulus_said_of_all_of_it_is_the_bolts_too_and_one_of_the_plates_is_not(words, bolts):
    ask = f"{words} (a) What is the stiffness of a bolt? (b) Write the joint's stiffness matrix."
    checked = bp.check_bolted_plan(plan(step("describe", words.split(",")[0].split(" with")[0], OF_ALL, True),
                                        step("answer", "Write the joint's stiffness matrix", question="What is the stiffness of a bolt and the joint's stiffness matrix?", asks="movement")), ask, {})
    assert not checked.reasons, checked.reasons
    found = bp.worked({}, checked.steps)
    assert (found["missing"] == []) is bolts and ("modulus 207.0 GPa" in checked.steps[0]["line"].split("the bolts:")[1]) is bolts
    assert found["table"]["bolt"].get("modulus") == (207000 if bolts else None)
    assert checked.unread == []  # the step's own question asks for the bolt's stiffness, so no line says that the plan leaves it out


def test_a_question_no_step_asks_is_still_named_as_left_out():
    ask = "Three rows of 14 mm bolts join a 9 mm plate to two 5 mm straps, 60 mm apart both ways, 250 N/mm, all 207 GPa. What is the weight of a bolt? What load does each bolt carry?"
    checked = bp.check_bolted_plan(plan(step("describe", "Three rows of 14 mm bolts join a 9 mm plate to two 5 mm straps", OF_ALL, True),
                                        step("answer", "What load does each bolt carry", question="What load does each bolt carry?", asks="bolts")), ask, {})
    assert checked.reasons or any("weight" in words["quote"] for words in checked.unread)


SKIN = [said("kind", "patch"), said("shear", "single"), said("members.inner.name", "skin"), said("members.inner.material", "metal"), said("members.inner.thickness", "2.2", "mm"), said("layout.width", "180", "mm"),
        said("patch.hole_diameter", "45", "mm"), said("members.inner.modulus", "73", "GPa"), said("members.inner.tension_strength", "430", "MPa"), said("members.inner.bearing_strength", "790", "MPa"),
        said("bolt.diameter", "5", "mm"), said("bolt.modulus", "114", "GPa"), said("bolt.shear_strength", "640", "MPa"), said("members.outer.material", "metal")]
SKIN_ASK = ("Lay out a bolted patch for a skin of aluminium 2.2 mm thick and 180 mm wide with a 45 mm hole, 73 GPa, 430 MPa in tension, 790 MPa in bearing. Use 5 mm titanium bolts, 114 GPa, 640 MPa in shear. "
            "{} It may be 250 mm long at most. What load does it hold?")


def laid_out(words: str, *cases: dict):
    ask = SKIN_ASK.format(words)
    return bp.check_bolted_plan(plan(step("describe", "a skin of aluminium 2.2 mm thick and 180 mm wide with a 45 mm hole", SKIN, True),
                                     step("design", "Lay out a bolted patch", [said("design.longest", "250", "mm")], cases=list(cases)),
                                     step("answer", "What load does it hold?", question="What load does it hold?", asks="failure")), ask, {})


@pytest.mark.parametrize("words", ["The patch is aluminium like the skin, 2, 2.4 or 3 mm thick, on one side.", "The patch is of the same alloy, 2, 2.4 or 3 mm thick, on one side.",
                                   "A patch on one side of the skin's own material, 2, 2.4 or 3 mm thick."])
def test_a_patch_like_the_skin_has_the_skins_values_and_the_plan_shows_them_and_the_sizes(words):
    checked = laid_out(words, {"name": "", "stated": [said("members.outer.thickness", size, "mm") for size in ("2", "2.4", "3")]})
    assert not checked.reasons, checked.reasons
    patch = checked.steps[0]["line"].split("the patch: ")[1]
    assert all(value in patch for value in ("73.0 GPa", "430 MPa", "790 MPa")) and "2, 2.4 or 3 mm thick" in checked.steps[1]["line"]
    found = bp.worked({}, checked.steps)
    assert found["missing"] == [] and found["table"]["members"]["outer"]["modulus"] == 73000 and len(found["compared"][2]["options"]) == 3


@pytest.mark.parametrize("words", ["The patch is steel, 2, 2.4 or 3 mm thick, on one side.", "The patch is aluminium of the same thickness as the skin or 2, 2.4 or 3 mm, on one side.",
                                   "The patch is not like the skin, 2, 2.4 or 3 mm thick. The bolts are of the same material."])
def test_a_patch_not_said_to_be_like_the_skin_is_asked_about(words):
    checked = laid_out(words, {"name": "", "stated": [said("members.outer.thickness", size, "mm") for size in ("2", "2.4", "3")]})
    assert not checked.reasons, checked.reasons
    assert bp.worked({}, checked.steps)["missing"] and "GPa" not in checked.steps[0]["line"].split("the patch: ")[1]


def test_of_two_materials_on_offer_only_the_one_like_the_skin_takes_its_values():
    words = "The patch is either aluminium like the skin, 2.4 mm, or titanium, 116 GPa, 900 MPa in tension and 1350 MPa in bearing, 1.6 mm."
    titanium = [said("members.outer.thickness", "1.6", "mm"), said("members.outer.modulus", "116", "GPa"), said("members.outer.tension_strength", "900", "MPa"), said("members.outer.bearing_strength", "1350", "MPa")]
    checked = laid_out(words, {"name": "aluminium like the skin", "stated": [said("members.outer.material", "metal"), said("members.outer.thickness", "2.4", "mm")]}, {"name": "titanium", "stated": titanium})
    assert not checked.reasons, checked.reasons
    found = bp.worked({}, checked.steps)
    assert found["missing"] == [] and {option["name"] for option in found["compared"][2]["options"]} == {"aluminium like the skin", "titanium"}
    # where the other one leaves out a strength, it is asked for and never taken from the skin
    short = laid_out(words, {"name": "aluminium like the skin", "stated": [said("members.outer.thickness", "2.4", "mm")]}, {"name": "titanium", "stated": titanium[:2]})
    assert "strength of the patch" in " ".join(bp.worked({}, short.steps)["missing"])


@pytest.mark.parametrize("change, word", [
    (lambda args: args["cases"][1]["stated"].append(said("members.outer.thickness", "4.1", "mm")), "option 2: 4.1"),
    (lambda args: args["stated"].append(said("layout.pitch", "40", "mm")), "not a path a design is held to"),
    (lambda args: args["stated"].append(said("design.aim", "prettiest")), "strongest, lightest")])
def test_a_design_of_values_the_sentence_does_not_write_is_refused(change, word):
    raw = json.loads(json.dumps(DESIGN_PLAN))
    change(raw["steps"][1]["args"])
    assert any(word in reason for reason in bp.check_bolted_plan(raw, DESIGN_ASK, {}).reasons)


# ------------------------------------------------------------------------- only what the answer turns on (ADR-0236 amendment 3)

def test_bolt_loads_given_and_one_plate_alone_ask_for_nothing_more():
    found = bp.check_bolted_plan(LOADS_PLAN, LOADS_ASK, {})
    assert found.reasons == [] and found.steps[0]["line"].endswith("Worked out from your message: 128 mm / 4 = 32 mm")
    report = bp.worked({}, found.steps)["report"]
    assert [round(row["inner"]["bearing"], 1) for row in report["rows"]] == [187.8, 118.4, 142.9] and report["shared"] == "stated"
    assert [row["inner"]["load"] for row in report["rows"]] == pytest.approx([11000 / 32, 6400 / 32, 3500 / 32])


def test_a_question_back_for_a_value_is_sent_back_once_and_the_server_asks_for_what_is_missing(monkeypatch):
    asked = "What are the outer plates' thickness, their modulus and the bolts' modulus?"
    out = bp.check_bolted_plan(plan(question=asked), LOADS_ASK, {})
    assert out.question is None and out.reasons == [planner.VALUES_FIRST]
    choice = "Is the load on half of the joint, or are the straps' loads the whole ones?"  # which of two readings is meant is asked at once
    assert bp.check_bolted_plan(plan(question=choice), LOADS_ASK, {}).question == choice


@pytest.mark.parametrize("ask, entries, share", [
    ("Two rows of three 6 mm rivets in single shear share the load equally. Rivets 300 MPa in shear, 9 kN in all. What is the shear stress in each?",
     [("shear", "single", ""), ("rows.count", "Two", ""), ("rows.all.bolts", "three", ""), ("bolt.diameter", "6", "mm"), ("stiffness.method", "equal", ""), ("bolt.shear_strength", "300", "MPa"), ("applied.force", "9", "kN")], 0.5),
    ("An M10 bolt in double shear carries 20 kN. What is the shear stress in it?", [("shear", "double", ""), ("rows.count", "=1", ""), ("bolt.diameter", "10", "mm"), ("rows.1.bolt_load", "20", "kN")], 1.0),
])
def test_equal_sharing_a_thread_and_a_single_bolt_are_read_as_said(ask, entries, share):
    asked = ask[ask.index("What is the shear"):]
    report = table_of(plan(step("describe", ask.split(" share")[0].split(" carries")[0], [said(*entry) for entry in entries], True), step("answer", asked, question=asked, asks="stress")), ask)["report"]
    assert report["rows"][0]["share"] == pytest.approx(share) and report["rows"][0]["bolt_shear"] > 0


# ------------------------------------------------------------------------- answers that read too strong (ADR-0236 amendment 5)

ENDS_ASK = ("A 6 mm steel plate is lapped on a 9 mm steel plate with one row of 10 mm bolts, 50 mm apart. The 6 mm plate has 13 mm from the holes to its end, the 9 mm one 38 mm. "
            "The plates take 480 MPa in tension and 900 MPa in bearing with no stress concentration (Kt = 1), the bolts 800 MPa in shear. What load does it fail at?")
ENDS = [said("shear", "single"), said("members.inner.thickness", "6", "mm"), said("members.outer.thickness", "9", "mm"), said("members.all.material", "metal"), said("rows.count", "one"),
        said("bolt.diameter", "10", "mm"), said("layout.pitch", "50", "mm"), said("members.inner.edge_distance", "13", "mm"), said("members.outer.edge_distance", "38", "mm"),
        said("members.all.tension_strength", "480", "MPa"), said("members.all.bearing_strength", "900", "MPa"), said("members.all.concentration", "1"), said("bolt.shear_strength", "800", "MPa")]


ENDS_PLAN = plan(step("describe", "A 6 mm steel plate is lapped on a 9 mm steel plate", ENDS, True), step("answer", "What load does it fail at?", question="What load does it fail at?", asks="failure"))


def test_two_plates_with_their_own_ends_are_read_and_shear_out_is_not_passed_over():
    found = table_of(ENDS_PLAN, ENDS_ASK)
    report = found["report"]
    assert report["at_most"] and {entry["member"]: entry["kept"] for entry in report["unchecked"]} == {"inner": False, "outer": True} and report["asks"] == ["the shear strength of the plate the load comes in through"]
    then = "The plates take 290 MPa in shear. What load does it fail at now?"
    told = table_of(plan(step("describe", "The plates take 290 MPa in shear", [said("members.all.shear_strength", "290", "MPa")], False),
                         step("answer", "What load does it fail at now?", question="What load does it fail at now?", asks="failure")), then, found["table"])["report"]
    assert told["failure"]["mode"] == "shear_out" and told["failure"]["load"] == pytest.approx(2 * 6 * (13 - 5) * 290 / 50) and told["failure"]["load"] < report["failure"]["load"] and "at_most" not in told


def test_a_total_force_said_first_stays_when_the_width_is_changed_in_the_next_message():
    ask = "An 8 mm steel plate sits between two 5 mm ones, 180 mm wide, two rows of 3 bolts of 12 mm, 50 mm between rows. All steel, 206 GPa. It is pulled with 150 kN. What does each bolt carry?"
    first = plan(step("describe", "An 8 mm steel plate sits between two 5 mm ones", [
        said("shear", "double"), said("members.inner.thickness", "8", "mm"), said("members.outer.thickness", "5", "mm"), said("members.all.modulus", "206", "GPa"), said("layout.width", "180", "mm"),
        said("rows.count", "two"), said("rows.all.bolts", "3"), said("bolt.diameter", "12", "mm"), said("rows.all.spacing", "50", "mm"), said("applied.force", "150", "kN")], True),
        step("answer", "What does each bolt carry?", question="What does each bolt carry?", asks="bolts"))
    found = table_of(first, ask)
    then = "Make it 120 mm wide. What does each bolt carry now?"
    narrow = table_of(plan(step("describe", "Make it 120 mm wide", [said("layout.width", "120", "mm")], False),
                           step("answer", "What does each bolt carry now?", question="What does each bolt carry now?", asks="bolts")), then, found["table"])
    for one in (found, narrow):
        assert sum(row["bolt_load"] * row["bolts"] for row in one["report"]["rows"]) == pytest.approx(150000)
    assert bp.bolted_view(then, found["table"])["joint"]["applied"] == {"force": "150000 N"}  # the model sees a total force, not a load it would have to scale


def test_a_choice_is_asked_for_in_words_that_read():
    assert planner.asks_for(["whether the bolts are in single shear or double shear"]) == "Can you tell me whether the bolts are in single shear or double shear?"
    assert planner.asks_for(["the pitch", "whether it is single"]) == "What is the pitch, and can you tell me whether it is single?"


def hole_plan(ask, *entries, tool="describe"):
    return plan(step(tool, ask, list(entries), **({"question": ask} if tool == "compare" else {})))


SIX = said("bolt.diameter", "6", "mm")


@pytest.mark.parametrize("ask, holes, used", [
    ("Fit 6 mm bolts without redrilling", "kept", "kept"), ("Put 6 mm bolts through the holes we have", "kept", "kept"), ("Use 6 mm bolts in the same holes", "kept", "kept"),
    ("Use 6 mm bolts and drill new holes for them", "new", "new"), ("Keep the hole clearance and use 6 mm bolts", "new", "new"),
    # the model says nothing of holes the sentence speaks of, or says they are new where none is drilled: both are worked, and the weaker counts
    ("Fit 6 mm bolts without redrilling", None, "open"), ("Put 6 mm bolts through the holes we have", None, "open"), ("Fit 6 mm bolts without redrilling", "new", "open"), ("Use 6 mm bolts, don't drill new holes", "new", "open"),
    # the sentence says nothing of the holes: what the model says of them is not the engineer's
    ("Use 6 mm bolts", None, "open"), ("Use 6 mm bolts", "new", "open"), ("Use 6 mm bolts", "kept", "open")])
def test_another_bolt_goes_in_the_holes_the_sentence_says_and_else_in_the_weaker(ask, holes, used):
    table = table_of(HOLES_PLAN, HOLES_ASK)["table"]
    checked = bp.check_bolted_plan(hole_plan(ask, SIX, *([said("bolt.holes", holes)] if holes else [])), ask, table)
    line = {"kept": "in the 8.3 mm holes there are", "new": "in new holes of 6.3 mm, the clearance as before", "open": "in the 8.3 mm holes there are or in new ones of 6.3 mm, whichever is weaker, as it is not clear whether the holes stay"}[used]
    assert checked.steps[0]["line"] == f"Change the joint: the bolts: diameter 6 mm, {line}. The bolts' shear strength of 690 MPa stays as given before"
    found = bp.worked(table, checked.steps)
    load = {hole: bp.worked(table, bp.check_bolted_plan(hole_plan(f"Use 6 mm bolts in {hole} mm holes", SIX, said("bolt.hole_diameter", hole, "mm")), f"Use 6 mm bolts in {hole} mm holes", table).steps)["report"]["failure"]["load"] for hole in ("8.3", "6.3")}
    assert found["report"]["failure"]["load"] == pytest.approx({"kept": load["8.3"], "new": load["6.3"], "open": min(load.values())}[used])
    assert found["report"]["holes"]["said"] is (used != "open")
    assert "hole_other" not in bp.bolted_view("What next?", found["table"])["joint"]["bolt"]


def test_bolts_compared_or_found_go_in_the_holes_the_sentence_says():
    table = table_of(HOLES_PLAN, HOLES_ASK)["table"] | {"applied": {"load": 300.0}}
    ask, eight = "Which is best in the same holes, 6 or 8 mm bolts?", said("bolt.diameter", "8", "mm")
    compared = bp.check_bolted_plan(hole_plan(ask, SIX, eight, said("bolt.holes", "kept"), tool="compare"), ask, table)
    assert compared.steps[0]["line"] == "Compare the bolts' diameter: 6 mm, 8 mm, in the holes there are. The bolts' shear strength of 690 MPa stays as given before" and bp.worked(table, compared.steps)["compared"][1]["rows"][0]["holes"]["is"] == "kept"
    unsaid = bp.check_bolted_plan(hole_plan(ask, SIX, eight, tool="compare"), ask, table)
    assert "8 mm, in the holes there are and in new ones, whichever is weaker. The bolts' shear" in unsaid.steps[0]["line"]
    for ask, holes, line in (("What is the smallest bolt I can put in the same holes?", "kept", ", in the holes there are"), ("What is the smallest bolt I can put in the same holes?", None, ", in the holes there are and in new ones, whichever is weaker"),
                             ("What bolt diameter do I need?", None, "")):
        sized = bp.check_bolted_plan(hole_plan(ask, said("bolt.diameter", "needed"), *([said("bolt.holes", holes)] if holes else []), tool="compare"), ask, table)
        assert sized.steps[0]["line"] == f"Find the bolts' diameter needed for the load{line}", (sized.reasons, ask)
        found = bp.worked(table, sized.steps)["compared"][1]
        assert found["holes"]["is"] == ("kept" if holes else "new") if line != HELD_OPEN else found["value"] > 0


HELD_OPEN = ", in the holes there are and in new ones, whichever is weaker"


def test_a_strength_no_material_has_is_asked_for_again():
    ask = ROW_ASK.replace("640 MPa", "640 GPa")
    odd = bp.check_bolted_plan(with_entry(ROW_PLAN, "bolt.shear_strength", unit="GPa"), ask, {})
    assert odd.steps == [] and odd.asking == "What is the bolts' shear strength (640 GPa is far above any material's)?"


def test_the_load_an_open_layout_carries_may_be_a_total_force_told_either_way():
    asked = table_of(FORCE_PLAN, FORCE_ASK)["compared"][2]
    assert asked["need"]["load"] == pytest.approx(38000 / 140) and asked["need"]["force"] == pytest.approx(38000) and asked["need"]["met"] and asked["aim"] == "lightest"
    raw = json.loads(json.dumps(FORCE_PLAN))
    raw["steps"][0]["args"]["stated"].append(said("applied.force", "38", "kN"))
    raw["steps"][1]["args"]["stated"] = []
    assert table_of(raw, FORCE_ASK)["compared"][2] == asked
    # a load in kN is a force, under whichever name it comes
    for path in ("applied.load", "design.load"):
        named = json.loads(json.dumps(raw if path == "applied.load" else FORCE_PLAN))
        named["steps"][0 if path == "applied.load" else 1]["args"]["stated"][-1]["path"] = path
        assert table_of(named, FORCE_ASK)["compared"][2] == asked


def _forced(where: str, *more, width="applied.width") -> tuple[dict, str]:
    two = where in JOINTS  # the joint's own width is then known, so how many bolts are in it has to be
    ask = f"Two 4 mm plates lapped by one row of {'two ' if two else ''}8 mm bolts 40 mm apart, 600 MPa in shear, carry {where}. Does it hold?"
    return plan(step("describe", ask.partition(". ")[0], [said("shear", "single"), said("members.all.thickness", "4", "mm"), said("rows.count", "one"), said("bolt.diameter", "8", "mm"), said("layout.pitch", "40", "mm"),
                                                          said("bolt.shear_strength", "600", "MPa"), said("applied.force", "30", "kN"), said(width, "100", "mm"), *([said("rows.all.bolts", "two")] if two else []), *more], True),
                step("answer", "Does it hold?", question="Does it hold?", asks="failure")), ask


# What a force's width is: said to be each strip's, said to be the joint's, or neither, which no list of wordings settles (the second look's).
STRIPS = ("30 kN on every 100 mm of width", "30 kN per 100 mm", "30 kN on a 100 mm strip", "30 kN on 100 mm of the width")
JOINTS = ("30 kN, the plates being each 100 mm wide", "30 kN with 2 bolts in each row and a lap 100 mm wide", "30 kN on a joint 100 mm wide", "30 kN on the 100 mm wide lap", "30 kN over its width of 100 mm")
UNCLEAR = ("30 kN on a strip 100 mm wide", "30 kN on a strip of 100 mm", "30 kN/100 mm", "30 kN in each bay of 100 mm", "30 kN on each of the 100 mm bays", "30 kN per bay, a bay being 100 mm", "30 kN on 100 mm of the joint",
           "30 kN on a representative 100 mm width", "30 kN on 100 mm", "30 kN on each 100 mm wide plate", "30 kN, taken on a 100 mm unit width", "30 kN on a 100 mm wide section of plate", "30 kN on a 100 mm wide piece of the skin", "30 kN on a 100 mm length of joint",
           "30 kN on a portion of plate 100 mm wide")
WIDER = "Make the joint 400 mm wide with 10 bolts in each row"  # a width and a spacing alone leave the number of bolts open (amendment 14)
WIDE = [said("layout.width", "400", "mm"), said("rows.all.bolts", "10")]


@pytest.mark.parametrize("where", [*STRIPS, *JOINTS, *UNCLEAR])
def test_a_force_with_a_width_is_the_joints_or_each_strips_or_asked_about(where):
    raw, ask = _forced(where)
    first = table_of(raw, ask)
    assert first["report"]["at"]["load"] == pytest.approx(300)  # whichever it is, at that width
    line = bp.check_bolted_plan(raw, ask, {}).steps[0]["line"].replace("30.0", "30").split("; ")
    assert ("the load: 30 kN on each 100 mm of width (300 N/mm on the whole joint)" if where in STRIPS else "the load: 30 kN in all" if where in JOINTS else "the load: 30 kN on 100 mm of width") in line
    change = plan(step("describe", WIDER, WIDE))
    after = table_of(change, WIDER, first["table"])
    if where in UNCLEAR:
        assert after["report"] is None and after["question"] == "Can you tell me whether the 30 kN is on the whole joint or on each 100 mm of its width?"
    else:
        assert after["report"]["at"]["load"] == pytest.approx(300 if where in STRIPS else 75)


@pytest.mark.parametrize("answer, stated, load", [
    ("on the whole joint", [], 75), ("each 100 mm", [], 300), ("Every 100 mm of it", [said("applied.width", "100", "mm")], 300),
    ("It is all on the joint", [said("applied.width_is", "joint")], 75), ("a strip's", [said("applied.width_is", "strip")], 300)])
def test_the_question_is_answered_once(answer, stated, load):
    """The page sends the answer after the message it completes, with the joint as it stood."""
    raw, ask = _forced("30 kN on a strip 100 mm wide")
    first = table_of(raw, ask)["table"]
    whole = f"{WIDER}. {answer}"
    after = table_of(plan(step("describe", WIDER, [*WIDE, *stated])), whole, first)
    assert after["report"]["at"]["load"] == pytest.approx(load) and "strip" not in after["table"]["applied"]


WHOSE = "Can you tell me whether the 30 kN is on the whole joint or on each 100 mm of its width?"


@pytest.mark.parametrize("message, stated", [
    ("Thanks. The whole joint is 400 mm wide.", [said("layout.width", "400", "mm")]), ("Will it still hold? The entire plate is 400 mm wide.", [said("layout.width", "400", "mm")]),
    ("Thanks. The total width is 400 mm.", [said("layout.width", "400", "mm")]), ("That is more than we need. Use 2 bolts in each row.", [said("rows.all.bolts", "2")]),
    ("Fewer will do. Use 2 bolts per row on every plate.", [said("rows.all.bolts", "2")])])
def test_a_message_that_answers_nothing_settles_nothing(message, stated):
    """The third look's: "whole" or "each" in the last sentence of any message was taken for the answer to a question nobody had asked."""
    first = table_of(*_forced("30 kN on a strip 100 mm wide"))["table"]
    assert table_of(plan(step("describe", message, stated)), message, first)["question"] == WHOSE


@pytest.mark.parametrize("answer, more, load", [
    # what the force is on, with the force and the joint's width planned again: a strip is the 100 mm it was, never the joint's 400
    ("The 30 kN is on each strip.", ["strip"], 300), ("30 kN on every strip of the width.", ["strip"], 300), ("It is 30 kN per strip.", ["strip"], 300), ("The 30 kN is on each strip.", [], 300),
    ("It is 30 kN per strip.", [], 300), ("It is for each strip that we cut", ["strip"], 300),
    ("The 30 kN is on the whole joint.", ["joint"], 75), ("The 30 kN is on the whole joint.", [], 75), ("30 kN in total", ["joint"], 75), ("In all.", [], 75), ("It was measured last week.", [], None)])
def test_an_answer_that_says_the_force_again_is_an_answer(answer, more, load):
    first = table_of(*_forced("30 kN on a strip 100 mm wide"))["table"]
    ask = f"{WIDER}. {answer}"
    again = [said("applied.force", "30", "kN")] if "30 kN" in answer else []
    raw = plan(step("describe", WIDER, [*again, *WIDE, *(said("applied.width_is", which) for which in more)]))
    after = table_of(raw, ask, first)
    if load is None:
        assert after["question"] == WHOSE
        return
    assert after["report"]["at"]["load"] == pytest.approx(load) and after["table"]["layout"]["width"] == 400
    line = bp.check_bolted_plan(raw, ask, first).steps[0]["line"].replace("30.0", "30")
    if again:
        assert ("the load: 30 kN on each 100 mm of width (300 N/mm on the whole joint)" if load == 300 else "the load: 30 kN in all") in line


def test_a_strip_whose_width_nobody_gives_is_asked_for():
    ask = "Two 4 mm plates lapped by one row of 8 mm bolts 40 mm apart, 600 MPa in shear, carry 30 kN on each strip and are 400 mm wide. Does it hold?"
    raw, _ = _forced("30 kN on each strip and are 400 mm wide", said("applied.width_is", "strip"))
    stated = [entry for entry in raw["steps"][0]["args"]["stated"] if entry["path"] != "applied.width"]
    joint, unsaid = [said("layout.width", "400", "mm")], [entry for entry in stated if entry["path"] != "applied.width_is"]
    for given in (stated, [*stated, *joint], [*unsaid, *joint]):  # said by the model, or by the words alone
        checked = bp.check_bolted_plan(plan(step("describe", ask.partition(". ")[0], given, True), raw["steps"][1]), ask, {})
        assert not checked.steps and checked.asking == "What is the width of each strip the force is on?"


def test_another_force_said_to_be_the_total_is_not_asked_about():
    first = table_of(*_forced("30 kN on a strip 100 mm wide"))["table"]
    for ask in ("Use 120 kN in all", "Use a total force of 120 kN"):
        after = table_of(plan(step("describe", ask, [said("applied.force", "120", "kN")])), ask, first)
        assert after["table"]["applied"] == {"force": 120000.0}


def test_the_model_may_say_which_width_it_is_and_a_strip_put_under_the_joints_width_is_no_joint():
    raw, ask = _forced("30 kN on 100 mm", said("applied.width_is", "strip"))
    assert table_of(raw, ask)["table"]["applied"] == {"load": 300.0}
    raw, ask = _forced("30 kN in each bay of 100 mm", said("applied.width_is", "joint"))  # the sentence speaks against it
    assert table_of(raw, ask)["table"]["applied"] == {"force": 30000.0, "strip": 100.0}
    raw, ask = _forced("30 kN on a strip 100 mm wide", width="layout.width")
    assert table_of(raw, ask)["table"]["applied"] == {"force": 30000.0, "strip": 100.0}
    raw, ask = _forced("30 kN, spread over 100 mm", width="layout.width")
    assert table_of(raw, ask)["table"]["applied"] == {"force": 30000.0, "strip": 100.0}
    raw, ask = _forced("30 kN and is 100 mm wide", width="layout.width")
    assert table_of(raw, ask)["table"]["applied"] == {"force": 30000.0}


def test_fewer_bolts_on_a_plate_of_a_stated_width_carry_the_same_total_force():
    """The second look's: with the bolts counted, the force had become a load per unit width, and half the bolts half the load."""
    ask = "30 kN on the 100 mm wide plate, 4 mm thick, with 4 bolts of 8 mm in one row 25 mm apart, 900 MPa in shear, single shear. Will it hold?"
    raw = plan(step("describe", ask.partition(". ")[0], [said("shear", "single"), said("members.all.thickness", "4", "mm"), said("rows.count", "one"), said("rows.all.bolts", "4"), said("bolt.diameter", "8", "mm"),
                                                         said("layout.pitch", "25", "mm"), said("bolt.shear_strength", "900", "MPa"), said("applied.force", "30", "kN"), said("applied.width", "100", "mm")], True),
               step("answer", "Will it hold?", question="Will it hold?", asks="failure"))
    first = table_of(raw, ask)
    fewer = "Use 2 bolts in each row instead"
    after = table_of(plan(step("describe", fewer, [said("rows.all.bolts", "2")])), fewer, first["table"])
    assert [row["rows"][0]["bolt_load"] for row in (first["report"], after["report"])] == pytest.approx([7500, 15000])


# ------------------------------------------------------------------------------------------- the routes

def a_plan(client, ask: str, bolted: dict | None = None, **headers):
    asked = client.post(BOLTED_PLANS, json={"ask": ask, "bolted": bolted or {}}, headers=headers)
    assert asked.status_code == 200, asked.text
    return asked.json()


@needs_test_database
@pytest.mark.parametrize("name, raw, ask", [("row", ROW_PLAN, ROW_ASK), ("rows", ROWS_PLAN, ROWS_ASK), ("patch", PATCH_PLAN, PATCH_ASK),
                                            ("missing", without(ROW_PLAN, "layout.pitch"), ROW_ASK), ("half", HALF_PLAN, HALF_ASK), ("design", DESIGN_PLAN, DESIGN_ASK), ("loads", LOADS_PLAN, LOADS_ASK), ("ends", ENDS_PLAN, ENDS_ASK), ("holes", HOLES_PLAN, HOLES_ASK), ("force", FORCE_PLAN, FORCE_ASK), ("width", WIDTH_PLAN, WIDTH_ASK), ("last", LAST_PLAN, LAST_ASK)])
def test_a_joint_is_planned_approved_and_worked(joints_api, monkeypatch, name, raw, ask):  # noqa: F811
    model = scripted(monkeypatch, raw)
    client = joints_api.client
    body = a_plan(client, ask)
    assert (body["state"], body["kind"], body["project"], [s["tool"] for s in body["steps"]]) == ("proposed", "bolted", None, [s["tool"] for s in raw["steps"]])
    assert len(model.asked) == 1 and len(calls(joints_api.engine)) == 1 and instructions(model.asked[0]) == bp.SPECIALIST.instructions
    with joints_api.engine.connect() as connection:
        named = connection.execute(text("SELECT planner, planner_version, agents FROM agent_plans WHERE id = :id"), {"id": body["id"]}).one()
    assert tuple(named) == tuple(bp.SPECIALIST.record().values()) and named[0] == "bolted"

    theirs = {access.HEADER: token(email="other@example.com")}
    at = f"{BOLTED_PLANS}/{body['id']}/approve"
    assert client.post(at, json={"bolted": {}, "base": body["base"]}, headers=theirs).status_code == 404
    done = client.post(at, json={"bolted": {}, "base": body["base"]})
    assert done.status_code == 200, done.text
    approved = done.json()
    contract(f"bolted-{name}.json", {"proposed": body, "approved": approved})
    assert approved["plan"]["state"] == "done" and {s["state"] for s in approved["plan"]["steps"]} == {"done"}
    if name == "missing":
        assert approved["report"] is None and approved["question"].endswith("?") and approved["bolted"]["bolt"]["diameter"] == 8
    else:
        assert approved["report"] == json.loads(json.dumps(bolted_report(Bolted(approved["bolted"])))) and approved["missing"] == []
    assert client.post(at, json={"bolted": {}, "base": body["base"]}).status_code == 409, "approved once"
    record = run_of(joints_api.engine, done.headers[RUN_ID_HEADER])
    assert record.endpoint == f"{BOLTED_PLANS}/{{plan_id}}/approve" and "checks" not in record.response


@needs_test_database
def test_a_joint_changed_since_its_plan_is_409(joints_api, monkeypatch):  # noqa: F811
    scripted(monkeypatch, ROW_PLAN)
    client = joints_api.client
    body = a_plan(client, ROW_ASK)
    stale = client.post(f"{BOLTED_PLANS}/{body['id']}/approve", json={"bolted": {"units": "US"}, "base": body["base"]})
    assert stale.status_code == 409 and stale.json()["detail"] == STALE_JOINT
    assert client.post(f"{BOLTED_PLANS}/{uuid.uuid4()}/approve", json={"bolted": {}, "base": body["base"]}).status_code == 404


SIZE_ASK = "How many 6 mm rivets, 260 MPa in shear, does a strap joint need in single shear to pass 21 kN?"
SIZE_PLAN = plan(step("describe", "6 mm rivets, 260 MPa in shear, does a strap joint need in single shear to pass 21 kN", [
                         said("shear", "single"), said("bolt.diameter", "6", "mm"), said("bolt.shear_strength", "260", "MPa"), said("applied.force", "21", "kN")], True),
                 step("compare", "How many 6 mm rivets", [said("rows.all.bolts", "needed")], question="How many rivets does it need?"))


def test_a_size_asked_for_is_found_and_becomes_the_joints():
    """ADR-0236 amendment 4: what the question asks for is not asked back for."""
    checked = bp.check_bolted_plan(SIZE_PLAN, SIZE_ASK, {})
    assert checked.ok, checked.reasons
    assert checked.steps[1]["line"] == "Find how many bolts are needed for the load" and checked.steps[1]["change"] == {"action": "size", "path": "rows.all.bolts"}
    done = bp.worked({}, checked.steps)
    found = done["compared"][2]
    assert found["kind"] == "size" and found["value"] == 3 and not done["missing"]  # 21000 / (260 pi 9) = 2.86
    assert done["report"]["rows"][0]["bolts"] == 3 and done["report"]["failure"]["load"] > 21000
    modulus = plan(SIZE_PLAN["steps"][0], step("compare", "How many 6 mm rivets", [said("bolt.modulus", "needed")], question="How many rivets does it need?"))
    assert any("is not a size worked out from the load" in reason for reason in bp.check_bolted_plan(modulus, SIZE_ASK, {}).reasons)
    unloaded = "How many 6 mm rivets, 260 MPa in shear, does a strap joint need in single shear?"
    lacks = plan(step("describe", "6 mm rivets, 260 MPa in shear, does a strap joint need in single shear", SIZE_PLAN["steps"][0]["args"]["stated"][:3], True), SIZE_PLAN["steps"][1])
    checked = bp.check_bolted_plan(lacks, unloaded, {})
    assert checked.ok, checked.reasons
    assert bp.worked({}, checked.steps)["missing"] == ["the load the joint has to carry"]


def test_the_rows_listed_one_by_one_are_the_count_whether_the_sentence_writes_it_or_not():
    """ADR-0207 amendment 5: "5 kN on the first bolt, 3 kN on the second and 4 kN on the third" is three rows, and nobody is asked how many."""
    ask = "The first bolt takes 5 kN, the second 3 kN and the third 4 kN, one bolt per line, 6 mm, 600 MPa in shear, single shear. What is the shear stress in each?"
    each = [said("shear", "single"), said("rows.all.bolts", "one"), said("rows.1.bolt_load", "5", "kN"), said("rows.2.bolt_load", "3", "kN"), said("rows.3.bolt_load", "4", "kN"),
            said("bolt.diameter", "6", "mm"), said("bolt.shear_strength", "600", "MPa")]
    answer = step("answer", "What is the shear stress in each", asks="stress", question="What is the shear stress in each bolt?")
    for stated in (each, [*each, said("rows.count", "3")]):
        checked = bp.check_bolted_plan(plan(step("describe", "The first bolt takes 5 kN", stated, True), answer), ask, {})
        assert checked.ok, checked.reasons
        assert len(bp.worked({}, checked.steps)["report"]["rows"]) == 3
    wrong = bp.check_bolted_plan(plan(step("describe", "The first bolt takes 5 kN", [*each, said("rows.count", "7")], True), answer), ask, {})
    assert any("7 is not a number the sentence writes" in reason for reason in wrong.reasons)
    gap = [entry for entry in each if entry["path"] != "rows.2.bolt_load"]
    assert planner_kinds.rows_listed("rows", gap) is None and planner_kinds.rows_listed("rows", each[:3]) is None


@pytest.mark.parametrize("count", ["4", "=4", "=2*2", "=2*1", "=4*1"])
def test_a_count_of_bolts_nobody_stated_is_refused_however_it_is_written(count):
    """ADR-0207 amendment 6: 1, 2 and 4 are free in a sum of the sentence's own numbers, and are no count by themselves."""
    ask = "8 mm bolts, 300 MPa in shear, join two plates in single shear in one row. What load do they fail at?"
    stated = [said("shear", "single"), said("bolt.diameter", "8", "mm"), said("bolt.shear_strength", "300", "MPa"), said("rows.count", "one"), said("rows.all.bolts", count)]
    raw = plan(step("describe", "8 mm bolts, 300 MPa in shear, join two plates in single shear in one row", stated, True), step("answer", "What load do they fail at?", question="What load?", asks="failure"))
    assert not bp.check_bolted_plan(raw, ask, {}).ok
    without = plan(step("describe", "8 mm bolts, 300 MPa in shear, join two plates in single shear in one row", stated[:-1], True), raw["steps"][1])
    assert bp.worked({}, bp.check_bolted_plan(without, ask, {}).steps)["question"] == "How many bolts are there?"


def test_a_force_on_each_bolt_in_a_row_is_no_load_per_inch():
    ask = "The bolts of two rows carry 5 kN each in the first row and 3 kN each in the second, 6 mm bolts. The plate is 4 mm thick and 500 MPa in bearing. What is the margin of safety?"
    stated = [said("rows.count", "two"), said("rows.1.bolt_load", "5", "kN"), said("rows.2.bolt_load", "3", "kN"), said("bolt.diameter", "6", "mm"),
              said("members.inner.thickness", "4", "mm"), said("members.inner.bearing_strength", "500", "MPa")]
    checked = bp.check_bolted_plan(plan(step("describe", "The bolts of two rows carry 5 kN each in the first row", stated, True), step("answer", "What is the margin of safety?", question="What is the margin?", asks="failure")), ask, {})
    assert checked.ok, checked.reasons


def test_a_count_is_asked_for_in_words_a_person_would_use():
    from anisotropy_api.planner import asks_for
    assert asks_for(["how many bolts each row has across the width"]) == "How many bolts does each row have across the width?"
    assert asks_for(["how many bolts each row has"]) == "How many bolts does each row have?"
    assert asks_for(["how many rows of bolts there are"]) == "How many rows of bolts are there?"
    assert asks_for(["how many rows of bolts there are on each side of the hole"]) == "How many rows of bolts are there on each side of the hole?"
