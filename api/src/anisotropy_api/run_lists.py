"""What a run really uses, said on every plan's card before the engineer approves it (ADR-0251). Two lists, both made by code:

- `also_uses`: what the run takes that the sentence did not say, each with how it got there (`HOW`): kept from before, an example's,
  a default standing in for words the plan did not follow, a place the sentence points at and does not name (`pointed_at`), the library's, or a standard setting.
  Each page's own module lists these from the setup it sends; the last two kinds are folded under one line on the card.
- `not_used`: what the sentence says that the run does not take, in the engineer's own words. `not_used` here makes it for every page.

The lists read three things only: the sentence, the plan's kept steps and the values the run is sent. No model is asked, nothing in
the plan is changed, asked or refused on them. There is no list of engineering words:

- A *number* is used only when the run receives it. Received is what a step's line (written by code) and its change state, and what the
  run itself is sent (its sweep, its patch, its design); never a quote and never the question an answer step carries, since those
  only repeat the sentence. "Solve it with a safety factor of 1.5" is quoted whole by the solve, which receives no such factor.
  A number is compared in its own quantity: 82 °C is never matched by a length of 82 mm, and a number the sentence gives with no unit
  is matched only inside the quote of the step that received it.
- *Words with no number* count as used inside the quote of a step that changes the setup or answers a question. Everywhere else they count
  only when a word of the run holds them: a step's line, the description of a run tool the plan holds ("natural frequencies" is in
  neither), or the words the page gives for its own steps. What a line says the run leaves out ("no buckling") is no word of the run.
- A number another step or the part itself holds is received only where the words right beside it are the run's own, so "2 mm elements"
  is listed though a wall is 2 mm thick.
- A number the sentence itself sets aside ("8 steps instead of 12", "from 12 steps to 8", "not 6 mm") is not listed.
- What the plan lists as not read is on the card already, so it is not said twice.

The limit of this: a word with no number inside the quote of a step that changes the setup ("pull it with 2 kN in the wet") is taken as
read by that step, unless it stands beside the number the step takes or says how a thing is done (`_naming`, `_HOW`)."""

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
# the word after a length that says which way it runs
_WAY = re.compile(r"\s+(?:long|wide|thick|deep|high|tall|across|apart|past|in\s+total)\b(?:\s+in\s+total\b)?")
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
_UNIT = re.compile(rf"\s*-?\s*({_TOKEN})(?:(\s+per\s+|\s*/\s*|\s*[·*-]\s*|\s)({_TOKEN})(\^?[23]|[²³])?)?")
_PER_WIDTH = re.compile(rf"\s*(?:/|per\b)\s*({_TOKEN})(?!\s*\^?[23²³])")
_TEMPERATURE = re.compile(r"\s*-?\s*(?:(?:°|º|deg(?:rees?)?\.?)\s*([cfk])\b(?!\s*[/-])|(celsius|fahrenheit|kelvin|c|k)\b(?!\s*[/-]))")
_ANGLE = re.compile(r"\s*-?\s*(?:°|º|deg(?:rees?)?\b\.?)")
_JOULES = {"j": Decimal("0.001"), "kj": Decimal(1), "mj": Decimal(1000)}  # an energy over a square metre is a force per length: 1 kJ/m² is 1 N/mm
_NEWTON_METRES = {"nm": Decimal(1000), "knm": Decimal(1000000), "nmm": Decimal(1)}
# the unit a list's heading gives every number after it: "Strengths in MPa: 1080 fibre tension, 640 fibre compression"
_HEADED = re.compile(r"\bin\s+([^\s:;,]+(?:\s?/\s?[a-z]+\d?)?)\s*:(?:(?![.;:](?:\s|$)).)*$")
# after "in", which then is the word and no inch: "10 in all", "71 in-plane shear"
_ALONE = re.compile(r"\s+(?:the|a|an|its|this|that|each|every|all|total)\b|-(?!lb|pound|kip|thick|wide|long|deep|dia)[a-z]")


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
    if one is None and first in ("kg", "g"):
        return first, Decimal(1), found.end(1)
    if one is None or first == "in" and _ALONE.match(said, found.end(1)):
        return None
    return one[0], one[1], found.end(1)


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


def not_used(sentence: str, steps: Iterable[dict[str, Any]], *, runs: Iterable[str], unread: Iterable[str] = (), sent: Any = None,
             lengths_mm: Iterable[Decimal] = (), run_words: Iterable[str] = (), names: Iterable[str] = (),
             asks: str = "", phrases: Iterable[str] = (), by_name: bool = False,
             same: Callable[[str], bool] = lambda written: False) -> list[str]:
    """What the sentence says that the run does not take, in its own words and order (see the module). `runs` names the tools that run,
    `sent` is what the run is sent beside the setup, `lengths_mm` the part's own lengths, `run_words` the descriptions of the run tools
    this plan holds (never of the others: a plan that only solves does not answer a buckling asked) and `names` the words the page itself
    writes for the part and for what this plan's steps do. `asks` holds the words that count in a question alone ("will it break?" is
    answered by a strength ratio, "solve it until it breaks" is not), and `phrases` what the run does under words that alone would ask for
    more ("first ply failure"). With `by_name` a word counts only where `names` or a line holds it, never for standing beside a number that
    is taken or for being a word of any part's sides: a first draft's sizes take a number and nothing of what is said around it. `same` tells whether a layup or a material's
    designation written in the sentence is the run's own, however it is written ("[0/90/90/0]" where the run holds [0/90]s)."""
    sentence = decimal_points(sentence)
    said = _plain(sentence)
    runs = set(runs)
    steps = [s for s in steps if isinstance(s, dict)]
    lengths = [Value(v, "mm", v) for v in lengths_mm]
    listed = _spans(said, unread)
    lines = [_affirmed(s["line"]) for s in steps if s.get("tool") != "answer" and isinstance(s.get("line"), str)]
    known = _stems([*names, *lines, *map(_affirmed, run_words)])
    placed = known if by_name else known | _stems([_SIZES])
    receiving = [(s, _spans(said, [s.get("quote")]), values_of([s.get("line") if s.get("tool") != "answer" else None,
                                                                {k: v for k, v in s.items() if k in ("sweep", "design", "repair", "damage", "progressive")},
                                                                _setup_of(s.get("change"))]) + _layup_values(s.get("change")))
                 for s in steps]
    every = [v for _, _, values in receiving for v in values] + values_of(sent)
    changing = [span for s, spans, _ in receiving if s.get("tool") not in runs for span in spans]
    running = [span for s, spans, _ in receiving if s.get("tool") in runs for span in spans]
    loose: list[tuple[int, int]] = []

    # a material's designation or a layup in brackets, read whole and never number by number
    skip = [m.span() for found in (account._DESIGNATION, account._BRACKETS, _WOVEN_PAIR) for m in found.finditer(said)]
    skip = [at for at in skip if not any(at != whole and whole[0] <= at[0] and at[1] <= whole[1] for whole in skip)]  # "0/90" within "[0/90]s"
    received = [_marks_off(line) for line in lines]
    loose += [at for at in skip if not _in(at, listed) and not _in(at, changing) and not any(_marks_off(said[slice(*at)]) in line for line in received)
              and not same(said[slice(*at)])]

    used: list[tuple[int, int]] = list(listed) + [m.span() for m in _NOTHING_ELSE.finditer(said)]
    used += [m.span() for phrase in phrases for m in re.finditer(r"\b" + re.sub(r"[ -]", "[ -]", phrase) + r"\b", said)]
    dropped: list[_Number] = []
    apart: set[tuple[int, int]] = {m.span() for m in _HOW.finditer(said)}  # words that say something of their own, a step's quote or not
    for number in _numbers(said, skip, account.list_markers(sentence, said)):
        if _in((number.start, number.start), listed) or _in((number.start, number.end), listed):
            continue
        holders = [values for _, spans, values in receiving if _in((number.start, number.start + 1), spans)]
        if _set_aside(said, number) or any(_received(replace(number, value=v), said, holders, every, lengths, known, placed)
                                           for v in (number.value, *number.others)):
            naming, own = _naming(said, number, known)
            apart |= own
            used += [(number.start, number.end if by_name else number.reach), *([] if by_name else naming)]
        else:
            dropped.append(number)

    # words: used, or not, by where they stand
    known, asked = placed, _stems([asks])
    quoted = known | _stems(said[a:b] for a, b in changing)  # and the words a step that changes the setup is read from: "the rib"
    unit_ends = 0  # where the last unit read ends: "in kJ/m2" is one unit
    weak: list[tuple[int, int]] = []  # words the run's own words hold: shown only beside one that none does
    tight: set[tuple[int, int]] = set()  # the same inside a run's quote: only right beside one
    loose += [(axis.start() if (axis := _AXIS.search(said, 0, n.start)) else n.start, n.end) for n in dropped]
    for word in _WORD.finditer(said):
        at = word.span()
        if word.group() in _JOINS or _in(at, used) or _in(at, changing) and at not in apart or any(a <= at[0] < b for a, b in skip) or any(
                n.start <= at[0] < n.end for n in dropped) or (at[0] and said[at[0] - 1].isdigit()) or at[1] <= unit_ends:
            continue
        if (unit := _unit_at(said, at[0])) is not None and unit[2] >= at[1]:  # "what load in kN": a unit with no number asks, and sets nothing
            unit_ends = unit[2]
            continue
        if word.group() in _COUNTED:
            held = any(v.written == _COUNTED[word.group()] for v in every)
        else:
            held = all(_stem(piece) in (known if _in(at, running) or at in apart else quoted) or _stem(piece) in asked and _asked(said, at[1]) for piece in word.group().split("-") if piece not in _JOINS)
        if held:
            weak.append(at)
            if _in(at, running):
                tight.add(at)
            continue
        loose.append(at)
    loose = [*loose, *(beside for n in dropped for beside in _beside(said, n, known))]
    return [_as_typed(phrase, sentence) for phrase in _phrases(said, loose, [at for at in weak if at not in tight or any(re.fullmatch(r"[\s-]", said[min(at[1], b):max(at[0], a)]) for a, b in loose)])]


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


def _asked(said: str, at: int) -> bool:
    """Whether the words here are of a question: the next stop after them is a question mark."""
    stop = re.compile(r"[.;:!?](?=\s|$)").search(said, at)
    return stop is not None and stop.group() == "?"


def _marks_off(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", _plain(text))


def _set_aside(said: str, number: _Number) -> bool:
    before = said[:number.start]
    return _SET_ASIDE.search(before) is not None or (_CHANGED_FROM.search(before) is not None and re.match(r"[^.;,]{0,20}?\bto\s+\d", said[number.end:]) is not None)


def _setup_of(change: Any) -> Any:
    """A step's change without the ids of the walls and edges it names, whose digits are no values."""
    if isinstance(change, dict):
        return {k: _setup_of(v) for k, v in change.items() if k not in ("on", "walls", "wall", "effect", "regions", "edges", "id")}
    if isinstance(change, list):
        return [_setup_of(v) for v in change]
    return change


def _received(number: _Number, said: str, holders: list[list[Value]], every: list[Value], lengths: list[Value], known: set[str], placed: set[str]) -> bool:
    """Whether the run receives a number: from the step whose quote holds it, or from another step or the part itself where the words right
    beside the number are words of what is received. So "2 mm elements" is not received because a wall is 2 mm thick."""
    value = number.value
    for within in [account._SAME] + ([account._ABOUT_NEAR] if number.about else []):
        for v in (v for values in holders for v in values):
            # a number with no unit on one side is the other as written: "E1 135, E2 8.5, G12 4.5 GPa", or a stiffness held by its symbol
            if value.is_one(v, within) or (value.of not in _KINDS or v.of is None) and _near(value.written, v.written, within):
                return True
        if any(value.is_one(v, within) for v in every) and not _beside(said, number, known):
            return True
        # a ratio with its own decimals, outside every quote ("Poisson ratio 0.28")
        if value.of is None and not holders and value.size % 1 and any(v.of is None and value.same(v, within) for v in every) and not _beside(said, number, known):
            return True
    return value.of == "mm" and any(abs(value.size - v.size) <= account._NEAR * max(Decimal(1), v.size) for v in lengths) and not _beside(said, number, placed)


_KINDS = frozenset({"mm", "N", "Pa", "N/mm", "N*mm", "N*mm/mm", "degC", "degF", "degK", "kg", "g", "deg", "%"})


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


def _naming(said: str, number: _Number, known: set[str]) -> tuple[list[tuple[int, int]], set[tuple[int, int]]]:
    """The words beside a number the run receives that only name it ("a width of 30 mm", "6 mm holes"), so they are used with it, and those
    that say something of their own: a word before a noun beside the number, which the number does not carry ("a wet 30 mm strip", "a 2 kN
    cyclic load"), and how a thing is done ("2 kN cyclically"). Those are judged as any other word, inside a step's quote too, but for the
    ones that say which of several is meant ("the outer 30 %")."""
    beside = _beside(said, number, set())
    own: set[tuple[int, int]] = set()
    before = sorted((at for at in beside if at[0] < number.start), reverse=True)
    edge, run = number.start, []
    for at in before:  # the words straight before the number, back to the article that opens the noun
        if not re.fullmatch(r"[\s-]+", said[at[1]:edge]):
            break
        run.append(at)
        edge = at[0]
    noun = _WORD.match(said, number.reach + 1) if said[number.reach:number.reach + 1] in (" ", "-") else None  # none after "a burn 1 inch wide": the burn is the noun
    if run and noun and noun.group() not in _JOINS and _OPENS.search(said, 0, edge):
        own |= {at for at in run if said[slice(*at)] not in _WHICH}
    for at in beside:
        if at[0] > number.start and (after := _WORD.match(said, at[1] + 1)) and said[at[1]] in " -" and after.group() not in _JOINS and said[slice(*at)] not in _WHICH:
            # "a 2 kg bag hangs", "12 g acts normal to it": a word before its verb is the noun, and a verb says nothing of the noun
            if not _VERB.search(said[slice(*at)]) and (_stem(after.group()) in known or not _VERB.search(after.group())):
                own.add(at)
        elif at[0] > number.start and _HOW.fullmatch(said[slice(*at)]):
            own.add(at)
    return [at for at in beside if at not in own], own


_BARE = re.compile(rf"(?:[\s-]+(?!(?:{'|'.join(sorted(map(re.escape, _JOINS), key=len, reverse=True))})(?![\w'’]))[^\s-]+)*")


_SIGN = re.compile(r"(?:^|[\s(=])([-+]|±\s?)$")


def _phrases(said: str, loose: list[tuple[int, int]], weak: list[tuple[int, int]]) -> list[str]:
    """The unused words and numbers as phrases of the sentence: neighbours joined over the words that join them, never over a comma, a
    stop or a word the run uses. A `weak` word is taken only with a neighbour that is not."""
    out: list[str] = []
    joined: list[list[int]] = []
    strong = set(loose)
    for start, end in sorted(strong | set(weak)):
        if joined:
            gap = said[joined[-1][1]:start]
            if start <= joined[-1][1]:
                joined[-1][1] = max(joined[-1][1], end)
                continue
            if not _BREAK.search(gap) and all(w in _JOINS for w in _WORD.findall(gap)) and not re.search(r"\d", gap):
                joined[-1][1] = end
                continue
        joined.append([start, end])
    for start, end in joined:
        if not any(start <= a and b <= end for a, b in strong):
            continue
        # "0.0075 in plies on all walls": what follows the last unused word over a joining word is used, and is no part of the phrase
        last = max(b for a, b in strong if start <= a and b <= end)
        end = last + (_BARE.match(said[last:end]).end() if last < end else 0)
        first = min(a for a, b in strong if start <= a and b <= end)
        if article := _ARTICLE.search(said, start, first):  # "set a wet 30 mm width": what stands before the article is used
            start = article.end()
        text = said[start:end].strip(" ,.;:-")
        if text and said.startswith(text, start) and (sign := _SIGN.search(said, 0, start)) and text[0].isdigit():
            text = sign.group(1) + text  # "-55 °C" is never shown as 55 °C
        if text and text not in out:
            out.append(text)
    return out
