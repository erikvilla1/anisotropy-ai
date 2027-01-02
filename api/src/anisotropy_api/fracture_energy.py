"""Which figures of a message are a fracture energy's, and so no load's (ADR-0243 amendment 11).

A fracture energy is written in the unit of a load per width: 0.3 N/mm is 0.3 kJ/m² of a crack and also 0.3 N on each millimetre of a strip. What it is of is in the words
round it.

- `energy_figures` holds the forms that give a figure to an energy, the same as `lib/fracture-energy.ts` (ADR-0136 amendment 18). `tests/fixtures/fracture-energy.json` holds both to
  one list of wordings.
- `taken_for_a_load` is what a planner's check asks of the numbers a plan states as a load: an energy, a load, or neither plainly, which is the engineer's to say. The lists stay
  closed: a wording that is on none of them is asked back, where the figure is as small as an energy is, and not given a rule.
- `energies_said` is every figure a message gives to an energy, for the line that says it was not used.

Pure: nothing here is worked, and no value is changed."""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterable
from functools import lru_cache
from typing import NamedTuple

from .message_text import last_end, next_start

_NUM = r"(?:\d{1,3}(?:,\d{3})+(?![\d,])(?:\.\d+)?|\d+\s*/\s*\d+(?![\d/])|(?:\d+,\d+(?![\d,])|\d*\.\d+|\d+\.?(?!\d))(?:e[+-]?\d+\b|\s*[x×*·]\s*10\s*(?:\^\s*[-−+]?\d+|\*\*\s*[-−+]?\d+|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))?)"
_WAY = r"(?:i{1,3}|1|2|3|one|two|three)"
# The names of a fracture energy, and of the other values of a bond written per width. "The peel" alone names a stress as well as one.
_NAME = (rf"(?:mode\s+{_WAY}\s+(?:values?|figures?|numbers?|results?)|s?err|fracture\s+resistances?|energ(?:y|ies)(?:[\s-]+release(?:[\s-]+rates?)?)?|toughness(?:es)?|release\s+rates?|"
         r"[gj][\s_]?\{?(?:i{1,3}|1|2|3)?\s?c\}?|g_?i{1,3}|g_f|peel\s+(?:strengths?|resistances?))")
_GF = re.compile(r"(?<![A-Za-z\d])Gf(?![A-Za-z\d])")  # "GF" is glass fibre; only "Gf" as it is written in a book, or "G_f", is an energy
_NAMES = re.compile(rf"(?<![a-z\d]){_NAME}(?![a-z\d])", re.I)
_UNIT = r"(?:k|m)?(?:n|newtons?|lbs?|lbf|pounds?|kips?)\s*(?:/|per\b)\s*(?:mm|millimet(?:er|re)s?|m|met(?:er|re)s?|in(?:ch(?:es)?)?|cm)\b(?!\s*(?:²|\^2)|2(?!\d)|\s+2(?![\d.,/]))"
_PER_WIDTH = re.compile(rf"(?<![\w.,/^#]){_NUM}\s*{_UNIT}", re.I)
_MODE = rf"(?:(?:in|for)\s+(?:the\s+)?)?(?:peel|shear|opening|sliding|tearing|mode\s+{_WAY})"
_HEDGE = r"(?:(?:about|around|roughly|approximately|only|just|now|nearly|almost|some|say)\s+)*"
_LIST = rf"(?:{_NUM}\s*(?:and|or|to|-|–)\s*)*"
# What gives the figure to the name before it, and nothing else may stand there: "GIc 0.3 N/mm", "toughness in shear is about 1.2 N/mm".
_GIVEN = re.compile(rf"\s*\)?\s*(?:\(?G(?:_?i{{1,3}})?c?\)?\s*)?(?:\(?{_MODE}\)?\s*|(?:of|for)\s+(?:the|our|this|its|that)\s+(?:\w+\s+)?(?:adhesive|glue|bond(?:\s*line)?|film|resin|epoxy|paste|interface|laminate|plies)\s*)*"
                    r"(?:(?:values?\s+)?(?:(?:is|are|was|were|be|being|of|=|:|≈|~|equals?|equal\s+to|to|from|by|becomes?|(?:went|goes|going|drop(?:s|ped)?|f[ae]ll(?:s|en)?|ros?e?s?|change[sd]?|reduced|raised|lowered|increased|set|taken|given|measured|came\s+out|comes?\s+out)\s+"
                    r"(?:from|to|as|at|by|down\s+to|up\s+to)|(?:is|are|was|were)\s+(?:set|taken|given|measured|reduced|raised|lowered|changed)\s+(?:to|as|at|from))\s*)?)"
                    rf"{_HEDGE}{_LIST}\Z", re.I)
_REPLACED = re.compile(r"\s*,?\s*(?:to|down\s+to|up\s+to|or|not|instead\s+of|rather\s+than)\s+\Z", re.I)  # "from 0.3 N/mm to 0.5 N/mm"
_NEXT = re.compile(rf"\s*\(?({_MODE})?\)?\s*(?:,|;|&|and|,\s*and|or|then)\s*({_MODE}\s*(?:is|=|:|to|of)?)?\s*\Z", re.I)  # "0.3 N/mm in peel and 1.2 N/mm in shear"
_MODE_BEHIND = re.compile(rf"\s*\(?{_MODE}\b", re.I)
_NAMED_BEHIND = re.compile(r"\s*\(?(?:of\s+|as\s+(?:the\s+|its\s+)?)?(?:(?:the|its|adhesive|bond|glue|critical|strain|total|cohesive|interlaminar|delamination|mode\s+\w+|peel|shear|opening|sliding|fracture)(?:['’]s)?\s+)*"
                           rf"{_NAME}(?=\s*(?:\Z|[?!.,;:)])|\s+(?:in|for|of|and|or|is|does|do|will|would|with|it|the|at|to|on|instead|now)\b)", re.I)
_OF_A_MODE = re.compile(rf"\s*\(?(?:(?:(?:in|for)\s+)?mode\s+{_WAY}\b|for\s+(?:the\s+|a\s+)?crack\w*)", re.I)  # a mode is a crack's; "in shear" may be a load's
_MODE_BEFORE = re.compile(rf"\bmode\s+{_WAY}\s*(?:(?:is|was)\s+)?(?:(?:at|of|about)\s+|[=:]\s*)?\Z", re.I)
_LOAD_BEHIND = re.compile(r"\s*(?:of\s+)?(?:(?:the|applied|design|limit|ultimate|steady)\s+)*(?:loads?|pull|push|tension|compression)\b", re.I)

Span = tuple[int, int]


def _names_in(text: str) -> list[Span]:
    return sorted(m.span() for words in (_NAMES, _GF) for m in words.finditer(text))


def energy_figures(text: str) -> list[Span]:
    """The figures per width of a text that its words give to a fracture energy, in the order written."""
    names, found = _names_in(text), []
    last: Span | None = None
    several = False
    for m in _PER_WIDTH.finditer(text):
        start, end = m.span()
        after = text[end:end + 200]
        if _LOAD_BEHIND.match(after):
            last = None
            continue
        at = max((k for k, name in enumerate(names) if name[1] <= start), default=None)
        own = at is not None and start - names[at][1] <= 120 and bool(_GIVEN.match(text[names[at][1]:start]))
        if own and at is not None:
            several = text[:names[at][1]].lower().endswith("s") or at > 0 and bool(re.fullmatch(r"\s*(?:,|and|&|/)\s*", text[names[at - 1][1]:names[at][0]], re.I))
        elif last and start - last[1] <= 60:
            gap = text[last[1]:start]
            following = _NEXT.match(gap)
            own = bool(_REPLACED.match(gap)) or following is not None and (several or following[2] is not None or following[1] is not None and bool(_MODE_BEHIND.match(after)))
        if own or _NAMED_BEHIND.match(after) or _OF_A_MODE.match(after) or _MODE_BEFORE.search(text[max(0, start - 40):start]):
            last = (start, end)
            found.append(last)
        else:
            last = None
    return found


# ------------------------------------------------------------------------------------- a plan's load, against the words

_FIGURE = re.compile(rf"(?<![\w.,/^#]){_NUM}", re.I)
_SEP = r"\s*(?:,\s*(?:and|or)|,|and|or|(?:down\s+|up\s+)?to|-|–|/|&)\s*"
_LISTED = rf"(?:\s*{_UNIT})?(?:{_SEP}{_NUM}(?:\s*{_UNIT})?)*"
_WIDTH_UNIT = re.compile(rf"[^\S\n]*[(\[]?[^\S\n]*({_UNIT})", re.I)  # on its own line: a table writes one cell a line
_BETWEEN = re.compile(_SEP, re.I)
_LENGTH = r"(?:mm|cm|m|in(?:ch(?:es)?)?|met(?:er|re)s?|millimet(?:er|re)s?)"
_BY = r"\s*[-·*.⋅]?\s*"
# An energy over an area, "J/m2" or "J·m⁻²", and a stress times the root of a length: units no load has.
_CRACK_UNIT = (rf"(?:(?:(?:k|m)?J|(?:kilo|milli)?joules?|(?:k|m)?N{_BY}m{{1,2}}|(?:in(?:ch)?{_BY}lbf?s?|lbf?s?{_BY}in(?:ch)?|ft{_BY}lbf?s?|lbf?s?{_BY}ft)|ergs?)\s*(?:/|per\b)\s*(?:sq(?:uare|\.)?\s*)?{_LENGTH}\s*(?:²|\^?2)?(?![a-z\d])"
                         rf"|(?:(?:k|m)?J|(?:kilo|milli)?joules?){_BY}{_LENGTH}\s*(?:\^?\s*[({{]?\s*[-−–]\s*2|⁻²)"
                         rf"|(?:k|M|G)?(?:Pa|si){_BY}(?:(?:√|sqrt|root)\s*\(?{_LENGTH}\)?|{_LENGTH}\s*(?:\^?\(?\s*(?:0?\.5|1/2)|½|\^?½)))")
_OF_A_CRACK = re.compile(rf"\s*{_CRACK_UNIT}", re.I)
_UNIT_FIRST = re.compile(rf"(?:,\s*)?(?:\bin\s+|[(\[/]\s*)?(?<![a-z\d])({_UNIT}|{_CRACK_UNIT})\s*[)\]]?\s*,?(?=\s*(?:(?:is|are|was|were|of|=|:|≈|~|\|)\s*)?{_NUM})", re.I)  # "GIc (N/mm) 1.2", "GIc in N/mm: 1.2"
_ANY_UNIT = re.compile(r"[^\S\n]*-?[^\S\n]*(?:[a-zµ°%\"′″]|√)", re.I)
_NO_UNIT = re.compile(r"\s*(?:\Z|[,;:?!)&]|\.(?!\d)|(?:and|or|to|in|for|is|as|with|but|so|does|do|will|the)\b)", re.I)
_SIZE = {"n": 1.0, "newton": 1.0, "lb": 4.4482216, "lbf": 4.4482216, "pound": 4.4482216, "kip": 4448.2216}
_WIDE = {"mm": 1.0, "millimeter": 1.0, "millimetre": 1.0, "cm": 10.0, "m": 1000.0, "meter": 1000.0, "metre": 1000.0, "in": 25.4, "inch": 25.4, "inche": 25.4}
# In N/mm, or kJ/m² of a crack. A tough adhesive's energy is about 10, so a figure above that in a message with no word of a crack, a test or an adhesive is a load. A peel may
# be some tens, so where a test or an adhesive is spoken of beside it the figure is a load by its size only above 50. A ply broken across its fibres takes about 100, so with a
# word of a crack that has no figure of its own, only above 150. Below these it is asked, never decided.
_MOST, _MOST_TESTED, _MOST_NAMED = 10.0, 50.0, 150.0
# Most adhesives' and plies' energies are below this, and hardly a load is: here a verb of carrying does not settle it, "the joint takes 0.9 N/mm to open", only a word of a load does,
# or an energy that has its own figure beside it.
_LEAST = 5.0

_NOUN = r"(?:scarf|repair|joint|skin|panel|patch|laminate|parent|structure|part|lap|splice|doubler|straps?|plates?|bolts?|lug|fitting)"
_GOES = (rf"(?:\s*(?:\(|\)|=|:|≈|~|\||(?:(?:on|over|across|through|along)\s+(?:it|(?:the|this|that|our|each|every)\s+(?:\w+\s+)?{_NOUN}))|(?:per\s+(?:unit\s+)?(?:of\s+)?width|is|are|was|be|has\s+to\s+be|will\s+be|should\s+be|must\s+be|of|to|from|at|by|goes|going|up|down|becomes?|equals?|rises?|drops?|falls?|raised|increased|reduced|lowered|changed|set|now|still|again|"
         rf"instead|in\s+{_UNIT}|about|around|roughly|approximately|only|just|nearly|almost|say|with|in\s+(?:tension|compression))\b))*\s*")
_FIGURES = rf"(?:{_NUM}(?:\s*{_UNIT})?{_SEP})*\Z"
_SCARF = (r"(?:it|this|that|we|(?:(?:the|this|that|my|our|a)\s+)?(?:(?:flush|scarf|scarfed|bonded|bolted|patch|wing|fuselage|single|double|lap|outer|inner|middle|whole)\s+)*"
          rf"{_NOUN})(?![a-z])")
_THE_LOAD = re.compile(rf"\b(?:loads?|(?:load|loaded|loading)(?:\s+{_SCARF})?|(?:pull(?:s|ed|ing)?|push(?:es|ed|ing)?)(?:\s+{_SCARF})?|{_SCARF}\s+(?:(?:is|runs?|works?|sits?)\s+(?:now\s+)?(?:under|at)|(?:is\s+)?stressed)|peeled(?=\s+with\b)|(?:tension|compression)(?:\s+(?:flow|flux|resultant|level))?|forces?|line\s+load|N_?xx?|N(?=\s*=))\b{_GOES}{_FIGURES}", re.I)
_LOAD_IS = re.compile(rf"\b(?:loads?|loaded)(?:\s+(?:case|level|condition|step|intensit(?:y|ie))s?(?:\s+[a-z\d]{{1,3}})?)?\b{_GOES}{_FIGURES}", re.I)
# What carries a load is the scarf, and what is asked of it is whether it holds. "The film holds 1.4 N/mm" and "the tests came back at 0.7 N/mm" say neither.
_ASKED = (r"(?:carr(?:y|ies|ying)|react(?:s|ing)?|handles?|endures?|tolerates?|copes?\s+with|stands?|hold(?:s|ing)?(?:\s+up)?|tak(?:e|es|ing)|withstands?|surviv(?:e|es|ing)|bears?|sustains?|resists?|pass(?:es)?|transfers?|transmits?|supports?|sees?|works?|do|fails?|yields?|breaks?|cracks?|"
          r"ok(?:ay)?|safe|fine|good|elastic|strong\s+enough|enough)")
_LOAD_NEXT = re.compile(r"\s*(?:of\s+)?(?:(?:the|applied|design|limit|ultimate|steady|axial|membrane|line|running)\s+)*loads?\b", re.I)
_CARRIED = re.compile(rf"(?:(?<![a-z]){_SCARF}(?:\s+(?!and\b|but\b|or\b)[a-z]+)?(?:\s+(?:is|be|still|now|also|to|safely|stay|stays|remain|remains|just))*\s+{_ASKED}|\bappl(?:y|ied|ying))"
                      rf"(?:\s+(?:under|at|against|with|for|on))?{_GOES}{_FIGURES}", re.I)
# "At 5 N/mm, does it hold?"
_AT_FIRST = re.compile(rf"(?:\A|[.?!;])\s*(?:and\s+|so\s+)?(?:at|under|with|for)\s+{_FIGURES}", re.I)
_THEN_ASKED = re.compile(rf"\s*,?\s*(?:does|do|is|will|would|can|could)\s+{_SCARF}\s+(?:still\s+|stay\s+|be\s+)*{_ASKED}\b", re.I)
_LOAD_AFTER = re.compile(r"\s*(?:of\s+)?(?:(?:the|a|in|as|is|for|its|applied|design|limit|ultimate|steady|axial|membrane|line|running)\s+)*(?:loads?|loading|pull|push|tension|compression)\b(?!\s+(?:toughness|energy))", re.I)
# "G = 700 MPa" is a shear modulus, and no energy release rate.
_MODULUS = rf"(?:\s*(?:[=:(≈~]|at\b|of\b|is\b|was\b|about\b|around\b))*\s*(?:shear\s+modulus|(?:{_NUM}\s*[(\[]?)?\s*(?:[kMG]?Pa|[kM]?si|psi|N\s*/\s*mm\s*(?:²|\^?2))(?![a-z\d√])(?!\s*(?:√|sqrt)))"
# Words of a crack, of which a small figure beside a verb of carrying may be: "will it take 0.4 N/mm opening".
_CRACK = re.compile(rf"(?<![a-z\d])(?:{_NAME}|crack\w*|delaminat\w*|disbond\w*|debond\w*|peel(?:s|ed|ing)?(?!\s+stress)|opening|sliding|tearing|(?<!failure )(?<!buckling )mode|tough(?!ened|\s+(?:one|question|call|case|job|ask)\b)\w*|flaws?|unzip\w*|(?:inter|intra|trans)laminar\w*(?!\s+(?:shear\s+)?(?:stress|strength|modulus))|cohesive|j[\s-]integral|work\s+of\s+(?:fracture|separation|adhesion)|traction[\s-]+separation|dcb|adcb|[34]?enf|mmb|els|slb|senb|cls|wedge\s+tests?|climbing\s+drum|r[\s-]curves?|fracture\w*|(?-i:G_?(?:[fmnst]{{1,2}}c?|[FM][TC]))|(?<!modulus )(?-i:G)(?=\s*(?:[=(]|at\b|of\b|is\b|was\b))(?!{_MODULUS}))(?![a-z\d])", re.I)
_DAMAGE = re.compile(r"(?:crack\w*|disbond\w*|debond\w*|delaminat\w*|flaws?)(?!\s+(?:resistances?|growth|energ\w+|values?|toughness))(?![a-z])", re.I)
# "Mode" alone may be how a joint fails, "peel" alone a stress of its bond, an "opening" a hole and "cracked" the skin that is repaired and "tough" an adhesive, so beside a figure too large for an
# adhesive none of these says that a fracture energy is about.
_NOT_FRACTURE = re.compile(rf"mode(?!\s+{_WAY}\b|[\s-]+mix)|(?<!\bt-)(?<!\bt )(?<!drum )peel\w*(?!\s+(?:tests?|tough\w*|energ\w*|strengths?|resistances?))|opening|sliding|tearing|tough(?!ness)|(?:crack|disbond|debond|delaminat)ed\b", re.I)
# "Will the joint debond at 90 N/mm?", "At 90 N/mm, does the patch peel off?": what is asked is whether a load does it.
_OPENS = r"(?:debonds?|disbonds?|delaminates?|peels?(?:\s+off)?|cracks?|unzips?|opens?(?:\s+up)?|comes?\s+(?:apart|off))"
_IF_IT_OPENS = re.compile(rf"\b(?:does|do|will|would|can|could|is)\s+{_SCARF}\s+(?:start\s+to\s+|likely\s+to\s+|going\s+to\s+|just\s+|still\s+)*{_OPENS}\s+(?:at|under|with|for|by){_GOES}{_FIGURES}", re.I)
_THEN_OPENS = re.compile(rf"\s*,?\s*(?:does|do|will|would|can|could|is)\s+{_SCARF}\s+(?:start\s+to\s+|likely\s+to\s+|going\s+to\s+|just\s+|still\s+)*{_OPENS}\b", re.I)

# An energy said to have no figure waits for none: "the toughness is not known", "no toughness data". Several, "fracture energies", may be a list's heading and always wait.
_NONE_BEFORE = re.compile(r"\b(?:no|without|lack\w*|missing|unknown)\s+(?:[a-z]+\s+){0,2}\Z", re.I)
_NONE_BEHIND = re.compile(r"\s*(?:[:=]\s*)?(?:[a-z]+\s+){0,2}(?:not\s+(?:yet\s+)?(?:known|given|available|measured|stated)|unknown|unavailable|missing|n/a|tbd)\b", re.I)
# Words of a test or of the adhesive alone, whose figure a small one may be too: "data sheet has the film at 1.4 N/mm".
_TESTED = re.compile(r"\b(?:tests?|tested|testing|coupons?|specimens?|samples?|lab|laboratory|measur\w+|data\s*sheets?|datasheets?|suppliers?|vendors?|manufacturers?|toughened|films?|adhesives?|glues?|resins?|epox\w+|pastes?|"
                     r"plateaus?|averag\w+|c[ao]mes?\s+(?:back|out|in)|results?|readings?)\b", re.I)
_MISTAKE = re.compile(r"(?-i:\b[Ee]rr\b)[\s,.:-]*\Z")
_SENTENCE = re.compile(r"[?!;]|\.(?!\d)")
_TERM = r"(?:(?:a|the|an|our)\s+)?(?:(?P<load>(?:applied\s+)?loads?)|(?P<energy>fracture\s+energ(?:y|ies)))"
_SETTLED = re.compile(rf"(?:is|are)\s+{_TERM}(?=\s*(?:[.,;!]|\Z))", re.I)
_BEFORE_IT = re.compile(rf"(?<![\w.,/^#]){_NUM}{_LISTED}\s*\Z", re.I)


class Figure(NamedTuple):
    start: int
    stop: int
    value: float
    unit: str
    of: str  # "energy", "load", "either", or "" for a figure of something else

    @property
    def said(self) -> str:
        return f"{self.value:g} {self.unit}".strip()


def _value(written: str) -> float | None:
    text = written.strip().lower().replace("−", "-")
    scale = 1.0
    if power := re.search(r"\s*[x×*·]\s*10\s*(?:(?:\^|\*\*)\s*([-+]?\d+)|([⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))\Z", text):
        scale = 10.0 ** int((power[1] or power[2]).translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")).replace(" ", ""))
        text = text[:power.start()]
    if part := re.fullmatch(r"(\d+)\s*/\s*(\d+)", text):
        return float(part[1]) / float(part[2]) if float(part[2]) else None
    text = text.replace(",", "") if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", text) and not text.startswith("0,") else text.replace(",", ".")
    return float(text) * scale


def _in_n_per_mm(value: float, unit: str) -> float:
    force, width = (part.strip().lower() for part in re.split(r"/|\bper\b", unit, maxsplit=1, flags=re.I))
    whole = {name.rstrip("s"): size for name, size in _SIZE.items()}
    size = next((times * whole[bare] for times, bare in ((1.0, force.rstrip("s")), (1e3 if force[0] == "k" else 1e6, force[1:].rstrip("s"))) if bare in whole), 1.0)
    return value * size / _WIDE.get(width if width in _WIDE else width.rstrip("s"), 1.0)


def _near(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-9 * max(abs(a), abs(b))


# An area energy's unit that heads a list, "ply energies (J/m2): longitudinal 91600": in J/m² its figures are as large as loads, so their size says nothing.
_AREA_UNIT = re.compile(rf"(?<![a-z\d]){_CRACK_UNIT}", re.I)
_NUMBER_BEHIND = re.compile(rf"{_NUM}[^\S\n]*[(\[]?[^\S\n]*\Z", re.I)
_ANY_WIDTH = re.compile(rf"(?<![a-z\d]){_UNIT}", re.I)


def _headed(text: str, unit: str) -> bool:
    """Whether a unit that is an energy's, or a load's of another size than `unit`, heads numbers of the message, with none right before it."""
    size = _in_n_per_mm(1.0, unit) if _WIDTH_UNIT.fullmatch(unit.strip()) else 0.0
    return any(not _NUMBER_BEHIND.search(text[max(0, w.start() - 40):w.start()]) for w in _AREA_UNIT.finditer(text)) \
        or any(not _near(_in_n_per_mm(1.0, w[0]), size) and not _NUMBER_BEHIND.search(text[max(0, w.start() - 40):w.start()]) for w in _ANY_WIDTH.finditer(text))


def _stop(number: re.Match[str]) -> int:
    """Where a number ends, without the full stop of its sentence: "Load (N/mm): 45. Toughness ..."."""
    return number.end() - number[0].endswith(".")


def _units_first(text: str) -> tuple[str, dict[int, str]]:
    """The text with each unit that stands before its number blanked, so that what names the number stands beside it, and the unit of each such number."""
    first: dict[int, str] = {}
    for m in list(_UNIT_FIRST.finditer(text)):
        number = _FIGURE.search(text, m.end())
        if number is None or _NUMBER_BEHIND.search(text[max(0, m.start() - 40):m.start()]) or _WIDTH_UNIT.match(text, _stop(number)) or _ANY_UNIT.match(text, _stop(number)) and not _NO_UNIT.match(text, _stop(number)):
            continue
        first[number.start()] = m[1].strip()
        text = text[:m.start()] + " " * (m.end() - m.start()) + text[m.end():]
    return text, first


def _settled(text: str) -> dict[float | None, str]:
    """The figures the engineer's answer settles, "268 N/mm is the load". The last word on one stands."""
    settled: dict[float | None, str] = {}
    for m in _SETTLED.finditer(text):
        said = text[max(0, m.start() - 200):m.start()]
        for one in _FIGURE.finditer(said, at.start()) if (at := _BEFORE_IT.search(said)) else ():
            settled[_value(one[0])] = "load" if m["load"] else "energy"
    return settled


_LEADS_TO = re.compile(rf"[\s-]+(?:(?:{_WAY}|[a-z]+)[\s-]+){{0,3}}?(?={_NAME}(?![a-z\d]))", re.I)
_OF_THE_MODE = re.compile(rf"\s+{_WAY}\s*(?:(?:is|was|=|:|of|at)\s*)?{_NUM}", re.I)


def _met(text: str, w: re.Match[str], places: list[int], energies: set[int]) -> bool:
    """Whether a figure given to an energy is this word's: the one behind it, or the one it stands right behind. The words before a name, "interlaminar fracture toughness", have
    the name's own."""
    if (leads := _LEADS_TO.match(text, w.end())) and (name := _CRACK.match(text, leads.end())):
        return _met(text, name, places, energies)
    if w[0].lower() == "mode" and _OF_THE_MODE.match(text, w.end()):
        return True
    k = bisect_right(places, w.start())
    if k and places[k - 1] in energies and w.start() <= places[k - 1] + 60:
        return True
    return any(at in energies and _GIVEN.match(text[w.end():at]) for at in places[k:k + 8] if w.end() <= at <= w.end() + 200)


def _opened(before: str, text: str, stop: int) -> bool:
    """Whether what is asked of a figure is that it opens the joint, before it or behind."""
    return bool(_IF_IT_OPENS.search(before) or _AT_FIRST.search(before) and _THEN_OPENS.match(text, stop))


def figures(text: str) -> list[Figure]:
    """Every figure of a text that may be a load per width or an energy, with whose it is."""
    written = text
    text, first = _units_first(text)
    given, names = energy_figures(text), _names_in(text)
    settled = _settled(text)

    def named(start: int) -> bool:
        name = max((name for name in names if name[1] <= start), default=None)
        return name is not None and start - name[1] <= 120 and bool(_GIVEN.match(text[name[1]:start]))

    seen = list(_FIGURE.finditer(text))
    energies = {m.start() for m in seen if _OF_A_CRACK.match(text, m.end()) or any(a <= m.start() < b for a, b in given) or named(m.start())}
    # Each sentence is looked at once, so that a long message is too.
    breaks = [m.span() for m in _SENTENCE.finditer(text)]
    opening = [0, *(stop for _, stop in breaks)]
    closing = [*(start for start, _ in breaks), len(text)]

    def sentence(at: int) -> int:
        return bisect_right(opening, at) - 1

    places = [m.start() for m in seen]
    figured = {sentence(m.start()) for m in seen if _WIDTH_UNIT.match(text, m.end()) or _OF_A_CRACK.match(text, m.end())}

    unmet = [w for w in _CRACK.finditer(text) if not _met(text, w, places, energies) and _waits(text, w)]  # a name with no figure of its own may be any figure's
    unmet_in: dict[int, list[int]] = {}
    for w in unmet:
        unmet_in.setdefault(sentence(w.start()), []).append(w.start())
    # but not that of a sentence which has a figure of its own: "Pull it with 5 N/mm. The toughness is also 5 N/mm"
    loose = any(n not in figured for n in unmet_in) or any(_NAMES.fullmatch(w[0]) and w[0].lower().endswith("es") for w in unmet)
    # "the cracked skin" names no energy, "the DCB result" does
    naming = [w for w in unmet if not _DAMAGE.match(text, w.start()) and not _NOT_FRACTURE.match(text, w.start())]
    size_named, naming_in = bool(naming), {sentence(w.start()) for w in naming}
    loose_named = any(n not in figured for n in naming_in) or any(w[0].lower().endswith("es") for w in naming)
    tests: dict[int, bool] = {}
    headed: dict[str, bool] = {}

    # From the last figure to the first, so that a long list is read once: the unit a list ends with is that of each figure in it, and where the list ends.
    units: dict[int, str] = {}
    ends: dict[int, int] = {}
    for k in range(len(seen) - 1, -1, -1):
        at, stop = seen[k].span()
        own = _WIDTH_UNIT.match(text, stop)
        end = own.end() if own else stop
        after = seen[k + 1].start() if k + 1 < len(seen) else None
        joined = after is not None and after - end <= 20 and _BETWEEN.fullmatch(text, end, after) is not None
        ends[at] = ends[after] if joined and after is not None else end
        if own:
            units[at] = own[1]
        elif joined and after in units:
            units[at] = units[after]
    for k, m in enumerate(seen):  # a unit written before a list is that of each figure in it
        at = m.start()
        if at in first or k and seen[k - 1].start() in first and at not in units and _BETWEEN.fullmatch(text, seen[k - 1].end(), at):
            first.setdefault(at, first.get(at) or first[seen[k - 1].start()])
            units.setdefault(at, first[at])

    out: list[Figure] = []
    for m in seen:
        start, stop = m.span()
        value = _value(m[0])
        if value is None:
            continue
        if crack := _OF_A_CRACK.match(text, stop):
            out.append(Figure(start, crack.end(), value, crack[0].strip(), "energy"))
            continue
        unit = _WIDTH_UNIT.match(text, stop)
        of_list = units.get(start)
        if of_list and _OF_A_CRACK.fullmatch(of_list):
            out.append(Figure(start, stop, value, of_list, "energy"))
            continue
        if not of_list:
            if named(start) and (_NO_UNIT.match(text, _stop(m)) or not _ANY_UNIT.match(text, stop)):
                out.append(Figure(start, stop, value, "", "energy"))
            continue
        end = unit.end() if unit else stop
        size, before = _in_n_per_mm(value, of_list), text[max(0, start - 200):start]
        behind = ends[start]
        # "the load is 2 N/mm" says so itself, unless its own sentence opens with an energy: "the energy release rate at the load is 0.4 N/mm"; any looser word only where no
        # word of a crack is left that the figure may be of
        n = sentence(start)
        near = loose or n in unmet_in
        if n not in tests:
            tests[n] = _TESTED.search(text, opening[n], closing[n]) is not None
        tested = tests[n]
        pulled = bool(_THE_LOAD.search(before) or _LOAD_AFTER.match(text, behind) or _LOAD_AFTER.match(text, end))
        said_so = bool(pulled or (size >= _LEAST or energies) and (_CARRIED.search(before) or _AT_FIRST.search(before) and _THEN_ASKED.match(text, end)))
        called = _LOAD_IS.search(before)  # not where an energy is said at the load, "the energy release rate at the load is 0.4 N/mm"
        load = bool(called) and not any(at < start and not re.search(r"[,;:(\n]", text[at:max(0, start - 200) + called.start()]) for at in unmet_in.get(n, ())) \
            or n not in unmet_in and bool(_LOAD_NEXT.match(text, end)) \
            or size > _MOST and not loose_named and n not in naming_in and (pulled or said_so and not tested) \
            or said_so and (not near and not tested or size > _MOST_TESTED and not size_named) \
            or size >= _LEAST and _opened(before, text, end)
        most = _MOST_NAMED if size_named else _MOST_TESTED if near else _MOST_TESTED if tested else _MOST
        energy = start in energies
        if value in settled:
            of = settled[value]
        elif energy and size > _MOST_TESTED and (not named(start) or _MISTAKE.search(before)):
            of = "load" if load else "either"  # "check 250 N/mm for cracking", "Err, 300 N/mm": far above an energy, and no name gives it to one
        elif energy and named(start):
            of = "energy"
        elif energy:
            of = "energy" if not load else "load" if size > most else "either"
        else:
            of = "load" if load or size > most else "either"
        if of == "load" and not unit and start not in first and value not in settled and not _LOAD_IS.search(before):  # its unit is the next number's: "(J/m2) at a pull of 92, 500 N/mm load"
            if of_list not in headed:
                headed[of_list] = _headed(written, of_list)
            of = "either" if headed[of_list] else of
        out.append(Figure(start, end, value, of_list.strip(), of))
    return out


def _same_unit(figure: Figure, unit: str) -> bool:
    """Whether a figure is written in the size of unit a plan gives it: "2 kip/in" is not the message's "2 lb/in"."""
    return not (_WIDTH_UNIT.fullmatch(figure.unit) and _WIDTH_UNIT.fullmatch(unit)) or _near(_in_n_per_mm(1.0, figure.unit), _in_n_per_mm(1.0, unit))


# What a load's own unit is where it is no force on a width: "a force of 500 N", "a stress of 120 MPa".
_FORCE_OR_STRESS = re.compile(r"\s*(?:(?:[kM]?N|(?:kilo)?newtons?|lbf?s?|pounds?|kips?)(?![\w·*])(?!\s*(?:/|per\b|[-·*]))|(?:[kMG]?Pa|[kM]?si|psi)(?![\w√])(?!\s*(?:√|sqrt|[·*])))", re.I)


def _waits(text: str, w: re.Match[str]) -> bool:
    """Whether a word of a crack may be that of a figure written elsewhere: not where the message says there is none."""
    return bool(re.search(r"[^s]s\Z", w[0], re.I)) or not (_NONE_BEFORE.search(text[max(0, w.start() - 40):w.start()]) or _NONE_BEHIND.match(text, w.end()))


def _with_no_unit(written: str, unit: str, sentence: str) -> Figure | None:
    """A load per width of a plan whose number the message writes with no unit that is read there: "GIc (N/mm), RT:
    1.2". It may be the energy, however it is joined to it, so it is asked of. Not where a word of a load or a load's own unit stands beside it (only "load"
    itself where an energy waits for its figure: "fracture energies (kJ/m2): fibre tension 92"), or where it is larger than an
    energy is."""
    value = _value(m[0]) if (m := _FIGURE.fullmatch(written.lstrip("-+−= ").strip())) else None
    if value is None or not (_WIDTH_UNIT.fullmatch(unit.strip()) or _OF_A_CRACK.fullmatch(unit.strip())):
        return None
    size = _in_n_per_mm(value, unit) if _WIDTH_UNIT.fullmatch(unit.strip()) else 0.0
    waiting = any(_waits(sentence, w) for w in _CRACK.finditer(sentence))
    heads = _headed(sentence, unit)
    waiting = waiting or heads
    if not heads and size > (_MOST_NAMED if waiting else _MOST_TESTED if _TESTED.search(sentence) else _MOST):
        return None
    for m in _FIGURE.finditer(sentence):
        if (at := _value(m[0])) is not None and _near(at, value) and (_FORCE_OR_STRESS.match(sentence, m.end()) or (_LOAD_IS if waiting or size <= _MOST and _TESTED.search(sentence) else _THE_LOAD).search(sentence[max(0, m.start() - 200):m.start()])):
            return None
    return Figure(0, 0, value, unit.strip(), "either")


# Where a message speaks of fracture, a number is a load only by what stands on the number itself (ADR-0243 amendment 13).
_A_CRACK_IN_IT = re.compile(r"(?:cracks?|flaws?|disbonds?|delaminations?)\s+(?:in|at|near|around|on|under|from|through)\s+(?:the|a|an|its|each|one|our)\b", re.I)
# What calls the number itself the load, whatever else the message says. "Tension 92 N/mm" does not: across the fibres of a ply that is an energy.
_FLOW = re.compile(r"(?:\b(?:(?:load|shear|tension|compression|force)\s+(?:flow|flux|resultant)(?:\s+[qN])?|(?:design|limit|ultimate|applied|axial|remote|far[\s-]field|service|working)(?:\s+(?:tension|compression|shear|pull|push|force))?|"
                   rf"(?:forces?|tension|compression)\s+per\s+(?:unit\s+)?(?:of\s+)?width|N_?(?:xx?|yy?|xy))\b|\b(?-i:[NPqT])(?=\s*[=:])){_GOES}{_FIGURES}", re.I)
_APPLIED = re.compile(r"\b(?:appl(?:y|ied|ying)|pull(?:ed|s)?(?:\s+(?:it|the)(?:\s+[a-z]+)?)?(?:\s+(?:with|at))?)\s*\Z", re.I)
_ON_IT = re.compile(r"\s*(?:is\s+|are\s+)?(?:applied|(?:on|along|across|into|through)\s+(?:the|each|every)\s+(?:skin|joint|scarf|repair|lap|splice|laminate|panel|plates?|patch|doubler|straps?|bolts?))\b", re.I)
_IS_IT_SAFE = re.compile(r"\s*(?:be\s+)?(?:still\s+)?(?:safe|ok(?:ay)?|fine|too\s+(?:much|high)|acceptable|allowed|possible)\b", re.I)
# "What is the peak stress at 90 N/mm?": what a load does is asked of a load.
_ASKED_AT = re.compile(rf"(?:\A|[.?!;,:]\s*)(?:and\s+|so\s+|then\s+)?(?:what|how|where|which|when|does|do|is|are|will|would|can|could|check|find|give|show|tell|work\s+out|calculate)\b(?:(?!{_NAME})[^.?!;])*\b(?:at|under)\s+{_FIGURES}", re.I)
_HAS_IT = re.compile(r"\b(?:ha(?:s|ve|d|ving)|g[ai]ves?|shows?|shown|showed|means?|meaning|equals?|corresponds?|needs?|takes?|took|requires?|costs?|absorb\w*|dissipat\w*|releas\w*|quot\w+|lists?|listed|report\w*|energ\w*)\b[^,.;]{0,30}\Z", re.I)
_COMPARED = re.compile(rf"\bcompar\w+{_GOES}{_FIGURES}", re.I)
# Words of a ply or of a table of its values, beside which a tension is a direction.
_VALUES = re.compile(r"\bacross\s+(?:the\s+|its\s+)?fib(?:re|er)s\b|\b(?:damage|film|ply|lamina|adhesive)\s+(?:cards?|data|evolution|values?)\b|\bfailure\s+modes?\s*[:=]", re.I)
_OF_A_PLY = re.compile(rf"{_VALUES.pattern}|(?<!carbon )(?<!glass )(?<!aramid )\bfib(?:re|er)s?\b(?!\s+(?:volume|reinforced))|\bmatrix\b|\b(?:longitudinal|transverse)\b(?!\s+(?:modulus|stiffness|strength))|\benergies\b", re.I)


class _Loads:
    """Which numbers of a message that speaks of fracture are its load. A load's unit stands right behind the number or heads it, and up to 150 N/mm, as large as an energy is, the
    words call that number the load too. A number that takes its unit from a list must be called one at any size: "mode I 268, 500 N/mm applied"."""

    def __init__(self, message: str, found: list[Figure]) -> None:
        self.message = message
        self.text, self.first = _units_first(message)
        self.settled = _settled(self.text)
        words = [w for w in _CRACK.finditer(message) if not _NOT_FRACTURE.match(message, w.start())]
        self.speaks = bool(words or _AREA_UNIT.search(message) or _VALUES.search(message))
        # "Where does cracking start?" is asked of any joint: a crack alone speaks of the numbers in its own sentence, "the crack takes 92 N/mm", and of no other.
        only_cracks = words and all(_DAMAGE.match(message, w.start()) for w in words) and not _AREA_UNIT.search(message) and not _VALUES.search(message)
        self.about = [(last_end(_SENTENCE, message, w.start()), next_start(_SENTENCE, message, w.end())) for w in words] if only_cracks else [(0, len(message))]
        places, energies = [m.start() for m in _FIGURE.finditer(message)], {f.start for f in found if f.of == "energy"}
        self.found = found
        self.both_ways = bool(re.search(r"\btensi\w+", message, re.I) and re.search(r"\bcompressi\w+", message, re.I))  # "tension 92 N/mm, compression 79 N/mm" are a ply's
        # A tension is the load too where each energy has its own figure, or none at all, and no ply is spoken of.
        self.plain = not _OF_A_PLY.search(message) and all(_A_CRACK_IN_IT.match(message, w.start()) or not _waits(message, w) or _met(message, w, places, energies) for w in words)

    def left_over(self, number: re.Match[str]) -> bool:
        """Whether this is the one figure per width that is no energy's in a message whose every energy has its own: "The toughness is 1.9 N/mm. Try 140 N/mm." Not one that its own
        words say a part has or a test gave, "the plates have 90 N/mm", nor one as small as an adhesive's energy."""
        others = {f.value for f in self.found if f.of != "energy" and _WIDTH_UNIT.fullmatch(f.unit)}
        clause = re.split(r"[.;:,\n|()](?!\d)", self.text[:number.start()])[-1]
        behind = re.split(r"[.;:,\n|()?!](?!\d)", self.text[number.end():], maxsplit=1)[0]
        return self.plain and others == {_value(number[0])} and not any(_CRACK.search(words) or _TESTED.search(words) for words in (clause, behind)) and not _HAS_IT.search(clause)

    def called(self, number: re.Match[str]) -> bool:
        text, stop = self.text, number.end()
        if unit := _WIDTH_UNIT.match(text, stop):
            stop = unit.end()
        before = text[max(0, number.start() - 200):number.start()]
        if self.plain and not self.both_ways and (_THE_LOAD.search(before) or _LOAD_AFTER.match(text, stop)):
            return True
        if re.search(r"\b(?:is|are|will|would)\s*\Z", before, re.I) and _IS_IT_SAFE.match(text, stop):
            return True
        return bool(_LOAD_IS.search(before) or _FLOW.search(before) or _CARRIED.search(before) or _APPLIED.search(before) or _LOAD_NEXT.match(text, stop) or _ON_IT.match(text, stop)
                    or _opened(before, text, stop) or _ASKED_AT.search(before)
                    or _AT_FIRST.search(before) and _THEN_ASKED.match(text, stop))

    def stands(self, number: re.Match[str]) -> bool:
        """Whether this number, as the message writes it, is plainly a load."""
        value = _value(number[0]) or 0.0
        if self.settled.get(value) == "load" or _FORCE_OR_STRESS.match(self.message, number.end()):
            return True
        own = m[1] if (m := _WIDTH_UNIT.match(self.message, number.end())) else self.first.get(number.start(), "")
        if _WIDTH_UNIT.fullmatch(own):
            size = _in_n_per_mm(value, own)
            return size > _MOST_NAMED or self.called(number) or size > _MOST and self.left_over(number)
        before = self.text[max(0, number.start() - 200):number.start()]
        listed = bool(re.match(rf"{_SEP}{_NUM}(?:{_SEP}{_NUM})*\s*{_UNIT}", self.text[_stop(number):], re.I))
        return listed and (self.called(number) or bool(_COMPARED.search(before)))

    def doubt(self, amounts: list[float], unit: str) -> Figure | None:
        """The number of a plan's load that the message writes and that is plainly a load nowhere, or None. A working is one where any of its numbers is."""
        written = [m for m in _FIGURE.finditer(self.message) if (at := _value(m[0])) is not None and any(_near(at, amount) for amount in amounts)]
        if not written or any(self.stands(m) or not any(a <= m.start() < b for a, b in self.about) for m in written):
            return None
        doubted = next((m for m in written if _WIDTH_UNIT.match(self.message, m.end()) or _NO_UNIT.match(self.message, _stop(m)) or not _ANY_UNIT.match(self.message, m.end())), None)
        if doubted is None:  # each has a unit that is neither a load's nor read here, "a strip 25 mm wide"
            return None
        own = _WIDTH_UNIT.match(self.message, doubted.end())
        return Figure(doubted.start(), doubted.end(), _value(doubted[0]) or 0.0, own[1].strip() if own else unit.strip(), "either")


def taken_for_a_load(values: Iterable[tuple[str, bool, str]], sentence: str) -> tuple[list[Figure], list[Figure]]:
    """Of the numbers a plan states as a load, those the words give to an energy, and those the words do not settle. Each comes as the plan writes it, with whether it is a
    working, whose numbers are then each looked at, and its unit. A number the message writes twice, once as the load, is the load."""
    found = figures(sentence)
    loads = _Loads(sentence, found)
    energies: list[Figure] = []
    unsettled: list[Figure] = []
    for written, working, unit in values:
        amounts = [abs(value) for m in _FIGURE.finditer(re.sub(r"[-+=()*×·−]", " ", written) if working else written.lstrip("-+−= ")) if (value := _value(m[0])) is not None]
        flat = [f for amount in amounts for f in found if _near(f.value, amount)]
        doubted = loads.doubt(amounts, unit) if loads.speaks else None
        if not flat:
            if one := _with_no_unit(written, unit, sentence) or doubted:
                unsettled += [one] if one not in unsettled else []
            continue
        flat = [f for f in flat if _same_unit(f, unit.strip())] or flat
        if any(f.of == "load" for f in flat):
            unsettled += [doubted] if doubted and doubted not in unsettled else []
            continue
        for into, kind in ((unsettled, "either"), (energies, "energy")):
            if one := next((f for f in flat if f.of == kind), None):
                into += [one] if one not in into else []
                break
    return energies, unsettled


def energies_said(sentence: str) -> list[Figure]:
    """Every figure the message gives to an energy, once for each value it writes."""
    out: list[Figure] = []
    for figure in figures(sentence):
        if figure.of == "energy" and not any(_near(figure.value, f.value) for f in out):
            out.append(figure)
    return out


# An energy's name with the words that stand before it, and a crack's test: what it is of is a part the joint has, and no material's name (ADR-0184 amendment 63).
_ENERGY_WORDS = re.compile(rf"(?<![a-z\d])(?:(?:(?:critical|strain|total|released|cohesive|interlaminar|delamination|fracture|crack(?:ing)?|peel|shear|opening|sliding|mode\s+{_WAY})[\s-]+)*{_NAME}|mode\s+{_WAY}|interlaminar|fracture|"
                           rf"adcb|dcb|[34]?enf|mmb|els|slb|r[\s-]curve)(?![a-z\d])(?:\s*(?:is|was|are|of|at|=|:)?\s*{_NUM}(?!\s*-?[a-z]))?", re.I)
_PIECE = re.compile(r"[?!;,:()\n]|\.(?!\d)")
# Words that say what an energy is of and where it is from. A piece of a message that holds an energy and else only these names no other material.
_BESIDE_IT = frozenset("""a an the our its their this that it we i us my is are was were be has have had with of for in at on from by per to as and or about around roughly only
    value values figure figures number numbers data sheet datasheet supplier's supplier handbook test tests tested testing coupon coupons specimen specimens lab result results measured measurement gave gives given give shows shown says said reads read
    adhesive adhesives adhesive's glue glue's film film's paste paste's resin resin's bond bond's bondline interface matrix laminate laminate's laminates skin skin's plate plate's plates plates' patch patch's strap straps doubler adherend adherend's adherends ply plies joint joint's
    each both n mm m in lb kn j kj n/mm n/m kn/m lb/in j/m2 kj/m2""".split())


@lru_cache(maxsize=256)
def words_of_energies(text: str) -> tuple[Span, ...]:
    """Where a message speaks of a fracture energy and nothing else: the energy's name, its figure, and the rest of a piece that only says what it is of. "The laminate's GIc is 280 J/m2"
    is all of it such words; in "FM 300 with GIc 1.3 N/mm" the film's name is not."""
    spans = [m.span() for m in (*_ENERGY_WORDS.finditer(text), *_GF.finditer(text))]
    if not spans and not _AREA_UNIT.search(text):
        return ()
    spans += [(f.start, f.stop) for f in figures(text) if f.of == "energy" or f.of == "either" and any(0 <= f.start - b < 60 for _, b in spans)]
    edges = [0, *(edge for m in _PIECE.finditer(text) for edge in m.span()), len(text)]
    for start, stop in zip(edges[::2], edges[1::2], strict=True):
        within = [(a, b) for a, b in spans if a < stop and start < b]
        words = [m for m in re.finditer(r"[A-Za-z][\w/'’]*", text[start:stop]) if not any(a <= start + m.start() < b for a, b in within)]
        if within and all(m[0].lower().replace("’", "'") in _BESIDE_IT for m in words):
            spans.append((start, stop))
    return tuple(spans)


def without_energies(text: str) -> str:
    """The message with a space for each letter of `words_of_energies`, so that every other word stands where it stood."""
    for start, stop in words_of_energies(text):
        text = text[:start] + " " * (stop - start) + text[stop:]
    return text


__all__ = ["Figure", "energies_said", "energy_figures", "figures", "taken_for_a_load", "without_energies", "words_of_energies"]
