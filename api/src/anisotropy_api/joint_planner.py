"""The workspace's planner for a bonded joint (ADR-0184 amendment 2): an engineer's sentence on the joint's page read by one call to the
model into a plan of the joint's own tools, the same checks before a plan is kept and the same one approval as a repair's (ADR-0144). A
joint is not a kept project: the page holds its table and sends it with the sentence, and the plan's `base` is its digest.

- The tools: `describe` (the joint, or any part of it, stated in values: each value under its path, with the unit written beside it,
  converted and multiplied out by the engine's `describe_joint`, never by the model) and `answer` (a question of the joint's result,
  which the page answers from the engine's answer and reports, `JOINT_REPORTED`).
- `joint_view`: what the model is shown, never a name the joint holds (R-11). `joint_schema`: its answer in a fixed schema.
  `check_joint_plan`: the checks a plan passes before it is kept. `make_joint_plan`: one call and one more try (`planner.plan_with`).
- `described`: a plan's description made by the engine, for its approval.

Nothing here computes a result (ADR-0001): every number in a step is one the sentence writes, with its unit as written.
"""

from __future__ import annotations

from typing import Any

from anisotropy_engine.joint import ADHEREND_KEYS, ADHESIVE_KEYS, MAX_ADHESIVES, STEP_KEYS, describe_joint, described_words, stated_path
from anisotropy_engine.units import UNIT_SYSTEMS

from .assistant import JOINT_PLAN_SYSTEM
from .planner import MAX_STEPS, Checked, Planned, _nullable, _question_reason, _quote_reason, answer_line, plan_with, shown_numbers
from .planner_kinds import REFUSALS, _count, _no_unit, _number, _opened, _schema, _step, _unit, repair_digest
from .proposals import _squash

JOINT_TOOLS = ("describe", "answer")
JOINT_ARGS = ("stated", "whole", "question")
JOINT_REPORTED = ("answer",)  # the server makes the description at the approval; the page answers each question

# What each path is, in the model's words: `<n>` is a step or an adhesive by its number from 1, or `all` for every one.
PATH_WORDS = {
    "units": "the unit system the joint is stated in from now on: " + ", ".join(
        f"{name} ({', '.join(dict.fromkeys(system[kind][1] for kind in ('length', 'modulus', 'stress', 'N')))})" for name, system in UNIT_SYSTEMS.items()),
    "adherends.load_in.modulus": "the modulus along the load of the adherend the load comes in through, which carries the whole load at "
                                 "the joint's start and runs to its far end: a metal's Young's modulus, a laminate's in-plane modulus as a whole",
    "adherends.load_out.modulus": "the modulus along the load of the adherend the load leaves through, whose tip is at the joint's start "
                                  "and which carries the whole load at its far end",
    "adherends.load_in.name": "the load-in adherend's name, words of the sentence", "adherends.load_out.name": "the load-out adherend's name",
    "adherends.load_in.ply_thickness": "one ply's thickness of the load-in adherend, for its thicknesses counted in plies",
    "adherends.load_out.ply_thickness": "one ply's thickness of the load-out adherend, for its thicknesses counted in plies",
    "steps.count": "the number of steps",
    "steps.<n>.length": "a step's length along the joint; the steps are numbered from the joint's start",
    "steps.<n>.load_in_thickness": "the load-in adherend's thickness in that step",
    "steps.<n>.load_out_thickness": "the load-out adherend's thickness in that step",
    "steps.<n>.load_in_plies": "the load-in adherend's thickness in that step as a number of its plies",
    "steps.<n>.load_out_plies": "the load-out adherend's thickness in that step as a number of its plies",
    "steps.<n>.load_in_modulus": "the load-in adherend's own modulus in that step, only where the sentence gives one for it",
    "steps.<n>.load_out_modulus": "the load-out adherend's own modulus in that step, only where the sentence gives one for it",
    "adhesives.count": f"the number of adhesives the joint is worked for, one at a time, at most {MAX_ADHESIVES}",
    "adhesives.<n>.shear_modulus": "an adhesive's shear modulus", "adhesives.<n>.thickness": "the bondline's thickness",
    "adhesives.<n>.shear_strength": "the adhesive's shear strength or allowable shear stress, where its elastic limit is reached",
    "adhesives.<n>.name": "the adhesive's name, words of the sentence",
    "applied.load": "the load per unit width, tension positive",
    "stations.divisions": "how many equal parts each step is divided into for the shear stress reported along it: only when the sentence "
                          "asks for each step in that many parts",
}

JOINT_TOOL_WORDS: dict[str, tuple[str, dict[str, str]]] = {
    "describe": ("State the joint, or any part of it, in values as the sentence writes them: its units, each adherend's modulus and name, "
                 "the steps (how many, each one's length, and each adherend's thickness there, as a thickness or as a number of plies with "
                 "the adherend's ply thickness), the adhesives (each one's shear modulus, thickness, shear strength and name), the load per "
                 "unit width and the stations. A value the sentence leaves out is kept as the joint holds it, unless the sentence states a "
                 "joint of its own.",
                 {"stated": "one entry for each value: its path on offer, with the step's or the adhesive's number from 1 or all in place "
                            "of <n>; the value as the sentence writes it (a number, a count in digits or a word, words for a name, a unit "
                            "system by its name on offer); and the unit written beside a number, or an empty string",
                  "whole": "true when the sentence states a joint of its own, so that nothing of the joint as it stands is kept; false "
                           "for a change to the joint as it stands"}),
    "answer": ("Answer a question about the joint's result, after the description: the adhesive's shear stress along the joint and its "
               "largest, the shear stress and each adherend's force at one place (a step's start, middle or end, or a distance from the "
               "joint's start with its unit), each adherend's force at every step's end, the load each step passes, and each adhesive's "
               "elastic limit load.",
               {"question": "the engineer's question about the result, in one short sentence; a question at a place names that one place"}),
}


def joint_digest(joint: dict[str, Any]) -> str:
    """The SHA-256 of the joint's table as the page holds it, the plan's `base`: as a repair's (`repair_digest`)."""
    return repair_digest(joint)


def _held(joint: dict[str, Any]) -> dict[str, Any]:
    """The joint as it stands, each value written with its unit ("0.25 mm", so a question back may name it as it was shown, ADR-0139
    amendment 1), and whether each adherend and adhesive is named, never the name (R-11)."""
    system = UNIT_SYSTEMS.get(joint.get("units"), UNIT_SYSTEMS["mm-MPa"])

    def written(row: dict[str, Any], kinds: dict[str, str | None]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, value in row.items():
            if key == "name":
                continue
            kind = kinds.get(key)
            out[key] = f"{value:g} {system[kind][1]}" if kind and isinstance(value, (int, float)) and not isinstance(value, bool) else value
        return out | ({"named": "name" in row} if "name" in kinds else {})

    adherends = joint.get("adherends") if isinstance(joint.get("adherends"), dict) else {}
    rows = lambda table: [row for row in joint.get(table) or [] if isinstance(row, dict)]  # noqa: E731
    load = (joint.get("applied") or {}).get("load")
    return {"units": joint.get("units"),
            "adherends": {side: written(row, ADHEREND_KEYS) for side, row in adherends.items() if isinstance(row, dict)},
            "steps": [written(row, STEP_KEYS) for row in rows("steps")], "adhesives": [written(row, ADHESIVE_KEYS) for row in rows("adhesives")],
            "load": None if not isinstance(load, (int, float)) else f"{load:g} {system['N'][1]}",
            "divisions": (joint.get("stations") or {}).get("divisions", 1)}


def joint_view(ask: str, joint: dict[str, Any], refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown: the sentence; the joint as it stands; the paths a description states; and the tools."""
    view: dict[str, Any] = {
        "sentence": ask, "joint": _held(joint), "paths": [{"path": path, "is": words} for path, words in PATH_WORDS.items()],
        "tools": [{"name": name, "does": JOINT_TOOL_WORDS[name][0], "takes": dict(JOINT_TOOL_WORDS[name][1])} for name in JOINT_TOOLS]}
    if refused is not None:
        view["refused"] = {"plan": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def joint_schema() -> dict[str, Any]:
    text = {"type": "string"}
    entry = {"type": "object", "properties": {"path": text, "value": text, "unit": text}, "required": ["path", "value", "unit"],
             "additionalProperties": False}
    return _schema(list(JOINT_TOOLS), {"stated": {"type": "array", "items": entry}, "whole": _nullable({"type": "boolean"}),
                                       "question": _nullable(text)})


def _kind(found: tuple[str, Any, str]) -> str | None:
    """What a path's value is: "units", "count", a quantity converted as, or None for words."""
    table, _, key = found
    if table == "units":
        return "units"
    if key in ("count", "load_in_plies", "load_out_plies") or table == "stations":
        return "count"
    if table == "applied":
        return "N"
    if key == "ply_thickness":
        return "length"
    return {"adherends": ADHEREND_KEYS, "steps": STEP_KEYS, "adhesives": ADHESIVE_KEYS}[table][key]


def _stated(entries: Any, sentence: str) -> tuple[list[dict[str, Any]], list[str]]:
    """A description's entries in the engine's form (`describe_joint`'s): every path on offer, every number and count the sentence's
    with its unit as written, every name words of the sentence, a unit system one on offer; or why not."""
    if not isinstance(entries, list) or not entries:
        return [], ["a description states at least one value"]
    out, reasons = [], []
    for n, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            reasons.append(f"its value {n} is not a path and a value")
            continue
        path, written, unit = entry.get("path"), str(entry.get("value") or "").strip(), str(entry.get("unit") or "").strip() or None
        found = stated_path(path)
        if found is None:
            reasons.append(f"{path!r} is not a path a description states")
            continue
        kind = _kind(found)
        if kind in ("units", None):
            if unit is not None:
                reasons.append(f"{path} is stated in words, and takes no unit")
            elif kind == "units" and written not in UNIT_SYSTEMS:
                reasons.append(f"units is one of {', '.join(UNIT_SYSTEMS)}, not {written!r}")
            elif kind is None and (not written or _squash(written) not in _squash(sentence)):
                reasons.append(f"{path} {written!r} is not words the sentence writes")
            else:
                out.append({"path": path, "value": written, "unit": None})
            continue
        if kind == "count":
            count, reason = _count(written, sentence, path)
            if reason or unit is not None:
                reasons.append(reason or f"{path} is a count, and takes no unit")
            else:
                out.append({"path": path, "value": count, "unit": None})
            continue
        value, reason = _number(written, sentence, path)
        if reason:
            reasons.append(reason)
            continue
        converted, unit_reason = _unit(unit, sentence)
        missing = None if unit_reason else _no_unit(value, converted, sentence)
        if unit_reason or missing:
            reasons.append(unit_reason or missing)
            continue
        out.append({"path": path, "value": float(value), "unit": converted})
    return out, reasons


def _named_without_value(entries: list[dict[str, Any]], whole: bool) -> list[str]:
    """A change that names an adherend or an adhesive and states not what it is made of: the name would stand beside the values of the
    one before. A joint stated whole keeps nothing, and the engine names what it lacks."""
    if whole:
        return []
    paths = {entry["path"] for entry in entries}
    reasons = []
    for path in sorted(paths):
        table, index, key = stated_path(path)
        if key != "name":
            continue
        needed = f"{table}.{index}.{'modulus' if table == 'adherends' else 'shear_modulus'}"
        if needed not in paths:
            what = f"the {index.replace('_', '-')} adherend" if table == "adherends" else f"adhesive {index}"
            reasons.append(f"{what} is named, and its {'modulus' if table == 'adherends' else 'shear modulus'} is not stated: a new one states "
                           "what it is made of, or the plan asks for it")
    return reasons


def check_joint_plan(raw: dict[str, Any], sentence: str, joint: dict[str, Any]) -> Checked:
    """A joint's plan judged against the sentence and the joint it was worked out on: only the tools on offer; every quote words of the
    sentence; one description at most, first, every number in it the sentence's with its unit as written, every name the sentence's
    words; then the answers; at most `MAX_STEPS` steps. Then the description made by the engine on the joint as it stands, which refuses
    it in its words when a value is missing or cannot be read."""
    out, steps = _opened(raw, sentence, shown=shown_numbers(joint_view(sentence, joint)))
    if steps is None:
        return out
    planned: list[tuple[int, str, Any, str]] = []  # (step, tool, its description or its question, its quote)
    seen: set[str] = set()  # the tools of the steps before, kept or refused: a description comes first
    for index, step in enumerate(steps, start=1):
        def refuse(reason: str, index: int = index) -> None:
            out.reasons.append(f"step {index}: {reason}")

        if not isinstance(step, dict):
            refuse("it is not a step")
            continue
        tool, args = step.get("tool"), step.get("args") if isinstance(step.get("args"), dict) else {}
        if tool not in JOINT_TOOLS:
            refuse(f"{tool!r} is not a tool on offer here; the tools are {', '.join(JOINT_TOOLS)}")
            continue
        before = set(seen)
        seen.add(tool)
        quote_reason = _quote_reason(step.get("quote"), sentence)
        if quote_reason:
            refuse(quote_reason)
            continue
        quote = step["quote"].strip()
        if tool == "answer":
            reason = "only a description states values; an answer's are an empty list" if args.get("stated") else \
                _question_reason(args.get("question"), sentence)
            if reason:
                refuse(reason)
            else:
                planned.append((index, tool, args["question"].strip(), quote))
            continue
        if args.get("question"):
            refuse("a description asks no question: an answer step asks it, after the description")
            continue
        if before:
            refuse("the joint is described once, in one step, before any answer")
            continue
        whole = args.get("whole") is True
        entries, reasons = _stated(args.get("stated"), sentence)
        if not reasons:
            reasons = _named_without_value(entries, whole)
        for reason in reasons:
            refuse(reason)
        if not reasons:
            planned.append((index, tool, {"action": "describe", "stated": entries, "whole": whole}, quote))

    if len(planned) > MAX_STEPS:
        out.reasons.append(f"the plan has {len(planned)} steps; a plan has at most {MAX_STEPS}")
    if out.reasons:
        return out

    kept = []
    for index, tool, typed, quote in planned:
        if tool == "answer":
            kept.append(_step(0, "Report", tool, answer_line(typed), quote=quote, question=typed))
            continue
        try:
            table = describe_joint(joint, typed["stated"], typed["whole"])
        except REFUSALS as exc:
            out.reasons.append(f"step {index}: {exc}")
            return out
        words = "; ".join(described_words(table, typed["stated"]))
        kept.append(_step(0, "Setup", tool, f"{'State the joint anew' if typed['whole'] else 'Describe the joint'}: {words}", quote=quote,
                          change=typed))
    for n, step in enumerate(kept, start=1):
        step["n"] = n
    out.steps = kept
    return out


def make_joint_plan(assistant: Any, sentence: str, joint: dict[str, Any], calls: list) -> Planned:
    return plan_with(assistant, calls, view=lambda refused: joint_view(sentence, joint, refused), schema=joint_schema(),
                     check=lambda raw: check_joint_plan(raw, sentence, joint), system=JOINT_PLAN_SYSTEM)


def described(joint: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """The joint a plan's description leaves, made by the engine on the joint the page holds; the joint as it was with none."""
    for step in steps:
        if step["tool"] == "describe" and step["state"] == "planned":
            joint = describe_joint(joint, step["change"]["stated"], step["change"]["whole"])
    return joint
