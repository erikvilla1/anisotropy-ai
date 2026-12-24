"""A doubler on an adherend that runs on past both its tips (ADR-0130 amendment 8, ADR-0184 amendment 36), checked by other routes than the
engine's own: the bond's two equations marched from tip to tip by Runge-Kutta, the closed form of one step, and a published worked example."""

import math

import pytest

from anisotropy_engine.joint import MissingValues, describe_joint, described_words, joint_from_dict, joint_report, stated_path
from anisotropy_engine.repair.plate_failure import Strength, taken_load, whole_load
from anisotropy_engine.repair.step_lap import Adhesive, Step, elastic_range, step_constants, step_lap, with_doubler, with_temperature
from anisotropy_engine.repair.yielding_lap import failure_lap, yielding_lap

GLUE = Adhesive(800e6, 0.2e-3, 40e6, 0.6)
STEPS = with_doubler([Step(8e-3, 1e-3, 60e9, 3e-3, 70e9), Step(12e-3, 2e-3, 60e9, 3e-3, 70e9), Step(6e-3, 0.5e-3, 60e9, 2e-3, 70e9)])


def march(steps: list[Step], glue: Adhesive, load: float, strain: float, points: int = 2000) -> tuple[float, float, float]:
    """The doubler's force at its far tip from the adhesive's strain at its first one, marched along the bond; with the largest force it
    carries on the way and the largest strain."""
    n, g, most, strained = 0.0, strain, 0.0, abs(strain)
    for step in steps:
        h = step.length_m / points
        slopes = lambda g, n, step=step: (  # noqa: E731
            (n / step.outer_stiffness - (load - n) / step.inner_stiffness - step.mismatch) / glue.thickness_m,
            max(-glue.shear_strength_pa, min(glue.shear_strength_pa, glue.shear_modulus_pa * g)))
        for _ in range(points):
            a1, b1 = slopes(g, n)
            a2, b2 = slopes(g + h / 2 * a1, n + h / 2 * b1)
            a3, b3 = slopes(g + h / 2 * a2, n + h / 2 * b2)
            a4, b4 = slopes(g + h * a3, n + h * b3)
            g, n = g + h / 6 * (a1 + 2 * a2 + 2 * a3 + a4), n + h / 6 * (b1 + 2 * b2 + 2 * b3 + b4)
            most, strained = max(most, n, key=abs), max(strained, abs(g))
    return n, most, strained


@pytest.mark.parametrize("change_k", [0.0, -60.0])
@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_a_stepped_doublers_bond_is_that_of_its_equations_marched_from_tip_to_tip(sign, change_k):
    steps = with_temperature(STEPS, [2e-6] * 3, [23e-6] * 3, change_k)
    limit = elastic_range(steps, GLUE).limit(sign)
    failed = failure_lap(steps, GLUE, sign)
    assert abs(failed.load_n_per_m) > limit
    for lap in (step_lap(steps, GLUE, sign * limit), yielding_lap(steps, GLUE, sign * (limit + abs(failed.load_n_per_m)) / 2), failed):
        assert lap.forces[0] == 0 and lap.forces[-1] == 0  # both its tips are free
        start = lap.strain(0, -steps[0].length_m / 2) if hasattr(lap, "strain") else lap.shear(0, -steps[0].length_m / 2) / GLUE.shear_modulus_pa
        end, most, strained = march(steps, GLUE, lap.load_n_per_m, start)
        assert end == pytest.approx(0.0, abs=1e-4 * abs(most))
        assert taken_load(lap)[0] == pytest.approx(most, rel=1e-5)
        if lap is failed:
            assert strained == pytest.approx(GLUE.elastic_strain + GLUE.plastic_strain, rel=1e-5)


def test_a_doubler_of_one_step_is_its_closed_form_and_half_of_it_ends_at_a_plane_of_symmetry():
    steps, load = with_doubler([Step(24e-3, 1.5e-3, 60e9, 3e-3, 70e9)]), 5e5
    lam, share = step_constants(steps[0], GLUE, load)
    lap = step_lap(steps, GLUE, load)
    force, step, x = taken_load(lap)
    assert (force, step, x) == (pytest.approx(share * (1 - 1 / math.cosh(lam * 12e-3))), 0, pytest.approx(0, abs=1e-9))
    assert lap.shear_at_ends[0] == pytest.approx([share * lam * math.tanh(lam * 12e-3), -share * lam * math.tanh(lam * 12e-3)])
    half = step_lap([Step(12e-3, 1.5e-3, 60e9, 3e-3, 70e9)], GLUE, load, inner_continues=True)
    assert (half.forces[-1], half.shear_at_ends[0][0]) == (pytest.approx(force), pytest.approx(lap.shear_at_ends[0][0]))
    cut = with_doubler([Step(4e-3, 1.5e-3, 60e9, 3e-3, 70e9)] * 6)  # cut in six, the same bond
    assert step_lap(cut, GLUE, load).forces[3] == pytest.approx(force)
    assert failure_lap(cut, GLUE, 1.0).load_n_per_m == pytest.approx(failure_lap(steps, GLUE, 1.0).load_n_per_m, rel=1e-9)


def test_a_doubler_never_carries_the_whole_load():
    assert whole_load(STEPS, "outer", Strength(300e6), 1.0) is None and whole_load(STEPS, "inner", Strength(300e6), 1.0) == pytest.approx(300e6 * 3e-3)
    with pytest.raises(ValueError, match="all of the load at the lap's end or none"):
        Step(1e-2, 1e-3, 60e9, 1e-3, 60e9, end_share=0.5)


# ----------------------------------------------------------------------------------------------- the joint's table and answer

def nasa(**changed) -> dict:
    """NASA CR-112238 (Hart-Smith, 1973), Example 2: a 0.030 in 7075-T6 skin, 75 ksi and 10^7 psi, with a 0.020 in doubler of the same metal;
    the adhesive 6000 psi, plastic over elastic strain 20, 6 x 10^4 psi, 0.005 in thick."""
    return {"units": "psi", "doubler": "load_out", "adherends": {"load_in": {"modulus": 1e7, "tension_strength": 75e3}, "load_out": {"modulus": 1e7, "tension_strength": 75e3}},
            "steps": [{"length": 4.0, "load_in_thickness": 0.03, "load_out_thickness": 0.02}],
            "adhesives": [{"shear_modulus": 6e4, "thickness": 0.005, "shear_strength": 6000, "plastic_strain": 2.0}], **changed}


def test_a_published_doublers_bond_passes_what_its_report_prints():
    report = joint_report(joint_from_dict(nasa()))
    answer = report["adhesives"][0]
    # the report prints 900 lb/in through the bond as the skin gives out, and 3842 as what the bond can pass before it lets go
    skin = answer["breaks"]["adherends"]["load_in"]
    assert (skin["load"], skin["doubler_load"]) == (pytest.approx(2250), pytest.approx(900, abs=0.5))
    assert answer["at_failure"]["doubler_load"]["load"] == pytest.approx(3842, abs=0.5)
    assert answer["breaks"]["first"] == "load_in" and "whole" in skin and answer["breaks"]["adherends"]["load_out"]["whole"] is None
    assert report["doubler"] == "load_out" and "step_loads" not in answer["at_failure"]  # the bond passes load in and back out over the one step
    assert [row["load_out_force"] for row in answer["at_limit"]["boundaries"]] == [0, 0]


def test_doublers_on_both_faces_take_their_load_together():
    whole = joint_report(joint_from_dict(nasa(middle="load_in", applied={"load": 1000})))["adhesives"][0]
    half = nasa(applied={"load": 500})
    half["steps"] = [{**half["steps"][0], "load_in_thickness": 0.015}]
    one = joint_report(joint_from_dict(half))["adhesives"][0]
    assert whole["at_load"]["doubler_load"]["load"] == pytest.approx(2 * one["at_load"]["doubler_load"]["load"])
    assert whole["failure_load"] == pytest.approx(2 * one["failure_load"])
    with pytest.raises(ValueError, match="runs on in the middle"):
        joint_from_dict(nasa(middle="load_out"))
    with pytest.raises(ValueError, match="stated as the load-out adherend"):
        joint_from_dict(nasa(doubler="load_in"))


def test_a_doubler_is_worked_under_two_loads_and_after_a_temperature_change():
    moduli = {"load_in": {"modulus": 1e7, "shear_modulus": 4e6, "thermal_expansion": 13e-6}, "load_out": {"modulus": 3e7, "shear_modulus": 5e6, "thermal_expansion": 3e-6}}
    both = joint_report(joint_from_dict(nasa(adherends=moduli, applied={"load": 500, "shear": 200})))["adhesives"][0]["at_load"]
    assert both["doubler_load"]["load"] == pytest.approx(500 * 0.6 / 0.9, rel=1e-4) and both["doubler_shear"]["load"] == pytest.approx(200 * 0.1 / 0.22, rel=1e-4)
    del moduli["load_in"]["shear_modulus"], moduli["load_out"]["shear_modulus"]
    cooled = joint_report(joint_from_dict(nasa(adherends=moduli, temperature={"change": -100})))["adhesives"][0]["at_load"]
    # the skin shrinks more than the doubler, which is left pressed: (13 - 3) x 10^-6 x 100 x SoSi / (So + Si)
    assert cooled["doubler_load"]["load"] == pytest.approx(-1e-3 * 6e5 * 3e5 / 9e5, rel=1e-4)


STATED = [("units", "psi", None), ("doubler", "load_out", None), ("adherends.load_in.modulus", 1e7, "psi"), ("adherends.load_out.modulus", 1e7, "psi"),
          ("steps.1.load_in_thickness", 0.03, "in"), ("steps.1.load_out_thickness", 0.02, "in"),
          ("adhesives.1.shear_modulus", 6e4, "psi"), ("adhesives.1.thickness", 0.005, "in"), ("adhesives.1.shear_strength", 6000, "psi")]


def entries(rows) -> list[dict]:
    return [{"path": path, "value": value, "unit": unit} for path, value, unit in rows]


def test_a_doubler_is_stated_in_a_sentence_and_its_length_asked_for():
    assert stated_path("doubler") == ("doubler", None, "doubler")
    with pytest.raises(MissingValues) as missing:
        describe_joint(None, entries(STATED), whole=True)
    assert missing.value.missing == ["the doubler's length"]
    rows = entries([*STATED, ("steps.1.length", 3, "in")])
    table = describe_joint(None, rows, whole=True)
    words = described_words(table, rows)
    assert table["doubler"] == "load_out" and "the doubler: 10^7 psi" in words
    assert "the load-out adherend is a doubler: it ends at both ends of the bond, and the load-in one runs on past both" in words
    lap = describe_joint(table, entries([("doubler", "none", None)]))
    assert "doubler" not in lap and described_words(lap, entries([("doubler", "none", None)])) == ["each adherend ends at the bond"]
    with pytest.raises(ValueError, match="The doubler is the load-out adherend"):
        describe_joint(table, entries([("doubler", "load_in", None)]))
    with pytest.raises(ValueError, match="stated for each of its steps"):
        describe_joint(table, entries([("adherends.load_out.ply_thickness", 0.005, "in"), ("adherends.load_out.plies_per_step", 2, None)]))
