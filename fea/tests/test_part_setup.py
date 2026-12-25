"""A part's setup checked against its part map (ADR-0168).

The maps are the part reader's own (`read_part_map`, ADR-0167) of parts of the test library (`part_library.py`), drawn once for the
module: a skin with a stiffener, a closed box and a tube drawn as surfaces, a drilled plate, a tapered wall and a pinned lug drawn as
solids. Each setup is held to the state it must have (`ready`, or `incomplete` with each problem named where it is), and each malformed
setup or map to a plain refusal. The engine's numbers are held to an independent call of the engine on the same plies, and to what
classical laminate theory says of them (a quasi-isotropic layup's moduli are one, its shear modulus E / 2(1 + nu); a [0]n layup's
constants are the ply's); the masses to density times thickness times area, worked here by hand. Every test that reads a shape skips
with a reason when Gmsh is not installed (`uv sync --extra mesh`).
"""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest
from part_library import LIBRARY
from test_part_map import written
from test_plate_step import Drawn

from anisotropy_engine.engineering import engineering_constants
from anisotropy_engine.laminate import Ply, abd_matrices
from anisotropy_engine.library import library_material
from anisotropy_engine.summary import laminate_kind
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import (
    CHECK_SCHEMA,
    SCHEMA,
    THICKNESS_SHARE,
    PartSetupRefused,
    check_part_setup,
    engine_plies,
    read_request,
)

STUDIO = Path(__file__).parents[1] / "tools" / "studio_tool.py"
PARTS = ("stiffened-skin-surfaces", "box-surfaces", "tube-surface", "plate-two-holes", "tapered-wall", "pinned-lug", "skin-panel-surface")
T = 0.18288  # mm, IM7/8552's cured ply as NCAMP states it (ADR-0164)
QUASI = (45, 0, -45, 90, 90, -45, 0, 45)


@pytest.fixture(scope="module")
def maps(tmp_path_factory) -> dict[str, dict]:
    """The part map of each part used here, read once: the reader is slice 1's, and these tests ask nothing new of it."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available: from fea/ run `uv sync --extra mesh` (on Linux also apt install libglu1-mesa)")
    drawn = Drawn(tmp_path_factory.mktemp("parts"))
    return {part.name: read_part_map(written(drawn, part)) for part in LIBRARY if part.name in PARTS}


def ply(angle: float, thickness: float = T, material: str = "im7-8552", **more) -> dict:
    return {"material": material, "angle_degrees": angle, "thickness_mm": thickness, **more}


def region(ident: str, walls: list[str], angles=QUASI, zero=(1, 0, 0), **more) -> dict:
    return {"id": ident, "walls": walls, "plies": [ply(a) for a in angles], "zero_degrees": list(zero), **more}


def skin_and_stiffener() -> dict:
    """The stiffened skin (W1, the skin 200 x 100 at z = 0; W2, the stiffener's web 200 x 30 standing on it along y = 50): the skin
    quasi-isotropic, the web eight plies at 0 along x, the skin clamped at x = 0 and pulled at x = 200, and a pressure on the skin."""
    return {
        "schema": SCHEMA,
        "regions": [region("R1", ["W1"], name="Skin"), region("R2", ["W2"], angles=(0,) * 8, name="Stiffener")],
        "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E4"}, {"wall": "W2", "edge": "E4"}], "holds": "clamped"}],
        "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E2"}], "force_N": [500, 0, 0]},
                  {"id": "L2", "is": "pressure", "on": ["W1"], "pressure_kPa": 3.0, "pushes_on": "side_a"}],
    }


def checked(maps: dict, part: str, setup: dict) -> dict:
    answer = check_part_setup(copy.deepcopy(maps[part]), setup)
    json.dumps(answer, allow_nan=False)  # the answer goes out as JSON as it is
    assert answer["schema"] == CHECK_SCHEMA and answer["state"] == ("incomplete" if answer["problems"] else "ready")
    return answer


def said(answer: dict) -> list[tuple[str, str]]:
    return [(p["where"], p["says"]) for p in answer["problems"]]


def laminae(angles, material: str = "im7-8552") -> list[Ply]:
    """The plies as the engine is given them in a test: from the library, in the order given, independently of the check."""
    lamina = library_material(material).lamina
    return [Ply(material=lamina, angle_deg=a, thickness_m=T * 1e-3) for a in angles]


# --- a setup that is ready, and the engine's numbers --------------------------------------------------------------------------------

def test_a_skin_and_its_stiffener_each_given_a_layup_held_and_loaded_is_ready_with_the_engines_numbers(maps):
    answer = checked(maps, "stiffened-skin-surfaces", skin_and_stiffener())
    assert answer["state"] == "ready" and answer["problems"] == [] and answer["notes"] == []
    assert answer["criterion"] == "max_stress" and answer["criterion_stated"] is False  # the engine's own default, said so
    skin, web = answer["regions"]
    assert skin["walls"] == ["W1"] and web["walls"] == ["W2"] and skin["plies"] == 8 and skin["name"] == "Skin"
    assert skin["thickness_mm"] == pytest.approx(8 * T, rel=1e-12) and skin["symmetric"] and skin["balanced"]

    # A quasi-isotropic layup, by the engine called here on the plies as stated: its moduli are one, and its shear modulus is E / 2(1 + nu).
    own = engineering_constants(laminae(QUASI))
    assert laminate_kind(laminae(QUASI), abd_matrices(laminae(QUASI))[0]) == "quasi-isotropic"
    assert skin["Ex_MPa"] == pytest.approx(own.Ex / 1e6, rel=1e-12) and skin["Ey_MPa"] == pytest.approx(own.Ey / 1e6, rel=1e-12)
    assert skin["Gxy_MPa"] == pytest.approx(own.Gxy / 1e6, rel=1e-12) and skin["nu_xy"] == pytest.approx(own.nu_xy, rel=1e-12)
    assert skin["Ex_MPa"] == pytest.approx(skin["Ey_MPa"], rel=1e-9)
    assert skin["Gxy_MPa"] == pytest.approx(skin["Ex_MPa"] / (2 * (1 + skin["nu_xy"])), rel=1e-9)

    # Eight plies at 0 along x: the laminate's constants are the ply's own.
    lamina = library_material("im7-8552").lamina
    assert web["Ex_MPa"] == pytest.approx(lamina.E1 / 1e6, rel=1e-12) and web["Ey_MPa"] == pytest.approx(lamina.E2 / 1e6, rel=1e-12)
    assert web["Gxy_MPa"] == pytest.approx(lamina.G12 / 1e6, rel=1e-12) and web["nu_xy"] == pytest.approx(lamina.nu12, rel=1e-12)

    # The masses by hand: density times thickness times area, in kg/m2 and in grams.
    density = library_material("im7-8552").density_kg_per_m3
    assert density == 1580.0
    assert skin["areal_mass_kg_per_m2"] == pytest.approx(density * 8 * T * 1e-3, rel=1e-12) and skin["areal_mass_missing"] is None
    skin_g, web_g = density * 8 * T * 1e-3 * (0.200 * 0.100) * 1e3, density * 8 * T * 1e-3 * (0.200 * 0.030) * 1e3
    assert [w["mass_g"] for w in answer["walls"]] == [pytest.approx(skin_g, rel=1e-9), pytest.approx(web_g, rel=1e-9)]
    assert skin["mass_g"] == pytest.approx(skin_g, rel=1e-9) and web["mass_g"] == pytest.approx(web_g, rel=1e-9)
    assert answer["mass_g"] == pytest.approx(skin_g + web_g, rel=1e-9) and answer["mass_missing"] is None
    assert [(w["id"], w["name"], w["region"], w["area_mm2"]) for w in answer["walls"]] == [("W1", "Skin", "R1", 20000.0),
                                                                                         ("W2", "Stiffener", "R2", 6000.0)]


def test_plies_go_to_the_engine_side_b_first_and_nothing_answered_depends_on_that_order(maps):
    """[0/90] from side A: in a wall's axes z points out of side A, so the 0 degree ply is the engine's top ply. The stiffer ply along x
    on the +z face makes B11 positive; the stack as stated, the 0 ply at the bottom, makes it negative. The constants answered are those
    of the laminate free to bend, the in-plane block of the inverted ABD, which reversing a stack does not change: they are the engine's
    for either order."""
    lamina = library_material("im7-8552").lamina
    plies = engine_plies([(lamina, 0.0, T), (lamina, 90.0, T)])
    assert [p.angle_deg for p in plies] == [90.0, 0.0]
    b11 = abd_matrices(plies)[1][0, 0]
    assert b11 > 0 and abd_matrices(laminae((0, 90)))[1][0, 0] == pytest.approx(-b11, rel=1e-12)

    setup = skin_and_stiffener()
    setup["regions"][0] = region("R1", ["W1"], angles=(0, 90))
    answer = checked(maps, "stiffened-skin-surfaces", setup)
    skin = answer["regions"][0]
    assert answer["state"] == "ready" and skin["symmetric"] is False and skin["balanced"] is True
    for order in ((0, 90), (90, 0)):
        own = engineering_constants(laminae(order))
        assert [skin["Ex_MPa"], skin["Ey_MPa"], skin["Gxy_MPa"], skin["nu_xy"], skin["nu_yx"]] == pytest.approx(
            [own.Ex / 1e6, own.Ey / 1e6, own.Gxy / 1e6, own.nu_xy, own.nu_yx], rel=1e-12)


def test_a_criterion_is_read_in_either_spelling_and_answered_by_the_engines_name(maps):
    for word in ("tsai-hill", "tsai_hill"):
        answer = checked(maps, "stiffened-skin-surfaces", {**skin_and_stiffener(), "criterion": word})
        assert answer["state"] == "ready" and answer["criterion"] == "tsai_hill" and answer["criterion_stated"] is True


def test_a_tube_drawn_as_its_surface_is_ready_and_its_curved_wall_is_left_to_the_solve_for_the_fibre_direction(maps):
    """A curved wall has no one normal in the map: whether the 0 degree direction stands on it somewhere is the solve's to find."""
    setup = {"schema": SCHEMA, "regions": [region("R1", ["W1"], zero=(0, 0, 1))],
             "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E2"}], "holds": "clamped"}],
             "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E1"}], "force_N": [0, 0, -200]}]}
    answer = checked(maps, "tube-surface", setup)
    area = 2 * math.pi * 20 * 200
    assert answer["state"] == "ready" and answer["walls"][0]["area_mm2"] == pytest.approx(area, rel=1e-6)
    assert answer["mass_g"] == pytest.approx(1580 * 8 * T * 1e-3 * area * 1e-6 * 1e3, rel=1e-6)


# --- incomplete: what stops the solve, named where it is ----------------------------------------------------------------------------

def test_a_wall_in_no_region_makes_the_setup_incomplete_naming_the_wall_by_its_id_and_name(maps):
    setup = skin_and_stiffener()
    del setup["regions"][1]
    answer = checked(maps, "stiffened-skin-surfaces", setup)
    assert answer["state"] == "incomplete"
    assert said(answer) == [("W2", "W2 (Stiffener) is in no region, so it has no layup yet: put it in a region")]
    assert answer["walls"][1]["region"] is None and answer["walls"][1]["mass_g"] is None
    assert answer["mass_g"] is None and answer["mass_missing"] == "The walls' mass is not known: W2 has no layup yet"
    assert answer["regions"][0]["mass_g"] is not None  # the skin's own mass stands


def bolted_panel() -> dict:
    """The skin panel (W1, 200 x 80 at z = 0, drilled 10 mm at x = 50 as H1 and 16 mm at x = 150 as H2; E4 its edge at x = 0) clamped
    on the middle 40 mm of E4 and pulled by a bolt bearing on the far half of H2 (ADR-0187): two pieces."""
    return {
        "schema": SCHEMA,
        "regions": [region("R1", ["W1"])],
        "pieces": [{"id": "C1", "name": "Clamp pad", "wall": "W1", "edge": "E4", "within_mm": [[-1, 20, -1], [1, 60, 1]]},
                   {"id": "C2", "wall": "W1", "hole": "H2", "within_mm": [[150, 0, -1], [200, 80, 1]]}],
        "supports": [{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"}],
        "loads": [{"id": "L1", "is": "edge force", "on": [{"piece": "C2"}], "force_N": [3000, 0, 0]}],
    }


def test_a_piece_of_an_edge_held_and_a_piece_of_a_hole_loaded_make_a_ready_setup(maps):
    """ADR-0187: a support and an edge force may name a piece of an edge or a hole by its id, and a piece with no box is the whole."""
    assert said(checked(maps, "skin-panel-surface", bolted_panel())) == []
    whole = bolted_panel()
    whole["pieces"].append({"id": "C3", "wall": "W1", "hole": "H1"})
    whole["supports"].append({"id": "S2", "on": [{"piece": "C3"}, {"wall": "W1", "edge": "E1"}], "holds": "pinned"})
    assert said(checked(maps, "skin-panel-surface", whole)) == []


@pytest.mark.parametrize(("path", "value", "where", "words"), [
    ("pieces.0.wall", "W4", "C1", "C1 is on W4, which is not a wall of the part map"),
    ("pieces.0.edge", "E7", "C1", "C1 is cut from edge E7 of W1 (Skin panel), which has no such edge: its edges are E1, E2, E3 and E4"),
    ("pieces.1.hole", "H3", "C2", "C2 is cut from hole H3 of W1 (Skin panel), which has no such hole: its holes are H1 and H2"),
    ("pieces.1.within_mm", [[0, 0, -1], [100, 80, 1]], "C2",
     "C2's box lies 42 mm clear of hole H2 of W1 (Skin panel), so it takes none of it: state a box round the part of it the piece is"),
    ("supports.0.on", [{"piece": "C9"}], "S1", "S1 names piece C9, which is not a piece the setup states rightly: state it in pieces"),
    ("supports.0.on", [{"piece": "C1"}, {"piece": "C1"}], "S1", "S1 lists piece C1 twice"),
    ("supports", [{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"}, {"id": "S2", "on": [{"piece": "C1"}], "holds": "pinned"}],
     "S2", "piece C1 is held by both S1 and S2: an edge is held one way"),
    ("loads.0.on", [{"piece": "C4"}], "L1", "L1 names piece C4, which is not a piece the setup states rightly: state it in pieces"),
])
def test_each_problem_with_a_piece_makes_the_setup_incomplete_and_says_where_it_is(maps, path, value, where, words):
    answer = checked(maps, "skin-panel-surface", edit(bolted_panel(), path, value))
    assert answer["state"] == "incomplete" and (where, words) in said(answer), said(answer)


@pytest.mark.parametrize(("path", "value", "words"), [
    ("pieces.0.hole", "H1", "C1 is a piece of one edge, of one hole or of its wall's area: give edge or hole, not both"),
    ("pieces.0.within_mm", [[1, 60, 1], [-1, 20, -1]], "C1's within_mm gives its lower corner first: each of x0, y0 and z0 is at most "
                                                       "x1, y1 and z1"),
    ("pieces.0.within_mm", [[0, 0, 0]], "C1's within_mm is a box, two corners [[x0, y0, z0], [x1, y1, z1]] in mm"),
    ("pieces.0.id", "P1", "The setup's piece 1's id is not an id of the form C1"),
    ("pieces.1.id", "C1", "The setup's pieces use the id C1 twice: each has its own"),
    ("supports.0.on", [{"piece": "C1", "wall": "W1"}], 'S1\'s edge 1 has "wall", which it does not take: it takes piece'),
])
def test_a_piece_that_is_not_one_is_refused_in_a_plain_sentence(maps, path, value, words):
    with pytest.raises(PartSetupRefused) as refused:
        check_part_setup(copy.deepcopy(maps["skin-panel-surface"]), edit(bolted_panel(), path, value))
    assert str(refused.value) == words


def refined_panel() -> dict:
    """The bolted panel with its mesh made finer round both holes and along the clamp's piece (ADR-0188)."""
    return {**bolted_panel(), "refine": [{"id": "F1", "wall": "W1", "hole": "H1", "size_mm": 0.45},
                                         {"id": "F2", "wall": "W1", "hole": "H2", "size_mm": 0.7},
                                         {"id": "F3", "piece": "C1", "size_mm": 1.0}]}


def test_a_mesh_made_finer_along_holes_and_a_piece_is_ready(maps):
    assert said(checked(maps, "skin-panel-surface", refined_panel())) == []


@pytest.mark.parametrize(("path", "value", "where", "words"), [
    ("refine.0.hole", "H5", "F1", "F1 names hole H5 of W1 (Skin panel), which has no such hole: its holes are H1 and H2"),
    ("refine.0", {"id": "F1", "wall": "W1", "edge": "E9", "size_mm": 1}, "F1",
     "F1 names edge E9 of W1 (Skin panel), which has no such edge: its edges are E1, E2, E3 and E4"),
    ("refine.0.wall", "W3", "F1", "F1 is on W3, which is not a wall of the part map"),
    ("refine.2.piece", "C7", "F3", "F3 names piece C7, which is not a piece the setup states rightly: state it in pieces"),
    ("refine.1.hole", "H1", "F2", "hole H1 of W1 is made finer by both F1 and F2: state one size there"),
])
def test_each_problem_with_a_finer_mesh_makes_the_setup_incomplete_and_says_where_it_is(maps, path, value, where, words):
    answer = checked(maps, "skin-panel-surface", edit(refined_panel(), path, value))
    assert answer["state"] == "incomplete" and (where, words) in said(answer), said(answer)


@pytest.mark.parametrize(("path", "value", "words"), [
    ("refine.0.size_mm", 0.001, "F1's size_mm is an element size from 0.01 to 1000 mm"),
    ("refine.0", {"id": "F1", "wall": "W1", "piece": "C1", "size_mm": 1}, "F1 names a piece, or a wall with its edge or hole, not both"),
    ("refine.0", {"id": "F1", "wall": "W1", "size_mm": 1}, "F1 names where the mesh is finer: a wall with one edge or one hole, or a piece"),
    ("refine.0", {"id": "F1", "wall": "W1", "hole": "H1", "edge": "E1", "size_mm": 1},
     "F1 names where the mesh is finer: a wall with one edge or one hole, or a piece"),
    ("refine.0.id", "R9", "The setup's refine 1's id is not an id of the form F1"),
])
def test_a_finer_mesh_that_is_not_one_is_refused_in_a_plain_sentence(maps, path, value, words):
    with pytest.raises(PartSetupRefused) as refused:
        check_part_setup(copy.deepcopy(maps["skin-panel-surface"]), edit(refined_panel(), path, value))
    assert str(refused.value) == words


def edit(setup: dict, path: str, value) -> dict:
    """The setup with one value set (or a key removed, for `None` at the end of a path that names a key): `regions.0.plies.1.material`."""
    keys = [int(k) if k.isdigit() else k for k in path.split(".")]
    target = setup
    for key in keys[:-1]:
        target = target[key]
    if value is DELETE:
        del target[keys[-1]]
    else:
        target[keys[-1]] = value
    return setup


DELETE = object()


@pytest.mark.parametrize(("path", "value", "where", "words"), [
    ("regions.0.plies.0.material", "im7-8553", "R1", "R1 ply 1: im7-8553 is not a material of the library; its ply materials are "),
    ("regions.0.plies.2", ply(-45, dataset="no-such-dataset"), "R1", "R1 ply 3: im7-8552 has no dataset no-such-dataset in the library"),
    ("regions.0.plies.0.material", "divinycell-h45", "R1", 'R1 ply 1: divinycell-h45 is a sandwich core: state it as a core layer, {"core": "divinycell-h45", "thickness_mm": ...}'),
    ("regions.0.plies.0.material", "7781-e765", "R1", "R1 ply 1: the library cannot make a ply of 7781-e765: "),
    ("regions.0.plies.1.angle_degrees", 135, "R1", "R1 ply 2: an angle is from -90 to 90 degrees, and 135 is the fibre direction of -45 degrees"),
    ("regions.0.plies.3.thickness_mm", 0, "R1", "R1 ply 4: a ply is more than 0 and at most 2 mm thick, not 0 mm"),
    ("regions.0.plies.3.thickness_mm", 2.5, "R1", "R1 ply 4: a ply is more than 0 and at most 2 mm thick, not 2.5 mm"),
    ("regions.0.plies", [], "R1", "R1 has no plies: list them from side A to side B"),
    ("regions.0.walls", ["W1", "W9"], "R1", "R1 lists W9, which is not a wall of the part map"),
    ("regions.0.walls", ["W1", "W1"], "R1", "R1 lists W1 twice"),
    ("regions.1.walls", ["W2", "W1"], "W1", "W1 (Skin) is in both R1 and R2: a wall takes one region's layup"),
    ("regions.0.zero_degrees", [0, 0, 0], "R1", "R1's zero_degrees is [0, 0, 0], which points nowhere"),
    ("regions.0.zero_degrees", [0, 0.1, 1], "W1", "W1 (Skin) is flat and R1's zero_degrees stands on it, within 10 degrees of its normal"),
    ("supports", [], "supports", "The setup holds the part nowhere: state at least one support on an edge"),
    ("supports.0.on", [], "S1", "S1 holds no edge: list the edges it holds"),
    ("supports.0.on.1", {"wall": "W2", "edge": "E9"}, "S1", "S1 names edge E9 of W2 (Stiffener), which has no such edge: its edges are E1, E2, E3 and E4"),
    ("supports.0.on.1", {"wall": "W7", "edge": "E1"}, "S1", "S1 names an edge of W7, which is not a wall of the part map"),
    ("supports.0.on.1", {"wall": "W1", "edge": "E4"}, "S1", "S1 lists edge E4 of W1 twice"),
    ("loads", [], "loads", "The setup loads the part nowhere: state at least one load, or a support that moves its edges"),
    ("loads.0.force_N", [0, 0, 0], "L1", "L1's force is zero: state it in newtons along x, y and z"),
    ("loads.0.force_N", [2e9, 0, 0], "L1", "L1's force is past 1e+09 N along an axis"),
    ("loads.0.on", [], "L1", "L1 acts on no edge: list the edges it is spread over"),
    ("loads.1.pressure_kPa", 0, "L2", "L2's pressure is 0 kPa: a pressure is above zero"),
    ("loads.1.pressure_kPa", -3, "L2", "L2's pressure is -3 kPa: a pressure is above zero"),
    ("loads.1.on", ["W1", "W5"], "L2", "L2 pushes on W5, which is not a wall of the part map"),
    ("criterion", "tsai-wu", "criterion", "Tsai-Wu needs the interaction term f12*, measured or assumed: state it as the setup's f12_star"),
    ("criterion", "max-strain", "criterion", "Maximum strain needs each ply's strain limits, which the library does not state"),
    ("regions.1.plies.0.material", "M2", "R2", "R2 ply 1: M2 is not a material of the setup's own; the setup states none: state it in "
     "materials"),
    ("loads.0", {"id": "L1", "is": "point force", "wall": "W1", "at_mm": [100, 50, 3], "force_N": [0, 0, 10]}, "L1",
     "L1's point (100, 50, 3) mm lies 3 mm off the plane of W1 (Skin): a point of a wall lies on its mid-surface, or within half its "
     "layup's thickness (0.7315 mm) of it"),
    ("loads.0", {"id": "L1", "is": "point force", "wall": "W9", "at_mm": [100, 50, 0], "force_N": [0, 0, 10]}, "L1",
     "L1 is on W9, which is not a wall of the part map"),
    ("loads.0", {"id": "L1", "is": "point force", "wall": "W1", "at_mm": [100, 50, 0], "force_N": [0, 0, 0]}, "L1",
     "L1's force is zero: state it in newtons along x, y and z"),
    ("probes", [{"id": "P1", "wall": "W1", "at_mm": [100, 50, -2]}], "P1", "P1's point (100, 50, -2) mm lies 2 mm off the plane of W1 (Skin)"),
    ("probes", [{"id": "P1", "wall": "W8", "at_mm": [100, 50, 0]}], "P1", "P1 is on W8, which is not a wall of the part map"),
    ("probes", [{"id": "P1", "wall": "W1", "at_mm": [100, 50, 0], "heights": [{"of_thickness": 0.6}]}], "P1",
     "P1's height 0.6 of the thickness lies outside the laminate"),
    ("probes", [{"id": "P1", "wall": "W1", "at_mm": [100, 50, 0], "heights": [{"mm": -0.8}]}], "P1",
     "P1's height -0.8 mm lies outside W1's laminate, 1.463 mm thick"),
])
def test_each_problem_makes_the_setup_incomplete_and_says_where_it_is(maps, path, value, where, words):
    answer = checked(maps, "stiffened-skin-surfaces", edit(skin_and_stiffener(), path, value))
    assert answer["state"] == "incomplete"
    assert any(at == where and says.startswith(words) for at, says in said(answer)), said(answer)


def own(ident: str = "M1", **more) -> dict:
    """IM7/8552's constants as the library states them, typed into the setup as a material of its own, in MPa."""
    lamina = library_material("im7-8552").lamina
    return {"id": ident, "name": "Our IM7 tape", "E1_MPa": lamina.E1 / 1e6, "E2_MPa": lamina.E2 / 1e6, "G12_MPa": lamina.G12 / 1e6,
            "nu12": lamina.nu12, **more}


def test_a_material_of_the_setups_own_gives_the_numbers_the_librarys_does_and_without_strengths_the_setup_is_ready_with_a_note(maps):
    """A ply material stated by its constants (ADR-0168 amendment 2) is the engine's ply of those constants: the same numbers as the
    library's material with them. With no strengths the setup is ready, and a note says its walls get no strength ratio; with no
    density the mass is not known, and says the setup states none."""
    library = checked(maps, "stiffened-skin-surfaces", skin_and_stiffener())
    setup = skin_and_stiffener()
    setup["materials"] = [own()]
    for region in setup["regions"]:
        for stated in region["plies"]:
            stated["material"] = "M1"
    answer = checked(maps, "stiffened-skin-surfaces", setup)
    assert answer["state"] == "ready" and answer["problems"] == []
    for ours, theirs in zip(answer["regions"], library["regions"], strict=True):
        for key in ("thickness_mm", "Ex_MPa", "Ey_MPa", "Gxy_MPa", "nu_xy", "nu_yx", "symmetric", "balanced"):
            assert ours[key] == pytest.approx(theirs[key], rel=1e-12), key
        assert ours["areal_mass_kg_per_m2"] is None and ours["areal_mass_missing"] == "the setup states no density for M1 (Our IM7 tape)"
    assert answer["notes"] == [
        {"where": "R1", "says": "R1: M1 (Our IM7 tape) states no strengths, so maximum stress gives its plies no strength ratio: the solve "
                                "gives its wall W1 displacements and no strength ratio"},
        {"where": "R2", "says": "R2: M1 (Our IM7 tape) states no strengths, so maximum stress gives its plies no strength ratio: the solve "
                                "gives its wall W2 displacements and no strength ratio"}]

    stated = library_material("im7-8552")
    strengths = {key: getattr(stated.lamina.strengths, key) / 1e6 for key in ("F1t", "F1c", "F2t", "F2c", "F6")}
    setup["materials"] = [own(strengths_MPa=strengths, density_kg_m3=stated.density_kg_per_m3, source="the supplier's datasheet, 2026")]
    answer = checked(maps, "stiffened-skin-surfaces", setup)
    assert answer["state"] == "ready" and answer["notes"] == []
    assert answer["mass_g"] == pytest.approx(library["mass_g"], rel=1e-12)


def test_a_library_material_with_no_strengths_is_solved_for_its_displacements_with_a_note_not_stopped(maps):
    """A dataset that states stiffness alone, as AS4 PW/8552S's here, no longer stops the solve (ADR-0168 amendment 2)."""
    answer = checked(maps, "stiffened-skin-surfaces", edit(skin_and_stiffener(), "regions.1.plies", [ply(0, material="as4-8552s-pw")] * 4))
    assert answer["state"] == "ready" and answer["problems"] == []
    [note] = answer["notes"]
    assert note["where"] == "R2" and note["says"].startswith("R2: as4-8552s-pw (NCAMP")
    assert note["says"].endswith("states no strengths, so maximum stress gives its plies no strength ratio: the solve gives its wall W2 "
                                 "displacements and no strength ratio")


@pytest.mark.parametrize(("material", "where", "words"), [
    (own(E2_MPa=0), "M1", "M1 (Our IM7 tape): E2 is 0 MPa, and a modulus is above zero"),
    (own(nu12=5.0), "M1", "M1 (Our IM7 tape): nu12 = 5 with E1 = "),
    (own(strengths_MPa={"F1t": 2000, "F1c": -1200, "F2t": 60, "F2c": 250, "F6": 90}), "M1",
     "M1 (Our IM7 tape): F1c is -1200 MPa, and a strength is above zero, stated as a positive number"),
    (own(density_kg_m3=0), "M1", "M1 (Our IM7 tape): its density is 0 kg/m^3, and a density is above zero"),
    (own(E1_MPa=-1), "R1", "R1 ply 1: M1 cannot be a ply: E1 is -1 MPa, and a modulus is above zero"),
])
def test_a_material_of_the_setups_own_whose_constants_make_no_ply_is_a_problem_of_its_own_and_of_each_region_using_it(maps, material, where,
                                                                                                                     words):
    setup = skin_and_stiffener()
    setup["materials"] = [material]
    setup["regions"][0]["plies"][0]["material"] = "M1"
    answer = checked(maps, "stiffened-skin-surfaces", setup)
    assert answer["state"] == "incomplete"
    assert any(at == where and says.startswith(words) for at, says in said(answer)), said(answer)


def test_a_material_of_the_setups_own_named_with_a_dataset_or_not_stated_is_a_problem_on_the_ply(maps):
    setup = skin_and_stiffener()
    setup["materials"] = [own(), own("M2", name="Other")]
    setup["regions"][0]["plies"][0].update(material="M1", dataset="ncamp")
    setup["regions"][0]["plies"][1]["material"] = "M3"
    answer = checked(maps, "stiffened-skin-surfaces", setup)
    assert said(answer) == [("R1", "R1 ply 1: M1 is a material of the setup's own, which has no dataset: name no dataset with it"),
                            ("R1", "R1 ply 2: M3 is not a material of the setup's own; its materials are M1 and M2")]


def test_a_point_force_and_probes_stated_on_their_walls_are_ready_within_half_a_layups_thickness_of_the_mid_surface(maps):
    """A point force and the points where the displacement is read (ADR-0168 amendment 1) are each stated on one wall: on its plane, or
    off it by at most half the wall's layup thickness, as a point on the laminate's face is; inside the outline is the solve's to judge."""
    setup = skin_and_stiffener()
    setup["loads"].append({"id": "L3", "is": "point force", "wall": "W2", "at_mm": [150, 50, 30], "force_N": [0, 0, 250]})
    setup["probes"] = [{"id": "P1", "name": "skin's free corner", "wall": "W1", "at_mm": [200, 0, 0.73]},
                       {"id": "P2", "wall": "W2", "at_mm": [200, 50.7, 15]}]
    answer = checked(maps, "stiffened-skin-surfaces", setup)
    assert answer["state"] == "ready", said(answer)


def test_an_edge_held_by_two_supports_is_a_problem(maps):
    setup = skin_and_stiffener()
    setup["supports"].append({"id": "S2", "on": [{"wall": "W1", "edge": "E4"}], "holds": "pinned"})
    answer = checked(maps, "stiffened-skin-surfaces", setup)
    assert said(answer) == [("S2", "edge E4 of W1 is held by both S1 and S2: an edge is held one way")]


def test_a_region_whose_plies_have_a_problem_has_no_numbers_and_its_walls_no_mass(maps):
    answer = checked(maps, "stiffened-skin-surfaces", edit(skin_and_stiffener(), "regions.0.plies.0.material", "im7-8553"))
    skin = answer["regions"][0]
    assert skin["thickness_mm"] is None and skin["Ex_MPa"] is None and skin["mass_g"] is None
    assert skin["areal_mass_missing"] == "R1's plies have a problem"
    assert answer["mass_missing"] == "The walls' mass is not known: R1's plies have a problem"


def test_a_material_the_library_states_no_density_for_leaves_the_mass_unknown_and_says_why(maps):
    """HTS40/TC250's record states no density: the mass is not known, never guessed, and the setup is still ready."""
    setup = skin_and_stiffener()
    setup["regions"][0]["plies"] = [ply(a, 0.2159, material="hts40-tc250") for a in (0, 45, -45, 0)]
    answer = checked(maps, "stiffened-skin-surfaces", setup)
    skin = answer["regions"][0]
    assert answer["state"] == "ready" and skin["thickness_mm"] == pytest.approx(4 * 0.2159, rel=1e-12)
    assert skin["areal_mass_kg_per_m2"] is None and skin["mass_g"] is None
    assert skin["areal_mass_missing"] == "the library states no density for hts40-tc250 (NCAMP 2016 · measured means)"
    assert answer["walls"][0]["mass_g"] is None and answer["walls"][1]["mass_g"] is not None
    assert answer["mass_g"] is None
    assert answer["mass_missing"] == ("The walls' mass is not known: for R1, the library states no density for hts40-tc250 "
                                      "(NCAMP 2016 · measured means)")


def test_a_direction_along_a_closed_boxs_length_stands_on_its_end_walls_and_one_of_their_own_does_not(maps):
    """The box's six faces: W1 and W2 its bottom and top, W3 and W4 its sides, W5 and W6 its ends, square to x. A 0 degree direction
    along x lies along the four long walls and stands on the two ends; 11 degrees from x it gives the ends a direction, 9 does not."""
    supports = [{"id": "S1", "on": [{"wall": "W5", "edge": edge} for edge in ("E1", "E2", "E3", "E4")], "holds": "clamped"}]
    loads = [{"id": "L1", "is": "pressure", "on": ["W2"], "pressure_kPa": 10.0, "pushes_on": "side_a"}]
    whole = {"schema": SCHEMA, "regions": [region("R1", ["W1", "W2", "W3", "W4", "W5", "W6"])], "supports": supports, "loads": loads}
    answer = checked(maps, "box-surfaces", whole)
    assert [where for where, _ in said(answer)] == ["W5", "W6"]

    def ends_at(degrees: float) -> dict:
        turned = (math.cos(math.radians(degrees)), math.sin(math.radians(degrees)), 0.0)
        regions = [region("R1", ["W1", "W2", "W3", "W4"]), region("R2", ["W5", "W6"], zero=turned)]
        return checked(maps, "box-surfaces", {**whole, "regions": regions})

    assert ends_at(11)["state"] == "ready"
    assert [where for where, _ in said(ends_at(9))] == ["W5", "W6"]
    answer = ends_at(90)
    assert answer["state"] == "ready" and answer["mass_g"] == pytest.approx(1580 * 8 * T * 1e-3 * (2 * 300 * 40 + 2 * 300 * 30 + 2 * 40 * 30) * 1e-3,
                                                                           rel=1e-9)


# --- walls drawn solid: the layup's thickness and the drawing's ---------------------------------------------------------------------

def plate_setup(plies: list[dict]) -> dict:
    """The drilled plate (200 x 80 x 3, side A up), clamped along its short edge at x = 0 and pulled along x at x = 200."""
    return {"schema": SCHEMA, "regions": [{"id": "R1", "walls": ["W1"], "plies": plies, "zero_degrees": [1, 0, 0]}],
            "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E1"}], "holds": "pinned"}],
            "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E4"}], "force_N": [10000, 0, 0]}]}


def test_a_solid_walls_layup_must_have_its_drawn_thickness_within_one_percent(maps):
    angles = QUASI * 2
    answer = checked(maps, "plate-two-holes", plate_setup([ply(a, 0.1875) for a in angles]))  # 16 x 0.1875 = 3 mm
    assert answer["state"] == "ready"
    area = 200 * 80 - math.pi * (5**2 + 8**2)
    assert answer["walls"][0]["mass_g"] == pytest.approx(1580 * 3e-3 * area * 1e-6 * 1e3, rel=1e-6)
    assert checked(maps, "plate-two-holes", plate_setup([ply(a, 0.1872) for a in angles]))["state"] == "ready"  # 2.9952 mm: 0.16 % thin
    assert THICKNESS_SHARE == 0.01
    answer = checked(maps, "plate-two-holes", plate_setup([ply(a, T) for a in angles]))  # 2.92608 mm: 2.5 % thin
    assert said(answer) == [("W1", "W1 is drawn 3 mm thick, and R1's layup is 2.92608 mm thick: a layup agrees with a wall drawn solid "
                                   "within 1 % of its thickness")]
    assert answer["walls"][0]["mass_g"] is not None  # the layup's mass, for the engineer to see beside the problem


def test_a_tapered_solid_wall_is_named_with_its_range_and_its_layups_thickness(maps):
    setup = plate_setup([ply(a, 0.25) for a in (0, 90) * 6])  # 3 mm
    setup["supports"][0]["on"] = [{"wall": "W1", "edge": "E2"}]
    setup["loads"][0]["on"] = [{"wall": "W1", "edge": "E1"}]
    answer = checked(maps, "tapered-wall", setup)
    assert said(answer) == [("W1", "W1 tapers from 2.16623 to 3.83333 mm thick as drawn, and R1's layup is 3 mm thick throughout: a layup "
                                   "agrees with a wall drawn solid within 1 % of its thickness, and a region states no ply drops yet")]


def test_a_block_the_part_holds_is_noted_and_left_out_of_the_mass_without_stopping_the_setup(maps):
    setup = plate_setup([ply(a, 0.3125) for a in QUASI * 2])  # 5 mm, the lug's thickness
    answer = checked(maps, "pinned-lug", setup)
    assert answer["state"] == "ready"
    assert answer["notes"] == [{"where": "B2", "says": "B2 is a block, with no wall to give a layup to: no region covers it, and the walls' "
                                                       "mass leaves it out"}]


# --- refused: a setup or a map that is not one ---------------------------------------------------------------------------------------

@pytest.mark.parametrize(("path", "value", "words"), [
    ("schema", "anisotropy.part-setup.v2", "This is not a part setup this check reads: its schema is not anisotropy.part-setup.v1"),
    ("colour", "blue", 'The setup has "colour", which it does not take: it takes schema, regions, supports, loads, criterion, probes, materials, pieces, refine, paths, elements, analysis, modes, f12_star, connections, fracture_energies, law, patterns, cases'),
    ("loads", DELETE, "The setup has no loads"),
    ("materials", [{"id": "X1"}], "The setup's material 1's id is not an id of the form M1"),
    ("materials", [{"id": "M1", "name": "Tape", "E1_MPa": 1, "E2_MPa": 1, "G12_MPa": 1}], "M1 has no nu12"),
    ("materials", [{"id": "M1", "name": "Tape", "E1_MPa": 1, "E2_MPa": 1, "G12_MPa": 1, "nu12": 0.3, "strengths_MPa": {"F1t": 1}}],
     "M1's strengths_MPa has no F1c"),
    ("regions", {"R1": {}}, "The setup's regions are not a list"),
    ("regions", [{}] * 501, "The setup's regions are 501, and at most 500 are read"),
    ("regions.0.plies", [ply(0)] * 501, "R1's plies are 501, and at most 500 are read"),
    ("regions.0.id", "X1", "The setup's region 1's id is not an id of the form R1"),
    ("regions.1.id", "R1", "The setup's regions use the id R1 twice: each has its own"),
    ("regions.0.plies.0.angle_degrees", math.nan, "R1 ply 1's angle_degrees is not a finite number"),
    ("regions.0.plies.0.thickness_mm", math.inf, "R1 ply 1's thickness_mm is not a finite number"),
    ("regions.0.plies.0.thickness_mm", 10**400, "R1 ply 1's thickness_mm is not a finite number"),
    ("regions.0.plies.0.angle_degrees", True, "R1 ply 1's angle_degrees is not a number"),
    ("regions.0.plies.0.angle_degrees", "45", "R1 ply 1's angle_degrees is not a number"),
    ("regions.0.plies.0.fibre", "IM7", 'R1 ply 1 has "fibre", which it does not take: it takes material, angle_degrees, thickness_mm, dataset'),
    ("regions.0.plies.0.material", "x" * 201, "R1 ply 1's material is longer than 200 characters"),
    ("regions.0.name", "Skin\x00", "R1's name holds a character that is not printed"),
    ("regions.0.zero_degrees", [1, 0], "R1's zero_degrees is not three numbers, along x, y and z"),
    ("regions.0.walls", ["wall 1"], "R1's wall 1 is not an id of the form W1"),
    ("supports.0.on", ["W1"], 'S1\'s edge 1 is not an edge: an edge is named by its wall and its own id, as {"wall": "W1", "edge": "E1"}, '
                      'and a piece of one by its id, as {"piece": "C1"}'),
    ("supports.0.on.0", {"wall": "W1", "edge": "H1"}, "S1's edge 1's edge is not an id of the form E1"),
    ("supports.0.holds", "fixed", "S1 holds its edges clamped, pinned, simply supported (with the edge held along itself, or simply "
                                  "supported, free in plane), held in chosen freedoms or as a symmetry plane"),
    ("supports.0", {"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "held", "freedoms": ["x", "u"]},
     "S1's freedoms are a list of some of x, y, z, rx, ry and rz, each once"),
    ("supports.0", {"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "held", "freedoms": ["z", "z"]},
     "S1's freedoms are a list of some of x, y, z, rx, ry and rz, each once"),
    ("supports.0", {"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "held"}, "S1 has no freedoms"),
    ("supports.0", {"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "symmetry", "normal": "w"},
     "S1's symmetry plane's normal is x, y or z"),
    ("supports.0", {"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "clamped", "freedoms": ["x"]},
     'S1 has "freedoms", which it does not take: it takes id, on, holds, moves_mm'),
    ("loads.0.is", "moment", "L1 is an edge force, a point force, a pressure, an acceleration or an edge moment"),
    ("loads.0.pressure_kPa", 3.0, 'L1 has "pressure_kPa", which it does not take: it takes id, is, on, force_N'),
    ("loads.1.pushes_on", "top", "L2 pushes_on side_a or side_b"),
    ("criterion", "von-mises", "The setup's criterion is one of max-stress, max-strain, tsai-hill, tsai-wu"),
    ("loads.0", {"id": "L1", "is": "point force", "on": [{"wall": "W1", "edge": "E2"}], "at_mm": [0, 0, 0], "force_N": [1, 0, 0]},
     'L1 has "on", which it does not take: it takes id, is, wall, at_mm, force_N'),
    ("loads.0", {"id": "L1", "is": "point force", "wall": "W1", "at_mm": [0, 0], "force_N": [1, 0, 0]},
     "L1's at_mm is not three numbers, along x, y and z"),
    ("probes", {"P1": {}}, "The setup's probes are not a list"),
    ("probes", [{"id": "Q1", "wall": "W1", "at_mm": [0, 0, 0]}], "The setup's probe 1's id is not an id of the form P1"),
    ("probes", [{"id": "P1", "wall": "W1"}], "P1 has no at_mm"),
    ("probes", [{"id": "P1", "wall": "W1", "at_mm": [0, 0, 0], "read": "u"}], 'P1 has "read", which it does not take: it takes id, wall, at_mm, name, heights'),
    ("probes", [{"id": "P1", "wall": "W1", "at_mm": [0, 0, 0], "heights": [{"z": 1}]}],
     'P1\'s height 1 is not {"mm": a height in mm} or {"of_thickness": a share of the thickness}'),
    ("probes", [{"id": "P1", "wall": "W1", "at_mm": [0, 0, 0]}, {"id": "P1", "wall": "W2", "at_mm": [0, 50, 5]}],
     "The setup's probes use the id P1 twice: each has its own"),
])
def test_a_setup_that_is_not_one_is_refused_in_a_plain_sentence(maps, path, value, words):
    with pytest.raises(PartSetupRefused) as refused:
        check_part_setup(copy.deepcopy(maps["stiffened-skin-surfaces"]), edit(skin_and_stiffener(), path, value))
    assert str(refused.value) == words


@pytest.mark.parametrize(("change", "words"), [
    (lambda m: m.update(schema="anisotropy.part-map.v2"), "This is not a part map this check reads: its schema is not anisotropy.part-map.v1"),
    (lambda m: m.update(walls="W1"), "The part map's walls are not a list"),
    (lambda m: m["walls"][0].update(id="wall-1"), "The part map's wall 1's id is not an id of the form W1"),
    (lambda m: m["walls"][1].update(id="W1"), "The part map holds two walls W1"),
    (lambda m: m["walls"][0].update(drawn_as="shell"), "The part map's wall W1 is drawn_as neither solid nor mid-surface"),
    (lambda m: m["walls"][0].update(area_mm2=math.nan), "The part map's wall W1's area_mm2 is not a finite number"),
    (lambda m: m["walls"][0].update(normal=[0, 0, 2]), "The part map's wall W1's normal is not a unit vector"),
    (lambda m: m["walls"][0].update(thickness_mm=2.0), "The part map's wall W1 is drawn at its mid-surface, and states a thickness all the same"),
    (lambda m: m["walls"][0]["edges"][1].update(id="E1"), "The part map's wall W1 has two edges E1"),
    (lambda m: m["walls"][0]["edges"][0].update(length_mm=-1), "The part map's wall W1's edge E1's length_mm is below zero"),
    (lambda m: m["walls"][0].update(name="x" * 121), "The part map's wall W1's name is longer than 120 characters"),
    (lambda m: m.pop("bodies"), "The part map's bodies are not a list"),
    (lambda m: m["bodies"][0].update(**{"is": "lump"}), "The part map's body B1 is none of walls, walls and more, block, surfaces"),
])
def test_a_part_map_that_is_not_one_is_refused_in_a_plain_sentence(maps, change, words):
    mapped = copy.deepcopy(maps["stiffened-skin-surfaces"])
    change(mapped)
    with pytest.raises(PartSetupRefused) as refused:
        check_part_setup(mapped, skin_and_stiffener())
    assert str(refused.value) == words


def test_a_solid_walls_drawn_thickness_is_read_as_strictly(maps):
    mapped = copy.deepcopy(maps["plate-two-holes"])
    mapped["walls"][0]["constant_thickness"] = "yes"
    with pytest.raises(PartSetupRefused, match="its constant_thickness is neither true nor false"):
        check_part_setup(mapped, plate_setup([ply(0, 0.1875)] * 16))
    mapped["walls"][0].update(constant_thickness=True, thickness_range_mm=[3.0, 2.0])
    with pytest.raises(PartSetupRefused, match="thickness_range_mm is not a thinnest above zero and a thickest"):
        check_part_setup(mapped, plate_setup([ply(0, 0.1875)] * 16))


@pytest.mark.parametrize(("data", "words"), [
    (b'{"part_map": {}, "setup": {"x": NaN}}', "The request holds NaN, which is not a finite number"),
    (b'{"part_map": {}, "setup": {}, "setup": {}}', 'The request gives the key "setup" twice in one object'),
    (b"[" * 100_000 + b"]" * 100_000, "The request nests its lists and objects deeper than is read"),
    (b"\xff\xfe", "The request is not text in UTF-8"),
    (b"{part_map}", "The request is not JSON"),
    (b'{"part_map": {}}', "The request has no setup"),
    (b"[]", "The request is not an object"),
])
def test_a_request_that_is_not_json_of_a_map_and_a_setup_is_refused(data, words):
    with pytest.raises(PartSetupRefused) as refused:
        read_request(data)
    assert str(refused.value) == words


# --- the studio tool ---------------------------------------------------------------------------------------------------------------

def test_the_tool_writes_the_check_or_the_refusal_as_part_setup_json(maps, tmp_path):
    request = tmp_path / "request.json"
    out = tmp_path / "out"
    request.write_text(json.dumps({"part_map": maps["stiffened-skin-surfaces"], "setup": skin_and_stiffener()}), encoding="utf-8")
    done = subprocess.run([sys.executable, str(STUDIO), "part-setup", str(request), "--out", str(out), "--limit-s", "120"],
                          capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert done.returncode == 0 and done.stdout.startswith("ready: 0 problems"), done.stdout + done.stderr
    answer = json.loads((out / "part-setup.json").read_text(encoding="utf-8"))
    assert answer["state"] == "ready" and answer["check"]["regions"][0]["thickness_mm"] == pytest.approx(8 * T, rel=1e-12)
    walls = len(maps["stiffened-skin-surfaces"]["walls"])  # a ready setup is also read as a plate, or said not to be one (ADR-0206 amendment 13)
    assert answer["plate"] == {"is": False, "reasons": [f"The part has {walls} walls, and a plate is one flat wall"], "left_out": []}
    request.write_text(json.dumps({"part_map": maps["stiffened-skin-surfaces"], "setup": {**skin_and_stiffener(), "schema": "v0"}}), encoding="utf-8")
    done = subprocess.run([sys.executable, str(STUDIO), "part-setup", str(request), "--out", str(out)],
                          capture_output=True, text=True, encoding="utf-8", timeout=180)
    answer = json.loads((out / "part-setup.json").read_text(encoding="utf-8"))
    assert done.returncode == 0 and answer == {"state": "refused", "problem": "This is not a part setup this check reads: its schema is not "
                                                                               "anisotropy.part-setup.v1"}
    assert str(tmp_path) not in done.stdout


def test_the_tool_reads_a_design_asked_for_on_the_setup_by_the_designs_own_reader(maps, tmp_path):
    """A request may carry the layup design asked for (ADR-0174): the check answers as before, and beside it the design as the design's
    job will read it (`part_design.read_design` and its family of stacks), or the design's own sentence for one it refuses."""
    request = tmp_path / "request.json"
    out = tmp_path / "out"
    design = {"target_strength_ratio": 1.5, "material": "im7-8552", "dataset": None, "ply_thickness_mm": T, "most_plies": 16,
              "angles_degrees": None, "regions": ["R1"]}

    def asked(**changed) -> tuple[subprocess.CompletedProcess, dict]:
        request.write_text(json.dumps({"part_map": maps["stiffened-skin-surfaces"], "setup": skin_and_stiffener(),
                                       "design": {**design, **changed}}), encoding="utf-8")
        done = subprocess.run([sys.executable, str(STUDIO), "part-setup", str(request), "--out", str(out)],
                              capture_output=True, text=True, encoding="utf-8", timeout=180)
        return done, json.loads((out / "part-setup.json").read_text(encoding="utf-8"))

    done, answer = asked()
    assert done.returncode == 0 and done.stdout.startswith("ready: 0 problems; the design read"), done.stdout + done.stderr
    assert answer["state"] == "ready" and answer["check"]["state"] == "ready"
    assert answer["design"] == {"state": "read", "target_strength_ratio": 1.5, "material": "im7-8552", "dataset": None,
                                "named": answer["design"]["named"], "ply_thickness_mm": T, "most_plies": 16, "angles_degrees": [0.0, 45.0, -45.0, 90.0],
                                "angles_stated": False, "regions": ["R1"], "regions_stated": True, "stacks": 21}
    for changed, said in (({"target_strength_ratio": 0.8}, "The design's target_strength_ratio is from 1 to 100"),
                          ({"regions": ["R9"]}, "The design's regions name R9, which is not a region of the setup"),
                          ({"most_plies": 6}, "No stack of at most 6 plies at 0, 45, -45 and 90 degrees meets the design rules")):
        done, answer = asked(**changed)
        assert answer["state"] == "ready" and answer["design"]["state"] == "refused" and answer["design"]["problem"].startswith(said), answer
    request.write_text(json.dumps({"part_map": maps["stiffened-skin-surfaces"], "setup": skin_and_stiffener(), "solve": True}), encoding="utf-8")
    subprocess.run([sys.executable, str(STUDIO), "part-setup", str(request), "--out", str(out)], capture_output=True, timeout=180)
    assert json.loads((out / "part-setup.json").read_text(encoding="utf-8"))["problem"] == 'The request has "solve", which it does not take: it takes part_map, setup, design, repair, damaged'


REPAIR = {"wall": "W1", "at": {"lowest_strength_ratio": True}, "damage_diameter_mm": 10.0, "kind": "flush", "cut_from": "side_a", "steps": 2,
          "step_length_mm": 10.0, "plies_per_step": 1, "cover": None, "patch": None,
          "adhesive": {"shear_modulus_MPa": 1000.0, "thickness_mm": 0.1, "shear_strength_MPa": 30.0}}
REPAIRS_HERE = importlib.util.find_spec("anisotropy_fea.part_repair") is not None


def repair_checked(maps: dict, tmp_path: Path, setup: dict, **asked) -> tuple[subprocess.CompletedProcess, dict]:
    request = tmp_path / "request.json"
    out = tmp_path / "out"
    request.write_text(json.dumps({"part_map": maps["stiffened-skin-surfaces"], "setup": setup, **asked}), encoding="utf-8")
    done = subprocess.run([sys.executable, str(STUDIO), "part-setup", str(request), "--out", str(out)], capture_output=True, text=True,
                          encoding="utf-8", timeout=180)
    return done, json.loads((out / "part-setup.json").read_text(encoding="utf-8"))


def test_a_repair_is_read_only_beside_a_ready_setup_and_never_with_a_design(maps, tmp_path):
    """A request may carry a repair on one wall (ADR-0176) in place of a design, never both: a plan holds one run. The repair's reader
    reads the setup's regions, so a setup the check does not find ready is answered with its check alone."""
    _, both = repair_checked(maps, tmp_path, skin_and_stiffener(), repair=REPAIR, design={"target_strength_ratio": 1.5})
    assert both == {"state": "refused", "problem": "The request asks for a layup design and a repair together, and one is checked at a time"}
    unloaded = {**skin_and_stiffener(), "loads": []}
    done, answer = repair_checked(maps, tmp_path, unloaded, repair=REPAIR)
    assert answer["state"] == "incomplete" and "repair" not in answer and done.stdout.startswith("incomplete: 1 problem\n"), done.stdout


@pytest.mark.skipif(REPAIRS_HERE, reason="the fea package here works a repair on a part (ADR-0175)")
def test_a_repair_asked_where_the_fea_package_has_none_is_unavailable(maps, tmp_path):
    done, answer = repair_checked(maps, tmp_path, skin_and_stiffener(), repair=REPAIR)
    assert answer["state"] == "ready" and answer["repair"] == {"state": "unavailable", "problem": "The fea package here works no repair on a part"}
    assert done.stdout.startswith("ready: 0 problems; the repair unavailable"), done.stdout


@pytest.mark.skipif(not REPAIRS_HERE, reason="anisotropy_fea.part_repair is not in this fea package yet (ADR-0175 brings it)")
def test_the_tool_reads_a_repair_asked_for_on_a_ready_setup_by_the_repairs_own_reader(maps, tmp_path):
    done, answer = repair_checked(maps, tmp_path, skin_and_stiffener(), repair=REPAIR)
    assert done.stdout.startswith("ready: 0 problems; the repair read"), done.stdout + done.stderr
    assert answer["repair"]["state"] == "read" and answer["repair"]["wall"] == "W1" and answer["repair"]["region"] == "R1"
    assert answer["repair"]["kind"] == "flush" and answer["repair"]["cut_from"] == "side_a" and answer["repair"]["steps"] == 2
    _, refused = repair_checked(maps, tmp_path, skin_and_stiffener(), repair={**REPAIR, "wall": "W9"})
    assert refused["state"] == "ready" and refused["repair"]["state"] == "refused" and refused["repair"]["problem"]
    assert str(tmp_path) not in json.dumps(refused)
