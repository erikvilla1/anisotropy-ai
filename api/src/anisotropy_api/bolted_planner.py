"""The planner for a bolted joint or a bolted patch (ADR-0236): an engineer's sentence read by one call to the model into a plan of the
joint's own tools, with the checks and the one approval every plan has (ADR-0144). A bolted joint is not a kept project: the conversation
holds its table and sends it with the sentence, and the plan's `base` is its digest.

- The tools: `describe` (the joint, or any part of it, in values, converted and multiplied out by the engine's `describe_bolted`),
  `answer` (a question of the result), `compare` (several values of one input, or the one at which the joint carries its load), `improve` (every input tried, and ranked by what it
  helps) and `design` (an open layout, laid out by the design rules and worked with each material and size on offer).
- `check_bolted_plan`: the checks a plan passes before it is kept. A description that leaves values out is kept: what is stated is not lost,
  and what is missing is asked for by code, all of it at once (`worked`). The model never asks for a value.
- `worked`: a plan carried out at its approval: the table its description leaves, the answer or what is still missing, and the comparisons.

Nothing here computes a result (ADR-0001): every number in a step is one the sentence writes, with its unit as written.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

from anisotropy_engine.another_material import renamed
from anisotropy_engine.bolted import (AVERAGE, CONCENTRATIONS, DIAMETERS, EQUAL, FORCES, HUTH, METHODS, Bolted, MissingValues, bolted_kind, bolted_left_behind, bolted_left_words,
                                      bolted_missing, bolted_path, bolted_report, bolted_words, bolts_open, compare_bolted, describe_bolted, force_unclear, side_settles)
from anisotropy_engine.bolted_design import DESIGN_PATHS, GOALS, NEEDED, SIZED, design_bolted, design_limits, improve_bolted, size_bolted
from anisotropy_engine.joint import FORCE_UNITS
from anisotropy_engine.units import UNIT_SYSTEMS

from . import energy_not_load, joint_words, material_words, specialists, tool_list, typical_values
from .bolted_width import PIECES as _PIECES, WIDE_PARTS as _WIDE_PARTS, Both, another_width, both_stated, design_width, each_width, own_width, strip_of_a_part, superseded, whole_width
from .bolted_words import NO_FACTOR, change_of_strength, factor_tried, factor_written, left_over, misread, not_worked, rim_open, said_left, sets_a_factor, written_in
from .fracture_energy import without_energies
from .joint_parts import asked_in
from .joint_planner import _name_only, _spelled
from .load_part import loads, worked_from_a_part
from .message_text import ends_at, last_end, next_start
from .numbers_read import fastener_sizes, inch_marks, metric_threads
from .planner import MAX_STEPS, VALUES_FIRST, Checked, Planned, asks_a_value, settling, _nullable, _question_reason, _quote_reason, answer_line, asked_unplanned, asks_for, decimal_points, left_out, only_set_out, plan_with, quotes_of, shown_numbers
from .planner_kinds import REFUSALS, _count, _no_unit, _number, _opened, _schema, _step, _unit, name_written, repair_digest, rows_listed
from .units_kept import unit_reason as kept_reason
from .worked_values import is_working, plain_value, worked_entry, workings_said

SPECIALIST = specialists.load("bolted")
BOLTED_TOOLS = SPECIALIST.tools_offered("bolted")
BOLTED_ARGS = ("stated", "whole", "question", "asks", "cases")
BOLTED_ASKS = ("failure", "modes", "bolts", "stress", "rules", "movement", "outside", "whole")
# How the question was read, said after it in the answer step's line.
ASKS_WORDS = {"failure": "the load it fails at, and what fails first", "modes": "the load for each way of failing", "bolts": "the load on each bolt",
              "stress": "the stresses at the holes", "rules": "the layout beside the design rules", "movement": "the stiffness matrix and the plates' movement",
              "outside": "what is assumed and left out", "whole": "the result as a whole"}

_PLATE = "<plate>"
PATH_WORDS: dict[str, str] = {
    "units": f"the unit system to answer in, one of {', '.join(UNIT_SYSTEMS)}; stated only when the sentence asks for one",
    "kind": "patch for a patch bolted over a hole or damage in a skin, joint otherwise; stated for a patch",
    "shear": "single where the bolts pass through one plate on another, double where one plate is between two",
    f"members.{_PLATE}.thickness": "a plate's thickness; in double shear, one outer plate's",
    f"members.{_PLATE}.half_thickness": "half of the middle plate's thickness, where that is what the sentence gives",
    f"members.{_PLATE}.modulus": "its modulus along the load",
    f"members.{_PLATE}.tension_strength": "its strength in tension along the load",
    f"members.{_PLATE}.bearing_strength": "its bearing strength",
    f"members.{_PLATE}.shear_strength": "its in-plane shear strength, for shear-out behind the holes",
    f"members.{_PLATE}.concentration": "the stress concentration Kte to use on its net section, a number with no unit",
    f"members.{_PLATE}.edge_distance": "from this plate's last holes to its own end, along the load, only where the sentence gives the two plates different ones",
    f"members.{_PLATE}.material": "metal or composite, from what the sentence says it is made of",
    f"members.{_PLATE}.name": "what the sentence calls it, in its words",
    "bolt.diameter": "the bolt's own diameter", "bolt.hole_diameter": "the diameter of the hole the bolt goes through, where it differs from the bolt's",
    "bolt.holes": "where a joint that stands is given another bolt: kept where the sentence says it goes in the holes there are, new where it says the holes are drilled again or keep their clearance, open where it speaks of the holes and leaves that unclear; left out where it says nothing of the holes",
    "bolt.modulus": "the bolts' modulus", "bolt.shear_strength": "the bolts' shear strength, a stress", "bolt.stiffness": "one bolt's stiffness, load per slip",
    "layout.pitch": "bolt to bolt across the load, or the width for each bolt", "layout.width": "the whole joint's or patch's width",
    "layout.edge_distance": "from the last holes' centres to the plate's end, along the load, the same for both plates", "layout.side_distance": "from the holes' centres to the plate's side",
    "patch.hole_diameter": "the diameter of the hole or damage the patch covers",
    "rows.count": "how many rows of bolts there are along the load; on each side of the hole for a patch",
    "rows.<n>.spacing": "from a row to the next, along the load", "rows.<n>.bolts": "how many bolts side by side in a row",
    "rows.<n>.share": "the share of the load a row takes, where the sentence gives it", "rows.<n>.bolt_load": "the load on each bolt of a row, a force, where the sentence gives it",
    "applied.load": "the load per unit width, in tension; 0 to take the load off", "applied.force": "a total force", "applied.width": "the width of a strip, where that force is given for each so much of width; the width of the whole joint a force is on is layout.width",
    "applied.width_is": "what the width a force is given with is: joint where the sentence says it is the whole joint's, strip where the force is said of each so much of the width; left out where the sentence leaves it open. Stated by itself where the sentence answers that question",
    "applied.on": "half where the load is stated, or the answers are wanted, on one half of a symmetric joint in double shear, whole otherwise",
    "safety.factor": "the factor of safety the joint has to keep on its load, by whatever name, as a number of 1 or more; 1 to take it off. It is kept with the joint",
    "stiffness.method": f"{EQUAL} where the sentence says the bolts share the load equally; {METHODS[0]} or {METHODS[1]} only where it asks for one",
    "stiffness.held": "the point the stiffness matrix leaves out as held: first_inner where the movements the sentence lists leave out the inner plate's first row, last_outer where they leave out the outer plate's last", "stiffness.constants": f"the kind of plates Huth's constants are for: {', '.join(HUTH)}",
    "concentration.method": f"{CONCENTRATIONS[1]} for Kte = W/d + d/W, {CONCENTRATIONS[0]} for the formula with the distance to the plate's end, {AVERAGE} where the sentence asks for the net section's plain average stress",
    "concentration.relief": "a composite's share C of the elastic stress concentration's excess, in Ktc = 1 + C (Kte - 1)",
}
# What a design step may be held to, beside its materials and sizes on offer.
DESIGN_WORDS = {"design.longest": "how long the patch may be at most, along the load", "design.load": "the load per unit width it has to carry", "design.force": "the total force it has to carry",
                "design.aim": "strongest where the sentence wants the most load it can hold, lightest where it wants the least weight; left out where it says neither"}
BOLTED_TOOL_WORDS: dict[str, tuple[str, dict[str, str]]] = tool_list.step_words("bolted_planner", BOLTED_TOOLS, "bolted")


def _held(table: dict[str, Any]) -> dict[str, Any]:
    """The joint as it stands, each value written with its unit, and never a name it holds (R-11)."""
    system = UNIT_SYSTEMS.get(table.get("units"), UNIT_SYSTEMS["mm-MPa"])

    def written(path: str, value: Any) -> Any:
        kind = bolted_kind(path) if bolted_path(path) else None
        kind = "length" if path == "applied.strip" else kind
        if kind == "force" and isinstance(value, (int, float)):
            return f"{value:.12g} {FORCES[system['N'][1]][1]}"
        return f"{value:g} {system[kind][1]}" if isinstance(kind, str) and kind in system and isinstance(value, (int, float)) else value

    out: dict[str, Any] = {}
    for key, held in table.items():
        if key in ("worked_from", "change_said"):  # for the answer's words, not the plan's
            continue
        if key == "members" and isinstance(held, dict):
            out[key] = {side: {k: written(f"members.{side}.{k}", v) for k, v in row.items() if k != "name"} for side, row in held.items() if isinstance(row, dict)}
        elif key == "rows" and isinstance(held, list):
            out[key] = [{k: written(f"rows.1.{k}", v) for k, v in row.items()} for row in held if isinstance(row, dict)]
        elif isinstance(held, dict):
            out[key] = {k: written(f"{key}.{k}", v) for k, v in held.items() if k not in ("name", "hole_other")}
        else:
            out[key] = held
    return out


def bolted_view(ask: str, table: dict[str, Any], refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown: the sentence; the joint as it stands, null where none is stated yet; the paths; and the tools."""
    view: dict[str, Any] = {
        "sentence": ask, "joint": _held(table) if table else None, "paths": [{"path": path, "is": words} for path, words in PATH_WORDS.items()],
        "tools": [{"name": name, "does": BOLTED_TOOL_WORDS[name][0], "takes": dict(BOLTED_TOOL_WORDS[name][1])} for name in BOLTED_TOOLS]}
    if "design" in BOLTED_TOOLS:
        view["design_paths"] = [{"path": path, "is": words} for path, words in DESIGN_WORDS.items()]
    if refused is not None:
        view["refused"] = {"plan": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def bolted_schema() -> dict[str, Any]:
    text = {"type": "string"}
    entry = {"type": "object", "properties": {"path": text, "value": text, "unit": text}, "required": ["path", "value", "unit"], "additionalProperties": False}
    case = {"type": "object", "properties": {"name": text, "stated": {"type": "array", "items": entry}}, "required": ["name", "stated"], "additionalProperties": False}
    return _schema(list(BOLTED_TOOLS), {"stated": {"type": "array", "items": entry}, "whole": _nullable({"type": "boolean"}), "question": _nullable(text),
                                        "asks": _nullable({"type": "string", "enum": list(BOLTED_ASKS)}), "cases": _nullable({"type": "array", "items": case})})


# a length in bolt diameters: "5d", "4 D", "5 bolt diameters", "W/d = 5", "e/D of 3", "W/d ratio is 6"
_DIAMETER_AFTER = r"\s*(?:[x×*]\s*)?(?:d(?:ia(?:m(?:eters?)?)?)?\b(?!\w)|(?:bolt|fastener|hole)?[\s-]*diameters?\b)"
_DIAMETER_BEFORE = r"/\s*d\b[^\d.;]{0,24}"


def _in_diameters(value: Any, sentence: str) -> bool:
    number = re.escape(f"{float(value):g}")
    return bool(re.search(rf"(?<![\d.]){number}(?:\.0+)?{_DIAMETER_AFTER}", sentence, re.I) or re.search(rf"{_DIAMETER_BEFORE}(?<![\d.]){number}(?![\d.]*\d)", sentence, re.I))


_ONE = {"rows.count": re.compile(r"\b(?:single|one|a|1)[\s-]+(?:line\s+of|row|bolt|fastener|rivet|pin)|\b(?:single|one)[\s-]*(?:bolt|row)", re.I),
        "bolts": re.compile(r"\b(?:single|one|a|1)[\s-]+(?:bolt|fastener|rivet|pin)|\bsingle[\s-]*bolt"
                             r"|\b(?:in|single|one)\s+(?:(?:a|one|single|the|same|straight)\s+)*(?:line|file|column|tandem|series)\b|\bone\s+behind\s+(?:the\s+other|another)"
                             r"|\brow\s+(?:along|parallel\s+to|in\s+line\s+with|in)\s+(?:the\s+)?(?:load|direction|pull|length)|\b(?:single|one)\s+(?:\w+\s+){0,3}?(?:in\s+each|per|in\s+every|to\s+a)\s+row", re.I)}
_ROWS_SAID = re.compile(r"\brows\b|\b(?:two|three|four|five|six|seven|eight|nine|ten|double|triple|twin|\d+)[\s-]row", re.I)  # more rows than one spoken of
_BOLTS_SAID = re.compile(r"\b(?:bolts|fasteners|rivets|pins|screws)\b", re.I)


def _is_one(key: str, sentence: str) -> bool:
    """Whether a count of one is the sentence's, by its words, or as it speaks of no more: of one row where it never says rows, of one bolt across
    where it never says bolts ("an 8 mm pin passes 12 kN"). The step's line says it either way."""
    name = "rows.count" if key == "count" else "bolts"
    return bool(_ONE[name].search(sentence)) or not (_ROWS_SAID if name == "rows.count" else _BOLTS_SAID).search(sentence)


def _one_row(entries: list[dict[str, Any]], sentence: str) -> list[dict[str, Any]]:
    """The entries of a joint stated whole with its one row of bolts, where the description states none and the sentence speaks of one bolt or one row
    alone: "a 6 mm bolt through two plates" has one row, which nobody needs to be asked; or with as many as it lists one by one."""
    if (listed := rows_listed("rows", entries)) and not any(entry["path"] == "rows.count" for entry in entries):
        return [*entries, {"path": "rows.count", "value": listed, "unit": None}]
    if any(entry["path"].startswith("rows.") for entry in entries) or _ROWS_SAID.search(sentence) or not (_ONE["rows.count"].search(sentence) or not _BOLTS_SAID.search(sentence)):
        return entries
    return [*entries, {"path": "rows.count", "value": 1, "unit": None}]


def _stated(entries: Any, sentence: str, design: bool = False) -> tuple[list[dict[str, Any]], list[str]]:
    """A description's or a comparison's entries in the engine's form: every path on offer, every number and count the sentence's with its
    unit as written, every name its words, every choice one on offer; or why not. `design`: the entries are what a design is held to."""
    if not isinstance(entries, list) or not entries:
        return [], ["a description states at least one value"]
    out, reasons = [], []
    threads = metric_threads(sentence)
    # a working may start from a thread's size: "M8 bolts in holes 0.5 mm larger" is 8 mm + 0.5 mm
    sized = sentence + "".join(f" {size:g} mm" for size in threads)
    for n, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            reasons.append(f"its value {n} is not a path and a value")
            continue
        path, (written, unit) = entry.get("path"), plain_value(str(entry.get("value") or "").strip(), str(entry.get("unit") or "").strip() or None)
        if (path not in DESIGN_PATHS) if design else bolted_path(path) is None:
            reasons.append(f"{path!r} is not a path a {'design is held to' if design else 'description states'}")
            continue
        kind, key = DESIGN_PATHS[path] if design else bolted_kind(path), str(path).rpartition(".")[2]
        if is_working(written) and not (kind == "count" and written.lstrip("= ") == "1"):
            entry, reason = worked_entry(path, written, unit, kind, sized)
            if reason:
                reasons.append(reason)
            else:
                out.append(entry)
            continue
        if isinstance(kind, tuple):
            if unit is not None or written not in kind:
                reasons.append(f"{path} is one of {', '.join(kind)}, with no unit, not {written!r}")
            else:
                out.append({"path": path, "value": written, "unit": None})
            continue
        if kind is None:
            if name_written(written, sentence):  # a name that is not the sentence's is left out: nothing worked needs one
                out.append({"path": path, "value": _name_only(written)[:80], "unit": None})
            continue
        if kind == "count":
            listed = rows_listed("rows", entries) if path == "rows.count" else None
            count, reason = (listed, None) if listed and written.lstrip("= ") == str(listed) else (1, None) if written.lstrip("= ").lower() in ("1", "one", "single") and _is_one(key, sentence) else _count(written, sentence, path)
            if reason or unit is not None:
                reasons.append(reason or f"{path} is a count, and takes no unit")
            else:
                out.append({"path": path, "value": count, "unit": None})
            continue
        if path == "applied.load" and re.fullmatch(r"[-+]?0(?:\.0*)?", written) and re.search(r"\bno\s+(?:\w+\s+)?load|\bload\s+off|\bwithout\s+(?:a\s+|any\s+)?load", sentence, re.I):
            out.append({"path": path, "value": 0.0, "unit": None})
            continue
        if path == "safety.factor":
            factor = factor_written(written, unit, sentence)
            if factor is None:
                reasons.append(f"{path}: {written} is not a number the sentence writes")
            else:
                out.append({"path": path, "value": factor, "unit": None})
            continue
        if key in ("diameter", "hole_diameter") and unit in (None, "mm") and (thread := metric_threads(f"M{written.lstrip('Mm')}")) and thread[0] in threads:
            out.append({"path": path, "value": thread[0], "unit": "mm"})  # an M8 bolt is 8 mm across, whatever pitch and length are written after it
            continue
        value, reason = _number(written, sentence, path)
        if reason:
            reasons.append(reason)
            continue
        if kind == "length" and unit is not None and re.fullmatch(r"(?:x\s*)?d(?:ia(?:meters?)?)?|(?:bolt|fastener|hole)?\s*diameters?", unit, re.I):
            if _in_diameters(value, sentence):
                out.append({"path": path, "value": float(value), "unit": DIAMETERS})
            else:
                reasons.append(f"the sentence does not write {written} as a number of bolt diameters")
            continue
        if kind == "ratio":
            if unit is not None:
                reasons.append(f"{path} is a ratio, and takes no unit")
            else:
                out.append({"path": path, "value": float(value), "unit": None})
            continue
        if kind == "length" and unit is None and _in_diameters(value, sentence):
            reasons.append(f"the sentence writes {written} as a number of bolt diameters: its unit is {DIAMETERS}")
            continue
        converted, unit_reason = _unit(unit, sentence)
        converted = converted if unit_reason else _spelled(converted, kind)
        missing = None if unit_reason else _no_unit(value, converted, sentence) or kept_reason(value, converted, sentence, takes=kind, strips=True)
        if unit_reason or missing:
            reasons.append(f"{path}: {unit_reason or missing}")
            continue
        if kind == "N" and key == "load" and converted in FORCE_UNITS:  # a load in kN is a total force, whichever of the two names it was given
            path = f"{str(path).rpartition('.')[0]}.force"
        out.append({"path": path, "value": float(value), "unit": converted})
    return out, reasons


# What the sentence says of one part of the joint by another: "205 GPa all", "the patch is aluminium like the skin". The values are the sentence's own,
# so they are stated, and stand in the step's line before the approval.
_STUFF = r"(?:alumini?um|stainless|steel|titanium|brass|bronze|copper|nickel|magnesium|carbon|glass|composite|laminate|metal)"
_MATERIAL = rf"(?:{_STUFF}|material|alloy|stock)"
_BOLTS = r"(?:bolts?|fasteners?|rivets?|pins?|screws?)"
_SKIN = r"(?:(?:middle|inner|main|base|parent|repaired)\s+)?(?:skin|panel|sheet|plate|part|web|laminate)"
_PATCH = re.compile(r"\b(?:patch|doubler|repair|cover|splice|strap|outer|butt)", re.I)
_LIKE = re.compile(rf"(?<!not )(?<!curved )(?<!shaped )(?<!bent )(?<!thick )(?<!wide )(?<!long )\b(?:like|the\s+same\s+as|same\s+as|identical\s+to)\s+the\s+{_SKIN}\b"
                   rf"|\bsame\s+(?:(?!thick|wid|long|length|size|height|depth|shape)[\w-]+\s+)?{_MATERIAL}\b|\b{_SKIN}['’]s\s+(?:own\s+)?{_MATERIAL}\b", re.I)
_OF_A_MATERIAL = ("modulus", "tension_strength", "bearing_strength", "shear_strength", "material")


def _like_the_skin(sentence: str) -> bool:
    """Whether the sentence says that the patch, or the outer plate, is of the inner one's material: in a clause that names it, and not of the bolts."""
    for clause in re.split(r"(?<!\d)[.;]|[.;](?!\d)|\n", sentence):
        for found in _LIKE.finditer(clause):
            before = [m.group().lower() for m in re.finditer(rf"\b{_BOLTS}\b|{_PATCH.pattern}\w*|\b{_SKIN}\b", clause[:found.start()], re.I)]
            if _PATCH.search(clause) and not (before and re.fullmatch(_BOLTS, before[-1])):
                return True
    return False


def _of_the_skins_material(entries: list[dict[str, Any]], stated: list[dict[str, Any]], table: dict[str, Any]) -> list[dict[str, Any]]:
    """The entries with the skin's modulus and strengths for the outer plate where they state none, from the description or the joint as it stands.
    Nothing where they say it is of another kind."""
    held = {f"members.{side}.{key}": {"path": "", "value": value, "unit": UNIT_SYSTEMS[table["units"]][bolted_kind(f"members.{side}.{key}")][1] if key != "material" else None}
            | ({"from": table["worked_from"][f"members.{side}.{key}"]} if f"members.{side}.{key}" in (table.get("worked_from") or {}) else {})
            for side, member in (table.get("members") or {}).items() for key, value in member.items() if key in _OF_A_MATERIAL}
    said = {entry["path"]: entry for entry in (*stated, *entries)}
    skin = {key: said.get(f"members.inner.{key}") or held.get(f"members.inner.{key}") for key in _OF_A_MATERIAL}
    own = {key: said.get(f"members.outer.{key}") or said.get(f"members.all.{key}") or held.get(f"members.outer.{key}") for key in _OF_A_MATERIAL}
    if own["material"] and skin["material"] and own["material"]["value"] != skin["material"]["value"]:
        return entries
    return [*entries, *({**skin[key], "path": f"members.outer.{key}"} for key in _OF_A_MATERIAL if skin[key] and not own[key])]


def _bolts_too(entries: list[dict[str, Any]], sentence: str) -> list[dict[str, Any]]:
    """The entries with the plates' modulus for the bolts where the sentence gives one for all of it ("205 GPa all", "all steel, 205 GPa") and names
    the bolts of no other material. One said of all the plates is not the bolts'."""
    at = {entry["path"]: entry for entry in entries}
    given = at.get("members.all.modulus") or at.get("members.inner.modulus")
    outer = at.get("members.outer.modulus") or given
    if "bolt.modulus" in at or not given or (given["value"], given["unit"]) != (outer["value"], outer["unit"]):
        return entries
    number = rf"(?<![\d.]){re.escape(f'{given["value"]:g}')}(?:\.0+)?\s*[A-Za-z]+"
    plates = r"\s+(?:\w+\s+){0,3}?(?:plates?|straps?|sheets?|members?|covers?|skins?|laminates?)\b"
    whole = re.search(rf"{number}\s*,?\s*(?:for\s+|in\s+)?(?:(?:them\s+)?all\b(?!{plates})|throughout\b|everything\b|everywhere\b)"
                      rf"|\b(?:all|everything)\b(?!{plates})(?:\s+(?:is|are|of|in|made|it|them|parts?))*\s*{_STUFF}?[\s,:(]*(?:of\s+|at\s+)?{number}", sentence, re.I)
    if not whole:
        return entries
    bolts = {m.group(1).lower() for m in re.finditer(rf"\b({_STUFF})\s+(?:[\w-]+\s+)?{_BOLTS}\b", sentence, re.I)}
    named = {m.group().lower() for m in re.finditer(rf"\b{_STUFF}\b", sentence, re.I)}
    of_all = re.search(rf"\ball\s+(?:\w+\s+){{0,2}}?{_STUFF}\b", whole.group(), re.I)
    if len(named) > 1 or named and not bolts and not of_all:  # another material somewhere, or the plates' said and the bolts' not: asked for
        return entries
    return [*entries, {**given, "path": "bolt.modulus"}]


def _constants_said(entries: list[dict[str, Any]], sentence: str, table: dict[str, Any]) -> list[dict[str, Any]]:
    """The entries without constants for metal plates where nothing says that a plate is metal, neither the sentence nor the joint: rivets alone
    do not say it, and the engine then says which it chose and why. A sentence that states nothing else keeps them."""
    metal = re.search(r"\bmetal|\bconstants?\b|\bhuth", sentence, re.I) or any(e["value"] == "metal" for e in entries if str(e["path"]).endswith(".material")) \
        or any(member.get("material") == "metal" for member in (table.get("members") or {}).values())
    kept = [e for e in entries if metal or not (e["path"] == "stiffness.constants" and str(e["value"]).endswith("_metal"))]
    return kept or entries


_HOLE_WORDS = re.compile(r"\b(?:holes?|(?:re-?|pre-?)?drill\w*|(?:re-?)?ream\w*|(?:re-?)?bor(?:e|es|ed|ing))\b", re.I)
_NOT_DRILLED = re.compile(r"(?:\b(?:without|not?|never|cannot|avoid\w*|instead\s+of|rather\s+than)\b|n['’]t\b)[^.;?!]{0,30}\b(?:(?:re-?)?drill|(?:re-?)?ream|(?:re-?)?bor(?:e|ing)|(?:new|other|bigger|larger)\s+holes?)", re.I)


def _holes_too(entries: list[dict[str, Any]], sentence: str, table: dict[str, Any], sized: bool = False) -> list[dict[str, Any]]:
    """The entries with which holes another bolt goes in, where the joint has a bolt already and the sentence speaks of its holes. The model says whether
    they stay or are drilled anew; what it says stands only on words about holes, and never as new holes where the sentence says none is drilled. Where
    the sentence speaks of holes and the model does not say, both are worked and the weaker counts (`describe_bolted`), as where a sentence speaks of none.
    `sized`: a bolt to be found from the load, whose holes are drilled for it unless the sentence speaks of them."""
    said, rest = next((entry for entry in entries if entry["path"] == "bolt.holes"), None), [entry for entry in entries if entry["path"] != "bolt.holes"]
    at = {entry["path"] for entry in rest}
    if "diameter" not in (table.get("bolt") or {}) or "bolt.hole_diameter" in at or not _HOLE_WORDS.search(sentence):
        return rest
    if said is not None and not (said["value"] == "new" and _NOT_DRILLED.search(sentence)):
        return [*rest, said]
    return [*rest, {"path": "bolt.holes", "value": "open", "unit": None}] if sized or said is not None or "bolt.diameter" in at else rest


# A sentence that is an answer to whose width a force is on, and nothing else: a word in any other sentence is said of something of its own.
_IT_IS = r"(?:(?:it|that|this|the\s+(?:whole\s+|total\s+)?(?:load|force))(?:\s+is|\s+acts|['’]s)?\s+)?(?:(?:the\s+|all\s+)?[\d.,]+\s*(?:k?N|MN|lbf?s?|kips?)(?:\s+is|\s+acts)?\s+)?(?:all\s+)?"
_ANSWERS = (("strip", re.compile(rf"{_IT_IS}(?:(?:on|per|for|over|in)\s+)?(?:(?:each|every|per|a)\s+(?:strip|bay|(?P<strip>[\d.]+)\s*(?:mm|cm|m|in(?:ch(?:es)?)?))|each)(?:\s+(?:of\s+)?(?:its|the|it)(?:\s+(?:joint['’]s\s+)?width)?|\s+of\s+width)?", re.I)),
            ("joint", re.compile(rf"{_IT_IS}(?:(?:(?:on|for|over|across)\s+)?(?:the\s+|its\s+)?(?:whole|entire|full|total)(?:\s+(?:joint|lap|width|thing|plate)|\s+of\s+it)?|(?:on|for)\s+(?:all\s+of\s+it|the\s+joint(?:\s+as\s+a\s+whole)?)|in\s+(?:all|total)|altogether|all\s+of\s+it)", re.I)))


def _answered(entries: list[dict[str, Any]], sentence: str, table: dict[str, Any]) -> str | None:
    """What the message's last sentence answers to whose width the force is on: only where the change before it leaves that question open, and the sentence
    is nothing but the answer. The page sends an answer after the message it was asked of."""
    parts = re.split(r"(?<=[.?!])\s+", sentence.strip())
    if len(parts) < 2:
        return None
    last = re.sub(r"^Whether\b[^:]*:\s*", "", parts[-1]).strip().rstrip(".!").strip()
    said = [(name, found) for name, pattern in _ANSWERS if (found := pattern.fullmatch(last))]
    if len(said) != 1:
        return None
    change = [entry for entry in entries if entry["path"] not in ("applied.force", "applied.width", "applied.width_is")]
    try:
        still = describe_bolted(table, change) if change else table
    except (ValueError, KeyError, TypeError):
        return None
    name, found = said[0]
    number = found.groupdict().get("strip")
    if not force_unclear(still) or number and abs(float(number) - table["applied"]["strip"]) > 1e-6 * float(number):
        return None
    return name


def _width_is(entries: list[dict[str, Any]], sentence: str, table: dict[str, Any]) -> list[dict[str, Any]]:
    """The entries with what a force's width is said, code deciding only where the sentence is plain: "30 kN on every 100 mm of width" is a load per unit
    width, "30 kN on a plate 100 mm wide" is all of it, whatever the width becomes. Any other wording is what the model says it is, or else unclear, and is
    then asked about once the joint has another width (`force_unclear`): the two readings are one until then. The joint's own width is never taken as a
    strip's: that is the one kept with the force, or it is asked for (`_applied`)."""
    at = {entry["path"]: entry for entry in entries}
    rest = [entry for entry in entries if entry["path"] != "applied.width_is"]
    told = (at.get("applied.width_is") or {}).get("value")
    as_said = lambda value: {"path": "applied.width_is", "value": value, "unit": None}  # noqa: E731
    if "applied.load" in at:
        return rest
    open_still = "strip" in (table.get("applied") or {})
    answered = _answered(entries, sentence, table) if open_still else None
    told = answered or (told if told in ("joint", "strip") else None)
    if "applied.force" not in at:
        return [*rest, as_said(told)] if told and open_still else rest
    force = rf"(?<![\d.,]){re.escape(f'{at["applied.force"]["value"]:g}')}(?:\.0+)?(?![\d]|[.,]\d)"
    on, own, held = at.get("applied.width"), at.get("layout.width"), (table.get("layout") or {}).get("width")
    width = on or own
    if width is None:
        if told is None and open_still and re.search(rf"{force}\s*\w+\s+(?:in\s+(?:all|total)|altogether)\b|\btotal\s+(?:load|force)\s+(?:of|is|to)\s+{force}", sentence, re.I):
            told = "joint"
        return [*rest, as_said(told)] if told else rest
    number = rf"(?<![\d.])(?>{re.escape(f'{width["value"]:g}')}(?:\.0+)?(?![\d.]*\d)(?:\s*-?\s*(?:mm|cm|m|in(?:ch(?:es)?)?\.?|ft|\")(?![A-Za-z]))?)"
    a_part = r"(?!\s*-?\s*wide\b)"  # "each 140 mm wide" is how wide the plates are
    strip = re.search(rf"\b(?:every|each|per|any)\s+{number}{a_part}(?!\s+{_WIDE_PARTS}\b)|{number}\s*-?\s*(?:wide\s+)?(?:strip|run|slice|bay)\b|{number}\s*(?:of|along)\s+(?:the\s+|its\s+)?(?:\w+\s+)?(?:width|edge|seam|length)\b", sentence, re.I)
    clause = next((part for part in re.split(r"[;?!]|,(?!\d)|\.(?!\d)", sentence) if re.search(number, part)), "")
    doubt = re.search(rf"\b(?:strips?|bays?|unit|representative|typical|segments?|slices?|modules?|(?:(?:on|in|to|by|for|over|across|through)\s+(?:each|every)|per|any)(?!\s+(?:row|line|column|hole|end|side)s?))\b"
                      rf"|\b(?:each|every)\s+{number}\s*-?\s*wide\s+{_WIDE_PARTS}\b|/\s*{number}|{number}\s*(?:of|along)\b|\b{_PIECES}\s+of\b|{number}\s*-?\s*(?:wide\s+|long\s+)?(?:\w+\s+)?{_PIECES}\b", clause, re.I)
    whole = re.search(rf"{number}\s*-?\s*(?:wide\s+(?:(?!of\b|{_PIECES}\b)\w+\s+){{0,2}}?)?{_WIDE_PARTS}\b(?!\s+width)|\b{_WIDE_PARTS}\s+(?:\w+\s+){{0,3}}?{number}\s*-?\s*wide\b|\b(?:its|whole|full|total|{_WIDE_PARTS}(?:'s)?)\s+(?:whole\s+|full\s+)?width\s*(?:of|is|=|:)?\s*{number}", sentence, re.I)
    alike = on is not None and own is not None and (own["value"], own["unit"]) == (on["value"], on["unit"])
    places = [place for place in written_in(sentence) if place.quantity and abs(place.bare - width["value"]) <= 1e-6 * width["value"]]
    if (alike or on is None or own is None) and any(whole_width(sentence, place) for place in places):
        if alike or on is not None and (strip or doubt) or any(each_width(sentence, place) for place in places):
            strip, doubt, whole, told = None, None, True, "joint"  # a load on each so much width of a joint just that wide is all of its load
        elif strip or doubt:
            strip, doubt, whole = None, None, True  # "the joint's whole 80 mm of width"
    # the number itself is said to be the force's, not only a word of its clause
    few, of_part = r"(?:(?!and\b)\w+\s+){0,2}?", rf"(?:strips?|bays?|unit|{_PIECES})"
    laid = re.search(rf"\b(?:on|over|across|for)\s+(?:an?\s+|the\s+)?{number}", sentence, re.I)
    near = laid or re.search(rf"\b{of_part}\s+{few}{number}|{number}\s*-?\s*{few}{of_part}\b|/\s*{number}", sentence, re.I)
    if told is None and on is None and not near and re.search(r"\b(?:each|every|per)\s+(?:strip|bay)\b", sentence, re.I):
        told = "strip"
    joints = [entry for entry in rest if entry not in (on, own)] + [{**(own or width), "path": "layout.width"}]
    known = held if own is None or own is width else own["value"]  # another width the joint has: the force's is then a strip's
    if strip:
        said = "strip"
    elif on is not None and own is not None and (own["value"], own["unit"]) != (on["value"], on["unit"]):
        said = "joint" if told == "joint" else "strip"
    elif told == "strip" and (whole or on is None and not near):
        return [*joints, as_said("strip")]  # the width beside it is the joint's own: the strip's is the one kept, or is asked for
    elif told and not (told == "joint" and doubt and not answered):
        said = told
    elif own is not None or whole or on is None:
        said = "unclear" if doubt or laid and not whole else "joint"
    else:
        said = "unclear"
    if said == "joint":  # the width is then the joint's own, where it has no other
        plain = told == "joint" or whole and re.search(force, clause)
        return [*joints, as_said("joint")] if open_still and plain else joints
    if said == "unclear" and on is not None and known is not None and own is None:
        return rest  # beside the width the joint has: the engine takes one that differs as a strip's, and one that does not as the joint's
    if on is None or own is not None and own["value"] == on["value"] and own["unit"] == on["unit"]:
        rest = [entry for entry in rest if entry not in (on, own)] + [{**width, "path": "applied.width"}]
    return [*rest, as_said(said)]


def _with_units(entries: list[dict[str, Any]], table: dict[str, Any], whole: bool) -> list[dict[str, Any]]:
    """The entries with a unit system where none is stated: the one the sentence's own units belong to. Every value keeps the unit it was written in."""
    if any(entry["path"] == "units" for entry in entries) or table.get("units") and not whole:
        return entries
    american = {"in", "psi", "ksi", "Msi", "lb", "kip", "lb/in", "kip/in"}
    units = [entry["unit"] for entry in entries if entry["unit"] not in (None, DIAMETERS)]
    if not units:
        return entries if not table.get("units") else [{"path": "units", "value": table["units"], "unit": None}, *entries]
    return [{"path": "units", "value": "US" if sum(unit in american for unit in units) * 2 > len(units) else "mm-MPa", "unit": None}, *entries]


def _bare(entries: list[dict[str, Any]]) -> list[str]:
    """The lengths, stresses and loads of a joint of its own that have no unit: with none in the sentence they cannot be read."""
    return [entry["path"] for entry in entries if entry["unit"] is None and isinstance(bolted_kind(entry["path"]), str) and bolted_kind(entry["path"]) not in ("count", "ratio", "share") and entry["value"]]


def check_bolted_plan(raw: dict[str, Any], sentence: str, table: dict[str, Any], asked: list[tuple[str, str]] | None = None,
                      tried: str | None = None) -> Checked:
    """`_check_bolted_plan`, with the questions the page has asked of this sentence, each with the text the engineer sent after it."""
    with joint_words.answers_to(asked):
        applied = _held(table).get("applied") or {} if table else {}
        return energy_not_load.held_to(raw, sentence, applied.get("load") or applied.get("force"), lambda plan: _check_bolted_plan(plan, sentence, table, tried))


# What an answer needs of a material: a plan that asks for nothing else does not wait for the strengths of a new one.
_OF_NO_STRENGTH = frozenset({"bolts", "movement", "outside"})


def _of_the_material_before(stands: dict[str, Any], entries: list[dict[str, Any]], table: dict[str, Any], whole: bool) -> list[tuple[str, str, str, Any]]:
    """The values another material leaves behind (`bolted_left_behind`), as `material_words` takes them: the part, the value in words, its path and itself."""
    left = bolted_left_behind(table, stands, entries, whole)
    paths = [(f"members.{side}.{key}" if side else f"bolt.{key}", value) for (_, side), values in left.items() for key, value in values.items() if key not in ("name", "material")]
    return [(part, words, path, value) for (part, words), (path, value) in zip(bolted_left_words(stands, left), paths, strict=True)]


def _with_their_workings(entries: list[dict[str, Any]], table: dict[str, Any], of: Callable[[str], str] = str) -> list[dict[str, Any]]:
    """Entries that the engineer did not write, each a value the joint holds, with how that value was worked (ADR-0236 amendment 14). `of`: the path a value is taken from,
    where it is another part's."""
    told = table.get("worked_from") or {}
    return [entry | ({"from": told[of(entry["path"])]} if of(entry["path"]) in told else {}) for entry in entries]


_KEYS = {"inner": ("members", "inner"), "outer": ("members", "outer"), "bolt": ("bolt", None)}


def _held_names(table: dict[str, Any]) -> dict[str, str | None]:
    """What each part is known to be made of, by its name and its kind of material; None where it has no name."""
    rows = {"inner": (table.get("members") or {}).get("inner") or {}, "outer": (table.get("members") or {}).get("outer") or {}, "bolt": table.get("bolt") or {}}
    return {part: f"{row['name']} {row.get('material') or ''}" if row.get("name") else None for part, row in rows.items()}


Carried = tuple[tuple[str, set[str]], ...]
_THROUGHOUT = re.compile(r"\b(?:throughout|every(?:where|thing)|whole|entire(?:ly)?|(?:all|both)\s+(?:(?:in|of|from|made|parts?|plates?)\s+)*$|all\s+(?:over|round|through))\b|\b(?:all|both)\s+(?:(?:in|of|from|made)\s+)*$", re.I)
_GOES_ON = r"\b(?:patch|doubler|splice|joint|lap|straps?|covers?|(?:outer|cover|splice)\s+plates?)\s+(?:[\w-]+\s+){0,3}?(?:for|on|onto|over|of|to)\s+(?:an?|the|our|this)\s+(?:[\w/-]+\s+){0,3}?$"
_STAYS = re.compile(r"\W+(?:stays?|as\s+(?:it\s+)?(?:is|was)|as\s+they\s+are|unchanged|the\s+same)\b", re.I)


def _beyond(sentence: str, one: material_words.Named, carried: set[str], parts: tuple[str, ...]) -> tuple[str, ...]:
    """The parts a name is said of beside those a design's option or a comparison has it for (`carried`): "brass outer plates and a brass middle plate"
    planned with the outer ones alone. A name of no part is of every part where the sentence says throughout, whole, both or the like, and a part that
    is only what the design goes on ("a patch for the skin: titanium or steel") is not one of them."""
    at = [match.start() for match in re.finditer(re.escape(one.name), sentence)] or [0]
    if not one.parts:
        around = [part for start in at if (match := re.search(r"[^.?!;]*$", sentence[:start])) for part in (match.group(), re.split(r"[.?!](?=\s|$)|;", sentence[start + len(one.name):])[0])]
        said = any(_THROUGHOUT.search(words) for words in around) and not re.search(rf"{re.escape(one.name)}\s*(?:,|\bor\b|\band\b)\s*(?:or\s+)?[\w-]+\W+(?:both|all)\b", sentence, re.I)
        return tuple(part for part in parts if said and part not in carried)
    more = tuple(part for part in one.parts if part not in carried)
    if set(one.parts) & carried or not more:
        return more
    return tuple(part for part in more if not all(_only_what_it_goes_on(sentence, start, start + len(one.name), part) for start in at))


def _only_what_it_goes_on(sentence: str, start: int, stop: int, part: str) -> bool:
    """Whether the part stands before a name only as what the design goes on, or as one that stays, and not in the name's own piece of the sentence."""
    before = re.split(r"[.?!](?=\s|$)|;", sentence[:start])[-1]
    own = re.split(r"[:,(]|\b(?:or|either|and)\b", before)[-1] + " " + re.split(r"[:,;.(]|\b(?:or|and)\b", sentence[stop:])[0]
    if part in material_words.parts_of(own):
        return False
    places = [match for pattern, of in material_words._PARTS if part in of for match in pattern.finditer(before)]
    if not places:
        return False
    last = max(places, key=lambda match: (match.end(), match.end() - match.start()))
    return re.search(_GOES_ON, before[:last.start()], re.I) is not None or _STAYS.match(before, last.end()) is not None


def _of_a_part_not_known(sentence: str, name: str) -> bool:
    """Whether a material is said of a word for a part that this joint has for neither plate, in a piece of the message that names no other: "each strap
    carries 15 kN, the bracket is titanium now". Which plate that is nobody has said, and the strap beside it is no answer."""
    return any(name.lower() in piece for piece in _of_no_part(sentence))


@lru_cache(maxsize=64)
def _of_no_part(sentence: str) -> tuple[str, ...]:
    """The pieces of a sentence with such a word, in lower case."""
    pieces = re.split(r"[,;:()]|[.?!](?=\s|$)|\b(?:and|but|while|whereas|then|with)\b", sentence, flags=re.I)
    return tuple(piece.lower() for piece in pieces if re.search(rf"(?<![\w-]){material_words._PART_WORDS}(?![\w/-])", piece, re.I) and not material_words.parts_of(piece))


def _parts_changed(sentence: str, table: dict[str, Any], entries: list[dict[str, Any]], carried: Carried = ()) -> dict[str, str]:
    """The parts whose material the sentence's words may change, each with those words: every word that is no plain one (`material_words.named`) is set
    beside each part it is said of and what that part is known to be, and one said of no part beside them all. `carried` are the names that a
    comparison or a design has as its own, each for the parts it is of there: one said of another part too is a change of that one. The parts of a
    plan that says so are found by the engine: this is for the plan that does not."""
    out: dict[str, str] = {}
    held = _held_names(table)
    used = frozenset(float(entry["value"]) for entry in entries if isinstance(entry["value"], (int, float)))
    given = material_words.answered(entries) == "given"
    answered = material_words.answered_parts()
    for one in material_words.named(sentence, tuple(held.values()), used):
        if one.which and any(material_words.is_named(one.name, name) for name in held.values()):
            continue  # "the steel plate", of which there is one: that one is meant
        parts = one.parts
        if {*held} >= {"inner", "outer"} and _of_a_part_not_known(sentence, one.name):
            parts = ("inner", "outer")
        if has := [of for name, of in carried if material_words.is_named(one.name, name)]:
            parts = () if one.lost else _beyond(sentence, one, set().union(*has), tuple(held))
            if not parts:
                continue
        if not parts and one.name in answered:  # an answer that names it is of the parts it was asked of
            continue
        if not parts and given:  # the answer says of which part, by the values it gives
            told = {path[:2] for entry in entries if material_words.of_a_material(entry["path"]) and (path := bolted_path(entry["path"]))}
            parts = tuple(part for part, (name, side) in _KEYS.items() if told & {(name, side), (name, "all")})
        elif not parts:
            parts = tuple(material_words.parts_of(answered)) or tuple(held)
        for part in parts:
            if one.lost:
                changed = held[part] is None or material_words.is_named(one.name, held[part])
            else:
                changed = not (one.which and held[part] is None) and not material_words.is_named(one.name, held[part])
            if changed:
                out.setdefault(part, f"not {one.name}" if one.lost else one.name)
    return out


def _with_the_new_names(entries: list[dict[str, Any]], sentence: str, table: dict[str, Any], carried: Carried, alike: list[Alike], as_written: Callable[[str], str] = str) -> tuple[list[dict[str, Any]], list[str]]:
    """The entries with the name of a material the sentence may give a part, where the plan says nothing that tells it from the one before and values
    of that one would stay: the middle plate for a brass one, planned as its thickness alone, or the bolts beside it left out. And those names."""
    names = []
    changed = {part: one.words for one in alike for part in one.parts}  # a part said to be as another part is
    for part, name in {**_parts_changed(sentence, table, entries, carried), **changed}.items():
        key, side = _KEYS[part]
        path, name = f"members.{side}.name" if side else "bolt.name", as_written(name)
        if (key, side) in bolted_left_behind(table, describe_bolted(table, entries, keep=True), entries):
            continue
        new = [*(entry for entry in entries if entry["path"] != path), {"path": path, "value": name[:80].strip(), "unit": None}]
        left = bolted_left_behind(table, describe_bolted(table, new, keep=True), new).get((key, side)) or {}
        if set(left) - {"name", "material"}:
            entries, names = new, [*names, name]
    return entries, list(dict.fromkeys(names))


def _strengths_that_stay(table: dict[str, Any], stands: dict[str, Any], entries: list[dict[str, Any]], sentence: str, told: list[tuple[str, str, str, Any]]) -> str:
    """The strengths given before of each plate or bolt the change speaks of, which stay, for the end of the step's line: an engineer sees there what
    the reading of the words has missed. `told` are those the line says already."""
    spoken = material_words.parts_of(" ".join(words for words in re.split(r"(?<=[.?!])\s+", sentence) if not words.endswith("?")))
    paths = [path for entry in entries if (path := bolted_path(entry["path"]))]
    spoken |= {part for part, (name, side) in _KEYS.items() if any(path[0] == name and path[1] in (side, "all") for path in paths)}
    stated, said = {entry["path"] for entry in entries}, {path for _, _, path, _ in told}
    left = {}
    for part in _KEYS:
        key, side = _KEYS[part]
        before = (table.get(key) or {}).get(side) or {} if side else table.get(key) or {}
        now = (stands.get(key) or {}).get(side) or {} if side else stands.get(key) or {}
        root = f"{key}.{side}" if side else key
        stay = {name: now[name] for name in now if name.endswith("strength") and name in before and not {f"{root}.{name}", f"members.all.{name}" if side else ""} & (stated | said)}
        if part in spoken and stay:
            left[(key, side)] = stay
    return material_words.stay([(part, words, "", None) for part, words in bolted_left_words(stands, left)])


def _strengths_an_answer_uses(stands: dict[str, Any], words: str, line: str) -> str:
    """The strengths of each plate or bolt that a question speaks of, for the end of its step's line, but for those `line` says already."""
    paths = [{"path": f"{'.'.join(filter(None, _KEYS[part]))}.name", "value": None} for part in _KEYS if part in material_words.parts_of(words)]
    left = [(entry, _strengths_that_stay(stands, stands, [entry], "", [])) for entry in paths]
    parts = [entry for entry, said in left if said and said.removeprefix(". ").rsplit(" stay", 1)[0].lower() not in line.lower()]
    used = _strengths_that_stay(stands, stands, parts, "", []).removeprefix(". ").rsplit(" stay", 1)[0] if parts else ""
    return f". The answer uses {used[0].lower()}{used[1:]}" if used else ""


def _plates_or_bolts(paths: list[str]) -> set[str]:
    """The parts that a design's option states, by its paths: the bolts only where it states no plate."""
    keys = {path[:2] for each in paths if (path := bolted_path(each))}
    plates = {side for side in ("inner", "outer") if keys & {("members", side), ("members", "all")}}
    return plates or ({"bolt"} if any(name == "bolt" for name, _ in keys) else set())


def _options(steps: list[Any]) -> list[tuple[str, set[str]]]:
    """Each option of the plan's designs, as the plan has it: its name and the parts it states."""
    cases = [case for step in steps if isinstance(step, dict) and step.get("tool") == "design" and isinstance(step.get("args"), dict) for case in step["args"].get("cases") or [] if isinstance(case, dict)]
    return [(str(case.get("name") or ""), _plates_or_bolts([str(entry.get("path")) for entry in case.get("stated") or [] if isinstance(entry, dict)])) for case in cases]


def _carried(steps: list[Any], table: dict[str, Any]) -> Carried:
    """The names of the materials that the plan's comparisons and designs have as their own, each with the parts it is of there: of those it is no
    change of the joint as it stands."""
    out = [(name, stated | material_words.parts_of(name) or {"outer"}) for name, stated in _options(steps)]
    for step in steps:
        args = step.get("args") if isinstance(step, dict) else None
        if isinstance(args, dict) and step.get("tool") == "compare":
            path = next((str(entry.get("path")) for entry in args.get("stated") or [] if isinstance(entry, dict)), "")
            if _of_materials(str(step.get("quote") or ""), path, table):
                out.append((str(step["quote"]), _plates_or_bolts([path])))
    return tuple(out)


_PLATES = r"(?:plates?|sheets?|members?|bars?|panels?|skins?|parts?|laminates?|webs?)"
_A_PART = rf"(?>(?:(?:other|base|parent|repaired|original)\s+{_PLATES}\b|\b(?:panel|web)\b|{'|'.join(f'(?:{pattern.pattern})' for pattern, _ in material_words._PARTS[:3])})(?:\s+{_PLATES}\b)?)"  # taken whole: "the middle" of "the middle plate's data" is no part by itself
_THE_PART = rf"(?:(?:that|those|the\s+ones?|it\s+is)\s+(?:of|for|in|on)\s+|(?:is\s+)?(?:used\s+)?(?:for|in|on|of)\s+)?(?:the|our|this|that)\s+(?P<part>{_A_PART})"
_ENDS = r"(?!['’]|\s+(?:thick|wid|size|length|gauge))"
_SURELY = (re.compile(rf"\b(?:the\s+)?same\s+(?:(?!thick|wid|long|length|size|height|depth|shape)[\w-]+\s+)?{_MATERIAL}\s+(?:as|like)\s+{_THE_PART}(?:{_ENDS}|['’]s?(?:\s+{_MATERIAL}\b|(?=\s*(?:[.,;?]|$))))", re.I),
           re.compile(rf"(?:^\s*|\b(?:of|in|to|out\s+of|(?:made|cut)\s+from|us(?:e|ing)|with|take)\s+)(?:the|our)\s+(?P<part>{_A_PART})['’]s?\s+(?:own\s+)?{_MATERIAL}\b(?!\s+(?:strength|modul|thick))", re.I),
           re.compile(rf"(?:^\s*|\b(?:of|in|to|out\s+of|(?:made|cut)\s+from|us(?:e|ing)|with|take)\s+)the\s+(?:same\s+)?{_MATERIAL}\s+(?:of|in|used\s+(?:for|in))\s+(?:the|our)\s+(?P<part>{_A_PART}){_ENDS}", re.I))
_PERHAPS = re.compile(rf"(?<!thick )(?<!wide )(?<!long )(?<!thin )(?:\b(?:like|match(?:es|ed|ing)?(?:\s+(?:to|with))?|mirror(?:s|ing)?|cop(?:y|ies)\s+of|(?:the\s+)?(?:same|identical|equal|equivalent|similar)\s+(?:as|to|with))\s+{_THE_PART}{_ENDS}"
                      rf"|\b(?:the|our)\s+(?P<whose>{_A_PART})['’]s?\s+(?:own\s+)?(?:{_MATERIAL}|grade|temper)\b(?!\s+(?:strength|modul|thick))"
                      rf"|\b(?:on|to|in|of|with|from|by|per|us(?:e|es|ing)|tak(?:e|es|ing)|ha(?:s|ve|ving))\s+(?:the|our)\s+(?P<those>{_A_PART})['’]s?\s+(?:own\s+)?(?:data|spec\w*|propert\w+|values?|allowables?|stuff|sort|kind|type|make-?up)\b"
                      rf"|\b(?:with|ha(?:s|ve|ving))\s+(?:the|our)\s+(?P<theirs>{_A_PART})['’]s?\s+(?:own\s+)?(?:strengths?|modul\w+|stiffness)\b)", re.I)
_SAME_FOR = re.compile(rf"\b(?:of|in|from)\s+(?:the\s+|one\s+)?same\s+{_MATERIAL}\b(?!\s+(?:as|like|thick|strength|modul))", re.I)
_UNSURE = re.compile(r"\b(?:not|never|no\s+longer|instead|rather|except|unless|other\s+than|different|almost|nearly|similar|half|twice|times|if\s+possible|maybe|perhaps|or)\b|n['’]t\b|\b(?:strong|stiff|soft|hard|weak|tough|light|heavi|better|worse|cheap)\w*er\b|^\W*(?:is|are|was|were|do|does|did|why|can|could)\b", re.I)
_DIMENSION = r"(?:thick|thin|wide|narrow|long|short|deep|large|big|small)(?:n?er|r)?|thickness|width|length|depth|size|gauge|(?:edge|end)\s+distances?"
_SIZE_OR_PLACE = re.compile(rf"\b(?:{_DIMENSION})\s+(?:as|than|of|to|like|with)\s+(?:(?:that|those)\s+of\s+)?(?:the|our|an?)?\s*{_A_PART}(?!['’]s?\s+(?!(?:{_DIMENSION})\b))"
                            rf"|\b(?:the|our)\s+{_A_PART}['’]s?\s+(?:{_DIMENSION})\b"
                            rf"|(?:\b(?:each|either|both|one|every)\s+(?:sides?|faces?|ends?)\s+of|\b(?:over|under|above|below|around|across|beside|between|through))\s+(?:the|our|an?)\s+{_A_PART}(?!['’]|\s+{_MATERIAL})"
                            rf"|(?:^|\b(?:bolts?|screws?|fasteners?|rivets?|pins?|patch|doubler|straps?|covers?|plates?|holes?|mm|thick|bolted|fastened|fitted|clamped|laid)\s+)(?:on|onto|in|to)\s+(?:the|our|an?)\s+{_A_PART}(?!['’]|\s+{_MATERIAL})"
                            rf"|(?:\b(?:with|and)|,)\s+(?:the|our|an?)?\s*{_A_PART}\s+(?:(?:at|of|is|being)\s+)?[\d.]+\s*(?:mm|cm|in(?:ch(?:es)?)?|\")(?:\s+(?:{_DIMENSION}))?", re.I)

# The words that may stand in one sentence with "of the same alloy as the middle plate" and leave it sure: of a size, a load, a count, the parts, and what joins
# them. Any other may turn it ("annealed", "had before", "of the last joint", "on the other wing"), and the engineer is then asked: no list of the words that turn it is complete.
_BESIDE = frozenset("""
a an the our this these it they we i us me my you that's each every both all and with at of in for to on by per but also then now please so
make made making set use using take put change choose design size sized give get find show tell work out calculate compute check report want need would like let let's is are be being have having will should must can
new same one plate plates sheet sheets strap straps bolt bolts fastener fasteners hole holes row rows column columns joint splice lap repair
thick thickness wide width long length diameter pitch spacing edge end distance distances net gross section
load loads force carry carries hold holds fail fails failure tension compression margin margins what how which much many first does do total
""".split())
_FULL_STOP = re.compile(r"[.?!](?=\s|$)")
_ELSEWHERE = re.compile(r"\s*(?:of|in|on|from|to|will|has|have|having|had|is|are|was|were|can|should|must)\b|.*\bjoints?\s+(?:no\.?\s*|number\s+)?(?:\d|[A-Z]\b)", re.S)  # "the middle plate of joint 2": another one than this joint's
_TIED = re.compile(r"\b(?:same|alike|likewise|otherwise|identical\w*|equal|equivalent|match\w*|cop(?:y|ies|ied)|its|(?:as|like|to|with)\s+it|grades?|tempers?|spec\w*|stuff|data|propert\w+|strong|stiff|materials?|metals?|alloys?|stock)\b", re.I)
_AS_NOW = re.compile(rf"\b(?:the\s+)?(?:same|present|current|existing)\s+{_MATERIAL}\s+as\s+(?:now|before|it\s+is|they\s+are)\b|\bas\s+(?:it\s+is|they\s+are)\b", re.I)
_ALL_ALIKE = re.compile(rf"\b(?:alike|likewise)\b|\bsame\s+(?:materials?|metals?|alloys?|stock|stuff|grade)\b(?!\s+as\b)|\b(?:base|parent|native)\s+(?:{_MATERIAL}|metals?)\b", re.I)
_CENTRE = re.compile(r"\bcent(?:re|er)\b(?!\s*(?:-|to\b|line|distance|spacing|plate|sheet|member|bar|one))|\b(?:the\s+)?(?:one\s+)?in\s+the\s+cent(?:re|er)\b", re.I)
_CUTS = re.compile(r"[,;:()]|[.?!](?=\s|$)|\b(?:and|but|while|whereas|then|with)\b", re.I)
_STOPS = re.compile(r"[,;:()]|[.?!](?=\s|$)|\b(?:and|but|while|whereas|then)\b", re.I)
# A list here has at most 60 numbers: a longer one is a table, and each of its numbers would be tried with all that follow it.
_LENGTH_OR_LOAD = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?:\s*/\s*\d+)?(?:\s*(?:,|or|and|to|x)\s*\d[\d.]*){0,60}\s*-?\s*(?:mm|cm|m|in(?:ch(?:es)?)?|ft|mils?|k?N|MN|lbf?s?|kips?|\"|″)(?:\s*(?:/|per)\s*(?:mm|cm|m|in(?:ch)?|ft))?(?![\w/]|\s*(?:[/^*×·]|\d|per\s+(?!(?:bolts?|fasteners?|rivets?|screws?|rows?|columns?|holes?|plates?|sides?)\b)))|\bM\s?\d{1,2}(?=\s+(?:steel\s+)?(?:bolts?|fasteners?|screws?))|(?<=bolts\sare\s)M\s?\d{1,2}\b|(?<=bolts\sof\s)M\s?\d{1,2}\b|(?<=bolt\sis\s)M\s?\d{1,2}\b", re.I)
_A_SIGN = re.compile(r"[^\w\s.,;:?!()'’\"“”″-]")  # "%", "^", "/", "+", "=", "~": what is left of a sum, a share or a unit that was not read
_SAFETY = re.compile(r"\b(?:safety\s+factor|factor\s+of\s+safety)(?:\s+(?:of|is|=|at)\s*)?\s*\d+(?:\.\d+)?\b", re.I)
_VALUE = re.compile(r"\b(?:an?\s+|the\s+)?(?:(?:tension|tensile|bearing|shear)\s+)?(?:strength|modulus|stiffness)\s+(?:of|is|=)?\s*\d[\d,.]*+\s*(?:[kMG]?Pa|[kM]?si)\b|\b\d[\d,.]*+\s*(?:[kMG]?Pa|[kM]?si)(?:\s+in\s+(?:tension|bearing|shear))?\b", re.I)
_SAME_SIZE = re.compile(rf"\b(?:the\s+)?(?:same|equal)\s+(?:{_DIMENSION}|loads?|pitch|spacing|holes?|diameter|rows?|layout)\b(?!\s+(?:and|&))", re.I)
_KEEPS = re.compile(r"\b(?:keep\w*|kept|stay\w*|remain\w*|leav\w+)\b(?:(?![,;.]).)*?\b(?:(?:the\s+)?same|unchanged|untouched|alone|as\s+(?:it|they)\s+(?:is|are|was|were)|as[\s-]is)\b|\bas\s+(?:it|they)\s+(?:is|are|was|were)\b|\bas[\s-]is\b(?!\s+(?:the|our)\b)"
                    r"|\b(?:unchanged|untouched)\b|\b(?:does|do|did|will)(?:\s+not|n['’]t)\s+change\b", re.I)
_KEPT_BESIDE = re.compile(rf"\bwith\s+(?:the|our)\s+{_A_PART}\s+(?:as\s+(?:it|they)\s+(?:is|are|was|were)|unchanged|untouched)\b", re.I)
_THE_SAME_ONE = re.compile(rf"\bsame\s+(?=(?:\d[\d./]*\s*(?:mm|in)\s+)?{_A_PART})", re.I)  # "with the same middle plate"
_NO_NAME = re.compile(r"(?:the\s+)?(?:same\s+)?(?:materials?|metals?|alloys?|stock|stuff)", re.I)  # they name no material of their own
_ALSO_SIZED = re.compile(r"^\W*also\s+(?=(?:make|set|change|thin|thicken|widen)\b)", re.I)
_ON_THE_SKIN = re.compile(r"\W*(?:for|on|onto|over)\s+(?:an?|the|our)\s+(?:[\w-]+\s+)?(?:skin|panel|web)\W*", re.I)
_KEEPS_REST = re.compile(r"\b(?:everything|all|anything)\s+else\b(?:\s+(?:is|stays?|being|kept|remains?))*\s*(?:the\s+same|equal|unchanged|constant|fixed|as\s+(?:it\s+)?(?:is|was)|as\s+before)?|\b(?:the\s+)?rest\b(?:\s+of\s+(?:the|it)(?:\s+joint)?)?\s+(?:(?:is|are|stays?|kept|remains?)\s+)*(?:the\s+same|unchanged|as\s+(?:it\s+)?(?:is|was)|as\s+before|stays?|remains?)\b"
                         r"|\b(?:keep|leave|keeping|leaving)\s+(?:all\s+|everything\s+)?(?:the\s+)?(?:rest|others?|else)\b", re.I)
_LIKE_SAID = re.compile(rf"\b(?:same|similar\w*|alike|like\w*|identical\w*|ditto|equal\w*|equivalent|match\w*|cop(?:y|ies|ied)|repeat\w*|follow\w*|also|too|as\s+well|so|others?|too|again|both|all|values?|data|properties|grade|temper|stuff|{_MATERIAL})\b", re.I)
_FEW = re.compile(rf"\b(?:all|both|each|every|whole|entire|(?:the\s+)?others?|either|remaining|rest\s+of\s+the)\s+(?:of\s+)?(?:the\s+|our\s+)?(?:other\s+)?(?:(?:\d+|two|three|four|five|six)\s+)?(?:(?:outer|cover|splice)\s+(?:plates?|ones?)|straps?|covers?|bolts?|fasteners?|rivets?|screws?|loads?|forces?|rows?|columns?|holes?|sides?|ends?|edges?|faces?|sizes?|dimensions?|distances?|margins?|checks?|modes?|cases?|options?|ways?|directions?|width|length|thickness|time)\b"
                  rf"|\b(?:in|at|after|of)\s+all\b(?!\s+(?:the\s+)?(?:(?:two|three)\s+)?{_PLATES})(?=\W|$)|\b(?:on|for)\s+the\s+whole\s+(?:joint|splice)\b(?=[^,;.]*\b(?:N|kN|lbf?|loads?)\b)", re.I)
_EVERY = re.compile(r"\b(?:all|both|each|every(?:thing|where|one)?|whole|entire(?:ly)?|throughout|complete(?:ly)?|the\s+lot|across\s+the\s+board|(?:the\s+)?others?|the\s+rest|the\s+remaining|the\s+set)\b", re.I)
_EVERY_PLATE = re.compile(rf"\b(?:all|both|each|every)\s+(?:of\s+)?(?:the\s+)?(?:(?:two|three)\s+)?{_PLATES}\b|\ball\s+three\b|\b(?:everything|everywhere|throughout|the\s+lot|across\s+the\s+board)\b", re.I)
# What a piece of a sentence may say of a part beside another one's new material and leave it as it is: of its size, its place, its load, or that it stays. `_SAYS_IT` are those of
# them that say something; one with none of these ("and the middle plate") leaves open what is meant.
_ITS_OWN = frozenset("""
a an the our is are was be being of in at on to from by per for has have it its if when please now only just still
keep keeps keeping kept stay stays staying remain remains remaining leave leaves leaving make making made set put change changes changing thin thicken get gets give
thick thickness thicker thinner wide width wider long length edge edges end ends distance distances pitch spacing apart row rows hole holes diameter size sizes net gross section number count across between through
load loads loaded force forces carry carries carried take takes hold holds fail fails failure break breaks failed first where what which how much many does do will would can could should margin margins safety most least matter matters or share stress stresses bearing tension shear compression
tell me show find work out calculate want need held joined fastened bolted clamped bolt bolts plate plates one ones two three four five six eight
""".split())
_SAYS_IT = frozenset("keep keeps keeping kept stay stays staying remain remains remaining load loads loaded force forces fail fails failure break breaks failed stress stresses margin margins row rows hole holes pitch spacing two three four five six eight".split())
_OF_THE_OTHER = re.compile(r"\b(?:of|from|in|to|by|with)\s+(?:it|that|this|them|those|these|one)\b(?!\s+\w)|\b(?:is|are|be)\s+(?:it|that|this|one|those|these|them)\b(?!\s+(?:row|bolt|hole)s?\b)", re.I)  # beside a new material: "4 mm thick from it"
_POINTS_BACK = re.compile(rf"\b(?:they|them|their|these|those|it|its|both|all|{_MATERIAL})\b", re.I)
_BARE = frozenset("a an the our is are for on in of to one ones plate plates bolts bolt".split())
_BEFORE = frozenset("""
the our a an and but or on over under above below through around across between beside onto into in to at if is are was does do did what where when which while because so since then than that as_is
make keep leave change set put give gives thin thicken widen bolt bolts plate load loads force stress failure fails fail breaks margin carry carries for now
""".split())


@dataclass(frozen=True)
class Alike:
    """Words that say a part is as another part is: the parts, the one they are as, the words themselves and where they stand. `sure`: they say that the
    material is the same, and of which plate, with nothing beside that could turn it."""

    parts: tuple[str, ...]
    of: str | None
    words: str
    span: tuple[int, int]
    sure: bool


def _which(words: str, target: str | None = None) -> str | None:
    """The one part that words name; "the other plate" is the one beside `target`."""
    if re.match(r"\s*other\b", words, re.I):
        return {"outer": "inner", "inner": "outer"}.get(target or "")
    if re.search(rf"\b(?:base|parent|repaired|original)\s+{_PLATES}\b|\b(?:panel|web)\b", words, re.I):
        return "inner"
    return next((of[0] for pattern, of in material_words._PARTS[:3] if pattern.search(words)), None)


_A_FEW = r"(?:[1-9]|1[0-2]|two|three|four|five|six|seven|eight|nine|ten|twelve)"
_A_COUNT = re.compile(rf"(?<![\w.,/]){_A_FEW}(?:\s*(?:x|by|or)\s*{_A_FEW})?\s+(?:(?:rows?|columns?)\b(?:\s+of\s+{_A_FEW}(?=\s*(?:[.,;?!)]|$)))?|(?:bolts?|fasteners?|rivets?|screws?|pins?|holes?)\b)"
                      rf"|(?<![\w.,/])(?:2|3|two|three)\s+(?:outer\s+|middle\s+|inner\s+|cover\s+)?(?:plates?|sheets?|straps?)\b"
                      rf"|\b(?:rows?|columns?)\s*[:=]\s*{_A_FEW}(?![\w/]|[.,]\d)", re.I)  # a bare number that counts something; any other may be a strength without its unit


# One number and its unit, or a fraction of an inch: whatever else a number is joined to a size by, "43, 1.5 mm", "43 / 8 mm", "43 or 8 mm", is two.
_ONE_SIZE = re.compile(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?(?:\s*-?\s*[a-z]+|[\"″])(?:\s*(?:/|per)\s*[a-z]+)?|\d{1,2}\s?/\s?(?:2|4|8|16|32|64)\s*-?\s*(?:in(?:ch(?:es)?)?|\"|″)|M\s?\d{1,2}", re.I)


def _measured(match: re.Match[str]) -> str:
    """What is left of a length or a load once it is read: nothing, or a sign where a number in it may be another thing's, as "43, 1.5 mm thick",
    "43 or 200 mm wide" and "43 in tension" may be a strength without its unit."""
    said, after = match.group(), match.string[match.end():]
    several = not _ONE_SIZE.fullmatch(said)
    inches = re.search(r"\d\s*in$", said, re.I) and re.match(rf"\s+(?!(?:{_DIMENSION}|diameter|apart|bolts?|holes?|pitch|spacing|and|or)\b)[a-z]", after, re.I)
    return " = " if several or inches else " "  # a sign, which `_only_beside` never takes


_BOLTS_STAY = re.compile(r"\W*(?:(?:and|please)\s+)*(?:(?:keep|leave|use|with)\s+(?:(?:the|our|all|same|present|existing)\s+)*(?:bolts?|fasteners?)(?:\s+(?:(?:the\s+)?same|unchanged|as\s+(?:it\s+is|they\s+are)|as\s+is))?"
                         r"|(?:(?:the|our|all)\s+)*(?:bolts?|fasteners?)\s+(?:(?:stays?|remains?|is|are)\s+)(?:(?:the\s+)?same|unchanged|as\s+(?:it\s+is|they\s+are))|(?:the\s+)?same\s+(?:bolts?|fasteners?))\W*", re.I)  # a whole sentence, and nothing more


def _only_beside(words: str, held: str | None = None) -> bool:
    """Whether words are only those of `_BESIDE`, of a count, a length, a load or a safety factor, of the parts, and of the name `held`. A share, a stress
    or a number of nothing ("80 %", "300 MPa", "43500 lbf/in^2", "0.8 of it") is none of them, and no more is a sign beside a number that is not punctuation."""
    if "\n" in words.strip():  # a line is a sentence of its own, with or without its full stop
        return all(_only_beside(line, held) for line in words.splitlines())
    sized = _LENGTH_OR_LOAD.sub(_measured, _SAFETY.sub(" ", words))
    left = re.sub(_A_PART, " ", _A_COUNT.sub(" ", sized), flags=re.I)
    return all(token.lower().replace("’", "'") in _BESIDE or held and material_words.is_named(token, held) for token in material_words._TOKEN.findall(left)) and not _A_SIGN.search(left)


def _something_added(message: str, table: dict[str, Any]) -> bool:
    """Whether a message says anything beside its likenesses that is not only of a size, a load or a count, in any of its sentences: "They are annealed.",
    "Take 80 % of the strength.", "Both come from the last joint.", "Halve the strength at the bolts."."""
    held = _held_names(table)
    message = _without(message, _alike(message, table))
    for words in _FULL_STOP.split(message):
        if not _only_beside(words, f"{held['inner'] or ''} {held['outer'] or ''}") and not _BOLTS_STAY.fullmatch(words):
            return True
    return any(one.parts != ("bolt",) and not any(material_words.is_named(one.name, held[part]) for part in ("inner", "outer")) for one in material_words.named(message, tuple(held.values())))


def _alike(text: str, table: dict[str, Any], own: tuple[str, ...] = (), touched: tuple[str, ...] = ()) -> list[Alike]:
    """Every place where `text` says that a part is as another part is. `own` are the parts of a design's option, whose words `text` is; `touched` those
    a description states values of, for words that name only the other one. It is sure only where every word beside it is one of `_BESIDE`."""
    found = [(match, True) for pattern in _SURELY for match in pattern.finditer(text)]
    found += [(match, False) for match in _PERHAPS.finditer(text) if not any(match.start() < one.end() and one.start() < match.end() for one, _ in found)]
    out: list[Alike] = []
    for match, sure in sorted(found, key=lambda each: (each[0].start(), -each[0].end())):
        if out and match.start() < out[-1].span[1]:
            continue
        before, after = material_words._SENTENCE.split(text[:match.start()])[-1], material_words._SENTENCE.split(text[match.end():], maxsplit=1)[0]
        words = next((part for part in match.groupdict().values() if part), "")
        near = [(one.end(), part) for pattern, of in material_words._PARTS[:3] for one in pattern.finditer(before) for part in of]
        next_to = re.match(rf"\s*,?\s*(?:for|on|in)\s+(?:the\s+|our\s+|both\s+)*(?P<part>{_A_PART})", after, re.I)
        later = [(one.start(), part) for pattern, of in material_words._PARTS[:3] for one in pattern.finditer(after) for part in of]
        first = own or ((_which(next_to.group("part")),) if next_to else (max(near)[1],) if near else (min(later)[1],) if later else ())
        of = _which(words, first[0] if len(first) == 1 else None)
        said = bool(first) and set(first) != {of}
        parts = tuple(part for part in first if part != of) or tuple(part for part in touched if part != of) or tuple(part for part in ("outer", "inner") if part != of)[:1]
        joined = [part for pattern, one in material_words._PARTS[:3] for part in one if re.search(rf"(?:{pattern.pattern})\s*(?:,|&|\band\b|\bor\b)", before, re.I) and part not in (*parts, of)]
        stuff = [word.group() for word in re.finditer(rf"\b{_STUFF}\b", match.group(), re.I) if word.group().lower() != "metal"]
        name = _held_names(table).get(of or "")
        around = _FULL_STOP.split(text[:match.start()])[-1], _FULL_STOP.split(text[match.end():], maxsplit=1)[0]
        turned = not all(_only_beside(each, name) for each in around) or _ELSEWHERE.match(around[1]) and not next_to
        beside = turned or _UNSURE.search(before) or _UNSURE.search(after) or of not in ("inner", "outer") or len(parts) != 1 or parts[0] == "bolt" or joined
        out.append(Alike((*parts, *joined) if not own else parts, of, match.group().strip(), match.span(), sure and not beside and bool(said or touched) and all(name is None or material_words.is_named(word, name) for word in stuff)))
    return out


def _as_the_other(entries: list[dict[str, Any]], stands: dict[str, Any], part: str, of: str) -> list[dict[str, Any]]:
    """The entries with every value of the material of plate `of` for plate `part`, but for those stated, and its name: what the plate held of its own
    and the other lacks is then left behind."""
    plate, stated = (stands.get("members") or {}).get(of) or {}, {entry["path"] for entry in entries}
    row = {"name": f"material of {'the middle plate' if of == 'inner' else 'the outer plates'}"} | {key: plate[key] for key in (*_OF_A_MATERIAL, "name") if key in plate}
    new = [{"path": f"members.{part}.{key}", "value": value, "unit": None} for key, value in row.items() if not {f"members.{part}.{key}", f"members.all.{key}"} & stated]
    return [*entries, *_with_their_workings(new, stands, lambda path: f"members.{of}.{path.rpartition('.')[2]}")]


def _holds_its_own(table: dict[str, Any], part: str) -> bool:
    return any(key in ((table.get("members") or {}).get(part) or {}) for key in _OF_A_MATERIAL[:4])


def _same_values(table: dict[str, Any]) -> bool:
    """Whether the two plates hold the same values of a material, so that one being as the other changes nothing."""
    inner, outer = ({key: (table.get("members") or {}).get(side, {}).get(key) for key in _OF_A_MATERIAL[:4]} for side in ("inner", "outer"))
    return inner == outer


def _without(text: str, alike: list[Alike]) -> str:
    for one in sorted(alike, key=lambda each: -each.span[0]):
        text = f"{text[:one.span[0]]} {text[one.span[1]:]}"
    return text


def _answered_as(target: tuple[str, ...]) -> str | None:
    """The plate that the engineer's answer to the question for a material's values says these are as: "the same as the middle plate"."""
    answer = material_words.answered_parts()
    of = {part for part in material_words.parts_of(answer) if part not in target}
    return of.pop() if len(of) == 1 and not of & {"bolt"} and not _UNSURE.search(answer) and material_words.answered([]) == "unread" and not re.search(r"\d", answer) else None


def _words_after(sentence: str, names: list[str], n: int) -> str:
    """The sentence's words that follow the name of option `n`, up to the next option's or the end of its sentence: they are of that option too. All of
    the sentence where it does not write the name as it stands."""
    at = re.search(re.escape(names[n]), sentence, re.I) if names[n] else None
    if not at:
        return sentence
    others = [match.start() - at.end() for m, name in enumerate(names) if m != n and name for match in re.finditer(re.escape(name), sentence, re.I) if match.start() >= at.end()]
    after = sentence[at.end():][:min(others, default=None)]
    return re.sub(r"(?:[\s,;:]|\b(?:or|and|either)\b)+$", "", _FULL_STOP.split(after, maxsplit=1)[0]) if others else _FULL_STOP.split(after, maxsplit=1)[0]


def _tied(name: str, after: str, own: str, held: str | None) -> str | None:
    """The words of an option, its name and those after it, that tie its plate to the other one and are no likeness `_alike` reads: the other named for
    more than its size or its place, or named for these with a word of likeness beside ("over the middle plate, same alloy as it"). `held` is what the
    plate is made of: "of the same steel" is as it was."""
    other = lambda words: any(_which(match.group(), own) not in (None, own) for match in re.finditer(_A_PART, words, re.I))  # noqa: E731
    if other(_SIZE_OR_PLACE.sub(" ", name)):
        return name
    for clause in re.split(r"[,;:()]", _SIZE_OR_PLACE.sub(" ", after)):
        if other(clause) and not _only_beside(re.sub(r"\b(?:keep\w*|kept|stay\w*|remain\w*|as\s+(?:it\s+)?is|unchanged|through|between|over|under)\b", " ", clause)):
            return clause.strip()
    words = re.sub(rf"\b(?:same|equal)\s+(?={_DIMENSION}\b)", "", f"{name}{after}", flags=re.I)
    left = _AS_NOW.sub(" ", _SIZE_OR_PLACE.sub(" ", words))
    left = re.sub(rf"\b(?:the\s+)?same\s+({_STUFF})\b", lambda match: " " if match[1].lower() != "metal" and material_words.is_named(match[1], held) else match[0], left, flags=re.I)
    if tie := _ALL_ALIKE.search(left) or other(words) and _TIED.search(left):
        return next((piece.strip() for piece in re.split(r"[,;:()]", words) if tie.group().lower() in piece.lower()), name)
    return None


_LAY_OUT = re.compile(r"\b(?:lay(?:ing)?\s+(?:it\s+)?out|(?:bolt\s+)?layout|please|that(?=\s+(?:carr(?:y|ies)|holds?)\b)|carrying|under|over|across|strips?|\d[\d.]*\s+or\s+(?=\d[\d.]*\s*mm\s+bolts?\b))", re.I)  # what a request for a layout says beside the words of `_BESIDE`


def _as_another_part(option: dict[str, Any], table: dict[str, Any], sentence: str, more: str, written: str, after: str, stated_whole: bool = False) -> tuple[dict[str, Any], material_words.Doubt | None]:
    """A design's option whose name as the plan has it (`written`), the words `after` it, or `more`, the sentence's words of it, speak of a part it does
    not state. Of that part's material: it has that one's values. Of its size or its place: nothing of the material is said. Of anything else: the
    engineer is asked, since the plate's old values may not be the option's."""
    name, stated = f"{option['name']} {more}".strip(), option["stated"]
    if not name and not written and stated and all(entry["path"].startswith(("layout.", "applied.")) or entry["path"] == "bolt.diameter" for entry in stated) and not _TIED.search(sentence) and _only_beside(_LAY_OUT.sub(" , ", sentence)):
        return option, None  # "Lay out the bolts for an 80 mm wide joint.": only sizes, and the message says nothing of what a plate or a bolt is made of
    text = f"{written}{after}" + (f" {more}" if more and more.lower() not in f"{written}{after}".lower() else "")
    spoken = {part for part in ("inner", "outer", "bolt") if any(_which(match.group()) == part for match in re.finditer(_A_PART, written, re.I))}
    own = tuple(sorted(_plates_or_bolts([entry["path"] for entry in stated]))) or (("inner",) if spoken == {"outer"} else ("outer",))
    alike = _alike(text, table, own)
    plain = {**option, "name": _without(name, _alike(name, table, own))}
    if len(alike) == 1 and alike[0].sure and _holds_its_own(table, own[0]) and not _something_added(sentence, table) and not material_words.names_one(_not_of_the_plate(plain["name"], table, alike[0].of)):
        return {**_of_another_material({**plain, "stated": _as_the_other(stated, table, own[0], alike[0].of or "")}, table, stated_whole), "name": option["name"]}, None
    held = _held_names(table)
    tied = alike[0].words if alike else _tied(written, after, own[0], held[own[0]])
    if not tied and not any(one.name and not any(material_words.is_named(one.name, held[part]) for part in held) for one in material_words.named(sentence, tuple(held.values()))):  # the message's other sentences: "They are cut from the middle plate."
        tied = next((one.words for one in _said_beside(_without(sentence, _alike(sentence, table)), stated, table, []) if one.parts == own), None)
    if not tied and re.search(r"[a-z]", written, re.I) and _bare_number(written, _numbers_used(stated, [])):
        tied = written  # "3 mm A 36 outer plates"
    named = {**_of_another_material(option if not alike else plain, table, stated_whole), "name": option["name"]}
    if not tied or "bolt" not in (*own, *(one.of for one in alike)) and not re.search(material_words._PARTS[0][0], tied) and _same_values(table):
        return named, None
    told = {(path[0], path[1]) for entry in named["stated"] if (path := bolted_path(entry["path"])) and path[2] == "name"}
    new = [*named["stated"], *({"path": f"{'.'.join(filter(None, _KEYS[part]))}.name", "value": (name if tied in name else tied)[:80], "unit": None} for part in own if not told & {_KEYS[part], ("members", "all")})]
    one = list({entry["path"]: entry for entry in new}.values())
    left = _of_the_material_before(describe_bolted(table, one), one, table, False)
    if not left:
        return named, None
    if (of := _answered_as(own)) and len(own) == 1:
        return {**option, "stated": _as_the_other(stated, table, own[0], of)}, None
    if doubt := material_words.in_doubt(left, sentence, stated, name if tied in name else tied):
        return option, doubt
    return ({**option, "stated": stated} if material_words.answered(stated) == "kept" else {**option, "stated": new}), None


def _not_of_the_plate(words: str, table: dict[str, Any], of: str | None) -> str:
    """Words without the names that the plate `of` has: "aluminium" of a part that is of the aluminium plate's material."""
    held = _held_names(table).get(of or "") or ""
    return " ".join(word for word in words.split() if not material_words.is_named(word, held))


def _words_of_the_option(sentence: str, steps: list[Any], table: dict[str, Any]) -> tuple[list[Alike], dict[int, str]]:
    """The places where the sentence says a part is as another that are a design's option's and no change of the joint: those its name holds, and those
    it leaves out, which are of the one option that states that part and nothing of a material of its own. For these, by the option, the words."""
    options, out, more = _options(steps), [], {}
    cases = [case for step in steps if isinstance(step, dict) and step.get("tool") == "design" and isinstance(step.get("args"), dict) for case in step["args"].get("cases") or [] if isinstance(case, dict)]
    for one in _alike(sentence, table) if options else []:
        if any(one.words.lower() in name.lower() or name and name.lower() in sentence.lower() and any(each.start() < one.span[1] and one.span[0] < each.end() for each in re.finditer(re.escape(name), sentence, re.I)) for name, _ in options):
            out.append(one)
            continue
        open_ones = [n for n, ((name, stated), case) in enumerate(zip(options, cases, strict=True)) if stated & set(one.parts) and not material_words.names_one(name)
                     and not any(str(entry.get("path")).rpartition(".")[2] in _OF_A_MATERIAL[:4] for entry in case.get("stated") or [] if isinstance(entry, dict))]
        if len(open_ones) == 1:
            more[open_ones[0]] = one.words
            out.append(one)
    return out, more


def _only_a_part(name: str, words: str) -> bool:
    """Whether a name is a word for a part and `words`, where it stands, say nothing more of it ("2 mm ribs", and not "2 mm low strength ribs"). Where
    the message itself states the whole joint there is no part of another material for it to be: it is the joint's own plate, with the strengths that
    message gives it. A joint that stood before is asked about."""
    return material_words.only_a_part(name, words)


def _of_materials(quote: str, path: str, table: dict[str, Any], stated_whole: bool = False) -> bool:
    """Whether a comparison at several moduli is one of materials: its words hold one that is no plain word and not that part's own name.
    `stated_whole`: the message states the whole joint (`_only_a_part`)."""
    held = _held_names(table)
    parts = [part for part, (name, side) in _KEYS.items() if path in ((f"members.{side}.modulus", "members.all.modulus") if side else ("bolt.modulus",))]
    return any(not material_words.is_named(one.name, held[part]) for part in parts for one in material_words.named(quote) if not (stated_whole and _only_a_part(one.name, quote)))


def _of_another_material(option: dict[str, Any], table: dict[str, Any], stated_whole: bool = False) -> dict[str, Any]:
    """A design's option with its name as its plate's material, where it is named as another: the plate's old values are not its, whichever of its
    own it states. `stated_whole`: the message states the whole joint (`_only_a_part`)."""
    stated, held = option["stated"], _held_names(table)
    states = tuple(sorted(_plates_or_bolts([entry["path"] for entry in stated]))) or ("outer",)
    own = {(path[0], path[1]) for entry in stated if (path := bolted_path(entry["path"])) and path[2] == "name"}
    names = [{"path": f"members.{_KEYS[part][1]}.name" if part != "bolt" else "bolt.name", "value": one.name, "unit": None}
             for one in material_words.named(option["name"]) if not (stated_whole and _only_a_part(one.name, option["name"])) for part in one.parts or states if not material_words.is_named(one.name, held[part]) and not own & {_KEYS[part], ("members", "all")}]
    names = list({entry["path"]: entry for entry in reversed(names)}.values())
    new = [*stated, *names]
    one = list({entry["path"]: entry for entry in new}.values())  # an option may have several sizes to choose from
    return {**option, "stated": new} if names and bolted_left_behind(table, describe_bolted(table, one, keep=True), one) else option


def _same_as_the_new(sentence: str, entries: list[dict[str, Any]], table: dict[str, Any]) -> list[Alike]:
    """The places where a part is said to be "of the same material" and not as what: of the one a message has just given another part, or all of them
    of one. Said alone, it is a part that stays what it was."""
    out = []
    for match in _SAME_FOR.finditer(sentence):
        before = material_words._SENTENCE.split(sentence[:match.start()])[-1]
        near = [(one.end(), part) for pattern, of in material_words._PARTS[:3] for one in pattern.finditer(before) for part in of]
        if re.search(r"\b(?:all|both|every\w*|whole|entire)\b", before, re.I) and not re.search(r"\b(?:keep\w*|still|stay\w*|remain\w*|are|is)\b", before, re.I):
            out.append(Alike(("inner", "outer"), None, match.group().strip(), match.span(), False))
        elif near and any(part != max(near)[1] for one in material_words.named(sentence[:match.start()], tuple(_held_names(table).values())) for part in one.parts or ("any",) if not one.which):
            out.append(Alike((max(near)[1],), None, match.group().strip(), match.span(), False))
    return out


def _plates_and_bolts(words: str) -> set[str]:
    """The parts that words speak of; "the plates" are both, and "the centre" is the middle one."""
    words = _CENTRE.sub(" middle plate ", words)
    return {part for match in re.finditer(_A_PART, words, re.I) if (part := _which(match.group()))} or material_words.parts_of(words)


# The whole questions that ask of a part only what load it has or whether it holds. They are written out whole, since a word more may give the part the material: "do the
# bolts hold in it?", "does it hold if we make the straps of it?".
_ONE_PART = rf"(?:(?:each|one|all|both)\s+(?:one\s+)?(?:of\s+)?)?(?:(?:the|our|these|those)\s+)?(?:(?:first|second|third|last|end|worst|inner|outer)\s+)*{_A_PART}"
_WHEN = r"(?:\s+(?:now|then|still|here))*"
_BEARS = r"(?:carry|carries|hold|holds|take|takes|bear|bears|see|sees|pick\s+up|picks\s+up)"
_MUCH = r"(?:\s+(?:the\s+)?(?:most|more|less|least|enough|evenly|equally|hardest|best|first|alone|up))?"
_THE_LOAD = r"(?:(?:(?:most|more|less|much|part|half|all)\s+(?:of\s+)?)?(?:the\s+|that\s+|this\s+|any\s+)?(?:loads?|forces?)|(?:(?:most|more|less|much|part|half|all)\s+of\s+)?it)"
_ASKS_OF_THE_LOAD = re.compile("|".join(rf"(?:{one})" for one in (
    rf"(?!(?:can|could|will)\b.*\bshare\s+it\b)(?:how\s+(?:(?:evenly|unevenly|equally|well|hard|much|much\s+load|much\s+force|much\s+of\s+(?:it|the\s+load))\s+)?|what\s+(?:(?:load|force|share|stress)\s+)?)?(?:do|does|will|can|could)(?:n['’]t)?\s+{_ONE_PART}{_WHEN}\s+"
    rf"(?:(?:{_BEARS}|share(?:\s+out)?|split)(?:\s+{_THE_LOAD}|(?<=carry)\s+that|(?<=hold)\s+that)?|work|fail|break){_MUCH}(?:\s+than\s+(?:{_ONE_PART}|(?:the\s+)?(?:(?:inner|outer|middle|other)\s+ones|before)))?{_WHEN}",
    rf"which\s+(?:of\s+)?{_ONE_PART}\s+(?:{_BEARS}|works?|fails?|breaks?)(?:\s+{_THE_LOAD})?{_MUCH}{_WHEN}",
    rf"(?:is|are)\s+{_ONE_PART}{_WHEN}\s+(?:ok|okay|safe|strong\s+enough|critical|overloaded|(?:the\s+)?(?:worst|weakest)|(?:evenly|equally)\s+loaded|loaded\s+(?:(?:evenly|equally)|(?:more|less)(?:\s+than\s+before)?)){_WHEN}",
    rf"how\s+(?:is|are)\s+(?:it|the\s+(?:loads?|forces?)){_WHEN}\s+(?:shared|split|spread|divided)(?:\s+out)?\s+(?:among|amongst|between|over|across|by)\s+{_ONE_PART}{_WHEN}",
    rf"(?:how\s+does\s+(?:that|this|it)\s+change|what\s+happens\s+to|what\s+about|what\s+(?:is|are))\s+(?:(?:the\s+)?(?:(?:worst|highest)\s+)?(?:loads?|forces?)\s+(?:in|on)\s+{_ONE_PART}|the\s+(?:bolt|fastener|rivet)\s+(?:loads?|forces?)){_WHEN}",
    rf"how\s+does\s+the\s+load\s+(?:go\s+into|split\s+(?:across|over|between|among))\s+{_ONE_PART}{_WHEN}",
    rf"what\s+share\s+of\s+the\s+load\s+goes\s+(?:to|into|through)\s+{_ONE_PART}{_WHEN}",
    rf"(?:is|does)\s+the\s+(?:load|force)\s+(?:in|on)\s+{_ONE_PART}{_WHEN}\s+(?:ok|okay|safe|(?:more\s+)?even|higher|lower|go\s+(?:up|down)(?:\s+or\s+(?:up|down))?|change|rise|drop){_WHEN}",
    rf"how\s+far\s+(?:is|are)\s+{_ONE_PART}{_WHEN}\s+from\s+(?:failing|failure|breaking)",
)), re.I)
# The whole sentences that give one part a material and say nothing of another one. The part stands as "<p>", the material as "<m>", a value of it or a size as "<v>".
_ITS_VALUES = r"(?:\s+(?:(?:and|with|of|at|has|having|(?:and\s+)?it\s+(?:has|is))\s+)?<v>)*"
_THE_NEW = rf"(?:(?:an?|the|some|new)\s+)*<m>(?:\s+(?:plate|sheet|one|alloy|metal))?(?:\s+now)?{_ITS_VALUES}(?:\s+(?:now|instead|please|from\s+now\s+on))*"
_GIVES_ONE = re.compile("|".join(rf"(?:{one})" for one in (
    rf"(?:swap|change|replace|switch|turn)\s+(?:out\s+)?<p>\s+(?:over\s+)?(?:for|to|with|by|into)\s+{_THE_NEW}",
    rf"<p>{_ITS_VALUES}\s+(?:is|are|becomes?|will\s+be|should\s+be|goes\s+to|changes?\s+to)(?:\s+now)?(?:\s+(?:made\s+)?(?:of|from|in|out\s+of))?\s+{_THE_NEW}",
    rf"make\s+<p>\s+(?:(?:of|from|in|out\s+of)\s+)?{_THE_NEW}",
    rf"(?:use|try|take)\s+{_THE_NEW}\s+(?:for|as)\s+<p>",
)), re.I)
_ONE_VALUE = re.compile(rf"\bE\s*(?:=|is|of)?\s*\d[\d,.]*+\s*(?:[kMG]?Pa|[kM]?si)\b|{_VALUE.pattern}|(?:{_LENGTH_OR_LOAD.pattern})(?:\s+(?:thick|wide|long))?", re.I)


def _gives_one(words: str, given: set[str], news: list[str], held: dict[str, str | None]) -> bool:
    """Whether a sentence is one of `_GIVES_ONE`, for a part of `given`: "swap the middle plate for steel, E 29 Msi", and not "swap the middle plate and
    the hardware for steel"."""
    if not all(re.fullmatch(rf"(?:(?:{_STUFF}|alloy|A?\d{{2,4}}(?:-T\d{{1,4}})?|\d\d-\d(?:PH)?)(?:\s+|$))+", name, re.I) for name in news):
        return False  # "steel hardware", "x3 steel": what is no material's may stand in the name
    for name in sorted(news, key=len, reverse=True):
        if name.isascii() and words.isascii() and name.lower() not in words.lower():
            continue
        words = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "<m>", words, flags=re.I)
    words = _ONE_VALUE.sub("<v>", words)
    words = re.sub(rf"(?:(?:the|our)\s+)?{_A_PART}", lambda match: "<p>" if _which(match.group()) in given else match.group(), _CENTRE.sub(" middle plate ", words), flags=re.I)
    for part in given:
        if held[part]:
            words = re.sub(rf"(?<!\w)(?:(?:the|our)\s+)?{re.escape(held[part] or '')}(?!\w)", "<p>", words, flags=re.I)
    return _GIVES_ONE.fullmatch(" ".join(re.sub(r"[,;:]", " ", words).split())) is not None


_A_LOAD = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?\s*(?:k?N|MN|kips?|lbf?s?)(?:\s*(?:/|per)\s*(?:mm|cm|m|in(?:ch)?|ft))?(?![\w/])", re.I)


def _asks_of_the_load(sentence: str, given: set[str], news: list[str], held: dict[str, str | None]) -> bool:
    """Whether a whole message is one change of one plate's material (`_gives_one`) and then one of `_ASKS_OF_THE_LOAD`: "Swap the middle plate for steel,
    E 29 Msi. How do the bolts share it now?" Any other sentence, before, between or after, may give the part it asks of the material too."""
    said = re.fullmatch(r"(?P<change>.*?)\.\s+(?P<asks>[^.?!\n]*)\?\s*", sentence)  # a "." of a number has no space after it, and there is no line break
    if said is None or len(given) != 1 or given == {"bolt"} or re.search(r"[.?!](?=\s)", said["change"]):
        return False
    return _gives_one(said["change"].strip(), given, news, held) and _ASKS_OF_THE_LOAD.fullmatch(_A_LOAD.sub("the load", said["asks"]).strip()) is not None


def _own_words(words: str, name: str | None, stated: bool) -> str:
    """What a piece of a sentence that speaks of a part says of it: "own", a size, a place, a load, the name it has, or that it stays; "bare", nothing
    at all; "more", anything else. `stated`: the plan states a value of this part's material."""
    if _ON_THE_SKIN.fullmatch(words):
        return "own"
    if re.search(r"\bin\s+keeping\b", words, re.I) or _OF_THE_OTHER.search(words):
        return "more"
    words = _KEPT_BESIDE.sub(" stays ", words)
    words = re.sub(r"\b(?:each|every|both|all|any)\s+(?=(?:rows?|sides?|ends?|holes?|edges?|faces?|bolts?)\b)", " ", words, flags=re.I)
    left = _SAME_SIZE.sub(" 1 mm ", _THE_SAME_ONE.sub(" stays ", _ALSO_SIZED.sub(" ", _KEEPS.sub(" stays ", words))))
    left = _VALUE.sub(" stays ", left) if stated else left
    sized = _LENGTH_OR_LOAD.sub(" ", left)
    tokens = material_words._TOKEN.findall(re.sub(_A_PART, " ", _CENTRE.sub(" ", sized), flags=re.I))
    rest = [token.lower().replace("’", "'") for token in tokens]
    if any(token not in _ITS_OWN and not re.fullmatch(r"\d{1,3}(?:st|nd|rd|th)?", token) and not (name and material_words.is_named(token, name)) for token in rest):
        return "more"
    asks = re.search(r"\b(?:what(?!\s+if\b)|which|how\s+(?:much|many))\b.*\b(?:carr(?:y|ies)|takes?|holds?|shares?)\b", words, re.I | re.S)
    says = sized != left or asks or any(token in _SAYS_IT or token.isdigit() or name and material_words.is_named(token, name) for token in rest)
    return "own" if says else "bare" if set(rest) <= _BARE else "more"


def _pieces(sentence: str, cuts: re.Pattern[str]) -> list[tuple[int, int, int]]:
    """The pieces of a message between its commas and joining words, each by where it stands and the number of its sentence."""
    out, start, n = [], 0, 0
    for cut in [*cuts.finditer(sentence), None]:
        stop = cut.start() if cut else len(sentence)
        if sentence[start:stop].strip():
            out.append((start, stop, n))
        if cut:
            start, n = cut.end(), n + (cut.group() in ".?!")
    return out


def _of_a_new_material(sentence: str, entries: list[dict[str, Any]], table: dict[str, Any], steps: list[Any]) -> tuple[set[str], set[str], set[str], list[str], int]:
    """The parts a message gives a material or a value of one, those of them that it gives all of one, those a word of it names a material of, the names
    of the new ones, and the number of options it has."""
    cases = [case for step in steps if isinstance(step, dict) and step.get("tool") == "design" and isinstance(step.get("args"), dict) for case in step["args"].get("cases") or [] if isinstance(case, dict)]
    compared = [entry for step in steps if isinstance(step, dict) and step.get("tool") == "compare" and isinstance(step.get("args"), dict) for entry in step["args"].get("stated") or [] if isinstance(entry, dict)]
    stated = [entry for entry in [*entries, *compared, *(entry for case in cases for entry in case.get("stated") or [] if isinstance(entry, dict))]]
    keys: dict[str, set[str]] = {part: set() for part in _KEYS}
    for entry in stated:
        if path := bolted_path(str(entry.get("path"))):
            for part, (key, side) in _KEYS.items():
                if path[0] == key and path[1] in ((side, "all") if side else (side, "")):
                    keys[part].add(path[2])
    held = _held_names(table)
    words = [one for one in material_words.named(sentence, tuple(held.values())) if not one.which and not one.lost and not _NO_NAME.fullmatch(one.name)]
    named = {part for one in words for part in one.parts}
    new = {part for one in words for part in one.parts if not material_words.is_named(one.name, held[part])} | {part for name, of in _options(steps) if material_words.names_one(name) for part in material_words.parts_of(name) or of or {"outer"} if not material_words.is_named(name, held[part])}
    given = {part for part, has in keys.items() if has & {*_OF_A_MATERIAL, "name"}}
    whole = {part for part, has in keys.items() if "name" in has or {"modulus", "shear_strength" if part == "bolt" else "tension_strength"} <= has and (part == "bolt" or "bearing_strength" in has)}
    return given | new, whole, named, [one.name for one in words if any(not material_words.is_named(one.name, held[part]) for part in one.parts or _KEYS)], len(cases)


# Where a sentence beside a new material has another part, by whatever name: joined to the changed one, said to be so too, or as what the material is for. The changed part is
# "<p>", another one of the joint "<o>", the material "<m>", a value or a size "<v>"; `_ANOTHER` is any other thing that is nothing of a size, a place or a load.
_NOT_A_PART = "|".join(sorted(_ITS_OWN - {"one", "ones", "of", "in", "it", "for", "at", "to", "on"} | set("same old new load total whole other rest usual given stated dimensions geometry layout pattern drawing properties values data numbers following grain rolling heat stock cost weight safety factor test time moment way help wing fuselage aircraft".split())))
_ANOTHER = rf"(?:(?:the|its|our|their|these|those|any)\s+(?:whole\s+|entire\s+)?(?!(?:{_NOT_A_PART})\b)[a-z][\w-]*\b(?!-)|(?:what|whatever|everything|anything)\b(?!\s+(?:load|if|is\s+the))|each\s+one\b)"
_JOINED = r"(?:\s*,)?\s*(?:and|&|\+|plus|with|along\s+with|together\s+with|as\s+well\s+as|then|now\s+for|by)(?:\s+(?:for|in|with|also|then))*"
_ALL_ONE = r"(?:metals?|alloys?|materials?|grades?|stuff)"
_MADE_ONE = r"(?:it|that|this|them|the\s+(?:change|swap|new\s+(?:one|metal|alloy|material))|<m>)"
_GOES_WIDER = re.compile("|".join(rf"(?:{one})" for one in (
    rf"(?:<p>|<m>|<v>|\bit){_JOINED}\s+{_ANOTHER}(?!\s+(?:safety\s+)?(?:factor|stays?|remains?|keeps?|(?:carries|takes|sees|holds|has|is)\s+(?:a\s+load\s+of\s+)?(?:<v>|\d)))",
    rf"\b(?:keep|stay|stays|get|hold|holds|leave|goes?|use|put|needs?)\b(?:\s+(?:going|to|on|in|with|it|the|change|stay|hold))*\s+{_MADE_ONE}\s+(?:(?:stay|hold|on|too|also)\s+)*(?:for|in|on|to|into|through)\s+(?:through\s+)?<o>",
    rf"(?:^|[,;:]\s*)\W*{_MADE_ONE}\s+(?:needs?\s+to\s+|has\s+to\s+)?(?:stays?|holds?|goes|is)\s+(?:for|in|on|to|into|through)\s+<o>",
    rf"<o>\s+(?:(?:have|has|need|needs)\s+to\s+)?(?:keep|keeps|stay|stays|get|gets|take|takes|have|has|go|goes)\s+(?:(?:in|on|to|with)\s+)?{_MADE_ONE}(?!\s+\w)",
    rf"\b(?:so|as)\s+(?:is|are|do|does|goes)\s+{_ANOTHER}",
    rf"(?:<m>|<v>)\s*,?\s+(?:to\s+(?:go\s+with|suit|match|fit)|across|throughout|through|for)\s+{_ANOTHER}",
    rf"{_ANOTHER}\s+(?:is|are|was|were)?\s*(?:included|too|also|as\s+well|likewise)\b|\b[a-z][\w-]*\s+included\b",
    r"\b(?:it|that|this|them|<m>)\s+(?:is\s+)?(?:(?:for|across|through|throughout|over|on|in)\s+)+(?:the|this|our)\s+(?:whole\s+|entire\s+)?(?:joint|splice|lap|assembly|structure|stack)\b(?!\s+(?:load|width|length))",
    r"(?:^|[,;:]\s*)(?:the|this|our)\s+(?:whole\s+|entire\s+)?(?:joint|splice|lap|assembly|structure|stack|design|hardware)\s+(?:is|are|goes|becomes?|changes?|turns?)\b(?:\s+(?:now|to|all|in|of|made|over|also))*\s*(?:<m>|it\b|that\b|$|[,;])",
    rf"\b(?:one|a\s+single|single|no\s+other|nothing\s+but|only\s+one|no\s+mixed|no\s+mix\s+of|none\s+of\s+the\s+old|drop\s+the\s+old|the\s+old)\s+{_ALL_ONE}\b(?!\s+<p>)|\bnothing\s+(?:else\s+(?:in|is\s+left)|stays|is\s+kept)\b|\bno\s+\w+\s+left\b",
    r"^\W*(?:(?:and|do|done|change|over|swap|yes|same|then|now|for)\s+)+(?:the|this|our)\s+(?:whole\s+|entire\s+)?(?:joint|splice|lap|assembly|structure|stack|hardware)\W*$",
    r"\bneighbou?rs?\b|\bnext\s+(?:to\s+(?:it|<p>)|one)\b|\b(?:end\s+to\s+end|top\s+to\s+bottom|side\s+to\s+side)\b|\bstarting\s+(?:at|with|from)\s+<p>|\bfirst\s+<p>\W*$|<p>\s+first\b|\bfirst\s+of\s+(?:two|three|all|the\s+lot)\b",
)), re.I)


# Names of other parts and words of all of it, which say more wherever they stand in the sentence with the new material; "the middle plate of the joint" and "the joint carries 5 kN" do not.
_OTHER_NAMES = re.compile(r"\b(?:hardware|fixings?|studs?|hi-?loks?|lock-?bolts?|collars?|washers?|nuts?|gussets?|connectors?|mating|mates?|facings?|assembly|assemblies|stack|package|kit|sandwich|structure|trio|pair|joint|splice|lap)\b"
                          r"|\b(?:overall|all[\s-]?round|\w+-?wide|(?!like)\w+wise|altogether|wholesale|en\s+(?:bloc|masse)|wall-to-wall|through\s+and\s+through|across|etc|et\s+(?:al|cetera)|and\s+(?:so\s+on|co|others?|another|one\s+more|up)|plus\s+one|onwards|twice|in\s+triplicate)\b"
                          r"|\b(?:on|at)\s+(?:each|both|either)\s+sides?\b(?!\s+of)|\babove\s+and\s+below\b|\bleft\s+and\s+right\b|\bx\s?\d\b|\b\d\s?x\b|\b\d\s+off\b", re.I)
_OF_THE_JOINT = re.compile(r"<[po]>\s+(?:of|in|for|on)\s+(?:the|this|our)\s+(?:joint|splice|lap)\b|\bin\s+(?:the|this|our)\s+(?:joint|splice|lap)\s+(?=<p>)|\b(?:the|this|our|same)\s+(?:joint|splice|lap)\s+(?:(?:carries|takes|sees|holds|has)\b|is\s+(?:the\s+same|as\s+before|<v>|\d)|load|width|length|geometry|layout)|\b(?:loads?|forces?|<v>)\s+(?:on|in|across)\s+(?:the|this|our)\s+(?:joint|splice|lap)\b|\bfor\s+(?:the|an?|our)\s+(?!(?:whole|entire|full|complete)\b)(?:(?:\w+|<[po]>)\s+){1,3}(?:joint|splice|lap)\b|\bacross\s+(?:the|our)\s+(?:loads?|rows?|width)\b", re.I)


# What says that nothing else gets the material: the joint named as the one there was, at the head of a sentence, and other parts said to stay, with nothing after it but its end or the changed part.
_SAME_JOINT = re.compile(r"^\W*(?:(?:now|and|so)\s+)?(?:(?:(?:it\s+is\s+|take\s+|keep\s+|use\s+)?the\s+same|same|keep\s+(?:the|this|our))\s+(?:joint|splice|lap)(?:\s+(?:as\s+(?:before|it\s+is|is)|again))?(?:\s*[,;:]\s*(?:but|only|just|now)?|\s+(?:but|with))"
                         r"|(?:for|in|on)\s+(?:this|the\s+same)\s+(?:joint|splice|lap)\s*,)\s*(?=(?:(?:only|just|now)\s+)?(?:(?:swap|change|replace|switch|make|turn)\s+(?:out\s+)?)?<p>(?!\s*(?:,|and\b|&|\+)))", re.I)
_FITTINGS = r"(?:the\s+|our\s+)?(?:hardware|fixings?|studs?|collars?|washers?|nuts?|gussets?|fittings?|<o>)"
_FITTINGS = rf"{_FITTINGS}(?:(?:\s*,\s*|\s+and\s+){_FITTINGS})*"
_OTHERS_STAY = re.compile(rf"(?:^\W*|[,;]\s*|(?<!\bonly)(?<!\bjust)\s+(?=and\b|but\b|with\b))(?:(?:and|but|with)\s+)?(?:{_FITTINGS}\s+(?:(?:stays?|remains?)(?:\s+(?:the\s+same|unchanged|as\s+(?:before|(?:it|they)\s+(?:is|are)|is)))?|(?:is|are)\s+(?:not|unchanged)|(?:does|do)(?:\s+not|n['’]t)\s+change|(?:(?:is|are)\s+)?(?:the\s+same\s+)?as\s+before)"
                          rf"|(?:the\s+)?same\s+{_FITTINGS}|(?:keep|leave)\s+{_FITTINGS}(?:\s+(?:unchanged|alone|as\s+(?:before|(?:it|they)\s+(?:is|are)|is)))?|(?:and\s+)?not\s+{_FITTINGS}|without\s+(?:touching|changing)\s+{_FITTINGS})\s*(?=\W*$|[,;]?\s*(?:(?:but|only)\s+(?:<p>|(?:swap|change|replace|switch|make|turn)\b)|(?:and\s+)?(?:swap|change|replace|switch|make|turn)\b))", re.I)


def _marked(words: str, given: set[str], news: list[str], held: dict[str, str | None]) -> str:
    """Words with each part of `given` as "<p>", each other one of the joint as "<o>", each new material as "<m>" and each value or size as "<v>"."""
    for name in sorted(news, key=len, reverse=True):
        if name.isascii() and words.isascii() and name.lower() not in words.lower():
            continue
        words = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "<m>", words, flags=re.I)
    words = _ONE_VALUE.sub("<v>", words)
    words = re.sub(rf"(?:(?:the|our)\s+)?{_A_PART}", lambda match: {True: "<p>", False: "<o>", None: match.group()}[part in given if (part := _which(match.group())) else None], _CENTRE.sub(" middle plate ", words), flags=re.I)
    for part in held:
        if held[part]:
            words = re.sub(rf"(?<!\w)(?:(?:the|our)\s+)?{re.escape(held[part] or '')}(?!\w)", "<p>" if part in given else "<o>", words, flags=re.I)
    return _OTHERS_STAY.sub(" ", _SAME_JOINT.sub("", words))


def _goes_wider(sentence: str, given: set[str], news: list[str], held: dict[str, str | None]) -> str | None:
    """The sentence of a message, no question, that may give its new material to more than the parts of `given`, by a name the joint has not: "swap the
    middle plate and the hardware for steel", "use it for the joint", "so is the assembly"."""
    at = 0
    for cut in [*re.finditer(r"[.?!](?=\s|$)|\n", sentence), None]:
        words, at = sentence[at:cut.start() if cut else len(sentence)].strip(), cut.end() if cut else at
        if words and not (cut and cut.group() == "?") and any(_GOES_WIDER.search(_KEEPS.sub(" ", _marked(words, given, names, held))) for names in (news, [])):  # an unknown word ("the hardware") may be read as the material's name
            return words
        if words and not (cut and cut.group() == "?") and (_VALUE.search(words) or any(name.lower() in words.lower() for name in news)) and _OTHER_NAMES.search(_OF_THE_JOINT.sub(" ", _marked(words, given, [], held))):
            return words
    return None


def _said_beside(sentence: str, entries: list[dict[str, Any]], table: dict[str, Any], steps: list[Any]) -> list[Alike]:
    """The parts whose old values a message may not mean, in words that name no material of theirs. Where it gives one part a new material, each other part
    it speaks of, unless all it says of that one is a size, a place, a load, the name it has or that it stays: "same for the middle plate", "the middle one
    follows suit", "brass for all three". Where it gives none, a plate it changes and ties to the other one in words that are none of these: "cut from
    the middle plate". What is listed is what leaves a part as it is; every other word is asked about."""
    given, whole, named, news, options = _of_a_new_material(sentence, entries, table, steps)
    held = _held_names(table)
    pieces = _pieces(sentence, _CUTS if given else _STOPS)
    texts = [sentence[start:stop] for start, stop, _ in pieces]
    spoken = [_plates_and_bolts(_SIZE_OR_PLACE.sub(" ", text)) for text in texts]
    plain = [bool(re.search(_A_PART, _CENTRE.sub(" middle plate ", text), re.I)) for text in texts]  # it names one part, and not only "the plates"
    out: list[Alike] = []

    def ask(part: str, n: int) -> None:
        if part not in whole and part not in named and not any(part in one.parts for one in out):
            quotes = [" ".join(words.split()) for words in (texts[n], *news, sentence[pieces[n - 1 if n and pieces[n - 1][2] == pieces[n][2] else n][0]:pieces[n][1]], "as said of the other")]
            out.append(Alike((part,), None, next(words for words in quotes if renamed(held[part], words)), pieces[n][:2], False))  # words that would only say which part it is leave its values

    if not given:
        touched = _plates_or_bolts([entry["path"] for entry in entries]) - {"bolt"}
        if len(touched) != 1 or _same_values(table):
            return []
        plate, other = ("inner", "outer") if touched == {"inner"} else ("outer", "inner")
        for n, text in enumerate(texts):
            if _EVERY.search(_FEW.sub(" ", text)) and re.search(rf"\b(?:alike|identical|(?:same|one)\s+{_MATERIAL}|(?:same|one)\s+(?:stuff|grade|sort|kind))\b", text, re.I) and not re.search(r"\b(?:keep\w*|stay\w*|remain\w*|still)\b", text, re.I):
                ask(plate, n)
            near = _SIZE_OR_PLACE.sub(" ", text)
            if not plain[n] and spoken[n] >= {"inner", "outer"} and _LIKE_SAID.search(_SAME_SIZE.sub(" ", _KEEPS.sub(" ", _EVERY.sub(" ", near)))) and not re.search(r"\b(?:keep\w*|stay\w*|remain\w*|still)\b", text, re.I):
                ask(plate, n)  # "The plates are the same."
            for match in re.finditer(rf"(?:([\w’'-]+)\s+)?(?:(?:the|our|this|that|both|either|each|two)\s+)*(?P<part>{_A_PART})(?P<its>['’]s?\s+[\w-]+)?", _CENTRE.sub(" middle plate ", near), re.I):
                if _which(match.group("part"), plate) != other or _own_words(near, held[other], True) != "more" and not match.group("its"):
                    continue
                before, its = (match.group(1) or "").lower(), re.sub(r"^\W*s?\s+", "", match.group("its") or "").lower()
                if its and its not in _ITS_OWN or before and before not in _BEFORE and not (before == "for" and _LIKE_SAID.search(near)):
                    ask(plate, n)
                elif _POINTS_BACK.search(_KEEPS.sub(" ", _CENTRE.sub(" middle plate ", near)[match.end():])):  # "the middle plate gives the metal for them"
                    ask(plate, n)
        return out

    for n, text in enumerate(texts):
        near = [m for m in range(len(texts)) if pieces[m][2] == pieces[n][2]]
        specific = spoken[n] if plain[n] or spoken[n] == {"bolt"} else set() if spoken[n] & given or any(one.name.lower() in text.lower() for one in material_words.named(sentence, tuple(held.values()))) else spoken[n]
        for part in sorted(specific - given | {part for part in specific & given if part not in whole | named and _LIKE_SAID.search(_SAME_SIZE.sub(" ", _KEEPS.sub(" ", text)))}):
            words = _SIZE_OR_PLACE.sub(" ", text)
            says = "own" if _asks_of_the_load(sentence, given, news, held) else _own_words(words, held[part], part in given)
            after = next((m for m in near if m > n), None)
            if says == "bare" and after is not None and not spoken[after]:  # "the middle plate, 4 mm thick"
                says = _own_words(f"{words} {texts[after]}", held[part], part in given)
            elif says == "bare" and after is not None and not spoken[after] & given and _KEEPS.search(texts[after]) and re.fullmatch(r"\s*and\s*", sentence[pieces[n][1]:pieces[after][0]], re.I):
                says = "own"  # "the middle plate and the bolts stay the same"
            if says == "own":
                for step in (1, -1):  # the pieces beside it that speak of no part: "the middle plate is 4 mm thick, same alloy"
                    m = n + step
                    while m in near and not spoken[m] and says == "own":
                        says = "more" if _LIKE_SAID.search(_SAME_SIZE.sub(" ", _KEEPS.sub(" ", texts[m]))) else says
                        m += step
            if says != "own" and not (says == "bare" and re.search(_GOES_ON, sentence[:pieces[n][0] + re.search(_A_PART, text, re.I).start()] if re.search(_A_PART, text, re.I) else "", re.I)):
                ask(part, n)
        names_it = any(one.name.lower() in text.lower() for one in material_words.named(sentence, tuple(held.values())))
        if not plain[n] and spoken[n] >= {"inner", "outer"} and not names_it and _own_words(_EVERY.sub(" ", _SIZE_OR_PLACE.sub(" ", text)), None, True) == "more":  # "The plates are the same."
            for part in ("inner", "outer"):
                if part not in given:
                    ask(part, n)
        few = _FEW.sub(" ", _KEEPS_REST.sub(" ", text))
        every = _EVERY.search(few)
        if not every or options > 1 and not _EVERY_PLATE.search(few):
            continue
        last = next((spoken[m] for m in range(n, -1, -1) if spoken[m]), set())
        if every.group().lower() in ("both", "each") and last and last <= given and _own_words(_EVERY.sub(" ", few), None, True) == "own":
            continue  # "brass outer plates, both 3 mm thick"
        if spoken[n] and (n == 0 or pieces[n - 1][2] != pieces[n][2]) and _own_words(_EVERY.sub(" ", few), None, True) == "own":
            continue  # "Both plates are 200 mm wide."
        for part in ("inner", "outer"):
            if part not in given:
                ask(part, n)
    if not options and (words := _goes_wider(sentence, given, news, held)):
        at = sentence.index(words)
        for part in _KEYS:
            if part not in given | whole | named and not any(part in one.parts for one in out):
                out.append(Alike((part,), None, " ".join(words.split()), (at, at + len(words)), False))
    return out


_AT_A_PLACE = {("inner",): "middle plate", ("outer",): "outer plate", ("bolt",): "bolt", ("inner", "outer"): "plate"}
_POSITION = re.compile(r"\b(?:(?P<outer>outer|outside|cover)|(?P<inner>middle|inner|inside|centre|center|central)|other)\s+$", re.I)
_A_TIE = re.compile(rf"\b(?:from|like|as|match\w*|mirror\w*|cop(?:y|ies)\s+of)\s+(?:(?:an?|the|our)\s+)?(?:{_A_PART}|plates?\b)", re.I)
_FOR_ANOTHER = re.compile(r"\bfor\s+(?:an?|the)\b.*\bones?\b", re.I | re.S)  # "change the lug for a 5 mm one"
# What a question may ask of a part beside `_ITS_OWN`; a few of them not right before a plate, where they would say which: "the strongest plate".
_IT_ASKS = re.compile(r"\b(?:(?:strong|stiff|thick|wide|long|big|large)\s+enough|how\s+(?:strong|stiff)|which\s+(?:(?:one|size)\s+)?(?:is|works?|would\s+be)\s+(?:the\s+)?best|(?:weakest|strongest|critical|safe|ok|okay|best)(?!\s+(?:(?:middle|outer|inner)\s+)?(?:plates?|bolts?|one)))\b", re.I)
_SHARE = re.compile(r"\b0?\.\d+\s+(?:of|times)\s+(?:its|the|their)\s+strengths?\b|\b[1-9]\s+of\s+(?=[1-9]\s+(?:bolts?|rows?|fasteners?|rivets?)\b)|\b\d+\s*(?:%|percent)\s+(?:less|more)\s+(?=loads?\b)", re.I)
_ALSO_ASKED = frozenset("why before after there that not still so then happen happens govern governs limit limits survive survives work works see sees pull pulls stand stands help helps any we i you know knockdown gone missing worst worse utilisation utilization reserve".split())
_ALL_OR_IT = re.compile(rf"{_EVERY.pattern}|\b(?:it|they|them|these|those|ones?)\s+(?:(?:is|are|be|now|all|to|of|from|in|as)\s+)*(?:the|our)\b", re.I)
_ALSO_SAID = frozenset("use bring reduce reduces reduced increase increases increased drop drops lower raise raises cut should compare set go goes pull pulls pulled see sees we i".split())
_EACH_OF_IT = re.compile(rf"\b(?:each|every|both|all)\s+(?:(?:of\s+)?(?:the|our)\s+)?(?={_A_PART})", re.I)
_SEVERAL_VALUES = re.compile(r"(?<![\w.])(?:\d+(?:\.\d+)?\s*(?:,|\band\b|\bor\b)\s*(?:(?:and|or)\s+)?){1,60}(?=\d+(?:\.\d+)?\s*(?:[kMG]?Pa|[kM]?si)\b)", re.I)  # "70, 72 and " of "70, 72 and 74 GPa"
_SEVERAL_SIZES = re.compile(r"(?<![\w.])(?<!\b[A-Z]\s)(?<!\d\s)(?:\d+(?:\.\d+)?\s*,\s*){0,60}\d+(?:\.\d+)?\s*,?\s*\bor\s+(?=\d+(?:\.\d+)?\s*(?:mm|cm|in\b|inch|k?N\b|lbf?\b|bolts?|rows?|holes?))", re.I)  # "5, 6 or " of "5, 6 or 8 mm", and not "36, 5 mm"
_LIST_MARK = re.compile(r"(?:^|(?<=[.?!;\n]))\s*\(?\d\s*\)")  # "2) What fails first?"
_IS_A_RATIO = re.compile(r"\b(?:margins?|ratios?|[ew]\s?/\s?d)\b", re.I)
_ANOTHERS = re.compile(r"\bthe\s+other\s+(?=\w)", re.I)  # "from the other joint" is not of both plates
_GREETING = re.compile(r"^\W*(?:please|thanks|thank\s+you|ok|okay|hi|hello)\b", re.I)


@dataclass(frozen=True)
class ByPlace:
    """A message with each name that the joint holds for a part, said again, written as that part's place ("the lug" as "the middle plate"), so that it
    is read as the part it is and as no sign of another material. `spans`: where, with the parts; `swaps`: what stood there."""

    text: str
    spans: tuple[tuple[int, int, tuple[str, ...]], ...] = ()
    swaps: tuple[tuple[str, str], ...] = ()

    def as_written(self, words: str) -> str:
        """Words of `text` as the engineer wrote them."""
        for place, name in self.swaps:
            words = re.sub(rf"\b{place}\b", lambda _, name=name: name, words, count=1)
        return words


def _one_of(word: str) -> str:
    """A word for a part without its plural."""
    word = re.sub(r"['’]s?$", "", word.lower())
    return word if word == "clevis" else word.removesuffix("s")


_SUBJECT = re.compile(r"\s+(?:(?:plates?|parts?)\s+)?(?:is|are|was|were|becomes?|gets?|goes|has|should|will|changes?|stays?|takes?)\b", re.I)  # "the straps stay, the 7050 aluminium is titanium now": of itself, not of the straps


def _by_place(sentence: str, table: dict[str, Any]) -> ByPlace:
    """The message by place. A word for what a plate is a part of ("lug") is that plate wherever the joint's own name for it holds the word. Any other name, which
    may be a material's ("7075 aluminium"), is the part only where the message points at it as there already ("the 7075 aluminium", and not "use the 7075
    aluminium") and names no other part beside it, since "the outer plates are the 7075 aluminium now" gives that one the material."""
    rows = {"inner": (table.get("members") or {}).get("inner") or {}, "outer": (table.get("members") or {}).get("outer") or {}, "bolt": table.get("bolt") or {}}
    names = {part: str(row["name"]) for part, row in rows.items() if row.get("name")}
    a_part = re.compile(rf"\b{material_words._PART_WORDS}\b", re.I)
    found: list[tuple[int, int, tuple[str, ...]]] = []

    def take(start: int, stop: int, of: tuple[str, ...]) -> None:
        if of in _AT_A_PLACE and not any(start < b and a < stop for a, b, _ in found):
            position = ends_at(_POSITION, sentence, start)
            if position and position.lastgroup and of != (position.lastgroup,) and position.lastgroup in of:
                of = (position.lastgroup,)
            if position and of != (position.lastgroup,):
                return  # "the outer lug", where the middle plate is the lug
            found.append((position.start() if position else start, stop, of))

    for name in sorted({name for name in names.values() if a_part.search(name)}, key=len, reverse=True):
        for match in re.finditer(rf"\b{r'\s+'.join(re.escape(word) for word in name.split())}s?(?![\w-])(?:\s+{_PLATES}\b)?", sentence, re.I):
            take(*match.span(), tuple(part for part, held in names.items() if held.lower() == name.lower()))
    for match in re.finditer(rf"(?<![\w-]){material_words._PART_WORDS}(?![\w/-])(?:\s+{_PLATES}\b)?", sentence, re.I):
        word = _one_of(match.group().split()[0])
        take(*match.span(), tuple(part for part, held in names.items() if word in {_one_of(each) for each in a_part.findall(held)}))
    for start, stop in material_words._unplaced(sentence, frozenset()):
        ahead, after = sentence[:start], sentence[stop:]
        own = f"{sentence[last_end(material_words._SENTENCE, sentence, start):start]} {sentence[stop:next_start(material_words._SENTENCE, sentence, stop)]}"
        if re.search(r"\b(?:the|our|this|that)\s+$", ahead, re.I) and not material_words.takes(sentence, start) and (not material_words.parts_of(own) or _SUBJECT.match(after) and re.search(r"(?:^|[,;:.?!]|\band|\bbut|\bwhile)\s*(?:the|our|this|that)\s+$", ahead, re.I)):
            take(start, stop, tuple(part for part, held in names.items() if material_words.is_named(sentence[start:stop], held)))
    text, at, spans, swaps = "", 0, [], []
    for start, stop, of in sorted(found):
        many = re.search(r"s$", sentence[start:stop], re.I) is not None and _one_of(sentence[start:stop].split()[-1]) != sentence[start:stop].split()[-1].lower() and of != ("inner",)
        place = _AT_A_PLACE[of] + ("s" if many else "")
        text += sentence[at:start]
        spans.append((len(text), len(text) + len(place), of))
        swaps.append((place, sentence[start:stop]))
        text, at = text + place, stop
    return ByPlace(text + sentence[at:], tuple(spans), tuple(swaps))


def _steps_by_place(steps: list[Any], table: dict[str, Any]) -> list[Any]:
    """The plan's steps with the names of their options and their quotes by place."""
    out = []
    for step in steps:
        if isinstance(step, dict) and isinstance(step.get("args"), dict):
            cases = [case | {"name": _by_place(str(case.get("name") or ""), table).text} if isinstance(case, dict) else case for case in step["args"].get("cases") or []]
            step = step | {"quote": _by_place(str(step.get("quote") or ""), table).text, "args": step["args"] | ({"cases": cases} if cases else {})}
        out.append(step)
    return out


# A bare number is nothing said of a material only where it counts or names something ("row 2", "2 times", "a factor of 2", "3 of the bolts") or is one of the values the plan reads.
_IT_NUMBERS = (r"(?:rows?|bolts?|holes?|columns?|cases?|options?|numbers?|no\.?|steps?|joints?|versions?|figures?|tables?|pages?|factors?(?:\s+of(?:\s+safety)?)?|ratios?|margins?|safety|"
               r"loads?|forces?|pitch|spacing|width|length|thickness|diameter|distance|modulus|strength|times|by|x|kte?|[=×*/:+-])\s*(?:is\s+|of\s+|to\s+|=\s*)?$")
_IS_COUNTED = re.compile(r"\s*-?\s*(?:x\b|×|by\b|times\b|of\s+(?:the|them|our|these|those)\b|rows?\b|columns?\b|(?:\w+[\s-]+){0,2}(?:bolts?|fasteners?|rivets?|screws?|pins?|holes?|cases?|options?|steps?|ways?|loads?|hours?|days?|weeks?|years?|cycles?)\b|(?<=\b[1-9])(?!\d)\s+(?:\w+\s+)?(?:plates|sheets|straps|sides)\b|%|percent\b|degrees?\b|°|\))", re.I)
_CODE_WITH_A_SPACE = re.compile(r"(?<![\w.])(?:\d{1,4}\s+\d{1,4}(?![\w.]*\s*(?:mm|in\b|N\b|kN|lbf?|[kMG]?Pa|[kM]?si))|(?!M\b)[A-Z]{1,2}\s\d{1,4})(?![\w/]|\.\d)")  # "17 4", "A 36"
_A_GRADE = re.compile(rf"(?<![\w.,/-])(?P<n>\d+(?:\.\d+)?)\s*(?:MPa|ksi)\s+(?:{_PLATES}|steels?|aluminiums?|aluminums?|alloys?|materials?|metals?)\b", re.I)
_CODE_OF_A_PAIR = re.compile(r"(?<![\w.,/=±+-])(?:(\d{1,2})-(\d{1,2})|([1-9]\d?)/([1-9]\d?)(?!\s+of\b))(?![\w/=-]|[.,]\d|\s*-?\s*(?:mm|cm|in\b|inch|k?N\b|lbf?|[kMG]?Pa|[kM]?si|\"|″|%))")  # "17-4", "18/8"
_A_SIZE_THEN_A_SLASH = re.compile(r"(?<=\d)(\s*(?:mm|cm|in|inch(?:es)?)(?:\s+(?:thick|wide|long))?\s+)/(?=\s+\w)")  # "3 mm / 4130": the slash parts them as a comma does


# What a message says a size or a load was before: "from 7 to 5 mm", "7 -> 5 mm", "5 mm, not 7", "(was 7)". The new value beside it has its unit, or is one the plan reads.
_OLD = r"(?<![\w.,/-])\d+(?:\.\d+)?(?:\s*(?:mm|cm|in|N|kN|lbf?)(?:\s*/\s*(?:mm|in))?\b)?"
# a number with no unit after it
_NO_UNIT = r"(?![\w/]|[.,]\d|\s*-?\s*(?:mm|cm|m|in|inch(?:es)?|ft|mils?|k?N|MN|lbf?|kips?|[kMG]?Pa|[kM]?si|\d)\b|\s*[\"″])"
_NEXT = r"(?P<new>(?<!\d)\d[\d,]*+(?:\.\d++)?)(?P<unit>\s*-?\s*(?:mm|cm|m|in(?:ch(?:es)?)?|ft|mils?|k?N|MN|lbf?|kips?|[kMG]?Pa|[kM]?si|\"|″)(?:\s*/\s*(?:mm|in|m|ft)\b)?(?!\w)|\s+(?:rows?|bolts?|fasteners?|rivets?|columns?|holes?)\b)?"
_THEN_THE_NEW = re.compile(rf"(?:(?:\b(?:up|down)\s+)?\bfrom\s+{_OLD}\s+(?:(?:up|down|over)\s+)?to\s+|(?<=goes\s){_OLD}\s+to\s+|{_OLD}\s*(?:-+>|=>|→)\s*|\bnot\s+{_OLD}\s*,?\s+but\s+)(?={_NEXT})", re.I)
_AFTER_THE_NEW = re.compile(rf"{_NEXT}(?P<old>\s*,?\s*\(?\s*(?:(?:and\s+)?not|instead\s+of|rather\s+than|(?:up|down)\s+from|in\s+place\s+of)\s+{_OLD}{_NO_UNIT}(?!\s+(?:to|but)\b)(?:\s*\))?)", re.I)
_A_NUMBER = re.compile(r"(?P<n>(?<![\w.,/-])\d+(?:\.\d+)?)(?:\s*(?:mm|cm|in|N|kN|lbf?)(?:\s*/\s*(?:mm|in))?\b)?(?![\w/-]|[.,]\d|\s+\d)")
_MADE_OF = re.compile(rf"(?:\b(?:is|are|be|now|in|of|to|use|with|as|into)|[=:]|{_A_PART})\s*$", re.I)  # a number right after these is what a part is now, not what it was
_IT_WAS = re.compile(r"(?:\b(?:from|not|(?:(?:(?:where|when|as|before)\s+)?(?:it|they|that)\s+)?(?:was|were)|previously|formerly|instead\s+of(?:\s+the)?|rather\s+than(?:\s+the)?|vs\.?|versus|against|compared\s+(?:to|with)|(?:used|had)\s+to\s+be)\s*)$", re.I)
_AS_BEFORE = re.compile(r"\s+(?:before|earlier|previously|until\s+now|(?:it|they|that)\s+(?:was|were|had|used\s+to\s+be))\b(?!\s*\d)", re.I)
_LOW = r"(?:1[0-9]|[1-9])"  # the number of a row or a bolt
_ROWS = r"(?:rows?|columns?|bolts?|fasteners?|rivets?|holes?)"
_JOINS = r"(?:\s*(?:,\s*(?:and|or)?|&|\band\b|\bor\b|\bto\b|–|-)\s*)"
_THE_ROWS = re.compile(rf"(?P<rows>\b{_ROWS}\s+){_LOW}(?:{_JOINS}(?:(?:in|at)\s+)?(?:{_ROWS}\s+)?{_LOW})+{_NO_UNIT}"
                       rf"|(?<![\w.,/-]){_LOW}(?:\s+of\s+(?:the\s+)?|{_JOINS})(?={_LOW}\s+{_ROWS}\b)"
                       rf"|(?<=rows)\s*,?\s*\b(?:or|and|not)\s+{_LOW}{_NO_UNIT}"
                       rf"|(?P<which>\bwhich\s+{_ROWS}\b[^.?!;\d]*,\s*){_LOW}{_JOINS}{_LOW}{_NO_UNIT}"
                       rf"|(?P<top>\b(?:top|first|last|worst)\s+){_LOW}(?=\s+[a-z]{{3,}})", re.I)


def _without_old_values(text: str, used: frozenset[float], held: frozenset[float]) -> str:
    """The text without the value that a size or a load had before ("from 7 to 5 mm", "5 mm, not 7", "it was 7"), each letter where it stood. `used` are
    the numbers the plan reads, `held` those the joint holds now for what the plan changes, which are the old value however the words say it."""
    blank = lambda match: " " * len(match.group())  # noqa: E731
    is_new = lambda match: match["unit"] is not None or float(match["new"].replace(",", "")) in used  # noqa: E731
    text = _THEN_THE_NEW.sub(lambda match: blank(match) if is_new(match) else match.group(), text)
    text = _AFTER_THE_NEW.sub(lambda match: match.group()[:match.start("old") - match.start()] + " " * len(match["old"]) if is_new(match) else match.group(), text)
    for match in reversed(list(_A_NUMBER.finditer(text))):
        ahead = text[:match.start()]
        said, then = ends_at(_IT_WAS, text, match.start()), _AS_BEFORE.match(text, match.end())
        stood = float(match["n"]) in held or float(match["n"]) <= 12 and (said or then) and material_words._SIZED.search(text)  # "5 mm, it was 6", where it is 7
        if stood and not re.search(r"\b[A-Z]{1,2}\s$|\d\s$", ahead[-4:]) and (said or then or not ends_at(_MADE_OF, text, match.start()) and not re.match(rf"\s+{_PLATES}\b", text[match.end():], re.I)):
            start, stop = said.start() if said else match.start(), then.end() if then else match.end()
            text = text[:start] + " " * (stop - start) + text[stop:]
    return text


def _one_of_several(text: str) -> str:
    """The text with a list of values or sizes left as its last one, and without the numbers of rows and bolts, each letter where it stood, so that no
    comma of the list parts it."""
    text = _THE_ROWS.sub(lambda match: (word := match["rows"] or match["which"] or match["top"] or "") + " " * (len(match.group()) - len(word)), text)
    for pattern in (_SEVERAL_VALUES, _SEVERAL_SIZES, _LIST_MARK):
        text = pattern.sub(lambda match: " " * len(match.group()), text)
    return text


def _in_full(words: str, text: str, whole: str) -> str:
    """Words of `text` as `whole`, which has the old values too, writes them there."""
    at = re.search(r"\s+".join(re.escape(word) for word in words.split()), text) if words.strip() else None
    return whole[at.start():at.end()] if at else words


def _held_for(entries: list[dict[str, Any]], table: dict[str, Any]) -> frozenset[float]:
    """The numbers that the joint holds now for what the plan changes, in the units of the joint: the 7 of "5 mm, it was 7"."""
    out: set[float] = set()
    for entry in entries:
        found: list[Any] = [table]
        for key in str(entry["path"]).split("."):
            if key == "count":
                found = [len(each) for each in found if isinstance(each, list)]
            else:
                found = [value for each in found for one in (each if isinstance(each, list) else [each]) if isinstance(one, dict)
                         for value in (one.values() if key == "all" else [one.get(key)])]
        out |= {float(value) for value in found if isinstance(value, int | float)}
    return frozenset(out)


def _bare_number(text: str, used: frozenset[float]) -> str | None:
    """A number of the words that nothing is counted, measured or numbered by, with the letter before it: "A 36", "17 4", "36". It may be a material's
    code, whatever the part beside it is called. `used` are the numbers that the plan reads as values."""
    blank = lambda match: " " * (len(match.group()) - 1) + "," if len(match.group()) > 1 else ","  # noqa: E731
    left = _one_of_several(text)
    for match in _A_GRADE.finditer(left):
        if float(match["n"]) not in used:
            return match.group()  # "36 ksi plate" is a grade, where the plan reads no strength of 36
    for pattern in (_SAFETY, _VALUE, material_words._SIZED, _LENGTH_OR_LOAD, _A_COUNT):
        left = pattern.sub(blank, left)
    for match in _CODE_WITH_A_SPACE.finditer(left):
        after = left[match.end():]
        letter = match.group()[0].isalpha()
        if letter and match.group()[:2] == "A " and len(match.group()) == 3 and _IS_COUNTED.match(after) or not letter and _IS_COUNTED.match(after) and re.search(_IT_NUMBERS, left[:match.start()], re.I):
            continue  # "A 4 bolt joint"
        return match.group()
    for match in _CODE_OF_A_PAIR.finditer(left):
        first, second = (match[1], match[2]) if match[1] else (match[3], match[4])
        if int(first) > int(second) and int(first) + int(second) != 100 and not {float(first), float(second)} <= used and not _IS_COUNTED.match(left, match.end()) and not re.search(_IT_NUMBERS, left[:match.start()], re.I):
            return match.group()  # a range or a fraction rises: "2-3", "3/4"; two shares make 100: "60/40"
    if _IS_A_RATIO.search(left):
        return None
    for match in re.finditer(r"(?<![\w.,/-])\d+(?:\.\d+)?(?![\w/-]|[.,]\d)", left):
        if float(match.group()) <= 12 and re.match(r"\s+(?:that\s+)?(?:we|there|it)\s+(?:have|has|had|are|is|were)\b", left[match.end():], re.I):
            continue  # "than the 4 we have", of the rows
        if match.group().startswith("0."):
            continue  # "at 0.8 of its strength": no material's code starts so
        if float(match.group()) not in used and not _IS_COUNTED.match(left, match.end()) and not re.search(_IT_NUMBERS, left[:match.start()], re.I):
            return match.group()
    return None


_SETS_BESIDE = re.compile(r"(?:^|.*\b)(?:and|or|before|after|than|nor|,)\s*(?:(?:the|our|its|both|all|each)\s+)*$", re.I | re.S)
_MAKES = re.compile(r"\b(?:is|are|be|was|were|becomes?|makes?|made|for|from|as|like|instead|into|what)\b", re.I)
_IT_BECOMES = re.compile(r"\b(?:it|they|both|all|everything|everywhere|ones?|these|those)\s+(?:(?:plates?|parts?)\s+)?(?:is|are|was|were|be|being|becomes?|of|in|from)\b", re.I)


def _asks_to_make(text: str) -> bool:
    """Whether a question makes one plate the other ("what if the flange is a clevis?"), and does not only set them side by side ("does the lug or the
    rib fail first?")."""
    at = [match for match in re.finditer(rf"{_A_PART}(?:['’]s)?|\bplates?\b", text, re.I) if _which(match.group()) != "bolt"]
    return _IT_BECOMES.search(text) is not None or any(not _SETS_BESIDE.fullmatch(between := text[one.end():two.start()]) or _MAKES.search(between) is not None for one, two in zip(at, at[1:], strict=False))


def _says_no_more(text: str, asks: bool, names_it: bool, used: frozenset[float]) -> bool:
    """Whether a piece of a message says or asks nothing of a part but its size, its place, its load, a value with its unit, or that it stays. These are
    listed; every other word is asked about ("spare", "taken", "other"), as no list of the words for another material is complete."""
    if _FOR_ANOTHER.search(text) or _bare_number(text, used):
        return False
    text = _GREETING.sub(" ", _VALUE.sub(" 1 mm ", _SAFETY.sub(" ", text)))
    if asks:
        text = _IT_ASKS.sub(" ", _SHARE.sub(" ", text))
    sized = _LENGTH_OR_LOAD.sub(" ", _SAME_SIZE.sub(" ", _KEEPS.sub(" ", _KEPT_BESIDE.sub(" ", text))))
    left = re.sub(rf"{_A_PART}(?:['’]s)?", " ", _EACH_OF_IT.sub(" ", _FEW.sub(" ", sized)), flags=re.I)
    if _A_SIGN.search(left):
        return False
    for token in material_words._TOKEN.findall(left):
        if not (token.lower().replace("’", "'") in _ITS_OWN | _ALSO_SAID or asks and token.lower() in _ALSO_ASKED or re.fullmatch(r"\d+(?:\.\d+)?(?:st|nd|rd|th)?", token)):
            return False
    return asks or not names_it or sized != text or _own_words(text, None, True) != "more"  # "change the lug" says nothing that is its own


def _more_said(by: ByPlace, table: dict[str, Any], entries: list[dict[str, Any]], unsure: list[Alike], news: list[material_words.Named],
               used: frozenset[float], whole_text: str) -> list[Alike]:
    """The parts called by the joint's own name for them of which the message says more than `_says_no_more` allows, in that piece of it or one that
    goes on about them: "swap the lug for a spare", "250 N/mm on the lug. It is from the other joint." Where the words make another plate as the
    named one is ("outer plates from the lug"), it is that other plate that is asked about. `whole_text` is the message with the old values in it."""
    before, by = by.text, replace(by, text=_one_of_several(by.text))
    pieces, out = _pieces(by.text, _CUTS), []
    last: tuple[tuple[str, ...], int] | None = None

    def ask(parts: tuple[str, ...], words: str) -> None:
        for part in parts:
            if not any(part in one.parts for one in [*unsure, *out]):
                quotes = [" ".join(by.as_written(each).split()) for each in (words, whole_text)]
                its_name = str(((table.get(_KEYS[part][0]) or {}).get(_KEYS[part][1]) if _KEYS[part][1] else table.get("bolt") or {}).get("name") or "")
                out.append(Alike((part,), None, next((each for each in quotes if renamed(its_name, each)), f"{quotes[0]} (another)"), (0, 0), False))

    in_sentence: dict[int, set[str]] = {}  # the parts each sentence speaks of, read once
    for start, stop, n in pieces:
        text, as_said = by.text[start:stop], whole_text[start:stop]
        whole = [piece for piece in pieces if piece[2] == n]
        asks = by.text[whole[-1][1]:whole[-1][1] + 1] == "?"
        mine = tuple(dict.fromkeys(part for a, b, of in by.spans if start <= a < stop for part in of))
        others = {part for part in _plates_and_bolts(text) if part not in mine}
        if mine:
            last = (mine, n)
        elif others and (last is None or last[1] != n):
            last = None
        about = mine or (last[0] if last else ())
        if not about and _POINTS_BACK.search(text) and not others:  # "It is from the other joint. Does the lug hold?"
            about = tuple(dict.fromkeys(part for _, _, of in by.spans for part in of))
        if not about:
            continue
        if any(one.name in text and one.parts and not set(one.parts) & set(about) for one in news):
            continue  # another part's new material, which is asked about there
        tie = _A_TIE.search(text) if mine and "bolt" not in mine else None
        touched = _plates_or_bolts([entry["path"] for entry in entries]) - {"bolt"}
        if n not in in_sentence:
            in_sentence[n] = {part for a, b, m in pieces if m == n for part in _plates_and_bolts(by.text[a:b])}
        near = in_sentence[n] | touched
        if tie and (made := tuple(sorted(near - set(mine) - {"bolt"})) or (tuple(touched) if len(touched) < len(mine) else ())):
            if not _same_values(table):
                ask(made, as_said)
            continue
        if mine and (not asks or _asks_to_make(text)) and "bolt" not in mine and not any(set(one.parts) & set(mine) for one in unsure):
            beside = _plates_and_bolts(_SIZE_OR_PLACE.sub(" ", text)) - {"bolt"}
            if _IT_BECOMES.search(text) if asks else _ALL_OR_IT.search(_ANOTHERS.sub(" ", _KEEPS.sub(" ", _EACH_OF_IT.sub(" ", _FEW.sub(" ", text))))):  # "Both are the 7075 aluminium", "it is the lug's metal"
                beside |= {"inner", "outer"}
            if len(beside) > 1:  # one part said to be the other, whatever the words are: "the outer plates are lugs now"
                ask(tuple(sorted(beside)) if len(mine) > 1 else tuple(sorted(beside - set(mine))), as_said)
                continue
        if not _says_no_more(text, asks, bool(mine) and before[start:stop] == as_said, used):  # "the rib was 7" says its size
            ask(about, as_said)
    return out


def _numbers_used(entries: list[dict[str, Any]], steps: list[Any]) -> frozenset[float]:
    """Every number that the plan reads as a value, in its change, its comparisons and its options."""
    said = [entry.get("value") for entry in entries]
    for step in steps:
        args = step.get("args") if isinstance(step, dict) and isinstance(step.get("args"), dict) else {}
        said += [entry.get("value") for of in (args, *(case for case in args.get("cases") or [] if isinstance(case, dict))) for entry in of.get("stated") or [] if isinstance(entry, dict)]
    return frozenset(float(value) for value in said if re.fullmatch(r"\d+(?:\.\d+)?", str(value)))


def _numbers_beside(text: str, table: dict[str, Any], entries: list[dict[str, Any]], unsure: list[Alike], news: list[material_words.Named], used: frozenset[float]) -> list[Alike]:
    """The parts, by whatever name, beside which stands a number that may be a material's (`_bare_number`): "the outer plates are now A 36"."""
    out: list[Alike] = []
    last: set[str] = set()
    names = {part: str(row["name"]) for part, (key, side) in _KEYS.items() if (row := ((table.get(key) or {}).get(side) if side else table.get(key)) or {}).get("name")}
    numbers = _A_COUNT.sub(lambda match: " " * len(match.group()), _one_of_several(text))  # before the text is parted: "rows: 2"
    for start, stop, _ in _pieces(text, _CUTS):
        words = text[start:stop]
        last = _plates_and_bolts(words) | {part for part, name in names.items() if re.search(rf"\b{re.escape(name)}s?\b", words, re.I)} or last
        if (number := _bare_number(numbers[start:stop], used)) is None or any(one.name in words for one in news):
            continue
        of = last or (set(_KEYS) if " " in number else _plates_or_bolts([entry["path"] for entry in entries]))
        for part in sorted(of):
            if not any(part in one.parts for one in [*unsure, *out]):
                out.append(Alike((part,), None, " ".join(words.split()), (start, stop), False))
    return out


def _settled(entries: list[dict[str, Any]], sentence: str, table: dict[str, Any], whole: bool, steps: list[Any]) -> tuple[list[dict[str, Any]], dict[str, Any], str, material_words.Doubt | None]:
    """A description's entries once it is settled what the values of the material before are worth: the entries, the joint they make, what the
    step's line says of those values, and the question where the engineer has to be asked first."""
    if whole or not table:
        return entries, describe_bolted(table or None, entries, whole), "", None
    sentence = without_energies(sentence)  # "GIc = 0.3 N/mm" is of no other material: what is left of the message says whether there is one (amendment 22)
    steps = [step | {"quote": without_energies(str(step["quote"]))} if isinstance(step, dict) and step.get("quote") else step for step in steps]
    by = _by_place(sentence, table) if not material_words._A_LOAD_AT.fullmatch(sentence) else ByPlace(sentence)
    used = _numbers_used(entries, steps)
    held = _held_for(entries, table) - used  # what stays as it is has no value before
    in_full, by = by, replace(by, text=_A_SIZE_THEN_A_SLASH.sub(r"\1,", _without_old_values(by.text, used, held)))
    sentence, steps = by.text, _steps_by_place(steps, table)
    steps = [step | {"quote": _A_SIZE_THEN_A_SLASH.sub(r"\1,", _without_old_values(str(step["quote"]), used, held))} if isinstance(step, dict) and step.get("quote") else step for step in steps]
    touched = tuple(sorted(_plates_or_bolts([entry["path"] for entry in entries])))
    of_options = _words_of_the_option(sentence, steps, table)[0]
    alike = [one for one in _alike(sentence, table, touched=touched) if one.span not in {each.span for each in of_options} and ("bolt" in (one.of, *one.parts) or not _same_values(table))]
    has = _of_a_new_material(sentence, entries, table, steps)[1]
    for one in alike:
        of = one.of if one.sure and len(_options(steps)) < 2 and not _something_added(sentence, table) else _answered_as(one.parts) if len(one.parts) == 1 else None
        if of and _holds_its_own(table, one.parts[0]) and _holds_its_own(table, of):
            entries = _as_the_other(entries, describe_bolted(table, entries), one.parts[0], of)
    read = _without(sentence, [*alike, *of_options])
    beside = _without(sentence, [one for one in [*alike, *of_options] if not one.parts or not set(one.parts) <= has])  # "do the same with the middle plate" is said of that one, where the other has its material
    told = {path[:2] for entry in entries if (path := bolted_path(entry["path"])) and path[2] == "name"}
    unsure = [*_said_beside(beside, entries, table, steps), *(one for one in [*alike, *_same_as_the_new(read, entries, table)] if "bolt" not in (one.of, *one.parts) or re.search(rf"\b{_MATERIAL}\b", one.words, re.I))]
    news = material_words.named(sentence, tuple(_held_names(table).values()), used)
    if by.spans:
        unsure += _more_said(by, table, entries, unsure, news, used, in_full.text)
    unsure += _numbers_beside(sentence, table, entries, unsure, news, used)
    unsure = [replace(one, parts=tuple(part for part in one.parts if not told & {_KEYS[part], ("members", "all")})) for one in unsure]
    named, names = _with_the_new_names(entries, read, table, _carried(steps, table), unsure, lambda words: in_full.as_written(_in_full(words, by.text, in_full.text)))
    stands = describe_bolted(table, named)
    left = _of_the_material_before(stands, named, table, False)
    wanted = [step["args"].get("asks") if step.get("tool") == "answer" else None for step in steps if isinstance(step, dict) and step.get("tool") != "describe" and isinstance(step.get("args"), dict)]
    waits = names or not wanted or not _OF_NO_STRENGTH.issuperset(wanted)
    if left and waits and (doubt := material_words.in_doubt(left, sentence, entries, " and ".join(names) or None)):
        return entries, stands, "", doubt
    if left and material_words.answered(entries) == "kept":
        entries = [*entries, *_with_their_workings(material_words.kept(_of_the_material_before(describe_bolted(table, entries), entries, table, False)), table)]
        stands = describe_bolted(table, entries)
    else:
        entries = named
    return entries, stands, material_words.said(left) + (_strengths_that_stay(table, stands, entries, sentence, left) if entries else ""), None


def _raw(place: Any, sentence: str) -> tuple[str, str]:
    """A number of the sentence and its unit, as an entry of a plan writes them."""
    written = sentence[place.start:place.stop]
    at = re.search(r"\s?-?\s?(?=[A-Za-z\"])", written)
    return (written[:at.start()], written[at.end():]) if at else (written, "")


def _with_both(entries: list[dict[str, Any]], both: Both, sentence: str, table: dict[str, Any]) -> list[dict[str, Any]]:
    """The entries with the joint's width and the whole load on it as one sentence of the message states them, whatever the plan makes of the numbers before it (amendment 15)."""
    (width, wide), (force, unit) = _raw(both.width, sentence), _raw(both.force, sentence)
    two, wrong = _stated([{"path": "layout.width", "value": width, "unit": wide}, {"path": "applied.force", "value": force, "unit": unit}], sentence)
    if wrong:  # a unit written in a way the steps do not take: the same values in millimetres and newtons
        two = [{"path": "layout.width", "value": round(both.width.value, 9), "unit": "mm"}, {"path": "applied.force", "value": round(both.force.value, 9), "unit": "N"}]
    half = (table.get("applied") or {}).get("on") == "half" or any(entry["path"] == "applied.on" for entry in entries)  # "in all" is the whole joint's
    return [*(entry for entry in entries if entry["path"] != "layout.width" and not entry["path"].startswith("applied.")), *two,
            {"path": "applied.width_is", "value": "joint", "unit": None}, *([{"path": "applied.on", "value": "whole", "unit": None}] if half else [])]


def _steps_with_both(steps: list[Any], both: Both, sentence: str) -> list[Any]:
    """The plan's steps with one that describes the joint, and a design held to the whole load that the sentence states, in every option of it."""
    force, unit = _raw(both.force, sentence)
    out = []
    for step in steps:
        if isinstance(step, dict) and step.get("tool") == "design" and isinstance(step.get("args"), dict):
            held = [entry for entry in step["args"].get("stated") or [] if isinstance(entry, dict)]
            if any(entry.get("path") in ("design.load", "design.force") for entry in held):
                held = [*(entry for entry in held if entry.get("path") not in ("design.load", "design.force")), {"path": "design.force", "value": force, "unit": unit}]
            cases = [{**case, "stated": [entry for entry in case.get("stated") or [] if not (isinstance(entry, dict) and (entry.get("path") == "layout.width" or str(entry.get("path")).startswith("applied.")))]} if isinstance(case, dict) else case
                     for case in step["args"].get("cases") or []]  # an option laid out for the width or the load of an earlier sentence would read stronger than it is
            step = {**step, "args": {**step["args"], "stated": held, "cases": [case for case in cases if not isinstance(case, dict) or case["stated"]]}}
        elif isinstance(step, dict) and step.get("tool") == "describe" and isinstance(step.get("args"), dict):  # what the plan makes of the joint's width and its load gives way, and is not counted as used
            step = {**step, "args": {**step["args"], "stated": [entry for entry in step["args"].get("stated") or [] if not isinstance(entry, dict) or entry.get("path") != "layout.width" and not str(entry.get("path")).startswith("applied.")]}}
        out.append(step)
    if not any(isinstance(step, dict) and step.get("tool") == "describe" for step in out):
        out.insert(0, {"tool": "describe", "quote": both.quote, "args": {"stated": [], "whole": False}})
    return out


def _tried_elsewhere(steps: list[Any]) -> list[dict[str, Any]]:
    """The values that the plan's comparisons and designs take from the message, as numbers."""
    stated = [entry for step in steps if isinstance(step, dict) and step.get("tool") in ("compare", "design") and isinstance(step.get("args"), dict)
              for part in (step["args"].get("stated"), *(case.get("stated") for case in step["args"].get("cases") or [] if isinstance(case, dict))) for entry in part or [] if isinstance(entry, dict)]
    out = []
    for entry in stated:
        text = str(entry.get("value") or "")
        out.append({"path": entry.get("path"), "worked": text} if is_working(text) else {"path": entry.get("path"), "value": float(text), "unit": entry.get("unit")} if re.fullmatch(r"\d+(?:\.\d+)?", text) else {"path": entry.get("path")})
    return out


def _check_bolted_plan(raw: dict[str, Any], sentence: str, table: dict[str, Any], tried: str | None = None) -> Checked:
    """A plan judged against the sentence and the joint it was worked out on: only the tools on offer; every quote words of the sentence; one
    description at most, first, every value in it the sentence's; then the answers and the comparisons; at most `MAX_STEPS` steps. Then the
    description made by the engine, which refuses it in its words. Values it leaves out do not refuse it (`worked`). `tried`: the factor of safety
    the model stated on a try before this one, as it wrote it."""
    out, steps = _opened(raw, sentence, shown=shown_numbers(bolted_view(sentence, table)))
    if steps is None:
        if out.question and not settling() and asks_a_value(out.question, sentence):
            out.question, out.reasons = None, [VALUES_FIRST]
        return out
    # one sentence with the joint's width and the whole load on it is worked as it stands, never for a joint described anew or one whose width was not told (amendment 15)
    anew = any(isinstance(step, dict) and step.get("tool") == "describe" and isinstance(step.get("args"), dict) and step["args"].get("whole") is True for step in steps)
    sizes_said = material_words.without_answer(sentence)  # 'The same.', sent after that sentence, takes nothing of it back
    both = both_stated(sizes_said) if table and not anew and own_width(table) is not None else None
    if both:
        steps = _steps_with_both(steps, both, sentence)
    kept: list[dict[str, Any]] = []
    seen: set[str] = set()
    stands, stated_whole = table, False
    kind_said: dict[str, Any] | None = None
    unsettled: str | None = None  # the question on what a load is on, where its words leave that open (amendment 12)
    counted: set[str] = set()  # the loads whose working is held to be one part's times the number of parts, of the entries read last; and of any
    parts_counted: set[str] = set()
    alike = _like_the_skin(sentence)
    # where one of the materials on offer has values of its own, the skin's go to the one that has none, not to the description they all start from
    offers_own = any(str(entry.get("path") if isinstance(entry, dict) else "").startswith("members.outer.") and str(entry["path"]).rpartition(".")[2] in _OF_A_MATERIAL[:4]
                     for step in steps if isinstance(step, dict) and step.get("tool") == "design" and isinstance(step.get("args"), dict)
                     for case in step["args"].get("cases") or [] if isinstance(case, dict) for entry in case.get("stated") or [])
    for index, step in enumerate(steps, start=1):
        def refuse(reason: str, index: int = index) -> None:
            out.reasons.append(f"step {index}: {reason}")

        def one_parts(entries: list[dict[str, Any]], beside: list[dict[str, Any]] | None = None, held: dict[str, Any] = stands) -> list[str]:
            """Why a load among the entries is not the whole joint's by its own words; what its words leave open is asked at the end."""
            nonlocal unsettled, counted, parts_counted
            found = loads(entries, sizes_said, held, beside=beside)
            counted, parts_counted = found.counted, parts_counted | found.counted
            out.asking = found.asking or out.asking
            unsettled = unsettled or (found.asking if found.open else None)
            return found.reasons

        if not isinstance(step, dict):
            refuse("it is not a step")
            continue
        tool, args = step.get("tool"), step.get("args") if isinstance(step.get("args"), dict) else {}
        if tool not in BOLTED_TOOLS:
            refuse(f"{tool!r} is not a tool on offer here; the tools are {', '.join(BOLTED_TOOLS)}")
            continue
        before = set(seen)
        seen.add(tool)
        quote_reason = _quote_reason(step.get("quote"), sentence)
        if quote_reason:
            refuse(quote_reason)
            continue
        quote = step["quote"].strip()
        if tool == "improve":
            reason = _question_reason(args.get("question"), sentence)
            goal = args.get("asks") if args.get("asks") in GOALS else GOALS[0]
            if reason and not left_out(quote):
                refuse(reason)
            elif not reason:
                kept.append(_step(0, "Solver", tool, IMPROVE_LINE[goal], quote=quote, question=args["question"].strip(), change={"action": "improve", "goal": goal}))
            continue
        if tool == "design":
            held, reasons = _stated(args.get("stated"), sentence, design=True) if args.get("stated") else ([], [])
            reasons += one_parts(held)
            options, written, first = [], [], len(_options(steps[:index - 1]))
            for n, case in enumerate(args.get("cases") or [], start=1):
                name = str((case if isinstance(case, dict) else {}).get("name") or "").strip()
                entries, wrong = _stated(case.get("stated"), sentence) if isinstance(case, dict) and case.get("stated") else ([], [])
                reasons += [f"option {n}: {reason}" for reason in [*wrong, *one_parts(entries, held)]]
                if alike and offers_own:  # the one with no value of its own is the skin's in all it leaves out, which the engine fills in and the answer says
                    said = {entry["path"] for entry in entries}
                    if said.isdisjoint(f"members.outer.{key}" for key in _OF_A_MATERIAL[:4]):
                        entries = [entry for entry in entries if entry["path"] != "members.outer.material"]
                    elif kind_said and "members.outer.material" not in said:
                        entries = [*entries, kind_said]
                options.append({"name": _name_only(name)[:80] if name and name_written(name, sentence) else "", "stated": entries})
                written.append(name if options[-1]["name"] else "")
            if reasons:
                if not left_out(quote):
                    for reason in reasons:
                        refuse(reason)
                continue
            if (wide := design_width(options, sizes_said, stands or {})):
                out.reasons.append(f"step {index}: the design's options give another width than the joint has, and the message does not say that it is the joint's, or gives several: ask for the joint's width and the whole load on it")
                out.asking = wide
                continue
            if stands:
                # a name the joint held before this message is the part's place; a joint this message states whole has `_only_a_part`
                placed = str if stated_whole else lambda words, held=stands: _by_place(words, held).text
                message, theirs = placed(sentence), [placed(name) for name in written]
                more = _words_of_the_option(message, steps if stated_whole else _steps_by_place(steps, stands), stands)[1]
                settled = [_as_another_part({**option, "name": placed(option["name"])}, stands, message, more.get(n + first, ""), theirs[n], _words_after(message, theirs, n), stated_whole) for n, option in enumerate(options)]
                settled = [({**one, "name": option["name"]}, doubt) for (one, doubt), option in zip(settled, options, strict=True)]
                if doubt := next((doubt for _, doubt in settled if doubt), None):
                    refuse(doubt.reason)
                    out.asking, out.ask_now = doubt.question, doubt.at_once
                    continue
                options = [option for option, _ in settled]
            kept.append(_step(0, "Solver", tool, _design_line(options, held) + workings_said([*(entry for option in options for entry in option["stated"]), *held]), quote=quote, question=str(args.get("question") or "").strip() or None,
                              change={"action": "design", "options": options, "held": held}))
            continue
        if tool == "answer":
            reason = "only a description states values; an answer's are an empty list" if args.get("stated") else _question_reason(args.get("question"), sentence)
            if not reason and args.get("asks") not in BOLTED_ASKS:
                reason = f"an answer says what its question asks for: asks is one of {', '.join(BOLTED_ASKS)}"
            if reason and not left_out(quote):
                refuse(reason)
            elif not reason:
                kept.append(_step(0, "Report", tool, f"{answer_line(args['question'].strip())} (read as: {ASKS_WORDS[args['asks']]})", quote=quote, question=args["question"].strip(),
                                  change={"asks": args["asks"]}))
            continue
        if tool == "compare" and _sized(args.get("stated")):  # one input to find: the value at which the joint carries its load
            path = next(entry["path"] for entry in args["stated"] if str(entry.get("value") or "").strip() == NEEDED)
            also, wrong = _stated([entry for entry in args["stated"] if entry.get("path") == "bolt.holes"], sentence) if len(args["stated"]) > 1 else ([], [])
            also = _holes_too(also, sentence, stands or {}, sized=True) if path == "bolt.diameter" else []
            reason = _question_reason(args.get("question"), sentence) or (wrong[0] if wrong else None) or (None if path in SIZED else f"{path} is not a size worked out from the load; those are {', '.join(SIZED)}")
            if not reason:
                kept.append(_step(0, "Solver", tool, f"Find {'how many bolts are needed for' if path == 'rows.all.bolts' else 'how many rows are needed for' if path == 'rows.count' else COMPARED_WORDS.get(path.rpartition('.')[2], path) + ' needed for'} the load{HOLES_WORDS[also[0]['value']] if also else ''}", quote=quote, question=args["question"].strip(),
                                  change={"action": "size", "path": path, **({"beside": also} if also else {})}))
            elif not left_out(quote):
                refuse(reason)
            continue
        if tool == "compare":
            entries, reasons = _stated(args.get("stated"), sentence)
            also, entries = [entry for entry in entries if entry["path"] == "bolt.holes"], [entry for entry in entries if entry["path"] != "bolt.holes"]
            reason = _question_reason(args.get("question"), sentence)
            if not reasons and (len(entries) < 2 or len({entry["path"] for entry in entries}) > 1):
                reasons = ["a comparison has two values or more, all under the one path that is varied"]
            reasons = [*([reason] if reason else []), *reasons, *one_parts(entries)]
            if reasons:
                if not left_out(quote):
                    for reason in reasons:
                        refuse(reason)
                continue
            path = entries[0]["path"]
            also = [entry for entry in _holes_too([*entries, *also], sentence, stands or {}) if entry["path"] == "bolt.holes"] if path == "bolt.diameter" else []
            said = ", ".join(f"{entry['value']:g}{f' {entry["unit"]}' if entry['unit'] else ''}" if isinstance(entry["value"], (int, float)) else str(entry["value"]) for entry in entries)
            modulus, materials = path.rpartition(".")[2] == "modulus", path.rpartition(".")[2] == "modulus" and _of_materials(quote if stated_whole or not stands else _by_place(quote, stands).text, path, stands or {}, stated_whole)
            with_it = "" if not modulus else ", each another material, so with no strength of the one before" if materials else ", with the strengths as they are"
            varied = [] if materials else [{"path": path, "value": None}]
            stay = _strengths_that_stay(stands, stands, varied, "", []) if stands and varied else ""
            kept.append(_step(0, "Solver", tool, f"Compare {COMPARED_WORDS.get(path.rpartition('.')[2], path)}: {said}{with_it}{HOLES_WORDS[also[0]['value']] if also else ''}{workings_said(entries)}{stay}", quote=quote, question=args["question"].strip(),
                              change={"action": "compare", "path": path, "values": [{"value": entry["value"], "unit": entry["unit"]} for entry in entries], **({"materials": True} if materials else {}), **({"beside": also} if also else {})}))
            continue
        if args.get("question"):
            refuse("a description asks no question: an answer step asks it, after the description")
            continue
        if before:
            refuse("the joint is described once, in one step, before any answer or comparison")
            continue
        whole = args.get("whole") is True or not table
        said = args.get("stated")
        entries, reasons = ([], []) if not said and (both or not whole and any(one.sure for one in _alike(_by_place(sentence, table).text, table))) else _stated(said, sentence)
        if reasons:
            for reason in reasons:
                refuse(reason)
            continue
        parts = one_parts(entries, held={} if whole else table)
        against = [*parts, *(reason for reason in misread(entries, sentence, counted) if not (parts and "written as the load on each bolt" in reason))]  # a value the sentence writes, under a path its own words speak against (amendment 7)
        if (parts or unsettled or any(worked_from_a_part(entry) for entry in entries)) and not whole and not both and (which := another_width(entries, sizes_said, table, _tried_elsewhere(steps))[1] or strip_of_a_part(entries, sizes_said, table)):  # it asks for the whole load too, and is asked before any other question on that load
            refuse("the message gives another width than the joint has, and does not say for certain whose it is: ask for the joint's width and the whole load on it")
            out.asking = which
            continue
        if against:
            for reason in against:
                refuse(reason)
            continue
        entries = _one_row(_bolts_too(entries, sentence), sentence) if whole else _bolts_too(entries, sentence)
        if alike and not offers_own:
            entries = _of_the_skins_material(entries, [], {} if whole else table)
        elif alike:
            kind_said = next((entry for entry in entries if entry["path"] == "members.outer.material"), None)
            entries = [entry for entry in entries if entry is not kind_said]
        entries = _holes_too(entries, sentence, {} if whole else table)
        if not entries and args.get("stated") and not both:
            refuse("a description states at least one value")
            continue
        # another width than the joint has is asked about, unless the message says for certain what it is the width of (amendment 15)
        entries, which, settled = (_with_both(entries, both, sentence, table), None, True) if both else another_width(entries, sizes_said, {} if whole else table, _tried_elsewhere(steps))
        if which:
            out.reasons.append(f"step {index}: the message gives another width than the joint has, and does not say for certain whose it is: ask for the joint's width and the whole load on it")
            out.asking = which
            continue
        entries = entries if settled else _width_is(entries, sentence, {} if whole else table)
        entries = _with_units(_constants_said(entries, sentence, {} if whole else table), table, whole)
        bare = _bare(entries) if whole else []
        if bare and not any(entry["path"] == "units" for entry in entries):
            out.reasons.append(f"step {index}: the sentence writes no units, so {', '.join(bare)} cannot be read: ask which units its values are in")
            out.asking = "Which units are these values in?"
            continue
        note = ""
        try:
            entries, stands, note, doubt = _settled(entries, sentence, table, whole, steps)
            stated_whole = whole
            if doubt:
                out.reasons.append(f"step {index}: {doubt.reason}")
                out.asking, out.ask_now = doubt.question, doubt.at_once
                continue
            if rim := rim_open(entries, sentence) if side_settles(stands) else None:
                out.reasons.append(f"step {index}: how wide the joint is hangs on layout.side_distance, and the sentence does not say that this distance is to the sides: state it as the distance to the end where it is one, or ask")
                out.asking = rim
                continue
            if not bolted_missing(stands):
                bolted_report(Bolted(stands))
        except MissingValues as exc:
            out.reasons.append(f"step {index}: {exc}")
            out.asking = typical_values.none_held(asks_for(exc.missing), exc.missing, sentence)
            continue
        except REFUSALS as exc:
            refuse(str(exc))
            continue
        kept.append(_step(0, "Setup", tool, f"{'State the joint' if not table else 'State the joint anew' if whole else 'Change the joint'}: {'; '.join(bolted_words(stands, entries))}{workings_said(entries)}{note}", quote=quote,
                          change={"action": "describe", "stated": entries, "whole": whole}))
    questions = [step["question"] for step in kept if step.get("question")]
    comparing = any(step["tool"] in ("compare", "design", "improve") for step in kept) or sum(step["tool"] == "answer" for step in kept) > 1
    left = None if out.reasons else asked_unplanned(sentence, quotes_of(steps), out.unread, parts=True,
                                                    given=lambda start, stop: asked_in(sentence[start:stop], questions) or only_set_out(sentence[start:stop], comparing) or sets_a_factor(sentence, start, stop + 1))
    if left:
        out.reasons.append(left)
    if table and kept and "describe" not in seen and not out.reasons:  # a material that the sentence's words change, and no step states
        entries, now, note, doubt = _settled([], sentence, table, False, steps)
        if doubt:
            out.reasons.append(doubt.reason)
            out.asking, out.ask_now = doubt.question, doubt.at_once
        elif entries:
            stands = now
            kept.insert(0, _step(0, "Setup", "describe", f"Change the joint: {'; '.join(bolted_words(stands, entries))}{note}", quote=kept[0]["quote"], change={"action": "describe", "stated": entries, "whole": False}))
    if len(kept) > MAX_STEPS:
        out.reasons.append(f"the plan has {len(kept)} steps; a plan has at most {MAX_STEPS}")
    if table and not out.reasons and "describe" not in seen and (which := another_width([], sizes_said, table, _tried_elsewhere(steps))[1]):  # a width that no step takes (amendment 15)
        out.reasons.append("the message gives another width than the joint has, which no step takes: ask for the joint's width and the whole load on it")
        out.asking = which
    if not table and kept and "describe" not in seen:
        out.reasons.append("no bolted joint is stated yet, so there is no result to answer from: describe the one the sentence states")
        out.asking = asks_for(bolted_missing({}))
    if not kept and not out.reasons:
        out.reasons.append("no step of the plan stands")
    if (outside := not_worked(sentence)) and any(step["tool"] != "answer" or step["change"]["asks"] not in ("rules", "outside") for step in kept):
        out.reasons.append(outside[0])
        out.asking = outside[1]
    if out.reasons:
        return out
    if unsettled:  # asked at once: no second try of the model settles what the message leaves open
        out.question = unsettled
        return out
    if table and stands:  # an answer worked with the strengths there are says so, of the plates and bolts its question speaks of
        line = " ".join(step["line"] for step in kept if step["tool"] == "describe")
        for step in kept:
            if step["tool"] == "answer" and step["change"]["asks"] not in _OF_NO_STRENGTH:
                step["line"] += _strengths_an_answer_uses(stands, f"{step['question']} {step['quote']}", line)
    changing = change_of_strength(sentence)
    for n, step in enumerate(kept, start=1):
        step["n"] = n
        if changing and step["change"]:
            step["change"]["change_said"] = True
    out.steps = kept
    told = next((step["change"] for step in kept if step["tool"] == "describe"), {"stated": [], "whole": False})
    held = None if told["whole"] else (table.get("safety") or {}).get("factor")
    factor = next((entry["value"] for entry in told["stated"] if entry["path"] == "safety.factor"), held)
    quoted = {step["quote"] for step in kept}
    raw_steps = [step["args"] for step in steps if isinstance(step, dict) and isinstance(step.get("args"), dict) and str(step.get("quote") or "").strip() in quoted]
    written = [entry for args in raw_steps for stated in (args.get("stated"), *(case.get("stated") for case in args.get("cases") or [] if isinstance(case, dict))) for entry in stated or [] if isinstance(entry, dict)]
    left = left_over(sentence, written, told["stated"], _held(table), factor, tried, counted=parts_counted)
    if both:
        left = [(place, reason) for place, reason in left if not superseded(sentence, both, place, table)]
    factors = [place.start for place, reason in left if reason == NO_FACTOR]
    out.unread = [part for part in out.unread if (at := sentence.find(part["quote"])) < 0 or not any(at <= start < at + len(part["quote"]) for start in factors)]
    out.unread += said_left(sentence, left, [part["quote"] for part in out.unread], factor is not None)
    return out


def _sized(stated: Any) -> bool:
    """Whether a comparison's one entry, beside which holes a bolt goes in, asks for the value of an input, not for its results at several."""
    asked = [entry for entry in stated if not (isinstance(entry, dict) and entry.get("path") == "bolt.holes")] if isinstance(stated, list) else []
    return len(asked) == 1 and isinstance(asked[0], dict) and str(asked[0].get("value") or "").strip() == NEEDED


# Which holes the bolts of a comparison or a size are in, at the end of its step's line.
HOLES_WORDS = {"kept": ", in the holes there are", "new": ", in new holes with the same clearance", "open": ", in the holes there are and in new ones, whichever is weaker"}


IMPROVE_LINE = {"failure": "Try each input higher and lower, and rank what raises the failure load", "bolts": "Try each input higher and lower, and rank what lowers the load on the most loaded bolt"}


def _design_line(options: list[dict[str, Any]], held: list[dict[str, Any]]) -> str:
    """A design step in words: what is chosen from, and what it is held to, as the sentence wrote them."""
    named = []
    for option in options:
        sizes = []
        for path, words in (("layout.width", "{} wide"), ("members.outer.thickness", "{} thick"), ("members.inner.thickness", "{} thick"), ("bolt.diameter", "{} bolts")):
            values = [entry for entry in option["stated"] if entry["path"] == path]
            if values:
                numbers = [f"{entry['value']:g}" if entry["unit"] == values[-1]["unit"] else f"{entry['value']:g} {entry['unit']}" for entry in values]
                sizes.append(words.format(f"{' or '.join(filter(None, (', '.join(numbers[:-1]), numbers[-1])))} {values[-1]['unit'] or ''}".strip()))
        if option["name"] or sizes:
            named.append(", ".join([*([option["name"]] if option["name"] else []), *sizes]))
    said = {"longest": "no longer than {}", "load": "to carry at least {}", "force": "to carry at least {} in all", "aim": "the {} of them"}
    limits = [said[entry["path"].rpartition(".")[2]].format(f"{entry['value']:g} {entry['unit'] or ''}".strip() if isinstance(entry["value"], (int, float)) else entry["value"]) for entry in held]
    return "; ".join(["Lay out the rows, the bolts across and the distances by the design rules", *([f"choose from {'; or '.join(named)}"] if named else []), *limits])


COMPARED_WORDS = {"count": "the number of rows", "pitch": "the spacing across the load", "spacing": "the spacing between the rows", "thickness": "the thickness", "diameter": "the bolts' diameter",
                  "modulus": "the modulus", "edge_distance": "the distance to the plate's end", "width": "the width", "bolts": "the bolts in each row"}


def bolted_digest(table: dict[str, Any]) -> str:
    """The SHA-256 of the joint's table as the page holds it, the plan's `base`: as a repair's."""
    return repair_digest(table)


def make_bolted_plan(assistant: Any, sentence: str, table: dict[str, Any], calls: list, asked: list[tuple[str, str]] | None = None) -> Planned:
    sentence = inch_marks(fastener_sizes(decimal_points(sentence)))
    tried: list[str] = []  # a factor of safety the model once stated is not lost where its next try leaves it out

    def check(raw: dict[str, Any]) -> Checked:
        out = check_bolted_plan(raw, sentence, table, asked, tried[0] if tried else None)
        tried.extend(filter(None, [factor_tried(raw)]))
        return out

    return plan_with(assistant, calls, view=lambda refused: bolted_view(sentence, table, refused), schema=bolted_schema(), check=check, system=SPECIALIST.instructions)


def worked(table: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """A plan carried out: the table its description leaves, its answer (`bolted_report`), or what is still missing with the one question that
    asks for it, and each comparison, each input tried and each design by its step (`kind` says which of the two last). Raises the engine's refusal of a table it cannot work."""
    described = next((step for step in steps if step["tool"] == "describe"), None)
    if described:
        table = describe_bolted(table or None, described["change"]["stated"], described["change"]["whole"])
        if any(step["change"].get("change_said") for step in steps if step.get("change")):  # and stays with the joint: a later answer stands on the same strengths
            table["change_said"] = True
    done: dict[int, dict[str, Any]] = {}
    for step in steps:
        if step["tool"] == "design":  # the joint is then the one laid out, and every answer after it is that one's
            try:
                found = design_bolted(table, step["change"]["options"], design_limits(step["change"]["held"], table["units"]))
            except MissingValues as exc:
                return {"table": table, "report": None, "missing": exc.missing, "question": asks_for(exc.missing), "compared": {}}
            table = found["table"]
            done[step["n"]] = {"kind": "design", **{key: value for key, value in found.items() if key not in ("table", "report")}}
        elif step["tool"] == "compare" and step["change"]["action"] == "size":  # a size the sentence leaves to be found is then the joint's
            try:
                found = size_bolted(table, step["change"]["path"], step["change"].get("beside"))
            except MissingValues as exc:
                return {"table": table, "report": None, "missing": exc.missing, "question": asks_for(exc.missing), "compared": {}}
            except ValueError as exc:
                done[step["n"]] = {"kind": "size", "path": step["change"]["path"], "refused": str(exc)}
                continue
            if found["stated"] is None:
                table = found["table"]
            done[step["n"]] = {"kind": "size", **{key: value for key, value in found.items() if key != "table"}}
    sized = any(step["tool"] == "design" or step["tool"] == "compare" and step["change"]["path"] in ("layout.pitch", "rows.all.bolts") for step in steps)  # how the bolts lie is what is looked for
    missing = bolted_missing(table) or (["how many bolts each row has"] if not sized and bolts_open(table) else [])
    if missing:
        return {"table": table, "report": None, "missing": missing, "question": asks_for(missing), "compared": {}}
    compared = done
    for step in steps:
        if step["tool"] == "improve":
            try:
                compared[step["n"]] = {"kind": "improve", **improve_bolted(table, step["change"]["goal"])}
            except MissingValues as exc:
                compared[step["n"]] = {"kind": "improve", "refused": f"{exc}. State {', '.join(exc.missing)}."}
            except ValueError as exc:
                compared[step["n"]] = {"kind": "improve", "refused": str(exc)}
        if step["tool"] == "compare" and step["change"]["action"] == "compare":
            change = step["change"]
            unit = change["values"][0]["unit"]
            try:
                if any(value["unit"] != unit for value in change["values"]):
                    raise ValueError("The values compared are in different units; give them in one")
                compared[step["n"]] = compare_bolted(table, change["path"], [value["value"] for value in change["values"]], unit, change.get("beside"), keep=not change.get("materials"))
            except MissingValues as exc:
                return {"table": table, "report": None, "missing": exc.missing, "question": asks_for(exc.missing), "compared": {}}
            except ValueError as exc:
                compared[step["n"]] = {"path": change["path"], "refused": str(exc)}
    spoken = not described and any(step["change"].get("change_said") for step in steps if step.get("change"))  # the joint is as it was, and this answer lists its strengths
    return {"table": table, "report": bolted_report(Bolted(table | {"change_said": True} if spoken else table)), "missing": [], "question": None, "compared": compared}
