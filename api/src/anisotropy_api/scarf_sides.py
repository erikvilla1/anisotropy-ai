"""Whether a plan puts each value of a message about a scarf on the side, and in the way, that its words name (ADR-0243 amendment 7). "The patch is 4 mm thick" put on the
laminate too reads a third too strong, and so does a strength in compression taken as the one in tension: the number is the sentence's either way, so no other check sees it.

What a number is said of is read from where it stands, not from a list of wordings: the thing it is written before ("a 4 mm patch", "4 mm for the patch", "4 mm (patch)"), else the things named
since the number before it, else the nearest named before that in its sentence, else the one "its" stands for. The plan is asked back only where

- the words name a side and the plan uses the value on another, or on one more, and
- the scarf with the value put where the words say is another scarf: "a 3 mm skin with the same skin put back" is one scarf whichever of the two ways it is planned.

Words that can mean either, "the plates", "the second plate", "the same", "both", name no one side, and words that only stand near, "bonded", "loaded in tension", never ask anything:
they only keep a question from being asked. So a wording this cannot read passes, and the page names every value beside its side and its way on every answer (`scarfUsed`, lib/scarf.ts)."""

from __future__ import annotations

import re
from bisect import bisect_left
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import accumulate
from typing import Any

from anisotropy_engine.scarf import KEY_WORDS, UNSTATED, patch_row
from anisotropy_engine.scarf_description import describe_scarf, scarf_path

from .bolted_words import _PARTS, Written
from .message_text import REACH, Taken, ends_at, next_start
from .scarf_factor import _scarf_numbers
from .scarf_unused import _ALL, _KINDS, _ONE_WAY, _kind, _measured, _near, _Read

_PLATES = frozenset({"laminate", "patch"})
_OF = {"laminate": frozenset({"laminate"}), "patch": frozenset({"patch"}), "both": _PLATES, "adhesive": frozenset({"adhesive"})}

# ------------------------------------------------------------------------------------------- the things a sentence names
_PATCH = r"(?:patch(?:es)?|plugs?|infill)"
_LAMINATE = r"(?:laminate|skin|parent|panel|substrate)"
_PLATE = r"(?:plate|(?<!data[\s-])(?<!spec[\s-])(?<!fact[\s-])sheet|adherend)"  # one of two in a joint, the laminate beside a patch
_ADHESIVE = r"(?:adhesives?|glues?|films?|bond[\s-]?lines?|bond(?!\s+(?:to|the|it|on|a|an|them)\b)|epoxy|cement|paste)"
_NOT_IT = r"(?![\s-]+(?:repairs?|joints?|jobs?|problems?|cases?|designs?|areas?|zones?|regions?|edges?|lengths?)\b)"  # "a patch repair" is no patch
_MANY = r"(?:laminates|skins|panels|plates|sheets|adherends|substrates|sides|halves|pieces|parts)"
_ALL_OF = r"(?:(?:both|each|either|every|all)(?!\s+(?:(?:of\s+)?(?:the|its|their)\s+)?(?:pl(?:y|ies)|layers?|fib(?:re|er)s?|strengths?|moduli|directions?|ways?|one)\b)|everything|throughout)"
_THINGS = re.compile(rf"(?<![^\W_])(?:(?P<patch>{_PATCH}(?:['’]s)?(?:\s+{_LAMINATE})?){_NOT_IT}|(?P<laminate>{_LAMINATE}){_NOT_IT}|(?P<plate>{_PLATE}){_NOT_IT}|(?P<adhesive>{_ADHESIVE}){_NOT_IT}|(?P<both>{_MANY}|{_ALL_OF}))\b", re.I)
_ONE_OF_TWO = re.compile(r"\b(?:first|second|third|other|one|another|new|top|bottom|upper|lower|left|right|inner|outer|repair)(?:\s+[\w-]+)?\s+$", re.I)
_PLAIN_BEFORE = re.compile(r"(?:^|[^\w\s-]\s*|\b(?:the|a|an|our|my|your|its|this|that|of|in|on|with|and|to|for|thick|parent|original|existing|damaged|undamaged|base|mm|cm|m|in|inch|old|present|current)[\s-]+)$", re.I)
_HANDS = re.compile(r"\b(?:glu|bond|cement|join|stuck|cur(?:e|ing)|resin)\w*|\b[A-Z]{2,}[\s-]?\d+", re.I)  # what may speak of the adhesive without naming it
_FUNCTION = r"(?:and|or|but|with|in|on|at|is|are|was|were|has|have|the|a|an|to|for|of|while|then|which|as|by|from|that|so|than|if|when|per|into|over|under|its|it|not|goes|gets?)"
_KIND_WORDS = r"(?:strengths?|allowables?|modul(?:us|i)|stiffness(?:es)?|thick(?:ness(?:es)?)?|expansions?|limits?|values?|stress(?:es)?)"
_WAY_WORDS = r"(?:tens(?:ion|ile)|compress(?:ion|ive|ed)|shear|along|across|longitudinal|transverse|fib(?:re|er)s?|matrix|ultimate|failure|breaking|direction)"
_PLAIN = rf"(?:is|are|was|be|of|has|have|had|a|an|the|to|at|now|about|only|just|really|as|for|in|on|its|both|same|s|one|equals?|holds?|takes?|comes?|out|set|makes?|good|{_KIND_WORDS}|{_WAY_WORDS})"
_ONLY_PLAIN = re.compile(rf"(?:[\s,:=(’'-]*\b{_PLAIN}\b)*[\s,:=(’'-]*", re.I)
_NOT_PLAIN = re.compile(rf"[^\w\s,:=(’'-]|\b(?!{_PLAIN}\b)\w+", re.I)  # the first thing that is more than that
_BESIDE = re.compile(rf"(?:[\s-]+(?!{_FUNCTION}\b)[\w/%-]+){{0,3}}[\s-]+", re.I)  # "4 mm thick carbon patch"
_SAID_OF = re.compile(rf"(?:[\s,(-]*\b(?!(?:to|has|have|had|takes?|holds?|out)\b){_PLAIN}\b)*?[\s,(-]*\b(?:for|on|in|of|at|is|as|under|when|if|once)\s+(?:(?:the|a|an|our|my|your|its|this|that)\s+)?(?!{_FUNCTION}\b)(?:[\w-]+\s+)?", re.I)  # "4 mm for the patch"
_CALLED = re.compile(rf"\s+(?:(?!{_FUNCTION}\b)[\w-]+\s+)?", re.I)  # "the carbon patch", "the T800 fabric patch"
_SHUT_IN = re.compile(r"\s*[(\[]\s*(?:(?:for|in|of|on|is|at)\s+)?(?:(?:the|a|its|our)\s+)?(?:[\w-]+\s+)?", re.I), re.compile(r"(?:['’]s)?(?:[\s-]+(?:sides?|only|alone|one|(?:fib(?:re|er)|matrix|transverse|longitudinal|along|across)?[\s-]*(?:tens(?:ion|ile)|compress(?:ion|ive)|shear)?(?:\s+(?:strength|modulus))?))?(?:\s*[,;][^()\[\]\d]*)?\s*[)\]]", re.I)  # "520 MPa (skin)"
_LOOSE = re.compile(r"\s*[,:=/|–—-]+\s*(?:the\s+)?", re.I), re.compile(r"\s*(?:[,;/|\n–—-]|\band\b|\bor\b|[.]?\s*$)", re.I)  # "520 MPa - skin, 610 MPa - patch"
_REMARK = re.compile(r"[(\[]([^()\[\]\d]*)[)\]]")
_STANDS_FOR = re.compile(r"\b(?:it|its|itself|they|their|themselves)\b|(?:,|\band|\bbut)\s+(?:is|are|has|have|takes?|holds?|carr(?:y|ies))\b", re.I)  # what goes on with something named before
_ON_THE_SAME = re.compile(r"\s*(?:[,;.]|\band\b|\bwhile\b|\bso\b)+\s*(?:(?:and|the|its|our)\s+)*", re.I), re.compile(r"\s+(?:[\w-]+\s+){0,4}(?:it|them|that|this|too|also|so|suit|likewise|same)\b", re.I)  # "and the patch goes with it"
_WHERE = re.compile(r"\b(?:under|below|beneath|beside|near|around|outside|behind|above|over|next\s+to|away\s+from)\s+(?:(?:the|a|an|our|its)\s+)?$", re.I)  # "under the patch, the skin is"
_BULLET = re.compile(r"[ \t]*(?:[-–—*•·+]|\(?\d+[.)])[ \t]+")
_A_BULLET = re.compile(rf"(?<![ \t]){_BULLET.pattern}")  # the same looked for anywhere in a line
_GOES_ON = re.compile(rf"[ \t]*(?:[()/,;&]|(?:{_FUNCTION}|thick|long|deep|wide)\b)")  # a line broken in the middle of its sentence
_UNENDED = re.compile(rf"(?:,|\b(?:{_FUNCTION}))[ \t]*\n[ \t]*$", re.I)
_TO_A_COMMA = re.compile(r"\s*[a-z][^\n,\d]{0,30}?(?:[,.;)(]|\s(?=(?:with|of|on|over|in)\b))")
_BETWEEN = re.compile(r"^\s*[,;]")  # a mark right after a way ends what it is said of
_A_PLACE = re.compile(r"\b(?:at|on|from|since|station|frame|bay|zone|rib|item|serial|number|cured)\s+(?:[a-z]+\s+)?\d+$|\b(?:at|station|frame|bay|zone|rib|cured)\s+(?:[a-z]+\s+)?\d+(?:\s*°?[CF])?\W*$", re.I)
_IT_TAKES = re.compile(r"[\s,:]*(?:(?:it|they|is|are|takes?|holds?|has|reach(?:es)?|(?:breaks?|fails?)\s+at)\s*)*", re.I)
_CELLS = re.compile(r"\||\t| {2,}|;|^\s*,\s*$")
_CELL = re.compile(r"[^\s|;,](?:(?! {2})[^\n\t|;,])*")
_UNENDED_LINE = re.compile(r"(?:\b(?:to|of|is|and|at|in|with)|[=,(])\s*$", re.I)  # "a slope of 26 to", with "1." on the next line
_PER_DEGREE = re.compile(r"\s*(?:ppm|microstrain|[µμ][εe])?\s*(?:per|/)\s*(?:°|deg(?:ree)?s?)?\.?\s*(?:[CFK]\b|(?:Celsius|Fahrenheit|kelvin)\b)", re.I)
_PARTED = re.compile(r"[,;/]|\band\b|\bwhile\b|\bbut\b|\s[-–—]\s|\n", re.I)
_ITEM = re.compile(r"^[ \t]*(\(?\d{1,2}[.)])(?=[ \t])", re.M)
_RATIO = re.compile(r"0?\.\d+")
_ONE_PLATE = re.compile(rf"\b(?:first|left(?:[\s-]hand)?|upper|top|thinner|original|existing|old)\s+(?:{_PLATE}|{_LAMINATE})\b|\b(?:{_PLATE}|{_LAMINATE})\s+(?:A|1|one)\b|\bone\s+(?:is|has|of\s+(?:them|the))\b", re.I)
_OTHER_PLATE = re.compile(rf"\b(?:second|right(?:[\s-]hand)?|lower|bottom|thicker|new|replacement)\s+(?:{_PLATE}|{_LAMINATE})\b|\b(?:{_PLATE}|{_LAMINATE})\s+(?:B|2|two|going\s+in)\b|\bthe\s+other\b", re.I)
_UNIT = r"(?:mm|in|GPa|MPa|kPa|psi|ksi|Msi)"
_WITH_A_UNIT = re.compile(rf"(?<![\w.~])(\d+(?:\.\d+)?)(?:\s*({_UNIT})\b)?(?!\.\d)")
_SLASHED = re.compile(rf"(?<![\w.\[/~-])\d+(?:\.\d+)?(?:\s*{_UNIT})?(?:\s*/\s*\d+(?:\.\d+)?(?:\s*{_UNIT})?)+(?!\s*{_UNIT}\b|\w|\.\d|\s*[/\]-])")
_PLATE_BEFORE = re.compile(rf"\b(?:{_PLATE}|{_LAMINATE})\s+$", re.I)
_IN_A_PHRASE = re.compile(rf"(?:[GMk]Pa|Msi|Poisson|S|{'|'.join(('F[126][tc]?', '[XY][tc]?', 'E[12]?', 'G(?:12|13|23)?', 'T[0-9]+', 'AS4', 'IM[0-9]+'))})\b")
_OPENS = re.compile(r"\s*[^\W\d][^\n,\d]{0,30}?(?:[,.;)(]|\s(?=(?:with|of|on|over|in)\b))")
_A_VALUE = re.compile(r"(?<![\w./-])\d[\d.]*(?![\w-]*[A-Za-z\d]|\s*(?:plies|layers)\b)[^\n]*(?<!:)\s*$")  # a number on a line that is no heading: "slope 30 to 1", but not "Plate 1:", "7075-T6 skin" or "Skin (24 plies)"
_DASHED = re.compile(r"(?<![ \t])[ \t]+[-–—][ \t]+(?=[^\W\d])")  # the bullets of a list that was put on one line
_NAMES_OF_A_LIST = re.compile(r"(?:[^,;()\d]{0,30}?\bin|[\s,(]*\b(?:for|are|as|is))\s+(?:the\s+)?(.+?)(?:,?\s*\b(?:respectively|in\s+(?:that|this)\s+order))?[\s,)]*(?:\.(?:\s.*)?)?", re.I | re.S)
_ONE_NAME = re.compile(r"(?:^|\s*(?:,\s*and\b|,|/|\band\b)\s*)((?:(?!\s*,|\s+and\b|\s*/).)+)", re.S)
_NAMES_BEFORE = re.compile(r"(?:\s+(?:thickness(?:es)?|modul(?:us|i)|strengths?))?\s*(?:[:=]|\b(?:are|is|of|at)\b)(?:\s+now)?\s*$|\s+(?:thickness(?:es)?|modul(?:us|i)|strengths?)\s*$", re.I)
_NAMES_SHUT_IN = re.compile(r"[^,;()\d]{0,30}\(([^()]+)\)")  # "54 MPa and 210 MPa (tension, compression)"
_NEXT_ONE = re.compile(r"[\s:=(]*(?:(?:is|are|of|at|only|now)\s+)*", re.I)
_JOINED = re.compile(r"(?:[\s,/;|&=()\[\]–—-]|\band\b|\bor\b)*", re.I)  # nothing but marks between two numbers of one list
_AGAINST = re.compile(r"[\s,(]*\b(?:against|versus|vs\.?|where|compared\s+(?:to|with))\b\s*(?:the\s+)?", re.I)  # "3.8 mm against 3.4 mm": the second is the other thing's
_AND = re.compile(r"\s*(?:,|/|&|\band\b|\bor\b|\bas\s+well\s+as\b)\s*(?:(?:the|its|our|in|for|on|of)\s+)*", re.I)
_CONNECTS = re.compile(r"(?:[\s,]*\b(?:and|or|on|in|to|with|over|plus|then|while|but|a|an|the|for|of|by|is|goes)\b)*[\s,]*", re.I)
_WITHIN = re.compile(r"['’]?s?\s+(?:on|in|over|into|under|against|to|between|around)\s+(?:(?:the|a|an|our|my|your|this|that|its)\s+)?(?:[\w-]+\s+)?", re.I)  # "the patch on this skin", "the bond between the patch and the skin"
_OF_THAT = re.compile(r"[\s,(]*(?:(?:of|with|at|which|that|whose)\b.*)?", re.I | re.S)
_CARRIED = re.compile(r"^\W*(?:(?:and|with|but|so|now)\s+)*(?:it|its|it['’]s|this|they|their|the\s+same)\b", re.I)
_IN_TURN = re.compile(r"\brespectively\b|\bin\s+(?:that|this|the\s+same)\s+order\b", re.I)
_BESIDE_IT = re.compile(r"\b(?:than|unlike|versus|vs\.?|compared\s+(?:to|with)|instead\s+of|not|nor|without)\s+(?:(?:on|in|for|of|to)\s+)?(?:(?:the|a|an|our|my|your|this|that|its)\s+)?$", re.I)  # "stronger than the laminate, 700 MPa" says nothing of the laminate
_ITS_OWN = re.compile(r"\s*(?:,?\s*(?:of|with|at|which|that|whose)\b.*|\(.*)?", re.I | re.S)  # but "stronger than the laminate, which is 500 MPa" does
_ITS_VERY_OWN = re.compile(r"\s*(?:,?\s*(?:which|whose)\b.*|\(.*)", re.I | re.S)
_IS_WHAT = re.compile(r"(?:\s*[,:;–—-]?\s*\b(?:that|this|which))?\s+(?:is|was|are|were|would\s+be)\b", re.I)
_SO_IS = re.compile(r"\b(?:so\s+(?:is|does|do|are|has|have|will)|like(?:wise)?|as\s+(?:is|does|has|on|in|for|the)|the\s+same\s+(?:as|for|on|in|goes)|match(?:es|ing)?|follow(?:s|ing)?|equal\s+to|too|also|as\s+well)\b", re.I)
_SAME = re.compile(r"(?P<rest>\b(?:otherwise|rest|else|apart|except)\b[^.;]*?)?\b(?:same|identical|equal|alike)\b(?P<of>(?:\s+(?!(?:as|for|in|on|to|of|put|goes|is)\b)[\w-]+){0,4})", re.I)
_MATERIAL = re.compile(r"\b(?:material|pl(?:y|ies)|laminate|skin|plate|panel|stuff|properties|prepreg|fib(?:re|er)|layup|lay-up)s?\b", re.I)


@dataclass
class _Of:
    """What a number is said of: `names`, the things its words name, `may`, those they leave possible beside them, and whether the words say it of them and nothing stands between."""

    names: set[str] = field(default_factory=set)
    may: set[str] = field(default_factory=set)
    plainly: bool = False


class _Sides:
    """The sides a message names, with those its own names stand for, "the titanium"."""

    def __init__(self, sentence: str, names: dict[str, set[str]], alike: bool) -> None:
        self.sentence, self.alike = sentence, alike
        self.has_patch = bool(re.search(rf"\b{_PATCH}\b", sentence, re.I))
        known = {name: {side for side, all_of in names.items() if name in all_of} for all_of in names.values() for name in all_of}
        self.names = [(re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.I), frozenset(sides)) for name, sides in sorted(known.items(), key=lambda one: -len(one[0]))
                      if name.strip() and not re.fullmatch(rf"(?:the\s+)?(?:{_THINGS.pattern})", name.strip(), re.I)]

    def named(self, start: int, stop: int) -> list[tuple[int, int, frozenset[str], bool]]:
        """The things named between two places of the message, in order: where, the sides each is, and whether it is sure to be them."""
        text = self.sentence[start:stop]
        called: list[tuple[int, int, frozenset[str], bool]] = []
        for words, sides in self.names:
            called += [(m.start(), m.end(), sides, True) for m in words.finditer(text) if not any(a < m.end() and m.start() < b for a, b, *_ in called)]
        out = list(called)
        for m in _THINGS.finditer(text):
            own = next((one for one in called if one[0] < m.end() and m.start() < one[1]), None)
            beside = next((one for one in called if one in out and one[1] <= m.start() and _CALLED.fullmatch(text[one[1]:m.start()])), None)
            if own:  # a name with the word in it, "carbon plate"
                continue
            before = text[:m.start()]
            if m["both"]:
                out.append((m.start(), m.end(), _PLATES, True))
            elif m["patch"] or m["adhesive"]:
                if beside:  # "the carbon patch" is the patch, whatever carbon is
                    out.remove(beside)
                out.append((m.start(), m.end(), frozenset({"patch" if m["patch"] else "adhesive"}), True))
            elif beside:  # "the steel plate" is the steel
                continue
            elif _ONE_OF_TWO.search(before) or not self.has_patch and self.alike and m["plate"] or not self.has_patch and not self.alike and not _PLAIN_BEFORE.search(self.sentence[:start + m.start()]):
                # one of two plates, and which is not said; and of a plate with the same plate put back, "the plate" is what both sides are
                out.append((m.start(), m.end(), _PLATES, False))
            else:
                out.append((m.start(), m.end(), frozenset({"laminate"}), True))
        remarks = [m.span() for m in _REMARK.finditer(text) if not _alone(m[1])]  # "(from the panel tests)" need not name whose value it is
        out = [(a, b, sides, sure and not any(c < a < d for c, d in remarks)) for a, b, sides, sure in out]
        out.sort()
        out = [one for n, one in enumerate(out) if not (n + 1 < len(out) and _WHERE.search(text[:one[0]]) and re.match(r"\s*,", text[one[1]:]))]
        # "a laminate patch" is a patch, and "the patch on the skin", "the bond between patch and skin" the first of them, unless a value is given to the last: "the patch on a skin of 3 mm"
        out = [one for one in out if not _BESIDE_IT.search(text[:one[0]]) or len(out) == 1 or one is out[-1] and _ITS_OWN.fullmatch(text[one[1]:])]
        if len(out) > 1 and _BESIDE_IT.search(text[:out[-1][0]]) and _ITS_VERY_OWN.fullmatch(text[out[-1][1]:]):
            out = out[-1:]
        kept: list[tuple[int, int, frozenset[str], bool]] = []
        within = False
        for n, one in enumerate(out):
            gap = text[kept[-1][1]:one[0]] if kept else ""
            last = max(b for _, b, *_ in out)
            if kept and re.fullmatch(r"\s+", gap) and one[2] == {"patch"}:
                kept[-1] = one
                continue
            between = text[out[n - 1][1]:one[0]] if n else ""
            within = bool(kept) and (_WITHIN.fullmatch(between) is not None or within and _AND.fullmatch(between) is not None)
            if within and not _OF_THAT.fullmatch(text[last:]):
                continue
            kept.append(one)
        return [(start + a, start + b, sides, sure) for a, b, sides, sure in kept]


@lru_cache(maxsize=8192)
def _at_a_place(text: str, start: int, stop: int) -> bool:
    """Whether a number is where something is, "at station 120", by the words before it on its line."""
    return _A_PLACE.search(text, max(text.rfind("\n", 0, start) + 1, stop - REACH // 2), stop) is not None


def _from(starts: list[int], a: int, b: int) -> bool:
    """Whether one of these, in order, stands from `a` to before `b`."""
    return bisect_left(starts, a) < bisect_left(starts, b)


class _Reader:
    """What each number of a message is said of, where `named(start, stop)` finds the things looked for: the sides, or the ways of a strength."""

    def __init__(self, read: _Read, named: Callable[[int, int], list[tuple[int, int, frozenset[str], bool]]], layups: Iterable[tuple[int, int]] = (), sides: Any = None) -> None:
        self.text, self.named, self.sides = read.sentence, named, sides or named
        items = [m.span(1) for m in _ITEM.finditer(self.text)]
        items = items if len(items) > 1 else []
        for a, b in items:  # "2. " before a line is a bullet, and ends no sentence
            self.text = f"{self.text[:a]}{'-'.ljust(b - a)}{self.text[b:]}"
        self.spans = sorted({*((p.start, p.stop) for p in read.places if not any(a <= p.start < b for a, b in items)), *layups})
        for _, b in self.spans:  # "13e-6 per °F for the skin": the rest of a value's unit
            if m := _PER_DEGREE.match(self.text, b):
                self.text = f"{self.text[:b]}{' ' * len(m[0])}{self.text[m.end():]}"
        self.values = [one for one in self.spans if self.unit(one) or not _at_a_place(self.text, *one)]
        self.begins, self.begun = [a for a, _ in self.spans], [a for a, _ in self.values]
        self.outside = Taken(self.text, ((a + 1, b) for a, b in self.spans))  # the places that stand in no value
        self.parts = [line for m in _PARTS.finditer(self.text) for line in self.lines(m.start(), m.end())]

    def lines(self, start: int, stop: int) -> list[tuple[int, int]]:
        """A sentence cut at the end of every line that has a number: such a line stands alone. A line with none is the heading of what follows it, and stays with it."""
        out, begun, counted = [], start, False
        for m in re.finditer(r"[^\n]*(?:\n|$)", self.text[start:stop]):
            a, b = start + m.start(), start + m.end()
            if counted and self.text[a:b].strip() and (_BULLET.match(self.text, a, b) and not not self.outside.free(a, a + 1) or not self.goes_on(begun, a, b)):
                out, begun, counted = [*out, (begun, a)], a, False
            counted = counted or _from(self.begins, a, b) or self.a_value(a, b)
        return [cut for one in [*out, (begun, stop)] for cut in self.dashed(*one)]

    def a_value(self, a: int, b: int) -> bool:
        """Whether a line has a number of its own. A place, a year or how it was cured beside a side's name is none: "Skin at station 120", "Patch, cured at 120 C"."""
        if _from(self.begun, a, b):
            return True
        text = re.sub(r"\([^()]*\)", "", _A_BULLET.sub("", self.text[a:b], count=1))
        return _A_VALUE.search(text) is not None and not (_A_PLACE.search(text) and self.named(a, b))

    def goes_on(self, begun: int, a: int, b: int) -> bool:
        """Whether a line without a bullet is the rest of the sentence above it, broken for width: "54 GPa and" before it, or it opens with "thick" or, where the sentence did not open so, with
        "skin,". Never a line that heads the ones after it, nor one that opens with a side's name after a bullet, with a capital or where it is a name alone and had room on the line above."""
        if not self.outside.free(a, a + 1):  # inside a value: "700\nMPa"
            return True
        if not self.a_value(a, b) and (re.search(r":\W*$", self.text[a:b]) or _BULLET.match(self.text, b)) or not self.text[self.text.rfind("\n", 0, a - 1) + 1:a].strip():
            return False
        if _GOES_ON.match(self.text, a, b) or _UNENDED.search(self.text[begun:a]):
            return True
        above, first = self.text[self.text.rfind("\n", 0, a - 1) + 1:a - 1], self.text[a:b].split()[0]
        room = not (self.a_value(a, b) or re.search(r"[.;]\s*$", self.text[a:b])) and max(map(len, self.text.split("\n"))) - len(above) > len(first)
        named, opened = _TO_A_COMMA.match(self.text, a), _OPENS.match(self.text, begun)
        return bool(named and not room and not _BULLET.match(self.text, begun) and self.named(a, named.end()) and not (opened and self.named(begun, opened.end())))

    def dashed(self, start: int, stop: int) -> list[tuple[int, int]]:
        """The same for a list whose line ends were lost, "skin 2 mm - patch 3 mm - slope 20 to 1": cut at its dashes where each stands between a number and a name with its own number, and not where only the first names a thing: "Skin: 2 mm - modulus 60 GPa"."""
        cuts = [m.start() for m in _DASHED.finditer(self.text, start, stop)]
        pieces = list(zip([start, *cuts], [*cuts, stop]))
        own = [self.spans[bisect_left(self.begins, a):bisect_left(self.begins, b)] for a, b in pieces]
        whole = all(re.match(r"[^,;(\d]*(?<![\d.])\d" if n else r"[^,;(]*\s\d", self.text[a:b]) and (b == stop or not n or not self.text[n[-1][1]:b].strip()) for (a, b), n in list(zip(pieces, own))[1:])
        return pieces if len(cuts) > 1 and whole and own[0] and any(self.named(a, b) for a, b in pieces[1:]) and not self.text[own[0][-1][1]:cuts[0]].strip() else [(start, stop)]

    def heading(self, n: int) -> list[tuple[int, int, frozenset[str], bool]] | None:
        """What the lines above a line name for it: the heading they stand under for sure, and a thing on another line, which has a number of its own, perhaps."""
        def glue(n: int) -> bool:
            return any(sides == {"adhesive"} for _, _, sides, _ in self.sides(*self.parts[n]))
        def under(n: int) -> bool:  # the next line, or one after "The skin." on a line of its own
            (a, b), top = self.parts[n - 1], self.parts[n][0]
            return b == top or self.text[b:top] == "." and "\n" in self.text[top:top + 2] and len(self.text[a:b].split()) <= 3 and not _from(self.begins, a, b)
        while n and under(n):
            if glue(n) and not glue(n - 1):  # "Modulus" over the sides' is not over "Adhesive: G = 540 MPa"
                return None
            n -= 1
            a, b = self.parts[n]
            top = self.text.rfind("\n", a, min([b, *self.begun[(first := bisect_left(self.begun, a)):first + 1]])) + 1
            on_it, over_it = self.named(max(a, top), b), self.named(a, top) if top > a else []
            if on_it:
                return [(c, d, sides, False) for c, d, sides, _ in on_it]
            if over_it:
                return over_it if len({sides for _, _, sides, _ in over_it}) == 1 else [(c, d, sides, False) for c, d, sides, _ in over_it]
        return None

    def part(self, at: int) -> tuple[int, int]:
        return next(((a, b) for a, b in self.parts if a <= at < b), (0, len(self.text)))

    def gaps(self, span: tuple[int, int]) -> tuple[list[tuple[int, int]], tuple[int, int]]:
        """The words before a number, back to the one before it and so on to its sentence's start, nearest first; and those after it, up to the next."""
        start, stop = self.part(span[0])
        before = [s for s in self.spans[bisect_left(self.begins, start):bisect_left(self.begins, span[0])] if s[1] <= span[0]]
        edges = [start, *(s[1] for s in before)], [*(s[0] for s in before), span[0]]
        after = min([stop, *self.begins[(first := bisect_left(self.begins, span[1])):first + 1]])
        return list(zip(*edges))[::-1], (span[1], after)

    def attached(self, start: int, stop: int) -> tuple[set[str], int, bool]:
        """The thing the number that ends at `start` is written right before, "4 mm patch", "4 mm for the patch", where its words end, and whether it stands beside it."""
        found = self.named(start, stop)
        if not found or "\n" in self.text[start:found[0][0]] and re.match(r"[ \t]*(?:[:\n]|$)", self.text[found[0][1]:]):  # nothing, or the heading of the next list
            return set(), start, False
        between = self.text[start:found[0][0]]
        if _SHUT_IN[0].fullmatch(between) and (shut := _SHUT_IN[1].match(self.text, found[0][1], stop)):
            return set(found[0][2]), shut.end(), False
        if re.search(r"[(\[][^)\]]*$", between):  # a remark with more in it than the thing: "(as the laminate supplier says)"
            return set(), start, False
        beside = _BESIDE.fullmatch(between) is not None
        if not beside and not _SAID_OF.fullmatch(between):
            return set(), start, False
        out, end = set(found[0][2]), found[0][1]
        for a, b, sides, _ in found[1:]:
            if re.search(r"[,;]", self.text[end:a]) and _from(self.begins, stop, stop + 1) and re.fullmatch(rf"(?:\s+{_KIND_WORDS})?{_NEXT_ONE.pattern}", self.text[b:stop], re.I):  # "185 MPa in compression, shear strength 79 MPa"
                break
            if not _AND.fullmatch(self.text[end:a]) and not (out == {"laminate"} and sides == _PLATES and re.fullmatch(r"\s+(?:on|at|in|for)\s+", self.text[end:a])):  # "a 700 MPa laminate on both sides"
                break
            out, end = out | sides, b
        if re.search(r"[,;]", between) and stop > end and _from(self.begins, stop, stop + 1) and _NEXT_ONE.fullmatch(self.text[end:stop]):  # "210 MPa, in shear 86 MPa": it is the next number's
            return set(), start, False
        return out, end, beside

    def run(self, span: tuple[int, int]) -> tuple[set[str], bool]:
        """The thing named after the last number of the list a number stands in, "2.7 mm, 72 GPa and 590 MPa for the patch", and whether it is of them all: of two in one unit it may be the last's alone."""
        row = self.row(span)
        units = [self.unit(one) for one in row[row.index(span):]]
        return (self.attached(*self.gaps(row[-1])[1])[0] if row[-1] != span else set()), len(set(units)) == len(units) or bool(self.names(span))

    def row(self, span: tuple[int, int]) -> list[tuple[int, int]]:
        """The numbers of the list a number stands in, with nothing but marks between them."""
        begin, stop = self.part(span[0])
        within = [s for s in self.spans[bisect_left(self.begins, begin):bisect_left(self.begins, stop)] if s[1] <= stop]
        if span not in within:
            return [span]
        first = last = within.index(span)
        while first and _JOINED.fullmatch(self.text[within[first - 1][1]:within[first][0]]):
            first -= 1
        while last + 1 < len(within) and _JOINED.fullmatch(self.text[within[last][1]:within[last + 1][0]]):
            last += 1
        return within[first:last + 1]

    def stands_before(self, start: int, span: tuple[int, int]) -> bool:
        """Whether the last thing named between two numbers stands right before the second, and is said of it."""
        found = self.named(start, span[0])
        return bool(found) and _NEXT_ONE.fullmatch(self.text[found[-1][1]:span[0]]) is not None

    def in_order(self, span: tuple[int, int]) -> set[str] | None:
        """What a number is said of where as many names follow a list of one unit as it has numbers: "2150 MPa and 1300 MPa for Xt and Xc". They go in order; an empty set is a name not known."""
        row, names = self.of_one_unit(span), self.names(span)
        own = [set().union(*(sides for _, _, sides, _ in self.named(*name))) for name in names]
        return own[row.index(span)] if any(own) else None

    def of_one_unit(self, span: tuple[int, int]) -> list[tuple[int, int]]:
        """The numbers of a list right beside this one that share its unit, a bare one taking the unit after it: of "0.29, 1980 MPa and 1240 MPa" the last two."""
        whole = self.row(span)
        first = last = whole.index(span)
        unit = next((self.unit(one) for one in whole[first:] if self.unit(one)), "")

        def goes(one: tuple[int, int]) -> bool:
            return self.unit(one) in (unit, "") and not (unit and _RATIO.fullmatch(self.text[slice(*one)]))
        while first and goes(whole[first - 1]):
            first -= 1
        while last + 1 < len(whole) and goes(whole[last + 1]):
            last += 1
        return whole[first:last + 1]

    def names(self, span: tuple[int, int]) -> list[tuple[int, int]]:
        """The names that follow a list of one unit, or stand right before it, where there are as many as it has numbers, or none: "for Xt and Xc", "skin and patch are 2.6 mm and 3.2 mm"."""
        row = self.of_one_unit(span)
        if len(row) < 2:
            return []
        begin, stop = self.gaps(row[-1])[1]
        listed = _NAMES_OF_A_LIST.fullmatch(self.text[begin:stop]) or _NAMES_SHUT_IN.match(self.text[begin:stop])
        found = [(begin + listed.start(1) + m.start(1), begin + listed.start(1) + m.end(1)) for m in _ONE_NAME.finditer(listed[1])] if listed else []
        if len(found) == len(row) and all(len(self.text[a:b].split()) <= 3 for a, b in found):
            return found
        begin, stop = self.gaps(row[0])[0][0]
        listed = _NAMES_BEFORE.search(self.text[begin:stop])
        found = [(begin + m.start(1), begin + m.end(1)) for m in _ONE_NAME.finditer(self.text[begin:begin + listed.start()])][-len(row):] if listed else []
        def fits(found: list[tuple[int, int]]) -> bool:
            return len(found) == len(row) and all(self.named(a, b) or self.text[a:b] == "S" for a, b in found) and all(len(self.text[a:b].split()) <= 3 for a, b in found[1:])
        return next((one for one in (found, self.heads(row)) if fits(one)), [])

    def heads(self, row: list[tuple[int, int]]) -> list[tuple[int, int]]:
        """The heads of a table's columns over a row of it: the nearest line above with no number and as many names as the row has numbers, each in a cell of its own."""
        top = self.text.rfind("\n", 0, row[0][0]) + 1
        if "\n" in self.text[top:row[-1][1]] or not all(_CELLS.search(self.text[a[1]:b[0]]) for a, b in zip(row, row[1:])):
            return []
        while top > 0:
            stop, top = top - 1, self.text.rfind("\n", 0, top - 1) + 1
            cells = [(top + m.start(), top + m.end()) for m in _CELL.finditer(self.text[top:stop])]
            named = [cell for cell in cells if self.named(*cell)]
            if named:
                return named if len(named) == len(row) and not _from(self.begins, top, stop) else []
            if not self.text[top:stop].strip():
                return []
        return []

    def unit(self, span: tuple[int, int]) -> str:
        return re.sub(r"[\d.,\s]+", "", self.text[slice(*span)])

    def loose(self, start: int, stop: int) -> set[str]:
        """The thing named between two marks after the number that ends at `start`: "520 MPa - skin, 610 MPa - patch". It may be of the number before it or of the one after."""
        found = self.named(start, stop)
        return set(found[0][2]) if found and _LOOSE[0].fullmatch(self.text[start:found[0][0]]) and _LOOSE[1].match(self.text, found[0][1], stop) else set()

    def of_the_one_before(self, span: tuple[int, int], names: set[str]) -> bool:
        """Whether what a number was read as said of, the thing named right before it, may be what the number before it is said of: "590 MPa on average for the skin, 640 MPa", where nothing else says it of 590 MPa."""
        gaps, after = self.gaps(span)
        after = after[0], after[0] + len(self.text[slice(*after)].partition("\n")[0])  # a name on the next line heads what follows it
        if not any(self.named(*gap) for gap in gaps) and (found := self.named(*after)) and not any(sides <= names for _, _, sides, _ in found):  # "; 640 MPa on average for the patch", after a clause of the skin's
            return True
        if len(gaps) < 2 or not (found := self.named(*gaps[0])) or not _PARTED.search(self.text[found[-1][1]:span[0]]):
            return False
        before = max(s for s in self.spans if s[1] <= span[0])
        return bool(self.unit(before)) and not self.attached(*gaps[0])[0] and not self.named(*gaps[1])

    def said_of(self, span: tuple[int, int]) -> _Of:
        out = self.read_of(span)
        ahead, row = self.attached(*self.gaps(span)[1])[0], self.of_one_unit(span)
        if ahead and len(row) > 1 and span == row[-1] and out.names == ahead and not self.names(span) and re.match(r"\s*[,:;(–—-]", self.text[span[1]:]):  # "395 MPa and 560 MPa, the skin being the weaker": a remark on both numbers
            return _Of(set(), set(_PLATES) | out.may, False)
        return _Of(set(), out.may, False) if out.names and not self.attached(*self.gaps(span)[1])[0] and self.of_the_one_before(span, out.names) else out

    def read_of(self, span: tuple[int, int]) -> _Of:
        if (own := self.in_order(span)) is not None:
            return _Of(own, set(own), bool(own))
        gaps, after = self.gaps(span)
        ahead, _, beside = self.attached(*after)
        if not ahead and len(gaps) > 1 and _AGAINST.fullmatch(self.text[slice(*gaps[0])]):
            return _Of(set(), set(_PLATES))
        near = self.named(*gaps[0])
        if near and not beside and len(gaps) > 1:  # "700 MPa for the patch and 500 MPa for the laminate": the first is of the number before
            taken, end, _ = self.attached(*gaps[0])
            if taken and (self.text[end - 1] in ")]" or _BETWEEN.search(self.text[end:gaps[0][1]]) and self.named(end, gaps[0][1]) and self.stands_before(end, span)):  # "620 MPa for the skin, for the patch 445 MPa"
                near = self.named(end, gaps[0][1])
            elif taken and ahead and _CONNECTS.fullmatch(self.text[end:gaps[0][1]]):
                near = []
        if not ahead and (after_it := self.loose(*after)) and (len(gaps) == 1 and not near or len(gaps) > 1 and self.loose(*gaps[0])):
            if not self.named(*gaps[-1]):  # no thing before the first number of the sentence: each stands after its own
                return _Of(after_it, set(after_it), False)
            return _Of(set(), set(_PLATES) | after_it, False)
        if ahead and (beside or not near):
            return _Of(ahead, set(ahead), True)
        if not ahead:
            of_all, whole = self.run(span)
            if of_all and not any(self.named(*gap) for gap in gaps[:1]):
                return _Of(of_all if whole else set(), set(of_all) if whole else set(_PLATES) | of_all, False)
        here = next((self.its_own(gap, found) for gap in gaps if (found := self.named(*gap))), None)
        plainly = bool(near) and _ONLY_PLAIN.fullmatch(self.text[near[-1][1]:span[0]]) is not None
        if here is None:
            here = self.heading(next((n for n, (a, b) in enumerate(self.parts) if a <= span[0] < b), 0))
        if here is None:
            here = self.carried(span)
        if not here and not ahead and (told := _IS_WHAT.match(self.text[slice(*after)])):  # "700 MPa is what the patch can take"
            here = [(a, b, sides, sure and "," not in self.text[after[0] + told.end():a]) for a, b, sides, sure in self.named(*after)]
        if here and here[-1][1] <= span[0] and _STANDS_FOR.search(self.text[here[-1][1]:span[0]]):  # "it is let into a 2.6 mm skin and is itself 2.9 mm": which of the things named goes on is not known
            said = self.named(self.part(here[-1][0])[0], here[-1][1])
            if len({sides for _, _, sides, _ in said}) > 1:
                here = [(a, b, sides, False) for a, b, sides, _ in said]
        out = _Of(set().union(*(sides for _, _, sides, sure in here if sure)), set().union(*(sides for _, _, sides, _ in here)), plainly)
        if ahead:
            out = _Of(out.names | ahead, out.may | ahead, False)
        return out

    def its_own(self, gap: tuple[int, int], found: list[tuple[int, int, frozenset[str], bool]]) -> list[tuple[int, int, frozenset[str], bool]]:
        """The things named in some words before a number, unsure where they are of the number before those: "3 mm in the skin and 3.5 mm in the patch, modulus 62 GPa and 70 GPa"."""
        taken, end, beside = self.attached(*gap) if any(stop == gap[0] for _, stop in self.spans) else (set(), 0, False)
        if taken and not beside and not re.match(r"\W*(?:is|are|has|have|takes?|holds?|with|of)\b", self.text[end:gap[1]], re.I) or _IN_TURN.search(self.text[slice(*self.part(gap[0]))]):
            return [(a, b, sides, sure and a >= end and not _IN_TURN.search(self.text[slice(*self.part(gap[0]))])) for a, b, sides, sure in found]
        return found

    def carried(self, span: tuple[int, int]) -> list[tuple[int, int, frozenset[str], bool]]:
        """What "its" stands for, or what a list after a semicolon goes on with: the one thing the sentence before names."""
        n = next((n for n, (a, b) in enumerate(self.parts) if a <= span[0] < b), 0)
        while n and (_CARRIED.search(self.text[self.parts[n][0]:span[0]]) or self.text[self.parts[n - 1][1]:self.parts[n][0]].strip() == ";"):
            n -= 1
            found = self.named(*self.parts[n])
            if found:
                plural = re.match(r"\W*(?:their|these|those|they|them)\b", self.text[slice(*self.parts[n + 1])], re.I)  # of both sides, though the clause before may name one
                return found if len({sides for _, _, sides, _ in found}) == 1 and not plural else [(a, b, sides, False) for a, b, sides, _ in found]
        return []


# a ply's values by the letters engineers write for them; "S" alone is a glass too, so it is none
_LETTERS = {"F1t": r"F1t|F11t|S1t|X_?[tT]", "F1c": r"F1c|F11c|S1c|X_?[cC]", "F2t": r"F2t|F22t|S2t|Y_?[tT]", "F2c": r"F2c|F22c|S2c|Y_?[cC]", "F6": r"F6|F12|S6|S_?12", "E1": r"E_?1|E_?11", "E2": r"E_?2|E_?22", "G12": r"G_?12",
            "nu12": r"nu_?12|v12|ν12"}
_ANY_LETTERS = "|".join(_LETTERS.values())


def _alone(text: str) -> bool:
    """Whether a sentence is no more than the answer to which side or which way it is: "Both", "the patch only", "in compression", "the strength along the fibres in tension", "F1t"."""
    words = re.sub(rf"{_THINGS.pattern}|\b(?:{_ANY_LETTERS}|S)\b|\b(?:along|across)\s+the\s+fib(?:re|er)s?\b|\bPoisson(?:['’]s)?\s+ratio\b|\b(?:I|we|mean|meant|said|think|say|so|neither|here|side|{_PLAIN}|only|alone|just|yes|no|it|it['’]s|that|sides?|of|them|and|too|please)\b", " ", text, flags=re.I)
    return not re.search(r"\w", words) and len(text.split()) <= 14


@lru_cache(maxsize=4096)
def _picks(text: str, key: str) -> bool:
    """Whether an answer names this very value: by its letters, or by every way its words say of it, "tension along the fibres" for F1t. The question offered it in such words, so it settles it."""
    letters = {one for one, written in _LETTERS.items() if re.search(rf"\b(?:{written})\b", text)} | ({"F6"} if re.search(r"\bS\b", text) else set())
    if letters:
        return key in letters
    text = re.sub(r"\bacross\s+(?:the\s+)?fib(?:re|er)s?\b", "across", text, flags=re.I)  # "fibres" there is not "along the fibres"
    said = [[keys for words, keys in group.values() if re.search(rf"\b{words}\b", text, re.I)] for group in _GROUPS[:2]]
    kinds = {kind for kind, words in _KINDS.items() if words.search(text)}
    if kinds and _kind(f"both.{key}") not in kinds:
        return False
    return any(said) and all(any(key in keys for keys in one) for one in said if one) or not any(said) and re.search(rf"\b{re.escape(_of_key(key))}\b", text, re.I) is not None


def _same_for_both(read: _Read, span: tuple[int, int], path: str, part: tuple[int, int]) -> bool:
    """Whether the message says that what is said of one side is the other's too, for this kind of value: "the same strength", "the same material", which is no thickness."""
    kind = _kind(path)
    for m in _SAME.finditer(read.sentence):
        if m["rest"] and part[0] <= m.start() < part[1]:
            continue
        kinds = {k for k, words in _KINDS.items() if words.search(m["of"])}
        if kind in kinds or not kinds and (kind != "thickness" or not _MATERIAL.search(m["of"])) and not (kind == "thickness" and _MATERIAL.search(read.sentence[m.end():m.end() + 20])):
            return True
    return False


# ------------------------------------------------------------------------------------------- the ways of a strength or a modulus
_STRENGTH = r"(?:strengths?|allowables?|modul(?:us|i)|stiffness(?:es)?|limits?|expansions?|properties|values?)"
_GROUPS: list[dict[str, tuple[str, frozenset[str]]]] = [
    {"tension": (r"tens(?:ion|ile)", frozenset({"tension_strength", "F1t", "F2t", "modulus", "E1", "E2"})), "compression": (r"compress(?:ion|ive|ed)", frozenset({"compression_strength", "F1c", "F2c", "modulus", "E1", "E2"})),
     "shear": (r"shear", frozenset({"shear_strength", "shear_modulus", "F6", "G12"}))},
    {"along": (r"(?:along(?:\s+(?:the\s+)?fib(?:re|er)s?)?|longitudinal|fib(?:re|er)(?:[\s-]direction)?s?(?!\s+(?:laminate|plate|skin|patch|pl(?:y|ies)|tape|fabric|reinforced|composite|volume)))", frozenset({"F1t", "F1c", "E1", "alpha1", "tension_strength", "compression_strength", "modulus"})),
     "across": (r"(?:across(?:\s+(?:the\s+)?fib(?:re|er)s?)?|transverse|matrix)", frozenset({"F2t", "F2c", "E2", "alpha2"}))},
    {key: (rf"(?:{written})", frozenset({key})) for key, written in _LETTERS.items()}]
_A_STRENGTH = re.compile(rf"\b{_STRENGTH}\b", re.I)
_STRENGTH_THEN = re.compile(rf"\b{_STRENGTH}\s*,\s*$", re.I)
_LEADS = re.compile(r"\b(?:in|under|for|on|when|if|once)\s+$", re.I)
_A_WORD = re.compile(r"\w")
_MADE_OF = re.compile(r"\b(?:carbon|glass|aramid|natural|basalt|boron)[\s-]+$", re.I)
_LOADED = re.compile(r"\b(?:load(?:ed|s|ing)?|forces?|pull(?:s|ed|ing)?|push(?:ed|es|ing)?|carr(?:y|ies)|test(?:ed)?|joint|scarf|repair)\b", re.I)


class _Ways:
    """The ways of one group a message names of a strength: "in tension", "compressive"."""

    def __init__(self, sentence: str, group: dict[str, tuple[str, frozenset[str]]]) -> None:
        self.sentence, self.keys = sentence, {way: keys for way, (_, keys) in group.items()}
        letters = "F1t" in group
        self.words = [(way, re.compile(rf"\b{words}\b", 0 if letters else re.I)) for way, (words, _) in group.items()]
        self.letters = letters
        self.known: dict[tuple[int, int], list[tuple[int, int, frozenset[str], bool]]] = {}  # what was found where, as each number asks of the same words

    def all(self, start: int, stop: int) -> list[tuple[int, int, frozenset[str], bool]]:
        if (start, stop) not in self.known:
            self.known[start, stop] = self._all(start, stop)
        return self.known[start, stop]

    def _all(self, start: int, stop: int) -> list[tuple[int, int, frozenset[str], bool]]:
        text = self.sentence[start:stop]
        found = sorted((m.start(), m.end(), way) for way, words in self.words for m in words.finditer(text) if not ends_at(_MADE_OF, text, m.start()))
        furthest = [0, *accumulate((b for _, b, _ in found), max)]
        found = [one for n, one in enumerate(found) if furthest[n] < one[1] and not (n + 1 < len(found) and found[n + 1][0] == one[0])]  # the "fibres" of "across the fibres" are not "along" them
        return [(start + a, start + b, frozenset({way}), self.letters or self.of_a_strength(start, a, b, stop)) for a, b, way in found]

    def of_a_strength(self, start: int, a: int, b: int, stop: int) -> bool:
        """Whether a way's word is said of a strength, and not of the load: "compressive strength", "the strength in compression", "in compression it holds", "compression: 700 MPa"."""
        at, after = start + a, self.sentence[start + b:stop]
        of_strength = next_start(_A_STRENGTH, self.sentence, max(start, self.sentence.rfind(",", start, at) + 1, self.sentence.rfind(";", start, at) + 1))  # with no comma after it
        of_strength = of_strength if of_strength < at else None
        loaded, loaded_after = next_start(_LOADED, self.sentence, start) < at, next_start(_LOADED, self.sentence, start + b) < stop
        if re.match(rf"(?:[\s-]+(?!{_FUNCTION}\b)[\w-]+){{0,2}}[\s-]+{_STRENGTH}\b|\s*(?:,|and|or|/)\s*(?:tens|compress|shear|transverse|along|across)", after, re.I):
            return True
        lead = _LEADS.search(self.sentence, max(start, at - REACH), at)
        if lead and _STRENGTH_THEN.search(self.sentence, max(start, lead.start() - REACH), lead.start()) and re.match(r"\s*,", after):  # "the strength, in compression, is"
            return True
        if lead and not loaded and _IT_TAKES.fullmatch(after):  # "in compression it takes 1420 MPa along the fibres and 225 MPa across"
            return True
        if lead:
            return of_strength is not None and not next_start(_LOADED, self.sentence, of_strength) < at or not _A_WORD.search(self.sentence, start, lead.start()) and not loaded_after
        return of_strength is not None or not loaded and next_start(_NOT_PLAIN, self.sentence, start + b) >= stop or not _A_WORD.search(self.sentence, start, at) and not loaded_after


_TENSION_OR_NOT = re.compile(r"\b(?:tens|compress|pull|push)\w*", re.I)


def _size(reader: _Reader, span: tuple[int, int]) -> float:
    return float(re.sub(r"[^\d.]", "", reader.text[slice(*span)]).strip(".") or 0)


def _by_custom(reader: _Reader, span: tuple[int, int]) -> str | None:
    """A ply's strength or modulus in a list that names none of them, by the order every data sheet gives them in, and only where the sizes bear it out: "strengths 2300, 1400, 62, 240 and
    88 MPa" are Xt, Xc, Yt, Yc and S, as no other order has both fibre strengths far above and the matrix stronger in compression."""
    row, (start, stop) = reader.of_one_unit(span), reader.part(span[0])
    if len(row) == 2:  # "2050/1250 MPa along, 58/210 MPa across": the matrix is stronger in compression, so tension stands first
        rows = list(dict.fromkeys(tuple(reader.of_one_unit(s)) for s in reader.spans if start <= s[0] < stop and reader.unit(reader.of_one_unit(s)[-1]) == reader.unit(row[-1])))
        twos = [[_size(reader, one) for one in own] for own in rows if len(own) == 2]
        if len(twos) != 2 or reader.unit(row[-1]) not in ("MPa", "ksi") or _TENSION_OR_NOT.search(reader.text[start:stop]) or re.search(rf"\b(?:{'|'.join(_LETTERS[key] for key in ('F1t', 'F1c', 'F2t', 'F2c'))})\b", reader.text[start:stop]):
            return None
        (small, large), at = sorted(twos, key=max), row.index(span)
        if not (small[0] < small[1] < min(large) / 2):
            return None
        return ("F1t", "F1c")[at] if _size(reader, row[0]) == large[0] else ("F2t", "F2c")[at]
    around = reader.text[max([start, *(s[1] for s in reader.spans if s[1] <= row[0][0])]):min([stop, *(s[0] for s in reader.spans if s[0] >= row[-1][1])])]
    around = re.sub(rf"(?:[,;]|\band\b)\s*(?:the\s+)?(?:{_LETTERS['nu12']}|Poisson\S*(?:\s+ratio)?)[\s=:]*(?:of|is)?\s*$", "", around, flags=re.I)  # what stands before the next number is that one's
    if len(row) not in (3, 5) or any(re.search(rf"\b{words}\b", around, re.I) for group in _GROUPS[:2] for words, _ in group.values()) or re.search(rf"\b(?:{_ANY_LETTERS}|S)\b", around):
        return None
    sizes = [_size(reader, one) for one in row]
    if len(row) == 5 and sizes[2] < sizes[3] < min(sizes[:2]) / 2 and sizes[4] < min(sizes[:2]) / 2:
        return ("F1t", "F1c", "F2t", "F2c", "F6")[row.index(span)]
    return ("E1", "E2", "G12")[row.index(span)] if len(row) == 3 and reader.unit(row[-1]) in ("GPa", "Msi") and sizes[0] > 2 * sizes[1] and sizes[1] > sizes[2] else None


def _way_said(read: _Read, span: tuple[int, int], reader: _Reader, ways: _Ways) -> _Of:
    """The ways a number is said of, by one group (`_way_read`), or of a list that names none, by custom."""
    if ways.letters and (own := _by_custom(reader, span)):
        return _Of({own}, {own}, True)
    out = _way_read(read, span, reader, ways)
    return _Of(set(), out.may) if out.names and not reader.attached(*reader.gaps(span)[1])[0] and reader.of_the_one_before(span, out.names) else out


def _way_read(read: _Read, span: tuple[int, int], reader: _Reader, ways: _Ways) -> _Of:
    """The ways a number is said of, by one group: those right after it, those named since the number before it, or, for a number of a list, those before the list."""
    if (own := reader.in_order(span)) is not None:
        return _Of(own, set(own), bool(own))
    gaps, after = reader.gaps(span)
    ahead, _, _ = reader.attached(*after)
    near = ways.all(*gaps[0])
    if near and len(gaps) > 1:
        taken, end, _ = reader.attached(*gaps[0])
        shut = bool(taken) and read.sentence[end - 1] in ")]"
        before = max(s for s in reader.spans if s[1] <= span[0])
        alike = reader.unit(before) == reader.unit(span) and _BETWEEN.search(read.sentence[end:gaps[0][1]]) is not None  # "1210 MPa in compression, across them 54 MPa"
        if taken and (shut or alike or _CONNECTS.fullmatch(read.sentence[end:gaps[0][1]])):
            near = ways.all(end, gaps[0][1]) if shut or alike else []
            if not ahead and not near:  # "500 MPa in tension and 400 MPa": of the second nothing is said
                return _Of()
    if ahead:
        named = set(ahead) | {way for _, _, found, sure in near for way in found if sure}
        return _Of(named, named | {way for _, _, found, _ in near for way in found}, True)
    if not near and (above := reader.heading(next((n for n, (a, b) in enumerate(reader.parts) if a <= span[0] < b), 0))) and not any(ways.all(*gap) for gap in gaps):
        return _Of({way for _, _, found, sure in above if sure for way in found}, {way for _, _, found, _ in above for way in found})
    if of_all := reader.run(span)[0]:
        if reader.names(span):  # "58 MPa and 190 MPa across the fibres (tension, compression)": what follows the list is of the whole list
            return _Of(of_all, of_all, True)
        return _Of(set(), of_all | {way for _, _, found, _ in near for way in found})
    for n, gap in enumerate(gaps):
        found = ways.all(*gap)
        if found:
            if n and (gap[0] != reader.part(span[0])[0] and reader.attached(*gap)[0] or ways.letters and (len(found) <= n or not all(_JOINED.fullmatch(read.sentence[slice(*one)]) for one in gaps[:n]))):  # letters that have their number already say nothing of the next, but in a list whose letters all come first
                return _Of()
            return _Of({way for _, _, one, sure in found if sure for way in one}, {way for _, _, one, _ in found for way in one}, not n)
        if re.search(rf"\b{_KIND_WORDS}\b|\b(?:F[126][tc]?|E[12]?|G(?:12)?)\b", read.sentence[slice(*gap)], re.I):
            break  # a value of another name begins here
    return _Of()


# ------------------------------------------------------------------------------------------- the check
def _worked(table: dict[str, Any]) -> dict[str, Any]:
    """The values each side is worked with: a patch that states none of its own is what was removed."""
    laminate = {key: value for key, value in (table.get("laminate") or {}).items() if key != "name"}
    own = patch_row(table)
    patch = {key: value for key, value in own.items() if key != "name"}
    return {"laminate": laminate, "patch": patch if set(own) - UNSTATED else laminate | patch, "adhesive": {key: value for key, value in (table.get("adhesive") or {}).items() if key != "name"}}


def _places(read: _Read, entry: dict[str, Any]) -> list[tuple[int, int]]:
    """Where a message writes what a value was stated from: the value itself, a number of a list whose unit ends it, or the numbers it was worked from."""
    if isinstance(entry.get("value"), str):
        return [(m.start(), m.end()) for m in re.finditer(re.escape(entry["value"]), read.sentence)] if entry["path"].endswith(".layup") else []
    if not entry["is"]:
        return []
    wanted = [(w.quantity, w.value, w.bare) for w in entry["from"]] or [(*entry["is"], abs(float(entry["value"])))]

    def fits(p: Written) -> bool:
        return any(p.quantity == q and _near(p.value, abs(v)) or p.quantity in ("", "share") and (_near(p.bare, n) or p.quantity == "share" and _near(p.bare / 100, n)) for q, v, n in wanted) \
            or any(_near(float(part), n) for _, _, n in wanted for part in re.findall(r"[\d.]*\d", read.sentence[p.start:p.stop]) if "/" in read.sentence[p.start:p.stop] and p.quantity in ("stress", ""))
    exact = [p for p in read.places if any(p.quantity == q and _near(p.value, abs(v)) for q, v, _ in wanted)]
    return [(p.start, p.stop) for p in (exact if len(exact) >= len(wanted) else [p for p in read.places if fits(p)])]


_SIDE_WORDS = {"laminate": "the laminate", "patch": "the patch", "both": "the laminate and the patch", "adhesive": "the adhesive"}
_KEYS = {**KEY_WORDS, "tension_strength": "strength in tension", "compression_strength": "strength in compression", "shear_strength": "shear strength", "shear_modulus": "shear modulus", "ply_thickness": "ply thickness",
         "thermal_expansion": "thermal expansion", "length_per_ply": "length for each ply"}


def _of_key(key: str) -> str:
    return _KEYS.get(key, key.replace("_", " "))


def _value(entry: dict[str, Any]) -> str:
    return str(entry["value"]) if isinstance(entry["value"], str) else f"{entry['value']:g}{f' {entry["unit"]}' if entry.get('unit') else ''}"


_WHICH, _LISTED = "the sentence does not settle which is which", "Is this right: "


def shown_anyway(found: tuple[str, str]) -> bool:
    """Whether what `misplaced` found is asked by the values shown for the engineer's yes too (amendment 8): nothing is said against the plan, and the question only lists its values with their sides."""
    return found[0].startswith(_WHICH) and found[1].startswith(_LISTED)


def misplaced(sentence: str, stated: list[dict[str, Any]], compared: list[dict[str, Any]], table: dict[str, Any], whole: bool) -> tuple[str, str] | None:
    """Why a plan is not to be worked yet, and the question that settles it, for the engineer: a value is not where the sentence puts it (`_against_the_words`), or two values could stand in
    each other's place and the sentence does not settle which is which. No reading is a question, and never silence. `stated`: the description's values; `compared`: a comparison's;
    `table`: the scarf before the plan."""
    sentence = _unbroken(sentence, [(p.start, p.stop) for p in _read_with_lists(sentence, stated, {}).places])
    told = {id(entry): _confirmed(sentence, entry) for entry in stated}
    if any(said is False for said in told.values()):
        otherwise = ", ".join(_value(entry) for entry in stated if told[id(entry)] is False)
        return f"the engineer has said what {otherwise} is, and the plan has it as another value", f"{_LISTED}{_told([entry for entry in stated if told[id(entry)] is not None])}? If not, please say which is which."
    pairs = _exchangeable(stated, table, whole)
    if found := _against_the_words(sentence, [entry for entry in stated if not told[id(entry)]], compared, table, whole):
        own = re.search(r", or ([^,?]+)\?$", found[1])
        rest = _unsettled(f"{sentence} {own[1][0].upper()}{own[1][1:]}.", stated, compared, table, whole, pairs, told) if own and len(pairs) > 1 else []
        return (found[0], _all_of(sentence, stated, pairs, rest + [pair for pair in pairs if any(_value(entry) in found[1] for entry in pair)])) if rest else found  # one answer is to settle the statement, so all is asked of at once
    if turned := [pair for pair in pairs if _by_size(*pair, True) and not (told[id(pair[0])] and told[id(pair[1])])]:  # "in compression 222 MPa along the fibres and 1310 MPa across them", as may be misread
        return f"no ply has {_value(turned[0][0])} and {_value(turned[0][1])} that way round", _all_of(sentence, stated, pairs, turned)
    last = max((m.end() for m in re.finditer(r"\d", sentence)), default=0)
    answers = [m for m in _PARTS.finditer(sentence) if m.start() >= last and _alone(m[0]) and m[0].strip(" .?!")]
    without = sentence
    for m in answers:
        without = without[:m.start()] + " " * len(m[0]) + without[m.end():]
    if answers and _against_the_words(without, stated, compared, table, whole):  # the first answer was to the question that comes before this one
        answers, without = answers[1:], sentence
    unsettled = _unsettled(without, stated, compared, table, whole, pairs, told)  # an answer is of one value, and leaves the words of the others as they are
    if unsettled and (before := _before_one_number(without, stated, pairs, unsettled)):  # "both lose 15 %": which is which is as plain as it is of the values they were
        were, of_these = before
        if not _against_the_words(without, were, compared, table, whole):
            still = _unsettled(without, were, compared, table, whole, [pair for _, pair in of_these], {id(entry): None for entry in were})
            settled = [id(pair) for pair, was in of_these if not any(was[0] is one and was[1] is two for one, two in still)]
            unsettled = [pair for pair in unsettled if id(pair) not in settled]
    if not unsettled:
        unsaid = [entry for entry in stated if entry["path"].endswith(".compression_strength") and entry["path"] not in {f"{side}.compression_strength" for side, own in table.items() if isinstance(own, dict) and own.get("compression_strength")}]
        if unsaid and not re.search(_COMPRESSED, sentence, re.I):  # "strength 410 MPa" is in tension to most, and nothing says otherwise
            return f"the sentence does not say that {_value(unsaid[0])} is in compression", f"Is {_value(unsaid[0])} the strength in tension, or the strength in compression?"
        return None
    entries = _in_order(_read_with_lists(sentence, stated, {}), unsettled)
    if len(entries) == 2:
        (side, _, key), (to, _, other) = (entry["path"].partition(".") for entry in entries)
        first, second = (f"{_of_key(other)} of {_place(to, side)}", f"of {_place(side, to)}") if side != to else (_of_key(other), f"the {_of_key(key)}")
        if any((side in (said := set().union(*(sides for _, _, sides, _ in _Sides(text, {}, False).named(0, len(text))))) and to not in said if side != to else _picks(text, key) and not _picks(text, other)) for text in (m[0] for m in answers)):
            return None
        question = f"Is {_value(entries[0])} the {first}, or {second}?"
    else:
        question = _all_of(sentence, stated, pairs, unsettled)
    return f"{_WHICH} of {', '.join(map(_value, entries))}, and exchanged they make another scarf", question


def _before_one_number(sentence: str, stated: list[dict[str, Any]], pairs: list[tuple[dict[str, Any], dict[str, Any]]], unsettled: list[tuple[dict[str, Any], dict[str, Any]]]
                       ) -> tuple[list[dict[str, Any]], list[tuple[tuple[dict[str, Any], dict[str, Any]], tuple[dict[str, Any], dict[str, Any]]]]] | None:
    """The values as they were before one number of the message was put on both of a pair, "= 560 MPa × (1 − 15%)" and "= 395 MPa × (1 − 15%)", and those pairs of the unsettled beside what they were. Only where
    the message says that number of both: a number said of one side and put on two is left as the plan has it."""
    read = _read_with_lists(sentence, stated, {})

    def base(entry: dict[str, Any]) -> tuple[dict[str, Any], str] | None:
        told = re.fullmatch(r"\s*([\d.]+)\s*([A-Za-z][\w/^²³·]*)\s*([×*/].+?)\s*=[^=]*", str(entry.get("worked") or ""))
        return ({**{key: value for key, value in entry.items() if key != "worked"}, "value": float(told[1]), "unit": told[2]}, re.sub(r"\s", "", told[3])) if told else None

    def of_both(tail: str, one: str, two: str) -> bool:
        puts = [n.bare / 100 if n.quantity == "share" else n.bare for n in _scarf_numbers(tail.replace("×", "*").replace("−", "-")) if n.bare != 1 or n.quantity == "share"]
        said = [(p.bare / 100 if p.quantity == "share" else p.bare, *read.subject(p)) for p in read.places if p.quantity in ("", "share")]
        sides = {one.partition(".")[0], two.partition(".")[0]}
        return bool(puts) and all(any((_near(n, put) or _near(1 - n, put)) and _kind(one) in kinds and (sides <= of if of else _ALL.search(words)) and not _ONE_WAY.search(words) for n, of, kinds, words in said) for put in puts)

    were = {id(entry): base(entry) for entry in stated}
    held = [pair for pair in unsettled if (one := were[id(pair[0])]) and (two := were[id(pair[1])]) and one[1] == two[1] and _kind(pair[0]["path"]) == _kind(pair[1]["path"]) and of_both(one[1], pair[0]["path"], pair[1]["path"])]
    if not held:
        return None
    lowered = {id(entry) for pair in held for entry in pair}
    now = {id(entry): were[id(entry)][0] if id(entry) in lowered else entry for entry in stated}
    return [now[id(entry)] for entry in stated], [(pair, (now[id(pair[0])], now[id(pair[1])])) for pair in held]


def _unbroken(text: str, spans: list[tuple[int, int]]) -> str:
    """A message with the line ends of each paragraph that is one text broken for width as spaces: every line as full as the next one's first word lets it be, none that starts as a new item does, and one at least
    broken in the middle of a phrase."""
    out: set[int] = set()
    for m in re.finditer(r"(?:[^\n]*\S[^\n]*(?:\n|$))+", text):
        lines = m[0].rstrip("\n").split("\n")
        if len(lines) < 2 or (width := max(map(len, lines[:-1]))) < 20:
            continue
        at, ends, phrase = m.start(), [], False
        for one, after in zip(lines, lines[1:]):
            at += len(one) + 1
            ends.append(at)
            first = after.split()[0]
            ended = re.search(r"[.?!:;]\s*$", one) is not None
            if len(one) + 1 + len(first) <= width or _BULLET.match(after) and not (after[0].isdigit() and _UNENDED_LINE.search(one)) or after[0] == " " or first[0].isupper() and not ended and not _IN_A_PHRASE.match(first):
                break
            tail = one[max([0, *(s[1] - at + len(one) + 1 for s in spans if at - len(one) - 1 <= s[0] and s[1] < at)]):]
            phrase = phrase or not ended and (any(s[0] < at < s[1] for s in spans) or re.search(r"\w", tail) is not None or _GOES_ON.match(after) is not None)
        else:
            out |= set(ends) if phrase else set()
    return "".join(" " if n + 1 in out else c for n, c in enumerate(text))


def _all_of(sentence: str, stated: list[dict[str, Any]], pairs: list[tuple[dict[str, Any], dict[str, Any]]], those: list[tuple[dict[str, Any], dict[str, Any]]]) -> str:
    """The question that lists every value of the kinds that some pairs leave open, so that one "yes" settles them all: strengths with strengths, moduli with moduli, and a side's with the other's."""
    kinds = {_kind(entry["path"]) for pair in those for entry in pair}
    listed = _in_order(_read_with_lists(sentence, stated, {}), [pair for pair in pairs if {_kind(entry["path"]) for entry in pair} & kinds])
    return f"{_LISTED}{_told(listed)}? If not, please say which is which."


def _unsettled(sentence: str, stated: list[dict[str, Any]], compared: list[dict[str, Any]], table: dict[str, Any], whole: bool, pairs: list[tuple[dict[str, Any], dict[str, Any]]],
               told: dict[int, bool | None]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """The pairs whose exchange the words do not refuse, but for those the sizes or the engineer's own answer settle, and two plates told apart by any names."""
    read = _read_with_lists(sentence, stated, {})
    out = [(one, two) for one, two in pairs if not (told[id(one)] and told[id(two)]) and not _by_size(one, two) and not _against_the_words(sentence, _exchanged(stated, one, two), compared, table, whole)]
    if out and all(_PLATES == {one["path"].partition(".")[0], two["path"].partition(".")[0]} for one, two in out) and _two_plates(read):
        return []
    return out


def _in_order(read: _Read, pairs: list[tuple[dict[str, Any], dict[str, Any]]]) -> list[dict[str, Any]]:
    """The values of some pairs, each once, as the message gives them."""
    at = {(own["path"], own["value"]): min((place[0] for place in _places(read, own)), default=len(read.sentence)) for own in read.values if own["is"]}
    return sorted({id(entry): entry for pair in pairs for entry in pair}.values(), key=lambda entry: at.get((entry["path"], entry["value"]), 0))


_COMPRESSED = r"compress|crush|push|squeez|shorten|buckl|\b(?:F_?c[uy]?|S_?c|X_?c|UCS)\b"
_EXCHANGED = ({"F1t", "F1c", "F2t", "F2c", "F6"}, {"tension_strength", "compression_strength"}, {"E1", "E2", "G12"})


def _by_size(one: dict[str, Any], two: dict[str, Any], turned: bool = False) -> bool:
    """Whether two values of a ply are where no ply has them the other way round: far more along the fibres than across them or in shear, and twice the strength across them in compression as
    in tension. Planned the other way round (`turned`) they are asked of, whatever the words."""
    value = {entry["path"].partition(".")[2]: (_measured(str(entry["unit"]), float(entry["value"])) if entry.get("unit") else ("", float(entry["value"])))[1] for entry in (one, two)}
    return any(low in value and high in value and value[low if turned else high] >= times * value[high if turned else low] for high, low, times in
               (*((high, low, 4) for high in ("F1t", "F1c") for low in ("F2t", "F2c", "F6")), ("F2c", "F2t", 2), ("E1", "E2", 4), ("E1", "G12", 4)))


def _two_plates(read: _Read) -> bool:
    """Whether a message tells two sides apart by "the first plate" and "the second", "plate A" and "plate B", "the original skin" and "the skin going in", and every value the plan puts on one
    side is of one of them and every value on the other of the other. Which of the two is called the laminate changes nothing then, and one value exchanged does not fit."""
    def named(start: int, stop: int) -> list[tuple[int, int, frozenset[str], bool]]:
        return sorted((start + m.start(), start + m.end(), frozenset({which}), True) for which, words in (("one", _ONE_PLATE), ("other", _OTHER_PLATE)) for m in words.finditer(read.sentence[start:stop]))
    reader = _Reader(read, named)
    of: dict[str, set[str]] = {"laminate": set(), "patch": set()}
    for own in read.values:
        side = own["path"].partition(".")[0]
        if side in of and own["is"]:
            said = [reader.said_of(place) for place in _places(read, own)]
            names = set().union(*(one.names for one in said))
            twin = any(one["path"].partition(".")[::2] == ("patch" if side == "laminate" else "laminate", own["path"].partition(".")[2]) and one["is"] == own["is"] for one in read.values)
            of[side] |= names or {"?"} if not twin else set()
    return all(len(one) == 1 and "?" not in one for one in of.values()) and of["laminate"] != of["patch"]


def _read_with_lists(sentence: str, values: Iterable[dict[str, Any]], held: dict[str, Any]) -> _Read:
    """The message as the shared reading has it, with each number of a list between slashes its own, "1980 MPa/1240 MPa", "2310/1420 MPa", and every other number with a unit it leaves out."""
    read = _Read(sentence, values, held)
    found: list[Written] = []
    for m in _SLASHED.finditer(read.sentence):
        parts = list(_WITH_A_UNIT.finditer(read.sentence, m.start(), m.end()))
        unit = next((part[2] for part in reversed(parts) if part[2]), None)
        if unit and not (unit == "in" and "." not in m[0]):  # "1/8 in" is one number
            found += [Written(part.start(), part.end(), *_measured(part[2] or unit, float(part[1])), float(part[1])) for part in parts]
    places = [p for p in read.places if not any(p.start < one.stop and one.start < p.stop for one in found) and not (re.fullmatch(r"[a-z]+|[12]", read.sentence[p.start:p.stop], re.I) and ends_at(_PLATE_BEFORE, read.sentence, p.start))]
    taken = Taken(read.sentence, ((p.start, p.stop) for p in (*places, *found)))
    found += [Written(m.start(), m.end(), *_measured(m[2], float(m[1])), float(m[1])) for m in _WITH_A_UNIT.finditer(read.sentence) if m[2] and taken.free(m.start(), m.end())]
    read.places = sorted([*places, *found], key=lambda p: p.start)
    return read


def _exchangeable(stated: list[dict[str, Any]], table: dict[str, Any], whole: bool) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """The pairs of a description's values that could stand in each other's place and make another scarf there: one value of the two sides, or two strengths or two moduli of one."""
    def alike(one: str, two: str) -> bool:
        (a, _, key), (b, _, other) = one.partition("."), two.partition(".")
        return key == other and {a, b} == _PLATES and key not in ("name", "library", "dataset", "layup") or a == b and key != other and any({key, other} <= kin for kin in _EXCHANGED)

    def made(entries: list[dict[str, Any]]) -> Any:
        try:
            return _worked(describe_scarf(table or None, entries, whole))
        except ValueError:
            return None
    pairs = [(one, two) for n, one in enumerate(stated) for two in stated[n + 1:] if isinstance(one["value"], (int, float)) and isinstance(two["value"], (int, float)) and alike(one["path"], two["path"])]
    now = made(stated) if pairs else None
    return [(one, two) for one, two in pairs if (then := made(_exchanged(stated, one, two))) is not None and then != now]


def _exchanged(stated: list[dict[str, Any]], one: dict[str, Any], two: dict[str, Any]) -> list[dict[str, Any]]:
    return [{**entry, "path": two["path"] if entry is one else one["path"]} if entry is one or entry is two else entry for entry in stated]


def _called(entry: dict[str, Any]) -> str:
    """What a value is, as a question lists it: "laminate thickness", "strength along the fibres in tension"."""
    side, _, key = entry["path"].partition(".")
    return f"{'' if side == 'both' else f'{side} '}{_of_key(key)}"


def _told(entries: list[dict[str, Any]]) -> str:
    """Values with what each is beside it, "2.2 mm (laminate thickness)": the engineer's "yes" is sent as these words by the page, and `_confirmed` reads them."""
    said = [f"{_value(entry)} ({_called(entry)})" for entry in entries]
    return f"{', '.join(said[:-1])} and {said[-1]}"


def _confirmed(sentence: str, entry: dict[str, Any]) -> bool | None:
    """Whether the engineer has said this value is what the plan has it as, in the words of a question: None where that is not said of it."""
    said = re.findall(rf"(?<![\w.]){re.escape(_value(entry))} \(((?:laminate |patch )?(?:{'|'.join(sorted(map(re.escape, {*_KEYS.values(), 'thickness', 'modulus'}), key=len, reverse=True))}))\)", sentence, re.I)
    return any(one.lower() == _called(entry).lower() for one in said) if said else None


def _against_the_words(sentence: str, stated: list[dict[str, Any]], compared: list[dict[str, Any]], table: dict[str, Any], whole: bool) -> tuple[str, str] | None:
    """Why a plan's values are not where the sentence says, and the question that settles it; None where every value is where its words put it, or where they name no one place."""
    entries = [entry for entry in (*stated, *compared) if str(entry["path"]).partition(".")[0] in _OF and scarf_path(entry["path"]) and entry["path"].partition(".")[2] not in ("name", "library", "dataset")]
    if not entries:
        return None
    read = _read_with_lists(sentence, [*stated, *compared], {})
    read.sentence = re.sub(r"\bper\s?cent\b", lambda m: "%" + " " * (len(m[0]) - 1), sentence, flags=re.I)  # with its names as written: they say of which side a number is
    names: dict[str, set[str]] = {side: {str((table.get(side) or {}).get("name") or "")} - {""} if not whole else set() for side in ("laminate", "patch", "adhesive")}
    for entry in stated:
        side, _, key = entry["path"].partition(".")
        if key == "name" and side in _OF:
            for one in _OF[side]:
                names[one] = {str(entry["value"])}
    held = _worked({} if whole else table)
    sides = _Sides(read.sentence, names, held["laminate"] == held["patch"])
    layups = [place for entry in entries if entry["path"].endswith(".layup") for place in _places(read, {**entry, "is": None})]
    reader = _Reader(read, sides.named, layups)
    ways = [(_Ways(read.sentence, group), group) for group in _GROUPS]
    by_way = [(one, group, _Reader(read, one.all, layups, sides.named)) for one, group in ways]
    answer = [part for part in reader.parts if part[0] and not any(part[0] <= s[0] < part[1] for s in reader.spans) and _alone(read.sentence[slice(*part)])]
    answered = set().union(*(found for part in answer for _, _, found, _ in sides.named(*part)))
    said = {id(own): own for own in read.values}
    at = {(own["path"], str(own["value"]), own.get("unit")): _places(read, own) for own in said.values()}
    moved: list[tuple[dict[str, Any], str]] = []
    for entry in entries:
        side, _, key = entry["path"].partition(".")
        places = at.get((entry["path"], str(entry["value"]), entry.get("unit")), [])
        if not places:
            continue
        of = [reader.said_of(place) for place in places]
        # which way: each group of words by itself, the value's own letters first
        for one, group, by in reversed(by_way) if not any(_picks(read.sentence[slice(*part)], key) for part in answer) else ():
            own_ways = {way for way, (_, keys) in group.items() if key in keys}
            found = [_way_said(read, place, by, one) for place in places]
            named, may = set().union(*(f.names for f in found)), set().union(*(f.may for f in found))
            may |= {way for part in answer for _, _, ws, _ in one.all(*part) for way in ws}
            if own_ways & may:
                if one.letters:
                    break
                continue
            sheared = group is _GROUPS[1] and key in ("G12", "F6", "shear_modulus", "shear_strength") and "shear" not in set().union(*(_way_said(read, place, by_way[0][2], by_way[0][0]).may for place in places))
            if (own_ways or sheared) and named:  # a transverse modulus is no shear modulus, and "the shear strength across the fibres" is a shear strength
                other = _other_key(key, named, group)
                if one.letters and (_kind(f"both.{key}") == "nu") != (named == {"nu12"}):
                    break  # a ratio beside a stress is another value, not this one by another name
                if not other and len(named) > 1:
                    continue  # a question offers one thing against one other
                words = _of_key(other) if other else f"value {'in' if group is _GROUPS[0] else ''} {' or '.join(sorted(named))}".replace("  ", " ")
                return (f"the sentence gives {_value(entry)} as the {words}, and {entry['path']} is the {_of_key(key)}: state it where the sentence says{f', {side}.{other}' if other and scarf_path(f'{side}.{other}') else ''}, or leave it out",
                        f"Is {_value(entry)} the {words}, or the {_of_key(key)}?")
        named, may = set().union(*(o.names for o in of)), set().union(*(o.may for o in of)) | answered
        want = _OF[side]
        if not named or want <= may:
            continue
        if side == "patch" and named == {"laminate"} and any(_two_laminates(reader, places, at.get((own["path"], str(own["value"]), own.get("unit")), [])) for own in entries if own["path"] == f"laminate.{key}"):
            continue
        if side == "both" and may & _PLATES and _same_for_both(read, places[0], entry["path"], reader.part(places[0][0])):
            continue
        around = [read.sentence[slice(*reader.part(place[0]))] for place in places]
        if side == "adhesive" and any(_HANDS.search(text) for text in around) and not all(o.plainly for o in of):
            continue
        if side == "both" and any(_and_the_other(read, reader, sides, place, set(want) - may) for place in places):
            continue
        to = "both" if _PLATES <= named else next(iter(named & (_PLATES if side != "adhesive" or named & _PLATES else named)), None) or next(iter(named))
        if not scarf_path(f"{to}.{key}") and not all(o.plainly for o in of):
            continue  # that thing has no such value, and the words only stand near it
        moved.append((entry, to))
    if not moved:
        return None
    other = _elsewhere(stated, compared, moved, table, whole)
    if not other:
        return None
    entry, to = other[0]
    side, _, key = entry["path"].partition(".")
    values = list(dict.fromkeys(_value(e) for e, t in other if (e["path"].partition(".")[0], t) == (side, to)))
    known = scarf_path(f"{to}.{key}") is not None
    if len(values) > 1 or not known:
        question = f"{'Are' if len(values) > 1 else 'Is'} {', '.join(values[:-1])}{' and ' if len(values) > 1 else ''}{values[-1]} for {_place(to, side)}, or for {_place(side, to)}?"
    else:
        question = f"Is {values[0]} the {_of_key(key)} of {_place(to, side)}, or of {_place(side, to)}?"
    return (f"the sentence gives {', '.join(values)} to {_SIDE_WORDS[to]}, and {entry['path']} puts it on {_SIDE_WORDS[side]}: state it where the sentence says{f', {to}.{key}' if known else ''}", question)


def _place(side: str, other: str) -> str:
    return "both the laminate and the patch" if side == "both" else f"{_SIDE_WORDS[side]}{' alone' if other == 'both' else ''}"


def _other_key(key: str, named: set[str], group: dict[str, tuple[str, frozenset[str]]]) -> str | None:
    """The value of the same kind that the words name, all else as the plan has it: the strength in compression for the one in tension."""
    kin = [{"tension_strength", "compression_strength", "shear_strength"}, {"F1t", "F1c", "F2t", "F2c", "F6"}, {"E1", "E2", "G12"}, {"modulus", "shear_modulus"}, {"alpha1", "alpha2"}]
    among = next((keys for keys in kin if key in keys), set()) & set().union(*(group[way][1] for way in named))
    rest = [g for g in _GROUPS[:2] if g is not group]
    near = [one for one in sorted(among) if all({w for w, (_, keys) in g.items() if one in keys} == {w for w, (_, keys) in g.items() if key in keys} for g in rest)]
    found = near or sorted(among)
    return found[0] if len(found) == 1 else None


def _two_laminates(reader: _Reader, places: list[tuple[int, int]], others: list[tuple[int, int]]) -> bool:
    """Whether a message gives one kind of value twice, each to a thing that could be the laminate: "the skin is 2.6 mm; the replacement laminate is 2.9 mm". It speaks of two sides
    then, and the word alone does not say which is which."""
    return not set(places) & set(others) and all((of := reader.said_of(place)).may <= {"laminate"} and of.names for place in others)


def _and_the_other(read: _Read, reader: _Reader, sides: _Sides, place: tuple[int, int], other: set[str]) -> bool:
    """Whether the words after a number say it of the other side too: "4 mm thick and so is the laminate", "4 mm, like the skin"."""
    _, stop = reader.part(place[0])
    n = next((n for n, (a, b) in enumerate(reader.parts) if a <= place[0] < b), 0)
    tails = [(place[1], min([stop, *(s[0] for s in reader.spans if s[0] >= place[1])]))]
    if n + 1 < len(reader.parts) and not any(reader.parts[n + 1][0] <= s[0] < reader.parts[n + 1][1] for s in reader.spans):
        tails.append(reader.parts[n + 1])
    first = next((one for one in sides.named(*tails[0]) if one[2] <= other), None)
    if first and _ON_THE_SAME[0].fullmatch(read.sentence[tails[0][0]:first[0]]) and _ON_THE_SAME[1].match(read.sentence, first[1], tails[0][1]):
        return True
    if any(one[2] == _PLATES and one[3] and re.search(r"\b(?:for|on|in|of|to)\s+$", read.sentence[tails[0][0]:one[0]], re.I) for one in sides.named(*tails[0])):  # "use it for both sides"
        return True
    return any(_SO_IS.search(read.sentence[a:b]) and other <= set().union(*(found for _, _, found, _ in sides.named(a, b))) for a, b in tails)


def _elsewhere(stated: list[dict[str, Any]], compared: list[dict[str, Any]], moved: list[tuple[dict[str, Any], str]], table: dict[str, Any], whole: bool) -> list[tuple[dict[str, Any], str]]:
    """Of the values whose words name another side, those that make another scarf there."""
    def put(entries: list[dict[str, Any]], those: list[tuple[dict[str, Any], str]]) -> list[dict[str, Any]]:
        to = {id(entry): side for entry, side in those}
        return [{**entry, "path": f"{to[id(entry)]}.{entry['path'].partition('.')[2]}"} if id(entry) in to else entry for entry in entries]

    def differs(those: list[tuple[dict[str, Any], str]]) -> bool:
        if any(scarf_path(f"{side}.{entry['path'].partition('.')[2]}") is None for entry, side in those):
            return True
        try:
            now = describe_scarf(table or None, stated, whole) if stated else table
            then = describe_scarf(table or None, put(stated, those), whole) if stated else table
            if _worked(now) != _worked(then):
                return True
            return any(_worked(describe_scarf(now, [entry])) != _worked(describe_scarf(now, put([entry], those))) for entry in compared)
        except ValueError:
            return True

    if not differs(moved):
        return []
    return [one for one in moved if differs([one])] or moved


__all__ = ["misplaced"]
