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

from .bolted import FORCE_UNITS, FORCES, MAX_ACROSS, MAX_ROWS, Bolted, MissingValues, _tidy, bolted_kind, bolted_missing, bolted_report, describe_bolted, rule_distances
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


def improve_bolted(data: dict, goal: str = GOALS[0]) -> dict:
    """What raises the load the joint fails at ("failure") or lowers the load on its most loaded bolt ("bolts"): each input tried by itself
    (`improve.ranked`), with what fails first and the design rules newly missed at each value. The bolts are set beside each other at one load, the one stated or the one the joint fails at now."""
    if goal not in GOALS:
        raise ValueError(f"The goal is one of {', '.join(GOALS)}, got {goal!r}")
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
    present = _highest(report) if goal == "bolts" else report["failure"]["load"]
    entries: list[dict] = []

    def add(path: str, name: str, value: object, values: list) -> None:
        kind = bolted_kind(path)
        entries.append({"path": path, "name": name, "unit": UNIT_SYSTEMS[data["units"]][kind][1] if isinstance(kind, str) and kind in UNIT_SYSTEMS[data["units"]] else "", "from": value, "values": values})

    # where the bolts share the load, their stiffness and the plates' decide who carries most; a strength counts only where the joint fails
    keys = ("thickness", "modulus") if goal == "bolts" else tuple(_NAMES)
    for side in ("inner", "outer"):
        for key in keys:
            value = ((data.get("members") or {}).get(side) or {}).get(key)
            if value is not None and (key != "modulus" or len(joint.rows) > 1):
                add(f"members.{side}.{key}", f"{_NAMES[key]} of {joint.called(side)}", value, tried(value))
    for key, name in (("diameter", "bolts' diameter"), ("modulus", "bolts' modulus"), *((("shear_strength", "bolts' shear strength"),) if goal == "failure" else ())):
        value = data["bolt"].get(key)
        if value is not None and (key != "modulus" or len(joint.rows) > 1):
            add(f"bolt.{key}", name, value, tried(value))
    spacings = {row.get("spacing") for row in data["rows"][:-1]}
    if len(spacings) == 1:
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
    if joint.counted and len(set(joint.across)) == 1 and joint.strip == joint.layout.get("width"):
        across = joint.across[0]
        add("rows.all.bolts", "bolts across", across, [value for value in (across - 1, across + 1) if 1 <= value <= MAX_ACROSS])

    def work(entry: dict, value: object) -> dict:
        changed = [{"path": entry["path"], "value": value, "unit": None}]
        base = table
        if entry["path"] == "rows.all.bolts":  # spread anew over the same width
            base = table | {"layout": {key: held for key, held in table["layout"].items() if key != "pitch"}}
        found = bolted_report(Bolted(describe_bolted(base, changed)))
        out = {"result": _highest(found) if goal == "bolts" else found["failure"]["load"], "rules_missed": [rule["words"] for rule in found["rules"] if rule["meets"] is False and rule["rule"] not in missed]}
        return out | ({"first": found["failure"]["words"]} if goal == "failure" else {"row": max(found["rows"], key=lambda row: row["bolt_load"])["row"]})

    rows = ranked(present, entries, work, higher=goal == "failure")
    unit = report["units"]["load"] if goal == "failure" else report["units"]["force"]
    return {"goal": goal, "present": present, "unit": unit, "half": joint.half, "at": report["at"]["load"] if goal == "bolts" else None, "first": None if report["failure"] is None else report["failure"]["words"], "rows": rows,
            **({"not_checked": report["not_checked"], "asks": report["asks"]} if goal == "failure" and report.get("at_most") else {})}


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


def size_bolted(data: dict, path: str) -> dict:
    """The value of one input at which the joint just carries the load stated, every other as stated (ADR-0236 amendment 4): each trial value is
    a whole joint worked anew, over a range of sizes, and the least that carries it (the most, for a spacing across the load) is closed in on. A
    count is tried one by one. A joint whose rows are not stated has one, so its bolts share the load alike. `table` is the joint at that value."""
    if path not in SIZED:
        raise ValueError(f"{path!r} is not a size that is worked out from the load; those are {', '.join(SIZED)}")
    loads = data.get("applied") or {}
    if not (loads.get("load") or loads.get("force")):
        raise MissingValues("A size needs the load it is for", ["the load the joint has to carry"])
    length, unit = UNIT_SYSTEMS[data["units"]]["length"]
    strengthless = [side for side in ("inner", "outer") if "thickness" in ((data.get("members") or {}).get(side) or {}) and "shear_strength" not in data["members"][side]]
    if path == "layout.edge_distance" and strengthless:  # what that distance is for is shear-out
        joint = Bolted(data) if not bolted_missing(data) else None
        raise MissingValues("The distance to the plate's end needs the plate's strength in shear", ["each plate's shear strength" if len(strengthless) == 2 else
                            f"the shear strength of {joint.called(strengthless[0]) if joint else 'the other plate'}"])
    sense, stated, count = SIZED[path], _of(data, path), path in _COUNTS
    assumed = path == "rows.all.bolts" and not data.get("rows")
    base = describe_bolted(data, [{"path": "rows.count", "value": 1, "unit": None}]) if assumed else copy.deepcopy(data)
    clearance = _tidy(base["bolt"]["hole_diameter"] - base["bolt"]["diameter"]) if path == "bolt.diameter" and stated and "hole_diameter" in base["bolt"] else None
    if path == "rows.count" and base.get("rows"):
        base["rows"] = [dict(base["rows"][0])]  # every row like the first
        base["rows"][0].pop("share", None)
    if path == "rows.all.bolts" and "width" in (base.get("layout") or {}):
        base["layout"].pop("pitch", None)

    def at(value: float) -> tuple[dict, dict]:
        table = describe_bolted(base, [{"path": path, "value": value, "unit": None}])  # a bolt's hole keeps its clearance
        return table, bolted_report(Bolted(table))

    refused: list[str] = []

    def carries(value: float) -> float | None:
        """The failure load over the load asked for, or None where the joint cannot be made so."""
        try:
            report = at(value)[1]
        except MissingValues:
            raise
        except ValueError as exc:
            refused.append(str(exc))
            return None
        if report["failure"] is None:
            raise MissingValues("A size needs a strength", report["asks"])
        return report["failure"]["margin"] + 1

    values = list(range(1, _COUNTS[path] + 1)) if count else [value / length for value in _TRIED]
    found: dict[float, float | None] = {}
    order = values if sense == "least" else values[::-1]
    pick = None
    for value in order:
        found[value] = carries(value)
        if found[value] is not None and found[value] >= 1 - 1e-9:
            pick = value
            break
    if pick is None:
        worked = {value: ratio for value, ratio in found.items() if ratio is not None}
        if not worked:
            raise ValueError(refused[-1])
        best = max(worked, key=worked.get)
        report = at(best)[1]
        raise ValueError(f"No value carries that load: the most it reaches is {report['failure']['load']:.4g} {report['units']['load']}, by {report['failure']['words']}")
    if pick == order[0] and not count:
        raise ValueError(f"That size does not limit the joint at this load: it carries it at any from {values[0]:.3g} to {values[-1]:.4g} {unit}")
    if not count:
        fails, passes = order[order.index(pick) - 1], pick
        for _ in range(60):
            middle = (fails + passes) / 2
            ratio = carries(middle)
            if ratio is not None and ratio >= 1:
                passes = middle
            else:
                fails = middle
        pick = float(f"{passes:.10g}")
    table, report = at(pick)
    beside = [value for value in (pick - 1, pick, pick + 1) if 1 <= value <= _COUNTS[path]] if count else [pick * 0.8, pick, pick * 1.25]
    rows = []
    for value in beside:
        try:
            other = at(value)[1]
        except ValueError as exc:
            rows.append({"value": value, "refused": str(exc)})
        else:
            rows.append({"value": value, "failure": other["failure"]})
    out = {"path": path, "value": pick, "unit": "" if count else unit, "sense": sense, "stated": stated, "first": report["failure"]["words"], "assumed_row": assumed,
           "load": report["at"]["load"], "load_unit": report["units"]["load"], "rows": rows, "rules_missed": [rule["words"] for rule in report["rules"] if rule["meets"] is False], "table": table,
           **({"not_checked": report["not_checked"], "asks": report["asks"]} if report.get("at_most") else {})}
    if clearance is not None:
        out["clearance"] = clearance
    if path == "layout.pitch":
        over = (table.get("layout") or {}).get("width") or loads.get("width")
        if over:
            out |= {"over": over, "bolts": math.ceil(over / pick * (1 - 1e-9))}
    return out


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
            table = describe_bolted(data, list(picked))
            out.append({"option": number, "name": option.get("name") or "", "table": table})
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
    for key in taken:
        patch[key] = skin[key]
    return taken


def design_bolted(data: dict, options: list[dict] | None = None, limits: dict | None = None) -> dict:
    """The layout of a bolted joint or patch whose plates and bolts are stated and whose rows, spacings and distances are open: see the
    module's own words. `options`: the materials or plates on offer, each a name and entries as a description's, where several entries under one path are the values to choose
    from. `limits`, in the table's units: `longest`, how long the patch may be, `load`, what it has to carry per unit width, or `force`, the same as a total force on
    the width, and `aim`: the "lightest" that carries that load, as where a load is stated and no aim, or the "strongest". With neither, the load the joint itself is stated to carry is what it has to. Returns the table chosen, its report, what was laid out by which rule, and the best of each option and thickness."""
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
    for candidate in _candidates(table, options or [{"name": "", "stated": []}]):
        plain = candidate["table"]
        if patch:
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
    kept = [one for one in found if not one["missed"]] or found
    if not kept:
        raise ValueError(refused or "No layout fits within the limits stated")
    need, total = limits.get("load"), None
    if need is None and limits.get("force") is not None:
        total = limits["force"]
        need = total * FORCES[UNIT_SYSTEMS[table["units"]]["N"][1]][0] / (width * length) / UNIT_SYSTEMS[table["units"]]["N"][0]
    elif need is None and kept[0]["report"]["at"] and (table.get("applied") or {}):  # a load told with the joint, and not again as the design's
        need, total = kept[0]["report"]["at"]["load"], table["applied"].get("force")
    carries = [one for one in kept if need is not None and one["load"] >= need]

    def pick(among: list[dict]) -> dict:
        top = max(one["load"] for one in among)
        return min((one for one in among if one["load"] >= top * (1 - NEAR)), key=lambda one: (one["bolts"], one["area"], -one["load"]))

    aim = limits.get("aim") or AIMS[0 if need is None else 1]  # a load it has to carry, and no more said, is met with the least material
    chosen = min(carries, key=lambda one: (one["area"], one["bolts"], -one["load"])) if carries and aim == "lightest" else pick(kept)
    groups: dict[tuple, list[dict]] = {}
    for one in kept:
        groups.setdefault((one["option"], one["name"], one["table"]["bolt"]["diameter"], one["thickness"]), []).append(one)
    best = [pick(group) for group in groups.values()]
    line = lambda one: {**{key: one[key] for key in ("name", "thickness", "rows", "across", "bolts", "length", "load")}, "diameter": one["table"]["bolt"]["diameter"], "first": one["report"]["failure"]["words"], "chosen": one is chosen,
                        **({"at_most": True} if one["report"].get("at_most") else {})}  # noqa: E731
    if all(one is not chosen for one in best):
        best = [chosen if (one["option"], one["thickness"], one["table"]["bolt"]["diameter"]) == (chosen["option"], chosen["thickness"], chosen["table"]["bolt"]["diameter"]) else one for one in best]
    names = {"thickness": "thickness", "modulus": "modulus", "tension_strength": "strength in tension", "bearing_strength": "strength in bearing", "shear_strength": "strength in shear", "material": "material"}
    said = [names[key] for name, key in sorted(taken) if name == chosen["name"] and key != "material"]
    # why no more rows: the same patch with a row more
    more = next((one for one in found if one["rows"] == chosen["rows"] + 1 and all(one[key] == chosen[key] for key in ("option", "across", "thickness"))), None)
    return {"table": chosen["table"], "report": chosen["report"], "chosen": line(chosen), "options": [line(one) for one in sorted(best, key=lambda one: (-one["load"], one["bolts"], one["area"]))], "worked": worked,
            "need": None if need is None else {"load": need, "met": chosen["load"] >= need, "any": bool(carries), **({} if total is None else {"force": total})}, "aim": aim,
            "taken": said, "longest": limits.get("longest"), "width": width, "row_more": None if more is None else more["load"],
            "layout": [{"words": rule["words"], "value": rule["value"], "limit": rule["limit"]} for rule in chosen["report"]["rules"] if rule["rule"] != "bolt_diameter"]}
