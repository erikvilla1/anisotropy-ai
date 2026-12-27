"""Another width for a bolted joint that already has one (ADR-0236 amendment 15): "the load is 8 kN over the joint's whole 80 mm of width" said of a joint 110 mm wide.
Neither width is taken without a word: a later message that plainly gives the joint another width is asked which one holds, unless it says that the joint is changed or answers
that question already. A joint described anew has one statement to go by and is never asked. Widths are compared in millimetres, whatever unit each is written in, and a number is
a width only where the message says it of the joint or of the load, never where it is a spacing, a thickness or a distance. Nothing here computes a result."""

from __future__ import annotations

import re
from typing import Any

from anisotropy_engine.bolted import DIAMETERS, across_filled
from anisotropy_engine.units import UNIT_SYSTEMS

from .bolted_words import Written, _measured, _shown, written_in

WIDE_PARTS = r"(?:joint|lap|plate|sheet|strap|skin|panel|splice|laminate|bar|patch|doubler|web|flange)s?"
PIECES = r"(?:sections?|pieces?|portions?|stretch(?:es)?|parts?|lengths?|regions?|segments?|slices?|modules?|zones?|samples?|specimens?)"
_ALL = r"(?:whole|full|entire|total|complete|overall)"
_REPEATS = r"(?:strips?|runs?|slices?|bays?|repeats?|units?|cells?|modules?)"
_SAME = 1e-3  # a description rounds its numbers

# words around a number that say it is no width of the joint at all
_NO_WIDTH = r"(?:washers?|spacers?|packings?|fillers?|shims?|tabs?|stiffeners?|heads?|holes?|bolts?|fasteners?|rivets?)"
_OTHER_AFTER = re.compile(rf"^\s*-?\s*(?:of\s+)?(?:(?:the|its|their)\s+)?(?:apart|thick\w*|pitch|spac\w+|cent(?:re|er)s?|(?:in\s+)?diameter|long|deep|high|overlap|(?:end|edge|side)\s+distance|from|between|(?:wide\s+)?{_NO_WIDTH})\b", re.I)
_OTHER_BEFORE = re.compile(rf"\b(?:apart|thick(?:ness(?:es)?)?|pitch|spac(?:ed|ing)|overlaps?|overlapping|diameter|distance|length|long|deep|gap|{_NO_WIDTH}(?:\s+plates?)?)\s+(?:(?:of|is|are|at|by|=|:|to|now|stays?|a|the|full|whole)\s+){{0,3}}$", re.I)
_SIDE_TO_SIDE = re.compile(r"^\s*(?:from|between)\s+(?:one\s+|the\s+)?(?:sides?|edges?)\b(?!\s+of\b)", re.I)
_SIDES_BEFORE = re.compile(r"\b(?:edges|sides)\s+(?:\w+\s+){0,2}$|\bwidth\s+(?:\w+\s+){0,4}$", re.I)

# words around a width's number that say whose it is
_EACH = re.compile(r"\b(?:every|each|per|any)\s+$|/\s*$", re.I)
_EACH_ALL = re.compile(rf"\b(?:each|every|per|any)\s+(?:\w+\s+)?{_ALL}\s+(?:width\s+(?:of\s+)?)?$", re.I)
_REPEAT_BEFORE = re.compile(rf"\b{_REPEATS}\s+(?:(?!and\b)\w+\s+){{0,3}}$", re.I)
_REPEAT_AFTER = re.compile(rf"^\s*-?\s*(?:wide\s+)?(?:\w+\s+)?{_REPEATS}\b|^\s*(?:wide\s+)?(?:of|in|on)\s+(?:the\s+)?(?:width\s+(?:of|in)\s+)?(?:each|every|an?|one)\b", re.I)
_SOME_OF_IT = re.compile(r"^\s*(?:of|along)\s+(?:the|its|their)\s+(?:\w+\s+)?(?:width|edge|seam|length)\b", re.I)
_OF_A_STRIP = re.compile(rf"\b(?:strips?|bays?|unit|representative|typical|{PIECES})\b", re.I)
_ALL_BEFORE = re.compile(rf"\b{_ALL}\s+(?:(?:{WIDE_PARTS}(?:['’]s)?|width)\s+)?(?:(?:of|is|=|:)\s*)?$", re.I)
_ALL_AFTER = re.compile(rf"^\s*(?:$|[.,;:?!)]|-?\s*wide\b|(?:of|in|across)\s+(?:(?:the|its)\s+)?(?:width|it|{WIDE_PARTS})\b|across\b|(?:and|with|now|is|as)\b|{WIDE_PARTS}\b)", re.I)
_WIDTH_BEFORE = re.compile(rf"\b(?:its|{WIDE_PARTS}(?:['’]s)?)\s+(?:{_ALL}\s+)?width\s*(?:(?:of|is|=|:)\s*)?$|\bwidth\s+of\s+(?:the\s+)?{WIDE_PARTS}\s+(?:is|=|:)\s*$", re.I)
_ITS_OWN = re.compile(rf"\b{WIDE_PARTS}['’]s?\s+$", re.I)
_IT_IS = re.compile(r"\bit(?:['’]s|\s+is)\s+(?:\w+\s+)?$", re.I)
_PARTS_BEFORE = re.compile(rf"\b{WIDE_PARTS}\s+(?:(?!each\b|every\b|per\b|on\b|over\b)\w+\s+){{0,3}}$", re.I)
_WIDE_AFTER = re.compile(r"^\s*-?\s*wide\b|^\s+(?:in|of|across\s+the)\s+width\b|^\s+across\b", re.I)
_PART_AFTER = re.compile(rf"^\s*-?\s*(?:wide\s+(?:(?!of\b|{PIECES}\b)\w+\s+){{0,2}}?)?{WIDE_PARTS}\b|^\s*(?:that\s+)?the\s+{WIDE_PARTS}\s+(?:is|are)\s+wide\b", re.I)
_LAID = re.compile(rf"\b(?:over|on|across|through)\s+(?:(?:about|only|just)\s+)?(?:an?\s+(?:width\s+of\s+)?|(?:the|this)\s+(?:{WIDE_PARTS}['’]s?\s+)?|its\s+)?$", re.I)

# words that change the joint, in the part of the sentence that gives the width, or an order before it: "make the load 8 kN and the width 80 mm"
_ORDER = r"make|change|set|use|take|try|reduce|increase|cut|trim|widen|narrow|put"
_CHANGED = re.compile(rf"\b(?:{_ORDER}|chang(?:ed|es|ing)|now|instead|widen(?:ed|ing|s)|narrowed|narrower|narrowing|wider|reduced|increased|becomes?|trimmed|grows?|shrinks?|if|suppose|let|say|"
                      r"correct(?:ion|ed)?|should|actually|rather|sorry|mistake|meant|no\s+longer|(?:what|how)\s+about)\b", re.I)
_ORDERED = re.compile(rf"\b(?:{_ORDER})\b", re.I)
_PART = re.compile(r",(?!\d)|\b(?:and|with|while|but)\b", re.I)
_LOAD = re.compile(r"\b(?:loads?|loaded|forces?|pull\w*|tension|carr\w+|takes\s+\d)\b", re.I)
_ENDS = re.compile(r"(?<=[.?!;])\s+")
_NOT = re.compile(r"\b(?:not|isn['’]t|instead\s+of|rather\s+than|no\s+longer|from|was|were)\s+(?:(?:the|at|to)\s+)?$", re.I)

# a width told as such and no load on it: "the width is 80 mm", not "the loaded width is 80 mm"
_A_WIDTH_IS = re.compile(r"(?<!load )(?<!loaded )(?<!load's )(?<!force's )\bwidth\s+(?:(?!of\b|on\b|under\b|that\b|which\b|load\w*|force|carr\w+|takes?\b)\w+\s+){0,4}?(?:is|are|measures?|=|:)\s+(?:now\s+)?$", re.I)
_IS_THE_WIDTH = re.compile(r"^\s+is\s+(?:the|its)\s+(?:\w+\s+)?width\b(?!\s+(?:that|which|the|under|of\s+the\s+load))", re.I)

# the plain forms an answer is taken in, each from end to end: "@n" is the new width in it, "@h" the one the joint has. Any other word about a width is asked again
_COURTESY = re.compile(r"^(?:(?:(?:yes|ok(?:ay)?|sorry|oops)\s*[,:]?|(?:no|right|correct)\s*[,:])\s+)+|\s*,?\s+(?:please|sorry|thanks|thank\s+you)$", re.I)
_ONLY_COURTESY = re.compile(r"(?:yes|no|ok(?:ay)?|sorry|oops|right|correct|please|thanks|thank\s+you)", re.I)
_HOLDS = (r"(?:(?:now|so)\s+)?(?:(?:it|its\s+width|the\s+(?:whole\s+)?(?:joint|lap|plates?|width)|the\s+joint['’]s\s+width|the\s+width\s+of\s+the\s+joint)(?:['’]s|\s+(?:is|are|stays?|remains?)(?:\s+at)?)\s+(?:(?:now|still)\s+)?"
          r"|(?:please\s+)?(?:use|take|keep|go\s+with|leave\s+it\s+at)\s+(?:the\s+)?|the\s+)?@([nh])(?:\s*-?\s*wide)?(?:\s+(?:one|joint|width))?"
          r"(?:\s+(?:it\s+is|is\s+(?:right|correct)|is\s+(?:the|its)\s+(?:whole\s+)?width|holds|now|still))?(?:\s+now)?")
_PLAIN = [("yes", re.compile(_HOLDS, re.I)), ("yes", re.compile(rf"{_HOLDS}\s*,?\s*\(?(?:and\s+)?not\s+(?:the\s+)?@([nh])\)?", re.I)), ("no", re.compile(r"(?:it\s+is\s+)?not\s+(?:the\s+)?@([nh])(?:\s*-?\s*wide)?", re.I)),
          ("no", re.compile(r"(?:please\s+)?(?:ignore|forget|drop)\s+(?:the\s+)?@([nh])", re.I)), ("no", re.compile(r"(?:the\s+)?@([nh])\s+(?:is|was)\s+(?:wrong|a\s+typo|a\s+mistake)", re.I)),
          ("each", re.compile(r"(?:(?:the\s+load|it)\s+is\s+)?(?:(?:on|over|for)\s+)?(?:each|every|per)\s+@(n)(?:\s+(?:wide\s+)?strip)?(?:\s+of\s+(?:it|(?:its\s+|the\s+)?width|the\s+joint))?", re.I))]
_NEW_ONE = re.compile(r"(?:(?:use|take)\s+)?the\s+new(?:er)?(?:\s+(?:one|width))?(?:\s+holds)?", re.I)
_OLD_ONE = re.compile(r"(?:(?:use|take|keep)\s+)?the\s+(?:old(?:er)?|original|previous)(?:\s+(?:one|width))?(?:\s+holds)?|(?:it\s+is\s+)?(?:unchanged|as\s+before)|(?:it|the\s+width)\s+stays(?:\s+(?:as\s+it\s+(?:is|was)|the\s+same))?", re.I)
_WHOLE_ONE = re.compile(rf"(?:it\s+is\s+|on\s+)?(?:the\s+|its\s+){_ALL}(?:\s+(?:joint|width))(?:\s+now)?", re.I)
_EACH_ONE = re.compile(r"(?:(?:it|the\s+load)\s+is\s+)?(?:on\s+)?(?:each|every|per)(?:\s+(?:strip|one))?(?:\s+of\s+(?:it|its\s+width|the\s+width))?", re.I)
_OF_A_WIDTH = re.compile(r"\b(?:width|wide|wider|narrow\w*|this|that|these|those|ones?|both|neither|either|old|new|first|second|former|latter|last|other|another)\b", re.I)
_POINTS_ON = re.compile(r"\b(?:this|these|following|follows|below|next)\b", re.I)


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


def _another(sentence: str, place: Written) -> bool:
    """Whether the words beside a number say that it is no width: a spacing, a thickness, a distance, or the size of a washer or a hole."""
    before, after = sentence[:place.start], sentence[place.stop:]
    if _SIDES_BEFORE.search(before) or _SIDE_TO_SIDE.match(after) and re.search(r"\bto\s+(?:the\s+)?(?:side|edge|other)\b", after[:40], re.I):
        return False  # "the free edges are 80 mm apart", "80 mm from side to side"
    return bool(_OTHER_AFTER.match(after) or _OTHER_BEFORE.search(before))


def _places(sentence: str, entry: dict[str, Any], mm: float) -> list[Written]:
    """Where the sentence writes a width; for one worked from several numbers, where it writes the last of them."""
    written = [w for w in written_in(sentence) if w.quantity == "length" or not w.quantity]
    if entry.get("worked"):
        used = written_in(str(entry["worked"]).split("=")[0])
        return [w for w in written if used and _alike(w.value, used[-1].value)][-1:]
    found = [w for w in written if _alike(w.value, mm) if w.quantity] or [w for w in written if not w.quantity and _alike(w.bare, float(entry["value"]))]
    if not found and (m := re.search(rf"/\s*({re.escape(f'{entry["value"]:g}')}(?![\d.]*\d)\s*{re.escape(entry.get('unit') or '')})", sentence)):  # "9 kN/80 mm"
        found = [Written(m.start(1), m.end(1), "length", mm, float(entry["value"]))]
    return found


def _clause(sentence: str, place: Written) -> tuple[str, str]:
    """The part of the sentence that gives the width, and what the same sentence says before it."""
    start = max([m.end() for m in _ENDS.finditer(sentence, 0, place.start)], default=0)
    stop = next((m.start() for m in _ENDS.finditer(sentence, place.stop)), len(sentence))
    begin = max([m.end() for m in _PART.finditer(sentence, start, place.start)], default=start)
    end = next((m.start() for m in _PART.finditer(sentence, place.stop, stop)), stop)
    return sentence[begin:end], sentence[start:begin]


def each_width(sentence: str, place: Written) -> bool:
    """Whether a load is said to be on each, every or per so much width, or on a strip or a bay so wide."""
    before, after = sentence[:place.start], sentence[place.stop:]
    start = max([m.end() for m in _ENDS.finditer(before)], default=0)
    if re.match(r"\s*-?\s*wide\b", after, re.I) and _EACH.search(before) and not _REPEAT_AFTER.match(after):  # "each 140 mm wide" is how wide the plates are
        return False
    return bool(_EACH.search(before) or _EACH_ALL.search(before) or _REPEAT_BEFORE.search(before[start:]) or _REPEAT_AFTER.match(after))


def whole_width(sentence: str, place: Written) -> bool:
    """Whether the words beside a width say that it is the joint's: "the joint's whole 80 mm of width", "an 80 mm wide lap", "its width of 80 mm"."""
    before, after = sentence[:place.start], sentence[place.stop:]
    if _another(sentence, place) or _EACH.search(before) or each_width(sentence, place) or re.match(rf"\s*-?\s*(?:wide\s+)?{PIECES}\b", after, re.I):
        return False
    if (_ALL_BEFORE.search(before) or _ITS_OWN.search(before)) and _ALL_AFTER.match(after) or _WIDTH_BEFORE.search(before) or _WIDE_AFTER.match(after) and _IT_IS.search(before):
        return True
    return not _SOME_OF_IT.match(after) and not _OF_A_STRIP.search(_clause(sentence, place)[0]) and bool(_WIDE_AFTER.match(after) and _PARTS_BEFORE.search(before) or _PART_AFTER.match(after))


def _strips(sentence: str, place: Written) -> bool:
    return not whole_width(sentence, place) and bool(each_width(sentence, place) or _SOME_OF_IT.match(sentence[place.stop:]) or _OF_A_STRIP.search(_clause(sentence, place)[0]))


def _left_out(sentence: str, place: Written) -> str | None:
    """Whether a number that no step takes is a width of the joint ("joint"), or one that a load is said to be on, which may be the joint's ("either")."""
    before, after = sentence[:place.start], sentence[place.stop:]
    if _another(sentence, place):
        return None
    if whole_width(sentence, place) and (_WIDE_AFTER.match(after) or _ALL_BEFORE.search(before) or _ITS_OWN.search(before) or re.search(r"\bwidth\b[^\d]{0,24}$", before, re.I)):
        return "joint"
    if _strips(sentence, place):
        return None
    on = _LAID.search(before) and re.match(r"\s*(?:[.,;?!]|$|(?:of\s+)?width\b)", after, re.I)
    return "either" if on and any(w.quantity == "force" for w in written_in(_clause(sentence, place)[0])) else None


def _changes(sentence: str, place: Written, held: float) -> bool:
    clause, before = _clause(sentence, place)
    if any(_alike(w.value, held) and _NOT.search(sentence[:w.start]) for w in written_in(sentence) if w.quantity == "length"):
        return True
    if _LOAD.search(clause) or any(w.quantity and w.quantity != "length" for w in written_in(clause)) or re.match(r"\s*(?:which|that|whose|being)\b", clause, re.I):
        return False
    return bool(_CHANGED.search(clause) or _ORDERED.search(before))


def _offers_each(sentence: str, places: list[Written], width: float, held: float) -> bool:
    """Whether the number may be so much of the joint that a load is on, so that the question offers it. Not where it is told as the joint's width, or as a width and nothing else."""
    if not places or width >= held or any(whole_width(sentence, w) for w in places):
        return False
    before, after = sentence[:places[0].start], sentence[places[0].stop:]
    return not (_A_WIDTH_IS.search(before) or _IS_THE_WIDTH.match(after) or _SIDES_BEFORE.search(before) and re.match(r"\s*apart\b", after, re.I) or _SIDE_TO_SIDE.match(after))


def _vote(part: str, new: Written, mm: float, held: float) -> tuple[str, bool] | None:
    """What one sentence of an answer settles: "new", "held" or "strip" where it is one of the plain forms from end to end, "open" where it is not. The second: whether it names the
    width that holds, and not only the one that does not; for "open", whether it speaks of a width. None: it is about something else."""
    said = part.rstrip(".!;").strip()
    while (short := _COURTESY.sub("", said)) != said:
        said = short
    if not said or _ONLY_COURTESY.fullmatch(said):
        return None
    marked, at, widths, others = "", 0, 0, 0
    for w in written_in(said):
        if w.quantity not in ("length", "") or _another(said, w):
            others += 1
            continue
        name = next((name for name, width in (("n", mm), ("h", held)) if (_alike(w.value, width) if w.quantity else _alike(w.bare, width * new.bare / mm))), None)
        widths += name is not None or bool(w.quantity)
        if name:
            marked, at = f"{marked}{said[at:w.start]}@{name}", w.stop
    marked += said[at:]
    if not widths:
        name = next((name for name, pattern in (("new", _NEW_ONE), ("held", _OLD_ONE), ("new", _WHOLE_ONE), ("strip", _EACH_ONE)) if pattern.fullmatch(said)), None)
        return (name, True) if name else ("open", bool(_OF_A_WIDTH.search(said))) if not others or _OF_A_WIDTH.search(said) else None
    for how, pattern in _PLAIN:
        if (found := pattern.fullmatch(marked)) and len(set(found.groups())) == len(found.groups()):
            return ("strip", True) if how == "each" else ("new" if (found[1] == "n") == (how == "yes") else "held", how == "yes")
    return "open", True


def _replies(sentence: str, new: Written) -> tuple[list[str], list[str]]:
    """The sentences after the one that tells a width, up to the first question and after it. The page sends an answer after the message it was asked of, and one more after those before."""
    cuts = [m.end() for m in _ENDS.finditer(sentence)]
    parts = [sentence[start:stop].strip() for start, stop in zip(cuts, [*cuts[1:], len(sentence)]) if start >= new.stop]
    asked = next((n for n, part in enumerate(parts) if part.endswith("?")), len(parts))
    return parts[:asked], parts[asked + 1:]


def _answer(sentence: str, new: Written | None, mm: float, held: float, either: bool) -> str | None:
    """What a later part of the message answers to the question asked back: "new", "held" or "strip", "open" where it is not plain which one is meant, None where nothing was
    answered. Only the plain forms settle it. Anything else about a width is asked again, and one width written after that ends it. `either`: the question offers a load on each so much."""
    if new is None:
        return None
    early, late = _replies(sentence, new)
    asked = bool(late) or bool(early) and sentence.rstrip().endswith("?")
    parts = late if asked else early  # a message with no question in it is answered right after it
    votes = [vote for part in parts if (vote := _vote(part, new, mm, held)) and (asked or vote != ("open", False))]
    if not votes or all(vote == ("open", False) for vote in votes):  # the joint's width told again before anything was asked, beside a load on so many mm of it
        told = {vote for part in early if (vote := _vote(part, new, mm, held))} if asked else set()
        return "held" if told == {("held", True)} and either else None
    (last, outright), names = votes[-1], [name for name, _ in votes]
    if last == "open" or not outright and "open" in names:
        return "open"
    if last in ("held", "strip") and "strip" in names and "new" not in names:  # the joint keeps its width, and the load is on each so much of it
        return "strip"
    others = [name for name in names if name not in (last, "open")]
    again = any(name == "open" and _POINTS_ON.search(part) for part in parts[:-1] if (vote := _vote(part, new, mm, held)) for name in vote[:1])  # "not this one. 110 mm."
    return last if names.count(last) > max([others.count(name) for name in others], default=int(again)) else "open"


def _ask(new: str, held: str, either: bool, again: bool = False) -> str:
    write = f' Write "{held}"{"," if either else " or"} "{new}"{f""" or "each {new}" """.rstrip() if either else ""}, and nothing else.' if again else ""
    if either:
        return f"The joint is {held} wide so far. Is {new} its whole width now, or is the load on each {new} of it?{write}"
    return f"Which width holds for the joint: the {held} it has so far, or {new}?{write}"


def another_width(entries: list[dict[str, Any]], sentence: str, table: dict[str, Any], given: bool = False) -> tuple[list[dict[str, Any]], str | None, bool]:
    """The entries of a description, the question to ask back where the message gives the joint another width than it has, and whether whose width a force is on is settled
    here. `table`: the joint before the message, empty for one described anew. `given`: a comparison or a design of the plan takes a width of the message."""
    layout = across_filled(table).get("layout") or {} if table else {}
    held = None if layout.get("width_from") == "spacing" else _held(layout.get("width"), table)  # one bolt's spacing is no width that was told
    if held is None:
        return entries, None, False
    at = {entry["path"]: entry for entry in entries}
    on, own, told, force = at.get("applied.width"), at.get("layout.width"), (at.get("applied.width_is") or {}).get("value"), "applied.force" in at
    held_said, before = f"{layout['width']:.6g} {UNIT_SYSTEMS[table['units']]['length'][1]}", table.get("applied") or {}
    on_m, own_m = _mm(on, table, entries), _mm(own, table, entries)
    new, width, places, rest = None, 0.0, [], [entry for entry in entries if entry not in (on, own) and entry["path"] != "applied.width_is"]
    if own_m is not None and not _alike(own_m, held):
        places = _places(sentence, own, own_m)
        places = _told(sentence, [w for w in places if not _another(sentence, w)] or places)
        if not places or any(whole_width(sentence, w) for w in places) or not (each_width(sentence, places[0]) or _SOME_OF_IT.match(sentence[places[0].stop:])):
            new, width = own, own_m
    elif on_m is not None and not _alike(on_m, held):
        written = _places(sentence, on, on_m)
        places = _told(sentence, [w for w in written if not _another(sentence, w)])
        whole, each = any(whole_width(sentence, w) for w in places), any(each_width(sentence, w) for w in places)
        first = next(iter(places), None)
        discussed = "strip" in before and _alike(_held(before["strip"], table) or 0.0, on_m)
        either = force and _offers_each(sentence, places, on_m, held)
        if whole or not each and (places or not written) and (first and _answer(sentence, first, on_m, held, either) or told == "joint"
                                                              or told != "strip" and not discussed and own is None and not (first and _strips(sentence, first))):
            new, width = on, on_m
    elif on is None and not given:  # a width that no step takes
        for w in written_in(sentence):
            if w.quantity == "length" and not _alike(w.value, held) and (whose := _left_out(sentence, w)):
                either = whose == "either" and force and _offers_each(sentence, [w], w.value, held)
                answer = _answer(sentence, w, w.value, held, either)
                if answer is None and (own is not None or _changes(sentence, w, held)):
                    continue
                if answer in (None, "open"):
                    return entries, _ask(sentence[w.start:w.stop].strip(), held_said, either, bool(_replies(sentence, w)[1])), False
                if answer == "held" and not either:
                    continue  # the joint stays as it is, and so does its load
                new, width, places = {"path": "layout.width", "value": round(w.value, 9), "unit": "mm"}, w.value, [w]  # as the message writes it, and answers
                own = None
                break
    if new is None:
        return entries, None, False
    first = places[0] if places else Written(0, 0, "length", width, float(new["value"]))  # a width the message does not write as it is: its answer is read all the same
    either = force and _offers_each(sentence, places, width, held)
    answer = _answer(sentence, first, width, held, either)
    if answer is None and places and _changes(sentence, first, held):
        if new is own:
            return entries, None, False  # a force beside it is read as ever
        answer = "new"
    if answer in (None, "open"):
        return entries, _ask(_shown(new), held_said, either, bool(_replies(sentence, first)[1])), False
    if new is own and on is not None and not _alike(on_m or 0.0, own_m) and answer != "strip":  # the force is on a width of its own
        return ([entry for entry in entries if entry is not own] if answer == "held" else entries), None, False
    kept = [{**new, "path": "layout.width"}] if answer == "new" else [own] if own is not None and own is not new else []
    if not force:
        return [*rest, *kept, *([{**new, "path": "applied.width"}] if answer == "strip" else [])], None, True
    # the answer settles the joint's width and nothing else: a load on each so much width, or on so many mm of a wider joint, stays on that much
    each = any(each_width(sentence, w) for w in _places(sentence[:_asked_at(sentence, first)], new, width) if not _another(sentence, w))
    if answer == "strip" or answer == "held" and (each or either):
        return [*rest, *kept, {**new, "path": "applied.width"}, {"path": "applied.width_is", "value": "strip", "unit": None}], None, True
    return [*rest, *kept, {"path": "applied.width_is", "value": "joint", "unit": None}], None, True


def _told(sentence: str, places: list[Written]) -> list[Written]:
    """The places of a width in the message itself, without those in the answers sent after it."""
    return [w for w in places if w.start < _asked_at(sentence, places[0])]


def _asked_at(sentence: str, first: Written) -> int:
    """Where the message ends that the question was asked of: its first question after the width, or all of it."""
    mark = sentence.find("?", first.stop)
    return len(sentence) if mark < 0 else mark


__all__ = ["PIECES", "WIDE_PARTS", "another_width", "each_width", "whole_width"]
