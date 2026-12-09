"""A woven ply that damages (ADR-0197): its weft breaks as its warp does, at its own strength and over its own fracture energy,
and its crack between the two only slides. Each answer is worked out here, not taken from the code under test."""

from __future__ import annotations

import copy

import numpy as np
import pytest
from anisotropy_engine.repair.repair_file import repair_from_dict
from anisotropy_fea.bond_solver import BondModel, rectangle, stress_load
from anisotropy_fea.ply_damage import PlyDamage, largest_load, strain_turn
from anisotropy_fea.repair_plies import CRACKS, EVENTS, failure_order, plies_report, run_plies

# A balanced fabric of round numbers: Pa, and J/m^2 for the energies. Its weft is as strong as its warp; a tape of the same
# stiffness would crack across at a fraction of it.
E, G = 60e9, 4e9
F1T, F1C, F2T, F2C, F6 = 600e6, 500e6, 580e6, 480e6, 90e6
G1T, G1C, G2T, G2C, G6 = 60e3, 50e3, 55e3, 45e3, 1500.0


def compliance() -> np.ndarray:
    """The fabric's compliance in its own axes, 6 by 6, with no Poisson's ratio so that a pull along one axis is that alone."""
    s = np.zeros((6, 6))
    s[0, 0], s[1, 1], s[2, 2] = 1 / E, 1 / E, 1 / (E / 6)
    s[3, 3], s[4, 4], s[5, 5] = 1 / (0.9 * G), 1 / (0.9 * G), 1 / G
    return s


def bar(angle: float, *, count: int = 10, length: float = 10e-3, thickness: float = 1e-3, weaker: float = 0.99):
    """A bar of one ply pulled along its length, held at one end, with one column a little weaker so a break happens there."""
    nodes, elements, ids = rectangle(np.linspace(0, length, count + 1), np.linspace(0, thickness, 2))
    many = len(elements)
    turn = strain_turn(angle)[0]
    plane = [0, 2, 4]
    stiffness = np.repeat((turn.T @ np.linalg.inv(compliance()) @ turn)[np.ix_(plane, plane)][None], many, axis=0)
    middle = nodes[elements][:, :4, 0].mean(axis=1)
    lower = np.where(np.isclose(middle, middle[np.argmin(np.abs(middle - 0.45 * length))]), weaker, 1.0)
    plies = PlyDamage(np.repeat(compliance()[None], many, axis=0), angle, F1T * lower, F1C, F2T * lower, F6, G1T, G1C, G6, G6,
                      np.ones(many, dtype=bool), woven=True, weft_tension=F2T * lower, weft_compression=F2C, weft_tension_energy=G2T,
                      weft_compression_energy=G2C)
    left, right = ids[0, :], ids[-1, :]
    left, right = left[left >= 0], right[right >= 0]
    balance = stress_load(nodes, elements, np.tile([1.0, 0, 0], (many, 1)))
    load = np.zeros(2 * len(nodes))
    load[2 * right] = balance[2 * right]
    return BondModel(nodes, elements, stiffness, [], [], [], None, np.concatenate([2 * left, [2 * left[0] + 1]]), load, plies=plies), thickness


def pulled(plies: PlyDamage, strains: np.ndarray, axis: int) -> np.ndarray:
    """The stress along one of the ply's own axes as the strain along it alone grows, the damage following."""
    damage, stresses = plies.begin(), []
    for strain in strains:
        own = np.zeros((len(plies.angle_deg), 6))
        own[:, axis] = strain
        damage = plies.damage(own, damage)
        stresses.append(plies.stress(own, damage, plies.pulled(own, damage, (np.ones(len(own), dtype=bool),) * 2))[0, axis])
    return np.array(stresses)


@pytest.mark.parametrize(("sign", "strength", "energy"), [(1.0, F2T, G2T), (-1.0, F2C, G2C)])
def test_the_weft_peaks_at_its_strength_and_spends_its_fracture_energy(sign, strength, energy) -> None:
    """Pulled or pressed across the warp, a woven ply carries its weft's strength, not a matrix crack's, and the stress times
    the band's width integrates to the weft's fracture energy."""
    model, _ = bar(90.0, weaker=1.0)
    plies = model.plies
    band = float(plies.matrix_band[0])
    strains = sign * np.linspace(0.0, 4 * energy / (strength * band), 200001)
    stresses = pulled(plies, strains, 1)
    assert np.max(sign * stresses) == pytest.approx(strength, rel=1e-4)
    assert abs(float(np.trapezoid(stresses, strains))) * band == pytest.approx(energy, rel=1e-3)


def test_its_crack_between_warp_and_weft_only_slides() -> None:
    """In shear alone the crack peaks at F6 and spends the shear energy; pulled across well past a tape's crack it stays whole."""
    model, _ = bar(90.0, weaker=1.0)
    plies = model.plies
    band = float(plies.matrix_band[0])
    strains = np.linspace(0.0, 4 * G6 / (F6 * band), 200001)
    stresses = pulled(plies, strains, 5)
    assert np.max(stresses) == pytest.approx(F6, rel=1e-4)
    assert float(np.trapezoid(stresses, strains)) * band == pytest.approx(G6, rel=1e-3)
    own = np.zeros((len(plies.angle_deg), 6))
    own[:, 1] = 0.9 * F2T / E
    ft, fc, matrix, weft_t, weft_c = plies.damage(own, plies.begin())
    assert not matrix.any() and not weft_t.any() and not ft.any()


def test_a_bar_across_its_warp_carries_its_wefts_strength_and_breaks_its_weft() -> None:
    """The largest stress a 90 degree woven bar holds, by hand: its weakest column's weft strength, within the search's half
    percent; what gives is the weft, never a matrix crack."""
    model, _ = bar(90.0)
    held, failed, _ = largest_load(model)
    hand = 0.99 * F2T
    assert hand * (1 - 0.006) <= held[-1].load <= hand * (1 + 1e-6)
    ft, fc, matrix, weft_t, weft_c = model.plies.five(failed.damage.plies)
    assert weft_t.max() > 0 and not matrix.any() and not ft.any()


SMALL = {
    "title": "A small woven repair for the tests", "units": "mm-MPa",
    "parent": {"name": "A woven ply", "weave": "woven", "E1": 60000.0, "E2": 60000.0, "G12": 4000.0, "nu12": 0.05, "ply_thickness": 0.2,
               "F1t": 600.0, "F1c": 500.0, "F2t": 580.0, "F2c": 480.0, "F6": 90.0, "E3": 10000.0, "G13": 3600.0, "G23": 3600.0,
               "nu13": 0.3, "nu23": 0.3, "fibre_tension_energy": 400.0, "fibre_compression_energy": 400.0, "weft_tension_energy": 400.0,
               "weft_compression_energy": 400.0, "matrix_shear_energy": 8.0, "layup": [45, -45, 0, 0, -45, 45]},
    "damage": {"diameter": 8.0},
    "steps": {"count": 2, "length": 5.0},
    "adhesive": {"shear_modulus": 1000.0, "thickness": 0.1, "shear_strength": 30.0, "poisson": 0.35, "peel_strength": 40.0,
                 "peel_energy": 0.5, "shear_energy": 2.0},
    "panel": {"length": 80.0, "width": 60.0},
}


@pytest.fixture(scope="module")
def woven_run():
    return run_plies(repair_from_dict(copy.deepcopy(SMALL))[0])


def test_a_woven_repair_is_carried_until_it_cannot_hold_the_load_and_names_its_cracks(woven_run) -> None:
    """A repair of woven plies: no matrix crack along the fibres is ever named, its ±45 plies crack in shear, and the report
    and the order say so in their own names."""
    answer = woven_run
    woven = answer.built.plies.woven
    assert woven.all()
    assert answer.not_held > answer.held.load > answer.onset > 0 and answer.equilibrium_error < 1e-3
    for state in answer.levels:
        assert not state.crack("matrix", woven).any()
    report = plies_report(answer, "mm-MPa")
    named = {row["crack"] for row in report["at_held"]["plies"]}
    assert named <= set(CRACKS) - {"matrix"} and "shear" in named
    order = failure_order(answer)
    assert {event["what"] for event in order} <= set(EVENTS) - {"matrix"} and "shear" in {event["what"] for event in order}
    assert any("cracked in shear" in line for line in report["failed"])
