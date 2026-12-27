"""A flush scarf stated value by value, as an engineer's sentence gives it (ADR-0243 amendment 1): the table of `scarf.py` a description leaves,
what it stated in words, and one input worked at several values. Nothing here computes a result: `scarf_report` does.

    describe_scarf(None, [{"path": "both.layup", "value": "[45/0/-45/90]2s", "unit": None}, {"path": "scarf.slope", "value": 20, "unit": None}, ...])

A path is a table and a key of `scarf.py`, and these: `both.<key>`, the laminate and a patch that is stated on its own; `applied.force` with
`applied.width`, a total force on a width; `scarf.find`, the scarf's length left to be found from the load, in place of the one it had.

What a new value stands in place of goes: a slope for a length, plies removed for a depth, a stress for a load, a temperature change for the cure's
and the service's, a layup for one modulus, and with it what the old material expanded by. What is not stated is kept, and so is which way a load acts.

The patch is what was removed, put back, until something is said of it. A value said of both sides stays the patch's when the laminate's alone is
changed later: the table lists such keys under `both`, and a patch that has kept some is marked `as_laminate` (`patch_row` of `scarf.py`). A value
said of the laminate alone leads the patch with it. A patch given a material or a layup of its own follows nothing, and starts from what was said of both.
A layup or a thickness said of both is the whole laminate's: a patch that holds one has it listed under `both` still, and `scarf.py` takes from it
what the cut does when the table is read, so the same facts give one answer whichever is said first.
"""

import copy

from .joint import FORCE_UNITS, JOINT_CRITERIA, MissingValues, _degrees, _factor, _layup, _name, _number, _tidy
from .scarf import (ADHESIVE_KEYS, DIRECTIONS, KEY_WORDS, PLATE_ONLY, PLY_EXPANSION, PLY_TABLE, SAFETY_KEYS, SCARF_KEYS, SIDE_KEYS, SLOPES, UNSTATED, WHOLE, Scarf, over, patch_row,
                    scarf_missing, scarf_report)
from .units import UNIT_SYSTEMS, to_si, units_of

SIDES = ("laminate", "patch")
FIND = ("length",)
COMPARED = 12
TEMPERATURES = {"cure": "temperature", "service": "temperature", "change": "delta_T"}
_TABLES = {
    "laminate": {**SIDE_KEYS, "layup": "layup", "nu12": "ratio"},
    "scarf": {**SCARF_KEYS, "slope": "ratio", "angle": "angle", "plies_removed": "count", "find": FIND},
    "damage": {"length": "length"},
    "adhesive": {**ADHESIVE_KEYS, "plastic_strain": "ratio"},
    "temperature": TEMPERATURES,
    "applied": {"load": "N", "stress": "stress", "force": "force", "width": "length", "direction": tuple(DIRECTIONS)},
    "check": {"criterion": JOINT_CRITERIA, "f12_star": "ratio"},
    "safety": SAFETY_KEYS,
}
_TABLES["patch"] = _TABLES["both"] = _TABLES["laminate"]
# the keys of a table that say one thing in different ways: stating one takes the others off
_INSTEAD = {"scarf": (tuple(SLOPES), ("depth", "plies_removed")), "applied": (("load", "stress"),)}
ANGLE_UNITS = ("deg", "degree", "degrees", "°")
_LABELS = {"slope": "slope", "angle": "angle", "length": "length", "length_per_ply": "length for each ply", "depth": "depth", "plies_removed": "plies removed", "f12_star": "F12*",
           **KEY_WORDS}
_TITLES = {"laminate": "the laminate", "patch": "the patch", "both": "the laminate and the patch", "scarf": "the scarf", "damage": "the damage", "adhesive": "the adhesive",
           "temperature": "the temperature", "applied": "the load", "check": "the plies' check", "safety": "the safety"}


def scarf_path(path: object) -> tuple[str, str] | None:
    """A path a description states, read as its table and key ("units" is its own); None for any other."""
    if path == "units":
        return "units", "units"
    table, dot, key = path.partition(".") if isinstance(path, str) else ("", "", "")
    return (table, key) if dot and key in _TABLES.get(table, {}) else None


def scarf_kind(path: object) -> object:
    """What a path's value is: a quantity of units.py, "force", "count", "ratio", "angle", "layup", "temperature", a tuple of its words, or None for a name."""
    table, key = scarf_path(path)
    return tuple(UNIT_SYSTEMS) if table == "units" else _TABLES[table][key]


def _in_units(data: dict, units: str) -> dict:
    """The table in another unit system, stating the same scarf."""
    old, new, out = UNIT_SYSTEMS[data["units"]], UNIT_SYSTEMS[units], copy.deepcopy(data)
    out["units"] = units
    if units == data["units"]:
        return out
    for name, row in out.items():
        for key in row if isinstance(row, dict) else ():
            kind, value = _TABLES[name].get(key), row[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            if kind == "temperature":
                row[key] = _tidy(_degrees(value, old["delta_T"][1], units))
            elif isinstance(kind, str) and kind in old:
                row[key] = _tidy(value * old[kind][0] / new[kind][0])
    return out


def _value(path: str, entry: dict, units: str) -> object:
    """An entry's value as the table holds it: converted from the unit it was written in (None: the table's own)."""
    system, kind, value, unit = UNIT_SYSTEMS[units], scarf_kind(path), entry["value"], entry.get("unit")
    name, key = scarf_path(path)
    where = f"{_TITLES[name].capitalize()}'s {_LABELS.get(key, key.replace('_', ' '))}"
    if kind in (None, "layup", "count", "ratio") or isinstance(kind, tuple):
        if unit is not None:
            raise ValueError(f"{where} is written with no unit")
        if kind is None:
            return _name(value, where)
        if kind == "layup":
            _layup(value, where)
            return value
        if kind == "count":
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{where} must be a whole number of 1 or more, got {value!r}")
            return value
        if kind == "ratio":
            return _factor(value) if name == "safety" else _number(value, where, positive=key == "slope")
        if value not in kind:
            raise ValueError(f"{where} is one of {', '.join(kind)}, got {value!r}")
        return value
    number = _number(value, where, positive=kind not in ("N", "force", "alpha", "delta_T", "temperature") and path != "applied.stress")
    if kind == "angle":
        if unit not in (None, *ANGLE_UNITS):
            raise ValueError(f"{where} is in degrees, not in {unit!r}")
        return number
    if kind == "force":
        if unit not in FORCE_UNITS:
            raise ValueError(f"{where} is stated with its unit: {', '.join(FORCE_UNITS)}")
        return number * FORCE_UNITS[unit]
    if unit is None:
        return number
    allowed = units_of("delta_T" if kind == "temperature" else kind)
    if unit not in allowed:
        raise ValueError(f"{where} is in {unit!r}, which is not one of its units: {', '.join(allowed)}")
    if kind == "temperature":
        return _tidy(_degrees(number, unit, units))
    return _tidy(to_si(number, unit, kind) / system[kind][0])


def describe_scarf(data: dict | None, entries: list[dict], whole: bool = False) -> dict:
    """The scarf a description gives, as a new table: each entry a path (`scarf_path`), a value and the unit it was written in. `whole` starts
    from no scarf, keeping only the units; otherwise what is not stated is kept. A load of 0 takes the load off, a factor of safety of 1 the factor."""
    stated: dict[tuple[str, str], dict] = {}
    for entry in entries:
        path = scarf_path(entry.get("path"))
        if path is None:
            raise ValueError(f"{entry.get('path')!r} is not a value of a scarf")
        if path in stated and (entry["value"], entry.get("unit")) != (stated[path]["value"], stated[path].get("unit")):
            raise ValueError(f"{entry['path']} is stated twice, as {stated[path]['value']} and as {entry['value']}")
        stated[path] = entry
    units = stated.pop(("units", "units"), {}).get("value") or (data or {}).get("units")
    if units not in UNIT_SYSTEMS:
        raise ValueError(f"The units are one of {', '.join(UNIT_SYSTEMS)}, got {units!r}")
    table = {"units": units} if whole or not data else _in_units(data, units)
    system = UNIT_SYSTEMS[units]
    given: dict[str, dict] = {}
    for (name, key), entry in stated.items():
        given.setdefault(name, {})[key] = _value(entry["path"], entry, units)
    shared = given.pop("both", {})
    _sides(table, shared, given.pop("laminate", {}), given.pop("patch", {}))
    _load(table, given.pop("applied", {}), system)
    if given.get("scarf", {}).pop("find", None):
        if set(SLOPES) & set(given["scarf"]):
            raise ValueError("The scarf's length is stated, or left to be found, not both")
        for key in SLOPES:
            (table.get("scarf") or {}).pop(key, None)
    warmth = given.get("temperature", {})
    if "change" in warmth and len(warmth) > 1:
        raise ValueError("The temperature is stated as a change, or as the cure's and the service's")
    if "change" in warmth:
        table.pop("temperature", None)
    elif warmth:
        (table.get("temperature") or {}).pop("change", None)
    for name, row in given.items():
        _put(table, name, row)
    if (table.get("safety") or {}).get("factor") == 1:
        table.pop("safety")  # none
    return {name: row for name, row in table.items() if row not in ({}, [])}


def _put(table: dict, name: str, row: dict) -> None:
    """A table's new values over the ones it holds, each taking off those that say the same thing another way."""
    held = table.setdefault(name, {})
    for ways in _INSTEAD.get(name, ()):
        said = [key for key in ways if key in row]
        if len(said) > 1:
            raise ValueError(f"{_TITLES[name].capitalize()} is stated once, by one of its {', '.join(_LABELS.get(key, key) for key in ways)}: it has {' and '.join(_LABELS.get(key, key) for key in said)}")
        for key in ways if said else ():
            held.pop(key, None)
    held |= row


def _sides(table: dict, shared: dict, laminate: dict, patch: dict) -> None:
    """The new values of the laminate and the patch, those said of both first and each side's own over them."""
    for title, row in (("both", shared), ("laminate", laminate), ("patch", patch)):
        if set(PLY_TABLE) & set(row) and set(PLATE_ONLY) & set(row):
            raise ValueError(f"{_TITLES[title].capitalize()} is stated as plies or by one modulus and strength along the load, not both")
    held, kept = table.get("laminate") or {}, table.get("patch") or {}
    said = over(held, shared)
    table["laminate"] = now = _with(over(said, laminate), shared, laminate)
    if not kept.get("as_laminate") and set(kept) - UNSTATED:  # a patch of its own, which nothing said of the laminate moves
        _own(table, _with(over(over(kept, shared), patch), shared, patch), {*table.pop("both", []), *shared} - set(patch))
        return
    of_both = {*table.pop("both", []), *shared} - ({"thickness"} & set(patch))
    whole = {key for key in WHOLE if key in of_both and key in kept and key not in shared}  # the patch's already, and still what was said of both
    both = sorted(key for key in of_both - whole if key in said)
    # what is said of both takes off what the patch had kept, and what it stands in place of
    before = over(patch_row({"laminate": held, "patch": kept}), shared)
    kept = {key: value for key, value in kept.items() if key not in shared and key in before and key != "as_laminate"}
    before = _worked(said, kept)
    left = {key: said[key] for key in both if key not in now or now[key] != said[key]}
    if "library" in left:  # a library ply goes with its record and its thickness
        left |= {key: said[key] for key in ("dataset", "ply_thickness") if key in said}
    both = [key for key in both if key not in left]
    expansion, thickness = left.pop("thermal_expansion", kept.pop("thermal_expansion", None)), left.pop("thickness", None)
    if thickness is not None:
        whole.add("thickness")
    whole |= {"layup"} & set(left)
    kept |= left
    after = _worked(now, kept)
    if expansion is not None and ("thermal_expansion" in shared or all(after.get(key) == before.get(key) for key in ("layup", "library")) and _plied(after) == _plied(before)):
        kept["thermal_expansion"] = expansion  # of a layup or a material that is still the patch's
    if thickness is not None and not _plied(after):
        kept["thickness"] = thickness
    if "thickness" in whole and _plied(after):
        kept.pop("thickness", None)  # plies have the thickness of their layup
    if set(patch) - UNSTATED:  # it is now the patch's own, from what was said of both
        _own(table, _with(over(over({key: now[key] for key in both}, kept), patch), shared, patch), of_both - set(patch))
        return
    kept = over(kept, patch)
    table |= {"patch": kept | ({"as_laminate": True} if set(kept) - UNSTATED else {}), "both": sorted({*both, *(whole & set(kept))})}


def _own(table: dict, patch: dict, of_both: set) -> None:
    """A patch of its own, with which of its layup and thickness are what was said of both: the whole laminate's, not the cut's."""
    table |= {"patch": patch, "both": [key for key in WHOLE if key in of_both and key in patch]}


def _with(side: dict, shared: dict, row: dict) -> dict:
    """A side with the thickness and the expansion said of both in this very description, which its own layup, said beside them, has taken off."""
    kept = {key: shared[key] for key in ("thickness", "thermal_expansion") if key in shared and key not in row and not (key == "thermal_expansion" and set(PLY_EXPANSION) & set(row))}
    return {**side, **{key: value for key, value in kept.items() if key not in side}}


def _worked(laminate: dict, patch: dict) -> dict:
    """The values a patch that is what was removed, but for its own, is worked with."""
    return patch_row({"laminate": laminate, "patch": patch | {"as_laminate": True}}) if set(patch) - UNSTATED else {key: value for key, value in laminate.items() if key != "name"}


def _plied(row: dict) -> bool:
    return bool(set(PLY_TABLE) & set(row))


def _load(table: dict, loads: dict, system: dict) -> None:
    """The load a description states, as the table keeps it: per unit width or a stress over the laminate, pushed below zero. A new size
    keeps the way the load acted: tension after a push is said by its word."""
    if not loads:
        return
    ways = [key for key in ("load", "stress", "force") if key in loads]
    if len(ways) > 1:
        raise ValueError("The load is stated once: per unit width, as a stress, or as a total force")
    way = loads.get("direction")
    if not ways:
        if "width" in loads:
            raise ValueError("A width is stated with the total force that acts on it")
        held = table.setdefault("applied", {})
        for key in ("load", "stress"):
            if key in held and way:
                held[key] = DIRECTIONS[way] * abs(held[key])
        held["direction"] = way
        return
    kept, key = {}, ways[0]
    value = loads[key]
    if key == "force":
        if "width" not in loads:
            raise MissingValues("The load is a total force, so the width it acts on is needed", ["the width the force acts on"])
        key, value = "load", _tidy(value / (loads["width"] * system["length"][0]) / system["N"][0])
    held = table.get("applied") or {}
    if way is None and value >= 0 and (held.get("direction") == "compression" or min(held.get("load", 0), held.get("stress", 0)) < 0):
        way = "compression"  # a repair that is pushed stays pushed until tension is said
    if value and way == "tension" and value < 0:
        raise ValueError("The load is stated below zero, which is compression, and as tension")
    if value:
        kept[key] = -abs(value) if way == "compression" else value
    if way or not value and held.get("direction"):
        kept["direction"] = way or held["direction"]
    table["applied"] = kept


def scarf_words(table: dict, entries: list[dict]) -> list[str]:
    """What a description stated, in words, a part for each thing it is about, each value in the table's units with what was typed beside it
    where that was another unit: "the scarf: slope 20 to 1"."""
    system, parts = UNIT_SYSTEMS[table["units"]], {}
    for entry in entries:
        name, key = scarf_path(entry["path"])
        kind, value, unit = scarf_kind(entry["path"]), entry["value"], entry.get("unit")
        if name == "units":
            parts["units"] = [f"in {table['units']}"]
            continue
        if name == "applied":
            held = table.get("applied") or {}
            now = next((f"{abs(held[way]):.6g} {system[scarf_kind(f'applied.{way}')][1]} in {'compression' if held[way] < 0 else 'tension'}" for way in ("load", "stress") if way in held), None)
            typed = next((e for e in entries if e["path"] in ("applied.load", "applied.stress", "applied.force")), None)
            other = typed and typed.get("unit") and typed["unit"] != (system["N"][1] if typed["path"] != "applied.stress" else system["stress"][1])
            parts["applied"] = [f"the load: {f'{typed["value"]:g} {typed["unit"]} (' if other and now else ''}{now or f'none stated, in {held.get("direction", "tension")}'}{')' if other and now else ''}"]
            continue
        if name == "safety":
            parts["safety"] = [f"a factor of safety of {table['safety']['factor']:.6g} on the load" if table.get("safety") else "no factor of safety"]
            continue
        label, own = _LABELS.get(key, key.replace("_", " ")), unit
        if key == "find":
            said = "length to be found from the load"
        elif key == "slope":
            said = f"slope {value:g} to 1"
        elif kind == "angle":
            said = f"angle {value:g} degrees"
        elif isinstance(kind, str) and (kind in system or kind == "temperature"):
            own = system["delta_T" if kind == "temperature" else kind][1]
            held = f"{_value(entry['path'], entry, table['units']):.6g} {own}"
            said = f"{label} {held if unit in (None, own) else f'{value:g} {unit} ({held})'}"
        else:
            said = f"{label} {str(value).replace('_', ' ') if kind != 'layup' else value}"
        parts.setdefault(_TITLES[name], []).append(said)
    return [values[0] if title in ("units", "applied", "safety") else f"{title}: {', '.join(values)}" for title, values in parts.items()]


def compare_scarf(data: dict, path: str, values: list, unit: str | None = None) -> dict:
    """The same scarf at several values of one input: the length it was worked at, the load it carries, what fails first, the length the load
    needs, and what was assumed and not checked, one by one. A value the scarf cannot take is kept with the reason."""
    if not isinstance(values, list) or not 2 <= len(values) <= COMPARED:
        raise ValueError(f"2 to {COMPARED} values are compared, one input at a time")
    if scarf_path(path) is None or path == "scarf.find" or scarf_path(path)[0] in ("units", "check") or path in ("applied.width", "applied.force", "applied.direction"):
        raise ValueError(f"{path!r} is not an input that can be compared")
    signs = {value > 0 for value in values if isinstance(value, (int, float)) and value} if path in ("applied.load", "applied.stress") else set()
    rows = []
    for value in values:
        entries = [{"path": path, "value": value, "unit": unit}]
        if len(signs) == 2 and isinstance(value, (int, float)) and value:  # a push beside a pull: each is read by its sign
            entries.append({"path": "applied.direction", "value": "tension" if value > 0 else "compression", "unit": None})
        try:
            report = scarf_report(Scarf(describe_scarf(data, entries)))
        except ValueError as refused:
            rows.append({"value": value, "refused": str(refused)})
            continue
        rows.append({"value": value, "direction": report["direction"], "length": report["shape"]["length"], "slope": report["shape"]["slope"], "found": report["shape"]["found"], "strength": report["strength"],
                     "bond": report["bond"], "needed": report["lengths"].get("whole"),
                     "assumptions": report["assumptions"], "not_checked": report["not_checked"], **({"safety": report["safety"]} if "safety" in report else {})})
    if all("refused" in row for row in rows):
        raise ValueError(rows[0]["refused"])
    return {"path": path, "unit": unit, "rows": rows}


def scarf_left(table: dict) -> list[str]:
    """What the table lacks, those a reading of its values finds too: `scarf_missing`, then what the scarf itself asks for."""
    missing = scarf_missing(table)
    warmth = table.get("temperature") or {}
    if len(set(warmth) & {"cure", "service"}) == 1 and "change" not in warmth:
        missing.append("the temperature it is used at" if "cure" in warmth else "the temperature the bond cured at")
    if missing:
        return missing
    try:
        Scarf(table)
    except MissingValues as exc:
        return list(exc.missing)
    return []
