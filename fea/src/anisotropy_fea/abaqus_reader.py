"""Reads the subset of the Abaqus input format that the team's coupon decks use (ADR-0029).

A deck is keyword lines (`*Keyword, param=value, flag`), comment lines (`**`) and data lines. The
reader tokenizes the file into keyword blocks, then interprets each block with a handler that accepts
only the parameters and data forms listed in `fea/README.md`. Anything else is refused with the line
number (ADR-0003). Output requests cannot change the solution, so they are skipped and recorded in
`Deck.ignored_keywords`. Numbers are kept exactly as written; `read_deck` converts to SI once the
caller has stated the unit system.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .continuum_shell import CONTINUUM_SHELL_TYPES, FACES, MidSurface, mid_surface
from .model import (
    SUPPORTED_ELEMENT_TYPES,
    Amplitude,
    Boundary,
    ConcentratedLoad,
    Deck,
    DeckError,
    DistributedLoad,
    EDGE_CORNERS,
    EDGE_LABELS,
    EdgeLoad,
    Elastic,
    ElementKey,
    Elements,
    ElementSurface,
    FailStress,
    HashinDamage,
    Instance,
    KinematicCoupling,
    Layer,
    Material,
    NodeKey,
    Nodes,
    NodeSurface,
    Orientation,
    Part,
    ShellSection,
    Step,
    to_si,
    validate_deck,
)

# Output requests and job controls: they cannot change the solution, so they are skipped and recorded.
IGNORED_KEYWORDS = frozenset({
    "preprint", "restart", "output", "node output", "element output", "contact output",
    "node print", "el print", "energy output", "node file", "el file", "monitor", "print", "file format",
})

# Material properties and limits a linear static step without a temperature change never uses, and the settings of a solve that is
# not made here (an explicit step is read as a slow pull, ADR-0105 amendment 2): skipped, each with its reason, and recorded with
# the output requests. A keyword that states the model's physics is never here.
UNUSED_KEYWORDS = {
    "density": "mass is not used by a static step",
    "expansion": "no temperature change is read, so thermal expansion is not used",
    "conductivity": "heat conduction is not used by a static step",
    "specific heat": "heat capacity is not used by a static step",
    "damage stabilization": "the softening is followed one step at a time, with no viscous regularisation of an iterative solve",
    "bulk viscosity": "a damping of the explicit solve; the step is solved without mass or damping",
    "fixed mass scaling": "mass scaling speeds an explicit solve; the step is solved without mass",
    "variable mass scaling": "mass scaling speeds an explicit solve; the step is solved without mass",
}
# What `*Section Controls` may state and be skipped: settings of the element (ours has no hourglass modes to control) and what an
# explicit solve does with an element that has failed (ours keeps it, softened through). Anything else is refused.
SECTION_CONTROLS = ("name", "hourglass", "second order accuracy", "distortion control", "kinematic split", "element deletion",
                    "max degradation", "weight factor", "length ratio")
# What `*Dynamic, Explicit` may state about how its time is stepped: none of it reaches a step solved without mass.
EXPLICIT_STEPPING = ("explicit", "direct user control", "element by element", "fixed time incrementation", "scale factor", "improved dt method")

# Named boundary types and the dofs they hold (Abaqus definitions).
NAMED_BOUNDARIES = {
    "ENCASTRE": (1, 2, 3, 4, 5, 6), "PINNED": (1, 2, 3),
    "XSYMM": (1, 5, 6), "YSYMM": (2, 4, 6), "ZSYMM": (3, 4, 5),
}
REFUSED_NAMED_BOUNDARIES = ("XASYMM", "YASYMM", "ZASYMM")
MAX_GENERATED = 5_000_000  # labels all the `generate` lines of one deck may name: far above any mesh the kernel solves, far below memory
AXES_TOLERANCE = 1e-9


@dataclass(frozen=True)
class KeywordBlock:
    name: str  # lower case, single spaces, without the leading "*"
    params: dict[str, str | None]  # lower-case keys; None for a flag such as `composite`
    data: tuple[tuple[str, ...], ...]
    line: int
    data_lines: tuple[int, ...]


def tokenize(text: str) -> list[KeywordBlock]:
    """Keyword blocks in file order. Comment lines are dropped; a trailing comma leaves no empty token."""
    blocks: list[KeywordBlock] = []
    current: list | None = None
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("**"):
            continue
        if line.startswith("*"):
            if current is not None:
                blocks.append(_finish(current))
            name, params = _keyword(line, number)
            current = [name, params, [], number, []]
            continue
        if current is None:
            raise DeckError(f"line {number}: data before any keyword")
        tokens = [token.strip() for token in line.split(",")]
        if tokens and tokens[-1] == "":
            tokens.pop()
        current[2].append(tuple(tokens))
        current[4].append(number)
    if current is not None:
        blocks.append(_finish(current))
    return blocks


def _finish(current: list) -> KeywordBlock:
    name, params, data, line, data_lines = current
    return KeywordBlock(name=name, params=params, data=tuple(data), line=line, data_lines=tuple(data_lines))


def _keyword(line: str, number: int) -> tuple[str, dict[str, str | None]]:
    pieces = [piece.strip() for piece in line[1:].split(",")]
    name = re.sub(r"\s+", " ", pieces[0]).strip().lower()
    if not name:
        raise DeckError(f"line {number}: empty keyword")
    params: dict[str, str | None] = {}
    for piece in pieces[1:]:
        if not piece:
            continue
        key, _, value = piece.partition("=")
        key = re.sub(r"\s+", " ", key).strip().lower()
        if key in params:
            raise DeckError(f"line {number}: *{pieces[0]} repeats the parameter {key!r}")
        params[key] = value.strip() if "=" in piece else None
    return name, params


# --- interpretation -----------------------------------------------------------------------------


@dataclass
class _PartBuilder:
    name: str
    line: int
    labels: list[int] = field(default_factory=list)
    xyz: list[tuple[float, float, float]] = field(default_factory=list)
    element_labels: list[int] = field(default_factory=list)
    connectivity: list[tuple[int, int, int, int]] = field(default_factory=list)
    element_type: str | None = None
    nsets: dict[str, list[int]] = field(default_factory=dict)
    elsets: dict[str, list[int]] = field(default_factory=dict)
    orientations: dict[str, Orientation] = field(default_factory=dict)
    sections: list[ShellSection] = field(default_factory=list)
    # continuum shells (ADR-0105 amendment 3): their eight nodes as listed, the stack direction a section states, and what
    # `collapse` made of them
    solid: list[tuple[int, ...]] = field(default_factory=list)
    stack: str | None = None
    stack_line: int = 0
    source_type: str | None = None
    source_note: str | None = None

    def collapse(self) -> MidSurface:
        """The part's continuum shells as four-node shells on their mid-surface (`continuum_shell.mid_surface`): the nodes across the
        thickness become one, which keeps the bottom node's label, the node sets follow, and each section's plies take their share
        of the distance between the faces, a continuum shell's layer lines being relative thicknesses."""
        stack = None
        if self.stack is not None and self.stack.upper() != "ORIENTATION":
            if self.stack not in ("1", "2", "3"):
                raise DeckError(f"line {self.stack_line}: *Shell Section stack direction={self.stack} is not known; 1, 2, 3 or ORIENTATION is")
            stack = int(self.stack)
        elif self.stack is None:
            stack = 3
        mid = mid_surface(self.name, self.labels, self.xyz, self.solid, stack)
        self.source_type = self.element_type
        self.labels, self.xyz, self.connectivity, self.element_type = list(mid.labels), list(mid.xyz), list(mid.connectivity), "S4R"
        self.nsets = {name: list(dict.fromkeys(mid.kept(label) for label in labels)) for name, labels in self.nsets.items()}
        scaled = []
        for k, section in enumerate(self.sections):
            stated = sum(layer.thickness for layer in section.layers) * (2 if section.symmetric else 1)
            factor = mid.thickness / stated
            if abs(factor - 1.0) > 1e-6:
                scaled.append(f"the plies of section {section.elset!r} are stated as {stated:g} in all and take their shares of {mid.thickness:g}")
            self.sections[k] = section.model_copy(update={"layers": tuple(layer.model_copy(update={"thickness": layer.thickness * factor})
                                                                           for layer in section.layers)})
        self.source_note = (f"part {self.name!r}: {len(mid.connectivity)} continuum shells ({self.source_type}) are read as the shell on their "
                            f"mid-surface, {mid.thickness:g} thick, the two nodes across the thickness as one"
                            + ("; " + "; ".join(scaled) if scaled else "") + ". It is drawn in the plane z = 0")
        return mid

    def build(self) -> Part:
        labels = np.asarray(self.labels, dtype=int)
        if np.unique(labels).size != labels.size:
            raise DeckError(f"part {self.name!r}: node labels repeat")
        elements = None
        if self.element_labels:
            element_labels = np.asarray(self.element_labels, dtype=int)
            if np.unique(element_labels).size != element_labels.size:
                raise DeckError(f"part {self.name!r}: element labels repeat")
            elements = Elements(labels=element_labels, connectivity=np.asarray(self.connectivity, dtype=int).reshape(-1, 4),
                                element_type=self.element_type or "")
        return Part(
            name=self.name,
            nodes=Nodes(labels=labels, xyz=np.asarray(self.xyz, dtype=float).reshape(-1, 3)),
            elements=elements,
            nsets={name: np.asarray(values, dtype=int) for name, values in self.nsets.items()},
            elsets={name: np.asarray(values, dtype=int) for name, values in self.elsets.items()},
            orientations=dict(self.orientations),
            sections=tuple(section.model_copy(update={"rotation_deg": self.rotation_of(section)}) for section in self.sections),
            source_type=self.source_type, source_note=self.source_note,
        )

    def rotation_of(self, section: ShellSection) -> float:
        """The angle from global x to the section's local direction 1 (ADR-0065): the a axis of its *Orientation turned by the rotation about
        axis 3; 0 without an orientation. An orientation the part never defines is left at 0 here and refused by validate_deck."""
        orientation = self.orientations.get(section.orientation) if section.orientation is not None else None
        if orientation is None:
            return 0.0
        return float(math.degrees(math.atan2(orientation.a[1], orientation.a[0])) + orientation.rotation_deg)


@dataclass
class _StepBuilder:
    name: str
    nlgeom: bool
    line: int
    procedure: str | None = None
    time: float = 1.0
    boundaries: list[Boundary] = field(default_factory=list)
    cloads: list[ConcentratedLoad] = field(default_factory=list)
    dloads: list[DistributedLoad] = field(default_factory=list)
    edge_loads: list[EdgeLoad] = field(default_factory=list)


class _Parser:
    def __init__(self, blocks: list[KeywordBlock], source_sha256: str, source_path: str | None) -> None:
        self.blocks = blocks
        self.source_sha256 = source_sha256
        self.generated = 0  # labels named by `generate` lines so far
        self.source_path = source_path
        self.heading = ""
        self.parts: dict[str, Part] = {}
        self.part: _PartBuilder | None = None
        self.in_assembly = False
        self.assembly_seen = False
        self.instance_open: str | None = None
        self.instances: dict[str, Instance] = {}
        self.assembly_labels: list[int] = []
        self.assembly_xyz: list[tuple[float, float, float]] = []
        self.nsets: dict[str, list[NodeKey]] = {}
        self.elsets: dict[str, list[ElementKey]] = {}
        self.surfaces: dict[str, NodeSurface | ElementSurface] = {}
        self.couplings: list[KinematicCoupling] = []
        self.pending_coupling: KeywordBlock | None = None
        self.materials: dict[str, Material] = {}
        self.material: str | None = None
        self.amplitudes: dict[str, Amplitude] = {}
        self.model_boundaries: list[Boundary] = []
        self.steps: list[Step] = []
        self.step: _StepBuilder | None = None
        self.ignored: list[str] = []
        # parts of continuum shells read as their mid-surface (ADR-0105 amendment 3): what each became, its node sets as the file
        # lists them, and the thickness under each surface on its faces
        self.mids: dict[str, MidSurface] = {}
        self.solid_nsets: dict[str, dict[str, list[int]]] = {}
        self.face_thickness: dict[str, float] = {}
        self.previous: str | None = None  # the keyword before this one: *Transverse Shear Stiffness belongs to the *Shell Section just above

    def run(self) -> Deck:
        for block in self.blocks:
            if self.pending_coupling is not None and block.name != "kinematic":
                self._refuse_coupling_type(block)
            handler = HANDLERS.get(block.name)
            if handler is None:
                if block.name in IGNORED_KEYWORDS:
                    self.ignored.append(f"line {block.line}: *{block.name}")
                    continue
                if block.name in UNUSED_KEYWORDS:
                    self.ignored.append(f"line {block.line}: *{block.name} ({UNUSED_KEYWORDS[block.name]})")
                    continue
                raise DeckError(f"line {block.line}: *{block.name} is not supported by anisotropy_fea 0.1; "
                                "see fea/README.md for the supported subset")
            handler(self, block)
            self.previous = block.name
        if self.part is not None:
            raise DeckError(f"line {self.part.line}: *Part {self.part.name!r} has no *End Part")
        if self.in_assembly:
            raise DeckError("the *Assembly has no *End Assembly")
        if self.step is not None:
            raise DeckError(f"line {self.step.line}: *Step {self.step.name!r} has no *End Step")
        self._mid_surfaces()
        self._placed_parts()
        self._edge_forces()
        self._moves()
        return Deck(
            heading=self.heading,
            parts=self.parts,
            instances=self.instances,
            assembly_nodes=Nodes(labels=np.asarray(self.assembly_labels, dtype=int),
                                 xyz=np.asarray(self.assembly_xyz, dtype=float).reshape(-1, 3)),
            nsets={name: tuple(keys) for name, keys in self.nsets.items()},
            elsets={name: tuple(keys) for name, keys in self.elsets.items()},
            surfaces=dict(self.surfaces),
            couplings=tuple(self.couplings),
            materials=dict(self.materials),
            model_boundaries=tuple(self.model_boundaries),
            steps=tuple(self.steps),
            ignored_keywords=tuple(self.ignored),
            source_sha256=self.source_sha256,
            source_path=self.source_path,
            amplitudes=dict(self.amplitudes),
        )

    def _mid_surfaces(self) -> None:
        """What the file states on the nodes of continuum shells, as the shell on their mid-surface takes it (ADR-0105 amendment 3).

        A boundary along x or y must hold both faces alike, and then also holds the turn of the normal that would move one face
        past the other (about y for x, about x for y); held on one face only it would bend the plate about that face, which is
        refused. Across the thickness (z) one face is enough: a shell's normal does not stretch. Rotations stated on these nodes
        are left out, since they have none. A force is the sum over the two faces, which along x or y must carry the same. A
        coupling must take both faces of every node it takes, and then also couples the normal's turns. The node sets follow
        their nodes onto the mid-surface, and the assembly's own nodes move with the mid-surface to the plane z = 0."""
        if not self.mids:
            return

        def mid_of(key: NodeKey) -> MidSurface | None:
            instance = self.instances.get(key[0]) if key[0] is not None else None
            return self.mids.get(instance.part) if instance is not None else None

        def keys_of(target: str | NodeKey) -> list[NodeKey]:
            """The nodes a target names, as the file lists them: before the two faces become one."""
            if not isinstance(target, str):
                return [target]
            if target in self.nsets:
                return list(self.nsets[target])
            instance, dot, name = target.rpartition(".")
            if dot and instance in self.instances:
                part = self.instances[instance].part
                labels = self.solid_nsets.get(part, {}).get(name)
                if labels is None and part in self.parts:
                    labels = [int(label) for label in self.parts[part].nsets.get(name, [])]
                return [(instance, label) for label in labels or []]
            return []

        def across(key: NodeKey) -> NodeKey | None:
            mid = mid_of(key)
            return None if mid is None or key[1] not in mid.partner else (key[0], mid.partner[key[1]])

        def split(target: str | NodeKey, line: int, what: str) -> list[NodeKey]:
            """The target's nodes on continuum shells; a target that mixes them with other nodes is refused."""
            keys = keys_of(target)
            solid = [key for key in keys if across(key) is not None]
            if solid and len(solid) != len(keys):
                raise DeckError(f"line {line}: {what} names nodes of continuum shells together with other nodes; state them apart")
            return solid

        axis = {1: "x", 2: "y"}
        everything = [(None, list(self.model_boundaries))] + [(k, list(step.boundaries)) for k, step in enumerate(self.steps)]
        stated: dict[tuple[NodeKey, int], set[tuple[float, float | None, str | None]]] = {}
        for _, boundaries in everything:
            for boundary in boundaries:
                for key in keys_of(boundary.target):
                    for dof in range(boundary.dof_first, boundary.dof_last + 1):
                        stated.setdefault((key, dof), set()).add((boundary.value, boundary.velocity, boundary.amplitude))
        dropped: list[int] = []
        for k, boundaries in everything:
            made: list[Boundary] = []
            for boundary in boundaries:
                solid = split(boundary.target, boundary.line, "a boundary")
                if not solid:
                    made.append(boundary)
                    continue
                how = (boundary.value, boundary.velocity, boundary.amplitude)
                for dof in range(max(boundary.dof_first, 1), min(boundary.dof_last, 2) + 1):
                    for key in solid:
                        if how not in stated.get((across(key), dof), set()):
                            raise DeckError(f"line {boundary.line}: the boundary holds node {key[0]}.{key[1]} along {axis[dof]} and leaves the "
                                            f"node across the thickness from it ({key[0]}.{across(key)[1]}) free or held another way. Continuum "  # type: ignore[index]
                                            "shells are read as the shell on their mid-surface, where both faces are held alike")
                if boundary.dof_last > 3:
                    dropped.append(boundary.line)
                if boundary.dof_first > 3:
                    continue
                made.append(boundary.model_copy(update={"dof_last": min(boundary.dof_last, 3)}))
                # both faces alike along x: the normal does not turn about y; along y: not about x
                made += [Boundary(target=boundary.target, dof_first=turn, dof_last=turn, value=0.0, line=boundary.line)
                         for dof, turn in ((1, 5), (2, 4)) if boundary.dof_first <= dof <= boundary.dof_last]
            if k is None:
                self.model_boundaries = made
            else:
                self.steps[k] = self.steps[k].model_copy(update={"boundaries": tuple(made)})
        if dropped:
            lines = sorted(set(dropped))
            self.ignored.append(f"line {lines[0]}: *boundary rotations on continuum shell nodes"
                                + (f" (and {len(lines) - 1} more lines)" if len(lines) > 1 else "") + " (those nodes have no rotations)")

        for k, step in enumerate(self.steps):
            force: dict[tuple[NodeKey, int], float] = {}
            for load in step.cloads:
                for key in keys_of(load.target):
                    force[(key, load.dof)] = force.get((key, load.dof), 0.0) + load.value
            made_loads: list[ConcentratedLoad] = []
            for load in step.cloads:
                solid = split(load.target, load.line, "a force")
                if not solid:
                    made_loads.append(load)
                    continue
                if load.dof > 3:
                    raise DeckError(f"line {load.line}: a moment on a node of continuum shells, which has no rotations")
                listed = set(solid)
                paired = [across(key) in listed for key in solid]
                if any(paired) and not all(paired):
                    raise DeckError(f"line {load.line}: the force is on both faces of some continuum shell nodes and on one face of others; "
                                    "state the two faces alike")
                if load.dof <= 2:
                    for key in solid:
                        other = force.get((across(key), load.dof), 0.0)  # type: ignore[arg-type]
                        if abs(other - force[(key, load.dof)]) > 1e-9 * max(abs(other), abs(force[(key, load.dof)])):
                            raise DeckError(f"line {load.line}: the force along {axis[load.dof]} on node {key[0]}.{key[1]} is not the same on "
                                            "the node across the thickness from it, which bends the plate about its mid-surface: continuum "
                                            "shells are read with the same force on both faces")
                # a set with both faces becomes one node for each pair, which then carries the two forces
                made_loads.append(load.model_copy(update={"value": load.value * (2.0 if all(paired) else 1.0)}))
            self.steps[k] = self.steps[k].model_copy(update={"cloads": tuple(made_loads)})

        for k, coupling in enumerate(self.couplings):
            surface = self.surfaces.get(coupling.surface)
            if not isinstance(surface, NodeSurface):
                continue
            solid = split(surface.nset, coupling.line, f"coupling {coupling.name!r}")
            if not solid:
                continue
            listed = set(solid)
            alone = next((key for key in solid if across(key) not in listed), None)
            if alone is not None:
                raise DeckError(f"line {coupling.line}: coupling {coupling.name!r} takes node {alone[0]}.{alone[1]} and not the node across "
                                "the thickness from it; continuum shells are read with both faces coupled")
            dofs = {dof for dof in coupling.dofs if dof <= 3}
            dofs |= {turn for dof, turn in ((1, 5), (2, 4)) if dof in dofs}
            self.couplings[k] = coupling.model_copy(update={"dofs": frozenset(dofs)})

        for name, keys in self.nsets.items():
            mapped = [(key[0], mid.kept(key[1])) if (mid := mid_of(key)) is not None else key for key in keys]
            self.nsets[name] = list(dict.fromkeys(mapped))

        def remapped(target: str | NodeKey) -> str | NodeKey:
            if isinstance(target, str) or (mid := mid_of(target)) is None:
                return target
            return (target[0], mid.kept(target[1]))

        self.model_boundaries = [b.model_copy(update={"target": remapped(b.target)}) for b in self.model_boundaries]
        for k, step in enumerate(self.steps):
            self.steps[k] = step.model_copy(update={"boundaries": tuple(b.model_copy(update={"target": remapped(b.target)}) for b in step.boundaries),
                                                    "cloads": tuple(c.model_copy(update={"target": remapped(c.target)}) for c in step.cloads)})

        # the mid-surface is put in the plane z = 0, and the assembly's own nodes (reference points) move with it
        thinnest = min(mid.thickness for mid in self.mids.values())
        levels = {name: self.mids[instance.part].level + instance.translation[2] for name, instance in self.instances.items()
                  if instance.part in self.mids}
        if not levels:
            return
        level = next(iter(levels.values()))
        if any(abs(z - level) > 1e-6 * thinnest for z in levels.values()):
            raise DeckError("the model's parts of continuum shells have their mid-surfaces at different heights "
                            f"(z = {', '.join(f'{z:g}' for z in sorted(set(levels.values())))}); a flat plate in one plane is read")
        if abs(level) > 1e-6 * thinnest and any(instance.part not in self.mids for instance in self.instances.values()):
            raise DeckError(f"the continuum shells' mid-surface is at z = {level:g}, off the plane z = 0 of the model's other shells; "
                            "a flat plate in one plane is read")
        for name in levels:
            x, y, _ = self.instances[name].translation
            self.instances[name] = self.instances[name].model_copy(update={"translation": (x, y, 0.0)})
        # A reference point off the mid-surface carries the plate as one on it does only where it cannot turn about x or y: a turn
        # there would move the plate's nodes in their plane by the offset, and a force on it would bend the plate.
        placed: list[tuple[float, float, float]] = []
        for label, (x, y, z) in zip(self.assembly_labels, self.assembly_xyz):
            off = z - level
            if abs(off) > 1e-6 * thinnest and not all((0.0, None, None) in stated.get(((None, label), turn), set()) for turn in (4, 5)):
                raise DeckError(f"reference node {label} stands {abs(off):g} {'above' if off > 0 else 'below'} the plate's mid-surface "
                                f"(z = {level:g}) with its rotations about x and y free. A move or a force on it would bend the plate "
                                "about that distance, which a flat plate in its plane does not show: hold its rotations, as a grip does, "
                                "or put it at the plate's mid-thickness")
            placed.append((x, y, 0.0))
        self.assembly_xyz = placed

    def _moves(self) -> None:
        """Every boundary's `value` as the whole move its step ends at (ADR-0105 amendment 2): a displacement times its amplitude
        at the end of the step, or a velocity times the step's time (times the area under its amplitude). A boundary that moves
        must only go on: an amplitude that starts above nothing or falls is refused, as is a velocity whose amplitude changes sign."""
        step = self.steps[0] if self.steps else None

        def moved(boundary: Boundary) -> Boundary:
            if boundary.amplitude is None and boundary.velocity is None:
                if step is not None and step.procedure == "explicit" and boundary.value != 0.0:
                    raise DeckError(f"line {boundary.line}: in a *Dynamic, Explicit step a boundary that moves needs an amplitude or a "
                                    "velocity: a displacement applied all at once is not a slow pull")
                return boundary
            curve = None
            if boundary.amplitude is not None:
                curve = self.amplitudes.get(boundary.amplitude)
                if curve is None:
                    raise DeckError(f"line {boundary.line}: *Boundary names the amplitude {boundary.amplitude!r}, which the deck does not define")
            time = step.time if step is not None else 1.0
            if boundary.velocity is not None:
                if curve is not None and boundary.velocity != 0.0 and (min(a for _, a in curve.points) < 0.0 or curve.area(time) <= 0.0):
                    raise DeckError(f"line {boundary.line}: the amplitude {curve.name!r} turns the velocity back or leaves it at nothing; "
                                    "a boundary that only moves on is read")
                return boundary.model_copy(update={"value": boundary.velocity * (time if curve is None else curve.area(time))})
            assert curve is not None
            if boundary.value != 0.0 and not curve.rises(time):
                raise DeckError(f"line {boundary.line}: the amplitude {curve.name!r} does not start at nothing and only rise to the end of "
                                "the step; a boundary that only moves on is read")
            return boundary.model_copy(update={"value": boundary.value * curve.at(time)})

        self.model_boundaries = [moved(b) for b in self.model_boundaries]
        self.steps = [s.model_copy(update={"boundaries": tuple(moved(b) for b in s.boundaries)}) for s in self.steps]

    # -- helpers --

    @staticmethod
    def _params(block: KeywordBlock, allowed: tuple[str, ...], required: tuple[str, ...] = ()) -> None:
        for key in block.params:
            if key not in allowed:
                raise DeckError(f"line {block.line}: *{block.name} parameter {key!r} is not supported")
        for key in required:
            if block.params.get(key) is None:
                raise DeckError(f"line {block.line}: *{block.name} needs the parameter {key!r}")

    @staticmethod
    def _flag(block: KeywordBlock, key: str) -> bool:
        return key in block.params

    @staticmethod
    def _int(token: str, line: int, what: str) -> int:
        try:
            return int(token)
        except ValueError:
            raise DeckError(f"line {line}: {what} must be an integer; got {token!r}") from None

    @staticmethod
    def _float(token: str, line: int, what: str) -> float:
        try:
            value = float(token)
        except ValueError:
            raise DeckError(f"line {line}: {what} must be a number; got {token!r}") from None
        if value != value or value in (float("inf"), float("-inf")):
            raise DeckError(f"line {line}: {what} must be finite; got {token!r}")
        return value

    def _target(self, token: str, line: int) -> str | NodeKey:
        """A boundary or load target: a set name, `Instance.label`, or a bare assembly node label."""
        if token.isdigit():
            return (None, int(token))
        instance, dot, label = token.rpartition(".")
        if dot and label.isdigit():
            if instance not in self.instances:
                raise DeckError(f"line {line}: {token!r} names instance {instance!r}, which is not defined")
            return (instance, int(label))
        return token

    def _labels(self, block: KeywordBlock) -> list[int]:
        labels: list[int] = []
        if self._flag(block, "generate"):
            for tokens, line in zip(block.data, block.data_lines):
                if len(tokens) not in (2, 3):
                    raise DeckError(f"line {line}: a generate line is `first, last[, step]`")
                first, last = (self._int(tokens[0], line, "first label"), self._int(tokens[1], line, "last label"))
                step = self._int(tokens[2], line, "step") if len(tokens) == 3 else 1
                if step <= 0:
                    raise DeckError(f"line {line}: generate step must be positive")
                self.generated += max(0, (last - first) // step + 1)
                if self.generated > MAX_GENERATED:  # a deck from outside (ADR-0105): a range is counted before it is built
                    raise DeckError(f"line {line}: the generate lines of this deck name more than {MAX_GENERATED} labels; no mesh read here is that large")
                labels.extend(range(first, last + 1, step))
            return labels
        for tokens, line in zip(block.data, block.data_lines):
            for token in tokens:
                labels.append(self._int(token, line, "a set member"))
        return labels

    def _outside_blocks(self, block: KeywordBlock, what: str) -> None:
        if self.part is not None:
            raise DeckError(f"line {block.line}: {what} inside a *Part is not supported")
        if self.in_assembly:
            raise DeckError(f"line {block.line}: {what} inside the *Assembly is not supported")

    def _refuse_coupling_type(self, block: KeywordBlock) -> None:
        pending = self.pending_coupling
        assert pending is not None
        if block.name in ("distributing", "structural"):
            raise DeckError(f"line {block.line}: *{block.name} coupling is not supported; only *Kinematic couplings are")
        raise DeckError(f"line {pending.line}: *Coupling must be followed by *Kinematic; found *{block.name} at line {block.line}")

    # -- handlers --

    def heading_(self, block: KeywordBlock) -> None:
        self._params(block, ())
        self.heading = " ".join(" ".join(tokens) for tokens in block.data).strip()

    def part_(self, block: KeywordBlock) -> None:
        self._params(block, ("name",), required=("name",))
        if self.part is not None:
            raise DeckError(f"line {block.line}: *Part inside *Part {self.part.name!r}")
        name = block.params["name"] or ""
        if name in self.parts:
            raise DeckError(f"line {block.line}: part {name!r} is defined twice")
        self.part = _PartBuilder(name=name, line=block.line)

    def end_part_(self, block: KeywordBlock) -> None:
        if self.part is None:
            raise DeckError(f"line {block.line}: *End Part without *Part")
        if self.part.element_type in CONTINUUM_SHELL_TYPES:
            self.solid_nsets[self.part.name] = {name: list(labels) for name, labels in self.part.nsets.items()}
            self.mids[self.part.name] = self.part.collapse()
        elif self.part.stack is not None and self.part.element_type is not None:
            self.ignored.append(f"line {self.part.stack_line}: *shell section stack direction (it is a continuum shell's; a shell's plies are "
                                "stacked along its normal)")
        self.parts[self.part.name] = self.part.build()
        self.part = None

    def node_(self, block: KeywordBlock) -> None:
        self._params(block, ("system",))
        if (block.params.get("system") or "R").upper() != "R":
            raise DeckError(f"line {block.line}: *Node system {block.params['system']!r} is not supported; only rectangular coordinates are")
        if self.instance_open is not None:
            raise DeckError(f"line {block.line}: nodes inside *Instance are not supported")
        if self.part is None and not self.in_assembly:
            raise DeckError(f"line {block.line}: *Node outside a *Part or the *Assembly")
        for tokens, line in zip(block.data, block.data_lines):
            if len(tokens) not in (3, 4):
                raise DeckError(f"line {line}: a node line is `label, x, y[, z]`")
            label = self._int(tokens[0], line, "node label")
            coords = [self._float(token, line, "a coordinate") for token in tokens[1:]]
            if len(coords) == 2:
                coords.append(0.0)
            if self.part is not None:
                self.part.labels.append(label)
                self.part.xyz.append((coords[0], coords[1], coords[2]))
            else:
                self.assembly_labels.append(label)
                self.assembly_xyz.append((coords[0], coords[1], coords[2]))

    def element_(self, block: KeywordBlock) -> None:
        self._params(block, ("type", "elset"), required=("type",))
        if self.part is None:
            raise DeckError(f"line {block.line}: *Element outside a *Part is not supported")
        element_type = (block.params["type"] or "").upper()
        if element_type not in SUPPORTED_ELEMENT_TYPES + CONTINUUM_SHELL_TYPES:
            raise DeckError(f"line {block.line}: element type {element_type!r} is not supported; anisotropy_fea 0.1 reads "
                            f"{', '.join(SUPPORTED_ELEMENT_TYPES)} (four-node shells) and one layer of {', '.join(CONTINUUM_SHELL_TYPES)} "
                            "(continuum shells)")
        if self.part.element_type not in (None, element_type):
            raise DeckError(f"line {block.line}: part {self.part.name!r} mixes element types {self.part.element_type} and {element_type}")
        self.part.element_type = element_type
        labels = []
        solid = element_type in CONTINUUM_SHELL_TYPES
        for tokens, line in zip(block.data, block.data_lines):
            if len(tokens) != (9 if solid else 5):
                raise DeckError(f"line {line}: a {element_type} element line is `label, n1, n2, n3, n4{', n5, n6, n7, n8' if solid else ''}`")
            values = [self._int(token, line, "an element line entry") for token in tokens]
            self.part.element_labels.append(values[0])
            if solid:
                self.part.solid.append(tuple(values[1:]))
            else:
                self.part.connectivity.append((values[1], values[2], values[3], values[4]))
            labels.append(values[0])
        if block.params.get("elset"):
            self.part.elsets.setdefault(block.params["elset"] or "", []).extend(labels)

    def nset_(self, block: KeywordBlock) -> None:
        self._set(block, "nset")

    def elset_(self, block: KeywordBlock) -> None:
        self._set(block, "elset")

    def _set(self, block: KeywordBlock, kind: str) -> None:
        if "unsorted" in block.params:
            raise DeckError(f"line {block.line}: *{block.name} unsorted is not supported")
        self._params(block, (kind, "instance", "internal", "generate"), required=(kind,))
        name = block.params[kind] or ""
        labels = self._labels(block)
        if self.part is not None:
            if "instance" in block.params:
                raise DeckError(f"line {block.line}: *{block.name} inside a *Part cannot name an instance")
            target = self.part.nsets if kind == "nset" else self.part.elsets
            target.setdefault(name, []).extend(labels)
            return
        if not self.in_assembly:
            raise DeckError(f"line {block.line}: *{block.name} outside a *Part or the *Assembly is not supported")
        instance = block.params.get("instance")
        if instance is not None and instance not in self.instances:
            raise DeckError(f"line {block.line}: *{block.name} names instance {instance!r}, which is not defined")
        if kind == "nset":
            self.nsets.setdefault(name, []).extend((instance, label) for label in labels)
        else:
            if instance is None:
                raise DeckError(f"line {block.line}: an assembly *Elset needs instance=; the assembly has no elements of its own")
            self.elsets.setdefault(name, []).extend((instance, label) for label in labels)

    def orientation_(self, block: KeywordBlock) -> None:
        self._params(block, ("name", "system", "definition"), required=("name",))
        if (block.params.get("system") or "RECTANGULAR").upper() != "RECTANGULAR":
            raise DeckError(f"line {block.line}: *Orientation system {block.params['system']!r} is not supported")
        if "definition" in block.params:
            raise DeckError(f"line {block.line}: *Orientation definition= is not supported")
        if self.part is None:
            raise DeckError(f"line {block.line}: *Orientation outside a *Part is not supported")
        if not 1 <= len(block.data) <= 2:
            raise DeckError(f"line {block.line}: *Orientation takes one data line of axes and an optional rotation line")
        first, first_line = block.data[0], block.data_lines[0]
        if len(first) < 6:
            raise DeckError(f"line {first_line}: *Orientation axes line needs the six components of a and b")
        values = [self._float(token, first_line, "an axis component") for token in first[:6]]
        axis, angle = 3, 0.0
        if len(block.data) == 2:
            second, second_line = block.data[1], block.data_lines[1]
            if len(second) != 2:
                raise DeckError(f"line {second_line}: *Orientation rotation line is `axis, angle`")
            axis = self._int(second[0], second_line, "rotation axis")
            angle = self._float(second[1], second_line, "rotation angle")
        a, b = tuple(values[:3]), tuple(values[3:6])
        name = block.params["name"] or ""
        # Any right-handed frame in the plate's plane is read (ADR-0065): a unit a in the x-y plane, b = z cross a, and a rotation about
        # axis 3 only. The angle from global x to a, plus that rotation, becomes the section's rotation_deg in _PartBuilder.build. The
        # global axes GLOBAL_AXES with no rotation are the frame of a deck whose layer angles are counted from x.
        if abs(a[2]) > AXES_TOLERANCE:
            raise DeckError(f"line {first_line}: *Orientation {name!r} has its a axis out of the plate's plane (a_z = {a[2]:g}); the laminate axes lie in the x-y plane")
        if abs(math.hypot(a[0], a[1]) - 1.0) > AXES_TOLERANCE:
            raise DeckError(f"line {first_line}: *Orientation {name!r} has an a axis of length {math.hypot(a[0], a[1]):.12g}; write a unit vector")
        z_cross_a = (-a[1], a[0], 0.0)
        if max(abs(b[i] - z_cross_a[i]) for i in range(3)) > AXES_TOLERANCE:
            raise DeckError(f"line {first_line}: *Orientation {name!r} has b = {list(b)}, which is not z cross a = {[round(v, 12) for v in z_cross_a]}; "
                            "the laminate frame is right-handed with axis 3 along the plate normal +z")
        if axis != 3:
            raise DeckError(f"line {block.data_lines[-1]}: *Orientation {name!r} rotates about axis {axis}; only a rotation about axis 3, the plate normal, "
                            "keeps the layup in the plane")
        self.part.orientations[name] = Orientation(name=name, a=a, b=b, rotation_axis=axis, rotation_deg=angle, line=block.line)  # type: ignore[arg-type]

    def shell_section_(self, block: KeywordBlock) -> None:
        if "nodal thickness" in block.params:
            raise DeckError(f"line {block.line}: *Shell Section nodal thickness is not supported")
        self._params(block, ("elset", "composite", "orientation", "layup", "symmetric", "material", "offset", "section integration",
                             "controls",  # `controls` names a *Section Controls, which is skipped with its reason
                             "stack direction", "thickness modulus", "poisson"),  # a continuum shell's (ADR-0105 amendment 3)
                     required=("elset",))
        if self.part is None:
            raise DeckError(f"line {block.line}: *Shell Section outside a *Part is not supported")
        if block.params.get("stack direction") is not None:
            stated = (block.params["stack direction"] or "").strip()
            if self.part.stack is not None and self.part.stack.upper() != stated.upper():
                raise DeckError(f"line {block.line}: part {self.part.name!r} stacks its sections along {self.part.stack} and {stated}; one "
                                "direction for a part is read")
            if stated.upper() == "ORIENTATION" and block.params.get("orientation") is None:
                raise DeckError(f"line {block.line}: stack direction=ORIENTATION needs the section's orientation=")
            self.part.stack, self.part.stack_line = stated, block.line
        for unused, why in (("thickness modulus", "a shell on the mid-surface does not change its thickness"),
                            ("poisson", "the change of thickness under load is not followed")):
            if unused in block.params:
                self.ignored.append(f"line {block.line}: *shell section {unused} ({why})")
        offset = block.params.get("offset")
        if offset is not None:
            try:
                offset_value = float(offset)
            except ValueError:
                offset_value = None
            if offset_value != 0.0:
                raise DeckError(f"line {block.line}: *Shell Section offset={offset} is not supported; the membrane reference surface is the midplane")
        composite = self._flag(block, "composite")
        material = block.params.get("material")
        if composite and material is not None:
            raise DeckError(f"line {block.line}: a composite *Shell Section does not take material=; materials are on the layer lines")
        if not composite and material is None:
            raise DeckError(f"line {block.line}: *Shell Section needs either composite with layer lines or material=")
        if not composite and self._flag(block, "symmetric"):
            raise DeckError(f"line {block.line}: symmetric applies to a composite *Shell Section only")
        layers: list[Layer] = []
        if composite:
            if not block.data:
                raise DeckError(f"line {block.line}: a composite *Shell Section needs at least one layer line")
            for tokens, line in zip(block.data, block.data_lines):
                if len(tokens) not in (4, 5):
                    raise DeckError(f"line {line}: a layer line is `thickness, integration points, material, angle[, ply name]`")
                layers.append(Layer(
                    thickness=self._float(tokens[0], line, "layer thickness"),
                    integration_points=self._int(tokens[1], line, "layer integration points"),
                    material=tokens[2],
                    angle_deg=self._float(tokens[3], line, "layer angle"),
                    ply_name=tokens[4] if len(tokens) == 5 else None,
                ))
        else:
            if len(block.data) != 1 or len(block.data[0]) not in (1, 2):
                raise DeckError(f"line {block.line}: a homogeneous *Shell Section takes one line `thickness[, integration points]`")
            tokens, line = block.data[0], block.data_lines[0]
            layers.append(Layer(
                thickness=self._float(tokens[0], line, "shell thickness"),
                integration_points=self._int(tokens[1], line, "integration points") if len(tokens) == 2 else 5,
                material=material or "", angle_deg=0.0, ply_name=None,
            ))
        for layer in layers:
            if layer.thickness <= 0:
                raise DeckError(f"line {block.line}: a layer thickness must be positive")
        self.part.sections.append(ShellSection(
            elset=block.params["elset"] or "",
            orientation=block.params.get("orientation"),
            layup_name=block.params.get("layup"),
            symmetric=self._flag(block, "symmetric"),
            layers=tuple(layers),
            rotation_deg=0.0,  # the orientation may follow the section in the file; _PartBuilder.build sets the rotation once the part is complete
            section_integration=block.params.get("section integration"),
            line=block.line,
        ))

    def transverse_shear_stiffness_(self, block: KeywordBlock) -> None:
        """K11, K22 and K12 of the *Shell Section just above, in its local axes (1, 2), a force per length; Abaqus's fourth value, the
        slenderness compensation factor, changes nothing in our kernel and is refused unless it is Abaqus's default."""
        self._params(block, ())
        if self.part is None or self.previous != "shell section" or not self.part.sections:
            raise DeckError(f"line {block.line}: *Transverse Shear Stiffness must follow its *Shell Section's lines directly")
        if len(block.data) != 1 or not 2 <= len(block.data[0]) <= 4:
            raise DeckError(f"line {block.line}: *Transverse Shear Stiffness takes one line `K11, K22[, K12[, slenderness factor]]`")
        tokens, line = block.data[0], block.data_lines[0]
        values = [self._float(t, line, "transverse shear stiffness") for t in tokens]
        if len(values) == 4 and values[3] != 0.25:
            raise DeckError(f"line {line}: a slenderness compensation factor of {values[3]:g} is not supported; leave it out or write 0.25")
        k11, k22 = values[0], values[1]
        k12 = values[2] if len(values) >= 3 else 0.0
        if k11 <= 0.0 or k22 <= 0.0 or k12 * k12 >= k11 * k22:
            raise DeckError(f"line {line}: a transverse shear stiffness must be positive definite (K11 > 0, K22 > 0, K12^2 < K11 K22)")
        section = self.part.sections[-1]
        self.part.sections[-1] = section.model_copy(update={"transverse_shear": (k11, k22, k12)})

    def assembly_(self, block: KeywordBlock) -> None:
        self._params(block, ("name",))
        if self.part is not None:
            raise DeckError(f"line {block.line}: *Assembly inside a *Part")
        if self.assembly_seen:
            raise DeckError(f"line {block.line}: a second *Assembly")
        self.in_assembly = True
        self.assembly_seen = True

    def end_assembly_(self, block: KeywordBlock) -> None:
        if not self.in_assembly:
            raise DeckError(f"line {block.line}: *End Assembly without *Assembly")
        if self.instance_open is not None:
            raise DeckError(f"line {block.line}: *End Assembly inside *Instance {self.instance_open!r}")
        self.in_assembly = False

    def instance_(self, block: KeywordBlock) -> None:
        self._params(block, ("name", "part"), required=("name", "part"))
        if not self.in_assembly:
            raise DeckError(f"line {block.line}: *Instance outside the *Assembly")
        name, part = block.params["name"] or "", block.params["part"] or ""
        if part not in self.parts:
            raise DeckError(f"line {block.line}: *Instance names part {part!r}, which is not defined")
        if name in self.instances:
            raise DeckError(f"line {block.line}: instance {name!r} is defined twice")
        translation, turn, about = self._placement(block, name, solid=part in self.mids)
        self.instances[name] = Instance(name=name, part=part, translation=translation, rotation_deg=turn, rotation_about=about)
        self.instance_open = name

    def _placement(self, block: KeywordBlock, name: str, solid: bool = False) -> tuple[tuple[float, float, float], float, tuple[float, float]]:
        """An instance's first data line is its translation (x, y[, z]); a second line turns the translated part by an angle about the
        axis from point a to point b, both in the assembly's frame. Read: a translation in the plate's plane, and a turn about an axis
        along z, which keeps the plate in its plane; `run` then moves the part's nodes. Refused: a move along z, and a turn about any
        other axis. A part of continuum shells (`solid`) may be moved along z: its mid-surface is put in the plane z = 0 wherever it stood. Returns the translation, the turn in degrees counterclockwise seen from +z, and the point it turns about."""
        if not block.data:
            return (0.0, 0.0, 0.0), 0.0, (0.0, 0.0)
        if len(block.data) > 2:
            raise DeckError(f"line {block.data_lines[2]}: *Instance takes a translation line and at most one rotation line")
        tokens, line = block.data[0], block.data_lines[0]
        if len(tokens) not in (2, 3):
            raise DeckError(f"line {line}: an instance's translation line is `x, y[, z]`")
        moved = [self._float(token, line, "a translation") for token in tokens] + [0.0] * (3 - len(tokens))
        turn, about = 0.0, (0.0, 0.0)
        if len(block.data) == 2:
            rotation, rotation_line = block.data[1], block.data_lines[1]
            if len(rotation) != 7:
                raise DeckError(f"line {rotation_line}: an instance's rotation line is `ax, ay, az, bx, by, bz, angle`")
            ax, ay, az, bx, by, bz, angle = (self._float(token, rotation_line, "an instance's rotation") for token in rotation)
            if angle != 0.0:
                if (ax, ay) != (bx, by) or az == bz:
                    raise DeckError(f"line {rotation_line}: instance {name!r} is turned about an axis that is not along z, which takes the "
                                    "plate out of the plane z = 0; the kernels solve a flat plate in the x-y plane")
                turn, about = (angle if bz > az else -angle), (ax, ay)
        if moved[2] != 0.0 and not solid:
            raise DeckError(f"line {line}: instance {name!r} is moved by {moved[2]:g} along z, out of the plane z = 0; "
                            "the kernels solve a flat plate in the x-y plane")
        return (moved[0], moved[1], moved[2]), turn, about

    def _placed_parts(self) -> None:
        """Put each placed instance's nodes where the assembly has them: moved by the translation, then turned about the rotation's
        point (the order Abaqus applies them in). A turned part's stated material orientation turns with it, so the rotation of each section
        that names an orientation grows by the turn. The part itself is placed when the instance is its only one; an instance that shares its part gets a placed
        copy of the part under the name `part@instance`, so every reader of a part's nodes sees assembly coordinates and none applies
        the placement again."""
        uses: dict[str, int] = {}
        for instance in self.instances.values():
            uses[instance.part] = uses.get(instance.part, 0) + 1
        for name, instance in list(self.instances.items()):
            if instance.translation == (0.0, 0.0, 0.0) and instance.rotation_deg == 0.0:
                continue
            part = self.parts[instance.part]
            xyz = part.nodes.xyz + np.asarray(instance.translation, dtype=float)
            sections = part.sections
            if instance.rotation_deg != 0.0:
                c, s = math.cos(math.radians(instance.rotation_deg)), math.sin(math.radians(instance.rotation_deg))
                x, y = xyz[:, 0] - instance.rotation_about[0], xyz[:, 1] - instance.rotation_about[1]
                xyz = np.column_stack([instance.rotation_about[0] + c * x - s * y, instance.rotation_about[1] + s * x + c * y, xyz[:, 2]])
                # A section's orientation is stated in the part's frame and turns with the instance. A section with none takes its fibre
                # reference from the assembly's x axis, wherever the instance is turned to (both seen on Abaqus 2025, ADR-0105 amendment 1).
                sections = tuple(section if section.orientation is None else section.model_copy(update={"rotation_deg": section.rotation_deg + instance.rotation_deg})
                                 for section in sections)
            moved = dataclasses.replace(part, nodes=Nodes(labels=part.nodes.labels, xyz=xyz), sections=sections)
            if uses[instance.part] == 1:
                self.parts[part.name] = moved
            else:
                copy = f"{part.name}@{name}"
                self.parts[copy] = dataclasses.replace(moved, name=copy)
                self.instances[name] = instance.model_copy(update={"part": copy})
        for part_name in uses:  # a part whose every instance now has its own moved copy is no longer anybody's
            if uses[part_name] > 1 and all(instance.part != part_name for instance in self.instances.values()):
                del self.parts[part_name]

    def end_instance_(self, block: KeywordBlock) -> None:
        if self.instance_open is None:
            raise DeckError(f"line {block.line}: *End Instance without *Instance")
        self.instance_open = None

    def surface_(self, block: KeywordBlock) -> None:
        self._params(block, ("type", "name", "internal"), required=("name",))
        if not self.in_assembly:
            raise DeckError(f"line {block.line}: *Surface outside the *Assembly is not supported")
        kind = (block.params.get("type") or "ELEMENT").upper()
        name = block.params["name"] or ""
        if kind == "NODE":
            if len(block.data) != 1 or len(block.data[0]) not in (1, 2):
                raise DeckError(f"line {block.line}: a node-based *Surface takes one line `node set[, weight]`")
            tokens, line = block.data[0], block.data_lines[0]
            if len(tokens) == 2 and self._float(tokens[1], line, "surface weight") != 1.0:
                raise DeckError(f"line {line}: node surface weights other than 1 are not supported")
            self.surfaces[name] = NodeSurface(name=name, nset=tokens[0], internal=self._flag(block, "internal"))
        elif kind == "ELEMENT":
            if not block.data:
                raise DeckError(f"line {block.line}: an element-based *Surface takes lines `element set, side`")
            for tokens, line in zip(block.data, block.data_lines):
                if len(tokens) != 2:
                    raise DeckError(f"line {line}: an element-based *Surface line is `element set, side`")
            faces = [(tokens[0], tokens[1].upper()) for tokens in block.data]
            faces = [(elset, self._shell_side(name, elset, side, line)) for (elset, side), line in zip(faces, block.data_lines)]
            self.surfaces[name] = ElementSurface(name=name, elset=faces[0][0], side=faces[0][1], more=tuple(faces[1:]))
        else:
            raise DeckError(f"line {block.line}: *Surface type {kind!r} is not supported")

    def _shell_side(self, surface: str, elset: str, side: str, line: int) -> str:
        """A face of continuum shells as the shell on their mid-surface names it (ADR-0105 amendment 3): the bottom and the top are
        its SNEG and SPOS, a side face the edge it stands on. The surface is remembered with the thickness, which a pressure on
        a side face is spread over. A side of anything else is left as written."""
        if side not in FACES:
            return side
        parts = {self.instances[instance].part for instance, _ in self.elsets.get(elset, []) if instance in self.instances}
        mids = [self.mids[part] for part in parts if part in self.mids]
        if not mids:
            return side
        if len(mids) != len(parts) or len({(mid.stack, mid.thickness) for mid in mids}) != 1:
            raise DeckError(f"line {line}: surface {surface!r} lies on element set {elset!r}, which mixes continuum shells with other "
                            "elements or with continuum shells of another thickness")
        self.face_thickness[surface] = mids[0].thickness
        return mids[0].sides[side]

    def coupling_(self, block: KeywordBlock) -> None:
        if "influence radius" in block.params:
            raise DeckError(f"line {block.line}: *Coupling influence radius is not supported")
        self._params(block, ("constraint name", "ref node", "surface"), required=("constraint name", "ref node", "surface"))
        if not self.in_assembly:
            raise DeckError(f"line {block.line}: *Coupling outside the *Assembly is not supported")
        if block.data:
            raise DeckError(f"line {block.line}: *Coupling takes no data lines")
        self.pending_coupling = block

    def kinematic_(self, block: KeywordBlock) -> None:
        self._params(block, ())
        pending = self.pending_coupling
        if pending is None:
            raise DeckError(f"line {block.line}: *Kinematic without a preceding *Coupling")
        dofs: set[int] = set()
        if not block.data:
            dofs = set(range(1, 7))
        for tokens, line in zip(block.data, block.data_lines):
            if len(tokens) not in (1, 2):
                raise DeckError(f"line {line}: a *Kinematic line is `first dof[, last dof]`")
            first = self._int(tokens[0], line, "a dof")
            last = self._int(tokens[1], line, "a dof") if len(tokens) == 2 else first
            if not 1 <= first <= last <= 6:
                raise DeckError(f"line {line}: *Kinematic dofs {first}..{last} are outside 1..6")
            dofs.update(range(first, last + 1))
        self.couplings.append(KinematicCoupling(
            name=pending.params["constraint name"] or "", ref_node_set=pending.params["ref node"] or "",
            surface=pending.params["surface"] or "", dofs=frozenset(dofs), line=pending.line,
        ))
        self.pending_coupling = None

    def material_(self, block: KeywordBlock) -> None:
        self._params(block, ("name",), required=("name",))
        self._outside_blocks(block, "*Material")
        if self.step is not None:
            raise DeckError(f"line {block.line}: *Material inside a *Step is not supported")
        name = block.params["name"] or ""
        if name in self.materials:
            raise DeckError(f"line {block.line}: material {name!r} is defined twice")
        self.materials[name] = Material(name=name, elastic=None, fail_stress=None, line=block.line)
        self.material = name

    def _open_material(self, block: KeywordBlock) -> Material:
        if self.material is None:
            raise DeckError(f"line {block.line}: *{block.name} outside a *Material")
        return self.materials[self.material]

    def elastic_(self, block: KeywordBlock) -> None:
        if "dependencies" in block.params:
            raise DeckError(f"line {block.line}: *Elastic dependencies= (field-variable dependence) is not supported")
        self._params(block, ("type",))
        material = self._open_material(block)
        if material.elastic is not None:
            raise DeckError(f"line {block.line}: material {material.name!r} has two *Elastic definitions")
        kind = (block.params.get("type") or "ISOTROPIC").upper()
        if kind == "ENGINEERING CONSTANTS":
            self.materials[material.name] = material.model_copy(update={"elastic": self._engineering_constants(block, material.name)})
            return
        if len(block.data) != 1:
            raise DeckError(f"line {block.line}: *Elastic with {len(block.data)} data lines; temperature-dependent elasticity is not supported")
        tokens, line = block.data[0], block.data_lines[0]
        if kind == "LAMINA":
            if len(tokens) != 6:
                raise DeckError(f"line {line}: *Elastic, type=LAMINA takes exactly `E1, E2, nu12, G12, G13, G23` "
                                f"(a seventh value would be a temperature, which is not supported)")
            values = [self._float(token, line, "an elastic constant") for token in tokens]
            elastic = Elastic(kind="LAMINA", E1=values[0], E2=values[1], nu12=values[2], G12=values[3], G13=values[4], G23=values[5])
        elif kind == "ISOTROPIC":
            if len(tokens) != 2:
                raise DeckError(f"line {line}: isotropic *Elastic takes exactly `E, nu` (a third value would be a temperature)")
            E, nu = (self._float(token, line, "an elastic constant") for token in tokens)
            elastic = Elastic(kind="ISOTROPIC", E1=E, E2=E, nu12=nu, G12=E / (2.0 * (1.0 + nu)))
        else:
            raise DeckError(f"line {block.line}: *Elastic type {kind!r} is not supported; LAMINA, ENGINEERING CONSTANTS and isotropic are")
        self.materials[material.name] = material.model_copy(update={"elastic": elastic})

    def _engineering_constants(self, block: KeywordBlock, material: str) -> Elastic:
        """`*Elastic, type=ENGINEERING CONSTANTS`: nine constants over two data lines, `E1, E2, E3, nu12, nu13, nu23, G12, G13` and
        `G23`. A shell uses the in-plane four and the two transverse shear moduli, the same six a LAMINA states; E3, nu13 and nu23
        belong to the thickness direction, which a shell's plane stress leaves out, and are recorded as not used."""
        tokens = [token for row in block.data for token in row]
        last = block.data_lines[-1] if block.data_lines else block.line
        if len(block.data) != 2 or len(block.data[0]) != 8 or len(tokens) != 9:
            raise DeckError(f"line {last}: *Elastic, type=ENGINEERING CONSTANTS takes `E1, E2, E3, nu12, nu13, nu23, G12, G13` and then `G23` "
                            "(a further value would be a temperature, which is not supported)")
        values = [self._float(token, block.data_lines[0] if k < 8 else block.data_lines[1], "an elastic constant") for k, token in enumerate(tokens)]
        self.ignored.append(f"line {block.line}: E3, nu13 and nu23 of material {material} (a shell's plane stress does not use the thickness direction)")
        return Elastic(kind="LAMINA", E1=values[0], E2=values[1], nu12=values[3], G12=values[6], G13=values[7], G23=values[8])

    def fail_stress_(self, block: KeywordBlock) -> None:
        self._params(block, ())
        material = self._open_material(block)
        if material.fail_stress is not None:
            raise DeckError(f"line {block.line}: material {material.name!r} has two *Fail Stress definitions")
        if len(block.data) != 1 or not 5 <= len(block.data[0]) <= 7:
            raise DeckError(f"line {block.line}: *Fail Stress takes one line `Xt, Xc, Yt, Yc, S[, f*[, sigma_biax]]`")
        tokens, line = block.data[0], block.data_lines[0]
        values = [self._float(token, line, "a strength") for token in tokens]
        self.materials[material.name] = material.model_copy(update={"fail_stress": FailStress(
            Xt=values[0], Xc=values[1], Yt=values[2], Yc=values[3], S=values[4],
            f_star=values[5] if len(values) > 5 else None, sigma_biax=values[6] if len(values) > 6 else None,
        )})

    def damage_initiation_(self, block: KeywordBlock) -> None:
        """`*Damage Initiation, criterion=HASHIN`: one line `Xt, Xc, Yt, Yc, SL, ST`. `alpha`, the share of the shear in the fibre
        tension mode, is read at 0 (Abaqus's default, Hashin's 1973 form) and refused at any other value."""
        self._params(block, ("criterion", "alpha"), required=("criterion",))
        material = self._open_material(block)
        criterion = (block.params["criterion"] or "").upper()
        if criterion != "HASHIN":
            raise DeckError(f"line {block.line}: *Damage Initiation criterion {block.params['criterion']!r} is not supported; HASHIN (a ply's four "
                            "modes) is")
        if material.hashin is not None:
            raise DeckError(f"line {block.line}: material {material.name!r} has two *Damage Initiation definitions")
        alpha = block.params.get("alpha")
        if alpha is not None and self._float(alpha, block.line, "alpha") != 0.0:
            raise DeckError(f"line {block.line}: *Damage Initiation alpha={alpha} (shear in the fibre tension mode) is not supported; alpha=0 is")
        if len(block.data) != 1 or len(block.data[0]) != 6:
            raise DeckError(f"line {block.line}: *Damage Initiation, criterion=HASHIN takes one line `Xt, Xc, Yt, Yc, SL, ST` "
                            "(a seventh value would be a temperature, which is not supported)")
        line = block.data_lines[0]
        values = [abs(self._float(token, line, "a strength")) for token in block.data[0]]
        if min(values) <= 0.0:
            raise DeckError(f"line {line}: every strength of *Damage Initiation must be above zero")
        self.materials[material.name] = material.model_copy(update={"hashin": HashinDamage(
            Xt=values[0], Xc=values[1], Yt=values[2], Yc=values[3], SL=values[4], ST=values[5], line=block.line)})

    def damage_evolution_(self, block: KeywordBlock) -> None:
        """`*Damage Evolution, type=ENERGY` under a Hashin `*Damage Initiation`: one line of the four modes' fracture energies,
        fibre tension, fibre compression, matrix tension, matrix compression, each softening in a straight line."""
        self._params(block, ("type", "softening"), required=("type",))
        material = self._open_material(block)
        if self.previous != "damage initiation" or material.hashin is None:
            raise DeckError(f"line {block.line}: *Damage Evolution must follow the *Damage Initiation it belongs to")
        if (block.params["type"] or "").upper() != "ENERGY":
            raise DeckError(f"line {block.line}: *Damage Evolution type {block.params['type']!r} is not supported; ENERGY (fracture energies) is")
        if (block.params.get("softening") or "LINEAR").upper() != "LINEAR":
            raise DeckError(f"line {block.line}: *Damage Evolution softening {block.params['softening']!r} is not supported; LINEAR is")
        if len(block.data) != 1 or len(block.data[0]) != 4:
            raise DeckError(f"line {block.line}: *Damage Evolution, type=ENERGY takes one line of four fracture energies: fibre tension, "
                            "fibre compression, matrix tension, matrix compression")
        line = block.data_lines[0]
        energies = tuple(self._float(token, line, "a fracture energy") for token in block.data[0])
        if min(energies) <= 0.0:
            raise DeckError(f"line {line}: every fracture energy of *Damage Evolution must be above zero")
        self.materials[material.name] = material.model_copy(update={"hashin": material.hashin.model_copy(update={"energies": energies})})

    def section_controls_(self, block: KeywordBlock) -> None:
        """`*Section Controls`: settings of Abaqus's element and of what its explicit solve does with a failed one. Skipped with the
        reason; a `max degradation` under one, which would leave a failed ply some of its stiffness, is refused."""
        self._params(block, SECTION_CONTROLS)
        most = block.params.get("max degradation")
        if most is not None and self._float(most, block.line, "max degradation") < 0.99:
            raise DeckError(f"line {block.line}: *Section Controls max degradation={most} is not supported: a ply softened through keeps a "
                            "thousandth of its stiffness here")
        self.ignored.append(f"line {block.line}: *section controls (settings of Abaqus's element and of deleting failed elements; a ply "
                            "softened through stays, with a thousandth of its stiffness)")

    def amplitude_(self, block: KeywordBlock) -> None:
        """`*Amplitude`: pairs `time, amplitude` over the step's time, joined by straight lines (TABULAR) or by smooth steps."""
        self._params(block, ("name", "definition", "time", "value"), required=("name",))
        self._outside_blocks(block, "*Amplitude")
        name = block.params["name"] or ""
        if name in self.amplitudes:
            raise DeckError(f"line {block.line}: amplitude {name!r} is defined twice")
        definition = re.sub(r"\s+", " ", (block.params.get("definition") or "TABULAR").upper())
        if definition not in ("TABULAR", "SMOOTH STEP"):
            raise DeckError(f"line {block.line}: *Amplitude definition {block.params['definition']!r} is not supported; TABULAR and SMOOTH STEP are")
        if (block.params.get("value") or "RELATIVE").upper() != "RELATIVE":
            raise DeckError(f"line {block.line}: *Amplitude value={block.params['value']} is not supported; RELATIVE (a factor on the value) is")
        if re.sub(r"\s+", " ", (block.params.get("time") or "STEP TIME").upper()) not in ("STEP TIME", "TOTAL TIME"):
            raise DeckError(f"line {block.line}: *Amplitude time={block.params['time']} is not supported")
        tokens = [(token, line) for row, line in zip(block.data, block.data_lines) for token in row]
        if len(tokens) < 4 or len(tokens) % 2:
            raise DeckError(f"line {block.line}: *Amplitude takes pairs `time, amplitude`, at least two")
        numbers = [self._float(token, line, "an amplitude value") for token, line in tokens]
        points = tuple(zip(numbers[0::2], numbers[1::2]))
        if any(later[0] <= earlier[0] for earlier, later in zip(points, points[1:])):
            raise DeckError(f"line {block.line}: the times of *Amplitude {name!r} must rise")
        self.amplitudes[name] = Amplitude(name=name, points=points, smooth=definition == "SMOOTH STEP", line=block.line)

    def step_(self, block: KeywordBlock) -> None:
        if "perturbation" in block.params:
            raise DeckError(f"line {block.line}: *Step perturbation is not supported")
        self._params(block, ("name", "nlgeom", "inc"))
        self._outside_blocks(block, "*Step")
        if self.step is not None:
            raise DeckError(f"line {block.line}: *Step inside *Step {self.step.name!r}")
        if self.steps:
            raise DeckError(f"line {block.line}: a second *Step is not supported; anisotropy_fea 0.1 solves one linear static step")
        nlgeom = (block.params.get("nlgeom") or "NO").upper()
        if nlgeom == "YES":
            raise DeckError(f"line {block.line}: nlgeom=YES (geometric nonlinearity) is not supported; the kernel is linear")
        self.material = None
        self.step = _StepBuilder(name=block.params.get("name") or f"step at line {block.line}", nlgeom=False, line=block.line)

    def static_(self, block: KeywordBlock) -> None:
        if block.params:
            raise DeckError(f"line {block.line}: *Static parameters {sorted(block.params)} are not supported (a plain linear static step is)")
        if self.step is None:
            raise DeckError(f"line {block.line}: *Static outside a *Step")
        if self.step.procedure is not None:
            raise DeckError(f"line {block.line}: a second procedure in *Step {self.step.name!r}")
        if len(block.data) > 1:
            raise DeckError(f"line {block.line}: *Static takes at most one data line")
        self.step.procedure = "static"
        if block.data and len(block.data[0]) >= 2 and block.data[0][1]:  # `first increment, time period, ...`: where an amplitude ends
            self.step.time = self._period(block.data[0][1], block.data_lines[0])

    def _period(self, token: str, line: int) -> float:
        period = self._float(token, line, "the step's time period")
        if period <= 0.0:
            raise DeckError(f"line {line}: the step's time period must be above zero")
        return period

    def dynamic_(self, block: KeywordBlock) -> None:
        """`*Dynamic, Explicit` with one line `, time period`: read as a slow pull (ADR-0105 amendment 2). The step is solved
        without mass or damping, as a static one; its time says only how far a velocity moves a boundary and where an amplitude
        ends. A dynamic step of the implicit solver is refused."""
        if "explicit" not in block.params:
            raise DeckError(f"line {block.line}: *Dynamic without EXPLICIT (an implicit dynamic step) is not supported")
        self._params(block, EXPLICIT_STEPPING)
        if self.step is None:
            raise DeckError(f"line {block.line}: *Dynamic outside a *Step")
        if self.step.procedure is not None:
            raise DeckError(f"line {block.line}: a second procedure in *Step {self.step.name!r}")
        if len(block.data) != 1 or len(block.data[0]) < 2 or not block.data[0][1]:
            raise DeckError(f"line {block.line}: *Dynamic, Explicit takes one line `, time period`")
        self.step.procedure = "explicit"
        self.step.time = self._period(block.data[0][1], block.data_lines[0])
        self.ignored.append(f"line {block.line}: the mass and the rate of *dynamic, explicit (the step is read as a slow pull: solved "
                            "without mass, at each move in turn)")

    def end_step_(self, block: KeywordBlock) -> None:
        if self.step is None:
            raise DeckError(f"line {block.line}: *End Step without *Step")
        if self.step.procedure is None:
            raise DeckError(f"line {self.step.line}: *Step {self.step.name!r} has no *Static procedure")
        if self.step.procedure == "explicit" and (self.step.cloads or self.step.dloads):
            raise DeckError(f"line {self.step.line}: a force or a pressure in a *Dynamic, Explicit step is not supported: the step is read as "
                            "a slow pull by a boundary that moves")
        self.steps.append(Step(name=self.step.name, nlgeom=self.step.nlgeom, boundaries=tuple(self.step.boundaries),
                               cloads=tuple(self.step.cloads), dloads=tuple(self.step.dloads), edge_loads=tuple(self.step.edge_loads),
                               line=self.step.line, procedure=self.step.procedure, time=self.step.time))
        self.step = None

    def boundary_(self, block: KeywordBlock) -> None:
        self._params(block, ("type", "amplitude", "op"))
        kind = (block.params.get("type") or "DISPLACEMENT").upper()
        if kind not in ("DISPLACEMENT", "VELOCITY"):
            raise DeckError(f"line {block.line}: *Boundary type {block.params['type']!r} is not supported")
        if self.part is not None or self.instance_open is not None:
            raise DeckError(f"line {block.line}: *Boundary inside a *Part or *Instance is not supported")
        velocity = kind == "VELOCITY"
        amplitude = block.params.get("amplitude")
        if (velocity or amplitude is not None) and self.step is None:
            raise DeckError(f"line {block.line}: a *Boundary with a velocity or an amplitude belongs inside a *Step")
        if velocity and (self.step.procedure != "explicit"):
            raise DeckError(f"line {block.line}: *Boundary, type=VELOCITY is read in a *Dynamic, Explicit step, after its *Dynamic line, where "
                            "it moves the boundary by the velocity over the step's time")
        for tokens, line in zip(block.data, block.data_lines):
            if len(tokens) < 2:
                raise DeckError(f"line {line}: a boundary line is `node or set, first dof[, last dof[, value]]` or `node or set, TYPE`")
            target = self._target(tokens[0], line)
            if not tokens[1].lstrip("-").isdigit():
                kind = tokens[1].upper()
                if kind in REFUSED_NAMED_BOUNDARIES:
                    raise DeckError(f"line {line}: boundary type {kind} is not supported")
                if kind not in NAMED_BOUNDARIES:
                    raise DeckError(f"line {line}: boundary type {kind!r} is not known")
                if len(tokens) != 2:
                    raise DeckError(f"line {line}: a named boundary type takes no further values")
                if velocity:
                    raise DeckError(f"line {line}: a named boundary type holds; it states no velocity")
                for dof in NAMED_BOUNDARIES[kind]:
                    self._add_boundary(Boundary(target=target, dof_first=dof, dof_last=dof, value=0.0, line=line))
                continue
            if len(tokens) > 4:
                raise DeckError(f"line {line}: a boundary line has at most four entries")
            first = self._int(tokens[1], line, "first dof")
            last = self._int(tokens[2], line, "last dof") if len(tokens) >= 3 and tokens[2] else first
            value = self._float(tokens[3], line, "prescribed value") if len(tokens) == 4 else 0.0
            if velocity and last > 3 and value != 0.0:
                raise DeckError(f"line {line}: a velocity of a rotation is not supported")
            self._add_boundary(Boundary(target=target, dof_first=first, dof_last=last, value=0.0 if velocity else value, line=line,
                                        velocity=value if velocity else None, amplitude=amplitude))

    def _add_boundary(self, boundary: Boundary) -> None:
        if self.step is not None:
            self.step.boundaries.append(boundary)
        else:
            self.model_boundaries.append(boundary)

    def cload_(self, block: KeywordBlock) -> None:
        self._params(block, ())
        if self.step is None:
            raise DeckError(f"line {block.line}: *Cload outside a *Step is not supported")
        for tokens, line in zip(block.data, block.data_lines):
            if len(tokens) != 3:
                raise DeckError(f"line {line}: a concentrated load line is `node or set, dof, value`")
            self.step.cloads.append(ConcentratedLoad(target=self._target(tokens[0], line), dof=self._int(tokens[1], line, "load dof"),
                                                     value=self._float(tokens[2], line, "load value"), line=line))

    def dload_(self, block: KeywordBlock) -> None:
        """`*Dload` with the P label only: `element set or Instance.label, P, pressure` (ADR-0053). On a shell element Abaqus applies
        a positive P along the element normal; a `DistributedLoad` is positive against it, so the value changes sign here (ADR-0053
        amendment 1)."""
        self._params(block, ())
        if self.step is None:
            raise DeckError(f"line {block.line}: *Dload outside a *Step is not supported")
        for tokens, line in zip(block.data, block.data_lines):
            if len(tokens) != 3:
                raise DeckError(f"line {line}: a distributed load line is `element set or element, P, pressure`")
            label = tokens[1].upper()
            if label != "P":
                raise DeckError(f"line {line}: distributed load label {tokens[1]!r} is not supported; P (a uniform pressure on the shell) is")
            self.step.dloads.append(DistributedLoad(target=self._element_target(tokens[0], line), label=label,
                                                    value=-self._float(tokens[2], line, "pressure"), line=line))

    def dsload_(self, block: KeywordBlock) -> None:
        """`*Dsload`: a load on a surface of shell elements, `surface, label, value`. P on a face is a pressure: positive, it pushes
        onto the face, so on SPOS it is a `DistributedLoad` of the same value and on SNEG of the opposite one. EDNOR, EDSHR and EDTRA
        on an edge (E1 to E4) are forces per length of edge, kept as `EdgeLoad` and turned into nodal forces once the parts stand
        where the assembly puts them (`_edge_forces`). `op` and `follower` are read and change nothing here: there is one step, and
        with small displacements a load that follows the surface is the same load."""
        self._params(block, ("op", "follower"))
        if self.step is None:
            raise DeckError(f"line {block.line}: *Dsload outside a *Step is not supported")
        for tokens, line in zip(block.data, block.data_lines):
            if len(tokens) != 3:
                raise DeckError(f"line {line}: a surface load line is `surface, label, value`")
            surface, label = self.surfaces.get(tokens[0]), tokens[1].upper()
            if not isinstance(surface, ElementSurface):
                raise DeckError(f"line {line}: *Dsload names surface {tokens[0]!r}, which is "
                                f"{'not defined' if surface is None else 'a node surface; a load acts on an element surface'}")
            value = self._float(tokens[2], line, "a surface load")
            sides = {side for _, side in surface.faces}
            if label == "P" and not (surface.name in self.face_thickness and sides <= set(EDGE_CORNERS)):
                if not sides <= {"SPOS", "SNEG"}:
                    raise DeckError(f"line {line}: a pressure (P) acts on a shell's face, SPOS or SNEG; surface {surface.name!r} lies on "
                                    f"{', '.join(sorted(sides))}. On an edge the labels are {', '.join(EDGE_LABELS)}")
                for elset, side in surface.faces:
                    self.step.dloads.append(DistributedLoad(target=elset, label="P", value=value if side == "SPOS" else -value, line=line))
            elif label in EDGE_LABELS:
                if not sides <= set(EDGE_CORNERS):
                    raise DeckError(f"line {line}: {label} acts on a shell's edge, E1 to E4; surface {surface.name!r} lies on "
                                    f"{', '.join(sorted(sides))}")
                self.step.edge_loads.append(EdgeLoad(surface=surface.name, label=label, value=value, line=line))
            elif label == "P" and surface.name in self.face_thickness and sides <= set(EDGE_CORNERS):
                # a pressure on a side face of continuum shells: the same force on the mid-surface's edge, per length of it, pushing
                # into the element as a pressure does (ADR-0105 amendment 3)
                self.step.edge_loads.append(EdgeLoad(surface=surface.name, label="EDNOR", value=value * self.face_thickness[surface.name], line=line))
            else:
                raise DeckError(f"line {line}: surface load label {tokens[1]!r} is not supported; P on a shell's face and "
                                f"{', '.join(EDGE_LABELS)} on its edges are")

    def _edge_forces(self) -> None:
        """Each edge load as nodal forces, added to its step's concentrated loads with the load's tag: on every element edge of the
        surface, half the edge's force at each of its two nodes. Directions as Abaqus 2025 applies them (ADR-0105 amendment 1): EDNOR
        into the element, EDSHR from the edge's first node to its second as the element lists them, EDTRA along the element normal."""
        for k, step in enumerate(self.steps):
            made: list[ConcentratedLoad] = []
            for load in step.edge_loads:
                surface = self.surfaces[load.surface]
                forces: dict[tuple[str, int, int], float] = {}
                for elset, side in surface.faces:  # type: ignore[union-attr]
                    if elset not in self.elsets:
                        raise DeckError(f"line {load.line}: surface {load.surface!r} names element set {elset!r}, which is not defined")
                    first, second = EDGE_CORNERS[side]
                    for instance, label in self.elsets[elset]:
                        part = self.parts[self.instances[instance].part]
                        rows = np.flatnonzero(part.elements.labels == label) if part.elements is not None else np.empty(0, dtype=int)
                        if rows.size != 1:
                            raise DeckError(f"line {load.line}: surface {load.surface!r} names element {instance}.{label}, which does not exist")
                        corners = [int(n) for n in part.elements.connectivity[rows[0]]]  # type: ignore[union-attr]
                        xy = np.array([part.nodes.xyz[part.nodes.index_of(n)][:2] for n in corners])
                        area = 0.5 * float(np.sum(xy[:, 0] * np.roll(xy[:, 1], -1) - np.roll(xy[:, 0], -1) * xy[:, 1]))
                        normal = 1.0 if area > 0 else -1.0  # the element normal along z: +z for counterclockwise nodes
                        along = xy[second] - xy[first]
                        length = float(np.hypot(*along))
                        if length == 0.0:
                            raise DeckError(f"line {load.line}: element {instance}.{label} has an edge of no length")
                        tx, ty = along / length
                        direction = {"EDNOR": (-normal * ty, normal * tx, 0.0), "EDSHR": (tx, ty, 0.0), "EDTRA": (0.0, 0.0, normal)}[load.label]
                        for node in (corners[first], corners[second]):
                            for dof, component in enumerate(direction, start=1):
                                forces[(instance, node, dof)] = forces.get((instance, node, dof), 0.0) + 0.5 * load.value * length * component
                largest = max((abs(f) for f in forces.values()), default=0.0)
                made += [ConcentratedLoad(target=(instance, node), dof=dof, value=f, line=load.line, edge=load.tag)
                         for (instance, node, dof), f in sorted(forces.items()) if abs(f) > 1e-12 * largest]
            if made:
                self.steps[k] = step.model_copy(update={"cloads": step.cloads + tuple(made)})

    def _element_target(self, token: str, line: int) -> str | ElementKey:
        """A distributed load target: an assembly element set name or `Instance.label`."""
        instance, dot, label = token.rpartition(".")
        if dot and label.isdigit():
            if instance not in self.instances:
                raise DeckError(f"line {line}: {token!r} names instance {instance!r}, which is not defined")
            return (instance, int(label))
        if token.isdigit():
            raise DeckError(f"line {line}: a bare element label {token!r} names no instance; write Instance.label or an assembly element set")
        return token


HANDLERS = {
    "heading": _Parser.heading_,
    "part": _Parser.part_,
    "end part": _Parser.end_part_,
    "node": _Parser.node_,
    "element": _Parser.element_,
    "nset": _Parser.nset_,
    "elset": _Parser.elset_,
    "orientation": _Parser.orientation_,
    "shell section": _Parser.shell_section_,
    "transverse shear stiffness": _Parser.transverse_shear_stiffness_,
    "assembly": _Parser.assembly_,
    "end assembly": _Parser.end_assembly_,
    "instance": _Parser.instance_,
    "end instance": _Parser.end_instance_,
    "surface": _Parser.surface_,
    "coupling": _Parser.coupling_,
    "kinematic": _Parser.kinematic_,
    "material": _Parser.material_,
    "elastic": _Parser.elastic_,
    "fail stress": _Parser.fail_stress_,
    "damage initiation": _Parser.damage_initiation_,
    "damage evolution": _Parser.damage_evolution_,
    "section controls": _Parser.section_controls_,
    "amplitude": _Parser.amplitude_,
    "dynamic": _Parser.dynamic_,
    "step": _Parser.step_,
    "static": _Parser.static_,
    "end step": _Parser.end_step_,
    "boundary": _Parser.boundary_,
    "cload": _Parser.cload_,
    "dload": _Parser.dload_,
    "dsload": _Parser.dsload_,
}

SUPPORTED_KEYWORDS = tuple(sorted(HANDLERS))


def parse_deck(text: str, source_path: str | None = None) -> Deck:
    """The deck as written: unitless, unvalidated. Refuses anything outside the supported subset."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return _Parser(tokenize(text), digest, source_path).run()


def read_deck(path: Path | str, units: str) -> Deck:
    """Parse, validate and convert a deck file to SI. `units` must name the system the file is written in."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    deck = parse_deck(text, source_path=str(path))
    notes = validate_deck(deck)
    converted = to_si(deck, units)
    return dataclasses.replace(converted, notes=notes)
