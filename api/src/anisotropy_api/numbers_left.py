"""Every number after a counted factor of safety is accounted for (ADR-0136 amendment 14): the API's twin of `numbersLeft` on the repair's page.
A number is let go only where it has a reader, never because it is not known; so is a word that scales ("double it for the bond"). Both are held
to tests/fixtures/repair/factor-phrases.json. Pure: it reads words, and computes no load.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from .factor_words import _NEAR, _SMALL, _WORD, Run, _at, compiled, read_run, runs_of

_SIZED = r"(?:lengths?|widths?|thickness(?:es)?|overlaps?|spacing|diameters?|radius|size|bond\s?lines?|number)\b"
_COUNTS = (r"(?:pl(?:y|ies)|steps?|layers?|holes?|bolts?|fasteners?|rows?|patch(?:es)?|elements?|mesh(?:es)?|cycles?|coupons?|specimens?|sheets?|adhesives|materials|"
           r"repairs|sides|ways|ends)\b")
_LENGTHS = (r"(?:mm|cm|m|µm|um|in(?=\s*(?:\Z|[.,;:?!)x×]|(?:thick|wide|long|deep|steps?|overlaps?|pl(?:y|ies)|patch|hole|and|or|by|to|each|per|for|with|bond\s?line|instead|"
            r"then|now|is|at|past|beyond|apart|away|above|below|square|of\s+(?:taper|scarf|overlap)|taper|diameter|"
            r"from\s+the\s+(?:widest|edge|end|hole|middle|cent(?:re|er)))\b))|inch(?:es)?|ft|feet|mils?|thou)(?![a-z0-9µ])|[\"”](?=\s|[.,;?!)]|\Z)")
_FORCES = r"(?:k?n|mn|newtons?|kilonewtons?|lbf|lbs?|kips?|pounds?|kgf|pli)(?![a-zµ])"
_OTHERS = r"(?:[kmg]?pa|[pkm]si|deg\w*|°\s?[cfk]?|º|k?j|kg|gsm|g|hours?|hrs?|minutes?|days?)(?![a-z])"
_ANGLES = frozenset(("0", "15", "22.5", "30", "45", "60", "67.5", "75", "90"))
# what may stand before the first number of a list whose last one has the unit; after "for the bond" the first may be a factor
_HEAD = (r"(?:^|[(=:]|\b(?:of|is|are|from|between|at|to|with|and|be|use|using|try|sweep|compare|either|(?:better|best)\s*[,:]?|ledges?|load|loads|lengths?|widths?|"
         r"thickness(?:es)?|steps?|overlaps?|spacing|diameters?|pull|under))\s*\Z")
# words that change a factor with no figure of their own, and a factor put on beside it with none
_SCALES = (r"\bdoubl(?:e|es|ed|ing)\b|\b(?:tripl|trebl|quadrupl)(?:e|es|ed|ing)\b|\b(?:twice|thrice|[a-z]+fold)\b|\bhal(?:f|ve|ves|ved|ving)\b|"
           r"\b(?:third|quarter|fourth|fifth|tenth)s?\s+(?:as\s+much|more|extra|again|higher|lower|less|over|on\s+top)\b"
           r"|\b(?:another|by\s+an?|plus\s+an?|an?\s+extra|add\s+an?)\s+(?:third|quarter|fourth|fifth|tenth)\b|\b(?:same|once|half|as\s+much)\s+(?:again|more|over)\b|"
           r"\bon\s+top\s+of\s+(?:that|it|this|the\s+factor)\b|\banother\s+(?:one\s+)?(?:for|on)\b|\bone\s+more\s+(?:for|on)\b"
           r"|\bknock(?:ed|s|ing)?[\s-]*downs?\b|\bderat(?:e|ed|es|ing)\b|\b(?:margins?|allowances?|contingency|uplift|surcharge)\b|"
           r"\b(?:extra|more|something|additional|higher)\s+(?:for|on)\s+(?:the\s+)?[a-z]+")
# after a word of `_SCALES`: it is a kind of joint, a half of the model, or changes a size
_NO_SCALE = (r"[\s-]*(?:(?:lap|strap|shear|sided?|scarf|vacuum|curved|bag)s?\b|(?:model|symmetry|section|circle)\b|"
             rf"(?:(?:of|the|its|our|my|this|that|each|every|step|patch|ply|hole)\s+)*{_SIZED})")
_MULTIPLE = r"\s*(?:times|x|×|%\s*of|per\s?cent\s+of)?\s*(?:of\s+)?(?:(?:the|this|that|its|our|my|stated|applied|design)\s+)+(?:load|pull|tension)\b"
# half the load is less than all of it: a share that drops out leaves the load judged too high, never too low
_LESS_LOAD = r"\s+(?:of\s+)?(?:the|this|our|its)\s+(?:[a-z]+(?:['’]s)?\s+)?(?:load|pull)\b"
_YES_NO = r"\b(?:is|does|do|will|can|could|would)\s+(?:it|the|this|that|we|our|my)\b"
_BESIDE = (r"\s*-?\s*(?:of\s+)?(?:(?:more|extra|additional|equal|further|new|bonded|bolted|cover|patch|outer|inner|overlap|cut|"
           r"broken|damaged|(?:carbon|glass)(?:[-/ ]epoxy)?|unidirectional|woven|fabric|equal)\s+)"
           rf"{{0,2}}{_COUNTS}")
_VALUE_OF = (r"(?:\bpoisson(?:['’]?s)?(?:\s+ratios?)?|\bnu(?:12|21|23)?|ν\w*|\bv(?:12|21|23)|\b[EG](?:1|2|3|x|y|12|13|23|xy)?|\bmodulus|\bmoduli)"
             r"(?:\s*(?:of|is|=|:|about|to))*\s*\Z")
_TRADE = r"\b(?:FM|EA|AF|IM|AS|HTS|MTM|RTM|Hysol|Redux|Araldite|Toray|Hexply|Cytec|Metlbond|AC|CR|TM|AR)[\s-]?\Z"


def _behind(rest: str) -> str | None:
    if _at(_BESIDE, rest):
        return "count"
    if _at(rf"\s*-?\s*(?:{_LENGTHS})", rest):
        return "length"
    if _at(rf"\s*-?\s*{_FORCES}", rest):
        return "force"
    return "other" if _at(rf"\s*-?\s*{_OTHERS}", rest) or re.match(r"\s?[CFK]\b", rest, re.ASCII) else None


def _has_reader(run: Run, text: str) -> bool:
    """Whether a number has a reader: a unit behind it or behind its list, a thing it counts, the name of the value it gives, a layup, a trade
    name, or the load judged. A label ("case 3") is none, and neither is being large."""
    before, after, word = text[max(0, run.start - _NEAR):run.start], text[run.end:run.end + _NEAR], run.text.strip()
    figure, value = bool(re.search("[0-9]", word)), run.value or 0
    if word.lower() == "one" or (not figure and not compiled(rf"{_WORD}|hundred|thousand|zero|nought|dozen|couple").search(word)):
        return True  # words of a share alone: `_SCALES`
    if word in ("²", "³") and compiled(r"[a-z]\Z").search(before):  # "N/mm²"
        return True
    span = compiled(r"([0-9.]+)\s*(?:to|-|–|[x×])\s*([0-9.]+)(?:\s*[x×]\s*[0-9.]+)?").fullmatch(word)
    whole = run.value is not None or (not figure and not compiled(r"\b(?:times|x|to)\b").search(word))
    if compiled(r"(?:%|per\s?cent)\Z").search(word):
        return bool(_at(r"\s*(?:rh|relative|humidity|strain|elongation|moisture|fib(?:re|er))\b", after)) or bool(_at(_MULTIPLE, f"% {after}") and compiled(_YES_NO).search(text))
    unit = _behind(after)
    if unit and whole:
        return True
    if unit and span:
        return unit != "force" or (not compiled("[x×]").search(word) and _number(span[1]) > 20)
    if _at(r"(?:st|nd|rd|th|d)\b", after):  # "3rd", "2D"
        return True
    if whole and compiled(_HEAD).search(before):  # "15, 20 and 25 mm": the unit at the end of its list; two numbers parted by a comma alone are no list
        rest = _at(r"(?:\s*,\s*[0-9.]+)*\s*,?\s*(?:and|or|to|by)\s*[0-9.]+|(?:\s*,\s*[0-9.]+){2,}", after)
        if rest and (end := _behind(after[rest.end():])):
            return end != "force" or value > 20
    listed = re.match(r"([\s\S]*[^0-9.,\s])\s*,?\s*(?:[0-9.]+\s*,\s*)+[0-9.]*\s*\Z", before, re.ASCII)  # a middle number of such a list
    if whole and listed and compiled(_HEAD).search(listed[1]):
        rest = _at(r"(?:\s*,\s*[0-9.]+)*\s*,?\s*(?:(?:and|or|to)\s*)?[0-9.]+", after)
        if rest and (end := _behind(after[rest.end():])):
            return end != "force" or value > 20
    angles = [re.sub(r"\A[±+-]", "", a) for a in re.split(r"\s*[/,]\s*", word)]
    if all(a in _ANGLES for a in angles) and (len(angles) > 1 or re.search(r"±\s*\Z", before)):  # "0/90", "±45"
        return True
    lead = re.match(r"[0-9]+", word)
    if _at(r"\s*-?t[0-9]", after) or (re.search(_TRADE, before, re.ASCII) and lead and int(lead[0]) > 20):
        return True
    if re.search(_VALUE_OF, re.sub(r"\bPoisson", "poisson", before, flags=re.ASCII), re.ASCII):
        return True
    if compiled(r"\b(?:in|at|of|on|from|under|over)\s+(?:step|ply|layer)\s+\Z").search(before) and re.fullmatch("[0-9]+", word):  # the place asked of
        return True
    if (compiled(r"\b(?:number|count)\s+of\s+(?:steps|plies|layers|holes)\s*(?:(?:is|of|to|=|:|from)\s*)?\Z").search(before)
            or (span and compiled(r"\b(?:steps|plies|layers)\s+from\s+\Z").search(before))):
        return True
    if value > 20 and compiled(r"\b(?:load|pull|tension)(?:\s+(?:of|is|at|to|applied|stated|level))*\s*[=:]?\s*\Z").search(before):
        return True
    if (value > 20 and _at(r"\W*(?:(?:and|now|then|so|try|(?:what|how)\s+about)\s+)*(?:at|under)\s+\Z", before) and _at(r"\s*(?:\Z|[?.!,]|with\b)", after)):  # "and at 250?"
        return True
    if (value > 20 and compiled(r"\b(?:elastic|holds?|carr(?:y|ies)|survives?|withstands?|safe)\s+(?:(?:at|under)\s+)?\Z").search(before)
            and _at(r"\s*(?:\Z|[?.!,]|with\b)", after)):  # "is it elastic at 250?"
        return True
    return bool(_at(rf"\s*(?:times|x|×)?{_MULTIPLE}", after) and compiled(_YES_NO).search(text))  # "does it hold 1.5 times the load": the load judged


def _number(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return float("nan")


def numbers_left(text: str, used: Sequence[tuple[int, int]] = ()) -> list[Run]:
    """The numbers, and the words that scale, of a text that nothing reads, in their order. `used` holds the places already read, as the factor
    counted. A number glued to a word is one ("x3", "bond3"); one glued to a short name in capitals is not ("T300")."""
    opened, found = re.sub(r"\[[^\]]*\]", lambda m: "~" * len(m[0]), text), runs_of(text)
    for m in re.finditer(r"(?<![A-Za-z0-9])([A-Za-z]+)-?([0-9]+(?:\.[0-9]+)?)(?![0-9/])", opened):
        name, start, end = m[1], m.end() - len(m[2]), m.end()
        if any(r.start < end and r.end > start for r in found):
            continue
        if (compiled(r"x|at|of|by|to|is|on|for|and").fullmatch(name)
                or (len(name) > 2 and not re.fullmatch("[A-Z]{3,5}", name) and not compiled("nu|tau|sig|sigma|eps").fullmatch(name))):
            found.append(Run(start, end, m[0], float(m[2])))
    for m in compiled(rf"(?<![A-Za-z0-9])x(?=(?:{'|'.join(_SMALL)})\b)[a-z]+").finditer(opened):  # "xthree"
        found.append(Run(m.start() + 1, m.end(), m[0][1:], read_run(m[0][1:])))

    def free(start: int, end: int) -> bool:
        return not any(start < stop and end > begin for begin, stop in used)

    left = [run for run in found if free(run.start, run.end) and not _has_reader(run, text)]
    figures = [run for run in found if re.search("[0-9]", run.text) or compiled(_WORD).search(run.text)]
    for m in compiled(_SCALES).finditer(text):
        after, before = text[m.end():m.end() + _NEAR], text[max(0, m.start() - _NEAR):m.start()]
        if (not free(*m.span()) or any(r.start < m.end() and r.end > m.start() for r in (*left, *figures)) or _at(_NO_SCALE, after)
                or (m[0].lower() == "half" and _at(_LESS_LOAD, after))):
            continue
        if compiled("twice|half|double|triple").fullmatch(m[0]) and _at(_MULTIPLE, after) and compiled(_YES_NO).search(text):  # the load judged
            continue
        if _at("margin|allowance", m[0]) and compiled(r"\b(?:what|which|how\s+(?:much|big|large))\b[^,.;]*\Z").search(before):  # asked for, and none stated
            continue
        if _at("more", m[0]) and compiled(r"\b(?:tell|say|know|see|learn|read)\b[^,.;]*\Z").search(before):
            continue
        left.append(Run(m.start(), m.end(), m[0], None))
    return sorted(left, key=lambda run: run.start)
