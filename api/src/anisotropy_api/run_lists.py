"""What a run really uses, said on every plan's card before the engineer approves it (ADR-0251). Two lists, both made by code:

- `also_uses`: what the run takes that the sentence did not say, each with how it got there (`HOW`): kept from before, an example's,
  a default standing in for words the plan did not follow, a place the sentence points at and does not name (`pointed_at`), the library's, or a standard setting.
  Each page's own module lists these from the setup it sends; the last two kinds are folded under one line on the card.
- `not_used`: what the sentence says that the run does not hold, in the engineer's own words. `not_used` here makes it for every page.

The lists read three things only: the sentence, the plan's kept steps and the values the run is sent. No model is asked, nothing in
the plan is changed, asked or refused on them.

`not_used` names two things and nothing else (ADR-0251 amendment 1), each only when the run holds nothing equal to it:

- *A value with a number.* The run holds what a step's line (written by code) and its change state, what the run itself is sent (its sweep,
  its patch, its design), the part's own lengths and what the card's other list says it takes; never a quote and never the question an answer
  step carries, since those only repeat the sentence. A number is compared in its own quantity after its unit is converted: 82 °C is never held
  by a length of 82 mm, nor by -82 °C. A number with no unit is held inside the quote of the step that took it, or where the words beside
  it are the run's own.
- *A named choice* (`CHOICES`): a material, a layup, a load kind, an end condition, a test condition, a failure criterion or a kind of analysis.

Every other word is left out, so the list can miss a condition written without a number. It can also miss a number the run holds for something
else ("a 2 mm gap" where a wall is 2 mm thick); only a factor and an element size are held by their own name alone. The card says so under the list.
What the sentence itself sets aside ("8 steps instead of 12", "not 6 mm") is not listed, and what the plan lists as not read is on the card already."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable

from . import account
from .planner import decimal_points
from .proposals import _plain, unit_named

HOW = ("kept", "example", "stand-in", "place", "library", "standard")
FOLDED = ("library", "standard")  # one line on the card, opened by the engineer; every other kind always shows

_WORD = re.compile(r"[a-zµμ°][a-z0-9µμ°'’-]*|%")
_LISTED = re.compile(r"\s*(?:,\s*(?:and|or)?|x|×|by|and|or|to|-)\s*-?")
_CLOSED = re.compile(r"\)\s*(mm|cm|m|in)\b")  # a point's unit after its bracket: "(8, 10, -0.4) in"
# a place written by its axis: "x = 200" is a length with no unit
_AXIS = re.compile(r"\b[xyz]\s*(?:=|at)\s*-?\s*$")
# the words that join others and say nothing of the part: articles, pronouns, conjunctions, prepositions, the auxiliary verbs, and the
# words of asking. A closed class of English, not a list of engineering words.
_JOINS = frozenset("""a an the that this these those it its it's i i'm i'd i've me my we we'd our us you your they them their he she his her here there
and or nor but so then than as if when while also too both either each every all any some such only just first next now after before again finally thought
of in on at to from by with within into onto over under for per about between along across around up down off out through via without
is are was were be been being am do does did done doing has have had having can could will would shall should may might must let lets let's
theres there's whats what's try go goes going went gone gave given instead rather other else yet still near don't doesn't isn't won't can't
please thanks thank hi hello hey ok okay yes no not want need like know tell give show see get find say make take put use using work run go help report calculate compute determine estimate check list
what which who how much many where why whether""".split())
# a number the sentence itself sets aside
_SET_ASIDE = re.compile(r"\b(?:instead of|rather than|not|and not)\s+(?:the\s+)?$")
_CHANGED_FROM = re.compile(r"\bfrom\s+(?:the\s+)?$")
_NOTHING_ELSE = re.compile(r"\bnothing else\b[^.,;:!?]*")  # what the sentence says is not there, a run holds none of
_BREAK = re.compile(r"[.;:!?](?=\s|$)|,(?=\s)|\n|\s[-(]\s?|[()]")
_STEM = re.compile(r"(?:ies|es|s|ing|ed|ly)$")
_WOVEN_PAIR = re.compile(r"(?<![\w./])\d+/-?\d+(?![\w./])")  # a woven ply's warp and fill, "0/90": read as a layup, never as two numbers
_NAMES_NEXT = frozenset("a an the this that these those it its".split())  # after a verb ("500 N pushes the middle"), never after the noun of a number
# the word after a length that says which way it runs
_WAY = re.compile(r"\s+(?:long|wide|thick|deep|high|tall|across|apart|past|radius|diameter|in\s+total)\b(?:\s+in\s+total\b)?")
# what a line written by code says the run leaves out ("no buckling, large displacement or mesh study"): not a word of what it does
_DENIED = re.compile(r"\b(?:no|not|never|without|neither)\b(?:(?![.;:](?:\s|$)|,\s(?:so|each|with|and the)\b).)*")
# a small count written as a word, which a line writes in figures ("four plies"); "one" is a pronoun as often, so it is left out
_COUNTED = {word: Decimal(n) for n, word in enumerate("two three four five six seven eight nine ten eleven twelve".split(), 2)}
# the words that say which size of the part a length is ("its 80 mm ends", "through its 18 mm holes")
_SIZES = "edge edges end ends side sides wall walls hole holes face faces corner rim long wide deep high across apart length width diameter radius"

_OPENS = re.compile(r"\b(?:an?|the|this|that|these|those|its|our|my|your|their|each|every|another|one)\s+$")  # what opens a noun and its adjectives
_HOW = re.compile(r"\b\w{3,}ly\b(?<!only)(?<!apply)(?<!supply)(?<!assembly)")  # how a thing is done ("pulled cyclically"): never the name of a number
_VERB = re.compile(r"[^su]s$")  # by its ending: "acts", "hangs", never "wet", "porous" or "glass"
_ARTICLE = re.compile(r"\b(?:an?|the)\s+$")
_WHICH = frozenset("outer inner upper lower top bottom left right first second last other same new full whole total single further additional extra remaining only".split())

# The quantities a number is compared in, each unit by its size in the quantity's own base unit. Two units of one quantity are one value
# ("3 in-lb" is the line's "3 lbf·in", "4 N/mm" its "4 N per mm of width"); a number of one quantity is never one of another.
_TABLES = account._QUANTITIES
_LENGTHS = {**account.LENGTH_MM, "ft": Decimal("304.8"), "mil": Decimal("0.0254"), "um": Decimal("0.001")}
_LENGTH_NAMES = {"ft": "ft", "foot": "ft", "feet": "ft", "mil": "mil", "mils": "mil", "thou": "mil", "um": "um", "µm": "um", "μm": "um",
                 "micron": "um", "microns": "um"}
_TOKEN = r"(?:[a-zµμ]+(?![a-z])\.?(?=\s|$|[^\w.])|[a-zµμ]+(?![a-zµμ])|\")"
_SIGN = re.compile(r"(?:^|[\s(=])([-+]|±\s?)$")
_UNIT = re.compile(rf"\s*-?\s*({_TOKEN})(?:(\s+per\s+|\s*/\s*|\s*[·*-]\s*|\s)({_TOKEN})(\^?[23]|[²³])?)?")
_PER_WIDTH = re.compile(rf"\s*(?:/|per\b)\s*({_TOKEN})(?!\s*\^?[23²³])")
_TEMPERATURE = re.compile(r"\s*-?\s*(?:(?:°|º|deg(?:rees?)?\.?)\s*([cfk])\b(?!\s*[/-])|(celsius|fahrenheit|kelvin|c|k)\b(?!\s*[/-]))")
_ANGLE = re.compile(r"\s*-?\s*(?:°|º|deg(?:rees?)?\b\.?)")
_JOULES = {"j": Decimal("0.001"), "kj": Decimal(1), "mj": Decimal(1000)}  # an energy over a square metre is a force per length: 1 kJ/m² is 1 N/mm
_TIMES = frozenset("s sec second min minute h hr hour day year cycle".split())
_NEWTON_METRES = {"nm": Decimal(1000), "knm": Decimal(1000000), "nmm": Decimal(1)}
# the unit a list's heading gives every number after it: "Strengths in MPa: 1080 fibre tension, 640 fibre compression"
_HEADED = re.compile(r"\bin\s+([^\s:;,]+(?:\s?/\s?[a-z]+\d?)?)\s*:(?:(?![.;:](?:\s|$)).)*$")
# after "in", which then is the word and no inch: "10 in all", "71 in-plane shear"
_ALONE = re.compile(r"\s+(?:the|a|an|its|this|that|each|every|all|total|front|series|parallel|order)\b|-(?!lb|pound|kip|thick|wide|long|deep|dia)[a-z]")


@dataclass(frozen=True)
class Value:
    """A number with the quantity it is of: its size in the quantity's base unit and the quantity's name, or as written and the noun or
    unit after it (`of` None when nothing names it). `written` is the number as the text has it, whatever its unit."""

    size: Decimal
    of: str | None
    written: Decimal | None = None

    def same(self, other: "Value", near: Decimal = account._SAME) -> bool:
        return _near(self.size, other.size, near)

    def is_one(self, other: "Value", near: Decimal) -> bool:
        """The same amount of the same named quantity."""
        return self.of is not None and self.of == other.of and self.same(other, near)


def _near(a: Decimal, b: Decimal, near: Decimal = account._SAME) -> bool:
    return abs(a - b) <= near * max(abs(a), abs(b))


@dataclass
class _Number:
    start: int
    end: int  # with its unit
    reach: int  # with the noun it counts, or the word that says which way a length runs ("12.5 mm long")
    value: Value
    about: bool
    others: tuple[Value, ...] = ()  # what else it may be: a place written by its axis ("at x = 200 in lbf"), a mass written in grams


def _stem(word: str) -> str:
    word = word.strip("'’-")
    word = re.sub(r"['’]s$", "", word)
    if len(word) > 4 and word.endswith(("ies", "ied")):
        word = word[:-3] + "y"  # "plies" is "ply" and "applied" is "apply"
    cut = _STEM.sub("", word) if len(word) > 4 else word
    return cut.rstrip("e")[:7] if len(cut) > 3 else cut


def _stems(texts: Iterable[str]) -> set[str]:
    return {_stem(piece) for text in texts if text for word in _WORD.findall(_plain(text)) for piece in [word, *word.split("-")] if piece}


def _affirmed(line: str) -> str:
    """A line written by code without what it says the run leaves out, so that "no buckling" never answers for a buckling asked."""
    return _DENIED.sub(" ", _plain(line))


def _one_unit(token: str) -> tuple[str, Decimal] | None:
    """A unit of one word as its quantity and its size in that quantity's base unit."""
    token = token.strip(". ")
    if token in _LENGTH_NAMES:
        return "mm", _LENGTHS[_LENGTH_NAMES[token]]
    named = unit_named(token)
    if named is None:
        return None
    table = next((t for t in _TABLES if named in t), None)
    return (next(iter(table)), table[named]) if table is not None else (named, Decimal(1))


def _unit_at(said: str, at: int) -> tuple[str, Decimal, int] | None:
    """The unit written just after a number: its quantity, its size in that quantity's base unit, and where it ends."""
    if said.startswith("%", at) or said.startswith(" %", at):
        return "%", Decimal(1), said.index("%", at) + 1
    if warm := _TEMPERATURE.match(said, at):
        return "deg" + (warm.group(1) or warm.group(2))[0].upper(), Decimal(1), warm.end()
    if turned := _ANGLE.match(said, at):
        return "deg", Decimal(1), turned.end()
    found = _UNIT.match(said, at)
    if found is None:
        return None
    first, join, second, power = found.groups()
    one, two = _one_unit(first), _one_unit(second) if second else None
    over = join is not None and ("/" in join or "per" in join)
    if over and first in _JOULES and second == "m" and power in ("2", "^2", "²"):
        return "N/mm", _JOULES[first], found.end()
    moment = None
    if first in _NEWTON_METRES:
        moment = _NEWTON_METRES[first], found.end(1)
    elif one and two and not over and not power and {one[0], two[0]} == {"N", "mm"} and (
            join.strip() or one[0] == "mm" and first != "m" or second in ("m", "mm", "cm")):
        moment = one[1] * two[1], found.end()
    if moment is not None:
        wide = _PER_WIDTH.match(said, moment[1])
        width = _one_unit(wide.group(1)) if wide else None
        return ("N*mm/mm", moment[0] / width[1], wide.end()) if width and width[0] == "mm" else ("N*mm", *moment)
    if over and one and two and two[0] == "mm" and one[0] == "N" and power in (None, "2", "^2", "²"):
        return ("N/mm", one[1] / two[1], found.end()) if power is None else ("Pa", one[1] / two[1]**2 * 10**6, found.end())
    if over and second and not power and unit_named(f"{first}/{second}"):
        return unit_named(f"{first}/{second}"), Decimal(1), found.end()
    if over and second and power and "/" in join:  # a density, an acceleration: compared as written
        return re.sub(r"[\s^]", "", found.group()).replace("²", "2").replace("³", "3"), Decimal(1), found.end()
    if over and one and second.strip(". ") in _TIMES and not power:  # a rate is no length and no load: "2 mm/min"
        return f"{one[0]}/{second.strip(". ")}", one[1], found.end()
    if one is None and first in ("kg", "g"):
        return first, Decimal(1), found.end(1)
    if one is None or first == "in" and _ALONE.match(said, found.end(1)):
        return None
    return one[0], one[1], found.end(1)


_DEGREES = {"degC": (Decimal(1), Decimal(0)), "degF": (Decimal(5) / 9, Decimal(-160) / 9), "degK": (Decimal(1), Decimal("-273.15"))}
_BY_DEGREES = re.compile(r"\b(?:by|through|(?:change|difference|drop|rise|fall|delta)\s+(?:of|is|=)|Δt\s*(?:of|is|=)?|δt\s*(?:of|is|=)?)\s+(?:about\s+)?[-+±]?\s?$")


def _temperatures(number: Decimal, scale: str, said: str, at: int) -> list[Value]:
    """A temperature in °C with its sign, and as a change of temperature where the words before it say one ("cooled by 180 °F")."""
    size, zero = _DEGREES[scale]
    sign = _SIGN.search(said, 0, at)
    signed = -number if sign and sign.group(1) == "-" else number
    out = [Value(signed * size + zero, "degC", signed)]
    if _BY_DEGREES.search(said[:at]):
        out += [Value(way * number * size, "degC", number) for way in (1, -1)]
    return out


def _numbers(said: str, skip: Iterable[tuple[int, int]] = (), markers: Iterable[int] = ()) -> list[_Number]:
    """Every number a plain text writes, with its quantity; a list's or a size's numbers take the unit after its last ("1, 2 and 5 kN"),
    and a list under a heading that gives its unit takes that one ("Strengths in MPa: 1080 fibre tension")."""
    markers = set(markers)
    skip = list(skip)
    found = [m for m in account._NUMBER.finditer(said) if m.start() not in markers and not any(a <= m.start() and m.end() <= b for a, b in skip)]
    out: list[_Number] = []
    later: tuple[tuple[str, Decimal] | None, str | None] = (None, None)
    for index in range(len(found) - 1, -1, -1):
        m = found[index]
        following = found[index + 1] if index + 1 < len(found) else None
        end = reach = m.end()
        axis = _AXIS.search(said, 0, m.start()) is not None
        unit: tuple[str, Decimal] | None = None
        noun = None
        if following is not None and _LISTED.fullmatch(said, m.end(), following.start()):
            unit, noun = later
        elif at := _unit_at(said, m.end()):
            unit, end = at[:2], at[2] - (said[at[2] - 1] == ".")  # the stop of a sentence is no part of its last unit
        elif (after := re.compile(r"\s*-?\s*([a-zµμ]+)").match(said, m.end())) and after.group(1) not in _JOINS:
            noun, reach = after.group(1), after.end()
        elif closed := _CLOSED.match(said, m.end()):
            unit = _one_unit(closed.group(1))
        if unit is None and (headed := _HEADED.search(said, 0, m.start())) and (at := _unit_at(said, headed.start(1))):
            unit = at[:2]
        if unit is None and axis:
            unit = "mm", Decimal(1)
        later = (unit, noun)
        try:
            number = abs(Decimal(m.group()))
        except InvalidOperation:
            continue
        if unit and unit[0] in _DEGREES:
            warm, *others = _temperatures(number, unit[0], said, m.start())
            out.append(_Number(m.start(), end, max(end, reach), warm, account._ABOUT.search(said[:m.start()]) is not None, tuple(others)))
            continue
        reach = max(end, reach)
        if unit and unit[0] == "mm" and (after := _WAY.match(said, end)):
            reach = after.end()
        value = Value(number * unit[1], unit[0], number) if unit else Value(number, None if noun is None else _stem(noun), number)
        others = [Value(number, "mm", number)] if axis else []
        others += [Value(number / 1000, "kg", number)] if value.of == "g" else []
        out.append(_Number(m.start(), end, reach, value, account._ABOUT.search(said[:m.start()]) is not None, tuple(others)))
    return out[::-1]


_KEYED = re.compile(r"_(mm|cm|m|kn|n|kpa|mpa|gpa|pa|n_mm|kg|g|kj_m2|degrees)$")
_KEY_UNITS = {"n_mm": ("N*mm", Decimal(1)), "kj_m2": ("N/mm", Decimal(1)), "kg": ("kg", Decimal(1)), "g": ("g", Decimal(1)), "degrees": ("deg", Decimal(1))}


_REPEATS = re.compile(r"(?<=\])\d+s\b")  # how often a layup is laid, "[0/90]2s": never two seconds


def values_of(sent: Any, key: str = "") -> list[Value]:
    """Every number in what a run is sent, whatever its shape: in text as it reads, and under a key with the key's unit (`thickness_mm`),
    which a table's own key gives what it holds (`strengths_MPa`)."""
    if isinstance(sent, dict):
        return [v for name, inner in sent.items() for v in values_of(inner, str(name) if _KEYED.search(str(name).lower()) or not _KEYED.search(key.lower())
                                                                     else key)]
    if isinstance(sent, (list, tuple)):
        return [v for inner in sent for v in values_of(inner, key)]
    if isinstance(sent, str):
        text = _plain(sent)
        return [n.value for n in _numbers(text, [m.span() for m in _REPEATS.finditer(text)])]
    if isinstance(sent, (int, float, Decimal)) and not isinstance(sent, bool):
        keyed = _KEYED.search(key.lower())
        try:
            number = abs(Decimal(str(sent)))
        except InvalidOperation:
            return []
        if not number.is_finite():
            return []
        unit = None if keyed is None else _KEY_UNITS.get(keyed.group(1)) or _one_unit(keyed.group(1))
        return [Value(number * unit[1], unit[0], number) if unit else Value(number, None, number)]
    return []


def _layup_values(change: Any) -> list[Value]:
    """A layup's total thickness and its count of plies, which its line may not state."""
    if not isinstance(change, dict) or not isinstance(change.get("angles"), list):
        return []
    out = [Value(n, _stem("plies"), n) for n in (Decimal(len(change["angles"])),)]
    # the plies of one angle, named by it: "the 0 plies", "the 45 degree plies"
    out += [Value(abs(Decimal(str(a))), of, abs(Decimal(str(a)))) for a in change["angles"] for of in (_stem("plies"), "deg")]
    if isinstance(change.get("thickness_mm"), (int, float)):
        out.append(Value(Decimal(str(change["thickness_mm"])) * len(change["angles"]), "mm"))
    return out


def _spans(said: str, texts: Iterable[Any]) -> list[tuple[int, int]]:
    return account._held(said, [t for t in texts if isinstance(t, str) and t.strip()])


def _in(at: tuple[int, int], spans: Iterable[tuple[int, int]]) -> bool:
    return any(a <= at[0] and at[1] <= b for a, b in spans)


def not_used(sentence: str, steps: Iterable[dict[str, Any]], *, runs: Iterable[str] = (), unread: Iterable[str] = (), sent: Any = None,
             lengths_mm: Iterable[Decimal] = (), run_words: Iterable[str] = (), names: Iterable[str] = (), holds: Iterable[str] = (),
             same: Callable[[str], bool] = lambda written: False) -> list[str]:
    """What the sentence says that the run does not hold, in its own words and order (see the module): a value with a number, or a named choice
    (`CHOICES`). `sent` is what the run is sent beside the setup, `lengths_mm` the part's own lengths and `holds` what the card's other list says
    the run takes, whose values and choices the run holds as much as those of its steps. `run_words` are the descriptions of the run tools this
    plan holds (never of the others: a plan that only solves does not answer a buckling asked) and `names` the words the page itself writes,
    which tell what a bare number is of and never what the run holds. `runs` names the tools that run, whose quote is the whole sentence and
    so gives a layup to nothing. `same` tells whether a layup or a material's designation written in the sentence is the run's own, however it
    is written ("[0/90/90/0]" where the run holds [0/90]s)."""
    sentence = decimal_points(sentence)
    said = _plain(sentence)
    runs, holds = set(runs), list(holds)
    steps = [s for s in steps if isinstance(s, dict)]
    lengths = [Value(v, "mm", v) for v in lengths_mm]
    listed = _spans(said, unread)
    lines = [_affirmed(s["line"]) for s in steps if s.get("tool") != "answer" and isinstance(s.get("line"), str)]
    known = _stems([*names, *lines, *map(_affirmed, holds), *map(_affirmed, run_words)])
    receiving = [(_spans(said, [s.get("quote")]), values_of([s.get("line") if s.get("tool") != "answer" else None,
                                                             {k: v for k, v in s.items() if k in ("sweep", "design", "repair", "damage", "progressive")},
                                                             _setup_of(s.get("change"))]) + _layup_values(s.get("change")))
                 for s in steps]
    every = [v for _, values in receiving for v in values] + values_of([sent, holds]) + lengths
    changing = [span for s, (spans, _) in zip(steps, receiving) if s.get("tool") not in runs for span in spans]
    loose: list[tuple[int, int]] = []

    # a material's designation or a layup in brackets, read whole and never number by number
    skip = [m.span() for found in (account._DESIGNATION, account._BRACKETS, _WOVEN_PAIR) for m in found.finditer(said)]
    skip = [at for at in skip if not any(at != whole and whole[0] <= at[0] and at[1] <= whole[1] for whole in skip)]  # "0/90" within "[0/90]s"
    written = [_marks_off(text) for text in (*lines, *map(_affirmed, holds))]
    layups = {_layup_marks(m.group()) for text in (*lines, *map(_affirmed, holds)) for m in account._BRACKETS.finditer(text)}
    loose += [at for at in skip if not _in(at, listed) and not _in(at, changing)
              and not (_layup_marks(said[slice(*at)]) in layups if said[at[0]] == "[" else any(_marks_off(said[slice(*at)]) in text for text in written))
              and not same(said[slice(*at)]) and not _set_aside(said, at)]

    # a value with a number
    numbers = _numbers(said, skip, account.list_markers(sentence, said)) + [n for n in _counts(said, known) if n.value.of in _KINDS or not _in((n.start, n.end), changing)]
    own = [*lines, *map(_affirmed, holds)]
    dropped: list[_Number] = []
    for number in sorted(numbers, key=lambda n: n.start):
        at = (number.start, number.end)
        if _in(at, listed) or _in((number.start, number.start), listed) or _set_aside(said, at) or _LABEL.search(said, 0, number.start):
            continue
        holders = [values for spans, values in receiving if _in((number.start, number.start + 1), spans)]
        if not any(_received(replace(number, value=v), said, holders, every, known, own) for v in (number.value, *number.others)):
            dropped.append(number)
    for number in dropped:
        start, end = _named_span(said, number)
        if loose and number is not dropped[0] and _LISTED.fullmatch(said, loose[-1][1], start):  # "1, 2 and 5 kN" is one phrase
            loose[-1] = (loose[-1][0], end)
        else:
            loose.append((start, end))

    # a named choice
    held = " . ".join(map(_plain, [*lines, *map(_affirmed, holds), *map(_affirmed, run_words)]))
    affirmed = _DENIED.sub(lambda m: " " * len(m.group()), said)  # as long as the sentence, with what it denies blanked out
    for choice in CHOICES:
        for m in choice.said.finditer(affirmed):
            if _in(m.span(), listed) or _set_aside(said, m.span()) or _held(choice, held):
                continue
            if not any(a < m.end() and m.start() < b for a, b in loose):
                loose.append(m.span())
                break  # one naming of a choice is enough
    return list(dict.fromkeys(_as_typed(_signed(said, at), sentence) for at in sorted(loose)))


@dataclass(frozen=True)
class Choice:
    """A choice a page knows by name. The run holds it where its own words say it (`held`), and where they are of its kind and leave open which
    (`open`: "a force" may be a pull or a push) unless they say another of the same kind (`other`). A question names one as a statement does:
    "does it hold wet?" is answered by a run that takes no moisture only where the card says so."""

    said: re.Pattern[str]
    held: re.Pattern[str]
    open: re.Pattern[str] | None = None
    other: re.Pattern[str] | None = None


def _choice(said: str, held: str | None = None, open: str | None = None, other: str | None = None) -> Choice:  # noqa: A002
    made = lambda words: None if words is None else re.compile(rf"\b(?:{words})\b")  # noqa: E731
    return Choice(made(said), made(held or said), made(open), made(other))  # type: ignore[arg-type]


# A word for a load before one of these names a property, a side or a stress of the part and no load
_NO_LOAD = r"(?![\s-]+(?:modul\w+|strengths?|stiffness\w*|stress\w*|strains?|allowables?|energy|energies|side|skin|face|flange|cap|fail\w*|limit|properties)\b)"
_PROPERTY = r"(?<!fibre )(?<!fiber )(?<!matrix )(?<!transverse )(?<!longitudinal )(?<!in-plane )(?<!interlaminar )(?<!ply )"
# "1500 MPa in compression", "fails in tension": of a strength, a stress or a failure, and not of how the part is loaded
_PROPERTY += "".join(f"(?<!{word} in )" for word in "strength strengths modulus moduli stiffness stiffnesses strong stronger weak weaker allowable allowables stress stresses "
                     "strain strains fail fails failed failing failure break breaks broken limit limits mpa gpa ksi msi psi pa".split())


def _kind_of_load(words: str) -> str:
    """The words for a kind of load, and not for a result of the run: "report the shear in the lower ply" asks for one, where "loaded in shear"
    and "the shear on the top edge" say how the part is loaded."""
    return rf"{_PROPERTY}(?:(?<!\bthe )(?:{words})|(?<=\bthe )(?:{words})(?!\s+(?:in|at|across|between)\b)){_NO_LOAD}"


def _max_criterion(of: str) -> str:
    """The maximum stress or strain criterion, and never the largest value asked for as a result."""
    judged = "".join(f"|(?<=\\b{words} )" for words in ("by", "by the", "using", "using the", "against", "judge it with", "judge it on"))[1:]
    return rf"max(?:imum)?[- ]{of} (?:failure )?(?:criterion|criteria|theory)|(?:{judged})max(?:imum)?[- ]{of}"


_A_LOAD = r"forces?|loads?|loaded|moved?|moves|displacement|travel|swept|sweep"
_PULLS, _PUSHES = r"tension|tensile|pull\w*|stretch\w*", r"compress\w*|push\w*|buckl\w*"
_BENDS, _TWISTS = r"bend\w*|bent|flexur\w*|moments?|point bending", r"torsion\w*|torque\w*|twist\w*|moments?"
# A family of materials, held unless the run's own material is known by its fibre or its name to be of another
_CARBON = r"carbon|graphite|cfrp|im\d+\w*|as4\w*|t\d{3,4}\w*|hts\d+\w*|ims\d+\w*|mr60h|x840|agp370\w*"
_GLASS, _ARAMID, _METAL = r"\w*glass|gfrp|7781|m10e", r"aramid|kevlar", r"alumini?um|steel|titanium"
_OF_THE_PART = r"(?=(?:[\s/-]+(?:fib(?:re|er)|epoxy|fabric|cloth|weave|woven|alloy|ud))*[\s/-]+(?:plates?|panels?|skins?|pl(?:y|ies)|laminates?|cores?|patch|" \
               r"adherends?|tape|prepreg|spars?|ribs?|face ?sheets?|doublers?|straps?|coupons?|wing|parts?|tubes?|beams?)\b)"
# The kinds of the second rule of ADR-0251 that are words: material family, load kind, end condition, test condition, failure criterion,
# kind of analysis. A layup and a material's designation are read by their form.
CHOICES: tuple[Choice, ...] = (
    _choice(rf"(?:carbon|graphite){_OF_THE_PART}", _CARBON, r"\w+", f"{_GLASS}|{_ARAMID}|{_METAL}"),
    _choice(rf"(?:fib(?:re|er) ?)?glass{_OF_THE_PART}|(?:(?<=ply of )|(?<=plies of )|(?<=made of ))(?:[es][- ])?glass", _GLASS, r"\w+", f"{_CARBON}|{_ARAMID}|{_METAL}"),
    _choice(rf"(?:aramid|kevlar){_OF_THE_PART}", _ARAMID, r"\w+", f"{_CARBON}|{_GLASS}|{_METAL}"),
    *(_choice(f"{metal}{_OF_THE_PART}", metal, r"\w+", f"{_CARBON}|{_GLASS}|{_ARAMID}") for metal in _METAL.split("|")),
    _choice(_kind_of_load("tension|tensile"), _PULLS, _A_LOAD, _PUSHES),
    _choice(_kind_of_load("compress(?:ion|ive)"), _PUSHES, _A_LOAD, _PULLS),
    _choice(_kind_of_load("shear(?:ed|ing)?"), r"shear\w*", _A_LOAD, f"{_PULLS}|{_PUSHES}|{_BENDS}"),
    _choice(_kind_of_load("bending|flexure|flexural"), f"{_BENDS}|pressure", _A_LOAD, f"{_PULLS}|{_PUSHES}"),
    _choice(rf"torsion|torsional|torque{_NO_LOAD}", _TWISTS),
    _choice(r"pressure(?![\s-]+(?:coefficient|side|centre|center)\b)|suction", r"pressures?|suction|aerodynamic\w*"),
    _choice(r"impact(?:ed)?", r"impact\w*|dropped|struck|damage\w*"),
    _choice(r"fatigue|cyclic(?:ally)?", r"fatigue|cycl\w+"),
    _choice(r"clamped|built[- ]in|encastre|cantilever(?:ed)?", r"clamp\w*|built[- ]in|encastre|cantilever\w*|gripp?\w*|bolted solidly|against turning"),
    _choice(r"simply[- ]supported|pinned|hinged", r"simply[- ]supported|simply|pin|pinned|hinged|three-point|four-point|rests? on"),
    _choice(r"hot(?:[/-]wet)?|elevated temperature", r"hot|elevated"),
    _choice(r"wet|humid(?:ity)?|moisture|(?:salt|sea)[- ]?water|soaked|saturated", r"wet|humid\w*|moist\w*|water|soaked|saturated"),
    _choice(r"cold|cryogenic", r"cold|cryogenic"),
    _choice(_max_criterion("stress"), r"max(?:imum)?[- ]stress|every failure criterion"),
    _choice(_max_criterion("strain"), r"max(?:imum)?[- ]strain|every failure criterion"),
    _choice(r"tsai[- ]?wu", r"tsai[- ]?wu|every failure criterion"),
    _choice(r"tsai[- ]?hill", r"tsai[- ]?hill|every failure criterion"),
    _choice(r"hashin", r"hashin|every failure criterion"),
    _choice(r"puck|larc\d*|hoffman|christensen"),
    _choice(r"buckl(?:e|es|ing)", r"buckl\w*"),
    _choice(r"natural frequenc(?:y|ies)|vibrat(?:e|es|ion|ions)|mode shapes?|modal", r"frequenc\w*|vibrat\w*|modal|modes"),
    _choice(r"creep", r"creep"),
    _choice(r"large[- ](?:displacements?|deflections?|rotations?)|(?:geometric(?:ally)? )?non-?linear(?:ity)?", r"large[- ](?:displacement|deflection|rotation)s?|non-?linear\w*"),
)


def _held(choice: Choice, words: str) -> bool:
    return choice.held.search(words) is not None or (choice.open is not None and choice.open.search(words) is not None
                                                     and (choice.other is None or choice.other.search(words) is None))


def choices_in(text: str) -> list[Choice]:
    """The named choices a text of the page affirms."""
    plain = _affirmed(_plain(text))
    return [c for c in CHOICES if c.said.search(plain)]


# a number that says which one is meant and is no value: "problem 4", "figure 3.2", "case 2"
_LABEL = re.compile(r"\b(?:axis|direction|problem|exercise|question|example|figure|fig|table|case|step|part|section|chapter|page|equation|eq|item|number|no|version|revision|rev)\b\.?\s*#?$")
_THE_ONES = re.compile(r"\b(?:the|these|those|both|its|their|all|of|other|last|first|next)\s+$")  # "the two ends": those there, and no count stated
_NAME_BEFORE = re.compile(r"(?<![\w\]*'-])((?:factor of safety|(?:[a-z][a-z0-9*'-]*\s+){0,2}?[a-z][a-z0-9*'-]*)\s+)(?:of|to|is|=|:)\s+(?:about\s+|only\s+|just\s+)?$")
_WORDS_BEFORE = re.compile(r"(?<![\w\]*'-])((?:[a-z][a-z0-9*'-]*[ -]){1,3})$")


def _counts(said: str, known: set[str]) -> list[_Number]:
    """The numbers written as a word: with a unit ("two inches"), or as a count of a thing the run says nothing of ("three load cases")."""
    out = []
    for m in re.finditer(rf"\b({'|'.join(_COUNTED)})(?=[\s-])", said):
        number = _COUNTED[m.group(1)]
        unit = _unit_at(said, m.end())
        if unit is not None and len(re.sub(r"[^a-zµμ]", "", said[m.end():unit[2]])) > 1 and not re.match(r"[\s-]*in\b", said[m.end():]):
            out.append(_Number(m.start(), unit[2] - (said[unit[2] - 1] == "."), unit[2], Value(number * unit[1], unit[0], number), False))
        elif (noun := re.compile(r"[\s-]([a-z]+)").match(said, m.end())) and noun.group(1) not in _JOINS and not _THE_ONES.search(said, 0, m.start()) \
                and _stem(noun.group(1)) not in known | _stems([_SIZES]):
            out.append(_Number(m.start(), m.end(), noun.end(), Value(number, _stem(noun.group(1)), number), False))
    return out


_NO_NOUN = frozenset("later again now then first instead too also please once twice before after when while".split())


def _named_span(said: str, number: _Number) -> tuple[int, int]:
    """Where a listed number stands with the words that name it: its unit or the noun it counts, "at x =", and what it is said to be of
    ("a gross weight of 3000 N"). A number with neither unit nor noun takes the words before it, since alone it says nothing."""
    start, end = number.start, number.reach
    if axis := _AXIS.search(said, 0, start):
        return axis.start(), end
    bare = number.value.of is None
    if found := _NAME_BEFORE.search(said, 0, start) or (_WORDS_BEFORE.search(said, 0, start) if bare else None):
        at = start
        for word in reversed(list(re.finditer(r"\S+", said[found.start(1):found.end(1)]))):
            if word.group().strip("-") in _JOINS and said[found.start(1):found.end(1)].strip() != "factor of safety":
                break
            at = found.start(1) + word.start()
        if at < found.end(1):
            start = at
    if number.value.of is not None and (after := re.compile(r"[ -]([a-z]{3,})\b").match(said, end)) and after.group(1) not in _JOINS | _NO_NOUN \
            and not after.group(1).endswith("ly") and ((following := _WORD.match(said, after.end() + 1)) is None or following.group() in _JOINS - _NAMES_NEXT):
        end = after.end()  # the noun it is of, where the phrase ends with it: "2 mm elements at the edge"
    return start, end


def _signed(said: str, at: tuple[int, int]) -> str:
    text = said[slice(*at)].strip(" ,.;:-")
    start = said.find(text, at[0])
    return f"{sign.group(1)}{text}" if text[:1].isdigit() and (sign := _SIGN.search(said, 0, start)) else text  # "-55 °C" is never shown as 55 °C


def pointed_at(sentence: str, quote: Any, nouns: Iterable[str], taken_as: str) -> list[str]:
    """What the sentence points at in a step's quote and does not name ("pull this edge"), each with the place the plan took it as. Only the
    sentence reaches the planner, never what is picked on the model, so the place is the plan's own reading. `nouns` are the page's words
    for its places; "this panel" is the part itself and is none of them."""
    if not taken_as or not isinstance(quote, str):
        return []
    noun = "|".join(sorted({re.escape(n) for n in nouns}, key=len, reverse=True))
    found = [*re.finditer(rf"\b(?:this|these)\s+(?:[a-z0-9.-]+\s+)?(?:{noun})\b(?!-)", _plain(quote)),
             *re.finditer(r"\b(?:right |just )?here\b(?=\s*(?:$|[.,;:!?]|and\b|then\b|with\b))", _plain(quote))]
    return [f"“{_as_typed(m.group(), sentence)}” is taken as {taken_as}: what is picked on the model is not read" for m in found]


_NAMED = r"((?:[a-z][a-z0-9*'-]*\s+){1,3}(?:of|to|is|=)\s+)"


def with_its_name(phrase: str, sentence: str) -> str:
    """A number listed alone with the words that name it in the sentence: "gross weight of 3000 N" and never only "3000 N"."""
    if not phrase[:1].isdigit():
        return phrase
    found = re.findall(_NAMED + re.escape(phrase) + r"(?![\w.])", sentence, re.IGNORECASE)
    if len(found) != 1:
        return phrase
    words = found[0].split()
    joint = words.pop()
    named: list[str] = []
    while words and words[-1].lower() not in _JOINS:
        named.insert(0, words.pop())
    return f"{' '.join(named)} {joint} {phrase}" if named else phrase


def _as_typed(phrase: str, sentence: str) -> str:
    """A phrase of the plain text as the engineer typed it, with its capitals, its marks and its thousands separators."""
    pattern = "".join(r"\s+" if c == " " else "['’]" if c == "'" else "[\"“”]" if c == '"' else "[-−–]" if c == "-" else c + "(?:,(?=[0-9]))?" if c.isdigit()
                      else re.escape(c) for c in phrase)
    found = re.search(pattern, sentence, re.IGNORECASE)
    return re.sub(r"\s+", " ", found.group()) if found else phrase


def _layup_marks(written: str) -> str:
    """A layup in brackets as one text, whatever its spaces and commas: "[0/90]" is never "[0/90]s", nor a part of a longer one."""
    return re.sub(r"[^a-z0-9/\[\]±-]+", "", _plain(written).replace(",", "/"))


def _marks_off(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", _plain(text))


def _set_aside(said: str, at: tuple[int, int]) -> bool:
    before = said[:at[0]]
    return _SET_ASIDE.search(before) is not None or (_CHANGED_FROM.search(before) is not None and re.match(r"[^.;,]{0,20}?\bto\s+\d", said[at[1]:]) is not None)


def _setup_of(change: Any) -> Any:
    """A step's change without the ids of the walls and edges it names, whose digits are no values."""
    if isinstance(change, dict):
        return {k: _setup_of(v) for k, v in change.items() if k not in ("on", "walls", "wall", "effect", "regions", "edges", "id")}
    if isinstance(change, list):
        return [_setup_of(v) for v in change]
    return change


# what a run holds only where its own words speak of it, whatever equal number it holds for something else
_BY_NAME = (("factor", re.compile(r"\bfactor(?:\s+of\s+safety)?\s+(?:of|is|=)\s+$"), re.compile(r"\s+(?:safety\s+)?factor\b")),
            ("mesh element elements", re.compile(r"\b(?:mesh|elements?)(?:\s+(?:size|length))?\s+(?:of|is|=|to)\s+$"),
             re.compile(r"[\s-]+(?:(?:finite|shell|solid|square)\s+)?(?:mesh|elements?)\b")))


def _received(number: _Number, said: str, holders: list[list[Value]], every: list[Value], known: set[str], own: list[str]) -> bool:
    """Whether the run holds a number: one with a unit wherever the run holds that amount, and a bare one in the step whose quote holds it, or
    where the run counts the same noun or has the same bare number and the words beside it are the run's own. A factor and an element size
    are held only by a line of the run's (`own`) that speaks of one, so "a safety factor of 2" is never held by two steps."""
    value = number.value
    for name, before, after in _BY_NAME:
        if before.search(said[max(0, number.start - 30):number.start]) or after.match(said, number.end):
            return any(value.is_one(v, account._SAME) or value.of not in _KINDS and _near(value.written, v.written)
                       for text in own if _stems([name]) & _stems([text]) for v in values_of(text) if v.written is not None)
    for within in [account._SAME] + ([account._ABOUT_NEAR] if number.about else []):
        for v in (v for values in holders for v in values):
            # a number with no unit on one side is the other as written: "E1 135, E2 8.5, G12 4.5 GPa", or a stiffness held by its symbol
            if value.is_one(v, within) or (value.of not in _KINDS or v.of is None) and _near(value.written, v.written, within):
                return True
        if any(value.is_one(v, within) for v in every):
            return True
        if value.of is None and any(v.of is None and value.same(v, within) for v in every) and not _beside(said, number, known):
            return True
    return False


_KINDS = frozenset({"mm", "N", "Pa", "N/mm", "N*mm", "N*mm/mm", "degC", "kg", "g", "deg", "%"})


_AFTER_A_NUMBER = re.compile(r"\d\s*-?\s*$")


def _beside(said: str, number: _Number, known: set[str]) -> list[tuple[int, int]]:
    """The words that say what a number is, but for the ones known: those just before it, back to a word that joins another thought ("a
    safety factor of 1.5"), and the noun after it ("0.5 mm elements")."""
    out: list[tuple[int, int]] = []
    before = [m for m in _WORD.finditer(said, 0, number.start)]
    edge = number.start
    for word in reversed(before[-5:]):
        if _BREAK.search(said, word.end(), edge) or re.search(r"\d", said[word.end():edge]):
            break
        if _AFTER_A_NUMBER.search(said, 0, word.start()) and _one_unit(word.group()):  # "5 kN at 82 °C": the unit of the number before
            break
        if word.group() in ("of", "is", "to", "at", "by", "than", "about"):
            edge = word.start()
            continue
        if word.group() in _JOINS or word.group() in _COUNTED or _stem(word.group()) in known:
            break
        out.append(word.span())
        edge = word.start()
    end = number.reach
    after = _WORD.match(said, end + 1) if end < len(said) and said[end] in " -" else None
    if after and after.group() not in _JOINS and _stem(after.group()) not in known:
        out.append(after.span())
    return out

