"""A model read from a file whose plies soften, pulled by a boundary that moves: followed to failure (ADR-0105 amendment 2).

An Abaqus deck may state, for a ply material, Hashin's damage (`*Damage Initiation, criterion=HASHIN`) and the energy each mode
releases as it softens (`*Damage Evolution, type=ENERGY`), and load the model by a boundary that moves: a displacement, a
displacement along an amplitude, or a velocity over the time of an explicit step. That is a pull to failure, and it is answered
as a part's is (`part_damage`, ADR-0205 amendments 1 to 3): the file's own mesh as a facet shell, each ply softening by the
file's energies in a crack band (`facet_softening.soften_to_failure`), the moves raised until the model has broken, and the
answer the force on the moved boundary against its move, the stiffness it starts at, the first ply failure, the largest force and
the stages between.

What is the file's and what is ours:

- The strengths are the file's six. Matrix compression takes Hashin's whole form with the file's transverse shear strength
  (`facet_damage.hashin_ratios`); the fibre tension mode has no shear in it (alpha 0, the reader refuses another).
- The energies are the file's four, by mode as the file states them: matrix tension's whatever its shear
  (`facet_softening.Energies.by_mode`).
- The step is solved without mass: an explicit step is read as a slow pull, so where the file's pull is fast enough for the mass
  to matter the two differ. No viscous regularisation, no element deletion: a ply softened through keeps a thousandth of its
  stiffness.
- The mesh is the file's, one mesh: the largest force is not checked on finer ones, and the answer says so.
- A plate whose layup is symmetric and that nothing moves out of its plane is held in its plane, as the membrane solve of such a
  file holds it (`shell.needs_shell`).

Refused, each in a sentence: a file whose damage is to be followed under forces or pressures, a boundary turned through an
angle, a material without energies beside one with them, and a coupling whose reference node is left free in some direction. A
model cut at a symmetry plane is joined to its mirror image and followed whole (`facet_joined`, ADR-0205 amendment 10).

SI inside; the answer's moves in mm and forces in N, as a part's.
"""

from __future__ import annotations

from collections.abc import Container
from dataclasses import dataclass
from typing import Any

import numpy as np

from anisotropy_engine.lamina import Strengths
from anisotropy_engine.laminate import Ply

from .facet_joined import Cut, cut_of, merged
from .facet_shell import FacetShell, Laminate, solve_facet
from .facet_softening import Energies, soften_to_failure
from .mesh import KernelError, Mesh, mesh_from_deck
from .model import Boundary, Deck, ShellSection, all_boundaries, coupled_nodes, expanded_layers, reference_node, resolve_nodes
from .part_damage import NOT_ENDED, crack_band_answer, follow_joined, pulled_check, pulled_words, pulls_of, whole_words
from .part_pressed import pressed
from .shell import needs_shell

OUT_OF_PLANE = (2, 3, 4)  # u_z and the turns about x and y, as the facet shell counts a node's dofs from 0
SYMMETRY_DOFS = ({1, 5, 6}, {2, 4, 6})  # what XSYMM and YSYMM hold; ZSYMM is the plate's own plane and cuts nothing of it
ONE_MESH = "the largest force is read on the file's own mesh alone and is not checked on finer ones, so it is not settled"


@dataclass(frozen=True)
class _Ply:
    angle_deg: float
    material: str


@dataclass(frozen=True)
class _Region:
    """A section of the file as `part_damage` reads a setup's region: its name and its plies, bottom first as the file lists them."""

    name: str
    plies: tuple[_Ply, ...]


@dataclass(frozen=True)
class _Moved:
    """A boundary that moves, as `part_damage.pulls_of` reads a moved support: the name of what it holds and its move (m)."""

    id: str
    moves_m: tuple[float, float, float]


@dataclass(frozen=True)
class _Stated:
    regions: tuple[_Region, ...]


@dataclass(frozen=True)
class _Model:
    wall_of: np.ndarray  # each element's section, by name


def softens(deck: Deck) -> bool:
    """Whether a ply material of the file states the energies its damage softens by: the file is then a model to follow to failure."""
    return any(material.hashin is not None and material.hashin.energies is not None for material in deck.materials.values())


def _sections(deck: Deck) -> list[tuple[str, ShellSection]]:
    """The file's sections in the order `mesh.mesh_from_deck` numbers them, each under the name its elements are shown by."""
    several = len(deck.instances) > 1
    return [(f"{name}.{section.elset}" if several else section.elset, section)
            for name, instance in deck.instances.items() for section in deck.parts[instance.part].sections]


def stacks_of(deck: Deck, mesh: Mesh) -> tuple[list[list[Ply]], list[list[Energies]], list[list[float]], list[_Region], list[dict[str, Any]]]:
    """Each section's engine plies with the strengths its damage begins at, their energies and transverse shear strengths, the
    regions the answer names them by, and the materials' energies as the answer lists them (kJ/m^2). Refuses a ply whose material
    states no damage with energies: a ply that never softens beside ones that do is not what the file's author solved."""
    plies, energies, across, regions, used = [], [], [], [], {}
    for (name, section), solved in zip(_sections(deck), mesh.sections, strict=True):
        stack, energy, shear = [], [], []
        for layer, ply in zip(expanded_layers(section), solved.plies, strict=True):
            damage = deck.materials[layer.material].hashin
            if damage is None or damage.energies is None:
                raise KernelError(f"material {layer.material!r} states no damage with fracture energies (*Damage Initiation, criterion=HASHIN "
                                  "with *Damage Evolution, type=ENERGY), and other plies of the file soften by theirs: every ply's material "
                                  "must state them for the model to be followed to failure")
            strengths = Strengths(F1t=damage.Xt, F1c=damage.Xc, F2t=damage.Yt, F2c=damage.Yc, F6=damage.SL)
            stack.append(Ply(material=ply.material.model_copy(update={"strengths": strengths}), angle_deg=ply.angle_deg,
                             thickness_m=ply.thickness_m))
            energy.append(Energies(*damage.energies, by_mode=True))
            shear.append(damage.ST)
            g = damage.energies
            used[layer.material] = {"material": layer.material, "fibre_tension_kj_m2": g[0] / 1e3, "fibre_compression_kj_m2": g[1] / 1e3,
                                    "matrix_tension_kj_m2": g[2] / 1e3, "matrix_compression_kj_m2": g[3] / 1e3, "from": "the file"}
        plies.append(stack)
        energies.append(energy)
        across.append(shear)
        regions.append(_Region(name=name, plies=tuple(_Ply(angle_deg=float(layer.angle_deg), material=layer.material)
                                                      for layer in expanded_layers(section))))
    return plies, energies, across, regions, list(used.values())


def shell_of(mesh: Mesh) -> tuple[FacetShell, np.ndarray]:
    """The file's mesh as a facet shell in the plane z = 0, with each mesh node's row in it (-1 for a reference node, which belongs to
    no element)."""
    used = np.unique(mesh.connectivity[:, :4])
    row = np.full(mesh.node_count, -1, dtype=int)
    row[used] = np.arange(used.size)
    nodes = np.column_stack([mesh.xy[used], np.zeros(used.size)])
    sections = tuple(Laminate(A=s.A, B=s.B, D=s.D, H=s.H) for s in mesh.sections)
    shell = FacetShell(nodes=nodes, elements=row[mesh.connectivity[:, :4]], section_of=np.asarray(mesh.element_section, dtype=int),
                       sections=sections, reference=np.array([1.0, 0.0, 0.0]))
    return shell, row


def holds_of(deck: Deck, mesh: Mesh, row: np.ndarray, without: Container[int] = ()) -> tuple[dict[tuple[int, int], float], list[_Moved], dict[str, np.ndarray]]:
    """What the file holds and moves, as the facet shell takes it: each held (node, dof) with its value, the boundaries that move
    (each set's name and its move) and the shell nodes each of those holds. A boundary on a coupling's reference node holds the
    coupled nodes where they follow it as a rigid body, so the reference node must be held in all six directions. The boundaries on the
    lines `without` are left out."""
    stated: dict[Any, dict[int, float]] = {}
    moves: dict[str, np.ndarray] = {}
    members: dict[str, list[Any]] = {}
    references = {reference_node(deck, coupling): coupling for coupling in deck.couplings}
    for boundary in all_boundaries(deck):
        if boundary.line in without:
            continue
        keys = resolve_nodes(deck, boundary.target, boundary.line)
        for key in keys:
            for dof in range(boundary.dof_first, boundary.dof_last + 1):
                stated.setdefault(key, {})[dof] = boundary.value  # a later line states a dof again: the last holds, as in the file
        if boundary.value == 0.0:
            continue
        if boundary.dof_last > 3:
            raise KernelError(f"line {boundary.line}: a boundary turned through an angle is not followed to failure; one that moves along "
                              "x, y or z is")
        name = boundary.target if isinstance(boundary.target, str) else f"{boundary.target[0] or 'Assembly'}.{boundary.target[1]}"
        if len(keys) == 1 and keys[0] in references:
            name = references[keys[0]].surface  # what the reference node moves: the surface coupled to it
        moves.setdefault(name, np.zeros(3))[boundary.dof_first - 1:boundary.dof_last] = boundary.value
        members.setdefault(name, []).extend(keys)
    held: dict[tuple[int, int], float] = {}
    follows: dict[Any, list[int]] = {}  # each reference node's coupled nodes, by their rows in the shell
    for key, dofs in stated.items():
        coupling = references.get(key)
        if coupling is None:
            node = int(row[mesh.node(key)])
            for dof, value in dofs.items() if node >= 0 else ():  # a node of no element holds nothing
                held[(node, dof - 1)] = value
            continue
        if set(dofs) != set(range(1, 7)):
            raise KernelError(f"line {coupling.line}: the reference node of coupling {coupling.name!r} is left free in some direction; to "
                              "follow the model to failure it must be held or moved in all six")
        centre = np.array([*mesh.xy[mesh.node(key)], 0.0])
        u, turn = np.array([dofs[1], dofs[2], dofs[3]]), np.array([dofs[4], dofs[5], dofs[6]])
        for coupled in coupled_nodes(deck, coupling):
            node = int(row[mesh.node(coupled)])
            if node < 0:
                continue
            arm = np.array([*mesh.xy[mesh.node(coupled)], 0.0]) - centre
            values = np.concatenate([u + np.cross(turn, arm), turn])
            for dof in sorted(coupling.dofs):
                held[(node, dof - 1)] = float(values[dof - 1])
            follows.setdefault(key, []).append(node)
    owned: dict[str, np.ndarray] = {}
    for name, keys in members.items():
        nodes = [node for key in keys for node in (follows.get(key, []) if key in references else [int(row[mesh.node(key)])]) if node >= 0]
        owned[name] = np.unique(np.asarray(nodes, dtype=int))
    moved = [_Moved(id=name, moves_m=tuple(float(v) for v in move)) for name, move in moves.items() if owned[name].size]
    return held, moved, owned


def cuts_in(deck: Deck, mesh: Mesh, row: np.ndarray, nodes: np.ndarray) -> tuple[list[Cut], set[int]]:
    """The symmetry planes the file cuts the model at (`facet_joined.Cut`), and the lines that state them: a set or node held still in
    exactly the freedoms XSYMM or YSYMM holds, by that name on one line or by their numbers on several."""
    held: dict[Any, dict[int, Boundary]] = {}
    for boundary in all_boundaries(deck):
        if boundary.value == 0.0:
            for key in (boundary.target, (boundary.target, boundary.line)):
                held.setdefault(key, {}).update({dof: boundary for dof in range(boundary.dof_first, boundary.dof_last + 1)})
    cuts, lines = [], set()
    for by_dof in held.values():
        if set(by_dof) not in SYMMETRY_DOFS:
            continue
        first = by_dof[min(by_dof)]
        on = row[[mesh.node(key) for key in resolve_nodes(deck, first.target, first.line)]]
        if (on >= 0).sum() < 2:
            continue  # one node held so is a hold, and cuts nothing
        cut = cut_of(nodes, on[on >= 0], SYMMETRY_DOFS.index(set(by_dof)), f"line {first.line}")
        if not isinstance(cut, Cut):
            raise KernelError(f"line {first.line} states a symmetry plane that does not cut the model in half: {_model(cut)}. Bring in the "
                              "whole model")
        lines |= {boundary.line for boundary in by_dof.values()}
        if not any(cut.names == other.names for other in cuts):
            cuts.append(cut)
    return merged(nodes, cuts), lines


def _model(words: str) -> str:
    """A part's account of its pull (`part_damage.pulled_words`) as a file's model is spoken of."""
    return words.replace("the part", "the model").replace("The part", "The model")


def pushed_by_its_moves(shell: FacetShell, held: dict[tuple[int, int], float]) -> bool:
    """Whether the file's moves push the model in its plane, read from the forces they make in it before any ply fails, by the limits a
    part's walls are read by (`part_pressed.pressed`). The mode its plies fail in does not say it: in plies at 30 and -30 degrees the
    matrix is crushed when the strip is pulled, and opened when it is pushed."""
    solution = solve_facet(shell, held)
    thickness = np.sqrt(12 * np.array([np.trace(s.D[:2, :2]) / np.trace(s.A[:2, :2]) for s in shell.sections]))[shell.section_of]
    size = np.abs(solution.section_force).max(axis=1) + 6 * np.abs(solution.moment).max(axis=1) / thickness
    return bool(pressed(solution.section_force, shell.nodes[shell.elements], size, np.asarray(shell.section_of).astype(str)))


def follow(deck: Deck) -> dict[str, Any]:
    """The file's model followed to failure (see the module): `progressive`, as a part's answer holds a pull (`part_damage`), with
    its plies numbered from the first the file lists; `check`, the answer's own check of its largest force; and `regions`, each
    section's name and plies in the file's order, as the page draws them."""
    step = deck.steps[0] if deck.steps else None
    if step is not None and (step.cloads or step.dloads):
        raise KernelError("the file's plies soften by their fracture energies, and it loads the model by forces or pressures: a model is "
                          "followed to failure here as a boundary moves it, so state the pull as a boundary that moves")
    mesh = mesh_from_deck(deck, shell=True)
    plies, energies, across, regions, used = stacks_of(deck, mesh)
    shell, row = shell_of(mesh)
    held, moved, owned = holds_of(deck, mesh, row)
    if not moved:
        raise KernelError("the file's plies soften by their fracture energies, and no boundary of it moves: a model is followed to failure "
                          "here as a boundary moves it")
    cuts, lines = cuts_in(deck, mesh, row, shell.nodes)
    bare = holds_of(deck, mesh, row, lines)[0] if cuts else {}
    if not needs_shell(deck):  # a symmetric layup that nothing moves out of its plane stays in it: held there, as the membrane solve holds it
        for node in range(shell.node_count):
            for dof in OUT_OF_PLANE:
                held.setdefault((node, dof), 0.0)
                bare.setdefault((node, dof), 0.0)
    if cuts:
        found = follow_joined(shell, plies, energies, held, None, cuts, bare, across=across)
    else:
        found = soften_to_failure(shell, plies, energies, held, across=across)
    model = _Model(wall_of=np.array([regions[s].name for s in shell.section_of], dtype=object))
    said = crack_band_answer(found, model, _Stated(regions=tuple(regions)), shell, used, pulls_of(found, moved, owned), from_bottom=True)
    if cuts:
        said["followed_whole"] = whole_words(cuts)
    own = bool(said["ultimate_settled"])  # what one mesh can say of itself; the file's mesh alone settles nothing
    check = pulled_check(said)
    if check["factor"] is not None and said["stopped"] not in NOT_ENDED:
        check["says"] += ("; the largest force is not settled: it" if own else "; and it") + \
            " is read on the file's own mesh alone, and not checked on finer ones"
        check["settled"] = False
    if pushed_by_its_moves(shell, held):  # its buckling is not looked for here (ADR-0202 amendment 5)
        check["says"] += ("; the model is pushed, and whether it buckles before its plies fail was not checked: a thin one can buckle at far "
                          "less than this force")
    check["says"] = _model(check["says"])
    said["says"] = _model(pulled_words(said, bool(said["mesh_settled"]), said["element_needed_mm"],
                                       said["may_read_high_measured_percent"] is not None, study=ONE_MESH))
    said["ultimate_settled"] = False
    said["meshes_settled"] = False
    return {"progressive": said, "check": check,
            "regions": [{"id": region.name, "walls": [region.name],
                         "plies": [{"angle_degrees": ply.angle_deg, "material": ply.material} for ply in region.plies]} for region in regions]}
