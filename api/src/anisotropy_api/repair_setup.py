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
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

import numpy as np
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
        "advice", "reliability", "average_shear", "compare", "other")
NEEDS_LOAD = frozenset({"margin", "holds", "bond_shear", "average_shear", "needed_size"})
NEEDS_STRENGTH = frozenset({"margin", "holds", "load_carried", "elastic_limit_load", "first_failure", "share_of_undamaged", "needed_size"})
A_LOAD, A_STRENGTH = "the load the repair has to carry", "the adhesive's shear strength"
# questions the hand calculation has the same answer to whatever the repair's values are, so none is asked for on their account
SAID_AT_ONCE = {"stepped": frozenset({"share_of_undamaged", "peel", "other"}), "scarf": frozenset({"peel", "other"})}
# one thing said in ways that can disagree; the engineer's pick is the way that is kept, under "agree_" and the name here
AGREE = {"damage": ("damage.diameter", "damage.radius"), "glue": ("glue.shear_modulus", "glue.E"), "load": ("load.force_per_width", "load.force", "load.stress", "load.strain"),
         "taper": ("taper.slope", "taper.angle", "taper.taper_length", "taper.length_per_ply"), "depth": ("taper.plies_removed", "taper.depth"),
         "patch_size": ("patch.first_overlap", "patch.whole_overlap", "patch.outer_diameter", "taper.step_length"),
         **{of: (f"{of}.ply_thickness", f"{of}.thickness") for of in ("laminate", "patch", "both")}}
USUAL_NU = Decimal("0.3")  # taken, and said, where one modulus is given with no Poisson's ratio: over 0.05 to 0.5 it moves a stepped patch's load by a few percent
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
    thin_step: bool = False  # the glue is as thick as a step: its thickness and modulus in the table are scaled together
    left_out: str = ""  # what the words name and the answers are without, said with each of them
    factor: float = 1.0
    waits: list[str] = field(default_factory=list)  # what a note of its own asks for already
    stood_in: bool = False  # the table holds a size that is not stated and that the answer does not depend on, so it is no repair to keep
    width: float | None = None  # the width a total force acts on, SI
    strain: float | None = None  # the laminate's stiffness along the load, SI, where the message gives the load as a strain
    beside: list[dict[str, Any]] = field(default_factory=list)  # every question of the message, so that one answer does not repeat another
    looked: tuple[str, float, float] | None = None  # the size a question asks for and the range it is looked for in, where the words give no size of it


def whole_repair(table: dict[str, Any] | None) -> bool:
    """Whether a table is a repair the engine's tools take, and not only the sizes or the average shear that were asked for."""
    return table is not None and not {"size_only", "average"} & set(table)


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


def settled(said: dict[str, Any]) -> dict[str, Any]:
    """What was said, less the ways of saying a thing that the engineer has put aside for another."""
    drop = [key for name, keys in AGREE.items() if (pick := said["choices"].get(f"agree_{name}")) in keys for key in keys if key != pick]
    if said["choices"].get("agree_patch_size") == "taper.step_length":  # the steps stand, and with them the shortest plies' reach
        drop = [key for key in drop if key != "patch.first_overlap"]
    elif said["choices"].get("agree_patch_size") in ("patch.outer_diameter", "patch.whole_overlap"):
        drop = [key for key in drop if key != "taper.step_length" or "patch.first_overlap" not in said["values"]]
    return {**said, "values": {key: value for key, value in said["values"].items() if key not in drop}} if drop else said


class _Work:
    """The values the engine takes, worked out of what was said by arithmetic alone, with a note for each step the words do not state."""

    def __init__(self, said: dict[str, Any]):
        said = settled(said)
        self.said, self.values, self.kind = said, said["values"], said["kind"]
        self.last: Decimal | None = None  # the innermost length of a list that holds one for each step
        self.units = _UNITS[said["units"]]
        self.notes: list[Note] = []
        self.steps: int | None = None
        self.per: int | None = None
        self.even_steps: int | None = None  # steps of a laminate told by one modulus, each as deep as the next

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
        if member == "laminate" and self.even_steps:
            return self.even_steps
        said = self.of(member, "plies")
        if said is None and (whole := self.of(member, "thickness")) is not None and (ply := self.of(member, "ply_thickness")) and abs(whole / ply - round(whole / ply)) <= COUNT_NEAR:
            return round(whole / ply)
        return None if said is None else int(said)

    def ply(self, member: str) -> Decimal | None:
        """One ply's thickness: said, or the member's own over its plies, or the library's."""
        own = self.of(member, "ply_thickness")
        if own is not None:
            return own
        whole, count = self.of(member, "thickness"), self.count(member)
        if whole is None and member == "laminate" and count:
            whole = self.through_run()
        if whole is not None and count:
            return whole / count
        if whole is not None and member != "laminate" and self.even_steps and not self.own_material(member):
            return whole / self.even_steps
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
        if not of and steps is not None and steps > 1 and per is None and self.isotropic("laminate") and self.of("laminate", "thickness") is not None and self.count("laminate") is None \
                and self.said.get("through") is not False and not any(f"taper.{key}" in self.values for key in ("depth", "plies_removed")):
            self.even_steps = int(steps)
            self.note("taper", "even_steps", f"The words give the laminate as one material and no plies, so I take the {count_words(int(steps))} steps as equally deep.")
        total = self.count("patch") if of else self.removed()
        if total is None and of and self.isotropic("patch"):
            total = 1 if steps is None else int(steps * (per or 1))
        listed = len(self.values.get("taper.step_length", []))
        if listed > 1 and steps is None and total:  # a length for each step, or for each ledge between two
            fits = [n for n in (listed, listed + 1) if total % n == 0 and per in (None, total // n)]
            if fits:
                steps = Decimal(fits[0])
                self.note("taper", "steps_listed", f"{count_words(listed).capitalize()} step lengths are listed, so I take {count_words(fits[0])} steps of {total // fits[0]} "
                          f"{'ply' if total == fits[0] else 'plies'}.")
        if per is None and steps is None:
            stepped = self.said.get("cut") == "steps" or any(f"taper.{key}" in self.values for key in ("step_length", "length_per_ply"))
            if of and not stepped:
                if total is not None:
                    self.steps, self.per = 1, total
                    self.note("taper", "one_edge", "The words give no steps, so all the patch's plies end at one edge." if total > 1 else "The patch is one piece, so it ends at one edge.")
                else:
                    self.steps = 1
                    self.note("taper", "one_edge", "The words give no steps, so I take the patch as ending at one edge.")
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
                    self.note("taper", "steps_do_not_fit", f"{total} plies do not make whole steps of {self.per}. How many plies end at each step?", "missing")
                else:
                    self.steps = total // self.per
            elif self.per is None and self.steps:
                if total % self.steps:
                    self.note("taper", "steps_do_not_fit", f"{total} plies do not make {count_words(self.steps)} equal steps. How many plies end at each step?", "missing")
                else:
                    self.per = total // self.steps
            elif self.steps and self.per and self.steps * self.per != total:
                self.note("taper", "steps_do_not_fit", f"{count_words(self.steps).capitalize()} steps of {self.per} are {self.steps * self.per} plies, and the "
                          f"{'patch' if of else 'cut'} has {total}. Which is right?", "missing")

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
                self.note("taper", "depth_not_plies", f"A cut {self.write(depth, 'length')} deep is {float(exact):.2f} plies of {self.write(ply, 'length')}. How many plies are removed?", "missing")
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
        if len(held) > 1:
            held = held[::-1] if self.said.get("steps_from") == "inside" else held
            if self.steps == len(held):  # the innermost step's own length is no ledge
                self.last, held = held[-1], held[:-1]
                own = self.write(self.last, "length")
                if self.kind == "external":
                    first = self.one("patch.first_overlap")
                    if first is None:
                        self.note("patch", "innermost_length", f"A length is listed for each step, so the innermost, {own}, is how far the shortest plies reach past the hole's edge.")
                    elif abs(first / self.last - 1) > COUNT_NEAR:
                        self.note("taper", "lengths_and_steps", f"The list gives the innermost step {own}, and the shortest plies are said to reach {self.write(first, 'length')} past the hole's edge. Which is right?", "missing")
                else:
                    self.note("taper", "innermost_length", f"A length is listed for each step. The deepest, {own}, is the bottom of the cut, not a ledge between two steps.")
            elif self.steps and len(held) != self.steps - 1:
                self.note("taper", "lengths_and_steps", f"The words list {len(held)} step lengths for {count_words(self.steps)} steps. Which length has each step?", "missing")
            return held
        if held:
            return held
        each, slope = self.one("taper.length_per_ply"), self.slope()
        if self.per and each is not None:
            return [each * self.per]
        ply = self.ply("patch") or self.ply("laminate")
        if self.per and slope is not None and ply is not None:
            length = slope * ply * self.per
            self.note("taper", "step_from_slope", f"A taper of {shown(float(slope))} to 1 over {self.write(ply * self.per, 'length')} makes each step {self.write(length, 'length')} long.")
            return [length]
        whole, first, run = self.one("patch.whole_overlap"), self.one("patch.first_overlap"), self.one("taper.taper_length")
        if self.kind == "external" and whole is not None and first is not None and self.steps and self.steps > 1 and whole > first:
            length = (whole - first) / (self.steps - 1)
            self.note("taper", "step_from_reach", f"From {self.write(first, 'length')} to {self.write(whole, 'length')} past the hole's edge over {self.steps} steps makes each ledge {self.write(length, 'length')} long.", "read")
            return [length]
        if run is not None and self.steps and self.steps > 1:
            shares = self.steps - 1 if self.kind == "external" else self.steps
            self.note("taper", "step_from_run", f"I share the taper's {self.write(run, 'length')} evenly over {shares} {'ledge' if shares == 1 else 'ledges' if self.kind == 'external' else 'steps'}, {self.write(run / shares, 'length')} each.")
            return [run / shares]
        outer = self.one("patch.outer_diameter")
        damage = self.damage() if outer is not None else None
        if outer is not None and damage is not None and self.steps and self.steps > 1:
            past = self.one("patch.first_overlap") if self.kind == "external" else Decimal(0)
            if self.kind == "flush":  # the widths leave open whether the innermost of the steps is a ledge or the bottom of the cut
                run = (outer - damage) / 2
                fewer, all_ = run / (self.steps - 1), run / self.steps
                pick = self.said["choices"].get("ledges")
                if run > 0 and pick in ("fewer", "all"):
                    length = fewer if pick == "fewer" else all_
                    self.note("taper", "step_from_size", f"A cut {self.write(outer, 'length')} across at the top and {self.write(damage, 'length')} at the bottom makes each step {self.write(length, 'length')} long.", "read")
                    return [length]
                if run > 0:
                    self.note("taper", "ledges", f"The cut is {self.write(outer, 'length')} across at the top and {self.write(damage, 'length')} at the bottom, {self.write(run, 'length')} on each side. How long is each of the {self.steps} steps, {self.write(fewer, 'length')} or {self.write(all_, 'length')}?", "check",
                              ("ledges", (("fewer", f"{self.write(fewer, 'length')}: the last step is the bottom of the cut"), ("all", f"{self.write(all_, 'length')}: every step is a ledge"))))
                return []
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
        if diameter is None and radius is None:
            outer, whole = self.one("patch.outer_diameter"), self.one("patch.whole_overlap") or (self.one("patch.overlap") if self.steps == 1 else None)
            if outer is not None and whole is not None and outer > 2 * whole:
                self.note("damage", "damage_from_patch", f"A patch {self.write(outer, 'length')} across that reaches {self.write(whole, 'length')} past the edge leaves a hole {self.write(outer - 2 * whole, 'length')} across.", "read")
                return outer - 2 * whole
            if self.last is not None and self.kind == "flush":
                self.note("damage", "damage_from_deepest", f"The bottom of the cut is not stated, so I take the deepest step's {self.write(self.last, 'length')} as its length on each side of the middle.")
                return 2 * self.last
            return None
        return diameter if diameter is not None else 2 * radius

    def overlap(self) -> Decimal | None:
        """How far the shortest plies of a patch on top reach past the hole's edge."""
        if (first := self.one("patch.first_overlap")) is not None:
            return first
        if self.last is not None:
            return self.last
        lengths = self.step_lengths() if "patch.outer_diameter" not in self.values or "taper.step_length" in self.values else []
        ledges = None if self.steps is None else Decimal(0) if self.steps == 1 else sum(lengths[: self.steps - 1]) if len(lengths) >= self.steps - 1 and len(lengths) > 1 \
            else lengths[0] * (self.steps - 1) if lengths else None
        whole, loose, outer, damage = self.one("patch.whole_overlap"), self.one("patch.overlap"), self.one("patch.outer_diameter"), self.damage()
        if outer is not None and damage is not None:
            whole = (outer - damage) / 2
        if loose is not None:
            if self.steps is None or self.steps == 1 or ledges is not None and ledges >= loose:  # the steps alone are longer, so it can only be the shortest plies'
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
            self.note("patch", "patch_too_small", f"The patch reaches {self.write(whole, 'length')} past the hole's edge, and its steps alone take {self.write(ledges, 'length')}. Which is right?", "missing")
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
        return whole if whole is not None else ply * count if ply is not None and count else self.through_run()

    def through_run(self) -> Decimal | None:
        """The laminate's thickness from the slope and the length of a scarf that goes through it, where neither the thickness nor a ply's is stated."""
        run, slope = self.one("taper.taper_length"), self.slope()
        if self.kind != "scarf" or self.said.get("through") is False or run is None or slope is None or any(f"taper.{key}" in self.values for key in ("depth", "plies_removed")):
            return None
        self.note("laminate", "thickness_from_slope", f"A scarf {self.write(run, 'length')} long at {shown(float(slope))} to 1 goes through {self.write(run / slope, 'length')}, so I take that as the laminate's thickness.")
        return run / slope

    def slope(self) -> Decimal | None:
        """The run for one of rise, said as a ratio or as an angle."""
        slope, angle = self.one("taper.slope"), self.one("taper.angle")
        return slope if slope is not None else _d(repr(1 / math.tan(math.radians(float(angle))))) if angle else None

    # ---- one thing said in two ways

    def disagreements(self) -> None:
        """Two ways of saying one thing that do not come to the same are put to the engineer, never worked with one of them in silence."""
        def differ(name: str, about: str, what: str, found: list[tuple[str, Decimal | None, str]], kind: str | None, near: Decimal = COUNT_NEAR) -> None:
            held = [(key, value, words) for key, value, words in found if value]
            if len(held) > 1 and max(v for _, v, _ in held) / min(v for _, v, _ in held) - 1 > near:
                size = (lambda v: self.write(v, kind)) if kind else (lambda v: f"{shown(float(v))} to 1")
                self.note(about, "do_not_agree", f"The words give {what} in ways that do not agree: {'; '.join(f'{words} comes to {size(value)}' for _, value, words in held)}. Which should I use?", "check",
                          (f"agree_{name}", tuple((key, f"{words[:1].upper()}{words[1:]}") for key, _, words in held)))

        def alone(keys: tuple[str, ...], key: str) -> "_Work":
            return _Work({**self.said, "values": {k: v for k, v in self.values.items() if k == key or k not in keys}})

        radius = self.one("damage.radius")
        differ("damage", "damage", "the hole's size", [("damage.diameter", self.one("damage.diameter"), "the diameter"), ("damage.radius", None if radius is None else 2 * radius, "the radius")], "length")
        if "glue.nu" in self.values:
            young = self.one("glue.E")
            differ("glue", "glue", "the glue's shear modulus", [("glue.shear_modulus", self.one("glue.shear_modulus"), "the shear modulus stated"),
                                                                ("glue.E", None if young is None else young / (2 * (1 + self.one("glue.nu"))), "its E and Poisson's ratio")], "stress")
        named = {"load.force_per_width": "the load for each unit of width", "load.force": "the total force over its width", "load.stress": "the stress over the thickness", "load.strain": "the strain"}
        there = [key for key in AGREE["load"] if key in self.values]
        if len(there) > 1:
            rough = Decimal("0.1") if "load.strain" in there else COUNT_NEAR
            differ("load", "loads", "the load", [(key, alone(AGREE["load"], key).pull(), named[key]) for key in there], "N", rough)
        if self.kind == "scarf":
            ply, count = self.ply("laminate"), self.count("laminate")
            thick = self.of("laminate", "thickness") or (ply * count if ply and count else None)
            deep = self.one("taper.depth") or (ply * removed if ply and (removed := self.one("taper.plies_removed")) else None) or (thick if self.said.get("through") is not False else None)
            run, each, angle = self.one("taper.taper_length"), self.one("taper.length_per_ply"), "taper.angle" in self.values
            differ("taper", "taper", "the slope", [("taper.slope", self.one("taper.slope"), "the ratio"), ("taper.angle", None if not angle else alone(AGREE["taper"], "taper.angle").slope(), "the angle"),
                                                   ("taper.taper_length", None if run is None or not deep else run / deep, "the length over the depth"),
                                                   ("taper.length_per_ply", None if each is None or not ply else each / ply, "the length for each ply")], None, Decimal("0.1") if angle else Decimal("0.05"))
        ply = self.ply("laminate")
        removed, depth = self.one("taper.plies_removed"), self.one("taper.depth")
        if ply and removed and depth:
            differ("depth", "taper", "the depth of the cut", [("taper.plies_removed", removed * ply, "the plies removed"), ("taper.depth", depth, "the depth")], "length", Decimal("0.05"))
        outer, damage, step = self.one("patch.outer_diameter"), self.damage(), self.values.get("taper.step_length", [])
        if self.kind != "scarf" and self.steps and self.steps > 1 and len(step) == 1:
            first, whole = self.one("patch.first_overlap") if self.kind == "external" else Decimal(0), self.one("patch.whole_overlap")
            reach = whole if whole is not None else (outer - damage) / 2 if outer is not None and damage is not None else None
            if first is not None and reach is not None:
                key = "patch.whole_overlap" if whole is not None else "patch.outer_diameter"
                differ("patch_size", "patch" if self.kind == "external" else "taper", "how far the repair reaches past the damage",
                       [("taper.step_length", first + self.step_lengths()[0] * (self.steps - 1), "the steps"), (key, reach, "the reach of the longest plies" if whole is not None else "the width across")], "length", Decimal("0.05"))

    def pull(self) -> Decimal | None:
        """The load for each unit of width, in size; a force over its width, a stress over the laminate's thickness, a strain on its stiffness."""
        load, force, width, stress, strain = (self.one(f"load.{key}") for key in ("force_per_width", "force", "width", "stress", "strain"))
        width = width if width is not None else self.one("panel.width")
        if (share := self.one("load.share")) is not None and (load is not None or force is not None):
            load, force = (None if each is None else each * share for each in (load, force))
            self.note("loads", "load_shared", f"The side repaired takes {shown(float(share * 100))} % of the load stated.", "read")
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

    def along(self, member: str) -> Decimal | None:
        """A member's own modulus along the load: said of it whole, or the ply's where all its plies run along the load or all across it."""
        ways = set(self.plies(member) or ())
        return self.of(member, "E") or (self.of(member, "E1") if ways == {0.0} else self.of(member, "E2") if ways == {90.0} else None)

    def stiffness(self) -> Decimal | None:
        """The laminate's stiffness along the load, E times t, free to contract across it."""
        young, thick = self.along("laminate"), self.thickness()
        if young is not None and (self.isotropic("laminate") or self.ply("laminate") is None or self.of("laminate", "E") is None):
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
    if (wants := _wants(asks)) and wants <= SAID_AT_ONCE["scarf" if said["kind"] == "scarf" else "stepped"]:
        return out
    try:
        (_scarf if said["kind"] == "scarf" else _stepped)(work, out, asks)
    except ValidationError as refused:  # a value the engine's own form does not take, in its words
        out.problem, out.table = refused.errors()[0]["msg"].removeprefix("Value error, "), None
    except (RepairError, ValueError, ArithmeticError) as refused:
        out.problem, out.table = str(refused) if isinstance(refused, ValueError) else "A size of zero was read, which no repair has", None
    try:
        work.disagreements()
    except (ArithmeticError, ValueError):  # said above, as the problem it is
        pass
    if out.table is not None:
        width = work.one("load.width") or work.one("panel.width")
        out.width = None if width is None else float(width)
        out.strain = float(stiff) if "load.strain" in work.values and (stiff := work.stiffness()) else None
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
    return out + (["the load, or the adhesive's shear strength to find the load it takes"] if either and (not wants or wants & {"advice", "reliability"}) else [])


# what a missing value could be worked from: read already, it is not asked for again while what it lacks is
_FROM = (("the load the repair", ("load.stress", "load.strain", "load.force")), ("the length of each step", ("taper.slope", "taper.angle", "taper.length_per_ply", "taper.taper_length", "patch.outer_diameter", "patch.whole_overlap")),
         ("how far the shortest", ("patch.whole_overlap", "patch.outer_diameter", "patch.overlap")), ("the number of steps", ("taper.depth", "taper.plies_removed", "taper.plies_per_step", "patch.thickness")),
         ("the number of plies in each step", ("taper.steps",)))


def _not_twice(work: _Work, missing: list[str]) -> list[str]:
    """What is missing less what follows from a value already read once the rest is there, and less a length that a choice put beside it settles."""
    if any(n.code == "ledges" for n in work.notes):
        missing = [words for words in missing if words != "the length of each step"]
    if work.steps == 1:  # one edge has no step to its reach
        missing = [words for words in missing if not words.startswith(("the length of each step", "the number of steps", "the number of plies in each"))]
    waits = [words for words in missing if any(words.startswith(start) and any(key in work.values for key in keys) for start, keys in _FROM)]
    rest = [words for words in missing if words not in waits]
    if not rest and A_LOAD in waits and "load.stress" in work.values:
        return ["the laminate's thickness", *(words for words in waits if words != A_LOAD)]
    return rest or missing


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
        removed = even and member == "patch" and not external and not own  # what was cut out of an even laminate, put back: the engine wants its material said
        thick = base if removed and thick is None else thick
        copied = member != "laminate" and not own and thick is not None and base is not None and (thick != base or removed)
        if member == "laminate" or own or copied:
            _material(work, table, source, thick, put, entries)
        if member == "patch" and not external and not own and (removed or not copied) and not shared:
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
    across = damage + 2 * ((overlap or 0) + (sum(lengths) if len(lengths) > 1 else lengths[0] * (work.steps or 1) if lengths else 0)) if damage is not None else None
    over = work.one("load.width") if work.one("load.force") is not None else None  # the width a force is told over is the panel's where the repair fits in it
    put("panel.width", work.one("panel.width") or (over if over is not None and across is not None and over > across else None), "length")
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
    _stand_in(work, out, wants, damage, overlap, lengths)
    _thick_glue(work, out)
    stated = tuple(Stated(**entry) for entry in entries)
    if wants and wants <= {"size"}:  # a size needs no material, no glue and no load
        out.missing = [words for words, there in (("the hole's diameter" if external else "the diameter of the damage, at the deepest cut", damage is not None),
                                                  ("the number of steps", work.steps), ("the length of each step", lengths or work.steps == 1),
                                                  ("how far the shortest patch plies reach past the hole's edge", not external or overlap is not None)) if not there]
        out.missing = _not_twice(work, out.missing)
        if not out.missing and (lengths or work.steps == 1):
            ledges = Decimal(0) if work.steps == 1 else sum(lengths[: work.steps - 1]) if len(lengths) > 1 else lengths[0] * (work.steps - 1)
            cover = Decimal(0) if external else work.one("cover.first_overlap") or work.one("cover.whole_overlap") or work.one("cover.overlap") or Decimal(0)
            unit, size = work.units["length"]
            out.table = {"size_only": _number((damage + 2 * (ledges + (overlap or 0) + cover)) / size), "unit": unit, "each": _number((ledges + (overlap or 0) + cover) / size)}
        return
    if wants == {"average_shear"}:  # the load over the length of the bond: no stiffness is in it
        ledges = Decimal(0) if work.steps == 1 else None if not lengths or not work.steps else sum(lengths[: work.steps - 1]) if len(lengths) > 1 else lengths[0] * (work.steps - 1)
        run = None if ledges is None or external and overlap is None else ledges + (overlap or 0)
        out.waits = [n.words for n in work.notes if n.state == "missing"]
        out.missing = _not_twice(work, [words for words, there in ((A_LOAD, load is not None or any(n.code == "force_no_width" for n in work.notes)), ("the number of steps", work.steps),
                                                                   ("the length of each step", lengths or work.steps == 1), ("how far the shortest patch plies reach past the hole's edge", not external or overlap is not None)) if not there])
        if not out.missing and not out.waits and run and load is not None:
            length, line, stress = work.units["length"][1], work.units["N"][1], work.units["stress"][1]
            tau = glue.get("shear_strength")
            out.table = {"units": work.said["units"], "average": float(load / run / stress), "run": float(run / length), "load": float(load / line), "tau": None if tau is None else float(tau / stress), "even": False, "members": {}}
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
    missing = _not_twice(work, _also_needed(lacking, wants, load is not None, strength))
    if load is None and any(n.code == "force_no_width" for n in work.notes):
        missing = [words for words in missing if words != A_LOAD]
    if any(n.code == "whose_overlap" for n in work.notes):
        missing = [words for words in missing if not words.startswith("how far the shortest")]
    if any(n.code in ("steps_do_not_fit", "depth_not_plies", "lengths_and_steps") for n in work.notes):
        missing = [words for words in missing if not words.startswith(("the number of steps", "the number of plies in each"))]
    if any(n.code == "young_alone" for n in work.notes):
        missing = [words for words in missing if words != "the adhesive's shear modulus"]
    out.waits = [n.words for n in work.notes if n.state == "missing"]
    if external is False and missing == [FLOOR_STEPPED] and (lengths or work.steps == 1) and any(one["what"] != "size" for one in asks) and "size" not in wants and not out.waits:
        table = _far_floor(lambda size: describe_repair({}, (*stated, Stated(path="damage.diameter", value=size, unit="mm"))), lambda t: _stepped_limit(t, load is not None and not strength))
        if table is not None:
            out.stood_in, missing = True, []
            work.note("taper", "floor_not_needed", FLOOR_WORDS)
    if missing or out.waits or table is None:
        out.missing = missing
        return
    repair, applied = repair_from_dict(table)
    repair_report(repair, table["units"], applied)
    out.table = table


FLOOR_STEPPED, FLOOR_SCARF = "the diameter of the damage, at the deepest cut", "the length of the pocket's flat bottom along the load, which is the damage's"
FLOOR_WORDS = "The words give no length for the bottom of the cut. From 25 mm up it does not change these answers, so I take it as at least that."


def _far_floor(made: Any, worked_out: Any) -> dict[str, Any] | None:
    """The table with a bottom of the cut long enough that a longer one gives the same answer; none where the length still counts."""
    tables = [made(size) for size in (25.0, 100.0)]
    near, far = (worked_out(table) for table in tables)
    return tables[0] if near and far and abs(near / far - 1) < 0.005 else None


def _stepped_limit(table: dict[str, Any], by_stress: bool) -> float | None:
    repair, load = repair_from_dict(table)
    lap = repair_report(repair, table["units"], load)["lap"]
    lap = lap.get("answer") or lap
    return abs(lap["peak_shear"]["value"]) if by_stress else lap.get("elastic_limit_load")


def _scarf_limit(table: dict[str, Any], by_stress: bool) -> float | None:
    report = scarf_report(Scarf(table))
    return report["along"]["peak"]["shear_stress"] if by_stress else (report["strength"] or {}).get("load")


def _stand_in(work: _Work, out: Case, wants: set[str], damage: Decimal | None, overlap: Decimal | None, lengths: list[Decimal]) -> None:
    """The engine draws a whole repair, and some of it no answer asked for depends on: the hole's size where the bond is not followed over the bottom of a
    cut, and for a comparison of stiffnesses the glue and the lengths too. Those are stood in for here, so that none is asked for on the engine's account,
    and what the table then holds is no repair to keep."""
    entries, there = out.entries, {entry["path"] for entry in out.entries}
    count, external = work.count("laminate"), work.kind == "external"
    through = external or bool(count and work.steps and work.per and work.steps * work.per >= count)
    alike = wants == {"stiffness_match"}
    used = "patch.outer_diameter" in work.values and (external and overlap is None or not lengths and work.steps != 1)  # the reach or the steps are worked from it
    if "damage.diameter" not in there and "size" not in wants and (through or alike) and not used:
        entries.append({"path": "damage.diameter", "value": 25.0, "unit": "mm"})
        out.stood_in = True
        work.note("damage", "size_not_needed", "The words give no size of the damage. The hand calculation follows one strip along the load, so the answers do not need it.")
    if alike:
        if not work.steps and external and (plies := work.count("patch")):
            entries += [{"path": "steps.count", "value": 1.0, "unit": None}] + ([{"path": "steps.plies", "value": float(plies), "unit": None}] if "steps.plies" not in there else [])
        for path, value, unit in (("steps.length", 25.0, "mm"), *((("patch.overlap", 25.0, "mm"),) if external else ()), ("adhesive.shear_modulus", 1000.0, "MPa"), ("adhesive.thickness", 0.02, "mm"),
                                  ("adhesive.shear_strength", 30.0, "MPa")):
            if path not in there:
                entries.append({"path": path, "value": value, "unit": unit})
                out.stood_in = True


def _thick_glue(work: _Work, out: Case) -> None:
    """A glue line as thick as one step's plies cannot be drawn or solved as a slice, and the engine refuses it. The hand calculation takes only the
    glue's shear modulus over its thickness, so both are made smaller by one factor: the same answers, and no repair to keep."""
    ply, glue = work.ply("laminate"), {entry["path"]: entry for entry in out.entries if entry["path"] in ("adhesive.thickness", "adhesive.shear_modulus")}
    if work.kind != "flush" or ply is None or not work.per or len(glue) != 2 or any(one["path"] == "pocket" for one in out.entries):
        return
    step, size = float(ply * work.per / work.units["length"][1]), glue["adhesive.thickness"]["value"]
    if size < step:
        return
    for entry in glue.values():
        entry["value"] *= 0.5 * step / size
    out.stood_in = out.thin_step = True
    work.note("glue", "thicker_than_a_step", f"The glue line, {shown(size)} {work.units['length'][0]}, is as thick as the {shown(step)} {work.units['length'][0]} of plies that end at one step. The hand calculation works it; "
              "the drawing and the solved slice cannot, so none is kept.")


def _looked_for(work: _Work, out: Case, asks: list[dict[str, Any]], lengths: list[Decimal], overlap: Decimal | None) -> tuple[list[Decimal], Decimal | None]:
    """The size a message asks for and so does not state. Where nothing else is asked, it is looked for between once and sixty times the height it
    carries, and the table starts from the middle of that; asked beside another question it is a value that question lacks."""
    if not asks or any(one["what"] != "needed_size" or one.get("cases") for one in asks):
        return lengths, overlap
    find, ply = asks[0].get("find"), work.ply("patch") or work.ply("laminate")
    if find == "bondline" and "glue.thickness" not in work.values and "glue" not in work.said["library"]:
        work.values = work.values | {"glue.thickness": ["0.0002"]}
        size = work.units["length"][1]
        out.looked = ("bondline", _number(Decimal("0.00005") / size), _number(Decimal("0.0005") / size))
        work.note("glue", "looked_for", f"The message asks for the glue's thickness, so I look for it between {work.write(Decimal('0.00005'), 'length')} and {work.write(Decimal('0.0005'), 'length')}.", "read")
        return lengths, overlap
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
            put(f"{table}.nu", USUAL_NU)
            work.note(FIELD[source], "no_poisson", f"The words give the {source}'s modulus and no Poisson's ratio. I take 0.3; it changes the glue's stress by a few percent at most.")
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

def _alike(table: dict[str, Any]) -> bool:
    """Whether the patch is the laminate's own plies put back, which no change of temperature strains."""
    return not set(table.get("patch") or {}) - {"name", "thickness", "as_laminate"}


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
    looking = work.said.get("finds", {"scarf"} if any(one["what"] == "needed_size" and one.get("find") not in ("bondline", "cover_overlap") for one in asks) else ())
    find = bool(looking) and not any(f"taper.{key}" in work.values for key in ("slope", "angle", "taper_length", "length_per_ply"))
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
            run, ratio = work.one("taper.taper_length"), work.slope()
            if run is not None and ratio is not None:
                put("scarf.depth", run / ratio, "length")
                work.note("taper", "depth_from_slope", f"A scarf {work.write(run, 'length')} long at {shown(float(ratio))} to 1 is {work.write(run / ratio, 'length')} deep.", "read")
            else:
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
    if wants and wants <= {"size"} and not find:  # a size needs no glue and no load
        ply, count, ratio = work.ply("laminate"), work.count("laminate"), work.slope()
        deep = depth if depth is not None else removed * ply if removed is not None and ply is not None else None if work.said.get("through") is False else whole
        run = length if length is not None else ratio * deep if ratio is not None and deep is not None else each * (removed or count) if each is not None and (removed or count) else None
        if run is not None:
            unit, size = work.units["length"]
            out.table = {"size_only": _number(run / size), "unit": unit, "slope": None if deep is None else float(run / deep), "across": None if damage is None else _number((damage + 2 * run) / size)}
            return
        out.missing = ["the scarf's slope, angle or length"] if ratio is None and each is None else ["the laminate's thickness"]
        return
    table = None if wants == {"average_shear"} else describe_scarf(None, [*entries])
    if wants and wants <= _BY_AVERAGE and (table is None or _average_will_do(work, scarf_left(table), wants)) and _average(work, out, wants, load):
        return
    if wants == {"stiffness_match"} and "patch" not in {entry["path"].partition(".")[0] for entry in entries} and "laminate.modulus" not in {entry["path"] for entry in entries}:
        entries.append({"path": "laminate.modulus", "value": 1000.0, "unit": "MPa"})  # the patch is what was removed, put back: as stiff, whatever it is made of
        entries[:] = [entry for entry in entries if not entry["path"].startswith("laminate.") or entry["path"] in ("laminate.modulus", "laminate.thickness")]
        entries += [] if any(entry["path"] == "laminate.thickness" for entry in entries) else [{"path": "laminate.thickness", "value": 2.0, "unit": "mm"}]
        entries[:] = [entry for entry in entries if entry["path"] not in ("scarf.plies_removed", "scarf.depth")]
        out.stood_in = True
    if wants == {"stiffness_match"}:  # the slope and the glue are not in a comparison of stiffnesses
        there = {entry["path"].partition(".")[0] for entry in entries}
        entries[:] = [entry for entry in entries if entry["path"].partition(".")[0] not in ("adhesive", "temperature")]
        entries += [{"path": "adhesive.shear_modulus", "value": 1000.0, "unit": "MPa"}, {"path": "adhesive.thickness", "value": 0.2, "unit": "mm"}, {"path": "adhesive.shear_strength", "value": 30.0, "unit": "MPa"}]
        entries += [] if "scarf" in there else [{"path": "scarf.slope", "value": 20.0, "unit": None}]
        entries += [] if "damage" in there else [{"path": "damage.length", "value": 25.0, "unit": "mm"}]
        out.stood_in = True
    table = describe_scarf(None, entries)
    warmth = table.get("temperature") or {}
    if len({"cure", "service"} & set(warmth)) == 1 and "change" not in warmth:  # one temperature is no change, and most messages name the cure's as a thing done
        entries[:] = [entry for entry in entries if not entry["path"].startswith("temperature.")]
        table = describe_scarf(None, entries)
        work.note("loads", "one_temperature", "The words give one temperature, so no strain from a change of temperature is worked. To have it in, state the temperature the bond cured at and the one it is used at.")
        if not _alike(table):
            out.left_out = "The strain left by the change of temperature is not in it, because only one temperature is stated."
    if table.get("temperature") and not any(f"{member}.{key}" in work.values for member in ("laminate", "patch", "both") for key in ("alpha", "alpha1", "alpha2")) \
            and any("thermal expansion" in words for words in scarf_left(table)):  # temperatures alone give no strain: with no expansion said at all, the rest is worked and the gap is told
        entries[:] = [entry for entry in entries if not entry["path"].startswith("temperature.")]
        table = describe_scarf(None, entries)
        out.left_out = "The strain left by the change of temperature is not in it, because no thermal expansion is stated."
        work.note("loads", "temperature_left_out", "The words give temperatures and no thermal expansion, so the strain the change of temperature leaves in the glue is not worked. "
                  "To have it in, state the expansion of the laminate and of the patch along the load.")
    strength = "shear_strength" in glue
    missing = _not_twice(work, _also_needed(scarf_left(table), wants, load is not None, strength))
    missing = [words.replace(", or the load it must carry", "") for words in missing]  # the load is asked for apart, and only where a question needs it
    if load is None and any(n.code == "force_no_width" for n in work.notes):
        missing = [words for words in missing if words != A_LOAD]
    if any(n.code == "young_alone" for n in work.notes):
        missing = [words for words in missing if words != "the adhesive's shear modulus"]
    out.waits = [n.words for n in work.notes if n.state == "missing"]
    if missing == [FLOOR_SCARF] and not find and "size" not in wants and not out.waits:
        far = _far_floor(lambda size: describe_scarf(None, [*entries, {"path": "damage.length", "value": size, "unit": "mm"}]), lambda t: _scarf_limit(t, not strength))
        if far is not None:
            table, missing, out.stood_in = far, [], True
            work.note("taper", "floor_not_needed", FLOOR_WORDS)
    if missing or out.waits:
        out.missing = missing
        return
    scarf_report(Scarf(table))
    out.table = table


# what the load over the length of the bond can answer, with no stiffness in it: a scarf between members that are alike has even shear, or near it
_BY_AVERAGE = frozenset({"average_shear", "bond_shear", "margin", "holds", "load_carried", "elastic_limit_load", "first_failure", "needed_size", "share_of_undamaged", "advice", "reliability"})
_ELASTIC = re.compile(r"^the (?:laminate|patch)'s (?:modulus|layup|ply)|^the adhesive's (?:shear modulus|thickness)|flat bottom")


def _average_will_do(work: _Work, missing: list[str], wants: set[str]) -> bool:
    """Whether what the engine lacks is only what shares the shear out along the slope: stiffnesses, plies and the glue's own. The peak itself
    needs them, but where the members are alike and of one material, or of plies that all run one way: there the shear is the same all along."""
    if not any(_ELASTIC.search(words) for words in missing) or any(n.code == "young_alone" for n in work.notes):
        return False
    if _even(work) or wants <= {"average_shear", "advice", "reliability"}:
        return True
    if any(f"laminate.{key}" in work.values for key in _PLY) and not any(_ELASTIC.search(words) and "layup" not in words and "angles" not in words and not (words == "the laminate's ply thickness" and work.thickness()) for words in missing):
        return False  # only the order of the plies lacks: one thing to ask for, and the peak is known with it
    return "bond_shear" not in wants or work.plies("laminate") is None and not any(f"laminate.{key}" in work.values for key in _PLY) and work.library("laminate") is None and not work.own_material("patch")


def _even(work: _Work) -> bool:
    """Whether the shear of a scarf is the same all along: the patch is what was removed, and no ply is stiffer along the load than another."""
    plies = work.plies("laminate")
    return not work.own_material("patch") and not work.said["layups"].get("patch") and (len(set(plies)) == 1 if plies is not None else work.of("laminate", "E") is not None) \
        and not any(f"load.{key}" in work.values and f"patch.{grown}" in work.values for key in ("cure", "change") for grown in ("alpha", "alpha1"))


def _average(work: _Work, out: Case, wants: set[str], load: Decimal | None) -> bool:
    """A scarf worked by the average shear method: the load over the length of the slope, and each member's own strength over its thickness. Not
    worked where the whole thickness is not known, since then nothing is."""
    whole, ply = work.thickness(), work.ply("laminate")
    removed, depth = work.one("taper.plies_removed"), work.one("taper.depth")
    deep = depth if depth is not None else removed * ply if removed is not None and ply is not None else None if work.said.get("through") is False else whole
    run, ratio, each = work.one("taper.taper_length"), work.slope(), work.one("taper.length_per_ply")
    outer, damage = work.one("patch.outer_diameter"), work.damage()
    if run is None:
        run = ratio * deep if ratio is not None and deep is not None else each * (removed or work.count("laminate") or 0) if each is not None else \
            (outer - damage) / 2 if outer is not None and damage is not None and outer > damage else None
    tau, weak = work.glue().get("shear_strength"), work.said.get("sense") == "compression"
    finds = wants == {"needed_size"}
    lacking = []
    if not run and not finds:
        if ratio is None and each is None:
            lacking.append("the scarf's slope, angle or length")
        elif deep is None:
            lacking.append("the laminate's thickness")
    if whole is None and "the laminate's thickness" not in lacking and (finds or deep is not None and deep != whole or "share_of_undamaged" in wants):
        lacking.append("the laminate's thickness")
    if wants & NEEDS_LOAD and load is None and not any(n.code == "force_no_width" for n in work.notes):
        if "load.strain" in work.values and work.along("laminate") is None:
            lacking.append("the laminate's modulus along the load, to turn the strain into a load")
        elif "load.stress" in work.values or "load.strain" in work.values:
            lacking += [] if "the laminate's thickness" in lacking else ["the laminate's thickness"]
        else:
            lacking.append(A_LOAD)
    if wants & NEEDS_STRENGTH and tau is None:
        lacking.append(A_STRENGTH)
    out.waits = [n.words for n in work.notes if n.state == "missing"]
    if lacking or out.waits:
        out.missing = lacking
        return True
    length, line, stress = work.units["length"][1], work.units["N"][1], work.units["stress"][1]

    def strength(member: str) -> Decimal | None:
        """A member's strength along the load, said of it whole, or of a ply where all its plies run along the load."""
        plies = work.plies(member) or work.plies("laminate")
        along = plies is not None and set(plies) == {0.0}
        return (work.of(member, "compressive_strength") or (work.of(member, "Xc") if along else None)) if weak else work.of(member, "strength") or (work.of(member, "Xt") if along else None)
    number = lambda value, size: None if value is None else float(value / size)  # noqa: E731
    share = Decimal(1) if deep is None or whole is None else min(deep / whole, Decimal(1))  # of the load, what a cut that goes part of the way takes out and the glue puts back
    out.table = {"units": work.said["units"], "average": number(None if load is None or not run else load * share / run, stress), "run": number(run, length), "deep": number(deep, length),
                 "whole": number(whole, length), "load": number(load, line), "share": float(share), "tau": number(tau, stress),
                 "glue": number(None if tau is None or not run else tau * run / share, line), "even": _even(work),
                 "members": {member: number(None if (own := strength(member)) is None or whole is None else own * whole, line) for member in ("laminate", "patch")},
                 "across": number(None if damage is None or not run else damage + 2 * run, length)}
    work.note("taper", "average_shear", "The words give no stiffness for the members or the glue, and these questions do not need it. I work the average shear: the load over the length of the slope."
              if work.along("laminate") is None or not work.glue().get("shear_modulus") else "For the average shear I take the load over the length of the slope." if not _even(work) else "Both sides of the scarf are alike, so the shear is even along the slope: the load over its length.")
    return True


# ----------------------------------------------------------------------------------------------- the answers

# said with a scarf's loads, never folded away, as its own page says it (ADR-0243 amendment 5)
UPPER_ESTIMATE = "Treat a scarf's load as an upper estimate, and do not use it as the load the repair may carry: against published tests, the load worked was above the tested load every time."


def _times(peak: float, mean: float) -> str:
    return f", so the peak is {shown(abs(peak / mean))} times it" if mean and abs(peak / mean) > 1.02 else ""


def _entry(words: str, name: str = "", value: float | None = None, unit: str = "") -> dict[str, Any]:
    return {"words": words, "name": name, "value": value, "unit": unit}


NO_PEEL = "The hand calculation gives the glue's shear and not its peel, so there is no peel stress yet: the solved slice gives it."
NO_PEEL_SCARF = "The scarf's hand calculation gives the average pull across the bond and not its peak, so there is no peel stress to give."
NO_SHARE = "The hand calculation of a stepped patch works the glue alone, so the undamaged laminate's strength is not worked and there is no share of it to give."
FIRST_BY_HAND = "Only the glue's shear is worked by hand, so I cannot say yet whether peel or a ply comes first: the solved slice compares them."


@dataclass
class Run:
    """One question worked on one repair: the message's own, or that with the changes the question names."""

    one: dict[str, Any]
    n: int
    changes: list[dict[str, Any]]
    held: Case
    found: str = ""  # the size this waits for, which another question finds


@dataclass
class Plan:
    """Every question of a message with the repair it is worked on, and what all of them together still need."""

    kind: str
    runs: list[Run] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    waits: list[str] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    problem: str | None = None
    table: dict[str, Any] | None = None  # the repair to keep


# what a question for a size finds, by the words it is missing under where another question needs it
_FOUND = (("the length of each step", "step_length", "taper.step_length"), ("how far the shortest", "overlap", "patch.first_overlap"), ("the adhesive's thickness", "bondline", "glue.thickness"))


def _size_of(said: dict[str, Any], find: str) -> str:
    """The size a question looks for by the name this kind of repair has for it: a scarf's overlap is the length of its slope, and a patch of one edge has
    no step to its reach."""
    covered = "cover" in said["layups"] or any(key.startswith("cover.") for key in said["values"])
    if said["kind"] == "scarf":
        return "scarf" if find in ("step_length", "overlap", "none") or find == "cover_overlap" and not covered else find
    if said["kind"] == "external":
        one_edge = said.get("cut") == "not_said" and not any(key.startswith("taper.") for key in said["values"])
        return "overlap" if find in ("cover_overlap", "scarf") or one_edge and find in ("step_length", "none") else find
    if find in ("overlap", "cover_overlap"):
        return "cover_overlap" if covered else "step_length"
    return "step_length" if find == "scarf" else find


def plan(said: dict[str, Any], asks: list[dict[str, Any]]) -> Plan:
    """What each question needs, asked for once. A question is held to the values its own answer takes and no others. A size the message gives only as the
    cases to compare is no gap: a question with no case of its own is then worked on those cases. A size one question looks for is the size the others take."""
    asks = [one | {"find": _size_of(said, one.get("find") or "none")} if one["what"] == "needed_size" else one for one in asks]
    strong = "glue.shear_strength" in said["values"] or "glue" in said["library"]
    asks = [one | {"what": "load_carried" if strong else "bond_shear", "compares": True} if one["what"] == "compare" else one for one in asks]
    sought = [one["find"] for one in asks if one["what"] == "needed_size" and not one.get("cases")]
    said = said | {"finds": [find for find in sought if find not in ("bondline", "cover_overlap")]}
    out = Plan(kind=said["kind"])
    whole = case(said, asks)
    offers = [(one, one["cases"]) for one in asks if one.get("cases")]

    def lent(one: dict[str, Any], own: Case, on: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
        """The cases other questions offer that fill what this one lacks."""
        if not own.missing:
            return []
        filled = [changes for other, offer in offers if other is not one for changes in offer if len(case(changed(said, [*changes, *on]), [one]).missing) < len(own.missing)]
        return [changes for i, changes in enumerate(filled) if changes not in filled[:i]]

    for n, one in enumerate(asks, start=1):
        cases, found = one.get("cases"), ""
        if one.get("compares"):  # every case the message names, and the repair as it stands where it stands by itself
            named = cases or [changes for _, offer in offers for changes in offer]
            cases = [changes for i, changes in enumerate(named) if changes not in named[:i]]
            if not case(said, [one]).missing and not any(changed(said, changes)["values"] == said["values"] for changes in cases):
                cases = [[], *cases]
            if len(cases) < 2:
                out.runs.append(Run(one, n, [], Case(kind=said["kind"])))
                continue
        elif cases:
            cases = [[*more, *changes] for changes in cases for more in lent(one, case(changed(said, changes), [one]), changes) or [[]]]
        else:
            own = case(said, [one])
            cases = [[]]
            if own.missing:
                keys = {key for words in own.missing for start, find, key in _FOUND if words.startswith(start) and (find in sought or "none" in sought)}
                if filled := lent(one, own, []):
                    cases = filled
                elif len(keys) == 1 and len(own.missing) == 1 and one["what"] != "needed_size":
                    found = next(iter(keys))
        if any(run.one["what"] == one["what"] and run.one.get("find") == one.get("find") and [r.changes for r in out.runs if r.one is run.one] == cases and cases != [[]] for run in out.runs):
            continue  # asked once in general and once with its cases: one question
        for changes in cases:
            held = case(changed(said, changes), [one]) if changes else case(said, [one])
            if found:
                held = replace(held, missing=[])
            out.runs.append(Run(one, n, changes, held, found))
            out.missing += [words for words in held.missing if words not in out.missing]
            out.waits += [words for words in held.waits if words not in out.waits]
    plain = [run.held for run in out.runs if not run.changes] or [run.held for run in out.runs]
    for held in plain:  # a note is of the repair as it stands; what a changed case alone has to say goes with its answer
        out.notes += [note for note in held.notes if note not in out.notes]
    if plain and plain[0] is out.runs[0].held and out.runs[0].changes:  # with no repair but the cases, a note that differs from case to case is of none of them
        told = [(note.about, note.code) for note in out.notes]
        out.notes = [note for note in out.notes if note.state == "missing" or told.count((note.about, note.code)) == 1]
    if any(field_of(words) == "damage" for words in out.missing):  # one answer does without the size and another does not
        out.notes = [note for note in out.notes if note.code not in ("size_not_needed", "floor_not_needed")]
    if plain and all(held.problem for held in plain):
        out.problem = plain[0].problem
    kept = [held for held in (whole, *(run.held for run in out.runs if not run.changes), *(run.held for run in out.runs)) if whole_repair(held.table) and not held.stood_in]
    out.table = kept[0].table if kept else None
    return out


def _worked_on(said: dict[str, Any], run: Run, runs: list[Run]) -> tuple[Case, list[dict[str, Any]]]:
    """The repair a question is worked on, once the size another question looks for is found."""
    if not run.found:
        return run.held, run.changes
    source = next(other for other in runs if other.one["what"] == "needed_size" and not other.changes)
    if source.held.table is None:
        return replace(run.held, problem=source.held.problem or run.held.problem), []
    got = _stepped_answer(source.held, source.one)
    if got["value"] is None:
        return replace(run.held, problem="no size was found for it"), []
    kind = _UNITS[source.held.table["units"]]["length"]
    size = _d(got["value"]) * kind[1]
    words = {"taper.step_length": f"steps of {shown(got['value'])} {kind[0]}", "patch.first_overlap": f"an overlap of {shown(got['value'])} {kind[0]}", "glue.thickness": f"a glue line of {shown(got['value'])} {kind[0]}"}[run.found]
    changes = [{"key": run.found, "si": str(size), "words": f"the {words.partition(' ')[2] if words.startswith(('a ', 'an ')) else words} found"}]
    return case(changed(said, changes), [run.one]), changes


def answers(said: dict[str, Any], asks: list[dict[str, Any]]) -> dict[str, Any]:
    """Every question in the order asked, each with the case it is of, its value or the sentence that says why it has none; or what is still
    missing. The repair as it was described is worked once, and each case a question names on its own from it."""
    made_of = plan(said, asks)
    for run in made_of.runs:
        run.held = replace(run.held, beside=asks)
    out: dict[str, Any] = {"kind": made_of.kind, "missing": made_of.missing or made_of.waits, "problem": made_of.problem, "answers": [], "limits": [], "caution": "", "cases": 1}
    if out["missing"] or out["problem"]:
        return out
    answer = _scarf_answer if made_of.kind == "scarf" else _stepped_answer
    for i, run in enumerate(made_of.runs):
        one = run.one
        if one.get("compares"):
            if i == 0 or made_of.runs[i - 1].n != run.n:
                out["answers"].append({"n": run.n, "what": "compare", "quote": one["quote"], **_compared(said, [each for each in made_of.runs if each.n == run.n], answer)})
                if out["answers"][-1]["value"] is not None and not out["caution"]:
                    out["caution"] = UPPER_ESTIMATE if made_of.kind == "scarf" else NOT_A_STRENGTH
            continue
        held, changes = _worked_on(said, run, made_of.runs)
        out["cases"] += bool(changes)
        lead = f"With {', '.join(each['words'] for each in changes)}: " if changes else ""
        if held.problem or held.missing or held.waits:
            why = held.problem or f"it still needs {'; '.join(held.missing or held.waits)}"
            made = _entry(f"this repair cannot be worked, {why[:1].lower()}{why[1:].rstrip('.')}." if lead else f"This repair cannot be worked: {why}")
        elif held.table is None:
            made = _at_once(made_of.kind, one)
        else:
            made = answer(held, one)
            known = any(change["key"] in said["values"] or change["key"].startswith("damage.") or not change["key"].startswith("taper.") for change in changes)  # else the repair as it stands has no such size
            if known and made["value"] is not None and not run.found and (base := case(said, [one])).table is not None and made["words"] == answer(base, one)["words"]:  # said, so that it does not read as a change left out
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
        words = f"{lead}{words[:1].lower() if lead else words[:1]}{words[1:]}"
        told = made["value"] is not None and any(each["words"] == words and each["n"] != run.n for each in out["answers"])
        out["answers"].append({"n": run.n, "what": one["what"], "quote": one["quote"], **made, "words": "The answer above gives this too." if told else words})
    return out


NEXT_TO_NONE = 0.02  # of the larger: two answers this near are the same to a hand calculation


def _as_it_stands(said: dict[str, Any], runs: list[Run]) -> str:
    """The repair without a change, named by its own size of what the other cases change: each change's words with the number the repair has."""
    names = []
    for change in {each["key"]: each for run in runs for each in run.changes}.values():
        own, number = said["values"].get(change["key"], []), re.search(r"\d+(?:\.\d+)?(?![\d,/])", change["words"])
        if len(own) != 1 or "si" not in change or number is None or change.get("lowered") or not Decimal(change["si"]) or not Decimal(number[0]):
            return "the repair as described"
        names.append(f"{change['words'][:number.start()]}{shown(float(Decimal(own[0]) * Decimal(number[0]) / Decimal(change['si'])))}{change['words'][number.end():]}")
    return ", ".join(names) or "the repair as described"


def _compared(said: dict[str, Any], runs: list[Run], answer: Any) -> dict[str, Any]:
    """Which of the cases carries most, or strains its glue least, and by how much: from the same numbers that answer the other questions."""
    got, left = [], []
    for run in runs:
        name = ", ".join(each["words"] for each in run.changes) or _as_it_stands(said, runs)
        made = None if run.held.problem or run.held.missing or run.held.waits or run.held.table is None else answer(run.held, run.one)
        (left if made is None or made["value"] is None else got).append((name, made))
    if len(got) < 2:
        return _entry("The message gives no two repairs that can both be worked, so there is nothing to compare.")
    carried = runs[0].one["what"] == "load_carried"
    got.sort(key=lambda each: each[1]["value"], reverse=carried)
    (best, first), (worst, last) = got[0], got[-1]
    unit, high, low = first["unit"], max(first["value"], last["value"]), min(first["value"], last["value"])
    sizes = "; ".join(f"{name}: {shown(made['value'])} {unit}" for name, made in got)
    of = ("load carried" if runs[0].held.kind == "scarf" else "load where the glue first yields") if carried else "shear stress in the glue"
    if low <= 0 or high / low - 1 <= NEXT_TO_NONE:
        words = f"It makes next to no difference to the {of}, by this calculation. {sizes[:1].upper()}{sizes[1:]}."
    else:
        by = f"{high / low:.2f} times the load of {worst}" if carried else f"where {worst} has {high / low:.2f} times as much"
        words = f"Better by the {of}: {best}, {by}. {sizes[:1].upper()}{sizes[1:]}."
    if left:
        words += f" Not worked: {', '.join(name for name, _ in left)}."
    return _entry(words, of, first["value"], unit)


def _at_once(kind: str, one: dict[str, Any]) -> dict[str, Any]:
    """An answer the repair's values do not change."""
    if one["what"] == "peel":
        return _entry(NO_PEEL_SCARF if kind == "scarf" else NO_PEEL)
    return _entry(NO_SHARE) if one["what"] == "share_of_undamaged" else _nothing(one)


def _alike_forms(held: Case, value: float, thick: float) -> str:
    """A load for each unit of width said as the other things it may have been asked for as: the stress in the laminate, the force over the width stated,
    and the strain where the message speaks of one."""
    system = _UNITS[held.table["units"]]
    (length, size), (stress, pascal), (_, line) = system["length"], ("ksi", Decimal("6894757.293168361")) if held.table["units"] == "US" else system["stress"], system["N"]
    si = value * float(line)
    parts = [f"{shown(si / (thick * float(size)) / float(pascal))} {stress} over the laminate's thickness"]
    if held.width:
        total = si * held.width
        parts.append(f"{shown(total / (4.4482216152605 if held.table['units'] == 'US' else 1000))} {'lb' if held.table['units'] == 'US' else 'kN'} over the {shown(held.width / float(size))} {length} width")
    if held.strain:
        parts.append(f"{shown(si / held.strain * 1e6)} microstrain")
    return f" That is {', '.join(parts[:-1])}{' and ' if len(parts) > 1 else ''}{parts[-1]}."


def _warmth(held: Case) -> str:
    """What an answer of a scarf says where the strain of a change of temperature is in its number."""
    if held.kind != "scarf" or not whole_repair(held.table):
        return ""
    scarf = Scarf(held.table)
    if not scarf.change_k or scarf.shrinks_alike:
        return ""
    cure = "from the cure" if "cure" in held.table.get("temperature", {}) else ""
    return f"The strain left by {'cooling' if scarf.change_k < 0 else 'warming'} {shown(abs(scarf.change_k))} °C{' ' + cure if cure else ''} is in it."


def _limits(held: Case) -> list[str]:
    if "average" in held.table:
        return [] if held.table["even"] else ["The average shear method: the load over the length of the bond. Where stiffer plies or a stiffer side end, the shear peaks above the average, and the glue can start to yield at a lower load than this. Bending and peel are not in it either."]
    if not whole_repair(held.table):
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
    """Said with the load at which the glue first yields, wherever the message states a load: which side of it that load is on."""
    by = "" if factor == 1 else f" times the factor of safety of {factor:g}"
    if abs(load) * factor <= limit * (1 + 1e-6):
        return f" The {shown(abs(load))} {force} stated{by} is within that, so the glue stays elastic there."
    return f" The {shown(abs(load))} {force} stated{by} is past that, so the glue has yielded there."


def _nothing(one: dict[str, Any]) -> dict[str, Any]:
    return _entry(f"The repair's calculations have no answer for “{one['quote'].strip()}”, so I give none.")


def _stepped_answer(held: Case, one: dict[str, Any]) -> dict[str, Any]:
    table, what, factor = held.table, one["what"], held.factor
    if "average" in table:
        return _average_answer(held, one)
    if "size_only" in table:
        return _entry(f"The repair is {shown(table['size_only'])} {table['unit']} across, and it reaches {shown(table['each'])} {table['unit']} past the damage on each side.", "across", table["size_only"], table["unit"])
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
            return _entry(f"The margin is {_signed(kept['margin'])} on the glue's first yield, a factor of {limit / abs(load):.2f} on the load stated: {words}", "margin", kept["margin"])
        return _entry(f"{'Yes, the glue stays elastic' if kept['kept'] else 'No, the glue does not stay elastic'}: {words}", "margin", kept["margin"])
    if what in ("load_carried", "elastic_limit_load") and limit is not None:
        allows = "" if factor == 1 else f" With the factor of safety of {factor:g} that allows {shown(limit / factor)} {force}."
        said = "The glue starts to yield in shear at" if what == "elastic_limit_load" else "By hand, the repair can be followed up to where its glue starts to yield in shear,"
        return _entry(f"{said} {shown(limit)} {force}.{_alike_forms(held, limit, report['sizes']['thickness'])}{allows}{at_load}", "elastic limit load", limit, force)
    if what == "first_failure":
        return _entry(FIRST_BY_HAND + ("" if limit is None else f" The glue starts to yield in shear at {shown(limit)} {force}.{at_load}"), "elastic limit load", limit, force)
    if what == "bond_shear" and lap.get("answer"):
        peak = answer["peak_shear"]
        name = lap["steps"][peak["step"] - 1]["name"]
        strength = table["adhesive"].get("shear_strength")
        past = "" if strength is None or abs(peak["value"]) <= strength * (1 + 1e-6) else f" That is past the glue's shear strength of {shown(strength)} {stress}, so the glue yields before this load and the stress is an elastic value it does not reach."
        steps = lap["steps"]
        ends = [(n + (end == "end"), {"step": n + 1, "end": end}, abs(value)) for n, pair in enumerate(answer["shear_at_ends"]) for end, value in zip(("start", "end"), pair, strict=True)]
        here = peak["step"] - 1 + (peak["end"] == "end")  # where one step ends the next begins, and that is one place
        others = list(dict.fromkeys(_where(repair, steps, at) for place, at, value in ends if place != here and value >= ALIKE * abs(peak["value"])))
        taken = answer["boundary_forces"]
        mean = abs(taken[-1] - taken[0]) / sum(step["length"] for step in lap["steps"]) / (1000 if table["units"] == "US" else 1)  # lb/in over inches is psi, and it is given in ksi
        return _entry(f"The largest shear stress in the glue is {shown(abs(peak['value']))} {stress}, {_where(repair, lap['steps'], peak)}, in {name[:1].lower()}{name[1:]}{_as_high(others)}. "
                      f"The average along the bond is {shown(mean)} {stress}{_times(peak['value'], mean)}.{past}", "largest shear stress", abs(peak["value"]), stress)
    if what == "peel":
        return _entry(NO_PEEL)
    if what == "size":
        across = report["sizes"]["repair_diameter"]
        return _entry(f"The repair is {shown(across)} {units['length']} across.", "across", across, units["length"])
    if what == "stiffness_match":
        found = next((c for c in repair_standing(repair, table["units"], load_si)["checks"] if c["name"] == "stiffness balance"), None)
        return _nothing(one) if found is None else _entry(found["says"])
    if what == "share_of_undamaged":
        return _entry(NO_SHARE)
    if held.looked is not None and what == "needed_size":
        one = {**one, "find": next(key for key, name in FINDS.items() if name == held.looked[0])}
    if held.thin_step and what == "needed_size" and one.get("find") == "bondline":
        return _entry("The glue line is as thick as one step's plies, and no glue thickness is looked for there.")
    if what in ("needed_size", "advice") and (find := FINDS.get(one.get("find") or "", None if what == "needed_size" and one.get("find") not in ("none", None) else "step_length")):
        try:
            stated = "" if held.looked is not None or what != "needed_size" else _as_it_is(table, find)
            range_ = {} if held.looked is None else {"start": held.looked[1], "end": held.looked[2]}
            asked = {"quantity": find, "load": None if load is None else abs(load), "factor": None if factor == 1 else factor}
            found = sweep_repair(table, RepairSweep(**asked, **range_))
            if what == "needed_size" and held.looked is None and load is not None and found["pick"] == 0 and find != "steps":  # the smallest tried will do, so a smaller one may
                least = found["rows"][0]["value"]
                try:
                    found = sweep_repair(table, RepairSweep(**asked, start=least / 10, end=least))
                except RepairError:
                    pass
        except RepairError as refused:
            return _entry(f"No {find.replace('_', ' ')} can be worked: {refused}")
        pick = None if found["pick"] is None else found["rows"][found["pick"]]
        words = f"{stated}{' '.join(found['answer']) or ' '.join(found['words'])}"
        if held.stood_in:  # the size across is of a hole that is not stated
            words = re.sub(r", the repair [\d.,]+ \w+ across", "", words)
        return _entry(words, find.replace("_", " "), None if pick is None else pick["value"], found["quantity"]["unit"])
    if what == "reliability":
        return _reliable(repair_standing(repair, table["units"], load_si)["checks"])
    return _nothing(one)


def _as_it_is(table: dict[str, Any], find: str) -> str:
    """The size a repair has, said before the size it needs."""
    of, key, words = {"step_length": ("steps", "length", "Each step"), "patch_overlap": ("patch", "overlap", "The shortest plies' reach"), "cover_overlap": ("cover", "overlap", "The cover plies' reach"),
                      "bondline": ("adhesive", "thickness", "The glue line"), "steps": ("steps", "count", "The number of steps")}[find]
    size = (table.get(of) or {}).get(key)
    if size is None or isinstance(size, list):
        return ""
    return f"{words} is {shown(size)}{'' if find == 'steps' else ' ' + _UNITS[table['units']]['length'][0]} as described. "


ALIKE = 0.98  # of the largest: a place this near to it is named with it


def _as_high(places: list[str]) -> str:
    """The other places where the shear is as large as at its peak, for a reader who asks where it is."""
    return f", and as high, within 2 %, {' and '.join(places)}" if places else ""


def _where(repair: Any, steps: list[dict[str, Any]], peak: dict[str, Any]) -> str:
    """Where along the bond the largest shear is, in words of the repair."""
    if peak["step"] == 1 and peak["end"] == "start":
        return "at the outer edge of the patch" if repair.external or repair.cover_angles else "at the outer edge of the cut"
    if peak["step"] == len(steps) and peak["end"] == "end":
        return "at the edge of the hole" if repair.external else "at the edge of the opening"
    return f"at the {'outer' if peak['end'] == 'start' else 'inner'} end of step {peak['step']} from the outside"


def _reliable(checks: list[dict[str, Any]]) -> dict[str, Any]:
    odd = [c["says"] for c in checks if c["verdict"] == "warn"]
    return _entry("What to weigh before you rely on it: " + " ".join(odd) if odd else "The checks of the hand calculation find nothing against it. " + NOT_A_STRENGTH)


_FAILS = {"bond": "the glue fails", "laminate": "the laminate", "patch": "the patch"}


def _average_answer(held: Case, one: dict[str, Any]) -> dict[str, Any]:
    """An answer of the average shear method: the load over the length of the bond against the glue's strength, and the members' own over their thickness."""
    table, what, factor = held.table, one["what"], held.factor
    system = _UNITS[table["units"]]
    force, unit, (stress, per) = system["N"][0], system["length"][0], ("ksi", 1000.0) if table["units"] == "US" else (system["stress"][0], 1.0)
    load, run, tau, mean = table["load"], table["run"], table["tau"], table["average"]
    by = "" if factor == 1 else f" times the factor of safety of {factor:g}"
    along = f"over the {shown(run)} {unit} of the {'slope' if held.kind == 'scarf' else 'bond'}" if run else ""
    if what in ("average_shear", "bond_shear"):
        if mean is None:
            return _nothing(one)
        words = f"The average shear stress in the glue is {shown(mean / per)} {stress}: {shown(load)} {force} {along}."
        if what == "bond_shear":
            words = f"The shear stress in the glue is {shown(mean / per)} {stress}, {shown(load)} {force} {along}. The two sides are alike, so it is the same all along and has no peak." if table["even"] else \
                f"The shear stress in the glue is {shown(mean / per)} {stress} on average, {shown(load)} {force} {along}. Where stiffer plies end it peaks above that. " \
                "To have the peak, state the plies' moduli and order and the glue's shear modulus and thickness."
        if tau:
            words += f" That is {shown(mean / tau * 100)} % of the glue's shear strength of {shown(tau / per)} {stress}."
        return _entry(words, "average shear stress", mean / per, stress)
    unheld = [member for member, value in table["members"].items() if value is None]
    but = "" if not unheld else f" The {unheld[0]}'s own strength is not stated, so it is not checked." if len(unheld) == 1 and unheld != ["patch"] else \
        "" if unheld == ["patch"] else " The laminate's own strength is not stated, so it is not checked."
    held_by = [(value, member) for member, value in table["members"].items() if value is not None]
    if what == "needed_size":
        if one.get("find") not in ("scarf", "none", None):
            return _nothing(one)
        need = load * factor * table["share"] / tau
        slope = f", {shown(need / table['deep'])} to 1 or {math.degrees(math.atan(table['deep'] / need)):.1f}°" if table["deep"] else ""
        has = f"The scarf is {shown(run)} {unit} long on each side as described. " if run else ""
        weakest = min(held_by, default=None)
        past = f" But the {weakest[1]} itself carries only {shown(weakest[0])} {force}, so no scarf carries this load." if weakest and weakest[0] < load * factor * (1 - 1e-6) else ""
        return _entry(f"{has}The scarf has to be {shown(need)} {unit} long on each side{slope}, for the average shear to stay within the glue's {shown(tau / per)} {stress} at {shown(load)} {force}{by}.{past}", "scarf length", need, unit)
    glue = table["glue"]
    if glue is None:
        return _nothing(one)
    least, first = min([(glue, "glue"), *held_by])
    carries = f"{shown(least)} {force}, where the {'glue reaches its shear strength on average' if first == 'glue' else first + ' reaches its strength'} first"
    others = "".join(f" The {name} alone would carry {shown(value)} {force}." for value, name in [(glue, "glue"), *held_by] if name != first)
    form = _alike_forms(held, least, table["whole"]) if table["whole"] else ""
    name = "load carried"
    if what in ("margin", "holds") and load:
        margin = least / load / factor - 1
        words = f"the repair carries {carries}, against the {shown(load)} {force} asked{by}.{others}{but}"
        if what == "margin":
            return _entry(f"The margin is {_signed(margin)}, a factor of {least / load:.2f} on the load stated: {words}", "margin", margin)
        return _entry(f"{'No' if margin < -1e-6 else 'Yes, as far as it is checked' if but else 'Yes'}: {words}", "margin", margin)
    if what == "elastic_limit_load":
        return _entry(f"The glue reaches its shear strength on average at {shown(glue)} {force}.{_alike_forms(held, glue, table['whole']) if table['whole'] else ''}{_at_the_load(glue, load, factor, force) if load and table['even'] else ''}", "elastic limit load", glue, force)
    if what == "first_failure":
        return _entry(f"The {first} gives out first, at {shown(least)} {force}.{form}{others}{but}", name, least, force)
    if what == "load_carried":
        allows = "" if factor == 1 else f" With the factor of safety of {factor:g} that allows {shown(least / factor)} {force}."
        return _entry(f"The repair carries {carries}.{form}{allows}{others}{but}", name, least, force)
    if what == "share_of_undamaged":
        own = table["members"]["laminate"]
        return _entry("The laminate's own strength is not stated, so there is no undamaged strength to take a share of.") if own is None else \
            _entry(f"The repair carries {min(least / own, 1) * 100:.0f} % of what the undamaged laminate carries: {carries}, against {shown(own)} {force}.", "share of undamaged", min(least / own, 1))
    if what == "advice":
        if first != "glue":
            return _entry(f"The {first} gives out first, at {shown(least)} {force}, so a longer scarf or a stronger glue does not raise the load.")
        return _entry(f"The glue gives out first, at {shown(least)} {force}, so a longer, gentler scarf or a stronger glue raises the load in proportion{others and ', up to where a member gives out'}.{others}")
    if what == "reliability":
        return _entry("It is the average shear of a hand calculation, not a test. "
                      + ("" if table["even"] else "Where stiff plies end, the shear peaks above the average; to have the peak, state the plies' moduli and order and the glue's shear modulus and thickness. ")
                      + "Bending, peel, heat and moisture, and flaws in the glue are not in it.")
    return _nothing(one)


def _scarf_answer(held: Case, one: dict[str, Any]) -> dict[str, Any]:
    table, what, factor = held.table, one["what"], held.factor
    if "average" in table:
        return _average_answer(held, one)
    if "size_only" in table:
        slope = "" if table["slope"] is None else f", {shown(table['slope'])} to 1 or {math.degrees(math.atan(1 / table['slope'])):.1f}°"
        across = "" if table["across"] is None else f" The cut is {shown(table['across'])} {table['unit']} across at the top."
        return _entry(f"The scarf is {shown(table['size_only'])} {table['unit']} long on each side{slope}.{across}", "scarf length", table["size_only"], table["unit"])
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
                return _entry(f"The margin is {_signed(margin)}, a factor of {strong['load'] / load:.2f} on the load stated: {words}", "margin", margin)
            return _entry(f"{'No' if margin < -1e-6 else 'Yes, as far as it is checked' if unheld else 'Yes'}: {words}", "margin", margin)
        if what == "first_failure" and [each["what"] for each in held.beside].count("load_carried"):  # the load is given under its own question
            return _entry(f"{first[:1].upper()}{first[1:]} first.{but}", "load carried", strong["load"], force)
        if what in ("load_carried", "first_failure"):
            allows = "" if factor == 1 else f" With the factor of safety of {factor:g} that allows {shown(strong['load'] / factor)} {force}."
            short = f" That is less than the {shown(load)} {force} stated{by}." if load and strong["load"] < load * factor * (1 - 1e-6) else ""
            return _entry(f"{against[:1].upper()}{against[1:]}.{_alike_forms(held, strong['load'], report['shape']['thickness'])}{allows}{short}{but}", "load carried", strong["load"], force)
        if what == "elastic_limit_load":
            limit = report["bond"]["elastic_limit"]
            return _entry(f"The glue reaches its elastic limit at {shown(limit)} {force}.{_alike_forms(held, limit, report['shape']['thickness'])}{_at_the_load(limit, load, factor, force) if load else ''}", "elastic limit load", limit, force)
        if what == "share_of_undamaged":
            share = strong["of_undamaged"]
            return _entry("The laminate's own strength is not stated, so there is no undamaged strength to take a share of." if share is None else
                          f"The repair carries {share * 100:.0f} % of what the undamaged laminate carries.", "share of undamaged", share)
    if what == "bond_shear" and load and report["along"]:
        top, x, run = report["along"]["peak"]["shear_stress"], report["along"]["peak"]["x"], report["shape"]["length"]
        where = "at the top of the slope, at the patch's outer edge" if x < 1e-6 * run else "at the bottom of the slope" if abs(x - run) < 1e-6 * run else \
            f"{shown(x)} {length_unit} down the {shown(run)} {length_unit} slope from the patch's outer edge"
        past = "" if not strong or load <= report["bond"]["elastic_limit"] * (1 + 1e-6) else " The glue has reached its shear strength there and yields."
        x_at, shear = report["along"]["x"], report["along"]["shear_stress"]
        tops = [x_at[i] for i in range(len(shear)) if shear[i] >= ALIKE * top and abs(x_at[i] - x) > 0.05 * run and all(shear[i] > shear[j] for j in (i - 1, i + 1) if 0 <= j < len(shear))] if not past else []

        def place(at: float) -> str:
            return "at the top of the slope" if at < 1e-6 * run else "at the bottom of the slope" if abs(at - run) < 1e-6 * run else f"{shown(at)} {length_unit} down it"
        mean = float(np.trapezoid(report["along"]["shear_stress"], report["along"]["x"])) / run
        return _entry(f"The largest shear stress in the glue is {shown(top)} {stress_unit}, {where}{_as_high([place(at) for at in tops][:3])}. The average along the slope is {shown(mean)} {stress_unit}{_times(top, mean)}.{past}", "largest shear stress", top, stress_unit)
    if what == "stiffness_match":
        own = report["shape"]
        return _scarf_stiffness(Scarf(table), one) if own else _nothing(one)
    if what == "advice" and strong:
        return _scarf_advice(report, load, factor, force, length_unit)
    if what == "peel":
        return _entry(NO_PEEL_SCARF)
    if what in ("needed_size", "size"):
        shape, need = report["shape"], report["lengths"].get("whole")
        has = "" if not shape["length"] or shape["found"] else f"The scarf is {shown(shape['length'])} {length_unit} long on each side as described, {shown(shape['slope'])} to 1 or {shape['angle']:.1f}°."
        if what == "size":
            return _entry(has.replace(" as described", "") or f"The scarf is {shown(shape['length'])} {length_unit} long on each side.", "scarf length", shape["length"], length_unit)
        if what == "needed_size" and one.get("find") not in ("scarf", "none", None):
            return _nothing(one)
        if load and need:
            return _entry(f"{has + ' ' if has else ''}The scarf has to be {shown(need['length'])} {length_unit} long, {shown(need['slope'])} to 1 or {need['angle']:.1f}°, to carry {shown(load)} {force}{by}.", "scarf length", need["length"], length_unit)
        if load:
            return _entry(f"{has + ' ' if has else ''}No scarf length carries {shown(load)} {force}{by}: the laminate or the patch reaches its strength first.")
    if what == "reliability":
        return _entry("It is an estimate by hand, not a test: " + "; ".join(report["not_checked"][:4]) + " are not in it.")
    return _nothing(one)


def _scarf_stiffness(scarf: Scarf, one: dict[str, Any]) -> dict[str, Any]:
    """The patch's modulus along the load against that of the plies it stands in for."""
    def modulus(side: Any) -> float:
        return side.modulus if side.modulus is not None else 1.0 / float(np.linalg.inv(side.matrix(0.0, side.thickness_m))[0, 0]) / side.thickness_m
    ratio = modulus(scarf.patch) / modulus(scarf.laminate.removed(scarf.depth_m))
    if not math.isfinite(ratio):
        return _nothing(one)
    how = "the same" if abs(ratio - 1) < 0.005 else f"{ratio:.2f} times that"
    return _entry(f"The patch's modulus along the load is {how} {'as' if how == 'the same' else 'of'} that of the plies it stands in for.".replace("that of that of", "that of"), "stiffness ratio", ratio)


def _scarf_advice(report: dict[str, Any], load: float | None, factor: float, force: str, length_unit: str) -> dict[str, Any]:
    """What would raise the load, from what gives out first and the length worked for the load asked."""
    strong, need, shape = report["strength"], report["lengths"].get("whole"), report["shape"]
    if strong["first"] != "bond":
        return _entry(f"The {strong['first']} gives out first, at {shown(strong['load'])} {force}, so a longer scarf or a stronger glue does not raise the load much: the {strong['first']}'s own strength does.")
    words = f"The glue gives out first, at {shown(strong['load'])} {force}, so a longer, gentler scarf or a stronger glue raises the load."
    if load and need and shape["length"] and need["length"] > shape["length"]:
        by = "" if factor == 1 else f" times the factor of safety of {factor:g}"
        words += f" To carry {shown(load)} {force}{by} the scarf has to be {shown(need['length'])} {length_unit} long, {shown(need['slope'])} to 1."
    return _entry(words)


def field_of(words: str) -> str:
    """The card's field a missing value belongs to, from the engine's words for it."""
    for name, pattern in (("glue", r"^the adhesive's"), ("cover", r"cover"), ("taper", r"steps?\b|^the scarf's|flat bottom|^the number of plies in"), ("patch", r"^the patch's|shortest patch plies|the patch's \d+ plies"),
                          ("laminate", r"^the laminate's"), ("damage", r"hole|damage")):
        if re.search(pattern, words):
            return name
    return "loads"

