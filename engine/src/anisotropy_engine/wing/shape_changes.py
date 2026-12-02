"""A wing's shape as CAD reads and changes it (ADR-0150): the wing's part of slice 5 of the CAD-first plan, after a coupon's (ADR-0148).

A wing is one description (ADR-0115, ADR-0116): its half span, chord, airfoil, two spars, spar caps, ribs, and the zones along the span
where a layup changes (ADR-0125). So its shape is read and changed in its wing file, and nothing here holds a geometry of its own.

- `wing_shape_map`: what the shape is made of, for a reader with no page (the AI among them): each size with its key, its plain names, its
  unit, its rule and its value as written (a spar's place also in a length from the leading edge); the airfoil; the ribs, each with its
  number from the root and its place; the spar caps and the zones FEA fills with plies; and what a change of span or chord leaves alone.
- `change_wing_shape`: typed shape changes (set a size, scale it, add to it; add, remove or move a rib; the ribs on or off), made in order
  on a copy of the wing file, every one or none. A relative change is worked here in decimals from the value as written: no model
  computes a number (ADR-0001). Each line says its arithmetic.

Whether the changed wing can be built and carries its loads is not judged here: the engine's reading of the file, the fea package's
shape and the hand calculation judge it (the API's `wing_shape_tools`).
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .description import MOST_RIBS, RIB_TOLERANCE, even_rib_stations

MAX_SHAPE_CHANGES = 24
DIGITS = 12  # significant figures a new value is kept to, as every value the page writes
MOST_DIGITS = 15  # a number is read with at most this many places either side of the point
SHAPE_ACTIONS = ("set", "scale", "add", "feature", "add_rib", "remove_rib", "move_rib")
FEATURES = ("ribs",)
# The length units of each system of a wing file (wing_file.WING_UNITS), in that system's length unit: a value in another system's is
# refused, never converted (as a coupon's is, ADR-0061).
LENGTHS = {"SI": {"m": Decimal(1), "cm": Decimal("0.01"), "mm": Decimal("0.001")}, "US": {"in": Decimal(1), "ft": Decimal(12)}}
UNIT_WORDS = {"meter": "m", "meters": "m", "metre": "m", "metres": "m", "millimeter": "mm", "millimeters": "mm", "millimetre": "mm",
              "millimetres": "mm", "centimeter": "cm", "centimeters": "cm", "centimetre": "cm", "centimetres": "cm", "inch": "in",
              "inches": "in", '"': "in", "foot": "ft", "feet": "ft", "'": "ft"}
PERCENT = ("%", "percent", "pct")
NACA = re.compile(r"naca[- ]?(\d{4})")


@dataclass(frozen=True)
class Size:
    """A size of a wing's shape: where its value sits in the wing file, its label, the words it is asked by, and its kind: a length in
    the file's unit, a share of the chord, or a name."""

    key: str
    label: str
    names: tuple[str, ...]
    kind: Literal["length", "chord", "name"]
    path: tuple[str, str] | None  # (table, key) in the wing file; None for the span, twice the half span


SIZES = (
    Size("half_span", "Half span", ("half span", "semi-span", "one wing's length", "longer", "shorter"), "length", ("geometry", "half_span")),
    Size("span", "Span, tip to tip", ("span", "wingspan", "wing span", "tip to tip"), "length", None),
    Size("chord", "Chord", ("chord", "width", "wider", "narrower", "deeper"), "length", ("geometry", "chord")),
    Size("airfoil", "Airfoil", ("airfoil", "aerofoil", "profile", "section", "NACA"), "name", ("geometry", "airfoil")),
    Size("front_spar", "Front spar", ("front spar", "forward spar", "front spar position"), "chord", ("geometry", "front_spar")),
    Size("rear_spar", "Rear spar", ("rear spar", "aft spar", "back spar", "rear spar position"), "chord", ("geometry", "rear_spar")),
    Size("front_cap_width", "Front spar cap width", ("front spar cap width", "front cap width", "front cap"), "length", ("spar_caps", "front_width")),
    Size("rear_cap_width", "Rear spar cap width", ("rear spar cap width", "rear cap width", "rear cap"), "length", ("spar_caps", "rear_width")),
    Size("rib_spacing", "Rib spacing", ("rib spacing", "rib pitch", "distance between ribs"), "length", ("geometry", "rib_spacing")),
)
BY_KEY = {s.key: s for s in SIZES}
PART_NAMES = {"skin": "Skins", "spar": "Spar webs", "spar_caps": "Spar caps"}


Text = Annotated[str, Field(max_length=40)]  # a value written as text: "2.4", "naca-4412"


class WingShapeChange(BaseModel):
    """One typed change to a wing's shape (ADR-0150).

    - set: `size` to `value` (with `unit`): a length in the file's system, a spar's place as a share of the chord (or in % of it, or as
      a length from the leading edge), the airfoil by its NACA name.
    - scale: `size` times `factor`, a number above 0 other than 1 ("20 % longer" is 1.2).
    - add: a signed `value` (with `unit`) added to `size` ("100 mm shorter" is -100 mm; a spar moved aft by a length).
    - feature: `feature` "ribs" turned `on` (with `sizes` {"rib_spacing": ...} and `unit`) or off.
    - add_rib: a rib `at` a place (with `unit`: a length from the root in the file's system, or % of the half span).
    - remove_rib: rib number `rib`, counted from the root (the root's is 1).
    - move_rib: rib `rib` to `at`, or by a signed `by`, with `unit` as for add_rib.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    action: Literal["set", "scale", "add", "feature", "add_rib", "remove_rib", "move_rib"]
    size: str | None = Field(default=None, max_length=40)
    value: float | Text | None = None
    unit: str | None = Field(default=None, max_length=20)
    factor: float | Text | None = None
    feature: Literal["ribs"] | None = None
    on: bool | None = None
    sizes: dict[Annotated[str, Field(max_length=40)], float | Text] | None = Field(default=None, max_length=4)
    rib: int | None = Field(default=None, ge=1, le=MOST_RIBS + 1)
    at: float | Text | None = None
    by: float | Text | None = None


@dataclass
class WingShapeChanged:
    """What typed shape changes make of a wing file: the file after, one line per change, notes on what they leave alone, and the changes
    refused with the reason. A refused change leaves the wing as it was: every change, or none."""

    wing: dict[str, Any]
    done: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    refused: list[dict[str, Any]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.refused


# ----------------------------------------------------------------------------------------------------- numbers and units

def _table(data: Any, key: str) -> dict:
    """A table of the wing file, or an empty one where it is missing or not a table: the engine's reading of the file says what is wrong."""
    found = data.get(key) if isinstance(data, dict) else None
    return found if isinstance(found, dict) else {}


def _decimal(value: Any) -> Decimal | None:
    """A finite number as a decimal, from a number (by its shortest repr, so 0.1 is 0.1) or text; None otherwise, and for a number of more
    than MOST_DIGITS places either side of the point, which no size of a wing has."""
    if value is None or isinstance(value, bool):
        return None
    text = repr(value) if isinstance(value, float) else str(value).strip().replace("−", "-")
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    if not number.is_finite() or (number != 0 and not -MOST_DIGITS <= number.adjusted() <= MOST_DIGITS):
        return None
    return number


def _kept(number: Decimal) -> Decimal:
    """A worked value kept to DIGITS significant figures."""
    return Decimal(f"{number:.{DIGITS}g}")


def written(number: Decimal) -> str:
    """A decimal as the page writes it: no exponent, no trailing zeros ("2.4", "0.294444444444", "300")."""
    text = f"{number:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _number(number: Decimal) -> float | int:
    """A decimal as the wing file holds a number."""
    return int(number) if number == number.to_integral_value() and abs(number) < 10**15 else float(number)


def _unit_name(unit: Any) -> str | None:
    if unit is None:
        return None
    text = str(unit).strip()
    if not text:
        return None
    return UNIT_WORDS.get(text.lower(), text)


def length_unit(data: dict) -> str:
    return "in" if data.get("units") == "US" else "m"


def _in_length(number: Decimal, unit: Any, data: dict) -> Decimal | str:
    """A length in the wing file's own length unit, from a unit of the file's system (an exact power of ten, or 12 inches to the foot);
    another system's unit is refused."""
    name = _unit_name(unit)
    system = "US" if data.get("units") == "US" else "SI"
    if name is None:
        return number
    if name in LENGTHS[system]:
        return number * LENGTHS[system][name]
    other = "SI" if system == "US" else "US"
    if name in LENGTHS[other]:
        return f"{unit} belongs to the other unit system, and this wing is stated in {length_unit(data)}: give it in {length_unit(data)}"
    return f"{unit} is not a length unit of this wing, which is stated in {length_unit(data)}"


# ----------------------------------------------------------------------------------------------------- reading the shape

def wing_digest(data: dict) -> str:
    """The SHA-256 of a wing file as sent, so a change worked out on one wing is never applied to another."""
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def _value(data: dict, size: Size) -> Any:
    if size.key == "span":
        half = _decimal(_table(data, "geometry").get("half_span"))
        return None if half is None else _number(2 * half)
    table, key = size.path
    return _table(data, table).get(key)


def _offered(data: dict) -> list[Size]:
    """The sizes this wing has: the spar caps' widths only with caps, the rib spacing only with ribs placed by one."""
    geometry = _table(data, "geometry")
    found = []
    for size in SIZES:
        if size.path and size.path[0] == "spar_caps" and not isinstance(data.get("spar_caps"), dict):
            continue
        if size.key == "rib_spacing" and "rib_spacing" not in geometry:
            continue
        found.append(size)
    return found


def _unit_words(size: Size, data: dict) -> str:
    return {"length": length_unit(data), "chord": "share of the chord", "name": ""}[size.kind]


def _label(size: Size, data: dict) -> str:
    unit = _unit_words(size, data)
    return f"{size.label} ({unit})" if unit else size.label


def _rule(size: Size) -> str:
    return {"length": "above 0", "chord": "between 0 and 1, the front ahead of the rear", "name": "a NACA four-digit name, such as naca-2412"}[size.kind]


def _airfoil_name(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return str(value.get("name") or "a table of points")
    return None


def rib_fractions(data: dict) -> list[Decimal] | str | None:
    """The ribs as fractions of the half span, root 0 to tip 1, as decimals: the list as written, or the even ribs a spacing places
    (`even_rib_stations`, kept to DIGITS figures); None without ribs, or the reason they cannot be read."""
    geometry = _table(data, "geometry")
    if "ribs" in geometry:
        ribs = geometry["ribs"]
        if not isinstance(ribs, list):
            return "the ribs are not a list"
        fractions = [_decimal(f) for f in ribs]
        return "a rib's place is not a number" if any(f is None for f in fractions) else fractions
    if "rib_spacing" in geometry:
        half, spacing = _decimal(geometry.get("half_span")), _decimal(geometry.get("rib_spacing"))
        if half is None or spacing is None or half <= 0 or spacing <= 0:
            return "the rib spacing or the half span is not a length above 0"
        try:
            stations = even_rib_stations(float(half), float(spacing))
        except ValueError as exc:
            return str(exc)
        return [Decimal(0)] + [_kept(Decimal(repr(s)) / half) for s in stations[1:-1]] + [Decimal(1)]
    return None


def _ribs_read(data: dict) -> dict[str, Any] | None:
    geometry = _table(data, "geometry")
    fractions = rib_fractions(data)
    if fractions is None:
        return None
    half = _decimal(geometry.get("half_span"))
    unit = length_unit(data)
    reading: dict[str, Any] = {"by": "spacing" if "rib_spacing" in geometry else "list", "layup": "rib" in data}
    if "rib_spacing" in geometry:
        reading["spacing"] = geometry["rib_spacing"]
    if isinstance(fractions, str):
        return reading | {"unreadable": fractions}
    reading["ribs"] = [{"rib": n, "fraction": _number(f), "at": None if half is None else _number(_kept(f * half)),
                        "where": "root" if n == 1 else "tip" if n == len(fractions) else None} for n, f in enumerate(fractions, start=1)]
    reading["unit"] = unit
    return reading


def _zones(data: dict) -> list[dict[str, Any]]:
    """Every zone of the skin, the spar webs and the spar caps: a stretch of the half span (fractions, and lengths from the root) with a
    half stack of its own, which FEA fills (ADR-0125)."""
    half = _decimal(_table(data, "geometry").get("half_span"))
    found = []
    for part in ("skin", "spar", "spar_caps"):
        for zone in _table(data, part).get("zones") or []:
            if not isinstance(zone, dict):
                continue
            start, end = _decimal(zone.get("start")), _decimal(zone.get("end"))
            found.append({"part": part, "title": PART_NAMES[part], "start": zone.get("start"), "end": zone.get("end"),
                          "from": None if half is None or start is None else _number(_kept(start * half)),
                          "to": None if half is None or end is None else _number(_kept(end * half)),
                          "half_stack": zone.get("half_stack")})
    return found


def wing_shape_map(data: dict) -> dict[str, Any]:
    """The shape of a wing as CAD reads it, in its file's units. Values are the file's as written; a derived one (the span, a spar's place
    from the leading edge, a rib's from the root) is worked here in decimals from them. Nothing is judged."""
    geometry = _table(data, "geometry")
    chord = _decimal(geometry.get("chord"))
    unit = length_unit(data)
    sizes = []
    for size in _offered(data):
        value = _value(data, size)
        entry: dict[str, Any] = {"key": size.key, "label": _label(size, data), "names": list(size.names), "unit": _unit_words(size, data),
                                 "rule": _rule(size), "value": _airfoil_name(value) if size.kind == "name" else value}
        if size.key == "span":
            entry["derived"] = "twice the half span: a change of it changes the half span"
        if size.kind == "chord":
            fraction = _decimal(value)
            entry["from_leading_edge"] = None if fraction is None or chord is None else _number(_kept(fraction * chord))
        sizes.append(entry)
    caps = data.get("spar_caps")
    reading = {
        "template": "wing", "title": data.get("title"), "units": {"system": data.get("units"), "length": unit},
        "sizes": sizes,
        "ribs": _ribs_read(data),
        "spar_caps": None if not isinstance(caps, dict) else {"front_width": caps.get("front_width"), "rear_width": caps.get("rear_width"),
                                                              "half_stack": caps.get("half_stack")},
        "features": [{"id": "ribs", "title": "Ribs", "on": "rib_spacing" in geometry or "ribs" in geometry, "needs": ["rib_spacing"],
                      "fixed": None},
                     {"id": "spar_caps", "title": "Spar caps", "on": isinstance(caps, dict), "needs": ["front_cap_width", "rear_cap_width"],
                      "fixed": "spar caps are added or taken away on the Layup step, with their plies; CAD changes their widths"}],
        "zones": _zones(data),
        "notes": [
            "Spar positions are shares of the chord: a change of chord moves the spars with it. Spar cap widths are lengths.",
            "Ribs and zones are placed by shares of the half span: a change of span moves them with it, and ribs placed by a spacing stay "
            "that far apart.",
            "Thicknesses are not sizes here: they come from the plies, set in FEA.",
            "The aileron's stations and the gust's wing area are stated with the loads: a change of span or chord leaves them as they are.",
        ],
        "digest": wing_digest(data),
    }
    return reading


# ----------------------------------------------------------------------------------------------------- changing the shape

def change_wing_shape(data: dict, changes: list[dict[str, Any] | WingShapeChange]) -> WingShapeChanged:
    """The wing file after the shape changes, made in order on a copy, every one or none (see WingShapeChange for each action). Only the
    sizes' own rules are checked here (a length above 0, a share of the chord between 0 and 1, ribs inside the span and in order); the
    rules between them (the spars' order, the caps' fit, the airfoil's height at a spar) are the engine's when it reads the file."""
    out = WingShapeChanged(wing=data)
    if not isinstance(changes, list) or not changes:
        out.refused.append({"change": 0, "reason": "no change was given"})
        return out
    if len(changes) > MAX_SHAPE_CHANGES:
        out.refused.append({"change": 0, "reason": f"at most {MAX_SHAPE_CHANGES} changes at a time; {len(changes)} were given"})
        return out
    if not isinstance(data.get("geometry"), dict):
        out.refused.append({"change": 0, "reason": "the wing file has no [geometry] table, so its shape cannot be changed"})
        return out
    wing = copy.deepcopy(data)
    done: list[str] = []
    notes: list[str] = []
    for index, raw in enumerate(changes, start=1):
        try:
            change = raw if isinstance(raw, WingShapeChange) else WingShapeChange.model_validate(raw)
        except ValueError as exc:
            out.refused.append({"change": index, "reason": f"not a shape change: {str(exc).splitlines()[0]}"})
            continue
        made = _change(wing, change)
        if isinstance(made, str):
            out.refused.append({"change": index, "reason": made})
            continue
        line, said = made
        done.append(line)
        notes += [n for n in said if n not in notes]
    if out.refused:
        return out
    if wing == data:
        out.refused.append({"change": 0, "reason": "these changes leave the shape as it is"})
        return out
    return WingShapeChanged(wing=wing, done=done, notes=notes)


def _change(wing: dict, change: WingShapeChange) -> tuple[str, list[str]] | str:
    """One change made on `wing` in place: its line and notes, or the reason it is refused (and `wing` is left as it was)."""
    if change.action == "feature":
        return _ribs_feature(wing, change)
    if change.action in ("add_rib", "remove_rib", "move_rib"):
        return _rib_change(wing, change)
    offered = {s.key: s for s in _offered(wing)}
    size = offered.get(change.size or "")
    if size is None:
        if change.size in ("front_cap_width", "rear_cap_width"):
            return "the wing has no spar caps: they are added on the Layup step, with their plies"
        if change.size == "rib_spacing":
            geometry = _table(wing, "geometry")
            if "ribs" in geometry and change.action == "set":
                return _set_spacing_over_list(wing, change)
            return ("the ribs are placed one by one, not by a spacing: set a rib spacing to place them evenly, or add, move or remove a rib"
                    if "ribs" in geometry else "the wing has no ribs: turn them on with a rib spacing first")
        return f"{change.size or 'no size'} is not a size of this wing; its sizes are {', '.join(offered)}"
    if size.kind == "name":
        return _set_airfoil(wing, change)
    return _size_change(wing, change, size)


def _size_change(wing: dict, change: WingShapeChange, size: Size) -> tuple[str, list[str]] | str:
    geometry = wing["geometry"]
    unit = length_unit(wing)
    label = _label(size, wing)
    start = _decimal(_value(wing, size))
    if start is None:
        return f"{label} is not a number in the wing file: set it there first"
    chord = _decimal(geometry.get("chord"))
    if change.action == "scale":
        factor = _decimal(change.factor)
        if factor is None or factor <= 0 or factor == 1:
            return "a scale is a factor above 0 other than 1: 1.2 is 20 % larger, 0.5 half"
        new = _kept(start * factor)
        note = f"{written(start)} × {written(factor)}"
    else:
        amount = _decimal(change.value)
        given = "no value" if change.value is None else str(change.value) if amount is None else written(amount)
        if amount is None or (change.action == "add" and amount == 0):
            return (f"{given} is not a number" if change.action == "set" else
                    f"{given} is not an amount to add: a number other than 0, negative to take away")
        name = _unit_name(change.unit)
        size_of = abs(amount)  # the amount's size as written, for the line: its sign is the line's + or −
        if size.kind == "chord":  # a share of the chord, in % of it, or a length from the leading edge
            if name in PERCENT:
                amount, how = amount / 100, f"{written(size_of)} % of the chord"
            elif name is None:
                how = None
            else:
                length = _in_length(amount, change.unit, wing)
                if isinstance(length, str):
                    return length
                if chord is None or chord <= 0:
                    return "the chord is not a length above 0, so a length cannot be turned into a share of it"
                how = f"{written(abs(length))} {unit} ÷ chord {written(chord)} {unit}"
                amount = length / chord
        else:
            if name in PERCENT:
                return f"{label} is a length: give it in {unit}, or scale it by a factor (20 % longer is 1.2)"
            converted = _in_length(amount, change.unit, wing)
            if isinstance(converted, str):
                return converted
            how = None if name is None or name == unit else f"{written(size_of)} {name}"
            amount = converted
        if change.action == "set":
            new = _kept(amount)
            note = how
        else:
            new = _kept(start + amount)
            note = f"{written(start)} {'+' if amount > 0 else '−'} {how or written(abs(_kept(amount)))}"
    if size.kind == "length" and new <= 0:
        return f"{label} must be above 0; it would be {written(new)}"
    if size.kind == "chord" and not 0 < new < 1:
        return (f"{label} is a share of the chord, between 0 and 1 (0.3 is 30 %), or a length from the leading edge with its unit; "
                f"it would be {written(new)}")
    if new == start:
        return f"{label} is {written(start)} already"
    notes: list[str] = []
    if size.key == "span":
        half = _kept(new / 2)
        geometry["half_span"] = _number(half)
        line = f"{label}: {written(start)} → {written(new)}" + (f" ({note})" if note else "") + f", so the half span is {written(half)} {unit}"
    else:
        table, key = size.path
        wing[table][key] = _number(new)
        line = f"{label}: {written(start)} → {written(new)}" + (f" ({note})" if note else "")
    if size.key in ("half_span", "span"):
        notes += _span_notes(wing)
    if size.key == "chord":
        notes.append("The spars keep their shares of the chord, so they move with it; the spar caps keep their widths.")
        notes += _loads_note(wing)
    return line, notes


def _span_notes(wing: dict) -> list[str]:
    geometry = _table(wing, "geometry")
    notes = []
    if "ribs" in geometry:
        notes.append("The ribs keep their shares of the half span, so they move with it.")
    elif "rib_spacing" in geometry:
        notes.append(f"The ribs stay {written(_decimal(geometry['rib_spacing']) or Decimal(0))} {length_unit(wing)} apart, from the root.")
    if _zones(wing):
        notes.append("The zones keep their shares of the half span, so they move with it.")
    return notes + _loads_note(wing)


def _loads_note(wing: dict) -> list[str]:
    envelope = _table(wing, "envelope")
    stated = [words for words, there in (("the aileron's stations", "aileron" in envelope),
                                         ("the gust's wing area", "wing_area" in _table(envelope, "gust"))) if there]
    return [f"{' and '.join(stated).capitalize()} are stated with the loads and stay as they are."] if stated else []


def _set_airfoil(wing: dict, change: WingShapeChange) -> tuple[str, list[str]] | str:
    if change.action != "set":
        return "the airfoil is changed by its name: set it to a NACA four-digit airfoil such as naca-4412"
    match = NACA.fullmatch(str(change.value or "").strip().lower())
    if match is None:
        return f"{change.value!r} is not a NACA four-digit airfoil: name one such as naca-2412 (camber, its place, thickness in % of the chord)"
    geometry = wing["geometry"]
    before = _airfoil_name(geometry.get("airfoil"))
    name = f"naca-{match.group(1)}"
    now = NACA.fullmatch(geometry["airfoil"].strip().lower()) if isinstance(geometry.get("airfoil"), str) else None
    if now is not None and now.group(1) == match.group(1):
        return f"the airfoil is {before} already"
    geometry["airfoil"] = name
    return f"Airfoil: {before} → {name}", []


# ----------------------------------------------------------------------------------------------------- ribs

def _place(wing: dict, at: Any, unit: Any, what: str) -> Decimal | str:
    """A place along the half span as a fraction of it, from a length from the root (the file's unit, or one of its system's) or a
    percentage of the half span."""
    number = _decimal(at)
    if number is None:
        return f"{what} needs a place: a length from the root, or a percentage of the half span"
    half = _decimal(_table(wing, "geometry").get("half_span"))
    if half is None or half <= 0:
        return "the half span is not a length above 0"
    if _unit_name(unit) in PERCENT:
        return number / 100
    length = _in_length(number, unit, wing)
    return length if isinstance(length, str) else length / half


def _where(f: Decimal, wing: dict) -> str:
    half = _decimal(wing["geometry"]["half_span"])
    return f"{written(_kept(f * half))} {length_unit(wing)} ({written(_kept(f * 100))} % of the half span)"


def _listed(wing: dict) -> tuple[list[Decimal], str | None] | str:
    """The ribs as a list of fractions, a spacing turned into the list it places (and the line that says so); refused without ribs."""
    fractions = rib_fractions(wing)
    if fractions is None:
        return "the wing has no ribs: turn them on with a rib spacing first"
    if isinstance(fractions, str):
        return f"the ribs cannot be read: {fractions}"
    geometry = wing["geometry"]
    if "rib_spacing" not in geometry:
        return list(fractions), None
    spacing = geometry["rib_spacing"]
    return list(fractions), f"the ribs every {written(_decimal(spacing))} {length_unit(wing)} are now listed one by one"


def _write_ribs(wing: dict, fractions: list[Decimal]) -> None:
    geometry = wing["geometry"]
    geometry.pop("rib_spacing", None)
    geometry["ribs"] = [_number(f) for f in fractions]


def _rib_change(wing: dict, change: WingShapeChange) -> tuple[str, list[str]] | str:
    listed = _listed(wing)
    if isinstance(listed, str):
        return listed
    fractions, converted = listed
    tolerance = Decimal(repr(RIB_TOLERANCE))
    count = len(fractions)
    if change.action == "add_rib":
        f = _place(wing, change.at, change.unit, "a rib")
        if isinstance(f, str):
            return f
        f = _kept(f)
        if not tolerance < f < 1 - tolerance:
            return f"a rib is added between the root and the tip, which have theirs; {written(f)} of the half span is not between them"
        if any(abs(f - g) <= tolerance for g in fractions):
            n = next(k for k, g in enumerate(fractions, start=1) if abs(f - g) <= tolerance)
            return f"rib {n} stands there already"
        if count >= MOST_RIBS + 1:
            return f"a wing takes at most {MOST_RIBS:,} rib bays"
        fractions = sorted([*fractions, f])
        n = fractions.index(f) + 1
        line = f"Rib added at {_where(f, wing)}: it is rib {n} of {count + 1} from the root"
    else:
        n = change.rib
        if n is None:
            return f"name the rib by its number from the root, 1 to {count}"
        if not 1 <= n <= count:
            return f"the wing has {count} ribs, numbered 1 (the root) to {count} (the tip)"
        if n in (1, count):
            return (f"rib {n} is the {'root' if n == 1 else 'tip'}'s: a wing with ribs has one at the root and one at the tip. "
                    "Turn the ribs off for none")
        if change.action == "remove_rib":
            was = fractions.pop(n - 1)
            line = f"Rib {n} at {_where(was, wing)} removed: {count - 1} ribs"
        else:
            if (change.at is None) == (change.by is None):
                return "a rib is moved to a place (at) or by an amount (by), one of them"
            if change.at is not None:
                f = _place(wing, change.at, change.unit, "moving a rib")
            else:
                amount = _place(wing, change.by, change.unit, "moving a rib")
                f = amount if isinstance(amount, str) else fractions[n - 1] + amount
            if isinstance(f, str):
                return f
            f = _kept(f)
            inner, outer = fractions[n - 2], fractions[n]
            if not inner + tolerance < f < outer - tolerance:
                return (f"rib {n} stays between rib {n - 1} at {_where(inner, wing)} and rib {n + 1} at {_where(outer, wing)}; "
                        f"{_where(f, wing)} is not between them. Remove it and add one there instead")
            was = fractions[n - 1]
            if f == was:
                return f"rib {n} is at {_where(was, wing)} already"
            fractions[n - 1] = f
            line = f"Rib {n} moved from {_where(was, wing)} to {_where(f, wing)}"
    _write_ribs(wing, fractions)
    return line + (f"; {converted}" if converted else ""), []


def _set_spacing_over_list(wing: dict, change: WingShapeChange) -> tuple[str, list[str]] | str:
    """A rib spacing set on a wing whose ribs are listed one by one: the even ribs it places replace the list."""
    spacing = _spacing(wing, change.value, change.unit)
    if isinstance(spacing, str):
        return spacing
    geometry = wing["geometry"]
    count = len(geometry["ribs"])
    del geometry["ribs"]
    geometry["rib_spacing"] = _number(spacing)
    return f"Ribs: {count} listed one by one → every {written(spacing)} {length_unit(wing)} from the root, and at the tip", []


def _spacing(wing: dict, value: Any, unit: Any) -> Decimal | str:
    number = _decimal(value)
    if number is None:
        return "a rib spacing is a length: give its value"
    length = _in_length(number, unit, wing)
    if isinstance(length, str):
        return length
    length = _kept(length)
    if length <= 0:
        return f"Rib spacing ({length_unit(wing)}) must be above 0; it would be {written(length)}"
    return length


def _ribs_feature(wing: dict, change: WingShapeChange) -> tuple[str, list[str]] | str:
    if change.feature not in FEATURES:
        return f"{change.feature or 'no feature'} is not a feature of a wing's shape here; it has ribs (spar caps are added on the Layup step)"
    if not isinstance(change.on, bool):
        return "a feature is turned on (true) or off (false)"
    geometry = wing["geometry"]
    has = "rib_spacing" in geometry or "ribs" in geometry
    if change.on == has:
        return ("the ribs are there already: change their spacing, or add, move or remove a rib" if has else "the wing has no ribs already")
    if not change.on:
        fractions = rib_fractions(wing)
        count = f"the {len(fractions)} ribs are" if isinstance(fractions, list) else "the ribs are"
        geometry.pop("rib_spacing", None)
        geometry.pop("ribs", None)
        layup = wing.pop("rib", None)
        stack = "" if not isinstance(layup, dict) else f"; their layup, {_stack_words(layup.get('half_stack'))}, goes with them"
        return f"Ribs off: {count} taken away{stack}", []
    given = change.sizes or {}
    unknown = [k for k in given if k != "rib_spacing"]
    if unknown or "rib_spacing" not in given:
        return "turning the ribs on needs rib_spacing, with a value; none is chosen for you" + (
            f" ({', '.join(unknown)} is not a size of the ribs)" if unknown else "")
    spacing = _spacing(wing, given["rib_spacing"], change.unit)
    if isinstance(spacing, str):
        return spacing
    geometry["rib_spacing"] = _number(spacing)
    notes = [] if "rib" in wing else ["The ribs have no layup yet: FEA sets it before the finite element check."]
    return f"Ribs on, every {written(spacing)} {length_unit(wing)} from the root, and at the tip", notes


def _stack_words(half: Any) -> str:
    if not isinstance(half, list):
        return "its plies"
    return "[" + "/".join(f"{a:g}" if isinstance(a, (int, float)) else str(a) for a in half) + "]s"
