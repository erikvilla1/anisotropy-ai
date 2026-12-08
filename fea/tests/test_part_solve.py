"""A part's surfaces solved in CalculiX from its part map and a setup (ADR-0169): CalculiX's route, which answers a part with a hole and
checks our own shell's answer as its twin since the switch (ADR-0182 amendment 4).

Each part is drawn with Gmsh's OpenCASCADE, written as a STEP file as a CAD program hands one over, mapped (`part_map`), set up and
solved, and its answer held to a closed form the engine computes, never to the solver itself: a strip clamped at one end and bent by a
force at the other against the beam the engine's bending compliance gives, and its plies' strength ratios against the engine's
first-ply failure; a strip pulled along its length, its plies' stresses against classical laminate theory, with side A up and turned
over; an unsymmetric cross-ply strip pulled, which bends toward one side, the side the engine's coupling says, and the other way when
its side A is turned over (the proof that the plies stack from side A, as the setup lists them); a plate pinned on its four edges
under a pressure on either side against Navier's series; and a stiffener's web drawn standing on a skin, joined to it along the seam.
Every solved answer must balance: its supports' forces and moments against its loads'. Then the refusals: a part drawn as solids, a 0
degree direction along a wall's normal, an edge the map does not have, a map of another file, a part its supports leave free, a
criterion the setup cannot feed; and the studio tool's command.

Every test that reads a shape skips with a reason when Gmsh is not installed (`uv sync --extra mesh`), and every test that solves when
CalculiX is not.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from part_library import plate_two_holes, product_wing, skin_panel_surface, stiffened_skin_surfaces, tube_surface
from test_plate_step import Drawn

from anisotropy_engine.failure import first_ply_failure
from anisotropy_engine.laminate import abd_matrices
from anisotropy_engine.library import library_material
from anisotropy_engine.response import Loads, abd_compliance, midplane_response
from anisotropy_engine.rotation import stress_transformation, transformed_reduced_stiffness
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_job import headline
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import engine_plies
from anisotropy_fea import part_solve
from anisotropy_fea.part_solve import (
    MESH_CHECK,
    SCHEMA,
    PartSolveRefused,
    build_model,
    default_element_size,
    read_setup,
    wall_depth,
)

FEA = Path(__file__).parents[1]
STUDIO = FEA / "tools" / "studio_tool.py"
needs_gmsh = pytest.mark.skipif(gmsh_available() is None,
                                reason="Gmsh is not available: from fea/ run `uv sync --extra mesh` (on Linux also apt install libglu1-mesa)")
needs_ccx = pytest.mark.skipif(find_ccx() is None, reason="CalculiX not found: set ANISOTROPY_CCX or put ccx on PATH (docs/installation-fea-tools.md)")


def solve(*args, **kwargs):
    """The part flow solved in CalculiX: this module holds CalculiX's route to the closed forms (ADR-0169). Since the switch our own
    shell answers a part with no hole (ADR-0182 amendment 4), held to the same closed forms in test_part_shell.py."""
    return part_solve.solve(*args, shell="calculix", **kwargs)

MATERIAL = "im7-8552"
PLY_MM = 0.18288  # the library's cured ply of IM7/8552
LENGTH, WIDTH = 200.0, 20.0  # the strip, mm
SIDE = 200.0  # the square plate, mm
CROSS_PLY = [0, 90, 0, 90, 90, 0, 90, 0]  # symmetric, so it bends without stretching and stretches without bending


def lamina():
    return library_material(MATERIAL).lamina


def engine_laminate(from_side_a: list[float]):
    """The engine's laminate of plies listed from side A, by the slices' one mapping (the setup's last ply is the engine's first)."""
    return engine_plies([(lamina(), angle, PLY_MM) for angle in from_side_a])


def plate_closed_forms():
    spec = importlib.util.spec_from_file_location("plate_closed_forms", FEA / "tools" / "plate_closed_forms.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def parts(tmp_path_factory) -> dict[str, tuple[Path, dict]]:
    """The strip, the plate, the strip drawn as two surfaces in one plane, the tee and a solid plate, drawn once, each with its map."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    drawn = Drawn(tmp_path_factory.mktemp("parts"))
    files = {"strip": drawn.write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step"),
             "plate": drawn.write(lambda occ: occ.addRectangle(0, 0, 0, SIDE, SIDE), "plate.step"),
             "split strip": drawn.write(lambda occ: (occ.addRectangle(0, 0, 0, LENGTH / 2, WIDTH),
                                                     occ.addRectangle(LENGTH / 2, 0, 0, LENGTH / 2, WIDTH)), "split-strip.step"),
             "tee": drawn.write(stiffened_skin_surfaces, "tee.step"),
             "solid": drawn.write(plate_two_holes, "solid.step")}
    return {name: (path, read_part_map(path)) for name, path in files.items()}


def part(parts, name: str, side_a_up: bool = True) -> tuple[Path, dict]:
    """A part's file and a copy of its map, with its first wall's side A turned over when asked (the map's two facts about it)."""
    path, mapped = parts[name]
    mapped = copy.deepcopy(mapped)
    if not side_a_up:
        wall = mapped["walls"][0]
        wall["side_a"]["along_normal"] = not wall["side_a"]["along_normal"]
        wall["normal"] = [-v for v in wall["normal"]]
    return path, mapped


def setup(walls, angles, supports, loads, zero=(1, 0, 0), **more) -> dict:
    """A setup of one region over `walls`, the plies listed from side A."""
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "name": "Skins", "walls": list(walls), "zero_degrees": list(zero),
                         "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in angles]}],
            "supports": supports, "loads": loads, **more}


def clamped(*edges, holds="clamped") -> list[dict]:
    return [{"id": "S1", "on": [{"wall": w, "edge": e} for w, e in edges], "holds": holds}]


def pulled(force, *edges) -> list[dict]:
    return [{"id": "L1", "is": "edge force", "on": [{"wall": w, "edge": e} for w, e in edges], "force_N": list(force)}]


def nearest(solved, point_mm) -> int:
    return int(np.argmin(np.linalg.norm(solved.model.mesh.nodes - np.asarray(point_mm) * 1e-3, axis=1)))


def balanced(answer: dict) -> None:
    """Every balance check on the answer passed: the supports' forces and moments balance the loads', and they agree with CalculiX's
    own. The mesh check beside small features comes last, and is held by its own tests."""
    assert answer["schema"] == SCHEMA and answer["state"] == "solved"
    names = [check["name"] for check in answer["checks"]]
    assert names == ["equilibrium", "moment equilibrium", "printed reactions", MESH_CHECK]
    for check in answer["checks"][:3]:
        assert check["passed"], check["says"]


# --- the physics --------------------------------------------------------------------------------------------------------------------

@needs_gmsh
@needs_ccx
def test_a_strip_clamped_at_one_end_and_bent_by_a_force_at_the_other_deflects_as_the_engines_bending_compliance_says(parts):
    path, mapped = part(parts, "strip")
    force = 1.0
    solved = solve(path, mapped, setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, force), ("W1", "E2"))),
                   element_size_mm=5.0)
    answer = solved.answer
    balanced(answer)
    _, _, d = abd_compliance(engine_laminate(CROSS_PLY))
    beam = force * (LENGTH * 1e-3) ** 3 * d[0, 0] / (3 * WIDTH * 1e-3)  # a strip free to bend across: delta = F L^3 d11 / (3 b)
    tip = solved.displacements[nearest(solved, (LENGTH, WIDTH / 2, 0))]
    assert tip[2] / beam == pytest.approx(1.0, abs=0.005)  # 0.03 % at 5 mm; the clamp holds the strip's bending across at its root
    assert answer["displacement"]["largest_mm"] / (beam * 1e3) == pytest.approx(1.0, abs=0.005)
    assert answer["displacement"]["wall"] == "W1" and answer["displacement"]["at_mm"][0] == pytest.approx(LENGTH)
    (support,) = answer["supports"]
    assert support["id"] == "S1" and support["holds"] == "clamped"
    assert support["about_mm"] == pytest.approx([0.0, WIDTH / 2, 0.0])
    assert support["force_N"] == pytest.approx([0.0, 0.0, -force], abs=1e-6)
    assert support["moment_N_mm"] == pytest.approx([0.0, force * LENGTH, 0.0], abs=1e-4)
    assert answer["mesh"] == {"elements": 160, "nodes": answer["mesh"]["nodes"], "element_size_mm": 5.0, "element": "S8R",
                              "element_size_from": "the request"}
    assert answer["solver"]["name"] == "CalculiX" and answer["solver"]["version"]


@needs_gmsh
@needs_ccx
def test_a_strip_drawn_as_two_surfaces_in_one_plane_is_solved_as_two_walls_and_bends_as_the_one_piece_strip(parts):
    """A wall cut into zones, or a flange beside a box's cover, is two surfaces in one plane that share an edge. The kernel measures a
    point's distance to a face on its untrimmed surface, where every face of the plane is at none, so each piece of the cut mesh must
    be on the face whose trimmed outline holds it: the root half's elements are the root wall's, the tip half's the tip wall's, and the
    strip bends as the strip drawn in one piece does."""
    path, mapped = part(parts, "split strip")
    root, tip = sorted(mapped["walls"], key=lambda wall: wall["centre_mm"][0])
    held = next(edge["id"] for edge in root["edges"] if edge["centre_mm"][0] == pytest.approx(0.0))
    end = next(edge["id"] for edge in tip["edges"] if edge["centre_mm"][0] == pytest.approx(LENGTH))
    force = 1.0
    solved = solve(path, mapped, setup([root["id"], tip["id"]], CROSS_PLY, clamped((root["id"], held)),
                                       pulled((0, 0, force), (tip["id"], end))), element_size_mm=5.0)
    balanced(solved.answer)
    centres = solved.model.mesh.nodes[solved.model.mesh.elements[:, :4]].mean(axis=1)[:, 0] * 1e3
    assert set(solved.model.wall_of[centres < LENGTH / 2]) == {root["id"]}
    assert set(solved.model.wall_of[centres > LENGTH / 2]) == {tip["id"]}
    _, _, d = abd_compliance(engine_laminate(CROSS_PLY))
    beam = force * (LENGTH * 1e-3) ** 3 * d[0, 0] / (3 * WIDTH * 1e-3)
    assert solved.displacements[nearest(solved, (LENGTH, WIDTH / 2, 0))][2] / beam == pytest.approx(1.0, abs=0.005)


@needs_gmsh
@needs_ccx
def test_a_material_the_setup_states_by_its_constants_bends_the_strip_as_the_librarys_and_without_strengths_gives_no_strength_ratio(parts):
    """A ply material of the setup's own (ADR-0168 amendment 2) is solved as the library's of the same constants: the same displacements
    to rounding. Stated with no strengths, the strip is still solved (ADR-0169 amendment 4): its wall has no strength ratio, and the
    answer says why."""
    path, mapped = part(parts, "strip")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1.0), ("W1", "E2")))
    library = solve(path, mapped, stated, element_size_mm=10.0)
    mine = copy.deepcopy(stated)
    own = lamina()
    mine["materials"] = [{"id": "M1", "name": "Our tape", "E1_MPa": own.E1 / 1e6, "E2_MPa": own.E2 / 1e6, "G12_MPa": own.G12 / 1e6,
                          "nu12": own.nu12}]
    for ply in mine["regions"][0]["plies"]:
        ply["material"] = "M1"
    solved = solve(path, mapped, mine, element_size_mm=10.0)
    balanced(solved.answer)
    assert solved.displacements == pytest.approx(library.displacements, rel=1e-6, abs=1e-15)
    (wall,) = solved.answer["walls"]
    assert wall["lowest_strength_ratio"] is None and wall["ply"] is None and wall["mode"] is None
    assert solved.answer["strength_ratios_missing"] == "M1 states no strengths, so its plies have no strength ratio"
    assert library.answer["strength_ratios_missing"] is None and library.answer["walls"][0]["lowest_strength_ratio"] is not None


@needs_gmsh
@needs_ccx
def test_a_point_force_between_nodes_bends_a_strip_as_a_cantilever_loaded_there_and_probes_read_its_displacement(parts):
    """A point force goes on the element that holds its point, each node getting its shape function there times the force (ADR-0169
    amendment 2): the forces add up to the force and their moment is the force's at its point, and the strip, clamped at x = 0 and
    pushed at x = a off its centre line, bends as a cantilever loaded at a, its tip deflecting F a^2 (3L - a) d11 / (6 b). A probe reads
    the displacement at its point from its element's nodes the same way: at a node, the node's own; inside an element, the cantilever's."""
    path, mapped = part(parts, "strip")
    force, a = 1.0, 0.62 * LENGTH  # 124 mm and 7 mm across: no node at 5 mm elements
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")),
                   [{"id": "L1", "is": "point force", "wall": "W1", "at_mm": [a, 7.0, 0.0], "force_N": [0.0, 0.0, force]}],
                   probes=[{"id": "P1", "name": "tip", "wall": "W1", "at_mm": [LENGTH, WIDTH / 2, 0.0]},
                           {"id": "P2", "wall": "W1", "at_mm": [LENGTH - 1.25, WIDTH / 2 + 1.0, 0.0]}])
    solved = solve(path, mapped, stated, element_size_mm=5.0)
    answer = solved.answer
    balanced(answer)
    nodal, nodes = solved.applied.nodal, solved.model.mesh.nodes
    assert np.count_nonzero(np.abs(nodal).sum(axis=1)) == 8  # one element's eight nodes
    assert nodal.sum(axis=0) == pytest.approx([0.0, 0.0, force], abs=1e-12)
    point = np.array([a, 7.0, 0.0]) * 1e-3
    assert np.cross(nodes, nodal).sum(axis=0) == pytest.approx(np.cross(point, [0.0, 0.0, force]), abs=1e-12)
    assert answer["loads"] == [{"id": "L1", "force_N": [0.0, 0.0, force], "at_mm": pytest.approx([a, 7.0, 0.0], abs=1e-9), "off_mm": 0.0}]

    _, _, d = abd_compliance(engine_laminate(CROSS_PLY))
    beam = force * (a * 1e-3) ** 2 * (3 * LENGTH * 1e-3 - a * 1e-3) * d[0, 0] / (6 * WIDTH * 1e-3)
    tip, near_tip = answer["probes"]
    assert (tip["id"], tip["name"], tip["wall"], tip["off_mm"]) == ("P1", "tip", "W1", 0.0)
    assert tip["at_mm"] == pytest.approx([LENGTH, WIDTH / 2, 0.0], abs=1e-9)
    assert tip["displacement_mm"][2] / (beam * 1e3) == pytest.approx(1.0, abs=0.005)
    # the answer gives millimetres to six decimals, so a component near zero (the tip's x and y here) reads 0.0 or one in the sixth
    assert tip["displacement_mm"] == pytest.approx(solved.displacements[nearest(solved, (LENGTH, WIDTH / 2, 0))] * 1e3, rel=1e-5, abs=1e-6)
    assert near_tip["name"] is None and near_tip["off_mm"] == 0.0
    x = (LENGTH - 1.25) * 1e-3  # inside an element, beyond the load, where the cantilever's deflection is F a^2 (3x - a) d11 / (6 b)
    between = force * (a * 1e-3) ** 2 * (3 * x - a * 1e-3) * d[0, 0] / (6 * WIDTH * 1e-3)
    assert near_tip["displacement_mm"][2] / (between * 1e3) == pytest.approx(1.0, abs=0.005)


@needs_gmsh
@needs_ccx
def test_a_bent_strips_ply_strength_ratios_are_the_engines_first_ply_failure_at_mid_span_and_lowest_at_the_clamp(parts):
    """Strength ratios are the engine's: R is the factor on every load at which the criterion is reached, 1 at first-ply failure, and
    a wall's governing point the lowest R. At mid-span the strip bends freely and every ply face's R is the engine's
    `first_ply_failure` of the moment there; at the clamp, which also holds the strip's bending across, the lowest R lies a little
    below the free strip's."""
    path, mapped = part(parts, "strip")
    force, size = 1.0, 5.0
    solved = solve(path, mapped, setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, force), ("W1", "E2")),
                                       criterion="max_stress"), element_size_mm=size)
    balanced(solved.answer)
    plies = engine_laminate(CROSS_PLY)
    faces = solved.points
    middle = np.nonzero((np.abs(faces.place[:, 0] * 1e3 - LENGTH / 2) < size) & (np.abs(faces.place[:, 1] * 1e3 - WIDTH / 2) < WIDTH / 4))[0]
    assert middle.size
    middle = middle[np.abs(faces.height[middle]) > 1e-9]  # the mid-plane faces bear no bending stress: no ratio to compare
    for k in middle:
        moment = -force * (LENGTH * 1e-3 - faces.place[k, 0]) / (WIDTH * 1e-3)  # the tip force bends side B into tension
        engine = first_ply_failure(plies, Loads(Mx=moment), "max_stress")
        z = round(float(faces.height[k]), 9)
        expected = min(check.strength_ratio for check in engine.checks if round(check.z_m, 9) == z
                       and check.ply_index == len(CROSS_PLY) - 1 - faces.ply[k])
        assert faces.ratio[k] / expected == pytest.approx(1.0, abs=0.005)
    (wall,) = solved.answer["walls"]
    root = first_ply_failure(plies, Loads(Mx=-force * (LENGTH - wall["at_mm"][0]) * 1e-3 / (WIDTH * 1e-3)), "max_stress")
    assert wall["criterion"] == "max_stress" and wall["mode"] == root.governing.mode == "transverse tension"
    assert wall["ply"] == 7 and wall["angle_degrees"] == 90  # the 90 degree ply nearest side B, the face in tension
    assert wall["at_mm"][0] < size and wall["at_mm"][2] == pytest.approx(-3 * PLY_MM)
    assert 0.95 * root.strength_ratio <= wall["lowest_strength_ratio"] <= root.strength_ratio  # 0.97 at 5 mm


@needs_gmsh
@needs_ccx
@pytest.mark.parametrize("side_a_up", [True, False], ids=["side A up", "side A turned over"])
def test_a_strip_pulled_along_its_length_stresses_every_ply_and_twists_as_classical_laminate_theory_says(parts, side_a_up):
    """An unsymmetric, unbalanced layup pulled: away from the clamp and from the free edges' boundary layer (a three-dimensional
    effect about a thickness wide, which the expanded shell partly shows), every ply face's stress in its fibre axes is the engine's.
    The 0 degree direction is stated leaning out of the strip's plane, so it is projected onto it. With side A turned over the plies
    are listed from the other face and their angles turn about the other normal, and the engine's laminate in the wall's own axes is
    the same, so the stresses are too. The stresses alone cannot tell which way the angles turn (the strip with every angle turned the
    other way is the mirror image of this one, with the same stresses in its plies' axes); its twist can: the layup's coupling twists
    the pulled strip at the engine's rate, kappa_xy = -2 w,xy, in the wall's own axes (x along the strip, z out of side A)."""
    angles = [45, 0, -30, 90]
    path, mapped = part(parts, "strip", side_a_up)
    force, size = 1000.0, 5.0
    solved = solve(path, mapped, setup(["W1"], angles, clamped(("W1", "E4")), pulled((force, 0, 0), ("W1", "E2")), zero=(3, 0, 1)),
                   element_size_mm=size)
    balanced(solved.answer)
    eps0, kappa = midplane_response(engine_laminate(angles), Loads(Nx=force / (WIDTH * 1e-3)))
    faces = solved.points
    middle = np.nonzero((np.abs(faces.place[:, 0] * 1e3 - LENGTH / 2) < size) & (np.abs(faces.place[:, 1] * 1e3 - WIDTH / 2) < WIDTH / 4))[0]
    assert middle.size == 2 * len(angles) * 4 * 4  # both faces of every ply under each of the four points of four elements
    worst = 0.0
    for k in middle:
        angle = angles[faces.ply[k]]
        strain = eps0 + faces.height[k] * kappa
        expected = stress_transformation(angle) @ (transformed_reduced_stiffness(lamina(), angle) @ strain)
        worst = max(worst, float(np.abs(faces.stress_12[k] - expected).max() / np.abs(expected).max()))
    assert worst < 0.01  # 0.53 % at 5 mm
    out_of_a = np.asarray(mapped["walls"][0]["normal"])
    across = np.cross(out_of_a, [1.0, 0.0, 0.0])  # the wall's own y

    def turned(x: float) -> float:  # the strip's turn about its length at x, w,y in the wall's own axes
        one, other = (nearest(solved, (x, WIDTH / 2 + d, 0)) for d in (5.0, -5.0))
        lift = (solved.displacements[one] - solved.displacements[other]) @ out_of_a
        return lift / ((solved.model.mesh.nodes[one] - solved.model.mesh.nodes[other]) @ across)

    twist = turned(150.0) - turned(50.0)
    assert np.sign(twist) == np.sign(-kappa[2])
    assert twist / (-kappa[2] / 2 * 0.1) == pytest.approx(1.0, abs=0.01)  # 0.05 % at 5 mm


@needs_gmsh
@needs_ccx
@pytest.mark.parametrize("side_a_up", [True, False], ids=["side A up", "side A turned over"])
def test_an_unsymmetric_cross_ply_strip_pulled_bends_toward_the_side_the_engines_coupling_says_so_its_plies_stack_from_side_a(parts, side_a_up):
    """[0/90] listed from side A: the 0 degree ply on side A carries most of the pull, so the pull, at the mid-surface, lies toward side
    B of where the laminate is stiffest and bends the strip toward side A. The engine says how far (kappa_x = b11 N_x, its b the
    coupling block of the inverted ABD matrix; w = -kappa_x L^2 / 2 from the clamp, w along the normal out of side A). Plies stacked
    the other way would bend it the other way; with side A turned over in the map the strip bends toward the other face."""
    angles = [0, 90]
    path, mapped = part(parts, "strip", side_a_up)
    force = 100.0
    solved = solve(path, mapped, setup(["W1"], angles, clamped(("W1", "E4")), pulled((force, 0, 0), ("W1", "E2"))), element_size_mm=5.0)
    balanced(solved.answer)
    _, b, _ = abd_compliance(engine_laminate(angles))
    kappa_x = b[0, 0] * force / (WIDTH * 1e-3)
    toward_a = -kappa_x * (LENGTH * 1e-3) ** 2 / 2
    assert toward_a > 0  # toward side A, the 0 degree ply's side
    out_of_a = np.asarray(mapped["walls"][0]["normal"])
    tip = solved.displacements[nearest(solved, (LENGTH, WIDTH / 2, 0))]
    assert tip @ out_of_a / toward_a == pytest.approx(1.0, abs=0.01)  # 0.004 % at 5 mm
    assert np.sign(tip[2]) == (1 if side_a_up else -1)


@needs_gmsh
@needs_ccx
@pytest.mark.parametrize("pushes_on", ["side_a", "side_b"])
def test_a_plate_pinned_on_its_four_edges_under_a_pressure_deflects_as_naviers_series_says_away_from_the_side_pushed(parts, pushes_on):
    path, mapped = part(parts, "plate")
    pressure_kpa = 3.0
    edges = [("W1", e["id"]) for e in mapped["walls"][0]["edges"]]
    loads = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": pressure_kpa, "pushes_on": pushes_on}]
    solved = solve(path, mapped, setup(["W1"], CROSS_PLY, clamped(*edges, holds="pinned"), loads), element_size_mm=10.0)
    answer = solved.answer
    balanced(answer)
    _, _, D = abd_matrices(engine_laminate(CROSS_PLY))
    centre = nearest(solved, (SIDE / 2, SIDE / 2, 0))
    x, y, _ = solved.model.mesh.nodes[centre]
    navier = plate_closed_forms().navier_fields(D, None, SIDE * 1e-3, SIDE * 1e-3, ("uniform", pressure_kpa * 1e3), x, y)["w"]
    toward = -1 if pushes_on == "side_a" else 1  # a pressure on side A pushes toward side B, along -z here
    w = solved.displacements[centre][2]
    assert w / (toward * navier) == pytest.approx(1.0, abs=0.01)  # 0.28 % at 10 mm: Navier's plate here has no transverse shear
    total = pressure_kpa * 1e3 * (SIDE * 1e-3) ** 2
    assert answer["loads"] == [{"id": "L1", "force_N": pytest.approx([0.0, 0.0, toward * total], abs=1e-6)}]
    assert answer["supports"][0]["force_N"] == pytest.approx([0.0, 0.0, -toward * total], abs=1e-6)
    assert answer["supports"][0]["holds"] == "pinned"


@needs_gmsh
@needs_ccx
def test_a_stiffeners_web_drawn_standing_on_a_skin_is_joined_to_it_along_the_seam_and_carries_its_load_into_the_skin(parts):
    """Only the skin is held, and the load is on the web's top edge: unjoined, the web would be free. The two surfaces share every
    node along the seam (the fragment cuts the skin there), and the skin's clamp takes the web's load and its moment."""
    path, mapped = part(parts, "tee")
    plies = [45, -45, 0, 90, 90, 0, -45, 45]
    force = np.array([0.0, 50.0, 100.0])
    size = 10.0
    solved = solve(path, mapped, setup(["W1", "W2"], plies, clamped(("W1", "E4")), pulled(force, ("W2", "E3")), criterion="max_stress"),
                   element_size_mm=size)
    answer = solved.answer
    balanced(answer)
    mesh, wall_of = solved.model.mesh, solved.model.wall_of
    shared = np.intersect1d(mesh.elements[wall_of == "W1"], mesh.elements[wall_of == "W2"])
    assert shared.size == 2 * round(200 / size) + 1  # the seam's corner and middle nodes, 200 mm long
    assert np.abs(mesh.nodes[shared][:, 1] - 0.05).max() < 1e-9 and np.abs(mesh.nodes[shared][:, 2]).max() < 1e-9
    stem = np.unique(mesh.elements[wall_of == "W2"])
    assert np.abs(solved.displacements[stem]).max() > 0
    (support,) = answer["supports"]
    top = next(e for e in mapped["walls"][1]["edges"] if e["id"] == "E3")["centre_mm"]
    arm = np.asarray(top) - np.asarray(support["about_mm"])
    assert support["force_N"] == pytest.approx(list(-force), abs=1e-4)
    moment = -np.cross(arm, force)
    assert support["moment_N_mm"] == pytest.approx(list(moment), abs=1e-5 * np.linalg.norm(moment))  # stated to six figures
    assert [wall["id"] for wall in answer["walls"]] == ["W1", "W2"]
    assert all(wall["lowest_strength_ratio"] > 0 and wall["region"] == "R1" for wall in answer["walls"])


def clamped_wing(step: Path) -> tuple[dict, dict]:
    """The product's example wing drawn to `step`, its map, and a setup: skins and spars [0/90/0/90]s along the span, ribs the same
    along the chord, clamped at its root, 0.5 kPa of lift on its lower skin."""
    product_wing(step)
    mapped = read_part_map(step)
    walls = {wall["id"]: wall for wall in mapped["walls"]}
    skins = [w for w, wall in walls.items() if wall["role"]["is"] == "skin"]
    spars = [w for w, wall in walls.items() if wall["role"]["is"] == "spar"]
    ribs = [w for w, wall in walls.items() if wall["role"]["is"] == "rib"]
    root = [(w, edge["id"]) for w in skins + spars for edge in walls[w]["edges"] if abs(edge["centre_mm"][1]) < 1e-6]
    lower = min(skins, key=lambda w: walls[w]["centre_mm"][2])
    stated = setup(skins + spars, CROSS_PLY, clamped(*root), [{"id": "L1", "is": "pressure", "on": [lower], "pressure_kPa": 0.5,
                                                                  "pushes_on": "side_a"}], zero=(0, 1, 0))
    stated["regions"].append({"id": "R2", "name": "Ribs", "walls": ribs, "zero_degrees": [1, 0, 0],
                              "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in CROSS_PLY]})
    return mapped, stated


@needs_gmsh
@needs_ccx
def test_a_pressure_on_a_curved_skin_is_the_load_solved_so_the_supports_balance_it(tmp_path):
    """The product's example wing clamped at its root with 0.5 kPa of lift on its lower skin: 422.75 N over the skin's mid-surface.
    CalculiX's own shell pressure (*DLOAD) put 422.40 N on it, and the answer balanced the stated load only to 1.3e-5 (2026-12-03);
    every load now goes to CalculiX as the nodal forces the answer states."""
    step = tmp_path / "wing.step"
    mapped, stated = clamped_wing(step)
    answer = solve(step, mapped, stated, element_size_mm=30.0).answer
    balanced(answer)
    lift = answer["loads"][0]["force_N"]
    assert lift[2] == pytest.approx(422.75, abs=0.01)  # up, out of the lower skin's side A
    assert answer["supports"][0]["force_N"] == pytest.approx([-f for f in lift], abs=1e-6 * 422.75)


# --- refusals ----------------------------------------------------------------------------------------------------------------------

def refusal(parts, name: str, stated: dict, size: float = 10.0) -> str:
    path, mapped = part(parts, name)
    with pytest.raises(PartSolveRefused) as caught:
        solve(path, mapped, stated, element_size_mm=size)
    said = str(caught.value)
    assert str(path.parent) not in said and "gmsh" not in said.lower() and "opencascade" not in said.lower()
    return said


@needs_gmsh
@pytest.mark.parametrize(("loads", "probes", "said"), [
    ([{"id": "L1", "is": "point force", "wall": "W1", "at_mm": [LENGTH + 30, 10, 0], "force_N": [0, 0, 1]}], [],
     "Load L1's point (230, 10, 0) mm is not on wall W1: it lies 30 mm from the wall's mesh, and a point of a wall lies within 1.73 mm "
     "of its mid-surface here (half its laminate's thickness and a tenth of an element): state a point of the wall"),
    (None, [{"id": "P1", "wall": "W1", "at_mm": [100, WIDTH + 2.5, 0]}],
     "Probe P1's point (100, 22.5, 0) mm is not on wall W1: it lies 2.5 mm from the wall's mesh, and a point of a wall lies within "
     "1.73 mm of its mid-surface"),
])
def test_a_point_force_or_a_probe_outside_its_walls_outline_is_refused_before_the_solve_runs(parts, loads, probes, said):
    """The setup's check finds a point on its flat wall's plane (ADR-0168 amendment 1); whether it lies inside the outline is the
    solve's, on the mesh, before CalculiX runs."""
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), loads or pulled((0, 0, 1), ("W1", "E2")), probes=probes)
    assert refusal(parts, "strip", stated).startswith(said)


@needs_gmsh
def test_a_part_drawn_as_solids_is_refused_until_solids_are_solved(parts):
    said = refusal(parts, "solid", setup(["W1"], CROSS_PLY, clamped(("W1", "E1")), pulled((0, 0, 1), ("W1", "E2"))))
    assert "drawn as solids (W1)" in said and "solids are solved in a later slice" in said


@needs_gmsh
@pytest.mark.parametrize("from_normal, refused", [(0.0, True), (9.0, True), (11.0, False)])
def test_a_0_degree_direction_within_10_degrees_of_a_walls_normal_is_refused_naming_the_wall(parts, from_normal, refused):
    lean = math.radians(from_normal)
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2")), zero=(math.sin(lean), 0, math.cos(lean)))
    path, mapped = part(parts, "strip")
    if refused:
        said = refusal(parts, "strip", stated)  # slice 2's check sees it on a flat wall
        assert said.startswith("The setup is not ready to solve: W1 is flat and R1's zero_degrees stands on it, within 10 degrees of its normal")
        with pytest.raises(PartSolveRefused, match="^Wall W1: region R1's 0 degree direction lies within 10 degrees of the wall's normal"):
            build_model(path, mapped, read_setup(mapped, stated), 10.0)  # the solve's own rule, element by element, as on a curved wall
    else:
        model = build_model(path, mapped, read_setup(mapped, stated), 10.0)
        (group,) = model.groups
        assert group.reference == pytest.approx([1.0, 0.0, 0.0])  # the direction projected onto the strip and made a unit vector


@needs_gmsh
@pytest.mark.parametrize("edge, said", [
    ({"wall": "W1", "edge": "E9"}, "The setup is not ready to solve: S1 names edge E9 of W1, which has no such edge: its edges are E1, E2, "
                                   "E3 and E4"),
    ({"wall": "W7", "edge": "E1"}, "The setup is not ready to solve: S1 names an edge of W7, which is not a wall of the part map"),
    ({"wall": "W1"}, "S1's edge 1 is not an edge: an edge is named by its wall and its own id, as {\"wall\": \"W1\", \"edge\": \"E1\"}, "
                      "and a piece of one by its id, as {\"piece\": \"C1\"}"),
])
def test_an_edge_the_map_does_not_have_is_refused_by_its_wall_and_its_edge(parts, edge, said):
    stated = setup(["W1"], CROSS_PLY, [{"id": "S1", "on": [edge], "holds": "clamped"}], pulled((0, 0, 1), ("W1", "E2")))
    assert refusal(parts, "strip", stated) == said


@needs_gmsh
def test_a_map_of_another_file_is_refused_and_never_guessed_at(parts):
    path, _ = parts["plate"]
    _, strip_map = part(parts, "strip")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2")))
    with pytest.raises(PartSolveRefused, match="The file does not match its part map: wall W1 is not where the map put it"):
        solve(path, strip_map, stated, element_size_mm=10.0)


@needs_gmsh
@pytest.mark.parametrize("changes, said", [
    ({"criterion": "tsai-wu"}, "Tsai-Wu needs the interaction term f12*"),
    ({"criterion": "tsai_wu"}, "Tsai-Wu needs the interaction term f12*"),
    ({"criterion": "max-strain"}, "Maximum strain needs each ply's strain limits"),
    ({"criterion": "von-mises"}, "The setup's criterion is one of max-stress, max-strain, tsai-hill, tsai-wu"),
    ({"supports": []}, "The setup holds the part nowhere"),
    ({"loads": []}, "The setup loads the part nowhere"),
])
def test_a_setup_the_solve_cannot_feed_is_refused_in_a_plain_sentence(parts, changes, said):
    stated = {**setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2"))), **changes}
    assert said in refusal(parts, "strip", stated)


@needs_gmsh
def test_a_criterion_is_read_in_either_spelling_and_is_maximum_stress_when_the_setup_states_none(parts):
    _, mapped = part(parts, "strip")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2")))
    assert read_setup(mapped, stated).criterion == "max_stress"
    assert read_setup(mapped, {**stated, "criterion": "tsai-hill"}).criterion == "tsai_hill"
    assert read_setup(mapped, {**stated, "criterion": "max-stress"}).criterion == "max_stress"


@needs_gmsh
def test_a_wall_with_no_layup_is_refused_naming_it(parts):
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E3")))
    assert refusal(parts, "tee", stated) == "The setup is not ready to solve: W2 is in no region, so it has no layup yet: put it in a region"


@needs_gmsh
def test_a_setup_its_check_does_not_answer_ready_is_refused_with_the_checks_first_problems_and_a_count_of_the_rest(parts):
    stated = {**setup(["W1"], CROSS_PLY, [], []), "criterion": "max-strain"}
    assert refusal(parts, "tee", stated) == (
        "The setup is not ready to solve: W2 is in no region, so it has no layup yet: put it in a region. The setup holds the part "
        "nowhere: state at least one support on an edge. The setup loads the part nowhere: state at least one load. The setup's check "
        "lists 1 more problem")


@needs_gmsh
@needs_ccx
def test_a_part_its_supports_leave_free_to_turn_is_refused(parts):
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4"), holds="pinned"), pulled((0, 0, 1), ("W1", "E2")))
    assert "the supports leave it free to move one way or turn about an edge" in refusal(parts, "strip", stated)


def mesh_check(answer: dict) -> dict:
    (check,) = [check for check in answer["checks"] if check["name"] == MESH_CHECK]
    return check


@needs_gmsh
@needs_ccx
def test_a_hole_with_too_few_elements_round_it_is_named_with_the_wall_whose_ratio_can_read_high_and_one_with_enough_passes(tmp_path):
    """ADR-0169 amendment 3. The skin panel's 10 and 16 mm holes at its default 2.8 mm have 12 and 18 elements round them, where
    reading the stress beside a hole takes 64; its lowest ratio lies beside the 16 mm hole. A 40 mm hole at 1.9 mm has 66 round it."""
    drawn = Drawn(tmp_path)
    for name, draw, size in (("panel", skin_panel_surface, None),
                             ("wide hole", lambda occ: occ.cut([(2, occ.addRectangle(0, 0, 0, 100, 100))], [(2, occ.addDisk(50, 50, 0, 20, 20))]), 1.9)):
        path = drawn.write(draw, f"{name.replace(' ', '-')}.step")
        mapped = read_part_map(path)
        edges = sorted(mapped["walls"][0]["edges"], key=lambda edge: edge["centre_mm"][0])
        stated = setup(["W1"], CROSS_PLY, clamped(("W1", edges[0]["id"])), pulled((2000, 0, 0), ("W1", edges[-1]["id"])))
        answer = solve(path, mapped, stated, element_size_mm=size).answer
        check = mesh_check(answer)
        if name == "panel":
            assert not check["passed"] and check["walls"] == ["W1"]
            assert [(f["feature"], f["elements"], f["needed"], f["beside_lowest"]) for f in check["features"]] == [
                ("hole H1", 12, 64, False), ("hole H2", 18, 64, True)]
            assert check["says"].startswith("the mesh is too coarse at 2 small features to trust the stress beside them: hole H1 of W1 "
                                            "(10 mm across) has 12 elements round it, where reading the stress beside it takes 64; ")
            assert "W1's lowest strength ratio lies beside it" in check["says"] and "can read high, on the unsafe side" in check["says"]
            assert headline(answer).endswith("; the mesh is too coarse beside a small feature, so the strength ratio of wall W1 can read high")
        else:
            assert check["passed"] and check["features"] == [] and check["walls"] == [], check["says"]
            assert "mesh" not in headline(answer)


@needs_gmsh
@needs_ccx
def test_a_curve_whose_elements_span_too_much_of_its_turn_and_a_wall_too_narrow_for_its_elements_are_named(tmp_path, parts):
    """ADR-0169 amendment 3. A tube 40 mm across at 16 elements round spans 22.5 degrees an element, where following the stress round
    a curve takes 32 to a full turn (its hoop ply's stress read 6.5 % high there, 0.1 % at 32); at 32 round it passes. A strip 20 mm
    wide at 12 mm elements is 1.7 elements across, where bending across a wall takes 2."""
    path = Drawn(tmp_path).write(tube_surface, "tube.step")
    mapped = read_part_map(path)
    (wall,) = mapped["walls"]
    stated = setup(["W1"], [0, 90, 90, 0], clamped(("W1", wall["edges"][0]["id"]), holds="pinned"),
                   [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 1000.0, "pushes_on": "side_b"}])
    coarse = mesh_check(solve(path, mapped, stated, element_size_mm=round(2 * math.pi * 20 / 16, 4)).answer)
    assert not coarse["passed"] and coarse["walls"] == ["W1"]
    assert coarse["features"] == [{"wall": "W1", "feature": "curve", "elements": 16.0, "needed": 32, "beside_lowest": None}]
    assert ("W1 curves at a 20 mm radius, and its 7.854 mm elements span 23 degrees of its turn each, 16 to a full turn where following "
            "the stress round a curve takes 32") in coarse["says"]
    assert mesh_check(solve(path, mapped, stated, element_size_mm=round(2 * math.pi * 20 / 32, 4)).answer)["passed"]
    strip_path, strip = part(parts, "strip")
    narrow = mesh_check(solve(strip_path, strip, setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((1000, 0, 0), ("W1", "E2"))),
                              element_size_mm=12.0).answer)
    assert not narrow["passed"] and narrow["walls"] == ["W1"]
    assert narrow["features"] == [{"wall": "W1", "feature": "width", "elements": 1.67, "needed": 2, "beside_lowest": None}]
    assert "W1 is 1.7 elements across its 20 mm, and bending across a wall takes 2" in narrow["says"]



@needs_gmsh
def test_a_walls_depth_at_a_place_is_the_widest_circle_inside_it_that_holds_that_place(tmp_path):
    """ADR-0182 amendment 6. A strip 20 mm wide is 20 mm deep everywhere along it, at its clamped corner as in its middle; a triangle
    100 mm along its base and 40 mm high is as deep as its base is long, near its square corner, and under a millimetre or two near its
    sharp tip, under one element of 5 mm: a place there is too shallow to bend across, however wide the wall is overall."""
    drawn = Drawn(tmp_path)

    def triangle(occ):
        corners = [occ.addPoint(x, y, 0) for x, y in ((0, 0), (100, 0), (0, 40))]
        occ.addPlaneSurface([occ.addCurveLoop([occ.addLine(corners[i], corners[(i + 1) % 3]) for i in range(3)])])

    depths = {}
    for name, draw in (("strip", lambda occ: occ.addRectangle(0, 0, 0, 100, 20)), ("triangle", triangle)):
        path = drawn.write(draw, f"{name}.step")
        mapped = read_part_map(path)
        edges = sorted(mapped["walls"][0]["edges"], key=lambda edge: edge["centre_mm"][0])
        stated = read_setup(mapped, setup(["W1"], CROSS_PLY, clamped(("W1", edges[0]["id"])), pulled((100, 0, 0), ("W1", edges[-1]["id"]))))
        model = build_model(path, mapped, stated, 5.0 if name == "triangle" else 10.0)
        depths[name] = [wall_depth(model, "W1", at, 4 * model.element_size_mm) for at in ((2, 2, 0), (50, 10, 0), (95, 1, 0))]
    assert depths["strip"] == pytest.approx([20.0, 20.0, 20.0], abs=1e-9)
    near_corner, middle, tip = depths["triangle"]
    assert near_corner > 2 * 5.0 and middle >= 4 * 5.0 and 0 < tip < 2.0


@needs_gmsh
def test_a_wall_whose_lowest_ratio_lies_where_it_is_shallower_than_two_elements_is_named(tmp_path):
    """ADR-0182 amendment 6. The example wing's ribs, 47 mm deep, are 3.1 elements across at 15 mm and pass the rule on a wall's
    narrowest; their lowest ratio lies in their tail behind the rear spar, where the skins close on it and it is 6 to 9 mm deep, under one
    element, and each is named for it. The tip rib's lowest lies where it is deep; the rear spar, 29.7 mm, is 1.98 elements across."""
    step = tmp_path / "wing.step"
    mapped, stated = clamped_wing(step)
    check = mesh_check(solve(step, mapped, stated, element_size_mm=15.0).answer)
    assert not check["passed"] and check["walls"] == ["W4", "W6", "W7", "W8"]
    named = {entry["wall"]: entry for entry in check["features"]}
    assert named["W4"]["feature"] == "width" and named["W4"]["elements"] == 1.98
    for rib in ("W6", "W7", "W8"):
        assert named[rib]["feature"] == "depth" and named[rib]["beside_lowest"] and named[rib]["needed"] == 2
        assert 0.3 < named[rib]["elements"] < 1
    # the lowest's place in the tail moves among near-equal points from one solve to the next, and the depth with it
    assert re.search(r"W6 is 0\.\d+ elements across where its lowest strength ratio lies \(\d\.?\d? mm\), and bending across a wall "
                     r"takes 2", check["says"])

def test_the_default_element_size_covers_the_part_with_about_two_thousand_elements_and_four_across_its_narrowest_wall():
    size, rule = default_element_size({"walls": [{"area_mm2": 4000.0, "size_mm": [200.0, 20.0]}]})
    assert size == 1.4  # sqrt(4000 / 2000) = 1.41, to two figures rounded down
    assert rule.startswith("the part's 4000 mm2 over about 2000 elements")
    size, _ = default_element_size({"walls": [{"area_mm2": 40000.0, "size_mm": [200.0, 200.0]},
                                              {"area_mm2": 1200.0, "size_mm": [100.0, 12.0]}]})
    assert size == 3.0  # four across the 12 mm wall


# --- the studio tool's command ----------------------------------------------------------------------------------------------------

@needs_gmsh
@needs_ccx
def test_the_studio_tools_part_solve_writes_the_part_result_or_the_reason_it_is_refused(parts, tmp_path):
    path, mapped = part(parts, "strip")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2")))
    request = tmp_path / "request.json"
    (tmp_path / "strip.step").write_bytes(path.read_bytes())
    request.write_text(json.dumps({"step": "strip.step", "part_map": mapped, "setup": stated, "element_size_mm": 10.0}), encoding="utf-8")
    out = tmp_path / "out"
    done = subprocess.run([sys.executable, str(STUDIO), "part-solve", str(request), "--out", str(out), "--shell", "calculix", "--limit-s", "120"],
                          capture_output=True, text=True, timeout=180)
    assert done.returncode == 0, done.stderr
    answer = json.loads((out / "part-result.json").read_text(encoding="utf-8"))
    balanced(answer)
    assert answer["walls"][0]["id"] == "W1" and answer["supports"][0]["force_N"] == pytest.approx([0, 0, -1], abs=1e-6)
    stated["supports"][0]["on"] = [{"wall": "W1", "edge": "E9"}]
    request.write_text(json.dumps({"step": "strip.step", "part_map": mapped, "setup": stated}), encoding="utf-8")
    done = subprocess.run([sys.executable, str(STUDIO), "part-solve", str(request), "--out", str(out)], capture_output=True, text=True,
                          timeout=180)
    assert done.returncode == 0, done.stderr
    answer = json.loads((out / "part-result.json").read_text(encoding="utf-8"))
    assert answer == {"schema": SCHEMA, "state": "refused",
                      "problem": "The setup is not ready to solve: S1 names edge E9 of W1, which has no such edge: its edges are E1, E2, E3 and E4"}
    for elsewhere in (str(tmp_path / "strip.step"), "../strip.step", "sub/strip.step"):  # only a file of the request's own folder
        request.write_text(json.dumps({"step": elsewhere, "part_map": mapped, "setup": stated}), encoding="utf-8")
        done = subprocess.run([sys.executable, str(STUDIO), "part-solve", str(request), "--out", str(out)], capture_output=True, text=True,
                              timeout=180)
        assert done.returncode == 0, done.stderr
        answer = json.loads((out / "part-result.json").read_text(encoding="utf-8"))
        assert answer == {"schema": SCHEMA, "state": "refused",
                          "problem": "The request names its STEP file by the file's name alone, in the request's own folder"}


# --- pieces of an edge or a hole (ADR-0187) -------------------------------------------------------------------------------------------

def bored_plate(occ) -> None:
    """A plate 100 x 100 at z = 0, bored 20 mm at its middle."""
    occ.cut([(2, occ.addRectangle(0, 0, 0, 100, 100))], [(2, occ.addDisk(50, 50, 0, 10, 10))])


def bolted(edge: str) -> dict:
    """The bored plate clamped on the middle 60 mm of its x = 0 edge (C1) and pulled 1000 N along x by a bolt bearing on the far half
    of its bore (C2)."""
    return setup(["W1"], CROSS_PLY, [{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"}],
                 [{"id": "L1", "is": "edge force", "on": [{"piece": "C2"}], "force_N": [1000, 0, 0]}],
                 pieces=[{"id": "C1", "wall": "W1", "edge": edge, "within_mm": [[-1, 20, -1], [1, 80, 1]]},
                         {"id": "C2", "wall": "W1", "hole": "H1", "within_mm": [[50, 0, -1], [100, 100, 1]]}])


@needs_gmsh
@needs_ccx
def test_a_bolt_bearing_on_half_a_bore_of_a_plate_clamped_on_part_of_an_edge_loads_and_holds_only_those_pieces(tmp_path):
    """ADR-0187. The surfaces are cut where each piece's box crosses its edge or hole, so the clamp's element edges run from y = 20 to
    y = 80 of the x = 0 edge, and the bolt's round the half of the bore at x >= 50, from (50, 40) to (50, 60) through (60, 50): half
    the bore's 62.83 mm, less what the straight element edges cut off. The clamp takes all the load, the rest of the edge is free."""
    path = Drawn(tmp_path).write(bored_plate, "bored.step")
    mapped = read_part_map(path)
    x0 = min(mapped["walls"][0]["edges"], key=lambda e: e["centre_mm"][0])["id"]
    solved = solve(path, mapped, bolted(x0), element_size_mm=3.0)
    balanced(solved.answer)
    nodes = solved.model.mesh.nodes * 1e3
    clamp = nodes[solved.model.edge_lines[("W1", "C1")].ravel()]
    assert np.allclose(clamp[:, 0], 0, atol=1e-9) and clamp[:, 1].min() == pytest.approx(20, abs=1e-5) and clamp[:, 1].max() == pytest.approx(80, abs=1e-5)
    segments = solved.model.edge_lines[("W1", "C2")]
    bearing = nodes[segments[:, [0, 2]].ravel()]  # the element edges' ends lie on the bore; their middles on the straight edge between
    assert np.allclose(np.linalg.norm(bearing[:, :2] - 50, axis=1), 10, atol=1e-6) and bearing[:, 0].min() == pytest.approx(50, abs=1e-5)
    for end in ((50, 40, 0), (50, 60, 0), (60, 50, 0)):
        assert np.linalg.norm(bearing - end, axis=1).min() < 1e-5
    chords = np.linalg.norm(nodes[segments[:, 2]] - nodes[segments[:, 0]], axis=1).sum()
    assert chords == pytest.approx(10 * math.pi, rel=0.01)
    (support,) = solved.answer["supports"]
    assert support["force_N"] == pytest.approx([-1000, 0, 0], abs=1e-4)
    free = nearest(solved, (0, 5, 0))
    assert np.linalg.norm(solved.displacements[free, :3]) > 0  # outside the clamp, the edge moves


@needs_gmsh
def test_a_piece_whose_box_holds_none_of_its_edge_is_refused_and_a_mesh_cut_for_other_pieces_is_not_reused(tmp_path):
    path = Drawn(tmp_path).write(bored_plate, "bored.step")
    mapped = read_part_map(path)
    x0 = min(mapped["walls"][0]["edges"], key=lambda e: e["centre_mm"][0])["id"]
    stated = bolted(x0)
    stated["pieces"][0]["within_mm"] = [[5, 20, -1], [10, 80, 1]]  # within the check's reach of the edge's middle, and clear of it
    with pytest.raises(PartSolveRefused) as refused:
        solve(path, mapped, stated, element_size_mm=5.0)
    assert str(refused.value) == f"Piece C1's box holds none of edge {x0} of wall W1: state a box round the part of it the piece is"
    model = part_solve.build_model(path, mapped, part_solve.read_setup(mapped, bolted(x0)), 5.0)
    other = bolted(x0)
    other["pieces"][1]["within_mm"] = [[0, 50, -1], [100, 100, 1]]
    with pytest.raises(ValueError, match="The mesh was made for other pieces"):
        solve(path, mapped, other, model=model)


@needs_gmsh
def test_an_edge_force_on_a_piece_of_a_strips_end_is_spread_over_that_piece_alone_on_our_shell(parts):
    """ADR-0187, on our own shell (a part with no hole). 1000 N along x on the strip's end from y = 0 to y = 7.3: the clamp at x = 0
    balances it with a moment about z of 1000 N times the piece's middle's 6.35 mm off the clamp's middle line, y = 10."""
    path, mapped = part(parts, "strip")
    edges = sorted(mapped["walls"][0]["edges"], key=lambda e: e["centre_mm"][0])
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", edges[0]["id"])),
                   [{"id": "L1", "is": "edge force", "on": [{"piece": "C1"}], "force_N": [1000, 0, 0]}],
                   pieces=[{"id": "C1", "wall": "W1", "edge": edges[-1]["id"], "within_mm": [[199, -1, -1], [201, 7.3, 1]]}])
    solved = part_solve.solve(path, mapped, stated, element_size_mm=4.0)
    assert solved.answer["solver"]["name"] == "our shell"
    (support,) = solved.answer["supports"]
    assert support["about_mm"] == pytest.approx([0, 10, 0], abs=1e-9)
    assert support["force_N"] == pytest.approx([-1000, 0, 0], abs=1e-6)
    assert support["moment_N_mm"][2] == pytest.approx(-1000 * (10 - 7.3 / 2), rel=1e-6)
    loaded = solved.model.mesh.nodes[solved.model.edge_lines[("W1", "C1")].ravel()] * 1e3
    assert loaded[:, 1].max() == pytest.approx(7.3, abs=1e-5)


# --- the mesh made finer along a hole, an edge or a piece (ADR-0188) -----------------------------------------------------------------

@needs_gmsh
@needs_ccx
def test_holes_the_one_size_mesh_is_too_coarse_beside_pass_the_mesh_check_once_made_finer_there_and_the_rest_keeps_its_size(tmp_path):
    """ADR-0188. The skin panel at its own 2.8 mm has 12 and 18 elements round its 10 and 16 mm holes, where 64 are needed. Made finer
    round them, at 0.45 and 0.7 mm (70 and 72 round), the mesh check passes; the elements away from the holes keep the solve's size, so
    the mesh holds fewer than three times as many elements, and the strength ratio read beside the 16 mm hole falls, as the check said
    a coarse mesh there reads it high."""
    path = Drawn(tmp_path).write(skin_panel_surface, "panel.step")
    mapped = read_part_map(path)
    edges = sorted(mapped["walls"][0]["edges"], key=lambda edge: edge["centre_mm"][0])
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", edges[0]["id"])), pulled((2000, 0, 0), ("W1", edges[-1]["id"])))
    coarse = solve(path, mapped, stated)
    finer = solve(path, mapped, {**stated, "refine": [{"id": "F1", "wall": "W1", "hole": "H1", "size_mm": 0.45},
                                                      {"id": "F2", "wall": "W1", "hole": "H2", "size_mm": 0.7}]})
    balanced(finer.answer)
    assert not mesh_check(coarse.answer)["passed"] and mesh_check(finer.answer)["passed"]
    assert {h["hole"]: h["elements"] for h in finer.model.holes} == {"H1": 70, "H2": 72}
    assert finer.answer["mesh"]["element_size_mm"] == coarse.answer["mesh"]["element_size_mm"] == 2.8
    assert finer.answer["mesh"]["refined"] == [{"id": "F1", "on": "hole H1 of W1", "size_mm": 0.45},
                                               {"id": "F2", "on": "hole H2 of W1", "size_mm": 0.7}]
    assert "refined" not in coarse.answer["mesh"]
    assert len(coarse.model.mesh.elements) < len(finer.model.mesh.elements) < 3 * len(coarse.model.mesh.elements)
    corners = finer.model.mesh.nodes[finer.model.mesh.elements[:, :4]] * 1e3
    middles, sides = corners.mean(axis=1), np.linalg.norm(corners - np.roll(corners, 1, axis=1), axis=2).mean(axis=1)
    far = np.linalg.norm(middles[:, :2] - [100, 40], axis=1) < 10  # between the holes, more than 40 mm from either
    assert np.median(sides[far]) == pytest.approx(2.8, rel=0.15)
    ratio = {w["id"]: w["lowest_strength_ratio"] for w in finer.answer["walls"]}["W1"]
    assert ratio < {w["id"]: w["lowest_strength_ratio"] for w in coarse.answer["walls"]}["W1"]
    with pytest.raises(ValueError, match="The mesh was made finer in other places"):
        solve(path, mapped, stated, model=finer.model)
