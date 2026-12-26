"""The bending and the peel of a lap of one bond (ADR-0184 amendment 46), held to Hart-Smith's published formula and charts (NASA CR-112236, 1973),
to Goland and Reissner's limit of a long lap, and to the same equations solved by scipy's boundary value solver, a route that is not the
engine's. Its values against solid models are in fea/tests/test_bent_lap_solid.py and in the decision record."""

import math

import numpy as np
import pytest

from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_engine.repair.bent_lap import BentLap, Sheet, bent_states, even_sheet, loads_reaching
from anisotropy_engine.repair.step_lap import Adhesive

KSI, INCH = 6894757.0, 0.0254


def lap(e_in=70e3, t_in=3.0, e_out=70e3, t_out=3.0, shear=800.0, film=0.2, length=25.0, strength=None, plastic=0.0, tensile=None, strap=False) -> BentLap:
    """In MPa and mm."""
    glue = Adhesive(shear * 1e6, film * 1e-3, None if strength is None else strength * 1e6, plastic)
    return BentLap(even_sheet(t_in * 1e-3, e_in * 1e6), even_sheet(t_out * 1e-3, e_out * 1e6), glue, (3 * shear if tensile is None else tensile) * 1e6, length * 1e-3, strap=strap)


# --- the bending moment -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("load", [10, 50, 100, 200, 300])
def test_the_bending_moment_of_two_alike_adherends_is_hart_smiths_on_a_short_lap(load):
    own = lap()
    states = bent_states(own, load * 1e3)
    along = math.sqrt(load * 1e3 / own.load_in.bend_n_m) * own.length_m / 2
    published = 1 / (1 + along + along**2 / 6)  # equation 39
    for factor in states.factors():
        assert factor[0] == pytest.approx(published, rel=0.005)
    assert states.surfaces_pa(0)[0][0] == pytest.approx(load / 0.003 * 1e3 * (1 + 3 * published * own.offset_m / 0.003), rel=0.005)


def test_the_moment_of_a_long_lap_levels_off_where_goland_and_reissner_put_it():
    # a long lap bends as one plate twice as thick at its ends, eight times as stiff: k goes to 1 / (1 + 2 sqrt(2)), where equation 39 falls to nothing
    factor = bent_states(lap(length=400, film=0.02, shear=2e4, t_in=2, t_out=2), 600e3).factors()[0][0]
    assert factor == pytest.approx(1 / (1 + 2 * math.sqrt(2)), rel=0.04)  # a little under: the adhesive gives


# --- published strengths ----------------------------------------------------------------------------------------------

# NASA CR-112236, Table I and Figure 17: 7075-T6 (10,300 ksi, yielding at 70 ksi) and its ductile adhesive (6 ksi in shear, 0.005 in, 500 ksi across the
# bondline, 10 ksi of peel). The chart's joint efficiency, the load over the adherend's yield load, read off it to about 0.005.


def metal(thickness: float, ratio: float) -> BentLap:
    t = thickness * INCH
    modulus = 10300 * KSI
    alloy = Sheet(t, modulus * t, modulus * t**3 / 12 / (1 - 0.33**2))  # the report bends its adherends as wide plates
    return BentLap(alloy, alloy, Adhesive(60.3 * KSI, 0.005 * INCH, 6 * KSI), 500 * KSI, ratio * t)


@pytest.mark.parametrize(("ratio", "chart"), [(5, 0.065), (10, 0.080), (15, 0.092)])
def test_thick_metal_laps_peel_apart_at_the_published_efficiency(ratio, chart):
    joint, whole = metal(0.5, ratio), 70 * KSI * 0.5 * INCH
    found = loads_reaching(joint, {"peel": lambda s: s.largest_peel_pa() / (10 * KSI)}, {"peel": whole})["peel"]
    assert found / whole == pytest.approx(chart, rel=0.07)


@pytest.mark.parametrize(("ratio", "chart"), [(5, 0.32), (10, 0.40)])
def test_thin_metal_laps_bend_to_yield_at_the_published_efficiency(ratio, chart):
    joint, whole = metal(0.2, ratio), 70 * KSI * 0.2 * INCH
    found = loads_reaching(joint, {"yield": lambda s: s.surfaces_pa(0)[0] / (70 * KSI)}, {"yield": whole})["yield"]
    assert found / whole == pytest.approx(chart, rel=0.07)


# --- another solver ---------------------------------------------------------------------------------------------------

# The largest shear strain, the largest peel (MPa) and the two adherends' largest moments (N) by scipy.integrate.solve_bvp 1.18 on the same equations
# in the adherends' own deflections, tolerance 1e-6.
SCIPY = [
    ("alike", {}, 300, False, (0.05900359, 63.12384, 301.73438, 301.73438)),
    ("unequal", {"t_in": 2, "e_out": 110e3, "t_out": 4, "length": 30}, 300, False, (0.06332327, 50.66208, 142.35161, 461.96940)),
    ("long", {"t_in": 2, "t_out": 2, "length": 100}, 400, False, (0.05506674, 40.76752, 99.91073, 99.91073)),
    ("soft", {"t_in": 1.5, "e_out": 20e3, "shear": 5, "film": 1, "length": 40}, 100, False, (0.54259828, 1.6134166, 47.88214, 78.22989)),
    ("strap", {"strap": True}, 300, False, (0.11272795, 149.27003, 100.07428, 764.49665)),
    ("yielded", {"strength": 35, "plastic": 0.4}, 500, True, (0.12613741, 96.67562, 445.79385, 445.79385)),
    ("yielded, unequal", {"t_in": 2, "e_out": 150e3, "t_out": 1.2, "film": 0.15, "length": 60, "strength": 35, "plastic": 0.1}, 400, True, (0.08315307, 50.36106, 108.90320, 65.82077)),
]


@pytest.mark.parametrize(("changed", "load", "yields", "found"), [row[1:] for row in SCIPY], ids=[row[0] for row in SCIPY])
def test_the_states_are_those_of_another_solver(changed, load, yields, found):
    states = bent_states(lap(**changed), load * 1e3, yields)
    assert states.settled.all()
    own = (states.largest_strain()[0], states.largest_peel_pa()[0] / 1e6, states.largest_moment(0)[0], states.largest_moment(1)[0])
    assert own == pytest.approx(found, rel=6e-4 if yields else 5e-6)


def test_the_bond_passes_the_whole_load_and_pulls_across_as_much_as_it_pushes():
    states = bent_states(lap(t_in=2, length=30), [50e3, 300e3])
    step = np.diff(states.x)
    added = lambda values: ((values[:, 1:] + values[:, :-1]) / 2 * step).sum(axis=1)  # noqa: E731
    assert list(added(states.shear_pa)) == pytest.approx(list(states.loads), rel=0.01)
    assert np.all(np.abs(added(states.peel_pa)) < 0.02 * added(np.abs(states.peel_pa)))
    assert list(states.forces[1][:, -1]) == pytest.approx(list(states.loads))
    with pytest.raises(ValueError, match="pull"):
        bent_states(lap(), -1e3)


# --- the joint's answer -----------------------------------------------------------------------------------------------


def table(**changed) -> dict:
    plate = {"modulus": 70e3, "tension_strength": 300}
    return {"units": "mm-MPa", "adherends": {"load_in": plate, "load_out": plate}, "steps": [{"length": 25, "load_in_thickness": 3, "load_out_thickness": 3}],
            "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35, "plastic_strain": 0.4}], "applied": {"load": 300}, **changed}


def answer(**changed) -> dict:
    return joint_report(joint_from_dict(table(**changed)))["adhesives"][0]


def test_a_single_lap_says_what_bending_and_peel_do_to_it():
    found = answer()
    bent = found["bending"]
    assert bent["worked"] and bent["offset"] == pytest.approx(3.2)
    assert bent["tensile_modulus"] == {"value": pytest.approx(2400), "stated": False}  # three times the shear modulus: the most it can be
    at = bent["at_load"]
    assert at["load_in"]["factor"] == pytest.approx(0.628, rel=0.002) and at["load_in"]["moment"] == pytest.approx(301.7, rel=0.003)  # N mm per mm
    assert at["load_in"]["surface"] == pytest.approx(100 + 6 * at["load_in"]["moment"] / 9)
    assert at["peel"] == pytest.approx(63.2, rel=0.01)
    # held flat the plates break at 900 N/mm and the adhesive at 875; bent, a plate's surface is at its strength at a third of that
    assert found["breaks"]["load"] == pytest.approx(875)
    assert (bent["first"], bent["load"]) == ("load_in", pytest.approx(298.7, rel=0.002)) or (bent["first"], bent["load"]) == ("load_out", pytest.approx(298.7, rel=0.002))
    assert bent["reserve"]["factor"] < 1
    assert bent["elastic_limit"]["load"] == pytest.approx(215.3, rel=0.002) and found["elastic_limit_load"] == pytest.approx(353.2, rel=0.001)
    assert bent["failure"]["load"] == pytest.approx(875, rel=1e-5)  # yielded from end to end, the bond still carries it all
    assert bent["peel"] == {"checked": False}


def test_a_peel_strength_is_held_against_the_peel():
    glue = {"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35, "plastic_strain": 0.4, "peel_strength": 35, "tensile_modulus": 2160}
    bent = answer(adhesives=[glue], applied={"load": 300, "width": 20})["bending"]
    assert bent["first"] == "peel" and bent["tensile_modulus"] == {"value": pytest.approx(2160), "stated": True}
    load = bent["peel"]["load"]
    assert bent["load"] == load and bent["total"] == pytest.approx(20 * load)
    again = answer(adhesives=[glue], applied={"load": load})["bending"]
    assert again["at_load"]["peel"] == pytest.approx(35, rel=1e-4)
    soft = answer(adhesives=[{"shear_modulus": 0.5, "thickness": 2, "peel_strength": 90}])["bending"]
    assert soft["peel"]["load"] is None and soft["first"] in ("load_in", "load_out")  # never reached while the plates are plates


def test_a_load_past_the_one_the_adhesive_fails_at_has_no_state():
    glue = {"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35, "plastic_strain": 0.02}
    bent = answer(adhesives=[glue], applied={"load": 700})["bending"]
    held_flat = answer(adhesives=[glue])["failure_load"]
    assert bent["elastic_limit"]["load"] < bent["failure"]["load"] < 0.95 * held_flat and bent["at_load"] is None  # a brittle adhesive feels the bending


def test_an_adherend_that_is_weak_when_pressed_is_held_to_that_too():
    plate = {"modulus": 70e3, "tension_strength": 300, "compression_strength": 50}
    bent = answer(adherends={"load_in": plate, "load_out": {"modulus": 70e3}})["bending"]
    assert bent["adherends"]["load_out"] == {"checked": False}
    pressed = answer(applied={"load": bent["adherends"]["load_in"]["load"]})["bending"]["at_load"]["load_in"]
    assert 6 * pressed["moment"] / 9 - bent["adherends"]["load_in"]["load"] / 3 == pytest.approx(50, rel=1e-3)


def test_the_joint_read_from_its_other_end_is_the_same():
    one = answer(steps=[{"length": 30, "load_in_thickness": 2, "load_out_thickness": 4}])["bending"]
    other = answer(steps=[{"length": 30, "load_in_thickness": 4, "load_out_thickness": 2}])["bending"]
    assert one["load"] == pytest.approx(other["load"], rel=1e-5) and one["elastic_limit"]["load"] == pytest.approx(other["elastic_limit"]["load"], rel=1e-5)
    assert one["at_load"]["load_in"]["moment"] == pytest.approx(other["at_load"]["load_out"]["moment"], rel=1e-5)


PLY = {"E1": 135e3, "E2": 9e3, "nu12": 0.3, "G12": 5e3, "ply_thickness": 0.25, "layup": "[0/90]3s"}


@pytest.mark.parametrize(("why", "changed"), [
    ("compression", {"applied": {"load": -300}}),
    ("double", {"middle": "load_in"}),
    ("doubler", {"doubler": "load_out"}),
    ("steps", {"steps": [{"length": 12, "load_in_thickness": 3, "load_out_thickness": 1.5}, {"length": 13, "load_in_thickness": 1.5, "load_out_thickness": 3}]}),
    ("short", {"steps": [{"length": 5, "load_in_thickness": 3, "load_out_thickness": 3}]}),
    ("shear", {"adherends": {side: {"shear_modulus": 26e3} for side in ("load_in", "load_out")}, "applied": {"shear": 100}}),
    ("temperature", {"adherends": {"load_in": {"modulus": 70e3, "thermal_expansion": 23e-6}, "load_out": {"modulus": 110e3, "thermal_expansion": 9e-6}}, "temperature": {"change": -50}}),
    ("plies", {"adherends": {"load_in": {"modulus": 70e3}, "load_out": PLY}}),
])
def test_what_is_not_worked_says_why(why, changed):
    assert answer(**changed)["bending"] == {"worked": False, "why": why}


def test_two_steps_alike_are_one_lap_and_the_bending_can_be_left_out():
    half = {"length": 12.5, "load_in_thickness": 3, "load_out_thickness": 3}
    assert answer(steps=[half, half])["bending"]["load"] == pytest.approx(answer()["bending"]["load"], rel=1e-9)
    report = joint_report(joint_from_dict(table()), bending=False)["adhesives"][0]
    assert "bending" not in report and report == {key: value for key, value in answer().items() if key not in ("bending", "bent")}


STRONG = {side: {"modulus": 70e3, "tension_strength": 300} for side in ("load_in", "load_out")}
GLUE = {"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}


def test_the_loads_with_the_bending_in_them_carry_the_names_of_those_without():
    """`bent` (amendment 47): the same keys as the bond held flat, each beside the load stated, and the least of them what fails first."""
    whole = answer(adherends=STRONG, adhesives=[{**GLUE, "plastic_strain": 0.4}], applied={"load": 300})
    bent, bending = whole["bent"], whole["bending"]
    assert bent["elastic_limit_load"] == bending["elastic_limit"]["load"] < whole["elastic_limit_load"]
    assert bent["reserve"]["factor"] == pytest.approx(bent["elastic_limit_load"] / 300)
    assert bent["failure_load"] <= whole["failure_load"] and bent["failure_over_limit"]["factor"] == pytest.approx(bent["failure_load"] / bent["elastic_limit_load"])
    assert bent["breaks"]["first"] in ("load_in", "load_out") and whole["breaks"]["first"] == "adhesive"
    assert bent["breaks"]["load"] == min(bending["adherends"][side]["load"] for side in STRONG) == pytest.approx(298.7, abs=0.5)
    assert bent["breaks"]["missing"] == [] and bent["breaks"]["peel"] == {"checked": False}


def test_past_the_yield_of_an_adhesive_whose_failure_is_not_known_nothing_is_said_to_fail_first():
    weak = answer(adherends={"load_in": {"modulus": 70e3, "tension_strength": 150}, "load_out": {"modulus": 70e3}}, adhesives=[GLUE])["bent"]["breaks"]
    assert (weak["first"], weak["missing"]) == ("load_in", ["load_out"]) and weak["load"] < 215
    strong = answer(adherends=STRONG, adhesives=[GLUE])["bent"]["breaks"]  # its plates' surfaces at 299 N/mm, the adhesive's limit at 215
    assert strong["first"] is None and strong["load"] is None and strong["missing"] == ["plastic_strain"]
    peels = answer(adherends=STRONG, adhesives=[{**GLUE, "peel_strength": 40}])["bent"]["breaks"]
    assert peels["first"] == "peel" and peels["load"] < 215 and peels["adherends"]["load_in"]["load"] > peels["load"]
    unknown = answer(adherends=STRONG, adhesives=[{key: GLUE[key] for key in ("shear_modulus", "thickness")}], applied={"load": 100})["bent"]
    assert unknown["elastic_limit_load"] is None and unknown["breaks"]["first"] is None and unknown["breaks"]["missing"] == ["shear_strength"]


def test_what_the_adhesive_fails_before_has_no_load_and_a_load_past_it_is_said():
    thick = {side: {"modulus": 70e3, "tension_strength": 5000} for side in STRONG}
    bent = answer(adherends=thick, adhesives=[{**GLUE, "plastic_strain": 0.05, "peel_strength": 5000}], applied={"load": 5000})["bent"]
    assert bent["breaks"]["first"] == "adhesive" and bent["breaks"]["load"] == bent["failure_load"] and bent["past_failure"] == 5000
    assert all(bent["breaks"]["adherends"][side]["load"] is None for side in STRONG) and bent["breaks"]["peel"]["load"] is None


def test_two_adhesives_are_set_beside_each_other_with_the_bending_in_them():
    report = joint_report(joint_from_dict(table(adhesives=[GLUE, {**GLUE, "shear_modulus": 300}])))["adhesives"]
    own = [a["bent"]["elastic_limit_load"] for a in report]
    assert [a["bent"]["above_lowest"]["factor"] for a in report] == pytest.approx([value / min(own) for value in own])
