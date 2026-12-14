"""A part's edge simply supported (ADR-0169 amendment 8): held out of the wall's plane and along the edge through the laminate's
thickness, free to turn about its own line and to slide across it in the wall's plane.

The proof that the edge slides across itself is an unsymmetric [0/90] plate, whose bending stretches its mid-surface: simply supported
on its four edges under a pressure it deflects as Navier's double series of classical laminate theory says, whose fields u = U cos sin,
v = V sin cos and w = W sin sin hold v and w along x = 0 and x = a and leave u free there (the series is written here from the
laminate's A, B and D, the engine's); pinned, its edges kept from sliding, it deflects 42 % less. The same plate drawn turned in space
is held in each edge's own axes and deflects as drawn flat; a thick one is said to be. Which freedoms a node is held in, and along which
axes, is checked without a solve."""

from __future__ import annotations

import math

import numpy as np
import pytest
from test_part_solve import CROSS_PLY, PLY_MM, SIDE, clamped, engine_laminate, needs_ccx, needs_gmsh, nearest, setup
from test_plate_step import Drawn

from anisotropy_engine.laminate import abd_matrices
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_files import FIRST_SYSTEM, abaqus_file, ansys_file, system_axes
from anisotropy_fea.part_solve import (
    AXES_CHECK, MESH_CHECK, PLANE_COLUMNS, SCHEMA, Hold, PartSolveRefused, _plane_held_sets, held_groups, held_nodes, node_hold, runs,
    solve, write_deck,
)

X, Y, Z = np.eye(3)
TURNED_BY = (0.4, 0.7, 0.3)  # the turned plate: about z, then x, then z again (radians)


def turn() -> np.ndarray:
    c, s = math.cos, math.sin
    a, b, g = TURNED_BY
    about_z = lambda t: np.array([[c(t), -s(t), 0], [s(t), c(t), 0], [0, 0, 1]])  # noqa: E731
    about_x = lambda t: np.array([[1, 0, 0], [0, c(t), -s(t)], [0, s(t), c(t)]])  # noqa: E731
    return about_z(a) @ about_x(b) @ about_z(g)


@pytest.fixture(scope="module")
def plates(tmp_path_factory) -> dict[str, tuple]:
    """The 200 mm plate drawn flat in xy, the same plate turned in space, and a 20 mm one turned, each with its map."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    drawn = Drawn(tmp_path_factory.mktemp("plates"))
    R = turn()
    axis, angle = _axis_angle(R)

    def turned(side):
        def build(occ):
            occ.addRectangle(0, 0, 0, side, side)
            occ.rotate([(2, 1)], 0, 0, 0, *axis, angle)
        return build

    files = {"flat": drawn.write(lambda occ: occ.addRectangle(0, 0, 0, SIDE, SIDE), "flat.step"),
             "turned": drawn.write(turned(SIDE), "turned.step"), "small turned": drawn.write(turned(20.0), "small-turned.step")}
    return {name: (path, read_part_map(path)) for name, path in files.items()}


def _axis_angle(R: np.ndarray) -> tuple[np.ndarray, float]:
    angle = math.acos((np.trace(R) - 1) / 2)
    axis = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * math.sin(angle))
    return axis, angle


def named(answer: dict, name: str) -> dict:
    """The answer's check of that name."""
    [check] = [c for c in answer["checks"] if c["name"] == name]
    return check


def every_edge(mapped: dict, holds: str) -> list[dict]:
    return clamped(*[("W1", e["id"]) for e in mapped["walls"][0]["edges"]], holds=holds)


def pressed(kpa: float) -> list[dict]:
    return [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": kpa, "pushes_on": "side_a"}]


def side_a_normal(mapped: dict) -> np.ndarray:
    wall = mapped["walls"][0]
    normal = np.asarray(wall["normal"], dtype=float)
    return normal if wall["side_a"]["along_normal"] else -normal


def navier_clt(A: np.ndarray, B: np.ndarray, D: np.ndarray, a: float, q: float, x: float, y: float, terms: int = 79) -> float:
    """w at (x, y) of a square cross-ply plate of side a, simply supported so that each edge slides across itself, under a uniform
    pressure q along +z, by classical laminate theory: each odd term's U, V and W make the energy of u = U cos(ax) sin(by),
    v = V sin(ax) cos(by), w = W sin(ax) sin(by) least against the load's 16 q / (pi^2 m n) (A16, A26, B16, B26, D16 and D26 zero)."""
    w = 0.0
    for m in range(1, terms + 1, 2):
        for n in range(1, terms + 1, 2):
            al, be = m * math.pi / a, n * math.pi / a
            # strains and curvatures of each amplitude, the sin-sin part and the cos-cos part
            e_ss = np.array([[-al, 0, 0], [0, -be, 0], [0, 0, 0]])
            k_ss = np.array([[0, 0, al * al], [0, 0, be * be], [0, 0, 0]])
            e_cc = np.array([[0, 0, 0], [0, 0, 0], [be, al, 0]])
            k_cc = np.array([[0, 0, 0], [0, 0, 0], [0, 0, -2 * al * be]])
            K = sum(e.T @ A @ e + e.T @ B @ k + k.T @ B @ e + k.T @ D @ k for e, k in ((e_ss, k_ss), (e_cc, k_cc)))
            _, _, W = np.linalg.solve(K, [0.0, 0.0, 16 * q / (math.pi ** 2 * m * n)])
            w += W * math.sin(al * x) * math.sin(be * y)
    return w


# --- which freedoms, along which axes -----------------------------------------------------------------------------------------------

def test_a_simply_supported_edge_along_an_axis_is_held_in_the_parts_axes_and_one_along_none_in_its_own():
    # an edge along y of a wall in xy: z and y held, and the turning about x, the wall's in-plane normal to the edge
    assert node_hold([Z, Y], [np.cross(Y, Z)]) == Hold((2, 3, 4))
    assert node_hold([Z, X], [np.cross(X, Z)]) == Hold((1, 3, 5))
    # where two such edges meet: every displacement, and the turnings about x and y; with a pinned edge, every displacement and the one
    assert node_hold([Z, Y, Z, X], [X, Y]) == Hold((1, 2, 3, 4, 5))
    assert node_hold([Z, Y, X, Y, Z], [X]) == Hold((1, 2, 3, 4))
    assert node_hold([Z, Y] + list(np.eye(3)), [X] + list(np.eye(3))) == Hold((1, 2, 3, 4, 5, 6))  # and a clamped edge
    # an edge at 30 degrees in the xy plane: held in its own axes, the free direction first
    t = np.array([math.cos(math.radians(30)), math.sin(math.radians(30)), 0.0])
    hold = node_hold([Z, t], [np.cross(t, Z)])
    assert hold.freedoms == (2, 3, 4)
    assert abs(hold.axes[0] @ np.cross(t, Z)) == pytest.approx(1.0)
    assert np.allclose(hold.axes @ hold.axes.T, np.eye(3)) and np.linalg.det(hold.axes) == pytest.approx(1.0)
    assert np.linalg.norm(hold.axes[1:] @ t) == pytest.approx(1.0) and np.linalg.norm(hold.axes[1:] @ Z) == pytest.approx(1.0)
    # a turning held about a direction the displacements are held in is no simple support of any edge: along the part's axes it is
    # the freedoms the supports name (ADR-0193: an edge held in y, z and ry), along none of them it cannot be put together
    assert node_hold([Z, Y], [Y], node=6) == Hold((2, 3, 5))
    with pytest.raises(PartSolveRefused, match="cannot be put together"):
        node_hold([Z, t], [t], node=6)





def test_a_simple_support_free_in_its_plane_holds_the_normal_and_the_turning_alone_in_the_parts_axes_or_in_its_own():
    # ADR-0169 amendment 18: an edge along y of a wall in xy holds z and the turning about x, along x z and about y, both where they meet
    assert node_hold([Z], [np.cross(Y, Z)]) == Hold((3, 4))
    assert node_hold([Z], [np.cross(X, Z)]) == Hold((3, 5))
    assert node_hold([Z, Z], [-Y, X]) == Hold((3, 4, 5))
    # an edge at 30 degrees in a wall turned in space: its own axes, the normal first and the turning second
    R = turn()
    n, t = R @ Z, R @ np.array([math.cos(math.radians(30)), math.sin(math.radians(30)), 0.0])
    across = R @ np.array([-math.sin(math.radians(30)), math.cos(math.radians(30)), 0.0])
    hold = node_hold([n], [np.cross(t, n)])
    assert hold.freedoms == (1, 5)
    assert np.allclose(hold.axes @ hold.axes.T, np.eye(3)) and np.linalg.det(hold.axes) == pytest.approx(1.0)
    assert abs(hold.axes[0] @ n) == pytest.approx(1.0) and abs(hold.axes[1] @ np.cross(t, n)) == pytest.approx(1.0)
    # where two such edges meet: the normal and every turning across it; the normal alone, and the turnings about it and one across
    corner = node_hold([n, n], [np.cross(t, n), np.cross(across, n)])
    assert corner.freedoms == (1, 5, 6) and abs(corner.axes[0] @ n) == pytest.approx(1.0)
    assert node_hold([n], []).freedoms == (1,) and node_hold([n], [n, np.cross(t, n)]).freedoms == (1, 4, 5)
    # a turning neither across the one held displacement nor about it cannot be put together
    with pytest.raises(PartSolveRefused, match="cannot be put together"):
        node_hold([n], [(n + t) / np.linalg.norm(n + t)], node=6)
def test_a_sheet_loaded_in_its_plane_holds_at_a_simply_supported_edge_only_the_plane_translation_along_it():
    # a sheet across z: CalculiX's x and y are the drawing's; a clamped or pinned node holds both, an edge along y the y, along x the x
    holds = {0: Hold((1, 2, 3)), 1: Hold((2, 3, 4)), 2: Hold((1, 3, 5)), 3: Hold((1, 2, 3, 4, 5)), 4: Hold((1, 2, 3, 4, 5, 6))}
    deck = _plane_held_sets(holds, list(PLANE_COLUMNS[2]))
    assert deck == ["*NSET, NSET=HELD", "1, 4, 5", "*BOUNDARY", "HELD, 1, 2",
                    "*NSET, NSET=HELD1", "3", "*BOUNDARY", "HELD1, 1, 1", "*NSET, NSET=HELD2", "2", "*BOUNDARY", "HELD2, 2, 2"]
    # a sheet across x: the drawing's y and z written as CalculiX's x and y, so an edge along z (holding x, z) holds CalculiX's y
    assert _plane_held_sets({7: Hold((1, 3, 6))}, list(PLANE_COLUMNS[0])) == ["*NSET, NSET=HELD2", "8", "*BOUNDARY", "HELD2, 2, 2"]
    # an edge held in its own axes is never written in the plane deck: its part goes to the shells
    with pytest.raises(PartSolveRefused, match="only along the drawing's axes"):
        _plane_held_sets({0: Hold((2, 3, 4), np.eye(3))}, list(PLANE_COLUMNS[2]))

# --- the physics --------------------------------------------------------------------------------------------------------------------

@needs_gmsh
@needs_ccx
def test_an_unsymmetric_plate_simply_supported_slides_across_its_edges_and_deflects_as_naviers_laminate_series_says(plates):
    path, mapped = plates["flat"]
    kpa, angles = 3.0, [0, 90]
    A, B, D = abd_matrices(engine_laminate(angles))
    solved = solve(path, mapped, setup(["W1"], angles, every_edge(mapped, "simply supported"), pressed(kpa)), element_size_mm=10.0,
                   shell="calculix")  # CalculiX's shell here; our own shell's test is below
    answer = solved.answer
    names = ["equilibrium", "moment equilibrium", "printed reactions", MESH_CHECK]
    assert answer["schema"] == SCHEMA and [c["name"] for c in answer["checks"]] == names
    assert all(c["passed"] for c in answer["checks"]), answer["checks"]
    centre = nearest(solved, (SIDE / 2, SIDE / 2, 0))
    x, y, _ = solved.model.mesh.nodes[centre]
    navier = navier_clt(A, B, D, SIDE * 1e-3, -kpa * 1e3, x, y)  # a pressure on side A pushes along -z here
    w = solved.displacements[centre][2]
    assert w / navier == pytest.approx(1.0, abs=0.01)
    # its edges slide across themselves: the midpoint of the edge at x = 0 moves along x, and along neither y nor z
    edge = nearest(solved, (0.0, SIDE / 2, 0))
    moved = solved.displacements[edge]
    assert abs(moved[0]) > 1e-3 * abs(w) and abs(moved[1]) < 1e-9 * abs(w) and abs(moved[2]) < 1e-9 * abs(w)
    assert answer["supports"][0]["holds"] == "simply supported"
    total = kpa * 1e3 * (SIDE * 1e-3) ** 2
    assert answer["supports"][0]["force_N"] == pytest.approx([0.0, 0.0, total], abs=1e-6 * total)  # CalculiX prints seven digits
    # pinned, the edges kept from sliding: 42 % less (0.578 of it on 10 mm elements)
    pinned = solve(path, mapped, setup(["W1"], angles, every_edge(mapped, "pinned"), pressed(kpa)), element_size_mm=10.0, shell="calculix")
    assert pinned.displacements[centre][2] / w == pytest.approx(0.578, abs=0.01)


@needs_gmsh
@needs_ccx
def test_a_plate_simply_supported_drawn_turned_in_space_is_held_in_each_edges_own_axes_and_deflects_as_drawn_flat(plates):
    R = turn()
    flat_path, flat_map = plates["flat"]
    path, mapped = plates["turned"]
    flat = solve(flat_path, flat_map, setup(["W1"], CROSS_PLY, every_edge(flat_map, "simply supported"), pressed(3.0)), element_size_mm=10.0,
                 shell="calculix")
    turned = solve(path, mapped, setup(["W1"], CROSS_PLY, every_edge(mapped, "simply supported"), pressed(3.0), zero=tuple(R @ X)),
                   element_size_mm=10.0)
    assert turned.answer["solver"]["name"] == "CalculiX"  # by default: our own shell holds a node only along the part's axes
    assert "*TRANSFORM" not in write_deck(flat.model, flat.setup, flat.applied)
    assert "*TRANSFORM" in write_deck(turned.model, turned.setup, turned.applied)
    names = [c["name"] for c in turned.answer["checks"]]
    assert names == ["equilibrium", "moment equilibrium", "printed reactions", AXES_CHECK, MESH_CHECK]
    assert all(c["passed"] for c in turned.answer["checks"]), turned.answer["checks"]
    assert "run along no axis of the drawing, so CalculiX holds them at the two faces" in named(turned.answer, AXES_CHECK)["says"]
    w_flat = flat.displacements[nearest(flat, (SIDE / 2, SIDE / 2, 0))] @ side_a_normal(flat_map)
    w_turned = turned.displacements[nearest(turned, R @ np.array([SIDE / 2, SIDE / 2, 0]))] @ side_a_normal(mapped)
    assert w_turned / w_flat == pytest.approx(1.0, abs=1e-3)
    assert w_flat < 0  # pushed on side A, toward side B
    total = 3.0e3 * (SIDE * 1e-3) ** 2
    assert np.linalg.norm(turned.answer["supports"][0]["force_N"]) == pytest.approx(total, rel=1e-6)


@needs_gmsh
@needs_ccx
def test_a_thick_wall_simply_supported_along_no_axis_is_said_to_be_held_at_its_faces(plates):
    path, mapped = plates["small turned"]
    angles = [0, 90] * 6  # 2.19 mm on a 20 mm plate: thicker than a tenth of each edge
    solved = solve(path, mapped, setup(["W1"], angles, every_edge(mapped, "simply supported"), pressed(3.0), zero=tuple(turn() @ X)),
                   element_size_mm=2.0)
    check = named(solved.answer, AXES_CHECK)
    assert not check["passed"]
    assert "thicker than a tenth of their length, so the answer may be too soft by a percent or more" in check["says"]
    assert len(angles) * PLY_MM > 2.0


@needs_gmsh
@needs_ccx
def test_the_abaqus_and_ansys_files_hold_each_simply_supported_edge_as_calculix_does_in_the_same_axes(plates):
    R = turn()
    flat_path, flat_map = plates["flat"]
    path, mapped = plates["turned"]
    flat = solve(flat_path, flat_map, setup(["W1"], CROSS_PLY, every_edge(flat_map, "simply supported"), pressed(3.0)), element_size_mm=10.0)
    turned = solve(path, mapped, setup(["W1"], CROSS_PLY, every_edge(mapped, "simply supported"), pressed(3.0), zero=tuple(R @ X)),
                   element_size_mm=10.0)
    # drawn along the axes: held in the part's axes, no transform in any file
    groups = held_groups(held_nodes(flat.model, flat.setup)[1])
    assert all(group.axes is None for group in groups)
    abaqus, ansys = abaqus_file(flat.model, flat.setup, flat.applied), ansys_file(flat.model, flat.setup, flat.applied)
    assert "*Transform" not in abaqus and "NROTAT,ALL" not in ansys
    boundary = abaqus.splitlines()[abaqus.splitlines().index("*Boundary") + 1:]
    for group in groups:
        assert [f"{group.name}, {a}, {b}" for a, b in runs(group.freedoms)] == [line for line in boundary if line.startswith(f"{group.name}, ")]
        labels = [line.split(",")[2] for line in ansys.splitlines() if line.startswith(f"D,N_{group.name},")]
        assert labels == (["ALL"] if len(group.freedoms) == 6 else [("UX", "UY", "UZ", "ROTX", "ROTY", "ROTZ")[f - 1] for f in group.freedoms])
    # drawn turned: each own-axes group transformed in Abaqus and turned onto its local system in Ansys, along the axes CalculiX holds
    groups = held_groups(held_nodes(turned.model, turned.setup)[1])
    own = [group for group in groups if group.axes is not None]
    assert own and all(group.freedoms == (2, 3, 4) for group in own if len(group.nodes) > 1)
    abaqus, ansys = abaqus_file(turned.model, turned.setup, turned.applied), ansys_file(turned.model, turned.setup, turned.applied)
    deck = write_deck(turned.model, turned.setup, turned.applied)
    lines, apdl = abaqus.splitlines(), ansys.splitlines()
    for k, group in enumerate(own):
        at = lines.index(f"*Transform, nset={group.name}, type=R")
        assert [float(v) for v in lines[at + 1].split(",")] == pytest.approx([*group.axes[0], *group.axes[1]], abs=1e-9)  # ten figures
        assert f"*TRANSFORM, NSET={group.name}, TYPE=R" in deck
        local = next(line for line in apdl if line.startswith(f"LOCAL,{FIRST_SYSTEM + len(turned.model.groups) + k},"))
        axes = system_axes(*[float(v) for v in local.split(",")[6:9]])
        assert np.allclose(axes.T, group.axes, atol=1e-9)
        assert apdl[apdl.index(local) + 1:apdl.index(local) + 5] == [f"CMSEL,S,N_{group.name}", "NROTAT,ALL", "ALLSEL,ALL", "CSYS,0"]
    assert "*Node Print, nset=NALL, summary=NO, global=YES" in lines  # Abaqus prints a transformed node's displacement in the global axes



@needs_gmsh
def test_our_own_shell_holds_a_simply_supported_edge_along_the_parts_axes_and_one_along_none_in_its_own(plates):
    """Our own shell (ADR-0182) takes the same holds in the part's axes: the unsymmetric plate deflects as Navier's laminate series and
    its edge slides across itself, and the part flow answers it on our shell. An edge along no axis of the drawing is held in its own
    axes (ADR-0169 amendment 18): the plate drawn turned deflects as drawn flat, and its supports carry the pressure; by default the part
    flow still answers a static part held so on CalculiX's shell (the test above)."""
    from anisotropy_fea.part_shell import SOLVER, solve_on_our_shell

    path, mapped = plates["flat"]
    kpa, angles = 3.0, [0, 90]
    A, B, D = abd_matrices(engine_laminate(angles))
    solved = solve_on_our_shell(path, mapped, setup(["W1"], angles, every_edge(mapped, "simply supported"), pressed(kpa)), element_size_mm=10.0)
    centre = nearest(solved, (SIDE / 2, SIDE / 2, 0))
    x, y, _ = solved.model.mesh.nodes[centre]
    w = solved.displacements[centre][2]
    assert w / navier_clt(A, B, D, SIDE * 1e-3, -kpa * 1e3, x, y) == pytest.approx(1.0, abs=0.005)  # 0.9987 on 10 mm elements
    moved = solved.displacements[nearest(solved, (0.0, SIDE / 2, 0))]
    assert abs(moved[0]) > 1e-3 * abs(w) and abs(moved[1]) < 1e-9 * abs(w) and abs(moved[2]) < 1e-9 * abs(w)
    by_default = solve(path, mapped, setup(["W1"], angles, every_edge(mapped, "simply supported"), pressed(kpa)), element_size_mm=10.0)
    assert by_default.answer["solver"]["name"] == SOLVER and by_default.displacements[centre][2] == pytest.approx(w, rel=1e-9)
    R = turn()
    flat_path, flat_map = plates["flat"]
    turned_path, turned_map = plates["turned"]
    flat = solve_on_our_shell(flat_path, flat_map, setup(["W1"], CROSS_PLY, every_edge(flat_map, "simply supported"), pressed(3.0)),
                              element_size_mm=10.0)
    turned = solve_on_our_shell(turned_path, turned_map, setup(["W1"], CROSS_PLY, every_edge(turned_map, "simply supported"), pressed(3.0),
                                                                zero=tuple(R @ X)), element_size_mm=10.0)
    assert any(hold.axes is not None for hold in held_nodes(turned.model, turned.setup)[1].values())
    w_flat = flat.displacements[nearest(flat, (SIDE / 2, SIDE / 2, 0))] @ side_a_normal(flat_map)
    w_turned = turned.displacements[nearest(turned, R @ np.array([SIDE / 2, SIDE / 2, 0]))] @ side_a_normal(turned_map)
    assert w_turned / w_flat == pytest.approx(1.0, abs=1e-3)
    total = 3.0e3 * (SIDE * 1e-3) ** 2
    assert turned.answer["supports"][0]["force_N"] == pytest.approx(list(total * side_a_normal(turned_map)), abs=1e-6 * total)


@needs_gmsh
def test_a_plate_simply_supported_free_in_plane_drawn_turned_is_answered_by_our_shell_and_carried_by_its_edges(plates):
    """ADR-0169 amendment 18: the plate turned in space, every edge held out of its plane alone and in the turn along it, is answered on
    our shell, its edges carrying the pressure along the wall's normal and the holds that stop it in its plane carrying nothing; CalculiX,
    asked for by name, is refused in words, as its transform of such a node lets the edge take a share of the load in the plane."""
    from anisotropy_fea.part_shell import SOLVER

    R = turn()
    path, mapped = plates["turned"]
    stated = setup(["W1"], CROSS_PLY, every_edge(mapped, "simply supported, free in plane"), pressed(3.0), zero=tuple(R @ X))
    solved = solve(path, mapped, stated, element_size_mm=10.0)
    assert solved.answer["solver"]["name"] == SOLVER
    total = 3.0e3 * (SIDE * 1e-3) ** 2
    assert solved.answer["supports"][0]["force_N"] == pytest.approx(list(total * side_a_normal(mapped)), abs=1e-6 * total)
    assert named(solved.answer, "held as a whole")["passed"]
    with pytest.raises(PartSolveRefused, match="our own shell answers it"):
        solve(path, mapped, stated, element_size_mm=10.0, shell="calculix")
