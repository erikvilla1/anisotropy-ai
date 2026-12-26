"""A lap whose adhesive yields, worked past its elastic limit (ADR-0130 amendment 2), checked by other routes than the engine's own:
closed forms of a uniform lap, the lap's two equations marched by Runge-Kutta, and a published worked example."""

import math
import random

import pytest

from anisotropy_engine.joint import describe_joint, described_words, joint_from_dict, joint_report
from anisotropy_engine.repair.step_lap import Adhesive, Step, StepLap, elastic_limit_load, long_overlap_strength, step_lap
from anisotropy_engine.repair.yielding_lap import YieldingLap, failure_lap, yielding_lap

FILM = Adhesive(800e6, 0.2e-3, 35e6, 0.4)  # elastic strain 0.04375


def balanced(length_m: float) -> list[Step]:
    return [Step(length_m, 2e-3, 70e9, 2e-3, 70e9)]


def stepped() -> list[Step]:
    return [Step(10e-3, 0.5e-3, 70e9, 3e-3, 55e9), Step(15e-3, 1.5e-3, 70e9, 2e-3, 55e9), Step(20e-3, 2.5e-3, 70e9, 1e-3, 55e9)]


def marched(lap: YieldingLap, points: int = 4000) -> tuple[float, float]:
    """The strain and the outer adherend's force at the lap's far end, marched from its start by Runge-Kutta on the two first-order
    equations: eta dg/dx = N / So - (T - N) / Si and dN/dx = the adhesive's stress at g."""
    glue, load = lap.adhesive, lap.load_n_per_m
    g, n = lap.strain(0, -lap.steps[0].length_m / 2), 0.0

    def slopes(step, g, n):
        return (n / step.outer_stiffness - (load - n) / step.inner_stiffness) / glue.thickness_m, \
            max(-glue.strength, min(glue.strength, glue.shear_modulus_pa * g))

    for step in lap.steps:
        h = step.length_m / points
        for _ in range(points):
            a1, b1 = slopes(step, g, n)
            a2, b2 = slopes(step, g + h / 2 * a1, n + h / 2 * b1)
            a3, b3 = slopes(step, g + h / 2 * a2, n + h / 2 * b2)
            a4, b4 = slopes(step, g + h * a3, n + h * b3)
            g, n = g + h / 6 * (a1 + 2 * a2 + 2 * a3 + a4), n + h / 6 * (b1 + 2 * b2 + 2 * b3 + b4)
    return g, n


def test_a_long_uniform_lap_fails_at_the_long_overlaps_strength():
    lap = failure_lap(balanced(0.2), FILM)
    assert lap.load_n_per_m == pytest.approx(long_overlap_strength(140e6, 140e6, FILM), rel=1e-9)
    assert abs(lap.peak_strain) == pytest.approx(FILM.elastic_strain + FILM.plastic_strain, rel=1e-12)


def test_unlike_adherends_fail_at_the_weaker_end():
    steps = [Step(0.25, 1.5e-3, 70e9, 2e-3, 110e9)]
    lap = failure_lap(steps, FILM)
    assert lap.load_n_per_m == pytest.approx(long_overlap_strength(105e6, 220e6, FILM), rel=1e-9)
    assert lap.peak_place == (0, "end")  # where the softer adherend, the outer one, carries the whole load


@pytest.mark.parametrize("length_m", [37e-3, 45e-3, 70e-3])
def test_a_balanced_laps_yielded_and_elastic_lengths_satisfy_the_closed_form(length_m):
    # by symmetry: in the elastic middle, d long, tau = tp cosh(lam x) / cosh(lam d / 2); in each yielded length p the strain is a parabola
    # that starts with the middle's slope and rises by the plastic strain; the load is what the stress adds up to
    lap = failure_lap(balanced(length_m), FILM)
    lam = math.sqrt(FILM.shear_modulus_pa / FILM.thickness_m * 2 / 140e6)
    (a, b), (c, e) = lap.yielded
    p, d = b - a, c - b
    assert (a, e) == (0.0, pytest.approx(length_m, rel=1e-12))
    assert e - c == pytest.approx(p, rel=1e-9)
    ratio = FILM.plastic_strain / FILM.elastic_strain
    assert lam * p * math.tanh(lam * d / 2) + (lam * p) ** 2 / 2 == pytest.approx(ratio, rel=1e-9)
    assert lap.load_n_per_m == pytest.approx(FILM.strength * (2 * p + 2 / lam * math.tanh(lam * d / 2)), rel=1e-9)


def test_a_lap_so_short_that_it_yields_all_along_carries_its_strength_times_its_length():
    lap = failure_lap(balanced(3e-3), FILM)
    assert lap.yielded == [(0.0, pytest.approx(3e-3))]
    assert lap.load_n_per_m == pytest.approx(35e6 * 3e-3, rel=1e-9)
    assert lap.shear(0, 0.0) == 35e6
    assert lap.strain(0, 0.0) < lap.peak_strain  # still more strained at its ends


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_a_stepped_lap_satisfies_its_equations_marched_by_runge_kutta(sign):
    lap = failure_lap(stepped(), FILM, sign)
    g, n = marched(lap)
    assert n == pytest.approx(lap.load_n_per_m, rel=2e-6)
    assert g == pytest.approx(lap.strain(2, 10e-3), rel=2e-5)
    assert math.copysign(1.0, lap.load_n_per_m) == sign
    assert lap.load_n_per_m > 0 or lap.shear_at_ends.max() < 0


def test_laps_of_any_steps_are_solved_and_never_pass_the_strain_the_adhesive_takes():
    draw = random.Random(7)
    for _ in range(60):
        steps = [Step(draw.uniform(2e-3, 20e-3), draw.uniform(0.3e-3, 4e-3), draw.uniform(20e9, 200e9), draw.uniform(0.3e-3, 4e-3), draw.uniform(20e9, 200e9))
                 for _ in range(draw.randint(1, 12))]
        glue = Adhesive(draw.uniform(200e6, 1500e6), draw.uniform(0.1e-3, 0.4e-3), draw.uniform(15e6, 50e6), draw.uniform(0.02, 1.5))
        lap = failure_lap(steps, glue)
        most = glue.elastic_strain + glue.plastic_strain
        assert abs(lap.peak_strain) == pytest.approx(most, rel=1e-9)
        sizes = [abs(lap.strain(k, step.length_m * (i / 20 - 0.5))) for k, step in enumerate(steps) for i in range(21)]
        assert max(sizes) <= most * (1 + 1e-9)
        # the adhesive hands over the whole load: its stress added up along the lap
        total = 0.0
        for k, step in enumerate(steps):
            h = step.length_m / 2000
            total += sum(lap.shear(k, -step.length_m / 2 + (i + 0.5) * h) for i in range(2000)) * h
        assert total == pytest.approx(lap.load_n_per_m, rel=1e-5)
        assert elastic_limit_load(step_lap(steps, glue, 1.0)) < lap.load_n_per_m


def test_up_to_the_elastic_limit_the_lap_is_the_elastic_one_and_past_it_the_load_is_met():
    limit = elastic_limit_load(step_lap(stepped(), FILM, 1.0))
    below = yielding_lap(stepped(), FILM, 0.99 * limit)
    assert isinstance(below, StepLap) and (below.forces == step_lap(stepped(), FILM, 0.99 * limit).forces).all()
    failure = failure_lap(stepped(), FILM).load_n_per_m
    strains = []
    for load in (1.0001 * limit, (limit + failure) / 2, 0.9999 * failure):
        lap = yielding_lap(stepped(), FILM, load)
        assert lap.load_n_per_m == pytest.approx(load, rel=1e-12)
        assert marched(lap)[1] == pytest.approx(load, rel=5e-5)
        strains.append(lap.peak_strain)
    assert strains == sorted(strains) and strains[0] == pytest.approx(FILM.elastic_strain, rel=1e-2)
    with pytest.raises(ValueError, match="above the one the adhesive fails at"):
        yielding_lap(stepped(), FILM, 1.001 * failure)


def test_an_adhesive_with_no_plastic_strain_fails_at_its_elastic_limit():
    brittle = Adhesive(800e6, 0.2e-3, 35e6)
    lap = failure_lap(stepped(), brittle)
    assert lap.load_n_per_m == pytest.approx(elastic_limit_load(step_lap(stepped(), brittle, 1.0)), rel=1e-12)
    assert lap.yielded == []


def test_a_layer_in_series_under_the_adhesive_is_refused():
    with pytest.raises(ValueError, match="layer in series"):
        failure_lap([Step(10e-3, 1e-3, 70e9, 1e-3, 70e9, 1e-13)], FILM)


# ----------------------------------------------------------------------------------------------- the joint's table and answer

def doubler(**changed) -> dict:
    """NASA CR-112238 (Hart-Smith, 1973), Example 2, its bond: a 0.030 in 7075-T6 skin with a 0.020 in doubler, E = 10^7 psi, the
    adhesive's strength 6000 psi, plastic over elastic strain 20, G = 6.0 x 10^4 psi and 0.005 in thick. The doubler here takes the
    whole load further on, over a second step where it is thick enough for the bond's start to be what fails."""
    return {"units": "psi", "adherends": {"load_in": {"modulus": 1e7}, "load_out": {"modulus": 1e7}},
            "steps": [{"length": 4.0, "load_in_thickness": 0.03, "load_out_thickness": 0.02}, {"length": 2.0, "load_in_thickness": 0.03, "load_out_thickness": 0.2}],
            "adhesives": [{"shear_modulus": 6e4, "thickness": 0.005, "shear_strength": 6000, "plastic_strain": 2.0}], **changed}


def test_a_published_doublers_bond_carries_the_load_its_report_prints():
    # the report prints 3842 lb/in as the load the bond can hand to the doubler: its share of the skin's load at the bond's failure
    answer = joint_report(joint_from_dict(doubler(stations={"at": [{"step": 1, "fraction": 0.5}]})))["adhesives"][0]
    at = answer["at_failure"]
    assert (at["peak_strain"]["step"], at["peak_strain"]["end"]) == (1, "start")
    assert at["places"][0]["load_out_force"] == pytest.approx(3842, abs=0.5)
    assert answer["failure_load"] * 0.02 / 0.05 == pytest.approx(3842, abs=0.5)


def film(**changed) -> dict:
    data = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 70000}, "load_out": {"modulus": 70000}},
            "steps": [{"length": 40, "load_in_thickness": 2, "load_out_thickness": 2}],
            "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35, "plastic_strain": 0.4}]}
    data.update(changed)
    return data


def report(**changed) -> dict:
    return joint_report(joint_from_dict(film(**changed)))["adhesives"][0]


def test_without_a_plastic_strain_the_answer_says_nothing_new():
    plain = film(adhesives=[{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}], applied={"load": 900})
    answer = joint_report(joint_from_dict(plain))["adhesives"][0]
    assert set(answer) == {"name", "at_load", "elastic_limit_load", "elastic_limit_total", "reserve", "at_limit", "above_lowest", "equations", "bending", "bent"}
    yielding = report(applied={"load": 200})  # below the limit: the same numbers, with the strain and nothing yielded beside them
    elastic = joint_report(joint_from_dict({**plain, "applied": {"load": 200}}))["adhesives"][0]
    assert yielding["elastic_limit_load"] == elastic["elastic_limit_load"] and yielding["reserve"] == elastic["reserve"]
    for state in ("at_load", "at_limit"):
        assert {key: yielding[state][key] for key in elastic[state]} == elastic[state]
        assert yielding[state]["yielded"] == [] and yielding[state]["elastic_length"] == 40


def test_the_load_it_fails_at_is_given_beside_the_elastic_limit_and_the_load_stated():
    answer = report(applied={"load": 700, "width": 25})
    limit, failure = answer["elastic_limit_load"], answer["failure_load"]
    assert limit < 700 < failure
    assert failure == pytest.approx(failure_lap(balanced(40e-3), FILM).load_n_per_m / 1000, rel=1e-12)
    assert answer["failure_total"] == pytest.approx(failure * 25)
    assert answer["failure_over_limit"]["factor"] == pytest.approx(failure / limit)
    assert answer["failure_reserve"] == {"factor": pytest.approx(failure / 700), "percent": pytest.approx((failure / 700 - 1) * 100), "above": pytest.approx(failure - 700),
                                         "margin": pytest.approx(failure / 700 - 1)}
    assert answer["strains"] == {"elastic": 0.04375, "plastic": 0.4, "failure": pytest.approx(0.44375)}
    under = answer["at_load"]
    assert under["load"] == pytest.approx(700) and under["peak_shear"]["value"] == pytest.approx(35)
    assert 0.04375 < under["peak_strain"]["value"] < 0.44375
    first, last = under["yielded"]
    assert first["from"] == 0 and last["to"] == pytest.approx(40) and first["length"] == pytest.approx(last["length"], rel=1e-9)
    assert under["elastic_length"] == pytest.approx(40 - 2 * first["length"], rel=1e-9)
    assert len(under["strain_curve"]) == len(under["curve"])
    assert answer["past_failure"] is None and len(answer["at_failure"]["yielded"]) == 2


def test_a_load_past_the_failure_has_no_state_and_is_said_so():
    answer = report(applied={"load": -5000})
    assert answer["at_load"] is None and answer["past_failure"] == -5000
    assert answer["failure_reserve"]["factor"] < 1 and answer["failure_load"] > 0
    assert answer["at_failure"]["load"] == pytest.approx(-answer["failure_load"])  # in compression, as the load stated


def test_positions_of_the_yielded_lengths_are_the_engineers_own():
    answer = report(axis={"from": "load_out", "offset": 5})
    zone = answer["at_failure"]["yielded"][0]
    assert (zone["from"], zone["from_at"]) == (0, 45) and zone["to_at"] == pytest.approx(45 - zone["length"])


def test_two_adhesives_worked_to_their_failure_are_compared():
    glue = {"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}
    answers = joint_report(joint_from_dict(film(adhesives=[{**glue, "plastic_strain": 0.4}, {**glue, "plastic_strain": 0.1}, glue])))["adhesives"]
    assert answers[1]["failure_above_lowest"]["factor"] == 1
    assert answers[0]["failure_above_lowest"]["factor"] == pytest.approx(answers[0]["failure_load"] / answers[1]["failure_load"])
    assert "failure_load" not in answers[2]


@pytest.mark.parametrize(("changed", "words"), [
    ({"plastic_strain": 12}, "a ratio from 0 to 5"), ({"plastic_strain": -0.1}, "a ratio from 0 to 5"), ({"plastic_strain": "much"}, "finite number"),
    ({"shear_strength": None}, "its shear strength is stated with it")])
def test_a_plastic_strain_that_cannot_be_read_is_refused(changed, words):
    row = {"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35, "plastic_strain": 0.4, **changed}
    row = {key: value for key, value in row.items() if value is not None}
    with pytest.raises(ValueError, match=words):
        joint_from_dict(film(adhesives=[row], applied={"load": 100}))


def said(path, value, unit=None):
    return {"path": path, "value": value, "unit": unit}


def test_a_plastic_strain_is_read_in_any_of_the_ways_it_is_given():
    # the elastic strain is 35 / 800 = 0.04375
    for path, value, unit, held in (("plastic_strain", 0.4, None, 0.4), ("plastic_strain", 40, "%", 0.4), ("plastic_ratio", 20, None, 0.875),
                                    ("failure_strain", 0.5, None, 0.45625), ("failure_strain", 50, "%", 0.45625)):
        table = describe_joint(film(), [said(f"adhesives.1.{path}", value, unit)])
        assert table["adhesives"] == [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35, "plastic_strain": pytest.approx(held)}]
    entries = [said("adhesives.1.failure_strain", 50, "%")]
    assert described_words(describe_joint(film(), entries), entries) == ["adhesive 1: fails at a shear strain of 50 %, so plastic strain 0.45625"]
    entries = [said("adhesives.1.plastic_ratio", 20.0)]
    assert described_words(describe_joint(film(), entries), entries) == ["adhesive 1: plastic strain 20 times the elastic strain, so plastic strain 0.875"]
    # a change of units leaves a strain as it is, and the elastic strain is worked in whichever units the sentence states the adhesive
    table = describe_joint(film(), [said("units", "psi"), said("adhesives.1.shear_modulus", 60, "ksi"), said("adhesives.1.thickness", 0.005, "in"),
                                    said("adhesives.1.shear_strength", 6000, "psi"), said("adhesives.1.plastic_ratio", 20)])
    assert table["adhesives"][0]["plastic_strain"] == pytest.approx(2.0)
    assert describe_joint(film(), [said("units", "psi")])["adhesives"][0]["plastic_strain"] == 0.4


@pytest.mark.parametrize(("entries", "words"), [
    ([said("adhesives.1.failure_strain", 0.01)], "below its elastic strain"),
    ([said("adhesives.1.failure_strain", 0.5), said("adhesives.1.plastic_ratio", 5)], "stated once"),
    ([said("adhesives.1.plastic_strain", 0.4, "mm")], "a ratio or a percentage"),
    ([said("adhesives.1.plastic_ratio", 20, "%")], "a ratio, with no unit"),
    ([said("adhesives.1.shear_modulus", 800), said("adhesives.1.thickness", 0.2), said("adhesives.1.plastic_ratio", 20)], "its shear strength and its shear modulus")])
def test_a_plastic_strain_that_does_not_go_with_its_adhesive_is_refused(entries, words):
    with pytest.raises(ValueError, match=words):
        describe_joint(film(), entries)
