"""What of a message about a scarf its plan does not use (ADR-0243 amendment 6): every number the message writes has to be found in a value the plan states or
compares, and what is not is listed under the answer in the engineer's own words. A strength said to be "factored by 0.8", "knocked down to 80 %" or "reduced
by 20 %" that the plan states as it stood reads high, and no list of such words is behind this: a number is used where a value comes out of it.

- A value with a unit is used where the plan states it, or works a value from it.
- A number put on another ("by 0.8", "20 %") is used by a value that is that much of one the message writes. What the message names, the adhesive's strength,
  the laminate's, has to be the value it is worked into; two of them need two workings; and a strength named as a whole needs it in each of its strengths.
- A bare number, a strain or a slope of a list, is used by one value and no more.
- A slope, a count of plies or an angle is used where a value, a layup or the scarf as it stood has it.

It adds no value to a plan and changes none.

What is left out stays said on every later answer until it is used, so each comes with what the scarf's own values have to be for that (`needs`), where the words
and the values leave one reading of it. Where they do not, only the scarf stated anew or the engineer's word that it is left out ends it."""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Iterable
from itertools import combinations, product
from math import prod
from typing import Any

from anisotropy_engine.scarf import UNSTATED, patch_row
from anisotropy_engine.scarf_description import scarf_kind, scarf_path
from anisotropy_engine.units import UNIT_SYSTEMS

from .bolted_words import _LISTED_ON, _NAMED, _PARTS, HELD_ALREADY, NO_FACTOR, NOT_USED, Written, _held_numbers, _measured
from .message_text import ends_at, found_in, said_between, span_at
from .scarf_factor import _CALLS_IT, _ON_A_STRENGTH, _OTHER, _scarf_blind, _scarf_numbers, number_pieces
from .worked_values import layup_angles

_BOTH = r"(?:both|each|the two)\s+(?:of\s+)?(?:(?:the|these|those|its)\s+)?(?:parts?|pieces?|hal(?:f|ves)|sides?|members?|sheets?|materials?)"  # "both parts lose 15 %"
_SIDES = {"adhesive": re.compile(r"\b(?:adhesives?|glues?|films?|bond(?:line|s)?|epoxy|cement)\b", re.I), "laminate": re.compile(rf"\b(?:{_BOTH}|laminates?|skins?|plates?|panels?|parent|adherends?|pl(?:y|ies)|fib(?:re|er)s?)\b", re.I),
          "patch": re.compile(rf"\b(?:{_BOTH}|patch(?:es)?|plug|laminates|skins|plates|panels|adherends?|pl(?:y|ies)|fib(?:re|er)s?)\b", re.I)}
_KINDS = {"strength": re.compile(r"\b(?:strengths?|allowables?|F[126][tc]?)\b", re.I), "modulus": re.compile(r"\b(?:modul(?:us|i)|stiffness(?:es)?|E[12]?|G(?:12)?)\b"), "thickness": re.compile(r"\bthick(?:ness(?:es)?)?\b", re.I),
          "strain": re.compile(r"\bstrains?\b", re.I), "nu": re.compile(r"\b(?:poisson\S*|nu\w*|v12)\b|ν", re.I), "expansion": re.compile(r"\bexpansions?\b", re.I), "load": re.compile(r"\b(?:loads?|forces?|stress(?:es)?|pull|push)\b", re.I),
          "slope": re.compile(r"\b(?:slopes?|tapers?|scarfs?)\b", re.I), "length": re.compile(r"\b(?:lengths?|long)\b", re.I)}
# the kinds a number with a unit can be of, by that unit: a slope is never in mm, and a thickness never in MPa
_CAN_BE = {"stress": {"strength", "modulus", "load"}, "length": {"thickness", "length"}, "line": {"load"}, "force": {"load"}}
_A_KEY = re.compile(r"\b(?:[FS](?:11?|22?|6|12)[tc]?|[EG]_?(?:11?|22?|12)|(?:nu|v|ν)_?12)\b")  # a ply's value by its name, whose digit is no number
_ONE_WAY = re.compile(r"\b(?:fib(?:re|er)s?|matrix|transverse|longitudinal|along|across|shear|tens(?:ion|ile)|compress\w*|F[126][tc]?|E[12]|G12)\b", re.I)  # one of a side's strengths, not all of them
# the words that name one of a side's strengths or moduli, with the ones they name: a direction, an axis, or the value itself
_WAYS = [[(re.compile(r"\btens(?:ion|ile)\b", re.I), {"tension_strength", "F1t", "F2t"}), (re.compile(r"\bcompress\w*", re.I), {"compression_strength", "F1c", "F2c"}), (re.compile(r"\bshear\b", re.I), {"shear_strength", "shear_modulus", "F6", "G12"})],
         [(re.compile(r"\b(?:(?<!across )(?<!across the )fib(?:re|er)s?|longitudinal|along)\b", re.I), {"F1t", "F1c", "E1"}), (re.compile(r"\b(?:matrix|transverse|across)\b", re.I), {"F2t", "F2c", "E2"})],
         [(re.compile(rf"\b{key}\b"), {key}) for key in ("F1t", "F1c", "F2t", "F2c", "F6", "E1", "E2", "G12")]]
_OF_KIND = {"strength": re.compile(r"\b(?:weak|strong)er\b", re.I), "modulus": re.compile(r"\b(?:soft|stiff)er\b", re.I), "thickness": re.compile(r"\bthi(?:nn|ck)er\b", re.I)}  # "the adhesive 20 % weaker"
_ALL = re.compile(r"\b(?:strengths|allowables|moduli|stiffnesses|thicknesses|all|every|each|both)\b", re.I)
_DOWN = re.compile(r"\b(?:reduc\w*|lower\w*|los(?:e|es|t|ing|s)|less|drop\w*|fall(?:s|en|ing)?|fell|declin\w*|decreas\w*|degrad\w*|cut|minus|knock\w*|weak\w*|derat\w*|down|divided|below|off)\b", re.I)
_UP = re.compile(r"\b(?:increas\w*|rais\w*|more|higher|plus|stiffer|stronger|thicker|above|extra|gain\w*)\b", re.I)
_TO = re.compile(r"\b(?:to|at|only|keeps?|retains?|leaves?|leaving)\s+(?:(?:about|only|just|around)\s+)*$", re.I)
_BY = re.compile(r"\bby\s+(?:(?:a|an|about|another|further|around)\s+)*$", re.I)
_LOSES = re.compile(r"\b(?:los(?:e|es|t|ing)|minus)\s+(?:(?:a|an|about|another|further|around)\s+)*$", re.I)  # "loses 60 MPa", an amount as "by 60 MPa" is
_FALLS = re.compile(r"(?<!\bthe )(?<!\ba )(?<!\bthis )(?<!\bthat )(?<!\bits )(?<!\bafter )\b(?:falls|fell|fallen|drops|dropped|decreased|decreases|declined|declines|los(?:es?|t))\s+(?:(?:about|another|a\s+further|around)\s+)*$", re.I)  # "falls 20 %", never "to 20 %", and never the noun, "after the drop"
_IS_LEFT = re.compile(r"\s*(?:is|are|was|were)\b|[^.;,]*\b(?:left|remain\w*|stay\w*|keeps?|kept|retain\w*|surviv\w*)\b", re.I)  # "when the temperature drops 300 MPa is left"
_TAKEN_OFF = re.compile(r"\s*(?:lower|weaker|less|off|down)\b(?!\s+than)", re.I)  # "60 MPa lower", "60 MPa off"
_PUT = re.compile(r"\bby\b|\btimes\b|\bfactor(?:s|ed)?\b|\bof\s+(?:the|its|that)\b", re.I)  # a number put on a value, and not the value
# a number that counts what the message speaks of, "two plates", "3 slopes", and is no value
_COUNTS = re.compile(r"^[\s-]*(?:[\d.]+\s*in\s+|(?!(?:for|on|of|to|in|at|and|or|by|times|x)\b)[\w.]+\s+){0,3}(?:plates?|sides?|halves|laminates?|skins?|panels?|slopes?|repairs?|parts?|lengths?|joints?|scarfs?|cases?|ways?|steps?|materials?|values?|sided|answers?|questions?|options?|films?|adhesives?|patch(?:es)?)\b", re.I)


# What a number can be put on so that the value shows it. A slope, a size or a load that comes to the old one divided by it is another value the engineer chose.
_PUT_ON = frozenset({"strength", "modulus", "strain", "nu", "expansion"})


def _near(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-4 * max(abs(a), abs(b))


def _kind(path: str) -> str:
    side, _, key = path.partition(".")
    if side == "applied":
        return "load"
    if key.endswith("strength") or re.fullmatch(r"F[126][tc]?", key):
        return "strength"
    if key.endswith("modulus") or key in ("E1", "E2", "G12"):
        return "modulus"
    return {"plastic_strain": "strain", "nu12": "nu", "ply_thickness": "thickness", "length_per_ply": "length"}.get(key, "expansion" if key in ("thermal_expansion", "alpha1", "alpha2") else key)


# What the scarf holds in words: a layup, and a ply of the library. Its other values are numbers, so one of them written again is a number of the message like any other (VR-703).
_WRITTEN = frozenset({"layup", "library", "dataset"})


class _Read:
    """The message with its numbers, and the plan's values with what each was worked from."""

    def __init__(self, sentence: str, values: Iterable[dict[str, Any]], held: dict[str, Any]) -> None:
        self.values = [dict(entry) for entry in values]
        texts = [str(entry["value"]) for entry in self.values if isinstance(entry.get("value"), str)] + [v for row in held.values() if isinstance(row, dict) for key, v in row.items() if isinstance(v, str) and key in _WRITTEN]
        self.layups = [text for text in texts if re.search(r"\d\s*/|\[", text)]
        for text in sorted((t for t in texts if re.search(r"\d", t)), key=len, reverse=True):  # a name with a number in it, "FM 73"
            sentence = re.sub(rf"(?<![\d.]){re.escape(text)}(?!\d)", lambda m: "~" * len(m[0]), sentence, flags=re.I)
        sentence = re.sub(r"\bper\s?cent\b", lambda m: "%" + " " * (len(m[0]) - 1), sentence, flags=re.I)
        self.sentence, self.held = sentence, _held_numbers(held)
        self.places = [p for p in _scarf_numbers(_A_KEY.sub(lambda m: "~" * len(m[0]), _scarf_blind(sentence))) if p.bare != 1 or p.quantity not in ("", "share")]
        self._of: list[Written] | None = None  # the numbers the four below were worked from, once for all that is asked of them
        self._starts: list[int] = []
        self._stops: list[int] = []
        self._spans: dict[Written, tuple[tuple[int, int], tuple[int, int], tuple[int, int]]] = {}
        self._words: dict[Written, tuple[str, str, str]] = {}
        self._subjects: dict[Written, tuple[set[str], set[str], str]] = {}
        self.names = {side: [str(e["value"]) for e in self.values if e["path"] in (f"{side}.name", "both.name")] for side in ("laminate", "patch", "adhesive")}
        self.own_patch = any(e["path"].startswith("patch.") and e["path"] != "patch.name" for e in self.values)
        for entry in self.values:
            value = entry.get("value")
            number = isinstance(value, (int, float)) and not isinstance(value, bool)
            entry["is"] = (_measured(str(entry["unit"]), float(value)) if entry.get("unit") else ("", float(value))) if number else None
            entry["from"] = _scarf_numbers(str(entry.get("worked") or "").split("=")[0].replace("×", "*").replace("−", "-")) if number else []

    def words(self, place: Written) -> tuple[str, str, str]:
        """The part of the sentence a number is in: what is before it up to the number before, what is after it up to the next, and all of it."""
        if self._of is not self.places:
            self._of, self._starts, self._stops = self.places, sorted(p.start for p in self.places), sorted(p.stop for p in self.places)
            self._spans.clear()
            self._words.clear()
            self._subjects.clear()
        if (known := self._words.get(place)) is None:
            before, after, part = self._spans[place] = self._spans_of(place)
            known = self._words[place] = self.sentence[slice(*before)], self.sentence[slice(*after)], self.sentence[slice(*part)]
        return known

    def _spans_of(self, place: Written) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int]]:
        start, end = span_at(_PARTS, self.sentence, place.start) or (0, len(self.sentence))
        starts, stops = self._starts, self._stops
        before = max(start, stops[known - 1]) if (known := bisect_right(stops, place.start)) else start
        after = min(end, starts[following]) if (following := bisect_left(starts, place.stop)) < len(starts) else end
        return (before, place.start), (place.stop, max(place.stop, after)), (start, end)

    def subject(self, place: Written) -> tuple[set[str], set[str], str]:
        """The sides and the kinds of value a number is said of, by the words nearest it, and those words: "by 0.8 and the adhesive's by 0.9" is two."""
        words = self.words(place)
        if place not in self._subjects:
            self._subjects[place] = self._subject_of(place, *zip(self._spans[place], words, strict=True))
        return self._subjects[place]

    def _subject_of(self, place: Written, before: tuple[tuple[int, int], str], after: tuple[tuple[int, int], str], part: tuple[tuple[int, int], str]) -> tuple[set[str], set[str], str]:
        sides: set[str] = set()
        kinds: set[str] = set()
        said = ""
        of_a_load = not any(kind != "load" and said_between(words, self.sentence, *before[0]) for kind, words in _KINDS.items())  # "1.5 on the load and 1.25 on the strengths": the second is on what follows it
        for at, text in (after, before, part) if of_a_load and _ON_A_STRENGTH.match(after[1]) else (before, after, part):
            here = {side for side, words in _SIDES.items() if said_between(words, self.sentence, *at) or any(said_between(re.compile(rf"\b{re.escape(name)}\b", re.I), self.sentence, *at) for name in self.names[side])}
            of = {kind for kind in _CAN_BE.get(place.quantity, _KINDS) if said_between(_KINDS[kind], self.sentence, *at)}
            if not said and (here or of):
                said = text
            sides, kinds = sides or here, kinds or of
        return sides, kinds, said

    def of_side(self, path: str, sides: set[str]) -> bool:
        side = path.partition(".")[0]
        own = {"both": {"laminate", "patch"}, "laminate": {"laminate"} if self.own_patch else {"laminate", "patch"}}.get(side, {side})
        return not sides or bool(own & sides)


_NAMED_BEFORE = re.compile(rf"(?:{_NAMED.pattern})[^,;]*$")
_NAMED_AFTER = re.compile(rf"\W*(?:{_NAMED.pattern})")


def _by_name(before: str, after: str) -> bool:
    """Whether the words right beside a number name it a factor of safety."""
    return bool(_NAMED_BEFORE.search(before) or _NAMED_AFTER.match(after))


_DOWN_AFTER = re.compile(r"\W*(?:\w+\W+){0,2}?" + _DOWN.pattern, re.I)
_UP_AFTER = re.compile(r"\W*(?:\w+\W+){0,2}?" + _UP.pattern, re.I)


def _falls(before: str, after: str) -> bool:
    """Whether the number is what a value falls by, "falls 20 %", and not what is left once something has fallen."""
    return bool(_FALLS.search(before)) and not _IS_LEFT.match(after)


def _scales(place: Written, before: str, after: str) -> set[float]:
    """What a value is multiplied by where a number is put on it: "by 0.8", "to 80 %", "reduced by 20 %", "20 % more"."""
    share = place.quantity == "share"
    n = place.bare / 100 if share else place.bare
    down, up = _DOWN.search(before) or _DOWN_AFTER.match(after), _UP.search(before) or _UP_AFTER.match(after)
    if n > 1 and _by_name(before, after):
        return {1 / n}  # "a safety factor of 1.25 on the strengths" never raises one
    if n > 1:
        return {1 / n} if down and not up else {n, 1 / n}
    if share:
        if _TO.search(before) or re.match(r"\s*of\b", after) and not down:
            return {n}
        if re.match(r"\s*of\b", after):  # "has lost 20 % of its strength"
            return {1 - n}
        return {1 + n} if up and not down else {1 - n} if down and (_BY.search(before) or _falls(before, after)) else {n, 1 - n}
    return {n, 1 - n} if down and (_BY.search(before) or not _DOWN.search(before)) else {n}


def _tried(fits: list[Written], scales: dict[int, set[float]]) -> Iterable[tuple[int, list[Written]]]:
    """How many numbers are tried together, with those tried: of numbers that scale alike the first three say all that a hundred do. A pasted table has more
    numbers than are ever put on one value, and among so many two or three come to any value by chance: there each is tried alone, and one worked in with others is asked about."""
    alike: Counter[frozenset[float]] = Counter()
    tried = []
    for p in fits:
        if alike[by := frozenset(scales[p.start])] < 3:
            tried.append(p)
        alike[by] += 1
    return [(size, tried) for size, most in ((1, len(tried)), (2, 150), (3, 40)) if size <= len(fits) and len(alike) <= most]


def _worked_into(read: _Read, puts: list[Written], scales: dict[int, set[float]]) -> dict[int, set[str]]:
    """The paths each number is worked into: the value is one the message or its working writes, times that number and any others put on the same thing."""
    into: dict[int, set[str]] = {p.start: set() for p in puts}
    for entry in read.values:
        if not entry["is"]:
            continue
        quantity, value = entry["is"]
        path = entry["path"]
        fits = sorted((p for p in puts if read.of_side(path, (of := read.subject(p))[0]) and (not of[1] or _kind(path) in of[1])), key=lambda p: (not read.subject(p)[0], p.start))
        lhs = entry["from"]
        bases = [(b.bare / 100 if b.quantity == "share" and not quantity else b.value) for b in (lhs or read.places) if b.quantity == quantity or not quantity and b.quantity == "share"]
        near = {p.start: read.words(p)[2] for p in fits}
        if not lhs:  # the lowered value written out beside the number: "500 MPa, by 0.8, so 400 MPa"
            beside = {read.words(b)[2] for b in read.places if b.quantity == quantity and _near(b.value, value)}
            fits = [p for p in fits if near[p.start] in beside]
            beside = {near[p.start] for p in fits}
            bases = [b.value for b in read.places if b.quantity == quantity and read.words(b)[2] in beside]
        bases = list(dict.fromkeys(bases))
        found = next((some for size, tried in _tried(fits, scales) for some in combinations(tried, size)
                      if any(base and _near(value / base, prod(by)) for base in bases for by in product(*(scales[p.start] for p in some)))), ()) if lhs or quantity else ()
        if not found and lhs and sum(b.quantity == quantity for b in lhs) > 1:  # a sum of several values: the number has to stand in it
            found = tuple(p for p in fits if any(_near(b.bare / 100 if b.quantity == "share" else b.bare, n) for b in lhs for n in (*scales[p.start], p.bare)))
        for p in found:
            into[p.start].add(path)
    return into


def _whole(read: _Read, place: Written, paths: set[str]) -> bool:
    """Whether a number is worked into all it is put on: every strength of the sides named, and of every side where the message says strengths."""
    if not paths:
        return False
    sides, kinds, said = read.subject(place)
    if not kinds or found_in(_ONE_WAY, said) or not sides and not found_in(_ALL, said):
        return not sides or all(any(read.of_side(path, {side}) for path in paths) for side in sides if any(read.of_side(e["path"], {side}) and _kind(e["path"]) in kinds for e in read.values))
    return all(entry["path"] in paths for entry in read.values if entry["is"] and _kind(entry["path"]) in kinds and read.of_side(entry["path"], sides))


def worked_at(sentence: str, values: Iterable[dict[str, Any]], held: dict[str, Any]) -> dict[int, list[str]]:
    """Where each number stands that is worked into every value it is put on, whatever the message calls it, with those values by path: one stated for both
    sides is the laminate's and the patch's."""
    read = _Read(sentence, values, held)
    bare = [p for p in read.places if p.quantity in ("", "share")]
    into = _worked_into(read, bare, {p.start: _scales(p, *read.words(p)[:2]) for p in bare})
    return {p.start: sorted({own for path in into[p.start] for own in ([path.replace("both.", side) for side in ("laminate.", "patch.")] if path.startswith("both.") else [path])})
            for p in bare if read.subject(p)[1] - {"load"} and _whole(read, p, into[p.start])}


def _named_factor(read: _Read, place: Written) -> bool:
    """Whether a number is in a part of the message that names a factor of safety, and can be one."""
    return bool(not read.subject(place)[1] - {"load"} and found_in(_NAMED, read.words(place)[2]) and (place.quantity == "share" or 1 < place.bare <= 20))


# What says that a value is as it was, and what says that a number was measured on something, or in some state, that the scarf's own value is not of.
_STAYS = re.compile(r"\b(?:still|stays?|keep(?:s|ing)?|kept|same|remains?|unchanged|as\s+before)\b", re.I)
_MEASURED = re.compile(r"\b(?:only|hot|warm|cold|wet|dry|moist\w*|humid\w*|soaked|aged|damaged?|test(?:s|ed)?|coupons?|measured|reach\w*|when|after)\b|°", re.I)
_TO_CARRY = re.compile(r"\b(?:to\s+)?(?:carry|take|withstand|bear)\s+(?:(?:a|the|my|our|its|about|stress|load|of)\s+)*$", re.I)
_ASKED = re.compile(r"[^.;!?]*\?")
_A_NAME = r"(?:(?:the|a|an|its|our|my|old|present|current|earlier|previous|about)\s+)*"
_REPLACED = re.compile(rf"\b(?:instead\s+of|in\s+place\s+of|rather\s+than|not|no\s+longer|replac(?:e|es|ing)|used\s+to\s+be|previously)\s+{_A_NAME}$", re.I)
_FROM = re.compile(rf"\bfrom\s+{_A_NAME}$", re.I)
# A range, a statistic or a condition: a number beside one is a result of something, and not a value that was replaced (VR-784).
_SPREAD = re.compile(r"\b(?:rang\w*|var(?:y|ies|ied|ying|iation)|scatter\w*|spread\w*|between|any(?:where|thing)|some(?:where|times)|either|lowest|highest|weak\w*|worst|low|min(?:imum)?|max(?:imum)?|averag\w*|(?<!\bi )mean|"
                     r"typical\w*|batch\w*|lots?|specimens?|basis|bounds?|band|tolerance|depend\w*|tends?|seems?|except\w*|apart|mostly|mainly|elsewhere|edges?|middle|corners?|holes?|grain|direction|temperature|room|heat\w*|cool\w*)\b|±|\+/-", re.I)
_I_CHANGE = re.compile(r"\bwhen\s+(?=(?:i|we|you)\b)", re.I)  # "what happens when I raise it" is no condition the number was measured in
# What tells somebody to change a value, and what comes right after it: "The strengths change from 500 MPa" and "Increase in strength" tell nobody to.
_THING = r"(?:the|a|an|its|it|my|our|your|this|that|both|from|[A-Z]\d\w*|\d|adhesive|film|laminate|plate|patch|strength|modulus|thickness|load|stress|ply|shear|tension|compression)\b"
_ORDER = re.compile(rf"(?:(?:^|\b(?:please|let['’]?s|i|we|you|(?:want|like|need|going)\s+to))\W*(?:(?:now|also|just|then)\s+)?(?:change|raise|increase|reduce|decrease|update|upgrade|correct|switch)(?:\s+(?:up|down))?\s+(?={_THING})"
                    r"|(?:(?:^|[,:]|\b(?:please|and|then|now|let['’]?s|i|we|you|to))\W*(?:change|raise|increase|reduce|decrease|lower|drop|cut|double|halve|update|upgrade|correct|switch)|\b(?:chang|rais|increas|reduc|decreas|lower)ing)\s+(?=(?:the|its|it|my|our|your|this|both)\b))", re.I)
_GO = re.compile(r"(?:(?:^|\b(?:please|let['’]?s|i|we|you|(?:want|like|need|going)\s+to))\W*(?:(?:now|also|just|then)\s+)?|[,:]\s*)(?:(?:go|move)\b|(?:take|bring)\s+(?=(?:the|it|its|our|my)\b))", re.I)  # with "from" beside the number alone: "take 500 MPa to 700 MPa" is a range
# The thing and its value, which is all that may stand between that and the number: "raise the strength, which runs from", "change it to 500 MPa to 700 MPa" and "update the plate: 500 MPa to 700 MPa" say more.
_NAMES = (r"(?:(?:the|a|an|its|it|my|our|your|this|that|both|old|present|current|existing|original|of|value|strengths?|allowables?|modulus|stiffness|thickness|loads?|stress|tension|tensile|compression|compressive|"
          r"shear|ply|plies|fib(?:re|er)s?|matrix|transverse|adhesive|film|glue|laminate|plate|patch|skin|panel|parent|repair|scarf|bond(?:line)?|[FEG]\d\w*|~+)(?:['’]s)?(?:\s+|$))*")
_ITS_VALUE = re.compile(rf"\s*{_NAMES}(?:(?:up|down)\s+)?(?:from\s+{_NAMES})?", re.I)
_TOLD = re.compile(r"\b(?:is|was|are|were|been|gets?)\s+(?:changed|raised|increased|reduced|decreased|lowered|updated|upgraded|corrected)\b", re.I)
_LOAD_GOES = re.compile(r"\bloads?\s+(?:now\s+)?(?:goes|went|changes|rises|drops|falls|increases|decreases)\b", re.I)
_TO_NEXT = re.compile(rf"^\s*{_NAMES}(?:(?:up|down)\s+)?(to|becomes?|->|→)\s+(?:(?:a|an|the)\s+)?$", re.I)
# How the words go on after a number that is changed. Whatever else follows, "near the hole", "of the laminate", ", unless it is worn", may make it one of a place, a part or a case.
_ENDS = re.compile(rf"^\s*(?:(?:thick|one|now|instead|any\s?more)\s*)*(?!of\b){_NAMES}(?:thick\s*)?(?:for\s+(?:the|both|my|our|this)\s+{_NAMES})?"
                   r"(?:$|,?\s*(?:(?:and|so|but|then|now)\s+)*(?:(?:it\s+is|it['’]s|now|but)?\s*$|(?:what|how|which|tell|give|show|is|does|can|will|keep|make|use|set|change|raise|please|help|matter)\b))", re.I)
_WITH = re.compile(rf"^\s*{_NAMES}(?:with|by|to)\s+(?:(?:a|an|the|one|of)\s+)*$", re.I)  # "replace the 3 mm plate with a 4 mm one"
_WAS = re.compile(rf"(?:^|[,:]|\b(?:and|but)\b)\s*(?:it|that|(?:the|my|our|its)\s+{_NAMES})\s*was\s+{_A_NAME}$", re.I)
_NOW = re.compile(rf"\b(?:now\s+(?:it\s+)?(?:(?:is|at|has|holds)\s+)?|(?:make|set|change|raise|increase|lower|reduce)\s+(?:it|them|that|this)\s+(?:to\s+)?){_A_NAME}$", re.I)
_NOW_AFTER = re.compile(r"^\s*(?:[a-z-]+\s+)?now\b", re.I)

# Every word a sentence may say beside its two numbers, for the old one to be passed over: the thing, its value and the change, and after them what is asked next. Any other word, "at the
# pad-up", "under impact", "across the width", may make the new value one of a place or a case, so it names the number: a word nobody thought of costs a press and is never silent.
_PLAIN = frozenset("""the a an its it it's that's my our your this that both old new present current existing original of value strength strengths allowable allowables modulus stiffness thickness load loads stress
    tension tensile compression compressive shear ply plies fibre fibres fiber fibers matrix transverse adhesive film glue laminate plate plates patch skin panel parent repair scarf bond bondline slope slopes
    please let let's lets us i we you i'd we'd want like need going would could can should to change changed changing raise raised raising increase increased increasing reduce reduced reducing decrease decreased decreasing
    lower lowered lowering update updated upgrade upgraded correct corrected switch swap replace replaces replaced replacing go goes went rises falls drops increases decreases changes move take bring make set use keep from
    instead rather than not no longer previously used be becomes become is are was were been has have now then also just so and but what how about sorry mean""".split())
_ASKS = _PLAIN | frozenset("""which does do will it'll tell give show me much long far must carry carries hold holds take takes fail fails first largest maximum load length need needs enough ok help matter new with by for in answer
    result if""".split())
_PHRASES = re.compile(r"\bin\s+(?:place\s+of|tension|compression|shear)\b|\bwhat\s+(?:happens\s+)?(?:if|when)\b|\b(?:up|down)\s+(?=(?:to|from)\b)|\b(?:cut|drop|double|halve)\s+(?=(?:the|its|my|our|your|this|both)\b)|\bas\s+(?=#)|#\s+(?:thick|one)\b|\b[FEG]\d\w*", re.I)
_ONE_OF_SOME = re.compile(r"\bnew\s+(?:plates|plies|loads|strengths)\b|\b(?:can|could|would)\s+be\b|\b(?:the|which)\s+(?:lower|lesser|smaller)\b", re.I)
_BEGINS = re.compile(r"[.!?]\s+(?=[A-Z\d])")


def _says_only_the_change(read: _Read, first: Written, second: Written) -> bool:
    """Whether the whole sentence two numbers stand in says nothing but one thing, its value and its change."""
    begin = max((m.end() for m in _BEGINS.finditer(read.sentence) if m.end() <= first.start), default=0)
    end = min((m.start() + 1 for m in _BEGINS.finditer(read.sentence) if m.start() >= second.stop), default=len(read.sentence))

    def plain(start: int, stop: int, words: frozenset[str]) -> str | None:
        text = read.sentence[start:stop].replace("’", "'")
        for p in read.places:
            if start <= p.start and p.stop <= stop:
                text = text[:p.start - start] + "#".ljust(p.stop - p.start) + text[p.stop - start:]
        left = _PHRASES.sub(" ", re.sub(r"'s\b(?<!it's)(?<!that's)(?<!let's)", "", text, flags=re.I))
        return text if all(word.lower() in words for word in re.findall(r"[^\W\d_]+(?:'[a-z]+)?", left)) else None

    middle_end = second.start
    if swap := re.search(r"\b(?:with|by)\s+(?:(?:a|an|the|one|of)\s+)*$", read.sentence[first.stop:second.start], re.I):
        middle_end = first.stop + swap.start()
    front, middle, tail = plain(begin, first.stop, _PLAIN), plain(first.start, middle_end, _PLAIN), plain(second.start, end, _ASKS)
    if front is None or middle is None or tail is None or _ONE_OF_SOME.search(read.sentence[begin:end]):
        return False
    said = front + middle  # "if the load is lowered the strength is 700 MPa instead of 500 MPa" is of two things
    return sum(bool(words.search(re.sub(r"\bpl(?:y|ies)\b", "", said, flags=re.I))) for words in _SIDES.values()) <= 1 and sum(bool(words.search(said)) for kind, words in _KINDS.items() if kind != "slope") <= 1 and bool(_ENDS.search(read.words(second)[1]))


def _is_old(read: _Read, place: Written, held: dict[str, Any]) -> bool:
    """Whether a number is the old value of the very thing this message states anew, and its words change it into that: "raise it from 35 MPa to 45 MPa", "4 mm instead of 3 mm".
    Both are needed. Where the words only tell of two numbers, "ranges from 500 MPa to 700 MPa", "the weakest was 500 MPa", "goes from 35 MPa hot to 45 MPa cold", the lower one
    may be the one that counts, so it is left out and named (VR-784): a change named for nothing costs a press, a lower strength passed over reads high."""
    anew = [entry for entry in read.values if entry["is"] and entry["is"][0] == place.quantity]
    was = {path for entry in anew for path in ([entry["path"].replace("both.", side) for side in ("laminate.", "patch.")] if entry["path"].startswith("both.") else [entry["path"]])}
    if not any(q == place.quantity and _near(abs(n), place.value) for path in was for side, _, key in [path.partition(".")] for q, n in _held_numbers((held.get(side) or {}).get(key))):
        return False
    before, after, part = read.words(place)
    if found_in(_SPREAD, part) or _MEASURED.search(_I_CHANGE.sub("", part)):
        return False
    new = [p for p in read.places if p.quantity == place.quantity and any(_near(abs(entry["is"][1]), p.value) for entry in anew)]
    if not any(_says_only_the_change(read, *sorted((p, place), key=lambda one: one.start)) for p in new):
        return False
    if _REPLACED.search(before):
        return bool(_ENDS.search(after) or re.search(r"\breplac\w+\s+[^,:]*$", before, re.I) and _WITH.search(after))
    if _WAS.search(before):
        of = lambda text: {side for side, words in _SIDES.items() if words.search(text)}  # "the patch was 500 MPa and the plate is now 700 MPa" is two things
        return bool(_ENDS.search(after)) and any((_NOW.search(ahead) or _NOW_AFTER.search(behind)) and (not of(before) or not of(ahead) or bool(of(before) & of(ahead))) for ahead, behind, _ in map(read.words, new))
    last = next((p for p in reversed(read.places) if p.stop <= place.start), None)
    if last in new and _FROM.search(before):  # "go up to 45 MPa from 35 MPa"
        ahead = read.words(last)[0]
        return bool(_ENDS.search(after) and _TO.search(ahead) and (_GO.search(ahead) or _ORDER.search(ahead)))
    following = next((p for p in read.places if p.start >= place.stop), None)
    to_new = _TO_NEXT.search(after) if following in new else None
    if not to_new:
        return False
    if not _ENDS.search(read.words(following)[1]):
        return False
    orders = [*_ORDER.finditer(before + "0"), *(_GO.finditer(before) if _FROM.search(before) else ())]
    return bool(any(_ITS_VALUE.fullmatch(before[order.end():]) for order in orders)
                or to_new[1].lower().startswith("become") or _TOLD.search(before) or place.quantity in ("line", "force") and _LOAD_GOES.search(before))


def numbers_unused(sentence: str, values: Iterable[dict[str, Any]], held: dict[str, Any], counted: Iterable[int] = ()) -> list[tuple[Written, str]]:
    """Every number of a message that no value of its plan uses, with the server's reason. `values`: as the plan states and compares them, with what each was
    worked from; `held`: the scarf as it stood; `counted`: where the numbers stand that are read as a factor on the load, which have an answer of their own."""
    read, counted = _Read(sentence, values, held), set(counted)
    out: list[tuple[Written, str]] = []
    plies = [float(len(angles)) for layup in read.layups if (angles := layup_angles(layup))]
    stated = [entry["is"] for entry in read.values if entry["is"]] + [(b.quantity, b.value) for entry in read.values for b in entry["from"]]
    bare = [p for p in read.places if p.quantity in ("", "share") and p.start not in counted and not (not p.quantity and p.bare.is_integer() and not ends_at(_BY, read.sentence, p.start) and _COUNTS.match(read.sentence[p.stop:]))]
    stated += [("length", n * entry["is"][1]) for entry in read.values if entry["path"].endswith("ply_thickness") and entry["is"] for n in plies]  # the laminate's own thickness, beside its plies
    # a number of a list whose unit is written at its end, "440, 800 and 260 MPa", and "2050/1250 MPa"
    with_unit = [abs(float(e["value"])) for e in read.values if e["is"] and e["is"][0]] + [b.bare for e in read.values for b in e["from"] if b.quantity not in ("", "share")]
    for p in list(bare):
        parts = re.fullmatch(r"([\d.]+)\s*/\s*([\d.]+)", read.sentence[p.start:p.stop].strip())
        if not p.quantity and _LISTED_ON.match(read.sentence[p.stop:]) and any(_near(n, p.bare) for n in with_unit) \
                or parts and all(any(_near(n, float(m)) for n in with_unit) for m in parts.groups()):
            bare.remove(p)
    # a piece of a longer number, "two hundred times the load", is used by no value: its own is not what the sentence says
    pieces = {p.start for p in number_pieces(read.sentence)}
    out += [(p, NOT_USED) for p in bare if p.start in pieces]
    bare = [p for p in bare if p.start not in pieces]
    # a value with no unit is one number of the message, and that number is no other value: the one its own words name first
    slopes = [w.bare for m in _OTHER.finditer(read.sentence) for w in _scarf_numbers(m[0])]
    for entry in read.values:  # the factor on the load has its number among those counted: the same number written again is another one
        entry["placed"] = entry["path"] == "safety.factor" and bool(entry["is"]) and any(p.start in counted and _near(p.bare, entry["is"][1]) for p in read.places)
    for own_words in (True, False):
        for entry in read.values:
            if not entry["is"] or entry["from"] or entry.get("placed"):
                continue
            kind, value = _kind(entry["path"]), float(entry["value"])
            for p in bare:
                if not (_near(value, p.bare) and not p.quantity or not entry["is"][0] and p.quantity == "share" and _near(value, p.bare / 100)):
                    continue
                named = any((words := _KINDS.get(kind)) and words.search(text) for text in read.words(p)[:2])
                if named if own_words or entry["is"][0] else not (kind == "slope" and any(_near(value, n) for n in slopes)):
                    entry["placed"] = True
                    bare.remove(p)
                    break
    into = _worked_into(read, bare, {p.start: _scales(p, *read.words(p)[:2]) for p in bare})
    # a factor of safety stated later settles only what the words call one: "factored by 0.8" with nothing named is none
    out += [(p, NO_FACTOR if _named_factor(read, p) else NOT_USED) for p in bare if not _whole(read, p, into[p.start])]
    worked = {path for paths in into.values() for path in paths}
    for p in read.places:
        if p.quantity in ("", "share") or any(q == p.quantity and _near(abs(n), p.value) for q, n in stated) or any(not e["is"][0] and _near(abs(float(e["value"])), p.bare) for e in read.values if e["is"]):
            continue
        if any(e["path"] in worked and not e["from"] and e["is"][0] == p.quantity for e in read.values if e["is"]):  # "500 MPa, by 0.8, so 400 MPa"
            continue
        pair = re.match(r"([\d.]+)\s*/\s*([\d.]+)", read.sentence[p.start:p.stop])
        if pair and all(any(_near(n, float(m)) for n in with_unit) for m in pair.groups()):
            continue
        if _is_old(read, p, held):
            continue
        out.append((p, HELD_ALREADY if any(q == p.quantity and _near(abs(n), p.value) for q, n in read.held) else NOT_USED))
    known = [abs(n) for _, n in (*stated, *read.held)] + plies
    known += [abs(float(n)) for layup in read.layups for n in re.findall(r"\d+(?:\.\d+)?", layup)]
    for m in _OTHER.finditer(read.sentence):
        for w in _scarf_numbers(m[0]):
            if w.bare != 1 and not ends_at(_CALLS_IT, read.sentence, m.start()) and not any(_near(n, w.bare) or n and _near(1 / n, w.bare) for n in known):
                out.append((Written(m.start(), m.end(), w.quantity, w.value, w.bare), NOT_USED))
    return sorted(out, key=lambda one: one[0].start)


def _at(table: dict[str, Any], path: str) -> float:
    """A value of the scarf by its path: the patch's own, or the laminate's where it has none of its own."""
    side, _, key = path.partition(".")
    rows = [table.get(side), table.get("laminate")] if side == "patch" else [table.get(side)]
    return abs(float(next((row[key] for row in rows if isinstance(row, dict) and row.get(key) is not None), 0)))


def lowers_a_strength(needs: dict[str, list[float]] | None, table: dict[str, Any]) -> bool:
    """Whether what a left-out number needs (`unused_needs`) is a strength below the one the scarf has, whichever way its words are read."""
    return bool(needs) and all(_kind(path) == "strength" and do and max(do) < _at(table, path) for path, do in needs.items())


def _worked_values(table: dict[str, Any]) -> dict[str, Any]:
    """Every value the scarf is worked with, by path: the patch's own, or the laminate's where it is what was removed, however the table keeps them. A thickness or a layup of the
    patch that is not the whole laminate's is marked where the scarf goes only part of the way through: it is not the cut's then."""
    laminate, patch, scarf = (dict(table.get(name) or {}) for name in ("laminate", "patch", "scarf"))
    if set(patch) - UNSTATED:
        own = patch_row(table)
        of_its_own = {key for key in ("thickness", "layup") if key in patch and key not in table.get("both", [])} if {"depth", "plies_removed"} & set(scarf) else set()
        if "thickness" not in of_its_own and own.get("thickness") == laminate.get("thickness"):
            own = {key: value for key, value in own.items() if key != "thickness"}  # as thick as what was removed
        own |= {f"{key} of its own": True for key in of_its_own}
    else:
        own = {key: value for key, value in laminate.items() if key not in UNSTATED} | {key: value for key, value in patch.items() if key != "as_laminate"}
    rows = {key: row if isinstance(row, dict) else {"": row} for key, row in table.items() if key != "both"} | {"laminate": laminate, "patch": own}
    return {f"{of}.{key}": value for of, row in rows.items() for key, value in row.items() if key != "as_laminate"}


def only_lowers(first: dict[str, Any], second: dict[str, Any], needs: dict[str, list[float]]) -> bool:
    """Whether a second plan's scarf is worked with the first's values in everything but the strengths `needs` names, each as it was or at a value that would do. The strength of
    a patch that is what was removed may go with the laminate's."""
    was, now = _worked_values(first), _worked_values(second)
    follows = not set(first.get("patch") or {}) - UNSTATED
    for path in {*was, *now}:
        if was.get(path) == now.get(path):
            continue
        would_do = [*needs.get(path, []), *(needs.get(path.replace("patch.", "laminate."), []) if follows else [])]
        if not isinstance(now.get(path), (int, float)) or not any(_near(abs(now[path]), value) for value in would_do):
            return False
    return True


def _keys(read: _Read, place: Written, table: dict[str, Any]) -> list[str]:
    """The values of the scarf a number is said of, each by its path; none where the words can mean one or another."""
    sides, kinds, said = read.subject(place)
    kinds = kinds or {kind for kind, words in _OF_KIND.items() if found_in(words, read.words(place)[2])}
    rows = {**table, "patch": patch_row(table)}
    own_patch = bool(set(rows["patch"]) - {"name", "thickness"}) and not (table.get("patch") or {}).get("as_laminate")
    found = [f"{side}.{key}" for side, row in rows.items() if isinstance(row, dict) for key, value in row.items()
             if isinstance(value, (int, float)) and not isinstance(value, bool) and scarf_path(f"{side}.{key}") and _kind(f"{side}.{key}") in kinds]
    if "patch" not in sides and not own_patch:  # the laminate's own put back: what is said of one is said of the other
        found = [path for path in found if not path.startswith("patch.") or path.partition(".")[2] in (table.get("patch") or {})]
    elif not own_patch and {"patch", "laminate"} & sides:
        found += [path.replace("laminate.", "patch.") for path in found if path.startswith("laminate.") and path.replace("laminate.", "patch.") not in found]
    whole = found_in(_ALL, said)
    if sides:
        own = [path for path in found if path.partition(".")[0] in sides]
        others = [path for path in found if path.partition(".")[0] not in _SIDES]  # the scarf's slope, the load: no side's
        found = own or (others if len(others) == 1 else [])
    if kinds & {"strength", "modulus"}:
        for ways in _WAYS:
            named = [keys for words, keys in ways if found_in(words, said)]
            if named:
                found = [path for path in found if any(path.partition(".")[2] in keys for keys in named)]
        if any(found_in(words, said) and not any(path.partition(".")[2] in keys for path in found) for ways in _WAYS for words, keys in ways):
            return []  # it names one that is not among them: "0.8 of the fibre strength and of the shear strength"
    return found if sides or whole or len(found) == 1 else []


def _said_again(read: _Read, place: Written, table: dict[str, Any], system: dict[str, Any]) -> bool:
    """Whether a number the scarf has is that value said again, "the 3 mm plate", so that nothing is left out: the value its words name, by its side, its kind and its way,
    is this one, and no other it can mean is another number. "The laminate only holds 35 MPa" is not the adhesive's 35, a strength in tension not the one in compression,
    and a stress with neither a side nor a kind may be anything's: it is said again only as the stress that is to be carried."""
    sides, kinds, _ = read.subject(place)
    rows = {name: _written(name, row, system) for name, row in table.items() if isinstance(row, dict)}
    is_ = {f"{name}.{key}": value for name, row in rows.items() for key, written in row.items() if scarf_path(f"{name}.{key}") for q, value in _held_numbers(written) if q == place.quantity}
    before, after, part = read.words(place)
    if place.quantity == "stress" and not sides and not kinds:
        kinds = {"load"} if _TO_CARRY.search(before) and _ASKED.match(read.sentence[place.stop:]) and not found_in(_MEASURED, part) else {"nothing"}
    named = [keys for ways in _WAYS for words, keys in ways if words.search(before) or words.search(after)] or [keys for ways in _WAYS for words, keys in ways if found_in(words, part)]
    can = {path: value for path, value in is_.items() if read.of_side(path, sides) and (not kinds or _kind(path) in kinds) and (_kind(path) not in ("strength", "modulus") or all(path.partition(".")[2] in keys for keys in named))}
    has = [path for path, value in can.items() if _near(abs(value), place.value)]
    if not has or _kind(has[0]) not in ("strength", "modulus") or found_in(_STAYS, part) and not found_in(_MEASURED, part) and (sides or kinds):
        return bool(has)
    return all(_near(abs(value), place.value) for path, value in can.items() if _kind(path) in {_kind(one) for one in has})


_MOST_WAYS = 4096  # of putting the numbers left out on one value: a pasted table has more of them than time allows, and none of them tells what is meant


def unused_needs(sentence: str, values: Iterable[dict[str, Any]], held: dict[str, Any], table: dict[str, Any], left: list[tuple[Written, str]]) -> list[dict[str, list[float]] | None]:
    """For each number left out (`numbers_unused`), what the values of the scarf, by path and in its own units, have to be for it to be used, each a list of
    what would do; none where that cannot be told, as of a number put on a slope, a size or a load. `table`: the scarf after the plan. An empty one is met already: a number the scarf has."""
    read, system = _Read(sentence, values, held), UNIT_SYSTEMS.get(table.get("units"), UNIT_SYSTEMS["mm-MPa"])
    worked = [entry["path"] for entry in read.values if entry["from"]]
    out: list[dict[str, list[float]] | None] = []
    pieces = number_pieces(sentence)
    put: dict[str, list[tuple[int, set[float]]]] = {}  # the numbers put on one value: it is used with all of them in it
    for n, (p, reason) in enumerate(left):
        out.append(None)
        if reason == NO_FACTOR or not p.value or any(p.start == piece.start for piece in pieces):
            continue
        kinds, slope = read.subject(p)[1], _OTHER.search(sentence[p.start:p.stop])
        paths = _keys(read, p, table)
        if p.quantity not in ("", "share"):
            if reason == HELD_ALREADY and _said_again(read, p, table, system):
                out[n] = {}
                continue
            if not kinds:
                if p.quantity == "line":
                    paths = ["applied.load"]
            elif kinds == {"load"} and p.quantity in ("line", "stress"):
                paths = ["applied.load" if p.quantity == "line" else "applied.stress"]
            units = {path: _measured(str(system[kind][1]), 1.0) if (kind := scarf_kind(path)) in system else ("", 1.0) for path in paths}
            if paths and all(quantity == p.quantity for quantity, _ in units.values()):
                before, after = read.words(p)[:2]
                down, up = (bool(words.search(before) or re.match(r"\W*(?:\w+\W+){0,2}?" + words.pattern, after, re.I)) for words in (_DOWN, _UP))
                taken_off = _BY.search(before) or _LOSES.search(before) or _falls(before, after) or _TAKEN_OFF.match(after)
                if _TO.search(before) and not _TAKEN_OFF.match(after) or not (down or up or taken_off):
                    out[n] = {path: [p.value / size] for path, (_, size) in units.items()}
                elif taken_off and down != up and all(_at(table, path) > p.value / size for path, (_, size) in units.items()):  # "reduced by 60 MPa" is an amount, and not the value; where it may be either, nothing is told
                    out[n] = {path: [_at(table, path) + (p.value if up else -p.value) / size] for path, (_, size) in units.items()}
            continue
        if any(read.of_side(path, {key.partition(".")[0]}) and path.partition(".")[2] == key.partition(".")[2] for path in worked for key in paths):
            continue  # what it was worked from is not in the scarf any more
        before, after, part = read.words(p)
        # a value with no unit is the number itself, "a plastic strain of 0.3", unless it is put on what the scarf has, "a strain lower by 0.3"
        itself = paths and kinds and kinds <= {"slope", "strain", "nu"} and not any(words.search(part) for words in (_BY, _DOWN, _UP, _PUT))
        if slope and kinds != {"slope"}:
            continue
        if slope or itself:
            n_is = p.bare / 100 if p.quantity == "share" else 1 / p.bare if kinds == {"slope"} and p.bare < 1 else p.bare
            out[n] = {path: [n_is] for path in paths} or None
        elif paths and all(_kind(path) in _PUT_ON for path in paths):
            out[n] = {}
            for path in paths:
                put.setdefault(path, []).append((n, _scales(p, before, after)))
    for path, numbers in put.items():
        if prod(len(scales) for _, scales in numbers) > _MOST_WAYS:
            for n, _ in numbers:
                out[n] = None
            continue
        do = sorted({float(f"{_at(table, path) * prod(by):.10g}") for by in product(*(scales for _, scales in numbers))} - {0.0})
        for n, _ in numbers:
            if out[n] is not None:
                out[n][path] = do
    return out


def _written(name: str, row: Any, system: dict[str, Any]) -> Any:
    """A row of the scarf with its units, so that a number of a message is found in it whatever unit that is in."""
    if not isinstance(row, dict):
        return row
    kinds = {key: scarf_kind(f"{name}.{key}") if scarf_path(f"{name}.{key}") else None for key in row}
    return {key: f"{value:.10g} {system[kinds[key]][1]}" if kinds[key] in system and isinstance(value, (int, float)) else value for key, value in row.items() if key != "name"}


__all__ = ["numbers_unused", "unused_needs", "worked_at"]
