"""Adherends that shear through their thickness (ADR-0130 amendment 4, ADR-0184 amendment 23): the published correction, the lap it gives in
closed form and past its yield, how it stands against a solution in two dimensions, and a joint's answer with it and against the
bondline's thickness."""

import json
import math

import numpy as np
import pytest
from anisotropy_engine.joint import describe_joint, described_words, joint_from_dict, joint_report
from anisotropy_engine.repair.step_lap import Adhesive, Step, step_constants, step_lap, with_adherend_shear
from anisotropy_engine.repair.yielding_lap import failure_lap, yielding_lap

FILM = Adhesive(700e6, 0.15e-3, 35e6, 0.12)
IN, PSI = 0.0254, 6894.757293168


def test_the_handbooks_double_lap_is_softened_as_it_prints():
    """MIL-HDBK-17-3F, volume 3, 6.2.3.4.4: composite adherends 0.1 and 0.2 in thick, the inner one shared by two bonds, a bond 0.01 in thick
    of 150 ksi and transverse shear moduli of 700 ksi lower the largest stress by a factor of 1.56, about 36 %. (The section also prints
    2.48 for the square of that factor, where its own formula gives 2.43 = 1.56^2.)"""
    half = [Step(6 * IN, 0.1 * IN, 20e6 * PSI, 0.2 * IN / 2, 20e6 * PSI)]
    glue = Adhesive(150e3 * PSI, 0.01 * IN)
    soft = with_adherend_shear(half, [700e3 * PSI], [700e3 * PSI])
    factor = step_constants(half[0], glue, 1.0)[0] / step_constants(soft[0], glue, 1.0)[0]
    assert round(factor, 2) == 1.56
    lowered = step_lap(soft, glue, 1.0).peak_shear[0] / step_lap(half, glue, 1.0).peak_shear[0]
    assert round(100 * (1 - lowered)) == 36


def test_one_step_is_the_closed_form_with_the_thicknesses_in_series():
    step, share = Step(0.03, 2.2e-3, 82e9, 2.6e-3, 58e9), 0.3
    soft = with_adherend_shear([step], [4.1e9], [3.7e9], share)
    lap = step_lap(soft, FILM, 1e5)
    k = 1 / (FILM.thickness_m / FILM.shear_modulus_pa + share * (2.2e-3 / 4.1e9 + 2.6e-3 / 3.7e9))
    lam = math.sqrt(k * (1 / (82e9 * 2.2e-3) + 1 / (58e9 * 2.6e-3)))
    outer = 82e9 * 2.2e-3 / (82e9 * 2.2e-3 + 58e9 * 2.6e-3)
    ends = [lam * 1e5 * (mine / math.tanh(lam * 0.03) + (1 - mine) / math.sinh(lam * 0.03)) for mine in (outer, 1 - outer)]
    assert lap.shear_at_ends[0] == pytest.approx(ends, rel=1e-12)
    # the force still passes whole, and with no transverse shear modulus the lap is what it was
    assert lap.forces[-1] == 1e5
    assert step_lap([step], FILM, 1e5).shear_at_ends.max() > lap.shear_at_ends.max()


def test_past_its_yield_the_adherends_part_of_the_slip_holds_and_the_adhesives_strain_goes_on():
    # one uniform step is a lap of a softer adhesive that takes the same plastic strain
    step = [Step(0.02, 2e-3, 60e9, 3e-3, 70e9)]
    soft = with_adherend_shear(step, [4e9], [3e9])
    k = 1 / (FILM.thickness_m / FILM.shear_modulus_pa + soft[0].adherend_m_per_pa)
    lap, alike = failure_lap(soft, FILM), failure_lap(step, Adhesive(k * FILM.thickness_m, FILM.thickness_m, 35e6, 0.12))
    assert lap.load_n_per_m == pytest.approx(alike.load_n_per_m, rel=1e-10)
    assert lap.peak_strain == pytest.approx(FILM.elastic_strain + 0.12, rel=1e-10)
    assert [zone for pair in lap.yielded for zone in pair] == pytest.approx([zone for pair in alike.yielded for zone in pair], rel=1e-9)


def adhesives_strain(slip: float, step: Step) -> float:
    """The adhesive's strain in a slip between the adherends: its strain times its thickness and its stress times the adherends' part."""
    eta, layer = FILM.thickness_m, step.adherend_m_per_pa
    elastic = slip / (eta + FILM.shear_modulus_pa * layer)
    return elastic if abs(elastic) <= FILM.elastic_strain else (slip - math.copysign(FILM.strength * layer, slip)) / eta


def held_stress(strain: float) -> float:
    return max(-FILM.strength, min(FILM.strength, FILM.shear_modulus_pa * strain))


def slopes(slip: float, force: float, step: Step, load: float) -> tuple[float, float]:
    return force / step.outer_stiffness - (load - force) / step.inner_stiffness, held_stress(adhesives_strain(slip, step))


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_a_stepped_lap_past_its_yield_satisfies_its_equations_marched(sign):
    steps = [Step(10e-3, 0.5e-3, 70e9, 3e-3, 55e9), Step(15e-3, 1.5e-3, 70e9, 2e-3, 55e9), Step(20e-3, 2.5e-3, 70e9, 1e-3, 55e9)]
    soft = with_adherend_shear(steps, [4e9, 4e9, 5e9], [3e9, 3e9, 3e9])
    for lap in (failure_lap(soft, FILM, sign), yielding_lap(soft, FILM, 0.8 * failure_lap(soft, FILM, sign).load_n_per_m)):
        load = lap.load_n_per_m
        strain, force, points = lap.strain(0, -steps[0].length_m / 2), 0.0, 4000
        for step in soft:  # the adhesive's strain runs on from one step to the next
            slip, h = strain * FILM.thickness_m + held_stress(strain) * step.adherend_m_per_pa, step.length_m / points
            for _ in range(points):
                a1, b1 = slopes(slip, force, step, load)
                a2, b2 = slopes(slip + h / 2 * a1, force + h / 2 * b1, step, load)
                a3, b3 = slopes(slip + h / 2 * a2, force + h / 2 * b2, step, load)
                a4, b4 = slopes(slip + h * a3, force + h * b3, step, load)
                slip, force = slip + h / 6 * (a1 + 2 * a2 + 2 * a3 + a4), force + h / 6 * (b1 + 2 * b2 + 2 * b3 + b4)
            strain = adhesives_strain(slip, step)
        assert force == pytest.approx(load, rel=2e-5)
        assert strain == pytest.approx(lap.strain(2, steps[2].length_m / 2), rel=2e-4)


def in_two_dimensions(t: float, eta: float, modulus: float, shear: float, glue: float, half: float) -> tuple[np.ndarray, np.ndarray]:
    """The mean shear stress through the bond of two alike adherends under a load of 1 N/m, solved in two dimensions with the
    displacement along the load alone (stretch along x, shear through z): bilinear elements packed at the bond's end, half the
    overlap, the middle turned about itself. Solved column by column."""
    squeeze = lambda n, k: np.tanh(k * np.linspace(0, 1, n + 1)) / math.tanh(k)  # noqa: E731
    beyond = 6 * t
    x = np.concatenate([-beyond + beyond * squeeze(24, 2.5), (half * (1 - squeeze(90, 3.2)[::-1]))[1:]])
    z = np.concatenate([t * squeeze(18, 2.5), t + np.linspace(0, eta, 5)[1:], (t + eta + t * (1 - squeeze(18, 2.5)[::-1]))[1:]])
    n, cut, low = len(z), 24, 18
    # u(-x, -z) = -u(x, z) about the lap's middle: the last column is tied to itself turned over
    diagonal, beside = np.zeros((len(x), n, n)), np.zeros((len(x) - 1, n, n))
    along, across = np.array([[2, -2, -1, 1], [-2, 2, 1, -1], [-1, 1, 2, -2], [1, -1, -2, 2]]) / 6, np.array([[2, 1, -1, -2], [1, 2, -2, -1], [-1, -2, 2, 1], [-2, -1, 1, 2]]) / 6
    for i in range(len(x) - 1):
        for j in range(n - 1):
            if i < cut and j >= low:  # before the bond there is only the adherend the load comes in through
                continue
            e, g = (0.0, glue) if low <= j < low + 4 else (modulus, shear)
            hx, hz = x[i + 1] - x[i], z[j + 1] - z[j]
            k = e * hz / hx * along + g * hx / hz * across
            nodes = [(0, j), (1, j), (1, j + 1), (0, j + 1)]
            for a, (ia, ja) in enumerate(nodes):
                for b, (ib, jb) in enumerate(nodes):
                    if ia == ib:
                        diagonal[i + ia, ja, jb] += k[a, b]
                    elif ia == 0:
                        beside[i, ja, jb] += k[a, b]
    for i in range(cut):  # nodes with nothing there
        diagonal[i][range(low + 1, n), range(low + 1, n)] += 1.0
    force = np.zeros((len(x), n))
    for j in range(low):
        force[0, j:j + 2] -= (z[j + 1] - z[j]) / 2 / t
    # the last column's upper half is minus its lower half turned over: u = T v
    m = (n - 1) // 2
    turn = np.zeros((n, m))
    turn[range(m), range(m)], turn[range(n - 1, m, -1), range(m)] = 1.0, -1.0
    blocks, rights, links = list(diagonal), list(force), list(beside)
    blocks[-1], rights[-1], links[-1] = turn.T @ blocks[-1] @ turn, turn.T @ rights[-1], links[-1] @ turn
    for i in range(1, len(x)):
        carried = np.linalg.solve(blocks[i - 1], np.column_stack([links[i - 1], rights[i - 1]]))
        blocks[i], rights[i] = blocks[i] - links[i - 1].T @ carried[:, :-1], rights[i] - links[i - 1].T @ carried[:, -1]
    u = [np.linalg.solve(blocks[-1], rights[-1])]
    for i in range(len(x) - 2, -1, -1):
        u.insert(0, np.linalg.solve(blocks[i], rights[i] - links[i] @ u[0]))
    u[-1] = turn @ u[-1]
    slip = np.array([column[low + 4] - column[low] for column in u[cut:]])
    return x[cut:], glue * slip / eta


@pytest.mark.parametrize(("bond", "above"), [(0.1e-3, 1.7), (0.3e-3, 1.3)])
def test_against_two_dimensions_it_holds_away_from_the_ends_and_the_two_answers_bound_the_peak(bond, above):
    t, half = 2e-3, 15e-3
    x, stress = in_two_dimensions(t, bond, 60e9, 4e9, 1.0e9, half)
    assert np.trapezoid(stress, x) == pytest.approx(0.5, rel=1e-3)  # half the load over half the overlap
    step, glue = [Step(2 * half, t, 60e9, t, 60e9)], Adhesive(1.0e9, bond)
    soft, plain = step_lap(with_adherend_shear(step, [4e9], [4e9]), glue, 1.0), step_lap(step, glue, 1.0)
    at = lambda lap, d: lap.shear(0, d - half)  # noqa: E731
    peak = float(abs(stress[0]))
    assert at(soft, 0) < peak < at(plain, 0)
    assert peak / at(soft, 0) == pytest.approx(above, abs=0.05)
    for d in (t, 4 * t, half):  # from one thickness in, the lap with the adherends' shear is the nearer of the two
        here = float(np.interp(d, x, np.abs(stress)))
        assert at(soft, d) == pytest.approx(here, rel=0.16) and abs(at(soft, d) - here) < abs(at(plain, d) - here) / 2


# -------------------------------------------------------------------------------------------------------- the joint's answer

WEB = {"load_in": {"modulus": 60000, "transverse_shear_modulus": 4000}, "load_out": {"modulus": 60000, "transverse_shear_modulus": 4000}}


def joint(**changed) -> dict:
    data = {"units": "mm-MPa", "adherends": WEB, "steps": [{"length": 30, "load_in_thickness": 2, "load_out_thickness": 2.5}],
            "adhesives": [{"shear_modulus": 700, "thickness": 0.15, "shear_strength": 35}], "applied": {"load": 200}}
    data.update(changed)
    return data


def answer(**changed) -> dict:
    return joint_report(joint_from_dict(joint(**changed)))["adhesives"][0]


def test_the_answer_is_worked_with_the_shear_and_says_what_it_would_be_without_it_and_with_the_other_share():
    found = answer()
    through = found["transverse"]
    plain = answer(adherends={"load_in": {"modulus": 60000}, "load_out": {"modulus": 60000}})
    assert through["share"] == pytest.approx(1 / 3) and through["other"]["share"] == 0.25
    assert through["with"]["peak"] == pytest.approx(found["at_load"]["peak_shear"]["value"], rel=1e-12)
    assert through["with"]["limit"] == pytest.approx(found["elastic_limit_load"], rel=1e-12)
    assert through["without"]["peak"] == pytest.approx(plain["at_load"]["peak_shear"]["value"], rel=1e-12)
    assert through["without"]["limit"] == pytest.approx(plain["elastic_limit_load"], rel=1e-12)
    assert "transverse" not in plain and "bondline" not in plain
    assert through["with"]["ratio"] < through["other"]["ratio"] < through["without"]["ratio"] == 1
    assert through["without"]["over_average"] == pytest.approx(plain["at_load"]["peak_shear"]["value"] / (200 / 30), rel=1e-12)
    other = answer(transverse={"share": 0.25})["transverse"]
    assert other["with"]["peak"] == pytest.approx(through["other"]["peak"], rel=1e-12) and other["other"]["share"] == pytest.approx(1 / 3)


def test_each_adhesive_is_worked_at_each_bondline_thickness_asked():
    rows = answer(bondline={"from": 0.05, "to": 1.0, "count": 5})["bondline"]
    assert [row["thickness"] for row in rows] == pytest.approx([0.05 * 20 ** (k / 4) for k in range(5)])
    assert (rows[0]["thickness"], rows[-1]["thickness"]) == (0.05, 1.0)
    for row in rows:
        glue = {"shear_modulus": 700, "thickness": row["thickness"], "shear_strength": 35}
        alone = answer(adhesives=[glue])
        assert row["limit"] == pytest.approx(alone["elastic_limit_load"], rel=1e-9) and row["peak"] == pytest.approx(alone["at_load"]["peak_shear"]["value"], rel=1e-9)
        assert row["ratio"] == pytest.approx(alone["transverse"]["with"]["ratio"], rel=1e-9)
    ratios = [row["ratio"] for row in rows]
    assert ratios == sorted(ratios)  # the thinner the bond, the more the adherends' own shear matters
    plain = answer(adherends={"load_in": {"modulus": 60000}, "load_out": {"modulus": 60000}}, bondline={"from": 0.05, "to": 1.0})["bondline"]
    assert len(plain) == 25 and set(plain[0]) == {"thickness", "peak", "limit"}


def test_it_goes_with_a_yielding_adhesive_and_with_two_loads_and_every_answer_is_json():
    film = [{"shear_modulus": 700, "thickness": 0.15, "shear_strength": 35, "plastic_strain": 0.12}]
    yields = answer(adhesives=film, bondline={"from": 0.1, "to": 0.2, "count": 2})
    assert yields["transverse"]["with"]["failure"] == pytest.approx(yields["failure_load"], rel=1e-9)
    assert yields["failure_load"] > yields["transverse"]["without"]["failure"]
    assert yields["bondline"][0]["failure"] < yields["bondline"][1]["failure"]
    sheared = {side: {**row, "shear_modulus": 15000} for side, row in WEB.items()}
    both = answer(adherends=sheared, applied={"load": 200, "shear": 80})
    assert both["transverse"]["with"]["peak"] == pytest.approx(both["at_load"]["peak_shear"]["value"], rel=1e-12)
    assert both["transverse"]["with"]["limit"] == pytest.approx(both["elastic_limit_load"], rel=1e-12)
    json.dumps([yields, both], allow_nan=False)


@pytest.mark.parametrize(("changed", "words"), [
    ({"adherends": {"load_in": {"modulus": 60000, "transverse_shear_modulus": 4000}, "load_out": {"modulus": 60000}}}, "leaves through is missing: transverse_shear_modulus"),
    ({"adherends": {"load_in": {"modulus": 60000}, "load_out": {"modulus": 60000}}, "transverse": {"share": 0.25}}, "state both"),
    ({"transverse": {"share": 1.5}}, "at most 1"),
    ({"bondline": {"from": 0.2, "to": 0.1}}, "from the thinnest to the thickest"),
    ({"bondline": {"from": 0.2}}, "missing: to"),
    ({"bondline": {"from": 0.1, "to": 0.2, "count": 1}}, "whole number from 2"),
])
def test_what_it_needs_is_asked_for(changed, words):
    with pytest.raises(ValueError, match=words):
        joint_from_dict(joint(**changed))


def said(path, value, unit=None):
    return {"path": path, "value": value, "unit": unit}


def test_a_sentence_states_the_transverse_moduli_the_share_and_the_thicknesses():
    entries = [said("adherends.load_in.transverse_shear_modulus", 0.6, "Msi"), said("adherends.load_out.transverse_shear_modulus", 3.9, "GPa"),
               said("transverse.divisor", 4), said("bondline.from", 0.002, "in"), said("bondline.to", 1)]
    held = joint(adherends={"load_in": {"modulus": 60000}, "load_out": {"modulus": 60000}})
    table = describe_joint(held, entries)
    assert table["adherends"]["load_out"] == {"modulus": 60000, "transverse_shear_modulus": 3900}
    assert table["transverse"] == {"share": 0.25} and table["bondline"] == {"from": 0.0508, "to": 1}
    assert described_words(table, entries) == ["the load-in adherend: transverse shear modulus 0.6 Msi (4136.85 MPa)", "the load-out adherend: transverse shear modulus 3.9 GPa (3900 MPa)",
                                               "1/4 of each adherend's thickness shears with the bond", "worked at 25 bondline thicknesses from 0.002 in (0.0508 mm) to 1 mm"]
    # a modulus stated on its own is another material's, whose shear modulus is stated too (amendment 49); varied on purpose it keeps the one beside it, and another unit system the same joint
    with pytest.raises(ValueError, match="missing: transverse_shear_modulus"):
        describe_joint(table, [said("adherends.load_in.modulus", 70, "GPa")])
    assert describe_joint(table, [said("adherends.load_in.modulus", 70, "GPa")], keep=True)["adherends"]["load_in"]["transverse_shear_modulus"] == pytest.approx(4136.854)
    assert describe_joint(table, [said("units", "US")])["bondline"]["from"] == pytest.approx(0.002)
    assert describe_joint(table, [said("transverse.share", 30, "%")])["transverse"] == {"share": 0.3}
    for bad, words in ((said("transverse.divisor", 0.5), "1 or more"), (said("transverse.share", 0.3, "mm"), "share of the thickness")):
        with pytest.raises(ValueError, match=words):
            describe_joint(table, [bad])
