"""A piece of a wall's area held by a support (ADR-0187 amendment 2): a grip's band, a pad, a face held down, on made-up parts.

A piece with a wall and neither an edge nor a hole is the part of that wall inside its box, or the whole wall without one. The solve cuts
the wall along the box's outline, so the mesh's elements lie wholly in it or out of it, and a support holds every node of its elements.
Each proof here is against a closed form or against the same part held on an edge: a strip gripped over a band bends as a strip clamped
at the band's inner end, pulled by moving one band it carries its stiffness times the stretch between the bands, and a strip held down
over its whole face by a pressure carries the pressure's force in that support alone.
"""

from __future__ import annotations

import copy
from pathlib import Path

import numpy as np
import pytest
from test_plate_step import Drawn

from anisotropy_engine.library import library_material
from anisotropy_engine.response import abd_compliance
from anisotropy_fea import part_solve
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import PartSetupRefused, check_part_setup, engine_plies
from anisotropy_fea.part_solve import PartSolveRefused

MATERIAL = "im7-8552"
PLY_MM = 0.18288
CROSS_PLY = [0, 90, 0, 90, 90, 0, 90, 0]
LENGTH, WIDTH = 200.0, 20.0
GRIP = 32.0  # the band's length, mm: not a whole number of 5 mm elements, so the band's inner end is a cut the mesh follows
SIZE = 5.0


@pytest.fixture(scope="module")
def strips(tmp_path_factory) -> dict[str, tuple[Path, dict]]:
    """The strip 200 x 20 mm, and the strip as long as its part outside the band, 168 x 20 mm, each with its map."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    drawn = Drawn(tmp_path_factory.mktemp("area"))
    files = {"strip": drawn.write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step"),
             "short": drawn.write(lambda occ: occ.addRectangle(GRIP, 0, 0, LENGTH - GRIP, WIDTH), "short.step")}
    return {name: (path, read_part_map(path)) for name, path in files.items()}


def edge_at(mapped: dict, x: float) -> str:
    return next(e["id"] for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][0] - x) < 1e-6)


def setup(supports: list[dict], loads: list[dict], pieces: list[dict] | None = None) -> dict:
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in CROSS_PLY]}],
            "supports": supports, "loads": loads, **({"pieces": pieces} if pieces is not None else {})}


def band(ident: str = "C1", low: float = 0.0, high: float = GRIP) -> dict:
    return {"id": ident, "wall": "W1", "within_mm": [[low, -1, -1], [high, WIDTH + 1, 1]]}


def tip_force(mapped: dict, force=(0.0, 0.0, 1.0)) -> list[dict]:
    return [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)}], "force_N": list(force)}]


def compliance():
    return abd_compliance(engine_plies([(library_material(MATERIAL).lamina, a, PLY_MM) for a in CROSS_PLY]))


def node_near(solved, point_mm) -> int:
    return int(np.argmin(np.linalg.norm(solved.model.mesh.nodes - np.asarray(point_mm) * 1e-3, axis=1)))


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
def test_a_strip_gripped_over_a_band_bends_as_the_strip_clamped_at_the_bands_inner_end(strips):
    """The band x <= 32 mm clamped holds the strip rigidly there, so its tip moves as a 168 mm strip clamped at its end does (the same
    model past the band), and as the beam's F L^3 d11 / (3 b) with L = 168 mm. The mesh is cut at x = 32 mm, so the band's elements end
    there; the support takes the whole tip force, about its elements' middle; the band's two inner corners are where the stress has no
    finite value."""
    path, mapped = strips["strip"]
    held = [{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"}]
    solved = part_solve.solve(path, mapped, setup(held, tip_force(mapped), [band()]), element_size_mm=SIZE)
    assert solved.answer["solver"]["name"] == "our shell"
    nodes_mm = solved.model.mesh.nodes * 1e3
    gripped = nodes_mm[solved.model.edge_lines[("W1", "C1")].ravel()]
    assert gripped[:, 0].min() == pytest.approx(0.0, abs=1e-6) and gripped[:, 0].max() == pytest.approx(GRIP, abs=1e-6)
    inside = (nodes_mm[:, 0] <= GRIP + 1e-6)
    assert set(np.flatnonzero(inside).tolist()) == set(np.unique(solved.model.edge_lines[("W1", "C1")]).tolist())  # every node of the band
    assert np.abs(solved.displacements[inside]).max() == 0.0

    short_path, short_map = strips["short"]
    root = [{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(short_map, GRIP)}], "holds": "clamped"}]
    clamped_end = part_solve.solve(short_path, short_map, setup(root, tip_force(short_map)), element_size_mm=SIZE)
    tip = solved.displacements[node_near(solved, (LENGTH, WIDTH / 2, 0))][2]
    short_tip = clamped_end.displacements[node_near(clamped_end, (LENGTH, WIDTH / 2, 0))][2]
    assert tip == pytest.approx(short_tip, rel=1e-6)  # measured 2e-11: past the band the two models are one
    _, _, d = compliance()
    beam = (LENGTH - GRIP) ** 3 * 1e-9 * d[0, 0] / (3 * WIDTH * 1e-3)
    assert tip == pytest.approx(beam, rel=0.005)

    (support,) = solved.answer["supports"]
    assert support["force_N"] == pytest.approx([0.0, 0.0, -1.0], abs=1e-6)
    about = support["about_mm"]
    assert about[0] == pytest.approx(GRIP / 2, abs=1.0) and about[1] == pytest.approx(WIDTH / 2, abs=1.0)
    assert support["moment_N_mm"][1] == pytest.approx(LENGTH - about[0], rel=1e-6)
    places, names = part_solve.singular_places(solved.model, part_solve.read_setup(mapped, setup(held, tip_force(mapped), [band()])), mapped)
    corners = places[[k for k, name in enumerate(names) if name == "a corner of support S1's area"]] * 1e3
    assert sorted(map(tuple, np.round(corners, 6))) == [(GRIP, 0.0, 0.0), (GRIP, WIDTH, 0.0)]


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
def test_a_strip_pulled_by_moving_one_gripped_band_carries_its_stiffness_times_the_stretch_between_the_bands(strips):
    """A tension coupon's grips: the band x <= 32 mm clamped, the band x >= 168 mm held in every freedom and moved 0.1 mm along x. The
    strip between the bands, 136 mm, stretches 0.1 mm, so it carries b / a11 times 0.1 / 136 (a11 of the laminate's in-plane compliance)
    to half a percent: the grips hold its narrowing near them, which a cross-ply's small Poisson's ratio makes little of."""
    path, mapped = strips["strip"]
    held = [{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"},
            {"id": "S2", "on": [{"piece": "C2"}], "holds": "held", "freedoms": ["x", "y", "z", "rx", "ry", "rz"], "moves_mm": [0.1, 0, 0]}]
    solved = part_solve.solve(path, mapped, setup(held, [], [band(), band("C2", LENGTH - GRIP, LENGTH)]), element_size_mm=SIZE)
    a, _, _ = compliance()
    force = WIDTH * 1e-3 / a[0, 0] * 0.1 / (LENGTH - 2 * GRIP)
    reactions = {s["id"]: s for s in solved.answer["supports"]}
    assert reactions["S2"]["force_N"][0] == pytest.approx(force, rel=0.005)
    assert reactions["S1"]["force_N"][0] == pytest.approx(-reactions["S2"]["force_N"][0], rel=1e-6)
    assert reactions["S2"]["moves_mm"] == [0.1, 0.0, 0.0]
    middle = solved.displacements[node_near(solved, (LENGTH / 2, WIDTH / 2, 0))][0]
    assert middle == pytest.approx(0.05e-3, rel=0.01)


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
def test_a_strip_held_down_over_its_whole_face_carries_a_pressure_in_that_support_and_does_not_move(strips):
    """A piece with no box is its wall's whole area: held in z everywhere, the strip does not move under 10 kPa, and the support carries
    the pressure's 10 kPa times 200 x 20 mm, 40 N."""
    path, mapped = strips["strip"]
    held = [{"id": "S1", "on": [{"piece": "C1"}], "holds": "held", "freedoms": ["z"]}]
    pressure = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 10.0, "pushes_on": "side_a"}]
    solved = part_solve.solve(path, mapped, setup(held, pressure, [{"id": "C1", "wall": "W1"}]), element_size_mm=SIZE)
    assert solved.model.areas["C1"].size == solved.model.mesh.elements.shape[0]
    assert np.abs(solved.displacements[:, 2]).max() == 0.0
    (support,) = solved.answer["supports"]
    assert support["force_N"][2] == pytest.approx(40.0, rel=1e-6)
    assert support["force_N"][:2] == pytest.approx([0.0, 0.0], abs=1e-9)


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
def test_a_box_that_holds_none_of_the_wall_or_a_solid_wall_is_refused_and_a_mesh_cut_for_another_band_is_not_reused(strips):
    path, mapped = strips["strip"]
    held = [{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"}]
    clear = {"id": "C1", "wall": "W1", "within_mm": [[0, 25, -1], [30, 40, 1]]}  # beside the strip, in its plane
    with pytest.raises(PartSolveRefused) as refused:
        part_solve.solve(path, mapped, setup(held, tip_force(mapped), [clear]), element_size_mm=SIZE)
    assert str(refused.value) == "Piece C1's box holds none of wall W1's area: state a box round the part of it the piece is"
    model = part_solve.build_model(path, mapped, part_solve.read_setup(mapped, setup(held, tip_force(mapped), [band()])), SIZE)
    with pytest.raises(ValueError, match="The mesh was made for other pieces"):
        part_solve.solve(path, mapped, setup(held, tip_force(mapped), [band(high=40.0)]), model=model)
    solid = {**setup(held, tip_force(mapped), [band()]), "elements": "solid"}
    with pytest.raises(PartSolveRefused, match="Support S1 holds a piece of a wall's area, which a solid wall does not take yet"):
        part_solve.solve(path, mapped, solid, element_size_mm=SIZE)


# --- the setup's check ---------------------------------------------------------------------------------------------------------------

def said(answer: dict) -> list[tuple[str, str]]:
    return [(p["where"], p["says"]) for p in answer.get("problems") or []]


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
def test_a_band_a_pad_and_a_whole_face_held_make_a_ready_setup(strips):
    _, mapped = strips["strip"]
    held = [{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"},
            {"id": "S2", "on": [{"piece": "C2"}, {"piece": "C3"}], "holds": "held", "freedoms": ["z"], "moves_mm": [0, 0, -1]}]
    pieces = [band(), {"id": "C2", "wall": "W1", "within_mm": [[90, 5, 0], [110, 15, 0]]}, {"id": "C3", "wall": "W1"}]
    answer = check_part_setup(copy.deepcopy(mapped), setup(held, tip_force(mapped), pieces))
    assert said(answer) == [] and answer["state"] == "ready"


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
@pytest.mark.parametrize(("change", "where", "words"), [
    (lambda s: s["pieces"][0].update(within_mm=[[0, 0, 5], [30, 20, 6]]), "C1",
     "C1's box lies off the plane of W1, so it holds none of its area: state a box that the wall's surface passes through"),
    (lambda s: s["pieces"][0].update(within_mm=[[300, 0, -1], [330, 20, 1]]), "C1",
     "C1's box lies clear of W1, so it holds none of its area: state a box round the part of the wall the piece is"),
    (lambda s: s["supports"][0].update(holds="simply supported"), "S1",
     "S1 is simply supported on piece C1, a piece of W1's area, and only an edge is held that way: clamp it, pin it or hold it in "
     "chosen freedoms"),
    (lambda s: s["loads"].append({"id": "L2", "is": "edge force", "on": [{"piece": "C1"}], "force_N": [1, 0, 0]}), "L2",
     "L2 is spread along edges, and C1 is a piece of a wall's area: name the edges or the pieces of edges it acts on"),
    (lambda s: s.update(refine=[{"id": "F1", "piece": "C1", "size_mm": 1.0}]), "F1",
     "F1 names piece C1, a piece of a wall's area, and the mesh is made finer along an edge, a hole or a piece of one"),
])
def test_each_problem_with_a_piece_of_a_walls_area_makes_the_setup_incomplete_and_says_where(strips, change, where, words):
    _, mapped = strips["strip"]
    stated = setup([{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"}], tip_force(mapped), [band()])
    change(stated)
    answer = check_part_setup(copy.deepcopy(mapped), stated)
    assert answer["state"] == "incomplete" and (where, words) in said(answer), said(answer)


def test_a_piece_of_an_edge_and_a_hole_both_is_refused():
    from anisotropy_fea.part_setup import read_piece

    with pytest.raises(PartSetupRefused) as refused:
        read_piece({"id": "C1", "wall": "W1", "edge": "E1", "hole": "H1"}, 1)
    assert str(refused.value) == "C1 is a piece of one edge, of one hole or of its wall's area: give edge or hole, not both"
    assert read_piece({"id": "C1", "wall": "W1"}, 1).area


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
def test_a_band_held_is_read_as_the_part_of_the_walls_area_in_its_box_and_holds_the_strip_as_a_whole(strips):
    """The reading lists the band as the part of W1's area within its box, and its four corners on the strip hold every rigid motion:
    clamped, nothing is free; held in z alone, the strip may slide and turn in its plane."""
    from anisotropy_fea.part_reading import read_part_model

    _, mapped = strips["strip"]
    clamped = read_part_model(copy.deepcopy(mapped), setup([{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"}],
                                                           tip_force(mapped), [band()]))
    sl = clamped["supports_and_loads"]
    assert sl["pieces"][0]["of"] == "the area" and sl["pieces"][0]["length_mm"] is None
    assert sl["rigid_body"]["held"] and sl["rigid_body"]["certain"]
    assert "Pieces: C1 is the part of the area of W1 within x 0 to 32, y -1 to 21, z -1 to 1 mm." in clamped["says"]
    down = read_part_model(copy.deepcopy(mapped), setup([{"id": "S1", "on": [{"piece": "C1"}], "holds": "held", "freedoms": ["z"]}],
                                                        tip_force(mapped), [band()]))
    free = down["supports_and_loads"]["rigid_body"]
    assert not free["held"] and {f["is"] for f in free["free"]} == {"translation", "turn"}, free


# --- a pressure on a piece of a wall's area ------------------------------------------------------------------------------------------

def pad_pressure(low: float = 100.0) -> tuple[list[dict], list[dict]]:
    """10 kPa pushing on side A of the strip's part x >= `low`, C2, a box drawn in the strip's plane."""
    return ([{"id": "L1", "is": "pressure", "on": [{"piece": "C2"}], "pressure_kPa": 10.0, "pushes_on": "side_a"}],
            [{"id": "C2", "wall": "W1", "within_mm": [[low, 0, 0], [LENGTH, WIDTH, 0]]}])


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
def test_a_pressure_on_the_outer_part_of_a_cantilever_strip_bends_it_as_a_beam_loaded_over_that_part(strips):
    """A strip clamped at x = 0 with 10 kPa on its part x >= 100 mm alone: the clamp carries 10 kPa times 100 x 20 mm, 20 N, at 150 mm,
    and the tip moves as a cantilever under a line load w = p b from a to L: w d11 / (24 b) (3 L^4 - 4 a^3 L + a^4), EI = b / d11. The
    reading adds the same 20 N up from the box alone."""
    from anisotropy_fea.part_reading import read_part_model

    path, mapped = strips["strip"]
    root = [{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(mapped, 0.0)}], "holds": "clamped"}]
    loads, pieces = pad_pressure()
    stated = setup(root, loads, pieces)
    solved = part_solve.solve(path, mapped, stated, element_size_mm=SIZE)
    (support,) = solved.answer["supports"]
    assert support["force_N"] == pytest.approx([0.0, 0.0, 20.0], abs=1e-6)
    assert support["moment_N_mm"][1] == pytest.approx(-20.0 * 150.0, rel=1e-6)
    _, _, d = compliance()
    a, length, p = 0.1, LENGTH * 1e-3, 10e3
    beam = p * d[0, 0] / 24 * (3 * length**4 - 4 * a**3 * length + a**4)
    tip = solved.displacements[node_near(solved, (LENGTH, WIDTH / 2, 0))][2]
    assert -tip == pytest.approx(beam, rel=0.005)
    pushed = solved.model.mesh.nodes[np.unique(solved.model.mesh.elements[solved.model.areas["C2"]])] * 1e3
    assert pushed[:, 0].min() == pytest.approx(100.0, abs=1e-6)
    read = read_part_model(copy.deepcopy(mapped), stated)["supports_and_loads"]["loads"][0]
    assert read["walls"] == ["W1"] and read["force_N"] == pytest.approx([0.0, 0.0, -20.0])


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
@pytest.mark.parametrize(("change", "words"), [
    (lambda s: s["loads"][0]["on"].append("W1"),
     "L1 pushes on W1 and on piece C2 of it both, which would push there twice: name the wall or the piece"),
    (lambda s: s["loads"][0].update(distribution="sine"),
     "L1 is a sine over its walls, and a sine is not put on a piece of a wall's area: name whole walls, or make it uniform"),
    (lambda s: s["pieces"].append({"id": "C3", "wall": "W1", "edge": "E1"}) or s["loads"][0]["on"].append({"piece": "C3"}),
     "L1 pushes on piece C3, a piece of an edge or a hole: a pressure pushes on walls or on pieces of a wall's area"),
])
def test_each_problem_with_a_pressure_on_a_piece_makes_the_setup_incomplete(strips, change, words):
    _, mapped = strips["strip"]
    loads, pieces = pad_pressure()
    stated = setup([{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(mapped, 0.0)}], "holds": "clamped"}], loads, pieces)
    assert check_part_setup(copy.deepcopy(mapped), copy.deepcopy(stated))["state"] == "ready"
    change(stated)
    answer = check_part_setup(copy.deepcopy(mapped), stated)
    assert answer["state"] == "incomplete" and ("L1", words) in said(answer), said(answer)
