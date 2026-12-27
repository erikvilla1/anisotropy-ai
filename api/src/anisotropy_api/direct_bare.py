"""The averages of a bonded lap whose adhesive and parts have no modulus stated (ADR-0248): the load over the bonded area, and the load over each part's own section.

The solver works the shear along the bond, so it needs every modulus and the adhesive's thickness. Where the message gives none of them, what it does give still has a plain answer:
the average. It is given under a name that says it is the average and that the ends carry more, it answers only a question about an average, and nothing is set against it."""

from __future__ import annotations

import re
from typing import Any

from anisotropy_engine.units import UNIT_SYSTEMS

from .bolted_words import Written
from .direct_rows import WIDTH, Row

ENDS = "the shear stress at its ends is higher and is not worked"
AVERAGE = re.compile(r"\baverage[sd]?\b|\bmean\b|\bnominal\b|\buniform\b", re.I)
AVERAGE_STRENGTH = re.compile(r"\b(?:average|mean)\s+(?:lap[\s-]*)?(?:shear\s+)?(?:strength|allowable)|\b(?:allowable|allowed|permitted|permissible)\s+(?:average|mean)\b|\b(?:strength|allowable)\s+(?:on|for|as|of)\s+(?:the\s+|an?\s+)?(?:average|mean)\b|\blap[\s-]*shear\s+strength\b", re.I)
_TWO = re.compile(r"\bdouble[\s-]*(?:sided\s+)?(?:lap|overlap|strap|cover|butt|shear)|\b(?:two|2|both)\s+(?:adhesive\s+|glue\s+|separate\s+)?(?:bonds?|bond\s*-?\s*lines?|glue\s*-?\s*lines?|adhesive\s+layers?|glue\s+layers?|bonded\s+areas?)\b"
                  r"|\b(?:both|each|either|two)\s+(?:of\s+its\s+)?(?:faces?|sides?)\b|\b(?:two|both|each|either|every)\s+(?:of\s+the\s+)?(?:[\w-]+\s+){0,2}?(?:outer|outside|cover|splice|side|cheek)\s+(?:plates?|parts?|sheets?|straps?|adherends?|members?)\b|\bsandwich\w*\b|\bsymmetric\w*\b", re.I)
_ONE = re.compile(r"\bsingle[\s-]*(?:sided\s+)?(?:lap|overlap|strap|shear|bond)|\b(?:one|a\s+single)\s+(?:bond|bond\s*-?\s*line|glue\s*-?\s*line)\b", re.I)
_NO_LAP = re.compile(r"\b(?:doublers?|patch(?:es)?|scarf\w*|scarved|step(?:s|ped)|taper\w*|bevel\w*|tubes?|tubular|pipes?|shafts?|torque|torsion|sleeves?|collars?|cylind\w+|butt[\s-]+(?:joint|bond)\w*|peel\w*|cleavage)\b", re.I)
_TAKES = re.compile(r"(?:units|middle|applied\.(?:load|force|width)|(?:steps|adhesives)\.count|steps\.(?:1|all)\.(?:length|half_length|load_(?:in|out)_(?:half_)?thickness)"
                    r"|adhesives\.(?:1|all)\.(?:shear_modulus|shear_strength|modulus|poisson|thickness|name)|adherends\.load_(?:in|out)\.(?:modulus|shear_modulus|poisson|name|tension_strength|compression_strength|(?:half_)?thickness))")
_USED = re.compile(r"(?:units|middle|applied\..*|.*\.count|.*length|.*thickness)")
_PARTS = r"(?:plates?|parts?|sheets?|straps?|adherends?|members?)"
_MIDDLE = re.compile(rf"\bthe\s+(?:middle|inner|cent(?:re|er)|central|main)\s+{_PARTS}(?:\s*,[^,;:.?!]*(?:\.\d[^,;:.?!]*)*,|\s*\([^()]*\))?\s+(?:carries|passes|takes|transmits|transfers)\s+(?:a\s+(?:load|pull|force)\s+of\s+)?$", re.I)
_SPLIT = re.compile(rf"^(?:\s+(?:of|for\s+each\s+\w+\s+of|per\s+\w+\s+of)\s+(?:its\s+)?width)?(?:\s+(?:into|to)\s+(?:the\s+|its\s+)?(?:two|both)\s+(?:the\s+)?(?:outer|outside|cover|splice|side)\s+{_PARTS})?(?![^.;?!]*\b(?:into|to|on|in|through|at)\s+(?:each|every|either|one)\b)(?=[\s,.;?!]|$)(?!\s+(?:per|each|every|apiece|into|to)\b)", re.I)
_PLATES = {"load_in": "the part the load comes in through", "load_out": "the part the load leaves through"}


def bonds_said(text: str) -> int | None:
    """How many bonds pass the load by the message's own words, 1 or 2; 0 where they say both, or a joint that is no plain lap; None where they do not say."""
    one, two = bool(_ONE.search(text)), bool(_TWO.search(text))
    return 0 if _NO_LAP.search(text) or one and two else 2 if two else 1 if one else None


def bare_entries(entries: list[dict[str, Any]], text: str) -> bool:
    """Whether what is stated is a plain lap of one step under one steady pull, with as many bonds as the message says."""
    given = {entry["path"]: entry["value"] for entry in entries}
    if any(not _TAKES.fullmatch(path) for path in given) or any(given.get(one, 1) != 1 for one in ("steps.count", "adhesives.count")):
        return False
    said = bonds_said(text)
    return said != 0 and (2 if "middle" in given else 1) == (said or 1)


def middle_passes(place: Written, text: str) -> bool:
    """Whether a load is what the middle part of a double lap passes, and so the whole joint's: "the middle plate, 4 mm thick, passes 200 N/mm of width into two outer plates"."""
    return bool(_MIDDLE.search(text[:place.start]) and _SPLIT.match(text[place.stop:]))


def used_of(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The entries an average is made from: no modulus and no strength."""
    return [entry for entry in entries if _USED.fullmatch(entry["path"]) and not entry["path"].startswith("adhesives.")]


def averages(table: dict[str, Any], sid: str, inches: bool = False) -> list[Row]:
    """The averages of a joint as far as it is stated, from its table: none without a load for each unit of width and one overlap with a length.
    `inches`: the message is in inches and pounds, and names no system."""
    load, steps, middle = (table.get("applied") or {}).get("load"), table.get("steps") or [], table.get("middle")
    length = steps[0].get("length") if len(steps) == 1 else None
    if not isinstance(load, (int, float)) or not load or not isinstance(length, (int, float)) or length <= 0:
        return []
    system = UNIT_SYSTEMS[table["units"]]
    per_width, long, own = abs(load) * system["N"][0], system["length"][0], UNIT_SYSTEMS["US"] if inches else system
    size, unit = own["stress"]
    rows = [Row(f"{sid}.load", "Load for each unit of the whole joint's width, as stated", per_width / own["N"][0], own["N"][1], "load per width", WIDTH),
            Row(f"{sid}.average_shear", f"Average shear stress in the adhesive over the whole bond{', in each of the two bonds' if middle else ''}; {ENDS}", per_width / (2 if middle else 1) / (length * long) / size, unit, "stress")]
    for side, name in _PLATES.items():
        thick = steps[0].get(f"{side}_thickness")
        if isinstance(thick, (int, float)) and thick > 0:
            outer = bool(middle) and side != middle
            name = "each of the outer parts" if outer else f"the middle part, {name}," if middle else name
            rows.append(Row(f"{sid}.stress_{side}", f"Average stress in {name}{'' if name.endswith(',') else ','} under the load stated, along it and with no bending counted", per_width / (2 if outer else 1) / (thick * long) / size, unit, "stress"))
    return rows


__all__ = ["AVERAGE", "AVERAGE_STRENGTH", "ENDS", "averages", "bare_entries", "bonds_said", "middle_passes", "used_of"]
