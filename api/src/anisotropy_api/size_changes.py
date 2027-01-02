"""Sizes an engineer tells against the ones a damaged part has now (ADR-0237 amendment 9): "10 mm wider", "half again as wide", "20 % smaller", "2 more
steps". Each is read as a change, what it changes and how much, and never as the size itself; `part_damage_plan` works the new size out from the
one held, or asks. Also `in_digits`, which writes a counted length or a count of plies ("an inch", "fifteen plies") in digits, so that every reader after it sees one form."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

_ONES = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
         "eighteen", "nineteen")
_WORDS = {word: n for n, word in enumerate(_ONES, start=1)} | {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_WORDS |= {f"{tens}{sep}{one}": _WORDS[tens] + _WORDS[one] for tens in ("twenty", "thirty", "forty", "fifty") for one in _ONES[:9] for sep in ("-", " ")}
_WORD = "(?:" + "|".join(sorted(_WORDS, key=len, reverse=True)) + ")"
_PARTS = {"half": Decimal("0.5"), "quarter": Decimal("0.25"), "eighth": Decimal("0.125"), "sixteenth": Decimal("0.0625"), "third": Decimal(1) / 3, "tenth": Decimal("0.1"), "fifth": Decimal("0.2")}
_PART = r"(?:half|quarters?|eighths?|sixteenths?|tenths?)"
_UNIT = r"(?:mm|cm|inch(?:es)?|millimet(?:re|er)s?|centimet(?:re|er)s?|met(?:re|er)s?)"
_PLY = r"(?:plies|ply|layers?|steps?)"
_WHOLE_AND = re.compile(rf"\b(?P<n>{_WORD}|\d+)\s+and\s+(?:(?P<some>an?|{_WORD})\s+)?(?P<part>{_PART})[\s-]+(?P<unit>{_UNIT})\b")
_AND_AFTER = re.compile(rf"\b(?P<n>an?|{_WORD})\s+(?P<unit>{_UNIT})\s+and\s+(?:(?P<some>an?|{_WORD})\s+)?(?P<part>{_PART})\b")
_PART_OF = re.compile(rf"\b(?:(?P<some>an?|{_WORD})[\s-]+)?(?P<part>{_PART})[\s-]+(?:(?:of\s+)?an?\s+)?(?P<unit>{_UNIT})\b")
_COUNTED = re.compile(rf"\b(?P<n>{_WORD})(?=[\s-]+(?:(?:more|extra|further|additional|fewer|less)\s+)?{_UNIT}\b)")
_AN = re.compile(r"\ban?(?=\s+(?:(?:extra|further|additional)\s+)?(?:inch|millimet(?:re|er)|centimet(?:re|er)|mm|cm)\b)")
_PLIES = re.compile(rf"\b(?P<n>{_WORD})(?=[\s-]+(?:(?:more|extra|further|additional|fewer|less|outer(?:most)?|inner(?:most)?|top|bottom|upper|lower|first|last)\s+)*{_PLY}\b)")
_PLIES_OF = re.compile(rf"\b(?P<n>{_WORD})(?=\s+of\s+(?:the|its)\s+(?:\w+\s+)?{_PLY}\b)")
_PERCENT = re.compile(rf"\b(?:(?P<n>{_WORD})|(?P<d>\d+(?:\.\d+)?))\s*(?:per\s?cent|pct)\b")


def _shown(value: Decimal) -> str:
    return f"{value.normalize():f}"


def _part(match: re.Match[str]) -> Decimal:
    some = match["some"]
    return (1 if some in (None, "a", "an") else _WORDS[some]) * _PARTS[match["part"].rstrip("s")]


def _whole(word: str) -> Decimal:
    return Decimal(1) if word in ("a", "an") else Decimal(word) if word.isdigit() else Decimal(_WORDS[word])


def in_digits(text: str) -> str:
    """Plain text with each length and each count of plies or steps told in words written in digits: "two and a half inches" as "2.5 inches"."""
    text = _WHOLE_AND.sub(lambda m: f"{_shown(_whole(m['n']) + _part(m))} {m['unit']}", text)
    text = _AND_AFTER.sub(lambda m: f"{_shown(_whole(m['n']) + _part(m))} {m['unit']}", text)
    text = _PART_OF.sub(lambda m: f"{_shown(_part(m))} {m['unit']}", text)
    text = _AN.sub("1", _COUNTED.sub(lambda m: str(_WORDS[m["n"]]), text))
    text = _PERCENT.sub(lambda m: f"{m['d'] or _WORDS[m['n']]} %", text)
    return _PLIES_OF.sub(lambda m: str(_WORDS[m["n"]]), _PLIES.sub(lambda m: str(_WORDS[m["n"]]), text))


@dataclass
class Change:
    """One change of a size: `what` it is of ("across", "deep", "long", "steps", "plies a step", or "size" where that is
    not said), the factor on it or how much is added (in `unit`, or counted)."""

    span: tuple[int, int]
    what: str
    times: Decimal | None = None
    by: Decimal | None = None
    unit: str | None = None


_N = r"(?<![\w.])(?P<n>\d+(?:\.\d+)?|\.\d+)"
_U = r"\s*-?(?P<u>mm|cm|m|inch(?:es)?|in|millimet(?:re|er)s?)\.?(?![a-z])"
_UP = r"(?P<up>wider|larger|bigger|broader|greater|deeper|longer|more|extra|further|farther)"
_DOWN = r"(?P<down>narrower|smaller|tighter|shallower|shorter|less|fewer)"
_GROW = r"(?P<up>grow\w*|grew|widen\w*|spread\w*|increas\w*|enlarg\w*|expand\w*|extend\w*|open(?:s|ed|ing)?|deepen\w*|lengthen\w*|wider|larger|bigger|broader|deeper|longer|gone\s+up|went\s+up|up)"
_SHRINK = r"(?P<down>shr[aiu]nk\w*|reduc\w*|decreas\w*|narrow\w*|clos(?:e|ed|es|ing)|shorten\w*|smaller|shallower|shorter|cut|trim\w*|gone\s+down|went\s+down|down)"
_ACROSS = r"(?:\s+(?P<attr>across|wide|(?:in|on|to|off|from)\s+(?:its\s+|the\s+)?(?:width|diameter|size|length|depth)|deep|long))?"
_ROUND = r"(?P<round>\s+(?:(?:on|to|at)\s+)?(?:(?:each|either|every|both)\s+(?:sides?|way|directions?)|all\s+(?:a)?round|in\s+(?:every|each|all|both)\s+directions?))?"
_THAN = r"(?!\s+than\s+(?:the|its|a|your)\s+(?:\w+\s+)?(?:damage|hole|patch|repair|cut)\b)(?!\s+from\b)"
_WORD_OF = r"(?:wide|large|big|broad|deep|long|width|diameter|size|depth|length|across|many\s+steps)"
_OLD = r"(?:(?:what|as|than)\s+(?:it|they)\s+(?:was|were|is|are|had)(?:\s+(?:before|now))?|(?:its|the)\s+(?:(?:old|current|present|previous|original|former)\s+)?(?:width|diameter|size|depth|length)|that)"
_FACTOR = r"(?:(?P<word>twice|double|triple|half|a\s+third|a\s+quarter|two\s+thirds|three\s+quarters)|(?P<f>\d+(?:\.\d+)?)\s*(?:times|x)|(?P<fw>two|three|four)\s+times|(?P<pc>\d+(?:\.\d+)?)\s*%)"
_FILL = r"(?:(?!\bto\b|\bby\b)[a-z][\w']*\s+){0,6}?"
_SHARE = r"(?:(?P<pc>\d+(?:\.\d+)?)\s*%|(?P<word>a\s+(?:third|quarter|half|fifth|tenth)|half))"

BY = (re.compile(rf"{_N}{_U}\s+(?:{_UP}|{_DOWN}){_ACROSS}{_ROUND}{_THAN}(?!\w)"),
      re.compile(rf"\b(?:another|an\s+extra|an\s+additional|a\s+further|(?P<up>extra|additional|further))\s+{_N}{_U}{_ACROSS}{_ROUND}{_THAN}(?!\w)"),
      re.compile(rf"\b(?:{_GROW}|{_SHRINK})\s+{_FILL}by\s+(?:about\s+|another\s+|a\s+further\s+)?{_N}{_U}{_ACROSS}{_ROUND}{_THAN}(?!\w)"),
      re.compile(rf"\b(?!extends?\b|spreads\b)(?:{_GROW}|{_SHRINK})\s+(?:(?:out|a\s+further|another|about)\s+)*{_N}{_U}{_ACROSS}(?P<round>\s+(?:(?:on|to|at)\s+)?(?:(?:each|either|every|both)\s+(?:sides?|way|directions?)|all\s+(?:a)?round|in\s+(?:every|each|all|both)\s+directions?)){_THAN}(?!\w)(?!\s+(?:of|from)\b)"),
      re.compile(rf"\b(?P<up>add(?:ed|s|ing)?|put)\s+(?:another\s+|about\s+)?{_N}{_U}\s+(?P<attr>(?:to|on)\s+(?:(?:its|the)\s+)?(?:(?:damage|hole|patch|repair)(?:'s)?\s*)?(?:width|diameter|size|depth|length)?){_ROUND}(?!\w)"),
      re.compile(rf"\b(?P<down>take|took|taken|trim(?:med)?|shave[ds]?|cut)\s+{_N}{_U}\s+(?P<attr>(?:off|from)\s+(?:(?:its|the)\s+)?(?:(?:damage|hole|patch|repair)(?:'s)?\s*)?(?:width|diameter|size|depth|length)?){_ROUND}(?!\w)"))
TIMES = (re.compile(rf"\b(?P<again>half)\s+again\s+as\s+(?P<attr>{_WORD_OF})\b|\b(?P<again2>half)\s+as\s+(?P<attr2>{_WORD_OF})\s+again\b"),
         re.compile(rf"(?<![\w.]){_FACTOR}\s+(?:as\s+(?P<attr>{_WORD_OF})|(?:of\s+)?{_OLD})(?!\s*\w*\s*through)(?!\s+again)(?:\s+as\s+(?:it\s+(?:was|is)|before|now))?(?!\w)"),
         re.compile(rf"(?<![\w.]){_SHARE}\s+(?:{_UP}|{_DOWN}){_ACROSS}{_THAN}(?!\w)"),
         re.compile(rf"\b(?:{_GROW}|{_SHRINK})\s+{_FILL}by\s+(?:about\s+)?{_SHARE}(?!\w)"),
         re.compile(r"\b(?P<word>doubl(?:ed|ing|es)|tripl(?:ed|ing|es)|halv(?:ed?|ing|es)|(?<!the )double|(?<!the )triple)\b(?![\s-]+(?:sided|as|what|that|(?:its|the)\s+(?:old|size|width|depth|length|diameter)\s+(?:it|of)))"
                    r"(?:\s+(?:in\s+|the\s+|its\s+)*(?:(?:damage|hole|patch|repair)(?:'s)?\s+)?(?P<attr>width|diameter|size|depth|length))?"))
COUNTS = (re.compile(r"(?<![\w.])(?:(?P<n>\d+)|(?P<one>one|another|an\s+extra))\s+(?:(?P<up>more|extra|further|additional)\s+|(?P<down>fewer|less)\s+)?(?P<what>steps?|(?:plies|ply|layers?)\s+(?:a|per|(?:to|on|in)\s+(?:a|each|every)|each)\s+step)\b(?:\s+(?P<after>more|less|fewer|extra))?(?!\s+(?:long|patch))"),
          re.compile(r"\b(?P<adds>add|remove|drop|take\s+(?:off|out|away))\s+(?:(?P<n>\d+)|(?P<one>a|one|another))\s+(?:(?:more|extra|further)\s+)?(?P<what>steps?|(?:plies|ply)\s+(?:a|per|(?:to|on)\s+(?:a|each|every))\s+step)\b"))
_FACTORS = {"twice": Decimal(2), "double": Decimal(2), "triple": Decimal(3), "half": Decimal("0.5"), "a third": Decimal(1) / 3, "a quarter": Decimal("0.25"), "a half": Decimal("0.5"),
            "a fifth": Decimal("0.2"), "a tenth": Decimal("0.1"), "two thirds": Decimal(2) / 3, "three quarters": Decimal("0.75"), "two": Decimal(2), "three": Decimal(3), "four": Decimal(4)}


def _what(words: str) -> str:
    """What a change is of, by its own words: how deep, how long, or how wide."""
    if re.search(r"\b(?:deep\w*|depth|shallow\w*)\b", words):
        return "deep"
    if re.search(r"\b(?:steps?)\b", words) and "many" in words:
        return "steps"
    return "long" if re.search(r"\b(?:long\w*|length\w*|short\w*)\b", words) else "across"


def _factor(m: re.Match[str]) -> Decimal | None:
    found = m.groupdict()
    if found.get("again") or found.get("again2"):
        return Decimal("1.5")
    if found.get("pc"):
        return Decimal(found["pc"]) / 100
    if found.get("f"):
        return Decimal(found["f"])
    word = re.sub(r"\s+", " ", found.get("word") or found.get("fw") or "")
    return Decimal(2) if word.startswith("doubl") else Decimal(3) if word.startswith("tripl") else Decimal("0.5") if word.startswith("halv") else _FACTORS.get(word)


def changes(text: str) -> list[Change]:
    """Every change of a size the text (`in_digits` of plain text) writes, in order; of two that share words, the longer one."""
    found: list[Change] = []
    for pattern in BY:
        for m in pattern.finditer(text):
            words = m.groupdict()
            told = re.search(r"wider|broader|narrower|larger|bigger|greater|smaller|tighter|deeper|shallower|longer|shorter|grow|grew|widen|spread|increas|enlarg|expand|extend|open|shr|reduc|decreas", m.group(0))
            if not told and not (words.get("attr") or "").strip() and not re.match(rf"\s+(?:than\s+)?{_OLD}", text[m.end():]):
                found.append(Change(m.span(), "size"))  # "another 10 mm of damage": which size it is of is not said
                continue
            by = Decimal(m["n"]) * (2 if words.get("round") else 1)
            less = words.get("down") is not None
            found.append(Change(m.span(), _what(m.group(0)), by=-by if less else by, unit=m["u"]))
    for n, pattern in enumerate(TIMES):
        for m in pattern.finditer(text):
            factor = _factor(m)
            if factor is None:
                continue
            if n in (2, 3):  # "a third wider", "20 % smaller": on top of the size it has
                factor = 1 - factor if m.groupdict().get("down") else 1 + factor
            found.append(Change(m.span(), _what(m.group(0)), times=factor))
    for pattern in COUNTS:
        for m in pattern.finditer(text):
            words = m.groupdict()
            more = words.get("up") or words.get("after") in ("more", "extra") or (words.get("one") or "") in ("another", "an extra") or words.get("adds") == "add"
            less = words.get("down") or words.get("after") in ("less", "fewer") or (words.get("adds") or "add") != "add"
            if not more and not less:
                continue
            count = Decimal(m["n"]) if m["n"] else Decimal(1)
            found.append(Change(m.span(), "steps" if m["what"].startswith("step") else "plies a step", by=-count if less else count))
    kept: list[Change] = []
    for one in sorted(found, key=lambda c: (c.span[0] - c.span[1], c.span[0])):
        if not any(one.span[0] < k.span[1] and k.span[0] < one.span[1] for k in kept):
            kept.append(one)
    return sorted(kept, key=lambda c: c.span)
