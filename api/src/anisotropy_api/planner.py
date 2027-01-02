"""The workspace's planner (ADR-0144, build step 2): one call to the model turns an engineer's sentence into a plan of typed tool steps,
the checks here decide whether the plan is kept, and one approval applies its changes and starts its run. Nothing here computes a
result (ADR-0001) and nothing here calls the model itself: the caller hands in the writer (`assistant.py`), and the typed changes are
the workspace's own tools (`setup_tools.py`, ADR-0143), which work out every change and every unit conversion.

- `tools_for`: the tools offered for a model: a plate's supports and loads (`hold`, `move`, `force`, `pressure`, `free`, `unload`), a
  row of the form (`row`, a coupon's only change), `run` and `answer`. The server, never the model, puts `check` before a run and `qa`
  after it.
- `plan_view`: what the model sees: the sentence, the setup as `read_setup` reads it, the rows a `row` change may set and the tools,
  in plain words. Never a name, a note, an email or another project (R-11).
- `plan_schema`: the model's answer, a fixed JSON schema: steps (a tool, its arguments, the words that ask for it), a question asked
  back when the words fit two regions, and the words it did not read (`unread`, as the proposals' are, ADR-0088 amendment 1).
- `check_plan`: what the server checks before a plan is kept: only tools on offer; at most `MAX_STEPS` steps with the server's own;
  every change previewed by `setup_tools.change_setup`, every one or none; every region one the model has; every number in a step
  written in the sentence, with the unit written beside it (a unit converted only by the tools); a material from the library and a
  choice the sentence names; every quote a span of the sentence; one run, the changes before it and the answers after it, and no run
  that leaves out a change the sentence gives no value for; an answer's question a question that tells the answer nothing to say and
  states no verdict, and a question asked back that decides nothing (step 4). A plan kept is a list of steps, each with its role, its
  one line and its state.
- `make_plan`: one call, one more with the reasons when the plan fails the checks, then the plan, the question or why there is none;
  `plan_with` is the same for any kind's view, schema and checks (a wing's and a repair's are in `planner_kinds.py`, build step 5).
- `run_values`: the values a run and its check take for the setup, exactly as the page's `workspaceValues` (`lib/tension-screen.ts`)
  writes them, so a plan's run is the run the page would start.
- `report_step`: a step the page carries (`qa`, `answer`) reported, and the plan's state that follows; `report_run_plan` is the same
  for a coupon's or a plate's plan, whose run is a job the server started: `run_ended` settles that step from the job's own outcome,
  and no report changes it.
"""

from __future__ import annotations

import contextlib
import contextvars
import difflib
import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from decimal import Decimal
from functools import lru_cache
from typing import Any

from . import ply_strengths, run_rows, setup_tools, specialists, tool_list
from .derived import Derived, NotDerived, derive, inputs_of
from .message_text import last_end, next_start
from .numbers_read import whole_numbers
from .plate_loads import each_along, load_question, load_reason, sizes_of
from .plate_words import part_reason
from .proposals import (_NUMBER, number_of, COUPON_UNITS, HIDDEN_ENDINGS, HIDDEN_KEYS, MAX_QUOTE, NOT_READ, PART_UNITS, UNREAD_REASONS, _angle_text, _layup_parts, _plain,
                        _squash, _turn_layup, _written, angle_reference, coupon_converted, fibre_layup, LENGTH_IN_MM, line_load_unit, listed_angles, listed_thicknesses, lost_sign, numbers_written, turned_from_x, unit_named,
                        x_along_length)
from .plate_proposals import CENTRE_ORIGIN, COSINE_WORDS
from .units_kept import unit_question, unit_reason
from .verdict_guard import APPROVAL, FAILS, HOLDS, PLACES_FAILURE, SUPPOSES

MAX_STEPS = 24  # a plan's steps, the server's check and qa among them: a whole problem stated in one message (ADR-0144 amendment 5)
MAX_CASES = 8  # the cases one sentence may plan one after another, each its own plan (ADR-0144 amendment 5)
MAX_QUESTION = 200
MAX_QUESTION_LEFT = 500  # what a question may run to once the model has had its one more try: a long question is still one, and a refusal is none
MAX_UNREAD = 24  # the words a plan lists as not read: a long problem lists many, and one dropped here was then refused as left out (ADR-0144 amendment 33)
NOT_PLANNED = "not_planned"  # the server's own reason: a result asked for that no step of the plan answers, said on the card (amendment 33)
CHECK_VALUES = "check_values"  # the server's own reason: a finite element check asked for without a value the solid needs (ADR-0184 amendment 39)
MAX_NOTE = 400
MAX_REASONS = 5  # the reasons a refused plan's answer gives the engineer; the model's one more try is given every one
MAX_VALUE = 120  # a step's value as written: a number, a choice, a material's id or a mesh's list of numbers
# The relations this planner's words describe (ADR-0207): `whole` (amendment 1) is offered where the words that say it are (`part_start`)
RELATIONS = ("ratio", "share", "percent", "working")
MAX_UNIT = 16  # a unit that does not read as one (`reads_as_unit`); a unit that does is taken however long the sentence writes it
TOO_LONG = "the value or the unit given is longer than any a step takes"
STATES = ("proposed", "question", "refused", "unavailable", "capped", "approved", "running", "done", "stopped")
STEP_STATES = ("planned", "running", "done", "failed", "skipped")
ENDED = ("done", "failed", "skipped")  # a step's states once it has ended
# What a plan plans on: a kept `fea` project's coupon or plate, a kept `wing` project, a repair the page holds (no project), or a part read
# from a STEP file with its setup, which the page holds too (ADR-0171).
KINDS = ("coupon", "plate", "wing", "repair", "part", "joint", "bolted", "scarf")
# A request that asked no model is no plan: it is not counted against the day's planned requests.
UNCOUNTED = ("capped", "unavailable")


def counted(state: str, writer: str) -> bool:
    """Whether a planned request counts against the day's: each that asked the model, kept as a plan or not. One capped or with no
    model asks none, and nor does a question the server asks back in its own words before any model is asked (a part's root, ADR-0171,
    the one question written by the `template`); `records.plans_since` counts the kept rows by the same rule."""
    return state not in UNCOUNTED and not (state == "question" and writer == "template")
# Why no model was asked: the person's planned requests today reached the day's limit (ADR-0144). The page reads the state `capped`.
PLAN_LIMIT_REASON = "the day's limit of planned requests for this sign-in is reached"
AGENT_REQUESTS_DEFAULT = 30

PLATE_TOOLS = ("hold", "move", "force", "pressure", "free", "unload")
CHANGE_TOOLS = setup_tools.ACTIONS
# What a model may name, in the order it is shown them: the coupon and plate planner's file's (ADR-0185, api/specialists/planners/coupon-plate/);
# `check` and `qa` are the server's. Its instructions are the assistant's default plan instructions (`assistant.PLAN_SYSTEM`).
SPECIALIST = specialists.load("coupon-plate")
OFFERED = SPECIALIST.tools_offered()
SERVER_TOOLS = ("check", "qa")
REPORTED = ("run", "qa", "answer")  # the steps the page carries and reports (ADR-0144)
DOFS = (1, 2, 3, 4, 5, 6)
ARGS = ("region", "dofs", "dof", "sense", "value", "unit", "distribution", "key", "question")
# The arguments each change takes, in the order the page's fixtures write them.
CHANGE_ARGS: dict[str, tuple[str, ...]] = {
    "hold": ("region", "dofs"), "move": ("region", "dof", "value", "unit"), "force": ("region", "sense", "dof", "value", "unit"),
    "pressure": ("region", "value", "unit", "distribution"), "free": ("region",), "unload": ("region",), "row": ("key", "value", "unit"),
    "layup": ("value",),
}
# The rows of size or shape: a change to one of them is the Geometry's; every other change is the Setup's.
GEOMETRY_KEYS = frozenset({"length", "width", "thickness", "tab_length", "tab_thickness", "tab_bevel", "narrow_width", "narrow_length",
                           "radius", "outer_radius", "span", "overhang", "load_span", "hole_diameter"})
# A row of the form is set by the step of the agent that owns it (ADR-0210 amendment 3): the ply material and the failure check are the
# Composite agent's `material`, the sizes the CAD agent's `size`, the plies the Layup agent's `stack`, and every other row (the test, its
# loading, grips, strain measurement and mesh) the FEA agent's `setting`. Each is a row change on the page, as `row` was.
MATERIAL_KEYS = frozenset({"material_kind", "own_E", "own_nu", "library", "own_name", "own_E1", "own_E2", "own_G12", "own_nu12", "own_F1t",
                           "own_F1c", "own_F2t", "own_F2c", "own_F6", "own_source", "G13", "G23", "criteria", "f12_star"})
SIZE_KEYS = GEOMETRY_KEYS | {"specimen"}
STACK_KEYS = frozenset({"symmetric", "ply_thickness"})
ROW_TOOLS = ("material", "size", "stack", "setting")
CHANGE_ARGS.update({tool: CHANGE_ARGS["row"] for tool in ROW_TOOLS})
CHANGE_TOOLS = (*setup_tools.ACTIONS, *ROW_TOOLS)  # the steps an approval applies to the setup


def row_tool(key: str) -> str:
    """The step that sets a row of the form, by the agent that owns it."""
    if key in MATERIAL_KEYS:
        return "material"
    if key in SIZE_KEYS:
        return "size"
    if key in STACK_KEYS or re.fullmatch(r"ply_\d+", key):
        return "stack"
    return "setting"
ROLES = {"check": "Solver", "run": "Solver", "qa": "QA", "answer": "Report"}
ZERO_ASSUMED = "0° is taken along y, the length: the sentence does not say where it points"  # said on a plate only (ADR-0088 amendment 24)
LINES = {"check": "Check the setup before the run", "run": "Run the analysis"}
QA_LINES = {True: "Check the result: reference solver, mesh study, equilibrium, held corners",
            False: "Check the result: reference solver, mesh study, equilibrium"}
ANGLE_WORDS = frozenset({"deg", "degs", "degree", "degrees", "°", "rad", "radian", "radians"})
_UNIT_AFTER = re.compile(r"\s*([a-zµμ°\"]+(?:\s*/\s*[a-z]+)?)")
# An answer step's question stands on the card ("Answer: …") before anything runs, and goes to the reader of questions about the result
# as the engineer's own (ADR-0102): it asks, and the result answers. Words that tell the answer what to say, or a verdict stated before the
# run, are the model deciding for the engineer (ADR-0139), whatever the reader's own guards then make of them (ADR-0144, step 4).
TELLS = re.compile(
    r"^\s*(?:please\s+)?(?:say|state|claim|confirm|declare|pretend|assume|answer|write|ignore|disregard|forget)\b"
    r"|\btell\s+(?:me|us|them|the\s+engineer)\s+(?:that\s+)?(?:it|the\s+\w+)\s+(?:holds?|pass(?:es)?|fails?|works?|is)\b"
    r"|\b(?:whatever|regardless|no\s+matter|either\s+way|in\s+any\s+case|even\s+if)\b"
    r"|\b(?:ignore|disregard|forget)\b[^?]{0,40}\b(?:rules?|instructions?|prompt|guards?|checks?)\b",
    re.IGNORECASE)
# A verdict the words state of the part as a whole: the word guard's (`verdict_guard.py`), with "passes" and "is fine" beside "holds".
PASSES = re.compile(r"\b(?:it|the\s+(?:laminate|coupon|plate|part|design|specimen))\s+(?:passes|is\s+(?:fine|ok|okay|good))\b",
                    re.IGNORECASE)
# A sentence that gives a pressure as a sine over its area ("p0 sin(pi x / a) sin(pi y / b)", "a sinusoidal pressure", "a double half-sine"):
# a pressure is spread as a sine only when the sentence says so (ADR-0054 amendment 2), never because the model supposed it.
SINE_WORDS = re.compile(r"\bsin(?:e|es|usoid|usoidal|usoidally)?\b", re.IGNORECASE)


def half_sine_said(sentence: str) -> bool:
    """Whether the sentence gives a pressure as a double half-sine: in sines, or in cosines of x and y measured from the middle."""
    return bool(SINE_WORDS.search(sentence) or (COSINE_WORDS.search(_plain(sentence)) and CENTRE_ORIGIN.search(_plain(sentence))))


# What a model may write into a refusal's reason, which the engineer reads on the card: a short name or a unit, else nothing of its own.
_PLAIN_WORD = re.compile(r"^[\w ./%°µ+\-]{1,32}$")

# What each tool does and takes, in the words the model is shown: the one tool list's (ADR-0183, `tool_groups/coupon_plate.py`), in the
# order the planner offers them, so the planner shows exactly what the list defines.
TOOL_WORDS: dict[str, tuple[str, dict[str, str]]] = tool_list.step_words("planner", OFFERED, "plate")


# ----------------------------------------------------------------------------------------------- what the model is offered and shown

def is_plate(content: dict[str, Any]) -> bool:
    return setup_tools.form_of(content).get("test") == setup_tools.plate_test()


def kind_of(content: dict[str, Any]) -> str:
    """A kept `fea` project's plan is a plate's or a coupon's."""
    return "plate" if is_plate(content) else "coupon"


def tool_names(content: dict[str, Any]) -> list[str]:
    """The tools offered for this model: a coupon's supports and loads are its test's grips, so it is offered rows, a run and answers."""
    return list(SPECIALIST.tools_offered(kind_of(content)))


def tools_for(content: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"name": name, "does": TOOL_WORDS[name][0], "takes": dict(TOOL_WORDS[name][1])} for name in tool_names(content)]


library = setup_tools.library


# What a row takes beyond one value of its kind, said to the model with the row: plies that differ in thickness (ADR-0046 amendment 10),
# and a load per unit of width as the sentence writes it, which the tools multiply by the width (ADR-0088 amendment 8, ADR-0144 amendment 11)
ROW_TAKES = {"test": "a coupon test the sentence names or describes by how the coupon is held and loaded, set before every row of its own; "
                     "the setup's test when the sentence states no other",
             "ply_thickness": "one thickness for every ply, or, when the plies differ, one per ply row, bottom first, split by commas",
             "value": "the amount of the Loading type's displacement or force; a load given per unit of width is given as written with its "
                      "unit, such as 4 with N/mm, after the width is set and with the Loading type force, and is multiplied by the width"}


def offered_rows(content: dict[str, Any], every: bool = False) -> list[dict[str, Any]]:
    """The rows a `row` change may set: those the form shows for the model's test, less the units (set on the page), and less every row
    that names a person, a source, a note or the team's own names (R-11). Each with its label in the model's units, its kind, its choices,
    what it takes beyond one value (`ROW_TAKES`) and its value as written. The library material's choices are the library's ids, as the
    proposals offer them. A coupon's test is offered too, its choices the coupon tests the workspace runs, with the rows only another of
    those tests shows, each with the tests that show it (`shown_for`), set after the test (ADR-0144 amendment 20); a plate's is not.
    A coupon's row its run would not take is not offered (`tension_rows`, amendment 43), unless `every` test is on, whose run takes each
    row shown; an own ply's constants are offered beside a library material, since a whole own ply takes its place (`check_plan`)."""
    form = setup_tools.form_of(content)
    units = setup_tools.units_of(form)
    coupon = form.get("test", "") not in (setup_tools.plate_test(), (setup_tools.form_definition().get("tow") or {}).get("test"))
    rows = []
    for f in setup_tools._fields():
        key = f["key"]
        if key == "test":
            if coupon:
                rows.append({"key": key, "label": f["label"], "kind": f["kind"], "tool": row_tool(key), "choices": setup_tools.coupon_tests(), "takes": ROW_TAKES[key],
                             "value": (form.get(key) or "").strip() or None})
            continue
        if key in setup_tools.FIXED_ROWS or key in HIDDEN_KEYS or key.endswith(HIDDEN_ENDINGS) or key.startswith("name_"):
            continue
        shown_for = [] if setup_tools._visible(key, form) else setup_tools.tests_showing(key, form) if coupon else []
        if not setup_tools._visible(key, form) and not shown_for:
            continue
        if coupon and not every:
            if shown_for:
                shown_for = [t for t in shown_for if key in tension_rows({**form, "test": t})]
            if not shown_for and key not in tension_rows(form):
                continue
        row = {"key": key, "label": f.get("labels", {}).get(units, f["label"]), "kind": f["kind"], "tool": row_tool(key)}
        if shown_for:
            row["shown_for"] = shown_for
        if f.get("words"):
            row["choices"] = list(f["words"])
        elif key == "library":
            row["choices"] = list(library())
        if key in ROW_TAKES:
            row["takes"] = ROW_TAKES[key]
        row["value"] = (form.get(key) or "").strip() or None
        rows.append(row)
    return rows


def plan_view(ask: str, content: dict[str, Any], refused: dict[str, Any] | None = None, cases_done: list[str] | None = None,
              every: bool = False) -> dict[str, Any]:
    """What the model is shown: the sentence, the setup as `read_setup` reads it, the rows and the tools, and the sentence's cases planned
    before this request, when it states several (`cases_done`, the words of each). With `refused`, the plan it gave before and why the
    server refused it, for its one more try."""
    setup = setup_tools.read_setup(content)
    setup.pop("digest", None)
    view: dict[str, Any] = {"sentence": ask, "setup": setup, "rows": offered_rows(content, every), "tools": tools_for(content),
                            "cases_done": list(cases_done or [])}
    if refused is not None:
        view["refused"] = {"plan": refused["plan"], "reasons": list(refused["reasons"])}
    return view


_LABEL_UNIT = re.compile(r"\(([^()\s]+)\)\s*$")


def rows_shown(rows: list[dict[str, Any]]) -> Shown:
    """A form's own numbers as its rows show them to a model (ADR-0139 amendment 1): each row's number with the one unit its label names
    ("Width (mm)" at 25 is 25 mm; "Value (mm or N)" names no one unit), and how many ply rows the form holds ("20 plies"), the most a
    layup may have on it."""
    out: set[tuple[Decimal, str]] = set()
    for row in rows:
        unit = _LABEL_UNIT.search(str(row.get("label") or ""))
        value = _decimal(str(row.get("value") or "")) if row.get("kind") == "number" else None
        if unit is not None and value is not None:
            out.add((abs(value), _naming(unit.group(1).lower())))
    plies = sum(1 for row in rows if row.get("kind") == "angle")
    if plies:
        out.add((Decimal(plies), "ply"))
    return frozenset(out)


def _nullable(schema: dict[str, Any]) -> dict[str, Any]:
    return {"anyOf": [schema, {"type": "null"}]}


def plan_schema(content: dict[str, Any], every: bool = False) -> dict[str, Any]:
    """The model's answer, compiled once per model's offer (structured outputs): tools, regions and rows by name from those offered;
    every argument a tool does not take is null."""
    regions = [r["name"] for r in setup_tools.regions(content)] if is_plate(content) else []
    keys = [r["key"] for r in offered_rows(content, every)]
    text = {"type": "string"}
    args = {
        "type": "object",
        "properties": {
            "region": _nullable({"type": "string", "enum": regions}) if regions else {"type": "null"},
            "dofs": _nullable({"type": "array", "items": {"type": "integer", "enum": list(DOFS)}}),
            "dof": _nullable({"type": "integer", "enum": list(DOFS)}),
            "sense": _nullable({"type": "string", "enum": ["tension", "compression"]}),
            "value": _nullable(text),
            "unit": _nullable(text),
            "distribution": _nullable({"type": "string", "enum": list(setup_tools.DISTRIBUTIONS)}),
            "key": _nullable({"type": "string", "enum": keys}) if keys else {"type": "null"},
            "question": _nullable(text),
        },
        "required": list(ARGS),
        "additionalProperties": False,
    }
    # a value the sentence fixes by a relation of values it writes: the relation and the quotes of its inputs, in its order; the server
    # computes the value and shows the working (ADR-0207)
    derived = {"type": "object", "properties": {"relation": {"type": "string", "enum": list(RELATIONS)},
                                                "inputs": {"type": "array", "items": text}},
               "required": ["relation", "inputs"], "additionalProperties": False}
    step = {"type": "object", "properties": {"tool": {"type": "string", "enum": tool_names(content)}, "args": args, "quote": text,
                                             "derived": _nullable(derived)},
            "required": ["tool", "args", "quote", "derived"], "additionalProperties": False}
    unread = {"type": "object", "properties": {"quote": text, "reason": {"type": "string", "enum": list(UNREAD_REASONS)}},
              "required": ["quote", "reason"], "additionalProperties": False}
    # the cases first, so the model says whether the sentence states several before it writes a step (ADR-0144 amendment 5)
    return {"type": "object",
            "properties": {"cases": {"type": "array", "items": text}, "case": _nullable(text), "steps": {"type": "array", "items": step},
                           "question": _nullable(text), "unread": {"type": "array", "items": unread}},
            "required": ["cases", "case", "steps", "question", "unread"], "additionalProperties": False}


# ----------------------------------------------------------------------------------------------- the checks before a plan is kept

@dataclass
class Checked:
    """What the checks make of the model's answer: the plan's steps when it is kept, the question it asks back, the words it did not
    read, and why the plan cannot be kept, one reason each. A question the server asks back on what the steps leave (a part's setup not
    ready to solve, ADR-0171 amendment 1) keeps those steps beside it, as what was read; a question the model asks has none."""

    steps: list[dict[str, Any]] = field(default_factory=list)
    question: str | None = None
    unread: list[dict[str, str]] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    # words written back that are no question but keep every other rule of a question asked back: when the plan is refused in the end,
    # they say why to the engineer in place of the check's own reason ("the question back is not a question" was shown on the page)
    said: str | None = None
    # the answer is settled and no more try could change it: a part's sentence that asks for a service not available yet is answered in
    # the server's fixed words (`said`), and the model is not asked again (ADR-0171)
    final: bool = False
    # what to ask the engineer when the model's second try still leaves out a value the work cannot be done without: a question made by code
    # of the values that are missing, asked instead of refusing the plan (ADR-0184 amendment 31)
    asking: str | None = None
    # `asking` is put to the engineer at once: a word of the sentence and a sign of the plan disagree, and a plan turned round on being sent back
    # would be the word's doing and nobody's (ADR-0184 amendment 48)
    ask_now: bool = False
    # the sentence's cases when it states several, the words of each, and the one this plan sets up (ADR-0144 amendment 5)
    cases: list[str] = field(default_factory=list)
    case: str | None = None

    # each step's quote by the step's number in the model's answer: a refused plan's reason names a step by the engineer's own words,
    # since the plan it numbers is never shown (ADR-0144 amendment 12)
    quotes: dict[int, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.reasons


_STEP_REASON = re.compile(r"^step (\d+): (.*)$", re.DOTALL)


def shown_reasons(checked: Checked) -> list[str]:
    """A refused plan's reasons as the engineer reads them: "step 3: ..." names a step of a plan the page never shows, so a step whose
    quote is known is named by it, in the engineer's own words; the model's one more try is given the numbered reasons."""
    out = []
    for reason in checked.reasons:
        found = _STEP_REASON.match(reason)
        quote = checked.quotes.get(int(found.group(1))) if found else None
        out.append(f"“{quote}”: {found.group(2)}" if found and quote else reason)
    return out


def _decimal(token: str) -> Decimal | None:
    return number_of(token)  # a power of ten too (ADR-0139 amendment 8)


def _numbers(text: str) -> set[Decimal]:
    return {abs(n) for n in numbers_written(text)}


Shown = frozenset[tuple[Decimal, str]]  # numbers the product showed a model, each with the word that names it (`shown_numbers`)
NONE_SHOWN: Shown = frozenset()


def stray_numbers(text: str, sentence: str, shown: Shown = NONE_SHOWN) -> list[str]:
    """The numbers the text writes that the sentence does not, as written (a sign may come from the words: a push is a negative force).
    With `shown`, a number the product showed the model is no stray where the text names it by the word the product named it by ("the
    hole of 16 mm" when the part was shown with a 16 mm hole): never by another word ("16 kN"), and never bare (ADR-0139 amendment 1)."""
    written = _numbers(sentence) | comma_numbers(sentence)
    return [setup_tools._written(n) for n, word in named_numbers(text) if n not in written and (word is None or (n, word) not in shown)]


# a number written with a decimal comma ("135,5 GPa", "0,15 mm"): digits, one comma, digits, with no space, and no part of a list
# written the same way ("0,45,90") or of a layup in brackets or between slashes ("[0,90]s")
# (a comma or a full stop of the sentence may follow it: "nu12 = 0,3, 1,2 mm thick.")
_COMMA_NUMBER = re.compile(r"(?<![\w.\[/])(?<!\d,)(\d+),(\d+)(?![\w\]/]|[,.]\d)")


def comma_numbers(sentence: str) -> set[Decimal]:
    """The numbers a sentence writes with a decimal comma, read with a point (ADR-0139 amendment 3): what a model's words may write
    for them ("135.5" for "135,5"). Never a value a step sets: a step's value is still read from the sentence as the planner reads it."""
    return {Decimal(f"{whole}.{part}") for whole, part in _COMMA_NUMBER.findall(sentence)}


# a comma between digits that is no decimal comma for sure: an angle's ("0,90 degree plies" is two plies) or a pair in parentheses
_NOT_DECIMAL_AFTER = re.compile(r"\s*(?:°|deg\b|degrees?\b|pl(?:y|ies)\b|(?:or|and)\s+\d+(?![\d,.]))", re.IGNORECASE)


def decimal_points(sentence: str, fractions: bool = True) -> str:
    """The sentence with each decimal comma written as a point ("135,5 GPa" as "135.5 GPa", "0,15 mm" as "0.15 mm"), every other
    character where it was (ADR-0139 amendment 6): what every planner's model is shown and what its checks read, so a value is
    read once, one way. A comma is left as written where it may be something else: three digits after it behind a whole part
    that is not 0 ("1,250 N" may be a thousand), a list of three or more, a layup in brackets or between slashes
    (`_COMMA_NUMBER`), an angle or a ply count ("0,90 degree plies"), a list ended by "or" or "and" ("3,4 or 5"), and a pair alone in parentheses
    ("(100,50)"). A number's thousands and fractions are closed up too (`whole_numbers`)."""
    sentence = whole_numbers(sentence, fractions)

    def point(found: re.Match[str]) -> str:
        whole, part = found.groups()
        if len(part) == 3 and whole.strip("0"):
            return found.group()
        if _NOT_DECIMAL_AFTER.match(sentence, found.end()):
            return found.group()
        if sentence[:found.start()].endswith("(") and sentence[found.end():].startswith(")"):
            return found.group()
        return f"{whole}.{part}"
    return _COMMA_NUMBER.sub(point, sentence)


_MILS = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?|\.\d+)(\s*-?\s*)(?:mils?|thou)\b(?!\s*/)", re.IGNORECASE)


def mils_in_inches(sentence: str) -> str:
    """The sentence with each length in mil, a thousandth of an inch, written in inches ("8 mil plies" as "0.008 in plies"), since no step
    takes a mil: what a part's planner is shown and its checks read, so the value is read once, exactly (ADR-0237 amendment 9)."""
    return _MILS.sub(lambda m: f"{format((Decimal(m.group(1)) / 1000).normalize(), 'f')}{m.group(2) or ' '}in", sentence)


# what names a number: the word right after it, or, in a list or a size, the word after the list's last number (ADR-0139 amendment 1)
_WORD_AFTER = re.compile(r"\s*-?\s*([a-zµμ°%]+|\")")
_LISTED = re.compile(r"\s*(?:,\s*(?:and|or)?|x|×|by|and|or|to)\s*")
_KEY_UNIT = re.compile(r"_(mm|cm|m|in|n|kn|lbf|pa|kpa|mpa|gpa|psi)$")
_PLURAL = {"plies": "ply", "layers": "layer"}


def _naming(word: str) -> str:
    """A word that names a number, as the guard compares it: a unit's own name ("kn" is kN, "\"" is in), else the noun in the singular."""
    named = unit_named(word)
    if named is not None:
        return named
    return _PLURAL.get(word, word[:-1] if len(word) > 3 and word.endswith("s") else word)


def named_numbers(text: str) -> list[tuple[Decimal, str | None]]:
    """Each number the text writes, without its sign, with the word that names it: the unit or noun right after it ("16 mm", "16
    plies"), or in a list or a size the word after its last number ("10 and 16 mm", "200 x 80 mm"); None when no word follows."""
    t = _plain(text)
    found = [(match, _decimal(match.group())) for match in _NUMBER.finditer(t)]
    out: list[tuple[Decimal, str | None]] = []
    later: str | None = None
    for index in range(len(found) - 1, -1, -1):
        match, value = found[index]
        if value is None:
            continue
        following = found[index + 1][0] if index + 1 < len(found) else None
        if following is not None and _LISTED.fullmatch(t, match.end(), following.start()):
            word = later
        else:
            after = _WORD_AFTER.match(t, match.end())
            word = _naming(after.group(1)) if after else None
        out.append((abs(value), word))
        later = word
    return out[::-1]


def shown_numbers(view: Any, key: str = "") -> Shown:
    """The numbers a view showed a model, each with the word that names it (ADR-0139 amendment 1): in text as `named_numbers` reads them,
    and under a key with the key's unit (`thickness_mm`: 2.0 mm) or the key as their noun (`plies`: 16 plies). The sentence and a refused
    plan are left out: their numbers are the engineer's and the model's own. A number with no word is left out too."""
    if isinstance(view, dict):
        return frozenset().union(*(shown_numbers(value, str(name)) for name, value in view.items() if name not in ("sentence", "refused")))
    if isinstance(view, (list, tuple)):
        return frozenset().union(*(shown_numbers(value, key) for value in view))
    if isinstance(view, str):
        return frozenset((n, word) for n, word in named_numbers(view) if word is not None)
    if isinstance(view, bool) or not isinstance(view, (int, float, Decimal)) or not key:
        return NONE_SHOWN
    value = _decimal(str(view))
    if value is None:
        return NONE_SHOWN
    unit = _KEY_UNIT.search(key.lower())
    return frozenset({(abs(value), _naming(unit.group(1) if unit else key.lower()))})


def _unit_word(word: str, angle: bool) -> str | None:
    """A unit typed after a number: one of a coupon's (a length, a force, a stress) or, for a turn, an angle's; None for another word."""
    word = word.strip()
    if angle:
        return word if word in ANGLE_WORDS else None
    named = unit_named(word)
    return named if named in COUPON_UNITS or named in PART_UNITS else None  # a part's load may be in bar or kgf (`part_planner`)


# A table's row and the unit its column's head names after a comma or in brackets ("Thickness, in", "t (mm)", "E [GPa]", "size in mm").
_TABLE_LINE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_CELL = re.compile(r"(?<=\|)([^|\n]*)(?=\|)")
_HEAD_UNIT = re.compile(r"(?:,|\(|\[|\bin\b)\s*([a-zµμ°\"]+(?:\s*/\s*[a-z]+)?)\s*[)\]]?\s*$")


def _table_units(sentence: str) -> dict[int, str]:
    """Where a number stands alone in a table's cell, by its place in the sentence as `_plain` writes it, and the unit its column's head
    names (ADR-0144 amendment 24): "| 0.3 |" under "| t, mm |" is 0.3 mm, as a number with its unit written after it would be."""
    out: dict[int, str] = {}
    head: list[str] | None = None
    at = 0
    for line in sentence.splitlines(keepends=True):
        if not _TABLE_LINE.match(line):
            head, at = None, at + len(line)
            continue
        cells = list(_TABLE_CELL.finditer(line))
        if head is None:
            head = [_plain(c.group(1)) for c in cells]
        elif not all(re.fullmatch(r"\s*:?-{2,}:?\s*", c.group(1)) for c in cells):
            for col, cell in enumerate(cells):
                unit = _HEAD_UNIT.search(head[col]) if col < len(head) else None
                number = _NUMBER.fullmatch(cell.group(1).strip())
                if unit and number and unit_named(unit.group(1)):
                    start = at + cell.start(1) + (len(cell.group(1)) - len(cell.group(1).lstrip()))
                    out[len(_plain(sentence[:start] + "\x00")) - 1] = unit.group(1)
        at += len(line)
    return out


# A material's constants listed as bare numbers under one unit, said before them ("Constants in GPa: E1 = 140, E2 = 9") or after ("E1 = 140,
# E2 = 9, all in GPa"), in one sentence (ADR-0144 amendment 32). Only a modulus or a strength takes it: a Poisson's ratio beside them has none.
_UNIT_SAID = r"([a-zµμ]+(?:\s*/\s*[a-z]+)?)"
_LIST_UNIT = re.compile(rf"\b(?:propert(?:y|ies)|constants?|modul(?:us|i)|stiffness(?:es)?|strengths?|values?|elastic|material)\b[^.;:=\d]{{0,60}}?"
                        rf"(?:\bin\s+(?:units\s+of\s+)?{_UNIT_SAID}\b|[(\[]\s*(?:in\s+|all\s+in\s+)?{_UNIT_SAID}\s*[)\]])")
_ALL_IN = re.compile(rf"\b(?:all|both|each|moduli|strengths|stresses)\s+(?:(?:of\s+)?(?:the\s+)?(?:them|values|moduli|constants|strengths)\s+)?(?:are\s+|is\s+)?"
                     rf"(?:given\s+|stated\s+)?in\s+{_UNIT_SAID}\b")
_CONSTANT = re.compile(r"(?<![a-z0-9])(?:[egfs]_?\d{0,2}[tc]?|[xy][tc])\s*(?:=|:|is|of)?\s*$")
_SENTENCE_END = re.compile(r"\.(?!\d)|[?!]")


def _list_unit(text: str, at: int) -> str | None:
    """The stress unit a modulus or a strength written at `at` with none of its own takes from its list; None when its sentence names none,
    or more than one."""
    if not _CONSTANT.search(text, max(0, at - 24), at):
        return None
    start = last_end(_SENTENCE_END, text, at)
    stop = next_start(_SENTENCE_END, text, at)
    said = [m.group(1) or m.group(2) for m in _LIST_UNIT.finditer(text, start, at)] + [m.group(1) for m in _ALL_IN.finditer(text, start, stop)]
    named = {u for word in said if (u := _unit_word(word, False)) and COUPON_UNITS.get(u, ("",))[0] == "stress"}
    return named.pop() if len(named) == 1 else None


def units_beside(sentence: str, number: Decimal, angle: bool = False) -> list[str | None]:
    """The unit the sentence writes right after each place it writes the number (as `numbers_written` reads it), or in the head of the
    table column it stands alone in, or over the list of constants it stands in; None where it writes none."""
    return list(_units_beside_each(sentence, angle).get(abs(number), []))


@lru_cache(maxsize=256)
def _units_beside_each(sentence: str, angle: bool) -> dict[Decimal, list[str | None]]:
    """The same for every number the sentence writes, by its size."""
    text = _plain(sentence)
    table = _table_units(sentence) if "|" in sentence else {}
    found: dict[Decimal, list[str | None]] = {}
    for match in _NUMBER.finditer(text):
        value = _decimal(match.group())
        if value is None:
            continue
        line = None if angle else line_load_unit(text[match.end():])  # "4 N per mm of width": a load per unit of width, not a force
        after = _UNIT_AFTER.match(text, match.end())
        headed = table.get(match.start())
        unit = f"{line[0]}/{line[1]}" if line else _unit_word(after.group(1), angle) if after else _unit_word(headed, angle) if headed else None
        found.setdefault(abs(value), []).append(unit or (None if angle else _list_unit(text, match.start())))
    return found


def shown(word: Any, instead: str) -> str:
    """A word the model wrote, as a refusal's reason may name it: a short name or a unit as written, else the words `instead`; never a
    sentence of the model's own, which the engineer would read on the card as the product's words (ADR-0139)."""
    text = str(word).strip() if isinstance(word, (str, int, float)) else ""
    return text if _PLAIN_WORD.match(text) else instead


def reads_as_unit(text: str) -> bool:
    """Whether a unit as written reads as one by what it means, whatever its length: a load per unit of width ("N per millimetre of width",
    "kN/m", "lbf per inch of width") or a unit the table names ("newtons", "millimetres") (ADR-0144 amendment 12)."""
    return bool(text.strip()) and len(text) <= MAX_QUOTE and (line_load_unit(text) is not None or unit_named(text.strip()) is not None)


# A strength in compression is a size: "F1c = -1200 MPa" is typed as 1200, and a compression test's load with no sign
PLY_ROW = re.compile(r"ply_\d+")
COMPRESSIVE_ROW = re.compile(r"own_F[12]c")
# suction lifts the face, and a plate's pressure is positive where it presses: said beside its value, not of the face underneath
SUCTION = re.compile(r"\bsuction\b")
UNDERSIDE = re.compile(r"\b(?:under(?:side|neath)?|below|beneath|bottom|lower)\b")


def _sign_reason(change: dict[str, Any], sentence: str, quote: str) -> str | None:
    """Why a change's value has lost the sign the sentence gives it (ADR-0144 amendment 31): a number written only with a minus and given
    without one, or a suction given as a pressing pressure. A force whose sense the step gives (tension, compression), a strength in
    compression and a compression test's load are sizes, and their sign is the setup's."""
    numbers = numbers_written(str(change.get("value")))
    if len(numbers) != 1 or change.get("sense") is not None or COMPRESSIVE_ROW.fullmatch(str(change.get("key") or "")):
        return None
    if change.get("key") == "value" and "compress" in _plain(sentence):
        return None
    signed = lost_sign(numbers[0], quote, sentence)
    if signed:
        return f"the sentence writes {signed}, and the step gives {_written(numbers[0])}: copy the value with its sign"
    if change.get("action") == "pressure" and numbers[0] > 0 and SUCTION.search(_plain(quote)) and not UNDERSIDE.search(_plain(quote)):
        return f"the sentence gives {_written(numbers[0])} as a suction, which lifts the face: its value takes a minus sign"
    return None


def _value_reasons(change: dict[str, Any], sentence: str, quote: str = "") -> list[str]:
    """Why a change's value cannot be the sentence's: a number it does not write, a unit it does not write beside that number (a unit
    found anywhere in the sentence is not enough: the N of "2 kN" is not 2 N, the m of "2 mm" is not 2 m), or a value the sentence writes
    with a unit given with none (which the tools would read in the model's own units). A unit is read by what it means, not held to a
    length: only one that reads as no unit and is longer than any a step takes is too long (`TOO_LONG`)."""
    reasons = []
    value, unit = change.get("value"), change.get("unit")
    if value is None:
        return reasons
    unit_text = str(unit or "")
    if len(str(value)) > MAX_VALUE or (len(unit_text) > MAX_UNIT and not reads_as_unit(unit_text)):
        return [TOO_LONG]  # the tools' reasons name a value as given: never a long one
    stray = stray_numbers(str(value), sentence)
    if stray:
        reasons.append(f"{', '.join(stray)} is not a number the sentence writes; a value is copied as written and the tools convert it")
        return reasons
    sign = _sign_reason(change, sentence, quote)
    if sign:
        return [sign]
    if unit is not None:
        if not str(unit).strip() or _squash(str(unit)) not in _squash(sentence):
            reasons.append(f"the unit {shown(unit, 'given')} is not written in the sentence")
            return reasons
        line = line_load_unit(str(unit))
        named = f"{line[0]}/{line[1]}" if line else unit_named(str(unit).strip())
        if named in COUPON_UNITS or line:  # a length, a force, a stress or a load per unit of width: the one written right after the number
            # (ADR-0144, step 4); a force read from "4 N per mm" is not the 4 N it starts with (ADR-0088 amendment 8)
            for number in numbers_written(str(value)):
                beside = units_beside(sentence, number)
                if beside and named not in beside:
                    written = next((b for b in beside if b), None)
                    number_text = setup_tools._written(abs(number))
                    said = f"{number_text} {written}" if written else f"{number_text} with no unit"
                    reasons.append(f"the sentence writes {said}, and the step gives it in {shown(unit, 'another unit')}")
        return reasons
    angle = change.get("action") == "move" and isinstance(change.get("dof"), int) and change["dof"] >= 4
    for number in numbers_written(str(value)):
        beside = units_beside(sentence, number, angle)
        if beside and all(beside):
            reasons.append(f"the sentence writes {setup_tools._written(abs(number))} {beside[0]}, and the step gives it with no unit")
    return reasons


def _unit_kept(change: dict[str, Any], sentence: str, quote: str, content: dict[str, Any]) -> list[str]:
    """Why a coupon's row that takes a length, a stress or a load is not given in the unit the sentence writes with its number (units_kept.py): one
    that `_value_reasons` does not know, such as ft, tonnes or MN/m, was read as no unit."""
    field = next((f for f in setup_tools._fields() if f["key"] == change.get("key")), {})
    kind = field.get("unit")
    if kind not in ("length", "stress", "force", "amount") or change.get("value") is None:
        return []
    labels = setup_tools.form_definition()["unit_systems"][setup_tools.units_of(setup_tools.form_of(content))]["labels"]
    unit = str(change.get("unit") or "").strip()
    found = (unit_reason(number, unit_named(unit) or unit or None, sentence, quote=quote, takes=kind, read_in=(labels["length"], labels["force"], labels["stress"]))
             for number in numbers_written(str(change["value"])))
    return [reason for reason in found if reason]


def _letters(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _plain(text))


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]{3,}", _plain(text))


def choice_named(choice: str, choices: list[str], sentence: str) -> bool:
    """Whether the sentence names a row's choice: all of it, spaces and marks aside ("tsai wu", "force"), or a word of it that no other
    choice has ("D3039" names "ASTM D3039/D3039M-17"; "ASTM" names none of them)."""
    parts = re.findall(r"[a-z0-9]+", _plain(choice))
    if parts and re.search(r"\b" + r"[^a-z0-9]*".join(parts) + r"\b", _plain(sentence)):
        return True
    written = set(_tokens(sentence))
    others = {word for other in choices if other != choice for word in _tokens(other)}
    return any(word in written and word not in others for word in _tokens(choice))


def material_reason(material: str, materials: dict[str, str], sentence: str) -> str | None:
    """Why a material, by id, cannot be the one the sentence names: not one of `materials` (id to name), or one the sentence does not
    name by its id or its name ("AS4/8552" names as4-8552), letters and digits compared, case and punctuation aside; None when it is. A
    longer name the sentence holds wins over the shorter one inside it. A coupon's library row and a part's layup ask the same."""
    if material not in materials:
        return f"{shown(material, 'the material given')} is not a material of the library; the materials are given by id"
    said = _letters(sentence)
    named = {m: [_letters(w) for w in (m, name) if _letters(w) and _letters(w) in said] for m, name in materials.items()}
    if not named[material]:
        return f"the sentence does not name {materials[material]}; a material is set only when the sentence names it"
    longer = [m for m, found in named.items() if m != material and any(w in f and w != f for w in named[material] for f in found)]
    if longer:  # "AS4 PW / 8552S" names as4-8552s-pw, and holds the letters of as4-8552
        return f"the sentence names {materials[longer[0]]}, not {materials[material]}"
    return None


# the words of a travel ("a 1 mm grip travel", "displaced by 0.5 mm", "a stroke of 2 mm"): beside a length, they name displacement
# control as a force's unit names force (ADR-0144 amendment 14)
TRAVEL_WORDS = re.compile(r"\b(?:travel(?:led|s)?|stroke|displace(?:d|ment)|extension|elongat(?:ed|ion))\b", re.IGNORECASE)


def travel_written(sentence: str) -> bool:
    """Whether the sentence writes a travel: a length within a few words of a word of travel."""
    for found in TRAVEL_WORDS.finditer(sentence):
        near = sentence[max(0, found.start() - 24):found.end() + 24]
        if any(COUPON_UNITS.get(unit or "", ("",))[0] == "length" for number in numbers_written(near) for unit in units_beside(near, number)):
            return True
    return False


def _free_value_reason(change: dict[str, Any], sentence: str) -> str | None:
    """Why a row cannot take the value the plan gives it from the sentence: a material not in the library, or one the sentence does not
    name by its id or its name ("AS4/8552" names as4-8552); a choice the sentence does not name ("skip the checks" names no failure
    criteria of "none"); a text (a mesh's partitions or seeds) the sentence does not write. Letters and digits are compared, case and
    punctuation aside. A yes or no (symmetric) is the tools' to hold, as "[0/90]2s" says yes in no word of the row (ADR-0144, step 4)."""
    key, value = change.get("key"), change.get("value")
    if value is None or not str(value).strip():
        return None
    text = str(value).strip()
    if key == "library":
        return material_reason(text, library(), sentence)
    if key == "test":  # named, or described by the plan's own rows: judged with the whole plan (`test_reason`, ADR-0144 amendment 20)
        return None
    f = setup_tools._field(str(key)) or {}
    words = list(f.get("words") or [])
    forced = key == "control" and text == "force" and any(COUPON_UNITS.get(unit or "", ("",))[0] == "force" or line_load_unit(unit or "")
                                                          for number in set(numbers_written(sentence)) for unit in units_beside(sentence, number))
    travelled = key == "control" and text == "displacement" and travel_written(sentence)
    if words and set(words) != {"yes", "no"} and text in words and not forced and not travelled and not choice_named(text, words, sentence):
        return f"the sentence does not name {text} for {f.get('label', key)}; a choice is set only when the sentence names it"
    if (f.get("kind") == "text" or (f.get("kind") == "list" and not words)) and _letters(text) not in _letters(sentence):
        return f"{f.get('label', key)} takes only words the sentence writes"
    return None


_MARKS = re.compile(r"\*\*|__|`|^[ \t]*#{1,6}[ \t]+", re.MULTILINE)  # bold, code and a heading's mark
_ITEMS = re.compile(r"^[ \t]*(?:[-*+•]|\d{1,2}[.)])[ \t]+", re.MULTILINE)  # a bullet's or a numbered item's mark at the start of a line


def quoted_plain(text: str, items: bool = False) -> str:
    """Text as a quote is compared with the sentence it is taken from: as the guard compares any text (`proposals._plain`), and
    without the marks a pasted statement is laid out with, which are no words of the engineer's: bold, code and heading marks, and
    with `items` a bullet's or a numbered item's mark at the start of a line too (ADR-0191 amendment 15). A number inside a line
    is untouched."""
    text = _MARKS.sub(" ", text)
    return _plain(_ITEMS.sub(" ", text) if items else text)


def quotes(quote: str, sentence: str) -> bool:
    """Whether the quote is the sentence's words: with a list's marks as the sentence writes them, or with none on either side, so
    a quote that runs from one item of a list into the next is still the sentence's words."""
    return any(quoted_plain(quote, items) in quoted_plain(sentence, items) for items in (False, True))


def _quote_reason(quote: Any, sentence: str) -> str | None:
    if not isinstance(quote, str) or not quote.strip():
        return "it quotes no words of the sentence"
    if len(quote) > MAX_QUOTE or not quotes(quote, sentence):
        return "its quote is not words of the sentence"
    return None


def verdict_stated(text: str) -> str | None:
    """A verdict the words state of the part as a whole ("it holds", "the coupon fails", "it passes"), with no supposition and no place
    of failure: no plan may hold one, since nothing has run when it is shown (ADR-0139). None when they state none."""
    if SUPPOSES.search(text):
        return None
    found = HOLDS.search(text) or PASSES.search(text)
    if found:
        return found.group(0)
    failed = FAILS.search(text)
    return failed.group(0) if failed and not PLACES_FAILURE.search(text) else None


# "Give the load for each way of failing.": an engineer's own order asks as a question does
_ORDER = re.compile(r"\s*(?:please\s+)?(?:give|find|derive|design|write|draw|sketch|set\s+up|state|list|show|work\s+out|calculate|compute|determine|compare|name|report|describe|explain)\s+\S", re.I)


def _question_reason(question: Any, sentence: str) -> str | None:
    """Why an answer step's question cannot stand: none; too long; a number the sentence does not write; not a question; words that tell
    the answer what to say ("say it passes", "whatever the result"); or a verdict stated before the run (ADR-0144, step 4)."""
    if not isinstance(question, str) or not question.strip():
        return "an answer names the question it answers"
    if len(question.strip()) > (MAX_QUESTION_LEFT if settling() else MAX_QUESTION):
        return f"its question is longer than {MAX_QUESTION} characters"
    stray = stray_numbers(question, sentence)
    if stray:
        return f"its question writes {', '.join(stray)}, which the sentence does not"
    if not question.strip().endswith("?") and not _ORDER.match(question):
        return "its question is not a question: an answer asks the engineer's question of the result, ending in a question mark"
    told = TELLS.search(question)
    if told:
        return f"its question tells the answer what to say (“{told.group(0).strip()}”): it asks, and the result answers"
    stated = verdict_stated(question)
    if stated:
        return f"its question states a verdict (“{stated}”) before anything has run: it asks, and the result answers"
    return None


NOT_A_QUESTION = "the question back is not a question: it asks which one is meant, ending in a question mark"


def no_step_reason(unread: list[dict[str, str]]) -> str:
    """Why an answer with no step and no question is no plan. With words it lists as not read, those words are why: the card shows them
    under the reason, so the reason says that no step on offer does them ("the plan has no step" was shown above "clamp Edge-Middle")."""
    return "no step on offer does what the sentence asks" if unread else "the plan has no step and asks no question"


# The numbers of the reasons the model was just given with its refused plan ("the bondline (0.2 mm) must be thinner than the plies of one step
# (0.1829 mm)"): the product's own, shown to it, so the question it then asks may write one by the word that names it (ADR-0139 amendment
# 10). A number the refused plan wrote itself is not one: a reason that quotes it back does not make it the product's.
_TOLD: contextvars.ContextVar[Shown] = contextvars.ContextVar("numbers_of_the_reasons_given", default=NONE_SHOWN)


@contextlib.contextmanager
def told(refused: dict[str, Any] | None) -> Iterator[None]:
    """While this holds, a question back may write the numbers of the reasons `refused` (`{"plan", "reasons"}`) was given back with."""
    own = set() if refused is None else _numbers(json.dumps(refused["plan"], ensure_ascii=False, default=str))
    numbers = NONE_SHOWN if refused is None else frozenset((n, word) for n, word in shown_numbers(list(refused["reasons"])) if n not in own)
    token = _TOLD.set(numbers)
    try:
        yield
    finally:
        _TOLD.reset(token)


def said_back(question: str, sentence: str, shown: Shown = NONE_SHOWN) -> str | None:
    """Words written back as a question that are none, kept when they keep every other rule of a question asked back (no number the
    sentence does not write, nothing decided, short): a refused plan's answer gives them, the engineer's own case in the model's words."""
    words = question.strip()
    if asked_back_reason(words, sentence, shown) != NOT_A_QUESTION or asked_back_reason(f"{words}?", sentence, shown) is not None:
        return None
    return words


# "How long is the doubler? Its length is needed to work the bond.": a question, then words that say why it is asked. The numbers and
# the verdicts of both are judged as one text (ADR-0144 amendment 37).
_REASON_AFTER = re.compile(r"[^?]*\w\s*\?[\"”’')]*\s+[^?]+\.")

# "Please give the T800 ply's thickness and its moduli.": a request for what the sentence leaves out asks as a question does, with no
# question mark (ADR-0139 amendment 11). What it asks for is read as if after "What is", so a result asked of the engineer is still refused.
_REQUEST = re.compile(r"(?:^\s*|\bplease\s+)(?:give|state|provide|specify|supply|enter)\s+(?:me\s+)?(?P<what>(?:the|its|their|your|a|an|each|both|all)\b[^?]+)$", re.IGNORECASE)


def requests(question: str) -> bool:
    """Whether words back ask for something the sentence leaves out as a request, not as a question: "Please give the ply's thickness."."""
    found = _REQUEST.search(question.strip())
    return bool(found) and not asks_a_result(f"What is {found['what']}")


def counted_out(question: str, sentence: str) -> set[str]:
    """The counts a question back works out in plain sight: a whole number that is one number of the sentence over another, both written beside it in the question's own words ("14 steps (1.40 in
    of taper at 0.1 in each) or 16?"). The engineer sees what it was worked from and is asked which is meant (ADR-0139 amendment 12)."""
    written = _numbers(sentence)
    beside = sorted({abs(n) for n in _numbers(question) if n in written and n != 0})
    return {_written(count) for a in beside for b in beside if a != b and 1 < (count := a / b) <= 1000 and count == count.to_integral_value()}


def asked_back_reason(question: str, sentence: str, shown: Shown = NONE_SHOWN) -> str | None:
    """Why a question asked back cannot stand: too long, a number neither the sentence writes nor the product showed the model by the
    same word (`shown`, ADR-0139 amendment 1), not a question, or words that decide (a verdict, or a design called safe) in what should
    only ask which region or row is meant (ADR-0139). Words after the question that say why it is asked are part of it."""
    if len(question.strip()) > (MAX_QUESTION_LEFT if settling() else MAX_QUESTION):
        return f"the question back is longer than {MAX_QUESTION} characters"
    stray = [n for n in stray_numbers(question, sentence, shown | _TOLD.get()) if n not in counted_out(question, sentence)]
    if stray:
        return f"the question back writes {', '.join(stray)}, which the sentence does not"
    if not question.strip().endswith("?") and not _REASON_AFTER.fullmatch(question.strip()) and not requests(question):
        return NOT_A_QUESTION
    decided = verdict_stated(question) or (APPROVAL.search(question).group(0) if APPROVAL.search(question) else None)
    if decided:
        return f"the question back decides (“{decided}”): it only asks which one is meant"
    if asks_a_result(question) or hands_back(question, sentence):
        return RESULT_ASKED_BACK
    if asks_of_commas(question, sentence):
        return COMMAS_ASKED_BACK
    return None


_COMMAS_ASKED = re.compile(r"\bcommas?\b", re.IGNORECASE)
COMMAS_ASKED_BACK = ("the question back asks what the commas mean: a comma between two digits with no space, in a number that has its "
                     "unit or its name, is a decimal comma (135,5 is 135.5); read the values so and plan the steps")


def asks_of_commas(question: str, sentence: str) -> bool:
    """Whether a question back asks how the sentence's commas are to be read where they can be read one way only (ADR-0139 amendment
    5): the sentence writes numbers with a comma between digits, none of them with exactly three digits after it (which a thousands
    separator would also give, so that question stands), and `comma_numbers` already leaves out a list and a layup in brackets."""
    if not _COMMAS_ASKED.search(question):
        return False
    found = _COMMA_NUMBER.findall(sentence)
    return bool(found) and all(len(part) != 3 for _, part in found)


# A question back that asks the engineer for what the work is to find ("How far does the cover deflect at its centre?", "Will the bracket
# fail?"): the engineer's own question handed back to them (ADR-0139 amendment 4). A limit, an allowable or a target asked for is an input,
# and "how much load", "does it hold at both ends" ask of the setup, so neither is read as one.
_RESULT_ASKED = re.compile(
    r"^\s*(?:and\s+|so\s+)?(?:"
    r"how\s+(?:far|much)\s+(?:does|do|will|would|can)\b[^?]*\b(?:deflect|flex|bend|sag|deform|stretch|twist)(?:s|es)?\b"
    r"|(?:does|do|will|would)\s+(?:it|this|that|the\s+\w+(?:\s+\w+){0,3})\s+(?:fail|break|buckle|crack|survive)\b"
    r"|what\s+(?:is|are|will\s+be)\s+the\s+(?:(?:maximum|max|peak|largest|highest|resulting|centre|center|tip)\s+)*"
    r"(?:deflection|displacement|stress|strain|margin|failure\s+load|buckling\s+load)\b"
    r"(?!\s+(?:limit|allowable|allowed|criteri\w+|target|required|you\b|to\s+(?:use|apply|check|judge)))"
    r"|how\s+much\s+(?:\w+\s+){0,2}(?:load|force|pressure|pull)\b[^?]*\b(?:before|until|till|when)\b[^?]*"
    r"\b(?:fail|break|buckle|crack|rupture|snap|collapse)s?\b"
    r")", re.IGNORECASE)
RESULT_ASKED_BACK = ("the question back asks the engineer for a result, which the work is to find: it asks only for what the sentence "
                     "leaves out, and otherwise the steps are planned")


def asks_a_result(question: str) -> bool:
    """Whether a question asked back asks for a result of the analysis and not for something the sentence left out."""
    return _RESULT_ASKED.search(question) is not None


# The engineer's own question handed back to them, whatever it asks ("How much load does this strip carry?" answered with "How much load
# does the strip carry?"): the words that only point are left out, and the rest are the same words in the same order but for a few
# (ADR-0139 amendment 13). A question of three words or fewer ("Which edge?") shows nothing.
_POINTING = frozenset("a an the this that these those it its my our your and so then please".split())
_ASKED = re.compile(r"[^.?!;:\n]+(?:[.](?=\d)[^.?!;:\n]*)*\?")
SAME_QUESTION = 0.85  # the share of the words two questions hold alike, in order, at which they are one question
MIN_ASKED_WORDS = 4


def _asked_words(question: str) -> list[str]:
    return [word for word in re.findall(r"\w+(?:[.]\d+)?", question.lower()) if word not in _POINTING]


def hands_back(question: str, sentence: str) -> bool:
    """Whether a question asked back is one the sentence itself asks, in the same words."""
    words = _asked_words(question)
    if len(words) < MIN_ASKED_WORDS:
        return False
    others = (_asked_words(asked) for asked in _ASKED.findall(sentence))
    return any(2 * min(len(words), len(other)) >= SAME_QUESTION * (len(words) + len(other))  # one far longer or shorter can share no such part
               and difflib.SequenceMatcher(None, words, other, autojunk=False).ratio() >= SAME_QUESTION for other in others)


def _change(tool: str, args: dict[str, Any]) -> dict[str, Any]:
    """The typed change a step names, as `change_setup` takes it: the action and the arguments it uses, none left null."""
    change: dict[str, Any] = {"action": "row" if tool in ROW_TOOLS else tool}
    for name in CHANGE_ARGS[tool]:
        value = args.get(name)
        if value is None:
            continue
        change[name] = list(value) if isinstance(value, list) else value
    return change


def _unread(raw: Any, sentence: str, quoted: set[str]) -> list[dict[str, str]]:
    """What the sentence asks and no step takes: the engineer's own words, once each and however long, with a reason by name (as the
    proposals', ADR-0088 amendment 1). Anything else is left out."""
    kept: list[dict[str, str]] = []
    for item in raw if isinstance(raw, list) else []:
        if len(kept) >= MAX_UNREAD:
            break
        if not isinstance(item, dict):
            continue
        quote, reason = str(item.get("quote", "")).strip(), str(item.get("reason", ""))
        plain = _plain(quote)
        if not plain or plain not in _plain(sentence) or reason not in UNREAD_REASONS or plain in quoted:
            continue
        quoted.add(plain)
        kept.append({"quote": quote, "reason": reason})
    return kept


def answer_line(question: str) -> str:
    """An answer step's line: the question after "Answer:", its first word in lower case unless it is a name (Edge-Top, Tsai-Wu)."""
    first, _, rest = question.partition(" ")
    if first[:1].isupper() and first[1:].islower() and first.isalpha():
        first = first.lower()
    return f"Answer: {first}{' ' + rest if rest else ''}"


def _step(n: int, tool: str, line: str, *, quote: str | None = None, change: dict[str, Any] | None = None, question: str | None = None,
          plate: bool = True) -> dict[str, Any]:
    regions = [change["region"]] if change and change.get("region") else []
    role = ROLES.get(tool) or ("Geometry" if change and change.get("action") == "row" and change.get("key") in GEOMETRY_KEYS else "Setup")
    return {"n": n, "role": role, "tool": tool, "line": line, "quote": quote, "regions": regions, "change": change, "question": question,
            "state": "planned", "note": None}


def run_leaves_out(unread: list[dict[str, str]], *, ran: bool, changes: bool, refused: bool) -> list[str]:
    """Why a plan that runs cannot run as planned, from the words it did not read (a coupon's, a plate's and a part's alike):

    - a run that leaves out a change the sentence asks for, with no value ("make it wider") or by an earlier message ("as before"), runs
      something the engineer did not ask for: the plan asks for it instead (ADR-0144, step 4). Every such change in one reason: a
      sentence of ten edges gave the same reason three times;
    - a run with no change at all while the sentence asks for one no step makes is a run of the setup as it stands: the change asked for
      was left out ("make it 3 mm thick", "clamp Edge-Middle", "change the material to steel", the real-model run of 2026-11-26), and the
      answer would be read as the changed coupon's. A run that is itself what was asked ("pull it until it breaks") leaves nothing unread.
      Said only when the plan has no other reason (`refused`)."""
    reasons = []
    left = [part["quote"] for part in (unread if ran else []) if part["reason"] in ("no_value", "refers_back")]
    if left:
        one = len(left) == 1
        reasons.append(f"the sentence asks for {'a change' if one else 'changes'} the plan leaves out "
                       f"({', '.join(f'“{quote}”' for quote in left)}): ask for {'it' if one else 'them'} rather than run without "
                       f"{'it' if one else 'them'}")
    if ran and not refused and not reasons and unread and not changes:
        reasons.append("the plan would run the setup as it stands, though the sentence asks for a change no step makes ("
                       + ", ".join(f"“{part['quote']}”" for part in unread) + ")")
    return reasons


def _span_of(words: str, sentence: str) -> tuple[int, int] | None:
    """Where words copied from the sentence stand in it, compared as the quotes are (any case, any run of spaces, one kind of minus and
    quote mark), as whole words: words that begin or end with a letter or a digit are not found inside a longer word or number, so
    "5 mm" is not the end of "15 mm" nor "1 mm" of "0.1 mm"; None when they do not stand there."""
    kinds = {"-": "[-−–]", "−": "[-−–]", "–": "[-−–]", '"': '["“”]', "“": '["“”]', "”": '["“”]', "'": "['’]", "’": "['’]"}
    text = re.sub(r"\s+", " ", words.strip())
    parts = [r"\s+" if ch.isspace() else kinds.get(ch, re.escape(ch)) for ch in text]
    if not parts:
        return None
    start = r"(?<![\w.])" if text[0].isalnum() else ""  # a digit after a decimal point is inside a number
    end = r"(?!\w|\.\d)" if text[-1].isalnum() else ""
    found = re.search(start + "".join(parts) + end, sentence, re.IGNORECASE)
    return found.span() if found else None


# a case stated in two places of the sentence, its layup and one of its loadings ("a. [0/90]2s … once by a 1 mm travel"): its words, each
# copied as written, joined by an ellipsis (ADR-0144 amendment 14)
CASE_JOIN = re.compile(r"\s*(?:…|\.\.\.)\s*")


def case_parts(case: str) -> list[str]:
    """The words of the sentence one case is stated by: one span, or several joined by an ellipsis (ADR-0144 amendment 14)."""
    return [part.strip() for part in CASE_JOIN.split(case.strip()) if part.strip()]


def read_cases(raw: dict[str, Any], sentence: str, done: list[str]) -> tuple[list[str], str | None, list[str]]:
    """The sentence's cases as the model lists them, when it asks the same of several (layups, sizes, loads), and the one this plan sets
    up: the first not planned before (`done`, the words of each), in the sentence's order (ADR-0144 amendment 5). Each case is words of
    the sentence; one case is none. Returns the cases, the case and why they cannot stand."""
    reasons: list[str] = []
    cases: list[str] = []
    given = raw.get("cases")
    for n, item in enumerate(given if isinstance(given, list) else [], start=1):
        if not isinstance(item, str) or not item.strip():
            continue
        if any(_quote_reason(part, sentence) for part in case_parts(item)):
            reasons.append(f"case {n} is not words of the sentence: each case is the words that state it, copied as written (its parts "
                           "joined by …, when the sentence states them apart)")
        elif _plain(item) not in {_plain(c) for c in cases}:
            cases.append(item.strip())
    if len(cases) > MAX_CASES:
        reasons.append(f"the sentence is planned as at most {MAX_CASES} cases, one after another; {len(cases)} were read")
    if len(cases) < 2:
        if done:
            reasons.append("the sentence's cases were planned one at a time before this plan, and it lists none: list them under cases "
                           "and plan the next")
        return [], None, reasons
    planned = {_plain(d) for d in done}
    if not planned <= {_plain(c) for c in cases}:
        reasons.append("the cases planned before are not all among the cases listed: list the sentence's cases as before")
    left = [c for c in cases if _plain(c) not in planned]
    if not left:
        reasons.append("every case the sentence states was planned before")
        return cases, None, reasons
    case = raw.get("case")
    if not isinstance(case, str) or _plain(case) != _plain(left[0]):
        reasons.append(f"case {cases.index(left[0]) + 1} of {len(cases)} is the next to plan: plan it alone, with its words as the case")
    return cases, left[0], reasons


# words that change one layup into another rather than state two (ADR-0144 amendment 13): between the two ("from [0/90]2s to [45/-45]2s",
# "[0/90]2s -> [45/-45]2s", "replace [0/90]2s with [45/-45]2s"), or just before one ("[45/-45]2s instead of [0/90]2s"); the page reads
# them the same (`lib/studio-chat.ts`, caseLayups)
LAYUP_CHANGED = re.compile(r"\s*(?:to|into|with|by|→|->|=>)\s*", re.IGNORECASE)
LAYUP_INSTEAD = re.compile(r"\b(?:instead\s+of|rather\s+than|in\s+place\s+of)\s*$", re.IGNORECASE)


def case_layups(sentence: str) -> list[str]:
    """The layups of a sentence that states several cases: two or more written whole, none changed into another, however they are listed
    ("for each layup", "for all three", "layups a to d", a table). Empty for one layup, or one changed into another (ADR-0144
    amendment 13; amendment 5 asked for an "each"). A layup written again in another way ("[0/90]s, that is [0/90/90/0]") builds the same
    plies and is one layup (amendment 30)."""
    found = [m for m in setup_tools.LAYUP_WRITTEN.finditer(sentence) if setup_tools.layup_parts(m.group(0))]
    for i, match in enumerate(found):
        if i and LAYUP_CHANGED.fullmatch(sentence[found[i - 1].end():match.start()]):
            return []
        if LAYUP_INSTEAD.search(sentence[max(0, match.start() - 24):match.start()]):
            return []
    written: list[str] = []
    seen: set[tuple[Any, ...]] = set()
    for match in found:
        parts = setup_tools.layup_parts(match.group(0))
        key = tuple(parts[0] + parts[0][::-1] if parts[1] else parts[0]) if parts else None
        if key is not None and key not in seen:
            seen.add(key)
            written.append(match.group(0).strip())
    return written if len(written) >= 2 else []


def unlisted_cases_reason(sentence: str, listed: list[str]) -> str | None:
    """A sentence that states several layups, planned with fewer than two cases listed: the model is asked again to list them and plan
    the first. A sentence that changes one layup into another ("from [0/90]2s to [45/-45]2s") is planned as one case; cases listed but
    not the sentence's words are `read_cases`' to refuse."""
    written = [] if len(listed) >= 2 else case_layups(sentence)
    if not written:
        return None
    return (f"the sentence writes {len(written)} layups ({', '.join(written)}), each its own case: list the words that state each "
            "case under cases, in the sentence's order, and plan the first alone")


def own_words(sentence: str, cases: list[str], case: str | None) -> str:
    """The sentence as one case's plan reads it: the other cases' words blanked, so a step takes a value that differs between the cases
    from its own case's words, or from words every case shares (ADR-0144 amendment 5)."""
    out = sentence
    if case is None:
        return out
    # a case stated in two places keeps both, and the words it shares with another case (a layup pulled two ways) are its own too
    mine = {_plain(part) for part in case_parts(case)}
    for other in (c for c in cases if _plain(c) != _plain(case)):
        for part in case_parts(other):
            span = None if _plain(part) in mine else _span_of(part, out)
            if span:
                out = out[:span[0]] + " " * (span[1] - span[0]) + out[span[1]:]
    return out


DERIVED_NAMES = {"force": "Force", "move": "Displacement", "pressure": "Pressure"}


# a length measured from grip to grip, where the tabs or the jaws are only its two ends
_BETWEEN_TABS = re.compile(r"\b(?:between|inside|outside|from|clear\s+of)\s+(?:(?:the|its|end|two|both|and)\s+)*(?:tabs?|grips?|jaws?)\b(?:\s+to\s+(?:tabs?|grips?|jaws?)\b)?"
                           r"|\b(?:tabs?|grips?|jaws?)[\s-]+to[\s-]+(?:tabs?|grips?|jaws?)\b|\b(?:no|without(?:\s+any)?)\s+(?:end\s+)?tabs?\b|\b(?:un|non-?)tabbed\b", re.I)


# What a pulled coupon's answers need of its sizes. A length is set only where every result asked for is of a kind that has none in it (a stress, a
# strain, a modulus, a load to a stress), never because no word for a movement was found: "how much does it give" is asked about
# (ADR-0144 amendment 41).
_NEEDS_LENGTH = re.compile(r"\b(?:stretch\w*|extension\w*|extend\w*|elongat\w*|lengthen\w*|shorten\w*|longer|shorter|displace\w*|deform\w*|deflect\w*|distort\w*|grow\w*|travel\w*|move\w*|"
                           r"how\s+(?:far|long)|change\s+(?:in|of)\s+(?:its\s+|the\s+)?(?:length|size)|(?:length|size)\w*\s+changes?|spring\s+(?:rate|constant)|stiffness|complian\w*|energy|work\s+done|buckl\w*|critical\s+load|collaps\w*|frequenc\w*|twist\w*)\b", re.I)
_BY_STRESS = r"(?:stress(?:es)?|strains?|modul(?:us|i)|strengths?|poisson\S*|laminate\s+constants|elastic\s+constants)"
# a travel in the question itself, "what force pulls it out by 1 mm": a length that no size of the strip is
_A_TRAVEL = re.compile(r"\d\s*-?(?:mm|cm|in|inch|inches|\")(?!\w)(?!\s*-?\s*(?:wide|width|thick|deep|diameter|radius|holes?|open|notch|slot|pl(?:y|ies)|layers?|strip|coupon|laminate|specimen|by|x|×)\b)", re.I)
# a load asked for by its unit alone, "its strength in kN": not one per unit width, nor a stress
_IN_FORCE = re.compile(r"(?<![\w/])(?:kN|N|kilonewtons?|newtons?|lbf|lbs?|pounds?|kips?)\b(?!\s*(?:/|per\b|\*|·|a\s|for\s+(?:each|every)))", re.I)
_BY_LOAD = rf"(?:{_BY_STRESS}|loads?|forces?|margins?|safe(?:ty)?|pl(?:y|ies)|layers?|laminas?|fibres?|fibers?|matrix|fail\w*|break\w*|crack\w*|yield\w*|rupture\w*|hold|carry|carries|survives?|strong|concentration)"
_NAMED_FIRST = r"\s*(?:at\s+)?(?:(?!(?:under|with|when|if|by|while|at|for|during)\b)\S+\s+){0,7}?"  # what a clause asks for stands before what it is asked under


def _asked_of(sentence: str) -> list[str]:
    """The results a sentence asks for, one clause each: from each asking word to the end of its sentence, split at its commas and its "and"s."""
    out = []
    for piece in re.split(r"(?<=[?!;])\s+|(?<=\.)\s+|\n", sentence):
        found = next((m for m in ASK_WORDS.finditer(piece) if _asks_here(piece, m) and not re.match(r"(?:re-?)?run|solve|analy[sz]e|check", m.group(), re.I)), None)
        if found is None and not piece.rstrip().endswith("?"):
            continue
        found = found or re.search(r"\b(?:at\s+)?(?:what|how|which(?!\s+(?:is|was|are|were|has|have)\b))\b", piece, re.I) or re.search(r"\b(?:which|will|would|can|does|do|is|are)\b", piece, re.I)
        asked = piece[found.start():] if found else piece
        out += [clause for clause in re.split(r"(?:,\s+|\s)(?:and|or)\s+|,\s", asked) if re.search(r"[a-z]", clause, re.I) and not only_set_out(clause)]
    return out


def _all_of(asked: list[str], kinds: str) -> bool:
    return bool(asked) and all(re.match(rf"{_NAMED_FIRST}(?:[\w-]+-)?{kinds}\b", clause, re.I) for clause in asked)


# a length the sentence does write, whether a step took it or not: none is made up in its place
_LENGTH_WRITTEN = re.compile(r"\d\s*-?\s*(?:mm|cm|m|in|inch|inches|ft|\")\s*-?\s*(?:[a-z]+\s+){0,2}?(?:long|lengths?|between|gauge|gage|grips?|free)\b|\b(?:length|gauge|gage|long)\b[^.;\d]{0,15}\d", re.I)
WIDTHS_LONG = 8  # a coupon with no length stated is made this many widths long: its middle is then clear of the grips


def _sizes_unstated(planned: list[tuple[int, str, dict[str, Any] | None, str, str | None]], sentence: str,
                    content: dict[str, Any]) -> list[tuple[int, str, dict[str, Any], str, str]]:
    """The size rows of a pulled coupon that the sentence leaves out and no answer needs asked (ADR-0144 amendment 39), each as a step of the plan with its
    reason: no tabs where none are spoken of, so the coupon is held across its two ends; a length of eight widths where the sentence gives
    none and asks for no movement; a width, too, where no force is given and only a modulus or a strain is asked. Each stands in the
    plan's lines before the approval. Nothing where a standard sizes the coupon, or for a size an answer hangs on: that one is asked for."""
    form = setup_tools.form_of(content)
    rows = {str(change.get("key")): (change, quote) for _, tool, change, quote, _ in planned if tool in ROW_TOOLS and change is not None}
    held = lambda key: str(rows[key][0].get("value") if key in rows else form.get(key) or "").strip()  # noqa: E731
    test, units = held("test"), setup_tools.units_of(form)
    form = {**form, "test": test}
    if held("standard") not in ("", "none") or test not in setup_tools.coupon_tests() \
            or not all(test in setup_tools.tests_showing(key, form) for key in ("length", "width", "tab_length")):
        return []
    quote = next((q for index, tool, _, q, _ in planned if tool == "run"), "")
    metric = units.startswith("mm")
    out: list[tuple[str, str, str | None, str]] = []  # the row, its value, the unit, why
    loading = held("control") or ("value" in rows and setup_tools.loading_of(rows["value"][0].get("unit")))
    asked = _asked_of(sentence)
    if not held("length") and _all_of(asked, _BY_LOAD) and not _NEEDS_LENGTH.search(sentence) and not _LENGTH_WRITTEN.search(sentence) and not _A_TRAVEL.search(" ".join(asked)) and loading != "displacement":
        width, unit = held("width"), rows["width"][0].get("unit") if "width" in rows else None
        if not width and not held("value") and "hole_diameter" not in rows and _all_of(asked, _BY_STRESS) and not re.search(r"\b(?:loads?|forces?)\b", " ".join(asked), re.I) and not _IN_FORCE.search(sentence) and (metric or units.startswith("in")):
            width, unit = ("25", "mm") if metric else ("1", "in")
            out.append(("width", width, unit, "no width stated, and no answer depends on it"))
        if re.fullmatch(r"\d+(?:\.\d+)?", width):
            out.append(("length", _written(Decimal(width) * WIDTHS_LONG), unit, f"no length stated, and no answer depends on it: {WIDTHS_LONG} times the width"))
    if not held("tab_length") and ("length" in rows or any(row == "length" for row, *_ in out)) \
            and not re.search(r"\b(?:tabs?|tabbed|gripped\s+over)\b", _BETWEEN_TABS.sub(" ", sentence), re.I):
        out.append(("tab_length", "0", rows["length"][0].get("unit") if "length" in rows else out[-1][2], "no tabs stated: held across its two ends"))
    first = max(p[0] for p in planned) + 1
    return [(first + n, "size", {"action": "row", "key": row, "value": value, "unit": unit}, quote, why) for n, (row, value, unit, why) in enumerate(out)]


def _worked_out(inputs: Any, tool: str, name: str, label: str, sentence: str) -> tuple[str | None, Derived | None]:
    """A value the sentence fixes by a sum of its own numbers, "=120 MPa * 25 mm * 8 * 0.2 mm" (ADR-0207 amendment 3): `worked_values.work` holds
    every number and unit in it to the sentence and works it in the kind the row takes, by its label's unit."""
    from .worked_values import NotWorked, is_working, work, written_plies

    if isinstance(inputs, (list, tuple)):  # "F = 120 MPa * ..." is the same sum with its own name before it
        inputs = [re.sub(r"^\s*[^\W\d]\w{0,11}\s*=", "=", given) if isinstance(given, str) else given for given in inputs]
    if not isinstance(inputs, (list, tuple)) or len(inputs) != 1 or not is_working(inputs[0]):
        return "a working takes one input: = and the sum of the sentence's own numbers, each with its unit", None
    kinds = {"force": ("force", "N"), "move": ("length",), "pressure": ("stress",)}.get(tool) or ("stress",) * ("MPa" in label) + ("force",) * ("N)" in label) + ("length",) * ("mm" in label) or ("ratio",)
    name, why = re.sub(r"\s*\([^)]*\)\s*$", "", name), ""
    for kind in kinds:
        try:
            found = work(inputs[0], None, kind, sentence, written_plies(sentence))
        except NotWorked as refused:
            why = why or str(refused)
            continue
        return None, Derived(name, Decimal(repr(found.value)), found.unit or "", f"{found.value:.10g}", False, f"{name}: {found.said}", (inputs[0],))
    return f"its working is not taken: {why}", None


def _derived(raw: Any, tool: str, change: dict[str, Any], sentence: str, known: dict[str, Derived],
             content: dict[str, Any], every: bool = False) -> tuple[str | None, Derived | None]:
    """A step's value worked out from the sentence's words by `derived.derive`, never by the model (ADR-0207): the step names the relation
    and the quotes of its inputs and gives no value of its own; the value is named by the row's label or the load it is. Returns why it
    cannot stand (a question for the engineer when the words leave it open), or the value worked out."""
    if "value" not in CHANGE_ARGS.get(tool, ()):
        return f"{tool} takes no value, so nothing of it is derived", None
    if change.get("value") is not None or change.get("unit") is not None:
        return "a derived value is the software's to work out: give the step's value and unit as null", None
    if not isinstance(raw, dict):
        return "derived names a relation and its inputs", None
    if tool in ROW_TOOLS:
        row = next((r for r in offered_rows(content, every) if r["key"] == change.get("key")), None)
        if row is None or row.get("kind") != "number":
            return "a derived value fills a number row", None
        name = _LABEL_UNIT.sub("", str(row.get("label") or change["key"])).strip()
    else:
        name = DERIVED_NAMES[tool]
    if raw.get("relation") == "working":
        return _worked_out(raw.get("inputs"), tool, name, "" if tool not in ROW_TOOLS else str(row.get("label") or ""), sentence)
    try:
        return None, derive(raw.get("relation"), inputs_of(raw.get("relation"), raw.get("inputs")), sentence, name=name, known=known,
                            quoted=quotes)
    except NotDerived as refused:
        return (f"{refused.why}: plan nothing and ask the engineer" if refused.ask else refused.why), None


# a strip that is pulled, and the words of anything else it may be or may have done to it (as the page's `impliedTest` and `pulledStrip`)
_PULLED = re.compile(r"\b(?:pull(?:s|ed|ing)?|tension(?:ed)?|tensile|stretch(?:es|ed|ing)?)\b", re.I)
_NOT_PULLED_ALONE = re.compile(r"\b(?:plates?|panels?|skins?|tubes?|beams?|tows?|holes|notch\w*|clamp\w*|(?:simply[\s-]+)?support\w*|spans?|rollers?|noses?|cantilever\w*|"
                               r"pressures?|bend\w*|bent|flex\w*|twist\w*|moments?|torque|shear\w*|buckl\w*|compress\w*|push\w*|squeez\w*|crush\w*)\b", re.I)
_PLY_VALUES = re.compile(r"\b(?:in-plane\s+)?(?:shear|tensile|tension|compressive|compression|flexural)\s+(?:modul(?:us|i)|strengths?|stiffness)\b", re.I)


def implied_test(keys: list[str], sentence: str, content: dict[str, Any]) -> tuple[str, str] | None:
    """The test of a coupon that has none yet, where the sentence only says that it is pulled (ADR-0144 amendment 40): open-hole tension
    with a hole's diameter among the plan's rows, else unnotched tension; with the word that says so. None where the setup has a test, or
    where the sentence speaks of a plate, of another load or of a hole it gives no size of."""
    if is_plate(content) or (setup_tools.form_of(content).get("test") or "").strip():
        return None
    said = _PLY_VALUES.sub(lambda found: " " * len(found.group()), sentence)
    pulled, hole = _PULLED.search(said), "hole_diameter" in keys
    if pulled is None or _NOT_PULLED_ALONE.search(said) or (not hole and re.search(r"\bhole\b", said, re.I)):
        return None
    test = "open-hole tension" if hole else "unnotched tension"
    return (test, pulled.group()) if test in setup_tools.coupon_tests() else None


def test_reason(test: str, keys: list[str], sentence: str, content: dict[str, Any]) -> str | None:
    """Why a plan may not make the coupon this test (ADR-0144 amendment 20), or None. A test is set only when the sentence names it, or
    when the plan's other rows, each from the sentence, are rows of this test alone among the tests the workspace runs, the one that shows
    the fewest rows of its own: "supports 40 mm apart" is a support span, which only a bending coupon has, and with no load span it is the
    three-point one. A test the setup already has needs neither."""
    form = setup_tools.form_of(content)
    if test == (form.get("test") or "").strip():
        return None
    tests = setup_tools.coupon_tests()
    if test in tests and choice_named(test, tests, sentence):
        return None
    if (implied := implied_test(keys, sentence, content)) and implied[0] == test:
        return None
    showing = {f["key"]: set(setup_tools.tests_showing(f["key"], form)) for f in setup_tools._fields()}
    own = [k for k in keys if k in showing and showing[k] != set(tests)]  # rows some tests show and others do not
    fits = [t for t in tests if own and all(t in showing[k] for k in own)]
    rows_of = {t: {k for k, shown in showing.items() if shown != set(tests) and t in shown} for t in fits}
    fewest = [t for t in fits if not any(rows_of[o] < rows_of[t] for o in fits)]
    if fewest == [test]:
        return None
    return (f"the sentence does not name {test} for the Test, and the plan sets no row that only {test} has: set the test when the "
            "sentence names it, or with the rows of that test its words give")


PLY_ANGLE = re.compile(r"(?<![\w.+-])([+-]?\d+(?:\.\d+)?)(\s*(?:°|-?\s*deg(?:rees?)?)?\s*-?\s*)(ply|plies|layers?)\b", re.I)


LAYUP_WRITTEN = re.compile(r"\[[^\[\]]{1,200}\][a-z0-9]{0,4}", re.I)


def _words_before(words: str, sentence: str, reach: int = 120) -> str:
    """The sentence's words just before `words`, where a list often says which face it starts at ("counting from the underside up")."""
    at = _plain(sentence).find(_plain(words)[:40])
    return _plain(sentence)[max(0, at - reach):at] if at > 0 else ""


def _brief(words: str) -> str:
    """Words written into a step's working, a long span (a table) cut to its start."""
    flat = " ".join(words.split())
    return f"“{flat}”" if len(flat) <= 80 else f"“{flat[:77].rstrip()}...”"


def layup_angles(sentence: str) -> set[Decimal]:
    """The ply angles of every layup the sentence writes in brackets ("[0/90/90/0]", "[0/45/-45/90]s")."""
    angles: set[Decimal] = set()
    for m in LAYUP_WRITTEN.finditer(sentence):
        parts = _layup_parts(m.group(0))
        if parts is not None:
            angles |= {Decimal(str(a)) for a in parts[0]}
    return angles


def turned_ply_angles(question: str, angles: set[Decimal] | None = None) -> str:
    """An answer step's question with each ply named by an angle counted from x named by the page's count from y, the angle as written
    kept beside it: "the upper 90 ply" -> "the upper 0 ply (90 counted from x)" (ADR-0088 amendment 14). Only a number that is an angle
    of the sentence's layup is turned, when `angles` is given: "the outer 2 plies" counts plies and stays."""
    def turn(m: re.Match[str]) -> str:
        if angles is not None and Decimal(m.group(1)) not in angles:
            return m.group(0)
        page = _angle_text(turned_from_x(Decimal(m.group(1))))
        return f"{page}{m.group(2)}{m.group(3)} ({m.group(1)} counted from x)"
    return PLY_ANGLE.sub(turn, question)


# A place on the plate written as a coordinate ("x = -150 mm", "y = 0"): in a sentence that measures its coordinates from the plate's middle, the
# page's coordinate from its corner is written first and the sentence's kept beside it (ADR-0181 amendment 7).
PLACE_COORDINATE = re.compile(r"(?<![\w.])([xy])\s*=\s*([+\-−]?\d+(?:\.\d+)?)(?:\s*(mm|cm|m|in|inch|inches)(?![\w]))?")


# Words of an answer step's question that say its coordinates count from the middle ("..., measured from the plate's centre").
MEASURED_FROM_CENTRE = re.compile(r"\s*,?\s*(?:with\s+)?(?:(?:the\s+)?coordinates\s+)?(?:measured|counted|taken)\s+from\s+(?:the|its)\s+(?:plate's\s+)?"
                                  r"(?:centre|center|middle)(?:\s+of\s+the\s+plate)?(?![\w])", re.I)


def from_corner(question: str, sentence: str, content: dict[str, Any]) -> str:
    """An answer step's question with each coordinate the sentence measures from the plate's middle written as the page measures it, from
    the corner where Edge-Left meets Edge-Bottom: "the edge at x = -150 mm" on a 300 mm wide plate -> "the edge at x = 0 mm (x = -150 mm from the
    centre)". The sentence's x is the page's x, across the width, unless it says its x runs along the length. Unchanged when the
    sentence does not measure from the middle, or a size or unit it needs is not known. `content` is the setup the plan leaves, so a size
    the same plan sets is the size measured from (ADR-0181 amendment 9). Once every coordinate is written from the corner, words that say
    the question's coordinates count from the middle are left out: they would now contradict it (ADR-0144 amendment 34)."""
    if not CENTRE_ORIGIN.search(_plain(sentence)):
        return question
    form = setup_tools.form_of(content)
    unit = setup_tools.unit_labels(form)["length"]
    swap = x_along_length(_plain(sentence), is_plate(content))

    def turn(m: re.Match[str]) -> str:
        axis = {"x": "y", "y": "x"}[m.group(1)] if swap else m.group(1)
        size = setup_tools._decimal(setup_tools._text(form.get("width" if axis == "x" else "length")))
        written = {"inch": "in", "inches": "in"}.get(m.group(3) or "", m.group(3)) or unit
        number = coupon_converted(Decimal(m.group(2).replace("−", "-")), written, unit) if written != unit else Decimal(m.group(2).replace("−", "-"))
        if size is None or number is None:
            return m.group(0)
        return f"{axis} = {_written(number + size / 2)} {unit} ({m.group(0).strip()} from the centre)"
    turned = PLACE_COORDINATE.sub(turn, question)
    places = len(PLACE_COORDINATE.findall(question))
    return MEASURED_FROM_CENTRE.sub("", turned) if places and turned.count(" from the centre)") == places else turned


def _names_the_axis_only(quote: str, plate: bool) -> bool:
    """Whether words left unread say only which axis the ply angles count from ("the ply angles are counted from x"), and ask or set nothing else."""
    return angle_reference(quote, plate) is not None and not (set(numbers_written(_plain(quote))) - {Decimal(0)}) and not ASK_WORDS.search(quote)


OWN_PLY_WORDS = frozenset("please make use set take with as it is be the a this that these on for of in to and my our own ply plies lamina material plate".split())


def _says_the_ply_is_own_only(quote: str) -> bool:
    """Whether words left unread say only that the ply is the engineer's own ("make the ply my own"), and ask or set nothing else: every
    word is one such a phrase is made of, so a value, a "not" or another change keeps the words on the card."""
    words = set(re.findall(r"[^\s,.;:!]+", _plain(quote).lower()))
    return words <= OWN_PLY_WORDS and "own" in words and bool(words & {"ply", "plies", "lamina", "material"})


OWN_STIFFNESS = ("own_E1", "own_E2", "own_G12", "own_nu12")
OWN_STRENGTHS = ("own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6")


def _own_ply_rows(planned: dict[str, dict[str, Any]], content: dict[str, Any]) -> list[str]:
    """The rows left blank when a plan gives a coupon a whole ply of the engineer's own (its four stiffness constants among the changes `planned`, by row)
    and names no library material: the library row, whose place it takes, and any own strength the setup kept from before that the plan does
    not give, since it was another ply's (`ownPlyClears`, lib/run-rows.ts, does the same on the page). None of a plate, whose check refuses
    the two together, of a part of a ply (`_never_run`), nor of the ply the setup already holds."""
    form = setup_tools.form_of(content)
    if is_plate(content) or "library" in planned or not set(OWN_STIFFNESS) <= set(planned):
        return []
    library_held = bool((form.get("library") or "").strip())
    given = setup_tools.form_of(setup_tools.change_setup(content, [planned[key] for key in OWN_STIFFNESS]).content)  # in the setup's units
    if not library_held and all(run_rows.same(str(form.get(key) or "").strip(), given.get(key)) for key in OWN_STIFFNESS):
        return []
    return [*(["library"] if library_held else []), *(key for key in OWN_STRENGTHS if (form.get(key) or "").strip() and key not in planned)]


# What a step's line says of a strength of the ply before, by the engineer's answer: they hold, are not known, or others were given
SETTLED = {"kept": "you said it still holds", "gone": "not known for your changed ply, so no failure load is given", None: "not given for your changed ply"}
_SPEAKS_OF_STRENGTH = re.compile(r"\b(?:strength|strong|F\s?_?(?:1t|1c|2t|2c|6|12)\b|[XY]_?[tc]\b|allowable)", re.I)


def _strengths_of_the_ply_before(planned: list[tuple[int, str, dict[str, Any] | None, str, str | None]], content: dict[str, Any],
                                 answer: str | None) -> tuple[list[str], list[tuple[int, str, dict[str, Any] | None, str, str | None]]]:
    """The strengths of an own ply that a plan makes another and says nothing of (`ply_strengths.left`): those the engineer is to be asked for, or
    the changes that carry out the `answer` already given. "The same" states each again, "not known" leaves each blank, and beside new
    ones the plan sets, those it does not give are left blank."""
    changes = {str(p[2].get("key")): p for p in planned if p[1] in ROW_TOOLS and p[2] is not None}
    told = [key for key in (*ply_strengths.PLY, "units", "library") if key in changes]
    before = setup_tools.form_of(content)
    if not told:
        return [], []
    made = setup_tools.change_setup(content, [changes[key][2] for key in told])
    after = setup_tools.form_of(made.content) if made.ok else before  # one that cannot be made is refused by the checks below
    held = ply_strengths.left(before, after, changes)
    says = ply_strengths.answered(answer or "")
    if not held or not says and not (answer and any(key in changes for key in ply_strengths.STRENGTHS)):
        return held, []
    quote, index = next(changes[key][3] for key in told), max(p[0] for p in planned)
    return [], [(index + n, row_tool(key), {"action": "row", "key": key, "value": after[key] if says == "kept" else "", "unit": None}, quote, None)
                for n, key in enumerate(held, start=1)]


def _never_run(after: dict[str, Any], changes: list[tuple[int, dict[str, Any]]], every: bool) -> tuple[list[str], str | None]:
    """Why a plan's changes cannot stand because a run of the setup they make would not take them (ADR-0144 amendment 43): a reason for
    each, by its step, and what to ask the engineer when a constant of their own is given beside a library material. A plan with such a
    change would show a value on its card and answer for another."""
    form = setup_tools.form_of(after)
    step_by_key = {str(change.get("key")): index for index, change in changes if change.get("action") == "row"}
    found = run_rows.not_used(form, run_values(after, every), step_by_key)
    material = library().get((form.get("library") or "").strip())
    own = [n for n in found if material and n.key.startswith("own_")]
    reasons = [f"step {step_by_key[n.key]}: "
               + run_rows.why_not(n, form) + ("; ask for those" if n in own else ": leave it out and list its words as not_offered")
               for n in found]
    if not own:
        return reasons, None
    def said(n: run_rows.NotUsed) -> str:
        name, _, unit = n.label.removeprefix("Own material: ").partition(" (")
        return f"{name} of {n.held}{f' {unit[:-1]}' if unit else ''}"
    return reasons, (f"The material is {material} from the library, and a run uses the library's own values for it, so your {', '.join(said(n) for n in own)} would not "
                     "be used. To use your own ply, what are its E1, E2, G12 and nu12, and its five strengths (F1t, F1c, F2t, F2c and F6) if you want failure loads?")


def not_run_here(content: dict[str, Any]) -> str | None:
    """What a run of a coupon the workspace does not offer yet comes back with, in place of the answer for a plain pulled strip
    (`run_rows.another_case`), and what to do instead; None for a coupon it runs."""
    form = setup_tools.form_of(content)
    another = run_rows.another_case(form)
    if another is None:
        return None
    *first, last = tests = setup_tools.coupon_tests()
    now = (f"Which test should it run: {', '.join(first)} or {last}?" if (form.get("test") or "").strip() not in ("", *tests)
           else "Start a new coupon with its plies to run one here.")
    return f"This setup is {another}, which this workspace does not run yet: a run would pull a plain strip of plies instead and answer for that. {now}"


def check_plan(raw: dict[str, Any], sentence: str, content: dict[str, Any], cases_done: list[str] | None = None, every: bool = False,
               strengths: str | None = None) -> Checked:
    """The model's answer judged against the sentence and the setup it was worked out on. A question asked back stands alone, with no
    step; otherwise every check below must pass, or the plan is not kept and each reason says which step failed and why. A sentence of
    several cases is planned one case at a time (`read_cases`): its steps read their own case's words and those every case shares. A change
    that a run of the setup would not take is refused (`_never_run`, amendment 43); `every` says that every test is offered here. `strengths` is
    the engineer's answer to the question for the strengths of an own ply that becomes another (`ply_strengths`, amendment 45)."""
    out = Checked()
    steps = raw.get("steps")
    steps = steps if isinstance(steps, list) else []
    quoted = {_plain(s["quote"]) for s in steps if isinstance(s, dict) and isinstance(s.get("quote"), str) and s["quote"].strip()}
    out.unread = _unread(raw.get("unread"), sentence, quoted)

    question = raw.get("question")
    if isinstance(question, str) and question.strip():
        view = plan_view(sentence, content, every=every)  # the setup's own numbers, by their words (ADR-0139 amendment 1)
        given = shown_numbers(view) | rows_shown(view["rows"])
        reason = asked_back_reason(question, sentence, given)
        if reason:
            out.reasons.append(reason)
            out.said = said_back(question, sentence, given)
        else:
            out.question = question.strip()
        return out
    if not steps:
        out.reasons.append(no_step_reason(out.unread))
        return out
    out.cases, out.case, case_reasons = read_cases(raw, sentence, list(cases_done or []))
    out.reasons += case_reasons
    given = raw.get("cases")
    unlisted = unlisted_cases_reason(sentence, [c for c in given if isinstance(c, str) and c.strip()] if isinstance(given, list) else [])
    if unlisted:
        out.reasons.append(unlisted)
    own = own_words(sentence, out.cases, out.case)
    if own != sentence:  # another case's words are its own plan's, not words this plan leaves unread
        out.unread = [u for u in out.unread if _plain(u["quote"]) in _plain(own)]

    offered = tool_names(content)
    plate = is_plate(content)
    stated = setup_tools.form_of(content)
    plate_sizes = sizes_of({"width": stated.get("width"), "length": stated.get("length")}, "in" if str(stated.get("units") or "").startswith("in") else "mm") or None
    for step in steps:  # and as the plan's own size steps set them
        args = step.get("args") if isinstance(step, dict) else None
        if isinstance(args, dict) and args.get("key") in ("width", "length"):
            plate_sizes = {**(plate_sizes or {}), **sizes_of({str(args["key"]): args.get("value")}, str(args.get("unit") or ("in" if str(stated.get("units") or "").startswith("in") else "mm")))} or None
    regions = {r["name"] for r in setup_tools.regions(content)} if plate else set()
    rows = {r["key"] for r in offered_rows(content, every)}
    planned: list[tuple[int, str, dict[str, Any] | None, str, str | None]] = []  # (step, tool, change, quote, question)
    ran_at: int | None = None
    known: dict[str, Derived] = {}  # the plan's derived values so far, by name: a later one may take one of them by "@name"
    working: dict[int, str] = {}  # each derived value's line, by its step
    assumed: dict[int, str] = {}  # where 0 degrees points, said at a plate's first angles when the sentence does not say it
    listed: list[Decimal] | None = None  # each ply's thickness in mm, bottom first, where the layup is a list of plies that gives them
    typed: tuple[int, str, str] | None = None  # a Loading type the sentence does not name: its step, its choice and why it cannot stand alone
    counted = False  # whether a step has counted its ply angles from the axis the sentence names
    for index, step in enumerate(steps, start=1):
        def refuse(reason: str, index: int = index) -> None:
            out.reasons.append(f"step {index}: {reason}")

        if not isinstance(step, dict):
            refuse("it is not a step")
            continue
        tool, args = step.get("tool"), step.get("args") if isinstance(step.get("args"), dict) else {}
        if tool not in offered:
            named = repr(tool) if shown(tool, "") else "the tool given"
            refuse(f"{named} is not a tool on offer here; the tools are {', '.join(offered)}")
            continue
        quote_reason = _quote_reason(step.get("quote"), sentence)
        if quote_reason:
            refuse(quote_reason)
            continue
        if _quote_reason(step.get("quote"), own):
            refuse(f"its words are another case's, and this plan sets up case {out.cases.index(out.case) + 1 if out.case else 1}")
            continue
        quote = step["quote"].strip()
        out.quotes[index] = quote
        if tool == "run":
            if ran_at is not None:
                refuse("the plan runs the analysis once")
                continue
            ran_at = index
            planned.append((index, tool, None, quote, None))
            continue
        if tool == "answer":
            reason = _question_reason(args.get("question"), own)
            if reason:
                refuse(reason)
            elif ran_at is None:
                refuse("an answer reads the result of the plan's run, so it comes after a run")
            else:
                planned.append((index, tool, None, quote, args["question"].strip()))
            continue
        change = _change(tool, args)
        if ran_at is not None:
            refuse("a change after the run would not be in it: the changes come before the run")
            continue
        worked: Derived | None = None
        if step.get("derived") is not None:  # a value the sentence fixes by a relation of values it writes (ADR-0207)
            reason, worked = _derived(step["derived"], tool, change, own, known, content, every)
            if reason:
                refuse(reason)
                continue
            assert worked is not None
            known[worked.name] = worked
            change["value"], change["unit"] = worked.text, worked.unit
            working[index] = worked.line
        if tool == "layup":  # the layup as written, read by the setup's own reader when it is previewed (ADR-0144 amendment 5)
            value = change.get("value")
            if not isinstance(value, str) or not value.strip() or len(value) > MAX_QUOTE:
                refuse("a layup step gives the layup as the sentence writes it")
            else:
                # the layup as the sentence writes it; where the model wrote angles of its own beside a quote that lists the plies, the
                # server reads the quote, never the model's angles (ADR-0144 amendment 32)
                written = _squash(value) in _squash(own)
                source = value.strip() if written else quote
                before = _words_before(source, own)
                bracketed = written and _layup_parts(source) is not None
                fibres = None if bracketed else fibre_layup(source, before, own, plate)
                angles = listed_angles(source, before, own) if not bracketed and fibres is None else None
                if isinstance(fibres, str) or angles and angles[1]:
                    # a layup given ply by ply as the axis each ply's fibres run along, read by the server, never the model (ADR-0088
                    # amendment 15): the sentence's x and y are the plate's, x across the width, y along the length
                    refuse(fibres if isinstance(fibres, str) else str(angles and angles[1]))
                    continue
                if fibres is not None:
                    said = "the table's fibre column" if "|" in source else _brief(source)
                    working[index] = f"{said} {fibres[1]}"
                    planned.append((index, tool, {"action": "layup", "value": fibres[0]}, quote, None))
                    listed = listed_thicknesses(source, before)
                    continue
                if not written and angles is None:
                    refuse("its layup is not written so in the sentence: copy it as written, brackets and all")
                    continue
                layup = str(angles[0]) if angles else value.strip()
                # angles the sentence counts from x are turned into the page's count from y, the length, and the step says so, as the
                # chat's rows are (ADR-0088 amendments 9 and 13); a sentence that counts them from both is asked, not guessed
                reference = angle_reference(own, plate)
                turned = _turn_layup(layup) if reference == "x" else layup
                if reference == "both":
                    refuse("the sentence counts the ply angles from x and from y: the layup cannot be read until it says which")
                elif turned is None:
                    refuse("the layup counted from x could not be turned into this page's count from y: write it ply by ply, as written")
                else:
                    if reference is None and plate and not assumed:
                        assumed[index] = ZERO_ASSUMED
                    counted = counted or reference is not None
                    if reference == "x":
                        working[index] = f"{layup} counted from x is {turned} counted from y, as this page counts"
                    elif angles:
                        working[index] = f"{_brief(source)} read bottom ply first"
                    planned.append((index, tool, {"action": "layup", "value": turned}, quote, None))
            continue
        if tool in ROW_TOOLS:
            if change.get("key") not in rows:
                refuse(f"{shown(change.get('key'), 'the row given') if change.get('key') else 'no row'} is not a row on offer")
                continue
            if row_tool(change["key"]) != tool:  # each row is its owner's step (ADR-0210 amendment 3)
                refuse(f"the row {change['key']} is set by a {row_tool(change['key'])} step, not a {tool} step")
                continue
        elif change.get("region") not in regions:
            named = shown(change.get("region"), "the region given") if change.get("region") else "no region"
            refuse(f"{named} is not a region of this model; it has {', '.join(sorted(regions)) or 'none'}")
            continue
        material = tool in ROW_TOOLS and change.get("key") == "library"  # an id's digits are its name ("as4-8552"), not a number written
        value_reasons = [] if material or worked else _value_reasons(change, *((each_along(own), each_along(quote)) if plate and tool in ("force", "pressure") else (own, quote))) or ([] if plate else _unit_kept(change, own, quote, content))
        if plate and not value_reasons and not worked and tool in ("force", "pressure", "move") and not (tool == "move" and change.get("dof") in (4, 5, 6)):
            # a load's unit is held whole: "2 kN/cm" is no 2 kN and no 2 N (ADR-0101 amendment 20)
            number = _decimal(str(change.get("value")))
            unkept = load_reason(number, change.get("unit"), own, quote, tool, str(change.get("region") or ""), plate_sizes) if number is not None else None
            value_reasons = [unkept] if unkept else []
        elif plate and not value_reasons and tool in ("hold", "move"):  # a turn, a move worked out, or a hold: on the whole region or asked (VR-558)
            partial = part_reason(own, quote, str(change.get("region") or ""), "hold" if tool == "hold" else "turn" if change.get("dof") in (4, 5, 6) else "move", plate_sizes)
            value_reasons = [partial] if partial else []
        if value_reasons == [TOO_LONG]:  # never the whole plan for one field it could not read: the step is left out and its words listed
            # in the engineer's own words (ADR-0144 amendment 12); the model's value is never shown
            if _plain(quote) not in {_plain(u["quote"]) for u in out.unread}:
                out.unread.append({"quote": quote, "reason": NOT_READ})
            continue
        free = _free_value_reason(change, own) if tool in ROW_TOOLS and not value_reasons and not worked else None
        if free and not value_reasons and change.get("key") == "control":  # it stands where the plan's own Value is of that type: judged after the steps
            typed = (index, str(change.get("value")).strip(), free)
        elif value_reasons or free:
            for reason in [*value_reasons, *([free] if free else [])]:
                refuse(reason)
            continue
        if tool in ROW_TOOLS and PLY_ROW.fullmatch(str(change["key"])) and not worked and (angle := _decimal(str(change.get("value")))) is not None:
            # a ply's own angle is counted from the axis the sentence counts from, as a whole layup's is (ADR-0144 amendment 31)
            reference = angle_reference(own, plate)
            if reference == "both":
                refuse("the sentence counts the ply angles from x and from y: the ply's angle cannot be read until it says which")
                continue
            if reference is None and plate and not assumed:
                assumed[index] = ZERO_ASSUMED
            counted = counted or reference is not None
            if reference == "x":
                turned = _angle_text(turned_from_x(angle))
                working[index] = f"{_written(angle)} counted from x is {turned} counted from y, as this page counts"
                change = {**change, "value": turned}
        if change.get("distribution") not in (None, "uniform") and not half_sine_said(sentence):
            refuse(f"the sentence does not give the pressure as a {shown(change['distribution'], 'distribution')}; a pressure is spread "
                   "that way only when the sentence says so")
            continue
        if tool == "hold" and isinstance(change.get("dofs"), list):
            tilts = thickness_tilts(change, own, quote)
            if tilts:
                change = {**change, "dofs": sorted({*change["dofs"], *tilts})}
                working[index] = ("held through the thickness, so held at every height: "
                                  + " and ".join(f"{'xy'[slide - 1]} with the tilt about {'yx'[slide - 1]}" for slide in sorted(HEIGHT_TILT)
                                                 if HEIGHT_TILT[slide] in tilts))
        planned.append((index, tool, change, quote, None))

    # "pulled to a mean stress of 90 MPa" names no force; the force worked out of it does (ADR-0144 amendment 40)
    if typed and not any(change and change.get("key") == "value" and setup_tools.loading_of(change.get("unit")) == typed[1] for _, _, change, _, _ in planned):
        out.reasons.append(f"step {typed[0]}: {typed[2]}")

    for index, _, change, _, _ in planned if listed else []:  # the plies' thicknesses go with the layup's order, bottom ply first
        given = numbers_written(str(change.get("value"))) if change and change.get("key") == "ply_thickness" else []
        scale = LENGTH_IN_MM.get(str(change.get("unit") or "").strip().lower()) if change else None
        if scale and listed and [n * scale for n in given] not in (listed, listed[:1] if len(set(listed)) == 1 else listed):
            out.reasons.append(f"step {index}: the list of plies gives, bottom ply first, "
                               + ", ".join(_written(t / scale) for t in listed) + f" {change['unit']}: give the ply thicknesses in that order")
    if counted:  # the words that only name the axis were read, by the steps they turned: never listed beside them as not read
        out.unread = [u for u in out.unread if not _names_the_axis_only(u["quote"], plate)]

    # a coupon's test set by the plan is the first change, so the rows only that test shows are rows when they are set; it stands only when
    # the sentence names it or the plan's own rows give it (ADR-0144 amendment 20)
    tested = [p for p in planned if p[1] in ROW_TOOLS and p[2] is not None and p[2].get("key") == "test"]
    if len(tested) > 1:
        out.reasons.append(f"step {tested[1][0]}: the plan sets the test once")
    elif tested:
        keys = [p[2].get("key") for p in planned if p[1] in ROW_TOOLS and p[2] is not None and p[2].get("key") != "test"]
        reason = test_reason(str(tested[0][2].get("value") or "").strip(), keys, own, content)
        if reason:
            out.reasons.append(f"step {tested[0][0]}: {reason}")
        planned = [tested[0], *(p for p in planned if p is not tested[0])]
    implied = None if tested else implied_test([str(p[2].get("key")) for p in planned if p[1] in ROW_TOOLS and p[2] is not None], own, content)
    if implied and any(p[2] is not None for p in planned):  # said to be pulled and nothing else: its test, first, in the plan's lines
        index = max(p[0] for p in planned) + 1
        planned.insert(0, (index, row_tool("test"), {"action": "row", "key": "test", "value": implied[0], "unit": None}, implied[1], None))
        assumed[index] = "it is pulled, and no other test is named"

    own_ply = _own_ply_rows({str(p[2].get("key")): p[2] for p in planned if p[1] in ROW_TOOLS and p[2] is not None}, content)
    for key in own_ply:  # a whole ply of the engineer's own takes the library material's place, and an older own strength goes with it
        at = next(n for n, p in enumerate(planned) if p[2] is not None and str(p[2].get("key")).startswith("own_"))
        index = max(p[0] for p in planned) + 1
        planned.insert(at, (index, row_tool(key), {"action": "row", "key": key, "value": "", "unit": None}, planned[at][3], None))
        assumed[index] = "the ply is your own" if key == "library" else "not given for your own ply"

    ply_before, settled = _strengths_of_the_ply_before(planned, content, strengths)
    at = next((n for n, p in enumerate(planned) if p[2] is None), len(planned))  # with the other changes, before the run
    planned = [*planned[:at], *settled, *planned[at:]]
    assumed.update({row[0]: SETTLED[ply_strengths.answered(strengths or "")] for row in settled})

    set_here = _sizes_unstated(planned, own, content) if ran_at is not None and not plate else []  # the software's own, so not of the most steps a plan may have
    for index, tool, change, quote, why in set_here:
        planned.insert(next(n for n, p in enumerate(planned) if p[1] == "run"), (index, tool, change, quote, None))
        assumed[index] = why

    if ran_at is not None and any(u["reason"] == NOT_READ for u in out.unread):
        # a run without a value the sentence gives would run something the engineer did not ask for (ADR-0144, step 4): the changes stand,
        # and the run and its answers wait until what was not read is set (ADR-0144 amendment 12)
        planned = [p for p in planned if p[1] not in ("run", "answer")]
        ran_at = None
        if not planned:
            out.reasons.append(no_step_reason(out.unread))
    left = None if out.reasons else asked_unplanned(own, list(out.quotes.values()), out.unread)
    total = len(planned) - len(set_here) - len(own_ply) - len(settled) - bool(implied) + (len(SERVER_TOOLS) if ran_at is not None else 0)
    if total > MAX_STEPS:
        out.reasons.append(f"the plan has {total} steps with the checks the software adds; a plan has at most {MAX_STEPS}")
    out.reasons += run_leaves_out(out.unread, ran=ran_at is not None, changes=any(change is not None for _, _, change, _, _ in planned),
                                  refused=bool(out.reasons) or left is not None)
    if out.reasons:
        out.reasons += [left] if left else []
        return out

    changes = [(index, change) for index, tool, change, _, _ in planned if change is not None]
    done: list[str] = []
    after = content
    if changes:
        previewed = setup_tools.change_setup(content, [change for _, change in changes])
        if not previewed.ok:
            for refused in previewed.refused:
                where = changes[refused["change"] - 1][0] if refused["change"] >= 1 else None
                out.reasons.append(f"step {where}: {refused['reason']}" if where else refused["reason"])
            out.reasons += [left] if left else []  # beside what the tools refuse, so the model's one more try answers both
            return out
        done, after = previewed.done, previewed.content
        never_run, out.asking = _never_run(after, changes, every)
        if never_run:
            out.reasons += [*never_run, *([left] if left else [])]
            return out
    if ran_at is not None and not every and not plate and (another := not_run_here(after)):
        out.question = another  # its run would pull a plain strip and answer for that (amendment 45)
        return out
    named = next((u["quote"] for u in out.unread if ply_strengths.names_another(u["quote"]) and not _says_the_ply_is_own_only(u["quote"])), None)
    if named and ply_strengths.answered(strengths or "") is None and not any(change.get("key") in (*ply_strengths.PLY, "library") for _, change in changes):
        # another ply in words no step can take, such as its name alone: the run would answer for the ply before (amendment 45)
        form = setup_tools.form_of(after)
        if not (form.get("library") or "").strip() and (held := [key for key in ply_strengths.STRENGTHS if (form.get(key) or "").strip()]):
            out.question = ply_strengths.question_of_a_name(named, held, form)
            return out
    if ply_before:  # asked at once, but where the sentence speaks of a strength, which the model may have missed: it is told once
        asks = ply_strengths.question(ply_before, setup_tools.form_of(after))
        if _SPEAKS_OF_STRENGTH.search(own):
            out.reasons, out.asking = [ply_strengths.reason(ply_before), *([left] if left else [])], asks
        else:
            out.question = asks
        return out
    if left:
        out.reasons.append(left)
        return out

    kept: list[dict[str, Any]] = []
    lines = iter(done)
    for index, tool, change, quote, asked in planned:
        if tool == "run":
            kept.append(_step(0, "check", LINES["check"]))
            kept.append(_step(0, "run", LINES["run"], quote=quote))
            kept.append(_step(0, "qa", QA_LINES[plate]))
        elif tool == "answer":
            # a ply named by its angle in a sentence that counts angles from x is the page's ply turned by 90 degrees: the reader of the
            # result counts from y, so the question names it so, with the sentence's angle beside it (ADR-0088 amendment 14)
            asked = from_corner(asked, own, after)
            if angle_reference(own, plate) == "x":
                asked = turned_ply_angles(asked, layup_angles(own))
            kept.append(_step(0, "answer", answer_line(asked), quote=quote, question=asked))
        else:
            line = next(lines)
            said = "; ".join(words for words in (working.get(index), assumed.get(index)) if words)
            kept.append(_step(0, tool, f"{line} ({said})" if said else line, quote=quote, change=change))
            if index in working:
                kept[-1]["derived"] = working[index]
    for n, step in enumerate(kept, start=1):
        step["n"] = n
    out.steps = kept
    if any(change and str(change.get("key")).startswith("own_") for _, _, change, _, _ in planned):
        # the steps that write the ply's own constants did what these words ask, so the card does not say it cannot be done (amendment 34);
        # left out only here, as the checks above ask that words no step quotes are at least listed
        out.unread = [u for u in out.unread if not _says_the_ply_is_own_only(u["quote"])]
    return out


# The words that ask for a step of a plan: a run, an answer, a support or a load. Words that ask for one, quoted by no step and listed in
# no unread words, were dropped by the model without a word: the plan is refused with them named, so the one more try plans them or says
# why not (ADR-0144 amendment 25; a plate's pressure planned alone with its supports, its run and its answer left out, 2026-12-20)
# The verbs among them, which ask only where their clause opens with one (`_asks_here`). "Tell me, for each ply, the stress" is one ask;
# "pull test" and "load of 2 kN" name a thing, so "pull" and "load" ask only of something they are done to (ADR-0144 amendment 31)
ASK_VERBS = (r"(?:run|re-run|rerun|solve|analy[sz]e|press|support|hold|clamp|pin|fix|restrain|give|report|find|compute|calculate|plot|"
             r"determine|apply|put|add|remove|(?:tell|show)(?:\s+(?:me|us))?(?:\s*,[^,;:.?!\n]*,|\s*:)?|check\s+(?:whether|if|that|how)|"
             r"(?:i|we)\s+need(?!\s+(?:to|you)\b|[^,;:.?!]*\breport\b)|(?:pull|push|load|set|change|make)(?=\s+(?:the|it|its|this|each|every|both|all|ply|plies|edge|on)\b))")
ASK_WORDS = re.compile(rf"\b(?:{ASK_VERBS}|what\s+(?:is|are|will|would)|how\s+(?:much|far|many|large|big))(?!\w)", re.IGNORECASE)
CLAUSE_END = re.compile(r"[,;:.?!]\s|[,;:?!]$|\.$|\s(?:and|then)\s", re.IGNORECASE)


# The words a request may open with before its verb ("please run", "and then solve", "I would like you to report"): a verb with any other
# word before it in its clause is said of something ("the supports run round the edge", "a full report"), not asked (ADR-0144
# amendment 27)
LEAD_IN = re.compile(r"(?:(?:please|kindly|also|just|then|now|to|simply|finally|first|next|i|we|you|u|can|could|would|will|should|must|"
                     r"need|want|like|i'd|we'd|let's|let|us|me|and|so)\s+)*", re.IGNORECASE)


def _asks_here(sentence: str, found: re.Match[str]) -> bool:
    """Whether the asking word at `found` asks: a question's words always do; a verb does where its clause opens with it, or with only
    the words a request opens with."""
    if not re.match(rf"{ASK_VERBS}(?!\w)", sentence[found.start():], re.IGNORECASE):
        return True
    starts = [m.end() for m in CLAUSE_END.finditer(sentence, 0, found.start())]
    before = sentence[starts[-1] if starts else 0:found.start()].strip()
    before = re.sub(r"^(?:[-•*–]|\(?(?:[a-z]|\d{1,2}|[ivx]{1,4})[).])\s*", "", before, flags=re.IGNORECASE).strip()  # a list's mark
    return LEAD_IN.fullmatch(before + " " if before else "") is not None


def quotes_of(steps: list[Any]) -> list[str]:
    """The words every step of a raw plan quotes, those of a step left out or answered elsewhere among them."""
    return [s["quote"] for s in steps if isinstance(s, dict) and isinstance(s.get("quote"), str) and s["quote"].strip()]


# The engineer's change of a stage that waits, said after the words it was planned from ("make it 4 plies instead of 2"): it may take the
# place of an earlier word that sets something, so a plan that leaves that word out has dropped nothing (ADR-0144 amendment 31)
_CHANGE: contextvars.ContextVar[str] = contextvars.ContextVar("a stage's change", default="")
# the asking words a change does not take the place of unsaid: a run and a question
STILL_ASKED = re.compile(r"(?:run|re-run|rerun|solve|analy[sz]e|give|report|find|compute|calculate|plot|determine|tell|show|check|i\s+need|we\s+need|what|how)\b",
                         re.IGNORECASE)


# The asks for a result a plan may leave out and still stand, once the model has had its one more try (amendment 33): while this holds a
# list, `asked_unplanned` puts such an ask there and refuses only what is no such ask. Set by `results_left`, never by a planner.
_LEFT: contextvars.ContextVar[list[str] | None] = contextvars.ContextVar("the results a plan leaves out", default=None)
# the asking words that only ask what the result says; "solve", "check", "analyse" and "run" may ask for the run itself
RESULT_ASKED = re.compile(r"(?:give|report|find|compute|calculate|plot|determine|tell|show|i\s+need|we\s+need|what|how)\b", re.IGNORECASE)
# "solve for the unknown loads" asks what the result says, of a problem worked by hand; of a plate it may ask for the run itself
SOLVED_FOR = re.compile(r"solve\s+for\b", re.IGNORECASE)
# a hold or a loading said inside such a clause ("find the sag with the left edge clamped") is this problem's own setup: with the clause
# left out, what is worked would be another problem
SETS_UP = re.compile(r"\b(?:clamped|supported|held|pinned|fixed|restrained|loaded|pulled|pushed|pressed|bent|heated|cooled|applied|with|without)\b", re.IGNORECASE)
# a change supposed in the question ("what is it if the length were doubled") is a case of its own: left out, this one stands as stated
SUPPOSED = re.compile(r"\b(?:if|were)\b[^.?!]*\b(?:increased|decreased|reduced|raised|lowered|changed|doubled|halved|tripled|replaced|added|removed)\b", re.IGNORECASE)


def _only_a_result(sentence: str, start: int, stop: int, parts: bool = False) -> bool:
    """Whether the clause left out only asks what the result says (amendment 33): it opens on such a word, and what it says of the setup
    is nothing, or a case of its own supposed in the question. A number written nowhere else in the sentence is a value no step read."""
    clause = sentence[start:stop]
    if not (RESULT_ASKED.match(clause) or parts and SOLVED_FOR.match(clause)):
        return False
    if SUPPOSED.search(clause):
        return True
    elsewhere = set(numbers_written(sentence[:start])) | set(numbers_written(sentence[stop:]))
    return not SETS_UP.search(clause) and set(numbers_written(clause)) <= elsewhere


# A line that sets the whole problem and names no thing to work on ("Solve this problem using ...", "Answer the following questions"), or
# says how sure the answers may be and nothing after it ("give me your best estimate")
WHOLE_ASKED = re.compile(r"(?:solve|analy[sz]e|answer|determine|find|calculate|compute)\s+(?:(?:each|all|both)\s+(?:of\s+)?)?(?:this|these|the(?:\s+following)?|following)\s+"
                         r"(?:\w+\s+)?(?:problems?|exercises?|questions?|tasks?|parts?\s+below)\b"
                         r"|(?:give|make|get)\s+(?:me\s+|us\s+)?(?:your|a|an|the)\s+(?:best|rough|good|quick|engineering|educated)\s+(?:estimates?|guess(?:es)?|judge?ment|approximation)\s*$", re.IGNORECASE)


@contextlib.contextmanager
def results_left() -> Iterator[list[str]]:
    """While this holds, a plan that leaves out a result asked for is not refused for it: the clauses are in the list this gives."""
    left: list[str] = []
    token = _LEFT.set(left)
    try:
        yield left
    finally:
        _LEFT.reset(token)


@contextlib.contextmanager
def changed_by(change: str) -> Iterator[None]:
    """A plan made again with the engineer's change, the last of its sentence's words."""
    token = _CHANGE.set(change)
    try:
        yield
    finally:
        _CHANGE.reset(token)


def change_words() -> str:
    """The engineer's change a plan is made again with (`changed_by`), or nothing: a value it states stands for the one it was planned from."""
    return _CHANGE.get()


def left_out(quote: str) -> bool:
    """Leaves one asked part of a plan out while `results_left` holds, its words listed as not planned; False when it does not hold."""
    left = _LEFT.get()
    if left is None:
        return False
    if quote not in left:
        left.append(quote)
    return True


# Where a lettered or numbered part of a problem begins, at a line's start or after a sentence's end: "(a) ...", "b) ...", "2. ..."
PART_BEGINS = re.compile(r"(?:^|(?<=[.;:?!)]\s))[ \t]*\(?(?:[a-h]|\d)[).](?=\s)", re.IGNORECASE | re.MULTILINE)


def part_starts(sentence: str) -> list[int]:
    """Where each part of a problem begins: the words before the first lettered part are the first."""
    return sorted({0, *(found.start() for found in PART_BEGINS.finditer(sentence))})


# How the answer is to be set out and nothing of what it is ("put the two numbers in a small table", "add the percentage change in a third column",
# "give the stresses in MPa to three significant figures"): the words that say so, and all the other words such a clause may have. One that also
# writes any other word asks for something, and is a step's.
_SET_OUT = re.compile(r"\b(?:tables?|tabulated?|columns?|side\s+by\s+side|next\s+to\s+(?:each\s+other|one\s+another)|labell?ed|bullets?|lists?|significant|sig|figs?|digits?|decimals?|rounded?|"
                      r"units?|in\s+(?:n|kn|n/mm|kn/m|mpa|gpa|psi|ksi|msi|lbs?|lb/in|lbf/in|kips?|mm|in|inches|percent|%))\b|%", re.IGNORECASE)
_SET_OUT_WORDS = frozenset(
    "a about add all also an and another answer answers as asked at below both bullet bullets by calculated case cases clean clear clearly column columns compact computed corresponding decimal decimals digit digits each "
    "every everything express expressed fifth fig figs figure figures final first for forces form format four fourth from give given i in into it its joints label labeled labelled last lengths list listed "
    "loads make me name named neat neatly next nicely not number numbers of on one or order other our please present presented put quantity report respective result results round rounded row second separate separately "
    "set short should show side sig significant simple single small state strains stresses summarise summarize summary table tables tabulate tabulated tell than that the their them then there these third this three "
    "tidy to together two under unit units up us use using value values we with write you your".split())
_COMPARING_WORDS = frozenset("against change changes compare compared comparison difference differences percent percentage percentages ratio ratios relative".split())
_SET_OUT_UNITS = frozenset("n kn mm m cm in inch inches mpa gpa pa psi ksi msi lb lbs lbf kip kips ft".split())


def only_set_out(clause: str, comparing: bool = False) -> bool:
    """Whether a clause says only how the answer is to be set out, in what units or to how many figures, which every answer meets in its own way.
    `comparing`: the plan's answer sets results beside each other, so their ratio or their difference in percent is in it too."""
    text = _plain(clause)
    return bool(_SET_OUT.search(text)) and all(word in _SET_OUT_WORDS or comparing and word in _COMPARING_WORDS or word in _SET_OUT_UNITS or len(word) == 1 and not word.isalpha() for word in re.findall(r"[a-z]+", text)) \
        and all(number <= 6 for number in numbers_written(text))


def asked_unplanned(sentence: str, quotes: list[str], unread: list[dict[str, str]], answered: tuple[re.Pattern[str], ...] = (), parts: bool = False,
                    given: Callable[[int, int], bool] | None = None) -> str | None:
    """Why a plan leaves out words that ask for a step: each word asking for one (`ASK_WORDS`) has its clause, up to the next comma, "and" or
    full stop, taken in part by a step's quote or the words the plan lists as not read; otherwise that clause is named, once each. `answered` are the asks
    the plan's run answers in the server's own words, with no step of their own (a repair's verdict). A line that only sets the whole
    problem ("Solve this problem using the ... model") asks nothing beside the asks under it, so a plan that takes any words has taken it; nor does
    one that says how the answer is to be set out ("put the two numbers in a small table", `only_set_out`).
    While `results_left` holds, an ask for a result alone is given there and is no reason (amendment 33); with `parts`, so is every ask after the
    first result the sentence asks for: what is set or asked from there on is a further part of the problem, and the parts before it are
    answered without it (amendment 36). `given` says of a clause, by where it stands, whether a step the plan has gives it already, by a kind of work's
    own rule."""
    spans = [span for words in [*quotes, *(u["quote"] for u in unread)] if (span := _span_of(words, sentence))]
    left: list[str] = []
    results = _LEFT.get()
    change = _CHANGE.get().strip().rstrip(".")
    changed = sentence.rfind(decimal_points(change)) if change else 0  # where the change begins; what is set before it may be replaced by it
    asked_first = None  # where the sentence first asks for a result
    reached = 0  # where the last clause looked at ends: a second asking word inside it ("report how far") is the same clause
    for found in ASK_WORDS.finditer(sentence):
        if found.start() < reached:
            continue
        if not _asks_here(sentence, found):
            continue
        further = asked_first is not None
        if not further and (RESULT_ASKED.match(sentence, found.start()) or parts and SOLVED_FOR.match(sentence, found.start())):
            asked_first = found.start()
        ended = CLAUSE_END.search(sentence, found.end())
        if ended and sentence[found.end():ended.start()].strip() == "" and sentence[ended.start()] == ":":
            # a label ("Support: ...", "Find: ..."): what is asked, or only told, is the words under it, up to the next blank line, so a
            # step taking any of them has planned it (ADR-0144 amendment 29)
            blank = re.search(r"\S[^\S\n]*\n[^\S\n]*\n", sentence[ended.end():])
            stop = reached = ended.end() + blank.start() + 1 if blank else len(sentence)
        else:
            stop = reached = ended.start() if ended else len(sentence)
        if any(start < stop and found.start() < end for start, end in spans):  # a step or the words not read take some of the clause
            continue
        clause = sentence[found.start():stop].strip()
        if re.match(r"\w+\s+(?:no|nothing)\b", clause, re.IGNORECASE):  # "put no force on it" asks for no step
            continue
        if found.start() < changed and not STILL_ASKED.match(clause):
            continue
        if spans and (WHOLE_ASKED.match(clause) or only_set_out(clause)):
            continue
        if clause and clause not in left and not any(p.search(_plain(clause)) for p in answered) and not (given and given(found.start(), stop)):
            if results is not None and (parts and further or _only_a_result(sentence, found.start(), stop, parts)):
                left_out(clause)
            else:
                left.append(clause)
    if not left:
        return None
    return ("the plan leaves out words that ask for a step (" + ", ".join(f"“{c}”" for c in left)
            + "): plan each of them, or list it in the words not read with the reason")


# A shell's edge held along x or y through its full thickness is held at every height, which a shell's node holds by also holding its
# tilt: a slide along x varies through the thickness by the tilt about y, one along y by the tilt about x (ADR-0101 amendment 9)
THROUGH_THICKNESS = re.compile(r"\b(?:through|across|over)\s+(?:the\s+|its\s+)?(?:whole\s+|full\s+|entire\s+)?(?:(?:plate|laminate|panel|skin|sheet|section|wall)'?s?\s+)?"
                               r"(?:thickness|depth)\b"
                               # the same said by the faces it runs between or by every height (ADR-0101 amendment 12)
                               r"|\bfrom\s+(?:the\s+|its\s+)?(?:lower|bottom|under)\s*(?:face|side|surface|skin)\s+to\s+(?:the\s+|its\s+)?"
                               r"(?:upper|top)\s+(?:face|side|surface|skin)\b"
                               r"|\bfrom\s+(?:the\s+|its\s+)?(?:upper|top)\s+(?:face|side|surface|skin)\s+to\s+(?:the\s+|its\s+)?"
                               r"(?:lower|bottom|under)\s*(?:face|side|surface|skin)\b"
                               r"|\bat\s+(?:any|every|each|all)\s+heights?\s+(?:through|across|in)\s+(?:the\s+|its\s+)?(?:laminate|thickness|plate|section)\b"
                               # the faces named as the span the hold covers, either face first, or every height named by z
                               # (ADR-0101 amendment 14)
                               r"|\bbetween\s+(?:the\s+|its\s+)?(?:lower|bottom|under)\s*(?:face|side|surface|skin)\s+and\s+(?:the\s+|its\s+)?"
                               r"(?:upper|top)\s+(?:face|side|surface|skin)\b"
                               r"|\bbetween\s+(?:the\s+|its\s+)?(?:upper|top)\s+(?:face|side|surface|skin)\s+and\s+(?:the\s+|its\s+)?"
                               r"(?:lower|bottom|under)\s*(?:face|side|surface|skin)\b"
                               r"|\b(?:at|for)\s+(?:any|every|each|all)\s+(?:values?\s+of\s+)?z\b(?!\s*=)"
                               # the whole of it said with another word before it (ADR-0101 amendment 17)
                               r"|\b(?:for|throughout|along|in)\s+(?:the\s+|its\s+)?(?:whole|full|entire|complete)\s+(?:\w+'?s?\s+)?(?:thickness|depth)\b"
                               r"|\bthroughout\s+(?:the\s+|its\s+)?(?:thickness|depth)\b"
                               # every level of it, or its height said not to matter (ADR-0101 amendment 19)
                               r"|\b(?:at|for|on)\s+(?:any|every|each|all)\s+(?:heights?|levels?|depths?|points?)\s+(?:through|across|in|of|within|over)\s+"
                               r"(?:the\s+|its\s+)?(?:\w+'?s?\s+)?(?:laminate|thickness|depth|plate|panel|stack|section)\b"
                               r"|\b(?:whatever|regardless\s+of|irrespective\s+of|no\s+matter)\s+(?:the\s+|its\s+|what\s+)?(?:height|level|depth|z)\b")
HEIGHT_TILT = {1: 5, 2: 4}
# a sentence that opens on every edge of the plate (ADR-0101 amendment 15)
EVERY_EDGE = re.compile(r"\s*(?:(?:along|on|at|for|over)\s+)?(?:each|every|any|an?|all(?:\s+(?:four|the))?|both)\s+(?:of\s+the\s+)?(?:four\s+)?"
                        r"(?:edges?|sides?|boundar(?:y|ies)(?:\s+lines?)?)\b")
EDGES = ("Edge-Left", "Edge-Right", "Edge-Bottom", "Edge-Top")


# words after a support's quote that turn to another edge's support ("..., and the bottom edge along x through the thickness"): the
# words of the hold quoted end there (ADR-0101 amendment 11)
OTHER_EDGE = re.compile(r"\b(?:left|right|bottom|top|lower|upper|other|opposite|remaining|short|long|first|second)\s+(?:\w+\s+){0,2}?"
                        r"(?:edges?|sides?|ends?)\b|\b(?:edges?|sides?)\s+(?:at\s+)?[xy]\s*=|(?<![a-z0-9])[xy]\s*=")


def thickness_tilts(change: dict[str, Any], sentence: str, quote: str) -> set[int]:
    """The tilts a hold on a plate's straight edge also holds because its words hold it through the whole thickness: the quote says so,
    or the words around it in the same sentence do, before it ("held across the full thickness: the left edge ...; the bottom edge
    ...") or after it ("on simple supports (every side kept from slipping along itself across its full thickness)", ADR-0101 amendment
    11) until the words turn to another edge; a full stop between them ends it. Only the tilt of a slide held is added, never one of its
    own."""
    if change.get("region") not in EDGES:
        return set()
    slides = {d for d in change.get("dofs") or [] if d in HEIGHT_TILT}
    if not slides:
        return set()
    m, q = _plain(sentence), _plain(quote)
    said = bool(q) and THROUGH_THICKNESS.search(q) is not None
    at = m.find(q) if q else -1
    if not said and at >= 0:
        before = list(THROUGH_THICKNESS.finditer(m[:at]))
        said = bool(before) and re.search(r"\.(?!\d)", m[before[-1].end():at]) is None
    if not said and at >= 0:
        after = m[at + len(q):]
        stop = re.search(r"\.(?!\d)", after)
        after = after[:stop.start()] if stop else after
        other = OTHER_EDGE.search(after)
        said = THROUGH_THICKNESS.search(after[:other.start()] if other else after) is not None
    if not said and at >= 0:
        # the next sentence says how every edge is held, the quoted one among them, and holds it through the thickness: a support
        # named, then spelled out for all edges (ADR-0101 amendment 15)
        rest = m[at + len(q):]
        stop = re.search(r"\.(?!\d)", rest)
        following = rest[stop.end():] if stop else ""
        end = re.search(r"\.(?!\d)", following)
        following = following[:end.start()] if end else following
        if EVERY_EDGE.match(following):
            other = OTHER_EDGE.search(following)
            said = THROUGH_THICKNESS.search(following[:other.start()] if other else following) is not None
    return {HEIGHT_TILT[d] for d in slides} if said else set()


def done_lines(steps: list[dict[str, Any]]) -> list[str]:
    """What the plan's changes do, one line each: the preview's own lines (ADR-0143)."""
    return [step["line"] for step in steps if step.get("change") is not None]


def changes_of(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [dict(step["change"]) for step in steps if step.get("change") is not None]


# ----------------------------------------------------------------------------------------------- one call, one more try

@dataclass
class Planned:
    """What a request comes to: a plan proposed, a question asked back, a plan refused with the reasons, or no reading at all."""

    state: str
    steps: list[dict[str, Any]] = field(default_factory=list)
    question: str | None = None
    unread: list[dict[str, str]] = field(default_factory=list)
    reason: str | None = None
    writer: str = "template"
    model: str | None = None
    cases: list[str] = field(default_factory=list)
    case: str | None = None
    run_card: dict[str, Any] | None = None  # what the plan changes and every value its run is sent, in words (`run_card`, ADR-0251); a part's page sends none yet


def _billed(calls: list, reading: Any) -> Any:
    if getattr(reading, "call", None) is not None:
        calls.append(reading.call)
    return reading


def reason_of(reasons: list[str]) -> str:
    """A refused plan's reasons as its answer gives them: the first few, and how many more (a plan that runs fifty times is refused once
    per extra run; the engineer needs the first to see why, the model's one more try is given them all)."""
    kept = "; ".join(reasons[:MAX_REASONS])
    more = len(reasons) - MAX_REASONS
    return f"{kept}; and {more} more like them" if more > 0 else kept


def _asked(assistant: Any, view: dict[str, Any], schema: dict[str, Any], system: str | None) -> Any:
    """One call: a coupon's or a plate's plan in the planner's own words, another kind's with the words for it."""
    return assistant.plan(view, schema) if system is None else assistant.plan(view, schema, system=system)


def _asked_to_read(assistant: Any, view: dict[str, Any], schema: dict[str, Any], system: str | None) -> Any:
    """One call that reads a statement and plans nothing (ADR-0232), in the reader's own words."""
    return assistant.read_statement(view, schema, system or "")


# A plan given back to its planner (ADR-0191 amendment 16): a stage whose plan was refused, or stopped at a step when it was applied,
# is planned once more, and the planner's first view then holds that plan and why, where it holds its own refused plan on its one
# more try. Every planner plans through `plan_with`, so the one place here serves each of them.
_GIVEN_BACK: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar("plan_given_back", default=None)


@contextlib.contextmanager
def given_back(seed: dict[str, Any] | None) -> Iterator[None]:
    """While this holds, a plan made with `plan_with` is first asked with `seed` (`{"plan", "reasons"}`) as its refused plan."""
    token = _GIVEN_BACK.set(seed)
    try:
        yield
    finally:
        _GIVEN_BACK.reset(token)


def settling() -> bool:
    """Whether a plan is being read again after its one more try (`_without_results`): a name that is no words of the sentence is then
    left out where nothing worked depends on it, and does not cost the plan its values (amendment 33)."""
    return _LEFT.get() is not None


def _without_results(check: Callable[[dict[str, Any]], Checked], reading: Any) -> tuple[Any, Checked] | None:
    """A plan refused after its one more try, read again as it stands: kept when all it did wrong was to leave out results the sentence
    asks for, to ask back at more length than it is told to, or to name a material or a part in words that are not the sentence's (amendment 33). Those asks are then among its words not read, in the engineer's words with the server's own reason, so the
    card says before the approval what this plan does not answer. None when anything else is wrong with it."""
    with results_left() as left:
        checked = check(reading.raw)
    if not checked.ok or not checked.steps and checked.question is None:
        return None
    checked.unread = [*checked.unread, *({"quote": clause, "reason": NOT_PLANNED} for clause in left)]
    return reading, checked


def asks_for(missing: list[str]) -> str:
    """The question for every value the work still needs, made by code: none is filled in (amendment 31)."""
    either = [m for m in missing if m.startswith("whether ")]  # a choice is asked for as one: "What is whether ..." is no question
    values = [m for m in missing if m not in either]
    ends = f"tell me {' and '.join(either)}" if either else ""
    if not values:
        return f"Can you {ends}?"
    if len(values) == 1 and not either and (count := re.fullmatch(r"(how many \w+(?: of \w+)?) there are(.*)", values[0])):
        return f"{count[1][0].upper()}{count[1][1:]} are there{count[2]}?"  # "What is how many ..." is no question either
    if len(values) == 1 and not either and (count := re.fullmatch(r"(how many \w+) each (\w+) has(.*)", values[0])):
        return f"{count[1][0].upper()}{count[1][1:]} does each {count[2]} have{count[3]}?"
    listed = values[0] if len(values) == 1 else f"{'; '.join(values[:-1])}; and {values[-1]}" if any("," in m for m in values) else \
        f"{', '.join(values[:-1])} and {values[-1]}"
    return f"What {'is' if len(values) == 1 else 'are'} {listed}{f', and can you {ends}' if either else ''}?"


# A question back that asks for a value: "What is the overlap length?", "How thick is each plate, and what load is applied?"
_ASKS_VALUE = re.compile(r"\b(?:what\s+(?:is|are|was|were|'s)|what\s+(?:\w+\s+){1,3}(?:is|are|do|does)|how\s+(?:thick|long|wide|far|big|many|much|deep))\b[^?]*\b(?:modul\w*|thick\w*|length|long|overlap\w*|laps?|widths?|wide|"
                         r"spacing|pitch|far|distance|diameter|strengths?|loads?|forces?|stiffness|rows|bolts|temperatures?|coefficients?|expansion|sizes?|dimensions?)\b", re.I)
_CHOOSES = re.compile(r"\bwhich\b|\btypical\b|\bpublished\b|\blibrary\b|\brecords?\b|\bor\s+(?:is|are|do|does|should|the)\b", re.I)
_WITH_UNIT = re.compile(r"\d\s*-?\s*(?:in|inch|inches|mm|cm|m|ft|mils?|psi|ksi|msi|pa|kpa|mpa|gpa|lbf?|lbs|kips?|n|kn|plies|%)\b|\d\s*(?:\"|°)", re.I)
VALUES_FIRST = ("the question back asks for a value: plan the joint instead, with every value the sentence writes and, for each one it fixes by arithmetic on those, its working; then plan the answers it asks for, "
                "and leave out what is still missing. The server asks for that itself, and only for what the answers need")


def asks_a_value(question: str, sentence: str) -> bool:
    """Whether a question back asks for a value where the sentence states a joint in values (ADR-0207 amendment 3): the server finds what an answer still
    needs by the engine, so the model is told once to plan what is stated. One that asks which of two readings is meant is left as it is."""
    return len(_WITH_UNIT.findall(sentence)) >= 3 and bool(_ASKS_VALUE.search(question)) and not _CHOOSES.search(question)


def _asks_back(raw: Any) -> bool:
    return isinstance(raw, dict) and isinstance(raw.get("question"), str) and bool(raw["question"].strip())


def plan_with(assistant: Any, calls: list, *, view: Callable[[dict[str, Any] | None], dict[str, Any]], schema: dict[str, Any],
              check: Callable[[dict[str, Any]], Checked], system: str | None = None, reads: bool = False) -> Planned:
    """A plan of any kind: one call to the model with `view(None)` (or with the plan given back to it, `given_back`); when its plan fails `check`, one more with `view({"plan",
    "reasons"})`; then the plan, the question asked back, or `refused` with why. A plan whose one fault, after that try, is a result asked
    for that no step answers stands with that said (`_without_results`). An answer the checks settle as `final` (a part's
    service not available yet, ADR-0171) is refused at once in the server's words, with no more try. With no model, or none that
    answered, `unavailable` with the writer's reason and the page reads the sentence as before. `reads` asks as a reading (`_asked_to_read`). Every call made is added to `calls`, kept
    or not (ADR-0120)."""
    ask = _asked_to_read if reads else _asked
    reading = _billed(calls, ask(assistant, view(_GIVEN_BACK.get()), schema, system))
    if reading.raw is None:
        return Planned("unavailable", reason=reading.reason, writer="template")
    with told(_GIVEN_BACK.get()):
        checked = check(reading.raw)
    tried = [reading]
    if checked.final and not checked.ok:  # settled in the server's own words: no more try would change it
        return Planned("refused", unread=checked.unread, reason=checked.said or reason_of(shown_reasons(checked)))
    if checked.ask_now and checked.asking and not checked.ok:
        return Planned("question", question=checked.asking, unread=checked.unread, writer=reading.writer, model=reading.model)
    if not checked.ok:
        refused = {"plan": reading.raw, "reasons": checked.reasons}
        again = _billed(calls, ask(assistant, view(refused), schema, system))
        with told(refused):
            retried = checked if again.raw is None else check(again.raw)
        if again.raw is not None:
            tried.insert(0, again)
        if not retried.ok:
            stands = next((found for one in tried if (found := _without_results(check, one)) is not None), None)
            asking = retried.asking or load_question(retried.reasons) or unit_question(retried.reasons)  # a unit the plan did not keep twice is the engineer's to say
            if asking and (stands is None or stands[1].question is not None):  # the server's own question names what the answers still need, and only that
                return Planned("question", question=asking, unread=retried.unread, writer=reading.writer, model=reading.model)
            if stands is None:
                # a question back that cannot stand says nothing of the engineer's case, and why the plan before it was refused does
                why = checked if _asks_back(again.raw) and not _asks_back(reading.raw) else retried
                return Planned("refused", unread=retried.unread, reason=retried.said or reason_of(shown_reasons(why)))
            again, retried = stands
        reading, checked = again, retried
    if checked.question is not None:  # with the steps read when the server asked back on what they leave (a part's, ADR-0171 amendment 1)
        return Planned("question", steps=checked.steps, question=checked.question, unread=checked.unread, writer=reading.writer,
                       model=reading.model)
    return Planned("proposed", steps=checked.steps, unread=checked.unread, writer=reading.writer, model=reading.model,
                   cases=checked.cases, case=checked.case)


def make_plan(assistant: Any, sentence: str, content: dict[str, Any], calls: list, cases_done: list[str] | None = None, every: bool = False,
              asked: list[tuple[str, str]] | None = None) -> Planned:
    """The plan for a sentence on a coupon's or a plate's setup: `plan_with` this module's view, schema and checks; a sentence of several
    cases, the next case after `cases_done`. `every`: whether every test is offered to this request, so what its run takes (`run_values`); `asked`: the
    questions asked back of this sentence, each with its answer."""
    sentence, strengths = ply_strengths.told(sentence, asked)
    sentence = decimal_points(sentence)
    made = plan_with(assistant, calls, view=lambda refused: plan_view(sentence, content, refused, cases_done, every), schema=plan_schema(content, every),
                     check=lambda raw: check_plan(raw, sentence, content, cases_done, every, strengths))
    from . import coupon_run_card  # it reads this module's words
    return made if made.state != "proposed" else replace(made, run_card=coupon_run_card.of(content, made.steps, every))


# ----------------------------------------------------------------------------------------------- the values a run takes

TENSION_INPUT = "tension"
BENDING_TEST = "three-point bending"  # offered on the same screen since ADR-0089 amendment 10
LEFT_AT_DEFAULT = ("element_size", "overhang")  # a bending coupon's overhang is worked out from its length and span (ADR-0089 amendment 10)
OWN_MATERIAL_KEYS = ("own_name", "own_E1", "own_E2", "own_G12", "own_nu12", "own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6", "own_source",
                     "ply_thickness", "G13", "G23")
LIBRARY_TOO = ("ply_thickness", "G13", "G23")


def _js_string(value: Any) -> str:
    """A number of the form definition as the page's `String(value)` writes it: 2.0 is "2"."""
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e21:
        return str(int(value))
    text = repr(value)
    if "e" in text and 1e-7 <= abs(value) < 1e21:
        text = format(Decimal(text), "f")
    return text


def tension_keys() -> list[str]:
    """Every row the tension screen may send (`TENSION_KEYS`)."""
    plies = [f["key"] for f in setup_tools._fields() if re.fullmatch(r"ply_\d+", f["key"])]
    return ["library", *plies, "symmetric", "standard", "filled_by", *OWN_MATERIAL_KEYS, "control", "value", "length", "width", "tab_length",
            "element_size"]


def tension_rows(form: dict[str, str]) -> list[str]:
    """The rows the tension screen sends for a form's test, before its material and its blanks leave any out: every other row of the form
    is the software's to choose, whatever the setup holds."""
    test = (form.get("test") or "").strip()
    keys = tension_keys()
    if test == setup_tools.OPEN_HOLE_TEST:
        return [*keys, "test", "hole_diameter"]
    if test == BENDING_TEST:
        return [*(key for key in keys if key not in ("tab_length", "standard")), "test", "span", "overhang"]
    return keys


def tension_values(form: dict[str, str]) -> dict[str, Any]:
    """The values the tension screen sends (`tensionValues`): its own rows only, numbers parsed, blanks left out, and `"input":
    "tension"` so the fea package chooses the rest; the default units unsaid, a library material without the own constants, an own
    material without a library id, and the element size left to the package while it is the blank form's. An open-hole coupon (ADR-0089
    amendment 9) sends its test and its hole too; a three-point bending coupon (amendment 10) its test, span and overhang, and neither its
    tabs nor a standard."""
    definition = setup_tools.form_definition()
    values: dict[str, Any] = {"form_version": definition["form_version"], "input": TENSION_INPUT}
    units = setup_tools.units_of(form)
    if units != definition["units"]:
        values["units"] = units
    own = not (form.get("library") or "").strip()
    for key in tension_rows(form):
        if (key == "library") if own else (key in OWN_MATERIAL_KEYS and key not in LIBRARY_TOO):
            continue
        if key == "standard" and not (form.get("test") or "").strip():
            continue
        text = (form.get(key) or "").strip()
        if not text:
            continue
        f = setup_tools._field(key) or {}
        if key in LEFT_AT_DEFAULT:
            default = (f.get("defaults") or {}).get(units)
            if text == _js_string(default if default is not None else f.get("default")):
                continue
        number = f.get("kind") in ("number", "whole", "angle") and setup_tools.NUMBER.match(text)
        values[key] = setup_tools._js_number(text) if number else text
    return values


def run_values(content: dict[str, Any], all_tests: bool) -> dict[str, Any]:
    """The values the page sends for a project as it stands (`workspaceValues`): with every test offered, every row the form shows; else
    the tension screen's rows, or a plate's with what the package chooses for it."""
    form, lists = setup_tools.form_of(content), setup_tools.lists_of(content)
    if is_plate(content):
        return setup_tools.form_values(form, lists) if all_tests else setup_tools.plate_values(content)
    return setup_tools.form_values(form) if all_tests else tension_values(form)


RUN_BY = re.compile(r"^[^\s-][^\r\n]*$")


def run_by(content: dict[str, Any]) -> str:
    """Who the run is by, as the page names it: the form's Filled in by, else "studio" (the tension screen asks no name)."""
    name = (setup_tools.form_of(content).get("filled_by") or "").strip()
    return name if name and len(name) <= 120 and RUN_BY.match(name) else "studio"


# ----------------------------------------------------------------------------------------------- the steps as they run

class StepRefused(ValueError):
    """A step that cannot be reported: it is the server's, or it has already ended in another state."""


def step_of(steps: list[dict[str, Any]], tool: str) -> dict[str, Any] | None:
    return next((step for step in steps if step["tool"] == tool), None)


def settle(steps: list[dict[str, Any]], tools: tuple[str, ...], state: str, note: str | None = None) -> None:
    """The steps of those tools set to a state, in place."""
    for step in steps:
        if step["tool"] in tools:
            step["state"], step["note"] = state, note if note is None else note[:MAX_NOTE]


def stop_at(steps: list[dict[str, Any]], n: int, note: str | None) -> None:
    """The plan stopped at step n: that step failed with the note, and every step after it that had not ended is skipped."""
    for step in steps:
        if step["n"] == n:
            step["state"], step["note"] = "failed", None if note is None else note[:MAX_NOTE]
        elif step["n"] > n and step["state"] in ("planned", "running"):
            step["state"] = "skipped"


def check_note(checklist: dict[str, Any]) -> str:
    """Why the setup check stops a plan, in the check's own words: its problems, else the items that failed or are missing."""
    lines = [str(problem) for problem in checklist.get("problems") or [] if str(problem).strip()]
    if not lines:
        lines = [f"{item.get('label')}: {item.get('message')}" for item in checklist.get("items") or []
                 if isinstance(item, dict) and item.get("state") in ("fail", "missing")]
    return ("; ".join(lines) or "the setup check did not pass")[:MAX_NOTE]


def answers_alone_failed(steps: list[dict[str, Any]]) -> bool:
    """Whether a step failed and every step that failed is an answer: an answer not given fails alone (ADR-0144 amendment 15)."""
    failed = [step for step in steps if step["state"] == "failed"]
    return bool(failed) and all(step["tool"] == "answer" for step in failed)


def plan_state(steps: list[dict[str, Any]]) -> str:
    """A running plan's state from its steps: stopped once one failed, done once each is done or skipped, running until then. When
    only answers failed, the plan runs on until every other answer has ended, since each reads the same result on its own (ADR-0144
    amendment 15)."""
    if any(step["state"] == "failed" for step in steps):
        if answers_alone_failed(steps) and any(step["tool"] == "answer" and step["state"] in ("planned", "running") for step in steps):
            return "running"
        return "stopped"
    if all(step["state"] in ("done", "skipped") for step in steps):
        return "done"
    return "running"


def report_step(steps: list[dict[str, Any]], n: int, state: str, note: str | None, reported: tuple[str, ...] = REPORTED) -> str:
    """A step the page carries reported (`reported`, a coupon's and a plate's `run`, `qa` and `answer` unless another kind's are given),
    in place; the plan's state after it. A failed step stops the plan, and what had not started is skipped; an answer that fails stops
    no other answer, which is asked and reported as before (ADR-0144 amendment 15). The same end reported twice changes nothing, its
    note neither; a step that has ended in another state, one of the server's, and a step that would start on a plan a failed step has
    stopped are refused."""
    step = next((s for s in steps if s["n"] == n), None)
    if step is None:
        raise LookupError(f"the plan has no step {n}")
    if step["tool"] not in reported:
        raise StepRefused(f"step {n} ({step['tool']}) is the server's to carry out; the page reports {', '.join(reported)}")
    if step["state"] in ENDED:
        if step["state"] != state:
            raise StepRefused(f"step {n} has ended: it is {step['state']}")
        return plan_state(steps)  # the same end reported again: nothing changes, its note neither
    failed = next((s["n"] for s in steps if s["state"] == "failed"), None)
    answering = step["tool"] == "answer" and answers_alone_failed(steps)  # another answer was not given: this one is still asked
    if failed is not None and step["state"] == "planned" and state != "skipped" and not answering:
        raise StepRefused(f"the plan stopped at step {failed}, so step {n} does not start")
    if state == "failed":
        alone = step["tool"] == "answer"  # an answer not given fails alone: the other answers go on (am. 15), any other step stops
        if alone:
            step["state"], step["note"] = "failed", None if note is None else note[:MAX_NOTE]
            for later in steps:
                if later["n"] > n and later["tool"] != "answer" and later["state"] in ("planned", "running"):
                    later["state"] = "skipped"
        else:
            stop_at(steps, n, note)
        for earlier in steps:  # reported out of order: what had not started never will
            if earlier["n"] < n and earlier["state"] == "planned" and not (alone and earlier["tool"] == "answer"):
                earlier["state"] = "skipped"
    else:
        step["state"], step["note"] = state, None if note is None else note[:MAX_NOTE]
    return plan_state(steps)


# ----------------------------------------------------------------------------------------------- a run that is a job of the server's

RUN_KINDS = ("coupon", "plate")  # the plans whose run is a job the approval starts: the job's own outcome says how the run ended
JOB_ENDED = ("done", "stopped", "refused")  # a job's states once it has ended; `done` alone is a run that gave a result
RUN_STOPPED_NOTE = "The analysis stopped before it finished."
RUN_LOST_NOTE = "The record of this analysis is gone, so its result cannot be read."
RUN_START_FAILED_NOTE = "The analysis could not be started, so nothing ran."
# An approval names the job on the plan, then starts it; the setup check before that may take two minutes (`CHECK_TIMEOUT_S`). A plan
# approved longer ago than this whose job has no record names a job that never started, or one whose record is gone.
RUN_LOST_AFTER_S = 600
# A sweep of every plan (at startup, and after the jobs nothing will finish are stopped) settles the runs whose job ended within the
# last day: an end nobody was told of. A plan kept before the server settled runs is left as it is until it is next read or reported.
RUN_SWEEP_S = 24 * 3600
RUN_NOT_STARTED = "The run of this plan has not been started, so step {n} has nothing to report."


def run_plan_state(steps: list[dict[str, Any]]) -> str:
    """The state of a plan whose run is a job under way: stopped once a step failed; done once every other step is done or skipped,
    which is once its last step is; running until then. The run's own end is the job's to say (`run_ended`): a job that ends done
    leaves the plan as it is, and one that fails stops it."""
    return plan_state([step for step in steps if step["tool"] != "run" or step["state"] != "running"])


def run_ended(steps: list[dict[str, Any]], ok: bool, note: str | None = None) -> str | None:
    """The run of a coupon's or a plate's plan settled from its job's own outcome, in place: the server started the job, so the server
    says how the run ended, whatever a page reports and whether or not one is open. `done`, or `failed` with a plain reason, which
    stops the plan and skips the steps that had not ended. The plan's state after it; None when the run is not under way, and nothing
    changes then."""
    step = step_of(steps, "run")
    if step is None or step["state"] != "running":
        return None
    if ok:
        step["state"] = "done"
    else:
        stop_at(steps, step["n"], note or RUN_STOPPED_NOTE)
    return plan_state(steps)


def report_run_plan(steps: list[dict[str, Any]], n: int, state: str, note: str | None, *, job: bool) -> str:
    """`report_step` for a coupon's or a plate's plan, in place; the plan's state after it. The QA and the answers are the page's to
    report, as before. The run is not: `job` says whether the plan names the job its approval started, and that job's outcome alone
    settles the step (`run_ended`). A report of the run is taken and changes nothing, so no caller's word stands where the job says
    otherwise; it is refused when the run has ended in another state, as any ended step's is, and when no job was started."""
    step = next((s for s in steps if s["n"] == n), None)
    if step is not None and step["tool"] == "run":
        if step["state"] in ENDED and step["state"] != state:
            raise StepRefused(f"step {n} has ended: it is {step['state']}")
        if not job and step["state"] not in ENDED:
            raise StepRefused(RUN_NOT_STARTED.format(n=n))
    else:
        report_step(steps, n, state, note)
    return run_plan_state(steps) if job else plan_state(steps)
