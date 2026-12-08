"""Two walls bonded face to face on our shell (ADR-0203; `facet_shell.Tie`, `tie_transform`): each drawn at its own mid-surface, the
nodes of one tied to the other's elements by a rigid offset. Bonded over their whole length, two strips are one laminate of both
stacks: pulled, bent or both, the pair moves as the single shell of the combined laminate does, exactly on meshes that match and
nearer as meshes that do not match are made finer, if the tied wall is no finer than the other; and a rigid motion of the kept nodes
is a rigid motion of every node."""

from __future__ import annotations

import numpy as np
import pytest
from test_facet_shell import IM7, grid, isotropic, laminate

from anisotropy_engine.laminate import Ply
from anisotropy_fea.facet_modes import buckling_modes, natural_modes, section_inertia

from anisotropy_fea.facet_shell import DOFS, FacetShell, Tie, solve_facet, tie_transform
from anisotropy_fea.mesh import KernelError

LENGTH, WIDTH = 0.2, 0.02
PLY = 0.125e-3
LOWER, UPPER = [0, 90, 0, 90, 90, 0, 90, 0], [45, -45, 0, 0]  # side B first, as the engine lists plies; the upper is unsymmetric


def strip(along: int, across: int, z: float):
    nodes, elements, index = grid(along, across, lambda s, t: (LENGTH * s, WIDTH * t, z))
    return nodes, elements, index


def bonded(along_lower: int = 20, along_upper: int = 20, lower=LOWER, upper=UPPER) -> tuple[FacetShell, list[Tie], dict]:
    """The lower strip at z = 0 and the upper over it at half of each laminate's thickness, every upper node tied to the lower element
    under it."""
    t_lower, t_upper = len(lower) * PLY, len(upper) * PLY
    gap = (t_lower + t_upper) / 2
    n_low, e_low, i_low = strip(along_lower, 2, 0.0)
    n_up, e_up, _ = strip(along_upper, 2, gap)
    nodes = np.vstack([n_low, n_up])
    elements = np.vstack([e_low, e_up + len(n_low)])
    shell = FacetShell(nodes=nodes, elements=elements, section_of=np.r_[np.zeros(len(e_low), int), np.ones(len(e_up), int)],
                       sections=(laminate(lower, PLY), laminate(upper, PLY)), reference=np.array([1.0, 0.0, 0.0]))
    ties = []
    for k, point in enumerate(n_up):
        x, y = point[0], point[1]
        i = min(int(x / (LENGTH / along_lower) + 1e-9), along_lower - 1)
        j = min(int(y / (WIDTH / 2) + 1e-9), 1)
        element = e_low[i * 2 + j]
        corners = n_low[element]
        xi = 2 * (x - corners[0, 0]) / (corners[1, 0] - corners[0, 0]) - 1
        eta = 2 * (y - corners[0, 1]) / (corners[3, 1] - corners[0, 1]) - 1
        weights = ((1 - xi) * (1 - eta) / 4, (1 + xi) * (1 - eta) / 4, (1 + xi) * (1 + eta) / 4, (1 - xi) * (1 + eta) / 4)
        under = weights[0] * corners[0] + weights[1] * corners[1] + weights[2] * corners[2] + weights[3] * corners[3]
        ties.append(Tie(len(n_low) + k, tuple(int(v) for v in element), tuple(float(w) for w in weights), tuple(point - under)))
    return shell, ties, {"lower": n_low, "index": i_low, "along": along_lower, "gap": gap}


def combined(along: int = 20, lower=LOWER, upper=UPPER):
    """The one strip of both stacks, its mid-surface at the pair's middle: z = (t_upper - t_lower) / 2 + t_lower / 2 ... taken here at
    z = 0 with the stack's own laminate law about its middle, and compared through the offset of the lower's mid-surface from it."""
    nodes, elements, index = strip(along, 2, 0.0)
    shell = FacetShell(nodes=nodes, elements=elements, section_of=np.zeros(len(elements), int), sections=(laminate(lower + upper, PLY),),
                       reference=np.array([1.0, 0.0, 0.0]))
    return shell, index


def clamped_root(index, across: int = 2) -> dict:
    return {(index(0, j), dof): 0.0 for j in range(across + 1) for dof in range(DOFS)}


def tip_forces(count: int, index, along: int, force: np.ndarray, moment: np.ndarray | None = None) -> np.ndarray:
    f = np.zeros((count, DOFS))
    for j, share in zip(range(3), (0.25, 0.5, 0.25), strict=True):
        f[index(along, j), :3] = share * force
        if moment is not None:
            f[index(along, j), 3:] = share * moment
    return f


def tip_moves(along_lower: int, along_upper: int, force: np.ndarray) -> tuple[np.ndarray, np.ndarray, object]:
    """The bonded pair's tip and the one strip's, at the lower's mid-surface: the pair's solution with it."""
    shell, ties, at = bonded(along_lower, along_upper)
    held = clamped_root(at["index"])
    pair = solve_facet(shell, held, forces=tip_forces(shell.node_count, at["index"], along_lower, force), ties=ties)
    one, index = combined(along_lower)
    # The combined strip's mid-surface lies (t_upper) / 2 above the lower's: the same force on the lower's mid-surface is the force on
    # the combined middle and a moment of its offset about it.
    offset = np.array([0.0, 0.0, -len(UPPER) * PLY / 2])
    single = solve_facet(one, clamped_root(index), forces=tip_forces(one.node_count, index, along_lower, force, np.cross(offset, force)))
    ours = pair.displacement[[at["index"](along_lower, j) for j in range(3)]]
    theirs = single.displacement[[index(along_lower, j) for j in range(3)]]
    theirs = np.hstack([theirs[:, :3] + np.cross(theirs[:, 3:], offset), theirs[:, 3:]])  # the lower's mid-surface point
    return ours, theirs, (pair, at)


FORCES = {"pull": np.array([1000.0, 0, 0]), "bend": np.array([0, 0, -2.0]), "both": np.array([1000.0, 0, -2.0])}


@pytest.mark.parametrize("load", ["pull", "bend", "both"])
def test_two_strips_bonded_along_their_length_move_as_the_one_strip_of_both_stacks(load):
    """On meshes that match, node on node, as the part flow meshes a bonded wall (`part_solve`), the pair is the one strip within 0.1 % (each wall keeps its own transverse shear, the one strip the stack's)."""
    force = FORCES[load]
    ours, theirs, (pair, at) = tip_moves(20, 20, force)
    assert np.abs(ours[:, :3] - theirs[:, :3]).max() <= 1e-3 * np.abs(theirs[:, :3]).max()
    assert np.abs(ours[:, 3:] - theirs[:, 3:]).max() <= 1e-3 * np.abs(theirs[:, 3:]).max() + 1e-12
    reaction = pair.reaction[[at["index"](0, j) for j in range(3)]].sum(axis=0)
    assert reaction[:3] == pytest.approx(-force, abs=1e-6 * np.abs(force).max())  # the root carries the whole load, the upper's too
    assert pair.free_residual <= 1e-8 * np.abs(force).max()


def tip_error(along_lower: int, along_upper: int, load: str) -> float:
    ours, theirs, _ = tip_moves(along_lower, along_upper, FORCES[load])
    k = int(np.argmax(np.abs(theirs[1, :3])))
    return float(ours[1, k] / theirs[1, k] - 1)


@pytest.mark.parametrize("load", ["pull", "bend"])
def test_on_meshes_that_do_not_match_the_tie_is_near_and_nearer_on_finer_meshes(load):
    """A tied wall no finer than the wall it is tied to: half as fine is within 0.3 %; three fourths as fine, nodes everywhere
    inside the master's elements, comes nearer as both are made finer."""
    assert abs(tip_error(20, 10, load)) <= 3e-3
    errors = [abs(tip_error(n, 3 * n // 4, load)) for n in (20, 40, 80)]
    assert errors[0] <= 0.02
    assert errors[1] < errors[0] / 2 and errors[2] < errors[1] / 2


def test_a_tied_wall_finer_than_its_master_is_held_too_stiff():
    """Why the part flow meshes a bonded wall's overlap alike: a tied wall twice as fine as the wall it is tied to cannot bend between
    the master's nodes with its own transverse shear near zero, and the pair comes out about a fourth too stiff."""
    assert tip_error(20, 40, "bend") < -0.2


def test_a_rigid_motion_of_the_kept_nodes_is_a_rigid_motion_of_every_node():
    shell, ties, _ = bonded(20, 13)
    T, kept = tie_transform(shell.node_count, ties)
    rng = np.random.default_rng(5)
    theta, move = rng.normal(size=3) * 1e-3, rng.normal(size=3) * 1e-3
    rigid = np.zeros((shell.node_count, DOFS))
    rigid[:, :3] = move + np.cross(theta, shell.nodes)
    rigid[:, 3:] = theta
    assert np.abs(T @ rigid.ravel()[kept] - rigid.ravel()).max() <= 1e-15


def test_a_tied_node_cannot_be_held_tied_twice_or_tie_a_tied_node():
    shell, ties, at = bonded(10, 10)
    with pytest.raises(KernelError, match="tied to another wall and held"):
        solve_facet(shell, {**clamped_root(at["index"]), (ties[0].node, 0): 0.0}, ties=ties)
    with pytest.raises(KernelError, match="tied twice"):
        tie_transform(shell.node_count, [*ties, ties[0]])
    with pytest.raises(KernelError, match="itself tied"):
        tie_transform(shell.node_count, [*ties, Tie(0, (ties[0].node, 1, 2, 3), (1.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0))])


def test_an_isotropic_pair_bonded_is_one_sheet_of_twice_the_thickness():
    """Two 1 mm aluminium strips bonded: a cantilever twice as thick, eight times as stiff in bending."""
    nodes_low, e_low, index = strip(20, 2, 0.0)
    nodes_up, e_up, _ = strip(20, 2, 1e-3)
    shell = FacetShell(nodes=np.vstack([nodes_low, nodes_up]), elements=np.vstack([e_low, e_up + len(nodes_low)]),
                       section_of=np.zeros(len(e_low) * 2, int), sections=(isotropic(70e9, 0.3, 1e-3),), reference=np.array([1.0, 0, 0]))
    ties = []
    for k in range(len(nodes_up)):  # the same plan mesh: each upper node over the lower node of the same index
        element = next(e for e in e_low if k in e)
        weights = tuple(1.0 if node == k else 0.0 for node in element)
        ties.append(Tie(len(nodes_low) + k, tuple(int(v) for v in element), weights, (0.0, 0.0, 1e-3)))
    force = np.array([0.0, 0.0, -1.0])
    pair = solve_facet(shell, clamped_root(index), forces=tip_forces(shell.node_count, index, 20, force), ties=ties)
    one = FacetShell(nodes=nodes_low + [0, 0, 0.5e-3], elements=e_low, section_of=np.zeros(len(e_low), int),
                     sections=(isotropic(70e9, 0.3, 2e-3),), reference=np.array([1.0, 0, 0]))
    single = solve_facet(one, clamped_root(index), forces=tip_forces(one.node_count, index, 20, force))
    w_pair, w_one = pair.displacement[index(20, 1), 2], single.displacement[index(20, 1), 2]
    beam = 4 * LENGTH**3 / (70e9 * WIDTH * (2e-3) ** 3) * abs(force[2])  # F L^3 / 3EI, I = b h^3 / 12 (plate stiffening aside)
    assert w_pair == pytest.approx(w_one, rel=2e-3)
    assert abs(w_one) == pytest.approx(beam, rel=0.1)


def test_bonded_strips_vibrate_and_buckle_as_the_one_strip_of_both_stacks():
    """The natural frequencies and the buckling factor of the bonded pair (`natural_modes`, `buckling_modes` with the ties) are the one
    strip's: the tie is the stiffness's, the mass's and the geometric stiffness's alike."""
    shell, ties, at = bonded(20, 20)
    plies = lambda angles: [Ply(material=IM7, angle_deg=a, thickness_m=PLY) for a in angles]  # noqa: E731
    held = clamped_root(at["index"])
    pair = natural_modes(shell, [section_inertia(plies(LOWER), [1600.0] * 8), section_inertia(plies(UPPER), [1600.0] * 4)], list(held),
                         count=3, ties=ties)
    one, index = combined(20)
    single = natural_modes(one, [section_inertia(plies(LOWER + UPPER), [1600.0] * 12)], list(clamped_root(index)), count=3)
    assert pair.hz == pytest.approx(single.hz, rel=2e-3)
    assert pair.mass_kg == pytest.approx(single.mass_kg, rel=1e-12)
    # pressed along its length at the lower's mid-surface: the one strip pressed at its middle with the offset's moment
    force = np.array([-1.0, 0.0, 0.0])
    pressed = solve_facet(shell, held, forces=tip_forces(shell.node_count, at["index"], 20, force), ties=ties)
    offset = np.array([0.0, 0.0, -len(UPPER) * PLY / 2])
    alone = solve_facet(one, clamped_root(index), forces=tip_forces(one.node_count, index, 20, force, np.cross(offset, force)))
    ours = buckling_modes(pressed, list(held), count=1, ties=ties).factors[0]
    theirs = buckling_modes(alone, list(clamped_root(index)), count=1).factors[0]
    assert ours == pytest.approx(theirs, rel=5e-3)
