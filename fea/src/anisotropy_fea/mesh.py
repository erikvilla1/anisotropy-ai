"""Flat arrays for the kernel, built from a validated deck in SI (ADR-0029).

The mesh numbers every node of every instance and then the assembly's reference nodes, so a
reference node has degrees of freedom like any other node and a kinematic coupling can alias the
coupled nodes to it. Each element carries the index of its section; a section holds the engine
plies and the laminate membrane stiffness `A` they give.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

import numpy as np

from anisotropy_engine.laminate import Ply, abd_matrices, ply_interfaces
from anisotropy_engine.response import abd_compliance
from anisotropy_engine.rotation import transformed_reduced_stiffness

from .model import Deck, ElementKey, Material, NodeKey, ShellSection, expanded_layers, fibre_angles, is_symmetric_layup, section_plies


class KernelError(ValueError):
    """The deck is valid but outside what the membrane kernel can solve, or the system cannot be solved."""


@dataclass(frozen=True)
class Section:
    name: str
    plies: list[Ply]  # the engine plies: each angle is the fibre angle from global x (ADR-0004), the physics
    angles_deg: tuple[float, ...]  # the angles the deck states, bottom-first, the symmetric half expanded: what every label prints (ADR-0065)
    A: np.ndarray  # (3, 3), N/m: N = A eps with engineering shear strain (ADR-0004)
    B: np.ndarray | None = None  # (3, 3), N: the coupling stiffness; set for a shell mesh (ADR-0053), None for the membrane
    D: np.ndarray | None = None  # (3, 3), N m: the bending stiffness
    H: np.ndarray | None = None  # (2, 2), N/m: the shear-corrected transverse shear stiffness for [gamma_xz, gamma_yz]
    rotation_deg: float = 0.0  # the laminate's own 0 degree direction from global x (the deck's orientation), the frame H is evaluated in


@dataclass(frozen=True)
class Mesh:
    node_keys: tuple[NodeKey, ...]
    xy: np.ndarray  # (n, 2), m
    connectivity: np.ndarray  # (ne, 4) node indices, counterclockwise as the deck lists them
    element_keys: tuple[ElementKey, ...]
    element_section: np.ndarray  # (ne,) index into `sections`
    sections: tuple[Section, ...]
    index: dict[NodeKey, int]

    def node(self, key: NodeKey) -> int:
        try:
            return self.index[key]
        except KeyError:
            raise KernelError(f"node {key[0] or 'Assembly'}.{key[1]} is not in the mesh") from None

    def element(self, key: ElementKey) -> int:
        try:
            return self._element_index[key]
        except KeyError:
            raise KernelError(f"element {key[0]}.{key[1]} is not in the mesh") from None

    @cached_property
    def _element_index(self) -> dict[ElementKey, int]:
        """Element key -> its first position, built once: a gauge set of thousands of elements is looked up in one pass (ADR-0073)."""
        index: dict[ElementKey, int] = {}
        for e, key in enumerate(self.element_keys):
            index.setdefault(key, e)
        return index

    @property
    def node_count(self) -> int:
        return len(self.node_keys)

    @property
    def element_count(self) -> int:
        return len(self.element_keys)


def section_stiffness(section: ShellSection, materials: dict[str, Material], name: str) -> Section:
    """The engine plies of a section and their membrane stiffness; refuses a layup whose B does not vanish."""
    plies = section_plies(section, materials)
    if not is_symmetric_layup(plies):
        A, B, _ = abd_matrices(plies)
        thickness = sum(ply.thickness_m for ply in plies)
        ratio = float(np.linalg.norm(B) / (np.linalg.norm(A) * thickness))
        raise KernelError(f"section {name!r}: layup is not symmetric (||B|| / (||A|| h) = {ratio:.2g}); the membrane model needs "
                          "B = 0. Add `symmetric` to the shell section or mirror the layers.")
    A, _, _ = abd_matrices(plies)
    return Section(name=name, plies=plies, angles_deg=stated_angles(section), A=A, rotation_deg=section.rotation_deg)


def stated_angles(section: ShellSection) -> tuple[float, ...]:
    """The layer angles as the deck writes them, bottom-first with the symmetric half expanded, for the labels (ADR-0065)."""
    return tuple(layer.angle_deg for layer in expanded_layers(section))


GAUSS_3 = ((-np.sqrt(0.6), 5.0 / 9.0), (0.0, 8.0 / 9.0), (np.sqrt(0.6), 5.0 / 9.0))  # exact for the quartic integrand of a ply


def ply_shear_moduli(moduli: tuple[float, float], angle_deg: float) -> np.ndarray:
    """A ply's transverse shear stiffness (2, 2) for [gamma_xz, gamma_yz] in the laminate axes from its G13 and G23 and its fibre angle from
    global x: Q55 = G13 c^2 + G23 s^2, Q44 = G13 s^2 + G23 c^2, Q45 = (G13 - G23) c s."""
    G13, G23 = moduli
    c, s = np.cos(np.radians(angle_deg)), np.sin(np.radians(angle_deg))
    return np.array([[G13 * c * c + G23 * s * s, (G13 - G23) * c * s], [(G13 - G23) * c * s, G13 * s * s + G23 * c * c]])


def layer_shear_stiffness(section: ShellSection, materials: dict[str, Material], name: str) -> list[tuple[float, np.ndarray]]:
    """Each ply's thickness and its transverse shear stiffness (2, 2) for [gamma_xz, gamma_yz] in the laminate axes, bottom first
    (`ply_shear_moduli`), with the ply's fibre angle from global x (the stated angle plus the section's rotation, ADR-0065). An isotropic
    material takes G13 = G23 = G; a lamina must state G13 and G23."""
    out = []
    for layer, angle in zip(expanded_layers(section), fibre_angles(section)):
        material = materials[layer.material]
        if material.elastic is None:
            raise KernelError(f"section {name!r}: material {material.name!r} has no *Elastic")
        e = material.elastic
        if e.kind == "ISOTROPIC":
            G13 = G23 = e.G12
        else:
            if e.G13 is None or e.G23 is None:
                raise KernelError(f"section {name!r}: material {material.name!r} states no G13 and G23; a shell needs both (*Elastic, type=LAMINA with "
                                  "all five constants)")
            G13, G23 = e.G13, e.G23
        out.append((layer.thickness, ply_shear_moduli((G13, G23), angle)))
    return out


def own_axes(rotation_deg: float) -> np.ndarray:
    """R (2, 2), taking [x, y] components in global axes to the laminate's own axes, its 0 degree direction at `rotation_deg` from global x
    and its 90 degree direction a quarter turn on: v_own = R v."""
    c, s = np.cos(np.radians(rotation_deg)), np.sin(np.radians(rotation_deg))
    return np.array([[c, s], [-s, c]])


def _quarter_turns(rotation_deg: float) -> bool:
    """The laminate's own axes are global x and y, in some order and sense: the plies' equilibrium bends the plate cylindrically about the
    same two lines, so it gives the same T and H in either and nothing need be turned."""
    turns = rotation_deg / 90.0
    return abs(turns - round(turns)) <= 1e-12


def _plies_in_own_axes(plies: list[Ply], rotation_deg: float) -> list[Ply]:
    """The plies with each angle counted from the laminate's own 0 degree direction, the layer angles the deck states."""
    return [ply.model_copy(update={"angle_deg": ply.angle_deg - rotation_deg}) for ply in plies]


def shear_through_thickness(plies: list[Ply], rotation_deg: float = 0.0) -> np.ndarray:
    """T (plies + 1, 2, 2) in global axes for the plies' fibre angles from global x, evaluated once in the laminate's own axes
    (`rotation_deg`, the deck's orientation, ADR-0053 amendment 7) and turned to global, T = R^T T_own R with R = `own_axes`: the plies'
    equilibrium assumes cylindrical bending about two lines, which must be the laminate's own and not wherever the model happens to lie, so
    the same part turned in its plane reads the same stresses (`_shear_in_axes_of`)."""
    if _quarter_turns(rotation_deg):
        return _shear_in_axes_of(plies)
    R = own_axes(rotation_deg)
    return np.einsum("ji,kjl,lm->kim", R, _shear_in_axes_of(_plies_in_own_axes(plies, rotation_deg)), R)


def _shear_in_axes_of(plies: list[Ply]) -> np.ndarray:
    """T (plies + 1, 2, 2): the transverse shear stresses [tau_xz, tau_yz] at each ply interface, bottom face first, per unit of the shear
    forces [Q_x, Q_y], so tau = T Q, in the axes the plies' angles are counted from. From the equilibrium of the plies through the
    thickness, d tau_xz/dz = -(d sigma_x/dx + d tau_xy/dy) and d tau_yz/dz = -(d tau_xy/dx + d sigma_y/dy), with the in-plane stress of
    each ply Qbar(z) (b + z d) times the moments' gradient and the plate taken to bend cylindrically about each axis: d M/dx = (Q_x, 0, 0) and d M/dy = (0, Q_y, 0), the in-plane forces
    constant (Rolfes and Rohwer 1997; the estimate Abaqus and Nastran print for a composite shell). Integrated up from the free bottom
    face; the top face comes back to zero, since the integral of Qbar (b + z d) through the laminate is A b + B d = 0, and the stress
    integrates to Q, since the integral of z Qbar (b + z d) is B b + D d = I. Both free faces are set to exactly zero."""
    T = np.zeros((len(plies) + 1, 2, 2))
    for k, (_, _, F) in enumerate(_shear_profile(plies)):
        T[k + 1] = _shear_of(F(1.0))
    scale = float(np.abs(T).max())
    if np.abs(T[-1]).max() > 1e-8 * max(scale, 1e-300):
        raise KernelError(f"the shear stress through the thickness does not return to zero on the top face ({np.abs(T[-1]).max():.3g} against "
                          f"{scale:.3g}): the laminate's compliance is not the inverse of its stiffness")
    T[0] = T[-1] = 0.0
    return T


def shear_at_ply_middles(plies: list[Ply], rotation_deg: float = 0.0) -> np.ndarray:
    """M (plies, 2, 2): [tau_xz, tau_yz] per unit [Q_x, Q_y] at each ply's mid-height, in global axes, by the same equilibrium and the
    same turn as `shear_through_thickness`. Inside a ply the shear is a parabola (the integrand is linear in z), so its two faces and its
    middle give it exactly (ADR-0181 amendment 6)."""
    if _quarter_turns(rotation_deg):
        return np.stack([_shear_of(F(0.5)) for _, _, F in _shear_profile(plies)])
    R = own_axes(rotation_deg)
    own = np.stack([_shear_of(F(0.5)) for _, _, F in _shear_profile(_plies_in_own_axes(plies, rotation_deg))])
    return np.einsum("ji,kjl,lm->kim", R, own, R)


def shear_integrals(plies: list[Ply]) -> tuple[np.ndarray, np.ndarray]:
    """F at each interface (plies + 1, 3, 3), bottom face first, and at each ply's mid-height (plies, 3, 3): the integral of
    Qbar (b + z d) from the free bottom face up to that height, in the axes the plies' angles are counted from (`_shear_profile`). With
    the moments' gradients the plies' equilibrium gives the shear at those heights (`shear_of_gradients`, ADR-0053 amendment 10). The
    top face is exactly zero, A b + B d = 0."""
    profile = _shear_profile(plies)
    faces = np.stack([np.zeros((3, 3))] + [F(1.0) for _, _, F in profile])
    faces[-1] = 0.0
    return faces, np.stack([F(0.5) for _, _, F in profile])


def shear_of_gradients(F: np.ndarray, G: np.ndarray) -> np.ndarray:
    """[tau_xz, tau_yz] (m, heights, 2) from F (heights, 3, 3) (`shear_integrals`) and the moments' gradients G (m, 3, 2), whose columns
    are d/dx and d/dy of [M_x, M_y, M_xy]: d tau_xz/dz = -(d sigma_x/dx + d tau_xy/dy) and d tau_yz/dz = -(d tau_xy/dx + d sigma_y/dy)
    integrated up from the free bottom face, the in-plane forces taken constant (ADR-0053 amendment 10). Through the thickness it
    integrates to [dM_x/dx + dM_xy/dy, dM_xy/dx + dM_y/dy]; with G = [[Q_x, 0], [0, Q_y], [0, 0]] it is the cylindrical bending of
    `shear_through_thickness`."""
    along_x = np.einsum("kab,mb->mka", F, G[:, :, 0])
    along_y = np.einsum("kab,mb->mka", F, G[:, :, 1])
    return -np.stack([along_x[..., 0] + along_y[..., 2], along_x[..., 2] + along_y[..., 1]], axis=-1)


def _shear_of(F: np.ndarray) -> np.ndarray:
    """[tau_xz, tau_yz] per unit [Q_x, Q_y] from F, the integral of Qbar (b + z d) up to a height (`shear_through_thickness`)."""
    return -np.array([[F[0, 0], F[2, 1]], [F[2, 0], F[1, 1]]])


def _shear_profile(plies: list[Ply]):
    """Per ply, bottom first: its bottom and top z and F(t), the integral of Qbar (b + z d) from the bottom face up to the height
    z = z_k + t (z_k+1 - z_k) inside the ply, t from 0 to 1."""
    z = ply_interfaces(plies)
    _, b, d = abd_compliance(plies)
    below = np.zeros((3, 3))
    out = []
    for k, ply in enumerate(plies):
        q_bar = transformed_reduced_stiffness(ply.material, ply.angle_deg)
        z0, z1 = float(z[k]), float(z[k + 1])

        def F(t: float, below=below, q_bar=q_bar, z0=z0, z1=z1) -> np.ndarray:
            zz = z0 + t * (z1 - z0)
            return below + q_bar @ (b * (zz - z0) + d * (zz**2 - z0**2) / 2.0)

        out.append((z0, z1, F))
        below = F(1.0)
    return out


def shear_stiffness_of_plies(plies: list[Ply], moduli: list[np.ndarray], rotation_deg: float = 0.0) -> np.ndarray:
    """H (2, 2) for [gamma_xz, gamma_yz] from the plies' equilibrium (ADR-0053 amendment 3): the shear force Q sets the shear through the
    thickness tau(z) = T(z) Q (`shear_through_thickness`, quadratic inside each ply), and H is the stiffness whose shear energy per unit area,
    Q^T H^-1 Q / 2, equals that of the plies, the integral of tau^T C(z)^-1 tau / 2 through the thickness, with C the ply's shear stiffness in
    the laminate axes (`ply_shear_moduli`): H^-1 = the integral of T(z)^T C(z)^-1 T(z) dz. A homogeneous plate gives 5/6 G h; this is
    the common rule for a composite shell's transverse shear stiffness. `moduli` holds each ply's C, bottom first, and `plies` their fibre
    angles, both in global axes; the rule is evaluated once in the laminate's own axes (`rotation_deg`, the deck's orientation, ADR-0053
    amendment 7) and H turned to global, H = R^T H_own R with R = `own_axes`, so the same part turned in its plane is as stiff."""
    if not _quarter_turns(rotation_deg):
        R = own_axes(rotation_deg)
        H_own = shear_stiffness_of_plies(_plies_in_own_axes(plies, rotation_deg), [R @ C @ R.T for C in moduli])
        return R.T @ H_own @ R
    compliance = np.zeros((2, 2))
    for (z0, z1, F), C in zip(_shear_profile(plies), moduli):
        S = np.linalg.inv(C)
        for xi, weight in GAUSS_3:
            T = _shear_of(F(0.5 * (1.0 + xi)))
            compliance += weight * 0.5 * (z1 - z0) * (T.T @ S @ T)
    H = np.linalg.inv(compliance)
    return 0.5 * (H + H.T)


SPREAD_DIRECTIONS = 24  # directions over half a turn: c(n) holds harmonics up to the sixth, which 24 points sample without aliasing


def shear_direction_spread(plies: list[Ply], moduli: list[np.ndarray]) -> float:
    """What one shear stiffness cannot hold of how the plies' shear flexibility changes with direction (ADR-0053 amendment 8): c(n), the
    compliance of the plies' rule with the plate bent cylindrically along the direction n, is a sextic in n, harmonics 0, 2, 4 and 6
    of its angle, and a stiffness H holds only the mean and the second, n^T H^-1 n. Answers the largest departure of c(n) from those
    two, its fourth and sixth harmonics found from `SPREAD_DIRECTIONS` directions and read every quarter degree, as a share of its
    mean: none for one material or a unidirectional stack, 5.3 % for [0/90]s and 9.9 % for [0/45/-45/90]s of IM7. The same in any axes, since every direction is taken. `plies` and
    `moduli` as `shear_stiffness_of_plies` takes them."""
    turns = np.arange(SPREAD_DIRECTIONS) * 180.0 / SPREAD_DIRECTIONS
    c = np.empty(SPREAD_DIRECTIONS)
    for i, turn in enumerate(turns):
        R = own_axes(float(turn))
        c[i] = np.linalg.inv(shear_stiffness_of_plies(_plies_in_own_axes(plies, float(turn)), [R @ C @ R.T for C in moduli]))[0, 0]
    t = np.radians(turns)
    left = [(2.0 * (c * np.cos(k * t)).mean(), 2.0 * (c * np.sin(k * t)).mean(), k) for k in (4, 6)]  # exact: c holds no higher harmonic
    every = np.radians(np.arange(720) / 4.0)
    return float(np.abs(sum(a * np.cos(k * every) + b * np.sin(k * every) for a, b, k in left)).max() / c.mean())


def section_shear_spread(section: ShellSection, materials: dict[str, Material], name: str) -> float | None:
    """`shear_direction_spread` of a section's plies, whether the shell's stiffness comes from them or the deck states its own (one
    stiffness, either way, follows no more of it); None when a ply states no G13 and G23."""
    try:
        moduli = [stiffness for _, stiffness in layer_shear_stiffness(section, materials, name)]
    except KernelError:
        return None
    return shear_direction_spread(section_plies(section, materials), moduli)


def transverse_shear_stiffness(section: ShellSection, materials: dict[str, Material], name: str) -> np.ndarray:
    """H (2, 2) for [gamma_xz, gamma_yz] in the laminate axes: the section's own *Transverse Shear Stiffness when the deck states it, turned
    from the section's local axes (direction 1 at `rotation_deg` from global x) to global, H = R^T K R; else from the plies' equilibrium
    (`shear_stiffness_of_plies`), evaluated in the same local axes and turned the same way."""
    if section.transverse_shear is not None:
        k11, k22, k12 = section.transverse_shear
        R = own_axes(section.rotation_deg)
        return R.T @ np.array([[k11, k12], [k12, k22]]) @ R
    plies = section_plies(section, materials)
    return shear_stiffness_of_plies(plies, [stiffness for _, stiffness in layer_shear_stiffness(section, materials, name)], section.rotation_deg)


def shell_section_stiffness(section: ShellSection, materials: dict[str, Material], name: str) -> Section:
    """The engine plies of a section with A, B, D and the transverse shear stiffness H: the laminate's full law, B included (ADR-0053)."""
    plies = section_plies(section, materials)
    A, B, D = abd_matrices(plies)
    return Section(name=name, plies=plies, angles_deg=stated_angles(section), A=A, B=B, D=D, H=transverse_shear_stiffness(section, materials, name),
                   rotation_deg=section.rotation_deg)


def mesh_from_deck(deck: Deck, shell: bool = False) -> Mesh:
    """Instances' nodes and elements, then the assembly's reference nodes, as flat arrays. With `shell`, every section carries the
    laminate's full law for the flat shell kernel and an unsymmetric layup is allowed."""
    if deck.units is None:
        raise KernelError("the deck has not been converted to SI; read it with read_deck(path, units)")
    keys: list[NodeKey] = []
    xy: list[tuple[float, float]] = []
    connectivity: list[list[int]] = []
    element_keys: list[ElementKey] = []
    element_section: list[int] = []
    sections: list[Section] = []
    index: dict[NodeKey, int] = {}

    for instance_name, instance in deck.instances.items():
        part = deck.parts[instance.part]
        for label, point in zip(part.nodes.labels.tolist(), part.nodes.xyz):
            key: NodeKey = (instance_name, label)
            index[key] = len(keys)
            keys.append(key)
            xy.append((float(point[0]), float(point[1])))
        if part.elements is None:
            continue
        section_of_label: dict[int, int] = {}
        for section in part.sections:
            stiffness = shell_section_stiffness if shell else section_stiffness
            sections.append(stiffness(section, deck.materials, f"{instance_name}.{section.elset}"))
            for label in part.elsets[section.elset].tolist():
                section_of_label[label] = len(sections) - 1
        for label, nodes in zip(part.elements.labels.tolist(), part.elements.connectivity):
            connectivity.append([index[(instance_name, int(node))] for node in nodes])
            element_keys.append((instance_name, label))
            element_section.append(section_of_label[label])
    for label, point in zip(deck.assembly_nodes.labels.tolist(), deck.assembly_nodes.xyz):
        key = (None, label)
        index[key] = len(keys)
        keys.append(key)
        xy.append((float(point[0]), float(point[1])))
    if not connectivity:
        raise KernelError("the deck has no elements to solve")
    return Mesh(
        node_keys=tuple(keys),
        xy=np.asarray(xy, dtype=float),
        connectivity=np.asarray(connectivity, dtype=int),
        element_keys=tuple(element_keys),
        element_section=np.asarray(element_section, dtype=int),
        sections=tuple(sections),
        index=index,
    )
