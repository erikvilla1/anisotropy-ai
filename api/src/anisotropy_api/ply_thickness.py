"""A ply thickness the sentence states is the one the run takes, or the plan does not stand (ADR-0171 amendment 36).

A plan that leaves a stated ply thickness out is laid up on the library's own ply, and its answer reads as the engineer's. The card shows
the library's thickness, but an engineer who approves without reading it is given a wrong number. So code reads every ply thickness the
sentence writes, says which layup it belongs to, and holds the plan to it. A sentence that states none is never stopped here.

The thickness belongs to the layup step whose quote holds it, else to the layup written in the same clause, else to every layup step that
has none of its own. A thickness in a unit no step takes (mil, µm) is held to as well: the reason says how to write it."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from .message_text import ends_at
from .proposals import _plain, _written, number_of

_INCH = Decimal("25.4")
# mm in one of each unit a ply's thickness is written in
_UNITS = {"mm": Decimal(1), "in": _INCH, "cm": Decimal(10), "m": Decimal(1000), "mil": _INCH / 1000, "µm": Decimal("0.001"), "": Decimal(1)}
_SPELT = {"millimeter": "mm", "millimeters": "mm", "millimetre": "mm", "millimetres": "mm", "inch": "in", "inches": "in", '"': "in", "in.": "in",
          "centimeter": "cm", "centimeters": "cm", "centimetre": "cm", "centimetres": "cm", "mils": "mil", "thou": "mil", "um": "µm", "μm": "µm",
          "micron": "µm", "microns": "µm", "micrometer": "µm", "micrometers": "µm", "micrometre": "µm", "micrometres": "µm"}
TAKEN = ("mm", "in")  # the units a layup step takes a ply's thickness in (`part_planner.THICKNESS_UNITS`)

_N = r"(?P<n>(?>\d+(?:\.\d*)?|\.\d+)(?:e-?\d+)?)"
_U = (r"\s*-?\s*(?P<u>millimet(?:er|re)s?|centimet(?:er|re)s?|micromet(?:er|re)s?|microns?|inch(?:es)?|mils?|thou|mm|cm|[uµμ]m|in\.(?=\s|,|$)|in|m|\")"
      r"(?![a-z0-9²³^]|\s*/\s*(?!ply|lamina))")
_PLY = r"(?:pl(?:y|ies)|lamina(?:e|s)?|layers?)"
_THICK = r"(?:thickness(?:es)?|thk\.?|t)"
_JOIN = r"(?:(?:is|are|was|were|being|=|:|of|at|each|all|one|with|having|has|have|a|an|the|nominal|measured|cured|stated|own|thickness|about|to\s+be|average)\s*[,(]?\s*)"
# the words between the plies and their thickness, when none of them starts another subject
_RUN = r"(?:(?!\bstep|\badhesive|\bbond|\bglue|\bpaste|\bhole|\bbolt|\btab|\bload|\bsupport|\broller)(?:[^.;]|\.(?=\d))){0,160}?"
_AMONG = rf"(?:\]\s*_?\d*[a-z]?\d*|\b{_PLY}\b){_RUN}(?<![\d.])"
_PATTERNS = (
    # "0.25 mm plies", "0.005-in-thick plies", "a 0.2 mm ply", "0.15 mm IM7/8552 plies"
    re.compile(r"(?<!\d)" + _N + _U + rf"[\s-]*(?:thick\s*)?(?:(?!and\b|or\b)[a-z0-9]*[0-9/][a-z0-9/-]*\s+|carbon\s+|glass\s+|tape\s+|prepreg\s+)?{_PLY}\b"),
    # "plies of 0.15 mm", "ply thickness = 0.15 mm", "ply t=.131 mm", "each ply is 0.25 mm thick", "plies at 0.0075 in"
    re.compile(rf"\b{_PLY}\s*(?:{_THICK}\s*)?[,(]?\s*{_JOIN}{{0,5}}(?:{_THICK}\s*{_JOIN}{{0,3}})?" + _N + _U),
    # "a ply thickness changed from 0.18 mm to 0.15 mm"
    re.compile(rf"\b{_PLY}\s+{_THICK}\s+(?:[a-z]+\s+)?(?:from\s+[\d.]+\s*[a-z\"]*\s+)?to\s+(?:be\s+)?" + _N + _U),
    # "a thickness per ply of 0.13 mm", "a thickness of each ply of 0.13 mm"
    re.compile(rf"\bthickness\s+(?:per|of|for)\s+(?:a|an|each|every|one|the)?\s*{_PLY}\s*{_JOIN}{{0,3}}" + _N + _U),
    # "0.3 mm a ply", "0.2 mm per ply", "0.2 mm/ply", "0.0075 in thick for every ply"
    re.compile(r"(?<!\d)" + _N + _U + rf"\s*(?:thick\s*)?(?:/|(?:a|per|each|for\s+each|for\s+every|for\s+a|in\s+a|in\s+each)\s)\s*{_PLY}\b"),
    # "[0/90]s, 0.15 mm each"; "plies 0, 90, 90, 0 bottom first, each 0.25 mm"; "plies are E1 = 150 GPa, ..., 0.125 mm thick"
    re.compile(_AMONG + _N + _U + r"\s*(?:thick\s*)?each\b(?!\s+(?!thick|ply)[a-z])"),
    re.compile(_AMONG + r"\beach\s+(?:is\s+|of\s+|being\s+)?" + _N + _U),
    re.compile(rf"\bpl(?:y|ies)\s*(?:material\s*)?(?::|is|are|with|has|have)\s{_RUN}," + r"\s*(?:and\s+)?" + _N + _U + r"\s*thick\b"),
    # "eight plies [0/90/90/0]s of 0.15 mm"
    re.compile(r"\]\s*_?\d*[a-z]?\d*\s+(?:of|at|in)\s+" + _N + _U),
    # a thickness with no unit: "plies of 0.125", "ply thickness 0.125"
    re.compile(rf"\b{_PLY}\s*(?:{_THICK}\s*(?:=|:|is|of)?|of)\s*(?P<n>0?\.\d+)(?P<u>)(?=\s*(?:[,;)]|\.(?!\d)|$|each\b|and\b|on\b|clamp))"),
)
# "plies 0.125, 0.125, 0.25 and 0.25 mm thick": each ply's own thickness, the unit after the last
_LIST = re.compile(rf"\b{_PLY}\s*(?:{_THICK}\s*)?{_JOIN}{{0,3}}(?P<list>(?:\d*\.\d+|\d+)(?:\s*(?:,\s*and|,|and|/)\s*(?:\d*\.\d+|\d+))+)" + _U)
_GLUE = re.compile(r"\b(?:adhesive|glue\w*|bond\s?line|bonded\s+(?:by|with)|film|scrim|core|foam|honeycomb)\b[^.;,\[\]]{0,25}$")
# what makes a length after "plies" another length: "2 plies at 12 mm from the edge", "4 plies of 12 mm a step"
_ELSE = re.compile(r"^\s*(?:from|apart|deep|long|wide|across|past|inside|away|high|radius|diameter|dia|overlap|spacing|of\s+(?:overlap|length|scarf|taper)|"
                   r"(?:a|per|each|in\s+each|every)\s+step|steps?|drop|in\s+(?:diameter|radius|length|width))\b")
_NUMBERED = re.compile(r"\b(?:ply|layer|lamina)\s*$")  # "ply 4 in compression": the ply's number, not its thickness
_STEPS_OF = re.compile(r"\bsteps?\s+of\s+(?:\w+\s+)?$")  # "3 steps of 2 plies, 12 mm each": the steps' length
_ASIDE = re.compile(r"\b(?:from(?!\s+(?:a\s+|the\s+)?(?:pl|lamina|layer))|instead\s+of|rather\s+than|in\s+place\s+of|not|no\s+longer|replacing|was|were)\s+(?:the\s+|a\s+|an\s+)?"
                    rf"(?:{_PLY}\s+(?:{_THICK}\s+)?(?:of\s+)?)?$")
# a laminate's thickness as a whole: "0.1448 in thick", "2.4 mm thick in all", "a total thickness of 3 mm"
_WHOLE = (re.compile(_N + _U + r"[\s-]*(?:thick\b|(?:in\s+(?:total|all)|overall|total)\b)"),
          re.compile(r"\b(?:total|overall|laminate|panel|layup|skin)\s+thickness\s*(?:is|of|=|:)?\s*" + _N + _U))
_NOT_THE_LAMINATE = re.compile(r"\b(?:adhesive|glue\w*|bond\w*|paste|film|core|foam|honeycomb|tabs?|patch\w*|doubler\w*|washers?|bolts?|plates?\s+of|step\w*|"
                               r"elements?|gap|cover|bush\w*|insert\w*)\b")
_BREAK = re.compile(r"[,;:.](?=\s|$)|\n|\band\b|\bthen\b|\bbut\b|\bwhile\b")

_PLY_NEAR = Decimal("0.01")  # a ply the setup already has, said again in fewer decimals: 0.183 mm for 0.18288
_WHOLE_NEAR = Decimal("0.03")  # a laminate's whole thickness, which a sentence rounds more: 1.5 mm for 8 plies of 0.18288


@dataclass(frozen=True)
class Stated:
    """A ply thickness the sentence writes: where it stands, its size and its words."""

    start: int
    end: int
    number: Decimal
    unit: str

    @property
    def mm(self) -> Decimal:
        return self.number * _UNITS[self.unit]

    @property
    def words(self) -> str:
        return f"{_written(self.number)} {self.unit}".rstrip()

    @property
    def how(self) -> str:
        """How to write it, when it is written in a unit no step takes or in none."""
        return "" if self.unit in TAKEN else f". A ply thickness is taken in {' or '.join(TAKEN)}: write it with that unit"

    def is_(self, mm: Decimal) -> bool:
        return abs(mm - self.mm) <= Decimal("1e-6") * self.mm

    def rounds(self, mm: Decimal, within: Decimal) -> bool:
        """Whether a thickness is this one as the sentence rounds it: the same at the decimals it writes, and within that share of it, so
        that "0.2 mm" is never the library's 0.183 mm."""
        near = abs(mm / _UNITS[self.unit] - self.number) <= Decimal(1).scaleb(self.number.as_tuple().exponent) / 2
        return self.is_(mm) or near and abs(mm - self.mm) <= within * self.mm


@dataclass(frozen=True)
class Laid:
    """What a layup step sets: its number in the plan, its quote and the layup it copies, its plies' thicknesses and whose they are."""

    step: int
    quote: str
    written: str
    thicknesses_mm: tuple[Decimal, ...]
    words: str
    plies: int
    own: bool  # the step gives the thickness itself; False: it is the library's


def stated(sentence: str, after: int = 0) -> list[Stated]:
    """Every ply thickness the sentence states, in order. `after`: where the engineer's latest change begins; a thickness stated there
    takes the place of the ones before it."""
    plain = _plain(sentence)
    found: dict[int, Stated] = {}
    for pattern in _PATTERNS:
        for match in pattern.finditer(plain):
            start, end = match.start("n"), match.end("u")
            number = number_of(match.group("n"))
            unit = _SPELT.get(match.group("u"), match.group("u"))
            thick = plain[end:].lstrip(" -").startswith("thick")
            if start in found or number is None or number <= 0 or start and re.match(r"[\w./-]", plain[start - 1]) and plain[start - 1] not in "-":
                continue
            before = plain[max(0, match.start()):start]
            if _ELSE.match(plain[end:]) or _GLUE.search(plain[max(0, match.start() - 30):match.start()]) or _GLUE.search(before):
                continue
            if not thick and (_NUMBERED.search(before) and "." not in match.group("n") or
                              ends_at(_STEPS_OF, plain, match.start()) and not re.search(r"\b(?:of|at|thickness)\s*$", before)):
                continue
            if _ASIDE.search(plain[max(0, start - 40):start]) and not re.search(r"\bto\s+(?:be\s+)?$", before):
                continue
            found[start] = Stated(start, end, number, unit)
    for match in _LIST.finditer(plain):
        for number in re.finditer(r"\d*\.\d+|\d+", match.group("list")):
            at = match.start("list") + number.start()
            if "." in match.group("list") and (value := number_of(number.group())):
                found[at] = Stated(at, match.end("u"), value, _SPELT.get(match.group("u"), match.group("u")))
    out = [found[at] for at in sorted(found)]
    late = [s for s in out if s.start >= after] if after else []
    return late or out


def stated_whole(sentence: str, after: int = 0) -> list[Stated]:
    """Every thickness the sentence gives a laminate as a whole; never an adhesive's, a core's, a tab's or a patch's, nor a ply's."""
    plain = _plain(sentence)
    each = [(s.start, s.end) for s in stated(sentence)]
    found: dict[int, Stated] = {}
    for pattern in _WHOLE:
        for match in pattern.finditer(plain):
            start, end, number = match.start("n"), match.end("u"), number_of(match.group("n"))
            if number is None or number <= 0 or any(a <= start < b for a, b in each) or start and re.match(r"[\w./]", plain[start - 1]):
                continue
            clause = re.split(r"[;\n]|\.(?=\s)", plain[max(0, start - 160):start])[-1]  # "an adhesive of G = 1 GPa, 0.1 mm thick"
            behind = re.split(r"[;,\n]|\.(?=\s|$)|\band\b|\bwith\b|\bon\b", plain[match.end():match.end() + 30])[0]
            if _NOT_THE_LAMINATE.search(clause) or _NOT_THE_LAMINATE.search(behind) or _ASIDE.search(plain[max(0, start - 40):start]):
                continue
            found[start] = Stated(start, end, number, _SPELT.get(match.group("u"), match.group("u")))
    out = [found[at] for at in sorted(found)]
    return [s for s in out if s.start >= after] or out if after else out


def _owners(one: Stated, plain: str, laid: list[Laid], others: list[Stated]) -> list[Laid]:
    """The layup steps a stated thickness belongs to (see the module)."""
    def holds(step: Laid, value: Stated) -> bool:
        quote = _plain(step.quote)
        at = plain.find(quote) if quote else -1
        while at >= 0:
            if at <= value.start and value.end <= at + len(quote):
                return True
            at = plain.find(quote, at + 1)
        return False

    quoted = [step for step in laid if holds(step, one)]
    if quoted:
        return quoted
    placed = [(at, at + len(words), step) for step in laid if (words := _plain(step.written)) and (at := plain.find(words)) >= 0]
    before = max((p for p in placed if p[1] <= one.start), key=lambda p: p[1], default=None)
    behind = min((p for p in placed if p[0] >= one.end), key=lambda p: p[0], default=None)
    for near, gap in ((before, plain[before[1]:one.start] if before else ""), (behind, plain[one.end:behind[0]] if behind else "")):
        if near is not None and not _BREAK.search(gap):
            return [p[2] for p in placed if p[0] == near[0]]
    return [step for step in laid if not any(holds(step, other) for other in others)]


def left_out(sentence: str, laid: list[Laid], held_mm: Iterable[Decimal], after: int = 0) -> list[tuple[int | None, str]]:
    """Why a plan does not take the ply thicknesses the sentence states: each reason with the step it is of, or None for the plan's.
    `held_mm` is every ply thickness of the setup as the plan leaves it, and of a design it asks for."""
    found = stated(sentence, after)
    plain = _plain(sentence)
    held = list(held_mm)
    reasons: list[tuple[int | None, str]] = []
    owned: dict[int, list[Stated]] = {}
    for one in found:
        if not laid:
            if not any(one.rounds(mm, _PLY_NEAR) for mm in held):
                now = ", ".join(f"{_written(mm.quantize(Decimal('1e-6')).normalize())} mm" for mm in dict.fromkeys(held))
                reasons.append((None, f"the sentence gives plies {one.words} thick, and no step of the plan sets them"
                                      + (f": the plies would stay {now}" if now else "")
                                      + ". A ply thickness is set with a layup, written out with its material" + one.how))
            continue
        mine = _owners(one, plain, laid, [other for other in found if other is not one])
        for step in mine:
            owned.setdefault(step.step, []).append(one)
        if not any(one.is_(mm) for step in (mine or laid) for mm in step.thicknesses_mm) and not mine:
            reasons.append((None, f"the sentence gives plies {one.words} thick, and no layup step takes that thickness" + one.how))
    for step in laid:
        wanted = owned.get(step.step, [])
        missed = [one for one in wanted if not any(one.is_(mm) for mm in step.thicknesses_mm)]
        # a step whose words hold several thicknesses is laid up on one of them, but every one is used by a step it belongs to
        if len(missed) == len(wanted) or step.own and not all(any(one.is_(mm) for one in wanted) for mm in step.thicknesses_mm) and wanted:
            for one in missed:
                reasons.append((step.step, f"the sentence gives plies {one.words} thick, and this step lays them up at {step.words}" + one.how))
        elif missed:
            for one in missed:
                if not any(one.is_(mm) for other in laid if one in owned.get(other.step, []) for mm in other.thicknesses_mm):
                    reasons.append((step.step, f"the sentence gives plies {one.words} thick, and no layup step takes that thickness"))
    if not found:  # the laminate's thickness as a whole, left out by a layup laid up on the library's ply
        whole = stated_whole(sentence, after)
        for one in whole:
            for step in _owners(one, plain, laid, [other for other in whole if other is not one]):
                total = sum(step.thicknesses_mm, Decimal(0)) * (1 if len(step.thicknesses_mm) > 1 else step.plies)
                if not step.own and not one.rounds(total, _WHOLE_NEAR):
                    reasons.append((step.step, f"the sentence gives {one.words} thick, and this step's {step.plies} plies at {step.words} make "
                                               f"{_written(total.normalize())} mm" + one.how))
    return reasons
