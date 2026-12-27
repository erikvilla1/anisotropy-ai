"""The simple steps a direct answer may take after a solver, each worked by code from named results and from numbers the message writes (ADR-0248).

The list is short and fixed: the AI names a step and what goes into it, and never writes a formula. An input is a result's id ("s1.limit_total") or one number
of the message with its unit as written ("7000 lb"); its dimensions have to be the step's. The result is a row like a solver's, with a name made here that
says what went into it, so that it cannot be shown as something else.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Any

from .bolted_words import _BOLT, _BOLTS_COUNTED, _IN_ALL, Written, _alike, _clause, _numbers_said, factor_written
from .direct_overlap import NEEDED, bonds_of, name_of, on_the_width, unfit
from .direct_rows import BOLT, HALF, HALF_BOLT, HALF_WIDTH, WHOLE, WIDTH, Row
from .worked_values import NONE, SAID, NotWorked, _read, unit_of
from .direct_loads import shared_by_all, whole

_dim = lambda force, length: (Fraction(force), Fraction(length), Fraction(0))  # noqa: E731
Known = Callable[[float, Any], frozenset[str]]  # the entries of the solvers called that hold a number of the message
FORCE, LINE, STRESS, LENGTH = _dim(1, 0), _dim(1, -1), _dim(1, -2), _dim(0, 1)
KIND_OF = {FORCE: "force", LINE: "load per width", STRESS: "stress", LENGTH: "length", NONE: "ratio"}


class Refused(ValueError):
    """Why a step is not worked, in words for the AI's next try."""


class Asked(Refused):
    """A step that waits for something the message does not say, in the words the engineer is asked for it with."""


@dataclass(frozen=True)
class Amount:
    """What goes into a step: its value in SI with its dimensions, the unit it is shown in, how it is named, and the row it is where it is one."""

    value: float
    dims: Any
    unit: str | None
    said: str
    row: Row | None = None
    of: str | None = None  # what a load is on: a row's own, or for a number of the message what its words or a solver's entry say
    strong: bool = False  # a strength, or a result that can be carried: it takes the factor
    entry: frozenset[str] = frozenset()  # for a number of the message, the solver's entries it went into
    bolts: bool = False  # a number the message writes of bolts

    @property
    def factored(self) -> bool:
        return self.row is not None and counts_factor(self.row)


def counts_factor(row: Row) -> bool:
    """Whether a result has a factor of safety in it already: its name says so."""
    return "with the factor of" in row.name


def is_capacity(row: Row) -> bool:
    """Whether a result is what something can carry, or how much is left of it, and so moves with a factor of safety: not a load or a stress that is there."""
    return row.carries


def moves(row: Row) -> bool:
    """Whether a result has to be shown with the factor of safety: what can be carried, or a number that is needed."""
    return row.carries or row.kind in ("count", NEEDED)


def shown(value: float, unit: str | None) -> str:
    return f"{value:.4g}{f' {unit}' if unit else ''}" if abs(value) < 1000 else f"{value:.0f}{f' {unit}' if unit else ''}"


def of_row(row: Row) -> Amount:
    if isinstance(row.value, str):
        raise Refused(f"{row.id} is a word and no number")
    unit = unit_of(row.unit) if row.unit else (1.0, NONE)
    if unit is None:
        raise Refused(f"{row.id} is in {row.unit}, which no step takes")
    return Amount(row.value * unit[0], unit[1], row.unit, f"{row.name[0].lower()}{row.name[1:]}, {shown(row.value, row.unit)}", row, row.of, moves(row))


_STRENGTH = re.compile(r"\b(?:strengths?|allowables?|allowed|yields?|ultimate)\b", re.I)
_ONE = r"(?:bolt|fastener|rivet|pin|screw)\b(?!\s+(?:rows?|groups?|patterns?|joints?|laps?|splices?|connections?|lines?|circles?)\b)"  # one of them, and not a joint of them
_EACH_BOLT = re.compile(rf"\b(?:each|per|one|a|an|every|single|any)\s+(?:(?!of\b)[\w.-]+\s+){{0,2}}{_ONE}|\b(?:each|every|any|one)\s+(?:one\s+)?of\s+(?:(?:the|these|those|its)\s+)?(?:[\w.-]+\s+){{0,2}}{_BOLT}\b"
                        rf"|\b{_BOLT}\s+(?:each|apiece)\b", re.I)
_EACH = re.compile(r"\b(?:each|every|per|apiece)\b", re.I)
_IN_PART = re.compile(rf"(?<!and a )\bhalf\b|\b(?:side|hole)\b|\b{_ONE}", re.I)  # words that put a load on a part of the joint, though not which
_ANY_BOLT = re.compile(rf"\b{_BOLT}\b", re.I)
_JOINT = re.compile(r"\b(?:joint|splice|connection|lap)\b", re.I)
_HOW_MANY = re.compile(r"\bhow\s+many\b|\bnumber\s+of\b", re.I)
EACH_ONE = "one of several"  # the message says each, and not of what


def on_what(places: list[Written], sentence: str, dims: Any) -> str | None:
    """What a load of the message is on, by its own words, or None where they do not say. A load is the whole joint's only where the words say so, or where the message
    has no bolts whose load it could be: a load that may be one bolt's is never taken for the whole."""
    said = set()
    for place in places:
        clause = _clause(sentence, place)
        if dims == FORCE and not _EACH.search(clause.text) and not _IN_PART.search(clause.text) and shared_by_all(place, sentence):
            said.add(WHOLE)
        elif _EACH_BOLT.search(clause.text) or _ANY_BOLT.search(clause.text) and re.match(r"\s*(?:each|apiece)\b", clause.after, re.I):
            said.add(None if re.search(r"\bhalf\b", clause.text, re.I) else BOLT)
        elif dims == LINE:
            said.add(None if not whole(place, sentence, False, True) or re.search(r"\bhalf\b|\b(?:each|every|either)\s+(?!(?:unit|mm|cm|m|in|inch|millimet\w+|met\w+)\b)", clause.text, re.I) else WIDTH)
        elif _EACH.search(clause.text):
            said.add(EACH_ONE)
        elif _IN_PART.search(clause.text):
            said.add(None)
        elif not _ANY_BOLT.search(sentence) or _IN_ALL.search(clause.text) or _HOW_MANY.search(clause.text) or _JOINT.search(clause.text) and not _ANY_BOLT.search(clause.text):
            said.add(WHOLE if whole(place, sentence, bool(_ANY_BOLT.search(sentence)), True) else None)
        else:
            said.add(None)
    return said.pop() if len(said) == 1 else None


def of_message(text: str, sentence: str, known: Known = lambda value, dims: frozenset()) -> Amount:
    """One number of the message with its unit as written: no working, and nothing the message does not write. The words round it, and the entries of a solver it
    went into, say whether it is a strength and whether it is of one bolt."""
    written = str(text).strip()
    try:
        reader, value, dims = _read(written, sentence, None)
    except NotWorked as why:
        raise Refused(f"{written!r}: {why}. An input is a result's id, or one number of the message with its unit as written") from None
    if reader.steps or not reader.sourced:
        raise Refused(f"{written!r} is not one number of the message: a step works it, so give each number under its own name")
    unit = reader.units[0] if reader.units else None
    entry = known(value, dims)
    places = [place for place in _numbers_said(sentence) if any(_alike(place.bare, own.bare) for own in _numbers_said(written))]
    strong = any("strength" in path for path in entry) or not entry and dims == STRESS and any(_STRENGTH.search(_clause(sentence, place).text) for place in places)
    half = "applied.on" in entry
    if any(path.endswith(".bolt_load") for path in entry):
        of = HALF_BOLT if half else BOLT
    elif "applied.force" in entry:
        of = HALF if half else WHOLE
    elif "applied.load" in entry:
        of = HALF_WIDTH if half else WIDTH
    else:
        of = on_what(places, sentence, dims) if dims in (FORCE, LINE) else None
    return Amount(value, dims, unit, written, None, of, strong, entry, any(_BOLTS_COUNTED.match(sentence[place.stop:]) for place in places))


def factor_of(text: str, sentence: str) -> float:
    written = str(text).strip()
    percent = written.endswith("%")
    found = factor_written(written.rstrip("% ") if percent else written, "%" if percent else None, sentence)
    if found is None:
        raise Refused(f"{written!r} is not a factor the message states")
    if found < 1:
        raise Refused(f"a factor of {found:g} would make the part read stronger than it is: a factor of safety is 1 or more")
    return found


@dataclass(frozen=True)
class Step:
    says: str  # what the AI is told of it
    takes: dict[str, str]  # its inputs, each with what it is; one whose words begin with "optional" may be left out
    work: Callable[[dict[str, Any], str], list[Row]]


def _hold(what: dict[str, Amount], *same: str) -> None:
    dims = {what[name].dims for name in same}
    if len(dims) > 1:
        raise Refused(f"{' and '.join(same)} have to be the same kind of value; they are {' and '.join(SAID.get(what[name].dims, 'another kind of value') for name in same)}")


def _is(what: dict[str, Amount], name: str, *dims: Any) -> None:
    if what[name].dims not in dims:
        raise Refused(f"{name} is {SAID.get(what[name].dims, 'another kind of value')}, and has to be {' or '.join(SAID.get(d, 'another kind of value') for d in dims)}")


def _out(value: float, unit: str | None) -> float:
    return value / (unit_of(unit)[0] if unit else 1.0)


def _once(amount: Amount, factor: float | None) -> None:
    if factor and amount.factored:
        raise Refused(f"{amount.row.id} has a factor of safety in it already: it is counted once")


def _with(factor: float | None) -> str:
    return f"with the factor of {factor:g} counted" if factor else "with no factor of safety counted"


def _count(what: dict[str, Any], sid: str) -> list[Row]:
    needed, each, factor = what["needed"], what["each"], what.get("factor")
    _hold(what, "needed", "each")
    for one in (needed, each):
        _once(one, factor)
    if needed.factored and each.factored:
        raise Refused("both have a factor of safety in them already: it is counted once")
    if needed.value <= 0 or each.value <= 0:
        raise Refused("both have to be more than nothing")
    if needed.dims == FORCE:
        if (needed.of, each.of) not in ((WHOLE, BOLT), (HALF, HALF_BOLT)) and not (needed.of == WHOLE and each.of == EACH_ONE and each.row is None):
            raise Refused(f"needed is the load on the whole joint, and each is what one of them carries; {_stands(needed)}, and {_stands(each)}. {ASK_THE_SOLVER}")
    elif needed.dims == LINE:
        _alike_of(needed, each)
    ratio = needed.value * (factor or 1.0) / each.value
    counted = f"with the factor of {factor:g} counted" if factor else "with the factor counted as named" if needed.factored or each.factored else "with no factor of safety counted"
    some = each.row is not None and ("could be checked" in each.row.name or "not checked" in each.row.name)  # what is not checked can only make it more
    plain = each.said if each.row is None else f"{shown(each.row.value, each.row.unit)} each ({each.row.name[0].lower()}{each.row.name[1:].split(', ')[0]})"
    alike = "the bolts taken as sharing it alike, " if needed.dims == FORCE and each.of == BOLT else ""
    return [Row(f"{sid}.count", f"{'Number needed, at least' if some else 'Least whole number needed'}, {counted}: {needed.said} over {plain}, {alike}rounded up", float(math.ceil(ratio * (1 - 1e-9))), None, "count")]


def _allowed(what: dict[str, Any], sid: str) -> list[Row]:
    of, factor = what["of"], what["factor"]
    _once(of, factor)
    if of.row is None or not is_capacity(of.row) or of.dims == NONE:
        raise Refused("of is a load or a stress a result says can be carried; a load that is there takes the factor in design_load, a reserve factor in margin")
    return [Row(f"{sid}.allowed", f"Allowed {_with(factor)}: {of.row.name[0].lower()}{of.row.name[1:].replace(', with no factor of safety counted', '')}, divided by {factor:g}", _out(of.value / factor, of.unit), of.unit, of.row.kind, of.row.of, True)]


ASK_THE_SOLVER = "Where the message does not say it, give the load to the solver under the entry it is meant as (applied.force for the whole joint, a row's bolt_load for one bolt) and use its results"


def _stands(one: Amount) -> str:
    return f"{one.said} is on {one.of or 'nothing the message names'}"


def _alike_of(one: Amount, other: Amount) -> None:
    """Two loads that are set against each other are on the same thing, and both say on what: the whole joint, half of it, one bolt, or a unit of width."""
    if one.of != other.of or one.of is None and one.dims in (FORCE, LINE):
        raise Refused(f"{_stands(one)}, and {_stands(other)}: use two that are on the same. {ASK_THE_SOLVER}")


def _margin(what: dict[str, Any], sid: str) -> list[Row]:
    factor = what.get("factor")
    if "reserve_factor" in what:
        if {"strength", "stress"} & set(what):
            raise Refused("give reserve_factor, or strength and stress, and not both")
        of = what["reserve_factor"]
        _once(of, factor)
        if of.row is None or not of.row.id.endswith("reserve_factor"):
            raise Refused("reserve_factor is a result whose id ends in reserve_factor")
        ratio, said = of.value, re.sub(r"^Reserve factor(?:: | for | on |, )|, with no factor of safety counted$", "", of.row.name)
    elif {"strength", "stress"} <= set(what):
        strength, stress = what["strength"], what["stress"]
        _hold(what, "strength", "stress")
        _is(what, "strength", FORCE, LINE, STRESS)
        for one in (strength, stress):
            _once(one, factor)
        if strength.factored and stress.factored:
            raise Refused("both have a factor of safety in them already: it is counted once")
        if stress.value <= 0 or strength.value <= 0:
            raise Refused("both have to be more than nothing")
        if strength.row and not is_capacity(strength.row) or stress.strong or stress.row and stress.row.kind not in ("force", "load per width", "stress"):
            raise Refused("strength is what can be carried, and stress is what is there under the load")
        if strength.row is None and stress.row and strength.strong and strength.entry:
            raise Refused(f"{strength.said} went into a solver, which works its own reserve factor for it: give that one as reserve_factor")
        _alike_of(strength, stress)
        ratio, said = strength.value / stress.value, f"{strength.said} over {stress.said}"
    else:
        raise Refused("a margin needs reserve_factor, or strength and stress")
    counted = _with(factor)
    if not factor and any(isinstance(one, Amount) and one.factored for one in what.values()):
        counted = "with the factor counted as named"
    ratio /= factor or 1.0
    return [Row(f"{sid}.reserve_factor", f"Reserve factor, {counted}: {said}", ratio, None, "ratio", None, True), Row(f"{sid}.margin", f"Margin of safety, {counted}: {said}", ratio - 1, None, "margin", None, True)]


def _design_load(what: dict[str, Any], sid: str) -> list[Row]:
    load, factor = what["load"], what["factor"]
    _is(what, "load", FORCE, LINE, STRESS)
    _once(load, factor)
    if load.row and is_capacity(load.row):
        raise Refused(f"{load.row.id} is what can be carried: a factor divides it, in the step allowed")
    if load.strong:
        raise Refused(f"{load.said} is a strength: a factor divides it, and is given to the step margin")
    return [Row(f"{sid}.load", f"Load with the factor of {factor:g} on it: {load.said}, times {factor:g}", _out(load.value * factor, load.unit), load.unit, KIND_OF[load.dims], load.of)]


def _unit_like(force: str | None, inches: bool) -> bool:
    return bool(force and force.split("/")[0].lower().strip() in ("lb", "lbs", "lbf", "kip", "kips", "psi", "ksi", "msi")) or inches


def _american(*amounts: Amount) -> bool:
    return any(_unit_like(one.unit, (one.unit or "").lower().strip('."') in ("in", "inch", "inches", "")) and one.unit for one in amounts)


def _made(value: float, dims: Any, *of: Amount) -> tuple[float, str]:
    """A value worked from others, in the unit of their own system."""
    unit = {FORCE: ("N", "lb"), LINE: ("N/mm", "lb/in"), STRESS: ("MPa", "ksi"), LENGTH: ("mm", "in")}[dims][_american(*of)]
    return _out(value, unit), unit


def _product(name: str, one: str, two: str, first: Any, second: Any, gives: Any, over: bool, kind: str, on: str | None, says: str) -> Callable:
    def work(what: dict[str, Any], sid: str) -> list[Row]:
        a, b = what[one], what[two]
        _is(what, one, *(first if isinstance(first, list) else [first]))
        _is(what, two, second)
        if one == "per_width" and a.of != WIDTH or one == "total" and a.of != WHOLE:
            raise Refused(f"{one} is a load on {'each unit of width' if one == 'per_width' else 'the whole joint'}, and {_stands(a)}. {ASK_THE_SOLVER}")
        if b.value <= 0:
            raise Refused(f"{two} has to be more than nothing")
        value, unit = _made(a.value / b.value if over else a.value * b.value, gives, a, b)
        return [Row(f"{sid}.{name}", f"{says}: {a.said}, {'divided by' if over else 'times'} {b.said}", value, unit, kind, on)]
    return work


def _share(what: dict[str, Any], sid: str) -> list[Row]:
    total, count = what["total"], what["count"]
    _is(what, "total", FORCE)
    _is(what, "count", NONE)
    if total.of != WHOLE:
        raise Refused(f"total is a load on the whole joint, and {_stands(total)}. {ASK_THE_SOLVER}")
    if count.value < 1 or abs(count.value - round(count.value)) > 1e-9:
        raise Refused("count is a whole number")
    return [Row(f"{sid}.share", f"Load on each of {count.value:.0f}, shared alike: {total.said}, divided by {count.value:.0f}", _out(total.value / count.value, total.unit), total.unit, "force", BOLT if count.bolts or count.row and BOLT in count.row.name else EACH_ONE)]


def _shear_modulus(what: dict[str, Any], sid: str) -> list[Row]:
    modulus, ratio = what["modulus"], what["poisson"]
    _is(what, "modulus", STRESS)
    _is(what, "poisson", NONE)
    if not -1 < ratio.value <= 0.5:
        raise Refused("Poisson's ratio of a material that is alike in every direction is between -1 and 0.5")
    return [Row(f"{sid}.shear_modulus", f"Shear modulus of a material alike in every direction: {modulus.said}, over twice one plus Poisson's ratio, {ratio.said}", _out(modulus.value / (2 * (1 + ratio.value)), modulus.unit), modulus.unit, "modulus")]


def _overlap(what: dict[str, Any], sid: str) -> list[Row]:
    load, strength, bonds, factor = what["load"], what["strength"], what["bonds"], what.get("factor")
    value, unit = _made(load.value * (factor or 1.0) / strength.value / bonds, LENGTH, load, strength)
    return [Row(f"{sid}.overlap", name_of(load.said, strength.said, bonds, factor, _with(factor), what["text"]), value, unit, NEEDED)]


def _fit_overlap(what: dict[str, Any], sentence: str) -> dict[str, Any]:
    """What goes into an overlap, held to the message's own words."""
    _is(what, "load", LINE)
    _is(what, "strength", STRESS)
    if what["load"].value <= 0 or what["strength"].value <= 0:
        raise Refused("both have to be more than nothing")
    if why := unfit(what["load"], what["strength"], what.get("factor"), sentence):
        raise Refused(why)
    load = replace(what["load"], of=on_the_width(what["load"], sentence))
    if load.of != WIDTH:
        raise Refused(f"load is a load on each unit of the whole joint's width, and {_stands(load)}. {ASK_THE_SOLVER}")
    bonds, why = bonds_of(what["bonds"], sentence)
    if why:
        raise Refused(why)
    if not bonds:
        raise Asked("whether one bond carries the load, as in a single lap, or two share it, as in a double lap")
    return what | {"load": load, "bonds": bonds, "text": sentence}


def _ratio(what: dict[str, Any], sid: str) -> list[Row]:
    of, over = what["of"], what["over"]
    _hold(what, "of", "over")
    if not over.value:
        raise Refused("over is nothing")
    if of.row and over.row and of.row.kind != over.row.kind:
        raise Refused(f"of and over have to be the same kind of value; they are a {of.row.kind} and a {over.row.kind}")
    if of.strong != over.strong:
        raise Refused("one is what can be carried and the other is not: that is a reserve factor, which the step margin works, with the factor of safety")
    if of.strong:
        if of.factored != over.factored:
            raise Refused("one has a factor of safety in it and the other has none: set two alike against each other")
    if of.dims in (FORCE, LINE) and of.dims == over.dims:
        _alike_of(of, over)
    # a number of the message that nothing says the kind of may be an allowable: its ratio is held to the factor as a margin is
    unnamed = any(one.row is None and not one.strong and not any("modulus" in path for path in one.entry) for one in (of, over)) and of.dims in (FORCE, LINE, STRESS)
    tail, both = ", with no factor of safety counted" if unnamed else "", f"{of.said}, over {over.said}"
    return [Row(f"{sid}.ratio", f"Ratio{tail}: {both}", of.value / over.value, None, "ratio", None, unnamed),
            Row(f"{sid}.percent", f"Change in percent{tail}, from {over.said}, to {of.said}", 100 * (of.value / over.value - 1), "%", "change", None, unnamed)]


FACTOR = "the factor of safety, as the message writes it (1.5, or 50 %)"
STEPS: dict[str, Step] = {
    "count": Step("how many are needed (bolts, rivets, plies): the whole over what each one gives, rounded up to a whole number", {
        "needed": "the whole that has to be carried or matched", "each": "what one of them carries or gives, the least there is", "factor": f"optional: {FACTOR}"}, _count),
    "allowed": Step("a load or a stress that can be carried, divided by the factor of safety", {"of": "the id of the result that says what can be carried", "factor": FACTOR}, _allowed),
    "margin": Step("a reserve factor and a margin of safety, from a result's reserve factor or from a strength and the stress (or a load carried and the load there)", {
        "reserve_factor": "optional: the id of a reserve factor with no factor of safety in it", "strength": "optional: what can be carried", "stress": "optional: what is there", "factor": f"optional: {FACTOR}"}, _margin),
    "design_load": Step("a load that is there, times the factor of safety", {"load": "the load", "factor": FACTOR}, _design_load),
    "total": Step("the whole load from the load for each unit of width", {"per_width": "a load for each unit of width", "width": "the width"},
                  _product("total", "per_width", "width", LINE, LENGTH, FORCE, False, "force", WHOLE, "Load on the whole width")),
    "per_width": Step("the load for each unit of width from the whole load", {"total": "the load on the whole joint", "width": "the width"},
                      _product("per_width", "total", "width", FORCE, LENGTH, LINE, True, "load per width", WIDTH, "Load for each unit of width")),
    "stress_load": Step("the load for each unit of width that a stress makes", {"stress": "the stress", "thickness": "the thickness it is in"},
                        _product("load", "stress", "thickness", STRESS, LENGTH, LINE, False, "load per width", WIDTH, "Load for each unit of width")),
    "load_stress": Step("the average stress that a load for each unit of width makes", {"load": "the load for each unit of width", "thickness": "the thickness it is in"},
                        _product("stress", "load", "thickness", LINE, LENGTH, STRESS, True, "stress", None, "Average stress")),
    "stiffness": Step("a modulus times a thickness", {"modulus": "the modulus", "thickness": "the thickness"},
                      _product("stiffness", "modulus", "thickness", STRESS, LENGTH, LINE, False, "stiffness", WIDTH, "Modulus times thickness")),
    "share": Step("the load on each of several, where they share it alike", {"total": "the load on the whole joint", "count": "how many"}, _share),
    "shear_modulus": Step("the shear modulus of a material alike in every direction", {"modulus": "its modulus", "poisson": "its Poisson's ratio"}, _shear_modulus),
    "overlap": Step("the least overlap length a bonded lap needs for its load, on the average shear stress alone; only where the message asks for the length", {
        "load": "the load for each unit of the whole joint's width, with no factor in it", "strength": "what the message says the adhesive may carry in shear", "bonds": "1 or 2: the bonds that share the load, as the message says", "factor": f"optional: {FACTOR}"}, _overlap),
    "ratio": Step("one value over another of the same kind, and the change between them in percent; never what can be carried over what is there, which is a margin", {"of": "the value", "over": "the value it is set against"}, _ratio),
}


def take(name: str, given: dict[str, str], rows: dict[str, Row], sentence: str, sid: str, known: Known = lambda value, dims: frozenset()) -> tuple[list[Row], dict[str, Any]]:
    """A step worked: its rows, and what went into it by name. Raises `Refused`."""
    step = STEPS.get(name)
    if step is None:
        raise Refused(f"{name!r} is no step; the steps are {', '.join(STEPS)}")
    if unknown := [key for key in given if key not in step.takes]:
        raise Refused(f"{name} takes {', '.join(step.takes)}, and not {', '.join(unknown)}")
    if short := [key for key, words in step.takes.items() if key not in given and not words.startswith("optional")]:
        raise Refused(f"{name} still needs {', '.join(short)}")
    what: dict[str, Any] = {}
    for key, text in given.items():
        if key == "factor":
            what[key] = factor_of(text, sentence)
        elif key == "bonds":
            what[key] = text
        elif str(text).strip() in rows:
            what[key] = of_row(rows[str(text).strip()])
        else:
            what[key] = of_message(text, sentence, known)
    if row := next((one.row for one in what.values() if isinstance(one, Amount) and one.row and one.row.kind == NEEDED), None):
        raise Refused(f"{row.id} is the least length there may be, and goes into no other step")
    if name == "overlap":
        what = _fit_overlap(what, sentence)
    made = step.work(what, sid)
    if any(isinstance(row.value, float) and not math.isfinite(row.value) for row in made):
        raise Refused("it gives no number")
    if name in ("total", "per_width", "stress_load", "load_stress", "share") and any(isinstance(one, Amount) and one.strong for one in what.values()):
        made = [replace(row, carries=True) for row in made]  # a load that can be carried, in another form, still takes the factor
    return made, what


__all__ = ["Amount", "Asked", "Refused", "STEPS", "Step", "counts_factor", "is_capacity", "moves", "shown", "take"]
