"""What the words beside a number say it is, for a bolted joint (ADR-0236 amendment 7). The plan's other checks ask that every value a step
states is one the sentence writes, with its unit. They never ask which part it belongs to, nor whether a value the sentence writes was used at all.
This module does both, from the sentence alone, by code:

- `misread`: the values a description states under a path the sentence's own words speak against: a load said of each bolt stated as the joint's, a
  hole's diameter as the bolt's, a clear distance as a spacing, a strength said to be in bearing as the one in tension, "3 rows of 2" turned round. Each comes
  back as a reason for the model's one more try. It judges only where every place the sentence writes the number says the same, so
  a number written twice, or beside no telling word, is left alone.
- `not_worked`: a load these answers do not work (a push, a load to the side of the bolts), asked back about in the server's own words.
- `left_over`: every number of the sentence, in figures or in words, that no value of the plan uses up by its place, and a factor of safety named without
  one. The page lists each under the answer (`said_left`), and no answer beside one says that a load is carried. No list of names decides it: what a number that is
  left may mean is not asked.

It adds no value to a plan and changes none."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from .numbers_read import metric_threads
from .planner_kinds import rows_listed

_LENGTH = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "inch": 25.4, "inches": 25.4, "mil": .0254, "mils": .0254}
_FORCE = {"n": 1.0, "kn": 1e3, "mn": 1e6, "lb": 4.4482216152605, "lbs": 4.4482216152605, "lbf": 4.4482216152605, "kip": 4448.2216152605, "kips": 4448.2216152605}
_STRESS = {"kpa": 1e-3, "mpa": 1.0, "gpa": 1e3, "psi": .006894757293168, "ksi": 6.894757293168, "msi": 6894.757293168}
_AREA = re.compile(r"([a-z]+)/(?:(mm|cm|m|in|inch)(?:\^?2|²)|sq(?:uare)?(mm|cm|m|in|inch|millimet|centimet|met)(?:es|(?:re|er)s?)?)$")
_UNIT = re.compile(r"\s?-?\s?((?:[kM]?N|lbf?s?|kips?)\.?\s?(?:/|\s?per\s)\s?(?:sq(?:uare)?\.?\s?(?:mm|cm|m|in(?:ch(?:es)?)?|(?:milli|centi)?met(?:re|er)s?)|(?:mm|cm|m|in(?:ch)?)(?:\s?\^\s?2|2|\s?²)?)|[kMG]Pa|[kM]si|psi|k?N|MN|lbf?s?|kips?|mm|cm|m|in(?:ch(?:es)?)?|mils?"
                   r"|[x×]\s?d|d|(?:bolt\s|fastener\s|hole\s)?diameters?|%|°\s?[CF]|deg(?:rees)?\s[CF]|kg|tonnes?)(?![A-Za-z0-9²^*·]|/\s?[A-Za-z])", re.I)
_NUMBER = re.compile(r"(?<![\w.,/^#])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:e([-+]?\d+)|\s?[x×]\s?10\^([-+]?\d+))?(?![\d]|[.,/]\d)")
_CLAUSE = re.compile(r"[;:()\n]|,(?!\d{3})|\.(?!\d)|\?|!|\s(?:and|but|while|whereas)\s", re.I)
_NEAR = 5e-4

_BOLT = r"(?:bolts?|fasteners?|rivets?|pins?|screws?)"
_BOLT_NAMED = re.compile(rf"\b{_BOLT}\b(?!['’]?s?\s+holes?\b)", re.I)
_PLATE_NAMED = re.compile(r"\b(?:plates?|sheets?|skins?|straps?|laminates?|lugs?|patch(?:es)?|covers?|members?|adherends?|bars?|panels?|fittings?|cheeks?|doublers?|webs?|flanges?)\b", re.I)
_SHARED = re.compile(r"\b(?:same|also|too|all|both|every(?:thing|where|one)?|throughout|likewise|as\s+well|whole\s+joint)\b", re.I)
_METALS = r"(?:steel|alumini?um|titanium|monel|inconel|stainless|carbon|brass)"


@dataclass(frozen=True)
class Written:
    """One number as the sentence writes it: where it stands, its quantity ("" where no unit follows), its value in that quantity's base, and as written."""

    start: int
    stop: int
    quantity: str
    value: float
    bare: float


@dataclass
class Clause:
    before: str
    after: str
    text: str = field(default="")


def _measured(unit: str, number: float) -> tuple[str, float]:
    named = re.sub(r"\s*per\s*", "/", unit.strip().lower()).replace(" ", "").replace(".", "")
    if (area := _AREA.fullmatch(named)) and area[1] in _FORCE:
        return "stress", number * _FORCE[area[1]] / _LENGTH[area[2] or {"millimet": "mm", "centimet": "cm", "met": "m"}.get(area[3], area[3])] ** 2
    if "/" in named:
        force, _, length = named.partition("/")
        return ("line", number * _FORCE[force] / _LENGTH[length]) if length in _LENGTH else ("", number)
    for quantity, table in (("length", _LENGTH), ("force", _FORCE), ("stress", _STRESS)):
        if named in table:
            return quantity, number * table[named]
    if re.fullmatch(r"(?:[x×]?d|(?:bolt|fastener|hole)?diameters?)", named):
        return "diameters", number
    return {"%": "share"}.get(named, "other"), number


def written_in(text: str) -> list[Written]:
    """Every number a text writes, in order. Milli and mega are told by their capital: "5 mm" and "5 MN"."""
    found = []
    for m in _NUMBER.finditer(text):
        if found and m.start() < found[-1].stop:
            continue  # the 2 of "N/mm ^ 2"
        number = float(m[1].replace(",", "")) * 10.0 ** int(m[2] or m[3] or 0)
        unit = _UNIT.match(text, m.end())
        quantity, value = _measured(unit[1], number) if unit else ("", number)
        found.append(Written(m.start(), unit.end() if unit else m.end(), quantity, value, number))
    return found


def _alike(a: float, b: float) -> bool:
    return abs(a - b) <= _NEAR * max(abs(a), abs(b), 1e-12)


def _of(entry: dict[str, Any]) -> tuple[str, float] | None:
    """A step's value as a quantity and its base value; None for a word or a value worked out from several numbers."""
    value = entry.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    unit = entry.get("unit")
    return _measured(str(unit), float(value)) if unit else ("", float(value))


def _places(entry: dict[str, Any], written: list[Written]) -> list[Written]:
    """Where the sentence writes a step's value: with its unit, or with none beside it ("440, 800 and 260 MPa")."""
    given = _of(entry)
    if given is None or entry.get("worked"):
        return []
    return [w for w in written if (w.quantity == given[0] and _alike(w.value, given[1])) or (not w.quantity or not given[0]) and _alike(w.bare, float(entry["value"]))]


def _clause(sentence: str, place: Written) -> Clause:
    """The words round a number, up to the comma, "and" or full stop on each side."""
    start = max((m.end() for m in _CLAUSE.finditer(sentence, 0, place.start)), default=0)
    after = _CLAUSE.search(sentence, place.stop)
    stop = after.start() if after else len(sentence)
    return Clause(sentence[start:place.start], sentence[place.stop:stop], sentence[start:stop])


# ------------------------------------------------------------------------------------------------------------- what a value is said to be

_IS = r"\s*(?:strength|stress|allowable|ultimate|modulus|distance|spacing)?\s*(?:\(?[A-Za-z]{1,2}\)?\s*)?(?:of|is|=|:|at)?\s*$"
_BEFORE: dict[str, re.Pattern[str]] = {
    "in tension": re.compile(rf"\b(?:tension|tensile|Ft[uy])\b(?!\s+strengths){_IS}", re.I),
    "in bearing": re.compile(rf"\b(?:bearing|Fbr[uy]?)\b(?!\s+strengths){_IS}", re.I),
    "in shear": re.compile(rf"\b(?:shear|Fs[uy])\b(?!\s+strengths){_IS}", re.I),
    "in compression": re.compile(rf"\b(?:compressi(?:on|ve)|Fc[uy])\b(?!\s+strengths){_IS}", re.I),
    "a thickness": re.compile(rf"\bthickness{_IS}", re.I),
    "the distance to an end or a side": re.compile(rf"\b(?:end|edge)\s+(?:distance|margin){_IS}", re.I),
    "the spacing between the rows": re.compile(rf"\brow(?:s|\s+to\s+row)?\s+(?:spacing|pitch|distance){_IS}|\bbetween\s+(?:the\s+)?rows{_IS}|\blongitudinal\s+(?:pitch|spacing){_IS}", re.I),
    "the spacing across the load": re.compile(rf"(?<!row )(?<!rows )(?<!longitudinal )\bpitch{_IS}|\btransverse\s+(?:pitch|spacing){_IS}", re.I),
    "a width": re.compile(rf"\bwidth{_IS}", re.I),
}
_AFTER: dict[str, re.Pattern[str]] = {
    "in tension": re.compile(r"^\s*(?:(?:is|are)\s+(?:for\s+)?(?:the\s+)?)?(?:in\s+|of\s+)?(?:ultimate\s+|net\s+|plain\s+)?(?:tension|tensile)\b", re.I),
    "in bearing": re.compile(r"^\s*(?:(?:is|are)\s+(?:for\s+)?(?:the\s+)?)?(?:in\s+|of\s+)?(?:ultimate\s+)?bearing\b", re.I),
    "in shear": re.compile(r"^\s*(?:(?:is|are)\s+(?:for\s+)?(?:the\s+)?)?(?:in\s+|of\s+)?(?:ultimate\s+|in-plane\s+|single\s+|double\s+)?shear\b", re.I),
    "in compression": re.compile(r"^\s*(?:in\s+|of\s+)?compressi(?:on|ve)\b", re.I),
    "a thickness": re.compile(r"^[\s-]*thick\b", re.I),
    "the distance to an end or a side": re.compile(r"^\s*(?:(?:in\s+)?from|to|behind|past)\s[^,;.]{0,40}?\b(?:ends?|edges?)\b", re.I),
    "the spacing between the rows": re.compile(r"^\s*(?:apart\s+)?(?:between|from)\s+(?:the\s+)?rows?\b|^\s*(?:apart\s+)?(?:row\s+to\s+row|row\s+spacing|along\s+the\s+load)\b", re.I),
    "the spacing across the load": re.compile(r"^\s*(?:apart\s+)?across\b(?!\s+(?:flats|corners))|^\s*pitch\b", re.I),
    "a width": re.compile(r"^[\s-]*wide\b", re.I),
}
_ROWS_APART = re.compile(r"\brows\b(?:\s+(?:are|spaced|set|at|placed|lie|sit))*\s*$", re.I)
_LISTED = re.compile(r"\b(?:tension|tensile|bearing|shear|compression)\b[\s,/]*(?:and\s+)?(?:\w+\s+)?\b(?:tension|tensile|bearing|shear|compression)\b", re.I)
_WAY = r"(?:(?:in\s+)?(?:tension|tensile|bearing|shear|compression|compressive)\b)"
_NEXT = r"(?:\s*(?:,\s*(?:and|or)\b|,|/|&|\band\b|\bor\b)\s*)"
_ITS_OWN = r"(?:\s+(?:strengths?|stress(?:es)?|allowables?|values?|limits?))?(?:\s*(?:=|:|\b(?:is|are|being|of|at|to|takes?|about|only|just)\b))*\s*~?\d"  # "450 MPa in tension, shear 270 MPa": the shear is of the 270 after it
_WAYS_LISTED = re.compile(rf"^\s*\(?{_WAY}(?!{_ITS_OWN})(?:{_NEXT}{_WAY}(?!{_ITS_OWN}))+", re.I)
_WAY_BEFORE = re.compile(rf"(?<!single )(?<!double )(?<!\d )(?<!Pa )(?<!si )(?<!\d in )(?<!Pa in )(?<!si in )(?:{_WAY}|\bbears?\b)[^.;\d]*$", re.I)  # "the bearing strength of the plates is 850 MPa", "the plates bear 850 MPa": a name that may be the first number's own
# Which of those words a path takes; a path that is not here is held to none of them.
_TAKES = {"tension_strength": {"in tension"}, "bearing_strength": {"in bearing"}, "shear_strength": {"in shear"}, "modulus": {"in tension"},
          "thickness": {"a thickness"}, "half_thickness": {"a thickness"}, "pitch": {"the spacing across the load", "a width"}, "spacing": {"the spacing between the rows"},
          "edge_distance": {"the distance to an end or a side"}, "side_distance": {"the distance to an end or a side"}, "width": {"a width"}}
_PATH_SAID = {"tension_strength": "a strength in tension", "bearing_strength": "a bearing strength", "shear_strength": "a shear strength", "modulus": "a modulus", "thickness": "a thickness",
              "half_thickness": "half a thickness", "pitch": "the spacing across the load", "spacing": "the spacing between the rows", "edge_distance": "the distance to the plate's end",
              "side_distance": "the distance to the plate's side", "width": "the joint's width"}


def _said_to_be(sentence: str, place: Written) -> set[str]:
    """What the words right beside a number say it is; empty where they say nothing, or where they are those of a list of several values."""
    clause = _clause(sentence, place)
    before = {name for name, pattern in _BEFORE.items() if pattern.search(clause.before)}
    after = {name for name, pattern in _AFTER.items() if pattern.search(clause.after)}
    if "the spacing across the load" in before | after and re.search(r"\brows?\b|\balong\b|\bboth\b|\beach\s+way", clause.text, re.I):  # "rows at 25 mm pitch"
        before, after = before - {"the spacing across the load"}, after - {"the spacing across the load"}
    if _ROWS_APART.search(clause.before) and re.match(r"\s*apart\b(?!\s+(?:both|each|in\s+both))", clause.after, re.I):
        after = after | {"the spacing between the rows"}
    if _LISTED.search(sentence[max(0, place.start - 60):place.start]) and before & {"in tension", "in bearing", "in shear", "in compression"}:
        before = set()  # "strengths in tension, bearing and shear of 440, 800 and 260 MPa"
    alone = after or before if len(after or before) < 2 else set()
    listed, names, sure = _strengths_listed(sentence, place)
    if len(listed) < 2 or not sure and not alone:
        return alone
    return {names[listed.index(place)]} if sure else {*alone, *names} if place == listed[-1] else alone


_NAMED_WAY = {"tensi": "in tension", "bearing": "in bearing", "shear": "in shear", "compressi": "in compression"}


def _strengths_listed(sentence: str, place: Written) -> tuple[list[Written], list[str], bool]:
    """The list of numbers this one is of, with the names of strengths after it, and whether that is the one way to read it: "400, 800 and 260 MPa in tension, bearing and shear", as many
    names as numbers, one unit for all, an "and" before the last, and no name before the first. "Bearing strength is 850 MPa, 450 MPa in tension, shear about 270 MPa" is no list, or an unsure one."""
    numbers = [w for w in written_in(sentence) if w.quantity in ("", "stress")]
    if place not in numbers:
        return [], [], False
    first = last = numbers.index(place)
    joined = lambda k: re.fullmatch(_NEXT, sentence[numbers[k].stop:numbers[k + 1].start], re.I)  # noqa: E731
    own = lambda at: not _LISTED.search(sentence[max(0, at - 60):at]) and any(_BEFORE[way].search(sentence[:at]) for way in _NAMED_WAY.values())  # noqa: E731
    while last + 1 < len(numbers) and joined(last):
        last += 1
    if not (ways := _WAYS_LISTED.match(sentence[numbers[last].stop:])):
        return [], [], False
    while first and joined(first - 1):
        first -= 1
    first = next((k + 1 for k in range(last - 1, first - 1, -1) if own(numbers[k].start)), first)  # a number with its own name before it is of no list after it
    listed, names = numbers[first:last + 1], [_NAMED_WAY[name.lower()] for name in re.findall(r"tensi|bearing|shear|compressi", ways[0], re.I)]
    if place not in listed or len(listed) < 2:
        return [], [], False
    return listed, names, len(listed) == len(names) and not any(w.quantity for w in listed[:-1]) and bool(re.search(r"and|or|&|/", sentence[listed[-2].stop:listed[-1].start], re.I)) \
        and not _WAY_BEFORE.search(sentence[:listed[0].start])


def which_strength(entries: list[dict[str, Any]], sentence: str) -> str | None:
    """What is asked back where a list of strengths can be read in two ways and the plan uses it: "the bearing strength of the plates is 850 MPa, 450 MPa in tension, shear about 270 MPa".
    A number written once more with one name ("450 MPa in tension") is settled."""
    written = written_in(sentence)
    for entry in entries:
        if str(entry["path"]).rpartition(".")[2] not in ("tension_strength", "bearing_strength", "shear_strength"):
            continue
        said = [(place, _said_to_be(sentence, place)) for place in _places(entry, written)]
        if any(len(words) == 1 for _, words in said):
            continue
        for place, words in said:
            if len(words) > 1:
                numbers = [sentence[w.start:w.stop].strip() for w in _strengths_listed(sentence, place)[0]]
                return f"Which strength is which: {', '.join(numbers[:-1])} and {numbers[-1]}? Please write each with its name, as in “{numbers[-1]} in …”, with tension, bearing or shear."
    return None


def _exchanged(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[str]:
    """The values stated under one path while every place that writes them says they are another thing, which no step states."""
    reasons = []
    placed = [(entry, str(entry["path"]).rpartition(".")[2], _places(entry, written)) for entry in entries]
    for entry, key, places in placed:
        if key not in _TAKES or not places:
            continue
        said = [words for place in places if len(words := _said_to_be(sentence, place)) < 2]  # a place that can be read in two ways is asked about (`which_strength`)
        if not said or any(not words or words & _TAKES[key] for words in said):
            continue
        named = sorted(set().union(*said))
        if any(other is not entry and _TAKES.get(at, set()) & set(named) and (_of(other) or ("", 0))[0] == _of(entry)[0] and _alike(_of(other)[1], _of(entry)[1])
               for other, at, _ in placed if _of(other)):
            continue  # one value the sentence gives for the two of them, or sets one equal to
        reasons.append(f"{_shown(entry)} is written as {' and '.join(named)}, not as {_PATH_SAID[key]} ({entry['path']})")
    return reasons


def _shown(entry: dict[str, Any]) -> str:
    return f"{entry['value']:g} {entry.get('unit') or ''}".strip()


# ---------------------------------------------------------------------------------------------------------------------- one check each

_PER_BOLT_AFTER = re.compile(rf"^\s*(?:(?:load|force)\s+)?(?:per|(?:on|in|to|for|through|at)\s+(?:each|every|any\s+one))\s+(?:single\s+)?{_BOLT}\b(?!\s+(?:group|row|pattern|line))", re.I)
_PER_BOLT_BEFORE = re.compile(rf"\b(?:each|every)\s+(?:of\s+the\s+)?(?:single\s+)?{_BOLT}\s+(?:\w+\s+){{0,2}}?(?:carr(?:y|ies)|takes?|sees?|transfers?|bears?|passes|pass|transmits?|is\s+loaded\s+(?:to|with|by))\s*(?:(?:a\s+)?(?:load|force)\s+of\s*|about\s+|up\s+to\s+)?$"
                             rf"|\b(?:load|force)\s+(?:on|in|per|of)\s+(?:each|every|a)?\s*{_BOLT}\s*(?:of|is|=|:)?\s*$|\b(?:bolt|fastener|rivet)\s+load\s*(?:of|is|=|:)?\s*$", re.I)
_IN_ALL = re.compile(r"\b(?:in\s+all|in\s+total|total|altogether|overall|whole\s+joint)\b", re.I)


def _whole_or_each(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[str]:
    """A load the sentence gives of each bolt stated as the joint's, or the joint's total as each bolt's."""
    stated = {str(entry["path"]): entry["value"] for entry in entries}
    one = stated.get("rows.all.bolts", stated.get("rows.1.bolts", 1)) == 1 and stated.get("rows.count", 1) == 1
    reasons = []
    for entry in entries:
        path, places = str(entry["path"]), _places(entry, written)
        clauses = [_clause(sentence, place) for place in places]
        if not places:
            continue
        if path in ("applied.force", "applied.load") and not one and all((_PER_BOLT_AFTER.search(c.after) or _PER_BOLT_BEFORE.search(c.before)) and not _IN_ALL.search(c.text) for c in clauses):
            reasons.append(f"{_shown(entry)} is written as the load on each bolt, not on the whole joint: state it as rows.all.bolt_load, or for its own row")
        if path.endswith(".bolt_load") and not one and all(_IN_ALL.search(c.text) for c in clauses):
            reasons.append(f"{_shown(entry)} is written as a total, not as the load on each bolt: state it as applied.force")
    return reasons


_HOLE_AFTER = re.compile(rf"^[\s-]*(?:(?:dia(?:meter|\.)?|clearance|drilled|reamed|round|{_BOLT})[\s-]+){{0,2}}holes?\b", re.I)
_HOLE_BEFORE = re.compile(r"\bholes?\s+(?:(?:diameter|size)\s+)?(?:(?:drilled|reamed|are|is|of|at|to|=|:)\s*){0,2}(?:diameter\s*)?$", re.I)


def _hole_as_bolt(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[str]:
    entry = next((entry for entry in entries if entry["path"] == "bolt.diameter"), None)
    places = _places(entry, written) if entry else []
    if not places or entry["unit"] == "mm" and entry["value"] in metric_threads(sentence):
        return []
    clauses = [_clause(sentence, place) for place in places]
    if all(_HOLE_AFTER.search(c.after) or _HOLE_BEFORE.search(c.before) for c in clauses):
        return [f"{_shown(entry)} is written as the holes' diameter: it is bolt.hole_diameter, and the bolt's own diameter is left out where the sentence does not give it"]
    return []


_CLEAR = re.compile(r"\bclear\s+(?:distance|spacing|gap|space|width|of)\b|\bclear\s+between\b|\b(?:edge|rim)\s+to\s+(?:edge|rim)\b|\bbetween\s+(?:the\s+)?(?:edges\s+of\s+(?:\w+\s+){0,2}holes|hole\s+edges)\b|\bfrom\s+(?:one\s+)?hole['’]?s?\s+edge\s+to\s+(?:the\s+)?(?:next|hole)", re.I)

_FROM_RIM = re.compile(r"\bfrom\s+(?:the\s+)?(?:(?:edge|rim|side)\s+of\s+(?:the\s+|each\s+)?(?:last\s+)?(?:bolt\s+)?holes?|(?:bolt\s+)?holes?['’]?s?['’]?\s+(?:edge|rim)s?)\s+to\b", re.I)


def _clear_as_spacing(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[str]:
    reasons = []
    for entry in entries:
        path = str(entry["path"])
        places = _places(entry, written)
        if path.endswith("edge_distance") and places and all(_FROM_RIM.search(_clause(sentence, place).after) for place in places):
            reasons.append(f"{_shown(entry)} is written from the hole's edge, and {path} is from its centre: state it as a working, with half of the hole's diameter added")
        if path != "layout.pitch" and not path.endswith(".spacing"):
            continue
        if places and all(_CLEAR.search(_clause(sentence, place).text) for place in places):
            reasons.append(f"{_shown(entry)} is written as the clear distance between holes, and {path} is from centre to centre: state it as a working, with one hole's diameter added")
    return reasons


def _wrong_owner(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[str]:
    """A plate's modulus or shear strength stated as the bolts', or the bolts' as a plate's, where the words round it name only the other."""
    if _SHARED.search(sentence):
        return []
    reasons = []
    for entry in entries:
        path, _, key = str(entry["path"]).rpartition(".")
        if key not in ("modulus", "shear_strength") or not (places := _places(entry, written)):
            continue
        clauses = [_clause(sentence, place).text for place in places]
        bolts, plates = [bool(_BOLT_NAMED.search(c)) for c in clauses], [bool(_PLATE_NAMED.search(c)) for c in clauses]
        what = "modulus" if key == "modulus" else "shear strength"
        if path == "bolt" and all(plates) and not any(bolts):
            metal = next((m[1].lower() for m in re.finditer(rf"\b({_METALS})\s+(?:\w+\s+)?{_BOLT}\b", sentence, re.I)), None)
            if key == "modulus" and metal and any(re.search(rf"\b{metal}\b", c, re.I) for c in clauses):
                continue  # steel plates of 205 GPa and steel bolts
            reasons.append(f"{_shown(entry)} is written as the plates' {what}, not the bolts': leave the bolts' out where the sentence does not give it, and the server asks for it")
        elif path.startswith("members.") and all(bolts) and not any(plates):
            reasons.append(f"{_shown(entry)} is written as the bolts' {what}, not a plate's: leave the plate's out where the sentence does not give it, and the server asks for it")
    return reasons


_SINGLE, _DOUBLE = re.compile(r"\bsingle[\s-]+(?:shear|lap)\b", re.I), re.compile(r"\bdouble[\s-]+(?:shear|lap)\b", re.I)
_COUNTS = {"one": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}
_A_COUNT = rf"(\d{{1,2}}|{'|'.join(_COUNTS)})"
_ROWS_OF = re.compile(rf"\b{_A_COUNT}\s+rows?\s+of\s+{_A_COUNT}\b(?!\s*(?:mm|cm|in|inch|x|×|\.|/|-)\b)(?!\.\d)", re.I)
_LINES_ALONG = re.compile(rf"\b{_A_COUNT}\s+(?:lines?|files?|columns?)\s+of\s+{_A_COUNT}\b(?:\s+{_BOLT})?\s+(?:along|in\s+line\s+with|parallel\s+to)\s+the\s+(?:load|pull|direction)", re.I)
_ALONG = re.compile(r"\balong\s+the\s+(?:load|pull)|\bin\s+line\s+with\s+the\s+load|\bparallel\s+to\s+the\s+load|\b(?:in|along)\s+the\s+(?:load(?:ing)?\s+direction|direction\s+of)|\blongitudinal", re.I)
_BOLTS_IN_ROWS = re.compile(rf"(?<![\d.])\b{_A_COUNT}(?!\s*(?:mm|cm|m|in(?!\s)|inch|MPa|GPa|ksi|k?N|x|×|%)\b)\s+(?:\S+\s+){{0,3}}?{_BOLT}\s+(?:\w+\s+){{0,2}}?in\s+{_A_COUNT}\s+rows\b|\b(?:total\s+of\s+){_A_COUNT}\s+(?:\S+\s+){{0,3}}?{_BOLT}\b", re.I)
_PLAIN_BOLTS = re.compile(rf"(?<!rows of )(?<!row of )(?<!with )(?<!each )(?<![\d.])\b{_A_COUNT}(?!\s*(?:mm|cm|m|in|inch|MPa|GPa|ksi|k?N|x|×|%)\b)\s+(?:\S+\s+){{0,2}}?{_BOLT}\b(?!\s+(?:per|in\s+each|in\s+every|a|to\s+a|each|across|wide)\b)", re.I)


def _n(word: str) -> int:
    return _COUNTS.get(word.lower()) or int(word) if not word.isdigit() else int(word)


def _shape_said(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[str]:
    """Single or double shear, the rows and the bolts in each, and a half, stated against the sentence's own words."""
    stated = {str(entry["path"]): entry for entry in entries}
    reasons = []
    single, double = bool(_SINGLE.search(sentence)), bool(_DOUBLE.search(sentence))
    shear = stated.get("shear", {}).get("value")
    if single != double and shear and shear != ("single" if single else "double"):
        reasons.append(f"the sentence says {'single' if single else 'double'} shear, not {shear}")
    for path in ("rows.count", "rows.all.bolts"):
        entry = stated.get(path)
        if entry and path == "rows.count" and entry["value"] == rows_listed("rows", entries):
            continue  # counted by the rows themselves
        places = [w for w in written if _alike(w.bare, float(entry["value"]))] if entry and not entry.get("worked") else []
        word = next((w for w, c in _COUNTS.items() if entry and c == entry["value"] and re.search(rf"\b{w}\b", sentence, re.I)), None)
        if places and not word and all(w.quantity for w in places):
            reasons.append(f"{path}: the sentence writes {entry['value']} only as {sentence[places[0].start:places[0].stop].strip()}, which is no count")
    halved = re.search(r"\bhal(?:f|ves)\b", sentence, re.I)
    for path, entry in stated.items():
        if path.endswith(".half_thickness") and not halved and not entry.get("worked"):
            reasons.append(f"the sentence gives no half of a thickness: {_shown(entry)} is the plate's whole thickness")
    if stated.get("applied.on", {}).get("value") == "half" and not halved:
        reasons.append("the sentence does not say that the load is on half of the joint: leave applied.on out")
    rows, across = stated.get("rows.count"), stated.get("rows.all.bolts")
    plain = lambda entry: entry is None or not entry.get("worked")  # noqa: E731
    said, lines = _ROWS_OF.findall(sentence), _LINES_ALONG.findall(sentence)
    if len(lines) == 1 and not said and plain(rows) and plain(across):
        n, m = _n(lines[0][1]), _n(lines[0][0])
        if rows and rows["value"] != n or across and across["value"] != m:
            reasons.append(f"the sentence says {m} lines of {n} along the load: rows.count is {n} and rows.all.bolts {m}")
            return reasons
    if len(said) == 1 and not _ALONG.search(sentence) and plain(rows) and plain(across):
        n, m = _n(said[0][0]), _n(said[0][1])
        if rows and rows["value"] != n or across and across["value"] != m:
            reasons.append(f"the sentence says {n} rows of {m}: rows.count is {n} and rows.all.bolts {m}")
    elif not said and rows and across and across["value"] > 1 and plain(rows) and plain(across):
        in_all = [next(filter(None, (m[1], m[3]))) for m in _BOLTS_IN_ROWS.finditer(sentence)] or ([m[1] for m in _PLAIN_BOLTS.finditer(sentence)] if rows["value"] > 1 else [])
        if len(in_all) == 1 and (total := _n(in_all[0])) != rows["value"] * across["value"] and total in (rows["value"], across["value"]) and not re.search(rf"\b(?:{total}|{next((w for w, c in _COUNTS.items() if c == total), total)})[\s-]+rows?\b", sentence, re.I):
            reasons.append(f"the sentence says {total} bolts, and {rows['value']} rows of {across['value']} are {rows['value'] * across['value']}")
    return reasons


# a factor of safety by any of its names; a load factor and a fitting factor are none, and a stress concentration factor raises no load
_NAMED = re.compile(r"(?i:\b(?:factors?|coefficients?|ratio|degree|level)\s+of\s+safety\b|\bsafety[\s-]+(?:factors?|coefficients?|ratio|allowance|multiplier|index)\b|\bsafety\s+(?:is|of|=|:)\s*\d|\bF\.?\s?O\.?\s?S\b\.?|\b(?:design|reserve|ultimate|proof)\s+factors?\b)|\bF\.?S\b\.?|\bS\.?F\b\.?|\bRF\b")
_FACTOR_WORDS = {"two": 2.0, "three": 3.0, "four": 4.0, "five": 5.0, "six": 6.0, "seven": 7.0, "eight": 8.0, "nine": 9.0, "ten": 10.0, "one and a quarter": 1.25, "one and a half": 1.5, "one and three quarters": 1.75, "two and a half": 2.5, "one point five": 1.5}
_PERCENT = r"\s*(?:%|per\s?cent\b)"
_PUT_ON = re.compile(r"\b(?:more|higher|stronger|extra|greater|margin|overload|on\s+top|headroom|(?:over|above)\s+(?:that|this|it|the|its|our|limit)|(?:for|of|as)\s+(?:a\s+)?safety|safety)\b", re.I)  # after a percentage that is put on the load
_PUT_ON_BEFORE = re.compile(r"(?:\bplus|\+|\b(?:safety|margin|factor)(?:\s+(?:of|is|at\s+least|allowance|margin|safety|should\s+be|must\s+be|=))*|\badd(?:ing)?|\ballow(?:\s+for)?)\s*$", re.I)
_MARGIN = re.compile(r"(?<!edge )(?<!end )\b(?:(margin\s+of\s+safety|(?-i:MS|MoS))|margin|(reserve))\s*(?:(?:of|is|=|:|>|≥|>=|must\s+be|should\s+be|has\s+to\s+be|at\s+least|above|over)\s*)*$", re.I)
_MARGIN_AFTER = re.compile(r"^\s+(?:(margin\s+of\s+safety)|(?:safety\s+)?margin|(reserve))\b", re.I)  # "a 1.0 margin of safety"
_ADDED = re.compile(r"^\W*(?:more|higher|stronger|extra|greater|overload|margin|headroom|on\s+top)\b", re.I)
_ADDED_BEFORE = re.compile(r"(?:\bplus|\+|\badd(?:ing)?)\s*$", re.I)
_SPARE = re.compile(r"^\W*(?:in\s+(?:reserve|hand)|to\s+spare|spare|reserve|clear|(?:over|above)\b)", re.I)
_WHOLE = re.compile(r"^\s*of\b", re.I)
_OF_STRENGTH = re.compile(r"\b(?:strengths?|allowables?|scatter|materials?|stiffness|thickness|area|section|wear|corrosion|loss(?:es)?|reductions?|knock-?downs?|variation|properties)\b", re.I)  # what is held back of these is no factor on the load
_PARTS = re.compile(r"(?:[^.;?!]|\.(?=\d)|(?<=\b[A-Za-z])\.)+")
_A_FACTOR = r"(?:(?:the|a|an|any|that|this|our|its|your|usual|stated|whole)\s+){0,2}(?:factors?(?:\s+of\s+safety)?|safety(?:\s+factors?)?|FoS|FS|SF)\b"
_OFF = re.compile(rf"\b(?:no|without|ignor(?:e|ing)|drop(?:ping)?|remov(?:e|ing)|forget|skip|leave\s+out|tak(?:e|ing)\s+(?:off|away))\s+{_A_FACTOR}|\b(?:take|leave|put)\s+{_A_FACTOR}\s+(?:off|away|out|aside)\b", re.I)
_NOT = re.compile(r"\b(?:not|never|cannot|less)\b|n['’]t\b", re.I)
_KEEPS = re.compile(r"\b(?:must|has\s+to|have\s+to|should|needs?\s+to|shall)\s+(?:\w+\s+){0,3}$", re.I)
_HOLDS = re.compile(r"^\W*(?:(?:and|but|it|must|has\s+to|have\s+to|should|needs?\s+to|shall|be\s+able\s+to|safely)\s+)*(?:hold|carry|take|survive|withstand|stand|resist|bear|be\s+good\s+for)\b", re.I)


_WANTS = re.compile(r"^\W*(?:and\s+|but\s+)?(?:(?:i|we)\s+(?:need|want|require)|add|leave|keep)\s+(?:it\s+|this\s+|the\s+joint\s+|to\s+have\s+)?(?:(?:at\s+least|about)\s+)?$", re.I)


def _plain(text: str) -> float:
    """1.5, 1,5, 3/2 or 1 1/2 as a number."""
    whole, _, part = text.strip().rpartition(" ")
    over = part.split("/")
    return (float(whole) if whole else 0.0) + (float(over[0].replace(",", ".")) if len(over) == 1 else float(over[0]) / float(over[1]) if float(over[1]) else 0.0)


def _taken_off(sentence: str) -> bool:
    """Whether the sentence says that no factor of safety is wanted, in words that stand right beside it: "without the washers, a factor of 2" does not."""
    return any(not _NOT.search(part[0][:m.start()]) for part in _PARTS.finditer(sentence) for m in _OFF.finditer(part[0]))


def sets_a_factor(sentence: str, start: int, stop: int) -> bool:
    """Whether a part of a message says no more than a factor on the load: "it must hold at 150 % of that". It asks for no step of its own, and `left_over`
    says it where no step states it. One that goes on to another request is a request."""
    text = sentence[start:stop]
    holds = bool(_KEEPS.search(sentence[:start]) or _KEEPS.search(text[:20])) and bool(_HOLDS.search(text))
    wants = any(_WANTS.search(text[:w.start]) and not _COUNTED.match(text[w.stop:]) for w in _numbers_said(text) if w.quantity in ("", "share"))
    return (holds or wants) and len(text.split()) <= 14 and not re.search(r"\?|\b(?:what|which|how|then|also)\b|\band\s+(?!(?:a|the|with|not|no|must|has|should|still|keep|stay)\b)", text, re.I) \
        and any(w.quantity in ("", "share") for w in _numbers_said(text))


def _as_factors(place: Written, sentence: str) -> list[float]:
    """What a number of the sentence comes to as a factor on the load: itself, "150 %", or 1 and what is put on the load or kept as a margin ("50 % more", "200 % more", a
    margin of safety of 0.5). 40 % off a strength is not 40 % on a load, so a percentage is added only where the words beside it say so, and never where they name what is held back."""
    before, after = sentence[:place.start], sentence[place.stop:]
    margin = _MARGIN.search(before) or _MARGIN_AFTER.match(after)
    if place.quantity == "share":
        plainly = margin or _ADDED.match(after) or _ADDED_BEFORE.search(before)
        if place.bare >= 100:
            return [1 + place.bare / 100] if plainly or _SPARE.match(after) else [place.bare / 100] if place.bare > 100 or _WHOLE.match(after) else []
        added = plainly and not (margin and margin[2]) or _PUT_ON.match(re.sub(r"^\W*(?:safety\s+)?", "", after)) or re.match(r"^\s+safety\b", after, re.I) or _PUT_ON_BEFORE.search(before)
        near = _clause(sentence, place)
        if not added or re.match(r"^\s+(?:\w+\s+){0,3}?(?:below|under|off|less|lower|clear)\b", after, re.I) or not _ADDED.match(after) and _OF_STRENGTH.search(near.before + " | " + near.after):
            return []
        return [1 + place.bare / 100]
    if place.quantity or place.bare == 1 and _COUNTED.match(after):
        return []
    return [1 + place.bare] if margin and (margin[1] or place.bare <= 1) else [place.bare, 1 + place.bare] if margin else [place.bare]


def factor_written(written: str, unit: str | None, sentence: str) -> float | None:
    """The factor of safety a step states, as a number, or None where the sentence writes none like it. Any number of the sentence may be one, whatever words stand round it:
    a factor too many errs to the safe side and is said in the answer. 1 takes the factor off, where the sentence does."""
    text = re.sub(r"\s*(?::\s*|to\s+)1$", "", written.strip().lower().strip("x× +"))
    percent = unit is not None and bool(re.fullmatch(r"%|per\s?cent", unit.strip(), re.I)) or text.endswith("%")
    if unit is not None and not percent:
        return None
    try:
        value = _FACTOR_WORDS.get(text) or _plain(text.rstrip("% "))
    except (ValueError, IndexError):
        return None
    given = [(w, f) for w in _numbers_said(sentence) for f in _as_factors(w, sentence)]
    if value in (0, 1) and not percent:
        return 1.0 if _taken_off(sentence) or value == 1 and any(f == 1 and re.search(r"\bfactors?\b|\bsafety\b|\bF\.?o?S\b|\bSF\b", _clause(sentence, w).text, re.I) and not re.search(r"\bmargins?\b|\breserves?\b", _clause(sentence, w).text, re.I) for w, f in given) else None
    if percent:
        return next((f for w, f in given if w.quantity == "share" and _alike(w.bare, value)), None)
    return value if any(_alike(value, f) for _, f in given) else None


def _of_safety(sentence: str) -> list[Written]:
    """The numbers beside the name of a factor of safety, and not of a load or an impact factor said with it."""
    bare, out = [w for w in _numbers_said(sentence) if w.quantity in ("", "share")], []
    for m in _NAMED.finditer(sentence):
        right = next((w for w in bare if w.stop > m.end() - 1 and not re.search(r"[;?!,]|\.(?!\d)|\band\b", sentence[m.end():w.start])), None)
        left = next((w for w in reversed(bare) if w.stop <= m.start() and not sentence[w.stop:m.start()].strip(" x×:1-")), None)
        out += [left or right] if left or right else []
    return out


def _factored(entries: list[dict[str, Any]], sentence: str) -> list[str]:
    """A factor of safety worked into a load or a strength: the value is then not the one stated, and the factor may be counted twice."""
    stated = [float(entry["value"]) for entry in entries if entry["path"] == "safety.factor"]
    said = _numbers_said(sentence)
    near = [f for w in (said if stated else _of_safety(sentence)) for f in _as_factors(w, sentence) if not stated or any(_alike(f, n) for n in stated)]
    # a number written elsewhere too, as a figure or a word, may be a count: "two bolts of 5 kN each, a safety factor of 2"
    words = [number for number, name in ((2, r"\b(?:both|pair|half|halves)\b"), (3, r"\bthirds?\b"), (4, r"\bquarters?\b")) if re.search(name, sentence, re.I)]
    factors = [f for f in near if sum(_alike(f, n) for n in [*(w.bare for w in said), *words]) <= 1]
    return [f"{entry['path']}: {entry['worked']} works the factor of safety into the value: state the value as the sentence writes it, and the factor once, as safety.factor" for entry in entries
            if entry["path"] != "safety.factor" and any(not w.quantity and any(_alike(w.bare, f) for f in factors) for w in written_in(str(entry.get("worked") or "").split("=")[0]))]


def misread(entries: list[dict[str, Any]], sentence: str) -> list[str]:
    """Why the values of a description are not what the sentence says they are, each in words for the model's one more try; empty where nothing speaks
    against them."""
    written = written_in(sentence)
    clear = _clear_as_spacing(entries, sentence, written)
    return [*_factored(entries, sentence), *_whole_or_each(entries, sentence, written), *_hole_as_bolt(entries, sentence, written), *clear,
            *([] if clear else _exchanged(entries, sentence, written)), *_wrong_owner(entries, sentence, written), *_shape_said(entries, sentence, written)]


# --------------------------------------------------------------------------------------------------------------------- loads not worked here

_PUSHED = re.compile(r"(?<!no )(?<!not in )(?<!without )(?<!not )\b(?:(?:in|under|into|with|by)\s+(?:a\s+|pure\s+|axial\s+|edge\s+)?compression|compressive\s+(?:load|force)|compressed|compression\s+(?:load|force)|push(?:es|ed|ing)?\b(?!\s+(?:it|this|(?:the\s+)?(?:limit|design|margin|load|force)s?)\b))"
                     r"(?!\s+(?:strength|yield|modulus|allowable|ultimate|stress\s+allowable))", re.I)
_PULLED = re.compile(r"\b(?:loaded|worked)\s+in\s+(?:\w+\s+)?tension|\btensile\s+(?:load|force)|\bpull(?:s|ed|ing)?\b|\btension\s+(?:load|force)", re.I)
_BESIDE = re.compile(r"\beccentric(?:ally)?\s+(?:load(?:ed)?|force|pull|shear)\b(?!\s+path)|\bload(?:ed)?\s+(?:is\s+|acts\s+)?eccentric|\b(?:load|force|pull|weight)\b[^.;?]{0,60}?\d[^.;?,]{0,14}?\s(?:(?:(?:to|at)\s+(?:the|one)\s+side\s+of|away\s+from|off)\s+(?:the\s+)?(?:(?:centre|center|centroid|middle|line)\s+of\s+(?:the\s+)?)?(?:bolts?|fasteners?|rivets?)\b"
                     r"|from\s+(?:the\s+)?(?:(?:centre|center|centroid|middle)\s+of\s+(?:the\s+)?(?:bolts?|fasteners?|rivets?)|(?:bolt|fastener|rivet)s?['’]?\s*(?:group|pattern|centroid|centre|center)))\b"
                     r"|\b(?:bolts?|bolted\s+joint|joint|bolt\s+group|bracket)\b[^.;?]{0,40}\b(?:torque|twisting\s+moment|in-plane\s+moment)\s+of\s+\d", re.I)
PUSH_ASKED = "A bolted joint under a push is not worked here, only one that is pulled. Should I work its static strength in tension instead?"
SIDE_ASKED = "A load to the side of the bolts turns the joint as well as pulling it, and that is not worked here. Should I work it with the load through the middle of the bolts instead?"
_SETTLED = re.compile(r"\binstead\b|\bin\s+tension\s+(?:only|alone|then)\b|\bthrough\s+the\s+middle\s+of\s+the\s+bolts\b"
                      r"|[.?!]\s+(?:yes|yeah|yep|ok(?:ay)?|sure|please\s+do|go\s+ahead|do\s+(?:that|so|it))\b[^.?!]*[.!]?\s*$", re.I)


def not_worked(sentence: str) -> tuple[str, str] | None:
    """A load the sentence gives that no answer here works, as why the plan does not stand and what is asked back; None where it gives none. One
    who has been asked and agrees ("yes", "in tension instead"), which the page sends after the sentence it completes, is not asked again."""
    if _SETTLED.search(sentence):
        return None
    if _BESIDE.search(sentence):
        return "the sentence puts the load to the side of the bolts, which turns the joint: that is not worked here, so ask", SIDE_ASKED
    if _PUSHED.search(sentence) and not _PULLED.search(sentence):
        return "the sentence puts the joint under a push, which is not worked here, so ask", PUSH_ASKED
    return None


# ------------------------------------------------------------------------------------------------------------------ values nothing used

NO_FACTOR = "no_factor"  # the server's own reason: a factor the message names and no step states, or a number that may be one
NOT_USED = "not_used"  # the server's own reason: a value the message gives that no step of the plan uses (ADR-0236 amendment 7)
HELD_ALREADY = "held_already"  # the server's own reason: a value the message writes that the joint holds and no step states anew
_SHOWN_WORDS = 14  # a clause longer than this is shown by the words nearest its number


def _spans(sentence: str, quotes: Iterable[str]) -> list[tuple[int, int]]:
    return [(at, at + len(quote)) for quote in quotes if quote and (at := sentence.find(quote)) >= 0]


def _quoted(sentence: str, start: int, stop: int) -> str:
    """The clause round a value, in the sentence's own words; the nearest of them where it is long."""
    clause = _clause(sentence, Written(start, stop, "", 0.0, 0.0))
    before, value, after = clause.before.split(), sentence[start:stop], clause.after.split()
    # another number in the clause has its own words, which are left out where enough of them are this one's
    near = max((k + 1 for k, word in enumerate(before) if re.search(r"\d", word)), default=0)
    near += near > 0 and near < len(before) and bool(_UNIT.fullmatch(" " + before[near].strip(",.")))
    further = next((k for k, word in enumerate(after) if re.search(r"\d", word)), len(after))
    if len(before) - near + further >= 2:
        before, after = before[near:], after[:further]
    room = max(0, _SHOWN_WORDS - len(before))
    left, right = before[-_SHOWN_WORDS:] if len(before) > _SHOWN_WORDS else before, after[:max(room, 4)]
    said = sentence[sentence.rfind(" ".join(left), 0, start) if left and " ".join(left) in sentence[:start] else start:stop]
    tail = " ".join(right)
    return (said + (sentence[stop:sentence.find(tail, stop) + len(tail)] if tail and tail in sentence[stop:] else "")).strip() or value


# Names with a number in them that count and measure nothing: an alloy and its temper, a grade, a layup, the number of an item in a list.
_THREAD = re.compile(r"\bM(\d+(?:\.\d+)?)(?:\s?[x×-]\s?\d+(?:\.\d+)?)*s?\b(?!\s*(?:Pa|N)\b)")
_SORTS = r"(?:bolts?|fasteners?|rivets?|pins?|screws?|studs?|nuts?|steel|alumini?um|titanium|alloy|plates?|sheets?|laminates?|skins?|tape|fabric|fibres?|fibers?|prepreg|resin|carbon|epoxy)"
# A name is one of a known kind, or stands right before what it names ("AN4 bolts"): "FF2", "K2" and "type 1.5 loading" may be factors.
_NAMES = re.compile(r"\b\d{4}(?:-[TOFH]\d*)\b|\b\d+Al-\d+V\b|\b3\d\d\s+stainless\b|\b\d{4}\s+(?:steel|alumini?um|alloy|sheet|plate)\b"
                    r"|\b(?:grade|(?:property|strength)\s+class)\s+(?:4\.6|4\.8|5\.6|5\.8|6\.8|8\.8|9\.8|10\.9|12\.9|2|5|8|23|\d{2,3})\b(?![.,]\d|\s?%)|\b(?:type|alloy)\s+\d{3,4}\b(?!\s?%)|\b(?:4\.6|4\.8|5\.6|5\.8|6\.8|8\.8|9\.8|10\.9|12\.9)(?=\s+(?:steel\s+)?(?:bolts?|screws?|studs?)\b)"
                    rf"|\b(?!SF|FS|FOS|FoS|RF|X)[A-Z]{{1,4}}-?(?:\d{{3,}}|\d+(?=\w*(?:[-/]\d+\w*)*\s+(?:{_SORTS}\s+)?{_SORTS}\b))(?![.,]\d|\s?%)\w*(?:[-/]\d+\w*)*"
                    r"|\b(?:AS4|IM(?:6|7|8|9|10)|HM63|H11|A[24]-[578]0|T(?:3|4|6|7|73|76|651|7651))\b(?:/\d+(?:-\d+)?)?"
                    r"|\[[^\]]*/[^\]]*\]\w*|\b\d+(?:\s?/\s?[±+-]?\d+){2,}(?!\s?%)|\b0/(?:30|45|60|90)\b|±\s?(?:15|30|45|60)\b(?!\s?(?:%|per\s?cent))")
_TENS = {"eleven": 11, "twelve": 12, "a dozen": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "a hundred": 100, "one hundred": 100}
_WORDS = {**_FACTOR_WORDS, **_TENS, "half again": 1.5, "half as much again": 1.5, "as much again": 2.0, "the same again": 2.0, "that much again": 2.0,
          **{f"{count} {part}{ending}": n / of for count, n in (("a", 1), ("one", 1), ("two", 2), ("three", 3), ("four", 4), ("five", 5), ("seven", 7), ("nine", 9))
             for part, of in (("third", 3), ("quarter", 4), ("fifth", 5), ("sixth", 6), ("eighth", 8), ("tenth", 10)) for ending in ("", "s")},
          "half": .5, "halved": .5, "double": 2.0, "doubled": 2.0, "doubles": 2.0, "doubling": 2.0, "twice": 2.0, "triple": 3.0, "tripled": 3.0, "tripling": 3.0, "thrice": 3.0, "treble": 3.0, "trebled": 3.0, "trebling": 3.0,
          "quadruple": 4.0, "quadrupled": 4.0, "quadrupling": 4.0, "quintuple": 5.0, **{f"{word}fold": n for word, n in {**_FACTOR_WORDS, **_TENS}.items() if " " not in word}}
_WORDED = re.compile(rf"\b({'|'.join(re.sub(' ', r'[\\s-]+', w) for w in sorted(_WORDS, key=len, reverse=True))})\b(?:{_PERCENT})?", re.I)
_ONE_SAID = re.compile(r"\b(?:of|is|be|least|above|over|to|by|at|than)\s+(one)\b(?=\s*(?:$|[.,;?!)]|on\s+(?:it|the\s+load|that)\b|and\b|in\s+(?:hand|reserve)\b))", re.I)  # "a margin of one", and no "one row"
_DIGITS = re.compile(r"(?<![\d.,/])(?:(\d+)\s+)?(\d+/\d*\.?\d+|\d+(?:[.,]\d+)?|\.\d+)(?![\d]|[.,/]\d)")
_VULGAR = {"¼": .25, "½": .5, "¾": .75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": .125, "⅜": .375, "⅝": .625, "⅞": .875}
_NO_INCH = re.compile(r"^\s?in\s+(?:hand|reserve|shear|bearing|tension|all|total|the|every|each|both|any|mind|them|it)\b", re.I)  # "1.5 in hand"
_LIST_ON = re.compile(rf"^(?:\s*(?:,\s*(?:and|or)|,|/|and|or|to|by|x|×|-|–|&)\s*{_NUMBER.pattern[len(r'(?<![\w.,/^#])'):]})+", re.I)
_LIKE_A_PLATE = r"(?:plates?|sheets?|skins?|straps?|laminates?|lugs?|patch(?:es)?|covers?|members?|adherends?|bars?|panels?|flanges?|sides?|splices?|doublers?|parts|pieces|halves|metals|materials|layers)"
_JOINING = rf"(?:on|for|in|to|at|of|with|the|and|times|x|over|against|by|per|as|all|both|these|those|this|that|our|its|every|each|{_BOLT}|rows?)"
# "two 5 mm, 60 mm wide plates": what is counted follows the count, with only sizes and plain words between and a comma only after a size
_PLATES_COUNTED = re.compile(rf"^[\s-]+(?:(?!{_JOINING}\b)(?:[\d.]+[\s-]?(?:mm|cm|m|in(?:ch)?)(?:\s+(?:thick|wide|long|deep))?,?|[\w./%-]*[\w%])\s+){{0,5}}{_LIKE_A_PLATE}\b", re.I)
_BOLTS_COUNTED = re.compile(rf"^[\s-]+(?:(?!{_JOINING}\b)(?:[\d.]+[\s-]?(?:mm|cm|m|in(?:ch)?)|[\w./%-]*[\w%])\s+){{0,3}}{_BOLT}\b", re.I)
_COUNTED = re.compile(rf"^[\s-]+(?:(?!(?:on|for|in|to|at|of|with|the|and|times|x|over|against|by|{_BOLT}|rows?)\b)[\w.,/%-]+\s+(?:(?<=\d\s)in\s+)?){{0,5}}{_LIKE_A_PLATE}\b", re.I)
_COUNTED = re.compile(rf"^[\s-]+(?:{_BOLT}|rows?|holes?|lines?|columns?)\b", re.I)
_OF_SHEAR = re.compile(r"^[\s-]*(?:shear|lap|strap|cover|butt)", re.I)
_KTE = re.compile(r"\bK\w{0,3}\s*(?:=|of|is)?\s*$")
_WAS = re.compile(r"\b(?:instead\s+of|rather\s+than|from|not|was|were)\s+(?:the\s+)?$", re.I)
# A load is the first one said again only as the subject of what it is ("The 20 kN is the limit load"), or in the question right after what the joint is asked to do
# ("does it hold 20 kN?"). Beside any other words another part may bring it, and it is left over.
_THE_LOAD = re.compile(r"^\W*(?:and\s+)?(?:the|that|this)\s+$", re.I)
_IS_KNOWN_AS = re.compile(r"^\s*(?:(?:load|force|pull)\s+)?(?:is|was)\s+(?:(?:a|an|the|our|its)\s+)?(?:limit|ultimate|design|working|service|operating|total|whole|maximum|peak|steady|static|applied)\b(?:\s+(?:load|force|pull|value|one))?\s*(?:$|,?\s*with\s+(?:a\s+|the\s+|no\s+)?(?:safety|factor|FoS|[\d.]))", re.I)
_JOINT_NAMED = r"(?:it|they|(?:(?:the|this|these|those|both|my|our|and|bolted|lap|[\d.]+\s?(?:mm|in)|joint|bolts?|plates?|rivets?|fasteners?)\s+)*(?:joint|connection|splice|lap|bolts?|plates?|rivets?|fasteners?))"
_HELD_UP = re.compile(rf"(?:.*\b(?:what|which)\s+(?:is|are)\s+(?:the|its)\s+(?:margins?|factors?)(?:\s+of\s+safety)?\s+(?:at|under|for)|^\W*(?:(?:so|and|then|now|ok|okay)\W+)*(?:does|do|will|can|could|would|is|are)\s+{_JOINT_NAMED}\s+(?:still\s+|safely\s+)?(?:hold|carry|take|withstand|support|bear|stand|survive|(?:hold|hold\s+up|ok|okay|safe|fail|break)\s+(?:at|under)))\s+(?:up\s+to\s+)?(?:(?:a|the|that|this)\s+)?(?:(?:load|force|pull)\s+of\s+)?$", re.I)
_ASKED_OF = re.compile(r"^\s*(?:(?:load|force|pull|in\s+all|in\s+total)\s*)?(?:$|,?\s*with\s+(?:a\s+|the\s+|no\s+)?(?:safety|factor|FoS|[\d.]))", re.I)
_FROM_ELSEWHERE = re.compile(r"\b(?:from|each|every|both|per|twice)\b", re.I)
# words that make a second number one more, or a change of the first, and not the first said again
_MORE = re.compile(r"\b(?:add(?:s|ed|ing)?|plus|further|another|additional(?:ly)?|extra|more(?!\s+than)|second|third|on\s+top|also|too|again|besides|other|together|as\s+well|both\s+loads|taken|takes?\s+(?:off|away)|off|away|lost|los(?:e|es|ing|s)|less|thinner|thinned|deeper|gone|worn|wear|corro\w+|remov\w+|cut|machined|ground|gap|shim|down|remains?|left)\b|\+", re.I)
_MENTION = re.compile(_NAMED.pattern + r"|(?i:(?<!margin of )(?<!margins of )\bsafety\b|(?<!concentration )(?<!relief )(?<!intensity )(?<!of )\bfactors?\b|\bknock-?downs?\b|(?<!edge )(?<!end )(?<!side )\b(?:margins?|reserves?)\b|\b(?:several|many|a\s+few)[\s-]*(?:times|fold)\b)")
_POSITIVE = re.compile(r"^\W*(?:is|are|has|have|does\s+it\s+have)\b|\b(?:positive|any|no)\s+(?:margin|reserve)|\b(?:margin|reserve)s?\s+(?:is\s+|stays?\s+|be\s+)*positive", re.I)  # asked for, or met by an answer that holds
_ASKED = re.compile(r"\b(?:what|which|how)\b|\b(?:give|find|get|show|tell|report|calculate|compute|determine|work\s+out)\b.*\b(?:the|its)\s+(?:\w+\s+)?(?:safety|factor|FoS|FS|SF|RF)\b", re.I)


_FACTOR_NEXT = re.compile(rf"(?:{_NAMED.pattern}|(?i:\b(?:factors?|margins?|safety|reserve))\b)(?i:\s*(?:of|is|=|:|at|to\s+be|as|above|over|under|about|at\s+least))*\s*$")
_NAMES_A_LIST = re.compile(r"\b(?:pitch|width|distances?|margins?|spacings?|thickness(?:es)?|diameters?|sizes?|plates?|sheets?)\s*(?:of|is|are|=|:|at)?\s*$", re.I)  # "a pitch and an end distance of 60 and 30 mm"
_THE_PLATES = {"members.all", "members.outer", "members.inner"}


@dataclass
class _Use:
    """One number a plan states, or one in a working of its."""
    path: str
    quantity: str
    value: float
    bare: float
    worked: bool = False
    lowers: bool = False  # a bare number of a working that comes to less than a load in it
    group: tuple[int, int] | None = None  # the step and the option it is a value to try of; None where it is the joint's own
    places: list[Written] = field(default_factory=list)


def _numbers_said(sentence: str) -> list[Written]:
    """Every number of a sentence with where it stands: figures with their unit or none, fractions, percentages, and numbers in words. Names with a number in
    them (an alloy, a thread, a layup) are none, and neither is 0. 1 and 100 % are: a margin of 1 is a factor of 2, and 100 % more is twice the load."""
    taken = [(m.start(), m.end()) for m in _NAMES.finditer(sentence)]
    listed = [m for m in re.finditer(r"(?:^|\s)\(?(\d)\)(?=\s)", sentence)]
    if len(listed) > 1 and [int(m[1]) for m in listed] == list(range(1, len(listed) + 1)):
        taken += [(m.start(), m.end()) for m in listed]
    free = lambda start, stop: not any(a < stop and start < b for a, b in taken)  # noqa: E731
    out: list[Written] = []

    def add(w: Written) -> None:
        taken.append((w.start, w.stop))
        if w.bare and not (w.bare == 1 and re.search(r"\d\s*(?::|to)\s*$", sentence[:w.start])):  # "1.5:1" is 1.5
            out.append(w)

    for m in _THREAD.finditer(sentence):
        add(Written(m.start(), m.end(), "length", float(m[1]), float(m[1])))
    for m in re.finditer(rf"(\d+)?\s?([{''.join(_VULGAR)}])", sentence):
        value = float(m[1] or 0) + _VULGAR[m[2]]
        unit = _UNIT.match(sentence, m.end())
        quantity, measure = _measured(unit[1], value) if unit else ("", value)
        add(Written(m.start(), unit.end() if unit else m.end(), quantity, measure, value))
    for m in _WORDED.finditer(sentence):
        if free(m.start(), m.end()):
            value = _WORDS[re.sub(r"[\s-]+", " ", m[1].lower())]
            add(Written(m.start(), m.end(), "share" if m.end() > m.end(1) else "", value, value))
    for m in _ONE_SAID.finditer(sentence):
        if free(m.start(1), m.end(1)):
            add(Written(m.start(1), m.end(1), "", 1.0, 1.0))

    def digits(m: re.Match[str]) -> None:
        start = m.start() if m[1] and "/" in m[2] else m.start(2)
        if free(start, m.end()):
            value = _plain(sentence[start:m.end()])
            unit = _UNIT.match(sentence, m.end())
            quantity, measure = _measured(unit[1], value) if unit else ("", value)
            add(Written(start, unit.end() if unit else m.end(), quantity, measure, value))

    for m in _DIGITS.finditer(sentence):  # "2/3", "1 1/2"
        if "/" in m[2]:
            digits(m)
    for w in written_in(sentence):
        if free(w.start, w.stop):
            first = _NUMBER.match(sentence, w.start)
            add(Written(w.start, first.end(), "", w.bare, w.bare) if first and w.quantity == "length" and _NO_INCH.match(sentence[first.end():]) else w)
    for m in _DIGITS.finditer(sentence):  # what is written close to a letter: "x1.5", "1.5P"
        digits(m)
    return sorted(out, key=lambda w: w.start)


def _uses(raw: Iterable[dict[str, Any]], kept: Iterable[dict[str, Any]]) -> list[_Use]:
    """The numbers a plan states, as the model wrote them (`raw`), each one of a working too; and those of the entries the server put beside them (`kept`)."""
    out: list[_Use] = []
    for entry in raw:
        path, text, unit = str(entry.get("path") or ""), str(entry.get("value") or "").strip(), str(entry.get("unit") or "").strip()
        if text.startswith("="):
            text = re.sub(r"(?<=[A-Za-z)%\s])/\s*(?=[\d(])|(?<=\d)/(?=\d*\.\d)", " ÷ ", text)  # a division, and not a fraction or a unit
            given = next((_of({"value": e["value"], "unit": e.get("unit")}) for e in kept if str(e["path"]) == path), None)
            said = [w for w in _numbers_said(text[1:]) if text[1:][:w.start].rstrip()[-1:] != "^"]
            down = given is not None and any(w.quantity == given[0] and w.quantity and w.value > given[1] * (1 + _NEAR) for w in said)
            out += [_Use(path, w.quantity, w.value, w.bare, True, down and w.quantity in ("", "share")) for w in said]
            continue
        said = _numbers_said(f"{text} {unit}".strip())
        out += [_Use(path, w.quantity, w.value, w.bare, group=entry.get("group")) for w in said]
    stated = {str(entry.get("path")) for entry in raw}
    for entry in kept:
        if str(entry["path"]) not in stated and (given := _of(entry)):
            out.append(_Use(str(entry["path"]), given[0], given[1], float(entry["value"])))
    return out


def _is_said(use: _Use, place: Written, sentence: str) -> bool:
    if use.path == "safety.factor":
        return use.quantity == place.quantity == "share" and _alike(use.bare, place.bare) or any(_alike(f, use.bare) for f in _as_factors(place, sentence))
    return use.quantity == place.quantity and _alike(use.value, place.value) or place.quantity == "share" and not use.quantity and _alike(use.bare, place.bare / 100)


def left_over(sentence: str, raw: Sequence[dict[str, Any]], kept: Sequence[dict[str, Any]], held: Any = None, factor: float | None = None, tried: str | None = None) -> list[tuple[Written, str]]:
    """What of a message no step uses, each with the server's reason (ADR-0236 amendment 7): no answer says that a load is carried beside any of it. Every number has to be used up,
    by its place, by one value the plan states from it. What the number may mean is not asked, so no list of names is behind it: `NO_FACTOR` is a number that may be
    a factor, `NOT_USED` a value with a unit, `HELD_ALREADY` one the joint holds, which accounts for nothing: the message may give it anew. A factor of safety
    named with no number is left too, unless one is counted (`factor`). `raw`: the entries of the plan's steps as the model wrote them, `group` on a value to try, its step and its option; `kept`: as they stand;
    `tried`: a factor of safety the model stated on its first try and not on this one."""
    places, uses = _numbers_said(sentence), _uses(raw, kept)
    shear = next((str(entry.get("value")).lower() for entry in kept if entry.get("path") == "shear"), str((held or {}).get("shear")).lower())
    plates = {"single": (1, 2), "double": (1, 2, 3)}.get(shear, (2, 3))  # how many plates there are is no value of a joint, but the number has to be the joint's own
    places = [p for p in places if p.quantity or p.bare not in plates or not _PLATES_COUNTED.match(sentence[p.stop:])]
    places = [p for p in places if p.quantity or not _labelled(sentence, p, plates)]
    after = {w.start: sentence[w.stop:] for w in places}
    placed: dict[int, _Use] = {}

    def in_list(first: Written, later: Written) -> bool:
        """Whether a bare number opens a list with its unit at the end, "6, 8 or 10 mm", that the later number stands in."""
        listed = None if first.quantity else _LIST_ON.match(after[first.start])
        return bool(listed) and first.stop <= later.start < first.stop + listed.end()

    def listed_with(use: _Use, v: _Use) -> bool:
        """Whether two values may stand in one list: values of one part or one size of two parts, where they are the joint's own; and values to try, of one option or for one input."""
        if v is use or v.worked or v.quantity != use.quantity or (use.group and use.group[0]) != (v.group and v.group[0]):
            return False
        if use.group is not None:
            return v.group == use.group or v.path == use.path
        (owner, key), (other, its_key) = (re.sub(r"^rows\.\w+\.", "layout.", one.path).rpartition(".")[::2] for one in (use, v))  # the rows' spacing is a size of the layout
        return owner == other or key == its_key or {owner, other} <= _THE_PLATES and "members.all" in (owner, other)

    def in_its_list(use: _Use, place: Written) -> bool:
        """Whether a number stands in a list a value belongs to, by the other numbers of the list: "450, 900 and 300 MPa" is one plate's three strengths, and in "a factor of 2, 4 bolts of 7 mm" the 2 is no second thickness."""
        mates = [v for v in uses if listed_with(use, v)]
        if any(placed.get(q.start) in mates or place.quantity and any(_alike(q.bare, v.bare) for v in mates) for q in places if in_list(q, place)):  # not the first: "inner plates of 4, 6 or 10 mm" beside a 10 mm bolt
            return True
        rest = [] if place.quantity else [q for q in places if in_list(place, q)]
        others = [v for v in mates if v.path != use.path or not _alike(v.bare, use.bare)]
        if not rest or not all(any(_alike(q.bare, v.bare) for v in others) for q in rest):
            return False
        # one size after a number is too little to go by, "2, 60 mm wide", where the list is not of sizes to try, of one size for two parts, or named before it
        return use.group is not None or use.quantity == "stress" or len(rest) > 1 or any(q in rest and _alike(v.value, use.value) for v in others for q in v.places) or bool(_NAMES_A_LIST.search(sentence[:place.start]))

    def shares(use: _Use, place: Written) -> bool:
        """Whether a value has its place already, as one that another path is stated from too: "two 2 mm plates" is the thickness of both, and "packing of 2 mm" of neither."""
        if use.worked or not use.quantity:
            return False
        if not place.quantity and _FACTOR_NEXT.search(sentence[:place.start]):
            return True  # "a factor of 3, 3 or 4 mm plates": the first is no thickness
        same = [v for v in uses if v is not use and not v.worked and v.quantity == use.quantity and _alike(v.value, use.value)]
        if not any(v.places for v in same) or any(in_its_list(v, place) for v in (use, *same)):  # which of two equal values stands where makes no difference
            return False
        if not place.quantity:
            return True
        words, key = sentence[max(0, place.start - 40):place.start] + " | " + after[place.start], use.path.rpartition(".")[2]
        near = _clause(sentence, place)
        return key == "hole_diameter" and not re.search(r"\bholes?\b", near.text or words, re.I) or key == "thickness" and not (_PLATE_NAMED.search(near.text) or re.search(r"\bthick", near.text, re.I))

    def take(match) -> None:
        for place in places:
            counts = not place.quantity and _is_count(sentence, place)
            if place.start not in placed and (use := next((u for u in uses if not u.places and (counts or u.worked or u.path not in ("rows.count", "rows.all.bolts")) and match(u, place) and not shares(u, place)), None)):
                use.places.append(place)
                placed[place.start] = use

    take(lambda u, p: _is_said(u, p, sentence))
    # a list with its unit at the end, "440, 800 and 260 MPa", and values whose unit is said once for all of them
    take(lambda u, p: not p.quantity and bool(u.quantity) and u.path != "safety.factor" and bool(_LIST_ON.match(after[p.start])) and _alike(u.bare, p.bare))
    take(lambda u, p: (not p.quantity or not u.quantity) and u.path != "safety.factor" and _alike(u.bare, p.bare) and not (p.quantity == "share"))
    take(lambda u, p: u.worked and not u.quantity and not p.quantity and 0 < p.bare < 1 and _alike(u.bare * p.bare, 1))  # "a quarter of 128 mm" as 128 mm / 4

    for start, use in list(placed.items()):  # a bare number of the message may raise a load and never lower it: "40 kN / 1.5" is no 40 kN with 1.5 on it
        if use.path.startswith("applied.") and use.lowers and not _SHARED_OUT.match(after[start]):
            del placed[start]
    for p in places:  # "a second load of 25 kN" beside the 25 kN there is: one load stated is not both
        if p.start in placed and p.quantity in ("force", "line") and not placed[p.start].worked and placed[p.start].path.startswith("applied.") and _ONE_MORE.search(sentence[:p.start]):
            del placed[p.start]
    stated = {str(entry.get("path")): entry.get("value") for entry in kept}
    was = [row for row in (held or {}).get("rows") or [] if isinstance(row, dict)]
    rows = stated.get("rows.count") or len(was) or None
    across = stated.get("rows.all.bolts") or (was[0].get("bolts") if was else None)
    rows, across = (n if isinstance(n, int) else None for n in (rows, across))
    of_bolts = [n for n in (across, rows and across and rows * across) if n]
    before_held = _held_numbers(held)
    texts = " ".join(str(entry.get("value")) for entry in kept if isinstance(entry.get("value"), str)).lower()  # words and names, never a number

    def accounted(p: Written) -> bool:
        head, tail, word = sentence[:p.start], after[p.start], sentence[p.start:p.stop].lower()
        again = [q for q in places if q.start in placed and q.quantity == p.quantity and _alike(q.value, p.value)]  # the same value, used where it was written before
        if not p.quantity:
            if word in ("double", "twin") and _OF_SHEAR.match(tail) or word == "half" and re.search(r"\bhalf\b", texts) or word[:1].isdigit() and len(word) > 3 and re.search(rf"(?<![\w.,]){re.escape(word)}(?![\w]|[.,]\d)", texts):
                return True
            if (noun := _COUNTED.match(tail)) or _BOLTS_COUNTED.match(tail):  # it counts bolts or rows, and the joint has as many
                return any(_alike(p.bare, n) for n in ([rows] if noun and re.search(r"row", noun[0], re.I) else of_bolts) if n)
            return bool(_KTE.search(head)) and (p.bare == 1 or any(_KTE.search(sentence[:q.start]) for q in again))
        if _WAS.search(head) and any(q == p.quantity and _alike(n, p.value) for q, n in before_held):
            return True
        part = next((m for m in _PARTS.finditer(sentence) if m.start() <= p.start < m.end()), None)
        if not again or part and _MORE.search(part[0]):
            return False
        if p.quantity in ("force", "line"):
            said = sentence[part.start():p.start] if part else ""
            return bool(part) and not _FROM_ELSEWHERE.search(part[0]) and bool(_THE_LOAD.match(said) and _IS_KNOWN_AS.match(sentence[p.stop:part.end()]) or sentence[part.end():part.end() + 1] == "?" and _HELD_UP.match(said) and _ASKED_OF.match(sentence[p.stop:part.end()]))
        for q in again:  # said again of the same thing
            if re.search(r"\bthe\s+$", head, re.I) and re.match(r"\s+one\b", tail, re.I) or len(named := _said_to_be(sentence, p)) == 1 and named & _TAKES.get(placed[q.start].path.rpartition(".")[2], set()) \
                    or _things(sentence, q) & _things(sentence, p) or placed[q.start].path.startswith("members.all.") and _PLATE_NAMED.search(_clause(sentence, p).text):
                return True
        return False

    out = []
    for p in places:
        if p.start in placed or accounted(p):
            continue
        near = "" if p.quantity not in ("", "share") else NO_FACTOR if p.quantity == "share" or p.bare <= 20 else ""
        out.append((p, near or (HELD_ALREADY if any(q == p.quantity and _alike(n, p.value) for q, n in before_held) else NOT_USED)))
    for part in _PARTS.finditer(sentence):
        inside = [p for p in places if part.start() <= p.start < part.end()]
        m = _MENTION.search(part[0])
        if not m or any(o[0] in inside and o[1] == NO_FACTOR for o in out) or any(p.start in placed and p.quantity in ("", "share") for p in inside) or _ASKED.search(part[0]):
            continue
        if re.match(r"margin|reserve", m[0], re.I) and (_POSITIVE.search(part[0]) or factor is not None):
            continue
        if factor is not None and (_NAMED.search(part[0]) or re.search(r"\bsafety\b", part[0], re.I) or factor == 1):
            continue
        out.append((Written(part.start() + m.start(), part.start() + m.end(), "", 0.0, 0.0), NO_FACTOR))
    if not any(entry.get("worked") for entry in kept):  # "halve the strength" writes no number, and is said once where its part is said already
        out += [(Written(m.start(), m.end(), "", 0.5, 0.5), NOT_USED) for m in _HALVED.finditer(sentence) if not any(part.start() <= m.start() < part.end() and any(part.start() <= o.start < part.end() for o, _ in out) for part in _PARTS.finditer(sentence))]
    if tried and not any(u.path == "safety.factor" for u in uses) and not any(reason == NO_FACTOR for _, reason in out):
        out.append((_tried_at(sentence, tried), NO_FACTOR))
    return out


_HALVED = re.compile(r"(?<!two )(?<!the )(?<!both )\bhalv(?:e|es|ed|ing)\b", re.I)
_SHARED_OUT = re.compile(r"^\s+(?:of\s+(?:the\s+|that\s+|its\s+)?(?:(?:load|force|pull|that)\b(?!\s+(?:it|at|that|which|to|of)\b)|\d)|(?!times\b)[a-z]+s\s+(?:share|carry|take|split)\b)", re.I)  # "half of the load", "two brackets share"
_ONE_MORE = re.compile(r"\b(?:second|another|further|additional|extra|plus(?:\s+an?)?)\s+(?:load\s+|force\s+|pull\s+)?(?:of\s+)?$", re.I)
_COUNT_BEFORE = re.compile(rf"\b(?:rows?|lines?|columns?|files?|{_BOLT}|holes?)\s*(?:each\s+)?(?:of|:|=|is|are|has|have|with|x|×|by)?\s*$|\d\s*(?:x|×|by)\s*$|\b(?:how\s+many|count|number)\b[^.;?!]*$", re.I)
_COUNT_AFTER = re.compile(rf"^[\s-]*(?:(?:{_JOINING}\s+)?(?:per|in|to|across|along|down|wide|deep)\s+(?:(?:a|an|the|each|every)\s+)?(?:rows?|lines?|width|plates?|joint|load|column)\b|across\b|abreast\b|(?:x|×|by)\s*\d)", re.I)


def _is_count(sentence: str, place: Written) -> bool:
    """Whether the words beside a number say it counts bolts or rows: the "1" of one bolt is not the 1 of "a margin of 1"."""
    head, tail = sentence[:place.start], sentence[place.stop:]
    return bool(_COUNTED.match(tail) or _BOLTS_COUNTED.match(tail) or _COUNT_AFTER.match(tail) or _COUNT_BEFORE.search(head))


_LABEL = re.compile(r"\b(plate|sheet|strap|member|laminate)\s+(\d)(?=\s*(?:is|has|takes?|and|carries|[,:=)]))", re.I)


def _labelled(sentence: str, place: Written, plates: Iterable[int]) -> bool:
    """Whether a number only tells one plate from the other: "plate 1 is 5 mm and plate 2 is 4 mm", every plate of them numbered."""
    labels = [m for m in _LABEL.finditer(sentence)]
    return any(m.start(2) == place.start for m in labels) and {int(m[2]) for m in labels} in ({1, 2}, {1, 2, 3}) and max(int(m[2]) for m in labels) in plates


_THING = re.compile(r"\b(?:bolt|fastener|rivet|pin|screw|hole|plate|sheet|skin|strap|patch|cover|lug|wid|pitch|apart|edge|end|bearing|shear|tension|thick)", re.I)


def _things(sentence: str, place: Written) -> set[str]:
    """What a number is said of: the parts and sizes named after it in its clause, up to the next number, or else before it."""
    clause = _clause(sentence, place)
    after, before = re.split(r"\d", clause.after)[0], re.split(r"\d", clause.before)[-1]
    return {m[0].lower() for m in _THING.finditer(after)} or {m[0].lower() for m in _THING.finditer(before)}


def _held_numbers(held: Any) -> list[tuple[str, float]]:
    """Every number a joint holds, as a quantity and its base value; `held` is the joint as the model is shown it."""
    if isinstance(held, dict):
        return [n for value in held.values() for n in _held_numbers(value)]
    if isinstance(held, (list, tuple)):
        return [n for value in held for n in _held_numbers(value)]
    if isinstance(held, str):
        return [(w.quantity, w.value) for w in written_in(held)]
    return [("", float(held))] if isinstance(held, (int, float)) and not isinstance(held, bool) else []


def _tried_at(sentence: str, tried: str) -> Written:
    """Where the number stands that the model took for a factor of safety, or the last part of the sentence that is no question."""
    if place := next((w for w in _numbers_said(sentence) if tried.strip().startswith(f"{w.bare:g}")), None):
        return place
    parts = [p for p in _PARTS.finditer(sentence) if p[0].strip()]
    part = parts[-2] if len(parts) > 1 else parts[-1]
    return Written(part.start() + len(part[0]) - len(part[0].lstrip()), part.end(), "", 0.0, 0.0)


_PUT_OFF = re.compile(r"\b(?:reduc\w*|lower\w*|los(?:es?|t|ing)|derat\w*|divid\w*|knock\w*|weak\w*|degrad\w*|cut|keeps?|kept|remain\w*|down|off|left)\b", re.I)


# The words a factor of safety of the whole joint is asked for in. Any other beside its name ("material", "fitting", "heat", "on top", "another", "the bolts have") may make it one of a part or a second one.
_OF_THE_JOINT = frozenset("""a an the our your my this that it its of with to for and or at by on against as so then now still if is are be have must should shall can could would will may does do what which how much we i you us me
    please include use using used want need needs apply take keep hold holds carry carries give find show check calculate say ask asks company rules policy minimum min maximum max least required desired design overall total global usual standard normal general
    load loads force pull joint connection whole given applied working limit ultimate first failure fail fails safely safe safety margin margins reserve reserves n kn lb lbf kip kips per percent cent one two three four five half quarter quarters point""".split())


def _of_the_joint(part: str) -> bool:
    """Whether the words name a factor of safety, or a margin, and nothing but the joint or its load that it could be of."""
    words = re.findall(r"[a-z]+", _NAMED.sub(" ", part).lower())
    return bool(_NAMED.search(part) or re.search(r"\bsafety\b|\bmargins?\b|\breserves?\b", part, re.I)) and all(word in _OF_THE_JOINT for word in words)


def _settled_by(sentence: str, place: Written, part: str, counted: bool) -> str | float | None:
    """What a later message may state that settles a number no step uses: that very factor of safety, where the words name one for the joint or may mean one ("we want 1.5 on it") and no factor
    is named or `counted` beside it; "factor", any one, for a margin with no number; None, only the whole joint anew, for all else. Another factor settles neither, as the words that say what
    this one is of may stand in another sentence, and "reduced by 20 %" is no factor on the load: the strength would stay as high as it was."""
    comes_to, named = _as_factors(place, sentence) if place.stop > place.start and place.bare else [], _of_safety(sentence)
    if not place.bare:
        return "factor" if not counted and not named and _of_the_joint(part) else None
    if not comes_to or min(comes_to) < 1:
        return None
    if any(place.start == w.start for w in named):
        return round(comes_to[0], 9) if not counted and len({w.bare for w in named}) == 1 and _of_the_joint(part) else None
    return None if counted or named or len(comes_to) > 1 or _OF_STRENGTH.search(part) or _PUT_OFF.search(part) else round(comes_to[0], 9)


def said_left(sentence: str, left: list[tuple[Written, str]], listed: Iterable[str], counted: bool = False) -> list[dict[str, Any]]:
    """The words shown for what is left over, once each; what the plan has already said to be unread is not said again, but for a factor, which is always the server's to say."""
    spans, out = _spans(sentence, listed), []
    for place, reason in left:
        if reason != NO_FACTOR and any(a <= place.start < b for a, b in spans):
            continue
        part = next((p[0].strip() for p in _PARTS.finditer(sentence) if p.start() <= place.start < p.end()), "")
        quote = part if reason == NO_FACTOR and 0 < len(part.split()) <= _SHOWN_WORDS else _quoted(sentence, place.start, place.stop)
        said = {"quote": quote, "reason": reason} | ({"settled_by": by} if reason == NO_FACTOR and (by := _settled_by(sentence, place, part, counted)) else {})
        if said not in out:  # one part may leave out a factor and a value: each is settled in its own way
            out.append(said)
    return out


__all__ = ["HELD_ALREADY", "NOT_USED", "NO_FACTOR", "PUSH_ASKED", "SIDE_ASKED", "factor_written", "left_over", "misread", "not_worked", "said_left", "sets_a_factor", "which_strength", "written_in"]
