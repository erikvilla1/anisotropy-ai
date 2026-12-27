"""A repair's slice carried until the plies and the bond together cannot hold the load (ADR-0141).

The slice and the bond are the bond run's own (`repair_bond`, ADR-0140); what is added is that every ply may damage
(`ply_damage`): a break across the fibres and a crack along them, each softening over its fracture energy. The load is
raised from the first softening of anything, bond or ply, until the slice cannot hold it, and what the run gives is the
largest load it does hold, the smallest it does not, and what had failed at the largest.

A crack in the bond, or between the patch's plies, runs only where its end has several elements to soften over. A thin or brittle
bond softens over far less than an element that suits the plies, and its crack would stop at that element's edge: there the
bond's strength is lowered and its energy kept (`running_laws`, amendment 10).

A ply's crack softens over a band of elements one element wide (`ply_damage`), so an element must be short enough along
the load for its crack to soften in it at all: `longest_element` is that length, and the run shortens its elements to it.
The load's own direction matters, so a crack whose plane holds it is not followed: in a 0 degree ply the matrix crack, in a
90 degree ply the fibre break.

    python -m anisotropy_fea.repair_plies <repair.toml> [--out DIR] [--size mm] [--fine mm] [--meshes N] [--finer N]
        [--seconds S] [--most N] [--result outcome.json --progress progress.json]

The command prints the answer in the file's units and, with --out, keeps `repair-plies.json` there. With --meshes it runs
the same repair on that many meshes, each a little finer, and reports the spread of the load: a load this run gives is to
be read with that spread beside it (AGENTS.md, no number without its mesh study). As a job of the page (ADR-0141 amendment
1) it is one mesh at a time, the run's own or one `--finer`, within a time (`--seconds`) and a number of elements
(`--most`), and it writes its stage and its outcome as a wing's check does (`--progress`, `--result`).

Where the repair says its patch's plies may part from each other (ADR-0200), they do: the slice's nodes are split along
every length where two of them lie one on the other, and the two sides are held by the law the repair states, softening and
parting as the bond does. The laminate's own plies do not part (delamination of the panel itself), and what this does not do
besides: a ply crushing across its fibres, and a saturation of matrix cracking. Where the panel's far field itself cracks, the number of cracked elements grows with the mesh, so the
mesh study is what says whether a load may be read.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, replace
from pathlib import Path as FilePath

import numpy as np
from anisotropy_engine.repair.changes import from_library
from anisotropy_engine.repair.description import Repair, RepairError, RepairMaterial
from anisotropy_engine.repair.repair_file import ply_needs, repair_from_dict
from anisotropy_engine.repair.solid import ply_compliance, resin_stiffness
from anisotropy_engine.units import UNIT_SYSTEMS

from .bond_solver import BondError, BondModel, PairLaws, running_strength
from .hole_study import SETTLED, estimate as grid_estimate, settled as grid_settled
from .ply_damage import Held, Holder, PlyDamage
from .repair_bond import PUSHED_REFUSED, BondRunError, RepairBondModel, build_bond_model, check_far_field, gauge_words, unit_system
from .repair_grips import GAUGE_CHORD, LIMIT_SOLVES
from .repair_model import MOST_ELEMENTS, across, strip_width
from .repair_panel import PanelSlip, panel_slip
from .repair_range import Beside, decides, range_of, range_words, run_words
from .repair_shape import MM, REFUSED, ShapeError, read_repair_file
from .whole_slice import whole_slice

REPORT = "repair-plies.json"
# Of the longest element a crack can soften in at all, what the run takes. An element at the bound softens over no strain
# at all and one near it over almost none, which takes the load the slice holds far below where a finer mesh puts it (the
# example repair gave 852 N/mm at four fifths of the bound against 1,186 to 1,206 N/mm on three finer meshes, ADR-0141). At
# this fraction a crack softens over at least two and a half times the strain at which it begins.
SHORTEN = 0.4
# Of the length a bond's crack softens over (`bond_solver.softening_length`), the longest element it runs through at the bond's own
# strength; in a longer one the strength is lowered until the length fits (ADR-0141 amendment 10). The crack's end was
# seen to soften over about 0.7 of that length, so it always has three elements or more to soften in.
RUNNING = 0.2
RISE = 1.15  # the load is raised by this much at a time while the slice holds it
WITHIN = 0.005  # of the load: how near the largest load held and the smallest not held are brought
LEVEL = 1e-9  # of the largest: elements this near it are level with it, and the first of them is the one named
MESH_STEP = 0.8  # each mesh of a study has elements this much shorter than the one before
EQUILIBRIUM_TOLERANCE = 1e-3  # of the load: how nearly the plies' forces must add up to it at the largest load held
ENDS_STAGE = "ends"  # after those, a repair that states a low and a high for a value: carried at them too (`repair_range`, amendment 14)
STAGES = ("build", "soften", "raise", "close")  # a job's steps: the model, the first softening held, the load raised, the largest closed in on
WHOLE_SETS = "whole"  # why no more than the load held is given: the same repair with its patch's plies whole holds no more (`run_lower`)
WHOLE_TIME = 2 / 3  # of a run's time, what it is given with the patch's plies whole (`run_lower`): capped at that load, the second is shorter
PANEL_SLIPS = "panel"  # why a load is not held: the whole panel comes apart across its width at it (`panel_slip`), not the slice
OUTPUT_KEY = "repair_plies"  # the key a job's outcome lists the report under
# a ply's damages as the report names them: a woven ply's warp is its fibre, its weft breaks the same two ways, and its crack
# between the two slides only, "shear" (ADR-0197); "matrix" is a unidirectional ply's crack along its fibres
# a ply whose shear yields and softens (ADR-0203): "shear_yield" where it has yielded, "shear_softening" where its shear damage has begun
CRACKS = ("fibre_tension", "fibre_compression", "matrix", "weft_tension", "weft_compression", "shear", "shear_yield", "shear_softening")
CRACK_WORDS = {"fibre_tension": "broken across the fibres", "fibre_compression": "crushed along the fibres", "matrix": "cracked along the fibres",
               "weft_tension": "broken across the weft", "weft_compression": "crushed along the weft", "shear": "cracked in shear",
               "shear_yield": "yielded in shear", "shear_softening": "softened in shear"}
BENDS = ("shear_yield", "shear_softening")  # a ply's shear yielding and softening (ADR-0203): no crack, and none through
PART_WORDS = {"parent": "the laminate", "patch": "the patch", "cover": "a cover ply"}


def material_energies(material: RepairMaterial) -> tuple[float, float, float | None, float, float | None, float | None]:
    """A ply material's fracture energies, J/m^2: the fibre's (a woven ply's warp's) in tension and compression, the matrix
    crack's in tension (None for a woven ply) and in shear, and the weft's in tension and compression (None for a tape)."""
    energies = material.energies
    if energies is None:
        raise BondRunError(f"The plies of {material.name!r} have no fracture energies")
    return (energies.fibre_tension, energies.fibre_compression, energies.matrix_tension, energies.matrix_shear, energies.weft_tension,
            energies.weft_compression)


def longest_element(repair: Repair) -> float:
    """The longest element along the load whose every crack can still soften in it, m. A crack softens over a band as wide
    as the element, and its fracture energy must be above the energy the ply holds when it reaches its strength
    (G > X^2 b / 2 E), so the band, and with it the element, has an upper bound; the smallest bound of the four cracks of
    every material is the answer."""
    smallest = None
    materials = [repair.parent_material]
    for other in (repair.patch_material, repair.material("cover")):  # the patch's and the cover's when they are their own
        if all(other is not seen for seen in materials):
            materials.append(other)
    for material in materials:
        lamina = material.lamina
        if lamina.strengths is None:
            raise BondRunError(f"The plies of {material.name!r} have no strengths")
        strengths = lamina.strengths
        fibre_t, fibre_c, matrix_t, matrix_s, weft_t, weft_c = material_energies(material)
        cracks = [(fibre_t, strengths.F1t, lamina.E1), (fibre_c, strengths.F1c, lamina.E1), (matrix_s, strengths.F6, lamina.G12)]
        cracks += [(weft_t, strengths.F2t, lamina.E2), (weft_c, strengths.F2c, lamina.E2)] if material.woven else [(matrix_t, strengths.F2t, lamina.E2)]
        for energy, strength, modulus in cracks:
            bound = 2 * energy * modulus / strength**2
            smallest = bound if smallest is None else min(smallest, bound)
    return float(smallest)


@dataclass(frozen=True)
class RepairPliesModel:
    """A repair's slice whose plies may damage. `built` is the bond run's own model of the slice; `model` is it again with
    the plies' damage and with the load on the panel's end alone (the stress the width strain makes is the plies' own now,
    and moves with their damage). `ply` names the ply of every element: its angle, and its number in the laminate or the
    patch as the slice's rectangles give them."""

    built: RepairBondModel
    model: BondModel
    plies: PlyDamage
    element_size_m: float
    kind: tuple[str, ...]
    angle_deg: np.ndarray
    ply: np.ndarray
    # of its own strength, what each pair is given so that a crack runs through its element (`running_laws`); 1 where the element is short enough
    strength_share: np.ndarray

    @property
    def repair(self) -> Repair:
        return self.built.repair

    @property
    def end(self) -> np.ndarray:
        """The movements along the load of the nodes on the panel's end. The run holds them to one movement: the end moves
        as one, and each ply there takes the share of the load its stiffness gives it, with its damage."""
        along = self.model.nodes[:, 0]
        return 2 * np.flatnonzero(np.isclose(along, along.max(), rtol=0.0, atol=1e-9 * along.max()))

    def place(self, element: int) -> dict:
        """Where an element is: the kind of part, its ply and angle, and its distance from the repair's middle (m)."""
        middle = self.model.nodes[self.model.elements[element]][:4, 0].mean()
        return {"kind": self.kind[element], "ply": int(self.ply[element]), "angle": float(self.angle_deg[element]), "r": float(middle)}

    def where(self, element: int, units: str = "mm-MPa") -> str:
        """Where an element is, in the customer's words and a unit system's length: the part, its ply and its distance from
        the repair's middle."""
        at = self.place(element)
        scale, label = unit_system(units)["length"]
        return f"{PART_WORDS[at['kind']]}, ply {at['ply']} at {at['angle']:g} degrees, {at['r'] / scale:.3g} {label} from the middle"


def pair_lengths(built: RepairBondModel) -> np.ndarray:
    """The length along the slice of the element each pair lies on, m: the longer of the two where it lies between two of its
    own stretch."""
    lines = built.mesh.r_lines_m
    size, slack = np.diff(lines), 1e-6 * float(np.min(np.diff(lines)))
    out = np.zeros(len(built.model.weight))
    for stretch in built.stretches + built.interfaces:
        r = built.pair_r_m[stretch.pairs]
        first, last = np.searchsorted(lines, r.min() - slack), np.searchsorted(lines, r.max() - slack) - 1  # the stretch's elements
        left = np.clip(np.searchsorted(lines, r - slack) - 1, first, last)
        right = np.clip(np.searchsorted(lines, r + slack) - 1, first, last)
        out[stretch.pairs] = np.maximum(size[left], size[right])
    return out


def running_laws(built: RepairBondModel) -> tuple[PairLaws, np.ndarray]:
    """The law of every pair with its two strengths lowered where its element is longer than `RUNNING` of the length the bond
    softens over, its energies and stiffnesses kept (`running_strength`, ADR-0141 amendment 10), and the smaller of the two
    strengths' shares of their own. The solids' moduli are the softest of the elements touching the pair: a thin or brittle
    bond's crack would otherwise stop at the edge of a long element, and the slice be said to hold more than it does."""
    model, law = built.model, built.model.law
    moduli = np.array([[1 / np.linalg.inv(solid)[k, k] for k in (2, 4)] for solid in built.solid])[built.mesh.region]
    at_node = np.full((len(model.nodes), 2), np.inf)
    np.minimum.at(at_node, model.elements.ravel(), np.repeat(moduli, model.elements.shape[1], axis=0))
    across_it, along_it = np.minimum(at_node[model.under], at_node[model.over]).T
    length, one = pair_lengths(built), np.ones(len(model.weight))
    peel = running_strength(across_it, law.peel_stiffness, law.peel_strength, law.peel_energy, length, RUNNING)
    shear = running_strength(along_it, law.shear_stiffness, law.shear_strength, law.shear_energy, length, RUNNING)
    laws = PairLaws(law.peel_stiffness * one, law.shear_stiffness * one, peel, shear, law.peel_energy * one, law.shear_energy * one)
    return laws, np.minimum(peel / law.peel_strength, shear / law.shear_strength)


def _first_of_most(near: np.ndarray) -> int:
    """The element (or pair) with the most, the first of those level with it: in an even strain many are, and the last digits of a
    solve, which differ from one equation solver to another, do not then choose the ply that is named (ADR-0141 amendment 9)."""
    return int(np.argmax(near >= near.max() * (1 - LEVEL)))


def _too_many(elements: int, most: int, size_m: float, units: str, at_least: bool = False) -> BondRunError:
    """The refusal of a slice larger than a run takes, with what makes it large (ADR-0141 amendment 1)."""
    scale, label = unit_system(units)["length"]
    return BondRunError(f"The slice would have {'more than ' if at_least else ''}{elements:,} elements, and this run takes at most {most:,}. For "
                        f"a crack to soften in them its elements are {size_m / scale:.3g} {label} long at most, over half the panel's length: "
                        "shorten the panel")


def _outer_m(repair: Repair) -> float:
    """How far from the middle the patch reaches, cover plies included."""
    return repair.patch_radius_m if repair.external else repair.cover_radius_m


def _middles_m(mesh) -> np.ndarray:
    """Each element's column's middle, from the repair's (m)."""
    return ((mesh.r_lines_m[:-1] + mesh.r_lines_m[1:]) / 2)[mesh.cell[:, 0]]


def _under_patch(repair: Repair, mesh) -> np.ndarray:
    """Which elements stand in a column the patch covers."""
    return _middles_m(mesh) < _outer_m(repair)


def _far_from_the_patch(repair: Repair, mesh) -> np.ndarray:
    """Which elements stand past midway from the patch to the panel's end, where the panel is strained evenly."""
    return _middles_m(mesh) > (_outer_m(repair) + repair.panel_length_m / 2) / 2


def build_plies_model(repair: Repair, *, element_size_m: float | None = None, fine_m: float | None = None, units: str = "SI",
                      most_elements: int | None = None, unrepaired: bool = False, hold: str | None = None) -> RepairPliesModel:
    """The model of a repair's slice whose plies may damage. `element_size_m` is the longest element along the slice, cut
    down to what lets every crack soften (`longest_element`); `fine_m` and `units` are as in `build_bond_model`. With
    `most_elements`, a slice with more elements than that is refused, one far larger before it is meshed. With `unrepaired`
    it is the same panel with no repair (`unrepaired_regions`): its laminate's plies whole, each ply's laws as in the repair,
    and its fibres free to break only across the middle column, where a strip pulled evenly breaks (its band by symmetry).
    `hold` is `build_bond_model`'s: the panel without its repair gripped at its ends (`"ends"`) is for checks, the run holds it
    flat."""
    if unrepaired and repair.panel_held == "ends" and tuple(repair.parent_angles) != tuple(reversed(repair.parent_angles)):
        raise BondRunError("Its laminate is not symmetric, so pulled while gripped at its ends it would bend; the panel without its "
                           "repair is carried only held flat, as a symmetric laminate stays when pulled. The repair itself is carried")
    needs = ply_needs(repair)
    if needs:
        raise BondRunError("To carry the repair until the plies and the bond cannot hold the load it needs "
                           + "; ".join(need["words"] for need in needs))
    longest = SHORTEN * longest_element(repair)
    size = longest if element_size_m is None else min(element_size_m, longest)
    if most_elements is not None and size > 0 and repair.panel_length_m / 2 / size > most_elements:  # at least this many columns
        raise _too_many(int(repair.panel_length_m / 2 / size), most_elements, size, units, at_least=True)
    built = build_bond_model(repair, element_size_m=size, fine_m=fine_m, units=units, delamination=True, unrepaired=unrepaired, hold=hold)
    if most_elements is not None and len(built.model.elements) > most_elements:
        raise _too_many(len(built.model.elements), most_elements, size, units)
    mesh, old = built.mesh, built.model
    count = len(old.elements)
    compliance, angle, strength, energy = np.empty((count, 6, 6)), np.empty(count), np.empty((count, 4)), np.empty((count, 4))
    woven, weft = np.zeros(count, dtype=bool), np.ones((count, 4))  # a woven ply's weft: its two strengths and two energies
    bend = np.zeros((count, 6))  # how a ply's shear yields and softens (ADR-0203): zero where it stays linear
    damages = np.ones(count, dtype=bool)
    kind, ply = [], np.empty(count, dtype=int)
    for element in range(count):
        part = mesh.regions[mesh.region[element]]
        if part.kind == "resin":  # a pocket's resin (ADR-0199) stays elastic: it is not a ply, and no strength of it is stated
            compliance[element], angle[element], ply[element] = np.linalg.inv(resin_stiffness(repair.pocket)), 0.0, 0
            strength[element], energy[element], damages[element] = 1.0, 1.0, False
            kind.append(part.kind)
            continue
        material = repair.material(part.kind)
        try:
            compliance[element] = ply_compliance(material.lamina, material.through)
        except RepairError as error:  # pragma: no cover - ply_needs has asked for the constants already
            raise BondRunError(str(error)) from error
        strengths = material.lamina.strengths
        angle[element], ply[element] = part.angle_deg, part.ply
        strength[element] = strengths.F1t, strengths.F1c, strengths.F2t, strengths.F6
        fibre_t, fibre_c, matrix_t, matrix_s, weft_t, weft_c = material_energies(material)
        # a woven ply has no matrix crack pulled open: its law's tension terms are never reached, and are given the shear's
        energy[element] = fibre_t, fibre_c, matrix_s if matrix_t is None else matrix_t, matrix_s
        if material.woven:
            woven[element], weft[element] = True, (strengths.F2t, strengths.F2c, weft_t, weft_c)
        if material.shear is not None:
            law = material.shear
            bend[element] = [0.0 if value is None else value for value in (law.yield_pa, law.hardening_pa, law.power, law.onset_pa, law.rate, law.most)]
        kind.append(part.kind)
    plies = PlyDamage(compliance, angle, strength[:, 0], strength[:, 1], strength[:, 2], strength[:, 3], energy[:, 0], energy[:, 1],
                      energy[:, 2], energy[:, 3], damages, built.width, woven=woven, weft_tension=weft[:, 0],
                      weft_compression=weft[:, 1], weft_tension_energy=weft[:, 2], weft_compression_energy=weft[:, 3],
                      # a strip pulled evenly breaks across one section, not along its whole length at once: its middle, where
                      # the half slice's band lies by symmetry (the panel without its repair)
                      breaks=mesh.cell[:, 0] == 0 if unrepaired else True,
                      # and there at once: the whole strip springs back into that section, with far more than its fibres' energy;
                      # and so does a repaired panel where it is strained evenly, far from the patch
                      snaps=unrepaired | _far_from_the_patch(repair, mesh),
                      # nothing pulls the panel across its width, so as its plies crack and yield each station's width strain follows
                      # its stack: a strip's, the panel's without its repair and a round repair's panel's past the patch, which
                      # holds the stations under the patch to its own (ADR-0141 amendments 4 and 12)
                      stations=mesh.cell[:, 0], heights=np.diff(mesh.z_lines_m)[mesh.cell[:, 1]],
                      under_patch=None if unrepaired or repair.patch_shape == "strip" else _under_patch(repair, mesh),
                      **({} if not (bend[:, 0].any() or bend[:, 3].any()) else dict(zip(("shear_yield", "shear_hardening", "shear_power", "shear_onset", "shear_rate",
                                                                  "shear_most"), bend.T))))
    law, share = (old.law, np.zeros(0)) if not len(old.weight) else running_laws(built)
    try:
        model = BondModel(old.nodes, old.elements, old.stiffness, old.under, old.over, old.weight, law, old.fixed, built.end_load,
                          plies=plies, tied=old.tied, stiffening=old.stiffening, turn=old.turn)
    except BondError as error:
        raise BondRunError(str(error)) from error
    return RepairPliesModel(built, model, plies, size, tuple(kind), angle, ply, share)


@dataclass(frozen=True)
class PliesState:
    """The slice at one load: the load per unit width (N/m), the movement of the panel's end along the load (m), how much of
    the bond has begun to soften and how much carries nothing, and for every element its three damages."""

    load: float
    end_movement_m: float
    softening_m: float
    parted_m: float
    fibre_tension: np.ndarray
    fibre_compression: np.ndarray
    matrix: np.ndarray
    gauge_strain: float | None = None  # what a gripped strip's gauge reads (ADR-0196)
    bond: np.ndarray | None = None  # each pair's damage, 0 whole to 1 parted (ADR-0141 amendment 2)
    weft_tension: np.ndarray | None = None  # a woven ply's weft's damages (ADR-0197); zero in a unidirectional ply
    weft_compression: np.ndarray | None = None
    plies_softening_m: float = 0.0  # where the patch's plies may part (ADR-0200): the length softening, and the length parted
    plies_parted_m: float = 0.0
    shear_yield: np.ndarray | None = None  # a ply whose shear yields (ADR-0203): its plastic shear strain so far, and its shear damage
    shear_softening: np.ndarray | None = None

    def crack(self, name: str, woven: np.ndarray) -> np.ndarray:
        """Every element's damage of one of `CRACKS`; `woven` says which elements are of a woven ply, whose crack between
        warp and weft is "shear" and not "matrix". A ply's shear yielding is its plastic shear strain so far (ADR-0203)."""
        if name in ("matrix", "shear"):
            return np.where(woven if name == "shear" else ~woven, self.matrix, 0.0)
        found = getattr(self, name)
        return np.zeros_like(self.matrix) if found is None else found


@dataclass(frozen=True)
class PliesAnswer:
    """A repair carried until its plies and its bond cannot hold the load.

    `onset` is the load at which anything first softens, `onset_words` what it was and `onset_place` where (None for the
    bond); `held` is the largest load the slice holds and `not_held` the smallest it does not, so the load it carries in this
    model lies between them. `ended` says how the search stopped: "closed" (the two loads are as near as asked), "levels"
    (the limit of loads tried came first) or "time" (the run's time came first); `not_held` is None when the time came before
    any load the slice does not hold was found, and `held` is then a load it holds and no more. `equilibrium_error` is the
    run's check, as a fraction."""

    built: RepairPliesModel
    seconds: float
    onset: float
    onset_words: str
    held: PliesState
    not_held: float | None
    why: str
    levels: tuple[PliesState, ...]
    solves: int
    equilibrium_error: float
    ended: str = "closed"
    onset_place: dict | None = None
    onset_crack: str = "bond"
    onset_event: str = "bond_softens"  # the first softening as `EVENTS` names it (ADR-0141 amendment 2)
    onset_pair: int | None = None  # the pair at which the bond first softens, when it softens first
    # a gripped strip's gauge read with the plies' own laws: the chord modulus over `GAUGE_CHORD` (`gauge_chord`); None without a gauge
    chord: dict | None = None
    unrepaired: bool = False  # the panel with no repair (`unrepaired_regions`), carried as the repair is
    flips: int = 0  # holds ended with a crack flipping open and closed, its two states at rest and alike (`Holder.hold`)
    # a round repair's panel comes apart across its width at no more than this load, which the slice cannot see (`panel_slip`, amendment 13)
    slip: PanelSlip | None = None
    # where the patch's plies may part, the same repair's other run (`run_lower`, ADR-0200 amendment 2): `whole` with them whole, where this
    # run has them free to part, and `free` with them free to part, where this one, with them whole, sets the load
    whole: PliesAnswer | None = None
    free: PliesAnswer | None = None
    whole_slice: bool = False  # a break across the fibres, or a woven ply's weft, began, and from there on the whole slice was carried (`whole_slice`, amendment 16)

    @property
    def beside(self) -> PliesAnswer | None:
        """The same repair's other run, with its patch's plies free to part or whole as this one's are not; None where it has one run."""
        return self.free if self.free is not None else self.whole

    @property
    def load(self) -> float:
        """The load the repair carries in this model: the largest the slice holds."""
        return self.held.load

    @property
    def spread(self) -> float | None:
        """How wide the bracket around that load is, as a fraction of it; None when no load it does not hold was found."""
        return None if self.not_held is None else (self.not_held - self.held.load) / self.held.load


def _state(built: RepairPliesModel, held: Held) -> PliesState:
    weight, damage, own = built.model.weight, held.damage.bond, built.built.bond
    softening, parted = (damage > 0) & (damage < 1), damage >= 1
    fibre_t, fibre_c, matrix, weft_t, weft_c = built.plies.five(held.damage.plies)
    bent = len(held.damage.plies) == 8  # a ply whose shear yields (ADR-0203)
    return PliesState(float(held.load), float(built.built.end_load @ held.displacement),
                      float(weight[softening & own].sum()), float(weight[parted & own].sum()),
                      fibre_t.copy(), fibre_c.copy(), matrix.copy(), built.built.gauge_strain(held.displacement), damage.copy(),
                      weft_t.copy(), weft_c.copy(), float(weight[softening & ~own].sum()), float(weight[parted & ~own].sum()),
                      held.damage.plies[6].copy() if bent else None, held.damage.plies[7].copy() if bent else None)


def _forces_along(built: RepairPliesModel, held: Held, plies: PlyDamage | None = None) -> np.ndarray:
    """The force along the load the plies carry across every station (N/m), at a state with its damage: each element's mean
    stress along the load times its height, summed through the thickness. A gripped strip's stiffening by its pull carries none
    (`bond_solver.turning_stiffness`), so where a station has broken through nothing is left to carry its load. With `plies`, those of the whole slice
    (`whole_slice`), the state is the whole's and so are the stations."""
    plies = built.plies if plies is None else plies
    whole = (np.ones(len(plies.angle_deg), dtype=bool),) * 2
    ways = held.pulled if held.pulled is not None else whole
    own = plies.own_strain(held.displacement, held.load, held.damage.plies, ways)
    pulled = held.pulled if held.pulled is not None else plies.pulled(own, held.damage.plies, whole)
    stress = plies.stress(own, held.damage.plies, pulled)
    slice_stress = plies.in_slice_axes(stress)[:, 0]
    return np.bincount(plies.stations, weights=slice_stress * plies.heights)


def gauge_chord(built: RepairPliesModel, holder: Holder, solves: int, until: float | None = None) -> dict | None:
    """A gripped strip's gauge as its test reads it, with the plies' own laws (ADR-0196's chord, `GAUGE_CHORD`): the load at
    which the gauge reads each of the two strains, each held from no damage, so a ply's shear that yields or a crack that opens
    below them bends the line as it would in the test; the chord modulus is the change of the load over the laminate's
    thickness over the change of strain. From a load at which a break begins (`Holder.watched`) the whole slice is held in the
    half's place (amendment 16), and the gauge reads the mean of its two sides. None without a gauge, when the gauge shortens
    under the pull, or when the slice does not hold a load the chord needs."""
    gauge, repair = built.built.gauge, built.repair
    if gauge is None:
        return None
    per_unit = float(gauge @ holder.unit) / repair.gauge_length_m
    if not per_unit > 0:
        return None
    loads, joined = [], None
    for target in GAUGE_CHORD:
        load = target / per_unit
        for _ in range(LIMIT_SOLVES):
            now = holder.hold(load, holder.begin(), solves, until)
            if now.why == "break":
                joined = whole_slice(built.model, built.end)
                holder, solves = Holder(joined.model, tied=joined.end), max(solves, len(joined.model.weight))
                now = holder.hold(load, holder.begin(), solves, until)
            if not now.held:
                return None
            strain = built.built.gauge_strain(now.displacement if joined is None else joined.as_half(now).displacement)
            if abs(strain / target - 1) <= 1e-7:
                break
            load *= target / strain
        loads.append(load)
    thickness = repair.thickness_m
    return {"from": GAUGE_CHORD[0], "to": GAUGE_CHORD[1], "loads": loads, "thickness": thickness,
            "modulus": (loads[1] - loads[0]) / thickness / (GAUGE_CHORD[1] - GAUGE_CHORD[0])}


def run_plies(repair: Repair, *, element_size_m: float | None = None, fine_m: float | None = None, most: int = 60,
              solves: int = 1000, units: str = "SI", seconds: float | None = None, most_elements: int | None = None,
              on_stage=None, unrepaired: bool = False, whole: PliesAnswer | None = None) -> PliesAnswer:
    """Build the repair's slice with its plies able to damage and raise the load until it cannot hold it. Before any load is
    raised the elastic slice is held to ADR-0140's far-field check, so a panel too short round its repair is refused in the
    time of one solve. `units` is the system a refusal states its numbers in.

    `seconds` is the time the whole run is given (ADR-0141 amendment 1): when it comes, the load being tried is dropped,
    since nothing is known of it, and the answer is what was found by then, `ended` by "time". `most_elements` refuses a
    larger slice before anything is solved. `on_stage` is called with each of `STAGES` as it begins.

    `solves` is the fewest turns a load is held for before a damage still growing counts it as not held; a model with more
    pairs than that is given one turn a pair (ADR-0200): a crack held at one load spreads from pair to pair over turns, so a
    hold shorter than the pairs it may run along cuts it off while it still runs, and a load the slice holds reads as not.

    A gripped strip with a gauge is read by its gauge too, with the plies' laws (`gauge_chord`). With `unrepaired` the run carries
    the same panel with no repair (`build_plies_model`), so the repair's load can be given as a share of the panel's. `whole` is
    the same repair carried with its patch's plies whole: no load past the one it held is tried, and where the slice holds that one
    too the answer is that load (`run_lower`)."""
    started = time.perf_counter()
    until = None if seconds is None else started + seconds
    stage = on_stage or (lambda name: None)
    force, label = unit_system(units)["N"]
    stage("build")
    built = build_plies_model(repair, element_size_m=element_size_m, fine_m=fine_m, units=units, most_elements=most_elements, unrepaired=unrepaired)
    try:
        # from the first break across the fibres on, wherever it begins, the whole slice is carried (amendment 16): the half breaks
        # alike on both sides, and on the cut twice over. The panel without its repair is let go at once, with no energy to spend
        holder = Holder(built.model, tied=built.end, watched=None if unrepaired else np.flatnonzero(~built.plies.snaps))
    except BondError as error:
        raise BondRunError(str(error)) from error
    check_far_field(built.built, holder.unit, 1.0)
    solves = max(solves, len(built.model.weight))  # one turn a pair at the least (ADR-0200)
    slip = None if unrepaired else panel_slip(repair, built.built.mesh)
    most_load = np.inf if slip is None else slip.load  # no load past it is tried: the panel cannot hold it, whatever the slice does
    cap = np.inf if whole is None else whole.held.load  # nor any past what the repair holds with its patch's plies whole
    chord = gauge_chord(built, holder, solves, until)
    stage("soften")
    damage = holder.begin()
    first = holder.hold(min(holder.onset_load / (1 + 1e-3), most_load / (1 + WITHIN), cap), damage, solves, until)
    if first.why == "time":
        raise BondRunError("The run's time came before the slice had been carried to its first softening: a shorter panel makes a model it gets through")
    if not first.held:
        raise BondRunError("The slice does not hold the load at which it first softens: the model cannot be carried from there")
    plies = built.plies
    each = plies.nearness_each(plies.own_strain(holder.unit, 1.0, damage.plies), damage.plies, plies.own_points(holder.unit, 1.0, damage.plies))
    nearest = max(float(near.max()) for near in each.values())
    # the first softening is a ply's when a ply reaches its onset at the load the whole model first softens at
    ply_first = holder.onset_load >= 1.0 / max(nearest, 1e-300) * (1 - 1e-9)
    place, crack, event, pair = None, "bond", "bond_softens", None
    if ply_first:
        way = max(each, key=lambda name: float(each[name].max()))
        element = _first_of_most(each[way])
        event = "shear" if way == "matrix" and plies.woven[element] else way
        crack = {"fibre_tension": "fibre", "fibre_compression": "fibre", "shear_yield": "shear_yield", "shear_softening": "shear_softening"}.get(event, event.split("_")[0])
        place = built.place(element)
        onset_words = ONSET_WORDS[crack] + built.where(element, units)
    else:
        pair = _first_of_most(built.model.law.index(*built.model.jumps(first.displacement)))
        if built.built.bond[pair]:
            onset_words = "the bond, " + built.built.stretches[0].name if len(built.built.stretches) == 1 else "the bond"
        else:  # the patch's plies parting first (ADR-0200)
            event, crack = "delamination_softens", "delamination"
            onset_words = "the patch's plies parting, " + next(one.name for one in built.built.interfaces if pair in one.pairs).lower()
    held, not_held, why, ended = [first], None, "held", "levels"
    begun, joined, top, top_plies = [holder], None, first, holder.plies  # the whole slice, from the load at which a break begins (`whole_slice`)
    state = first.damage  # the last load held's damage, of the slice the holder holds: the half, then the whole
    stage("raise")
    for _ in range(most):
        last = held[-1]
        if not_held is not None and not_held <= last.load * (1 + WITHIN):
            ended = "closed"
            break
        if last.load >= cap:  # it holds what the repair holds with its patch's plies whole: that load is given, and that run's finding
            not_held, ended = whole.not_held, whole.ended
            why = whole.why if whole.why in ("held", "solves", PANEL_SLIPS) else WHOLE_SETS
            break
        aim = min(last.load * RISE, cap) if not_held is None else 0.5 * (last.load + not_held)
        if aim >= most_load:
            stage("close")
            not_held, why = most_load, PANEL_SLIPS
            continue
        now = holder.hold(aim, state, solves, until)
        if now.why == "break":
            joined = whole_slice(built.model, built.end)
            ways, state = joined.ways(*holder.ways), joined.damage(state)
            holder = Holder(joined.model, tied=joined.end)
            holder.ways = ways
            begun.append(holder)
            solves = max(solves, len(joined.model.weight))  # one turn a pair, as in the half
            now = holder.hold(aim, state, solves, until)
        if now.why == "time":  # nothing is known of this load: the answer is what was found before it
            ended = "time"
            break
        if now.held:
            held.append(now if joined is None else joined.as_half(now))
            state, top, top_plies = now.damage, now, holder.plies
        else:
            if not_held is None:
                stage("close")
            not_held, why = now.load, now.why
    if not_held is None and ended != "time":
        raise BondRunError(f"The slice held every load tried, up to {held[-1].load / force:.4g} {label} of width")
    error = float(np.max(np.abs(_forces_along(built, top, top_plies) - top.load))) / abs(top.load)
    if not error < EQUILIBRIUM_TOLERANCE:
        raise BondRunError(f"At the largest load it holds the plies' forces along the load do not add up to the load at every station "
                           f"(off by {error:.2e} of it)")
    return PliesAnswer(built, time.perf_counter() - started, begun[0].onset_load, onset_words, _state(built, held[-1]),
                       None if not_held is None else float(not_held), why, tuple(_state(built, one) for one in held), sum(one.solves for one in begun), error,
                       ended, place, crack, event, pair, chord, unrepaired, sum(one.flips for one in begun), slip, whole,
                       whole_slice=joined is not None)


def run_lower(repair: Repair, *, seconds: float | None = None, on_stage=None, **options) -> PliesAnswer:
    """`run_plies`, and where the patch's plies may part (ADR-0200) the lower of two loads (amendment 2): the repair is carried with
    its patch's plies whole first, within `WHOLE_TIME` of the time, then with them free to part, no further than the load the first held. Plies that
    slip over each other relieve the bond, so a slice whose plies may part can hold more than one whose plies are whole; how
    much more rests on the strengths and energies stated between the plies, so a load above the whole patch's is not given."""
    if repair.delamination is None or options.get("unrepaired"):
        return run_plies(repair, seconds=seconds, on_stage=on_stage, **options)
    started = time.perf_counter()
    stage = on_stage or (lambda name: None)
    whole = run_plies(replace(repair, delamination=None), seconds=None if seconds is None else WHOLE_TIME * seconds,
                      on_stage=lambda name: stage(name) if name != "close" else None, **options)
    stage("close")
    left = None if seconds is None else max(seconds - (time.perf_counter() - started), 1.0)
    return lower_of(whole, run_plies(repair, seconds=left, whole=whole, **options))


def lower_of(whole: PliesAnswer, free: PliesAnswer) -> PliesAnswer:
    """Of a repair's run with its patch's plies whole and its run with them free to part, no further than the load the first held, the
    one that sets the load, with the other beside it. The state, the order and what keeps the load from being settled are then
    those of the slice the load is of; only the load at which the patch starts to come off is the lower of the two (`patch_off`)."""
    return replace(whole, free=free) if free.load >= whole.load else free


def patch_off(answer: PliesAnswer) -> dict | None:
    """Where a repair is carried twice (`run_lower`), the lower of the loads at which its two runs' bonds first part, in SI: neither
    run is always the lower. That load lies above the lower of the two loads held before (`after`; None where the bond parts at the
    first softening itself) and is no more than the lower of the two it was seen at (`load`); `plies` names the run that load is of,
    "whole" or "free", and `sets` whether that run sets the load held. A bond counts as soon as it may have parted by the load given,
    so where the other run's was found between two loads on either side of it the bounds hold that load. None for a repair carried
    once, or where neither bond was seen to part or each held whole up to the load given."""
    if answer.beside is None:
        return None
    seen = []
    for run in (answer, answer.beside):
        parts = next((one for one in failure_order(run) if one["what"] == "bond_parts"), None)
        if parts is None:
            continue
        after = parts["load"] if parts["after"] is None else min(parts["load"], parts["after"])
        if after < answer.load * (1 - 1e-9) or parts["load"] <= answer.load * (1 + 1e-9):  # it may have parted by the load given
            seen.append((parts["load"], after, run))
    if not seen:
        return None
    load, _, run = min(seen, key=lambda one: one[0])
    after = min(one[1] for one in seen)
    return {"load": load, "after": after if after < load else None, "plies": "whole" if run.built.repair.delamination is None else "free",
            "sets": run is answer}


# the firsts the order follows: a woven ply's weft breaks and its crack in shear too (ADR-0197), and the patch's plies softening
# and parting from each other where the repair says they may (ADR-0200)
EVENTS = ("bond_softens", "delamination_softens", "shear_softening", "shear_yield", "matrix", "shear", "bond_parts", "delamination_parts", "fibre_tension", "fibre_compression",
          "weft_tension", "weft_compression")
# a break (the fibres', or a woven ply's weft's) begins where its most strained point reaches the strength (ADR-0141 amendment 6); at a
# corner or a cut's end that strain grows as the mesh is refined, so the load a break begins at is not known from the model
BREAK_EVENTS = ("fibre_tension", "fibre_compression", "weft_tension", "weft_compression")
BREAK_BEGINS_WORDS = ("the load it begins at is not known from this model: a break begins where its most strained point reaches the strength, "
                      "and at a corner or the end of a cut that strain grows as the mesh is refined")
PAIR_EVENTS = {"bond_softens": (True, False), "bond_parts": (True, True), "delamination_softens": (False, False), "delamination_parts": (False, True)}


def failure_order(answer: PliesAnswer) -> list[dict]:
    """The order in which the repair fails as its load is raised (ADR-0141 amendment 2), in SI: for each of `EVENTS` that
    happened at a load the slice holds, the load held at which it was first seen (N/m), `after` the load held before it (or
    the first softening's, if higher), and where. The first softening is found at its own load, so its `after` is None.

    Where: a ply's element (`RepairPliesModel.place`) is the one most damaged that way at that load; the bond's pair, or the
    pair of the patch's plies that may part (ADR-0200), is the one first softening (its law's index highest) or, once some
    has parted, the first parted pair in the model's order, with its stretch's name and step and its distance from the
    repair's middle (m). A first seen only at the load the slice does not hold is not in the order: the run keeps no state
    of that load. `known` is false for a break (`BREAK_EVENTS`): the load it begins at is not known from the model, only that it has
    begun by `load`."""
    built, levels = answer.built, answer.levels
    bond = built.built
    own = bond.bond

    def pair_place(pair: int) -> dict:
        stretch = next(one for one in bond.stretches + bond.interfaces if pair in one.pairs)
        return {"part": stretch.name, "step": stretch.step, "r": float(bond.pair_r_m[pair])}

    first = answer.onset_place
    if answer.onset_event in PAIR_EVENTS:
        first = None if answer.onset_pair is None else pair_place(answer.onset_pair)
    order = [{"what": answer.onset_event, "load": answer.onset, "after": None, "place": first, "known": answer.onset_event not in BREAK_EVENTS}]
    for index, state in enumerate(levels):
        before = max(levels[index - 1].load, answer.onset) if index else answer.onset
        for what in EVENTS:
            if any(event["what"] == what for event in order):
                continue
            if what in PAIR_EVENTS:
                bonds, parts = PAIR_EVENTS[what]
                damage = np.zeros(len(own)) if state.bond is None else np.where(own == bonds, state.bond, 0.0)
                seen = damage >= 1 if parts else damage > 0
                if seen.any():
                    pair = int(np.flatnonzero(seen)[0]) if parts else _first_of_most(damage)
                    order.append({"what": what, "load": state.load, "after": before, "place": pair_place(pair), "known": True})
            else:
                damage = state.crack(what, built.plies.woven)
                if (damage > 0).any():
                    order.append({"what": what, "load": state.load, "after": before, "place": built.place(_first_of_most(damage)),
                                  "known": what not in BREAK_EVENTS})
    return order


ONSET_WORDS = {"fibre": "a break across the fibres of ", "matrix": "a crack along the fibres of ", "weft": "a break across the weft of ",
               "shear": "a crack in shear of ", "shear_yield": "the shear yielding of ", "shear_softening": "the shear softening of "}
# a length where the patch's plies may part (ADR-0200), in the customer's words
PARTED_WORDS = {"parted": "of the patch's plies has parted between two of them", "softening": "between the patch's plies is past its strength and still holding"}


# how much larger than the smallest element a break has softened in the largest may be before the run says its crack has reached
# elements coarse enough to hold it back (ADR-0141 amendment 6): a tip read in a larger element reads its strain lower
COARSER_PATH = 2.0


def unsettled(answer: PliesAnswer) -> dict:
    """What keeps the largest load held from being a settled value (ADR-0141 amendment 6), from the state at that load: the pairs
    of neighbouring elements along the load whose matrix cracks soften side by side, each spending the crack's energy, as a
    matrix crack is not yet held to one band; and how much larger the largest element a break (of the fibres or a woven ply's
    weft) has softened in is than the smallest, a crack run into larger elements being held back by them. And whether a break had
    begun by the largest load held (`break_set`): a break's load comes down to its settled value only as the mesh is refined (the
    more slowly the longer an element is against the length E G / X^2 over which the break spends its energy; `break_band_ratio`
    is the largest such ratio where a break has begun), so one mesh gives that load and may read it high. And the smallest share of
    its own strength given to a pair of a stretch that has begun to soften (`crack_strength_share`, 1 where every element is short
    enough, `running_laws`): below 1 its crack runs through elements too long for its own strength, and one mesh does not settle
    the load (amendment 10)."""
    plies, state = answer.built.plies, answer.held
    matrix = state.matrix
    have = plies.beside[:, 1] >= 0
    side = int(np.sum(have & (matrix > 0) & (matrix[np.maximum(plies.beside[:, 1], 0)] > 0)))
    broken = (state.fibre_tension > 0) | (state.crack("weft_tension", plies.woven) > 0)
    if state.fibre_compression is not None:
        broken |= state.fibre_compression > 0
    corners = answer.built.model.nodes[answer.built.model.elements][:, :4]
    size = np.maximum(np.ptp(corners[:, :, 0], axis=1), np.ptp(corners[:, :, 1], axis=1))
    ratio = float(size[broken].max() / size[broken].min()) if broken.any() else 1.0
    weft = state.crack("weft_tension", plies.woven) > 0
    spends = np.where(weft, plies.weft_tension_energy * plies._e2 / plies.weft_tension**2,
                      plies.fibre_tension_energy * plies._e1 / plies.fibre_tension**2)
    band = np.where(weft, plies.matrix_band, plies.fibre_band) / spends
    bond, share = answer.built.built, answer.built.strength_share
    begun = [stretch.pairs for stretch in bond.stretches + bond.interfaces if state.bond is not None and (state.bond[stretch.pairs] > 0).any()]
    lowered = float(share[np.concatenate(begun)].min()) if begun else 1.0
    return {"crack_strength_share": lowered, "matrix_side_by_side": side, "break_path_ratio": ratio, "break_path_coarser": ratio > COARSER_PATH,
            "break_set": bool(broken.any()), "break_band_ratio": float(band[broken].max()) if broken.any() else 0.0}


def unsettled_words(report: dict) -> str:
    """The loads' caveats in words (`unsettled`); empty when neither holds."""
    found = report.get("unsettled") or {}
    words = []
    if found.get("matrix_side_by_side"):
        words.append(f"Matrix cracks soften side by side in {found['matrix_side_by_side']:,} pairs of neighbouring elements along the load, "
                     "each spending the crack's energy, so the loads are not settled values: they move with the mesh.")
    if found.get("break_path_coarser"):
        words.append(f"A break reached elements {found['break_path_ratio']:.3g} times larger than the smallest it softened in, which can hold "
                     "a crack back and so read the load high.")
    if found.get("break_set"):
        words.append(BREAK_SET_WORDS.format(ratio=found["break_band_ratio"]))
    if found.get("crack_strength_share", 1.0) < 1:
        words.append(LONG_FOR_CRACK_WORDS.format(share=found["crack_strength_share"]))
    return " ".join(words)


# the largest load where a break had begun by it (ADR-0141 amendment 6): one mesh gives it, and reads it high by an amount it cannot say
BREAK_SET_WORDS = ("A break had begun by the largest load held, so that load is what this mesh gives, not a settled value: a break's load "
                   "comes down as the mesh is refined, and it may read high by an amount one mesh cannot say. The break ran through elements "
                   "up to {ratio:.2g} of the length over which it spends its energy.")


# the bond's crack in elements longer than it softens over (ADR-0141 amendment 10): what was done, and that one mesh does not settle it
LONG_FOR_CRACK_WORDS = ("Some elements are too long for a crack in the bond to run through at the bond's own strength, so there its strength was "
                        "lowered, to {share:.0%} of its own at the least, and its fracture energy kept. The largest load held is what this mesh "
                        "gives, not a settled value: a finer mesh says how far it moves.")


# a run made before the whole slice was carried (ADR-0141 amendment 16) charged a break on the cut at the repair's middle its whole energy,
# though its mirror image is the same break, and its load reads high (amendment 15). Said beside such a run's load, never a new one's
MIDDLE_BREAK_WORDS = ("This load may be too high, by about 11 % in the worst case found so far and possibly by more: "
                      "the repair breaks over the middle of the hole, where the model this run used gave a break more energy than it has. Carry the repair again for a corrected load.")


def middle_break_words(report: dict) -> str:
    """The warning beside a load the repair broke at over the middle of the hole, on this mesh or on another of its study; empty
    otherwise, and for a report made before it was looked for."""
    meshes = (report.get("study") or {}).get("meshes", [])
    return MIDDLE_BREAK_WORDS if any(one.get("middle_break") for one in (report["load"], *meshes)) else ""


def failed_table(answer: PliesAnswer) -> dict:
    """What had failed at the largest load the slice holds, as numbers in SI: the bond's lengths softening and parted, and
    for each of a ply's damages that has begun, how many elements, how many of them through, and where the worst is."""
    built, state = answer.built, answer.held
    plies = []
    for name in CRACKS:
        damage = state.crack(name, built.plies.woven)
        begun = int((damage > 0).sum())
        if begun:
            plies.append({"crack": name, "elements": begun, "through": int((damage >= 1).sum()), "worst": built.place(_first_of_most(damage))})
    table = {"bond": {"softening": state.softening_m, "parted": state.parted_m, "length": built.built.bond_length_m}, "plies": plies,
             "elements": int(built.plies.damages.sum())}  # the plies' elements: a pocket's resin is not a ply (ADR-0199)
    if built.built.interfaces:  # where the patch's plies may part (ADR-0200)
        table["delamination"] = {"softening": state.plies_softening_m, "parted": state.plies_parted_m, "length": built.built.interface_length_m}
    return table


def what_failed(answer: PliesAnswer, units: str = "mm-MPa") -> list[str]:
    """What had failed at the largest load the slice holds, in the customer's words and a unit system's length, most of it
    first."""
    table = failed_table(answer)
    scale, label = unit_system(units)["length"]
    bond, words = table["bond"], []
    if bond["parted"] > 0:
        words.append(f"{bond['parted'] / scale:.3g} {label} of the {bond['length'] / scale:.3g} {label} of bond carries nothing any more")
    if bond["softening"] > 0:
        words.append(f"{bond['softening'] / scale:.3g} {label} of the bond is past its strength and still carrying")
    between = table.get("delamination")
    for key in ("parted", "softening") if between else ():
        if between[key] > 0:
            words.append(f"{between[key] / scale:.3g} {label} of the {between['length'] / scale:.3g} {label} {PARTED_WORDS[key]}")
    for row in table["plies"]:
        at = row["worst"]
        where = f"{PART_WORDS[at['kind']]}, ply {at['ply']} at {at['angle']:g} degrees, {at['r'] / scale:.3g} {label} from the middle"
        through = "" if row["crack"] in BENDS else f" ({row['through']} of them through)"  # a ply's shear yields, it has no crack through (ADR-0203)
        words.append(f"{row['elements']} of the {table['elements']} elements of ply are {CRACK_WORDS[row['crack']]}{through}, the worst in {where}")
    return words or ["nothing had failed yet: the slice came apart within one step of the load"]


def mesh_study(repair: Repair, meshes: int, *, element_size_m: float | None = None, fine_m: float | None = None,
               units: str = "SI", **options) -> list[PliesAnswer]:
    """The same repair run on `meshes` meshes, each with elements `MESH_STEP` of the one before; `options` are `run_lower`'s."""
    answers = []
    size = element_size_m
    for _ in range(max(meshes, 1)):
        answer = run_lower(repair, element_size_m=size, fine_m=fine_m, units=units, **options)
        answers.append(answer)
        size = MESH_STEP * answer.built.element_size_m
    return answers


def unrepaired_report(panel: PliesAnswer, answer: PliesAnswer, units: str) -> dict:
    """The panel with no repair, carried as the repair is (`run_plies` with `unrepaired`), in a unit system: the load it holds and
    the load it does not, its first softening, the load at which its fibres first break, its gauge's chord modulus, and the
    repair's load and modulus as shares of the panel's."""
    system = UNIT_SYSTEMS[units]
    force, modulus = 1 / system["N"][0], 1 / system["modulus"][0]
    fibres = next((one for one in failure_order(panel) if one["what"] in ("fibre_tension", "weft_tension")), None)
    out = {"held": panel.load * force, "not_held": None if panel.not_held is None else panel.not_held * force, "why": panel.why, "ended": panel.ended,
           "onset": {"load": panel.onset * force, "what": panel.onset_words, "known": panel.onset_event not in BREAK_EVENTS}, "fibres_break": None if fibres is None else fibres["load"] * force,
           "share": answer.load / panel.load, "solves": panel.solves, "seconds": panel.seconds, "elements": len(panel.built.model.elements)}
    if panel.chord is not None:
        out["modulus"] = panel.chord["modulus"] * modulus
        if answer.chord is not None:
            out["modulus_share"] = answer.chord["modulus"] / panel.chord["modulus"]
    return out


STUDY_QUANTITY = "load held by the plies run"  # no formal order: the order the meshes show, held to 0.5-2, with a factor of safety of 3


def study_estimate(loads: list[float], sizes: list[float], bracket: float) -> dict | None:
    """How far the largest load held may still move with the mesh, from a study's last three meshes (coarsest first, `sizes` their
    element sizes): the grid convergence index of `hole_study.estimate` for a quantity with no formal order (ADR-0141 amendment 7). A
    break sets the load at a sharp corner, where the load closes slowly and by no order known in advance, so the order the meshes show
    is used with a factor of safety of three. The load is found only to within the gap between the load held and the load not held
    (`bracket`, a fraction of the load), so the estimate is never smaller than that gap. None for fewer than three meshes; `left` None
    where the meshes do not close one way (their steps grow, or they turn back on three meshes): the load is not known from them."""
    found = grid_estimate(loads, sizes, quantity=STUDY_QUANTITY)
    if found is None:
        return None
    left = found["left"]
    if left is not None:
        left = max(left, bracket)
    return {"left": left, "order": found.get("order"), "order_used": found.get("order_used"), "safety": found.get("safety"),
            "monotone": bool(found["monotone"]), "oscillating": bool(found.get("oscillating", False)),
            "settled": grid_settled(found) and left is not None and left < SETTLED}


def plies_report(answer: PliesAnswer, units: str, study: list[PliesAnswer] | None = None, unrepaired: PliesAnswer | None = None) -> dict:
    """The run as a table of plain values in the given unit system, for the page and the report. With `unrepaired`, the same
    panel with no repair carried alike (`unrepaired_report`)."""
    system = UNIT_SYSTEMS[units]
    length, force = 1 / system["length"][0], 1 / system["N"][0]
    built, repair = answer.built, answer.built.repair
    state, table = answer.held, failed_table(answer)
    report = {
        "units": {"system": units, "length": system["length"][1], "force": system["N"][1], "stress": system["stress"][1]},
        "model": {"elements": len(built.model.elements), "pairs": len(built.model.weight), "element_size": answer.built.element_size_m * length,
                  "fine_size": built.built.fine_m * length, "bond_length": built.built.bond_length_m * length,
                  "longest_element": longest_element(repair) * length, "solves": answer.solves + (0 if answer.beside is None else answer.beside.solves), "flipped_holds": answer.flips,
                  "seconds": answer.seconds + (0.0 if answer.beside is None else answer.beside.seconds),
                  "width": across(repair)} | ({"hold": "ends"} if built.built.hold == "ends" else {}) | gauge_words(repair, units)
                 | strip_width(repair, units) | ({"interface_length": built.built.interface_length_m * length} if built.built.interfaces else {}),
        "onset": {"load": answer.onset * force, "what": answer.onset_words, "crack": answer.onset_crack, "known": answer.onset_event not in BREAK_EVENTS,
                  "place": None if answer.onset_place is None else {**answer.onset_place, "r": answer.onset_place["r"] * length}},
        "load": {"held": state.load * force, "not_held": None if answer.not_held is None else answer.not_held * force, "spread": answer.spread,
                 "why": answer.why, "end_movement": state.end_movement_m * length, "middle_break": False, "whole_slice": answer.whole_slice or (answer.beside is not None and answer.beside.whole_slice)}
                | ({} if state.gauge_strain is None else {"gauge_strain": state.gauge_strain,
                                                           "nominal_stress": state.load / repair.thickness_m / system["stress"][0]}),
        "ended": answer.ended,
        "failed": what_failed(answer, units),
        "at_held": {"bond": {key: value * length for key, value in table["bond"].items()}, "elements": table["elements"],
                    "plies": [{**row, "worst": {**row["worst"], "r": row["worst"]["r"] * length}} for row in table["plies"]]}
                   | ({"delamination": {key: value * length for key, value in table["delamination"].items()}} if "delamination" in table else {}),
        "levels": [{"load": one.load * force, "end_movement": one.end_movement_m * length, "bond_parted": one.parted_m * length,
                    "bond_softening": one.softening_m * length, "matrix_cracked": int((one.matrix > 0).sum()),
                    "fibre_broken": int(((one.fibre_tension > 0) | (one.crack("weft_tension", built.plies.woven) > 0)).sum())} | ({} if one.gauge_strain is None else {"gauge_strain": one.gauge_strain})
                   | ({"delamination_parted": one.plies_parted_m * length, "delamination_softening": one.plies_softening_m * length}
                      if built.built.interfaces else {})
                   for one in answer.levels],
        "order": [{"what": one["what"], "load": one["load"] * force, "after": None if one["after"] is None else one["after"] * force,
                   "place": None if one["place"] is None else {**one["place"], "r": one["place"]["r"] * length}, "known": one["known"]}
                  for one in failure_order(answer)],
        "checks": {"equilibrium": answer.equilibrium_error},
        "unsettled": unsettled(answer),
    }
    if answer.beside is not None:
        whole, other = answer if answer.free is not None else answer.whole, answer.beside
        report["load"]["whole"] = {"held": whole.load * force, "not_held": None if whole.not_held is None else whole.not_held * force,
                                   "ended": whole.ended, "why": whole.why, "sets": answer.free is not None, "seconds": whole.seconds}
        off = patch_off(answer)
        report["patch_off"] = None if off is None else {**off, "load": off["load"] * force, "after": None if off["after"] is None else off["after"] * force}
        if other.onset < answer.onset and other.onset_event not in BREAK_EVENTS:  # the other slice softens first, at a load its run knows
            report["onset"]["beside"] = {"load": other.onset * force, "what": other.onset_words, "plies": "free" if answer.free is not None else "whole"}
    if answer.slip is not None:
        report["load"]["panel"] = {"load": answer.slip.load * force, "line": answer.slip.line_deg, "width": repair.panel_width_m * length}
    if answer.chord is not None:
        report["load"]["chord"] = {"from": answer.chord["from"], "to": answer.chord["to"], "modulus": answer.chord["modulus"] / system["modulus"][0],
                                   "modulus_unit": system["modulus"][1]}
    if unrepaired is not None:
        report["unrepaired"] = unrepaired_report(unrepaired, answer, units)
    if study:
        report["study"] = study_of([{"element_size": one.built.element_size_m * length, "elements": len(one.built.model.elements),
                                     "held": one.load * force, "not_held": None if one.not_held is None else one.not_held * force,
                                     "ended": one.ended, "middle_break": False, "whole_slice": one.whole_slice} for one in study])
    return report


def study_of(meshes: list[dict]) -> dict:
    """A study of the same repair on several meshes, coarsest first, each its element size, elements and loads in the report's units:
    the meshes, the spread of the load held across them and how far it may still move (`study_estimate`, from three or more).
    A run stopped before its two loads were brought near (`finished`) has not found its mesh's load, only one the mesh holds: that load is
    never compared with the others'. The spread is then across the meshes whose runs finished, None for fewer than two, and a
    study with such a run among its last three says so (`unfinished`) and estimates nothing (ADR-0141 amendment 16)."""
    done = [mesh for mesh in meshes if finished(mesh)]
    bracket = max(((mesh["not_held"] - mesh["held"]) / mesh["held"] for mesh in done if mesh.get("not_held") is not None), default=0.0)
    if len(meshes) < 3:
        estimate = None
    elif all(finished(mesh) for mesh in meshes[-3:]):
        estimate = study_estimate([float(mesh["held"]) for mesh in meshes], [float(mesh["element_size"]) for mesh in meshes], float(bracket))
    else:
        estimate = dict(UNFINISHED)
    loads = np.array([mesh["held"] for mesh in done], dtype=float)
    spread = float((loads.max() - loads.min()) / loads.mean()) if len(done) > 1 or len(done) == len(meshes) else None
    return {"meshes": meshes, "spread": spread, "estimate": estimate}


def finished(mesh: dict) -> bool:
    """Whether a study's run on one mesh brought the load it holds and the one it does not near each other, and so found its mesh's load."""
    return (mesh.get("ended") or "closed") == "closed"


# the estimate of a study one of whose last three runs was stopped: nothing is known of how far the load may still move
UNFINISHED = {"left": None, "order": None, "order_used": None, "safety": None, "monotone": False, "oscillating": False, "settled": False, "unfinished": True}


def with_earlier(report: dict, earlier: list[dict]) -> dict:
    """The report of a run made as the last of a study (ADR-0141 amendment 7): `earlier` are the same repair's runs on the coarser
    meshes, coarsest first, each its report's `units`, `model`, `load` and `ended` as that run wrote them, in the same units. The study joins them to this
    run; the report is otherwise this run's own."""
    if any((one.get("units") or {}).get("system") != report["units"]["system"] for one in earlier):
        raise RepairError("The runs on the coarser meshes were reported in other units than this one")
    mine = {"element_size": report["model"]["element_size"], "elements": report["model"]["elements"], "held": report["load"]["held"],
            "not_held": report["load"]["not_held"], "ended": report.get("ended", "closed"), "middle_break": bool(report["load"].get("middle_break"))}
    if any(("whole" in one["load"]) != ("whole" in report["load"]) for one in earlier):  # one gives the lower of two loads, one does not
        raise RepairError(CARRIED_ANOTHER_WAY)
    theirs = [{"element_size": one["model"]["element_size"], "elements": one["model"]["elements"], "held": one["load"]["held"],
               "not_held": one["load"].get("not_held"), "ended": one.get("ended", "closed"), "middle_break": bool(one["load"].get("middle_break"))} for one in earlier]
    if any(mesh["element_size"] <= mine["element_size"] for mesh in theirs):
        raise RepairError("The runs a study joins must be on coarser meshes than this one")
    return {**report, "study": study_of([*theirs, mine])}


CARRIED_ANOTHER_WAY = ("The runs on the coarser meshes were made before a repair whose patch's plies may part was given the lower of two loads, so "
                       "their loads cannot be set beside this one's: carry the repair again on its own mesh first")
ENDED_WORDS = {"levels": "the run's limit of loads tried came before the two were brought nearer",
               "time": "the run's time came before the two were brought nearer"}


def headline(report: dict) -> str:
    """The run in one line, in the report's units: the load held and the load not held to four figures, so the two can be
    told apart, and never as the repair's strength. With the panel without its repair, the share of its load the repair
    carries follows, and where the bond parts first, the load at which the patch starts to come off (`patch_off_words`), and what
    keeps the loads from being settled values (`unsettled_words`). A load that may read high because the repair breaks over the
    middle of the hole says so next (`middle_break_words`), and the share of the panel's load with it."""
    off, loose, middle = patch_off_words(report), unsettled_words(report), middle_break_words(report)
    line = _headline(report)
    found = report.get("unsettled") or {}
    if found.get("break_set") or found.get("crack_strength_share", 1.0) < 1:  # what this mesh gives, never the answer (ADR-0141 am. 6, 10)
        line = line.replace("The slice carries", "This mesh gives", 1)
    ends = range_words(report)  # the low and the high load, where a value nobody measured states them (amendment 14)
    said = "" if decides(report) and report["range"]["middle_break"] else middle  # the range then says it of every load, this one's too
    line += "".join(f" {words}" for words in (said, whole_words(report), off, loose) if words)
    if decides(report):  # the load to go by comes first, and the stated run's after it as what it is
        line = f"{ends} With its values as stated: {line[0].lower()}{line[1:]}"
    else:
        line += f" {ends}" if ends else ""
    panel = report.get("unrepaired")
    if panel is None:
        return line
    u = report["units"]
    held = (f"at least {panel['held']:.4g} {u['force']}" if panel["not_held"] is None or panel["why"] == "solves"
            else f"{panel['held']:.4g} {u['force']} and not {panel['not_held']:.4g}")
    of = " with its values as stated" if report.get("range") else ""
    return f"{line} The same panel without its repair carries {held} in this model; the repair{of} carries {panel['share']:.1%} of it{', a share as high as that load may be' if middle else ''}."



def whole_words(report: dict) -> str:
    """Where the patch's plies may part, which of the two loads this is (`run_lower`, ADR-0200 amendment 2); empty otherwise."""
    u, whole = report["units"], report["load"].get("whole")
    if whole is None:
        return ""
    if whole["sets"]:
        return ("It was carried with the patch's plies whole and with them free to part, and this is the load with them whole: free to part they "
                "hold it too, and any more they would hold rests on the strengths stated between the plies, so it is not given.")
    least = "at least " if whole["not_held"] is None or whole["why"] == "solves" else ""
    carries = f"With the patch's plies whole it carries {least}{whole['held']:.4g} {u['force']}"
    if report["load"]["not_held"] is None or report["load"]["why"] == "solves":  # the second run stopped short of a load it does not hold
        return (f"{carries}. With them free to part the run stopped at the load given, before it found whether they hold that load too, "
                "so the lower of the two may be higher than the load given.")
    return f"{carries}; the lower load, with them free to part, is given."


def patch_off_words(report: dict) -> str:
    """When the bond first parts before the largest load held, the patch starts to come off there: that load, between the two
    loads held it was found between, and how much of the bond has parted at the largest load held; where all of it has, the load
    held is what the panel carries at its cut with the patch off, not the repair's. Empty when the bond never parts first. Where the
    repair was carried twice it is the lower of the two runs' loads (`patch_off`), and the words say which run's."""
    u, model = report["units"], report.get("model", {})
    twice = "patch_off" in report
    parts = report["patch_off"] if twice else next((one for one in report.get("order", []) if one["what"] == "bond_parts"), None)
    if parts is None or not report.get("levels") or model.get("bond_length") is None:
        return ""
    when = (f"at {parts['load']:.4g} {u['force']}" if parts["after"] is None
            else f"between {parts['after']:.4g} and {parts['load']:.4g} {u['force']}")
    parted, length = report["levels"][-1]["bond_parted"], model["bond_length"]
    first = "where the bond first parts" + (f" with the patch's plies {PLIES_WORDS[parts['plies']]}" if twice else "")
    held = "the largest load held" + (" in the run that sets it" if twice and not parts["sets"] else "")
    if parted >= length * (1 - 1e-9):
        return (f"The patch starts to come off {when}, {first}; at {held} all of its bond has parted, "
                f"so that load is what the panel carries at its cut with the patch off, not the repair's.")
    much = "none" if twice and not parted else f"{parted:.3g} {u['length']}"
    return f"The patch starts to come off {when}, {first}; at {held} {much} of its {length:.3g} {u['length']} of bond has parted."


PLIES_WORDS = {"whole": "whole", "free": "free to part"}  # which of a repair's two runs (`run_lower`) a load is of


def estimate_words(found: dict | None) -> str:
    """The study's estimate in words, after its spread (ADR-0141 amendment 7): how much of the load may still move with the mesh, or
    that the meshes do not say."""
    if found is None:
        return ""
    if found.get("unfinished"):
        return "; a mesh's run did not finish, so its load is not known, nor how far the load may still move"
    if found["left"] is None:
        return "; the meshes do not close one way, so how far the load may still move is not known from them"
    return f"; about {found['left']:.1%} of the load may still move with the mesh"


def study_words(study: dict) -> str:
    """A study in words, beside the load held: the spread across the meshes whose runs finished, and its estimate (`estimate_words`)."""
    many, done = len(study["meshes"]), sum(finished(mesh) for mesh in study["meshes"])
    across = f"{many} meshes" if done == many else f"the {done} of {many} meshes whose runs finished"
    spread = f"{study['spread']:.1%} across {across}" if study["spread"] is not None else f"{done} of {many} meshes' runs finished"
    left = estimate_words(study.get("estimate"))
    return spread + (left if left or done == many else "; a mesh's run did not finish, so its load is not known")


def slip_words(report: dict) -> str:
    """Why no more than the load held is given where the whole panel, not the slice, sets it (ADR-0141 amendment 13)."""
    u, panel = report["units"], report["load"]["panel"]
    return (f"the whole panel, {panel['width']:.4g} {u['length']} wide with its hole, holds no more than {panel['load']:.4g}: its plies would part along a "
            f"line at {panel['line']:.0f} degrees to the load, through the hole from side to side. That limit is worked by hand from the plies' "
            f"strengths, and the panel may hold less")


def _headline(report: dict) -> str:
    u, load = report["units"], report["load"]
    study = report.get("study")
    spread = f" ({study_words(study)})" if study else ""
    first = (f"the first softening is at {report['onset']['load']:.4g} {u['force']} ({report['onset']['what']})" if report["onset"].get("known", True)
             else f"the first softening is {report['onset']['what']}, and {BREAK_BEGINS_WORDS}")
    other = report["onset"].get("beside")
    if other:
        first += f"; with the patch's plies {PLIES_WORDS[other['plies']]} it is at {other['load']:.4g} {u['force']} ({other['what']})"
    if load["not_held"] is None:
        return (f"The slice carries at least {load['held']:.4g} {u['force']} in this model{spread}: the run's time came before a load it "
                f"cannot hold was found; {first}.")
    if load["why"] == "solves":  # the hold was cut off with its damage still growing: no load it cannot hold was found (ADR-0200)
        return (f"The slice carries at least {load['held']:.4g} {u['force']} in this model{spread}: at {load['not_held']:.4g} its damage was "
                f"still growing when the hold's turns ran out; {first}.")
    why = ENDED_WORDS.get(report.get("ended", "closed"))
    if load["why"] == PANEL_SLIPS:
        return f"The slice carries {load['held']:.4g} {u['force']} in this model{spread}; {slip_words(report)}. In the slice, {first}."
    return (f"The slice carries {load['held']:.4g} {u['force']} in this model and not {load['not_held']:.4g}{spread}"
            + (f": {why}" if why else "") + f"; {first}.")


def _write(path: FilePath, data: dict) -> None:
    """A status file written whole: beside its place first, then moved there, so a reader never finds half of one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps(data), encoding="utf-8")
    partial.replace(path)


def main(argv: list[str] | None = None) -> int:
    """`python -m anisotropy_fea.repair_plies <repair.toml> [--out DIR] [--size mm] [--fine mm] [--meshes N] [--finer N] [--earlier FILE]
    [--seconds S] [--most N] [--result FILE --progress FILE]`: carry the repair until its plies and its bond cannot hold the
    load and print the answer in the file's units; with --out, keep repair-plies.json there, the report with the run in one
    line as its `headline`. Ends with status 2 and "refused: ..." when the repair cannot be read, modelled or carried.

    --finer N runs a mesh N steps finer than the run's own (each step `MESH_STEP` of the one before), --seconds gives each
    run a time and --most a limit on its elements. With --result and --progress the run is a job (ADR-0141 amendment 1): its
    stage is written as it goes and its outcome at the end, done, refused or stopped, as a wing's check writes them."""
    import argparse

    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.repair_plies",
                                     description="Carry a stepped patch repair until its plies and its bond cannot hold the load (ADR-0141).")
    parser.add_argument("repair", type=FilePath, help="the repair, a TOML file (engine/examples/example-patch-repair.toml) or the same table as .json")
    parser.add_argument("--out", type=FilePath, help="folder for repair-plies.json")
    parser.add_argument("--size", type=float, help="the longest element along the slice, mm (cut down to what lets every crack soften)")
    parser.add_argument("--fine", type=float, help="the element length beside every edge, mm")
    parser.add_argument("--meshes", type=int, default=1, help="run the repair on this many meshes, each finer, and report the spread (default 1)")
    parser.add_argument("--finer", type=int, default=0, help="run a mesh this many steps finer than the run's own (default 0)")
    parser.add_argument("--seconds", type=float, help="the time each run is given; a run not ended by then answers with what it found")
    parser.add_argument("--most", type=int, nargs="?", const=MOST_ELEMENTS, help=f"refuse a slice of more elements than this ({MOST_ELEMENTS:,} when no number is given)")
    parser.add_argument("--unrepaired", action="store_true",
                        help="carry the same panel without its repair too, first, and give the repair's load as a share of it; the two share --seconds")
    parser.add_argument("--earlier", type=FilePath, help="the same repair's runs on coarser meshes, coarsest first (a JSON list of their "
                        "reports' units system, model and load): this run is the last of their study, and says how far its load may still move")
    parser.add_argument("--result", type=FilePath, help="a job's outcome, written at the end")
    parser.add_argument("--progress", type=FilePath, help="a job's stage, rewritten at every step")
    args = parser.parse_args(argv)
    job = args.result is not None
    stages = list(STAGES)
    beside: Beside | None = None  # the runs at the low and the high a repair states (amendment 14)
    done: list[str] = []
    current: list[str | None] = [None]

    def stage(name: str | None) -> None:
        if current[0] is not None and current[0] not in done:
            done.append(current[0])
        current[0] = name
        if args.progress is not None:
            _write(args.progress, {"stage": name, "done": list(done), "stages": list(stages), "outputs": {}, "coupon": None, "attempt": None})

    def end(status: str, message: str, outputs: dict | None = None) -> int:
        stage(None)
        if job:
            _write(args.result, {"status": status, "message": message, "result": message if status == "done" else None, "coupon": None,
                                 "attempt": None, "outputs": outputs or {}, "documents": None})
            print(f"{status}: {message}", flush=True)
        return 0 if status == "done" else REFUSED

    stage(None)
    try:
        case = read_repair_file(args.repair)
        repair, load = repair_from_dict(case)
        if load is not None and load < 0:  # the run raises a pull, whose load is not a pushed repair's answer (ADR-0141 amendment 11)
            raise BondRunError(PUSHED_REFUSED)
        units = case["units"]
        fine = None if args.fine is None else args.fine * MM
        size = None if args.size is None else args.size * MM
        if args.finer > 0:
            size = MESH_STEP ** args.finer * min(SHORTEN * longest_element(repair), size or float("inf"))
        options = {"units": units, "seconds": args.seconds, "most_elements": args.most, "on_stage": stage}
        until = None if args.seconds is None else time.time() + args.seconds
        carried_too = bool(case.get("range")) and args.meshes == 1 and args.finer == 0  # a finer mesh is of the repair as stated
        if carried_too:
            stages.append(ENDS_STAGE)
        panel, not_carried = None, None
        if args.unrepaired:  # first, and quickly: the repair's run then has what is left of the time
            started = time.perf_counter()
            try:
                panel = run_plies(repair, element_size_m=size, fine_m=fine, unrepaired=True, **options)
            except BondRunError as error:  # the repair is still carried: the report says why the panel without it was not
                not_carried = (str(error).splitlines() or [type(error).__name__])[0]
            if args.seconds is not None:
                options["seconds"] = max(args.seconds - (time.perf_counter() - started), 1.0)
        if carried_too:  # on elements no longer than the stated repair's, so no load moves because its mesh was coarser
            stated_size = min(SHORTEN * longest_element(repair), size or float("inf"))
            beside = Beside(case, until, {"units": units, "element_size_m": stated_size, "fine_m": fine, "most_elements": args.most})
            beside.start()
        study = mesh_study(repair, args.meshes, element_size_m=size, fine_m=fine, **options) if args.meshes > 1 else None
        answer = study[-1] if study else run_lower(repair, element_size_m=size, fine_m=fine, **options)
        report = plies_report(answer, units, study, panel)
        if beside is not None:
            stage(ENDS_STAGE)
            report["range"] = range_of(case, run_words(answer, units), beside.finish())
        elif case.get("range"):
            report["range"] = range_of(case, {}, [])
        elif published := from_library(case):  # worked with typical values, and no range of them stated (ADR-0240)
            report["typical"] = [item["name"] for item in published if item["of"] == "the adhesive"]
        if not_carried is not None:
            report["unrepaired_not_carried"] = not_carried
        if args.earlier is not None:
            report = with_earlier(report, json.loads(args.earlier.read_text(encoding="utf-8")))
    except (BondRunError, BondError, RepairError, ShapeError, OSError) as error:
        words = (str(error).splitlines() or [type(error).__name__])[0]
        print(f"refused: {words}")
        return end("refused", words)
    except Exception as error:  # a fault of ours or the machine's: a job ends with the cause in its log and row, a command as it would
        if not job:
            raise
        return end("stopped", f"The repair could not be carried: {(str(error).splitlines() or [type(error).__name__])[0]}")
    finally:
        if beside is not None:  # a repair refused as stated leaves none of its other runs going
            beside.stop()
    u, model, load = report["units"], report["model"], report["load"]
    print(case.get("title") or args.repair.stem)
    print(f"{model['elements']} elements {model['fine_size']:.3g} to {model['element_size']:.3g} {u['length']} long (a crack softens in an element "
          f"up to {model['longest_element']:.3g} {u['length']}), {model['pairs']} pairs along {model['bond_length']:.4g} {u['length']} of bond; "
          f"{model['solves']} solves, {model['seconds']:.1f} s")
    print(headline(report))
    print(f"What had failed at {load['held']:.4g} {u['force']}:")
    for line in report["failed"]:
        print(f"  {line}")
    if report.get("study"):
        print("The same repair on each mesh, the answer above on the last:")
        for mesh in report["study"]["meshes"]:
            not_held = "no load found" if mesh["not_held"] is None else f"{mesh['not_held']:.4g}"
            print(f"  {mesh['elements']:6d} elements, {mesh['element_size']:.3g} {u['length']}: carries {mesh['held']:.4g}, not {not_held}")
    print(f"Check: the plies' forces add up to the load within {report['checks']['equilibrium']:.1e} of it.")
    outputs = {}
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / REPORT).write_text(json.dumps({**report, "headline": headline(report)}, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {args.out / REPORT}")
        outputs = {OUTPUT_KEY: str((args.out / REPORT).resolve())}
    return end("done", headline(report), outputs)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
