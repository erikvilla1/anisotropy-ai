"""One change to a stepped patch repair, made on a copy of its repair file and worked before and after (ADR-0136).

"Make each step 0.5 in" is one `RepairChange`: a quantity set to a value, in the unit the engineer wrote or the file's. "Add a
step" is another: steps added, removed or set to a number, or the same plies regrouped into more or fewer steps. `change_repair`
writes the repair file the change gives; the file given is never changed and nothing is analysed there. `preview_change` reads
both files by the engine's own rules, works both by hand (ADR-0130, ADR-0131) and returns both, with the change in one sentence:
what the engineer reads before applying it. Applying is the engineer's: no function here keeps a change.

A step is one group of plies. In a flush repair a new step cuts one group deeper into the laminate, and the patch takes the
angles of the plies removed unless the file lists the patch's own plies. A patch whose plies are listed (every patch bonded on
top, and a flush patch with its own layup) needs the angles of a new step's plies, and a change without them is refused: no
angle is guessed (ADR-0003). A new step of a patch bonded on top is its shortest, on top; of a flush patch with its own layup,
its deepest.

"Use titanium plies of 0.5 mm for the patch, E 110 GPa, Poisson's ratio 0.31" is one `describe` change (ADR-0136 amendment 2):
values of the repair file stated as the engineer states them (`Stated`), each a path of the file and a number in its unit, a
count, a list or a choice. A table whose material is stated is a new one: the material it held goes, its layup and its overlap
stay unless stated. A typed ply given another name or another modulus is another material too, and leaves its strengths, its fracture energies
and the like behind (amendment 19). A ply isotropic in its plane is stated by E and its Poisson's ratio, its shear modulus E / 2 (1 + nu) worked
here; isotropic in every direction, its constants through the thickness follow too. Units stated are the file's from then on, every
value kept converted. Nothing is filled in that is not stated: the reader (`repair_from_dict`) refuses what is missing.
"""

from __future__ import annotations

import copy
import math
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, model_serializer, model_validator

from ..another_material import left_behind
from ..library import cited, find_dataset, library_adhesive, library_material
from ..units import UNIT_SYSTEMS, to_si
from .description import GAUGE_FACES, PANEL_HOLDS, PATCH_SHAPES, REPAIR_KINDS, WEAVES, RepairError
from .ranges import kept_ranges
from .repair_file import DELAMINATION_LAW, ENERGIES, EVERY_ENERGY, SHEAR_LAW, STRENGTHS, THROUGH, WOVEN_ENERGIES

# What a change may set: the table and key of the repair file, the kind of quantity (units.py) and its name in a sentence.
QUANTITIES: dict[str, tuple[str, str, str, str]] = {
    "step_length": ("steps", "length", "length", "the step length"),
    "bondline": ("adhesive", "thickness", "length", "the bondline's thickness"),
    "load": ("applied", "load", "N", "the load"),
    "damage": ("damage", "diameter", "length", "the damage's diameter"),
    "cover_overlap": ("cover", "overlap", "length", "the cover plies' overlap"),
    "patch_overlap": ("patch", "overlap", "length", "the patch's overlap past the hole's edge"),
}
Quantity = Literal["step_length", "bondline", "load", "damage", "cover_overlap", "patch_overlap"]

# What a description may state (ADR-0136 amendment 2): each path of the repair file, and what its value is: a number of a kind of
# units.py (in the unit written, or the file's), a ratio, a count, an angle of a layup (a path stated once per ply), a choice or words.
MATERIAL_TABLES = ("parent", "patch", "cover")
TABLE_WORDS = {"parent": "the laminate", "patch": "the patch", "cover": "the cover plies"}
_GIVEN_NO_NAME = re.compile(r"The (?:laminate|patch|cover) ply as described")  # the name a typed material stated with none is written with
MATERIAL_STATED: dict[str, str] = {
    "library": "library", "name": "words", "isotropic": "choice", "E": "modulus", "nu": "ratio", "E1": "modulus", "E2": "modulus",
    "G12": "modulus", "nu12": "ratio", "ply_thickness": "length", "E3": "modulus", "G13": "modulus", "G23": "modulus", "nu13": "ratio",
    "nu23": "ratio",
}
PLACED_STATED: dict[str, str] = {"layup": "angle", "plies": "count"}
# How a table's fibres run (ADR-0197), stated apart from its material: a typed ply's weave changes which fracture energies it states, and
# a library material's record says its own, which the reader holds a stated one to (ADR-0219).
WEAVE_STATED: dict[str, str] = {"weave": "choice"}
STATED_PATHS: dict[str, str] = {
    "units": "choice", "kind": "choice",
    **{f"{table}.{key}": kind for table in MATERIAL_TABLES for key, kind in (MATERIAL_STATED | PLACED_STATED | WEAVE_STATED).items()},
    "damage.diameter": "length", "steps.count": "count", "steps.plies": "count", "steps.length": "length",
    "cover.overlap": "length", "patch.overlap": "length", "patch.shape": "choice", "panel.held": "choice",
    "panel.gauge": "length", "panel.gauge_face": "choice",
    "adhesive.shear_modulus": "stress", "adhesive.thickness": "length", "adhesive.shear_strength": "stress", "adhesive.poisson": "ratio",
    "adhesive.peel_strength": "stress", "adhesive.library": "library", "panel.length": "length", "panel.width": "length", "applied.load": "N",
}
StatedPath = Literal[tuple(STATED_PATHS)]  # type: ignore[valid-type]
REPEATED = ("steps.length", *(f"{table}.layup" for table in MATERIAL_TABLES))  # a list: a value stated once for each of its items
CHOICES = {"units": tuple(UNIT_SYSTEMS), "kind": REPAIR_KINDS, "patch.shape": PATCH_SHAPES, "panel.held": PANEL_HOLDS, "panel.gauge_face": GAUGE_FACES,
           **{f"{table}.isotropic": ("in its plane", "in every direction") for table in MATERIAL_TABLES},
           **{f"{table}.weave": WEAVES for table in MATERIAL_TABLES}}
# The kind of every number a repair file may hold, so a change of units converts what it keeps (None: a ratio or a count).
MATERIAL_KINDS = {**{key: "modulus" for key in ("E1", "E2", "G12", "E3", "G13", "G23")}, "ply_thickness": "length",
                  **{key: "stress" for key in STRENGTHS}, **{key: "N" for key in EVERY_ENERGY},
                  **{key: "stress" for key in ("shear_yield", "shear_hardening", "shear_damage_onset")}}
FILE_KINDS: dict[str, dict[str, str]] = {
    **{table: dict(MATERIAL_KINDS) for table in MATERIAL_TABLES},
    "damage": {"diameter": "length"}, "steps": {"length": "length"},
    "adhesive": {"shear_modulus": "stress", "thickness": "length", "shear_strength": "stress", "peel_strength": "stress", "peel_energy": "N",
                 "shear_energy": "N"},
    "pocket": {"E": "modulus"},
    "delamination": {key: {"stiffness": "stress per length", "strength": "stress", "energy": "N"}[key.split("_")[1]] for key in DELAMINATION_LAW},
    "panel": {"length": "length", "width": "length", "gauge": "length"}, "applied": {"load": "N"},
}
# The numbers a repair file holds that no unit system changes: with FILE_KINDS, every number there is (ADR-0136 amendment 12).
NO_UNIT = {"nu12", "nu13", "nu23", "nu", "poisson", "count", "plies", "layup", "shear_hardening_power", "shear_damage_rate", "shear_damage_most"}
FILE_KINDS["cover"] |= {"overlap": "length"}
FILE_KINDS["patch"] |= {"overlap": "length"}
LAMINA = ("E1", "E2", "G12", "nu12")  # a typed ply's constants in its plane
OF_A_MATERIAL = ("name", "weave", *LAMINA, "ply_thickness", *THROUGH, *STRENGTHS, *EVERY_ENERGY, *SHEAR_LAW)  # what a typed ply's table holds of its material
ANOTHER = "another material"  # stands for the ply itself: left behind wherever it is another, also where nothing else is
MATERIAL_KEYS = {"library", "dataset", "name", "weave", "E1", "E2", "G12", "nu12", "ply_thickness", *THROUGH, *STRENGTHS, *EVERY_ENERGY, *SHEAR_LAW}


class Stated(BaseModel):
    """One value of a repair as the engineer states it: the path of the repair file it is, and a number (`value`, in `unit` as
    written or the file's own when none) or words (`text`: a choice, a library material's id or a typed material's name)."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    path: StatedPath
    value: float | None = None
    text: str | None = Field(default=None, max_length=80)
    unit: str | None = Field(default=None, max_length=20)

    @model_validator(mode="after")
    def _checked(self) -> "Stated":
        kind = STATED_PATHS[self.path]
        if kind in ("choice", "library", "words"):
            if not (self.text or "").strip() or self.value is not None or self.unit is not None:
                raise ValueError(f"{self.path} is stated in words, with no number and no unit")
            if kind == "choice" and self.text not in CHOICES[self.path]:
                raise ValueError(f"{self.path} is one of {', '.join(CHOICES[self.path])}, not {self.text!r}")
            return self
        if self.value is None or self.text is not None:
            raise ValueError(f"{self.path} is stated as a number")
        if kind in ("ratio", "count", "angle") and self.unit is not None:
            raise ValueError(f"{self.path} takes no unit")
        if kind == "count" and (self.value != int(self.value) or self.value < 1):
            raise ValueError(f"{self.path} is a whole number of 1 or more, not {self.value:g}")
        if kind == "angle" and not -90 <= self.value <= 180:
            raise ValueError(f"{self.value:g}° is not a ply angle: give one from -90° to 180°")
        return self


COUNT_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve"}


class RepairChange(BaseModel):
    """One change. `set`: `quantity` to `value`, in `unit` (as the engineer wrote it) or the file's own when none is given.
    `add_steps`, `remove_steps`: `count` steps, with the `angles` of a new step's plies where the patch's plies are listed.
    `set_steps`: the number of steps is `count`. `regroup`: the same plies in steps of `count` plies each. `regroup_steps`: the
    same plies in `count` steps."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    action: Literal["set", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps", "describe"]
    quantity: Quantity | None = None
    value: float | None = None
    unit: str | None = Field(default=None, max_length=20)
    count: int | None = Field(default=None, ge=1, le=40, strict=True)
    angles: tuple[float, ...] | None = Field(default=None, max_length=40)
    stated: tuple[Stated, ...] | None = Field(default=None, max_length=160)

    @model_serializer(mode="wrap")
    def _dumped(self, handler: SerializerFunctionWrapHandler) -> dict:
        """A change as before descriptions were added: `stated` only on a description."""
        dumped = handler(self)
        if self.stated is None:
            dumped.pop("stated", None)
        return dumped

    @model_validator(mode="after")
    def _checked(self) -> "RepairChange":
        if (self.action == "describe") != (self.stated is not None):
            raise ValueError("A description states its values, and only a description does")
        if self.action == "describe":
            if not self.stated:
                raise ValueError("A description states at least one value")
            if any(value is not None for value in (self.quantity, self.value, self.unit, self.count, self.angles)):
                raise ValueError("A description states its values, and takes no quantity, value, unit, count or angles of its own")
            once = [entry.path for entry in self.stated if entry.path not in REPEATED]
            twice = sorted({path for path in once if once.count(path) > 1})
            if twice:
                raise ValueError(f"A description states {', '.join(twice)} once")
            return self
        if self.action == "set":
            if self.quantity is None or self.value is None:
                raise ValueError("A value is set by its quantity and its value")
            if self.count is not None or self.angles is not None:
                raise ValueError("A value that is set takes no count and no angles")
        else:
            if self.quantity is not None or self.value is not None or self.unit is not None:
                raise ValueError("A change of steps takes a count, and no quantity, value or unit")
            if self.count is None:
                raise ValueError("A change of steps needs a count")
            if self.angles is not None and self.action in ("remove_steps", "regroup", "regroup_steps"):
                raise ValueError("Only new steps take angles")
        for angle in self.angles or ():
            if not -90 <= angle <= 180:
                raise ValueError(f"{angle:g}° is not a ply angle: give one from -90° to 180°")
        return self


def shown(value: float) -> str:
    """A number as a sentence prints it, as the repair's page does (`shown` of lib/wing.ts): four significant figures, thousands
    apart by a comma, no exponent."""
    if value == 0 or not math.isfinite(value):
        return "0" if value == 0 else str(value)
    value = float(f"{value:.4g}")
    digits = max(0, 3 - math.floor(math.log10(abs(value))))
    text = f"{value:,.{digits}f}"
    return (text.rstrip("0").rstrip(".") if "." in text else text).replace("-", "−")


def tidy(value: float) -> float:
    """A converted value without the last bits of the conversion: 0.5 in is 12.7 mm, not 12.699999999999998."""
    return float(f"{value:.12g}")


def angle_words(angles) -> str:
    return "[" + "/".join(f"{angle:g}".replace("-", "−") for angle in angles) + "]"


def count_words(count: int) -> str:
    return COUNT_WORDS.get(count, str(count))


def _system(data: dict) -> dict:
    units = data.get("units") if isinstance(data, dict) else None
    if units not in UNIT_SYSTEMS:
        raise RepairError(f"units must be one of {', '.join(UNIT_SYSTEMS)}, got {units!r}")
    return UNIT_SYSTEMS[units]


def in_file_units(data: dict, value: float, unit: str | None, kind: str) -> float:
    """A value as the repair file states it: unchanged when it carries no unit, else converted from the unit it carries."""
    if unit is None:
        return value
    try:
        return tidy(to_si(value, unit, kind) / _system(data)[kind][0])
    except ValueError as error:
        words = str(error)
        if kind == "N":  # units.py names the kind by its key: say what it is
            words = words.replace("is not a N unit", "is not a unit of load per unit width").replace("for N;", "for a load per unit width;")
        raise RepairError(f"The unit as written: {words}") from error


def _steps(data: dict) -> tuple[int, int]:
    """The repair file's steps and plies in a step, as stated."""
    steps = data.get("steps")
    if not isinstance(steps, dict) or isinstance(steps.get("count"), bool) or not isinstance(steps.get("count"), int):
        raise RepairError("The repair needs [steps] with a whole number of steps")
    per = steps.get("plies", 1)
    if isinstance(per, bool) or not isinstance(per, int) or per < 1 or steps["count"] < 1:
        raise RepairError("The steps and the plies in a step are whole numbers, 1 or more")
    return steps["count"], per


def _listed(data: dict) -> list | None:
    """The patch's plies when the repair file lists them, else None (a flush patch that takes the angles of the plies removed)."""
    patch = data.get("patch")
    layup = patch.get("layup") if isinstance(patch, dict) else None
    return list(layup) if isinstance(layup, (list, tuple)) else None


def change_repair(data: dict, change: RepairChange) -> dict:
    """The repair file a change gives, as a new table. Whether the repair it states can be built is the reader's to say
    (`repair_from_dict`); what is refused here is a change that cannot be written. A range that no longer holds its value, or was
    of another material, goes with the change (ADR-0141 amendment 14)."""
    return kept_ranges(_changed(data, change), data)


def _changed(data: dict, change: RepairChange) -> dict:
    if change.action == "describe":
        return describe_repair(data, change.stated)
    system = _system(data)
    changed = copy.deepcopy(data)
    external = data.get("kind", "flush") == "external"
    if change.action == "set":
        table, key, kind, words = QUANTITIES[change.quantity]
        if change.quantity == "cover_overlap" and not isinstance(data.get("cover"), dict):
            raise RepairError("The repair has no cover plies" + (": a patch bonded on top has none." if external else ": add them on the Cover plies step first."))
        if change.quantity == "patch_overlap" and not external:
            raise RepairError("A patch's overlap belongs to a patch bonded on top: a flush patch fills its cut.")
        if not isinstance(changed.get(table), dict):
            if change.quantity != "load":
                raise RepairError(f"The repair has no [{table}] to set {words} in")
            changed[table] = {}
        value = in_file_units(data, change.value, change.unit, kind)
        if change.quantity != "load" and value <= 0:
            raise RepairError(f"{words[0].upper()}{words[1:]} must be more than zero, got {shown(value)} {system[kind][1]}")
        changed[table][key] = value
        return changed
    steps, per = _steps(data)
    listed = _listed(data)
    if isinstance(data["steps"].get("length"), (list, tuple)):
        raise RepairError("The steps have lengths of their own, one for each ledge, and a change in the number of steps leaves the list "
                          "a ledge short or over: set one length for every step first, or state the new lengths")
    if change.action in ("regroup", "regroup_steps"):
        total = steps * per
        divide = ", ".join(str(n) for n in range(1, total + 1) if total % n == 0)
        if total % change.count:
            raise RepairError(f"{total} plies cannot be grouped in steps of {change.count}: steps of {divide} divide them" if change.action == "regroup" else
                              f"{total} plies cannot be cut in {change.count} equal steps: {divide} steps divide them")
        each = change.count if change.action == "regroup" else total // change.count
        changed["steps"]["count"] = total // each
        if each != 1 or "plies" in changed["steps"]:
            changed["steps"]["plies"] = each
        return changed
    target = change.count if change.action == "set_steps" else steps + change.count if change.action == "add_steps" else steps - change.count
    if target < 1:
        raise RepairError(f"The repair has {steps} {'step' if steps == 1 else 'steps'}: at least one must stay")
    added = target - steps
    if added > 0:
        needed = added * per
        if listed is None:
            if change.angles is not None:
                raise RepairError("This patch takes the angles of the plies its steps remove: a new step's plies are not stated")
        else:
            if change.angles is None or len(change.angles) != needed:
                raise RepairError(f"{'One new step needs' if added == 1 else f'{added} new steps need'} the {'angle of its ply' if needed == 1 else f'angles of {needed} plies'}: "
                                  f"the patch's plies are listed, {'from the laminate upward' if external else 'deepest first'}, and no angle is guessed")
            angles = list(change.angles)
            changed["patch"]["layup"] = listed + angles if external else angles + listed
    elif added < 0:
        if change.angles is not None:
            raise RepairError("Only new steps take angles")
        if listed is not None:
            gone = -added * per
            changed["patch"]["layup"] = listed[:len(listed) - gone] if external else listed[gone:]
    changed["steps"]["count"] = target
    return changed


def in_units(data: dict, units: str) -> dict:
    """The repair file in another unit system: every number it keeps converted, so it states the same repair. A number this does not
    know the kind of is refused, never kept as it was: 3,800 psi read as 3,800 MPa is another repair (ADR-0136 amendment 12)."""
    old, new = _system(data), UNIT_SYSTEMS[units]
    size = lambda system, kind: system["stress"][0] / system["length"][0] if kind == "stress per length" else system[kind][0]  # noqa: E731
    is_number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
    changed = copy.deepcopy(data)
    changed["units"] = units
    for table, stated in changed.items():
        if not isinstance(stated, dict):
            continue
        for key, value in stated.items():
            held, name = key.split(".", 1) if table == "range" and "." in key else (table, key)
            kind = FILE_KINDS.get(held, {}).get(name)
            if kind is None:
                if key not in NO_UNIT and any(is_number(v) for v in (value if isinstance(value, list) else [value])):
                    raise RepairError(f"[{table}]: {key} cannot be put in other units, so the repair keeps the units it is in")
                continue
            by = size(old, kind) / size(new, kind)
            stated[key] = [tidy(v * by) if is_number(v) else v for v in value] if isinstance(value, list) else tidy(value * by) if is_number(value) else value
    return changed


def _isotropic_in_plane(table: dict) -> bool:
    """Whether a typed material is isotropic in its plane: E1 = E2 and G12 = E1 / 2 (1 + nu12), so a ply's angle changes nothing."""
    try:
        e1, e2, g12, nu = (float(table[key]) for key in ("E1", "E2", "G12", "nu12"))
    except (KeyError, TypeError, ValueError):
        return False
    return "library" not in table and math.isclose(e1, e2, rel_tol=1e-9) and math.isclose(g12, e1 / (2 * (1 + nu)), rel_tol=1e-6)


_ITS_OWN = {"parent": "laminate|parent|skin|panel", "patch": "patch", "cover": "cover"}
_WHICH_PLIES = {table: re.compile(rf"(?:\b(?:the|a|its|our|ply|plies|{own})\b(?:'s)?\s*)+", re.I) for table, own in _ITS_OWN.items()}


def _no_name(table: str) -> str:
    return f"The {table if table != 'parent' else 'laminate'} ply as described"


def _says_which(table: str, name: object) -> bool:
    """Whether a name says only whose plies they are, which they still are when their material is another: "the patch ply" of the patch. "New material"
    is another material, and so is "as the laminate" of a patch."""
    return str(name).strip().lower() == _no_name(table).lower() or bool(_WHICH_PLIES[table].fullmatch(str(name).strip()))


def _of_another(table: str, held: dict, now: dict, stated: set[str]) -> list[str]:
    """What a typed ply held of the material before, where what is `stated` of it `now` makes it another (`another_material.left_behind`; ADR-0136
    amendment 19): another name, its modulus along the fibres, or its four constants in the plane stated anew, as a bonded joint's ply. Its strengths,
    its fracture energies and its shear's law were measured on the one before. On its modulus alone it keeps the constants it cannot be worked
    without, and a sentence says that they stand; `ANOTHER` is among the keys wherever the ply is another."""
    if "library" in held or "E1" not in held:
        return []
    whole = set(LAMINA) <= stated
    if "name" in stated and _says_which(table, now["name"]):
        now, stated = {key: value for key, value in now.items() if key != "name"}, stated - {"name"}
    stays = ("weave", *LAMINA[1:], "ply_thickness", *(() if whole else THROUGH))
    return left_behind({**held, ANOTHER: True}, now, stated, (*OF_A_MATERIAL, ANOTHER), stiffness=LAMINA if whole else ("E1",), names=("name",), stays=stays, sized=False)


def left_of_before(data: dict, changed: dict) -> dict[str, float | str]:
    """What a change took out of the repair because it was measured on a material a ply no longer has, by path, in the units of `changed`: the
    strengths, the fracture energies and the like of each ply, and the law between the patch's plies. The constants another material states or its library
    record holds are replaced, so they are not among them."""
    if repair_unstated(data):
        return {}
    before, out = data if data["units"] == changed["units"] else in_units(data, changed["units"]), {}
    for table in (*MATERIAL_TABLES, "delamination"):
        held, now = before.get(table), changed.get(table)
        if not isinstance(held, dict) or not isinstance(now, dict) and table != "delamination":
            continue
        keys = DELAMINATION_LAW if table == "delamination" else ("ply_thickness", *THROUGH, *STRENGTHS, *EVERY_ENERGY, *SHEAR_LAW)
        out |= {f"{table}.{key}": held[key] for key in keys if key in held and key not in (now or {})}
    return out


def _stated_material(table: str, given: dict[str, Stated], kept: dict, data: dict) -> dict:
    """A material table as stated: the library's material, or one typed in full or isotropic by E and its Poisson's ratio; the
    table's layup and overlap kept unless stated. Nothing is filled in: the reader refuses a typed material missing a constant."""
    where = TABLE_WORDS[table]
    number = lambda key: in_file_units(data, given[key].value, given[key].unit, MATERIAL_STATED[key]) if MATERIAL_STATED[key] != "ratio" else given[key].value  # noqa: E731,E501
    typed = [key for key in given if key not in ("library", "ply_thickness")]
    if not ({"library", "E", "nu"} & set(given)) and (set(given) <= {"ply_thickness"} or ("library" not in kept and "E1" in kept)):
        if "isotropic" in given:
            raise RepairError(f"{where[0].upper()}{where[1:]}: an isotropic material is stated by E and its Poisson's ratio")
        new = dict(kept)  # a ply's thickness, or a constant of a material typed already: the rest of the material stays, unless it is another now
        now = {key: given[key].text.strip() if key == "name" else number(key) for key in given}
        for key in _of_another(table, kept, now, set(now)):
            new.pop(key, None)
        new |= now
        if "name" not in new:
            new["name"] = _no_name(table)
        return new
    new = {key: value for key, value in kept.items() if key not in MATERIAL_KEYS}
    if "library" in given:
        if typed:
            raise RepairError(f"{where[0].upper()}{where[1:]}: a material is the library's or typed in full, never half of each; "
                              f"the description gives a library material and {', '.join(typed)}")
        new["library"] = given["library"].text.strip()
        if "ply_thickness" in given:
            new["ply_thickness"] = number("ply_thickness")
        return new
    if "E" in given or "nu" in given:
        orthotropic = [key for key in ("E1", "E2", "G12", "nu12") if key in given]
        if orthotropic:
            raise RepairError(f"{where[0].upper()}{where[1:]}: a ply is isotropic in its plane by E and its Poisson's ratio, or typed by E1, E2, "
                              f"G12 and nu12; the description gives E or nu and {', '.join(orthotropic)}")
        if "E" not in given or "nu" not in given:
            raise RepairError(f"{where[0].upper()}{where[1:]}: a ply isotropic in its plane needs E and its Poisson's ratio, from which its "
                              "shear modulus is worked; the description gives " + ("E alone" if "E" in given else "its Poisson's ratio alone"))
        modulus, nu = number("E"), given["nu"].value
        if not -1 < nu < 0.5:
            raise RepairError(f"{where[0].upper()}{where[1:]}: an isotropic material's Poisson's ratio is between -1 and 0.5, got {nu:g}")
        new |= {"E1": modulus, "E2": modulus, "G12": tidy(modulus / (2 * (1 + nu))), "nu12": nu}
        if given.get("isotropic") is not None and given["isotropic"].text == "in every direction":
            new |= {"E3": modulus, "G13": new["G12"], "G23": new["G12"], "nu13": nu, "nu23": nu}
    elif "isotropic" in given:
        raise RepairError(f"{where[0].upper()}{where[1:]}: an isotropic material is stated by E and its Poisson's ratio")
    for key in ("E1", "E2", "G12", "nu12", "E3", "G13", "G23", "nu13", "nu23"):
        if key in given:
            new[key] = number(key)
    if "ply_thickness" in given:
        new["ply_thickness"] = number("ply_thickness")
    new["name"] = given["name"].text.strip() if "name" in given else _no_name(table)
    return new


WEAVE_WORDS = {"tape": "a unidirectional tape", "woven": "a woven fabric"}
OWN_PLY = {"patch": "the laminate's", "cover": "the patch's"}  # whose ply a table with no material of its own is made of


def _woven(where: str, table: dict, weave: str) -> dict:
    """A material table with its weave stated (ADR-0197, as the page's `withWeave`): a typed ply writes "woven" and leaves the key out
    for a tape, as the file reads it, and the fracture energies that belong to the other weave leave the table, so the engine asks for
    the new weave's. A weave belongs to a material, so plies made of another table's ply, or a library material whose record says the
    other weave, are refused in plain words: a woven one is another material, never this one relabelled (ADR-0219)."""
    said = f"{TABLE_WORDS[where][0].upper()}{TABLE_WORDS[where][1:]}"
    if "library" not in table and "E1" not in table:
        raise RepairError(f"{said}'s plies are {OWN_PLY.get(where, 'its own')} ply, so their weave is that ply's: {WEAVE_WORDS[weave]} "
                          f"for {TABLE_WORDS[where]} is a material of its own, a library one of that weave or one typed by its constants")
    if "library" in table:
        try:
            record = library_material(table["library"], table.get("dataset"))
        except ValueError as error:
            raise RepairError(str(error)) from error
        found = "woven" if record.woven else "tape"
        if found != weave:
            raise RepairError(f"{said} is the library's {record.name}, {WEAVE_WORDS[found]} by its record: {WEAVE_WORDS[weave]} is another "
                              "material, a library one of that weave or one typed by its constants")
    own = WOVEN_ENERGIES if weave == "woven" else ENERGIES
    kept = {key: value for key, value in table.items() if key != "weave" and (key not in EVERY_ENERGY or key in own)}
    if weave == "woven":
        kept["weave"] = weave
    return kept


class MissingRepairValues(RepairError):
    """A repair that cannot be worked for want of values nobody stated: `missing` names each in an engineer's words, so that all of them
    are asked for at once and none is filled in (ADR-0136 amendment 10)."""

    def __init__(self, message: str, missing: list[str]):
        super().__init__(message)
        self.missing = missing


def repair_unstated(data: object) -> bool:
    """Whether a repair file states no repair yet: nothing, or its units alone."""
    return isinstance(data, dict) and not set(data) - {"units", "title", "source"}


def _material_missing(whose: str, table: dict) -> list[str]:
    """What a material table still needs: a library material, or a ply's constants, and its thickness where the library does not hold it."""
    if "library" in table:
        try:
            thick = library_material(table["library"], table.get("dataset")).ply_thickness_m
        except ValueError:  # an unknown material is the reader's to refuse, in its own words
            return []
        return [] if thick is not None or "ply_thickness" in table else [f"{whose} ply thickness"]
    named = {"E1": "E1", "E2": "E2", "G12": "G12", "nu12": "ν12"}
    lacks = [words for key, words in named.items() if key not in table]
    out = [f"{whose} material (one of the library by name, or its E1, E2, G12 and ν12)"] if len(lacks) == len(named) else \
        [f"{whose} {', '.join(lacks[:-1]) + ' and ' if len(lacks) > 1 else ''}{lacks[-1]}"] if lacks else []
    return out + ([] if "ply_thickness" in table else [f"{whose} ply thickness"])


def repair_missing(data: dict) -> list[str]:
    """What a repair described from nothing still needs before it can be worked by hand, each in an engineer's words, in the order a repair
    is stated; none for one that states enough. It reads which values are there, not whether they are right: that is the reader's to say.
    A repair file may leave its kind and the plies of a step out ("flush" and 1 unless said); a description that begins one may not, since
    an engineer who left them out was not told what was taken. The panel, the round or strip shape and the cover plies are not asked for:
    the hand calculation is the same without them."""
    table = lambda name: data[name] if isinstance(data.get(name), dict) else {}  # noqa: E731
    kind, parent, patch, steps, adhesive = data.get("kind"), table("parent"), table("patch"), table("steps"), table("adhesive")
    out = [] if kind else ["the patch's kind: flush in a stepped cut, or bonded on top of the laminate"]
    out += _material_missing("the laminate's", parent)
    if "layup" not in parent:
        out.append("the laminate's layup")
    if set(patch) - {"layup", "overlap", "shape", "weave"}:
        out += _material_missing("the patch's", patch)
    if kind == "external" and "layup" not in patch:
        out.append("the patch's layup, from the ply on the laminate upward")
    if kind == "external" and "overlap" not in patch:
        out.append("how far the shortest patch plies reach past the hole's edge")
    if "diameter" not in table("damage"):
        out.append("the hole's diameter" if kind == "external" else "the diameter of the damage, at the deepest cut")
    out += [words for key, words in (("count", "the number of steps"), ("plies", "the number of plies in each step"), ("length", "the length of each step")) if key not in steps]
    if "cover" in data:
        cover = table("cover")
        if set(cover) - {"layup", "overlap", "weave"}:
            out += _material_missing("the cover plies'", cover)
        out += [words for key, words in (("layup", "the cover plies' angles"), ("overlap", "how far the cover plies reach past the widest cut")) if key not in cover]
    out += [f"the adhesive's {words}" for key, words in (("shear_modulus", "shear modulus"), ("thickness", "thickness")) if key not in adhesive]
    if "load" not in table("applied") and "shear_strength" not in adhesive:
        out.append("the load, or the adhesive's shear strength to find the load it takes")
    return out


def _units_written(stated: tuple[Stated, ...]) -> str:
    """The unit system a repair begun by a description is kept in: the one it states, else the one most of its lengths are written in."""
    for entry in stated:
        if entry.path == "units":
            return entry.text
    lengths = [entry.unit for entry in stated if STATED_PATHS[entry.path][0] == "length" and entry.unit]
    inches = sum(unit in ("in", "ft", "mil") for unit in lengths)
    return "US" if inches > len(lengths) / 2 else "mm-MPa"


def _begun(changed: dict) -> dict:
    """A repair just described from nothing, whole or refused with every value it still needs (`MissingRepairValues`). The plies of a step
    are counted where the patch's plies are listed: so many plies in so many steps."""
    steps, listed = changed.get("steps"), _listed(changed)
    if isinstance(steps, dict) and "plies" not in steps and isinstance(steps.get("count"), int) and listed and len(listed) % steps["count"] == 0:
        steps["plies"] = len(listed) // steps["count"]
    missing = repair_missing(changed)
    if missing:
        raise MissingRepairValues(f"The repair still needs {'; '.join(missing)}", missing)
    return changed


def describe_repair(data: dict, stated: tuple[Stated, ...]) -> dict:
    """The repair file a description gives (ADR-0136 amendment 2), as a new table: its units first (every value kept converted), its
    kind, each material table stated (a new material; the layup and overlap kept unless stated), the layups and plies, the steps, the
    sizes and the adhesive (a new one when its shear modulus is stated, else the values stated set in it). Whether the repair it states
    can be built is the reader's to say. A repair that states nothing yet (`repair_unstated`) is begun by the description, which is then
    to state every value the hand calculation needs (`repair_missing`)."""
    begun = repair_unstated(data)
    if begun and "units" not in data:
        data = {**data, "units": _units_written(stated)}
    _system(data)
    by: dict[str, list[Stated]] = {}
    for entry in stated:
        by.setdefault(entry.path, []).append(entry)
    one = {path: entries[0] for path, entries in by.items()}
    changed = in_units(data, one["units"].text) if "units" in one else copy.deepcopy(data)
    number = lambda path: in_file_units(changed, one[path].value, one[path].unit, STATED_PATHS[path])  # noqa: E731
    if "kind" in one:
        changed["kind"] = one["kind"].text
        if one["kind"].text == "external":
            if "cover" in changed and not any(path.startswith("cover.") for path in one):
                changed.pop("cover")
        elif isinstance(changed.get("patch"), dict):  # a strip stays a strip: a flush one is cut straight across (ADR-0131 amendment 4)
            changed["patch"].pop("overlap", None)
    another: set[str] = set()  # the tables whose material this makes another
    for table in MATERIAL_TABLES:
        given = {path.split(".", 1)[1]: entry for path, entry in one.items() if path.startswith(f"{table}.") and path.split(".", 1)[1] in MATERIAL_STATED}
        kept = changed.get(table) if isinstance(changed.get(table), dict) else {}
        if given:
            changed[table] = _stated_material(table, given, kept, changed)
            typed = "library" not in kept and "E1" in kept and not {"library", "E", "nu"} & set(given)
            if set(given) != {"ply_thickness"} and (not typed or ANOTHER in _of_another(table, kept, changed[table], set(given))):
                another.add(table)
                if typed and not begun and (missing := _material_missing(f"{TABLE_WORDS[table]}'s" if table != "cover" else "the cover plies'", changed[table])):
                    raise MissingRepairValues(f"The repair still needs {'; '.join(missing)}", missing)
        if f"{table}.layup" in by and f"{table}.plies" in one:
            raise RepairError(f"{TABLE_WORDS[table][0].upper()}{TABLE_WORDS[table][1:]}: a layup is stated by its angles or, for a ply "
                              "isotropic in its plane, by its number of plies, not both")
        if f"{table}.layup" in by:
            changed.setdefault(table, {})["layup"] = [entry.value for entry in by[f"{table}.layup"]]
        if f"{table}.plies" in one:
            material = changed.get(table) if isinstance(changed.get(table), dict) else {}
            if not _isotropic_in_plane(material):
                raise RepairError(f"{TABLE_WORDS[table][0].upper()}{TABLE_WORDS[table][1:]}: only a ply isotropic in its plane is stated by a "
                                  "number of plies, its angle changing nothing; the angles of any other ply are stated, never guessed")
            changed[table]["layup"] = [0.0] * int(one[f"{table}.plies"].value)
        if f"{table}.weave" in one:
            changed[table] = _woven(table, changed.get(table) if isinstance(changed.get(table), dict) else {}, one[f"{table}.weave"].text)
    if {"patch", "cover"} & another or "parent" in another and not set(changed.get("patch") or {}) & (MATERIAL_KEYS - {"weave"}):  # the patch is of the laminate's ply; the cover plies are among its plies
        changed.pop("delamination", None)  # the law between two of the patch's plies is its material's too: without it they are one solid, which is said
    if any(path.startswith("steps.") for path in one):
        steps = changed.get("steps") if isinstance(changed.get("steps"), dict) else {}
        changed["steps"] = steps
        if "steps.count" in one:
            steps["count"] = int(one["steps.count"].value)
            if isinstance(steps.get("length"), list) and "steps.length" not in by:
                raise RepairError("The steps have lengths of their own, one for each ledge, and a new number of steps leaves the list a ledge "
                                  "short or over: state the new lengths with it")
        if "steps.plies" in one:
            per = int(one["steps.plies"].value)
            if per == 1 and not begun:
                steps.pop("plies", None)
            else:
                steps["plies"] = per
        if "steps.length" in by:
            lengths = [in_file_units(changed, entry.value, entry.unit, "length") for entry in by["steps.length"]]
            steps["length"] = lengths[0] if len(lengths) == 1 else lengths
    for path in ("damage.diameter", "cover.overlap", "patch.overlap", "panel.length", "panel.width", "panel.gauge", "applied.load"):
        if path in one:
            table, key = path.split(".")
            value = number(path)
            if path != "applied.load" and value <= 0:
                raise RepairError(f"{path} must be more than zero, got {shown(value)} {_system(changed)[STATED_PATHS[path]][1]}")
            changed.setdefault(table, {})[key] = value
    if "patch.shape" in one:
        changed.setdefault("patch", {})["shape"] = one["patch.shape"].text
    if "panel.held" in one:
        changed.setdefault("panel", {})["held"] = one["panel.held"].text
        if one["panel.held"].text == "flat":  # a gauge reads a gripped strip only, so held flat again it goes, as on the page
            for key, path in (("gauge", "panel.gauge"), ("gauge_face", "panel.gauge_face")):
                if path not in one:
                    changed["panel"].pop(key, None)
    if "panel.gauge_face" in one:
        changed.setdefault("panel", {})["gauge_face"] = one["panel.gauge_face"].text
    adhesive = {path.split(".", 1)[1]: entry for path, entry in one.items() if path.startswith("adhesive.")}
    if adhesive:
        library = adhesive.pop("library", None)
        table = {} if "shear_modulus" in adhesive or library else dict(changed.get("adhesive") or {})
        if library:  # the library's adhesive (ADR-0240): its published values, and the ones stated beside it in their place
            record = library_adhesive(library.text.strip())
            for item in record.values:
                table[item.role] = tidy(item.value / _system(changed)[FILE_KINDS["adhesive"][item.role]][0])
            table["library"] = record.material_id
        for key, entry in adhesive.items():
            table[key] = entry.value if STATED_PATHS[f"adhesive.{key}"] == "ratio" else number(f"adhesive.{key}")
        changed["adhesive"] = table
        if library or "shear_modulus" in adhesive:  # another adhesive: a low and a high were the one before's
            changed["range"] = {path: ends for path, ends in (changed.get("range") or {}).items() if not path.startswith("adhesive.")}
            if not changed["range"]:
                changed.pop("range")
    return _begun(changed) if begun else changed


def _as_written(entry: Stated | None, value: float, unit: str) -> str:
    """A value in the file's units, after the value as the engineer wrote it when that was in another unit: "20 GPa (20,000 MPa)"."""
    in_file = f"{shown(value)} {unit}"
    if entry is None or entry.value is None or entry.unit is None or entry.unit == unit:
        return in_file
    return f"{shown(entry.value)} {entry.unit} ({in_file})"


def _material_words(table: dict, system: dict, written: dict[str, Stated] | None = None) -> str:
    """A material as a description states it, in the file's units, each value after the one written (`written`, by the table's key) when
    that was in another unit; a typed material by the name the engineer gave, else "a typed ply"."""
    written = written or {}
    modulus, length = system["modulus"][1], system["length"][1]
    value = lambda key, number, unit: _as_written(written.get(key), number, unit)  # noqa: E731
    if "library" in table:
        thick = f", its ply {value('ply_thickness', table['ply_thickness'], length)} thick" if "ply_thickness" in table else ""
        return f"the library's {table['library']}{thick}"
    thick = f", {value('ply_thickness', table['ply_thickness'], length)} thick" if isinstance(table.get("ply_thickness"), (int, float)) else ""
    name = table.get("name")
    name = "a typed ply" if not isinstance(name, str) or _GIVEN_NO_NAME.fullmatch(name) else name
    if _isotropic_in_plane(table):
        every = "in every direction" if all(key in table for key in THROUGH) else "in its plane"
        return (f"{name}, isotropic {every}: E {value('E', table['E1'], modulus)}, ν {shown(table['nu12'])}, "
                f"G12 {shown(table['G12'])} {modulus} worked as E / 2 (1 + ν){thick}")
    constants = ", ".join(f"{key} {shown(table[key]) if key.startswith('nu') else value(key, table[key], modulus)}" for key in ("E1", "E2", "G12", "nu12") if key in table)
    return f"{name}: {constants}{thick}"


LAW_WORDS = {key: f"{'fracture energy' if key.endswith('energy') else key.split('_')[1]} in {key.split('_')[0]}" for key in DELAMINATION_LAW}


def before_words(changed: dict, left: dict[str, float | str]) -> list[str]:
    """What `left_of_before` found, a sentence for each table: every value taken out with its number, so that one which still holds can be stated again."""
    system, lines = _system(changed), []
    size = lambda table, key: "" if key in NO_UNIT else f" {system['stress'][1]}/{system['length'][1]}" if FILE_KINDS[table][key] == "stress per length" else f" {system[FILE_KINDS[table][key]][1]}"  # noqa: E731
    for table in (*MATERIAL_TABLES, "delamination"):
        values = [f"{(LAW_WORDS if table == 'delamination' else {}).get(key, key.replace('_', ' '))} {shown(value)}{size(table, key)}"
                  for path, value in left.items() for key in [path.split(".", 1)[1]] if path.startswith(f"{table}.")]
        if values:
            lines.append(f"Not used, as given for the material before: {'between the patch’s plies' if table == 'delamination' else TABLE_WORDS[table]}, {', '.join(values)}"
                         + (", so the patch's plies are taken as one solid that cannot part" if table == "delamination" else ""))
    return lines


def describe_words(data: dict, changed: dict, stated: tuple[Stated, ...]) -> str:
    """A description in plain sentences, in the file's units, each value after the one written when that was in another unit: what each
    table stated came to, what the engineer ticks."""
    system = _system(changed)
    paths = {entry.path for entry in stated}
    one = {entry.path: entry for entry in stated if sum(other.path == entry.path for other in stated) == 1}  # a list's items stay in the file's units
    value = lambda path, number, unit: _as_written(one.get(path), number, unit)  # noqa: E731
    named = lambda table: any(path.startswith(f"{table}.") for path in paths)  # noqa: E731
    length = system["length"][1]
    lines = []
    if "units" in paths:
        lines.append(f"In {changed['units']} units ({length}, {system['modulus'][1]}, {system['stress'][1]}, {system['N'][1]})"
                     + ("" if repair_unstated(data) else ", the values the repair already holds converted to them"))
    if "kind" in paths:
        lines.append("A flush patch, its plies in the stepped cut" if changed.get("kind", "flush") == "flush" else "A patch bonded on top over the hole")
    for table in MATERIAL_TABLES:
        stated_here = changed.get(table) if isinstance(changed.get(table), dict) else None
        if stated_here is None or not named(table):
            continue
        parts, renamed = [], f"{table}.name" in paths and not _says_which(table, stated_here.get("name"))
        if any(path.split(".", 1)[1] in MATERIAL_STATED for path in paths if path.startswith(f"{table}.")):
            held = data.get(table) if isinstance(data.get(table), dict) else {}
            stand = [words for key, words in ((*((key, key) for key in LAMINA), *((key, key) for key in THROUGH), ("ply_thickness", "the ply's thickness"))) if key in held and key in stated_here]
            stand = [] if f"{table}.E1" not in paths or renamed else [words for words in stand if f"{table}.{'ply_thickness' if words[0] == 't' else words}" not in paths]
            parts.append(_material_words(stated_here, system, {path.split(".", 1)[1]: entry for path, entry in one.items() if path.startswith(f"{table}.")})
                         + (f" ({', '.join(stand[:-1])}{' and ' if len(stand) > 1 else ''}{stand[-1]} as before)" if stand else ""))
            if held.get("weave") == "woven" and "weave" not in stated_here and f"{table}.weave" not in paths and "library" not in stated_here:
                parts.append("a unidirectional tape, as no weave is stated for it")
        if f"{table}.weave" in paths:
            parts.append("a woven fabric, its fibres running both ways" if stated_here.get("weave") == "woven" else "a unidirectional tape, its fibres all along 1")
        corrected = any(f"{table}.{key}" in paths for key in ("weave", *LAMINA[1:], *THROUGH)) and not renamed and not {f"{table}.E1", f"{table}.E"} & paths
        if corrected and "E1" in (data.get(table) or {}) and "E1" in stated_here:  # the same material still, so its strengths are kept, and said to be
            parts.append("its other values stand as they were")
        layup = stated_here.get("layup")
        if f"{table}.plies" in paths and isinstance(layup, list):
            parts.append(f"{count_words(len(layup))} {'ply' if len(layup) == 1 else 'plies'} at 0°, an isotropic ply's angle changing nothing")
        elif f"{table}.layup" in paths and isinstance(layup, list):
            parts.append(f"plies {angle_words(layup)}")
        if f"{table}.overlap" in paths:
            parts.append(f"reaching {value(f'{table}.overlap', stated_here['overlap'], length)} past the {'widest cut' if table == 'cover' else 'hole’s edge'}")
        if parts:
            lines.append(f"{TABLE_WORDS[table][0].upper()}{TABLE_WORDS[table][1:]}: {'; '.join(parts)}")
    if named("steps"):
        steps = changed.get("steps", {})
        count, per = steps.get("count"), steps.get("plies", 1)
        line = f"{count_words(count)[0].upper()}{count_words(count)[1:]} {'step' if count == 1 else 'steps'} of {count_words(per)} {'ply' if per == 1 else 'plies'}" if isinstance(count, int) else "The steps"
        lengths = steps.get("length")
        if isinstance(lengths, list):
            line += f", the ledges {', '.join(shown(v) for v in lengths[:-1])} and {shown(lengths[-1])} {length} from the widest step inward"
        elif isinstance(lengths, (int, float)):
            line += f", each {value('steps.length', lengths, length)} wider all round than the one below it"
        lines.append(line)
    sizes = [(path, words) for path, words in (("damage.diameter", "the deepest cut"), ("panel.length", "the panel's length"),
                                               ("panel.width", "the panel's width")) if path in paths]
    for path, words in sizes:
        table, key = path.split(".")
        lines.append(f"{words[0].upper()}{words[1:]} {value(path, changed[table][key], length)}")
    if "patch.shape" in paths:
        flush = changed.get("kind", "flush") == "flush"
        lines.append(f"The {'repair' if flush else 'patch'} {'round' if changed['patch']['shape'] == 'round' else ('a strip cut straight across the panel' if flush else 'a strip across the panel')}")
    if "panel.held" in paths:
        lines.append("The panel " + ("gripped at its ends, free to bend between them" if changed["panel"]["held"] == "ends" else "held flat on its back face"))
    if "panel.gauge" in paths or "panel.gauge_face" in paths:
        panel = changed["panel"]
        gauge = f"A gauge {value('panel.gauge', panel['gauge'], length)} long" if "gauge" in panel else "The gauge"
        lines.append(f"{gauge} on the {panel.get('gauge_face', 'back')} face, centred on the repair")
    if named("adhesive"):
        stated_here, stress = changed.get("adhesive", {}), system["stress"][1]
        parts = [f"{words} {shown(stated_here[key]) if key == 'poisson' else value(f'adhesive.{key}', stated_here[key], length if key == 'thickness' else stress)}"
                 for key, words in (("shear_modulus", "shear modulus"), ("thickness", "bondline"), ("shear_strength", "shear strength"),
                                    ("poisson", "Poisson's ratio"), ("peel_strength", "peel strength")) if key in stated_here]
        lines.append(f"The adhesive{', ' + library_adhesive(stated_here['library']).name if 'adhesive.library' in paths else ''}: " + ", ".join(parts))
    lines += before_words(changed, left_of_before(data, changed))
    if "applied.load" in paths:
        lines.append(f"The load {value('applied.load', changed['applied']['load'], system['N'][1])}")
    return ". ".join(lines) + "."


_ROLE_WORDS = {"shear_modulus": "shear modulus", "shear_strength": "shear strength", "thickness": "bond line as tested"}


def from_library(data: dict) -> list[dict]:
    """The published values a repair whose adhesive is the library's was worked with (ADR-0240), for its answers to name: each adhesive value still at
    its record's own, as its source prints it, and each ply material that is the library's, with where it is published. Empty where the adhesive is not
    the library's, or none of its values is."""
    adhesive = data.get("adhesive") if isinstance(data.get("adhesive"), dict) else {}
    if "library" not in adhesive:
        return []
    record, system = library_adhesive(adhesive["library"]), _system(data)
    held = [item for item in record.values if isinstance(adhesive.get(item.role), (int, float))
            and math.isclose(adhesive[item.role] * system[FILE_KINDS["adhesive"][item.role]][0], item.value, rel_tol=1e-6)]
    if not held:
        return []
    out = [{"of": "the adhesive", "name": record.name, "citation": record.citation, "page": held[0].printed_page or held[0].page, "conditions": record.conditions,
            "values": [{"is": "apparent shear strength" if item.key == "tau-apparent" else _ROLE_WORDS[item.role], "value": item.source_value, "unit": item.source_unit} for item in held]}]
    for table in MATERIAL_TABLES:
        stated = data.get(table) if isinstance(data.get(table), dict) else {}
        if "library" in stated:
            ply, source = library_material(stated["library"], stated.get("dataset")), find_dataset(stated["library"], stated.get("dataset"))["source"]
            first = ply.values[0]
            out.append({"of": f"{TABLE_WORDS[table]}'s plies" if not TABLE_WORDS[table].endswith("s") else TABLE_WORDS[table], "name": ply.name, "citation": cited(source),
                        "page": first.printed_page or first.page, "conditions": find_dataset(stated["library"], stated.get("dataset"))["conditions"], "values": []})
    return out


def summary(data: dict, report: dict) -> dict:
    """What a change is judged by, in the report's units: the repair's steps and width, the largest bondline shear and
    where, and the load at the adhesive's elastic limit. The stress and the limit load are there when a load is stated."""
    lap, sizes = report["lap"], report["sizes"]
    answer = lap.get("answer")
    peak = None
    if answer:
        step = lap["steps"][answer["peak_shear"]["step"] - 1]
        peak = {"value": abs(answer["peak_shear"]["value"]), "name": step["name"], "end": answer["peak_shear"]["end"]}
    steps, per = _steps(data)
    return {"kind": report["kind"], "steps": steps, "plies_per_step": per, "plies_removed": sizes["plies_removed"], "plies_left": sizes["plies_left"],
            "patch_plies": len(report["patch_layup"]), "patch_diameter": sizes["patch_diameter"], "repair_diameter": sizes["repair_diameter"],
            "load": lap.get("load"), "peak_shear": peak, "elastic_limit_load": (answer or lap).get("elastic_limit_load")}


def change_words(data: dict, changed: dict, change: RepairChange, after: dict) -> str:
    """The change in one plain sentence, in the file's units: what the engineer ticks."""
    if change.action == "describe":
        return describe_words(data, changed, change.stated)
    system = _system(data)
    if change.action == "set":
        table, key, kind, words = QUANTITIES[change.quantity]
        unit = system[kind][1]
        new = changed[table][key]
        old = data.get(table, {}).get(key) if isinstance(data.get(table), dict) else None
        written = f" ({shown(change.value)} {change.unit} as written)" if change.unit is not None and change.unit != unit else ""
        if isinstance(old, bool) or not isinstance(old, (int, float)):
            return f"{words[0].upper()}{words[1:]} is set to {shown(new)} {unit}{written}."
        return f"{words[0].upper()}{words[1:]} goes from {shown(old)} {unit} to {shown(new)} {unit}{written}."
    before_steps, before_per = _steps(data)
    steps, per = _steps(changed)
    external = data.get("kind", "flush") == "external"
    plies = lambda n: f"{count_words(n)} {'ply' if n == 1 else 'plies'}"  # noqa: E731
    stepped = lambda n: f"{count_words(n)} {'step' if n == 1 else 'steps'}"  # noqa: E731
    if change.action in ("regroup", "regroup_steps"):
        return (f"The same {plies(steps * per)} in {stepped(steps)} of {plies(per)} each, in place of {stepped(before_steps)} of {plies(before_per)}.")
    start = f"{stepped(steps)[0].upper()}{stepped(steps)[1:]} in place of {count_words(before_steps)}"
    if external:
        detail = f"the patch has {plies(after['patch_plies'])}"
        if steps > before_steps:
            detail += f", the new {'ply' if len(change.angles) == 1 else 'plies'} {angle_words(change.angles)} its shortest, on top"
        return f"{start}: {detail}."
    left = after["plies_left"]
    detail = f"the cut goes {plies(after['plies_removed'])} deep, " + (f"and {plies(left)} of the laminate's {count_words(left + after['plies_removed'])} "
                                                                     f"{'is' if left == 1 else 'are'} left under the patch" if left else "through every ply of the laminate")
    listed = _listed(changed)
    if steps > before_steps:
        detail += (f"; the new {'ply' if len(change.angles) == 1 else 'plies'} {angle_words(change.angles)} {'is' if len(change.angles) == 1 else 'are'} the patch's deepest"
                   if listed is not None and change.angles else "; the patch takes the angles of the plies removed")
    return f"{start}: {detail}."


def preview_change(data: dict, change: RepairChange) -> dict:
    """The repair as it is and as changed, each read by the engine's own rules and worked by hand: the changed repair file,
    the change in one sentence and both summaries. A change the repair cannot take is refused in the reader's words.
    Nothing is kept: the engineer applies the change, or not. `before` is None where no repair was stated yet."""
    from .repair_file import repair_from_dict, repair_report

    changed = change_repair(data, change)
    reports = []
    for stated in (data, changed):
        if stated is data and repair_unstated(data):
            reports.append(None)
            continue
        repair, load = repair_from_dict(stated)
        reports.append(repair_report(repair, stated["units"], load))
    before, after = None if reports[0] is None else summary(data, reports[0]), summary(changed, reports[1])
    return {"change": change.model_dump(), "words": change_words(data, changed, change, after), "repair": changed,
            "before": before, "after": after, "units": reports[1]["units"]}
