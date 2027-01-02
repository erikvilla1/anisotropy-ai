"""Doubts of a damaged part's form (ADR-0237 amendments 10 and 11): where the words copied for a value seem to say another thing than its working.

No value is read here. A doubt of the wording is a warning on the plan, never a refusal: code reads English badly, and most of what it doubted in the
real model's answers was right. What the words leave out and the form filled in is a question."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from . import part_damage_plan as dp
from . import part_planner as pp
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


def of(items: dict[str, Any], read: Any, message: Any, sentence: str, known: dict[str, Any], was: tuple[float, list[float], str, Any], plies_changed: bool,
       warnings: dict[str, str]) -> str | None:
    """A question for the engineer, None where nothing is left out. What is in doubt is added to `warnings`, one for each value. `was`: the width, the middle, the
    side and the depth held."""
    whole = _plain(sentence)
    old_across, old_at, old_side, old_depth = was
    width, depth, side = items.get("damage_width"), items.get("damage_depth"), items.get("damage_side")
    words = {what: _plain(item.words) for what, item in items.items()}

    if width is not None and width.worked is not None and abs(float(read.diameter) - old_across) > 0.01:  # one kept is not doubted
        text = words["damage_width"]
        if not _NUMBERED.search(text) and not _NUMBERED.search(re.sub(r"\ban?\b", " ", whole)):
            return "How wide is the damage now, with its unit?"
        if _ROUND.search(text) and not dp.AREA.search(text):
            plain = [n for n in width.worked.literals if not n.unit]
            lengths = [n.mm for n in width.worked.literals if n.unit]
            if not any(n.number in (Decimal(2), Decimal("0.5")) for n in plain) and len(set(lengths)) == len(lengths):
                warnings.setdefault("damage_width", f"Your message may give a radius, or an amount on every side. This plan makes the damage {pp._mm(float(read.diameter))} mm across.")
        ends = re.findall(r"\bx\s*=\s*(\d+(?:\.\d+)?)", text)
        if len(set(ends)) == 2 and re.search(r"\b(?:start\w*|begin\w*|runs?|from|between|ends?|to)\b", text):
            middle = (float(ends[0]) + float(ends[1])) / 2
            if abs(middle - read.at[0]) > 0.02:
                warnings.setdefault("damage_x", f"Your message gives the damage from x = {ends[0]} to {ends[1]} mm, whose middle is x = {pp._mm(middle)} mm. This plan has its middle at x = {pp._mm(read.at[0])} mm.")
    if width is None and "damage_x" in items and re.search(r"\b(?:start\w*|begin\w*|runs?)\b", words["damage_x"]):
        ends = re.findall(r"\bx\s*=\s*(\d+(?:\.\d+)?)", words["damage_x"])
        if len(set(ends)) == 2:
            warnings.setdefault("damage_width", f"Your message gives the damage from x = {ends[0]} to {ends[1]} mm, which is {pp._mm(abs(float(ends[1]) - float(ends[0])))} mm across. This plan keeps it {pp._mm(float(read.diameter))} mm across.")

    if depth is not None and depth.worked is not None and read.depth != old_depth:
        text = words["damage_depth"]
        if not _NUMBERED.search(re.sub(r"\ban?\b(?!\s+(?:ply|layer))", " ", text)) and not re.search(r"\bpl(?:y|ies)\b", text):
            return "How deep does the damage go now: how many plies, a depth with its unit, or right through?"
        only = depth.worked.literals
        if len(only) == 1 and not depth.worked.length:
            n = only[0].number
            if n in message.bare and not re.search(r"\b(?:pl(?:y|ies)|layers?|laminae?|lamina)\b", whole) and re.search(rf"(?<![\d.]){n}(?![\d.])", text):
                return f"Is the {n} for how deep the damage goes a number of plies, or a length in mm?"
            sound = (rf"\b{n}\s+(?:of\s+(?:the\s+|its\s+|our\s+)?\d+\s+)?(?:\w+\s+){{0,2}}?(?:pl(?:y|ies)|layers?)\s+(?:\w+\s+){{0,3}}?{_LEFT_OF}\b", rf"\b{n}\s+{_LEFT_OF}\s+(?:pl(?:y|ies)|layers?)\b",
                     rf"\b{_LEFT_OF}\s+(?:\w+\s+){{0,3}}?ply\s+(?:no\.?\s*|number\s+)?{n}\b")
            if any(re.search(p, text) for p in sound) and not re.search(r"\b(?:cut|gone|broken|cracked|removed|lost|damaged)\b", text):
                warnings.setdefault("damage_depth", f"Your message may count {n} as the plies left sound, or the first of them. This plan takes {n} as how many are cut.")

    now = read.side or old_side
    if not plies_changed and read.depth != "through":
        text = words["damage_side"] if side is not None else whole
        low, high = _BOTTOM.search(text) is not None, _TOP.search(text) is not None
        if low != high and not _BOTH.search(text) and (now == "side_a") == (known.get("sides", {}).get("side_a", "the top") == "the top" if low else known.get("sides", {}).get("side_a") == "the bottom"):
            named = (_BOTTOM if low else _TOP).search(text).group(0)
            warnings.setdefault("damage_side", f"Your message says \"{named}\". This plan has the damage on side {now[-1].upper()}, {known.get('sides', {}).get(now, 'the other face')}.")

    for k, what in enumerate(("damage_x", "damage_y", "damage_z")):
        item = items.get(what)
        if item is None or item.worked is None:
            continue
        text, value = words[what], read.at[k]
        if _FROM_LINE.search(text) and abs(value - old_at[k]) > 0.02 and not _A_WAY.search(_FROM_LINE.sub(" ", whole)):
            return "Which way is the damage off that line: toward which end or edge?"
        if len(known.get("drawn_holes", {})) > 1 and _THE_HOLE.search(text) and not _HOLE_TOLD.search(whole):
            holes = [f"the {h['across_mm']:g} mm hole at x = {h['x']:g} mm" for h in known["drawn_holes"].values()]
            return f"Which hole is the damage measured from: {' or '.join(holes)}?"
        aim = _target(text, known)
        if aim is None or aim[0] != "xyz"[k]:
            continue
        lengths = [m for m in message.measured if m.unit != "%" and re.search(rf"(?<![\d.]){m.number}(?![\d.])\s*-?\s*(?:mm|cm|m|in|inch\w*|\")", text) and not re.search(rf"(?<![\d.]){m.number}\s*-?\s*mm\s*-?\s*hole", text)]
        if _CLOSER.search(text):
            if abs(value - aim[1]) >= abs(old_at[k] - aim[1]):
                warnings.setdefault(what, f"Your message may move the damage nearer to what stands at {aim[0]} = {aim[1]:g} mm. This plan moves it from {aim[0]} = {old_at[k]:g} to {value:g} mm.")
            elif len(lengths) == 1 and not re.search(r"\bfrom\b", text) and abs(abs(value - old_at[k]) - float(lengths[0].mm)) > 0.02:
                warnings.setdefault(what, f"Your message may move the damage by {lengths[0].number} {lengths[0].unit}. This plan moves it from {aim[0]} = {old_at[k]:g} to {value:g} mm.")
        elif len(lengths) == 1 and not re.search(r"\b(?:edge|rim|nearest|closest|further|farther)\b", text) and abs(abs(value - aim[1]) - float(lengths[0].mm)) > 0.02:
            warnings.setdefault(what, f"Your message may put the damage's middle {lengths[0].number} {lengths[0].unit} from what stands at {aim[0]} = {aim[1]:g} mm. This plan has it at {aim[0]} = {value:g} mm.")
    return None


def of_plies(words: str, count: int, gone: list[int], turned: list[int], put: list[int], known: dict[str, Any]) -> str | None:
    """A warning where the words name one face, or the middle, and the list changes plies elsewhere. `put`: for each ply put in, how many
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
            return f"Your message may change plies on side {'A' if on_a else 'B'} alone. This plan changes plies nearer the other face."
    if _MIDDLE.search(text) and not low and not high and not re.search(r"\b(?:outer\w*|from|above|below|half)\b", text) and min(abs(p - count / 2) for p in at) > 1:
        return "Your message may change the plies at the middle of the wall. This plan changes none there."
    return None
