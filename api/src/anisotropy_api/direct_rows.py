"""What one of the hand-worked solvers gave, as named rows (ADR-0248): each a number or a word with its own name, its unit and what it is of.

The direct route's AI never copies a number. It points at a row by its id, and code writes the row's name, value and unit into the reply, so a right
number cannot stand under another's name: the load on the whole joint, on one bolt and on each unit of width are three rows with three names. A
report's value that has no row here is not on offer, and the reply says that part is not calculated.

`results_of` takes the engine's report (`joint_report`, `bolted_report`, `one_bolt`, `plies_report`) and works nothing out: every value is one the report holds, or the
whole joint's where the report is of half of it. With the rows come what was not checked and what was assumed: code prints them with every load that can be
carried and every margin, whatever the row's name says. A row that reads too strong by itself names the ones that are shown with it (`beside`).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

WHOLE, BOLT, WIDTH = "the whole joint", "one bolt", "each unit of width"  # what a load is on
HALF, HALF_BOLT, HALF_WIDTH = "half of the joint", "one bolt, on half of the joint", "each unit of width, on half of the joint"
OUTER = "the outer parts"  # the two outside parts of a double lap, one name for both


@dataclass(frozen=True)
class Row:
    """One result: `id` as the AI names it, `name` as the reader sees it, `value` a number or a word, `unit` None for a plain number or a word, `of`
    what a load is on, and `kind`, the quantity it is. `carries`: it is what can be carried, or what is left of it, so it moves with a factor of safety.
    `beside`: the ids of the rows that are shown with it, as it reads too strong alone. `open`: the strength that was not stated and could lower it, in words."""

    id: str
    name: str
    value: float | str
    unit: str | None
    kind: str
    of: str | None = None
    carries: bool = False
    beside: tuple[str, ...] = ()
    open: str = ""

    def shown(self) -> dict[str, Any]:
        return {key: value for key in ("id", "name", "value", "unit", "kind", "of") if (value := getattr(self, key)) is not None}


@dataclass(frozen=True)
class Results:
    """A report's rows, with what it does not check and what it assumes, in words."""

    rows: list[Row]
    not_checked: list[str]
    assumptions: list[str]


@dataclass
class _Rows:
    prefix: str
    rows: list[Row] = field(default_factory=list)
    not_checked: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)

    def add(self, key: str, name: str, value: Any, unit: str | None, kind: str, of: str | None = None, carries: bool = False) -> None:
        """A row, where the report holds a value for it."""
        if value is None or isinstance(value, bool):
            return
        self.rows.append(Row(f"{self.prefix}.{key}", name, value if isinstance(value, str) else float(value), unit, kind, of, carries))


def _apart(names: dict[str, str], places: dict[str, str]) -> dict[str, str]:
    """Two parts by names that differ: where they were given one name, each with its place beside it."""
    if len({name.lower() for name in names.values()}) == len(names):
        return dict(names)
    return {side: f"{name} ({places[side]})" if name.lower() != places[side].lower() else name for side, name in names.items()}


# ------------------------------------------------------------------------------------------------------------------------ a bonded joint

FLAT, BENT = ", with the bond held flat", ", with the bending from the offset of the two parts counted"
_NOT_BENT = {  # why the bending of a joint is not worked, by the report's own word
    "doubler": "a doubler", "temperature": "a temperature change", "compression": "a joint that is pushed", "plies": "parts stated by their plies", "steps": "a joint whose thickness changes along the bond",
    "short": "an overlap this short", "free_length": "parts this unlike, unless it is stated how far each runs on outside the bond", "unsettled": "this joint, as it did not settle"}


@dataclass
class _Bond:
    """What the rows of one adhesive are named with."""

    report: dict
    names: dict[str, str]  # each part's
    key: Callable[[str], str]
    end: str  # which adhesive, where there are several
    under: str  # "under the load stated", with the temperature change where there is one
    warm: str

    def says(self, load: str) -> str:
        """A load by what it is: along the joint, a shear load in its plane, or the two growing together."""
        way = self.report.get("loading", "load")
        return load if way == "load" else load.replace("load", "shear load", 1) if way == "shear" else load.replace("load", "load along the joint", 1)

    @property
    def together(self) -> str:
        return ", with the load along the joint and the shear load stated growing together" if self.report.get("loading") == "both" else ""


def _stops(name: str) -> str:
    return f"{name} stop" if name == OUTER else f"{name} stops"


def _joint_place(report: dict, place: dict, names: dict[str, str], state: dict | None = None) -> str:
    """Where along the bond, in words: the end where one part stops, or how far along; both ends where `state`'s shear is as large at each."""
    length, x, tiny = report["length"], place["x"], 1e-9 * report["length"]
    if not report.get("doubler"):
        if stations := (state or {}).get("stations"):
            ends = [abs(stations[at]["shear"]) for at in (0, -1)]
            if all(math.isclose(one, abs(place["value"]), rel_tol=1e-6) for one in ends):
                return "at both ends of the overlap alike"
        if abs(x) <= tiny:
            return f"at the end of the overlap where {_stops(names['load_out'])}"
        if abs(x - length) <= tiny:
            return f"at the end of the overlap where {_stops(names['load_in'])}"
    return f"{place['at']:.6g} {report['units']['length']} along the bond, in step {place['step']}"


def _carried(bond: _Bond, rows: _Rows, key: str, load: str, found: dict | None, how: str) -> None:
    """A load that can be carried, for each unit of width and on the whole joint, with what is left of it over the load stated: four rows. `load`: "the load at which ..."."""
    if not found or found.get("load") is None:
        return
    said, how = bond.says(load), f"{bond.together}{bond.warm}{how}{bond.end}"
    rows.add(bond.key(f"{key}_load"), f"{said[0].upper()}{said[1:]}, for each unit of width{how}", found["load"], bond.report["units"]["force"], "load per width", WIDTH, True)
    rows.add(bond.key(f"{key}_total"), f"{said[0].upper()}{said[1:]}, on the whole joint{how}", found.get("total"), (bond.report["total"] or {}).get("unit"), "force", WHOLE, True)
    if left := found.get("reserve"):
        rows.add(bond.key(f"{key}_reserve_factor"), f"Reserve factor on {said}{how}, with no factor of safety counted", left["factor"], None, "ratio", None, True)
        rows.add(bond.key(f"{key}_margin"), f"Margin of safety on {said}{how}, with no factor of safety counted", left["margin"], None, "margin", None, True)


def _joint(report: dict, rows: _Rows) -> None:
    units, total = report["units"], report["total"]
    middle, loading = report.get("middle"), report.get("loading", "load")
    words = {"load_in": "the part the load comes in through", "load_out": "the part the load leaves through"}
    if middle:
        words = {side: "the middle part" if side == middle else OUTER for side in words}
    names = _apart({side: report["adherends"].get(side) or words[side] for side in words}, words)
    force = units["force"]
    if stiffness := report.get("stiffness"):
        for side in names:
            both = ", both together" if middle and side != middle else ""
            rows.add(f"stiffness_{side}", f"Stiffness of {names[side]}{both}, modulus times thickness", stiffness[side], force, "stiffness", WIDTH)
        rows.add("stiffness_ratio", f"Stiffness of {names['load_out']} over that of {names['load_in']}", stiffness["ratio"], None, "ratio")
    load = (total or {}).get("load")
    rows.add("load_total", f"{'Shear load' if loading == 'shear' else 'Load'} on the whole joint, as stated", load, (total or {}).get("unit"), "force", WHOLE)
    called = [glue["name"] or f"adhesive {n}" for n, glue in enumerate(report["adhesives"], start=1)]
    called = [f"{name} (adhesive {n})" if [one.lower() for one in called].count(name.lower()) > 1 else name for n, name in enumerate(called, start=1)]
    change = report.get("temperature")
    for n, glue in enumerate(report["adhesives"], start=1):
        many = len(called) > 1
        state = glue.get("at_load") or {}
        stated = "" if state.get("load") == 0 else "the load stated and "
        bond = _Bond(report, names, (lambda name, n=n: f"adhesive{n}_{name}") if many else (lambda name: name), f", {called[n - 1]}" if many else "",
                     f"under {stated}the temperature change" if change else "under the load stated", ", with the stress of the temperature change in it" if change else "")
        yields = "failure_load" in glue
        _joint_state(rows, bond, state)
        limit = "the load at which the adhesive starts to yield" if yields else "the load at which the adhesive reaches its shear strength"
        _carried(bond, rows, "limit", limit, {"load": glue["elastic_limit_load"], "total": glue["elastic_limit_total"], "reserve": glue["reserve"]}, FLAT)
        if loading == "both":
            rows.add(bond.key("limit_shear"), f"The shear load at which the adhesive {'starts to yield' if yields else 'reaches its shear strength'}, for each unit of width{bond.together}{FLAT}{bond.end}", glue.get("elastic_limit_shear"), force, "load per width", WIDTH, True)
        if glue.get("at_limit"):
            place = glue["at_limit"]["peak_shear"]
            rows.add(bond.key("limit_place"), f"Where the adhesive {'yields' if yields else 'reaches its strength'} first{FLAT}{bond.end}", _joint_place(report, place, names, glue["at_limit"]), None, "place")
        if yields:
            _carried(bond, rows, "failure", "the load at which the adhesive fails", {"load": glue["failure_load"], "total": glue["failure_total"], "reserve": glue.get("failure_reserve")}, FLAT)
        for constants in (glue.get("equations") or {}).get("constants", []):
            step = f" in step {constants['step']}" if len(glue["equations"]["constants"]) > 1 else ""
            rows.add(bond.key(f"step{constants['step']}_exponent"), f"Shear-lag exponent of the bond{step}{bond.end}", constants["lambda"], f"1/{units['length']}", "exponent")
        _joint_breaks(rows, bond, glue)
        _joint_bent(rows, bond, glue, limit)
        _joint_beside(rows, bond)
        _joint_left_out(rows, bond, glue)


def _joint_state(rows: _Rows, bond: _Bond, state: dict) -> None:
    """The joint under one load, held flat: the adhesive's shear stress at its largest, on average and at each end, and each part's own stress."""
    if "peak_shear" not in state:
        return
    report, names, key, end = bond.report, bond.names, bond.key, bond.end
    force, stress, loading = report["units"]["force"], report["units"]["stress"], report.get("loading", "load")
    if state["load"]:
        said = bond.says("load for each unit of width, as stated")
        rows.add(key("load"), f"{said[0].upper()}{said[1:]}{end}", state["load"], force, "load per width", WIDTH)
    rows.add(key("shear_load"), f"Shear load for each unit of width, as stated{end}", state.get("shear_load"), force, "load per width", WIDTH)
    if report.get("middle"):
        rows.add(key("load_each_bond"), f"Load each of the two bonds passes, for each unit of width{end}", report.get("load_each"), force, "load per width", WIDTH)
    peak = state["peak_shear"]
    rows.add(key("peak_shear"), f"Largest shear stress in the adhesive {bond.under}, {_joint_place(report, peak, names, state)}{FLAT}{end}", abs(peak["value"]), stress, "stress")
    rows.add(key("peak_place"), f"Where the adhesive's shear stress is largest{FLAT}{end}", _joint_place(report, peak, names, state), None, "place")
    if average := state.get("average"):
        rows.add(key("average_shear"), f"Average shear stress in the adhesive over the whole bond{end}", average["shear"], stress, "stress")
        rows.add(key("peak_over_average"), f"Largest shear stress in the adhesive over its average{FLAT}{end}", average["times"], None, "ratio")
    if not report.get("doubler") and state.get("stations"):
        for side, place, out in (("start", state["stations"][0], "load_out"), ("end", state["stations"][-1], "load_in")):
            rows.add(key(f"shear_at_{side}"), f"Shear stress in the adhesive {bond.under}, at the end of the overlap where {_stops(names[out])}{FLAT}{end}", abs(place["shear"]), stress, "stress")
    if strain := state.get("peak_strain"):
        rows.add(key("peak_strain"), f"Largest shear strain in the adhesive {bond.under}{FLAT}{end}", abs(strain["value"]), None, "strain")
    if len(state.get("step_loads", [])) > 1:
        for step in state["step_loads"]:
            said = bond.says("load the bond passes")
            rows.add(key(f"step{step['step']}_load"), f"{said[0].upper()}{said[1:]} in step {step['step']}, for each unit of width{end}", step["load"], force, "load per width", WIDTH)
    for side, own in (state.get("adherend_stress") or {}).items():
        each = "each of " if report.get("middle") and side != report["middle"] else ""
        rows.add(key(f"stress_{side}"), f"Largest {'shear stress, averaged over the thickness,' if loading == 'shear' else 'average stress along the load'} in {each}{names[side]} {bond.under}{FLAT}{end}", own["value"], stress, "stress")


def _breaking(bond: _Bond, side: str, own: dict) -> str:
    """The load a part breaks at, in words: of one stated by its plies the first ply to fail, and past what the adhesive is known to hold only if it does."""
    return f"the load at which {'the first ply of ' if own.get('ply') else ''}{bond.names[side]} {'fails' if own.get('ply') else 'break' if bond.names[side] == OUTER else 'breaks'}{', if the adhesive holds that far' if own.get('past_limit') else ''}"


def _joint_breaks(rows: _Rows, bond: _Bond, glue: dict) -> None:
    """The load each part breaks at with the bond held flat, and what fails first where nothing works the bending."""
    breaks, bent = glue.get("breaks"), (glue.get("bending") or {}).get("worked")
    if not breaks or "adherends" not in breaks:
        return
    for side, own in breaks["adherends"].items():
        _carried(bond, rows, f"break_{side}", _breaking(bond, side, own), own, FLAT)
    if breaks["first"] and not bent:  # peel is not worked either, so this is always of the ways that could be checked
        first = breaks["first"]
        ply = "the first ply of " if (breaks["adherends"].get(first) or {}).get("ply") else ""
        _first(rows, bond, "the adhesive in shear" if first == "adhesive" else f"{ply}{bond.names[first]}", breaks, True, FLAT)


def _first(rows: _Rows, bond: _Bond, what: str, found: dict, some: bool, how: str) -> None:
    rows.add(bond.key("first"), f"What fails first{' of the ways that could be checked' if some else ''}{bond.warm}{how}{bond.end}", what, None, "failure")
    _carried(bond, rows, "first", f"the load at which the joint first fails{', counting only what could be checked' if some else ''}", found, how)


def _joint_bent(rows: _Rows, bond: _Bond, glue: dict, limit: str) -> None:
    """The same joint with the bending from the offset of its two parts: the lower loads, the peel, and what fails first."""
    bent = glue.get("bending") or {}
    if not bent.get("worked"):
        return
    stress, key, end = bond.report["units"]["stress"], bond.key, bond.end
    if state := bent["at_load"]:
        rows.add(key("bent_peak_shear"), f"Largest shear stress in the adhesive {bond.under}{BENT}{end}", state["peak_shear"], stress, "stress")
        rows.add(key("bent_peak_strain"), f"Largest shear strain in the adhesive {bond.under}{BENT}{end}", state["peak_strain"], None, "strain")
        rows.add(key("bent_peel"), f"Largest peel stress in the adhesive {bond.under}{BENT}{end}", state["peel"], stress, "stress")
        for side, name in bond.names.items():
            rows.add(key(f"bent_stress_{side}"), f"Largest stress at the surface of {name} {bond.under}{BENT}{end}", state[side]["surface"], stress, "stress")
    _carried(bond, rows, "bent_limit", limit, bent.get("elastic_limit"), BENT)
    _carried(bond, rows, "bent_failure", "the load at which the adhesive fails", bent.get("failure"), BENT)
    far = lambda own: ", if the adhesive holds that far" if own.get("past_limit") else ""  # noqa: E731
    _carried(bond, rows, "bent_peel", f"the load at which the adhesive reaches its peel strength{far(bent['peel'])}", bent["peel"], BENT)
    for side, own in bent["adherends"].items():
        _carried(bond, rows, f"bent_break_{side}", f"the load at which {bond.names[side]} reaches its strength at its surface{far(own)}", own, BENT)
    if first := bent["first"]:
        some = not bent["peel"]["checked"] or not all(own["checked"] for own in bent["adherends"].values())
        _first(rows, bond, {"adhesive": "the adhesive in shear", "peel": "the adhesive in peel"}.get(first) or bond.names[first], bent, some, BENT)


def _joint_beside(rows: _Rows, bond: _Bond) -> None:
    """Every load that can be carried, and what is left of it, names the lower ones that have to be read with it: its own with the bending counted, and the
    load the joint first fails at, or, where that is not known, the adhesive's limit."""
    held = {row.id: row for row in rows.rows}
    at = lambda name, basis: held.get(f"{rows.prefix}.{bond.key(f'{name}_{basis}')}")  # noqa: E731
    names = ("limit", "failure", "break_load_in", "break_load_out", "bent_limit", "bent_failure", "bent_peel", "bent_break_load_in", "bent_break_load_out", "first")
    least = next((name for name in ("first", "bent_limit", "limit") if at(name, "load")), None)
    for name in names:
        for basis in ("load", "total", "reserve_factor", "margin"):
            if (row := at(name, basis)) is None:
                continue
            lower = [one for other in dict.fromkeys((f"bent_{name}", least)) if other and other != name and (one := at(other, basis)) is not None and abs(at(other, "load").value) < abs(at(name, "load").value) * (1 - 1e-9)]
            what = [held[one] for one in (f"{rows.prefix}.{bond.key('first')}",) if one in held and any(at("first", basis) is one_ for one_ in lower)]
            if lower:
                rows.rows[rows.rows.index(row)] = replace(row, beside=tuple(one.id for one in (*lower, *what)))
    for name in ("peak_shear", "peak_strain", "stress_load_in", "stress_load_out"):  # and a stress held flat, the higher one the bending makes of it
        row, bent = (held.get(f"{rows.prefix}.{bond.key(key)}") for key in (name, f"bent_{name}"))
        if row and bent and bent.value > row.value * (1 + 1e-9):
            rows.rows[rows.rows.index(row)] = replace(row, beside=(bent.id,))


def _joint_left_out(rows: _Rows, bond: _Bond, glue: dict) -> None:
    """What this adhesive's answer does not check, and what it takes for granted: said with every load it carries."""
    report, names, end = bond.report, bond.names, bond.end
    bent, breaks, loading = glue.get("bending") or {"worked": False}, glue.get("breaks") or {}, report.get("loading", "load")
    out, taken = rows.not_checked, rows.assumptions
    if glue["elastic_limit_load"] is None and "temperature" not in glue:
        out.append(f"the adhesive in shear, as its strength is not stated{end}")
    if loading == "shear":
        out.append(f"{names['load_in']} and {names['load_out']} failing, which is not worked under a shear load")
    elif breaks.get("not_worked"):
        out.append("whether either part breaks, which is not worked where the temperature change alone takes the adhesive past its limit")
    else:
        sides = breaks.get("adherends") or {}
        if none := [names[side] for side in names if not (sides.get(side) or {}).get("checked")]:
            out.append(f"{' and '.join(none)} breaking, as no strength is stated for {'them' if len(none) > 1 or none == [OUTER] else 'it'}")
        out += [f"whether {names[side]} fails the other way, where the temperature change pushes or pulls it against the load" for side, own in sides.items() if own.get("other_sign_unchecked")]
        if any(own.get("ply") for own in sides.values()) or report.get("plies"):
            out.append("plies that part from each other beside the bond")
    if bent["worked"]:
        if not bent["peel"]["checked"]:
            out.append(f"peel of the adhesive, {'which is not worked for one so soft' if bent['peel'].get('why') == 'soft' else 'as its peel strength is not stated'}{end}")
        if not bent["tensile_modulus"]["stated"]:
            taken.append(f"The adhesive's tensile modulus is not stated, so {bent['tensile_modulus']['value']:.4g} {report['units']['stress']}, three times its shear modulus, is taken for its peel{end}.")
        for side, own in bent["free_length"].items():
            if not own["stated"]:
                taken.append(f"With the bending counted, {names[side]} is taken to run on at least {own['at_least']:.3g} {report['units']['length']} outside the bond, as its length there is not stated{end}.")
    elif loading == "load":
        why = bent.get("why")
        out.append("peel at the ends of the bonds" if why == "double" else f"the bending from the offset of the two parts, and peel, which are not worked for {_NOT_BENT.get(why, 'this joint')}: each lowers what the joint carries")
    else:
        out.append("peel at the ends of the bond")
    pushed = [(report["total"] or {}).get("load"), (glue.get("at_load") or {}).get("load"), -1.0 if breaks.get("direction") == "compression" else None]
    if loading != "shear" and any(one is not None and one < 0 for one in pushed):
        out.append("buckling")
    out.append("fatigue and moisture")
    if "transverse" in glue:
        taken.append("The adhesive shears, and a part of each of the two parts' thickness with it (shear lag).")
    else:
        taken.append("The adhesive alone shears and the two parts only stretch along the load, each alike through its thickness (shear lag)." if loading == "load" else "The adhesive and the two parts are taken as elastic, each part alike through its thickness (shear lag).")
    taken.append(f"The adhesive is elastic up to its shear strength, and strains on at that stress up to the plastic strain stated{end}." if "failure_load" in glue else f"The adhesive is taken as elastic, and as failing where it first reaches its shear strength{end}.")
    if report.get("middle"):
        taken.append("The two outer parts are taken as alike, so each of the two bonds passes half of the load.")


# ------------------------------------------------------------------------------------------------------------------------ a bolted joint


def _halved(rows: _Rows, half: bool, key: str, name: str, value: float | None, unit: str, kind: str, of: str, carries: bool = False, tail: str = "") -> None:
    """A load, and where the report counts its loads on half of the joint, that one and the whole's, twice it, each by its own name."""
    if value is None or not half:
        rows.add(key, name + tail, value, unit, kind, of, carries)
        return
    rows.add(f"{key}_half", f"{name.replace(', on the whole joint', '')}, on half of the joint{tail}", value, unit, kind, {WHOLE: HALF, BOLT: HALF_BOLT, WIDTH: HALF_WIDTH}[of], carries)
    rows.add(key, f"{name}{'' if ', on the whole joint' in name else ', counting both halves of the joint'}{tail}", 2 * value, unit, kind, of, carries)


def _left_open(asks: list[str]) -> str:
    """The bolts' strength in shear, or a plate's in bearing, that is not stated: a load found without it is no more than the most there can be."""
    out = ["the bolts' shear is not checked, as their shear strength is not stated"] if "the bolts' shear strength" in asks else []
    for one in asks:
        if one.startswith("the bearing strength of "):
            out.append(f"bearing in {one.removeprefix('the bearing strength of ')} is not checked, as no bearing strength is stated for {'them' if ' and ' in one or 'both ' in one else 'it'}")
    return "; ".join(out)


def _opened(rows: _Rows, words: str, keys: tuple[str, ...]) -> None:
    """The rows of these keys with what is left open on their own line."""
    if words:
        rows.rows = [replace(row, name=f"{row.name}; {words}", open=words) if row.id.partition(".")[2].startswith(keys) else row for row in rows.rows]


def _bolted(report: dict, rows: _Rows) -> None:
    units, at, safety, half = report["units"], report["at"], report.get("safety"), bool(report.get("half"))
    stress, force, per = units["stress"], units["force"], units["load"]
    opened = report["strip"]["width"] is None  # no width stated: every load of the report is then a force on the whole joint
    on_all = lambda found: found["load"] if opened else found.get("force")  # noqa: E731
    on_width = lambda found: None if opened else found["load"]  # noqa: E731
    applied = bool(at) and at["what"] == "applied"
    when = "under the load stated" if applied else "at the load the first check fails at"
    one = len(report["rows"]) == 1
    names = _apart(report["names"], {"inner": "the one the load comes in through", "outer": "the one the load leaves through"} if report["shear"] != "double" else {"inner": "the middle one", "outer": "each outer one"})
    averaged = report.get("averaged") or []

    def said(found: dict) -> str:
        side = found["member"]
        return found["words"] if not side else found["words"].replace(report["names"][side], names[side])

    if at and applied:
        if half:
            rows.add("load_total_half", "Load on half of the joint, as stated", on_all(at), force, "force", HALF)
            rows.add("load_total", "Load on the whole joint, twice the one stated on half of it", None if on_all(at) is None else 2 * on_all(at), force, "force", WHOLE)
        else:
            rows.add("load_total", "Load on the whole joint, as stated", on_all(at), force, "force", WHOLE)
        _halved(rows, half, "load", "Load for each unit of width", on_width(at), per, "load per width", WIDTH)
    for check in report["checks"]:
        key, what = f"{check['mode']}_{check['member']}" if check["member"] else check["mode"], said(check)
        if check["mode"] == "net_section" and report["names"][check["member"]] in averaged:
            what += ", worked at its average stress as in a metal that yields at the holes (a composite fails at less)"
        _halved(rows, half, f"{key}_total", f"Load that causes {what}, on the whole joint", on_all(check), force, "force", WHOLE, True)
        _halved(rows, half, f"{key}_load", f"Load that causes {what}, for each unit of width", on_width(check), per, "load per width", WIDTH, True)
        _halved(rows, half, f"{key}_per_bolt", f"Load one bolt can carry for {what}", check.get("bolt"), force, "force", BOLT, True, ", with no factor of safety counted")
        if "stress" in check:
            rows.add(f"{key}_stress", f"Largest stress for {what}, under the load stated", check["stress"], stress, "stress")
        if safety is None and "margin" in check:
            rows.add(f"{key}_reserve_factor", f"Reserve factor for {what}, with no factor of safety counted", check["margin"] + 1, None, "ratio", None, True)
            rows.add(f"{key}_margin", f"Margin of safety for {what}, with no factor of safety counted", check["margin"], None, "margin", None, True)
        elif safety and "margin" in check:  # only the one with the factor stated is on offer, so it is used once and never dropped
            counted = (check["margin"] + 1) / safety["factor"]
            rows.add(f"{key}_reserve_factor", f"Reserve factor for {what}, with the factor of {safety['factor']:g} counted", counted, None, "ratio", None, True)
            rows.add(f"{key}_margin", f"Margin of safety for {what}, with the factor of {safety['factor']:g} counted", counted - 1, None, "margin", None, True)
    if first := report["failure"]:
        some = report.get("at_most")
        only = ", counting only what could be checked" if some else ""
        total = on_all(first)
        rows.add("first", f"What fails first{' of the ways that could be checked' if some else ''}", said(first), None, "failure")
        _halved(rows, half, "first_total", f"Load at which the joint first fails{only}, on the whole joint", total, force, "force", WHOLE, True)
        _halved(rows, half, "first_load", f"Load at which the joint first fails{only}, for each unit of width", on_width(first), per, "load per width", WIDTH, True)
        if safety:
            by = f"Load allowed with the factor of {safety['factor']:g} counted{only}"
            _halved(rows, half, "allowed_load", f"{by}, for each unit of width", None if opened else safety["allows"], per, "load per width", WIDTH, True)
            _halved(rows, half, "allowed_total", f"{by}, on the whole joint", None if total is None else total / safety["factor"], force, "force", WHOLE, True)
        _opened(rows, _left_open(report["asks"]), ("first", "allowed_"))
    for row in report["rows"]:
        n = row["row"]
        key, of = ("", "") if one else (f"row{n}_", f" in row {n}")
        if not one:
            rows.add(f"{key}share", f"Share of the load{of}", row["share"], None, "share")
        _halved(rows, half, f"{key}bolt_load", f"Load on one bolt{of}, {when}", row.get("bolt_load"), force, "force", BOLT)
        rows.add(f"{key}bolt_shear", f"Shear stress in one bolt{of}, {when}", row.get("bolt_shear"), stress, "stress")
        for side, name in names.items():
            if own := row.get(side):
                rows.add(f"{key}{side}_bearing", f"Bearing stress in {name}{of}, {when}", own["bearing"], stress, "stress")
                rows.add(f"{key}{side}_net", f"Average stress across the holes in {name}{of}, {when}", own.get("average"), stress, "stress")
                rows.add(f"{key}{side}_peak", f"Peak stress at the hole's edge in {name}{of}, {when}", own.get("peak"), stress, "stress")
    rows.not_checked += report["not_checked"]
    if averaged:
        rows.not_checked.append(f"the peak of stress at the holes of {' and '.join(names[side] for side in names if report['names'][side] in averaged)}, which a composite does not even out")
    rows.assumptions += report["assumptions"]


def _one_bolt(found: dict, rows: _Rows) -> None:
    """What one bolt carries, where nobody has said how many there are (`one_bolt`): never a load on the joint, a margin or what fails first in it."""
    force, half = found["units"]["force"], bool(found.get("half"))
    for check in found["checks"]:
        key = f"{check['mode']}_{check['member']}" if check["member"] else check["mode"]
        _halved(rows, half, f"{key}_per_bolt", f"Load one bolt can carry for {check['words']}", check["force"], force, "force", BOLT, True, ", with no factor of safety counted")
    if least := found["least"]:
        some = ", counting only what could be checked" if found["at_most"] else ""
        _halved(rows, half, "least_per_bolt", f"Least load one bolt can carry{some}", least["force"], force, "force", BOLT, True, ", with tension across the holes not checked and no factor of safety counted")
        rows.add("least_by", f"What limits the load on one bolt{some}", least["words"], None, "failure")
        _opened(rows, _left_open(found["asks"]), ("least_",))
    rows.not_checked += [*found["not_checked"], *found["joint_only"]]
    rows.assumptions += found["assumptions"]


# -------------------------------------------------------------------------------------------------------------------------- a laminate

CRITERIA = {"max_stress": "maximum stress", "max_strain": "maximum strain", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu"}
X, Y = "along the 0° direction, x", "along the 90° direction, y"  # by the plies' own angles: a load may be along either, or both
_ALONG = (("x", X), ("y", Y))
_LOADS = (("", "Load for each unit of width", X), ("_y", "Load for each unit of width", Y), ("_shear", "Shear load for each unit of width", "in the laminate's plane"),
          ("_mx", "Moment for each unit of width", "that bends it along x"), ("_my", "Moment for each unit of width", "that bends it along y"), ("_mxy", "Moment for each unit of width", "that twists it"))
_STRESSES = (("", "Average stress on the laminate", X), ("_y", "Average stress on the laminate", Y), ("_shear", "Average shear stress on the laminate", "in its plane"))
TOGETHER = ", with everything stated growing together"


def _parts(values: list | None) -> list[int]:
    """Which of a load's parts there are."""
    sizes = [abs(value or 0.0) for value in values or []]
    return [n for n, size in enumerate(sizes) if size > 1e-9 * max(sizes)]


def _beside_hole(report: dict) -> str:
    """Which section the plies' own stresses and strains are of, where there is a hole."""
    return "" if not report["hole_size"] else ", in the section beside the hole, without the peak at its edge" if report["given"] == "net" else ", away from the hole"


def _plies(report: dict, rows: _Rows) -> None:
    units, constants = report["units"], report["constants"]
    stress = units["stress"]
    for key, name in (("Ex", f"Laminate modulus {X} (Ex)"), ("Ey", f"Laminate modulus {Y} (Ey)"), ("Gxy", "Laminate shear modulus, Gxy"), ("bending_Ex", f"Laminate bending modulus {X}")):
        rows.add(key, name, constants[key], units["modulus"], "modulus")
    for key, name in (("nu_xy", f"Laminate Poisson's ratio, stretched {X} (nu_xy)"), ("nu_yx", f"Laminate Poisson's ratio, stretched {Y} (nu_yx)")):
        rows.add(key, name, constants[key], None, "ratio")
    for n, (axis, way) in enumerate(_ALONG):
        rows.add(f"expansion_{axis}", f"Laminate thermal expansion {way}", (constants.get("expansion") or [None, None])[n], units["alpha"], "expansion")
    if "thickness" not in report["unstated"]:
        rows.add("thickness", "Laminate thickness", report["thickness"], units["length"], "length")
    for key, block in report["matrices"].items():
        if key in ("A", "B", "D"):
            for i, line in enumerate(block or []):
                for j, value in enumerate(line or []):
                    if j >= i:
                        rows.add(f"{key}{'126'[i]}{'126'[j]}", f"Laminate stiffness {key}{'126'[i]}{'126'[j]}", value, units[key], "matrix")
    net, holed = report["section"] and report["section"].get("net"), bool(report["hole_size"])
    if section := report["section"]:
        over = "" if not holed else ", over the width left beside the hole" if report["given"] == "net" and net is None else ", over the full width"
        rows.add("section_gross", f"Average stress {X}{over}", section["gross"], stress, "stress")
        rows.add("section_net", f"Average stress {X}, over the width left beside the hole", net, stress, "stress")
        if not holed:
            for n in (1, 2):
                if (report["stress"] or [None] * 3)[n]:
                    rows.add(f"section{_STRESSES[n][0]}", f"{_STRESSES[n][1].replace(' on the laminate', '')} {_STRESSES[n][2]}", report["stress"][n], stress, "stress")
    unwarmed = bool(report["temperature_change"]) and not constants.get("expansion")  # a change stated with no expansions: its stress is in nothing the report holds
    unloaded = bool(report["way"]) and report["stress"] is None  # a load stated that the laminate still asks about: the strains and the plies' stresses are then the temperature's alone
    if (strain := report["strain"]) and not unwarmed and not unloaded:
        where = _beside_hole(report)
        for n, (axis, way) in enumerate(_ALONG):
            rows.add(f"strain_{axis}", f"Laminate strain {way}{where}", (strain["eps"] or [None] * 3)[n], None, "strain")
        rows.add("strain_shear", f"Laminate shear strain{where}", (strain["eps"] or [None] * 3)[2], None, "strain")
        rows.add("stretch", "How much the length stated stretches", strain["stretch"], units["length"], "length")
    if unloaded and not unwarmed:
        rows.not_checked.append("the load stated, which is in no result here, as which way it acts, or the width it is on, is not stated: no strain, no stress in a ply and no failure is given")
    elif unwarmed:
        rows.not_checked.append("the plies' own stresses and strains and the loads at which the laminate fails, as the temperature change stresses the plies and their expansion along and across the fibres is not stated" + ("; the load stated is in no result here either" if unloaded else ""))
    else:
        _ply_stresses(report, rows)
    if not unwarmed and not unloaded and (held := [words for key, words in (("strength", "the load at which the first ply fails"), ("last", "the most the laminate carries after its first ply has failed")) if not report[key]]):
        rows.not_checked.append(f"{' and '.join(held)}, as not every value needed for {'them' if len(held) > 1 else 'it'} is stated")
    _plies_strength(report | {"strength": None, "last": None} if unwarmed or unloaded else report, rows)
    if hole := report["hole"]:
        rows.add("hole_wide", f"Peak stress at the hole's edge over the average stress, pulled {X}, in a very wide plate", hole["wide"], None, "ratio")
        rows.add("hole_strip", f"Peak stress at the hole's edge over the average over the full width, pulled {X}, corrected for the width", hole["strip"], None, "ratio")
    rows.not_checked += report["not_checked"]
    rows.assumptions += report["assumptions"]


def _ply_stresses(report: dict, rows: _Rows) -> None:
    """Each angle's stresses along and across its fibres and in shear: by angle where a ply's two faces are alike and so are all plies at that angle, else
    by ply and face."""
    stress, seen = report["units"]["stress"], set()
    plies = report["plies"] or []
    where = _beside_hole(report) + (", with the stress of the temperature change in it" if report["temperature_change"] else "")
    parts = (("fibre", "Stress along the fibres"), ("across", "Stress across the fibres"), ("shear", "Shear stress"))
    for ply in plies:
        if report["even"] and ply["angle"] in seen:
            continue
        seen.add(ply["angle"])
        for f, face in enumerate(ply["faces"][:1] if report["even"] else ply["faces"]):
            key = f"ply{ply['angle']:g}" if report["even"] else f"ply{ply['n']}_{('bottom', 'top')[f]}"
            of = f"the {ply['angle']:g}° plies" if report["even"] else f"ply {ply['n']} ({ply['angle']:g}°), {('bottom', 'top')[f]} face"
            for n, (part, name) in enumerate(parts):
                rows.add(f"{key}_{part}", f"{name} in {of}{where}", (face["stress_12"] or [None] * 3)[n], stress, "stress")
                rows.add(f"{key}_{part}_strain", f"{name.replace('Shear stress', 'Shear strain').replace('Stress', 'Strain')} in {of}{where}", (face["strain_12"] or [None] * 3)[n], None, "strain")


def _plies_strength(report: dict, rows: _Rows) -> None:
    """The first ply to fail and the load it fails at, by the criterion asked for and beside it by the others; and the most carried after it. Each part of a load
    that has several is a row of its own, and says that they grow together."""
    units, found, holed = report["units"], report["strength"], bool(report["hole_size"])
    stress, force = units["stress"], units["force"]
    netted = bool(found) and found["section"] == "net"
    over = ", over the full width" if holed else ""
    beside = ", over the width left beside the hole" if netted else ""
    bare = "" if not holed else ", with the hole not counted" if report["width"] is None and report["given"] != "net" else ", with the peak at the hole's edge not counted"
    warm = ", with the stress of the temperature change in it" if report["temperature_change"] else ""
    several = found and len(_parts(found["load"])) > 1

    def failing(key: str, what: str, by: str, load: list | None, mean: list | None, gross: list | None, total: float | None) -> None:
        """A load the laminate carries, in all its parts and as a total, and the average stress it makes."""
        parts = _parts(load)
        grow = TOGETHER if len(parts) > 1 else ""
        rows.add(f"{key}_total", f"Load {what}{by}, on the whole width", total, force, "force", WHOLE, True)
        for n in parts:
            end, name, way = _LOADS[n]
            rows.add(f"{key}_load{end}", f"{name} {way}, {what}{by}{grow}{over}", load[n], units["N"] if n < 3 else units["M"], "load per width" if n < 3 else "moment", WIDTH, True)
        for values, tail, where in ((mean, "stress_net", beside), (gross, "stress", over)):
            for n in _parts(values):
                end, name, way = _STRESSES[n]
                rows.add(f"{key}_{tail}{end}", f"{name} {way}, {what}{by}{grow}{where}", values[n], stress, "stress", None, True)

    if found:
        only = bare + (", counting only the strengths stated" if found["unstated"] else "") + warm  # plies are loaded towards one that is not
        by = f" by {CRITERIA[found['criterion']]}{only}"
        angles = [found["angle"], *(found["also"] or [])]
        rows.add("first", f"First ply to fail,{by}", f"the {' and '.join(f'{angle:g}°' for angle in angles)} plies, in {found['mode']}", None, "failure")
        failing("first", "at which the first ply fails", f",{by}", found["load"], found["stress"] if netted else None, found["gross_stress"], found["force"])
        rows.add("first_strain", f"Laminate strain {X}, when the first ply fails,{by}", (found["strain"] or [None])[0], None, "strain", None, True)
        counted = f"with the factor of {found['factor']:g} counted" if found["factor"] and found["factor"] != 1 else "with no factor of safety counted"
        if found["ratio"] is not None:
            rows.add("first_reserve_factor", f"Reserve factor on the first ply's failure,{by}, {counted}", found["ratio"] / (found["factor"] or 1.0), None, "ratio", None, True)
        rows.add("first_margin", f"Margin of safety on the first ply's failure,{by}, {counted}", found["margin"], None, "margin", None, True)
        if counted.startswith("with no"):  # with a factor stated only the margin that counts it is on offer
            rows.add("index", f"Failure index under the load stated,{by}, 1 at failure, {counted}", found["index"], None, "index", None, True)
        for angle in found["by_angle"] or []:
            if angle and None not in (angle["angle"], angle["stress"]):
                rows.add(f"ply{angle['angle']:g}_fails", f"Average stress on the laminate {X}, at which the {angle['angle']:g}° plies would fail,{by}{TOGETHER if several else ''}{beside}", angle["stress"], stress, "stress", None, True)
        for other in found["others"] or []:
            if other and other["angle"] is not None:
                failing(other["criterion"], "at which the first ply fails", f", by {CRITERIA[other['criterion']]}{only}", other["load"], other["stress"] if netted else None, None if netted else other["stress"], other["force"])
    if last := report["last"]:
        only = bare + (", counting only the strengths stated" if last["unstated"] else "") + (", with the stress of the temperature change left out" if warm else "")
        what = "that is the most carried after the first ply has failed" if last["after_first"] else "that is the most carried, which is where the first ply fails"
        failing("last", what, only, last["load"], None, None, last["force"])


KINDS: dict[str, Callable[[dict, _Rows], None]] = {"bonded_joint": _joint, "bolted_joint": _bolted, "one_bolt": _one_bolt, "laminate": _plies}


def results_of(kind: str, report: dict, prefix: str) -> Results:
    """A solver's report as named rows, their ids beginning with `prefix` ("s1"), with what it does not check and what it assumes. Two rows of one name are
    an error: a reader could not tell them apart."""
    made = _Rows(prefix)
    KINDS[kind](report, made)
    for what in ("id", "name"):
        held = [getattr(row, what) for row in made.rows]
        if alike := {one for one in held if held.count(one) > 1}:
            raise ValueError(f"Two results have one {what}: {'; '.join(sorted(alike))}")
    return Results(made.rows, list(dict.fromkeys(made.not_checked)), list(dict.fromkeys(made.assumptions)))


__all__ = ["BOLT", "CRITERIA", "HALF", "HALF_BOLT", "KINDS", "Results", "Row", "WHOLE", "WIDTH", "results_of"]
