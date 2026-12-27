"""The planner for a laminate worked by hand (ADR-0247): an engineer's sentence read by one call to the model into a plan of the laminate's own tools,
with the checks and the one approval every plan has (ADR-0144). It is not a kept project: the conversation holds its table and sends it with the
sentence, and the plan's `base` is its digest, as a flush scarf's is (`scarf_planner.py`).

- The tools: `describe` (the laminate, its strip, load, temperature and check, or any part of them, in values, by the engine's `describe_plies`),
  `answer` (a question of the result) and `compare` (several values of one input, two layups among them).
- `check_plies_plan`: the checks a plan passes before it is kept. A description that leaves values out is kept, and code asks for what is missing: only
  what the questions asked need (`plies_left`), all of it at once. The model never asks for a value.
- `worked`: a plan carried out at its approval: the table its description leaves, the answer or what is still missing, and the comparisons.

Nothing here computes a result (ADR-0001): every number in a step is one the sentence writes, with its unit as written, one worked from those
by fixed code (`worked_values`), or a library record's own where the sentence asks for typical values (ADR-0240).
"""

from __future__ import annotations

import re
from typing import Any

from anisotropy_engine.joint import MissingValues
from anisotropy_engine.layup_text import layup_angles
from anisotropy_engine.plies import ASKS as PLIES_ASKS
from anisotropy_engine.plies import RESULTANTS, STRAINS, STRESSES, Laminate, plies_left, plies_report
from anisotropy_engine.plies_description import compare_plies, describe_plies, plies_kind, plies_path, plies_words
from anisotropy_engine.units import UNIT_SYSTEMS

from . import specialists, tool_list, typical_values
from .bolted_words import NO_FACTOR, NOT_USED, factor_left, speaks_of_factor, unused
from .joint_parts import asked_in
from .joint_planner import _NO_LOAD, _degree_unit, _name_only, _percent_left, _spelled
from .laminate_checks import unlikely
from .layup_code import NotACode, expanded
from .planner import (MAX_STEPS, VALUES_FIRST, Checked, Planned, _nullable, _question_reason, _quote_reason, answer_line, asked_unplanned, asks_a_value, asks_for,
                      decimal_points, left_out, only_set_out, plan_with, quotes_of, settling, shown_numbers)
from .planner_kinds import REFUSALS, _no_unit, _number, _opened, _schema, _step, _unit, name_written, repair_digest
from .scarf_planner import _PUSHED, _plain, _with_units
from .worked_values import is_working, plain_value, worked_entry, workings_said
from .written_layup import layup_written

SPECIALIST = specialists.load("plies")
PLIES_TOOLS = SPECIALIST.tools_offered("plies")
# How the question was read, said after it in the answer step's line.
ASKS_WORDS = {"strength": "the load its first ply fails at", "last": "the load it carries after its first ply has failed", "stress": "the stress in its plies", "strain": "its strain, stretch and curvature",
              "stiffness": "its moduli, Poisson's ratio and expansion", "matrices": "its stiffness matrices", "section": "the average stress over its section", "hole": "the peak of stress at the hole",
              "outside": "what is assumed and left out", "whole": "the result as a whole"}

PATH_WORDS: dict[str, str] = {
    "units": f"the unit system to answer in, one of {', '.join(UNIT_SYSTEMS)}; stated only when the sentence asks for one",
    "laminate.layup": "its layup, copied whole with its brackets, signs, repeat and s; angles are from the load's direction, x. One ply, or plies all one way, is [0], [30] or [0]8",
    "laminate.ply_thickness": "one ply's thickness", "laminate.thickness": "the whole laminate's thickness, where the sentence gives that and not a ply's",
    "laminate.E1": "the ply's modulus along its fibres", "laminate.E2": "the ply's modulus across its fibres", "laminate.G12": "the ply's in-plane shear modulus", "laminate.nu12": "the ply's major Poisson's ratio",
    "laminate.F1t": "the ply's strength along its fibres in tension (Xt)", "laminate.F1c": "the same in compression (Xc)", "laminate.F2t": "the ply's strength across its fibres in tension (Yt)",
    "laminate.F2c": "the same in compression (Yc)", "laminate.F6": "the ply's in-plane shear strength (S)",
    "laminate.eps1t": "the ply's strain at failure along its fibres in tension", "laminate.eps1c": "the same in compression", "laminate.eps2t": "the ply's strain at failure across its fibres in tension",
    "laminate.eps2c": "the same in compression", "laminate.gamma12": "the ply's shear strain at failure",
    "laminate.alpha1": "the ply's thermal expansion along its fibres", "laminate.alpha2": "the same across its fibres", "laminate.name": "what the sentence calls its material, in its words",
    "strip.width": "the strip's or the coupon's width", "strip.hole": "the diameter of the hole in it", "strip.length": "the length whose stretch is asked for",
    "applied.force": "a total force along x, on the strip's width",
    **{f"applied.{key}": words for key, words in zip(RESULTANTS, ("the force per unit width along x", "the same along y", "the shear force per unit width", "the bending moment per unit width about y, which bends x", "the bending moment per unit width that bends y", "the twisting moment per unit width"), strict=True)},
    **{f"applied.{key}": words for key, words in zip(STRESSES, ("an average stress along x over the laminate's whole thickness", "the same along y", "the average shear stress over the laminate's thickness"), strict=True)},
    **{f"applied.{key}": words for key, words in zip(STRAINS, ("the laminate's strain along x, where the sentence states a strain and not a load", "the same along y", "the laminate's shear strain"), strict=True)},
    "applied.section": "net, only where the sentence takes the stress over the width left beside the hole as the laminate's stress",
    "applied.direction": "compression where the load pushes, or the direction of the load asked for where no load is stated: tension, compression, shear, tension_across or compression_across (along y)",
    "temperature.cure": "the temperature it cured at, where the stress left by the cure is asked for", "temperature.service": "the temperature it is used or tested at, beside the cure's",
    "temperature.change": "how much the temperature has changed, below zero where it cooled, where the sentence gives that and not the two temperatures",
    "check.criterion": "what the plies are checked by, only where the sentence names it: max_stress, max_strain, tsai_hill or tsai_wu",
    "check.f12_star": "Tsai-Wu's interaction term as a share, F12 over the root of F11 F22, only where the sentence gives it: 0 where its F12 is zero or left out, -0.5 where it is so",
    "check.factor": "the factor of safety the sentence asks for",
}
TYPICAL_WORDS = {"laminate.library": "the library's ply whose published values fill what the sentence leaves out of the ply, by its id in the list of typical, with no unit; with the layup as the sentence writes it"}
PLIES_TOOL_WORDS: dict[str, tuple[str, dict[str, str]]] = tool_list.step_words("plies_planner", PLIES_TOOLS, "plies")


def _held(table: dict[str, Any]) -> dict[str, Any]:
    """The laminate as it stands, each value written with its unit, and never a name it holds (R-11)."""
    system = UNIT_SYSTEMS.get(table.get("units"), UNIT_SYSTEMS["mm-MPa"])

    def written(path: str, value: Any) -> Any:
        kind = plies_kind(path) if plies_path(path) else None
        own = "delta_T" if kind == "temperature" else kind
        if kind == "force" and isinstance(value, (int, float)):
            return f"{value:g} {'lb' if table.get('units') in ('US', 'psi') else 'N'}"
        return f"{value:g} {system[own][1]}" if isinstance(own, str) and own in system and isinstance(value, (int, float)) else value

    return {name: {key: written(f"{name}.{key}", value) for key, value in row.items() if key != "name"} if isinstance(row, dict) else row for name, row in table.items()}


def plies_view(ask: str, table: dict[str, Any], refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown: the sentence; the laminate as it stands, null where none is stated yet; the paths; and the tools."""
    view: dict[str, Any] = {
        "sentence": ask, "laminate": _held(table) if table else None, "paths": [{"path": path, "is": words} for path, words in PATH_WORDS.items()],
        "tools": [{"name": name, "does": PLIES_TOOL_WORDS[name][0], "takes": dict(PLIES_TOOL_WORDS[name][1])} for name in PLIES_TOOLS]}
    if typical_values.asked(ask):
        view["paths"] += [{"path": path, "is": words} for path, words in TYPICAL_WORDS.items()]
        view["typical"] = typical_values.shown()
    if refused is not None:
        view["refused"] = {"plan": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def plies_schema() -> dict[str, Any]:
    text = {"type": "string"}
    entry = {"type": "object", "properties": {"path": text, "value": text, "unit": text}, "required": ["path", "value", "unit"], "additionalProperties": False}
    return _schema(list(PLIES_TOOLS), {"stated": {"type": "array", "items": entry}, "whole": _nullable({"type": "boolean"}), "question": _nullable(text),
                                       "asks": _nullable({"type": "string", "enum": list(PLIES_ASKS)})})


# ---- a layup, held to the sentence whichever way it is printed

_ONE_WAY = re.compile(r"\b(?:unidirectional|uni-directional|UD|all\s+(?:the\s+|its\s+)?(?:plies|fib(?:re|er)s?|layers)|aligned|along\s+(?:the\s+)?(?:load|fib(?:re|er)s?|pull|x)|(?:single|one|a)\s+(?:ply|lamina|layer)|lamina)\b", re.I)


def _same_mark(text: str) -> str:
    for old, new in (("−", "-"), ("–", "-"), ("°", ""), ("º", ""), ("{", ""), ("}", ""), ("^", "_"), ("ₛ", "s"), ("ₜ", "T"), ("+/-", "±"), ("+-", "±")):
        text = text.replace(old, new)
    return re.sub(r"[₀-₉]+", lambda m: "_" + "".join(str(ord(c) - ord("₀")) for c in m.group()), text)


_AFTER = re.compile(r"\s*_?\s*\d*\s*_?\s*(?:[sST](?![a-zA-Z]))?(?:_?\d+)?")
_MIRROR_SAID = re.compile(r"\s*,?\s*\(?\s*symmetric", re.I)


def _codes(text: str) -> list[list[float]]:
    """The plies of every laminate code the sentence writes, each whole: a bracket with the groups inside it, its count and its s, or the word after it."""
    out = []
    for start in (found.start() for found in re.finditer(r"[\[(]", text)):
        depth, end = 0, None
        for k in range(start, len(text)):
            depth += (text[k] in "[(") - (text[k] in ")]")
            if depth == 0:
                end = k + 1
                break
        if end is None:
            continue
        tail = _AFTER.match(text, end)
        try:
            code = expanded(re.sub(r"\s+(?=[_sST\d])", "", text[start:tail.end()]) if tail and tail.group().strip() else text[start:end])
        except NotACode:
            continue
        plies = list(code.plies)
        out.append(plies + plies[::-1] if not code.mirrored and _MIRROR_SAID.match(text, tail.end() if tail else end) else plies)
    return out


def _layup(written: str, sentence: str) -> tuple[str | None, str | None]:
    """A layup in the engine's form, or why it is not the sentence's. Groups, signs, counts and subscripts are read by its structure (`layup_code`)."""
    path, text = "laminate.layup", _same_mark(sentence)
    try:
        angles = [float(angle) for angle in expanded(written).plies]
    except NotACode as why:
        return None, f"{path} {written!r} is not a layup that can be read: {why}"
    if angles not in _codes(text) and (reason := layup_written(written, sentence, path)):
        one = angles[0] if len(set(angles)) == 1 else None
        counted = len(angles) == 1 or re.search(rf"(?<![\d.]){len(angles)}(?![\d.]*\d)\s*-?\s*(?:pl(?:y|ies)|layers?)\b", sentence, re.I)
        if one is None or not counted or not (_ONE_WAY.search(sentence) if one == 0 else re.search(rf"(?<![\d.]){abs(one):g}(?![\d.]*\d)", sentence)):
            return None, reason
    return written if layup_angles(written) == angles else f"[{'/'.join(f'{angle:g}' for angle in angles)}]", None


# ---- a value

_CRITERION = {"max_stress": re.compile(r"\bmax(?:imum)?[\s_-]*(?:\w+[\s-]+)?stress\b", re.I), "max_strain": re.compile(r"\bmax(?:imum)?[\s_-]*(?:\w+[\s-]+)?strain\b", re.I),
              "tsai_hill": re.compile(r"\btsai[\s_–-]*hill\b", re.I), "tsai_wu": re.compile(r"\btsai[\s_–-]*wu\b", re.I)}
_NO_F12 = re.compile(r"\bF_?\{?12\}?\*?(?:[^.;\d]|\.\d){0,60}?(?:zero|\b0(?:\.0+)?\b|neglect\w*|ignor\w*|omit\w*|drop\w*)|(?:zero|neglect\w*|ignor\w*|omit\w*|drop\w*|without|no)\b[^.;]{0,40}?(?:\bF_?\{?12\b|\binteraction|\bcoupling\s+term)|\binteraction\b[^.;]{0,40}?(?:zero|\b0\b|neglect\w*|ignor\w*)", re.I)
_NET = re.compile(r"\bnet\b|\b(?:left|remaining|beside|reduced)\b", re.I)
_STRAIN_UNITS = {"%": "%", "percent": "%", "microstrain": "microstrain", "microstrains": "microstrain", "ustrain": "microstrain", "µε": "microstrain", "με": "microstrain", "µstrain": "microstrain", "μstrain": "microstrain", "ue": "microstrain",
                 "strain": None, "in/in": None, "mm/mm": None, "m/m": None, "rad": None}
_MOMENTS = {"n*m/m": "N*m/m", "n*mm/mm": "N*mm/mm", "n": "N*mm/mm", "kn*m/m": "kN*m/m", "n*m/mm": "kN*m/m", "kn*mm/mm": "kN*m/m", "kn": "kN*m/m", "lb*in/in": "lb*in/in", "in*lb/in": "lb*in/in", "lb": "lb*in/in", "kip*in/in": "kip*in/in", "in*kip/in": "kip*in/in"}


def _moment_unit(unit: str | None) -> str | None:
    if unit is None:
        return None
    said = re.sub(r"\s*(?:per|/)\s*", "/", unit.strip().lower())
    said = re.sub(r"[·⋅×.\s-]+", "*", said.replace("lbf", "lb").replace("lbs", "lb").replace("inch", "in").replace("newton", "n")).strip("*")
    return _MOMENTS.get(said, unit)


def _word(path: str, written: str, unit: str | None, kind: object, sentence: str) -> tuple[dict[str, Any] | None, str | None]:
    """A value that is a word: one on offer, a name, a layup or a criterion; None with no reason for a name that is not the sentence's."""
    if unit is not None:
        return None, f"{path} is stated in words, and takes no unit"
    if kind == "layup":
        layup, reason = _layup(written, sentence)
        return (None, reason) if reason else ({"path": path, "value": layup, "unit": None}, None)
    if isinstance(kind, tuple):
        named = re.sub(r"[\s-]+", "_", written.lower()) if path == "check.criterion" else written
        if named not in kind:
            return None, f"{path} is one of {', '.join(kind)}, not {written!r}"
        if path == "check.criterion" and not _CRITERION[named].search(sentence):
            return None, f"the sentence does not name {named}: a criterion is stated only where it is named"
        if path == "applied.direction" and named.startswith("compression") and not _PUSHED.search(sentence):
            return None, "the sentence does not say that the laminate is pushed: applied.direction is not compression"
        if path == "applied.section" and named == "net" and not _NET.search(sentence):
            return None, "the sentence does not take the stress beside the hole as the laminate's: applied.section is not stated"
        return {"path": path, "value": named, "unit": None}, None
    return ({"path": path, "value": _name_only(written)[:80], "unit": None} if name_written(written, sentence) else None), None


def _entry(path: str, written: str, unit: str | None, sentence: str, pushed: bool) -> tuple[dict[str, Any] | None, str | None]:
    """One value in the engine's form, the sentence's with its unit as written, or why it is not; neither where it is left out."""
    kind = plies_kind(path)
    if kind in (None, "layup") or isinstance(kind, tuple):
        return _word(path, written, unit, kind, sentence)
    size = path.startswith("laminate.") and path.rpartition(".")[2] in ("F1t", "F1c", "F2t", "F2c", "F6", "eps1t", "eps1c", "eps2t", "eps2c", "gamma12")  # printed with a minus in some tables
    if is_working(written):
        entry, reason = worked_entry(path, written, unit, "force" if kind == "M" else "delta_T" if kind == "temperature" else kind, sentence)
        if entry and kind == "strain" and entry["unit"] == "%":
            entry |= {"value": entry["value"] / 100, "unit": None}
        if entry and kind == "M":
            entry["unit"] = _moment_unit(entry["unit"])
        if entry and kind in ("delta_T", "temperature"):
            reason = "a temperature is copied as the sentence gives it: the cure's and the one in use are temperature.cure and temperature.service"
        if entry and size:
            entry["value"] = abs(entry["value"])
        return (None, reason) if reason else (entry, None)
    if re.fullmatch(r"[-+]?0(?:\.0*)?", written):
        if path == "check.f12_star" and _NO_F12.search(sentence) or path.startswith("applied.") and _NO_LOAD.search(sentence):
            return {"path": path, "value": 0.0, "unit": None if path == "check.f12_star" or kind != "force" else "N"}, None  # the nought is the words': "F12 set to zero"
    number, reason = _number(written, sentence, path, directed=size or pushed)
    if reason:
        return None, reason
    value = abs(float(number)) if size else float(number)
    if kind == "strain":
        plain = None if unit is None else re.sub(r"[\s.]", "", unit).lower()
        if plain is not None and plain not in _STRAIN_UNITS:
            return None, f"{path} is a strain, with no unit, in % or in microstrain, not in {unit}"
        named = None if plain is None else _STRAIN_UNITS[plain]
        if named is None and (reason := _percent_left(abs(value), None, sentence)):
            return None, f"{path}: {reason}"
        if named is None and abs(value) >= 1:
            return None, f"{path} is a strain, and {value:g} is none: give the unit the sentence writes with it, % or microstrain"
        return {"path": path, "value": value, "unit": named}, None
    if kind == "ratio":
        return (None, f"{path} is a ratio, and takes no unit") if unit is not None else ({"path": path, "value": value, "unit": None}, None)
    if kind in ("alpha", "delta_T", "temperature"):
        named, reason = _degree_unit(value, unit, kind, sentence)
        return (None, f"{path}: {reason}") if reason else ({"path": path, "value": value, "unit": named}, None)
    if kind == "M":
        named = _moment_unit(unit)
        return {"path": path, "value": value, "unit": named}, None
    converted, reason = _unit(unit, sentence)
    converted = converted if reason else _spelled(converted, str(kind))
    reason = reason or _no_unit(number, converted, sentence)
    return (None, f"{path}: {reason}") if reason else ({"path": path, "value": value, "unit": converted}, None)


def _stated(entries: Any, sentence: str) -> tuple[list[dict[str, Any]], list[str]]:
    """A description's or a comparison's entries in the engine's form, or why not."""
    if not isinstance(entries, list) or not entries:
        return [], ["a description states at least one value"]
    pushed = any(isinstance(entry, dict) and entry.get("path") == "applied.direction" and str(entry.get("value")).startswith("compression") for entry in entries)
    out, reasons = [], []
    for n, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            reasons.append(f"its value {n} is not a path and a value")
            continue
        path, (written, unit) = entry.get("path"), plain_value(str(entry.get("value") or "").strip(), str(entry.get("unit") or "").strip() or None)
        if plies_path(path) is None or path.endswith((".library", ".dataset")):
            reasons.append(f"{path!r} is not a path a description states")
            continue
        found, reason = _entry(path, written, unit, sentence, pushed and path.startswith("applied."))
        if reason:
            reasons.append(reason)
        elif found:
            out.append(found)
    return out, reasons


def _typical(entries: Any, sentence: str) -> tuple[Any, list[dict[str, Any]], list[str], list[str]]:
    """The entries with the one that names a library ply taken out, the published values it stands for (ADR-0240), what the step says of them, and why
    it is not taken. What the sentence states of the ply stays the sentence's."""
    named = [entry for entry in entries if isinstance(entry, dict) and entry.get("path") == "laminate.library"] if isinstance(entries, list) else []
    if not named:
        return entries, [], [], []
    rest = [entry for entry in entries if entry not in named]
    stated = {str(entry.get("path")) for entry in rest if isinstance(entry, dict)}
    if "laminate.thickness" in stated:
        stated.add("laminate.ply_thickness")
    record, reason = typical_values.record(str(named[0].get("value") or "").strip(), typical_values.PLY, sentence)
    if reason:
        return rest, [], [], [reason]
    values = typical_values.filled(record, typical_values.PLY, "laminate", stated)
    used = ["tply" if key == "ply_thickness" else key for key in (value["path"].rpartition(".")[2] for value in values) if key != "name"]
    note = typical_values.words(record, typical_values.PLY, sentence, used) if used else None
    return rest, values, [note] if note else [], []


def _bare(entries: list[dict[str, Any]]) -> list[str]:
    """The lengths, stresses and loads that have no unit: with none in the sentence they cannot be read."""
    return [entry["path"] for entry in entries if entry["unit"] is None and entry["value"] and plies_kind(entry["path"]) in ("length", "stress", "modulus", "N", "M", "force")]


_PLY_NAMED = re.compile(r"(±|\+\s*/?\s*-|[-+−–])?\s*(\d+(?:\.\d+)?)\s*(?:°|º|-?\s*deg(?:rees?)?\b|-?\s*pl(?:y|ies)\b|-?\s*layers?\b|-?\s*lamina)", re.I)


def plies_named(words: str, angles: list[float] | None) -> list[float]:
    """The plies a question names by their angle, of those the laminate has: "the stress in a +30 ply"."""
    found: list[float] = []
    for match in _PLY_NAMED.finditer(re.sub(r"[\[(][^\])]*[\])]", " ", words)):
        sign, size = match[1] or "", float(match[2])
        both = sign and sign not in ("-", "+", "−", "–")
        found += [size, -size] if both else [-size if sign in ("-", "−", "–") else size]
    if re.search(r"\b(?:0|zero)[\s-]*(?:°|deg\w*)?\s*(?:and|,|/)", words, re.I) and found:
        found.append(0.0)
    held = {angle + 0.0 for angle in angles or ()}
    return [angle + 0.0 for angle in dict.fromkeys(found) if angle + 0.0 in held]


_COMPARED = {"laminate.layup": "the layup", "laminate.ply_thickness": "the ply's thickness", "laminate.thickness": "the thickness", "strip.width": "the width", "strip.hole": "the hole", "applied.force": "the force"}


def _value_said(entry: dict[str, Any]) -> str:
    value = entry["value"]
    return str(value).replace("_", " ") if isinstance(value, str) else f"{value:g}{f' {entry["unit"]}' if entry['unit'] else ''}"


def _is_pushed(table: dict[str, Any]) -> bool:
    held = table.get("applied") or {}
    return str(held.get("direction", "")).startswith("compression") or any(isinstance(value, (int, float)) and value < 0 for value in held.values())


PUSHED = "the sentence says the load pushes the laminate: applied.direction is compression, stated in a description"
# a push said of the load, and not a strength in compression that the sentence lists
_IS_PUSHED = re.compile(r"\b(?:in|under|by)\s+(?:uniaxial\s+|axial\s+|pure\s+)?compression\b|\bcompressive\s+(?:load|force|stress)\b|\b(?:is|are|being|when|if)\s+(?:compressed|pushed|squeezed)\b", re.I)
_STRENGTH_LIST = re.compile(r"\b(?:strengths?|tensile|tension|Xc|Yc|F_?[12]c|fail\w*\s+strains?|ultimate)\b[^.;\n]*", re.I)


def pushed(sentence: str) -> bool:
    return bool(_IS_PUSHED.search(_STRENGTH_LIST.sub(" ", sentence)))


def check_plies_plan(raw: dict[str, Any], sentence: str, table: dict[str, Any]) -> Checked:
    """A plan judged against the sentence and the laminate it was worked out on: only the tools on offer; every quote words of the sentence; one
    description at most, first, every value in it the sentence's; then the answers and the comparisons; at most `MAX_STEPS` steps. Then the
    description made by the engine, which refuses it in its words. Values it leaves out do not refuse it (`worked`)."""
    out, steps = _opened(raw, sentence, shown=shown_numbers(plies_view(sentence, table)))
    if steps is None:
        if out.question and not settling() and asks_a_value(out.question, sentence):
            out.question, out.reasons = None, [VALUES_FIRST]
        return out
    kept: list[dict[str, Any]] = []
    seen: set[str] = set()
    stands = table
    for index, step in enumerate(steps, start=1):
        def refuse(*reasons: str, index: int = index) -> None:
            out.reasons.extend(f"step {index}: {reason}" for reason in reasons)

        if not isinstance(step, dict):
            refuse("it is not a step")
            continue
        tool, args = step.get("tool"), step.get("args") if isinstance(step.get("args"), dict) else {}
        if tool not in PLIES_TOOLS:
            refuse(f"{tool!r} is not a tool on offer here; the tools are {', '.join(PLIES_TOOLS)}")
            continue
        first = not seen
        seen.add(tool)
        if quote_reason := _quote_reason(step.get("quote"), sentence):
            refuse(quote_reason)
            continue
        quote = step["quote"].strip()
        if tool == "answer":
            reason = "only a description states values; an answer's are an empty list" if args.get("stated") else _question_reason(args.get("question"), sentence)
            if not reason and args.get("asks") not in PLIES_ASKS:
                reason = f"an answer says what its question asks for: asks is one of {', '.join(PLIES_ASKS)}"
            if reason and not left_out(quote):
                refuse(reason)
            elif not reason:
                layup = (stands.get("laminate") or {}).get("layup") if stands else None
                angles = plies_named(f"{args['question']} {quote}", layup_angles(layup) if isinstance(layup, str) else layup)
                kept.append(_step(0, "Report", tool, f"{answer_line(args['question'].strip())} (read as: {ASKS_WORDS[args['asks']]})", quote=quote, question=args["question"].strip(),
                                  change={"asks": args["asks"], **({"angles": angles} if angles else {})}))
            continue
        if tool == "compare":
            entries, reasons = _stated(args.get("stated"), sentence)
            if not reasons and (len(entries) < 2 or len({entry["path"] for entry in entries}) > 1):
                reasons = ["a comparison has two values or more, all under the one path that is varied"]
            if reason := _question_reason(args.get("question"), sentence):
                reasons = [reason, *reasons]
            if reasons:
                if not left_out(quote):
                    refuse(*reasons)
                continue
            path = entries[0]["path"]
            asks = args.get("asks") if args.get("asks") in PLIES_ASKS else "whole"
            kept.append(_step(0, "Solver", tool, f"Compare {_COMPARED.get(path, path.rpartition('.')[2])}: {', '.join(map(_value_said, entries))}{workings_said(entries)}", quote=quote, question=args["question"].strip(),
                              change={"action": "compare", "path": path, "asks": asks, "values": [{"value": entry["value"], "unit": entry["unit"]} for entry in entries]}))
            continue
        if args.get("question"):
            refuse("a description asks no question: an answer step asks it, after the description")
            continue
        if not first:
            refuse("the laminate is described once, in one step, before any answer or comparison")
            continue
        whole = args.get("whole") is True or not table
        written, typical, notes, reasons = _typical(args.get("stated"), sentence)
        entries, wrong = _stated(written, sentence) if written or not typical else ([], [])
        if reasons or wrong:
            refuse(*reasons, *wrong)
            continue
        loads = [entry for entry in _bare(entries) if entry.startswith("applied.")]
        if not whole and loads:
            refuse("the sentence gives the load no unit")
            out.asking = "Which unit is the load in, for example kN on the width or N/mm?"
            continue
        entries = [*_with_units(entries, table, whole), *typical]
        bare = _bare(entries) if whole else []
        if whole and not any(entry["path"] == "units" for entry in entries):
            if bare:
                refuse(f"the sentence writes no units, so {', '.join(bare)} cannot be read: ask which units its values are in")
                out.asking = "Which units are these values in?"
                continue
            entries = [{"path": "units", "value": "mm-MPa", "unit": None}, *entries]  # nothing stated has a unit yet: a layup alone
        try:
            stands = describe_plies(table or None, entries, whole)
            if pushed(sentence) and not _is_pushed(stands) and (stands.get("applied") or not (stands.get("laminate") or {}).get("F1c")):
                refuse(PUSHED)
                continue
            if not plies_left(stands):
                plies_report(stands)
        except MissingValues as exc:
            refuse(str(exc))
            out.asking = typical_values.none_held(asks_for(exc.missing), exc.missing, sentence)
            continue
        except REFUSALS as exc:
            refuse(str(exc))
            continue
        said = _plain("; ".join(plies_words(stands, [entry for entry in entries if entry not in typical])))
        kept.append(_step(0, "Setup", tool, f"{'State the laminate' if not table else 'State the laminate anew' if whole else 'Change the laminate'}: {said}{workings_said(entries)}{''.join(f'. {note}' for note in notes)}",
                          quote=quote, change={"action": "describe", "stated": entries, "whole": whole}))
    questions = [step["question"] for step in kept if step.get("question")]
    several = any(step["tool"] == "compare" for step in kept) or len(questions) > 1
    left = None if out.reasons else asked_unplanned(sentence, quotes_of(steps), out.unread, parts=True,
                                                    given=lambda start, stop: asked_in(sentence[start:stop], questions) or only_set_out(sentence[start:stop], several))
    if left:
        out.reasons.append(left)
    if len(kept) > MAX_STEPS:
        out.reasons.append(f"the plan has {len(kept)} steps; a plan has at most {MAX_STEPS}")
    if not table and kept and "describe" not in seen:
        out.reasons.append("no laminate is stated yet, so there is no result to answer from: describe the one the sentence states")
        out.asking = asks_for(["the layup", "its ply's moduli and Poisson's ratio"])
    if not kept and not out.reasons:
        out.reasons.append("no step of the plan stands")
    if not out.reasons:
        out.steps = [step | {"n": n} for n, step in enumerate(kept, start=1)]
        _say_unused(out, sentence, table, stands)
    return out


def _say_unused(out: Checked, sentence: str, table: dict[str, Any], stands: dict[str, Any]) -> None:
    """What the message gives and no step uses, said by the server whatever the plan said of it, a factor of safety left out first of all (ADR-0236 amendment 7)."""
    told = next((step["change"] for step in out.steps if step["tool"] == "describe"), {"stated": [], "whole": False})
    stated = next((entry["value"] for entry in told["stated"] if entry["path"] == "check.factor"), None)
    if unkept := factor_left(sentence, stated, None if told["whole"] else (table.get("check") or {}).get("factor"), told["stated"]):
        out.unread = [part for part in out.unread if not speaks_of_factor(part["quote"])] + [{"quote": quote, "reason": NO_FACTOR} for quote in unkept]
    out.unread += [{"quote": quote, "reason": NOT_USED} for quote in unused(sentence, out.steps, [_held(table), _held(stands)], [part["quote"] for part in out.unread])]


def plies_digest(table: dict[str, Any]) -> str:
    """The SHA-256 of the laminate's table as the page holds it, the plan's `base`: as a repair's."""
    return repair_digest(table)


def make_plies_plan(assistant: Any, sentence: str, table: dict[str, Any], calls: list) -> Planned:
    sentence = decimal_points(sentence)
    return plan_with(assistant, calls, view=lambda refused: plies_view(sentence, table, refused), schema=plies_schema(),
                     check=lambda raw: check_plies_plan(raw, sentence, table), system=SPECIALIST.instructions)


def _unlikely(table: dict[str, Any]) -> list[str]:
    """What an engineer would ask again of the ply's own values, said beside the answer: a unit that may have slipped, axes the wrong way round (ADR-0210)."""
    laminate = Laminate(table)
    row = table.get("laminate") or {}
    return [] if "library" in row else unlikely(laminate.lamina, list(row), None if "thickness" in laminate.unstated else laminate.ply_m)


def worked(table: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """A plan carried out: the table its description leaves, its answer (`plies_report`), or what the questions asked still need with the one question that
    asks for it, and each comparison by its step. Where only values are compared the comparisons are the whole answer: `report` is null with nothing missing.
    Raises the engine's refusal of a table it cannot work."""
    described = next((step for step in steps if step["tool"] == "describe"), None)
    if described:
        table = describe_plies(table or None, described["change"]["stated"], described["change"]["whole"])
    comparing = [step for step in steps if step["tool"] == "compare"]
    asks = [step["change"]["asks"] for step in steps if step["tool"] == "answer"]
    missing = plies_left(table, asks or ["whole"]) if asks or not comparing else []
    for step in comparing:
        change = step["change"]
        try:
            missing += plies_left(describe_plies(table, [{"path": change["path"], **change["values"][0]}]), [change.get("asks") or "whole"])
        except ValueError:
            pass  # the comparison says why
    if missing:
        missing = list(dict.fromkeys(missing))
        return {"table": table, "report": None, "missing": missing, "question": asks_for(missing), "compared": {}}
    compared: dict[int, dict[str, Any]] = {}
    for step in comparing:
        change = step["change"]
        unit = change["values"][0]["unit"]
        try:
            if any(value["unit"] != unit for value in change["values"]):
                raise ValueError("The values compared are in different units; give them in one")
            compared[step["n"]] = compare_plies(table, change["path"], [value["value"] for value in change["values"]], unit) | {"asks": change.get("asks") or "whole"}
        except ValueError as exc:
            compared[step["n"]] = {"path": change["path"], "refused": str(exc)}
    return {"table": table, "report": plies_report(table) | {"warnings": _unlikely(table)} if asks or not comparing else None, "missing": [], "question": None, "compared": compared}
