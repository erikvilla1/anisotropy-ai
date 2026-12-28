"""A stepped patch repair's shape as CAD sees it (ADR-0151), the repair's side of the CAD-first plan whose coupon and plate side is
`shape_tools` (ADR-0148). A repair's shape is already a few numbers of its description, a repair file's tables (ADR-0131): the panel, the
damage, the steps, the patch's overlap, the cover plies, the bondline. The engine draws the repair from them (its slice's rectangles, its
lap, the solids of its STEP file) and refuses what it cannot draw. So the shape is read and changed through those numbers, and nothing here
holds a geometry or a rule of its own.

- `repair_shape_map`: what the shape is made of, for a reader with no page (the AI among them): each size with its key, its label, the
  words it is asked by, its unit and its value as written; the counts (steps, plies in each step) with the changes that change them; the
  features the kind may have (cover plies on a flush repair, a strip on either kind); the plies, which FEA fills; what the
  sizes work out to by the engine (the patch's width, the cut's depth, the plies cut and left, each step's radius); the zones; what the
  description cannot state; and what the engine says of the shape (`judged`).
- `change_repair_shape`: typed shape changes made in order on a copy, every one or none. A size is set, scaled or added to; steps are
  added, removed or regrouped; a feature is turned on or off. A set of a quantity the engine's `RepairChange` knows (ADR-0136), and every
  change of steps, is made by the engine's `change_repair`; the panel's two sizes and the two features, which it lacks, are made here. A
  relative change is worked here in decimals from the value as written: no model computes a number (ADR-0001).
- `judged`: what the engine's own reading says of the shape: `pass` when it builds and works the repair, `incomplete` when the repair
  waits on something outside the shape (a material's constants, the adhesive's, the load), `fail` when the shape itself cannot be made.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import numpy as np
from pydantic import ValidationError

from anisotropy_engine.library import library_material
from anisotropy_engine.repair import PANEL_NEEDED, RepairChange, RepairError, regions, repair_from_dict, repair_report
from anisotropy_engine.repair.changes import QUANTITIES, _listed, _steps, _system, angle_words, change_repair, in_file_units
from anisotropy_engine.repair.description import REPAIR_KINDS
from anisotropy_engine.units import UNIT_SYSTEMS

from .planner_kinds import repair_digest
from .setup_tools import _written

SIZE_ACTIONS = ("set", "scale", "add")
STEP_ACTIONS = ("add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps")
REPAIR_SHAPE_ACTIONS = (*SIZE_ACTIONS, "feature", *STEP_ACTIONS)
FEATURE_IDS = ("cover", "strip")
MAX_SHAPE_CHANGES = 24
UNSOLVABLE = "These values do not give a finite, solvable repair. Check the values and their units."  # as the repair routes say it

# Every size a repair may have, in the order the repair is described: its table and key in the repair file, the kinds it belongs to, its
# label as the repair's page names it (lib/repair.ts), and the words a sentence may call it by. The cover's overlap is a size only while
# the cover plies are on.
SIZES: dict[str, dict[str, Any]] = {
    "panel_length": {"at": ("panel", "length"), "kinds": REPAIR_KINDS, "label": "Panel length",
                     "names": ("panel length", "panel's length", "length of the panel", "panel longer", "panel shorter")},
    "panel_width": {"at": ("panel", "width"), "kinds": REPAIR_KINDS, "label": "Panel width",
                    "names": ("panel width", "panel's width", "width of the panel", "panel wider", "panel narrower")},
    "damage": {"at": ("damage", "diameter"), "kinds": REPAIR_KINDS, "label": {"flush": "Deepest cut, diameter", "external": "Hole diameter"},
               "names": ("damage", "damage's diameter", "hole", "hole diameter", "hole size", "cutout", "deepest cut")},
    "step_length": {"at": ("steps", "length"), "kinds": REPAIR_KINDS, "label": "Step length",
                    "names": ("step length", "each step", "steps longer", "steps shorter", "ledge")},
    "patch_overlap": {"at": ("patch", "overlap"), "kinds": ("external",), "label": "Overlap past the hole",
                      "names": ("patch overlap", "patch's overlap", "overlap past the hole", "overlap")},
    "cover_overlap": {"at": ("cover", "overlap"), "kinds": ("flush",), "label": "Overlap past the widest cut", "feature": "cover",
                      "names": ("cover overlap", "cover plies' overlap", "cover ply overlap", "overlap")},
    "bondline": {"at": ("adhesive", "thickness"), "kinds": REPAIR_KINDS, "label": "Bondline thickness",
                 "names": ("bondline", "bond line", "bondline thickness", "adhesive thickness", "glue line")},
}
PANEL_WORDS = {"panel_length": "the panel's length", "panel_width": "the panel's width"}  # as the engine's QUANTITIES name theirs
COUNTS: dict[str, dict[str, Any]] = {
    "steps": {"at": ("steps", "count"), "label": "Steps", "names": ("steps", "number of steps", "how many steps"),
              "changed_by": ["add_steps", "remove_steps", "set_steps", "regroup_steps"]},
    "plies_per_step": {"at": ("steps", "plies"), "label": {"flush": "Plies in each step", "external": "Patch plies in each step"},
                       "names": ("plies in each step", "plies per step", "plies in a step"), "changed_by": ["regroup"]},
}
FEATURES = {
    "cover": {"kinds": ("flush",), "title": "Cover plies", "sizes": ["cover_overlap"], "needs": ["cover_overlap", "angles"],
              "detail": "plies laid over the filled cut and a ring of the laminate around it; turned on with their angles, lowest first, and "
                        "how far they reach past the widest cut"},
    "strip": {"kinds": REPAIR_KINDS, "title": "Strip patch", "sizes": [], "needs": [],
              "detail": "the patch is a band across the panel's whole width, stepped along the load only; turned off, it is round",
              # a flush strip (ADR-0131 amendment 4): every cut runs straight across the panel's width
              "details": {"flush": "the cut and its patch run straight across the panel's whole width, stepped along the load only; "
                                   "turned off, the repair is round"}},
}
NOT_A_FEATURE = {
    ("cover", "external"): "A patch bonded on top has no cover plies: its longest plies are its first step",
}
KIND_TITLES = {"flush": "Flush, in a stepped cut", "external": "Bonded on top, over a hole"}  # lib/repair.ts, REPAIR_KINDS
# What the description cannot state yet (engine/src/anisotropy_engine/repair/description.py), so a reader can say so in one line.
CANNOT = [
    "a scarf, a taper with no ledges: the scarf repair page works what one carries and how long it has to be",
    "a flush repair that is neither round nor a strip cut straight across the panel, or a flush patch whose plies are thicker or "
    "thinner than the laminate's",
    "a round repair wider than its panel",
    "a curved laminate",
    "a backing under a cut that goes through every ply",
    "an external patch laid shortest ply first, or a patch on both faces",
    "damage left in place under an external patch",
    "a repair away from the panel's middle",
]
# A material's values that do not touch the shape, stood in to judge the shape alone: any positive set that makes a ply.
STAND_IN_PLY = {"name": "stand-in", "E1": 100.0, "E2": 10.0, "G12": 5.0, "nu12": 0.3}
STAND_IN_SHEAR_MODULUS = 1.0
# Keys of a material's table that are no material: the laminate's layup; the patch's layup, overlap and shape.
NOT_MATERIAL = {"parent": ("layup",), "patch": ("layup", "overlap", "shape"), "cover": ("layup", "overlap")}
MATERIAL_ITEMS = {"[parent]": "The laminate's material", "[patch]": "The patch's material", "[cover]": "The cover plies' material",
                  "[adhesive]": "The adhesive", "[applied]": "The load"}
OWN_LENGTHS = ("The steps have lengths of their own, one for each ledge from the widest step inward: set one length for every step, "
               "or state the new lengths")  # ADR-0131 amendment 3


def _table(data: Any, name: str) -> dict[str, Any]:
    found = data.get(name) if isinstance(data, dict) else None
    return found if isinstance(found, dict) else {}


def _number(value: Any) -> float | int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


def kind_of(data: Any) -> str:
    """The repair's kind as its description states it: flush unless said; a kind the engine does not know is returned as written."""
    kind = data.get("kind", "flush") if isinstance(data, dict) else "flush"
    return kind if isinstance(kind, str) else repr(kind)


def _length_unit(data: Any) -> str | None:
    system = UNIT_SYSTEMS.get(data.get("units")) if isinstance(data, dict) else None
    return system["length"][1] if system else None


def _label(spec: dict[str, Any], kind: str) -> str:
    label = spec["label"]
    return label.get(kind, label["flush"]) if isinstance(label, dict) else label


def size_keys(data: Any) -> list[str]:
    """The sizes this repair has: those of its kind, and the cover's overlap only while the cover plies are on."""
    kind = kind_of(data)
    return [key for key, spec in SIZES.items() if kind in spec["kinds"] and (spec.get("feature") != "cover" or "cover" in (data or {}))]


def _text(value: Any) -> str:
    """A number as a line writes it: plain digits, no exponent, at most twelve significant figures."""
    number = value if isinstance(value, Decimal) else Decimal(repr(float(value)))
    return _written(Decimal(f"{number:.12g}") if number != 0 else Decimal(0)).replace("-", "−")


# ----------------------------------------------------------------------------------------------------- what the engine says of the shape

@dataclass
class Judged:
    """What the engine's reading says of a repair's shape, and the repair it read: the description's own, or, when the repair waits on
    something outside the shape, the same shape with those values stood in. None when neither reads."""

    state: str
    problems: list[dict[str, Any]] = field(default_factory=list)
    waiting_on: list[dict[str, Any]] = field(default_factory=list)
    repair: Any = None
    report: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"state": self.state, "problems": self.problems, "waiting_on": self.waiting_on}


def _finite(value: Any) -> bool:
    if isinstance(value, dict):
        return all(_finite(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return all(_finite(v) for v in value)
    return not isinstance(value, float) or math.isfinite(value)


def _worked(data: dict[str, Any]):
    """The repair a description states, read by the engine's own rules (its slice's rectangles checked against the second route), and
    worked by hand. Raises the engine's refusal; a result that is not finite is refused as the repair routes refuse it."""
    try:
        repair, load = repair_from_dict(data)
        if repair.panel_length_m is None or repair.panel_width_m is None:
            raise RepairError(PANEL_NEEDED)
        report = repair_report(repair, data["units"], load)
    except (ZeroDivisionError, OverflowError, FloatingPointError, np.linalg.LinAlgError) as exc:
        raise RepairError(UNSOLVABLE) from exc
    if not _finite(report):
        raise RepairError(UNSOLVABLE)
    return repair, report


def _refusal(exc: Exception) -> str:
    return str(exc) or exc.__class__.__name__


def _stand_in(data: dict[str, Any]) -> dict[str, Any] | None:
    """The description with every value that does not touch the shape stood in: a material's constants, strengths, constants through the
    thickness and fracture energies; the adhesive's shear modulus, strengths, Poisson's ratio and energies; the load. Every size stays as
    written, the ply thickness among them, since it sets each step's height. None when a ply thickness cannot be known (a material typed
    without it, or a library material that cannot be read and states none): the shape then cannot be judged."""
    stood = copy.deepcopy(data)
    for name, kept in NOT_MATERIAL.items():
        table = stood.get(name)
        if not isinstance(table, dict) or (name != "parent" and set(table) <= set(kept)):
            continue  # no table, a patch of the laminate's own material, or cover plies of the patch's
        own = {key: table[key] for key in kept if key in table}
        thickness = _number(table.get("ply_thickness"))
        if isinstance(table.get("library"), str):
            try:
                record = library_material(table["library"], table.get("dataset"))
            except ValueError:
                record = None
            if record is not None and (thickness is not None or record.ply_thickness_m is not None):
                stood[name] = {"library": table["library"], **({"dataset": table["dataset"]} if "dataset" in table else {}),
                               **({"ply_thickness": thickness} if thickness is not None else {}), **own}
                continue
        if thickness is None or thickness <= 0:
            return None
        stood[name] = {**STAND_IN_PLY, "ply_thickness": thickness, **own}
    adhesive = stood.get("adhesive")
    if isinstance(adhesive, dict):
        stood["adhesive"] = {"shear_modulus": STAND_IN_SHEAR_MODULUS, **({"thickness": adhesive["thickness"]} if "thickness" in adhesive else {})}
    stood.pop("applied", None)
    return stood


def _item(message: str) -> str:
    """What a refusal is about, by the table the engine names first (a load that is not a number is named by its words)."""
    if message.startswith("A load "):
        return MATERIAL_ITEMS["[applied]"]
    return next((item for table, item in MATERIAL_ITEMS.items() if message.startswith(table)), "The repair")


def judged(data: Any) -> Judged:
    """What the engine says of a repair's shape:

    - `pass`: the engine read the description, built the repair (its slice's rectangles, checked by a second route) and worked it by hand.
    - `incomplete`: nothing is wrong with the shape, but the repair waits on something outside it, named in `waiting_on` with the
      engine's words (a material's constants, the adhesive's, the load): the same shape with those values stood in builds.
    - `fail`: the shape itself cannot be made: the engine refuses it with those values stood in, in `problems` with its words.

    A repair's description holds no warning, so there is no `warn` here."""
    if not isinstance(data, dict):
        return Judged("fail", problems=[{"item": "The repair", "state": "fail", "message": "A repair is a table of values"}])
    try:
        repair, report = _worked(data)
        return Judged("pass", repair=repair, report=report)
    except (ValueError, TypeError, KeyError) as exc:
        whole = _refusal(exc)
    stood = _stand_in(data)
    waiting = [{"item": _item(whole), "message": whole}]
    if stood is None:
        return Judged("incomplete", waiting_on=waiting)
    try:
        repair, report = _worked(stood)
    except (ValueError, TypeError, KeyError) as exc:
        shape = _refusal(exc)
        return Judged("fail", problems=[{"item": "The shape", "state": "fail", "message": shape}],
                      waiting_on=[] if shape == whole else waiting)
    return Judged("incomplete", waiting_on=waiting, repair=repair, report=report)


# ----------------------------------------------------------------------------------------------------- the shape map

def _sizes(data: dict[str, Any], kind: str, unit: str | None) -> list[dict[str, Any]]:
    out = []
    for key in size_keys(data):
        spec = SIZES[key]
        table, at = spec["at"]
        written = _table(data, table).get(at)
        row = {"key": key, "label": _label(spec, kind), "names": list(spec["names"]), "value": _number(written),
               "chosen": None, "unit": unit, "rule": "above 0", "feature": spec.get("feature")}
        if key == "step_length" and isinstance(written, list):  # each ledge its own length (ADR-0131 amendment 3)
            row["values"] = [_number(value) for value in written]
            row["rule"] = "one length above 0 for each ledge, from the widest step inward"
        out.append(row)
    return out


def _counts(data: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    steps = _table(data, "steps")
    out = []
    for key, spec in COUNTS.items():
        written = steps.get(spec["at"][1])
        value = written if isinstance(written, int) and not isinstance(written, bool) else None
        chosen = {"value": 1, "reason": "one unless said, as a repair file reads it"} if key == "plies_per_step" and "plies" not in steps else None
        out.append({"key": key, "label": _label(spec, kind), "names": list(spec["names"]), "value": value, "chosen": chosen,
                    "rule": "a whole number, 1 or more", "changed_by": spec["changed_by"]})
    return out


def _features(data: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    out = []
    for fid, spec in FEATURES.items():
        if kind not in spec["kinds"]:
            continue
        on = isinstance(data.get("cover"), dict) if fid == "cover" else _table(data, "patch").get("shape") == "strip"
        out.append({"id": fid, "title": spec["title"], "on": on, "sizes": spec["sizes"], "needs": spec["needs"],
                    "detail": spec.get("details", {}).get(kind, spec["detail"])})
    return out


def _material_words(data: dict[str, Any], name: str) -> str | None:
    table = _table(data, name)
    if isinstance(table.get("library"), str):
        return table["library"]
    return table.get("name") if isinstance(table.get("name"), str) and table.get("name") else None


def _plies(data: dict[str, Any], kind: str, repair) -> dict[str, Any]:
    """The plies, which FEA fills: the laminate's, the patch's and the cover's angles as written, and where a flush patch's angles or its
    material are left out, what the engine took for them and why."""
    parent, patch = _table(data, "parent"), _table(data, "patch")
    listed = patch.get("layup") if isinstance(patch.get("layup"), list) else None
    patch_plies: dict[str, Any] = {"layup": listed, "chosen": None, "material": _material_words(data, "patch"), "material_chosen": None}
    if listed is None and kind == "flush":
        patch_plies["chosen"] = {"layup": None if repair is None else list(repair.patch_angles),
                                 "reason": "the angles of the plies the steps remove, deepest first: a flush patch repeats them unless its own are listed"}
    if patch_plies["material"] is None:
        patch_plies["material_chosen"] = "the laminate's own material, as a repair file reads a patch that names none"
    cover = _table(data, "cover")
    return {"laminate": {"layup": parent.get("layup") if isinstance(parent.get("layup"), list) else None, "material": _material_words(data, "parent")},
            "patch": patch_plies, "cover": {"layup": cover.get("layup")} if cover else None,
            "order": "the laminate's plies from the bottom face up; a flush patch's from its deepest ply; an external patch's from the ply on "
                     "the laminate up; the cover's from the lowest"}


def _tidy(value: float) -> float:
    return float(f"{value:.12g}")


def _worked_out(report: dict[str, Any], kind: str, strip: bool) -> list[dict[str, Any]]:
    """What the sizes work out to, as the engine's report gives them, in the file's units."""
    sizes, unit = report["sizes"], report["units"]["length"]
    if kind == "external":
        rows = [("thickness", "Laminate thickness", unit), ("patch_thickness", "Patch thickness", unit),
                ("patch_diameter", "Patch length, along the load" if strip else "Patch, across (its longest plies)", unit)]
    else:
        rows = [("thickness", "Laminate thickness", unit), ("depth", "Depth of the cut", unit), ("plies_removed", "Laminate plies cut", None),
                ("plies_left", "Laminate plies left under the patch", None), ("through", "Cut through every ply", None),
                ("patch_diameter", "Widest cut, along the load" if strip else "Widest cut, across", unit),
                ("repair_diameter", "Repair, along the load (to the cover plies' edge)" if strip else "Repair, across (to the cover plies' edge)", unit)]
    return [{"key": key, "label": label, "value": _tidy(sizes[key]) if isinstance(sizes[key], float) else sizes[key], "unit": u} for key, label, u in rows]


def _steps_of(repair, report: dict[str, Any]) -> list[dict[str, Any]]:
    """Each step: how far it reaches from the repair's middle (a flush repair's cut, an external patch's plies), the patch's plies in it,
    and the laminate plies it cuts."""
    cut = {}
    if not repair.external:
        for ply in range(1, repair.plies + 1):
            step = repair.parent_ply_step(ply)
            if step is not None:
                cut.setdefault(step, []).append(ply)
    return [{"step": step, "radius": _tidy(radius), "patch_plies": list(repair.patch_group(step)), "cuts_laminate_plies": sorted(cut.get(step, []))}
            for step, radius in enumerate(report["sizes"]["cut_radii"], start=1)]


def _zones(repair) -> dict[str, list[str]]:
    """The parts the repair is made of, by kind, as the engine names them (and its STEP file, with ° written out): what FEA fills."""
    out: dict[str, list[str]] = {"laminate": [], "adhesive": [], "patch": [], "cover": []}
    for region in regions(repair):
        out["laminate" if region.kind == "parent" else region.kind].append(region.name)
    return {key: names for key, names in out.items() if names}


def _notes(kind: str) -> list[str]:
    notes = ["The thickness is not a size here: it comes from the plies and their material, set in FEA.",
             "The repair stays at the middle of the panel.",
             "Steps of different lengths are stated as a list of step lengths, one for each ledge from the widest step inward; a size set "
             "here, dragged or typed, gives every step the one length."]
    if kind == "external":
        notes.append("Steps are counted from the laminate up: step 1 is the patch's longest, on the bondline, and each step above it is shorter "
                     "by the step length at each edge. The hole goes through every ply.")
    else:
        notes.append("Steps are counted from the top face down: step 1 is the widest cut, and each step below it is narrower by the step length "
                     "all round. The deepest has the damage's diameter.")
    notes.append("The kind of repair is its template: flush in a stepped cut, or a patch bonded on top over a hole.")
    return notes


def repair_shape_map(data: Any, judgement: Judged | None = None) -> dict[str, Any]:
    """The shape of a repair as CAD reads it, in its file's units: the values as written and what the engine works them out to. Nothing
    is computed here. `judgement` is `judged(data)` when the caller has it."""
    judgement = judgement if judgement is not None else judged(data)
    data = data if isinstance(data, dict) else {}
    kind = kind_of(data)
    unit = _length_unit(data)
    repair, report = judgement.repair, judgement.report
    strip = _table(data, "patch").get("shape") == "strip"
    return {
        "template": "repair", "kind": kind, "kind_title": KIND_TITLES.get(kind), "units": {"system": data.get("units"), "length": unit},
        "sizes": _sizes(data, kind, unit), "counts": _counts(data, kind), "features": _features(data, kind), "plies": _plies(data, kind, repair),
        "worked_out": None if report is None else _worked_out(report, kind, strip),
        "steps": None if repair is None else _steps_of(repair, report),
        "zones": None if repair is None else _zones(repair),
        "cannot_state": CANNOT, "notes": _notes(kind), "digest": repair_digest(data), "judged": judgement.as_dict(),
    }


# ----------------------------------------------------------------------------------------------------- changing the shape

@dataclass
class RepairShapeChanged:
    """What typed shape changes make of a repair: the description after, one line per change, and the changes refused with the reason.
    A refused change leaves the description as it was: every change, or none."""

    repair: Any
    done: list[str] = field(default_factory=list)
    refused: list[dict[str, Any]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.refused


def _decimal(value: Any) -> Decimal | None:
    number = _number(value)
    return None if number is None else Decimal(repr(float(number)))


def _engine_change(**given: Any) -> RepairChange:
    """The engine's change, its refusal in the engine's words without the validator's frame."""
    try:
        return RepairChange(**{key: value for key, value in given.items() if value is not None})
    except ValidationError as exc:
        first = exc.errors()[0]
        raise RepairError(str(first.get("msg", exc)).removeprefix("Value error, ")) from exc


def _as_written(value: Any, unit: Any, file_unit: str | None) -> str:
    return f"{_text(value)} {unit} as written" if isinstance(unit, str) and unit != file_unit else ""


def _change_size(data: dict[str, Any], change: dict[str, Any], kind: str) -> tuple[dict[str, Any], str]:
    action, key = change["action"], change.get("size")
    if key in COUNTS:
        spec = COUNTS[key]
        raise RepairError(f"{_label(spec, kind)} is a count: change it with {', '.join(spec['changed_by'])}")
    if key == "cover_overlap" and kind == "flush" and "cover" not in data:
        raise RepairError("The repair has no cover plies: turn them on first (the feature cover), with their angles and overlap")
    if key == "patch_overlap" and kind == "flush":
        raise RepairError("A patch's overlap belongs to a patch bonded on top: a flush patch fills its cut")
    if key == "cover_overlap" and kind == "external":
        raise RepairError(NOT_A_FEATURE[("cover", "external")])
    keys = size_keys(data)
    if key not in keys:
        raise RepairError(f"{key if isinstance(key, str) and key else 'no size'} is not a size of this repair; its sizes are {', '.join(keys)}")
    spec = SIZES[key]
    table, at = spec["at"]
    label, unit = _label(spec, kind), _length_unit(data)
    listed = _table(data, table).get(at) if key == "step_length" and isinstance(_table(data, table).get(at), list) else None
    if listed is not None and action != "set":
        raise RepairError(OWN_LENGTHS)
    old = _decimal(_table(data, table).get(at))
    if action == "set":
        value = _number(change.get("value"))
        if value is None:
            raise RepairError(f"{change.get('value', 'no value')!r} is not a number")
        target, written, note = value, change.get("unit"), _as_written(value, change.get("unit"), unit)
    else:
        if old is None:
            raise RepairError(f"{label} is not set yet: set it to a number first")
        if action == "scale":
            factor = _decimal(change.get("factor"))
            if factor is None or factor <= 0 or factor == 1:
                raise RepairError("a scale is a factor above 0 other than 1: 1.2 is 20% larger, 0.5 half")
            new, note = old * factor, f"{_text(old)} × {_text(factor)}"
        else:
            amount = _number(change.get("value"))
            if amount is None or amount == 0:
                raise RepairError(f"{change.get('value', 'no amount')!r} is not an amount to add: a number other than 0, negative to take away")
            converted = _decimal(in_file_units(data, float(amount), change.get("unit"), "length"))
            new = old + converted
            written = _as_written(amount, change.get("unit"), unit)
            note = f"{_text(old)} {'+' if converted > 0 else '−'} {_text(abs(converted))}" + (f"; {written}" if written else "")
        new = Decimal(f"{new:.12g}")
        if new <= 0:
            raise RepairError(f"{label} must be above 0; it would be {_text(new)} {unit}")
        target, written = float(new), None
    if key in QUANTITIES:  # the engine's own change: it converts a unit as written and refuses a value it cannot take
        after = change_repair(data, _engine_change(action="set", quantity=key, value=float(target), unit=written))
    else:
        if not isinstance(data.get(table), dict):
            raise RepairError(f"The repair has no [{table}] to set {PANEL_WORDS[key]} in")
        converted = in_file_units(data, float(target), written, "length")
        if converted <= 0:
            raise RepairError(f"{label} must be above 0; it would be {_text(converted)} {unit}")
        after = copy.deepcopy(data)
        after[table][at] = converted
    new_value = after[table][at]
    was = ", ".join(_text(value) for value in listed) if listed is not None else "blank" if old is None else _text(old)
    line = f"{label} ({unit}): {was} → {_text(new_value)}"
    return after, line + (f" ({note})" if note else "")


def _plies_words(angles: list[float]) -> str:
    return f"{'ply' if len(angles) == 1 else 'plies'} {angle_words(angles)}"


def _change_steps(data: dict[str, Any], change: dict[str, Any], kind: str) -> tuple[dict[str, Any], str]:
    action = change["action"]
    engine = _engine_change(action=action, count=change.get("count"), angles=tuple(change["angles"]) if isinstance(change.get("angles"), list) else change.get("angles"))
    before_steps, before_per = _steps(data)
    after = change_repair(data, engine)
    steps, per = _steps(after)
    if action in ("regroup", "regroup_steps"):
        return after, (f"Steps: {before_steps} → {steps}; plies in each step: {before_per} → {per} (the same {steps * per} "
                       f"{'ply' if steps * per == 1 else 'plies'})")
    line = f"Steps: {before_steps} → {steps}"
    listed_before, listed_after = _listed(data), _listed(after)
    if steps > before_steps:
        if listed_after is None:
            line += "; the patch takes the angles of the plies the new steps cut"
        else:
            new = list(engine.angles)
            where = "the patch's shortest, on top" if kind == "external" else "the patch's deepest"
            line += f"; the new {_plies_words(new)} {'is' if len(new) == 1 else 'are'} {where}"
    elif steps < before_steps and listed_before is not None:
        gone = listed_before[len(listed_after):] if kind == "external" else listed_before[:len(listed_before) - len(listed_after)]
        line += f"; the patch's {_plies_words(gone)} go with them"
    return after, line


def _angles(given: Any) -> list[float | int]:
    if not isinstance(given, list) or not given:
        raise RepairError("turning on the cover plies needs their angles, lowest first, in angles; none is chosen for you")
    for angle in given:
        if _number(angle) is None or not -90 <= angle <= 90:
            raise RepairError(f"The cover plies: a ply angle is a number from -90 to 90 degrees, got {angle!r}")
    return list(given)


def _change_feature(data: dict[str, Any], change: dict[str, Any], kind: str) -> tuple[dict[str, Any], str]:
    fid, on = change.get("feature"), change.get("on")
    offered = [f for f, spec in FEATURES.items() if kind in spec["kinds"]]
    if (fid, kind) in NOT_A_FEATURE:
        raise RepairError(NOT_A_FEATURE[(fid, kind)])
    if fid not in offered:
        raise RepairError(f"{fid if isinstance(fid, str) and fid else 'no feature'} is not a feature of this repair; it has {', '.join(offered)}")
    if not isinstance(on, bool):
        raise RepairError("a feature is turned on (true) or off (false)")
    after = copy.deepcopy(data)
    if fid == "strip":
        if kind == "external" and not isinstance(after.get("patch"), dict):
            raise RepairError("An external repair needs [patch]: its layup, overlap and shape")
        if kind == "flush" and "patch" in after and not isinstance(after["patch"], dict):
            raise RepairError("[patch] of a flush repair is a table: the patch's material, its angles, its shape")
        strip = _table(after, "patch").get("shape") == "strip"
        if on == strip:
            raise RepairError(f"the {'patch' if kind == 'external' else 'repair'} is already {'a strip' if on else 'round'}")
        if kind == "external":
            after["patch"]["shape"] = "strip" if on else "round"
            return after, "Patch outline: round → strip across the panel's width" if on else "Patch outline: strip → round"
        # a flush repair is round unless its [patch] says strip (ADR-0131 amendment 4); a [patch] left empty is left out
        if on:
            after.setdefault("patch", {})["shape"] = "strip"
        else:
            del after["patch"]["shape"]
            if not after["patch"]:
                del after["patch"]
        return after, "Outline: round → strip cut straight across the panel's width" if on else "Outline: strip → round"
    has = isinstance(data.get("cover"), dict)
    if on == has:
        raise RepairError(f"the cover plies are already {'there: change their overlap instead' if on else 'off'}")
    if not on:
        del after["cover"]
        return after, "Cover plies: on → off"
    sizes = change.get("sizes")
    unknown = [key for key in (sizes or {}) if key != "cover_overlap"]
    if unknown:
        raise RepairError("; ".join(f"{key} is not a size of the cover plies" for key in unknown))
    overlap = _number((sizes or {}).get("cover_overlap"))
    if overlap is None:
        raise RepairError("turning on the cover plies needs cover_overlap, how far they reach past the widest cut, with a number; none is chosen for you")
    angles = _angles(change.get("angles"))
    unit = _length_unit(data)
    converted = in_file_units(data, float(overlap), change.get("unit"), "length")
    if converted <= 0:
        raise RepairError(f"Overlap past the widest cut must be above 0; it would be {_text(converted)} {unit}")
    after["cover"] = {"layup": angles, "overlap": converted}
    written = _as_written(overlap, change.get("unit"), unit)
    return after, (f"Cover plies: off → on, {_plies_words(angles)}, {_text(converted)} {unit} past the widest cut" + (f" ({written})" if written else ""))


def _one(data: dict[str, Any], change: Any) -> tuple[dict[str, Any], str]:
    if not isinstance(change, dict) or change.get("action") not in REPAIR_SHAPE_ACTIONS:
        raise RepairError(f"the action must be one of {', '.join(REPAIR_SHAPE_ACTIONS)}")
    _system(data)  # the units the description is stated in, refused in the engine's words when it names none it knows
    kind = kind_of(data)
    if kind not in REPAIR_KINDS:
        raise RepairError(f"kind must be one of {', '.join(REPAIR_KINDS)}, got {kind!r}")
    if change["action"] in STEP_ACTIONS:
        return _change_steps(data, change, kind)
    if change["action"] == "feature":
        return _change_feature(data, change, kind)
    return _change_size(data, change, kind)


def change_repair_shape(data: Any, changes: list[dict[str, Any]]) -> RepairShapeChanged:
    """The description after the shape changes, made in order on a copy. Each change is a dict with `action`, one of
    `REPAIR_SHAPE_ACTIONS`:

    - set: `size` and `value` (and `unit`, as the engineer wrote it): a size set to a value; the engine converts the unit.
    - scale: `size`, `factor`: the size times a positive factor other than 1 ("20% longer" is 1.2).
    - add: `size`, `value` (and `unit`): a signed amount added to the size ("5 mm bigger" is 5 mm).
    - add_steps, remove_steps, set_steps (`count`, and `angles` for a new step where the patch's plies are listed), regroup (`count` plies
      in each step) and regroup_steps (the same plies in `count` steps): the engine's changes of steps (ADR-0136).
    - feature: `feature` (cover on a flush repair, strip on either kind) and `on`; the cover plies are turned on with their `angles`,
      lowest first, and `sizes` {"cover_overlap": value} (in `unit`); none is chosen for the engineer (ADR-0003).

    Whether the repair after can be made is `judged`'s to say; what is refused here is a change that cannot be written."""
    out = RepairShapeChanged(repair=data)
    if not isinstance(data, dict):
        out.refused.append({"change": 0, "reason": "A repair is a table of values"})
        return out
    if not isinstance(changes, list) or not changes:
        out.refused.append({"change": 0, "reason": "no change was given"})
        return out
    if len(changes) > MAX_SHAPE_CHANGES:
        out.refused.append({"change": 0, "reason": f"at most {MAX_SHAPE_CHANGES} changes at a time; {len(changes)} were given"})
        return out
    changed = data
    done = []
    for index, change in enumerate(changes, start=1):
        try:
            changed, line = _one(changed, change)
            done.append(line)
        except (RepairError, ValueError, TypeError, KeyError) as exc:
            out.refused.append({"change": index, "reason": _refusal(exc)})
    if out.refused:
        return out
    out.repair, out.done = changed, done
    return out
