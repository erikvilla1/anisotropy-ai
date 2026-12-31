"""Doubts of a damaged part's form (ADR-0237 amendment 10): where the words copied for a value plainly say another thing than its working.

No value is read here. Each doubt is a reason given to the model once, or a question where the words leave out what the form filled in, so a
slip of the model's (a radius taken as the width, a move the wrong way, the plies left sound taken as the ones cut) is not planned in silence."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from . import part_damage_plan as dp
from . import size_changes
from .proposals import _plain

_COUNT_WORDS = "|".join(sorted(map(re.escape, size_changes._WORDS), key=len, reverse=True))
_NUMBERED = re.compile(rf"\d|\b(?:{_COUNT_WORDS}|an?|half|halfway|third|quarter|twice|doubl\w*|tripl\w*|through|mid\w*|centre|center|all|every|second|fourth|fifth|sixth|first|last|next|same|equal\w*|as\s+(?:wide|big|large|deep)|patch|holes?)\b")
_ROUND = re.compile(r"\bradi(?:us|i)\b|\b(?:all\s+(?:a)?round|all\s+the\s+way\s+(?:a)?round|(?:on|at|to)\s+(?:each|either|every|both)\s+(?:sides?|ends?)|(?:each|per|either)\s+(?:side|way)|(?:in|out)\s+(?:every|each|all)\s+directions?|every\s+direction)\b")
_BOTTOM = re.compile(r"\b(?:side\s+b|(?:bottom|lower|back|under)\s*-?\s*(?:face|side|surface|skin)|underside|from\s+(?:below|underneath|the\s+bottom)|on\s+the\s+(?:bottom|back)(?!\s*\w*\s*(?:edge|half|end|corner)))\b")
_TOP = re.compile(r"\b(?:side\s+a|(?:top|upper|front)\s*-?\s*(?:face|side|surface|skin)|from\s+(?:above|the\s+top)|on\s+(?:the\s+)?top)\b")
_BOTH = re.compile(r"\b(?:both|each|either|every|other|opposite|undamaged|clean|mirror\w*|symmetr\w*|match\w*|not|isn't|wasn't)\b")
_MIDDLE = re.compile(r"\b(?:mid-?\s?planes?|middle|mid)\b")
_FROM_LINE = re.compile(r"\b(?:off|from|away\s+from|out\s+from)\s+(?:the\s+|its\s+)?(?:\w+\s+)?(?:cent(?:re|er)\s*-?\s*line|middle\s+line)\b")
_A_WAY = re.compile(r"\b(?:towards?|closer|nearer|above|below|up|down|left|right|higher|lower|upper|top|bottom|side|edge)\b|[xyz]\s*=|[+-]\s*[xyz]\b")
_THE_HOLE = re.compile(r"\b(?:from|to|of|off)\s+(?:the\s+)?(?:cent(?:re|er)|middle|edge|rim)?\s*(?:of\s+)?the\s+(?:drawn\s+)?hole\b(?!\s+(?:at|on|near|nearest|closest|by|with)\b)")
_HOLE_TOLD = re.compile(r"\b(?:small\w*|big\w*|large\w*|left|right|first|second|near\w*|other|clos\w*|\d+(?:\.\d+)?\s*(?:mm|in|inch|cm|\"))\s*-?\s*holes?\b")
_CLOSER = re.compile(r"\b(?:closer|nearer|towards?)\b")
_CLAMPED, _LOADED = r"(?:clamped|clamps?|fixed|held|built[\s-]?in|gripped|support(?:ed|s)?)", r"(?:load(?:ed|s)?|pull(?:ed|ing|s)?|push(?:ed|ing)?)"
_FROM_WHAT = re.compile(r"\b(?:from|off|to|towards?|than)\b(?P<what>.*)$")
_LEFT_OF = r"(?:left|sound|good|intact|undamaged|untouched|remain\w*|ok(?:ay)?|fine|healthy)"


def _target(words: str, known: dict[str, Any]) -> tuple[str, float, bool] | None:
    """The one end, edge or drawn hole the words measure from or move to: the axis it is told along, where it stands, and whether it is a line
    (an end or an edge). None where they name none, or more than one."""
    said = _FROM_WHAT.search(words)
    if said is None:
        return None
    phrase = said["what"]
    found: list[tuple[str, float, bool]] = []
    ends = known.get("ends_and_edges", {})
    for pattern, marks in ((_CLAMPED, ("clamp", "held", "fixed", "pin", "roller")), (_LOADED, ("pulled", "pushed", "loaded"))):
        if re.search(rf"\b{pattern}\b", phrase) and re.search(r"\b(?:end|edge|side|clamps?|grips?)\b", phrase):
            on = [e for e in ends.values() if any(m in str(e.get("setup") or "").lower() for m in marks)]
            if len(on) == 1:
                axis = next(a for a in "xyz" if a in on[0])
                found.append((axis, float(on[0][axis]), True))
    sizes = {float(m) for m in re.findall(r"(\d+(?:\.\d+)?)\s*-?\s*mm\s*-?\s*hole", phrase)}
    holes = list(known.get("drawn_holes", {}).values())
    for hole in holes:
        if float(hole["across_mm"]) in sizes and len([h for h in holes if h["across_mm"] == hole["across_mm"]]) == 1:
            found += [("x", float(hole["x"]), False)]
    return found[0] if len(found) == 1 else None


def of(items: dict[str, Any], read: Any, message: Any, sentence: str, known: dict[str, Any], was: tuple[float, list[float], str, Any], plies_changed: bool) -> tuple[str | None, str | None]:
    """A reason to give the model, or a question for the engineer; both None where nothing is in doubt. `was`: the width, the middle, the side and the depth held."""
    whole = _plain(sentence)
    old_across, old_at, old_side, old_depth = was
    width, depth, side = items.get("damage_width"), items.get("damage_depth"), items.get("damage_side")
    words = {what: _plain(item.words) for what, item in items.items()}

    if width is not None and width.worked is not None and abs(float(read.diameter) - old_across) > 0.01:  # one kept is not doubted
        text = words["damage_width"]
        if not _NUMBERED.search(text) and not _NUMBERED.search(re.sub(r"\ban?\b", " ", whole)):
            return None, "How wide is the damage now, with its unit?"
        if _ROUND.search(text) and not dp.AREA.search(text):
            plain = [n for n in width.worked.literals if not n.unit]
            lengths = [n.mm for n in width.worked.literals if n.unit]
            if not any(n.number in (Decimal(2), Decimal("0.5")) for n in plain) and len(set(lengths)) == len(lengths):
                return "the words for how wide the damage is give a radius, or what is added on every side: the width takes it twice", None
        ends = re.findall(r"\bx\s*=\s*(\d+(?:\.\d+)?)", text)
        if len(set(ends)) == 2 and re.search(r"\b(?:start\w*|begin\w*|runs?|from|between|ends?|to)\b", text):
            middle = (float(ends[0]) + float(ends[1])) / 2
            if abs(middle - read.at[0]) > 0.02:
                return "the words give the damage by its two ends along x, so its middle is half way between them: give damage_x too", None
    if width is None and "damage_x" in items and re.search(r"\b(?:start\w*|begin\w*|runs?)\b", words["damage_x"]) and len(set(re.findall(r"\bx\s*=\s*(\d+(?:\.\d+)?)", words["damage_x"]))) == 2:
        return "the words give the damage by its two ends along x, so its width is the distance between them: give damage_width too", None

    if depth is not None and depth.worked is not None and read.depth != old_depth:
        text = words["damage_depth"]
        if not _NUMBERED.search(re.sub(r"\ban?\b(?!\s+(?:ply|layer))", " ", text)) and not re.search(r"\bpl(?:y|ies)\b", text):
            return None, "How deep does the damage go now: how many plies, a depth with its unit, or right through?"
        only = depth.worked.literals
        if len(only) == 1 and not depth.worked.length:
            n = only[0].number
            if n in message.bare and not re.search(r"\b(?:pl(?:y|ies)|layers?|laminae?|lamina)\b", whole) and re.search(rf"(?<![\d.]){n}(?![\d.])", text):
                return None, f"Is the {n} for how deep the damage goes a number of plies, or a length in mm?"
            sound = (rf"\b{n}\s+(?:of\s+(?:the\s+|its\s+|our\s+)?\d+\s+)?(?:\w+\s+){{0,2}}?(?:pl(?:y|ies)|layers?)\s+(?:\w+\s+){{0,3}}?{_LEFT_OF}\b", rf"\b{n}\s+{_LEFT_OF}\s+(?:pl(?:y|ies)|layers?)\b",
                     rf"\b{_LEFT_OF}\s+(?:\w+\s+){{0,3}}?ply\s+(?:no\.?\s*|number\s+)?{n}\b")
            if any(re.search(p, text) for p in sound) and not re.search(r"\b(?:cut|gone|broken|cracked|removed|lost|damaged)\b", text):
                return f"the words say {n} is the plies left sound, or the first of them, and the form takes it as how many are cut", None

    now = read.side or old_side
    if not plies_changed and read.depth != "through":
        text = words["damage_side"] if side is not None else whole
        low, high = _BOTTOM.search(text) is not None, _TOP.search(text) is not None
        if low != high and not _BOTH.search(text) and (now == "side_a") == (known.get("sides", {}).get("side_a", "the top") == "the top" if low else known.get("sides", {}).get("side_a") == "the bottom"):
            return f"the message says {(_BOTTOM if low else _TOP).search(text).group(0)}, and the form has the damage on side {now[-1].upper()}", None

    for k, what in enumerate(("damage_x", "damage_y", "damage_z")):
        item = items.get(what)
        if item is None or item.worked is None:
            continue
        text, value = words[what], read.at[k]
        if _FROM_LINE.search(text) and abs(value - old_at[k]) > 0.02 and not _A_WAY.search(_FROM_LINE.sub(" ", whole)):
            return None, "Which way is the damage off that line: toward which end or edge?"
        if len(known.get("drawn_holes", {})) > 1 and _THE_HOLE.search(text) and not _HOLE_TOLD.search(whole):
            holes = [f"the {h['across_mm']:g} mm hole at x = {h['x']:g} mm" for h in known["drawn_holes"].values()]
            return None, f"Which hole is the damage measured from: {' or '.join(holes)}?"
        aim = _target(text, known)
        if aim is None or aim[0] != "xyz"[k]:
            continue
        lengths = [m for m in message.measured if m.unit != "%" and re.search(rf"(?<![\d.]){m.number}(?![\d.])\s*-?\s*(?:mm|cm|m|in|inch\w*|\")", text) and not re.search(rf"(?<![\d.]){m.number}\s*-?\s*mm\s*-?\s*hole", text)]
        if _CLOSER.search(text):
            if abs(value - aim[1]) >= abs(old_at[k] - aim[1]):
                return f"the words move the damage nearer to what stands at {aim[0]} = {aim[1]:g} mm, and the form moves it away", None
            if len(lengths) == 1 and not re.search(r"\bfrom\b", text) and abs(abs(value - old_at[k]) - float(lengths[0].mm)) > 0.02:
                return f"the words move the damage by {lengths[0].number} {lengths[0].unit} from where it was, at {aim[0]} = {old_at[k]:g} mm, and the form moves it by another length", None
        elif len(lengths) == 1 and not re.search(r"\b(?:edge|rim|nearest|closest|further|farther)\b", text) and abs(abs(value - aim[1]) - float(lengths[0].mm)) > 0.02:
            return f"the words put the damage's middle {lengths[0].number} {lengths[0].unit} from what stands at {aim[0]} = {aim[1]:g} mm, and the form does not", None
    return None, None


def of_plies(words: str, count: int, gone: list[int], turned: list[int], put: list[int], known: dict[str, Any]) -> str | None:
    """A reason to give the model where the words name one face, or the middle, and the list changes plies elsewhere. `put`: for each ply put in, how many
    of the wall's own plies stand before it, from side A."""
    text = _plain(words)
    at = [n - 0.5 for n in (*gone, *turned)] + [float(n) for n in put]  # where each stands through the wall, in plies from side A
    if not at or _BOTH.search(text):
        return None
    top_is_a = known.get("sides", {}).get("side_a", "the top") == "the top"
    low = re.search(rf"{_BOTTOM.pattern}", text) is not None
    high = re.search(rf"{_TOP.pattern}", text) is not None
    if low != high and not _MIDDLE.search(text):
        on_a = high if re.search(r"\bside\s+[ab]\b", text) or top_is_a else low
        if any((p > count / 2) if on_a else (p < count / 2) for p in at):
            return f"the words change plies on side {'A' if on_a else 'B'} alone, and the list changes plies nearer the other face"
    if _MIDDLE.search(text) and not low and not high and not re.search(r"\b(?:outer\w*|from|above|below|half)\b", text) and min(abs(p - count / 2) for p in at) > 1:
        return "the words change plies at the middle of the wall, and the list changes none there"
    return None
