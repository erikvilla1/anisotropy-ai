"""Ply stresses in material axes and first-ply failure, per element, through the engine (ADR-0029, chunk 3; faces since ADR-0053).

A membrane state has no curvature, so every ply of an element carries the same strain and the engine's `ply_surfaces` with zero
curvature gives each ply's strain and stress in laminate and material axes; the bottom and top faces are equal and one value per
ply is kept. A shell state carries a curvature too, so each ply's strain varies through its thickness and both faces are kept, the
bottom face first. The strength ratio of each ply, or of each face, comes from the engine's criterion dispatcher, so the four
criteria mean exactly what they mean in a laminate analysis. The problem is linear, so the smallest ratio over the mesh is the factor
on the applied displacement or load at which the first ply fails.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any

import numpy as np

from anisotropy_engine.failure import CRITERIA, check_criterion, scaled_strength_ratios
from anisotropy_engine.response import ply_surface_arrays

from .mesh import KernelError, shear_at_ply_middles, shear_integrals, shear_of_gradients, shear_through_thickness  # noqa: F401  shear_through_thickness is used here and named here by theory 8.6
from .model import Deck, ElementKey
from .results import MembraneSolution, ShellSolution, Solution

FACES = ("bottom", "top")  # the two faces of a ply in a shell state, in the order the engine lists them
TIE_TOLERANCE = 1e-9  # relative: ratios this close to the minimum count as tied and are resolved by position


@dataclass(frozen=True)
class PlyField:
    """Per element, per ply (bottom first): strain and stress in laminate (xy) and material (12) axes, SI. In a membrane state each
    array is (plies, 3); in a shell state it is (plies, 2, 3), the bottom face then the top face of every ply, and `faces` says so."""

    angles_deg: list[np.ndarray]  # element -> (plies,): the angles the deck states, for the labels; the 1-2 state is in the fibre axes (ADR-0065)
    strain_xy: list[np.ndarray]  # element -> (plies, 3) or (plies, 2, 3)
    stress_xy: list[np.ndarray]  # Pa
    strain_12: list[np.ndarray]
    stress_12: list[np.ndarray]  # Pa
    faces: tuple[str, ...] | None = None  # None for one state per ply; FACES for a shell state


@dataclass(frozen=True)
class FailureField:
    """Strength ratio of every ply of every element by one criterion, and the first ply to fail."""

    criterion: str
    ratio: list[np.ndarray]  # element -> (plies,) or (plies, 2): R such that R times the applied loading fails that ply (face)
    mode: list[list]  # element -> governing mode per ply ("F1t", ..., or "interactive"), per face in a shell state
    factor: float  # the smallest ratio: the first-ply-failure factor on the applied displacement or load
    element: ElementKey
    ply: int  # bottom ply is 1
    governing_mode: str
    face: str | None = None  # the face of the first ply to fail in a shell state; None in a membrane state
    # the strength check at a free edge (ADR-0085 amendment 2): the ratios at the free-edge points (`free_edges.EdgeStates`), point ->
    # (plies,) or (plies, 2), and the point the first ply to fail is read at, None where it is read at its element's centroid
    edges: Any = None
    edge_ratio: list[np.ndarray] | None = None
    edge_mode: list[list] | None = None
    point: int | None = None


def ply_ratio_per_ply(ratio: np.ndarray) -> np.ndarray:
    """One ratio per ply: the array itself for a membrane state, the smaller face for a shell state."""
    ratio = np.asarray(ratio)
    return ratio.min(axis=1) if ratio.ndim == 2 else ratio


def element_ply_states(solution: Solution) -> PlyField:
    """Each element's centroid strain pushed through its plies: with zero curvature for a membrane state, one face per ply; with the
    element's curvature for a shell state, both faces of every ply. The engine takes every element of a section in one call
    (`ply_surface_arrays`, ADR-0073), the same numbers as one `ply_surfaces` call per element."""
    mesh = solution.mesh
    shell = isinstance(solution, ShellSolution)
    count = mesh.element_count
    angles: list = [None] * count
    strain_xy: list = [None] * count
    stress_xy: list = [None] * count
    strain_12: list = [None] * count
    stress_12: list = [None] * count
    element_section = np.asarray(mesh.element_section)
    for s, section in enumerate(mesh.sections):
        members = np.flatnonzero(element_section == s)
        if not members.size:
            continue
        curvature = solution.curvature[members] if shell else np.zeros((members.size, 3))
        states = ply_surface_arrays(section.plies, solution.strain[members], curvature)
        if not shell:
            states = tuple(state[:, :, 0] for state in states)  # one face per ply; the top face is identical
        for i, e in enumerate(members.tolist()):
            angles[e] = np.array(section.angles_deg, dtype=float)  # the stated angles; the engine rotates by the plies' own fibre angles
            strain_xy[e] = states[0][i].copy()
            stress_xy[e] = states[1][i].copy()
            strain_12[e] = states[2][i].copy()
            stress_12[e] = states[3][i].copy()
    return PlyField(angles_deg=angles, strain_xy=strain_xy, stress_xy=stress_xy, strain_12=strain_12, stress_12=stress_12,
                    faces=FACES if shell else None)


def laminate_stress(solution: Solution) -> np.ndarray:
    """The stress of the laminate as one material, (ne, 3) Pa in the model's axes x, y and xy: each element's section force over its
    section's whole thickness, N / h, the mean of the plies' stresses through the thickness. It is what a test reports as load over
    area. No single ply carries it (a ply's own stress is `element_ply_states`'s), and a moment adds nothing to it: a plate that only
    bends has none."""
    mesh = solution.mesh
    thickness = np.array([sum(ply.thickness_m for ply in section.plies) for section in mesh.sections], dtype=float)
    return solution.section_force / thickness[np.asarray(mesh.element_section)][:, None]


TRANSVERSE_SHEAR = ("S13", "S23")  # the stress through the thickness of a shell's plies, in each ply's material axes, as Abaqus names them


def moment_gradients(solution: ShellSolution) -> np.ndarray:
    """G (ne, 3, 2): at each element's centroid the gradient of its moments [M_x, M_y, M_xy] along x (column 0) and y (column 1), N/m,
    the slopes of the least-squares plane through the moments at the centroids of the element and of every element of its section that
    shares a node with it (ADR-0053 amendment 10). An element whose neighbours do not span the plane, a strip one element wide, gets
    zeros, and its shear through the thickness is the cylindrical bending estimate alone (`transverse_shear_stresses`)."""
    import scipy.sparse as sp

    mesh = solution.mesh
    connectivity = np.asarray(mesh.connectivity)
    count = len(connectivity)
    centroid = np.asarray(mesh.xy, dtype=float)[connectivity].mean(axis=1)[:, :2]
    rows = np.repeat(np.arange(count), connectivity.shape[1])
    touching = sp.csr_matrix((np.ones(rows.size), (rows, connectivity.ravel())), shape=(count, len(mesh.xy)))
    pairs = (touching @ touching.T).tocoo()
    section = np.asarray(mesh.element_section)
    same = section[pairs.row] == section[pairs.col]
    i, j = pairs.row[same], pairs.col[same]
    offset = centroid[j] - centroid[i]
    reach = np.zeros(count)
    np.maximum.at(reach, i, np.abs(offset).max(axis=1))
    reach[reach == 0.0] = 1.0
    basis = np.concatenate([np.ones((len(i), 1)), offset / reach[i][:, None]], axis=1)  # (pairs, 3): 1, dx, dy in each element's reach
    normal = np.zeros((count, 3, 3))
    np.add.at(normal, i, basis[:, :, None] * basis[:, None, :])
    right = np.zeros((count, 3, 3))
    np.add.at(right, i, basis[:, :, None] * np.asarray(solution.moment, dtype=float)[j][:, None, :])
    neighbours = np.bincount(i, minlength=count)
    spans = np.abs(np.linalg.det(normal)) > 1e-6 * np.maximum(neighbours, 1) ** 3
    out = np.zeros((count, 3, 2))
    if spans.any():
        fit = np.linalg.solve(normal[spans], right[spans])  # (m, 3 basis, 3 moments)
        out[spans] = np.stack([fit[:, 1, :], fit[:, 2, :]], axis=-1) / reach[spans][:, None, None]
    return out


def transverse_shear_stresses(solution: Solution) -> dict[str, list[np.ndarray]] | None:
    """Each ply's transverse shear stress on its two faces, element -> (plies, 2, 2), bottom face first, and at its mid-height, element ->
    (plies, 2) (`xy_mid`, `12_mid`), SI: `xy` in the laminate axes [tau_xz, tau_yz] and `12` in the ply's material axes [tau_13, tau_23]
    (`TRANSVERSE_SHEAR`). From the plies' equilibrium with the moments' gradients round the element (`moment_gradients`,
    `shear_of_gradients`), which carry the twisting moment's share of the shear, and the rest of the element's own shear forces, those
    less the gradients' [dM_x/dx + dM_xy/dy, dM_xy/dx + dM_y/dy], shared by cylindrical bending (`shear_through_thickness`), so the
    shear through the thickness always integrates to the element's shear forces (ADR-0053 amendment 10). A ply's two faces are its
    interfaces, so the top face of one ply is the bottom face of the next. None for a membrane state, which carries no shear through the
    thickness."""
    if not isinstance(solution, ShellSolution):
        return None
    mesh = solution.mesh
    count = mesh.element_count
    out: dict[str, list] = {"xy": [None] * count, "12": [None] * count, "xy_mid": [None] * count, "12_mid": [None] * count}
    element_section = np.asarray(mesh.element_section)
    gradients = moment_gradients(solution)
    for s, section in enumerate(mesh.sections):
        members = np.flatnonzero(element_section == s)
        if not members.size:
            continue
        G = gradients[members]
        rest = solution.shear_force[members] - np.stack([G[:, 0, 0] + G[:, 2, 1], G[:, 2, 0] + G[:, 1, 1]], axis=-1)
        at_faces, at_middles = shear_integrals(section.plies)
        T = shear_through_thickness(section.plies, section.rotation_deg)
        tau = shear_of_gradients(at_faces, G) + np.einsum("kij,mj->mki", T, rest)  # (m, plies + 1, 2)
        faces = np.stack([tau[:, :-1], tau[:, 1:]], axis=2)  # (m, plies, 2, 2): each ply's bottom then top face
        angle = np.radians([ply.angle_deg for ply in section.plies])[None, :, None]  # the fibre angle from global x
        c, sn = np.cos(angle), np.sin(angle)
        local = np.stack([c * faces[..., 0] + sn * faces[..., 1], -sn * faces[..., 0] + c * faces[..., 1]], axis=-1)
        # each ply's mid-height too: inside a ply the shear is a parabola, which its faces alone cannot give (ADR-0181 amendment 6)
        middle = shear_of_gradients(at_middles, G) + np.einsum("kij,mj->mki", shear_at_ply_middles(section.plies, section.rotation_deg), rest)
        c1, s1 = c[..., 0], sn[..., 0]
        middle_local = np.stack([c1 * middle[..., 0] + s1 * middle[..., 1], -s1 * middle[..., 0] + c1 * middle[..., 1]], axis=-1)
        for i, e in enumerate(members.tolist()):
            out["xy"][e] = faces[i].copy()
            out["12"][e] = local[i].copy()
            out["xy_mid"][e] = middle[i].copy()
            out["12_mid"][e] = middle_local[i].copy()
    return out


INVARIANTS = ("tresca", "max_principal", "mid_principal", "min_principal", "pressure")


def ply_invariants(field: PlyField) -> dict[str, list[np.ndarray]]:
    """What Abaqus prints beside Mises for a shell section point (ADR-0066 amendment 2), of each ply's in-plane state with the stress
    through the thickness zero (plane stress), element -> (plies,) or (plies, 2): the three principal stresses ordered with that zero
    among them, Tresca, the largest less the smallest of the three, and the pressure, minus their mean. Each is an invariant, the same
    in laminate or material axes; they are comparison quantities, not a composite's failure criterion."""
    out: dict[str, list[np.ndarray]] = {name: [] for name in INVARIANTS}
    for s in field.stress_12:
        s11, s22, s12 = s[..., 0], s[..., 1], s[..., 2]
        centre, radius = (s11 + s22) / 2.0, np.sqrt(((s11 - s22) / 2.0) ** 2 + s12 ** 2)
        principals = np.sort(np.stack([centre + radius, centre - radius, np.zeros_like(s11)], axis=-1), axis=-1)
        out["max_principal"].append(principals[..., 2])
        out["mid_principal"].append(principals[..., 1])
        out["min_principal"].append(principals[..., 0])
        out["tresca"].append(principals[..., 2] - principals[..., 0])
        out["pressure"].append(-(s11 + s22) / 3.0)
    return out


def ply_mises(field: PlyField) -> list[np.ndarray]:
    """Von Mises stress of each ply's in-plane state, element -> (plies, 1) or (plies, 2, 1): an invariant, so the same in laminate or
    material axes; Abaqus's S-Mises at a shell section point is this plane-stress value."""
    out = []
    for s in field.stress_12:
        out.append(np.sqrt(s[..., 0] ** 2 - s[..., 0] * s[..., 1] + s[..., 1] ** 2 + 3.0 * s[..., 2] ** 2)[..., None])
    return out


def deck_f12_star(deck: Deck) -> float | None:
    """The Tsai-Wu interaction term the deck states (`*Fail Stress` sixth value), if every material states the same one."""
    values = {material.fail_stress.f_star for material in deck.materials.values() if material.fail_stress is not None}
    values.discard(None)
    if len(values) > 1:
        raise KernelError(f"materials state different Tsai-Wu f* values {sorted(values)}; the kernel takes one per model")
    return values.pop() if values else None


def strength_ratios(solution: Solution, criterion: str, f12_star: float | None = None, ply_field: PlyField | None = None) -> FailureField:
    """Every ply's strength ratio by the engine's criterion functions, on both faces in a shell state, and the first ply to fail over the mesh."""
    if criterion not in CRITERIA:
        raise KernelError(f"unknown failure criterion {criterion!r}; use one of {', '.join(CRITERIA)}")
    mesh = solution.mesh
    for section in mesh.sections:
        try:
            check_criterion(section.plies, criterion, f12_star)
        except ValueError as exc:
            raise KernelError(f"section {section.name!r}: {exc}") from None
    field = ply_field if ply_field is not None else element_ply_states(solution)
    faces = field.faces
    count = mesh.element_count
    ratios: list = [None] * count
    modes: list = [None] * count
    element_section = np.asarray(mesh.element_section)
    for s, section in enumerate(mesh.sections):
        members = np.flatnonzero(element_section == s).tolist()
        if not members:
            continue
        plies = section.plies
        stress = np.stack([np.asarray(field.stress_12[e]) for e in members])  # (m, plies, 3) or (m, plies, faces, 3)
        ratio = np.empty(stress.shape[:-1])
        mode = np.empty(stress.shape[:-1], dtype=object)
        for k, ply in enumerate(plies):
            # Every element's ply k (each face in a shell state) in one engine call: `face_strength_ratio` with nothing held, row by row.
            rows = stress[:, k].reshape(-1, 3)
            r, m = scaled_strength_ratios(criterion, ply.material, rows, f12_star)
            ratio[:, k] = r.reshape(ratio[:, k].shape)
            mode[:, k] = np.array(m, dtype=object).reshape(ratio[:, k].shape)
        for i, e in enumerate(members):
            ratios[e] = ratio[i].copy()
            modes[e] = mode[i].tolist()
    factor = float(min(r.min() for r in ratios))
    # Ties (identical plies in a uniform state) are decided by position, not roundoff: the first element in deck order,
    # then the bottom-most ply, then the bottom face, among all ratios within TIE_TOLERANCE of the minimum.
    for e, element_ratios in enumerate(ratios):
        tied = np.argwhere(element_ratios <= factor * (1.0 + TIE_TOLERANCE))
        if tied.size:
            if faces is None:
                k = int(tied[0][0])
                return FailureField(criterion=criterion, ratio=ratios, mode=modes, factor=factor, element=mesh.element_keys[e], ply=k + 1,
                                    governing_mode=modes[e][k])
            k, f = (int(v) for v in tied[0])
            return FailureField(criterion=criterion, ratio=ratios, mode=modes, factor=factor, element=mesh.element_keys[e], ply=k + 1,
                                governing_mode=modes[e][k][f], face=faces[f])
    raise KernelError("no ply has a finite strength ratio; the mesh is unstressed")  # pragma: no cover


def edge_strength_ratios(solution: Solution, edges: Any, criterion: str, f12_star: float | None = None) -> tuple[list[np.ndarray], list[list]]:
    """Every ply's strength ratio at each free-edge point (`free_edges.EdgeStates`), by the criterion, with its governing mode: the same
    engine call a centroid's ply takes, on the ply states carried to the edge."""
    mesh = solution.mesh
    ratios: list = [None] * edges.count
    modes: list = [None] * edges.count
    section = np.asarray(mesh.element_section)[edges.element] if edges.count else np.zeros(0, dtype=int)
    for s in sorted(set(section.tolist())):
        members = np.flatnonzero(section == s).tolist()
        stress = np.stack([np.asarray(edges.stress_12[p]) for p in members])
        ratio = np.empty(stress.shape[:-1])
        mode = np.empty(stress.shape[:-1], dtype=object)
        for k, ply in enumerate(mesh.sections[s].plies):
            r, m = scaled_strength_ratios(criterion, ply.material, stress[:, k].reshape(-1, 3), f12_star)
            ratio[:, k] = r.reshape(ratio[:, k].shape)
            mode[:, k] = np.array(m, dtype=object).reshape(ratio[:, k].shape)
        for i, p in enumerate(members):
            ratios[p] = ratio[i].copy()
            modes[p] = mode[i].tolist()
    return ratios, modes


def at_edges(found: FailureField, solution: Solution, edges: Any, f12_star: float | None = None, inside: Any = None) -> FailureField:
    """The first ply to fail read at the free edges too (ADR-0085 amendment 2): `found` (read at the centroids, over the elements `inside`
    or the whole mesh) with the ratios at the free-edge points of those elements, and the first ply to fail moved to an edge point where
    one reads lower than every centroid by more than TIE_TOLERANCE, so an edge under a uniform state, which reads what its centroids read,
    leaves the answer where it was. Ties among edge points go by position, as at the centroids: the first point, the bottom-most ply, the
    bottom face."""
    if edges is None or not edges.count:
        return found
    ratios, modes = (found.edge_ratio, found.edge_mode) if found.edges is edges and found.edge_ratio is not None \
        else edge_strength_ratios(solution, edges, found.criterion, f12_star)
    found = dataclasses.replace(found, edges=edges, edge_ratio=ratios, edge_mode=modes, point=None)
    keep = set(range(solution.mesh.element_count)) if inside is None else {int(e) for e in inside}
    points = [p for p in range(edges.count) if int(edges.element[p]) in keep]
    finite = [float(np.min(ratios[p])) for p in points if np.isfinite(ratios[p]).any()]
    if not finite:
        return found
    least = min(finite)
    if not least < found.factor * (1.0 - TIE_TOLERANCE):
        return found
    for p in points:
        tied = np.argwhere(np.asarray(ratios[p]) <= least * (1.0 + TIE_TOLERANCE))
        if tied.size:
            k = int(tied[0][0])
            e = int(edges.element[p])
            if edges.curvature is None:
                return dataclasses.replace(found, factor=least, element=solution.mesh.element_keys[e], ply=k + 1, governing_mode=modes[p][k],
                                           face=None, point=p)
            f = int(tied[0][1])
            return dataclasses.replace(found, factor=least, element=solution.mesh.element_keys[e], ply=k + 1, governing_mode=modes[p][k][f],
                                       face=FACES[f], point=p)
    return found  # pragma: no cover


def read_ratios(found: FailureField, element: int) -> np.ndarray:
    """The ratios of every ply where the first ply to fail is read: at the free-edge point it names, else at the element's centroid."""
    return np.asarray(found.edge_ratio[found.point] if found.point is not None else found.ratio[element])


__all__ = ["FACES", "FailureField", "at_edges", "edge_strength_ratios", "read_ratios", "MembraneSolution", "PlyField", "deck_f12_star", "element_ply_states", "ply_mises", "ply_ratio_per_ply",
           "strength_ratios"]
