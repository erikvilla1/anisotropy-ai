"""What a load of the message is on (ADR-0248): the whole joint, or one bolt, one row, one strap of it. A load goes into a solver as the whole joint's only where its own sentence lets it, and as one
bolt's only where its words say one bolt; where they say neither, the engineer is asked. The words here can only refuse: what none of them knows is asked for and never taken for the whole."""

from __future__ import annotations

import re

from .bolted_words import _BOLT, Written, _clause

_ONE = r"(?:bolt|fastener|rivet|pin|screw)\b"
_JOINING = r"(?:rows?|groups?|patterns?|joints?|joined|laps?|splices?|connections?|lines?|circles?|repairs?)\b"
_ATTRIBUTE = (r"(?:diam\w*|dia\b|size|holes?|material|spacing|pitch|heads?|shanks?|steel|(?:shear|bearing|tension|tensile)?\s*(?:strength|stress|allowable|modulus|area)|"
              r"(?:shear|bearing)\s+(?:strength|stress|allowable))")
_MID = r"(?:(?!and\b|or\b|but\b|of\b|joints?\b|splices?\b|plates?\b|sheets?\b)[\w./%-]+\s+)"
_A_BOLT = re.compile(rf"\b{_ONE}(?!['’]?s?[\s-]+(?:{_JOINING}|{_ATTRIBUTE}))", re.I)  # one of them, not a joint of them and not one's size
_LENGTH = r"(?<![\d./])[\d./]++\s*-?\s*(?:mm|cm|m|in|inch(?:es)?)\b"
_WIDTH_UNIT = r"(?:unit|mm|cm|m|metre|meter|millimet\w+|in|inch)\b"
_PLATE = r"(?:plates?|sheets?|skins?|straps?|laminates?|lugs?|patch(?:es)?|covers?|members?|adherends?|bars?|panels?|fittings?|doublers?|webs?|flanges?|parts?)\b"
_EACH_BARE = re.compile(rf"\b(?:each|every|apiece|individually|separately|respectively)\b(?!\s+(?:of\s+(?:the\s+)?)?(?:\w+\s+){{0,2}}(?:{_PLATE}|ends?\b))(?!\s+{_LENGTH})|\bper\b(?!\s+{_WIDTH_UNIT})"
                        rf"|\b(?:one|any|either|both|all|some|two|three)\s+of\s+(?:them|these|those)\b|\bea\b|\ba\s*-?\s*piece\b|_(?:{_ONE}|hole\b)|\bhole\s+(?:load|force)\b|\b(?:the|at\s+the)\s+hole\s+(?:is|sees|carries|takes)\b|\b[A-Z]bolt\b|\bindividual\s+(?:load|force)|\b(?:the|a)\s+shank\b|\ba\s+single\s+one\b"
                        rf"|\b(?:critical|worst|most\s+(?:highly\s+)?loaded|end)\s+(?:one|{_ONE})", re.I)
_ROW = re.compile(r"\brows?\b", re.I)
_HOLE = re.compile(r"\b(?:each|every|per|one|a|any|into\s+the|through\s+the|on\s+the)\s+(?:[\w.-]+\s+){0,2}hole\b(?!\s+(?:diam|size|of\s+\d))", re.I)
_HALF = re.compile(r"(?<!and a )(?<!one and )\b(?:half|halves)\b|\b[A-Z]\w{0,3}\s*/\s*2\b|\b(?:quarter|fourth|third|\d+\s*(?:%|per\s?cent))\s+of\s+the\s+(?:load|total|whole)", re.I)
_TIMES = re.compile(r"(?<![\w.])\d{1,2}\s*[x×*]\s*$")  # "4 x 10 kN" is the load of one of four
_SIDE_NOUN = r"(?:straps?|covers?|cover\s+plates?|splice\s+plates?|sides?|faces?|bond(?:\s*-?\s*lines?)?|bonds|glue\s*-?\s*lines?|(?:adhesive|glue|bond)\s+layers?|films?|interfaces?|laps|overlaps?|(?:shear\s+)?planes?|(?:outer|outside)\s+(?:plates?|parts?|sheets?|members?|adherends?|laminates?|ones?))\b"
_ONE_SIDE = re.compile(rf"\b(?:each|every|per|either|one|a\s+single|any|an?)\s+(?:of\s+(?:the\s+)?)?(?:(?!and\b|of\b|joint\b)[\w./-]+\s+){{0,3}}(?:{_SIDE_NOUN}|{_PLATE})|\b{_SIDE_NOUN}[^.,;:?]*?\b(?:each|apiece|individually|separately)\b(?!\s+{_LENGTH})"
                       rf"|\b(?:top|bottom|upper|lower|left|right|first|second|other)\s+(?:{_SIDE_NOUN}|{_PLATE}|one\b)|\beach\s+one\b|\bea\b|\bapiece\b|\ba\s+piece\b|\bper\s+(?:\w+\s+)?surface\b", re.I)
_SIDES = re.compile(rf"\b{_SIDE_NOUN}", re.I)

_BEARS = r"(?:carr(?:y|ying)|tak(?:e|ing)|see(?:ing)?|hold(?:ing)?|transfer(?:ring)?|transmit(?:ting)?|bear(?:ing)?|pass(?:ing)?|resist(?:ing)?|feel|support(?:ing)?|react(?:ing)?|share)\b"  # as several of them do
_CARRIES = (r"(?:(?:must|has\s+to|have\s+to|should|shall|will|can|is\s+to|are\s+to|needs?\s+to)\s+)?(?:safely\s+)?(?:carr(?:y|ies)|takes?|sees?|holds?|transfers?|transmits?|bears?|passes|pass|resists?|supports?|reacts?|feels|gets|has|have"
            r"|(?:is|are|be|being)\s+(?:\w+ly\s+)?(?:loaded|pulled|stretched|tensioned|tested|worked|subjected|under|in)|under|pulled|loaded)\b")
_WHOLE_NOUN = r"(?:joint|splice|connection|lap|assembly|repair|(?<!bolt )(?<!rivet )group)\b"
_ITSELF = rf"(?:{_WHOLE_NOUN}|(?:middle|inner|centre|center|central|main)\s+(?:plate|sheet|part|member|adherend|laminate|strap|bar)\b)"
_START = r"(?:^|[,;:()\n]|\b(?:when|if|while|as|and|that|where|because|but|so|since|whereas)\b)\s*"
_FEW = r"(?:(?!each\b|every\b|per\b|bolts?\b|rivets?\b|fasteners?\b|pins?\b|screws?\b|rows?\b|half\b|and\b|which\b|that\b)[^\s,;:()]+\s+)"
_TIED = re.compile(rf"{_START}(?:(?:the|this|that|a|an|our|its|whole|complete)\s+){{0,2}}(?:(?!of\b|in\b|on\b|at\b|for\b|per\b|another\b|other\b)[\w./%-]+\s+){{0,3}}?{_WHOLE_NOUN}\s+(?:(?:with|of|has|made\s+with)\s+(?:(?!each\b|every\b|per\b|that\b|which\b|half\b|one\b)[^\s,;:()]+\s+){{1,9}}?)?{_CARRIES}\s+{_FEW}{{0,6}}$", re.I)
_TIED_MIDDLE = re.compile(rf"{_START}(?:the|a)\s+{_ITSELF}\s+{_CARRIES}\s+{_FEW}{{0,6}}$", re.I)
_ON_IT = re.compile(rf"^\W*(?:(?:load|force|pull|tension|in\s+tension|in\s+shear|acts?|is|applied|pulls)\s+){{0,3}}(?:on|to|across|through|by)\s+(?:the|this)\s+(?:(?:whole|bolted|riveted|bonded|pinned)\s+)?{_ITSELF}", re.I)
_LOAD = r"(?:loads?|forces?|pull|(?:tension|shear)(?!\s+(?:strength|stress|allowable|area|modulus|planes?|and\s+bearing)))"
_TOTAL = re.compile(rf"\b(?:total|whole|overall|entire|full)\s+(?:(?:applied|tensile|shear|axial|design|limit|ultimate|working|service)\s+){{0,2}}(?:{_LOAD}\s*)?(?:(?:of|is|on\s+the\s+joint\s+is|on\s+it\s+is|=|:)\s*)?(?:about\s+)?$", re.I)
_TOTAL_AFTER = re.compile(rf"^\s*(?:{_LOAD}\s+)?(?:in\s+all|in\s+total|total|altogether|overall|all\s+together|between\s+them|on\s+the\s+whole\s+joint)\b", re.I)
_SHARED = re.compile(r"\b(?:shared|split|divided|spread|distributed)\s+(?:\w+ly\s+)?(?:by|among|amongst|between|across|over|through)\b", re.I)
_HOW_MANY = re.compile(rf"\bhow\s+many\s+(?:\S+\s+){{0,4}}?{_BOLT}\b|\bnumber\s+of\s+(?:\S+\s+){{0,3}}?{_BOLT}\b", re.I)
_BOLTS_BEAR = re.compile(rf"\b{_BOLT}\b(?!['’]?s?\s+(?:{_JOINING}|holes?))\s+(?:(?:in|of)\s+(?:the|this|a)\s+(?:\w+\s+)?{_WHOLE_NOUN}\s+)?(?:(?!and\b|or\b|but\b|to\b|joints?\b|splices?\b|plates?\b|sheets?\b|in\s+total\b)[\w./%-]+\s+){{0,6}}?{_BEARS}", re.I)
_ON_BOLTS = re.compile(rf"\b{_LOAD}\b[^.;?]{{0,40}}?\b(?:on|in|through|into|to|for|of|at|by|per)\s+(?:(?!and\b|joints?\s|plates?\s)[\w./%'’-]+\s+){{0,4}}?{_BOLT}\b(?!['’]?s?\s+(?:{_JOINING}|holes?|bearing))|\b{_BOLT}(?:['’]s?)?\s+(?:shear\s+)?{_LOAD}\b(?!\s+(?:strength|stress|allowable|area))", re.I)
_SPEAKS_OF_LOAD = re.compile(rf"\b(?:{_LOAD}|carr(?:y|ies|ying|ied)|takes?|sees?|holds?|transfers?|transmits?|bears|kN|lbf?|kips?|N)\b", re.I)
_SIZE_OF = re.compile(r"^(?!\s*(?:on|for|at|in|through|to|into|per|which|with)\b).*\b(?:is|are|has|have)\b.*\d\s*-?\s*(?:mm|cm|in|inch|MPa|GPa|ksi|psi|Msi)\b", re.I | re.S)  # "each bolt is 7 mm in diameter"
_STRESS_ONLY = re.compile(r"^(?!.*(?:\bloads?\b|\bforces?\b|\d\s*(?:k?N|lbf?s?|kips?)\b)).*\d\s*(?:[kMG]Pa|[kM]si|psi)\b", re.I | re.S)  # "the bolts hold 290 MPa" is a strength
_PRONOUN = re.compile(r"^\W*(?:it|they|them|this|these|those|that|both|all|one|which|and|also|there)\b", re.I)
_ASKS = re.compile(r"^\W*(?:what|which|how|find|give|calculate|compute|determine|does|do|is|will|can|check|tell|show|work\s+out)\b", re.I)
_LAYOUT = re.compile(
    rf"\b(?:rows?\W+(?:each\s+(?:of|with|has|have|having|holding)|of|with|has|have)\s+[\w-]++\s+(?:\S++\s+){{0,3}}?{_BOLT}(?:\s+each)?|[\w-]++\s+(?:\S++\s+){{0,3}}?{_BOLT}\s+(?:in|per|to)\s+(?:each|every|a|one|the)?\s*(?:single\s+)?row|{_BOLT}\s+per\s+row|(?:each|every)\s+row\s+(?:of|with|has|have|holds)\s+[\w-]+(?:\s+{_BOLT})?"
    rf"|(?:in|with)\s+(?:one|a|a\s+single|\w+)\s+rows?|(?:one|a|a\s+single)\s+rows?\s+of\s+(?:\S++\s+){{0,3}}?{_BOLT})\b"
    rf"|\b(?:straps?|covers?|plates?|doublers?|sheets?|patch(?:es)?|one|ones)\s+(?:(?!carr|with\b|and\b)[\w./-]++\s+){{0,4}}(?:on|to|at|over)\s+(?:each|either|both)\s+(?:of\s+(?:its|the)\s+)?(?:sides?|faces?)\b"
    rf"|{_LENGTH}\s*(?:thick|wide|long|deep)?\s*(?:each|apiece)\b(?!\s+(?:carr|tak|see|hold|bear))|\bper\s+cent\b", re.I)  # how it is set out, which says nothing of a load
_SENTENCE = re.compile(r"(?:[.?!](?!\d)(?=\s|$)|\n)")
_CUT = re.compile(r"[;:()]|,(?!\d{3})|\s(?:and|but|while|whereas)\s", re.I)


def _sentences(text: str) -> list[tuple[int, int]]:
    out, start = [], 0
    for m in _SENTENCE.finditer(text):
        out.append((start, m.end()))
        start = m.end()
    return [(a, b) for a, b in [*out, (start, len(text))] if text[a:b].strip()]


def _bare(words: str) -> str:
    """The words without how the joint is set out, each blotted out in its place."""
    return _LAYOUT.sub(lambda m: "~" * len(m[0]), words)


def _of_one_bolt(words: str) -> bool:
    return bool(_A_BOLT.search(words) or _HOLE.search(words) or _EACH_BARE.search(words))


def _parts(words: str) -> list[str]:
    """The pieces of a sentence between its commas, brackets and "and"."""
    out, start = [], 0
    for m in _CUT.finditer(words):
        out.append(words[start:m.start()])
        start = m.end()
    return [*out, words[start:]]


def _in_part(words: str, sides: bool) -> bool:
    """Whether a sentence speaks of one bolt, or of one side, in any piece of it that is not just a size."""
    says = (lambda one: bool(_ONE_SIDE.search(one) or _HALF.search(one))) if sides else (lambda one: _of_one_bolt(one))
    return any(says(one) and not (_SIZE_OF.search(one) and not _SPEAKS_OF_LOAD.search(one)) for one in _parts(words)) or not sides and bool(re.search(r"\b(?:each|every)\b[^.;?]{0,40}\bof\s+(?:the\s+|these\s+|those\s+)?(?:\S+\s+){0,3}?" + _BOLT + r"\b", words, re.I))


def _subject(before: str) -> str:
    """What a piece with no subject of its own goes on about: the first thing the sentence names."""
    things = [(m.start(), kind) for kind, found in (("bolts", re.compile(rf"\b{_BOLT}\b(?!['’]?s?\s+(?:{_JOINING}|holes?))", re.I)), ("row", _ROW), ("side", _SIDES), ("whole", re.compile(rf"\b(?:{_WHOLE_NOUN}|{_PLATE})", re.I))) if (m := found.search(before))]
    return min(things, default=(0, ""))[1]


_STRICT_SIDE = re.compile(rf"\b(?:each|every|per|either|one|a\s+single|half)\s+(?:of\s+(?:the\s+)?)?(?:(?!and\b|of\b|joint\b)[\w./-]+\s+){{0,2}}(?:{_SIDE_NOUN}|{_PLATE})", re.I)
_NO_LOAD_TOLD = re.compile(r"\b(?:torqued?|tightened|preload\w*|made\s+(?:of|from)|steel|titanium|alumini?um|I\s+(?:need|want)|looking\s+for|protrud\w+|countersunk|fills?|fits?)\b", re.I)
_A_FORCE = re.compile(r"(?<![\w.])[\d.,]*\d\s*(?:k?N|MN|lbf?s?|kips?)\b(?!\s*[-·*]?\s*m\b)", re.I)
_SHARE_IT = re.compile(rf"^\W*(?:(?:the|these|those|all|its)\s+)*(?:[\w-]+\s+){{0,3}}?{_BOLT}\s+(?:all\s+)?(?:share|split|divide)\s+(?:it|this|that|the\s+(?:load|force|pull))\b", re.I)


def shared_by_all(place: Written, text: str) -> bool:
    """Whether the next sentence says that the bolts share the load: "A bracket carries 10 kN. 4 pins share it equally." It is the whole of them all."""
    return bool(_SHARE_IT.match(text[next((b for a, b in _sentences(text) if a <= place.start < b), len(text)):]))


def _beside_says(spans: list[tuple[int, int]], at: int, text: str, bolts: bool, sides: bool) -> bool:
    """Whether the sentence right before or right after a load's own says each bolt or each side, with or without a word of a load: "The joint carries 10 kN. That is per bolt."
    A question, a size, a strength, what a thing is made of, and a sentence with a load of its own do not count."""
    for n in (at - 1, at + 1):
        if not 0 <= n < len(spans):
            continue
        one = _bare(text[slice(*spans[n])])
        one = aside[0] if n > at and (aside := re.match(r"\s*\([^()]*\)", one)) else one  # "10 kN. (per bolt) What is the margin?"
        if one.rstrip().endswith("?") or _ASKS.search(one) or _NO_LOAD_TOLD.search(one) or _A_FORCE.search(one) or re.search(r"\d\s*-?\s*(?:mm|cm|in|inch(?:es)?|MPa|GPa|ksi|psi|Msi)\b", one, re.I) and not re.search(rf"\b{_LOAD}\b", one, re.I):
            continue
        if bolts and _of_one_bolt(one) or sides and _STRICT_SIDE.search(one):
            return True
    return False


def whole(place: Written, text: str, bolts: bool, sides: bool) -> bool:
    """Whether a load may be the whole joint's by its own sentence. `bolts`: the joint has more than one, or may have; `sides`: it has two shear planes or two bonds, or may have."""
    spans = _sentences(text)
    at = next((n for n, (a, b) in enumerate(spans) if a <= place.start < b), 0)
    a, b = spans[at]
    says = _bare(text[a:place.start]) + text[place.start:place.stop] + _bare(text[place.stop:b])
    before, after = says[:place.start - a], says[place.stop - a:]
    clause = _clause(says, Written(place.start - a, place.stop - a, place.quantity, place.value, place.bare))
    ahead = [text[c:d] for n, (c, d) in enumerate(spans) if n != at]
    told = [one for one in map(_bare, ahead) if not one.rstrip().endswith("?") and not _ASKS.search(one) and _SPEAKS_OF_LOAD.search(one) and not _STRESS_ONLY.search(one)]
    tie = _TIED.search(before) or _TIED_MIDDLE.search(before) if sides or not bolts else _TIED.search(before)
    led = tie is not None and re.search(r"\b(?:on|for|at|in|through|to|into|per|with)\s+(?:each|every|a|one|any|the)\s+[^,;:()]*[,;:(]?\s*$", before[:tie.start() + 1], re.I)
    tied = tie is not None and not led and not _in_part(after, False) and not (sides and _in_part(after, True)) and not _ROW.search(clause.after) and not re.search(rf"\b(?:at|on|in|through|to|into|by)\s+(?:[\w.-]+\s+){{0,3}}{_BOLT}\b", clause.after, re.I)
    tied = tied or bool(_ON_IT.search(after)) and not _in_part(says, False) and not (sides and _in_part(says, True))
    if _TIMES.search(before) and (bolts or sides) or (bolts or sides) and _beside_says(spans, at, text, bolts, sides):
        return False
    if tied and not _HALF.search(clause.text):
        return True
    total = bool(_TOTAL.search(before) or _TOTAL_AFTER.search(after))
    no_subject = not re.search(rf"\b(?:{_LOAD}|{_BOLT}|{_PLATE}|{_WHOLE_NOUN}|it|they|this|these)\b", clause.before, re.I) and bool(re.search(r"\w", clause.before))
    subject = _subject(before) if no_subject else ""
    previous = _bare(text[slice(*spans[at - 1])]) if at else ""
    carried_on = bool(_PRONOUN.search(says)) and not re.search(rf"\b(?:{_BOLT}|{_PLATE}|{_WHOLE_NOUN})\b", before, re.I)
    if sides:
        if _in_part(says, True) or not total and (_SIDES.search(clause.text) and not re.search(rf"\b{_WHOLE_NOUN}", clause.text, re.I) or subject == "side"):
            return False
        if not total and any(_in_part(one, True) for one in told) or carried_on and (_ONE_SIDE.search(previous) or _subject(previous) == "side"):
            return False
    if bolts:
        if _in_part(says, False) or _HALF.search(clause.text) or not total and _ROW.search(clause.text) or re.search(r"\b(?:on|in|for|at)\s+(?:the\s+)?(?:\w+\s+){0,2}rows?\W*$", before[:len(before) - len(clause.before)], re.I):
            return False
        if total or _SHARED.search(after) and re.search(rf"\b{_BOLT}\b", after, re.I):
            return True
        if _BOLTS_BEAR.search(says) or _ON_BOLTS.search(says) and not _HOW_MANY.search(says) or subject in ("bolts", "row") or re.search(rf"^[^,;:]*\b(?:at|on|in|through|to|into)\s+(?:the\s+|these\s+|all\s+)?(?:[\w.-]+\s+){{0,2}}{_BOLT}\b", after, re.I) and not _HOW_MANY.search(says):
            return False
        if any(_of_one_bolt(one) or _BOLTS_BEAR.search(one) or _ON_BOLTS.search(one) for one in told):
            return False
        if carried_on and (_of_one_bolt(previous) or not re.match(r"\W*it\b", says, re.I) and _subject(previous) in ("bolts", "row")):
            return False
        if re.search(rf"\b{_BOLT}\b", says, re.I) and not re.search(rf"\b(?:{_WHOLE_NOUN}|{_PLATE})", says, re.I) and not _HOW_MANY.search(says):
            return False
    return True


def one_bolts(place: Written, text: str) -> bool:
    """Whether a load's own words put it on one bolt, all of it."""
    spans = _sentences(text)
    at = next((n for n, (a, b) in enumerate(spans) if a <= place.start < b), 0)
    a, b = spans[at]
    says, previous = _bare(text[a:b]), _bare(text[slice(*spans[at - 1])]) if at else ""
    before, after = says[:place.start - a], says[place.stop - a:]
    if _TOTAL.search(before) and not _of_one_bolt(says) or _TOTAL_AFTER.search(after) or _TIED.search(before) and not _of_one_bolt(after) or re.search(r"\b(?:per|each|every|one|a)\s+(?:shear\s+)?plane\b", says, re.I) or _HALF.search(says):
        return False
    if _A_BOLT.search(says) or re.search(rf"\b{_BOLT}\s+{_LOAD}\b", says, re.I):
        return True
    if _EACH_BARE.search(says) or _HOLE.search(says):
        return bool(re.search(rf"\b{_BOLT}\b", f"{previous} {says}", re.I))
    return bool(_PRONOUN.search(says)) and _of_one_bolt(previous)


__all__ = ["one_bolts", "shared_by_all", "whole"]
