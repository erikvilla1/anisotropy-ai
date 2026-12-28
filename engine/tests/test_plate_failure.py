"""The load that breaks an adherend of a lap (ADR-0130 amendment 6, ADR-0184 amendment 28), checked by other routes than the engine's own:
the lap's two equations shot from its start by Runge-Kutta, a brute search along the lap, and two published cases."""

import random

import numpy as np
import pytest

from anisotropy_engine.joint import describe_joint, described_words, joint_from_dict, joint_report
from anisotropy_engine.repair.plate_failure import Strength, break_load, unstated, whole_load, worst_stress
from anisotropy_engine.repair.step_lap import Adhesive, Step, elastic_range, long_overlap_strength, step_lap, with_temperature
from anisotropy_engine.repair.yielding_lap import failure_lap, yielding_lap
from anisotropy_engine.units import INCH, LBF, PSI

GLUE = Adhesive(800e6, 0.2e-3, 40e6, 0.6)
STEPS = [Step(15e-3, 1e-3, 60e9, 3e-3, 70e9), Step(15e-3, 2e-3, 60e9, 2e-3, 70e9), Step(15e-3, 3e-3, 60e9, 1e-3, 70e9)]
INNER, OUTER = Strength(400e6, 300e6), Strength(330e6, 250e6)


def shot(steps: list[Step], glue: Adhesive, load: float, points: int = 400) -> list[tuple[float, float]]:
    """Each adherend's largest stress over a lap (Pa, signed: inner, outer), with nothing of the engine's: the strain at the lap's start is
    sought by halving until the outer adherend's force, marched by Runge-Kutta, ends as the whole load."""

    def march(g: float) -> tuple[float, list]:
        n, seen = 0.0, []
        for step in steps:
            h, eta = step.length_m / points, glue.thickness_m
            slopes = lambda g, n, step=step, eta=eta: (  # noqa: E731
                (n / step.outer_stiffness - (load - n) / step.inner_stiffness - step.mismatch) / eta,
                max(-glue.shear_strength_pa, min(glue.shear_strength_pa, glue.shear_modulus_pa * g)))
            seen.append(((load - n) / step.inner_thickness_m, n / step.outer_thickness_m))
            for _ in range(points):
                a1, b1 = slopes(g, n)
                a2, b2 = slopes(g + h / 2 * a1, n + h / 2 * b1)
                a3, b3 = slopes(g + h / 2 * a2, n + h / 2 * b2)
                a4, b4 = slopes(g + h * a3, n + h * b3)
                g, n = g + h / 6 * (a1 + 2 * a2 + 2 * a3 + a4), n + h / 6 * (b1 + 2 * b2 + 2 * b3 + b4)
                seen.append(((load - n) / step.inner_thickness_m, n / step.outer_thickness_m))
        return n, seen

    low, high = -2.0, 2.0
    for _ in range(80):
        middle = (low + high) / 2
        end, seen = march(middle)
        low, high = (middle, high) if end < load else (low, middle)
    return seen


@pytest.mark.parametrize("change_k, sign", [(0.0, 1.0), (0.0, -1.0), (-60.0, 1.0), (-60.0, -1.0)])
def test_each_adherend_breaks_where_a_march_of_the_laps_equations_puts_it(change_k, sign):
    steps = with_temperature(STEPS, [2e-6] * 3, [23e-6] * 3, change_k)
    limit = elastic_range(steps, GLUE).limit(sign)
    for column, (side, strength) in enumerate((("inner", INNER), ("outer", OUTER))):
        found = break_load(steps, GLUE, side, strength, sign, yields=True)
        assert found.load_n_per_m * sign > limit and not found.beyond  # the adhesive has yielded by then
        ratios = [abs(row[column]) / strength.of(row[column]) for row in shot(steps, GLUE, found.load_n_per_m)]
        assert max(ratios) == pytest.approx(1.0, rel=1e-3)


def test_no_load_below_the_one_found_breaks_an_adherend_of_any_lap():
    draw = random.Random(11)
    inside = 0
    for case in range(60):
        steps = [Step(draw.uniform(4e-3, 25e-3), draw.uniform(0.5e-3, 4e-3), draw.uniform(20e9, 200e9), draw.uniform(0.5e-3, 4e-3), draw.uniform(20e9, 200e9)) for _ in range(draw.randint(1, 6))]
        glue = Adhesive(draw.uniform(300e6, 1500e6), draw.uniform(0.1e-3, 0.4e-3), draw.uniform(20e6, 50e6), draw.uniform(0.1, 1.0))
        if case % 2:
            steps = with_temperature(steps, [draw.uniform(0, 25e-6)] * len(steps), [draw.uniform(0, 25e-6)] * len(steps), -40.0)
        side, sign = draw.choice(["inner", "outer"]), draw.choice([1.0, -1.0])
        strength = Strength(draw.uniform(50e6, 600e6), draw.uniform(50e6, 600e6))
        held = elastic_range(steps, glue)
        if held is None or held.limit(sign) is None:
            continue

        def most(load, yields, steps=steps, glue=glue, side=side, strength=strength):
            lap = yielding_lap(steps, glue, load) if yields else step_lap(steps, glue, load)
            out = 0.0
            for k, step in enumerate(steps):
                for x in np.linspace(-step.length_m / 2, step.length_m / 2, 201):
                    force = lap.outer_force(k, x) if side == "outer" else load - lap.outer_force(k, x)
                    stress = force / (step.outer_thickness_m if side == "outer" else step.inner_thickness_m)
                    out = max(out, abs(stress) / strength.of(stress))
            return out

        found = break_load(steps, glue, side, strength, sign)  # the bond worked elastic
        inside += found.place.end == "inside"
        assert most(found.load_n_per_m, False) == pytest.approx(1.0, rel=2e-4)
        assert all(most(found.load_n_per_m * share, False) < 1 for share in (0.2, 0.6, 0.999))
        worked = break_load(steps, glue, side, strength, sign, yields=True)
        failure = failure_lap(steps, glue, sign).load_n_per_m
        if worked is None:
            assert most(failure * (1 - 1e-9), True) < 1
        else:
            assert abs(worked.load_n_per_m) <= abs(failure)
            assert most(worked.load_n_per_m, abs(worked.load_n_per_m) > held.limit(sign)) == pytest.approx(1.0, rel=2e-4)
            assert worked.beyond is False and found.beyond is (abs(found.load_n_per_m) > held.limit(sign))
    assert inside  # the largest force inside a step was met too


def test_a_temperature_change_alone_can_put_the_largest_stress_inside_a_step_and_break_an_adherend():
    steps = with_temperature([Step(80e-3, 1e-3, 60e9, 1e-3, 60e9)], [0.0], [25e-6], -100.0)  # the inner one shrinks: pulled inside
    worst = worst_stress(step_lap(steps, GLUE, 0.0), "inner", Strength(400e6))
    assert worst.end == "inside" and abs(worst.x) < 1e-9
    assert worst.stress_pa == pytest.approx(25e-6 * 100 * 30e9, rel=1e-2)  # half the free strain, far from the ends
    broken = break_load(steps, GLUE, "inner", Strength(50e6))
    assert broken.load_n_per_m == 0.0 and broken.place.end == "inside"
    assert unstated(step_lap(steps, GLUE, 0.0), "outer", Strength(400e6)) and not unstated(step_lap(steps, GLUE, 0.0), "inner", Strength(400e6))
    assert worst_stress(step_lap(steps, GLUE, 0.0), "outer", Strength(400e6)) is None  # squeezed, its compression strength not stated


def test_a_doublers_skin_breaks_before_its_bond_as_nasa_cr_112238_works_it():
    """Hart-Smith, NASA CR-112238 (1973), worked example 2: a 0.030 in 7075-T6 skin with a 0.020 in doubler of the same metal, 75 ksi and
    10^7 psi; adhesive 6,000 psi, gp / ge = 20, 6 x 10^4 psi, 0.005 in. The metal gives out with 900 lb/in through the bond, which can take 3,842."""
    skin, doubler = 0.030 * INCH, 0.020 * INCH
    glue = Adhesive(6e4 * PSI, 0.005 * INCH, 6000 * PSI, 20 * 6000 / 6e4)
    lap = [Step(3 * INCH, doubler, 1e7 * PSI, skin, 1e7 * PSI)]
    breaks = whole_load(lap, "inner", Strength(75e3 * PSI))
    assert breaks == pytest.approx(75e3 * 0.030 * LBF / INCH, rel=1e-12)
    bonded = step_lap(lap, glue, breaks, inner_continues=True)  # the skin runs on: half the doubler, to its middle
    worst = worst_stress(bonded, "inner", Strength(75e3 * PSI))
    assert (worst.ratio, worst.step, worst.end) == (pytest.approx(1.0), 0, "start")  # where the skin carries it all
    through_the_bond = bonded.forces[-1]
    assert through_the_bond == pytest.approx(900 * LBF / INCH, rel=0.01)
    # the printed capability is a balanced bond's, (tp / lambda) sqrt(1 + 2 gp / ge) with the printed lambda of 10 per inch
    assert 6000 / 10 * (1 + 2 * 20) ** 0.5 == pytest.approx(3842, rel=1e-3)
    assert through_the_bond < long_overlap_strength(1e7 * PSI * skin, 1e7 * PSI * doubler, glue)


@pytest.mark.parametrize("wet, laminate, patch, glue, printed", [
    (False, (8.1, 101), (7.2, 75), (200, 2.0, 0.28), 1415), (True, (8.5, 93), (7.5, 68), (100, 1.6, 0.30), 1302)])
def test_a_patch_of_one_ply_breaks_at_the_load_the_faas_report_draws(wet, laminate, patch, glue, printed):
    """DOT/FAA/AR-00/46 (2001), Figure 59 and Table 13: an 8-ply laminate, 0.0094 in a ply, joined by one ply of patch on each face, 1 in wide.
    `printed` is read off the calculated curve's flat part, in lbf. Long laps break the patch; the shortest lets go in the adhesive."""
    ply, (g, tp, most) = 0.0094, glue

    def breaks(lap):
        table = {"units": "US", "adherends": {"load_in": {"modulus": laminate[0], "tension_strength": laminate[1]}, "load_out": {"modulus": patch[0], "tension_strength": patch[1]}},
                 "steps": [{"length": lap, "load_in_thickness": 4 * ply, "load_out_thickness": ply}],
                 "adhesives": [{"shear_modulus": g, "thickness": 0.008, "shear_strength": tp, "plastic_strain": most - tp / g}]}
        return joint_report(joint_from_dict(table))["adhesives"][0]["breaks"]

    for lap in (1.0, 2.0, 3.0):
        found = breaks(lap)
        assert found["first"] == "load_out" and found["load"] * 2 == pytest.approx(printed, rel=0.02)  # two faces
        assert found["adherends"]["load_out"]["end"] == "end" and found["missing"] == []
    short = breaks(0.25)
    assert short["first"] == "adhesive" and short["load"] * 2 == pytest.approx(2 * 0.25 * tp * 1000, rel=1e-3)  # yielded all along


# --------------------------------------------------------------------------------------------- the joint's table and its answer


def table(**changed) -> dict:
    data = {"units": "mm-MPa",
            "adherends": {"load_in": {"modulus": 70000, "tension_strength": 400, "compression_strength": 300}, "load_out": {"modulus": 60000, "tension_strength": 500}},
            "steps": [{"length": 15, "load_in_thickness": 3, "load_out_thickness": 1}, {"length": 15, "load_in_thickness": 2, "load_out_thickness": 2},
                      {"length": 15, "load_in_thickness": 1, "load_out_thickness": 3}],
            "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 40, "plastic_strain": 0.6}], "applied": {"load": 300, "width": 25}}
    return data | changed


def answered(data: dict) -> dict:
    return joint_report(joint_from_dict(data))["adhesives"][0]


def test_the_joint_names_what_fails_first_and_the_load_it_fails_at():
    breaks = answered(table())["breaks"]
    row = breaks["adherends"]["load_in"]
    assert breaks["first"] == "load_in" and breaks["load"] == row["load"] < breaks["adherends"]["load_out"]["load"] == pytest.approx(1500)
    assert (row["step"], row["end"], row["x"], row["at"]) == (3, "start", 30, 30) and row["stress"] == pytest.approx(400)
    assert breaks["total"] == pytest.approx(breaks["load"] * 25) and breaks["reserve"]["factor"] == pytest.approx(breaks["load"] / 300)
    assert breaks["missing"] == [] and breaks["direction"] == "tension"
    # a weaker adhesive fails before either adherend, and the load is its own
    weak = answered(table(adhesives=[{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 20, "plastic_strain": 0.1}]))
    assert weak["breaks"]["first"] == "adhesive" and weak["breaks"]["load"] == weak["failure_load"]
    assert weak["breaks"]["adherends"]["load_out"]["load"] is None and weak["breaks"]["adherends"]["load_out"]["checked"]
    # beside it, the load each would break at in a bond that held: the one found with no plastic strain stated (ADR-0238)
    elastic = answered(table(adhesives=[{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 20}]))["breaks"]["adherends"]
    for side, row in weak["breaks"]["adherends"].items():
        assert row["held"] == {key: elastic[side][key] for key in ("load", "step", "end", "x", "at")} and row["held"]["load"] > weak["failure_load"]


def test_with_no_plastic_strain_an_adherend_past_the_elastic_limit_gives_no_failure_load():
    glue = [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 40}]
    answer = answered(table(adhesives=glue))
    breaks = answer["breaks"]
    assert (breaks["load"], breaks["first"], breaks["missing"]) == (None, None, ["plastic_strain"])
    assert breaks["adherends"]["load_in"]["past_limit"] and breaks["adherends"]["load_in"]["load"] > answer["elastic_limit_load"]
    # an adherend that breaks with the adhesive still elastic needs nothing more of the adhesive
    brittle = table(adhesives=glue)
    brittle["adherends"]["load_in"]["tension_strength"] = 100
    answer = answered(brittle)
    assert answer["breaks"]["first"] == "load_in" and answer["breaks"]["load"] < answer["elastic_limit_load"] and answer["breaks"]["missing"] == []
    assert answered(table(adhesives=[{"shear_modulus": 800, "thickness": 0.2}]))["breaks"]["missing"] == ["shear_strength"]


def test_a_load_in_compression_is_held_against_the_compression_strengths_and_what_is_not_stated_is_said():
    breaks = answered(table(applied={"load": -300}))["breaks"]
    assert breaks["direction"] == "compression" and breaks["load"] == pytest.approx(3 * 300 * min(1, breaks["load"] / 900))
    assert breaks["adherends"]["load_in"]["strength"] == 300 and breaks["adherends"]["load_in"]["stress"] == pytest.approx(-300)
    assert breaks["adherends"]["load_out"] == {"checked": False} and breaks["missing"] == ["load_out"]


def test_the_change_of_temperature_is_in_the_load_and_one_that_yields_the_bond_is_not_worked():
    warm = table(temperature={"change": -60})
    for side, value in (("load_in", 23e-6), ("load_out", 2e-6)):
        warm["adherends"][side] = warm["adherends"][side] | {"thermal_expansion": value}
    assert answered(warm)["breaks"]["load"] < answered(table())["breaks"]["load"]
    warm["temperature"] = {"change": -300}
    assert answered(warm)["breaks"]["not_worked"] == "temperature"


def test_strengths_leave_every_other_number_as_it_was_and_a_shear_load_leaves_them_unchecked():
    plain = table()
    for row in plain["adherends"].values():
        for key in ("tension_strength", "compression_strength"):
            row.pop(key, None)
    before, after = joint_report(joint_from_dict(plain)), joint_report(joint_from_dict(table()))
    assert "breaks" not in before["adhesives"][0]
    after["adhesives"][0].pop("breaks")
    assert before == after
    sheared = table(applied={"shear": 100})
    for row in sheared["adherends"].values():
        row["shear_modulus"] = 26000
    assert answered(sheared)["breaks"]["not_worked"] == "shear"


def test_a_description_states_the_strengths_and_a_new_modulus_leaves_them_behind():
    entry = lambda path, value, unit=None: {"path": path, "value": value, "unit": unit}  # noqa: E731
    entries = [entry("adherends.load_in.tension_strength", 60, "ksi"), entry("adherends.load_out.compression_strength", 250, "MPa")]
    out = describe_joint(table(), entries)
    assert out["adherends"]["load_in"]["tension_strength"] == pytest.approx(413.6854376) and out["adherends"]["load_out"]["compression_strength"] == 250
    words = "; ".join(described_words(out, entries))
    assert "the load-in adherend: tension strength 60 ksi (413.685 MPa)" in words and "the load-out adherend: compression strength 250 MPa" in words
    assert describe_joint(out, [entry("adherends.load_in.modulus", 72, "GPa")])["adherends"]["load_in"] == {"modulus": 72000}  # they were the old material's (amendment 49)
    again = describe_joint(out, [entry("adherends.load_in.modulus", 72, "GPa")], keep=True)
    assert again["adherends"]["load_in"] == out["adherends"]["load_in"] | {"modulus": 72000}
    named = describe_joint(out, [entry("adherends.load_in.modulus", 72, "GPa"), entry("adherends.load_in.name", "another metal")])
    assert named["adherends"]["load_in"] == {"modulus": 72000, "name": "another metal"}  # another material keeps nothing of the one before
    with pytest.raises(ValueError, match="tension strength must be a positive"):
        joint_from_dict(table(adherends={"load_in": {"modulus": 7e4, "tension_strength": -4}, "load_out": {"modulus": 7e4}}))
