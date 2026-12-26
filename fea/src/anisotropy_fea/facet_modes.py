"""The natural frequencies and mode shapes of our laminate shell (`facet_shell.py`): its consistent mass matrix, and the lowest modes
of K phi = omega^2 M phi with the supports held (ADR-0202). Theory and the function that computes each step: `fea/docs/theory.md`,
Section 19.

A laminate's mass per area acts at heights through it, so a point at height z off the mid-plane moves u + z theta_y and v - z theta_x
(the shell's own kinematics, `facet_shell.facet_links`). Its kinetic energy per area, integrated through the plies, is

    T = 1/2 [ I0 (u'^2 + v'^2 + w'^2) + 2 I1 (u' theta_y' - v' theta_x') + I2 (theta_x'^2 + theta_y'^2) ],

with I0 = sum rho_k t_k (kg/m^2), I1 = sum rho_k t_k zbar_k (kg/m, zero on a laminate whose mass is symmetric about its middle) and
I2 = sum rho_k (z_k+1^3 - z_k^3) / 3 (kg), the plies' density rho_k between heights z_k and z_k+1. Each field is the element's bilinear
interpolation of its corners, so the element's mass is the integral of N_i N_j times those terms over its area, by the 2 by 2 Gauss
rule, which is exact for it. The rotation about the normal, which has no stiffness of its own in a plate, takes the rotary inertia I2
as well, so that every free dof has mass; it moves nothing a plate's mode moves. The element's mass is turned into the global axes
by the same links as its stiffness (`facet_links`), so a warped element is massed at its plane.

Buckling (ADR-0202 amendment 1). A wall carrying membrane forces N = (Nx, Ny, Nxy) in its plane stiffens or softens as it bends
sideways: the energy of the forces over the rotation of its fibres, 1/2 integral of grad(w)^T [[Nx, Nxy], [Nxy, Ny]] grad(w) over its
area, and likewise for its in-plane displacements u and v, is the geometric stiffness K_G of a linear static solve's forces. The loads
times a factor lambda buckle the part where (K + lambda K_G) phi = 0 has a solution; the lowest positive lambda is its buckling load
factor. Each element's forces are its centroid's (`FacetSolution.section_force`), its gradients its bilinear functions' at the 2 by 2
Gauss points; it is turned into the global axes by the links of its stiffness, its in-plane rows the u, v and w of its plane.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from scipy.sparse import coo_matrix, csc_matrix, csr_matrix
from scipy.sparse.linalg import ArpackNoConvergence, LinearOperator, eigsh, splu

from anisotropy_engine.laminate import Ply, ply_interfaces

from .factoring import factor as take_factors, positive_definite
from .facet_shell import (DOFS, ELEMENT_DOFS, PICK, PLATE, FacetShell, FacetSolution, Glued, Tie, assemble_facet, assemble_glue, element_frames, facet_dofs,
                          facet_links, tied_space)
from .membrane import GAUSS_POINTS, GAUSS_WEIGHTS, shape_derivatives
from .mesh import KernelError
from .shell import jacobians_all

MOST_MODES = 20  # the most modes one solve finds
CHUNK = 20_000
MOST_SEARCHED = 80  # the most buckling modes of either sign one search holds, where the loads both press and pull
FURTHEST = 1000.0  # where no mode of one search is the loads' as stated, they are looked for up to this many times the loads, or this
NEAR = 1.4  # many times the lowest factor of the loads reversed where that is more; and the search starts within this ratio of the lowest
HOLD = 2.0  # elements to a half wave: with fewer a mesh may not show the wave at all (`reach`)
DIRECTIONS = 35  # the directions a wave is asked in, spread over those each element is pressed in, however few degrees they span
RESTARTS = 100  # the most restarts of the search beside an answer (`far`); one that needs more has not found the lowest factor, and says so
ENOUGH = 1e-9  # how nearly such a search closes each mode it finds, a share of it
ROUNDOFF = 1e-9  # a buckling mode whose mu is under this share of the search's largest is round-off


@dataclass(frozen=True)
class Inertia:
    """A section's mass per area and its first and second moments about the mid-plane: I0 kg/m^2, I1 kg/m, I2 kg."""

    I0: float
    I1: float
    I2: float


@dataclass(frozen=True)
class Modes:
    """The lowest natural modes: each one's frequency (Hz), its shape (n, 6) in the global axes scaled so that its largest translation
    is 1, and its effective mass along each global axis (kg): the share of the shell's mass it carries when its supports are shaken
    that way, (phi^T M r)^2 / (phi^T M phi) with r a unit translation of every node, the supports' too."""

    hz: np.ndarray  # (k,)
    shapes: np.ndarray  # (k, n, 6)
    effective_mass_kg: np.ndarray  # (k, 3)
    mass_kg: np.ndarray  # (3,), the shell's mass along each axis, r^T M r: the effective masses of all its modes add up to it


def section_inertia(plies: Sequence[Ply], densities_kg_m3: Sequence[float], offset: float = 0.0) -> Inertia:
    """I0, I1 and I2 of a laminate (see the module), its plies listed from the bottom as the engine lists them and each one's density;
    about a surface its middle lies `offset` from along z (m, ADR-0169 amendment 15)."""
    if len(plies) != len(densities_kg_m3):
        raise KernelError("each ply needs its density")
    z = np.asarray(ply_interfaces(list(plies)), dtype=float) + offset
    rho = np.asarray(densities_kg_m3, dtype=float)
    if not np.all(np.isfinite(rho)) or (rho <= 0).any():
        raise KernelError("a ply's density must be a positive number")
    lower, upper = z[:-1], z[1:]
    return Inertia(I0=float((rho * (upper - lower)).sum()), I1=float((rho * (upper ** 2 - lower ** 2) / 2).sum()),
                   I2=float((rho * (upper ** 3 - lower ** 3) / 3).sum()))


def _plate_mass(N: np.ndarray, I0: np.ndarray, I1: np.ndarray, I2: np.ndarray) -> np.ndarray:
    """The plate dofs' mass at one Gauss point, unweighted (k, 20, 20): N (4,) the shape functions there."""
    k = I0.shape[0]
    outer = np.outer(N, N)
    m = np.zeros((k, 4 * PLATE, 4 * PLATE))
    for i in range(4):
        for j in range(4):
            n = outer[i, j]
            a, b = PLATE * i, PLATE * j
            for d in range(3):  # u, v, w
                m[:, a + d, b + d] = I0 * n
            m[:, a + 3, b + 3] = I2 * n  # theta_x
            m[:, a + 4, b + 4] = I2 * n  # theta_y
            m[:, a + 0, b + 4] += I1 * n  # u with theta_y
            m[:, a + 4, b + 0] += I1 * n
            m[:, a + 1, b + 3] -= I1 * n  # v with -theta_x
            m[:, a + 3, b + 1] -= I1 * n
    return m


def element_mass_facet(shell: FacetShell, inertias: Sequence[Inertia], elements: np.ndarray) -> np.ndarray:
    """m (k, 24, 24) in the global axes: L^T (P^T m_plate P + m_drill) L, m_plate the integral of N_i N_j times the section's
    inertias over the element's plane, m_drill I2 N_i N_j on the rotation about the normal (see the module)."""
    frames = element_frames(shell, elements)
    points = [(float(xi), float(eta)) for xi, eta in GAUSS_POINTS]
    _, det = jacobians_all(frames.xy, points)
    section = shell.section_of[elements]
    I0 = np.array([inertias[s].I0 for s in section])
    I1 = np.array([inertias[s].I1 for s in section])
    I2 = np.array([inertias[s].I2 for s in section])
    m_plate = np.zeros((len(elements), 4 * PLATE, 4 * PLATE))
    m_drill = np.zeros((len(elements), ELEMENT_DOFS, ELEMENT_DOFS))
    for g, ((xi, eta), weight) in enumerate(zip(points, GAUSS_WEIGHTS, strict=True)):
        N = np.array([(1 - xi) * (1 - eta), (1 + xi) * (1 - eta), (1 + xi) * (1 + eta), (1 - xi) * (1 + eta)]) / 4
        w = (weight * det[g])[:, None, None]
        m_plate += w * _plate_mass(N, I0, I1, I2)
        outer = np.outer(N, N)
        for i in range(4):
            for j in range(4):
                m_drill[:, DOFS * i + 5, DOFS * j + 5] += weight * det[g] * I2 * outer[i, j]
    m_local = PICK.T @ m_plate @ PICK + m_drill
    L = facet_links(frames)
    return L.transpose(0, 2, 1) @ m_local @ L


def assemble_mass(shell: FacetShell, inertias: Sequence[Inertia]) -> csr_matrix:
    """The global mass (6 n by 6 n), the elements formed and scattered `CHUNK` at a time."""
    if len(inertias) != len(shell.sections):
        raise KernelError("each section needs its inertia")
    size = DOFS * shell.node_count
    M = csr_matrix((size, size))
    for start in range(0, shell.element_count, CHUNK):
        chosen = np.arange(start, min(start + CHUNK, shell.element_count))
        m = element_mass_facet(shell, inertias, chosen)
        r = facet_dofs(shell.elements[chosen])
        rows = np.repeat(r, ELEMENT_DOFS, axis=1).ravel()
        cols = np.tile(r, (1, ELEMENT_DOFS)).ravel()
        M = M + coo_matrix((m.ravel(), (rows, cols)), shape=(size, size)).tocsr()
    return M


def natural_modes(shell: FacetShell, inertias: Sequence[Inertia], held: Sequence[tuple[int, int]], count: int = 6,
                  ties: Sequence[Tie] = (), glued: Sequence[Glued] = (), axes: Mapping[int, np.ndarray] | None = None) -> Modes:
    """The `count` lowest natural modes of the shell with the dofs in `held` ((node, dof) pairs, dof 0 to 5 in the global axes, or in
    the node's own where `axes` gives them, as `facet_shell.solve_facet` takes them) held at nothing: K phi = omega^2 M phi on the free
    dofs, solved by shift and invert about zero (ARPACK), so the lowest come first. A shell
    that can move as a rigid body has a zero frequency and is refused, as a static solve refuses it. `ties` bond walls as the static
    solve bonds them (`facet_shell.Tie`, ADR-0204): K and M are taken on the dofs kept, T' K T and T' M T; `glued`, walls bonded
    through an adhesive layer (`facet_shell.Glued`), add the layer's springs to K."""
    if not 1 <= count <= MOST_MODES:
        raise KernelError(f"the number of modes must be 1 to {MOST_MODES}")
    n = shell.node_count
    size = DOFS * n
    fixed = np.array(sorted({DOFS * node + dof for node, dof in held}), dtype=int)
    if fixed.size and (fixed.min() < 0 or fixed.max() >= size):
        raise KernelError("a held dof is not a dof of the shell")
    T, kept, fixed = tied_space(n, fixed, ties, axes)
    free = np.setdiff1d(np.arange(kept.size), fixed)
    if count >= free.size:
        raise KernelError("the shell has fewer free dofs than modes asked for")
    K_all, M = assemble_facet(shell), assemble_mass(shell, inertias)
    if glued:
        K_all = K_all + assemble_glue(n, glued)  # the adhesive layer's springs (F5b); its own mass is left out
    K_kept, M_kept = ((T.T @ K_all @ T).tocsr(), (T.T @ M @ T).tocsr()) if T is not None else (K_all, M)
    K = K_kept[free][:, free].tocsc()
    M_ff = M_kept[free][:, free].tocsc()
    diagonal = K.diagonal()
    if (diagonal <= 0).any():
        node, dof = divmod(int(kept[free[np.flatnonzero(diagonal <= 0)[0]]]), DOFS)
        raise KernelError(f"node {node} dof {dof + 1} has no stiffness; a wall can move as a rigid body. Hold it somewhere")
    # Each dof scaled by its own stiffness, as the static solve scales them, so translations and rotations are of one size.
    scale = 1.0 / np.sqrt(diagonal)
    Ks = (K.multiply(scale[:, None]).multiply(scale[None, :])).tocsc()
    Ms = (M_ff.multiply(scale[:, None]).multiply(scale[None, :])).tocsc()
    try:
        values, vectors = eigsh(Ks, k=count, M=Ms, sigma=0.0, which="LM")
    except (RuntimeError, ArpackNoConvergence) as exc:
        raise KernelError(f"the modes could not be found ({exc}); a wall can move as a rigid body. Hold it somewhere") from None
    order = np.argsort(values)
    values, vectors = values[order], vectors[:, order] * scale[:, None]
    if (values <= 0).any() or not np.all(np.isfinite(values)):
        raise KernelError("a mode has no stiffness: a wall can move as a rigid body. Hold it somewhere")
    hz = np.sqrt(values) / (2 * np.pi)
    shapes = np.zeros((count, kept.size))
    shapes[:, free] = vectors.T
    shapes = (shapes if T is None else (T @ shapes.T).T).reshape(count, n, DOFS)
    # Effective mass along each axis: (phi^T M r)^2 / (phi^T M phi), r a unit translation of every node that way.
    effective = np.zeros((count, 3))
    mass = np.zeros(3)
    for axis in range(3):
        r = np.zeros(size)
        r[axis::DOFS] = 1.0
        Mr = M @ r
        mass[axis] = float(r @ Mr)
        for k in range(count):
            phi = shapes[k].ravel()
            effective[k, axis] = float((phi @ Mr) ** 2 / (phi @ (M @ phi)))
    largest = np.abs(shapes[:, :, :3]).reshape(count, -1).max(axis=1)
    shapes = shapes / largest[:, None, None]
    return Modes(hz=hz, shapes=shapes, effective_mass_kg=effective, mass_kg=mass)


@dataclass(frozen=True)
class Buckling:
    """The lowest buckling load factors of a static solve's loads: each factor (the loads times it buckle the part), its shape (n, 6) in
    the global axes scaled so that its largest translation is 1; and whether the loads reversed would buckle it at a lower factor."""

    factors: np.ndarray  # (k,), positive, lowest first: none when the loads as stated do not buckle the part up to `searched_to`
    shapes: np.ndarray  # (k, n, 6)
    reversed_lowest: float | None  # the lowest factor of the loads reversed, where it is found among the modes searched
    searched_to: float | None = None  # with no factor found, the factor up to which there is none; None where the loads press nothing


def element_geometric_facet(shell: FacetShell, elements: np.ndarray, section_force: np.ndarray, across_only: bool = False) -> np.ndarray:
    """k_G (k, 24, 24) in the global axes: L^T P^T k_plate P L, k_plate the integral of dN^T S dN on each of u, v and w of the
    element's plane, S = [[Nx, Nxy], [Nxy, Ny]] its centroid's membrane forces (N/m, its axes), by the 2 by 2 Gauss rule. `across_only`
    keeps w alone, the forces' pull on a wall as it deflects out of its own plane (von Karman's plate, ADR-0237)."""
    frames = element_frames(shell, elements)
    points = [(float(xi), float(eta)) for xi, eta in GAUSS_POINTS]
    J, det = jacobians_all(frames.xy, points)
    N = np.asarray(section_force, dtype=float)[elements]
    S = np.stack([np.stack([N[:, 0], N[:, 2]], axis=1), np.stack([N[:, 2], N[:, 1]], axis=1)], axis=1)  # (k, 2, 2)
    k_plate = np.zeros((len(elements), 4 * PLATE, 4 * PLATE))
    for g, ((xi, eta), weight) in enumerate(zip(points, GAUSS_WEIGHTS, strict=True)):
        dN = np.linalg.solve(J[g], np.broadcast_to(shape_derivatives(xi, eta), (len(elements), 2, 4)))  # (k, 2, 4) physical
        core = (weight * det[g])[:, None, None] * (dN.transpose(0, 2, 1) @ S @ dN)  # (k, 4, 4)
        for a in range(2 if across_only else 0, 3):  # u, v and w of the plane
            k_plate[:, a::PLATE, a::PLATE] += core
    L = facet_links(frames)
    return L.transpose(0, 2, 1) @ (PICK.T @ k_plate @ PICK) @ L


def assemble_geometric(shell: FacetShell, section_force: np.ndarray, across_only: bool = False) -> csr_matrix:
    """The global geometric stiffness (6 n by 6 n) of the membrane forces `section_force` (ne, 3), `CHUNK` elements at a time."""
    size = DOFS * shell.node_count
    G = csr_matrix((size, size))
    for start in range(0, shell.element_count, CHUNK):
        chosen = np.arange(start, min(start + CHUNK, shell.element_count))
        k = element_geometric_facet(shell, chosen, section_force, across_only)
        r = facet_dofs(shell.elements[chosen])
        rows = np.repeat(r, ELEMENT_DOFS, axis=1).ravel()
        cols = np.tile(r, (1, ELEMENT_DOFS)).ravel()
        G = G + coo_matrix((k.ravel(), (rows, cols)), shape=(size, size)).tocsr()
    return G


def reach(solution: FacetSolution) -> float:
    """The factor on the loads of `solution` up to which its mesh holds every wave a wall can buckle in, `HOLD` elements to the half wave
    (ADR-0202 amendment 7); inf where nothing is pressed. A wall under a force N_n along n buckles by itself, whatever holds its edges, in
    no wave shorter than the half length h with lambda (-N_n) = D_n (pi / h)^2 / (1 + D_n (pi / h)^2 / H_n), D_n and H_n its bending and
    transverse shear stiffness along n: bending into a shorter one costs more than the load gives. So each element, `HOLD` of it in the
    half wave, gives the factor up to which no wave is too short for it, and the lowest of them over the elements and the directions is
    the mesh's. D is the one with the forces in the wall's plane free (D - B A^-1 B)."""
    shell = solution.shell
    force = np.asarray(solution.section_force, dtype=float)
    xy = solution.frames.xy
    across, along = (xy[:, 1] + xy[:, 2] - xy[:, 0] - xy[:, 3]) / 2, (xy[:, 2] + xy[:, 3] - xy[:, 0] - xy[:, 1]) / 2  # between its sides' middles
    D = np.stack([s.D - s.B @ np.linalg.solve(s.A, s.B) for s in shell.sections])[shell.section_of]
    H = np.stack([s.H for s in shell.sections])[shell.section_of]
    # N_n = mean - most cos(2 phi), phi from the direction it is least in: below nothing for |phi| under half arccos(mean / most), a window
    # of a degree or two in a wall pulled hard and sheared a little, which directions a few degrees apart would miss
    mean, half = (force[:, 0] + force[:, 1]) / 2, (force[:, 0] - force[:, 1]) / 2
    most = np.hypot(half, force[:, 2])
    some = most - mean > ROUNDOFF * (most + np.abs(mean))
    if not some.any():
        return float(np.inf)
    mean, most, across, along, D, H = mean[some], most[some], across[some], along[some], D[some], H[some]
    least = 0.5 * np.arctan2(force[some, 2], half[some]) + np.pi / 2
    window = 0.5 * np.arccos(np.clip(mean / np.where(most > 0, most, 1.0), -1.0, 1.0))
    window[most == 0] = np.pi / 2  # pressed alike every way
    lowest = np.inf
    for share in np.linspace(-1.0, 1.0, DIRECTIONS + 2)[1:-1]:
        phi = share * window
        pressed = most * np.cos(2 * phi) - mean
        c, s = np.cos(least + phi), np.sin(least + phi)
        m, n = np.stack([c * c, s * s, 2 * c * s], axis=1), np.stack([c, s], axis=1)
        bending, shearing = np.einsum("ki,kij,kj->k", m, D, m), np.einsum("ki,kij,kj->k", n, H, n)
        wave = HOLD * np.hypot((across * n).sum(axis=1), (along * n).sum(axis=1))
        stiff = bending * (np.pi / wave) ** 2
        lowest = min(lowest, float((stiff / (1.0 + stiff / shearing) / pressed).min()))
    return lowest


def buckling_modes(solution: FacetSolution, held: Sequence[tuple[int, int]], count: int = 4, ties: Sequence[Tie] = (),
                   glued: Sequence[Glued] = (), axes: Mapping[int, np.ndarray] | None = None, far: float | None = None,
                   guess: float | None = None) -> Buckling:
    """The `count` lowest buckling load factors of the loads `solution` solved (see the module), the dofs in `held` held at nothing.
    K_G phi = mu K phi is solved for its most negative mu (Lanczos, K factored once), lambda = -1 / mu, so the factors closest to zero
    come first and the ones of the loads reversed (mu > 0) are told apart. A shell free to move as a rigid body is refused. `ties`, the
    static solve's (ADR-0204), `glued` and `axes` are taken as `natural_modes` takes them.

    `far` asks only up to that factor (ADR-0202 amendment 7): whether the shell buckles by then is asked first, by one factorization
    (`_buckled`), and where it does not the answer is that there is none, `searched_to` it. Where it does, the lowest factor is closed in
    on by a few more, and the search starts just under it (`_started`); the factor of the loads reversed is not looked for. With it, `guess`
    is the lowest factor as another mesh gave it, taken where two factorizations show the lowest lies just past it, so that fewer are asked."""
    if not 1 <= count <= MOST_MODES:
        raise KernelError(f"the number of modes must be 1 to {MOST_MODES}")
    shell = solution.shell
    n = shell.node_count
    fixed = np.array(sorted({DOFS * node + dof for node, dof in held}), dtype=int)
    T, kept, fixed = tied_space(n, fixed, ties, axes)
    free = np.setdiff1d(np.arange(kept.size), fixed)
    if 2 * count >= free.size:
        raise KernelError("the shell has fewer free dofs than modes asked for")
    K_all, G_all = assemble_facet(shell), assemble_geometric(shell, solution.section_force)
    if glued:
        K_all = K_all + assemble_glue(n, glued)  # the layer stiffens, its own stress does not soften (springs carry no membrane force)
    if T is not None:
        K_all, G_all = (T.T @ K_all @ T).tocsr(), (T.T @ G_all @ T).tocsr()
    K = K_all[free][:, free].tocsc()
    diagonal = K.diagonal()
    if (diagonal <= 0).any():
        node, dof = divmod(int(kept[free[np.flatnonzero(diagonal <= 0)[0]]]), DOFS)
        raise KernelError(f"node {node} dof {dof + 1} has no stiffness; a wall can move as a rigid body. Hold it somewhere")
    scale = 1.0 / np.sqrt(diagonal)
    Ks = (K.multiply(scale[:, None]).multiply(scale[None, :])).tocsc()
    Gs = (G_all[free][:, free].multiply(scale[:, None]).multiply(scale[None, :])).tocsc()
    if abs(Gs).max() == 0:
        return Buckling(factors=np.zeros(0), shapes=np.zeros((0, n, DOFS)), reversed_lowest=None)
    searched_to = None
    if far is not None:
        started = _started(Ks, Gs, far, guess)
        if started is None:
            return Buckling(factors=np.zeros(0), shapes=np.zeros((0, n, DOFS)), reversed_lowest=None, searched_to=far)
        found, vectors = _nearest_above(Gs, *started, count, RESTARTS)
        mu = -1.0 / found
    else:
        mu, vectors, searched_to = _searched(Ks, Gs, count)
    negative, positive = mu < 0, mu > 0
    order = np.argsort(mu[negative])  # the most negative mu, the lowest lambda, first
    lam = -1.0 / mu[negative][order]
    shapes_free = vectors[:, negative][:, order][:, :count] * scale[:, None]
    reversed_lowest = float(1.0 / mu[positive].max()) if positive.any() else None
    shapes = np.zeros((shapes_free.shape[1], kept.size))
    shapes[:, free] = shapes_free.T
    shapes = (shapes if T is None else (T @ shapes.T).T).reshape(-1, n, DOFS)
    if len(shapes):
        largest = np.abs(shapes[:, :, :3]).reshape(len(shapes), -1).max(axis=1)
        shapes = shapes / largest[:, None, None]
    return Buckling(factors=lam[:count], shapes=shapes, reversed_lowest=reversed_lowest, searched_to=searched_to)


def _started(K: csc_matrix, G: csc_matrix, far: float, guess: float | None) -> tuple[float, object, csc_matrix] | None:
    """A factor under the lowest that buckles the shell and within `NEAR` of it, with the factors of K + it K_G and that matrix; None where
    the shell has not buckled at `far`. Every question on the way is one factorization, so the time it takes is known: a search among
    the modes nearest nothing (`_searched`) may find those of the loads reversed alone, close together, and not end."""
    if guess is not None and guess < far:
        started = _under(K, G, guess / NEAR)
        if started is not None and _buckled(K, G, guess):
            return started
        near = _below_the_lowest(K, G, guess, far) if started is not None else _below_the_lowest(K, G, guess / NEAR / 10, guess / NEAR)
    else:
        near = _below_the_lowest(K, G, far / 10, far)
    started = None if near is None else _under(K, G, near)
    if near is not None and started is None:
        raise KernelError("the buckling modes could not be found (the stiffness under the loads is singular)")
    return started


def _searched(Ks: csc_matrix, Gs: csc_matrix, count: int) -> tuple[np.ndarray, np.ndarray, float | None]:
    """The modes of K_G phi = mu K phi largest in size, `count` of the loads as stated among them where there are so many, with their shapes
    as columns; and where there is none of those, the factor up to which there is none."""
    try:
        factor = splu(Ks)
    except RuntimeError as exc:
        raise KernelError(f"the stiffness matrix is singular ({exc}); a wall can move as a rigid body. Hold it somewhere") from None
    # K_G phi = mu K phi, K positive definite: ARPACK's generalized mode with K^-1 from its one factor, the largest mu in size first.
    # Where the loads both press and pull, some of the largest mu in size are the loads reversed: a search that holds one of the loads as
    # stated widens until it holds `count` of them, or `MOST_SEARCHED` modes of either sign. One that holds none does not widen (it could
    # hold the reversed alone to the end): the lowest is closed in on below.
    inverse = LinearOperator(Ks.shape, matvec=factor.solve, dtype=float)
    wanted = min(2 * count + 2, Ks.shape[0] - 2)
    while True:
        try:
            mu, vectors = eigsh(Gs, k=wanted, M=Ks, Minv=inverse, which="LM")
        except (RuntimeError, ArpackNoConvergence) as exc:
            raise KernelError(f"the buckling modes could not be found ({exc})") from None
        # a factor of the loads as stated past 1 / ROUNDOFF times the one of the loads reversed is round-off, not a mode
        mu[np.abs(mu) < ROUNDOFF * np.abs(mu).max()] = 0.0
        if (mu < 0).sum() >= count or not (mu < 0).any() or not (mu > 0).any() or wanted >= min(MOST_SEARCHED, Ks.shape[0] - 2):
            break
        wanted = min(2 * wanted, MOST_SEARCHED, Ks.shape[0] - 2)
    searched_to = None
    if not (mu < 0).any() and (mu > 0).any():
        # every mode found is the loads' reversed: a part mostly pulled can still buckle where they press it
        furthest = FURTHEST * max(1.0, float(1.0 / mu.max()))
        near = _below_the_lowest(Ks, Gs, min(float(1.0 / mu.max()), furthest), furthest)
        if near is None:
            searched_to = furthest
        else:
            found, vectors_near = _nearest_above(Gs, near, take_factors((Ks + near * Gs).tocsc()), (Ks + near * Gs).tocsc(), count)
            mu, vectors = np.concatenate([mu, -1.0 / found]), np.hstack([vectors, vectors_near])
    return mu, vectors, searched_to


def _buckled(K: csc_matrix, G: csc_matrix, factor: float) -> bool:
    """Whether the shell buckles at or below `factor` times the loads. K + factor K_G has a negative eigenvalue for every buckling factor
    the loads have passed, so it is positive definite where they have passed none (`factoring.positive_definite`)."""
    return not positive_definite((K + factor * G).tocsc())


def _below_the_lowest(K: csc_matrix, G: csc_matrix, start: float, far: float) -> float | None:
    """A factor on the loads under the lowest that buckles the shell and within `NEAR` of it, found by asking whether it has
    buckled (`_buckled`) at factors halved in by their logarithms from `start` to `far`; None where the shell has not buckled at `far`."""
    if not _buckled(K, G, far):
        return None
    under, over = start, far
    while _buckled(K, G, under):  # `start` is a guess of the size, not a bound
        under, over = under / 10, under
        if under < start * 1e-9:
            raise KernelError("the buckling modes could not be found (the shell buckles at every factor tried)")
    while over > NEAR * under:
        middle = float(np.sqrt(under * over))
        under, over = (under, middle) if _buckled(K, G, middle) else (middle, over)
    return under


def _under(K: csc_matrix, G: csc_matrix, near: float) -> tuple[float, object, csc_matrix] | None:
    """`near` with the factors of K + near K_G and that matrix, where the shell has not buckled at `near` times the loads; else None."""
    A = (K + near * G).tocsc()
    try:
        factor = take_factors(A)
    except RuntimeError:
        return None
    return None if factor.negative or not factor.pivots.min() > 0 else (near, factor, A)


def _nearest_above(G: csc_matrix, near: float, factor, A: csc_matrix, count: int, restarts: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Up to `count` lowest factors above `near`, a factor under the lowest and close to it, and their shapes; `factor` the factors of
    A = K + near K_G. From there the loads already on, K_G phi = nu (K + near K_G) phi has nu = -1 / (lambda - near) for each factor lambda
    of the loads as stated, the largest of all in size, and nu under 1 / near for every factor of the loads reversed.
    `restarts` stops a search whose time is not the caller's to spend; a buckling analysis asks several modes, often close together in a
    wall pulled hard and sheared a little, and is let run until each is closed."""
    inverse = LinearOperator(A.shape, matvec=factor.solve, dtype=float)
    most = min(MOST_SEARCHED, A.shape[0] - 2)
    wanted = min(2 * count + 2, most)
    while True:
        try:
            nu, vectors = eigsh(G, k=wanted, M=A, Minv=inverse, which="LM", maxiter=restarts, tol=ENOUGH)
        except (RuntimeError, ArpackNoConvergence) as exc:
            raise KernelError(f"the buckling modes could not be found ({exc})") from None
        stated = nu < 0
        if stated.sum() >= count or wanted >= most:
            break
        wanted = min(2 * wanted, most)
    if not stated.any():
        raise KernelError("the buckling modes could not be found (the shell buckles, and no mode it buckles in was found)")
    return near - 1.0 / nu[stated], vectors[:, stated]
