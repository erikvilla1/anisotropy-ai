"""A wing stated on the one model (ADR-0206 amendment 20): the setup on the map of the wing's own shape gives every ply, wall by
wall, the fibre the wing's own finite element model gives it; the root is clamped; and what the one model cannot state of a wing yet
is said."""

from __future__ import annotations

import tomllib
from pathlib import Path

import numpy as np
import pytest
from test_part_solve import needs_gmsh

from anisotropy_engine.wing import wing_from_dict
from anisotropy_engine.wing.loads import flight_cases
from anisotropy_fea import part_solve
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import check_part_setup
from anisotropy_fea.part_cases import load_case_setups
from anisotropy_fea.wing_as_part import ALL_CASES, NO_LOADS, NOT_STATED, case_name, part_of_wing
from anisotropy_fea.wing_model import build_wing_model, case_load, fibre_axes
from anisotropy_fea.wing_shape import build_wing_shape

EXAMPLE = Path(__file__).parents[2] / "engine" / "examples" / "example-wing.toml"
SAME_FIBRE = 0.995  # the cosine between the two models' fibres: both follow the curved skins in steps of a few degrees


def wing(solid: bool = True, **changes):
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    if solid:  # the example's skins without their foam core: a solid laminate, which a part's region states
        for key in ("core_thickness", "core_density", "core_modulus", "core_shear_modulus", "core_shear_strength"):
            data["skin"].pop(key, None)
    for path, value in changes.items():
        *tables, key = path.split(".")
        table = data
        for name in tables:
            table = table.setdefault(name, {})
        table[key] = value
    return wing_from_dict(data)


def test_the_example_wing_with_its_foam_core_is_stated_and_a_core_without_stiffness_is_not():
    found = part_of_wing(wing(solid=False)[0])
    assert found.reasons == () and [core["id"] for core in found.cores] == ["M2"] and found.cores[0]["is"] == "core"
    skin = found.layups["skin"]
    assert [ply.get("angle_degrees", "core") for ply in skin] == [0, 45, -45, 0, "core", 0, -45, 45, 0]
    assert skin[4] == {"core": "M2", "thickness_mm": 6.0} and all("core" not in ply for ply in found.layups["spar"])
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    for key in ("core_modulus", "core_shear_modulus", "core_shear_strength"):
        del data["skin"][key]
    bare = part_of_wing(wing_from_dict(data)[0])
    assert bare.material is None and "no stiffness" in bare.reasons[0]
    with pytest.raises(ValueError, match="read its reasons"):
        bare.setup_on({"walls": []})


@needs_gmsh
def test_the_example_wing_whole_with_its_core_and_every_flight_case_is_a_ready_setup(tmp_path):
    described, envelope = wing(solid=False)
    path = tmp_path / "wing.step"
    build_wing_shape(described, path)
    mapped = read_part_map(path)
    setup = part_of_wing(described, envelope).setup_on(mapped, ALL_CASES)
    checked = check_part_setup(mapped, setup)
    assert checked["state"] == "ready", checked["problems"]
    assert len(setup["materials"]) == 2 and len(setup["cases"]) == 34


def test_the_layups_are_the_wings_mirrored_stacks_and_a_ribs_angles_change_sign():
    found = part_of_wing(wing()[0])
    assert found.reasons == () and found.not_stated == (NO_LOADS, *NOT_STATED) and len(NOT_STATED) == 2
    assert [ply["angle_degrees"] for ply in found.layups["skin"]] == [0, 45, -45, 0, 0, -45, 45, 0]
    assert [ply["angle_degrees"] for ply in found.layups["spar"]] == [45, -45, 0, 0, 0, 0, -45, 45]
    assert [ply["angle_degrees"] for ply in found.layups["rib"]] == [-45, 45, 45, -45]
    assert found.material["id"] == "M1" and set(found.material["strengths_MPa"]) == {"F1t", "F1c", "F2t", "F2c", "F6"}
    assert found.layups["skin"][0]["thickness_mm"] == pytest.approx(0.18288)


@needs_gmsh
def test_the_setup_on_the_wings_own_shape_lacks_only_its_loads_and_gives_every_ply_the_wings_own_fibre(tmp_path):
    """The proof of the mapping, held against the wing's own model and never against this module: the wing's model and the part's
    model are meshed apart, and at every sampled element of the wing's the nearest element of the same wall in the part's has, for
    every ply of the stack, the same fibre in space (to the sign a fibre has none of)."""
    described, envelope = wing()
    found = part_of_wing(described)
    path = tmp_path / "wing.step"
    build_wing_shape(described, path)
    mapped = read_part_map(path)
    setup = found.setup_on(mapped)
    checked = check_part_setup(mapped, setup)
    assert [problem["says"] for problem in checked["problems"] if "load" not in problem["says"].lower()] == []
    assert {region["id"]: len(region["walls"]) for region in setup["regions"]} == {"R1": 2, "R2": 2, "R3": 5}
    root = {(entry["wall"]) for entry in setup["supports"][0]["on"]}
    names = {wall["id"]: wall["name"] for wall in mapped["walls"]}
    assert {names[wall] for wall in root} == {"Upper skin", "Lower skin", "Front spar", "Rear spar", "Rib 1"}

    tip = next(wall for wall in mapped["walls"] if wall["name"] == "Front spar")
    far = max(tip["edges"], key=lambda edge: edge["centre_mm"][1])
    setup["loads"] = [{"id": "L1", "is": "edge force", "on": [{"wall": tip["id"], "edge": far["id"]}], "force_N": [0.0, 0.0, 10.0]}]
    assert check_part_setup(mapped, setup)["state"] == "ready"
    stated = part_solve.read_setup(mapped, setup)
    part = part_solve.build_model(path, mapped, stated, 40.0)
    theirs = build_wing_model(described, envelope, 0.04)

    part_centres = part.mesh.nodes[part.mesh.elements[:, :4]].mean(axis=1)
    wing_centres = theirs.mesh.nodes[theirs.mesh.elements[:, :4]].mean(axis=1)
    wall_of_name = {wall["name"]: wall["id"] for wall in mapped["walls"]}
    group_of_wing = np.empty(len(wing_centres), dtype=int)
    for k, group in enumerate(theirs.groups):
        group_of_wing[group.members] = k
    half = {"skin": described.skin.half_stack_deg, "spar": described.spar.half_stack_deg, "rib": described.rib.half_stack_deg}
    plies_of = {region["id"]: [ply["angle_degrees"] for ply in region["plies"]] for region in setup["regions"]}
    region_of_wall = {wall: region["id"] for region in setup["regions"] for wall in region["walls"]}
    compared = {"skin": 0, "spar": 0, "rib": 0}
    for element in range(0, len(wing_centres), 5):
        name, kind = theirs.part_of[element], theirs.kind_of[element]
        own = np.nonzero(part.wall_of == wall_of_name[name])[0]
        nearest = own[np.argmin(np.linalg.norm(part_centres[own] - wing_centres[element], axis=1))]
        wing_group, part_group = theirs.groups[group_of_wing[element]], part.groups[part.group_of[nearest]]
        ours = plies_of[region_of_wall[wall_of_name[name]]]
        for k, angle in enumerate(half[kind]):  # the wing's model lists a layup from one face: its half, then the mirror
            for index in (k, len(ours) - 1 - k):
                a, b = fibre_axes(wing_group, float(angle))[0], fibre_axes(part_group, ours[index])[0]
                assert abs(float(a @ b)) > SAME_FIBRE, (name, angle, ours[index], a, b)
        compared[kind] += 1
    assert all(count > 20 for count in compared.values()), compared


CAPS = {"spar_caps.front_width": 0.04, "spar_caps.rear_width": 0.03, "spar_caps.half_stack": [0, 0, 0, 0, 0, 0]}
ZONES = {"skin.zones": [{"start": 0.0, "end": 0.5, "half_stack": [0, 45, -45, 0, 0, 0]}]}


def test_caps_and_zones_are_regions_drawn_where_the_wings_reference_surface_lies_in_them():
    """The wing is drawn half its thickest root stack inside the airfoil, and every skin and cap keeps its outer face there: a stack
    thinner than the thickest is drawn that far from side A, not at its own middle."""
    capped = part_of_wing(wing(**CAPS)[0])
    assert capped.reasons == ()
    cap, skin = capped.faces["Upper front spar cap"], capped.faces["Upper skin, between the caps"]
    assert cap["kind"] == "cap" and "drawn_at" not in cap and len(cap["plies"]) == 12  # the thickest: drawn at its middle
    assert skin["kind"] == "skin" and skin["drawn_at"] == {"from_side_a_mm": pytest.approx(6 * 0.18288)}
    zoned = part_of_wing(wing(**ZONES)[0])
    inboard, outboard = zoned.faces["Upper skin, root to 50 %"], zoned.faces["Upper skin, 50 % to tip"]
    assert "drawn_at" not in inboard and len(inboard["plies"]) == 12 and inboard["stretch"] == "root to 50 %"
    assert outboard["drawn_at"] == {"from_side_a_mm": pytest.approx(6 * 0.18288)} and len(outboard["plies"]) == 8
    thin = part_of_wing(wing(**{"skin.zones": [{"start": 0.0, "end": 0.5, "half_stack": [0] * 10}]})[0])
    assert any("thinner than half" in reason for reason in thin.reasons)


@needs_gmsh
@pytest.mark.parametrize("changes", [CAPS, ZONES, {**CAPS, **ZONES}], ids=["caps", "zones", "caps and zones"])
def test_a_wing_with_caps_or_zones_is_a_ready_setup_on_its_own_shape(tmp_path, changes):
    described, envelope = wing(**changes)
    path = tmp_path / "wing.step"
    build_wing_shape(described, path)
    mapped = read_part_map(path)
    setup = part_of_wing(described, envelope).setup_on(mapped, ALL_CASES)
    checked = check_part_setup(mapped, setup)
    assert checked["state"] == "ready", checked["problems"]
    assert sorted(wall for region in setup["regions"] for wall in region["walls"]) == sorted(wall["id"] for wall in mapped["walls"])
    assert any("drawn_at" in region for region in setup["regions"])
    names = {wall["id"]: wall["name"] for wall in mapped["walls"]}
    assert {names[wall].split(",")[0].split(" ", 1)[1] if names[wall][0] in "UL" else names[wall] for wall in setup["loads"][0]["on"]} <= {
        "skin", "front spar cap", "rear spar cap", "Trailing edge strip"}


@needs_gmsh
@pytest.mark.parametrize("end", [0.5, 0.4], ids=["seam at a rib's station", "seam between ribs"])
def test_a_zoned_wing_is_meshed_and_solved_as_a_part_wherever_its_seam_lies(tmp_path, end):
    """A zone's seam drawn as the root edge's own curve moved along the span (`wing_shape._bands`): at a rib's station it is the curve
    the rib is drawn from, so the part's mesher joins the two skins and the rib there. Cut by a plane, the seam at a rib's station
    left the skins beside it without elements and the part was refused at every size."""
    described, envelope = wing(**{"skin.zones": [{"start": 0.0, "end": end, "half_stack": [0, 45, -45, 0, 0, 0]}]})
    path = tmp_path / "wing.step"
    build_wing_shape(described, path)
    mapped = read_part_map(path)
    found = part_of_wing(described, envelope)
    setup = found.setup_on(mapped, next(name for name in found.cases if name.startswith("7 ")))
    solved = part_solve.solve(path, mapped, setup, 30.0, shell="ours")
    moved = float(np.abs(solved.displacements).max())
    assert 0.04 < moved < 0.08  # metres at the tip: the wing's own check reads 58 mm for this case


def resultants(nodes: np.ndarray, vertical: np.ndarray, x_ac: float) -> np.ndarray:
    """A vertical load's force, its bending moment about the root and its moment about the aerodynamic centre's line."""
    return np.array([vertical.sum(), vertical @ nodes[:, 1], vertical @ (nodes[:, 0] - x_ac)])


@needs_gmsh
def test_each_load_pattern_and_a_flight_case_put_the_wings_own_forces_on_the_parts_mesh(tmp_path):
    """The proof of the loads, held against the wing's own model: the two are meshed apart, so node by node they cannot be compared,
    and what a load does to a wing from outside is its force, its bending moment about the root and its twisting moment about the
    aerodynamic centre. Each pattern's three, and a whole flight case's, are the wing's own model's on the part's mesh."""
    described, envelope = wing()
    found = part_of_wing(described, envelope)
    assert found.not_stated == NOT_STATED and list(found.patterns) == ["lift", "moment", "aileron lift", "aileron moment"]
    path = tmp_path / "wing.step"
    build_wing_shape(described, path)
    mapped = read_part_map(path)
    theirs = build_wing_model(described, envelope, 0.04)
    x_ac = described.aerodynamics.aerodynamic_center * described.geometry.chord_m
    cases = {case_name(case): case for case in flight_cases(envelope, described.geometry.chord_m)[0]}
    assert set(cases) == set(found.cases) and len(cases) > 4

    def on_the_part(setup: dict) -> np.ndarray:
        checked = check_part_setup(mapped, setup)
        assert checked["state"] == "ready", checked["problems"]
        stated = part_solve.read_setup(mapped, setup)
        part = part_solve.build_model(path, mapped, stated, 40.0)
        nodal = part_solve.applied_forces(part, stated).nodal
        assert np.abs(nodal[:, :2]).max() == 0  # vertical, as the wing's
        return resultants(part.mesh.nodes, nodal[:, 2], x_ac)

    skins = [wall["id"] for wall in mapped["walls"] if wall["name"] in ("Upper skin", "Lower skin")]
    base = found.setup_on(mapped)
    scale = np.array([1.0, described.geometry.half_span_m, described.geometry.chord_m])  # a force's size as each moment's
    for name, pattern in found.patterns.items():
        ours = on_the_part({**base, "loads": [{"id": "L1", "is": "pressure", "on": skins, **pattern}]})
        wings = resultants(theirs.mesh.nodes, theirs.patterns[name], x_ac)
        size = max(abs(wings[0]), abs(wings[2]) / scale[2], 1e-12)
        assert np.abs((ours - wings) / scale).max() < 0.005 * max(size, np.abs(wings / scale).max()), (name, ours, wings)

    worst = max(found.cases, key=lambda name: abs(found.cases[name]["lift"]))
    with_aileron = next(name for name in found.cases if found.cases[name].get("aileron lift"))
    for name in (worst, with_aileron):
        setup = found.setup_on(mapped, name)
        assert len(setup["loads"]) == sum(1 for factor in found.cases[name].values() if factor)
        ours = on_the_part(setup)
        wings = resultants(theirs.mesh.nodes, case_load(theirs, cases[name]), x_ac)
        assert np.abs((ours - wings) / scale).max() < 0.005 * np.abs(wings / scale).max(), (name, ours, wings)

    # every flight case as a load case of one setup: the check takes it, and each case's own setup puts the wing's forces on
    whole = found.setup_on(mapped, ALL_CASES)
    assert check_part_setup(mapped, whole)["state"] == "ready", check_part_setup(mapped, whole)["problems"]
    assert [pattern["name"] for pattern in whole["patterns"]] == list(found.patterns) and len(whole["cases"]) == len(found.cases)
    assert max(abs(item["factor"]) for case in whole["cases"] for item in case["sum"]) == 1.0
    each = {case["name"]: setup for case, setup, _ in load_case_setups(whole)}
    for name in (worst, with_aileron, next(name for name in found.cases if found.cases[name]["lift"] < 0)):
        wings = resultants(theirs.mesh.nodes, case_load(theirs, cases[name]), x_ac)
        assert np.abs((on_the_part(each[name]) - wings) / scale).max() < 0.005 * np.abs(wings / scale).max(), name
    with pytest.raises(ValueError, match="no flight case named"):
        found.setup_on(mapped, "a gust on Mars")
