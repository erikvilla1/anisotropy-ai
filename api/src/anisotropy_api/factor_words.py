"""The one reading of a stated factor of safety, the API's twin of lib/factor-words.ts, line for line (ADR-0136 amendment 14). Both are held
to tests/fixtures/repair/factor-phrases.json. The rule: a factor is counted only where every number written beside its name was read, whole, as
one plain number of 1 or more. A second number, a number on both sides of the name, a range, a product or words of a number that are not read
leave it "named": which factor is meant is asked, and none is counted. Pure: it reads words, and computes no load.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import cache

_SMALL = ("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_PARTS = {"half": 2, "halve": 2, "third": 3, "quarter": 4, "fourth": 4, "fifth": 5, "sixth": 6, "eighth": 8, "tenth": 10}
_VULGAR = {"½": 1 / 2, "¼": 1 / 4, "¾": 3 / 4, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 1 / 8, "⅜": 3 / 8, "⅝": 5 / 8, "⅞": 7 / 8}

# ---- the names
_NAME = r"(?:\bfactors?[\s-]+of[\s-]+safety\b|\bsafety[\s-]+factors?\b|\bf\.\s?o\.\s?s\b\.?|\b[fs]\.\s?[fs]\b\.?|\b(?:fos|fs|sf)\b)"
SAFETY_NAME = rf"{_NAME}(?:\s*\(\s*{_NAME}\s*\))?"
# any factor or margin, by whatever name: its number is no load, size or count
_ANY = rf"(?:{SAFETY_NAME}|\b(?:safety[\s-]+)?margins?(?:\s+of\s+safety)?\b|\b(?:(?:reserve|design|load|fitting|casting|bearing|scatter|partial|knock-?down)[\s-]+)?factors?\b|\bknock-?downs?\b)"

# ---- the numbers. A run is every figure, word and sign of a number that stand together: it is read whole or not at all
_GLYPH = r"[½¼¾⅓⅔⅛⅜⅝⅞]"
_FIGURE = rf"(?:[0-9]+(?:\s+|-)[0-9]+\s*/\s*[0-9]+(?![0-9/])|[0-9]+\s?{_GLYPH}|{_GLYPH}|[0-9]{{1,3}}(?:,[0-9]{{3}})+(?!,?[0-9])(?:\.[0-9]+)?|[0-9]+\s*/\s*[0-9]+(?![0-9/])|[0-9]+,[0-9]+(?!,?[0-9])|(?:[0-9]*\.[0-9]+|[0-9]+)(?:e[+-]?[0-9]+\b)?)"
_WORD = rf"\b(?:(?:{'|'.join(_TENS)})(?:[\s-]+(?:{'|'.join(_SMALL[:9])}))?|{'|'.join(reversed(_SMALL))})\b"
_PART = r"\b(?:an?[\s-]+)?(?:hal(?:f|ves)|thirds?|quarters?|fourths?|fifths?|sixths?|eighths?|tenths?)\b"
_UNREAD = r"\b(?:zero|nought|hundreds?|thousands?|dozens?|couple|twice|thrice|double|triple|quadruple|[a-z]+fold|squared|cubed|a\s+(?:bit|fraction|little))\b|[√²³]"
_ATOM = rf"(?:{_FIGURE}|{_WORD}|{_PART}|{_UNREAD})"
_JOIN = rf"(?:[\s-]+and[\s-]+(?={_PART}|{_GLYPH}|[0-9]+\s*/\s*[0-9]|a\s+(?:bit|fraction|little)\b|{_WORD}[\s-]+(?:hal(?:f|ves)|thirds?|quarters?|fourths?|fifths?|sixths?|eighths?|tenths?)\b)|\s*-?\s*\b(?:to|times|x|point)\b\s*-?\s*|\s*[-–−:/x×*·+^]+\s*|\s+|(?<![0-9])|(?![0-9]))"  # nothing between them, but never inside one row of digits
# the number words and signs that stand together; the last group is a sign or word of a share, or of so many times
RUN = rf"{_ATOM}(?:{_JOIN}{_ATOM})*(?:\s*%|\s*per\s?cent\b|\s*[x×](?![a-z0-9])|\s*-?fold\b)?"

# ---- what stands beside a number
_UNIT = r"(?:k?n|mn|newtons?|lbf|lbs?|kips?|pounds?|kgf?|mm|cm|m|µm|um|in(?!\s+(?:the|an?|this|that|our|my|its|each|every|all|any|both|case|pure|tension|compression|bending|shear|torsion|service|use|operation|flight|total)\b)|inch(?:es)?|ft|feet|mils?|[kmg]?pa|psi|ksi|pli|deg\w*|degrees?)(?![a-z])|[°º]"
_COUNTED = r"(?:pl(?:y|ies)|steps?|layers?|holes?|bolts?|cases?|repairs?|patch(?:es)?|elements?|sides?|stages?|cycles?|points?)\b"
_AS_LOAD = r"(?:(?:of\s+)?(?:(?:the|this|that|its|our|my|applied|stated|design|limit|ultimate|proof|working|service|same|full)\s+)*(?:loads?|loading|force|pull|push|tension|limit|ultimate)\b|(?:as\s+much|that|this|it)\b)"
_LABEL = r"\b(?:cases?|repairs?|pl(?:y|ies)|steps?|layers?|holes?|figures?|fig\.?|tables?|sections?|parts?|options?|versions?|items?|numbers?|no\.?|pages?|chapters?|examples?|problems?|days?|tests?|runs?|far|cfr|cs|ac|amendment|revision|rev|type|grade|class|zone|station|bay|wall|side|region|node|element|patch(?:es)?|laminates?|model|mesh)\s*#?\s*\Z|[#§]\s*\Z|[a-z_]-?\Z|[0-9]-\Z"
# what may stand between the name and its number after it: words that say no more than that this is the number
_LEADS = r"(?:of|is|was|be|being|should|must|shall|needs?|has|at|as|now|to|set|kept|equal(?:s|ed)?|about|around|approx(?:imately)?|roughly|say|only|exactly|just|least|no\s+less\s+than|not\s+less\s+than|(?:greater|larger|higher|more)\s+than|above|over|minimum|min|which|that|an?|the|value|usual|standard|typical|normal)\b\.?|>=|[=:,(>≥≈~]"
_AFTER = rf"(?:\s*(?:{_LEADS}))*\s*"
# what may stand between a number and the name after it
_TILL = r"[\s(=-]*(?:(?:as|for)\s+)?(?:(?:the|an?|our|my)\s+)?(?:(?:minimum|min\.?|required|overall|target|usual|standard)\s+)?"
# what may stand before a number that belongs to the name after it; after any other word it may number something else ("load case 1")
_BEFORE = r"(?:^|[.,;:!?(=≥>~≈]|\b(?:an?|the|with|at|use|uses|using|apply|applying|take|assume|assuming|for|of|and|or|by|keep|want|need|needs|have|is|be|under|on|to|about|least|minimum|min|roughly|say|approximately|required|our|my|including|hold|give|given|then|but|now|than|above|over|include|usual|standard))\s*\Z"
# words in the factor's own sentence, the factor written as "§", that repeat it or share it out: how often it counts is then not known
# ("1.5 each for heat and for the fitting")
_REPEATED = r"\b(?:both\s+[^.;?!]*?\band|ditto|likewise|apiece|another|one\s+(?:more|like\s+it|the\s+same)|compound(?:s|ed)?|(?:one\s+)?on\s+top\s+of\s+(?:it|that|this|each|the\s+other|another|one)|(?:the\s+)?same\s+(?:again|size|one\s+again|for|on)|(?:once|twice|two\s+times)\s+over|each\s+(?:for|on|of|needs?|has|have|gets?|takes?|wants?))\b|§\s*,?\s*(?:(?:each|doubled|trebled|tripled)\b|(?:for|on|against)\s+[^.;?!]*?(?:\band\s+(?:for|on|against|another|one)\b|,\s*[a-z]+(?:\s+[a-z]+)?\s+(?:too|as\s+well)\b))"
# how many characters beside a number, or a name, are looked at for what it belongs to: a long message is then read in no time
_NEAR = 200
_NO_NOUN = frozenset(("on for in against at and or but to if when with is are as instead please then now not no by of the over under rather each because since so that which while per from too also again better maybe i we it he "
                      "they you would should could can will does do must may did was were a an my our its this these those than until after before where what how here there total overall max min both all only again sorry").split())


@cache
def compiled(source: str) -> re.Pattern[str]:
    """A pattern read as the page reads it: letters of either case, and digits, gaps and word edges of ASCII alone."""
    return re.compile(source, re.ASCII | re.IGNORECASE)


def _digits(word: str) -> str:
    if word in _SMALL[:9]:
        return str(_SMALL.index(word) + 1)
    return word if re.fullmatch(r"[0-9]+", word) else ""


def _plain(text: str) -> float | None:
    if glyph := re.fullmatch(rf"([0-9]*)\s?({_GLYPH})", text, re.ASCII):
        return float(glyph[1] or 0) + _VULGAR[glyph[2]]
    if part := re.fullmatch(r"(?:([0-9]+)(?:\s+|-))?([0-9]+)\s*/\s*([0-9]+)", text, re.ASCII):
        # "3/2" is one and a half; "6/2" may be two factors, and is not read
        return None if float(part[3]) == 0 or float(part[2]) % float(part[3]) == 0 else float(part[1] or 0) + float(part[2]) / float(part[3])
    if re.fullmatch(r"[1-9][0-9]{0,2}(?:,[0-9]{3})+(?:\.[0-9]+)?", text):
        return float(text.replace(",", ""))
    if re.fullmatch(r"(?:[0-9]+(?:[.,][0-9]+)?|\.[0-9]+)(?:e[+-]?[0-9]+)?", text):
        value = float(text.replace(",", "."))
        return value if math.isfinite(value) else None
    if text in _SMALL:
        return float(_SMALL.index(text) + 1)
    ten, *ones = text.split(" ")
    if ten not in _TENS or len(ones) > 1 or (ones and not _digits(ones[0])):
        return None
    return (_TENS.index(ten) + 2) * 10 + float(_digits(ones[0]) if ones else 0)


def read_run(run: str) -> float | None:
    """The value of a run, whole: "3", "2.5:1", "3 to 1", "1 1/2", "two and a half", "one point five", "150 %"; None where any of it is not
    read."""
    text = compiled(r"([a-z])\s*-\s*|\s*-\s*(?=[a-z])").sub(lambda m: f"{m[1] or ''} ", run.lower())
    text = compiled(r"\s+").sub(" ", text).strip(" ")
    share = re.fullmatch(r"(.*?) ?(?:%|per ?cent)", text)
    text = re.sub(r" ?(?<![a-z])[x×]\Z", "", share[1] if share else text)
    text = re.sub(r" ?(?::|\bto\b) ?(?:1(?:\.0+)?|one)\Z", "", text, count=1, flags=re.ASCII)
    over, value = 100 if share else 1, _plain(text)
    if value is not None:
        return value / over
    if point := re.fullmatch(r"([a-z0-9 ]+?) point ((?:[a-z]+|[0-9]+)(?: [a-z]+)*)", text):
        whole, after = _plain(point[1]), [_digits(word) for word in point[2].split(" ")]
        return None if whole is None or not whole.is_integer() or "" in after else float(f"{int(whole)}.{''.join(after)}") / over
    mixed = re.fullmatch(r"([a-z0-9 ]+?) and (?:(?:(an?|[a-z]+) )?([a-z]+)|(.+))", text)
    whole = _plain(mixed[1]) if mixed else None
    if not mixed or whole is None or not whole.is_integer():
        return None
    if mixed[4] is not None:
        rest = _plain(mixed[4])
        return (whole + rest) / over if rest is not None and 0 < rest < 1 else None
    parts = _PARTS.get(re.sub(r"s\Z", "", re.sub(r"ves\Z", "ve", mixed[3])))
    many = 1.0 if mixed[2] in (None, "a", "an") else _plain(mixed[2])
    return None if parts is None or many is None or many >= parts else (whole + many / parts) / over


def _at(source: str, text: str) -> re.Match[str] | None:
    return compiled(source).match(text)


@dataclass(frozen=True)
class Run:
    start: int
    end: int
    text: str
    value: float | None


def runs_of(text: str) -> list[Run]:
    """Every run of a text; what is written in brackets is a layup and is none."""
    opened, found = re.sub(r"\[[^\]]*\]", lambda m: "~" * len(m[0]), text), []
    for m in compiled(RUN).finditer(opened):
        if compiled(r"[a-z_]\Z").search(opened[max(0, m.start() - 1):m.start()]) and re.match(r"[0-9.]", m[0]):  # "T300", "W18"
            continue
        found.append(Run(m.start(), m.end(), m[0], read_run(m[0])))
    return found


def _elsewhere(run: Run, text: str) -> bool:
    """Whether a number that is not the factor's own plainly belongs to something else: a load, a size, a count, a label, a multiple of the
    load."""
    before, after = text[max(0, run.start - _NEAR):run.start], text[run.end:run.end + _NEAR]
    following = _at(r"\s+([a-z]+)", after)
    word = following[1].lower() if following else None
    if not compiled(rf"{_FIGURE}|{_WORD}").search(run.text) or run.text.lower() == "one":  # "half the load", "twice the load", "this one"
        return True
    if run.value is not None and run.value > 20 and not compiled(r"%|per\s?cent").search(run.text):
        return True
    if _at(rf"\s*-?\s*{_UNIT}", after) or _at(r"-?[a-z]", after):
        return True
    if compiled(r"(?:%|per\s?cent)\Z").search(run.text):
        return bool(_at(rf"\s*{_AS_LOAD}", after))
    if _at(rf"\s*(?:times|x|×)?\s*{_AS_LOAD}", after) and (compiled(r"[x×]\Z").search(run.text) or _at(r"\s*(?:times|x|×)", after)):
        return True
    if compiled(_LABEL).search(before) or compiled(r"\b(?:at|carry|carries|takes?|holds?|under|loads?(?:\s+(?:of|is|at|to))?)\s+\Z").search(before):
        return True
    return word is not None and word not in _NO_NOUN and word != "times"


@dataclass(frozen=True)
class FactorPhrase:
    """The factor's name and its number, with nothing before or after them, in the text as it was read; `value` is the factor, where its number
    was read whole and nothing disputes it; `name` the name alone, and `before` whether the number stands before it."""

    start: int
    end: int
    value: float | None
    name: str
    before: bool


_SENTENCE_END = r"[.?!]\s|\n"


def readable(text: str) -> str:
    """The text as every reader here takes it: "SF2" as "SF 2", every gap a single one that the page knows as a gap."""
    gaps = re.sub(" {2,}", " ", re.sub("[\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff\t]", " ", text))
    return compiled(r"\b(fos|fs|sf)(?=[0-9])").sub(r"\1 ", gaps)


def factor_phrases(text: str) -> list[FactorPhrase]:
    """Every place a readable text names a factor or a margin with a number beside it. Only a factor of safety is given a value."""
    # "the factor of safety is the one we use" and "the usual one" state no 1
    the_one = compiled(r"\bthe\s+(?:(?!(?:is|of|was|be|at|to|as|factors?|safety|margin)\b)[a-z-]+\s+){0,2}\Z")
    runs = [r for r in runs_of(text) if not (r.text.lower() == "one" and the_one.search(text[max(0, r.start - 40):r.start]))]
    found, stops = [], [s.start() + 1 for s in compiled(_SENTENCE_END).finditer(text)]
    for m in compiled(_ANY).finditer(text):
        begin, to = m.span()
        rest = text[to:to + _NEAR]
        lead = len(_at(_AFTER, rest)[0])
        loose = len(_at(rf"{_AFTER}(?:(?:between|from|less\s+than|below|under|up\s+to|not)\s+)?{_AFTER}", rest)[0])
        after_it = next((r for r in runs if r.start in (to + lead, to + loose)), None)
        before_it = next((r for r in reversed(runs) if begin - _NEAR <= r.end <= begin and _at(rf"{_TILL}\Z", text[r.end:begin])), None)
        if not after_it and not before_it:
            continue
        end, value = after_it.end if after_it else to, None
        own = None if after_it and before_it else after_it or before_it
        if own and own.value is not None and own.value >= 1 and compiled(SAFETY_NAME).fullmatch(m[0]):
            after, ahead = text[own.end:own.end + _NEAR], text[max(0, own.start - _NEAR):own.start]
            if own is before_it:
                sure = compiled(_BEFORE).search(ahead) and not compiled(_LABEL).search(ahead)
            else:
                sure = (own.start == to + lead and not _at(rf"\s*-?\s*(?:{_UNIT}|{_COUNTED})|-?[a-z0-9_]|\s*[-–−:/^+*]\s*[0-9a-z]|[.,][0-9]|\s*plus\b", after)
                        and not (compiled(r"\band\b").search(own.text) and _at(r"\s*(?:times|of|the|this|that|its|our|loads?)\b", after))
                        and not (compiled(r"%|per\s?cent").search(own.text)
                                 and _at(r"\s*[a-z]*\s*(?:more|extra|higher|greater|less|lower|margin|over|above)\b", after)))
            low = max([0, *(s for s in stops if s <= min(begin, own.start))])
            high = min([len(text), *(s for s in stops if s > max(to, own.end))])
            sentence = f"{text[low:min(begin, own.start)]}§{text[max(to, own.end):high]}"
            if sure and not compiled(_REPEATED).search(sentence) and all(r is own or r.end <= low or r.start >= high or _elsewhere(r, text) for r in runs):
                value = own.value
        # a range, or a second number put beside the first, goes with it where the factor's words are taken out
        while after_it and value is None:
            more = next((r for r in runs if end < r.start < end + _NEAR and compiled(r"\s*(?:,|or|and|to|-|–)\s*").fullmatch(text[end:r.start])
                         and not _at(rf"\s*-?\s*(?:{_UNIT}|{_COUNTED})|\s+(?:on|for|against|in)\b", text[r.end:r.end + _NEAR])), None)
            if not more:
                break
            end = more.end
        found.append(FactorPhrase(before_it.start if before_it else begin, end, value, m[0], before_it is not None))
    return found
