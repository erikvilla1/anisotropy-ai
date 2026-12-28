"""Whether a plate's load stands in words of a known plain form, step by step (ADR-0101 amendment 20).

`plain_reason` finds the part of the message that names the step's own region, holds the number to the unit written there, and takes the load only
where every word around it is one this knows. A word it does not know, a length, a "per" or a "/" left beside a total, or a part of the edge, is a
reason to ask: nothing has to be on a list of bad words to be caught. The page's reader (lib/load-units.ts) asks by the same rule of a load per length."""

from __future__ import annotations

import re
from decimal import Decimal
from functools import lru_cache
from typing import NamedTuple

from .message_text import REACH, ends_at
from .proposals import _NUMBER, number_of
from .units_kept import _LENGTH, _LINE, _STRESS, Unit, _tidy, _unit_beside, places, read_unit

_SIDE = r"(?:left|right|top|bottom|upper|lower)"
_JOIN = r"(?:\s*,\s*(?:and\s+)?|\s+(?:and|or)\s+|\s*[&+/]\s*)"
_SIDES = rf"{_SIDE}(?:{_JOIN}(?:the\s+)?{_SIDE})*"
_EDGE = rf"(?:the\s+|its\s+)?(?P<sides>{_SIDES})(?:[- ]hand)?\s+(?P<what>edge|side|end|tab)(?:s|'s)?\b(?:\s+of\s+(?:the|a|this)\s+(?:plate|panel|laminate|specimen|coupon))?"
_EDGES = re.compile(rf"\b{_EDGE}|\bedge-(?P<name>left|right|top|bottom)\b|\btab-(?P<tab>top|bottom)\b", re.I)
_ALL_EDGES = re.compile(r"\b(?:all|every|each|four)\s+(?:(?:of\s+)?the\s+)?(?:four\s+|4\s+|outer\s+)?(?:edges?|sides?)\b|\bperimeter\b", re.I)
_LOOSE = re.compile(rf"\b(?:the|and|pull|push|load)\s+(?P<side>{_SIDE})\s+(?=with\b|by\b|carries\b|takes\b|sees\b|has\b)", re.I)
_STOP = re.compile(r"\n+|\.(?=\s+[\"'(\[]?[A-Z\d]|\s*$)|(?<!\blb)(?<!\blbs)(?<!\blbf)(?<!\bin)(?<!/in)(?<!\bft)(?<!\bapprox)(?<!\be\.g)(?<!\bi\.e)\.(?=\s)")
_SENTENCE = re.compile(r"[;!?]")
_CUT = re.compile(rf",(?!\d)(?!\s*(?:and\s+)?(?:the\s+)?{_SIDES}\s+(?:edges|sides|ends|tabs)\b)|\band\b(?!\s+(?:the\s+)?{_SIDE}\s+(?:edges|sides|ends|tabs)\b)|\b(?:then|while|whereas|where|but)\b", re.I)


class _Piece(NamedTuple):
    start: int
    end: int
    sentence: int


def _told(text: str) -> str:
    """The message as `units_kept` reads it, each sentence's end kept as a ";", for that reading drops the stops."""
    return _tidy(_STOP.sub(" ; ", text))


def _pieces(text: str) -> list[_Piece]:
    """The message cut at its sentences, and each at its commas and its "and", but not between the sides of one phrase ("the left and right edges")."""
    out: list[_Piece] = []
    stops = [*(m.span() for m in _SENTENCE.finditer(text)), (len(text), len(text))]
    start = 0
    for number, (stop, after) in enumerate(stops):
        at = start
        for cut in _CUT.finditer(text, start, stop):
            out.append(_Piece(at, cut.start(), number))
            at = cut.end()
        out.append(_Piece(at, stop, number))
        start = after
    return [p for p in out if text[p.start:p.end].strip()]


def _names(words: str) -> set[str]:
    """The regions a piece names, as the plate names them."""
    found: set[str] = set()
    for m in _EDGES.finditer(words):
        kind = "Tab" if m["tab"] or (m["what"] or "").lower() == "tab" else "Edge"
        for side in re.findall(_SIDE, m["sides"] or m["name"] or m["tab"], re.I):
            found.add(f"{kind}-{ {'upper': 'Top', 'lower': 'Bottom'}.get(side.lower(), side.capitalize())}")
    found |= {f"Edge-{ {'upper': 'Top', 'lower': 'Bottom'}.get(m['side'].lower(), m['side'].capitalize())}" for m in _LOOSE.finditer(words)}
    if _ALL_EDGES.search(words):
        found |= {"Edge-Left", "Edge-Right", "Edge-Top", "Edge-Bottom"}
    if re.search(r"\bholes?\b", words, re.I):
        found.add("Hole")
    if re.search(r"\b(?:face|surface)\b", words, re.I):
        found.add("Face")
    return found


def _list(words: str) -> frozenset[str]:
    return frozenset(words.split())


# What an engineer says of a load that leaves it one force over the whole of its region. Words of a place on the edge, of a change along it and of
# a load's density are not here, and neither is any word nobody has thought of: those are asked about.
_KNOWN = _list(
    # the region, the load and what is done with it
    "edge edges side sides end ends tab tabs hole holes face surface plate panel laminate coupon specimen part perimeter boundary whole entire full straight region "
    "load loads loading loaded force forces pull pulls pulled pulling push pushes pushed pushing press presses pressed pressing tension tensile tensioned tensioning compression compressive compress compressed "
    "compresses stretch stretched shear bearing thrust squeeze squeezed action reaction "
    "apply applies applied applying add added adding put puts set sets make makes made give gives given use uses used using impose imposed exert exerted introduce introduced change increase increased reduce reduced replace place placed "
    "act acts acting subject subjected subjecting withstand withstands resist resists support supports experience experiences undergo undergoes work works carry carries carried carrying take takes taking taken see sees feel feels bear bears receive receives transfer transferred transmit transmitted goes go going is are was be been being has have had "
    "get gets gotten should must will shall can needs need want would like let lets let's keep kept hold held please "
    # small words and directions
    "a an the this that these those its it their them they i we you my our your there here now so if as at by for from in into inward inwards inside of off on onto out outward outwards outside to toward towards up upward upwards down downward downwards "
    "with without and or but not no nothing else both each every one two three four apiece respectively together altogether all along across over through via against about around away because also just only only same other another opposite equal equally "
    "which when while until till before after during since once twice then first next again already still "
    "x y z s cf cf1 cf2 cf3 fx fy fz direction directions sense senses axis axes way ways plane inplane normal perpendicular parallel horizontal horizontally vertical vertically longitudinal longitudinally transverse transversely lateral laterally "
    "axial axially uniaxial uniaxially biaxial biaxially edgewise lengthwise widthwise rightward rightwards leftward leftwards positive negative plus minus pure direct simple plain straight "
    # how it is spread and how big it is
    "even evenly uniform uniformly distributed distribution spread shared constant constantly everywhere total totals totalling overall sum resultant gross net nominal nominally approximately approx roughly ish exactly exact precisely say "
    "design working rated allowable limit ultimate proof service factored unfactored test tested maximum max minimum min peak dead live point concentrated membrane preload clamp equivalent equivalently equal equals equalling value magnitude amount worth size "
    "required specified measured drawn shown given estimated calculated known stated remote remotely far-field farfield field external externally applied weight mechanical "
    # its time, its pace and its source
    "static statically quasi quasi-static quasi-statically steady steadily slow slowly gently gradual gradually quick quickly sudden suddenly smoothly monotonic monotonically ramped cyclic fatigue permanent permanently temporarily initially finally final start started "
    "tomorrow later said say cad model file sketch geometry simply supported glass epoxy glass-epoxy carbon fabric tape unidirectional composite aluminium aluminum metal lap thin square rectangular "
    "step steps case cases time today room temperature rate speed c f k degrees degree hand default machine actuator grip grips jaw jaws bolt spar rib skin wing fuselage tail lift bending drawing spec specification standard report test according following caused coming due "
    "check find example try strain strength fails failure fail elastic linear analysis solve thanks thank ok okay cheers "
    "thick wide long high deep length width height thickness diameter radius rotation moment eg ie rather instead than")
# The same words where the load is per length: those that may say a peak, a place or a stretch of the edge instead of its whole length are asked about.
_NOT_OF_A_LINE = _list("peak maximum max minimum min point concentrated only from off until till through via part parts other another first next final finally one hole holes long wide length-wise ramped increase increased reduce reduced change not no without "
                       "later model file sketch supported simply lap "
                       "away around about inside outside end ends tab tabs grip grips jaw jaws bolt spar rib skin start started towards toward up upward upwards down lower upper by-the region gradual gradually smoothly value rather instead than equivalent moment bending when while before after")
_OF_A_LINE = _list("line linear lineal lineic running unit per run n nx ny nxy n_x n_y n_xy plate's edge's")
_BY_LENGTH = re.compile(r"line(?:load|al|ic|ar)?\w*|running|smeared|intensity|density|flux|flow|traction|n_?xy?|n_?y|line-\w+", re.I)  # a word that says "for each length" by itself
_PLACE = re.compile(  # a load on a part of its region, or one that changes along it
    r"\b(?:half|halves|halfway|thirds?|quarters?|partly|partial|partially|partway|portions?|segments?|strips?|stretch\s+of|bits?\s+of|patch|near|close\s+to|next\s+to|adjacent|beside|corners?|except|excluding|locally|localised|localized|"
    r"mid-?\w*|varying|varies|vary|taper\w*|triangular\w*|trapezoid\w*|linearly|parabolic\w*|sin(?:e|usoid\w*)|rising|rises|falling|falls|decreas\w+|drop(?:s|ping)|fad(?:es|ing)|grow(?:s|ing)|dying|dies|increasing|increases|peaking|peaks|alternate|intervals?|widest|narrowest|below|above|beyond|up\s+to\s+the)\b"
    r"|\b(?:the|a|its|one|this)\s+(?:(?:upper|lower|top|bottom|left|right|middle|first|last|small|short|centre|center)\s+)+(?:part|region|zone|area|section|length|inch|mm|cm|corner)\b|\bparts?\s+of\s+(?:it|its|the\s+(?:\w+\s+)?(?:edge|side|end|hole|tab|face))\b"
    r"|\b(?:middle|cent(?:re|er)|centrally)\b(?!\s+(?:plane|line|hole|tab))|\bat\s+(?:one|its|the|either|an?)\s+(?:(?:upper|lower|top|bottom|far|near)\s+)?end\b(?!\s+of\s+(?:the\s+)?(?:test|step|analysis))", re.I)
_NAMES_A_PLACE = re.compile(r"\b(?:middle|cent(?:re|er|ral)|first|last|near|upper|lower)\s+(?:(?:round|circular|open|small|large)\s+)*(?:holes?|tabs?)\b|\bholes?\s+(?:is\s+)?(?:at|in|through)\s+(?:its|the)\s+(?:exact\s+)?(?:cent(?:re|er)|middle)\b(?:\s+of\s+(?:it|(?:the\s+)?\w+))?|\b(?:away\s+)?from\s+the\s+(?:middle|cent(?:re|er))\b", re.I)
_LENGTH_WORD = re.compile(r"\b(?:mm|cm|m|(?:milli|centi)?met(?:re|er)s?|inch(?:es)?|ft|foot|feet|yards?|(?:times|multiplied\s+by|for|x|×)\s+(?:the|its)\s+(?:own\s+|edge\s+|whole\s+|full\s+)*(?:length|width|height)|(?:each|every|by)\s+(?:nodes?|elements?|ply|plies|layers?|fib(?:re|er)s?|tows?|bolts?))\b", re.I)
_LAYUP = re.compile(r"[\[(]\s*[-+±]?\d+[^\])]*/[^\])]*[\])][_\d]*[a-z]{0,2}\b", re.I)  # its "/" is no "per"
_PAPER = re.compile(r"\bper\s+(?:(?:the|our|my|your|this|that|their)\s+)?(?:\w+\s+)?(?:drawing|spec(?:ification)?|plan|standard|report|sheet|table|figure|fig|notes?|instructions?|request|procedure|client|customer|email|test|method)\b|\bper\s+(?:astm|iso|en|din|sacma|mil)\b[-\s]?\w*|\bper\s+se\b", re.I)
_WHOLE = re.compile(r"\b(?:per|each|every)\s+(?:of\s+)?(?:the\s+)?(?:(?:two|three|four|both|straight|opposite|left|right|top|bottom|loaded|free|vertical|horizontal|long|short|whole)\s+)*"
                    r"(?:edges?|sides?|ends?|faces?|tabs?|holes?|ways?|directions?|times?|plates?|panels?|specimens?|coupons?|parts?|(?:load\s+)?cases?|one)\b(?!\s+(?:length|width|unit|mm|cm|m|in|inch|millimet|centimet))", re.I)
_NOT_A_LINE = re.compile(r"\blinear(?:ly)?[- ](?:elastic|static|analysis|material|solve|solution)\b|\bin[- ]line\b|\bline\s+of\s+action\b", re.I)
_DESCRIBES = re.compile(r"\s*-?\s*(?:long|wide|thick|deep|tall|high|diameter|dia|by|x|×|(?:right|left|top|bottom)\s+edge|edge|hole|plate|laminate|panel|length|width)\b", re.I)
_DESCRIBED = re.compile(r"\b(?:length|width|thickness|diameter|radius|full|whole|entire)\s*(?:of|is|=)?\s*$|\d\s*(?:mm|cm|m|in)?\s*(?:x|×|by)\s*$", re.I)
_LOAD_WORD = re.compile(r"\b(?:pull|push|press|load|force|tension|tensile|compress|stretch|apply|applied|put|add|carr(?:y|ies)|thrust|squeeze)\w*|\bedge\b", re.I)
_OTHER_MATTER = re.compile(  # a piece that says something else than how the load lies
    r"^\s*(?:please\s+|also\s+|and\s+|then\s+|now\s+)*(?:fix|clamp|pin|hold|support|apply|add|put|remove|delete|free|release|clear|load|pull|push|press|move|set|make|change|give|solve|run|find|compute|calculate|report|show|plot|tell|check|what|which|how|where|is|does|will|use|take|mesh)\b"
    r"|\b(?:held|fixed|clamped|pinned|supported|encastre|layup|lay-up|laminate|material|modulus|stress(?:es)?|strains?|deflections?|displacements?|fails?|failure|margin|criterion|pressure|thickness|plate|panel|size)\b", re.I)
_OF_THE_LOAD = re.compile(r"\b(?:it|load|loads|loading|force|forces|tension|pull|push|that|this|which)\b", re.I)

# numbers beside a load that say nothing of where it lies: a temperature, a time, a rate, a count of steps
_PASSED = re.compile(r"(?:[-+]|(?<!\d)(?<!\d[.,])(?<!\d[.,]{2})(?=\d))\d[\d.,]*+\s*(?:°\s*[CF]?|deg(?:rees?|s)?\b(?:\s*[CF]\b)?|[CFK]\b|s\b|sec(?:onds?)?\b|min(?:utes?)?\b|h(?:ours?|rs?)?\b|mm/min\b|(?:\w+\s+)?(?:steps?|increments?|cycles?|times\s+faster|plies|ply|layers?)\b)", re.I)
_SHARE = re.compile(  # a percent, a fraction, a side of a coordinate or a factor: the load is not the one written, or not on the whole edge
    r"\d\s*(?:%|pct\b|percent\b|per\s+cent\b)|[½¼¾⅓⅔⅛]|\d\s+of\s+(?:the|its|it)\b|(?<![\w./])\d+\s*/\s*\d+(?![\w/])|\b[xyz]\s*(?:[<>≤≥]=?|=)\s*[-+]?\d|(?:[x×*]|\btimes|\bmultiplied\s+by|\bdivided\s+by|\bfactor(?:ed)?(?:\s+(?:of|by|is|=))?|\bscaled(?:\s+(?:by|to))?)\s*\d[\d.,]*(?![\d.,])(?!\s*(?:mm|cm|m|in|inch(?:es)?|ft)\b)"
    r"|\b(?:twice|doubled?|halved|tripled?|factored|multiplied|scaled)\b|\b(?:plus|minus|less|\+/-|±)\s*\d", re.I)
_AT_AN_END = re.compile(r"\b(?:at|near|by|on|next|from|below|above|round|around)\s+(?:to\s+)?(?:its|the|one|either)\s+(?P<side>upper|lower|top|bottom|left|right)(?:most)?(?:\s+(?P<what>end|side|edge|tab))?\b(?!\s*(?:-\s*)?hand|\s+(?:and|or|&)\b)", re.I)
_ACTS = re.compile(  # a piece that does or asks something of its own
    r"^\s*(?:please\s+|also\s+|then\s+|now\s+)*(?:fix|clamp|pin|hold|support|apply|add|put|remove|delete|free|release|clear|load|pull|push|press|move|set|make|change|give|solve|run|find|compute|calculate|report|show|plot|tell|check|what|which|how|is|does|will|use|take|mesh)\b"
    r"|\b(?:held|fixed|clamped|pinned|supported|encastre|pressure|stress(?:es)?|strains?|deflections?|displacements?|fails?|failure|margin|criterion|material|modulus)\b", re.I)
_NO_EDGE = re.compile(r"\s*-?\s*(?:thick|diameter|dia|radius|hole)\b", re.I)  # a size that is no edge's length
_ANY_SIZE = re.compile(r"\s*-?\s*(?:long|wide|thick|deep|tall|high|diameter|dia|radius|hole|plate|laminate|panel|by|x|×)\b", re.I)
_LINE_MORE = re.compile(  # what more makes a load per length another one: a thickness, a change, a condition
    r"(?:\b(?:per|of)|/)\s*(?:\w+\s+){0,2}thickness\b|^\W*(?:that\s+is\s+)?thickness\b|\s{2,}thickness\b(?!\s*(?:of|is|=)?\s*\d)|\btotal\b|\b[xyz]\s+is\b|\bto\s+(?:nothing|zero|\d)|\b(?:in\s+steps|shared|split|where|not|less|nothing|zero|half)\b|\bper\s+(?:hole|laminate|ply|layer|bolt|pin)\b", re.I)


def _own_sizes(sizes: dict[str, float] | None, region: str, line: bool) -> list[float]:
    """The lengths that may be said with a load: a load per length's own edge, or either size of the plate for a total."""
    if not line:
        return list((sizes or {}).values())
    own = (sizes or {}).get("length" if region in ("Edge-Left", "Edge-Right") else "width")
    return [own] if own else []


# With a load per length every other part of the message is another step's words or another matter, or says nothing of the load, the edge or a factor
_HOLDS = re.compile(r"\b(?:held|hold|fix(?:ed)?|clamp(?:ed|s)?|pin(?:ned)?|support(?:ed|s)?|encastre|built[- ]in|restrain(?:ed)?|free)\b", re.I)
_QUESTION = re.compile(r"^\s*(?:(?:and|then|please|also)\s+)*(?:(?:at\s+)?what|which|how|where|find|report|tell|give\s+me|show|plot|calculate|compute|check|solve|run|mesh|analy[sz]e|do|does|is|will)\b"
                       r"|\b(?:stress(?:es)?|strains?|deflections?|displacements?|fails?|failure|margin|criterion|modulus|material)\b", re.I)
_THE_PLATE = re.compile(r"\b(?:plate|laminate|panel|coupon|specimen|strip|holes?|layup|lay-up|ply|plies|thick|thickness|diameter|mesh|elements?|temperature|material)\b", re.I)
_KIND_WORDS = re.compile(r"^\W*(?:please|thanks?(?:\s+you)?|ok(?:ay)?|cheers|hi|hello|now|first|next|then)?\W*$|^\W*(?:(?:both|all|each)\s+)?(?:(?:in|carrying|under)\s+)?(?:pure\s+)?(?:tension|compression|shear)\W*$"
                         r"|^\W*(?:with\s+)?0\s*(?:deg(?:rees?)?|°)\s+(?:is\s+)?(?:along|in)\b|^\W*(?:make|set)\s+(?:it|the\s+plate)\s+\d[\d.]*\s*(?:mm|cm|m|in|inch(?:es)?)\s+(?:long|wide|thick)\W*$", re.I)
_MATTER = re.compile(  # a clause of the material, the layup alone: "E1 = 135 GPa", "AS4/8552", "[0/90]3s"
    r"^\W*(?:(?:E|G|v|nu|ν|X|Y|S|F)[_ ]?(?:[1-3xyzLT]{1,2}|[1-3xyLT]?[tcTC]|LT|TT)?\s*=?\s*\.?\d[\d.,]*\s*(?:GPa|MPa|Pa|[Mk]si|psi)?\s*)+\W*$|^\W*(?:(?:[Tt]he\s+)?[Mm]aterial\s+(?:is\s+)?)?[A-Z]{1,4}\d{1,4}\w*/\d{3,4}(?:-\d+)?\W*$|^\s*\[[-+±/\d\s,()]+\]\s*\d*\s*[sS]?\s*$")
_AXES = re.compile(r"^\W*[xy]\s+(?:is\s+)?along\s+(?:the\s+)?\d[\d.]*\s*(?:mm|cm|m|in)?(?:\s+(?:side|edge))?\W*$", re.I)
_HOLE = re.compile(r"\bholes?\b", re.I)
_HOLE_PLACE = re.compile(r"^\W*(?:(?:its|their|the)\s+cent(?:re|er)s?\s+(?:is\s+|are\s+)?)?\d[\d.]*\s*(?:mm|cm|m|in|inch(?:es)?)?(?:\s+from\s+the\s+(?:left|right|top|bottom)(?:\s+(?:end|edge|side))?)?\W*$", re.I)
_POINTS_BACK = re.compile(r"\b(?:it|that|this|these|those|(?:the|this)\s+(?:line\s+)?(?:load|force|tension|pull)|loaded)\b", re.I)


_LAYER = r"(?:single\s+)?(?:ply|plies|layers?|lamina|faces?|skins?|laminates?|plates?)\b"
_PER_LAYER = re.compile(rf"\b(?:per|each|every|for\s+(?:one|a\s+single))\s+{_LAYER}", re.I)  # "All loads are per ply.": the load is another one
_RESULT_IN_EACH = re.compile(rf"\b(?:stress(?:es)?|strains?|margins?|factors?|ratios?)\b[^,;]*?\b(?:in|of|for|at)\s+(?:each|every)\s+{_LAYER}", re.I)
_TO_THE_HOLE = re.compile(  # the hole as the end of the load, or "at the hole" of no result
    r"\b(?:above|below|from|to|at)\s+(?:the|its)\s+(?:\w+\s+)?hole\b|\b(?:start(?:s|ing)?|stop(?:s|ping)?|end(?:s|ing)?|peak(?:s|ing)?|highest)\b[^,;]*\bhole\b", re.I)


def _of_a_hole(text: str, pieces: list[_Piece], at: int) -> bool:
    """Whether the clause runs on from a hole of its own sentence, with only the hole's places between ("two holes on its center line, 60 mm and 180 mm from the left end")."""
    if not _HOLE_PLACE.match(text[pieces[at].start:pieces[at].end]):
        return False
    for piece in reversed(pieces[:at]):
        if piece.sentence != pieces[at].sentence:
            return False
        part = text[piece.start:piece.end]
        if _HOLE.search(part):
            return True
        if not _HOLE_PLACE.match(part):
            return False
    return False


_L = r"(?<!\d)(?<!\d[.,])\d[\d.,]*\s*(?:mm|cm|m|in|inch(?:es)?|ft)\b"  # with no `*+`: the page reads it too
_BODY = r"(?:plate|laminate|panel|coupon|specimen)"
_SIZE_SAID = re.compile(  # a number bound to the size of something that is no load: "2 mm thick", "a 20 mm hole", "200 x 100 mm", "3 mm elements", "5 mm from the hole"
    rf"{_L}\s*(?:[-\s]*(?:thick(?:ness)?|plies|ply|layers?|holes?|dia(?:meter)?|radius|elements?|mesh|(?:central|circular|round|open)\s+hole)\b)(?:\s+(?:diameter\s+)?holes?\b)?|\b(?:thickness|diameter|dia|radius|mesh|(?:element|mesh)\s+size)(?:\s+(?:of|is|to|at|=))?\s*[=:]?\s*{_L}"
    rf"|\bhole\s+(?:of|is|=)\s*{_L}|\b(?:ply|plies)\s*\.?{_L}|\bin\s+(?:ply|layer)\s+\d+\b|{_L}\s+square\b|{_L}\s+(?:away\s+)?from\s+the\s+hole(?:\s+edge)?\b|\bat\s+the\s+hole(?:\s+edge)?\b|\b(?:at|to)\s+(?:0|zero)(?:\s*mm)?\s*$|\b(?:is|are)\s+the\s+(?:factor\s+of\s+safety|safety\s+factor|margin(?:\s+of\s+safety)?)\s+(?:above|below|over|under|at\s+least|(?:more|less|greater|higher|lower)\s+than)\s+\d[\d.]*|(?<!\d)(?<!\d\.)\d[\d.]*\s*(?:mm)?\s*(?:x|×|by)\s*{_L}", re.I)
_LONG_OR_WIDE = re.compile(rf"{_L}\s*(?:long|wide|tall|high|in\s+[xy]|(?:in\s+)?(?:width|length))\b|\b(?:width|length)(?:\s+(?:of|is|to|=))?\s*{_L}", re.I)
_MIDDLE = re.compile(rf"\b(?:at|in|on|near|around|by|next\s+to|along)\s+(?:(?:its|the|each|every)\s+)?(?:(?:cent(?:re|er)|middle|mid-?span)(?:\s*-?line)?|holes?(?:'s)?(?:\s+edge)?|edge\s+of\s+the\s+hole|fib(?:re|er)s?|ply|plies|layers?|[xyz])\b(?:\s+of\s+the\s+{_BODY}\b)?", re.I)
_WHOLE_EDGES = re.compile(r"\b(?:the\s+)?(?:left|right|top|bottom)(?:\s+(?:and|or)\s+(?:left|right|top|bottom))*(?:[-\s]*hand)?\s+(?:edges?|sides?|ends?)\b|\bEdge-(?:Left|Right|Top|Bottom)\b|\b(?:along|on|at)\s+(?:all|both)\s+(?:the\s+)?(?:two\s+|four\s+)?(?:edges|sides|ends)\b|\b(?:at|on)\s+(?:the\s+)?(?:left|right|top|bottom)\b(?=\W*$|\s+(?:and|or)\b)|\b(?:left|right|top|bottom)(?:\s+(?:and|or)\s+(?:left|right|top|bottom))?\s+(?:ones?\s+)?(?=(?:is\s+|are\s+)?(?:held|clamped|fixed|pinned|free|supported)\b)", re.I)
_EXTENT = re.compile(  # a word that may say where a load lies or how far it runs
    r"\b(?:half|halves|quarter|third|part|parts|partly|partial(?:ly)?|portion|section|segment|zone|region|area|patch|strip|band|stretch|bit|corner|lower|upper|top|bottom|left|right|outer|inner|middle|cent(?:re|er)|rest|remainder|remaining|bare|only|just|through|across|over|along|within|inside|outside|covers?|covered|covering|near|next|beside|between|until|except|but|otherwise|where|when|if|instead|same|again|repeat(?:ed)?|also\s+on|hole\s+to\s+hole|(?:is|are)\s+(?:pulled|pushed|stretched)|edge|end|side)\b", re.I)
_OPENS = re.compile(  # a clause that opens as the load's place would, on no whole edge and no plate
    rf"\W*(?:and\s+)?(?:on|for|at|in|by|from|to|up|down|next|near)\b(?!\s+(?:a|an|the|this|my|our)\s+(?:(?!strip)[\w/-]+\s+){{0,3}}{_BODY}\b|\s+(?:what|which)\b|\s+(?:(?:the|its)\s+)?(?:left|right|top|bottom)\s+(?:edge|side)\b|\s+(?:all|both)\b)", re.I)
_RUN_IT = re.compile(r"\b(?:solve|run|mesh|check|analy[sz]e|calculate|compute)\s+(?:it|this|that)\b|\b(?:does|will|would|can)\s+it\b", re.I)
_A_STRIP = re.compile(r"^\W*(?:an?\s+)?(?:\S+\s+){0,2}strip\b(?!\s+of\b)", re.I)


_THE_PLATE_IS = re.compile(rf"\W*(?:(?:the|a|this|my|our)\s+)?{_BODY}\b", re.I)


def _blank(pattern: re.Pattern[str], text: str) -> str:
    return pattern.sub(lambda m: " " * len(m.group()), text)


def _on_extent(part: str, before: bool, whole_edges: bool, plate: bool, sizes: dict[str, float] | None) -> bool:
    """Whether a clause may say where a load lies, how far it runs or by what it is multiplied, once the sizes, plies, times and temperatures it gives of other things are taken out. `plate`: it speaks of the plate itself, whose length and width may be said (after the load only as they are)."""
    if _OPENS.match(part):
        return True
    for pattern in (*((_A_STRIP,) if before else ()), _LAYUP, _PASSED, _SIZE_SAID, _MIDDLE, _RUN_IT, *((_WHOLE_EDGES,) if whole_edges else ())):
        part = _blank(pattern, part)
    if plate or before and not _EXTENT.search(part):
        known = list((sizes or {}).values())
        for m in list(_LONG_OR_WIDE.finditer(part)):
            number = _NUMBER.search(part, m.start())
            unit = _unit_beside(part, number.end()) if number else None
            said = number_of(number.group()) if number else None
            if before or not known or unit and said is not None and any(abs(float(said) * unit[0].size - size) <= 1e-6 * size for size in known):
                part = part[:m.start()] + " " * (m.end() - m.start()) + part[m.end():]
    if _POINTS_BACK.search(part) or _SHARE.search(part) or _EXTENT.search(part):
        return True
    return any(not (unit := _unit_beside(part, m.end())) or not (_related(unit[0], "force") or _related(unit[0], "pressure")) for m in _NUMBER.finditer(part))


def _says_more(text: str, pieces: list[_Piece], spot: _Spot, sizes: dict[str, float] | None) -> bool:
    """Whether another part of the message may say more of a load per length ("The loaded length is 70 mm.", "Double it."). Only a part that is known to be of another matter, and has no word
    or number left over on where a load lies, is passed; everything else asks."""
    for i, piece in enumerate(pieces):
        part = text[piece.start:piece.end]
        if i == spot.piece or _KIND_WORDS.match(part) or _MATTER.match(part) or i < spot.piece and _AXES.match(part) or piece.sentence != pieces[spot.piece].sentence and _of_a_hole(text, pieces, i):
            continue
        if _PER_LAYER.search(_RESULT_IN_EACH.sub(" ", part)) or _TO_THE_HOLE.search(part) and not _QUESTION.search(part):
            return True
        before = i < spot.piece
        load = any((unit := _unit_beside(text, m.end())) and (_related(unit[0], "force") or _related(unit[0], "pressure")) for m in _NUMBER.finditer(text, piece.start, piece.end))
        named = load and bool(_names(part)) or bool(_HOLDS.search(part))  # another load on its own region, or a hold
        asks = bool(_QUESTION.search(part))
        plate = any(_THE_PLATE_IS.match(text[p.start:p.end]) for p in pieces[:i + 1] if p.sentence == piece.sentence)  # "The plate is 350 mm long and 120 mm wide."
        if (named or asks or plate or _THE_PLATE.search(part) or before) and not _on_extent(part, before, named or asks, plate, sizes) and (load or not re.search(r"\b(?:carr(?:y|ies)|takes?|sees)\b", part, re.I)):
            continue
        return True
    return False


_IT_IS = re.compile(r"\s*(?:it|this|that|only|just|not\s+(?:all|at|on|over|the|along)|(?:nothing|zero|less|half)\b.*\b(?:at|on|near|along)|[xyz]\s*(?:[<>=≤≥]|is)|(?:the|this)\s+(?:line\s+)?(?:load|force|tension|pull))\b", re.I)


def _by_number(text: str, piece: _Piece, region: str, line: bool, own_at: int, sizes: dict[str, float] | None, named: str = "") -> bool:
    """Whether a number or an end said with a load puts it on a part of its region or makes it another load ("over 25% of it", "on a length of 50 mm",
    "at its upper end", "x 2"). Numbers are taken by list, as words are: a size only where it is the plate's own (`sizes`, in metres). `named` is the piece that names the region, where it is another."""
    words = text[piece.start:piece.end]
    side = region.split("-")[-1].lower()
    if region.startswith("Edge-") and re.search(r"\b(?:edges?|sides?)\b|\bedge-", named or words, re.I) and (not named or not re.search(r"\d", words)):
        for m in _AT_AN_END.finditer(words):
            if {"upper": "top", "lower": "bottom"}.get(m["side"].lower(), m["side"].lower()) != side and (m["what"] or "").lower() not in ("edge", "side", "tab") and (m["what"] or line):
                return True
            if line and (m["what"] or "").lower() in ("edge", "side", "tab") and _names(m.group()) != {region} and region in _names(named or words[:m.start()]):
                return True
    layups = [m.span() for m in _LAYUP.finditer(text, piece.start, piece.end)]
    clear = words
    for a, b in layups:
        clear = clear[:a - piece.start] + " " * (b - a) + clear[b - piece.start:]
    for m in _PASSED.finditer(clear):
        clear = clear[:m.start()] + " " * (m.end() - m.start()) + clear[m.end():]
    if own_at >= piece.start and own_at < piece.end:  # the load's own number and unit are no share
        unit, number = _unit_beside(text, _NUMBER.match(text, own_at).end()), _NUMBER.match(text, own_at)
        a, b = own_at - piece.start, (unit[1] if unit else number.end()) - piece.start
        clear = clear[:a] + " " * (b - a) + clear[b:]
    if _SHARE.search(clear) or line and _LINE_MORE.search(clear):
        return True
    for m in _NUMBER.finditer(clear):
        at = piece.start + m.end()
        unit = _unit_beside(text, at)
        if unit is None or unit[0].dims != _LENGTH or (number := number_of(m.group())) is None or (_NO_EDGE if line else _ANY_SIZE).match(text, unit[1]) or re.search(r"\b(?:thickness|diameter|radius)\s*(?:of|is|=)?\s*$", clear[:m.start()], re.I):
            continue
        if not any(abs(float(number) * unit[0].size - size) <= 1e-6 * max(size, 1e-9) for size in _own_sizes(sizes, region, line)) and (sizes is not None or line and not re.search(r"\b(?:its|whole|full|entire)\s*$|\b(?:whole|full|entire)\s+(?:length|width)\s+of\s*$", clear[:m.start()], re.I)):
            return True
    return False


_LINE_NAMED = re.compile(  # a name of a load per length, or a "per" or a "/" before a length, wherever the message says it
    r"\b(?:line|linear|lineal|lineic|running|smeared)[- ]?(?:loads?|loading|forces?|tension|pull)\b|\b(?:loads?|forces?)\s+(?:intensity|density|flux|per\s+(?:unit\s+)?length)\b|(?:\bper|/)\s*(?:(?:unit|running|linear)\s+)?(?:mm|cm|m|in|inch(?:es)?|ft|foot|(?:milli|centi)?met(?:re|er)|length|width)\b(?!\s*\^?\d)|/\s*[\"']", re.I)


def _named_a_line(text: str, pieces: list[_Piece], spot: _Spot) -> bool:
    """Whether a total stands in a message that calls the load one per length somewhere else ("40 N. That is a line load."); not where the name goes
    with another number of its own ("2 kN/cm on the top edge"), nor in a sentence before a load that the next one does not go on from."""
    for piece in pieces:
        words = text[piece.start:piece.end]
        if not (found := _LINE_NAMED.search(_NOT_A_LINE.sub(lambda m: " " * len(m.group()), words))):
            continue
        its = [m for m in _NUMBER.finditer(text, piece.start, piece.end) if m.start() != spot.at]
        if not any((unit := _unit_beside(text, m.end())) is not None and (unit[0].dims == _LINE or m.end() <= piece.start + found.start() < unit[1]) for m in its) and not re.search(r"\d\s*\S*$", words[:found.start()] if its else ""):
            return True
    return False


def _related(unit: Unit, kind: str) -> bool:
    """Whether a unit could be this load's: a length beside a force's number is another value's, and an angle or a share is nobody's load."""
    forceful = bool(unit.dims) and any(name == "N" for name, _ in unit.dims)
    return not unit.soft and (not forceful if kind == "move" else unit.dims != _LENGTH and dict(unit.dims).get("s") is None)


class _Spot(NamedTuple):
    at: int  # the number's place, its end, and the end of its unit
    end: int
    unit_end: int
    piece: int
    regions: set[str]


def _spots(text: str, pieces: list[_Piece], value: Decimal) -> list[_Spot]:
    names = [_names(text[p.start:p.end]) for p in pieces]
    out = []
    for m in _NUMBER.finditer(text):
        number = number_of(m.group())
        if number is None or abs(number) != abs(value):
            continue
        here = next((i for i, p in enumerate(pieces) if p.start <= m.start() < p.end), None)
        if here is None:
            continue
        # its own piece's region, else the nearest one before it in the sentence, else after it
        same = [i for i, p in enumerate(pieces) if p.sentence == pieces[here].sentence and names[i]]
        near = here if names[here] else max((i for i in same if i < here), default=min((i for i in same if i > here), default=None))
        unit = _unit_beside(text, m.end())
        out.append(_Spot(m.start(), m.end(), unit[1] if unit else m.end(), here, names[near] if near is not None else set()))
    return out


def _own(spots: list[_Spot], text: str, quote: str, region: str) -> list[_Spot]:
    """The places that count for a step: those said of its own region, else those said of none, else all; the step's own words choose among them."""
    chosen = [s for s in spots if region in s.regions] or [s for s in spots if not s.regions] or spots
    within = [m.span() for m in re.finditer(re.escape(_told(quote).strip(" ;")), text, re.I)] if quote.strip() else []
    return [s for s in chosen if any(a <= s.at < b for a, b in within)] or chosen


def _unread(words: str, line: bool) -> list[str]:
    known = (_KNOWN - _NOT_OF_A_LINE) | _OF_A_LINE if line else _KNOWN
    found = re.findall(r"[a-z]+(?:[-_'][a-z]+)*\d?", words.lower())
    return [w for w in found if w not in known and not all(part in known for part in re.split(r"[-']", w))]


_ASIDE = re.compile(r"\s*/\s*(?=[A-Za-z])")


@lru_cache(maxsize=256)
def _around(text: str, start: int, end: int, region: str, line: bool, own_at: int = -1) -> tuple[str, tuple[Unit | None, ...]]:
    """A piece without its numbers, their units and the names of its regions, and the numbers in it that are not a size of the plate or a rate."""
    rest, at = "", start
    others: list[Unit | None] = []
    layups = [m.span() for m in _LAYUP.finditer(text, start, end)]
    for m in _NUMBER.finditer(text, start, end):
        if m.start() < at or any(a <= m.start() < b for a, b in layups):
            continue
        unit = _unit_beside(text, m.end())
        stop = min(unit[1], end) if unit else m.end()
        size = unit is not None and unit[0].dims == _LENGTH and (_DESCRIBES.match(text, stop) or _DESCRIBED.search(text, max(start, m.start() - REACH), m.start()))
        if not size and m.start() != own_at:
            others.append(unit[0] if unit else None)
        if unit and m.start() != own_at and unit[0].dims in (_LENGTH, _STRESS) and (slash := _ASIDE.match(text, stop, end)):
            stop = slash.end()  # "E = 70 GPa / nu = 0.3": the slash parts two values, and is no "per" of the load
        rest, at = rest + text[at:m.start()] + " ", stop
    rest = rest + text[at:end]
    own = region.split("-")[-1].lower()
    rest = _LAYUP.sub(" ", rest)
    rest = _ALL_EDGES.sub(" edge ", _EDGES.sub(" edge ", rest))
    rest = _LOOSE.sub(" edge ", rest)
    rest = re.sub(rf"\b(?:on|to)\s+the\s+{own}\b", " ", rest, flags=re.I)
    if not line:  # "towards the bottom" is the way a total acts; of a load per length it may be where it lies
        rest = re.sub(rf"\b(?:towards?|to|from)\s+(?:the\s+)?{_SIDE}\b", " ", rest, flags=re.I)
    rest = _NOT_A_LINE.sub(" ", _NAMES_A_PLACE.sub(" ", _PAPER.sub(" ", _WHOLE.sub(" each ", rest))))
    return re.sub(rf"\b(?:and/or|x/y|{_SIDE}/{_SIDE})\b", " ", rest, flags=re.I), tuple(others)


@lru_cache(maxsize=256)
def _hinted(rest: str, others: tuple[Unit | None, ...], line: bool) -> str | None:
    """ "length" where a length, a "per" or a "/" is left beside a total, "part" where words or a distance say a part of the edge or a change."""
    if not line and (re.search(r"\bper\b|/ ?[a-z]", rest, re.I) or _LENGTH_WORD.search(rest)):
        return "length"
    if _PLACE.search(rest) or any(unit is not None and unit.dims == _LENGTH for unit in others):
        return "part"
    return None


def plain_reason(value: Decimal, unit: str | None, given: Unit | None, sentence: str, quote: str, kind: str, region: str, sizes: dict[str, float] | None = None) -> str | None:
    """Why a load does not stand in plain words of its own region; None where it does. `given` is `unit` read; `kind` is force, pressure or move."""
    text = _told(sentence)
    pieces = _pieces(text)
    spots = _own(_spots(text, pieces, value), text, quote, region)
    line = given is not None and given.dims == _LINE
    said = f"{abs(value):f} {unit}" if unit else f"{abs(value):f}"
    for spot in spots:
        piece = pieces[spot.piece]
        for place in places(abs(value), text, text[piece.start:piece.end].strip(), {"force": "force", "pressure": "stress", "move": "length"}[kind]):
            if place.unit is not None and _related(place.unit, kind) and not (given is not None and place.unit.same(given)) and (given is not None or place.beside):
                return f"the sentence writes {place.said}, and the step gives it {'with no unit' if unit is None else f'in {unit}'}"
        if spot.unit_end == spot.end and re.match(r"\s*/\s*[A-Za-z]", text[spot.end:]):  # "40/mm" is no bare 40
            return f"the sentence gives {said} as a load per length, and its unit has no length" if kind == "force" else f"the sentence writes {said} over something, and the step gives it with no unit"
        if kind != "force":
            continue
        if not line and _named_a_line(text, pieces, spot):
            return f"the sentence gives {said} as a load per length, and its unit has no length"
        if reason := _not_plain(text, pieces, spot, region, line, said, sizes):
            return reason
    return None


def _not_plain(text: str, pieces: list[_Piece], spot: _Spot, region: str, line: bool, said: str, sizes: dict[str, float] | None = None) -> str | None:
    reasons = {"length": f"the sentence gives {said} as a load per length, and its unit has no length",
               "part": f"the sentence gives {said} on part of the edge or changing along it, and a force here is spread evenly over the whole edge"}
    piece = pieces[spot.piece]
    home = text[piece.start:piece.end]
    if line and _says_more(text, pieces, spot, sizes):
        return reasons["part"]
    if _by_number(text, piece, region, line, spot.at, sizes):
        return reasons["part"]
    rest, others = _around(text, piece.start, piece.end, region, line, spot.at)
    if hint := _hinted(rest, others, line):
        return reasons[hint]
    if line and any(unit is None or unit.dims == _LINE for unit in others):
        return reasons["part"]  # "rising to 4 kN/cm", "2 kN/cm for 100"
    if not line and re.search(r"\b(?:total|altogether|overall)\b", rest, re.I):
        words: list[str] = []
    else:
        # from the first word of the load or its region, with what is said right before it ("a running tension")
        first = _LOAD_WORD.search(rest)
        before = re.search(r"(?:\b(?!(?:a|an|the|with|by|and|on|in|of|is|are|has)\b)[\w'-]+\s+)*$", rest[:first.start()], re.I) if first else None
        words = _unread(rest[before.start():] if first and before and not line else rest, line)
    if words and not line and any(_BY_LENGTH.fullmatch(word) for word in words):
        return reasons["length"]
    if words:
        return f"the sentence gives {said} with words this does not know ({', '.join(dict.fromkeys(words))}), and a force here is one total spread evenly over the whole edge"
    # what the same sentence goes on to say of it, and what a later one does
    for i, other in enumerate(pieces):
        if i == spot.piece or other.sentence < piece.sentence:
            continue
        part = text[other.start:other.end]
        if line and i > spot.piece and other.sentence == piece.sentence and not _ACTS.search(part) and _by_number(text, other, region, line, -1, sizes, home):
            return reasons["part"]
        rest, others = _around(text, other.start, other.end, region, line)
        same, after = other.sentence == piece.sentence, i > spot.piece
        loads = any(unit is not None and _related(unit, "force") for unit in others)
        if same and after and (_OTHER_MATTER.search(part) or loads and _names(part)):
            piece = piece._replace(sentence=-1)  # the sentence has gone on to something else: only what speaks of the load counts from here
        elif same and after:
            if _by_number(text, other, region, line, -1, sizes, home):
                return reasons["part"]
            if hint := _hinted(rest, others, line):
                return reasons[hint]
            if line and (loads or (words := _unread(rest, line))):
                return reasons["part"]
        elif i == spot.piece - 1:
            if not _OTHER_MATTER.search(part) and (same or not _of_a_hole(text, pieces, i)) and (hint := _hinted(rest, others, line)):
                return reasons[hint]
        elif not loads and _IT_IS.match(part) and _by_number(text, other, region, line, -1, sizes, home):
            return reasons["part"]
        elif line and not loads and re.match(r"\s*(?:it|this|that|(?:the|this)\s+(?:line\s+)?(?:load|force|tension|pull))\b", part, re.I) and not _OTHER_MATTER.search(part) and _unread(rest, line):
            return reasons["part"]
        elif not _OTHER_MATTER.search(part) and not loads and _OF_THE_LOAD.search(part) and (not _names(part) or region in _names(part)) and (hint := _hinted(rest, others, line)):
            return reasons[hint]
    return None


# ---- a pressure, a move, a turn or a hold, which a plate also puts on the whole of its region (VR-558)
_OWN_REGION = re.compile(r"(?:Edge-(?:Left|Right|Top|Bottom)|Tab-(?:Top|Bottom)|Hole|Face)$")
_SINE = re.compile(r"\bsin(?:e|es|usoid|usoidal|usoidally)?\b|\bcos(?:ines?)?\b", re.I)
_SINE_SHAPE = re.compile(r"\b(?:double\s+)?(?:half[- ])?sin(?:e|es|usoid|usoidal|usoidally)?\b|\b(?:at|in|on)\s+(?:(?:the|its)\s+)?(?:very\s+)?(?:[a-z']+\s+)?(?:middle|cent(?:re|er)|mid-?point|mid-?span)(?:\s+of\s+(?:the\s+)?\w+)?\b|\b(?:peak(?:s|ing)?|largest|highest)\b", re.I)
_SINE_FORMULA = re.compile(r"(?:\b[pq]\w{0,2}\s*(?:=|\()?[^;,]{0,12}?)?\b(?:sin|cos)\s*\([^)]*\)|\b(?:as\s+)?[pqw][0o]?\b(?:\s*=)?", re.I)
_HALF_A_UNIT = re.compile(r"\b(?:half|quarter)\s+(?:an?|of\s+an?)\s+(?:mm|millimet(?:re|er)|cm|centimet(?:re|er)|inch|degree|turn)\b", re.I)
_STRETCH = re.compile(  # a stretch of the region given by its size or its ends
    r"\bfrom\s+(?:[xyz]\s*=?\s*)?[-+]?\d[\d.,]*(?!\s*(?:[MkG]?Pa|psi|ksi|psf|bar|k?N|lbf?|kips?|%|deg\w*|°)(?![a-z])|[\d.,])[^;]*?\bto\b|\bbetween\s+(?:[xyz]\s*=?\s*)?[-+]?\d|\b(?:over|along|for|within)\s+(?:(?:the|its|a)\s+)?(?:(?:first|last|top|bottom|upper|lower|outer|inner|left|right)\s+)?\d[\d.,]*\s*(?:mm|cm|m|in|inch(?:es)?)\b(?!\s*-?\s*(?:long\s+|wide\s+)?(?:edges?|sides?|length|width|long|direction)\b)"
    r"|\b(?:first|last|top|bottom|upper|lower|outer|inner|leftmost|rightmost)\s+\d[\d.,]*\s*(?:mm|cm|m|in|inch(?:es)?|%|percent)(?!\w)|\bstarting\s+at\b|\b[xyz]\s*[<>]=?\s*\d", re.I)
# any word that stands before "of the left edge" and is not the whole, the edge's length or the load itself ("a sliver of the left edge"); the page's
# `partHeldOrPressed` (lib/load-units.ts) holds the same three
_PART_OF = re.compile(r"(?<![\w-])(?!(?:pair|pairs|set|translations?|displacements|rotations|deflections?|outline|whole|entire|all|full|both|each|every|any|one|length|width|height|extent|surface|area|perimeter|boundary|edges?|sides?|faces?|tabs?|pressure|suction|load|loads|force|value|move|movement|displacement|travel|rotation|turn|angle|hold|support|clamp|clamping|fixing|restraint|condition|conditions|instead|because|out|top|normal|direction|inside|outside)\s+of\b)[\w%-]+\s+of\s+(?:(?:the|its|this|that|each|both)\s+)?(?:(?:left|right|top|bottom|upper|lower|loaded|same|plate's|whole)(?:[- ]hand)?\s+)*(?:edges?|sides?|faces?|surface|tabs?)\b", re.I)
_SOME_OF = re.compile(r"\b(?:\d[\d.,]*\s*(?:%|percent|mm|cm|m|in|inch(?:es)?)|(?:one|either|a|an|central|centre|center|outer|inner|small|short|upper|lower|top|bottom))\s+(?:(?:small|short|long|central|inner|outer|round|square)\s+)*(?:length|width|height|area|surface|end|side|extent|top|normal|inside|outside)?\s*of\s+(?:(?:the|its|this|that)\s+)?(?:(?:left|right|top|bottom|upper|lower)(?:[- ]hand)?\s+)*(?:edges?|sides?|faces?|surface|tabs?|holes?)\b", re.I)
_A_PLACE = re.compile(r"\b(?:at|on|onto|over|in|to|along|across|within|of|through)\s+(?:an?|one|two|three|some|several|few|the|its|only)\s+(?:(?!whole\b|entire\b|full\b|edges?\b|sides?\b|face\b|plate\b|and\b|with\b)[\w-]+\s+){0,2}?(?:points?|spots?|places?|dots?|islands?|blobs?|footprints?|circles?|discs?|disks?|rings?|squares?|rectangles?|bands?|stripes?|strips?|patch(?:es)?|zones?|regions?|areas?)\b(?!\s+of\s+(?:its|the)\s+(?:move|force|load|pressure|hold)\b)|\b(?:locally|localised|localized|central(?:ly)?(?!\s+(?:hole|cut|opening|deflection))|hydrostatic\w*|non-?uniform\w*|uneven\w*|gradient|graded|wedge\w*|bilinear\w*)\b|\b(?:around|round)\s+(?:the|its)\s+(?:rim|holes?|corners?)\b|\b(?:at|in|by|on)\s+(?:one|two|three|its\s+two|both\s+its|some|several|a\s+few)\s+(?:(?:upper|lower|top|bottom|far|near)\s+)?(?:ends?|sides?)\b(?!\s+of\s+the\s+(?:plate|panel|laminate|coupon|specimen))|\b(?:to|at|is|and)\s+(?:zero|nothing|nil|none|0)\s+(?:at|on|near|by|along)\b|\b(?:zero|nothing|nil)\s+(?:at|on|near|along)\s+(?:the|its|one)\b|\bto\s+(?:zero|nothing|nil)\b", re.I)
_RESULT = re.compile(r"\b(?:cent(?:re|er)|central|middle|mid-?span|mid-?point|corner|local)\s+(?:of\s+\w+\s+)?(?:deflections?|displacements?|stress(?:es)?|strains?|moves?|movement|bends?|margins?|fail(?:s|ure)?|sag(?:s|ging)?|factors?)\b|\b(?:deflections?|displacements?|stress(?:es)?|strains?|moves?|movement|bends?|margins?|fail(?:s|ure)?|sag(?:s|ging)?|factors?)\s+(?:(?:at|in|of|near|beside|next\s+to)\s+)+(?:(?:the|its|a)\s+)?(?:(?!and\b|with\b)[\w'-]+\s+){0,2}?(?:cent(?:re|er)|middle|corners?|mid-?\w+)\b", re.I)  # what is asked of the result says no place of the load
_CUTOUT = re.compile(r"\b(?:cent(?:re|er)|central|middle)\s+(?:cut-?outs?|openings?|notch(?:es)?)\b|\b(?:cut-?outs?|openings?)\s+(?:is\s+)?(?:at|in)\s+(?:its|the)\s+(?:cent(?:re|er)|middle)\b", re.I)
_ASKED = re.compile(r"(?::\s|\?|\b(?:find|finds|how|what|which|where\s+(?:is|are|do|does|will)|report|tell|tells|plot|calculate|compute|show|give\s+(?:me|us|(?:the\s+)?(?:\w+\s+)?(?:deflections?|displacements?|stress(?:es)?|strains?|margins?|factors?))|check)\b)", re.I)
_SINE_FALLS = re.compile(r"\b(?:nothing|zero|nil|0)\s+(?:at|on|along|round|around)\s+(?:all\s+(?:the\s+)?|the\s+|its\s+)?(?:four\s+)?(?:sides?|edges?|rim|boundary|perimeter|supports?)\b|\b(?:round|around|along)\s+(?:the|its)\s+(?:rim|edges?|boundary|perimeter)\b|\b(?:tapering|tapers|fading|fades|falling|varying|varies|falls|dying(?:\s+away)?|dies|drops?|dropping|vanish(?:es|ing))\b|\bto\s+(?:zero|nothing)\b", re.I)
_LOADED = re.compile(r"\b(?:pressure|suction|loads?|force|pull(?:s|ed)?|push(?:es|ed)?|press(?:ed|es)?)\b", re.I)
_THE_LOADS = re.compile(r"\b(?:with|under|carr\w+|bears?|bearing)\s+(?:(?:an?|the|its)\s+)?(?:[\w-]+\s+){0,3}?(?:loads?|pressure|force|weight|\d[\d.,]*\s*(?:k?N|[MkG]?Pa|psi|ksi|bar|lbf?|kips?)\b)", re.I)  # where a hold's words end and a load's begin
_SAYS_MORE = re.compile(r"^\s*(?:(?:but|and)\s+)?(?:only|just|it|this|that|these|those|not|on|over|near|except|excluding|from|for|at|with|rising|falling|leaving|the\s+(?:rest|other|remaining))\b", re.I)


_ALONG_FROM = re.compile(r"\b(?:up\s+to|at\s+most|at\s+least|no\s+more\s+than)\s+(?:[xyz]\s*=\s*)?\d|\bover\s+an?\s+(?:length|width|height|stretch)\s+of\b|\bover\s+(?:an?\s+)?\d[\d.]*\s*(?:mm|cm|m|in)?\s*(?:x|×|by)\s*\d|\b(?:ring|circle|disc|disk|square|stripe|band)s?\s+of\s+(?:pressure|load|suction)\b|\bwhere\s+(?:the|its)\s+\w+\s+(?:is|are)\b|\b(?:one|two|three|four|five|six|a\s+few|several)\s+(?:pins|rollers|supports|clamps|hinges)\b|\bnot\s+(?:all|the\s+whole)\b|\b(?:going|goes|running|runs|ranging|ranges)\s+from\b|\b(?:to|on|at)\s+(?:the\s+)?(?:left|right|top|bottom)\s+of\s+the\s+hole\b|\b(?:from|to|as\s+far\s+as|until|till|past|by|at|where)\s+(?:the|its|it)\s+(?:hole|clamp\w*|support)\b|\bit\s+(?:ends|starts|stops|touches)\b|\b(?:until|till|to|as\s+far\s+as|past)\s+(?:where\s+)?it\s+(?:meets|joins|touches)\b|\bit\s+(?:meets|joins)\b(?!\s+(?:the|an?)\s+(?:(?!(?:left|right|top|bottom|upper|lower|other)\b)\w+\s+)?(?:wall|frame|bulkhead|hull|fuselage)\b(?=\s*(?:[,;.)]|and\b|with\b|$)))|\bother\s+than\b|\bside\s+(?:nearest|next|near|of|by)\b(?!\s+the\s+(?:plate|panel))", re.I)


_A_SIZE_OF = re.compile(rf"\s*-?\s*(?:(?:long|wide|square|round)\s+(?!(?:and|by|with|in|is|{_BODY}|strip|tabs?|holes?|edges?|sides?|(?:left|right|top|bottom|carbon|glass|composite|flat|simply|clamped)\b)\b)[a-z]+(?P<thing>)|long|wide|thick|deep|tall|high|square|diameter|dia|(?:left|right|top|bottom|long|short|loaded)?\s*(?:edges?|sides?|ends?|tabs?|hole|{_BODY}|plies|ply|layers?|elements?|mesh)\b|(?:x|×|by)\s*\d)", re.I)
_SIZE_OF = re.compile(r"(?:\b(?:length|width|thickness|diameter|dia|radius|size|height)(?:\s+(?:of|is|to|at|=))?\s*[=:]?|(?:x|×|\bby))\s*$", re.I)
# a thing a load or a hold stands by or under, which covers a part of the region: "over the spar", "under the door", "where the pin pushes"
_BY_A_THING = re.compile(r"\b(?:over|under|underneath|beneath|below|above|inside|outside|within|behind|beside|around|round|between|opposite|against|by|where|past|beyond|away\s+from)\s+(?:the|an?|its|our|two|each)\s+(?P<thing>[a-z][\w-]*(?:\s+[a-z][\w-]*){0,2})", re.I)
_WHERE_A_THING = re.compile(r"\s*where\s+(?:the|an?|its)\s+(?P<thing>[a-z][\w-]*)\s+(?!is\b|are\b|was\b|equals?\b|has\b)[a-z]+\b", re.I)
_NO_THING = _list("normal middle centre center whole full entire all own edge edges side sides face surface plate panel laminate coupon specimen skin boundary perimeter load loads force pressure weight test machine actuator "
                  "width length height thickness limit ultimate design same other plane axis direction given stated action influence effect wall frame ground")
_BOUNDS = frozenset({"edge", "edges", "frame", "wall", "boundary", "perimeter"})  # what a load can lie inside of or away from
_WITH_NO_PLACE = re.compile(  # words of the whole region that would read as a place: every point of it, a point of the boundary, an angle, an edge from its one end to its other
    r"\b(?:every|each|all|any)\s+(?:the\s+)?(?:single\s+)?(?:points?|nodes?|parts?)\b(?:\s+(?:of|on|along|in)\b)?|\bat\s+(?:a|any|each|every)\s+(?:boundary|edge)\s+(?:point|node)\b|\bat\s+right\s+angles\b|\bfrom\s+(?:corner\s+to\s+corner|end\s+to\s+end|top\s+to\s+bottom|left\s+to\s+right)\b", re.I)
_FEWER = re.compile(  # less than all of the region, whatever it is
    r"\b(?:nearly|almost|mostly)\s+(?:all|the\s+whole|half)\b|\bmost\s+of\b|\bevery\s+other\b|\d\s*(?:%|percent)\s+of\s+(?:its|the)\s+(?:height|length|width|area|edge|face|surface)\b|\bless\s+(?:at|on|near|towards?)\b|\bdeeper\b|\bring\s+load\b|\ba\s+line\s+of\b|\b(?:on|at)\s+one\s+(?:side|end)\b(?!\s+of\s+the\s+(?:plate|panel|laminate|coupon|specimen))|\bone\s+(?:side|end)\s+only\b|\baverag(?:e|es|ed|ing)\b"
    r"|\bat\s+(?:one|two|three|four|five|six|eight|ten|several|some|a\s+(?:few|single))\s+(?!times?\b|ends?\b|sides?\b|edges?\b|heights?\b)[a-z]+\b|\bin\s+(?:two|three|four|five|several|short|separate)\s+(?:\w+\s+)?(?:lengths|pieces|places|spots|runs|stretches)\b"
    r"|\bintermittent\w*|\bhere\s+and\s+there\b|\bin\s+(?:places|spots|patches)\b|\bevery\s+so\s+often\b|\bwherever\b|\bonly\s+where\b|\b(?:along|on|in)\s+a\s+(?:line|curve|row|grid|pattern)\b|\bapart\s+from\b|\bnone\s+of\s+it\b|\bas\s+(?:low|high|far)\s+as\b|\b(?:its|the)\s+tips?\b|\b(?:in|out)board\s+of\b", re.I)
# what presses, by its size, never what is pressed: "a 40 mm block presses the face", not "a plate with a 25 mm hole is pressed"
_A_PRESSER = re.compile(rf"\b(?:an?|one|the)\s+(?:(?!{_BODY}\b)[^,;])*?\d[\d.]*\s*(?:mm|cm|m|in)\b(?:(?!{_BODY}\b|\bthick)[^,;])*?(?<!\bis )(?<!\bare )(?<!\bbe )(?<!\bwas )(?<!\bbeing )\b(?:press|push|pull|load)(?:e?s)?\b"
                       rf"|\b(?:an?|one|the)\s+(?:(?!{_BODY}\b)[^,;])*?\d[\d.]*\s*(?:mm|cm|m|in)\b(?!\s+(?:long|wide|tall|high|thick|hole|opening|cut))(?:(?!{_BODY}\b|\b(?:thick|hole)\b)[^,;])*?"
                       r"\b(?:press|push|pull|load)ed\s+(?:up\s+|down\s+)?(?:on|onto|against|into|upon)\s+(?:the|its)\s+\w+(?!\s+by\b)", re.I)
# a change from one value to another is no stretch of the region: "raise the pressure from 3 to 5 kPa", "rotate it from 0 to 2 degrees"
_CHANGED = re.compile(r"(\b(?:increas|rais|reduc|lower|decreas|chang|ramp|bring|cut|tak|adjust|switch|rotat|turn|twist|tilt)(?:e|es|ed|ing|s)?\b[^;.]*?|\b(?:displacement|move|movement|rotation)\s+)"
                      r"\bfrom\s+[-+]?\d[\d.,]*\s*(?P<a>[a-z°/^²\d]+\s+)?to\s+(?=[-+]?\d[\d.,]*\s*(?P<b>[a-z°]*)(?P<after>[^;.]*))", re.I)
# the two values lie along the region: "from 2 to 5 kPa from left to right", "toward the top"
_ALONG_THE_WAY = re.compile(r"\bfrom\s+(?:the\s+|its\s+|one\s+)?[a-z]|\b(?:toward|towards|across|upwards?|downwards?)\b|\balong\s+(?:the|its)\b|\bwith\s+(?:the\s+)?(?:height|width|length|distance|[xyz])\b", re.I)


def _without_change(words: str, kind: str) -> str:
    """The words without "from 3 to 5 kPa" where both are the load's own values, the one before and the one now."""
    def value(m: re.Match[str]) -> str:
        lengths = any(re.fullmatch(r"mm|cm|m|in|inch|inches|ft", (m[unit] or "").strip(), re.I) for unit in ("a", "b"))
        along = _ALONG_THE_WAY.search(m["after"]) or kind != "move" and re.search(r"\balong\s+[xyz]\b", m["after"], re.I)
        return m[0] if along or lengths != (kind == "move") else m[1]
    return _CHANGED.sub(value, words)


_GRIPPED = re.compile(r"\b(?:grips?|clamps?|jaws?|pads?|blocks?|vi[cs]e|fixture)\s+(?:(?:that\s+)?is\s+|of\s+)?$", re.I)


def _own_patterns(region: str) -> dict[str, str]:
    """The words that place a hold, a move or a load at an end or a side of this region itself: `part` wherever they stand ("the lower left edge"),
    `after` only after the region's own name ("the left edge at both ends"), `later` in a later clause ("its top end is free", "but not at the top")."""
    side = region.split("-")[-1].lower()
    if region.startswith("Edge-"):
        across = "top|bottom|upper|lower" if side in ("left", "right") else "left|right"
        return {
            "part": rf"\b(?:{across})[- ]+{side}\s+edge\b|\b(?:its|of\s+the\s+{side}\s+edge)\s+(?:{across})\s+(?:end|half|part|side)\b|\b(?:{across})\s+end\s+of\s+(?:it|the\s+{side}\s+edge)\b",
            "after": rf"\b{side}(?:[- ]hand)?\s+edge\b.*?(?P<said>\b(?:at|on|along)\s+(?:(?:both|its|either)\s+(?:its\s+)?(?:two\s+)?(?:ends?|sides)|(?:the|its)\s+(?:{across})(?:\s+(?:end|half|part|side))?)\b(?!\s+edge))",
            "later": rf"\bits\s+(?:{across})\s+(?:end|half|part)\b|\b(?:{across})\s+end\s+(?:of\s+it\b|only\b|stays?\b)|\b(?:the|its|both)\s+(?:corners?|ends?)\s+(?:stay|remain|are\s+(?:left|free|held))\b|^\W*(?:but\s+)?(?:not|loosely|only|free|less|more|none|zero|[-+]?\d[\d.]*\s*[a-z°]*)\s+(?:at|on|near|towards?)\s+(?:the|its)\s+(?:{across})\W*$"}
    if region == "Hole":
        return {"part": r"\b(?:at|on)\s+(?:the|its)\s+(?:(?:left|right|top|bottom|bearing|loaded|far|near|one)(?:\s+(?:side|half|part))?)\b(?!\s+(?:tab|edge|face|surface))"}
    return {
        "part": r"\b(?:on|at|along|by|towards?)\s+(?:the|its)\s+(?:(?:left|right)\b(?!\s+(?:tab|grip))(?:\s+(?:side|half|edge|end|part))?|(?:top|bottom|outer|inner)\s+(?:edge|end|half|part)|edges?|sides)\b(?!\s+of\s+the\s+hole)|\b(?:left|right)\s+(?:side|half)\s+only\b",
        "later": rf"\b{_SIDE}\s+(?:side|half|part|end)\s+(?:only|(?:carries|sees|takes|gets|has)\s+(?:nothing|none|no\b))|^\W*(?:and\s+)?(?:dropping|falling|fading|dying|rising|growing|tapering|increasing|decreasing)\b.*\b(?:to|towards?|at|from)\b|^\W*(?:but\s+)?(?:nothing|none|zero|only|not)\s+(?:on|at|over)\s+(?:the|its)\b"}


def _of_its_own_length(words: str, region: str, kind: str) -> str | None:
    """The words that put it at an end or a side of the region itself, or None. A pressure on a face held at its edges is on all of the face."""
    own = _own_patterns(region)
    if found := re.search(own["part"], words, re.I):
        return found.group() if region.startswith("Edge-") or kind == "hold" or not _ANCHOR["hold"].search(words[:found.start()]) else None
    found = re.search(own["after"], words, re.I) if "after" in own else None
    return found["said"] if found else None


_WHOLE_SIDE = re.compile(  # a whole side of the plate, the plate by a name of its own, what its 0 degrees lie along
    rf"\b(?:on|from|at|to)\s+(?:its|the)\s+(?:outer|inner|upper|lower|top|bottom|front|back)\s+(?:side|face|surface|skin)\b|\bof\s+(?:the|a|an|my|our)\s+(?:[\w-]+\s+){{1,2}}{_BODY}\b|\b(?:with\s+)?0\s*(?:deg(?:rees?)?|°)\s+along\s+the\s+\w+", re.I)
_STILL_OF_IT = re.compile(r"\s*(?:where|up\s+to|as\s+far|from|below|above|between|near|apart|bar|save|except|leaving|starting|ending|beginning|over|along|at|it\s+(?:meets|joins|touches|ends|starts|stops))\b", re.I)
_VERBS = {  # where a clause turns from the plate it speaks of to what is done with it
    "hold": r"clamp\w*|fix(?:e[ds]|ing)?|pin(?:s|ned|ning)?|hing\w+|roller\w*|encastre\w*|built[- ]in|cantilever\w*|restrain\w*|hold\w*|held|lock\w*|support\w*|simply|kept|rests?|sits?",
    "pressure": r"press\w*|suction|vacuum|load(?:ed|s)?|push\w*|\d[\d.,]*\s*(?:[MkG]?Pa|psi|ksi|psf|bar|k?N/(?:mm|cm|m)\^?2)",
    "move": r"mov\w+|displac\w+|shift\w*|slid\w*|translat\w+|push\w*|pull\w*|stretch\w*|impos\w+|travel\w*", "turn": r"rotat\w+|turn\w*|twist\w*|tilt\w*"}
_ANCHOR = {kind: re.compile(rf"\b(?:{words})\b", re.I) for kind, words in _VERBS.items()}


_BY_PLACE = re.compile(r"\b[xyz]\s*=\s*\d[\d.]*\s*(?:mm|cm|m|in)?\b(?:\s*(?:and|,)\s*(?:[xyz]\s*=\s*)?\d[\d.]*\s*(?:mm|cm|m|in)?\b)*", re.I)
_AT_A_SIDE = re.compile(r"\b(?:at|near|towards?)\s+(?:the|its)\s+(?:left|right|top|bottom)\b(?!\s+(?:edge|side|tab|hand|end))", re.I)


def _one_slip(word: str) -> bool:
    """Whether a word is left, right, top or bottom with one letter missing, added, changed or swapped ("rigth")."""
    def cut(w: str) -> set[str]:
        return {w[:i] + w[i + 1:] for i in range(len(w))}
    return any(word != side and (sorted(word) == sorted(side) or word in cut(side) or side in cut(word)) for side in ("left", "right", "top", "bottom"))


_ITS_AXIS = re.compile(r"\b[xyz]\s*=?\s*$")


def _left_over(words: str, region: str, kind: str, first: bool) -> str | None:
    """The first word or number of a clause that this does not know to leave a hold, a move, a turn or a pressure on the whole of its region."""
    if kind != "hold" and region in _names(words) and (side := _AT_A_SIDE.search(words)):
        return side.group()
    if found := _of_its_own_length(words, region, kind) or _FEWER.search(words) or kind == "pressure" and _A_PRESSER.search(words):
        return found if isinstance(found, str) else found.group()
    if first:
        anchor = _ANCHOR[kind].search(words)
        named = min((m.start() for m in re.finditer(r"\b(?:(?:left|right|top|bottom)\s+)?(?:edges?|sides?|face|surface|tabs?|holes?)\b", words, re.I)), default=len(words))
        if anchor is None and region not in _names(words):
            return None  # a clause of the plate, its layup or its material
        start = min(anchor.start() if anchor else named, named)
        words = " " * start + words[start:]
    for place in re.finditer(r"\b(?:at|to|from|near)?\s*([xyz])\s*(?:=|at)\s*\d", words):
        if region in _names(words) and _along(region, place[1]) and not re.search(r"\b[xyz]\s*(?:=|at)\s*\d", words[:place.start()] + " " + words[place.end():]):
            return place.group().strip()
    for pattern in (_LAYUP, _SIZE_SAID, _MIDDLE, _WHOLE_EDGES, _WHOLE_SIDE, *((_PASSED,) if kind != "turn" else ())):
        words = _blank(pattern, words)
    if region not in _names(_LOOSE.sub(" ", words)):  # "fix the bottom and pull the top": the region itself is named without the word edge
        words = _blank(_LOOSE, words)
    words = re.sub(r"\b[a-z]+(?=\s+(?:edges?|sides?|tabs?)\b)", lambda m: " " * len(m.group()) if _one_slip(m.group().lower()) else m.group(), words, flags=re.I)
    sizes = 0
    for m in _NUMBER.finditer(words):
        if ends_at(_ITS_AXIS, words, m.start()):
            continue
        unit = _unit_beside(words, m.end())
        if unit is None or unit[0].dims != _LENGTH or not ends_at(_GRIPPED, words, m.start()) and ((said := _A_SIZE_OF.match(words, unit[1])) and said["thing"] is None or ends_at(_SIZE_OF, words, m.start())):
            continue
        sizes += 1
        if kind != "move" or sizes > 1 and not re.search(r"\bfrom\b|\binstead\b", words, re.I):
            return f"{m.group()} {unit[0].said}"
    for m in _BY_A_THING.finditer(words):
        out = re.match(r"inside|outside|away", m.group(), re.I) and kind != "move"
        if not (_NO_THING - _BOUNDS if out else _NO_THING) & set(m["thing"].lower().split()):
            return m.group()
    return None


def _along(region: str, axis: str) -> bool:
    """Whether a place given by its x, y or z is a point along the region, and not where the region itself lies: "x = 0" is the left edge, "y = 0" a point of it."""
    own = "x" if region in ("Edge-Left", "Edge-Right") else "y" if region in ("Edge-Bottom", "Edge-Top") else ""
    return axis.lower() not in (own, "z")


_SOME = r"(?:last|first|upper|lower|top|bottom|left|right|rest|remainder|half|third|quarter|corners?|ends?|middle|cent(?:re|er)|parts?|\d[\d.]*\s*(?:mm|cm|m|in|%|percent))"
_LEFT_FREE = r"(?:free|bare|loose|open|unloaded|unheld|clear|uncovered|untouched|alone|out)"
_ANOTHER_PART = re.compile(  # another clause that leaves a part of the region out, or says where the hold or the load is
    rf"\b{_LEFT_FREE}\s+(?:above|below|beyond|past)\b|\b(?:corners?|ends?|tips?)\s+(?:stays?|remains?|is|are)\s+(?:put|still|fixed|held|where)\b|^\s*(?:only|just|not|more|less|most(?:ly)?|mainly|chiefly)\b(?!\s+(?:in|along)\s+[xyz]\b|\s+(?:than|but)\b).*\b(?:{_SOME}|near|hole|all|it)\b"
    r"|^\s*(?:where\s+)?(?:the|its)\s+(?:holes?|tabs?|corners?|clamps?)\s+(?:is|are)\s*$", re.I)


_A_PART, _IS_FREE = re.compile(rf"\b{_SOME}\b", re.I), re.compile(rf"\b{_LEFT_FREE}\b", re.I)


def _leaves_a_part_out(words: str) -> bool:
    """Whether a clause leaves a part of the region out: by `_ANOTHER_PART`, or a part and "free" in one line of it, either one first. Looked for once a line."""
    def beside(one: re.Pattern[str], other: re.Pattern[str]) -> bool:
        line = -1  # where the last line looked at ends
        for found in one.finditer(words):
            if found.end() > line:
                line = end if (end := words.find("\n", found.end())) >= 0 else len(words)
                after = other.search(words, found.end())
                if after is None or after.start() <= line:
                    return after is not None
        return False
    return bool(_ANOTHER_PART.search(words)) or beside(_A_PART, _IS_FREE) or beside(_IS_FREE, _A_PART)


_RESULT_ASKED = re.compile(r"\b(?:sigma\w*|tau\w*|epsilon\w*|stress(?:es)?|strains?|deflections?|displacements?|fails?|failure|margin|find|report|tell|plot|show|how|what|which)\b", re.I)


_REST_FREE = re.compile(r"\b(?:the\s+)?(?:rest|others?|remaining\s+\w+)\s+(?:is\s+|are\s+|stays?\s+)?(?:free|loose|unheld|alone)\b", re.I)  # the other edges


def _another_part(text: str, pieces: list[_Piece], run: list[int], region: str, kind: str) -> str | None:
    """Another clause of the message that leaves a part of the region out ("The last 50 mm are free.", "The upper third is bare."), or says where ("where the hole is")."""
    for i in range(run[0] + 1, len(pieces)):
        part = _WITH_NO_PLACE.sub(" ", text[pieces[i].start:pieces[i].end])
        if _RESULT_ASKED.search(part) or kind == "hold" and _LOADED.search(part) and _NUMBER.search(part):
            continue
        if (later := _own_patterns(region).get("later")) and re.search(later, part, re.I) or _leaves_a_part_out(_REST_FREE.sub(" ", _blank(_WHOLE_EDGES, part))):
            return text[pieces[i].start:pieces[i].end].strip()[:60]
    return None


_A_LENGTH = re.compile(r"\(?\s*(?<!\d)(?<!\d[.,])(?P<n>\d[\d.,]*+)\s*-?\s*(?P<u>mm|cm|m|in|inch(?:es)?|ft)\b(?:[- ]+long)?\s*\)?", re.I)


_OF_OTHER_EDGES = re.compile(r"\b(?:short|shorter|long|longer|other)\s+(?:edges|sides|ends)\s*,?\s*$", re.I)
_IS_A_PLACE = re.compile(r"(?:=|\b(?:at|to|from|between|and))\s*$", re.I)


def _without_own_length(text: str, region: str, sizes: dict[str, float] | None) -> str:
    """The message without the edge's own length beside its name: "the left edge (350 mm)", "the 120 mm sides". One after "at", "to" or "from" is a place on it."""
    if not sizes or not region.startswith("Edge-"):
        return text
    for m in reversed(list(_A_LENGTH.finditer(text))):
        own = _own_sizes(sizes, region, not (re.match(r"\s*(?:edges|sides|ends)\b", text[m.end():], re.I) or ends_at(_OF_OTHER_EDGES, text, m.start())))
        unit, number = read_unit(m["u"]), number_of(m["n"])
        if unit and number is not None and not ends_at(_IS_A_PLACE, text, m.start()) and any(abs(float(number) * unit.size / size - 1) < 1e-6 for size in own if size):
            text = text[:m.start()] + " " + text[m.end():]
    return text


def part_reason(sentence: str, quote: str, region: str, kind: str, sizes: dict[str, float] | None = None) -> str | None:
    """Why a pressure, a move, a turn or a hold cannot be put on the whole of its region: the words said of it name a part of it, or a change
    along it. `kind` is pressure, move, turn or hold. A box the engineer drew is a part already, and its own name says none."""
    own_name = None if _OWN_REGION.match(region) else re.compile(rf"(?<![\w-]){re.escape(region)}(?![\w-])", re.I)
    clean = (lambda words: own_name.sub(" ", words)) if own_name else (lambda words: words)
    text, said = _told(clean(sentence)), _told(clean(quote)).strip(" ;")
    text, said = _without_own_length(text, region, sizes), _without_own_length(said, region, sizes).strip(" ;")
    if region.startswith("Edge-") and region not in _names(text):  # "along x = 0 and 200 mm it is held": the edges are named by where they lie
        text, said = _blank(_BY_PLACE, text), _blank(_BY_PLACE, said)
    if spots := re.search(r"\bhere\s+and\s+there\b|\bin\s+(?:places|spots|patches)\b", said or text, re.I):
        return f"the sentence says “{spots.group()}” of the {kind} on {region}, which may be a part of it or a change along it, and a {kind} here is on the whole of it"
    pieces = _pieces(text)
    within = [m.span() for m in re.finditer(re.escape(said), text, re.I)] if said else []
    quoted = [i for i, p in enumerate(pieces) if any(p.start < b and a < p.end for a, b in within)] or list(range(len(pieces)))
    names = [_names(text[p.start:p.end]) for p in pieces]
    chosen = [i for i in quoted if region in names[i]] or [i for i in quoted if not names[i]] or quoted
    spread = kind == "pressure" and bool(_SINE.search(text))
    for i in chosen:
        # the piece itself, and what goes on from it with no other region or matter of its own
        run = [i]
        for j in range(i + 1, len(pieces)):
            words = text[pieces[j].start:pieces[j].end]
            still = j == i + 1 and pieces[j].sentence == pieces[i].sentence and bool(_STILL_OF_IT.match(words)) and not re.match(r"\s*(?:over|along|at|on)\s+(?:the|its|all|both)\s+(?:other\s+)?(?:left|right|top|bottom|four|two|edges?)\b", words, re.I)
            if not still and (kind == "hold" and _LOADED.search(words) or _ASKED.match(words.strip()) or (names[j] and region not in names[j]) or _OTHER_MATTER.search(words) and not re.match(r"\s*(?:it|this|that|only)\b", words, re.I)):
                break
            if pieces[j].sentence != pieces[i].sentence and not (_SAYS_MORE.match(words) or _OF_THE_LOAD.match(words.strip())):
                break
            run.append(j)
        ours = region in names[i] or bool(_ANCHOR[kind].search(text[pieces[i].start:pieces[i].end]))  # else a clause of the plate, its layup or its material
        for j in run:
            words = text[pieces[j].start:pieces[j].end]
            words = _SINE_SHAPE.sub(" ", _SINE_FALLS.sub(" ", _SINE_FORMULA.sub(" ", words))) if spread else words
            words = _without_change(words, kind)
            words = _ASKED.split(_CUTOUT.sub(" ", _RESULT.sub(" ", _HALF_A_UNIT.sub(" ", words))))[0]
            if load := _THE_LOADS.search(words):  # "clamped on all edges under 5 kPa in the middle": each its own half
                if kind == "hold" and re.search(r"\w", words[:load.start()]):
                    words = words[:load.start()]
                elif kind == "pressure" and not re.search(r"\bpress|\bsuction|\bpush|\bof\s+the\s+(?:face|surface|plate)\b", words[:load.start()], re.I):
                    words = words[load.start():]
            words = _WITH_NO_PLACE.sub(" ", re.sub(r"\bin\s+place\s+of\b", " ", words, flags=re.I))
            rest = _around(words, 0, len(words), region, False)[0]
            rest = re.sub(r"\b(?:strips?|patch)\b", " ", rest, flags=re.I)
            found = _PLACE.search(rest) or next((m for m in (p.search(words) for p in (_PART_OF, _SOME_OF, _A_PLACE, _STRETCH, _ALONG_FROM)) if m), None)
            odd = found.group().strip() if found else None if spread or not ours else _left_over(words, region, kind, j == i)
            if odd:
                return f"the sentence says “{odd}” of the {kind} on {region}, which may be a part of it or a change along it, and a {kind} here is on the whole of it"
        if ours and (where := _WHERE_A_THING.match(text, pieces[i].end)) and where["thing"].lower() not in _NO_THING:
            return f"the sentence says “{where.group().strip()}” of the {kind} on {region}, which may be a part of it or a change along it, and a {kind} here is on the whole of it"
        if ours and not spread and (more := _another_part(text, pieces, run, region, kind)):
            return f"the sentence says “{more}” of the {kind} on {region}, which may be a part of it or a change along it, and a {kind} here is on the whole of it"
    return None


def page_patterns() -> dict[str, object]:
    """The patterns of a part of a region as the page reads them from `lib/plate-part-words.json`, so both hold the same words."""
    named = {"partOf": _PART_OF, "someOf": _SOME_OF, "aPlace": _A_PLACE, "stretch": _STRETCH, "result": _RESULT, "cutout": _CUTOUT, "asked": _ASKED, "halfAUnit": _HALF_A_UNIT,
             "sineShape": _SINE_SHAPE, "sineFalls": _SINE_FALLS, "alongFrom": _ALONG_FROM, "atASide": _AT_A_SIDE, "fewer": _FEWER, "presser": _A_PRESSER, "byAThing": _BY_A_THING,
             "whereAThing": _WHERE_A_THING, "withNoPlace": _WITH_NO_PLACE, "layup": _LAYUP, "sizeSaid": _SIZE_SAID, "middle": _MIDDLE, "wholeEdges": _WHOLE_EDGES, "wholeSide": _WHOLE_SIDE,
             "heldAt": _ANCHOR["hold"]}
    regions = ("Edge-Left", "Edge-Right", "Edge-Top", "Edge-Bottom", "Hole", "Face")
    js = lambda source: source.replace("(?P<", "(?<")  # noqa: E731
    return {"patterns": {name: js(pattern.pattern) for name, pattern in named.items()}, "own": {region: {k: js(v) for k, v in _own_patterns(region).items()} for region in regions},
            "noThing": sorted(_NO_THING), "bounds": sorted(_BOUNDS)}
