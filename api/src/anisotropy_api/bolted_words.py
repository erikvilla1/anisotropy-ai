"""What the words beside a number say it is, for a bolted joint (ADR-0236 amendment 7). The plan's other checks ask that every value a step
states is one the sentence writes, with its unit. They never ask which part it belongs to, nor whether a value the sentence writes was used at all.
This module does both, from the sentence alone, by code:

- `misread`: the values a description states under a path the sentence's own words speak against: a load said of each bolt stated as the joint's, a
  hole's diameter as the bolt's, a clear distance as a spacing, a strength said to be in bearing as the one in tension, "3 rows of 2" turned round. Each comes
  back as a reason for the model's one more try. It judges only where every place the sentence writes the number says the same, so
  a number written twice, or beside no telling word, is left alone.
- `not_worked`: a load these answers do not work (a push, a load to the side of the bolts), asked back about in the server's own words.
- `factor_left`: the words of a factor of safety no step states. A verdict is then never a plain yes.
- `unused`: the values the sentence writes with a unit, or as a load or fitting factor, that no step uses, each with the words round it. The page
  lists them under the answer: a value that changed nothing is then in plain sight.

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
_AREA = re.compile(r"(k?n)/(mm|m)(?:\^?2|²)$")
_UNIT = re.compile(r"\s?-?\s?((?:k?N|lbf?s?|kips?)\.?\s?(?:/|\s?per\s)\s?(?:mm|m|in(?:ch)?)(?:\^?2|²)?|[kMG]Pa|[kM]si|psi|k?N|MN|lbf?s?|kips?|mm|cm|m|in(?:ch(?:es)?)?|mils?"
                   r"|[x×]\s?d|d|(?:bolt\s|fastener\s|hole\s)?diameters?|%|°\s?[CF]|deg(?:rees)?\s[CF]|kg|tonnes?)(?![A-Za-z²^*·]|/\s?[A-Za-z])", re.I)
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
    if area := _AREA.fullmatch(named):
        return "stress", number * _FORCE[area[1]] / (1.0 if area[2] == "mm" else 1e6)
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
# what raises the load too: "a load factor of 1.5", "a factor of two", "1.5 times the load", "twice that", "50 % more than that", "50 % in hand", a margin of
# safety to keep. No list of such words is complete: these only ever make a plan doubted, and never decide what a plan may state (`factor_written`)
_FACTOR_WORDS = {"two": 2.0, "three": 3.0, "four": 4.0, "five": 5.0, "six": 6.0, "seven": 7.0, "eight": 8.0, "nine": 9.0, "ten": 10.0, "one and a quarter": 1.25, "one and a half": 1.5, "one and three quarters": 1.75, "two and a half": 2.5, "one point five": 1.5}
_IN_WORDS = "|".join(sorted(_FACTOR_WORDS, key=len, reverse=True))
_PERCENT = r"\s*(?:%|per\s?cent)"
_LOADED = (r"(?:(?:the|that|this|its|their|our|your|as)\b(?:\s+(?:\w+\s+)?(?:loads?|force|pull|tension|much)\b|(?=\s*(?:$|[.,;?!)]|and\b|with\b|without\b|before\b)))"
           r"|(?:limit|design|working|service|applied|nominal|maximum|max|rated|operating|expected)\b)")
_SAFETY = re.compile(_NAMED.pattern + rf"|(?i:(?<!concentration )(?<!relief )(?<!intensity )\bfactor\s*(?:of\s+|=\s*|:\s*|is\s+)?(?:at\s+least\s+)?(?:\d|(?:{_IN_WORDS})\b)|\d\s+factor\b)")
_TIMES = re.compile(rf"(?:\b(twice|double|triple)|(?<![\w.,/^])(\d+(?:\.\d+)?)\s*(?:times|x|×)|\b({_IN_WORDS})\s+times)\s+{_LOADED}", re.I)
_ADDED = re.compile(rf"(?<![\w.,/^])(\d+(?:\.\d+)?){_PERCENT}\s+(?:(?:more|higher|stronger|above|over)\b(?:\s+than)?(?=\s*(?:$|[.,;?!)]|(?:that|this|it|the|its|our|limit|needed|required)\b))|extra\b|spare\b|in\s+(?:hand|reserve)\b"
                    rf"|(?:\w+\s+){{0,2}}?(?:margin|reserve|overload)\b)|(?<!edge )(?<!end )\b(?:margin(?:\s+of\s+safety)?|reserve)\s*(?:of\s+|=\s*|:\s*|is\s+)?(?:at\s+least\s+|above\s+|over\s+)?(\d+(?:\.\d+)?){_PERCENT}", re.I)
_MARGIN = re.compile(r"(?<!edge )(?<!end )\b(?:margin(?:\s+of\s+safety)?|reserve)\s*(?:of\s+|=\s*|:\s*|is\s+|must\s+be\s+|should\s+be\s+|has\s+to\s+be\s+)?(?:at\s+least\s+|above\s+|over\s+)?(\d+(?:\.\d+)?)(?![\d.,]*\s?(?:mm|cm|m|in|inch|d|%|per)(?![a-z]))", re.I)
_OVER_ALL = re.compile(rf"(?<![\w.,/^])(?!100\b)([1-9]\d\d){_PERCENT}", re.I)
_AGAIN = re.compile(r"\bhalf\s+(?:as\s+much\s+)?again\b", re.I)
_MEANT = re.compile(r"(?<!margin of )(?<!margins of )\bsafety\b|\bin\s+(?:hand|reserve)\b|\bto\s+spare\b|\breserve\b", re.I)  # with a plain number beside it
# a number with no unit and nothing it counts after it: "1.5", "150 %", "1.5x", "2:1", "two"
_PLAIN = re.compile(rf"(?<![\w.,/^])(?:(\d+\s\d/\d|\d/\d|\d+(?:[.,]\d+)?|\.\d+)|({_IN_WORDS}))(\s*(?:%|per\s?cent\b)|\s?[x×](?![\w])|\s?:\s?1\b)?"
                    r"(?=\s*(?:$|[.,;?!()\]\[\"”–-](?!\d)|[-–/]\s?\d|(?:and|or|to|on|for|at|against|under|is|as|over|too|also|please|minimum|min|must|has|needs|should|would|will|required|wanted|kept|included|instead|here|there|with|then|now|if|when"
                    r"|(?:design\s+|reserve\s+)?factors?|safety|FoS|FS|SF)\b|in\s+(?:shear|bearing|tension|all|total|the|every|each|both|any|mind|them|it|hand|reserve)\b))", re.I)
_PARTS = re.compile(r"(?:[^.;?!]|\.(?=\d)|(?<=\b[A-Za-z])\.)+")
_OFF = re.compile(r"(?<!don't )(?<!don’t )(?<!not )(?<!never )\b(?:no(?!\s+(?:less|lower|smaller|more)\b)|without|ignor\w+|drop\w*|remov\w+|forget|skip|leave\s+out|tak\w+\s+(?:off|away))\b[^.;?!]*?\b(?:factors?|safety|FoS|FS|SF)\b"
                  r"|(?<!don't )(?<!don’t )(?<!not )(?<!never )\b(?:take|leave|put)\b[^.;?!]*\b(?:factors?|safety|FoS|FS|SF)\b[^.;?!]*\b(?:off|away|out|aside)\b", re.I)


def _plain(text: str) -> float:
    """1.5, 1,5, 3/2 or 1 1/2 as a number."""
    whole, _, part = text.strip().rpartition(" ")
    over = part.split("/")
    return (float(whole) if whole else 0.0) + (float(over[0].replace(",", ".")) if len(over) == 1 else float(over[0]) / float(over[1]) if float(over[1]) else 0.0)


def speaks_of_factor(sentence: str) -> bool:
    return bool(_SAFETY.search(sentence) or _raised(sentence))


def sets_a_factor(text: str) -> bool:
    """Whether a part of a message says no more than a factor on the load: "it must hold at 150 % of that". It asks for no step of its own, and
    `factor_left` says it where no step states it."""
    return len(text.split()) <= 14 and not re.search(r"\?|\b(?:what|which|how)\b", text, re.I) and bool(_factors_near(text))


def _raised(text: str) -> list[Written]:
    """What raises the load without the name of a factor, each with the factor it comes to."""
    said = [(m, 3.0 if (m[1] or "").lower() == "triple" else 2.0 if m[1] else float(m[2]) if m[2] else _FACTOR_WORDS[m[3].lower()]) for m in _TIMES.finditer(text)]
    said += [(m, 1 + float(m[1] or m[2]) / 100) for m in _ADDED.finditer(text)] + [(m, float(m[1]) / 100) for m in _OVER_ALL.finditer(text)] + [(m, 1.5) for m in _AGAIN.finditer(text)]
    said += [(m, n if (n := float(m[1])) > 1 else 1 + n) for m in _MARGIN.finditer(text)]
    return [Written(m.start(), m.end(), "factor", n, n) for m, n in said if n <= 20]


def _plains(text: str) -> list[Written]:
    """The numbers from 1 to 20 a text writes with no unit and nothing they count."""
    out = []
    for m in _PLAIN.finditer(text):
        value = _FACTOR_WORDS[m[2].lower()] if m[2] else _plain(m[1])
        value = value / 100 if m[3] and re.search(r"%|cent", m[3], re.I) else value
        if 1 < value <= 20:
            out.append(Written(m.start(), m.end(), "factor", value, value))
    return out


def _factors_near(sentence: str) -> list[Written]:
    """The numbers a sentence may mean as a factor of safety, in the parts of it that name one or raise the load. Only ever read to doubt a plan, never to put a
    value into one."""
    out = []
    for part in _PARTS.finditer(sentence):
        raised = _raised(part[0])
        plain = [w for w in _plains(part[0]) if not any(r.start <= w.start < r.stop for r in raised)] if raised or _SAFETY.search(part[0]) or _MEANT.search(part[0]) else []
        out += [Written(part.start() + w.start, part.start() + w.stop, w.quantity, w.value, w.bare) for w in sorted([*raised, *plain], key=lambda w: w.start)]
    return out


def factor_written(written: str, unit: str | None, sentence: str) -> float | None:
    """The factor of safety a step states, as a number, or None where the sentence writes none like it. Any number of the sentence may be one, in figures or in
    words, as a percentage ("150 %") or as what is added ("50 % more", a margin of 0.5): a factor too many errs to the safe side and is said in the answer. 1 takes the factor off, where the sentence does."""
    text = written.strip().lower().strip("x× ")
    text = re.sub(r"\s*(?::\s*|to\s+)1$", "", text)
    percent = unit is not None and bool(re.fullmatch(r"%|per\s?cent", unit.strip(), re.I)) or text.endswith("%")
    if unit is not None and not percent:
        return None
    try:
        value = _FACTOR_WORDS.get(text) or _plain(text.rstrip("% "))
    except (ValueError, IndexError):
        return None
    if value in (0, 1) and not percent and _OFF.search(sentence):
        return 1.0
    given = [w.value for part in _PARTS.finditer(sentence) for w in (*_raised(part[0]), *_plains(part[0]))]
    given += [n for word, n in _FACTOR_WORDS.items() if re.search(rf"\b{word}\b", sentence, re.I)]
    for m in re.finditer(rf"(?<![\d.,])(\d+(?:[.,]\d+)?|\.\d+)({_PERCENT})?(?![\d])", sentence):
        n = float(m[1].replace(",", "."))
        given += [n / 100, 1 + n / 100] if m[2] else [n]
    if percent:
        return next((n for n in ((value / 100, 1 + value / 100) if value > 100 else (1 + value / 100,)) if any(_alike(n, g) for g in given)), None)
    return value if any(_alike(value, n) for n in given) else None


def _of_load(w: Written, sentence: str) -> bool:
    return bool(re.search(r"\b(?:load(?:ing)?|fitting)\s+factor\s*(?:of|=|:|is)?\s*$", sentence[:w.start], re.I))


def factor_left(sentence: str, stated: float | None, held: float | None, entries: Sequence[dict[str, Any]] = (), known: Iterable[float] = (), tried: str | None = None) -> list[str]:
    """The words of a factor of safety that a plan leaves out, wholly or in part: no answer then says a plain yes. `stated` is the plan's own factor and
    `held` the joint's from before. "Raise the load by a factor of 2" names none of safety, and is not left out where an entry works it in. A number such as
    1.5 with no unit that nothing uses (`known`: the numbers of the plan and of the joint) may be one too, whatever stands beside it, and so is one the model stated on its
    first try and not on this one (`tried`, as it wrote it)."""
    said, used, named = _SAFETY.search(sentence), stated if stated is not None else held, _NAMED.search(sentence)
    near, sized = _factors_near(sentence), [w.bare for w in written_in(sentence) if w.quantity]
    known = [k for k in known if not any(_alike(k, n) for n in sized)]  # a 1.5 mm plate does not account for a bare 1.5
    bare = [*_plains(sentence), *(w for w in written_in(sentence) if not w.quantity and 1 < w.bare <= 20)]
    near += [w for w in bare if w.value % 1 and not any(n.start <= w.start < n.stop for n in near) and not any(_alike(w.value, k) for k in known) and not re.search(r"[x×]\s*$", sentence[:w.start])]
    put_in = [n.bare for entry in entries for n in written_in(str(entry.get("worked") or "").split("=")[0]) if not n.quantity]
    raised = [w for w in near if any(_alike(w.value, n) for n in put_in) and (not named or _of_load(w, sentence))]
    near = [w for w in near if w not in raised]
    if _OFF.search(sentence) and (stated == 1 or not near):
        return []
    if not near and (raised or not said):
        return [_shortened(sentence, tried)] if tried and used is None and not raised else []
    more = [w for w in near if used is None or w.value > used * (1 + _NEAR) or _of_load(w, sentence)]  # a load factor is no part of the one stated
    if used is not None and not more:
        return []
    at = more[0] if more else Written(said.start(), said.end(), "", 0.0, 0.0)
    part = next(p for p in _PARTS.finditer(sentence) if p.start() <= at.start < p.end())[0].strip()
    # "what is its factor of safety?" and "give the safety factor" ask for one and state none
    if not near and re.search(r"\b(?:what|which|how)\b|\b(?:give|find|get|show|tell|report|calculate|compute|determine|work\s+out)\b.*\b(?:the|its)\s+(?:\w+\s+)?(?:safety|factor|FoS|FS|SF|RF)\b", part, re.I):
        return []
    return [part if len(part.split()) <= _SHOWN_WORDS else _quoted(sentence, at.start, at.stop)]


def _shortened(sentence: str, tried: str) -> str:
    """The words round a number the model took for a factor of safety, or the last part of the sentence that is no question."""
    if place := next((w for w in written_in(sentence) if w.bare and tried.strip().startswith(f"{w.bare:g}")), None):
        return _quoted(sentence, place.start, place.stop)
    parts = [p[0].strip() for p in _PARTS.finditer(sentence) if p[0].strip()]
    return " ".join((parts[-2] if len(parts) > 1 else parts[-1]).split()[-_SHOWN_WORDS:])


def _factored(entries: list[dict[str, Any]], sentence: str) -> list[str]:
    """A factor of safety worked into a load or a strength: the value is then not the one stated, and the factor may be counted twice."""
    stated = [float(entry["value"]) for entry in entries if entry["path"] == "safety.factor"]
    if not _NAMED.search(sentence) and not stated:
        return []
    near = [w for w in _factors_near(sentence) if not _of_load(w, sentence) and (_NAMED.search(sentence) or any(_alike(w.value, n) for n in stated))]
    # a number written elsewhere too, as a figure or a word, may be a count: "two bolts of 5 kN each, a safety factor of 2"
    words = [_COUNTS[word] for word in re.findall(r"[a-z]+", sentence.lower()) if word in _COUNTS]
    words += [number for number, said in ((2, r"\b(?:both|pair|double|half|halves)\b"), (3, r"\bthirds?\b"), (4, r"\bquarters?\b")) if re.search(said, sentence, re.I)]
    numbers = [float(m[1].replace(",", "")) for m in _NUMBER.finditer(sentence)] + words
    factors = [w.value for w in near if sum(_alike(w.value, n) for n in numbers) <= 1]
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

NO_FACTOR = "no_factor"  # the server's own reason: a factor of safety the message names and no step states, or not all of it
NOT_USED = "not_used"  # the server's own reason: a value the message gives that no step of the plan uses (ADR-0236 amendment 7)
_FACTOR = re.compile(r"\b(?:factors?\s+of\s+safety|safety\s+factors?|load\s+factors?|fitting\s+factors?|knock-?down(?:\s+factors?)?|scatter\s+factors?|FoS|FS|SF)\b(?:\s*(?:(?:of|is|at\s+least|against|on|to|must|be|a|minimum)\b|=|:)){0,4}\s*(\d+(?:\.\d+)?)", re.I)
_FACTOR_AFTER = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s+(?:as\s+(?:a|the)\s+)?(?:factor\s+of\s+safety|safety\s+factor|load\s+factor|fitting\s+factor)\b", re.I)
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


def unused(sentence: str, steps: list[dict[str, Any]], held: Any, listed: Iterable[str]) -> list[str]:
    """The values the sentence writes that no step uses, each as the words round it, in order and once: a number with a unit, or a factor. A
    value the joint already holds (`held`, as the model is shown it) is used; one in `listed`, the words already said to be unread, is said."""
    used: list[Written] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if "value" in value and (given := _of(value)):
                used.append(Written(0, 0, given[0], given[1], float(value["value"])))
            for inner in value.values():
                if isinstance(inner, (dict, list, str)):
                    walk(inner)
        elif isinstance(value, list):
            for inner in value:
                walk(inner)
        elif isinstance(value, str):
            used.extend(written_in(value))

    for step in steps:
        walk(step.get("change"))
    walk(held)
    spans, out, seen = _spans(sentence, listed), [], []

    def is_used(place: Written) -> bool:
        # a share is held as a part of one; a bare number takes whatever unit the step gave it
        return any(u.quantity == place.quantity and _alike(u.value, place.value) or not u.quantity and _alike(u.bare, place.bare)
                   or place.quantity == "share" and _alike(u.bare, place.bare / 100) for u in used)

    found = [w for w in written_in(sentence) if w.quantity]
    factors = [Written(m.start(1), m.end(1), "factor", float(m[1]), float(m[1])) for pattern in (_FACTOR, _FACTOR_AFTER) for m in pattern.finditer(sentence)
               if not _SAFETY.search(m[0])]  # a factor of safety is `factor_left`'s
    for place in sorted([*found, *factors], key=lambda w: w.start):
        if place.quantity == "factor" and any(w.start == place.start for w in found):  # "a safety factor of 2 mm" is none
            continue
        if any(a <= place.start < b for a, b in spans) or any(q == place.quantity and _alike(v, place.value) for q, v in seen):
            continue
        if place.quantity == "factor" and any(not u.quantity and _alike(u.bare, place.bare) for u in used) or place.quantity != "factor" and is_used(place):
            continue
        seen.append((place.quantity, place.value))
        quote = _quoted(sentence, place.start, place.stop)
        if quote not in out:
            out.append(quote)
    return out


__all__ = ["NOT_USED", "NO_FACTOR", "PUSH_ASKED", "SIDE_ASKED", "factor_left", "factor_written", "misread", "not_worked", "speaks_of_factor", "unused", "written_in"]
