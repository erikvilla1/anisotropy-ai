"""A number is read whole or not at all, and a unit by its own name, before any model or check reads the sentence (ADR-0139 amendment 9,
ADR-0061 amendment 4). Made-up sentences, each checked as its planner reads it: `decimal_points` first, then the plan's checks."""

from __future__ import annotations

from decimal import Decimal

import pytest
from test_joint_planner import checked as checked_joint
from test_joint_planner import plan as joint_plan
from test_joint_planner import said
from test_joint_planner import step as joint_step
from test_part_planner import PANEL_PLAN
from test_part_planner import checked as checked_part
from test_part_planner import plan as part_plan
from test_part_planner import step as part_step
from test_planner import COUPON, PLATE, plan, step

from anisotropy_api import planner
from anisotropy_api.numbers_read import whole_numbers
from anisotropy_api.proposals import unit_named
from anisotropy_api.result_questions import _height


@pytest.mark.parametrize(("written", "read"), [
    ("press it with 1 500 Pa", "press it with 1500 Pa"),
    ("pull with 12\u202f500 N", "pull with 12500 N"),
    ("a load of 1 250.5 N", "a load of 1250.5 N"),
    ("pull with 1 1/2 kN", "pull with 1.5 kN"),
    ("a 1-1/2 in wide strip", "a 1.5 in wide strip"),
    ("a 1½ in wide strip", "a 1.5 in wide strip"),
    ('a hole of 3/8"', 'a hole of 0.375"'),
    ("at x = 20 in / 2", "at x = 10 in"),
    ("a CTE of 5×10⁻⁶ /°C", "a CTE of 5×10^-6 /°C"),
    ("E = 1.2 x 10⁷ psi", "E = 1.2 x 10^7 psi"),
    ("E = 10⁷ psi for both", "E = 10^7 psi for both"),
    ("a CTE of 1.3x10-6 in/in°F", "a CTE of 1.3x10^-6 in/in°F"),
])
def test_a_number_is_closed_up_into_one_that_reads_one_way(written, read):
    assert whole_numbers(written) == read


@pytest.mark.parametrize("sentence", [
    "a 1/3 in hole", "lay it up 0/90 in the first bay", "use [0/90/45] and [45/-45]s", "at 2 500 N loads", "make step 2 150 mm", "each step 2 mm, step 3 1/3 in","100 mm/4 plies",
    "at z = h/4", "a pattern of 3 x 10-12 mm holes", "plies 2 and 3 200 mm long", "the date is 22/12",
])
def test_what_is_not_one_number_is_left_as_written(sentence):
    assert whole_numbers(sentence) == sentence


def test_a_count_or_a_things_number_before_a_fraction_stays_its_own():
    assert whole_numbers("make step 2 1/2 in") == "make step 2 0.5 in"
    assert whole_numbers("make each step 1 1/2 in") == "make each step 1.5 in"
    assert whole_numbers("2 1/4 in holes") == "2 0.25 in holes"


@pytest.mark.parametrize(("written", "name"), [
    ("N/mm²", "MPa"), ("N/mm2", "MPa"), ("N/mm^2", "MPa"), ("kN/mm²", "GPa"), ("N/m²", "Pa"), ("kN/m2", "kPa"), ("kN per square metre", "kPa"),
    ("kilogram-force", "kgf"), ("atmospheres", "atm"), ("kips", "kip"), ("MN", "MN"), ("mN", None), ("mPa", None), ("per °F", "1/degF"), ("in/in°F", "1/degF"), ("x 10^-6 in/in/°F", "1e-6/degF"), ("in/in per deg F", "1/degF"), ("µε/°C", "1e-6/degC"),
    ("microstrain per °C", "1e-6/degC"), ("mm/mm/°C", "1/degC"), ("in", "in"), ("N/mm", "N/mm"), ("kN/m", "kN/m"),
])
def test_a_unit_is_read_by_its_own_name(written, name):
    """A force over an area is the pressure it is by definition; a force over a length stays one; a milli is never read as a mega."""
    assert unit_named(written) == name


def _panel(words: str, **given):
    """The panel's plan with one load said in `words`, checked as the page reads the sentence."""
    sentence = planner.decimal_points(f"Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, {words} and solve")
    return checked_part(part_plan(*PANEL_PLAN["steps"][:2], part_step("force" if "edges" in given else "pressure", planner.decimal_points(words), **given),
                                  part_step("solve", "solve")), sentence)


@pytest.mark.parametrize(("load", "value", "unit", "line"), [
    ("1 1/2 kN", "1.5", "kN", "1.5 kN (1500 N)"), ("2 500 N", "2500", "N", "2500 N"), ("1 kip", "1", "kip", "1 kip (4448.22 N)"),
    ("50 kgf", "50", "kgf", "50 kgf (490.332 N)"), ("0.02 MN", "0.02", "MN", "0.02 MN (20000 N)"),
])
def test_a_parts_force_is_the_one_written(load, value, unit, line):
    out = _panel(f"pull the end at x = 200 with {load}", edges=["end-x-high"], value=value, unit=unit, direction="+x")
    assert out.ok, out.reasons
    assert line in next(s["line"] for s in out.steps if s["tool"] == "force")


@pytest.mark.parametrize(("load", "value", "unit", "line"), [
    ("0.02 N/mm²", "0.02", "N/mm²", "0.02 MPa (20 kPa)"), ("0.02 N/mm2", "0.02", "MPa", "0.02 MPa (20 kPa)"), ("2 kN/m²", "2", "kN/m²", "2 kPa"),
    ("1 500 Pa", "1500", "Pa", "1500 Pa (1.5 kPa)"), ("0.5 atm", "0.5", "atm", "0.5 atm (50.6625 kPa)"),
])
def test_a_parts_pressure_is_the_one_written(load, value, unit, line):
    out = _panel(f"put {load} on W1 pushing on side A", walls=["W1"], value=value, unit=unit, side="side_a")
    assert out.ok, out.reasons
    assert line in next(s["line"] for s in out.steps if s["tool"] == "pressure")


@pytest.mark.parametrize(("load", "value", "unit"), [("1 1/2 kN", "2", "kN"), ("1 1/2 kN", "1", "kN"), ("2 500 N", "500", "N"), ("2 500 N", "2", "N")])
def test_a_piece_of_a_number_is_never_a_load(load, value, unit):
    out = _panel(f"pull the end at x = 200 with {load}", edges=["end-x-high"], value=value, unit=unit, direction="+x")
    assert not out.ok


def test_a_coupons_and_a_plates_sizes_and_pressure_are_read_whole():
    wide = planner.decimal_points("Make the width 1 1/2 in and run it")
    quote = "Make the width 1.5 in"
    assert planner.check_plan(plan(step("size", quote, key="width", value="1.5", unit="in"), step("run", "run it")), wide, COUPON).ok
    assert not planner.check_plan(plan(step("size", quote, key="width", value="2", unit="in"), step("run", "run it")), wide, COUPON).ok
    pressed = planner.decimal_points("Press the face with 0.02 N/mm² and run it")
    out = planner.check_plan(plan(step("pressure", "Press the face with 0.02 N/mm²", region="Face", value="0.02", unit="N/mm²", distribution="uniform"),
                                  step("run", "run it")), pressed, PLATE)
    assert out.ok and "0.02 MPa" in out.steps[0]["line"], (out.reasons, out.steps)


def test_a_joints_load_and_step_are_read_whole():
    for written, path, value, unit, wrong in [("set the load to 1 200 N/mm", "applied.load", "1200", "N/mm", "200"),
                                              ("make each step 1 1/2 in", "steps.all.length", "1.5", "in", "2")]:
        ask = planner.decimal_points(written)
        assert checked_joint(joint_plan(joint_step("describe", ask, stated=[said(path, value, unit)], whole=False)), ask).ok
        assert not checked_joint(joint_plan(joint_step("describe", ask, stated=[said(path, wrong, unit)], whole=False)), ask).ok


def test_a_height_with_a_true_minus_is_below_the_middle():
    height, _ = _height("−h/4", [Decimal(4)])
    assert height is not None and height == _height("-h/4", [Decimal(4)])[0]
