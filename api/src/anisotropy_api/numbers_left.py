"""Every number after a counted factor of safety is accounted for (ADR-0136 amendment 14): the API's twin of `numbersLeft` on the repair's page.
A number is let go only where it has a reader, never because it is not known; so is a word that scales ("double it for the bond"), a factor or a
reduction by any name ("the bond has its own factor"), a share in words ("a quarter weaker") and a "one" put on the factor. Both are held
to tests/fixtures/repair/factor-phrases.json. Pure: it reads words, and computes no load.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from .factor_words import _NEAR, _SMALL, _WORD, SAFETY_NAME, Run, _at, compiled, read_run, runs_of

_SIZED = r"(?:lengths?|widths?|thickness(?:es)?|overlaps?|spacing|diameters?|radius|size|difference|distance|gap|bond\s?lines?|number)\b"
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
           r"|\b(?:extra|more|something|additional|higher)\s+(?:for|on)\s+(?:the\s+)?[a-z]+")
# after a word of `_SCALES`: it is a kind of joint, a half of the model, or changes a size
_NO_SCALE = (r"[\s-]*(?:(?:lap|strap|shear|sided?|scarf|vacuum|curved|bag)s?\b|(?:model|symmetry|section|circle)\b|"
             rf"(?:(?:of|the|its|our|my|this|that|each|every|step|patch|ply|hole)\s+)*{_SIZED})")
# what a percentage of a laminate is of: "36 percent 0, 56 percent +-45", "10 % 90 degree plies"; a load or a strength is no angle
_OF_ANGLE = (r"\s*(?:at\s+|of\s+(?:the\s+)?)?(?:\+\s?/?\s?-|\+|-|−|±)?\s?(?:0|15|22\.5|30|45|60|75|90)"
             r"(?=\s*(?:°|deg|pl(?:y|ies)\b|[,;.)]|and\b|$))(?![.,][0-9])")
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


# A factor or a reduction said with no figure, a share in words and a "one" put on the factor: each is what a number would be there. The rules are
# those of `lib/numbers-left.ts`, where each is told.
_WEAKENS = r"(?:reduc|lower|decreas|cut|drop|discount|downgrad|scal|adjust|correct|limit|cap)[a-z]*"
_HOLDS = r"(?:strengths?|allowables?|capacit(?:y|ies)|propert(?:y|ies)|resistance|toughness)"
_NAMES = (rf"{SAFETY_NAME}|\bfactor(?:s|ed|ing)?\b|\bknock(?:ed|s|ing)?[\s-]*downs?\b|\bde-?rat(?:e|es|ed|ing|ings)\b|\bdegrad(?:e|es|ed|ing|"
    r"ation)\b|\bpenali[sz](?:e|es|ed|ing)\b|\bpenalt(?:y|ies)\b|\breductions?\b|\bdiscount(?:s|ed|ing)?\b|\b(?:margins?(?:\s+of\s+safety)?|"
    r"allowances?|contingency|uplift|surcharge)\b|\bweaken(?:s|ed|ing)?\b|\breserves?\b|\b(?:its|their)\s+own\b(?=\s*(?:[.,;!)]|\Z|(?:for|"
    rf"on)\b))|\b{_WEAKENS}\s+(?:(?:the|its|our|my|this|that|each|every|all)\s+)*(?:[a-z]+(?:['’]s)?\s+){{0,2}}{_HOLDS}\b|"
    rf"\b{_HOLDS}\s+(?:(?:is|are|was|were|be|been|being|gets?|has|have|must|should|to|needs?|then|also|only)\s+){{0,4}}(?:{_WEAKENS}|falls?|fell|goes\s+down|sinks?|suffers?|los(?:es?|t))\b")
_NAMES_NONE = (r"\b(?:no|without|zero|ignor(?:e|es|ing)|neglect(?:s|ing)?|exclud(?:e|es|ing)|(?:do\s+not|don['’]?t|never)\s+(?:use|apply|include|count|"
    r"add|take|put|need|want|have))\s+(?:(?!and\b|but\b|on\b|for\b|with\b|than\b|forget)[a-z-]+\s+){0,3}\Z")
_NAMES_ASKED = (r"\b(?:(?:what|which|how)(?:['’]?s)?\s+(?!of\b)(?:(?!(?:about|with|under|including|and|after|before|if|when|given|using|at|hold|holds|carry|load|loads|"
    r"for|on|has|have|needs?|allowed?)\b)[a-z]+\s+){0,5}|(?:show|give|tell|list|report|print)\s+(?:me|us)\s+(?:(?:the|its|all|each|every|"
    r"this|that|what|is)\s+)*|any\s+)\Z")
_SAME_ONE = r"\b(?:the|that|this|same|my|our)\s+(?:same\s+)?\Z"
_FOR_ANOTHER = (r"\s+(?:on|for|against|to|at|in|of)\s+(?!(?:it|this|that|all|any|every[a-z]*|each\s+answer|the\s+(?:loads?|repair|whole|answers?|"
    r"questions?))\b)")
_ANOTHER_ONE = (r"\b(?:higher|bigger|larger|greater|lower|smaller|more|less|own|also|too|separate|different|another|other|others|rais\w+|increas\w+|"
    r"chang\w+|differ\w*|as\s+well|again|besides|grow\w*|doubl\w+|twice|half|not)\b")
_OF_A_SIZE = (rf"\s+(?:in|of|to)\s+(?:(?:the|its|our|my|each|every|an?)\s+)*(?:[a-z]+\s+){{0,2}}(?:{_SIZED}|{_COUNTS}|(?:load|pull|tension|"
    rf"stress(?:es)?|weight|cost|time)\b)|\s+of\s+[0-9.]+\s*(?:{_LENGTHS})")
_OF_IT = r"(?:(?:the|its|our|my|this|that|each|every|all|an?)\s+)*"
_SHARED_THING = rf"(?:{_SIZED}|(?:loads?|pull)\b(?!\s+(?:it|the)\b))"
_SHARE_OF = (rf"\s+of\s+{_OF_IT}(?:(?!strength|capacity|allowable)[a-z]+(?:['’]s)?\s+){{0,2}}{_SHARED_THING}|[\s-]+{_OF_IT}{_SHARED_THING}|"
    rf"[\s-]*(?:of\s+an?\s+|an?\s+)?(?:{_LENGTHS})")
_PLACED = r"\b(?:in|at|over|along|within|across|through)\s+(?:(?:the|its)\s+)?(?:(?:first|last|outer|inner|middle|upper|lower|other)\s+)?\Z"
_OF_A_PLACE = (rf"\s+of\s+{_OF_IT}(?:way|distance|overlap|bond(?:\s?line)?|ledges?|steps?|patch|plate|panel|repair|hole|laminate|joint|edge|span|"
    r"width)\b(?!\s*(?:['’]s)?\s*(?:strength|capacity|allowable))")
_PUT_ON = r"(?:\b(?:add(?:s|ed|ing)?|plus|by|another|extra|further|additional)\s+(?:an?\s+|on\s+|another\s+)?|\+\s*)\Z"
_ONE_ON = r"\s+(?:more|extra|higher|further|additional|on\s+top|up|again|too|as\s+well|also|of\s+(?:its|their)\s+own|apiece|each)\b"
_OWN_ONE = r"\b(?:separate|second|higher|bigger|larger|greater|stricter|own)\s+\Z"
_OTHER_ONE = r"\b(?:separate|second|third|different|other|higher|bigger|larger|greater|similar|smaller|lower|own)\s+\Z"
_ASKS = r"\?\s*\Z|\A\W*(?:(?:and|so|then|but|ok(?:ay)?|now)\W+)*(?:what|which|how|why|when|where|does|do|did|is|are|will|would|can|could|should)\b"
_SHARE_WORDS = r"(?:(?:an?|one|two|three|four|five|seven|nine)[\s-]+)?(?:thirds?|quarters?|fourths?|fifths?|sixths?|eighths?|tenths?)"
_GETS = (r"\b(?:has|have|needs?|gets?|takes?|wants?|carr(?:y|ies)|use|uses|apply|applies|with|include|add|is|requires?|gives?)\s+"
         r"(?:(?:an?|the|its|their|also|even)\s+)*[a-z]+\s+\Z")
_ORDERED = (rf"\s+(?:[a-z]+\s+)?(?:{_COUNTS}|(?:rows?|times?|days?|years?|cases?|runs?|tries|try|bay|zone|stage|point|item|part|line|column|question)\b)")
_ONE_THING = (rf"\s+(?:(?:more|extra|further|additional|other|cover|patch|outer|inner|whole|single|last|small|short|quick)\s+){{0,2}}(?:{_COUNTS}|{_SIZED}|{_LENGTHS}|"
              r"(?:question|thing|time|try|go|point|check|look|run|case|note|request|answer|sentence|side|repair|patch|day|week|decimal|place|of\s+(?:the|these|those|them|our|my))\b)")


def _name_read(name: str, before: str, after: str, text: str) -> bool:
    """Whether a name of a factor or a reduction needs no question: none is said, it is asked for, it is a size's, or it is the factor counted again."""
    if _at(_OF_A_SIZE, after) or compiled(_NAMES_NONE).search(before) or compiled(_NAMES_ASKED).search(before):
        return True
    if _at(rf"(?:{_WEAKENS}|{_HOLDS})\s", name):
        return bool(compiled(_ASKS).search(text))  # "would a longer step reduce the strength?" asks
    return bool(compiled(rf"{SAFETY_NAME}|factor").fullmatch(name) and compiled(_SAME_ONE).search(before) and not _at(_FOR_ANOTHER, after)
                and not compiled(_ANOTHER_ONE).search(text))


def names_factor(sentence: str) -> bool:
    """Whether a sentence names a factor or a knock-down that needs a question: "no other factor applies" and "keep that factor" name none."""
    return any(not _name_read(m[0], sentence[max(0, m.start() - _NEAR):m.start()], sentence[m.end():m.end() + _NEAR], sentence)
               for m in compiled(r"\b(?:factors?|knock-?downs?)\b").finditer(sentence))


def _share_read(word: str, before: str, after: str) -> bool:
    """Whether a share in words has a reader: what it is a share of, or its order, "the third step"."""
    if _at(_SHARE_OF, after) or (compiled(_PLACED).search(before) and _at(_OF_A_PLACE, after)):
        return True
    return not compiled(r"s\Z|\A(?:an?|one)[\s-]+quarter").search(word) and bool(_at(_ORDERED, after))


def _one_read(before: str, after: str, text: str) -> bool:
    """Whether a "one" is not put on the factor: it counts a ply or a step, a question, a repair, or stands for a thing."""
    put = compiled(_PUT_ON).search(before) and not compiled(r"\bone\s+by\s+\Z").search(before)
    other = compiled(_OTHER_ONE).search(before) and (_at(r"\s+(?:for|on|against)\b", after) or compiled(_GETS).search(before))
    own = compiled(_OWN_ONE).search(before) and not compiled(_ASKS).search(text)
    if not put and not _at(_ONE_ON, after) and not own and not other:
        return True
    return bool(_at(_ONE_THING, after) or compiled(rf"\b(?:{_COUNTS}|{_SIZED})[^.,;]*\Z").search(before))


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
    if word.lower() == "one":
        return _one_read(before, after, text)
    if compiled(_SHARE_WORDS).fullmatch(word):
        return _share_read(word, before, after) or bool(_at(_MULTIPLE, after))
    if not figure and not compiled(rf"{_WORD}|hundred|thousand|zero|nought|dozen|couple").search(word):
        return True  # "half", "double": `_SCALES`
    if word in ("²", "³") and compiled(r"[a-z]\Z").search(before):  # "N/mm²"
        return True
    span = compiled(r"([0-9.]+)\s*(?:to|-|–|[x×])\s*([0-9.]+)(?:\s*[x×]\s*[0-9.]+)?").fullmatch(word)
    whole = run.value is not None or (not figure and not compiled(r"\b(?:times|x|to)\b").search(word))
    if compiled(r"(?:%|per\s?cent)\Z").search(word):
        ordinary = _at(rf"\s*(?:rh|relative|humidity|strain|elongation|moisture|fib(?:re|er)s?|resin|porosity|voids?)\b|{_OF_ANGLE}", after)
        return bool(ordinary) or bool(_at(_MULTIPLE, f"% {after}") and compiled(_YES_NO).search(text))
    if word in _ANGLES and compiled(r"(?:%|per\s?cent)\s*(?:at\s+|of\s+(?:the\s+)?)?[±+\s/−-]*\Z").search(before):
        return True  # "36 percent 0, 56 percent +-45"
    unit, layer = _behind(after), compiled(r"([0-9.]+(?:/[±+−-]*[0-9.]+)*)\s+[0-9.]+").fullmatch(word)
    if unit == "length" and layer and all(a in _ANGLES for a in re.split(r"/[±+−-]*", layer[1])):
        return True  # "+-45 1.25 in, 0/0 1.75 in": layers by angle and length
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
                or (m[0].lower() == "half" and (_at(_LESS_LOAD, after) or _share_read(m[0], before, after)))):
            continue
        if compiled("twice|half|double|triple").fullmatch(m[0]) and _at(_MULTIPLE, after) and compiled(_YES_NO).search(text):  # the load judged
            continue
        if _at("more", m[0]) and compiled(r"\b(?:tell|say|know|see|learn|read)\b[^,.;]*\Z").search(before):
            continue
        left.append(Run(m.start(), m.end(), m[0], None))
    for m in compiled(_NAMES).finditer(text):
        before, after = text[max(0, m.start() - _NEAR):m.start()], text[m.end():m.end() + _NEAR]
        if free(*m.span()) and not any(r.start < m.end() and r.end > m.start() for r in left) and not _name_read(m[0], before, after, text):
            left.append(Run(m.start(), m.end(), m[0], None))
    return sorted(left, key=lambda run: run.start)


def said_without_figure(run: Run) -> bool:
    """Whether what is left of a text is a factor, a reduction, a share or a "one" that gives no figure."""
    word = run.text.strip()
    return not re.search("[0-9]", word) and bool(compiled(rf"{_SHARE_WORDS}|one|half|{_NAMES}").fullmatch(word))
