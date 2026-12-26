"""A stepped patch repair on any wall of a part, at the load the wall has there (ADR-0175).

The convention that turns a wall's stack into the repair's is proved against the engine itself, never against this module: an
unsymmetric, unbalanced wall stretched and bent, its load not along its 0 degree direction, gives every ply, in the engine's laminate
theory, the stress the turned stack gives it under the same loads written in the load's axes, cut from side A and from side B; the
rule's mirror (the other side's turning, or the other order) does not. The engine's repair is then shown to cut the plies of the side
cut from, and a cover ply or a patch ply at a wall's ply angle to lie along that ply. The rest is held to closed forms and to the
engine: the principal loads against an eigen-decomposition and the engine's own transformation; the nearest point of a wall and the
nearest line of its boundary or of a joint on a mesh drawn here; the request's refusals; the repair file read back and worked by the
engine; the load's sign as the engine's lap takes it.

The parts are public, drawn with Gmsh's OpenCASCADE and written as STEP files, as a CAD program hands one over: a strip 300 x 60 mm
clamped at one end and pulled or pushed at the other, its fibres 30 degrees off its length, against the bar's running load F / b
along its length; the library's stiffened skin (a web standing on a skin), refused across the web's joint; the library's skin panel
with two holes, refused across a hole's edge; a cross-ply plate pinned on its four edges under a pressure, repaired at its lowest strength ratio;
the job's command; and the product's example wing at a coarse mesh. Every test that meshes skips with a reason when Gmsh is not
installed (`uv sync --extra mesh`), and every test that solves when CalculiX is not.
"""

from __future__ import annotations

import copy
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from part_library import product_wing, skin_panel_surface, stiffened_skin_surfaces
from test_part_solve import MATERIAL, PLY_MM, needs_ccx, needs_gmsh
from test_plate_step import Drawn

from anisotropy_engine.failure import first_ply_failure
from anisotropy_engine.laminate import Ply
from anisotropy_engine.library import library_material
from anisotropy_engine.repair import elastic_limit_load, repair_from_dict, repair_lap, repair_report
from anisotropy_engine.repair.repair_file import A_PULL, ply_needs
from anisotropy_engine.response import Loads, midplane_response, ply_surfaces
from anisotropy_engine.rotation import stress_transformation
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_repair import (
    NOT_THE_STRENGTH,
    OUTPUT_KEY,
    REPORT,
    SCHEMA,
    SIDES,
    STAGES,
    PartRepairRefused,
    closest_on_triangles,
    load_at_site,
    nearest_line,
    panel_side_mm,
    point_tolerance_mm,
    principal_loads,
    read_repair,
    repair_file,
    repair_part,
    repair_reach_mm,
    site_on_wall,
    stack_in_load_axes,
    turned,
    wrap,
)
from anisotropy_fea.part_setup import engine_plies
from anisotropy_fea.part_solve import PartSolveRefused
from anisotropy_fea.wing_model import quadratic
from anisotropy_fea.wing_shape import ShellMesh

FEA = Path(__file__).parents[1]
WING = json.loads((FEA.parent / "tests" / "fixtures" / "part-page" / "product-wing.json").read_text(encoding="utf-8"))
UNSYMMETRIC = [0.0, 30.0, -60.0, 90.0, 45.0]  # from side A: unsymmetric and unbalanced, so a wrong order or turn shows
QUASI = [45.0, -45.0, 0.0, 90.0, 90.0, 0.0, -45.0, 45.0]
FORBIDDEN = re.compile(r"\b(carries|carry|strong enough|margin|safety factor|reserve factor|passes|fails)\b", re.IGNORECASE)


def lamina():
    return library_material(MATERIAL).lamina


def adhesive(**more) -> dict:
    return {"shear_modulus_MPa": 1000.0, "thickness_mm": 0.1, "shear_strength_MPa": 30.0, **more}


def asked(**more) -> dict:
    """A flush repair of a 10 mm hole in 3 steps of 5 mm on the wall W1: it reaches 15 mm from its middle."""
    return {"wall": "W1", "at": {"point_mm": [150.0, 30.0, 0.0]}, "damage_diameter_mm": 10.0, "kind": "flush", "cut_from": "side_a",
            "steps": 3, "step_length_mm": 5.0, "plies_per_step": 1, "cover": None, "patch": None, "adhesive": adhesive(), **more}


def wing_request(**more) -> dict:
    """The contract's example repair on the example wing's lower skin: a 25 mm hole, flush, 4 steps of 12.5 mm."""
    return {"wall": "W2", "at": {"point_mm": [200.0, 250.0, -10.0]}, "damage_diameter_mm": 25.0, "kind": "flush", "cut_from": "side_a",
            "steps": 4, "step_length_mm": 12.5, "plies_per_step": 1, "cover": None, "patch": None, "adhesive": adhesive(), **more}


def one_region(walls, angles, supports, loads, zero=(1.0, 0.0, 0.0)) -> dict:
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "name": "Skin", "walls": list(walls), "zero_degrees": list(zero),
                         "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in angles]}],
            "supports": supports, "loads": loads}


def plain(answer: dict) -> None:
    """The answer's words keep the product's rules (ADR-0136): no strength, margin or verdict word, no ratio of the two loads, and
    "elastic limit load" never shortened."""
    for text in (answer["says"], answer["basis"]):
        assert not FORBIDDEN.search(text), text
        assert "limit load" not in text.replace("elastic limit load", ""), text
    assert answer["not_the_strength"] == NOT_THE_STRENGTH == "Not the repair's strength: the adhesive yields before it fails."
    assert answer["schema"] == SCHEMA and answer["state"] == "checked" and answer["setup_check"] == "ready"


# --- the angle convention, against the engine -----------------------------------------------------------------------------------------

N_WALL = np.array([120e3, -40e3, 70e3])  # N/m in the wall's own axes: its principal load lies 20.6 degrees off the 0 degree direction
M_WALL = np.array([40.0, -15.0, 20.0])  # N m/m: a moment beside it, bending stresses as large as the stretching, so the order shows


def in_load_axes(plies_from_a, theta: float, cut_from: str, stack) -> tuple[list, list, Loads]:
    """The wall's own laminate and its faces' stresses under N_WALL and M_WALL, and the repair's laminate (`stack`, lowest first, angles
    from the load) and its faces' stresses under the same loads written in the repair's axes: x along the load at theta, z out of the
    side cut from. Turned by theta about the normal out of side A, N and M are T(theta) N and T(theta) M (the engine's
    `stress_transformation`); seen from side B, y and z change sign, so Nxy, Mx and My do too."""
    wall = engine_plies([(lamina(), a, PLY_MM) for a in plies_from_a])  # side B first, z out of side A
    eps, kappa = midplane_response(wall, Loads(Nx=N_WALL[0], Ny=N_WALL[1], Nxy=N_WALL[2], Mx=M_WALL[0], My=M_WALL[1], Mxy=M_WALL[2]))
    n, m = stress_transformation(theta) @ N_WALL, stress_transformation(theta) @ M_WALL
    if cut_from == "side_b":
        n, m = n * np.array([1, 1, -1]), m * np.array([-1, -1, 1])
    loads = Loads(Nx=n[0], Ny=n[1], Nxy=n[2], Mx=m[0], My=m[1], Mxy=m[2])
    repair = [Ply(material=lamina(), angle_deg=a, thickness_m=PLY_MM * 1e-3) for a in stack]
    eps_r, kappa_r = midplane_response(repair, loads)
    return ply_surfaces(wall, eps, kappa), ply_surfaces(repair, eps_r, kappa_r), loads


@pytest.mark.parametrize("cut_from", SIDES)
def test_a_walls_stack_turned_into_the_loads_axes_gives_every_ply_the_engines_own_stress_cut_from_either_side(cut_from):
    """The wall's own laminate (the setup's plies from side A, the engine's z out of side A, `part_setup.engine_plies`) under N and M
    in its own axes, and the repair's laminate (`stack_in_load_axes`: the side cut from on top, angles from the load's direction) under
    the same N and M in the load's axes, give every ply face the same stress in its fibre axes by the engine's laminate theory, on an
    unsymmetric, unbalanced stack bent as well as stretched: sigma1 and sigma2 alike, tau12 alike cut from side A and of the other sign
    cut from side B, whose fibre axes are turned over with the laminate. So the first ply to fail and its ratio are the engine's own
    both ways. The load lies 20.6 degrees off the wall's 0 degree direction."""
    big, across, theta = (float(v[0]) for v in principal_loads(N_WALL))
    assert abs(theta) > 10 and stress_transformation(theta) @ N_WALL == pytest.approx([big, across, 0.0], abs=1e-6)
    stack = stack_in_load_axes(UNSYMMETRIC, theta, cut_from)
    own, cut, loads = in_load_axes(UNSYMMETRIC, theta, cut_from, stack)
    n = len(UNSYMMETRIC)
    for from_a in range(n):
        k = n - 1 - from_a  # the wall's own index, side B first
        faces = (own[2 * k], own[2 * k + 1])  # side B's face, side A's
        if cut_from == "side_a":  # side A on top: the same order and the same faces
            other, sign = (cut[2 * k], cut[2 * k + 1]), 1.0
        else:  # side B on top: side A's ply lowest, its side A face at the bottom
            other, sign = (cut[2 * from_a + 1], cut[2 * from_a]), -1.0
        for mine, theirs in zip(faces, other, strict=True):
            assert theirs.stress_12[:2] == pytest.approx(mine.stress_12[:2], rel=1e-9, abs=1e-3)
            assert theirs.stress_12[2] == pytest.approx(sign * mine.stress_12[2], rel=1e-9, abs=1e-3)
    wall = engine_plies([(lamina(), a, PLY_MM) for a in UNSYMMETRIC])
    repair = [Ply(material=lamina(), angle_deg=a, thickness_m=PLY_MM * 1e-3) for a in stack]
    assert first_ply_failure(repair, loads).strength_ratio == pytest.approx(
        first_ply_failure(wall, Loads(Nx=N_WALL[0], Ny=N_WALL[1], Nxy=N_WALL[2], Mx=M_WALL[0], My=M_WALL[1], Mxy=M_WALL[2])).strength_ratio,
        rel=1e-9)


@pytest.mark.parametrize("cut_from", SIDES)
def test_the_rules_mirror_gives_the_plies_other_stresses_so_the_check_above_tells_them_apart(cut_from):
    """The check above fails for each way of getting the convention wrong: the other side's turn of the angles, or the other order."""
    theta = float(principal_loads(N_WALL)[2][0])
    right = stack_in_load_axes(UNSYMMETRIC, theta, cut_from)
    other_side = "side_b" if cut_from == "side_a" else "side_a"
    for wrong in (turned(UNSYMMETRIC[::-1] if cut_from == "side_a" else UNSYMMETRIC, theta, other_side), right[::-1]):
        own, cut, _ = in_load_axes(UNSYMMETRIC, theta, cut_from, wrong)
        _, kept, _ = in_load_axes(UNSYMMETRIC, theta, cut_from, right)
        mine = np.array([face.stress_12[:2] for face in kept])
        theirs = np.array([face.stress_12[:2] for face in cut])
        assert np.abs(theirs - mine).max() > 0.05 * np.abs(mine).max()  # the right turn agrees to 1e-9 (above); these miss by 15 % or more
@pytest.mark.parametrize("cut_from", SIDES)
def test_a_ply_turned_lies_along_the_same_fibre_in_space_and_a_cover_or_patch_ply_is_turned_as_the_walls_own(cut_from):
    """In space: a wall's ply at angle a lies along cos a e0 + sin a (n_A x e0), e0 its 0 degree direction and n_A the normal out of
    side A. The repair's x is the load's direction d (at theta from e0), its z the normal out of the side cut from, and the engine's
    angle b turns from x about z (ADR-0004): the fibre cos b d + sin b (z x d). `turned` gives the same fibre, for the wall's plies, a
    cover's and a patch's alike, at loads all round."""
    e0, n_a = np.array([0.6, 0.8, 0.0]), np.array([0.0, 0.0, 1.0])
    across = np.cross(n_a, e0)
    angles = [-90.0, -60.0, -45.0, -10.0, 0.0, 15.0, 30.0, 45.0, 72.5, 90.0]
    for theta in (-89.0, -45.0, -26.0, 0.0, 12.0, 60.0, 90.0):
        d = math.cos(math.radians(theta)) * e0 + math.sin(math.radians(theta)) * across
        z = n_a if cut_from == "side_a" else -n_a
        for a, b in zip(angles, turned(angles, theta, cut_from), strict=True):
            fibre = math.cos(math.radians(a)) * e0 + math.sin(math.radians(a)) * across
            repair = math.cos(math.radians(b)) * d + math.sin(math.radians(b)) * np.cross(z, d)
            assert abs(float(fibre @ repair)) == pytest.approx(1.0, abs=1e-12)  # parallel: a ply's direction has no sense
            assert -90 < b <= 90


@pytest.mark.parametrize("cut_from", SIDES)
def test_the_engines_flush_repair_cuts_the_plies_of_the_side_cut_from_and_an_external_patch_is_turned_as_the_wall(cut_from, wing_setup):
    """Read back by the engine, a flush repair of 3 steps on a wall [0/30/-60/90/45] turned 20 degrees removes the three plies of the
    side cut from, [0/30/-60] from side A and [45/90/-60] from side B: the engine's patch (deepest first) is those plies turned, its
    step 1 the outermost; an external patch's plies listed at the wall's own angles come back at the wall's turned angles, in the order
    given."""
    part_map, setup = wing_setup
    stack = list(UNSYMMETRIC)  # its two sides' outer plies differ, so the side cut from shows
    setup = copy.deepcopy(setup)
    setup["regions"][0]["plies"] = [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in stack]
    flush = read_repair(wing_request(steps=3, cut_from=cut_from), setup, part_map)
    repair, _ = repair_from_dict(repair_file(flush, 20.0))
    from_cut = stack if cut_from == "side_a" else stack[::-1]  # the side cut from first
    assert repair.patch_angles == turned(from_cut[:3][::-1], 20.0, cut_from)  # deepest first
    assert repair.parent_ply_step(repair.plies) == 1 and repair.parent_angles[-1] == turned([from_cut[0]], 20.0, cut_from)[0]
    patch = {"angles_degrees": [stack[0], stack[2], stack[3]], "overlap_mm": 10.0, "shape": "round"}
    external = read_repair(wing_request(kind="external", steps=3, cut_from=cut_from, patch=patch), setup, part_map)
    repair, _ = repair_from_dict(repair_file(external, 20.0))
    assert repair.patch_angles == turned(patch["angles_degrees"], 20.0, cut_from)
    assert set(repair.patch_angles) <= set(repair.parent_angles)


# --- the load -----------------------------------------------------------------------------------------------------------------------

def test_the_principal_loads_are_the_eigenvalues_and_the_direction_turns_the_load_onto_them():
    """For random [Nx, Ny, Nxy]: the two principal loads are the eigenvalues of [[Nx, Nxy], [Nxy, Ny]], the one returned first is the
    larger in size, signed, and the engine's transformation to its direction gives [N1, N2, 0]; the direction is in (-90, 90]."""
    generator = np.random.default_rng(175)
    N = generator.normal(size=(200, 3)) * np.array([1e5, 5e4, 3e4])
    big, across, theta = principal_loads(N)
    for row, b, a, t in zip(N, big, across, theta, strict=True):
        values = np.linalg.eigvalsh(np.array([[row[0], row[2]], [row[2], row[1]]]))
        assert sorted([b, a]) == pytest.approx(sorted(values), rel=1e-12, abs=1e-6)
        assert abs(b) >= abs(a)
        assert stress_transformation(float(t)) @ row == pytest.approx([b, a, 0.0], abs=1e-9 * np.abs(row).max())
        assert -90 < t <= 90
    assert [float(v[0]) for v in principal_loads([0.0, -5.0, 0.0])] == [-5.0, 0.0, 90.0]  # a compression across: 90, not -90
    assert float(wrap(-90.0)) == 90.0 and float(wrap(270.0)) == 90.0 and float(wrap(-100.0)) == 80.0


def test_the_load_at_the_site_is_the_largest_principal_load_within_the_reach_signed():
    place = np.array([[0.0, 0.0, 0.0], [0.010, 0.0, 0.0], [0.020, 0.0, 0.0], [0.0, 0.016, 0.0]])
    N = np.array([[100.0, 0.0, 0.0], [-300.0, 0.0, 0.0], [0.0, 0.0, 500.0], [1e6, 0.0, 0.0]])
    found = load_at_site(N, place, np.zeros(3), 0.015)  # the last two lie outside the reach
    assert (found.row, found.running, found.across, found.direction, found.points) == (1, -300.0, 0.0, 0.0, 2)
    with pytest.raises(PartRepairRefused, match="No point of the solve lies within the repair's reach"):
        load_at_site(N, place + 1.0, np.zeros(3), 0.015)


def test_the_engines_lap_gives_the_same_elastic_limit_load_for_a_load_of_either_sign_and_shear_of_the_other_sign(wing_setup):
    """The engine's lap is linear and takes tension positive: under -T the shear is the shear under T with its sign changed, and the
    elastic limit load, the load's size times the strength over the largest shear, is the same. The file states the load with its
    sign, and the repair page holds it to the limit by its size."""
    part_map, setup = wing_setup
    repair, _ = repair_from_dict(repair_file(read_repair(wing_request(), setup, part_map), 12.0))
    pulled, pushed = repair_lap(repair, 150e3), repair_lap(repair, -150e3)
    assert pushed.peak_shear[0] == pytest.approx(-pulled.peak_shear[0], rel=1e-12)
    assert elastic_limit_load(pushed) == pytest.approx(elastic_limit_load(pulled), rel=1e-12)


# --- the site and the fit, on a mesh drawn here --------------------------------------------------------------------------------------

def tee_mesh(size_mm: float = 10.0):
    """A skin W1 200 x 100 mm at z = 0 and a web W2 30 mm tall standing on it along y = 50 mm, sharing its nodes there; in metres."""
    nx, ny, nz = round(200 / size_mm), round(100 / size_mm), round(30 / size_mm)
    nodes, index = [], {}

    def node(p) -> int:
        key = tuple(round(v, 9) for v in p)
        if key not in index:
            index[key] = len(nodes)
            nodes.append(key)
        return index[key]

    elements, wall_of = [], []
    for i in range(nx):
        for j in range(ny):
            corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
            elements.append([node((a * size_mm * 1e-3, b * size_mm * 1e-3, 0.0)) for a, b in corners])
            wall_of.append("W1")
        for k in range(nz):
            corners = [(i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1)]
            elements.append([node((a * size_mm * 1e-3, 0.050, b * size_mm * 1e-3)) for a, b in corners])
            wall_of.append("W2")
    mesh = quadratic(ShellMesh(nodes=np.array(nodes), elements=np.array(elements)))
    return mesh, np.array(wall_of, dtype=object)


def test_the_site_is_the_nearest_point_of_the_walls_mid_surface_and_how_far_the_point_written_is_from_it():
    mesh, wall_of = tee_mesh()
    site, off = site_on_wall(mesh, wall_of, "W1", np.array([0.1234, 0.0321, 0.004]))
    assert site == pytest.approx([0.1234, 0.0321, 0.0], abs=1e-12) and off == pytest.approx(0.004, abs=1e-12)
    site, off = site_on_wall(mesh, wall_of, "W1", np.array([-0.003, 0.120, 0.004]))  # beyond a corner: the corner
    assert site == pytest.approx([0.0, 0.100, 0.0], abs=1e-12) and off == pytest.approx(math.sqrt(9 + 400 + 16) * 1e-3, rel=1e-12)
    a, b, c = np.array([[0.0, 0.0, 0.0]]), np.array([[1.0, 0.0, 0.0]]), np.array([[0.0, 1.0, 0.0]])
    for point, nearest in (([0.2, 0.3, 5.0], [0.2, 0.3, 0.0]), ([2.0, -1.0, 1.0], [1.0, 0.0, 0.0]), ([0.5, -2.0, 0.0], [0.5, 0.0, 0.0]),
                           ([1.0, 1.0, 0.0], [0.5, 0.5, 0.0])):
        assert closest_on_triangles(np.array(point), a, b, c)[0] == pytest.approx(nearest, abs=1e-12)
    assert point_tolerance_mm(3.0) == 5.0 and point_tolerance_mm(9.6) == 9.6


def test_the_nearest_line_is_a_joint_where_another_wall_shares_the_walls_nodes_inside_it_and_an_edge_where_one_element_has_a_side():
    """On the skin, the web's seam along y = 50 mm is a joint (its nodes are the web's too, and the skin's elements lie on both sides
    of it); the skin's four sides are its edges. From (100, 30): the joint 20 mm away, the nearest edge 30 mm; from (100, 85): the
    edge at y = 100, 15 mm, before the joint at 35 mm. The web's own lower side is its edge, where it meets the skin."""
    mesh, wall_of = tee_mesh()
    line = nearest_line(mesh, wall_of, "W1", np.array([0.100, 0.030, 0.0]))
    assert (line.is_, line.meets, line.distance_m) == ("joint", ("W2",), pytest.approx(0.020, abs=1e-12))
    assert line.at == pytest.approx([0.100, 0.050, 0.0], abs=1e-12)
    edge = nearest_line(mesh, wall_of, "W1", np.array([0.100, 0.030, 0.0]), ("edge",))
    assert (edge.is_, edge.meets, edge.distance_m) == ("edge", (), pytest.approx(0.030, abs=1e-12))
    line = nearest_line(mesh, wall_of, "W1", np.array([0.100, 0.085, 0.0]))
    assert (line.is_, line.distance_m) == ("edge", pytest.approx(0.015, abs=1e-12))
    web = nearest_line(mesh, wall_of, "W2", np.array([0.100, 0.050, 0.004]))
    assert (web.is_, web.meets, web.distance_m) == ("edge", ("W1",), pytest.approx(0.004, abs=1e-12))
    assert nearest_line(mesh, wall_of, "W2", np.array([0.100, 0.050, 0.004]), ("joint",)) is None  # its seam is its edge


# --- the request ----------------------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def wing_setup() -> tuple[dict, dict]:
    """The example wing's part map and the part page's default setup (`tests/fixtures/part-page/product-wing.json`): public, read
    without meshing."""
    return WING["read"]["map"], WING["setup"]


def test_a_repair_is_read_with_its_reach_and_what_its_wall_gives_it(wing_setup):
    part_map, setup = wing_setup
    read = read_repair(wing_request(), setup, part_map)
    assert (read.wall, read.wall_name, read.region, read.kind, read.cut_from, read.at_lowest) == ("W2", "Lower skin", "R1", "flush", "side_a", False)
    assert (read.material, read.dataset, read.ply_thickness_mm, read.wall_stack) == (MATERIAL, None, PLY_MM, tuple(QUASI))
    assert read.cover_radius_mm == read.reach_mm == pytest.approx(12.5 + 3 * 12.5) and read.panel_mm == 200.0
    covered = read_repair(wing_request(cover={"angles_degrees": [45], "overlap_mm": 12.5}, plies_per_step=None), setup, part_map)
    assert covered.reach_mm == pytest.approx(62.5) and covered.panel_mm == 250.0 and covered.plies_per_step == 1
    lowest = read_repair(wing_request(at={"lowest_strength_ratio": True}), setup, part_map)
    assert lowest.at_lowest and lowest.said()["at"] == {"lowest_strength_ratio": True}
    strip = read_repair(wing_request(kind="external", steps=2, patch={"angles_degrees": [0, 45], "overlap_mm": 10.0, "shape": "strip"}),
                        setup, part_map)
    assert strip.cover_radius_mm == pytest.approx(12.5 + 10 + 12.5) and strip.panel_mm == 140.0
    assert strip.reach_mm == pytest.approx(math.hypot(35.0, 70.0)) == repair_reach_mm(35.0, 140.0, "strip")
    assert [panel_side_mm(r) for r in (15.0, 15.01, 37.5, 50.0)] == [60.0, 70.0, 150.0, 200.0]


def _two_materials(setup):
    setup["regions"][0]["plies"][0]["material"] = "as4-8552"


def _two_thicknesses(setup):
    setup["regions"][0]["plies"][0]["thickness_mm"] = 0.2


def _own_material(setup):
    """Every ply of R1 of a material the setup states by its constants (ADR-0168 amendment 2): the engine's repair takes the library's."""
    setup["materials"] = [{"id": "M1", "name": "Our tape", "E1_MPa": 160000, "E2_MPa": 9000, "G12_MPa": 5000, "nu12": 0.3}]
    for ply in setup["regions"][0]["plies"]:
        ply["material"] = "M1"
        ply.pop("dataset", None)


@pytest.mark.parametrize(("change", "words"), [
    ({"wall": "W12"}, "The repair's wall W12 is not a wall of the part map"),
    ({"colour": "red"}, "The repair has 'colour', which it does not take"),
    ({"kind": None}, "The repair's kind is flush (a stepped cut filled level) or external"),
    ({"kind": "scarf"}, "The repair's kind is flush (a stepped cut filled level) or external"),
    ({"cut_from": "outside"}, "The repair's cut_from is side_a or side_b"),
    ({"steps": 0}, "The repair's steps is a whole number, 1 or more"),
    ({"steps": 2.5}, "The repair's steps is a whole number, 1 or more"),
    ({"steps": True}, "The repair's steps is a whole number, 1 or more"),
    ({"plies_per_step": 0}, "The repair's plies_per_step is a whole number, 1 or more"),
    ({"step_length_mm": -12.5}, "The repair's step_length_mm is more than 0"),
    ({"damage_diameter_mm": 0}, "The repair's damage_diameter_mm is more than 0"),
    ({"damage_diameter_mm": "25 mm"}, "The repair's damage_diameter_mm is not a number"),
    ({"at": {"point_mm": [200.0, 250.0]}}, "The repair's point_mm is three numbers"),
    ({"at": {"point_mm": [1, 2, 3], "lowest_strength_ratio": True}}, "The repair's at is"),
    ({"at": {"lowest_strength_ratio": False}}, "The repair's lowest_strength_ratio is true"),
    ({"kind": "external"}, "An external repair needs its patch"),
    ({"kind": "external", "patch": {"angles_degrees": [0, 45, -45, 90], "overlap_mm": 10.0}}, "The repair's patch has no shape"),
    ({"kind": "external", "patch": {"angles_degrees": [0, 45, -45, 90], "overlap_mm": 10.0, "shape": "oval"}}, "The patch's shape is round"),
    ({"kind": "external", "patch": {"angles_degrees": [0, 45], "overlap_mm": 10.0, "shape": "round"}},
     "This repair cannot be made: 4 steps of 1 plies make a patch of 4 plies, and 2 are listed"),
    ({"kind": "external", "cover": {"angles_degrees": [45], "overlap_mm": 10.0},
      "patch": {"angles_degrees": [0, 45, -45, 90], "overlap_mm": 10.0, "shape": "round"}}, "An external patch has no cover plies"),
    ({"patch": {"angles_degrees": [0], "overlap_mm": 1.0, "shape": "round"}}, "A flush repair's patch is the wall's own plies"),
    ({"cover": {"angles_degrees": [], "overlap_mm": 12.5}}, "The repair's cover's angles_degrees is a list of ply angles"),
    ({"cover": {"angles_degrees": [120], "overlap_mm": 12.5}}, "The repair's cover's angles are from -90 to 90 degrees"),
    ({"cover": {"angles_degrees": [45]}}, "The repair's cover has no overlap_mm"),
    ({"adhesive": {"shear_modulus_MPa": 1000.0, "thickness_mm": 0.1}}, "The repair's adhesive has no shear_strength_MPa"),
    ({"adhesive": adhesive(shear_modulus_MPa=-1.0)}, "This repair cannot be made: [adhesive]: The adhesive's shear modulus must be"),
    ({"adhesive": adhesive(thickness_mm=0.3)}, "This repair cannot be made: The bondline (0.3 mm) must be thinner than the plies of one step"),
    ({"steps": 9}, "This repair cannot be made: 9 steps of 1 plies remove 9 plies, and the laminate has 8"),
    ({"steps": 8, "step_length_mm": 30.0}, "The repair reaches 222.5 mm from its middle, and the lower skin (W2) is 422.7 mm across"),
    ({"wall": "W4"}, "The repair reaches 50 mm from its middle, and the rear spar (W4) is 29.71 mm across at its narrowest: it cannot lie on that wall"),
])
def test_a_repair_that_is_not_one_is_refused_in_a_plain_sentence(wing_setup, change, words):
    part_map, setup = wing_setup
    with pytest.raises(PartRepairRefused) as refused:
        read_repair(wing_request(**change), setup, part_map)
    assert str(refused.value).startswith(words), str(refused.value)
    assert isinstance(refused.value, PartSolveRefused) and "/" not in str(refused.value).replace("N/mm", "")


@pytest.mark.parametrize(("change", "words"), [
    (_two_materials, "Region R1, which holds the lower skin (W2), has plies of 2 materials: the engine's repair cuts a laminate of one ply material"),
    (_two_thicknesses, "Region R1, which holds the lower skin (W2), has plies of 2 thicknesses"),
    (_own_material, "Region R1, which holds the lower skin (W2), is of M1, a material the setup states by its constants: the engine's "
                    "repair cuts a laminate of a library ply material"),
    (lambda setup: setup["regions"][0]["walls"].remove("W2"), "The lower skin (W2) is in no region of the setup"),
])
def test_a_wall_whose_region_is_not_one_laminate_of_one_ply_is_refused(wing_setup, change, words):
    part_map, setup = wing_setup
    setup = copy.deepcopy(setup)
    change(setup)
    with pytest.raises(PartRepairRefused, match=re.escape(words)):
        read_repair(wing_request(), setup, part_map)


def test_the_repair_file_is_the_engines_own_table_read_back_and_worked_by_hand(wing_setup):
    """The file names the library's ply at the setup's thickness, the stack in the load's axes, the steps, the cover turned with it,
    the adhesive as written (its optional values passed on), a square panel twice the repair's width and the load; the engine
    reads it back and works it, in the same units, to the report the repair page's own analysis gives."""
    part_map, setup = wing_setup
    read = read_repair(wing_request(cover={"angles_degrees": [45.0], "overlap_mm": 12.5}, adhesive=adhesive(poisson=0.35, peel_strength_MPa=40.0)),
                       setup, part_map)
    file = repair_file(read, 30.0, 142.3, "Lower skin repair", "Cut from a wall")
    assert file["parent"] == {"library": MATERIAL, "ply_thickness": PLY_MM, "layup": list(stack_in_load_axes(QUASI, 30.0, "side_a"))}
    assert file["cover"] == {"layup": [15.0], "overlap": 12.5} and file["panel"] == {"length": 250.0, "width": 250.0}
    assert file["adhesive"] == {"shear_modulus": 1000.0, "thickness": 0.1, "shear_strength": 30.0, "poisson": 0.35, "peel_strength": 40.0}
    assert file["applied"] == {"load": 142.3} and file["kind"] == "flush" and file["steps"] == {"count": 4, "length": 12.5, "plies": 1}
    repair, load = repair_from_dict(json.loads(json.dumps(file)))
    assert load == pytest.approx(142.3e3) and repair.cover_radius_m == pytest.approx(62.5e-3)
    report = repair_report(repair, "mm-MPa", load)
    assert report["lap"]["load"] == pytest.approx(142.3) and report["lap"]["answer"]["elastic_limit_load"] > 0
    assert report["sizes"]["repair_diameter"] == pytest.approx(125.0)


# --- real parts, solved -----------------------------------------------------------------------------------------------------------

STRIP = (300.0, 60.0)  # the strip, mm: long enough that the clamp's restraint has died away at its middle
FORCE = 1200.0  # N on the strip's free end: 20 N/mm along it
ZERO = (math.cos(math.radians(30)), math.sin(math.radians(30)), 0.0)  # the strip's 0 degree direction, 30 degrees off its length


@pytest.fixture(scope="module")
def parts(tmp_path_factory) -> dict[str, tuple[Path, dict]]:
    """The strip, the library's stiffened skin and skin panel, and a plate, drawn once, each with its map."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    drawn = Drawn(tmp_path_factory.mktemp("repair-parts"))
    files = {"strip": drawn.write(lambda occ: occ.addRectangle(0, 0, 0, *STRIP), "strip.step"),
             "tee": drawn.write(stiffened_skin_surfaces, "tee.step"),
             "panel": drawn.write(skin_panel_surface, "panel.step"),
             "plate": drawn.write(lambda occ: occ.addRectangle(0, 0, 0, 200, 200), "plate.step")}
    return {name: (path, read_part_map(path)) for name, path in files.items()}


def strip_setup(force: float = FORCE, angles=QUASI) -> dict:
    """The strip clamped at its end E4 (x = 0) and pulled along its length at its end E2 (x = 300 mm); its fibres 30 degrees off it."""
    return one_region(["W1"], angles, [{"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "clamped"}],
                      [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E2"}], "force_N": [force, 0.0, 0.0]}], zero=ZERO)


@needs_gmsh
@needs_ccx
def test_a_pulled_strips_repair_takes_the_bars_running_load_along_its_length_and_the_engines_lap_on_the_stack_turned_by_hand(parts):
    """The strip pulled by F carries N = F / b along its length away from its ends, which lies at -30 degrees from its 0 degree
    direction. The repair at its middle takes that load to 1 % and its direction to half a degree, and its elastic limit load is the
    engine's lap of the repair a hand would cut: the setup's stack reversed (side A on top) and turned by +30 degrees, at F / b."""
    path, mapped = parts["strip"]
    answer = repair_part(path, mapped, strip_setup(), asked(), element_size_mm=5.0)
    plain(answer)
    load = answer["load"]
    assert load["running_N_per_mm"] == pytest.approx(FORCE / STRIP[1], rel=0.01) and load["sense"] == "tension"
    assert load["direction_degrees"] == pytest.approx(-30.0, abs=0.5)
    assert abs(load["across_N_per_mm"]) < 0.01 * FORCE / STRIP[1] and load["points"] > 0 and load["reach_mm"] == 15.0
    assert answer["site"]["at_mm"] == pytest.approx([150.0, 30.0, 0.0], abs=1e-9) and answer["site"]["off_by_mm"] == pytest.approx(0.0, abs=1e-9)
    assert answer["site"]["edge_mm"] == pytest.approx(30.0, abs=1e-6) and answer["site"]["edge"]["is"] == "edge"
    hand = {"units": "mm-MPa", "kind": "flush", "parent": {"library": MATERIAL, "ply_thickness": PLY_MM, "layup": [float(wrap(a + 30.0)) for a in QUASI[::-1]]},
            "damage": {"diameter": 10.0}, "steps": {"count": 3, "length": 5.0}, "adhesive": {"shear_modulus": 1000.0, "thickness": 0.1, "shear_strength": 30.0},
            "panel": {"length": 60.0, "width": 60.0}, "applied": {"load": FORCE / STRIP[1]}}
    repair, force = repair_from_dict(hand)
    expected = elastic_limit_load(repair_lap(repair, force)) / 1e3
    assert answer["hand"]["elastic_limit_load_N_per_mm"] == pytest.approx(expected, rel=0.005)
    assert answer["elastic"] is (load["running_N_per_mm"] < answer["hand"]["elastic_limit_load_N_per_mm"]) is True
    assert answer["says"] == (f"The adhesive stays elastic at wall W1's load at the repair: {load['running_N_per_mm']:.4g} N/mm of tension "
                              f"there, and its elastic limit load is {answer['hand']['elastic_limit_load_N_per_mm']:.4g} N/mm.")
    assert answer["repair_file"]["applied"]["load"] == pytest.approx(load["running_N_per_mm"], rel=1e-5)
    assert answer["repair_file"]["source"].startswith("Cut from wall W1") and "calculix" not in answer["repair_file"]["source"].lower(), (
        "the repair page shows the source to the engineer, who is never told the solver's name")
    assert answer["repair"]["stack_in_load_axes_degrees"] == list(stack_in_load_axes(QUASI, load["direction_degrees"], "side_a"))
    stated, stated_load = repair_from_dict(answer["repair_file"])  # the file the answer holds, read back: the hand calculation's own report
    assert answer["hand"]["report"] == repair_report(stated, "mm-MPa", stated_load)


@needs_gmsh
@needs_ccx
def test_a_pushed_strips_repair_keeps_its_push_and_is_never_followed_as_a_pull(parts):
    """Pushed, the strip's load is the pull's with its sign changed: the answer says compression, the file states a push, so the
    runs that follow a pull to its end refuse it where they would answer a pull's load (ADR-0175 amendment 1), and the elastic limit load is the pull's; the basis says the wall's buckling at the repair is not checked."""
    path, mapped = parts["strip"]
    pulled = repair_part(path, mapped, strip_setup(), asked(), element_size_mm=5.0)
    pushed = repair_part(path, mapped, strip_setup(-FORCE), asked(), element_size_mm=5.0)
    plain(pushed)
    assert pushed["load"]["sense"] == "compression"
    assert pushed["load"]["running_N_per_mm"] == pytest.approx(-pulled["load"]["running_N_per_mm"], rel=1e-5)
    assert pushed["repair_file"]["applied"]["load"] == pytest.approx(-pulled["repair_file"]["applied"]["load"], rel=1e-5)
    assert A_PULL in ply_needs(*repair_from_dict(pushed["repair_file"])) and A_PULL not in ply_needs(*repair_from_dict(pulled["repair_file"]))
    assert pushed["hand"]["elastic_limit_load_N_per_mm"] == pytest.approx(pulled["hand"]["elastic_limit_load_N_per_mm"], rel=1e-4)
    assert "of compression there" in pushed["says"]
    assert "The load is compressive" in pushed["basis"] and "buckling at the repair is not checked" in pushed["basis"]


@needs_gmsh
@needs_ccx
def test_an_unsymmetric_walls_repair_cut_from_side_b_lists_its_stack_from_side_a_turned_the_other_way(parts):
    path, mapped = parts["strip"]
    answer = repair_part(path, mapped, strip_setup(angles=UNSYMMETRIC), asked(cut_from="side_b"), element_size_mm=5.0)
    theta = answer["load"]["direction_degrees"]
    assert answer["repair"]["stack_in_load_axes_degrees"] == [round(float(wrap(theta - a)), 9) for a in UNSYMMETRIC]
    assert answer["repair"]["patch_in_load_axes_degrees"] == [round(float(wrap(theta - a)), 9) for a in UNSYMMETRIC[-3:]]


@needs_gmsh
@needs_ccx
def test_a_repair_across_the_line_where_a_web_joins_the_skin_is_refused_naming_the_web(parts):
    """The library's stiffened skin: its web stands on the skin along y = 50 mm, a joint inside the skin, not an edge of it. A repair
    reaching 25 mm from (100, 30) would cross it, 20 mm away, and is refused; one reaching 15 mm from (100, 80) lies clear of it and of
    the skin's edge at y = 100 mm, 20 mm away, which the answer names."""
    path, mapped = parts["tee"]
    stated = one_region(["W1", "W2"], QUASI, [{"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "clamped"}],
                        [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E2"}], "force_N": [500.0, 0.0, 0.0]}])
    wide = asked(at={"point_mm": [100.0, 30.0, 0.0]}, cover={"angles_degrees": [45], "overlap_mm": 10.0})
    with pytest.raises(PartRepairRefused) as refused:
        repair_part(path, mapped, stated, wide, element_size_mm=5.0)
    assert str(refused.value) == (
        "The repair does not fit on wall W1 there: the line where wall W2 joins it is 20 mm from the site at (100, 30, 0) mm, and the repair "
        "reaches 25 mm from its middle. A repair must lie on its wall, clear of its edges and of every wall joined to it, and one across a "
        "joint is not one this check makes: choose a site at least 25 mm from them, or a smaller repair")
    answer = repair_part(path, mapped, stated, asked(at={"point_mm": [100.0, 80.0, 0.0]}), element_size_mm=5.0)
    plain(answer)
    assert answer["site"]["edge"] == {"is": "edge", "edge": "E3", "meets": [], "names": [], "at_mm": pytest.approx([100.0, 100.0, 0.0], abs=1e-6)}
    assert answer["site"]["edge_mm"] == pytest.approx(20.0, abs=1e-6)


@needs_gmsh
@needs_ccx
def test_a_repair_past_a_holes_edge_or_a_walls_edge_is_refused_naming_it_and_a_point_off_the_wall_with_its_distance(parts):
    """The library's skin panel, 200 x 80 mm with holes of 10 and 16 mm at (50, 40) and (150, 40): a repair reaching 25 mm from
    (70, 40) would cross the 10 mm hole's edge, 15 mm away, by the file's own circle; one from (100, 12) its edge E1, 12 mm away; a
    point 9 mm above the panel is farther than the 5 mm a site may be off it."""
    path, mapped = parts["panel"]
    stated = one_region(["W1"], QUASI, [{"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "clamped"}],
                        [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E2"}], "force_N": [500.0, 0.0, 0.0]}])
    cover = {"angles_degrees": [45], "overlap_mm": 10.0}
    with pytest.raises(PartRepairRefused, match=re.escape("The repair does not fit on wall W1 there: the edge of its hole H1 is 15 mm from "
                                                          "the site at (70, 40, 0) mm, and the repair reaches 25 mm from its middle.")):
        repair_part(path, mapped, stated, asked(at={"point_mm": [70.0, 40.0, 0.0]}, cover=cover), element_size_mm=4.0)
    with pytest.raises(PartRepairRefused, match=re.escape("The repair does not fit on wall W1 there: its edge E1, which meets no other wall, "
                                                          "is 12 mm from the site at (100, 12, 0) mm")):
        repair_part(path, mapped, stated, asked(at={"point_mm": [100.0, 12.0, 0.0]}), element_size_mm=4.0)
    with pytest.raises(PartRepairRefused, match=re.escape("The point (100, 40, 9) mm is 9 mm from wall W1's mid-surface, more than the 5 mm "
                                                          "a site may be off it: its nearest point there is (100, 40, 0) mm")):
        repair_part(path, mapped, stated, asked(at={"point_mm": [100.0, 40.0, 9.0]}), element_size_mm=4.0)


@needs_gmsh
@needs_ccx
def test_a_repair_at_the_lowest_strength_ratio_is_put_where_the_solve_finds_it_and_refused_when_that_is_at_an_edge(parts):
    """A cross-ply plate pinned on its four edges under a pressure is weakest near its middle (at (98.2, 98.2) mm on a 10 mm mesh): the
    site is the mid-surface under the solve's lowest ratio, and the answer states that ratio. (A [45/-45]s plate is weakest at a corner.) The strip pulled is weakest at its clamp, at a corner of it: a repair there does not
    fit, and the edge named is the clamp or the side, whichever the ply face's point lies nearer."""
    path, mapped = parts["plate"]
    edges = [{"wall": "W1", "edge": e["id"]} for e in mapped["walls"][0]["edges"]]
    stated = one_region(["W1"], [0, 90, 90, 0], [{"id": "S1", "on": edges, "holds": "pinned"}],
                        [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 10.0, "pushes_on": "side_a"}])
    answer = repair_part(path, mapped, stated, asked(at={"lowest_strength_ratio": True}), element_size_mm=10.0)
    plain(answer)
    (wall,) = answer["part_result"]["walls"]
    assert answer["site"]["lowest_strength_ratio"] is True and answer["site"]["asked_mm"] is None
    assert answer["site"]["strength_ratio"] == wall["lowest_strength_ratio"]
    assert answer["site"]["at_mm"][:2] == pytest.approx(wall["at_mm"][:2], abs=1e-9) and answer["site"]["at_mm"][2] == pytest.approx(0.0, abs=1e-9)
    assert "the site being the place of its lowest strength ratio in the solve" in answer["basis"]
    path, mapped = parts["strip"]
    with pytest.raises(PartRepairRefused, match=r"does not fit on wall W1 there: its edge E[34], which meets no other wall, is ([\d.]+) mm from the site") as refused:
        repair_part(path, mapped, strip_setup(), asked(at={"lowest_strength_ratio": True}), element_size_mm=5.0)
    assert float(re.search(r"is ([\d.]+) mm from the site", str(refused.value)).group(1)) < 2.5  # the ply face's point nearest the clamp


@needs_gmsh
@needs_ccx
def test_the_jobs_command_writes_the_answer_its_stages_and_its_outcome_and_a_repair_that_does_not_fit_is_refused(parts, tmp_path):
    path, mapped = parts["strip"]
    for name, repair in (("fits", asked()), ("refused", asked(at={"point_mm": [150.0, 5.0, 0.0]}))):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "part.step").write_bytes(path.read_bytes())
        request = {"step": "part.step", "part_map": mapped, "setup": strip_setup(), "repair": repair, "element_size_mm": 6.0}
        (folder / "request.json").write_text(json.dumps(request), encoding="utf-8")
        run = subprocess.run([sys.executable, "-m", "anisotropy_fea.part_repair", str(folder / "request.json"), "--out", str(folder / "out"),
                              "--result", str(folder / "outcome.json"), "--progress", str(folder / "progress.json")],
                             capture_output=True, text=True, timeout=300, check=False, cwd=FEA)
        outcome = json.loads((folder / "outcome.json").read_text(encoding="utf-8"))
        progress = json.loads((folder / "progress.json").read_text(encoding="utf-8"))
        if name == "fits":
            assert run.returncode == 0, run.stdout + run.stderr
            answer = json.loads((folder / "out" / REPORT).read_text(encoding="utf-8"))
            plain(answer)
            assert outcome["status"] == "done" and outcome["message"] == answer["says"]
            assert outcome["outputs"] == {OUTPUT_KEY: str((folder / "out" / REPORT).resolve())}
            assert outcome["summary"] == {"state": "checked", "elastic": answer["elastic"], "elements": answer["part_result"]["mesh"]["elements"],
                                          "element_size_mm": 6.0, "seconds": answer["seconds"]}
            assert progress["done"] == list(STAGES) and progress["stage"] is None
            assert set(progress["timings"]) == {f"{stage}_s" for stage in STAGES}
        else:
            assert run.returncode == 2 and outcome["status"] == "refused" and not (folder / "out").exists()
            assert outcome["message"].startswith("The repair does not fit on wall W1 there: its edge E1, which meets no other wall, is 5 mm")
            assert str(tmp_path) not in outcome["message"]
            assert progress["done"] == list(STAGES[:4])


@needs_gmsh
@needs_ccx
def test_the_example_wings_lower_skin_repaired_between_its_spars_and_ribs_at_a_coarse_mesh(tmp_path, wing_setup):
    """The product's example wing, its page's default setup (root clamped, 0.5 kPa on the lower skin), at 30 mm elements: the
    example repair on the lower skin between the spars and the ribs fits, its nearest line a joint with a spar; the lower
    skin of a wing bent up by lift is in tension along its span there; and the same repair beside the front spar is refused naming it."""
    step = tmp_path / "wing.step"
    product_wing(step)
    mapped = read_part_map(step)
    _, setup = wing_setup
    answer = repair_part(step, mapped, setup, wing_request(), element_size_mm=30.0)
    plain(answer)
    assert answer["wall"] == {"id": "W2", "name": "Lower skin", "region": "R1"}
    assert answer["site"]["off_by_mm"] <= point_tolerance_mm(30.0)
    assert answer["site"]["edge"]["is"] == "joint" and answer["site"]["edge"]["meets"][0] in ("W3", "W4")
    assert answer["load"]["sense"] == "tension" and abs(answer["load"]["direction_degrees"]) < 10
    assert answer["says"].startswith("The adhesive stays elastic at the lower skin's load at the repair: ")
    with pytest.raises(PartRepairRefused, match=re.escape("The repair does not fit on the lower skin (W2) there: the line where the front "
                                                          "spar (W3) joins it is")):
        repair_part(step, mapped, setup, wing_request(at={"point_mm": [130.0, 250.0, -10.0]}), element_size_mm=30.0)
