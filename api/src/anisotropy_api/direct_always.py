"""What every direct answer says whatever the message's words are (ADR-0248): which factor of safety is in its numbers and where, how many bonds a bonded joint was counted with, and that
every bolt was counted as whole.

They are worked from what the calls did, and not from the message. No reading of free text can be shown complete, so what an answer stands on is written in the answer itself. `Direct.reply`
is the one place that calls this, and a fixture of the tests holds every answer the tests make to it.

Three doubts that a number alone does not show are asked about before: a second factor given in the clause of the one counted, a joint whose number of bonds the message leaves open, and a
number of bolts for a joint that has lost one."""

from __future__ import annotations

import re
from collections.abc import Iterable

from .bolted_words import _BOLT, _BOLT_NAMED, _alike, _as_factors, _numbers_said
from .direct_bare import kinds_said
from .direct_names import factor_said

NONE_COUNTED = "No factor of safety is counted."
NO_OTHER = "No other factor is counted."
WHERE = {"count": "on the load", "overlap": "on the load", "design_load": "on the load", "allowed": "on what can be carried", "margin": "in the margin"}  # each step that takes a factor
IN_THE_SOLVER = "in the margins and the loads allowed"
BONDS = {1: "Counted as one bond, a single lap. If two bonds share the load, call the joint a double lap and ask again.",
         2: "Counted as two bonds, a double lap. If one bond carries the load, call the joint a single lap and ask again."}
BONDS_BUILT = "Counted as one bond between the two parts. If two bonds share the load, call the joint a double lap and ask again."  # a scarf, a doubler or steps
WHICH_LAP = "whether one bond carries the load, as in a single lap, or two share it, as in a double lap"
_NAMES_BOTH = "; the message speaks of both kinds, so name only the one that this joint is"


def factor_line(shown: list[tuple[str, frozenset[tuple[float, str]]]]) -> str:
    """The factor of safety in an answer's results: the name of each with the factors in it and where each was counted."""
    groups: dict[frozenset[tuple[float, str]], list[str]] = {}
    for name, factors in shown:
        groups.setdefault(factors, []).append(name)
    if not any(groups):
        return NONE_COUNTED
    if len(groups) == 1:
        return " ".join([*_counted(next(iter(groups))), NO_OTHER])
    short = {name: re.split(r"[:;,]", name)[0] for name, _ in shown}
    if len({(short[name], factors) for name, factors in shown}) != len({short[name] for name, _ in shown}):  # two results of one short name, one with the factor in it
        short = {name: name for name in short}
    out = []
    for factors, names in sorted(groups.items(), key=lambda one: not one[0]):  # those with a factor first
        its = "; ".join(dict.fromkeys(f"“{short[name]}”" for name in names))
        out += [f"{one[:-1]}, for {its}." for one in _counted(factors)] or [f"No factor of safety is counted for {its}."]
    return " ".join([*out, NO_OTHER])


def _counted(factors: Iterable[tuple[float, str]]) -> list[str]:
    return [f"The factor of {factor:g} is counted once, {where}." for factor, where in sorted(factors)]


def bonds_line(bonds: int, plain: bool) -> str:
    return BONDS[bonds] if bonds == 2 or plain else BONDS_BUILT


def which_lap(text: str) -> str:
    """What is asked where the message does not settle how many bonds share the load, with what would end it."""
    return WHICH_LAP + (_NAMES_BOTH if len(kinds_said(text)) > 1 else "")


# ------------------------------------------------------------------------------------------------------------------------ a second factor, told without a number

_CLAUSE_END = re.compile(r"[.;?!](?=\s|$)")
_NOUN = r"(?:loads?|forces?|pulls?|strengths?|stress(?:es)?|allowables?|yield|ultimate|limit|adhesives?|glue|bonds?|joints?|plates?|bolts?|rivets?|fasteners?|materials?|bearing|shear|tension|fittings?|parts?|laminates?)"
_THING = rf"(?:(?:the|its|their|an?|each|every|all|both|any)\s+)*(?:(?!(?:the|an?|its|how|what|which|is|are|find|give|show|size|work)\b)[\w-]+\s+){{0,2}}?{_NOUN}"
_AND = r"\s*(?:,\s*(?:and|then|plus)?|\band\b|\bplus\b|&|/|\bas\s+well\s+as\b|\b(?:along|together)\s+with\b)\s*"
_ON = r"(?:on|for|to|against|over|in)\s+"
_TWO_THINGS = re.compile(rf"^\W*(?:(?:as\s+)?(?:an?\s+|the\s+)?(?:safety\s+)?factor(?:\s+of\s+safety)?\s+)?(?:goes\s+)?(?:{_ON}(?:both\s+)?{_THING}{_AND}(?:{_ON})?{_THING}\b(?!\s*(?:=|:|(?:is|are|has|have|can|carr\w+|may)\b|of\s+\d|\d))|{_ON}both\b|(?:each|apiece)\b)", re.I)
_A_FACTOR = r"(?:an?\s+|the\s+)?(?:safety\s+)?(?:factors?|FOS|FS|SF)\b[^.;?!,]*$"
_TAKE = r"(?:(?:must|should|shall|will|to|then|also|each|both|all)\s+)*(?:takes?|gets?|has|have|needs?|carr(?:y|ies)|uses?|sees?|with|at|under)\s+"
_EACH_TAKES = re.compile(rf"\b{_THING}{_AND}{_THING}\s+{_TAKE}{_A_FACTOR}|\b(?:each|both)\s+{_TAKE}{_A_FACTOR}", re.I)
_THE_SAME = re.compile(rf"\b(?:same|equal|identical|likewise|ditto|similar(?:ly)?|as\s+much|so\s+(?:does|do|is|are|has|have))\b(?!\s+(?:[\w-]+\s+)?(?:{_NOUN[3:-1]}|thickness\w*|size|width|number|way)\b)"
                       r"|\b(?:also|too|as\s+well|second|another|again|twice|additional|extra|further|once\s+more)\b[^.;?!]*\b(?:loads?|strengths?|factor|one|fittings?|materials?|allowables?|yield|ultimate|stress)\b"
                       r"|\b(?:loads?|strengths?|fittings?|materials?|allowables?|yield|ultimate|stress)\b[^.;?!]*\b(?:also|too|as\s+well|again|once\s+more)\b", re.I)
_SETTLED = re.compile(r"\b(?:in\s+all|in\s+total|altogether|overall|once\s+only|only\s+once|one\s+factor)\b", re.I)


def second_factor(text: str, factor: float) -> str:
    """The clause of the counted factor where it also gives a factor to a second thing without writing its number again: "2 on the load, and the same on the strength". Nothing where it
    does not, or says that the factor is the whole of it."""
    for place in _numbers_said(text):
        if not factor_said(text, place) or not any(_alike(one, factor) for one in _as_factors(place, text)):
            continue
        clause = _clause_of(text, place.start, place.stop)
        before, after = text[clause[0]:place.start], text[place.stop:clause[1]]
        if not _SETTLED.search(before + after) and (_TWO_THINGS.match(after) or _EACH_TAKES.search(before) or _THE_SAME.search(after)):
            return text[clause[0]:clause[1]].strip()
    return ""


def _clause_of(text: str, at: int, to: int) -> tuple[int, int]:
    """The sentence around a number or words: it ends at a stop that is no decimal point."""
    start = max((one.end() for one in _CLAUSE_END.finditer(text, 0, at)), default=0)
    end = _CLAUSE_END.search(text, to)
    return start, end.start() if end else len(text)


def which_factor(clause: str, factor: float) -> str:
    return f"whether the factor of {factor:g} is counted once or twice, as “{clause}” may give a second one: write the one factor to count in all, {factor:g} or {factor * factor:g}"


# ------------------------------------------------------------------------------------------------------------------------ a bolt that is not there or not whole

def whole_line(number: bool, text: str) -> str:
    """What stands on a number of bolts, whichever way it was worked, and on what was worked from one (`number`: it is the number itself that is shown): none of them has failed or is missing."""
    each = "bolt" if _BOLT_NAMED.search(text) else "one"
    return f"The number needed is counted with every {each} in place and whole: none is added for one that fails or is missing." if number else f"Counted with every {each} in place and whole."


_ONE_BOLT = rf"(?:any|an?|one|1|two|2|some)\s+(?:(?:of\s+)?(?:the|its|these|those|our)\s+)?(?:(?!(?:of|and|or)\b)[\w-]+\s+){{0,2}}?{_BOLT}"
_IS = r"(?:(?:has|have|had|is|are|was|were|be|been|being|may|might|can|could|should|will|to|already|then|later|also|get|gets)\s+)*"
_OUT = r"(?:fail(?:s|ed|ing)?|break(?:s|ing)?|broken?|missing|lost|gone|out|removed|absent|left\s+out|taken\s+out|falls?\s+out|cracked|damaged)"
_ITS_STRENGTH = r"(?!\s+(?:(?:is|occurs?|happens|takes\s+place)\s+)?(?:at|in|by|under|when|until|once|occurs?|happens)\b)"  # "one bolt fails at 12 kN" is what it carries
_NOT_A_CASE = r"(?<!\bno\s)(?<!\bnot\s)(?<!\bwithout\s)(?<!\bbefore\s)(?<!\buntil\s)(?<!\bwhich\s)"
_A_BOLT_OUT = re.compile(rf"{_NOT_A_CASE}\b{_ONE_BOLT}\s+{_IS}{_OUT}\b{_ITS_STRENGTH}|{_NOT_A_CASE}\b(?:loss|failure|removal|absence|breakage|breaking)\s+of\s+{_ONE_BOLT}\b{_ITS_STRENGTH}"
                         rf"|\b(?:lose|loses|losing|lost|without|missing)\s+{_ONE_BOLT}\b(?!\s+{_IS}{_OUT}\b)|{_NOT_A_CASE}\b(?:missing|broken|failed|lost|damaged|cracked)\s+{_BOLT}\b|\bfail(?:s|ing)?[\s-]?safe\b", re.I)
_ALL_WHOLE = re.compile(rf"(?<!\bnot\s)\b(?:all|every)\s+(?:of\s+)?(?:the\s+)?{_BOLT}\s+(?:(?:is|are|as|be|being|counted|taken|in\s+place|and)\s+)*(?:whole|intact|in\s+place)\b", re.I)


def a_bolt_out(text: str) -> str:
    """The clause that asks for a joint with a bolt that has failed or is missing, which no number of bolts here is worked for. Nothing where the message says that every bolt is whole.
    What these words miss is said all the same by `whole_line`."""
    if not _BOLT_NAMED.search(text) or _ALL_WHOLE.search(text) or not (found := _A_BOLT_OUT.search(text)):
        return ""
    start, end = _clause_of(text, *found.span())
    return text[start:end].strip()


def with_all_whole(clause: str) -> str:
    return f"whether the number is wanted with every bolt whole: “{clause}” speaks of one that is not, and no number is worked for that here. Write “with every bolt whole” for the number with none failed or missing"


__all__ = ["BONDS", "BONDS_BUILT", "IN_THE_SOLVER", "NONE_COUNTED", "NO_OTHER", "WHERE", "a_bolt_out", "bonds_line", "factor_line", "second_factor", "which_factor", "which_lap", "whole_line", "with_all_whole"]
