"""The two lists of what a wing's run really uses (`run_lists`, ADR-0251), made for a wing's plan from the plan and the wing it changes.

A wing's step takes six things and no other: a part, a ply angle, a count, two places along the half span and a placement. So a word in
the quote of a change of plies is no proof that the change took it, and is read as a run's quote is: it counts only when the step's line,
what the step does (`MEANS`) or the wing itself holds it. "Near the root" beside a change along the whole span is what this shows."""

from __future__ import annotations

import re
from typing import Any, Iterable

from anisotropy_engine.library import library_material
from anisotropy_engine.wing.changes import EDGE, PARTS, PlyChange, _stretches, stack_words
from anisotropy_engine.wing.wing_file import INCH, WING_UNITS

from . import planner_kinds, run_lists, tool_list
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
ASKS = "break breaks fail fails survive hold holds safe strong enough"
KEPT = ", kept from before"
SPEEDS = {"stall_flaps": "stall with flaps", "stall_clean": "stall clean", "cruise": "cruise", "dive": "dive", "flutter": "flutter",
          "positive_maneuver": "positive maneuver", "negative_maneuver": "negative maneuver"}
CRITERIA = {"max_stress": "maximum stress", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu", "max_strain": "maximum strain", "hashin": "Hashin"}
# A place along the span with no number, which no step can take unless it is the root or the tip itself
# What a change is for, said beside it: no condition of the run. "Increase the gross weight" alone is one, and is listed.
_AIM = r"(?:reduc|lower|cut|decreas|rais|increas|improv)(?:e|ing|s|es)?"
_PURPOSE = re.compile(rf"\b(?:to\s+({_AIM})\b|({_AIM})\b[^.,;:]*?\bby\s+(?:add|remov|tak|putt|insert))", re.IGNORECASE)
_PLACE = re.compile(r"\b(?:root|tip|inboard|outboard|inner|outer|innermost|outermost|mid-?span|midway|spanwise|middle|station)\b", re.IGNORECASE)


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
    """What the sentence says that the wing's run does not take. `held` is what the run takes of the wing itself, as the card says it."""
    held = list(held)
    changing = [id(s) for s in _changes(steps)]
    # places a change took by the root's or the tip's own word are on its line; a whole span has neither
    read = [_as_written(s, wing) if id(s) in changing else s for s in steps]
    tools = list(dict.fromkeys(str(s.get("tool")) for s in steps))
    words = tool_list.step_words("wing_planner", planner_kinds.WING_RUNS, "wing")
    # a place the wing's own description names ("from the root" to the aileron) is none the change took
    names = [_PLACE.sub(" ", name) for name in (*(MEANS[t] for t in tools if t in MEANS), *held, *_said_otherwise(wing))]
    listed = run_lists.not_used(sentence, read, runs=(*planner_kinds.WING_RUNS, *planner_kinds.WING_CHANGES), unread=unread, sent=[*held, *_said_otherwise(wing)],
                                run_words=[words[t][0] for t in tools if t in words], asks=ASKS,
                                names=[*names, *(PARTS[p] for p in planner_kinds.wing_parts(wing)),
                                       "plus minus", *(m.group(1) or m.group(2) for m in _PURPOSE.finditer(sentence))])
    known = run_lists._marks_off(run_lists._plain(" ".join(held)))
    said = [_whole_words(words, sentence) for words in listed
            if not (re.search(r"[a-z]\S*\d", words, re.IGNORECASE) and " " not in words and run_lists._marks_off(run_lists._plain(words)) in known)]
    return [words for words in said if not _is_held(words, wing["envelope"])]


def _is_held(words: str, env: dict[str, Any]) -> bool:
    """Whether the words name a factor, a number with no unit, at the value the wing has: "a safety factor of 1.5"."""
    found = re.fullmatch(r"(?:.*\s)?(ultimate|safety|factor of safety|proof|load)(?: factor)? (?:of |is |= )?([-−]?\d+(?:\.\d+)?)", words.strip().lower())
    if found is None:
        return False
    keys = {"proof": ("proof_factor",), "load": ("positive_load_factor", "negative_load_factor")}.get(found.group(1), ("ultimate_factor",))
    return any(env.get(key) is not None and abs(float(found.group(2).replace("−", "-"))) == abs(env[key]) for key in keys)


def _whole_words(phrase: str, sentence: str) -> str:
    """A listed phrase with the words beside it that make it read: what is increased, near what, and what a number is of."""
    if re.search(rf"\b{_AIM}$", phrase, re.IGNORECASE):
        after = re.search(re.escape(phrase) + r"(?:\s+(?!(?:and|or|by|to|then|with|from)\b)[\w-]+){1,4}", sentence)
        return after.group() if after else phrase
    if _PLACE.match(phrase):
        before = re.search(r"\b(?:near|close to|around|toward|towards|at|by|in|over|on)\s+(?:the\s+)?" + re.escape(phrase), sentence, re.IGNORECASE)
        return before.group() if before else phrase
    return run_lists.with_its_name(phrase, sentence)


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
        named = {"min_percent": "at least {} % of each angle", "max_in_a_row": "at most {} plies of one angle in a row",
                 "drop_ratio": "a run-out of {} to 1 at a ply drop", "max_dropped": "at most {} plies ending at one place"}
        out.append((f"Design rules set: {', '.join(named[k].format(_n(v)) for k, v in wing['design_rules'].items())}", ("design_rules",)))
    return out


def held_by(wing: dict[str, Any], steps: list[dict[str, Any]]) -> list[tuple[str, bool]]:
    """What the plan's run takes of the wing as its changes leave it, each with whether it is still the example wing's own."""
    after = planner_kinds.changed_wing(wing, steps) or wing
    tools = {str(s.get("tool")) for s in steps}
    return [(says, all(wing.get(t) == EXAMPLE.get(t) for t in tables) and wing["units"] == EXAMPLE["units"])
            for says, tables in _wing_lines(after, [str(s.get("line")) for s in _changes(steps)], tools)]


def _folded(wing: dict[str, Any], tools: set[str]) -> list[dict[str, str]]:
    """The library's values and the software's own settings: every other thing the run takes, folded on the card."""
    out = []
    if "library" in wing["material"]:
        out.append({"how": "library", "says": f"The stiffness, ply thickness, density and strengths of {_material(wing['material']['library'])}, the library's"
                    if not {"ply_thickness", "density"} & set(wing["material"]) else f"The other values of {_material(wing['material']['library'])}, the library's"})
    out += [{"how": "library", "says": f"The stiffness, density and strength of the core {core}, the library's"}
            for core in dict.fromkeys(wing[p]["core"] for p in ("skin", "spar", "rib") if isinstance(wing.get(p), dict) and wing[p].get("core"))]
    if "check" in tools:
        out.append({"how": "standard", "says": "The mesh sizes the software sets"})
    if not wing.get("design_rules"):
        out.append({"how": "standard", "says": "The limits of the layup design rules the software sets, as the wing sets none"})
    return out


def also_uses(wing: dict[str, Any], steps: list[dict[str, Any]], unused: Iterable[str], held: Iterable[tuple[str, bool]]) -> list[dict[str, str]]:
    """What the wing's run takes that the sentence did not say. A plan that runs nothing sends nothing, so it has no such list."""
    tools = {str(s.get("tool")) for s in steps}
    if not tools & set(planner_kinds.WING_RUNS):
        return []
    out = [{"how": "example", "says": f"{says}, the example's"} if example else {"how": "kept", "says": f"{says}{KEPT}"} for says, example in held]
    places = [words for words in unused if _PLACE.search(words)]
    for step in _changes(steps):
        said = [w for w in places if run_lists._spans(run_lists._plain(step["quote"]), [w])]
        if said and _whole(step["change"]):
            out.append({"how": "stand-in", "says": f"{PlyChange(**step['change']).count} plies over the whole half span of {PARTS[step['change']['part']]}: "
                                                   f"the plan took no stretch from “{'”, “'.join(said)}”"})
    out.sort(key=lambda entry: entry["how"] != "stand-in")  # a place not taken stands above the wing's own long description
    return out + _folded(wing, tools)
