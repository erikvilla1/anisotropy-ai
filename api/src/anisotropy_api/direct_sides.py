"""A load the message gives on each of the two outside plates of a joint in double shear (ADR-0248): half of the joint's load, which goes into the solver as the load on one half.

"Each cheek plate carries 9 kN" says what the solver's own check does not read, as the words hold no "half". It is taken only where it can mean nothing else: double shear is
stated, the load's clause is one of the few plain forms below from end to end, and nothing beside it speaks of a bolt, a row, a shear plane or one of the two plates, gives
another load, or says that the two plates differ. "Either", "can carry" and "at most" are none of those forms. All else is asked about, as before. The same rule is kept, with a
stricter one for what stands beside the load, by the check of a load given for each bolt or strap in the chat."""

from __future__ import annotations

import re
from typing import Any

from .bolted_words import _BOLT, Written, _numbers_said
from .direct_loads import _A_FORCE, _LOAD, _sentences

_ONE = r"(?:(?:cheek|side|outer|outside|cover|splice)\s*-?\s*plate|(?:outer|outside|cover|splice|side)\s+strap|strap|cheek)"
_MANY = rf"{_ONE}s"
_EACH = rf"(?:each|every)\s+(?:(?:one\s+)?of\s+the\s+(?:two\s+)?{_MANY}|{_ONE})"
_VERB = r"(?:(?:must|has\s+to|will)\s+)?(?:carr(?:y|ies)|takes?|sees?|transmits?|transfers?|passes|pass)"
_VERBS = r"(?:(?:must|have\s+to|will)\s+)?(?:carry|take|see|transmit|transfer|pass)"
_PULL = r"(?:(?:tension|tensile|axial|design|applied)\s+)?(?:load|force|pull)"
_X = rf"(?:an?\s+{_PULL}\s+of\s+)?#(?:\s+of\s+(?:load|tension|pull)|\s+in\s+tension)?"
_AT = r"(?:in|on|through|into|to)"
_PLAIN = re.compile(  # the whole clause, with the load's number and unit as "#"
    rf"(?:{_EACH}\s+{_VERB}\s+{_X}"
    rf"|(?:the\s+)?{_PULL}\s+(?:{_AT}\s+{_EACH}|per\s+{_ONE})\s+(?:is|of|=)\s*#"
    rf"|(?:(?:the\s+)?{_PULL}\s+(?:is|of)\s+)?{_X}\s+(?:(?:goes|passes|acts|runs|flows|is\s+carried|is\s+applied)\s+)?(?:(?:{_AT}|by)\s+{_EACH}|per\s+{_ONE})"
    rf"|there\s+is\s+{_X}\s+{_AT}\s+{_EACH}"
    rf"|(?:(?:the|both|both\s+the)\s+)?(?:two\s+)?{_MANY}\s+(?:{_VERBS}\s+{_X}\s+each|each\s+{_VERBS}\s+{_X}))", re.I)
_ASKED_IF = re.compile(r"^\W*(?:what|which|how|find|calculate|work\s+out|determine|give)\b[^\d;:]*?\b(?:when|if)\s+", re.I)  # "What is the bolts' shear stress if each strap carries 9 kN"
_DOUBLE = re.compile(r"\bdouble[\s-]+shear\b", re.I)
_BESIDE = re.compile(rf"\b{_BOLT}\b|\b(?:rows?|holes?|(?:shear\s+)?planes?|sides?|half|halves)\b", re.I)
_ONE_OF_TWO = re.compile(rf"\b(?:one|other|another|first|second|upper|lower|top|bottom|left|right|near|far|front|back|rear|thinner|thicker|either|neither)\s+(?:of\s+the\s+)?(?:two\s+)?(?:{_MANY}|{_ONE})\b|\bthe\s+other\b", re.I)
_UNLIKE = re.compile(r"\b(?:differ\w*|unequal\w*|uneven\w*|unlike|instead|respectively|not\s+(?:the\s+same|equal\w*|alike)|dissimilar)\b", re.I)
_TWO_SIZES = re.compile(rf"\b(?:{_MANY})\b[^.;?]{{0,40}}?\d[\d.]*\s*(?:mm|cm|in|inch)?\s*(?:and|,|/)\s*(?:of\s+)?\d[\d.]*\s*(?:mm|cm|in|inch)\b", re.I)
_MORE_THAN_TWO = re.compile(rf"\b(?:three|four|five|six|several|[3-9])\s+(?!(?:mm|cm|in|inch)\b)(?:[\w-]+\s+)?(?:{_MANY})\b|\b(?:{_MANY})\s+(?:on|at)\s+(?:each|either|both)\s+(?:sides?|faces?)\b|\ba\s+(?:single\s+)?(?:{_ONE})\s+between\b", re.I)
_SPREAD = re.compile(rf"^\W*(?:(?:the|these|all|its)\s+)*(?:\w+\s+)?{_BOLT}\s+(?:all\s+)?(?:share|carry|split|divide|take)\s+(?:the\s+(?:load|force|pull)|it)\s+(?:equally|evenly|alike)\W*$", re.I)
_SIZED = re.compile(r"\d\s*-?\s*(?:mm|cm|in|inch(?:es)?)\b", re.I)
_SINGLED = re.compile(rf"\b(?:each|every|per|a|any|single|one\s+of|one)\s+(?:the\s+)?(?:(?!in\b|to\b|joins?\b|and\b)[\w.-]+\s+){{0,4}}?(?:{_BOLT}|hole|plane)\b|\b(?:each|every|per|only|one\s+of)\s+(?:[\w-]+\s+){{0,2}}rows?\b|\brows?\s+(?:only|alone)\b", re.I)
_POINTS_BACK = re.compile(r"^\W*(?:and\s+|but\s+)?(?:that|this|it|which|these|those|both)\b", re.I)


def _harmless(sentence: str) -> bool:
    """Whether a sentence next to the load's own only sets the joint out, or says that the bolts share alike: it says nothing of whose the load is."""
    if _SPREAD.match(sentence):
        return True
    sentence = _DOUBLE.sub("", sentence)
    if _POINTS_BACK.search(sentence) or re.search(rf"\b{_LOAD}\b", sentence, re.I):
        return False
    return not _BESIDE.search(sentence) or bool(_SIZED.search(sentence)) and not _SINGLED.search(sentence)


def on_each_side(place: Written, text: str) -> bool:
    """Whether the message gives this load, in plain words, on each of the two outside plates of a joint in double shear."""
    if not _DOUBLE.search(text) or _ONE_OF_TWO.search(text) or _UNLIKE.search(text) or _MORE_THAN_TWO.search(text) or _TWO_SIZES.search(text):
        return False
    if len(_A_FORCE.findall(text)) != (place.quantity == "force"):
        return False  # another load, or none that reads as one
    if sum(one.quantity in ("force", "line") for one in _numbers_said(text)) != 1:
        return False
    spans = _sentences(text)
    at = next((n for n, (a, b) in enumerate(spans) if a <= place.start < b), None)
    if at is None:
        return False
    a, b = spans[at]
    own = f"{text[a:place.start]}#{text[place.stop:b]}"
    own = _ASKED_IF.sub("", own, 1) if own.rstrip().endswith("?") else own
    clauses = [one.strip(" \t\r\n.?!") for one in re.split(r";|,\s+(?:and\s+)?|:\s", _DOUBLE.sub("", own))]
    its = next((one for one in clauses if "#" in one), "")
    if _PLAIN.fullmatch(its) is None or any(_BESIDE.search(one) or re.search(rf"\b{_LOAD}\b", one, re.I) or _POINTS_BACK.search(one) for one in clauses if one != its):
        return False
    beside = [text[slice(*spans[n])] for n in (at - 1, at + 1) if 0 <= n < len(spans)]
    return all(one.rstrip().endswith("?") or _harmless(one) for one in beside)


def half_of_it(raw: list[dict[str, Any]], text: str) -> bool:
    """Whether entries that put the load on one half of the joint do so for a load the message gives on each outside plate."""
    given = {entry["path"]: entry for entry in raw}
    if given.get("applied.on", {}).get("value") != "half" or given.get("shear", {}).get("value") != "double" or re.search(r"\bhal(?:f|ves)\b", text, re.I):
        return False
    loads = [entry for entry in raw if entry["path"] in ("applied.force", "applied.load", "applied.shear") or entry["path"].endswith((".bolt_load", ".share"))]
    if len(loads) != 1 or loads[0]["path"] not in ("applied.force", "applied.load"):
        return False
    found = [one for one in _numbers_said(text) if one.quantity in ("force", "line")]
    said = _numbers_said(f"{loads[0]['value']} {loads[0]['unit'] or ''}")
    return len(found) == 1 and len(said) == 1 and said[0].quantity == found[0].quantity and abs(said[0].value - found[0].value) <= 1e-6 * abs(found[0].value) and on_each_side(found[0], text)
