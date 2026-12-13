"""A question about a result answered in words (ADR-0102). The page sends the question and the fact sheet of the result it shows, the
numbers our engine computed (`explanation.json`, ADR-0052). The sections of our own theory pages that the question's words find
(`theory.find`) are put beside them, and a model answers from the two in a fixed schema: the answer, the ids of the sections it rests on,
and whether those sections hold the reason asked for. The model writes prose, so the guard here is the explanation's (ADR-0052): the
answer stands only when every number in it is a number of the fact sheet or of the question, at the precision written. The sections are
named by the page from their ids, never by the model, and an id that was not shown is dropped.

An answer must also be whole and say where its value stands (amendment 10): a sentence that trails off is set aside, an answer that gives
a value for a question asked at a place must name a place, and where the question names an interface the sheet holds, the answer must
name that interface and give no other interface's value without naming it. Each is a reason the model can mend, so the route asks once
more with the set-aside answer and its reason beside the view.

With no model nothing is written: the answer names the sections found and the page says where to read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .assistant import _sentences, _tolerance, number_guard, numbers_in
from .theory import Section
from .verdict_guard import verdict_guard

SECTIONS_SHOWN = 3  # how many sections a question brings to the model
MAX_ANSWER = 1500  # characters; the model is asked for at most three sentences of at most 25 words (ADR-0102 amendment 1)


def answer_schema(ids: list[str]) -> dict[str, Any]:
    """The model's answer: its text, the sections it rests on from those shown, and whether they hold the reason."""
    properties: dict[str, Any] = {"answer": {"type": "string"}, "covered": {"type": "boolean"}}
    if ids:  # with no section found there is none to name
        properties["sections"] = {"type": "array", "items": {"type": "string", "enum": list(ids)}}
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def answer_view(question: str, facts: dict[str, Any], found: list[Section]) -> dict[str, Any]:
    """What the model may see: the question, the fact sheet as the explanation's writer sees it (no name, note, date or record name), and
    the sections found, each with its id, where it is from and its text."""
    return {"question": question, "facts": facts,
            "sections": [{"id": s.id, "from": s.cited(), "text": s.shown} for s in found]}


@dataclass(frozen=True)
class KeptAnswer:
    prose: tuple[str, ...] = ()
    sources: tuple[Section, ...] = ()
    covered: bool = False
    withheld: bool = False
    reason: str | None = None
    again: bool = False  # a reason the model can mend by answering once more (amendment 10); with prose, the answer stands (amendment 11)


# ------------------------------------------------------------------------------------- whole, and read where asked (amendment 10)

TRAILS = re.compile(r"\.{3}|…")  # an answer that trails off was cut short: what it would have said is not known
CUT_SHORT = "the model's answer was cut short: a sentence trails off"
NOT_WHERE_ASKED = "not read where asked"  # how each place reason opens, which the page reads (`lib/result-why.ts`)

# the places a value of a coupon's result is read at, in an engineer's words
_PLACE = (r"(?:pl(?:y|ies)|interfaces?|faces?|surfaces?|mid-?planes?|mid-?length|mid-?span|mid-?point|middle|edges?|holes?|supports?|nose|"
          r"grips?|tabs?|cent(?:re|er)s?|ends?|corners?|elements?|nodes?|gauge|roots?|tips?|layers?|core|skins?|walls?|bondline|adhesive|"
          r"steps?|patch|doubler|notch|ligament|span|halfway|quarter)")
ASKS_AT = re.compile(rf"\bwhere\b|\b(?:at|in|on|of|between|under|below|beneath|above|over|near|across|through)\s+(?:[^\s.,;:?!]+\s+){{0,4}}?{_PLACE}\b", re.I)
SAYS_AT = re.compile(rf"\b{_PLACE}\b|\b[xyz]\s*(?:=|of)?\s*[-+−]?\d", re.I)

# an interface as a question or an answer names it: by the plies either side, by the top or bottom ply, at the mid-plane, or by its z
_PAIR = re.compile(r"\bpl(?:y|ies)\s+(\d+)(?:\s*\([^)]*\))?\s*(?:and|&|/|–|-|to)\s*(?:the\s+)?(?:(?:top|bottom|upper|lower)\s+)?(?:ply\s+)?(\d+)\b", re.I)
_TOP = re.compile(r"\b(?:under|below|beneath)\s+(?:the\s+)?(?:top|uppermost|upper|highest|outermost)\s+ply\b|"
                  r"\b(?:top|uppermost|upper(?:\s*most)?|highest)\s+(?:ply\s+)?interface\b|"
                  r"\bbetween\s+(?:the\s+)?(?:top|uppermost|highest)\s+ply\s+and\b|\band\s+the\s+(?:top|uppermost|highest)\s+ply\b", re.I)
_BOTTOM = re.compile(r"\b(?:over|above|on)\s+(?:the\s+)?(?:bottom|lowest|lowermost)\s+ply\b|"
                     r"\b(?:bottom|lowest|lower(?:\s*most)?)\s+(?:ply\s+)?interface\b|"
                     r"\bbetween\s+(?:the\s+)?(?:bottom|lowest|lowermost)\s+ply\s+and\b|\band\s+the\s+(?:bottom|lowest|lowermost)\s+ply\b", re.I)
_MID = re.compile(r"\bmid-?plane\b", re.I)
_Z = re.compile(r"\bz\s*(?:=|of|at)?\s*([-+−]?\d+(?:\.\d+)?)", re.I)
_VALUE_ENDS = ("left", "right", "value")  # the keys of an interface's values beside its plies, as the sheet writes them


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def interfaces(facts: dict[str, Any]) -> dict[tuple[int, int], dict[str, Any]]:
    """The interfaces a fact sheet names, by the plies below and above each (`<p>_below`, `<p>_above`): each one's z and the sizes of
    the values given at it (`<p>`, `<p>_left`, `<p>_right`, `<p>_value`). An interface named twice (the largest, and the same one in
    the list) is one."""
    found: dict[tuple[int, int], dict[str, Any]] = {}
    for key, below in facts.items():
        if not key.endswith("_below"):
            continue
        prefix = key[: -len("_below")]
        above = facts.get(f"{prefix}_above")
        if not (isinstance(below, int) and isinstance(above, int)) or isinstance(below, bool) or isinstance(above, bool):
            continue
        face = found.setdefault((below, above), {"z": None, "values": set()})
        z = _number(facts.get(f"{prefix}_z"))
        if z is not None:
            face["z"] = z
        for name in (prefix, *(f"{prefix}_{end}" for end in _VALUE_ENDS)):
            value = _number(facts.get(name))
            if value is not None:
                face["values"].add(abs(value))
    return found


def named_interfaces(text: str, faces: dict[tuple[int, int], dict[str, Any]]) -> set[tuple[int, int]]:
    """The interfaces of the sheet that a question or an answer names, in any of the ways above."""
    if not faces:
        return set()
    text = text.replace("−", "-")
    named = {pair for pair in ((min(int(a), int(b)), max(int(a), int(b))) for a, b in _PAIR.findall(text)) if pair in faces}
    top = max(above for _, above in faces)
    if _TOP.search(text):
        named |= {f for f in faces if f[1] == top}
    if _BOTTOM.search(text):
        named |= {f for f in faces if f[0] == 1}
    if _MID.search(text):
        named |= {f for f, d in faces.items() if d["z"] is not None and abs(d["z"]) < 1e-9}
    for token in _Z.findall(text):
        z = float(token.replace("−", "-"))
        named |= {f for f, d in faces.items() if d["z"] is not None and abs(d["z"] - z) <= _tolerance(token.lstrip("+-−")) + 1e-12}
    return named


# what is not a value in a sentence that names places: a coordinate, an angle, a ply's number in brackets
_NOT_VALUES = re.compile(r"\b[xyz]\s*(?:=|of|at)?\s*[-+−]?\d+(?:\.\d+)?|[-+−]?\d+(?:\.\d+)?\s*(?:°|degrees?\b)|\(\s*\d+\s*[,)]", re.I)


def _values_said(sentence: str) -> list[tuple[str, float, float]]:
    """The values a sentence gives, as their sizes: numbers written with a decimal point, once its coordinates, angles and plies'
    numbers in brackets are taken out, so a ply's or an element's number is never read as a value."""
    return [(token, size, allowed) for token, size, allowed in _sizes(_NOT_VALUES.sub(" ", sentence)) if "." in token]


def _sizes(text: str) -> list[tuple[str, float, float]]:
    out = []
    for token in numbers_in(text):
        try:
            out.append((token, abs(float(token)), _tolerance(token)))
        except ValueError:
            continue
    return out


def _of(size: float, allowed: float, values: set[float]) -> bool:
    return any(abs(size - v) <= allowed + 1e-12 * v for v in values)


def _plies(face: tuple[int, int]) -> str:
    return f"between plies {face[0]} and {face[1]}"


def place_reason(text: str, question: str, facts: dict[str, Any]) -> str | None:
    """Why an answer does not stand where the question asked, or None. A value given for a question asked at a place must say where
    it stands; where the question names one interface of the sheet, the answer must name it, and a value of another interface stands
    only in a sentence that names that interface."""
    faces = interfaces(facts)
    asked = named_interfaces(question, faces)
    if len(asked) == 1 and faces:
        [face] = asked
        others = {f: d for f, d in faces.items() if f != face}
        gives_a_shear = False
        for sentence in _sentences(text):
            named_here = named_interfaces(sentence, faces)
            for token, size, allowed in _values_said(sentence):
                if _of(size, allowed, faces[face]["values"]) or _of(size, allowed, {abs(v) for v in _question_numbers(question)}):
                    gives_a_shear = gives_a_shear or _of(size, allowed, faces[face]["values"])
                    continue
                theirs = [f for f, d in others.items() if _of(size, allowed, d["values"])]
                if theirs and not any(f in named_here for f in theirs):
                    return (f"{NOT_WHERE_ASKED}: the answer gives {token}, the value {_plies(theirs[0])}, and the question asks for the "
                            f"interface {_plies(face)}")
                gives_a_shear = gives_a_shear or bool(theirs)
        if gives_a_shear and face not in named_interfaces(text, faces):
            return f"{NOT_WHERE_ASKED}: the answer does not name the interface the question asks for, {_plies(face)}"
    if ASKS_AT.search(question) and _sizes(text) and not SAYS_AT.search(text):
        return f"{NOT_WHERE_ASKED}: the question asks for a value at a place, and the answer does not say where its value is read"
    return None


def _question_numbers(question: str) -> list[float]:
    return [size for _, size, _ in _sizes(question)]


# ------------------------------------------------------------------------------------- the value asked for comes first (amendment 11)

ASKS_VALUE = re.compile(r"\b(?:what(?:\s+(?:is|are|was|were)|'s)|how\s+(?:much|large|big|high|far|deep|great))\b", re.I)
_QUANTITY = re.compile(r"\b(?:stress(?:es)?|strains?|deflections?|displacements?|forces?|loads?|reactions?|moments?|shear|margins?|"
                       r"ratios?|index|indices|frequenc(?:y|ies)|stiffness|modul(?:us|i)|energy|value)\b|[σετ]", re.I)
_NAMED_BY_NUMBER = re.compile(r"\b(?:pl(?:y|ies)|layers?|elements?|nodes?|steps?|meshes|mesh|stages?)\s+\d+\b", re.I)
VALUE_LATE = "the answer gives the value asked for only after its first sentence"


def _gives_a_value(sentence: str) -> bool:
    """Whether a sentence gives a value: a number once its coordinates, angles and the numbers that name a ply, an interface's plies, an
    element, a node or a step are taken out."""
    return bool(_sizes(_NAMED_BY_NUMBER.sub(" ", _PAIR.sub(" ", _NOT_VALUES.sub(" ", sentence)))))


def value_late(text: str, question: str) -> bool:
    """A question that asks for a value got an answer that gives one, but not in its first sentence, which the page shows as the heading:
    the asked number sits in the folded details. An answer that gives no value at all (the sheet does not hold it) is not this."""
    if not (ASKS_VALUE.search(question) and _QUANTITY.search(question)):
        return False
    sentences = _sentences(text)
    return len(sentences) > 1 and not _gives_a_value(sentences[0]) and any(_gives_a_value(s) for s in sentences[1:])


def answer_guard(raw: dict[str, Any], question: str, facts: dict[str, Any], found: list[Section]) -> KeptAnswer:
    """What of the model's answer stands. The text is kept only when every number in it is the fact sheet's or the question's; the
    sections are those it named among the ones shown, in the order shown; `covered` needs at least one of them."""
    text = raw.get("answer")
    if not isinstance(text, str) or not text.strip():
        return KeptAnswer(reason="the model's answer held no text")
    if len(text) > MAX_ANSWER:
        return KeptAnswer(withheld=True, reason="the model's answer was longer than an answer here may be")
    guard = number_guard(text, {**facts, "the question": question})
    if not guard.ok:
        return KeptAnswer(withheld=True, reason="the model's answer held numbers that are in neither the results nor the question: " + ", ".join(guard.offending))
    words = verdict_guard(text, facts)  # no word against the engine's verdict, none deciding for the engineer (ADR-0139)
    if not words.ok:
        return KeptAnswer(withheld=True, reason=words.reason)
    if TRAILS.search(text):  # amendment 10: a sentence that trails off is no answer, whatever its number
        return KeptAnswer(withheld=True, again=True, reason=CUT_SHORT)
    where = place_reason(text, question, facts)
    if where:
        return KeptAnswer(withheld=True, again=True, reason=where)
    named = raw.get("sections") if isinstance(raw.get("sections"), list) else []
    sources = tuple(s for s in found if s.id in named)
    covered = raw.get("covered") is True and bool(sources)
    # amendment 11: right but with the asked value after the heading; it stands, and the model is asked once more to give it first
    late = value_late(text, question)
    return KeptAnswer(prose=_sentences(text), sources=sources if covered else (), covered=covered, again=late, reason=VALUE_LATE if late else None)
