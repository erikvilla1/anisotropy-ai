"""A change to the damaged part the page holds, as the model states it (ADR-0237 amendment 10): what each thing is now, how that follows from
what it was, and the words it comes from. Code never reads the change out of the words. It holds the form to the message and to the part:

- the words of every value are in the message;
- every number of its working is one the message writes or one the part has (`facts`), and no other;
- the working, done again here, gives the value;
- a size told by how much it changes is worked from the size it had;
- the plies are listed one by one, each the ply it was or a new one, so what is taken out, added or turned is counted here;
- no number of the message is left over (`whole_message.unused`, called by the planner).

What fails is told to the model once, then asked of the engineer about that one point. The line shows the new value, the one before and the
working, so a misreading is seen before anything runs."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from decimal import Decimal, DivisionByZero, InvalidOperation
from typing import Any

from . import damage_doubts, named_plies, part_stack, size_changes, whole_message
from . import part_damage_plan as dp
from . import part_planner as pp
from .planner import decimal_points, named_numbers, shown
from .proposals import _plain, _squash, _written, unit_named
from .setup_tools import LAYUP_WRITTEN

PLACE = ("damage_x", "damage_y", "damage_z")
COPIED = {"adhesive": "adhesive_name", "adhesive_shear_modulus": "shear_modulus", "adhesive_shear_strength": "shear_strength",
          "adhesive_thickness": "adhesive_thickness", "cover_layup": "cover_layup", "cover_overlap": "cover_overlap"}
PATCH = {"patch_width": "across_mm", "step_length": "step_length_mm", "steps": "steps", "plies_per_step": "plies_per_step"}
OF_DAMAGE = ("damage_width", *PLACE, "damage_depth", "damage_side", "patch", *PATCH, *COPIED)
OF_PLIES = ("material", "ply_thickness", "added_material", "added_thickness")
WHAT = (*OF_DAMAGE, *OF_PLIES)
NAMES = {"damage_width": "the damage's width", "damage_x": "where the damage is along x", "damage_y": "where the damage is along y",
         "damage_z": "where the damage is along z", "damage_depth": "how deep the damage goes", "damage_side": "the side the damage is on",
         "patch": "the patch", "patch_width": "the patch's width", "step_length": "the length of a step", "steps": "the number of steps",
         "plies_per_step": "the plies a step", "adhesive": "the adhesive", "adhesive_shear_modulus": "the adhesive's shear modulus",
         "adhesive_shear_strength": "the adhesive's shear strength", "adhesive_thickness": "the adhesive's thickness", "cover_layup": "the cover plies",
         "cover_overlap": "how far the cover plies reach", "material": "the plies' material", "ply_thickness": "the ply thickness",
         "added_material": "the added plies' material", "added_thickness": "the added plies' thickness"}
_N = r"(?:\d+(?:\.\d+)?|\.\d+)"
_LENGTH = r"(?:(?:millimet(?:re|er)s?|centimet(?:re|er)s?|inch(?:es)?|mm|cm|in(?!\s+(?:between\b|(?:the|its)\s+(?:middle|mid|cent|stack|lay|core|skin|wall|panel)))|m)(?![a-z])|[\"”″]|'')"
_FRACTION = re.compile(rf"(?<![\w./])(?:(?P<w>\d+)[\s-]+)?(?P<a>\d+)\s*/\s*(?P<b>2|4|8|16|32|64)(?=[\s-]*{_LENGTH})")
_WRITTEN = re.compile(rf"(?<![\w.])(?P<n>{_N})\s*-?\s*(?P<u>{_LENGTH}|%)?")
_JOINED = re.compile(r"\s*(?:to|and|or|by|x|×|-|–|,|/|not)\s*(?:the\s+)?")
_FOUND = re.compile(r"\b(?:measur\w+|scan(?:s|ned|ning)?|c-scan|inspect\w*|inspector|nd[tie]|ultrasonic\w*|tap\s+test\w*)\b")  # what is found and measured is the damage: a patch is chosen
_OF_ANOTHER = re.compile(r"\b(?:small\w*|big\w*|large\w*|left|right|first|second|other|drawn|bolt|upper|lower|mm|in)\s+holes?\b")  # "twice the size of the small hole": not a change of its own size
_A_MATERIAL = re.compile(r"\b[a-z]+\d+[a-z]*(?:\s*/\s*[\w.-]+|-\d+\w*)")  # "im7/8552": its digits number no ply
_TOLERANCE = re.compile(r"\s*(?:\+\s*/?\s*-|±|plus\s+or\s+minus|plus\s*/\s*minus|give\s+or\s+take)\s*")
_PI = Decimal("3.14159265358979")
_FACTORS = {Decimal(v) for v in ("0.25", "0.5", "0.75", "1.5", "1", "2", "3", "4", "100", "25.4", "2.54", "3.14", "3.142", "3.1416", "3.14159", "3.141593")} | {_PI}  # halves, both sides, a third of: what words say with no digit; pi, and an inch in mm
_COUNTS = {word: Decimal(n) for word, n in size_changes._WORDS.items()} | {"a dozen": Decimal(12)}
# Words that say where in the stack plies go in, come out or are turned; with none, and more than one way to do it, the place is asked.
PLACED = re.compile(r"\b(?:faces?|sides?|outside|outer\w*|inner\w*|inside|top\w*|bottom\w*|upper\w*|lower\w*|middle|mid\w*|cent(?:re|er)\w*|between|next\s+to|beside|after|before|under\w*|over|above|below|"
                    r"beneath|symmetr\w*|mirror\w*|surfaces?|skins?|each|either|both|ends?|first|last|innermost|outermost|nearest|closest|adjacent|neighbou?r\w*|core|every|all|replac\w*|"
                    r"pl(?:y|ies)\s+(?:no\.?\s*|number\s+|#)?\d+|\d+(?:st|nd|rd|th)|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|stack\w*\s+(?:on|under))\b|\[")
_FOREIGN = re.compile(r"\b(?:rivet\w*|fasten\w*|bolts?|bolted|screws?|stringers?|stiffen\w*|ribs?|frames?|spars?|doublers?|welds?|seams?|joints?|lugs?|cracks?|notch\w*|windows?|doors?|hatch\w*|brackets?|"
                      r"sensors?|ga(?:u)?ges?|labels?|marks?|rows?|inserts?|drops?|hinges?|flanges?|joggles?|splices?)\b")
_EACH_FACE = re.compile(r"\b(?:on|to|at|onto)\s+each\s+(?:of\s+(?:the\s+)?(?:two\s+)?)?(?:outer\s+|outside\s+)?(?:faces?|sides?|surfaces?|skins?)\b")
_ALIKE = re.compile(r"\b(?:same|match\w*|like|cop(?:y|ies|ied)|repeat\w*|duplicat\w*|mirror\w*|doubl\w*|twice|swap\w*|another\s+(?:set|stack)|as\s+the|perpendicular|lengthwise|crosswise|along|across|zeros?|quasi\S*)\b")
_ELSEWHERE = re.compile(dp.MOVED.pattern.replace("|towards?", "") + "|" + dp.NEW_PLACE.pattern)
_FIRST_SOUND = re.compile(r"\b(?:but|except(?:\s+for)?|save|bar|leav\w+|spar\w+)\s+(?:the\s+)?first\b")
_ASK_FOR = {"damage_x": "Where on the wall is the damage now? Give where its middle is, as x and y with their unit or as distances from two edges.",
            "damage_width": "How wide is the damage now, with its unit?", "damage_depth": "How deep does the damage go now: how many plies, a depth with its unit, or right through?"}
_WHICH_PLIES = "Which plies change, and how? Give the new layup from side A, such as [45/-45/0/90]s, or each ply that comes out, goes in or is turned."
_BAD_SPOT = re.compile(r"\b(?:delam\w*|debond\w*|voids?|defects?|flaws?|spots?|areas?|zones?|regions?|bruis\w*|crush\w*|dings?|break|breach\w*|openings?|perforat\w*|penetrat\w*|gash\w*|tears?|torn|chips?|footprints?)\b")  # other names of the damage
_NEARER = re.compile(r"\b(?:towards?|closer|nearer)\b")
_FARTHER = re.compile(r"\b(?:away\s+from|further\s+from|farther\s+from)\b")


class Wrong(ValueError):
    """Why a working is not one: it is told to the model."""


@dataclass(frozen=True)
class Literal:
    number: Decimal
    unit: str  # a length's unit, "%" or ""
    @property
    def mm(self) -> Decimal:
        return self.number * pp.LENGTH_UNITS[self.unit] if self.unit in pp.LENGTH_UNITS else self.number / 100 if self.unit == "%" else self.number


@dataclass
class Worked:
    value: Decimal
    length: bool
    literals: list[Literal]


def _fractions(text: str) -> str:
    """"3/4 in" and "1 1/2 in" with their fraction written out."""
    return _FRACTION.sub(lambda m: f"{Decimal(m['w'] or 0) + Decimal(m['a']) / Decimal(m['b'])}", text)


def _unit(words: str) -> str:
    unit = "in" if words.strip() in ("\"", "”", "″", "''") else pp.unit_named(words.strip().rstrip("."))
    return unit if unit in pp.LENGTH_UNITS else ""


_TOKEN = re.compile(rf"\s*(?:(?P<pi>pi\b|π)|(?P<n>{_N})\s*(?P<u>{_LENGTH}|%|°|(?:plies|ply|layers?|steps?|degrees?|deg)\b)?|(?P<o>[-+*/()]))")


def work(text: str) -> Worked:
    """The value of a working such as "24 mm + 2 * 5 mm" or "(0 mm + 200 mm) / 2": plus, minus, times, divided by and brackets, lengths in
    millimetres. A length is added only to a length; the whole is a length or a plain number."""
    plain = _fractions(text.lower().replace("×", "*").replace("÷", "/").replace("−", "-").replace("–", "-"))
    tokens: list[Any] = []
    literals: list[Literal] = []
    at = 0
    while plain[at:].strip():
        m = _TOKEN.match(plain, at)
        if m is None:
            raise Wrong(f"it holds {shown(plain[at:].strip()[:20], 'words')}, and a working holds only numbers with their units, + - * / and brackets")
        if m["pi"]:
            literals.append(Literal(_PI, ""))
            tokens.append(literals[-1])
        elif m["n"]:
            unit = "%" if m["u"] == "%" else _unit(m["u"] or "")
            literals.append(Literal(Decimal(m["n"]), unit))
            tokens.append(literals[-1])
        else:
            tokens.append(m["o"])
        at = m.end()
    place = 0

    def peek() -> Any:
        return tokens[place] if place < len(tokens) else None

    def take() -> Any:
        nonlocal place
        place += 1
        return tokens[place - 1]

    def whole() -> tuple[Decimal, int]:
        value, power = part()
        while peek() in ("+", "-"):
            sign = 1 if take() == "+" else -1
            other, more = part()
            if more != power and value != 0 and other != 0:
                raise Wrong("it adds a length to a plain number")
            value, power = value + sign * other, max(power, more)
        return value, power

    def part() -> tuple[Decimal, int]:
        value, power = one()
        while peek() in ("*", "/"):
            if take() == "*":
                other, more = one()
                value, power = value * other, power + more
            else:
                other, more = one()
                value, power = value / other, power - more
        return value, power

    def one() -> tuple[Decimal, int]:
        if place >= len(tokens):
            raise Wrong("it ends before a number")
        token = take()
        if token == "-":
            value, power = one()
            return -value, power
        if token == "(":
            value, power = whole()
            if peek() != ")":
                raise Wrong("a bracket is not closed")
            take()
            return value, power
        if not isinstance(token, Literal):
            raise Wrong(f"it has {token} where a number stands")
        return token.mm, 1 if token.unit in pp.LENGTH_UNITS else 0

    try:
        value, power = whole()
    except (InvalidOperation, DivisionByZero, ZeroDivisionError) as exc:
        raise Wrong("it divides by nothing") from exc
    if place != len(tokens):
        raise Wrong("two numbers stand side by side in it")
    if power not in (0, 1):
        raise Wrong("it gives neither a length nor a plain number")
    return Worked(value, power == 1, literals)


# ------------------------------------------------------------------------------------------------- what the part has
def _spans(offer: pp.Offer, wall: pp.Wall) -> dict[str, list[float]]:
    """How far the wall reaches along each axis in its plane, from its own edges."""
    normal = pp._unit(wall.normal)
    if normal is None:
        return {}
    raw = next(w for w in offer.part_map["walls"] if w.get("id") == wall.id)
    points = [v for loop in raw.get("loops") or [] if isinstance(loop, dict) and loop.get("is") == "outline" for p in loop.get("pieces") or [] if isinstance(p, dict)
              for v in (pp._vec(p.get("from_mm")), pp._vec(p.get("to_mm"))) if v is not None] or [e.centre_mm for e in wall.edges if e.centre_mm is not None]
    return {axis: [round(min(p[k] for p in points), 4), round(max(p[k] for p in points), 4)] for k, axis in enumerate("xyz") if abs(normal[k]) < 0.8 and points}


def facts(offer: pp.Offer) -> dict[str, Any]:
    """The damaged part as the page holds it, in the numbers a working may use."""
    damage, patch = offer.damaged["damage"], offer.damaged["patch"]
    wall = offer.walls.get(damage["wall"])
    if wall is None:
        return {}
    plies = part_stack.region_of(offer.setup, wall.id)
    depth = damage["depth"]
    ends = {}
    for ident, group in offer.groups.items():
        across = dp._across(ident, offer, wall)
        if across is not None:
            on = {edge.key for edge in group.edges}
            bears = [*(str(one.get("holds") or "held") for one in offer.setup.get("supports") or [] if on & _edges_of(one)),
                     *(_pulls(one, across) for one in offer.setup.get("loads") or [] if on & _edges_of(one))]
            ends[ident] = {"is": group.words, "xyz"[across[0]]: round(across[2], 4), **({"setup": " and ".join(dict.fromkeys(bears))} if bears else {})}
    normal = pp._unit(wall.normal)
    sides = {}
    if normal is not None and abs(normal[2]) > 0.5:
        sides = {"side_a": "the top" if normal[2] > 0 else "the bottom", "side_b": "the bottom" if normal[2] > 0 else "the top"}
    seams = {}
    if plies:
        total = 0.0
        for n, ply in enumerate(plies, start=1):
            total += float(ply.get("thickness_mm") or 0)
            seams[n] = round(total, 6)
    return {"wall": wall.id, "damage_width": f"{pp._mm(float(damage['diameter_mm']))} mm", "damage_middle_mm": dict(zip("xyz", damage["at_mm"])),
            "damage_depth": "through" if depth == "through" else f"{depth.get('plies')} plies from {depth.get('from') or 'side_a'}",
            "plies_from_side_a": {str(n): p.get("angle_degrees") for n, p in enumerate(plies, start=1)},
            "ply_count": len(plies), "ply_mm": sorted({float(p.get("thickness_mm") or 0) for p in plies}), "wall_mm": seams.get(len(plies)),
            "material": sorted({str(p.get("material")) for p in plies}), "sides": sides, "wall_reaches_mm": _spans(offer, wall), "ends_and_edges": ends,
            "drawn_holes": {f"hole-{wall.id}-{h.id}": {"across_mm": round(h.length_mm / math.pi, 4), **dict(zip("xyz", (round(v, 4) for v in h.centre_mm)))}
                            for h in wall.holes if h.centre_mm is not None},
            "patch": {k: v for k, v in patch.items() if k != "cut_from"} if offer.damaged["repaired"] else "none"}


def _edges_of(one: dict[str, Any]) -> set[tuple[Any, Any]]:
    """The edges a support or a load of the setup is on, as the part's groups key them."""
    return {(edge.get("wall"), edge.get("hole") or edge.get("edge")) for edge in one.get("on") or [] if isinstance(edge, dict)}


def _pulls(load: dict[str, Any], across: tuple[int, int, float]) -> str:
    """How the load on an end acts there: pulled out of the part, pushed into it, or only loaded."""
    along = float((load.get("force_N") or [0, 0, 0])[across[0]] or 0) * -across[1]  # across[1] is the way into the part
    return "pulled" if along > 0 else "pushed" if along < 0 else "loaded"


def numbers_to_ask_with(question: str, offer: pp.Offer) -> str:
    """The numbers of a question back that are the held part's own, named as a length, a place or a ply: which hole, by where it is, or which
    ply, by its number. One named by another unit ("16 kN") is none of them."""
    known = facts(offer)
    held = {abs(n) for n in _held_lengths(offer, known)} | {Decimal(n) for n in range(1, known.get("ply_count", 0) + 1)}
    held |= {abs(Decimal(repr(float(a)))) for a in known.get("plies_from_side_a", {}).values() if a is not None}
    return " ".join(str(n) for n, word in named_numbers(question) if n in held and (word in (None, "mm") or unit_named(word) is None))


def _held_lengths(offer: pp.Offer, known: dict[str, Any]) -> list[Decimal]:
    found: list[float] = [float(offer.damaged["damage"]["diameter_mm"]), *(float(v) for v in offer.damaged["damage"]["at_mm"]), *known.get("ply_mm", []),
                          *(v for span in known.get("wall_reaches_mm", {}).values() for v in (*span, span[1] - span[0]))]
    found += [v for group in (known.get("ends_and_edges", {}), known.get("drawn_holes", {})) for one in group.values() for v in one.values() if isinstance(v, (int, float))]
    found += [float(v) for k, v in offer.damaged["patch"].items() if k in ("across_mm", "step_length_mm") and v is not None]
    if known.get("wall_mm"):
        found.append(known["wall_mm"])
    return [abs(Decimal(repr(v))) for v in found]


# ------------------------------------------------------------------------------------------------- what the message writes
@dataclass
class Message:
    """The numbers of the message: its lengths and percentages with their units, and the numbers with none."""

    text: str
    measured: list[Literal] = field(default_factory=list)
    bare: list[Decimal] = field(default_factory=list)


def read_message(sentence: str) -> Message:
    plain = _plain(decimal_points(sentence))
    out = Message(_fractions(size_changes.in_digits(plain)))
    found = list(_WRITTEN.finditer(out.text))
    carried, given = "", {}
    for n in range(1, len(found)):  # "0.9 in plus or minus 0.05": the unit before is the tolerance's
        if found[n - 1]["u"] not in (None, "%") and not found[n]["u"] and _TOLERANCE.fullmatch(out.text[found[n - 1].end():found[n].start()]):
            given[n] = _unit(found[n - 1]["u"])
    for n in range(len(found) - 1, -1, -1):  # "28 by 30 mm": the unit after the last of numbers joined is each one's
        m = found[n]
        after = out.text[m.end("n"):found[n + 1].start()] if n + 1 < len(found) else None
        unit = "%" if m["u"] == "%" else _unit(m["u"] or "")
        if not unit and after is not None and carried and _JOINED.fullmatch(after):
            unit = carried
        unit = unit or given.get(n, "")
        carried = unit if n not in given else ""
        if unit:
            number = Decimal(m["n"])
            out.measured.append(Literal(number, unit))
            if number % 1 and number > 1 and m["n"] not in plain:  # "an inch and a quarter", "1 1/8 in": the whole and the part, as a working may add them
                out.measured += [Literal(number // 1, unit), Literal(number % 1, unit)]
        out.bare.append(Decimal(m["n"])) if not unit or not m["u"] else None
    words = re.findall(r"[a-z]+(?:-[a-z]+)?", out.text)
    out.bare += [_COUNTS[w] for w in words if w in _COUNTS]
    return out


# ------------------------------------------------------------------------------------------------- the form
@dataclass
class Item:
    what: str
    value: str
    unit: str
    working: str
    words: str
    ident: str  # the end, the edge or the hole a place is measured from
    worked: Worked | None = None


@dataclass
class Form:
    """The form as checked: the damage and patch for the run, the changes of the plies, the numbers of the message it used; or why it is
    refused, the question for the engineer where a second try is refused too, and what is asked at once."""

    damage: dp.DamageRead | None = None
    typed: list[tuple[str, pp.Typed]] = field(default_factory=list)
    used: list[Decimal] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    asking: str | None = None
    ask: str | None = None
    froms: list[str] = field(default_factory=list)
    warnings: dict[str, str] = field(default_factory=dict)  # a doubt of the wording for each value, shown on the plan (amendment 11)


def _items(raw: Any, sentence: str, out: Form) -> dict[str, Item]:
    found: dict[str, Item] = {}
    for one in raw if isinstance(raw, list) else []:
        item = Item(*(str(one.get(key) or "").strip() for key in ("what", "value", "unit", "working", "words", "from"))) if isinstance(one, dict) else Item(*[""] * 6)
        if item.what not in WHAT:
            out.reasons.append(f"{shown(item.what, 'what a change is of')} is not one; they are {', '.join(WHAT)}")
        elif item.what in found:
            out.reasons.append(f"it gives {NAMES[item.what]} twice")
        elif not item.words or _squash(item.words) not in _squash(sentence):
            out.reasons.append(f"the words given for {NAMES[item.what]} are not in the message: copy them character for character")
        elif not item.value:
            out.reasons.append(f"it gives {NAMES[item.what]} no value: leave out what the message does not change, or ask")
        else:
            found[item.what] = item
    return found


def _held_to(item: Item, message: Message, lengths: list[Decimal], counts: list[Decimal], out: Form) -> bool:
    """Whether every number of the working is the message's or the part's; the message's are noted as used."""
    for literal in item.worked.literals:
        if any(m.unit == literal.unit and m.number == literal.number or literal.unit and m.unit and abs(m.mm - literal.mm) <= Decimal("1e-6") * max(1, abs(m.mm)) for m in message.measured):
            out.used.append(literal.number)
            continue
        if literal.unit in pp.LENGTH_UNITS:
            if any(abs(held - literal.mm) <= max(Decimal("0.005"), held * Decimal("0.0005")) for held in lengths) or literal.number == 0:
                continue
            if literal.number in message.bare:
                out.ask = out.ask or f"Which unit is the {_written(literal.number)} in that the words give for {NAMES[item.what]}?"
                return False
        elif literal.number in message.bare or literal.number in counts:
            out.used.append(literal.number)
            continue
        elif literal.number in _FACTORS:
            continue
        elif any(m.unit == "%" and literal.number in (m.mm, 1 + m.mm, 1 - m.mm) for m in message.measured):
            out.used += [m.number for m in message.measured if m.unit == "%"]
            continue
        out.reasons.append(f"the working of {NAMES[item.what]} uses {_written(literal.number)}{' ' + literal.unit if literal.unit else ''}, which neither the message nor the part gives")
        return False
    return True


def _pretty(working: str) -> str:
    return re.sub(r"\s+", " ", working.replace("*", "×").replace("×", " × ")).strip()


def _measured(item: Item, message: Message, lengths: list[Decimal], counts: list[Decimal], length: bool, out: Form) -> Decimal | None:
    """The item's value, worked again from its working and held to the message and the part; None where it is refused or asked."""
    name = NAMES[item.what]
    try:
        stated = work(f"{item.value} {item.unit}" if item.unit and not re.search(r"[a-z%]", item.value.lower()) else item.value)
        item.worked = work(item.working) if item.working else stated
    except Wrong as exc:
        out.reasons.append(f"the working of {name} cannot be worked: {exc}")
        return None
    if length and not item.worked.length and item.worked.value != 0:
        unsaid = [l.number for l in item.worked.literals if not l.unit and l.number in message.bare and all(m.number != l.number for m in message.measured)]
        if unsaid:
            out.ask = out.ask or f"Which unit is the {_written(unsaid[0])} in that the words give for {name}?"
            return None
        out.reasons.append(f"{name} is a length: give each length of its working with its unit")
        return None
    if not length and item.worked.length:
        out.reasons.append(f"{name} is a count, and its working gives a length")
        return None
    if not _held_to(item, message, lengths, counts, out):
        return None
    value = item.worked.value
    if abs(stated.value - value) > max(Decimal("0.02"), abs(value) * Decimal("0.005")):
        out.reasons.append(f"the working of {name} gives {_written(round(value, 4))}{' mm' if length else ''}, not the {_written(round(stated.value, 4))} given")
        return None
    if length:  # worked from its parts ("1 in + 1/4 in"), it uses the number the message writes for the whole
        out.used += [m.number for m in message.measured if m.unit != "%" and abs(m.mm - value) <= Decimal("1e-6") * max(1, abs(value))]
    return value


def _from_the_old(item: Item, old: Decimal | None) -> bool:
    return old is not None and any(abs(l.mm - old) <= max(Decimal("0.005"), old * Decimal("0.0005")) for l in item.worked.literals)


def _said(value: Decimal, item: Item, old: Decimal | None, unit: str = "mm") -> str:
    """A value's words: as the message writes it, or worked out, with the one before where it changes."""
    literals = item.worked.literals
    alone = len(literals) == 1 and not re.search(r"[*/+]", item.working)
    words = (pp._measure_words(literals[0].number, literals[0].unit, pp.LENGTH_UNITS) if alone and literals[0].unit in pp.LENGTH_UNITS
             else f"{pp._mm(float(value))} mm" if unit == "mm" else f"{int(value)} {{}}")
    notes = []
    if old is not None and abs(old - value) > Decimal("1e-6"):
        notes.append(f"{pp._mm(float(old))} mm before" if unit == "mm" else f"{_written(old)} before")
    if not alone:
        notes.append(_pretty(item.working))
    return words + (f" ({'; '.join(notes)})" if notes else "")


def _grown(item: Item, old: Decimal | None, now: str, out: Form) -> None:
    """A size told by how much it changes is worked from the one it had. The words that tell a change are looked for only to doubt the form,
    never to read a value."""
    told = size_changes.changes(_fractions(size_changes.in_digits(_plain(item.words))))
    if old is None or not told or _from_the_old(item, old) or _OF_ANOTHER.search(_plain(item.words)):
        return
    value = _said(item.worked.value, item, None) if item.worked.length else _written(item.worked.value)
    out.warnings.setdefault(item.what, f"Your message may say by how much {NAMES[item.what]} changes from the {now} it has now. This plan takes {value} as the new value itself.")


def _place(items: dict[str, Item], message: Message, lengths: list[Decimal], counts: list[Decimal], offer: pp.Offer, wall: pp.Wall, read: dp.DamageRead, out: Form) -> None:
    here = [float(v) for v in offer.damaged["damage"]["at_mm"]]
    known = facts(offer)
    normal = pp._unit(wall.normal)
    at, words = dict(enumerate(here)), []
    out_of = max(range(3), key=lambda k: abs(normal[k])) if normal else 2
    told: list[str] = []
    for what in PLACE:
        item = items.get(what)
        if item is None:
            continue
        k = PLACE.index(what)
        value = _measured(item, message, lengths, counts, True, out)
        if value is None:
            continue
        if k == out_of:
            if abs(float(value) - here[k]) > 0.01:
                out.reasons.append(f"the wall stands across {'xyz'[k]}, so its damage does not move along it: give the place along the wall")
            continue
        text = _fractions(size_changes.in_digits(_plain(item.words)))
        source, said = None, ""
        if item.ident:
            source = known["ends_and_edges"].get(item.ident) or known["drawn_holes"].get(item.ident)
            stands = None if source is None else source.get("xyz"[k])
            if stands is None:
                out.reasons.append(f"{shown(item.ident, 'what it is measured from')} stands at no {'xyz'[k]} of its own: name the end, the edge or the hole that {what} is measured from, or none")
                continue
            out.froms.append(item.ident)
            said = f", from {offer.groups[item.ident].words}" if item.ident in offer.groups else ", from the drawn hole"
            if stands != 0 and not _from_the_old(item, abs(Decimal(repr(stands)))) and not _from_the_old(item, abs(Decimal(repr(here[k])))):
                out.reasons.append(f"{what} is said to be measured from {item.ident}, which stands at {'xyz'[k]} = {pp._mm(stands)} mm, and its working does not start there")
                continue
            now, then = abs(float(value) - stands), abs(here[k] - stands)
            moved = _from_the_old(item, abs(Decimal(repr(here[k]))))  # "60 mm away from the end" is a place, unless it is worked from where the damage was
            if item.ident in offer.groups and (_NEARER.search(text) and now > then or moved and _FARTHER.search(text) and not _NEARER.search(text) and now < then):
                out.warnings.setdefault(what, f"Your message may move the damage {'nearer to' if now > then else 'away from'} {offer.groups[item.ident].words}. This plan moves it the other way, "
                                              f"from {'xyz'[k]} = {pp._mm(here[k])} to {pp._mm(float(value))} mm.")
        for _, _, phrase in whole_message.measured_from(text):
            if _FOREIGN.search(phrase) and phrase not in told:
                told.append(phrase)
            elif item.ident in offer.groups and dp.wrong_edge(phrase, offer.groups[item.ident], offer):
                out.warnings.setdefault(what, f"Your message measures from \"{phrase}\". This plan measures from {offer.groups[item.ident].words}.")
        at[k] = float(value)
        words.append(f"{'xyz'[k]} = {_said(value, item, Decimal(repr(here[k])))}{said}")
        if _from_the_old(item, abs(Decimal(repr(here[k])))) or len(item.worked.literals) > 1:
            read.kept = True
    if told:
        read.at_from = told[0]
        read.asks.append("at")
        return
    if not words or out.reasons or out.ask:
        return
    point = dp._on_plane({k: v for k, v in at.items() if k != out_of}, wall)
    if point is None:
        read.asks.append("at")
        return
    reaches = known["wall_reaches_mm"]
    outside = [axis for k, axis in enumerate("xyz") if axis in reaches and not reaches[axis][0] - 1e-6 <= point[k] <= reaches[axis][1] + 1e-6]
    if outside:
        out.reasons.append(f"the damage's middle would stand off the wall, which reaches {', '.join(f'{a} = {pp._mm(reaches[a][0])} to {pp._mm(reaches[a][1])} mm' for a in outside)}")
        return
    read.at, read.at_words = point, f"at {pp._listed(words)} ({dp._point_words(point)})"


def _depth(items: dict[str, Item], message: Message, lengths: list[Decimal], counts: list[Decimal], offer: pp.Offer, wall: pp.Wall, new_count: int, read: dp.DamageRead, out: Form) -> None:
    before = offer.damaged["damage"]["depth"]
    was = before.get("plies") if isinstance(before, dict) else None
    read.held_side = before.get("from") if isinstance(before, dict) else None
    read.depth = before
    read.depth_words = "right through the wall" if before == "through" else f"{was} {'ply' if was == 1 else 'plies'} deep"
    item = items.get("damage_depth")
    before_words = ("right through" if was is None else f"{was} {'ply' if was == 1 else 'plies'}") + " before"
    if item is not None:
        text = _fractions(size_changes.in_digits(_plain(item.words)))
        if item.value.lower().strip() in ("through", "right through"):
            other = [m for m in _WRITTEN.finditer(text) if (m["u"] or "") != "%" and re.match(r"\s*(?:\w+\s+)?(?:plies|ply|layers?)\b", text[m.end():]) and int(float(m["n"])) != new_count]
            short = dp.NOT_ALL.search(text) or dp.NOT_THROUGH.search(text)
            if short and not _WRITTEN.search(text):  # "almost right through": how deep is left out
                out.ask = out.ask or _ASK_FOR["damage_depth"]
                return
            if short or other:
                out.warnings.setdefault("damage_depth", "Your message may leave some of the plies sound. This plan has the damage right through the wall.")
            read.depth, read.depth_words = "through", "right through the wall" + ("" if was is None else f" ({before_words})")
        else:
            named = named_plies.read(text)
            if named is not None and named.ask == "last ply":
                read.asks.append("last ply")
                read.last_ply = named.words
                return
            length = _unit(item.unit) != "" or re.search(_LENGTH, item.value.lower()) is not None
            angles = _angles_named(text, offer, wall.id)
            value = _measured(item, message, lengths, [*counts, *angles[1]], length, out)
            out.used += angles[0]
            if value is None:
                return
            _grown(item, Decimal(was) if was and not length else None, f"{was} plies", out)
            if not length:  # "we lost ply 5 and ply 6 too": plies the damage goes through, each named
                out.used += [Decimal(n) for n in re.findall(r"\bpl(?:y|ies)\s+(?:no\.?\s*|number\s+|#)?(\d+)\b", text) if int(n) <= value]
            if value <= 0 or not length and (value != int(value) or value > new_count):
                out.reasons.append(f"how deep the damage goes is 1 to {new_count} plies, a whole number of them, and the form gives {_written(value)}")
                return
            thick = sum(float(p.get("thickness_mm") or 0) for p in part_stack.region_of(offer.setup, wall.id))
            if length and not out.typed and thick and float(value) > 1.02 * thick:
                out.reasons.append(f"how deep the damage goes is at most the wall's {pp._mm(thick)} mm, and the form gives {pp._mm(float(value))} mm")
                return
            if length:
                read.depth, read.depth_words = {"mm": value}, f"{_said(value, item, None)} deep ({before_words})"
            else:
                count = int(value)
                notes = [before_words] if count != was else []
                notes += [_pretty(item.working)] if len(item.worked.literals) > 1 else []
                read.depth, read.depth_words = {"plies": count}, f"{count} {'ply' if count == 1 else 'plies'} deep" + (f" ({'; '.join(notes)})" if notes else "")
    side = items.get("damage_side")
    if side is not None:
        value = side.value.lower().replace(" ", "_")
        if value not in pp.SIDES:
            out.reasons.append("the side the damage is on is side_a or side_b")
            return
        named = dp._sides(whole_message.without_distances(_plain(side.words)), wall)
        if len(named) == 1 and named != {value}:
            sound = re.search(r"\b(?:left|sound|intact|good|remain\w*|but|except)\b", _plain(side.words))
            if not sound:
                out.warnings.setdefault("damage_side", f"Your message says {pp._side_name(next(iter(named)))}. This plan has the damage on {pp._side_name(value)}.")
        read.side = value
        if isinstance(read.depth, dict) and "from" in read.depth:
            read.depth = {k: v for k, v in read.depth.items() if k != "from"}
    if item is not None and isinstance(read.depth, dict) and (read.side or read.held_side or "side_a") == "side_a":
        text = _fractions(size_changes.in_digits(_plain(item.words)))
        named = named_plies.read(text)
        last = named is not None and named.last is not None and named.first != 1 and named.last >= new_count and not named.sound
        if last or named is not None and named.sound and named.first == 1 or named is None and _FIRST_SOUND.search(text):
            out.warnings.setdefault("damage_side", "Your message may name the plies at side B as the ones cut. This plan has the damage on side A.")


def _angles_named(text: str, offer: pp.Offer, wall: str) -> tuple[list[Decimal], list[Decimal]]:
    """The angles of the wall's plies that a depth's words name ("down to the first 90 degree ply"), and the numbers of the plies laid at them."""
    held = [Decimal(repr(float(p.get("angle_degrees") or 0))) for p in part_stack.region_of(offer.setup, wall)]
    named = [Decimal(m["n"]) for m in _WRITTEN.finditer(text) if not m["u"]]
    named = [n for n in named if any(abs(a) == n for a in held)]
    return named, [Decimal(n) for n, a in enumerate(held, start=1) if abs(a) in named]


def _patch(items: dict[str, Item], message: Message, lengths: list[Decimal], counts: list[Decimal], sentence: str, offer: pp.Offer, read: dp.DamageRead, out: Form) -> None:
    """The patch's values over the ones it had. Of two that fix each other, the one stated stands."""
    whole = items.get("patch")
    asked = whole.value.lower() if whole is not None else "kept"
    if asked not in ("none", "suggested", "kept"):
        out.reasons.append("the patch is none, suggested or kept; its sizes are given one by one")
        return
    sizes = [what for what in (*PATCH, *COPIED) if what in items]
    if asked == "none":
        if sizes:
            out.reasons.append(f"it gives no patch, and {NAMES[sizes[0]]} beside it")
        read.repaired = False
        return
    before = offer.damaged["patch"]
    kept = {} if asked == "suggested" else dict(before)
    read.repaired = offer.damaged["repaired"] or bool(sizes) or asked == "suggested"
    stated: dict[str, Any] = {}
    for what, key in PATCH.items():
        item = items.get(what)
        if item is None:
            continue
        length = key.endswith("_mm")
        old = None if before.get(key) is None else Decimal(repr(before[key]))
        value = _measured(item, message, lengths, counts, length, out)
        if value is None:
            continue
        _grown(item, old, f"{pp._mm(float(old))} mm" if length and old is not None else str(before.get(key)), out)
        if value <= 0 or not length and value != int(value):
            out.reasons.append(f"{NAMES[what]} is {'more than 0' if length else 'a whole number of 1 or more'}, and the form gives {_written(value)}")
            continue
        said = _said(value, item, old, "mm" if length else "")
        if what == "patch_width":
            read.patch_words[key] = f"{said} across at its widest cut"
        elif what == "step_length":
            read.patch_words[key] = f"steps {said} long"
        else:
            read.patch_words[key] = said.replace("{}", ("step" if value == 1 else "steps") if what == "steps" else ("ply a step" if value == 1 else "plies a step"))
        stated[key] = float(value) if length else int(value)
    if "steps" in stated:
        kept.pop("plies_per_step", None)
    elif "plies_per_step" in stated:
        kept.pop("steps", None)
    if "across_mm" in stated:
        kept.pop("step_length_mm", None)
    elif "step_length_mm" in stated:
        kept.pop("across_mm", None)
    given = {copied: f"{items[what].value} {items[what].unit}".strip() for what, copied in COPIED.items() if what in items}
    text = _plain(decimal_points(sentence))
    if given and not out.reasons:
        for what, copied in COPIED.items():
            if copied in given and _squash(given[copied]) not in _squash(sentence):
                given[copied] = items[what].words  # its own words, where the form writes the value another way
        adhesive = dp._adhesive({k: v for k, v in given.items() if not k.startswith("cover")}, text, sentence, kept.get("adhesive"), read)
        if adhesive:
            stated["adhesive"] = adhesive
        if (given.get("cover_layup") or "").lower() == "none" or items.get("cover_layup") is not None and items["cover_layup"].value.lower() == "none":
            kept.pop("cover", None)
        elif "cover_layup" in given or "cover_overlap" in given:
            found = pp.RepairRead()
            held = before.get("cover") or {}
            written = [m.group(0) for m in LAYUP_WRITTEN.finditer(text)]
            one = pp.read_layup(items["cover_layup"].value) if "cover_layup" in items else None
            if one is not None and len(set(one)) == 1 and re.search(rf"(?<![\d.]){abs(one[0]):g}(?![\d.])", _plain(items["cover_layup"].words)) and (len(one) == 1 or Decimal(len(one)) in message.bare):
                given["cover_layup"] = items["cover_layup"].value
                written.append(given["cover_layup"])  # "one more cover ply at 45": the angle said, with no brackets
            angles, words = pp._repair_layup("cover_layup", given, written, found) if "cover_layup" in given else (held.get("angles_degrees"), "as before")
            overlap, overlap_words = dp._value("cover_overlap", given, text, read) if "cover_overlap" in given else (held.get("overlap_mm"), f"{held.get('overlap_mm')} mm")
            read.reasons += found.reasons
            if angles is None or overlap is None:
                read.asks += [ask for ask, value in (("cover_layup", angles), ("cover_overlap", overlap)) if value is None and not read.reasons]
            else:
                stated["cover"] = {"angles_degrees": angles, "overlap_mm": float(overlap)}
                read.patch_words["cover"] = f"cover plies {words} reaching {overlap_words} past the widest cut"
        out.used += [Decimal(n) for what in COPIED if what in items for n in re.findall(_N, _plain(items[what].words))]
        out.reasons += read.reasons
    if read.side is not None:
        stated["cut_from"] = read.side
        kept.pop("cut_from", None)
    read.patch = {**kept, **stated}


# ------------------------------------------------------------------------------------------------- the plies
_ENTRY = re.compile(rf"(?P<a>\d+)\s*-\s*(?P<b>\d+)|(?P<n>\d+)(?:\s*=\s*(?P<to>[-+]?{_N}))?|new\s+(?P<new>[-+]?{_N})")


@dataclass
class Ply:
    was: int | None  # its number before, from side A; None for a new one
    angle: float
    moved: int | None = None  # the ply whose angle it now has, where plies of the wall have changed places


def listed(raw: Any, held: list[float]) -> list[Ply] | str | None:
    """The plies the form lists from side A to side B: "3" or "1-8" as they were, "4=45" one turned, "new 45" one put in. None for no list."""
    if not isinstance(raw, list) or not raw:
        return None
    found: list[Ply] = []
    for entry in raw:
        m = _ENTRY.fullmatch(str(entry).strip().lower().rstrip("°").replace("−", "-"))
        if m is None:
            return f"{shown(entry, 'a ply')} is not a ply as the list takes it: \"3\" or \"1-8\" for plies as they were, \"4=45\" for one turned, \"new 45\" for one put in"
        if m["new"] is not None:
            found.append(Ply(None, float(m["new"])))
            continue
        first, last = (int(m["a"]), int(m["b"])) if m["a"] else (int(m["n"]), int(m["n"]))
        if not 1 <= first <= last <= len(held):
            return f"the wall has {len(held)} plies, numbered from side A, and the list names ply {last if last > len(held) else first}"
        found += [Ply(n, float(m["to"]) if m["to"] is not None else held[n - 1]) for n in range(first, last + 1)]
    old = [p.was for p in found if p.was is not None]
    if len(set(old)) != len(old):
        return "the list names a ply twice: one put in is \"new\" with its angle"
    if any(not -90 <= p.angle <= 90 for p in found):
        return "a ply's angle is -90 to 90 degrees"
    if len(found) > pp.MOST_PLIES:
        return f"a layup has 1 to {pp.MOST_PLIES} plies"
    if old != sorted(old):
        if len(old) != len(held) or len(found) != len(held) or any(p.angle != held[p.was - 1] for p in found if p.was is not None):
            return "plies that change places stand in a list of the same plies and no other change: else one moved is taken out and put in as new"
        # the plies of one wall are alike, so two that change places are the angles at those places changed
        found = [Ply(n, p.angle, p.was if p.was != n else None) for n, p in enumerate(found, start=1)]
    return found


def _numbers(plies: list[int]) -> str:
    return f"{'ply' if len(plies) == 1 else 'plies'} {pp._listed([str(n) for n in plies])}"


def _angle(value: float) -> str:
    return _written(Decimal(repr(value)))


def _plies(args: dict[str, Any], items: dict[str, Item], message: Message, lengths: list[Decimal], sentence: str, offer: pp.Offer, wall: str,
           stated: dict[str, Any] | None, strengths: bool, out: Form) -> int:
    """The wall's plies after the change, as the changes of the setup that make them; how many there then are."""
    plies = part_stack.region_of(offer.setup, wall)
    held = [float(p.get("angle_degrees") or 0) for p in plies]
    count = len(plies)
    words = str(args.get("plies_words") or "").strip()
    after = listed(args.get("plies"), held)
    if isinstance(after, str):
        out.reasons.append(after)
        return count
    if after is None and not [w for w in OF_PLIES if w in items]:
        return count
    if not plies:
        out.ask = "That wall has no plies yet. What is its layup, listed from side A?"
        return count
    if after is None:
        after = [Ply(n, a) for n, a in enumerate(held, start=1)]
    gone = [n for n in range(1, count + 1) if n not in {p.was for p in after}]
    new = [n for n, p in enumerate(after, start=1) if p.was is None]
    turned = [p for p in after if p.was is not None and p.angle != held[p.was - 1]]
    again = len(new) == len(after)  # a whole layup in place of the one it had
    changed = bool(gone or new or turned)
    moved = [p for p in after if p.moved is not None]
    if moved and not changed:
        out.ask = f"The plies that change places have the same angle, so the layup stays as it was. {_WHICH_PLIES}"
        return count
    if changed:
        if not words or _squash(words) not in _squash(sentence):
            out.reasons.append("the words given for the plies are not in the message: copy them character for character")
            return count
        if moved:
            _reordered(words, moved, count, out)
        else:
            _ply_words(words, after, held, gone, new, turned, again, sentence, message, out)
        if not (moved or again or out.reasons or out.ask):
            before = [sum(1 for p in after[:n - 1] if p.was is not None) + sum(1 for g in gone if g <= max([p.was for p in after[:n - 1] if p.was is not None], default=0)) for n in new]
            if doubt := damage_doubts.of_plies(words, count, gone, [p.was for p in turned], before, facts(offer)):
                out.warnings.setdefault("plies", doubt)
        if out.reasons or out.ask:
            return len(after)
    elif args.get("plies"):
        words = ""
    counts = [Decimal(count), Decimal(len(after))]
    if count * len(after) and gone + new:
        counts += [Decimal(len(new)), Decimal(len(gone))]
    kinds = {json.dumps({k: v for k, v in p.items() if k not in ("angle_degrees", "thickness_mm")}, sort_keys=True) for p in plies}
    if len(kinds) > 1 or any("core" in p for p in plies):
        out.ask = "The wall's plies are not all of one material. What is its new layup, listed from side A, and of which material?"
        return len(after)
    base = json.loads(next(iter(kinds)))
    sizes = [float(p["thickness_mm"]) for p in plies]
    owned = {str(m.get("id")): str(m.get("name")) for m in offer.setup.get("materials") or [] if isinstance(m, dict)}

    def thick(what: str) -> tuple[Decimal | None, str]:
        if what not in items:
            return None, ""
        value = _measured(items[what], message, lengths, counts, True, out)
        if value is None:
            return None, ""
        _grown(items[what], Decimal(repr(sizes[0])), f"{part_stack._shown_mm(sizes[0])} mm", out)
        if value <= 0:
            out.reasons.append("a ply is thicker than 0 mm")
            return None, ""
        item = items[what]
        alone = len(item.worked.literals) == 1
        return value, (pp._measure_words(item.worked.literals[0].number, item.worked.literals[0].unit, pp.LENGTH_UNITS) if alone else f"{part_stack._shown_mm(float(value))} mm ({_pretty(item.working)})")

    def named(what: str) -> str | None:
        item = items.get(what)
        if item is None:
            return None
        ident = item.value
        if ident == pp.STATED:
            if stated is None:
                out.reasons.append("a material the message states by its constants needs a material step that states it, before this one")
            return ident
        if ident not in offer.materials:
            ident = next((i for i, m in offer.materials.items() if m["name"].lower() == ident.lower()), ident)
        if ident != base["material"]:
            why = pp._ply_material_reason(ident, offer, sentence)
            if why and not _named_in_parts(ident, base["material"], offer, sentence):
                out.reasons.append(why)
            elif why:
                out.warnings.setdefault(what, f"Your message does not write the material's name as the library does. This plan uses {offer.materials[ident]['name']}.")
        return ident

    size, size_words = thick("ply_thickness")
    material = named("material")
    put_size, put_words = thick("added_thickness")
    put = named("added_material")
    if out.reasons or out.ask:
        return len(after)
    swap = material is not None and material != base["material"]
    if swap and size is None:
        if part_stack.keeps_thickness(sentence) and len(set(sizes)) == 1:
            size, size_words = Decimal(repr(sizes[0])), f"{part_stack._shown_mm(sizes[0])} mm, as they were"
        else:
            ply = None if material == pp.STATED else offer.materials[material]["ply_mm"]
            if ply is None:
                name = f"the stated material, {stated['name']}" if material == pp.STATED else offer.materials[material]["name"]
                was = " and ".join(f"{part_stack._shown_mm(t)} mm" for t in sorted(set(sizes)))
                out.ask = (f"{'The sentence' if material == pp.STATED else 'The library'} gives no ply thickness for {name}. How thick is one ply of it, with its unit, or should the plies "
                           f"keep the \"same ply thickness\", {was}?")
                return len(after)
            size, size_words = Decimal(repr(ply)), f"{_written(Decimal(repr(ply)))} mm (the library's ply)"
    place = _at_one_place(after, new, gone, turned, count)
    if (put is not None and put != base["material"] or put_size is not None) and (place is None or swap):
        out.ask = "The added plies are of another kind than the rest. What is the whole new layup, ply by ply from side A, with each ply's material and thickness?"
        return len(after)
    if changed and place is not None:
        where, angles = place
        ply = put if put not in (None, base["material"]) else None
        if ply is not None and put_size is None:
            library = None if ply == pp.STATED else offer.materials[ply]["ply_mm"]
            if library is None:
                out.ask = "How thick is one ply of the added plies' material, with its unit?"
                return len(after)
            put_size, put_words = Decimal(repr(library)), f"{_written(Decimal(repr(library)))} mm (the library's ply)"
        typed = pp.Typed(walls=[wall], change={"action": "add_plies", "walls": [wall], "angles": angles, "place": where, "material": ply,
                                               "thickness_mm": None if put_size is None else float(put_size)},
                         said={"layup": words, "thickness": put_words, "own": True})
        out.typed.append(("add_plies", typed))
        changed = False
    if swap and not changed:
        typed = pp.Typed(walls=[wall])
        more, words_of = pp.library_ply(material, sentence, offer, strengths, typed)
        if typed.reasons or typed.ask is not None:
            out.reasons, out.ask = typed.reasons, typed.ask
            return len(after)
        typed.change = {"action": "change_material", "walls": [wall], "material": material, "thickness_mm": float(size), **more}
        typed.said = {"layup": "", "thickness": size_words, "own": True, "strengths": words_of}
        out.typed.append(("change_material", typed))
    elif changed or size is not None and any(abs(t - float(size)) > 1e-9 for t in sizes):
        typed = _laid(after, held, gone, new, turned, again, base, sizes, size, size_words, material if swap else None, owned, stated, sentence, offer, wall, strengths, words, out)
        if typed is None:
            return len(after)
        out.typed.append(("layup", typed))
    return len(after)


def _named_in_parts(ident: str, held: str, offer: pp.Offer, sentence: str) -> bool:
    """Whether the message names a library material in pieces ("keep the IM7 fibre but go to the BT250E-6 resin"): each part of its name is in the message, or is
    of the material the wall has, and one at least is in the message."""
    if ident not in offer.materials:
        return False
    def parts(name: str) -> set[str]:
        return {_squash(p) for p in re.split(r"\s*/\s*|\s+", name) if re.search(r"\d", p)}
    own, had = parts(offer.materials[ident]["name"]), parts(offer.materials.get(held, {}).get("name", ""))
    said = {p for p in own if p in _squash(sentence)}
    return bool(said - had) and own <= said | had


def _at_one_place(after: list[Ply], new: list[int], gone: list[int], turned: list[Ply], count: int) -> tuple[str, list[float]] | None:
    """Where plies only put in all go, as the setup's own change says it, and their angles from the face inward; None where it does not."""
    if not new or gone or turned or len(new) == len(after):
        return None
    lead = next(n for n, p in enumerate(after) if p.was is not None)
    tail = next(n for n, p in enumerate(reversed(after)) if p.was is not None)
    first, last = [p.angle for p in after[:lead]], [p.angle for p in after[len(after) - tail:]][::-1]
    if lead + tail == len(new):
        if first and last:
            return ("each_face", first) if first == last else None
        return ("side_a", first) if first else ("side_b", last)
    inside = [n for n in new]
    if lead or tail or count % 2 or inside != list(range(count // 2 + 1, count // 2 + 1 + len(new))):
        return None
    return "middle", [after[n - 1].angle for n in inside]


_REORDER = re.compile(r"\b(?:swap\w*|exchang\w*|interchang\w*|switch\w*|trad(?:e|ed|es|ing)|revers\w*|flip\w*|mirror\w*|invert\w*|upside|reorder\w*|re-?arrang\w*|order|places?|positions?|mov(?:e|ed|es|ing)|turned\s+(?:over|around|round))\b")


def _reordered(words: str, moved: list[Ply], count: int, out: Form) -> None:
    """Plies of the wall in another order: the message says so, and each number of its words is a ply that moves or how many do."""
    text = size_changes.in_digits(_plain(decimal_points(words)))
    if not _REORDER.search(text):
        out.warnings.setdefault("plies", f"This plan puts {_numbers([p.was for p in moved])} in another order. Your message may not ask for that.")
    places = [p.was for p in moved]
    run = max(places) - min(places) + 1
    known = {*places, len(moved), count, count // 2, run, 1, 2, *(n for n in range(1, count + 1) if places == [*range(1, n + 1), *range(count - n + 1, count + 1)])}
    numbers = [Decimal(m["n"]) for m in _WRITTEN.finditer(text)] + [_COUNTS[w] for w in re.findall(r"[a-z]+", text) if w in _COUNTS]
    left = [n for n in numbers if n not in known and float(n) not in {abs(p.angle) for p in moved}]
    if left:
        out.reasons.append(f"the message gives {_written(left[0])} for the plies, and nothing in the list answers for it ({len(moved)} changed places): list the plies again")
        out.asking = _WHICH_PLIES
        return
    out.used += numbers


def _ply_words(words: str, after: list[Ply], held: list[float], gone: list[int], new: list[int], turned: list[Ply], again: bool, sentence: str, message: Message, out: Form) -> None:
    """The numbers of the plies' words, each answered for by the list: an angle, a count or a place in the stack. A layup between brackets is
    read by code too, and must be the list's."""
    text = size_changes.in_digits(_A_MATERIAL.sub(" ", _plain(decimal_points(words))))
    whole = _plain(decimal_points(sentence))
    brackets = [m.group(0) for m in LAYUP_WRITTEN.finditer(text)]
    if again and len(brackets) == 1:
        read = pp.read_layup(brackets[0])
        if read is not None and [p.angle for p in after] != read:
            out.reasons.append(f"the message writes the layup {brackets[0]}, {len(read)} plies, and the list is not that: write each of its plies out as new, from side A")
            return
    rest = LAYUP_WRITTEN.sub(" ", text)
    put, out_of = [after[n - 1].angle for n in new], [held[n - 1] for n in gone]
    angles = {abs(a) for a in (*put, *out_of, *(p.angle for p in turned), *(held[p.was - 1] for p in turned))}
    lead = next((n for n, p in enumerate(after) if p.was is not None), 0)
    tail = next((n for n, p in enumerate(reversed(after)) if p.was is not None), 0)
    runs = {len(new) - lead - tail if len(new) > lead + tail else 0, lead, tail}
    explained = {float(v) for v in (len(new), len(gone), len(turned), len(after), len(held), *runs, *gone, *(p.was for p in turned), *new, len(new) // 2 if len(new) % 2 == 0 else 0,
                                    len(gone) // 2 if len(gone) % 2 == 0 else 0, len(turned) // 2 if len(turned) % 2 == 0 else 0, len(angles), 1)}
    for start in new:  # the ply before or after which one is put in
        near = [after[n - 1].was for n in (start - 1, start + 1) if 1 <= n <= len(after) and after[n - 1].was is not None]
        explained |= {float(n) for n in near}
    if again:
        stack = [p.angle for p in after]
        explained |= {float(stack.count(a)) for a in stack} | {float(n) for n in _run_lengths(stack)} | {float(len(stack) // 2)}
    explained |= {float(sum(1 for a in put if a == b)) for b in put} | {float(sum(1 for a in out_of if a == b)) for b in out_of}
    measured = {m.start("n") for m in _WRITTEN.finditer(rest) if m["u"]}
    numbers = [Decimal(m["n"]) for m in _WRITTEN.finditer(rest) if m.start("n") not in measured]
    numbers += [_COUNTS[w] for w in re.findall(r"[a-z]+", rest) if w in _COUNTS]
    left = [n for n in numbers if float(n) not in explained and float(n) not in angles]
    if left:
        did = [f"{len(gone)} taken out"] * bool(gone) + [f"{len(new)} put in"] * bool(new) + [f"{len(turned)} turned"] * bool(turned)
        out.reasons.append(f"the message gives {_written(left[0])} for the plies, and nothing in the list answers for it ({', '.join(did)}): list the plies again")
        out.asking = _WHICH_PLIES
        return
    each = next((m for m in _EACH_FACE.finditer(rest) if new and not again), None)
    if each is not None:
        clause = re.split(r"[,;:]|\.(?!\d)|\band\b", rest[:each.start()])[-1]
        said = [_COUNTS[w] if w in _COUNTS else Decimal(w) for w in re.findall(rf"(?<![\w.]){_N}(?![\w.])|[a-z]+", clause) if w in _COUNTS or w[0].isdigit() and float(w) not in angles]
        said = [n for n in said if n not in (len(held), len(after))]  # "the 16 with [45/-45] on each face": how many there are
        if said and not (said[0] == lead == tail):
            out.reasons.append(f"the message puts {_written(said[0])} on each face, and the list puts {lead} on side A's face and {tail} on side B's")
            return
    if _no_angle(new, turned, numbers, brackets, angles, whole):
        out.ask = f"At what angle {'is the new ply' if len(new) == 1 else 'are the new plies'} laid, in degrees from the wall's 0 degree direction?"
        return
    given = {abs(float(n)) for n in numbers} | {abs(a) for b in brackets for a in (pp.read_layup(b) or [])}
    made_up = [a for a in (*put, *(p.angle for p in turned)) if abs(a) not in given]
    if made_up and any(0 < g <= 90 and g not in explained - {float(a) for a in angles} or g == 0 for g in given) and not set(map(abs, made_up)) <= set(map(abs, held)):
        out.reasons.append(f"the message writes no ply at {_angle(made_up[0])} degrees")
        return
    out.used += numbers
    if again or PLACED.search(whole):
        return
    if new and not gone and not turned:
        out.ask = (f"To add the {pp._listed(list(dict.fromkeys(_angle(a) for a in put)))} degree plies I need to know where they go: one on each face, on side A's face, on side B's face, or in the middle. "
                   "Which is it?")
    for chosen, did in ((gone, "comes out"), ([p.was for p in turned], "is turned")):
        some = {a: [n for n in range(1, len(held) + 1) if held[n - 1] == a] for a in {held[n - 1] for n in chosen}}
        loose = next((a for a, all_of in sorted(some.items()) if not set(all_of) <= set(chosen)), None)
        if loose is not None and out.ask is None and not _some_of(size_changes.in_digits(whole)):
            out.warnings.setdefault("plies", f"The wall's plies at {_angle(loose)} degrees are {_numbers(some[loose])} from side A. This plan changes {_numbers([n for n in some[loose] if n in chosen])}.")
        elif loose is not None and out.ask is None:
            out.ask = f"The wall's plies at {_angle(loose)} degrees are {_numbers(some[loose])} from side A. Which of them {did}?"


def _some_of(text: str) -> bool:
    """Whether the words say how many plies and not which: "one of the 0s", "two 90s", "a 45". "The inner 0s" says which, in words code may not know."""
    count = rf"(?:\d+|an?|some|a\s+few|a\s+couple|half|any|{'|'.join(size_changes._WORDS)})"
    return re.search(rf"\b{count}\s+(?:\w+\s+)?of\b|(?<!the )(?<!these )(?<!those )\b{count}\s+(?:more\s+|[-+])?(?:\d+|pl(?:y|ies)|layers?)\b", text) is not None


def _no_angle(new: list[int], turned: list[Ply], numbers: list[Decimal], brackets: list[str], angles: set[float], whole: str) -> bool:
    """Whether plies are put in or turned and the message writes no angle for any, nor words that give it by the plies there are."""
    return bool(new or turned) and not brackets and not _ALIKE.search(whole) and not any(float(n) in angles for n in numbers)


def _left_out(items: dict[str, Item], plies: bool, sentence: str, of_plies: str, out: Form) -> None:
    """What the message says has changed and the form does not hold: told to the model once, then asked. The words are looked for only to
    doubt the form, never to read a value."""
    text = dp.OTHER_MOVED.sub(" ", _plain(sentence))
    if of_plies and _REORDER.search(_plain(of_plies)):  # plies that change places are moved, not the damage
        text = text.replace(_plain(of_plies), " ")
    if {"damage_depth", "damage_width"} & set(items):  # "one ply further down", "3 mm further out": how deep or how wide, which the form has; an amount it leaves out is asked
        text = re.sub(r"\b(?:further|farther)\s+(?:down|in|into|out|through)\b", " ", text)
    for what, words, given in (("damage_x", _ELSEWHERE, any(w in items for w in PLACE)),
                               ("damage_width", dp.CHANGED_WIDTH, plies or any(w in items for w in ("damage_width", "patch_width", "patch", *PLACE))),
                               ("damage_depth", dp.CHANGED_DEPTH, plies or "damage_depth" in items)):
        found = None if given else words.search(text)
        if found is not None and what in PLACE and (plies or items):  # "the pair nearer the middle" is of the plies
            out.warnings.setdefault(what, f"Your message says \"{found.group(0).strip()}\". This plan leaves the damage's middle where it was.")
        elif found is not None:
            out.reasons.append(f"the message says {shown(found.group(0), 'words')}, and the form gives no new {'place' if what in PLACE else 'width' if what == 'damage_width' else 'depth'}")
            out.asking = _ASK_FOR[what]
            return


def _run_lengths(stack: list[float]) -> list[int]:
    runs, last = [], None
    for angle in stack:
        if angle == last:
            runs[-1] += 1
        else:
            runs.append(1)
        last = angle
    return runs


def _laid(after: list[Ply], held: list[float], gone: list[int], new: list[int], turned: list[Ply], again: bool, base: dict[str, Any], sizes: list[float], size: Decimal | None, size_words: str,
          material: str | None, owned: dict[str, str], stated: dict[str, Any] | None, sentence: str, offer: pp.Offer, wall: str, strengths: bool, words: str, out: Form) -> pp.Typed | None:
    """The changed stack as one new layup of the wall, each ply kept with the thickness it had, and its line."""
    usual = max(set(sizes), key=sizes.count)
    each = [float(size) if size is not None else sizes[p.was - 1] if p.was is not None else usual for p in after]
    region = next(r for r in offer.setup["regions"] if wall in (r.get("walls") or []))
    ident = material or base["material"]
    typed = pp.Typed(walls=[wall])
    more: dict[str, Any] = {}
    words_of = ""
    if material is not None:
        more, words_of = pp.library_ply(material, sentence, offer, strengths, typed)
        if typed.reasons or typed.ask is not None:
            out.reasons, out.ask = typed.reasons, typed.ask
            return None
    typed.change = {"action": "layup", "material": pp.STATED if ident in owned else ident, "thickness_mm": each[0], "angles": [p.angle for p in after],
                    "regions": [{"walls": [wall], "zero_degrees": list(region["zero_degrees"])}], **({"thicknesses_mm": each} if len(set(each)) > 1 else {}),
                    **({"dataset": base["dataset"]} if material is None and base.get("dataset") is not None else {}), **more}
    said = f"{part_stack._shown_mm(each[0])} mm" if len(set(each)) == 1 else "the thickness each has"
    typed.said = {"layup": words, "thickness": size_words or said, "own": True}
    name = (stated or {}).get("name") if ident == pp.STATED else owned.get(ident) or (offer.materials.get(ident) or {}).get("name") or ident
    did = []
    if again:
        did.append("a whole new layup in place of the one it had")
    else:
        if gone:
            did.append(f"{_numbers(gone)} taken out ({pp._listed(list(dict.fromkeys(_angle(held[n - 1]) for n in gone)))} degrees)")
        if turned:
            did.append("; ".join(f"ply {p.was} turned from {_angle(held[p.was - 1])} to {_angle(p.angle)}" for p in turned) if len(turned) < 5 else
                       f"{_numbers([p.was for p in turned])} turned to {pp._listed(list(dict.fromkeys(_angle(p.angle) for p in turned)))} degrees")
        if new:
            did.append("; ".join(f"a ply at {_angle(after[n - 1].angle)} put in as ply {n}" for n in new) if len(new) < 5 else
                       f"{len(new)} plies put in as {_numbers(new)}, at {pp._listed(list(dict.fromkeys(_angle(after[n - 1].angle) for n in new)))} degrees")
    if size is not None and not did:
        did.append("their angles kept")
    old, now = ([{"angle_degrees": a} for a in angles] for angles in (held, [p.angle for p in after]))
    typed.line = (f"Change the plies of {pp._walls_words([wall], sentence, offer)}: {'; '.join(did)}. {len(held)} plies {'become ' + str(len(after)) if len(after) != len(held) else 'stay ' + str(len(held))}, "
                  f"{part_stack.stack_words(old)} becomes {part_stack.stack_words(now)} from side A, {name} plies of {size_words or said}{' as they were' if size is None else f'; they were {part_stack._shown_mm(usual)} mm'}"
                  f"{'; ' + words_of if words_of else ''}. {part_stack._shown_mm(sum(sizes))} mm thick before and {part_stack._shown_mm(sum(each))} mm now")
    depth = offer.damaged["damage"]["depth"]
    if isinstance(depth, dict) and len(after) != len(held) and wall == offer.damaged["damage"]["wall"]:
        typed.said["deep"] = depth
    return typed


# ------------------------------------------------------------------------------------------------- the whole form
def _whose(items: dict[str, Item], sentence: str, offer: pp.Offer, read: dp.DamageRead) -> None:
    """A width whose words may be the damage's or the patch's: "make it 40 mm across" names neither, and the part has both."""
    text = _plain(sentence)
    if not offer.damaged["repaired"] or any(items[w].worked is None for w in ("damage_width", "patch_width") if w in items) or ("damage_width" in items) == ("patch_width" in items):
        return
    what = "damage_width" if "damage_width" in items else "patch_width"
    own, other = (dp.THE_DAMAGE, dp.THE_PATCH) if what == "damage_width" else (dp.THE_PATCH, dp.THE_DAMAGE)
    alone = not own.search(text)
    was = offer.damaged["damage"]["diameter_mm"] if what == "damage_width" else offer.damaged["patch"].get("across_mm")
    named = was is not None and _from_the_old(items[what], Decimal(repr(was)))
    if what == "damage_width" and (_FOUND.search(text) or _BAD_SPOT.search(text) and not other.search(text)):
        return
    if alone and not named and not ({"damage_depth", "damage_side", *PLACE} & set(items) if what == "damage_width" else {"steps", "step_length", "adhesive"} & set(items)):
        message = read_message(sentence)
        written = [float(m.mm) for m in message.measured if m.unit != "%"] + [float(n) for n in message.bare if not re.search(rf"(?<![\d.]){n}[\s-]*(?:pl(?:y|ies)|layers?|steps?)\b", message.text)]
        if was is not None and any(abs(size - float(was)) <= 0.005 * float(was) for size in written):
            return
        read.whose = (f"{items[what].value} {items[what].unit}".strip(), *dp._widths(offer.damaged))
        read.asks.append("whose")


def read(args: dict[str, Any], sentence: str, offer: pp.Offer, stated: dict[str, Any] | None = None, runs: bool = True) -> Form:
    """The form held to the message and the part. `runs`: whether the plan works the damaged part again; else only its plies change."""
    out = _read(args, sentence, offer, stated, runs)
    if out.reasons and out.asking is None:  # the one point that failed, asked where a second try fails too
        what = next((w for w in WHAT if any(NAMES[w] in reason or re.search(rf"\b{w}\b", reason) for reason in out.reasons)), None)
        held = facts(offer)
        now = {"damage_width": held.get("damage_width"), "damage_depth": held.get("damage_depth"),
               **{key: held["patch"].get(PATCH[key]) for key in PATCH if isinstance(held.get("patch"), dict)}}.get(what)
        out.asking = (_ASK_FOR["damage_x"] if what in PLACE else _ASK_FOR.get(what) or (None if what is None else f"What is {NAMES[what]} now{f' (it was {now})' if now else ''}? Give the new value itself."))
        if out.asking is None:
            out.asking = _WHICH_PLIES if args.get("plies") else "What has changed on the damaged part? Give each new value itself, with its unit."
    return out


def _read(args: dict[str, Any], sentence: str, offer: pp.Offer, stated: dict[str, Any] | None, runs: bool) -> Form:
    out = Form()
    held = offer.damaged["damage"]
    named = args.get("walls")
    if named not in (None, [], [held["wall"]], ["all"]) or held["wall"] not in offer.walls:
        out.reasons.append(f"the damage shown is in {held['wall']}, and this step changes that wall alone: another wall's plies are a step of their own")
        return out
    wall = offer.walls[held["wall"]]
    items = _items(args.get("changes"), sentence, out)
    if out.reasons:
        return out
    if not runs and (stray := [w for w in items if w in OF_DAMAGE]):
        out.reasons.append(f"this plan changes the plies alone, and does not take {NAMES[stray[0]]}")
        return out
    message = read_message(sentence)
    known = facts(offer)
    lengths = _held_lengths(offer, known)
    count = _plies(args, items, message, lengths, sentence, offer, wall.id, stated, runs, out)
    if not runs or out.reasons or out.ask:
        return out
    depth, patch = held["depth"], offer.damaged["patch"]
    counts = [Decimal(n) for n in {count, known["ply_count"], *([depth["plies"]] if isinstance(depth, dict) and depth.get("plies") else []), *(patch[k] for k in ("steps", "plies_per_step") if patch.get(k))}]
    read_ = dp.DamageRead(wall=wall.id, at=[float(v) for v in held["at_mm"]], diameter=Decimal(repr(float(held["diameter_mm"]))), kept=True)
    read_.at_words, read_.diameter_words = f"at {dp._point_words(read_.at)}", f"{pp._mm(float(held['diameter_mm']))} mm"
    width = items.get("damage_width")
    if width is not None:
        if dp.AREA.search(_plain(width.words)):
            read_.asks.append("damage")  # so much area is no width
        else:
            was = Decimal(repr(float(held["diameter_mm"])))
            value = _measured(width, message, lengths, counts, True, out)
            if value is not None:
                _grown(width, was, f"{pp._mm(float(was))} mm", out)
                if value <= 0:
                    read_.asks.append("damage")
                read_.diameter, read_.diameter_words = value, _said(value, width, was)
    if any(what in items for what in PLACE):
        _place(items, message, lengths, counts, offer, wall, read_, out)
    _depth(items, message, lengths, counts, offer, wall, count, read_, out)
    _patch(items, message, lengths, counts, sentence, offer, read_, out)
    if not out.reasons and not out.ask:
        _whose(items, sentence, offer, read_)
        side = depth.get("from") or "side_a" if isinstance(depth, dict) else "side_a"
        ask = damage_doubts.of(items, read_, message, sentence, known, (float(held["diameter_mm"]), [float(v) for v in held["at_mm"]], side, {"plies": depth["plies"]} if isinstance(depth, dict) and depth.get("plies") else depth), bool(out.typed), out.warnings)
        out.ask = ask if not read_.asks else None
        _left_out(items, bool(out.typed), sentence, str(args.get("plies_words") or "") if out.typed else "", out)
    read_.used = out.used
    out.damage = read_
    for tool, typed in out.typed:
        deep = typed.said.pop("deep", None)
        if tool == "layup" and deep is not None and "damage_depth" not in items:
            typed.line += f". The damage stays {deep['plies']} {'ply' if deep['plies'] == 1 else 'plies'} deep from side {(deep.get('from') or 'side_a')[-1].upper()}. Say its depth if that is not so"
    return out
