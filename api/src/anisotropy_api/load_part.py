"""Which part of a joint a load of the message is on, before it is stated as the whole joint's (ADR-0236 amendment 12, ADR-0184 amendment 53).

A joint's load is the whole joint's: all its bolts together, both straps of a double lap. A message often gives one bolt's, one row's or one strap's, and taken as the whole joint's that reads several times too strong.
`loads` reads the words round each load a plan states: clear words for one part send the plan back with how to state it; words for a part that do not settle it are asked of the engineer; plain loads are answered,
and the page says beside every yes what the load was taken as, so a wording this does not know still meets its condition."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .bolted_words import _BOLT, _METALS, Written, _clause, _places, _shown, written_in
from .direct_loads import _PLATE, _SIDE_NOUN, _TIMES, _sentences, shared_by_all, whole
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
    if (load := _BOLT_LOAD.search(before)) and not _ASKED_AFTER.search(before[:load.start()]) or re.match(rf"\s*{_BOLT}\s+(?:load|force)s?\b", after, re.I):
        return "bolt"
    for what, words in (("bolt", rf"{_EACH_BOLT}|^per\s+{_AN_ADJECTIVE}{{0,2}}{_A_BOLT}"), ("row", _EACH_ROW)):
        if _PER[what].match(after) or re.match(rf"\s*(?:is|goes)\s+(?:what\s+)?(?:{words})", after, re.I) or _ON_ONE_AFTER[what].match(after) and not _ASKED_FOR.search(before):
            return what
        for m in re.finditer(rf"\b(?:{words})", before, re.I):  # what it is a part of and whose load it is stand between it and its load: "each bolt in the joint", "each bolt's share"
            link = re.sub(r"^(?:['’]s\s+(?:own\s+)?(?:load|force|share|shear)\b|\s+(?:of|in|on)\s+(?:the|this|that|each|a)\s+(?:\w+\s+)?(?:joint|splice|lap|connection|row|patch|group|pattern)\b)", "", before[m.end():], flags=re.I)
            counted = re.search(rf"{_BOLT}\s+(?:in|on|to|per|across|along|for)\s+$", before[:m.start()], re.I) or re.search(r"\brows?\s+(?:of|with)\s+[\w.-]+\s+(?:[\w.-]+\s+)?$", before[:m.start()], re.I)  # "two bolts in each row", "2 rows of 2 bolts each"
            beside = link.strip().lower() == "at" and before[:m.start()].strip()  # "check each bolt at 10 kN"
            if not counted and not beside and not _NO_LINK.search(link) and not _ASKED_AFTER.search(before[:m.start()]):
                return what
    one = re.search(rf"(?:^\s*(?:(?:so|then|now|here|if|when|where|only|say|suppose|assume|that)\s+)*|(?P<load>\b(?:load|force|shear)\s+(?:on|in|of|per|at|for|through|into)\s+))(?:{_ONE_BOLT})", before, re.I)
    if one and not _NO_LINK.search(before[one.end():]) and not _ASKED_AFTER.search(before[:one.start()]) and (one["load"] or _LOADED.match(before[one.end():])):
        return "bolt"
    return None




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
        if not layout and not _NO_LINK.search(before[m.end():]) and not _ASKED_AFTER.search(before[:m.start()]):
            return True
    return False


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
    return any(0 <= n < len(spans) and _FRAGMENT.match(one := sentence[slice(*spans[n])]) and len(one.split()) <= 8 and not re.search(r"\d\s*-?\s*(?:mm|cm|in|MPa|GPa|k?N)\b", one) and not one.rstrip().endswith("?") for n in (at - 1, at + 1))


# ------------------------------------------------------------------------------------------------------------- the answer to our own question
_ONES = rf"(?:{_BOLT}|holes?|rows?|{_STRAP}|sides?|one|joint|splice|connection)"
_LEAD = r"^\W*(?:[^:]{0,40}:\s*)?(?:(?:(?:it|that|this|the\s+(?:load|force)|[\d.,]+\s*(?:k?N|lbf?|kips?)(?:/\w+)?)\s*(?:['’]s|is|acts?|was)?|yes|no|sorry|i\s+mean[t]?)\s*,?\s+)?(?:the\s+(?:load|force)\s+)?(?:(?:on|for|in|to|at|of)\s+)?"
_NOT_THE_OTHER = r"\s*(?:,?\s*(?:and\s+)?not\b.*|,?\s*(?:alone|only|by\s+itself))?\W*$"
_SAYS_EACH = re.compile(rf"{_LEAD}(?:(?:each|every|per|a\s+single|(?:any\s+|just\s+|only\s+)?one)\b(?:\s+one)?(?:\s+of\s+(?:them|these|those|the))?(?:\s+(?:\d+|two|three|four|five|six|single|shear))?(?:\s+(?P<part>{_ONES}))?|(?P<alone>{_BOLT}|straps?)\s+each){_NOT_THE_OTHER}", re.I)
_OF_ALL = rf"(?:the|of|its|a|an|as|on|in|at|for|it|them|these|two|three|four|five|six|eight|\d+|all|both|whole|entire|total|full|load|force|pull|together|combined|altogether|once|{_ONES}|bonds?|bolted|bonded|group|assembly)"
_SAYS_WHOLE = re.compile(rf"{_LEAD}(?=(?:[\w-]+\s+){{0,6}}?(?:whole|entire|total|full|joint|splice|connection|all|both|together|altogether|overall|everything)\b)(?:{_OF_ALL}\b\W*){{1,10}}(?:overall|everything)?(?:,?\s*(?:and\s+)?not\b.*)?\W*$|^\W*(?:overall|everything)\W*$", re.I)


def answered(sentence: str, last: bool = False) -> str | None:
    """What a sentence that is only an answer to `asks_which` settles for every load of the message: "whole", "bolt", "row", "strap" or "each"; None where none stands there. The page joins the answer to
    the message in one line, so the last such sentence is read, and none in the first. `last`: only the very last sentence is looked at."""
    for a, b in reversed(_sentences(sentence)[1:][-1 if last else None:]):
        said = sentence[a:b].strip()
        if said.endswith("?") or len(said.split()) > 12:
            continue
        if _SAYS_WHOLE.match(said):
            return "whole"
        if m := _SAYS_EACH.match(said):
            part = (m["part"] or m["alone"] or "").lower()
            return "row" if part.startswith("row") else "bolt" if re.fullmatch(rf"{_BOLT}|holes?", part, re.I) else "each" if part in ("", "one") else "strap"
    return None


# ------------------------------------------------------------------------------------------------------------------------- what the plans call
@dataclass
class Loads:
    """What the words say of the loads a plan states as the whole joint's: why it goes back, the question that settles it, and whether that question is asked at once."""

    reasons: list[str] = field(default_factory=list)
    asking: str | None = None  # for a plan that is refused twice
    open: bool = False  # the words do not settle it: `asking` is asked with no more try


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


def asks_which(shown: str, bolts: int | None, straps: bool, bonded: bool = False, row: bool = False) -> str:
    """The one question that says what a load is on."""
    if straps:
        return f"Is {shown} the load on the whole joint, {'both bonds' if bonded else 'both sides'} together, or on each strap?"
    return f"Is {shown} the load on the whole joint, all {f'{bolts} ' if bolts else 'the '}bolts together, or on each {'row' if row else 'bolt'}?"


def _times(entry: dict[str, Any], count: int, sentence: str) -> bool:
    """Works a load on each bolt or row out to the whole joint's, in its place, where the message does not write how many the held joint has and so no working of the model may: "Now each bolt carries 12 kN" on six
    held bolts. The step's line shows it, as it shows every working. False where the model can write the working itself.
    Only for a load stated alone: of several to compare, the words stand beside the last one."""
    if entry.get("path") not in ("applied.force", "applied.load") or not worked_entry(entry["path"], f"= {count} * {entry['value']} {entry.get('unit') or ''}".strip(), "", "force" if entry["path"].endswith("force") else "N", sentence)[1]:
        return False
    whole_load, unit = count * entry["value"], entry.get("unit") or ""
    entry.update(value=whole_load, worked=f"{count} × {_shown(entry)} = {whole_load:g} {unit}".strip())
    return True


def loads(entries: list[dict[str, Any]], sentence: str, held: dict[str, Any] | None = None, bonded: bool = False, beside: list[dict[str, Any]] | None = None) -> Loads:
    """What the words say of each load among `entries`. `held`: the joint the plan changes, none for one stated whole; `beside`: the plan's other values of the same joint, which say how many bolts it has."""
    held, out = held or {}, Loads()
    known = [*(beside or []), *entries]
    said = {str(entry.get("path")): entry.get("value") for entry in known}
    rows, across, count = (1, 1, 1) if bonded else _bolts_of(known, held, sentence)
    straps = bool(said.get("middle") or held.get("middle")) if bonded else (said.get("shear") or held.get("shear")) == "double"
    if said.get("applied.on") == "half":  # said to be one half's, and worked as that
        straps = False
    if count == 1 and not straps:
        return out
    written, settled = written_in(sentence), answered(sentence)
    for entry in entries:
        if entry.get("path") not in LOADS:
            continue
        places = _places(entry, written)
        places = [place for place in places if place.quantity in ("force", "line")] or places  # "10 bolts carry 10 kN"
        if not places or settled == "whole":
            continue
        found, row = set(), False
        for place in places:
            one = _on_one(sentence, place) if count != 1 else None
            if settled and (settled != "strap" or straps) and (settled not in ("bolt", "row") or count != 1):
                one = settled if settled != "each" else "bolt" if count != 1 else "strap"
            elif one is None and straps and _on_strap(sentence, place):
                one = "strap"
            elif one is None and count != 1 and not shared_by_all(place, sentence) and _left_open(sentence, place, True, False):
                one = "open"
            elif one is None and straps and _left_open(sentence, place, False, True):
                one = "open strap"
            if one == "row" and not settled and re.search(r"\b(?:lines?|columns?)\b", _clause(sentence, place).text, re.I):  # a line along the load: with one bolt across it is all the width worked
                one = "open" if across > 1 else None
            row = row or not settled and count != 1 and bool(re.search(r"\brow\b", _clause(sentence, place).text, re.I))
            found.add(one)
        if found == {None}:
            continue
        shown = _shown(entry)
        ask = asks_which(shown, count, found <= {"strap", "open strap", None}, bonded, row)
        out.asking = out.asking or (None if answered(sentence, last=True) else ask)
        if len(found) > 1 or found & {"open", "open strap"}:
            out.open = True
        elif held.get("applied") and sum(one.get("path") in LOADS for one in entries) == 1 and (found == {"bolt"} and count and _times(entry, count, sentence) or found == {"row"} and rows > 1 and _times(entry, rows, sentence)):
            continue
        elif found == {"bolt"}:
            # a joint that holds a whole load takes the new one as a whole too
            instead = f"state the whole load as a working, the number of bolts times it{f', = {count} * {shown}' if count else ''}" if held.get("applied") and count else "state it as rows.all.bolt_load, or for its own row"
            out.reasons.append(f"{shown} is written as the load on each bolt, not on the whole joint: {instead}")
        elif found == {"row"}:
            out.reasons.append(f"{shown} is written as the load on each row, not on the whole joint: state the whole load as a working, the number of rows times it{f', = {rows} * {shown}' if rows > 1 else ''}")
        else:
            out.reasons.append(f"{shown} is written as the load on each strap or bond, not on the whole joint, which has two: state the whole load as a working, = 2 * {shown}")
    return out


__all__ = ["LOADS", "Loads", "answered", "asks_which", "loads"]
