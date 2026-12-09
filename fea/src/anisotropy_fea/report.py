"""The numbers a model comparison document is made of (ADR-0031).

A comparison record (`compare.py`) holds the reference solver's numbers for one model. A document about that model
needs, beside the record itself: every compared value next to the kernel's with its error in several forms, the
statistics per result group, where each element sits so the errors can be drawn on the mesh, and a hand check from
classical laminate theory computed by the engine. All of that is assembled here, in the record's units, with no
typesetting; `docs/models/build.py` turns it into LaTeX. Nothing in this module invents a number: every value is the
reference solver's, the kernel's, or the engine's.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np

from anisotropy_engine.cases import Comparison
from anisotropy_engine.engineering import EngineeringConstants, engineering_constants
from anisotropy_engine.laminate import Ply, abd_matrices
from anisotropy_engine.mixed import mixed_response
from anisotropy_engine.response import ply_surfaces

from .abaqus_reader import read_deck
from .cases import GROUPS, PLY_GROUPS, element_name
from .compare import compare_record, record_as_case
from .kernel import solve_deck
from .mesh import KernelError
from .model import Deck, NodeKey, all_boundaries, coupled_nodes, expanded_layers, node_name, reference_node, resolve_nodes
from .recovery import FailureField, element_ply_states, ply_ratio_per_ply, read_ratios
from .results import MembraneSolution, ShellSolution, Solution
from .units import UNIT_LABEL, from_si, to_si

# Component names per result group, in the order the record lists them.
COMPONENTS: dict[str, tuple[str, ...]] = {
    "rf": ("RF_x", "RF_y"),
    "u": ("u", "v"),
    "strain": ("eps_x", "eps_y", "gamma_xy"),
    "section_force": ("N_x", "N_y", "N_xy"),
    "ply_stress_local": ("sigma_1", "sigma_2", "tau_12"),
    "ply_strain_local": ("eps_1", "eps_2", "gamma_12"),
    "ply_mises": ("sigma_M",),
    "fpf": ("ratio",),
    # The bending groups (ADR-0053), in the order cases.GROUPS gives their vectors.
    "w": ("w",),
    "rotation": ("theta_x", "theta_y"),
    "rf_z": ("RF_z",),
    "curvature": ("kappa_x", "kappa_y", "kappa_xy"),
    "moment": ("M_x", "M_y", "M_xy"),
    "shear_force": ("Q_x", "Q_y"),
}
# Unit kind (units.py) of each group; None for dimensionless groups.
GROUP_KIND: dict[str, str | None] = {**{g: GROUPS[g][0] for g in GROUPS}, **{g: PLY_GROUPS[g][0] for g in PLY_GROUPS}, "fpf": None}
KEY = re.compile(r"^(?P<group>\w+)\[(?P<name>[^\]]+)\](?:\[(?P<ply>[^\]]+)\])?\[(?P<component>\d+)\]$")


@dataclass(frozen=True)
class ComparisonRow:
    """One compared number with its error, in the record's units."""

    key: str
    group: str
    name: str  # node, node set, element or criterion
    ply: int | None  # bottom ply is 1; None outside the ply groups
    component: int
    reference: float
    kernel: float
    allowed: float  # the largest accepted absolute difference, tolerance and floor applied
    face: str | None = None  # a shell ply's face, "bottom" or "top", from a "1:bottom" label; None for a membrane's ply and outside the plies

    @property
    def difference(self) -> float:
        """Kernel minus reference."""
        return self.kernel - self.reference

    @property
    def agrees(self) -> bool:
        return abs(self.difference) <= self.allowed

    @property
    def relative(self) -> float:
        """|difference| / |reference|; nan when the reference is zero."""
        return abs(self.difference) / abs(self.reference) if self.reference != 0 else math.nan

    @property
    def of_allowed(self) -> float:
        """|difference| / allowed: below 1 agrees."""
        return abs(self.difference) / self.allowed

    @property
    def component_name(self) -> str:
        return COMPONENTS[self.group][self.component]


@dataclass(frozen=True)
class GroupSummary:
    group: str
    count: int
    agreeing: int
    scale: float  # the largest |reference| in the group, in the record's units
    worst: ComparisonRow  # the row with the largest |difference| / allowed
    mean_relative_to_scale: float  # the mean of |difference| / scale: small components are judged against the group, not themselves
    max_relative_to_scale: float  # the largest |difference| / scale


def parse_key(key: str) -> tuple[str, str, int | None, int]:
    """`group[name][component]` or `group[name][ply][component]` into its parts; a shell ply's `ply:face` label gives its ply too
    (`face_of` gives the face)."""
    match = KEY.match(key)
    if match is None:
        raise ValueError(f"{key!r} is not a comparison label")
    ply = (match["ply"] or "").split(":")[0]
    return match["group"], match["name"], (int(ply) if ply.isdigit() else None), int(match["component"])


def face_of(key: str) -> str | None:
    """The face of a shell ply's label `group[name][1:bottom][component]`, "bottom" or "top"; None for any other label."""
    match = KEY.match(key)
    ply = match["ply"] if match is not None else None
    return ply.split(":", 1)[1] if ply is not None and ":" in ply else None


def comparison_rows(record: dict) -> tuple[list[ComparisonRow], list[str]]:
    """Every compared number of a record as a row, plus the comparison's problems (names the kernel cannot produce)."""
    comparisons, problems = compare_record(record)
    return [rows_from(c) for c in comparisons], problems


def rows_from(comparison: Comparison) -> ComparisonRow:
    group, name, ply, component = parse_key(comparison.key)
    return ComparisonRow(comparison.key, group, name, ply, component, comparison.expected, comparison.engine, comparison.allowed,
                         face_of(comparison.key))


def summarize(rows: list[ComparisonRow]) -> list[GroupSummary]:
    """One summary per result group, in the order the groups first appear."""
    out = []
    for group in dict.fromkeys(row.group for row in rows):
        members = [row for row in rows if row.group == group]
        scale = max(abs(row.reference) for row in members)
        differences = np.array([abs(row.difference) for row in members])
        out.append(GroupSummary(
            group=group, count=len(members), agreeing=sum(row.agrees for row in members), scale=scale,
            worst=max(members, key=lambda row: row.of_allowed),
            mean_relative_to_scale=float(differences.mean() / scale) if scale else math.nan,
            max_relative_to_scale=float(differences.max() / scale) if scale else math.nan))
    return out


# Each compared component in plain words, in the order COMPONENTS lists them: what a check names when values differ.
QUANTITY_WORDS: dict[str, tuple[str, ...]] = {
    "rf": ("reaction along x", "reaction along y"),
    "u": ("displacement along x", "displacement along y"),
    "strain": ("strain along x", "strain along y", "shear strain"),
    "section_force": ("force per length along x", "force per length along y", "shear force per length"),
    "ply_stress_local": ("stress along the fibres", "stress across the fibres", "shear stress"),
    "ply_strain_local": ("strain along the fibres", "strain across the fibres", "shear strain"),
    "ply_mises": ("von Mises stress",),
    "fpf": ("first-ply-failure ratio",),
    "w": ("deflection",),
    "rotation": ("rotation about x", "rotation about y"),
    "rf_z": ("reaction across the plate",),
    "curvature": ("curvature along x", "curvature along y", "twisting curvature"),
    "moment": ("moment about x", "moment about y", "twisting moment"),
    "shear_force": ("transverse shear force along x", "transverse shear force along y"),
}
assert set(QUANTITY_WORDS) == set(COMPONENTS) and all(len(QUANTITY_WORDS[g]) == len(COMPONENTS[g]) for g in COMPONENTS)
STRAIN_GROUPS = ("strain", "ply_strain_local")  # unitless strains, said in microstrain
# what each group's largest value is, in a customer's words: a difference is said as a share of it (ADR-0137 amendment 1)
KIND_WORDS = {"rf": "reaction", "u": "displacement", "strain": "strain", "section_force": "force per length", "ply_stress_local": "stress",
              "ply_strain_local": "strain", "ply_mises": "stress", "fpf": "ratio", "w": "deflection", "rotation": "rotation", "rf_z": "reaction",
              "curvature": "curvature", "moment": "moment per length", "shear_force": "shear force per length"}
assert set(KIND_WORDS) == set(COMPONENTS)


@dataclass(frozen=True)
class Differing:
    """The values of one quantity at one place that differ from the reference solver's by more than the record allows."""

    quantity: str  # QUANTITY_WORDS, e.g. "shear strain"
    group: str  # the result group of the worst value
    name: str  # the node, node set, element or criterion
    count: int
    plies: tuple[int, ...]  # the plies among them, bottom ply 1; empty outside the ply groups
    worst: ComparisonRow  # the one furthest apart
    of_largest: float  # the largest |difference| among them over the largest value compared in its own group
    laminate: bool = False  # a laminate value among the plies' (a membrane's strain beside its plies' strains)


def differing(rows: list[ComparisonRow]) -> list[Differing]:
    """The values that do not agree, one entry per quantity and place, in the order the record lists them. A laminate's shear strain
    and its plies' are one quantity, so a coupon whose second solver finds a small shear the laminate does not have reads as one line.
    Each difference is set against the largest value compared in its group (either solver's), as the record's floor is."""
    scale = {group: max(max(abs(r.reference), abs(r.kernel)) for r in rows if r.group == group) for group in dict.fromkeys(r.group for r in rows)}
    found: dict[tuple[str, str], list[ComparisonRow]] = {}
    for row in rows:
        if not row.agrees:
            found.setdefault((QUANTITY_WORDS[row.group][row.component], row.name), []).append(row)
    out = []
    for (quantity, name), members in found.items():
        worst = max(members, key=lambda r: abs(r.difference))
        of_largest = max(abs(r.difference) / scale[r.group] if scale[r.group] else math.inf for r in members)
        plies = tuple(sorted({r.ply for r in members if r.ply is not None}))
        out.append(Differing(quantity, worst.group, name, len(members), plies, worst, of_largest, bool(plies) and any(r.ply is None for r in members)))
    return out


def _place(entry: Differing) -> str:
    label = entry.name.rsplit(".", 1)[-1] if "." in entry.name else entry.name
    if entry.group == "fpf":
        return f"by {entry.name.replace('_', '-')}"
    if entry.group in ("u", "w", "rotation") or (entry.group in ("rf", "rf_z") and label.isdigit()):
        return f"at node {label}"
    if entry.group in ("rf", "rf_z"):
        return f"at {entry.name}"
    return f"at element {label}"


def _value(value: float, group: str, record_units: str, units: str) -> tuple[str, str]:
    """A compared value as a check says it: a strain in microstrain, anything else in `units` (converted from the record's)."""
    if group in STRAIN_GROUPS:
        return f"{value * 1e6:.4g}", "microstrain"
    kind = GROUP_KIND[group]
    if kind is None:
        return f"{value:.4g}", ""
    shown = from_si(to_si(value, kind, record_units), kind, units) if record_units != units else value
    return f"{shown:.4g}", UNIT_LABEL[units][kind]


def _share(of_largest: float) -> str:
    """A difference as a share of the largest value, in two figures and never in exponent form: 0.095, 4.1, 96, 100."""
    percent = 100 * of_largest
    return f"{percent:.0f}" if percent >= 10 else f"{percent:.2g}"


def differing_words(rows: list[ComparisonRow], record_units: str, units: str | None = None) -> str:
    """The values that differ, in one sentence a customer can read: each quantity and where it is, the two solvers' furthest-apart values
    and that difference against the largest value compared beside it. "" when every value agrees. No solver is named (ADR-0091)."""
    entries = differing(rows)
    if not entries:
        return ""
    units = units or record_units
    parts = []
    for e in entries:
        theirs, unit = _value(e.worst.reference, e.group, record_units, units)
        ours, _ = _value(e.worst.kernel, e.group, record_units, units)
        plies = f"{len(e.plies)} {'ply' if len(e.plies) == 1 else 'plies'}"
        among = ((f" ({plies} and the laminate)" if e.laminate else f" ({e.count} values in {plies})" if e.count > len(e.plies) else f" ({plies})")
                 if e.plies else (f" ({e.count} values)" if e.count > 1 else ""))
        parts.append(f"the {e.quantity} {_place(e)}{among}, the second solver's {theirs} against our {ours}{' ' + unit if unit else ''} at most, "
                     f"{_share(e.of_largest)} % of the largest value compared beside it")
    count = sum(e.count for e in entries)
    head = f"The {count} that differ {'are one quantity' if len(entries) == 1 else f'are {len(entries)} quantities'}: "
    return head + "; ".join(parts) + "."


def differing_brief(rows: list[ComparisonRow]) -> str:
    """The values that differ as a customer reads them (the founder, 2026-12-02: "Name the values in the warning"): each quantity, where
    it is and its largest difference as a share of the largest value of its kind compared, with no counts and no raw values (ADR-0111
    amendment 2), e.g. "the shear strain at element 739, at most 0.095 % of the largest strain compared". "" when every value agrees."""
    return "; ".join(f"the {e.quantity} {_place(e)}, at most {_share(e.of_largest)} % of the largest {KIND_WORDS[e.group]} compared"
                     for e in differing(rows))


def not_reported(record: dict) -> int:
    """How many components the reference solver did not report (`nan` in the record), which the comparison skips."""
    count = 0
    for group, rows in record["expected"].items():
        if group in ("tolerance", "floor"):
            continue
        if group in PLY_GROUPS:
            count += sum(1 for plies in rows.values() for vector in plies.values() for v in vector if isinstance(v, float) and math.isnan(v))
        elif group in GROUPS:
            count += sum(1 for vector in rows.values() for v in vector if isinstance(v, float) and math.isnan(v))
    return count


def solve_record(record: dict) -> tuple[Deck, Solution]:
    """The kernel's solution of the record's kernel deck."""
    case = record_as_case(record)
    deck = read_deck(f"{case['_dir']}/{case['mesh']['deck']}", record["units"])
    return deck, solve_deck(deck)


def element_centroids(solution: MembraneSolution, units: str) -> dict[str, tuple[float, float]]:
    """Element name -> centroid in the record's length unit."""
    mesh = solution.mesh
    centres = mesh.xy[mesh.connectivity[:, :4]].mean(axis=1)
    return {element_name(key): (from_si(float(c[0]), "length", units), from_si(float(c[1]), "length", units))
            for key, c in zip(mesh.element_keys, centres)}


# --- the hand check from classical laminate theory ---------------------------------------------------


@dataclass(frozen=True)
class GaugeElement:
    """The element a coupon's gauge state is read at, by one rule for every reader (the hand check, the results chapter and the
    audit's rows C4, D1 and D5): the spec's centre probe; when the coupon's centre lies in no element (an open hole), its far-field
    probe; failing both, the element whose centroid is nearest the centre."""

    index: int  # mesh element index
    name: str  # instance.label
    xy: tuple[float, float]  # centroid, m
    basis: str  # why this element: "the centre probe", "the far-field probe" or "nearest the centre"
    centre_in_hole: bool  # the coupon's centre lies in no element


def _probe_element(deck: Deck, solution: MembraneSolution, name: str) -> int | None:
    """The mesh index of a probe element set holding one element, or None."""
    keys = deck.elsets.get(name)
    if keys is None or len(keys) != 1:
        return None
    return solution.mesh.element_keys.index(tuple(keys[0]))


def gauge_element(deck: Deck, solution: MembraneSolution) -> GaugeElement:
    mesh = solution.mesh
    instance_rows = [k for k in range(mesh.node_count) if mesh.node_keys[k][0] is not None]
    middle = 0.5 * (mesh.xy[instance_rows].min(axis=0) + mesh.xy[instance_rows].max(axis=0))
    corners = mesh.xy[mesh.connectivity[:, :4]]
    centres = corners.mean(axis=1)
    edges = np.roll(corners, -1, axis=1) - corners
    cross = edges[..., 0] * (middle[1] - corners[..., 1]) - edges[..., 1] * (middle[0] - corners[..., 0])
    tolerance = 1e-9 * float(np.max(np.abs(edges))) ** 2
    inside = np.all(cross >= -tolerance, axis=1) | np.all(cross <= tolerance, axis=1)  # convex corners in either winding
    in_hole = not bool(inside.any())
    for probe, basis in (("Probe-centre", "the centre probe"), *((("Probe-far", "the far-field probe"),) if in_hole else ())):
        e = _probe_element(deck, solution, probe)
        if e is not None:
            return GaugeElement(e, element_name(mesh.element_keys[e]), (float(centres[e, 0]), float(centres[e, 1])), basis, in_hole)
    e = int(np.argmin(np.linalg.norm(centres - middle, axis=1)))
    return GaugeElement(e, element_name(mesh.element_keys[e]), (float(centres[e, 0]), float(centres[e, 1])), "nearest the centre", in_hole)


@dataclass(frozen=True)
class LaminateCheck:
    """Classical laminate theory for the coupon as a uniaxial test with free lateral edges, computed by the engine.

    The coupon's gripped node groups are read from the deck: the nodes whose dof 2 is prescribed directly or through a
    coupling (and the coupling's reference node, which carries the group's reaction), split into the bottom and top
    group by position. The free length is the gap between the groups' coupon nodes, the
    applied value is the difference of the prescribed dof-2 values (displacement control) or the summed dof-2 load
    (force control). The laminate is the mesh's one section. Values in SI.
    """

    plies: list[Ply]  # the engine plies, their angles the fibre angles from x
    angles_deg: tuple[float, ...]  # the angles the deck states, bottom-first: what a table prints beside each ply (ADR-0065)
    A: np.ndarray  # (3, 3) N/m
    thickness_m: float
    constants: EngineeringConstants
    width_m: float
    free_length_m: float
    control: str  # "displacement" or "force"
    applied: float  # m or N
    strain: np.ndarray  # [eps_x, eps_y, gamma_xy] with N_x = N_xy = 0
    section_force: np.ndarray  # [N_x, N_y, N_xy] N/m
    ply_stress_12: np.ndarray  # (plies, 3) Pa, material axes, bottom ply first
    ply_strain_12: np.ndarray  # (plies, 3)
    gauge: GaugeElement  # where the kernel's values beside the theory are read
    kernel_strain: np.ndarray
    kernel_section_force: np.ndarray
    kernel_ply_stress_12: np.ndarray
    kernel_reaction_N: float  # the reaction of the top group along y
    compliance_length_m: float | None = None  # a coupon that narrows: the free length's integral of width_m / w(y) dy, None for a strip

    @property
    def reaction_N(self) -> float:
        return float(self.section_force[1] * self.width_m)

    @property
    def narrowed(self) -> bool:
        """Whether the coupon narrows between the grips (a dog-bone, ADR-0075): then width_m is its narrowest width, and a pull is
        shared along the free length by the compliance of each width (`edge_widths`)."""
        return self.compliance_length_m is not None


def edge_widths(deck: Deck, solution: MembraneSolution) -> tuple[np.ndarray, np.ndarray] | None:
    """The coupon's width along its length, from its Edge-Left and Edge-Right node rows paired by y: (y, width) in m, sorted by y. None
    when the deck has no such rows, or they do not pair (a mesh whose edge nodes are not in rows)."""
    def side(name: str) -> dict[float, float] | None:
        keys = next((keys for set_name, keys in deck.nsets.items() if set_name.rsplit(".", 1)[-1].lower() == name), None)
        if not keys:
            return None
        mesh = solution.mesh
        return {round(float(mesh.xy[mesh.node(key), 1]), 12): float(mesh.xy[mesh.node(key), 0]) for key in keys}
    left, right = side("edge-left"), side("edge-right")
    if left is None or right is None or set(left) != set(right):
        return None
    ys = np.array(sorted(left))
    return ys, np.array([right[y] - left[y] for y in ys])


def compliance_length(ys: np.ndarray, widths: np.ndarray) -> float:
    """The integral of dy / w(y) over the rows given, the width linear between rows as the element edges are (dimensionless): a bar
    whose width varies stretches by R times it times the strain per unit N_y (N_x = N_xy = 0) under a pull R."""
    dy, w1, w2 = np.diff(ys), widths[:-1], widths[1:]
    tapered = np.abs(w2 - w1) > 1e-12 * np.maximum(w1, w2)
    ratio = np.where(tapered, np.log(w2 / w1) / np.where(tapered, w2 - w1, 1.0), 1.0 / w1)
    return float(np.sum(dy * ratio))


PLATE_EDGES = ("Edge-Bottom", "Edge-Top", "Edge-Left", "Edge-Right")  # a plate's four edges as node rows (`spec.EDGE_REGIONS`)


PLATE_TABS = ("Tab-Bottom", "Tab-Top")  # a plate's two tab regions as node sets, when it states a tab length (`spec.area_regions`)


def plate_without_grips(deck: Deck) -> bool:
    """A plate (the four edge rows of ADR-0054) whose supports grip no tabs: its supports are held edges and regions, not grips. A plate
    has grips only where it has tab regions with a `Gauge` element set between them and its supports hold every node of both tab
    regions along its length (dof 2), as a coupon's grips hold their tabs (ADR-0108 amendments 4 and 5). A plate with tab regions held
    along its end edges, or over one tab only, has none: what it holds is no grip, and its `Gauge` set no gauge section."""
    if not all(name in deck.nsets for name in PLATE_EDGES):
        return False
    if not deck.elsets.get("Gauge") or not all(deck.nsets.get(tab) for tab in PLATE_TABS):
        return True
    along = {key for boundary in all_boundaries(deck) if boundary.dof_first <= 2 <= boundary.dof_last
             for key in resolve_nodes(deck, boundary.target, boundary.line)}
    return not all(set(deck.nsets[tab]) <= along for tab in PLATE_TABS)


def held_nodes(deck: Deck, solution: Solution) -> set[int] | None:
    """The mesh nodes a plate without grips holds (`plate_without_grips`, ADR-0108 amendments 5 and 6): those held in both directions in
    the plane (dofs 1 and 2) or, on a plate solved as a shell, across it (dof 3), fixed or moved by a set amount, a clamped, pinned or
    supported edge or region. Both directions may come from the supports on one region, or from two regions over the same nodes, as an
    edge held along y by one support and along x by another, so long as a neighbouring node is held in both too. Off the plate's four
    edges one direction in the plane is enough, a pad or a hole held along x or y alone, since no symmetry plane lies inside a plate. An
    element with such a node reads its stress half an element in from where the support sets it, so the value changes as the mesh is
    refined: read low at the middle of a clamped edge under pressure, with no finite value where a clamped edge meets a free one. A
    symmetry plane holds one direction in the plane and none across it, and where two meet they hold the plate's middle, each in its own
    direction, at that node alone: neither is held. None for a deck that is not a plate without grips."""
    if not plate_without_grips(deck):
        return None
    across = isinstance(solution, ShellSolution)
    regions: dict[str | NodeKey, tuple[int, set[int]]] = {}
    for boundary in all_boundaries(deck):
        regions.setdefault(boundary.target, (boundary.line, set()))[1].update(range(boundary.dof_first, boundary.dof_last + 1))
    mesh = solution.mesh
    by_one: set[int] = set()  # held in both directions in the plane by the supports on one region
    dofs_of: dict[int, set[int]] = {}  # every direction each node is held in, over every region
    for target, (line, dofs) in regions.items():
        nodes = {mesh.node(key) for key in resolve_nodes(deck, target, line)}
        for i in nodes:
            dofs_of.setdefault(i, set()).update(dofs)
        if {1, 2} <= dofs:
            by_one |= nodes
    both = {i for i, dofs in dofs_of.items() if {1, 2} <= dofs}
    beside: dict[int, set[int]] = {}  # the nodes along an element's side from each node
    for quad in mesh.connectivity[:, :4].tolist():
        for a, b in zip(quad, quad[1:] + quad[:1]):
            beside.setdefault(a, set()).add(b)
            beside.setdefault(b, set()).add(a)
    on_edges = {mesh.node(key) for name in PLATE_EDGES for key in deck.nsets[name]}
    inside = {i for i, dofs in dofs_of.items() if i not in on_edges and dofs & {1, 2}}  # no symmetry plane lies inside a plate
    held = by_one | inside | {i for i in both if beside.get(i, set()) & both}
    return held | {i for i, dofs in dofs_of.items() if 3 in dofs} if across else held


def gripped_groups(deck: Deck, solution: MembraneSolution, loaded: bool = False) -> tuple[dict[int, float], dict[int, float]]:
    """Mesh node index -> prescribed dof-2 value, for the bottom and the top gripped group. With `loaded`, a grip driven by a force along
    y through a coupling joins too, its value NaN since nothing is prescribed there: a coupling moves its nodes as one body whether its
    reference node is held or pushed, which is what the gauge reading and the drawing of the clamped tabs need (ADR-0108 amendment 1).
    The pull, the reaction and the hand check read the prescribed groups only. A plate with no gauge section has no grips, however its
    edges are held (`plate_without_grips`): KernelError, as for any deck without the two groups."""
    if plate_without_grips(deck):
        raise KernelError("a plate held by its supports has no grips, so no gauge element and no uniform strain between grips")
    held: dict[int, float] = {}
    mesh = solution.mesh
    for boundary in all_boundaries(deck):
        if not boundary.dof_first <= 2 <= boundary.dof_last:
            continue
        for key in resolve_nodes(deck, boundary.target, boundary.line):
            held[mesh.node(key)] = boundary.value
    pushed = {mesh.node(key) for step in deck.steps for load in step.cloads if load.dof == 2 and load.value != 0.0
              for key in resolve_nodes(deck, load.target, load.line)} if loaded else set()
    for coupling in deck.couplings:
        reference = mesh.node(reference_node(deck, coupling))
        if reference in held:
            for key in coupled_nodes(deck, coupling):
                held[mesh.node(key)] = held[reference]
        elif reference in pushed:
            held[reference] = math.nan
            for key in coupled_nodes(deck, coupling):
                held[mesh.node(key)] = math.nan
    if not any(mesh.node_keys[i][0] is not None for i in held):
        raise KernelError("no instance node has its dof 2 prescribed, so there are no gripped groups")
    y = mesh.xy[:, 1]
    instance_rows = [k for k in range(mesh.node_count) if mesh.node_keys[k][0] is not None]
    middle = 0.5 * (y[instance_rows].min() + y[instance_rows].max())
    # a coupling's reference node joins its group by its own position: the reaction of a coupled grip is carried there
    bottom = {i: v for i, v in held.items() if y[i] < middle}
    top = {i: v for i, v in held.items() if y[i] >= middle}
    if not any(mesh.node_keys[i][0] is not None for i in bottom) or not any(mesh.node_keys[i][0] is not None for i in top):
        raise KernelError("the gripped nodes are all on one side of the coupon")
    return bottom, top


def fpf_place(deck: Deck, solution: MembraneSolution, field: FailureField, units: str) -> tuple[str, bool, list[int]]:
    """Where the first ply to fail sits, in words: at the edge of a gripped tab, beside the hole, or its distance from the nearer tab line;
    on a plate without grips at a held edge when its element has a held node (`held_nodes`), never a grip's; whether it touches a gripped
    tab; and the plies of that element that tie with the one named (the bottom-most is named). The coupon document's cover and the
    studio's summary say it with these words."""
    mesh = solution.mesh
    e = mesh.element_keys.index(field.element)
    ratios = ply_ratio_per_ply(read_ratios(field, e))  # where it is read (a free edge's point or the centroid); the smaller face in a shell
    tied = [k + 1 for k, r in enumerate(ratios) if r <= ratios.min() * (1 + 1e-9)]
    try:
        bottom, top = gripped_groups(deck, solution, loaded=True)
    except KernelError:
        held = held_nodes(deck, solution)
        if held and held & set(mesh.connectivity[e, :4].tolist()):
            return "at a held edge", False, tied
        return bending_place(deck, solution, e, units), False, tied
    gripped = {i for i in (*bottom, *top) if mesh.node_keys[i][0] is not None}
    if gripped & set(mesh.connectivity[e, :4].tolist()):
        return "at the edge of a gripped tab", True, tied
    unit = UNIT_LABEL[units]["length"]
    y = float(mesh.xy[mesh.connectivity[e, :4]].mean(axis=0)[1])
    lo = max(float(mesh.xy[i, 1]) for i in bottom if mesh.node_keys[i][0] is not None)
    hi = min(float(mesh.xy[i, 1]) for i in top if mesh.node_keys[i][0] is not None)
    gauge = gauge_element(deck, solution)
    if gauge.centre_in_hole and abs(y - 0.5 * (lo + hi)) < 0.1 * (hi - lo):
        return "beside the hole", False, tied
    return f"{from_si(min(y - lo, hi - y), 'length', units):.2g} {unit} from the nearer tab line", False, tied


def bending_lines(deck: Deck, solution: Solution) -> tuple[dict[int, float], dict[int, float]]:
    """Mesh node index -> prescribed dof-3 value for the supports (held at zero) and for the loading nose(s) (moved), of a coupon that bends
    (ADR-0053); both empty for an in-plane deck. A nose pushed by a force (ADR-0089 amendment 10) is held by nothing: its nodes are the
    deck's nose node sets, each with 0.0, as no travel is prescribed there."""
    mesh = solution.mesh
    supports: dict[int, float] = {}
    noses: dict[int, float] = {}
    for boundary in all_boundaries(deck):
        if not boundary.dof_first <= 3 <= boundary.dof_last:
            continue
        for key in resolve_nodes(deck, boundary.target, boundary.line):
            (noses if boundary.value != 0.0 else supports)[mesh.node(key)] = boundary.value
    if supports and not noses:
        for name in ("Nose", "Nose-1", "Nose-2"):
            noses.update({mesh.node(key): 0.0 for key in deck.nsets.get(name, ())})
    return supports, noses


def bending_place(deck: Deck, solution: Solution, e: int, units: str) -> str:
    """Where an element sits on a bending coupon, in words: under the loading nose, its distance from the nearer support or nose line,
    or on the overhang; "in the coupon" when the deck has no support lines."""
    mesh = solution.mesh
    supports, noses = bending_lines(deck, solution)
    if not supports or not noses:
        return "in the coupon"
    corners = set(mesh.connectivity[e, :4].tolist())
    if corners & set(noses):
        return "under the loading nose, where the line load concentrates"
    unit = UNIT_LABEL[units]["length"]
    y = float(mesh.xy[mesh.connectivity[e, :4]].mean(axis=0)[1])
    support_lines = sorted({round(float(mesh.xy[i, 1]), 12) for i in supports})
    nose_lines = sorted({round(float(mesh.xy[i, 1]), 12) for i in noses})
    if y < support_lines[0] or y > support_lines[-1]:
        return "on the overhang beyond a support, which carries no moment"
    to_support = min(abs(y - line) for line in support_lines)
    to_nose = min(abs(y - line) for line in nose_lines)
    if to_nose < to_support:
        return f"{from_si(to_nose, 'length', units):.2g} {unit} from the loading nose"
    return f"{from_si(to_support, 'length', units):.2g} {unit} from the nearer support"


def laminate_check(deck: Deck, solution: MembraneSolution) -> LaminateCheck:
    """The engine's classical laminate theory prediction for the coupon beside the kernel's centre-element values.

    Raises KernelError, with the reason, for a deck this check does not describe: several sections, no gripped groups,
    or neither a prescribed pull nor an applied load along y.
    """
    mesh = solution.mesh
    if len(mesh.sections) != 1:
        raise KernelError(f"the hand check needs one section; the deck has {len(mesh.sections)}")
    plies = mesh.sections[0].plies
    A, _, _ = abd_matrices(plies)
    thickness = sum(ply.thickness_m for ply in plies)
    bottom, top = gripped_groups(deck, solution)
    y = mesh.xy[:, 1]
    instance_rows = [k for k in range(mesh.node_count) if mesh.node_keys[k][0] is not None]
    on_coupon = lambda group: [i for i in group if mesh.node_keys[i][0] is not None]  # noqa: E731  reference nodes may sit anywhere
    free_length = float(y[on_coupon(top)].min() - y[on_coupon(bottom)].max())
    width = float(np.ptp(mesh.xy[instance_rows, 0]))
    pull = float(np.mean(list(top.values())) - np.mean(list(bottom.values())))
    if free_length <= 0 or width <= 0:
        raise KernelError("the gripped groups leave no free length between them")
    # a coupon that narrows between the grips (a dog-bone, ADR-0075) is a bar of varying width: the pull is shared along the free length
    # by the compliance of each width, and the theory is stated over the narrowest one, where the gauge is
    compliance = None
    rows = edge_widths(deck, solution)
    if rows is not None:
        ys, widths = rows
        lo, hi = float(y[on_coupon(bottom)].max()), float(y[on_coupon(top)].min())
        free = (ys >= lo - 1e-9 * free_length) & (ys <= hi + 1e-9 * free_length)
        if free.sum() >= 2 and np.ptp(widths[free]) > 1e-9 * float(widths[free].max()):
            width = float(widths[free].min())
            compliance = width * compliance_length(ys[free], widths[free])
    if pull != 0.0:
        control, applied = "displacement", pull
        if compliance is None:
            known = {"Nx": 0.0, "eps_y": pull / free_length, "Nxy": 0.0, "Mx": 0.0, "My": 0.0, "Mxy": 0.0}
        else:  # the pull is the strain per unit N_y times N_y over the compliance length, N_y the narrowest width's
            unit = {"Nx": 0.0, "Ny": 1.0, "Nxy": 0.0, "Mx": 0.0, "My": 0.0, "Mxy": 0.0}
            per_unit = float(mixed_response(plies, unit, None).midplane_strain[1])
            known = {**unit, "Ny": pull / (per_unit * compliance)}
    else:
        total = sum(load.value for step in deck.steps for load in step.cloads if load.dof == 2)
        if total == 0.0:
            raise KernelError("neither a prescribed pull nor a load along y: nothing for the hand check to predict")
        control, applied = "force", float(total)
        known = {"Nx": 0.0, "Ny": total / width, "Nxy": 0.0, "Mx": 0.0, "My": 0.0, "Mxy": 0.0}
    result = mixed_response(plies, known, None)
    strain = result.midplane_strain
    section_force = np.array([result.loads.Nx, result.loads.Ny, result.loads.Nxy])
    surfaces = ply_surfaces(plies, strain, np.zeros(3))
    ply_stress = np.array([surfaces[2 * k].stress_12 for k in range(len(plies))])
    ply_strain = np.array([surfaces[2 * k].strain_12 for k in range(len(plies))])

    gauge = gauge_element(deck, solution)
    e = gauge.index
    field = element_ply_states(solution)
    reaction = float(solution.reaction[list(top)].sum(axis=0)[1])
    return LaminateCheck(plies=plies, angles_deg=mesh.sections[0].angles_deg, A=A, thickness_m=thickness, constants=engineering_constants(plies), width_m=width,
                         free_length_m=free_length, control=control, applied=applied, strain=strain, section_force=section_force,
                         ply_stress_12=ply_stress, ply_strain_12=ply_strain, gauge=gauge,
                         kernel_strain=solution.strain[e], kernel_section_force=solution.section_force[e],
                         kernel_ply_stress_12=field.stress_12[e], kernel_reaction_N=reaction, compliance_length_m=compliance)


# --- the facts a rebuild guide is made of ------------------------------------------------------------


@dataclass(frozen=True)
class SetFacts:
    name: str
    count: int
    x_range: tuple[float, float]  # m
    y_range: tuple[float, float]  # m
    scope: str  # "assembly" or the part name


@dataclass(frozen=True)
class CouplingFacts:
    name: str
    reference: str  # node name
    reference_xy: tuple[float, float]  # m
    slaves: int
    y_range: tuple[float, float]  # m
    dofs: tuple[int, ...]


@dataclass(frozen=True)
class BoundaryFacts:
    target: str  # set name or node name
    nodes: int
    dof_first: int
    dof_last: int
    value: float  # m, or 0 for fixed
    line: int


@dataclass(frozen=True)
class LoadFacts:
    target: str
    nodes: int
    dof: int
    value: float  # N per node as written


@dataclass(frozen=True)
class PlyFacts:
    index: int  # 1 is the bottom ply of the expanded stack
    name: str | None
    material: str
    thickness_m: float
    angle_deg: float
    integration_points: int
    z_bottom_m: float
    z_top_m: float


@dataclass(frozen=True)
class SectionFacts:
    elset: str
    elements: int
    layup_name: str | None
    orientation: str | None
    orientation_axes: tuple[tuple[float, float, float], tuple[float, float, float]] | None
    orientation_rotation: tuple[int, float] | None
    section_integration: str | None
    symmetric: bool
    listed: tuple[PlyFacts, ...]  # as the deck lists them (the lower half when symmetric)
    expanded: tuple[PlyFacts, ...]  # bottom-first, `symmetric` applied
    total_thickness_m: float
    angle_fractions: tuple[tuple[float, int], ...]  # (angle, ply count), by first appearance


@dataclass(frozen=True)
class ModelFacts:
    """Everything a deck states about a model, read from the deck and the mesh, in SI: the input to a rebuild guide."""

    parts: tuple[tuple[str, int, int, str], ...]  # name, nodes, elements, element type
    instances: tuple[tuple[str, str], ...]  # instance, part
    extent_x: tuple[float, float]  # m, coupon nodes
    extent_y: tuple[float, float]
    grid: tuple[int, int] | None  # elements across x and along y when the coupon mesh is a rectangular grid
    node_rows_y: tuple[float, ...]  # distinct y of the coupon nodes
    partition_lines_y: tuple[float, ...]  # the coupon ends and the inner edges of the gripped groups
    grip_lines_y: tuple[float, ...]  # the coupon ends and the inner edges of the gripped groups only, without the mesh's spacing changes
    row_counts: tuple[int, ...]  # element rows between consecutive partition lines
    element_bands: tuple[tuple[float, float, int, int, int], ...]  # y0, y1, elements, first label, last label
    edge_length_range: tuple[float, float]  # m
    node_sets: tuple[SetFacts, ...]
    element_sets: tuple[tuple[str, int, str], ...]  # name, count, scope
    surfaces: tuple[tuple[str, str, str], ...]  # name, kind, what it names
    reference_nodes: tuple[tuple[str, tuple[float, float]], ...]
    couplings: tuple[CouplingFacts, ...]
    boundaries: tuple[BoundaryFacts, ...]
    loads: tuple[LoadFacts, ...]
    step: tuple[str, bool]  # name, nlgeom
    sections: tuple[SectionFacts, ...]
    ignored_keywords: tuple[str, ...]


def _range(values: np.ndarray) -> tuple[float, float]:
    return (float(values.min()), float(values.max())) if values.size else (math.nan, math.nan)


def model_facts(deck: Deck, solution: MembraneSolution) -> ModelFacts:
    mesh = solution.mesh
    coupon = np.array([k for k in range(mesh.node_count) if mesh.node_keys[k][0] is not None])
    xy = mesh.xy
    extent_x, extent_y = _range(xy[coupon, 0]), _range(xy[coupon, 1])
    size = max(extent_x[1] - extent_x[0], extent_y[1] - extent_y[0]) or 1.0
    tick = 1e-9 * size
    rows_y = np.unique(np.round(xy[coupon, 1] / tick).astype(np.int64)) * tick
    cols_x = np.unique(np.round(xy[coupon, 0] / tick).astype(np.int64)) * tick
    is_grid = (cols_x.size - 1) * (rows_y.size - 1) == mesh.element_count and coupon.size == cols_x.size * rows_y.size
    grid = (int(cols_x.size - 1), int(rows_y.size - 1)) if is_grid else None

    try:
        bottom, top = gripped_groups(deck, solution, loaded=True)
        on_coupon = lambda group: [i for i in group if mesh.node_keys[i][0] is not None]  # noqa: E731
        inner = [float(xy[on_coupon(bottom), 1].max()), float(xy[on_coupon(top), 1].min())]
    except KernelError:
        inner = []
    # a partition line is also wherever the node-row spacing changes: a CAE face partition leaves that trace in the mesh
    spacing = np.diff(rows_y)
    changes = [float(rows_y[k + 1]) for k in range(spacing.size - 1) if abs(spacing[k + 1] - spacing[k]) > 1e-6 * size]
    lines = sorted({round(v, 12) for v in (extent_y[0], extent_y[1], *inner, *changes)})
    row_counts = tuple(int(np.sum((rows_y > a + tick) & (rows_y <= b + tick))) for a, b in zip(lines, lines[1:]))

    centroids = xy[mesh.connectivity[:, :4]].mean(axis=1)
    labels = np.array([key[1] for key in mesh.element_keys])
    bands = []
    for a, b in zip(lines, lines[1:]):
        inside = np.flatnonzero((centroids[:, 1] > a) & (centroids[:, 1] < b))
        if inside.size:
            bands.append((a, b, int(inside.size), int(labels[inside].min()), int(labels[inside].max())))
    corners = mesh.connectivity[:, :4]
    edges = np.linalg.norm(xy[corners] - xy[np.roll(corners, -1, axis=1)], axis=2)

    def set_facts(name: str, indices: np.ndarray, scope: str) -> SetFacts:
        return SetFacts(name, int(indices.size), _range(xy[indices, 0]), _range(xy[indices, 1]), scope)

    node_sets = [set_facts(name, np.array([mesh.node(k) for k in keys]), "assembly") for name, keys in deck.nsets.items()]
    for part in deck.parts.values():
        instances = [name for name, inst in deck.instances.items() if inst.part == part.name]
        for name, part_labels in part.nsets.items():
            keys = [(instance, int(label)) for instance in instances for label in part_labels]
            node_sets.append(set_facts(name, np.array([mesh.node(k) for k in keys]), part.name))
    element_sets = [(name, len(keys), "assembly") for name, keys in deck.elsets.items()]
    element_sets += [(name, int(len(v)), part.name) for part in deck.parts.values() for name, v in part.elsets.items()]
    surfaces = [(name, "node", s.nset) if hasattr(s, "nset") else (name, "element", f"{s.elset} ({s.side})") for name, s in deck.surfaces.items()]
    reference_nodes = [(node_name((None, int(label))), (float(p[0]), float(p[1])))
                       for label, p in zip(deck.assembly_nodes.labels, deck.assembly_nodes.xyz)]
    couplings = []
    for c in deck.couplings:
        reference = reference_node(deck, c)
        slaves = np.array([mesh.node(k) for k in coupled_nodes(deck, c)])
        couplings.append(CouplingFacts(c.name, node_name(reference), (float(xy[mesh.node(reference), 0]), float(xy[mesh.node(reference), 1])),
                                       int(slaves.size), _range(xy[slaves, 1]), tuple(sorted(c.dofs))))
    boundaries = [BoundaryFacts(b.target if isinstance(b.target, str) else node_name(b.target), len(resolve_nodes(deck, b.target, b.line)),
                                b.dof_first, b.dof_last, b.value, b.line) for b in all_boundaries(deck)]
    loads = [LoadFacts(c.target if isinstance(c.target, str) else node_name(c.target), len(resolve_nodes(deck, c.target, c.line)), c.dof, c.value)
             for step in deck.steps for c in step.cloads]
    (step,) = deck.steps
    sections = []
    for part in deck.parts.values():
        for section in part.sections:
            layers = expanded_layers(section)
            total = sum(layer.thickness for layer in layers)
            z = -total / 2
            expanded = []
            for k, layer in enumerate(layers, start=1):
                expanded.append(PlyFacts(k, layer.ply_name, layer.material, layer.thickness, layer.angle_deg, layer.integration_points, z, z + layer.thickness))
                z += layer.thickness
            fractions: dict[float, int] = {}
            for layer in layers:
                fractions[layer.angle_deg] = fractions.get(layer.angle_deg, 0) + 1
            orientation = part.orientations.get(section.orientation) if section.orientation else None
            n_elements = len(part.elsets[section.elset]) if section.elset in part.elsets else (len(part.elements) if part.elements is not None else 0)
            sections.append(SectionFacts(section.elset, n_elements, section.layup_name, section.orientation,
                                         (orientation.a, orientation.b) if orientation else None,
                                         (orientation.rotation_axis, orientation.rotation_deg) if orientation else None,
                                         section.section_integration, section.symmetric, tuple(expanded[: len(section.layers)]), tuple(expanded),
                                         total, tuple(fractions.items())))
    return ModelFacts(
        parts=tuple((p.name, len(p.nodes), len(p.elements) if p.elements is not None else 0, p.elements.element_type if p.elements is not None else "none")
                    for p in deck.parts.values()),
        instances=tuple((name, inst.part) for name, inst in deck.instances.items()),
        extent_x=extent_x, extent_y=extent_y, grid=grid, node_rows_y=tuple(float(v) for v in rows_y), partition_lines_y=tuple(lines),
        grip_lines_y=tuple(sorted({round(v, 12) for v in (extent_y[0], extent_y[1], *inner)})),
        row_counts=row_counts, element_bands=tuple(bands), edge_length_range=_range(edges),
        node_sets=tuple(node_sets), element_sets=tuple(element_sets), surfaces=tuple(surfaces), reference_nodes=tuple(reference_nodes),
        couplings=tuple(couplings), boundaries=tuple(boundaries), loads=tuple(loads), step=(step.name, step.nlgeom), sections=tuple(sections),
        ignored_keywords=tuple(sorted({k.split(": ", 1)[1] for k in deck.ignored_keywords})))
