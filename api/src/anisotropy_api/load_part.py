"""Which part of a joint a load of the message is on, before it is stated as the whole joint's (ADR-0236 amendment 12, ADR-0184 amendment 53).

A joint's load is the whole joint's: all its bolts together, both straps of a double lap. A message often gives one bolt's, one row's or one strap's, and taken as the whole joint's that reads several times too strong.
`loads` reads the words round each load a plan states. The whole load is worked out from one part's only where a plain, whole phrase puts it on every such part ("each bolt carries 12 kN", "12 kN per row") and nothing
beside it changes which part, how many of them or which shear plane; every other word for a part is asked of the engineer. The rest is answered, and the page says beside every yes what the load was taken as."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .bolted_words import _BOLT, _METALS, Written, _clause, _places, _shown, written_in
from .direct_loads import _A_BOLT as _SINGLE_BOLT, _ASKS, _CARRIES, _PLATE, _SIDE_NOUN, _TIMES, _sentences, shared_by_all, whole
from .message_text import LIST_REACH, ends_at
from .worked_values import worked_entry

LOADS = ("applied.force", "applied.load", "applied.shear", "applied.shear_force", "design.force", "design.load")

_A_BOLT = rf"(?:{_BOLT}|holes?)\b(?!\s+(?:groups?|patterns?|lines?|rows?|columns?|joints?|laps?|splices?|connections?|circles?|pitch(?:es)?|spacings?|diameters?)\b)"
_AN_ADJECTIVE = r"(?:(?!(?:of|and|or|in|on|at|to|for|with|by|from|the|is|are|has|have|does|do|carr(?:y|ies)|takes?)\b)[\w.%-]+\s+)"  # "each of the four 8 mm steel bolts"
_OF_THEM = r"(?:of\s+)?(?:(?:the|these|those|its|their|your|our|my)\s+)?"
_EACH_BOLT = (rf"(?:(?:(?:each|every|any)(?:\s+(?:single|one))?|(?:one|a)\s+single)\s+{_OF_THEM}|one\s+of\s+{_OF_THEM}){_AN_ADJECTIVE}{{0,3}}{_A_BOLT}"
              rf"|{_BOLT}\s+(?:(?:is|are|have|has|will|must|can|should)\s+)?each\b")
_ONE_BOLT = rf"(?:the|a|an|one|any|another)\s+{_AN_ADJECTIVE}{{0,2}}(?!holes?\b)(?!\w+s\b){_A_BOLT}(?!['’]?s?\s+holes?\b)"  # "the most loaded bolt", and not "the bolts"
_EACH_ROW = rf"(?:(?:each|every)(?:\s+one)?|any\s+one)\s+{_OF_THEM}{_AN_ADJECTIVE}{{0,2}}(?:rows?|lines?|columns?)\b"
_ON_ONE_AFTER = {what: re.compile(rf"^(?:(?!\d|\b(?:{_BOLT}|joint|splice|lap|connection|whole|total|share[ds]?|split|spread|divided|distributed|equally|evenly|between|among(?:st)?|if|when|with|what|how|which|does|do|will)\b)[^,;])"
                                  rf"{{0,40}}?\b(?:per|on|onto|in|into|to|for|through|at|by|across|over|from|via)\s+(?:{words})", re.I) for what, words in (("bolt", f"{_EACH_BOLT}|{_ONE_BOLT}"), ("row", _EACH_ROW))}
_PER = {what: re.compile(rf"^\s*(?:(?:k?N|lbf?s?|kips?|load|force|shear)\s*)?(?:/|per\b|each\b)\s*{_AN_ADJECTIVE}{{0,2}}(?:{words})", re.I) for what, words in (("bolt", _A_BOLT), ("row", r"(?:rows?|lines?|columns?)\b"))}
_BOLT_LOAD = re.compile(rf"\b(?:{_BOLT}\s+(?:load|force)s?|(?:load|force|shear)\s+per\s+{_AN_ADJECTIVE}{{0,2}}{_A_BOLT})\s*(?:of|is|are|=|:|comes?\s+to)?\s*(?:about\s+|up\s+to\s+)?$", re.I)
_APIECE = re.compile(r"^\s*(?:(?:of\s+)?(?:load|force|shear)\s+)?(?:each|apiece|a\s+piece)\b(?!\s+(?!way|time|in|with|at|on|under|as|when|if|for|from|through)[a-z])", re.I)
_LAST_NAMED = re.compile(rf"\b(?:(?P<row>rows?|lines?|columns?)|(?P<bolt>{_BOLT}|holes?)|(?P<other>plates?|sheets?|skins?|straps?|members?|sides?|ends?|legs?|lugs?|flanges?|covers?|cheeks?|faces?))\b", re.I)
# between a bolt and its load: no other number, no joint, nothing that shares the load out and no word that only sets the bolt beside the load
_NO_LINK = re.compile(r"\d|\b(?:joints?|splices?|laps?|connections?|whole|total|if|when|where|because|since|as|(?<!designed )(?<!sized )(?<!rated )for|without|from|share[ds]?|split|it|they|others?|rest|lost|missing|gone|br(?:eaks?|oken)|fails?|remov\w+|of\s+(?:the|a|an|this|that)|plates?|(?:is|are|has|have|made)\s+(?:of\s+)?(?:an?\s+)?"
                      rf"{_METALS})\b|(?<!is )(?<!are )(?<!works )(?<!loaded )\b(?:under|with)\b", re.I)
_LOADED = re.compile(r"^\s+(?:\w+\s+){0,2}?(?:carr(?:y|ies|ying)|tak(?:es?|ing)|sees?|feels?|transfers?|bears?|pass(?:es)?|transmits?|loaded|gets?|reacts?|supports?|works?|is|has)\b", re.I)
_ASKED_FOR = re.compile(r"\b(?:what|which|how|find|calculate|compute|work\s+out|determine|tell|give|show|want|need)\b(?:(?!\b(?:if|when|where|with|that|given|assuming|once)\b).)*$", re.I)
_ASKED_AFTER = re.compile(rf"\b(?:does|do|did|will|would|can|could|should|must|is|are|shares?\s+(?:of|on|in|for))\s+$|{_ASKED_FOR.pattern}", re.I)
_IN_ALL = re.compile(r"(?<!of the )(?<!of a )\b(?:in\s+all|in\s+total|total|altogether|overall|whole\s+joint)\b", re.I)


def _on_one(sentence: str, place: Written) -> str | None:
    """What a load's own words put it on where that is not the whole joint: "bolt" for each bolt, one of them or its hole, "row" for each row; None where they do not say."""
    clause = _clause(sentence, place)
    before, after = clause.before, clause.after
    if _IN_ALL.search(clause.text):
        return None
    if _APIECE.match(after):
        near = [*_LAST_NAMED.finditer(sentence, sentence.rfind(". ", 0, place.start) + 1, place.start)][-1:] or [*_LAST_NAMED.finditer(after)][:1]
        if near and near[0].lastgroup != "other":
            return near[0].lastgroup
    if not before.strip() and (named := re.search(r"([^.;:?!,]*):\s*$", sentence[:place.start])):
        before = f"{named[1]} "  # "Load on each bolt: 10 kN"
    if aside := re.search(r"(?:^|[.;:?!]\s)([^.;:?!,]*),[^.;:?!,]*,\s*$", sentence[:place.start - len(before)]):
        before = f"{aside[1]} {before}" if _LOADED.match(f" {before.lstrip()}") else before  # "Each bolt, an 8 mm one, carries 10 kN"
    if (load := _BOLT_LOAD.search(before)) and not ends_at(_ASKED_AFTER, before, load.start(), LIST_REACH) or re.match(rf"\s*{_BOLT}\s+(?:load|force)s?\b", after, re.I):
        return "bolt"
    for what, words in (("bolt", rf"{_EACH_BOLT}|^per\s+{_AN_ADJECTIVE}{{0,2}}{_A_BOLT}"), ("row", _EACH_ROW)):
        if _PER[what].match(after) or re.match(rf"\s*(?:is|goes)\s+(?:what\s+)?(?:{words})", after, re.I) or _ON_ONE_AFTER[what].match(after) and not _ASKED_FOR.search(before):
            return what
        for m in re.finditer(rf"\b(?:{words})", before, re.I):  # what it is a part of and whose load it is stand between it and its load: "each bolt in the joint", "each bolt's share"
            link = re.sub(r"^(?:['’]s\s+(?:own\s+)?(?:load|force|share|shear)\b|\s+(?:of|in|on)\s+(?:the|this|that|each|a)\s+(?:\w+\s+)?(?:joint|splice|lap|connection|row|patch|group|pattern)\b)", "", before[m.end():], flags=re.I)
            counted = re.search(rf"{_BOLT}\s+(?:in|on|to|per|across|along|for)\s+$", before[:m.start()], re.I) or re.search(r"\brows?\s+(?:of|with)\s+[\w.-]+\s+(?:[\w.-]+\s+)?$", before[:m.start()], re.I)  # "two bolts in each row", "2 rows of 2 bolts each"
            beside = link.strip().lower() == "at" and before[:m.start()].strip()  # "check each bolt at 10 kN"
            if not counted and not beside and not _NO_LINK.search(link) and not ends_at(_ASKED_AFTER, before, m.start(), LIST_REACH):
                return what
    one = re.search(rf"(?:^\s*(?:(?:so|then|now|here|if|when|where|only|say|suppose|assume|that)\s+)*|(?P<load>\b(?:load|force|shear)\s+(?:on|in|of|per|at|for|through|into)\s+))(?:{_ONE_BOLT})", before, re.I)
    if one and not _NO_LINK.search(before[one.end():]) and not ends_at(_ASKED_AFTER, before, one.start(), LIST_REACH) and (one["load"] or _LOADED.match(before[one.end():])):
        return "bolt"
    return None




_OF_IT = r"(?:hold|take|carry|bear|see|feel|get|support|transfer|transmit|pass|react|resist|withstand|stand|handle|survive|manage|endure|sustain|cope\s+with|stand\s+up\s+to|deal\s+with|live\s+with)"
_DOES = r"\b(?:does|do|did|will|won|would|can|could|should|must|may|is|are)(?:n?['’]t)?\s+"
_AND_HOLDS = (  # and right behind the part that it holds a load, which follows
    r"\s+(?:(?:in|of)\s+(?:the|this|that|our)\s+(?:\w+\s+)?(?:joint|splice|lap|connection|row|patch|group|pattern)\s+)?(?:(?!(?:at|under|when|if|the|in|fewer|less|more|size|joint|group|pattern|that|which)\b)\w+\s+){0,2}?"
    rf"(?:{_OF_IT}|be\s+(?:loaded|pulled)\s+(?:to|with|by)|up\s+to|(?:fine|ok|okay|safe|good|happy|strong\s+enough|enough|able)\s+(?:with|for|to\s+{_OF_IT}))\s+(?:(?:an?|the|its)\s+(?:(?!(?:joint|total|whole|overall|combined|entire)\b)\w+\s+)?(?:load|force|pull|shear)\s+of\s+)?(?:(?:up\s+to|about|around|roughly|the|its|a|full)\s+){{0,2}}$")
_OF_WHAT = r"(?:(?:of\s+)?(?:the|these|those|its|our)\s+(?:\w+\s+)?)"
_OTHER_BOLT = r"(?!(?:and|or|in|of|joint|fewer|less|more|extra|\w+er)\b)"
_ASKED_OF_ONE = re.compile(  # a question of whether one bolt or row, or each, holds the load, which is then that one's: "does each bolt hold 4 kN?"; "does each bolt hold at 40 kN?" is of the joint under it, and "would a 10 mm bolt hold 40 kN?" of a size
    rf"{_DOES}(?:"
    rf"(?:each|every|one|any(?:\s+one)?|a\s+single)\s+(?:(?:single\s+|one\s+)?of\s+(?:them|{_OF_WHAT}(?:{_BOLT}|(?P<rows>rows)))|(?:{_OTHER_BOLT}(?!{_BOLT}\b|rows?\b)[\w.-]+\s+){{0,3}}?(?:(?!\w+s\b){_BOLT}|(?P<row>row)))(?:['’]s\s+\w+|\s+(?:holes?|shanks?))?"
    rf"|(?:an?|the)\s+(?:{_OTHER_BOLT}(?!{_BOLT}\b|rows?\b)[a-z][a-z-]*\s+){{0,2}}?(?:(?!\w+s\b){_BOLT}|(?P<a_row>row))|(?:they\s+|(?:all\s+)?{_OF_WHAT}?{_BOLT}\s+)?each)"
    rf"{_AND_HOLDS}", re.I)
_THE_WHOLES = re.compile(r"\s*(?:(?:load|force|pull)\s+)?(?:(?:on|over|across|through|for|of)\s+(?:the|this|our|all)\s+(?:\w+\s+)?(?:joint|splice|lap|connection|bolts|fasteners|rivets)\b|in\s+(?:all|total)\b(?!\s+(?:the\s+)?(?:\w+\s+)?(?:cases?|conditions?|directions?|situations?|flights?|temperatures?))|altogether\b|overall\b|total\b)", re.I)


def _asks(form: re.Pattern[str], sentence: str, place: Written) -> re.Match[str] | None:
    """The question ahead of a load, of one part that holds it, where the words behind the load do not make it the whole joint's."""
    a = next((a for a, b in _sentences(sentence) if a <= place.start < b), 0)
    return None if _THE_WHOLES.match(sentence, place.stop) else form.search(sentence[a:place.start])


def _asked_of_one(sentence: str, place: Written, rows: int) -> bool:
    """Whether a question asks if one bolt or row, or each of them, holds this very load: "does each bolt hold 4 kN?", "can one bolt take 4 kN?"."""
    found = _asks(_ASKED_OF_ONE, sentence, place)
    return bool(found) and (rows > 1 or not (found["row"] or found["rows"] or found["a_row"]))


# one of two sides: a strap's, a bond's or a shear plane's share of a joint that has two
_STRAP = (r"(?:(?<!middle )(?<!inner )(?<!central )(?<!main )(?:straps?|covers?|cover\s+plates?|splice\s+plates?)|bond(?:\s*-?\s*lines?)?|bonds|glue\s*-?\s*lines?|(?:adhesive|glue|bond)\s+layers?|films?|interfaces?|(?:shear\s+)?planes?"
          r"|(?:outer|outside)\s+(?:plates?|parts?|sheets?|members?|adherends?|laminates?|ones?))\b")
_ONE_OF_TWO = rf"(?:(?:each|every|either|one|a\s+single|any\s+one)(?:\s+one)?\s+{_OF_THEM}|(?:the|its)\s+(?:top|bottom|upper|lower|left|right|first|second|other)\s+){_AN_ADJECTIVE}{{0,2}}{_STRAP}"
_ON_STRAP_AFTER = re.compile(rf"^(?:(?!\d|\b(?:joint|splice|connection|whole|total|share[ds]?|split|spread|divided|distributed|equally|between|among(?:st)?|if|when|what|how|which|does|do|will)\b)[^,;]){{0,40}}?\b(?:per|on|onto|in|into|to|for|through|at|by|across|over|from|via)\s+{_ONE_OF_TWO}", re.I)
_PER_STRAP = re.compile(rf"^\s*(?:(?:load|force|shear)\s*)?(?:/|per\b|each\b)\s*{_AN_ADJECTIVE}{{0,2}}{_STRAP}", re.I)
_STRAPS_EACH = re.compile(rf"\b{_STRAP}[^.;?]*?\b(?:each|individually)\b", re.I)

# words for one part near a load that do not say whether the load is that part's
_EACH = r"(?:each|every|either|per|apiece|individual(?:ly)?|respectively|a\s+piece|ea\b\.?|(?:one|any)\s+of\s+(?:them|these|those)|a\s+single|half|halves)"
_PART_WORD = re.compile(rf"\b{_EACH}(?!\w)|\b(?!M\d)[A-Z]\w{{0,3}}\s*/\s*[2-9]\b"
                        rf"|\b(?:first|second|last|end|outer\w*|inner\w*)\s+row\s+(?:\w+\s+){{0,2}}?(?:carries|takes?|sees|gets|transfers|bears|holds)\b|\b(?:on|in|at|through)\s+(?:the\s+)?(?:first|second|last|end|outer\w*|inner\w*)\s+row\b|\b{_BOLT}\s+(?:no\.?\s*|number\s+)?\d\b(?!\s*(?:mm|cm|in|x|×))|\bon\s+one\s+{_BOLT}\b", re.I)
_NO_PART = re.compile(
    rf"\b(?:each|every|per)\s+(?:one\s+)?(?:of\s+)?(?:the\s+|its\s+|these\s+)?(?:\d[\d.]*\s*-?\s*(?:mm|cm|m|in|inch(?:es)?)\b\s*(?:-?\s*wide\s+)?)?(?:bays?|strips?|slices?|(?:unit\s+)?widths?|pitch(?:es)?)\b|\b(?:each|every|per)\s+\d[\d.]*\s*-?\s*(?:mm|cm|m|in|inch(?:es)?)\b"  # a force on so much of the width has its own question
    rf"|\b(?:each|every|per)\s+(?:lines?|columns?)\b|\b(?:each|both|either)\s+ends?\b|\bper\s+(?:cent|unit|mm|cm|m|metre|meter|inch|in)\b|\b(?:shared|split|divided|spread|distributed)\s+(?:\w+ly\s+)?(?:by|among|amongst|between|across|over|through)\s+(?:each|every)\b|\b(?:one\s+|a\s+)?(?:and\s+a\s+)half\b|\bhalf\s+(?:a|an|the)\s+(?:thickness|width|spacing|diameter|pitch)\b"
    rf"|(?:\d\s*-?\s*(?:mm|cm|m|in|inch(?:es)?)|\bM\d+)\s*(?:thick|wide|long|deep|in\s+diameter|bolts?|holes?)?\s*,?\s*(?:each|apiece|ea\b)"  # "8 mm each"
    rf"|\b(?:each|every)\s+(?:of\s+the\s+)?(?:[\w.-]+\s+){{0,3}}?(?:{_BOLT}|holes?|{_PLATE}|{_SIDE_NOUN})\s+(?:is|are|has|have|being|at)\s+(?:about\s+)?(?:an?\s+)?(?:M?\d[\d.]*\s*-?\s*(?:mm|cm|in|inch(?:es)?)?\b(?!\s*k?N\b)|{_METALS}|tight\w*|torqued|in\s+place|made\s+of\s+\w+\b)(?!\s*(?:,\s*)?(?:and\s+)?(?:must\s+|has\s+to\s+)?(?:carr(?:y|ies)|takes?|sees?|holds?|transfers?|bears?)\b)"
    rf"|\b(?:each|every)\s+(?:{_BOLT}|{_STRAP})\s+(?:M?\d[\d.]*\s*-?\s*(?:mm|cm|in|inch(?:es)?)?\b(?!\s*k?N\b)|(?:takes?|carries|gets?|has|bears?)\s+(?:its|an?|one|the\s+same)\s+(?:\w+\s+)?(?:share|part|half|third|quarter|fourth|fifth|sixth|eighth)|shares?\b)"
    rf"|\beach\s+other\b|\b(?:each|every|per)\s+{_BOLT}\s+(?:groups?|patterns?|circles?)\b"
    rf"|\b(?:each|every)\s*:\s*\d[\d.]*\s*(?:mm|in)\b|\bevery\s+\d[\d.]*\s*(?:mm|cm|in)\b"
    rf"|\b(?:{_BOLT}|holes?)\s*(?:,\s*)?(?:in|per|on|at|to|with)\s+(?:each|every|a\s+single|either)\s+(?:of\s+(?:its|the)\s+)?(?:\w+\s+)?(?:rows?|lines?|columns?|holes?|corners?|{_SIDE_NOUN}|{_PLATE})?"  # "two bolts in each row"
    rf"|\b(?:each|every)\s+(?:rows?|lines?|columns?|holes?)\s+(?:has|have|with|of|holds?|takes?)\s+(?:an?|one|two|three|four|five|six|\d+)\b(?!\s*k?N\b)|\brows?,?\s+(?:each\s+)?(?:of|with)\s+[\w-]+(?:\s+{_BOLT})?(?:\s+(?:in\s+)?each)?"
    rf"|\b(?:\d+|two|three|four|five|six)\s+{_BOLT}\s+each\b|\bbolts?\s+per\s+(?:row|line)\b|\b(?:{_PLATE}|{_SIDE_NOUN})\s+(?:[\w./-]+\s+){{0,3}}?(?:on|to|at|over)\s+(?:each|either)\s+(?:side|face)\b|\bwith\s+(?:every|each)\s+{_BOLT}\s+in\s+place\b", re.I)
_ABOUT = r"(?:loads?|forces?|share|stress(?:es)?|margins?|shear|bearing|strength|factor)"
_RESULT_ASKED = re.compile(  # what is wanted of each bolt under the load, and no load of its own
    rf"(?:\b(?:what|which|how|find|calculate|compute|work\s+out|determine|tell|give|show|want|need|check|size|pick)|(?:^\s*|[,;:]\s*|\b(?:and|so|then|but)\s+)(?:does|do|is|are|will|would|can|could))\b(?:(?!\b(?:if|when|where|with|that|given|assuming|once|under)\b)[^.;])*"
    rf"|(?:^|[.;:?!,])\s*(?:the\s+)?(?:shear\s+|bearing\s+)?{_ABOUT}\s+(?:\w+\s+)?(?:per|on|in|at|of|for)\s+(?:each|every)?\s*(?:{_BOLT}|holes?|rows?|{_STRAP})\s+(?:at|for|under|with)\b", re.I)
_FRAGMENT = re.compile(rf"^\W*(?:(?:that|this|it|which|these|those)\s+(?:load\s+|force\s+)?(?:is|was|are|acts?|goes)\s+)?(?:(?:the|a)\s+(?:load|force)\s+)?(?:(?:on|in|for|to|at|through)\s+)?{_EACH}(?!\w)", re.I)


_ASKED_OF_A_STRAP = re.compile(  # the same of one strap, bond or side of the two
    rf"{_DOES}(?:(?:each|every|one|either|any(?:\s+one)?|a\s+single)\s+(?:single\s+)?(?:of\s+{_OF_WHAT})?|(?:the\s+)?(?:top|bottom|upper|lower|left|right|first|second|other|front|back)\s+)(?:(?!(?:middle|inner|central|main)\b)[a-z][a-z-]*\s+){{0,2}}?"
    rf"(?:{_STRAP}|sides?|(?:outer|outside)\s+(?:plates?|parts?|sheets?|members?|adherends?|laminates?)){_AND_HOLDS}", re.I)


def _on_strap(sentence: str, place: Written) -> bool:
    """Whether a load's own words put it on one strap, one bond or one shear plane."""
    clause = _clause(sentence, place)
    before, after = clause.before, clause.after
    if _IN_ALL.search(clause.text):
        return False
    if _APIECE.match(after):
        named = [*re.finditer(rf"\b(?:{_STRAP}|{_PLATE}|{_BOLT}\b)", sentence[:place.start], re.I)][-1:]
        return bool(named and re.fullmatch(_STRAP, named[0][0], re.I))
    if _PER_STRAP.match(after) or _ON_STRAP_AFTER.match(after) and not _ASKED_FOR.search(before):
        return True
    if not before.strip() and (named := re.search(r"([^.;:?!,]*):\s*$", sentence[:place.start])):
        before = f"{named[1]} "
    for m in re.finditer(rf"\b(?:{_ONE_OF_TWO}|per\s+{_STRAP}|{_STRAP}\s+(?:(?:is|are|must|will|can)\s+)?each\b)", before, re.I):
        layout = re.search(r"\b(?:on|to|at|in)\s+$", before[:m.start()], re.I) and not re.search(r"\b(?:load|force|pull)\s+(?:on|to|at|in)\s+$|^\s*(?:on|in|at)\s+$", before[:m.start()], re.I)
        if not layout and not _NO_LINK.search(before[m.end():]) and not ends_at(_ASKED_AFTER, before, m.start(), LIST_REACH):
            return True
    return False


def _said_beside(sentence: str, place: Written) -> bool:
    """Whether a short sentence beside a load's own says it of one part: "The joint carries 10 kN. That is per bolt."."""
    spans = _sentences(sentence)
    at = next((n for n, (a, b) in enumerate(spans) if a <= place.start < b), 0)
    return any(0 <= n < len(spans) and _FRAGMENT.match(one := sentence[slice(*spans[n])]) and len(one.split()) <= 8 and not re.search(r"\d\s*-?\s*(?:mm|cm|in|MPa|GPa|k?N)\b", one) and not one.rstrip().endswith("?") for n in (at - 1, at + 1))


def _left_open(sentence: str, place: Written, bolts: bool, straps: bool) -> bool:
    """Whether a word for one part stands near a load without saying that the load is that part's: in the load's own sentence, or alone in the one beside it ("The joint carries 10 kN. That is per bolt.")."""
    spans = _sentences(sentence)
    at = next((n for n, (a, b) in enumerate(spans) if a <= place.start < b), 0)
    a, b = spans[at]
    if whole(place, sentence, bolts, straps):
        return False
    blot = lambda words, what: what.sub(lambda m: "~" * len(m[0]), words)  # noqa: E731
    says = blot(blot(sentence[a:b], _NO_PART), _RESULT_ASKED)
    if _TIMES.search(sentence[a:place.start]):
        return True
    clause = _clause(says, Written(place.start - a, place.stop - a, place.quantity, place.value, place.bare))
    near = says if not re.search(r"\b(?:joint|splice|connection|assembly)\b", clause.text, re.I) else clause.text  # a clause that names the joint is of the joint
    if near != says and (re.match(rf"\W*(?:on|per|at|in|for|through|to)\s+{_EACH}(?!\w)", says[place.stop - a:], re.I) or re.match(rf"\s*(?:on|at|in|for|through|to)\s+{_EACH}(?!\w)[^,;:]*,", says, re.I)):
        near = says  # "The joint carries 10 kN, on each bolt."
    for m in _PART_WORD.finditer(near):
        rest = near[m.end():]
        plate = re.match(rf"\s+(?:of\s+(?:the\s+)?)?(?:[\w-]+\s+){{0,2}}?(?:{_PLATE}|sides?\b)", rest, re.I)
        if plate and not straps:  # each plate of a single lap carries the whole load
            continue
        named = [*_LAST_NAMED.finditer(near, 0, m.start())][-1:]
        if not straps and re.match(r"(?:each|apiece)\b\W*$", near[m.start():], re.I) and named and named[0].lastgroup == "other":  # "The plates carry 10 kN each"
            continue
        return True
    return _said_beside(sentence, place)


# ------------------------------------------------------------------------------------------------------------- a plain, whole phrase for every part
_NUMBERS = {word: n for n, word in enumerate("two three four five six seven eight nine ten eleven twelve".split(), start=2)}
_N = rf"(?P<n>\d{{1,3}}|{'|'.join(_NUMBERS)})"
_JOINT = r"(?:joint|splice|lap|connection)"
_PARTS = {"bolt": _BOLT, "row": r"rows?", "strap": r"(?:straps?|cover\s+plates?|splice\s+plates?|outer\s+(?:plates?|parts?|members?|sheets?|adherends?))",
          "bond": r"(?:straps?|cover\s+plates?|splice\s+plates?|outer\s+(?:plates?|parts?|members?|sheets?|adherends?)|bond(?:\s*-?\s*lines?)?|bonds|glue\s*-?\s*lines?|(?:adhesive|glue|bond)\s+layers?|films?)",
          "half": r"(?:straps?|cover\s+plates?|splice\s+plates?|outer\s+(?:plates?|parts?|members?|sheets?)|halves|half|sides?)"}
_BEARS = (r"(?:(?:now|then|still|must|will|shall|should|has\s+to|have\s+to|is\s+to|are\s+to|needs?\s+to)\s+){0,2}(?:carry|carries|takes?|sees?|transfers?|transmits?|feels?|gets?|bears?|pass(?:es)?|reacts?|has|have|carrying|taking|seeing"
          r"|(?:(?:is|are)\s+)?(?:now\s+)?(?:loaded|subjected|pulled)\s+(?:to|by|with)|(?:is|are)\s+(?:now\s+)?(?:under|carrying|taking))")
_A_LOAD = r"(?:(?:an?|the)\s+)?(?:(?:shear|pull(?:ing)?|applied)\s+)?(?:load|force|shear|pull)"
_ABOUT_IT = r"(?:(?:about|around|roughly|approximately|approx\.?|some)\s+)?"
_END = r"(?:\s+(?:of\s+)?(?:load|force|shear)|\s+in\s+shear)?(?:\s+(?:now|instead|too))?\s*"
# the only words that may lead up to the phrase; any other may change what it says ("in the middle row each bolt ...")
_LEADS = (r"(?:(?:now|then|so|and|also|but|here|today|if|when|where|suppose|supposing|assume|assuming|say|let|with|what|what's|which|is|are|does|do|it|its|the|this|our|a|an|joint|splice|lap|connection|margins?|hold|holds|fails?|safe|still|will|would|that|happens?"
          r"|please|again|instead|check|for|at|under|we|i|there|have|has|load|loads|loaded|loading|force|pull|applied|apply|change|raise|lower|increase|reduce|set|put|make|to|of|be|goes|ok|survive|carry|carries|failure|mode|first|plate)[,:]?\s+)*")
_CAN_IT = rf"(?:can\s+(?:it|the\s+{_JOINT}|this\s+{_JOINT})\s+(?:carry|take|hold)\s+)"


def _plain_forms(part: str) -> re.Pattern[str]:
    """The phrases that put a load, written ¤, on every one of a joint's bolts, rows or straps."""
    in_it = rf"(?:\s+(?:in|of)\s+(?:the|this|our)\s+{_JOINT})?"
    each = lambda n: rf"(?:each|every)(?:\s+(?:single|one))?(?:\s+of\s+(?:the\s+|these\s+|those\s+|its\s+|our\s+)?(?:{_N.replace('<n>', f'<{n}>')}\s+)?)?\s*\b{part}{in_it}"  # noqa: E731
    several = lambda n: rf"(?:(?P<{n}_both>both)\s+|(?:all\s+)?(?:of\s+)?(?:the\s+|these\s+|its\s+|our\s+)?(?:{_N.replace('<n>', f'<{n}>')}\s+)?)(?:the\s+)?{part}{in_it}"  # noqa: E731
    is_ = r"(?:\s*(?:=|:)|\s+(?:is|of|becomes|comes\s+to|(?:goes|rises|drops|falls)(?:\s+(?:up|down))?\s+to)(?:\s+now)?|\s+now\s+is)?\s*"
    forms = (rf"{_LEADS}{each('a')}\s+{_BEARS}\s+(?:{_A_LOAD}\s+of\s+)?{_ABOUT_IT}¤{_END}",
             rf"{_LEADS}{several('b')}\s+each\s+{_BEARS}\s+(?:{_A_LOAD}\s+of\s+)?{_ABOUT_IT}¤{_END}",
             rf"{_LEADS}{several('c')}\s+{_BEARS}\s+(?:{_A_LOAD}\s+of\s+)?{_ABOUT_IT}¤\s+(?:each|apiece){_END}",
             rf"(?:{_LEADS}|{_CAN_IT}){_ABOUT_IT}¤(?:\s+(?:load|force|shear|pull))?(?:\s*/\s*|\s+per\s+){part}(?:\s+(?:is|acts)(?:\s+applied)?)?{_END}",
             rf"{_LEADS}{_ABOUT_IT}¤(?:\s+(?:load|force|shear|pull))?\s+(?:(?:is|acts|goes|passes)\s+)?(?:on|onto|in|into|through|at|to|for)\s+{each('d')}{_END}",
             rf"{_LEADS}{_A_LOAD}\s+(?:per\s+{part}|(?:on|in|at|for|through)\s+{each('e')}){is_}{_ABOUT_IT}¤{_END}",
             rf"(?:{each('f')}|per\s+{part})\s*:\s*{_ABOUT_IT}¤{_END}")
    return re.compile(rf"\W*(?:{'|'.join(forms)})\W*", re.I)


_PLAIN = {part: _plain_forms(words) for part, words in _PARTS.items()}
_PIECE = re.compile(r"[;()\n]|,(?!\d{3})|\s(?:and|but|while|whereas|so|because|since)\s", re.I)
_RANK = (r"(?:first|second|third|fourth|fifth|sixth|last|end|outer(?:most)?|inner(?:most)?|middle|mid|cent(?:re|er|ral)|leading|lead|trailing|edge|corner|critical|worst|most|least|highest|lowest|hardest|heaviest|nearest|closest|furthest|farthest"
         r"|top|bottom|upper|lower|left|right|front|rear|back|inside|outside|other|next|remaining|weakest|strongest)")
_PICKED = (rf"\b{_RANK}(?:[\s-]+(?!and\b|or\b|the\b|of\b)[\w-]+){{0,2}}?[\s-]+(?:{_BOLT}|holes?|rows?|lines?|columns?|ones?)\b(?!\s+(?:size|diameter|spacing|fails?|shears?|breaks?))"
           rf"|\b(?:{_BOLT}|holes?|rows?)\s+(?:no\.?\s*|number\s+|#\s*)?(?:\d{{1,2}}\b(?!\s*(?:mm|cm|in|x|×|k?N|rows?|{_BOLT}))|[A-H]\b|one\b|two\b|three\b)"
           rf"|\b(?:{_BOLT}|holes?|rows?)\s+(?:that\s+is\s+|which\s+is\s+)?(?:at|in|near(?:est)?|next\s+to|closest\s+to|furthest\s+from|farthest\s+from|by|on)\s+(?:to\s+)?(?:the\s+|an?\s+|either\s+|each\s+|one\s+)?(?:\w+\s+)?{_RANK}\b")
_ONE_PICKED = re.compile(_PICKED, re.I)
_TWO_SIDES = (rf"(?:\bplanes?\b|\b(?:each|every|per|either|one|both|a\s+single|top|bottom|upper|lower|left|right|first|second|other|the|a|its)\s+(?:of\s+(?:the\s+|its\s+)?)?(?:(?!and\b|of\b|{_BOLT}|rows?\b|joint\b)[\w./-]+\s+){{0,2}}?"
              r"(?:straps?|covers?|cover\s+plates?|splice\s+plates?|sides?|faces?|hal(?:f|ves)|outer\s+\w+|outside\s+\w+)\b|/\s*(?:planes?|straps?|sides?)\b|\bhalf\b)")
_SIDED = re.compile(_TWO_SIDES, re.I)
# what stands in the words beside a plain phrase and changes which part it is of, how many carry it, or whether it is the load at all
_NARROWS = re.compile(rf"{_PICKED}|{_TWO_SIDES}|\b(?:each|every|per|one|a|that|this|the|in|on)\s+(?:\w+\s+)?(?:row|line|column|pair)\b|\b(?:pairs?|except|excluding|apart\s+from|other\s+than|not|alone|others|more|extra|additional|further|on\s+top"
                      rf"|preload\w*|clamp\w*|torque\w*|at\s+most|up\s+to|at\s+least|allowable|capacity|rated|limit\s+of|already|before|without)\b|\b(?:only|just)\s+(?:in|on|for|at|the|one|two|to)\b|\bthe\s+rest\b(?!\s+(?:stays?|is\s+(?:the\s+)?(?:same|unchanged|as)|as\b|of\s+the\s+joint))", re.I)
_A_BOLT_BESIDE = re.compile(rf"\b(?:{_BOLT}|holes?)\b(?!\s+(?:stays?|(?:is|are)\s+(?:still\s+)?(?:the\s+same|unchanged|as\b)))", re.I)  # "per bolt", "both bolts see that": a row's or a strap's load may be each bolt's
_A_SIZE = re.compile(r"\d\s*-?\s*(?:mm|cm|m|in|inch(?:es)?|[kMG]?Pa|[kM]si|psi|%)(?![\w])", re.I)


def _plain(sentence: str, place: Written, part: str, count: int | None) -> bool:
    """Whether a load stands in a plain, whole phrase for every bolt, row or strap (`part`, of which the joint has `count`), with nothing beside it that says otherwise."""
    spans = _sentences(sentence)
    at = next((n for n, (a, b) in enumerate(spans) if a <= place.start < b), 0)
    a, b = spans[at]
    start = max((m.end() for m in _PIECE.finditer(sentence, a, place.start)), default=a)
    cut = _PIECE.search(sentence, place.stop, b)
    stop = cut.start() if cut else b
    said = _PLAIN[part].fullmatch(f"{sentence[start:place.start]}¤{sentence[place.stop:stop]}")
    if not said:
        return False
    for name, value in said.groupdict().items():
        if value and count is not None and (2 if name.endswith("_both") else _NUMBERS.get(value.lower()) or int(value) if value.isdigit() or value.lower() in _NUMBERS else count) != count:
            return False  # "each of the two bolts" of six
    beside = [sentence[slice(*spans[n])] for n in (at - 1, at + 1) if 0 <= n < len(spans)]
    beside = [one for one in beside if not one.rstrip().endswith("?") and not _ASKS.search(one)]
    pieces = [piece for words in (sentence[a:start], sentence[stop:b], *beside) for piece in _PIECE.split(words) if piece and not _A_SIZE.search(piece)]
    return not any(_NARROWS.search(piece) or part not in ("bolt", "half") and _A_BOLT_BESIDE.search(piece) for piece in pieces if not _ASKS.search(piece))


_ITS_PLANE = r"(?:its\s+|the\s+)?(?:two\s+)?shear\s+planes?"
_THROUGH_BOTH = re.compile(rf"\s*,?\s*(?:(?:taken\s+)?(?:through|across|over|on|at)\s+both\s+(?:of\s+)?{_ITS_PLANE}(?:\s+(?:together|combined|in\s+total))?|\(?both\s+{_ITS_PLANE}\s+(?:together|combined)\)?)(?=\W*(?:$|[.;?]))", re.I)
_AT_EACH = re.compile(rf"\s*,?\s*(?:and\s+)?(?:(?:(?:on|at|in|through)\s+)?(?:each|every)\s+(?:one\s+)?(?:of\s+)?{_ITS_PLANE}|(?:/|per)\s*{_ITS_PLANE})(?=\W*(?:$|[.;?]))", re.I)


def _which_planes(sentence: str, place: Written, part: str, count: int | None) -> str | None:
    """In double shear, which of its two readings a plain load on each bolt or row says itself, right behind it: "through both its shear planes" or "at each shear plane"; None where it says neither, and is asked about."""
    for what, says in ((f"{part}_both", _THROUGH_BOTH), (f"{part}_plane", _AT_EACH)):
        found = says.search(sentence, place.stop)
        if found and not re.search(r"[.;?](?:\s|$)", sentence[place.stop:found.start()]):
            rest = sentence[:found.start()] + sentence[found.end():]
            if _plain(rest, place, part, count) and not _SIDED.search(rest[_sentence_at(rest, place)]):
                return what
    return None


def _sentence_at(sentence: str, place: Written) -> slice:
    """Where the sentence of a load stands."""
    return slice(*next(((a, b) for a, b in _sentences(sentence) if a <= place.start < b), (0, len(sentence))))


_NOT_ITS_LOAD = re.compile(  # a bolt named for something else than the load it carries: its size, its place, one lost, one to be picked
    rf"\b(?:one|a|an|another|any|no)\s+(?:\w+\s+)?{_BOLT}\s+(?:fewer|less|more|every\s+\d[\d.]*\s*(?:mm|cm|in)|at\s+(?:each|every)\s+\w+|in\s+(?:each|every)\s+\w+|per\s+\w+)|\b{_BOLT}\s+(?:is\s+|are\s+|has\s+|have\s+|may\s+|can\s+)?(?:lost|missing|gone|removed|broken|breaks?|fails?|shears?|joins?|holds\s+them)\b"
    rf"|\b(?:size|pick|choose|select|check|which|would|will|does|do|is|can|could|bigger|smaller|larger)\s+(?:me\s+)?(?:the\s+|a\s+|an\s+|any\s+)?(?:(?!per\b)\w+er\s+)?{_BOLT}\b|\b{_PLATE}\s+(?:behind|under|next\s+to|that|which|the)\b[^,;]{{0,12}}?{_BOLT}\b(?:\s+(?:heads?|goes?|join\w*))?(?:\s+through)?"
    rf"|\b{_BOLT}['’]?s?[\s-]+(?:holes?|sizes?|diameters?|spacings?|pitch|heads?|shanks?|material|groups?|patterns?|joints?|loads?\s+(?:at|for|under|with|by))\b"
    rf"|\b(?:shared|split|divided|spread|distributed)\s+(?:\w+ly\s+)?(?:by|among|amongst|between|across|over|through)\s+(?:each|every|the|all)\s+(?:\w+\s+)?{_BOLT}\b", re.I)


def _names_one(sentence: str, place: Written, rows: int, count: int | None, straps: bool) -> str | None:
    """A load beside words for one bolt, one row, one strap or only some of the bolts, with no "each", "per" or "one" to it: "the bolt nearest the end carries 12 kN", "the row takes 12 kN", "the top strap sees 12 kN"."""
    spans = _sentences(sentence)
    a, b = next(((a, b) for a, b in spans if a <= place.start < b), (0, len(sentence)))
    says = sentence[a:b]
    if rows > 1 and re.search(rf"\b(?:a|one|the|that|this)\s+(?:\w+\s+)?row\b(?:\s+of\s+(?:\w+\s+)?{_BOLT})?(?:\s*$|{_LOADED.pattern[1:]})", _clause(sentence, place).before, re.I) or rows > 1 and re.match(r"\s+(?:is\s+|goes\s+)?(?:\w+\s+)?(?:through|on|into|by|in)\s+(?:a|one|the)\s+(?:\w+\s+)?row\b", _clause(sentence, place).after, re.I):
        return "bolt"
    for what in (_NOT_ITS_LOAD, _NO_PART, _RESULT_ASKED):
        says = what.sub(lambda m: "~" * len(m[0]), says)
    clause = _clause(says, Written(place.start - a, place.stop - a, place.quantity, place.value, place.bare))
    if _IN_ALL.search(clause.text) or re.search(rf"\b(?:{_JOINT}|assembly)\b", clause.text, re.I) and not re.search(rf"\b(?:in|of)\s+(?:the|this)\s+{_JOINT}\b", clause.text, re.I):
        return None
    if count != 1:
        if (picked := _ONE_PICKED.search(clause.text)) and (rows > 1 or not re.search(r"\b(?:rows?|lines?|columns?)\b", picked[0], re.I)) or _SINGLE_BOLT.search(clause.text) or rows > 1 and re.search(r"\b(?:the|a|one|that|this)\s+(?:\w+\s+)?row\b", clause.text, re.I):
            return "bolt"
        some = re.search(rf"\b(?P<n>\d{{1,3}}|{'|'.join(_NUMBERS)})\s+(?:of\s+(?:the\s+|these\s+|its\s+)?)?(?:\d{{1,3}}\s+|(?:{'|'.join(_NUMBERS)})\s+)?{_BOLT}\b(?!\s+(?:in|per|across|each))", clause.text, re.I)
        if some and count and (_NUMBERS.get(some["n"].lower()) or int(some["n"]) if some["n"].isdigit() or some["n"].lower() in _NUMBERS else count) != count:
            return "bolt"
    if straps and re.search(r"\b(?:strap|cover|cover\s+plate|splice\s+plate|(?:outer|outside|top|bottom|upper|lower)\s+(?:plate|part|sheet|member|adherend|laminate)|bond(?:\s*-?\s*line)?|glue\s*-?\s*line|(?:adhesive|glue|bond)\s+layer|film|(?:shear\s+)?plane)\b"
                            r"(?!\s*(?:is|are|has|thickness|width)\b)", re.sub(r"\b(?:middle|inner|centre|center|central|main)\s+(?:strap|cover|plate)", "~", clause.text, flags=re.I), re.I):
        return "strap"
    return None


# ------------------------------------------------------------------------------------------------------------- a load tied to one part right where it stands, though the joint or a total is named
_TOTAL_SAID = re.compile(r"\b(?:in\s+(?:all|total)|altogether|overall|(?:a\s+)?total(?:\s+(?:load(?:ing)?|force)|\s+of(?=\s*(?:\d|$))|(?=\s+(?:on|for|per|at)\b))|whole\s+(?:load|force))\b", re.I)
_NOT_THIS = re.compile(r"\b(?:not|never)\s+(?:the\s+)?$", re.I)  # "12 kN, not 12 kN per bolt"


def _parts(rows: int, count: int | None, straps: bool) -> str:
    """The words for one of the parts that this joint has more than one of."""
    return "|".join([*([rf"{_BOLT}|holes?"] if count != 1 else []), *([r"rows?"] if rows > 1 else []), *([_STRAP, r"sides?"] if straps else [])]) or r"(?!)"


def _tied_right_beside(sentence: str, place: Written, parts: str) -> bool:
    """Whether the words right behind a load put it on one part and say no more: "12 kN per bolt", "12 kN a bolt", "12 kN, that is on each strap", "12 kN (each row)", "12 kN in total for one bolt"; or those right before it: "the total for a bolt is 12 kN"."""
    after = _TOTAL_SAID.sub(lambda m: " " * len(m[0]), sentence[place.stop:])
    one = rf"(?:/\s*|(?:per|each|every|an?|one|any(?:\s+one)?|a\s+single)\s+){_OF_THEM}{_AN_ADJECTIVE}{{0,1}}(?:{parts})\b(?!['’-])"
    says = rf"\s*[,;:(]?\s*(?:(?:(?:and\s+)?(?:that|this|which|it)(?:\s+is|['’]s)|i\.e\.,?|meaning)\s+)?(?:(?:on|onto|in|at|for|through|to)\s+)?{one}(?:\s+(?:in|of)\s+(?:the|this)\s+{_JOINT})?\s*(?:$|[.,;:?)])"
    ahead = rf"\b(?:loads?|force|shear|pull|total|share)\s+(?:on|in|at|for|through|to|of|per)\s+(?:(?<=per\s)|(?:each|every|an?|one|any(?:\s+one)?|a\s+single)\s+){_OF_THEM}{_AN_ADJECTIVE}{{0,1}}(?:{parts})(?:\s+(?:in|of)\s+(?:the|this)\s+{_JOINT})?\s*(?:is|=|:)\s*(?:now\s+)?$"
    return bool(re.match(says, after, re.I) or re.search(ahead, sentence[:place.start], re.I))


def _tied_to_part(sentence: str, place: Written, rows: int, count: int | None, straps: bool) -> bool:
    """Whether a load is tied to one part by the words next to it, where the same words also say the joint or a total: "the joint carries 12 kN per bolt", "each bolt takes 12 kN in total". Only words that touch the load count.
    A part named further off is not asked about: the line under every answer says what the load was taken on (`checkYours`, lib/load-stands.ts)."""
    if _tied_right_beside(sentence, place, _parts(rows, count, straps)):
        return True
    bare = _TOTAL_SAID.sub(lambda m: " " * len(m[0]), sentence[:place.start]) + sentence[place.start:place.stop] + _TOTAL_SAID.sub(lambda m: " " * len(m[0]), sentence[place.stop:])
    if bare == sentence:
        return False  # the older checks read these words as they stand
    on = _on_one(bare, place) if count != 1 else None
    return on == "bolt" or on == "row" and rows > 1 or straps and _on_strap(bare, place)


def _said_in_all(sentence: str, place: Written) -> bool:
    """Whether the words of a load call it the total, whatever is said of the parts after it: "12 kN in all, two per row", "the whole load is 12 kN, so each bolt sees a sixth"."""
    clause = _clause(sentence, place)
    return bool(_TOTAL_SAID.search(clause.text)) and not re.search(rf"\b{_EACH}(?!\w)", clause.before, re.I)  # "the six bolts each carry 12 kN in all"


# "in-plane", "in its plane" say which way a load acts and never what it is on; "in plane 1", "in the plane of shear" and, where the message speaks of shear planes, "in the plane" name a shear plane of a bolt
_WHICH_WAY = re.compile(r"\bin-planes?\b|\bin\s+(?:its|their)\s+(?:own\s+)?planes?\b|\bin\s+plane\b(?!\s+(?:no\b|number\b|#|one\b|two\b|(?-i:[A-Z])\b|[12]\b(?!\s*(?:k?N|lbf?|kips?)\b)))", re.I)
_IN_THE_PLANE = re.compile(r"\bin\s+the\s+(?:same\s+)?plane\b(?!\s+(?:of\s+(?:the\s+|each\s+|a\s+)?(?:shear\b|" + _BOLT + r")|where\b|between\b))", re.I)


def _without_direction(sentence: str) -> str:
    """The message with the words that only say which way a load acts blanked out, each letter in its place."""
    blank = lambda m: re.sub(r"\S", " ", m[0])  # noqa: E731
    sentence = _WHICH_WAY.sub(blank, sentence)
    return sentence if re.search(r"\bshear\s+planes?\b", sentence, re.I) else _IN_THE_PLANE.sub(blank, sentence)


# one half of the joint, or both outer parts together, as what the load is on
_THE_HALF = rf"(?:(?:one|the|this|that|our|a)\s+)?half(?:\s+of\s+it\b|[\s-]+(?:of\s+)?(?:(?:the|this|that|our|its|a)\s+)?(?:(?!bolts?\b|holes?\b|rows?\b|each\b|every\b|plates?\b|straps?\b)[\w-]+\s+){{0,2}}(?:{_JOINT}|assembly|model|section))?"
_HALF_CARRIES = re.compile(rf"(?<!each )(?<!every )(?<!either )(?<!per )(?<!of )\b{_THE_HALF}\s*(?:,?\s*(?:which|that)\s+)?(?:now\s+)?{_CARRIES}(?:\s+(?!\d)[\w-]+){{0,6}}\s*$", re.I)
_A_HALF_NAMED = re.compile(rf"(?<!each )(?<!every )(?<!either )(?<!per )(?<!of )\b{_THE_HALF}(?!\s+(?:of|to|on|in|the|its)\b)(?!-)", re.I)  # named again in the same sentence
_OUTER_PARTS = r"(?:straps|covers|cover\s+plates|splice\s+plates|(?:outer|outside)\s+(?:plates|parts|sheets|members|adherends|laminates|straps|covers|ones))"
_BOTH_OUTER = re.compile(rf"\b(?:(?:both|the|these|its)\s+)?(?:of\s+)?(?:the\s+)?(?:two\s+)?(?:[\w.-]+\s+){{0,1}}?{_OUTER_PARTS}\s*,?\s*(?:(?:taken|acting|working)\s+)?together\b"
                         r"|\btogether\s*,?\s+(?:both|the)\s+(?:two\s+)?" + _OUTER_PARTS + r"\b", re.I)
_ALL_THE_BOLTS = re.compile(rf"\b(?:through|into|to|by|via|with|over|across)\s+(?:all\s+)?(?:of\s+)?(?:the|its|these)\s+(?:(?:\d+|{'|'.join(_NUMBERS)})\s+)?(?:bolts|fasteners|rivets|pins|screws)\b(?!\s+(?:each|in|of|on|at|nearest|next)\b)", re.I)
_NAMES_A_PART = re.compile(rf"\b(?:{_BOLT}|holes?|rows?|lines?|columns?|planes?)\b|{_TWO_SIDES}|\b(?:{_EACH[3:-1]})(?!\w)|{_ONE_OF_TWO}|\b(?:top|bottom|upper|lower|left|right|first|second|other|single)\b|\b(?:only|alone|not|never|instead|neither|nor)\b", re.I)


_ONE_ROW = re.compile(r"\b(?:one|a|1|a\s+single|single|only\s+one)\s+(?:(?!bolts?\b|more\b)[a-z-]+\s+)?rows?\b(?!\s*s\b)", re.I)


def _for_one_row(sentence: str, place: Written, half: bool) -> bool:
    """Whether a load's own sentence says the half, or both outer parts, and one row beside it: "the half joint carries 27 kN for one row of three bolts". In a joint with several rows that is one row's load."""
    said = sentence[_sentence_at(sentence, place)]
    return bool(_ONE_ROW.search(said)) and bool(re.search(rf"\b{_THE_HALF}" if half else rf"\b{_OUTER_PARTS}\b", said, re.I))


def _names_what_carries(sentence: str, place: Written, half: bool) -> bool:
    """Whether a load's own sentence says that the half of the joint that is counted carries it, or both outer parts together, and names no bolt, row or single part beside that."""
    a, b = next(((a, b) for a, b in _sentences(sentence) if a <= place.start < b), (0, len(sentence)))
    before, after = sentence[a:place.start], sentence[place.stop:b]
    if half:
        found = _HALF_CARRIES.search(before)
        if not found:
            return False
        rest = _A_HALF_NAMED.sub(" ", f"{before[:found.start()]} ; {after}")
    else:
        rest = _BOTH_OUTER.sub(" ; ", f"{before} ¤ {after}")
        if rest == f"{before} ¤ {after}" or not re.search(rf"\b{_OUTER_PARTS}\b", _clause(sentence, place).text, re.I):
            return False
    return not _NAMES_A_PART.search(_ALL_THE_BOLTS.sub(" ", _NO_PART.sub(" ", rest))) and not _said_beside(sentence, place)


_LETTER = r"(?<![\w/'’-])[PFQVRNTWSL]['’*]?"
_OF_A_PART = rf"(?:b|{_BOLT}|fast\w*|holes?|rows?|i|j|\d|{_STRAP}|sides?)"
_IS_IT = r"(?:(?:is|=|:|of|now|becomes|comes\s+to|goes\s+to)\s*)"
_A_SYMBOL = (rf"(?:{_LETTER}\s*(?:_\s*\{{?|,|\{{|\(|\[)\s*(?:\w+\s*,\s*|per\s+)?{_OF_A_PART}\s*[\}}\)\]]?"
             rf"|{_LETTER}{_OF_A_PART}|{_LETTER}\s*/\s*(?:n|\d+|{_OF_A_PART})\b)")
_SYMBOL = re.compile(rf"{_A_SYMBOL}\s*{_IS_IT}{{1,3}}$", re.I)
_SYMBOL_AFTER = re.compile(rf"\s*=\s*{_A_SYMBOL}(?=\W*(?:$|[.,;?]))", re.I)


def _symbol_of_a_part(sentence: str, place: Written) -> bool:
    """Whether a load is written as a letter that is one part's: "P_b = 12 kN", "P/n = 12 kN", "Fbolt: 12 kN"."""
    before = re.sub(r"\s*[(\[](?:in\s+)?(?:k?N|lbf?|kips?)[)\]]", "", sentence[:place.start])  # "P_b (kN) = 12"
    before = re.sub(rf"(?:=\s*{_LETTER}[\w{{}}]*\s*)+(?==)", "", before)  # "P1 = P2 = 12 kN"
    return bool(_SYMBOL.search(before) or _SYMBOL_AFTER.match(sentence, place.stop))


def _said_twice(sentence: str, place: Written, straps: bool) -> bool:
    """Whether the words give two loads side by side, one for each of two parts: "the straps carry 12 kN and 12 kN"."""
    a, b = next(((a, b) for a, b in _sentences(sentence) if a <= place.start < b), (0, len(sentence)))
    if re.search(r"\b(?:compare|between|from|or|versus|vs|instead)\b", sentence[a:b], re.I):
        return False
    joined, same = r"\s*(?:,?\s*and\s+|\+\s*|plus\s+)", rf"\s*,\s*{re.escape(sentence[place.start:place.stop].strip())}(?!\w)"
    if straps and any(m.start() != place.start - a for m in re.finditer(rf"(?<![\w.]){re.escape(sentence[place.start:place.stop].strip())}(?!\w)", sentence[a:b])) and ";" not in sentence[a:b]:
        return True  # "12 kN on top and 12 kN below"
    return bool(re.match(rf"{joined}{_A_FORCE}|{same}", sentence[place.stop:b], re.I) or re.search(rf"{_A_FORCE}{joined}$", sentence[a:place.start], re.I))


# ------------------------------------------------------------------------------------------------------------- the answer to our own question
_A_FORCE = r"[\d.,]*\d\s*(?:k?N|MN|lbf?s?|kips?)\b"
_ANY_PART = rf"(?:{_BOLT}|holes?|rows?|{_STRAP}|sides?|halves|half)"
_ONES = rf"(?:{_BOLT}|holes?|rows?|{_STRAP}|sides?|one|joint|splice|connection)"
_LEAD = r"^\W*(?:[^:]{0,40}:\s*)?(?:(?:(?:it|that|this|the\s+(?:load|force)|[\d.,]+\s*(?:k?N|lbf?|kips?)(?:/\w+)?)\s*(?:['’]s|is|acts?|was)?|yes|no|sorry|i\s+mean[t]?)\s*,?\s+)?(?:the\s+(?:load|force)\s+)?(?:(?:on|for|in|to|at|of)\s+)?"
_ASIDE = r"(?:\s*\([^()]*\))?"  # the total our question sets beside a reading: "On each bolt at each shear plane (144 kN in all)"
_NOT_THE_OTHER = rf"(?:\s+(?:in|of)\s+(?:that|the|this)\s+half)?{_ASIDE}\s*(?:,?\s*(?:and\s+)?not\b.*|,?\s*(?:alone|only|by\s+itself))?\W*$"
# "only one bolt": one of them, which says nothing of the others and so never what "each bolt" does
_SAYS_ONE = re.compile(rf"{_LEAD}(?:(?:just|only)\s+)?(?:(?:on|for|in|to|at|of)\s+)?(?:just\s+|only\s+)?(?:the\s+)?(?:a\s+single|single|a|1|(?:any\s+)?one)\b(?!\s+(?:joint|splice|connection|half)\b)(?:\s*,?\s+(?:single|shear|of|them|these|those|the|its|\d+|two|three|four|five|six|{_ONES}|(?:shear\s+)?planes?|at|on|in|through|each|per|both|together|only))*{_NOT_THE_OTHER}", re.I)
_SAYS_EACH = re.compile(rf"{_LEAD}(?:(?:each|every|per|any)\b(?:\s+(?:single\s+)?one)?(?:\s+of\s+(?:them|these|those|the))?(?:\s+(?:\d+|two|three|four|five|six|single|shear))?(?:\s+(?P<part>{_ONES}))?|(?P<alone>{_BOLT}|straps?)\s+each){_NOT_THE_OTHER}", re.I)
_PLANE = r"(?:shear\s+)?(?:planes?|sides?|straps?|faces?)"
_EACH_PART = rf"(?:each|every|per)\s+(?:single\s+)?(?:(?P<{{0}}bolt>{_BOLT})|(?P<{{0}}row>rows?))"
_SAYS_BOTH = re.compile(rf"{_LEAD}{_EACH_PART.format('')}\s*,?\s*(?:through|across|over|on|at|with|in|for)?\s*(?:both|the\s+two)\s+(?:of\s+)?(?:its\s+|the\s+)?{_PLANE}(?:\s+together|\s+combined)?{_NOT_THE_OTHER}", re.I)
_SAYS_PLANE = re.compile(rf"{_LEAD}(?:{_EACH_PART.format('a_')}\s*,?\s*(?:and\s+)?(?:(?:on|at|in|for|through|to|into)\s+)?(?:each|every|per)\s+(?:one\s+)?(?:of\s+its\s+(?:two\s+)?)?{_PLANE}"
                         rf"|(?:each|every|per)\s+{_PLANE}\s+(?:(?:of|at|on|in|for)\s+)?{_EACH_PART.format('b_')}|(?:each|every|per)\s+(?:one\s+)?(?:of\s+(?:the|its)\s+(?:two\s+)?)?(?:shear\s+)?planes?){_NOT_THE_OTHER}", re.I)
_OF_ALL = rf"(?:the|of|its|a|an|as|on|in|at|for|it|them|these|two|three|four|five|six|eight|\d+|all|both|whole|entire|total|full|load|force|pull|together|combined|altogether|once|half|counted|that|is|{_ONES}|bonds?|bolted|bonded|group|assembly)"
_SAYS_WHOLE = re.compile(rf"{_LEAD}(?=(?:[\w-]+\W+){{0,6}}?(?:whole|entire|total|full|joint|splice|connection|all|both|together|altogether|overall|everything)\b)(?:{_OF_ALL}\b\W*){{1,14}}(?:overall|everything)?(?:,?\s*(?:and\s+)?not\b.*)?\W*$|^\W*(?:overall|everything)\W*$", re.I)
_SAYS_HALF = re.compile(rf"{_LEAD}(?:the|that|one)\s+half(?:\s+(?:of\s+the\s+joint|that\s+is\s+counted|counted))*{_NOT_THE_OTHER}", re.I)


def _reply(sentence: str, last: bool = False) -> tuple[str, int, int] | None:
    """What a reply to our question settles, and where the reply stands."""
    for a, b in reversed(_sentences(sentence)[1:][-1 if last else None:]):
        said = sentence[a:b].strip()
        if said.endswith("?") or len(said) > 600 or len(said.split()) > 18:
            continue
        if _SAYS_ONE.match(said):
            return "one", a, b
        if m := _SAYS_PLANE.match(said):
            return ("bolt_plane" if m["a_bolt"] or m["b_bolt"] else "row_plane" if m["a_row"] or m["b_row"] else "plane"), a, b
        if m := _SAYS_BOTH.match(said):
            return ("bolt_both" if m["bolt"] else "row_both"), a, b
        if m := _SAYS_EACH.match(said):
            part = (m["part"] or m["alone"] or "").lower()
            return ("row" if part.startswith("row") else "bolt" if re.fullmatch(rf"{_BOLT}|holes?", part, re.I) else "each" if part in ("", "one") else "strap"), a, b
        if _SAYS_HALF.match(said):
            return "half", a, b
        if _SAYS_WHOLE.match(said) and not re.search(rf"{_A_FORCE}\s*(?:/\s*|an?\s+|per\s+){_ANY_PART}", said, re.I):  # "12 kN/bolt, all in" is a load of its own
            of_sides = re.search(rf"\b(?:{_PLANE}|{_STRAP})", said, re.I) and not re.search(r"\b(?:whole|entire|total|joint|splice|connection|all|altogether|everything)\b", said, re.I)
            return ("sides" if of_sides else "whole"), a, b
    return None


def answered(sentence: str, last: bool = False) -> str | None:
    """What a sentence that is only an answer to `asks_which` settles for every load of the message: "whole", "bolt", "row", "strap", "plane" (of a bolt, of a row or unsaid), "bolt_both" and "row_both" for one through both its
    shear planes, or "each"; None where none stands there. The page joins the answer to the message in one line, so the last such sentence is read, and none in the first. `last`: only the very last sentence is looked at."""
    found = _reply(sentence, last)
    return None if found is None or found[0] in ("half", "one") else "whole" if found[0] == "sides" else found[0]


# ------------------------------------------------------------------------------------------------------------------------- what the plans call
@dataclass
class Loads:
    """What the words say of the loads a plan states as the whole joint's: why it goes back, the question that settles it, and whether that question is asked at once."""

    reasons: list[str] = field(default_factory=list)
    asking: str | None = None  # for a plan that is refused twice
    open: bool = False  # the words do not settle it: `asking` is asked with no more try
    counted: set[str] = field(default_factory=set)  # the paths whose working multiplies one part's load by the number of parts the words give, and by nothing else: that number is no factor of safety


def _bolts_of(entries: list[dict[str, Any]], held: dict[str, Any], sentence: str) -> tuple[int, int, int | None]:
    """How many rows, how many bolts across where that is known, and how many bolts in all a joint has, the plan's values over the held joint's; no number in all where none is stated and the words speak of several."""
    said = {str(entry.get("path")): entry.get("value") for entry in entries}
    rows = [row for row in held.get("rows") or [] if isinstance(row, dict)]
    number = lambda value: int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None  # noqa: E731
    count = number(said.get("rows.count")) or len(rows) or 1
    across = [number(said.get(f"rows.{n}.bolts")) or number(said.get("rows.all.bolts")) or (number(rows[n - 1].get("bolts")) if n <= len(rows) else None) for n in range(1, count + 1)]
    if None not in across:
        return count, max(across), sum(across)
    several = count > 1 or "layout.pitch" in said or bool((held.get("layout") or {}).get("pitch")) or bool(re.search(r"\b(?:bolts|fasteners|rivets|pins|screws)\b", sentence, re.I))
    return count, max((n for n in across if n), default=1), None if several else 1


def asks_which(entry: dict[str, Any], bolts: int | None, straps: bool, bonded: bool = False, row: bool = False, rows: int = 1, sided: bool = False, half: bool = False, one: bool = False, both: bool = False) -> str:
    """The one question that says what a load is on. `sided`: a bolt or a row in double shear, whose load may be all of it or the part at one shear plane, so both readings are always named with the whole load each makes; `half`: the joint is counted
    on one half; `both`: the words name a row and its bolts; `one`: the words pick one bolt or row out, whose load may not be the others'."""
    shown = _shown(entry)
    if straps:
        asked = f"Is {shown} the load on the whole joint, {'both bonds' if bonded else 'both sides'} together, or on each strap?"
        return f"{asked} If only one of them carries it, give the load on the whole joint." if one else asked
    part, number = ("row", rows) if row else ("bolt", bolts)
    together = f"all {f'{bolts} ' if bolts else 'the '}bolts together"
    if half:
        return f"Is {shown} the load on the half of the joint that is counted, {together}, or on each {part} in that half?"
    if sided:
        makes = lambda times, number: f" ({times * number * entry['value']:g} {entry.get('unit') or ''}".rstrip() + " in all)" if number and isinstance(entry.get("value"), (int, float)) else ""  # noqa: E731
        through = "through both its shear planes"
        if both:
            readings = f"on each row {through}{makes(1, rows)}, on each bolt {through}{makes(1, bolts)}, or on each bolt at each shear plane{makes(2, bolts)}"
        else:
            readings = f"on each {part} {through}{makes(1, number)}, or on each {part} at each shear plane{makes(2, number)}"
        asked = f"Is {shown} the load on the whole joint, {together}, {readings}?"
        return f"{asked} If only some of them carry it, give the load on the whole joint." if one else asked
    asked = f"Is {shown} the load on the whole joint, {together}, {'on each row, or on each bolt' if both or row and rows > 1 else f'or on each {part}'}?"
    return f"{asked} If only some of them carry it, give the load on the whole joint." if one else asked


def stands_on(shown: str, part: str, number: int, straps: bool) -> str:
    """What a load worked out from one part's stands on, in words: "6 bolts, 12 kN on each, through both shear planes together"."""
    what = part.partition("_")[0]
    planes = ", at each of its two shear planes" if part.endswith("_plane") else ", through both shear planes together" if straps and what != "strap" else ""
    return f"{number} {what}s, {shown} on each{planes}"


_A_PRODUCT = re.compile(r"^(?P<by>(?:\d+ × )*)(?P<each>[\d.,]+) (?P<unit>[^\s×=]+)(?P<then>(?: × \d+)*)(?: = .*)?$")


def _one_parts_load(entry: dict[str, Any]) -> tuple[dict[str, Any], int | None]:
    """The load a working of the model multiplies, "12 kN" of "6 × 12 kN = 72 kN", and by how much; the entry itself and None where it is no such working."""
    found = _A_PRODUCT.match(str(entry.get("worked") or ""))
    if not found or not (found["by"] or found["then"]):
        return entry, None
    times = 1
    for number in re.findall(r"\d+", found["by"] + found["then"]):
        times *= int(number)
    return {"path": entry.get("path"), "value": float(found["each"].replace(",", "")), "unit": found["unit"]}, times


def worked_from_a_part(entry: dict[str, Any]) -> bool:
    """Whether an entry is a load on the whole joint worked out from the load on one bolt, one row or one strap."""
    return entry.get("path") in LOADS and _one_parts_load({**entry, "worked": str(entry.get("worked") or "").rpartition(": ")[2]})[1] is not None  # "12 bolts, 6 kN on each: 12 × 6 kN = 72 kN"


def _times(entry: dict[str, Any], count: int, sentence: str, says: str) -> bool:
    """Works a load on each bolt or row out to the whole joint's, in its place, where the message does not write how many the held joint has and so no working of the model may: "Now each bolt carries 12 kN" on six
    held bolts. The step's line shows it with what it stands on (`says`). False where the model can write the working itself.
    Only for a load stated alone or settled by a reply: of several to compare, the words stand beside the last one."""
    if entry.get("path") not in ("applied.force", "applied.load") or not worked_entry(entry["path"], f"= {count} * {entry['value']} {entry.get('unit') or ''}".strip(), "", "force" if entry["path"].endswith("force") else "N", sentence)[1]:
        return False
    whole_load, unit = count * entry["value"], entry.get("unit") or ""
    entry.update(value=whole_load, worked=f"{says}: {count} × {_shown(entry)} = {whole_load:g} {unit}".strip())
    return True


_BESIDE_IT = re.compile(r"\W*(?:that|this|it|which|on|in|per|for|at|each|one|both|all|the\s+two|every|i\s+mean)\b", re.I)


def _near(sentence: str, place: Written, stop: int) -> list[str]:
    """The pieces of a load's sentence, and a short sentence beside it that speaks of it."""
    spans = [(a, min(b, stop)) for a, b in _sentences(sentence) if a < stop]
    at = next((n for n, (a, b) in enumerate(spans) if a <= place.start < b), 0)
    a, b = spans[at]
    near = [_PIECE.split(sentence[a:place.start])[-1] + " " + _PIECE.split(sentence[place.stop:b])[0], *(piece for piece in _PIECE.split(sentence[a:b]) if not _A_SIZE.search(piece))]
    return near + [one for n in (at - 1, at + 1) if 0 <= n < len(spans) and len((one := sentence[slice(*spans[n])]).split()) <= 10 and not one.rstrip().endswith("?") and not _A_SIZE.search(one) and _BESIDE_IT.match(one)]


def _names_bolts(sentence: str, place: Written, stop: int) -> bool:
    """Whether the words round a load name a bolt, a row or a shear plane, so that a load on each strap may be each bolt's there."""
    return any(re.search(rf"\b(?:{_BOLT}|holes?|rows?|planes?)\b", one, re.I) for one in _near(sentence, place, stop))


def _names_both(sentence: str, place: Written, stop: int) -> bool:
    """Whether they name a row and its bolts, and it may be on either."""
    near = " | ".join(re.sub(rf"\b(?:rows?|lines?)\s+of\s+(?:\w+\s+)?{_BOLT}", "row", one, flags=re.I) for one in _near(sentence, place, stop))
    return bool(re.search(r"\brows?\b", near, re.I) and re.search(rf"\b(?:{_BOLT}|holes?)\b", near, re.I))


def _of_a_side(sentence: str, place: Written, stop: int, straps: bool) -> bool:
    """Whether the words round a load name one of two sides and no bolt or row, so that the question is about the straps alone."""
    return straps and not _names_bolts(sentence, place, stop) and bool(re.search(rf"\b{_STRAP}|\b(?:sides?|half|halves)\b", sentence[_sentence_at(sentence, place)], re.I))


def _is_sided(sentence: str, place: Written, stop: int) -> bool:
    """Whether the sentence of a load, or a short one beside it, names a shear plane, a strap or a side beside the load, and not only how the joint is set out."""
    spans = [(a, min(b, stop)) for a, b in _sentences(sentence) if a < stop]
    at = next((n for n, (a, b) in enumerate(spans) if a <= place.start < b), 0)
    a, b = spans[at]
    near = [_PIECE.split(sentence[a:place.start])[-1] + " " + _PIECE.split(sentence[place.stop:b])[0]]
    near += [piece for piece in _PIECE.split(sentence[a:b]) if not _A_SIZE.search(piece) and not re.search(r"\bbetween\b|\b(?:two|double|both)\s+(?:\w+\s+)?(?:straps?|sides?)\b(?!\s+(?:together|each))", piece, re.I)]
    near += [one for n in (at - 1, at + 1) if 0 <= n < len(spans) and len((one := sentence[slice(*spans[n])]).split()) <= 10 and not one.rstrip().endswith("?") and not _A_SIZE.search(one) and not re.search(r"\d\s*k?N\b", one)
             and re.match(r"\W*(?:that|this|it|which|on|in|per|for|at|each|one|i\s+mean)\b", one, re.I)]
    return any(_SIDED.search(one) for one in near)


def loads(entries: list[dict[str, Any]], sentence: str, held: dict[str, Any] | None = None, bonded: bool = False, beside: list[dict[str, Any]] | None = None) -> Loads:
    """What the words say of each load among `entries`. `held`: the joint the plan changes, none for one stated whole; `beside`: the plan's other values of the same joint, which say how many bolts it has."""
    held, out = held or {}, Loads()
    known = [*(beside or []), *entries]
    said = {str(entry.get("path")): entry.get("value") for entry in known}
    rows, across, count = (1, 1, 1) if bonded else _bolts_of(known, held, sentence)
    straps = bool(said.get("middle") or held.get("middle")) if bonded else (said.get("shear") or held.get("shear")) == "double"
    half = straps and (said.get("applied.on") or (held.get("applied") or {}).get("on")) == "half"  # said to be one half's, and worked as that
    straps = straps and not half
    two = straps and not bonded and count != 1  # several bolts in double shear: a bolt's load is all of it, or the part at one of its two shear planes
    if count == 1 and not straps:
        return out
    sentence = _without_direction(sentence)
    written, reply = written_in(sentence), _reply(sentence)
    settled, told, end = reply or (None, len(sentence), len(sentence))
    if settled == "half":
        settled = "whole" if half else None
    only_one = settled == "one"  # "only one bolt" settles nothing, and is never what "each bolt" is
    settled = None if only_one else settled
    to_us = only_one and "?" in sentence[:told]
    for entry in entries:
        path, stated = str(entry.get("path")), entry
        if path not in LOADS and not (path.endswith(".bolt_load") and straps):
            continue
        entry, by = _one_parts_load(stated)  # a working of the model is held to the words as the load it multiplies is
        places = _places(entry, written)
        places = [place for place in places if place.quantity in ("force", "line")] or places  # "10 bolts carry 10 kN"
        places = [place for place in places if not ends_at(_NOT_THIS, sentence, place.start)] or places
        if not places:
            continue
        given = [place for place in written if reply and told <= place.start < end and place.quantity in ("force", "line")]
        if settled in ("whole", "sides") and given and sum(one.get("path") in LOADS for one in entries) == 1 and not any(told <= place.start < end for place in places):  # "144 kN in all"
            out.reasons.append(f"the message ends with {sentence[given[-1].start:given[-1].stop].strip()} as the load on the whole joint: state that as {path if path in LOADS else 'applied.force'}, not {_shown(entry)}")
            continue
        alone_last = re.fullmatch(r"(?:\W*+\d[\d.,]*+|\W*[.,])\s*(?:k?N|lbf?|kips?)(?:/\w+)?\W*", sentence[slice(*(_sentences(sentence) or [(0, 0)])[-1])], re.I) if not reply and "?" in sentence else None
        if alone_last and sum(one.get("path") in LOADS for one in entries) == 1 and path in LOADS and not any(place.start >= _sentences(sentence)[-1][0] for place in places):  # "144 kN", to our question
            out.reasons.append(f"the message ends with {alone_last[0].strip(' .')} as the load on the whole joint: state that as {path}, not {_shown(entry)}")
            continue
        sided = not bonded and straps and count != 1 and any(_is_sided(sentence, place, told) for place in places if place.start < told)
        if path not in LOADS:  # a load given as each bolt's, which counts both its shear planes
            if count == 1 and not sided:
                continue
            says = settled if settled in ("bolt_both", "row_both", "plane", "bolt_plane", "row_plane", "whole") else next((what for place in places if (what := _which_planes(sentence, place, "bolt", count))), None)
            if says in ("whole", "row_both", "row_plane"):
                times = {"whole": 1, "row_both": rows, "row_plane": 2 * rows}[says]
                out.reasons.append(f"{_shown(entry)} is not the load of each bolt: state the load on the whole joint, applied.force {_shown(entry) if times == 1 else f'as a working, = {times} * {_shown(entry)}'}, and not {path}")
            elif says is None:
                out.open, out.asking = True, out.asking or asks_which(entry, count, False, rows=rows, sided=True, one=only_one)
            elif (by or 1) != (times := 1 if says == "bolt_both" else 2):
                out.reasons.append(f"{_shown(entry)} is the load of each bolt at each shear plane, and a bolt in double shear has two: state {path} as a working, = 2 * {_shown(entry)}" if times == 2
                                   else f"{_shown(entry)} is the load of each bolt through both its shear planes: state {path} as that, with no working")
            elif by:
                out.counted.add(path)
            continue
        found, row, one_named, row_and_bolts = set(), False, False, False
        for place in places:
            clause = _clause(sentence, place).text
            named_row = count != 1 and bool(re.search(r"\brows?\b", clause, re.I)) and not re.search(rf"\b(?:each|every|per)\s+(?:one\s+)?(?:of\s+the\s+)?(?:\w+\s+)?{_BOLT}\b", clause, re.I)
            one: str | None = None
            if settled in ("whole", "bolt_both", "row_both"):
                one = {"bolt_both": "bolt", "row_both": "row"}.get(settled)
            elif settled in ("plane", "bolt_plane", "row_plane") and straps:
                one = settled if settled != "plane" else "strap" if count == 1 else "row_plane" if named_row else "bolt_plane"
            elif settled and two:  # "on each bolt" does not say of one shear plane or of both, and "both together" not of which
                of_straps = not _names_bolts(sentence, place, told)
                one = "open" if not of_straps or settled not in ("strap", "sides") else "strap" if settled == "strap" else None
            elif settled == "sides":
                one = None
            elif settled and (settled != "strap" or straps) and (settled not in ("bolt", "row", "bolt_plane", "row_plane") or count != 1):
                one = "bolt" if settled in ("plane", "bolt_plane") else "row" if settled == "row_plane" else settled if settled != "each" else ("bolt" if count != 1 else "strap")
            elif half and _plain(sentence, place, "half", None):
                one = None  # each strap or side of a joint counted on one half: the load as it is counted
            elif two and (says := _which_planes(sentence, place, "bolt", count) or _which_planes(sentence, place, "row", rows)):
                one = says
            elif count != 1 and _plain(sentence, place, "bolt", count):
                one = "open" if half else "bolt" if not two else "open"  # a bolt of the half that is counted, or the whole of it?
            elif count != 1 and _plain(sentence, place, "row", rows):
                one = None if rows == 1 and not two else "open" if half or two else "row"
            elif straps and _plain(sentence, place, "bond" if bonded else "strap", 2):
                one = "strap"
            elif not half and (_symbol_of_a_part(sentence, place) or _said_twice(sentence, place, straps)):
                one = "open" if count != 1 and not _of_a_side(sentence, place, told, straps) else "open strap"
            elif (half or straps) and rows > 1 and _for_one_row(sentence, place, half):
                one = "open" if count != 1 else "open strap"
            elif (half or straps) and _names_what_carries(sentence, place, half):
                one = None  # "one half of the joint carries 66 kN", "both outer plates together take 110 kN"
            elif _tied_to_part(sentence, place, rows, count, straps):
                one = "open" if count != 1 and not _of_a_side(sentence, place, told, straps) else "open strap"
            elif (_said_in_all(sentence, place) or half and re.search(r"\b(?:on|in|at|for|through)\s+(?:(?:the|this|that|one|our)\s+)?(?:\w+\s+)?half\b", clause, re.I) and not re.search(rf"\b(?:{_BOLT}|holes?|rows?)\b", clause, re.I)) and not _said_beside(sentence, place):  # "the load on the half joint is F = 1000 N"
                one = None
            elif straps and (_on_strap(sentence, place) or _asks(_ASKED_OF_A_STRAP, sentence, place)) or sided and _SIDED.search(clause) and not re.search(rf"\b(?:{_BOLT}|holes?|rows?)\b|\bplanes?\b", clause, re.I) or straps and count == 1 and _left_open(sentence, place, False, True):
                one = "open strap"
            elif count != 1 and (_on_one(sentence, place) or _asked_of_one(sentence, place, rows) or not shared_by_all(place, sentence) and _left_open(sentence, place, True, False)):
                one = "open"
                if re.search(r"\b(?:lines?|columns?)\b", clause, re.I) and _on_one(sentence, place) == "row" and across == 1:  # a line along the load: with one bolt across it is all the width worked
                    one = None
            elif straps and _left_open(sentence, place, False, True):
                one = "open strap"
            elif not shared_by_all(place, sentence) and (some := _names_one(sentence, place, rows, count, straps)) and (rows > 1 and re.search(r"\brow\b", clause, re.I) or not whole(place, sentence, count != 1, straps)):
                one = "open" if some == "bolt" else "open strap"
            if only_one and (one is not None or to_us):  # one of them carries it, and nothing says what the others do
                one = "open" if count != 1 else "open strap"
            one = "bolt" if one == "bolt_both" else "row" if one == "row_both" else one
            row = row or named_row and settled != "bolt" or settled == "row"
            one_named = one_named or only_one or one == "open" and bool(_ONE_PICKED.search(sentence[slice(*next(((a, b) for a, b in _sentences(sentence) if a <= place.start < b), (0, 0)))]) or not re.search(r"\b(?:each|every|per)\b", clause, re.I) and re.search(rf"\b(?:the|a|an|one|any|another|that)\s+(?:[\w-]+\s+){{0,2}}(?:(?!\w+s\b){_BOLT}|row)\b", clause, re.I))
            row_and_bolts = row_and_bolts or one == "open" and rows > 1 and _names_both(sentence, place, told) or one == "open" and rows > 1 and bool(re.search(r"\brows?\b", clause, re.I) and re.search(rf"\b{_BOLT}\b", re.sub(rf"\brows?\s+of\s+{_BOLT}", "row", clause, flags=re.I), re.I))
            found.add(one)
        if found == {None}:
            continue
        shown = _shown(entry)
        only_strap = found <= {"strap", "open strap", None} and not (two and any(_names_bolts(sentence, place, told) for place in places if place.start < told))
        ask = asks_which(entry, count, only_strap, bonded, row, rows, two and not only_strap, half, one_named, row_and_bolts)
        opened = len(found) > 1 or bool(found & {"open", "open strap"})
        out.asking = out.asking or (ask if opened or not answered(sentence, last=True) else None)
        alone = bool(held.get("applied")) and (settled is not None or sum(one.get("path") in LOADS for one in entries) == 1)  # a reply settles every load to compare
        times = {"bolt": count, "row": rows, "bolt_plane": 2 * count if count else None, "row_plane": 2 * rows, "strap": 2}.get(next(iter(found)) or "") if len(found) == 1 else None
        if opened:
            out.open = True
            continue
        part = next(iter(found)) or ""
        says = stands_on(shown, part, 2 if part == "strap" else rows if part.startswith("row") else count or 0, straps)
        if by is not None and (not times or by == times):  # the model's own working, by the number the words give
            if times and says not in stated["worked"]:
                stated["worked"] = f"{says}: {stated['worked']}"
            if times:
                out.counted.add(path)
            continue
        if by is None and alone and times and times > 1 and found != {"strap"} and _times(entry, times, sentence, says):
            out.counted.add(path)
            continue
        if times == 1:
            continue
        if found == {"strap"}:
            out.reasons.append(f"{shown} is written as the load on each strap or bond, not on the whole joint, which has two: state the whole load as a working, = 2 * {shown}")
        elif found <= {"row", "row_plane"}:
            each = "at each shear plane of each row" if found == {"row_plane"} else "on each row"
            out.reasons.append(f"{shown} is written as the load {each}, not on the whole joint: state the whole load as a working, the number of rows{' and of shear planes' if found == {'row_plane'} else ''} times it, = {times} * {shown}")
        else:
            # a joint that holds a whole load takes the new one as a whole too
            planes = found == {"bolt_plane"}
            instead = (f"state the whole load as a working, the number of bolts{' and of shear planes' if planes else ''} times it, = {times} * {shown}" if held.get("applied") and times
                       else f"state it as rows.all.bolt_load{f', = 2 * {shown}' if planes else ''}, or for its own row")
            out.reasons.append(f"{shown} is written as the load on each bolt{' at each shear plane' if planes else ''}, not on the whole joint: {instead}")
    return out


__all__ = ["LOADS", "Loads", "answered", "asks_which", "loads", "worked_from_a_part"]
