"""The two lists of what a wing's run really uses (`run_lists`, ADR-0251), made for a wing's plan from the plan and the wing it changes.

A wing's step takes six things and no other: a part, a ply angle, a count, two places along the half span and a placement. A place with no
number ("near the root") beside a change along the whole half span is said as a stand-in: the plan took no stretch from it."""

from __future__ import annotations

import re
from typing import Any, Iterable

from anisotropy_engine.layup_rules import RuleLimits
from anisotropy_engine.library import library_core, library_material, strength_dataset
from anisotropy_engine.wing.changes import EDGE, PARTS, PlyChange, _stretches, stack_words
from anisotropy_engine.wing.wing_file import INCH, WING_UNITS

from . import library_lines, planner_kinds, run_lists, tool_list
from .example_wing import EXAMPLE

# What each step does in the words engineers use for it, as `part_run_lists.MEANS`: only words the step really takes, or its purpose
MEANS: dict[str, str] = {
    "add_plies": "add adding added put insert more extra additional plies ply layer layers thicken thicker reinforce strengthen stiffen build up each "
                 "both along whole entire full span over all laminate layup stack wing half",
    "remove_plies": "remove removing removed take taking delete drop fewer less plies ply layer layers thin thinner lighten lighter each both along whole "
                    "entire full span over all laminate layup stack wing half",
    "analyze": "layup layups airfoil speed shape analyze analyse analysis run solve work calculate calculation compute hand quick wing case cases margin margins safety mass weight tip "
               "deflection twist frequency frequencies divergence reversal flutter lowest governs strength buckling pass passes result results",
    "check": "layup layups airfoil speed shape check run solve finite element fe fea model analysis verify verification compare hand calculation wing margin margins safety deflection "
             "strength buckling core shear lowest governs result results case cases",
}
KEPT = ", kept from before"
SPEEDS = {"stall_flaps": "stall with flaps", "stall_clean": "stall clean", "cruise": "cruise", "dive": "dive", "flutter": "flutter",
          "positive_maneuver": "positive maneuver", "negative_maneuver": "negative maneuver"}
CRITERIA = {"max_stress": "maximum stress", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu", "max_strain": "maximum strain", "hashin": "Hashin"}
# A place along the span with no number, which no step can take unless it is the root or the tip itself. "The outer ply" is none.
_PLACE = re.compile(r"\b(?:(?:near|close to|around|towards?|at|by|in|over|on)\s+(?:the\s+)?)?(?:root|tip|inboard|outboard|mid-?span|midway|(?:inner|outer|innermost|outermost|"
                    r"middle)\s+(?:half|third|quarter|part|section|portion|span|panel|bay|end))\b", re.IGNORECASE)


def _n(value: Any) -> str:
    return f"{value:.6g}".replace("-", "−") if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)


def _listed(values: Iterable[Any]) -> str:
    words = [_n(v) for v in values]
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _changes(steps: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [s for s in steps if s.get("tool") in planner_kinds.WING_CHANGES and isinstance(s.get("change"), dict)]


def _whole(change: dict[str, Any]) -> bool:
    return change["start"] < EDGE and change["end"] > 1 - EDGE


def _as_written(step: dict[str, Any], wing: dict[str, Any]) -> dict[str, Any]:
    """A change's step with its two places in every way a sentence may write them: counted from the root or from the tip, as a percentage, a
    share or a length of the half span (`planner_kinds._span` reads them all), and both signs of an angle written once with ±."""
    change = step["change"]
    half = wing["geometry"]["half_span"] * WING_UNITS[wing["units"]]["length"][0]
    ways: list[str] = []
    for place in (change["start"], change["end"]):
        if EDGE < place < 1 - EDGE:
            for share in (place, 1 - place):
                ways += [f"{100 * share:.6g} %", f"{share:.6g}", f"{half * share:.6g} m", f"{half * share / INCH:.6g} in"]
    stretch = change["end"] - change["start"]
    if ways:
        ways += [f"{100 * stretch:.6g} %", f"{stretch:.6g}", f"{half * stretch:.6g} m", f"{half * stretch / INCH:.6g} in", "from the root from the tip"]
    ways += [f"{abs(change['angle']):g} degrees", f"{abs(change['angle']):g} plies"]
    return {**step, "line": f"{step['line']} {'; '.join(ways)}"}


def not_used(sentence: str, steps: list[dict[str, Any]], unread: Iterable[str], wing: dict[str, Any], held: Iterable[str]) -> list[str]:
    """What the sentence says that the wing's run does not hold. `held` is what the run takes of the wing itself, as the card says it."""
    changing = [id(s) for s in _changes(steps)]
    # places a change took by the root's or the tip's own word are on its line; a whole span has neither
    read = [_as_written(s, wing) if id(s) in changing else s for s in steps]
    tools = list(dict.fromkeys(str(s.get("tool")) for s in steps))
    words = tool_list.step_words("wing_planner", planner_kinds.WING_RUNS, "wing")
    holds = [*held, *_said_otherwise(wing), *(entry["says"] for entry in _folded(wing, set(tools)) if entry["how"] == "library")]
    return run_lists.not_used(sentence, read, runs=(*planner_kinds.WING_RUNS, *planner_kinds.WING_CHANGES), unread=unread, holds=holds,
                              run_words=[words[t][0] for t in tools if t in words],
                              names=[*(MEANS[t] for t in tools if t in MEANS), *(PARTS[p] for p in planner_kinds.wing_parts(wing)), "plus minus"])


def _said_otherwise(wing: dict[str, Any]) -> list[str]:
    """The wing's plain factors and speeds in the other words a sentence has for them."""
    env, speed = wing["envelope"], wing["envelope"]["speed_unit"]
    ultimate = _n(env["ultimate_factor"])
    out = [f"factor of safety {ultimate}", f"safety factor {ultimate}", f"{ultimate} ultimate factor", f"{ultimate} factor of safety", f"{ultimate} safety factor"]
    if env.get("proof_factor") is not None:
        out.append(f"{_n(env['proof_factor'])} proof factor")
    out += [f"{_n(abs(env[key]))} {word}" for key in ("positive_load_factor", "negative_load_factor") for word in ("g", "load factor")]
    return out + [f"{_n(v)} {speed} {SPEEDS.get(name, name)} speed" for name, v in (env.get("speeds") or {}).items()]


def _density(units: dict[str, Any]) -> str:
    return units["density"][1].replace("^3", "³")


def _material(ident: str) -> str:
    try:
        return library_material(ident).name
    except (ValueError, KeyError):
        return ident


def _core(table: dict[str, Any], units: dict[str, Any]) -> str:
    if not table.get("core_thickness"):
        return ""
    stress, density = units["stress"][1], _density(units)
    said = [f" on a core {_n(table['core_thickness'])} {units['thickness'][1]} thick"]
    if table.get("core"):
        return said[0] + f" ({table['core']})"
    named = (("core_density", "", density), ("core_modulus", "modulus ", stress), ("core_shear_modulus", "shear modulus ", stress),
             ("core_shear_strength", "shear strength ", stress))
    stated = [f"{what}{_n(table[key])} {unit}" for key, what, unit in named if table.get(key) is not None]
    missing = [what for key, what in (("core_shear_modulus", "no shear modulus"), ("core_shear_strength", "no shear strength")) if table.get(key) is None]
    return said[0] + (f" ({', '.join([*stated, *missing])})" if stated or missing else "")


def _layup(part: str, table: dict[str, Any], units: dict[str, Any], lines: Iterable[str]) -> str | None:
    """A part's layup as the run takes it, but for a stretch whose stack a change's own line gives."""
    stretches = [(s, e, stack_words(h)) for s, e, h in _stretches(table)]
    changed = [line for line in lines if PARTS.get(part) and f" {PARTS[part]} " in line]
    told = [(s, e, stack) for s, e, stack in stretches if not any(stack in line for line in changed)]
    core, width = _core(table, units), units["length"][1]
    if part == "spar_caps":
        core = f", {_n(table['front_width'])} {width} wide in front, {_n(table['rear_width'])} {width} at the rear"
    if not told and not core:
        return None
    label = PARTS.get(part, "the ribs").removeprefix("the ").capitalize()
    if not told:
        return f"{label}: {core.removeprefix(',').strip()}"
    where = "; ".join(stack if len(stretches) == 1 else f"{stack} from {100 * s:.4g} % to {100 * e:.4g} % of the half span" for s, e, stack in told)
    return f"{label}: {where}{core}"


def shape_words(shape: dict[str, Any], length: str) -> dict[str, str]:
    """A wing's shape in words, one for each of its sizes (the first draft's card gives only those its sentence leaves out)."""
    return {"half_span": f"half span {_n(shape['half_span'])} {length}", "chord": f"chord {_n(shape['chord'])} {length}",
            "airfoil": str(shape["airfoil"]).upper().replace("-", " ") if isinstance(shape["airfoil"], str) else "the airfoil given by its points",
            "spars": f"spars at {_n(100 * shape['front_spar'])} % and {_n(100 * shape['rear_spar'])} % of the chord",
            "ribs": f"ribs every {_n(shape['rib_spacing'])} {length}" if "rib_spacing" in shape
            else f"ribs at {_listed(round(100 * r, 4) for r in shape['ribs'])} % of the half span" if shape.get("ribs") else "no ribs"}


def _wing_lines(wing: dict[str, Any], lines: Iterable[str], tools: Iterable[str]) -> list[tuple[str, tuple[str, ...]]]:
    """What a run takes of the wing itself, one line for each part of its description, with the tables of the wing file each is from."""
    units, lines, tools = WING_UNITS[wing["units"]], list(lines), set(tools)
    length = units["length"][1]
    shape, aero, env = wing["geometry"], wing["aerodynamics"], wing["envelope"]
    out: list[tuple[str, tuple[str, ...]]] = [(f"Shape: {', '.join(shape_words(shape, length).values())}", ("geometry",))]
    for part in ("skin", "spar", "spar_caps", "rib"):
        if isinstance(wing.get(part), dict) and (says := _layup(part, wing[part], units, lines)):
            out.append((says + (", for the design rules only: the hand calculation puts no load on them" if part == "rib" and "check" not in tools else ""),
                        (part,)))
    speed = env["speed_unit"]
    speeds = [f"{SPEEDS.get(name, name.replace('_', ' '))} {_n(v)}" for name, v in sorted((env.get("speeds") or {}).items(), key=lambda kept: list(SPEEDS).index(kept[0]))]
    out.append((f"Flight loads: gross weight {_n(env['gross_weight'])} {units['force'][1]}, load factors {_n(env['positive_load_factor'])} and "
                f"{_n(env['negative_load_factor'])}, altitudes {_listed(env['altitudes'])} {units['altitude'][1]}"
                + (f", {env['airspeed']} airspeeds in {speed}: {', '.join(speeds)}" if speeds else ", no speeds given"), ("envelope",)))
    gust, aileron = env.get("gust"), env.get("aileron")
    if gust:
        of = (f"{_n(gust['cruise_gust_speed'])} {speed} at cruise and {_n(gust['dive_gust_speed'])} {speed} at dive, lift slope "
              f"{_n(gust['lift_curve_slope_per_rad'])} per radian on a wing area of {_n(gust['wing_area'])} {length}²") if "cruise_gust_speed" in gust else (
              ", ".join(f"{key.replace('_', ' ')} {_n(v)}" for key, v in gust.items()))
        out.append((f"Gusts: {of}", ("envelope",)))
    if aileron:
        out.append((f"Aileron from {_n(aileron['span_start'])} to {_n(aileron['span_end'])} {length} from the root: lift change "
                    f"{_n(aileron['down_delta_cl'])} down and {_n(aileron['up_delta_cl'])} up, moment change {_n(aileron['down_delta_cm'])} and "
                    f"{_n(aileron['up_delta_cm'])}, {_n(aileron['roll_pull_up_fraction'])} of the load factor in a rolling pull-up", ("envelope",)))
    slope = f", lift slope {_n(aero['lift_curve_slope'])} per radian" if aero.get("lift_curve_slope") is not None else ", no lift slope given"
    out.append((f"Airfoil: aerodynamic center at {_n(100 * aero['aerodynamic_center'])} % of the chord, pitching moment coefficient "
                f"{_n(aero['pitching_moment_coefficient'])}{slope}", ("aerodynamics",)))
    f12 = f" with f12* = {_n(env['f12_star'])}" if env.get("f12_star") is not None else ""
    proof = f", proof factor {_n(env['proof_factor'])}" if env.get("proof_factor") is not None else ", no proof factor given"
    limits = ", strain limits from the strengths" if env.get("strain_limits") else ""
    criterion = CRITERIA.get(env["criterion"], str(env["criterion"]).replace("_", " "))
    out.append((f"Ultimate factor {_n(env['ultimate_factor'])}{proof}, judged by the {criterion} criterion{f12}{limits}", ("envelope",)))
    ply = wing["material"]
    if "library" in ply:
        basis = ("its B-basis strengths" if ply.get("strengths") == "B-basis" else
                 "its mean test strengths, which are not design values")
        typed = [f"{what} {_n(ply[key])} {unit}" for key, what, unit in (("ply_thickness", "a ply thickness of", units["thickness"][1]),
                                                                         ("density", "a density of", _density(units))) if key in ply]
        record = f" (dataset {ply['dataset']})" if ply.get("dataset") else ""
        out.append((f"Ply material {_material(ply['library'])}{record} on {basis}{''.join(f', with {t}' for t in typed)}", ("material",)))
    else:
        stiff, strong, thick = units["modulus"][1], units["stress"][1], units["thickness"][1]
        out.append((f"Ply material {ply['name']} as typed: E1 {_n(ply['E1'])}, E2 {_n(ply['E2'])}, G12 {_n(ply['G12'])} {stiff}, nu12 {_n(ply['nu12'])}, "
                    f"F1t {_n(ply['F1t'])}, F1c {_n(ply['F1c'])}, F2t {_n(ply['F2t'])}, F2c {_n(ply['F2c'])}, F6 {_n(ply['F6'])} {strong}, "
                    f"{_n(ply['ply_thickness'])} {thick} a ply, {_n(ply['density'])} {_density(units)}", ("material",)))
    if wing.get("design_rules"):
        out.append((f"Design rules set: {_rules_words({**_RULES, **wing['design_rules']})}", ("design_rules",)))
    return out


def held_by(wing: dict[str, Any], steps: list[dict[str, Any]]) -> list[tuple[str, bool]]:
    """What the plan's run takes of the wing as its changes leave it, each with whether it is still the example wing's own."""
    after = planner_kinds.changed_wing(wing, steps) or wing
    tools = {str(s.get("tool")) for s in steps}
    return [(says, all(wing.get(t) == EXAMPLE.get(t) for t in tables) and wing["units"] == EXAMPLE["units"])
            for says, tables in _wing_lines(after, [str(s.get("line")) for s in _changes(steps)], tools)]


ELEMENT_SIZE_MM = 40.0  # as `wing_check.ELEMENT_SIZE_MM`, held to it by a test
_LIMITS = RuleLimits()
_RULES = {"min_percent": 100 * _LIMITS.min_share, "max_in_a_row": _LIMITS.max_in_a_row, "drop_ratio": _LIMITS.drop_ratio, "max_dropped": _LIMITS.max_dropped}


def _rules_words(rules: dict[str, Any]) -> str:
    named = {"min_percent": "at least {} % of each angle", "max_in_a_row": "at most {} plies of one angle in a row",
             "drop_ratio": "a run-out of {} to 1 at a ply drop", "max_dropped": "at most {} plies ending at one place"}
    return ", ".join(named[k].format(_n(v)) for k, v in rules.items())


def _library_ply(table: dict[str, Any]) -> str:
    """What the wing takes of a library ply: its constants from one dataset and its strengths from that of their basis, and the ply thickness
    and the density unless the wing file gives them."""
    basis, name = table.get("strengths", "mean"), _material(table["library"])
    try:
        record = library_material(table["library"], table.get("dataset"))
        strong = record if basis == "mean" else library_material(table["library"], strength_dataset(table["library"], basis))
    except (ValueError, KeyError):
        return f"The stiffness and strengths of {name}, the library's"
    said = library_lines.library_line(name, table["library"], table.get("dataset"), only=library_lines.STIFFNESS)
    strengths = library_lines.constants_line({v.role: v.value for v in strong.values if v.role in library_lines.STRENGTHS})
    said += f"; {strengths}" + (f" ({strong.dataset})" if strong is not record else "")
    if "ply_thickness" not in table and record.ply_thickness_m is not None:
        said += f"; {_n(round(1000 * record.ply_thickness_m, 6))} mm a ply"
    if "density" not in table and record.density_kg_per_m3 is not None:
        said += f"; density {_n(record.density_kg_per_m3)} kg/m³"
    return said


def _library_core(ident: str) -> str:
    try:
        core = library_core(ident)
    except (ValueError, KeyError):
        return f"The stiffness, density and strength of the core {ident}, the library's"
    strength = "no shear strength" if core.shear_strength_Pa is None else f"shear strength {library_lines.figure(core.shear_strength_Pa / 1e6)} MPa"
    return (f"The core {core.name}, the library's: modulus {library_lines.figure(core.modulus_Pa / 1e6)} MPa, shear modulus "
            f"{library_lines.figure(core.shear_modulus_Pa / 1e6)} MPa, {strength}, density {_n(core.density_kg_m3)} kg/m³")


def _folded(wing: dict[str, Any], tools: set[str]) -> list[dict[str, str]]:
    """The library's values and the software's own settings: every other thing the run takes, folded on the card."""
    out = []
    if "library" in wing["material"]:
        out.append({"how": "library", "says": _library_ply(wing["material"])})
    out += [{"how": "library", "says": _library_core(core)}
            for core in dict.fromkeys(wing[p]["core"] for p in ("skin", "spar", "rib") if isinstance(wing.get(p), dict) and wing[p].get("core"))]
    if "check" in tools:
        out.append({"how": "standard", "says": f"An element size of {ELEMENT_SIZE_MM:g} mm in the finite element model, which the software sets"})
    if not wing.get("design_rules"):
        out.append({"how": "standard", "says": f"Layup design rules the software sets, as the wing sets none: {_rules_words(_RULES)}"})
    return out


def _places(quote: Any) -> list[str]:
    """The places along the span a quote names, none where it names both ends of the span."""
    found = [m.group() for m in _PLACE.finditer(str(quote or ""))]
    ends = " ".join(found).lower()
    return [] if "root" in ends and "tip" in ends else list(dict.fromkeys(found))


def also_uses(wing: dict[str, Any], steps: list[dict[str, Any]], held: Iterable[tuple[str, bool]]) -> list[dict[str, str]]:
    """What the wing's run takes that the sentence did not say. A plan that runs nothing sends nothing, so it has no such list."""
    tools = {str(s.get("tool")) for s in steps}
    if not tools & set(planner_kinds.WING_RUNS):
        return []
    out = [{"how": "example", "says": f"{says}, the example's"} if example else {"how": "kept", "says": f"{says}{KEPT}"} for says, example in held]
    for step in _changes(steps):
        said = _places(step.get("quote"))
        if said and _whole(step["change"]):
            out.append({"how": "stand-in", "says": f"{PlyChange(**step['change']).count} plies over the whole half span of {PARTS[step['change']['part']]}: "
                                                   f"the plan took no stretch from “{'”, “'.join(said)}”"})
    out.sort(key=lambda entry: entry["how"] != "stand-in")  # a place not taken stands above the wing's own long description
    return out + _folded(wing, tools)
