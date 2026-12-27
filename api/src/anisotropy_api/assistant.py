"""The assistant's writers (ADR-0052): one interface, a template that is always on, and a language model behind a setting, with a guard
that keeps every number it writes equal to one the engine computed (ADR-0001). Nothing here computes a result.

The fea package writes a fact sheet beside every solve (`fields.json`'s summary, flattened by `explain.py`) and the template's
sentences from it. The template writer returns those sentences. The Claude writer asks the model to rephrase them for an engineer
from the same fact sheet, then the number guard reads every number in the draft: a number that is not a fact at the precision it was
written withholds the whole draft, and the template's sentences stand instead. A model that does not answer (no network, a
refusal, a rate limit) also leaves the template's sentences, with the reason. The model sees the fact sheet and the sentences, never
a file, a deck or the team's own constants.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from . import specialists
from .model_costs import ModelCall, measure
from .proposals import UNREAD_REASONS
from .verdict_guard import verdict_guard

# a number on its own, not the digits of a name (W1, IM7, Coupon-1.1068): never after a letter, a digit or a dot, nor after a sign that
# follows a letter; never before a letter or a digit, nor before a dot and a digit. A full stop after it ends the sentence, not the
# number ("The margin is 0.008."), and the second number of a range is read ("0.25-0.65")
NUMBER = re.compile(r"(?<![\w.])(?<![A-Za-z_][-+])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?!\w)(?!\.\d)")
PROVIDER_ANTHROPIC = "anthropic"
MAX_TOKENS = 2000
EFFORT = "low"  # every call; its tokens and cost are kept per call (ADR-0120)
FALLBACK_BETA = "server-side-fallback-2026-07-01"  # the "default" fallbacks form routes a declined request by its category
CACHE_MARK = {"type": "ephemeral"}  # kept by the provider for five minutes, counted afresh from each reading (ADR-0220)
# How every explanation reads (ADR-0091, docs/copy-style-guide.md): the product's own words, no model, vendor or tool named. The words are
# a shared rule of the agents' files (ADR-0185, api/specialists/rules/voice.md), read here for every writer; each begins with a space,
# as it is added to the end of a writer's instructions.
VOICE = " " + specialists.rule("voice")
# What no prose of the model's may say (ADR-0139): the verdict guard sets aside an answer that does, and these words keep that rare
# (api/specialists/rules/decides.md).
DECIDES = " " + specialists.rule("decides")
VERDICT = DECIDES + " Say the laminate holds or fails only as the fact sheet's verdict for each criterion says, at the applied loading."
SETUP_SYSTEM = (
    "You explain the setup check of a composite coupon test to the engineer who stated it. You are given the check's items, each passed, "
    "warned, failed, missing or pending, with what the tools found. Write short plain sentences, one per item that needs the engineer's "
    "attention and one summary line first. Quote numbers only as they are written in the items, digit for digit; never compute, convert or "
    "round a number, and never add one. Name the form rows to change. Do not use markdown." + VOICE
)
RESULT_SYSTEM = (
    "You explain the result of a finite element solve of a composite coupon to an engineer. You are given a fact sheet of numbers a "
    "tested engine computed, and sentences a template wrote from it. Write three to six short sentences for an engineer, the verdict first: what the coupon "
    "carries, where it moves and is stressed most, and by each failure criterion whether the laminate holds at the applied loading, which "
    "ply limits it, where, and the physical reason in the mode's words. Every number you write must appear in the fact sheet exactly as "
    "printed there, digit for digit; never compute, convert, round differently, or add a number, a percentage or a ratio that is not in the "
    "sheet. Say nothing the sheet does not support. Do not use markdown." + VOICE + VERDICT
)
LAMINATE_SYSTEM = (
    "You explain the answer to a laminate problem (classical lamination theory) to the engineer or student who stated it. You are given a "
    "fact sheet of numbers a tested engine computed, with the unit of each kind, and sentences a template wrote from it. Write two to "
    "five short sentences: what the stack is, how it deforms under the loads, how stiff it is, and by each failure criterion which ply "
    "fails first, in which mode, at what multiple of the loads. Every number you write must appear in the fact sheet exactly as printed "
    "there, digit for digit; never compute, convert, round differently, or add a number, a percentage or a ratio that is not in the "
    "sheet. Say nothing the sheet does not support. Do not use markdown." + VOICE + DECIDES
)
PROPOSE_MAX_TOKENS = 8000
PROPOSE_SYSTEM = (
    "You read an engineer's message in a composite analysis workspace and propose which of the offered rows it states, so the engineer can "
    "confirm them. You are given the message, the rows on offer (each with its key, label and kind, the unit it is stated in or the dimension "
    "of the units it takes, for a choice its choices, what it takes beyond one value of its kind, and whether it is positive), the conditions "
    "on offer, and the rows already filled. Propose a row only when the "
    "message states its value. For each proposal give: the row's key; the value exactly as the message writes it, digit for digit, never "
    "converted, computed, rounded, completed or guessed (a cooling or a drop is a negative change, so you may add a minus sign, except on a "
    "positive row, which takes an amount whose direction the test sets, so a word for the direction adds no sign); the unit "
    "copied exactly as the message writes it beside the value, or null when it writes none; and the quote, the shortest span of the message, "
    "copied character for character, that states the value and its unit. For a choice row the value is one of the row's choice values. For "
    "a notation row the value is the notation as written. For an angle row the value is the ply's angle in degrees. For a numbers row the value is what the row takes, in its order, split by commas, each number as the message writes it; when the message gives one value to some items and another to the rest, write each item's. Propose a condition only when the message asks for its physics, quoting the words "
    "that ask. When a value is ambiguous, propose nothing for it and ask one short question; otherwise the question is null. Never propose a "
    "row that is not on offer and never state a value the message does not write. When the message asks for a change you propose nothing "
    "for, list it under unread: the words that ask, copied character for character from the message, and one reason. The reasons: "
    "not_offered, no row or choice on offer covers it; no_value, it names a row on offer but writes no value that row takes (a count of "
    "plies is not a layup's notation); refers_back, it leans on an earlier message, which you were not given. With nothing of the kind, "
    "unread is an empty list. When asked is given, it is the question the workspace asked last, and the message answers it: read the "
    "message as that answer, so a bare value goes to the row the question asked about, quoted from the message." + VOICE
)
# The model's answer: a fixed schema, so the API compiles it once (structured outputs, `output_config.format`).
PROPOSAL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "proposals": {"type": "array", "items": {
            "type": "object",
            "properties": {"key": {"type": "string"}, "value": {"type": "string"}, "unit": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                           "quote": {"type": "string"}},
            "required": ["key", "value", "unit", "quote"], "additionalProperties": False}},
        "conditions": {"type": "array", "items": {
            "type": "object", "properties": {"id": {"type": "string"}, "quote": {"type": "string"}},
            "required": ["id", "quote"], "additionalProperties": False}},
        "question": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        # what the message asks for and the model proposes nothing for (ADR-0088 amendment 1): the engineer's own words and a reason by name
        "unread": {"type": "array", "items": {
            "type": "object", "properties": {"quote": {"type": "string"}, "reason": {"type": "string", "enum": list(UNREAD_REASONS)}},
            "required": ["quote", "reason"], "additionalProperties": False}},
    },
    "required": ["proposals", "conditions", "question", "unread"],
    "additionalProperties": False,
}


# Choosing among fixed tools (ADR-0094, part 8): the model names tools on offer and nothing else, so its answer holds no script, no path
# and no number. The order they run in and whether they can run at all is checked by the tools themselves.
TOOL_CHOICE_MAX_TOKENS = 1000
TOOL_CHOICE_SYSTEM = (
    "You read what an engineer asks for in a composite analysis workspace and choose which of the offered tools to run for it, in order. "
    "You are given the engineer's message, the tools on offer (each with its name and what it does) and the names of the tools whose work "
    "is already done. Choose only tools the message asks for, by name, each at most once, leaving out a tool that is already done. When the "
    "message asks for the whole job, choose every tool that is not done. When it asks for none of them, choose none. You choose names only: "
    "you never write a command, a script, a file name or a number."
)


def tool_choice_schema(names: list[str]) -> dict[str, Any]:
    """The model's answer when it chooses tools: a list of names from those on offer, and no other field."""
    return {"type": "object", "properties": {"tools": {"type": "array", "items": {"type": "string", "enum": list(names)}}},
            "required": ["tools"], "additionalProperties": False}


# A sentence read into a plan of typed tool steps (ADR-0144): the model names tools on offer, regions and rows by name, and copies each
# value as the sentence writes it; the server checks every step, previews the changes with the tools and adds the check and the QA.
# Each planner's instructions are a file since ADR-0185: api/specialists/planners/<name>/specialist.md, its words and its agents' followed by the
# shared rules it names (api/specialists/rules/), read by `specialists.py`. The coupon's and the plate's are the plan's default here;
# the wing's, the repair's, the part's, the first draft's and the bonded joint's are passed by their planners (`planner_kinds.py`,
# `part_planner.py`, `draft.py`, `joint_planner.py`). PLAN_STEPS is the rule they end with before the voice: what each step gives,
# the words not read, the plan given again.
PLAN_MAX_TOKENS = 8000  # its thinking counts too: a whole plate statement on Claude Opus 5.6 ran past 4,000 (ADR-0121 amendment 20)
STAGES_MAX_TOKENS = 4000  # at most six stages, each a few quotes and one line (ADR-0191), after thinking that has filled 2,000 alone
TARGETS_MAX_TOKENS = 2000  # at most six targets and six things said of the article, each a few quotes (ADR-0221)
REPORT_MAX_TOKENS = 4000  # five sections of at most three short paragraphs, with the ids of their theory and rows (ADR-0192)
PLAN_SYSTEM = specialists.load("coupon-plate").instructions
PLAN_STEPS = " " + specialists.rule("plan-steps")


# A loose question about a result, read into a fixed request (ADR-0100): the model names what is asked for from what the page offers and
# writes no number of a result, which it is never shown; the page runs the request on the solver's values.
QUESTION_MAX_TOKENS = 1000
QUESTION_SYSTEM = (
    "You read an engineer's message in a composite analysis workspace, where a solved finite element model of a laminate coupon is on "
    "screen, and say which values of the results the message asks for, so the software can look them up. You never answer the question "
    "yourself and you never write a value of a result: you are shown none. You are given the message, the quantities on offer (each with "
    "its key and what it is), the plies numbered from the bottom face with their fibre angles, the regions on offer, and whether an element "
    "is clicked on the model. Answer with: kind, 'values' to read quantities at one element, 'extreme' to find where a quantity is largest "
    "or smallest over a region, 'failure' when the message asks which ply or layer fails, breaks or goes first, whether or when the coupon "
    "fails or holds, or the load, factor or strength ratio at first-ply failure (the software then shows its own failure answer; leave "
    "quantities and plies empty, element null, here false, sense null and region 'default'), 'place' when it asks for a value at a "
    "place named in words, from the places on offer: a point by its x and y, the model's centre, points along a line, points out from the hole (across the "
    "load, or along it), points on the hole's edge at angles from the load, or the hole's stress concentration factor (leave quantities, "
    "plies and element empty and fill place), or 'none' when the message states or changes "
    "the setup, asks to run or check, or is not about the results; "
    "quantities, the keys asked for (a plain 'stress' is the three ply stresses S11, S22 and S12, a plain 'strain' the three ply strains; "
    "a stress named along the laminate's x or y axis, in x or in y, or in the laminate axes (σx, σy, τxy, τxz, τyz) is that one of SX, "
    "SY, SXY, SXZ and SYZ when they are on offer, the laminate's axes and never the fibres' S11, S22 or S12, plies at any angle alike; "
    "how much load a ply carries, and only that, is its stress along the fibres, by its size whatever its sign, so its sense is "
    "'magnitude'; a ply's tension or compression with no direction named is both S11 and S22, sense 'largest' for tension and "
    "'smallest' for compression, since a ply at an angle to the pull may see it across its fibres; a yes or no question whether a value "
    "is above or below a number asks for the one quantity it names, and when it names no quantity, for the stress along the fibres, so "
    "the software can answer yes or no); plies, the ply numbers asked about, read from a number, an angle or a "
    "position such as the outer plies, and empty for every ply (a ply's angle counts from y, the length, as the page counts; a ply named "
    "by the direction of its fibres, as the ply with fibres along y, is the one whose 'fibres' say so, never an angle counted from x); element, the element's number only when the message writes it, else null; "
    "here, true when the message points at the clicked element ('here', 'this element') and no number is written; sense, for an extreme, "
    "'largest' for the most tensile value, 'smallest' for the most compressive, 'magnitude' for the largest regardless of sign, else null; "
    "region, 'default' unless the message names the gauge section or the whole model. Use 'values' only when an element is named or "
    "clicked; a question about plies in general, a quantity in some plies with no element or place named (the stress along x in the 45 "
    "degree plies), a comparison of plies with no element, or a question of why a ply is loaded as it is, is "
    "an 'extreme' over the plies and quantities it concerns, so the engineer sees the values; a question of which ply fails is never "
    "an 'extreme'. For a place, at is its kind; copy every coordinate, distance, multiple of the hole's radius and angle as a string "
    "exactly as the message writes it, never computed or converted, and leave the others null or empty; edge is true when the message "
    "names the hole's edge itself among the points out from it; direction says whether that line runs across the load or along it; "
    "quantity is one of the place quantities on offer (a stress averaged through the thickness is the laminate's; the stress along the "
    "load at points across the width is stress_along_load; a ply's stress in the model's axes, σx, σy, τxy, τxz or τyz, is sigma_x, "
    "sigma_y, tau_xy, tau_xz or tau_yz, and the deflection or the displacement along z is deflection); ply only for a ply's quantity, "
    "with face when the message names the top or bottom of the ply; height when the message names a height through the thickness, copied "
    "as it writes it ('h/4', '-h/2', '3h/8', '0', '2.5'), or 'top', 'bottom' or 'mid' for the top surface, the bottom surface or the "
    "mid-plane, else null, and a ply's quantity takes a ply, a height or both; side 'below' or 'above' when the message names the ply below "
    "or above that height, else null; otherwise place is null. When the message is about the results but "
    "too unclear to read, use 'none' and ask one short question; otherwise the question is null. Read through typing mistakes." + VOICE
)


# A question about a result answered in words (ADR-0102): the model is shown the result's fact sheet and the sections of our theory pages
# the question found, and answers in a schema; the number guard then reads the answer, and the page names the sections.
ANSWER_MAX_TOKENS = 1500
ANSWER_SYSTEM = (
    "You answer an engineer's question about the result of a finite element solve of a composite laminate coupon. You are given the "
    "question, a fact sheet of numbers a tested engine computed for this result, and sections of the product's own theory pages, each "
    "with an id. Answer in at most three short, plain sentences of at most 25 words each, from the fact sheet and the sections alone. The "
    "first sentence is the answer on its own in at most nine words, as an engineer would say it to a colleague, and the page shows it as "
    "the heading; the others give only the one or two facts that "
    "make it so. Nothing restates the question, and a quantity is named in words, its symbol only beside them (the stress across the "
    "fibres, σ₂). The sheet says "
    "what happened in this result, and the sections say why. Every number you write must appear in the fact sheet or in the question "
    "exactly as printed there, digit for digit; never compute, convert, round differently, or add a number, a percentage or a ratio, "
    "and never copy a number or an equation out of a section: say in words what it means. Do not name or number a section in the "
    "answer; list in 'sections' the ids of those your answer rests on, and the page names them. Set 'covered' to true only when those "
    "sections hold the reason or the meaning asked for. When they do not, set it to false, say what the fact sheet shows about the "
    "matter and that the theory pages do not explain it yet, and give no reason of your own. When the question is not about this "
    "result or its theory, set 'covered' to false and say in one sentence what can be asked here. "
    # where a value stands, as the sheet counts it (ADR-0102 amendment 9): an answer named one interface when another was asked, whose
    # digits only matched because that laminate was mirror-symmetric; its example is made up
    "The sheet counts plies from the bottom face: ply 1 is the bottom ply and the highest number the top ply, and z is measured up "
    "from the mid-plane, so a negative z is below it. Name an interface by the two plies either side of it and its z, as the sheet "
    "prints them, and take the one the question names (for example, on four plies the lowest interface lies between plies 1 and 2, "
    "below the mid-plane). Give every value with its sign as the sheet prints it; where the sheet gives a value at two places with "
    "opposite signs, give both, each with its place. "
    # whole, and read where asked (ADR-0102 amendment 10): an answer trailed off with another interface's value and no place
    "Never trail off: every sentence ends whole, with no ellipsis. When the question asks for a value at a place, say where the value "
    "you give is read, and give the value of the place asked, not the largest elsewhere. "
    # the value asked for comes first (ADR-0102 amendment 11): a heading named the place and left the value to the folded details
    "When the question asks for a value, the first sentence gives it with its unit; where its sign differs between two places, the "
    "first sentence gives its size and the next gives each place's value with its sign. When the view holds 'refused', an earlier "
    "answer of yours to this question was set aside for the reason given there: answer again so that the reason no longer holds. "
    "Do not use markdown." + VOICE + VERDICT
)


# A question asked in the FEA section before anything is set up (ADR-0124), or of a coupon with no result yet (ADR-0121 amendment 5): no
# result, so the model is shown the sections of our theory pages the question found and the kinds of work the page offers; the number
# guard then reads the answer against the question alone.
GENERAL_SYSTEM = (
    "You answer an engineer's question in the finite element section of a composite analysis workspace, before any model is set up. You "
    "are given the question, sections of the product's own library, each with an id, and the kinds of work the workspace can set up. A "
    "section is from a theory page, or describes a library material, a worked example, a support or load, or a published repair. "
    "Answer in one to three short, plain sentences, the first the answer on its own in at most eight words and 60 characters, as an "
    "engineer would say it to a colleague, and nothing that restates the question, from the sections alone, "
    "and only what was asked: leave out the grips, tabs, meshes or checks of a section unless the question is about them. Never write the "
    "word engine: say the analysis or the laminate calculation. "
    "Write no number that is not in the question, digit for digit, and never copy a number or an equation out of a section: say in words "
    "what it means; a ply may be named by its angle, as the 90-degree ply, a material by its name, a material's test temperature written as its "
    "section prints it, and what an airfoil's name says of its shape in the percentages its section opens with. A section from Worked repair "
    "examples is a repair or joint that others worked or tested: say it is a published example, tell how it was done and what came out, and never "
    "give it as the engineer's own result. Of a material say what it is and how it was tested, never a value; its values stand in the "
    "library's own entry, of which you see only a part: never say the library does not state one, say to open the entry. Never write safe, safely, "
    "certified or strong enough in any sense. Leave out ids, dataset names and "
    "a setup's keys. Do not name or number a section in the answer; list in 'sections' the ids of those your answer rests on, and the page "
    "names them. Set 'covered' to true only when those sections answer the question. When they do not, set it to false, say in one "
    "sentence that the theory pages do not cover it yet, and give no answer of your own. Set 'start' to the kind of work the engineer "
    "asks to set up or to analyse, when the question asks for one of those offered, and to 'none' otherwise. Do not use markdown." + VOICE + DECIDES
)


@dataclass(frozen=True)
class Reading:
    """What a writer read from a message (ADR-0088): the model's answer as parsed, before the source guard; None when no model read it,
    with the reason when one was asked."""

    raw: dict[str, Any] | None
    writer: str
    model: str | None
    reason: str | None = None
    call: ModelCall | None = None  # what the call to the model was billed for (ADR-0120); None when no model was called


@dataclass(frozen=True)
class Draft:
    """What a writer gave: the prose as sentences, who wrote it, and when the model's draft was set aside, why."""

    prose: tuple[str, ...]
    writer: str  # "template" or the provider's name
    model: str | None
    withheld: bool = False  # the model's draft held a number not in the facts; the template's prose stands
    reason: str | None = None  # why the template's prose stands when the model was asked: withheld, no answer, a refusal
    offending: tuple[str, ...] = ()
    call: ModelCall | None = None  # what the call to the model was billed for, kept or not (ADR-0120); None when no model was called


@dataclass(frozen=True)
class Guard:
    ok: bool
    offending: tuple[str, ...] = ()


class Assistant(Protocol):
    """One interface for every writer (ADR-0027 item 2)."""

    name: str

    def explain_setup(self, checklist: dict[str, Any], template: list[str]) -> Draft: ...

    def explain_result(self, facts: dict[str, Any], template: list[str]) -> Draft: ...

    def explain_laminate(self, facts: dict[str, Any], template: list[str]) -> Draft: ...

    def propose(self, view: dict[str, Any], schema: dict[str, Any] | None = None, system: str = "") -> Reading: ...

    def choose_tools(self, view: dict[str, Any]) -> Reading: ...

    def read_question(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading: ...

    def answer_question(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading: ...

    def answer_general(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading: ...

    def read_statement(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading: ...

    def plan(self, view: dict[str, Any], schema: dict[str, Any], system: str | None = None) -> Reading: ...

    def stages(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading: ...

    def report(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading: ...

    def targets(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading: ...


MINUS = "\u2212"  # the typographic minus a model writes before a negative value ("−1.85 mm"): a sign, read as "-" (ADR-0052 amendment 2)


def numbers_in(text: str) -> list[str]:
    return NUMBER.findall(text.replace(MINUS, "-"))


def _tolerance(token: str) -> float:
    """Half the unit of the token's last written digit: 0.5 for "16211", 0.005 for "0.31", a relative half-unit for "1.62e+04"."""
    mantissa, _, exponent = token.lower().partition("e")
    decimals = len(mantissa.split(".")[1]) if "." in mantissa else 0
    scale = 10.0 ** int(exponent) if exponent else 1.0
    return 0.5 * 10.0 ** (-decimals) * scale


def fact_numbers(facts: dict[str, Any]) -> list[float]:
    """Every number the facts hold, lists included; booleans are not numbers."""
    out: list[float] = []
    for value in facts.values():
        for v in (value if isinstance(value, (list, tuple)) else [value]):
            if isinstance(v, bool):
                continue
            if isinstance(v, (int, float)) and math.isfinite(v):
                out.append(float(v))
            elif isinstance(v, str):
                out.extend(float(t) for t in numbers_in(v) if re.fullmatch(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", t))
    return out


def number_guard(prose: str, facts: dict[str, Any]) -> Guard:
    """Every number written in the prose equals a fact at the precision it was written; else the offending tokens. A number written with
    no sign may be a fact's size, as an engineer writes "1.85 mm down" for a deflection of -1.85 mm: the guard keeps out numbers the
    sheet does not hold, and a sign is a fact's only where it is written (ADR-0052 amendment 2)."""
    values = fact_numbers(facts)
    offending = []
    for token in numbers_in(prose):
        try:
            written = float(token)
        except ValueError:
            offending.append(token)
            continue
        allowed = _tolerance(token)
        signed = token[0] in "+-"
        if not any(abs(written - value) <= allowed + 1e-12 * abs(value) or (not signed and abs(written - abs(value)) <= allowed + 1e-12 * abs(value))
                   for value in values):
            offending.append(token)
    return Guard(not offending, tuple(dict.fromkeys(offending)))


def model_view_of_checklist(checklist: dict[str, Any]) -> dict[str, Any]:
    """What the model may see of a checklist: the items' ids, labels, states, rows and messages, the material's source cut to its kind
    (a library record, or the engineer's own constants, in the words of before or after ADR-0091 amendment 2) so a source the team or
    the customer named stays with the coupon (R-11). The coupon's record name is left out, so the model cannot write it (audit fea-run-8)."""
    items = []
    for item in checklist.get("items", []):
        message = str(item.get("message", ""))
        if item.get("id") == "material":
            message = re.sub(r"(the team's|your) own constants(?:: |, from ).*?(;|$)", r"\1 own constants\2", message)
        items.append({"id": item.get("id"), "label": item.get("label"), "state": item.get("state"), "message": message, "rows": list(item.get("rows", []))})
    return {"state": checklist.get("state"), "items": items}


def model_view_of_facts(facts: dict[str, Any]) -> dict[str, Any]:
    """What the model may see of a fact sheet: every fact but the notes and names the form carries (the sheet holds none today; the rule
    is stated so a later fact does not slip through), and not the coupon's record name, which the page never shows (audit fea-run-8). A
    result solved before ADR-0099 amendment 17 names the way its supports push `sense`, which an answer once gave as the load's: it is
    shown under the name it has now."""
    return {"reaction_sense" if key == "sense" else key: value for key, value in facts.items()
            if key not in ("filled_by", "notes", "date", "designation")}


class TemplateAssistant:
    """The fea package's sentences, as written: never wrong about a number, always available."""

    name = "template"

    def explain_setup(self, checklist: dict[str, Any], template: list[str]) -> Draft:
        return Draft(tuple(template), "template", None)

    def explain_result(self, facts: dict[str, Any], template: list[str]) -> Draft:
        return Draft(tuple(template), "template", None)

    def explain_laminate(self, facts: dict[str, Any], template: list[str]) -> Draft:
        return Draft(tuple(template), "template", None)

    def propose(self, view: dict[str, Any], schema: dict[str, Any] | None = None, system: str = "") -> Reading:
        """The template reads nothing: the page's own patterns read the message (ADR-0055)."""
        return Reading(None, "template", None)

    def choose_tools(self, view: dict[str, Any]) -> Reading:
        """The template reads no message, so it chooses nothing: the caller takes the tools' own order."""
        return Reading(None, "template", None)

    def read_question(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading:
        """The template reads nothing: the page's own patterns read a question about a result (ADR-0099)."""
        return Reading(None, "template", None)

    def answer_question(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading:
        """The template writes no answer to a question: the page names the theory sections found (ADR-0102)."""
        return Reading(None, "template", None)

    def answer_general(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading:
        """The template writes no answer to a question asked before a setup either: the page names the sections found (ADR-0124)."""
        return Reading(None, "template", None)

    def read_statement(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        """The template reads no statement: the reading is `unavailable` (ADR-0232)."""
        return Reading(None, "template", None)

    def plan(self, view: dict[str, Any], schema: dict[str, Any], system: str | None = None) -> Reading:
        """The template plans nothing: the plan is `unavailable` and the page reads the sentence with its patterns (ADR-0144)."""
        return Reading(None, "template", None)

    def stages(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        """The template chooses no stages: the request is `unavailable` and the page asks the open page's planner as before (ADR-0191)."""
        return Reading(None, "template", None)

    def report(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        """The template writes no words of a report: code's report from the record alone stands (`report.template_report`, ADR-0192)."""
        return Reading(None, "template", None)

    def targets(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        """The template reads no target from a sentence: the pass rule is `unavailable` (ADR-0221)."""
        return Reading(None, "template", None)


# The models the real-model Assistant check (ADR-0121, check 2) has been run with over every bank, by id, with the run (ADR-0121
# amendment 8). A model joins only by pull request, after a run with it (the workflow's `model` input) fails no more answers than the
# listed run of the model it replaces, and a person has read its report. Another model may still be set on the site; the page is told it
# is unchecked (/v1/workspace/assistant) and the check after a deploy fails until it is listed or set back.
CHECKED_MODELS: dict[str, str] = {
    "claude-opus-5-5": "run 44671161192, 2026-11-20: 95 answers graded, 64 hold, 26 weak, 5 fail (ADR-0121 amendment 7)",
    "claude-opus-5-6": "runs 50945971527 and 50953513598, 2026-12-22, a sample the founder accepted: 44 answers of the planner's and the "
                       "orchestrator's banks, 34 hold, 10 weak, 0 fail, where claude-opus-5-5 failed 2 (ADR-0121 amendment 19)",
}

# Why the model was not asked (ADR-0139): the person's calls today reached the day's cap. The page shows its own fixed words for it, by
# this sentence (lib/studio-api.ts, DAILY_LIMIT_REASON), and reads with its patterns until midnight UTC.
DAILY_LIMIT_REASON = "the day's limit of free-text readings for this sign-in is reached"


class LimitedAssistant(TemplateAssistant):
    """The writer of a person who has reached the day's cap on calls to the model (ADR-0139): the template's, which calls nothing, with
    the reason the page reads. Nothing is billed, so nothing is recorded in model_calls."""

    def __init__(self, cap: int):
        self.cap = cap

    def _draft(self, template: list[str]) -> Draft:
        return Draft(tuple(template), "template", None, reason=DAILY_LIMIT_REASON)

    def _reading(self) -> Reading:
        return Reading(None, "template", None, DAILY_LIMIT_REASON)

    def explain_setup(self, checklist: dict[str, Any], template: list[str]) -> Draft:
        return self._draft(template)

    def explain_result(self, facts: dict[str, Any], template: list[str]) -> Draft:
        return self._draft(template)

    def explain_laminate(self, facts: dict[str, Any], template: list[str]) -> Draft:
        return self._draft(template)

    def propose(self, view: dict[str, Any], schema: dict[str, Any] | None = None, system: str = "") -> Reading:
        return self._reading()

    def choose_tools(self, view: dict[str, Any]) -> Reading:
        return self._reading()

    def read_question(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading:
        return self._reading()

    def answer_question(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading:
        return self._reading()

    def answer_general(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading:
        return self._reading()

    def read_statement(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        return self._reading()

    def plan(self, view: dict[str, Any], schema: dict[str, Any], system: str | None = None) -> Reading:
        return self._reading()

    def stages(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        return self._reading()

    def report(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        return self._reading()

    def targets(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        return self._reading()


# How long after the provider refused a key for its spending limit the key counts as spent (ADR-0138 amendment 8): a check of ours is told
# so and asks no more, and a limit the founder raises is found again within the hour.
LIMIT_REFUSAL_S = 3600.0


def spending_limit(message: str) -> bool:
    """Whether the provider's refusal says the key's own spending limit is reached ("You have reached your specified workspace API usage
    limits"), which no retry changes, rather than a request it could not take."""
    return "usage limit" in message.lower()


def _sentences(text: str) -> tuple[str, ...]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if p.strip()]
    return tuple(parts)


class ClaudeAssistant:
    """Claude, through the Anthropic SDK, behind the setting (ADR-0027); its draft stands only when the number guard passes."""

    name = PROVIDER_ANTHROPIC

    def __init__(self, model: str, client: Any | None = None, client_factory: Callable[[], Any] | None = None, fast: Iterable[str] = (),
                 models: Mapping[str, str] | None = None):
        self.model = model
        self.models = dict(models or {})  # the features asked of another model than `model` (ADR-0225 amendment 3); none unless named
        self._client = client
        self._factory = client_factory
        self.fast = frozenset(fast)  # the features whose calls ask for fast mode (ADR-0225); none unless the deployment names them
        self._limit_refused_at: float | None = None  # when the provider last refused the key for its spending limit

    @property
    def limit_reached(self) -> bool:
        """Whether the provider refused this key for its spending limit within the hour."""
        return self._limit_refused_at is not None and time.monotonic() - self._limit_refused_at < LIMIT_REFUSAL_S

    @property
    def client(self) -> Any:
        if self._client is None:
            if self._factory is not None:
                self._client = self._factory()
            else:
                import anthropic  # imported here: with the assistant off, the SDK is never loaded and nothing can call out

                self._client = anthropic.Anthropic()
        return self._client

    def model_for(self, feature: str) -> str:
        """The model a feature's calls ask: its own where the deployment names one, else the assistant's."""
        return self.models.get(feature, self.model)

    def _once(self) -> Any:
        """The client asking once, without the SDK's own waits and retries after a rate limit, where the client can say so."""
        with_options = getattr(self.client, "with_options", None)
        return with_options(max_retries=0) if callable(with_options) else self.client

    @staticmethod
    def marked(system: str) -> list[dict[str, Any]]:
        """The instructions as the one block a request sends them in, marked for the provider's prompt cache (ADR-0220). A reader's
        instructions are the same in every request, so the provider keeps them after the first, one entry for each schema they are
        sent with, and a request within five minutes reads them at a twentieth of the input price. The text is unchanged: the model
        is shown the same words."""
        return [{"type": "text", "text": system, "cache_control": dict(CACHE_MARK)}]

    def _ask(self, feature: str, system: str, user: str, schema: dict[str, Any] | None = None,
             max_tokens: int = MAX_TOKENS) -> tuple[str | None, str | None, ModelCall | None]:
        """The model's text, or None with the reason it gave none; with a schema, the text is JSON in that schema (structured outputs).
        Third, what the call was billed for (ADR-0120), whatever became of its answer; None when no answer came back to bill."""
        output_config: dict[str, Any] = {"effort": EFFORT}
        if schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        request = dict(model=self.model_for(feature), max_tokens=max_tokens, system=self.marked(system), output_config=output_config,
                       betas=[FALLBACK_BETA], fallbacks="default", messages=[{"role": "user", "content": user}])
        started = time.monotonic()
        response, refused = self._sent(request, fast=feature in self.fast)
        if response is None:
            return None, refused, None
        answer = "".join(block.text for block in response.content or [] if getattr(block, "type", "") == "text")
        call = measure(feature, self.model_for(feature), EFFORT, response, answer, time.monotonic() - started)
        if response.stop_reason == "refusal":
            return None, "the model declined the request; the template's prose stands", call
        if response.stop_reason == "max_tokens":
            return None, "the model's answer was cut short; the template's prose stands", call
        if response.stop_reason == "schema_enforcement_failed":  # Claude Opus 5.6: a 200 whose text does not match the schema asked for
            return None, "the model's answer did not match the schema asked for; the template's prose stands", call
        text = answer.strip()
        if not text:
            return None, "the model answered with no text; the template's prose stands", call
        self._limit_refused_at = None
        return text, None, call

    def _sent(self, request: dict[str, Any], fast: bool = False) -> tuple[Any | None, str | None]:
        """The provider's response to one request, or None with why there is none."""
        import anthropic

        try:
            if fast:
                try:  # fast mode has a rate limit of its own: past it, the call is asked at standard speed at once (ADR-0225)
                    return self._once().beta.messages.create(**request, speed="fast"), None
                except anthropic.RateLimitError:
                    return self.client.beta.messages.create(**request), None
            return self.client.beta.messages.create(**request), None
        except anthropic.AuthenticationError as exc:
            return None, f"the model's credential was refused: {exc.message}"
        except anthropic.RateLimitError as exc:
            if spending_limit(exc.message):
                self._limit_refused_at = time.monotonic()
            return None, "the model is rate limited; the template's prose stands"
        except anthropic.APIStatusError as exc:
            if spending_limit(exc.message):
                self._limit_refused_at = time.monotonic()
            return None, f"the model answered with an error ({exc.status_code}): {exc.message}"
        except anthropic.APIConnectionError:
            return None, "the model could not be reached; the template's prose stands"

    def turn(self, feature: str, model: str, effort: str, system: str, tools: list[dict[str, Any]], messages: list[dict[str, Any]],
             max_tokens: int) -> tuple[Any | None, str | None, ModelCall | None]:
        """One turn of a call with tools: the response whole, for the caller to append unchanged, or None with why there is none, and what
        it was billed for. The feature's own model where the deployment names one, else `model`; always at standard speed (ADR-0248). The
        tools and the instructions are kept by the provider for the next question, and the conversation so far for the next turn."""
        asked = self.models.get(feature, model)
        started = time.monotonic()
        response, refused = self._sent(dict(model=asked, max_tokens=max_tokens, system=self.marked(system), tools=tools, messages=messages, cache_control=dict(CACHE_MARK),
                                            output_config={"effort": effort}, betas=[FALLBACK_BETA], fallbacks="default"))
        if response is None:
            return None, (refused or "").replace("; the template's prose stands", ""), None
        self._limit_refused_at = None
        written = "".join(block.text for block in response.content or [] if getattr(block, "type", "") == "text")
        return response, None, measure(feature, asked, effort, response, written, time.monotonic() - started)

    def asked_sha256(self, kind: str, seen: dict[str, Any], template: list[str]) -> str:
        """The digest of what an explanation of `seen` would ask, the model, the effort, the instructions and every word sent: two
        explanations with one digest are the same question, so the answer kept for the first is the second's (ADR-0052 amendment 3)."""
        feature, system, user, _ = self._setup_asked(seen, template) if kind == "setup" else self._result_asked(seen, template)
        asked = json.dumps([self.model_for(feature), EFFORT, system, user], ensure_ascii=False)
        return hashlib.sha256(asked.encode("utf-8")).hexdigest()

    def still_stands(self, kind: str, seen: dict[str, Any], template: list[str], prose: list[str]) -> bool:
        """Whether an explanation kept from an earlier request passes the guards as they are now, which a release may have tightened."""
        *_, facts = self._setup_asked(seen, template) if kind == "setup" else self._result_asked(seen, template)
        text = " ".join(prose)
        return bool(prose) and number_guard(text, facts).ok and verdict_guard(text, facts).ok

    def _draft(self, feature: str, system: str, user: str, facts: dict[str, Any], template: list[str]) -> Draft:
        text, reason, call = self._ask(feature, system, user)
        if text is None:
            return Draft(tuple(template), "template", None, reason=reason, call=call)
        guard = number_guard(text, facts)
        if not guard.ok:
            return Draft(tuple(template), "template", None, withheld=True, offending=guard.offending,
                         reason="the model's draft held numbers that are not in the fact sheet: " + ", ".join(guard.offending), call=call)
        words = verdict_guard(text, facts)  # and no word against the engine's verdict, none deciding for the engineer (ADR-0139)
        if not words.ok:
            return Draft(tuple(template), "template", None, withheld=True, offending=words.offending, reason=words.reason, call=call)
        return Draft(_sentences(text), self.name, self.model_for(feature), call=call)

    @staticmethod
    def _setup_asked(checklist: dict[str, Any], template: list[str]) -> tuple[str, str, str, dict[str, Any]]:
        """What an explanation of a setup asks, the feature, the instructions and the message, and the facts its guards read."""
        view = model_view_of_checklist(checklist)
        user = "The setup check:\n" + json.dumps(view, ensure_ascii=False, indent=1) + "\n\nThe template's sentences:\n" + "\n".join(template)
        facts = {"items": [item["message"] for item in view["items"]] + [row for item in view["items"] for row in item["rows"]]}
        return "explain_setup", SETUP_SYSTEM, user, facts

    @staticmethod
    def _result_asked(facts: dict[str, Any], template: list[str]) -> tuple[str, str, str, dict[str, Any]]:
        """The same of a result."""
        view = model_view_of_facts(facts)
        user = "The fact sheet:\n" + json.dumps(view, ensure_ascii=False, indent=1) + "\n\nThe template's sentences:\n" + "\n".join(template)
        return "explain_result", RESULT_SYSTEM, user, view

    def explain_setup(self, checklist: dict[str, Any], template: list[str]) -> Draft:
        return self._draft(*self._setup_asked(checklist, template), template)

    def explain_result(self, facts: dict[str, Any], template: list[str]) -> Draft:
        return self._draft(*self._result_asked(facts, template), template)

    def explain_laminate(self, facts: dict[str, Any], template: list[str]) -> Draft:
        """A laminate problem's answer (ADR-0060): the fact sheet is the API's, in the reporting units, and the guard reads it as any other."""
        view = model_view_of_facts(facts)
        user = "The fact sheet:\n" + json.dumps(view, ensure_ascii=False, indent=1) + "\n\nThe template's sentences:\n" + "\n".join(template)
        return self._draft("explain_laminate", LAMINATE_SYSTEM, user, view, template)

    def _read(self, feature: str, system: str, view: dict[str, Any], schema: dict[str, Any], max_tokens: int) -> Reading:
        """The model's answer to a view, as JSON in the schema asked for and not yet judged; none, with the reason, when it gave none."""
        text, reason, call = self._ask(feature, system, json.dumps(view, ensure_ascii=False, indent=1), schema=schema, max_tokens=max_tokens)
        if text is None:
            return Reading(None, "template", None, (reason or "the model gave no answer").replace("; the template's prose stands", ""), call=call)
        try:
            raw = json.loads(text)
        except json.JSONDecodeError:
            return Reading(None, "template", None, "the model's answer was not the JSON asked for", call=call)
        if not isinstance(raw, dict):
            return Reading(None, "template", None, "the model's answer was not the JSON asked for", call=call)
        return Reading(raw, self.name, self.model_for(feature), call=call)

    def propose(self, view: dict[str, Any], schema: dict[str, Any] | None = None, system: str = "") -> Reading:
        """The model's reading of a message (ADR-0088): proposals in the fixed schema, which the source guard then reads. `view` is what the
        model may see: the message, the rows and conditions on offer, and the filled rows with no name, note or source (R-11). A plate
        passes its own schema and instructions, the rows' with its supports and loads added (ADR-0101)."""
        return self._read("propose_changes", PROPOSE_SYSTEM + system, view, schema or PROPOSAL_SCHEMA, PROPOSE_MAX_TOKENS)

    def read_question(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading:
        """The model's reading of a question about a result (ADR-0100), in a schema of names on offer and whole numbers, which the guard
        then reads. `view` is what the model may see: the message, the quantities, plies and regions on offer; never a result."""
        return self._read("read_question", QUESTION_SYSTEM, view, schema, QUESTION_MAX_TOKENS)

    def answer_question(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading:
        """The model's answer to a question about a result (ADR-0102), as JSON in the schema asked for and not yet judged: the number guard
        reads its text. `view` is what the model may see: the question, the result's fact sheet and the theory sections found."""
        return self._read("answer_question", ANSWER_SYSTEM, view, schema, ANSWER_MAX_TOKENS)

    def answer_general(self, view: dict[str, Any], schema: dict[str, Any]) -> Reading:
        """The model's answer to a question asked in the FEA section before a setup (ADR-0124), as JSON in the schema asked for and not
        yet judged. `view` is the question, the theory sections found and the kinds of work offered. Billed as `answer_question`, the
        one feature for questions answered from the theory pages (ADR-0120)."""
        return self._read("answer_question", GENERAL_SYSTEM, view, schema, ANSWER_MAX_TOKENS)

    def read_statement(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        """The reading of a plate or laminate problem stated in words (ADR-0232), as JSON in the schema asked for and not yet judged: the
        reader's checks hold it to the words. `view` is the statement, and with a reading that was refused, that reading and the
        reasons. `system` is the reader's own words. Billed as `read_question`, as `targets` is: a reading, not a plan, so it asks the
        assistant's model where the planning calls ask another (ADR-0225 amendment 3)."""
        return self._read("read_question", system, view, schema, PLAN_MAX_TOKENS)

    def plan(self, view: dict[str, Any], schema: dict[str, Any], system: str | None = None) -> Reading:
        """The model's plan for a sentence (ADR-0144), as JSON in the schema asked for and not yet judged: the planner's checks read it.
        `view` is what the model may see: the sentence, the setup as `read_setup` reads it, the rows and the tools on offer; with a plan
        it gave that was refused, that plan and the reasons. Never a name, a note, an email or another project (R-11). A wing's or a
        repair's plan, a part's and a first draft pass their own instructions (their agents' files, ADR-0185) and their own views."""
        return self._read("plan_steps", system or PLAN_SYSTEM, view, schema, PLAN_MAX_TOKENS)

    def stages(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        """The orchestrator's answer (ADR-0191), as JSON in the schema asked for and not yet judged: a list of stages for a sentence, or
        what the next stage carries once an earlier one has ended; the orchestrator's checks read it. `view` is what the model may see:
        the sentence, the kind of project, the agents on offer with their tools, and the facts of the stages that ended. Never a name,
        a note, an email or another project (R-11). `system` is the orchestrator's file's words for the call."""
        return self._read("plan_stages", system, view, schema, STAGES_MAX_TOKENS)

    def report(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        """The Report agent's words for a report (ADR-0192), as JSON in the schema asked for and not yet judged: the report's checks read
        it. `view` is what the model may see: the record of the project's runs as facts by id, the verdict and the limits in the product's
        sentences, and the theory sections on offer. Never a name, a note, an email or another project (R-11). `system` is the Report
        agent's file's words for its call."""
        return self._read("write_report", system, view, schema, REPORT_MAX_TOKENS)

    def targets(self, view: dict[str, Any], schema: dict[str, Any], system: str) -> Reading:
        """The Verification agent's reading of a sentence (ADR-0221), as JSON in the schema asked for and not yet judged: which values
        of a result the engineer states a target for, each by name and place from those on offer and by quotes of the sentence, or a
        question back; the agent's checks read it and take every number from the quotes. `view` is what the model may see: the sentence,
        the ids and places of the result's walls, points read and supports, and the values on offer. Never a value of the result, a
        name, a note, an email or another project (R-11). `system` is the agent's file's words for its call. Billed as
        `read_question`: the reading of what an engineer asks (ADR-0120), as `answer_general` is billed as `answer_question`."""
        return self._read("read_question", system, view, schema, TARGETS_MAX_TOKENS)

    def choose_tools(self, view: dict[str, Any]) -> Reading:
        """The model's choice among the tools on offer (ADR-0094, part 8), in a schema that holds their names and nothing else. `view` is
        what the model may see: the message, each tool's name and description, and the names of those already done."""
        names = [str(tool["name"]) for tool in view.get("tools", [])]
        return self._read("choose_tools", TOOL_CHOICE_SYSTEM, view, tool_choice_schema(names), TOOL_CHOICE_MAX_TOKENS)


def _client_with(key: str) -> Any:
    """The provider's client asking with `key`, loaded at its first call as the site's own is."""
    import anthropic

    return anthropic.Anthropic(api_key=key)


def assistant_for(provider: str | None, model: str | None, fast: Iterable[str] = (), models: Mapping[str, str] | None = None,
                  key: str | None = None) -> Assistant:
    """The writer the settings name: the template when the assistant is off; `fast`, the features whose calls ask for fast mode;
    `models`, the features asked of another model than `model`; `key`, a credential of its own in place of the environment's."""
    if provider is None:
        return TemplateAssistant()
    if provider == PROVIDER_ANTHROPIC:
        return ClaudeAssistant(model or "", client_factory=None if key is None else lambda: _client_with(key), fast=fast, models=models)
    raise ValueError(f"unknown assistant provider {provider!r}")
