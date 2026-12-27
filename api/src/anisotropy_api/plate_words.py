"""Whether a plate's load stands in words of a known plain form, step by step (ADR-0101 amendment 20).

`plain_reason` finds the part of the message that names the step's own region, holds the number to the unit written there, and takes the load only
where every word around it is one this knows. A word it does not know, a length, a "per" or a "/" left beside a total, or a part of the edge, is a
reason to ask: nothing has to be on a list of bad words to be caught. The page's reader (lib/load-units.ts) asks by the same rule of a load per length."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import NamedTuple

from .proposals import _NUMBER, number_of
from .units_kept import _LENGTH, _LINE, Unit, _tidy, _unit_beside, places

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
_PASSED = re.compile(r"[-+]?\d[\d.,]*\s*(?:°\s*[CF]?|deg(?:rees?|s)?\b(?:\s*[CF]\b)?|[CFK]\b|s\b|sec(?:onds?)?\b|min(?:utes?)?\b|h(?:ours?|rs?)?\b|mm/min\b|(?:\w+\s+)?(?:steps?|increments?|cycles?|times\s+faster|plies|ply|layers?)\b)", re.I)
_SHARE = re.compile(  # a percent, a fraction, a side of a coordinate or a factor: the load is not the one written, or not on the whole edge
    r"\d\s*(?:%|pct\b|percent\b|per\s+cent\b)|[½¼¾⅓⅔⅛]|\d\s+of\s+(?:the|its|it)\b|(?<![\w./])\d+\s*/\s*\d+(?![\w/])|\b[xyz]\s*(?:[<>≤≥]=?|=)\s*[-+]?\d|(?:[x×*]|\btimes|\bmultiplied\s+by|\bdivided\s+by|\bfactor(?:ed)?(?:\s+(?:of|by|is|=))?|\bscaled(?:\s+(?:by|to))?)\s*\d[\d.,]*(?!\s*(?:mm|cm|m|in|inch(?:es)?|ft)\b)"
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
_QUESTION = re.compile(r"^\s*(?:(?:and|then|please|also)\s+)*(?:what|which|how|where|find|report|tell|give\s+me|show|plot|calculate|compute|check|solve|run|mesh|analy[sz]e|do|does|is|will)\b"
                       r"|\b(?:stress(?:es)?|strains?|deflections?|displacements?|fails?|failure|margin|criterion|modulus|material)\b", re.I)
_THE_PLATE = re.compile(r"\b(?:plate|laminate|panel|coupon|specimen|hole|layup|lay-up|ply|plies|thick|thickness|diameter)\b", re.I)
_KIND_WORDS = re.compile(r"^\W*(?:please|thanks?(?:\s+you)?|ok(?:ay)?|cheers|hi|hello|now|first|next|then)?\W*$|^\W*(?:(?:both|all|each)\s+)?(?:(?:in|carrying|under)\s+)?(?:pure\s+)?(?:tension|compression|shear)\W*$"
                         r"|^\W*(?:with\s+)?0\s*(?:deg(?:rees?)?|°)\s+(?:is\s+)?(?:along|in)\b|^\W*(?:make|set)\s+(?:it|the\s+plate)\s+\d[\d.]*\s*(?:mm|cm|m|in|inch(?:es)?)\s+(?:long|wide|thick)\W*$", re.I)
_POINTS_BACK = re.compile(r"\b(?:it|that|this|(?:the|this)\s+(?:line\s+)?(?:load|force|tension|pull)|loaded)\b", re.I)


def _says_more(text: str, pieces: list[_Piece], spot: _Spot) -> bool:
    """Whether another part of the message may say more of a load per length ("The loaded length is 70 mm.", "Double it.")."""
    for i, piece in enumerate(pieces):
        part = text[piece.start:piece.end]
        if i == spot.piece or _KIND_WORDS.match(part) or _QUESTION.search(part) and not _SHARE.search(_PASSED.sub(" ", part)):
            continue
        units = [unit[0] for m in _NUMBER.finditer(text, piece.start, piece.end) if (unit := _unit_beside(text, m.end()))]
        back = bool(_POINTS_BACK.search(part)) or bool(_SHARE.search(_LAYUP.sub(" ", _PASSED.sub(" ", part))))
        if any(_related(unit, "force") or _related(unit, "pressure") for unit in units) and (_names(part) or _THE_PLATE.search(part)) and not back:
            continue  # another load, on its own region
        if _HOLDS.search(part) and _names(part) and not back:
            continue
        if _THE_PLATE.search(part) and not back and not re.search(r"\bonly\b", part, re.I):
            continue
        if any(unit.dims == _LENGTH for unit in units) and i < spot.piece and any(_THE_PLATE.search(text[p.start:p.end]) for p in pieces if p.sentence == piece.sentence) and not back:
            continue  # "a plate 120 mm wide, 350 mm long, ..."
        if i < spot.piece and not units and not back and not re.search(r"\d|\b(?:only|half|twice|double|per)\b", part, re.I):
            continue  # what is said before the load, with no number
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
    clear = "".join(" " if any(a <= piece.start + i < b for a, b in layups) else c for i, c in enumerate(words))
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


def _around(text: str, start: int, end: int, region: str, line: bool, own_at: int = -1) -> tuple[str, list[Unit | None]]:
    """A piece without its numbers, their units and the names of its regions, and the numbers in it that are not a size of the plate or a rate."""
    rest, at = "", start
    others: list[Unit | None] = []
    layups = [m.span() for m in _LAYUP.finditer(text, start, end)]
    for m in _NUMBER.finditer(text, start, end):
        if m.start() < at or any(a <= m.start() < b for a, b in layups):
            continue
        unit = _unit_beside(text, m.end())
        stop = min(unit[1], end) if unit else m.end()
        size = unit is not None and unit[0].dims == _LENGTH and (_DESCRIBES.match(text, stop) or _DESCRIBED.search(text[start:m.start()]))
        if not size and m.start() != own_at:
            others.append(unit[0] if unit else None)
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
    return re.sub(rf"\b(?:and/or|x/y|{_SIDE}/{_SIDE})\b", " ", rest, flags=re.I), others


def _hinted(rest: str, others: list[Unit | None], line: bool) -> str | None:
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
    if line and _says_more(text, pieces, spot):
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
            if not _OTHER_MATTER.search(part) and (hint := _hinted(rest, others, line)):
                return reasons[hint]
        elif not loads and _IT_IS.match(part) and _by_number(text, other, region, line, -1, sizes, home):
            return reasons["part"]
        elif line and not loads and re.match(r"\s*(?:it|this|that|(?:the|this)\s+(?:line\s+)?(?:load|force|tension|pull))\b", part, re.I) and not _OTHER_MATTER.search(part) and _unread(rest, line):
            return reasons["part"]
        elif not _OTHER_MATTER.search(part) and not loads and _OF_THE_LOAD.search(part) and (not _names(part) or region in _names(part)) and (hint := _hinted(rest, others, line)):
            return reasons[hint]
    return None
