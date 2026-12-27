"""What the message calls each value a solver was given (ADR-0248). An AI may take a true number of the message and state it under another's name: 40 mm of overlap as the film's
thickness. The checks here refuse a value whose own words name another kind of value or another part, find two values said of one thing, and write every value used under
the name it was used as, so that what no check catches is in front of the reader. No words at a value is no reason to refuse it: only words against it are."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from .bolted_words import _BOLT, Written, _alike, _as_factors, _clause, _numbers_said, _places
from .worked_values import _UNIT

# ------------------------------------------------------------------------------------------------------------------------ the kind of a value

THICKNESS, LENGTH, WIDTH, DIAMETER, SPACING, EDGE = "a thickness", "a length", "a width", "a diameter", "a spacing", "a distance to an edge"
MODULUS, SHEAR_MODULUS, STRENGTH, STRESS, POISSON = "a modulus", "a shear modulus", "a strength", "a stress", "a Poisson's ratio"
SHEAR, BEARING, TENSION, COMPRESSION = "a strength in shear", "a strength in bearing", "a strength in tension", "a strength in compression"
_STRENGTHS = {STRENGTH, SHEAR, BEARING, TENSION, COMPRESSION}
_WAYS = {SHEAR: r"shear", BEARING: r"bearing", TENSION: r"tensi(?:on|le)", COMPRESSION: r"compressi(?:on|ve)"}

# What a path or a step's input is, and which names its value may go by in the message; one that is not here is held to none.
_KIND = {"thickness": {THICKNESS}, "length": {LENGTH}, "width": {WIDTH}, "diameter": {DIAMETER}, "hole_diameter": {DIAMETER}, "pitch": {SPACING, WIDTH}, "spacing": {SPACING},
         "edge_distance": {EDGE, LENGTH}, "side_distance": {EDGE}, "modulus": {MODULUS}, "shear_modulus": {SHEAR_MODULUS, MODULUS}, "transverse_shear_modulus": {SHEAR_MODULUS, MODULUS},
         "tension_strength": {STRENGTH, TENSION, STRESS}, "compression_strength": {STRENGTH, COMPRESSION, STRESS}, "bearing_strength": {STRENGTH, BEARING, STRESS}, "shear_strength": {STRENGTH, SHEAR, STRESS},
         "step.strength": _STRENGTHS, "step.stress": {STRESS}, "step.width": {WIDTH}, "step.thickness": {THICKNESS}, "step.modulus": {MODULUS}, "step.poisson": {POISSON}}
_SAID = {"length": "the overlap's length", "width": "a width", "pitch": "the spacing across the load", "spacing": "the spacing between the rows"}

_PLATE_NOUN = r"(?:plates?|sheets?|skins?|straps?|laminates?|lugs?|patch(?:es)?|covers?|members?|adherends?|bars?|panels?|fittings?|cheeks?|doublers?|webs?|flanges?|stringers?|ribs?|tubes?)"
_GLUE = r"(?:adhesives?|films?|glues?|bond\s*-?\s*lines?|glue\s*-?\s*lines?|bonds?|bond\s+layers?|paste)"
_ALONG = (  # what one word or symbol says a length is
    (THICKNESS, r"thick(?:ness(?:es)?)?|gauge|(?<![\w^])t(?:_\w{1,4}|\d|[aiosp])?(?=\s*(?:=|:|is\b))"),
    (LENGTH, r"long|lengths?|overlap(?:s|ped|ping)?|(?<![\w^])(?:L|l|ℓ|2c)(?:_\w{1,4}|\d)?(?=\s*(?:=|:|is\b))|along\s+the\s+(?:load|joint|pull)"),
    (WIDTH, r"wide|widths?|breadth|(?<![\w^])[wWb](?=\s*(?:=|:|is\b))"),
    (DIAMETER, r"diam(?:eters?)?|dia|radius|(?<![\w^])[dD](?:_\w{1,4}|\d|[bh])?(?=\s*(?:=|:|is\b))"),
    (SPACING, r"pitch|spac(?:ing|ed)|apart|cent(?:re|er)s|centre\s+to\s+centre"),
    (EDGE, r"(?:edge|end|side)\s+(?:distance|margin)|from\s+(?:the\s+|its\s+|each\s+|an?\s+)?(?:\w+\s+){0,2}(?:edges?|ends?|sides?)"),
)
_LENGTHS = [(kind, re.compile(rf"(?:\b|(?<=\W))(?:{words})(?!\w)")) for kind, words in _ALONG]
_G = re.compile(r"\bshear\s+(?:modul\w+|stiffness)|\bmodul\w+\s+(?:in|of)\s+(?:shear|rigidity)|\brigidity\b|(?<![\w^])G(?:_\w{1,4}|\d{1,2}|[aicxs])?(?=\s*(?:=|:|is\b|of\b))")
_E = re.compile(r"\bmodul(?:us|i)\b|\bYoung\b|(?<![\w^])E(?:_\w{1,4}|\d{1,2}|[aioxsLT])?(?=\s*(?:=|:|is\b|of\b))")
_STRONG = re.compile(r"\b(?:strengths?|allowables?|allowed|yields?|ultimate|good\s+for|F(?:tu|ty|su|bru|bry|cy))\b", re.I)
_STRESSED = re.compile(r"\bstress(?:es|ed)?\b", re.I)
_NU = re.compile(r"\bPoisson|(?<![\w^])(?:nu|ν|υ)(?:_?\w{1,2})?(?=\s*(?:=|:|is\b|of\b))", re.I)
_LISTED_AFTER, _LISTED_BEFORE = re.compile(r"^\s*(?:,|/|and\b|or\b|,\s*and\b)\s*\d"), re.compile(r"\d\s*(?:[A-Za-z%/]{1,5}\s*)?(?:,|/|\band\b|\bor\b|,\s*and\b)\s*$")
_CUT = re.compile(r"[,;:()]|\b(?:is|are|was|were|has|have|on|at|in|with|between|from|to|for|by|and|or|which|that|sits?|stands?|lies?|joins?|joined|bonded|bolted|riveted|carr\w+|takes?|passes|over|under|through)\b", re.I)


def _last(words: str) -> str:
    """The words after the last number of a text, without that number's own unit."""
    rest = re.split(r"(?<![A-Za-z_])\d[\w./]*", words)
    unit = _UNIT.match(rest[-1]) if len(rest) > 1 else None
    return rest[-1][unit.end():] if unit else rest[-1]


def _around(text: str, place: Written) -> tuple[str, str]:
    """The words of a number's clause before and after it, each up to the next number."""
    clause = _clause(text, place)
    return _last(clause.before), re.split(r"(?<![A-Za-z_])\d", clause.after)[0]


def _lengths(words: str) -> set[str]:
    return {kind for kind, pattern in _LENGTHS if pattern.search(words)}


def _length_named(before: str, after: str) -> set[str]:
    """What the words say a length is: the adjective or the noun right after it, or the name right before it; else everything named in its clause."""
    head = _CUT.split(after, 1)[0] if not re.match(r"\s*in\s+diam|\s*from\b|\s*between\b|\s*of\s", after, re.I) else after
    near = " ".join(head.split()[:5])
    if first := min(((m.start(), kind) for kind, pattern in _LENGTHS if (m := pattern.search(near))), default=None):
        return {first[1]}
    if re.match(rf"\s*-?\s*(?:[\w-]+\s+){{0,3}}?{_BOLT}\b", head, re.I):
        return {DIAMETER}
    if re.match(r"\s*-?\s*(?:[\w-]+\s+){0,2}?(?:holes?|cut-?outs?|damage)\b", head, re.I):
        return {DIAMETER, LENGTH, WIDTH}
    if re.match(rf"\s*-?\s*(?:[\w-]+\s+){{0,3}}?{_GLUE}\b", head, re.I) and not re.search(rf"\b{_PLATE_NOUN}\b", head, re.I):
        return {THICKNESS, LENGTH} if re.search(r"\bbonds?\b(?!\s*-?\s*line)", head, re.I) else {THICKNESS}
    if re.match(rf"\s*-?\s*(?:[\w-]+\s+){{0,3}}?{_PLATE_NOUN}\b", head, re.I):
        return {THICKNESS, WIDTH}
    if re.search(rf"\b{_PLATE_NOUN}\s+of\s*$", before, re.I):  # "two outer plates of 3 mm each"
        return {THICKNESS, WIDTH}
    last = max(((m.start(), kind) for kind, pattern in _LENGTHS for m in pattern.finditer(before)), default=None)
    if last and re.fullmatch(r"(?:\w+)?\s*(?:(?:of|is|are|=|:|at|about|only|just|to|be|a|the|equal)\s*)*", re.sub(r"^\S+", "", before[last[0]:])):
        return {last[1]}
    return _lengths(before) | _lengths(after)


def _stress_named(before: str, after: str) -> set[str]:
    words = f"{before} | {after}"
    if _G.search(words):
        return {SHEAR_MODULUS}
    if _E.search(words):
        return {MODULUS}
    ways = {kind for kind, way in _WAYS.items() if re.search(rf"\b{way}\b", words, re.I)}
    if ways == {SHEAR} and not _STRONG.search(words) and not _STRESSED.search(words):
        return {SHEAR, SHEAR_MODULUS}  # "1000 MPa in shear"
    if ways:
        return ways if not _STRESSED.search(words) or _STRONG.search(words) else ways | {STRESS}
    return {STRENGTH} if _STRONG.search(words) else {STRESS} if _STRESSED.search(words) else set()


def named(text: str, place: Written) -> set[str]:
    """The kinds of value the words at a number say it is; empty where they say none, or where they are those of a list of several values."""
    before, after = _around(text, place)
    if place.quantity == "length":
        found = _length_named(before, after)
    elif place.quantity == "stress":
        found = _stress_named(before, after)
    else:
        return {POISSON} if not place.quantity and _NU.search(before) else set()
    listed = _LISTED_AFTER.match(text[place.stop:]) or _LISTED_BEFORE.search(text[max(0, place.start - 20):place.start])
    return set() if listed and not _lengths(" ".join(after.split()[:1])) else found


# ------------------------------------------------------------------------------------------------------------------------ whose value it is

_METAL = r"(?:alumini?um|stainless|steel|titanium|brass|bronze|copper|nickel|magnesium|carbon|glass|composite|metal|aramid|boron)"
_WHERE = r"(?:upper|lower|top|bottom|left|right|inner|middle|cent(?:re|er)|central|main|outer|outside|side|other|thicker|thinner|parent|repaired)"
_PART = re.compile(rf"\b(?:{_METAL}|{_WHERE}|{_PLATE_NOUN})\b(?!\s*[-–]\s*filled)", re.I)
_BOND = re.compile(rf"\b{_GLUE}\b", re.I)
_DETERMINER = re.compile(r"\b(?:a|an|the|each|every|both|its|their|one|two|either|this|that)\b", re.I)
_SAME = {**dict.fromkeys(("inner", "middle", "centre", "center", "central", "main"), "inner"), **dict.fromkeys(("outer", "outside", "side", "cover"), "outer"), "aluminum": "aluminium"}


def _owner(text: str, place: Written) -> str:
    """The words that say whose value a number is: from the last "a" or "the" before it, else those right after it, else those before."""
    start = max((m.end() for m in re.finditer(r"[;?!\n]|\.(?!\d)", text[:place.start])), default=0)
    stop = re.search(r"[;?!\n]|\.(?!\d)", text[place.stop:])
    before = _last(text[start:place.start])
    after = re.split(r"(?<![A-Za-z_])\d", text[place.stop:place.stop + stop.start() if stop else len(text)])[0]
    speaks = lambda words: bool(_PART.search(words) or _BOND.search(words))  # noqa: E731
    phrases = [before[m.end():] for m in _DETERMINER.finditer(before)]
    if phrases and speaks(phrases[-1]):
        return phrases[-1]
    head = _CUT.split(re.sub(r"^\s*(?:of|in)\s", " ", after), 1)[0]
    if speaks(head):
        return head
    return next((one for one in reversed(phrases) if speaks(one)), before if speaks(before) else "")


def _subject(text: str, place: Written) -> str:
    """The one part a sentence is of, for a number with no part beside it: "The upper plate is 5 mm thick and has a bearing strength of 600 MPa"."""
    ahead = text[max((m.end() for m in re.finditer(r"[;?!\n]|\.(?!\d)", text[:place.start])), default=0):place.start]
    subject = re.split(r"(?<![A-Za-z_])\d", ahead)[0]
    return subject if _parts(subject) == _parts(ahead) and not _BOND.search(ahead) else ""


def _parts(words: str) -> frozenset[str]:
    out = set()
    for m in _PART.finditer(words):
        word = m[0].lower()
        word = word[:-2] if word.endswith("ches") else word[:-1] if word.endswith("s") and not word.endswith("ss") else word
        out.add(_SAME.get(word, word))
    return frozenset(out)


def _side(path: str) -> str | None:
    """Which of the two parts a path is of."""
    return next((side for side, words in (("in", ("load_in", "inner")), ("out", ("load_out", "outer"))) if any(word in path for word in words)), None)


def _key(path: str) -> str:
    """What of a part or of the joint a path states, whatever the part."""
    if path.startswith("step."):
        return path
    key = re.sub(r"^load_(?:in|out)_", "", path.rpartition(".")[2])
    return {"half_thickness": "thickness", "half_length": "length", "ply_thickness": ""}.get(key, key)


def _said(entry: dict[str, Any]) -> str:
    value = entry["value"]
    return f"{value:g}{f' {entry["unit"]}' if entry.get('unit') else ''}" if isinstance(value, (int, float)) else str(value)


def _written(entry: dict[str, Any], numbers: list[Written]) -> list[Written]:
    found = _places(entry, numbers)
    return [place for place in found if place.quantity] or found


def misnamed(kept: list[dict[str, Any]], text: str, strong: bool = False) -> list[str]:
    """Why a value is not what it was stated as, by the message's own words at it: another kind of value, the adhesive's and not a part's, or the other part's.
    `strong`: a stress may be a strength here, as in a step that only turns one into a load."""
    numbers, reasons = _numbers_said(text), []
    given = {str(entry["path"]): entry["value"] for entry in kept}
    middle = {"load_in": "in", "load_out": "out"}.get(str(given.get("middle"))) or ("in" if given.get("shear") == "double" else None)
    owners: dict[str, dict[str, tuple[Any, frozenset[str], str]]] = {"in": {}, "out": {}}
    for entry in kept:
        path = str(entry["path"])
        places = _written(entry, numbers)
        takes = _KIND.get(_key(path), set()) | (_STRENGTHS if strong and path == "step.stress" else set())
        names = [named(text, place) for place in places]
        if takes and names and all(one and not one & takes for one in names):
            what = _SAID.get(_key(path)) or sorted(takes, key=lambda one: (one in (STRENGTH, STRESS, MODULUS) and len(takes) > 1, one))[0]
            reasons.append(f"{path}: the message writes {_said(entry)} as {' and '.join(sorted(names[0]))}, not as {what}")
            continue
        whose = [_owner(text, place) for place in places]
        if path == "bolt.diameter" and whose and all(_parts(one) and not re.search(_BOLT, one, re.I) for one in whose) and not any(names) and (its := _diameters(text, numbers)):
            reasons.append(f"{path}: the message writes {_said(entry)} of “{whose[0].strip()}”, and {its} as the diameter")
            continue
        side = _side(path)
        if path.startswith("adhesives.") and takes and whose and all(_parts(one) and not _BOND.search(one) for one in whose):
            reasons.append(f"{path}: the message writes {_said(entry)} of “{whose[0].strip()}”, not of the adhesive")
        elif side and _key(path) in ("thickness", "modulus", "tension_strength", "shear_strength", "bearing_strength", "compression_strength", "shear_modulus"):
            if whose and all(_BOND.search(one) and not _parts(one) for one in whose):
                reasons.append(f"{path}: the message writes {_said(entry)} of “{whose[0].strip()}”, not of one of the parts")
                continue
            words = {_parts(one or _subject(text, place)) for one, place in zip(whose, places)}
            if len(words) == 1 and (own := words.pop()):
                owners[side][path.replace("load_in", "").replace("load_out", "").replace("inner", "").replace("outer", "")] = (entry["value"], own, f"{path}: {_said(entry)}")
                if middle and ("outer" in own) != ("inner" in own) and ("inner" in own) != (side == middle):
                    reasons.append(f"{path}: the message writes {_said(entry)} of the {'middle' if 'inner' in own else 'outer'} part")
    return reasons or _changed_about(owners)


def _diameters(text: str, numbers: list[Written]) -> str:
    """The lengths the message calls a diameter, where none of them is a hole's."""
    found = [text[one.start:one.stop].strip() for one in numbers if one.quantity == "length" and named(text, one) == {DIAMETER} and not re.search(r"\bholes?\b", " ".join(_around(text, one)), re.I)]
    return " and ".join(dict.fromkeys(found))


def _changed_about(owners: dict[str, dict[str, tuple[Any, frozenset[str], str]]]) -> list[str]:
    """Two parts' values of one kind stated each for the other: the words that then name both parts are more than with the two put back."""
    def both(sides: dict[str, dict[str, frozenset[str]]]) -> int:
        one, two = (set().union(*side.values()) if side else set() for side in (sides["in"], sides["out"]))
        return len(one & two)

    now = {side: {key: own for key, (_, own, _) in held.items()} for side, held in owners.items()}
    out = []
    for key in now["in"].keys() & now["out"].keys():
        put_back = {"in": {**now["in"], key: now["out"][key]}, "out": {**now["out"], key: now["in"][key]}}
        if owners["in"][key][0] != owners["out"][key][0] and both(put_back) < both(now):
            out.append(f"{owners['in'][key][2]} and {owners['out'][key][2]} are of the other part each, by the message's words: state each part's values under that part")
    return out


# ------------------------------------------------------------------------------------------------------------------------ what is left, and what is said twice

_COUNTS = {"rows.1.bolts", "rows.all.bolts", "step.count"}
_THINGS = re.compile(rf"^\s*(?:[\w-]+\s+){{0,2}}?{_BOLT}\b", re.I)
_OF_PARTS = re.compile(rf"^\s+(?!(?:on|for|over|against|in|at)\b)(?:[\w-]+\s+){{0,3}}?(?:{_PLATE_NOUN}|{_BOLT}|rows?|sides?|faces?|parts?|shear|laps?)\b", re.I)
_FACTOR_BEFORE = re.compile(r"(?:\b(?:factor|FOS|FS|SF)\b|\bsafety\b)(?:\s+(?:of\s+safety|on\s+(?:the\s+)?(?:load|strength|yield|ultimate)))?\s*(?:(?:of|is|=|:|at|least|to|be|about)\s*)*$", re.I)
_FACTOR_AFTER = re.compile(r"^\s+(?:as\s+(?:the|a)\s+)?(?:factor\b|safety\s+factor|(?:on|against)\s+(?:yield|ultimate|failure|the\s+load|strength))", re.I)
_NO_ENTRY = re.compile(r"\bpeel|\bcleavage|\bfatigue|\bpreload|\btorque|\bfracture|\bendurance", re.I)


def _load_said(text: str, place: Written) -> bool:
    return place.quantity in ("force", "line")


def factor_said(text: str, place: Written) -> bool:
    """Whether the words right at a number say it is a factor of safety."""
    return place.quantity in ("", "share") and bool(_FACTOR_BEFORE.search(text[:place.start]) or _FACTOR_AFTER.match(text[place.stop:]))


def factor_by_place(text: str, factor: float, left: list[tuple[Written, str]], uncounted: list[tuple[Written, str]]) -> list[tuple[Written, str]]:
    """What is left of a message once its factor of safety is counted where the message says it, and not at the first number of its size: "double" of a double lap and "twice" of a gust
    are no factor stated. One place is counted, the first; a second factor of the same size stays left. `left`: as found by size; `uncounted`: the same with no factor counted."""
    its = [place for place, _ in uncounted if factor_said(text, place) and any(_alike(one, factor) for one in _as_factors(place, text))]
    if not its or all(place.start != its[0].start for place, _ in left):
        return left
    known = {its[0].start, *(place.start for place, _ in left)}
    return sorted([*(one for one in left if one[0].start != its[0].start), *(one for one in uncounted if one[0].bare and one[0].start not in known)], key=lambda one: one[0].start)


def counted_only(value: float, text: str) -> bool:
    """Whether a number only counts parts or bolts wherever the message writes it: the "two" of two side plates is no factor of safety."""
    places = [place for place in _numbers_said(text) if _alike(place.bare, value)]
    return bool(places) and all(not place.quantity and _OF_PARTS.match(text[place.stop:]) and not factor_said(text, place) for place in places)


def _same_thing(text: str, entry: dict[str, Any], place: Written, left: Written) -> bool:
    """Whether a value left over is said of what a value used is said of."""
    if entry["path"] in _COUNTS:
        return not left.quantity and bool(_THINGS.match(text[left.stop:]) and _THINGS.match(text[place.stop:]))
    if place.quantity != left.quantity:
        return False
    if place.quantity in ("force", "line"):
        return True
    one, other = named(text, place), named(text, left)
    return bool(one) and one == other and _parts(_owner(text, place)) == _parts(_owner(text, left)) and bool(_BOND.search(_owner(text, place))) == bool(_BOND.search(_owner(text, left)))


def stated_twice(kept: Iterable[dict[str, Any]], left: list[Written], text: str) -> tuple[str, Written] | None:
    """Two values of the message for one thing, of which one was used: what the engineer is asked, and the one left."""
    numbers = _numbers_said(text)
    factors = [place for place in numbers if factor_said(text, place)]
    for entry in kept:
        if entry["path"] in ("safety.factor", "step.factor"):
            counted = [place for place in factors if _alike(place.bare, float(entry["value"]))]
            if counted and (other := next((one for one in left if any(one.start == place.start for place in factors) and not _alike(one.bare, counted[0].bare)), None)):
                return f"whether the factor of safety is {counted[0].bare:g} or {other.bare:g}", other
            continue
        for place in _written(entry, numbers):
            for other in left:
                if other.start == place.start or _alike(other.value, place.value) or not _same_thing(text, entry, place, other):
                    continue
                return f"whether {name_of(str(entry['path']), {})} is {text[place.start:place.stop].strip()} or {text[other.start:other.stop].strip()}", other
    return None


def owed(left: list[Written], used: list[Written], text: str, across: bool = False) -> list[Written]:
    """The values nothing used that a solver takes and an answer may read too strong without: a load, a strength, a thickness, a width, a diameter, a modulus; and, where the solver took
    a width by itself (`across`), a distance to an edge, which may settle it."""
    out = []
    for place in left:
        if any(one.quantity == place.quantity and _alike(one.value, place.value) for one in used):
            continue
        kinds = named(text, place)
        if not _NO_ENTRY.search(_clause(text, place).text) and (_load_said(text, place) or kinds & (_STRENGTHS | {THICKNESS, WIDTH, DIAMETER, MODULUS, SHEAR_MODULUS} | ({EDGE} if across else set()))):
            out.append(place)
    return out


# ------------------------------------------------------------------------------------------------------------------------ the values used, each under its name

_NAMES = {"thickness": "thickness", "half_thickness": "half thickness", "modulus": "modulus", "shear_modulus": "shear modulus", "shear_strength": "shear strength", "bearing_strength": "bearing strength",
          "tension_strength": "strength in tension", "compression_strength": "strength in compression", "length": "length", "half_length": "half length", "width": "width", "diameter": "diameter",
          "hole_diameter": "hole diameter", "edge_distance": "distance to the end", "side_distance": "distance to the side", "pitch": "spacing across the load", "spacing": "spacing to the next row",
          "bolts": "bolts side by side", "bolt_load": "load on each bolt", "force": "load", "load": "load for each unit of width", "shear": "shear load for each unit of width", "factor": "factor of safety",
          "concentration": "stress concentration", "needed": "what has to be carried", "each": "what each one carries", "of": "value", "over": "value it is set against", "count": "number of them",
          "total": "whole load", "per_width": "load for each unit of width", "poisson": "Poisson's ratio", "strength": "strength", "stress": "stress", "reserve_factor": "reserve factor"}
_UNSAID = {"units", "steps.count", "adhesives.count", "middle", "shear", "applied.width_is", "applied.on", "kind", "stiffness.method", "stiffness.constants", "stiffness.held", "concentration.method", "bolt.holes", "doubler", *(f"members.{side}.material" for side in ("inner", "outer", "all"))}  # said in the parts' own names, or by direct_choices.py


def _part_of(path: str, given: dict[str, Any]) -> str:
    head, _, rest = path.partition(".")
    side = _side(path)
    if side and not head.startswith("rows"):
        middle = {"load_in": "in", "load_out": "out"}.get(str(given.get("middle"))) or ("in" if given.get("shear") == "double" else None)
        thing = "plate" if head == "members" else "part"
        where = (f"the middle {thing}" if side == middle else f"each outer {thing}") if middle else f"the {thing} the load {'comes in' if side == 'in' else 'leaves'} through"
        return where + (f", step {rest.split('.')[0]}" if head == "steps" and given.get("steps.count", 1) != 1 else "")
    number = rest.split(".")[0]
    return {"steps": "the overlap" if given.get("steps.count", 1) == 1 else f"step {number}", "adhesives": "the adhesive" if given.get("adhesives.count", 1) == 1 else f"adhesive {number}",
            "bolt": "the bolts", "members": "both plates", "rows": "the rows" if rest == "count" else "every row" if number == "all" else f"row {number}"}.get(head, "the joint")


def name_of(path: str, given: dict[str, Any]) -> str:
    """A value's name in an engineer's words: "the overlap's length"."""
    key = re.sub(r"^load_(?:in|out)_", "", path.rpartition(".")[2])
    what = _NAMES.get(key, key.replace("_", " "))
    if path in _COUNTS:
        return "the number of bolts"
    if path.startswith(("applied.", "step.", "safety.")):
        return f"the {what}"
    return f"the {what} of {_part_of(path, given)}"


def worked_with(kept: list[dict[str, Any]]) -> list[str]:
    """Every value a call used under the name it was used as, a line for each part."""
    given = {str(entry["path"]): entry["value"] for entry in kept}
    lines: dict[str, list[str]] = {}
    if given.get("shear") in ("single", "double"):
        lines["the joint"] = [f"bolts in {given['shear']} shear"]
    for entry in kept:
        path, key = str(entry["path"]), re.sub(r"^load_(?:in|out)_", "", str(entry["path"]).rpartition(".")[2])
        if path in _UNSAID or entry["value"] in (None, ""):
            continue
        name = "rows of bolts" if path == "rows.count" else _NAMES.get(key, key.replace("_", " "))
        line, value = lines.setdefault("the joint" if path == "rows.count" else _part_of(path, given), []), f"{name} {_said(entry)}{f' (worked out as {entry["worked"]})' if entry.get('worked') else ''}"
        if value not in line:
            line.append(value)
    return [f"{part[0].upper()}{part[1:]}: {', '.join(values)}" for part, values in lines.items()]


__all__ = ["counted_only", "factor_by_place", "misnamed", "name_of", "named", "owed", "stated_twice", "worked_with"]
