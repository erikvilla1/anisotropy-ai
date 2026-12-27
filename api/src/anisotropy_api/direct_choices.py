"""The settings of a solver that are a choice and not a number (ADR-0248, VR-201). The AI writes them, no number of the message holds them, and most move the result, so
each one that went in is said in the answer from its entry, whatever the message's words are. One of them can only make a joint read too strong, every bolt carrying the same: it is
refused unless the message says so. `BOLTED` and `BONDED` hold every such setting the two solvers take; a test holds them to the solvers' own lists."""

from __future__ import annotations

import re
from typing import Any

from .bolted_words import _BOLT
from .direct_loads import _sentences

ALIKE = "stiffness.method"
NO_CONCENTRATION = "with no stress concentration at the holes counted"
IN_VALUES = "values"  # said in the list of the values used
IN_LOADS = "loads"  # said where the answer says what each load was taken to be on
ON_RESULT = "result"  # said in the results' own names
NO_NUMBER = "none"  # it moves no result a direct answer gives

# what the answer says for each value of each setting: a sentence, or one of the marks above
BOLTED: dict[str, dict[str, str]] = {
    "shear": {"single": IN_VALUES, "double": IN_VALUES},
    "kind": {"joint": NO_NUMBER, "patch": "The outer plate is taken as a patch over a hole in the inner one"},
    "applied.on": {"whole": IN_LOADS, "half": IN_LOADS},
    "applied.width_is": {"joint": IN_LOADS, "strip": IN_LOADS, "unclear": IN_LOADS},
    "stiffness.method": {"equal": IN_LOADS, "whole_joint": "The rows' shares of the load are worked from the stiffness of the plates and the bolts, by Huth's formula on the whole joint",
                         "half_joint": "The rows' shares of the load are worked from the stiffness of the plates and the bolts, by the half-joint method"},
    "stiffness.constants": {"bolted_metal": "The bolts' stiffness is taken as in bolted metal plates", "riveted_metal": "The bolts' stiffness is taken as in riveted metal plates",
                            "bolted_composite": "The bolts' stiffness is taken as in bolted carbon/epoxy plates"},
    "stiffness.held": {"last_outer": NO_NUMBER, "first_inner": NO_NUMBER},
    "concentration.method": {"none": ON_RESULT, "width_only": "The stress concentration at the holes is taken as W/d + d/W, from the width for each bolt and the hole alone",
                             "end_distance": "The stress concentration at the holes is taken from the hole, the width for each bolt and the distance to the plate's end"},
    "bolt.holes": {"kept": "The bolts are taken to go in the holes there are", "new": "The bolts are taken to go in new holes", "open": "Whether the bolts go in the holes there are is taken as not said"},
    "members.inner.material": {"metal": "The plate the load comes in through is taken as metal", "composite": "The plate the load comes in through is taken as a composite"},
    "members.outer.material": {"metal": "The plate the load leaves through is taken as metal", "composite": "The plate the load leaves through is taken as a composite"},
    "members.all.material": {"metal": "Both plates are taken as metal", "composite": "Both plates are taken as a composite"},
}
BONDED: dict[str, dict[str, str]] = {
    "middle": {"load_in": "Worked as a double lap, with the part the load comes in through in the middle of two bonds", "load_out": "Worked as a double lap, with the part the load leaves through in the middle of two bonds"},
    "doubler": {"load_out": "Worked as a doubler bonded on a part that runs on, and not as a lap between two parts"},
    "check.criterion": {"max_stress": "The plies are checked by maximum stress", "tsai_hill": "The plies are checked by Tsai-Hill", "tsai_wu": "The plies are checked by Tsai-Wu"},
    "adherends.load_in.plies_dropped_at": {"bond": "The plies of the part the load comes in through are taken to end at the bond", "outside": "The plies of the part the load comes in through are taken to end at its outside"},
    "adherends.load_out.plies_dropped_at": {"bond": "The plies of the part the load leaves through are taken to end at the bond", "outside": "The plies of the part the load leaves through are taken to end at its outside"},
    "axis.from": {"load_in": NO_NUMBER, "load_out": NO_NUMBER},  # which end a place is measured from
}
CHOICES = {"bolted_joint": BOLTED, "bonded_joint": BONDED}

_MANY = rf"(?:(?:{_BOLT})|rows?|fasteners?|rivets?|pins?|screws?)"
_EVENLY = r"(?:equally|evenly|alike|uniformly)(?![\s-]*(?:spac|pitch|siz|thick|plac|strong|stiff))"
_SAME = rf"(?:{_EVENLY}|(?:the\s+same|an?\s+equal|an?\s+even|equal|even)\s+(?:shares?|parts?|loads?|forces?|amounts?)(?!\s+as\b))"
_SHARES = r"(?:shar(?:e|es|ed|ing)|split|splits|divid(?:e|es|ed|ing)|distributed|carry|carries|carrying|carried|take|takes|taking|taken|see|sees|spread|loaded|get|gets)"
# only small words may stand between: another thing named there is a sentence about something else
_SMALL = r"(?:\s+(?:all|both|each|every|of|them|it|this|that|these|those|the|total|whole|applied|load|loads|force|pull|out|up|is|are|be|to|will|would|can|may|has|have|in|on|joint|together|assumed|considered|taken|said|known|[\d.,]+\s*(?:kN|N|lbf?|kips?))){0,7}?"
_ALIKE = re.compile(rf"\b{_MANY}{_SMALL}\s+{_SHARES}{_SMALL}\s+{_SAME}"  # the bolts share the load equally
                    rf"|\b{_MANY}{_SMALL}\s+{_EVENLY}\s+{_SHARES}\b"  # the bolts equally share the load; the rows are evenly loaded
                    rf"|\b(?:load|force|pull|it|kN|N|lbf?|kips?){_SMALL}\s+{_SHARES}{_SMALL}\s+{_SAME}\s+(?:by|between|among|amongst|over|across|through|to|on){_SMALL}\s+(?:\w+\s+)?{_MANY}\b"  # the load is shared equally by the bolts
                    rf"|\bequal\s+(?:load[\s-]+)?sharing\b{_SMALL}\s+(?:by|between|among|amongst|of|across){_SMALL}\s+(?:\w+\s+)?{_MANY}\b", re.I)
_AGAINST = re.compile(r"\b(?:not|never|no|nor|neither|cannot|without|unless|whether|rather\s+than|instead\s+of|unequal\w*|uneven\w*|differ\w*|stiffness\w*|flexibilit\w+|more|most|less|least|except|only|nearly|wrong\w*)\b|n['’]t\b", re.I)
_ONE_ROW = re.compile(r"\b(?:in|of|within|along|across|for)\s+(?:each|every|a|one|the\s+same|any|either|that|this|the(?:\s+(?:first|last|end|inner|outer|middle|second))?)\s+row\b|\bper\s+row\b", re.I)
_OF_SHARING = re.compile(rf"\b{_MANY}\b[^.;?!]*\bshar\w+|\bshar\w+[^.;?!]*\b{_MANY}\b", re.I)
_ASKED = re.compile(r"^\W*(?:do|does|did|is|are|will|would|can|could|should|how|what|which|if)\b", re.I)
_METAL_PLATES = re.compile(r"\bmetal|\b(?:alumini?um|steel|titanium)\b(?!\s+(?:[\w-]+\s+)?rivet)", re.I)  # a rivet's own metal says nothing of the plates
_SUPPOSED = re.compile(r"\b(?:assum\w+|suppos\w+|taking|given\s+that|knowing)\b", re.I)


def says_alike(text: str) -> bool:
    """Whether the message says that all the bolts, or the rows of them, carry the same load. A sentence that says it of the bolts of one row, that asks it, or that says it is not so
    is none; and one that speaks of the sharing the other way anywhere leaves it unsaid."""
    said = False
    for a, b in _sentences(text):
        one = text[a:b]
        if not _ALIKE.search(one):
            if _OF_SHARING.search(one) and _AGAINST.search(one):
                return False
            continue
        if _AGAINST.search(one):
            return False
        if _ONE_ROW.search(one) or one.rstrip().endswith("?") and _ASKED.search(one) and not _SUPPOSED.search(one):
            continue
        said = True
    return said


def unsaid(kind: str, kept: list[dict[str, Any]], text: str) -> list[str]:
    """Why a choice does not go in: the message does not say it, and it can only make the joint read too strong."""
    given = {str(entry["path"]): entry["value"] for entry in kept}
    if kind == "bolted_joint" and given.get(ALIKE) == "equal" and given.get("rows.count") != 1 and not says_alike(text):
        return ["the message does not say that all the bolts or the rows carry the same load: leave stiffness.method out, and the rows' shares are worked from the stiffness"]
    if kind == "bolted_joint" and _riveted(given, text):
        return ["the message joins the plates by rivets, whose stiffness has constants of its own: state members.all.material metal and stiffness.constants riveted_metal"]
    return []


def _riveted(given: dict[str, Any], text: str) -> bool:
    """Whether the rows' shares would be worked with bolts' constants where the message speaks of rivets alone, in plates it calls metal: that reads too strong."""
    worked = given.get("rows.count") != 1 and "bolt.modulus" in given and given.get("stiffness.constants") != "riveted_metal" and given.get(ALIKE) != "equal"
    metal = "metal" in given.values() or bool(_METAL_PLATES.search(text))
    return worked and metal and "composite" not in given.values() and bool(re.search(r"\brivet", text, re.I)) and not re.search(r"\bbolt|\bcomposite|\bcarbon\b|\blaminate|\bCFRP\b|\bGFRP\b", text, re.I)


def told(kind: str, kept: list[dict[str, Any]]) -> list[str]:
    """What the answer says of the choices that went in, a sentence each; those said beside a load, on a result or among the values are said there."""
    marks, out = {IN_VALUES, IN_LOADS, ON_RESULT, NO_NUMBER}, []
    for entry in kept:
        words = CHOICES.get(kind, {}).get(str(entry["path"]), {}).get(str(entry["value"]))
        if words is not None and words not in marks:
            out.append(words)
    return out


__all__ = ["BOLTED", "BONDED", "CHOICES", "NO_CONCENTRATION", "says_alike", "told", "unsaid"]
