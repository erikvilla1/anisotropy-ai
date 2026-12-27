"""The factor of safety a sentence about a scarf asks for (ADR-0243 amendment 5), read by the words a bolted joint's is (`bolted_words.py`, ADR-0236
amendment 7) and held to more of them: a scarf's sentence is full of bare numbers, a slope of 20 to 1, 16 plies, a strain of 0.4, and one of those taken for
a factor would be a wrong answer. So a number is a factor of safety only where the sentence calls it one, by its name, as a margin, as a share put on
the load or as so many times the load.

- `factor_stated`: the factor a step states, where the sentence calls that number one.
- `factor_unmet`: a factor the sentence asks for that the plan does not count, takes off, or counts though the load is said to have it already.
- `only_a_factor`: a part of a message that says no more than a factor, and so asks for no step.
- `factors_said`: every factor a message states and the value its plan put it in, for the record the page keeps over the whole conversation.
- `numbers_unsaid`: every other number the plan does not use, listed under the answer in the engineer's own words.

It adds no value to a plan and changes none."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from typing import Any

from .bolted_words import _FACTOR_WORDS, _MARGIN, _MARGIN_AFTER, _MENTION, _NAMED, _NOT, _OFF, _PARTS, _POSITIVE, _SPARE, _TENS, NO_FACTOR, NOT_USED, Written, _alike, _as_factors, _numbers_said, _taken_off, factor_written, \
    named_factors, said_left

FACTOR_STATED = "factor_stated"  # the server's own reason: a factor of safety the message states, for the page's record of all of them

# a slope as engineers write it: "20 to 1", "20:1", "20-to-1", "20 in 1", "1:20", "1 in 20", "1/20", "20h:1v", "twenty to one", "20 times the depth"
SLOPE_TO = r"\s*(?:h(?:oriz(?:ontal)?)?\.?)?\s*(?:[-\s]*to[-\s]*|:|/|[-\s]+in[-\s]+)\s*"
SLOPE_ONE = r"(?:1(?:\.0+)?(?![\d.]*\d)|one\b)"
_A_NUMBER = rf"(?:\d+(?:\.\d+)?|\b(?:{'|'.join([*(w for w in _FACTOR_WORDS if ' ' not in w), 'twelve', 'fifteen', 'twenty(?:[-\\s]five)?', 'thirty', 'forty', 'fifty', 'sixty', 'eighty', 'hundred'])})\b)"
_OTHER = re.compile(rf"(?<![\d.]){_A_NUMBER}{SLOPE_TO}{SLOPE_ONE}|(?<![\d.]){SLOPE_ONE}{SLOPE_TO}{_A_NUMBER}(?![\d.]*\d)|{_A_NUMBER}\s*(?:times|x|×)\s+(?:the\s+|its\s+|as\s+)?(?:\w+\s+){{0,2}}?(?:thick|depth|deep)\w*"
                    rf"|{_A_NUMBER}\s*-?\s*(?:pl(?:y|ies)\b|layers?\b|deg\w*|°|º)", re.I)
_CALLS_IT = re.compile(rf"(?:{_NAMED.pattern})\s*(?:(?:of|is|=|:|at\s+least|about)\s*)*$")
_LOAD = r"(?:(?:the|that|this|its|our|design|limit|stated|working|service|applied|same|full)\s+){0,3}(?:loads?|forces?|pull|push|that|this|it)\b"
_TIMES = re.compile(rf"^\s*(?:(?:times|x|×)\s*)?(?:as\s+much\s+as\s+)?{_LOAD}", re.I)  # "1.5 times the load", "twice that"
_TIMES_NAMED = re.compile(r"^(?:twice|double[ds]?|triple[ds]?|thrice|half\s+again|\S+fold)$|\d\s*[x×]$", re.I)
_ON_THE_LOAD = re.compile(r"\b(?:loads?|forces?|carr(?:y|ies)|holds?|takes?|withstand|margin|reserve|spare|safety|hand)\b", re.I)
# a load with its unit, "700 N/mm", and a number put on one with nothing else said of it: "1.5 x 700 N/mm", "700 N/mm times 1.5", "factored by 1.5"
_A_LOAD = r"\d\s*(?:k?N|MN|lbf?s?|kips?|kgf|pli)\b(?:\s*(?:/|per)\s*(?:mm|cm|m|in|inch|ft)\b)?"
_TIMES_A_LOAD = re.compile(rf"^\s*(?:(?:times|x|×|\*)\s*)?(?:(?:the|that|a)\s+)?(?:\d[\d,.]*)?{_A_LOAD}", re.I)
_A_LOAD_TIMES = re.compile(rf"{_A_LOAD}\s*(?:times|x|×|\*)\s*$", re.I)
_PUT_ON_BY = re.compile(r"\b(?:factored|multiplied)\s+(?:up\s+)?by\s*$", re.I)

# Whether the load stated has the factor in it. Plainly: "the load, which already includes a factor". Asked for: "a repair that has a factor". Else it cannot be told.
_THE_LOAD = r"(?:\b(?:loads?|forces?|pull|push)\b|" + _A_LOAD + ")"
# What "factored by" or "multiplied by" may be said of that is no load: a knock-down on a strength, a length worked out from the thickness.
_NO_LOAD = re.compile(r"\b(?:strengths?|allowables?(?!\s+(?:loads?|forces?))|modul(?:us|i)|stiffness(?:es)?|thick(?:ness(?:es)?)?|lengths?|widths?|depths?|strains?|expansions?|slopes?|temperatures?)\b", re.I)
_MAY_BE_LOAD = re.compile(rf"{_THE_LOAD}|\b(?:carr(?:y|ies|ied)|holds?|takes?|withstands?|supports?|survives?|resists?|sees|appl(?:y|ied)|stress(?:es)?)\b", re.I)
_THING = r"(?:repairs?|joints?|scarfs?|patch(?:es)?|bonds?|plates?|panels?|laminates?|skins?|designs?|parts?|one|something)"
_HAS = r"(?:has|have|had|includes?|contains?)\b(?!\s+to\b)"
_IN_THE_LOAD = re.compile(rf"\balready\b|\b(?:is|was|are|were|been)\s+(?:included|built\s+in|in\s+(?:it|that|the\s+load))\b|\bbeen\s+(?:applied|multiplied|counted)\b"
                          rf"|\bincludes\b|\bcontains\b|{_THE_LOAD}[\s,(]*\b(?:which|that)\s+{_HAS}|^\s*(?:the|this|that|our|its|a)\s+(?:\w+\s+){{0,2}}?(?:loads?|forces?)\b.*\band\s+{_HAS}", re.I)
_THING_HAS = re.compile(rf"\b{_THING}\s+(?:(?:that|which|to|must|should|and)\s+)*(?:already\s+)?{_HAS}", re.I)  # the repair is to have it, not the load
_THING_SAID = re.compile(rf"\b{_THING}\b|\b(?:carry|hold|take|withstand|survive|support|resist)\b", re.I)
_UNTOLD = re.compile(rf"\b(?:which|that|this|it|and)\s+(?:(?:has|had)\b(?!\s+to\b)|includes\b|contains\b)|(?<!be )\b(?:included|includ(?:ing|sive)|inclusive|incl\b|built\s+in|baked\s+in|applied|factored\s+in)"
                     rf"|\bfactored\s+(?:design\s+)?(?:loads?|forces?|pull|push)\b|\bultimate\s+(?:loads?|forces?)?\s*(?:of|is|=|:|at)?\s*[\d.,]*{_A_LOAD}|{_A_LOAD}\s*[,(]?\s*(?:(?:is|as|at)\s+)?(?:(?:the|an|our)\s+)?(?:design\s+)?ultimate\b(?!\s+factor)"
                     rf"|\b(?:loads?|forces?)\s+(?:with|at|after)\s+(?:(?:the|a|its|our)\s+)?[^,;]*?(?:\bis|=|:)\s*[\d.,]*{_A_LOAD}", re.I)
_NOT_IN = re.compile(r"(?:\b(?:not|never|without)|n['’]t)\s+(?:\w+\s+){0,2}?(?:includ|contain|have\b|had\b|has\b|been\b|in\b|appl|count|multipl|factored)", re.I)
_AGAIN = re.compile(r"\b(?:again|twice|second\s+time|once\s+more)\b", re.I)


# "what is the margin", "find the load and the factor of safety": what a question asks for follows its word with no more than these between. After any other, "with", "plus the usual", it is stated.
_ASKS = re.compile(r"\b(?:what|which|how|give|find|get|show|tell|report|check|calculate|compute|determine|work\s+out)\b", re.I)
_BETWEEN = frozenset("""is are was be s the its it that this me us we do does did can will would of for much many big large high low and or load loads force length slope strength stress largest highest maximum max
    lowest least smallest minimum allowable failure breaking resulting actual overall real current remaining available margin margins reserve reserves safety factor factors""".split())
# What a load or a strength is called where a sentence says that it has the factor in it. Another word before it, "the gust load", "the old load", makes it another load.
_OUR = r"(?:(?:the|this|that|these|those|our|my|your|its|a|an|all)\s+|(?:design|limit|ultimate|factored|applied|stated|given|working|service|same|full|total|running|line|axial|tensile|tension|compressive|compression|shear)\s+)"
_OUR_STRENGTH = r"(?:strengths?|allowables?)\b(?!\s+(?:loads?|forces?))"
_OF_LOAD = rf"(?:(?:^|[,;:(]|\b(?:and|but|as|because|since|so|for|of|at|hold|carry|take|is|under|with|to|by))\s*{_OUR}*(?:[\d.,]*{_A_LOAD}\s+)?\b(?:loads?|forces?|pull|push)\b|{_A_LOAD})"
_OF_STRENGTH = rf"\b{_OUR_STRENGTH}(?:\s+(?:of|is|are|=|:)?\s*[\d.,]+\s*(?:[GMk]?Pa|[km]?psi|msi|N/mm(?:2|²|\^2)))?"
_ITS_NAME = rf"(?:{_NAMED.pattern}|(?i:\b(?:safety\s+)?margins?(?:\s+of\s+safety)?\b))"
_ARTICLE = r"(?:(?:a|an|the|our|its|this|that|usual|normal|standard|full|overall|minimum)\s+)*"
_IS = r"(?:(?:of|is|at|=|:)\s*)*"
# "includes" says it by itself; "has" and "include" only beside "already", as "it has a factor of safety of 1.5 to meet" and "for these loads include one" ask for it
_HOLDS_IT = r"(?:already\s+(?:includes?|contains?|has|have|had)|(?:has|have)\s+already|(?:includes|contains)(?:\s+already)?)"
_RAISED = r"(?:(?:is|are|was|were|has|have)\s+)?already\s+(?:been\s+)?(?:factored|multiplied|increased|raised|scaled{})\s+(?:up\s+|down\s+)?by"
_LINK = r"[\s,(]*(?P<link>\b(?:which|that|and|it)\b)?\s*"
_SAYS_IT_HAS = {of: re.compile(rf"(?i:(?P<subject>{subject}){_LINK}(?:{_HOLDS_IT}\s+{_ARTICLE}|{_RAISED.format(more)}\s+{_ARTICLE}))(?P<name>{_ITS_NAME})?\s*(?i:{_IS})$")
                for of, subject, more in (("load", _OF_LOAD, ""), ("strengths", _OF_STRENGTH, "|divided|reduced|lowered"))}
_FACTOR_FIRST = re.compile(rf"(?:(?i:^|[,;:(]|\b(?:and|but|as|because|since)\b)\s*)(?i:{_ARTICLE})(?P<name>{_ITS_NAME})?\s*(?i:{_IS})$")
_IS_IN = re.compile(rf"^\s*(?:(?:is|are)\s+(?:already\s+)?|already\s+|(?:was|were|has\s+been)\s+(?:already\s+)?(?=included|built|counted))(?:(?:included|contained|counted)\s+)?(?:in|built\s+into)\s+"
                    rf"(?:(?P<it>it)\b|{_OUR}*(?:(?P<load>loads?|forces?)|(?P<strengths>{_OUR_STRENGTH}))\b)", re.I)
_STARTS_LOAD = re.compile(rf"^\s*(?:{_OUR}|[\d.,]*{_A_LOAD}\s+)*(?:loads?|forces?)\b", re.I)
_DOUBT = re.compile(r"\b(?:if|whether|unless|until|once|when|not|never|cannot|instead\s+of|without|old|previous|former|earlier|check|make\s+sure|ensure|assum\w+|suppos\w+)\b|n['’]t\b", re.I)
_A_QUESTION = re.compile(r"(?:^|[,;:]|\b(?:and|so|but|or))\s*(?:does|do|did|is|are|was|were|has|have|should|must|shall|may|might|could|would|can|will)\b", re.I)
# after the number: "to meet", "or not", "right?", "that should be 2"; "so do not add it again" is no doubt
_DOUBT_AFTER = re.compile(r"^\s*,?\s*(?:to|yet|later|once|if|when|unless|or|only|right|correct|yes|no|by\s+mistake)\b|\b(?:should|must|has\s+to|needs?\s+to|instead|remov\w+|tak(?:e|en)\s+(?:it\s+)?(?:out|off)|wrong|whether)\b"
                          r"|(?:n['’]t|\bnot|\bnever)\b(?!\s+(?:add|apply|count|use|multiply|put|need|include|double)\b)", re.I)
_LOAD_SAID = re.compile(rf"([\d.,]*{_A_LOAD})(?!\s*(?:/|per\b)|[\^²2])", re.I)
_SAID_LOOSELY = re.compile(rf"{_THE_LOAD}|\b{_OUR_STRENGTH}|\balready\s+(?:includ|contain|ha(?:s|ve|d)\b|in\b|been\b|applied|counted|multiplied|factored)|\b(?:has|have|had|includes?|contains?)\s+already\b", re.I)


def _scarf_blind(sentence: str) -> str:
    """The sentence with its slopes, counts of plies and angles blanked, each place kept: none of them is a factor, but for a "2 to 1" its own words call one."""
    return _OTHER.sub(lambda m: m[0] if _CALLS_IT.search(sentence[:m.start()]) else "~" * len(m[0]), sentence)


# A number that is only a piece of a longer one, by what touches it: "two hundred" is no 2, "2 and a half" no 2, "twenty five" neither 20 nor 5, "2 100" no 2, "1.5 squared" no 1.5 (VR-289).
_DIGIT_WORD = r"(?:one|two|three|four|five|six|seven|eight|nine)"
_WORD_NUMBER = rf"(?:{_DIGIT_WORD}|ten|{'|'.join(w for w in _TENS if ' ' not in w)}|thirteen|fourteen|sixteen|seventeen|eighteen|nineteen|zero|oh|nought)"
_LARGE = r"(?:hundred|thousand|million|billion|dozen|score)s?"
_SHARES = r"(?:hal(?:f|ves)|thirds?|quarters?|fourths?|fifths?|sixths?|sevenths?|eighths?|ninths?|tenths?|twelfths?|sixteenths?|hundredths?|thousandths?)"
_VULGARS = "¼½¾⅓⅔⅛⅜⅝⅞"
_AND = r"[\s-]*(?:(?:and|&|\+|plus)[\s-]*)?"
_PIECE_BEFORE = re.compile(rf"^(?:[\s-]*(?:a[\s-]+)?{_LARGE}\b|[\s-]+point[\s-]+(?:{_WORD_NUMBER}\b|\d)|[\s-]+and\s+(?:a\s+(?:bit|little)|some|something|change)\b|\s*(?:\^|\*\*|[²³⁴])|[\s,]*\(?(?:squared|cubed|(?:raised\s+)?to\s+the\s+(?:\w+\s+)?power|raised\s+to)\b)", re.I)
# only after a whole number: "2 and a half", "2 1/2", "2-½", "2 thirds", "2 100"; "2 and half the load" is two things
_WHOLE_BEFORE = re.compile(rf"^(?:[\s-]+and[\s-]+(?:an?|one|two|three|four|five|six|seven)[\s-]+{_SHARES}\b|[\s-]+and[\s-]+(?:half|quarter)\b(?!\s+(?:the|of|that|this|these|those|its|our|as|a|an)\b)|[\s-]*{_SHARES}\b|\s*(?:and|&|\+|plus)\s*[1-5]\s?/\s?[2-6](?!\d)|[\s-]+\d+\s?/\s?\d+|{_AND}[{_VULGARS}]|\s\d{{3}}(?![\d]|\s?(?:pl(?:y|ies)|layers?)\b))", re.I)
_PIECE_AFTER = re.compile(rf"(?:\b{_LARGE}[\s-]+(?:and[\s-]+)?|(?:\b{_WORD_NUMBER}|\d|\bof|\bis|\bby|\bat)[\s-]+point[\s-]+|\broot\s+(?:of\s+)?|\bminus\s+|\bnegative\s+)$", re.I)
_WHOLE_AFTER = re.compile(rf"(?:(?<![\d.,/])\b\d+|\b{_WORD_NUMBER})[\s-]+and[\s-]+$", re.I)  # "2 and" before "a half"
_HUNDRED_BEFORE = re.compile(rf"^[\s-]+(?:and[\s-]+)?(?:{_WORD_NUMBER}|\d{{1,2}}(?![\d.]))\b", re.I)  # "a hundred and two"
_THOUSANDS_AFTER = re.compile(r"(?<![\d.,/])\d{1,3}(?:\s\d{3})*\s$")
_A_SHARE = re.compile(rf"^(?:an?|one|two|three|four|five|six|seven)[\s-]+{_SHARES}$|^half$|^(?:\d+\s?/\s?\d+|[{_VULGARS}])$", re.I)
_IN_WORDS = re.compile(rf"^(?:an?\s+)?{_WORD_NUMBER}\b", re.I)


def _pieces(sentence: str) -> list[tuple[Written, int]]:
    """The numbers of a sentence that are not read whole: each is a piece of a longer number, and its own value is not what the sentence says. With each, where
    the words that go on with it end. Its slopes are no numbers here, but the words beside a number are read as they are written: "2 1/2" is no slope of 1 to 2."""
    out = []
    for w in _numbers_said(_scarf_blind(sentence)):
        text, before, after = sentence[w.start:w.stop].strip(), sentence[:w.start], sentence[w.stop:]
        whole = w.quantity == "" and bool(re.fullmatch(r"\d+", text) or re.fullmatch(_WORD_NUMBER, text, re.I))
        words = bool(_IN_WORDS.match(text))
        goes_on = _PIECE_BEFORE.match(after) or whole and _WHOLE_BEFORE.match(after) or words and re.match(rf"[\s-]+{_WORD_NUMBER}\b", after, re.I) or re.fullmatch(r"(?:a|one)\s+hundred", text, re.I) and _HUNDRED_BEFORE.match(after)
        if goes_on or words and re.search(rf"\b{_WORD_NUMBER}[\s-]+$", before, re.I) or re.match(r"\d{3}(?!\d)", text) and _THOUSANDS_AFTER.search(before) \
                or _PIECE_AFTER.search(before) or _A_SHARE.match(text) and _WHOLE_AFTER.search(before):
            out.append((w, w.stop + goes_on.end() if goes_on else w.stop))
    return out


def number_pieces(sentence: str) -> list[Written]:
    return [w for w, _ in _pieces(sentence)]


def _factor_blind(sentence: str) -> str:
    """The sentence as its factors are read: its slopes, counts of plies and angles blanked, and every number not read whole, each place kept. A comma stands for
    each of those, so that a factor's name before it is not given the number after it."""
    seen = _scarf_blind(sentence)
    for w in number_pieces(sentence):
        if w.quantity in ("", "share"):
            seen = seen[:w.start] + "," + "~" * (w.stop - w.start - 1) + seen[w.stop:]
    return seen


def _part(sentence: str, place: Written) -> str:
    return next((m[0] for m in _PARTS.finditer(sentence) if m.start() <= place.start < m.end()), "")


def _start(sentence: str, place: Written) -> int:
    return next((m.start() for m in _PARTS.finditer(sentence) if m.start() <= place.start < m.end()), 0)


def _put_on_the_load(sentence: str, place: Written) -> bool | None:
    """Whether "factored by" or "multiplied by" before a number above 1 puts it on the load, by what stands nearest before it in its own part of the sentence: a load, then it does;
    a strength, a modulus or a size with no word of a load before it, then it does not. None where it cannot be told: a plan may count it or leave it out, and it is named."""
    if place.quantity or not place.bare > 1 or not (by := _PUT_ON_BY.search(sentence[:place.start])):
        return False
    part = next(m for m in _PARTS.finditer(sentence) if m.start() <= place.start < m.end())
    before, after = sentence[part.start():by.start()], sentence[place.stop:part.end()]
    last = {of: max((m.end() for m in words.finditer(before)), default=-1) for of, words in (("load", re.compile(_THE_LOAD, re.I)), ("other", _NO_LOAD))}
    if last["load"] > last["other"]:
        return True
    if last["other"] >= 0:
        return None if _MAY_BE_LOAD.search(before) or re.match(rf"[\s,]*(?:(?:the|that|this|its|our)\s+)?{_THE_LOAD}", after, re.I) else False
    return True if re.search(_THE_LOAD, after, re.I) and not _NO_LOAD.search(after) else None


def _called(sentence: str) -> list[tuple[Written, bool]]:
    """The numbers a sentence calls a factor on the load, in order, and whether by its name or as a margin (true), or only as a share or a multiple of the
    load (false). Every number of a list is called what one of them is: "factors of safety of 1.5, 2 and 3"."""
    seen = _factor_blind(sentence)
    said = [w for w in _numbers_said(seen) if w.quantity in ("", "share")]
    named = {w.start for w in named_factors(seen)} | {w.start for w in said if (_MARGIN.search(seen[:w.start]) or _MARGIN_AFTER.match(seen[w.stop:])) and any(f > 1 for f in _as_factors(w, seen))}
    for one, following in zip(said, said[1:], strict=False):
        if one.start in named and re.fullmatch(r"\s*(?:,\s*(?:and|or)?|and|or|to|vs\.?|versus|against|/)\s*(?:with\s+|of\s+)?", seen[one.stop:following.start], re.I):
            named.add(following.start)
    for one, following in reversed(list(zip(said, said[1:], strict=False))):
        if following.start in named and re.fullmatch(r"\s*(?:,\s*(?:and|or)?|and|or|to|vs\.?|versus)\s*", seen[one.stop:following.start], re.I):
            named.add(one.start)
    out = []
    for w in said:
        times = (_TIMES.match(seen[w.stop:]) or _TIMES_A_LOAD.match(seen[w.stop:])) and (re.match(r"\s*(?:times|x|×|\*)", seen[w.stop:], re.I) or _TIMES_NAMED.search(seen[w.start:w.stop])) \
            or w.quantity == "" and _A_LOAD_TIMES.search(seen[:w.start]) or _put_on_the_load(seen, w) is not False
        share = w.quantity == "share" and any(f > 1 for f in _as_factors(w, seen)) and _ON_THE_LOAD.search(_part(seen, w))
        if w.start in named or times or share:
            out.append((w, w.start in named))
    return out


def only_a_factor(sentence: str, start: int, stop: int) -> bool:
    """Whether a part of a message says no more than a factor on the load, "Apply an SF of 1.25 on the load": it asks for no step of its own."""
    text = sentence[start:stop]
    return len(text.split()) <= 14 and any(start <= w.start < stop for w, _ in _called(sentence)) and not re.search(r"\?|\b(?:what|which|how|then|also|compare|find)\b", text, re.I)


def _said_to_be_in(sentence: str, place: Written) -> str | None:
    """What the sentence says has this very factor in it already, "load" or "strengths": "700 N/mm, which already includes a factor of safety of 1.5", "a factor of
    safety of 1.5 is already in the strengths". None where it says that of anything else, of another number, asks it, denies it, or states more than one load."""
    part, begins = _part(sentence, place), _start(sentence, place)
    before, after = part[:place.start - begins], part[place.stop - begins:]
    named_after = re.match(rf"\s*-?\s*(?:{_ITS_NAME})", after)
    if _DOUBT.search(before) or len({re.sub(r"[\s,]", "", m[1]).lower() for m in _LOAD_SAID.finditer(sentence)}) > 1:
        return None
    if (first := _FACTOR_FIRST.search(before)) and (first["name"] or named_after) and (said := _IS_IN.match(after[0 if first["name"] else named_after.end():] if named_after or first["name"] else "")):
        rest = after[(0 if first["name"] else named_after.end()) + said.end():]
        loads = len(re.findall(r"\b(?:loads?|forces?)\b", before, re.I))
        if _DOUBT_AFTER.search(rest) or _asks(sentence, begins + len(part), rest) or said["it"] and not (_STARTS_LOAD.match(before) and loads == 1 and not re.search(rf"\b{_OUR_STRENGTH}", before, re.I)):
            return None
        return "strengths" if said["strengths"] else "load"
    rest = after[named_after.end():] if named_after else after
    for of, words in _SAYS_IT_HAS.items():
        said = words.search(before)
        if not said or not (said["name"] or named_after or re.search(r"\bby\s*$", before, re.I)) or _DOUBT_AFTER.search(rest):
            continue
        link, comma = (said["link"] or "").lower(), re.match(r"\s*[,(]", before[said.end("subject"):])
        if _asks(sentence, begins + len(part), rest) and not (link == "which" and _A_QUESTION.search(before)):
            continue
        if not (link == "which" and comma) and (_THING_SAID.search(before) and of == "load" or _A_QUESTION.search(before)):
            return None  # "a repair for 600 N/mm that already has one", "does the load already include one"
        if link in ("and", "it") and of == "load" and not _STARTS_LOAD.match(before):
            return None  # "the requirement is 600 N/mm and includes one"
        if of == "load" and len(re.findall(r"\b(?:loads?|forces?)\b", before, re.I)) > 1:
            return None
        return of
    return None


def _asks(sentence: str, end: int, rest: str) -> bool:
    """Whether the words are themselves the question: "The load already includes a factor of safety of 1.5?"."""
    return sentence[end:end + 1] == "?" and not re.search(r"\w", rest)


def _has_it_already(sentence: str, place: Written) -> bool | None:
    """Whether the sentence says that its load, or its strengths, have the factor in them. None where its words can be read both ways, "the ultimate load is 700 N/mm, factor of
    safety 1.5", or say "already" beside the load of something else: a plan may then count it, which errs safe, or leave it out, and it is named."""
    if _said_to_be_in(sentence, place):
        return True
    part = _part(sentence, place)
    if _NOT_IN.search(part) and not _AGAIN.search(part):
        return False
    of_the_thing = _THING_HAS.search(part)
    if _IN_THE_LOAD.search(part) and (of_the_thing or _SAID_LOOSELY.search(part)):
        return None
    return None if not of_the_thing and _UNTOLD.search(part) else False


def factor_stated(written: str, unit: str | None, sentence: str, held: float | None = None) -> tuple[float | None, str | None]:
    """The factor of safety a step states as a number, or why it is not the sentence's. Beside a factor that stands (`held`) a short message may give the next
    one bare: "and with 2?"."""
    value = factor_written(written, unit, _factor_blind(sentence))
    if value is None:
        return None, f"safety.factor is a number of 1 or more the sentence calls a factor of safety, copied as it writes it, not {written!r}"
    if value == 1:
        return 1.0, None
    called = [w for w, _ in _called(sentence) if any(_alike(value, f) for f in _as_factors(w, sentence))]
    if not called and not (held and value <= 10 and len(sentence.split()) <= 8):
        return None, f"the sentence does not call {written} a factor of safety: state it under what the sentence says it is, or leave it out"
    if called and all(_has_it_already(sentence, w) is True for w in called):
        return None, "the sentence says its load has the factor of safety in it already: leave safety.factor out"
    if value < 1:
        return None, f"safety.factor is 1 or more, not {written}"
    return value, None


# A second mention of the factor that is counted, "keep that factor of safety on the load", says no more than these words. Any other ("usual", "strengths", "fitting") may make it another one.
_SAME_AGAIN = frozenset("""the our your my this that it its of with to for and or at by on so then now still if is are be have must should shall can could would will may does do we i you us me
    please use using want need needs apply take keep hold holds carry carries give find show check load loads force repair scarf joint applied safely safe safety margin margins reserve reserves n kn mm m in inch ft lb lbf kip kips per one""".split())
# "a safety factor of 1.25 on the strengths", "off the laminate's strength", "the strengths are divided by a safety factor of 1.25"; "1.5 on strength" and "for the strength of the repair" are said of the whole.
_ON_A_STRENGTH = re.compile(rf"^\s*(?:on|for|to|off|over|in)\s+(?!strength\b)(?:(?!loads?\b|forces?\b|joints?\b|repairs?\b|scarfs?\b|its\b|overall\b|strength\s+of\s+the\s+(?:joint|repair|scarf)\b)[\w'’]+\s+){{0,4}}?"
                            rf"(?!strength\s+of\s+the\s+(?:joint|repair|scarf)\b){_NO_LOAD.pattern}", re.I)


def _same_again(part: str) -> bool:
    return all(word in _SAME_AGAIN for word in re.findall(r"[a-z]+", _NAMED.sub(" ", part).lower()))


def _unmet(sentence: str, counted: Sequence[float], loads: Iterable[dict[str, Any]]) -> list[tuple[Written, bool | None]]:
    """The factors the sentence calls for that are not among those counted, and whether the load is said to have each already, None where that cannot be told. One it gives only as so
    many times the load is met by a load worked out as that."""
    worked = " ".join(str(entry.get("worked") or "").split("=")[0] for entry in loads)
    said = [w.bare for w in _numbers_said(worked)]
    seen = _factor_blind(sentence)
    return [(w, None if (has := _has_it_already(sentence, w)) is False and not named and _put_on_the_load(seen, w) is None else has) for w, named in _called(sentence)
            if not any(_alike(f, n) for f in _as_factors(w, sentence) for n in (*counted, 1.0)) and not (not named and any(_alike(w.bare, n) for n in said))]


def factor_unmet(sentence: str, counted: Sequence[float], held: float | None, loads: Iterable[dict[str, Any]], worked: Collection[int] = ()) -> str | None:
    """Why a plan does not do what the sentence says of a factor of safety, for the model's one more try. `counted`: the factors its description, its
    comparisons and the scarf it stands on count; `held`: the one the scarf had before; `loads`: the loads it states;
    `worked`: where the numbers stand that are worked into a strength or a size, as "a safety factor of 1.25 on the strengths" is."""
    left = [w for w, already in _unmet(sentence, counted, loads) if already is False and w.start not in worked]
    if left:
        said = " and ".join(sentence[w.start:w.stop].strip() for w in left)
        return f"the sentence asks for a factor of safety ({said}) that no step counts: state it once as safety.factor, in the description or as what is compared, and the load as the sentence writes it"
    if held and held in counted and 1 not in counted and _taken_off(sentence):
        return "the sentence takes the factor of safety off: state safety.factor as 1"
    return None


def _asked_for(before: str) -> bool:
    """Whether the words before a factor with no number ask for it, "what is the load and the factor of safety", and put none on: "with the usual one" does."""
    asked = list(_ASKS.finditer(before))
    return bool(asked) and all(word in _BETWEEN for word in re.findall(r"[a-z]+", before[asked[-1].end():].lower()))


# "With the load factored", no number and no name of a factor, asks for one. Not "already factored" or "the factored load", which the load has, and not where a number follows
_LOAD_FACTORED = re.compile(rf"\b(?:loads?|forces?|pull|push)\s+(?:of\s+[\d.,]*{_A_LOAD}\s+)?(?:(?:(?:must|should|has|have|needs?|is|are)\s+)?(?:to\s+)?(?:is|are|be|being)\s+)?(?:(?:suitably|properly)\s+)?factored\b(?:\s+up\b)?"
                            r"(?!\s+(?:in|into)\b)(?!\W*(?:(?:by|at|to|with|of|a|an|factor)\W+)*[\d.]*\d)", re.I)
_ONLY_ASKED = re.compile(r"\b(?:without|whether|is|are|was|were)\s+(?:(?:the|our|its|this|that|design|limit)\s+)*$", re.I)  # "is the load factored?"


def _with_no_number(sentence: str, called: list[tuple[Written, bool]], factored: bool) -> list[Written]:
    """The factors a sentence speaks of that no number belongs to, "and the usual safety factor on the strengths", each where its words stand. Not one that is asked for,
    taken off, or no more than the one that is counted, "that factor of safety"."""
    out: list[Written] = []
    pieces = _pieces(sentence)
    for part in _PARTS.finditer(sentence):
        text, spans = part[0], []
        for m in _MENTION.finditer(text):
            if spans and text[spans[-1][1]:m.start()].strip() in ("", "of"):
                spans[-1] = (spans[-1][0], m.end())  # "safety margin", "margin of safety of 0.5"
            else:
                spans.append((m.start(), m.end()))
        own = set()  # each number called a factor by its name has the words nearest it
        for w in (w for w, named in called if named and part.start() <= w.start < part.end()):
            start, stop = w.start - part.start(), w.stop - part.start()
            if spans:
                own.add(min(spans, key=lambda one: max(one[0] - stop, start - one[1])))
        off = [m.span() for m in _OFF.finditer(text) if not _NOT.search(text[:m.start()])]
        for a, b in spans:
            words, before, after = text[a:b], text[:a], text[b:]
            margin = bool(re.match(r"margin|reserve|safety\s+(?:margin|reserve)", words, re.I))
            own_piece = next((stop for w, stop in pieces if w.start >= part.start() + b and re.fullmatch(r"\s*(?:(?:of|is|=|:|at\s+least|about|to|now|be)\s*)*", sentence[part.start() + b:w.start])), None)
            if own_piece:  # it has its number, one that is not read whole
                out.append(Written(part.start() + a, own_piece, "", 0.0, 0.0))
                continue
            if (a, b) in own or any(start <= a < stop for start, stop in off) or _asked_for(before) or margin and _POSITIVE.search(text):
                continue
            if not _NAMED.search(words) and re.match(r"factors?\b|knock", words, re.I) and (re.match(r"\s*(?:(?:of|is|=|:|by|to)\s*)*[\d.]", after) or re.search(r"\d\s*%?\s*(?:for\s+the\s+|the\s+)?$", before)):
                continue  # "a knock-down factor of 0.8": the number is found used or named by itself
            the_one = factored and not margin and not _AGAIN.search(text) and re.search(r"\b(?:the|that|this|its|our|my)\s+$", before, re.I)
            if the_one and (_ASKS.search(before) or _same_again(before)) and _same_again(after):
                continue
            out.append(Written(part.start() + a, part.start() + b, "", 0.0, 0.0))
        if not factored and not spans and not any(part.start() <= w.start < part.end() for w, _ in called):
            out += [Written(part.start() + m.start(), part.start() + m.end(), "", 0.0, 0.0) for m in _LOAD_FACTORED.finditer(text) if not _ONLY_ASKED.search(text[:m.start()])]
    return out


# One number asked for more than once, read by these words, so another wording may still pass unnamed: "1.5 each for heat and for the fitting", "1.5 on heat, ditto on the fitting". Not "both plates", "each step" or "the same laminate": one factor on the load covers those.
_SIDES = r"(?:sides?|plates?|laminates?|patch(?:es)?|ends?|faces?|adherends?|sheets?|skins?|panels?|pl(?:y|ies)|layers?|steps?|slopes?|adhesives?|films?|bonds?|lengths?|widths?|materials?|repairs?|scarfs?|joints?|loads?|cases?|directions?|ways?|tension" \
         r"|compression|shear|bending|designs?|options?|questions?|answers?|parts?|lay-?ups?|thickness(?:es)?|conditions?|time|as|(?:next|new|old|other|last)\s+one)\b(?!(?:['’]s?)?\s+(?:strengths?|allowables?)\b)"
_OF_THE = r"(?:of\s+)?(?:(?:the|our|its|these|those|them|two|three|other|both|each|of)\s+)*(?:\w+\s+)?"
_EACH = rf"(?<!\bas )\b(?:(?:each|both)\b(?!\s+{_OF_THE}{_SIDES})(?!\s+(?:of\s+)?[\d.])|apiece\b|(?:every|per)\s+(?:one|cause|effect|source|reason|risk|item)\b)"
_ONCE_MORE = re.compile("|".join((
    _EACH, r"\bditto\b|\blikewise\b|\bsimilarly\b|\bone\s+like\s+(?:it|that)\b",
    rf"\banother\b(?!\s+(?:\w+\s+)?{_SIDES})", r"\bas\s+much\s+(?:for|on|to)\b",
    rf"\bsame\s+(?=(?:for|on|to|goes|applies|with)\b(?!\s+{_OF_THE}{_SIDES}))|\bsame\s+(?=(?:again|size|amount|number|value|once|too|as\s+well)\b)|(?:,|\band\b)\s*(?:the\s+)?same\s*$",
    r"\b(?:second|third)\s+time\b|\bitself\b|\b(?:equal|identical|similar|matching)\s+(?:one|amount|value)\b|(?:,|\band\b|\bwith\b|\bplus\b)\s*one\s+(?:for|on|to)\b",
    r"\bso\s+(?:does|do|should|must|is)\b(?!\s+(?:not|I|we|you)\b)|\b(?:needs?|gets?|wants?|requires?|takes?|has|have)\s+(?:(?:one|(?:the\s+)?same)\b(?=\s*(?:$|[,;)]|(?:too|also|as\s+well|for|on|and|again)\b))|it\s+(?:too|also|as\s+well|again)\b)",
    r"\bon\s+top\s+of\s+(?:(?:the|each|one\s+an)\s*other|it|that\s+one)\b|\bone\s+after\s+the\s+other\b|\b(?:compounded|stacked|cumulatively|individually|doubly)\b|\bone\s+(?:for|on)\b.*\bone\s+(?:for|on)\b",
    r"\bonce\s+(?:more|again)\b|\bonce\s+(?:for|on)\b|\b(?:then|plus|also|separately|as\s+well\s+as)\s+(?:for|on|to|against)\b|\bfor\b[^,;]*\bseparately\b|\bas\s+well\s+as\b|\btwice\b|\b(?:two|2|three|3)\s+times\b",
    r"(?<!half )(?:(?<!\bas much )\bagain\b)")), re.I)
_TOO = re.compile(r"(?:[,;(]|\band\b|\bplus\b|&)\s*(?P<what>[^,;]{1,60}?)\s+(?:too|also|as\s+well)\s*$", re.I)
_TOO_ALONE = re.compile(r"\b(?:too|also|as\s+well)\s*$", re.I)
_FOR_TWO = re.compile(r"\b(?P<by>for|on|against|over|because\s+of|due\s+to)\s+(?P<one>[^,;()]{1,40}?)\s*(?P<and>,\s*(?:and\b|&|plus\b)?|\band\b|&|\bplus\b)\s*(?P<again>(?:for|on|against|over|because\s+of|due\s+to)\s+)?(?P<two>[^,;()]{1,40})", re.I)
# what is no second thing the factor is for: "for heat and use a slope of", "for heat, the plate is thin"
_A_CLAUSE = re.compile(r"\b(?:is|are|was|were|has|have|had|use|using|with|apply|make|keep|take|put|add|set|change|do|I|we|it|they|you|that|then|so|but|at|in|under|if|when|because|as|to|no)\b", re.I)
_FOR_ALONE = re.compile(rf"^\W*(?:(?:and|also|plus|then)\s+)*(?:for|on|against)\s+(?!{_OF_THE}{_SIDES})(?:[\w'’-]+\s*){{1,5}}$", re.I)
_LOAD_AND_STRENGTH = re.compile(rf"\b(?:loads?|forces?)\s*(?:,|and|&|plus)\s*(?:and\s+)?(?:\w+\s+){{0,3}}?{_OUR_STRENGTH}|\b{_OUR_STRENGTH}\s*(?:,|and|&|plus)\s*(?:and\s+)?(?:\w+\s+){{0,3}}?(?:loads?|forces?)\b", re.I)
_EACH_NEEDS = re.compile(rf"{_EACH}[^,;]*\b(?:needs?|gets?|wants?|requires?|takes?|has|have|carry|carries|must|should|with)\b|\b(?:for|on|to|against)\s+(?:the\s+)?{_EACH}", re.I)
_A_COUNT = re.compile(rf"(?:twice|once|(?:two|2|three|3)\s+times|one)\b(?!\s+(?:and|point)\b)|(?:two|three)\s+(?:\w+\s+)?{_SIDES}", re.I)  # no value of its own: "each of the two plates", "two times"
_SEVERAL = re.compile(r"\b(?:factors|coefficients|margins)\b(?:\s+of\s+safety)?[^,;]*$", re.I)
_ELSE_DONE = re.compile(r"\b(?:what|which|how|find|give|show|tell|compare|check|try|run|solve|compute|calculate|look|start|please|will|would|can|could|does|is\s+it|thanks?)\b|(?:\bnot|\bnever|n['’]t)\b(?!\s+forget)", re.I)


def _more_than_once(sentence: str, place: Written, places: Sequence[Written]) -> tuple[int, int] | None:
    """Where the words stand that may ask for one factor more than once, or none. Its own part of the sentence is read up to the next number, a load's left aside, and the
    words before it; and the next part, where that is short, holds no number and is no question. What another number belongs to, "and another 1.25 for heat", is that number's."""
    part = next((m for m in _PARTS.finditer(sentence) if m.start() <= place.start < m.end()), None)
    if part is None:
        return None
    loads = [m.span() for m in _LOAD_SAID.finditer(sentence)]
    numbers = [w for w in _numbers_said(sentence) if not any(a <= w.start < b for a, b in loads)]
    follows = min((w.start for w in numbers if w.start >= place.stop and not _A_COUNT.match(sentence[w.start:])), default=len(sentence))
    end = min(part.end(), follows)
    after, numbered = sentence[place.stop:end], follows < part.end()
    own = re.match(rf"\s*-?\s*(?:{_ITS_NAME})?\s*(?:(?:too|also|as\s+well)\b(?!\s+as\b))?", after)
    skip = own.end() if own else 0

    def clause(a: int, b: int) -> tuple[int, int, bool]:
        """Where the clause of the words found stands in `after`, and whether a number follows it with nothing between."""
        start = max((m.end() for m in re.finditer(r"[,;(]|\band\b", after[:a])), default=0)
        stop = next((m.start() for m in re.finditer(r"[,;)]", after[b:])), None)
        return start, len(after) if stop is None else b + stop, stop is None and numbered

    for m in _ONCE_MORE.finditer(after, skip):
        start, stop, leads = clause(m.start(), m.end())
        if leads and not re.match(_EACH, m[0], re.I) or _ELSE_DONE.search(after[start:m.start()]):
            continue
        return place.start, place.stop + stop
    text = after[skip:]
    if not numbered and (m := _TOO.search(text)) and not _ELSE_DONE.search(m["what"]) and not re.search(rf"\b{_SIDES}", m["what"], re.I):
        return place.start, end
    for m in _FOR_TWO.finditer(text):
        sides = [bool(re.search(rf"\b{_SIDES}", m[k], re.I)) for k in ("one", "two")]
        listed = m["again"] or not (sides[1] or _A_CLAUSE.search(m["two"]) or m["and"].strip() == "," and len(m["two"].split()) > 4)
        if listed and not all(sides) and not _ELSE_DONE.search(m["two"]) and not (numbered and m.end() == len(text)):
            return place.start, place.stop + skip + m.end()
    if (m := _LOAD_AND_STRENGTH.search(text)) and not _ELSE_DONE.search(m[0]) and not (numbered and "," not in text[m.end():]):
        return place.start, place.stop + skip + m.end()
    since = max([part.start(), *(w.stop for w in numbers if part.start() <= w.start < place.start and not _A_COUNT.match(sentence[w.start:]))])
    before = sentence[since:place.start]
    own_clause = before[max((m.end() for m in re.finditer(r"[;(]|,(?!\s*(?:and\b|use\b|apply\b|take\b|put\b|the\s+factor))", before)), default=0):]
    alone = not any(w is not place and part.start() <= w.start < part.end() for w in places)
    if _EACH_NEEDS.search(own_clause) or alone and _SEVERAL.search(own_clause):
        return place.start - len(own_clause), place.stop
    if any(w.start > place.start and w.start < part.end() for w in places):
        return None
    later = next((m for m in _PARTS.finditer(sentence) if m.start() >= part.end() and m[0].strip()), None)
    if later is None or len(later[0].split()) > 12 or sentence[later.end():later.end() + 1] == "?" or any(later.start() <= w.start < later.end() and not _A_COUNT.match(sentence[w.start:]) for w in numbers) or _ELSE_DONE.search(later[0]):
        return None
    first = _ONCE_MORE.search(later[0]) or _TOO_ALONE.search(later[0]) or _FOR_ALONE.search(later[0])
    if first and not re.search(rf"\b{_SIDES}\s+(?:is|are)\b", later[0], re.I):
        return later.start(), later.end()
    return None


def factors_said(sentence: str, stated: float | None = None, compared: Sequence[float] = (), loads: Iterable[dict[str, Any]] = (), worked: Mapping[int, list[str]] | None = None,
                 table: Mapping[str, Any] | None = None, strengths: Sequence[str] = ()) -> tuple[list[dict[str, Any]], set[int]]:
    """Every factor of safety a message states, one entry for each place it is written in, never two as one, for the record the page keeps over the conversation
    (ADR-0243 amendment 6); and where the numbers of them stand. `at`: the values by path the plan put it in, none where it is in none. `value`: what it
    comes to, none where the words leave that open or give no number. `repeats`: on a second entry after the factor's own, words that may ask for that number once more. What is in a value is what the plan did and what the person said of their own load:
    `stated`, the factor the plan states, has one place; `compared`, those a comparison works, one each; `worked` (`worked_at`), the strengths and
    sizes; `loads`, those the plan states with what each was worked from; `table`, the scarf after the plan, with its `strengths`. Given the sentence alone, as for a message that is
    not worked, none is in anything."""
    worked, table = worked or {}, table or {}
    seen, called = _factor_blind(sentence), _called(sentence)
    places = [w for w, _ in called]
    places += [w for w in _numbers_said(seen) if w.quantity == "share" and _SPARE.match(sentence[w.stop:]) and not any(w.start == other.start for other in places)]  # "with 50 % in hand"
    may_be = {w.start: _as_factors(w, sentence) for w in places}
    places = [w for w in places if not may_be[w.start] or any(f > 1 for f in may_be[w.start])]  # 1 takes the factor off, and what is below it is a number like any other
    named = {w.start for w, by_name in called if by_name}
    at: dict[int, list[str]] = {w.start: list(worked[w.start]) for w in places if worked.get(w.start)}
    value: dict[int, float] = {}
    already: set[int] = set()
    for w in places:
        if w.start not in at and (of := _said_to_be_in(sentence, w)):  # each by the words about itself, no other of the same part
            at[w.start] = list(strengths) if of == "strengths" else [f"applied.{key}" for key in ("load", "stress") if (table.get("applied") or {}).get(key) is not None]
            already.add(w.start)

    def take(number: float, among: list[Written]) -> Written | None:
        return next((w for w in among if w.start not in at and w.start not in beside and any(_alike(f, number) for f in _as_factors(w, sentence))), None)

    beside: set[int] = set()  # in a comparison, each in its own row
    for number, where in [*([(stated, "safety.factor")] if stated and stated > 1 else []), *((n, "") for n in compared if n > 1)]:
        w = take(number, places)
        if w is None and (w := take(number, [n for n in _numbers_said(seen) if not any(n.start == p.start for p in places)])):  # "and with 2?"
            places.append(w)
            may_be[w.start] = _as_factors(w, sentence)
        if w is None:
            continue
        value[w.start] = number
        if where:
            at[w.start] = [where]
        else:
            beside.add(w.start)
    for entry in loads:  # "1.5 times the load", worked into the load the plan states: each number of a working is one place's
        left = str(entry.get("worked") or "").split("=")[0]
        for m in re.finditer(r"(?<![\d.])\d+(?:\.\d+)?", left):
            if re.search(r"[/÷]\s*$", left[:m.start()]):
                continue
            w = next((w for w in places if w.start not in named and w.start not in at and w.start not in beside and any(_alike(n, float(m[0])) for n in (w.bare, *may_be[w.start]) if n > 1)), None)
            if w:
                at[w.start] = [entry["path"]]
    without = [(w, None) for w in _with_no_number(sentence, called, any(n > 1 for n in (stated or 0, *compared, *((table.get("safety") or {}).get("factor") or 0,))))]
    out = []
    for w, by in sorted([*((w, may_be[w.start]) for w in places), *without], key=lambda one: one[0].start):
        above = sorted({f for f in by or () if f > 1})
        factor = {"value": value.get(w.start, above[0] if len(above) == 1 else None), "at": at.get(w.start, []) if by is not None else [], "compared": w.start in beside, "already": w.start in already}
        out.append({"quote": said_left(sentence, [(w, NOT_USED)], [])[0]["quote"], "reason": FACTOR_STATED, "factor": factor})
        if by is not None and (more := _more_than_once(sentence, w, places)) and not any(more[0] <= one.start < more[1] for one, _ in without):  # "another safety factor for heat" has its own entry
            out.append({"quote": sentence[more[0]:more[1]].strip(" ,;("), "reason": FACTOR_STATED, "factor": {"value": None, "at": [], "compared": False, "already": False, "repeats": True}})
    return out, {w.start for w in places}


def numbers_unsaid(sentence: str, factors: Collection[int], unused: Callable[[Collection[int]], list[tuple[Written, str]]],
                   needs: Callable[[list[tuple[Written, str]]], list[dict[str, list[float]] | None]]) -> list[dict[str, Any]]:
    """Every number of a message that no value of its plan uses and that is no factor of the record (`factors`, where those stand), in the engineer's own words with what the
    scarf's values have to be for it to be used, where that can be told."""
    left = [(w, NOT_USED if reason == NO_FACTOR else reason) for w, reason in unused(factors)]
    out: list[dict[str, Any]] = [*said_left(sentence, left, [])]
    told = [(said_left(sentence, [one], [])[0], need) for one, need in zip(left, needs(left), strict=True)] if left else []
    for part in out:  # the words shown may hold two numbers: what each needs, or nothing where one's cannot be told
        own = [need for said, need in told if said == part]
        if own and all(need is not None for need in own):
            part["needs"] = {path: do for need in own for path, do in need.items()}
    return out


__all__ = ["FACTOR_STATED", "SLOPE_ONE", "SLOPE_TO", "factor_stated", "factor_unmet", "factors_said", "number_pieces", "numbers_unsaid", "only_a_factor"]
