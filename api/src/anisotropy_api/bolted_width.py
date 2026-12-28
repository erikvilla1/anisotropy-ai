"""Another width for a bolted joint that already has one (ADR-0236 amendment 15): "the load is 8 kN over the joint's whole 80 mm of width" said of a joint 110 mm wide.
Which width holds, and which one the load goes with, are two facts, and an answer that gives one of them leaves the other open. So a later message with another width is asked for
the joint's width and the whole load on it in one sentence, and only a sentence with both is worked (`both_stated`). Nothing is asked where the load is said to be on each so much
width, or where the message plainly changes the joint. A joint described anew has one statement to go by and is never asked. Widths are compared in millimetres, whatever unit each
is written in. Nothing here computes a result."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from anisotropy_engine.bolted import DIAMETERS, FORCES, across_filled
from anisotropy_engine.units import UNIT_SYSTEMS

from .bolted_words import Written, _measured, _shown, written_in
from .message_text import ends_at, found_in, last_end, last_span, next_start, said_between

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

# where a part of a sentence ends, and a sentence
_PART = re.compile(r",(?!\d)|\b(?:and|with|while|but)\b", re.I)
_ENDS = re.compile(r"(?<=[.?!;])\s+")

# a load that is said to be on so much of the joint, each time over: "on each 80 mm", "on an 80 mm strip", "on 80 mm of its width". "The entire 80 mm strip" may be the joint
_A_STRIP = r"(?:strips?|bays?|runs?)"
_STRIP_BEFORE = re.compile(rf"\b(?:an?|one|any|each|every|per)\s+(?:\w+\s+)?{_A_STRIP}\s+(?:(?!and\b)\w+\s+){{0,3}}$", re.I)
_STRIP_ROUND = re.compile(r"\b(?:an?|one|any|each|every|per)\s+(?:\w+\s+)?$", re.I)
_STRIP_AFTER = re.compile(rf"^\s*-?\s*(?:wide\s+)?{_A_STRIP}\b", re.I)
_ON_ONE = re.compile(r"^\s*(?:wide\s+)?(?:of|in|on)\s+(?:the\s+)?(?:width\s+(?:of|in)\s+)?(?:each|every)\b", re.I)

# a change of the joint: every word from the start of its part of the sentence to the number, and right after it, is one of these. "@n" is the number itself, "@h" the width the
# joint has, "@x" any other. "Now the width it acts on is 80 mm" is none of them, though it says "now": there the number may be the load's
_JOINT = r"(?:it|them|(?:both|the|these|our)\s+(?:(?:two|both|whole|bolted|lap|new)\s+)*(?:joint|lap|plates?|sheets?|splice)|(?:each|every)\s+(?:plate|sheet))"
_ITS_WIDTH = rf"(?:(?:(?:the|its|a)\s+)?(?:(?:whole|full|overall|total|new|joint(?:['’]s)?|lap(?:['’]s)?|plates?['’]?s?)\s+)*width(?:\s+of\s+{_JOINT})?|{_JOINT}['’]s?\s+width)"
_ORDER = r"(?:make|change|set|reduce|increase|cut|trim|widen|narrow|bring|put|shrink|extend)"
_DONE = r"(?:cut|trimmed|widened|narrowed|reduced|changed|increased|made|brought)"
_FROM = r"(?:\s+(?:back|down|up|out))?(?:\s+from\s+@[hx](?:\s+wide)?)?"
_ABOUT = r"(?:\s+(?:only|just))?"
_LEAD = r"(?:(?:please|now|then|so|and|but|instead|sorry|correction|actually|no|oops|also|can\s+you|could\s+you|(?:we|i|they)(?:['’]ve|\s+have)?)\s*[,:]?\s+)*"
_NOW = r"(?:now|actually|really|in\s+fact|instead)"
_TURNS = rf"(?:becomes?|became|will\s+be|should\s+be|should\s+have\s+been|was\s+meant\s+to\s+be|(?:goes|went|grows|shrinks|changes|changed)(?:\s+from\s+@[hx])?\s+to|(?:is|are|was|were|has\s+been|have\s+been)\s+(?:now\s+)?{_DONE}{_FROM}\s+to)"
_WHAT_IF = r"(?:(?:and\s+)?(?:what|how)\s+(?:if|about)|if|suppose|say|imagine|assume|let['’]s\s+say|let)(?:\s+that)?"
_CHANGE = [re.compile(rf"{_LEAD}{form}$", re.I) for form in (
    rf"(?:{_ORDER}|{_DONE})\s+{_JOINT}{_FROM}(?:\s+to|\s+at)?(?:\s+a\s+width\s+of)?{_ABOUT}\s+@n",
    rf"(?:{_ORDER}|{_DONE})\s+{_ITS_WIDTH}{_FROM}(?:\s+to|\s+at)?{_ABOUT}\s+@n",
    rf"(?:make|change|set)\s+[^@.?!;]*(?:@x)?[^@.?!;]*(?:,|\band)\s+{_ITS_WIDTH}(?:\s+(?:to|at|is|be))?{_ABOUT}\s+@n",
    rf"(?:use|take|try|consider|(?:what|how)\s+about|go\s+(?:to|with|for|down\s+to|up\s+to))(?:\s+a\s+(?:(?:joint|lap|plate)\s+)?width\s+of|\s+(?:an?|the))?{_ABOUT}\s+@n",
    rf"(?:{_JOINT}|{_ITS_WIDTH})\s+(?:is|are)\s+{_NOW}{_ABOUT}\s+@n",
    rf"(?:now|instead|sorry|correction|actually|no|oops)\s*[,:]?\s+(?:{_JOINT}|{_ITS_WIDTH})\s+(?:is|are|was|were){_ABOUT}\s+@n",
    rf"(?:{_JOINT}|{_ITS_WIDTH})\s+{_TURNS}(?:\s+a\s+width\s+of)?{_ABOUT}\s+@n",
    rf"{_WHAT_IF}\s+(?:{_JOINT}|{_ITS_WIDTH})\s+(?:is|are|was|were|be|had|has|have)(?:\s+a\s+width\s+of)?{_ABOUT}\s+@n",
    rf"(?:what|how\s+much)\s+(?:load\s+)?(?:would|could|can|will|does)\s+{_JOINT}\s+(?:carry|hold|take|fail\s+at)\s+(?:at|if)(?:\s+(?:it|they)\s+(?:is|are|was|were))?(?:\s+a\s+width\s+of)?\s+@n",
    rf"(?:it|{_JOINT}|{_ITS_WIDTH})\s+(?:is|are)\s+not\s+@h(?:\s+wide)?,?\s+but\s+@n")]
_CUT = re.compile(rf"\b{_JOINT}\s*,?\s+(?:(?:which|that)\s+(?:is|are)\s+)?(?:now\s+)?{_DONE}{_FROM}\s+to{_ABOUT}\s+@n$", re.I)  # "on the joint, now cut down to 80 mm wide"
_TOLD = re.compile(rf"{_LEAD}(?:(?:{_JOINT}|{_ITS_WIDTH})\s+(?:is|are)|i\s+meant|(?:it\s+is\s+)?){_ABOUT}\s*@n$", re.I)  # with the width it has turned down beside it: "80 mm wide, not 110 mm"
_NOT_THE_OLD = re.compile(r"^(?:\s*-?\s*wide(?:\s+(?:joint|lap|plates?|sheets?|splice))?|\s+(?:joint|lap|plates?))?\s*[,(]?\s*(?:and\s+)?(?:not|instead\s+of|rather\s+than|no\s+longer)\s+(?:the\s+)?@h\b", re.I)
_THEN = re.compile(r"^(?:\s*-?\s*wide\b|\s+(?:in|of)\s+width\b|\s+across\b)?(?:\s+(?:plates?|joint|lap|sheets?))?(?:\s+(?:now|instead|overall|please|for\s+(?:the|its)\s+(?:joint['’]s\s+)?width|for\s+(?:both|the)\s+plates))*"
                   r"\s*(?:$|[.,;:?!)]|\b(?:and|with|while|but|not|instead|rather|under|when|does|do|will|can|would|is|are)\b)", re.I)
_KEPT_AT = re.compile(rf"\b(?:keep|leav|hold)\w*\s+(?:(?!width)[\w-]+\s+){{0,4}}?{WIDE_PARTS}\s+at\s+$|\b{WIDE_PARTS}\s+(?:stays?|remains?|(?:is|are)(?:\s+(?:kept|left|held|still))?)\s+at\s+$", re.I)  # "keep the middle plate at 4 mm"
_SAID_WIDE = re.compile(r"^\s*-?\s*wide\b|^\s+(?:in|of)\s+width\b|^\s+across\b|^\s+for\s+(?:the|its)\s+(?:joint['’]s\s+)?width\b", re.I)
_BY_WORKING = re.compile(rf"(?:^|[.,;:?!]\s+|\b(?:and|but|then)\s+){_LEAD}(?:(?:halve|double|widen|narrow|reduce|increase)\s+(?:{_JOINT}|{_ITS_WIDTH})|(?:make|cut)\s+(?:{_JOINT}|{_ITS_WIDTH})\s+(?:half|twice|double)\b)", re.I)
_SHARED = re.compile(r"\b(?:each|every|per|any|strips?|bays?|half)\b", re.I)

# a width of the joint or of a load, in the words round a number that no step takes
_WIDTH_WORD = re.compile(r"\b(?:width|wide|wider|narrow\w*|across|(?:edge|side)\s+to\s+(?:edge|side|the\s+other)|free\s+edges|(?:one|each)\s+side\s+to|w\s*=)", re.I)
_WIDTH_JUST_BEFORE = re.compile(rf"\b(?:{WIDE_PARTS})\s+(?:(?:is|are|of|measures?|cut|trimmed|down|to|only|just)\s+)+$|\ball\s+of\s+(?:its|the)\s+$", re.I)
_LAID = re.compile(rf"\b(?:over|on|across|through|for|at|into|along)\s+(?:(?:about|only|just|nearly)\s+)?(?:an?\s+(?:width\s+of\s+)?|(?:the|this|all)\s+(?:(?:middle|{WIDE_PARTS}['’]s?)\s+)?|its\s+)?$", re.I)
_LAID_ENDS = re.compile(r"^\s*(?:[.,;?!)]|$|(?:of\s+)?(?:width|plate|joint)\b)", re.I)

_LOADED = re.compile(r"\d\s*(?:[kM]?N|lbf?|kips?)\b|\b(?:load\w*|forces?|pull\w*|grip\w*|carr(?:y|ies)|takes?)\b", re.I)
_STROKE = re.compile(r"\d\s*[kM]?(?:N|lbf?|kips?)\s*/\s*((\d+(?:\.\d+)?)\s*(mm|cm|m|in))\b", re.I)

# the one answer that is worked: the joint's width and the whole load on it, from the start of a sentence to its end. "@w" is a length, "@f" a force, "@s" a stress, "@x" any other number
_WHOLE_JOINT = r"(?:it|(?:the|our)\s+(?:(?:whole|bolted|new)\s+)*(?:joint|lap|splice)|(?:the|both)\s+(?:two\s+)?plates)"
_CARRIES = r"(?:(?:must|has\s+to|have\s+to|needs?\s+to)\s+)?(?:carr(?:y|ies)|takes?|holds?)"
_IN_ALL = r"(?:in\s+all|in\s+total|altogether)"
_BOTH = (rf"[\"“]?(?:(?:yes|ok(?:ay)?|sorry|no|right|correct(?:ion)?)\s*[,:.]\s+)?(?:{_WHOLE_JOINT}\s+(?:is|are)|(?:its|the\s+joint['’]s)\s+width\s+is)\s+@w(?:\s*-?\s*wide|\s+in\s+width)?\s*(?:,?\s+and|[,.;])\s+"
         rf"(?:(?:(?:it|they|the\s+(?:joint|lap|plates))\s+)?{_CARRIES}\s+(?:@f\s+{_IN_ALL}|a\s+(?:total|whole)\s+(?:load|force)\s+of\s+@f(?:\s+{_IN_ALL})?)"
         rf"|(?:the|its)\s+(?:whole|total)\s+(?:load|force)(?:\s+on\s+(?:it|the\s+joint))?\s+is\s+@f(?:\s+{_IN_ALL})?|the\s+(?:load|force)(?:\s+on\s+(?:it|the\s+joint))?\s+is\s+@f\s+{_IN_ALL})"
         r"(?:\s*,?\s+(?:please|thanks|thank\s+you))?\s*(?:[.!]+[\"”]?|[\"”]?$)")
# what may stand after it: thanks, a strength asked for later, or a plain question, every word of which is one of these. Any other word may take the answer back, or change the load
_ASKS = (r"(?:does|do|will|can|is|are|what|which|how|where|when|it|they|the|this|that|a|of|at|in|on|and|then|so|ok|okay|joint|lap|plates?|bolts?|holes?|rows?|load|carry|hold|take|takes|fail|fails|failing|break|breaks|"
         r"first|most|safe|strong|enough|margins?|strength|mode|failure|much|its|has|have|by|share|shared|shares|loaded|highest|lowest|smallest|for|be|with|many|needed|need|would)")
_OF_STRENGTH = (r"(?:the|a|its|their|both|each|every|and|of|in|for|to|at|joint|lap|plates?|sheets?|straps?|bolts?|fasteners?|material|metal|aluminium|aluminum|steel|titanium|laminate|composite|members?|inner|outer|middle|"
                r"tensile|tension|shear|bearing|strengths?|modulus|elastic)(?:['’]s?)?")
_REST = (rf"(?:\s*(?:(?:thanks|thank\s+you|please)[.!]*|(?:(?=[^@]*\b(?:strength|modulus|shear|bearing|tension)\b)(?:{_OF_STRENGTH}\s+)*(?:{_OF_STRENGTH}\s*:|(?:is|are))\s*)?@s[.!]?|{_ASKS}(?:,?\s+{_ASKS})*\s*\?))*\s*")
_BOTH_SAID = re.compile(_BOTH + _REST, re.I)
_BEGINS = re.compile(r"(?:^|(?<=[.?!])\s+|\s*\n\s*)", re.M)
_NO_END = re.compile(r"\b(?:e\.g|i\.e|cf|vs|approx|say)\.\s*$", re.I)
_MARKS = {"length": "@w", "force": "@f", "stress": "@s"}


@dataclass
class Both:
    """The joint's width and the whole load on it, as one sentence of the message states them, and where that sentence starts."""

    width: Written
    force: Written
    start: int
    quote: str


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
    after = sentence[place.stop:]
    if ends_at(_SIDES_BEFORE, sentence, place.start) or _SIDE_TO_SIDE.match(after) and re.search(r"\bto\s+(?:the\s+)?(?:side|edge|other)\b", after[:40], re.I):
        return False  # "the free edges are 80 mm apart", "80 mm from side to side"
    return bool(_OTHER_AFTER.match(after) or ends_at(_OTHER_BEFORE, sentence, place.start))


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
    start = last_end(_ENDS, sentence, place.start)
    stop = next_start(_ENDS, sentence, place.stop)
    begin = (last_span(_PART, sentence, start, place.start) or (start, start))[1]
    end = min(next_start(_PART, sentence, place.stop), stop)
    return sentence[begin:end], sentence[start:begin]


def _just_before(pattern: re.Pattern[str], sentence: str, place: Written) -> bool:
    """Whether the number's own sentence has words of the pattern right before the number."""
    return ends_at(pattern, said := sentence[last_end(_ENDS, sentence, place.start):place.start], len(said)) is not None


def each_width(sentence: str, place: Written) -> bool:
    """Whether a load is said to be on each, every or per so much width, or on a strip or a bay so wide."""
    after = sentence[place.stop:]
    if re.match(r"\s*-?\s*wide\b", after, re.I) and ends_at(_EACH, sentence, place.start) and not _REPEAT_AFTER.match(after):  # "each 140 mm wide" is how wide the plates are
        return False
    return bool(ends_at(_EACH, sentence, place.start) or ends_at(_EACH_ALL, sentence, place.start) or _just_before(_REPEAT_BEFORE, sentence, place) or _REPEAT_AFTER.match(after))


def whole_width(sentence: str, place: Written) -> bool:
    """Whether the words beside a width say that it is the joint's: "the joint's whole 80 mm of width", "an 80 mm wide lap", "its width of 80 mm"."""
    after = sentence[place.stop:]

    def before(pattern: re.Pattern[str]) -> bool:
        return ends_at(pattern, sentence, place.start) is not None

    if _another(sentence, place) or before(_EACH) or each_width(sentence, place) or re.match(rf"\s*-?\s*(?:wide\s+)?{PIECES}\b", after, re.I):
        return False
    if _ALL_AFTER.match(after) and (before(_ALL_BEFORE) or before(_ITS_OWN)) or before(_WIDTH_BEFORE) or _WIDE_AFTER.match(after) and before(_IT_IS):
        return True
    return not _SOME_OF_IT.match(after) and bool(_WIDE_AFTER.match(after) and before(_PARTS_BEFORE) or _PART_AFTER.match(after)) and not found_in(_OF_A_STRIP, _clause(sentence, place)[0])


def _marked(text: str, written: Iterable[Written], name: Any) -> str:
    out, at = "", 0
    for w in written:
        out, at = f"{out}{text[at:w.start]}{name(w)}", w.stop
    return out + text[at:]


def both_stated(sentence: str) -> Both | None:
    """The joint's width and the whole load on it, where one sentence states both and nothing after it can change them. The page sends an answer after the message it was asked of, and
    one more after those before, so that the last such sentence is the one that counts."""
    written = written_in(sentence)
    for start in sorted({m.end() for m in _BEGINS.finditer(sentence)}, reverse=True):
        if start >= len(sentence) or ends_at(_NO_END, sentence, start):
            continue
        later = [w for w in written if w.start >= start]
        marked = _marked(sentence[start:], [Written(w.start - start, w.stop - start, w.quantity, w.value, w.bare) for w in later], lambda w: _MARKS.get(w.quantity, "@x"))
        if _BOTH_SAID.fullmatch(marked) and later[0].value > 0 and later[1].value > 0:
            return Both(later[0], later[1], start, sentence[start:later[1].stop])
    return None


def own_width(table: dict[str, Any]) -> float | None:
    """The width the joint was told with, in mm. One bolt's spacing is no width that was told."""
    layout = across_filled(table).get("layout") or {} if table else {}
    return None if layout.get("width_from") == "spacing" else _held(layout.get("width"), table)


def _on_each(sentence: str, place: Written) -> bool:
    """Whether the words beside a width say for certain that a load is on each so much of the joint, and not on all of it."""
    after = sentence[place.stop:]
    if whole_width(sentence, place):
        return False
    wide = re.match(r"\s*-?\s*wide\b", after, re.I) and not _STRIP_AFTER.match(after) and not _ON_ONE.match(after)
    return bool(ends_at(_EACH, sentence, place.start) and not wide or ends_at(_EACH_ALL, sentence, place.start) or _SOME_OF_IT.match(after) or _ON_ONE.match(after)
                or _STRIP_AFTER.match(after) and ends_at(_STRIP_ROUND, sentence, place.start) or _just_before(_STRIP_BEFORE, sentence, place))


def _changed(sentence: str, places: list[Written], held: float) -> bool:
    """Whether the message plainly says that the joint is given this width."""
    if not places:
        return bool(_BY_WORKING.search(sentence))  # "halve the width": the number is worked, and stands nowhere
    for place in places:
        start = last_end(_ENDS, sentence, place.start)
        stop = next_start(_ENDS, sentence, place.stop)
        near = [w for w in written_in(sentence) if start <= w.start < stop]
        def name(w: Written, place: Written = place) -> str:
            return "@n" if w.start == place.start else "@h" if w.quantity == "length" and _alike(w.value, held) else "@x"
        marked = _marked(sentence[start:stop], [Written(w.start - start, w.stop - start, w.quantity, w.value, w.bare) for w in near], name)
        if "@n" not in marked:
            continue
        head, _, tail = marked.partition("@n")
        head += "@n"
        parts = [head, *(head[m.end():].lstrip() for m in re.finditer(r"[,:]\s|\b(?:and|but|with|then)\b", head))]
        if _NOT_THE_OLD.match(tail) and (whole_width(sentence, place) or any(_TOLD.fullmatch(part) for part in parts)):
            return True
        wide = _SAID_WIDE.match(tail) or re.search(r"\b(?:width|to|at|across)\b[^@]*(?:@[hx][^@]*)?@n$", head, re.I)
        if wide and _THEN.match(tail) and (_CUT.search(head) or any(form.fullmatch(part) for part in parts for form in _CHANGE) or re.fullmatch(r"(?:.*[,:]\s*)?I\s+meant\s+@n", head, re.I)):
            return True
    return False


def _said_whole(sentence: str, mm: float, table: dict[str, Any]) -> bool:
    """Whether a message states the joint's new width and the load on it as its only width and its only load, "The joint is 95 mm wide and the load is 14 kN": both facts are there, since
    "The load is 14 kN" alone is the whole load too. Not where the load held so far is one per width, nor where another width, another load or a word more stands in the message."""
    if {"load", "strip"} & set(table.get("applied") or {}):
        return False
    written = [*written_in(sentence), *_over(sentence)]
    if [w.quantity for w in written if w.quantity in ("length", "force")] not in (["length", "force"], ["force", "length"]) or not any(_alike(w.value, mm) for w in written if w.quantity == "length"):
        return False
    return bool(_WHOLE_SAID.fullmatch(_marked(sentence, sorted(written, key=lambda w: w.start), lambda w: _MARKS.get(w.quantity, "@x")).strip()))


_NEW_JOINT = r"(?:it|(?:the|our|this)\s+(?:(?:new|whole|bolted)\s+)*(?:joint|lap|splice)|(?:the|both)\s+(?:(?:two|new)\s+)*plates)"
_ONE_WIDTH = rf"(?:{_NEW_JOINT}\s+(?:is|are)\s+(?:now\s+)?@w(?:\s*-?\s*wide|\s+in\s+width|\s+across)|(?:(?:the|its|the\s+joint['’]s)\s+)?(?:new\s+)?width\s*(?:is|of|:|=)?\s*(?:now\s+)?@w|{_ORDER}\s+{_NEW_JOINT}(?:\s+to)?\s+@w(?:\s*-?\s*wide)?)"
_ONE_LOAD = rf"(?:(?:the|its)\s+(?:(?:new|total|whole)\s+)*(?:load|force)(?:\s+on\s+(?:it|the\s+joint))?\s*(?:is|of|:|=)?\s*(?:now\s+)?@f|(?:(?:{_NEW_JOINT})\s+)?(?:now\s+)?{_CARRIES}\s+(?:a\s+(?:load|force)\s+of\s+)?@f)(?:\s+{_IN_ALL})?"
_WHOLE_SAID = re.compile(rf"(?:(?:now|so|ok(?:ay)?|sorry)\s*,?\s+)?(?:{_ONE_WIDTH}(?:\s*[,.;]?\s+(?:and\s+|with\s+(?=the|a\b))?)(?:{_ONE_LOAD}|a\s+(?:load|force)\s+of\s+@f)|{_ONE_LOAD}(?:\s*[,.;]?\s+(?:and\s+)?{_ONE_WIDTH}|\s+on\s+(?:the|a)\s+@w\s*-?\s*wide\s+(?:joint|lap|splice)))\s*(?:[.!]+|$|(?=\n))" + _REST, re.I)


def _over(sentence: str) -> list[Written]:
    """The lengths that a load is written over with a stroke, "9 kN/80 mm", which are no numbers of their own to `written_in`."""
    return [Written(m.start(1), m.end(1), *_measured(m[3], float(m[2])), float(m[2])) for m in _STROKE.finditer(sentence)]


def _of_a_width(sentence: str, place: Written) -> bool:
    clause = _clause(sentence, place)[0]
    laid = _LAID_ENDS.match(sentence[place.stop:]) and ends_at(_LAID, sentence, place.start) and any(w.quantity in ("force", "line") for w in written_in(sentence))
    return (whole_width(sentence, place) or _on_each(sentence, place) or each_width(sentence, place) or bool(laid)
            or any(w.quantity == "force" for w in written_in(clause))  # "80 mm carries 9 kN"
            or said_between(_WIDTH_WORD, sentence, last_end(_ENDS, sentence, place.start), place.start) or _just_before(_WIDTH_JUST_BEFORE, sentence, place)
            or found_in(_WIDTH_WORD, clause) is not None or ends_at(_WIDTH_JUST_BEFORE, clause, len(clause)) is not None)


def _beside_a_load(sentence: str, place: Written, table: dict[str, Any]) -> bool:
    """Whether a length that no step takes stands in a sentence of a load, whatever its words: "4 kN with 80 mm loaded", "the patch it is on is reduced to 80 mm". One no bigger than a
    bolt is no width."""
    start = last_end(_ENDS, sentence, place.start)
    whole = sentence[start:next_start(_ENDS, sentence, place.stop)]
    return found_in(_LOADED, whole) is not None and place.value > (_held((table.get("bolt") or {}).get("diameter"), table) or 0.0)


def _of_a_thickness(sentence: str, place: Written, entries: Iterable[dict[str, Any]], table: dict[str, Any]) -> bool:
    """Whether a length that would be the joint's whole width is how thick its plates are: "on the 5 mm plates", "over the full 5 mm of plate thickness",
    "keep the middle plate at 5 mm". A joint less than two bolts wide
    is none, so that only such a length is let go, and never one with a word of width beside it."""
    if place.value >= 2 * (_held((table.get("bolt") or {}).get("diameter"), table) or 0.0) or not (whole_width(sentence, place) or ends_at(_KEPT_AT, sentence, place.start)) or _SAID_WIDE.match(sentence[place.stop:]) or re.search(r"\bwidth\s+(?:\w+\s+){0,3}$", sentence[:place.start], re.I):
        return False
    held = [_held((member or {}).get("thickness"), table) for member in (table.get("members") or {}).values()]
    said = [_length(entry) for entry in entries if str(entry.get("path")).endswith(".thickness")]
    return any(mm is not None and _alike(place.value, mm) for mm in [*held, *said])


def _question(new: str, table: dict[str, Any]) -> str:
    system = UNIT_SYSTEMS[table["units"]]
    unit, force = system["length"][1], {"N": "kN"}.get(FORCES[system["N"][1]][1], FORCES[system["N"][1]][1])
    return (f"The joint is {across_filled(table)['layout']['width']:.6g} {unit} wide so far, and this message gives {new}. How wide is the joint, and what is the whole load on it? "
            f'Give both in one sentence, like this: "The joint is ... {unit} wide and carries ... {force} in all."')


def another_width(entries: list[dict[str, Any]], sentence: str, table: dict[str, Any], others: Iterable[dict[str, Any]] = ()) -> tuple[list[dict[str, Any]], str | None, bool]:
    """The entries of a description, the question to ask back where the message gives another width than the joint has and does not say for certain what it is the width of, and
    whether whose width a force is on is settled here. `table`: the joint before the message, empty for one described anew. `others`: the entries of the plan's other steps."""
    held = own_width(table)
    if held is None:
        return entries, None, False
    at = {entry["path"]: entry for entry in entries}
    own, on = at.get("layout.width"), at.get("applied.width")
    own_m, on_m = _mm(own, table, entries), _mm(on, table, entries)
    settled, judged = None, []
    for entry, mm in ((own, own_m), (on, on_m)):
        if entry is None or mm is None:
            continue
        judged += [w.value for w in written_in(str(entry["worked"]).split("=")[0])] if entry.get("worked") else [mm]
        if _alike(mm, held) or entry is on and own is not None and not _alike(own_m or 0.0, held):  # beside a joint that is given another width, the load's is read as ever
            continue
        found = _places(sentence, entry, mm)
        places = [w for w in found if not _another(sentence, w)] or found
        if places and not any(whole_width(sentence, w) for w in places) and all(_on_each(sentence, w) for w in places):
            continue  # a load on each so much width, wherever the plan puts it
        discussed = "strip" in (table.get("applied") or {}) and _alike(_held(table["applied"]["strip"], table) or 0.0, mm)
        if entry is on and discussed and not any(whole_width(sentence, w) for w in places):
            continue  # what the load now held is on was asked, and this answers it
        whole = _said_whole(sentence, mm, table)
        if not (whole or _changed(sentence, places, held)) or entry is on and any(w.quantity == "force" and _SHARED.search(_clause(sentence, w)[0]) for w in written_in(sentence)):
            return entries, _question(_shown(entry), table), False
        if entry is on or whole:  # the joint is changed, though the plan calls the number the load's width
            settled = [*(one for one in entries if one not in (on, own) and one["path"] != "applied.width_is"), {**entry, "path": "layout.width"},
                       *([{"path": "applied.width_is", "value": "joint", "unit": None}] if "applied.force" in at else [])]
    # a width that no step takes. One that another value of the plan has is that value, unless the words say that it is the joint's
    taken = {"width": [], "load": [], "other": []}
    for entry in [*entries, *others]:
        path, mm = str(entry.get("path")), _length(entry)
        kind = "load" if path.startswith("applied.") else "width" if path == "layout.width" else "other"
        taken[kind] += [w.value if w.quantity else w.bare for w in written_in(str(entry["worked"]).split("=")[0])] if entry.get("worked") else [mm] if mm is not None else []
    for w in [*written_in(sentence), *_over(sentence)]:
        if w.quantity != "length" or _alike(w.value, held) or any(_alike(w.value, mm) for mm in judged + taken["width"]) or _another(sentence, w) or not (_of_a_width(sentence, w) or _beside_a_load(sentence, w, table)):
            continue
        if _of_a_thickness(sentence, w, [*entries, *others], table):
            continue
        if any(_alike(w.value, mm) for mm in taken["other"]) and not whole_width(sentence, w) or _on_each(sentence, w) and any(_alike(v, one) for v in (w.value, w.bare) for one in taken["load"]):
            continue
        return entries, _question(sentence[w.start:w.stop].strip(), table), False
    return (settled, None, True) if settled else (entries, None, False)


def strip_of_a_part(entries: list[dict[str, Any]], sentence: str, table: dict[str, Any]) -> str | None:
    """The question to ask back where a load whose own part is open ("each bolt takes 3 kN over a 90 mm wide strip") is on so much of the width too: an answer on the part alone would
    leave the whole load to the strip, and only the joint's width and the whole load together settle both. None where the message gives no such strip."""
    held = own_width(table)
    for entry in entries if held is not None else ():
        mm = _mm(entry, table, entries) if entry["path"] in ("layout.width", "applied.width") else None
        if mm is not None and not _alike(mm, held) and (places := _places(sentence, entry, mm)) and all(_on_each(sentence, w) for w in places):
            return _question(_shown(entry), table)
    return None


def design_width(options: list[dict[str, Any]], sentence: str, table: dict[str, Any]) -> str | None:
    """The question to ask back where a design's options give the joint another width than it has: at several widths, or at one that the message does not say is the joint's. One that it
    does, "Lay out the bolts for an 80 mm wide joint", is the width the design is laid out at. `table`: the joint the design is for."""
    held = own_width(table)
    stated = [(entry, _length(entry)) for option in options for entry in option["stated"] if entry["path"] == "layout.width"]
    other = [(entry, mm) for entry, mm in stated if mm is not None and (held is None or not _alike(mm, held))]
    if not other:
        return None
    if any(not _alike(mm, other[0][1]) for _, mm in stated if mm is not None) or len({len([entry for entry in option["stated"] if entry["path"] == "layout.width"]) for option in options}) > 1:
        return "A design is laid out at one width of the joint. Which width, and which load? Ask for one of them in a message of its own." if held is None else _question(" and ".join(dict.fromkeys(_shown(entry) for entry, _ in stated)), table)
    if held is None:
        return None
    entry, mm = other[0]
    places = _places(sentence, entry, mm)
    marked = _marked(sentence, written_in(sentence), lambda w: "@n" if w.quantity == "length" and _alike(w.value, mm) else _MARKS.get(w.quantity, "@x")).strip()
    return None if _LAYOUT_FOR.fullmatch(marked) or _changed(sentence, places, held) or _said_whole(sentence, mm, table) else _question(_shown(entry), table)


# a layout asked for at a width, the whole message read from end to end: a place, another joint or a "not" beside the width is a word that is not here. After the width stand the load, the bolts to choose from, and what may follow the full sentence
_LAYOUT_LOAD = rf"(?:(?:that|which|to)\s+{_CARRIES}|(?:carrying|taking|holding)|under|with|for)\s+(?:(?:a|the)\s+(?:(?:total|whole)\s+)?(?:load|force|pull)\s+of\s+)?@f(?:\s+{_IN_ALL})?"
_LAYOUT_BOLTS = r"(?:with|using|from)\s+(?:@[wx]\s*(?:,|or|and|,\s*or)\s*)*@w\s+(?:(?:steel|titanium|aluminium|aluminum)\s+)?bolts"
_LAYOUT_FOR = re.compile(rf"(?:(?:please|now|ok(?:ay)?|so|then|and|can\s+you|could\s+you)\s*,?\s+)*(?:lay\s+out|design|find|choose|arrange|give\s+me|propose)\s+(?:the\s+|a\s+|an\s+)?(?:new\s+)?(?:bolts?(?:\s+(?:layout|pattern))?|layout|pattern|rows?|joint|lap)(?:\s+of\s+bolts)?(?:\s+for\s+(?:me|us))?"
                         rf"\s+for\s+(?:an?|the)\s+(?:new\s+)?(?:@n\s*-?\s*wide\s+(?:joint|lap|splice)|(?:joint|lap|splice)\s+(?:that\s+is\s+)?@n\s*-?\s*wide)"
                         rf"(?:\s*,?\s+(?:and\s+)?(?:{_LAYOUT_LOAD}|{_LAYOUT_BOLTS})){{0,2}}(?:\s*,?\s+(?:please|thanks))?\s*(?:[.!?]+|$|(?=\n))" + _REST, re.I)


def _length(entry: dict[str, Any]) -> float | None:
    value, unit = entry.get("value"), entry.get("unit")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not unit:
        return None
    quantity, mm = _measured(str(unit), float(value))
    return mm if quantity == "length" else None


def superseded(sentence: str, both: Both, place: Written, table: dict[str, Any]) -> bool:
    """Whether a number that the plan does not use is one that the sentence with both facts replaces: the joint's own width, the width its load is on, or its load, and nothing else. It is one
    only where every word of its own sentence is of these (`_PLAIN`): a slot, a place such as "at the bolts", one plate of the two, a peak or a sideways load bring a word of their own, and
    their number stays listed as not used. One notice too many is safe, a fact gone without a word is not."""
    if place.start >= both.start:
        return place.start in (both.width.start, both.force.start)
    if place.quantity not in ("length", "force"):
        return False
    before = [w for w in [*written_in(sentence), *_over(sentence)] if w.start < both.start]
    parts = [(start, stop, [w for w in before if start <= w.start < stop]) for start, stop in _sentences(sentence)]
    plain = [part for part in parts if part[2] and _plain(sentence[part[0]:part[1]], part[0], part[2])]
    known = [both.width.value, own_width(table) or 0.0]
    widths = [w.value for _, _, held in plain for w in held if w.quantity == "length" and not any(_alike(w.value, mm) for mm in known)]
    mine = next((part for part in parts if part[0] <= place.start < part[1]), None)
    if mine is None:
        return False
    start, stop, held = mine
    said = sentence[start:stop]
    if mine not in plain:  # "The 80 mm was a typo": of a width that was asked about
        marked = _marked(said, [Written(w.start - start, w.stop - start, w.quantity, w.value, w.bare) for w in held], lambda w: "@w" if w.quantity == "length" else "@x")
        return place.quantity == "length" and bool(_TAKEN_BACK.fullmatch(marked)) and any(_alike(place.value, mm) for mm in [*known, *widths])
    if place.quantity == "length":  # of several widths, one with nothing but a question round it was asked about for itself
        return any(_alike(place.value, mm) for mm in known) or not (len({round(mm, 6) for mm in widths}) > 1 and said.rstrip().endswith("?") and not any(w.quantity == "force" for w in held))
    if _alike(place.value, both.force.value):
        return True
    if len({round(w.value, 6) for w in held if w.quantity == "force"}) > 1:
        return False
    return any(w.quantity == "length" for w in held) or bool(re.search(rf"\b{_IN_ALL}\b", said, re.I)) or sum(w.quantity == "force" for w in before) == 1


def _sentences(sentence: str) -> list[tuple[int, int]]:
    cuts = [0, *(m.end() for m in re.finditer(r"(?<=[.?!;])\s+|\s*\n\s*", sentence)), len(sentence)]
    return [(a, b) for a, b in zip(cuts, cuts[1:], strict=False) if a < b]


def _plain(said: str, start: int, held: list[Written]) -> bool:
    """Whether a sentence holds no word but those that state the joint's width, the width its load is on and its load."""
    marked = _marked(said, [Written(w.start - start, w.stop - start, w.quantity, w.value, w.bare) for w in held], lambda w: _MARKS.get(w.quantity, "@x"))
    marked = _FROM_SIDE.sub(" ", _EACH_WIDTH.sub(" @w", marked))
    if len({round(w.value, 6) for w in held if w.quantity == "length"}) > 1 and not re.search(r"\bnot\b|\binstead\b|\brather\b", said, re.I) or "@x" in marked or re.search(r"\d", marked):
        return False
    words = re.findall(r"@[wfs]|[^\W\d_]+(?:['’][^\W\d_]+)?", _ON_THE_PLATE.sub(" ", marked).lower())
    return all(word in ("@w", "@f") or word in _PLAIN for word in words) and any(word in _PLAIN_SUBJECT for word in words)


# every word a sentence may hold for its numbers to be the joint's width, the width its load is on and its load. A word that is not here may make the number another fact, and it is listed
_PLAIN_SUBJECT = frozenset("joint joint's joint’s lap lap's lap’s splice plates plates' strip width wide load force it carries carry takes take holds hold pull acts".split())
_PLAIN = _PLAIN_SUBJECT | frozenset("""a an the this that which these its both two whole full entire total overall all of in on over across through with and but to for from by as so
    is are was were be been has have must does do will can could would should we i our what if how about suppose say imagine assume now new old only just
    acting applied apply goes runs spread evenly distributed measure measures reads said means meant make change set becomes rises raise increase increases increased reduce reduced
    altogether please thanks sorry actually instead rather than not together wide-joint still really enough safe much ok loaded gripped pulled pulls grips introduction taken try use let""".split())
_EACH_WIDTH = re.compile(r"\s(?:each|every|per)\s+@w", re.I)
_FROM_SIDE = re.compile(r"\s(?:from\s+)?(?:side\s+to\s+side|edge\s+to\s+edge|one\s+(?:side|edge)\s+to\s+the\s+other)\b", re.I)
_ON_THE_PLATE = re.compile(r"\b(?:on|over|across|of|in|through)\s+(?:(?:the|a|this|whole|full|entire|@w|wide)\s+)*plate\b", re.I)  # a plate that is the subject may be one of the two
_ONLY_W = r"(?:the\s+)?@w(?:\s*-?\s*wide|\s+of\s+(?:width|it))?"
_TAKEN_BACK = re.compile(rf"(?:(?:no|yes|ok|sorry|oops|so|now|actually)\s*[,.]?\s+)*(?:(?:(?:please\s+)?(?:ignore|forget|drop|disregard|use|take|go\s+with|keep)|not|it\s+is|it['’]s|each|every|per|i\s+meant)?\s*{_ONLY_W}"
                         rf"(?:\s*,?\s+(?:not|instead\s+of|rather\s+than|replaces|supersedes)\s+{_ONLY_W}|\s+(?:please|is\s+right|no\s+longer\s+applies|(?:was|is)\s+(?:a\s+|my\s+)?(?:typo|mistake|slip|error|wrong)))?)\s*[.!]?\s*", re.I)

__all__ = ["PIECES", "WIDE_PARTS", "Both", "another_width", "both_stated", "design_width", "each_width", "own_width", "superseded", "whole_width"]
