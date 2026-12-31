"""A repair as it was read, set up and answered by code (ADR-0254). `repair_reader.py` judges what a message says and leaves it here as one plain
table, `said`: each value in SI under the thing it is of and what it is ("glue.shear_strength"), the plies, the library's records, the load. This
file turns that into the values the repair's own tools take, so every check they make is made here too: a patch bonded on top or set flush in
steps by the engine's `describe_repair`, a flush scarf by `describe_scarf`. It says what is still missing for what was asked, all of it at once,
and answers the questions in the order they were asked: a value the engine worked, or one sentence that says why there is none.

No number here comes from anywhere but the message, a library record the reading names, or the engine (ADR-0001, ADR-0003). What is taken because
the words are silent is a `Note` of the state "assumed", which the card shows before anything is confirmed.
"""

from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.library import library_adhesive, library_material
from anisotropy_engine.repair.changes import MissingRepairValues, Stated, count_words, describe_repair, shown
from anisotropy_engine.repair.description import RepairError, RepairMaterial
from anisotropy_engine.repair.repair_file import repair_from_dict, repair_report
from anisotropy_engine.repair.standing import _stiffness, repair_standing
from anisotropy_engine.repair.sweeps import NOT_A_STRENGTH, RepairSweep, sweep_repair
from anisotropy_engine.safety_factor import factored
from anisotropy_engine.scarf import Scarf, scarf_report
from anisotropy_engine.scarf_description import describe_scarf, scarf_left

KINDS = ("external", "flush", "scarf")
KIND_WORDS = {"external": "A patch bonded on top of the laminate", "flush": "A flush patch set in a stepped cut", "scarf": "A flush patch set in a sloped cut (a scarf)"}
# the unit each quantity goes to the engine in, and its size in SI
_UNITS = {"mm-MPa": {"length": ("mm", Decimal("0.001")), "stress": ("MPa", Decimal("1e6")), "N": ("N/mm", Decimal("1000"))},
          "US": {"length": ("in", Decimal("0.0254")), "stress": ("psi", Decimal("6894.757293168361")), "N": ("lb/in", Decimal("4.4482216152605") / Decimal("0.0254"))}}
_PLY = {"E1": "stress", "E2": "stress", "G12": "stress", "nu12": None}
_THROUGH = {"E3": "stress", "G13": "stress", "G23": "stress", "nu13": None, "nu23": None}
_STRENGTHS = {"Xt": "F1t", "Xc": "F1c", "Yt": "F2t", "Yc": "F2c", "S": "F6"}
_CONSTANTS = (*_PLY, *_THROUGH, "E", "nu", *_STRENGTHS, "strength", "compressive_strength", "alpha1", "alpha2", "alpha")
# values that say one thing in different ways: a new one stands in place of the others
INSTEAD = (("taper.slope", "taper.angle", "taper.taper_length", "taper.length_per_ply"), ("taper.steps", "taper.plies_per_step"), ("damage.diameter", "damage.radius", "damage.length"),
           ("patch.first_overlap", "patch.whole_overlap", "patch.overlap", "patch.outer_diameter"), ("taper.depth", "taper.plies_removed"),
           ("load.force_per_width", "load.force", "load.stress", "load.strain"), ("glue.shear_modulus", "glue.E"), ("glue.plastic_strain", "glue.total_strain"))
FIELD = {"laminate": "laminate", "both": "laminate", "patch": "patch", "cover": "cover", "glue": "glue", "damage": "damage", "taper": "taper", "load": "loads", "panel": "damage"}
COUNT_NEAR = Decimal("0.03")  # a depth this near a whole number of plies is that many
ASKS = ("margin", "load_carried", "elastic_limit_load", "first_failure", "bond_shear", "peel", "needed_size", "holds", "share_of_undamaged", "size", "stiffness_match",
        "advice", "reliability", "other")
NEEDS_LOAD = frozenset({"margin", "holds", "bond_shear", "needed_size"})
NEEDS_STRENGTH = frozenset({"margin", "holds", "load_carried", "elastic_limit_load", "first_failure", "share_of_undamaged", "needed_size"})
A_LOAD, A_STRENGTH = "the load the repair has to carry", "the adhesive's shear strength"
FINDS = {"step_length": "step_length", "overlap": "patch_overlap", "cover_overlap": "cover_overlap", "bondline": "bondline", "steps": "steps"}


@dataclass(frozen=True)
class Note:
    """Something the card says of a field beside what was read: worked out, assumed, in doubt or not used; `choice` settles it."""

    about: str
    code: str
    words: str
    state: str = "assumed"
    choice: tuple[str, tuple[tuple[str, str], ...]] | None = None


@dataclass
class Case:
    """One repair, ready for the engine: its table, or what it lacks, or why it cannot be worked."""

    kind: str
    entries: list[dict[str, Any]] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    table: dict[str, Any] | None = None
    missing: list[str] = field(default_factory=list)
    problem: str | None = None
    left_out: str = ""  # what the words name and the answers are without, said with each of them
    factor: float = 1.0
    looked: tuple[str, float, float] | None = None  # the size a question asks for and the range it is looked for in, where the words give no size of it


def _d(value: Any) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def changed(said: dict[str, Any], changes: list[dict[str, Any]]) -> dict[str, Any]:
    """What was said with some of it put otherwise, each change a key and a value in SI, plies or a library record; the base is not touched."""
    out = copy.deepcopy(said)
    if any(one["key"] == "taper.step_length" for one in changes) and "patch.outer_diameter" in out["values"]:
        base = _Work(out)
        base.taper()
        if (overlap := base.overlap()) is not None:  # longer steps make the patch wider: its overlap is what stays
            out["values"].pop("patch.outer_diameter")
            out["values"]["patch.first_overlap"] = [str(overlap)]
    for one in changes:
        key = one["key"]
        if key.endswith(".layup"):
            out["layups"][key.split(".")[0]] = list(one["plies"])
        elif key.endswith(".material"):
            of = key.split(".")[0]
            out["library"][of] = one["library"]
            out["same"].setdefault(of, {})["material"] = False
            out["values"] = {k: v for k, v in out["values"].items() if k.split(".")[0] != of or k.split(".")[1] not in _CONSTANTS}
        elif one.get("lowered"):
            out["lowered"] = [*out.get("lowered", []), [key, one["si"]]]
        else:
            for group in INSTEAD:
                if key in group:
                    for other in group:
                        out["values"].pop(other, None)
            out["lowered"] = [pair for pair in out.get("lowered", []) if pair[0] != key]
            out["values"][key] = [str(one["si"])]
            if one.get("sense"):
                out["sense"] = one["sense"]
    return out


class _Work:
    """The values the engine takes, worked out of what was said by arithmetic alone, with a note for each step the words do not state."""

    def __init__(self, said: dict[str, Any]):
        self.said, self.values, self.kind = said, said["values"], said["kind"]
        self.units = _UNITS[said["units"]]
        self.notes: list[Note] = []
        self.steps: int | None = None
        self.per: int | None = None

    # ---- reading what was said

    def one(self, key: str) -> Decimal | None:
        held = self.values.get(key)
        if not held:
            return None
        value = _d(held[0])
        for what, factor in self.said.get("lowered", []):
            if what == key:
                value *= _d(factor)
        return value

    def of(self, member: str, what: str) -> Decimal | None:
        """A member's value, said of it alone or of the laminate and the patch together."""
        own = self.one(f"{member}.{what}")
        return own if own is not None or member not in ("laminate", "patch") else self.one(f"both.{what}")

    def note(self, about: str, code: str, words: str, state: str = "assumed", choice: Any = None) -> None:
        entry = Note(about, code, words, state, choice)
        if entry not in self.notes:
            self.notes.append(entry)

    def write(self, value: Decimal, kind: str) -> str:
        unit, size = self.units[kind]
        return f"{shown(float(value / size))} {unit}"

    def turn(self, plies: list[float]) -> list[float]:
        """The angles from the load, where they were given from the direction across it."""
        if not self.said.get("across"):
            return [float(a) for a in plies]
        return [(a - 90 if a > 0 else a + 90) for a in map(float, plies)]

    # ---- the members

    def library(self, member: str) -> str | None:
        return self.said["library"].get(member) or (self.said["library"].get("both") if member in ("laminate", "patch") else None)

    def constants(self, member: str) -> dict[str, Decimal]:
        """The material said of a member in words, by the engine's names."""
        found = {}
        for key in _CONSTANTS:
            value = self.of(member, key)
            if value is not None:
                found[key] = value
        return found

    def own_material(self, member: str) -> bool:
        return bool(self.said["library"].get(member) or any(f"{member}.{key}" in self.values for key in (*_PLY, "E"))) and not self.said["same"].get(member, {}).get("material")

    def plies(self, member: str) -> list[float] | None:
        """The angles of a member's plies, each ply listed; none where the words leave them out."""
        held = self.said["layups"].get(member) or (self.said["layups"].get("both") if member in ("laminate", "patch") else None)
        if held is None and self.said["same"].get(member, {}).get("layup"):
            held = self.said["layups"].get("laminate")
        return None if held is None else self.turn(held)

    def isotropic(self, member: str) -> bool:
        source = member if member == "laminate" or self.own_material(member) else "laminate"
        held = self.constants(source)
        return self.library(source) is None and "E" in held and "E1" not in held

    def count(self, member: str) -> int | None:
        """How many plies a member has: those listed, a number said, or a whole of one material taken as one."""
        plies = self.plies(member)
        if plies is not None:
            return len(plies)
        said = self.of(member, "plies")
        return None if said is None else int(said)

    def ply(self, member: str) -> Decimal | None:
        """One ply's thickness: said, or the member's own over its plies, or the library's."""
        own = self.of(member, "ply_thickness")
        if own is not None:
            return own
        whole, count = self.of(member, "thickness"), self.count(member)
        if whole is not None and count:
            return whole / count
        if whole is not None and self.isotropic(member):
            return whole
        if (record := self.library(member)) is not None and (member == "laminate" or self.own_material(member)):
            row = library_material(record).ply_thickness_m
            return None if row is None else _d(repr(row)).quantize(Decimal("1e-9"))
        return None

    # ---- the taper

    def taper(self) -> None:
        """How many steps there are, and how many plies each holds."""
        per, steps = self.one("taper.plies_per_step"), self.one("taper.steps")
        of = "patch" if self.kind == "external" else None
        total = self.count("patch") if of else self.removed()
        if total is None and of and self.isotropic("patch"):
            total = 1 if steps is None else int(steps * (per or 1))
        if per is None and steps is None:
            stepped = self.said.get("cut") == "steps" or any(f"taper.{key}" in self.values for key in ("step_length", "length_per_ply"))
            if of and not stepped:
                if total is not None:
                    self.steps, self.per = 1, total
                    self.note("taper", "one_edge", "The words give no steps, so all the patch's plies end at one edge." if total > 1 else "The patch is one piece, so it ends at one edge.")
                return
            if not stepped and self.kind != "flush":
                return
            per = Decimal(1)
            self.note("taper", "one_ply_a_step", "I take one ply ending at each step.")
        if per is not None:
            self.per = int(per)
        if steps is not None:
            self.steps = int(steps)
        if total:
            if self.steps is None and self.per:
                if total % self.per:
                    self.note("taper", "steps_do_not_fit", f"{total} plies do not make whole steps of {self.per}. How many plies end at each step?", "check")
                else:
                    self.steps = total // self.per
            elif self.per is None and self.steps:
                if total % self.steps:
                    self.note("taper", "steps_do_not_fit", f"{total} plies do not make {count_words(self.steps)} equal steps. How many plies end at each step?", "check")
                else:
                    self.per = total // self.steps
            elif self.steps and self.per and self.steps * self.per != total:
                self.note("taper", "steps_do_not_fit", f"{count_words(self.steps).capitalize()} steps of {self.per} are {self.steps * self.per} plies, and the "
                          f"{'patch' if of else 'cut'} has {total}. Which is right?", "check")

    def removed(self) -> int | None:
        """How many plies a flush cut takes out: said, a depth in plies, or all of them."""
        said, depth, ply, count = self.one("taper.plies_removed"), self.one("taper.depth"), self.ply("laminate"), self.count("laminate")
        if said is not None:
            return int(said)
        if depth is not None:
            if ply is None:
                return None
            exact = depth / ply
            whole = int(exact.to_integral_value())
            if whole < 1 or abs(exact - whole) > COUNT_NEAR * max(whole, 1):
                self.note("taper", "depth_not_plies", f"A cut {self.write(depth, 'length')} deep is {float(exact):.2f} plies of {self.write(ply, 'length')}. How many plies are removed?", "check")
                return None
            self.note("taper", "depth_in_plies", f"A cut {self.write(depth, 'length')} deep removes {whole} plies of {self.write(ply, 'length')}.", "read")
            return whole
        if self.said.get("through") is not False:
            patch = self.said["layups"].get("patch")
            if self.said.get("through") is None and count:
                if patch and len(patch) < count and self.kind == "flush":
                    self.note("taper", "as_deep_as_patch", f"The words do not say how deep the cut is. The patch has {len(patch)} plies, so I take a cut {len(patch)} plies deep.")
                    return len(patch)
                self.note("taper", "whole_depth", "The words do not say how deep the cut is. I take it through the whole laminate.")
            return count
        return None

    def step_lengths(self) -> list[Decimal]:
        held = [_d(v) for v in self.values.get("taper.step_length", [])]
        factors = [_d(f) for key, f in self.said.get("lowered", []) if key == "taper.step_length"]
        for f in factors:
            held = [v * f for v in held]
        if held:
            return held[::-1] if len(held) > 1 and self.said.get("steps_from") == "inside" else held
        each, slope, angle = self.one("taper.length_per_ply"), self.one("taper.slope"), self.one("taper.angle")
        if slope is None and angle:
            slope = _d(repr(1 / math.tan(math.radians(float(angle)))))
        if self.per and each is not None:
            return [each * self.per]
        ply = self.ply("patch") or self.ply("laminate")
        if self.per and slope is not None and ply is not None:
            length = slope * ply * self.per
            self.note("taper", "step_from_slope", f"A taper of {shown(float(slope))} to 1 over {self.write(ply * self.per, 'length')} makes each step {self.write(length, 'length')} long.")
            return [length]
        outer, damage = self.one("patch.outer_diameter"), self.damage()
        if outer is not None and damage is not None and self.steps and self.steps > 1:
            past = self.one("patch.first_overlap") if self.kind == "external" else Decimal(0)
            if past is not None:
                length = ((outer - damage) / 2 - past) / (self.steps - 1)
                if length > 0:
                    self.note("taper", "step_from_size", f"A patch {self.write(outer, 'length')} across over {self.write(damage, 'length')} makes each step {self.write(length, 'length')} long.", "read")
                    return [length]
        return []

    def damage(self) -> Decimal | None:
        diameter, radius = self.one("damage.diameter"), self.one("damage.radius")
        if diameter is None and radius is None and (length := self.one("damage.length")) is not None:
            self.note("damage", "length_along", f"I take the damage's length, {self.write(length, 'length')}, as its size along the load.")
            return length
        return diameter if diameter is not None else None if radius is None else 2 * radius

    def overlap(self) -> Decimal | None:
        """How far the shortest plies of a patch on top reach past the hole's edge."""
        if (first := self.one("patch.first_overlap")) is not None:
            return first
        lengths = self.step_lengths() if "patch.outer_diameter" not in self.values or "taper.step_length" in self.values else []
        ledges = None if self.steps is None else Decimal(0) if self.steps == 1 else sum(lengths[: self.steps - 1]) if len(lengths) >= self.steps - 1 and len(lengths) > 1 \
            else lengths[0] * (self.steps - 1) if lengths else None
        whole, loose, outer, damage = self.one("patch.whole_overlap"), self.one("patch.overlap"), self.one("patch.outer_diameter"), self.damage()
        if outer is not None and damage is not None:
            whole = (outer - damage) / 2
        if loose is not None:
            if self.steps is None or self.steps == 1:
                return loose
            pick = self.said["choices"].get("overlap")
            if pick not in ("shortest", "longest"):
                self.note("patch", "whose_overlap", f"The patch reaches {self.write(loose, 'length')} past the hole's edge. Is that its shortest plies, or its longest?", "check",
                          ("overlap", (("shortest", "The shortest plies"), ("longest", "The longest plies"))))
                return None
            if pick == "shortest":
                return loose
            whole = loose
        if whole is None or ledges is None:
            return None
        first = whole - ledges
        if first <= 0:
            self.note("patch", "patch_too_small", f"The patch reaches {self.write(whole, 'length')} past the hole's edge, and its steps alone take {self.write(ledges, 'length')}. Which is right?", "check")
            return None
        if self.steps and self.steps > 1:
            self.note("patch", "overlap_from_size", f"The patch reaches {self.write(whole, 'length')} past the hole's edge, so its shortest plies reach {self.write(first, 'length')}.", "read")
        return first

    # ---- the glue and the load

    def glue(self) -> dict[str, Decimal]:
        """The glue's values by the engine's names: a library record's where the reading names one, with what was said in their place."""
        out: dict[str, Decimal] = {}
        record = self.said["library"].get("glue")
        if record:
            for item in library_adhesive(record).values:
                out[item.role] = _d(repr(item.value))
            for key, factor in self.said.get("lowered", []):
                if key == "glue.shear_strength" and "glue.shear_strength" not in self.values and "shear_strength" in out:
                    out["shear_strength"] *= _d(factor)
        for key in ("shear_modulus", "thickness", "shear_strength", "peel_strength", "nu"):
            if (value := self.one(f"glue.{key}")) is not None:
                out[key] = value
        young, nu = self.one("glue.E"), self.one("glue.nu")
        if young is not None and "glue.shear_modulus" not in self.values:
            if nu is not None:
                out["shear_modulus"] = young / (2 * (1 + nu))
                self.note("glue", "shear_from_young", f"The glue's shear modulus is worked from its E and Poisson's ratio: {self.write(out['shear_modulus'], 'stress')}.", "read")
            else:
                self.note("glue", "young_alone", "The words give the glue's Young's modulus. What is its shear modulus, or its Poisson's ratio?", "missing")
        plastic, total = self.one("glue.plastic_strain"), self.one("glue.total_strain")
        if plastic is None and total is not None and {"shear_strength", "shear_modulus"} <= set(out):
            plastic = total - out["shear_strength"] / out["shear_modulus"]
            if plastic <= 0:
                plastic = None
        if plastic is not None:
            out["plastic_strain"] = plastic
        return out

    def thickness(self) -> Decimal | None:
        whole = self.of("laminate", "thickness")
        ply, count = self.ply("laminate"), self.count("laminate")
        return whole if whole is not None else ply * count if ply is not None and count else None

    def pull(self) -> Decimal | None:
        """The load for each unit of width, in size; a force over its width, a stress over the laminate's thickness, a strain on its stiffness."""
        load, force, width, stress, strain = (self.one(f"load.{key}") for key in ("force_per_width", "force", "width", "stress", "strain"))
        width = width if width is not None else self.one("panel.width")
        if load is not None:
            return abs(load)
        if force is not None:
            if width is None:
                self.note("loads", "force_no_width", "The load is a total force. How wide is the piece it acts on?", "missing")
                return None
            self.note("loads", "force_over_width", f"The force over {self.write(width, 'length')} of width is {self.write(abs(force) / width, 'N')}.", "read")
            return abs(force) / width
        if stress is not None:
            thick = self.thickness()
            if thick is None:
                return None
            self.note("loads", "stress_times_thickness", f"The stress over the laminate's {self.write(thick, 'length')} is {self.write(abs(stress) * thick, 'N')}.", "read")
            return abs(stress) * thick
        if strain is not None:
            stiff = self.stiffness()
            if stiff is None:
                return None
            self.note("loads", "strain_times_stiffness", f"The strain on the laminate's stiffness is {self.write(abs(strain) * stiff, 'N')}.", "read")
            return abs(strain) * stiff
        return None

    def stiffness(self) -> Decimal | None:
        """The laminate's stiffness along the load, E times t, free to contract across it."""
        young, thick = self.of("laminate", "E"), self.thickness()
        if young is not None and self.isotropic("laminate"):
            return None if thick is None else young * thick
        plies, ply, record = self.plies("laminate"), self.ply("laminate"), self.library("laminate")
        if plies is None or ply is None:
            return None
        if record:
            lamina = library_material(record).lamina
        else:
            held = self.constants("laminate")
            if not set(_PLY) <= set(held):
                return None
            lamina = Lamina(**{key: float(held[key]) for key in _PLY})
        return _d(repr(_stiffness(RepairMaterial(name="the laminate", lamina=lamina, ply_thickness_m=float(ply)), tuple(plies))))

    @property
    def sign(self) -> int:
        return -1 if self.said.get("sense") == "compression" else 1


def _number(value: Decimal) -> float:
    return float(f"{float(value):.12g}")


def case(said: dict[str, Any], asks: list[dict[str, Any]]) -> Case:
    """What was said as one repair of its kind, in the engine's own table, with what is missing for the questions asked."""
    work = _Work(said)
    out = Case(kind=said["kind"], factor=float(work.one("load.safety") or 1))
    try:
        (_scarf if said["kind"] == "scarf" else _stepped)(work, out, asks)
    except ValidationError as refused:  # a value the engine's own form does not take, in its words
        out.problem, out.table = refused.errors()[0]["msg"].removeprefix("Value error, "), None
    except (RepairError, ValueError, ArithmeticError) as refused:
        out.problem, out.table = str(refused) if isinstance(refused, ValueError) else "A size of zero was read, which no repair has", None
    out.notes = work.notes
    return out


def _wants(asks: list[dict[str, Any]]) -> set[str]:
    return {one["what"] for one in asks}


def _also_needed(missing: list[str], wants: set[str], load: bool, strength: bool) -> list[str]:
    """The engine asks for a load or a strength; the questions say which, or both."""
    out = [words for words in missing if not words.startswith(("the load, or the adhesive's shear strength", "the adhesive's shear strength, for the load"))]
    either = len(out) != len(missing)
    if not load and wants & NEEDS_LOAD:
        out.append(A_LOAD)
        either = False
    if not strength and wants & NEEDS_STRENGTH:
        out.append(A_STRENGTH)
        either = False
    return out + (["the load, or the adhesive's shear strength to find the load it takes"] if either else [])


# ----------------------------------------------------------------------------------------------- a patch on top, or flush in steps

def _stepped(work: _Work, out: Case, asks: list[dict[str, Any]]) -> None:
    external, entries = work.kind == "external", out.entries
    work.taper()

    def put(path: str, value: Decimal | None, kind: str | None = None) -> None:
        if value is not None:
            unit, size = work.units[kind] if kind else (None, Decimal(1))
            entries.append({"path": path, "value": _number(value / size), "unit": unit})

    entries += [{"path": "units", "text": work.said["units"]}, {"path": "kind", "text": work.kind}]
    for member, table in (("laminate", "parent"), ("patch", "patch"), ("cover", "cover")):
        if member == "cover" and "cover" not in work.said["layups"] and not any(key.startswith("cover.") for key in work.values):
            continue
        plies, own = work.plies(member), work.own_material(member)
        thick, base = work.ply(member), work.ply("laminate")
        source = member if member == "laminate" or own else "laminate"
        shared = "both" in work.said["library"] or any(key.startswith("both.E") for key in work.values)
        even = work.isotropic(member)
        if member == "patch" and even and external and work.steps and work.per:
            whole = work.of("patch", "thickness")
            if whole is not None and "patch.ply_thickness" not in work.values:
                thick = whole / (work.steps * work.per)
        copied = member != "laminate" and not own and thick is not None and base is not None and thick != base
        if member == "laminate" or own or copied:
            _material(work, table, source, thick, put, entries)
        if member == "patch" and not external and not own and not copied and not shared:
            work.note("patch", "patch_as_removed", "The words give the patch no material of its own, so its plies are the laminate's.")
        if member == "patch" and external and not own and not shared and not work.said["same"].get("patch", {}).get("material"):
            work.note("patch", "patch_of_laminate", "The words give the patch no material of its own, so I take the laminate's.")
        if plies is not None and member == "patch" and not external and work.steps and work.per:
            taken = work.steps * work.per
            if len(plies) == work.count("laminate") and taken < len(plies):  # the laminate's own layup said of the patch: the plies removed, put back
                plies = plies[len(plies) - taken:]
        if plies is not None:
            entries.extend({"path": f"{table}.layup", "value": angle, "unit": None} for angle in plies)
        elif even:
            count = work.steps * work.per if member == "patch" and work.steps and work.per else work.count(member) or (1 if work.of(member, "thickness") is not None else None)
            if count:
                put(f"{table}.plies", Decimal(count))
    if external and "cover" in work.said["layups"]:
        work.note("cover", "cover_on_top", "A patch bonded on top has no cover plies apart from its own. I leave them out.", "check")
        entries[:] = [entry for entry in entries if not entry["path"].startswith("cover.")]
    if not external:
        put("cover.overlap", work.one("cover.first_overlap") or work.one("cover.whole_overlap") or work.one("cover.overlap"), "length")
    damage = work.damage()
    put("damage.diameter", damage, "length")
    lengths, overlap = work.step_lengths(), work.overlap() if external else None
    if work.steps:
        put("steps.count", Decimal(work.steps))
    if work.per:
        put("steps.plies", Decimal(work.per))
    if external and work.steps == 1 and overlap is not None:
        lengths = [overlap]  # one edge has no ledge: the engine's table still holds a length, which nothing uses
    lengths, overlap = _looked_for(work, out, asks, lengths, overlap)
    for length in lengths:
        put("steps.length", length, "length")
    put("patch.overlap", overlap, "length")
    if work.said.get("shape") in ("round", "strip"):
        entries.append({"path": "patch.shape", "text": work.said["shape"]})
    glue = work.glue()
    for key, path in (("shear_modulus", "shear_modulus"), ("thickness", "thickness"), ("shear_strength", "shear_strength"), ("peel_strength", "peel_strength")):
        put(f"adhesive.{path}", glue.get(key), "length" if key == "thickness" else "stress")
    put("adhesive.poisson", glue.get("nu"))
    put("panel.length", work.one("panel.length"), "length")
    put("panel.width", work.one("panel.width") or (work.one("load.width") if work.one("load.force") is not None else None), "length")
    load = work.pull()
    put("applied.load", None if load is None else work.sign * load, "N")
    if work.said["library"].get("glue") and "glue.thickness" not in work.values and "thickness" in glue:
        work.note("glue", "bondline_as_tested", f"The words give no glue thickness. I take {work.write(glue['thickness'], 'length')}, the bond line of the published test.")
    if not external and lengths and work.steps and work.steps > 1:
        ledges = work.steps - 1
        whole = work.count("laminate") is not None and work.per is not None and work.steps * work.per >= work.count("laminate")
        deepest = "The deepest step is the opening the cut leaves right through the laminate" if whole else "The deepest step is the floor of the cut"
        work.note("taper", "floor_is_a_step", f"{deepest}, as wide as the damage, so {work.steps} steps make {ledges} {'ledge' if ledges == 1 else 'ledges'} on each side.")
    _left_out(work, glue, scarf=False)

    wants, strength = _wants(asks), "shear_strength" in glue
    stated = tuple(Stated(**entry) for entry in entries)
    if wants and wants <= {"size"}:  # a size needs no material, no glue and no load
        out.missing = [words for words, there in (("the hole's diameter" if external else "the diameter of the damage, at the deepest cut", damage is not None),
                                                  ("the number of steps", work.steps), ("the length of each step", lengths or work.steps == 1),
                                                  ("how far the shortest patch plies reach past the hole's edge", not external or overlap is not None)) if not there]
        if not out.missing:
            ledges = Decimal(0) if work.steps == 1 else sum(lengths[: work.steps - 1]) if len(lengths) > 1 else lengths[0] * (work.steps - 1)
            unit, size = work.units["length"]
            out.table = {"size_only": _number((damage + 2 * (ledges + (overlap or 0))) / size), "unit": unit}
        return
    lacking: list[str] = []
    try:
        table = describe_repair({}, stated)
    except MissingRepairValues as need:
        lacking, table = list(need.missing), None
    if external and "patch.layup" not in {entry["path"] for entry in entries} and any(words.startswith("the patch's layup") for words in lacking) and (count := work.count("patch")):
        lacking = [f"the angles of the patch's {count} plies, from the one on the laminate upward" if words.startswith("the patch's layup") else words for words in lacking]
    if external and work.count("patch") is None and work.per:  # the patch's plies give the number of steps
        lacking = [words for words in lacking if words != "the number of steps"]
    missing = _also_needed(lacking, wants, load is not None, strength)
    if load is None and any(n.code == "force_no_width" for n in work.notes):
        missing = [words for words in missing if words != A_LOAD]
    if any(n.code == "whose_overlap" for n in work.notes):
        missing = [words for words in missing if not words.startswith("how far the shortest")]
    if any(n.code in ("steps_do_not_fit", "depth_not_plies") for n in work.notes):
        missing = [words for words in missing if not words.startswith(("the number of steps", "the number of plies in each"))]
    if any(n.code == "young_alone" for n in work.notes):
        missing = [words for words in missing if words != "the adhesive's shear modulus"]
    if missing or table is None:
        out.missing = missing
        return
    repair, applied = repair_from_dict(table)
    repair_report(repair, table["units"], applied)
    out.table = table


def _looked_for(work: _Work, out: Case, asks: list[dict[str, Any]], lengths: list[Decimal], overlap: Decimal | None) -> tuple[list[Decimal], Decimal | None]:
    """The size a message asks for and so does not state. Where nothing else is asked, it is looked for between once and sixty times the height it
    carries, and the table starts from the middle of that; asked beside another question it is a value that question lacks."""
    if not asks or any(one["what"] != "needed_size" or one.get("cases") for one in asks):
        return lengths, overlap
    find, ply = asks[0].get("find"), work.ply("patch") or work.ply("laminate")
    if ply is None or not work.per or not work.steps:
        return lengths, overlap
    if not lengths and work.steps > 1 and find in ("step_length", "none"):
        lengths, height, name = [30 * ply * work.per], ply * work.per, "step_length"
    elif overlap is None and work.kind == "external" and "patch.overlap" not in work.values and find in ("overlap", "none"):
        height = ply * work.per * work.steps
        overlap, name = 30 * height, "patch_overlap"
        lengths = [overlap] if work.steps == 1 else lengths
    else:
        return lengths, overlap
    size = work.units["length"][1]
    out.looked = (name, _number(height / size), _number(60 * height / size))
    work.note("taper" if name == "step_length" else "patch", "looked_for", f"The message asks for this size, so I look for it between {work.write(height, 'length')} and {work.write(60 * height, 'length')}.", "read")
    return lengths, overlap


def _material(work: _Work, table: str, source: str, thick: Decimal | None, put: Any, entries: list[dict[str, Any]]) -> None:
    """A member's material as the engine takes one: the library's, a ply's constants, or one modulus with its Poisson's ratio."""
    record, held = work.library(source), work.constants(source)
    if record and "E1" not in held and "E" not in held:
        entries.append({"path": f"{table}.library", "text": record})
        listed = library_material(record).ply_thickness_m
        if thick is not None and (listed is None or abs(float(thick) / listed - 1) > 1e-6):
            put(f"{table}.ply_thickness", thick, "length")
        return
    if work.isotropic(source):
        put(f"{table}.E", held["E"], "stress")
        put(f"{table}.nu", held.get("nu"))
        if "nu" not in held:
            entries[:] = [entry for entry in entries if entry["path"] != f"{table}.E"]
            work.note(FIELD[source], "no_poisson", f"The words give the {source}'s modulus. What is its Poisson's ratio?", "missing")
    else:
        for key, kind in (_PLY | _THROUGH).items():
            put(f"{table}.{key}", held.get(key), kind)
        name = work.said["names"].get(source) or work.said["names"].get("both")
        if name and "E1" in held:
            entries.append({"path": f"{table}.name", "text": name[:80]})
    put(f"{table}.ply_thickness", thick, "length")


def _left_out(work: _Work, glue: dict[str, Decimal], scarf: bool) -> None:
    """What was read and this calculation has no place for, said on the card."""
    if scarf:
        if "cover" in work.said["layups"] or any(key.startswith("cover.") for key in work.values):
            work.note("cover", "not_in_scarf", "The scarf's hand calculation leaves cover plies out, so what it gives is for the repair without them.")
        return
    if "plastic_strain" in glue:
        work.note("glue", "plastic_not_used", "The hand calculation of steps stops where the glue first yields, so the strain past that is not used.")
    if any(f"load.{key}" in work.values for key in ("cure", "service", "change")) or any(key.split(".")[1].startswith("alpha") for key in work.values):
        work.note("loads", "temperature_not_used", "The hand calculation of a stepped patch leaves the temperature and the thermal expansions out.")
    if any(f"{member}.{key}" in work.values for member in ("laminate", "patch", "cover", "both") for key in (*_STRENGTHS, "strength", "compressive_strength")):
        work.note("laminate", "strengths_not_used", "The hand calculation of steps holds the glue to its strength, not the plies, so the plies' strengths are not used.")


# ----------------------------------------------------------------------------------------------- a flush scarf

def _scarf(work: _Work, out: Case, asks: list[dict[str, Any]]) -> None:
    entries, wants = out.entries, _wants(asks)

    def put(path: str, value: Any, kind: str | None = None) -> None:
        if value is not None:
            unit, size = work.units[kind] if kind else (None, Decimal(1))
            entries.append({"path": path, "value": _number(value / size) if isinstance(value, Decimal) else value, "unit": unit})

    def expansions(member: str, held: dict[str, Decimal]) -> None:
        for key, name in (("alpha", "thermal_expansion"), ("alpha1", "alpha1"), ("alpha2", "alpha2")):
            if key in held:
                entries.append({"path": f"{member}.{name}", "value": _number(held[key]), "unit": "1/degC"})

    put("units", work.said["units"])
    for member in ("laminate", "patch"):
        own = work.own_material(member)
        plies = work.plies(member) if member == "laminate" or work.said["layups"].get("patch") else None
        if member == "patch" and not own and plies is None:
            work.note("patch", "patch_as_removed", "The words give the patch nothing of its own, so it is the plies removed, put back." if not work.said["same"].get("patch")
                      else "The patch is the plies removed, put back.", "read" if work.said["same"].get("patch") else "assumed")
            continue
        source = member if member == "laminate" or own else "laminate"
        held, record, thick = work.constants(source), work.library(source), work.ply(member)
        if plies is not None or not ("E" in held and "E1" not in held):
            if plies is not None:
                removed = work.one("taper.plies_removed")
                if member == "patch" and removed is not None and len(plies) == work.count("laminate") and removed < len(plies):
                    plies = plies[len(plies) - int(removed):]
                put(f"{member}.layup", "[" + "/".join(f"{angle:g}" for angle in plies) + "]")
            if member == "patch" and not own:
                continue
            expansions(member, held)
            if record and "E1" not in held:
                put(f"{member}.library", record)
                listed = library_material(record).ply_thickness_m
                if thick is not None and (listed is None or abs(float(thick) / listed - 1) > 1e-6):
                    put(f"{member}.ply_thickness", thick, "length")
                continue
            for key in ("E1", "E2", "G12"):
                put(f"{member}.{key}", held.get(key), "stress")
            put(f"{member}.nu12", held.get("nu12"))
            for key, name in _STRENGTHS.items():
                put(f"{member}.{name}", held.get(key), "stress")
            put(f"{member}.ply_thickness", thick, "length")
        else:
            put(f"{member}.modulus", held.get("E"), "stress")
            put(f"{member}.tension_strength", held.get("strength") or held.get("Xt"), "stress")
            put(f"{member}.compression_strength", held.get("compressive_strength") or held.get("Xc"), "stress")
            expansions(member, held)
            whole = work.of(member, "thickness") if f"{member}.thickness" in work.values or member == "laminate" else None
            put(f"{member}.thickness", whole if whole is not None else work.thickness() if member == "laminate" else None, "length")
    find = any(one["what"] == "needed_size" and one.get("find") not in ("bondline", "cover_overlap") for one in asks) and not any(f"taper.{key}" in work.values for key in ("slope", "angle", "taper_length", "length_per_ply"))
    slope, angle, each = work.one("taper.slope"), work.one("taper.angle"), work.one("taper.length_per_ply")
    length = work.one("taper.taper_length")
    depth, removed, damage = work.one("taper.depth"), work.one("taper.plies_removed"), work.damage()
    outer = work.one("patch.outer_diameter")
    if length is None and slope is None and angle is None and each is None and outer is not None and damage is not None and outer > damage:
        length = (outer - damage) / 2
        work.note("taper", "length_from_size", f"A cut {work.write(outer, 'length')} across at the top and {work.write(damage, 'length')} at the bottom is {work.write(length, 'length')} long on each side.", "read")
    if find and length is None:
        put("scarf.find", "length")
    elif slope is not None:
        put("scarf.slope", slope)
    elif angle is not None:
        put("scarf.angle", angle)
    elif length is not None:
        put("scarf.length", length, "length")
    elif each is not None:
        put("scarf.length_per_ply", each, "length")
    whole = work.thickness()
    if removed is not None and (count := work.count("laminate")) and removed < count:
        put("scarf.plies_removed", int(removed))
    elif depth is not None and (whole is None or depth < whole * Decimal("0.999")):
        put("scarf.depth", depth, "length")
    elif removed is None and depth is None:
        if work.said.get("through") is None:
            work.note("taper", "whole_depth", "The words do not say how deep the scarf goes. I take it through the whole laminate.")
        elif work.said["through"] is False:
            work.note("taper", "depth_missing", "The scarf goes part of the way through. How deep, or how many plies?", "missing")
    put("damage.length", damage, "length")
    glue = work.glue()
    for key in ("shear_modulus", "thickness", "shear_strength"):
        put(f"adhesive.{key}", glue.get(key), "length" if key == "thickness" else "stress")
    put("adhesive.plastic_strain", glue.get("plastic_strain"))
    for key in ("cure", "service", "change"):
        if (value := work.one(f"load.{key}")) is not None and not (key == "change" and {"load.cure", "load.service"} <= set(work.values)):
            entries.append({"path": f"temperature.{key}", "value": _number(value), "unit": "degC"})
    load = work.pull()
    if load is not None:
        put("applied.load", load, "N")
    if work.said.get("sense"):
        put("applied.direction", work.said["sense"])
    if out.factor > 1:
        put("safety.factor", _d(out.factor))
    _left_out(work, glue, scarf=True)
    if wants and wants <= {"size"} and damage is not None and (length is not None or slope is not None and whole is not None):
        run = length if length is not None else slope * (depth if depth is not None else whole)
        unit, size = work.units["length"]
        out.table = {"size_only": _number((damage + 2 * run) / size), "unit": unit}
        return
    table = describe_scarf(None, entries)
    if table.get("temperature") and not any(f"{member}.{key}" in work.values for member in ("laminate", "patch", "both") for key in ("alpha", "alpha1", "alpha2")) \
            and any("thermal expansion" in words for words in scarf_left(table)):  # temperatures alone give no strain: with no expansion said at all, the rest is worked and the gap is told
        entries[:] = [entry for entry in entries if not entry["path"].startswith("temperature.")]
        table = describe_scarf(None, entries)
        out.left_out = "The strain left by the change of temperature is not in it, because no thermal expansion is stated."
        work.note("loads", "temperature_left_out", "The words give temperatures and no thermal expansion, so the strain the change of temperature leaves in the glue is not worked. "
                  "To have it in, state the expansion of the laminate and of the patch along the load.")
    strength = "shear_strength" in glue
    missing = _also_needed(scarf_left(table), wants, load is not None, strength)
    if load is None and any(n.code == "force_no_width" for n in work.notes):
        missing = [words for words in missing if words != A_LOAD]
    if any(n.code == "young_alone" for n in work.notes):
        missing = [words for words in missing if words != "the adhesive's shear modulus"]
    if missing:
        out.missing = missing
        return
    scarf_report(Scarf(table))
    out.table = table


# ----------------------------------------------------------------------------------------------- the answers

# said with a scarf's loads, never folded away, as its own page says it (ADR-0243 amendment 5)
UPPER_ESTIMATE = "Treat a scarf's load as an upper estimate, and do not use it as the load the repair may carry: against published tests, the load worked was above the tested load every time."


def _entry(words: str, name: str = "", value: float | None = None, unit: str = "") -> dict[str, Any]:
    return {"words": words, "name": name, "value": value, "unit": unit}


NO_PEEL = "The hand calculation gives the glue's shear and not its peel, so there is no peel stress yet: the solved slice gives it."
FIRST_BY_HAND = "Only the glue's shear is worked by hand, so I cannot say yet whether peel or a ply comes first: the solved slice compares them."


def answers(said: dict[str, Any], asks: list[dict[str, Any]]) -> dict[str, Any]:
    """Every question in the order asked, each with the case it is of, its value or the sentence that says why it has none; or what is still
    missing. The repair as it was described is worked once, and each case a question names on its own from it."""
    base = case(said, asks)
    out: dict[str, Any] = {"kind": base.kind, "missing": base.missing, "problem": base.problem, "answers": [], "limits": [], "caution": "", "cases": 1}
    if base.missing or base.problem or base.table is None:
        return out
    for n, one in enumerate(asks, start=1):
        for changes in one.get("cases") or [[]]:
            held = base
            if changes:
                out["cases"] += 1
                held = case(changed(said, changes), [one])
            lead = f"With {', '.join(one['words'] for one in changes)}: " if changes else ""
            if held.problem or held.missing or held.table is None:
                why = held.problem or f"it still needs {'; '.join(held.missing)}"
                made = _entry(f"this repair cannot be worked, {why[:1].lower()}{why[1:].rstrip('.')}." if lead else f"This repair cannot be worked: {why}")
            else:
                answer = _scarf_answer if held.kind == "scarf" else _stepped_answer
                made = answer(held, one)
                if changes and base.kind == held.kind and made["value"] is not None and made["words"] == answer(base, one)["words"]:  # said, so that it does not read as a change left out
                    hole = held.kind != "scarf" and all(change["key"] in ("damage.diameter", "damage.radius", "damage.length") for change in changes)
                    made = made | {"words": f"{made['words']} That is the same as without the change" + (
                        ": the hand calculation follows one strip along the load, and the hole's size is not in it." if hole else ".")}
                if made["value"] is not None and one["what"] not in ("size", "stiffness_match") and not out["caution"]:
                    out["caution"] = UPPER_ESTIMATE if held.kind == "scarf" else NOT_A_STRENGTH
                aside = held.left_out or _warmth(held)
                if aside and made["value"] is not None and one["what"] != "size":
                    made = made | {"words": f"{made['words']} {aside}"}
                for words in _limits(held):
                    if words.partition(":")[0] not in {one.partition(":")[0] for one in out["limits"]}:  # a limit is said once, with the repair as it stands
                        out["limits"].append(words)
            if made["value"] is not None and not math.isfinite(made["value"]):
                made = _entry("The calculation gives no number for these sizes, so there is none to give.")
            words = made["words"]
            out["answers"].append({"n": n, "what": one["what"], "quote": one["quote"], **made, "words": f"{lead}{words[:1].lower() if lead else words[:1]}{words[1:]}"})
    return out


def _warmth(held: Case) -> str:
    """What an answer of a scarf says where the strain of a change of temperature is in its number."""
    if held.kind != "scarf" or "size_only" in held.table:
        return ""
    scarf = Scarf(held.table)
    if not scarf.change_k or scarf.shrinks_alike:
        return ""
    cure = "from the cure" if "cure" in held.table.get("temperature", {}) else ""
    return f"The strain left by {'cooling' if scarf.change_k < 0 else 'warming'} {shown(abs(scarf.change_k))} °C{' ' + cure if cure else ''} is in it."


def _limits(held: Case) -> list[str]:
    if "size_only" in held.table:
        return []
    if held.kind == "scarf":
        report = scarf_report(Scarf(held.table))
        listed = "; ".join(report["not_checked"])
        if held.left_out:  # the engine was given no temperature, and the message gave one
            listed = listed.replace("no temperature is stated", "no thermal expansion is stated")
        return [*report["assumptions"], f"Not checked: {listed}."]
    repair, load = repair_from_dict(held.table)
    report = repair_report(repair, held.table["units"], load)
    return list(report.get("not_checked", []))


def _signed(value: float) -> str:
    return f"{'+' if value >= 0 else '−'}{abs(value):.2f}"


def _at_the_load(limit: float, load: float, factor: float, force: str) -> str:
    """Said with the load at which the glue first yields, wherever the message states a load that is past it."""
    if abs(load) * factor <= limit * (1 + 1e-6):
        return ""
    by = "" if factor == 1 else f" times the factor of safety of {factor:g}"
    return f" The {shown(abs(load))} {force} stated{by} is past that, so the glue has yielded there."


def _nothing(one: dict[str, Any]) -> dict[str, Any]:
    return _entry(f"The repair's calculations have no answer for “{one['quote'].strip()}”, so I give none.")


def _stepped_answer(held: Case, one: dict[str, Any]) -> dict[str, Any]:
    table, what, factor = held.table, one["what"], held.factor
    if "size_only" in table:
        return _entry(f"The patch is {shown(table['size_only'])} {table['unit']} across.", "across", table["size_only"], table["unit"])
    repair, load_si = repair_from_dict(table)
    report = repair_report(repair, table["units"], load_si)
    units, lap = report["units"], report["lap"]
    answer = lap.get("answer") or lap
    limit, load = answer.get("elastic_limit_load"), lap.get("load")
    force, stress = units["force"], units["stress"]
    limit = None if limit is None else abs(limit)
    by = "" if factor == 1 else f" times the factor of safety of {factor:g}"
    at_load = "" if limit is None or not load else _at_the_load(limit, load, factor, force)
    if what in ("margin", "holds") and limit is not None and load:
        kept = factored(limit, load, factor)
        words = f"the glue starts to yield in shear at {shown(limit)} {force}, against the {shown(abs(load))} {force} asked{by}."
        if what == "margin":
            return _entry(f"The margin is {_signed(kept['margin'])} on the glue's first yield: {words}", "margin", kept["margin"])
        return _entry(f"{'Yes, the glue stays elastic' if kept['kept'] else 'No, the glue does not stay elastic'}: {words}", "margin", kept["margin"])
    if what in ("load_carried", "elastic_limit_load") and limit is not None:
        allows = "" if factor == 1 else f" With the factor of safety of {factor:g} that allows {shown(limit / factor)} {force}."
        said = "The glue starts to yield in shear at" if what == "elastic_limit_load" else "By hand, the repair can be followed up to where its glue starts to yield in shear,"
        return _entry(f"{said} {shown(limit)} {force}.{allows}{at_load}", "elastic limit load", limit, force)
    if what == "first_failure":
        return _entry(FIRST_BY_HAND + ("" if limit is None else f" The glue starts to yield in shear at {shown(limit)} {force}.{at_load}"), "elastic limit load", limit, force)
    if what == "bond_shear" and lap.get("answer"):
        peak = answer["peak_shear"]
        name = lap["steps"][peak["step"] - 1]["name"]
        return _entry(f"The largest shear stress in the glue is {shown(abs(peak['value']))} {stress}, in {name[:1].lower()}{name[1:]}.", "largest shear stress", abs(peak["value"]), stress)
    if what == "peel":
        return _entry(NO_PEEL)
    if what == "size":
        across = report["sizes"]["repair_diameter"]
        return _entry(f"The repair is {shown(across)} {units['length']} across.", "across", across, units["length"])
    if what == "stiffness_match":
        found = next((c for c in repair_standing(repair, table["units"], load_si)["checks"] if c["name"] == "stiffness balance"), None)
        return _nothing(one) if found is None else _entry(found["says"])
    if what == "share_of_undamaged":
        return _entry("The hand calculation of a stepped patch works the glue alone, so the undamaged laminate's strength is not worked and there is no share of it to give.")
    if held.looked is not None and what == "needed_size":
        one = {**one, "find": next(key for key, name in FINDS.items() if name == held.looked[0])}
    if what in ("needed_size", "advice") and (find := FINDS.get(one.get("find") or "", None if what == "needed_size" and one.get("find") not in ("none", None) else "step_length")):
        try:
            range_ = {} if held.looked is None else {"start": held.looked[1], "end": held.looked[2]}
            found = sweep_repair(table, RepairSweep(quantity=find, **range_, load=None if load is None else abs(load), factor=None if factor == 1 else factor))
        except RepairError as refused:
            return _entry(f"No {find.replace('_', ' ')} can be worked: {refused}")
        pick = None if found["pick"] is None else found["rows"][found["pick"]]
        return _entry(" ".join(found["answer"]) or " ".join(found["words"]), find.replace("_", " "), None if pick is None else pick["value"], found["quantity"]["unit"])
    if what == "reliability":
        return _reliable(repair_standing(repair, table["units"], load_si)["checks"])
    return _nothing(one)


def _reliable(checks: list[dict[str, Any]]) -> dict[str, Any]:
    odd = [c["says"] for c in checks if c["verdict"] == "warn"]
    return _entry("What to weigh before you rely on it: " + " ".join(odd) if odd else "The checks of the hand calculation find nothing against it. " + NOT_A_STRENGTH)


_FAILS = {"bond": "the glue fails", "laminate": "the laminate", "patch": "the patch"}


def _scarf_answer(held: Case, one: dict[str, Any]) -> dict[str, Any]:
    table, what, factor = held.table, one["what"], held.factor
    if "size_only" in table:
        return _entry(f"The cut is {shown(table['size_only'])} {table['unit']} across at the top.", "across", table["size_only"], table["unit"])
    report = scarf_report(Scarf(table))
    system = _UNITS[table["units"]]
    force, length_unit, stress_unit = system["N"][0], system["length"][0], {"mm-MPa": "MPa", "US": "ksi"}[table["units"]]
    strong, load = report["strength"], report["load"]
    by = "" if factor == 1 else f" times the factor of safety of {factor:g}"
    if strong:
        elastic = report["bond"]["failure"] is None
        first = ("the glue reaches its elastic limit" if elastic else "the glue fails") if strong["first"] == "bond" else f"{_FAILS[strong['first']]} reaches its strength"
        against = f"the repair carries {shown(strong['load'])} {force}, where {first} first"
        unheld = [side for side, row in report["adherends"].items() if row is None]
        but = "" if not unheld else f" The {unheld[0]}'s own strength is not stated, so it is not checked." if len(unheld) == 1 else \
            " The laminate's and the patch's own strengths are not stated, so they are not checked."
        if what in ("margin", "holds") and load:
            margin = strong.get("margin", strong["load"] / load / factor - 1)
            words = f"{against}, against the {shown(load)} {force} asked{by}.{but}"
            if what == "margin":
                return _entry(f"The margin is {_signed(margin)}: {words}", "margin", margin)
            return _entry(f"{'No' if margin < -1e-6 else 'Yes, as far as it is checked' if unheld else 'Yes'}: {words}", "margin", margin)
        if what in ("load_carried", "first_failure"):
            allows = "" if factor == 1 else f" With the factor of safety of {factor:g} that allows {shown(strong['load'] / factor)} {force}."
            short = f" That is less than the {shown(load)} {force} stated{by}." if load and strong["load"] < load * factor * (1 - 1e-6) else ""
            return _entry(f"{against[:1].upper()}{against[1:]}.{allows}{short}{but}", "load carried", strong["load"], force)
        if what == "elastic_limit_load":
            limit = report["bond"]["elastic_limit"]
            return _entry(f"The glue reaches its elastic limit at {shown(limit)} {force}.{_at_the_load(limit, load, factor, force) if load else ''}", "elastic limit load", limit, force)
        if what == "share_of_undamaged":
            share = strong["of_undamaged"]
            return _entry("The laminate's own strength is not stated, so there is no undamaged strength to take a share of." if share is None else
                          f"The repair carries {share * 100:.0f} % of what the undamaged laminate carries.", "share of undamaged", share)
    if what == "bond_shear" and load and report["along"]:
        top = report["along"]["peak"]["shear_stress"]
        return _entry(f"The largest shear stress in the glue is {shown(top)} {stress_unit}.", "largest shear stress", top, stress_unit)
    if what == "peel":
        return _entry("The scarf's hand calculation gives the average pull across the bond and not its peak, so there is no peel stress to give.")
    if what in ("needed_size", "size"):
        shape, need = report["shape"], report["lengths"].get("whole")
        if what == "size":
            return _entry(f"The scarf is {shown(shape['length'])} {length_unit} long on each side.", "scarf length", shape["length"], length_unit)
        if load and need:
            return _entry(f"The scarf has to be {shown(need['length'])} {length_unit} long, {shown(need['slope'])} to 1, to carry {shown(load)} {force}{by}.", "scarf length", need["length"], length_unit)
        if load:
            return _entry(f"No scarf length carries {shown(load)} {force}{by}: the laminate or the patch reaches its strength first.")
    if what == "reliability":
        return _entry("It is an estimate by hand, not a test: " + "; ".join(report["not_checked"][:4]) + " are not in it.")
    return _nothing(one)


def field_of(words: str) -> str:
    """The card's field a missing value belongs to, from the engine's words for it."""
    for name, pattern in (("glue", r"^the adhesive's"), ("cover", r"cover"), ("taper", r"steps?\b|^the scarf's|^the number of plies in"), ("patch", r"^the patch's|shortest patch plies|the patch's \d+ plies"),
                          ("laminate", r"^the laminate's"), ("damage", r"hole|damage")):
        if re.search(pattern, words):
            return name
    return "loads"

