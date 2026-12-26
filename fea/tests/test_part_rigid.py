"""A part its supports leave free to move as a whole in a way no load pushes it is held at the fewest points (ADR-0169 amendment 10).

The proof is a made-up panel, 300 mm by 150 mm of a symmetric cross-ply, under a pressure. Simply supported on its two long edges and
free on the short ones, nothing stops it sliding across those edges in its plane; held at one point along that slide, it deflects as
the same panel held in its plane along a whole short edge as well does, to the solver's own rounding, since a symmetric laminate bends
without stretching: the hold carries nothing. Resting on rollers along both long edges (held out of the plane alone) it is free three ways in its plane, is
held at three points, and deflects the same again. A pull across the edges does work in the slide, and such a panel is still refused as
moving without bound; a part's natural modes keep their supports as stated."""

from __future__ import annotations

import numpy as np
import pytest
from test_part_solve import CROSS_PLY, needs_gmsh, setup
from test_plate_step import Drawn

from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_rigid import (
    ANALYSES,
    BUCKLE_SAYS,
    CARRIED,
    NO_WORK,
    SWINGS_SAYS,
    UNSURE_SAYS,
    carried_whole,
    free_motions,
    held_rows,
    rigid_holds,
    scale,
    turned_by_forces,
    turned_by_moves,
)
from anisotropy_fea.part_solve import Hold, PartSolveRefused, build_model, held_nodes, read_setup, solve

LONG, SHORT = 300.0, 150.0
KPA = 2.0


@pytest.fixture(scope="module")
def panel(tmp_path_factory) -> tuple:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("panel")).write(lambda occ: occ.addRectangle(0, 0, 0, LONG, SHORT), "panel.step")
    return path, read_part_map(path)


def long_edges(mapped: dict) -> list[str]:
    """The edges along x, at y = 0 and y = SHORT."""
    edges = mapped["walls"][0]["edges"]
    return [e["id"] for e in sorted(edges, key=lambda e: e["centre_mm"][1]) if abs(e["centre_mm"][1] % SHORT) < 1e-6
            and abs(e["centre_mm"][0] - LONG / 2) < 1e-6]


def held(edge: str, holds: str, ident: str, **more) -> dict:
    return {"id": ident, "on": [{"wall": "W1", "edge": edge}], "holds": holds, **more}


def pressed(**more) -> list[dict]:
    return [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": KPA, "pushes_on": "side_a", **more}]


def in_plane(mapped: dict, low: str, high: str) -> dict:
    """A support that holds a short edge in the panel's plane alone: the reference that stops every motion in the plane."""
    short = next(e["id"] for e in mapped["walls"][0]["edges"] if e["id"] not in (low, high))
    return held(short, "held", "S9", freedoms=["x", "y"])


def whole_check(answer: dict) -> dict | None:
    found = [c for c in answer["checks"] if c["name"] == "held as a whole"]
    return found[0] if found else None


@needs_gmsh
def test_a_panel_simply_supported_on_its_two_long_edges_is_held_at_one_point_across_them_and_bends_as_one_pinned_edge_lets_it(panel):
    path, mapped = panel
    low, high = long_edges(mapped)
    resting = solve(path, mapped, setup(["W1"], CROSS_PLY, [held(low, "simply supported", "S1"), held(high, "simply supported", "S2")],
                                        pressed()), element_size_mm=10.0)
    check = whole_check(resting.answer)
    assert check is not None and check["passed"] and [h["along"] for h in check["holds"]] == ["y"], check
    assert "free to move as a whole in one way no load pushes it" in check["says"] and "carries no force" in check["says"]
    held_too = solve(path, mapped, setup(["W1"], CROSS_PLY, [held(low, "simply supported", "S1"), held(high, "simply supported", "S2"),
                                                             in_plane(mapped, low, high)], pressed()), element_size_mm=10.0)
    assert whole_check(held_too.answer) is None
    w_resting, w_held = resting.displacements[:, 2], held_too.displacements[:, 2]
    assert np.abs(w_resting).max() > 0 and np.abs(w_resting - w_held).max() <= 1e-9 * np.abs(w_held).max()
    # the hold carries nothing: the supports stated take the whole load, as the checks of the answer's balance say
    assert all(c["passed"] for c in resting.answer["checks"]), resting.answer["checks"]
    total = KPA * 1e3 * LONG * SHORT * 1e-6
    taken = sum(np.asarray(s["force_N"], dtype=float) for s in resting.answer["supports"])
    assert np.linalg.norm(taken) == pytest.approx(total, rel=1e-6) and abs(taken[1]) <= 1e-6 * total


@needs_gmsh
def test_a_panel_on_rollers_along_both_long_edges_is_held_at_three_points_in_its_plane_and_bends_the_same(panel):
    path, mapped = panel
    low, high = long_edges(mapped)
    rollers = [held(low, "held", "S1", freedoms=["z"]), held(high, "held", "S2", freedoms=["z"])]
    resting = solve(path, mapped, setup(["W1"], CROSS_PLY, rollers, pressed()), element_size_mm=10.0)
    check = whole_check(resting.answer)
    assert check is not None and len(check["holds"]) == 3 and {h["along"] for h in check["holds"]} == {"x", "y"}, check
    held_too = solve(path, mapped, setup(["W1"], CROSS_PLY, [*rollers, in_plane(mapped, low, high)], pressed()), element_size_mm=10.0)
    w_resting, w_held = resting.displacements[:, 2], held_too.displacements[:, 2]
    assert np.abs(w_resting - w_held).max() <= 1e-9 * np.abs(w_held).max()


@needs_gmsh
def test_a_pull_across_the_edges_does_work_in_the_slide_so_the_panel_is_still_refused(panel):
    path, mapped = panel
    low, high = long_edges(mapped)
    supports = [held(low, "simply supported", "S1"), held(high, "simply supported", "S2")]
    ends = [e["id"] for e in mapped["walls"][0]["edges"] if e["id"] not in (low, high)]
    pull = [{"id": "L2", "is": "edge force", "on": [{"wall": "W1", "edge": ends[0]}], "force_N": [0.0, 100.0, 0.0]}]
    with pytest.raises(PartSolveRefused, match="moves without bound"):
        solve(path, mapped, setup(["W1"], CROSS_PLY, supports, pressed() + pull), element_size_mm=10.0)


def test_the_free_motions_of_many_held_rows_are_those_the_whole_decomposition_gives_to_the_last_bit():
    """`free_motions` forms only the six right vectors once six rows or more are held: the basis is the one the whole decomposition,
    with its square of left vectors as large as the rows, gives, bit for bit, whether the rows stop every motion or leave some."""
    rng = np.random.default_rng(7)
    for count, leaves in ((1, 5), (3, 3), (5, 1), (6, 0), (6, 3), (7, 3), (400, 0), (400, 3), (3000, 1)):
        rows = rng.standard_normal((count, 6))
        if leaves and count >= 6:
            rows[:, 6 - leaves:] = rows[:, :leaves]  # the last columns repeat the first: that many motions are left free
        _, values, vt = np.linalg.svd(rows)
        whole = vt[int((values > 1e-9 * values[0]).sum()):].T
        free = free_motions(rows)
        assert free.shape == (6, leaves) and free.tobytes() == whole.tobytes(), (count, leaves)
    assert free_motions(np.zeros((0, 6))).tolist() == np.eye(6).tolist()


@needs_gmsh
def test_the_holds_stop_exactly_the_free_motions_and_only_where_no_load_works_in_them(panel):
    """Without a solve: the slide across the edges is the one free motion; held at the point chosen, none is left; a part's natural
    modes keep their supports as stated; a sine pressure, which does no work in the slide either, is held the same."""
    path, mapped = panel
    low, high = long_edges(mapped)
    stated = read_setup(mapped, setup(["W1"], CROSS_PLY, [held(low, "simply supported", "S1"), held(high, "simply supported", "S2")],
                                      pressed()))
    model = build_model(path, mapped, stated, 10.0)
    _, holds = held_nodes(model, stated, whole=False)
    nodes = model.mesh.nodes
    centre, size = scale(nodes[np.unique(model.mesh.elements[:, :4])])
    free = free_motions(held_rows(nodes, holds, centre, size))
    assert free.shape[1] == 1 and abs(abs(free[1, 0]) - 1.0) < 1e-9  # the slide along y
    [added] = rigid_holds(model, stated, holds)
    assert added.axis == 1 and added.node in holds  # held along y at a node of a support's edge
    _, whole = held_nodes(model, stated)
    assert free_motions(held_rows(nodes, whole, centre, size)).shape[1] == 0
    assert whole[added.node] == Hold(tuple(sorted(set(holds[added.node].freedoms) | {2})))
    assert "frequencies" not in ANALYSES and NO_WORK < 1e-3
    modes = read_setup(mapped, setup(["W1"], CROSS_PLY, [held(low, "simply supported", "S1"), held(high, "simply supported", "S2")], [],
                                     analysis="frequencies"))
    assert rigid_holds(model, modes, holds) == []
    sine = read_setup(mapped, setup(["W1"], CROSS_PLY, [held(low, "simply supported", "S1"), held(high, "simply supported", "S2")],
                                    pressed(distribution="sine")))
    assert [a.axis for a in rigid_holds(model, sine, holds)] == [1]


def test_a_part_that_can_follow_its_supports_moves_as_a_whole_is_told_from_one_the_moves_strain():
    """Without a mesh (ADR-0169 amendment 20): four corners of a made-up sheet, 0.4 m by 0.1 m, each held along x. One end moved
    and the other kept strains it; both ends moved alike carry it along; so does a move that is a turn in its plane, each corner
    moved along x by its height times the turn; moved at one end and held nowhere else, it goes with that end; with nothing moved
    there is no move to follow."""
    nodes = np.array([[0.0, 0.0, 0.0], [0.0, 0.1, 0.0], [0.4, 0.0, 0.0], [0.4, 0.1, 0.0]])
    centre, size = scale(nodes)
    along_x = {k: Hold((1,)) for k in range(4)}
    pull = np.array([0.003, 0.0, 0.0])
    assert not carried_whole(nodes, along_x, {2: pull, 3: pull}, centre, size)
    assert carried_whole(nodes, along_x, dict.fromkeys(range(4), pull), centre, size)
    turn = 0.02  # radians about z: a point at height y moves along x by -turn * y
    turned = {k: np.array([-turn * nodes[k, 1], 0.0, 0.0]) for k in range(4)}
    assert carried_whole(nodes, along_x, turned, centre, size)
    bent = turned | {3: turned[3] * 1.01}  # one corner a hundredth further: no motion of the whole sheet does that
    assert not carried_whole(nodes, along_x, bent, centre, size) and CARRIED < 1e-6
    assert carried_whole(nodes, {2: Hold((1,)), 3: Hold((1,))}, {2: pull, 3: pull}, centre, size)
    assert not carried_whole(nodes, along_x, {}, centre, size)
    clamped = {k: Hold((1, 2, 3, 4, 5, 6)) for k in range(4)}  # held every way and moved alike: still carried, and so no pull
    assert carried_whole(nodes, clamped, dict.fromkeys(range(4), pull), centre, size)
    assert not carried_whole(nodes, clamped, {2: pull, 3: pull}, centre, size)


def turned(nodes: np.ndarray, holds: dict, moves: dict, buckling: bool = False) -> str | None:
    centre, size = scale(nodes)
    return turned_by_moves(nodes, holds, moves, free_motions(held_rows(nodes, holds, centre, size)), centre, size, buckling=buckling)


def test_a_free_turn_the_moves_push_the_part_into_is_told_from_one_a_pull_holds_and_one_that_changes_nothing():
    """Without a mesh (ADR-0169 amendment 21). A made-up sheet, 0.4 m by 0.1 m, its four corners held along x, is free to turn
    about its width: the turn brings its ends nearer. Pulled, that would stretch it more, and it stays; pushed, the turn relieves
    the squeeze and it swings away, whichever end is moved and by however little; a buckling factor is found for neither. Held out
    of its plane on three lines and bent by the middle one's move, or held along its axis on two rings of a tube, the free turns
    change nothing at the held freedoms, and nothing is refused. With one long edge held across the pull as well, a turn about the
    length and one about the width together shear the sheet in its plane, which is not the moves' own strain: not known."""
    nodes = np.array([[0.0, 0.0, 0.0], [0.0, 0.1, 0.0], [0.4, 0.0, 0.0], [0.4, 0.1, 0.0]])
    along_x = {k: Hold((1,)) for k in range(4)}
    for move in (0.003, 3e-9):
        out, back = np.array([move, 0.0, 0.0]), np.array([-move, 0.0, 0.0])
        assert turned(nodes, along_x, {2: out, 3: out}) is None
        assert turned(nodes, along_x, {0: back, 1: back}) is None  # the other end moved away: a pull all the same
        assert turned(nodes, along_x, {0: back, 1: back, 2: out, 3: out}) is None
        assert turned(nodes, along_x, {2: back, 3: back}) == SWINGS_SAYS
        assert turned(nodes, along_x, {0: out, 1: out}) == SWINGS_SAYS
        assert turned(nodes, along_x, {2: out, 3: out}, buckling=True) == BUCKLE_SAYS
        assert turned(nodes, along_x, {2: back, 3: back}, buckling=True) == BUCKLE_SAYS
    lifted = nodes + np.array([0.0, 0.0, 0.07])  # the same sheet anywhere in space, and turned a quarter about z
    assert turned(lifted, along_x, {2: back, 3: back}) == SWINGS_SAYS
    quarter = nodes[:, [1, 0, 2]] * np.array([-1.0, 1.0, 1.0])
    along_y = {k: Hold((2,)) for k in range(4)}
    assert turned(quarter, along_y, {2: np.array([0.0, 0.003, 0.0]), 3: np.array([0.0, 0.003, 0.0])}) is None
    assert turned(quarter, along_y, {2: np.array([0.0, -0.003, 0.0]), 3: np.array([0.0, -0.003, 0.0])}) == SWINGS_SAYS
    bent = np.array([[x, y, 0.0] for x in (0.0, 0.2, 0.4) for y in (0.0, 0.1)])  # three lines held out of the plane
    down = np.array([0.0, 0.0, -0.002])
    across = {k: Hold((3,)) for k in range(6)}
    assert turned(bent, across, {2: down, 3: down}) is None and turned(bent, across, {2: down, 3: down}, buckling=True) is None
    ring = np.array([[x, 0.05 * np.cos(a), 0.05 * np.sin(a)] for x in (0.0, 0.4) for a in np.linspace(0.0, 2 * np.pi, 8, endpoint=False)])
    rings = {k: Hold((1,)) for k in range(16)}
    squeeze = {k: np.array([-0.001, 0.0, 0.0]) for k in range(8, 16)}
    assert turned(ring, rings, squeeze) is None and turned(ring, rings, squeeze, buckling=True) is None
    edge = along_x | {0: Hold((1, 2)), 2: Hold((1, 2))}  # the long edge y = 0 held across the pull too
    out = np.array([0.003, 0.0, 0.0])
    assert turned(nodes, edge, {2: out, 3: out}) == UNSURE_SAYS


def test_the_supports_forces_tell_whether_a_free_turn_releases_energy():
    """Without a mesh (ADR-0169 amendment 22): the same made-up sheet with forces on its four corners that balance one another.
    Pulled along x, a turn about its width costs energy and one about its length neither costs nor releases; pushed, the turn
    about its width releases energy. Free to turn about its length alone, it stays either way. Pulled along x with a couple of
    forces along y on one long edge, balanced by the ends' own, a turn about the length and a little of one about the width
    releases energy, though each alone does not; and forces of a millionth of that couple do not count."""
    nodes = np.array([[0.0, 0.0, 0.0], [0.0, 0.1, 0.0], [0.4, 0.0, 0.0], [0.4, 0.1, 0.0]])
    arms = nodes - nodes.mean(axis=0)
    pull = np.array([[-50.0, 0.0, 0.0], [-50.0, 0.0, 0.0], [50.0, 0.0, 0.0], [50.0, 0.0, 0.0]])
    about_width, about_length = np.eye(6)[:, [4]], np.eye(6)[:, [3]]
    both = np.eye(6)[:, [3, 4]]
    assert not turned_by_forces(arms, pull, both) and not turned_by_forces(arms, pull, np.eye(6))
    assert turned_by_forces(arms, -pull, about_width) and turned_by_forces(arms, -pull, both)
    assert not turned_by_forces(arms, -pull, about_length) and not turned_by_forces(arms, -pull, np.eye(6)[:, :3])
    assert not turned_by_forces(arms + 7.0, pull, both) and turned_by_forces(arms + 7.0, -pull, both)  # about any point
    couple = np.array([[32.0, 16.0, 0.0], [-32.0, 0.0, 0.0], [32.0, -16.0, 0.0], [-32.0, 0.0, 0.0]])  # balanced in force and moment
    assert np.allclose(couple.sum(axis=0), 0.0) and np.allclose(np.cross(arms, couple).sum(axis=0), 0.0)
    assert not turned_by_forces(arms, pull + couple, about_width) and not turned_by_forces(arms, pull + couple, about_length)
    assert turned_by_forces(arms, pull + couple, both)
    assert not turned_by_forces(arms, pull + 1e-6 * couple, both) and NO_WORK >= 1e-6
    assert not turned_by_forces(arms, np.zeros((4, 3)), both)
    slide = np.array([[0.0], [0.0], [1.0], [0.0], [3e-16], [0.0]])  # free only to slide: its turning half is rounding, not a turn
    assert not turned_by_forces(arms, -pull, slide)
    along_x = {k: Hold((1,)) for k in range(4)}
    back = np.array([-0.003, 0.0, 0.0])
    centre, size = scale(nodes)
    for buckling in (False, True):
        assert turned_by_moves(nodes, along_x, {2: back, 3: back}, slide, centre, size, buckling=buckling) is None

