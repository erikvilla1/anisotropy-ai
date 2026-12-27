"""The workspace's tools over a model's setup (ADR-0143): one set of typed steps for the page, the MCP server and, from build step 2, the
workspace's planner. A tool reads the model as a project keeps it (`content`: the form's rows as text and a plate's lists, as the page
writes them, `lib/project-store.ts`) and answers in data. No model is asked here and nothing here computes a result (ADR-0001): the fea
package judges every row and every list at check time, as always (ADR-0051).

- `read_setup`: what the model is, in its own units: the test, the size, the regions a plate is held and loaded on with where each lies
  and whether it is an end or a side, and what is held and loaded, one line each.
- `regions`: the plate's regions, all of them or those of one role: its ends (the edges across the width at y = 0 and y = length, which
  a pull along the plate acts on, and the tabs there), its sides (the long edges), its edges or its areas.
- `change_setup`: typed changes (hold, move, force, pressure, free, unload, row) made on a copy, every one or none: what changed, one line
  each, or why each refused change cannot be made. The page's own reader (`lib/plate-edits.ts`) applies a sentence by the same rules: a
  new hold on a region takes the place of the one it had, a new force along a direction or a new pressure takes the place of the one
  there, and tension pulls along an edge's outward normal (`plate_proposals.EDGE_NORMAL`). A pressure is uniform, or a double half-sine
  over its area with the value at the area's middle (`distribution`, ADR-0054 amendment 2).
- `plate_values`: the values the fea package takes for a plate on the model tree, as `lib/tension-screen.ts` (`plateTreeValues`) writes
  them; `tests/fixtures/studio-plate/plate-values.json` holds what the page writes, and the page and this module are both tested on it.
"""

from __future__ import annotations

import copy
import functools
import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from anisotropy_engine.layup_text import LAYUP_WRITTEN, MOST_LAYUP_PLIES, layup_parts  # noqa: F401  (read here by the planners too)

from .plate_loads import in_unit, per_length, total_of
from .plate_proposals import EDGE_NORMAL
from .proposals import (_NUMBER, _POWER, _TEN_ALONE, number_of, COUPON_UNITS, HIDDEN_ENDINGS, HIDDEN_KEYS, _plain, _written, as_given, coupon_converted, line_load_total,
                        line_load_unit, unit_named)

REPO = Path(__file__).resolve().parents[3]
FORM_DEFINITION = REPO / "lib" / "coupon-form-definition.json"  # written by fea/tools/export_form_definition.py; the page is built from it

ACTIONS = ("hold", "move", "force", "pressure", "free", "unload", "row", "layup")
# How a pressure is spread over its area (ADR-0054 amendment 2), as the fea package names them (`spec.PRESSURE_DISTRIBUTIONS`): a list
# entry writes `distribution` only when it is not uniform, so a uniform pressure is kept as it always was.
DISTRIBUTIONS = ("uniform", "sine")
ROLES = ("all", "ends", "sides", "edges", "areas")
MAX_CHANGES = 24
MAX_TEXT = 200
# The rows of the form the page groups, as `lib/studio-form.ts` names them; which a test shows is `_visible`, as `sectionsFor` there.
HOLE_KEYS = ("hole_diameter", "hole_circumferential", "hole_radial", "hole_ring", "hole_growth")
BENDING_KEYS = ("span", "overhang", "load_span")
GRIP_KEYS = ("grips", "region", "tab_length")
LOADING_KEYS = ("control", "value")
TAB_KEYS = ("tab_thickness", "tab_bevel", "tab_material")
STRAIN_KEYS = ("strain_device", "strain_length")
DOGBONE_KEYS = ("narrow_width", "narrow_length", "radius", "outer_radius")
ISOTROPIC_KEYS = ("thickness", "own_E", "own_nu")
ISOTROPIC_TESTS = ("unnotched tension", "unnotched compression", "open-hole tension")
PLY_MATERIAL_KEYS = ("library", "own_E1", "own_E2", "own_G12", "own_nu12", "own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6", "G13", "G23",
                     "f12_star")
OPEN_HOLE_TEST = "open-hole tension"
BENDING_TESTS = ("three-point bending", "four-point bending")
FOUR_POINT_TEST = "four-point bending"
DOGBONE_TEST = "unnotched tension"
# Rows a change may not make: the test and the unit system change what every other row means, and the page changes them itself. The test
# is the one exception, by `_test_change`: a coupon's test set to another coupon test the workspace runs (ADR-0144 amendment 20)
FIXED_ROWS = frozenset({"test", "units"})
# The rows that say an own ply material is given: its name, or a constant alone, which the package names (ADR-0090 amendment 3)
OWN_SAID = ("own_name", "own_E1", "own_E2", "own_G12", "own_nu12")
NUMBER = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$", re.IGNORECASE)
# The Ply thickness row's split into one thickness per ply row (ADR-0046 amendment 10), as intake.THICKNESS_SPLIT reads it
THICKNESS_SPLIT = re.compile(r"\s*[;/]\s*|,\s+")
ANGLE_UNITS = {"rad": Decimal(1), "radian": Decimal(1), "radians": Decimal(1),
               "deg": None, "degs": None, "degree": None, "degrees": None, "°": None}  # None: degrees, times pi/180
ABAQUS_NAMES: list[tuple[frozenset[int], str]] = [(frozenset({1, 2, 3}), "pinned"), (frozenset({1, 5, 6}), "XSYMM"),
                                                   (frozenset({2, 4, 6}), "YSYMM"), (frozenset({3, 4, 5}), "ZSYMM")]


@functools.cache
def form_definition() -> dict[str, Any]:
    """The coupon form the page is built from."""
    return json.loads(FORM_DEFINITION.read_text(encoding="utf-8"))


def _fields() -> list[dict[str, Any]]:
    return [f for section in form_definition()["sections"] for f in section["fields"]]


def _field(key: str) -> dict[str, Any] | None:
    return next((f for f in _fields() if f["key"] == key), None)


def plate_test() -> str:
    return form_definition().get("plate", {}).get("test", "plate")


def coupon_tests() -> list[str]:
    """The tests a change may make a coupon (ADR-0144 amendment 20): those the workspace runs (`enabled`, as the page's `isTestEnabled`
    offers them), never the plate, which is held and loaded on its own regions, nor the fibre tow, which has its own form."""
    runs = (form_definition().get("enabled") or {}).get("tests", ())
    tow = (form_definition().get("tow") or {}).get("test")
    return [t for t in (_field("test") or {}).get("words", []) if t in runs and t not in (plate_test(), tow)]


def tests_showing(key: str, form: dict[str, str]) -> list[str]:
    """The coupon tests whose form shows a row, as `_visible` decides it for each."""
    return [t for t in coupon_tests() if _visible(key, {**form, "test": t})]


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def units_of(form: dict[str, str]) -> str:
    """The system a form is stated in: its Units row, or the form's own when the row is blank or unknown (`unitsOf`)."""
    systems = form_definition()["unit_systems"]
    stated = _text(form.get("units"))
    return stated if stated in systems else form_definition()["units"]


def unit_labels(form: dict[str, str]) -> dict[str, str]:
    return form_definition()["unit_systems"][units_of(form)]["labels"]


def _js_number(text: str) -> int | float:
    """A row's text as the page's `Number(text)` reads it, written to JSON as the page writes it: a whole number without a decimal point."""
    value = float(text)
    return int(value) if value.is_integer() and abs(value) < 2**53 else value


def _parsed(text: Any) -> Any:
    """A list entry's text as `plateValues` sends it: a number when it reads as one, else the text trimmed."""
    t = _text(text).strip()
    return _js_number(t) if NUMBER.match(t) else t


def _positive(text: Any) -> bool:
    """`Number(text) > 0` as the page reads a row: blank and words are not."""
    t = _text(text).strip()
    try:
        return t != "" and float(t) > 0
    except ValueError:
        return False


def _standard(form: dict[str, str]) -> dict[str, Any] | None:
    return next((p for p in form_definition()["standards"]["profiles"] if p["designation"] == form.get("standard")), None)


def _visible(key: str, form: dict[str, str]) -> bool:
    """Whether the form shows a row for its test, as `sectionsFor` in `lib/studio-form.ts` decides it."""
    test = _text(form.get("test"))
    plate = test == plate_test()
    bending = test in BENDING_TESTS
    isotropic = form.get("material_kind") == "isotropic" and test in ISOTROPIC_TESTS
    if key in HOLE_KEYS:
        return test == OPEN_HOLE_TEST or plate
    if key in BENDING_KEYS:
        return bending and (key != "load_span" or test == FOUR_POINT_TEST)
    if key == "tab_length":
        return not bending
    if key in GRIP_KEYS:
        return not bending and not plate
    if key in LOADING_KEYS:
        return not plate
    if key in TAB_KEYS or key in STRAIN_KEYS:
        return not bending and not plate
    if key == "specimen":
        standard = _standard(form)
        return bool(standard and standard.get("variant_words"))
    if key in DOGBONE_KEYS:
        return test == DOGBONE_TEST
    if key == "material_kind":
        return test in ISOTROPIC_TESTS
    if key in ISOTROPIC_KEYS:
        return isotropic
    if re.fullmatch(r"ply_\d+", key) or key in PLY_MATERIAL_KEYS or key in ("symmetric", "ply_thickness", "criteria"):
        return not isotropic
    return True


# ----------------------------------------------------------------------------------------------------- the plate's lists

def lists_of(content: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """A project's plate lists, each list present, as `projectOfRecord` reads them."""
    plate = content.get("plate") if isinstance(content.get("plate"), dict) else {}
    return {key: [dict(e) for e in plate.get(key) or [] if isinstance(e, dict)] for key in ("supports", "loads", "regions")}


def form_of(content: dict[str, Any]) -> dict[str, str]:
    form = content.get("form") if isinstance(content.get("form"), dict) else {}
    return {k: v for k, v in form.items() if isinstance(v, str)}


def plate_lists_values(lists: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    """The lists as the API takes them (`plateValues`): numbers parsed, a blank value left out so the check names the row."""
    supports = [{"region": _text(s.get("region")), "dofs": list(s.get("dofs") or []),
                 **({"value": _parsed(s.get("value"))} if _text(s.get("value")).strip() else {})} for s in lists["supports"]]
    loads = [{"region": _text(l.get("region")), "pressure": _parsed(l.get("pressure")), **_spread(l)} if l.get("kind") == "pressure"
             else {"region": _text(l.get("region")), "dof": l.get("dof"), "total": _parsed(l.get("total"))} for l in lists["loads"]]
    regions = [{"name": _text(r.get("name")).strip(), **{k: _parsed(r.get(k)) for k in ("x0", "x1", "y0", "y1")}} for r in lists["regions"]]
    return {"supports": supports, "loads": loads, "regions": regions}


def _spread(load: dict[str, Any]) -> dict[str, str]:
    """A pressure's distribution as the values write it: nothing for a uniform one, as `plateValues` does."""
    distribution = _text(load.get("distribution")).strip()
    return {"distribution": distribution} if distribution and distribution != "uniform" else {}


def form_values(form: dict[str, str], lists: dict[str, list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    """The values object of a form (`buildValues`): every row the test shows, numbers parsed, blanks left out; a plate's lists beside."""
    values: dict[str, Any] = {"form_version": form_definition()["form_version"]}
    for f in _fields():
        if not _visible(f["key"], form):
            continue
        text = _text(form.get(f["key"])).strip()
        if not text:
            continue
        values[f["key"]] = _js_number(text) if f["kind"] in ("number", "whole", "angle") and NUMBER.match(text) else text
    if form.get("test") == plate_test() and lists is not None:
        values.update(plate_lists_values(lists))
    return values


def plate_values(content: dict[str, Any]) -> dict[str, Any]:
    """The values of a plate on the model tree (`plateTreeValues`): its rows and lists, and `"input": "plate"` so the fea package chooses
    what the engineer is not asked for, each with its reason (ADR-0089 amendment 8). A coupon's values are the tension screen's own
    (`tensionValues`), not these."""
    form = form_of(content)
    if form.get("test") != plate_test():
        raise ValueError(f"these are a plate's values, and this model is a {form.get('test') or 'coupon with no test yet'}")
    return {**form_values(form, lists_of(content)), "input": "plate"}


def size_changes(content: dict[str, Any], rows: dict[str, str]) -> list[dict[str, Any]]:
    """The row changes that set a setup's rows to `rows` (each a number's text, or blank), leaving out a row that already holds that
    number or is already blank, which would change nothing (`change_setup` takes it as agreeing)."""
    form = form_of(content)
    changes = []
    for key, value in rows.items():
        before, new = _text(form.get(key)).strip(), _text(value).strip()
        same = before == new or (before != "" and new != "" and _decimal(before) is not None and _decimal(before) == _decimal(new))
        if not same:
            changes.append({"action": "row", "key": key, "value": new})
    return changes


def content_digest(content: dict[str, Any]) -> str:
    """The SHA-256 of a setup as stored, so a change worked out on one setup is never applied to another."""
    return hashlib.sha256(json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def setup_key(content: dict[str, Any]) -> str:
    """The SHA-256 of a setup as a version counts it (`setupKey` in `lib/model-versions.ts`): the filled rows but the date, and the lists."""
    rows = {k: v.strip() for k, v in form_of(content).items() if k != "date" and v.strip()}
    return hashlib.sha256(json.dumps([rows, lists_of(content)], sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------------------------------------- reading the model

def dof_word(dof: int) -> str:
    return form_definition().get("plate", {}).get("dofs", {}).get(str(dof), f"direction {dof}")


def held_line(region: str, dofs: list[int]) -> str:
    """A hold in one line, as `heldWords` in `lib/studio-copy.ts` writes it: fixed (encastre), or the directions with Abaqus's name."""
    held = set(dofs)
    if held >= {1, 2, 3, 4, 5, 6}:
        return f"{region}: fixed (encastre)"
    if 2 not in held and held >= {1, 3, 4, 5, 6}:
        return f"{region}: free to move along the coupon only"
    named = next((name for of, name in ABAQUS_NAMES if of == held), None)
    words = list(dict.fromkeys(dof_word(d) for d in dofs))
    return f"{region}: held along {', '.join(words)}" + (f" ({named})" if named else "")


def support_line(support: dict[str, Any], labels: dict[str, str]) -> str:
    region, dofs, value = _text(support.get("region")), list(support.get("dofs") or []), _text(support.get("value")).strip()
    if not value:
        return held_line(region, dofs)
    dof = dofs[0] if dofs else 0
    if dof >= 4:
        return f"{region}: turned {value} rad about {'xyz'[dof - 4]}"
    return f"{region}: moved {value} {labels['length']} along {dof_word(dof)}"


def load_line(load: dict[str, Any], labels: dict[str, str]) -> str:
    region = _text(load.get("region"))
    if load.get("kind") == "pressure":
        pressure = _text(load.get("pressure")).strip() or "?"
        lifting = pressure.startswith("-")
        sine = " at its middle, falling as a double half-sine to nothing on its sides" if _spread(load).get("distribution") == "sine" else ""
        return f"{region}: pressure of {pressure} {labels['stress']}{sine}, {'lifting the plate' if lifting else 'pressing down on the plate'}"
    return f"{region}: force of {_text(load.get('total')).strip() or '?'} {labels['force']} along {dof_word(int(load.get('dof') or 0))}"


def on_whole(region: str, form: dict[str, str]) -> str:
    """Where a hold, a move or a load of a plate's region is put, said in the line of every one of them, so a message that meant a part of the
    region reads that it was not (ADR-0101 amendment 20): "on the whole left edge (350 mm)". As `onWhole` in `lib/studio-plate.ts`."""
    what, _, side = region.partition("-")
    if what == "Edge" and region in EDGE_NORMAL:
        length = _text(form.get("length" if side in ("Left", "Right") else "width")).strip()
        return f", on the whole {side.lower()} edge" + (f" ({length} {unit_labels(form)['length']})" if length else "")
    if what == "Tab" and side in ("Top", "Bottom"):
        return f", on the whole {side.lower()} tab"
    return {"Face": ", on the whole face", "Hole": ", all around the hole"}.get(region, ", on this box alone")


def region_options(form: dict[str, str], lists: dict[str, list[dict[str, Any]]]) -> list[dict[str, str]]:
    """The regions a plate's supports and loads may name (`regionOptions`): the edges, the hole's ring with a hole, the face, the tabs with
    a tab length, and the boxes drawn."""
    plate = form_definition().get("plate", {})
    hole = _text(form.get("hole_diameter")).strip() != ""
    edges = [*plate.get("edges", []), *(plate.get("with_hole", ["Hole"]) if hole else [])]
    areas = [*plate.get("areas", ["Face"]), *(plate.get("with_tabs", ["Tab-Bottom", "Tab-Top"]) if _positive(form.get("tab_length")) else []),
             *[_text(r.get("name")) for r in lists["regions"] if _text(r.get("name"))]]
    return [*({"name": n, "kind": "edge"} for n in edges), *({"name": n, "kind": "area"} for n in areas)]


def _described(option: dict[str, str], form: dict[str, str], lists: dict[str, list[dict[str, Any]]], labels: dict[str, str]) -> dict[str, str]:
    """Where a region lies, in the plate's axes and the rows as written: its length runs along y and its width along x."""
    name, unit = option["name"], labels["length"]
    length, width, tab = (_text(form.get(k)).strip() for k in ("length", "width", "tab_length"))
    across = f"across the width{f' ({width} {unit})' if width else ''}"
    along = f"along the length{f' ({length} {unit})' if length else ''}"
    where = {
        "Edge-Bottom": ("end", f"the bottom end, at y = 0, {across}"),
        "Edge-Top": ("end", f"the top end, at y = {length or 'the length'}, {across}"),
        "Edge-Left": ("side", f"the left side, at x = 0, {along}"),
        "Edge-Right": ("side", f"the right side, at x = {width or 'the width'}, {along}"),
        "Hole": ("hole", "the edge of the hole"),
        "Face": ("area", "the whole face of the plate"),
        "Tab-Bottom": ("end", f"the tab at the bottom end, {tab} {unit} long"),
        "Tab-Top": ("end", f"the tab at the top end, {tab} {unit} long"),
    }.get(name)
    if where is None:
        box = next((r for r in lists["regions"] if _text(r.get("name")) == name), {})
        where = ("area", f"a box drawn on the face: x {_text(box.get('x0'))} to {_text(box.get('x1'))}, y {_text(box.get('y0'))} to "
                         f"{_text(box.get('y1'))} {unit}")
    return {"name": name, "kind": option["kind"], "role": where[0], "where": where[1]}


def regions(content: dict[str, Any], role: str = "all") -> list[dict[str, str]]:
    """A plate's regions with where each lies, all of them or those of one role (`ROLES`). The ends are what a pull along the plate's
    length acts on; the sides run along the length, so a pull there acts across the width."""
    if role not in ROLES:
        raise ValueError(f"role must be one of {', '.join(ROLES)}; got {role!r}")
    form, lists = form_of(content), lists_of(content)
    labels = unit_labels(form)
    found = [_described(o, form, lists, labels) for o in region_options(form, lists)]
    keep = {"all": lambda r: True, "ends": lambda r: r["role"] == "end", "sides": lambda r: r["role"] == "side",
            "edges": lambda r: r["kind"] == "edge", "areas": lambda r: r["kind"] == "area"}[role]
    return [r for r in found if keep(r)]


def read_setup(content: dict[str, Any]) -> dict[str, Any]:
    """The model as it stands, in its own units, for a reader that sees no page: what it is, its size, its regions with their roles, and
    what is held and loaded, one line each. Values are the rows as written; nothing is computed."""
    form, lists = form_of(content), lists_of(content)
    labels = unit_labels(form)
    test = _text(form.get("test")).strip()
    plate = test == plate_test()
    layup = [form[k].strip() for k in sorted((k for k in form if re.fullmatch(r"ply_\d+", k)), key=lambda k: int(k[4:])) if form[k].strip()]
    reading: dict[str, Any] = {
        "test": test or None, "is_plate": plate, "units": {"system": units_of(form), **{k: labels[k] for k in ("length", "force", "stress")}},
        "size": {k: _text(form.get(k)).strip() or None for k in ("length", "width", "tab_length", "hole_diameter") if _visible(k, form)},
        "material": _text(form.get("library")).strip() or ("own material" if any(_text(form.get(k)).strip() for k in OWN_SAID) else None),
        "layup": {"plies_bottom_first": layup, "symmetric": _text(form.get("symmetric")).strip() or None},
        "element_size": _text(form.get("element_size")).strip() or None,
        "digest": content_digest(content),
    }
    if plate:
        reading |= {
            "regions": regions(content),
            "held": [support_line(s, labels) for s in lists["supports"]],
            "loaded": [load_line(l, labels) for l in lists["loads"]],
            "note": ("The plate's length runs along y. A pull or push along the length acts on its ends (Edge-Bottom and Edge-Top, or the "
                     "tabs there); Edge-Left and Edge-Right are its long sides, and a force on them acts across the width."),
        }
    else:
        reading["note"] = (f"This model is a {test or 'coupon not yet set up'}: it is held and loaded by its test's grips, through the "
                           "Loading rows. Supports and loads on named regions are a plate's.")
    return reading


# ----------------------------------------------------------------------------------------------------- changing the setup

def library() -> dict[str, str]:
    """The library's materials a coupon or a plate may take, by id with the name the page shows (`libraryOptions`, lib/studio-form.ts)."""
    return {str(entry["Id"]): str(entry.get("Name") or entry["Id"]) for entry in form_definition().get("library", [])}


@dataclass
class Changed:
    """What a set of changes makes of a setup: the content after, the lines of what changed, and the changes refused with the reason. A
    refused change leaves the setup as it was: every change is made, or none."""

    content: dict[str, Any]
    done: list[str] = field(default_factory=list)
    refused: list[dict[str, Any]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.refused


THOUSANDS = re.compile(r"[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?")


def _decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    text = str(value).strip().replace("−", "-")
    if THOUSANDS.fullmatch(text):  # "52,000", "1,250.5": one number written with thousands separators (ADR-0143 amendment 2)
        text = text.replace(",", "")
    if _POWER.fullmatch(text) or _TEN_ALONE.fullmatch(text):  # "18.2 x 10^6": one number times a power of ten (ADR-0139 amendment 8), or "10^7"
        return number_of(text)
    if not NUMBER.match(text):
        return None
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _converted(value: Decimal, unit: Any, target: str) -> Decimal | str:
    """A value converted to the row's unit (`target`): within the model's own system by an exact power of ten, and from the other
    system by the engine's own constants, once, where it enters (`proposals.coupon_converted`, ADR-0061 amendment 2). A unit of
    another quantity is refused in words."""
    written = _text(unit).strip()
    if not written:
        return value
    named = unit_named(written)
    if named == target:
        return value
    converted = coupon_converted(value, named, target) if named is not None else None
    if converted is None:
        return f"{written} is not a unit of this value, which the model states in {target}"
    return converted


def _load_in(value: Decimal, unit: Any, target: str, kind: str) -> Decimal | str:
    """A plate's force or pressure in its own unit: any unit of that kind ("daN", "kN/m²", "psf"), read whole and by its capitals (ADR-0101
    amendment 20)."""
    taken = in_unit(value, _text(unit), target, kind)
    if taken is not None:
        return taken
    refused = _converted(value, unit, target)
    return refused if isinstance(refused, str) else f"{_written(abs(value))} {_text(unit).strip()} is not a {kind} this plate takes"


def _given(value: Decimal, unit: Any, target: str) -> str:
    """" (56 mm as given)" beside a value converted from the other system's unit, so the line shows both; empty otherwise."""
    written = _text(unit).strip()
    return as_given(value, unit_named(written), target) if written else ""


def _load_given(value: Decimal, unit: Any, target: str) -> str:
    """The same for a plate's force, also in a unit the other pages have no name for ("5 kgf as given")."""
    written = _text(unit).strip()
    return _given(value, unit, target) or (f" ({_written(value)} {written} as given)" if written and unit_named(written) is None else "")


def _pressure_given(value: Decimal, unit: Any, target: str) -> str:
    """The same beside a plate's pressure, in any unit but the plate's own ("0.4 psi as given" on one kept in ksi): a pressure is often
    given in a unit a thousandth of the page's, and its converted number is not one the engineer wrote (ADR-0061 amendment 5)."""
    written = _text(unit).strip()
    named = unit_named(written) or written
    return "" if not named or named == target else f" ({_written(value)} {named} as given)"


def _angle(value: Decimal, unit: Any) -> Decimal | str:
    written = _text(unit).strip().lower()
    if not written:
        return value
    if written not in ANGLE_UNITS:
        return f"{_text(unit)} is not an angle's unit: give the turn in rad or degrees"
    factor = ANGLE_UNITS[written]
    if factor is not None:
        return value * factor
    return Decimal(repr(float(value) * math.pi / 180))  # as the page turns degrees into radians


def _ply_keys() -> list[str]:
    """The form's ply rows, bottom first."""
    return sorted((f["key"] for f in _fields() if re.fullmatch(r"ply_\d+", f["key"])), key=lambda k: int(k[4:]))


def _angle_text(angle: float) -> str:
    return _written(Decimal(repr(angle)).normalize()) if angle else "0"


def layup_words(listed: list[str], symmetric: bool) -> str:
    """A layup as the rows hold it, in brackets: "[45/0/-45/90]s", or "blank" with no ply."""
    return f"[{'/'.join(listed)}]{'s' if symmetric else ''}" if listed else "blank"


def _layup_change(change: dict[str, Any], form: dict[str, str]) -> tuple[dict[str, str], str] | str:
    """A layup set as written: every ply row and Symmetric at once, the rows past the last ply left blank, and the line that says so;
    or why it cannot be set. A layup with more plies than the form's rows is set by its half when it mirrors itself."""
    text = _text(change.get("value")).strip()
    if not text:
        return "a layup is written in brackets, bottom ply first, such as [45/0/-45/90]s"
    if form.get("material_kind") == "isotropic" and _text(form.get("test")) in ISOTROPIC_TESTS:
        return "the material is isotropic, so it has no plies: set Material kind to plies first"
    parts = layup_parts(text)
    if parts is None:
        return (f"{text} is not a layup written as plies in brackets, bottom ply first, each an angle with a count when it repeats "
                "(such as [45/0/-45/90]s or [±45/0₂]s)")
    listed, symmetric = parts
    if any(abs(a) > 90 for a in listed):
        return f"{text} has a ply that is not an angle from -90 to 90 degrees"
    keys = _ply_keys()
    if len(listed) > len(keys) and not symmetric and len(listed) % 2 == 0 and listed == listed[::-1]:
        listed, symmetric = listed[: len(listed) // 2], True  # a stack that mirrors itself, set by its half
    if len(listed) > len(keys):
        return f"{text} lists {len(listed)} plies; the form holds {len(keys)}"
    before = [_text(form.get(k)).strip() for k in keys]
    before_words = layup_words([b for b in before if b], _text(form.get("symmetric")).strip() == "yes")
    rows = {k: (_angle_text(listed[i]) if i < len(listed) else "") for i, k in enumerate(keys)}
    rows["symmetric"] = "yes" if symmetric else "no"
    if all(_text(form.get(k)).strip() == v for k, v in rows.items()):  # the rows hold it already: the change agrees and changes nothing
        return {}, f"Layup, bottom ply first: {before_words}, as the setup has it"
    form.update(rows)
    after_words = layup_words([rows[k] for k in keys[: len(listed)]], symmetric)
    plies = len(listed) * (2 if symmetric else 1)
    return rows, f"Layup, bottom ply first: {before_words} → {after_words} ({plies} plies)"


def _js_written(value: Decimal) -> str:
    """A value as the lists keep it: plain digits, at most twelve significant figures, as the page's `written`."""
    return _written(Decimal(f"{value:.12g}") if value != 0 else Decimal(0))


def loading_of(unit: Any) -> str | None:
    """The Loading type a coupon's Value has by its unit: a length is a travel, a force or a load per unit of width is a force."""
    unit = _text(unit).strip()
    if line_load_unit(unit) is not None:
        return "force"
    return {"force": "force", "length": "displacement"}.get(COUPON_UNITS.get(unit_named(unit) or "", ("",))[0])


def _loading_first(changes: list[Any]) -> list[tuple[int, Any]]:
    """The changes with their numbers, in the order they are made: a Loading type written after the Value it is the type of is made
    just before it, so the two rows may come in either order (ADR-0144 amendment 40). A Test set between them keeps the order written."""
    made = list(enumerate(changes, start=1))
    keys = [change.get("key") if isinstance(change, dict) and change.get("action") == "row" else None for change in changes]
    # a plate's size is set before the first load per length it makes a total of, whichever the message says first (ADR-0101 amendment 20)
    lines = [i for i, change in enumerate(changes) if isinstance(change, dict) and change.get("action") == "force" and per_length(_text(change.get("unit"))) is not None]
    later = [i for i, key in enumerate(keys) if lines and key in ("length", "width", "units") and i > lines[0]]
    if later and "test" not in keys[lines[0]:]:
        return [*made[:lines[0]], *(made[i] for i in later), *(one for i, one in enumerate(made) if i >= lines[0] and i not in later)]
    if keys.count("value") == keys.count("control") == 1:
        value, control = keys.index("value"), keys.index("control")
        if value < control and "test" not in keys[value:control]:
            made.insert(value, made.pop(control))
    return made


def _row_change(change: dict[str, Any], form: dict[str, str]) -> tuple[str, str] | str:
    """A row set to a value: the row's new text and the line that says so, or why it cannot be set."""
    into = form  # what the change is written to; below, `form` may be a copy with the Loading type the value gives
    key = _text(change.get("key")).strip()
    f = _field(key)
    if f is None:
        return f"{key or 'the row'} is not a row of the form"
    if key == "test":
        return _test_change(change, form, f)
    if key in FIXED_ROWS or key in HIDDEN_KEYS or key.endswith(HIDDEN_ENDINGS):
        return f"{f['label']} is set on the page, not by a change"
    if not _visible(key, form):
        others = tests_showing(key, form) if _text(form.get("test")) not in (plate_test(), (form_definition().get("tow") or {}).get("test")) else []
        return (f"{f['label']} is not a row of a {_text(form.get('test')) or 'model with no test yet'}"
                + (f": it is a row of a {' or a '.join(others)}, so set the Test first" if others else ""))
    raw = change.get("value")
    text = "" if raw is None else _text(raw).strip().replace("−", "-")
    labels = unit_labels(form)
    per = ""  # a load per unit of width, said beside the force it made
    given = ""  # a value given in the other system's unit, said beside the value it made (ADR-0061 amendment 2)
    typed = ""  # the Loading type a value's unit gave where none was set, said beside the value (ADR-0144 amendment 40)
    if f.get("unit") == "amount" and text and not _text(form.get("control")).strip() and _visible("control", form) \
            and (loading := loading_of(change.get("unit"))) is not None:
        form = {**form, "control": loading}
        typed = f" ({'a force' if loading == 'force' else 'a travel'}, so the Loading type is {loading})"
    if text == "":
        if f.get("required"):
            return f"{f['label']} is required and cannot be left blank"
        new = ""
    elif key == "ply_thickness" and len(parts := [p for p in THICKNESS_SPLIT.split(text) if p]) > 1:
        # one thickness per ply row when the plies differ, bottom first (ADR-0046 amendment 10); the form's check matches the count to the rows
        each = []
        for part in parts:
            number = _decimal(part)
            if number is None:
                return f"{part!r} is not a number: give one thickness per ply row, bottom first, split by commas"
            converted = _converted(number, change.get("unit"), labels["length"])
            if isinstance(converted, str):
                return converted
            if converted <= 0:
                return f"{part} is not a ply's thickness: each is a number greater than 0"
            each.append(_written(converted))
        new = ", ".join(each)
        if _given(Decimal(0), change.get("unit"), labels["length"]):
            given = f" ({', '.join(parts)} {_text(change.get('unit')).strip()} as given)"
    elif f["kind"] in ("number", "whole", "angle"):
        number = _decimal(text)
        if number is None:
            return f"{text!r} is not a number"
        if f["kind"] == "angle":
            if _text(change.get("unit")).strip() and _text(change.get("unit")).strip().lower() not in ("deg", "degs", "degree", "degrees", "°"):
                return f"a ply's angle is in degrees, not {change.get('unit')}"
            if abs(number) > 90:
                return f"{text} is not an angle from -90 to 90 degrees"
        elif f.get("unit") == "amount" and (line := line_load_unit(_text(change.get("unit")))) is not None:
            # a load per unit of width ("4 N/mm", "20 lbf per in") is a force under force loading: the line load times the coupon's width,
            # which a change before it may set (ADR-0088 amendment 8); the line says both
            if _text(form.get("control")).strip() != "force":
                return f"{f['label']} takes a load per unit of width only under force loading: set the Loading type to force first"
            width = _decimal(_text(form.get("width")))
            if width is None or width <= 0:
                return f"{number} {line[0]}/{line[1]} is a load per unit of width, and the coupon has no width: set the width first"
            total = line_load_total(number, line, width, labels["length"], labels["force"])
            if isinstance(total, str):
                return total
            per = f"{_written(number)} {line[0]}/{line[1]} across the {_written(width)} {labels['length']} width"
            number = total
        elif f.get("unit") == "amount" and _text(change.get("unit")).strip():
            # a coupon's Value is a travel under displacement and a force under force (the Loading type row, set first)
            control = _text(form.get("control")).strip()
            quantity = COUPON_UNITS.get(unit_named(_text(change.get("unit"))) or "", ("",))[0]
            wanted = "force" if control == "force" else "length" if control == "displacement" else None
            if wanted is None:
                return f"{f['label']} is a travel or a force by the Loading type, which is not set: set the Loading type first"
            if quantity != wanted:
                return (f"{f['label']} is a {'force' if wanted == 'force' else 'travel'} under {control} loading, and {change.get('unit')} is not: "
                        f"set the Loading type to {'displacement' if wanted == 'force' else 'force'} first, or give the value in {labels[wanted]}")
            converted = _converted(number, change.get("unit"), labels[wanted])
            if isinstance(converted, str):
                return converted
            given = _given(number, change.get("unit"), labels[wanted])
            number = converted
        elif f.get("unit") in labels:
            converted = _converted(number, change.get("unit"), labels[f["unit"]])
            if isinstance(converted, str):
                return converted
            given = _given(number, change.get("unit"), labels[f["unit"]])
            number = converted
        elif _text(change.get("unit")).strip():
            return f"{f['label']} is a pure number and carries no unit"
        if f["kind"] == "whole" and number != number.to_integral_value():
            return f"{f['label']} takes a whole number"
        new = _written(number)
    elif f["kind"] == "list":
        if f.get("words") and text not in f["words"]:
            return f"{text!r} is not one of {f['label']}'s choices: {', '.join(f['words'])}"
        new = text
    else:
        if len(text) > MAX_TEXT:
            return f"{f['label']} takes at most {MAX_TEXT} characters"
        new = text
    label = f.get("labels", {}).get(units_of(form), f["label"])
    before = _text(form.get(key)).strip()
    same = before == new or (f["kind"] in ("number", "whole") and before != "" and new != ""
                             and _decimal(before) is not None and _decimal(before) == _decimal(new))
    if same:  # the row already holds it (after any conversion): the change agrees and changes nothing, so it refuses nothing with it
        if typed:
            into["control"] = form["control"]
        return before, f"{label}: {before or 'blank'}{given}{typed}, as the setup has it"
    into[key] = new
    if typed:
        into["control"] = form["control"]
    return new, f"{label}: {before or 'blank'} → {new or 'blank'}" + (f" ({per})" if per else "") + given + typed


def _test_change(change: dict[str, Any], form: dict[str, str], f: dict[str, Any]) -> tuple[str, str] | str:
    """A coupon's test set to another coupon test the workspace runs (ADR-0144 amendment 20), as the page's `withTest` sets it: a standard
    that does not cover the new test goes back to none, with its specimen and a Size from that its size wrote. The rows the new test shows
    are set by the changes after it; those it hides keep their values, as on the page."""
    now = _text(form.get("test")).strip()
    tow = (form_definition().get("tow") or {}).get("test")
    if now in (plate_test(), tow):
        return f"{f['label']} is set on the page, not by a change, on a {now}"
    test = _text(change.get("value")).strip()
    offered = coupon_tests()
    if test not in offered:
        return f"{test or 'a blank test'} is not a test this workspace runs on a coupon; it runs {', '.join(offered)}"
    if test == now:
        return now, f"{f['label']}: {now}, as the setup has it"
    form["test"] = test
    line = f"{f['label']}: {now or 'blank'} → {test}"
    standard = _standard(form)
    if standard and test not in standard.get("tests", []):
        none = form_definition()["standards"]["none"]
        said = _text(form.get("size_from"))
        form.update(standard=none, specimen="", size_from="" if said.startswith(f"{standard['designation']}, ") else said)
        line += f" ({standard['designation']} covers {' and '.join(standard.get('tests', []))}, not {test}: the Standard row is back to {none})"
    return test, line


def change_setup(content: dict[str, Any], changes: list[dict[str, Any]]) -> Changed:
    """The setup after the changes, made in order on a copy. Each change is a dict with `action`, one of `ACTIONS`:

    - hold: `region`, `dofs` (1 to 3 along x, y, z; 4 to 6 about them). It takes the place of the region's hold; a set move of another
      direction stays.
    - move: `region`, `dof`, `value` (and `unit`): the region moved along a direction (1 to 3) or turned about one (4 to 6) by a set amount;
      it takes the place of the region's force along that direction.
    - force: `region`, `value` (and `unit`), and `dof` (1 to 3) with the value signed, or `sense` tension or compression on a straight edge,
      which takes its direction and sign from the edge's outward normal. The total over the region; it takes the place of the region's
      force or set move along that direction, and is refused along a direction the region is held in (the support would carry it).
    - pressure: `region` (an area), `value` (and `unit`), and `distribution` uniform (the default) or sine, `value` then at the area's
      middle and falling as a double half-sine to nothing on its sides: positive presses down on the plate. It takes the place of the
      region's pressure.
    - free: `region`: every hold and move on it removed. unload: `region`: every load on it removed.
    - row: `key`, `value` (and `unit`): a row of the form set, or left blank with an empty value.
    - layup: `value`, the layup as written ("[45/0/-45/90]s", "[±45/0₂]s"): every ply row and Symmetric set at once, bottom ply first,
      and the ply rows past it left blank (ADR-0144 amendment 5).

    A value is in the model's own units unless a unit is given; a unit of the other system is converted by the engine's constants and
    the line says what was given (ADR-0061 amendment 2). A row or layup set to what it already holds agrees: its line says so and it
    refuses nothing with it.
    """
    after = copy.deepcopy(content)
    form, lists = form_of(after), lists_of(after)
    labels = unit_labels(form)
    plate = form.get("test") == plate_test()
    out = Changed(content=content)
    if not isinstance(changes, list) or not changes:
        out.refused.append({"change": 0, "reason": "no change was given"})
        return out
    if len(changes) > MAX_CHANGES:
        out.refused.append({"change": 0, "reason": f"at most {MAX_CHANGES} changes at a time; {len(changes)} were given"})
        return out
    lines: dict[int, str] = {}  # each change's line, by its number
    placed: dict[int, str] = {}  # and the region it holds, moves or loads

    for index, change in _loading_first(changes):
        def refuse(reason: str, index: int = index) -> None:
            out.refused.append({"change": index, "reason": reason})

        def say(line: str, index: int = index) -> None:
            lines[index] = line

        if not isinstance(change, dict) or change.get("action") not in ACTIONS:
            refuse(f"the action must be one of {', '.join(ACTIONS)}")
            continue
        action = change["action"]
        if action == "layup":  # every ply row and Symmetric at once, as the layup is written (ADR-0144 amendment 5)
            laid = _layup_change(change, form)
            if isinstance(laid, str):
                refuse(laid)
            else:
                say(laid[1])
            continue
        if action == "row":
            made = _row_change(change, form)
            if isinstance(made, str):
                refuse(made)
            else:
                say(made[1])
            continue
        if not plate:
            refuse(f"supports and loads on named regions are a plate's, and this model is a {form.get('test') or 'coupon with no test yet'}: "
                   "its grips and pull are set by its Loading rows")
            continue
        options = {o["name"]: o["kind"] for o in region_options(form, lists)}
        region = _text(change.get("region")).strip()
        if region not in options:
            refuse(f"{region or 'no region'} is not a region of this plate; it has {', '.join(options)}")
            continue

        if action == "free":
            if not any(s.get("region") == region for s in lists["supports"]):
                refuse(f"nothing is held on {region}")
                continue
            lists["supports"] = [s for s in lists["supports"] if s.get("region") != region]
            say(f"{region}: no longer held")
            continue
        if action == "unload":
            if not any(l.get("region") == region for l in lists["loads"]):
                refuse(f"no load is on {region}")
                continue
            lists["loads"] = [l for l in lists["loads"] if l.get("region") != region]
            say(f"{region}: load removed")
            continue
        if action == "hold":
            dofs = change.get("dofs")
            if not isinstance(dofs, list) or not dofs or any(isinstance(d, bool) or d not in (1, 2, 3, 4, 5, 6) for d in dofs) or len(set(dofs)) != len(dofs):
                refuse("a hold names the directions it holds, each once, from 1 to 6 (1 to 3 along x, y, z; 4 to 6 about them)")
                continue
            dofs = sorted(int(d) for d in dofs)
            moving = [s for s in lists["supports"] if s.get("region") == region and _text(s.get("value")).strip() and (s.get("dofs") or [0])[0] not in dofs]
            lists["supports"] = [*(s for s in lists["supports"] if s.get("region") != region), *moving, {"region": region, "dofs": dofs, "value": ""}]
            say(held_line(region, dofs))
            placed[index] = region
            continue

        number = _decimal(change.get("value"))
        if number is None:
            refuse(f"{_text(change.get('value')) or 'no value'} is not a number")
            continue
        if number == 0:
            refuse("a value of zero changes nothing: a move of zero is a hold, and a load of zero is no load")
            continue

        if action == "pressure":
            if options[region] != "area":
                refuse(f"a pressure acts on an area, and {region} is an edge")
                continue
            distribution = change.get("distribution") or "uniform"
            if distribution not in DISTRIBUTIONS:
                refuse(f"a pressure is spread {' or '.join(DISTRIBUTIONS)} over its area")
                continue
            converted = _load_in(number, change.get("unit"), labels["stress"], "pressure")
            if isinstance(converted, str):
                refuse(converted)
                continue
            load = {"region": region, "kind": "pressure", "pressure": _js_written(converted), **_spread({"distribution": distribution})}
            lists["loads"] = [*(l for l in lists["loads"] if not (l.get("region") == region and l.get("kind") == "pressure")), load]
            say(load_line(load, labels) + _pressure_given(number, change.get("unit"), labels["stress"]))
            placed[index] = region
            continue

        if action == "force":
            sense, dof = change.get("sense"), change.get("dof")
            if sense is not None and dof is not None:
                refuse("a force takes a direction or a sense (tension or compression), not both")
                continue
            if sense is not None:
                if sense not in ("tension", "compression"):
                    refuse("a force's sense is tension or compression")
                    continue
                if region not in EDGE_NORMAL:
                    refuse(f"{sense} has no one direction on {region}: give the direction, 1, 2 or 3 (x, y or z)")
                    continue
                dof, outward = EDGE_NORMAL[region]
                number = abs(number) * (outward if sense == "tension" else -outward)
            elif isinstance(dof, bool) or dof not in (1, 2, 3):
                refuse("a force acts along a direction: 1, 2 or 3 (x, y or z)")
                continue
            dof = int(dof)
            working = ""
            if (line := per_length(_text(change.get("unit")))) is not None:  # over the edge's own length, with the working said
                made = total_of(number, line, region, {key: float(size) if (size := _decimal(form.get(key))) is not None else None for key in ("length", "width")},
                                labels["force"], labels["length"])
                converted = made if isinstance(made, str) else made[0]
                working = "" if isinstance(made, str) else f", {made[1]}"
            else:
                converted = _load_in(number, change.get("unit"), labels["force"], "force")
            if isinstance(converted, str):
                refuse(converted)
                continue
            total = _js_written(converted)
            if any(s.get("region") == region and not _text(s.get("value")).strip() and dof in (s.get("dofs") or []) for s in lists["supports"]):
                refuse(f"{region} is held along {dof_word(dof)}, so a force along {dof_word(dof)} there would go into the support: "
                       f"free {region} or hold it along other directions first")
                continue
            # one way of driving a direction of a region: the force takes the place of a set move along it, which would otherwise carry it
            moves = [s for s in lists["supports"] if s.get("region") == region and _text(s.get("value")).strip() and (s.get("dofs") or [0])[0] == dof]
            lists["supports"] = [s for s in lists["supports"] if not any(s is m for m in moves)]
            lists["loads"] = [*(l for l in lists["loads"] if not (l.get("region") == region and l.get("kind") == "force" and l.get("dof") == dof)),
                              {"region": region, "kind": "force", "dof": dof, "total": total}]
            say(load_line({"region": region, "kind": "force", "dof": dof, "total": total}, labels) + (f" ({sense})" if sense else "") + working
                        + (f", in place of its move of {_text(moves[-1].get('value')).strip()} {labels['length']} along {dof_word(dof)}" if moves else "")
                        + ("" if working else _load_given(_decimal(change.get("value")) or number, change.get("unit"), labels["force"])))
            placed[index] = region
            continue

        # move: a set displacement or turn, a boundary condition with a value
        dof = change.get("dof")
        if isinstance(dof, bool) or dof not in (1, 2, 3, 4, 5, 6):
            refuse("a move names one direction: 1 to 3 along x, y, z, or 4 to 6 about them")
            continue
        dof = int(dof)
        converted = _angle(number, change.get("unit")) if dof >= 4 else _converted(number, change.get("unit"), labels["length"])
        if isinstance(converted, str):
            refuse(converted)
            continue
        moved = _js_written(converted)
        on = [s for s in lists["supports"] if s.get("region") == region and dof in (s.get("dofs") or [])]
        kept = [s for s in lists["supports"] if s.get("region") != region or dof not in (s.get("dofs") or [])]
        kept += [{**s, "dofs": [d for d in s["dofs"] if d != dof]} for s in on if not _text(s.get("value")).strip() and len(s["dofs"]) > 1]
        lists["supports"] = [*kept, {"region": region, "dofs": [dof], "value": moved}]
        # and a set move takes the place of a force of the region along its direction, which the move would carry
        forces = [l for l in lists["loads"] if l.get("region") == region and l.get("kind") == "force" and l.get("dof") == dof]
        lists["loads"] = [l for l in lists["loads"] if not any(l is f for f in forces)]
        say(support_line({"region": region, "dofs": [dof], "value": moved}, labels)
                    + (f", in place of its force of {_text(forces[-1].get('total')).strip()} {labels['force']} along {dof_word(dof)}" if forces else "")
                    + (_given(number, change.get("unit"), labels["length"]) if dof < 4 else ""))
        placed[index] = region

    if out.refused:
        out.refused.sort(key=lambda refused: refused["change"])
        return out
    after["form"] = {**(after.get("form") or {}), **form}
    if plate:
        after["plate"] = {**(after.get("plate") or {}), **lists}
    out.content, out.done = after, [lines[index] + (on_whole(placed[index], form) if index in placed else "") for index in sorted(lines)]
    return out

# ===================================================================================================== values written with their units
# One reader for a number with its unit after it and for a list of values, shared by the planners (the part planner's cases, ADR-0171
# amendment 7; the coupon's and the plate's cases, ADR-0144), so every page takes the same lists.
NUMBER_IN_TEXT = _NUMBER
UNIT_AFTER = re.compile(r"\s*-?\s*([a-zµμ°\"]+(?:\s*/\s*[a-z]+)?)")

def measures(text: str, table: dict[str, Decimal]) -> list[tuple[int, int, Decimal, str]]:
    """Every number of plain text with a unit of the table written right after it: where it starts and ends, the number and the unit."""
    found = []
    for match in NUMBER_IN_TEXT.finditer(text):
        after = UNIT_AFTER.match(text, match.end())
        named = unit_named(after.group(1)) if after else None
        if named in table:
            found.append((match.start(), after.end(), number_of(match.group()) or Decimal(0), named))
    return found

def read_listed(text: str, table: dict[str, Decimal]) -> tuple[list[tuple[Decimal, str]], str | None]:
    """The values a list writes with their unit ("2, 4, 8 and 16 mm", "1 kN, 2 kN and 5 kN"): each number with the unit beside it, or
    every number with the one unit written after the last. The values and their units in order, or why the words are not such a list."""
    plain = _plain(text)
    numbers = list(NUMBER_IN_TEXT.finditer(plain))
    measured = measures(plain, table)
    if not numbers or not measured:
        return [], "not values with their unit"
    if len(measured) == len(numbers):
        return [(number, unit) for _, _, number, unit in measured], None
    if len(measured) == 1 and measured[0][0] == numbers[-1].start():
        unit = measured[0][3]
        return [(number_of(found.group()) or Decimal(0), unit) for found in numbers], None
    return [], "not values each with its unit, or all with the one unit after the last"
