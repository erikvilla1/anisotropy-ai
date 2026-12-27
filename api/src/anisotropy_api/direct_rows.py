"""What one of the hand-worked solvers gave, as named rows (ADR-0248): each a number or a word with its own name, its unit and what it is of.

The direct route's AI never copies a number. It points at a row by its id, and code writes the row's name, value and unit into the reply, so a right
number cannot stand under another's name: the load on the whole joint, on one bolt and on each unit of width are three rows with three names. A
report's value that has no row here is not on offer, and the reply says that part is not calculated.

`rows_of` takes the engine's report (`joint_report`, `bolted_report`, `one_bolt`, `plies_report`) and computes nothing: every value is one the report holds.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

WHOLE, BOLT, WIDTH = "the whole joint", "one bolt", "each unit of width"  # what a load is on
OUTER = "the outer parts"  # the two outside parts of a double lap, one name for both


@dataclass(frozen=True)
class Row:
    """One result: `id` as the AI names it, `name` as the reader sees it, `value` a number or a word, `unit` None for a plain number or a word, `of`
    what a load is on, and `kind`, the quantity it is."""

    id: str
    name: str
    value: float | str
    unit: str | None
    kind: str
    of: str | None = None

    def shown(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value is not None}


class _Rows:
    def __init__(self, prefix: str):
        self.prefix, self.rows = prefix, []

    def add(self, key: str, name: str, value: Any, unit: str | None, kind: str, of: str | None = None) -> None:
        """A row, where the report holds a value for it."""
        if value is None or isinstance(value, bool):
            return
        self.rows.append(Row(f"{self.prefix}.{key}", name, value if isinstance(value, str) else float(value), unit, kind, of))


# ------------------------------------------------------------------------------------------------------------------------ a bonded joint


def _stops(name: str) -> str:
    return f"{name} stop" if name == OUTER else f"{name} stops"


def _joint_place(report: dict, place: dict, names: dict[str, str]) -> str:
    """Where along the bond, in words: the end where one part stops, or how far along."""
    length, x, tiny = report["length"], place["x"], 1e-9 * report["length"]
    if not report.get("doubler"):
        if abs(x) <= tiny:
            return f"at the end of the overlap where {_stops(names['load_out'])}"
        if abs(x - length) <= tiny:
            return f"at the end of the overlap where {_stops(names['load_in'])}"
    return f"{place['at']:.6g} {report['units']['length']} along the bond, in step {place['step']}"


def _reserve(rows: _Rows, key: str, against: str, found: dict | None) -> None:
    if found:
        rows.add(f"{key}_reserve_factor", f"Reserve factor: {against} over the load stated, with no factor of safety counted", found["factor"], None, "ratio")
        rows.add(f"{key}_margin", f"Margin of safety on {against}, with no factor of safety counted", found["margin"], None, "margin")


def _joint(report: dict, rows: _Rows) -> None:
    units, total = report["units"], report["total"]
    middle = report.get("middle")
    words = {"load_in": "the part the load comes in through", "load_out": "the part the load leaves through"}
    if middle:
        words = {side: "the middle part" if side == middle else OUTER for side in words}
    names = {side: report["adherends"].get(side) or words[side] for side in words}
    force = units["force"]
    if stiffness := report.get("stiffness"):
        for side in names:
            both = ", both together" if middle and side != middle else ""
            rows.add(f"stiffness_{side}", f"Stiffness of {names[side]}{both}, modulus times thickness", stiffness[side], force, "stiffness", WIDTH)
        rows.add("stiffness_ratio", f"Stiffness of {names['load_out']} over that of {names['load_in']}", stiffness["ratio"], None, "ratio")
    rows.add("load_total", "Load on the whole joint, as stated", (total or {}).get("load"), (total or {}).get("unit"), "force", WHOLE)
    for n, glue in enumerate(report["adhesives"], start=1):
        many = len(report["adhesives"]) > 1
        called = glue["name"] or f"adhesive {n}"
        key = lambda name, n=n, many=many: f"adhesive{n}_{name}" if many else name  # noqa: E731
        end = f", {called}" if many else ""
        _joint_state(report, rows, glue.get("at_load"), names, key, end, "under the load stated")
        yields = "failure_load" in glue
        limit = "the load at which the adhesive starts to yield" if yields else "the load at which the adhesive reaches its shear strength"
        rows.add(key("limit_load"), f"{limit[0].upper()}{limit[1:]}, for each unit of width{end}", glue["elastic_limit_load"], force, "load per width", WIDTH)
        rows.add(key("limit_total"), f"{limit[0].upper()}{limit[1:]}, on the whole joint{end}", glue["elastic_limit_total"], (total or {}).get("unit"), "force", WHOLE)
        _reserve(rows, key("limit"), limit + end, glue["reserve"])
        if glue.get("at_limit"):
            place = glue["at_limit"]["peak_shear"]
            rows.add(key("limit_place"), f"Where the adhesive {'yields' if yields else 'reaches its strength'} first{end}", _joint_place(report, place, names), None, "place")
        if yields:
            what = "the load at which the adhesive fails"
            rows.add(key("failure_load"), f"The load at which the adhesive fails, for each unit of width{end}", glue["failure_load"], force, "load per width", WIDTH)
            rows.add(key("failure_total"), f"The load at which the adhesive fails, on the whole joint{end}", glue["failure_total"], (total or {}).get("unit"), "force", WHOLE)
            _reserve(rows, key("failure"), what + end, glue.get("failure_reserve"))
        for constants in (glue.get("equations") or {}).get("constants", []):
            step = f" in step {constants['step']}" if len(glue["equations"]["constants"]) > 1 else ""
            rows.add(key(f"step{constants['step']}_exponent"), f"Shear-lag exponent of the bond{step}{end}", constants["lambda"], f"1/{units['length']}", "exponent")
        _joint_breaks(report, rows, glue.get("breaks"), names, key, end)


def _joint_state(report: dict, rows: _Rows, state: dict | None, names: dict[str, str], key: Callable[[str], str], end: str, when: str) -> None:
    """The joint under one load: the adhesive's shear stress at its largest, on average and at each end, and each part's own stress."""
    if not state or "peak_shear" not in state:
        return
    units = report["units"]
    force, stress = units["force"], units["stress"]
    rows.add(key("load"), f"Load for each unit of width, as stated{end}", state["load"], force, "load per width", WIDTH)
    if report.get("middle"):
        rows.add(key("load_each_bond"), f"Load each of the two bonds passes, for each unit of width{end}", report.get("load_each"), force, "load per width", WIDTH)
    peak = state["peak_shear"]
    rows.add(key("peak_shear"), f"Largest shear stress in the adhesive {when}, {_joint_place(report, peak, names)}{end}", abs(peak["value"]), stress, "stress")
    rows.add(key("peak_place"), f"Where the adhesive's shear stress is largest{end}", _joint_place(report, peak, names), None, "place")
    if average := state.get("average"):
        rows.add(key("average_shear"), f"Average shear stress in the adhesive over the whole bond{end}", average["shear"], stress, "stress")
        rows.add(key("peak_over_average"), f"Largest shear stress in the adhesive over its average{end}", average["times"], None, "ratio")
    if not report.get("doubler") and state.get("stations"):
        for side, place in (("start", state["stations"][0]), ("end", state["stations"][-1])):
            rows.add(key(f"shear_at_{side}"), f"Shear stress in the adhesive {_joint_place(report, place, names)}{end}", abs(place["shear"]), stress, "stress")
    if strain := state.get("peak_strain"):
        rows.add(key("peak_strain"), f"Largest shear strain in the adhesive{end}", abs(strain["value"]), None, "strain")
    if len(state.get("step_loads", [])) > 1:
        for step in state["step_loads"]:
            rows.add(key(f"step{step['step']}_load"), f"Load the bond passes in step {step['step']}, for each unit of width{end}", step["load"], force, "load per width", WIDTH)
    for side, own in (state.get("adherend_stress") or {}).items():
        each = "each of " if report.get("middle") and side != report["middle"] else ""
        rows.add(key(f"stress_{side}"), f"Largest average stress along the load in {each}{names[side]}{end}", own["value"], stress, "stress")


def _joint_breaks(report: dict, rows: _Rows, breaks: dict | None, names: dict[str, str], key: Callable[[str], str], end: str) -> None:
    """What fails first, and the load each part breaks at."""
    if not breaks or "adherends" not in breaks:
        return
    force, total = report["units"]["force"], (report["total"] or {}).get("unit")
    for side, own in breaks["adherends"].items():
        if own.get("load") is not None:
            rows.add(key(f"break_{side}_load"), f"The load at which {names[side]} breaks, for each unit of width{end}", own["load"], force, "load per width", WIDTH)
            rows.add(key(f"break_{side}_total"), f"The load at which {names[side]} breaks, on the whole joint{end}", own["total"], total, "force", WHOLE)
    unchecked = [names[side] for side, own in breaks["adherends"].items() if not own["checked"]]
    if breaks["first"] and not unchecked:
        rows.add(key("first"), f"What fails first{end}", "the adhesive" if breaks["first"] == "adhesive" else names[breaks["first"]], None, "failure")
        rows.add(key("first_load"), f"The load at which the joint first fails, for each unit of width{end}", breaks["load"], force, "load per width", WIDTH)
        rows.add(key("first_total"), f"The load at which the joint first fails, on the whole joint{end}", breaks["total"], total, "force", WHOLE)


# ------------------------------------------------------------------------------------------------------------------------ a bolted joint


def _bolted(report: dict, rows: _Rows) -> None:
    units, at, safety = report["units"], report["at"], report.get("safety")
    stress, force, per = units["stress"], units["force"], units["load"]
    opened, half = report["strip"]["width"] is None, ", on half of the joint" if report.get("half") else ""
    applied = bool(at) and at["what"] == "applied"
    when = "under the load stated" if applied else "at the load the first check fails at"
    one = len(report["rows"]) == 1
    if at and applied:
        rows.add("load_total", f"Load on the whole joint, as stated{half}", at.get("force"), force, "force", WHOLE)
        rows.add("load", f"Load for each unit of width{half}", None if opened else at["load"], per, "load per width", WIDTH)
    for check in report["checks"]:
        key, what = f"{check['mode']}_{check['member']}" if check["member"] else check["mode"], check["words"]
        rows.add(f"{key}_total", f"Load that causes {what}, on the whole joint{half}", check.get("force"), force, "force", WHOLE)
        rows.add(f"{key}_load", f"Load that causes {what}, for each unit of width{half}", None if opened else check["load"], per, "load per width", WIDTH)
        rows.add(f"{key}_per_bolt", f"Load one bolt can carry for {what}{half}", check.get("bolt"), force, "force", BOLT)
        if "stress" in check:
            rows.add(f"{key}_stress", f"Largest stress for {what}, under the load stated", check["stress"], stress, "stress")
        if safety is None and "margin" in check:
            rows.add(f"{key}_reserve_factor", f"Reserve factor for {what}, with no factor of safety counted", check["margin"] + 1, None, "ratio")
            rows.add(f"{key}_margin", f"Margin of safety for {what}, with no factor of safety counted", check["margin"], None, "margin")
        elif safety and "margin" in check:  # only the one with the factor stated is on offer, so it is used once and never dropped
            counted = (check["margin"] + 1) / safety["factor"]
            rows.add(f"{key}_reserve_factor", f"Reserve factor for {what}, with the factor of {safety['factor']:g} counted", counted, None, "ratio")
            rows.add(f"{key}_margin", f"Margin of safety for {what}, with the factor of {safety['factor']:g} counted", counted - 1, None, "margin")
    if first := report["failure"]:
        some = " of the ways that could be checked" if report.get("at_most") else ""
        total = first.get("force")
        rows.add("first", f"What fails first{some}", first["words"], None, "failure")
        rows.add("first_total", f"Load at which the joint first fails{', counting only what could be checked' if some else ''}, on the whole joint{half}", total, force, "force", WHOLE)
        rows.add("first_load", f"Load at which the joint first fails{', counting only what could be checked' if some else ''}, for each unit of width{half}", None if opened else first["load"], per, "load per width", WIDTH)
        if safety and not opened:
            rows.add("allowed_load", f"Load allowed with the factor of {safety['factor']:g}, for each unit of width{half}", safety["allows"], per, "load per width", WIDTH)
        if safety and total is not None:
            rows.add("allowed_total", f"Load allowed on the whole joint with the factor of {safety['factor']:g}{half}", total / safety["factor"], force, "force", WHOLE)
    for row in report["rows"]:
        n = row["row"]
        key, of = ("", "") if one else (f"row{n}_", f" in row {n}")
        if not one:
            rows.add(f"{key}share", f"Share of the load{of}", row["share"], None, "share")
        rows.add(f"{key}bolt_load", f"Load on one bolt{of}, {when}{half}", row.get("bolt_load"), force, "force", BOLT)
        rows.add(f"{key}bolt_shear", f"Shear stress in one bolt{of}, {when}", row.get("bolt_shear"), stress, "stress")
        for side, name in report["names"].items():
            if own := row.get(side):
                rows.add(f"{key}{side}_bearing", f"Bearing stress in {name}{of}, {when}", own["bearing"], stress, "stress")
                rows.add(f"{key}{side}_net", f"Average stress across the holes in {name}{of}, {when}", own.get("average"), stress, "stress")
                rows.add(f"{key}{side}_peak", f"Peak stress at the hole's edge in {name}{of}, {when}", own.get("peak"), stress, "stress")


def _one_bolt(found: dict, rows: _Rows) -> None:
    """What one bolt carries, where nobody has said how many there are (`one_bolt`): never a load on the joint, a margin or what fails first in it."""
    force, half = found["units"]["force"], ", on half of the joint" if found.get("half") else ""
    for check in found["checks"]:
        key = f"{check['mode']}_{check['member']}" if check["member"] else check["mode"]
        rows.add(f"{key}_per_bolt", f"Load one bolt can carry for {check['words']}, with no factor of safety counted{half}", check["force"], force, "force", BOLT)
    if least := found["least"]:
        some = ", counting only what could be checked" if found["at_most"] else ""
        rows.add("least_per_bolt", f"Least load one bolt can carry{some}, with tension across the holes not checked and no factor of safety counted{half}", least["force"], force, "force", BOLT)
        rows.add("least_by", f"What limits the load on one bolt{some}", least["words"], None, "failure")


# -------------------------------------------------------------------------------------------------------------------------- a laminate

CRITERIA = {"max_stress": "maximum stress", "max_strain": "maximum strain", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu"}
_ALONG = (("x", "along the load"), ("y", "across the load"))


def _plies(report: dict, rows: _Rows) -> None:
    units, constants = report["units"], report["constants"]
    stress = units["stress"]
    for key, name in (("Ex", "Laminate modulus along the load, Ex"), ("Ey", "Laminate modulus across the load, Ey"), ("Gxy", "Laminate shear modulus, Gxy"), ("bending_Ex", "Laminate bending modulus along the load")):
        rows.add(key, name, constants[key], units["modulus"], "modulus")
    for key, name in (("nu_xy", "Laminate Poisson's ratio, stretched along the load"), ("nu_yx", "Laminate Poisson's ratio, stretched across the load")):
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
    net = report["section"] and report["section"].get("net")
    if section := report["section"]:
        rows.add("section_gross", "Average stress along the load, over the full width" if report["hole_size"] else "Average stress along the load", section["gross"], stress, "stress")
        rows.add("section_net", "Average stress along the load, over the width left beside the hole", net, stress, "stress")
    if strain := report["strain"]:
        for n, (axis, way) in enumerate(_ALONG):
            rows.add(f"strain_{axis}", f"Laminate strain {way}{', in the section beside the hole' if net and report['given'] == 'net' else ''}", (strain["eps"] or [None] * 3)[n], None, "strain")
        rows.add("strain_shear", "Laminate shear strain", (strain["eps"] or [None] * 3)[2], None, "strain")
        rows.add("stretch", "How much the length stated stretches", strain["stretch"], units["length"], "length")
    _ply_stresses(report, rows)
    _plies_strength(report, rows)
    if hole := report["hole"]:
        rows.add("hole_wide", "Peak stress at the hole's edge over the average stress, in a very wide plate", hole["wide"], None, "ratio")
        rows.add("hole_strip", "Peak stress at the hole's edge over the average over the full width, corrected for the width", hole["strip"], None, "ratio")


def _ply_stresses(report: dict, rows: _Rows) -> None:
    """Each angle's stresses along and across its fibres and in shear: by angle where a ply's two faces are alike and so are all plies at that angle, else
    by ply and face."""
    stress, seen = report["units"]["stress"], set()
    plies = report["plies"] or []
    parts = (("fibre", "Stress along the fibres"), ("across", "Stress across the fibres"), ("shear", "Shear stress"))
    for ply in plies:
        if report["even"] and ply["angle"] in seen:
            continue
        seen.add(ply["angle"])
        for f, face in enumerate(ply["faces"][:1] if report["even"] else ply["faces"]):
            key = f"ply{ply['angle']:g}" if report["even"] else f"ply{ply['n']}_{('bottom', 'top')[f]}"
            of = f"the {ply['angle']:g}° plies" if report["even"] else f"ply {ply['n']} ({ply['angle']:g}°), {('bottom', 'top')[f]} face"
            for n, (part, name) in enumerate(parts):
                rows.add(f"{key}_{part}", f"{name} in {of}", (face["stress_12"] or [None] * 3)[n], stress, "stress")
                rows.add(f"{key}_{part}_strain", f"{name.replace('Shear stress', 'Shear strain').replace('Stress', 'Strain')} in {of}", (face["strain_12"] or [None] * 3)[n], None, "strain")


def _plies_strength(report: dict, rows: _Rows) -> None:
    """The first ply to fail and the load it fails at, by the criterion asked for and beside it by the others; and the most carried after it."""
    units, found, holed = report["units"], report["strength"], bool(report["hole_size"])
    stress, force = units["stress"], units["force"]
    over = ", over the full width" if holed else ""
    bare = ", with the hole not counted" if holed and report["width"] is None else ""  # with no width there is no section beside it to check
    if found:
        only = bare + (", counting only the strengths stated" if found["unstated"] else "")  # plies are loaded towards one that is not
        by = CRITERIA[found["criterion"]] + only
        angles = [found["angle"], *(found["also"] or [])]
        rows.add("first", f"First ply to fail, by {by}", f"the {' and '.join(f'{angle:g}°' for angle in angles)} plies, in {found['mode']}", None, "failure")
        rows.add("first_total", f"Load at which the first ply fails, by {by}, on the whole width", found["force"], force, "force", WHOLE)
        load = found["load"] or [None]
        rows.add("first_load", f"Load for each unit of width at which the first ply fails, by {by}{over}", load[0] or None, units["N"], "load per width", WIDTH)
        if found["section"] == "net":
            rows.add("first_stress_net", f"Average stress over the width left beside the hole when the first ply fails, by {by}", (found["stress"] or [None])[0] or None, stress, "stress")
        rows.add("first_stress", f"Average stress on the laminate when the first ply fails, by {by}{over}", (found["gross_stress"] or [None])[0] or None, stress, "stress")
        rows.add("first_strain", f"Laminate strain along the load when the first ply fails, by {by}", (found["strain"] or [None])[0], None, "strain")
        counted = f"with the factor of {found['factor']:g} counted" if found["factor"] and found["factor"] != 1 else "with no factor of safety counted"
        if found["ratio"] is not None:
            rows.add("first_reserve_factor", f"Reserve factor on the first ply's failure, by {by}, {counted}", found["ratio"] / (found["factor"] or 1.0), None, "ratio")
        rows.add("first_margin", f"Margin of safety on the first ply's failure, by {by}, {counted}", found["margin"], None, "margin")
        rows.add("index", f"{by[0].upper()}{by[1:]} failure index under the load stated, 1 at failure", found["index"], None, "index")
        for angle in found["by_angle"] or []:
            if angle and None not in (angle["angle"], angle["stress"]):
                rows.add(f"ply{angle['angle']:g}_fails", f"Average stress on the laminate at which the {angle['angle']:g}° plies would fail, by {by}{', over the width left beside the hole' if found['section'] == 'net' else ''}", angle["stress"], stress, "stress")
        for other in found["others"] or []:
            if other and other["angle"] is not None:
                name = CRITERIA[other["criterion"]] + only
                rows.add(f"{other['criterion']}_total", f"Load at which the first ply fails, by {name}, on the whole width", other["force"], force, "force", WHOLE)
                rows.add(f"{other['criterion']}_load", f"Load for each unit of width at which the first ply fails, by {name}{over}", (other["load"] or [None])[0] or None, units["N"], "load per width", WIDTH)
                rows.add(f"{other['criterion']}_stress", f"Average stress on the laminate when the first ply fails, by {name}{', over the width left beside the hole' if found['section'] == 'net' else ''}", (other["stress"] or [None])[0] or None, stress, "stress")
    if last := report["last"]:
        only = bare + (", counting only the strengths stated" if last["unstated"] else "")
        rows.add("last_total", f"Most load carried after the first ply has failed{only}, on the whole width", last["force"], force, "force", WHOLE)
        rows.add("last_load", f"Most load carried after the first ply has failed{only}, for each unit of width{over}", (last["load"] or [None])[0] or None, units["N"], "load per width", WIDTH)


KINDS: dict[str, Callable[[dict, _Rows], None]] = {"bonded_joint": _joint, "bolted_joint": _bolted, "one_bolt": _one_bolt, "laminate": _plies}


def rows_of(kind: str, report: dict, prefix: str) -> list[Row]:
    """A solver's report as named rows, their ids beginning with `prefix` ("s1")."""
    rows = _Rows(prefix)
    KINDS[kind](report, rows)
    return rows.rows


__all__ = ["CRITERIA", "KINDS", "Row", "rows_of"]
