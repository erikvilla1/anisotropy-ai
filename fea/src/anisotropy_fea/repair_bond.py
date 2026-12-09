"""A stepped patch repair's bond followed until it lets go (ADR-0140): the model built from the repair's description, the
path, and the answer read from it.

The slice is the one CalculiX solves in the repair's elastic state (ADR-0132, `repair_model`): the same grid, the same
eight-node elements, the same holds, the laminate's far-field width strain on every part and the load on the panel's end as
each ply's far-field stress. Two things differ.

- The adhesive is not solid elements. Along every flat bond, where the patch or a cover ply lies on the laminate (or on a
  pocket's resin, ADR-0199), each node
  on the laminate's side is paired with the node above it on the patch's side, and the pair carries the bond's law
  (`bond_solver.BondLaw`): the adhesive's shear modulus over the bondline's thickness in shear, its modulus when kept from
  straining in its plane over the thickness in peel, its two strengths and its two fracture energies. The bondline's
  thickness stays in the mesh as the gap between the two nodes. The adhesive on the cut faces carries nothing, as in the
  elastic solve's default.
- Where the repair says its patch's plies may part (ADR-0200, asked for by the plies' run), the slice's nodes along every
  length where two of them lie one on the other are split in two, one node for the ply under and one for the ply over, and
  each such pair carries the law the repair states for them, with no gap between the two.
- The load is not given. Every load and the width strain are those of one newton per metre of width, times a load factor
  that the path finds: the factor is the load per unit width.

The solve is our own (`bond_solver.follow`): elastic to the first point of the bond at onset, then along the path by the
energy the bond spends.
"""

from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path as FilePath

import numpy as np
import scipy.sparse.linalg as spla

from anisotropy_engine.repair import FarField, Repair, RepairError, adhesive_stiffness, bond_needs, far_field, interfaces, repair_from_dict
from anisotropy_engine.units import UNIT_SYSTEMS

from .bond_solver import (
    FACTOR, BondError, BondLaw, BondModel, PairLaws, Path, bondline_turn, element_strains, follow, point_gradients, point_stresses, solid_stiffness, stress_load,
    stress_stiffness,
)
from .repair_model import (
    BONDED_TO, HOLDS, MOST_ELEMENTS, SliceModel, SliceModelError, SliceResults, _eight_node, _stress_in_slice_axes, _without_cut_faces, across,
    element_kinds, gauge_row, grip_nodes, held_nodes, region_stiffness, strip_width, width_strains,
)
from .repair_shape import MM, REFUSED, SliceMesh, read_repair_file, slice_mesh
from .wing_shape import ShapeError

FINE_PER_BONDLINE = 4  # the elements beside an edge are this fraction of the bondline's thickness long (ADR-0140's mesh study)
LET_GO_FALL = 0.05  # the load must fall by this much of a peak for the peak to be the load at which the bond lets go
RUN_ON = 0.10  # the path is followed until the load has fallen this far below the largest it reached
FAR_FIELD_TOLERANCE = 0.01  # as the elastic solve's: how far the strain midway to the panel's end may be from the laminate theory's
EQUILIBRIUM_TOLERANCE = 1e-4  # of the load: how far the plies' forces at a station may be from adding up to it
REPORT = "repair-bond.json"
PLANE = [0, 2, 4]  # of a stiffness's six rows (xx, yy, zz, yz, xz, xy): along the load, through the thickness, the shear between


class BondRunError(ValueError):
    """The repair's bond cannot be followed as stated."""


@dataclass(frozen=True)
class BondStretch:
    """One flat bond of the repair: its name and step as the slice's rectangles give them, and which of the model's pairs are
    its own, in order from the repair's middle outward."""

    name: str
    step: int | None
    pairs: np.ndarray


@dataclass(frozen=True)
class RepairBondModel:
    """A repair's slice with its bond as pairs. `mesh` is the slice's grid less the adhesive; `model` what the solver
    follows, its unit load one newton per metre of width; `pair_r_m` each pair's distance from the repair's middle. `solid`
    is each rectangle's stiffness, six by six, and `end_load` the part of the unit load that is on the panel's end: times
    the displacements it is the end's movement along the load, each ply's weighed by the stress it carries there."""

    repair: Repair
    mesh: SliceMesh
    model: BondModel
    far: FarField
    law: BondLaw
    stretches: tuple[BondStretch, ...]
    pair_r_m: np.ndarray
    solid: tuple[np.ndarray, ...]
    end_load: np.ndarray
    width: np.ndarray  # each element's strain across the width under the unit load (`repair_model.width_strains`)
    hold: str = "bottom"  # "ends": a strip gripped at its ends, free to bend, stiffened by its pull (ADR-0195)
    flat: list[np.ndarray] | None = None  # then: the held-flat stress at each integration point under the unit load
    gauge: np.ndarray | None = None  # a gripped strip's gauge (ADR-0196): times the displacements, how far its two ends move apart
    # where the patch's plies may part (ADR-0200): each length's pairs, after the bond's in the model's order, and their law
    interfaces: tuple[BondStretch, ...] = ()
    interface_law: BondLaw | None = None

    def gauge_strain(self, displacement: np.ndarray) -> float | None:
        """The strain the strip's gauge reads under these displacements; None when it states no gauge."""
        return None if self.gauge is None else float(self.gauge @ displacement) / self.repair.gauge_length_m

    @property
    def bond(self) -> np.ndarray:
        """Which of the model's pairs are the bond's, not the plies' that may part (ADR-0200)."""
        own = np.ones(len(self.model.weight), dtype=bool)
        for stretch in self.interfaces:
            own[stretch.pairs] = False
        return own

    @property
    def bond_length_m(self) -> float:
        return float(self.model.weight[self.bond].sum())

    @property
    def interface_length_m(self) -> float:
        """The length along which the patch's plies may part, m: none unless the repair says they may."""
        return float(self.model.weight[~self.bond].sum())

    @property
    def fine_m(self) -> float:
        return float(np.min(np.diff(self.mesh.r_lines_m)))


def unit_system(units: str) -> dict:
    """A unit system of the engine's units.py by its name, for a refusal's numbers; refused when it is not one."""
    if units not in UNIT_SYSTEMS:
        raise BondRunError(f"units must be one of {', '.join(UNIT_SYSTEMS)}, got {units!r}")
    return UNIT_SYSTEMS[units]


def bond_law(repair: Repair, units: str = "SI") -> BondLaw:
    """The bond's six numbers from the repair's adhesive. Refused when one is missing or when they cannot make a law; a
    fracture energy that is too small is refused with the least it may be in `units`, the repair file's (a fracture energy
    is in the system's force per length, as the file states it)."""
    needs = [need for need in bond_needs(repair) if need["path"].startswith("adhesive.")]
    if needs:
        raise BondRunError("To follow the bond until it lets go the repair needs " + "; ".join(need["words"] for need in needs))
    adhesive = repair.adhesive
    solid = adhesive_stiffness(adhesive)
    force, label = unit_system(units)["N"]
    for name, stiffness, strength, energy in (("peel", float(solid[2, 2]), adhesive.peel_strength_pa, adhesive.peel_energy_j_m2),
                                              ("shear", float(solid[4, 4]), adhesive.shear_strength_pa, adhesive.shear_energy_j_m2)):
        least = strength**2 / (2 * stiffness / adhesive.thickness_m)  # the energy the bond holds when it reaches its strength
        if not energy > least:
            raise BondRunError(f"The bond's {name} energy is under the energy it holds when it reaches its {name} strength: "
                               f"it must be above {least / force:.4g} {'J/m^2' if units == 'SI' else label}")
    try:
        return BondLaw(peel_stiffness=float(solid[2, 2]) / adhesive.thickness_m, shear_stiffness=float(solid[4, 4]) / adhesive.thickness_m,
                       peel_strength=adhesive.peel_strength_pa, shear_strength=adhesive.shear_strength_pa,
                       peel_energy=adhesive.peel_energy_j_m2, shear_energy=adhesive.shear_energy_j_m2)
    except BondError as error:
        raise BondRunError(str(error)) from error


def _too_many(elements: int, most: int, at_least: bool = False) -> BondRunError:
    """The refusal of a slice larger than a run from the page takes, with what makes it large (ADR-0140 amendment 4)."""
    return BondRunError(f"The slice would have {'more than ' if at_least else ''}{elements:,} elements, and the bond's run takes at most {most:,}. "
                        "Its elements are an eighth of a step long over half the panel's length: lengthen the steps or shorten the panel")


def interface_law(repair: Repair) -> BondLaw:
    """The law between the patch's plies where they may part (ADR-0200), as the repair states it; its stiffness, when the
    repair leaves it out, set from the plies beside the line (amendment 1)."""
    law = repair.delamination
    peel_stiffness, shear_stiffness = repair.delamination_stiffness()
    try:
        return BondLaw(peel_stiffness=peel_stiffness, shear_stiffness=shear_stiffness, peel_strength=law.peel_strength_pa,
                       shear_strength=law.shear_strength_pa, peel_energy=law.peel_energy_j_m2, shear_energy=law.shear_energy_j_m2)
    except BondError as error:  # pragma: no cover - the description has refused what the law would
        raise BondRunError(str(error)) from error


def split_interfaces(repair: Repair, whole: SliceMesh, nodes: np.ndarray, elements: np.ndarray):
    """The slice's nodes split along every length where the patch's plies may part (ADR-0200, `interfaces`): each node on such
    a length is given a twin, and every element over the length takes the twin in its place, so the ply under and the ply over
    meet at two nodes, one each. Returns the nodes and the elements with the twins, and for each length the faces along it,
    each its three nodes under and its three twins over, from the middle outward."""
    found = interfaces(repair)
    if not found:
        return nodes, elements, []
    column, layer = whole.cell[:, 0], whole.cell[:, 1]
    at = {(int(c), int(k)): e for e, (c, k) in enumerate(zip(column, layer))}
    nodes, elements = nodes.copy(), elements.copy()
    lines = []
    for one in found:
        level = int(np.argmin(np.abs(whole.z_lines_m - one.z)))
        lower, upper = whole.regions.index(one.lower), whole.regions.index(one.upper)
        faces = []
        for c in range(len(whole.r_lines_m) - 1):
            under, over = at.get((c, level - 1)), at.get((c, level))
            if under is not None and over is not None and whole.region[under] == lower and whole.region[over] == upper:
                faces.append((c, under, over))
        if not faces:
            raise BondRunError(f"{one.name}: the slice's grid has no element on either side of it, so the plies there cannot part")
        on_line = np.unique(np.concatenate([elements[under][[3, 6, 2]] for _, under, _ in faces]))
        twin = np.arange(len(nodes) + len(on_line))
        twin[on_line] = np.arange(len(nodes), len(nodes) + len(on_line))
        nodes = np.vstack([nodes, nodes[on_line]])
        above = layer >= level  # a node on the length lies on elements of the two layers beside it only
        elements[above] = twin[elements[above]]
        lines.append([(elements[under][[3, 6, 2]], elements[over][[0, 4, 1]], float(np.diff(whole.r_lines_m)[c])) for c, under, over in faces])
    return nodes, elements, lines


def build_bond_model(repair: Repair, *, element_size_m: float | None = None, fine_m: float | None = None, hold: str | None = None,
                     units: str = "SI", most_elements: int | None = None, delamination: bool = False, unrepaired: bool = False) -> RepairBondModel:
    """The model of a repair's slice with its bond as pairs. `element_size_m` is the longest element along the slice and
    `fine_m` the length of the elements beside every step's end, cut and edge (a quarter of the bondline's thickness unless
    said), as in `build_slice_model`. With `hold="everywhere"` no node moves through the thickness: not a repair, the stepped
    lap's own assumptions, used to check the model against the lap's closed form. `units` is the system a refusal states its
    numbers in. With `most_elements`, a slice with more elements than that is refused, one far larger before it is meshed, as
    `build_slice_model` refuses it. A strip gripped at its ends (the description's `panel_held`, ADR-0195) is held as the
    elastic solve holds it (`repair_grips`): the grip's edge held through the thickness and moving along the load as one, the
    unit load one force on it, the bottom face free, and the solids stiffened by the held-flat stress of the unit load times
    the load factor. With `delamination`, where the repair says its patch's plies may part (ADR-0200) the slice's nodes are
    split along every such length and paired there, on the law it states for them (`split_interfaces`). With `unrepaired` it is
    the model of the same panel with no repair (`unrepaired_regions`): its laminate's plies whole, no bond and no pairs, loaded
    and read as the repaired one is, and held flat on its back face (a strip gripped at its ends too: with nothing bonded on, a
    symmetric laminate pulled does not bend, `build_plies_model` refuses any other)."""
    # the panel without its repair is held flat on its back face: with nothing bonded on, a strip of a symmetric laminate pulled
    # at its ends does not bend, and the stiffening by its pull would hold it together where its plies have broken through
    own = "ends" if repair.panel_held == "ends" and not unrepaired else "bottom"
    hold = own if hold is None else hold
    if hold not in HOLDS:
        raise BondRunError(f"hold must be one of {', '.join(HOLDS)}, got {hold!r}")
    # the panel without its repair may be gripped as its strip is, for checks (`build_plies_model`)
    gripped_alike = unrepaired and hold == "ends" and repair.panel_held == "ends"
    if (hold == "ends") != (own == "ends") and not gripped_alike:
        raise BondRunError("A strip gripped at its ends is solved gripped, and a panel held flat is solved held: the hold must be the repair's own")
    needs = [] if unrepaired else bond_needs(repair)
    if needs:
        raise BondRunError("To follow the bond until it lets go the repair needs " + "; ".join(need["words"] for need in needs))
    law = bond = None if unrepaired else bond_law(repair, units)
    try:
        far = far_field(repair, 1.0)
        if fine_m is None:
            fine_m = repair.adhesive.thickness_m / FINE_PER_BONDLINE
        if most_elements is not None:  # no element along the slice is longer than the element size, so it has at least this many columns
            longest = repair.step_length_m / 8 if element_size_m is None else element_size_m
            columns = repair.panel_length_m / 2 / longest if longest > 0 else 0
            if columns > most_elements:
                raise _too_many(int(columns), most_elements, at_least=True)
        whole = _without_cut_faces(repair, slice_mesh(repair, element_size_m, fine_m=fine_m, adhesive_layers=1, unrepaired=unrepaired))
        solid = [region_stiffness(repair, part) for part in whole.regions]
    except (RepairError, ShapeError) as error:
        raise BondRunError(str(error)) from error
    nodes, elements = _eight_node(whole)
    split = []
    if delamination and repair.delamination is not None and not unrepaired:
        nodes, elements, split = split_interfaces(repair, whole, nodes, elements)
    column, layer = whole.cell[:, 0], whole.cell[:, 1]
    kinds = np.array([part.kind for part in whole.regions])[whole.region]
    kind_at = {(int(c), int(k)): str(kind) for c, k, kind in zip(column, layer, kinds)}
    length = np.diff(whole.r_lines_m)

    # every flat bond: the adhesive between the laminate under it and the patch (or a cover ply) on it. The grid gives a
    # bondline thicker than a ply more than one element through its thickness, so a bond is the whole stack of adhesive
    # elements in a column, as thick as the bondline: its lowest element's bottom nodes pair with its highest's top nodes.
    at = {(int(c), int(k)): e for e, (c, k) in enumerate(zip(column, layer))}
    height = np.diff(whole.z_lines_m)
    bondline = repair.adhesive.thickness_m
    weight: dict[tuple[int, int], float] = {}
    owner: dict[tuple[int, int], int] = {}
    edges = []  # each flat bond's two faces, for the slip its turn gives (ADR-0195)
    found = []
    for index, part in enumerate(whole.regions):
        inside = []
        for low in np.flatnonzero((whole.region == index) & (kinds == "adhesive")):
            c, k = int(column[low]), int(layer[low])
            if kind_at.get((c, k - 1)) not in BONDED_TO:  # the laminate, or a pocket's resin (ADR-0199), under it
                continue
            top = k
            while kind_at.get((c, top + 1)) == "adhesive":
                top += 1
            if kind_at.get((c, top + 1)) in ("patch", "cover") and abs(float(height[k:top + 1].sum()) - bondline) <= 1e-6 * bondline:
                inside.append((low, at[(c, top)]))
        if not inside:
            continue
        found.append((index, part))
        for low, high in sorted(inside, key=lambda pair: column[pair[0]]):
            under_nodes, over_nodes, size = elements[low], elements[high], float(length[column[low]])
            for under, over, share in ((under_nodes[0], over_nodes[3], 1 / 6), (under_nodes[4], over_nodes[6], 4 / 6), (under_nodes[1], over_nodes[2], 1 / 6)):
                key = (int(under), int(over))
                weight[key] = weight.get(key, 0.0) + share * size
                owner.setdefault(key, index)
            edges.append((under_nodes[[0, 4, 1]], over_nodes[[3, 6, 2]]))
    if not weight and not unrepaired:
        raise BondRunError("No part of the repair's bondline lies flat between the patch and the laminate, so there is no bond to follow: "
                           "check the patch's plies, the steps and the overlap")
    between: dict[tuple[int, int], float] = {}  # where the patch's plies may part (ADR-0200): their pairs, with no gap between
    line_of: dict[tuple[int, int], int] = {}
    for index, faces in enumerate(split):
        for under_nodes, over_nodes, size in faces:
            for under, over, share in zip(under_nodes, over_nodes, (1 / 6, 4 / 6, 1 / 6)):
                key = (int(under), int(over))
                between[key] = between.get(key, 0.0) + share * size
                line_of.setdefault(key, index)

    keep = kinds != "adhesive"
    width = width_strains(repair, whole, tuple(solid), far, 1.0)[keep]  # each station's stack with its adhesive, as the elastic solve's
    if most_elements is not None and int(keep.sum()) > most_elements:
        raise _too_many(int(keep.sum()), most_elements)
    used = np.unique(elements[keep])
    renumber = np.full(len(nodes), -1)
    renumber[used] = np.arange(len(used))
    pairs = sorted(weight, key=lambda key: (owner[key], nodes[key[0], 0]))
    plies_pairs = sorted(between, key=lambda key: (line_of[key], nodes[key[0], 0]))
    weight = weight | between
    owner = owner | {key: len(whole.regions) + line for key, line in line_of.items()}
    pairs = pairs + plies_pairs
    under, over = renumber[[key[0] for key in pairs]], renumber[[key[1] for key in pairs]]
    if np.any(under < 0) or np.any(over < 0):
        raise BondRunError("A bond's node belongs to no ply: the slice's grid is not the one this model reads")
    nodes, elements = nodes[used], renumber[elements[keep]]
    mesh = SliceMesh(nodes_m=whole.nodes_m, quads=whole.quads[keep], region=whole.region[keep], regions=whole.regions, cell=whole.cell[keep],
                     r_lines_m=whole.r_lines_m, z_lines_m=whole.z_lines_m)
    stiffness = np.array([solid[index][np.ix_(PLANE, PLANE)] for index in mesh.region])

    end = end_forces(mesh, nodes, elements, far)
    unit = end - width_forces(mesh, nodes, elements, solid, width)
    middle, bottom = held_nodes(nodes)
    fixed = np.concatenate([2 * middle, 2 * (np.arange(len(nodes)) if hold == "everywhere" else bottom) + 1])
    pair_weight = np.array([weight[key] for key in pairs])
    turn = bondline_turn(nodes, under, over, pair_weight, [(renumber[low], renumber[high]) for low, high in edges])
    plies_law = interface_law(repair) if plies_pairs else None
    law = law if plies_law is None else PairLaws.of([bond, plies_law], np.r_[np.zeros(len(pairs) - len(plies_pairs)), np.ones(len(plies_pairs))])
    try:
        model = BondModel(nodes, elements, stiffness, under, over, pair_weight, law, fixed, unit, turn=turn)
        flat = None
        if hold == "ends":  # the held-flat stress of the unit load, then the grips (ADR-0195)
            across = np.array([solid[index][PLANE, 1] for index in mesh.region]) * width[:, None]
            free = np.setdiff1d(np.arange(model.size), fixed)
            held = model.bond_forces(np.zeros(model.size), np.zeros(len(pair_weight)))[1]  # the pairs' stiffness, all whole
            moved = np.zeros(model.size)
            moved[free] = spla.splu((model.matrix + held)[free][:, free].tocsc(), **FACTOR).solve(unit[free])
            flat = point_stresses(nodes, elements, stiffness, moved, across)
            grip = grip_nodes(nodes)
            end = np.zeros(model.size)
            end[2 * grip[0]] = 1.0
            unit = end - width_forces(mesh, nodes, elements, solid, width)
            model = BondModel(nodes, elements, stiffness, under, over, pair_weight, law, np.concatenate([2 * middle, 2 * grip + 1]), unit,
                              tied=2 * grip, stiffening=stress_stiffness(nodes, elements, flat), turn=turn)
    except BondError as error:
        raise BondRunError(str(error)) from error
    owners = np.array([owner[key] for key in pairs])
    stretches = tuple(BondStretch(part.name, part.step, np.flatnonzero(owners == index)) for index, part in found)
    lines = tuple(BondStretch(one.name, None, np.flatnonzero(owners == len(whole.regions) + index))
                  for index, one in enumerate(interfaces(repair)) if split)
    gauge = None
    if repair.gauge_length_m is not None:
        try:
            gauge = gauge_row(nodes, elements, element_kinds(mesh), repair.gauge_length_m, repair.gauge_face)
        except SliceModelError as error:
            raise BondRunError(str(error)) from error
    return RepairBondModel(repair, mesh, model, far, bond, stretches, nodes[under, 0].copy(), tuple(solid), end, width, hold, flat, gauge,
                           lines, plies_law)


def end_forces(mesh: SliceMesh, nodes: np.ndarray, elements: np.ndarray, far: FarField) -> np.ndarray:
    """The nodal forces of the load on the panel's end (ADR-0132): each ply's far-field stress on its edge there."""
    load = np.zeros(2 * len(nodes))
    last = int(mesh.cell[:, 0].max())
    for e in np.flatnonzero(mesh.cell[:, 0] == last):
        part = mesh.regions[mesh.region[e]]
        if part.kind != "parent":
            raise BondRunError("The panel's end must be laminate only: the repair reaches the end of the panel")
        q = elements[e]
        height = float(nodes[q[2], 1] - nodes[q[1], 1])
        load[2 * q[[1, 5, 2]]] += float(far.ply_stress_x[part.ply - 1]) * height * np.array([1 / 6, 4 / 6, 1 / 6])
    return load


def width_forces(mesh: SliceMesh, nodes: np.ndarray, elements: np.ndarray, solid: list[np.ndarray], width: np.ndarray) -> np.ndarray:
    """The nodal forces of the stress the width strain makes in every element (the far field's, or a strip's station's own,
    ADR-0132 amendment 3). The nodes must balance them, so they come off the load. `solid` is each rectangle's stiffness, six
    by six, and `width` each element's width strain."""
    return stress_load(nodes, elements, np.array([solid[index][PLANE, 1] for index in mesh.region]) * np.asarray(width, dtype=float)[:, None])


def elastic_slice(model: SliceModel) -> SliceResults:
    """The slice CalculiX solves (ADR-0132), solved by this package's own plane elements: the same nodes, elements,
    stiffnesses, holds and load. It is how the elements, the load and the holds of the bond's model are held to CalculiX's
    (`fea/tests/test_repair_bond.py`); the product's elastic answer stays CalculiX's. A strip gripped at its ends is the
    product's own answer (`repair_grips`, ADR-0195), solved at the model's load."""
    if model.hold == "ends":
        from .repair_grips import gripped_slice

        return gripped_slice(model).results(model.load_n_per_m)[1]
    started = time.perf_counter()
    nodes, elements, mesh = model.nodes_m, model.elements, model.mesh
    solid = list(model.stiffness)
    matrix = solid_stiffness(nodes, elements, np.array([solid[index][np.ix_(PLANE, PLANE)] for index in mesh.region]))
    load = end_forces(mesh, nodes, elements, model.far) - width_forces(mesh, nodes, elements, solid, model.width)
    middle, bottom = held_nodes(nodes)
    fixed = np.concatenate([2 * middle, 2 * (np.arange(len(nodes)) if model.hold == "everywhere" else bottom) + 1])
    free = np.setdiff1d(np.arange(2 * len(nodes)), fixed)
    displacement = np.zeros(2 * len(nodes))
    displacement[free] = spla.splu(matrix[free][:, free].tocsc(), **FACTOR).solve(load[free])
    strain = element_strains(nodes, elements, displacement)
    stress = _stress_in_slice_axes(model, strain)[:, [0, 1, 2, 4]]
    return SliceResults(strain, stress, time.perf_counter() - started, len(free), "anisotropy_fea.bond_solver")


def follow_bond(built: RepairBondModel, *, steps: int = 1500, stop=None, seconds: float | None = None, **options) -> tuple[Path, float]:
    """The model's path and the seconds it took. Unless another `stop` is given the path ends once the load has fallen a
    tenth below the largest it reached: past the load at which the bond lets go, and far enough to say so. With `seconds`
    it ends too at the first state reached after that long, and the path then says it `ended` by "time" (ADR-0140
    amendment 4): what was followed is kept and read, and whoever reads it says the run was cut short."""
    largest, late = [0.0], [False]
    started = time.perf_counter()

    def fallen(point, _points) -> bool:
        largest[0] = max(largest[0], point.load)
        if point.load < (1 - RUN_ON) * largest[0]:
            return True
        late[0] = seconds is not None and time.perf_counter() - started > seconds
        return late[0]

    try:
        path = follow(built.model, steps=steps, stop=fallen if stop is None else stop, **options)
    except BondError as error:
        raise BondRunError(str(error)) from error
    if late[0]:
        path = replace(path, ended="time")
    return path, time.perf_counter() - started


@dataclass(frozen=True)
class BondState:
    """The bond at one load: the load per unit width (N/m), the movement of the panel's end along the load (m), the energy
    the bond has spent (J per metre of width) and, for every pair, its damage, its shear stress (Pa, positive when it
    passes tension into the patch, as the elastic solve's) and its peel stress (Pa, positive when it pulls the patch off)."""

    load: float
    end_movement_m: float
    spent: float
    damage: np.ndarray
    shear_pa: np.ndarray
    peel_pa: np.ndarray
    gauge_strain: float | None = None  # what a gripped strip's gauge reads (ADR-0196)


@dataclass(frozen=True)
class BondAnswer:
    """A repair's bond followed along its path.

    `onset` is the state at which the first point of the bond reaches the onset line (`onset_pair` says which pair);
    `let_go` the first state after which the load falls by more than a twentieth of it, the load at which the bond lets go
    in this model, or None when the load never fell that far; `largest` the state of the largest load on the path, and
    `last` the path's last state. `ended` says why the path stopped: "let_go", or the path's own "gone", "steps" or
    "stalled". `far_field_error` and `equilibrium_error` are the run's two checks, as fractions."""

    built: RepairBondModel
    path: Path
    seconds: float
    onset: BondState
    onset_pair: int
    let_go: BondState | None
    largest: BondState
    last: BondState
    ended: str
    loads: np.ndarray
    end_movements_m: np.ndarray
    far_field_error: float
    equilibrium_error: float
    gauge_strains: np.ndarray | None = None  # a gripped strip's gauge at every state, from no load (ADR-0196)

    def stretch_of(self, pair: int) -> BondStretch:
        return next(stretch for stretch in self.built.stretches if pair in stretch.pairs)

    def softening_m(self, state: BondState) -> float:
        """The length of bond that has begun to soften and has not parted, m."""
        return float(self.built.model.weight[(state.damage > 0) & (state.damage < 1)].sum())

    def parted_m(self, state: BondState) -> float:
        """The length of bond that carries nothing any more, m."""
        return float(self.built.model.weight[state.damage >= 1].sum())


def _state(built: RepairBondModel, load: float, displacement: np.ndarray, damage: np.ndarray, spent: float) -> BondState:
    opening, slip = built.model.jumps(displacement)
    peel, shear, _ = built.law.traction(opening, slip, damage)
    return BondState(float(load), float(built.end_load @ displacement), float(spent), damage.copy(), -shear, peel, built.gauge_strain(displacement))


def _force_along(built: RepairBondModel, load: float, displacement: np.ndarray) -> np.ndarray:
    """The force along the load that the plies carry across every station (N/m): each element's mean stress along the load
    times its height, summed through the thickness. The bond's pairs carry none."""
    mesh, model = built.mesh, built.model
    strain = element_strains(model.nodes, model.elements, displacement)
    stress = np.empty(len(strain))
    for index, matrix in enumerate(built.solid):
        rows = mesh.region == index
        stress[rows] = strain[rows] @ matrix[0, PLANE] + matrix[0, 1] * built.width[rows] * load
    if built.flat is not None:  # a gripped strip: the stress turned with the element (ADR-0195, `repair_grips.along_load`)
        for gradient, flat in zip(point_gradients(model.nodes, model.elements, displacement), built.flat):
            stress += load * (flat[:, 0] * gradient[:, 0, 0] + flat[:, 2] * gradient[:, 0, 1]) / 4
    height = np.diff(mesh.z_lines_m)[mesh.cell[:, 1]]
    return np.bincount(mesh.cell[:, 0], weights=stress * height, minlength=len(mesh.r_lines_m) - 1)


def far_field_error(built: RepairBondModel, displacement: np.ndarray, load: float) -> float:
    """How far the laminate's strain along the load, midway between the repair and the panel's end, is from the laminate
    theory's far from a repair, as a fraction of it, in an elastic state: `displacement` at `load`."""
    repair, mesh, model = built.repair, built.mesh, built.model
    stations = (mesh.r_lines_m[:-1] + mesh.r_lines_m[1:]) / 2
    kinds = np.array([part.kind for part in mesh.regions])[mesh.region]
    outer = repair.patch_radius_m if repair.external else repair.cover_radius_m
    midway = int(np.argmin(np.abs(stations - (outer + repair.panel_length_m / 2) / 2)))
    there = (mesh.cell[:, 0] == midway) & (kinds == "parent")
    strain = element_strains(model.nodes, model.elements, displacement)[there, 0]
    far = built.far.strain_x * load
    if built.hold == "ends":  # a gripped strip bends: its section there is a stretch and a curvature (`repair_model.laminate_strain`)
        layer = mesh.cell[there, 1]
        middle = (mesh.z_lines_m[layer] + mesh.z_lines_m[layer + 1]) / 2
        weight = np.sqrt(np.diff(mesh.z_lines_m)[layer])
        line = np.linalg.lstsq(np.column_stack([np.ones_like(middle), middle]) * weight[:, None], strain * weight, rcond=None)[0]
        return float(np.max(np.abs(strain - line[0] - line[1] * middle))) / abs(far)
    return float(np.max(np.abs(strain - far))) / abs(far)


def check_far_field(built: RepairBondModel, displacement: np.ndarray, load: float) -> float:
    """`far_field_error`, refused when the strain there is not yet the laminate's: the panel is too short round the repair
    for a slice whose end carries the laminate's own stresses."""
    error = far_field_error(built, displacement, load)
    if not error < FAR_FIELD_TOLERANCE:
        raise BondRunError(f"Midway between the repair and the panel's end the strain is not yet the laminate's far from a repair (off by "
                           f"{error:.1%}): the panel is too short around the repair for this model; give a longer panel")
    return error


def bond_answer(built: RepairBondModel, path: Path, seconds: float = 0.0) -> BondAnswer:
    """Read a followed path: the onset, the load at which the bond lets go, and the run's two checks. Refused when the
    strain midway between the repair and the panel's end is not the laminate theory's while the bond is whole, or when the
    plies' forces do not add up to the load at every station of the last state read."""
    model = built.model
    first = path.points[0]
    # the first state is elastic, a little under the onset: the onset's is it, scaled, unless the solids stiffen with the load
    at_onset = path.onset if path.onset is not None else path.onset_load / first.load * first.displacement
    onset = _state(built, path.onset_load, at_onset, first.damage, 0.0)
    opening, slip = model.jumps(at_onset)
    onset_pair = int(np.argmax(np.where(first.damage > 0, 0.0, built.law.index(opening, slip))))

    far_error = check_far_field(built, at_onset, path.onset_load)

    fell = path.first_peak(LET_GO_FALL)
    read = fell if fell is not None else path.peak
    equilibrium = float(np.max(np.abs(_force_along(built, read.load, read.displacement) - read.load))) / abs(read.load)
    if not equilibrium < EQUILIBRIUM_TOLERANCE:
        raise BondRunError(f"The plies' forces along the load do not add up to the load at every station (off by {equilibrium:.2e} of it)")

    def state(point) -> BondState:
        return _state(built, point.load, point.displacement, point.damage, point.spent)

    loads = np.concatenate([[0.0], path.loads])
    movements = np.concatenate([[0.0], [float(built.end_load @ point.displacement) for point in path.points]])
    gauges = None if built.gauge is None else np.array([0.0] + [built.gauge_strain(point.displacement) for point in path.points])
    return BondAnswer(built, path, float(seconds), onset, onset_pair, None if fell is None else state(fell), state(path.peak),
                      state(path.points[-1]), "let_go" if fell is not None else path.ended, loads, movements, far_error, equilibrium, gauges)


def run_bond(repair: Repair, *, element_size_m: float | None = None, fine_m: float | None = None, steps: int = 1500,
             units: str = "SI", seconds: float | None = None, most_elements: int | None = None) -> BondAnswer:
    """Build the repair's bond model, follow its path and read the answer: `build_bond_model`, `follow_bond`, `bond_answer`.
    The far-field check is made on the first, elastic state before the path is followed, so a panel too short round its
    repair is refused in the time of one solve, not after the whole path. `seconds` is the time the whole run is given,
    the model's building included: a path not followed to its end by then is read as far as it went, and `most_elements`
    refuses a slice larger than that before anything is solved (ADR-0140 amendment 4)."""
    started = time.perf_counter()
    built = build_bond_model(repair, element_size_m=element_size_m, fine_m=fine_m, units=units, most_elements=most_elements)
    elastic, _ = follow_bond(built, steps=1)
    check_far_field(built, elastic.points[0].displacement, elastic.points[0].load)
    left = None if seconds is None else max(0.0, seconds - (time.perf_counter() - started))
    path, taken = follow_bond(built, steps=steps, seconds=left)
    return bond_answer(built, path, taken)


def bond_report(answer: BondAnswer, units: str) -> dict:
    """The followed bond as plain numbers in a unit system (the systems of the engine's units.py): the model, the law, the
    two checks, the onset, the load at which the bond lets go with the bond's state there, and the curve: at every state
    of the path the load, the movement of the panel's end, the length of bond past its strength (softening or parted) and
    the length parted. A fracture energy is in the system's force per length, as the repair file states it."""
    system = unit_system(units)
    length, stress, force = system["length"][0], system["stress"][0], system["N"][0]
    built, path, law = answer.built, answer.path, answer.built.law
    model = built.model

    def where(pair: int) -> dict:
        stretch = answer.stretch_of(pair)
        return {"part": stretch.name, "step": stretch.step, "r": float(built.pair_r_m[pair]) / length}

    def state(found: BondState, lines: bool) -> dict:
        out = {"load": found.load / force, "end_movement": found.end_movement_m / length, "spent": found.spent / force,
               "softening_length": answer.softening_m(found) / length, "parted_length": answer.parted_m(found) / length,
               "damaged_length": float(model.weight[found.damage > 0].sum()) / length}
        if found.gauge_strain is not None:
            out["gauge_strain"] = found.gauge_strain
        if lines:
            out["lines"] = []
            for stretch in built.stretches:
                damage, share = found.damage[stretch.pairs], model.weight[stretch.pairs]
                out["lines"].append({"name": stretch.name, "step": stretch.step, "r": (built.pair_r_m[stretch.pairs] / length).tolist(),
                                     "shear": (found.shear_pa[stretch.pairs] / stress).tolist(), "peel": (found.peel_pa[stretch.pairs] / stress).tolist(),
                                     "damage": damage.tolist(), "length": float(share.sum()) / length,
                                     "softening_length": float(share[(damage > 0) & (damage < 1)].sum()) / length,
                                     "parted_length": float(share[damage >= 1].sum()) / length})
        return out

    worst = int(np.argmax(answer.last.damage))
    return {
        "units": {"length": system["length"][1], "stress": system["stress"][1], "force": system["N"][1], "energy": system["N"][1],
                  "stiffness": f"{system['stress'][1]}/{system['length'][1]}"},
        "model": {"solver": "anisotropy_fea.bond_solver", "element": "eight-node plane element, four integration points",
                  "elements": int(len(model.elements)), "nodes": int(len(model.nodes)), "pairs": int(len(model.weight)),
                  "bond_length": built.bond_length_m / length, "element_size": float(np.max(np.diff(built.mesh.r_lines_m))) / length,
                  "fine_size": built.fine_m / length, "seconds": round(answer.seconds, 2), "states": len(path.points), "solves": path.solves,
                  "steps_cut": path.cuts, "width": across(built.repair)} | ({"hold": "ends"} if built.hold == "ends" else {})
                 | gauge_words(built.repair, units) | strip_width(built.repair, units),
        "law": {"peel_stiffness": law.peel_stiffness / (stress / length), "shear_stiffness": law.shear_stiffness / (stress / length),
                "peel_strength": law.peel_strength / stress, "shear_strength": law.shear_strength / stress,
                "peel_energy": law.peel_energy / force, "shear_energy": law.shear_energy / force,
                "onset_opening": law.onset_opening / length, "onset_slip": law.onset_slip / length,
                "final_opening": law.final_opening / length, "final_slip": law.final_slip / length},
        "checks": {"far_field": answer.far_field_error, "equilibrium": answer.equilibrium_error},
        "onset": where(answer.onset_pair) | {"load": answer.onset.load / force, "shear": float(answer.onset.shear_pa[answer.onset_pair]) / stress,
                                             "peel": float(answer.onset.peel_pa[answer.onset_pair]) / stress,
                                             "lines": state(answer.onset, True)["lines"]},
        "let_go": None if answer.let_go is None else state(answer.let_go, True),
        "largest": state(answer.largest, False),
        "last": state(answer.last, False) | {"most_damaged": where(worst) | {"damage": float(answer.last.damage[worst])}},
        "ended": answer.ended,
        "curve": {"end_movement": (answer.end_movements_m / length).tolist(), "load": (answer.loads / force).tolist(),
                  "damaged_length": [0.0] + [float(model.weight[point.damage > 0].sum()) / length for point in path.points],
                  "parted_length": [0.0] + [float(model.weight[point.damage >= 1].sum()) / length for point in path.points]}
                 | ({} if answer.gauge_strains is None else {"gauge_strain": answer.gauge_strains.tolist()}),
    }


def gauge_words(repair: Repair, units: str) -> dict:
    """A gripped strip's gauge as a run's model states it (ADR-0196): its length and face, and the laminate's thickness a load is
    divided by to read it as a stress, in the system's unit; nothing when the strip states none."""
    if repair.gauge_length_m is None:
        return {}
    length = unit_system(units)["length"][0]
    return {"gauge": {"length": repair.gauge_length_m / length, "face": repair.gauge_face, "thickness": repair.thickness_m / length}}


ENDED_WORDS = {"gone": "the whole bond parted and the load never fell",
               "steps": "the path was not followed to a load at which the bond lets go: the run's limit of steps came first",
               "stalled": "the path could not be followed further, so no load at which the bond lets go was found",
               "time": "the path was not followed to a load at which the bond lets go: the time the run was given came first"}


def headline(report: dict) -> str:
    """The run in one line."""
    u, onset, fell = report["units"], report["onset"], report["let_go"]
    line = f"The bond first softens at {onset['load']:.4g} {u['force']} (r = {onset['r']:.4g} {u['length']}, {onset['part']})"
    if fell is not None:
        return line + (f"; in this model it lets go at {fell['load']:.4g} {u['force']}, with {fell['softening_length']:.3g} {u['length']} of its "
                       f"{report['model']['bond_length']:.3g} {u['length']} softening and {fell['parted_length']:.3g} {u['length']} parted. "
                       "Not the repair's strength: the plies are not checked for damage")
    return line + f"; the largest load reached is {report['largest']['load']:.4g} {u['force']}: {ENDED_WORDS[report['ended']]}"


def main(argv: list[str] | None = None) -> int:
    """`python -m anisotropy_fea.repair_bond <repair.toml> [--out DIR] [--size mm] [--fine mm] [--steps N] [--seconds S]
    [--most N]`: follow the bond of a repair file until it lets go and print the answer in the file's units; with --out, keep
    repair-bond.json there, the report with the run in one line as its `headline`. With --seconds the run is read as far
    as it went in that time, and with --most a slice of more elements is refused (the page gives both; a run from the
    command line has neither unless asked). Ends with status 2 and "refused: ..." when the repair cannot be read, modelled
    or followed, or fails a check of the run."""
    import argparse

    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.repair_bond", description="Follow a stepped patch repair's bond until it lets go (ADR-0140).")
    parser.add_argument("repair", type=FilePath, help="the repair, a TOML file (engine/examples/example-patch-repair.toml) or the same table as .json")
    parser.add_argument("--out", type=FilePath, help="folder for repair-bond.json")
    parser.add_argument("--size", type=float, help="the longest element along the slice, mm")
    parser.add_argument("--fine", type=float, help="the element length beside every edge, mm")
    parser.add_argument("--steps", type=int, default=1500, help="the most states the path may have (default 1500)")
    parser.add_argument("--seconds", type=float, help="the time the run is given; a path not followed to its end by then is read as far as it went")
    parser.add_argument("--most", type=int, nargs="?", const=MOST_ELEMENTS, help=f"refuse a slice of more elements than this ({MOST_ELEMENTS:,} when no number is given)")
    args = parser.parse_args(argv)
    try:
        case = read_repair_file(args.repair)
        repair, _ = repair_from_dict(case)
        answer = run_bond(repair, element_size_m=None if args.size is None else args.size * MM, fine_m=None if args.fine is None else args.fine * MM,
                          steps=args.steps, units=case["units"], seconds=args.seconds, most_elements=args.most)
        report = bond_report(answer, case["units"])
    except (BondRunError, RepairError, ShapeError, OSError) as error:
        print(f"refused: {(str(error).splitlines() or [type(error).__name__])[0]}")
        return REFUSED
    u, model, law = report["units"], report["model"], report["law"]
    length, stress, force = u["length"], u["stress"], u["force"]
    print(case.get("title") or args.repair.stem)
    print(f"{model['elements']} elements, {model['pairs']} pairs along {model['bond_length']:.4g} {length} of bond, elements {model['fine_size']:.3g} to "
          f"{model['element_size']:.3g} {length} long; {model['states']} states, {model['solves']} solves, {model['seconds']:.1f} s")
    print(f"The bond: {law['shear_strength']:g} {stress} and {law['shear_energy']:g} {u['energy']} in shear (gone at a slip of {law['final_slip']:.3g} {length}), "
          f"{law['peel_strength']:g} {stress} and {law['peel_energy']:g} {u['energy']} in peel (gone at an opening of {law['final_opening']:.3g} {length})")
    print(f"Checks: far-field strain within {report['checks']['far_field']:.1e} of the laminate theory's; the plies' forces add up to the load "
          f"within {report['checks']['equilibrium']:.1e} of it")
    print(f"\n{headline(report)}")
    fell = report["let_go"]
    if fell is not None:
        print(f"\n{'bond at that load':<36} {'length':>8} {'softening':>10} {'parted':>8} {'largest shear':>14} {'largest peel':>13}   ({length}, {stress})")
        for line in fell["lines"]:
            print(f"{line['name']:<36} {line['length']:>8.4g} {line['softening_length']:>10.3g} {line['parted_length']:>8.3g} "
                  f"{np.abs(line['shear']).max():>14.4g} {max(line['peel']):>13.4g}")
    worst = report["last"]["most_damaged"]
    print(f"\nWhen the run stops, at {report['last']['load']:.4g} {force}, the bond is most damaged at r = {worst['r']:.4g} {length} ({worst['part']})")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / REPORT).write_text(json.dumps(report | {"headline": headline(report)}, indent=1), encoding="utf-8")
        print(f"\n{args.out / REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
