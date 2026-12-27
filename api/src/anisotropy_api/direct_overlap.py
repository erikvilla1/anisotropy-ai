"""The overlap a bonded lap needs for its load, on the average shear stress alone (ADR-0248): the load, with the factor on it, over what the adhesive may carry and over the bonds.

It is the least there can be and says so: the shear stress at the ends is above the average, so a longer overlap may be needed, and past some length none helps. What goes in is
held to the message's own words: one load for each unit of the whole joint's width, one shear value of the adhesive's, and as many bonds as the message says."""

from __future__ import annotations

import math
import re
from typing import Any

from .bolted_words import Written, _alike, _clause, _numbers_said
from .direct_bare import AVERAGE_STRENGTH, bonds_said, middle_passes
from .direct_names import _BOND, POISSON, SHEAR, STRENGTH, STRESS, _owner, _parts, _subject, factor_said, named
from .direct_rows import WIDTH

NEEDED = "overlap"  # the kind of its row
_BONDS = {"1": 1, "one": 1, "2": 2, "two": 2}
_GAP = re.compile(r"\b(?:straps?|strapped|splic\w+|butt\w*)\b", re.I)
_SHEAR_SIGN = re.compile(r"(?:\bshear(?:\s+(?:stress|strength|allowable))?|\btau(?:_\w+)?|τ\w*)\s*[:=]\s*$", re.I)  # "allowable shear stress: 8 MPa"
_AT_ITS_MOST = re.compile(r"\b(?:peaks?|highest|largest|maxim\w+\s+shear|local|ends?|edges?|plastic\w*|creep|elastic\s+trough)\b", re.I)
_NOT_THE_SHEAR = re.compile(r"\b(?:peel\w*|cleav\w+|tensile|tension|compressi\w+|bearing|flexur\w+|bend\w*|interlaminar|modul\w+|stiffness)\b", re.I)
_OTHER_LOAD = re.compile(r"\b(?:bend(?:ing|s)?|moments?|out[\s-]of[\s-]plane|transverse(?:ly)?|pressures?|impact\w*|twist\w*)\b", re.I)
_LEFT_ASIDE = re.compile(r"\b(?:ignor\w+|neglect\w*|disregard\w*|no|without)\s+(?:any\s+|the\s+|all\s+)?$", re.I)
_LAP = r"(?:over\s*-?\s*laps?|laps?|bonds?|bond\s*-?\s*lines?|bonded\s+(?:area|region|joint|lap|overlap)|joint|glue\s*-?\s*lines?|adhesives?|glue)"
ASKED = re.compile(  # the question it answers, from its first word: the length of the overlap
    rf"\b(?:what|which|how\s+(?:much|large|big|long))\b(?:\s+(?:is|are|must|should|has|does|do|would|will|can|the|a|an|be))*\s+(?:(?:least|minimum|smallest|shortest|required|necessary|needed|total|lap|bond(?:ed)?|joint|glue|adhesive)\s+)*"
    rf"(?:over\s*-?\s*laps?(?:\s+lengths?)?\b(?!\s*(?:width|area|thickness))|lengths?\b(?!\s+of)|lengths?\s+of\s+(?:the\s+|an?\s+)?{_LAP}\b)"
    rf"|\bhow\s+(?:long|large|big)\s+(?:a\s+|an\s+)?(?:must|should|does|has|do|would|is)?\s*(?:the\s+|an?\s+|its\s+)?{_LAP}\b"
    r"|\b(?:find|give|calculate|determine|work\s+out|size|estimate|compute)\s+(?:me\s+)?(?:the\s+|an?\s+)?(?:(?:least|minimum|smallest|shortest|required|necessary|needed|lap|bond(?:ed)?)\s+)*(?:over\s*-?\s*laps?(?:\s+lengths?)?|lengths?\s+of\s+(?:the\s+|an?\s+)?(?:over\s*-?\s*lap|lap|bond))\b(?!\s*(?:width|area|thickness))", re.I)
_MORE_ASKED = re.compile(r"\b(?:width|thick\w*|diameter|bolts?|rivets?|fasteners?|straps?|plates?|as\s+strong\s+as|full\s+strength)\b", re.I)


def how_many(text: Any) -> int | None:
    return _BONDS.get(str(text).strip().lower())


def _a_shear_value(text: str, place: Written) -> bool:
    """Whether a stress of the message is what the adhesive carries in shear, by its own words: not a part's, and not peel, tension or a modulus."""
    if place.quantity != "stress" or _NOT_THE_SHEAR.search(_clause(text, place).text):
        return False
    kinds, whose = named(text, place), _owner(text, place)
    if not kinds and _SHEAR_SIGN.search(text[:place.start]):
        kinds = {SHEAR}
    if not kinds or kinds - {SHEAR, STRENGTH, STRESS} or _parts(whose) or not _BOND.search(whose) and _parts(_subject(text, place)):
        return False
    return SHEAR in kinds or STRENGTH in kinds and bool(_BOND.search(whose))


def on_the_width(load: Any, text: str) -> str | None:
    """What a load of the message is on, with the one more form a bonded joint has: what the middle part passes to the two outer ones."""
    if load.of is None and load.row is None:
        places = [one for one in _numbers_said(text) if any(_alike(one.value, own.value) and one.quantity == own.quantity for own in _numbers_said(load.said))]
        if places and all(middle_passes(one, text) for one in places):
            return WIDTH
    return load.of


def _lowers(text: str, place: Written, factor: float | None) -> bool:
    """Whether a number is a share or a fraction that may change the load or the strength, and is not the factor that is counted: "30 % less when wet", "a knockdown of 0.8"."""
    if place.quantity not in ("", "share") or named(text, place) == {POISSON} or factor and any(_alike(one, factor) for one in (place.bare, 1 + place.bare / 100)):
        return False
    return place.quantity == "share" or not float(place.bare).is_integer()


def unfit(load: Any, strength: Any, factor: float | None, text: str) -> str:
    """Why the message's words do not let an overlap be worked from this load and this strength; nothing where they do."""
    if found := next((one for one in _OTHER_LOAD.finditer(text) if not _LEFT_ASIDE.search(text[:one.start()])), None):
        return f"the message writes “{found[0]}”, and this counts a steady pull along the joint alone"
    numbers = _numbers_said(text)
    if strength.row is not None:
        return "strength is a number of the message: what it says the adhesive may carry in shear"
    shears = [one for one in numbers if _a_shear_value(text, one)]
    its = [one for one in _numbers_said(strength.said) if one.quantity == "stress"]
    if not its or not any(_alike(one.value, its[0].value) for one in shears):
        return f"the message does not write {strength.said} as what the adhesive carries in shear"
    rivals = [*shears, *(one for one in numbers if one.quantity == "stress" and not named(text, one) and not _parts(_owner(text, one)) and not _NOT_THE_SHEAR.search(_clause(text, one).text))]
    if other := next((one for one in rivals if not _alike(one.value, its[0].value)), None):
        return f"the message writes two shear values of the adhesive, and {text[other.start:other.stop].strip()} is the other: ask which one holds"
    if other := next((one for one in numbers if _lowers(text, one, factor)), None):
        return f"the message writes “{text[other.start:other.stop].strip()}”, which no input here counts and which may change the load or the strength"
    if len([one for one in numbers if not one.quantity and factor_said(text, one)]) > 1:
        return "the message writes more than one factor: ask which of them the overlap is to count"
    if found := next((found for one in shears if (found := _AT_ITS_MOST.search(_clause(text, one).text))), None):
        return f"the message holds {strength.said} to the shear stress at its highest (“{found[0]}”), and this counts the average alone"
    if load.factored:
        return f"{load.row.id} has a factor of safety in it: give the load without it, and the factor as factor"
    if load.row is not None and load.row.carries or load.strong:
        return f"{load.said} is what can be carried, and load is what the joint has to carry"
    line = load.value / 1000  # as the message's numbers are held: N/mm, N and mm
    if other := next((one for one in numbers if one.quantity == "line" and not _alike(one.value, line)), None):
        return f"the message writes another load for each unit of width, {text[other.start:other.stop].strip()}: ask which one holds"
    widths = [one.value for one in numbers if one.quantity == "length"]
    if other := next((one for one in numbers if one.quantity == "force" and not any(math.isclose(one.value, line * wide, rel_tol=1e-3) for wide in widths)), None):
        return f"the message writes another load, {text[other.start:other.stop].strip()}: ask what it is on"
    return ""


def bonds_of(given: Any, text: str) -> tuple[int, str]:
    """How many bonds share the load, or 0 and why not; the message says it, and never the AI alone."""
    count, said = how_many(given), bonds_said(text)
    if count is None:
        return 0, "bonds is 1 or 2, the bonds that share the load"
    if said is None:
        return 0, ""  # to be asked
    if said != count:
        return 0, "the message is of a joint this does not work, or of both a single and a double lap" if said == 0 else f"the message says {said} bond{'s' if said > 1 else ''} share{'s' if said == 1 else ''} the load, and not {count}"
    return count, ""


def name_of(load: str, strength: str, bonds: int, factor: float | None, counted: str, text: str) -> str:
    where = " on each side of the gap" if _GAP.search(text) else ""
    taken = "" if AVERAGE_STRENGTH.search(text) else f"{strength} is taken as what that average may reach, which the message does not say; "
    return (f"Least overlap length{where}, from the average shear stress alone, {counted}: {load}{f', times {factor:g}' if factor else ''}, divided by {strength}{' and by the two bonds' if bonds == 2 else ', in one bond'}; "
            f"{taken}the shear stress at the ends is higher than the average and is not worked, so a longer overlap or another joint may be needed")


def answers(quote: str) -> bool:
    """Whether a question is for the length of the overlap, and for nothing besides."""
    return bool(ASKED.search(quote)) and not _MORE_ASKED.search(quote) and not _AT_ITS_MOST.search(quote)


__all__ = ["NEEDED", "answers", "bonds_of", "name_of", "on_the_width", "unfit"]
