"""The planner for a flush scarf repair or a scarf joint (ADR-0243 amendment 2): an engineer's sentence read by one call to the model into a plan
of the scarf's own tools, with the checks and the one approval every plan has (ADR-0144). A scarf is not a kept project: the conversation
holds its table and sends it with the sentence, and the plan's `base` is its digest, as a bolted joint's is (`bolted_planner.py`).

- The tools: `describe` (the scarf, or any part of it, in values, by the engine's `describe_scarf`), `answer` (a question of the result) and
  `compare` (several values of one input). The length a load needs is no tool of its own: it is a description with the load and `scarf.find`.
- `check_scarf_plan`: the checks a plan passes before it is kept. A description that leaves values out is kept: what is stated is not lost,
  and what is missing is asked for by code, all of it at once (`worked`). The model never asks for a value.
- `worked`: a plan carried out at its approval: the table its description leaves, the answer or what is still missing, and the comparisons.

Nothing here computes a result (ADR-0001): every number in a step is one the sentence writes, with its unit as written, one worked from those
by fixed code (`worked_values`), or a library record's own where the sentence asks for typical values (ADR-0240).
"""

from __future__ import annotations

import re
from typing import Any

from anisotropy_engine.joint import MissingValues
from anisotropy_engine.scarf import Scarf, scarf_report
from anisotropy_engine.scarf_description import ANGLE_UNITS, compare_scarf, describe_scarf, scarf_kind, scarf_left, scarf_path, scarf_words
from anisotropy_engine.units import UNIT_SYSTEMS

from . import specialists, tool_list, typical_values
from .bolted_words import NOT_USED, Written, factored_values, said_left
from .fracture_energy import Figure, energies_said, taken_for_a_load
from .joint_parts import asked_in
from .joint_planner import _BRITTLE, _NO_LOAD, _degree_unit, _name_only, _percent_left, _spelled, _written_word
from .planner import (MAX_STEPS, VALUES_FIRST, Checked, Planned, _nullable, _question_reason, _quote_reason, answer_line, asked_unplanned, asks_a_value, asks_for,
                      decimal_points, left_out, only_set_out, plan_with, quotes_of, settling, shown_numbers)
from .planner_kinds import REFUSALS, _count, _no_unit, _number, _opened, _schema, _step, _unit, name_written, repair_digest
from .scarf_confirm import to_confirm
from .scarf_factor import SLOPE_ONE, SLOPE_TO, factor_stated, factor_unmet, factors_said, numbers_unsaid, only_a_factor
from .scarf_said import COLDER_OR_WARMER, change_sign, pushed
from .scarf_sides import misplaced, shown_anyway
from .scarf_unused import lowers_a_strength, numbers_unused, only_lowers, unused_needs, worked_at
from .units_kept import unit_reason as kept_reason
from .worked_values import is_working, plain_value, worked_entry, workings_said

SPECIALIST = specialists.load("scarf")
SCARF_TOOLS = SPECIALIST.tools_offered("scarf")
SCARF_ARGS = ("stated", "whole", "question", "asks")
SCARF_ASKS = ("strength", "length", "bond", "plies", "outside", "whole")
# How the question was read, said after it in the answer step's line.
ASKS_WORDS = {"strength": "the load it carries, and what fails first", "length": "the scarf length the load needs", "bond": "the shear stress in the bond along the scarf",
              "plies": "where the laminate and the patch reach their strength", "outside": "what is assumed and left out", "whole": "the result as a whole"}

_SIDE = "<side>"
PATH_WORDS: dict[str, str] = {
    "units": f"the unit system to answer in, one of {', '.join(UNIT_SYSTEMS)}; stated only when the sentence asks for one",
    f"{_SIDE}.layup": "its layup, copied whole with its brackets, its repeat and its s; angles are from the load",
    f"{_SIDE}.ply_thickness": "one ply's thickness", f"{_SIDE}.E1": "the ply's modulus along its fibres", f"{_SIDE}.E2": "the ply's modulus across its fibres",
    f"{_SIDE}.G12": "the ply's in-plane shear modulus", f"{_SIDE}.nu12": "the ply's Poisson's ratio",
    f"{_SIDE}.F1t": "the ply's strength along its fibres in tension", f"{_SIDE}.F1c": "the same in compression", f"{_SIDE}.F2t": "the ply's strength across its fibres in tension",
    f"{_SIDE}.F2c": "the same in compression", f"{_SIDE}.F6": "the ply's in-plane shear strength",
    f"{_SIDE}.alpha1": "the ply's thermal expansion along its fibres", f"{_SIDE}.alpha2": "the same across its fibres",
    f"{_SIDE}.modulus": "its one modulus along the load, where the sentence gives no plies", f"{_SIDE}.thickness": "its whole thickness, where the sentence gives no plies",
    f"{_SIDE}.tension_strength": "its strength in tension along the load, where the sentence gives no plies", f"{_SIDE}.compression_strength": "the same in compression",
    f"{_SIDE}.thermal_expansion": "its thermal expansion along the load", f"{_SIDE}.name": "what the sentence calls it or its material, in its words",
    "scarf.slope": "the scarf's length over its depth: 20 for 20 to 1, 20:1, 1:20, 1 in 20 or 1/20, with no unit", "scarf.angle": "the scarf's angle to the surface, in degrees",
    "scarf.length": "the scarf's length along the load, on one side of the damage", "scarf.length_per_ply": "how far the slope runs for each ply it cuts, a length",
    "scarf.depth": "how deep the scarf goes, where it does not go through the whole laminate", "scarf.plies_removed": "how many plies it goes through, where not all of them",
    "scarf.find": "length, where the sentence asks how long the scarf has to be, or which slope it needs, for a load it states",
    "damage.length": "the damage's length or diameter along the load, which is the flat bottom of a scarf that does not go through the whole laminate",
    "adhesive.shear_modulus": "the adhesive's shear modulus", "adhesive.thickness": "the bond line's thickness", "adhesive.shear_strength": "the adhesive's shear strength",
    "adhesive.plastic_strain": "the adhesive's shear strain past its elastic limit, up to failure", "adhesive.name": "what the sentence calls the adhesive, in its words",
    "temperature.cure": "the temperature the bond cured at", "temperature.service": "the temperature it is used or tested at",
    "temperature.change": "how much the temperature has changed since the cure, below zero where it cooled, where the sentence gives that and not the two temperatures",
    "applied.load": "the load per unit width; 0 to take the load off", "applied.stress": "the load as a stress over the laminate's whole thickness",
    "applied.force": "a total force", "applied.width": "the width that force acts on", "applied.direction": "tension or compression, where the sentence says it",
    "safety.factor": "the factor of safety the repair has to keep on its load, by whatever name, as a number of 1 or more; 1 to take it off. It is kept with the scarf",
    "check.criterion": "what the plies are checked by, only where the sentence names it: max_stress, tsai_hill or tsai_wu", "check.f12_star": "Tsai-Wu's F12*, a number with no unit",
}
# Offered only where the sentence asks for typical or published values (ADR-0240): each names a record of the library, and code fills in its values.
TYPICAL_WORDS = {f"{_SIDE}.library": "the library's ply whose published values fill what the sentence leaves out of that side's ply, by its id in the list of typical, with no unit; with the layup as the sentence writes it",
                 "adhesive.library": "the library's adhesive whose published values fill what the sentence leaves out of the adhesive, by its id in the list of typical, with no unit"}
_TYPICAL_PATH = re.compile(r"(?P<row>laminate|patch|both|adhesive)\.library")
SCARF_TOOL_WORDS: dict[str, tuple[str, dict[str, str]]] = tool_list.step_words("scarf_planner", SCARF_TOOLS, "scarf")


def _held(table: dict[str, Any]) -> dict[str, Any]:
    """The scarf as it stands, each value written with its unit, and never a name it holds (R-11)."""
    system = UNIT_SYSTEMS.get(table.get("units"), UNIT_SYSTEMS["mm-MPa"])

    def written(path: str, value: Any) -> Any:
        kind = scarf_kind(path) if scarf_path(path) else None
        own = "delta_T" if kind == "temperature" else kind
        return f"{value:g} {system[own][1]}" if isinstance(own, str) and own in system and isinstance(value, (int, float)) else value

    return {name: {key: written(f"{name}.{key}", value) for key, value in row.items() if key != "name"} if isinstance(row, dict) else row for name, row in table.items()}


def scarf_view(ask: str, table: dict[str, Any], refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown: the sentence; the scarf as it stands, null where none is stated yet; the paths; and the tools."""
    view: dict[str, Any] = {
        "sentence": ask, "scarf": _held(table) if table else None, "paths": [{"path": path, "is": words} for path, words in PATH_WORDS.items()],
        "tools": [{"name": name, "does": SCARF_TOOL_WORDS[name][0], "takes": dict(SCARF_TOOL_WORDS[name][1])} for name in SCARF_TOOLS]}
    if typical_values.asked(ask):
        view["paths"] += [{"path": path, "is": words} for path, words in TYPICAL_WORDS.items()]
        view["typical"] = typical_values.shown()
    if refused is not None:
        view["refused"] = {"plan": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def scarf_schema() -> dict[str, Any]:
    text = {"type": "string"}
    entry = {"type": "object", "properties": {"path": text, "value": text, "unit": text}, "required": ["path", "value", "unit"], "additionalProperties": False}
    return _schema(list(SCARF_TOOLS), {"stated": {"type": "array", "items": entry}, "whole": _nullable({"type": "boolean"}), "question": _nullable(text),
                                       "asks": _nullable({"type": "string", "enum": list(SCARF_ASKS)})})


_TENS = {"ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "twenty-five": 25, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "eighty": 80, "hundred": 100}
_OTHER_AFTER = re.compile(r"\s*-?\s*(?:pl(?:y|ies)\b|layers?\b|deg|°|º|%|per\s?cent\b)", re.I)


def _slope_written(value: float, sentence: str) -> bool:
    """Whether the sentence writes a number as a slope, whichever way up."""
    number = rf"(?<![\d.]){re.escape(f'{value:g}')}(?:\.0+)?(?![\d.]*\d)"
    words = "|".join(word.replace("-", r"[-\s]") for word, tens in _TENS.items() if tens == value)
    number = rf"(?:{number}|\b(?:{words})\b)" if words else number
    return bool(re.search(rf"{number}{SLOPE_TO}{SLOPE_ONE}", sentence, re.I) or re.search(rf"(?<![\d.]){SLOPE_ONE}{SLOPE_TO}{number}", sentence, re.I)
                or re.search(rf"{number}\s*(?:times|x|×)\s+(?:the\s+|its\s+|as\s+)?(?:\w+\s+){{0,2}}?(?:thick|depth|deep)", sentence, re.I))


def _slope(written: str, unit: str | None, sentence: str) -> tuple[float | None, str | None]:
    """A slope as the engine takes it, the length over the depth, from the ways it is copied; or why it is not the sentence's: a number the sentence
    gives to something else ("16 plies", "3 degrees", "20 mm"), or one the wrong way up."""
    copied = re.fullmatch(rf"(?P<a>\d+(?:\.\d+)?){SLOPE_TO}1(?:\.0+)?|1(?:\.0+)?{SLOPE_TO}(?P<b>\d+(?:\.\d+)?)|(?P<c>\d+(?:\.\d+)?)", written.strip(), re.I)
    if unit is not None and not re.fullmatch(r"(?:to|:|in)\s*1|to\s+one", unit, re.I) or copied is None:
        return None, f"scarf.slope is a number with no unit, 20 for 20 to 1, not {written!r}{'' if unit is None else f' {unit}'}"
    value = float(next(part for part in copied.groups() if part))
    if value < 1:
        return None, f"scarf.slope is the scarf's length over its depth, 20 for 1 in 20, so {written} is the wrong way up: give what 1 is divided by it, as a working"
    if _slope_written(value, sentence):
        return value, None
    number, reason = _number(f"{value:g}", sentence, "scarf.slope")
    if reason:
        return None, reason
    places = [found.end() for found in re.finditer(rf"(?<![\d.]){re.escape(f'{value:g}')}(?:\.0+)?(?![\d.]*\d)", sentence)]
    if _no_unit(number, None, sentence) or places and all(_OTHER_AFTER.match(sentence, at) for at in places):
        return None, f"the sentence does not give {value:g} as a slope: it is a count, an angle or a length there, with a path of its own"
    return value, None  # "and at 30?", of a scarf whose slope stands, or one of a list


_PUSHED = re.compile(r"\b(?:compress\w*|push\w*|crush\w*|squeez\w*|shorten\w*)\b", re.I)
_PER_PLY = re.compile(r"\s*(?:/|per|for\s+(?:each|every)|each|a|every)\s*ply\b.*$|\s+of\s+(?:overlap|taper|length)\b.*$", re.I)


def _word(path: str, written: str, unit: str | None, kind: object, sentence: str) -> tuple[dict[str, Any] | None, str | None]:
    """A value that is a word: one on offer, a name, a layup or a criterion; None with no reason for a name that is not the sentence's."""
    if unit is not None:
        return None, f"{path} is stated in words, and takes no unit"
    if path == "check.criterion" or kind == "layup":
        named, reason = _written_word(path, written, "layup" if kind == "layup" else "criterion", sentence)
        return (None, reason) if reason else ({"path": path, "value": named, "unit": None}, None)
    if isinstance(kind, tuple):
        if written not in kind:
            return None, f"{path} is one of {', '.join(kind)}, not {written!r}"
        if path == "applied.direction" and written == "compression" and not _PUSHED.search(sentence):
            return None, "the sentence does not say that the repair is pushed: applied.direction is not stated"
        return {"path": path, "value": written, "unit": None}, None
    return ({"path": path, "value": _name_only(written)[:80], "unit": None} if name_written(written, sentence) else None), None


_WHICH_WAY = "the sentence does not say plainly whether it is colder or warmer in use than at the cure"
PUSHED = "the sentence says the load pushes the repair: applied.direction is compression, stated in a description"


def _turned(value: float, sentence: str) -> str | None:
    """Why a temperature change is not the sentence's: its sign is the other one, or is not told."""
    sign = change_sign(value, sentence) if value else 1
    if sign is None:
        return _WHICH_WAY
    if value * sign < 0:
        return f"in use it is {'colder' if sign < 0 else 'warmer'} than at the cure, so its change is {'negative' if sign < 0 else 'positive'}: {-value:g}, not {value:g}"
    return None


def _bare_load(entries: list[dict[str, Any]]) -> str | None:
    """The question a load with no unit is asked back with: beside a load that stands it may be a force or a load per width, up to many times apart."""
    bare = [entry["value"] for entry in entries if entry["path"] in ("applied.load", "applied.stress") and entry["unit"] is None and entry["value"]]
    return f"Which unit is the load of {', '.join(f'{value:g}' for value in bare)} in, for example N/mm or kN on a width?" if bare else None


def _entry(path: str, written: str, unit: str | None, sentence: str, held: float | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """One value in the engine's form, the sentence's with its unit as written, or why it is not; neither where it is left out. `held`: the factor of
    safety the scarf has."""
    kind = scarf_kind(path)
    if path == "safety.factor":
        factor, reason = factor_stated(written, unit, sentence, held)
        return (None, reason) if reason else ({"path": path, "value": factor, "unit": None}, None)
    if path == "scarf.length_per_ply" and unit is not None:
        unit = _PER_PLY.sub("", unit) or None
    if kind in (None, "layup") or isinstance(kind, tuple):
        return _word(path, written, unit, kind, sentence)
    if is_working(written):
        entry, reason = worked_entry(path, written, unit, "strain" if path == "adhesive.plastic_strain" else kind, sentence)
        if entry and path == "adhesive.plastic_strain" and entry["unit"] == "%":
            entry |= {"value": entry["value"] / 100, "unit": None}
        if entry and path == "scarf.slope" and entry["value"] < 1:
            reason = "scarf.slope is the scarf's length over its depth, so it is more than 1"
        if entry and kind == "delta_T":
            reason = "temperature.change is a change the sentence gives as one: the cure's and the service's temperatures are temperature.cure and temperature.service"
        return (None, reason) if reason else (entry, None)
    if path == "scarf.slope":
        slope, reason = _slope(written, unit, sentence)
        return (None, reason) if reason else ({"path": path, "value": slope, "unit": None}, None)
    if kind == "count":
        count, reason = _count(written, sentence, path)
        reason = reason or (f"{path} is a count, and takes no unit" if unit is not None and not re.fullmatch(r"pl(?:y|ies)", unit, re.I) else None)
        return (None, reason) if reason else ({"path": path, "value": count, "unit": None}, None)
    if re.fullmatch(r"[-+]?0(?:\.0*)?", written) and (path == "applied.load" and _NO_LOAD.search(sentence) or path == "adhesive.plastic_strain" and _BRITTLE.search(sentence)):
        return {"path": path, "value": 0.0, "unit": None}, None  # the nought is the words': "with no load", "linear to failure"
    number, reason = _number(written, sentence, path)
    if reason:
        return None, reason
    value = float(number)
    if kind == "ratio":
        if path == "adhesive.plastic_strain":
            named = _spelled(unit, "strain")
            if named not in (None, "%"):
                return None, f"{path} is a strain, with no unit or in %, not in {unit}"
            if named is None and (reason := _percent_left(value, None, sentence)):
                return None, f"{path}: {reason}"
            return {"path": path, "value": value / 100 if named else value, "unit": None}, None
        return (None, f"{path} is a ratio, and takes no unit") if unit is not None else ({"path": path, "value": value, "unit": None}, None)
    if kind == "angle":
        named = "deg" if unit is None else unit.strip().rstrip(".").lower()
        if named not in (*ANGLE_UNITS, "º"):
            return None, f"{path} is in degrees, not in {unit}"
        beside = re.search(rf"(?<![\d.]){re.escape(f'{value:g}')}(?:\.0+)?\s*-?\s*(?:deg|°|º)", sentence, re.I)
        if not beside and _slope_written(value, sentence):
            return None, f"the sentence writes {value:g} as a slope, not as an angle: it is scarf.slope"
        return {"path": path, "value": value, "unit": "deg"}, None
    if kind in ("alpha", "delta_T", "temperature"):
        named, reason = _degree_unit(value, unit, kind, sentence)
        reason = reason or (_turned(value, sentence) if kind == "delta_T" else None)
        return (None, f"{path}: {reason}") if reason else ({"path": path, "value": value, "unit": named}, None)
    converted, reason = _unit(unit, sentence)
    converted = converted if reason else _spelled(converted, str(kind))
    reason = reason or _no_unit(number, converted, sentence) or kept_reason(number, converted, sentence, takes=str(kind))
    return (None, f"{path}: {reason}") if reason else ({"path": path, "value": value, "unit": converted}, None)


def _stated(entries: Any, sentence: str, held: float | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """A description's or a comparison's entries in the engine's form, or why not."""
    if not isinstance(entries, list) or not entries:
        return [], ["a description states at least one value"]
    out, reasons = [], []
    for n, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            reasons.append(f"its value {n} is not a path and a value")
            continue
        path, (written, unit) = entry.get("path"), plain_value(str(entry.get("value") or "").strip(), str(entry.get("unit") or "").strip() or None)
        if scarf_path(path) is None or path.endswith((".library", ".dataset")):
            reasons.append(f"{path!r} is not a path a description states")
            continue
        found, reason = _entry(path, written, unit, sentence, held)
        if reason:
            reasons.append(reason)
        elif found:
            out.append(found)
    return out, reasons


def _typical(entries: Any, sentence: str) -> tuple[Any, list[dict[str, Any]], list[str], list[str]]:
    """The entries with those that name a library record taken out, the published values they stand for (ADR-0240), what the step says of them, and why
    one is not taken. What the sentence states of the same side stays the sentence's."""
    named = [entry for entry in entries if isinstance(entry, dict) and _TYPICAL_PATH.fullmatch(str(entry.get("path")))] if isinstance(entries, list) else []
    rest = [entry for entry in entries if entry not in named] if named else entries
    filled, said, reasons = [], [], []
    stated = {str(entry.get("path")) for entry in rest if isinstance(entry, dict)} if named else set()
    for entry in named:
        row = _TYPICAL_PATH.fullmatch(entry["path"])["row"]
        kind = typical_values.ADHESIVE if row == "adhesive" else typical_values.PLY
        record, reason = typical_values.record(str(entry.get("value") or "").strip(), kind, sentence)
        if reason:
            reasons.append(reason)
            continue
        values = typical_values.filled(record, kind, row, stated)
        filled += values
        used = ["tply" if key == "ply_thickness" else key for key in (value["path"].rpartition(".")[2] for value in values) if key != "name"]
        note = typical_values.words(record, kind, sentence, used) if used else None
        said += [note] if note and note not in said else []
    return rest, filled, said, reasons


_LOADS = ("applied.load", "applied.stress", "applied.force")
FRACTURE_ENERGY = "fracture_energy"  # the server's own reason: a figure the message gives to a fracture energy, which nothing worked here takes (amendment 11)


def _energy_as_load(entries: Any, sentence: str) -> tuple[list[str], str | None]:
    """Why a load a plan states, or loads it compares, are not the sentence's: its words give the number to a fracture energy, whose unit may be a load's, or they do not
    say which of the two it is, which is then the question for the engineer (amendment 11)."""
    given = [(str(entry.get("value") or "").strip(), str(entry.get("unit") or "")) for entry in entries if isinstance(entry, dict) and entry.get("path") in _LOADS] if isinstance(entries, list) else []
    if not given:
        return [], None
    energies, unsettled = taken_for_a_load([(written, is_working(written), unit) for written, unit in given], sentence)
    if energies:
        return [f"the sentence gives {_and(energies)} to a fracture energy, which is no load and is not used here: leave it out, state a load only where the sentence gives one, "
                "plan the rest of the sentence, and list those words as not read"], None
    if unsettled:
        many = len(unsettled) > 1
        return [f"the sentence does not say whether {_and(unsettled)} is a load or a fracture energy"], f"{'Are' if many else 'Is'} {_and(unsettled)} the load{'s' if many else ''}, or {'fracture energies' if many else 'a fracture energy'}?"
    return [], None


def _and(figures: list[Figure]) -> str:
    said = [figure.said for figure in figures]
    return " and ".join([", ".join(said[:-1]), said[-1]] if len(said) > 1 else said)


def _energies_left(sentence: str, energies: list[Figure]) -> list[dict[str, Any]]:
    """The figures of fracture energies as the page lists them, in the engineer's own words, each words once."""
    left = said_left(sentence, [(Written(f.start, f.stop, "", f.value, f.value), NOT_USED) for f in energies], [])
    return [{"quote": part["quote"], "reason": FRACTURE_ENERGY} for part in left]


def _with_energies(unread: list[dict[str, Any]], sentence: str, energies: list[Figure]) -> list[dict[str, Any]]:
    left = _energies_left(sentence, energies)
    return [part for part in unread if not any(part["quote"] in one["quote"] or one["quote"] in part["quote"] for one in left)] + left


def _energy_answer(sentence: str, energies: list[Figure], table: dict[str, Any]) -> str:
    """What is said where a message comes to nothing else than its fracture energy."""
    quotes = " and ".join(f"“{part['quote'].strip().rstrip('.')}”" for part in _energies_left(sentence, energies))
    applied = _held(table).get("applied") or {}
    load = applied.get("load") or applied.get("stress") or applied.get("force")
    return f"No fracture energy or toughness is used in this calculation, so {quotes} changes nothing.{f' The load is still {load}.' if load else ''}"


def _same_back(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The entries without a patch that only repeats the laminate, in a scarf through all of it: the patch is then the plies removed, put back,
    which is what the engine takes where none is stated. In a scarf of part of the thickness the whole layup is no such patch, and stays."""
    at = {entry["path"]: (entry["value"], entry["unit"]) for entry in entries}
    own = {path.partition(".")[2]: value for path, value in at.items() if path.startswith("patch.") and path != "patch.name"}
    if not own or {"scarf.depth", "scarf.plies_removed"} & set(at) or any(at.get(f"laminate.{key}", at.get(f"both.{key}")) != value for key, value in own.items()):
        return entries
    return [entry for entry in entries if not entry["path"].startswith("patch.") or entry["path"] == "patch.name"]


_RAISED = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
_AMERICAN = {"in", "psi", "ksi", "Msi", "lb", "kip", "lb/in", "kip/in"}
_NO_SYSTEM = {None, "deg", "degC", "degF", "K"}  # what says nothing of lengths and loads


def _with_units(entries: list[dict[str, Any]], table: dict[str, Any], whole: bool) -> list[dict[str, Any]]:
    """The entries with a unit system where none is stated: the one the sentence's own units belong to. Every value keeps the unit it was written in."""
    if any(entry["path"] == "units" for entry in entries) or table.get("units") and not whole:
        return entries
    units = [entry["unit"] for entry in entries if entry["unit"] not in _NO_SYSTEM and "/deg" not in entry["unit"] and "/K" not in entry["unit"]]
    if not units:
        return entries if not table.get("units") else [{"path": "units", "value": table["units"], "unit": None}, *entries]
    return [{"path": "units", "value": "US" if sum(unit in _AMERICAN for unit in units) * 2 > len(units) else "mm-MPa", "unit": None}, *entries]


def _bare(entries: list[dict[str, Any]]) -> list[str]:
    """The lengths, stresses and loads of a scarf of its own that have no unit: with none in the sentence they cannot be read."""
    return [entry["path"] for entry in entries if entry["unit"] is None and entry["value"] and scarf_kind(entry["path"]) in ("length", "stress", "modulus", "N", "force")]


def _compared_words(path: str) -> str:
    words = {"scarf.slope": "the slope", "scarf.angle": "the scarf's angle", "scarf.length": "the scarf's length", "scarf.length_per_ply": "the length for each ply", "adhesive.thickness": "the bond line's thickness",
             "safety.factor": "the factor of safety"}
    side, _, key = path.partition(".")
    said = key.replace("_", " ")
    return words.get(path) or (f"{said} of both" if side == "both" else f"the load's {said}" if side == "applied" and key != "load" else "the load" if side == "applied" else f"the {side}'s {said}")


def _value_said(entry: dict[str, Any]) -> str:
    value = entry["value"]
    return str(value) if isinstance(value, str) else f"{value:g}{' to 1' if entry['path'] == 'scarf.slope' else f' {entry["unit"]}' if entry['unit'] else ''}"


def _plain(said: str) -> str:
    """The words of a plan's line with units as an engineer writes them: 8.8 × 10⁻⁶ per °C, not 8.8e-06 1/degC."""
    said = re.sub(r"(\d)e([+-]\d+)(?= )", lambda m: f"{m[1]} × 10{str(int(m[2])).translate(_RAISED)}", said)
    said = re.sub(r" 1/(?:deg([CF])|K)\b", lambda m: f" per °{m[1]}" if m[1] else " per K", said)
    return re.sub(r" deg([CF])\b", r" °\1", said)


def _is_pushed(table: dict[str, Any]) -> bool:
    held = table.get("applied") or {}
    return held.get("direction") == "compression" or min(held.get("load") or 0, held.get("stress") or 0) < 0


def check_scarf_plan(raw: dict[str, Any], sentence: str, table: dict[str, Any], shows: bool = False) -> Checked:
    """A plan judged against the sentence and the scarf it was worked out on: only the tools on offer; every quote words of the sentence; one
    description at most, first, every value in it the sentence's; then the answers and the comparisons; at most `MAX_STEPS` steps. Then the
    description made by the engine, which refuses it in its words. Values it leaves out do not refuse it (`worked`). `shows`: whether a new statement's
    values are shown for the engineer's yes after this, so that a question that would only list them is not asked before it (amendment 8)."""
    out, steps = _opened(raw, sentence, shown=shown_numbers(scarf_view(sentence, table)))
    energies = energies_said(sentence)
    if steps is None:
        if energies and out.reasons and not out.said:
            out.said, out.unread = _energy_answer(sentence, energies, table), _with_energies(out.unread, sentence, energies)
        if out.question and not settling() and asks_a_value(out.question, sentence):
            out.question, out.reasons = None, [VALUES_FIRST]
        return out
    kept: list[dict[str, Any]] = []
    seen: set[str] = set()
    held = (table.get("safety") or {}).get("factor")  # the factor of safety the scarf has
    loads: list[dict[str, Any]] = []
    for index, step in enumerate(steps, start=1):
        def refuse(*reasons: str, index: int = index) -> None:
            out.reasons.extend(f"step {index}: {reason}" for reason in reasons)

        if not isinstance(step, dict):
            refuse("it is not a step")
            continue
        tool, args = step.get("tool"), step.get("args") if isinstance(step.get("args"), dict) else {}
        if tool not in SCARF_TOOLS:
            refuse(f"{tool!r} is not a tool on offer here; the tools are {', '.join(SCARF_TOOLS)}")
            continue
        first = not seen
        seen.add(tool)
        if quote_reason := _quote_reason(step.get("quote"), sentence):
            refuse(quote_reason)
            continue
        quote = step["quote"].strip()
        if tool == "answer":
            reason = "only a description states values; an answer's are an empty list" if args.get("stated") else _question_reason(args.get("question"), sentence)
            if not reason and args.get("asks") not in SCARF_ASKS:
                reason = f"an answer says what its question asks for: asks is one of {', '.join(SCARF_ASKS)}"
            if reason and not left_out(quote):
                refuse(reason)
            elif not reason:
                kept.append(_step(0, "Report", tool, f"{answer_line(args['question'].strip())} (read as: {ASKS_WORDS[args['asks']]})", quote=quote, question=args["question"].strip(),
                                  change={"asks": args["asks"]}))
            continue
        if tool == "compare":
            taken, unsettled = _energy_as_load(args.get("stated"), sentence)
            if taken:
                out.asking, out.ask_now = unsettled, unsettled is not None
                out.said, out.unread = _energy_answer(sentence, energies, table) if energies else None, _with_energies(out.unread, sentence, energies)
                refuse(*taken)
                continue
            entries, reasons = _stated(args.get("stated"), sentence, held)
            reasons += factored_values(entries, sentence)
            if not reasons and (len(entries) < 2 or len({entry["path"] for entry in entries}) > 1):
                reasons = ["a comparison has two values or more, all under the one path that is varied"]
            if reason := _question_reason(args.get("question"), sentence):
                reasons = [reason, *reasons]
            if not reasons and all(entry["unit"] is None for entry in entries) and (asked := _bare_load(entries)):
                reasons, out.asking = ["the sentence gives the loads compared no unit"], asked
            if reasons:
                if any(_WHICH_WAY in reason for reason in reasons):
                    out.asking = COLDER_OR_WARMER
                if not left_out(quote):
                    refuse(*reasons)
                continue
            path = entries[0]["path"]
            loads += entries
            kept.append(_step(0, "Solver", tool, f"Compare {_compared_words(path)}: {', '.join(map(_value_said, entries))}{workings_said(entries)}", quote=quote, question=args["question"].strip(),
                              change={"action": "compare", "path": path, "values": [{"value": entry["value"], "unit": entry["unit"]} for entry in entries]}))
            continue
        if args.get("question"):
            refuse("a description asks no question: an answer step asks it, after the description")
            continue
        if not first:
            refuse("the scarf is described once, in one step, before any answer or comparison")
            continue
        taken, unsettled = _energy_as_load(args.get("stated"), sentence)
        if taken:
            out.asking, out.ask_now = unsettled, unsettled is not None  # a second plan would only choose one of the two readings: the engineer says which
            out.said, out.unread = _energy_answer(sentence, energies, table) if energies else None, _with_energies(out.unread, sentence, energies)
            refuse(*taken)
            continue
        whole = args.get("whole") is True or not table
        written, typical, notes, reasons = _typical(args.get("stated"), sentence)
        entries, wrong = _stated(written, sentence, held) if written or not typical else ([], [])
        wrong = wrong + factored_values(entries, sentence)
        if reasons or wrong:
            if any(_WHICH_WAY in reason for reason in wrong):
                out.asking = COLDER_OR_WARMER
            refuse(*reasons, *wrong)
            continue
        if not whole and (asked := _bare_load(entries)):
            refuse("the sentence gives the load no unit")
            out.asking = asked
            continue
        if whole:
            entries = _same_back(entries)
        entries = [*_with_units(entries, table, whole), *typical]
        bare = _bare(entries) if whole else []
        if whole and not any(entry["path"] == "units" for entry in entries):
            if bare:
                refuse(f"the sentence writes no units, so {', '.join(bare)} cannot be read: ask which units its values are in")
                out.asking = "Which units are these values in?"
                continue
            entries = [{"path": "units", "value": "mm-MPa", "unit": None}, *entries]  # nothing stated has a unit yet: a slope, a layup
        try:
            stands = describe_scarf(table or None, entries, whole)
            if pushed(sentence) and not _is_pushed(stands):
                refuse(PUSHED)
                continue
            if not scarf_left(stands):
                scarf_report(Scarf(stands))
        except MissingValues as exc:
            refuse(str(exc))
            out.asking = typical_values.none_held(asks_for(exc.missing), exc.missing, sentence)
            continue
        except REFUSALS as exc:
            refuse(str(exc))
            continue
        said = _plain("; ".join(scarf_words(stands, [entry for entry in entries if entry not in typical])))
        if table and not whole:
            said = said.removeprefix("the scarf: ")  # "Change the scarf" says it already
        kept.append(_step(0, "Setup", tool, f"{'State the scarf' if not table else 'State the scarf anew' if whole else 'Change the scarf'}: {said}{workings_said(entries)}{''.join(f'. {note}' for note in notes)}",
                          quote=quote, change={"action": "describe", "stated": entries, "whole": whole}))
    questions = [step["question"] for step in kept if step.get("question")]
    several = any(step["tool"] == "compare" for step in kept) or len(questions) > 1
    left = None if out.reasons else asked_unplanned(sentence, quotes_of(steps), out.unread, parts=True,
                                                    given=lambda start, stop: asked_in(sentence[start:stop], questions) or only_set_out(sentence[start:stop], several) or only_a_factor(sentence, start, stop + 1))
    if left:
        out.reasons.append(left)
    if len(kept) > MAX_STEPS:
        out.reasons.append(f"the plan has {len(kept)} steps; a plan has at most {MAX_STEPS}")
    if table and kept and "describe" not in seen and pushed(sentence) and not _is_pushed(table):
        out.reasons.append(PUSHED)
    if not table and kept and "describe" not in seen:
        out.reasons.append("no scarf is stated yet, so there is no result to answer from: describe the one the sentence states")
        out.asking = asks_for(scarf_left({}))
    if not kept and not out.reasons:
        out.reasons.append("no step of the plan stands")
    told = next((step["change"] for step in kept if step["tool"] == "describe"), {"stated": [], "whole": False})
    now = next((entry["value"] for entry in told["stated"] if entry["path"] == "safety.factor"), None if told["whole"] else held)
    counted = [n for n in (now, *(value["value"] for step in kept if step["tool"] == "compare" and step["change"]["path"] == "safety.factor" for value in step["change"]["values"])) if n]
    compared_with = loads
    values = [*told["stated"], *loads]  # as the plan states them and compares them, with what each was worked from
    if not out.reasons and (elsewhere := misplaced(sentence, told["stated"], compared_with, {} if told["whole"] else table, bool(told["whole"]))) \
            and not (shows and shown_anyway(elsewhere) and to_confirm(table, kept)):  # a value on a side, or in a way, that its words do not name (amendment 7)
        out.reasons.append(elsewhere[0])
        out.asking, out.ask_now = elsewhere[1], True  # the words may be read wrongly here, and a second plan that did what the reason says would pass: only the engineer settles it
    loads = [entry for entry in values if entry["path"].startswith("applied.")]
    worked_into = worked_at(sentence, values, _held(table)) if not out.reasons else {}
    if not out.reasons and not settling() and (unmet := factor_unmet(sentence, counted, held, loads, worked_into)):
        out.reasons.append(unmet)
    if not out.reasons:
        after = describe_scarf(table or None, told["stated"], told["whole"]) if told["stated"] else table
        compared = [value["value"] for step in kept if step["tool"] == "compare" and step["change"]["path"] == "safety.factor" for value in step["change"]["values"]]
        stated = next((entry["value"] for entry in told["stated"] if entry["path"] == "safety.factor"), None)
        factors, places = factors_said(sentence, stated, compared, [entry for entry in told["stated"] if entry["path"].startswith("applied.")], worked_into, after)
        unsaid = numbers_unsaid(sentence, places, lambda these: [one for one in numbers_unused(sentence, values, _held(table), these) if not any(f.start < one[0].stop and one[0].start < f.stop for f in energies)], lambda left: unused_needs(sentence, values, _held(table), after, left))
        said = [*(part for part in unsaid if part.get("needs") != {}), *_energies_left(sentence, energies), *factors]  # a value the scarf has, said again, is in the answer; every factor stated goes on the page's record, counted or not
        out.unread = [part for part in out.unread if not any(part["quote"] in one["quote"] or one["quote"] in part["quote"] for one in said)] + said
        out.steps = [step | {"n": n} for n, step in enumerate(kept, start=1)]
    return out


def scarf_digest(table: dict[str, Any]) -> str:
    """The SHA-256 of the scarf's table as the page holds it, the plan's `base`: as a repair's."""
    return repair_digest(table)


_PART_OF_AN_INCH = re.compile(r"(?<!and )(?<!and a )(?<!and-a-)\b(?:(?P<h>(?:a\s+)?half)|(?P<t>three[\s-]+quarters?)|(?P<q>(?:an?\s+|one\s+)?quarter))(?:\s+of)?(?:\s+an)?[\s-]+inch\b(?!\s+and\b)", re.I)


def read_sentence(sentence: str) -> str:
    """The sentence as the model is shown it and the checks read it: its numbers as every planner's (`decimal_points`), and a part of an inch said in words
    in digits, "half an inch per ply" as "0.5 inch per ply", as a taper is often given. "One and a half inches" is left as it is."""
    return decimal_points(_PART_OF_AN_INCH.sub(lambda found: f"{'0.5' if found['h'] else '0.75' if found['t'] else '0.25'} inch", sentence))


def factors_of(ask: str) -> list[dict[str, Any]]:
    """The factors of safety a message states that is not worked, as `unread` holds them: each is in no value, and the page's record keeps it."""
    return factors_said(read_sentence(ask))[0]


def _left_by(checked: Checked, table: dict[str, Any]) -> dict[str, Any]:
    """The scarf a plan leaves: the one its description makes, or the one that stands."""
    told = next((step["change"] for step in checked.steps if step["tool"] == "describe"), None)
    return describe_scarf(table or None, told["stated"], told["whole"]) if told and told["stated"] else table


def make_scarf_plan(assistant: Any, sentence: str, table: dict[str, Any], calls: list) -> Planned:
    """The plan for a sentence on the scarf. One that stands but leaves a strength as it was where the sentence lowers it is asked for once more, and only once. What comes back is
    taken only where it lowers those strengths, to a value their words give, and changes nothing else (`only_lowers`): the words can be read wrongly here, or worked wrongly by the
    model, and no second plan may read a load above the first. Else the first stands, with those words named beside it as before (amendment 9)."""
    sentence = read_sentence(sentence)
    first: dict[str, Any] = {}

    def check(raw: dict[str, Any]) -> Checked:
        checked = check_scarf_plan(raw, sentence, table, shows=True)
        if not checked.ok or first and raw == first["raw"]:
            return checked
        if first:
            compares = [step["change"] for step in checked.steps if step["tool"] == "compare"]
            if checked.question is not None or compares != first["compares"] or not only_lowers(first["scarf"], left := _left_by(checked, table), first["needs"]) \
                    or set(scarf_left(left)) - set(scarf_left(first["scarf"])):  # nor may it leave more to ask for
                return Checked(reasons=["it changes more than the strengths the sentence lowers"])
            now = [part["quote"] for part in checked.unread]
            checked.unread += [part for part in first["unread"] if not any(part["quote"] in quote or quote in part["quote"] for quote in now)]
            return checked
        if checked.question is not None:
            return checked
        scarf = _left_by(checked, table)
        lowered = [part for part in checked.unread if part.get("reason") == "not_used" and lowers_a_strength(part.get("needs"), scarf)]
        if not lowered:
            return checked
        needs: dict[str, list[float]] = {}
        for part in lowered:
            for path, do in part["needs"].items():
                needs.setdefault(path, []).extend(do)
        first.update(raw=raw, scarf=scarf, needs=needs, compares=[step["change"] for step in checked.steps if step["tool"] == "compare"], unread=[part for part in checked.unread if part not in lowered])
        said = " and ".join(f"“{part['quote']}”" for part in lowered)  # no value is written: which strength it is, is the model's to read and the engineer's to see
        return Checked(reasons=[f"the sentence says {said}, and the description states the strength as it was before that. Where the sentence asks for the strength to be lowered, state it with those words worked "
                                "in, its value a working, on the side and in the direction they name, and change nothing else. Where it says that is done already, or is not to be done, leave the strength as it is and list the words as not read"])
    return plan_with(assistant, calls, view=lambda refused: scarf_view(sentence, table, refused), schema=scarf_schema(), check=check, system=SPECIALIST.instructions)


def worked(table: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """A plan carried out: the table its description leaves, its answer (`scarf_report`), or what is still missing with the one question that asks
    for it, and each comparison by its step. Where all that is missing is the one input compared, and nothing else is asked, the comparisons are the
    whole answer: `report` is null with nothing missing. Raises the engine's refusal of a table it cannot work."""
    described = next((step for step in steps if step["tool"] == "describe"), None)
    if described:
        table = describe_scarf(table or None, described["change"]["stated"], described["change"]["whole"])
    comparing = [step for step in steps if step["tool"] == "compare"]
    missing, alone = scarf_left(table), False
    if missing and comparing and len(comparing) + (described is not None) == len(steps):
        def lacking(change: dict[str, Any]) -> list[str]:
            try:
                return scarf_left(describe_scarf(table, [{"path": change["path"], **change["values"][0]}]))
            except ValueError:
                return missing
        still = [words for step in comparing for words in lacking(step["change"])]
        missing, alone = list(dict.fromkeys(still)), not still
    if missing:
        return {"table": table, "report": None, "missing": missing, "question": asks_for(missing), "compared": {}}
    compared: dict[int, dict[str, Any]] = {}
    for step in comparing:
        change = step["change"]
        unit = change["values"][0]["unit"]
        try:
            if any(value["unit"] != unit for value in change["values"]):
                raise ValueError("The values compared are in different units; give them in one")
            compared[step["n"]] = compare_scarf(table, change["path"], [value["value"] for value in change["values"]], unit)
        except ValueError as exc:
            compared[step["n"]] = {"path": change["path"], "refused": str(exc)}
    return {"table": table, "report": None if alone else scarf_report(Scarf(table)), "missing": [], "question": None, "compared": compared}
