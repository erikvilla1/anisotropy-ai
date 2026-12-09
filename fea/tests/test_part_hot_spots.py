"""Each wall's places of low strength ratio and how much of it is highly stressed (ADR-0198 amendment 2, slice F8c of the FEA agent),
what an analyst reads off a contour plot. On the skin panel the first place is its lowest, at the 16 mm hole's edge, and the 10 mm hole
is named among the rest, each apart from the others; on a strip pulled to a uniform stress nearly all of its area lies at its lowest
ratio, so its peak is broad, and the shares below set ratios follow from laminate theory's ratio of the uniform stress, on both shells."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from test_part_probes import CROSS_PLY, LENGTH, MATERIAL, SHELLS, WIDTH, engine_laminate, setup
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_solve import HOT_SPOT_APART, RATIO_BANDS

PAGE = Path(__file__).resolve().parents[2] / "tests/fixtures/part-page/skin-panel-surface.json"


def test_the_skin_panels_hot_spots_are_its_lowest_at_the_big_hole_then_the_small_hole_each_apart_and_rising(tmp_path):
    if gmsh_available() is None or find_ccx() is None:
        pytest.skip("Gmsh and CalculiX are needed")
    from part_library import LIBRARY
    from test_part_map import written

    page = json.loads(PAGE.read_text(encoding="utf-8"))
    path = written(Drawn(tmp_path), next(p for p in LIBRARY if p.name == "skin-panel-surface"))
    solved = part_solve.solve(path, page["read"]["map"], page["setup"], element_size_mm=2.8)
    wall = solved.answer["walls"][0]
    spots = wall["hot_spots"]
    assert spots[0]["lowest_strength_ratio"] == wall["lowest_strength_ratio"] and spots[0]["at_mm"] == wall["at_mm"]
    assert spots[0].get("at_hole_edge") == "H2"
    ratios = [spot["lowest_strength_ratio"] for spot in spots]
    assert ratios[1:] == sorted(ratios[1:]) and len(spots) == 5
    places = np.array([spot["at_mm"] for spot in spots])
    gaps = np.linalg.norm(places[:, None] - places[None], axis=2)[np.triu_indices(len(spots), 1)]
    assert gaps.min() >= HOT_SPOT_APART * 2.8 - 1e-6
    near = lambda spot, centre, radius: np.hypot(spot["at_mm"][0] - centre, spot["at_mm"][1] - 40.0) < radius + 3 * 2.8  # noqa: E731
    assert any(near(spot, 50.0, 5.0) for spot in spots[1:]), "the 10 mm hole is among the places"
    area = wall["ratio_area"]
    assert area["wall_area_mm2"] == pytest.approx(page["read"]["map"]["walls"][0]["area_mm2"], rel=0.01)
    shares = [band["share"] for band in area["within_of_lowest"]]
    assert shares == sorted(shares) and shares[0] < 0.01  # a hole's peak: a small share of the panel lies near its lowest


@pytest.mark.parametrize("shell", SHELLS)
def test_a_strip_pulled_to_a_uniform_stress_lies_nearly_all_at_its_lowest_and_its_shares_follow_laminate_theory(tmp_path, shell):
    from anisotropy_engine.failure import scaled_strength_ratios
    from anisotropy_engine.library import library_material
    from anisotropy_engine.response import Loads, midplane_response, ply_surface_arrays

    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    mapped = read_part_map(path)
    pull = 10000.0  # N: the 90 degree plies at a ratio of 1.75, between two of the bands
    plies = engine_laminate()
    eps0, kappa = midplane_response(plies, Loads(Nx=pull / (WIDTH * 1e-3)))
    stress = ply_surface_arrays(plies, eps0[None], kappa[None])[3][0].reshape(-1, 3)
    uniform = float(scaled_strength_ratios("max_stress", library_material(MATERIAL).lamina, stress, None)[0].min())
    solved = part_solve.solve(path, mapped, setup(mapped, [pull, 0.0, 0.0], "pinned"), element_size_mm=5.0, shell=shell)
    wall = solved.answer["walls"][0]
    area = wall["ratio_area"]
    assert area["wall_area_mm2"] == pytest.approx(LENGTH * WIDTH, rel=1e-6)
    assert area["within_of_lowest"][0]["share"] >= 0.9  # a broad peak: the strip is stressed alike nearly everywhere
    assert 1.5 < uniform < 2.0
    for band in area["below"]:
        expected = 1.0 if uniform < band["ratio"] else 0.0
        assert abs(band["share"] - expected) <= 0.1, (band, uniform)
    assert [band["ratio"] for band in area["below"]] == list(RATIO_BANDS)
    assert wall["hot_spots"][0]["ply"] in [k + 1 for k, a in enumerate(CROSS_PLY) if a == 90]
