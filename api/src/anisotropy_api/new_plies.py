"""The angles of a repair's new plies where the sentence gives every ply one angle (ADR-0136 amendment 9, "10 plies, all at 0 degrees").

A step added to a patch whose plies are listed needs an angle for each ply it adds, and none is guessed. A sentence that writes one angle
for every ply has given them all: the model copies that angle once, and how many plies take it is counted here from the repair as it
stands, never by the model."""

from __future__ import annotations

import re
from typing import Any

from .proposals import number_of

_EVERY = re.compile(r"\b(?:all|every|each|both)\b", re.I)
_ANGLE = re.compile(r"(?<![\w.,/±])(?P<angle>[-+−–]?\d+(?:\.\d+)?)(?:\s*(?:°|º|deg(?:rees?)?\b\.?))?(?=\s*(?:$|[,.;:)\]!?]|(?:and|with|in|to|from|along|direction|layers?|plies|ply|orientation|fib(?:re|er)s?)\b))", re.I)
_MORE = re.compile(r"\s*(?:°|º|deg(?:rees?)?\.?)?\s*(?:,|/|and|or|&)\s*[-+−–±]?\d+(?:\.\d+)?(?!\d|\.\d)\s*(?:°|º|deg|(?=[\]/,;)]|\.(?!\d)|$))", re.I)
_LAID = re.compile(r"\b(?:pl(?:y|ies)|layers?|laid|fib(?:re|er)s?|angles?|oriented|orientation)\b|°|º|\bdeg", re.I)


def one_angle_for_every_ply(angle: float, sentence: str) -> bool:
    """Whether the sentence writes this one angle for every ply: "all at 0 degrees", "each ply at 45°", "every new ply 0". Not where a
    second angle follows it ("all at 0 and 90 degrees"), and not a number with another unit ("each step 45 mm")."""
    for every in _EVERY.finditer(sentence):
        clause = re.split(r"[;!?\n]|\.(?!\d)", sentence[every.start():], maxsplit=1)[0][:80]
        found = _ANGLE.search(clause)
        if found is None or re.search(r"\d", clause[:found.start()]) or not _LAID.search(clause[:found.end()] + clause[found.end():found.end() + 12]):
            continue
        if float(number_of(found["angle"]) or 0) == float(angle) and not _MORE.match(clause, found.end("angle")):
            return True
    return False


# plies said to lie along the load in words, with no nought written: "0.2 mm plies, all along the load", "every fibre in the load direction", "an all-zero patch"
_ALONG = re.compile(r"\b(?:plies|layers|fib(?:er|re)s?|(?:every|each)\s+(?:\w+\s+)?(?:ply|layer))\b"
                    r"(?:[\s,]+(?:is|are|all|both|each|laid|lay|lies?|lying|runs?|running|placed|oriented|aligned|with|their|its|the|fib(?:er|re)s?|directions?|up|exactly)\b)*"
                    r"[\s,]+(?:along|parallel\s+(?:to|with)|aligned\s+with|in(?:\s+line\s+with)?)\s+the\s+(?:load\w*|axial|pull\w*)\b"
                    r"|\ball[\s-]+(?:0|zero)(?:[\s-]*(?:°|deg\w*))?(?=[\s-]+(?:pl(?:y|ies)|layers?|laminate|patch|lay-?up|carbon|unidirectional))", re.I)
# plies that are only some of the laminate's, said in front of them; "all of the plies" are every one
_SOME = re.compile(r"\b(?:half|quarters?|thirds?|some|most|many|few|only|just|\d+\s*(?:%|per\s?cent)|other|rest|remaining|except|outer\w*|inner\w*|surface|face|facing|top|bottom|middle|cent(?:re|er)\w*|first|last|alternate|alternat\w+|(?:every|each)\s+(?:second|third|other)|(?<!all\s)(?<!each\s)of\s+(?:the|its|these|those))\b", re.I)

# plies at an angle beside them: "the 45 degree plies carry little and the fibres along the load carry most"
_OTHER_ANGLE = re.compile(r"(?:[1-9]\d?|±\s*\d+)(?:\.\d+)?\s*[-]?\s*(?:°|º|deg(?:rees?)?\b)\s*(?:pl(?:y|ies)|layers?|fib)", re.I)

# and said with no figure: "four plies lie along the load and four across it", "5 along the load and 3 at right angles", "woven", "along the load, except two"
_ACROSS = re.compile(r"\b(?:pl(?:y|ies)|layers?|fib(?:er|re)s?|and|the\s+(?:rest|others?))\b[^.;?!]{0,40}?\b(?:across(?!\s+(?:the\s+)?(?:width|cut|gap|hole|crack|whole|joint|entire))|at\s+right\s+angles|crosswise|transverse\s+to|perpendicular)\b|\bcross-?ply\b|\bwoven\b|\bexcept\b", re.I)


def one_angle_written(angle: float, sentence: str) -> bool:
    """Whether the sentence lays plies at this one angle with no second one after it: "8 plies at 0°", "0° plies", or "unidirectional" or "all along the load" for 0."""
    if angle == 0 and re.search(r"\bunidirectional\b|\bUD\b", sentence, re.I):
        return True
    if angle == 0 and not _OTHER_ANGLE.search(sentence) and not _ACROSS.search(sentence) and any(not _SOME.search(re.split(r"[;?!]|\.(?!\d)", sentence[max(0, found.start() - 40):found.end()])[-1]) for found in _ALONG.finditer(sentence)):
        return True
    for found in re.finditer(r"(?<![\w.,/±])(?P<angle>[-+−–]?\d+(?:\.\d+)?)\s*(?:°|º|deg(?:rees?)?\b)(?!\s*[cfk]\b)", sentence, re.I):
        around = sentence[max(0, found.start() - 40):found.end() + 20]
        if float(number_of(found["angle"]) or 0) == float(angle) and re.search(r"\bpl(?:y|ies)\b|\blayers?\b|\blaid\b|\blaminate\b", around, re.I) and not _MORE.match(sentence, found.end("angle")):
            return True
    return False


def every_new_ply(repair: dict[str, Any], action: str, count: Any, angles: Any, sentence: str) -> list[Any] | None:
    """The angles of the plies this change of steps adds to `repair`: the one the sentence gives every ply, once for each. As given in any
    other case, for the engine to judge."""
    if action not in ("add_steps", "set_steps") or not angles or len(angles) != 1 or not one_angle_for_every_ply(angles[0], sentence):
        return angles
    steps = repair.get("steps") if isinstance(repair.get("steps"), dict) else {}
    held, per = steps.get("count"), steps.get("plies", 1)
    if not isinstance(held, int) or not isinstance(per, int) or not isinstance(count, int):
        return angles
    added = (count if action == "add_steps" else count - held) * per
    return list(angles) * added if 1 < added <= 40 else angles
