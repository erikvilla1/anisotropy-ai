"""A bonded lap after a temperature change (ADR-0130 amendment 5): against NASA's printed joint strengths with a thermal mismatch, the
force NASA's example hands over in tension and in compression, and the handbook's thermal shear stresses; against a march of the
equations along the lap; and a joint's answer with the change and without it (ADR-0184 amendment 24)."""

import math

import numpy as np
import pytest

from anisotropy_engine.joint import Joint, describe_joint, described_words, joint_report
from anisotropy_engine.repair.step_lap import (Adhesive, Step, at_boundaries, elastic_limit_load, elastic_range, step_constants, step_lap,
                                               with_temperature)
from anisotropy_engine.repair.yielding_lap import failure_lap, yielding_lap
from anisotropy_engine.units import DEG_F, INCH, LBF, PSI

GLUE = Adhesive(1e9, 1e-4, 4e7, 0.2)  # its plastic strain is five times its elastic one


def nasa(ratio: float, overlap: float, coefficient: float, sign: float) -> float:
    """The strength of one step in NASA CR-112235's terms: T lambda / tp, from the adherends' stiffness ratio, the overlap times lambda and
    the thermal mismatch coefficient, (ao - ai) DT lambda / (tp (1 / So + 1 / Si)) with the sign the report gives it."""
    inner = 1e8
    lam = math.sqrt(GLUE.shear_modulus_pa / GLUE.thickness_m * (1 / (ratio * inner) + 1 / inner))
    mismatch = coefficient * GLUE.strength * (1 / (ratio * inner) + 1 / inner) / lam
    step = Step(overlap / lam, 1e-3, ratio * inner / 1e-3, 1e-3, inner / 1e-3, mismatch=mismatch)
    return failure_lap([step], GLUE, sign).load_n_per_m * lam / GLUE.strength


# NASA CR-112235 (Hart-Smith, 1973), Appendix, program A4EB's printed joint strengths for a plastic strain five times the elastic one
@pytest.mark.parametrize(("ratio", "overlap", "printed"), [
    (0.1, 4, 4.0), (0.1, 5, 4.6630), (0.1, 6, 4.7210), (0.1, 8, 4.7448), (0.1, 25, 4.7483),
    (0.5, 5, 5.0), (0.5, 7, 6.3938), (0.5, 8, 6.4473), (0.5, 25, 6.4749),
    (0.8, 5, 4.9345), (0.8, 6, 5.1245), (0.8, 25, 5.2124),
    (1.0, 4, 4.0), (1.0, 5, 4.5079), (1.0, 6, 4.5903), (1.0, 8, 4.6276), (1.0, 25, 4.6332)])
def test_the_failure_loads_nasa_prints_with_a_thermal_mismatch(ratio, overlap, printed):
    assert nasa(ratio, overlap, 1.0, 1.0) == pytest.approx(printed, abs=1.5e-4)  # its table is printed to four places


@pytest.mark.parametrize(("ratio", "printed"), [(0.1, 2.5483), (0.2, 2.7799), (0.3, 3.0116), (0.4, 3.2433), (0.5, 3.4749), (0.6, 3.7066),
                                                (0.7, 3.9383), (0.8, 4.1699), (0.9, 4.4016), (1.0, 4.6332)])
def test_the_same_joints_in_compression(ratio, printed):
    """The report prints the other direction as the coefficient of the other sign, "1.000 for tension, = -1.000 for compression"."""
    assert -nasa(ratio, 25, 1.0, -1.0) == pytest.approx(printed, abs=1e-4)
    assert nasa(ratio, 25, -1.0, 1.0) == pytest.approx(printed, abs=1e-4)


def test_the_force_nasas_example_hands_over_in_tension_and_in_compression():
    """NASA CR-112238 (Hart-Smith, 1973), Example 4: boron-epoxy on aluminium cooled by 400 degF. Beyond the end of its bond the composite
    carries 226,800 psi in both senses, at 29,691 lb/in in tension and 24,747 lb/in in compression."""
    step, = with_temperature([Step(1.0, 0.1 * INCH, 30e6 * PSI, 0.06 * INCH, 10e6 * PSI)], [2.7e-6 / DEG_F], [13e-6 / DEG_F], -400 * DEG_F)
    glue = Adhesive(6e4 * PSI, 0.005 * INCH)
    for load, stress in ((29691, 226_800), (-24747, -226_800)):
        carried = step_constants(step, glue, load * LBF / INCH)[1]
        assert carried / (0.1 * INCH) / PSI == pytest.approx(stress, rel=2e-4)


@pytest.mark.parametrize(("modulus", "expansion", "printed"), [(16.0, 4.9, 2.27), (30.0, 5.7, 3.80), (10.0, 13.0, 5.86)])
def test_the_handbooks_thermal_shear_stresses(modulus, expansion, printed):
    """MIL-HDBK-17-3F, volume 3, table 6.2.3.4.2(c): a 0/90 carbon/epoxy outside a 0.2 in metal, of one stiffness, cured at 250 degF and used
    at 75 degF. The handbook's stresses are 4 to 5 % above this model's for the three metals."""
    half = 0.1 * INCH
    outer = half * modulus / 10.5
    step, = with_temperature([Step(8 * INCH, outer, 10.5e6 * PSI, half, modulus * 1e6 * PSI)], [1.3e-6 / DEG_F], [expansion * 1e-6 / DEG_F], -175 * DEG_F)
    found = abs(step_lap([step], Adhesive(150e3 * PSI, 0.01 * INCH), 0.0).peak_shear[0]) / (1e3 * PSI)
    assert 0.94 * printed < found < printed


STEPS = with_temperature([Step(0.012, 0.8e-3, 60e9, 4e-3, 110e9), Step(0.02, 1.6e-3, 65e9, 2.5e-3, 110e9), Step(0.009, 3e-3, 60e9, 1e-3, 110e9)],
                         [2e-6, 1e-6, 2e-6], [9e-6, 9e-6, 9e-6], -60.0)


def marched(steps, glue, load, start, parts=16000):
    """The two first-order equations marched along the lap from its start: eta g' = N / So - (T - N) / Si - mismatch, N' = t(g). The outer
    adherend's force left at the end, less the load, and the largest strain."""
    g, force, most = start, 0.0, abs(start)
    for step in steps:
        so, si, h = step.outer_stiffness, step.inner_stiffness, step.length_m / parts

        def slope(g, force, so=so, si=si, step=step):
            stress = max(-glue.strength, min(glue.strength, glue.shear_modulus_pa * g))
            return (force / so - (load - force) / si - step.mismatch) / glue.thickness_m, stress

        for _ in range(parts):
            a, b = slope(g, force)
            c, d = slope(g + h * a / 2, force + h * b / 2)
            e, f = slope(g + h * c / 2, force + h * d / 2)
            i, j = slope(g + h * e, force + h * f)
            g, force = g + h * (a + 2 * c + 2 * e + i) / 6, force + h * (b + 2 * d + 2 * f + j) / 6
            most = max(most, abs(g))
    return force - load, most


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_a_stepped_lap_obeys_its_equations_from_end_to_end(sign):
    elastic = step_lap(STEPS, GLUE, sign * 1e5)
    left, _ = marched(STEPS, GLUE, sign * 1e5, elastic.shear(0, -STEPS[0].length_m / 2) / GLUE.shear_modulus_pa)
    assert left == pytest.approx(0, abs=0.05)
    failed = failure_lap(STEPS, GLUE, sign)
    left, most = marched(STEPS, GLUE, failed.load_n_per_m, failed.strain(0, -STEPS[0].length_m / 2))
    assert left == pytest.approx(0, abs=1e-4 * abs(failed.load_n_per_m))
    assert most == pytest.approx(GLUE.elastic_strain + GLUE.plastic_strain, rel=5e-4)


def test_the_change_and_the_load_add_with_their_signs():
    warm, plain = at_boundaries(step_lap(STEPS, GLUE, 0.0)), [Step(s.length_m, s.outer_thickness_m, s.outer_modulus_pa, s.inner_thickness_m, s.inner_modulus_pa) for s in STEPS]
    for load in (2e5, -2e5):
        assert at_boundaries(step_lap(STEPS, GLUE, load)) == pytest.approx(warm + at_boundaries(step_lap(plain, GLUE, load)), rel=1e-9)
    # with no load the bond carries none from end to end, and strains the two adherends against each other
    lap = step_lap(STEPS, GLUE, 0.0)
    assert lap.forces[0] == lap.forces[-1] == 0 and abs(lap.forces[1]) > 0
    # heated instead of cooled and pushed instead of pulled, the same joint: the two directions change places
    turned = [Step(*(getattr(s, key) for key in ("length_m", "outer_thickness_m", "outer_modulus_pa", "inner_thickness_m", "inner_modulus_pa")), mismatch=-s.mismatch) for s in STEPS]
    here, there = elastic_range(STEPS, GLUE), elastic_range(turned, GLUE)
    assert (here.low, here.high) == pytest.approx((-there.high, -there.low))
    assert failure_lap(STEPS, GLUE, 1.0).load_n_per_m == pytest.approx(-failure_lap(turned, GLUE, -1.0).load_n_per_m)


def test_the_range_of_loads_the_adhesive_stays_elastic_in():
    found = elastic_range(STEPS, GLUE)
    assert found.low < 0 < found.high and abs(found.low) != pytest.approx(found.high, rel=0.05)
    for load, places in ((found.low, found.at_low), (found.high, found.at_high)):
        stress = np.abs(at_boundaries(step_lap(STEPS, GLUE, load)))
        assert stress.max() == pytest.approx(GLUE.strength) and int(np.argmax(stress)) in places
        assert np.abs(at_boundaries(step_lap(STEPS, GLUE, load * 0.99))).max() < GLUE.strength
        assert elastic_limit_load(step_lap(STEPS, GLUE, load)) == pytest.approx(abs(load))
    # past the elastic limit the lap under a load between it and the one it fails at carries that load
    top = failure_lap(STEPS, GLUE, 1.0).load_n_per_m
    middle = yielding_lap(STEPS, GLUE, (found.high + top) / 2)
    assert middle.load_n_per_m == pytest.approx((found.high + top) / 2) and GLUE.elastic_strain < abs(middle.peak_strain) < GLUE.elastic_strain + 0.2


def test_a_change_that_yields_the_adhesive_alone_leaves_no_limit():
    hot = with_temperature(STEPS, [2e-6] * 3, [9e-6] * 3, -900.0)
    found = elastic_range(hot, GLUE)
    assert found is None or found.limit(1.0) is None and found.limit(-1.0) is None
    with pytest.raises(ValueError, match="temperature change alone"):
        failure_lap(hot, GLUE)
    # a single step cooled past its limit: a load only relieves one end by straining the other
    assert elastic_range(with_temperature(STEPS[1:2], [1e-6], [9e-6], -900.0), GLUE) is None


# ------------------------------------------------------------------------------------------------------------------ the joint's answer

def table(**more) -> dict:
    """A joint of a carbon laminate on titanium, in inches and psi."""
    return {"units": "psi", "adherends": {"load_in": {"modulus": 16e6, "thermal_expansion": 4.9e-6}, "load_out": {"modulus": 10.5e6, "thermal_expansion": 1.3e-6}},
            "steps": [{"length": 1.5, "load_in_thickness": 0.1, "load_out_thickness": 0.12}],
            "adhesives": [{"shear_modulus": 150e3, "thickness": 0.01, "shear_strength": 5000.0}],
            "temperature": {"cure": 250.0, "service": 75.0}} | more


def test_a_joint_cooled_with_no_load_is_answered_under_the_change_alone():
    report = joint_report(Joint(table()))
    assert report["temperature"] == {"change": -175.0, "unit": "degF", "cure": 250.0, "service": 75.0}
    answer, = report["adhesives"]
    warm = answer["temperature"]
    assert answer["at_load"]["load"] == 0 and answer["reserve"] is None
    assert answer["at_load"]["peak_shear"]["value"] == pytest.approx(warm["peak"]["value"])
    assert [place["end"] for place in (warm["peak"], *warm["peak"]["also"])] == ["start", "end"]  # one step: both ends alike, in opposite senses
    assert answer["elastic_limit_load"] == warm["tension"]["limit"] == pytest.approx(warm["range"]["to"])
    assert warm["compression"]["limit"] == pytest.approx(-warm["range"]["from"])
    assert warm["without"]["peak"] is None and warm["without"]["limit"] > max(warm["tension"]["limit"], warm["compression"]["limit"])
    # the bonds' two ends: the change's stress and the load's, added
    assert len(warm["curve"]) == len(answer["at_load"]["curve"])


@pytest.mark.parametrize("load", [400.0, -400.0])
def test_the_load_and_the_change_in_one_answer(load):
    glue = table()["adhesives"][0] | {"plastic_strain": 0.3}
    answer, = joint_report(Joint(table(applied={"load": load}, adhesives=[glue])))["adhesives"]
    warm, way = answer["temperature"], "tension" if load > 0 else "compression"
    for row, end in zip(warm["boundaries"], answer["at_load"]["stations"], strict=True):
        assert row["temperature"] + row["load"] == pytest.approx(row["shear"]) and row["shear"] == pytest.approx(end["shear"])
    assert answer["elastic_limit_load"] == warm[way]["limit"] and answer["failure_load"] == pytest.approx(warm[way]["failure"])
    assert math.copysign(1, answer["at_limit"]["load"]) == math.copysign(1, load) == math.copysign(1, answer["at_failure"]["load"])
    assert abs(answer["at_limit"]["peak_shear"]["value"]) == pytest.approx(5000)
    assert answer["at_limit"]["peak_shear"]["end"] == warm[way]["end"]
    assert answer["failure_load"] > answer["elastic_limit_load"]
    plain, = joint_report(Joint({key: value for key, value in table(applied={"load": load}, adhesives=[glue]).items() if key != "temperature"}))["adhesives"]
    assert warm["without"] == pytest.approx({"peak": abs(plain["at_load"]["peak_shear"]["value"]), "limit": plain["elastic_limit_load"], "failure": plain["failure_load"]})


def test_a_change_past_the_elastic_limit_gives_no_limit_and_no_failure_load():
    glue = {"shear_modulus": 150e3, "thickness": 0.01, "shear_strength": 1500.0, "plastic_strain": 0.3}
    answer, = joint_report(Joint(table(adhesives=[glue], applied={"load": 100.0})))["adhesives"]
    assert answer["temperature"]["past"] and answer["elastic_limit_load"] is None and answer["at_limit"] is None and answer["reserve"] is None
    assert "failure_load" not in answer and answer["temperature"]["tension"] == {"limit": None}


def test_no_change_leaves_the_joint_as_it_was():
    plain = {key: value for key, value in table(applied={"load": 400.0}).items() if key != "temperature"}
    assert joint_report(Joint(plain | {"temperature": {"change": 0.0}})) == joint_report(Joint(plain))


def test_with_the_adherends_shear_through_their_thickness_and_other_bondlines():
    sides = {side: row | {"transverse_shear_modulus": value} for (side, row), value in zip(table()["adherends"].items(), (6.2e6, 0.6e6), strict=True)}
    answer, = joint_report(Joint(table(adherends=sides, applied={"load": 400.0}, bondline={"from": 0.004, "to": 0.02, "count": 3})))["adhesives"]
    through = answer["transverse"]
    assert through["with"]["limit"] == pytest.approx(answer["elastic_limit_load"]) and through["with"]["peak"] == pytest.approx(abs(answer["at_load"]["peak_shear"]["value"]))
    assert through["with"]["ratio"] < 1 and through["with"]["over_average"] is None
    assert [row["thickness"] for row in answer["bondline"]] == pytest.approx([0.004, math.sqrt(0.004 * 0.02), 0.02])
    assert answer["bondline"][0]["peak"] > answer["bondline"][2]["peak"]


@pytest.mark.parametrize(("more", "words"), [
    ({"temperature": {"cure": 250.0}}, "stated once"), ({"temperature": {"change": -175.0, "cure": 250.0}}, "stated once"),
    ({"temperature": {"cure": 250.0, "service": -500.0}}, "absolute zero"),
    ({"adherends": {"load_in": {"modulus": 16e6}, "load_out": {"modulus": 10.5e6, "thermal_expansion": 1.3e-6}}}, "missing: thermal_expansion"),
    ({"adherends": {"load_in": {"modulus": 16e6, "thermal_expansion": 4.9}, "load_out": {"modulus": 10.5e6, "thermal_expansion": 1.3}}}, "strain per degree"),
    ({"adherends": {side: {"modulus": 1e7, "shear_modulus": 4e6, "thermal_expansion": a} for side, a in (("load_in", 5e-6), ("load_out", 1e-6))}, "applied": {"shear": 100.0}}, "not yet with a shear load")])
def test_what_is_refused(more, words):
    with pytest.raises(ValueError, match=words):
        Joint(table(**more))


def test_the_change_in_words():
    entry = lambda path, value, unit=None: {"path": path, "value": value, "unit": unit}  # noqa: E731
    base = {key: value for key, value in table().items() if key != "temperature"}
    said = [entry("temperature.cure", 121, "degC"), entry("temperature.service", -67, "degF"), entry("adherends.load_in.thermal_expansion", 8.82, "1e-6/degC")]
    made = describe_joint(base, said)
    assert made["temperature"] == {"cure": pytest.approx(249.8), "service": -67} and made["adherends"]["load_in"]["thermal_expansion"] == pytest.approx(4.9e-6)
    assert described_words(made, said) == ["free of stress at 121 °C (249.8 °F) and used at -67 °F, a change of -316.8 °F",
                                           "the load-in adherend: thermal expansion 8.82 x 10^-6 per °C (4.9 x 10^-6 per °F)"]
    # one temperature stated anew keeps the other; a change takes the place of both, and another unit system states the same joint
    assert describe_joint(made, [entry("temperature.service", 75)])["temperature"] == {"cure": pytest.approx(249.8), "service": 75}
    assert describe_joint(made, [entry("temperature.change", -100, "degC")])["temperature"] == {"change": -180}
    with pytest.raises(ValueError, match="stated alone"):
        describe_joint(base, [entry("temperature.service", 75)])
    metric = describe_joint(table(applied={"load": 400.0}), [entry("units", "mm-MPa")])
    assert metric["temperature"] == {"cure": pytest.approx(121.111, abs=1e-3), "service": pytest.approx(23.8889, abs=1e-3)}
    ours, theirs = (joint_report(Joint(each))["adhesives"][0]["elastic_limit_load"] for each in (table(applied={"load": 400.0}), metric))
    assert theirs == pytest.approx(ours * LBF / INCH / 1e3)
