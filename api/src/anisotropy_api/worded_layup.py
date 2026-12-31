"""A layup told in words and not in a laminate code (ADR-0237 amendment 9): "two plies at 45, four at 0 and two at 45", "0, 90, 90 and 0",
"eight plies alternating 0 and 90 degrees". The model copies the words, and code reads them here or not at all: every word must be one
this grammar knows, and a sentence with two meanings gives none, so the angles are asked for and never guessed."""

from __future__ import annotations

import re

from .proposals import COUNT_WORDS, _plain

MOST = 400
_COUNTS = {"one": 1, "a": 1, "single": 1, **{word: n for word, n in COUNT_WORDS.items()}}
_COUNT = "(?:" + "|".join([r"\d{1,3}", *sorted((re.escape(w) for w in _COUNTS), key=len, reverse=True)]) + ")"
_DEGREES = r"\s*(?:°|º|deg(?:rees?)?\b\.?)?"
_ANGLE = rf"(?:(?P<sign>±|\+\s*/\s*-|\+-|plus\s+(?:or|and)\s+minus|plus\s*/\s*minus|minus|plus|[-+])\s*)?(?P<angle>\d{{1,2}}(?:\.\d+)?|zero|ninety|forty-?\s?five)(?:'?s\b)?{_DEGREES}"
_PLIES = r"(?:plies|ply|layers?)"
_FILL = r"(?:(?:more|another|further|all|each|every|laid|oriented|are|is|run|running|with|fib(?:re|er)s?|of|at|in|to)\s+)*"
# one run of the list: "four plies at 45", "4 at 0 degrees", "two 90 degree plies", "0", "a 45"
_COUNTED = re.compile(rf"(?P<count>{_COUNT})\s+{_FILL}(?:{_PLIES}\s+)?{_FILL}{_ANGLE}(?:\s*-?\s*{_PLIES}\b)?")
_ALONE = re.compile(rf"{_FILL}{_ANGLE}(?:\s*-?\s*(?:ply|layer)\b)?")
_MIRROR = re.compile(r"\b(?:(?:all\s+)?(?:made\s+|and\s+|then\s+|the\s+whole\s+)*(?:symmetric(?:al(?:ly)?)?|mirrored)(?:\s+(?:about|across|at|on)\s+(?:the|its)\s+(?:middle|mid-?\s?plane|cent(?:re|er)(?:line)?))?"
                     r"|(?:and\s+)?(?:then\s+)?(?:the\s+same\s+)?(?:in\s+reverse|mirror(?:ed)?\s+image)(?:\s+(?:order|again))*)\b")
_TIMES = re.compile(rf"\b(?P<again>repeated\s+)?(?P<times>{_COUNT}\s+times|twice)(?:\s+over)?\b")
_TOTAL = (re.compile(rf"^(?P<n>{_COUNT})\s+{_PLIES}\s*(?=[:,]|\balternating\b|\bin\s+all\b|\bin\s+total\b)(?:\s*in\s+(?:all|total))?\s*:?"),
          re.compile(rf"\b(?:(?:for|making|giving|to\s+make)\s+)?(?P<n>{_COUNT})\s+{_PLIES}\s+(?:in\s+(?:all|total)|altogether)\s*$"),
          re.compile(rf"\b(?:for|making|giving|to\s+make)\s+(?P<n>{_COUNT})\s+{_PLIES}\s*$"))
_ALTERNATING = re.compile(rf"^\s*alternating\s+(?:between\s+)?(?P<first>{re.sub(r'[?]P<[a-z]+>', '?:', _ANGLE)})\s+and\s+(?P<second>{re.sub(r'[?]P<[a-z]+>', '?:', _ANGLE)})\s*(?:{_PLIES})?\s*"
                          rf"(?:,?\s*(?:starting|beginning)\s+(?:with|at|from)\s+(?:the\s+|a\s+)?(?P<start>{re.sub(r'[?]P<[a-z]+>', '?:', _ANGLE)})(?:\s*{_PLIES})?)?\s*$")
_SEPARATOR = re.compile(r"\s*(?:[,;]\s*)?(?:(?:and\s+then|then|and|followed\s+by|next|finally)\b\s*)*")
_FROM_A = re.compile(r"[,;]?\s*\b(?:listed\s+|counted\s+|counting\s+|starting\s+)?from\s+side\s+a\b(?:\s+to\s+side\s+b\b)?")


def _number(word: str) -> int:
    return int(word) if word.isdigit() else _COUNTS[word]


def _angles(found: re.Match[str]) -> list[float] | None:
    """The one angle, or the two of a ± pair, + first. None for a number that is no angle of a ply."""
    word = re.sub(r"[-\s]", "", found["angle"])
    value = {"zero": 0.0, "ninety": 90.0, "fortyfive": 45.0}.get(word)
    value = float(word) if value is None else value
    sign = re.sub(r"\s+", " ", found["sign"] or "").strip()
    if value > 90:
        return None
    if sign in ("", "+", "plus"):
        return [value]
    if sign in ("-", "minus"):
        return [-value or 0.0]
    return [value, -value]


def _one(text: str) -> float | None:
    found = re.fullmatch(_ANGLE, text.strip())
    angles = _angles(found) if found else None
    return angles[0] if angles is not None and len(angles) == 1 else None


def _listed(text: str) -> list[float] | None:
    """The runs of the list in order, with nothing between them but commas, "and" and "then"."""
    out: list[float] = []
    at, runs = 0, 0
    counted = None
    while at < len(text):
        at = _SEPARATOR.match(text, at).end()
        if at >= len(text):
            break
        found = _COUNTED.match(text, at)
        many = 1
        if found is not None:
            many = _number(found["count"])
        else:
            found = _ALONE.match(text, at)
        if found is None or found.end() < len(text) and not re.match(r"\s*(?:[,;]|\b(?:and|then|followed|next|finally)\b)", text[found.end():]):
            return None
        is_counted = _COUNTED.match(text, at) is not None
        if counted is not None and counted != is_counted:  # "two at 45, 0 and 90": whether the count goes on is not said
            return None
        counted = is_counted
        angles = _angles(found)
        if angles is None or not 0 < many <= MOST or len(angles) == 2 and is_counted and many != 2:  # four at ±45: in which order is not said
            return None
        out += angles * many if len(angles) == 1 else angles
        runs += 1
        at = found.end()
    return out if runs and len(out) <= MOST else None


def worded_layup(words: str) -> list[float] | None:
    """Every ply's angle from side A, or None where the words are no list of plies this grammar reads whole, or have two meanings."""
    text = _FROM_A.sub(" ", _plain(words)).strip().strip(".").strip()
    if not text or re.search(r"[\[\]()/](?!\s*-)", text):
        return None
    totals = []
    for pattern in _TOTAL:
        found = pattern.search(text)
        if found:
            totals.append(_number(found["n"]))
            text = (text[:found.start()] + " " + text[found.end():]).strip(" ,;:")
    if len(set(totals)) > 1:
        return None
    total = totals[0] if totals else None
    mirrored = _MIRROR.search(text) is not None
    text = _MIRROR.sub(" ", text).strip(" ,;:")
    times = _TIMES.search(text)
    text = _TIMES.sub(" ", text, count=1).strip(" ,;:")
    text = re.sub(r"\s+", " ", text)
    turns = _ALTERNATING.match(text)
    if turns:
        first, second = _one(turns["first"]), _one(turns["second"])
        start = _one(turns["start"]) if turns["start"] else first
        if total is None or times or mirrored or first is None or second is None or first == second or start not in (first, second):
            return None
        other = second if start == first else first
        return [start if n % 2 == 0 else other for n in range(total)] if 0 < total <= MOST else None
    listed = _listed(text)
    if listed is None:
        return None
    if times:
        # the whole list or its last run, and "repeated twice" two of them or three: the count of plies says which, and without one it is asked
        n = 2 if times["times"] == "twice" else _number(times["times"].rsplit(" ", 1)[0])
        full = [k for k in ((n, n + 1) if times["again"] else (n,)) if total is not None and len(listed) * k * (2 if mirrored else 1) == total]
        if len(full) != 1:
            return None
        listed = listed * full[0]
    if mirrored:
        if total == len(listed) and listed == listed[::-1]:
            pass  # listed whole already
        elif total is None and len(listed) > 1 and listed == listed[::-1]:
            return None
        else:
            listed = listed + listed[::-1]
    if total is not None and total != len(listed) or not 0 < len(listed) <= MOST:
        return None
    return listed


_MEASURED = re.compile(r"[.\d]|\s*(?:mm|cm|m|in|inch\w*|k?n|lbf?|[mg]pa|psi|ksi|kg|plies|layers|steps?|%)(?![a-z])")  # a number that is no ply's angle
_BEFORE = re.compile(rf"(?:{_COUNT}\s+{_PLIES}\s*(?:in\s+(?:all|total)\s*)?[:,]|{re.sub(r'[?]P<[a-z]+>', '?:', _ANGLE)}(?:\s*{_PLIES})?\s*(?:[,;]|\b(?:and|then)\b|followed\s+by)(?:\s*(?:and|then)\b)*)\s*$")


def cut_short(words: str, sentence: str) -> bool:
    """Whether the sentence goes on with the list the words are copied from, or began it before them: another run of plies, a mirror, a
    repeat or a count of plies beside the copy, which would make it another layup."""
    text, plain = _plain(sentence), _plain(words).strip().strip(".").strip()
    at = text.find(plain)
    if at < 0:
        return True
    before, after = text[:at], text[at + len(plain):]
    if _BEFORE.search(before) or _ALTERNATING_OPEN.search(before):
        return True
    clause = re.split(r"[;!?]|\.(?!\d)", after, maxsplit=1)[0]
    near = " ".join(clause.split()[:8])
    if _MIRROR.search(near) or _TIMES.search(near) or re.search(rf"{_COUNT}\s+{_PLIES}\s+(?:in\s+(?:all|total)|altogether)", near):
        return True
    start = _SEPARATOR.match(clause).end()
    return any((found := pattern.match(clause, start)) is not None and _MEASURED.match(clause, found.end()) is None for pattern in (_COUNTED, _ALONE)) if start else False


_ALTERNATING_OPEN = re.compile(r"\balternating\s*(?:between\s*)?$")
