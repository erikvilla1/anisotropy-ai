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
from bisect import bisect_right
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from .message_text import REACH, Taken, ends_at, found_in, last_end, next_start, span_at
from .numbers_read import metric_threads
from .planner_kinds import rows_listed
from .proposals import TEXTS_KEPT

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
        return ("line", number * _FORCE[force] / _LENGTH[length]) if force in _FORCE and length in _LENGTH else ("", number)  # "30 kgf/mm": no unit read here
    for quantity, table in (("length", _LENGTH), ("force", _FORCE), ("stress", _STRESS)):
        if named in table:
            return quantity, number * table[named]
    if re.fullmatch(r"(?:[x×]?d|(?:bolt|fastener|hole)?diameters?)", named):
        return "diameters", number
    return {"%": "share"}.get(named, "other"), number


def written_in(text: str) -> list[Written]:
    """Every number a text writes, in order. Milli and mega are told by their capital: "5 mm" and "5 MN"."""
    return list(_written_in(text))


@lru_cache(maxsize=TEXTS_KEPT)
def _written_in(text: str) -> tuple[Written, ...]:
    found: list[Written] = []
    for m in _NUMBER.finditer(text):
        if found and m.start() < found[-1].stop:
            continue  # the 2 of "N/mm ^ 2"
        number = float(m[1].replace(",", "")) * 10.0 ** int(m[2] or m[3] or 0)
        unit = _UNIT.match(text, m.end())
        quantity, value = _measured(unit[1], number) if unit else ("", number)
        found.append(Written(m.start(), unit.end() if unit else m.end(), quantity, value, number))
    return tuple(found)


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
    start = last_end(_CLAUSE, sentence, place.start)
    stop = next_start(_CLAUSE, sentence, place.stop)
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
    "in tension": re.compile(r"^\s*(?:in\s+|of\s+)?(?:ultimate\s+|net\s+|plain\s+)?(?:tension|tensile)\b", re.I),
    "in bearing": re.compile(r"^\s*(?:in\s+|of\s+)?(?:ultimate\s+)?bearing\b", re.I),
    "in shear": re.compile(r"^\s*(?:in\s+|of\s+)?(?:ultimate\s+|in-plane\s+|single\s+|double\s+)?shear\b", re.I),
    "in compression": re.compile(r"^\s*(?:in\s+|of\s+)?compressi(?:on|ve)\b", re.I),
    "a thickness": re.compile(r"^[\s-]*thick\b", re.I),
    "the distance to an end or a side": re.compile(r"^\s*(?:(?:in\s+)?from|to|behind|past)\s[^,;.]{0,40}?\b(?:ends?|edges?)\b", re.I),
    "the spacing between the rows": re.compile(r"^\s*(?:apart\s+)?(?:between|from)\s+(?:the\s+)?rows?\b|^\s*(?:apart\s+)?(?:row\s+to\s+row|row\s+spacing|along\s+the\s+load)\b", re.I),
    "the spacing across the load": re.compile(r"^\s*(?:apart\s+)?across\b(?!\s+(?:flats|corners))|^\s*pitch\b", re.I),
    "a width": re.compile(r"^[\s-]*wide\b", re.I),
}
_ROWS_APART = re.compile(r"\brows\b(?:\s+(?:are|spaced|set|at|placed|lie|sit))*\s*$", re.I)
_LISTED = re.compile(r"\b(?:tension|tensile|bearing|shear|compression)\b[\s,/]*(?:and\s+)?(?:\w+\s+)?\b(?:tension|tensile|bearing|shear|compression)\b", re.I)
# Which of those words a path takes; a path that is not here is held to none of them.
_TAKES = {"tension_strength": {"in tension"}, "bearing_strength": {"in bearing"}, "shear_strength": {"in shear"}, "modulus": {"in tension"},
          "thickness": {"a thickness"}, "half_thickness": {"a thickness"}, "pitch": {"the spacing across the load", "a width"}, "spacing": {"the spacing between the rows"},
          "edge_distance": {"the distance to an end or a side"}, "side_distance": {"the distance to an end or a side"}, "width": {"a width"}}
_PATH_SAID = {"tension_strength": "a strength in tension", "bearing_strength": "a bearing strength", "shear_strength": "a shear strength", "modulus": "a modulus", "thickness": "a thickness",
              "half_thickness": "half a thickness", "pitch": "the spacing across the load", "spacing": "the spacing between the rows", "edge_distance": "the distance to the plate's end",
              "side_distance": "the distance to the plate's side", "width": "the joint's width"}


# a pitch said to run with the load is the rows' spacing: "a pitch of 40 mm in the load direction", "a 40 mm pitch, along the load"
_WITH_LOAD = r"(?:along|parallel\s+(?:to|with)|in\s+line\s+with|in\s+the\s+(?:direction|line)\s+of)\s+(?:the\s+)?(?:\w+\s+)?(?:load\w*|pull|force|tension)\b|\bin\s+(?:the\s+)?(?:load(?:ing)?|pull(?:ing)?|force|tension)(?:['’]s)?\s+direction\b|\blengthwise\b"
_PITCH_WITH_LOAD = re.compile(rf"\b(?:axial|streamwise|load(?:ing)?[\s-]direction)\s+(?:bolt\s+)?pitch\b|\b{_WITH_LOAD}", re.I)
_PITCH_WITH_LOAD_NEXT = re.compile(rf"[^,;.\d]{{0,30}},?\s*(?:and\s+)?(?:(?:that\s+is|which\s+(?:is|runs)|measured|taken|running|set)\s+)?(?:{_WITH_LOAD})", re.I)


@lru_cache(maxsize=TEXTS_KEPT)
def _said_to_be(sentence: str, place: Written) -> set[str]:
    """What the words right beside a number say it is; empty where they say nothing, or where they are those of a list of several values."""
    clause = _clause(sentence, place)
    before = {name for name, pattern in _BEFORE.items() if ends_at(pattern, clause.before, len(clause.before))}
    after = {name for name, pattern in _AFTER.items() if pattern.search(clause.after)}
    if "the spacing across the load" in before | after or re.search(r"\bpitch\b", clause.before, re.I) and _PITCH_WITH_LOAD.search(clause.text):
        across = {"the spacing across the load"}
        if _PITCH_WITH_LOAD.search(clause.text) or _PITCH_WITH_LOAD_NEXT.match(sentence, place.stop):
            before, after = before - across | {"the spacing between the rows"}, after - across
        elif re.search(r"\brows?\b|\balong\b|\bboth\b|\beach\s+way", clause.text, re.I):  # "rows at 25 mm pitch"
            before, after = before - across, after - across
    if ends_at(_ROWS_APART, clause.before, len(clause.before)) and re.match(r"\s*apart\b(?!\s+(?:both|each|in\s+both))", clause.after, re.I):
        after = after | {"the spacing between the rows"}
    if _LISTED.search(sentence[max(0, place.start - 60):place.start]) and before & {"in tension", "in bearing", "in shear", "in compression"}:
        before = set()  # "strengths in tension, bearing and shear of 440, 800 and 260 MPa"
    return after or before if len(after or before) < 2 else set()


def _exchanged(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[str]:
    """The values stated under one path while every place that writes them says they are another thing, which no step states."""
    reasons = []
    placed = [(entry, str(entry["path"]).rpartition(".")[2], _places(entry, written)) for entry in entries]
    for entry, key, places in placed:
        if key not in _TAKES or not places:
            continue
        said = [_said_to_be(sentence, place) for place in places]
        if any(not words or words & _TAKES[key] for words in said):
            continue
        named = sorted(set().union(*said))
        if any(other is not entry and _TAKES.get(at, set()) & set(named) and (_of(other) or ("", 0))[0] == _of(entry)[0] and _alike(_of(other)[1], _of(entry)[1])
               for other, at, _ in placed if _of(other)):
            continue  # one value the sentence gives for the two of them, or sets one equal to
        reasons.append(f"{_shown(entry)} is written as {' and '.join(named)}, not as {_PATH_SAID[key]} ({entry['path']})")
    return reasons


# Which of the two a distance to the plate's rim is said to be. "Edge" alone is either, and never settles how wide a joint is (ADR-0236 amendment 14).
_TO_A_SIDE = re.compile(r"\b(?:sides?|sideways|lateral(?:ly)?|transverse(?:ly)?|(?:across|perpendicular\s+to|normal\s+to|square\s+to|at\s+right\s+angles\s+to|transverse\s+to)\s+(?:the\s+)?(?:load|pull|force|loading|direction)\w*|(?:left|right)(?:[\s-]+hand)?\s+edges?)\b", re.I)
_TO_AN_END = re.compile(r"\b(?:ends?|behind|past|longitudinal(?:ly)?|e\s*=|(?:along|in\s+line\s+with|in\s+the\s+direction\s+of|parallel\s+to|in|toward?s?)\s+(?:the\s+)?(?:load|pull|force|loading)\w*(?:\s+direction)?)(?!\w)", re.I)
_TO_BOTH = re.compile(r"\b(?:ends?\s*(?:,|and|or|&)\s*(?:the\s+|to\s+the\s+|from\s+the\s+)*sides?|sides?\s*(?:,|and|or|&)\s*(?:the\s+|to\s+the\s+|from\s+the\s+)*ends?)\b(?=\s*(?:$|[.,;:)]|of\b|and\b))|\ball\s+(?:round|around|(?:the\s+)?edges|four\s+(?:sides|edges))\b|\b(?:every|each|any)\s+edge\b", re.I)
_RIM = re.compile(r"\b(?:edges?|rims?|ends?|sides?|borders?|margins?)\b", re.I)


def _rim_said(sentence: str, place: Written) -> str:
    """ "side", "end", "both", or "" where the words of a number do not tell which of the plate's rims it is to."""
    stop = re.search(r"[;?!\n]|\.(?!\d)|\d", sentence[place.stop:])
    if _TO_BOTH.search(sentence[place.stop:place.stop + stop.start() if stop else len(sentence)]):
        return "both"
    clause = _clause(sentence, place)
    near = [re.split(r"\d", clause.after)[0], re.split(r"\d", clause.before)[-1]]
    for words in near if _RIM.search(near[0]) or _TO_A_SIDE.search(near[0]) or _TO_AN_END.search(near[0]) else near[1:]:
        side, end = _TO_A_SIDE.search(words), _TO_AN_END.search(words)
        if side or end:
            return "" if side and end else "side" if side else "end"
    return ""


def _rim_answered(sentence: str, place: Written) -> str:
    """What a later part of the message with no number in it says of the rim, as the answer to the question asked back does: "to the sides"."""
    for part in list(_PARTS.finditer(sentence))[::-1]:
        if part.start() > place.stop and not re.search(r"\d", part[0]) and len(part[0].split()) <= 14 and not re.search(r"\b(?:bolts?|both\s+sides\s+of|side\s+plates?)\b", part[0], re.I):
            side, end = _TO_A_SIDE.search(part[0]), _TO_AN_END.search(part[0])
            if bool(side) != bool(end):
                return "side" if side else "end"
    return ""


def _rim_places(entry: dict[str, Any], sentence: str, written: list[Written]) -> list[Written]:
    """Where the sentence writes a distance, or the numbers it is worked from that are said to be one to a rim."""
    if not entry.get("worked"):
        return _places(entry, written)
    used = [w for w in written_in(str(entry["worked"]).split("=")[0]) if w.quantity]
    return [w for w in written if any(w.quantity == u.quantity and _alike(w.value, u.value) for u in used) and _RIM.search(_clause(sentence, w).text)]


def _side_or_end(entries: list[dict[str, Any]], sentence: str, written: list[Written]) -> list[str]:
    """A distance to the plates' end stated as the one to their sides, which widens the joint, or the other way round."""
    reasons = []
    for entry in entries:
        key = str(entry["path"]).rpartition(".")[2]
        if key not in ("side_distance", "edge_distance") or not (places := _rim_places(entry, sentence, written)):
            continue
        said = [_rim_said(sentence, place) or _rim_answered(sentence, place) for place in places]
        other = "end" if key == "side_distance" else "side"
        if all(one == other for one in said):
            reasons.append(f"{_shown(entry)} is written as the distance to the plates' {other}, {'along' if other == 'end' else 'across'} the load, not to their {'side' if other == 'end' else 'end'} ({entry['path']})")
    return reasons


def rim_open(entries: list[dict[str, Any]], sentence: str) -> str | None:
    """The question asked back where a distance stated as the one to the sides is only written as one to an "edge", or beside no word that tells: how wide the joint is hangs on it."""
    entry = next((entry for entry in entries if entry["path"] == "layout.side_distance"), None)
    written = written_in(sentence)
    if entry is None or entry.get("worked") and not (_rim_places(entry, sentence, written)):
        return None
    if any((_rim_said(sentence, place) or _rim_answered(sentence, place)) in ("side", "both") for place in _rim_places(entry, sentence, written)):
        return None
    return f"Is the {_shown(entry)} from the holes to the sides of the plates, across the load, or to their end, along the load?"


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
        bolts, plates = [bool(found_in(_BOLT_NAMED, c)) for c in clauses], [bool(found_in(_PLATE_NAMED, c)) for c in clauses]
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
    holds = bool(ends_at(_KEEPS, sentence, start) or ends_at(_KEEPS, text, 20)) and bool(_HOLDS.search(text))
    wants = any(_WANTS.search(text[:w.start]) and not _COUNTED.match(text[w.stop:]) for w in _numbers_said(text) if w.quantity in ("", "share"))
    return (holds or wants) and len(text.split()) <= 14 and not re.search(r"\?|\b(?:what|which|how|then|also)\b|\band\s+(?!(?:a|the|with|not|no|must|has|should|still|keep|stay)\b)", text, re.I) \
        and any(w.quantity in ("", "share") for w in _numbers_said(text))


def _as_factors(place: Written, sentence: str) -> list[float]:
    """What a number of the sentence comes to as a factor on the load: itself, "150 %", or 1 and what is put on the load or kept as a margin ("50 % more", "200 % more", a
    margin of safety of 0.5). 40 % off a strength is not 40 % on a load, so a percentage is added only where the words beside it say so, and never where they name what is held back."""
    after = sentence[place.stop:]
    margin = ends_at(_MARGIN, sentence, place.start) or _MARGIN_AFTER.match(after)
    if place.quantity == "share":
        plainly = margin or _ADDED.match(after) or ends_at(_ADDED_BEFORE, sentence, place.start)
        if place.bare >= 100:
            return [1 + place.bare / 100] if plainly or _SPARE.match(after) else [place.bare / 100] if place.bare > 100 or _WHOLE.match(after) else []
        added = plainly and not (margin and margin[2]) or _PUT_ON.match(re.sub(r"^\W*(?:safety\s+)?", "", after)) or re.match(r"^\s+safety\b", after, re.I) or ends_at(_PUT_ON_BEFORE, sentence, place.start)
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


def part_of(sentence: str, at: int) -> str:
    """The part of a message a place stands in, from one full stop, question mark or semicolon to the next; "" where it stands on one."""
    spot = span_at(_PARTS, sentence, at)
    return sentence[slice(*spot)] if spot else ""


def named_factors(sentence: str) -> list[Written]:
    """The numbers beside the name of a factor of safety, and not of a load or an impact factor said with it."""
    return list(_named(sentence))


_PARTED = re.compile(r"[;?!,]|\.(?!\d)|\band\b")


@lru_cache(maxsize=TEXTS_KEPT)
def _named(sentence: str) -> tuple[Written, ...]:
    bare, out = [w for w in _numbers_said(sentence) if w.quantity in ("", "share")], []
    stops = [w.stop for w in bare]  # in order, as the numbers are
    for m in _NAMED.finditer(sentence):
        parted = _PARTED.search(sentence, m.end())  # past this no number is the name's own
        right = None
        for w in bare[bisect_right(stops, m.end() - 1):]:
            if parted and w.start >= parted.end():
                break
            if not _PARTED.search(sentence[m.end():w.start]):
                right = w
                break
        near = bisect_right(stops, m.start()) - 1
        left = bare[near] if near >= 0 and not sentence[stops[near]:m.start()].strip(" x×:1-") else None
        out += [left or right] if left or right else []
    return tuple(out)


def factored_values(entries: list[dict[str, Any]], sentence: str, counted: Collection[str] = ()) -> list[str]:
    """A factor of safety worked into a load or a strength: the value is then not the one stated, and the factor may be counted twice. `counted` are the paths whose working is
    already held to the words as one part's load times the number of parts (`load_part.loads`): a factor of 2 is not what doubles the load of each of two straps."""
    stated = [float(entry["value"]) for entry in entries if entry["path"] == "safety.factor"]
    said = _numbers_said(sentence)
    near = [f for w in (said if stated else named_factors(sentence)) for f in _as_factors(w, sentence) if not stated or any(_alike(f, n) for n in stated)]
    # a number written elsewhere too, as a figure or a word, may be a count: "two bolts of 5 kN each, a safety factor of 2"
    words = [number for number, name in ((2, r"\b(?:both|pair|half|halves)\b"), (3, r"\bthirds?\b"), (4, r"\bquarters?\b")) if re.search(name, sentence, re.I)]
    factors = [f for f in near if sum(_alike(f, n) for n in [*(w.bare for w in said), *words]) <= 1]
    return [f"{entry['path']}: {entry['worked']} works the factor of safety into the value: state the value as the sentence writes it, and the factor once, as safety.factor" for entry in entries
            if entry["path"] != "safety.factor" and entry["path"] not in counted and any(not w.quantity and any(_alike(w.bare, f) for f in factors) for w in written_in(str(entry.get("worked") or "").split("=")[0]))]


def misread(entries: list[dict[str, Any]], sentence: str, counted: Collection[str] = ()) -> list[str]:
    """Why the values of a description are not what the sentence says they are, each in words for the model's one more try; empty where nothing speaks
    against them. `counted`: as in `factored_values`."""
    written = written_in(sentence)
    clear = _clear_as_spacing(entries, sentence, written)
    return [*factored_values(entries, sentence, counted), *_whole_or_each(entries, sentence, written), *_hole_as_bolt(entries, sentence, written), *clear,
            *([] if clear else _exchanged(entries, sentence, written) or _side_or_end(entries, sentence, written)), *_wrong_owner(entries, sentence, written), *_shape_said(entries, sentence, written)]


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
_CLAUSE_WORDS = 40
_SHOWN_WORDS = 14  # a clause longer than this is shown by the words nearest its number


def _spans(sentence: str, quotes: Iterable[str]) -> list[tuple[int, int]]:
    return [(at, at + len(quote)) for quote in quotes if quote and (at := sentence.find(quote)) >= 0]


def _quoted(sentence: str, start: int, stop: int) -> str:
    """The clause round a value, in the sentence's own words; the nearest of them where it is long."""
    clause = _clause(sentence, Written(start, stop, "", 0.0, 0.0))
    # no more words on either side are ever shown or decide what is, and a pasted table may be one clause
    before, value, after = clause.before.split()[-_CLAUSE_WORDS:], sentence[start:stop], clause.after.split(None, _CLAUSE_WORDS)[:_CLAUSE_WORDS]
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
_NO_INCH = re.compile(r"^\s?in\s+(?:hand|reserve|shear|bearing|tension|compression|bending|torsion|pure|service|use|operation|flight|all|total|the|every|each|both|any|mind|them|it)\b", re.I)  # "1.5 in hand"
_ONE_MORE = rf"^(?:\s*(?:,\s*(?:and|or)|,|/|and|or|to|by|x|×|-|–|&)\s*{_NUMBER.pattern[len(r'(?<![\w.,/^#])'):]})"
_LIST_ON = re.compile(rf"{_ONE_MORE}+", re.I)
_LISTED_ON = re.compile(_ONE_MORE, re.I)  # whether a list goes on at all, for which its next number is enough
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


@dataclass
class _Use:
    """One number a plan states, or one in a working of its."""
    path: str
    quantity: str
    value: float
    bare: float
    worked: bool = False
    lowers: bool = False  # a bare number of a working that comes to less than a load in it
    places: list[Written] = field(default_factory=list)


_ONE_TO = re.compile(r"\d\s*(?::|to)\s*$")


def _numbers_said(sentence: str) -> list[Written]:
    """Every number of a sentence with where it stands: figures with their unit or none, fractions, percentages, and numbers in words. Names with a number in
    them (an alloy, a thread, a layup) are none, and neither is 0. 1 and 100 % are: a margin of 1 is a factor of 2, and 100 % more is twice the load."""
    return list(_numbers_of(sentence))


@lru_cache(maxsize=TEXTS_KEPT)
def _numbers_of(sentence: str) -> tuple[Written, ...]:
    taken = Taken(sentence, (m.span() for m in _NAMES.finditer(sentence)))
    listed = [m for m in re.finditer(r"(?:^|\s)\(?(\d)\)(?=\s)", sentence)]
    if len(listed) > 1 and [int(m[1]) for m in listed] == list(range(1, len(listed) + 1)):
        for m in listed:
            taken.add(*m.span())
    free = taken.free
    out: list[Written] = []

    def add(w: Written) -> None:
        taken.add(w.start, w.stop)
        if w.bare and not (w.bare == 1 and ends_at(_ONE_TO, sentence, w.start)):  # "1.5:1" is 1.5
            out.append(w)

    for m in _THREAD.finditer(sentence):
        add(Written(m.start(), m.end(), "length", float(m[1]), float(m[1])))
    for m in re.finditer(rf"(?:(?<!\d)(\d++))?\s?([{''.join(_VULGAR)}])", sentence):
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
    return tuple(sorted(out, key=lambda w: w.start))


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
        out += [_Use(path, w.quantity, w.value, w.bare) for w in said]
    stated = {str(entry.get("path")) for entry in raw}
    for entry in kept:
        if str(entry["path"]) not in stated and (given := _of(entry)):
            out.append(_Use(str(entry["path"]), given[0], given[1], float(entry["value"])))
    return out


def _is_said(use: _Use, place: Written, sentence: str) -> bool:
    if use.path == "safety.factor":
        return use.quantity == place.quantity == "share" and _alike(use.bare, place.bare) or any(_alike(f, use.bare) for f in _as_factors(place, sentence))
    return use.quantity == place.quantity and _alike(use.value, place.value) or place.quantity == "share" and not use.quantity and _alike(use.bare, place.bare / 100)


@dataclass(frozen=True)
class Counting:
    """What a kind of joint counts, for `left_over`: whether a number only counts, labels or places something and is no value (`counted`), and whether a value
    under a path may be the one written at a place (`takes`)."""
    counted: Callable[[Written], bool]
    takes: Callable[[str, Written], bool]


def _of_bolts(sentence: str, kept: Sequence[dict[str, Any]], held: Any) -> Counting:
    """A bolted joint's: its plates, as many as it has, and its rows and bolts."""
    shear = next((str(entry.get("value")).lower() for entry in kept if entry.get("path") == "shear"), str((held or {}).get("shear")).lower())
    plates = {"single": (1, 2), "double": (1, 2, 3)}.get(shear, (2, 3))  # how many plates there are is no value of a joint, but the number has to be the joint's own
    return Counting(lambda p: not p.quantity and (p.bare in plates and bool(_PLATES_COUNTED.match(sentence[p.stop:])) or _labelled(sentence, p, plates)),
                    lambda path, p: path not in ("rows.count", "rows.all.bolts") or not p.quantity and _is_count(sentence, p))


_A_TIMES = re.compile(r"\s*(?:x|×|\*|times)\s*\d", re.I)  # "2 x 150 N/mm"
_SO_MANY = re.compile(r"\bthere\s+are\s+$", re.I)  # "there are four", and not "four in all", which a margin may be too
_EACH_OF = re.compile(r"\b(?:each|every)\s+(?:one\s+)?of\s+(?:(?:the|them|these|those|our|its)\s+)?$", re.I)  # "each of the two"


def left_over(sentence: str, raw: Sequence[dict[str, Any]], kept: Sequence[dict[str, Any]], held: Any = None, factor: float | None = None, tried: str | None = None,
              counting: Counting | None = None, counted: Collection[str] = ()) -> list[tuple[Written, str]]:
    """What of a message no step uses, each with the server's reason (ADR-0236 amendment 7): no answer says that a load is carried beside any of it. Every number has to be used up,
    by its place, by one value the plan states from it. What the number may mean is not asked, so no list of names is behind it: `NO_FACTOR` is a number that may be
    a factor, `NOT_USED` a value with a unit, `HELD_ALREADY` one the joint holds, which accounts for nothing: the message may give it anew. A factor of safety
    named with no number is left too, unless one is counted (`factor`). `raw`: the entries of the plan's steps as the model wrote them; `kept`: as they stand;
    `tried`: a factor of safety the model stated on its first try and not on this one. `counting`: what the joint counts, a bolted one's where none is given.
    `counted`: as in `factored_values`; the number of parts such a working multiplies by is the joint's, so it uses up no number of the message that does not count parts:
    "each strap carries 150 N/mm, and I need a reserve of 2" leaves the 2."""
    places, uses = _numbers_said(sentence), _uses(raw, kept)
    bolted, counting = counting is None, counting or _of_bolts(sentence, kept, held)
    places = [p for p in places if not counting.counted(p)]
    after = {w.start: sentence[w.stop:] for w in places}
    placed: dict[int, _Use] = {}

    def shares(use: _Use, place: Written) -> bool:
        """Whether a value has its place already, as one that another path is stated from too: "two 2 mm plates" is the thickness of both, and "packing of 2 mm" of neither."""
        if use.worked or not use.quantity or not any(v is not use and v.places and not v.worked and v.quantity == use.quantity and _alike(v.value, use.value) for v in uses):
            return False
        words, key = sentence[max(0, place.start - 40):place.start] + " | " + after[place.start], use.path.rpartition(".")[2]
        near = _clause(sentence, place)
        return not place.quantity and not _LISTED_ON.match(after[place.start]) or bool(place.quantity) and (key == "hole_diameter" and not re.search(r"\bholes?\b", near.text or words, re.I) or key == "thickness" and not (_PLATE_NAMED.search(near.text) or re.search(r"\bthick", near.text, re.I)))

    factors = named_factors(sentence) if counted else []

    def of_parts(use: _Use, place: Written) -> bool:
        if use.path == "safety.factor" and _OF_SHEAR.match(after[place.start]) and sentence[place.start:place.stop].lower() in ("double", "twin"):
            return False  # "in double shear" is no factor of 2
        if use.path in counted and use.worked and not use.quantity and any(place.start < f.stop and f.start < place.stop for f in factors):
            return False  # a number the message names as a factor is never a count
        return not use.worked or bool(use.quantity) or use.path not in counted or bool(
            any(pattern.match(after[place.start]) for pattern in (_BOLTS_COUNTED, _COUNTED, _PLATES_COUNTED, _A_TIMES)) or ends_at(_EACH_OF, sentence, place.start) or ends_at(_SO_MANY, sentence, place.start) and re.match(r"\s*(?:[.;]|$)", after[place.start]))

    def take(match) -> None:
        for place in places:
            if place.start not in placed and (use := next((u for u in uses if not u.places and (u.worked or counting.takes(u.path, place)) and of_parts(u, place) and match(u, place) and not shares(u, place)), None)):
                use.places.append(place)
                placed[place.start] = use

    take(lambda u, p: _is_said(u, p, sentence))
    # a list with its unit at the end, "440, 800 and 260 MPa", and values whose unit is said once for all of them
    take(lambda u, p: not p.quantity and bool(u.quantity) and u.path != "safety.factor" and bool(_LISTED_ON.match(after[p.start])) and _alike(u.bare, p.bare))
    take(lambda u, p: (not p.quantity or not u.quantity) and u.path != "safety.factor" and _alike(u.bare, p.bare) and not (p.quantity == "share"))
    take(lambda u, p: u.worked and not u.quantity and not p.quantity and 0 < p.bare < 1 and _alike(u.bare * p.bare, 1))  # "a quarter of 128 mm" as 128 mm / 4

    for start, use in list(placed.items()):  # a bare number of the message may raise a load and never lower it: "40 kN / 1.5" is no 40 kN with 1.5 on it
        if use.path.startswith("applied.") and use.lowers and not _SHARED_OUT.match(after[start]):
            del placed[start]
    for p in places:  # "a second load of 25 kN" beside the 25 kN there is: one load stated is not both
        if p.start in placed and p.quantity in ("force", "line") and not placed[p.start].worked and placed[p.start].path.startswith("applied.") and ends_at(_ONE_MORE, sentence, p.start):
            del placed[p.start]
    stated = {str(entry.get("path")): entry.get("value") for entry in kept}
    was = [row for row in (held or {}).get("rows") or [] if isinstance(row, dict)]
    rows = stated.get("rows.count") or len(was) or None
    across = stated.get("rows.all.bolts") or (was[0].get("bolts") if was else None)
    rows, across = (n if isinstance(n, int) else None for n in (rows, across))
    of_bolts = [n for n in (across, rows and across and rows * across) if n]
    before_held = _held_numbers(held)
    texts = " ".join(str(entry.get("value")) for entry in kept if isinstance(entry.get("value"), str)).lower()  # words and names, never a number

    used = [q for q in places if q.start in placed]

    def accounted(p: Written) -> bool:
        head, tail, word = sentence[max(0, p.start - REACH):p.start], after[p.start], sentence[p.start:p.stop].lower()
        again = [q for q in used if q.quantity == p.quantity and _alike(q.value, p.value)]  # the same value, used where it was written before
        if not p.quantity:
            if word in ("double", "twin") and _OF_SHEAR.match(tail) or word == "half" and re.search(r"\bhalf\b", texts) or word[:1].isdigit() and len(word) > 3 and re.search(rf"(?<![\w.,]){re.escape(word)}(?![\w]|[.,]\d)", texts):
                return True
            if (noun := _COUNTED.match(tail)) or _BOLTS_COUNTED.match(tail):  # it counts bolts or rows, and the joint has as many
                return any(_alike(p.bare, n) for n in ([rows] if noun and re.search(r"row", noun[0], re.I) else of_bolts) if n)
            return bool(ends_at(_KTE, sentence, p.start)) and (p.bare == 1 or any(ends_at(_KTE, sentence, q.start) for q in again))
        if ends_at(_WAS, sentence, p.start) and any(q == p.quantity and _alike(n, p.value) for q, n in before_held):
            return True
        if not again:
            return False
        part = _PARTS.match(sentence, spot[0]) if (spot := span_at(_PARTS, sentence, p.start)) else None
        if part and found_in(_MORE, part[0]):
            return False
        if p.quantity in ("force", "line"):
            said = sentence[part.start():p.start] if part else ""
            return bool(part) and not _FROM_ELSEWHERE.search(part[0]) and bool(_THE_LOAD.match(said) and _IS_KNOWN_AS.match(sentence[p.stop:part.end()]) or sentence[part.end():part.end() + 1] == "?" and _HELD_UP.match(said) and _ASKED_OF.match(sentence[p.stop:part.end()]))
        for q in again:  # said again of the same thing
            if re.search(r"\bthe\s+$", head, re.I) and re.match(r"\s+one\b", tail, re.I) or _said_to_be(sentence, p) & _TAKES.get(placed[q.start].path.rpartition(".")[2], set()) \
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
    # a bonded joint has steps, a taper and halves of its own, which `joint_words` reads: these two are a bolted joint's words
    for m in _strengths_whole(sentence, places, placed, kept, held) if bolted else []:  # said once where its part is said already
        part = next((p for p in _PARTS.finditer(sentence) if p.start() <= m.start < p.end()), None)
        if not any(o.start == m.start or part and not m.quantity and part.start() <= o.start < part.end() for o, _ in out):
            out.append((Written(m.start, m.stop, "", m.value, m.bare), NOT_USED))
    for m in _NEVER_WORKED.finditer(sentence) if bolted else []:  # said once where its part is said already
        part = next((p for p in _PARTS.finditer(sentence) if p.start() <= m.start() < p.end()), m)
        breaks = [b for b in _CLAUSE.finditer(sentence, part.start(), part.end())]
        clause = sentence[max((b.end() for b in breaks if b.end() <= m.start()), default=part.start()):min((b.start() for b in breaks if b.start() >= m.end()), default=part.end())]
        said_not = len(_IS_NOT.findall(clause)) - (1 if m[0].lower().endswith("in line") else 0)  # "not outside the shear plane" is in it
        if said_not % 2 == 0 and not any(part.start() <= o.start < part.end() for o, _ in out):
            out.append((Written(m.start(), m.end(), "", 0.0, 0.0), NOT_USED))
    if tried and not any(u.path == "safety.factor" for u in uses) and not any(reason == NO_FACTOR for _, reason in out):
        out.append((_tried_at(sentence, tried), NO_FACTOR))
    return out


_HALVED = re.compile(r"(?<!two )(?<!both )(?:(?<!the )\bhalves\b|\bhalv(?:e|ed|ing)\b)(?!\s+(?:(?:[\w'’]+\s+){0,3}(?:thickness|width|diameter|spacing|pitch|load|force|strengths?)\s+)?to\s+\d)", re.I)  # "halve the load to 5 kN" writes the number it is to be
_STRENGTH_KINDS = {"tension_strength": re.compile(r"\btens(?:ion|ile)\b", re.I), "bearing_strength": re.compile(r"\bbearing\b", re.I), "shear_strength": re.compile(r"\bshear\b", re.I)}
_STRENGTH_SAID = re.compile(r"\b(?:strengths?|allowables?|stress(?:es)?|capacit(?:y|ies)|resistances?|properties|strong)\b", re.I)
_OTHER_SAID = re.compile(r"\b(?:thick\w*|widths?|wide|diameters?|spacings?|pitch|loads?|forces?|pull|distances?|modulus|moduli|stiffness\w*|rows?|number\s+of|gap)\b", re.I)
_THAT_VALUE = re.compile(r"^\s*(?:of\s+)?(?:that|it|this|its|the\s+(?:tension|tensile|bearing|shear))\b", re.I)


def _strengths_whole(sentence: str, places: list[Written], placed: dict[int, _Use], kept: Sequence[dict[str, Any]], held: Any) -> list[Written]:
    """The words that halve, double or take a share of strengths, where a strength they name is not worked with it: the same change has to be in the working of every one
    (ADR-0236 amendment 14). Words that name nothing are of every strength, and a length worked by halving counts none of them."""
    works = {str(entry["path"]): str(entry.get("worked") or "").split("=")[0] for entry in kept}
    paths = {path for path in works if path.endswith("_strength")}
    for side, member in ((held or {}).get("members") or {}).items():
        paths |= {f"members.{side}.{key}" for key in member if key.endswith("_strength") and not {f"members.{side}.{key}", f"members.all.{key}"} & set(works)} if isinstance(member, dict) else set()
    if "shear_strength" in ((held or {}).get("bolt") or {}):
        paths.add("bolt.shear_strength")
    marks = [(Written(m.start(), m.end(), "halved", .5, .5), True) for m in _HALVED.finditer(sentence)]
    marks += [(p, False) for p in places if p.quantity == "share" or not p.quantity and not sentence[p.start:p.stop][:1].isdigit() and (p.bare in (2.0, 3.0, 4.0) and not _is_count(sentence, p) and p.stop - p.start > 5 or p.bare < 1)]
    marks.sort(key=lambda mark: mark[0].start)
    stops = [w.start for w in places] + [m.start for m, _ in marks]
    needs: dict[str, list[Written]] = {path: [] for path in paths}
    out = []
    for mark, always in marks:
        part = next((p for p in _PARTS.finditer(sentence) if p.start() <= mark.start < p.end()), None)
        first, last = (part.start(), part.end()) if part else (0, len(sentence))
        after = sentence[mark.stop:min([last, *(at for at in stops if at >= mark.stop)])]
        before = sentence[max([first, *(at for at in stops if at < mark.start)]):mark.start]
        use = placed.get(mark.start)
        if not always and use is not None and use.path in needs and _THAT_VALUE.match(after):  # "half of that in shear" gives one value and changes none
            needs[use.path].append(mark)
            continue
        telling = lambda words: _STRENGTH_SAID.search(words) or any(kind.search(words) for kind in _STRENGTH_KINDS.values())  # noqa: E731
        words = after if telling(after) or _OTHER_SAID.search(after) else before if telling(before) or _OTHER_SAID.search(before) else ""
        if not telling(words) and (words or not always) and not (use is not None and use.path.endswith("_strength")):
            if always and not any(_halvings(work) for path, work in works.items() if path not in paths):
                out.append(mark)
            continue
        kinds = {key for key, kind in _STRENGTH_KINDS.items() if kind.search(words)}
        bolt, plate = _BOLT_NAMED.search(words or f"{before} {after}"), _PLATE_NAMED.search(words or f"{before} {after}")
        named = {path for path in paths if not kinds or path.rpartition(".")[2] in kinds}
        if bool(bolt) != bool(plate) and (kinds <= {"shear_strength"}):
            named = {path for path in named if path.startswith("bolt.") == bool(bolt)}
        if not named:
            out.append(mark)
        for path in named:
            needs[path].append(mark)
    for path, asked in needs.items():
        for mark in asked:
            alike = [m for m in asked if m.quantity == mark.quantity and _alike(m.bare, mark.bare) or {m.bare, mark.bare} == {.5} and not {m.quantity, mark.quantity} & {"share"}]
            if _changes_in(works.get(path, ""), mark) < len(alike) and mark not in out:
                out.append(mark)
    return sorted(out, key=lambda mark: mark.start)


# Words that may speak of a change of strength, whatever they belong to: an answer beside them lists the strengths it used (ADR-0236 amendment 14). It is wide on
# purpose, as a word too many costs one line and a word missed is a strength taken in silence. "Double shear" and a factor of safety to keep are no change.
_CHANGES = re.compile(
    r"%|‰|\bper\s?-?cent|\bpercent|\b(?:one\s+|a\s+)?hal(?:f|ves?|ved|ving)\b|[½⅓⅔¼¾]|\btwice\b|\bthrice\b|\bdoubl(?:es?|ed|ing)\b(?!\s*-?\s*(?:shear|lap|strap|row|cover|sided|butt|line))"
    r"|\btripl(?:es?|ed|ing)\b(?!\s*-?\s*row)|\bquadrupl|\b(?:third|quarter|fifth|sixth|seventh|eighth|ninth|tenth)s?\b|\bfractions?\b|\bdivid|\bmultipl|\btimes\b|\bfold\b"
    r"|(?<![\d.])0?\.\d+\s*(?:times|[x×*]|of\b)|[x×*/]\s*\(?(?:2|3|4|0?\.\d+)(?![\d.]*\d)|\bfactor(?!\s+of\s+safety|\s+on\s+the\s+load)|\bknock|\bde-?rat|\bre-?rat|\breduc|\blower|\bles(?:s|sen|sens|sened)\b|\bdecreas|\bdiminish"
    r"|\blos(?:e|es|t|ing|s|ses)\b|\bkeep(?:s|ing)?\b(?!\s+(?:(?:a|the|its|my|our)\s+)?(?:factor|safety|margin))|\bkept\b|\bretain|\bretention|\bremain|\b(?:is|are|be|have|has)\s+left\b|\bleft\s+of\b|\bdrops?\b|\bdropped\b|\bfall(?:s|en|ing)?\b|\bfell\b"
    r"|\bcuts?\b|\bcutting\b|\bsap|\bcosts?\b|\btakes?\s+(?:off|away)\b|\b(?:off|from)\s+(?:every|each|all|the|its|their)\s+(?:\w+\s+)?strength|\bweak|\bstrong(?:er)\b|\bstrengthen|\bdegrad|\bdeteriorat|\bsoft(?:er|en)|\bincreas|\brais(?:e|es|ed|ing)\b|\brises?\b|\bgain|\bimprov|\bmore\b"
    r"|\bas\s+(?:strong|weak|much)\b|\bonly\b|\badjust|\bcorrect|\bscal(?:e|ed|es|ing)\b|\ballow(?:able|ance)|\bwet\b|\bhot\b|\bheat|\bwarm|\bcold\b|\bmoist|\bhumid|\btemperature|\bdegrees?\s*(?:[CF]\b|celsius|fahrenheit)|°\s*[CF]\b|\bag(?:ed|ing|eing)\b|\bcorro|\bfatigue|\bcycl|\bdamag|\bworn\b|\bwear", re.I)


def change_of_strength(sentence: str) -> bool:
    """Whether the message may speak of a change of strength, by any word for one."""
    return bool(_CHANGES.search(sentence))


def _halvings(work: str) -> int:
    """How many times a working halves: "/ 2", "x 0.5", "50 %" and "half" once, "/ 4" and "x 0.25" twice."""
    return len(_BY_TWO.findall(work)) + 2 * len(re.findall(r"/\s*4(?![\d.])|(?<![\d.])0?\.25(?!\d)|\b25\s*%", work))


def _changes_in(work: str, mark: Written) -> int:
    """How many times a working holds the change a mark of the message writes."""
    if mark.quantity != "share" and mark.bare == .5:
        return _halvings(work)
    by = mark.bare / 100 if mark.quantity == "share" else mark.bare
    takes = {by, 1 - by, 1 + by, *({100 * by, 100 - 100 * by, 100 + 100 * by} if mark.quantity == "share" else {1 / by})} - {0.0}
    if mark.quantity == "share" and by == .5:
        return _halvings(work)
    return sum(any(_alike(w.bare, one) for one in takes) for w in _numbers_said(work) if w.quantity in ("", "share"))


_BY_TWO = re.compile(r"/\s*2(?![\d.])|(?<![\d.])0?\.50?\s*[*×x]|[*×x]\s*\(?0?\.50?(?!\d)|\bhalf\b|\b50\s*%", re.I)
# What makes a joint weaker and no answer here works, and writes no number (VR-230, VR-231): rows that are not in line, which leave less plate between the holes, a bolt that shears
# through its thread, and the like. Naming one that does not matter costs a plain answer; missing one gives a strength that is not there.
_NEVER_WORKED = re.compile(r"\bstagger\w*|\bzig-?\s?zag\w*|\b(?:diamond|triangular|diagonal|quincunx)\s+(?:bolt\s+)?(?:pattern|array|layout|arrangement)|\brows?\b[^.;?!]{0,40}\b(?:offset|shifted|out\s+of\s+line|not\s+in\s+line)\b"
                           r"|\bfully[\s-]threaded|(?<!mail )(?<!message )(?<!chat )(?<!forum )(?<!discussion )(?<!this )(?<!our )(?<!last )(?<!previous )(?<!earlier )\bthreads?\b(?=[^,.;?!]{0,60}\b(?:shear|plane|plates?|joint|interface|lap|grip|bearing|holes?)\b)|\b(?:shear|plane|plates?|joint|interface|lap|grip|bearing)\b[^,.;?!]{0,40}\bthreads?\b|\bthreaded\s+(?:holes?|parts?|portions?|lengths?|sections?|ends?)\b"
                           r"|\bcounter-?\s?s(?:u|i)nk\w*|\bcsk\b|\b(?:flush|flat)[\s-]?head\w*|\bslot(?:s|ted)?\b|\belongated\b|\boblong\b|\bover-?\s?sized?\b|\bloose[\s-](?:fit\w*|holes?)|\bhollow\b|\btubular\b"
                           r"|\bfatigue\b|\bcyclic\w*|\bcycles\b|\brevers(?:es|ed|ing|als?)\b|\balternating\s+(?:load|force|pull|stress)|\bunloaded\b|\bvibrat\w*|\b(?:impact|shock|dynamic)\s+(?:load|force|pull)|\b(?:load|force|pull)\b[^.;?!]{0,30}\brepeated\w*|\brepeated\s+(?:load|force|pull)|\bprying\b|\bshim(?:s|med)?\b|\bgap\s+between\s+the\s+(?:two\s+)?(?:plates|sheets|parts|members)"
                           r"|\b(?:bolts?|rivets?|fasteners?)\s+(?:also|as\s+well)\s+(?:carr\w+|takes?|sees?|has|have)\s+(?:a\s+|some\s+)?(?:tension|torque|pull)"
                           # the same told in another way: a bolt by the threaded stock it is made of or by what is cut from its middle, a load by how often it comes, a bolt that is not there, and a thickness that changes
                           r"|\ball-?\s?thread\b|\bstudding\b|\bthreaded\s+(?:rods?|bars?|studs?|stock|steel|bolts?|fasteners?)\b|\b(?:set|grub)\s?screws?\b"
                           rf"|\b{_BOLT}\b[^.;?!]{{0,40}}\b(?:hollowed|bored|gun-?drilled|drilled\s+(?:out|through|down|along))\b|\b(?:hollow(?:ed|ing)?|bor(?:e|ed|ing)|drill(?:ed|ing)?)\s+(?:out\s+|through\s+|down\s+|along\s+)?(?:the\s+)?(?:(?:middle|core|centre|center|axis)\s+of\s+)?(?:the\s+|each\s+|every\s+|all\s+)?{_BOLT}\b(?!\s+holes?)|\bhollow(?:ed|ing)\b|\bbore\b[^.;?!]{{0,30}}\b{_BOLT}\b"
                           r"|\b(?:thousands?|millions?|hundreds?|many|several|\d[\d,. ]{0,60}(?:k|million|thousand)?)\s+(?:times\b(?!\s+(?:the|as|that|this|our|its|your|larger|bigger|stronger|more|thicker|wider|over|higher|its|\d))|(?:load(?:ing)?s?|flights?|landings?|repetitions?|repeats|applications?|passes|hits)\b)|\bon\s+and\s+off\b|\bagain\s+and\s+again\b|\bover\s+and\s+over\b|\b(?:every|each|per|a)\s+(?:second|minute|hour|day|flight|landing)\b|\bback\s+and\s+forth\b"
                           rf"|\b(?:missing|broken|cracked|snapped|sheared[\s-]off|failed|lost|loose|removed|left\s+out|fallen\s+out|absent)\s+(?:\w+\s+)?{_BOLT}\b|\b{_BOLT}\b(?!\s+(?:fail|hole))[^.;?!]{{0,30}}\b(?:(?:is|are|was|were|has|have|had|got|came|come|went|gone|been)\s+(?:\w+\s+)?(?:missing|broken|cracked|snapped|sheared\s+off|failed|lost|loose|removed|left\s+out|fallen\s+out|out|gone|absent|not\s+there)|(?:broke|snapped|fell\s+out|sheared\s+off|is\s+not\s+there))\b|\b(?:without|lacks?|lost|losing|minus)\s+(?:one|two|a|the|1|2)\s+(?:\w+\s+)?{_BOLT}\b|\bempty\s+holes?\b"
                           r"|\bstepped\b|\bsteps?\s+(?:down|up|in|from|to)\b|\ba\s+step\b|\btaper\w*|\bpocket(?:s|ed)?\b|\bthins?\s+(?:down|out|to)\b|\bthickness\s+(?:changes|drops|varies|falls|goes|steps|runs)\b|\brecess(?:es|ed)?\b|\brebate[sd]?\b|\bjoggled?\b", re.I)
_IS_NOT = re.compile(r"\b(?:not|no|never|without|neither|nor|none|isn['’]t|aren['’]t|outside|excluded?|unthreaded|clear\s+of|out\s+of\s+the\s+(?:shear|joint|plates?|grip|holes?|bearing))\b", re.I)
_SHARED_OUT = re.compile(r"^\s+(?:of\s+(?:the\s+|that\s+|its\s+)?(?:(?:load|force|pull|that)\b(?!\s+(?:it|at|that|which|to|of)\b)|\d)|(?!times\b)[a-z]+s\s+(?:share|carry|take|split)\b)", re.I)  # "half of the load", "two brackets share"
_ONE_MORE = re.compile(r"\b(?:second|another|further|additional|extra|plus(?:\s+an?)?)\s+(?:load\s+|force\s+|pull\s+)?(?:of\s+)?$", re.I)
_COUNT_BEFORE = re.compile(rf"\b(?:rows?|lines?|columns?|files?|{_BOLT}|holes?)\s*(?:each\s+)?(?:of|:|=|is|are|has|have|with|x|×|by)?\s*$|\d\s*(?:x|×|by)\s*$|\b(?:how\s+many|count|number)\b[^.;?!]*$", re.I)
_COUNT_AFTER = re.compile(rf"^[\s-]*(?:(?:{_JOINING}\s+)?(?:per|in|to|across|along|down|wide|deep)\s+(?:(?:a|an|the|each|every)\s+)?(?:rows?|lines?|width|plates?|joint|load|column)\b|across\b|abreast\b|(?:x|×|by)\s*\d)", re.I)


def _is_count(sentence: str, place: Written) -> bool:
    """Whether the words beside a number say it counts bolts or rows: the "1" of one bolt is not the 1 of "a margin of 1"."""
    head, tail = sentence[:place.start], sentence[place.stop:]
    return bool(_COUNTED.match(tail) or _BOLTS_COUNTED.match(tail) or _COUNT_AFTER.match(tail) or _COUNT_BEFORE.search(head))


_LABEL = re.compile(r"\b(plate|sheet|strap|member|laminate)\s+(\d)(?=\s*(?:is|has|takes?|and|carries|[,:=)]))", re.I)


@lru_cache(maxsize=TEXTS_KEPT)
def _labels(sentence: str) -> tuple[frozenset[int], frozenset[int]]:
    labels = list(_LABEL.finditer(sentence))
    return frozenset(m.start(2) for m in labels), frozenset(int(m[2]) for m in labels)


def _labelled(sentence: str, place: Written, plates: Iterable[int]) -> bool:
    """Whether a number only tells one plate from the other: "plate 1 is 5 mm and plate 2 is 4 mm", every plate of them numbered."""
    at, numbers = _labels(sentence)
    return place.start in at and numbers in ({1, 2}, {1, 2, 3}) and max(numbers) in plates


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
    comes_to, named = _as_factors(place, sentence) if place.stop > place.start and place.bare else [], named_factors(sentence)
    if not place.bare:
        return "factor" if not counted and not named and _of_the_joint(part) else None
    if not comes_to or min(comes_to) < 1:
        return None
    if any(place.start == w.start for w in named):
        return round(comes_to[0], 9) if not counted and len({w.bare for w in named}) == 1 and _of_the_joint(part) else None
    return None if counted or named or len(comes_to) > 1 or found_in(_OF_STRENGTH, part) or found_in(_PUT_OFF, part) else round(comes_to[0], 9)


def said_left(sentence: str, left: list[tuple[Written, str]], listed: Iterable[str], counted: bool = False) -> list[dict[str, Any]]:
    """The words shown for what is left over, once each; what the plan has already said to be unread is not said again, but for a factor, which is always the server's to say."""
    spans, out = _spans(sentence, listed), []
    for place, reason in left:
        if reason != NO_FACTOR and any(a <= place.start < b for a, b in spans):
            continue
        part = part_of(sentence, place.start).strip()
        quote = part if reason == NO_FACTOR and 0 < len(part.split()) <= _SHOWN_WORDS else _quoted(sentence, place.start, place.stop)
        said = {"quote": quote, "reason": reason} | ({"settled_by": by} if reason == NO_FACTOR and (by := _settled_by(sentence, place, part, counted)) else {})
        if said not in out:  # one part may leave out a factor and a value: each is settled in its own way
            out.append(said)
    return out


def factor_tried(raw: Any) -> str | None:
    """The factor of safety a plan states, as the model wrote it, whether or not the plan stands."""
    steps = raw.get("steps") if isinstance(raw, dict) else None
    entries = [entry for step in steps or [] if isinstance(step, dict) for entry in ((step.get("args") or step).get("stated") or []) if isinstance(entry, dict) and entry.get("path") == "safety.factor"] if isinstance(steps, list) else []
    return next((f"{entry.get('value')} {entry.get('unit') or ''}".strip() for entry in entries if str(entry.get("value") or "").strip() not in ("", "1")), None)


__all__ = ["Counting", "HELD_ALREADY", "NOT_USED", "NO_FACTOR", "PUSH_ASKED", "SIDE_ASKED", "factor_tried", "factor_written", "factored_values", "left_over", "named_factors", "misread", "not_worked", "rim_open", "said_left", "sets_a_factor", "written_in"]
