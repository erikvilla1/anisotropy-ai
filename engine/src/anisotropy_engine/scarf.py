"""A flush scarf repair, or a scarf joint, stated by the engineer and worked by hand (ADR-0243): the load it carries, what fails first, and
the scarf length a load needs. The bond is the lap along a taper of `repair/taper_lap.py`.

    units = "mm-MPa"                 # or "SI", "US", "psi": the systems of units.py
    [laminate]    modulus, thickness                      # the part, as one modulus along the load, or as plies:
                  layup (bottom ply first), ply_thickness, E1, E2, G12, nu12, and optional: F1t, F1c, F2t, F2c, F6, alpha1, alpha2
                  library, dataset                        # a ply from the library in place of the typed one
                  optional: tension_strength, compression_strength (along the load, for one modulus), thermal_expansion (along the load), name
    [patch]       the same; left out, it is the plies or the plate removed, put back as they were. `thickness` is the depth where not stated
                  as_laminate = true: what was removed, but for the values stated here (`patch_row`)
    both          the values, by key, that were said of the two sides together: kept for `scarf_description.py`, and nothing here reads them
    [scarf]       one of slope (20 for 20 to 1), angle (degrees), length, length_per_ply; left out, a load is needed and the length is found
                  optional: depth or plies_removed, from the top face; the whole thickness where neither is stated
    [damage]      length                                  # the flat bottom of a part-depth scarf, along the load: needed for one
    [adhesive]    shear_modulus, thickness, and optional: shear_strength, plastic_strain (past the elastic strain), name
    [temperature] change, or cure and service             # what the bond has cooled by, stated below zero, or the two temperatures
    [applied]     load (per unit width) or stress (over the laminate's whole thickness); pushed below zero
                  direction: tension (when not stated) or compression, where no load is
    [safety]      factor (optional)                      # the factor of safety asked for, on the load alone: 1.5 is one and a half times the load; 1 when not stated
    [check]       criterion: max_stress (when not stated), tsai_hill or tsai_wu with its f12_star

The repair is cut along the load. Its patch, the outer adherend, has its feather edge at x = 0 on the top face, and grows down the slope as the
laminate thins, to x = the scarf's length. A scarf through the whole thickness is one joint: at its end the patch carries everything, and
the other side of the damage is its mirror image. One of part of the thickness goes on along the pocket's floor to the damage's middle, the
laminate left under it still carrying its share.

Plies. The slope ends one ply after another, so the lap has a stretch between any two ends, the laminate's and the patch's. The plies at a
section stretch and contract together: with a the inverse of the section's A matrix, their strains are (a11, a21, a61) N, and each stack's
stiffness is its own share of 1 / a11. Beside a side stated as one modulus, whose contraction is not known, a stack keeps its whole
layup's strains. A ply is checked by the strain the lap gives its own adherend there, in the section's proportions, so a ply is held to its
strength where it lies, at its own feather edge too, and not as if its stack stood alone.

Failing. Three things are followed as the load grows: the adhesive to its whole shear strain, or to its elastic limit where no plastic strain
is stated; the laminate and the patch to their strength along the load, or to the first ply at its strength. The least load is the
repair's. Beside a first ply that cracks along its fibres stands the load that brings a ply to its strength along the fibres, nearer to
where a test breaks. Past the bond's elastic limit an adherend's strain is the one the yielded bond leaves it.

Temperature. Each side has one free strain, its whole stack's or the one stated. The laminate's is that of what was removed, so a patch that
puts the same plies back has none against it, at any depth. Each ply's own stress from the cure is left out.

The needed length is the shortest that carries the load, searched up from the length its bond would need if it were strained to its
strength everywhere, since with unlike adherends or a temperature change the load does not grow evenly with the length.

Factor of safety. It is on the load alone, by the bonded joint's rule (`joint.factored`): what the repair carries is divided by it, and a needed
length is the one that carries the load times it. No stress, strain or temperature change is multiplied, and what the repair carries, what
fails first and the bond along the scarf at the load stated are given without it.

Not covered, and named in the answer: the pull across the bond, whose average (P / t) sin^2 is given; bending of a part-depth repair;
cover plies; moisture; fatigue; plies that part; a round scarf in a wide panel, where load goes round the patch; buckling where it is pushed.
"""

import copy
import math
from functools import cached_property

import numpy as np

from .failure import check_criterion, scaled_strength_ratios
from .joint import JOINT_CRITERIA, MAX_EXPANSION, MAX_PLASTIC_STRAIN, PLY_ELASTIC, PLY_STRENGTHS, PLY_TOLERANCE, SAFETY_KEYS, MissingValues, _factor, _layup, _name, _number, _table, _tidy, factored
from .lamina import Lamina, ThermalExpansion
from .lamina import Strengths as PlyStrengths
from .laminate import Ply, abd_matrices
from .library import library_material
from .repair.step_lap import Adhesive
from .repair.taper_lap import State, Stretch, TaperLap, first_largest
from .rotation import stress_transformation, transformed_reduced_stiffness
from .thermal import thermal_resultants
from .units import UNIT_SYSTEMS

TOP_KEYS = {"units", "both", "laminate", "patch", "scarf", "damage", "adhesive", "temperature", "applied", "check", "safety"}
PLATE_KEYS = {"modulus": "modulus", "thickness": "length", "tension_strength": "stress", "compression_strength": "stress"}
PLY_EXPANSION = {"alpha1": "alpha", "alpha2": "alpha"}
PLY_TABLE = {"layup": None, "ply_thickness": "length", **PLY_ELASTIC, **PLY_STRENGTHS, **PLY_EXPANSION, "library": None, "dataset": None}
SIDE_KEYS = {**PLATE_KEYS, **PLY_TABLE, "thermal_expansion": "alpha", "name": None}
PLATE_ONLY = ("modulus", "tension_strength", "compression_strength")
STIFFNESS = {"modulus", "layup", "library", *PLY_ELASTIC}  # another of these is another material, whose expansion is its own
STRENGTHS = {"tension_strength", "compression_strength", *PLY_STRENGTHS}
UNSTATED = {"name", "thickness", "as_laminate"}  # a patch with no more than these is what was removed
WHOLE = ("layup", "thickness")  # said of both sides, these are the whole laminate's, and a cut takes what it takes of them
SLOPES = {"slope": None, "angle": None, "length": "length", "length_per_ply": "length"}
SCARF_KEYS = {**SLOPES, "depth": "length", "plies_removed": None}
ADHESIVE_KEYS = {"shear_modulus": "stress", "thickness": "length", "shear_strength": "stress", "plastic_strain": None, "name": None}
DIRECTIONS = {"tension": 1.0, "compression": -1.0}
STEEPEST = 1.0  # the shortest scarf looked at, its length over its depth
LONGEST = 1000.0  # and the longest
STEP = 1.2  # each length tried over the one before it
CLOSE = 1e-6  # how closely a needed length is closed in on
POINTS = 100  # the parts the curves along the lap are given in
ELASTIC_WORDS = {"E1": "modulus along the fibres", "E2": "modulus across the fibres", "G12": "in-plane shear modulus", "nu12": "Poisson's ratio"}
SIDE_WORDS = {"laminate": "the laminate", "patch": "the patch"}
NO_FACTOR = "a factor of safety: none is applied to the load or to the length"
ABOVE_TESTS = ("the load against more than two published scarf repairs of one report, both hot and wet: the load worked was above the tested load every time, so it is an "
               "upper estimate, a length worked from it can be too short, and what fails first was not what this method names")
KEY_WORDS = {"nu12": "Poisson's ratio", "E1": "modulus along the fibres", "E2": "modulus across the fibres", "G12": "shear modulus", "F1t": "strength along the fibres in tension",
             "F1c": "strength along the fibres in compression", "F2t": "strength across the fibres in tension", "F2c": "strength across the fibres in compression", "F6": "shear strength",
             "alpha1": "expansion along the fibres", "alpha2": "expansion across the fibres", "library": "library material"}


def over(held: dict, row: dict) -> dict:
    """A side's values with new ones over them, each taking off what it stands in place of: plies one modulus, or the other way; a library ply the
    typed one, or the other way; a layup the thickness; and what the old material or layup expanded by."""
    plied, plate = set(PLY_TABLE) & set(row), set(PLATE_ONLY) & set(row)
    typed = {key for key in PLY_TABLE if key not in ("layup", "ply_thickness", "library", "dataset")}
    gone: set[str] = set()
    if plied:
        gone |= {*PLATE_ONLY, *(["thickness"] if {"layup", "ply_thickness"} & plied else [])}
    elif plate:
        gone |= set(PLY_TABLE)
    if "library" in row:
        gone |= {*typed, "dataset", "ply_thickness"}
    elif typed & set(row) and "library" in held:
        gone |= {"library", "dataset"}
    was_plied, was_plate = bool(set(PLY_TABLE) & set(held)), bool(set(PLATE_ONLY) & set(held))
    if plied and was_plate or plate and was_plied or {"library", *PLY_EXPANSION} & set(row) or was_plied and "layup" in row and row["layup"] != held.get("layup"):
        gone.add("thermal_expansion")
    if "thermal_expansion" in row:
        gone |= set(PLY_EXPANSION)
    return {key: value for key, value in held.items() if key not in gone} | row


def patch_row(data: dict) -> dict:
    """The patch's values as they are worked: those its table states, and for one marked `as_laminate`, the laminate's under them, but for its
    name and thickness, and for an expansion of the whole where the patch is stiffer or softer than what that was stated for."""
    own = data.get("patch") if isinstance(data.get("patch"), dict) else {}
    if not own.get("as_laminate"):
        return own
    own = {key: value for key, value in own.items() if key != "as_laminate"}
    parent = data.get("laminate") if isinstance(data.get("laminate"), dict) else {}
    off = {"name", "thickness", *(["thermal_expansion"] if STIFFNESS & set(own) else [])}
    return over({key: value for key, value in parent.items() if key not in off}, own) if set(own) - UNSTATED else own


class _Side:
    """The laminate or the patch in SI: `angles` and its ply where it is stated as plies, else its modulus; its thickness; what it takes."""

    def __init__(self, stated: dict, side: str, system: dict, thickness_m: float | None = None):
        words = SIDE_WORDS[side].capitalize()
        row = _table(stated, words, set(SIDE_KEYS), set())
        si = lambda key, positive=True: _number(row[key], f"{words}'s {key}", positive) * system[SIDE_KEYS[key]][0]  # noqa: E731
        for key in ("thermal_expansion", *PLY_EXPANSION):
            if key in row and abs(si(key, False)) > MAX_EXPANSION:
                raise ValueError(f"{words}'s {key} is a strain per degree, such as 5e-6, got {row[key]:g}")
        if "thermal_expansion" in row and set(PLY_EXPANSION) & set(row):
            raise ValueError(f"{words}'s expansion is stated along the load, or as its ply's two, not both")
        self.name = _name(row.get("name"), words)
        self.angles = self.lamina = self.ply_m = self.modulus = None
        self.strengths: dict[float, float] = {}
        self.expansion = si("thermal_expansion", False) if "thermal_expansion" in row else None
        plied, plate = set(PLY_TABLE) & set(row), {"modulus", "tension_strength", "compression_strength"} & set(row)
        if plied and plate:
            raise ValueError(f"{words} is stated as plies or by one modulus and strength along the load, not both: it has {', '.join(sorted(plate | plied))}")
        if not plied:
            self.modulus, self.thickness_m = si("modulus"), si("thickness") if "thickness" in row else thickness_m
            self.strengths = {way: si(key) for way, key in ((1.0, "tension_strength"), (-1.0, "compression_strength")) if key in row}
            return
        self.angles = tuple(_layup(row["layup"], f"{words}'s layup"))
        if "library" in row:
            typed = sorted({*PLY_ELASTIC, *PLY_STRENGTHS, *PLY_EXPANSION} & set(row))
            if typed:
                raise ValueError(f"{words}'s ply is a library material or typed, not both: it names one and states {', '.join(typed)}")
            record = library_material(row["library"], row.get("dataset"))
            self.name, self.lamina, self.ply_m = self.name or record.name, record.lamina, record.ply_thickness_m
        else:
            whole = lambda keys: all(key in row for key in keys)  # noqa: E731
            self.lamina = Lamina(**{key: si(key) for key in PLY_ELASTIC if key != "nu12"}, nu12=_number(row["nu12"], f"{words}'s nu12", positive=False),
                                 strengths=PlyStrengths(**{key: si(key) for key in PLY_STRENGTHS}) if whole(PLY_STRENGTHS) else None,
                                 thermal_expansion=ThermalExpansion(**{key: si(key, False) for key in PLY_EXPANSION}) if whole(PLY_EXPANSION) else None)
        if "ply_thickness" in row:
            self.ply_m = si("ply_thickness")
        if self.ply_m is None:
            raise MissingValues(f"{words}'s ply has no thickness", [f"{SIDE_WORDS[side]}'s ply thickness"])
        self.thickness_m = len(self.angles) * self.ply_m
        if "thickness" in row and abs(si("thickness") / self.thickness_m - 1) > PLY_TOLERANCE:
            raise ValueError(f"{words} is stated {row['thickness']:g} thick, and its {len(self.angles)} plies make {self.thickness_m / system['length'][0]:.6g}: state one of them")

    @property
    def plied(self) -> bool:
        return self.angles is not None

    @property
    def held(self) -> bool:
        """Whether a strength is stated for it, along the load or its plies'."""
        return bool(self.strengths) if not self.plied else self.lamina.strengths is not None

    def stack(self, low: float, high: float) -> list[Ply]:
        """The plies between two heights over its bottom face, one cut by a height as thick as what is left of it."""
        out = []
        for k, angle in enumerate(self.angles):
            thickness = min(high, (k + 1) * self.ply_m) - max(low, k * self.ply_m)
            if thickness > 1e-9 * self.ply_m:
                out.append(Ply(material=self.lamina, angle_deg=angle, thickness_m=thickness))
        return out

    def matrix(self, low: float, high: float) -> np.ndarray:
        plies = self.stack(low, high)
        return np.asarray(abd_matrices(plies)[0], dtype=float) if plies else np.zeros((3, 3))

    def removed(self, depth_m: float) -> "_Side":
        """What a scarf of a depth takes out of it, from its top face: a patch that puts it back."""
        out = copy.copy(self)
        out.thickness_m = depth_m
        if self.plied:
            out.angles = self.angles[len(self.angles) - round(depth_m / self.ply_m):]
        return out

    def top(self, count: int) -> "_Side":
        """Its topmost plies, a number of them."""
        out = copy.copy(self)
        out.angles, out.thickness_m = self.angles[len(self.angles) - count:], count * self.ply_m
        return out

    def free_strain(self) -> float | None:
        """Its strain along the load for one degree warmer, held flat and free of load; None where its expansion is not stated."""
        if self.expansion is not None or not self.plied or self.lamina.thermal_expansion is None:
            return self.expansion
        return float(np.linalg.solve(self.matrix(0.0, self.thickness_m), thermal_resultants(self.stack(0.0, self.thickness_m), 1.0)[0])[0])

    def like(self, other: "_Side") -> bool:
        """Whether the two are the same material laid the same way."""
        if self.plied != other.plied or not math.isclose(self.thickness_m, other.thickness_m, rel_tol=1e-9):
            return False
        same = self.angles == other.angles and self.lamina == other.lamina if self.plied else self.modulus == other.modulus
        return same and self.expansion == other.expansion


def scarf_missing(data: dict) -> list[str]:
    """What a scarf's table lacks before anything can be worked, each in an engineer's words."""
    out = []
    table = lambda name: data.get(name) if isinstance(data.get(name), dict) else {}  # noqa: E731
    for side in ("laminate", "patch"):
        row = table(side) if side == "laminate" else patch_row(data)
        if side == "patch" and set(row) <= UNSTATED:
            continue  # what was removed, put back
        if not set(PLY_TABLE) & set(row):
            if "modulus" not in row:
                out.append(f"{SIDE_WORDS[side]}'s modulus along the load, or its layup and ply")
            if side == "laminate" and "thickness" not in row:
                out.append("the laminate's thickness")
            continue
        if "layup" not in row:
            out.append(f"{SIDE_WORDS[side]}'s layup")
        if "library" not in row:
            out += [f"{SIDE_WORDS[side]}'s ply {words}" for key, words in ELASTIC_WORDS.items() if key not in row]
            if "ply_thickness" not in row:
                out.append(f"{SIDE_WORDS[side]}'s ply thickness")
    glue, applied = table("adhesive"), table("applied")
    out += [f"the adhesive's {words}" for key, words in (("shear_modulus", "shear modulus"), ("thickness", "thickness")) if key not in glue]
    loaded = {"load", "stress"} & set(applied)
    if not set(SLOPES) & set(table("scarf")) and not (loaded and "shear_strength" in glue):
        out.append("the scarf's slope, angle or length" + ("" if loaded else ", or the load it must carry") +
                   ("" if "shear_strength" in glue else "; to find the length instead, the adhesive's shear strength" + ("" if loaded else " too")))
    elif "shear_strength" not in glue and not loaded:
        out.append("the adhesive's shear strength, for the load the repair carries, or a load, for the shear stress it causes")
    return out


class Scarf:
    """A scarf repair or joint read from its table, in SI. A ValueError says what is wrong with it; `MissingValues` what it lacks."""

    def __init__(self, data: dict):
        _table(data, "The scarf", TOP_KEYS, {"units"})
        if data["units"] not in UNIT_SYSTEMS:
            raise ValueError(f"The units are one of {', '.join(UNIT_SYSTEMS)}, got {data['units']!r}")
        row = lambda key, words, keys: _table(data.get(key) or {}, words, set(keys), set())  # noqa: E731
        geometry = row("scarf", "The scarf", SCARF_KEYS)
        glue = row("adhesive", "The adhesive", ADHESIVE_KEYS)
        applied = row("applied", "The load", ("load", "stress", "direction"))
        damage = row("damage", "The damage", ("length",))
        warmth = row("temperature", "The temperature", ("change", "cure", "service"))
        check = row("check", "The plies' check", ("criterion", "f12_star"))
        missing = scarf_missing(data)
        if missing:
            raise MissingValues(f"The scarf is missing: {'; '.join(missing)}", missing)
        self.factor = _factor(row("safety", "The factor of safety", SAFETY_KEYS).get("factor", 1.0))
        self.units = data["units"]
        self.system = system = UNIT_SYSTEMS[self.units]
        si = lambda value, kind, words, positive=True: _number(value, words, positive) * system[kind][0]  # noqa: E731

        self.laminate = _Side(data["laminate"], "laminate", system)
        self.depth_m = self._depth(geometry, si)
        self.full = math.isclose(self.depth_m, self.laminate.thickness_m, rel_tol=1e-9)
        out = self.laminate.removed(self.depth_m)
        own = dict(data.get("patch") or {})
        both = data.get("both") or []
        if not isinstance(both, list) or not all(isinstance(key, str) for key in both):
            raise ValueError(f"What is said of both sides is a list of the keys, got {both!r}")
        if not self.full and "thickness" in both:
            own.pop("thickness", None)
        self.patch_stated, self.patch_of_both = not set(own) <= UNSTATED, False
        follows = own.get("as_laminate", False)
        if not isinstance(follows, bool):
            raise ValueError(f"The patch's as_laminate is true or false, got {follows!r}")
        self.patch_own = [key for key in own if key not in ("name", "as_laminate")] if follows and self.patch_stated else []
        if self.patch_own:
            self.patch = self._as_laminate(_Side(patch_row(data | {"patch": own}), "patch", system, self.depth_m), "thickness" in own)
        elif self.patch_stated:
            self.patch = _Side(own, "patch", system, self.depth_m)
            if "layup" in both and self.patch.plied:
                self.patch_of_both = not self.full
                self.patch = self._as_laminate(self.patch, False)
        else:
            self.patch = copy.copy(out)
            self.patch.name = _name(own.get("name"), "The patch")
            if "thickness" in own:
                if self.laminate.plied:
                    raise ValueError("A patch of plies has the thickness of its layup: state the patch's layup")
                self.patch.thickness_m = si(own["thickness"], "length", "The patch's thickness")
        self.same = self.patch.like(out)
        # a patch that is what was removed but for its strengths shrinks as it does
        self.shrinks_alike = self.same or bool(self.patch_own) and set(self.patch_own) <= STRENGTHS and self.patch.plied == self.laminate.plied
        plastic = _number(glue.get("plastic_strain", 0.0), "The adhesive's plastic strain", positive=False)
        if not 0 <= plastic <= MAX_PLASTIC_STRAIN:
            raise ValueError(f"The adhesive's plastic strain is a ratio from 0 to {MAX_PLASTIC_STRAIN:g} (0.5 is 50 %), got {plastic:g}")
        self.adhesive_name = _name(glue.get("name"), "The adhesive")
        self.adhesive = Adhesive(si(glue["shear_modulus"], "stress", "The adhesive's shear modulus"), si(glue["thickness"], "length", "The adhesive's thickness"),
                                 si(glue["shear_strength"], "stress", "The adhesive's shear strength") if "shear_strength" in glue else None,
                                 plastic)
        self.strong, self.yields = "shear_strength" in glue, "shear_strength" in glue and "plastic_strain" in glue
        self.floor_m = si(damage["length"], "length", "The damage's length") if "length" in damage else None
        if not self.full and self.floor_m is None:
            missing = ["the length of the pocket's flat bottom along the load, which is the damage's"]
            raise MissingValues(f"The scarf is missing: {missing[0]}", missing)
        self.change_k = self._change(warmth)
        self.mismatch = self._mismatch(out)
        self.load = None
        if {"load", "stress"} <= set(applied):
            raise ValueError("The load is stated per unit width or as a stress over the laminate, not both")
        if "load" in applied:
            self.load = si(applied["load"], "N", "The load", False)
        elif "stress" in applied:
            self.load = si(applied["stress"], "stress", "The stress", False) * self.laminate.thickness_m
        if self.load == 0:
            raise ValueError("The load is zero")
        way = applied.get("direction")
        if way is not None and way not in DIRECTIONS:
            raise ValueError(f"The load's direction is one of {', '.join(DIRECTIONS)}, got {way!r}")
        if way is not None and self.load is not None:
            if way == "tension" and self.load < 0:
                raise ValueError("The load is stated below zero, which is compression, and as tension")
            self.load = DIRECTIONS[way] * abs(self.load)
        self.sign = DIRECTIONS[way or "tension"] if self.load is None else math.copysign(1.0, self.load)
        self.criterion = check.get("criterion", JOINT_CRITERIA[0])
        if self.criterion not in JOINT_CRITERIA:
            raise ValueError(f"The plies are checked by one of {', '.join(JOINT_CRITERIA)}, got {self.criterion!r}")
        self.f12_star = _number(check["f12_star"], "The plies' f12*", positive=False) if "f12_star" in check else None
        for side in self.sides.values():
            if side.plied and side.held:
                check_criterion(side.stack(0.0, side.thickness_m), self.criterion, self.f12_star)
        self.length_stated = bool(set(SLOPES) & set(geometry))
        self.length_m = self._length(geometry, si) if self.length_stated else None
        if self.length_m is not None and not STEEPEST <= self.length_m / self.depth_m * (1 + 1e-9):
            raise ValueError(f"The scarf is {self.length_m / self.depth_m:.3g} to 1: this calculation is for one of 1 to 1 or flatter")
        self.laps: dict[float, TaperLap] = {}
        self.ends: dict[tuple[float, bool], State] = {}

    def _depth(self, geometry: dict, si) -> float:
        laminate = self.laminate
        if "depth" in geometry and "plies_removed" in geometry:
            raise ValueError("The scarf's depth is stated as a depth or as plies removed, not both")
        if "plies_removed" in geometry:
            count = geometry["plies_removed"]
            if not laminate.plied:
                raise ValueError("The plies removed are counted from the laminate's layup, and it is stated by one modulus: state the scarf's depth")
            if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= len(laminate.angles):
                raise ValueError(f"The plies removed must be a whole number from 1 to the laminate's {len(laminate.angles)}, got {count!r}")
            return count * laminate.ply_m
        if "depth" not in geometry:
            return laminate.thickness_m
        depth = si(geometry["depth"], "length", "The scarf's depth")
        if depth > laminate.thickness_m * (1 + 1e-6):
            raise ValueError("The scarf is deeper than the laminate is thick")
        if laminate.plied:
            held = depth / laminate.ply_m
            if round(held) < 1 or abs(held - round(held)) > PLY_TOLERANCE * held:
                raise ValueError(f"The scarf's depth is {held:.4g} plies: it is cut to a whole number of them")
            return round(held) * laminate.ply_m
        return min(depth, laminate.thickness_m)

    def _as_laminate(self, side: _Side, thick: bool) -> _Side:
        """A patch whose layup is the whole laminate's, or was said of both: of its plies, as many as the cut takes, or all in a cut right through."""
        if not side.plied:
            return side
        if thick:
            raise ValueError("A patch of plies has the thickness of its layup: state the patch's layup")
        if self.full:
            return side
        plies = self.depth_m / (self.laminate if self.laminate.plied else side).ply_m
        count = round(plies)
        if not 1 <= count <= len(side.angles) or abs(plies - count) > PLY_TOLERANCE * plies:
            raise ValueError(f"The cut is {plies:.4g} plies deep and the patch's layup has {len(side.angles)}: state the layup of the patch in the cut")
        return side.top(count)

    def _length(self, geometry: dict, si) -> float:
        stated = sorted(set(SLOPES) & set(geometry))
        if len(stated) > 1:
            raise ValueError(f"The scarf's slope is stated once, as one of slope, angle, length and length_per_ply: it has {', '.join(stated)}")
        key = stated[0]
        if key == "length":
            return si(geometry[key], "length", "The scarf's length")
        if key == "slope":
            return self.depth_m * _number(geometry[key], "The scarf's slope")
        if key == "angle":
            angle = _number(geometry[key], "The scarf's angle")
            if angle > 45:
                raise ValueError(f"The scarf's angle is from the laminate's face, 45 degrees at most here, got {angle:g}")
            return self.depth_m / math.tan(math.radians(angle))
        if not self.laminate.plied:
            raise ValueError("A length for each ply is read with the laminate's layup, and it is stated by one modulus: state the scarf's slope or length")
        return si(geometry[key], "length", "The scarf's length for each ply") * round(self.depth_m / self.laminate.ply_m)

    def _change(self, warmth: dict) -> float | None:
        if not warmth:
            return None
        if set(warmth) not in ({"change"}, {"cure", "service"}):
            raise ValueError("The temperature is stated as a change, or as the cure's and the service's")
        change = warmth["change"] if "change" in warmth else _number(warmth["service"], "The service temperature", False) - _number(warmth["cure"], "The cure temperature", False)
        return _number(change, "The temperature change", positive=False) * self.system["delta_T"][0]

    def _mismatch(self, out: _Side) -> float:
        """The laminate's free strain less the patch's: what was removed is what the patch stands in for."""
        if not self.change_k or self.shrinks_alike:
            return 0.0
        own = {"laminate": out.free_strain(), "patch": self.patch.free_strain()}
        missing = [f"{SIDE_WORDS[side]}'s thermal expansion" + (", along the load or its ply's two" if self.sides[side].plied else " along the load") for side, a in own.items() if a is None]
        if missing:
            raise MissingValues(f"The scarf is missing: {'; '.join(missing)}", missing)
        return (own["laminate"] - own["patch"]) * self.change_k

    @property
    def sides(self) -> dict[str, _Side]:
        return {"laminate": self.laminate, "patch": self.patch}

    # ---------------------------------------------------------------------------------------- the lap

    @cached_property
    def _cuts(self) -> list[float]:
        """Where along the slope a ply ends, as shares of its length, from the patch's feather edge."""
        cuts = {0.0, 1.0}
        h, top = self.laminate.thickness_m, self.patch.thickness_m
        if self.laminate.plied:
            cuts |= {(h - k * self.laminate.ply_m) / self.depth_m for k in range(len(self.laminate.angles))}
        if self.patch.plied:
            cuts |= {(top - k * self.patch.ply_m) / top for k in range(len(self.patch.angles))}
        out = [0.0]
        for cut in sorted(c for c in cuts if 0 < c < 1 - 1e-9):
            if cut - out[-1] > 1e-9:
                out.append(cut)
        return out + [1.0]

    def _section(self, share: float) -> tuple[tuple[float, float], np.ndarray | None]:
        """At a share of the slope: the patch's and the laminate's stiffness (N/m), and the strains for one along the load, None with no plies."""
        patch, laminate = self.patch, self.laminate
        up = laminate.thickness_m - share * self.depth_m
        down = patch.thickness_m * (1 - share)
        if not patch.plied and not laminate.plied:
            return (patch.modulus * patch.thickness_m * share, laminate.modulus * max(up, 0.0)), None
        outer = patch.matrix(down, patch.thickness_m) if patch.plied else None
        inner = laminate.matrix(0.0, up) if laminate.plied else None
        if outer is not None and inner is not None:
            section = outer + inner
        else:
            side = patch if patch.plied else laminate
            section = side.matrix(0.0, side.thickness_m)
        compliance = np.linalg.inv(section)[:, 0]
        strains = compliance / compliance[0]
        own = lambda matrix, side, thick: side.modulus * max(thick, 0.0) if matrix is None else float((matrix @ strains)[0])  # noqa: E731
        stiff = own(outer, patch, patch.thickness_m * share), own(inner, laminate, up)
        if min(stiff) < 0:
            raise ValueError("One of the two stacks would carry none of the load, or less: the layups cannot be worked as a lap along this direction")
        return stiff, strains

    @cached_property
    def _stations(self) -> list[tuple[tuple[float, float], np.ndarray | None]]:
        return [self._section(share) for share in self._cuts]

    def lap(self, length_m: float) -> TaperLap:
        """The repair's lap with a scarf of a length: the slope, and past it, where the laminate is not cut through, the pocket's floor."""
        if length_m not in self.laps:
            stretches = [Stretch((b - a) * length_m, (one[0], two[0]), (one[1], two[1]), self.mismatch)
                         for a, b, (one, _), (two, _) in zip(self._cuts, self._cuts[1:], self._stations, self._stations[1:], strict=False)]
            if not self.full:
                outer, inner = self._stations[-1][0]
                stretches.append(Stretch(self.floor_m / 2, (outer, outer), (inner, inner), self.mismatch))
            self.laps[length_m] = TaperLap(stretches, self.adhesive, continues=not self.full)
        return self.laps[length_m]

    # ---------------------------------------------------------------------------------------- what an adherend takes

    def _ply_strains(self, side: str, share: float, strains: np.ndarray, fibres: bool) -> dict[float, tuple]:
        """The strain along the load, pulled and pressed, that brings the first ply of a side to its strength where a section has the
        `strains`, of the plies the side holds at a share of the slope: the strain, the ply counted from the side's bottom, its angle and the mode. `fibres` counts the strength along them alone."""
        own = self.sides[side]
        h = own.thickness_m
        bottom, top = (h * (1 - share), h) if side == "patch" else (0.0, h - share * self.depth_m)
        held = [k for k in range(len(own.angles)) if min(top, (k + 1) * own.ply_m) - max(bottom, k * own.ply_m) > 1e-9 * own.ply_m]
        stress = np.array([stress_transformation(own.angles[k]) @ (transformed_reduced_stiffness(own.lamina, own.angles[k]) @ strains) for k in held])
        out = {}
        for sign in (1.0, -1.0):
            if fibres:
                along = sign * stress[:, 0]
                with np.errstate(divide="ignore"):
                    takes = np.where(along > 0, own.lamina.strengths.F1t, own.lamina.strengths.F1c) / np.abs(along)
                modes = ["longitudinal tension" if a > 0 else "longitudinal compression" for a in along]
            else:  # solved near an ordinary strain, so nothing is lost to rounding
                ratios, modes = scaled_strength_ratios(self.criterion, own.lamina, sign * 1e-3 * stress, self.f12_star)
                takes = 1e-3 * ratios
            k = int(np.flatnonzero(takes <= takes.min() * (1 + 1e-9))[0])
            out[sign] = (float(takes[k]), held[k] + 1, own.angles[held[k]], modes[k])
        return out

    def _limits(self, side: str, fibres: bool = False) -> list[dict[float, tuple | None]]:
        """For each stretch of the lap, the strain a side takes there pulled and pressed, the lower of its two ends': None for one not stated."""
        own = self.sides[side]
        count = len(self._cuts) - 1 + (0 if self.full else 1)
        if not own.plied:
            return [{sign: (own.strengths[sign] / own.modulus, None, None, None) if sign in own.strengths else None for sign in (1.0, -1.0)}] * count
        out, last = [], len(self._cuts) - 1
        for k in range(count):  # the plies a stretch holds are those at its middle, the floor's those at the slope's end
            one, two = min(k, last), min(k + 1, last)
            ends = [self._ply_strains(side, (self._cuts[one] + self._cuts[two]) / 2, self._stations[j][1], fibres) for j in sorted({one, two})]
            out.append({})
            for sign in (1.0, -1.0):
                found = [end[sign] for end in ends]
                least = min(one[0] for one in found)
                out[-1][sign] = (least, *found[first_largest(-np.array([one[0] for one in found]))][1:])
        return out

    @cached_property
    def _checks(self) -> dict[tuple[str, bool], list]:
        """Each adherend that states a strength, by its first failure and, where that is a ply's, by its fibres."""
        out = {}
        for side, own in self.sides.items():
            if own.held:
                out[side, False] = self._limits(side)
                if own.plied:
                    out[side, True] = self._limits(side, True)
        return out

    def _worst(self, check: tuple[str, bool], state: State, lap: TaperLap) -> tuple[float, dict]:
        """An adherend's largest strain over the one it takes, and where and by what."""
        limits = self._checks[check]
        strain = state.outer_edge if check[0] == "patch" else state.inner_edge
        takes = lambda sign: np.array([limits[k][sign][0] if limits[k][sign] else math.inf for k in range(len(limits))])[lap.owner][:, None]  # noqa: E731
        ratios = np.where(strain >= 0, strain / takes(1.0), -strain / takes(-1.0))
        element, end = np.unravel_index(first_largest(ratios), ratios.shape)
        found = limits[lap.owner[element]][1.0 if strain[element, end] >= 0 else -1.0]
        _, ply, angle, mode = found or (None, None, None, None)
        return float(ratios.max()), {"x": float(state.edges[element, end]), "ply": ply, "angle": angle, "mode": mode}

    # ---------------------------------------------------------------------------------------- the loads

    def last(self, length_m: float, limit: bool = False) -> State:
        """The lap as far as its bond is followed: to its failure, or to its elastic limit where no plastic strain is stated or `limit` asks."""
        limit = limit or not self.yields
        if (length_m, limit) not in self.ends:
            lap = self.lap(length_m)
            self.ends[length_m, limit] = lap.at_strain(self.adhesive.elastic_strain, self.sign) if limit else lap.failure(self.sign)
        return self.ends[length_m, limit]

    def loads(self, length_m: float) -> dict:
        """The loads (N/m, signed) with a scarf of a length: the bond's elastic limit, its failure, and each adherend's, None where the bond goes first."""
        lap = self.lap(length_m)
        last = self.last(length_m)
        out = {"limit": self.last(length_m, True), "bond": last if self.yields else None}
        for check in self._checks:
            state = lap.reaches(lambda state, check=check: self._worst(check, state, lap)[0] - 1, last)
            out[check] = None if state is None else (state, self._worst(check, state, lap)[1])
        return out

    def _shortest(self, carries, load: float) -> float | None:
        """The shortest length whose `carries` (a length's reserve, as a share) is not below zero, None where none looked at is. `load` is one
        the length must carry at the least (N/m)."""
        start = STEEPEST * self.depth_m
        if self.full:  # the bond carries it all, and no bond carries more than its strength all along
            start = max(start, load / self.adhesive.strength * (1 - 1e-9))
        length, low, below = start, None, 0.0
        while True:
            above = carries(length)
            if above >= 0:
                break
            if length * STEP > LONGEST * self.depth_m:
                return None
            low, below, length = length, above, length * STEP
        high, side = length, 0
        while low is not None and high - low > CLOSE * high:
            middle = min(max(high - above * (high - low) / (above - below), low + 0.4 * CLOSE * high), high - 0.4 * CLOSE * high)
            now = carries(middle)
            if now < 0:
                low, below, above, side = middle, now, above / 2 if side == -1 else above, -1
            else:
                high, above, below, side = middle, now, below / 2 if side == 1 else below, 1
        return high

    def undamaged(self, fibres: bool = False) -> float | None:
        """The load (N/m, in size) the laminate takes away from the repair, by its first failure or by its fibres."""
        if ("laminate", fibres) not in self._checks:
            return None
        takes = self._ply_strains("laminate", 0.0, self._stations[0][1], fibres)[self.sign] if self.laminate.plied else self._checks["laminate", False][0][self.sign]
        return None if takes is None else takes[0] * self._stations[0][0][1]

    @property
    def needs(self) -> float | None:
        """The load (N/m, in size) the repair has to carry: the one stated times the factor of safety."""
        return None if self.load is None else abs(self.load) * self.factor

    @cached_property
    def lengths(self) -> dict[str, float | None]:
        """The shortest scarf that carries the load, times the factor of safety, with nothing at its strength (`whole`), that its bond alone carries it with (`failure`),
        or with the bond elastic (`elastic`), and the one from which an adherend reaches its strength before the bond fails (`adherend`), or
        its fibres do (`fibres`): in m, None where it is not asked, cannot be worked, or no length up to the longest looked at does it."""
        out = dict.fromkeys(("whole", "failure", "elastic", "adherend", "fibres"))
        if not self.strong:
            return out
        if self.load is not None:
            load = self.needs
            if self.yields:
                out["failure"] = self._shortest(lambda length: abs(self.last(length).load_n_per_m) / load - 1, load)
            out["elastic"] = self._shortest(lambda length: abs(self.lap(length).elastic_limit(self.sign)) / load - 1, load)
            taken = self.undamaged()
            if taken is None or taken > load:  # else no scarf helps
                out["whole"] = self._shortest(self._spare, load)
        for key, fibres in (("adherend", False), ("fibres", True)):
            checks = [check for check in self._checks if check[1] == fibres or fibres and not self.sides[check[0]].plied]
            if (any(self.sides[side].plied for side, _ in checks) if fibres else checks):
                out[key] = self._shortest(lambda length, checks=checks: max(self._worst(check, self.last(length), self.lap(length))[0] for check in checks) - 1, 0.0)
        return out

    def _spare(self, length_m: float) -> float:
        """What a scarf of a length has over the load, times the factor of safety, by whatever is nearest its strength, as a share."""
        load, last = self.needs, self.last(length_m)
        spare = abs(last.load_n_per_m) / load - 1
        if spare < 0:
            return spare
        lap = self.lap(length_m)
        state = lap.at_load(math.copysign(min(load, abs(last.load_n_per_m)), self.sign))
        return min([spare] + [1 / max(self._worst(check, state, lap)[0], 1e-9) - 1 for check in self._checks if not check[1]])

    @cached_property
    def worked_m(self) -> float | None:
        """The length the answer is for: the one stated, or the shortest that carries the load, by its bond alone where no length keeps the
        laminate and the patch under their strength."""
        return self.length_m if self.length_stated else self.lengths["whole"] or self.lengths["failure"] or self.lengths["elastic"]


def scarf_from_dict(data: dict) -> Scarf:
    """The scarf a table states, read by the rules above; a ValueError in the engine's words when it cannot be read."""
    return Scarf(data)


def _unheld(scarf: Scarf) -> list[str]:
    """The sides whose strength in the load's direction is not stated."""
    return [side for side, own in scarf.sides.items() if not own.held or not own.plied and scarf.sign not in own.strengths]


def _not_checked(scarf: Scarf) -> list[str]:
    out = [NO_FACTOR] if scarf.factor == 1 else [] if scarf.strong else [f"the factor of safety of {scarf.factor:.6g}: it is on the load the repair carries, which is not worked"]
    out += ([ABOVE_TESTS] if scarf.strong else []) + ["the pull across the bond, whose average is given"]
    out += [f"{SIDE_WORDS[side]}'s own strength, which is not stated" for side in _unheld(scarf)]
    if not scarf.strong:
        out.append("the load the repair carries: the adhesive's shear strength is not stated")
        out += [f"{SIDE_WORDS[side]}'s strength, though it is stated: that load is needed for it" for side in scarf.sides if side not in _unheld(scarf)]
    if scarf.strong and not scarf.yields:
        out.append("the bond past its elastic limit: the adhesive's plastic strain is not stated")
    if scarf.change_k is None and not scarf.shrinks_alike:
        out.append("stress in the bond from curing: no temperature is stated, and the patch is not the plies removed")
    if any(own.plied for own in scarf.sides.values()):
        out += ["plies that part from each other", "each ply's own stress from the cure",
                "the plies' shear through their own thickness, which can lower the load the bond fails at by several percent"]
    if not scarf.full:
        out.append("the bending of a repair on one side")
    if scarf.worked_m and scarf.strong and scarf.lap(scarf.worked_m).yielded_unloaded:
        out.append("what the bond keeps of its yielding in the cure once the load strains it the other way")
    if scarf.sign < 0:
        out.append("buckling")
    return out + ["cover plies", "moisture and heat in service, beyond the values stated", "fatigue", "load that goes round a patch in a wide panel"]


def _assumptions(scarf: Scarf) -> list[str]:
    out = ["The scarf is even, cut along the load, and its bond is one thickness everywhere."]
    if not scarf.patch_stated:
        out.append("The patch is " + ("the plies removed, put back at the same angles." if scarf.laminate.plied else "of the laminate's own material."))
    elif scarf.patch_own:
        out.append(f"The patch is what was removed, but for what was said of it: its {', '.join(KEY_WORDS.get(key, key.replace('_', ' ')) for key in scarf.patch_own)}.")
    if scarf.patch_of_both:
        out.append(f"The patch's layup is the one said of both sides: the top {len(scarf.patch.angles)} of its plies go in the cut.")
    if not math.isclose(scarf.patch.thickness_m, scarf.depth_m, rel_tol=1e-6):
        length, unit = scarf.system["length"]
        out.append(f"The patch is {scarf.patch.thickness_m / length:.4g} {unit} thick in a cut {scarf.depth_m / length:.4g} {unit} deep, so it is not flush.")
    if scarf.factor > 1 and scarf.strong:
        out.append(f"The factor of safety of {scarf.factor:.6g} is on the load alone: the shear along the bond is at the load stated, and what each part gives out at is without it.")
    if not scarf.full:
        out.append("The load stays in line: a part-depth patch does not bend the laminate under it.")
    if scarf.yields and any(own.plied for own in scarf.sides.values()):
        out.append("Past the bond's elastic limit the laminate and the patch each contract across the width on their own, though bonded they contract together.")
    if scarf.change_k and scarf.shrinks_alike:
        out.append("The patch shrinks as the laminate does, so the temperature change puts no stress in the bond.")
    if scarf.mismatch or not scarf.same or not scarf.full:  # two sides alike share the load evenly at any length, where the cut goes right through
        past = scarf.lengths["adherend"]
        out.append("A longer scarf is not always a stronger one here: "
                   + ("" if past is None else f"from {past / scarf.depth_m:.3g} to 1 on, the laminate or the patch reaches its strength before the bond fails, and ")
                   + "the load carried can fall as the scarf gets longer, so another length has to be worked again.")
    return out


def scarf_report(scarf: Scarf) -> dict:
    """The answer in the scarf's own units: its shape, the load it carries and what fails first (`strength`), the bond's two loads, each
    adherend's, the needed lengths, the bond along the scarf at the load stated (or, where none is or the bond does not reach it, at the
    last load followed), and what was assumed and left out. Loads are in size, `direction` saying which way. With a factor of safety stated,
    `safety` gives it and the load it asks for, `strength` and each of the bond's two loads (`bond.safety`) are held against it as `joint.factored`
    does, and the needed lengths carry it; every other number is without it."""
    system = scarf.system
    length, force, stress = (system[kind][0] for kind in ("length", "N", "stress"))
    found = {key: None if value is None else {"length": value / length, "slope": value / scarf.depth_m, "angle": math.degrees(math.atan(scarf.depth_m / value)),
                                                        "any": value <= STEEPEST * scarf.depth_m}  # the shortest looked at does it already
             for key, value in scarf.lengths.items()}
    at = scarf.worked_m
    plies = round(scarf.depth_m / scarf.laminate.ply_m) if scarf.laminate.plied else None
    load = None if scarf.load is None else abs(scarf.load)
    whole, broken = scarf.undamaged(), scarf.undamaged(True)
    out = {
        "direction": "tension" if scarf.sign > 0 else "compression",
        "load": None if load is None else load / force,
        "shape": {"length": None if at is None else at / length, "found": not scarf.length_stated, "slope": None if at is None else at / scarf.depth_m,
                  "angle": None if at is None else math.degrees(math.atan(scarf.depth_m / at)), "depth": scarf.depth_m / length, "plies_removed": plies,
                  "length_per_ply": None if at is None or plies is None else at / plies / length, "full": scarf.full,
                  "floor": None if scarf.full else scarf.floor_m / length, "thickness": scarf.laminate.thickness_m / length, "patch_thickness": scarf.patch.thickness_m / length},
        "undamaged": {"first": None if whole is None else whole / force, "fibres": None if broken is None else broken / force},
        "lengths": found, "strength": None, "bond": None, "adherends": {}, "along": None, "pull_across": None,
        "assumptions": _assumptions(scarf), "not_checked": _not_checked(scarf),
    }
    if scarf.factor > 1:
        out["safety"] = {"factor": scarf.factor, **({} if load is None else {"load": out["load"], "needs": _tidy(scarf.needs / force)})}
    if at is None:
        return out
    lap, unheld = scarf.lap(at), _unheld(scarf)

    def place(found: dict) -> dict:
        return {"x": found["x"] / length, "ply": found["ply"], "angle": found["angle"], "mode": found["mode"]}

    state = None
    if scarf.strong:
        loads = scarf.loads(at)
        limit, bond = loads["limit"], loads["bond"]
        size = lambda state: abs(state.load_n_per_m)  # noqa: E731
        last = bond or limit
        out["bond"] = {"elastic_limit": size(limit) / force, "failure": None if bond is None else size(bond) / force, "x": abs(last.peak[1]) / length,
                       "yielded_by_cure": lap.yielded_unloaded, "followed_to": size(last) / force}
        order = [(size(last), "bond", {"x": last.peak[1], "ply": None, "angle": None, "mode": "adhesive failure" if bond else "adhesive elastic limit"})]
        for side, own in scarf.sides.items():
            if side in unheld:
                out["adherends"][side] = None
                continue
            reached = {key: loads.get((side, fibres)) for key, fibres in (("first", False), ("fibres", True))}
            out["adherends"][side] = {key: None if one is None else {"load": size(one[0]) / force} | place(one[1]) for key, one in reached.items()} | {"plied": own.plied}
            if reached["first"] is not None:
                order.append((size(reached["first"][0]), side, reached["first"][1]))
        least = min(one[0] for one in order)
        _, first, where = order[first_largest(-np.array([one[0] for one in order]))]
        out["strength"] = {"load": least / force, "stress": least / scarf.laminate.thickness_m / stress, "first": first, **place(where),
                           "also": [side for size, side, _ in order if side != first and size <= least * (1 + 1e-3)],
                           "of_undamaged": None if whole is None else least / whole, "reserve": None if load is None else least / load,
                           # a strength below the load says no; one above it says yes only where every side's strength was checked
                           "holds": None if load is None else False if least < load * (1 - 1e-6) else True if not unheld else None}
        if scarf.factor > 1:
            against = lambda value: factored(value / force, out["load"], scarf.factor)  # noqa: E731
            out["strength"] |= against(least)
            if out["strength"].get("kept") and unheld:
                out["strength"]["kept"] = None  # as `holds`: a side's strength was not checked
            out["bond"]["safety"] = {"limit": against(size(limit)), **({} if bond is None else {"failure": against(size(bond))})}
        state = last if load is None or load > size(last) else lap.at_load(scarf.load)
    else:
        state = lap.elastic(scarf.load)
    whole_m = lap.length_m
    x = np.linspace(0.0, whole_m, POINTS + 1) if scarf.full else np.unique(np.concatenate([np.linspace(0.0, at, POINTS + 1), np.linspace(at, whole_m, POINTS // 4 + 1)]))
    strain = np.interp(x, state.x, state.strain)
    shear = strain * scarf.adhesive.shear_modulus_pa
    if scarf.strong:
        shear = np.clip(shear, -scarf.adhesive.strength, scarf.adhesive.strength)
    peak = state.peak
    top = peak[0] * scarf.adhesive.shear_modulus_pa
    carried = np.interp(x, np.concatenate([[0.0], state.at]), np.concatenate([[0.0], state.outer_force]))
    across = abs(state.load_n_per_m) / scarf.laminate.thickness_m * scarf.depth_m**2 / (scarf.depth_m**2 + at**2)
    out["along"] = {"load": abs(state.load_n_per_m) / force, "x": (x / length).tolist(), "shear_stress": (shear / stress).tolist(), "shear_strain": strain.tolist(),
                    "patch_load": (carried / force).tolist(), "peak": {"x": peak[1] / length, "shear_strain": abs(peak[0]),
                                                                         "shear_stress": min(abs(top), scarf.adhesive.strength if scarf.strong else math.inf) / stress}}
    out["pull_across"] = across / stress
    return out
