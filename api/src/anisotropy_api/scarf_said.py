"""What a sentence about a scarf says of a temperature change's sign and of the way its load acts (ADR-0243 amendment 3). A change is the temperature
in use less the one the bond cured at. It is told from either side, "used 60 °C below the cure" and "cured 60 °C above service", so a word of cold or
heat gives a sign only with what it is said of. What is not plain is None, and is asked about: a wrong sign can make a bond look far stronger."""

from __future__ import annotations

import re

_CURE = r"(?:cur(?:e|es|ed|ing)|bonded|bonding|made|laid\s+up|stress[\s-]*free)"
_USE = r"(?:service|us(?:e|ed|ing)|in[\s-]use|operat\w*|work(?:s|ed|ing)?|fl(?:y|ies|own|ying)|tested|test|runs?|running)"
_LOWER = r"(?:cool(?:s|ed|ing|er)?|chill\w*|colder|drop\w*|fall(?:s|ing|en)?|fell|decreas\w*|reduc\w*|below|lower|down|less)"
_HIGHER = r"(?:heat(?:s|ed|ing)?|warm(?:s|ed|ing|er)?|hotter|ris(?:e|es|en|ing)|rose|increas\w*|above|higher|up|more)"
_DEGREES = r"\s*(?:°|º|deg(?:rees?)?\b\.?)?\s*(?:(?:C|F|K|celsius|fahrenheit|kelvin)\b)?"
_CLAUSE = re.compile(r"[;?!\n]|\.(?!\d)|,(?!\s*(?:and\s+|or\s+)?[-−–]?\d)")
# an answer to "colder or warmer?", the whole of it: a word of cold or heat in any longer sentence may be said of something else
_ANSWER = re.compile(r"(?:it(?:'s|\s+is|\s+gets|\s+runs)\s+)?(?:(?P<low>colder|cooler)|(?P<high>warmer|hotter))(?:\s+in\s+(?:use|service))?(?:\s+than\s+(?:when\s+it\s+(?:was\s+)?cured|(?:the\s+|its\s+)?cure))?", re.I)
COLDER_OR_WARMER = "Is the joint colder or warmer in use than when the bond cured, by that change?"


def _told(before: str, after: str) -> int | None:
    """The sign one mention of a change has, from its own clause before and after the number; 0 where the clause says no way."""
    beside = re.match(rf"\s*(?:(?:of|temperature)\s+)*(?:(?P<low>{_LOWER}|under)|(?P<high>{_HIGHER}|over))\b(?P<rest>.*)", after, re.I | re.S)
    if beside:
        sign, rest = -1 if beside["low"] else 1, beside["rest"]
    else:
        ways = [-1 if re.fullmatch(_LOWER, found, re.I) else 1 for found in re.findall(rf"\b(?:{_LOWER}|{_HIGHER})\b", before, re.I)]
        if not ways:
            return 0
        if len(set(ways)) > 1:
            return None
        sign, rest = ways[0], after
    if re.search(rf"\b(?:to|in|during|for)\s+(?:the\s+|its\s+|a\s+)?{_CURE}\b", rest, re.I) or re.search(r"\b(?:room|ambient)\b", rest, re.I):
        return None  # heated to cure, or a change from the room and not from the cure
    rest = re.sub(r"\bin\s+(?:use|service)\b", " ", rest, flags=re.I)  # "warmer in use" says where, not against what
    against = re.search(rf"\b(?:(?P<cure>{_CURE})|(?P<use>{_USE}))\b", rest, re.I) if beside else None
    if against:
        return sign if against["cure"] else -sign  # "below the cure"; "hotter than it is used", which is said of the cure
    own = re.sub(rf"\b(?:after|since|from|following)\s+(?:the\s+|its\s+|it\s+(?:was\s+|is\s+)?)?{_CURE}\b", " ", before, flags=re.I)
    named = [bool(re.fullmatch(_CURE, found, re.I)) for found in re.findall(rf"\b(?:{_CURE}|{_USE})\b", own, re.I)]
    return None if named and named[-1] else sign


def change_sign(value: float, sentence: str) -> int | None:
    """Which way the sentence says a temperature changed from the cure to the use, 1 or -1, of the number it writes; None where it does not say it plainly."""
    number = rf"(?<![\d.])(?P<sign>[-−–+]\s*)?{re.escape(f'{abs(value):g}')}(?:\.0+)?(?![\d.]*\d)"
    places = [found for found in re.finditer(number, sentence) if not re.search(r"\b(?:to|at)\s*$", sentence[:found.start()], re.I)]
    signs: set[int | None] = set()
    for found in places:
        if found["sign"] and not re.search(r"[\d°CFK]\s*$", sentence[:found.start()]):
            signs.add(1 if found["sign"][0] == "+" else -1)
            continue
        if re.search(r"=\s*$", sentence[:found.start()]):
            signs.add(1)  # "dT = 40 °C" says its own sign
            continue
        start = max((cut.end() for cut in _CLAUSE.finditer(sentence) if cut.end() <= found.start()), default=0)
        cut = _CLAUSE.search(sentence, found.end())
        after = sentence[found.end():cut.start() if cut else len(sentence)]
        signs.add(_told(sentence[start:found.start()], after[re.match(_DEGREES, after, re.I).end():]))
    signs.discard(0)
    if len(signs) == 1:
        found = signs.pop()
        if found:
            return found
    answers = {-1 if found["low"] else 1 for part in re.split(r"[.;?!\n]", sentence) if (found := _ANSWER.fullmatch(part.strip()))}
    return answers.pop() if len(answers) == 1 else None


def _acts(sentence: str, way: str, adjective: str, verb: str) -> bool:
    """Whether the load is said to act one way, and not only a strength to be one in it: "strengths 2300 and 1400 MPa in compression" is no push."""
    line_load = r"(?<!\d)(?<!\d[.,])\d[\d.,]*+\s*(?:k?N|lbf?|kips?)\b(?:\s*(?:/|per)\s*(?:mm|m|in(?:ch)?)\b)?"
    return bool(re.search(rf"\b{adjective}\s+(?:load|force)|\bload(?:ed|ing|s)?\s+(?:is\s+|it\s+|acts\s+)?(?:in\s+{way}|{adjective})\b|{line_load}\s+(?:(?:in|of|under)\s+{way}|{adjective})\b"
                          rf"|\b{verb}\s+(?:it\s+|on\s+it\s+|the\s+(?:\w+\s+)?\w+\s+)?(?:with|by|at|of)\s+{line_load}|\b(?:how\s+much|under)\s+{way}\b(?!\s+(?:in|during)\s+the\s+cur)"
                          rf"|\b(?:carr(?:y|ies)|hold|take|fail)s?\b[^.;?!\d]{{0,40}}\bin\s+{way}\b", sentence, re.I))


def pushed(sentence: str) -> bool:
    """Whether the sentence says that the load pushes the repair, and says nothing of a pull."""
    return _acts(sentence, "compression", "compressive", r"push(?:es|ed)?") and not _acts(sentence, "tension", "tensile", r"pull(?:s|ed)?")
