"""What makes a bolted joint stronger, and a bolted joint or patch laid out by the published rules (ADR-0236 amendment 1).

`improve_bolted`: every input of a joint tried at half as much again and at one and a half times less, a row or a bolt more and fewer, one at
a time, and ranked by what it does to the load the joint fails at or to the load on its most loaded bolt (`improve.ranked`).

`size_bolted`: one input the sentence asks for (a spacing, a diameter, a thickness, how many bolts or rows), at which the joint just carries its load.

`design_bolted`: a joint whose layout is open. What is stated stays as stated; the rows, the bolts across, the spacings and the distances to
the edges are laid out at the published design rules' least distances (`bolted.rule_distances`), and every material and thickness on offer is worked with
every such layout, each a whole joint. The best is the strongest, with the fewest bolts and then the least material among those within
`NEAR` of it; or, where a load is asked of it and the strongest is not, the lightest that carries that load. A value nobody states is
never made up: a plate's strength, a modulus or a thickness left out is asked for, but a patch said to be of the skin's own material takes the skin's,
and the answer says so.
"""

from __future__ import annotations

import copy
import itertools
import math

from .bolted import _across, FORCE_UNITS, FORCES, MAX_ACROSS, MAX_ROWS, Bolted, MissingValues, as_shares, bolted_kind, bolted_left_behind, bolted_missing, bolted_report, describe_bolted, in_all, keeps, one_alone, rule_distances, spread, width_unsaid
from .improve import ranked, tried
from .units import UNIT_SYSTEMS, to_si, units_of

GOALS = ("failure", "bolts")
MOST_ROWS = 6
NEAR = 0.02  # layouts within this of the strongest are as strong as it is: the one with the fewest bolts is taken
MOST_WORKED = 4000

_NAMES = {"thickness": "thickness", "modulus": "modulus", "tension_strength": "strength in tension", "bearing_strength": "strength in bearing", "shear_strength": "strength in shear"}


def _present(data: dict) -> tuple[Bolted, dict]:
    joint = Bolted(data)
    return joint, bolted_report(joint)


def _highest(report: dict) -> float:
    return max(row["bolt_load"] for row in report["rows"])


NEW_HOLES = [{"path": "bolt.holes", "value": "new", "unit": None}]  # a bolt tried in a change to the joint has holes drilled for it


def improve_bolted(data: dict, goal: str = GOALS[0]) -> dict:
    """What raises the load the joint fails at ("failure") or lowers the load on its most loaded bolt ("bolts"): each input tried by itself
    (`improve.ranked`), with what fails first and the design rules newly missed at each value. The bolts are set beside each other at one load, the one stated or the one the joint fails at now."""
    if goal not in GOALS:
        raise ValueError(f"The goal is one of {', '.join(GOALS)}, got {goal!r}")
    data = as_shares(data)  # a joint with more rows or wider set bolts is another: the load on it stays, not the load on each bolt
    joint, report = _present(data)
    if goal == "failure" and report["failure"] is None:
        raise MissingValues("A failure load needs a strength", report["asks"])
    if goal == "bolts" and report["at"] is None:  # the shares are the same at any load: they are worked at one of 1
        data = data | {"applied": {**(data.get("applied") or {}), "load": 1.0}}
        joint, report = _present(data)
    missed = {rule["rule"] for rule in report["rules"] if rule["meets"] is False}
    at_whole = report["at"]["load"] * (2 if joint.half else 1) if goal == "bolts" else None
    table = copy.deepcopy(data)
    if at_whole is not None and "force" not in (table.get("applied") or {}):  # a total force stays one, whatever the width becomes
        table["applied"] = (table.get("applied") or {}) | {"load": at_whole}
    present, unit = (_highest(report), report["units"]["force"]) if goal == "bolts" else in_all(table, report)
    left = {key: list(report[key]) if report.get("at_most") else [] for key in ("not_checked", "asks")}
    entries: list[dict] = []

    def add(path: str, name: str, value: object, values: list) -> None:
        kind = bolted_kind(path)
        entries.append({"path": path, "name": name, "unit": UNIT_SYSTEMS[data["units"]][kind][1] if isinstance(kind, str) and kind in UNIT_SYSTEMS[data["units"]] else "", "from": value, "values": values})

    # where the bolts share the load, their stiffness and the plates' decide who carries most; a strength counts only where the joint fails
    keys = ("thickness", "modulus") if goal == "bolts" else tuple(_NAMES)
    for side in ("inner", "outer"):
        for key in keys:
            value = ((data.get("members") or {}).get(side) or {}).get(key)
            if value is not None and (key != "modulus" or joint.springs):
                add(f"members.{side}.{key}", f"{_NAMES[key]} of {joint.called(side)}", value, tried(value))
    for key, name in (("diameter", "bolts' diameter"), ("modulus", "bolts' modulus"), *((("shear_strength", "bolts' shear strength"),) if goal == "failure" else ())):
        value = data["bolt"].get(key)
        if value is not None and (key != "modulus" or joint.springs):
            add(f"bolt.{key}", name, value, tried(value))
    spacings = {row.get("spacing") for row in data["rows"][:-1]}
    if len(spacings) == 1 and None not in spacings:
        add("rows.all.spacing", "spacing between the rows", next(iter(spacings)), tried(next(iter(spacings))))
    layout = data.get("layout") or {}
    if "pitch" in layout and not joint.counted:
        add("layout.pitch", "spacing across the load", layout["pitch"], tried(layout["pitch"]))
    if goal == "failure" and "edge_distance" in layout:
        add("layout.edge_distance", "distance to the plate's end", layout["edge_distance"], tried(layout["edge_distance"]))
    for side in ("inner", "outer") if goal == "failure" else ():
        if (own := data.get("members", {}).get(side, {}).get("edge_distance")) is not None:
            add(f"members.{side}.edge_distance", f"distance to the end of {joint.called(side)}", own, tried(own))
    count = len(joint.rows)
    if count > 1:
        add("rows.count", "number of rows", count, [count - 1, count + 1])
    if joint.counted and len(set(joint.across)) == 1 and joint.strip == joint.layout.get("width") and joint.settled.width is None:  # else another bolt makes the joint wider
        across = joint.across[0]
        add("rows.all.bolts", "bolts across", across, [value for value in (across - 1, across + 1) if 1 <= value <= MAX_ACROSS])

    def work(entry: dict, value: object) -> dict:
        changed = [{"path": entry["path"], "value": value, "unit": None}, *(NEW_HOLES if entry["path"] == "bolt.diameter" else [])]
        base = table
        if entry["path"] == "rows.all.bolts":  # spread anew over the same width
            base = table | {"layout": {key: held for key, held in table["layout"].items() if key != "pitch"}}
        found = bolted_report(Bolted(describe_bolted(base, changed, keep=True)))  # one input tried on its own, the strengths as they are
        out = {"result": _highest(found) if goal == "bolts" else in_all(table, found)[0], "rules_missed": [rule["words"] for rule in found["rules"] if rule["meets"] is False and rule["rule"] not in missed]}
        if goal == "failure" and found.get("at_most"):  # what the change leaves unchecked may come first, whether or not it did before
            out["at_most"] = True
            for key, held in left.items():
                held += [words for words in found[key] if words not in held]
        return out | ({"first": found["failure"]["words"]} if goal == "failure" else {"row": max(found["rows"], key=lambda row: row["bolt_load"])["row"]})

    rows = ranked(present, entries, work, higher=goal == "failure")
    return {"goal": goal, "present": present, "unit": unit, "half": joint.half, "at": report["at"]["load"] if goal == "bolts" else None, "first": None if report["failure"] is None else report["failure"]["words"], "rows": rows,
            **({"new_holes": True} if "hole_diameter" in data["bolt"] else {}), **({"at_most": True} if goal == "failure" and report.get("at_most") else {}), **(left if goal == "failure" and left["not_checked"] else {})}


# ---------------------------------------------------------------------------------------------------------------------- one size to find

NEEDED = "needed"
# What one input may be sized: the least of it that carries the load, or, for a spacing across the load, the most.
SIZED = {"layout.pitch": "most", "layout.edge_distance": "least", "bolt.diameter": "least", "members.inner.thickness": "least", "members.outer.thickness": "least",
         "members.all.thickness": "least", "rows.count": "least", "rows.all.bolts": "least"}
_COUNTS = {"rows.count": MAX_ROWS, "rows.all.bolts": MAX_ACROSS}
_TRIED = [1e-4 * 10 ** (step / 40) for step in range(181)]  # m: 0.1 mm to 3.2 m


def _of(data: dict, path: str) -> object:
    """What the table holds of an input that is sized, or None."""
    name, _, key = path.partition(".")
    if name == "rows":
        rows = data.get("rows") or []
        return (len(rows) or None) if key == "count" else rows[0].get("bolts") if rows else None
    if name == "members":
        side, _, key = key.partition(".")
        held = [((data.get("members") or {}).get(one) or {}).get(key) for one in (("inner", "outer") if side == "all" else (side,))]
        return held[0] if len(set(held)) == 1 else None
    return (data.get(name) or {}).get(key)


def size_bolted(data: dict, path: str, also: list[dict] | None = None) -> dict:
    """The value of one input at which the joint just carries the load stated, every other as stated (ADR-0236 amendment 4): each trial value is
    a whole joint worked anew, over a range of sizes, and the least that carries it (the most, for a spacing across a load per unit width) is closed in on. A
    count is tried one by one. `until` is where, past that size, the joint fails again. A joint whose rows are not stated has one, so its bolts share the load alike. `table` is the joint at that value.
    `also`: entries that go with every value, as where the holes are said to stay. A bolt found with nothing said of its holes has them drilled for it, and `in_old` is the same bolt in the holes there are."""
    if path not in SIZED:
        raise ValueError(f"{path!r} is not a size that is worked out from the load; those are {', '.join(SIZED)}")
    data = as_shares(data)  # the load the bolts were said to carry is the one the size is for
    loads = data.get("applied") or {}
    if not (loads.get("load") or loads.get("force")):
        raise MissingValues("A size needs the load it is for", ["the load the joint has to carry"])
    factor = (data.get("safety") or {}).get("factor", 1.0)  # what the size is found for is the load stated times the factor of safety
    length, unit = UNIT_SYSTEMS[data["units"]]["length"]
    strengthless = [side for side in ("inner", "outer") if "thickness" in ((data.get("members") or {}).get(side) or {}) and "shear_strength" not in data["members"][side]]
    if path == "layout.edge_distance" and strengthless:  # what that distance is for is shear-out
        joint = Bolted(data) if not bolted_missing(data) else None
        raise MissingValues("The distance to the plate's end needs the plate's strength in shear", ["each plate's shear strength" if len(strengthless) == 2 else
                            f"the shear strength of {joint.called(strengthless[0]) if joint else 'the other plate'}"])
    sense, stated, count = SIZED[path], _of(data, path), path in _COUNTS
    if path == "layout.pitch" and loads.get("force") and "strip" not in loads and "width" not in (data.get("layout") or {}):  # the whole force is on the bolts there are: the wider the strip of each, the better
        sense = "least"
    assumed = path == "rows.all.bolts" and not data.get("rows")
    base = describe_bolted(data, [{"path": "rows.count", "value": 1, "unit": None}]) if assumed else copy.deepcopy(data)
    also = also or (NEW_HOLES if path == "bolt.diameter" and (base.get("bolt") or {}).get("holes") != "kept" else [])
    if path == "rows.count" and base.get("rows"):
        base["rows"] = [dict(base["rows"][0])]  # every row like the first
        base["rows"][0].pop("share", None)
    if path == "rows.all.bolts":
        base = spread(base)
    if path == "layout.pitch" and _across(base).width is not None:  # what is looked for is then the width too, with the sides as they were told
        also = [*also, {"path": "layout.side_distance", "value": base["layout"]["side_distance"], "unit": None}]
    if path == "rows.all.bolts" and "width" in (base.get("layout") or {}):
        base["layout"].pop("pitch", None)

    def at(value: float) -> tuple[dict, dict]:
        table = describe_bolted(base, [{"path": path, "value": value, "unit": None}, *also, *one_alone(base, path, value)])
        return table, bolted_report(Bolted(table))

    refused: list[str] = []

    def carries(value: float) -> float | None:
        """The failure load over the load asked for with its factor of safety, or None where the joint cannot be made so."""
        try:
            report = at(value)[1]
        except MissingValues:
            raise
        except ValueError as exc:
            refused.append(str(exc))
            return None
        if report["failure"] is None:
            raise MissingValues("A size needs a strength", report["asks"])
        return (report["failure"]["margin"] + 1) / factor

    values = list(range(1, _COUNTS[path] + 1)) if count else [value / length for value in _TRIED]
    found = {value: carries(value) for value in values}
    worked = [value for value in values if found[value] is not None]
    if not worked:
        raise ValueError(refused[-1])
    passes = [value for value in worked if found[value] >= 1 - 1e-9]
    if not passes:
        best = max(worked, key=lambda value: found[value])
        report = at(best)[1]
        most, load_unit = in_all(data, report)
        raise ValueError(f"No value carries that load{'' if factor == 1 else f' with the factor of safety of {factor:g}'}: the most it reaches is {most:.4g} {load_unit}, by {report['failure']['words']}")

    def edge(fails: float, passing: float) -> float:
        """The size between one that fails and one that carries the load at which it just carries it."""
        for _ in range(60):
            middle = (fails + passing) / 2
            ratio = carries(middle)
            fails, passing = (fails, middle) if ratio is not None and ratio >= 1 else (middle, passing)
        return float(f"{passing:.10g}")

    if not count and passes == worked:
        raise ValueError(f"That size does not limit the joint at this load: it carries it at any from {worked[0]:.3g} to {worked[-1]:.4g} {unit}")
    if not count and (passes[0] == worked[0] if sense == "least" else passes[-1] == worked[-1]):  # it is held from the other side
        sense = "most" if sense == "least" else "least"
    step = -1 if sense == "least" else 1  # from the size found on to where it fails
    start = passes[0] if sense == "least" else passes[-1]
    pick = start if count else edge(values[values.index(start) + step], start)
    # and where, past the size found, the joint fails again: a bolt so big that the plate parts between the holes
    beyond = [value for value in worked if (value > start if sense == "least" else value < start)]
    again = next((value for value in (beyond if sense == "least" else beyond[::-1]) if found[value] < 1 - 1e-9), None)
    until = None if again is None else again + step if count else edge(again, values[values.index(again) + step])
    table, report = at(pick)
    beside = [value for value in (pick - 1, pick, pick + 1) if 1 <= value <= _COUNTS[path]] if count else [pick * 0.8, pick, pick * 1.25]
    rows = []
    for value in beside:
        try:
            other = at(value)[1]
        except ValueError as exc:
            rows.append({"value": value, "refused": str(exc)})
        else:
            rows.append({"value": value, "failure": other["failure"] | {"load": in_all(data, other)[0]}, **({"at_most": True} if other.get("at_most") else {})})
    out = {"path": path, "value": pick, "unit": "" if count else unit, "sense": sense, "stated": stated, **({} if factor == 1 else {"factor": factor}), "first": report["failure"]["words"], "assumed_row": assumed,
           "load": in_all(data, report)[0] / (report["failure"]["margin"] + 1), "load_unit": in_all(data, report)[1], "rows": rows, "rules_missed": [rule["words"] for rule in report["rules"] if rule["meets"] is False], "table": table,
           **({"not_checked": report["not_checked"], "asks": report["asks"]} if report.get("at_most") else {}), "assumptions": report["assumptions"]}
    if path == "bolt.diameter" and "holes" in report:
        out["holes"] = report["holes"]
        if also == NEW_HOLES and table["bolt"]["hole_other"] >= pick:
            old = bolted_report(Bolted(describe_bolted(base, [{"path": path, "value": pick, "unit": None}, {"path": "bolt.holes", "value": "kept", "unit": None}])))
            out["in_old"] = {"hole": table["bolt"]["hole_other"], "load": in_all(data, old)[0], "enough": keeps(old["failure"]["margin"] + 1, factor)}
    if until is not None:
        out["until"] = until
    if report.get("one_line"):
        out["one_line"] = True
    out |= {"wide": report["wide"], "strengths": report["strengths"]}
    if report.get("settled"):
        out["settled"] = report["settled"]
    if wide := width_unsaid(report) or (one[0]["value"] if (one := one_alone(base, path, pick)) else None):
        out["width_taken"] = wide
    if path == "layout.pitch":
        over = (table.get("layout") or {}).get("width") or loads.get("width")
        if over:
            out |= {"over": over, "bolts": _whole(base, over, math.floor(over / pick * (1 - 1e-9)) + 1 if sense == "most" else 1)}
    return out


def _whole(data: dict, over: float, least: int) -> int | None:
    """How many bolts across the width carry the load, the fewest from `least` on, each number worked as a joint of its own with the bolts
    spread over that width; None where no whole number does: one fewer is too far apart and one more leaves too little plate between the holes."""
    layout = {key: value for key, value in (data.get("layout") or {}).items() if key != "pitch"} | {"width": over}
    for bolts in range(max(least, 1), MAX_ACROSS + 1):
        try:
            report = bolted_report(Bolted(data | {"layout": layout, "rows": [{**row, "bolts": bolts} for row in data["rows"]]}))
        except ValueError:  # the holes meet, and more of them would too
            return None
        if keeps(report["failure"]["margin"] + 1, (data.get("safety") or {}).get("factor", 1.0)):
            return bolts
    return None


# ---------------------------------------------------------------------------------------------------------------------- a layout to choose

AIMS = ("strongest", "lightest")
# What a design is held to, under the path a sentence states it by: how long the patch or the lap may be, the load it has to carry, and what is wanted of it.
DESIGN_PATHS = {"design.longest": "length", "design.load": "N", "design.force": "force", "design.aim": AIMS}


def design_limits(entries: list[dict], units: str, paths: dict = DESIGN_PATHS) -> dict:
    """The limits stated, each a path of `paths` with a value and the unit it was written in, by name in the units of the table."""
    out = {}
    for entry in entries:
        kind, key = paths.get(entry["path"]), str(entry["path"]).rpartition(".")[2]
        if kind is None:
            raise ValueError(f"{entry['path']!r} is not something a design is held to")
        value, unit, system = entry["value"], entry.get("unit"), UNIT_SYSTEMS[units]
        if isinstance(kind, tuple):
            if value not in kind:
                raise ValueError(f"What the design is for is one of {', '.join(kind)}")
            out[key] = value
            continue
        if not isinstance(value, (int, float)) or value <= 0:
            raise ValueError(f"The design's {key} is above 0")
        if kind == "times":  # a plain number of times
            if unit is not None:
                raise ValueError(f"The design's {key.replace('_', ' ')} is a number and takes no unit")
            out[key] = float(value)
            continue
        if kind == "force":  # a total force, on the whole width laid out
            if unit not in FORCE_UNITS:
                raise ValueError(f"The design's {key} is stated with its unit: {', '.join(FORCE_UNITS)}")
            out[key] = value * FORCE_UNITS[unit] / FORCES[system["N"][1]][0]
            continue
        if unit is not None and unit not in units_of(kind):
            raise ValueError(f"The design's {key} is in {unit!r}, which is not one of its units: {', '.join(units_of(kind))}")
        out[key] = float(value) if unit is None else to_si(value, unit, kind) / system[kind][0]
    return out


def _candidates(data: dict, options: list[dict]) -> list[dict]:
    """The tables to lay out: each option's values in the table, and each of several values of one path in turn."""
    out = []
    for number, option in enumerate(options, 1):
        by_path: dict[str, list[dict]] = {}
        for entry in option["stated"]:
            by_path.setdefault(entry["path"], []).append(entry)
        for picked in itertools.product(*by_path.values()):
            table = describe_bolted(data, [*picked, *(NEW_HOLES if {"bolt.diameter"} == {entry["path"] for entry in picked if entry["path"].startswith("bolt.") and entry["path"].rpartition(".")[2] in ("diameter", "hole_diameter", "holes")} else [])])
            if (bolt := table.get("bolt") or {}).get("holes"):  # a layout made anew has holes of its own
                table["bolt"] = {key: value for key, value in bolt.items() if key not in ("holes", "hole_other")} | ({"hole_diameter": bolt["hole_other"]} if bolt["holes"] == "kept" else {})
            another = ("members", "outer") in bolted_left_behind(data, table, picked)  # another material than it had takes nothing from the skin's
            out.append({"option": number, "name": option.get("name") or "", "table": table, "another": another})
    return out


def _taken_from_skin(table: dict) -> list[str]:
    """A patch of the skin's own material: what it leaves out is the skin's, filled in and named; nothing where it states a material of its own."""
    skin, patch = table["members"]["inner"], table["members"].setdefault("outer", {})
    own = any(key in patch for key in ("modulus", "tension_strength", "bearing_strength", "material"))
    keys = ("thickness",) if own else ("thickness", "modulus", "tension_strength", "bearing_strength", "shear_strength", "material")
    same = own and patch.get("modulus") == skin.get("modulus") and patch.get("tension_strength") == skin.get("tension_strength")
    if own and not same:
        return []
    taken = [key for key in (("thickness", "bearing_strength", "shear_strength", "material") if same else keys) if key not in patch and key in skin]
    told = table.get("worked_from") or {}
    for key in taken:
        patch[key] = skin[key]
        if f"members.inner.{key}" in told:
            table["worked_from"] = told = told | {f"members.outer.{key}": told[f"members.inner.{key}"]}
    return taken


def design_bolted(data: dict, options: list[dict] | None = None, limits: dict | None = None) -> dict:
    """The layout of a bolted joint or patch whose plates and bolts are stated and whose rows, spacings and distances are open: see the
    module's own words. `options`: the materials or plates on offer, each a name and entries as a description's, where several entries under one path are the values to choose
    from. `limits`, in the table's units: `longest`, how long the patch may be, `load`, what it has to carry per unit width, or `force`, the same as a total force on
    the width, and `aim`: the "lightest" that carries that load, as where a load is stated and no aim, or the "strongest". With neither, the load the joint itself is stated to carry is what it has to. Returns the table chosen, its report, what was laid out by which rule, and the best of each option and thickness.
    A width that the options state is the joint's, and they all state the same one."""
    limits = limits or {}
    table = copy.deepcopy(data)
    patch = table.get("kind") == "patch"
    length = UNIT_SYSTEMS[table["units"]]["length"][0]
    for need, words in ((("members", "inner"), "the skin" if patch else "the plate the load comes in through"),):
        if not (table.get(need[0]) or {}).get(need[1]):
            raise MissingValues("The design needs what it joins", [f"{words}'s thickness, modulus and strengths"])
    if "diameter" not in (table.get("bolt") or {}) and not any(entry["path"] == "bolt.diameter" for option in options or [] for entry in option["stated"]):
        raise MissingValues("The design needs its bolts", ["the bolts' diameter, or the ones there are to choose from"])
    width = (table.get("layout") or {}).get("width")
    if width is None:
        raise MissingValues("The design needs the width the bolts go in", ["the width of the skin" if patch else "the width of the joint"])
    found, taken, refused, worked = [], set(), None, 0
    candidates = _candidates(table, options or [{"name": "", "stated": []}])
    widths = {round(one["table"]["layout"]["width"] / width, 9) for one in candidates}
    if len(widths) > 1:  # the load on each width would be another one, and the layouts not to be compared
        raise ValueError("A layout is worked at one width of the joint: ask for each width on its own")
    width = candidates[0]["table"]["layout"]["width"] if candidates else width  # the width an option states is the one it is laid out at
    for candidate in candidates:
        plain = candidate["table"]
        if patch and not candidate["another"]:
            taken |= {(candidate["name"], key) for key in _taken_from_skin(plain)}
        plain.setdefault("shear", "single")
        diameter = plain["bolt"]["diameter"]
        rules = rule_distances(diameter, {plain["members"].get(side, {}).get("material") for side in ("inner", "outer")}, length)
        fixed = len(plain.get("rows") or []) or None
        spacing = next((row["spacing"] for row in plain.get("rows") or [] if "spacing" in row), None)
        given = {row.get("bolts") for row in plain.get("rows") or []} - {None}
        most = int((width - 2 * rules["side"]) / rules["pitch"] + 1e-9) + 1 if width >= 2 * rules["side"] else 0
        if most < 1:
            refused = refused or f"One row of bolts does not fit a width of {width:.4g} {UNIT_SYSTEMS[plain['units']]['length'][1]} at the design rules' distances"
            continue
        for rows, across in itertools.product([fixed] if fixed else range(1, MOST_ROWS + 1), sorted(given) if len(given) == 1 else range(1, min(most, MAX_ACROSS) + 1)):
            # spread over the width where that keeps to the rule at the sides, and drawn in to it where it does not
            pitch = width / across if width / (2 * across) >= rules["side"] else (width - 2 * rules["side"]) / max(across - 1, 1)
            layout = {"width": width, "pitch": plain["layout"].get("pitch", pitch), "edge_distance": plain["layout"].get("edge_distance", rules["end"])}  # a plate's own stands before it
            row = {"bolts": across, "spacing": spacing or rules["row"]}
            laid = plain | {"layout": layout, "rows": [dict(row) for _ in range(rows - 1)] + [{"bolts": across}]}
            missing = bolted_missing(laid)
            if missing:
                raise MissingValues(f"The design is missing: {'; '.join(missing)}", missing)
            worked += 1
            if worked > MOST_WORKED:
                raise ValueError("There are too many choices to work through at once: give fewer sizes or materials")
            try:
                report = bolted_report(Bolted(laid))
            except ValueError as error:
                refused = refused or str(error)
                continue
            if report["failure"] is None or any(not entry["kept"] and entry["mode"] not in ("shear_out", "side") for entry in report.get("unchecked", [])):
                raise MissingValues(f"The design is missing: {'; '.join(report['asks'])}", report["asks"])
            long = report.get("patch", {}).get("length") or sum(laid["members"].get(side, {}).get("edge_distance", layout["edge_distance"]) for side in ("inner", "outer")) + (rows - 1) * row["spacing"]
            if limits.get("longest") is not None and long > limits["longest"] * (1 + 1e-9):
                continue
            found.append({"option": candidate["option"], "name": candidate["name"], "table": laid, "report": report, "load": report["failure"]["load"], "length": long, "rows": rows, "across": across,
                          "bolts": rows * across * (2 if patch else 1), "thickness": laid["members"]["outer"]["thickness"], "area": laid["members"]["outer"]["thickness"] * long,
                          "missed": [rule["rule"] for rule in report["rules"] if rule["meets"] is False and rule["rule"] != "bolt_diameter"]})
    fitting = [one for one in found if not one["missed"]] or found
    if not fitting:
        raise ValueError(refused or "No layout fits within the limits stated")
    need, total = limits.get("load"), None
    if need is None and limits.get("force") is not None:
        total = limits["force"]
        need = total * FORCES[UNIT_SYSTEMS[table["units"]]["N"][1]][0] / (width * length) / UNIT_SYSTEMS[table["units"]]["N"][0]
    elif need is None and fitting[0]["report"]["at"] and {"load", "force"} & set(table.get("applied") or {}):  # a load told with the joint, and not again as the design's
        need, total = fitting[0]["report"]["at"]["load"], fitting[0]["table"]["applied"].get("force")
    factor = (table.get("safety") or {}).get("factor", 1.0)
    carries = [one for one in fitting if need is not None and keeps(one["load"], need * factor)]

    def pick(among: list[dict]) -> dict:
        top = max(one["load"] for one in among)
        return min((one for one in among if one["load"] >= top * (1 - NEAR)), key=lambda one: (one["bolts"], one["area"], -one["load"]))

    aim = limits.get("aim") or AIMS[0 if need is None else 1]  # a load it has to carry, and no more said, is met with the least material
    chosen = min(carries, key=lambda one: (one["area"], one["bolts"], -one["load"])) if carries and aim == "lightest" else pick(fitting)
    groups: dict[tuple, list[dict]] = {}
    for one in fitting:
        groups.setdefault((one["option"], one["name"], one["table"]["bolt"]["diameter"], one["thickness"]), []).append(one)
    best = [pick(group) for group in groups.values()]
    line = lambda one: {**{key: one[key] for key in ("name", "thickness", "rows", "across", "bolts", "length", "load")}, "diameter": one["table"]["bolt"]["diameter"], **({"hole": one["table"]["bolt"]["hole_diameter"]} if "hole_diameter" in one["table"]["bolt"] else {}), "first": one["report"]["failure"]["words"], "strengths": one["report"]["strengths"], "chosen": one is chosen,
                        **({"at_most": True} if one["report"].get("at_most") else {})}  # noqa: E731
    if all(one is not chosen for one in best):
        best = [chosen if (one["option"], one["thickness"], one["table"]["bolt"]["diameter"]) == (chosen["option"], chosen["thickness"], chosen["table"]["bolt"]["diameter"]) else one for one in best]
    names = {"thickness": "thickness", "modulus": "modulus", "tension_strength": "strength in tension", "bearing_strength": "strength in bearing", "shear_strength": "strength in shear", "material": "material"}
    said = [names[key] for name, key in sorted(taken) if name == chosen["name"] and key != "material"]
    # why no more rows: the same patch with a row more
    more = next((one for one in found if one["rows"] == chosen["rows"] + 1 and all(one[key] == chosen[key] for key in ("option", "across", "thickness"))), None)
    return {"table": chosen["table"], "report": chosen["report"], "chosen": line(chosen), "options": [line(one) for one in sorted(best, key=lambda one: (-one["load"], one["bolts"], one["area"]))], "worked": worked,
            "need": None if need is None else {"load": need, "met": keeps(chosen["load"], need * factor), "any": bool(carries), **({} if factor == 1 else {"factor": factor}), **({} if total is None else {"force": total})}, "aim": aim,
            "taken": said, "longest": limits.get("longest"), "width": width, "row_more": None if more is None else more["load"],
            "layout": [{"words": rule["words"], "value": rule["value"], "limit": rule["limit"]} for rule in chosen["report"]["rules"] if rule["rule"] != "bolt_diameter"]}
