"""The parsed Abaqus deck: what the reader produces and the kernel will consume (ADR-0029).

Everything here is data. Bulk mesh data are NumPy arrays; small records are frozen Pydantic models.
A `Deck` straight from `parse_deck` is unitless, exactly as the file; `to_si` converts it once the
caller has stated the unit system (ADR-0002, ADR-0003). `validate_deck` checks that every reference
resolves and that the model is one a flat laminate membrane kernel can represent, and returns the
notes a reader should see (for example a reference node listed inside its own coupled set).
"""

from __future__ import annotations

import dataclasses
import warnings
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict

from anisotropy_engine.lamina import Lamina, Strengths
from anisotropy_engine.laminate import Ply, abd_matrices

from .spec import normalised_angle
from .units import deck_unit_factors, unit_factors

NodeKey = tuple[str | None, int]  # (instance name, label); None means an assembly-level node (a reference point)
ElementKey = tuple[str, int]  # (instance name, label)

SUPPORTED_ELEMENT_TYPES = ("S4", "S4R", "S4R5")
GLOBAL_AXES = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0))  # the *Orientation of a deck whose layer angles are counted from global x (rotation 0)
IN_PLANE_DOFS = (1, 2)
ROTATION_DOFS = (4, 5, 6)
PLAUSIBLE_MODULUS_PA = (1e9, 1e12)  # a modulus outside this range after conversion usually means the wrong unit system
# One isotropic material (ADR-0075) may be a plastic: ASTM D883 calls a plastic below 70 MPa nonrigid, so its range starts at 1 MPa.
PLAUSIBLE_ISOTROPIC_MODULUS_PA = (1e6, 1e12)
SYMMETRY_TOLERANCE = 1e-9  # relative size of B that still counts as a symmetric layup (roundoff)


class DeckError(ValueError):
    """The deck is outside what anisotropy_fea reads, or a reference does not resolve. The message names the line."""


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Orientation(Record):
    name: str
    a: tuple[float, float, float]
    b: tuple[float, float, float]
    rotation_axis: int = 3
    rotation_deg: float = 0.0
    line: int


class Layer(Record):
    thickness: float
    integration_points: int
    material: str
    angle_deg: float
    ply_name: str | None = None


class ShellSection(Record):
    elset: str
    orientation: str | None
    layup_name: str | None
    symmetric: bool
    layers: tuple[Layer, ...]  # as listed in the deck; `expanded_layers` applies `symmetric`
    # The angle from global x to the section's local direction 1, the axis the layer angles are counted from: set by the reader from the
    # section's *Orientation (its a axis plus its rotation about axis 3), 0 when the section names none (ADR-0065). `fibre_angles` adds it.
    rotation_deg: float
    section_integration: str | None = None
    # *Transverse Shear Stiffness under the section: K11, K22, K12 in the section's local axes (1, 2), a force per length. None when the deck
    # states none: the shell then computes it from the plies (`transverse_shear_stiffness`, ADR-0053 amendment 3).
    transverse_shear: tuple[float, float, float] | None = None
    line: int


class Elastic(Record):
    kind: Literal["LAMINA", "ISOTROPIC"]
    E1: float
    E2: float
    nu12: float
    G12: float
    G13: float | None = None  # read and kept; a membrane has no transverse shear
    G23: float | None = None


class FailStress(Record):
    """`*Fail Stress` as written. Abaqus's sign convention for Xc and Yc is UNVERIFIED; consumers use magnitudes."""

    Xt: float
    Xc: float
    Yt: float
    Yc: float
    S: float
    f_star: float | None = None
    sigma_biax: float | None = None


class HashinDamage(Record):
    """`*Damage Initiation, criterion=HASHIN` as written, with the `*Damage Evolution, type=ENERGY` under it when the material
    states one (ADR-0105 amendment 2): the ply's strengths along and across its fibres, in tension and compression, its shear
    strength along the fibres (SL) and across them (ST, which Hashin's matrix compression takes), and the energy each of the four
    modes releases per unit of crack area as it softens in a straight line. Without `energies` the damage only begins: the
    strengths are limits to judge a stress by, and nothing softens."""

    Xt: float
    Xc: float
    Yt: float
    Yc: float
    SL: float
    ST: float
    # fibre tension, fibre compression, matrix tension, matrix compression: a force per length (an energy per area)
    energies: tuple[float, float, float, float] | None = None
    line: int


class Material(Record):
    name: str
    elastic: Elastic | None
    fail_stress: FailStress | None
    line: int
    hashin: HashinDamage | None = None


@dataclass(frozen=True)
class Nodes:
    labels: np.ndarray  # int, shape (n,)
    xyz: np.ndarray  # float, shape (n, 3)

    def __len__(self) -> int:
        return int(self.labels.shape[0])

    def index_of(self, label: int) -> int:
        hits = np.flatnonzero(self.labels == label)
        if hits.size != 1:
            raise KeyError(label)
        return int(hits[0])


@dataclass(frozen=True)
class Elements:
    labels: np.ndarray  # int, shape (ne,)
    connectivity: np.ndarray  # int node labels, shape (ne, 4)
    element_type: str

    def __len__(self) -> int:
        return int(self.labels.shape[0])


@dataclass(frozen=True)
class Part:
    name: str
    nodes: Nodes
    elements: Elements | None
    nsets: dict[str, np.ndarray]
    elsets: dict[str, np.ndarray]
    orientations: dict[str, Orientation]
    sections: tuple[ShellSection, ...]
    # Where the file's elements were continuum shells read as the shell on their mid-surface (ADR-0105 amendment 3): their type as
    # written (SC8R), and the reader's note of what was done, in the file's own units. None for a part of shells.
    source_type: str | None = None
    source_note: str | None = None


class Instance(Record):
    name: str
    part: str
    # Where the deck places the instance, kept for the record: the reader has already moved the part's nodes (and turned its sections'
    # material directions), so nothing downstream applies it again. Abaqus translates first, then turns the translated part about an
    # axis given in the assembly's frame (seen on Abaqus 2025, ADR-0105 amendment 1); only a turn about an axis along z keeps the plate
    # in the plane z = 0, so `rotation_deg` is that turn, counterclockwise seen from +z, about the point `rotation_about`. A turn about
    # any other axis, and a move along z, are refused by the reader.
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation_deg: float = 0.0
    rotation_about: tuple[float, float] = (0.0, 0.0)


class NodeSurface(Record):
    name: str
    nset: str
    internal: bool = False


class ElementSurface(Record):
    """A `*Surface, type=ELEMENT`: element sets with the side of their elements the surface lies on. On a shell, SPOS is the face the
    normal leaves by, SNEG the other one, and E1 to E4 the edges between corner nodes 1-2, 2-3, 3-4 and 4-1. The first line is `elset`
    and `side`; a surface over several sides (edges that are E2 of some elements and E3 of others) has the rest in `more`."""

    name: str
    elset: str
    side: str
    more: tuple[tuple[str, str], ...] = ()

    @property
    def faces(self) -> tuple[tuple[str, str], ...]:
        return ((self.elset, self.side), *self.more)


# A shell element's edges, by the positions of their two corner nodes in the element's node list, in the order the element lists them.
EDGE_CORNERS = {"E1": (0, 1), "E2": (1, 2), "E3": (2, 3), "E4": (3, 0)}
EDGE_LABELS = ("EDNOR", "EDSHR", "EDTRA")


class KinematicCoupling(Record):
    name: str
    ref_node_set: str
    surface: str
    dofs: frozenset[int]
    line: int


class Amplitude(Record):
    """`*Amplitude`: a curve of the step's time that a boundary's value is multiplied by, as points (time, amplitude) in the order
    written. `smooth` joins them by Abaqus's smooth step (level at each point); otherwise by straight lines. Before the first point
    it is the first value, past the last the last."""

    name: str
    points: tuple[tuple[float, float], ...]
    smooth: bool = False
    line: int

    def at(self, time: float) -> float:
        """The amplitude at a time."""
        (t0, a0), (t1, a1) = self.points[0], self.points[-1]
        if time <= t0:
            return a0
        if time >= t1:
            return a1
        for (t0, a0), (t1, a1) in zip(self.points, self.points[1:]):
            if t0 <= time <= t1:
                xi = (time - t0) / (t1 - t0)
                return a0 + (a1 - a0) * (xi**3 * (10.0 - 15.0 * xi + 6.0 * xi**2) if self.smooth else xi)
        return a1

    def area(self, time: float, pieces: int = 64) -> float:
        """The integral of the amplitude from 0 to a time: what a velocity it multiplies moves by. Each stretch between two points
        is integrated by Simpson's rule on `pieces` parts, exact for a straight line and to roundoff for a smooth step."""
        cuts = sorted({0.0, time, *(t for t, _ in self.points if 0.0 < t < time)})
        total = 0.0
        for start, end in zip(cuts, cuts[1:]):
            h = (end - start) / pieces
            total += h / 3.0 * sum((1 if k in (0, pieces) else 4 if k % 2 else 2) * self.at(start + k * h) for k in range(pieces + 1))
        return total

    def rises(self, time: float) -> bool:
        """Whether it starts at nothing and never falls up to a time: a pull that only goes on, never back."""
        values = [self.at(0.0)] + [a for t, a in self.points if 0.0 < t < time] + [self.at(time)]
        return values[0] == 0.0 and all(b >= a for a, b in zip(values, values[1:])) and values[-1] > 0.0


class Boundary(Record):
    """A held or moved degree of freedom. `value` is the whole move the step ends at, whatever way the deck states it: a
    displacement, a displacement times its amplitude at the end of the step, or a velocity over the step's time (times its
    amplitude's area), with `velocity` then the velocity as written and `amplitude` the curve's name (ADR-0105 amendment 2)."""

    target: str | NodeKey  # an assembly node set name, or one node
    dof_first: int
    dof_last: int
    value: float = 0.0
    line: int
    velocity: float | None = None
    amplitude: str | None = None


class ConcentratedLoad(Record):
    target: str | NodeKey
    dof: int
    value: float
    line: int
    edge: str | None = None  # set on a nodal force the reader made from an edge load: the `EdgeLoad.tag` it belongs to


class EdgeLoad(Record):
    """A `*Dsload` line with an edge label on a shell edge surface: a force per length of edge, as the deck states it. EDNOR is normal
    to the edge in the plate's plane, positive pushing into the element (compression); EDSHR runs along the edge in the direction the
    element lists its two nodes; EDTRA is along the element normal, +z for counterclockwise nodes (each seen on Abaqus 2025, ADR-0105
    amendment 1). This is the record of what the deck said: the reader has already turned it into nodal forces, the step's
    `cloads` whose `edge` is this load's `tag` (half the force of each element edge at each of its two nodes, which is the consistent
    load of a four-node element), so no solver reads an `EdgeLoad` and none counts it twice."""

    surface: str
    label: str  # one of EDGE_LABELS
    value: float  # force per length
    line: int

    @property
    def tag(self) -> str:
        return f"{self.surface} {self.label} (line {self.line})"


class DistributedLoad(Record):
    """A uniform pressure on an element set or one element (ADR-0053). A positive value pushes against the element normal, which is +z
    for counterclockwise nodes, so it loads the plate toward -z: a pressure pressing on the plate's top face. That is the sign of a
    pressure in a spec and of Abaqus's `*Dsload` P on a shell's SPOS face. Abaqus's `*Dload` P on a shell element is the other way,
    positive along the normal (seen on Abaqus 2025, ADR-0053 amendment 1), so the deck reader and the deck writer change its sign."""

    target: str | ElementKey  # an assembly element set name, or one element
    label: str  # "P" is the only label read
    value: float  # pressure; stress units
    line: int


class Step(Record):
    name: str
    nlgeom: bool
    boundaries: tuple[Boundary, ...]
    cloads: tuple[ConcentratedLoad, ...]
    line: int
    dloads: tuple[DistributedLoad, ...] = ()
    edge_loads: tuple[EdgeLoad, ...] = ()  # the record of the deck's edge loads; their forces are in `cloads`
    # "static", or "explicit" for a `*Dynamic, Explicit` step, which is read as a slow pull: its mass and its rate are left out,
    # and its time only says how far a velocity moves a boundary and where an amplitude ends (ADR-0105 amendment 2)
    procedure: Literal["static", "explicit"] = "static"
    time: float = 1.0  # the step's time period, in the file's unit of time


@dataclass(frozen=True)
class Deck:
    heading: str
    parts: dict[str, Part]
    instances: dict[str, Instance]
    assembly_nodes: Nodes
    nsets: dict[str, tuple[NodeKey, ...]]
    elsets: dict[str, tuple[ElementKey, ...]]
    surfaces: dict[str, NodeSurface | ElementSurface]
    couplings: tuple[KinematicCoupling, ...]
    materials: dict[str, Material]
    model_boundaries: tuple[Boundary, ...]
    steps: tuple[Step, ...]
    ignored_keywords: tuple[str, ...]  # "line N: *Keyword" for every output request skipped
    source_sha256: str
    source_path: str | None = None
    units: str | None = None  # None until `to_si` has run; then the system the file was written in
    notes: tuple[str, ...] = ()
    amplitudes: dict[str, Amplitude] = dataclasses.field(default_factory=dict)


def node_name(key: NodeKey) -> str:
    """How this package names a node: `Instance.label`, or `Assembly.label` for a reference point."""
    instance, label = key
    return f"{instance}.{label}" if instance is not None else f"Assembly.{label}"


def expanded_layers(section: ShellSection) -> tuple[Layer, ...]:
    """The plies bottom-first: the listed layers, mirrored when the section is symmetric (ADR-0004 order)."""
    return section.layers + tuple(reversed(section.layers)) if section.symmetric else section.layers


def lamina_of(material: Material) -> Lamina:
    """The engine's lamina for a material that has already been converted to SI."""
    if material.elastic is None:
        raise DeckError(f"line {material.line}: material {material.name!r} has no *Elastic")
    e = material.elastic
    strengths = None
    if material.fail_stress is not None:
        f = material.fail_stress
        strengths = Strengths(F1t=abs(f.Xt), F1c=abs(f.Xc), F2t=abs(f.Yt), F2c=abs(f.Yc), F6=abs(f.S))
    elif material.hashin is not None:  # the strengths its damage begins at are the ply's strengths where it states no others
        h = material.hashin
        strengths = Strengths(F1t=abs(h.Xt), F1c=abs(h.Xc), F2t=abs(h.Yt), F2c=abs(h.Yc), F6=abs(h.SL))
    return Lamina(E1=e.E1, E2=e.E2, G12=e.G12, nu12=e.nu12, strengths=strengths)


def fibre_angles(section: ShellSection) -> list[float]:
    """The engine's angle of every ply of a section, bottom-first: the layer angle plus the section's rotation, so counted from global x as
    ADR-0004 does, brought into (-90, 90] (ADR-0065). The layer angles themselves stay what the deck states; labels print those."""
    return [normalised_angle(layer.angle_deg + section.rotation_deg) for layer in expanded_layers(section)]


def section_plies(section: ShellSection, materials: dict[str, Material]) -> list[Ply]:
    """The engine plies of a section, bottom-first, for a deck already in SI; each ply's angle is its fibre angle from global x."""
    plies = []
    for layer, angle in zip(expanded_layers(section), fibre_angles(section)):
        if layer.material not in materials:
            raise DeckError(f"line {section.line}: layer names material {layer.material!r}, which the deck does not define")
        plies.append(Ply(material=lamina_of(materials[layer.material]), angle_deg=angle, thickness_m=layer.thickness))
    return plies


def is_symmetric_layup(plies: list[Ply]) -> bool:
    """B vanishes relative to A times the thickness, so the membrane problem decouples from bending."""
    A, B, _ = abd_matrices(plies)
    thickness = sum(ply.thickness_m for ply in plies)
    return float(np.linalg.norm(B)) <= SYMMETRY_TOLERANCE * float(np.linalg.norm(A)) * thickness


# --- resolution helpers -------------------------------------------------------------------------


def part_of_instance(deck: Deck, instance: str, context: str) -> Part:
    if instance not in deck.instances:
        raise DeckError(f"{context}: instance {instance!r} is not defined")
    return deck.parts[deck.instances[instance].part]


def node_exists(deck: Deck, key: NodeKey) -> bool:
    instance, label = key
    nodes = deck.assembly_nodes if instance is None else part_of_instance(deck, instance, "node reference").nodes
    return bool(np.any(nodes.labels == label))


def node_xyz(deck: Deck, key: NodeKey) -> np.ndarray:
    instance, label = key
    nodes = deck.assembly_nodes if instance is None else part_of_instance(deck, instance, "node reference").nodes
    return nodes.xyz[nodes.index_of(label)]


def resolve_nodes(deck: Deck, target: str | NodeKey, line: int) -> tuple[NodeKey, ...]:
    """The nodes a boundary or load target names: an assembly node set, or one node."""
    if isinstance(target, str):
        if target not in deck.nsets:
            own = _part_set(deck, target, "nsets")
            if own is None:
                raise DeckError(f"line {line}: node set {target!r} is not defined in the assembly")
            return own
        return deck.nsets[target]
    if not node_exists(deck, target):
        raise DeckError(f"line {line}: node {node_name(target)} does not exist")
    return (target,)


def reference_node(deck: Deck, coupling: KinematicCoupling) -> NodeKey:
    keys = resolve_nodes(deck, coupling.ref_node_set, coupling.line)
    if len(keys) != 1:
        raise DeckError(f"line {coupling.line}: coupling {coupling.name!r} needs exactly one reference node; set "
                        f"{coupling.ref_node_set!r} has {len(keys)}")
    return keys[0]


def coupled_nodes(deck: Deck, coupling: KinematicCoupling) -> tuple[NodeKey, ...]:
    """The nodes the coupling drives: the surface's node set without the reference node itself."""
    surface = deck.surfaces.get(coupling.surface)
    if not isinstance(surface, NodeSurface):
        raise DeckError(f"line {coupling.line}: coupling {coupling.name!r} needs a node-based surface; "
                        f"{coupling.surface!r} is {'not defined' if surface is None else 'element-based'}")
    reference = reference_node(deck, coupling)
    return tuple(key for key in resolve_nodes(deck, surface.nset, coupling.line) if key != reference)


def all_boundaries(deck: Deck) -> tuple[Boundary, ...]:
    return deck.model_boundaries + tuple(b for step in deck.steps for b in step.boundaries)


def prescribed_dofs(deck: Deck, key: NodeKey) -> dict[int, float]:
    """Every dof held by a boundary condition at this node, with its value (0 for fixed)."""
    held: dict[int, float] = {}
    for boundary in all_boundaries(deck):
        if key in resolve_nodes(deck, boundary.target, boundary.line):
            for dof in range(boundary.dof_first, boundary.dof_last + 1):
                held[dof] = boundary.value
    return held


# --- validation ---------------------------------------------------------------------------------


def _first_absent(deck: Deck, keys, elements: bool):
    """The first key of an assembly set, in the set's order, whose node or element does not exist (or whose instance is not
    defined); None when every one exists. One array test per instance the set names, not one pass over the part per key: the pass
    per key took time with the square of the mesh (ADR-0073 amendment 2)."""
    places: dict[str | None, list[int]] = {}
    for i, (instance, _) in enumerate(keys):
        places.setdefault(instance, []).append(i)
    first = None
    for instance, at in places.items():
        if instance is not None and (instance not in deck.instances or deck.instances[instance].part not in deck.parts):
            bad = at[0]
        else:
            part = None if instance is None else deck.parts[deck.instances[instance].part]
            if elements:
                have = None if part is None or part.elements is None else part.elements.labels
            else:
                have = deck.assembly_nodes.labels if part is None else part.nodes.labels
            if have is None:
                bad = at[0]
            else:
                found = np.isin(np.array([keys[i][1] for i in at]), have)
                bad = None if found.all() else at[int(np.flatnonzero(~found)[0])]
        if bad is not None and (first is None or bad < first):
            first = bad
    return None if first is None else keys[first]


def validate_deck(deck: Deck) -> tuple[str, ...]:
    """Every reference resolves and the model is a flat plate one of the kernels can represent; what each kernel refuses is checked
    when it is asked to solve (`membrane_limits` for the membrane). Returns notes."""
    notes: list[str] = []
    for part in deck.parts.values():
        _validate_part(deck, part)
        if part.source_note and "@" not in part.name:  # once for a part, not again for each placed copy of it
            notes.append(part.source_note)
    if deck.assembly_nodes.xyz.size and np.any(deck.assembly_nodes.xyz[:, 2] != 0):
        raise DeckError("assembly nodes have nonzero z coordinates; the membrane model is flat (z = 0)")
    for instance in deck.instances.values():
        if instance.part not in deck.parts:
            raise DeckError(f"instance {instance.name!r} names part {instance.part!r}, which is not defined")
    for name, keys in deck.nsets.items():
        absent = _first_absent(deck, keys, elements=False)
        if absent is not None and not node_exists(deck, absent):  # an instance that is not defined is refused by node_exists, by name
            raise DeckError(f"node set {name!r} names node {node_name(absent)}, which does not exist")
    for name, keys in deck.elsets.items():
        absent = _first_absent(deck, keys, elements=True)
        if absent is not None:
            instance, label = absent
            part_of_instance(deck, instance, f"element set {name!r}")
            raise DeckError(f"element set {name!r} names element {instance}.{label}, which does not exist")
    for surface in deck.surfaces.values():
        if isinstance(surface, NodeSurface) and surface.nset not in deck.nsets:
            raise DeckError(f"surface {surface.name!r} names node set {surface.nset!r}, which is not defined")
        if isinstance(surface, ElementSurface):
            for elset, _ in surface.faces:
                if elset not in deck.elsets:
                    raise DeckError(f"surface {surface.name!r} names element set {elset!r}, which is not defined")
    if not deck.steps:
        raise DeckError("the deck has no *Step; there is nothing to solve")
    _validate_boundaries(deck)
    for step in deck.steps:
        for load in step.cloads:
            resolve_nodes(deck, load.target, load.line)
            if not 1 <= load.dof <= 6:
                raise DeckError(f"line {load.line}: concentrated load on dof {load.dof}; a shell node has dofs 1 to 6")
        for load in step.dloads:
            resolve_elements(deck, load.target, load.line)
    for coupling in deck.couplings:
        notes.extend(_validate_coupling(deck, coupling))
    return tuple(notes)


def resolve_elements(deck: Deck, target: str | ElementKey, line: int) -> tuple[ElementKey, ...]:
    """The elements an assembly element set name or one `Instance.label` stands for."""
    if isinstance(target, tuple):
        instance, label = target
        part = part_of_instance(deck, instance, f"line {line}")
        if part.elements is None or not np.any(part.elements.labels == label):
            raise DeckError(f"line {line}: element {instance}.{label} does not exist")
        return (target,)
    if target not in deck.elsets:
        own = _part_set(deck, target, "elsets")
        if own is None:
            raise DeckError(f"line {line}: element set {target!r} is not defined at the assembly level")
        return own
    return deck.elsets[target]


def _part_set(deck: Deck, target: str, kind: str) -> tuple[tuple[str, int], ...] | None:
    """A set a part defines, named from the assembly as `Instance.Set` (how Abaqus/CAE writes a boundary or a load on a set made in the
    Part module): the set's labels in that instance. None when the name is not of that form or names no such set."""
    instance, dot, name = target.rpartition(".")
    if not dot or instance not in deck.instances:
        return None
    labels = getattr(deck.parts[deck.instances[instance].part], kind).get(name)
    return None if labels is None else tuple((instance, int(label)) for label in labels)


def membrane_limits(deck: Deck) -> None:
    """What the membrane kernel cannot represent, refused by name: an out-of-plane or rotational prescription with a value, a load on
    dofs 3 to 6, a distributed load, or a coupling whose reference node can rotate (ADR-0029; the flat shell of ADR-0053 takes them).
    Raises DeckError so the message names the deck line, as it did when validate_deck held these rules."""
    for boundary in all_boundaries(deck):
        for dof in range(boundary.dof_first, boundary.dof_last + 1):
            if boundary.value != 0 and dof == 3:
                raise DeckError(f"line {boundary.line}: a nonzero out-of-plane displacement (dof 3); the membrane model is in-plane only")
            if boundary.value != 0 and dof in ROTATION_DOFS:
                raise DeckError(f"line {boundary.line}: a nonzero prescribed rotation (dof {dof}); the membrane model has no rotations")
    for step in deck.steps:
        for load in step.cloads:
            if load.dof not in IN_PLANE_DOFS:
                raise DeckError(f"line {load.line}: concentrated load on dof {load.dof}; the membrane model takes dofs 1 and 2 only")
        for load in step.dloads:
            raise DeckError(f"line {load.line}: a distributed load; the membrane model takes concentrated loads on dofs 1 and 2 only")
    for coupling in deck.couplings:
        reference = reference_node(deck, coupling)
        held = prescribed_dofs(deck, reference)
        free_rotations = [dof for dof in ROTATION_DOFS if dof not in held]
        if free_rotations:
            raise DeckError(f"line {coupling.line}: reference node {node_name(reference)} of coupling {coupling.name!r} has rotation dofs "
                            f"{free_rotations} free; the membrane model represents the coupling as a rigid translation of the edge, "
                            f"so the reference node's rotations must be fixed")


def _validate_part(deck: Deck, part: Part) -> None:
    if part.nodes.xyz.size and np.any(part.nodes.xyz[:, 2] != 0):
        raise DeckError(f"part {part.name!r}: node z coordinates are not all zero; the membrane model is flat")
    for name, labels in part.nsets.items():
        missing = sorted(set(labels.tolist()) - set(part.nodes.labels.tolist()))
        if missing:
            raise DeckError(f"part {part.name!r}: node set {name!r} names nodes {missing[:5]} that the part does not define")
    if part.elements is None:
        if part.sections:
            raise DeckError(f"part {part.name!r}: has a shell section but no elements")
        return
    missing = sorted(set(part.elements.connectivity.ravel().tolist()) - set(part.nodes.labels.tolist()))
    if missing:
        raise DeckError(f"part {part.name!r}: elements name nodes {missing[:5]} that the part does not define")
    for name, labels in part.elsets.items():
        unknown = sorted(set(labels.tolist()) - set(part.elements.labels.tolist()))
        if unknown:
            raise DeckError(f"part {part.name!r}: element set {name!r} names elements {unknown[:5]} that the part does not define")
    covered: dict[int, ShellSection] = {}
    for section in part.sections:
        if section.elset not in part.elsets:
            raise DeckError(f"line {section.line}: shell section names element set {section.elset!r}, which part {part.name!r} does not define")
        if section.orientation is not None and section.orientation not in part.orientations:
            raise DeckError(f"line {section.line}: shell section names orientation {section.orientation!r}, which part {part.name!r} does not define")
        for label in part.elsets[section.elset].tolist():
            if label in covered:
                raise DeckError(f"line {section.line}: element {part.name}.{label} is in two shell sections")
            covered[label] = section
        for layer in expanded_layers(section):
            if layer.material not in deck.materials:
                raise DeckError(f"line {section.line}: layer names material {layer.material!r}, which the deck does not define")
            if deck.materials[layer.material].elastic is None:
                raise DeckError(f"line {section.line}: material {layer.material!r} has no *Elastic")
    uncovered = sorted(set(part.elements.labels.tolist()) - set(covered))
    if uncovered:
        raise DeckError(f"part {part.name!r}: elements {uncovered[:5]}{'...' if len(uncovered) > 5 else ''} have no shell section")


def _validate_boundaries(deck: Deck) -> None:
    seen: dict[tuple[NodeKey, int], tuple[float, int]] = {}
    for boundary in all_boundaries(deck):
        if not 1 <= boundary.dof_first <= boundary.dof_last <= 6:
            raise DeckError(f"line {boundary.line}: boundary dofs {boundary.dof_first}..{boundary.dof_last} are outside 1..6")
        keys = resolve_nodes(deck, boundary.target, boundary.line)
        if boundary.value != 0 and boundary.dof_first <= 3 < boundary.dof_last:
            raise DeckError(f"line {boundary.line}: one nonzero value for dofs {boundary.dof_first} to {boundary.dof_last} would be a length and an "
                            "angle at once; write translations and rotations on separate lines")
        for dof in range(boundary.dof_first, boundary.dof_last + 1):
            for key in keys:
                earlier = seen.get((key, dof))
                if earlier is not None and earlier[0] != boundary.value:
                    raise DeckError(f"line {boundary.line}: node {node_name(key)} dof {dof} is prescribed {boundary.value} here "
                                    f"and {earlier[0]} at line {earlier[1]}")
                seen[(key, dof)] = (boundary.value, boundary.line)


def _validate_coupling(deck: Deck, coupling: KinematicCoupling) -> list[str]:
    reference = reference_node(deck, coupling)
    if not set(IN_PLANE_DOFS) <= coupling.dofs:
        raise DeckError(f"line {coupling.line}: coupling {coupling.name!r} leaves an in-plane dof free; the kernels need dofs 1 and 2 coupled")
    surface = deck.surfaces.get(coupling.surface)
    if not isinstance(surface, NodeSurface):
        raise DeckError(f"line {coupling.line}: coupling {coupling.name!r} needs a node-based surface; "
                        f"{coupling.surface!r} is {'not defined' if surface is None else 'element-based'}")
    members = resolve_nodes(deck, surface.nset, coupling.line)
    notes = []
    if reference in members:
        notes.append(f"line {coupling.line}: reference node {node_name(reference)} is listed inside its own coupled set "
                     f"{surface.nset!r}; it is dropped from the coupled nodes (Abaqus runs the deck as written)")
    if len(coupled_nodes(deck, coupling)) == 0:
        raise DeckError(f"line {coupling.line}: coupling {coupling.name!r} drives no nodes")
    return notes


# --- units --------------------------------------------------------------------------------------


def to_si(deck: Deck, units: str, any_system: bool = False) -> Deck:
    """The same deck with every dimensioned number in SI base units, and `units` recorded. A deck of ours is stated in a deck system
    only; `any_system` takes any system a coupon may be stated in, for a deck someone else wrote (ADR-0105)."""
    factors = unit_factors(units) if any_system else deck_unit_factors(units)
    length, stress, force = factors["length"], factors["stress"], factors["force"]

    def scale_nodes(nodes: Nodes) -> Nodes:
        return Nodes(labels=nodes.labels, xyz=nodes.xyz * length)

    def scale_section(section: ShellSection) -> ShellSection:
        layers = tuple(layer.model_copy(update={"thickness": layer.thickness * length}) for layer in section.layers)
        shear = None if section.transverse_shear is None else tuple(k * force / length for k in section.transverse_shear)
        return section.model_copy(update={"layers": layers, "transverse_shear": shear})

    def scale_material(material: Material) -> Material:
        update: dict = {}
        if material.elastic is not None:
            e = material.elastic
            update["elastic"] = e.model_copy(update={
                "E1": e.E1 * stress, "E2": e.E2 * stress, "G12": e.G12 * stress,
                "G13": None if e.G13 is None else e.G13 * stress, "G23": None if e.G23 is None else e.G23 * stress,
            })
        if material.fail_stress is not None:
            f = material.fail_stress
            update["fail_stress"] = f.model_copy(update={
                "Xt": f.Xt * stress, "Xc": f.Xc * stress, "Yt": f.Yt * stress, "Yc": f.Yc * stress, "S": f.S * stress,
                "sigma_biax": None if f.sigma_biax is None else f.sigma_biax * stress,
            })
        if material.hashin is not None:
            h = material.hashin
            update["hashin"] = h.model_copy(update={
                "Xt": h.Xt * stress, "Xc": h.Xc * stress, "Yt": h.Yt * stress, "Yc": h.Yc * stress, "SL": h.SL * stress, "ST": h.ST * stress,
                # an energy per area is a stress times a length: what makes the move a ply fails at, 2 G / strength, a length
                "energies": None if h.energies is None else tuple(g * stress * length for g in h.energies),
            })
        return material.model_copy(update=update)

    def scale_boundary(boundary: Boundary) -> Boundary:
        # Translations (dofs 1 to 3) are lengths; rotations (dofs 4 to 6) are angles in radians, the same in every system. A nonzero
        # value that spans both is refused by validate_deck.
        if boundary.dof_last > 3:
            return boundary
        return boundary.model_copy(update={"value": boundary.value * length,
                                           "velocity": None if boundary.velocity is None else boundary.velocity * length})

    def scale_step(step: Step) -> Step:
        return step.model_copy(update={
            "boundaries": tuple(scale_boundary(b) for b in step.boundaries),
            "cloads": tuple(load.model_copy(update={"value": load.value * (force if load.dof <= 3 else force * length)}) for load in step.cloads),
            "dloads": tuple(load.model_copy(update={"value": load.value * stress}) for load in step.dloads),
            "edge_loads": tuple(load.model_copy(update={"value": load.value * force / length}) for load in step.edge_loads),
        })

    parts = {
        name: dataclasses.replace(part, nodes=scale_nodes(part.nodes), sections=tuple(scale_section(s) for s in part.sections))
        for name, part in deck.parts.items()
    }
    materials = {name: scale_material(material) for name, material in deck.materials.items()}
    for material in materials.values():
        if material.elastic is not None:
            isotropic = material.elastic.kind == "ISOTROPIC"  # its G12 is derived from E and nu, so E alone is checked
            low, high = PLAUSIBLE_ISOTROPIC_MODULUS_PA if isotropic else PLAUSIBLE_MODULUS_PA
            for modulus in ((material.elastic.E1,) if isotropic else (material.elastic.E1, material.elastic.E2, material.elastic.G12)):
                if not low <= modulus <= high:
                    warnings.warn(f"material {material.name!r}: a modulus of {modulus:.3g} Pa after converting from {units!r} is outside "
                                  f"{low / 1e9:g} GPa to {high / 1e9:g} GPa; check that the deck is really written in {units!r}", stacklevel=2)
    return dataclasses.replace(
        deck,
        parts=parts,
        instances={name: i.model_copy(update={"translation": tuple(v * length for v in i.translation), "rotation_about": tuple(v * length for v in i.rotation_about)})
                   for name, i in deck.instances.items()},
        assembly_nodes=scale_nodes(deck.assembly_nodes),
        materials=materials,
        model_boundaries=tuple(scale_boundary(b) for b in deck.model_boundaries),
        steps=tuple(scale_step(step) for step in deck.steps),
        units=units,
    )
