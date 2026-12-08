"""The mesh convergence study (ADR-0068): the refinements keep the tab lines on node rows, the gauge values settle while the clamped-edge
peaks grow, a coupon the study does not cover gets a reason and not an error, and the tool writes the file a run reports. An open-hole
coupon's O-grid steps down from its own mesh and follows the hole's own values (amendment 1)."""

from __future__ import annotations

import json
import sys

import pytest

from anisotropy_fea import paths
from anisotropy_fea.convergence import (CAP, HOLE_ANGLES, HOLE_FACTORS, HOLE_RADII, SETTLED, ConvergenceError, changes_of, coarser_hole_grid,
                                        convergence_study, refined, relative_change, settled_of)
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.spec import element_estimate, load_spec, mesh_counts, node_lines, row_coordinates

sys.path.insert(0, str(paths.FEA / "tools"))
import convergence_study as tool  # noqa: E402

PUBLIC = paths.FEA / "checks" / "unnotched-im7-8552" / "unnotched-im7-8552-nodal.toml"
OPEN_HOLE = paths.FEA / "checks" / "open-hole-im7-8552" / "open-hole-im7-8552.toml"
needs_gmsh = pytest.mark.skipif(gmsh_available() is None,
                                reason="Gmsh is not available: from fea/ run `uv sync --extra mesh` (on Linux also apt install libglu1-mesa)")


@pytest.fixture(scope="module")
def spec():
    return load_spec(PUBLIC)


@pytest.fixture(scope="module")
def study(spec):
    return convergence_study(spec, factors=(1, 2))  # the finest mesh is left to the tool's default run: two meshes hold the contract in a few seconds


def test_a_refinement_splits_every_element_and_keeps_the_tab_lines_on_node_rows(spec):
    assert refined(spec, 1) is spec
    twice = refined(spec, 2)
    assert mesh_counts(twice) == (2 * spec.mesh.nx, 2 * spec.mesh.ny)
    rows = [k * twice.geometry.length / mesh_counts(twice)[1] for k in range(mesh_counts(twice)[1] + 1)]
    for y in node_lines(spec).values():
        assert min(abs(r - y) for r in rows) < 1e-9  # the tab lines fall on node rows of the finer mesh too
    seeded = spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"ny": None, "y_partitions": [0.056, 0.194], "y_seeds": [28, 69, 28]})})
    assert refined(seeded, 2).mesh.y_seeds == [56, 138, 56] and refined(seeded, 2).mesh.nx == 2 * spec.mesh.nx
    assert row_coordinates(refined(seeded, 2))[56] == pytest.approx(0.056)
    sized = spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"nx": None, "ny": None, "element_size": 0.002})})
    assert refined(sized, 4).mesh.element_size == pytest.approx(0.0005)
    with pytest.raises(ConvergenceError, match="whole number"):
        refined(spec, 0)
    gmsh = spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"mesher": "gmsh"})})
    with pytest.raises(ConvergenceError, match="structured mesh or an open-hole coupon's O-grid"):
        refined(gmsh, 2)


def test_the_gauge_values_settle_and_the_clamped_edge_peaks_grow(study):
    assert study["studied"] and [m["factor"] for m in study["meshes"]] == [1, 2] and study["left_out"] == []
    coarse, fine = study["meshes"]
    assert (coarse["nx"], coarse["ny"], coarse["elements"]) == (10, 125, 1250) and (fine["nx"], fine["ny"], fine["elements"]) == (20, 250, 5000)
    assert coarse["gauge_element"] == 626  # the record's centre probe (ADR-0066), by the model's own nearest-element rule
    assert coarse["reaction"] == pytest.approx(16211.75, abs=0.01) and abs(study["changes"]["reaction"][1]) < 1e-3
    assert study["changes"]["reaction"][0] is None
    for k in range(len(coarse["plies"])):
        assert all(c is None or abs(c) < SETTLED for c in study["changes"]["plies"][k]["stress_12"][1])
    assert coarse["peaks"][1]["touches_grip"] and fine["peaks"][1]["touches_grip"]  # the 0° ply peaks at the clamped edge
    assert study["changes"]["peaks"][1]["s1"][1] > 0.1  # and its corner value grows by more than a tenth per refinement
    assert abs(study["changes"]["peaks"][3]["s1"][1]) < SETTLED  # the 90° ply's (compression along its fibres, across the width) does not: not every peak is singular
    # the gauge section is read a quarter width from each tab line (ADR-0108), so its factor settles while the whole model's keeps falling
    assert study["settled"] == {"reaction": True, "gauge_strain": True, "plies": True, "peaks": False, "fpf": False, "fpf_gauge": True}
    for criterion, series in study["changes"]["fpf_gauge"].items():
        assert abs(series[1]) < 1e-3, criterion
    assert study["changes"]["fpf"]["tsai_hill"][1] < -0.05
    assert set(coarse["fpf"]) == {"max_stress", "tsai_hill", "tsai_wu"} and fine["fpf"]["tsai_wu"] < coarse["fpf"]["tsai_wu"]
    assert coarse["solve_s"] > 0  # a timing is recorded
    assert "ADR-0066" in study["note"] and study["settled_below"] == SETTLED and study["cap"] == CAP


def test_the_gauge_answer_does_not_move_with_the_mesh(spec):
    """ADR-0108: before it the gauge section was every `Gauge` element past the row at the grips, and its Tsai-Hill factor on this coupon
    went 1.02, 0.93, 0.81 as each element was split in two and in four (holds, then fails). Read a quarter width from each tab line it
    is the same number on the three meshes, while the whole model's factor, at the corner of a grip, keeps falling."""
    study = convergence_study(spec, factors=(1, 2, 4))
    for criterion in ("max_stress", "tsai_hill"):
        gauge = [m["fpf_gauge"][criterion] for m in study["meshes"]]
        assert max(gauge) - min(gauge) < 2e-3 * min(gauge), (criterion, gauge)
        assert all(g > 1.0 for g in gauge)  # holds on every mesh
        whole = [m["fpf"][criterion] for m in study["meshes"]]
        assert whole[0] > whole[1] > whole[2] and whole[2] < 0.9 * whole[0]
    assert study["settled"]["fpf_gauge"] is True and study["settled"]["fpf"] is False


@pytest.mark.parametrize("angles", [[45, -45, 45, -45], [30, -30, 30, -30], [0, 0, 0, 0]])
def test_the_stand_off_holds_for_other_layups(spec, angles):
    """ADR-0108's table: the quarter width was chosen on more than one laminate. An angle-ply laminate has the strongest corner (its
    factor over the old gauge section fell by a quarter or more per refinement) and a unidirectional one the widest gradient; read past
    the stand-off each one's factor moves by less than SETTLED from the mesh split in two to the mesh split in four."""
    laminate = spec.model_copy(update={"layup": spec.layup.model_copy(update={"angles": [float(a) for a in angles]})})
    study = convergence_study(laminate, factors=(2, 4))
    assert study["studied"] and abs(study["changes"]["fpf_gauge"]["tsai_hill"][1]) < SETTLED
    assert study["changes"]["fpf"]["tsai_hill"][1] < -0.05  # the whole model's, at the corner, still falls


def test_a_change_is_read_against_the_triples_largest_component():
    assert relative_change(100.0, 101.0) == pytest.approx(0.01 / 1.01)
    assert relative_change(1.0, 0.0) is None
    meshes = [{"reaction": 100.0, "gauge_strain": [1e-3, 2e-3, 1e-15], "plies": [{"stress_12": [500.0, 1.0, 1e-14]}], "peaks": [{"s1": 500.0}],
               "fpf": {"a": 1.0}, "fpf_gauge": {"a": 1.1}},
              {"reaction": 100.1, "gauge_strain": [1e-3, 2e-3, 1e-13], "plies": [{"stress_12": [500.2, 1.0, 5e-14]}], "peaks": [{"s1": 560.0}],
               "fpf": {"a": 0.9}, "fpf_gauge": {"a": 1.1}}]
    changes = changes_of(meshes)
    assert changes["gauge_strain"][1][2] == pytest.approx(0.99e-13 / 2e-3)  # noise against the largest component, not against itself
    assert changes["plies"][0]["stress_12"][1][2] == pytest.approx(4e-14 / 500.2)
    assert changes["peaks"][0]["s1"][1] == pytest.approx(60.0 / 560.0) and changes["fpf"]["a"][1] == pytest.approx(-0.1 / 0.9)
    assert settled_of(changes) == {"reaction": True, "gauge_strain": True, "plies": True, "peaks": False, "fpf": False, "fpf_gauge": True}


def test_a_coupon_the_study_does_not_cover_gets_a_reason_not_an_error(spec):
    bending = spec.model_copy(update={"kind": "three_point_bending"})
    out = convergence_study(bending, factors=(1, 2))
    assert out["studied"] is False and "one mesh" in out["reason"] and "later step" not in out["reason"] and out["meshes"] == []  # plain words, no roadmap
    gmsh = spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"mesher": "gmsh"})})
    assert convergence_study(gmsh, factors=(1, 2))["reason"].startswith("the study refines a structured mesh or an open-hole coupon's O-grid")
    capped = convergence_study(spec, factors=(1, 2), cap=2000)
    assert capped["studied"] is False and capped["left_out"] == [{"factor": 2, "label": "2x", "elements": 5000, "reason": "5000 elements is past the study's cap of 2000"}]
    assert len(capped["meshes"]) == 1 and "fewer than two meshes" in capped["reason"]
    with pytest.raises(ConvergenceError, match="rising order"):
        convergence_study(spec, factors=(2, 1))


def test_the_tool_prints_the_table_and_writes_the_file(tmp_path, capsys):
    out = tmp_path / "unnotched-convergence.json"
    assert tool.main([str(PUBLIC), "--out", str(out), "--factors", "1", "2"]) == 0
    text = capsys.readouterr().out
    assert "2 meshes: 1x = 10 by 125, 1250 elements" in text and "reaction at Grip-Top, N" in text and "ply 2 (0 deg) sigma_1, gauge" in text
    assert "ply 2 largest |sigma_1| (clamped edge)" in text and "settled (last change under 1 %): reaction yes" in text and "peaks no" in text
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["studied"] and written["units"] == "mm-MPa" and len(written["meshes"]) == 2
    assert tool.main([str(tmp_path / "missing.toml")]) == 2
    assert "spec refused" in capsys.readouterr().err


# ------------------------------------------------------------------------------------------------- an open-hole coupon (amendment 1)

@pytest.fixture(scope="module")
def hole_spec():
    return load_spec(OPEN_HOLE)


def test_an_open_hole_grid_steps_down_from_its_own_mesh_with_its_grading_kept(hole_spec):
    h = hole_spec.mesh.hole  # 32 nodes, 6 rings growing 1.2, element size 2 mm
    assert refined(hole_spec, 1.0) is hole_spec
    coarse = coarser_hole_grid(hole_spec, 1 / 1.5)
    assert (coarse.mesh.hole.circumferential, coarse.mesh.hole.radial_layers) == (20, 4)
    assert coarse.mesh.element_size == pytest.approx(hole_spec.mesh.element_size * 1.5)
    assert coarse.mesh.hole.growth ** 4 == pytest.approx(h.growth ** 6, rel=1e-6)  # the ringed square is graded as before
    assert coarse.mesh.hole.ring_ratio == h.ring_ratio
    tiny = coarser_hole_grid(hole_spec, 0.01)
    assert (tiny.mesh.hole.circumferential, tiny.mesh.hole.radial_layers) == (8, 1)  # never fewer than the spec allows
    with pytest.raises(ConvergenceError, match="step down"):
        refined(hole_spec, 2)


@needs_gmsh
def test_an_open_hole_coupon_is_studied_on_its_own_mesh_and_two_coarser_with_the_holes_values(hole_spec):
    out = convergence_study(hole_spec)
    assert out["studied"] and out["steps"] == "coarser" and out["factors"] == list(HOLE_FACTORS) and out["left_out"] == []
    meshes = out["meshes"]
    assert [m["label"] for m in meshes] == ["mesh coarser by 2.25", "mesh coarser by 1.5", "own mesh"]
    assert meshes[-1]["elements"] == element_estimate(hole_spec) and meshes[0]["elements"] < meshes[1]["elements"] < meshes[2]["elements"]
    assert [(m["hole_nodes"], m["rings"]) for m in meshes] == [(16, 3), (20, 4), (32, 6)] and meshes[-1]["element_size"] == 2.0
    # the strain and ply stresses are read at the far-field probe, not on the hole's edge, so they settle
    assert {m["gauge_probe"] for m in meshes} == {"far"} and out["settled"]["gauge_strain"] and out["settled"]["plies"]
    hole = meshes[-1]["hole"]
    assert [p["angle"] for p in hole["edge"]] == list(HOLE_ANGLES) and [p["radii"] for p in hole["across"]] == list(HOLE_RADII)
    assert 2.9 < hole["kt"] < 3.1  # quasi-isotropic, d/w = 1/6: a gross-section factor about 3.09 (Heywood's finite-width formula)
    assert hole["edge"][-1]["value"] == pytest.approx(max(p["value"] for p in hole["edge"]))  # the edge peaks across the load
    # 32 nodes are too few: the factor still moves by more than 1 %, and the study says so
    change = out["changes"]["hole"]["kt"][-1]
    assert abs(change) > SETTLED and change == pytest.approx((hole["kt"] - meshes[1]["hole"]["kt"]) / hole["kt"])
    assert {k: v for k, v in out["settled"].items() if k.startswith("hole")} == {"hole_kt": False, "hole_edge": False, "hole_across": False}


@needs_gmsh
def test_a_finer_hole_settles_the_concentration_and_a_wider_ring_the_stress_across(hole_spec):
    h = hole_spec.mesh.hole
    fine = hole_spec.model_copy(update={"mesh": hole_spec.mesh.model_copy(update={"hole": h.model_copy(update={
        "circumferential": 192, "radial_layers": 48, "ring_ratio": 4.0, "growth": h.growth ** (6 / 48)})})})
    out = convergence_study(fine)
    assert out["studied"] and all(out["settled"][key] for key in ("hole_kt", "hole_edge", "hole_across"))
    assert out["meshes"][-1]["hole"]["kt"] == pytest.approx(3.09, abs=0.02)


def test_the_holes_sets_change_against_their_largest_value():
    base = {"reaction": 1.0, "gauge_strain": [1.0, 0, 0], "plies": [], "peaks": [], "fpf": {}, "fpf_gauge": {}}
    meshes = [{**base, "hole": {"kt": 3.0, "edge": [{"angle": 0, "value": -100.0}, {"angle": 90, "value": 300.0}], "across": []}},
              {**base, "hole": {"kt": 3.03, "edge": [{"angle": 0, "value": -99.0}, {"angle": 90, "value": 303.0}], "across": []}}]
    changes = changes_of(meshes)
    assert changes["hole"]["kt"][1] == pytest.approx(0.03 / 3.03)
    assert changes["hole"]["edge"][1] == pytest.approx([1.0 / 303.0, 3.0 / 303.0]) and "across" not in changes["hole"]
    assert settled_of(changes)["hole_kt"] is True and settled_of(changes)["hole_edge"] is True and "hole_across" not in settled_of(changes)
