"""The factor of safety a repair's message states, as code reads it (ADR-0136 amendment 14): the page's own reading
(lib/repair-safety.ts, `saidFactor` and `withoutFactor`) for a sweep the workspace plans, so that the model neither reads the factor nor
multiplies a load by it. The two readings are held to one list of phrases, tests/fixtures/repair/factor-phrases.json. Only
"factor of safety" and its short forms with one number is counted; any other factor or margin is named, and never counted.
"""

from __future__ import annotations

import re

_NAME = r"(?:factors?\s+of\s+safety|safety\s+factors?|f\.?o\.?s\b\.?|\bfs\b|\bsf\b)"
_NAMED = re.compile(rf"\b{_NAME}|\bmargins?\b|\bsafety\s+margins?\b|\b(?:reserve|design|load|knock-?down)\s+factors?\b|"
                    r"\bfactors?\s+(?:of\s+)?(?:\d|one|two|three|four|five)|\bfactored\b", re.IGNORECASE)
_NONE = re.compile(rf"\b(?:no|without(?:\s+(?:a|any|the))?)\s+(?:{_NAME}|safety\s+margin|margin(?:\s+of\s+safety)?)(?!\s*(?:of|=|is|:)?\s*\d)", re.IGNORECASE)
_ASKED = re.compile(r"\b(?:what(?:'s|s)?|which|how\s+(?:much|big|large|high))\s+(?:(?:is|are|the|its|our|my|a|of)\s+)*"
                    rf"(?:{_NAME}|(?:safety\s+)?margins?(?:\s+of\s+safety)?|reserve\s+factor)", re.IGNORECASE)
_COUNTS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5"}
_WORDED = re.compile(rf"({_NAME}\s*(?:of|=|is|:|at)?\s*)(?:(?:at\s+least|a\s+minimum\s+of|minimum|about)\s+)?(\d[\d.,]*|one|two|three|four|five)\b"
                     r"(?!\s+(?:and\s+a\s+(?:half|quarter)|point)\b)", re.IGNORECASE)

# a number as lib/numbers.ts writes it (`NUMBER_SOURCE`): with a fraction, with its thousands grouped, a fraction alone, plain
_VULGAR = {"½": 1 / 2, "¼": 1 / 4, "¾": 3 / 4, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 1 / 8, "⅜": 3 / 8, "⅝": 5 / 8, "⅞": 7 / 8}
_PARTS = "".join(_VULGAR)
_NUMBER = (rf"(?:\d+(?:\s+|-)\d+\s*/\s*\d+(?![\d/])|\d+\s?[{_PARTS}]|[{_PARTS}]|\d{{1,3}}(?:,\d{{3}})+(?![\d,])(?:\.\d+)?|"
           r"[1-9]\d{0,2}(?:[ \u00a0\u2009\u202f]\d{3})+(?![ \u00a0\u2009\u202f]?\d|/)(?:\.\d+)?|\d+\s*/\s*\d+(?![\d/])|"
           r"(?:\d+,\d+(?![\d,])|\d*\.\d+|\d+\.?(?!\d))(?:e[+-]?\d+\b)?)")
_SAFETY = re.compile(r"\b(?:factors?\s+of\s+safety|safety\s+factors?|f\.?o\.?s\.?|fs|sf)\s*(?:of|=|is|:|at)?\s*"
                     rf"({_NUMBER})(?![\w%])|(?<![\w./,^-])({_NUMBER})\s+(?:as\s+)?(?:the\s+|a\s+)?(?:factor\s+of\s+safety|safety\s+factor)\b", re.IGNORECASE)
_OWN = re.compile(rf"\b{_NAME}\s*(?:of|=|is|:|at)?\s*\d[\d.,]*(?<![.,])(?:\s*(?::|to)\s*1(?![\d.]))?|"
                  rf"(?<![\w.])\d[\d.,]*\s+(?:as\s+)?(?:the\s+|a\s+)?{_NAME}", re.IGNORECASE)
_SECOND = re.compile(r"\s*(?:to|or|and|-|–|/|,)\s*\d[\d.]*(?!\s*[\d.]*\s*(?:k?n|lb|kip|mm|in\b|m\b|%|pl(?:y|ies)|steps?))|\s*(?:%|per\s?cent)", re.IGNORECASE)
_SHARED = re.compile(r"\b(?:and|but|or|with)\s+(?:a\s+|of\s+)?\d[\d.]*\s+(?:on|for|in|against)\b", re.IGNORECASE)

_ANY = rf"(?:{_NAME}|(?:safety\s+)?margins?(?:\s+of\s+safety)?|(?:(?:reserve|design|load|knock-?down)\s+)?factors?)"
_FIGURE = (rf"\d[\d.,]*(?<![.,])(?:\s?[{_PARTS}]|(?:\s+\d+)?\s*/\s*\d+)?"
           r"(?:\s*(?::|to|or|and|-|–)\s*\d[\d.]*(?!\s*[\d.]*\s*(?:k?n|lb|kip|mm|in|m|pl(?:y|ies)|steps?)\b))?"
           r"(?:\s*(?:%|per\s?cent))?")
_PHRASE = re.compile(r"(?:,\s*)?(?:\b(?:with|using|at|for|and|under|including|given)\s+)?(?:\b(?:an?|the|my|our)\s+)?"
                     rf"(?:\b{_ANY}\s*(?:of|=|is|:|at)?\s*(?:at\s+least\s+|about\s+|between\s+)?{_FIGURE}|(?<![\w.]){_FIGURE}\s+(?:as\s+)?(?:the\s+|an?\s+)?{_ANY}\b)", re.IGNORECASE)

# what may stand beside a factor in words that say only that it is to be kept ("use a factor of safety of 2 for all loads, please")
_ONLY = frozenset("a all always and any apply applied assume be count every everything for have hold i in include it its keep kept load loads must need on please should take the "
                  "there throughout to us use used using want we with".split())


def _figures(text: str) -> str:
    """The text with its factor of safety in figures ("a safety factor of at least two" as "a safety factor of 2")."""
    return _WORDED.sub(lambda m: f"{m[1] if m[1][-1].isspace() else m[1] + ' '}{_COUNTS.get(m[2].lower(), m[2])}", text)


def _read(written: str) -> float | None:
    """The value of a number `_NUMBER` matches."""
    text = re.sub(r"\s+", " ", written.strip().lower())
    if vulgar := re.fullmatch(rf"(\d*)\s?([{_PARTS}])", text):
        return float(vulgar[1] or 0) + _VULGAR[vulgar[2]]
    if part := re.fullmatch(r"(?:(\d+)[ -]+)?(\d+)\s*/\s*(\d+)", text):
        return None if int(part[3]) == 0 else float(part[1] or 0) + int(part[2]) / int(part[3])
    if re.fullmatch(r"\d{1,3}(?:[, ]\d{3})+(?:\.\d+)?", text) and not text.startswith("0,"):
        text = re.sub(r"[, ]", "", text)
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def said_factor(message: str) -> float | str | None:
    """The factor of safety a message states, as a number; "named" where it names one, or more than one, that is not read; None where it
    names none, or only asks for one."""
    text = _ASKED.sub(" ", _NONE.sub(" ", _figures(message)))
    if not _NAMED.search(text):
        return None
    safety, own = _SAFETY.search(text), _OWN.search(text)
    factor = _read(safety[1] or safety[2]) if safety else None
    if factor is None or factor < 1 or not own:
        return "named"
    after = text[own.end():]
    if _SECOND.match(after) or _SHARED.search(after):  # a range, a second factor, a percentage
        return "named"
    return "named" if _NAMED.search(f"{text[:own.start()]} {after}") else factor


def without_factor(text: str) -> str:
    """The text without its factors and margins, so that no figure of theirs is read as a load, a size or a count."""
    left = _PHRASE.sub(" ", _figures(text))
    return re.sub(r"^[\s.,;]+(?!\d)", "", re.sub(r" {2,}", " ", re.sub(r"\s+([?.!,;])", r"\1", left))).strip()


def only_factor(words: str) -> bool:
    """Whether words copied from a message state its factor of safety and nothing else that a step could take."""
    figures = _figures(words)
    left = _PHRASE.sub(" ", figures)
    return isinstance(said_factor(words), float) and left != figures and not re.search(r"\d", left) and all(word in _ONLY for word in re.findall(r"\w+", left.lower()))
