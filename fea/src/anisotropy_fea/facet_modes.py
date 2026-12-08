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
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.linalg import ArpackNoConvergence, eigsh

from anisotropy_engine.laminate import Ply, ply_interfaces

from .facet_shell import DOFS, ELEMENT_DOFS, PICK, PLATE, FacetShell, assemble_facet, element_frames, facet_dofs, facet_links
from .membrane import GAUSS_POINTS, GAUSS_WEIGHTS
from .mesh import KernelError
from .shell import jacobians_all

MOST_MODES = 20  # the most modes one solve finds
CHUNK = 20_000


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


def section_inertia(plies: Sequence[Ply], densities_kg_m3: Sequence[float]) -> Inertia:
    """I0, I1 and I2 of a laminate (see the module), its plies listed from the bottom as the engine lists them and each one's density."""
    if len(plies) != len(densities_kg_m3):
        raise KernelError("each ply needs its density")
    z = ply_interfaces(list(plies))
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


def natural_modes(shell: FacetShell, inertias: Sequence[Inertia], held: Sequence[tuple[int, int]], count: int = 6) -> Modes:
    """The `count` lowest natural modes of the shell with the dofs in `held` ((node, dof) pairs, dof 0 to 5 in the global axes) held
    at nothing: K phi = omega^2 M phi on the free dofs, solved by shift and invert about zero (ARPACK), so the lowest come first. A shell
    that can move as a rigid body has a zero frequency and is refused, as a static solve refuses it."""
    if not 1 <= count <= MOST_MODES:
        raise KernelError(f"the number of modes must be 1 to {MOST_MODES}")
    n = shell.node_count
    size = DOFS * n
    fixed = np.array(sorted({DOFS * node + dof for node, dof in held}), dtype=int)
    if fixed.size and (fixed.min() < 0 or fixed.max() >= size):
        raise KernelError("a held dof is not a dof of the shell")
    free = np.setdiff1d(np.arange(size), fixed)
    if count >= free.size:
        raise KernelError("the shell has fewer free dofs than modes asked for")
    K = assemble_facet(shell)[free][:, free].tocsc()
    M = assemble_mass(shell, inertias)
    M_ff = M[free][:, free].tocsc()
    diagonal = K.diagonal()
    if (diagonal <= 0).any():
        node, dof = divmod(int(free[np.flatnonzero(diagonal <= 0)[0]]), DOFS)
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
    shapes = np.zeros((count, size))
    shapes[:, free] = vectors.T
    shapes = shapes.reshape(count, n, DOFS)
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
