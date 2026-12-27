"""A laminate stated value by value, as an engineer's sentence gives it (ADR-0247): the table of `plies.py` a description leaves, what it stated in
words, and one input worked at several values. Nothing here computes a result: `plies_report` does.

    describe_plies(None, [{"path": "laminate.layup", "value": "[0/90]s", "unit": None}, {"path": "applied.force", "value": 12, "unit": "kN"}, ...])

A path is a table and a key of `plies.py`. What a new value stands in place of goes: a load of one way (a total force, loads per unit width, stresses,
strains) for one of another, a total thickness for a ply's, a temperature change for the cure's and the one in use, a library ply for the typed one.
Another ply, by its name or by both its moduli, takes the strengths, the strains at failure, the expansions and the other constants of the old one off,
and a layup of more or fewer plies keeps the ply's thickness, not the laminate's. A direction is the
sign of the loads stated with it. What is not stated is kept.
"""

import copy

from .joint import FORCE_UNITS, STRAIN_UNITS, MissingValues, _degrees, _layup, _name, _number, _tidy
from .plies import ALONG, DIRECTION_WORDS, DIRECTIONS, LAMINATE_KEYS, PLIES_CRITERIA, PLY_ELASTIC, PLY_EXPANSION, PLY_STRENGTHS, RESULTANTS, SECTIONS, STRAIN_LIMITS, STRAINS, STRESSES, STRIP_KEYS, WAYS, force_unit, plies_left, plies_report
from .units import UNIT_SYSTEMS, to_si, units_of

COMPARED = 12
STRAIN_WRITTEN = {**STRAIN_UNITS, "microstrain": 1e-6}
_TABLES = {
    "laminate": {**{key: kind for key, kind in LAMINATE_KEYS.items() if key != "dataset"}, "layup": "layup", "nu12": "ratio"},
    "strip": STRIP_KEYS,
    "applied": {"force": "force", **RESULTANTS, **STRESSES, **STRAINS, "section": SECTIONS, "direction": tuple(DIRECTIONS)},
    "temperature": {"cure": "temperature", "service": "temperature", "change": "delta_T"},
    "check": {"criterion": PLIES_CRITERIA, "f12_star": "ratio", "factor": "ratio"},
}
_AXIS = {"tension": "x", "compression": "x", "tension_across": "y", "compression_across": "y", "shear": "xy"}  # what a direction is about
_TYPED = {*PLY_ELASTIC, *PLY_STRENGTHS, *STRAIN_LIMITS, *PLY_EXPANSION}
_TITLES = {"laminate": "the laminate", "strip": "the strip", "applied": "the load", "temperature": "the temperature", "check": "the check"}
_LABELS = {"ply_thickness": "ply thickness", "E1": "E1", "E2": "E2", "G12": "G12", "nu12": "Poisson's ratio", "F1t": "strength along the fibres in tension", "F1c": "strength along the fibres in compression",
           "F2t": "strength across the fibres in tension", "F2c": "strength across the fibres in compression", "F6": "shear strength", "eps1t": "strain at failure along the fibres in tension",
           "eps1c": "strain at failure along the fibres in compression", "eps2t": "strain at failure across the fibres in tension", "eps2c": "strain at failure across the fibres in compression",
           "gamma12": "shear strain at failure", "alpha1": "expansion along the fibres", "alpha2": "expansion across the fibres", "library": "library material", "hole": "hole",
           "length": "length", "force": "force", "sx": "stress along x", "sy": "stress along y", "sxy": "shear stress", "ex": "strain along x", "ey": "strain along y", "gxy": "shear strain", "f12_star": "F12*",
           "factor": "factor of safety", "change": "change", "cure": "cure", "service": "in use"}
_WORDS = {"net": "taken over the width left beside the hole", "gross": "over the whole width", **DIRECTION_WORDS, "max_stress": "maximum stress", "max_strain": "maximum strain", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu"}
_A_PLY = frozenset("the a an our this ply plies layer layers lamina laminate laminates tape prepreg unidirectional ud material".split())  # words of a name that say no material


def plies_path(path: object) -> tuple[str, str] | None:
    """A path a description states, read as its table and key ("units" is its own); None for any other."""
    if path == "units":
        return "units", "units"
    table, dot, key = path.partition(".") if isinstance(path, str) else ("", "", "")
    return (table, key) if dot and key in _TABLES.get(table, {}) else None


def plies_kind(path: object) -> object:
    """What a path's value is: a quantity of units.py, "force", "strain", "ratio", "layup", "temperature", a tuple of its words, or None for a name."""
    table, key = plies_path(path)
    return tuple(UNIT_SYSTEMS) if table == "units" else _TABLES[table][key]


def _in_units(data: dict, units: str) -> dict:
    """The table in another unit system, stating the same laminate."""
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
            elif kind == "force":
                row[key] = _tidy(value * force_unit(data["units"])[0] / force_unit(units)[0])
            elif isinstance(kind, str) and kind in old:
                row[key] = _tidy(value * old[kind][0] / new[kind][0])
    return out


def _value(path: str, entry: dict, units: str) -> object:
    """An entry's value as the table holds it: converted from the unit it was written in (None: the table's own)."""
    system, kind, value, unit = UNIT_SYSTEMS[units], plies_kind(path), entry["value"], entry.get("unit")
    name, key = plies_path(path)
    where = f"{_TITLES[name].capitalize()}'s {_LABELS.get(key, key.replace('_', ' '))}"
    if kind in (None, "layup", "ratio") or isinstance(kind, tuple):
        if unit is not None:
            raise ValueError(f"{where} is written with no unit")
        if kind is None:
            return _name(value, where)
        if kind == "layup":
            _layup(value, where)
            return value
        if kind == "ratio":
            return _number(value, where, positive=key == "factor")
        if value not in kind:
            raise ValueError(f"{where} is one of {', '.join(kind)}, got {value!r}")
        return value
    number = _number(value, where, positive=name in ("laminate", "strip") and kind != "alpha" and not (key == "hole" and value == 0))  # a hole of 0 takes it off
    if kind == "strain":
        if unit not in (None, *STRAIN_WRITTEN):
            raise ValueError(f"{where} is a strain, with no unit, in % or in microstrain, not in {unit!r}")
        return _tidy(number * (1.0 if unit is None else STRAIN_WRITTEN[unit]))
    if kind == "force":
        if unit not in FORCE_UNITS:
            raise ValueError(f"{where} is stated with its unit: {', '.join(FORCE_UNITS)}")
        return _tidy(number * FORCE_UNITS[unit] / force_unit(units)[0])
    if unit is None:
        return number
    allowed = units_of("delta_T" if kind == "temperature" else kind)
    if unit not in allowed:
        raise ValueError(f"{where} is in {unit!r}, which is not one of its units: {', '.join(allowed)}")
    if kind == "temperature":
        return _tidy(_degrees(number, unit, units))
    return _tidy(to_si(number, unit, kind) / system[kind][0])


def describe_plies(data: dict | None, entries: list[dict], whole: bool = False) -> dict:
    """The laminate a description gives, as a new table: each entry a path (`plies_path`), a value and the unit it was written in. `whole` starts
    from none, keeping only the units; otherwise what is not stated is kept. A load of 0 takes that load off; a strain of 0 holds the laminate and stays."""
    stated: dict[tuple[str, str], dict] = {}
    for entry in entries:
        path = plies_path(entry.get("path"))
        if path is None:
            raise ValueError(f"{entry.get('path')!r} is not a value of a laminate")
        if path in stated and (entry["value"], entry.get("unit")) != (stated[path]["value"], stated[path].get("unit")):
            raise ValueError(f"{entry['path']} is stated twice, as {stated[path]['value']} and as {entry['value']}")
        stated[path] = entry
    units = stated.pop(("units", "units"), {}).get("value") or (data or {}).get("units")
    if units not in UNIT_SYSTEMS:
        raise ValueError(f"The units are one of {', '.join(UNIT_SYSTEMS)}, got {units!r}")
    table = {"units": units} if whole or not data else _in_units(data, units)
    given: dict[str, dict] = {}
    for (name, key), entry in stated.items():
        given.setdefault(name, {})[key] = _value(entry["path"], entry, units)
    _laminate(table, given.pop("laminate", {}))
    _load(table, given.pop("applied", {}))
    warmth = given.get("temperature", {})
    if "change" in warmth and len(warmth) > 1:
        raise ValueError("The temperature is stated as a change, or as the cure's and the one in use")
    if "change" in warmth:
        table.pop("temperature", None)
    elif warmth:
        (table.get("temperature") or {}).pop("change", None)
    if "hole" in given.get("strip", {}) and given["strip"]["hole"] == 0:
        given["strip"].pop("hole")
        (table.get("strip") or {}).pop("hole", None)
    for name, row in given.items():
        table[name] = (table.get(name) or {}) | row
    return {name: row for name, row in table.items() if row not in ({}, [])}


def _made_of(name: object) -> str:
    """A name without the words that only say it is a ply: "e-glass" of "the E-glass plies"."""
    return " ".join(word for word in str(name or "").lower().split() if word not in _A_PLY)


def _another_ply(held: dict, row: dict) -> bool:
    """Whether what is stated of the ply makes it another material than the one held: another name, or both its moduli anew. One modulus alone is a change
    of that value, and a modulus where none was held completes the ply."""
    if not (_TYPED | {"library"}) & set(held):
        return False
    if _made_of(row.get("name")) and _made_of(row["name"]) != _made_of(held.get("name") or held.get("library")):
        return True
    both = {"E1", "E2"}
    return both <= set(row) and (both <= set(held) or any(key in held and held[key] != row[key] for key in both))


def _laminate(table: dict, row: dict) -> None:
    held = table.get("laminate") or {}
    if "library" in row:
        held = {key: value for key, value in held.items() if key not in {*_TYPED, "dataset"}}
        row = {key: value for key, value in row.items() if key not in _TYPED}
    elif _another_ply(held, row):  # nothing measured on the ply there was is another's: what is not stated with the new one is asked for
        held = {key: value for key, value in held.items() if key not in {*_TYPED, "library", "dataset", "name"}}
    elif _TYPED & set(row) and "library" in held:
        held = {key: value for key, value in held.items() if key not in ("library", "dataset")}
    if "ply_thickness" in row and "thickness" not in row or "layup" in row and "thickness" not in row and "ply_thickness" in held:
        held = {key: value for key, value in held.items() if key != "thickness"}
    elif "layup" in row and "thickness" not in row and {"layup", "thickness"} <= set(held) and (plies := len(_layup(held["layup"], "The layup"))) != len(_layup(row["layup"], "The layup")):
        held = {key: value for key, value in held.items() if key != "thickness"} | {"ply_thickness": _tidy(held["thickness"] / plies)}  # more or fewer of the same plies
    if "thickness" in row and "ply_thickness" not in row:
        held = {key: value for key, value in held.items() if key != "ply_thickness"}
    if row or held:
        table["laminate"] = held | row


def _about(loads: dict, way: str) -> list[str]:
    """The loads a direction is about: those along its own axis, or for a pull or a push with none along x, those along y ("80 MPa of compression across it")."""
    acts = {key: ALONG.get(key) for key, value in loads.items() if value}
    axis = "y" if way in ("tension", "compression") and "x" not in acts.values() else _AXIS[way]
    return [key for key, along in acts.items() if along == axis]


def _turned(loads: dict, way: str) -> dict:
    """The loads with the sign of the direction said of them. One that is about none of them is refused: the load would be worked as another."""
    about = _about(loads, way)
    if not about:
        raise ValueError(f"The load is said to act {DIRECTION_WORDS[way]}, and none stated in numbers does: state its size in that direction. A total force is along x, and a load that only bends has no such direction")
    if way == "shear":
        return dict(loads)
    sign = DIRECTIONS[way][1]
    if sign > 0 and any(loads[key] < 0 for key in about):
        raise ValueError(f"The load is said to act {DIRECTION_WORDS[way]}, and its number is below zero, which is a push: state one of them")
    return loads | {key: sign * abs(loads[key]) for key in about}


def _load(table: dict, loads: dict) -> None:
    """The load a description states over the one held. A direction is about the loads of its own message and no others: a number is held with its sign, and
    only a message that names the load changes it. While nothing but pulls has been spoken of, a number above zero is a pull. Once a push or a shear has been
    (`open` is there from then on), a number stated with neither a minus nor a direction is held as open, and which way it acts is asked for; a direction said
    by itself is the answer to that, and of no load already settled. With every load taken off, the way a strength is wanted is asked for in the same way. A direction that no load can take is refused, and so is a load that would take the place of
    strains the laminate is held at: neither is dropped without a word."""
    if not loads:
        return
    held, way = dict(table.get("applied") or {}), loads.pop("direction", None)
    ways = [name for name, keys in WAYS.items() if set(keys) & set(loads)]
    if len(ways) > 1:
        raise ValueError("The load is stated one way: a total force, loads per unit width, stresses over the laminate, or strains")
    section = {key: row[key] for row in (held, loads) for key in ("section",) if key in row}
    asked, before = held.pop("direction", None), {key: value for key, value in held.items() if key not in ("section", "open")}
    now = {key: value for key, value in loads.items() if key != "section"}
    if ways and before:
        strained = set(before) <= set(STRAINS)
        if strained and ways[0] != "strain" and (len(before) > 1 or not all(before.values())) or not strained and ways[0] == "strain" and not any(now.values()):
            raise ValueError("The laminate is held at strains, and a load is stated another way: state every strain, or the laminate and its load from the start")
        if not set(before) & set(WAYS[ways[0]]) and not any(now.values()):
            raise ValueError(f"The load held is {', '.join(_LABELS.get(key, key) for key in before)}, and the one said to be nought is another: say the one held is 0 to take it off")
    kept = {key: value for key, value in before.items() if (not ways or key in WAYS[ways[0]]) and key not in now}
    still = [key for key in held.get("open") or [] if key in kept]
    direct = [key for key, value in now.items() if value and ALONG.get(key) in ("x", "y")]  # the ones that pull or push
    spoken = "open" in held or _a_push(before) or asked not in (None, "tension", "tension_across")
    if any(now.values()):
        if way:
            now = _turned(now, way)
            about = _about(now, way)
            still += [key for key in direct if key not in about and now[key] > 0 and (spoken or way not in ("tension", "tension_across"))]
        elif spoken:
            still += [key for key in direct if now[key] > 0]
        if asked and not way and not direct and not (asked == "shear" and _about(now, asked)):
            raise ValueError(f"The strength is asked {DIRECTION_WORDS[asked]}, and the load stated does not act so: state the laminate and its load from the start")
    elif way and any(kept.values()):
        if still:  # the answer to which way they act
            answer = {key: kept[key] for key in still}
            still = [key for key in still if key not in _about(answer, way)]
            kept |= _turned(answer, way)
        elif _turned(kept, way) != kept or way == "compression" and any(value > 0 for key, value in kept.items() if ALONG.get(key) == "y"):
            raise ValueError(f"A direction is said together with the size of its load: state the size of the load that acts {DIRECTION_WORDS[way]}")
    # a load of nought is none, and a strain of nought holds the laminate: it stays
    numbers = {key: value for key, value in (kept | now).items() if value or key in STRAINS}
    alone = {"direction": way or asked} if (way or asked) and not any(numbers.values()) else {}
    ever = spoken or way not in (None, "tension", "tension_across") or _a_push(numbers)
    table["applied"] = section | numbers | alone | ({"open": still} if ever else {})


def _a_push(loads: dict) -> bool:
    return any(value < 0 and ALONG.get(key) in ("x", "y") for key, value in loads.items())


def plies_words(table: dict, entries: list[dict]) -> list[str]:
    """What a description stated, in words, a part for each thing it is about, each value as it was typed."""
    parts: dict[str, list[str]] = {}
    loads = table.get("applied") or {}
    for entry in entries:
        name, key = plies_path(entry["path"])
        kind, value, unit = plies_kind(entry["path"]), entry["value"], entry.get("unit")
        if name == "units":
            parts["units"] = [f"in {table['units']}"]
            continue
        label = _LABELS.get(key, key.replace("_", " "))
        if isinstance(kind, tuple):
            said = _WORDS.get(value, str(value))
        elif isinstance(value, str):
            said = f"{label} {value}" if kind == "layup" or key == "library" else value
        else:
            if name == "applied":
                held = loads.get(key)
                value = -abs(value) if isinstance(held, (int, float)) and held < 0 else value
            own = unit or _own_unit(kind, table["units"])
            said = f"{label} {value:g}{'' if own == '%' else ' '}{own}".strip() + (", a pull or a push not said" if name == "applied" and key in (loads.get("open") or []) else "")
        parts.setdefault(_TITLES[name], []).append(said)
    laminate, told = table.get("laminate") or {}, {key for name, key in map(plies_path, (entry["path"] for entry in entries)) if name == "laminate"}
    if told & set(PLY_ELASTIC) and {*PLY_STRENGTHS, *STRAIN_LIMITS} & (set(laminate) - told):  # a modulus is changed and the ply taken as the same
        parts.setdefault(_TITLES["laminate"], []).append("the strengths as stated before")
    return [values[0] if title == "units" else f"{title}: {', '.join(values)}" for title, values in parts.items()]


def _own_unit(kind: object, units: str) -> str:
    if kind == "force":
        return force_unit(units)[1]
    kind = "delta_T" if kind == "temperature" else kind
    return UNIT_SYSTEMS[units][kind][1] if isinstance(kind, str) and kind in UNIT_SYSTEMS[units] else ""


def _peaks(plies: list[dict] | None) -> list[float | None] | None:
    """The largest stress along the fibres, across them and in shear, over every ply's two faces, each with its sign."""
    if not plies:
        return None
    states = [face["stress_12"] for ply in plies for face in ply["faces"]]
    return [None if any(state[k] is None for state in states) else max((state[k] for state in states), key=abs) for k in range(3)]


def compare_plies(data: dict, path: str, values: list, unit: str | None = None) -> dict:
    """The same laminate at several values of one input: its stiffness, its strain and stretch, the largest stress along and across the fibres, and the load its
    first ply fails at with what that load still lacks (`lacks`, as `plies_left` says it), one by one. A value the laminate cannot take is kept with the reason."""
    if not isinstance(values, list) or not 2 <= len(values) <= COMPARED:
        raise ValueError(f"2 to {COMPARED} values are compared, one input at a time")
    if plies_path(path) is None or path in ("units", "applied.section", "laminate.name", "check.f12_star"):
        raise ValueError(f"{path!r} is not an input that can be compared")
    rows = []
    for value in values:
        try:
            table = describe_plies(data, [{"path": path, "value": value, "unit": unit}])
            report = plies_report(table)
        except MissingValues:
            raise
        except ValueError as refused:
            rows.append({"value": value, "refused": str(refused)})
            continue
        strength, strain = report["strength"], report["strain"]
        rows.append({"value": value, "Ex": report["constants"]["Ex"], "strain": strain["eps"][0] if strain else None, "stretch": strain["stretch"] if strain else None, "peaks": _peaks(report["plies"]), "force": report["force"],
                     "strength": strength and {key: strength[key] for key in ("stress", "gross_stress", "force", "load", "ratio", "angle", "mode", "criterion", "holds", "at_most", "unstated")},
                     "last": report["last"] and {key: report["last"][key] for key in ("stress", "force", "at_most")}, "lacks": plies_left(table, ["strength"]), "units": report["units"], "not_checked": report["not_checked"]})
    if all("refused" in row for row in rows):
        raise ValueError(rows[0]["refused"])
    return {"path": path, "unit": unit, "rows": rows}
