"""A round repair is held to what its whole panel can carry across the hole (ADR-0141 amendment 13): the slice through the middle
does not see the panel's width, so where a hole takes a large share of it the slice alone read up to 39 % above what the plies beside
the hole can balance. The bound is set here against the same statics worked by hand on one line."""

from __future__ import annotations

import math

import pytest
from anisotropy_engine.repair.repair_file import repair_from_dict
from anisotropy_fea.repair_panel import panel_slip
from anisotropy_fea.repair_plies import build_plies_model, headline, plies_report, run_plies
from test_repair_plies_bounds import small

LAYUP = [45, -45, -45, 45]
HOLE, OVERLAP, WIDTH = 10.0, 8.0, 37.0  # mm: the hole's radius, the patch past it, and a panel little wider than the patch


def wide_hole(layup=LAYUP, patch=(45,), width=WIDTH, shape="round", length=80.0) -> dict:
    case = small(parent={"layup": list(layup), "matrix_tension_energy": 0.5, "matrix_shear_energy": 1.5}, damage={"diameter": 2 * HOLE},
                 patch={"layup": list(patch), "overlap": OVERLAP, "shape": shape}, steps={"count": 1, "length": 5.0, "plies": len(patch)},
                 panel={"length": length, "width": width})
    return {**case, "kind": "external"}


def slip(case: dict):
    repair = repair_from_dict(case)[0]
    return repair, panel_slip(repair, build_plies_model(repair).built.mesh)


def test_plies_at_45_degrees_part_along_their_own_fibres_through_the_hole_at_the_load_statics_gives() -> None:
    """A line at 45 degrees, its halves sliding along it: every ply works at its shear strength over the length it has
    on the line (the bond, a line of no thickness in this model, carries nothing along the panel). The load per width that does the
    same work is 2 F6 A / L, L half the line's length and A the plies' area on it."""
    repair, found = slip(wide_hole())
    f6, t, line = repair.parent_material.lamina.strengths.F6, repair.ply_thickness_m, WIDTH / 2 * math.sqrt(2) * 1e-3
    plies = t * (len(LAYUP) * (line - HOLE * 1e-3) + (HOLE + OVERLAP) * 1e-3)
    by_hand = 2 * f6 * plies / line
    assert found.load == pytest.approx(by_hand, rel=2e-4)
    assert found.line_deg == pytest.approx(45.0, abs=0.5)


def test_plies_along_the_load_part_straight_across_where_their_fibres_break() -> None:
    repair, found = slip(wide_hole(layup=(0, 0, 0, 0), patch=(0,)))
    strengths, t = repair.parent_material.lamina.strengths, repair.ply_thickness_m
    area = t * (4 * (WIDTH / 2 - HOLE) + HOLE + OVERLAP)
    by_hand = strengths.F1t * area / (WIDTH / 2)
    assert found.load == pytest.approx(by_hand, rel=1e-6) and found.line_deg == pytest.approx(90.0, abs=1e-6)


def test_a_strip_and_a_panel_with_no_stated_width_have_no_such_load() -> None:
    assert slip(wide_hole(shape="strip"))[1] is None
    case = wide_hole()
    del case["panel"]["width"]
    repair = repair_from_dict(case)[0]
    assert repair.panel_width_m is None and panel_slip(repair, build_plies_model(repair).built.mesh) is None


def test_a_wider_panel_carries_more_beside_the_same_hole_and_never_more_than_with_none() -> None:
    """As the panel widens the hole counts for less, and the load climbs to the laminate's own, 2 F6 t, from below."""
    loads = [slip(wide_hole(width=width, length=4 * width))[1].load for width in (37.0, 60.0, 200.0)]
    repair = repair_from_dict(wide_hole())[0]
    whole = 2 * repair.parent_material.lamina.strengths.F6 * repair.ply_thickness_m * len(LAYUP)
    assert loads[0] < loads[1] < loads[2] < whole


def test_a_repair_whose_slice_would_carry_more_is_held_to_its_panel_and_says_so() -> None:
    repair, found = slip(wide_hole())
    answer = run_plies(repair, units="mm-MPa")
    report = plies_report(answer, "mm-MPa")
    assert answer.why == "panel" and 0.99 * found.load < answer.load <= found.load
    panel = report["load"]["panel"]
    assert panel["load"] == pytest.approx(found.load / 1e3) and panel["width"] == pytest.approx(WIDTH)
    said = headline(report)
    assert "holds no more than 105.3" in said and "a line at 45 degrees" in said and "the panel may hold less" in said


def test_a_repair_whose_slice_fails_first_is_answered_as_it_was() -> None:
    answer = run_plies(repair_from_dict(wide_hole(layup=(0, 90, 90, 0), patch=(0,), width=120.0, length=160.0))[0], units="mm-MPa")
    assert answer.why != "panel" and answer.load < answer.slip.load
    assert "the whole panel" not in headline(plies_report(answer, "mm-MPa"))
