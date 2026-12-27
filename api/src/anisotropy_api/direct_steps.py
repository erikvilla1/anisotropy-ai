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

from .bolted_words import factor_written
from .direct_rows import BOLT, HALF_BOLT, WHOLE, WIDTH, Row
from .worked_values import NONE, SAID, NotWorked, _read, unit_of

_dim = lambda force, length: (Fraction(force), Fraction(length), Fraction(0))  # noqa: E731
FORCE, LINE, STRESS, LENGTH = _dim(1, 0), _dim(1, -1), _dim(1, -2), _dim(0, 1)
KIND_OF = {FORCE: "force", LINE: "load per width", STRESS: "stress", LENGTH: "length", NONE: "ratio"}


class Refused(ValueError):
    """Why a step is not worked, in words for the AI's next try."""


@dataclass(frozen=True)
class Amount:
    """What goes into a step: its value in SI with its dimensions, the unit it is shown in, how it is named, and the row it is where it is one."""

    value: float
    dims: Any
    unit: str | None
    said: str
    row: Row | None = None

    @property
    def factored(self) -> bool:
        return self.row is not None and counts_factor(self.row)


def counts_factor(row: Row) -> bool:
    """Whether a result has a factor of safety in it already: its name says so."""
    return "with the factor of" in row.name


def is_capacity(row: Row) -> bool:
    """Whether a result is what something can carry, or how much is left of it, and so moves with a factor of safety: not a load or a stress that is there."""
    return row.carries


def shown(value: float, unit: str | None) -> str:
    return f"{value:.4g}{f' {unit}' if unit else ''}" if abs(value) < 1000 else f"{value:.0f}{f' {unit}' if unit else ''}"


def of_row(row: Row) -> Amount:
    if isinstance(row.value, str):
        raise Refused(f"{row.id} is a word and no number")
    unit = unit_of(row.unit) if row.unit else (1.0, NONE)
    if unit is None:
        raise Refused(f"{row.id} is in {row.unit}, which no step takes")
    return Amount(row.value * unit[0], unit[1], row.unit, f"{row.name[0].lower()}{row.name[1:]}, {shown(row.value, row.unit)}", row)


def of_message(text: str, sentence: str) -> Amount:
    """One number of the message with its unit as written: no working, and nothing the message does not write."""
    written = str(text).strip()
    try:
        reader, value, dims = _read(written, sentence, None)
    except NotWorked as why:
        raise Refused(f"{written!r}: {why}. An input is a result's id, or one number of the message with its unit as written") from None
    if reader.steps or not reader.sourced:
        raise Refused(f"{written!r} is not one number of the message: a step works it, so give each number under its own name")
    unit = reader.units[0] if reader.units else None
    return Amount(value, dims, unit, written)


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
    if needed.row and needed.row.of == BOLT or each.row and each.row.of == WHOLE:
        raise Refused("needed is the whole, and each is what one of them carries")
    if needed.row and each.row and ("half" in (needed.row.of or "")) != ("half" in (each.row.of or "")) or each.row and each.row.of == HALF_BOLT and not needed.row:
        raise Refused("one of them is of half of the joint and the other of the whole: use the results of the whole joint")
    ratio = needed.value * (factor or 1.0) / each.value
    counted = f"with the factor of {factor:g} counted" if factor else "with the factor counted as named" if needed.factored or each.factored else "with no factor of safety counted"
    some = each.row is not None and ("could be checked" in each.row.name or "not checked" in each.row.name)  # what is not checked can only make it more
    plain = each.said if each.row is None else f"{shown(each.row.value, each.row.unit)} each ({each.row.name[0].lower()}{each.row.name[1:].split(', ')[0]})"
    return [Row(f"{sid}.count", f"{'Number needed, at least' if some else 'Least whole number needed'}, {counted}: {needed.said} over {plain}, rounded up", float(math.ceil(ratio * (1 - 1e-9))), None, "count")]


def _allowed(what: dict[str, Any], sid: str) -> list[Row]:
    of, factor = what["of"], what["factor"]
    _once(of, factor)
    if of.row is None or not is_capacity(of.row) or of.dims == NONE:
        raise Refused("of is a load or a stress a result says can be carried; a load that is there takes the factor in design_load, a reserve factor in margin")
    return [Row(f"{sid}.allowed", f"Allowed {_with(factor)}: {of.row.name[0].lower()}{of.row.name[1:].replace(', with no factor of safety counted', '')}, divided by {factor:g}", _out(of.value / factor, of.unit), of.unit, of.row.kind, of.row.of, True)]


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
        for one in (strength, stress):
            _once(one, factor)
        if stress.value <= 0 or strength.value <= 0:
            raise Refused("both have to be more than nothing")
        if strength.row and not is_capacity(strength.row) or stress.row and is_capacity(stress.row):
            raise Refused("strength is what can be carried, and stress is what is there under the load")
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
    return [Row(f"{sid}.load", f"Load with the factor of {factor:g} on it: {load.said}, times {factor:g}", _out(load.value * factor, load.unit), load.unit, KIND_OF[load.dims], load.row.of if load.row else None)]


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
        if one == "per_width" and a.row and a.row.of != WIDTH or one == "total" and a.row and a.row.of != WHOLE:
            raise Refused(f"{a.row.id} is not a load on {'each unit of width' if one == 'per_width' else 'the whole joint'}")
        if b.value <= 0:
            raise Refused(f"{two} has to be more than nothing")
        value, unit = _made(a.value / b.value if over else a.value * b.value, gives, a, b)
        return [Row(f"{sid}.{name}", f"{says}: {a.said}, {'divided by' if over else 'times'} {b.said}", value, unit, kind, on)]
    return work


def _share(what: dict[str, Any], sid: str) -> list[Row]:
    total, count = what["total"], what["count"]
    _is(what, "total", FORCE)
    _is(what, "count", NONE)
    if total.row and total.row.of != WHOLE:
        raise Refused(f"{total.row.id} is not a load on the whole joint")
    if count.value < 1 or abs(count.value - round(count.value)) > 1e-9:
        raise Refused("count is a whole number")
    return [Row(f"{sid}.share", f"Load on each of {count.value:.0f}, shared alike: {total.said}, divided by {count.value:.0f}", _out(total.value / count.value, total.unit), total.unit, "force", BOLT)]


def _shear_modulus(what: dict[str, Any], sid: str) -> list[Row]:
    modulus, ratio = what["modulus"], what["poisson"]
    _is(what, "modulus", STRESS)
    _is(what, "poisson", NONE)
    if not -1 < ratio.value <= 0.5:
        raise Refused("Poisson's ratio of a material that is alike in every direction is between -1 and 0.5")
    return [Row(f"{sid}.shear_modulus", f"Shear modulus of a material alike in every direction: {modulus.said}, over twice one plus Poisson's ratio, {ratio.said}", _out(modulus.value / (2 * (1 + ratio.value)), modulus.unit), modulus.unit, "modulus")]


def _ratio(what: dict[str, Any], sid: str) -> list[Row]:
    of, over = what["of"], what["over"]
    _hold(what, "of", "over")
    if not over.value:
        raise Refused("over is nothing")
    both = f"{of.said}, over {over.said}"
    return [Row(f"{sid}.ratio", f"Ratio: {both}", of.value / over.value, None, "ratio"), Row(f"{sid}.percent", f"Change in percent from {over.said}, to {of.said}", 100 * (of.value / over.value - 1), "%", "change")]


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
    "ratio": Step("one value over another of the same kind, and the change between them in percent", {"of": "the value", "over": "the value it is set against"}, _ratio),
}


def take(name: str, given: dict[str, str], rows: dict[str, Row], sentence: str, sid: str) -> tuple[list[Row], dict[str, Any]]:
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
        elif str(text).strip() in rows:
            what[key] = of_row(rows[str(text).strip()])
        else:
            what[key] = of_message(text, sentence)
    made = step.work(what, sid)
    if any(isinstance(row.value, float) and not math.isfinite(row.value) for row in made):
        raise Refused("it gives no number")
    if name in ("total", "per_width", "stress_load", "load_stress", "share") and any(isinstance(one, Amount) and one.row and one.row.carries for one in what.values()):
        made = [replace(row, carries=True) for row in made]  # a load that can be carried, in another form, still takes the factor
    return made, what


__all__ = ["Amount", "Refused", "STEPS", "Step", "counts_factor", "is_capacity", "shown", "take"]
