"""Which parts of a joint's problem a plan's steps give, beside the words each step quotes (ADR-0238 amendment 1).

A problem in lettered parts asks for one result in several places: the load each of two joints fails at in (a), the plot of the stress at that
load in (c), the ratio of the two in (d). One step that sets the joints side by side gives all of it, and its quote stands in one part. A plan
refused for the others is written again at twice the cost and with the same card three times, and one that stands says "not in this answer" of
what the answer holds. So a clause is given where a step of its own part draws or works it, or where one step works those joints as a whole.
It is never given where the words before it state a value no step works, which is another joint than the plan's."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from .planner import _span_of, part_starts
from .proposals import numbers_written

# What a result along a bond or of a joint is called, by what gives it.
_FAILS = r"\b(?:fail\w*|strengths?|carr(?:y|ies)|capacity|ultimate|break\w*|breaks?|weaker|stronger|elastic\s+limit)\b"
_SHEAR = r"\b(?:shear|stress\w*|strains?|peaks?|peeks?|plastic|yield\w*)\b|[τγ]"
_LOADS = r"\b(?:resultants?|forces?|loads?)\b"
_TOPICS = tuple((name, re.compile(words, re.I)) for name, words in (("fails", _FAILS), ("shear", _SHEAR), ("loads", _LOADS)))
_SIDE_BY_SIDE = re.compile(r"\b(?:ratio|compar\w+|versus|vs|together|both|each)\b", re.I)
# What asks for a drawing, and what a drawing is
_DRAWS = re.compile(r"(?:(?:re-?)?plot|draw|graph|sketch|show|indicate|label|mark)\b", re.I)
_DRAWING = re.compile(r"\b(?:plots?|graphs?|curves?|profiles?|diagrams?)\b", re.I)
# What no step of a hand answer in values gives by the way: another calculation, a choice, a formula or a reason is a step of its own or no step
_ITS_OWN = re.compile(r"\b(?:temperature\w*|thermal\w*|cur(?:e|ed|ing)|heat\w*|cool\w*|peel\w*|bend\w*|moments?|buckl\w*|weights?|mass|fatigue|cycl\w*|finite|elements?|fe[am]?|mesh\w*|solid|"
                      r"cost|optim\w*|best|recommend\w*|design|how\s+long|minimum|shortest|deriv\w*|formulas?|equations?|expressions?|explain|why|assum\w*|λ|lambda)\b", re.I)
_EXAMPLE = re.compile(r"\(\s*(?:e\.\s?g\.|i\.\s?e\.|for example|such as)[^)]*\)?", re.I)
_FACTOR = re.compile(r"(?<![\w.])\d+(?:\.\d+)?\s*(?=[τλγησα]|[clℓ]\b)", re.I)  # "2 τ l", "2c": no value of a joint's
# What each answer's card gives beside what it is asked for (`lib/joint-card.ts`): the shear stress along the bond, or the loads in the parts
_ANSWER_GIVES = {"limit": {"fails", "shear"}, "failure": {"fails", "shear"}, "breaks": {"fails", "shear"}, "yielded": {"shear"}, "design": {"fails", "shear"}, "peak": {"shear"},
                 "stations": {"shear"}, "transverse": {"fails", "shear"}, "forces": {"loads"}, "steps": {"loads"}, "equations": {"loads"}, "whole": {"fails", "shear", "loads"}}
# What a comparison at several values of one input does not show: how each of them runs along its bond, and how much of it has yielded
_ALONG = re.compile(r"\b(?:profiles?|distributions?)\b|\balong\s+(?:the\s+|its\s+|their\s+)?(?:bond\w*|overlaps?|joints?|laps?)\b|\b(?:vs\.?|versus|against)\s+x\b|\(\s*x\s*\)"
                    r"|\b(?:plastic|yielded|elastic)\s+(?:zones?|regions?|lengths?|parts?)\b", re.I)
# The most a bond carries however long, as a text's simplified solution has it: part of every answer on the load an adhesive fails at
_LONG = re.compile(r"\btanh\b|\b(?:simplif\w*|approximat\w*|long|infinite\w*)[\s-]+(?:\w+[\s-]+)?(?:solution|overlap|equation|formula|joint|bond)\b", re.I)


def _entries(args: Any) -> list[dict[str, Any]]:
    """Every value a step of the raw plan states, its cases' among them."""
    if not isinstance(args, dict):
        return []
    rows = [args.get("stated"), *(case.get("stated") for case in args.get("cases") or [] if isinstance(case, dict))]
    return [entry for row in rows if isinstance(row, list) for entry in row if isinstance(entry, dict)]


class Parts:
    """The parts of a sentence, and where the steps of a raw plan stand in them."""

    def __init__(self, steps: list[Any], sentence: str) -> None:
        self.sentence, self.starts = sentence, part_starts(sentence)
        self.steps: list[tuple[str, str, int, tuple[int, int]]] = []  # (tool, "ranged" for cases over a range; asks; the part its quote begins in; its span)
        self.numbers: set[Decimal] = set()  # every number a step works with
        self.yields = False  # whether the adhesive has a plastic strain, and so another curve at its failure than at its elastic limit
        for step in steps:
            if not isinstance(step, dict) or not isinstance(step.get("args"), dict):
                continue
            span = _span_of(step["quote"], sentence) if isinstance(step.get("quote"), str) and step["quote"].strip() else None
            self.yields = self.yields or any(str(entry.get("path")).endswith("plastic_strain") and any(numbers_written(str(entry.get("value") or ""))) for entry in _entries(step["args"]))
            self.numbers |= {abs(value) for entry in _entries(step["args"]) for value in numbers_written(str(entry.get("value") or ""))}
            if span and step.get("tool") != "describe":
                tool = "ranged" if step.get("tool") == "cases" and step["args"].get("stated") else str(step.get("tool"))  # joints over a range are drawn against it, not along the bond
                self.steps.append((tool, str(step["args"].get("asks") or ""), self.part(span[0]), span))

    def part(self, at: int) -> int:
        return sum(start <= at for start in self.starts) - 1

    def _new_value(self, start: int, stop: int) -> bool:
        """Whether the words from the last step's quote, or from the part's beginning, to the clause's end write a number no step works with."""
        begins = self.starts[self.part(start)]
        after = max([begins, *(end for *_, (at, end) in self.steps if begins <= at and end <= start)])
        said = _FACTOR.sub(" ", _EXAMPLE.sub(" ", self.sentence[after:stop]))
        said = re.sub(r"^\s*\(?\w[).]\s", " ", said) if after == begins else said  # the part's own mark
        return not {abs(value) for value in numbers_written(said)} <= self.numbers

    def _topic(self, clause: str) -> str | None:
        return next((name for name, words in _TOPICS if words.search(clause)), None)

    def _as_a_whole(self, tool: str, asks: str, at: int, start: int, clause: str) -> bool:
        """Whether an earlier step works its joints as a whole, for the parts after it too: drawn at the load stated, or at the elastic limit, which is no
        drawing at the failure of an adhesive that yields first."""
        return tool in ("cases", "ranged") and asks == "whole" and at < self.part(start) and not (self.yields and _DRAWS.match(clause) and re.search(r"\bfail|\bultimate\b", clause, re.I))

    def drawn(self, start: int, stop: int) -> bool:
        """Whether the clause asks for a drawing of what a step of its own part draws, or joints worked as a whole before it: the stress or the loads along the bond."""
        clause, part = self.sentence[start:stop], self.part(start)
        if not _DRAWS.match(clause) or _ITS_OWN.search(clause) or self._new_value(start, stop):
            return False
        wants = "shear" if re.search(_SHEAR, clause, re.I) else "loads" if re.search(_LOADS, clause, re.I) else None
        if wants is None and not _DRAWING.search(clause):
            return False
        along = bool(_ALONG.search(clause))
        return any((at == part or self._as_a_whole(tool, asks, at, start, clause)) and (tool == "cases" or tool == "ranged" and not along
                   or tool == "answer" and (gives := _ANSWER_GIVES.get(asks)) is not None and (wants is None or wants in gives)) for tool, asks, at, _ in self.steps)

    def given(self, start: int, stop: int) -> bool:
        """Whether a step of the plan gives what the clause asks for, though it quotes other words."""
        clause, part = self.sentence[start:stop], self.part(start)
        if self.drawn(start, stop):
            return True
        topic = self._topic(clause)
        if _ITS_OWN.search(clause) or topic is None and not _SIDE_BY_SIDE.search(clause) or self._new_value(start, stop):
            return False
        along = bool(_ALONG.search(clause))
        for tool, asks, at, _ in self.steps:  # joints side by side give their loads, their stresses and the ratios of them
            if (tool == "cases" or tool == "ranged" and not along) and (at == part or self._as_a_whole(tool, asks, at, start, clause)):
                return True
        # the words before the first part say what the parts ask for
        return part == 0 and len(self.starts) > 1 and any(at > 0 and (tool in ("cases", "ranged", "compare") or tool == "answer" and topic in _ANSWER_GIVES.get(asks, ())) for tool, asks, at, _ in self.steps)

    def met(self, quote: str) -> bool:
        """Whether words the plan lists as not read are in its answer all the same: a drawing its step draws, or the most a longer bond carries, beside
        the load the adhesive fails at."""
        span = _span_of(quote, self.sentence)
        if span is None:
            return False
        if self.drawn(*span):
            return True
        part = self.part(span[0])
        return bool(_LONG.search(quote)) and not _ITS_OWN.search(_LONG.sub(" ", quote)) and any(at == part and asks == "failure" for _, asks, at, _ in self.steps)

    def along(self, quote: str) -> bool:
        """Whether the part a step's quote stands in asks how something runs along the bond, or how much of it has yielded."""
        span = _span_of(quote, self.sentence)
        if span is None:
            return False
        part = self.part(span[0])
        return bool(_ALONG.search(self.sentence[self.starts[part]:self.starts[part + 1] if part + 1 < len(self.starts) else len(self.sentence)]))
