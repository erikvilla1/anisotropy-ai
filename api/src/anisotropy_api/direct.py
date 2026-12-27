"""A simple question answered from the hand-worked solvers, with every number written by code (ADR-0248). No model is asked here.

`Direct` holds one message. An AI calls `solve` (a solver, with values of the message) and `step` (a simple step of `direct_steps`), sees the named results or why
there are none, and ends with `reply`: for each thing asked, the words that ask it and the ids of the results that answer it. The reply is refused, with why, until it
answers every part, and until a factor of safety the message states is in every margin and allowable it shows. The text is then made here: name, value and unit of each result,
what each load was taken to be on, and every value used under the name it was used as. A value the message's own words give another name is refused (`direct_names`).

A laminate is not offered yet: its solver's fix for a value left out (PR 1011) has to be in first.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from typing import Any

from anisotropy_engine.bolted import Bolted, bolted_missing, bolted_report, describe_bolted, one_bolt
from anisotropy_engine.joint import Joint, MissingValues, describe_joint, joint_report

from .bolted_planner import _ROWS_SAID, check_bolted_plan, fastener_sizes, inch_marks
from .bolted_words import _BOLT_NAMED, _BOLTS_COUNTED, _COUNTED, NO_FACTOR, Written, _as_factors, _factored, _alike, _numbers_said, _places, left_over, said_left, sets_a_factor
from .direct_always import IN_THE_SOLVER, WHERE, a_bolt_out, bonds_line, factor_line, second_factor, which_factor, which_lap, whole_line, with_all_whole
from .direct_bare import AVERAGE, AVERAGE_STRENGTH, averages, bare_entries, bonds_said, middle_passes, one_bond_open, used_of
from .direct_across import Across, taken_across
from .direct_count import TENSION, Holes, Put, worked_back
from .direct_choices import NO_CONCENTRATION, told, unsaid
from .direct_rows import BOLT, HALF, HALF_BOLT, HALF_WIDTH, WHOLE, WIDTH, Results, Row, results_of
from .direct_fractions import in_decimals, inch_fractions
from .direct_loads import one_bolts, whole
from .direct_overlap import NEEDED, answers
from .direct_names import counted_only, factor_by_place, factor_said, misnamed, owed, stated_twice, worked_with
from .direct_sides import half_of_it
from .direct_taken import GRANTED, GRANTED_BARE, taken
from .direct_unread import unread
from .direct_steps import FORCE, LINE, STEPS, Amount, Asked, Refused, counts_factor, is_capacity, moves, shown, take
from .joint_planner import _stated, check_joint_plan, described
from .planner import asked_unplanned, asks_for, decimal_points, only_set_out, quotes
from .proposals import MAX_QUOTE
from .worked_values import _UNIT, unit_of

SOLVERS = {"bonded_joint": "a bonded joint", "bolted_joint": "a bolted, riveted or pinned joint"}
NOT_WORKED = "This is not calculated here."


def as_read(message: str) -> str:
    """The message as the solvers' checks read it, and as the AI is shown it: "1/4 in" is 0.25 in."""
    return inch_marks(fastener_sizes(decimal_points(message)))


_OF_THE_JOINT = ("first", "allowed_")  # the results of the joint as a whole, by their names


@dataclass
class Call:
    """One solver called, or one step taken: what went in, what of the message it left over, and what it still asks for."""

    id: str
    kind: str
    line: str = ""  # what was understood, for the working behind the answer
    kept: list[dict[str, Any]] = field(default_factory=list)
    left: list[tuple[Written, str]] = field(default_factory=list)
    asks: str | None = None
    notes: list[str] = field(default_factory=list)  # what the result does not cover
    assumed: list[str] = field(default_factory=list)
    of: tuple[str, ...] = ()  # the calls a step's inputs came from
    factor: float | None = None
    table: dict[str, Any] | None = None  # the joint a solver worked, as its page holds one
    taken: list[str] = field(default_factory=list)  # each load that went in, and what it was taken to be on
    given: list[dict[str, Any]] = field(default_factory=list)  # every value of the message that went in, for the values said in the answer
    put: Put | None = None  # a number of bolts put back into the joint, and what it was worked with
    holes: Holes = field(default_factory=Holes)  # what is counted at the holes of each plate
    bonds: int | None = None  # how many bonds a bonded joint was counted with
    twice: tuple[str, Written] | None = None  # two values the message gives for one thing, and the one not used


@dataclass(frozen=True)
class Answer:
    text: str
    working: list[str]  # each call and step, in order
    assumptions: list[str]
    not_used: list[str]
    asks: list[str]
    kind: str | None = None  # the joint the next question may go on from, and its table: only where one solver's call used everything the message states
    table: dict[str, Any] | None = None


_ASKS = (  # what a quote asks for, and what one of its results then has to be
    (re.compile(r"\bmargins?\b", re.I), "a margin of safety", lambda row: row.kind == "margin"),
    (re.compile(r"\breserve\s+factors?\b", re.I), "a reserve factor", lambda row: row.id.endswith("reserve_factor")),
    (re.compile(r"\bhow\s+many\b|\b(?:what|which)\s+number\s+of\b", re.I), "a number of them", lambda row: row.kind == "count"),
    (re.compile(r"\b(?:what|which|how)\s+(?:\w+\s+){0,2}?(?:size|diameter|thickness|width|length|over\s*-?\s*lap|spacing|pitch|thick|wide|long|large|big)\b(?:(?!\bwhen\b|\bif\b)[^.;?])*\b(?:needed|need|needs|required|requires?|necessary|must|has\s+to|have\s+to|should|enough)\b", re.I), "a size that is needed", lambda row: row.kind == NEEDED),  # of the overlap alone: `_answers` holds that result to such a question
    (re.compile(r"\b(?:per|on\s+(?:each|one|a)|for\s+(?:each|one|a)|(?:each|one|a\s+single)\s)\s*(?:bolt|fastener|rivet|pin|screw)\b(?!\s+rows?\b)", re.I), "for one bolt", lambda row: row.of == BOLT or "bolt" in row.name),
    (re.compile(r"\baverage\b|\bmean\b", re.I), "an average", lambda row: "verage" in row.name),
    (re.compile(r"\bstrains?\b", re.I), "a strain", lambda row: row.kind == "strain"),
    (re.compile(r"\bstress(?:es)?\b", re.I), "a stress", lambda row: "stress" in row.name.lower()),
)
_AT_FAILURE = re.compile(r"\b(?:fail\w*|break\w*|strength|limit|max\w*|most|carried|allow\w*|when|hold)\b", re.I)
NOT_THE_LAST = "not counting the holes nearest the plate's end, whose distance to it is not stated and which may tear out first"
AT_FIRST = "at the load the first check fails at"
WEAKER = "Where any of it makes the joint weaker, the real strength is lower than what stands here."
ASSUMED = "Assumed here, as your message does not say:"
_ON = {WHOLE: "the load on the whole joint", WIDTH: "the load for each unit of the whole joint's width", BOLT: "the load on each bolt", HALF: "the load on one half of the joint",
       HALF_BOLT: "the load on each bolt of one half of the joint", HALF_WIDTH: "the load for each unit of width of one half of the joint"}
_IN_UNIT = re.compile(r"(?<!\d)(?<!\d\s)\bin\s+(?=[A-Za-zµμ%])", re.I)
_POISSON = re.compile(r"(?:\bnu(?:[_\s]?\w{1,2})?|[νυ]\w{0,2}|\bPoisson(?:['’]?s)?(?:\s+ratios?)?)\s*(?:of|is|=|:)?\s*$", re.I)
_FORM = re.compile(r"(?:^|_)(?:load|total|reserve_factor|margin|per_bolt|ratio|percent)(?:_half)?$")  # the forms one result is given in


class Direct:
    def __init__(self, message: str):
        self.message, self.text = message, as_read(message)
        self.fractions = inch_fractions(message, as_read)
        self.rows: dict[str, Row] = {}
        self.calls: dict[str, Call] = {}
        self.sources: dict[str, tuple[str, ...]] = {}  # the results each step's own was made from

    # ---------------------------------------------------------------------------------------------------------------- what the AI calls

    def solve(self, kind: str, stated: list[dict[str, Any]]) -> dict[str, Any]:
        """A solver on values of the message: its named results, or why there are none and what it still needs."""
        if kind not in SOLVERS:
            return {"refused": [f"{kind!r} is no solver here; they are {', '.join(SOLVERS)}"]}
        raw = [{"path": str(one.get("path") or ""), "value": str(one.get("value") if one.get("value") is not None else ""), "unit": one.get("unit") or None} for one in stated or [] if isinstance(one, dict)]
        raw = [{**one, "value": in_decimals(one["value"], one["unit"], self.fractions)} for one in raw]
        halved = kind == "bolted_joint" and half_of_it(raw, self.text)  # a load on each outside plate: the check behind reads "half" alone, so it is put back after it
        checking = [one for one in raw if one["path"] != "applied.on"] if halved else raw
        plan = {"steps": [{"tool": "describe", "quote": self._opening(), "args": {"stated": checking, "whole": True, "question": None}}], "unread": [], "question": None}
        checked = (check_bolted_plan if kind == "bolted_joint" else check_joint_plan)(plan, self.text, {}, alone=True)
        call = Call(f"s{len(self.calls) + 1}", kind)
        if not checked.steps:
            call.asks = checked.asking
            if kind == "bonded_joint" and call.asks and (rows := self._bare(call, raw)):
                self.calls[call.id] = call
                return self._told(call, rows)
            if kind == "bonded_joint" and call.asks:
                if self._bare(call, raw, asking=True):  # an average waits for that alone
                    call.asks = which_lap(self.text)
                elif self._bonds_open(raw):
                    call.asks = f"{which_lap(self.text)}; {call.asks}"
            call.left = left_over(self.text, raw, [])
            self.calls[call.id] = call
            return {"id": call.id, "refused": checked.reasons, **({"needs": call.asks} if call.asks else {})}
        step = checked.steps[0]
        call.kept, call.line = step["change"]["stated"], step.get("text") or step.get("summary") or step.get("line") or ""
        if halved:
            call.kept, call.line = [*call.kept, {"path": "applied.on", "value": "half", "unit": None}], f"{call.line}; that load is on each outside plate, so on one half of the joint"
        if kind == "bonded_joint" and (wrong := _factored(call.kept, self.text)):
            return {"refused": wrong + ["state the value as the message writes it; a factor of safety goes into a step afterwards"]}
        if wrong := misnamed(call.kept, self.text):
            return {"refused": wrong + ["state each value as what the message says it is, and leave out what it does not give"]}
        if factor := next((entry for entry in raw if entry["path"] == "safety.factor"), None):
            if counted_only(next((float(entry["value"]) for entry in call.kept if entry["path"] == "safety.factor"), 0.0), self.text):
                return {"refused": [f"{factor['value']} only counts parts in the message, and is no factor of safety it states: leave it out"]}
        if wrong := unsaid(kind, call.kept, self.text):
            return {"refused": wrong}
        wrong, call.asks = ([], None) if halved else self._load_unsaid(kind, call.kept)
        if wrong and call.asks:  # the engineer can say it, so the reply may ask
            call.left = left_over(self.text, raw, call.kept)
            self.calls[call.id] = call
            return {"id": call.id, "refused": wrong, "needs": call.asks}
        if wrong:
            return {"refused": wrong}
        call.factor = next((float(entry["value"]) for entry in call.kept if entry["path"] == "safety.factor"), None)
        if doubt := self._doubt(call):
            call.asks, call.left = doubt, left_over(self.text, raw, call.kept, None, call.factor)
            self.calls[call.id] = call
            return {"id": call.id, "refused": [f"the message does not say {doubt}"], "needs": doubt}
        if call.bonds and bonds_said(self.text) == 3 - call.bonds:
            return {"refused": [f"the message says {3 - call.bonds} bond{'s share' if call.bonds == 1 else ' carries'} the load: {'state middle, the part between the two bonds' if call.bonds == 1 else 'leave middle out'}"]}
        try:
            rows = self._bolted(call, raw) if kind == "bolted_joint" else self._bonded(call, checked.steps)
        except MissingValues as exc:
            call.asks = asks_for(exc.missing)
            call.left = left_over(self.text, raw, call.kept, None, call.factor)
            self.calls[call.id] = call
            return {"id": call.id, "refused": [str(exc)], "needs": call.asks}
        except ValueError as exc:
            return {"refused": [str(exc)]}
        counted = [entry for entry in raw if entry["path"] != "safety.factor"] if call.factor is None else raw
        call.left = left_over(self.text, counted, call.kept, None, call.factor)
        call.given, call.taken = call.kept, [*self._taken(kind, call.kept, halved), *told(kind, call.kept)]
        self.calls[call.id] = call
        return self._told(call, [self._load_named(row, call) for row in rows])

    def step(self, name: str, given: dict[str, str]) -> dict[str, Any]:
        """A simple step on results and on numbers of the message: its named result, or why there is none."""
        given = {str(key): in_decimals(str(value), None, self.fractions) for key, value in (given or {}).items() if value not in (None, "")}
        try:
            sid = f"s{len(self.calls) + 1}"
            made, what = take(name, given, self.rows, self.text, sid, self._entries)
            stated = [{"path": f"step.{key}", "value": one.value / unit_of(one.unit)[0] if one.unit else one.value, "unit": one.unit} for key, one in what.items() if isinstance(one, Amount) and one.row is None]
            if wrong := misnamed(stated, self.text, strong=name != "margin"):
                raise Refused("; ".join(wrong))
            if what.get("factor") and (twice := second_factor(self.text, what["factor"])):
                raise Asked(which_factor(twice, what["factor"]))
            if name == "count" and (clause := a_bolt_out(self.text)):
                raise Asked(with_all_whole(clause))
            self._least(name, what)
            self._one_joint(name, given, what)
            made, sources = self._step_beside(name, given, made, sid)
            made = [self._still_open(row, sources[row.id]) for row in made]
            made, unworked, none, put = self._worked_back(name, what, made)
        except Asked as why:
            self.calls[sid] = Call(sid, name, asks=str(why))
            return {"id": sid, "refused": [f"the message does not say {why}"], "needs": str(why)}
        except Refused as why:
            return {"refused": [str(why)]}
        call = Call(f"s{len(self.calls) + 1}", name, line=made[0].name + f" = {shown(made[0].value, made[0].unit)}", factor=what.get("factor"), bonds=what.get("bonds"))
        call.of = tuple(dict.fromkeys(value.strip().split(".")[0] for value in given.values() if value.strip() in self.rows))
        call.notes = list(dict.fromkeys(note for one in call.of for note in self.calls[one].notes))
        call.notes += [one for one in unworked if one not in call.notes]
        if put:  # what is said of the number is what that joint's own first failing load would say
            call.put, found = put, results_of("bolted_joint", put.report, call.id)
            call.notes, call.assumed = found.not_checked, found.assumptions
        own = [{"path": "safety.factor" if key == "factor" else f"step.{key}", "value": value, "unit": None} for key, value in given.items() if value.strip() not in self.rows and key != "bonds"]
        call.kept = [{"path": "safety.factor", "value": call.factor, "unit": None}] if call.factor else []
        call.left = left_over(self.text, own, call.kept, None, call.factor)
        if call.factor and not str(given["factor"]).strip().startswith("="):
            call.left = factor_by_place(self.text, call.factor, call.left, left_over(self.text, [one for one in own if one["path"] != "safety.factor"], [], None, call.factor))
        call.given = stated + ([{"path": "step.factor", "value": call.factor, "unit": None}] if call.factor else [])
        call.taken = [f"{one.said} taken as {_ON[one.of]}" for one in what.values() if isinstance(one, Amount) and one.row is None and one.dims in (FORCE, LINE) and one.of in _ON]
        self.calls[call.id] = call
        if none:  # an answer all the same: what the joint lacks, and no number
            call.asks = f"a wider, thicker or stronger plate, or more rows, as no number of bolts carries the load: {none}"
            return {"id": call.id, "refused": [f"no number of bolts carries it: {none}"], "needs": call.asks}
        self.sources |= sources
        return self._told(call, made)

    def reply(self, parts: list[dict[str, Any]]) -> Answer | dict[str, Any]:
        """The answer, or why it is not given yet. A part: `quote`, the message's words that ask it, with `rows`, the ids that answer it; or `needs`, the call that still
        waits for a value; or `cannot`, where nothing here works it: whatever stands there is never shown, as no check can tell that it says nothing of the part."""
        wrong: list[str] = []
        out: list[str] = []
        asked: list[str] = []
        used: list[str] = []
        asks: list[str] = []
        most: list[str] = []  # the steps that found no number of bolts, and say the most that the joint carries
        shown_rows: list[tuple[int, list[Row]]] = []
        for n, part in enumerate(parts or [], start=1):
            quote = str(part.get("quote") or "").strip()
            ids, needs, cannot = [str(one) for one in part.get("rows") or []], part.get("needs"), str(part.get("cannot") or "").strip()
            words, quote = quote, self._as_quoted(quote)
            if not quote or len(quote) > MAX_QUOTE or not quotes(quote, self.text):
                wrong.append(f"part {n}: its quote is not words of the message")
                continue
            if sum((bool(ids), bool(needs), bool(cannot))) != 1:
                wrong.append(f"part {n}: give rows, or needs, or cannot, and one of them alone")
                continue
            asked.append(quote)
            lines: list[str] = []
            if ids:
                if unknown := [one for one in ids if one not in self.rows]:
                    wrong.append(f"part {n}: {', '.join(unknown)} is no result there is")
                    continue
                rows = [self.rows[one] for one in dict.fromkeys(ids)]
                used += [row.id for row in rows]
                wrong += [f"part {n}: {reason}" for reason in self._answers(quote, rows)]
                rows += [self.rows[one] for one in dict.fromkeys(one for row in rows for one in row.beside) if one not in ids]  # what a result reads too strong without
                lines = [self._line(row, quote) for row in rows]
                shown_rows.append((len(out), rows))
                loads = list(dict.fromkeys(load for one in self._behind(ids) for load in self.calls[one].taken))
                lines += [f"{load}." for load in loads if not any(other.startswith(f"{load}, ") for other in loads)]  # a step's load is the solver's, said there with more
            elif needs:
                call = self.calls.get(str(needs))
                if call is None or not call.asks:
                    wrong.append(f"part {n}: {needs} waits for no value")
                    continue
                if call.kind in SOLVERS and (over := self._said([one for one in call.left if not (call.twice and one[0].start == call.twice[1].start) and not (call.kind == "bonded_joint" and factor_said(self.text, one[0]))])):
                    wrong.append(f"part {n}: {needs} did not use {', '.join(over)}, which the message writes: state it there first")
                    continue
                lines, asks = [f"Still needed: {call.asks}"], [*asks, call.asks]
                most += [call.id] if call.put else []
            else:
                lines = [NOT_WORKED]
            out.append("\n".join([f"**{words[0].upper()}{words[1:]}**", *lines]))
        wrong += self._factor_kept(used) + self._passed_over(used)
        if not wrong and (left := asked_unplanned(self.text, asked, [], parts=True, given=lambda start, stop: only_set_out(self.text[start:stop], True) or sets_a_factor(self.text, start, stop + 1))):
            wrong.append(left.replace("the plan leaves out words that ask for a step", "the reply leaves out words that ask for something").split(": plan each")[0] + ": give each a part")
        if not out and not wrong:
            wrong.append("the reply has no part")
        if wrong:
            return {"refused": wrong}
        behind = self._behind(used)
        unused = self._not_used(behind)
        several, letters = self._several(used)
        for at, rows in shown_rows if letters else []:  # each result says which joint it is of
            head, *lines = out[at].split("\n")
            out[at] = "\n".join([head, *(f"{'and '.join(letters[one] for one in self._behind([row.id]) if one in letters)}. {line}" for row, line in zip(rows, lines))])
        notes = list(dict.fromkeys(note for one in behind if any(row_id.split(".")[0] == one and self._turns_on_what_fails(row_id) for row_id in used) for note in self.calls[one].notes))
        notes = list(dict.fromkeys([*notes, *(note for one in most for note in self.calls[one].notes)]))
        answers = {row.id for _, rows in shown_rows for row in rows}
        letter = lambda one: next((f"{letters[of]}. " for of in self._behind([one]) if of in letters), "") if one in letters or self.calls[one].put else ""  # noqa: E731
        took = [f"{letter(one)}{ASSUMED} {'; '.join(own)}." for one in dict.fromkeys([*behind, *most]) if (own := self._took(one, answers))]
        kinds = frozenset(self.calls[one].kind for one in behind if self.calls[one].kind in SOLVERS)
        granted = [GRANTED[kind] for kind in SOLVERS if kind in kinds or most and kind == "bolted_joint"] or ([GRANTED_BARE] if behind else [])
        unused = [*(words for words in unread(self.text, kinds) if behind and not any(words in one or one in words for one in unused)), *unused]
        shown_ids = [row.id for _, rows in shown_rows for row in rows]
        tail = [*(["\n".join(self._always(shown_ids, most, behind, letters))] if behind or most else []), *([f"In your message and not used here: {', '.join(f'“{words}”' for words in unused)}. {WEAKER}"] if unused else []), *(["\n".join(took)] if took else []), *([f"Not checked: {'; '.join(notes)}."] if notes else []), *granted]
        values = [f"{letters[one]}. {line}" if one in letters else line for one in behind for line in worked_with(self.calls[one].given)] if letters else worked_with([entry for one in behind for entry in self.calls[one].given])
        tail += ["\n".join(["Values used", *dict.fromkeys(values)])] if values else []
        return Answer("\n\n".join([*several, *out, *tail]), [self.calls[one].line for one in behind if self.calls[one].line], list(dict.fromkeys(said for one in behind for said in self.calls[one].assumed)), unused, asks, *self._goes_on(behind, asks))

    def _always(self, answers: list[str], most: list[str], behind: list[str], letters: dict[str, str]) -> list[str]:
        """What every answer with a number in it says, whatever the message's words are: the factor of safety in it and where, the bonds that a bonded joint was counted with, and that
        every bolt is counted as whole: on each number of bolts, and on what is worked with bolts and no solver, whose own closing line says it.
        Worked from what the calls did."""
        shown = [*((self.rows[one].name, self._factors_in(one)) for one in answers),
                 *(("number of bolts", frozenset({(call.factor, WHERE[call.kind])} if (call := self.calls[one]).factor else ())) for one in most)]
        lap = [(one, call.bonds) for one in behind if (call := self.calls[one]).bonds]
        plain = bonds_said(self.text) != 0
        number = bool(most) or any(self.rows[one].kind == "count" for one in answers)
        bare = not lap and _BOLT_NAMED.search(self.text) and not any(self.calls[one].kind in SOLVERS for one in behind)
        whole = [whole_line(number, self.text)] if number or bare else []
        if len({bonds for _, bonds in lap}) < 2:
            return [factor_line(shown), *whole, *([bonds_line(lap[0][1], plain)] if lap else [])]
        return [factor_line(shown), *whole, *(f"{letters.get(one, self.calls[one].line)}. {bonds_line(bonds, plain)}" for one, bonds in lap)]

    def _factors_in(self, row_id: str) -> frozenset[tuple[float, str]]:
        """The factors of safety in a result, its own and those of the results it was made from, each with where it was counted."""
        out = set()
        for one in self._from(row_id):
            call = self.calls[one.split(".")[0]]
            if call.factor and (call.kind in STEPS or counts_factor(self.rows[one])):
                out.add((call.factor, WHERE[call.kind] if call.kind in STEPS else IN_THE_SOLVER))
        return frozenset(out)

    def _doubt(self, call: Call) -> str:
        """What a solver's result would turn on in silence: how many bonds pass the load, or a second factor told in the clause of the one counted."""
        if call.kind == "bonded_joint":
            call.bonds = 2 if any(entry["path"] == "middle" and entry["value"] for entry in call.kept) else 1
            if self._bonds_open(call.kept):
                return which_lap(self.text)
        return which_factor(twice, call.factor) if call.factor and (twice := second_factor(self.text, call.factor)) else ""

    def _bonds_open(self, entries: list[dict[str, Any]]) -> bool:
        """Whether the solver has to wait for how many bonds pass the load: two are counted that the message does not say, each with half of the load, or one is in doubt by its words.
        A lap named neither single nor double is worked as one bond, said as assumed in the answer."""
        paths = {entry["path"] for entry in entries if entry["value"]}
        return "doubler" not in paths and (one_bond_open(self.text) or "middle" in paths and bonds_said(self.text) is None)

    def _goes_on(self, behind: list[str], asks: list[str]) -> tuple[str | None, dict[str, Any] | None]:
        """The joint the page may hold for the next question. Never one that leaves out a value of the message, a factor of safety above all: an answer worked on it
        would leave that out with nothing said."""
        solved = [self.calls[one] for one in behind if self.calls[one].kind in SOLVERS]
        if asks or len(solved) != 1 or solved[0].left or solved[0].table is None:
            return None, None
        return solved[0].kind, solved[0].table

    def _turns_on_what_fails(self, row_id: str) -> bool:
        """Whether a way of failing that is not checked could change a result: a load carried, a number needed, what fails first, and whatever is there at the load the first check fails at."""
        return any(is_capacity(row) or row.kind in ("count", "failure") or AT_FIRST in row.name for row in (self.rows[one] for one in self._from(row_id)))

    def _took(self, one: str, answers: set[str]) -> list[str]:
        """What a call's solver took by itself that can move one of the answer's results, or one that a step made them from."""
        call, bare = self.calls[one], lambda ids: [row.partition(".")[2] for row in ids if row.split(".")[0] == one]
        if call.put:
            every = bare(row.id for row in results_of("bolted_joint", call.put.report, one).rows)
            return [*taken("bolted_joint", call.put.kept, call.assumed, ["first"], every, self.text), *call.put.why()]
        if call.kind not in SOLVERS:
            return []
        rows = bare(sorted({row for own in answers for row in self._from(own, put=False)}))
        rows += ["first"] if any(AT_FIRST in self.rows[f"{one}.{row}"].name for row in rows) else []  # a stress at that load moves with all that moves it
        why = call.holes.why() if any(row.startswith(_OF_THE_JOINT) for row in rows) else []
        return [*taken(call.kind, call.kept, call.assumed, rows, bare(self.rows), self.text), *why]

    # ---------------------------------------------------------------------------------------------------------------- the solvers

    def _load_unsaid(self, kind: str, kept: list[dict[str, Any]]) -> tuple[list[str], str]:
        """Every load that goes into a solver is on what its entry says by the message's own words: the whole joint, or one bolt. With the reasons, what the engineer is
        asked where the words say neither. A load the words may put on one bolt, one row or one strap never goes in as the whole joint's."""
        given, written = {entry["path"]: entry["value"] for entry in kept}, _numbers_said(self.text)
        counts = [value for path, value in given.items() if path.startswith("rows.") and path.endswith(".bolts")]
        one = bool(counts) and all(value == 1 for value in counts) and given.get("rows.count", 1) == 1
        bolts = kind == "bolted_joint" and not one
        sides = given.get("applied.on") != "half" and (given.get("shear") != "single" if kind == "bolted_joint" else "middle" in given)
        wrong, asks = [], []
        for entry in kept:
            path = entry["path"]
            if path not in ("applied.force", "applied.load", "applied.shear") and not path.endswith(".bolt_load") or not entry["value"]:
                continue
            found = _places(entry, written)
            if entry.get("worked"):  # "2 times 5 kN" is on what the 5 kN is on
                found = [place for place in written for own in _numbers_said(str(entry["worked"])) if own.quantity in ("force", "line") and own.quantity == place.quantity and _alike(own.value, place.value)]
            places = [place for place in found if place.quantity] or found  # "4 bolts" is no place of "4 kN"
            said, line = shown(entry["value"], entry.get("unit")), path != "applied.force"
            each = [one_bolts(place, self.text) for place in places]
            if path.endswith(".bolt_load"):
                if bolts and places and not all(each):
                    wrong.append(f"{said} is not written as the load on one bolt")
                    asks.append(f"whether the {said} is the load on the whole joint or on each bolt")
            elif places and not all(whole(place, self.text, bolts and not line, sides) or kind == "bonded_joint" and middle_passes(place, self.text) for place in places) or bolts and line and any(each):
                wrong.append(f"{said} is not written as the load on the whole joint" + (": state it as rows.all.bolt_load where it is one bolt's" if bolts else ""))
                if not (bolts and all(each)):
                    asks.append(f"whether the {said} is the load on the whole joint or on {'each bolt' if bolts else 'one side of it'}")
        return wrong, "; ".join(dict.fromkeys(asks))

    def _taken(self, kind: str, kept: list[dict[str, Any]], halved: bool = False) -> list[str]:
        """How each load of the message went in, worked from the entries and not from the words, so that it is said whatever the words were."""
        given = {entry["path"]: entry["value"] for entry in kept}
        counts = [value for path, value in given.items() if re.fullmatch(r"rows\.\d+\.bolts", path)] or [given.get("rows.all.bolts")] * int(given.get("rows.count") or 1)
        n = sum(counts) if counts and all(isinstance(one, (int, float)) for one in counts) and len(counts) == given.get("rows.count", 1) else None
        half, out = given.get("applied.on") == "half", []
        together = [f"all {n:g} bolts together" if n else "all its bolts together"] if kind == "bolted_joint" and n != 1 else []
        shares = [entry for entry in kept if entry["path"].startswith("rows.") and entry["path"].endswith(".share")]
        together += ["each bolt taken to carry the same"] if kind == "bolted_joint" and given.get("stiffness.method") == "equal" and n != 1 else [f"{'each row taken' if len(shares) >= int(given.get('rows.count') or 1) or 'rows.all.share' in given else 'a row with its share stated taken'} to carry the share stated for it"] if shares else []
        together += ["both bonds together"] if kind == "bonded_joint" and "middle" in given else ["both shear planes together"] if given.get("shear") == "double" and not together else []
        for entry in kept:
            path = entry["path"]
            if not entry["value"] or path not in ("applied.force", "applied.load", "applied.shear") and not path.endswith(".bolt_load"):
                continue
            said = f"{entry['value']:g} {entry['unit']}" if entry.get("unit") else f"{entry['value']:g}"
            if path.endswith(".bolt_load"):
                out.append(f"{said} taken as the load on each bolt{' of one half of the joint' if half else ''}")
            elif half:
                out.append(f"{said} taken as the load on one half of the joint" + (f", as it is given on each outside plate: {shown(2 * entry['value'], entry['unit'])} on the whole joint" if halved else ""))
            elif path == "applied.force" and given.get("applied.width_is") in ("strip", "unclear") and (strip := next((one for one in kept if one["path"] == "applied.width"), None)):
                out.append(f"{said} taken as the load on each {strip['value']:g} {strip['unit']} of the joint's width")
            else:
                out.append(f"{said} taken as the load on the whole joint{''.join(f', {one}' for one in together)}")
        return out

    def _opening(self) -> str:
        """Words of the message for a description's quote: the whole of it, or as much as a quote holds."""
        text = self.text.strip()
        return text if len(text) <= MAX_QUOTE else text[:MAX_QUOTE].rsplit(None, 1)[0]

    def _as_quoted(self, quote: str) -> str:
        """A quote as the checks read the message: words the engineer wrote with a fraction in them ("5/16 in") are the message's words too."""
        return as_read(quote) if quote and not quotes(quote, self.text) and quotes(quote, self.message) else quote

    def _bolted(self, call: Call, raw: list[dict[str, Any]]) -> list[Row]:
        settled, unclear = Across(call.kept).settle()
        call.kept = [*call.kept, *settled]
        table = describe_bolted(None, call.kept, True)
        if missing := bolted_missing(table) or unclear:
            if not any(entry["path"].startswith("rows.") for entry in raw) and not _ROWS_SAID.search(self.text):  # one row, which nobody has said
                call.kept = [entry for entry in call.kept if entry["path"] != "rows.count"]
                table = describe_bolted(None, call.kept, True)
                call.line = call.line.replace("; 1 row of bolts", "")
            try:
                found = one_bolt(table)
            except MissingValues:
                if unclear:
                    raise MissingValues(f"The joint is not settled: {'; '.join(unclear)}", unclear) from None
                if missing and all("Kte" in one for one in missing):  # a composite's tension across its holes, and not one bolt's strength, is what is waited for
                    raise MissingValues(f"Tension across the holes of a composite plate needs {'; '.join(missing)}", missing) from None
                raise
            call.asks, call.factor = asks_for(missing), None  # one bolt's loads have no factor in them, so it is still to be counted
            call.kept = [entry for entry in call.kept if entry["path"] != "safety.factor" and not entry["path"].startswith(("stiffness.", "concentration."))]  # nor any sharing or tension across the holes
            call.table = {key: value for key, value in table.items() if key not in ("stiffness", "concentration")}  # what this answer does not say is not handed on
            return self._read(call, results_of("one_bolt", found, call.id))
        call.table, joint = table, Bolted(table)
        even = [side for side in joint.sides if joint.concentrations(side)[1] in ("average", "yielded") and "tension_strength" in joint.members[side]]
        endless = [side for side in joint.sides if None in (behind := joint.behind(side)) and any(behind)]  # the holes of the other rows alone are checked for shear-out
        call.holes = Holes.of(joint)
        return [self._at_ends(self._at_average(row, even, call.holes), endless) for row in self._read(call, results_of("bolted_joint", bolted_report(joint), call.id))]

    @staticmethod
    def _at_ends(row: Row, endless: list[str]) -> Row:
        """Shear-out of a plate whose last holes' distance to its end is not stated is of its other holes, and says so: those last ones may tear out first."""
        key = row.id.partition(".")[2]
        return replace(row, name=f"{row.name}, {NOT_THE_LAST}") if any(key.startswith(f"shear_out_{side}") for side in endless) else row

    @staticmethod
    def _at_average(row: Row, even: list[str], holes: Holes) -> Row:
        """A result that would be lower with the stress concentration at the holes counted, and is worked without it, says so; one of the whole joint says which plate has it where one alone has."""
        key = row.id.partition(".")[2]
        if holes.apart and key.startswith(_OF_THE_JOINT):
            return replace(row, name=f"{row.name}, {holes.words()}")
        if even and (key.startswith(_OF_THE_JOINT) or any(key.startswith(f"net_section_{side}") or key.endswith(f"{side}_peak") for side in even)):
            return replace(row, name=f"{row.name}, {NO_CONCENTRATION}")
        return row

    def _bonded(self, call: Call, steps: list[dict[str, Any]]) -> list[Row]:
        for step in steps:
            step.setdefault("state", "planned")
        call.table = described({}, steps)
        return self._read(call, results_of("bonded_joint", joint_report(Joint(call.table)), call.id))

    def _bare(self, call: Call, raw: list[dict[str, Any]], asking: bool = False) -> list[Row]:
        """The averages of a lap whose moduli the message does not give: its values under the same checks as any that go into the solver, and none where one of them fails.
        `asking`: those there would be, once the message says how many bonds there are; nothing is kept of them."""
        entries, wrong = _stated(raw, self.text)
        if wrong or not bare_entries(entries, self.text, asking) or _factored(entries, self.text) or misnamed(entries, self.text) or unsaid(call.kind, entries, self.text) or self._load_unsaid(call.kind, entries)[0]:
            return []
        try:
            describe_joint({}, entries, True)
        except MissingValues as exc:
            rows = averages(exc.table, call.id, not any(one["path"] == "units" for one in raw) and any(re.search(r"\b(?:in|inch|inches|lbf?|kips?)\b", str(one.get("unit") or "")) for one in entries))
        except (ValueError, KeyError, TypeError):
            return []
        else:
            return []  # nothing is missing, so the refusal was for something else
        if rows and not asking:
            call.kept = call.given = used_of(entries)
            call.left = left_over(self.text, raw, entries)
            call.taken = [*self._taken(call.kind, call.kept), *told(call.kind, call.kept)]
            call.bonds = 2 if any(entry["path"] == "middle" for entry in entries) else 1
            call.line = "Average stresses of the bonded joint, from the load, the overlap and the thicknesses stated"
        return rows

    @staticmethod
    def _read(call: Call, found: Results) -> list[Row]:
        """A report's rows, with what it does not check and what it assumes kept for the reply."""
        call.notes, call.assumed = found.not_checked, found.assumptions
        return found.rows

    def _load_named(self, row: Row, call: Call) -> Row:
        """A result under a load that was worked out from the message, and not stated in it, says from what."""
        worked = next((entry["worked"] for entry in call.kept if entry["path"].startswith("applied.") and entry.get("worked")), None)
        if not worked and not any(entry["path"] in ("applied.force", "applied.load") for entry in call.kept) and any(entry["path"].endswith(".bolt_load") for entry in call.kept):
            return replace(row, name=row.name.replace(", as stated", ", worked out from the load on each bolt"))
        if not worked:
            return row
        name = row.name.replace(", as stated", f", worked out as {worked}").replace("the load stated", f"the load worked out as {worked}")
        return replace(row, name=name)

    def _told(self, call: Call, rows: list[Row]) -> dict[str, Any]:
        """What the AI sees of a call: its results, what it still needs for the rest, and the message's values it did not use."""
        self.rows |= {row.id: row for row in rows}
        left = self._said(call.left) if call.kind in SOLVERS else []
        return {"id": call.id, "rows": [row.shown() for row in rows], **({"needs_for_the_rest": call.asks} if call.asks else {}), **({"not_used": left} if left else {})}

    def _step_beside(self, name: str, given: dict[str, str], made: list[Row], sid: str) -> tuple[list[Row], dict[str, tuple[str, ...]]]:
        """A step on a result that reads too strong alone is worked on the lower ones too, and its own result names them. With the rows, the results each was made from."""
        more: list[Row] = []
        came = lambda inputs: tuple(one for value in inputs.values() if (one := value.strip()) in self.rows)  # noqa: E731
        sources = {row.id: came(given) for row in made}
        lower: dict[str, list[str]] = {row.id: [] for row in made}
        for key, value in given.items():
            of = self.rows.get(value.strip())
            for one in of.beside if of else ():
                if self.rows[one].kind != of.kind:  # a word, such as what fails first, is shown as it is
                    lower = {row_id: [*held, one] for row_id, held in lower.items()}
                    continue
                for row, its in zip(made, take(name, given | {key: one}, self.rows, self.text, sid, self._entries)[0]):
                    more.append(replace(its, id=f"{its.id}_of_{one.replace('.', '_')}"))
                    lower[row.id].append(more[-1].id)
                    sources[more[-1].id] = came(given | {key: one})
        return [*(replace(row, beside=tuple(lower[row.id])) for row in made), *more], sources

    def _entries(self, value: float, dims: Any) -> frozenset[str]:
        """The solvers' entries that hold a number of the message, by its value in SI."""
        out = set()
        for call in self.calls.values():
            for entry in call.kept if call.kind in SOLVERS else ():
                if isinstance(entry["value"], (int, float)) and entry.get("unit") and (unit := unit_of(str(entry["unit"]))) and unit[1] == dims and math.isclose(entry["value"] * unit[0], value, rel_tol=1e-6):
                    out |= {entry["path"], *(["applied.on"] if any(one["path"] == "applied.on" and one["value"] == "half" for one in call.kept) else [])}
        return frozenset(out)

    def _one_joint(self, name: str, given: dict[str, str], what: dict[str, Any]) -> None:
        """A margin sets what a joint can carry against the load on that joint: not another call's, and not a load of the message it was not worked under, a
        factor on that load or not."""
        if name != "margin" or "strength" not in given:
            return
        if any(row.endswith(".average_shear") for row in self._from(given["stress"].strip())) and not AVERAGE_STRENGTH.search(self.text):
            raise Refused("the message does not say that its strength is for the average shear stress, and the shear stress at the ends of the bond is higher: ask for what the solver still needs")
        solved = [{one for row in self._from(given[key].strip()) if self.calls[one := row.split(".")[0]].kind in SOLVERS} for key in ("strength", "stress")]
        if solved[0] and solved[1] and solved[0] != solved[1]:
            raise Refused("strength and stress are of two joints: use two results of the same call")
        if any(self.calls[row.split(".")[0]].kind == "share" for row in self._from(given["stress"].strip())) and any(self._rows_apart(one) for one in solved[0]):
            raise Refused(f"a load shared alike is not what each bolt of {', '.join(solved[0])} carries, as its rows need not carry alike: call the solver with the load on the whole joint, and use its own results")
        strength, stress = what["strength"], what["stress"]
        if not solved[0] or solved[1] or strength.row.kind == "stress":
            return
        there = [row for row in self.rows.values() if row.id.split(".")[0] in solved[0] and row.kind == strength.row.kind and row.of == strength.row.of and not moves(row)
                 and any(entry["path"].startswith("applied.") or entry["path"].endswith(".bolt_load") for entry in self.calls[row.id.split(".")[0]].kept)]
        bare = stress.value / self._factor_in(given["stress"].strip(), "design_load")
        if there and not any(math.isclose(row.value * (unit_of(row.unit) or (1.0,))[0], bare, rel_tol=1e-6) for row in there):
            raise Refused(f"{stress.said} is not the load that {', '.join(solved[0])} was worked under ({', '.join(row.id for row in there)}): call the solver with the load that is meant")
        if not there and strength.row.of != BOLT:
            raise Refused(f"{', '.join(solved[0])} was not worked under {stress.said}: call the solver with that load, as what the message says it is on")

    def _rows_apart(self, sid: str) -> bool:
        """Whether a joint has rows that need not carry alike: more than one of them."""
        return any(entry["path"] == "rows.count" and entry["value"] != 1 for entry in self.calls[sid].kept)

    def _factor_in(self, row_id: str, step: str) -> float:
        """The factor of safety that steps of one name put into a result."""
        calls = {one.split(".")[0] for one in self._from(row_id)}
        return math.prod(self.calls[one].factor or 1.0 for one in calls if self.calls[one].kind == step)

    def _least(self, name: str, what: dict[str, Any]) -> None:
        """A number of bolts is found from the weakest way of failing, and never from one of the others, nor from one of them over the factor."""
        each = getattr(what.get("each"), "row", None)
        if name != "count" or each is None or each.of != BOLT:
            return
        solved = {one.split(".")[0] for one in self._from(each.id)}
        if shares := [entry["value"] for one in solved for entry in self.calls[one].kept if entry["path"].startswith("rows.") and entry["path"].endswith(".share")]:
            raise Refused(f"the message gives a row's own share of the load ({', '.join(f'{one:g}' for one in shares)}), and a count takes the bolts as sharing it alike: call the solver with the load on the whole joint")
        rivals = [row for row in self.rows.values() if row.id.split(".")[0] in solved and self.calls[row.id.split(".")[0]].kind in SOLVERS and row.of == BOLT and is_capacity(row)]
        least = min(rivals, key=lambda row: row.value * unit_of(row.unit)[0], default=None)
        if least is not None and least.value * unit_of(least.unit)[0] < what["each"].value * self._factor_in(each.id, "allowed") * (1 - 1e-9):
            raise Refused(f"{each.id} is not the least load one bolt can carry: {next((row.id for row in rivals if row.id.endswith('least_per_bolt')), least.id)} is")

    def _worked_back(self, name: str, what: dict[str, Any], made: list[Row]) -> tuple[list[Row], list[str], str, Put | None]:
        """A number of bolts put back into the joint: raised until the joint carries the load with every way of failing counted that can be. With what is then not checked, why no
        number does it where none does, and the joint with that many."""
        needed, each = what.get("needed"), what.get("each")
        if name != "count" or each.of not in (BOLT, HALF_BOLT) or needed.dims != FORCE:
            return made, [], "", None
        solved = {one.split(".")[0] for one in self._from(each.row.id)} if each.row else set()
        solved = [one for one in solved if self.calls[one].kind == "bolted_joint"]
        if len(solved) != 1:
            return made, ["the plates with that many bolts"], "", None
        load = needed.value * (what.get("factor") or 1.0) * self._factor_in(each.row.id, "allowed")
        out, unworked, put = [], [], None
        for row in made:
            count, said, found = worked_back(self.calls[solved[0]].kept, needed.of == HALF, int(row.value), load)
            put = found or put
            if count is None:
                return made, [], said, put
            if not said:
                unworked = [] if any(one.startswith("tension across the holes") for one in self.calls[solved[0]].notes) else [TENSION]
                out.append(row)
                continue
            was = f"{row.name}, which gives {row.value:.0f}" if count != row.value else row.name
            out.append(replace(row, value=float(count), name=f"{was}; {said}"))
        return out, unworked, "", put

    # ---------------------------------------------------------------------------------------------------------------- the reply's checks

    def _behind(self, used: list[str]) -> list[str]:
        """The calls the results come from, and those their steps came from, in order."""
        found: set[str] = set()
        ahead = [one.split(".")[0] for one in used]
        while ahead:
            one = ahead.pop()
            if one not in found:
                found.add(one)
                ahead += self.calls[one].of
        return [one for one in self.calls if one in found]

    def _from(self, row_id: str, put: bool = True) -> set[str]:
        """A result, and the results its steps made it from; without `put`, not those behind a number of bolts put back into the joint, which rests on that joint and says so itself."""
        out = {row_id} if row_id in self.rows else set()
        if out and not put and self.calls[row_id.split(".")[0]].put:
            return out
        for one in self.sources.get(row_id, ()):
            out |= self._from(one, put)
        return out

    @staticmethod
    def _result(row_id: str) -> str:
        """The result a row is a form of: its load, its total, its reserve factor and its margin are one. A bolted joint's allowed load is its first failure's."""
        sid, key = row_id.split(".", 1)
        head, of, tail = key.partition("_of_s")
        return f"{sid}.{_FORM.sub('', head).replace('allowed', 'first')}{of}{_FORM.sub('', tail)}"

    def _factors(self, call: Call) -> list[tuple[Written, str]]:
        """What the message writes that may be a factor of safety and a call did not count."""
        return [(place, reason) for place, reason in call.left if reason == NO_FACTOR and place.bare and not self._poissons(place)]

    def _poissons(self, place: Written) -> bool:
        """A number below 1 behind nu is a Poisson's ratio, unless the words before it are a factor of safety's."""
        found = _POISSON.search(self.text[:place.start])
        return bool(found and place.bare < 1 and not re.search(r"\b(?:factor|safety)\W*$", self.text[:found.start()], re.I))

    def _factor_kept(self, used: list[str]) -> list[str]:
        """A factor of safety the message states is in every margin and every load carried that is shown, or beside it in a result that counts it on that very one: a
        factor counted on another result, on the load alone or in another call does not stand for it."""
        out = []
        covered = {self._result(one) for row_id in used if moves(self.rows[row_id]) and self._counts(row_id) for one in self._from(row_id) if moves(self.rows[one])}
        bare = [row_id for row_id in used if moves(self.rows[row_id]) and not self._counts(row_id) and self._result(row_id) not in covered]
        for call in (self.calls[one] for one in self._behind(bare)):
            of = [row_id for row_id in bare if call.id in self._behind([row_id])]
            if call.kind not in SOLVERS:
                if any(self.calls[one].kind in SOLVERS for one in self._behind(of)):
                    continue  # the solver's own call says it
                factors = [(place, reason) for place, reason in self._factors(call) if any(one > 1 for one in _as_factors(place, self.text)) and not _COUNTED.match(self.text[place.stop:]) and not _BOLTS_COUNTED.match(self.text[place.stop:])]
            else:
                factors = self._factors(call)
            said = self._said(factors) or ([f"the factor of {call.factor:g}"] if call.factor and call.factor != 1 else [])
            if said:
                out.append(f"{', '.join(said)} is in the message and not counted in {', '.join(of)}: count it in a step (allowed, margin or count) on that result and give that one too")
        return out

    def _passed_over(self, used: list[str]) -> list[str]:
        """The message's values that no call behind the answer used, where they are a second value of one that was used, or one a solver takes and an answer may read
        too strong without. The engineer is asked which of the two holds; the other has to be stated."""
        behind = self._behind(used)
        if not behind:
            return []
        lefts = [{place.start: place for place, _ in self.calls[one].left if place.value} for one in behind]
        left = [lefts[0][start] for start in sorted(set.intersection(*(set(one) for one in lefts)))]
        for one in behind:
            if found := stated_twice(self.calls[one].given, left, self.text):
                self.calls[one].twice, self.calls[one].asks = found, found[0]
                return [f"the message does not say {found[0]}: do not choose, give needs {one} for what rests on it"]
        if not any(self.calls[one].kind in SOLVERS for one in behind):
            return []
        used_at = [place for one in behind for entry in self.calls[one].given for place in _places(entry, _numbers_said(self.text))]
        if over := self._said([(place, "") for place in owed(left, used_at, self.text, any(self.calls[one].kind == "bolted_joint" and "each" in taken_across(self.calls[one].kept) for one in behind))]):
            return [f"{', '.join(over)} is in the message and in no call behind the answer: state it as what the message says it is"]
        return []

    def _counts(self, row_id: str) -> bool:
        return counts_factor(self.rows[row_id]) or bool(self.calls[row_id.split(".")[0]].factor and self.calls[row_id.split(".")[0]].kind in STEPS)

    def _said(self, left: list[tuple[Written, str]]) -> list[str]:
        return [one["quote"] for one in said_left(self.text, left, [])]

    def _not_used(self, behind: list[str]) -> list[str]:
        """The message's values that no call and no step behind the answer used."""
        if not behind:
            return []
        lefts = [{place.start: (place, reason) for place, reason in self.calls[one].left} for one in behind]
        everywhere = set.intersection(*(set(left) for left in lefts))
        return self._said([lefts[0][start] for start in sorted(everywhere)])

    def _answers(self, quote: str, rows: list[Row]) -> list[str]:
        """What a part's words ask for that none of its results is."""
        out = [f"“{quote}” asks for {what}, and none of its rows is one" for asks, what, is_it in _ASKS if asks.search(quote) and not any(is_it(row) for row in rows)]
        if (at := [row.id for row in rows if AT_FIRST in row.name]) and not _AT_FAILURE.search(quote):
            out.append(f"{', '.join(at)} is at the load the first check fails at, which “{quote}” does not ask for: call the solver with the load that is there, or give needs where the message states none")
        bare = [row for row in rows if row.id.endswith(".average_shear")]
        if bare and not AVERAGE.search(quote) and re.search(r"\bstress(?:es)?\b", quote, re.I) and not any("in the adhesive" in row.name and row not in bare for row in rows):
            out.append(f"{bare[0].id} is an average, and “{quote}” does not ask for one: the shear stress along the bond is higher at its ends")
        if any(row.kind == NEEDED for row in rows) and not answers(quote):
            out.append(f"“{quote}” does not ask for the overlap's length alone, on the average shear stress, which is all that the step overlap gives")
        if (unit := self._unit_asked(quote)) and not any(row.unit and (own := unit_of(row.unit)) and own[1] == unit[1][1] for row in rows):
            out.append(f"“{quote}” asks for a value in {unit[0]}, and none of its rows is that kind of value")
        return out

    @staticmethod
    def _unit_asked(quote: str) -> tuple[str, Any] | None:
        for found in _IN_UNIT.finditer(quote):
            unit = _UNIT.match(quote, found.end())
            if unit and (measure := unit_of(unit[1])):
                return unit[1], measure
        return None

    def _still_open(self, row: Row, came: tuple[str, ...]) -> Row:
        """A step's result made from a load that a strength left out could lower says so itself."""
        opens = "; ".join(dict.fromkeys(self.rows[one].open for one in came if self.rows[one].open))
        return replace(row, name=f"{row.name}; {opens}", open=opens) if opens else row

    def _line(self, row: Row, quote: str) -> str:
        """One result as the reader sees it: its name, its value and its unit, in the unit the question asks for."""
        if isinstance(row.value, str):
            return f"{row.name}: {row.value}"
        value, unit = row.value, row.unit
        if unit and (asked := self._unit_asked(quote)) and (own := unit_of(unit)) and own[1] == asked[1][1]:
            value, unit = value * own[0] / asked[1][0], asked[0]
        return f"{row.name}: {shown(value, unit)}"

    def _several(self, used: list[str]) -> tuple[list[str], dict[str, str]]:
        """Where the answer is of more than one joint, what each is, so that no result is read as another's."""
        solved = [self.calls[one] for one in self._behind(used) if self.calls[one].kind in SOLVERS]
        if len(solved) < 2:
            return [], {}
        said = lambda entry: f"{entry['value']:g}{f' {entry["unit"]}' if entry.get('unit') else ''}" if isinstance(entry["value"], (int, float)) else str(entry["value"])  # noqa: E731
        sets = [{(entry["path"], said(entry)) for entry in call.kept} for call in solved]
        same = set.intersection(*sets)
        out, letters = [], {call.id: chr(65 + n) for n, call in enumerate(solved)}
        for call, own in zip(solved, sets):
            differ = ", ".join(f"{path.replace('.', ' ').replace('_', ' ')} {value}" for path, value in sorted(own - same)) if len({one.kind for one in solved}) == 1 else ""
            out.append(f"{letters[call.id]}: {SOLVERS[call.kind]}{f' with {differ}' if differ else ''}")
        return ["\n".join(out)], letters


__all__ = ["Answer", "Direct", "SOLVERS", "as_read"]
