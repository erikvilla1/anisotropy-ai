"""What a wing's plan card says of its run (`run_card`, ADR-0251).

The values are read from the records the engine builds of the wing file (`wing_from_dict`), which are what the hand calculation and the finite
element check are given. `WORDS` writes each field; a field with no entry prints under its own name."""

from __future__ import annotations

import re
from typing import Any, Callable, Iterator

from anisotropy_engine.library import find_dataset
from anisotropy_engine.wing.description import FlightEnvelope, Layup, Wing
from anisotropy_engine.wing.wing_file import SPEED_UNITS, STRENGTHS, WING_UNITS, wing_from_dict

from . import planner_kinds, run_card
from .run_card import Said, number

SPEEDS = {"stall_flaps": "stall with flaps", "stall_clean": "stall clean", "cruise": "cruise", "dive": "dive", "flutter": "flutter",
          "positive_maneuver": "positive maneuver", "negative_maneuver": "negative maneuver"}
CRITERIA = {"max_stress": "maximum stress", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu", "max_strain": "maximum strain", "hashin": "Hashin"}
ELEMENT_SIZE_MM = 40.0  # as `wing_check.ELEMENT_SIZE_MM`, held to it by a test
# every one of a part's members has its one layup, so its name says them all
GROUPS = {"skin": "Skins, upper and lower", "spar": "Spar webs, front and rear", "spar_caps": "Spar caps, all four", "rib": "Ribs, all"}

Written = tuple[str, tuple[str, ...], Callable[[Any, dict[str, Any]], str]]  # its row, its place in the wing file, its words


def _in(kind: str, name: str = "") -> Callable[[Any, dict[str, Any]], str]:
    """A value in the wing file's own unit of its kind."""
    def words(value: Any, wing: dict[str, Any]) -> str:
        scale, unit = WING_UNITS[wing["units"]][kind]
        return f"no {name} set" if value is None else f"{name} {number(value / scale)} {unit.replace('^3', '³')}".strip()
    return words


def _speed(name: str) -> Callable[[Any, dict[str, Any]], str]:
    def words(value: Any, wing: dict[str, Any]) -> str:
        unit = wing["envelope"]["speed_unit"]
        return f"none set for {name}" if value is None else f"{name} {number(value / SPEED_UNITS[unit])} {unit}"
    return words


def _pure(name: str, scale: float = 1, unit: str = "") -> Callable[[Any, dict[str, Any]], str]:
    return lambda value, wing: f"no {name} set" if value is None else f"{name} {number(round(value * scale, 9))}{unit}"


def _each(value: Any, scale: float, unit: str) -> str:
    said = [number(round(v / scale, 9)) for v in value]
    return f"{said[0] if len(said) == 1 else ', '.join(said[:-1]) + ' and ' + said[-1]} {unit}"


def _ribs(value: Any, wing: dict[str, Any]) -> str:
    scale, unit = WING_UNITS[wing["units"]]["length"]
    if not value:
        return "no ribs"
    spacing = wing["geometry"].get("rib_spacing")
    return (f"ribs every {number(spacing)} {unit}, so " if spacing is not None else "ribs ") + f"at {_each(value, scale, unit)} from the root"


def _layup(layup: Layup) -> str:
    """The stack from root to tip with its plies counted in the whole laminate, and where each stretch of it lies: what a change did more, or
    elsewhere, than was meant shows here."""
    said = []
    for start, end, part in layup.stretches():
        n = len(part.half_stack_deg)
        where = "along the whole half span" if (start, end) == (0, 1) else f"from {number(100 * start)} % to {number(100 * end)} % of the half span"
        said.append(f"[{'/'.join(number(a) for a in part.half_stack_deg)}]s, {2 * n} plies ({n} on each side of the middle), {where}")
    return "; ".join(said)


Path = tuple[str, ...]
Written = tuple[str, Callable[[Any, dict[str, Any]], str]]  # the row a value stands in, and its words
_SHAPE, _LOADS, _AIR, _JUDGED, _PLY = "Shape", "Flight loads", "Airfoil data", "Strength check", "Ply material"
_AILERON = "Aileron"
_STIFF = {"E1": "modulus", "E2": "modulus", "G12": "modulus"}
WORDS: dict[Path, Written] = {
    ("geometry", "half_span_m"): (_SHAPE, _in("length", "half span")),
    ("geometry", "chord_m"): (_SHAPE, _in("length", "chord")),
    ("geometry", "airfoil", "name"): (_SHAPE, lambda v, w: f"airfoil {v}"),
    ("geometry", "airfoil", "naca"): (_SHAPE, lambda v, w: "its outline given by points" if v is None
                                      else "" if str(w["geometry"]["airfoil"]).lower().endswith(v) else f"its outline worked from the digits {v}"),
    ("geometry", "airfoil", "upper"): (_SHAPE, lambda v, w: f"upper surface through {len(v)} points" if v else ""),
    ("geometry", "airfoil", "lower"): (_SHAPE, lambda v, w: f"lower surface through {len(v)} points" if v else ""),
    ("geometry", "front_spar"): (_SHAPE, _pure("front spar at", 100, " % of the chord")),
    ("geometry", "rear_spar"): (_SHAPE, _pure("rear spar at", 100, " % of the chord")),
    ("geometry", "rib_stations_m"): (_SHAPE, _ribs),
    ("aerodynamics", "aerodynamic_center"): (_AIR, _pure("aerodynamic center at", 100, " % of the chord")),
    ("aerodynamics", "pitching_moment_coefficient"): (_AIR, _pure("pitching moment coefficient")),
    ("aerodynamics", "lift_curve_slope_per_rad"): (_AIR, _pure("lift curve slope", 1, " per radian")),
    ("design_rules", "min_share"): ("Design rules", lambda v, w: f"at least {number(round(100 * v, 9))} % of each angle"),
    ("design_rules", "max_in_a_row"): ("Design rules", lambda v, w: f"at most {v} plies of one angle in a row"),
    ("design_rules", "drop_ratio"): ("Design rules", lambda v, w: f"a run-out of {number(v)} to 1 at a ply drop"),
    ("design_rules", "max_dropped"): ("Design rules", lambda v, w: f"at most {v} plies ending at one place"),
    ("spar_caps", "front_width_m"): (GROUPS["spar_caps"], _in("length", "front width")),
    ("spar_caps", "rear_width_m"): (GROUPS["spar_caps"], _in("length", "rear width")),
    ("material", "name"): (_PLY, lambda v, w: str(v)),
    ("material", "strength_basis"): (_PLY, lambda v, w: {
        "typed": "strengths as typed", "mean": "mean test strengths, which are not design values"}.get(v, f"{v} strengths")),
    ("material", "ply_thickness_m"): (_PLY, _in("thickness", "ply thickness")),
    ("material", "density_kg_m3"): (_PLY, _in("density", "density")),
    ("material", "strength_dataset"): (_PLY, lambda v, w: f"strengths from {v}" if v else ""),
    ("material", "lamina", "nu12"): (_PLY, _pure("nu12")),
    **{("material", "lamina", key): (_PLY, _in(kind, key)) for key, kind in _STIFF.items()},
    **{("material", "lamina", "strengths", key): (_PLY, _in("stress", key)) for key in STRENGTHS},
    ("material", "lamina", "thermal_expansion"): (_PLY, lambda v, w: "no thermal expansion, so no load from temperature"),
    ("material", "lamina", "strain_limits"): (_JUDGED, lambda v, w: "no strain limits set"),
    **{("material", "lamina", "strain_limits", key): (_JUDGED, _pure(f"strain limit from the strengths {key}")) for key in
       ("eps1t", "eps1c", "eps2t", "eps2c", "gamma12")},
    ("envelope", "gross_weight_N"): (_LOADS, _in("force", "gross weight")),
    ("envelope", "positive_load_factor"): (_LOADS, _pure("load factor up")),
    ("envelope", "negative_load_factor"): (_LOADS, _pure("load factor down")),
    ("envelope", "airspeed"): (_LOADS, lambda v, w: f"{v} airspeeds"),
    ("envelope", "altitudes_m"): (_LOADS, lambda v, w: "altitudes " + _each(v, *WING_UNITS[w["units"]]["altitude"])),
    **{("envelope", "speeds", key): ("Speeds", _speed(words)) for key, words in SPEEDS.items()},
    ("envelope", "ultimate_factor"): (_JUDGED, _pure("ultimate factor")),
    ("envelope", "proof_factor"): (_JUDGED, _pure("proof factor")),
    ("envelope", "criterion"): (_JUDGED, lambda v, w: f"{CRITERIA.get(v, v)} criterion"),
    ("envelope", "f12_star"): (_JUDGED, lambda v, w: "" if v is None and w["envelope"]["criterion"] != "tsai_wu" else _pure("f12*")(v, w)),
    ("envelope", "gust"): ("Gusts", lambda v, w: "none set"),
    **{("envelope", "gust", f"{key}_gust_speed_m_s"): ("Gusts", _speed(f"gust at {key}")) for key in ("cruise", "dive")},
    ("envelope", "gust", "lift_curve_slope_per_rad"): ("Gusts", _pure("lift curve slope", 1, " per radian")),
    ("envelope", "gust", "wing_area_m2"): ("Gusts", lambda v, w: f"wing area {number(v / WING_UNITS[w['units']]['length'][0] ** 2)} {WING_UNITS[w['units']]['length'][1]}²"),
    **{("envelope", "gust", f"{at}_{way}"): ("Gusts", _pure(f"{way} gust load factor at {at}"))
       for at in ("cruise", "dive") for way in ("positive", "negative")},
    ("envelope", "aileron"): (_AILERON, lambda v, w: "none set"),
    ("envelope", "aileron", "span_start_m"): (_AILERON, _in("length", "starts at")),
    ("envelope", "aileron", "span_end_m"): (_AILERON, _in("length", "ends at")),
    **{("envelope", "aileron", f"{way}_delta_{key}"): (_AILERON, _pure(f"{words} change {way}"))
       for way in ("down", "up") for key, words in (("cl", "lift"), ("cm", "moment"))},
    ("envelope", "aileron", "roll_pull_up_fraction"): (_AILERON, lambda v, w: f"rolling pull-up at {number(v)} of the load factor up"),
}
# What names a value and is none: the wing's title and where a library strength was printed. No number of a run moves with them.
NAMES_ONLY = {("name",), ("material", "strength_citation"), ("material", "strength_sources")}
# the ply and the state it was tested in: with the loads and the factors, what a message may state and a run not take
_CONDITIONS = {("material", "name"), ("material", "strength_basis")}


def _part(part: str, layup: Layup, wing: dict[str, Any]) -> Iterator[Said]:
    """A part's layup whole, and its core. Its material is the wing's one ply, which has its own rows."""
    name, core = GROUPS[part], layup.core
    yield Said((part, "layup"), name, _layup(layup))
    if layup.core_thickness_m == 0:
        yield Said((part, "core"), name, "no core")
        return
    yield Said((part, "core"), name, f"{_in('thickness', 'core')(layup.core_thickness_m, wing)} thick" + (f", {core.name}" if "core" in wing[part] else ""))
    yield Said((part, "core_density_kg_m3"), name, _in("density", "core density")(layup.core_density_kg_m3, wing))
    if core is None:
        yield Said((part, "core_stiffness"), name, "no core stiffness set")
        return
    for key, words in (("modulus_Pa", "modulus"), ("shear_modulus_Pa", "shear modulus"), ("shear_strength_Pa", "shear strength")):
        yield Said((part, "core", key), name, _in("stress", f"core {words}")(getattr(core, key), wing))


def said_of(stated: Wing, envelope: FlightEnvelope, wing: dict[str, Any]) -> list[Said]:
    """Every field of the two records the runs are given, in words. `wing` is the file they were built from, for its units and its names."""
    out: list[Said] = []
    material = stated.skin.material
    for part, name in GROUPS.items():
        held = getattr(stated, part)
        if held is None:
            out.append(Said((part, "layup"), name, "none"))
            continue
        layup = held if isinstance(held, Layup) else held.layup
        out += _part(part, layup, wing)
        assert layup.material == material  # one ply material for the whole wing, as the wing file has one
    fields = [(("envelope", *path), value) for path, value in run_card.fields_of(envelope)]
    fields += [(("material", *path), value) for path, value in run_card.fields_of(material)]
    for path, value in [*run_card.fields_of(stated), *fields]:
        if path in NAMES_ONLY or path[0] in ("skin", "spar", "rib") or path[:2] == ("spar_caps", "layup") or path == ("spar_caps",):
            continue  # said above, part by part
        what, words = WORDS.get(path) or (path[0].replace("_", " ").capitalize(), lambda v, w, path=path: run_card.plain_name(path[1:] or path, v))
        if words := words(value, wing):
            out.append(Said(path, what, words, what in (_LOADS, _JUDGED) or path in _CONDITIONS))
    if "library" in wing["material"]:
        out.append(Said(("material", "conditions"), _PLY, f"tested at {_tested_at(wing['material'])}", True))
    return out


def _tested_at(table: dict[str, Any]) -> str:
    """The condition a library ply was tested at, in its record's own words: a run takes no other."""
    try:
        return re.split(r"\.\s", find_dataset(table["library"], table.get("dataset"))["conditions"])[0]
    except (ValueError, KeyError):
        return "a condition its record does not give"


def _software(tools: set[str], stated: Wing) -> Iterator[Said]:
    """What the software sets and no message changes."""
    if "check" in tools:
        yield Said(("software", "element"), "Finite element model", f"an element size of {ELEMENT_SIZE_MM:g} mm")
    elif stated.rib is not None:
        yield Said(("software", "ribs"), GROUPS["rib"], "judged by the design rules only, as the hand calculation puts no load on them")
    yield Said(("software", "support"), "Support", "the wing is clamped at its root")
    yield Said(("software", "air"), "Air", "the standard atmosphere at each altitude")
    yield Said(("software", "left_out"), "Left out", "the wing's own weight, and any effect of temperature or moisture on the laminate")
    yield Said(("software", "method"), "Method", "its own numerical settings, such as how many steps it takes, are fixed and not listed here")


def of(wing: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """The card of a wing's plan, from the wing it starts from and its checked steps."""
    after = planner_kinds.changed_wing(wing, steps) or wing
    tools = {str(s.get("tool")) for s in steps} & set(planner_kinds.WING_RUNS)
    try:
        stated, envelope = wing_from_dict(after)
    except planner_kinds.REFUSALS as exc:  # a wing no run takes: the run stops at its step with the same reason
        return run_card.card_of(None, [], [], f"This wing cannot be run as it is: {exc}")
    try:
        before = said_of(*wing_from_dict(wing), wing)
    except planner_kinds.REFUSALS:  # the plan mends a wing no run took: its values before are not known in words
        before = None
    return run_card.card_of(before, said_of(stated, envelope, after), list(_software(tools, stated)) if tools else [])
