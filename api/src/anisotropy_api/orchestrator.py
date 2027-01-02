"""The orchestrator (ADR-0191): one engineer's sentence worked as a short list of stages, each the work of the agents it names.

It is design A of the agents' plan, staged: the orchestrator chooses who works next and changes nothing itself.

- A stage of agents that change or run the model is planned by the open project's planner (ADR-0144, the planners of
  `api/specialists/planners/`), as one plan in one call, and waits for the engineer's approval as every plan does. What the stage
  carries is its words: quotes, each copied from the engineer's sentence or from a sentence among the facts an earlier stage found. The
  orchestrator never writes a word a stage carries, so every guard of the planner reads the engineer's words or the product's own.
- A stage of an agent that only reads runs one of its read tools on the project as it stands, at once, with no tap, and keeps what it
  found as the stage's facts (`READS`).
- A stage of the Verification agent (`CONFIRMS`, ADR-0221 amendment 1) only reads too, and waits for the engineer all the same: it
  proposes a pass rule from its words, the engineer confirms it, and each round after is code's (`verification.py`).
- After a stage, the next one goes on as listed. Only a stage whose work waits on a result (`from_result`) asks the model again, for
  quotes from the facts; it may be skipped or the request stopped, with the fact that shows why quoted.

The limits are code's: at most `MAX_STAGES` stages, at most `MAX_CALLS` calls to the model for one request (its stages' planners'
among them) and a cost cap in US dollars at the price list (`settings`, ADR-0120). Nothing here calls a route or the database: the
API's routes carry a request (`main.py`), and this module makes and checks what the model is shown and what it answers.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from . import account, setup_tools, specialists, tool_list
from .layup_asked import thicker_question
from .planner import MAX_QUESTION, _billed, _quote_reason, asked_back_reason, decimal_points, quotes, reason_of, stray_numbers, verdict_stated
from .proposals import MAX_QUOTE, _plain
from .pull_words import past_first_ply

MAX_STAGES = 6
MAX_CALLS = 12  # the calls to the model one request may make, its stages' planners' among them
COST_CAP_DEFAULT = Decimal("0.30")  # US dollars at the price list; the plan's estimate for three stages is 10 to 16 cents
MAX_DOES = 160
MAX_QUOTES = 8  # the quotes one stage carries
MAX_TRIES = 2  # the plans one stage may be given: its first, and one more when that one is refused or stops at a step (amendment 16)
STATES = ("staged", "working", "waiting", "question", "refused", "unavailable", "capped", "done", "stopped")
ENDED = ("question", "refused", "unavailable", "capped", "done", "stopped")  # a request's states once nothing more will happen to it
STAGE_STATES = ("planned", "waiting", "done", "skipped", "failed")
KINDS = ("coupon", "plate", "wing", "repair", "part", "joint")  # what a request is taken on today: the kept projects, and a repair, a part and a joint, whose description comes with each call
PLANNER_OF = {"coupon": "coupon-plate", "plate": "coupon-plate", "wing": "wing", "repair": "repair", "part": "part", "joint": "joint"}
# The read tools a stage of a read-only agent may run, by kind of project and then by agent: ids of the one tool list (ADR-0183),
# each of the kind `reads`. A tool is here once the API can run it on the kept project with no input from a model (`main.STAGE_READERS`).
READS: dict[str, dict[str, str]] = {"wing": {"optimization": "materials.suggest_wing_change", "report": "report.write_report"},
                                     "coupon": {"report": "report.write_report"}, "plate": {"report": "report.write_report"},
                                     "part": {"verification": "verification.propose_rule"}}
# The read-only agents whose stage is the request's last (ADR-0192): a report tells what the stages before it did, so none comes after.
LAST: frozenset[str] = frozenset({"report"})
# The read tools that call the model, so a stage that runs one counts in the request's calls and cost, and is capped before it runs.
CALLS_MODEL: frozenset[str] = frozenset({"report.write_report", "verification.propose_rule"})
# The read-only agents whose stage waits for the engineer all the same (ADR-0221 amendment 1): the Verification agent proposes a pass
# rule from the stage's words, and nothing is compared until the engineer confirms it. Such a stage changes nothing in the model; what
# waits is the engineer's yes to the rule, then to each step a round offers.
CONFIRMS: frozenset[str] = frozenset({"verification"})
NO_TARGET = "it holds the result against a value the sentence states, and it carries no words of the sentence"
ACTIONS = ("go", "skip", "stop")
CAPPED_CALLS = "this request reached the most steps of thinking one request may take"
CAPPED_COST = "this request reached its cost limit"
NO_STAGE = "the list has no stage and asks no question"


def planner_of(kind: str) -> specialists.Specialist:
    """The planner a stage on a project of that kind is planned by."""
    return specialists.load(PLANNER_OF[kind])


# A part's request that comes before its part (ADR-0206 amendment 9): a statement in words, no file. The CAD agent is then on offer
# too, with the steps that state a shape, and its stage comes first and alone: the planner that plans it, and what the model that
# lists the stages is told of it. With the part held (`part_held`, as every request was until now) nothing here is used, and every
# view, schema and check is as it was.
SHAPE_AGENT = "cad"
SHAPE_PLANNER = "part-start"
NO_PART_YET = ("No part is drawn or brought in yet. The cad agent's stage comes first and alone: it states the part's shape from the "
               "sentence, and the part is drawn from it. The other agents' stages come after it and work on the drawn part.")


# A part's request before its part, when the library holds designs close to its words (ADR-0215 amendment 3): the model that lists the
# stages is shown each by its name and what it is, with the rule that the cad agent's stage draws one at the sizes the sentence gives and
# proposes the rest from it. Told only of a flat panel and its holes, it read a wing rib as a panel with no depth and asked for one.
LIBRARY_DESIGNS_RULE = ("The library holds these designs close to the sentence's words, each a whole part drawn at named sizes. When the "
                        "part the sentence describes is one of them, the cad agent's stage draws that design: each size the sentence gives "
                        "is set, and every size it leaves out is proposed from the design and shown to the engineer to change. A size "
                        "the sentence leaves out is then no reason to ask: list the cad agent's stage.")


def library_designs(found: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    """The library's designs a sentence with no part yet is shown beside the agents, from what `part_start.library_for` answers: each by
    its name and what it is, nothing of its sizes (the cad agent's own stage is shown those)."""
    return [{"name": str(entry["name"]), "is": str(entry["words"])} for entry in found or []]


# A part's request before its part (amendment 21): a statement may be a kind of work that a page of its own still sets up, because the
# one model cannot state it yet. The model that lists the stages may answer with that page's name (`opens`) and nothing else; the request
# then ends with no stage, and the part's page carries the whole statement to that page. A closed list, each with what it takes, in
# the words the model is shown; a page leaves it once its work is stated on the one model (ADR-0206 amendment 31).
OPENS: dict[str, str] = {
    "coupon": ("A test of a specimen by a test method: a strip cut from a laminate and loaded as a test machine loads it (pulled, "
               "pushed, sheared, or bent on supports), with its sizes, layup and load stated. The one model has no test method's "
               "supports or fixture. The coupon page sets up the tests it runs (`runs`) and says plainly which others it does not run yet. "
               "It stops at the first ply failure: a strip or a coupon pulled past it, its damage followed progressively, its fracture "
               "energies stated or its load against displacement asked up to the peak, is a part worked here, not this page's."),
    "joint": ("A bonded joint asked on its own, with no part to draw: two adherends joined by an adhesive over one lap or over "
              "steps, however the joining is said (bonded, glued, stepped onto, spliced), stated by each step's length or where it "
              "ends, each adherend's thickness there and its modulus, the adhesive's thickness, shear modulus and shear strength, "
              "and a load, and asked for the adhesive's shear stress, the load at its elastic limit or the load each adherend "
              "carries along the joint; or the same joint stated in letters and asked for its formula or its derivation. The joint page works it by hand on the shear-lag model. Walls of a part bonded along a lap, "
              "where the part's own shape is to be drawn and solved, are worked here."),
}


def pages_runs(page: str) -> list[str]:
    """What a page of its own runs today, as the model is shown it beside what the page takes: the coupon tests the workspace runs."""
    return setup_tools.coupon_tests() if page == "coupon" else []
OPENS_RULE = ("Some work has a page of its own still: when the sentence is plainly one of these, set opens to its page, give no "
              "stage and ask no question, and the whole sentence goes to that page. A part to be drawn, held and loaded is worked "
              "here, whatever its shape or load: then opens is null.")
# The reason a request that opens a page is kept with, one for each page: what the page and the run record read it by.
OPENS_REASON: dict[str, str] = {page: f"the sentence is set up on the {page} page" for page in OPENS}


def opens_of(state: str, reason: str | None) -> str | None:
    """The page a request opened, read from how it was kept: a request that ended `done` with one of `OPENS_REASON`."""
    return next((page for page, said in OPENS_REASON.items() if state == "done" and reason == said), None)


# A held part that is a design of the library (`sized`, ADR-0215): the CAD agent is on offer with the one step that changes a named
# size of the design. Its stage is its alone, and the part is drawn again between it and the next. Never with no part held.
RESIZE_TOOL = "change_size"
PART_IS_A_DESIGN = ("The part held has named sizes: it is a design of our library, or the engineer's own part rebuilt from its file. A "
                    "change of the part's shape or size is the cad agent's "
                    "stage, alone: it changes named sizes, and the part is drawn again with its setup carried over. A stage after it "
                    "works on the part as drawn again. A study of one named size over several values, for the lightest that passes rules "
                    "the sentence states, is the optimization agent's stage, alone and last: it works on the part as it is set up, and "
                    "the engineer takes one of its values.")
# The same held part: the Optimization agent is on offer too, with the one step that studies a named size over several values (ADR-0224
# amendment 1). Its stage is its own and the request's last, planned in the agent's own call on the setup the stages before it leave
# (`size_study.py`); it waits for the engineer's approval as a plan does, and changes nothing until they take a value.
STUDY_AGENT = "optimization"
STUDY_TOOL = "size_study"
STUDY_TOOL_ID = "start.size_study"


def shape_offer(sized: bool = False) -> dict[str, Any]:
    """The CAD agent as a part's request with no part yet is offered it: the steps of the planner that states a shape, in its words.
    `sized`: as a held part that is a library design is offered it, with the one step that changes a named size."""
    planner = specialists.load(SHAPE_PLANNER)
    names = tuple(name for name in planner.tools_offered("part") if (name == RESIZE_TOOL) == sized)
    if sized:
        words = tool_list.step_words(planner.door, names, "part")  # type: ignore[arg-type]
        spec = specialists.agent(SHAPE_AGENT)
        return {"name": SHAPE_AGENT, "shown_as": spec.shown_as, "does": "Changes a named size of the part's library design; the part is drawn again",
                "only_reads": False, "tools": [{"name": t, "does": words[t][0]} for t in names]}
    words = tool_list.step_words(planner.door, names, "part")  # type: ignore[arg-type]
    spec = specialists.agent(SHAPE_AGENT)
    # what it does here is the planner's line (a shape stated in words), not the agent's own, which speaks of the templates of ADR-0163
    return {"name": SHAPE_AGENT, "shown_as": spec.shown_as, "does": planner.does, "only_reads": False, "tools": [{"name": t, "does": words[t][0]} for t in names]}


def study_offer() -> dict[str, Any]:
    """The Optimization agent as a held part with named sizes (a library design, or rebuilt from its file) is offered it: the one step
    that studies a named size."""
    spec = specialists.agent(STUDY_AGENT)
    tool = tool_list.tool(STUDY_TOOL_ID)
    if STUDY_TOOL_ID not in spec.tools or "part" not in tool.fits:
        raise specialists.SpecialistFileError(f"{STUDY_TOOL_ID} is no tool of {STUDY_AGENT} on a part")
    return {"name": STUDY_AGENT, "shown_as": spec.shown_as, "does": "Studies one named size of the part over several values: "
            "the part is drawn and solved at each, and the lightest that passes is offered", "only_reads": False,
            "tools": [{"name": STUDY_TOOL, "does": tool.words}]}


def is_study_stage(stage: dict[str, Any]) -> bool:
    """A stage that studies a named size of a held library design: the Optimization agent's alone, on a part."""
    return stage.get("agents") == [STUDY_AGENT]


def is_shape_stage(stage: dict[str, Any]) -> bool:
    """A stage that states the part's shape: the CAD agent's alone. It is planned with no part and ends in a part drawn."""
    return stage.get("agents") == [SHAPE_AGENT]


# A part whose damage was worked (ADR-0237 amendment 9): the model that lists the stages is told that the part held has one, and whether
# it has a patch, and nothing else of it. Told nothing, it answered that a new size of the hole was not something the agents here do, and
# gave a sentence that added plies to the agent of the damage alone, which cannot add one.
DAMAGED_RULE = ("The part held has a damage the engineer stated, a hole, a dent, a crack or a burn, and the loads it carries with it were "
                "worked. The damage's size, its depth and where it is are the repair agent's to change, and so are the patch's values and "
                "working the damaged part again. When the sentence also changes the plies, the material, the supports or the loads, the "
                "agents that make those changes go in one stage with the repair agent, since the damaged part is worked on what they "
                "leave. A change of the plies, the material, the supports or the loads alone is the stage of the agents that make it. "
                "A hole drawn in the part's own shape is no damage, and its size is not the repair agent's to change.")


def holds_damage(damaged: dict[str, Any] | None) -> dict[str, Any] | None:
    """What the model that lists the stages is told of the damaged part the page holds (`part_planner.Offer.damaged`): that there is one,
    and whether its last run had a patch. No size, no place and no name of the engineer's file. None where the page holds none."""
    return None if damaged is None else {"rule": DAMAGED_RULE, "with_a_patch": damaged.get("repaired") is not False}


def _held_as(kind: str, part_held: bool, sized: bool) -> None:
    if sized and (not part_held or kind != "part"):
        raise ValueError("only a held part is a library design whose sizes change: sized goes with part_held, on a part")


def offer(kind: str, part_held: bool = True, sized: bool = False) -> list[dict[str, Any]]:
    """The agents on offer on a project of that kind, as the model is shown them, in the order of the planner's file and then the
    read-only agents by name: each with what it does, whether it only reads, and its tools by the name and the sentence its planner
    shows (a read tool's, the list's own). An agent with no tool that fits the kind is not offered. The planner's own tools, which no
    agent owns yet (a coupon's `row`), are any working stage's (`shared`)."""
    _held_as(kind, part_held, sized)
    if sized:  # a held part that is a library design: the CAD agent with the step that changes a size, the Optimization agent with
        # the step that studies one (ADR-0224 amendment 1), then the agents as ever
        return [shape_offer(sized=True), study_offer(), *offer(kind)]
    if not part_held:  # a part's request before its part: the CAD agent first, then the agents as ever
        if kind != "part":
            raise ValueError(f"only a part's request comes before its part, not a {kind}'s")
        return [shape_offer(), *offer(kind)]
    planner = planner_of(kind)
    names = planner.tools_offered(kind)
    words = tool_list.step_words(planner.door, names, kind)  # type: ignore[arg-type]
    owners = planner.owners()
    found: list[dict[str, Any]] = []
    for name in planner.agents:
        spec = specialists.agent(name)
        tools = [{"name": t, "does": words[t][0]} for t in names if owners.get(t) == name]
        if tools:
            found.append({"name": name, "shown_as": spec.shown_as, "does": spec.does, "only_reads": False, "tools": tools})
    for name, tool_id in sorted(READS.get(kind, {}).items()):
        spec = specialists.agent(name)
        tool = tool_list.tool(tool_id)
        if tool.kind != "reads" or tool_id not in spec.tools or kind not in tool.fits:
            raise specialists.SpecialistFileError(f"{tool_id} is no read tool of {name} on a {kind}")
        found.append({"name": name, "shown_as": spec.shown_as, "does": spec.does, "only_reads": True, "tools": [{"name": tool.name, "does": tool.words}]})
    return found


def shared_tools(kind: str) -> list[dict[str, str]]:
    planner = planner_of(kind)
    names = planner.tools_offered(kind)
    words = tool_list.step_words(planner.door, names, kind)  # type: ignore[arg-type]
    return [{"name": t, "does": words[t][0]} for t, owner in planner.owners().items() if owner is None and t in names]


def stages_view(sentence: str, kind: str, refused: dict[str, Any] | None = None, part_held: bool = True, sized: bool = False,
                designs: list[dict[str, Any]] | None = None, damaged: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown to choose the stages: the sentence, the kind of project, the most stages, the agents and the tools any
    working stage has; with a list of its own that was refused, that list and the reasons. Nothing of the project itself, except that a
    part held has a damage that was worked (`holds_damage`, ADR-0237 amendment 9). Before a part is held, `designs` (what `part_start.library_for` finds for the sentence) are shown by name with `LIBRARY_DESIGNS_RULE`."""
    view: dict[str, Any] = {"sentence": sentence, "project": kind, "most_stages": MAX_STAGES, "agents": offer(kind, part_held, sized),
                            "tools_of_any_working_stage": shared_tools(kind)}
    if not part_held:
        view["no_part_yet"] = NO_PART_YET
        view["pages_of_their_own"] = {"rule": OPENS_RULE, "pages": [{"page": page, "takes": takes, "runs": pages_runs(page)}
                                                                    for page, takes in OPENS.items()]}
        if designs:
            view["library_designs"] = {"rule": LIBRARY_DESIGNS_RULE, "designs": library_designs(designs)}
    if sized:
        view["part_is_a_design"] = PART_IS_A_DESIGN
    if part_held and kind == "part" and damaged is not None:
        view["part_is_damaged"] = holds_damage(damaged)
    if refused is not None:
        view["refused"] = refused
    return view


def stages_schema(kind: str, part_held: bool = True, sized: bool = False) -> dict[str, Any]:
    names = [a["name"] for a in offer(kind, part_held, sized)]
    stage = {"type": "object", "additionalProperties": False, "required": ["agents", "does", "words", "from_result"],
             "properties": {"agents": {"type": "array", "items": {"type": "string", "enum": names}},
                            "does": {"type": "string"},
                            "words": {"type": "array", "items": {"type": "string"}},
                            "from_result": {"type": "boolean"}}}
    schema = {"type": "object", "additionalProperties": False, "required": ["stages", "question"],
              "properties": {"stages": {"type": "array", "items": stage}, "question": {"anyOf": [{"type": "string"}, {"type": "null"}]}}}
    if not part_held:  # before a part is held, the sentence may be a page's own work (amendment 21)
        schema["required"].append("opens")
        schema["properties"]["opens"] = {"anyOf": [{"type": "string", "enum": list(OPENS)}, {"type": "null"}]}
    return schema


@dataclass
class Checked:
    """What the checks make of the model's list: the stages when it is kept, the question it asks back, and why it cannot be kept."""

    stages: list[dict[str, Any]] = field(default_factory=list)
    question: str | None = None
    reasons: list[str] = field(default_factory=list)
    opens: str | None = None  # the page whose own work the sentence is (amendment 21)

    @property
    def ok(self) -> bool:
        return not self.reasons


def one_question(question: str) -> str:
    """A question back that asks one thing (amendment 22). The model is told to ask one short question; where it asks a second after
    the first ("Which ply should change? And by how much?"), the first is kept and the rest dropped, so the engineer answers one
    thing and the stages are listed again on that answer. A second part that only goes on with the first's choice ("... the top
    skin? Or the bottom?") is the same question and is kept whole."""
    first, mark, rest = question.strip().partition("?")
    if not mark:
        return question.strip()
    if rest.strip() and not re.match(r"\s*(or|and\s+not)\b", rest, re.IGNORECASE):
        rest = ""
    # a second ask joined on as the question's last clause (", and under what supports and load?") is dropped the same way (amendment 33)
    return _SECOND_ASK.sub("", first).strip() + "?" + rest.rstrip()


_SECOND_ASK = re.compile(r",?\s+and\s+(?:(?:under|with|at|by|on|in|for|to)\s+)?(?:what|which|how|where|when|who)\b[^?]*$", re.IGNORECASE)


# what the Composite agent works with in a stage's words: a ply's constants or strengths, a stiffness or strength unit, a failure
# criterion, or a question about a material (amendment 24). A pressure is a load, not a material's value (amendment 33): kPa, Pa and
# psi are no such unit, and a value said to be a pressure is read as none (`material_work`)
COMPOSITE_WORK = re.compile(r"\b(?:e[12]{1,2}|g(?:12|13|23)|nu\s*_?\s*12|v12|f(?:1t|1c|2t|2c|6|12)|[xy][tc]|s12)\b|ν|modul|stiffness|"
                            r"strength|allowable|densit|\b(?:[mg]pa|[km]si)\b|criteri|tsai|hashin|puck|"
                            r"\bmax(?:imum)?[\s_-]*st(?:ress|rain)\b|material|\bply\s+propert|\bconstants?\b", re.IGNORECASE)
LAYUP_AGENT, COMPOSITE_AGENT, SOLVE_AGENT = "layup", "composite", "fea"
_NUMBER_UNIT = r"\d+(?:[.,]\d+)?\s*(?:[kmg]?pa|[km]si|psi)\b"
_A_PRESSURE = re.compile(rf"\bpressures?\b[^.;,]{{0,40}}?{_NUMBER_UNIT}|{_NUMBER_UNIT}(?:\s+(?:of|uniform|sine|internal|external))*\s+pressure\b", re.IGNORECASE)


def material_work(words: str) -> bool:
    """Whether a stage's words give the Composite agent something to work with (`COMPOSITE_WORK`), a value said to be a pressure set
    aside first ("a pressure of 2 MPa", "2 MPa pressure")."""
    return COMPOSITE_WORK.search(_A_PRESSURE.sub(" ", words)) is not None


def settled_agents(listed: list[Any], offered: set[str], part_held: bool) -> list[Any]:
    """Which agents a stage names, put right by code where the stages' own words decide it (amendment 24), so no second call is spent
    on it. The Composite agent beside the Layup agent is left out of a stage whose words give it nothing to work with: a material
    named by its name alone is the Layup agent's, from the library. Before a part is held, the part to be drawn has no layup: when a
    stage runs the analysis and no stage names the Layup agent, that stage names it too, so its plan can lay the part up or ask for
    the layup. A stage that is no object, or names agents in no list, is left for the checks to refuse."""
    stages = [dict(entry) if isinstance(entry, dict) and isinstance(entry.get("agents"), list) else entry for entry in listed]
    named = [entry for entry in stages if isinstance(entry, dict) and isinstance(entry.get("agents"), list)]
    if not part_held and LAYUP_AGENT in offered and not any(LAYUP_AGENT in entry["agents"] for entry in named):
        for entry in named:
            if SOLVE_AGENT in entry["agents"]:
                entry["agents"] = [LAYUP_AGENT, *entry["agents"]]
                break
    # after the Layup agent is added, so a stage that named the Composite agent in its place is settled the same way (amendment 27)
    for entry in named:
        agents = entry["agents"]
        if COMPOSITE_AGENT in agents and LAYUP_AGENT in agents and not any(material_work(q) for q in _words_of(entry)):
            entry["agents"] = [a for a in agents if a != COMPOSITE_AGENT]
    return stages


def _does_reason(does: Any, sentence: str) -> str | None:
    if not isinstance(does, str) or not does.strip() or "\n" in does.strip():
        return "it says in no one line what it does"
    if len(does.strip()) > MAX_DOES:
        return f"its line is longer than {MAX_DOES} characters"
    stray = stray_numbers(does, sentence)
    if stray:
        return f"its line writes {', '.join(stray)}, which the sentence does not"
    stated = verdict_stated(does)
    if stated:
        return f"its line states a verdict (“{stated}”) before anything has run"
    return None


def plain_line(shown: list[str]) -> str:
    """The line code writes for a stage whose own line cannot be kept (amendment 19): who works, and on what, with no number and no
    verdict. The stage's words carry the work; the line only names it on the card."""
    who = shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} and {shown[-1]}"
    return f"{who} {'works' if len(shown) == 1 else 'work'} on this part of your sentence"


def answered_line(shown: list[str]) -> str:
    """The line of a stage picked up again with the engineer's answer (amendment 23): the line written when the stages were listed
    was written before the answer and may say what the answer changed, so code writes one that says only who works and on what."""
    return f"{plain_line(shown)}, with your answer"


def _words_of(entry: Any) -> list[str]:
    words = entry.get("words") if isinstance(entry, dict) else None
    return [q for q in words if isinstance(q, str)] if isinstance(words, list) else []


def joined(words: list[Any], sentence: str, others: list[str], most: int = MAX_QUOTES) -> list[Any]:
    """A stage's quotes, at most `most` of them (amendment 20). Two quotes the sentence writes with only a space between them are one
    phrase cut in two ("2 kN" and "at x=200" of "2 kN at x=200"), and are always one quote. A list that quotes each value of a written
    list alone ("E1 135 GPa", "E2 9 GPa", ...) carries more quotes than a stage may; the model, told so, quotes the run of the sentence
    that holds them. Code does that here, with no second call: quotes that stand next to each other in the sentence with the fewest
    characters between them (", " before " and ") are joined into the one span of the sentence from the first's start to the last's
    end, then those a little further apart, until no more than `most` are left. A join never takes in words that another stage quotes
    (`others`), nor makes a quote longer than `MAX_QUOTE`. The words carried are then the sentence's own, in its order. When a quote is
    not the sentence's words as written, or no join is left that keeps those rules, the quotes are given back as they came, for the
    checks to refuse; a stage whose quotes no space joins keeps them as the model gave them."""
    if len(words) < 2 or not all(isinstance(q, str) and q.strip() for q in words):
        return words
    spans: list[tuple[int, int]] = []
    for quote in words:
        start = sentence.find(quote.strip())
        if start < 0:
            return words
        spans.append((start, start + len(quote.strip())))
    held = [(start, start + len(q.strip())) for q in others if q.strip() and (start := sentence.find(q.strip())) >= 0]
    spans.sort()

    def joins(run: tuple[int, int], after: tuple[int, int]) -> bool:
        return (max(run[1], after[1]) - run[0] <= MAX_QUOTE
                and not any(a < after[0] and b > run[1] for a, b in held))  # no word another stage quotes lies between them

    phrases = [spans[0]]  # a phrase cut at a space is one quote, however many quotes the stage has
    for after in spans[1:]:
        if not sentence[phrases[-1][1]:after[0]].strip() and joins(phrases[-1], after):
            phrases[-1] = (phrases[-1][0], max(phrases[-1][1], after[1]))
        else:
            phrases.append(after)
    if len(phrases) == len(spans) and len(spans) <= most:
        return words
    spans = phrases
    while len(spans) > most:
        gaps = [after[0] - run[1] for run, after in zip(spans, spans[1:]) if joins(run, after)]
        if not gaps:
            return words
        widest = min(gaps)  # every pair this close is joined at once, so a written list becomes one quote, not a quote and its tail
        runs = [spans[0]]
        for after in spans[1:]:
            if after[0] - runs[-1][1] <= widest and joins(runs[-1], after):
                runs[-1] = (runs[-1][0], max(runs[-1][1], after[1]))
            else:
                runs.append(after)
        spans = runs
    return [sentence[start:end] for start, end in spans]


_CLAUSE = re.compile(r"[.;:,!?](?=\s)|\n")  # where a clause ends: a mark and a space after it, so no decimal point
_JOINS_ON = re.compile(r"(?:\s|(?:and|or|but|then|plus|with)\s)*", re.IGNORECASE)


def named(words: list[Any], sentence: str, others: list[str]) -> list[Any]:
    """A stage's quotes, each that begins at a value carrying the words its clause names the value with (amendment 36). "480 N/m for the
    fibre in tension", quoted from "... S 90 MPa, and fracture energies 480 N/m for the fibre in tension", has lost what the value is:
    the planner that is given the quote, and the patterns that read a value by its name, no longer know it. The quote is begun at the
    start of its clause instead, in the sentence's own words. A length, an angle or a per cent is left as quoted, since what it
    measures is written after it ("5 mm long"); so is a value the sentence writes twice, one with another number before it in its
    clause, one whose words a quote holds already, and one that would grow past `MAX_QUOTE`."""
    spans = [(at, at + len(q.strip())) for q in [*words, *others] if isinstance(q, str) and q.strip() and (at := sentence.find(q.strip())) >= 0]
    kept: list[Any] = []
    for quote in words:
        kept.append(quote)
        plain = quote.strip() if isinstance(quote, str) else ""
        if not re.match(r"[-+]?\d", plain) or sentence.count(plain) != 1:
            continue
        first = next(iter(account.not_placed(plain, [])), "")
        if " " not in first or first.rsplit(" ", 1)[1].lower() in SHAPE_UNITS or not plain.startswith(first.split(" ", 1)[0]):
            continue
        start = sentence.index(plain)
        if any(a < start < b for a, b in spans):
            continue
        begins = max([0, *(m.end() for m in _CLAUSE.finditer(sentence, 0, start)), *(b for _, b in spans if b <= start)])
        begins = _JOINS_ON.match(sentence, begins, start).end()
        name = sentence[begins:start]
        if re.search(r"[^\W\d_]", name) and not re.search(r"\d", name) and start + len(plain) - begins <= MAX_QUOTE:
            kept[-1] = sentence[begins:start + len(plain)]
    return kept


def check_stages(raw: dict[str, Any], sentence: str, kind: str, part_held: bool = True, sized: bool = False,
                 plain_lines: bool = False, whole: bool = False) -> Checked:
    """The model's list read by code (the header's rules): a question alone, or one to `MAX_STAGES` stages, each of agents on offer, an
    agent that only reads alone in its stage, the words quotes of the sentence, the line with no number of its own and no verdict, no
    stage waiting on a result that no earlier stage gives, and no two working stages in a row with no result between them. Whether a
    stage only reads, and so needs no approval, is read from its agents here, never from the model. Before a part is held, the first
    stage is the CAD agent's alone and no other holds it: the part it states is drawn between it and the next, which is why the next
    working stage is not one stage with it. With `plain_lines`, a stage's line that fails its rules is replaced by `plain_line` and
    is no reason to refuse the list: the model's second list is read so (`make_stages`). Before a part is held, the answer may instead
    name a page of its own (`opens`, amendment 21), with no stage and no question; it is refused with either, and with a page not on
    offer, on the first read and the second alike. With `whole`, a lone stage that works is to be given the whole sentence
    (`whole_for_one`), and how many quotes it carries is no reason to refuse the list (amendment 34)."""
    found = Checked()
    offered = {a["name"]: a for a in offer(kind, part_held, sized)}
    question = raw.get("question")
    listed = raw.get("stages")
    if not isinstance(listed, list):
        listed = []
    opens = raw.get("opens")
    if opens is not None:  # the sentence is a page's own work (amendment 21): that alone, and only where it was offered
        if part_held or opens not in OPENS:
            found.reasons.append(f"opens names {opens!r}, which is not a page on offer here" if isinstance(opens, str) and opens
                                 else "opens names no page")
        elif opens == "coupon" and past_first_ply(sentence):
            found.reasons.append("opens names the coupon page, which stops at the first ply failure, and the sentence asks for what comes "
                                 "after it: the strip is a part worked here, its shape the first stage")
        if listed or question is not None:
            found.reasons.append("the list opens a page of its own and also lists stages or asks a question: it does one of the three")
        if found.ok:
            found.opens = opens
        return found
    if question is not None:
        if not isinstance(question, str) or not question.strip():
            found.reasons.append("the question back has no words")
        else:
            reason = asked_back_reason(question, sentence)
            if reason:
                found.reasons.append(reason)
            if listed:
                found.reasons.append("the list holds stages and asks a question: it does one or the other")
        if found.ok:
            # a part's walls asked for thicker are asked for their layup, as its planner asks (ADR-0171 amendment 29); a part drawn at named
            # sizes may mean one of them, so its question stands
            asked = thicker_question(sentence, question) if kind == "part" and part_held and not sized else None
            found.question = asked or one_question(question)[:MAX_QUESTION]
        return found
    if not listed:
        found.reasons.append(NO_STAGE)
        return found
    if len(listed) > MAX_STAGES:
        found.reasons.append(f"the list has {len(listed)} stages; a request has {MAX_STAGES} at most")
        return found
    listed = settled_agents(listed, set(offered), part_held)
    before_reads = False
    before_works = False
    before_shape = False
    for n, entry in enumerate(listed, 1):
        entry = entry if isinstance(entry, dict) else {}
        agents = entry.get("agents")
        agents = [a for a in agents if isinstance(a, str)] if isinstance(agents, list) else []
        from_result = entry.get("from_result") is True
        words = entry.get("words")
        words = list(words) if isinstance(words, list) else []
        others = [q for m, other in enumerate(listed, 1) if m != n for q in _words_of(other)]
        words = named(joined(words, sentence, others), sentence, others)
        unknown = [a for a in agents if a not in offered]
        if not agents:
            found.reasons.append(f"stage {n} names no agent")
            continue
        if unknown:
            found.reasons.append(f"stage {n} names {', '.join(unknown)}, which is not on offer here")
            continue
        if len(set(agents)) != len(agents):
            found.reasons.append(f"stage {n} names one agent twice")
            continue
        only_reads = [a for a in agents if offered[a]["only_reads"]]
        if only_reads and len(agents) > 1:
            found.reasons.append(f"stage {n} puts {', '.join(only_reads)}, which only reads, with other agents: it has a stage of its own")
            continue
        reads = bool(only_reads)
        if sized and SHAPE_AGENT in agents and agents != [SHAPE_AGENT]:
            found.reasons.append(f"stage {n} puts cad with other agents: a change of the part's sizes is a stage of its own, and the part "
                                 "is drawn again before the next")
            continue
        study = sized and agents == [STUDY_AGENT]
        if sized and STUDY_AGENT in agents and not study:
            found.reasons.append(f"stage {n} puts {STUDY_AGENT} with other agents: a study of a size is a stage of its own")
            continue
        if study and n != len(listed):
            found.reasons.append(f"stage {n} is the study of a size, which comes last: the engineer takes one of its values before "
                                 "anything more is worked on the part")
        if not part_held and (agents == [SHAPE_AGENT]) != (n == 1):
            found.reasons.append("no part is held yet: stage 1 is the cad agent's alone, stating the shape" if n == 1
                                 else f"stage {n} names cad, whose one stage is the first: the part is drawn once")
            continue
        does = _does_reason(entry.get("does"), sentence)
        if does and plain_lines:
            entry = {**entry, "does": plain_line([offered[a]["shown_as"] for a in agents])}
        elif does:
            found.reasons.append(f"stage {n}: {does}")
        alone = whole and len(listed) == 1 and not reads  # it is given the whole sentence (`whole_for_one`), so how many quotes it has decides nothing (amendment 34)
        if len(words) > MAX_QUOTES and not alone:
            found.reasons.append(f"stage {n} carries {len(words)} quotes; a stage carries {MAX_QUOTES} at most")
        for quote in words[:MAX_QUOTES]:
            reason = _quote_reason(quote, sentence)
            if reason:
                found.reasons.append(f"stage {n}: {reason}")
        if from_result and n == 1:
            found.reasons.append("stage 1 waits on a result, and no stage is before it")
        if from_result and reads:
            found.reasons.append(f"stage {n} only reads the project as it stands: it waits on no result")
        confirms = reads and agents[0] in CONFIRMS
        if confirms and not words:
            found.reasons.append(f"stage {n} is {agents[0]}'s: {NO_TARGET}")
        last = [a for a in agents if a in LAST]
        if last and n != len(listed):
            found.reasons.append(f"stage {n} is {last[0]}'s, which comes last: it tells what the stages before it did")
        if not reads and not from_result and not words:
            found.reasons.append(f"stage {n} carries no words of the sentence and waits on no result, so it has nothing to do")
        # a study is planned in its own call on the setup the stage before it leaves, so it follows a working stage as a stage of its own
        if not reads and not from_result and before_works and not before_reads and not (not part_held and n == 2) and not before_shape and not study:
            found.reasons.append(f"stages {n - 1} and {n} work on the same model with no result between them: they are one stage")
        before_reads, before_works = reads, not reads
        before_shape = sized and agents == [SHAPE_AGENT]  # the part is drawn again between that stage and the next
        found.stages.append({
            "n": n, "id": str(uuid.uuid4()), "agents": agents, "shown": [offered[a]["shown_as"] for a in agents],
            "does": str(entry.get("does") or "").strip(), "words": [str(q).strip() for q in words if isinstance(q, str)],
            "from_result": from_result, "only_reads": reads, "approval": "none" if reads and not confirms else "engineer", "state": "planned",
            "plan": None, "run": None, "facts": None, "note": None})
    if not found.ok:
        found.stages = []
    return found


def left_out(sentence: str, stages: list[dict[str, Any]], answer: str | None = None, sizes_mm: list[Decimal] | None = None) -> list[str]:
    """The quantities the sentence writes that no stage carries (amendment 16): each number written with a unit or a per cent sign,
    and each layup in brackets, that stands in no stage's words, as written, in order, once each (`account.not_placed` on the words
    alone). A number with no unit is not looked for: a count or a step's number is often the model's to leave. Nothing is read of
    what a quantity means; a stage carries one by quoting it. `answer`: the engineer's answer to a stage's question, which the first
    working stage is given whatever the list quotes (`carry_answer`). `sizes_mm`: the lengths of the part held, as its map states
    them: a length of the sentence that is one of them is the part's own, as `account` counts it."""
    words = [*(word for stage in stages for word in stage["words"]), *([answer] if answer else [])]
    return [shown for shown in account.not_placed(sentence, words, sizes_mm or []) if shown.startswith("[") or shown.endswith("%") or " " in shown]


# Units a shape is written in: a quantity of the sentence in any other unit (a load, a pressure, a stiffness), or a layup in brackets,
# is work the CAD agent cannot do (amendment 29).
SHAPE_UNITS = frozenset({"mm", "cm", "m", "in", "inch", "inches", "ft", "°", "deg", "degree", "degrees", "%"})


def beyond_shape(sentence: str, sizes_mm: list[Decimal] | None = None) -> list[str]:
    """The quantities a sentence writes that are no shape's: each layup in brackets and each number with a unit that is no length,
    angle or per cent, as written (`account.not_placed` on the sentence with nothing placed)."""
    found = []
    for shown in account.not_placed(sentence, [], sizes_mm or []):
        if shown.startswith("[") or (" " in shown and shown.rsplit(" ", 1)[1].lower() not in SHAPE_UNITS):
            found.append(shown)
    return found


def whole_for_one(found: Checked, sentence: str, sizes_mm: list[Decimal] | None = None) -> Checked:
    """A list of one stage that works carries the whole sentence (amendment 28). No other stage can take the words its quotes leave
    out, so a clause the quotes drop is work no agent is ever given: a list of results asked for, cut down to one of them, ends with
    the rest unanswered and nothing said. The sentence is the engineer's own words, as every quote is, so the planner's guards read
    it as they read a quote. A stage that only reads, and every list of two stages or more, keeps the quotes it was given.

    A lone stage of the CAD agent states or changes a shape and nothing else. Where the sentence writes a quantity that is no shape's
    (`beyond_shape`: a load, a pressure, a layup), no agent of the list will ever work with it, whatever the stage quotes, and the
    request would end once the part is drawn: the list is refused with those quantities named, so it is made again with the stage
    that takes them (amendment 29). Where it writes none, the lone CAD stage is given the whole sentence like any other."""
    if not (found.ok and len(found.stages) == 1 and not found.stages[0]["only_reads"] and sentence.strip()):
        return found
    if found.stages[0]["agents"] == [SHAPE_AGENT]:
        beyond = beyond_shape(sentence, sizes_mm)
        if beyond:
            found.reasons.append(f"the list is the cad agent's stage alone, and the sentence writes {', '.join(beyond)}, which a shape "
                                 "does not take: list after it the stage of the agents that work with them")
            found.stages = []
            return found
    found.stages[0]["words"] = [sentence.strip()]
    return found


def check_carried(found: Checked, sentence: str, answer: str | None = None, sizes_mm: list[Decimal] | None = None) -> Checked:
    """A list the other checks keep, refused when its stages leave a quantity of the sentence in no stage's words (`left_out`): the
    request would end with that part of the statement worked by no agent, and nothing said."""
    if found.ok and found.stages:
        left = left_out(sentence, found.stages, answer, sizes_mm)
        if left:
            found.reasons.append(f"the stages leave out {', '.join(left)}: every quantity the sentence writes is quoted in the words of "
                                 "a stage, the stage whose agents work with it")
            found.stages = []
    return found


def answers_alone_failed(steps: list[dict[str, Any]]) -> bool:
    """Whether a plan stopped only because answers could not be read from its result (amendment 18): every step that failed is an
    answer, which comes after the run, so the run ended and planning the stage again would only plan the same work once more."""
    failed = [s for s in steps if isinstance(s, dict) and s.get("state") == "failed"]
    return bool(failed) and all(s.get("tool") == "answer" for s in failed)


def plan_again(stage: dict[str, Any], steps: list[dict[str, Any]], reason: str | None) -> bool:
    """A stage whose plan was refused, or stopped at a step when it was applied, set to be planned once more (amendment 16): True, and
    the stage holds what its planner is given back (`given_back`: that plan's steps as they ended and why it failed), counts the try
    and names the plan it replaces; False when the stage has had its `MAX_TRIES`, and it fails as before. The planner reads the model
    as it stands, so the steps that were applied before the one that failed are told as applied."""
    tried = list(stage.get("again", []))
    if len(tried) + 1 >= MAX_TRIES:
        return False
    why = (reason or "the plan stopped").strip()
    shown = [{"tool": s.get("tool"), "line": s.get("line"), "quote": s.get("quote"), "state": s.get("state"), "note": s.get("note")}
             for s in steps if isinstance(s, dict)]
    failed = next((n for n, s in enumerate(shown, 1) if s["state"] == "failed"), None)
    done = [n for n, s in enumerate(shown, 1) if s["state"] == "done"]
    reasons = [f"step {failed} failed when it was applied: {why}" if failed else why]
    if done:
        reasons.append(f"step{'s' if len(done) > 1 else ''} {', '.join(map(str, done))} {'were' if len(done) > 1 else 'was'} applied "
                       "before it and the model stands as changed: plan what is still to do")
    stage.update(state="planned", again=[*tried, why], given_back={"plan": shown or None, "reasons": reasons},
                 replaced=[*stage.get("replaced", []), *([stage["plan"]] if stage.get("plan") else [])])
    return True


def left_undone(plan: Any) -> list[str]:
    """The words of a refused plan's stage that no tool of the stage's agents covers, as its planner listed them (`not_offered`); none
    for a plan refused for anything else. `plan` is the plan as kept or as answered: its state and the words it left unread."""
    get = plan.get if isinstance(plan, dict) else lambda key: getattr(plan, key, None)
    if get("state") != "refused":
        return []
    parts = [part if isinstance(part, dict) else part.model_dump() for part in get("unread") or []]
    return [part["quote"] for part in parts if part.get("reason") == "not_offered"]


def agents_again(assistant: Any, stage: dict[str, Any], left: list[str], kind: str, calls: list, sized: bool = False,
                 damaged: dict[str, Any] | None = None) -> bool:
    """A stage whose agents have no tool for words it carries (`left`) is given its agents again, once (ADR-0237 amendment 9): the model is
    shown its choice with those words and lists the stage anew, on the stage's own words. True, and the stage holds the agents it had
    with the ones added, when the new list is one working stage that adds an agent. Otherwise False, and the stage keeps its agents:
    those had the tools of their work, so none is taken away, and a change of the part's shape is a stage of its own that another
    stage does not turn into. The stage is planned again on its last try either way (`plan_again`)."""
    if not left or stage.get("agents_before") or stage["only_reads"]:
        return False
    sentence = sentence_of(stage["words"])
    mine = {key: stage[key] for key in ("agents", "does", "words")}
    refused = {"list": {"stages": [{**mine, "from_result": False}], "question": None},
               "reasons": [f"the agents of the stage, {', '.join(stage['agents'])}, have no tool for {'; '.join(f'“{words}”' for words in left)}: "
                           "give the one stage again with every agent whose tools its words need"]}
    reading = _billed(calls, assistant.stages(stages_view(sentence, kind, refused, sized=sized, damaged=damaged), stages_schema(kind, sized=sized),
                                              specialists.orchestrator().instructions("stages")))
    if reading.raw is None:
        return False
    found = check_stages(reading.raw, sentence, kind, sized=sized, plain_lines=True, whole=True)
    if not found.ok or len(found.stages) != 1 or found.stages[0]["only_reads"]:
        return False
    picked = set(found.stages[0]["agents"]) - set(stage["agents"])
    if not picked or (sized and picked & {SHAPE_AGENT, STUDY_AGENT}):
        return False
    both = [a for a in offer(kind, sized=sized) if a["name"] in picked or a["name"] in stage["agents"]]
    stage.update(agents_before=stage["agents"], agents=[a["name"] for a in both], shown=[a["shown_as"] for a in both], does=found.stages[0]["does"])
    if stage.get("given_back"):
        stage["given_back"]["reasons"].append(f"the stage now also has the tools of the agents added to it: {', '.join(sorted(picked))}")
    return True


REFUSED_LEAD = "No plan for this stage passed the checks, so nothing was changed"
REFUSED_NEXT = "Say that part again in other words, or set it yourself on the page"


def refused_words(reason: str | None) -> str:
    """Why a stage stopped once its last plan was refused (amendment 30), as the engineer reads it: that no plan passed and nothing was
    changed, what the check found in the checker's own words, and what the engineer can do next. Its planner is given the reason alone."""
    found = (reason or "").strip().rstrip(".")
    return f"{REFUSED_LEAD}. What the check found: {found}. {REFUSED_NEXT}." if found else f"{REFUSED_LEAD}. {REFUSED_NEXT}."


@dataclass
class Staged:
    """What a request comes to at its start: a list of stages, a question asked back, a list refused with the reasons, or no reading."""

    state: str
    stages: list[dict[str, Any]] = field(default_factory=list)
    question: str | None = None
    reason: str | None = None
    writer: str = "template"
    model: str | None = None
    version: str | None = None  # the orchestrator's version that listed the stages, when they are picked up from an earlier request
    opens: str | None = None  # the page the sentence goes to whole, when it is that page's own work (amendment 21)


def _twice(assistant: Any, calls: list, view: Callable[[dict[str, Any] | None], dict[str, Any]], schema: dict[str, Any], system: str,
           check: Callable[[dict[str, Any]], Any], key: str, check_again: Callable[[dict[str, Any]], Any] | None = None
           ) -> tuple[Any | None, Any, str | None]:
    """One call, and one more with the reasons when its answer fails the checks (as a plan's, `planner.plan_with`). The reading, what
    the checks made of it, and why there is none. Every call made is added to `calls`."""
    reading = _billed(calls, assistant.stages(view(None), schema, system))
    if reading.raw is None:
        return None, None, reading.reason
    checked = check(reading.raw)
    if not checked.ok:
        again = _billed(calls, assistant.stages(view({key: reading.raw, "reasons": checked.reasons}), schema, system))
        if again.raw is None:
            return reading, checked, None
        reading, checked = again, (check_again or check)(again.raw)
    return reading, checked, None


def answer_of(earlier: str, sentence: str) -> str | None:
    """The engineer's answer to a question back, when `sentence` is the earlier sentence with the answer written after it (as each
    page sends an answer: the sentence the question belongs to, a full stop, the answer): the words after it, or None when the
    sentence is not that one continued, or the answer is longer than a quote may be."""
    base = earlier.strip().rstrip(".").rstrip()
    said = sentence.strip()
    if not base or not said.startswith(base):
        return None
    rest = said[len(base):]
    if rest[:1] not in (".", " ", "\n", "\t"):
        return None
    answer = rest.lstrip(". \n\t").strip()
    return answer if answer and len(answer) <= 400 else None


def carry_answer(stages: list[dict[str, Any]], answer: str | None) -> list[dict[str, Any]]:
    """The answer to a stage's question carried to the stage that is planned first (amendment 14): the first stage that works takes
    the answer as its last words, unless a stage already quotes it. The list is the model's, and it may leave the answer out, a few
    words that say nothing alone; the planner that asked would then be given the same words as before and ask again. The answer is
    the engineer's own words, written in the sentence, so the stage still carries quotes alone; it may be one more than `MAX_QUOTES`."""
    if not answer or any(quotes(answer, word) for stage in stages for word in stage["words"]):
        return stages
    for stage in stages:
        if not stage["only_reads"]:
            stage["words"] = [*stage["words"], answer]
            break
    return stages


# what a stage holds as the orchestrator listed it, before any work: a stage picked up again starts from these (`resume`)
LISTED = ("n", "agents", "shown", "does", "words", "from_result", "only_reads", "approval")


def resume(earlier: list[dict[str, Any]], answer: str | None) -> list[dict[str, Any]] | None:
    """The stages of a request that ended with a stage's question, picked up again with the engineer's answer (amendment 17), so the
    sentence is not listed again and no stage is worked twice: each stage that ended before the one that asked is kept as it ended (its
    plan, run and facts with it: its change stands on the model); the stage that asked starts again as it was listed, with the words
    it was to be planned with and the answer after them (`answered`) and a line code writes (`answered_line`, amendment 23), and is planned at once, never chosen again from what the stages
    before it found; the stages after it as listed. None when there is no answer, or the stage the request stands at is not a working
    stage whose plan asked: the sentence is then listed afresh (amendment 14)."""
    asked = current(earlier) if answer else None
    if asked is None or asked["state"] != "planned" or not asked.get("plan") or asked["only_reads"] or confirms(asked):
        return None
    stages: list[dict[str, Any]] = []
    for stage in earlier:
        if stage["n"] < asked["n"]:
            stages.append(dict(stage))
            continue
        fresh = {key: stage[key] for key in LISTED}
        fresh.update(id=str(uuid.uuid4()), state="planned", plan=None, run=None, facts=None, note=None)
        if stage["n"] == asked["n"]:
            if answer not in fresh["words"]:  # after the words it answers, also where they write the same word of something else (ADR-0184 amendment 48)
                fresh["words"] = [*fresh["words"], answer]
            fresh["answered"] = answer
            fresh["does"] = answered_line(fresh["shown"])
        stages.append(fresh)
    return stages


def make_stages(assistant: Any, sentence: str, kind: str, calls: list, part_held: bool = True, answer: str | None = None,
                sized: bool = False, sizes_mm: list[Decimal] | None = None, designs: list[dict[str, Any]] | None = None,
                damaged: dict[str, Any] | None = None) -> Staged:
    """The stages for a sentence on a project of that kind: `staged`, a `question` asked back, `refused` with why, or `unavailable`
    with no model (the page then asks the open page's planner as before). `answer` is the part of the sentence that answers a stage's
    question back, when it does (`answer_of`): the first working stage carries it (`carry_answer`). A list of one stage that works
    carries the whole sentence (`whole_for_one`, amendment 28). A list that leaves a quantity of
    the sentence in no stage is refused like any other fault of a list, so the model is asked once more with what it left out
    (`check_carried`, amendment 16); `sizes_mm` are the held part's own lengths. Before a part is held, a sentence that is a page's own
    work ends `done` with that page (`opens`) and its fixed reason, and no stage (amendment 21); `designs` are the library's designs
    close to the sentence, shown by name before a part is held (ADR-0215 amendment 3). `damaged` is the damaged part the page holds, of
    which the model is told only that it is there (`holds_damage`)."""
    sentence, answer = decimal_points(sentence, fractions=False), None if answer is None else decimal_points(answer, fractions=False)
    system = specialists.orchestrator().instructions("stages")
    def check(raw: dict[str, Any], plain_lines: bool = False) -> Checked:
        return check_carried(whole_for_one(check_stages(raw, sentence, kind, part_held, sized, plain_lines, whole=True), sentence, sizes_mm), sentence, answer,
                             sizes_mm)

    # the second list's lines are put right by code where they fail (amendment 19): a line is the card's label, never the work
    reading, checked, reason = _twice(assistant, calls, lambda refused: stages_view(sentence, kind, refused, part_held, sized, designs, damaged),
                                      stages_schema(kind, part_held, sized), system, check, "list", lambda raw: check(raw, True))
    if reading is None:
        return Staged("unavailable", reason=reason)
    if not checked.ok:
        return Staged("refused", reason=reason_of(checked.reasons))
    if checked.opens is not None:  # the request ends here, well: the page takes the whole sentence (amendment 21)
        return Staged("done", reason=OPENS_REASON[checked.opens], writer=reading.writer, model=reading.model, opens=checked.opens)
    if checked.question is not None:
        return Staged("question", question=checked.question, writer=reading.writer, model=reading.model)
    return Staged("staged", stages=carry_answer(checked.stages, answer), writer=reading.writer, model=reading.model)


def one_stage(agents: list[str], does: str, sentence: str, kind: str) -> Staged | None:
    """A sentence whose one stage code knows from what the page holds, with no call to the model: the stage as a list of the model's
    would make it, read by the same checks (`check_stages`), and carrying the whole sentence. None where they refuse it."""
    found = check_stages({"question": None, "stages": [{"agents": agents, "does": does, "words": [sentence.strip()], "from_result": False}]}, sentence, kind)
    return Staged("staged", stages=found.stages) if found.ok else None


# ----------------------------------------------------------------------------------------------- what a stage found, and the next one

def strings(value: Any) -> list[str]:
    """Every sentence among a stage's facts: its text values, however deep."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in strings(v)]
    return []


def plan_facts(plan_state: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    """What a stage's plan came to, as the next stage may be shown it: how the plan ended, and each step's line, state and note, which
    the server and the page wrote from results. Never a change's own values, which the line already says."""
    return {"plan": plan_state, "steps": [{"tool": s.get("tool"), "line": s.get("line"), "state": s.get("state"), "note": s.get("note")} for s in steps]}


def ended_stages(stages: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    return [{"n": s["n"], "agents": s["agents"], "does": s["does"], "state": s["state"], "facts": s["facts"]} for s in stages if s["n"] < n]


def next_view(sentence: str, stages: list[dict[str, Any]], n: int, refused: dict[str, Any] | None = None) -> dict[str, Any]:
    stage = stages[n - 1]
    view: dict[str, Any] = {"sentence": sentence, "ended": ended_stages(stages, n),
                            "next": {"n": n, "agents": stage["agents"], "does": stage["does"], "words_of_the_sentence": stage["words"]}}
    if refused is not None:
        view["refused"] = refused
    return view


def next_schema() -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": ["action", "quotes", "because"],
            "properties": {"action": {"type": "string", "enum": list(ACTIONS)}, "quotes": {"type": "array", "items": {"type": "string"}},
                           "because": {"anyOf": [{"type": "string"}, {"type": "null"}]}}}


@dataclass
class Next:
    """What the next stage does, once checked: go with the words it carries, be skipped, or the request stopped, with the fact quoted."""

    action: str = "go"
    words: list[str] = field(default_factory=list)
    because: str | None = None
    reasons: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.reasons


def _quoted_from(quote: Any, sources: list[str]) -> bool:
    return isinstance(quote, str) and bool(quote.strip()) and len(quote) <= 400 and any(quotes(quote, source) for source in sources)


def check_next(raw: dict[str, Any], sentence: str, stages: list[dict[str, Any]], n: int) -> Next:
    """The model's answer for a stage that waits on a result, read by code: with `go`, quotes, each a span of a sentence among the
    earlier stages' facts or of the engineer's sentence, and one of the facts' at least (a stage that takes nothing from a result does
    not wait on one); with `skip` or `stop`, one quote of the facts that shows why, and no quotes. The stage then carries the quotes
    chosen and, after them, the words of the sentence its list gave it."""
    found = Next()
    facts = [s for stage in stages if stage["n"] < n for s in strings(stage["facts"])]
    action = raw.get("action")
    quotes = raw.get("quotes") if isinstance(raw.get("quotes"), list) else []
    because = raw.get("because")
    if action not in ACTIONS:
        found.reasons.append("the action is go, skip or stop")
        return found
    found.action = action
    if action == "go":
        if not quotes:
            found.reasons.append("it goes on with no quote of what was found")
        if len(quotes) > MAX_QUOTES:
            found.reasons.append(f"it carries {len(quotes)} quotes; a stage carries {MAX_QUOTES} at most")
        for quote in quotes[:MAX_QUOTES]:
            if not _quoted_from(quote, [*facts, sentence]):
                found.reasons.append(f"“{str(quote)[:60]}” is words of neither the facts nor the sentence")
        if quotes and not any(_quoted_from(q, facts) for q in quotes):
            found.reasons.append("no quote is from the facts, and this stage waits on what was found")
        if found.ok:
            chosen = [q.strip() for q in quotes]
            found.words = chosen + [w for w in stages[n - 1]["words"] if _plain(w) not in {_plain(q) for q in chosen}]
        return found
    if quotes:
        found.reasons.append(f"a stage that is to {action} carries no quotes")
    if not _quoted_from(because, facts):
        found.reasons.append(f"to {action}, because quotes the fact that shows it, and these words are not among the facts")
    else:
        found.because = because.strip()
    return found


def make_next(assistant: Any, sentence: str, stages: list[dict[str, Any]], n: int, calls: list) -> tuple[Next | None, str | None]:
    """What stage `n` does, asked of the model once the stages before it have ended; None with the reason when no model answered."""
    sentence = decimal_points(sentence, fractions=False)  # as the list of stages read it (ADR-0139 amendment 6)
    system = specialists.orchestrator().instructions("next")
    reading, checked, reason = _twice(assistant, calls, lambda refused: next_view(sentence, stages, n, refused), next_schema(), system,
                                      lambda raw: check_next(raw, sentence, stages, n), "answer")
    if reading is None:
        return None, reason or "the next stage could not be chosen"
    return checked, None


def sentence_of(words: list[str]) -> str:
    """A stage's words as its planner reads them: its quotes in order, each a sentence."""
    return " ".join(w.strip().rstrip(".") + "." for w in words if w.strip())


# ----------------------------------------------------------------------------------------------- the limits and the request's state

def capped_reason(calls_made: int, spent: Decimal, cap: Decimal) -> str | None:
    """Why a request may ask the model no more: its calls reached `MAX_CALLS`, or their cost at the price list reached the cap."""
    if calls_made >= MAX_CALLS:
        return CAPPED_CALLS
    if spent >= cap:
        return CAPPED_COST
    return None


def confirms(stage: dict[str, Any]) -> bool:
    """Whether a stage is one that only reads and waits for the engineer all the same (`CONFIRMS`)."""
    return bool(stage.get("only_reads")) and stage["agents"][0] in CONFIRMS


VERIFICATION_ENDED = ("matched", "cannot match", "round limit", "cannot compare")  # `verification.ENDED`; the test holds the two equal
RULE_NOT_THERE = "This stage has no pass rule to confirm yet: answer its question first."
STEP_RUNNING = "The step this stage offered is approved and running: its round is worked once it ends."
STAGE_COMPARED = ("This rule was confirmed and compared, so it is not changed now: ask again, in a new sentence, to hold the result "
                  "against another.")


def verification_facts(held: dict[str, Any]) -> dict[str, Any]:
    """What a verification stage found, as a later stage may be shown it and quote from it: the rule's lines, and of the last round
    its number, its state and its answer in sentences. Never the rule's quotes or a round's checks whole, which the stage keeps."""
    rule = held.get("rule") or {}
    rounds = held.get("rounds") or []
    last = rounds[-1] if rounds else {}
    return {"tool": "verification", "state": last.get("state") or ("rule proposed" if rule else "question"), "round": last.get("n"),
            "lines": [*(rule.get("lines") or []), *(rule.get("article_lines") or [])], "answer": list(last.get("answer") or []),
            "question": held.get("question")}


def round_asked(held: dict[str, Any], plan_state: str | None) -> tuple[str | None, str | None]:
    """What the engineer's word to go on means for a verification stage that waits, and why not when it cannot: `confirm` (the
    rule's first round: the yes to the rule), `go on` (the round before asked a question, and the answer is to check further), or
    `decline` (the round before offered a step whose plan is not approved: go on without it). A stage with no rule yet, a step that is
    approved and running, and a verification that ended take no round."""
    rounds = held.get("rounds") or []
    if not held.get("rule"):
        return None, RULE_NOT_THERE
    if not rounds:
        return "confirm", None
    if rounds[-1].get("state") in VERIFICATION_ENDED:
        return None, STAGE_COMPARED
    if plan_state is None:
        return "go on", None
    if plan_state == "proposed":
        return "decline", None
    return None, STEP_RUNNING


def current(stages: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The stage a request stands at: the first that has not ended."""
    return next((s for s in stages if s["state"] in ("planned", "waiting")), None)


def state_of(stages: list[dict[str, Any]]) -> str:
    """A request's state from its stages: stopped once one failed, done once every one ended, waiting on the engineer or a run while one
    stage's plan is open, working otherwise (the page asks for the next step)."""
    if any(s["state"] == "failed" for s in stages):
        return "stopped"
    stage = current(stages)
    if stage is None:
        return "done"
    return "waiting" if stage["state"] == "waiting" else "working"
