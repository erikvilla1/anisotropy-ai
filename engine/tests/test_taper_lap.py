"""The lap along a taper (`repair/taper_lap.py`, ADR-0243) against closed forms, the stepped lap and NASA CR-112238's printed examples."""

import numpy as np
import pytest

import anisotropy_engine.repair.taper_lap as taper_lap
from anisotropy_engine.repair.step_lap import Adhesive, Step, elastic_limit_load, step_lap
from anisotropy_engine.repair.taper_lap import Stretch, TaperLap, scarf
from anisotropy_engine.repair.yielding_lap import failure_lap

INCH, PSI = 0.0254, 6894.757293168
LB_IN = PSI * INCH
GLUE = Adhesive(0.9e9, 0.15e-3, 35e6, 0.3)
LENGTH, THICKNESS = 0.06, 3e-3


def _steps(count, outer, inner, mismatch=0.0):
    share = (np.arange(count) + 0.5) / count
    return [Step(LENGTH / count, float(THICKNESS * s), outer, float(THICKNESS * (1 - s)), inner, mismatch=mismatch) for s in share]


def test_a_scarf_of_two_like_adherends_shears_evenly_and_takes_its_strength_all_along():
    lap = TaperLap(scarf(LENGTH, 60e9 * THICKNESS, 60e9 * THICKNESS), GLUE)
    even = lap.elastic(3e5)
    assert np.ptp(even.strain) == pytest.approx(0, abs=1e-9 * even.peak[0])
    assert even.peak[0] * GLUE.shear_modulus_pa == pytest.approx(3e5 / LENGTH)
    assert lap.elastic_limit() == pytest.approx(35e6 * LENGTH)
    assert lap.failure().load_n_per_m == pytest.approx(35e6 * LENGTH)


@pytest.mark.parametrize("mismatch", [0.0, 1.0e-3])
def test_many_steps_come_to_the_scarf(mismatch):
    lap = TaperLap(scarf(LENGTH, 110e9 * THICKNESS, 60e9 * THICKNESS, mismatch), GLUE)
    off = [abs(elastic_limit_load(step_lap(_steps(n, 110e9, 60e9, mismatch), GLUE, 1e5)) / lap.elastic_limit() - 1) for n in (24, 96, 384)]
    assert off[0] > off[1] > off[2] and off[2] < 0.03
    if not mismatch:
        assert failure_lap(_steps(96, 110e9, 60e9), GLUE).load_n_per_m == pytest.approx(lap.failure().load_n_per_m, rel=5e-4)


def test_exchanged_adherends_take_the_same_load():
    one, other = (TaperLap(scarf(LENGTH, a * THICKNESS, b * THICKNESS), GLUE) for a, b in ((110e9, 60e9), (60e9, 110e9)))
    assert one.elastic_limit() == pytest.approx(other.elastic_limit(), rel=1e-4)
    assert one.failure().load_n_per_m == pytest.approx(other.failure().load_n_per_m, rel=1e-4)


def test_an_even_stretch_is_the_stepped_laps_step():
    lap = TaperLap([Stretch(0.03, (1.2e8, 1.2e8), (2e8, 2e8), 5e-4)], GLUE)
    step = [Step(0.03, 2e-3, 60e9, 2e-3, 100e9, mismatch=5e-4)]
    for sign in (1, -1):
        assert lap.elastic(sign * 2e5).peak[0] * GLUE.shear_modulus_pa == pytest.approx(
            max((step_lap(step, GLUE, sign * 2e5).shear(0, x) for x in (-0.015, 0.015)), key=abs), rel=1e-4)


@pytest.mark.parametrize("change", [{"GROWTH": 1.15, "FIRST": 0.1, "MOST": 30}])
def test_a_finer_division_changes_nothing(change, monkeypatch):
    def loads():
        lap = TaperLap(scarf(LENGTH, 140e9 * THICKNESS, 50e9 * THICKNESS, 8e-4), GLUE)
        return [lap.elastic_limit(), lap.elastic_limit(-1), lap.failure().load_n_per_m, lap.failure(-1).load_n_per_m]

    coarse = loads()
    for name, value in change.items():
        monkeypatch.setattr(taper_lap, name, value)
    assert coarse == pytest.approx(loads(), rel=1e-3)


# NASA CR-112238 (1973), section 3.2: a composite reinforcement with a scarfed end bonded to metal, in pounds and inches. The adhesive holds
# 6000 psi over 0.005 in to a strain of 2.0 and cools by 400 F. The report's method has no elastic modulus (the adhesive yields all along),
# so the printed loads are approached from below as the modulus grows.
def _reinforced(composite, thin_metal, thick_metal, length, modulus_psi):
    glue = Adhesive(modulus_psi * PSI, 0.005 * INCH, 6000 * PSI, 2.0 - 6000 / modulus_psi)
    c, thin, thick, mismatch = 30e6 * composite * LB_IN, 10e6 * thin_metal * LB_IN, 10e6 * thick_metal * LB_IN, (13.0 - 2.7) * 1e-6 * -400
    return TaperLap([Stretch(length * INCH, (0.0, c), (thick, thin), mismatch), Stretch(20 * INCH, (c, c), (thin, thin), mismatch)], glue, continues=True)


@pytest.mark.parametrize("composite, thin, thick, length, pushed, stress", [
    (0.1, 0.06, 0.36, 3.780, 24_747, 226_800),  # Example 4, page 33
    # Example 6, page 35. The stress is the printed one. The load is the report's own equation (91) with the example's thicknesses, 27,216 less
    # 9,888: the page prints 68,040 less 9,888, three times the bond's plastic force, which the equation does not give.
    (0.4, 0.24, 1.44, 3.780, 17_328, 56_700),
])
def test_nasa_scarfed_reinforcements_fail_at_the_printed_loads(composite, thin, thick, length, pushed, stress):
    state = _reinforced(composite, thin, thick, length, 1e6).failure(-1)
    assert -state.load_n_per_m / LB_IN == pytest.approx(pushed, rel=2e-3)
    taken = -float(np.interp(length * INCH, state.at, state.outer_force)) / LB_IN / composite
    assert taken == pytest.approx(stress, rel=1.5e-2)


def test_a_bond_failed_by_the_change_alone_takes_no_load():
    lap = TaperLap(scarf(LENGTH, 60e9 * THICKNESS, 60e9 * THICKNESS, 4e-2), Adhesive(0.9e9, 0.15e-3, 35e6, 0.0))
    assert lap.elastic_limit() == 0 and lap.failure().load_n_per_m == 0 and lap.yielded_unloaded


@pytest.mark.parametrize("bad", [dict(length_m=0), dict(outer=(0.0, 0.0)), dict(inner=(-1.0, 1.0)), dict(mismatch=float("nan"))])
def test_a_stretch_that_is_no_stretch_is_refused(bad):
    with pytest.raises(ValueError):
        Stretch(**{"length_m": 0.1, "outer": (0.0, 1e8), "inner": (1e8, 0.0), **bad})


def test_a_load_past_the_elastic_limit_is_found_again_from_its_strain():
    lap = TaperLap(scarf(LENGTH, 110e9 * THICKNESS, 60e9 * THICKNESS, 5e-4), GLUE)
    for sign in (1, -1):
        state = lap.at_strain(0.2, sign)
        assert abs(lap.at_load(state.load_n_per_m).peak[0]) == pytest.approx(0.2, rel=1e-3)
    with pytest.raises(ValueError, match="fails below"):
        lap.at_load(1.01 * lap.failure().load_n_per_m)


def test_the_forces_balance_at_every_place():
    lap = TaperLap(scarf(LENGTH, 110e9 * THICKNESS, 60e9 * THICKNESS), GLUE)
    state = lap.failure()
    share = state.at / LENGTH
    whole = state.outer_strain * 110e9 * THICKNESS * share + state.inner_strain * 60e9 * THICKNESS * (1 - share)
    assert whole == pytest.approx(np.full_like(whole, state.load_n_per_m), rel=5e-3)


def test_a_scarf_cut_into_a_stretch_for_each_of_fifty_plies_is_the_same_scarf():
    outer, inner, count = 110e9 * THICKNESS, 60e9 * THICKNESS, 50
    parts = [Stretch(LENGTH / count, (outer * k / count, outer * (k + 1) / count), (inner * (1 - k / count), inner * (1 - (k + 1) / count)), 5e-4)
             for k in range(count)]
    many, one = TaperLap(parts, GLUE), TaperLap(scarf(LENGTH, outer, inner, 5e-4), GLUE)
    assert many.elastic_limit() == pytest.approx(one.elastic_limit(), rel=1e-3)
    assert many.failure().load_n_per_m == pytest.approx(one.failure().load_n_per_m, rel=5e-4)  # one stretch divided as it is lies 2e-4 off a finer one


# Long, thick and soft with a thin bond, where Newton's whole step overshoots by a factor of a million: such laps were once returned out of
# balance, up to a third above the adhesive's strength times the length, which no equilibrium can pass.
@pytest.mark.parametrize(("modulus", "thickness", "slope", "mismatch", "glue"), [
    (40e9, 0.060, 150, -6e-5, (2e9, 0.05e-3, 3e6, 0.05)),
    (12e9, 0.040, 100, -1.2e-4, (1.5e9, 0.05e-3, 1.4e6, 0.05)),
    (35e9, 0.100, 120, -1.2e-4, (1.2e9, 0.05e-3, 3e6, 0.05)),
    (12e9, 0.040, 150, -1.2e-4, (2.5e9, 0.05e-3, 1e6, 0.05)),
    (34e9, 0.075, 135, -2e-4, (2e9, 0.065e-3, 2.7e6, 0.05)),
])
def test_no_bond_carries_more_than_its_strength_all_along(modulus, thickness, slope, mismatch, glue):
    length, glue = slope * thickness, Adhesive(*glue)
    lap = TaperLap(scarf(length, modulus * thickness, modulus * thickness, mismatch), glue)
    for sign in (1, -1):
        state = lap.failure(sign)
        assert 0.5 < abs(state.load_n_per_m) / (glue.strength * length) <= 1 + 1e-6
        assert abs(state.peak[0]) == pytest.approx(glue.elastic_strain + glue.plastic_strain, rel=1e-6)
        assert state.outer_force[-1] == pytest.approx(state.load_n_per_m, rel=1e-2)


def test_a_lap_that_cannot_be_balanced_is_refused(monkeypatch):
    monkeypatch.setattr(taper_lap, "BALANCED", 0.0)
    with pytest.raises(ValueError, match="could not be followed"):
        TaperLap(scarf(LENGTH, 110e9 * THICKNESS, 60e9 * THICKNESS, 5e-4), GLUE).failure()
