"""Another width for a bolted joint that already has one (ADR-0236 amendment 15): "the load is 8 kN over the joint's whole 80 mm of width" said of a joint 110 mm wide.
Neither width is taken without a word: the message is asked which one holds, whatever it gives the width with, unless it says that the joint is changed or answers that
question already. Widths are compared in millimetres, whatever unit each is written in. Nothing here computes a result."""

from __future__ import annotations

import re
from typing import Any

from anisotropy_engine.bolted import DIAMETERS, across_filled
from anisotropy_engine.units import UNIT_SYSTEMS

from .bolted_words import Written, _measured, _shown, written_in

WIDE_PARTS = r"(?:joint|lap|plate|sheet|strap|skin|panel|splice|laminate|bar|patch|doubler|web|flange)s?"
PIECES = r"(?:sections?|pieces?|portions?|stretch(?:es)?|parts?|lengths?|regions?|segments?|slices?|modules?|zones?|samples?|specimens?)"
_ALL = r"(?:whole|full|entire|total|complete|overall)"
_SAME = 1e-3  # a description rounds its numbers

# words around a width's number that say whose it is
_EACH = re.compile(r"\b(?:every|each|per|any)\s+$|/\s*$", re.I)
_A_STRIP = re.compile(r"^\s*-?\s*(?:wide\s+)?(?:strip|run|slice|bay)\b|^\s*(?:of|along)\s+(?:the|its|their)\s+(?:\w+\s+)?(?:width|edge|seam|length)\b", re.I)
_OF_A_STRIP = re.compile(rf"\b(?:strips?|bays?|unit|representative|typical|{PIECES})\b", re.I)
_ALL_BEFORE = re.compile(rf"\b{_ALL}\s+(?:(?:{WIDE_PARTS}(?:['’]s)?|width)\s+)?(?:(?:of|is|=|:)\s*)?$", re.I)
_WIDTH_BEFORE = re.compile(rf"\b(?:its|{WIDE_PARTS}(?:['’]s)?)\s+(?:{_ALL}\s+)?width\s*(?:(?:of|is|=|:)\s*)?$|\bwidth\s+of\s+(?:the\s+)?{WIDE_PARTS}\s+(?:is|=|:)\s*$", re.I)
_PARTS_BEFORE = re.compile(rf"\b{WIDE_PARTS}\s+(?:(?!each\b|every\b|per\b|on\b|over\b)\w+\s+){{0,3}}$", re.I)
_WIDE_AFTER = re.compile(r"^\s*-?\s*wide\b|^\s+(?:in|of|across\s+the)\s+width\b|^\s+across\b", re.I)
_PART_AFTER = re.compile(rf"^\s*-?\s*(?:wide\s+)?(?:(?!of\b|{PIECES}\b)\w+\s+){{0,2}}?{WIDE_PARTS}\b", re.I)

# words that change the joint, in the part of the sentence that gives the width, or an order before it: "make the load 8 kN and the width 80 mm"
_ORDER = r"make|change|set|use|take|try|reduce|increase|cut|trim|widen|narrow|put"
_CHANGED = re.compile(rf"\b(?:{_ORDER}|chang(?:ed|es|ing)|now|instead|widen(?:ed|ing|s)|narrowed|narrower|narrowing|wider|reduced|increased|becomes?|trimmed|grows?|shrinks?|if|suppose|let|say|"
                      r"correct(?:ion|ed)?|should|actually|rather|sorry|mistake|meant|no\s+longer|(?:what|how)\s+about)\b", re.I)
_ORDERED = re.compile(rf"\b(?:{_ORDER})\b", re.I)
_PART = re.compile(r",(?!\d)|\b(?:and|with|while|but)\b", re.I)
_LOAD = re.compile(r"\b(?:loads?|loaded|forces?|pull\w*|tension|carr\w+|takes\s+\d)\b", re.I)
_ENDS = re.compile(r"(?<=[.?!;])\s+")
_NOT = re.compile(r"\b(?:not|isn['’]t|instead\s+of|rather\s+than|no\s+longer|from|was|were)\s+(?:(?:the|at|to)\s+)?$", re.I)

# an answer with no width in it
_IT = r"(?:(?:use|take|keep|it|that|this|with)(?:['’]s|\s+is|\s+stays?|\s+holds?)?\s+)?(?:the\s+)?"
_NEW_ONE = re.compile(rf"{_IT}(?:new(?:er|est)?|latest|last|second|latter)(?:\s+(?:one|width|value))?(?:\s+holds)?", re.I)
_OLD_ONE = re.compile(rf"{_IT}(?:old(?:er)?|first|earlier|original|previous|former)(?:\s+(?:one|width|value))?(?:\s+holds)?|(?:it\s+is\s+)?(?:unchanged|as\s+before)|(?:it|the\s+width)\s+stays(?:\s+(?:as\s+it\s+(?:is|was)|the\s+same))?", re.I)
_WHOLE_ONE = re.compile(rf"(?:(?:it|that|this|the\s+load)(?:['’]s|\s+is)?\s+)?(?:(?:on|for|over|across)\s+)?(?:the\s+|its\s+)?{_ALL}(?:\s+{WIDE_PARTS})?(?:['’]s)?(?:\s+width|\s+of\s+it)?", re.I)
_EACH_ONE = re.compile(r"(?:(?:it|that|this|the\s+load)(?:['’]s|\s+is)?\s+)?(?:(?:on|per|for|over)\s+)?(?:each|every|per)(?:\s+(?:strip|one|bay))?(?:\s+of\s+(?:it|its\s+width|the\s+width))?", re.I)


def _alike(a: float, b: float) -> bool:
    return abs(a - b) <= _SAME * max(abs(a), abs(b))


def _mm(entry: dict[str, Any] | None, table: dict[str, Any], entries: list[dict[str, Any]]) -> float | None:
    if entry is None or isinstance(entry["value"], bool) or not isinstance(entry["value"], (int, float)) or entry["value"] <= 0:
        return None
    if entry.get("unit") == DIAMETERS:
        bolt = next((one for one in entries if one["path"] == "bolt.diameter" and one.get("unit") != DIAMETERS), None)
        across = _mm(bolt, table, entries) if bolt else _held((table.get("bolt") or {}).get("diameter"), table)
        return None if across is None else entry["value"] * across
    return _measured(entry["unit"], float(entry["value"]))[1] if entry.get("unit") else _held(float(entry["value"]), table)


def _held(value: Any, table: dict[str, Any]) -> float | None:
    system = UNIT_SYSTEMS.get(table.get("units") or "")
    return None if system is None or isinstance(value, bool) or not isinstance(value, (int, float)) else value * system["length"][0] * 1000


def _places(sentence: str, entry: dict[str, Any], mm: float) -> list[Written]:
    """Where the sentence writes a width; for one worked from several numbers, where it writes the last of them."""
    written = [w for w in written_in(sentence) if w.quantity == "length" or not w.quantity]
    if entry.get("worked"):
        used = written_in(str(entry["worked"]).split("=")[0])
        return [w for w in written if used and _alike(w.value, used[-1].value)][-1:]
    return [w for w in written if _alike(w.value, mm) if w.quantity] or [w for w in written if not w.quantity and _alike(w.bare, float(entry["value"]))]


def _clause(sentence: str, place: Written) -> tuple[str, str]:
    """The part of the sentence that gives the width, and what the same sentence says before it."""
    start = max([m.end() for m in _ENDS.finditer(sentence, 0, place.start)], default=0)
    stop = next((m.start() for m in _ENDS.finditer(sentence, place.stop)), len(sentence))
    begin = max([m.end() for m in _PART.finditer(sentence, start, place.start)], default=start)
    end = next((m.start() for m in _PART.finditer(sentence, place.stop, stop)), stop)
    return sentence[begin:end], sentence[start:begin]


def whole_width(sentence: str, place: Written) -> bool:
    """Whether the words beside a width say that it is the joint's: "the joint's whole 80 mm of width", "an 80 mm wide lap", "its width of 80 mm"."""
    before, after = sentence[:place.start], sentence[place.stop:]
    if _EACH.search(before) or re.search(rf"\b(?:each|every|per|any)\s+(?:\w+\s+)?{_ALL}\s+$", before, re.I) or re.match(rf"\s*-?\s*(?:wide\s+)?(?:strips?|bays?|{PIECES})\b", after, re.I):
        return False
    if _ALL_BEFORE.search(before) or _WIDTH_BEFORE.search(before):
        return True
    return not _A_STRIP.match(after) and not _OF_A_STRIP.search(_clause(sentence, place)[0]) and bool(_WIDE_AFTER.match(after) and _PARTS_BEFORE.search(before) or _PART_AFTER.match(after))


def _strips(sentence: str, place: Written) -> bool:
    before, after = sentence[:place.start], sentence[place.stop:]
    if whole_width(sentence, place) or re.match(r"\s*-?\s*wide\b", after, re.I) and _EACH.search(before):  # "each 140 mm wide" is how wide the plates are
        return False
    return bool(_EACH.search(before) or _A_STRIP.match(after) or _OF_A_STRIP.search(_clause(sentence, place)[0]))


def _left_out(sentence: str, place: Written) -> str | None:
    """Whether a number that no step takes is a width of the joint ("joint"), or one that a load is said to be on, which may be the joint's ("either")."""
    before, after = sentence[:place.start], sentence[place.stop:]
    if whole_width(sentence, place) and (_WIDE_AFTER.match(after) or _ALL_BEFORE.search(before) or re.search(r"\bwidth\b[^\d]{0,24}$", before, re.I)):
        return "joint"
    if _strips(sentence, place):
        return None
    if _WIDE_AFTER.match(after) and re.search(r"\bit(?:['’]s|\s+is)\s+(?:\w+\s+)?$", before, re.I):
        return "joint"
    on = re.search(rf"\b(?:over|on|across)\s+(?:an?\s+|(?:the|this)\s+(?:{WIDE_PARTS}['’]s?\s+)?|its\s+)?$", before, re.I) and re.match(r"\s*(?:[.,;?!]|$|(?:of\s+)?width\b)", after, re.I)
    return "either" if on and any(w.quantity == "force" for w in written_in(_clause(sentence, place)[0])) else None


def _changes(sentence: str, place: Written, held: float) -> bool:
    clause, before = _clause(sentence, place)
    if any(_alike(w.value, held) and _NOT.search(sentence[:w.start]) for w in written_in(sentence) if w.quantity == "length"):
        return True
    if _LOAD.search(clause) or any(w.quantity and w.quantity != "length" for w in written_in(clause)) or re.match(r"\s*(?:which|that|whose|being)\b", clause, re.I):
        return False
    return bool(_CHANGED.search(clause) or _ORDERED.search(before))


def _answer(sentence: str, new: Written | None, mm: float, held: float) -> str | None:
    """What a later part of the message answers to the question asked back, which the page sends after the message it was asked of: "new", "held" or "strip"."""
    if new is None:
        return None
    cuts = [m.end() for m in _ENDS.finditer(sentence)]
    for start, stop in reversed(list(zip(cuts, [*cuts[1:], len(sentence)]))):
        if start < new.stop:
            return None  # the width is first told here: nothing was asked of it yet
        part = sentence[start:stop].strip()
        said = part.rstrip(".!;").strip()
        if part.endswith("?") or len(said.split()) > 14:
            continue
        said = re.sub(r"^(?:yes|no|sorry|ok(?:ay)?|right|correct)\s*[,:]?\s+", "", said, flags=re.I)
        numbers = written_in(said)
        if not numbers:
            for name, pattern in (("new", _NEW_ONE), ("held", _OLD_ONE), ("new", _WHOLE_ONE), ("strip", _EACH_ONE)):
                if pattern.fullmatch(said):
                    return name
            continue
        which = lambda w: next((name for name, width in (("new", mm), ("held", held)) if (_alike(w.value, width) if w.quantity == "length" else not w.quantity and _alike(w.bare, width * new.bare / mm))), None)  # noqa: E731
        kept = [w for w in numbers if not _NOT.search(said[:w.start])]
        names = {which(w) for w in kept or numbers}
        if len(names) == 1 and (name := names.pop()):
            if not kept:
                return "held" if name == "new" else "new"
            return "strip" if name == "new" and _EACH.search(said[:kept[0].start]) else name
    return None


def _ask(new: str, held: str, either: bool) -> str:
    if either:
        return f"The joint is {held} wide so far. Is {new} its whole width now, or is the load on each {new} of it?"
    return f"Which width holds for the joint: the {held} it has so far, or {new}?"


def another_width(entries: list[dict[str, Any]], sentence: str, table: dict[str, Any], given: bool = False) -> tuple[list[dict[str, Any]], str | None, bool]:
    """The entries of a description, the question to ask back where the message gives the joint another width than it has, and whether whose width a force is on is settled
    here. `table`: the joint before the message, empty for one described anew. `given`: a comparison or a design of the plan takes a width of the message."""
    at = {entry["path"]: entry for entry in entries}
    on, own, told = at.get("applied.width"), at.get("layout.width"), (at.get("applied.width_is") or {}).get("value")
    layout = across_filled(table).get("layout") or {} if table else {}
    held = None if layout.get("width_from") == "spacing" else _held(layout.get("width"), table)  # one bolt's spacing is no width that was told
    held_said = None if held is None else f"{layout['width']:.6g} {UNIT_SYSTEMS[table['units']]['length'][1]}"
    before = table.get("applied") or {}
    either, new = False, None
    on_m, own_m = _mm(on, table, entries), _mm(own, table, entries)
    if on_m is not None and (own_m is None or not _alike(on_m, own_m)):
        places = _places(sentence, on, on_m)
        first, whole = next(iter(places), None), any(whole_width(sentence, w) for w in places)
        strips = first is not None and _strips(sentence, first)
        against, against_said = (own_m, _shown(own)) if own_m is not None else (held, held_said)
        discussed = "strip" in before and _alike(_held(before["strip"], table) or 0.0, on_m)
        if against is not None and not _alike(on_m, against) and (whole or not strips and (_answer(sentence, first, on_m, against) or told != "strip" and not discussed and (own_m is None or told == "joint"))):
            new, width, at_, held_, held_said_, either = on, on_m, first, against, against_said, not whole and told != "joint"
    if new is None and own_m is not None and held is not None and not _alike(own_m, held):
        places = _places(sentence, own, own_m)
        if any(whole_width(sentence, w) for w in places) or not places or not _strips(sentence, places[0]):
            new, width, at_, held_, held_said_ = own, own_m, next(iter(places), None), held, held_said
    if new is None and on is None and own is None and held is not None and not given:  # a width that no step takes
        for w in written_in(sentence):
            if w.quantity == "length" and not _alike(w.value, held) and (whose := _left_out(sentence, w)) and _answer(sentence, w, w.value, held) is None and not _changes(sentence, w, held):
                return entries, _ask(sentence[w.start:w.stop].strip(), held_said, whose == "either"), False
    if new is None:
        return entries, None, False
    answer = _answer(sentence, at_, width, held_)
    if answer is None and at_ is not None and _changes(sentence, at_, held_):
        answer = "new"
        if new is own:
            return entries, None, False  # a force beside it is read as ever
    if answer is None:
        return entries, _ask(_shown(new), held_said_, either), False
    rest = [entry for entry in entries if entry not in (on, own) and entry["path"] != "applied.width_is"]
    is_on = lambda whose: [{"path": "applied.width_is", "value": whose, "unit": None}] if "applied.force" in at else []  # noqa: E731
    if answer == "strip":
        return [*rest, *([own] if own is not None and own is not new else []), {**new, "path": "applied.width"}, *is_on("strip")], None, True
    if new is own and on is not None and not _alike(on_m or 0.0, own_m) and _strips(sentence, next(iter(_places(sentence, on, on_m)), at_)):  # the force is on a strip of its own
        return ([entry for entry in entries if entry is not own] if answer == "held" else entries), None, False
    if answer == "new":
        return [*rest, {**new, "path": "layout.width"}, *is_on("joint")], None, True
    return [*rest, *([own] if own is not None and own is not new else []), *is_on("joint")], None, True


__all__ = ["PIECES", "WIDE_PARTS", "another_width", "whole_width"]
