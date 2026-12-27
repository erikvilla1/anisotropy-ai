"""A simple question answered from the hand-worked solvers, with every number written by code (ADR-0248). No model is asked here.

`Direct` holds one message. An AI calls `solve` (a solver, with values of the message) and `step` (a simple step of `direct_steps`), sees the named results or why
there are none, and ends with `reply`: for each thing asked, the words that ask it and the ids of the results that answer it. The reply is refused, with why, until it
answers every part, and until a factor of safety the message states is in every margin and allowable it shows. The text is then made here: name, value and unit of each result.

A laminate is not offered yet: its solver's fix for a value left out (PR 1011) has to be in first.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any

from anisotropy_engine.bolted import Bolted, bolted_missing, bolted_report, describe_bolted, one_bolt
from anisotropy_engine.joint import Joint, MissingValues, joint_report

from .bolted_planner import _ROWS_SAID, check_bolted_plan, fastener_sizes, inch_marks
from .bolted_words import NO_FACTOR, Written, _factored, left_over, said_left, sets_a_factor
from .direct_rows import BOLT, Results, Row, results_of
from .direct_steps import STEPS, Refused, counts_factor, is_capacity, shown, take
from .joint_planner import check_joint_plan, described
from .planner import _plain, asked_unplanned, asks_for, decimal_points, only_set_out, quotes, verdict_stated
from .proposals import MAX_QUOTE
from .worked_values import _UNIT, _WRITTEN, unit_of

SOLVERS = {"bonded_joint": "a bonded joint", "bolted_joint": "a bolted, riveted or pinned joint"}
MAX_CANNOT = 240


def as_read(message: str) -> str:
    """The message as the solvers' checks read it, and as the AI is shown it: "1/4 in" is 0.25 in."""
    return inch_marks(fastener_sizes(decimal_points(message)))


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
    (re.compile(r"\b(?:per|on\s+(?:each|one|a)|for\s+(?:each|one|a)|(?:each|one|a\s+single)\s)\s*(?:bolt|fastener|rivet|pin|screw)\b(?!\s+rows?\b)", re.I), "for one bolt", lambda row: row.of == BOLT or "bolt" in row.name),
    (re.compile(r"\baverage\b|\bmean\b", re.I), "an average", lambda row: "verage" in row.name),
    (re.compile(r"\bstrains?\b", re.I), "a strain", lambda row: row.kind == "strain"),
    (re.compile(r"\bstress(?:es)?\b", re.I), "a stress", lambda row: "stress" in row.name.lower()),
)
_IN_UNIT = re.compile(r"(?<!\d)(?<!\d\s)\bin\s+(?=[A-Za-zµμ%])", re.I)
_VERDICT = re.compile(r"\b(?:safe|unsafe|holds?|passes|fails?|ok(?:ay)?|adequate|sufficient|enough)\b", re.I)


class Direct:
    def __init__(self, message: str):
        self.message, self.text = message, as_read(message)
        self.rows: dict[str, Row] = {}
        self.calls: dict[str, Call] = {}

    # ---------------------------------------------------------------------------------------------------------------- what the AI calls

    def solve(self, kind: str, stated: list[dict[str, Any]]) -> dict[str, Any]:
        """A solver on values of the message: its named results, or why there are none and what it still needs."""
        if kind not in SOLVERS:
            return {"refused": [f"{kind!r} is no solver here; they are {', '.join(SOLVERS)}"]}
        raw = [{"path": str(one.get("path") or ""), "value": str(one.get("value") if one.get("value") is not None else ""), "unit": one.get("unit") or None} for one in stated or [] if isinstance(one, dict)]
        plan = {"steps": [{"tool": "describe", "quote": self._opening(), "args": {"stated": raw, "whole": True, "question": None}}], "unread": [], "question": None}
        checked = (check_bolted_plan if kind == "bolted_joint" else check_joint_plan)(plan, self.text, {}, alone=True)
        call = Call(f"s{len(self.calls) + 1}", kind)
        if not checked.steps:
            call.asks = checked.asking
            call.left = left_over(self.text, raw, [])
            self.calls[call.id] = call
            return {"id": call.id, "refused": checked.reasons, **({"needs": call.asks} if call.asks else {})}
        step = checked.steps[0]
        call.kept, call.line = step["change"]["stated"], step.get("text") or step.get("summary") or step.get("line") or ""
        if kind == "bonded_joint" and (wrong := _factored(call.kept, self.text)):
            return {"refused": wrong + ["state the value as the message writes it; a factor of safety goes into a step afterwards"]}
        call.factor = next((float(entry["value"]) for entry in call.kept if entry["path"] == "safety.factor"), None)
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
        self.calls[call.id] = call
        return self._told(call, [self._load_named(row, call) for row in rows])

    def step(self, name: str, given: dict[str, str]) -> dict[str, Any]:
        """A simple step on results and on numbers of the message: its named result, or why there is none."""
        given = {str(key): str(value) for key, value in (given or {}).items() if value not in (None, "")}
        try:
            sid = f"s{len(self.calls) + 1}"
            made, what = take(name, given, self.rows, self.text, sid)
            self._least(name, what)
            made = self._step_beside(name, given, made, sid)
        except Refused as why:
            return {"refused": [str(why)]}
        call = Call(f"s{len(self.calls) + 1}", name, line=made[0].name + f" = {shown(made[0].value, made[0].unit)}", factor=what.get("factor"))
        call.of = tuple(dict.fromkeys(value.strip().split(".")[0] for value in given.values() if value.strip() in self.rows))
        call.notes = list(dict.fromkeys(note for one in call.of for note in self.calls[one].notes))
        own = [{"path": "safety.factor" if key == "factor" else f"step.{key}", "value": value, "unit": None} for key, value in given.items() if value.strip() not in self.rows]
        call.kept = [{"path": "safety.factor", "value": call.factor, "unit": None}] if call.factor else []
        call.left = left_over(self.text, own, call.kept, None, call.factor)
        self.calls[call.id] = call
        return self._told(call, made)

    def reply(self, parts: list[dict[str, Any]]) -> Answer | dict[str, Any]:
        """The answer, or why it is not given yet. A part: `quote`, the message's words that ask it, with `rows`, the ids that answer it; or `needs`, the call that still
        waits for a value; or `cannot`, how it would be worked, in words, where nothing here works it."""
        wrong: list[str] = []
        out: list[str] = []
        asked: list[str] = []
        used: list[str] = []
        asks: list[str] = []
        shown_rows: list[tuple[int, list[Row]]] = []
        for n, part in enumerate(parts or [], start=1):
            quote = str(part.get("quote") or "").strip()
            ids, needs, cannot = [str(one) for one in part.get("rows") or []], part.get("needs"), str(part.get("cannot") or "").strip()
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
            elif needs:
                call = self.calls.get(str(needs))
                if call is None or not call.asks:
                    wrong.append(f"part {n}: {needs} waits for no value")
                    continue
                if over := self._said(call.left):
                    wrong.append(f"part {n}: {needs} did not use {', '.join(over)}, which the message writes: state it there first")
                    continue
                lines, asks = [f"Still needed: {call.asks}"], [*asks, call.asks]
            else:
                if reason := self._words(cannot):
                    wrong.append(f"part {n}: {reason}")
                    continue
                lines = [f"This is not calculated here. {cannot[0].upper()}{cannot[1:]}"]
            out.append("\n".join([f"**{quote[0].upper()}{quote[1:]}**", *lines]))
        wrong += self._factor_kept(used)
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
        notes = list(dict.fromkeys(note for one in behind if any(row_id.split(".")[0] == one and (is_capacity(self.rows[row_id]) or self.rows[row_id].kind in ("count", "failure")) for row_id in used) for note in self.calls[one].notes))
        tail = [*([f"Not checked: {'; '.join(notes)}."] if notes else []), *([f"In your message and not used here: {', '.join(f'“{words}”' for words in unused)}."] if unused else [])]
        return Answer("\n\n".join([*several, *out, *tail]), [self.calls[one].line for one in behind if self.calls[one].line], list(dict.fromkeys(said for one in behind for said in self.calls[one].assumed)), unused, asks, *self._goes_on(behind, asks))

    def _goes_on(self, behind: list[str], asks: list[str]) -> tuple[str | None, dict[str, Any] | None]:
        """The joint the page may hold for the next question. Never one that leaves out a value of the message, a factor of safety above all: an answer worked on it
        would leave that out with nothing said."""
        solved = [self.calls[one] for one in behind if self.calls[one].kind in SOLVERS]
        if asks or len(solved) != 1 or solved[0].left or solved[0].table is None:
            return None, None
        return solved[0].kind, solved[0].table

    # ---------------------------------------------------------------------------------------------------------------- the solvers

    def _opening(self) -> str:
        """Words of the message for a description's quote: the whole of it, or as much as a quote holds."""
        text = self.text.strip()
        return text if len(text) <= MAX_QUOTE else text[:MAX_QUOTE].rsplit(None, 1)[0]

    def _bolted(self, call: Call, raw: list[dict[str, Any]]) -> list[Row]:
        table = describe_bolted(None, call.kept, True)
        if missing := bolted_missing(table):
            if not any(entry["path"].startswith("rows.") for entry in raw) and not _ROWS_SAID.search(self.text):  # one row, which nobody has said
                call.kept = [entry for entry in call.kept if entry["path"] != "rows.count"]
                table = describe_bolted(None, call.kept, True)
                call.line = call.line.replace("; 1 row of bolts", "")
            found = one_bolt(table)
            call.asks, call.factor = asks_for(missing), None  # one bolt's loads have no factor in them, so it is still to be counted
            call.kept = [entry for entry in call.kept if entry["path"] != "safety.factor"]
            call.table = table
            return self._read(call, results_of("one_bolt", found, call.id))
        call.table = table
        return self._read(call, results_of("bolted_joint", bolted_report(Bolted(table)), call.id))

    def _bonded(self, call: Call, steps: list[dict[str, Any]]) -> list[Row]:
        for step in steps:
            step.setdefault("state", "planned")
        call.table = described({}, steps)
        return self._read(call, results_of("bonded_joint", joint_report(Joint(call.table)), call.id))

    @staticmethod
    def _read(call: Call, found: Results) -> list[Row]:
        """A report's rows, with what it does not check and what it assumes kept for the reply."""
        call.notes, call.assumed = found.not_checked, found.assumptions
        return found.rows

    def _load_named(self, row: Row, call: Call) -> Row:
        """A result under a load that was worked out from the message, and not stated in it, says from what."""
        worked = next((entry["worked"] for entry in call.kept if entry["path"].startswith("applied.") and entry.get("worked")), None)
        if not worked:
            return row
        name = row.name.replace(", as stated", f", worked out as {worked}").replace("the load stated", f"the load worked out as {worked}")
        return replace(row, name=name)

    def _told(self, call: Call, rows: list[Row]) -> dict[str, Any]:
        """What the AI sees of a call: its results, what it still needs for the rest, and the message's values it did not use."""
        self.rows |= {row.id: row for row in rows}
        left = self._said(call.left) if call.kind in SOLVERS else []
        return {"id": call.id, "rows": [row.shown() for row in rows], **({"needs_for_the_rest": call.asks} if call.asks else {}), **({"not_used": left} if left else {})}

    def _step_beside(self, name: str, given: dict[str, str], made: list[Row], sid: str) -> list[Row]:
        """A step on a result that reads too strong alone is worked on the lower ones too, and its own result names them."""
        more: list[Row] = []
        lower: dict[str, list[str]] = {row.id: [] for row in made}
        for key, value in given.items():
            of = self.rows.get(value.strip())
            for one in of.beside if of else ():
                if self.rows[one].kind != of.kind:  # a word, such as what fails first, is shown as it is
                    lower = {row_id: [*held, one] for row_id, held in lower.items()}
                    continue
                for row, its in zip(made, take(name, given | {key: one}, self.rows, self.text, sid)[0]):
                    more.append(replace(its, id=f"{its.id}_of_{one.replace('.', '_')}"))
                    lower[row.id].append(more[-1].id)
        return [*(replace(row, beside=tuple(lower[row.id])) for row in made), *more]

    def _least(self, name: str, what: dict[str, Any]) -> None:
        """A number of bolts is found from the weakest way of failing, and never from one of the others."""
        each = getattr(what.get("each"), "row", None)
        if name != "count" or each is None or each.of != BOLT:
            return
        rivals = [row for row in self.rows.values() if row.id.split(".")[0] == each.id.split(".")[0] and row.of == BOLT and is_capacity(row)]
        least = min(rivals, key=lambda row: row.value, default=None)
        if least is not None and least.value < each.value * (1 - 1e-9):
            raise Refused(f"{each.id} is not the least load one bolt can carry: {next((row.id for row in rivals if row.id.endswith('least_per_bolt')), least.id)} is")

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

    def _factor_kept(self, used: list[str]) -> list[str]:
        """A factor of safety the message states is in every margin and every load carried that is shown from a call, or beside it from a step that counts it: a call's own
        factor does not stand for another's."""
        out = []
        covered = {one for row_id in used if (step := self.calls[row_id.split(".")[0]]).factor and step.kind in STEPS for one in self._behind([row_id])}
        for call in (self.calls[one] for one in self._behind(used)):
            if call.kind not in SOLVERS:
                continue
            factors = [(place, reason) for place, reason in call.left if reason == NO_FACTOR and place.bare]
            bare = [row_id for row_id in used if call.id in self._behind([row_id]) and self._moves(row_id) and not self._counts(row_id)]
            if factors and bare and call.id not in covered:
                out.append(f"{', '.join(self._said(factors))} is in the message and not counted in {', '.join(bare)}: count it in a step (allowed, margin or count) on {call.id}'s result and give that one too")
        return out

    def _moves(self, row_id: str) -> bool:
        return is_capacity(self.rows[row_id]) or self.rows[row_id].kind == "count"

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

    @staticmethod
    def _words(text: str) -> str | None:
        """Why the AI's own words are not shown: they may say how something is worked, and no number, no verdict and no more than a line or two."""
        if len(text) > MAX_CANNOT:
            return f"cannot is longer than {MAX_CANNOT} characters"
        numbers = re.search(r"\d", text) or next((word for word in re.findall(r"[a-z]+", text.lower()) if word in _WRITTEN and word not in ("one",)), None)
        if numbers:
            return "cannot holds a number: say how it is worked, in words alone"
        if verdict_stated(text) or _VERDICT.search(_plain(text)):
            return "cannot holds a verdict on the part: say how it is worked, and nothing of the result"
        return None


__all__ = ["Answer", "Direct", "SOLVERS", "as_read"]
