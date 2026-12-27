"""Our laminate shell on walls in space: the flat shell's MITC4 element (`shell.py`, ADR-0053) set in each element's own axes, so that
curved walls drawn as flat facets and walls that meet at an angle are solved on the laminate's A, B, D and H (ADR-0182). Theory and the
function that computes each step: `fea/docs/theory.md`, Section 19.

Every node has six degrees of freedom in the global axes: the translations u_x, u_y, u_z and the rotations theta_x, theta_y, theta_z
about the global axes (Abaqus dofs 1 to 6). Each element works in its own axes:

- its normal e3 is the cross product of its diagonals, (x3 - x1) x (x4 - x2), so the nodes are listed counterclockwise about it;
- its x axis e1 is the laminate's reference direction (the wall's 0 degree direction) projected onto the plane normal to e3, so the
  laminate law A, B, D and H, which the engine states in the laminate's axes, applies in the element's axes as it stands; e2 = e3 x e1;
- its plane passes through the mean of its four nodes. A warped element's nodes lie at heights z_i off that plane (for the diagonals'
  normal they are +h, -h, +h, -h); each is joined to its point in the plane by a rigid link, u_plane = u_node + theta x (x_plane - x_node),
  the correction of MacNeal and of Taylor for a warped four-node element, so a rigid motion of the nodes is a rigid motion of the plane.

In its plane the element is the flat shell's: bilinear membrane and bending, MITC4 transverse shear, 2 by 2 Gauss points, with one
addition: the membrane carries the four incompatible modes of Wilson and Taylor, u and v each (1 - xi^2) and (1 - eta^2), with Taylor's
correction (Taylor, Beresford and Wilson, Int. J. Numer. Meth. Engng 10, 1976, 1211-1219), condensed out of each element. A bilinear
membrane cannot bend in its own plane without shearing, so a web bent in its plane read stiff by a tenth to a half at two elements
across; with the modes a rectangle bends in its plane exactly (ADR-0182 amendment 3). The rotation
about the normal (the drilling rotation) has no stiffness in a plate, but where walls meet at an angle it is another wall's bending
rotation, so it is tied to the in-plane rotation of the membrane by the penalty of Hughes and Brezzi (Comput. Methods Appl. Mech. Engrg.
72, 1989, 105-121): the energy DRILLING * shear_mean(A) / 2 times the square of theta_z - (v,x - u,y) / 2 over the element, at the same four
Gauss points, the rotation of the nodes' own displacements (the incompatible modes, inside the element, are not in it), with
shear_mean(A) the laminate's in-plane shear stiffness A66 averaged over every direction in its plane (`shear_mean`), so the same plies
however their zero is stated are tied alike (ADR-0182 amendment 13); an isotropic sheet's is its own A66. A rigid
rotation makes it vanish, so the element keeps exactly its six rigid motions. Beside a fold, where two elements' planes meet at more
than FOLD_DEGREES, the tie is FOLD_GRIP times the laminate's bending stiffness averaged over every direction in its plane
(`rotational_mean`) over the element's area instead (`fold_elements`): a tie of a fixed stiffness per area loosens a joint between walls
as its elements shrink, and this one holds it the same at every mesh, however the laminate's zero is stated (ADR-0182 amendment 11).

Loads are nodal forces and moments in the global axes, and pressures and tractions on elements as their consistent nodal forces.
Supports hold a node's dofs in the global axes at given values. The reactions are K u - f at the held dofs, moments included, so a
support's forces and moments come out of the solve itself. A node may be held in axes of its own instead (ADR-0169 amendment 18), as on
an edge that runs along no axis of the part: its six dofs are taken along its axes, u = R u_own with R the axes' rows turned into
columns for the displacements and again for the rotations, the solve is of R' K R on them, and its held dofs are its own. Its reaction
is R (R' (K u - f)) at those dofs, the support's force and moment turned back into the global axes.

Two walls bonded face to face (ADR-0204) are each drawn at their own mid-surface, apart by half of each laminate's thickness. A node of
the one (the tied node) lies over a point of the other's element (the tying point, at xi, eta there, with the element's bilinear
weights w_i on its four nodes), and the offset d from that point to the node joins them rigidly, as the normals of a perfectly bonded
pair stay one straight line: u_s = sum w_i (u_i + theta_i x d) and theta_s = sum w_i theta_i (`Tie`). The tied node's dofs are
eliminated: u = T u_kept, and the solve is of T' K T u_kept = T' f, so the bond carries exactly what it must and no penalty is
chosen. The reactions are T' (K u - f) at the held dofs.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix

from anisotropy_engine.failure import scaled_strength_ratios
from anisotropy_engine.laminate import Ply, abd_matrices, ply_interfaces
from anisotropy_engine.response import ply_surface_arrays

from .membrane import GAUSS_POINTS, GAUSS_WEIGHTS, SINGULAR_PIVOT_RATIO, shape_derivatives, shape_functions
from .mesh import KernelError
from .shell import factor_stiffness, first_inverted, jacobians_all, shell_rows_all
from .stopwatch import timed

DOFS = 6  # u_x, u_y, u_z, theta_x, theta_y, theta_z per node, in the global axes: Abaqus dofs 1 to 6
PLATE = 5  # the flat shell's dofs, u, v, w, theta_x, theta_y in the element's axes
ELEMENT_DOFS = 4 * DOFS
DRILLING = 0.01  # the drilling penalty per unit area, as a share of the laminate's in-plane shear stiffness averaged over every direction
# in its plane, `shear_mean(A)` (Hughes and Brezzi's gamma, G h for a homogeneous sheet, whose A66 it is). At 0.01 a flat sheet pulled in its plane reads
# the membrane kernel's stresses within 3e-5 beside a hole (A66 itself stiffened them by 2e-3), and the curved and folded checks of
# `tests/test_facet_shell.py` move by 0.3 % or less when it is ten times larger or smaller.
FOLD_DEGREES = 20.0  # a node where two elements' planes lie more than this apart is on a fold: where walls meet at an angle, not
# where a curved wall's facets turn a little (the curved checks' facets turn 11 degrees at the most at their coarsest meshes)
FOLD_GRIP = 0.01  # beta of the tie beside a fold, gamma = beta rotational_mean(D) over the element's area: a model parameter for how
# firmly a fold holds, not a numerical device (theory Section 19.3, where its sweep is)
CURVED_TIE_SHARE = 0.005  # s: inside a curved wall the tie is raised until the softening it lets go, about rotational_mean(D) k^2 / gamma
# for a wall turning k per length, is this share of what the membrane carries, gamma >= rotational_mean(D) k^2 / (s shear_mean(A)) ...
CURVED_TIE_TURN = 3.7e-4  # a: ... but never past a / turn^2 times shear_mean(A), turn the angle (rad) between an element's normal and its
# neighbour's, so a coarse facet, whose own turn the tie would hold against the membrane's rigid rotation, is not locked ...
CURVED_TIE_MOST = 0.1  # ... and never past this share of shear_mean(A), the ceiling where the curved checks stop moving (Section 19.3)
INCOMPATIBLE = True  # the membrane carries the four incompatible modes of Wilson and Taylor (`incompatible_stiffness`): a wall bent in
# its own plane is then read within 1 % with one element across it, where the bilinear membrane alone read a [+-45] web 52 % stiff
# with two (ADR-0182 amendment 3). False gives the flat kernels' bilinear membrane, element for element (`tests/test_facet_shell.py`).
TAYLOR = True  # the modes' derivatives by the Jacobian at the element's middle, scaled by det J0 / det J (Taylor's correction); False
# takes them by the Jacobian at each point, as Wilson first wrote them, which fails the patch test on a distorted element
FLAT_NORMAL = 1e-12  # an element whose diagonals' cross product is this share of the square of its longer diagonal has no plane
WARP_MOST = 0.1  # an element whose nodes lie farther off its plane than this share of its shorter diagonal is refused: too warped
CHUNK = 20_000  # elements formed at once: (CHUNK, 24, 24) doubles hold 92 MB
_G = 1.0 / np.sqrt(3.0)
IN_PLANE = ((-_G, -_G), (_G, -_G), (-_G, _G), (_G, _G))  # the 2 by 2 Gauss points, xi counted first, as the part's solve numbers them
SAME_LAW = 1e-9  # a section's A, B and D and those of the plies given for it agree to this share of their largest term


@dataclass(frozen=True)
class Laminate:
    """A section's laminate law in its own axes (ADR-0053): N = A eps + B kappa, M = B eps + D kappa, Q = H gamma, SI."""

    A: np.ndarray  # (3, 3), N/m
    B: np.ndarray  # (3, 3), N
    D: np.ndarray  # (3, 3), N m
    H: np.ndarray  # (2, 2), N/m
    # Where the plies' middle lies from the element's surface along its z, m (ADR-0169 amendment 15): A, B and D are then the plies'
    # about the element's surface, `about_surface`, and a ply's strain is eps0 + (z + offset) kappa with z from the plies' middle.
    offset: float = 0.0


def about_surface(A: np.ndarray, B: np.ndarray, D: np.ndarray, offset: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A laminate's A, B and D about a surface its middle lies `offset` from along z (m): z = z_middle + offset, so B' = B + offset A
    and D' = D + 2 offset B + offset^2 A (A is the same)."""
    return A, B + offset * A, D + 2.0 * offset * B + offset**2 * A


def at_middle(strain: np.ndarray, curvature: np.ndarray, offset: float) -> np.ndarray:
    """The membrane strain at the plies' middle from the strain at the element's surface, which the middle lies `offset` from."""
    return strain + offset * curvature if offset else strain


@dataclass(frozen=True)
class FacetShell:
    """Walls in space as four-node elements: nodes in metres, each element's nodes counterclockwise about the normal its laminate's
    z points along (out of side A), its section, and the direction its laminate's x lies along before it is projected onto it."""

    nodes: np.ndarray  # (n, 3), m
    elements: np.ndarray  # (ne, 4) node indices
    section_of: np.ndarray  # (ne,) index into `sections`
    sections: tuple[Laminate, ...]
    reference: np.ndarray  # (ne, 3) or (3,): the laminate's x direction, projected onto each element's plane
    drilling: float | None = None  # the drilling penalty's share of `shear_mean(A)` for this shell; `DRILLING` when None (the displacement study's
    # check of a part's corners solves its finest mesh with the penalty its first mesh had, `part_settle.corner_check`); beside a
    # fold the tie is FOLD_GRIP's whatever this is
    tied: np.ndarray | None = None  # (ne,) what each element keeps of its drilling tie, 1 where None: a cracked one's falls with its shear
    # stiffness (`least_shear`), or the tie would carry a load across the crack as it slides

    @property
    def node_count(self) -> int:
        return int(self.nodes.shape[0])

    @property
    def element_count(self) -> int:
        return int(self.elements.shape[0])


@dataclass(frozen=True)
class Tie:
    """A node of one wall held to a point of another's element by a rigid offset (ADR-0204): the tied node, the element's four corner
    nodes and their bilinear weights at the point, and the offset d from the point to the node (m)."""

    node: int
    masters: tuple[int, int, int, int]
    weights: tuple[float, float, float, float]
    offset: tuple[float, float, float]


def tie_transform(node_count: int, ties: Sequence[Tie]) -> tuple[csr_matrix, np.ndarray]:
    """The map u = T u_kept from the dofs kept to every dof (ADR-0204), and the kept dofs' indices: a kept dof is itself, a tied node's
    translations sum w_i (u_i + theta_i x d) and its rotations sum w_i theta_i. A tied node may not tie another, nor be tied twice."""
    size = DOFS * node_count
    tied = np.array([tie.node for tie in ties], dtype=int)
    found, counts = np.unique(tied, return_counts=True)
    if (counts > 1).any():
        raise KernelError(f"node {int(found[counts > 1][0])} is tied twice")
    is_tied = np.zeros(node_count, dtype=bool)
    is_tied[tied] = True
    for tie in ties:
        if is_tied[list(tie.masters)].any():
            raise KernelError(f"node {tie.node} is tied to a node that is itself tied: a wall bonded on is bonded on to one wall")
    kept_nodes = np.flatnonzero(~is_tied)
    kept = (DOFS * kept_nodes[:, None] + np.arange(DOFS)[None, :]).ravel()
    column = np.full(size, -1, dtype=int)
    column[kept] = np.arange(kept.size)
    rows, cols, values = list(kept), list(column[kept]), [1.0] * kept.size
    for tie in ties:
        dx, dy, dz = tie.offset
        cross = {0: ((4, dz), (5, -dy)), 1: ((5, dx), (3, -dz)), 2: ((3, dy), (4, -dx))}  # (theta x d) by component: (dof, factor)
        for master, weight in zip(tie.masters, tie.weights, strict=True):
            if weight == 0.0:
                continue
            for a in range(3):
                rows.append(DOFS * tie.node + a)
                cols.append(column[DOFS * master + a])
                values.append(weight)
                for dof, factor in cross[a]:
                    rows.append(DOFS * tie.node + a)
                    cols.append(column[DOFS * master + dof])
                    values.append(weight * factor)
            for a in range(3, 6):
                rows.append(DOFS * tie.node + a)
                cols.append(column[DOFS * master + a])
                values.append(weight)
    T = coo_matrix((values, (rows, cols)), shape=(size, kept.size)).tocsr()
    return T, kept


@dataclass(frozen=True)
class Glued:
    """A node of a wall bonded on another through an adhesive layer (F5b): the node, the element under it (its four corner nodes and
    their bilinear weights at the node's foot), the unit normal from the wall under it toward the node, the levers from each wall's
    mid-surface to the layer's middle (half the wall's thickness and half the layer's, m), the node's share of the bonded area (m^2)
    and the layer's stiffness per area across it in shear, G / t, and in peel, E / t (Pa/m). The layer is springs between its two
    faces: it passes a stress proportional to their move apart, shear along them and peel across. Each face is carried to the
    layer's middle with its wall's turn, so the two points are one point before the load and a rigid motion moves them apart by
    nothing; the layer's shear strain is their move apart over t, its own turn included."""

    node: int
    masters: tuple[int, int, int, int]
    weights: tuple[float, float, float, float]
    normal: tuple[float, float, float]
    under_half: float
    own_half: float
    area: float
    shear: float
    peel: float


def _skew(r: np.ndarray) -> np.ndarray:
    """The matrix of r x: skew(r) a = r x a."""
    return np.array([[0.0, -r[2], r[1]], [r[2], 0.0, -r[0]], [-r[1], r[0], 0.0]])


def glue_rows(glued: Glued) -> tuple[np.ndarray, np.ndarray]:
    """The move apart of a glued node's two faces, delta = B q (3 by 30), and the dofs of q: the node's six, then each corner's six.
    A point at a lever r from a mid-surface node moves as u + theta x r = u - skew(r) theta, so delta is the layer's middle carried
    from the bonded wall (lever -own_half along the normal) less the same point carried from the wall under it (lever under_half)."""
    n = np.asarray(glued.normal, dtype=float)
    B = np.zeros((3, 30))
    B[:, 0:3] = np.eye(3)
    B[:, 3:6] = -_skew(-glued.own_half * n)
    lever = -_skew(glued.under_half * n)
    for k, weight in enumerate(glued.weights):
        B[:, 6 + 6 * k: 9 + 6 * k] = -weight * np.eye(3)
        B[:, 9 + 6 * k: 12 + 6 * k] = -weight * lever
    dofs = np.concatenate([DOFS * glued.node + np.arange(DOFS)] + [DOFS * m + np.arange(DOFS) for m in glued.masters])
    return B, dofs


def glue_stiffness(glued: Glued) -> np.ndarray:
    """The layer's stiffness per area at a node in the global axes: G / t along the faces, E / t across them (3 by 3, Pa/m)."""
    n = np.asarray(glued.normal, dtype=float)
    across = np.outer(n, n)
    return glued.shear * (np.eye(3) - across) + glued.peel * across


def assemble_glue(node_count: int, glued: Sequence[Glued]) -> csr_matrix:
    """The adhesive layer's stiffness (6 n by 6 n): each glued node's B' (area k) B, the springs between its face and the face under
    it."""
    size = DOFS * node_count
    rows, cols, values = [], [], []
    for one in glued:
        B, dofs = glue_rows(one)
        K = one.area * B.T @ glue_stiffness(one) @ B
        rows.append(np.repeat(dofs, dofs.size))
        cols.append(np.tile(dofs, dofs.size))
        values.append(K.ravel())
    if not glued:
        return csr_matrix((size, size))
    return coo_matrix((np.concatenate(values), (np.concatenate(rows), np.concatenate(cols))), shape=(size, size)).tocsr()


def glue_stresses(displacement: np.ndarray, glued: Sequence[Glued]) -> np.ndarray:
    """The layer's stress at each glued node (k, 3) in the global axes, Pa: its stiffness per area times the faces' move apart. Its
    part along the normal is the peel, the rest the shear."""
    q = displacement.ravel()
    out = np.zeros((len(glued), 3))
    for k, one in enumerate(glued):
        B, dofs = glue_rows(one)
        out[k] = glue_stiffness(one) @ (B @ q[dofs])
    return out


def own_axes_transform(node_count: int, axes: Mapping[int, np.ndarray]) -> csr_matrix:
    """The map u = R u_own (6 n by 6 n, see the module): each node of `axes` (node -> (3, 3), its axes as rows, orthonormal) taken
    along its own axes, its displacements and its rotations alike; every other node along the global axes."""
    size = DOFS * node_count
    plain = np.ones(node_count, dtype=bool)
    rows, cols, values = [], [], []
    for node, turned in axes.items():
        Q = np.asarray(turned, dtype=float)
        if not 0 <= node < node_count or Q.shape != (3, 3) or not np.allclose(Q @ Q.T, np.eye(3), atol=1e-9):
            raise KernelError(f"node {node}'s own axes are not three unit directions at right angles to one another")
        plain[node] = False
        for half in (0, 3):
            base = DOFS * node + half
            for i in range(3):
                for j in range(3):
                    rows.append(base + i)
                    cols.append(base + j)
                    values.append(Q[j, i])  # u_global_i = sum over j of axis j's i-th component times u_own_j
    diagonal = (DOFS * np.flatnonzero(plain)[:, None] + np.arange(DOFS)[None, :]).ravel()
    rows, cols, values = [*rows, *diagonal], [*cols, *diagonal], [*values, *np.ones(diagonal.size)]
    return coo_matrix((values, (rows, cols)), shape=(size, size)).tocsr()


def tied_space(node_count: int, held_dofs: np.ndarray, ties: Sequence[Tie], axes: Mapping[int, np.ndarray] | None = None
               ) -> tuple[csr_matrix | None, np.ndarray, np.ndarray]:
    """The space a solve works in (ADR-0204): `tie_transform`'s T (None without ties or own axes), the kept dofs, and the held dofs'
    places among them, sorted. A tied node's dofs are not kept, so it cannot be held: the wall it is bonded to is held instead. A node
    held in `axes` of its own (see the module) is kept along them: T is then the ties' map times `own_axes_transform`'s on the dofs
    kept, and its held dofs are its own."""
    if not ties and not axes:
        return None, np.arange(DOFS * node_count), np.sort(np.asarray(held_dofs, dtype=int))
    if ties:
        T, kept = tie_transform(node_count, ties)
    else:
        T, kept = None, np.arange(DOFS * node_count)
    if axes:
        tied = {tie.node for tie in ties}
        if tied.intersection(axes):
            raise KernelError(f"node {min(tied.intersection(axes))} is tied to another wall and held in its own axes: hold the wall it is "
                              "bonded to instead")
        R = own_axes_transform(node_count, axes)[kept][:, kept]
        T = R if T is None else (T @ R).tocsr()
    position = np.full(DOFS * node_count, -1, dtype=int)
    position[kept] = np.arange(kept.size)
    held_dofs = np.asarray(held_dofs, dtype=int)
    if held_dofs.size and (position[held_dofs] < 0).any():
        raise KernelError(f"node {int(held_dofs[position[held_dofs] < 0][0]) // DOFS} is tied to another wall and held: hold the wall it "
                          "is bonded to instead")
    return T, kept, np.sort(position[held_dofs])


@dataclass(frozen=True)
class Frames:
    """Each element's axes and its corners in them: `rotation` turns a global vector into the element's axes (rows e1, e2, e3);
    `xy` are the corners projected onto its plane, `heights` their distances off it along e3 and `centre` the plane's point."""

    rotation: np.ndarray  # (ne, 3, 3)
    centre: np.ndarray  # (ne, 3), m
    xy: np.ndarray  # (ne, 4, 2), m
    heights: np.ndarray  # (ne, 4), m


@dataclass(frozen=True)
class FacetSolution:
    """What a solve returns, in SI: every node's six dofs and reactions in the global axes, and at each element's centroid its
    membrane strain, curvature, transverse shear strain and the section forces, moments and shear forces in the element's axes,
    which are its laminate's."""

    shell: FacetShell
    frames: Frames
    displacement: np.ndarray  # (n, 6), m and rad, global axes
    reaction: np.ndarray  # (n, 6), N and N m at the held dofs; zero elsewhere
    strain: np.ndarray  # (ne, 3) eps_x, eps_y, gamma_xy
    curvature: np.ndarray  # (ne, 3) kappa_x, kappa_y, kappa_xy, 1/m
    shear_strain: np.ndarray  # (ne, 2) gamma_xz, gamma_yz
    section_force: np.ndarray  # (ne, 3) N/m
    moment: np.ndarray  # (ne, 3) N
    shear_force: np.ndarray  # (ne, 2) N/m
    free_residual: float  # largest |K u - f| at a free dof


def element_frames(shell: FacetShell, elements: np.ndarray | None = None) -> Frames:
    """Each element's axes (see the module): e3 along the cross product of the diagonals, e1 the reference direction projected onto
    the plane normal to e3, e2 = e3 x e1, the plane through the mean of the corners. An element without a plane, one whose reference
    direction lies along its normal, and one too warped (`WARP_MOST`) are refused by number."""
    chosen = np.arange(shell.element_count) if elements is None else np.asarray(elements, dtype=int)
    corners = shell.nodes[shell.elements[chosen]]  # (k, 4, 3)
    diagonal_1, diagonal_2 = corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1]
    normal = np.cross(diagonal_1, diagonal_2)
    size = np.linalg.norm(normal, axis=1)
    longer = np.maximum(np.linalg.norm(diagonal_1, axis=1), np.linalg.norm(diagonal_2, axis=1))
    flat = size <= FLAT_NORMAL * longer**2
    if flat.any():
        raise KernelError(f"element {int(chosen[np.flatnonzero(flat)[0]])} has no plane: its corners lie on a line or two coincide")
    e3 = normal / size[:, None]
    reference = np.broadcast_to(np.asarray(shell.reference, dtype=float), (shell.element_count, 3))[chosen]
    along = reference - np.einsum("ki,ki->k", reference, e3)[:, None] * e3
    length = np.linalg.norm(along, axis=1)
    lies = length <= 1e-6 * np.linalg.norm(reference, axis=1)
    if lies.any():
        raise KernelError(f"element {int(chosen[np.flatnonzero(lies)[0]])}: its laminate's reference direction lies along its normal, "
                          "so it gives the element no x axis")
    e1 = along / length[:, None]
    e2 = np.cross(e3, e1)
    rotation = np.stack([e1, e2, e3], axis=1)
    centre = corners.mean(axis=1)
    local = np.einsum("kij,kaj->kai", rotation, corners - centre[:, None, :])
    shorter = np.minimum(np.linalg.norm(diagonal_1, axis=1), np.linalg.norm(diagonal_2, axis=1))
    warped = np.abs(local[:, :, 2]).max(axis=1) > WARP_MOST * shorter
    if warped.any():
        k = int(np.flatnonzero(warped)[0])
        raise KernelError(f"element {int(chosen[k])} is warped: a corner lies {np.abs(local[k, :, 2]).max():.3g} m off its plane, more than "
                          f"{WARP_MOST:g} of its shorter diagonal")
    return Frames(rotation=rotation, centre=centre, xy=local[:, :, :2].copy(), heights=local[:, :, 2].copy())


def facet_sections(shell: FacetShell, elements: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """A, B, D (k, 3, 3) and H (k, 2, 2) of the elements listed."""
    of = np.asarray(shell.section_of, dtype=int)[elements]
    return tuple(np.array([getattr(section, name) for section in shell.sections], dtype=float).reshape(len(shell.sections), size, size)[of]
                 for name, size in (("A", 3), ("B", 3), ("D", 3), ("H", 2)))


def drilling_rows_all(xy: np.ndarray, points, J: np.ndarray) -> np.ndarray:
    """B_d (points, k, 1, 24) of every element at each natural point, in the element's axes and the six-dof order: the row of
    theta_z - (v,x - u,y) / 2, so B_d u = theta_z - omega with omega the membrane's in-plane rotation."""
    k = len(xy)
    rows = np.zeros((len(points), k, 1, ELEMENT_DOFS))
    for g, (xi, eta) in enumerate(points):
        dN = np.linalg.solve(J[g], np.broadcast_to(shape_derivatives(xi, eta), (k, 2, 4)))  # rows dN/dx, dN/dy
        rows[g, :, 0, 0::DOFS] = 0.5 * dN[:, 1]
        rows[g, :, 0, 1::DOFS] = -0.5 * dN[:, 0]
        rows[g, :, 0, 5::DOFS] = shape_functions(xi, eta)
    return rows



def incompatible_rows_all(xy: np.ndarray, points, J: np.ndarray, det: np.ndarray) -> np.ndarray:
    """G (points, k, 3, 4): the membrane strain eps_x, eps_y, gamma_xy of the four incompatible modes of Wilson and Taylor,
    u = a1 (1 - xi^2) + a2 (1 - eta^2) and v = a3 (1 - xi^2) + a4 (1 - eta^2), at each natural point of every element, with Taylor's
    correction: their derivatives taken by the Jacobian J0 at the element's middle and scaled by det J0 / det J, so that over the
    element they add up to no strain and a state of constant strain is still represented exactly (the patch test). `J` and `det` are
    J (points, k, 2, 2) and det J (points, k) at the points."""
    k = len(xy)
    J0 = (shape_derivatives(0.0, 0.0) @ xy).reshape(k, 2, 2)
    det0 = np.linalg.det(J0) if k else np.zeros(0)
    G = np.zeros((len(points), k, 3, 4))
    for g, (xi, eta) in enumerate(points):
        modes = np.array([[-2.0 * xi, 0.0], [0.0, -2.0 * eta]])  # rows d/dxi, d/deta; columns the modes 1 - xi^2 and 1 - eta^2
        if TAYLOR:
            d = np.linalg.solve(J0, np.broadcast_to(modes, (k, 2, 2))) * (det0 / det[g])[:, None, None]  # rows d/dx, d/dy
        else:  # Wilson's modes as first written: by the Jacobian at the point; they fail the patch test on distorted elements
            d = np.linalg.solve(J[g], np.broadcast_to(modes, (k, 2, 2)))
        G[g, :, 0, 0:2] = d[:, 0]
        G[g, :, 1, 2:4] = d[:, 1]
        G[g, :, 2, 0:2] = d[:, 1]
        G[g, :, 2, 2:4] = d[:, 0]
    return G


def incompatible_stiffness(xy: np.ndarray, J: np.ndarray, det: np.ndarray, A: np.ndarray, B: np.ndarray, Bm: np.ndarray, Bb: np.ndarray
                           ) -> tuple[np.ndarray, np.ndarray]:
    """k_aa (k, 4, 4) and k_au (k, 4, 20) of the incompatible modes over the 2 by 2 Gauss points: the sums of w det J G^T A G and of
    w det J (G^T A B_m + G^T B B_b), the modes' strain working against the membrane strain and the curvature of the element's own
    dofs (an unsymmetric laminate's B couples them). The modes are internal to the element: a = -k_aa^-1 k_au u, so its stiffness
    is k_plate - k_au^T k_aa^-1 k_au and its membrane strain B_m u + G a (`facet_states`)."""
    points = [(float(xi), float(eta)) for xi, eta in GAUSS_POINTS]
    G = incompatible_rows_all(xy, points, J, det)
    k_aa = np.zeros((len(xy), 4, 4))
    k_au = np.zeros((len(xy), 4, 4 * PLATE))
    for g, weight in enumerate(GAUSS_WEIGHTS):
        GT = G[g].transpose(0, 2, 1)
        k_aa += (weight * det[g])[:, None, None] * (GT @ A @ G[g])
        k_au += (weight * det[g])[:, None, None] * (GT @ A @ Bm[g] + GT @ B @ Bb[g])
    return k_aa, k_au

def plate_to_element() -> np.ndarray:
    """P (20, 24): the flat shell's dofs u, v, w, theta_x, theta_y of each node picked out of the element's six."""
    P = np.zeros((4 * PLATE, ELEMENT_DOFS))
    for i in range(4):
        for d in range(PLATE):
            P[PLATE * i + d, DOFS * i + d] = 1.0
    return P


PICK = plate_to_element()


def facet_links(frames: Frames) -> np.ndarray:
    """L (k, 24, 24): the element's dofs on its plane from the nodes' dofs in the global axes, L = W T. T turns each node's
    translation and rotation into the element's axes; W is the rigid link from a node at height z off the plane to its point in the
    plane, u_plane = u - z theta_y and v_plane = v + z theta_x."""
    k = frames.rotation.shape[0]
    L = np.zeros((k, ELEMENT_DOFS, ELEMENT_DOFS))
    for i in range(4):
        for block in (0, 3):
            at = DOFS * i + block
            L[:, at:at + 3, at:at + 3] = frames.rotation
        z = frames.heights[:, i][:, None]
        row = DOFS * i
        L[:, row, DOFS * i + 3:DOFS * i + 6] -= z * frames.rotation[:, 1]  # - z theta_y, theta_y = e2 . theta
        L[:, row + 1, DOFS * i + 3:DOFS * i + 6] += z * frames.rotation[:, 0]  # + z theta_x, theta_x = e1 . theta
    return L


def rotational_mean(M: np.ndarray) -> np.ndarray:
    """A laminate stiffness's 11 term averaged over every direction in its plane, (3 M11 + 3 M22 + 2 M12 + 4 M66) / 8, of each (..., 3, 3)
    matrix: the same however the laminate's zero is stated, where M11 + M22 is not (an isotropic sheet's is its own M11)."""
    return (3.0 * M[..., 0, 0] + 3.0 * M[..., 1, 1] + 2.0 * M[..., 0, 1] + 4.0 * M[..., 2, 2]) / 8.0


def shear_mean(M: np.ndarray) -> np.ndarray:
    """A laminate stiffness's 66 term averaged over every direction in its plane, (M11 + M22 - 2 M12 + 4 M66) / 8, of each (..., 3, 3)
    matrix: the same however the laminate's zero is stated, where M66 is not (an isotropic sheet's is its own M66)."""
    return (M[..., 0, 0] + M[..., 1, 1] - 2.0 * M[..., 0, 1] + 4.0 * M[..., 2, 2]) / 8.0


def least_shear(M: np.ndarray) -> np.ndarray:
    """A laminate stiffness's 66 term along the direction in its plane where it is least, of each (..., 3, 3) matrix: what is left against
    a slide once its plies have cracked along one."""
    across, turned = M[..., 0, 0] + M[..., 1, 1] - 2.0 * M[..., 0, 1] - 4.0 * M[..., 2, 2], 4.0 * (M[..., 0, 2] - M[..., 1, 2])
    return shear_mean(M) - np.hypot(across, turned) / 8.0


def fold_elements(shell: FacetShell) -> np.ndarray:
    """(ne,) True for each element with a node where two elements' planes lie more than FOLD_DEGREES apart, whichever way their
    normals point: the elements beside a fold. At a fold one wall's rotation about its normal is the other wall's bending rotation,
    and the drilling tie is what holds the joint; a tie of a fixed stiffness per area loosens there as the elements shrink, so these
    elements take a tie that keeps its grip (Section 19.3)."""
    e3 = element_frames(shell).rotation[:, 2, :]
    elements = np.asarray(shell.elements, dtype=int)
    apart = math.cos(math.radians(FOLD_DEGREES))
    order = np.argsort(elements.ravel(), kind="stable")
    nodes, owners = elements.ravel()[order], np.repeat(np.arange(len(elements)), 4)[order]
    starts = np.flatnonzero(np.r_[True, nodes[1:] != nodes[:-1]])
    on_fold = np.zeros(shell.node_count, dtype=bool)
    for first, last in zip(starts, np.r_[starts[1:], len(nodes)]):
        if last - first > 1:
            normals = e3[owners[first:last]]
            on_fold[nodes[first]] = bool((np.abs(normals @ normals.T) < apart).any())
    return on_fold[elements].any(axis=1)


def smooth_neighbours(shell: FacetShell, e3: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Each pair of elements that share an edge and lie within FOLD_DEGREES of each other, once each: (a, b) indices."""
    elements = np.asarray(shell.elements, dtype=int)
    edges = np.sort(np.stack([elements, np.roll(elements, -1, axis=1)], axis=2).reshape(-1, 2), axis=1)
    owner = np.repeat(np.arange(len(elements)), 4)
    order = np.lexsort((edges[:, 1], edges[:, 0]))
    edges, owner = edges[order], owner[order]
    pair = np.flatnonzero((edges[1:] == edges[:-1]).all(axis=1))
    a, b = owner[pair], owner[pair + 1]
    smooth = np.abs(np.einsum("ij,ij->i", e3[a], e3[b])) >= math.cos(math.radians(FOLD_DEGREES))
    return a[smooth], b[smooth]


def element_bends(shell: FacetShell) -> tuple[np.ndarray, np.ndarray]:
    """(ne,) twice: each element's largest turn per length to an edge-neighbour across no fold, the angle between their normals over
    the distance between their centres (1/m, about the wall's curvature), and that largest angle (rad); 0 on a flat wall."""
    e3 = element_frames(shell).rotation[:, 2, :]
    a, b = smooth_neighbours(shell, e3)
    turn = np.arccos(np.clip(np.abs(np.einsum("ij,ij->i", e3[a], e3[b])), -1.0, 1.0))
    centre = shell.nodes[np.asarray(shell.elements, dtype=int)].mean(axis=1)
    rate = turn / np.linalg.norm(centre[a] - centre[b], axis=1)
    k, largest = np.zeros(shell.element_count), np.zeros(shell.element_count)
    for side in (a, b):
        np.maximum.at(k, side, rate)
        np.maximum.at(largest, side, turn)
    return k, largest


def drilling_tie(shell: FacetShell, elements: np.ndarray, A: np.ndarray, D: np.ndarray, area: np.ndarray,
                 at_fold: np.ndarray | None = None, bends: tuple[np.ndarray, np.ndarray] | None = None) -> np.ndarray:
    """gamma (k,) of the elements listed, per unit area: beside a fold (`fold_elements`; `at_fold`, which of those listed are, else found)
    FOLD_GRIP `rotational_mean(D)` over the element's area, so the fold holds the same at every mesh; elsewhere c `shear_mean(A)`, c the
    base DRILLING (the shell's own `drilling` when given) where the wall is flat, raised where it curves to rotational_mean(D) k^2 /
    (CURVED_TIE_SHARE shear_mean(A)) but never past CURVED_TIE_TURN / turn^2 nor CURVED_TIE_MOST, nor below the base (Section 19.3;
    k and turn from `element_bends`, `bends` the whole shell's when given, else found). Away from a fold an element keeps `shell.tied` of it."""
    base = DRILLING if shell.drilling is None else shell.drilling
    k, turn = (element_bends(shell) if bends is None else bends)
    k, turn = k[elements], turn[elements]
    need = rotational_mean(D) * k**2 / (CURVED_TIE_SHARE * shear_mean(A))
    share = np.maximum(base, np.minimum(need, np.minimum(CURVED_TIE_MOST, CURVED_TIE_TURN / np.maximum(turn, 1e-12) ** 2)))
    gamma = share * shear_mean(A) if shell.tied is None else share * shear_mean(A) * shell.tied[elements]
    at_fold = fold_elements(shell)[elements] if at_fold is None else np.asarray(at_fold, dtype=bool)
    return np.where(at_fold, FOLD_GRIP * rotational_mean(D) / area, gamma) if at_fold.any() else gamma


def tie_softening(solution: FacetSolution) -> np.ndarray:
    """The energy each element's tie lets go where its wall's normal turns (theory Section 19.3), twice the strain energy's own measure
    (J), so its sum over twice the part's strain energy estimates how much larger the displacement reads than with a firm tie. A free
    drilling rotation theta_n adds theta_n beta to the element's curvature, beta = (b12, -b12, b22 - b11) from the wall's curvature b in
    the element's axes; the tie gamma (`drilling_tie`) then lets go (beta . M)^2 / (gamma + beta^T D beta) of it per unit area, nothing
    where the wall turns alike every way (a sphere) or bends only along its curve. b is found from each element's edge-neighbours,
    dn = -b dr from the turn of their normals over the distance between their centres in the element's plane (least squares), a
    neighbour across a fold left out: a fold's joint is the fold's grip's own question."""
    shell, frames = solution.shell, solution.frames
    elements = np.asarray(shell.elements, dtype=int)
    count = len(elements)
    e3 = frames.rotation[:, 2, :]
    centre = shell.nodes[elements].mean(axis=1)
    a, b = smooth_neighbours(shell, e3)
    a, b = np.r_[a, b], np.r_[b, a]  # each element and a neighbour, both ways
    turned = np.where((np.einsum("ij,ij->i", e3[b], e3[a]) < 0.0)[:, None], -e3[b], e3[b])
    dn = np.einsum("kij,kj->ki", frames.rotation[a], turned - e3[a])[:, :2]
    dr = np.einsum("kij,kj->ki", frames.rotation[a], centre[b] - centre[a])[:, :2]
    rows = np.zeros((len(a), 2, 3))  # dn = -b dr in the unknowns (b11, b12, b22)
    rows[:, 0, 0], rows[:, 0, 1], rows[:, 1, 1], rows[:, 1, 2] = dr[:, 0], dr[:, 1], dr[:, 0], dr[:, 1]
    normal = np.zeros((count, 3, 3))
    right = np.zeros((count, 3))
    np.add.at(normal, a, np.einsum("kri,krj->kij", rows, rows))
    np.add.at(right, a, np.einsum("kri,kr->ki", rows, -dn))
    b11, b12, b22 = np.einsum("kij,kj->ki", np.linalg.pinv(normal), right).T
    beta = np.stack([b12, -b12, b22 - b11], axis=1)
    A, _, D, _ = facet_sections(shell, np.arange(count))
    J, det = jacobians_all(frames.xy, [(float(xi), float(eta)) for xi, eta in GAUSS_POINTS])
    area = sum(weight * det[g] for g, weight in enumerate(GAUSS_WEIGHTS))
    gamma = drilling_tie(shell, np.arange(count), A, D, area)
    return (np.einsum("ki,ki->k", beta, solution.moment) ** 2 / (gamma + np.einsum("ki,kij,kj->k", beta, D, beta)) * area)


def tie_share(solution: FacetSolution, drilling: float) -> float:
    """How much a firmer drilling tie can move a solution, with no solve (Section 20.11): eta = sqrt(u^T dK u / u^T K u), dK the
    stiffness the tie gains when its share of `shear_mean(A)` rises from the solution's own to `drilling` (`drilling_tie`: nothing
    beside a fold, whose grip is its own), K the elements' stiffness as solved. The shell solved again with the firmer tie under the
    same loads moves by du = -(K + dK)^-1 dK u, and since K + dK is no smaller than K or dK, du^T K du <= u^T dK u: eta bounds du
    over u in the energy norm. It is zero where every element's rotation about its normal already equals its membrane's rotation,
    theta_z = (v,x - u,y) / 2, as on a flat part bent out of its plane, where the tie holds nothing."""
    shell, frames = solution.shell, solution.frames
    elements = np.arange(shell.element_count)
    points = [(float(xi), float(eta)) for xi, eta in GAUSS_POINTS]
    J, det = jacobians_all(frames.xy, points)
    A, _, D, _ = facet_sections(shell, elements)
    area = sum(weight * det[g] for g, weight in enumerate(GAUSS_WEIGHTS))
    at_fold, bends = fold_elements(shell), element_bends(shell)
    firmer = FacetShell(nodes=shell.nodes, elements=shell.elements, section_of=shell.section_of, sections=shell.sections,
                        reference=shell.reference, drilling=drilling)
    gained = drilling_tie(firmer, elements, A, D, area, at_fold, bends) - drilling_tie(shell, elements, A, D, area, at_fold, bends)
    u = solution.displacement[np.asarray(shell.elements, dtype=int)].reshape(len(elements), ELEMENT_DOFS)
    whole = float(np.einsum("ki,kij,kj->", u, element_stiffness_facet(shell, elements, frames, at_fold, bends), u))
    if whole <= 0.0:
        return 0.0
    local = np.einsum("kij,kj->ki", facet_links(frames), u)
    Bd = drilling_rows_all(frames.xy, points, J)
    tie = sum(float(((weight * det[g] * gained) * np.einsum("kj,kj->k", Bd[g][:, 0, :], local) ** 2).sum())
              for g, weight in enumerate(GAUSS_WEIGHTS))
    return math.sqrt(max(tie, 0.0) / whole)


def element_stiffness_facet(shell: FacetShell, elements: np.ndarray, frames: Frames, at_fold: np.ndarray | None = None,
                            bends: tuple[np.ndarray, np.ndarray] | None = None) -> np.ndarray:
    """k (k, 24, 24) in the global axes: L^T (P^T k_plate P + k_drill) L, with k_plate the flat shell's stiffness on the element's
    corners in its plane (`shell.shell_rows_all`, the operations of `shell.element_stiffness_shell`) less the incompatible modes'
    k_au^T k_aa^-1 k_au (`incompatible_stiffness`), and k_drill the sum over the Gauss points of w det J gamma B_d^T B_d
    (`drilling_rows_all`): gamma is `drilling_tie`'s, `at_fold` and `bends` passed on to it."""
    points = [(float(xi), float(eta)) for xi, eta in GAUSS_POINTS]
    J, det = jacobians_all(frames.xy, points)
    inverted = first_inverted(det)
    if inverted is not None:
        raise KernelError(f"element {int(elements[inverted[0]])} has det J <= 0 in its plane: its nodes are not listed counterclockwise "
                          "about its normal, or it is folded")
    A, B, D, H = facet_sections(shell, elements)
    Bm, Bb, Bs = shell_rows_all(frames.xy, points, J)
    Bd = drilling_rows_all(frames.xy, points, J)
    gamma = drilling_tie(shell, elements, A, D, sum(weight * det[g] for g, weight in enumerate(GAUSS_WEIGHTS)), at_fold, bends)
    k_plate = np.zeros((len(elements), 4 * PLATE, 4 * PLATE))
    k_drill = np.zeros((len(elements), ELEMENT_DOFS, ELEMENT_DOFS))
    for g, weight in enumerate(GAUSS_WEIGHTS):
        m, b, s, d = Bm[g], Bb[g], Bs[g], Bd[g]
        mT, bT, sT, dT = (x.transpose(0, 2, 1) for x in (m, b, s, d))
        k_plate += (weight * det[g])[:, None, None] * (mT @ A @ m + mT @ B @ b + bT @ B @ m + bT @ D @ b + sT @ H @ s)
        k_drill += (weight * det[g] * gamma)[:, None, None] * (dT @ d)
    if INCOMPATIBLE:
        k_aa, k_au = incompatible_stiffness(frames.xy, J, det, A, B, Bm, Bb)
        k_plate -= k_au.transpose(0, 2, 1) @ np.linalg.solve(k_aa, k_au)
    k_local = PICK.T @ k_plate @ PICK + k_drill
    L = facet_links(frames)
    return L.transpose(0, 2, 1) @ k_local @ L


def facet_dofs(elements: np.ndarray) -> np.ndarray:
    """The global dofs of each element (k, 24): the six of its first node, then of the next."""
    return (np.repeat(DOFS * np.asarray(elements, dtype=int), DOFS, axis=1) + np.tile(np.arange(DOFS), 4)).astype(int)


def assemble_facet(shell: FacetShell) -> csr_matrix:
    """The global stiffness (6 n by 6 n), the elements formed and scattered `CHUNK` at a time."""
    size = DOFS * shell.node_count
    K = csr_matrix((size, size))
    folds, bends = fold_elements(shell), element_bends(shell)
    for start in range(0, shell.element_count, CHUNK):
        chosen = np.arange(start, min(start + CHUNK, shell.element_count))
        k = element_stiffness_facet(shell, chosen, element_frames(shell, chosen), folds[chosen], bends)
        r = facet_dofs(shell.elements[chosen])
        rows = np.repeat(r, ELEMENT_DOFS, axis=1).ravel()
        cols = np.tile(r, (1, ELEMENT_DOFS)).ravel()
        K = K + coo_matrix((k.ravel(), (rows, cols)), shape=(size, size)).tocsr()
    return K


def facet_traction_loads(shell: FacetShell, traction: np.ndarray) -> np.ndarray:
    """The consistent nodal forces (n, 6) of a uniform force per unit area on each element, `traction` (ne, 3) in N/m^2 and the global
    axes, over the element's plane: f_i = t sum_g w_g det J_g N_i(xi_g, eta_g). No moments: the plane's points are the corners'."""
    traction = np.asarray(traction, dtype=float)
    out = np.zeros((shell.node_count, DOFS))
    chosen = np.flatnonzero(np.abs(traction).sum(axis=1) > 0.0)
    if not chosen.size:
        return out
    frames = element_frames(shell, chosen)
    points = [(float(xi), float(eta)) for xi, eta in GAUSS_POINTS]
    _, det = jacobians_all(frames.xy, points)
    weights = np.zeros((len(chosen), 4))
    for g, weight in enumerate(GAUSS_WEIGHTS):
        weights += (weight * det[g])[:, None] * shape_functions(*points[g])[None, :]
    for i in range(4):
        np.add.at(out[:, :3], shell.elements[chosen, i], weights[:, i, None] * traction[chosen])
    return out


def facet_pressure_loads(shell: FacetShell, pressure: np.ndarray) -> np.ndarray:
    """The consistent nodal forces (n, 6) of a uniform pressure on each element, `pressure` (ne,) in Pa: positive presses on the face
    its normal points out of, pushing against the normal, as the flat shell's pressure does (`shell.pressure_loads`, ADR-0053)."""
    pressure = np.asarray(pressure, dtype=float)
    traction = np.zeros((shell.element_count, 3))
    chosen = np.flatnonzero(pressure)
    if chosen.size:
        traction[chosen] = -pressure[chosen, None] * element_frames(shell, chosen).rotation[:, 2]
    return facet_traction_loads(shell, traction)


def facet_states(shell: FacetShell, displacement: np.ndarray, points=((0.0, 0.0),), frames: Frames | None = None
                   ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Membrane strain (ne, p, 3), curvature (ne, p, 3) and transverse shear strain (ne, p, 2) at each natural point of every element, in
    its axes, from the nodes' six dofs in the global axes: the flat shell's rows on the element's dofs in its plane, L u, and the
    membrane strain of its incompatible modes, G a with a = -k_aa^-1 k_au (P L u) (`incompatible_stiffness`)."""
    frames = element_frames(shell) if frames is None else frames
    points = [(float(xi), float(eta)) for xi, eta in points]
    J, det = jacobians_all(frames.xy, points)
    Bm, Bb, Bs = shell_rows_all(frames.xy, points, J)
    u = np.asarray(displacement)[shell.elements].reshape(shell.element_count, ELEMENT_DOFS, 1)
    plane = PICK @ (facet_links(frames) @ u)  # (ne, 20, 1)
    stack = lambda rows: np.stack([(rows[g] @ plane)[:, :, 0] for g in range(len(points))], axis=1)  # noqa: E731
    strain = stack(Bm)
    if INCOMPATIBLE and shell.element_count:  # the modes' share, a = -k_aa^-1 k_au u, from the Gauss points' sums
        gauss = [(float(xi), float(eta)) for xi, eta in GAUSS_POINTS]
        J_g, det_g = jacobians_all(frames.xy, gauss)
        Bm_g, Bb_g, _ = shell_rows_all(frames.xy, gauss, J_g)
        A, B, _, _ = facet_sections(shell, np.arange(shell.element_count))
        k_aa, k_au = incompatible_stiffness(frames.xy, J_g, det_g, A, B, Bm_g, Bb_g)
        modes = -np.linalg.solve(k_aa, k_au @ plane)  # (ne, 4, 1)
        G = incompatible_rows_all(frames.xy, points, J, det)
        strain = strain + np.stack([(G[g] @ modes)[:, :, 0] for g in range(len(points))], axis=1)
    return strain, stack(Bb), stack(Bs)


def solve_facet(shell: FacetShell, held: dict[tuple[int, int], float], forces: np.ndarray | None = None, pressure: np.ndarray | None = None,
                traction: np.ndarray | None = None, ties: Sequence[Tie] = (), glued: Sequence[Glued] = (),
                axes: Mapping[int, np.ndarray] | None = None, added: csr_matrix | None = None) -> FacetSolution:
    """Every node's displacements and rotations and the reactions, and every element's strains and section forces at its centroid.
    `held` maps (node, dof) to the value it is held at, dof 0 to 5 in the global axes (u_x, u_y, u_z, theta_x, theta_y, theta_z), or
    in the node's own axes where `axes` gives them (node -> (3, 3), its axes as rows; see the module); `forces` (n, 6) are nodal forces
    (N) and moments (N m) in the global axes; `pressure` (ne,) and `traction` (ne, 3) are as `facet_pressure_loads` and
    `facet_traction_loads` take them; `ties` bond nodes of one wall to another's elements (`Tie`), and a tied node may not be held;
    `glued` bond them through an adhesive layer (`Glued`). `added` (6 n, 6 n) is a stiffness of the caller's own put beside the shell's,
    such as the pull of the walls' own loads as they deflect (`facet_modes.assemble_geometric`, ADR-0237); where the two together no
    longer hold the shell in place, it is refused. A shell that can move as a rigid body is refused."""
    n = shell.node_count
    f = np.zeros((n, DOFS)) if forces is None else np.array(forces, dtype=float).reshape(n, DOFS)
    if pressure is not None:
        f += facet_pressure_loads(shell, pressure)
    if traction is not None:
        f += facet_traction_loads(shell, traction)
    return solve_facet_many(shell, [(held, f)], ties, glued, axes, added)[0]


def solve_facet_many(shell: FacetShell, loads: Sequence[tuple[dict[tuple[int, int], float], np.ndarray]], ties: Sequence[Tie] = (),
                     glued: Sequence[Glued] = (), axes: Mapping[int, np.ndarray] | None = None, added: csr_matrix | None = None
                     ) -> list[FacetSolution]:
    """`solve_facet` for several loadings of one shell held at the same freedoms, its stiffness assembled and factored once (a setup's
    load cases, ADR-0169 amendment 13): each loading its held values (the same (node, dof) keys, each loading's own values) and its
    nodal forces and moments (n, 6); `axes`, the nodes held in their own, and `added`, as `solve_facet` takes them."""
    n = shell.node_count
    if not loads:
        return []
    keys = list(loads[0][0])
    if any(set(held) != set(keys) for held, _ in loads):
        raise KernelError("the loadings of one solve hold the same dofs")
    attached = np.zeros(n, dtype=bool)
    attached[shell.elements.ravel()] = True
    if not attached.all():
        raise KernelError(f"node {int(np.flatnonzero(~attached)[0])} belongs to no element")
    with timed("assemble_s"):
        K_all = assemble_facet(shell)
    if glued:
        K_all = K_all + assemble_glue(n, glued)
    if added is not None:
        K_all = K_all + added
    size = DOFS * n
    held_dofs = np.array(sorted(DOFS * node + dof for node, dof in keys), dtype=int)
    if held_dofs.size and (held_dofs.min() < 0 or held_dofs.max() >= size or any(not 0 <= dof < DOFS for _, dof in keys)):
        raise KernelError("a held dof is not a dof of the shell")
    T, kept, fixed = tied_space(n, held_dofs, ties, axes)
    K = (T.T @ K_all @ T).tocsr() if T is not None else K_all  # the tied nodes' dofs eliminated (ADR-0204): T' K T on the dofs kept
    size_kept = kept.size
    free = np.setdiff1d(np.arange(size_kept), fixed)
    factor = scale = None
    if free.size:
        K_ff = K[free][:, free].tocsc()
        diagonal = K_ff.diagonal()
        if (diagonal <= 0.0).any():
            at = int(free[np.flatnonzero(diagonal <= 0.0)[0]])
            node, dof = divmod(int(kept[at]) if T is not None else at, DOFS)
            raise KernelError(f"node {node} dof {dof + 1} has no stiffness; a wall can move as a rigid body. Hold it somewhere")
        # Translations (N/m) and rotations (N m) differ by the square of a length, so each dof is scaled by its own stiffness before the
        # factors are taken: their pivots then measure how near the free part is to a rigid motion, whatever the units.
        scale = 1.0 / np.sqrt(diagonal)
        scaled = (K_ff.multiply(scale[:, None]).multiply(scale[None, :])).tocsc()
        try:
            with timed("equation_solve_s"):
                factor = factor_stiffness(scaled)
        except RuntimeError as exc:
            raise KernelError(f"the stiffness matrix is singular ({exc}); a wall can move as a rigid body. Hold it somewhere") from None
        pivots = factor.pivots
        if added is not None and factor.negative:
            raise KernelError("the shell buckles under the loads it carries: its stiffness with their pull is not positive")
        if pivots.min() <= SINGULAR_PIVOT_RATIO * pivots.max():
            raise KernelError(f"the stiffness matrix is singular to working precision (smallest scaled pivot {pivots.min():.2g} against "
                              f"{pivots.max():.2g}); a wall can move as a rigid body. Hold it somewhere")
        K_fixed = K[free][:, fixed]
    frames = element_frames(shell)
    A, B, D, H = facet_sections(shell, np.arange(shell.element_count))
    on = lambda stiffness, values: (stiffness @ values[:, :, None])[:, :, 0]  # noqa: E731
    out = []
    for held, f in loads:
        load_all = np.asarray(f, dtype=float).reshape(n, DOFS).ravel()
        load = T.T @ load_all if T is not None else load_all
        values = np.array([held[(int(kept[r]) // DOFS, int(kept[r]) % DOFS)] for r in fixed], dtype=float)
        u = np.zeros(size_kept)
        u[fixed] = values
        if free.size:
            rhs = load[free] - (K_fixed @ values if fixed.size else 0.0)
            with timed("equation_solve_s"):
                u_free = scale * factor.solve(scale * rhs)
            if not np.all(np.isfinite(u_free)):
                raise KernelError("the solve produced non-finite displacements; the stiffness matrix is singular or badly scaled")
            u[free] = u_free
        residual = K @ u - load
        reaction = np.zeros(size)
        if T is not None:
            reaction[kept[fixed]] = residual[fixed]  # T' (K u - f): the held node's share of what it carries for the nodes tied to it
            if axes:  # in a node's own axes, turned back into the global axes (see the module)
                reaction[kept] = own_axes_transform(n, axes)[kept][:, kept] @ reaction[kept]
            u = T @ u
        else:
            reaction[fixed] = residual[fixed]
        displacement = u.reshape(n, DOFS)
        strain, curvature, shear = (state[:, 0] for state in facet_states(shell, displacement, frames=frames))
        out.append(FacetSolution(shell=shell, frames=frames, displacement=displacement, reaction=reaction.reshape(n, DOFS), strain=strain,
                                 curvature=curvature, shear_strain=shear, section_force=on(A, strain) + on(B, curvature),
                                 moment=on(B, strain) + on(D, curvature), shear_force=on(H, shear),
                                 free_residual=float(np.abs(residual[free]).max()) if free.size else 0.0))
    return out


def combined_solution(solutions: Sequence[FacetSolution], factors: Sequence[float]) -> FacetSolution:
    """The solution of the loadings times their factors, summed (a linear solve's, ADR-0169 amendment 13): every field linear in the
    loads summed alike; the residual the largest of theirs times their factors' sizes, a bound on the sum's."""
    first = solutions[0]
    total = lambda name: sum(f * getattr(s, name) for s, f in zip(solutions, factors, strict=True))  # noqa: E731
    return FacetSolution(shell=first.shell, frames=first.frames, displacement=total("displacement"), reaction=total("reaction"),
                         strain=total("strain"), curvature=total("curvature"), shear_strain=total("shear_strain"),
                         section_force=total("section_force"), moment=total("moment"), shear_force=total("shear_force"),
                         free_residual=float(sum(abs(f) * s.free_residual for s, f in zip(solutions, factors, strict=True))))


FIT_RANK = 1e-6  # a patch's element centres span its plane when the least eigenvalue of their scaled normal matrix is above this


def _turned(value: np.ndarray, cosine: np.ndarray, sine: np.ndarray) -> np.ndarray:
    """Curvatures (k, 3), kappa_xy the engineering twist, in axes turned by the angle whose cosine and sine are given."""
    c2, s2, cs = cosine**2, sine**2, cosine * sine
    x, y, xy = value[:, 0], value[:, 1], value[:, 2]
    return np.column_stack([c2 * x + s2 * y + cs * xy, s2 * x + c2 * y - cs * xy, 2 * cs * (y - x) + (c2 - s2) * xy])


def recovered_curvature(solution: FacetSolution, patch_of: np.ndarray | None = None) -> np.ndarray:
    """Each element's curvature at its four corners, recovered (ne, 4, 3), in its axes: Zienkiewicz and Zhu's superconvergent patch
    recovery (Int. J. Numer. Meth. Engng 33, 1992, 1331-1364) of the elements' curvature at their middles. The bilinear element's
    curvature along x does not change along x (and along y not along y), so read at a Gauss point it is the element's middle value, a
    moment that changes along a wall read half an element off; at the middle it is read best. Every node's patch, the elements of one
    laminate and one `patch_of` label (a wall) that meet there, is fitted with a plane through their middles' values by least squares,
    each component apart, in the patch's own axes, each value turned into them; the plane's value at the node, turned back into each
    element's axes, is the node's. A node whose patch's middles do not span a plane, on a free edge or a support, takes the mean of the
    planes of its neighbours' patches that do, carried to it; where none does, a line through its patch's middles if they lie on one,
    and their mean if not. A curvature linear in space is recovered exactly. Theory Section 19.8."""
    shell, frames = solution.shell, solution.frames
    ne = shell.element_count
    label = np.zeros(ne, dtype=np.int64) if patch_of is None else np.asarray(patch_of, dtype=np.int64)
    corner_nodes = shell.elements[:, :4]  # (ne, 4)
    keys = np.column_stack([corner_nodes.ravel(), np.repeat(label, 4), np.repeat(np.asarray(shell.section_of, dtype=np.int64), 4)])
    patches, patch = np.unique(keys, axis=0, return_inverse=True)
    patch = patch.ravel().reshape(ne, 4)
    count = len(patches)
    node_at = shell.nodes[patches[:, 0]]  # (P, 3)
    middle = shell.nodes[corner_nodes].mean(axis=1)  # (ne, 3): the bilinear element's (0, 0)
    value = np.asarray(solution.curvature, dtype=float)  # (ne, 3) at the middles
    # each patch's axes: its elements' normals added up, and their x axes projected onto that plane
    e3 = np.zeros((count, 3))
    np.add.at(e3, patch.ravel(), np.repeat(frames.rotation[:, 2], 4, axis=0))
    e3 /= np.linalg.norm(e3, axis=1, keepdims=True)
    e1 = np.zeros((count, 3))
    np.add.at(e1, patch.ravel(), np.repeat(frames.rotation[:, 0], 4, axis=0))
    e1 -= (e1 * e3).sum(axis=1, keepdims=True) * e3
    e1 /= np.linalg.norm(e1, axis=1, keepdims=True)
    e2 = np.cross(e3, e1)
    # the patches' least-squares planes: rows [1, dx / h, dy / h] of each element middle in the patch's axes, h the element's size
    owner = patch.ravel()
    element = np.repeat(np.arange(ne), 4)
    offset = middle[element] - node_at[owner]
    size = np.sqrt(np.zeros(count) + 1e-300)
    np.maximum.at(size, owner, np.linalg.norm(offset, axis=1))
    scaled = size[owner]
    rows = np.column_stack([np.ones(len(owner)), (offset * e1[owner]).sum(axis=1) / scaled, (offset * e2[owner]).sum(axis=1) / scaled])
    # each member's curvature in its patch's axes: the element's x axis lies at angle phi from the patch's in the patch's plane
    cosine, sine = (frames.rotation[element, 0] * e1[owner]).sum(axis=1), (frames.rotation[element, 0] * e2[owner]).sum(axis=1)
    turn = np.hypot(cosine, sine)
    cosine, sine = cosine / turn, sine / turn
    member_value = _turned(value[element], cosine, -sine)
    normal = np.zeros((count, 3, 3))
    np.add.at(normal, owner, rows[:, :, None] * rows[:, None, :])
    right = np.zeros((count, 3, 3))
    np.add.at(right, owner, rows[:, :, None] * member_value[:, None, :])
    members = np.bincount(owner, minlength=count)
    spans = (members >= 3) & (np.linalg.eigvalsh(normal)[:, 0] > FIT_RANK * members)
    coefficients = np.zeros((count, 3, 3))  # [a, b, c] by component, in units of the patch's own h
    if spans.any():
        coefficients[spans] = np.linalg.solve(normal[spans], right[spans])
    recovered = np.full((count, 3), np.nan)
    recovered[spans] = coefficients[spans, 0]
    # a node whose patch does not span a plane: its neighbours' planes carried to it, each neighbour patch once
    near = np.unique(np.column_stack([np.repeat(patch, 4, axis=1).ravel(), np.tile(patch, (1, 4)).ravel()]), axis=0)
    near = near[(near[:, 0] != near[:, 1]) & ~spans[near[:, 0]] & spans[near[:, 1]]]
    if near.size:
        to, by = near[:, 0], near[:, 1]
        step = node_at[to] - node_at[by]
        carried = (coefficients[by, 0] + ((step * e1[by]).sum(axis=1) / size[by])[:, None] * coefficients[by, 1]
                   + ((step * e2[by]).sum(axis=1) / size[by])[:, None] * coefficients[by, 2])
        across_c, across_s = (e1[by] * e1[to]).sum(axis=1), (e1[by] * e2[to]).sum(axis=1)
        across = np.hypot(across_c, across_s)
        carried = _turned(carried, across_c / across, -across_s / across)
        total = np.zeros((count, 3))
        np.add.at(total, to, carried)
        reached = np.bincount(to, minlength=count)
        fill = reached > 0
        recovered[fill] = total[fill] / reached[fill, None]
    # still none: a line through the patch's middles when they lie on one, else their mean
    for p in np.flatnonzero(np.isnan(recovered[:, 0])):
        mine = owner == p
        chosen, own = element[mine], member_value[mine]
        along = middle[chosen] - node_at[p]
        mean = own.mean(axis=0)
        if len(chosen) >= 2:
            direction = along[-1] - along[0]
            length = float(np.linalg.norm(direction))
            if length > 1e-9 * max(float(size[p]), 1e-300):
                design = np.column_stack([np.ones(len(chosen)), along @ (direction / length) / length])
                fit, *_ = np.linalg.lstsq(design, own, rcond=None)
                recovered[p] = fit[0]
                continue
        recovered[p] = mean
    return _turned(recovered[owner], cosine, sine).reshape(ne, 4, 3)


@dataclass(frozen=True)
class PlyFaces:
    """Both faces of every ply under each in-plane point of every element, one row each, in the order element, point, ply, face:
    the element; the point (0 to 3 for `IN_PLANE`); the ply, counted from the element's bottom face (the side its normal points away
    from) as the engine counts it; the face (0 bottom, 1 top); its height along the normal from the mid-surface (m); where it lies
    (m); and its stress in the ply's fibre axes [sigma1, sigma2, tau12] (Pa)."""

    element: np.ndarray
    point: np.ndarray
    ply: np.ndarray
    face: np.ndarray
    height: np.ndarray
    place: np.ndarray
    stress_12: np.ndarray


def facet_ply_faces(solution: FacetSolution, plies: Sequence[list[Ply]], points=IN_PLANE, elements: np.ndarray | None = None,
                    corner_curvature: np.ndarray | None = None) -> PlyFaces:
    """Each ply's stress on both its faces at each point of every element (`PlyFaces`): the element's membrane strain and curvature
    there, in its axes, which are its laminate's (`facet_states`), put through its section's plies by the engine
    (`ply_surface_arrays`, the operations of `ply_surfaces`): eps(z) = eps0 + z kappa, sigma = Qbar eps, turned into each ply's fibre
    axes. `plies[s]` are section s's engine plies, bottom first; a list whose A, B and D are not the section's is refused, so a
    stress is never read on another laminate than the one solved. `elements`, when given, are the only elements read; the faces
    still carry the shell's own element numbers. `corner_curvature`, (ne, 4, 3) for every element of the shell, gives the curvature
    at each point by the element's shape functions from its corners' instead of the element's own (`recovered_curvature`)."""
    shell, frames = solution.shell, solution.frames
    chosen = None
    if elements is not None:
        chosen = np.unique(np.asarray(elements, dtype=np.int64))
        reference = np.broadcast_to(np.asarray(shell.reference, dtype=float), (shell.element_count, 3))[chosen]
        shell = FacetShell(shell.nodes, shell.elements[chosen], np.asarray(shell.section_of)[chosen], shell.sections, reference)
        frames = element_frames(shell)
    if len(plies) != len(shell.sections):
        raise KernelError(f"{len(plies)} ply lists for {len(shell.sections)} sections")
    for s, (section, stack) in enumerate(zip(shell.sections, plies)):
        A, B, D = about_surface(*abd_matrices(list(stack)), section.offset)
        scale = max(float(np.abs(section.A).max()), 1e-300)
        length = max(float(np.sqrt(np.abs(section.D).max() / scale)), 1e-300)  # a length that makes B and D comparable with A
        if (np.abs(A - section.A).max() > SAME_LAW * scale or np.abs(B - section.B).max() > SAME_LAW * scale * length
                or np.abs(D - section.D).max() > SAME_LAW * scale * length**2):
            raise KernelError(f"section {s}: the plies given are not the laminate it was solved with")
    points = [(float(xi), float(eta)) for xi, eta in points]
    strain, curvature, _ = facet_states(shell, solution.displacement, points, frames)  # (ne, p, 3)
    weights = np.array([shape_functions(xi, eta) for xi, eta in points])  # (p, 4)
    if corner_curvature is not None:
        corners = np.asarray(corner_curvature, dtype=float)
        curvature = np.einsum("pa,kai->kpi", weights, corners if chosen is None else corners[chosen])
    middle = np.einsum("pa,kai->kpi", weights, shell.nodes[shell.elements])
    normal = frames.rotation[:, 2]
    rows = []
    section_of = np.asarray(shell.section_of, dtype=int)
    for s, stack in enumerate(plies):
        members = np.flatnonzero(section_of == s)
        if not members.size:
            continue
        count, n = len(stack), members.size * len(points)
        offset = shell.sections[s].offset
        kappa = curvature[members].reshape(n, 3)
        _, _, _, stress_12 = ply_surface_arrays(list(stack), at_middle(strain[members].reshape(n, 3), kappa, offset), kappa)
        z = ply_interfaces(list(stack))
        element = np.repeat(members, len(points) * count * 2)
        point = np.tile(np.repeat(np.arange(len(points)), count * 2), members.size)
        ply = np.tile(np.repeat(np.arange(count), 2), n)
        face = np.tile([0, 1], n * count)
        height = z[ply + face]
        place = middle[element, point] + (height + offset)[:, None] * normal[element]
        rows.append((element, point, ply, face, height, place, stress_12.reshape(n * count * 2, 3)))
    if not rows:
        return PlyFaces(*(np.zeros(0, dtype=int) for _ in range(4)), np.zeros(0), np.zeros((0, 3)), np.zeros((0, 3)))
    columns = [np.concatenate(column) for column in zip(*rows)]
    order = np.lexsort((columns[3], columns[2], columns[1], columns[0]))
    if chosen is not None:
        columns[0] = chosen[columns[0]]
    return PlyFaces(*(column[order] for column in columns))


def facet_strength_ratios(faces: PlyFaces, solution: FacetSolution, plies: Sequence[list[Ply]], criterion: str = "max_stress",
                          f12_star: float | None = None) -> np.ndarray:
    """Each face's strength ratio R, the factor every load may be multiplied by before the criterion is reached, by the engine
    (`scaled_strength_ratios`), material by material. A ply whose material states no strengths has none: its faces get infinity."""
    section = np.asarray(solution.shell.section_of, dtype=int)[faces.element]
    material = [plies[s][k].material for s, k in zip(section.tolist(), faces.ply.tolist())]
    ratio = np.full(len(material), np.inf)
    kinds: dict[int, list[int]] = {}
    for row, lamina in enumerate(material):
        kinds.setdefault(id(lamina), []).append(row)
    for chosen in kinds.values():
        lamina = material[chosen[0]]
        if lamina.strengths is not None:
            ratio[chosen], _ = scaled_strength_ratios(criterion, lamina, faces.stress_12[chosen], f12_star, with_modes=False)
    return ratio
