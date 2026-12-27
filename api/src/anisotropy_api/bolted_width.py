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
_A_PIECE = re.compile(rf"\b{PIECES}\b", re.I)
_ALL_BEFORE = re.compile(rf"\b{_ALL}\s+(?:(?:{WIDE_PARTS}(?:['’]s)?|width)\s+)?(?:(?:of|is|=|:)\s*)?$", re.I)
_ALL_AFTER = re.compile(rf"^\s*(?:$|[.,;:?!)]|-?\s*wide\b|(?:of|in|across)\s+(?:(?:the|its)\s+)?(?:width|it|{WIDE_PARTS})\b|across\b|(?:and|with|now|is|as)\b|{WIDE_PARTS}\b)", re.I)
_WIDTH_BEFORE = re.compile(rf"\b(?:its|{WIDE_PARTS}(?:['’]s)?)\s+(?:{_ALL}\s+)?width\s*(?:(?:of|is|=|:)\s*)?$|\bwidth\s+of\s+(?:the\s+)?{WIDE_PARTS}\s+(?:is|=|:)\s*$", re.I)
_ITS_OWN = re.compile(rf"\b{WIDE_PARTS}['’]s?\s+$", re.I)
_IT_IS = re.compile(r"\bit(?:['’]s|\s+is)\s+(?:\w+\s+)?$", re.I)
_PARTS_BEFORE = re.compile(rf"\b{WIDE_PARTS}\s+(?:(?!each\b|every\b|per\b|on\b|over\b)\w+\s+){{0,3}}$", re.I)
_WIDE_AFTER = re.compile(r"^\s*-?\s*wide\b|^\s+(?:in|of|across\s+the)\s+width\b|^\s+across\b", re.I)
_PART_AFTER = re.compile(rf"^\s*-?\s*(?:wide\s+(?:(?!of\b|{PIECES}\b)\w+\s+){{0,2}}?)?{WIDE_PARTS}\b|^\s*(?:that\s+)?the\s+{WIDE_PARTS}\s+(?:is|are)\s+wide\b", re.I)
_LAID = re.compile(rf"\b(?:over|on|across|through)\s+(?:an?\s+|(?:the|this)\s+(?:{WIDE_PARTS}['’]s?\s+)?|its\s+)?$", re.I)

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
_WHOLE_ONE = re.compile(rf"(?:(?:it|that|this|the\s+load)(?:['’]s|\s+is)?\s+)?(?:(?:on|for|over|across)\s+)?(?:the\s+|its\s+)?{_ALL}(?:\s+{WIDE_PARTS})?(?:['’]s)?(?:\s+width|\s+of\s+it)?(?:\s+now)?", re.I)
_EACH_ONE = re.compile(r"(?:(?:it|that|this|the\s+load)(?:['’]s|\s+is)?\s+)?(?:(?:on|per|for|over)\s+)?(?:each|every|per)(?:\s+(?:strip|one|bay))?(?:\s+of\s+(?:it|its\s+width|the\s+width))?", re.I)

# what an answer says of a width beside it. A word that may turn a width round and is not plainly said of one leaves the answer open: it is asked again
_BREAK = re.compile(r"[,;:]|\b(?:and|but|so)\b", re.I)
_REFUSED = r"typos?|mis\w+|wrong\w*|incorrect\w*|errors?|slips?|invalid|outdated|ignor\w+|disregard\w*|forget|forgot\w*|drop\w*|discard\w*|scrap\w*|delet\w+|remov\w+|skip\w*|omit\w*|cancel\w*|strike|struck|never|neither|nor|except|unless|without"
_TURNS = r"\bnot\b|\bcannot\b|n['’]t\b|\bno\s+longer\b"
_NOT_IT = re.compile(r"(?:\bnot|\bisn['’]t|\binstead\s+of|\brather\s+than|\bno\s+longer)\s+(?:(?:the|at|to|on)\s+)?$", re.I)
_WAS_IT = re.compile(r"\b(?:from|was|were)\s+(?:(?:the|at|to)\s+)?$", re.I)
_PUT_ASIDE = re.compile(r"\b(?:ignore|disregard|forget|drop|discard|scrap|delete|remove|skip|omit|cancel|strike|never\s+mind|(?:do\s+not|don['’]t)\s+(?:use|take))\s+(?:about\s+)?(?:(?:the|that|my|this)\s+)?(?:(?:width|value)\s+(?:of\s+)?)?$", re.I)
_WRONG_ONE = re.compile(r"\b(?:typo|mistake|error|slip|wrong\s+(?:one|width|value))\s+(?:is|was)\s+(?:the\s+)?$", re.I)
_IS_WRONG = re.compile(r"^\s*(?:(?:wide|one|width|value|figure|joint)\s+)*(?:(?:is|was|were)\s+)?(?:(?:just|only|simply)\s+)?(?:an?\s+|my\s+|the\s+)?(?:typo|mistake|mistaken|mistyped|misread|misprint|wrong|incorrect|error|slip|invalid|outdated)\b", re.I)
_IS_NOT_IT = re.compile(r"^\s*(?:(?:wide|one|width|value|figure)\s+)*(?:(?:is|was)\s+not|(?:is|was)n['’]t|no\s+longer|does\s+not|doesn['’]t)\s+(?:right|correct|true|it|valid|hold\w*|appl\w+|the\s+(?:width|one))\b", re.I)
_TO_IGNORE = re.compile(r"^\s*(?:(?:wide|one|width|value|figure)\s+)*(?:(?:is|was|can|should|must)\s+(?:to\s+)?(?:be\s+)?)(?:ignored|dropped|disregarded|discarded|deleted|removed)\b", re.I)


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
    return [w for w in written if _alike(w.value, mm) if w.quantity] or [w for w in written if not w.quantity and _alike(w.bare, float(entry["value"]))]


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


def _said_of(said: str, widths: list[tuple[Written, str]], at: int) -> str:
    """What an answer says of one of the widths it names: "yes", "no", "was" (what it had been, which settles nothing alone) or "open"."""
    place = widths[at][0]
    begin = max([m.end() for m in _BREAK.finditer(said, 0, place.start)] + [w.stop for w, _ in widths[:at]], default=0)
    end = min([m.start() for m in _BREAK.finditer(said, place.stop)] + [w.start for w, _ in widths[at + 1:]], default=len(said))
    before, after = said[begin:place.start], said[place.stop:end]
    if at + 1 < len(widths) and end == widths[at + 1][0].start:  # "80 mm not 110 mm": the word belongs to the next one
        after = _WRONG_ONE.sub("", _PUT_ASIDE.sub("", _WAS_IT.sub("", _NOT_IT.sub("", after))))
    turned = len(re.findall(rf"{_TURNS}|\b(?:{_REFUSED})\b", f"{before} | {after}", re.I))
    away = [bool(p.search(before)) for p in (_NOT_IT, _PUT_ASIDE, _WRONG_ONE)] + [bool(p.match(after)) for p in (_IS_WRONG, _IS_NOT_IT, _TO_IGNORE)]
    if any(away):
        most = 2 if _PUT_ASIDE.search(before) and re.search(_TURNS, before, re.I) else 1
        return "no" if sum(away) == 1 and turned <= most else "open"  # "the 80 mm is not a typo"
    if turned:
        return "open"
    return "was" if _WAS_IT.search(before) else "yes"


def _vote(part: str, new: Written, mm: float, held: float) -> tuple[str, bool] | None:
    """The width one sentence of an answer names: "new", "held", "strip" or "open", and whether it is named outright and not only by turning the other down. None: it says nothing of it."""
    said = re.sub(r"^(?:yes|no|sorry|ok(?:ay)?|right|correct)\s*[,:]?\s+", "", part.rstrip(".!;").strip(), flags=re.I)
    widths: list[tuple[Written, str]] = []
    for w in written_in(said):
        if w.quantity not in ("length", "") or _another(said, w):
            continue
        name = next((name for name, width in (("new", mm), ("held", held)) if (_alike(w.value, width) if w.quantity else _alike(w.bare, width * new.bare / mm))), None)
        if name or w.quantity or len(said.split()) <= 3:
            widths.append((w, name or "open"))
    doubt = re.search(rf"\b(?:{_REFUSED}|both)\b", said, re.I)
    if not widths:
        name = next((name for name, pattern in (("new", _NEW_ONE), ("held", _OLD_ONE), ("new", _WHOLE_ONE), ("strip", _EACH_ONE)) if pattern.fullmatch(said)), None)
        return (name, True) if name else ("open", False) if doubt else None
    told = [(name, _said_of(said, widths, n)) for n, (_, name) in enumerate(widths)]
    if any("open" in one for one in told) or doubt and all(how in ("yes", "was") for _, how in told):
        return "open", False
    yes, no, was = ({name for name, how in told if how == which} for which in ("yes", "no", "was"))
    if "new" in yes and any(name == "new" and how == "yes" and each_width(said, w) for (w, name), (_, how) in zip(widths, told)):
        return "strip", True  # "110 mm wide, with the load on each 80 mm"
    if len(yes) > 1 or yes & (no | was) or not yes and len(no) != 1:
        return "open", False
    return (yes.pop(), True) if yes else ("new" if "held" in no else "held", False)


def _answer(sentence: str, new: Written | None, mm: float, held: float, whole: bool) -> str | None:
    """What a later part of the message answers to the question asked back, which the page sends after the message it was asked of: "new", "held" or "strip", "open" where its
    sentences name different widths and it is not plain which one is meant, None where nothing was answered. Each answer is sent after the ones before it, so that naming one
    width again settles it. `whole`: the width is said to be the joint's."""
    if new is None:
        return None
    cuts = [m.end() for m in _ENDS.finditer(sentence)]
    parts = [sentence[start:stop].strip() for start, stop in zip(cuts, [*cuts[1:], len(sentence)]) if start >= new.stop]  # before that it is first told: nothing was asked of it yet
    asked = [n for n, part in enumerate(parts) if part.endswith("?")]
    after = asked[0] + 1 if asked else 0
    votes = [vote for part in parts[after:] if not part.endswith("?") and (vote := _vote(part, new, mm, held))]
    if not votes:  # said before anything was asked: the joint's width again, beside a load on so many mm of it
        early = {vote for part in parts[:after] if not part.endswith("?") and (vote := _vote(part, new, mm, held))}
        return "held" if early == {("held", True)} and not whole else None
    last, outright = votes[-1]
    names = [name for name, _ in votes]
    if last in ("held", "strip") and "strip" in names and {"held", "strip"} >= set(names) - {"open"}:  # the joint keeps its width, and the load is on each so much of it
        return "strip"
    others = [name for name in names if name != last and (name != "open" or not outright)]
    return last if last != "open" and all(names.count(last) > others.count(name) for name in others) else "open"


def _ask(new: str, held: str, either: bool) -> str:
    if either:
        return f"The joint is {held} wide so far. Is {new} its whole width now, or is the load on each {new} of it?"
    return f"Which width holds for the joint: the {held} it has so far, or {new}?"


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
        places = [w for w in places if not _another(sentence, w)] or places
        if not places or any(whole_width(sentence, w) for w in places) or not (each_width(sentence, places[0]) or _SOME_OF_IT.match(sentence[places[0].stop:])):
            new, width = own, own_m
    elif on_m is not None and not _alike(on_m, held):
        written = _places(sentence, on, on_m)
        places = [w for w in written if not _another(sentence, w)]
        whole, each = any(whole_width(sentence, w) for w in places), any(each_width(sentence, w) for w in places)
        first = next(iter(places), None)
        discussed = "strip" in before and _alike(_held(before["strip"], table) or 0.0, on_m)
        if whole or not each and (places or not written) and (first and _answer(sentence, first, on_m, held, whole) or told == "joint"
                                                              or told != "strip" and not discussed and own is None and not (first and _strips(sentence, first))):
            new, width = on, on_m
    elif on is None and not given:  # a width that no step takes
        for w in written_in(sentence):
            if w.quantity == "length" and not _alike(w.value, held) and (whose := _left_out(sentence, w)):
                answer = _answer(sentence, w, w.value, held, whose == "joint")
                if answer is None and (own is not None or _changes(sentence, w, held)):
                    continue
                if answer in (None, "open"):
                    return entries, _ask(sentence[w.start:w.stop].strip(), held_said, whose == "either" and w.value < held), False
                if answer == "held" and (whose == "joint" or not force):
                    continue  # the joint stays as it is, and so does its load
                new, width, places = {"path": "layout.width", "value": round(w.value, 9), "unit": "mm"}, w.value, [w]  # as the message writes it, and answers
                own = None
                break
    if new is None:
        return entries, None, False
    first, whole = next(iter(places), None), any(whole_width(sentence, w) for w in places)
    answer = _answer(sentence, first, width, held, whole)
    if answer is None and first is not None and _changes(sentence, first, held):
        if new is own:
            return entries, None, False  # a force beside it is read as ever
        answer = "new"
    if answer in (None, "open"):
        return entries, _ask(_shown(new), held_said, not whole and force and width < held), False
    if new is own and on is not None and not _alike(on_m or 0.0, own_m) and answer != "strip":  # the force is on a width of its own
        return ([entry for entry in entries if entry is not own] if answer == "held" else entries), None, False
    kept = [{**new, "path": "layout.width"}] if answer == "new" else [own] if own is not None and own is not new else []
    if not force:
        return [*rest, *kept, *([{**new, "path": "applied.width"}] if answer == "strip" else [])], None, True
    # the answer settles the joint's width and nothing else: a load on each so much width, or on so many mm of a wider joint, stays on that much
    each = any(each_width(sentence, w) for w in _places(sentence[:_asked_at(sentence, first)], new, width) if not _another(sentence, w))
    some = not whole and width < held and (new is on or first is not None and bool(_LAID.search(sentence[:first.start]) or _A_PIECE.search(_clause(sentence, first)[0])))
    if answer == "strip" or answer == "held" and (each or some):
        return [*rest, *kept, {**new, "path": "applied.width"}, {"path": "applied.width_is", "value": "strip", "unit": None}], None, True
    return [*rest, *kept, {"path": "applied.width_is", "value": "joint", "unit": None}], None, True


def _asked_at(sentence: str, first: Written | None) -> int:
    """Where the message ends that the question was asked of: its first question after the width, or all of it."""
    mark = sentence.find("?", first.stop) if first is not None else -1
    return len(sentence) if mark < 0 else mark


__all__ = ["PIECES", "WIDE_PARTS", "another_width", "each_width", "whole_width"]
