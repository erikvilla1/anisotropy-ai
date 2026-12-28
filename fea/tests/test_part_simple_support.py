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
from types import SimpleNamespace

import numpy as np
import pytest
from test_part_solve import CROSS_PLY, PLY_MM, SIDE, clamped, engine_laminate, needs_ccx, needs_gmsh, nearest, setup
from test_plate_step import Drawn

from anisotropy_engine.laminate import abd_matrices
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_files import FIRST_SYSTEM, abaqus_file, ansys_file, system_angles, system_axes
from anisotropy_fea import part_solve
from anisotropy_fea.part_standing import part_standing
from anisotropy_fea.part_solve import (
    AXES_CHECK,
    MESH_CHECK,
    PLANE_COLUMNS,
    SCHEMA,
    Applied,
    Hold,
    PartSolveRefused,
    along_free,
    _plane_held_sets,
    applied_forces,
    held_groups,
    held_nodes,
    loads_as_read,
    node_hold,
    put_otherwise,
    runs,
    solve,
    write_deck,
)
from anisotropy_fea.write_abaqus import number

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


# --- loads on an edge held in its own axes (ADR-0169 amendment 24) -------------------------------------------------------------------

LONG, WIDE, PULL_N = 150.0, 100.0, 1000.0  # the plate, mm, and the pull on its supported end


def about_z(degrees: float) -> np.ndarray:
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


TURNS = {"along the axes": np.eye(3), "at 25 degrees": about_z(25), "at 30 degrees": about_z(30), "at 85 degrees": about_z(85), "in space": turn()}


@pytest.fixture(scope="module")
def ends(tmp_path_factory) -> dict[str, tuple]:
    """The plate clamped at one end and simply supported at the other, drawn along the axes and turned (`TURNS`), each with its map."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    drawn, out = Drawn(tmp_path_factory.mktemp("ends")), {}
    for name, R in TURNS.items():
        def build(occ, R=R):
            occ.addRectangle(0, 0, 0, LONG, WIDE)
            if not np.allclose(R, np.eye(3)):
                axis, angle = _axis_angle(R)
                occ.rotate([(2, 1)], 0, 0, 0, *axis, angle)
        path = drawn.write(build, f"{name.replace(' ', '-')}.step")
        out[name] = (path, read_part_map(path))
    return out


def stated_at(ends, name: str, load: str, holds: str = "simply supported") -> tuple:
    """The plate drawn as `name` says: its file, its map and its setup with `load`."""
    (path, mapped), R = ends[name], TURNS[name]

    def edge(*at) -> str:
        return min(mapped["walls"][0]["edges"], key=lambda e: np.linalg.norm(np.asarray(e["centre_mm"]) - R @ np.array(at, float)))["id"]

    end, side = [{"wall": "W1", "edge": edge(LONG, WIDE / 2, 0)}], [{"wall": "W1", "edge": edge(LONG / 2, WIDE, 0)}]
    supports = [{"id": "S1", "on": [{"wall": "W1", "edge": edge(0, WIDE / 2, 0)}], "holds": "clamped"}, {"id": "S2", "on": end, "holds": holds}]
    pushed = "side_a" if side_a_normal(mapped) @ R[:, 2] > 0 else "side_b"
    loads = {"pull": {"is": "edge force", "on": end, "force_N": (R @ [PULL_N, 0, 0]).tolist()},
             "moment": {"is": "edge moment", "on": end, "moment_N_mm": (R @ [0, PULL_N, 0]).tolist()},
             "pull beside": {"is": "edge force", "on": side, "force_N": (R @ [0, PULL_N, 0]).tolist()},
             "pressure": {"is": "pressure", "on": ["W1"], "pressure_kPa": 3.0, "pushes_on": pushed}}[load]
    return path, mapped, setup(["W1"], CROSS_PLY, supports, [{"id": "L1", **loads}], zero=tuple(R[:, 0].tolist()))


def solved_at(ends, name: str, load: str, holds: str = "simply supported", shell: str | None = "calculix"):
    """The plate drawn as `name` says, solved with `load`: its solve, and the function that turns its vectors back."""
    (path, mapped, stated), R = stated_at(ends, name, load, holds), TURNS[name]
    return solve(path, mapped, stated, element_size_mm=10.0, shell=shell, plane=False), lambda v: np.asarray(v, dtype=float) @ R


@needs_gmsh
@needs_ccx
@pytest.mark.parametrize("name", list(TURNS))
def test_a_pull_on_a_simply_supported_edge_reaches_the_clamped_end_whole_however_the_plate_is_drawn(ends, name):
    """By statics the clamped end carries the whole pull and mid-length the pull over the section: the supported end is free across
    itself. Until amendment 24 the load was written along the part's axes at nodes CalculiX reads along their own: of 1,000 N, 52 N
    reached the clamped end of the plate at 85 degrees, the wrong way round, and its strength ratio read 2.7 times too high."""
    solved, back = solved_at(ends, name, "pull", shell=None if name != "along the axes" else "calculix")
    assert solved.answer["solver"]["name"] == "CalculiX"  # the shell that answers such an edge by default
    clamped_end, simple = (back(support["force_N"]) for support in solved.answer["supports"])
    assert clamped_end == pytest.approx([-PULL_N, 0, 0], abs=1e-3 * PULL_N)
    assert simple == pytest.approx([0, 0, 0], abs=1e-3 * PULL_N)
    # the stretch over the middle third: N / (b t) over the engine's laminate modulus along the pull
    thick = len(CROSS_PLY) * PLY_MM * 1e-3
    A, _, _ = abd_matrices(engine_laminate(CROSS_PLY))
    modulus = 1.0 / (np.linalg.inv(A)[0, 0] * thick)
    R = TURNS[name]
    third, two_thirds = (back(solved.displacements)[nearest(solved, R @ [LONG * k, WIDE / 2, 0])] for k in (1 / 3, 2 / 3))
    places = [back(solved.model.mesh.nodes)[nearest(solved, R @ [LONG * k, WIDE / 2, 0])] for k in (1 / 3, 2 / 3)]
    stretch = (two_thirds[0] - third[0]) / (places[1][0] - places[0][0])
    assert stretch * modulus == pytest.approx(PULL_N / (WIDE * 1e-3 * thick), rel=0.01)


@needs_gmsh
@needs_ccx
@pytest.mark.parametrize("load", ["moment", "pull beside", "pressure"])
def test_every_load_at_a_simply_supported_edge_answers_turned_as_drawn_along_the_axes(ends, load):
    flat, _ = solved_at(ends, "along the axes", load)
    most = np.linalg.norm(flat.displacements, axis=1).max()
    size = max(np.abs(support["force_N"]).max() for support in flat.answer["supports"])
    for name in ("at 30 degrees", "in space"):
        turned, back = solved_at(ends, name, load)
        assert np.linalg.norm(turned.displacements, axis=1).max() == pytest.approx(most, rel=5e-3)
        for ours, theirs in zip(turned.answer["supports"], flat.answer["supports"], strict=True):
            assert back(ours["force_N"]) == pytest.approx(theirs["force_N"], abs=5e-3 * size)


def read_back(solved, text: str) -> np.ndarray:
    """The force (N) and couple (N mm) a program applies at every node, (n, 6) along the part's axes, from the file's own lines: each
    node's loads along the axes the file's own transform (or Ansys's local system) gives it."""
    lines, loads = text.splitlines(), np.zeros((solved.model.mesh.nodes.shape[0], 6))
    sets, axes, reading, name = {}, {}, None, None
    systems, chosen, active = {}, None, None
    labels = ("FX", "FY", "FZ", "MX", "MY", "MZ")
    for k, line in enumerate(lines):
        upper = line.upper().replace(" ", "")
        if upper.startswith("**") or upper.startswith("!"):
            continue
        if upper.startswith("*"):
            reading = "load" if upper.startswith("*CLOAD") else "set" if upper.startswith("*NSET") else None
            if reading == "set":
                name = upper.split("NSET=")[1].split(",")[0]
                sets[name] = []
            if upper.startswith("*TRANSFORM"):
                x, y = np.array([float(v) for v in lines[k + 1].split(",")]).reshape(2, 3)
                axes[upper.split("NSET=")[1].split(",")[0]] = np.array([x, y, np.cross(x, y)])
        elif upper.startswith("LOCAL,"):
            active = int(upper.split(",")[1])
            systems[active] = system_axes(*[float(v) for v in upper.split(",")[6:9]]).T
        elif upper.startswith("CMSEL,S,N_"):
            chosen = upper.split("N_", 1)[1]
        elif upper == "NROTAT,ALL":
            axes[chosen] = systems[active]
        elif upper.startswith("F,") and upper.split(",")[2] in labels:
            _, node, label, value = upper.split(",")
            loads[int(node) - 1, labels.index(label)] += float(value)
        elif reading == "load":
            node, freedom, value = line.split(",")
            loads[int(node) - 1, int(freedom) - 1] += float(value)
        elif reading == "set":
            sets[name] += [int(v) - 1 for v in line.split(",") if v.strip()]
    for group in held_groups(held_nodes(solved.model, solved.setup)[1]):
        if group.name in axes:
            nodes = sets.get(group.name) or group.nodes.tolist()  # Ansys lists a component in a fixed-width block, not read here
            assert nodes == group.nodes.tolist()
            loads[nodes, :3], loads[nodes, 3:] = loads[nodes, :3] @ axes[group.name], loads[nodes, 3:] @ axes[group.name]
    return loads


@needs_gmsh
@needs_ccx
@pytest.mark.parametrize("load", ["pull", "moment", "pull beside", "pressure"])
def test_each_file_puts_the_stated_load_on_every_node_along_the_axes_the_file_gives_it(ends, load):
    for name in ("along the axes", "at 25 degrees", "at 30 degrees", "in space"):
        solved, _ = solved_at(ends, name, load)
        applied = solved.applied
        couples = np.zeros_like(applied.nodal) if applied.couples is None else applied.couples
        stated = np.hstack([applied.nodal, couples * 1e3])
        for text in (write_deck(solved.model, solved.setup, applied, plane=False), abaqus_file(solved.model, solved.setup, applied),
                     ansys_file(solved.model, solved.setup, applied)):
            assert ("TRANSFORM" in text.upper() or "NROTAT,ALL" in text) == (name != "along the axes")
            assert read_back(solved, text) == pytest.approx(stated, abs=1e-6 * np.abs(stated).max())


@needs_gmsh
def test_the_files_of_a_part_our_shell_answers_carry_the_load_along_the_nodes_own_axes_too(ends):
    """An edge free in its plane goes to our shell (amendment 18), which takes loads along the part's axes; its files' nodes are turned
    all the same."""
    solved, back = solved_at(ends, "at 30 degrees", "pull", holds="simply supported, free in plane", shell=None)
    assert solved.answer["solver"]["name"] != "CalculiX"
    assert back(solved.answer["supports"][0]["force_N"]) == pytest.approx([-PULL_N, 0, 0], abs=1e-3 * PULL_N)
    applied = applied_forces(solved.model, solved.setup)
    for text in (abaqus_file(solved.model, solved.setup, applied), ansys_file(solved.model, solved.setup, applied)):
        assert read_back(solved, text)[:, :3] == pytest.approx(applied.nodal, abs=1e-6 * np.abs(applied.nodal).max())


def test_loads_as_read_leaves_the_loads_given_and_every_node_held_in_the_parts_axes_alone():
    R = turn()
    applied = Applied(np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]), {}, couples=np.array([[0.0, 0.0, 7.0], [0.0, 8.0, 0.0]]))
    in_part = held_groups({0: Hold((1, 2, 3)), 1: Hold((3,))})
    nodal, couples = loads_as_read(applied, in_part)
    assert nodal is applied.nodal and couples is applied.couples
    nodal, couples = loads_as_read(applied, held_groups({0: Hold((1, 2, 3)), 1: Hold((2, 3, 4), R)}))
    assert nodal[0].tolist() == [1.0, 2.0, 3.0] and couples[0].tolist() == [0.0, 0.0, 7.0]
    assert nodal[1] @ R == pytest.approx([4.0, 5.0, 6.0]) and couples[1] @ R == pytest.approx([0.0, 8.0, 0.0])
    assert applied.nodal[1].tolist() == [4.0, 5.0, 6.0] and applied.couples[1].tolist() == [0.0, 8.0, 0.0]
    # a load along one of the node's axes is written along it alone, with no line of roundoff beside it
    along, _ = loads_as_read(Applied(np.array([R[1] * 10.0]), {}), held_groups({0: Hold((2, 3, 4), R)}))
    assert np.count_nonzero(along) == 1 and along[0, 1] == pytest.approx(10.0)


def test_the_ansys_files_angles_give_each_edges_own_axes_back_at_every_angle_of_the_drawing():
    """An edge of a plate in the xy plane has its second or third axis along z, where two of `LOCAL`'s three turns are about one axis: a
    rounding step off z wrote the first turn as none, and the nodes turned onto the part's x axis whatever the edge's angle."""
    for half in range(1, 360):
        t = np.array([math.cos(math.radians(half / 2)), math.sin(math.radians(half / 2)), 0.0])
        for hold in (node_hold([Z, t], [np.cross(t, Z)]), node_hold([Z], [np.cross(t, Z)])):
            if hold.axes is None:
                continue
            for lean in (0.0, 1e-16, 1e-12, 1e-9, 1e-8, 1e-7, 1e-5):  # turned off z by a rounding step, and by more than one
                tilt = np.array([[1, 0, 0], [0, math.cos(lean), -math.sin(lean)], [0, math.sin(lean), math.cos(lean)]])
                x, _, z = hold.axes @ tilt.T
                for short in (1.0, 1 - 2 ** -53, 1 - 2 ** -52):  # and a unit vector a rounding step short of one
                    written = [float(number(v)) for v in system_angles(x * short, z)]
                    stated = np.column_stack([x, np.cross(z, x), z])
                    assert np.abs(system_axes(*written) - stated).max() < 1e-7, (half / 2, lean, short)


@needs_gmsh
@needs_ccx
@pytest.mark.parametrize("name, load", [("at 30 degrees", "pull"), ("at 85 degrees", "pull"), ("at 30 degrees", "pull beside"), ("in space", "pressure")])
def test_a_load_that_acts_otherwise_than_stated_at_a_held_node_fails_the_balance(ends, name, load, monkeypatch):
    """ADR-0169 amendment 25: a support's reaction is what its elements need less the stated load, so a load lost at a held node was
    counted as a reaction along a direction the support leaves free, and the sums balanced: with the loads as they were written before
    amendment 24, 1,000 N of which 52 N reached the clamped end was marked trusted."""
    right, _ = solved_at(ends, name, load)
    assert named(right.answer, "equilibrium")["passed"] and "stated" not in named(right.answer, "equilibrium")["says"]
    monkeypatch.setattr(part_solve, "loads_as_read", lambda applied, groups: (applied.nodal, applied.couples))
    wrong, _ = solved_at(ends, name, load)
    found = named(wrong.answer, "equilibrium")
    assert not found["passed"] and "a load did not reach the part as stated, and this answer does not stand" in found["says"]
    _, mapped, stated = stated_at(ends, name, load)
    stands = part_standing(wrong.answer, mapped, stated)
    assert stands["trusted"] is False and next(c for c in stands["checks"] if c["name"] == "balance")["verdict"] == "fail"


@needs_gmsh
@needs_ccx
def test_a_couple_that_reaches_the_part_short_at_a_held_node_fails_the_moment_balance(ends, monkeypatch):
    """ADR-0169 amendment 25: an edge moment is checked as an edge force is, about the turning its edge is free in."""
    right, _ = solved_at(ends, "at 30 degrees", "moment")
    assert named(right.answer, "moment equilibrium")["passed"]
    written = part_solve.loads_as_read
    monkeypatch.setattr(part_solve, "loads_as_read", lambda applied, groups: (written(applied, groups)[0], 0.99 * written(applied, groups)[1]))
    short, _ = solved_at(ends, "at 30 degrees", "moment")
    found = named(short.answer, "moment equilibrium")
    assert not found["passed"] and "a load did not reach the part as stated" in found["says"]


@needs_gmsh
@needs_ccx
def test_the_couple_a_support_puts_on_the_node_where_two_walls_meet_is_no_load_gone_astray(tmp_path):
    """ADR-0169 amendment 25: an angle section of 6 mm walls, clamped at one end and simply supported at the other, cut on a slant,
    pressed on one wall. At the node both walls share CalculiX reads the turnings along the part's axes, not the node's own, so the support
    puts a couple about the one direction left free: 5e-4 of the moments added up, where no load put a couple on and none is lost."""
    long, slant, wide, high = 120.0, 12.0, 50.0, 40.0

    def build(occ):
        at = [occ.addPoint(*p) for p in ((0, 0, 0), (0, wide, 0), (0, 0, high), (long, 0, 0), (long - slant, wide, 0), (long - slant, 0, high))]
        floor, web = ([(2, occ.addPlaneSurface([occ.addCurveLoop([occ.addLine(at[i], at[j]) for i, j in loop])]))]
                      for loop in (((0, 3), (3, 4), (4, 1), (1, 0)), ((0, 3), (3, 5), (5, 2), (2, 0))))
        occ.fragment(floor, web)

    path = Drawn(tmp_path).write(build, "angle.step")
    mapped = read_part_map(path)
    floor, web = sorted(mapped["walls"], key=lambda wall: -abs(wall["normal"][2]))

    def edge(wall: dict, *at) -> dict:
        return {"wall": wall["id"], "edge": min(wall["edges"], key=lambda e: np.linalg.norm(np.asarray(e["centre_mm"]) - at))["id"]}

    far = long - slant / 2
    supports = [{"id": "S1", "on": [edge(floor, 0, wide / 2, 0), edge(web, 0, 0, high / 2)], "holds": "clamped"},
                {"id": "S2", "on": [edge(floor, far, wide / 2, 0), edge(web, far, 0, high / 2)], "holds": "simply supported"}]
    stated = setup([floor["id"], web["id"]], [0, 90, 90, 0] * 12, supports,
                   [{"id": "L1", "is": "pressure", "on": [floor["id"]], "pressure_kPa": 20.0, "pushes_on": "side_a"}])
    solved = solve(path, mapped, stated, element_size_mm=10.0, shell="calculix", plane=False)
    assert any(hold.freedoms == (1, 2, 3, 4, 5) and hold.axes is not None for hold in held_nodes(solved.model, solved.setup)[1].values())
    assert named(solved.answer, "equilibrium")["passed"] and named(solved.answer, "moment equilibrium")["passed"]


def test_only_what_a_hold_leaves_free_counts_as_astray_and_the_loads_put_on_are_held_to_the_loads_stated():
    R = turn()
    simple = Hold((2, 3, 4), R)  # the first of its axes free, and the turns about the second and third
    assert along_free(simple, R[0] * 3.0 + R[1] * 40.0) == pytest.approx(3.0)
    assert along_free(simple, R[0] * 50.0 + R[1] * 3.0 + R[2] * 4.0, turns=True) == pytest.approx(5.0)
    assert along_free(Hold((1, 2, 3)), np.array([1.0, 2.0, 3.0])) == 0.0
    assert along_free(Hold((3,)), np.array([3.0, 4.0, 9.0])) == pytest.approx(5.0)
    force = SimpleNamespace(id="L1", kind="edge force", force_N=np.array([10.0, 0.0, 0.0]))
    press = SimpleNamespace(id="L2", kind="pressure")
    stated = SimpleNamespace(loads=[force, press])
    put = {"L1": force.force_N, "L2": np.array([0.0, 0.0, 5.0])}
    assert put_otherwise(stated, np.array([[4.0, 0.0, 5.0], [6.0, 0.0, 0.0]]), put) == pytest.approx(0.0)
    assert put_otherwise(stated, np.array([[4.0, 0.0, 5.0], [5.0, 0.0, 0.0]]), put) == pytest.approx(1.0)
    assert put_otherwise(SimpleNamespace(loads=[]), np.zeros((2, 3)), {}) == 0.0
