"""The Optimization agent's study of one named size of a part (ADR-0224 amendment 1): a stage of its own on a held part that is a design
of the library, planned in one call of the agent's own (its words under `## study` in api/specialists/optimization/specialist.md).

The model reads the stage's words into one `size_study` step: the size by the design's own name, the values as written (listed, or a
range with its step) and the rules each value must pass, each as written. Code does the rest:

- Every number is one the sentence writes (`planner_kinds._number`); a length becomes millimetres by the fixed table
  (`part_start.LENGTH_MM`), and the values of a range are counted out from its step here, never by the model.
- What the engineer lets change (the model's `may_change`, ADR-0224 amendment 1) holds: a size marked fixed, or values outside the
  range it may take, are asked back in the server's words, never studied. So are a range with no step, more values than a study takes
  (`MOST_VALUES`, the fea package's `part_size_study.MOST_SAMPLES`) and a study with no rule to pass: the product never chooses a value
  or a rule for the engineer.
- A setup that is not ready to solve is asked back in its check's words before any model is asked (`part_planner.not_ready_question`).

The plan kept is a part's plan of two steps, the check and the solve, carrying the study as the solve's `sweep` (`what: "size"`, ADR-0224)
the page sends to `POST /v1/part-solves`; with a least buckling factor stated and a static setup, the solve's `analysis` is buckling, as
a buckling step's is. Nothing in the model changes when it is approved: the study is solved on copies, and the engineer takes a value
of it, or none. Nothing here computes a result (ADR-0001).
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from . import specialists, tool_list
from .part_planner import LINES, not_ready_question
from .part_start import LENGTH_MM, UNITS_WORDS, _length, _mm, opening, size_said
from .planner import Checked, Planned, _nullable, _quote_reason, _unread, asked_back_reason, no_step_reason, decimal_points, plan_with, said_back
from .planner_kinds import _number, _step
from .proposals import UNREAD_REASONS, _plain, unit_named

AGENT = "optimization"
CALL = "study"  # the agent's own call: its words in its file under `## study`
TOOL = "size_study"
TOOL_ID = f"start.{TOOL}"
MOST_VALUES = 10  # `anisotropy_fea.part_size_study.MOST_SAMPLES`, `schemas.PART_STUDY_SAMPLES`
ARGS = ("name", "values", "from", "to", "step", "unit", "strength_ratio", "buckling_factor", "web", "web_unit")
RULE_KEYS = {"strength_ratio": "least_strength_ratio", "buckling_factor": "least_buckling_factor", "web": "least_web_mm"}
STUDY_RULE = ("The part is drawn at the sizes shown and set up to be solved. Study the one named size the sentence asks about, as one "
              "size_study step. A size whose may_change is fixed is never studied; values outside the range a size may take are "
              "never studied either: give them as the sentence writes them all the same, and the server asks the engineer.")
NO_RULE = ("What must each size pass to count: a least strength ratio, a least buckling factor, or a least web of material between "
           "holes and edges?")
UNITS = {"mm": " mm", "degrees": "°", "count": ""}


def words() -> str:
    """The agent's instructions for its call, from its file, followed by the voice and what no model's words decide."""
    return " ".join([specialists.agent(AGENT).words[CALL], specialists.rule("voice"), specialists.rule("decides")])


class StudyWords:
    """What a study's plan row keeps of the words its model was given (ADR-0185 amendment 4): the agent's own call stands where a
    planner would, with the agent's version for both."""

    def record(self) -> dict[str, Any]:
        version = specialists.agent(AGENT).version
        return {"planner": AGENT, "planner_version": version, "agents": {AGENT: version}}


WORDS = StudyWords()


def tool_words() -> str:
    return tool_list.tool(TOOL_ID).words


def _range_words(limit: Any, unit: str) -> str:
    if limit is False:
        return "fixed"
    if isinstance(limit, dict):
        return f"from {_said(limit['from'])} to {_said(limit['to'])}{UNITS.get(unit, '')}"
    return "any value"


def _said(value: Any) -> str:
    return f"{float(value):g}"


def study_part(part: dict[str, Any], may_change: dict[str, Any] | None) -> dict[str, Any]:
    """The part as the model is shown it for a study: the design's entry (`part_start.part_shown`), each size with what the engineer
    lets it take: any value (nothing marked), fixed, or a range."""
    limits = may_change or {}
    return {**part, "sizes": [{**size, "may_change": _range_words(limits.get(size["name"]), size["unit"])} for size in part["sizes"]]}


def study_view(sentence: str, part: dict[str, Any], refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown: the sentence, the part with its sizes and what each may take, the one tool and its rule. With
    `refused`, the steps it gave before and why they were refused."""
    view: dict[str, Any] = {"statement": sentence, "part": part, "tools": {TOOL: tool_words()}, "part_rule": STUDY_RULE}
    if refused is not None:
        view["refused"] = {"steps": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def study_schema() -> dict[str, Any]:
    text, nullable_text = {"type": "string"}, _nullable({"type": "string"})
    args = {"type": "object", "properties": {"name": text, "values": {"type": "array", "items": text},
                                             **{key: nullable_text for key in ARGS if key not in ("name", "values")}},
            "required": list(ARGS), "additionalProperties": False}
    step = {"type": "object", "properties": {"tool": {"type": "string", "enum": [TOOL]}, "args": args, "quote": text},
            "required": ["tool", "args", "quote"], "additionalProperties": False}
    unread = {"type": "object", "properties": {"quote": text, "reason": {"type": "string", "enum": list(UNREAD_REASONS)}},
              "required": ["quote", "reason"], "additionalProperties": False}
    return {"type": "object", "properties": {"steps": {"type": "array", "items": step}, "question": nullable_text,
                                             "unread": {"type": "array", "items": unread}},
            "required": ["steps", "question", "unread"], "additionalProperties": False}


def _unit_after_a_number(unit: str, text: str) -> bool:
    """The unit stands straight after a number in the text ("40 mm", "1.5in"): the "in" of "1 in", never the "in" of "20 to 40 mm in
    steps of 4 mm", which `part_start._unit_written` takes for a unit."""
    return re.search(rf"\d\s*-?\s*{re.escape(_plain(unit))}(?![a-z])", _plain(text)) is not None


def _value(text: Any, unit: Any, sentence: str, what: str, kind: str, quote: str) -> tuple[Decimal | None, str | None]:
    """One value of the size as written, in the size's own unit (millimetres for a length), or why it is none."""
    if kind == "mm":
        value, _, why = _length(text, unit, sentence, what, quote)
        if why is None and not _unit_after_a_number(str(unit), quote):
            why = f"the unit {unit!r} of {what} is not written after a number in its quote"
        return value, why
    value, why = _number(text, sentence, what, named=True)
    if why is None and value is not None and value <= 0:
        why = f"{what} {text!r} is not above 0"
    return value, why


def _values_of(args: dict[str, Any], sentence: str, about: dict[str, Any], quote: str) -> tuple[list[Decimal] | None, str | None, str | None]:
    """The values a step asks for: listed, or counted out of a range by its step. The values, or a reason (the model may give them
    again), or a question asked back in the server's words (what only the engineer can say)."""
    kind, role = about["unit"], size_said(about)
    unit = args.get("unit")
    listed = args.get("values") if isinstance(args.get("values"), list) else []
    ranged = [args.get(key) for key in ("from", "to", "step")]
    if listed and any(isinstance(v, str) and v.strip() for v in ranged):
        return None, "the step gives values and a range: one or the other", None
    if listed:
        found: list[Decimal] = []
        for text in listed:
            value, why = _value(text, unit, sentence, f"a value of {role}", kind, quote)
            if why:
                return None, why, None
            found.append(value)
        return found, None, None
    start, end, by = ranged
    low, why = _value(start, unit, sentence, f"the start of the range of {role}", kind, quote)
    if why:
        return None, why, None
    high, why = _value(end, unit, sentence, f"the end of the range of {role}", kind, quote)
    if why:
        return None, why, None
    if high <= low:
        return None, f"the range of {role} runs from {_said(low)} to {_said(high)}: its end is not above its start", None
    if by is None or not str(by).strip():
        return None, None, (f"From {_said(low)} to {_said(high)}{UNITS[kind]}: which step should the study take, or which values of "
                            f"{role}?")
    step, why = _value(by, unit, sentence, f"the step of the range of {role}", kind, quote)
    if why:
        return None, why, None
    values = [low + step * k for k in range(int((high - low) / step) + 1)]
    if values[-1] != high:  # the range's end is the engineer's own value: studied though the step does not land on it, as the page's form does
        values.append(Decimal(high))
    if len(values) > MOST_VALUES:
        return None, None, (f"From {_said(low)} to {_said(high)}{UNITS[kind]} in steps of {_said(step)} is {len(values)} values, and a "
                            f"study takes at most {MOST_VALUES}. Which step should it take?")
    return values, None, None


def _rules_of(args: dict[str, Any], sentence: str) -> tuple[dict[str, float], str | None]:
    """The rules as written, each above 0: the least strength ratio, the least buckling factor and the least web, a length with a unit
    the sentence writes beside it, in millimetres. The rules, or why one is none."""
    rules: dict[str, float] = {}
    for key in ("strength_ratio", "buckling_factor"):
        text = args.get(key)
        if text is None or not str(text).strip():
            continue
        what = "the least strength ratio" if key == "strength_ratio" else "the least buckling factor"
        value, why = _number(text, sentence, what, named=True)
        if why:
            return {}, why
        if value <= 0:
            return {}, f"{what} {text!r} is not above 0"
        rules[RULE_KEYS[key]] = float(value)
    web = args.get("web")
    if web is not None and str(web).strip():
        value, why = _number(web, sentence, "the least web", named=True)
        if why:
            return {}, why
        unit = args.get("web_unit")
        named = unit_named(str(unit)) if isinstance(unit, str) and unit.strip() else None
        if named not in LENGTH_MM:
            return {}, f"the least web has no unit of length written beside it ({UNITS_WORDS})"
        if not _unit_after_a_number(str(unit), sentence):
            return {}, f"the unit {unit!r} of the least web is not written after a number in the sentence"
        if value <= 0:
            return {}, f"the least web {web!r} is not above 0"
        rules["least_web_mm"] = float(value * LENGTH_MM[named])
    return rules, None


def _rules_words(rules: dict[str, float]) -> str:
    said = []
    if "least_strength_ratio" in rules:
        said.append(f"a strength ratio of at least {_said(rules['least_strength_ratio'])}")
    if "least_buckling_factor" in rules:
        said.append(f"a buckling factor of at least {_said(rules['least_buckling_factor'])}")
    if "least_web_mm" in rules:
        said.append(f"at least {_said(rules['least_web_mm'])} mm of web between holes and edges")
    return said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]


def _listed(values: list[Decimal], unit: str) -> str:
    shown = [_said(v) for v in values]
    return f"{', '.join(shown)}{UNITS.get(unit, '')}"


def check_study(raw: dict[str, Any], sentence: str, part: dict[str, Any], description: dict[str, Any], setup: dict[str, Any],
                may_change: dict[str, Any] | None = None) -> Checked:
    """The study held to the rule before it is kept: one size_study step, on a named size of the design that is a length or an angle;
    each number one the sentence writes; the values a range gives counted out here; what the engineer lets change held, a range with no
    step, too many values and no rule at all asked back in the server's words. Kept: the check and the solve, the solve carrying the
    study as its sweep."""
    out = Checked()
    steps = raw.get("steps") if isinstance(raw.get("steps"), list) else []
    quoted = {_plain(s["quote"]) for s in steps if isinstance(s, dict) and isinstance(s.get("quote"), str) and s["quote"].strip()}
    out.unread = _unread(raw.get("unread"), sentence, quoted)
    question = raw.get("question")
    if isinstance(question, str) and question.strip():
        reason = asked_back_reason(question, sentence)
        if reason:
            out.reasons.append(reason)
            out.said = said_back(question, sentence)
        else:
            out.question = question.strip()
        return out
    if not steps:
        out.reasons.append(no_step_reason(out.unread))
        return out
    if len(steps) != 1:
        out.reasons.append("a study is one size_study step: one size at a time")
        return out
    step = steps[0]
    if not isinstance(step, dict) or step.get("tool") != TOOL or not isinstance(step.get("args"), dict):
        out.reasons.append("the step is not size_study with its arguments")
        return out
    args = step["args"]
    about = {size["name"]: size for size in part["sizes"]}
    name = args.get("name")
    if name not in about:
        out.reasons.append(f"{name!r} is not a named size of the {part['name']} ({', '.join(about)})")
        return out
    size = about[name]
    if size["unit"] == "count":
        out.reasons.append(f"{size_said(size)} is a count: a study takes a length or an angle")
        out.said, out.final = f"A study of a count, such as {size_said(size)}, is not offered yet: a study takes a length or an angle.", True
        return out
    quote_reason = _quote_reason(step.get("quote"), sentence)
    if quote_reason:
        out.reasons.append(f"the study: {quote_reason}")
        return out
    quote = str(step["quote"]).strip()
    values, why, asked = _values_of(args, sentence, size, quote)
    if why:
        out.reasons.append(why)
        return out
    rules, why = _rules_of(args, sentence)
    if why:
        out.reasons.append(why)
        return out
    unit = size["unit"]
    limit = (may_change or {}).get(name)
    if asked is None and limit is False:
        asked = f"{opening(size_said(size))} is fixed on this part, so no study changes it. May it change, and over what range?"
    if asked is None and isinstance(limit, dict) and values and (min(values) < Decimal(str(limit["from"])) or max(values) > Decimal(str(limit["to"]))):
        asked = (f"{opening(size_said(size))} may change from {_said(limit['from'])} to {_said(limit['to'])}{UNITS[unit]} on this part, and the study "
                 f"asks for {_said(min(values))} to {_said(max(values))}{UNITS[unit]}. Study it within that range, or let it change further?")
    if asked is None and values is not None and not 2 <= len(values) <= MOST_VALUES:
        asked = f"A study takes 2 to {MOST_VALUES} values of {size_said(size)}, and this asks for {len(values)}. Which values should it take?"
    if asked is None and values is not None and len(set(values)) != len(values):
        out.reasons.append(f"a value of {size_said(size)} is listed twice")
        return out
    if asked is None and not rules:
        asked = NO_RULE
    if asked is not None:
        out.question = asked
        return out
    sizes = {key: value for key, value in description.get("sizes", {}).items()}
    numbers = [_mm(v) for v in values]
    sweep = {"what": "size", "size": name, "description": {**description, "sizes": sizes}, "values": numbers, "rules": rules}
    line = (f"Study {size_said(size)} at {_listed(values, unit)} ({len(values)} sizes): the part is drawn again and solved at each, "
            f"and the lightest that keeps {_rules_words(rules)} is offered to take; nothing changes until you take one")
    solve = _step(2, "Solver", "solve", line, quote=quote)
    solve["sweep"] = sweep
    if "least_buckling_factor" in rules and setup.get("analysis") != "buckling":
        solve["analysis"] = "buckling"  # the page solves the setup with its analysis set to buckling, as a buckling step's (ADR-0171 am. 11)
    out.steps = [_step(1, "Solver", "check", LINES["check"].replace("solve", "study")), solve]
    return out


def make_study(assistant: Any, sentence: str, calls: list, part: dict[str, Any], description: dict[str, Any], setup: dict[str, Any],
               check: dict[str, Any], may_change: dict[str, Any] | None = None) -> Planned:
    """The study a stage's sentence asks of a part that is a library design: asked back at once in the check's words when the setup is
    not ready to solve (no model asked), else one call to the model and one more try with the reasons."""
    sentence = decimal_points(sentence)
    if check.get("state") != "ready":
        return Planned("question", question=not_ready_question(check, "study"), writer="template")
    shown = study_part(part, may_change)
    return plan_with(assistant, calls, view=lambda refused: study_view(sentence, shown, refused), schema=study_schema(),
                     check=lambda raw: check_study(raw, sentence, part, description, setup, may_change), system=words())
