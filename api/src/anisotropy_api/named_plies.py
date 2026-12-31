"""How deep damage goes, told by which plies it takes in and not by how many (ADR-0237 amendment 9): "plies 1 to 5 are cut", "down through the 7th ply", "it stops above
ply 6". Plies are counted from side A, as the page lists them, or from the side the words count them from. `read` gives the depth, or why it is asked."""

from __future__ import annotations

import re
from dataclasses import dataclass

_ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth",
             "seventeenth", "eighteenth", "nineteenth", "twentieth")
_ORD = r"(?:\d+(?:st|nd|rd|th)|" + "|".join(_ORDINALS) + ")"
_PLY = r"(?:plies|ply|layers?)"
_NUM = r"\d+"
_WORDS = "one two three four five six seven eight nine ten eleven twelve".split()
_CARD = r"(?:\d+|" + "|".join(_WORDS) + ")"
_TO = r"\s*(?:to|through|thru|until|up\s+to|down\s+to|-|and\s+on\s+to)\s*"
_NAME = rf"(?:{_PLY}\s+(?:number\s+|no\.?\s*|#\s*)?(?P<{{0}}n>{_CARD})\b(?!\s*(?:mm|cm|in\b|deg|°|%))|(?:the\s+)?(?P<{{0}}o>{_ORD})\s+{_PLY}\b|{_PLY}\s+#(?P<{{0}}h>\d+))"
_SOUND = r"(?:sound|good|intact|undamaged|untouched|unbroken|unharmed|left|remain\w*|surviv\w*|ok(?:ay)?|fine|healthy|whole|still\s+there)"
_CUT = r"(?:cuts?|damag\w*|gone|broken|broke|severed|hit|lost|missing|through|delaminat\w*|affected|burnt?|burned|crack\w*|ruined|destroyed|removed|out|goes|go|reach\w*|depth|deep|hole|impact\w*|punctur\w*|dent\w*|took|takes?|taken|penetrat\w*|gouged?)"
RANGE = re.compile(rf"\b{_PLY}\s+(?:number\s+)?(?P<a>{_CARD}){_TO}(?:ply\s+)?(?P<b>{_CARD})\b(?!\s*(?:mm|cm|in\b|deg|°|%))|\b(?:the\s+)?(?P<c>{_ORD}){_TO}(?:the\s+)?(?P<d>{_ORD})\s+{_PLY}\b|\b(?:the\s+)?(?P<e>{_ORD})\s+{_PLY}{_TO}(?:the\s+)?(?P<f>{_ORD})(?:\s+{_PLY})?\b")
LIST = re.compile(rf"\b{_PLY}\s+(?P<list>{_CARD}(?:\s*,\s*{_CARD})*\s*,?\s*(?:and|&)\s*{_CARD})\b(?!\s*(?:mm|cm|in\b|deg|°|%|{_PLY}))|\b(?:the\s+)?(?P<ords>{_ORD}(?:\s*,\s*{_ORD})*\s*,?\s*(?:and|&)\s*(?:the\s+)?{_ORD})\s+{_PLY}\b")
INCLUDED = re.compile(rf"(?<!not )(?<!n't )(?<!without )(?<!never )\b(?:(?:right\s+|clean\s+|all\s+the\s+way\s+|down\s+|in\s+)*(?:through|into|includ\w+)|cuts?|breaks?|reach(?:es|ed)?|ends?\s+(?:in|at\s+the\s+(?:bottom|back|far\s+side)\s+of))\s+(?:the\s+)?{_NAME.format('i')}")
STOPS = re.compile(rf"\b(?:stop(?:s|ped|ping)?|ends?|ended)\s+(?:just\s+|right\s+)?(?:above|before|short\s+of|over|on\s+top\s+of|ahead\s+of)\s+(?:the\s+)?{_NAME.format('s')}|\b(?:(?:but\s+)?not\s+(?:includ\w+|into|through|in|reach\w*|cut\w*)|without\s+(?:includ|cutt|reach)ing|excluding|(?:does|did)(?:n't|\s+not)\s+(?:reach|cut|touch|go\s+(?:into|through)))\s+(?:the\s+)?{_NAME.format('v')}|\b(?:every\s+ply|all\s+(?:the\s+)?plies|everything|the\s+plies)\s+(?:above|before|over|outside)\s+(?:the\s+)?{_NAME.format('t')}"
                   rf"|\b(?:the\s+)?{_NAME.format('u')}\s+(?:is|was)\s+(?:the\s+(?:first|next)\s+(?:sound|good|intact|undamaged)|(?:still\s+)?{_SOUND})")
OPEN = re.compile(rf"\b(?:down\s+to|as\s+far\s+as|up\s+to|to|until|at)\s+(?:the\s+)?{_NAME.format('o')}")
INCLUSIVE = re.compile(r"^\s*(?:,\s*)?(?:inclusive|included|and\s+including|too|as\s+well)\b")
ONLY = re.compile(r"\b(?:only|just)\s+(?:the\s+)?(?:top|outer(?:most)?|bottom|upper|lower|surface|first)\s+(?:ply|layer)\b|\b(?:the\s+)?(?:top|outer(?:most)?|bottom|surface)\s+(?:ply|layer)\s+(?:only|alone)\b|\bthe\s+(?:top|outer(?:most)?|bottom|surface)\s+(?:ply|layer)\s+(?:is|was)\s+(?:the\s+only|cut|damaged|gone|broken|lost|missing)\b")
ALONE = re.compile(rf"\b(?:the\s+)?{_NAME.format('p')}\s+(?:is|was|has|too|also|as\s+well)\b(?:\s+(?:also|now|been|too|partly|even|itself))*\s*{_CUT}\b")
MIDDLE = re.compile(r"\b(?:down\s+|in\s+|through\s+)?(?:to|as\s+far\s+as|reach(?:es|ed)?)\s+(?:the\s+)?(?:mid[\s-]?(?:plane|thickness|depth)|(?:middle|cent(?:re|er))\s+(?:of\s+(?:the|its)\s+(?:thickness|stack|layup|laminate|plies)|ply\s+line)|half[\s-]?(?:way\s+)?(?:depth|thickness))\b"
                    r"|\b(?:the\s+)?(?:top|bottom|upper|lower|outer)\s+half\s+of\s+(?:the|its)\s+(?:plies|stack|layup|laminate|thickness)\b|\bhalf\s+(?:of\s+)?(?:the|its|all\s+the)\s+plies\b")
_FROM_SIDE = re.compile(r"\b(?:count(?:ed|ing)?|number(?:ed|ing)?|from|starting)\s+(?:\w+\s+){0,3}?side\s+[ab]\b|\bfrom\s+the\s+(?:top|bottom)\b")


@dataclass
class Named:
    """Plies named: the first and the last cut, or "share" of them, and whether the count's side must be known; `ask` where the words leave the depth open."""

    first: int | None = None
    last: int | None = None
    half: bool = False
    words: str = ""
    ask: str | None = None
    span: tuple[int, int] = (0, 0)
    sound: bool = False  # the plies named are those left sound


def _number(word: str) -> int:
    if word.isdigit():
        return int(word)
    if word in _WORDS:
        return _WORDS.index(word) + 1
    return _ORDINALS.index(word) + 1 if word in _ORDINALS else int(re.sub(r"\D", "", word))


def _of(m: re.Match[str], key: str) -> int | None:
    found = m.groupdict()
    word = found.get(key + "n") or found.get(key + "o") or found.get(key + "h")
    return None if word is None else _number(word)


def _clause(text: str, start: int, end: int) -> str:
    return re.split(r"[;!?]|\.(?!\d)", text[:start])[-1] + text[start:end] + re.split(r"[;!?]|\.(?!\d)", text[end:], maxsplit=1)[0]


def read(text: str) -> Named | None:
    """The plies the words say are cut, by name; None where they name none. `text` is plain, its counts in digits (`size_changes.in_digits`)."""
    m = RANGE.search(text)
    if m is not None:
        a, b = [(m[x], m[y]) for x, y in (("a", "b"), ("c", "d"), ("e", "f")) if m[x]][0]
        first, last = sorted((_number(a), _number(b)))
        near = _clause(text, *m.span())
        after = re.split(r"[;,!?]|\.(?!\d)", text[m.end():], maxsplit=1)[0]
        sound = re.match(rf"\s+(?:(?:are|is|were|was|have|look\w*|stay\w*|all|still|under\w*|below)\s+)*{_SOUND}\b", after) is not None or re.search(r"\b(?:leav\w+|spar\w+)\s+$", text[:m.start()]) is not None
        if sound or re.search(rf"\b{_CUT}\b", near):
            return Named(first, last, words=f"plies {first} to {last}", span=m.span(), sound=sound)
    m = LIST.search(text)
    if m is not None and re.search(rf"\b{_CUT}\b", _clause(text, *m.span())):
        numbers = sorted({_number(w) for w in re.findall(rf"{_ORD}|{_CARD}", m["list"] or m["ords"])})
        if numbers == list(range(numbers[0], numbers[-1] + 1)):
            return Named(numbers[0], numbers[-1], words=f"plies {numbers[0]} to {numbers[-1]}", span=m.span())
        return Named(words=m.group(0), ask="depth", span=m.span())
    m = STOPS.search(text)
    if m is not None:
        ply = next(n for n in (_of(m, k) for k in "stuv") if n is not None)
        return Named(1, ply - 1, words=f"down to ply {ply}, which is sound", span=m.span()) if ply > 1 else Named(words=m.group(0), ask="depth", span=m.span())
    m = INCLUDED.search(text)
    if m is not None:
        ply = _of(m, "i")
        return Named(1, ply, words=f"through ply {ply}", span=m.span())
    m = OPEN.search(text)
    if m is not None and re.search(rf"\b{_CUT}\b", _clause(text, *m.span())):
        ply = _of(m, "o")
        if INCLUSIVE.match(text[m.end():]):
            return Named(1, ply, words=f"through ply {ply}", span=m.span())
        return Named(words=str(ply), ask="last ply", span=m.span())
    m = ONLY.search(text)
    if m is not None:
        return Named(1, 1, words="1 ply", span=m.span())
    m = ALONE.search(text)
    if m is not None and (_of(m, "p") or 1) > 1:  # one ply said to be cut: with those above it, or alone, is not said
        return Named(words=m.group(0), ask="depth", span=m.span())
    m = MIDDLE.search(text)
    return None if m is None else Named(half=True, words="half the plies", span=m.span())


def counted_from(text: str) -> bool:
    """Whether the words say which side the plies are counted from."""
    return _FROM_SIDE.search(text) is not None


def depth(named: Named, total: int, side: str | None, said: bool, held: str | None) -> tuple[int, str] | str:
    """How many plies are cut and from which side, or what is asked. `side` is the one the sentence names (`said`), `held` the side the damage is on now."""
    if named.half:
        return (total // 2, side or held or "side_a") if total % 2 == 0 else "depth"
    first, last = named.first, named.last
    if named.sound:  # the plies left sound reach one face: the others are cut
        if first == 1 and last < total:
            first, last = last + 1, total
        elif last == total and first > 1:
            first, last = 1, first - 1
        else:
            return "depth"
    if last > total or first < 1:
        return "depth"
    if first == 1:
        if not said and held == "side_b" and last < total:
            return "side"  # counted from side A as the page lists them, or from the damaged face: not said
        return last, side or "side_a"
    if last == total and not said and held == "side_a":
        return "side"  # the last plies, while the damage is on the first one's face: counted from the other side, or damage there now
    if last == total and side in (None, "side_b"):  # numbered from side A down to the last ply: in from side B
        return total - first + 1, "side_b"
    return "depth"
