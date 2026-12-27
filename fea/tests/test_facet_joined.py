"""A part cut at a symmetry plane, joined to its mirror image and followed to failure whole (ADR-0205 amendment 10). Made-up cases."""

import numpy as np
import pytest

from anisotropy_engine.lamina import Strengths
from anisotropy_fea.facet_joined import Cut, cut_of, join, merged
from anisotropy_fea.facet_shell import FacetShell, Glued, Tie, solve_facet
from anisotropy_fea.facet_softening import Energies, soften_to_failure
from anisotropy_fea.mesh import KernelError
from anisotropy_fea.part_damage import follow_joined
from test_facet_damage import CARBON, laminate, plies_of

R, W, L = 5e-3, 20e-3, 30e-3
MOVE = 1e-4


def quarter(around: int) -> tuple[np.ndarray, np.ndarray]:
    """A quarter of a sheet with a hole, its rings of elements about square: the hole's middle at the origin."""
    turn = np.pi / 2 / around
    rings = int(round(np.log(W / R) / turn))
    out = (np.exp(np.linspace(0, np.log(W / R), rings + 1)) - 1) / (W / R - 1)
    angle = np.linspace(0, np.pi / 2, around + 1)
    edge = np.array([[L, L * np.tan(a)] if np.tan(a) <= W / L else [W / np.tan(a), W] for a in angle])
    edge[np.argmin(np.abs(angle - np.arctan2(W, L)))] = [L, W]
    hole = R * np.column_stack([np.cos(angle), np.sin(angle)])
    hole[0], hole[-1], edge[0], edge[-1] = [R, 0], [0, R], [L, 0], [0, W]
    nodes = (hole[:, None] * (1 - out)[None, :, None] + edge[:, None] * out[None, :, None]).reshape(-1, 2)
    at = np.arange(len(nodes)).reshape(around + 1, rings + 1)
    return nodes, np.stack([at[:-1, :-1], at[:-1, 1:], at[1:, 1:], at[1:, :-1]], -1).reshape(-1, 4)


def doubled(nodes: np.ndarray, elements: np.ndarray, axis: int) -> tuple[np.ndarray, np.ndarray]:
    """The mesh with its mirror image, put together by the places of its nodes and nothing of `facet_joined`'s."""
    image = nodes.copy()
    image[:, axis] *= -1
    both = np.vstack([nodes, image])
    _, first, same = np.unique(np.round(both, 9), axis=0, return_index=True, return_inverse=True)
    return both[first], same.ravel()[np.vstack([elements, elements[:, ::-1] + len(nodes)])]


def sheet(nodes, elements, stack):
    return FacetShell(nodes=np.column_stack([nodes, np.zeros(len(nodes))]), elements=elements, section_of=np.zeros(len(elements), dtype=int),
                      sections=(laminate(stack),), reference=np.array([1.0, 0.0, 0.0]))


def largest_force(found, width: float, move: float) -> float:
    return max(found.pull) / move / width


@pytest.mark.parametrize("cut", ["both", "the break", "the pull"])
def test_a_sheet_cut_through_its_hole_breaks_at_the_force_of_the_same_mesh_modelled_whole(cut):
    """The break runs from the hole across the pull: along the cut at x = 0, and across the one at y = 0. Whichever is cut, the part
    joined to its mirror image carries what the whole mesh does, put together apart from it."""
    strong = CARBON.model_copy(update={"E1": 70e9, "E2": 70e9, "nu12": 0.3, "G12": 70e9 / 2.6,
                                       "strengths": Strengths(F1t=1e9, F1c=1e13, F2t=1e13, F2c=1e13, F6=1e13)})
    stack = plies_of([0], lamina=strong)
    tough = R * 1e9**2 / 70e9
    energies = [[Energies(fibre_tension=tough, fibre_compression=tough, matrix_mode_one=1e9, matrix_mode_two=1e9)]]
    part = quarter(12)
    whole = doubled(*doubled(*part, 0), 1)
    if cut == "the break":
        part = doubled(*part, 1)
    elif cut == "the pull":
        part = doubled(*part, 0)

    def held_of(nodes):
        held = {(k, dof): 0.0 for k in range(len(nodes)) for dof in (2, 3, 4, 5)}
        for sign in (1, -1):
            held.update({(int(k), 0): sign * MOVE for k in np.flatnonzero(np.isclose(nodes[:, 0], sign * L))})
        return held

    nodes, elements = whole
    held = held_of(nodes)
    held[(int(np.flatnonzero(np.isclose(nodes[:, 0], L) & np.isclose(nodes[:, 1], 0))[0]), 1)] = 0.0
    theirs = soften_to_failure(sheet(nodes, elements, stack), [stack], energies, held)

    nodes, elements = part
    shell = sheet(nodes, elements, stack)
    bare = held_of(nodes)
    held, cuts = dict(bare), []
    for axis in (0, 1) if cut == "both" else (0,) if cut == "the break" else (1,):
        on = np.flatnonzero(np.isclose(nodes[:, axis], 0))
        cuts.append(cut_of(shell.nodes, on, axis, f"S{axis + 1}"))
        held.update({(int(k), axis): 0.0 for k in on})
    as_one = {}
    if cut == "the break":  # free to move along the plane as one: held at a point, which nothing pushes
        as_one = {(int(np.flatnonzero(np.isclose(nodes[:, 0], L) & np.isclose(nodes[:, 1], 0))[0]), 1): 0.0}
    ours = follow_joined(shell, [stack], energies, held | as_one, None, merged(shell.nodes, cuts), bare, as_one=as_one)
    # both ends move in the whole and in the half cut along the pull, and one in the others: the force is the pull's work over the moves
    ends, width = (2 if cut == "the pull" else 1), (2 * W if cut == "the break" else W)
    assert ours.stopped == theirs.stopped == "gave way"
    assert largest_force(ours, width, ends * MOVE) == pytest.approx(largest_force(theirs, 2 * W, 2 * MOVE), rel=0.01)
    assert ours.damage.shape[0] == len(elements) and len(ours.reactions[0]) == len(nodes)
    # the forces read at the moved end are the pull's own, and the cuts' nodes take nothing across themselves
    top = int(np.argmax(ours.pull))
    end = np.flatnonzero(np.isclose(nodes[:, 0], L))
    assert ours.reactions[top][end, 0].sum() == pytest.approx(ours.pull[top] / (ends * MOVE), rel=1e-6)
    # charged on the part alone the break on the cut takes its energy twice, and the force reads high: the fault this mends
    if cut == "both":
        alone = soften_to_failure(shell, [stack], energies, held)
        assert largest_force(alone, W, MOVE) > 1.02 * largest_force(theirs, 2 * W, 2 * MOVE)


def boxed(count: int = 4):
    """A flat wall 40 by 30 mm cut at x = 0, with a second wall 3 mm above half of it, bonded on; as many elements each way."""
    x, y = np.linspace(0, 40e-3, count + 1), np.linspace(0, 30e-3, count + 1)
    low = np.array([[a, b, 0.0] for b in y for a in x])
    at = np.arange(low.shape[0]).reshape(count + 1, count + 1)
    quads = np.stack([at[:-1, :-1], at[:-1, 1:], at[1:, 1:], at[1:, :-1]], -1).reshape(-1, 4)
    high = low * [0.5, 1.0, 0.0] + [0, 0, 3e-3]
    nodes = np.vstack([low, high])
    elements = np.vstack([quads, quads + len(low)])
    return nodes, elements, len(low), count


@pytest.mark.parametrize("bond", ["tied", "glued"])
def test_what_is_on_the_part_is_on_its_mirror_image(bond):
    """Forces, couples, a pressure, ties, an adhesive and an edge held in its own axes, on a part whose laminate is its own mirror
    image: joined to it, the part moves as it does held at the cut, and the shares of the reactions balance its own loads."""
    nodes, elements, low, count = boxed()
    stack = plies_of([0, 90, 0])
    shell = FacetShell(nodes=nodes, elements=elements, section_of=np.zeros(len(elements), dtype=int), sections=(laminate(stack),),
                       reference=np.array([1.0, 0.0, 0.0]))
    ties, glued = [], []
    for k in range(low, len(nodes)):
        a, b = nodes[k, 0] / 40e-3 * count, nodes[k, 1] / 30e-3 * count
        i, j = min(int(a + 1e-9), count - 1), min(int(b + 1e-9), count - 1)
        s, t = a - i, b - j
        masters = tuple(int(m) for m in elements[j * count + i])
        weights = ((1 - s) * (1 - t), s * (1 - t), s * t, (1 - s) * t)
        ties.append(Tie(k, masters, weights, (0.0, 0.0, 3e-3)))
        edge = (0.5 if i == 0 and s == 0 or k % (count + 1) == low % (count + 1) + count else 1.0)
        glued.append(Glued(k, masters, weights, (0.0, 0.0, 1.0), 1.4e-3, 1.4e-3, edge * 3e-5, 1e12, 3e12))
    bonded = {"ties": ties} if bond == "tied" else {"glued": glued}
    turned = np.array([[0.0, 1.0, 0.0], [-1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    far = np.flatnonzero(np.isclose(nodes[:low, 0], 40e-3))
    bare = {(int(k), dof): 0.0 for k in far for dof in (0, 1, 2, 4)}
    axes = {int(k): turned for k in far}
    on = np.flatnonzero(np.isclose(nodes[:, 0], 0))
    free = on[on < low] if bond == "tied" else on  # a tied node goes with the wall under it, and is held by it
    held = bare | {(int(k), dof): 0.0 for k in free for dof in (0, 4, 5)}
    rng = np.random.default_rng(5)
    forces = np.zeros((len(nodes), 6))
    forces[:low] = rng.normal(size=(low, 6)) * [50, 50, 5, 0.01, 0.01, 0.01]
    forces[on, 0] = forces[on, 4] = forces[on, 5] = 0.0  # nothing pushes the cut across itself
    pressure = np.linspace(-1e3, 2e3, len(elements))
    joined = join(shell, [Cut(0, 0.0, on, ("S1",))])
    assert joined.shell.node_count == 2 * len(nodes) - len(on) and joined.copies == 2
    alone = solve_facet(shell, held, forces, pressure=pressure, axes=axes, **bonded)
    every, own = joined.held(bare, axes)
    both = solve_facet(joined.shell, every, joined.forces(forces), pressure=joined.pressure(pressure), axes=own,
                       ties=joined.ties(bonded.get("ties", ())), glued=joined.glued(bonded.get("glued", ())))
    size = np.abs(alone.displacement).max(axis=0)
    assert np.abs(joined.mean(both.displacement) - alone.displacement).max(axis=0) == pytest.approx(0 * size, abs=1e-7 * size.max())
    image = joined.to[1]
    assert np.abs(both.displacement[image] * joined.six[1] - both.displacement[joined.to[0]]).max() < 1e-7 * size.max()
    assert joined.share(both.reaction)[far] == pytest.approx(alone.reaction[far], abs=1e-6 * np.abs(alone.reaction[far]).max())
    normals = np.cross(*(np.diff(joined.shell.nodes[joined.shell.elements][:, [0, 1, 3]], axis=1).transpose(1, 0, 2)))
    assert (normals[:, 2] > 0).all()  # side A stays side A through the plane


def test_an_open_crack_on_the_plane_stays_open_and_two_cuts_share_their_corner():
    nodes, elements = quarter(4)
    shell = sheet(nodes, elements, plies_of([0]))
    on = np.flatnonzero(np.isclose(nodes[:, 0], 0))
    joined = join(shell, [Cut(0, 0.0, on[1:], ("S1",)), Cut(1, 0.0, np.flatnonzero(np.isclose(nodes[:, 1], 0)), ("S2",))])
    assert joined.copies == 4 and joined.shell.element_count == 4 * len(elements)
    assert (joined.to[:, on[0]] == joined.to[0, on[0]]).sum() == 1  # not held by the cut: a node and its image, one place
    assert joined.shell.nodes[joined.to[1, on[0]]] == pytest.approx(shell.nodes[on[0]])
    middle, x_far = on[-1], int(np.flatnonzero(np.isclose(nodes[:, 1], 0))[-1])
    assert len(set(joined.to[:, middle])) == 2 and len(set(joined.to[:, x_far])) == 2
    area = 0.5 * np.linalg.norm(np.cross(*(np.diff(joined.shell.nodes[joined.shell.elements][:, [a, b]], axis=1)[:, 0] for a, b in ((0, 2), (1, 3)))), axis=1)
    part = area[: len(elements)]
    assert area == pytest.approx(np.tile(part, 4))


def test_what_is_no_cut_through_a_symmetric_part_is_refused_in_words():
    nodes, elements = quarter(4)
    shell = sheet(nodes, elements, plies_of([0]))
    at = lambda axis, place: np.flatnonzero(np.isclose(nodes[:, axis], place))  # noqa: E731
    assert "do not lie in one plane" in cut_of(shell.nodes, np.array([0, 5, 9]), 0, "S1")
    inside = int(np.argmin(np.abs(nodes[:, 0] - L / 2)))
    assert "both sides" in cut_of(shell.nodes, np.array([inside]), 0, "S1")
    here, there = cut_of(shell.nodes, at(0, 0.0), 0, "S1"), cut_of(shell.nodes, at(0, L), 0, "S2")
    with pytest.raises(KernelError, match="two planes across x"):
        merged(shell.nodes, [here, there])
    assert merged(shell.nodes, [here, Cut(0, 0.0, at(0, 0.0)[:2], ("S3",))])[0].names == ("S1", "S3")
    with pytest.raises(KernelError, match="across its plane"):
        join(shell, [here]).held({(int(at(0, 0.0)[0]), 0): 1e-3})
    standing = FacetShell(nodes=shell.nodes[:, [2, 0, 1]], elements=elements, section_of=shell.section_of, sections=shell.sections,
                          reference=np.array([0.0, 1.0, 0.0]))
    with pytest.raises(KernelError, match="lies in the plane"):
        join(standing, [Cut(0, 0.0, np.arange(3), ("S1",))])


def test_plies_with_no_opposite_are_not_half_of_a_whole_whose_plies_run_on():
    """A sheet of plies at 30 degrees shears as it is pulled, and a symmetry plane stops it: the cut part is stiffer than half the
    whole. With plies at -30 beside them it is the same."""
    nodes, elements = quarter(6)
    one = Energies(fibre_tension=80e3, fibre_compression=80e3, matrix_mode_one=300.0, matrix_mode_two=800.0)

    def followed(angles):
        stack = plies_of(angles)
        shell = sheet(nodes, elements, stack)
        bare = {(k, dof): 0.0 for k in range(len(nodes)) for dof in (2, 3, 4)}
        bare.update({(int(k), 0): MOVE for k in np.flatnonzero(np.isclose(nodes[:, 0], L))})
        held, cuts = dict(bare), []
        for axis in (0, 1):
            on = np.flatnonzero(np.isclose(nodes[:, axis], 0))
            cuts.append(cut_of(shell.nodes, on, axis, f"S{axis + 1}"))
            held.update({(int(k), axis): 0.0 for k in on})
        return follow_joined(shell, [stack], [[one] * len(angles)], held, None, cuts, bare)

    with pytest.raises(KernelError, match="angled plies have no opposite: model the whole part"):
        followed([30, 30])
    assert followed([30, -30, -30, 30]).pull
