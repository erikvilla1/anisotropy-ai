"""What a repair carried to failure may never read above, by statics and by laminate theory (ADR-0141 amendment 12): nothing pulls
a panel across its width, so plies at 45 degrees alone carry no more than their shear strength lets them, a panel pulled evenly
breaks as its first fibres do whatever the mesh, and no repair carries more than its panel. A laminate that shears as it is
pulled is not carried at all."""

from __future__ import annotations

import copy

import numpy as np
import pytest
from anisotropy_engine.repair.repair_file import repair_from_dict
from anisotropy_fea.repair_plies import BondRunError, build_plies_model, run_plies

SMALL = {
    "title": "A small repair for the tests",
    "units": "mm-MPa",
    "parent": {"library": "im7-8552", "layup": [0, 90, 90, 0], "nu23": 0.45, "fibre_tension_energy": 400.0, "fibre_compression_energy": 400.0,
               "matrix_tension_energy": 3.0, "matrix_shear_energy": 8.0},
    "damage": {"diameter": 8.0},
    "steps": {"count": 2, "length": 5.0},
    "adhesive": {"shear_modulus": 1000.0, "thickness": 0.1, "shear_strength": 30.0, "poisson": 0.35, "peel_strength": 40.0,
                 "peel_energy": 0.5, "shear_energy": 2.0},
    "panel": {"length": 80.0, "width": 60.0},
}


def small(**changes) -> dict:
    case = copy.deepcopy(SMALL)
    for table, values in changes.items():
        case[table] = {**case.get(table, {}), **values}
    return case


def _strengths(repair) -> tuple[float, float, float]:
    strengths = repair.parent_material.lamina.strengths
    return strengths.F1t, strengths.F2t, strengths.F6


def test_a_round_repair_in_plies_at_45_degrees_carries_no_more_than_their_shear_strength_allows() -> None:
    """Plies at 45 and -45 alone, free across the width: with no force that way each ply's shear stress is half the stress along the
    load, so the panel carries at most 2 F6 t, whatever is bonded to it. Held to the undamaged width strain it read twice that."""
    repair = repair_from_dict(small(parent={"layup": [45, -45, -45, 45]}))[0]
    run = run_plies(repair)
    most = 2 * _strengths(repair)[2] * repair.ply_thickness_m * len(repair.parent_angles)
    assert 0.9 * most < run.load <= 1.0001 * most


def test_nothing_pulls_a_round_repairs_panel_across_its_width_past_the_patch() -> None:
    """At the largest load held, with the 90s and 45s cracked, each column of the panel past the patch carries the load along the
    slice and next to nothing across its width."""
    repair = repair_from_dict(small(parent={"layup": [45, -45, -45, 45]}))[0]
    built = build_plies_model(repair)
    plies = built.plies
    whole = plies.begin()
    cracked = (whole[0], whole[1], np.full_like(whole[2], 0.4), *whole[3:])
    now = plies.width_now(cracked, None, 1.0)
    past = ~plies.under_patch
    assert past.any() and (~past).any()
    assert np.allclose(now[~past], now[~past][0]) and np.allclose(now[past], now[past][0])
    assert now[past][0] == pytest.approx(now[~past][0])  # cracked alike all along, the panel past the patch and beside it strain alike
    assert abs(now[past][0]) > 1.1 * abs(plies.width_strain[past][0])  # it draws in more than the whole laminate
    assert np.allclose(plies.width_now(whole, None, 2.0), 2 * plies.width_strain)


@pytest.fixture(scope="module")
def panel():
    return run_plies(repair_from_dict(small())[0], unrepaired=True)


def test_a_panel_pulled_evenly_breaks_as_its_first_fibres_do_whatever_the_mesh(panel) -> None:
    """Its 0s reach their strength together, and the length that springs back breaks them through: the load is theirs and what the
    90s, cracked across or about to, still add, on this mesh and on one of half the element size."""
    repair = panel.built.repair
    along, ply = _strengths(repair)[0], repair.ply_thickness_m
    lamina = repair.parent_material.lamina
    least, most = 2 * ply * along, 2 * ply * (along + along * lamina.E2 / lamina.E1 * 1.02)
    assert 0.995 * least < panel.load < most * 1.005
    finer = run_plies(repair, element_size_m=0.5 * panel.built.element_size_m, unrepaired=True)
    assert finer.load == pytest.approx(panel.load, rel=0.006)  # the load is found to half a percent


def test_a_repair_stronger_than_its_panel_carries_what_the_panel_does(panel) -> None:
    """A pinhole under a tough bond and a patch as thick as the laminate, carried as far as the panel. Far from the patch, where the
    panel is strained evenly, a broken fibre carries nothing at once, as in the panel alone; under and beside the patch it softens."""
    strong = {**small(damage={"diameter": 1.0}, steps={"count": 2, "length": 6.0, "plies": 2}, patch={"layup": [0, 90, 90, 0], "overlap": 24.0},
                      adhesive={"shear_strength": 60.0, "peel_strength": 80.0, "peel_energy": 20.0, "shear_energy": 40.0},
                      panel={"length": 130.0, "width": 90.0}), "kind": "external"}
    run = run_plies(repair_from_dict(strong)[0])
    assert 0.9 * panel.load < run.load <= 1.006 * panel.load
    mesh, snaps = run.built.built.mesh, run.built.plies.snaps
    middle = ((mesh.r_lines_m[:-1] + mesh.r_lines_m[1:]) / 2)[mesh.cell[:, 0]]
    assert snaps[middle > 0.95 * mesh.r_lines_m[-1]].all() and not snaps[middle < repair_from_dict(strong)[0].patch_radius_m].any()


def test_a_laminate_that_shears_as_it_is_pulled_is_refused_with_why() -> None:
    repair = repair_from_dict(small(parent={"layup": [45, 45, 45, 45]}))[0]
    with pytest.raises(BondRunError, match="balanced laminate, with as many plies at each angle as at its opposite"):
        build_plies_model(repair)
    with pytest.raises(BondRunError, match="shears as it is pulled and carries less"):
        run_plies(repair, unrepaired=True)
