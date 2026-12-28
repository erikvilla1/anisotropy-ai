"""The Verification agent's work in code (ADR-0221): a result held against a target the engineer states.

An engineer says what a result should read ("the test gave 13.1 mm at the tip, match it within 5 %"). The work has three parts, and
the model has a hand in the first alone:

1. **The pass rule, proposed up front.** One call to the model (the agent's file, `api/specialists/verification/specialist.md`, its
   words under `## target`) reads the sentence into typed targets: which value of the result is meant, by name and place from those on
   offer, and quotes of the sentence for the value, the tolerance and the whole statement. Code reads every number from those quotes by
   fixed tables of units, refuses what it cannot read, and writes the rule's lines. A tolerance the sentence does not state is proposed
   by the kind of source (`PROPOSED_PERCENT`) and said to be proposed. Nothing is compared until the engineer confirms the rule: a
   rule chosen after the numbers are seen is no rule.
2. **The comparison.** Code reads the result at each target's place, in the target's unit, and says inside or outside. The rule passes
   when every line holds; a match on one line while another moved out is not a match.
3. **The causes of a gap, in a fixed order, and one fix a round** (`CHECKS`). Each check reads the model and the result's own checks
   (its `standing`, ADR-0186) and ends `clear`, `suspect`, `to confirm` (only the engineer can tell) or `not run`. The first suspect
   check gives the round's one fix: a question to the engineer, or a typed step an agent that owns it carries out after approval. With
   no suspect, the first check that was not run and can be is offered. With neither, the answer is `cannot match`, with the gap that
   remains, what was checked and what only the engineer can confirm. That is a valid answer, and so is the round limit (`MAX_ROUNDS`).

What never happens here, by construction: no number is written by a model (the rule's are parsed from the engineer's quotes, the
result's are the solve's); no fix is chosen because it would move the result toward the target (a fix's grounds are a check of the
model that holds whatever the target is; the target only shows that something is off); no fix changes a material's values, a load, a
support or the target (`FIXES` holds runs that test a doubt, and questions); and the model never judges its own reading (code checks
it, and the engineer confirms the rule).

This module is pure: it calls no route and keeps nothing. A part's result is read today (`anisotropy.part-result.v1`); another kind
of project adds its readers to `QUANTITIES` and its checks to `CHECKS`.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from . import account, specialists
from .planner import MAX_QUESTION, NOT_A_QUESTION, _billed, asked_back_reason, quotes, reason_of, said_back
from .proposals import MAX_QUOTE, _plain

AGENT = "verification"
CALL = "target"  # the agent's own call: its words in its file under `## target`
RULE_SCHEMA = "anisotropy.pass-rule.v1"
ROUND_SCHEMA = "anisotropy.verification-round.v1"
RESULT_SCHEMA = "anisotropy.part-result.v1"
MAX_TARGETS = 6  # the lines one pass rule holds
MAX_ROUNDS = 3  # the rounds one verification takes; the last one's gap is said as it stands
MAX_ASK = 2000
MAX_ARTICLE = 6  # what a sentence says of the article its target comes from, at most: its loads and how it was held
# What a sentence may say of the article the target comes from, that code can hold against the model: a load, by its amount, and a
# support, by being named. Each is a quote; nothing here is the model's reading of a number.
ARTICLE = {"load": "a load the target was measured or calculated under, stated with its amount and unit",
           "support": "one way the article was held: one entry for each edge or point the sentence says was held"}
LOAD_NEAR = 0.01  # how near a stated load is to one of the model's to be the same load
# Where a target's value comes from, as the model names it and as a line says it.
SOURCES = {"test": "a test's value", "hand_calculation": "a hand calculation's value", "reference": "a reference's value",
           "another_solver": "another solver's value", "not_said": "the value you gave"}
# The tolerance proposed, in per cent of the target, when the sentence states none: by the kind of source. A proposal, said as one on
# the rule's line, and the engineer's to change before confirming (ADR-0221: chosen as round numbers, with no evidence yet).
PROPOSED_PERCENT = {"test": Decimal(5), "hand_calculation": Decimal(2), "reference": Decimal(1), "another_solver": Decimal(1),
                    "not_said": Decimal(5)}
FACES = {"side_a": "toward side A", "side_b": "toward side B"}  # a ply's two faces, as a part-result names them
VERDICTS = ("clear", "suspect", "to confirm", "not run")
STATES = ("matched", "fix", "ask", "cannot match", "round limit", "cannot compare")
ENDED = ("matched", "cannot match", "round limit", "cannot compare")  # a round's states after which no further round is offered
SITUATIONS = ("matched", "matched-with-cautions", "unit-factor", "opposite-sign", "load-differs", "support-not-in-model", "not-held",
              "study-not-run", "not-settled",
              "at-a-singular-point", "our-solvers-differ", "moved-away", "cannot-match", "round-limit")
UNIT_NEAR = 0.02  # how near the ratio of the two values is to a unit's factor to be asked about

# ----------------------------------------------------------------------------------------------- units, by fixed tables

LENGTH = {"mm": Decimal(1), "cm": Decimal(10), "m": Decimal(1000), "in": Decimal("25.4"), "inch": Decimal("25.4"),
          "inches": Decimal("25.4"), "um": Decimal("0.001"), "µm": Decimal("0.001"), "μm": Decimal("0.001")}  # as millimetres
STRESS = {"mpa": Decimal(1), "gpa": Decimal(1000), "kpa": Decimal("0.001"), "pa": Decimal("0.000001"),
          "psi": Decimal("0.006894757293168"), "ksi": Decimal("6.894757293168"), "n/mm2": Decimal(1), "n/mm^2": Decimal(1)}  # as MPa
FORCE = {"n": Decimal(1), "kn": Decimal(1000), "lbf": Decimal("4.4482216152605"), "kip": Decimal("4448.2216152605")}  # as newtons
UNITS: dict[str, dict[str, Decimal]] = {"length": LENGTH, "stress": STRESS, "force": FORCE, "ratio": {}}
RESULT_UNIT = {"length": "mm", "stress": "MPa", "force": "N", "ratio": ""}  # the unit a part-result holds each dimension in
DIMENSION_WORDS = {"length": "a length", "stress": "a stress", "force": "a force", "ratio": "a number with no unit"}
WRITTEN = {"mpa": "MPa", "gpa": "GPa", "kpa": "kPa", "pa": "Pa", "n": "N", "kn": "kN", "n/mm2": "N/mm2", "n/mm^2": "N/mm^2"}
_VALUE = re.compile(r"(?<![\w.])([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?)\s*(%|per\s*cent|percent|[a-zµμ]+(?:/[a-z]+(?:\^?\d)?)?)?")
# The factors a slip of units leaves between two values of one quantity, each with what it is the ratio of. A linear result scales with
# its loads, so a load's slip shows in a displacement or a stress as the load's own factor; a length's slip may show squared or cubed.
FACTORS: tuple[tuple[float, str], ...] = (
    (25.4, "an inch to a millimetre"), (25.4 ** 2, "an inch to a millimetre, squared"), (25.4 ** 3, "an inch to a millimetre, cubed"),
    (10.0, "a centimetre to a millimetre, or one decimal place"), (1000.0, "a metre to a millimetre, a kilonewton to a newton or a gigapascal to a megapascal"),
    (1.0e6, "a megapascal to a pascal"), (4.4482216152605, "a pound-force to a newton"), (9.80665, "a kilogram's weight to a newton"),
    (6.894757293168, "a ksi to a megapascal"), (145.0377377, "a megapascal to a psi"))


class RuleRefused(ValueError):
    """A pass rule that cannot be read, with the reason in words an engineer reads."""


def _number(text: str) -> Decimal | None:
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _sig(value: float, digits: int = 4) -> str:
    """A number as a line prints it: to `digits` significant figures, with no exponent between a thousandth and ten million."""
    if value == 0 or not math.isfinite(value):
        return "0" if value == 0 else str(value)
    size = abs(value)
    if 1e-3 <= size < 1e7:
        decimals = max(0, digits - 1 - math.floor(math.log10(size)))
        text = f"{value:.{decimals}f}"
        return text.rstrip("0").rstrip(".") if "." in text else text
    return f"{value:.{digits - 1}e}"


def _percent(value: float) -> str:
    return f"{value:+.2g} %" if abs(value) < 1 else f"{value:+.1f} %" if abs(value) < 100 else f"{value:+.3g} %"


@dataclass(frozen=True)
class Stated:
    """A value as a quote writes it: the number, the unit as written (`%` for a per cent, none for a bare number) and its span."""

    number: Decimal
    unit: str | None
    shown: str


def stated_in(quote: str) -> list[Stated]:
    """Every number a quote writes, each with the unit written after it, in order. A word after a number that is no unit of any table
    (a noun: "5 plies") is left off, and the number is then bare."""
    plain = _plain(quote)
    found: list[Stated] = []
    for match in _VALUE.finditer(plain):
        number = _number(match.group(1))
        if number is None:
            continue
        unit = match.group(2)
        if unit is not None:
            unit = re.sub(r"\s+", "", unit)
            unit = "%" if unit in ("%", "percent") else unit
            if unit != "%" and not any(unit in table for table in UNITS.values()):
                unit = None
        shown = match.group(1) + ("" if unit is None else " %" if unit == "%" else " " + WRITTEN.get(unit, unit))
        found.append(Stated(number, unit, shown))
    return found


# ----------------------------------------------------------------------------------------------- what a result reads

@dataclass(frozen=True)
class Quantity:
    """A value a result can be asked for: its name, its words, its dimension, where it is read (`part`, `wall`, `probe`, `support`),
    whether a ply and a face go with it, whether it has a sign, and the mesh study's name for it when the study follows it."""

    name: str
    words: str
    dimension: str
    read_at: tuple[str, ...]
    ply: bool = False
    signed: bool = False
    component: int | None = None


_AXES = ("x", "y", "z")
QUANTITIES: dict[str, Quantity] = {q.name: q for q in (
    Quantity("largest_displacement", "the largest displacement of the part", "length", ("part",)),
    *(Quantity(f"displacement_{a}", f"how far a point read moves along {a}", "length", ("probe",), signed=True, component=c)
      for c, a in enumerate(_AXES)),
    Quantity("displacement_size", "how far a point read moves in all, whatever the direction", "length", ("probe",)),
    Quantity("lowest_strength_ratio", "the lowest strength ratio: of the part, of one wall, or through the plies at a point read", "ratio",
             ("part", "wall", "probe")),
    Quantity("stress_along_fibres", "a ply's stress along its fibres at a point read", "stress", ("probe",), ply=True, signed=True, component=0),
    Quantity("stress_across_fibres", "a ply's stress across its fibres at a point read", "stress", ("probe",), ply=True, signed=True, component=1),
    Quantity("shear_stress_in_fibre_axes", "a ply's in-plane shear stress in its own fibre axes at a point read", "stress", ("probe",), ply=True,
             signed=True, component=2),
    Quantity("stress_along_0", "a ply's stress along the wall's 0 degree direction at a point read", "stress", ("probe",), ply=True, signed=True,
             component=0),
    Quantity("stress_along_90", "a ply's stress along the wall's 90 degree direction at a point read", "stress", ("probe",), ply=True, signed=True,
             component=1),
    Quantity("shear_stress_in_wall_axes", "a ply's in-plane shear stress in the wall's 0 and 90 degree directions at a point read", "stress",
             ("probe",), ply=True, signed=True, component=2),
    Quantity("reaction_force", "the size of a support's reaction force", "force", ("support",)),
    *(Quantity(f"reaction_{a}", f"a support's reaction force along {a}", "force", ("support",), signed=True, component=c)
      for c, a in enumerate(_AXES)),
)}
_WALL_AXES = ("stress_along_0", "stress_along_90", "shear_stress_in_wall_axes")
READ_AT_WORDS = {"part": "the part", "wall": "a wall", "probe": "a point read", "support": "a support"}


def _finite(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _vector(value: Any) -> tuple[float, float, float] | None:
    if not isinstance(value, list) or len(value) != 3:
        return None
    found = [_finite(v) for v in value]
    return None if any(v is None for v in found) else (found[0], found[1], found[2])  # type: ignore[return-value]


def _listed(result: dict[str, Any], key: str) -> list[dict[str, Any]]:
    found = result.get(key)
    return [entry for entry in found if isinstance(entry, dict)] if isinstance(found, list) else []


def _by_id(result: dict[str, Any], key: str, ident: str) -> dict[str, Any] | None:
    return next((entry for entry in _listed(result, key) if entry.get("id") == ident), None)


def _point(at: Any) -> str:
    found = _vector(at)
    return "" if found is None else "at (" + ", ".join(_sig(v, 6) for v in found) + ") mm"


def offer_of(result: dict[str, Any]) -> dict[str, Any]:
    """What of a result a target may name, as the model is shown it and as the checks read it: its walls, its points read and its
    supports by id, a point with its wall, its place and how many plies lie under it. No value of the result, and no name."""
    probes = []
    for probe in _listed(result, "probes"):
        plies = probe.get("plies") if isinstance(probe.get("plies"), list) else []
        probes.append({"id": probe.get("id"), "wall": probe.get("wall"), "at_mm": probe.get("at_mm"), "plies": len(plies)})
    return {"walls": [{"id": w.get("id")} for w in _listed(result, "walls")], "points_read": probes,
            "supports": [{"id": s.get("id"), "holds": s.get("holds")} for s in _listed(result, "supports")]}


def _place_kind(offer: dict[str, Any], at: str) -> str | None:
    if at == "part":
        return "part"
    for key, kind in (("walls", "wall"), ("points_read", "probe"), ("supports", "support")):
        if any(entry.get("id") == at for entry in offer[key]):
            return kind
    return None


def what_of(target: dict[str, Any], result: dict[str, Any]) -> str:
    """A target's value in words, with its place: what a line of the rule and of a comparison opens with."""
    quantity, at = QUANTITIES[target["quantity"]], target["at"]
    probe = _by_id(result, "probes", at)
    where = "" if probe is None else f" ({_point(probe.get('at_mm'))} on {probe.get('wall')})"
    name = quantity.name
    if name == "largest_displacement":
        return "The largest displacement of the part"
    if name == "displacement_size":
        return f"The movement of {at}{where}"
    if name.startswith("displacement_"):
        return f"The movement of {at} along {name[-1]}{where}"
    if name == "lowest_strength_ratio":
        return "The lowest strength ratio " + ("of the part" if at == "part" else f"through the plies at {at}{where}" if probe else f"of {at}")
    if name == "reaction_force":
        return f"The size of the reaction force at {at}"
    if name.startswith("reaction_"):
        return f"The reaction force along {name[-1]} at {at}"
    axes = {"stress_along_fibres": "along the fibres", "stress_across_fibres": "across the fibres", "shear_stress_in_fibre_axes": "in shear, in its fibre axes",
            "stress_along_0": "along the wall's 0 degree direction", "stress_along_90": "along the wall's 90 degree direction",
            "shear_stress_in_wall_axes": "in shear, in the wall's 0 and 90 degree directions"}[name]
    return f"The stress {axes} in ply {target['ply']}, on its face {FACES[target['face']]}, at {at}{where}"


def read_value(result: dict[str, Any], target: dict[str, Any]) -> tuple[float | None, str | None]:
    """The result's value for a target, in the result's own unit (`RESULT_UNIT`), or none with why in words: the result does not hold
    it, or holds it as not known from this model (a place with no finite value, FINDINGS lesson 4)."""
    quantity, at = QUANTITIES[target["quantity"]], target["at"]
    name = quantity.name
    if name == "largest_displacement":
        value = _finite((result.get("displacement") or {}).get("largest_mm"))
        return (value, None) if value is not None else (None, "this result holds no largest displacement")
    if "probe" in quantity.read_at and (probe := _by_id(result, "probes", at)) is not None:
        if name.startswith("displacement"):
            moved = _vector(probe.get("displacement_mm"))
            if moved is None:
                return None, f"this result holds no movement of {at}"
            return (math.sqrt(sum(v * v for v in moved)) if quantity.component is None else moved[quantity.component]), None
        if name == "lowest_strength_ratio":
            value = _finite(probe.get("lowest_strength_ratio"))
            return (value, None) if value is not None else (None, f"this result holds no strength ratio at {at}")
        ply = next((p for p in probe.get("plies") or [] if isinstance(p, dict) and p.get("ply") == target["ply"]), None)
        face = None if ply is None else next((f for f in ply.get("faces") or [] if isinstance(f, dict) and f.get("face") == FACES[target["face"]]), None)
        stress = None if face is None else _vector(face.get("stress_wall_MPa" if name in _WALL_AXES else "stress_MPa"))
        if stress is None:
            return None, f"this result holds no stress of ply {target['ply']} on that face at {at}"
        return stress[quantity.component or 0], None
    if name == "lowest_strength_ratio":
        if at == "part":
            ratios = [(w.get("id"), _finite(w.get("lowest_strength_ratio"))) for w in _listed(result, "walls")]
            known = [r for _, r in ratios if r is not None]
            first = result.get("first_ply_failure") if isinstance(result.get("first_ply_failure"), dict) else {}
            if not known or first.get("value_known") is False:
                return None, "the lowest strength ratio is not known from this model"
            return min(known), None
        wall = _by_id(result, "walls", at)
        value = None if wall is None else _finite(wall.get("lowest_strength_ratio"))
        return (value, None) if value is not None else (None, f"this result holds no strength ratio of {at}")
    if "support" in quantity.read_at and (support := _by_id(result, "supports", at)) is not None:
        force = _vector(support.get("force_N"))
        if force is None:
            return None, f"this result holds no reaction force at {at}"
        return (math.sqrt(sum(v * v for v in force)) if quantity.component is None else force[quantity.component]), None
    return None, f"this result holds nothing to read at {at}"


# ----------------------------------------------------------------------------------------------- the target call, and its checks

def view(sentence: str, offer: dict[str, Any], refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown to read a sentence into targets: the sentence, what of the result may be named (`offer_of`: ids and
    places, never a value), the values on offer with where each is read, and the kinds of source. With an answer of its own that the
    checks refused, that answer and the reasons."""
    shown = {"sentence": sentence, "result": offer, "most_targets": MAX_TARGETS,
             "values_on_offer": [{"name": q.name, "is": q.words, "unit": DIMENSION_WORDS[q.dimension],
                                  "read_at": " or ".join(READ_AT_WORDS[k] for k in q.read_at),
                                  **({"needs": "the ply's number, counted as the layup lists its plies from side A, and its face"} if q.ply else {})}
                                 for q in QUANTITIES.values()],
             "sources": [{"name": name, "is": words} for name, words in SOURCES.items()],
             "article": [{"kind": kind, "is": words} for kind, words in ARTICLE.items()]}
    if refused is not None:
        shown["refused"] = refused
    return shown


def schema(offer: dict[str, Any]) -> dict[str, Any]:
    places = ["part", *(str(entry["id"]) for key in ("walls", "points_read", "supports") for entry in offer[key])]
    target = {"type": "object", "additionalProperties": False,
              "required": ["quantity", "at", "ply", "face", "value", "tolerance", "source", "quote"],
              "properties": {"quantity": {"type": "string", "enum": list(QUANTITIES)}, "at": {"type": "string", "enum": places},
                             "ply": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
                             "face": {"anyOf": [{"type": "string", "enum": list(FACES)}, {"type": "null"}]},
                             "value": {"type": "string"}, "tolerance": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                             "source": {"type": "string", "enum": list(SOURCES)}, "quote": {"type": "string"}}}
    said = {"type": "object", "additionalProperties": False, "required": ["kind", "quote"],
            "properties": {"kind": {"type": "string", "enum": list(ARTICLE)}, "quote": {"type": "string"}}}
    return {"type": "object", "additionalProperties": False, "required": ["targets", "article", "question"],
            "properties": {"targets": {"type": "array", "items": target}, "article": {"type": "array", "items": said},
                           "question": {"anyOf": [{"type": "string"}, {"type": "null"}]}}}


def _quoted(quote: Any, sentence: str) -> bool:
    return isinstance(quote, str) and bool(quote.strip()) and len(quote) <= MAX_QUOTE and quotes(quote, sentence)


@dataclass(frozen=True)
class Target:
    """One line of a pass rule, read: the value named, the target in the unit it is stated in and in the result's, and the band."""

    n: int
    raw: dict[str, Any]  # as the rule keeps it: quantity, at, ply, face, value, tolerance, source, quote
    dimension: str
    unit: str  # the unit the value is stated in, as written ("" for a ratio)
    factor: float  # one of that unit in the result's unit
    value: float  # in the result's unit
    shown: str  # the value as the engineer wrote it
    tolerance: float  # in the result's unit, above zero
    tolerance_shown: str
    proposed: bool  # the tolerance is the product's proposal, not the sentence's

    @property
    def low(self) -> float:
        return self.value - self.tolerance

    @property
    def high(self) -> float:
        return self.value + self.tolerance


def _target_reasons(n: int, entry: dict[str, Any], sentence: str, offer: dict[str, Any]) -> tuple[Target | None, list[str]]:
    """One target read by code: why it cannot stand, or the target with every number taken from its quotes."""
    reasons: list[str] = []
    quantity = QUANTITIES.get(entry.get("quantity"))  # type: ignore[arg-type]
    if quantity is None:
        return None, [f"target {n} names no value on offer"]
    at = entry.get("at")
    kind = _place_kind(offer, at) if isinstance(at, str) else None
    if kind is None or kind not in quantity.read_at:
        wanted = " or ".join(READ_AT_WORDS[k] for k in quantity.read_at)
        return None, [f"target {n}: {quantity.name} is read at {wanted}, and {at!r} is not one this result holds"]
    ply, face = entry.get("ply"), entry.get("face")
    if quantity.ply:
        plies = next(p["plies"] for p in offer["points_read"] if p["id"] == at)
        if not isinstance(ply, int) or isinstance(ply, bool) or not 1 <= ply <= plies:
            reasons.append(f"target {n}: a ply's stress names its ply, 1 to {plies} at {at}")
        if face not in FACES:
            reasons.append(f"target {n}: a ply's stress names the ply's face, side_a or side_b")
    elif ply is not None or face is not None:
        reasons.append(f"target {n}: {quantity.name} has no ply and no face; leave both null")
    for key, what in (("value", "value"), ("quote", "quote")):
        if not _quoted(entry.get(key), sentence):
            reasons.append(f"target {n}: its {what} is not words of the sentence")
    tolerance = entry.get("tolerance")
    if tolerance is not None and not _quoted(tolerance, sentence):
        reasons.append(f"target {n}: its tolerance is not words of the sentence; null when the sentence states none")
    if entry.get("source") not in SOURCES:
        reasons.append(f"target {n}: its source is one of {', '.join(SOURCES)}")
    if reasons:
        return None, reasons
    if _plain(entry["value"]) not in _plain(entry["quote"]):
        return None, [f"target {n}: its quote does not hold its value; the quote is the sentence's words that state this target, the value among them"]
    written = stated_in(entry["value"])
    if len(written) != 1 or written[0].unit == "%":
        return None, [f"target {n}: its value quotes {'no number' if not written else 'more than one number' if len(written) > 1 else 'a per cent'}; "
                      "quote the one number with its unit, as written"]
    stated = written[0]
    table = UNITS[quantity.dimension]
    if quantity.dimension == "ratio":
        if stated.unit is not None:
            return None, [f"target {n}: a strength ratio has no unit, and the value is written with {stated.unit}"]
        unit, factor = "", Decimal(1)
    elif stated.unit is None:
        return None, [f"target {n}: its value is written with no unit, and {quantity.name} is {DIMENSION_WORDS[quantity.dimension]}: the "
                      "engineer is asked for the unit, never given one"]
    elif stated.unit not in table:
        return None, [f"target {n}: {stated.unit} is no unit of {DIMENSION_WORDS[quantity.dimension]}, which {quantity.name} is"]
    else:
        unit, factor = WRITTEN.get(stated.unit, stated.unit), table[stated.unit]
    value = float(stated.number * factor)
    if not quantity.signed and value < 0:
        return None, [f"target {n}: {quantity.name} is a size, and the value is written with a minus sign"]
    proposed = tolerance is None
    if proposed:
        percent = PROPOSED_PERCENT[entry["source"]]
        size, tolerance_shown = abs(value) * float(percent) / 100, f"{percent} %"
    else:
        allowed = [s for s in stated_in(tolerance) if s.number > 0 and (s.unit == "%" or (s.unit or "") in table or (s.unit is None and quantity.dimension == "ratio"))]
        if len(allowed) != 1:
            return None, [f"target {n}: its tolerance states {'no' if not allowed else 'more than one'} amount as a per cent or as "
                          f"{DIMENSION_WORDS[quantity.dimension]}; quote the one amount with its sign of per cent or its unit"]
        amount = allowed[0]
        if amount.unit == "%":
            if amount.number > 100:
                return None, [f"target {n}: a tolerance of {amount.shown} is more than the value itself"]
            size = abs(value) * float(amount.number) / 100
        else:
            size = float(amount.number * (table[amount.unit] if amount.unit else Decimal(1)))
        tolerance_shown = amount.shown
    if size <= 0:
        return None, [f"target {n}: a per cent of a target of zero is zero; state the tolerance as {DIMENSION_WORDS[quantity.dimension]}"]
    raw = {"quantity": quantity.name, "at": at, "ply": ply if quantity.ply else None, "face": face if quantity.ply else None,
           "value": entry["value"].strip(), "tolerance": None if proposed else tolerance.strip(), "source": entry["source"],
           "quote": entry["quote"].strip()}
    return Target(n, raw, quantity.dimension, unit, float(factor), value, stated.shown, size, tolerance_shown, proposed), []


@dataclass(frozen=True)
class Said:
    """One thing the sentence says of the article: a load with its amount read from the quote (newtons, or megapascals for a
    pressure), or a support named."""

    kind: str
    quote: str
    dimension: str | None = None  # a load's: `force` or `stress` (a pressure)
    value: float | None = None
    shown: str | None = None

    @property
    def raw(self) -> dict[str, Any]:
        return {"kind": self.kind, "quote": self.quote}


def _said_reasons(n: int, entry: dict[str, Any], sentence: str) -> tuple[Said | None, list[str]]:
    kind, quote = entry.get("kind"), entry.get("quote")
    if kind not in ARTICLE:
        return None, [f"article {n}: its kind is one of {', '.join(ARTICLE)}"]
    if not _quoted(quote, sentence):
        return None, [f"article {n}: its quote is not words of the sentence"]
    if kind == "support":
        return Said(kind, quote.strip()), []
    amounts = [(s, d) for s in stated_in(quote) for d in ("force", "stress") if s.unit in UNITS[d] and s.number > 0]
    if len(amounts) != 1:
        return None, [f"article {n}: a load's quote holds the one amount of the load with its unit, a force or a pressure; this one holds "
                      f"{'none' if not amounts else 'more than one'}"]
    stated, dimension = amounts[0]
    return Said(kind, quote.strip(), dimension, float(stated.number * UNITS[dimension][stated.unit]), stated.shown), []


@dataclass
class Checked:
    """What the checks make of the model's answer: the targets when it is kept, what the sentence says of the article, the question it
    asks back, and why it cannot be kept. `said`: words asked back whose one fault is that they do not end as a question (a question
    with a sentence after it, or an ask worded as "state the value"), which keep every other rule of a question asked back."""

    targets: list[Target] = field(default_factory=list)
    article: list[Said] = field(default_factory=list)
    question: str | None = None
    reasons: list[str] = field(default_factory=list)
    said: str | None = None

    @property
    def ok(self) -> bool:
        return not self.reasons


def check_targets(raw: dict[str, Any], sentence: str, offer: dict[str, Any]) -> Checked:
    """The model's answer read by code: a question alone, or one to `MAX_TARGETS` targets, each a value on offer at a place this result
    holds, its value, tolerance and statement quotes of the sentence, every number taken from those quotes by the unit tables, and no
    value named twice; and what the sentence says of the article (`ARTICLE`), each a quote, a load's amount read from it."""
    found = Checked()
    question, listed = raw.get("question"), raw.get("targets")
    listed = listed if isinstance(listed, list) else []
    if question is not None:
        if not isinstance(question, str) or not question.strip():
            found.reasons.append("the question back has no words")
        else:
            reason = asked_back_reason(question, sentence)
            if reason:
                found.reasons.append(reason)
            if listed:
                found.reasons.append("the answer holds targets and asks a question: it does one or the other")
            if found.reasons == [NOT_A_QUESTION]:
                found.said = said_back(question, sentence)
        if found.ok:
            found.question = question.strip()[:MAX_QUESTION]
        return found
    if not listed:
        found.reasons.append("the answer holds no target and asks no question")
        return found
    if len(listed) > MAX_TARGETS:
        found.reasons.append(f"the answer holds {len(listed)} targets; a pass rule has {MAX_TARGETS} at most")
        return found
    seen: set[tuple[Any, ...]] = set()
    for n, entry in enumerate(listed, 1):
        target, reasons = _target_reasons(n, entry if isinstance(entry, dict) else {}, sentence, offer)
        found.reasons += reasons
        if target is None:
            continue
        key = (target.raw["quantity"], target.raw["at"], target.raw["ply"], target.raw["face"])
        if key in seen:
            found.reasons.append(f"target {n} names a value an earlier target names: one line for each value")
            continue
        seen.add(key)
        found.targets.append(target)
    said = raw.get("article")
    said = said if isinstance(said, list) else []
    if len(said) > MAX_ARTICLE:
        found.reasons.append(f"the answer says {len(said)} things of the article; {MAX_ARTICLE} at most")
        said = []
    for n, entry in enumerate(said, 1):
        one, reasons = _said_reasons(n, entry if isinstance(entry, dict) else {}, sentence)
        found.reasons += reasons
        if one is not None and one.raw not in [a.raw for a in found.article]:
            found.article.append(one)
    if not found.ok:
        found.targets, found.article = [], []
    return found


# ----------------------------------------------------------------------------------------------- the pass rule

def _line(target: Target, result: dict[str, Any]) -> str:
    unit = f" {target.unit}" if target.unit else ""
    low, high = target.low / target.factor, target.high / target.factor
    source = SOURCES[target.raw["source"]]
    tolerance = (f"within {target.tolerance_shown} (a tolerance proposed for {source}: you stated none)" if target.proposed
                 else f"within {target.tolerance_shown}")
    return f"{what_of(target.raw, result)} reads {tolerance} of {target.shown}, {source}: between {_sig(low)} and {_sig(high)}{unit}."


def _digest(ask: str, targets: list[dict[str, Any]], article: list[dict[str, Any]]) -> str:
    data = json.dumps({"ask": ask, "targets": targets, "article": article}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()[:16]


def _load_shown(said: Said) -> str:
    """A stated load in the unit the model holds its kind in: newtons, or kilopascals for a pressure."""
    return f"{_sig(said.value)} N" if said.dimension == "force" else f"{_sig(1000 * (said.value or 0.0))} kPa"


def _article_lines(article: list[Said]) -> list[str]:
    lines = [f"The article's load, as you state it: {said.shown}" + ("." if said.shown == _load_shown(said) else f", which is {_load_shown(said)}.")
             for said in article if said.kind == "load"]
    held = [f'"{said.quote}"' for said in article if said.kind == "support"]
    if held:
        lines.append("How the article was held, as you state it: " + "; ".join(held) + ".")
    return lines


def rule_of(sentence: str, checked: Checked, result: dict[str, Any]) -> dict[str, Any]:
    """The pass rule as it is proposed and kept: the sentence, each target as its quotes state it, the lines code wrote from them, what
    the sentence says of the article, what of the sentence's numbers nothing holds, and a digest of the sentence, the targets and the
    article. Every number of a line is derived again from the quotes whenever the rule is read (`read_rule`), so a kept rule cannot
    hold a number the engineer's words do not."""
    raws, said = [target.raw for target in checked.targets], [one.raw for one in checked.article]
    spans = [span for raw in raws for span in (raw["quote"], raw["tolerance"]) if span] + [one["quote"] for one in said]
    return {"schema": RULE_SCHEMA, "ask": sentence, "targets": raws, "article": said,
            "lines": [_line(target, result) for target in checked.targets], "article_lines": _article_lines(checked.article),
            "passes_when": "every line holds" if len(raws) > 1 else "the line holds", "not_read": account.not_placed(sentence, spans),
            "digest": _digest(sentence, raws, said)}


def read_rule(rule: Any, result: dict[str, Any]) -> Checked:
    """A kept rule read again, strictly: its schema, its sentence, its targets and what it says of the article checked as the model's
    answer was (`check_targets`) against the result it is now held to, and its digest. `RuleRefused` says the first thing that stops
    it."""
    if not isinstance(rule, dict) or rule.get("schema") != RULE_SCHEMA:
        raise RuleRefused(f"The pass rule is not stated as {RULE_SCHEMA}")
    ask, targets, said = rule.get("ask"), rule.get("targets"), rule.get("article")
    if not isinstance(ask, str) or not ask.strip() or len(ask) > MAX_ASK or not isinstance(targets, list) or not isinstance(said, list):
        raise RuleRefused("The pass rule holds no sentence or no targets")
    checked = check_targets({"targets": targets, "article": said, "question": None}, ask, offer_of(result))
    if not checked.ok:
        raise RuleRefused("The pass rule does not fit this result: " + reason_of(checked.reasons))
    if rule.get("digest") != _digest(ask, [target.raw for target in checked.targets], [one.raw for one in checked.article]):
        raise RuleRefused("The pass rule was changed after it was proposed: propose it again")
    return checked


@dataclass
class Proposed:
    """What a sentence comes to: a pass rule `proposed` for the engineer to confirm, a `question` asked back, `refused` with why, or
    `unavailable` with no model. `answer`: the model's last answer when it was refused, for a report of the agent's answers to read;
    no route gives it out."""

    state: str
    rule: dict[str, Any] | None = None
    question: str | None = None
    reason: str | None = None
    writer: str = "template"
    model: str | None = None
    answer: dict[str, Any] | None = None


def words() -> str:
    """The agent's instructions for its call, from its file, followed by the voice and what no model's words decide."""
    return " ".join([specialists.agent(AGENT).words[CALL], specialists.rule("voice"), specialists.rule("decides")])


def propose(assistant: Any, sentence: str, result: dict[str, Any], calls: list) -> Proposed:
    """The pass rule for a sentence on a result: one call to the model, one more with the reasons when its answer fails the checks,
    then the rule proposed, the question asked back, or `refused` with why. Words asked back that still do not end as a question
    after that second call, and keep every other rule of one, are asked as they stand (amendment 2): the engineer is asked, never
    told the sentence was refused for a question mark. Every call made is added to `calls` (ADR-0120)."""
    offer = offer_of(result)
    system, answer_schema = words(), schema(offer)
    reading = _billed(calls, assistant.targets(view(sentence, offer), answer_schema, system))
    if reading.raw is None:
        return Proposed("unavailable", reason=reading.reason)
    checked = check_targets(reading.raw, sentence, offer)
    if not checked.ok:
        again = _billed(calls, assistant.targets(view(sentence, offer, {"answer": reading.raw, "reasons": checked.reasons}), answer_schema, system))
        if again.raw is not None:
            reading, checked = again, check_targets(again.raw, sentence, offer)
        if not checked.ok and checked.said:
            return Proposed("question", question=checked.said[:MAX_QUESTION], writer=reading.writer, model=reading.model)
        if not checked.ok:
            return Proposed("refused", reason=reason_of(checked.reasons), answer=reading.raw)
    if checked.question is not None:
        return Proposed("question", question=checked.question, writer=reading.writer, model=reading.model)
    return Proposed("proposed", rule=rule_of(sentence, checked, result), writer=reading.writer, model=reading.model)


# ----------------------------------------------------------------------------------------------- the comparison

def compare(targets: list[Target], result: dict[str, Any], before: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Each target held against the result by code: our value in the target's unit, the difference, inside or outside, and against the
    round before (`before`, that round's comparisons) whether it moved closer or further. A value the result does not hold, or holds
    as not known, is `known: false` with why, and is never inside."""
    earlier = {entry.get("n"): entry for entry in before or [] if isinstance(entry, dict)}
    out = []
    for target in targets:
        ours, why = read_value(result, target.raw)
        unit = f" {target.unit}" if target.unit else ""
        entry: dict[str, Any] = {"n": target.n, "what": what_of(target.raw, result), "target": target.shown,
                                 "within": target.tolerance_shown, "known": ours is not None}
        if ours is None:
            entry.update(ours=None, ours_value=None, difference=None, percent=None, inside=False, moved=None, why=why,
                         says=f"{entry['what']}: {why}, so it cannot be held against {target.shown}.")
        else:
            gap = ours - target.value
            percent = None if target.value == 0 else 100 * gap / abs(target.value)
            inside = abs(gap) <= target.tolerance * (1 + 1e-12)
            was = _finite((earlier.get(target.n) or {}).get("ours_value"))
            moved = None if was is None else "same" if math.isclose(was, ours, rel_tol=1e-9, abs_tol=1e-300) else \
                "closer" if abs(ours - target.value) < abs(was - target.value) else "further"
            off = "the same" if gap == 0 else (_percent(percent) if percent is not None else f"{_sig(gap / target.factor)}{unit} off")
            entry.update(ours=f"{_sig(ours / target.factor)}{unit}", ours_value=ours, difference=f"{_sig(gap / target.factor)}{unit}",
                         percent=None if percent is None else round(percent, 3), inside=inside, moved=moved, why=None,
                         says=f"{entry['what']}: ours {_sig(ours / target.factor)}{unit}, the target {target.shown}, {off}: "
                              f"{'inside' if inside else 'outside'} {target.tolerance_shown}.")
        out.append(entry)
    return out


# ----------------------------------------------------------------------------------------------- the checks of a gap, in order

@dataclass(frozen=True)
class Fix:
    """The one thing a round offers: a question to the engineer (`ask`), or a typed step an agent that owns its tool carries out after
    approval (`change`). `key` names it, so a later round does not offer it again; `words` is the sentence its planner reads."""

    key: str
    kind: str
    says: str
    agent: str | None = None
    tool: str | None = None
    words: str | None = None

    def listed(self) -> dict[str, Any]:
        return {"key": self.key, "kind": self.kind, "says": self.says, "agent": self.agent, "tool": self.tool, "words": self.words}


# Every typed step a round may offer. Each runs a check of the model that was not run; none changes a material, a load, a support, a
# layup or the target. A step is added here when an agent gains the tool for it, with the check whose doubt it tests.
FIXES: dict[str, Fix] = {
    "mesh.study": Fix("mesh.study", "change", "Solve the part on three meshes, each finer, to see whether this value has settled.",
                      agent="fea", tool="study", words="Run a mesh study of the part."),
}
# The tools no fix may ever name: what would move a result toward a target by changing what was stated.
NEVER = frozenset({"material", "layup", "force", "point_force", "moment", "pressure", "acceleration", "hold", "move", "free", "unload", "criterion", "design",
                   "add_plies", "change_material"})


def _ask(key: str, says: str) -> Fix:
    return Fix(key, "ask", says)


@dataclass
class Context:
    """What a round's checks read: the targets and their comparisons, the result with its own standing, the setup and the map."""

    targets: list[Target]
    compared: list[dict[str, Any]]
    result: dict[str, Any]
    setup: dict[str, Any]
    part_map: dict[str, Any]
    article: list[Said] = field(default_factory=list)

    @property
    def gaps(self) -> list[tuple[Target, dict[str, Any]]]:
        return [(t, c) for t, c in zip(self.targets, self.compared) if c["known"] and not c["inside"]]

    def own(self, name: str) -> dict[str, Any] | None:
        """A check of the solve's own, by its name in the result's `checks`."""
        return next((c for c in self.result.get("checks") or [] if isinstance(c, dict) and c.get("name") == name), None)

    def standing(self, name: str) -> dict[str, Any] | None:
        checks = (self.result.get("standing") or {}).get("checks") if isinstance(self.result.get("standing"), dict) else None
        return next((c for c in checks or [] if isinstance(c, dict) and c.get("name") == name), None)

    def walls_of(self, target: Target) -> list[str]:
        """The walls a target's value lies on: its own, its point's, or every wall for a value of the whole part or of a support."""
        at = target.raw["at"]
        if _by_id(self.result, "walls", at) is not None:
            return [at]
        probe = _by_id(self.result, "probes", at)
        if probe is not None and isinstance(probe.get("wall"), str):
            return [probe["wall"]]
        return [str(w.get("id")) for w in _listed(self.result, "walls")]


def _found(name: str, verdict: str, says: str, fix: Fix | None = None, explains: str | None = None, situation: str | None = None) -> dict[str, Any]:
    return {"name": name, "verdict": verdict, "says": says, "explains": explains, "fix": fix, "situation": situation}


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:]


def check_units(ctx: Context) -> dict[str, Any]:
    """Whether a gap is the size a slip of units leaves (`FACTORS`). Only ever a question: the engineer says which unit was meant."""
    for target, compared in ctx.gaps:
        ours = compared["ours_value"]
        if not ours or not target.value:
            continue
        ratio = abs(ours / target.value)
        for factor, words_ in FACTORS:
            larger = abs(ratio / factor - 1) <= UNIT_NEAR
            if larger or abs(ratio * factor - 1) <= UNIT_NEAR:
                first, second = ("our value", "the target") if larger else ("the target", "our value")
                says = (f"For {_lower(compared['what'])}, {first} is {_sig(ratio if larger else 1 / ratio)} times {second}, the ratio of "
                        f"{words_}. A gap of that size is most often a unit.")
                ask = _ask("units", "Is the target, or a size, a thickness or a load of the model, stated in another unit than you meant?")
                return _found("units", "suspect", says, ask, "all of the gap, if a unit slipped", "unit-factor")
    return _found("units", "clear", "No gap is the size a slip of units leaves between two values.")


def check_direction(ctx: Context) -> dict[str, Any]:
    """Whether a signed value has the target's size and the opposite sign, or a point's whole movement is the target where one
    direction was named. A question: the engineer says how the target counts its direction."""
    for target, compared in ctx.gaps:
        quantity, ours = QUANTITIES[target.raw["quantity"]], compared["ours_value"]
        if not quantity.signed:
            continue
        if ours * target.value < 0 and abs(abs(ours) - abs(target.value)) <= target.tolerance:
            return _found("direction", "suspect", f"For {_lower(compared['what'])}, our value has the target's size and the opposite sign.",
                          _ask("direction", "Does the target count this direction the other way, or state a size with no sign?"),
                          "all of the gap, if the sign is only a convention", "opposite-sign")
        if quantity.name.startswith("displacement_"):
            size, _ = read_value(ctx.result, {**target.raw, "quantity": "displacement_size"})
            if size is not None and abs(size - abs(target.value)) <= target.tolerance:
                unit = f" {target.unit}" if target.unit else ""
                return _found("direction", "suspect",
                              f"For {_lower(compared['what'])}, the point moves {_sig(size / target.factor)}{unit} in all, which is the "
                              f"target's value; its part along {quantity.name[-1]} is {compared['ours']}.",
                              _ask("direction.size", "Is the target the point's whole movement rather than its part along one direction?"),
                              "all of the gap, if the target is the whole movement", "opposite-sign")
    return _found("direction", "clear", "No gap is a matter of sign or of which direction a movement is counted in.")


def check_reading(ctx: Context) -> dict[str, Any]:
    """Whether each value is read where the target names it: a point that lies off its wall, or a lowest strength ratio that sits on a
    point where the model has no finite value (the result's own `singular point` check)."""
    for target, compared in ctx.gaps:
        probe = _by_id(ctx.result, "probes", target.raw["at"])
        off = None if probe is None else _finite(probe.get("off_mm"))
        if off is not None and off > 1e-6:
            return _found("reading", "suspect", f"For {_lower(compared['what'])}, the point lies {_sig(off)} mm off its wall, so the value is read "
                          "at the nearest place on the wall.", _ask("reading.off", "Where on the wall is the target's value measured?"))
    singular = ctx.standing("singular point")
    if singular is not None and singular.get("verdict") in ("warn", "fail"):
        for target, compared in ctx.gaps:
            if target.raw["quantity"] == "lowest_strength_ratio" and set(ctx.walls_of(target)) & set(singular.get("walls") or []):
                return _found("reading", "suspect", f"For {_lower(compared['what'])}: {singular.get('says')}. A value there is the mesh's, not the part's.",
                              _ask("reading.singular", "Shall the value be read a short distance from that point instead? Name the point."),
                              situation="at-a-singular-point")
    places = [c["what"] for _, c in ctx.gaps] or [c["what"] for c in ctx.compared if c["known"]]
    return _found("reading", "clear", "Each value is read at the place its target names: " + "; ".join(_lower(p) for p in places) + ".")


def _regions_on(ctx: Context, walls: list[str]) -> list[dict[str, Any]]:
    regions = [r for r in ctx.setup.get("regions") or [] if isinstance(r, dict)]
    return [r for r in regions if set(r.get("walls") or []) & set(walls)] or regions


def _gap_walls(ctx: Context) -> list[str]:
    """The walls the values that are off lie on; with every line inside, the walls of every line (a match is read with the model's
    own cautions on those walls)."""
    return sorted({wall for target in ([t for t, _ in ctx.gaps] or ctx.targets) for wall in ctx.walls_of(target)})


def check_material(ctx: Context) -> dict[str, Any]:
    """Where the plies' values come from: the library, whose values are its source's, or the setup's own stated constants, which only
    the engineer can hold against the article that was tested or calculated."""
    own = {str(m.get("id")) for m in ctx.setup.get("materials") or [] if isinstance(m, dict)}
    used = sorted({str(p.get("material")) for r in _regions_on(ctx, _gap_walls(ctx)) for p in r.get("plies") or [] if isinstance(p, dict)})
    stated = [m for m in used if m in own]
    if stated:
        return _found("material", "to confirm", f"The plies' material {', '.join(stated)} is stated by its own constants in the model, not taken "
                      "from the library: only you can hold them against the article the target comes from.")
    return _found("material", "to confirm" if not used else "clear",
                  f"Every ply is a material of the library, with its source's values: {', '.join(used)}." if used else "The model states no plies.")


def check_layup(ctx: Context) -> dict[str, Any]:
    """The stack as the model holds it, for the engineer to hold against the article: nothing in a model says its stack is the one
    that was built."""
    said = []
    for region in _regions_on(ctx, _gap_walls(ctx)):
        plies = [p for p in region.get("plies") or [] if isinstance(p, dict)]
        angles = [_finite(p.get("angle_degrees")) for p in plies]
        thick = sum(_finite(p.get("thickness_mm")) or 0.0 for p in plies)
        shown = "/".join(_sig(a, 3) if a is not None else "?" for a in angles[:24]) + ("/..." if len(angles) > 24 else "")
        zero = _vector(region.get("zero_degrees"))
        along = "" if zero is None else ", 0 degrees along (" + ", ".join(_sig(v, 3) for v in zero) + ")"
        said.append(f"{region.get('id')} on {', '.join(map(str, region.get('walls') or []))}: {len(plies)} plies, {_sig(thick)} mm in all, "
                    f"[{shown}] from side A{along}")
    return _found("layup", "to confirm", "The stack as the model holds it, for you to hold against the article: " + "; ".join(said) + "."
                  if said else "The model states no layup.")


def check_supports(ctx: Context) -> dict[str, Any]:
    """Whether the supports hold the part (the result's own `held` check), and what they are, for the engineer to hold against the
    fixture. A part left free is asked about: a support is never chosen for the engineer."""
    held = ctx.standing("held")
    listed = "; ".join(f"{s.get('id')} {s.get('holds')}" for s in _listed(ctx.result, "supports"))
    named = [said.quote for said in ctx.article if said.kind == "support"]
    places = sum(len(s.get("on") or []) for s in ctx.setup.get("supports") or [] if isinstance(s, dict))
    if ctx.gaps and places and len(named) > places:
        quoted = "; ".join(f'"{q}"' for q in named)
        return _found("supports", "suspect", f"Your sentence names {len(named)} places the article was held ({quoted}) and the model holds "
                      f"{places}: {listed}.", _ask("supports.named", "Which edge or point also holds the article, and how?"), situation="support-not-in-model")
    if held is None:
        return _found("supports", "not run", "This result holds no check that its supports hold the part." + (f" They are: {listed}." if listed else ""))
    if held.get("verdict") in ("warn", "fail"):
        return _found("supports", "suspect", f"{_capital(str(held.get('says')))}.", _ask("supports", "Which edge or point also holds the part?"),
                      situation="not-held")
    return _found("supports", "clear", f"{_capital(str(held.get('says')))}: {listed}." if listed else f"{_capital(str(held.get('says')))}.")


def check_loads(ctx: Context) -> dict[str, Any]:
    """Whether the reactions balance the loads (the result's own `balance` check), and what the loads add up to as applied."""
    balance = ctx.standing("balance")
    forces = [_vector(load.get("force_N")) for load in _listed(ctx.result, "loads")]
    total = None if not forces or any(f is None for f in forces) else [sum(f[k] for f in forces) for k in range(3)]  # type: ignore[index]
    summed = "" if total is None else " The loads as applied add up to (" + ", ".join(_sig(v) for v in total) + ") N along x, y and z."
    sizes = {str(load.get("id")): math.sqrt(sum(v * v for v in f)) for load, f in zip(_listed(ctx.result, "loads"), forces) if f is not None}
    pressures = {str(load.get("id")): p / 1000 for load in ctx.setup.get("loads") or [] if isinstance(load, dict)
                 and (p := _finite(load.get("pressure_kPa"))) is not None}
    for said in ctx.article if ctx.gaps else []:
        if said.kind != "load" or said.value is None:
            continue
        held = pressures if said.dimension == "stress" else {k: v for k, v in sizes.items() if k not in pressures}
        both = list(held.values()) + ([math.sqrt(sum(v * v for v in total))] if said.dimension == "force" and total is not None and len(held) > 1 else [])
        if both and not any(abs(v - said.value) <= LOAD_NEAR * said.value for v in both):
            unit, scale = ("kPa", 1000.0) if said.dimension == "stress" else ("N", 1.0)
            ours = "; ".join(f"{k} {_sig(scale * v)} {unit}" for k, v in held.items())
            same = said.shown == _load_shown(said)
            return _found("loads", "suspect", f"Your sentence states a load of {said.shown}{'' if same else f', which is {_load_shown(said)}'}, and "
                          f"the model's {'pressures are' if said.dimension == 'stress' else 'forces are'} {ours}.",
                          _ask("loads.stated", "Which load was the target measured under: the one your sentence states or the model's?"),
                          situation="load-differs")
    if balance is None:
        return _found("loads", "not run", "This result holds no check that its reactions balance its loads." + summed)
    if balance.get("verdict") in ("warn", "fail"):
        return _found("loads", "suspect", f"{_capital(str(balance.get('says')))}.{summed}")
    return _found("loads", "clear", f"{_capital(str(balance.get('says')))}.{summed}")


def _study_number(study: dict[str, Any], target: Target, ctx: Context) -> dict[str, Any] | None:
    """The mesh study's own record of a target's value, when it followed it (`anisotropy.part-mesh-study.v1`)."""
    name, at = target.raw["quantity"], target.raw["at"]
    numbers = [n for n in study.get("numbers") or [] if isinstance(n, dict)]
    read = [n for n in study.get("read") or [] if isinstance(n, dict)]
    if name == "largest_displacement":
        return next((n for n in numbers if n.get("name") == "largest displacement"), None)
    if name == "lowest_strength_ratio" and _by_id(ctx.result, "probes", at) is None:
        governing = ((ctx.result.get("standing") or {}).get("governing") or {}).get("wall") if at == "part" else at
        rows = [n for n in numbers if n.get("name") == "lowest strength ratio"]
        return next((n for n in rows if n.get("where") == governing), rows[0] if at == "part" and len(rows) == 1 else None)
    if name == "displacement_size":
        return next((n for n in read if n.get("name") == f"how far {at} moves"), None)
    return None


def _settle_number(ctx: Context, target: Target) -> dict[str, Any] | None:
    """The solve's own record of a displacement as its whole mesh was refined (the result's `displacement` check): the largest, and how
    far each point read moves. A point's movement along one direction is taken as followed where it is most of the point's movement."""
    own = ctx.own("displacement")
    name, at = target.raw["quantity"], target.raw["at"]
    what = None
    if name == "largest_displacement":
        what = "largest"
    elif name == "displacement_size":
        what = at
    elif name.startswith("displacement_"):
        part, _ = read_value(ctx.result, target.raw)
        size, _ = read_value(ctx.result, {**target.raw, "quantity": "displacement_size"})
        what = at if part is not None and size and abs(part) >= 0.9 * size else None
    found = None if own is None or what is None else next(
        (q for q in own.get("quantities") or [] if isinstance(q, dict) and q.get("what") == what), None)
    if found is None:
        return None
    return {"settled": found.get("settled") is True, "left": found.get("left"),
            "says": f"as the solve refined its whole mesh, {own.get('read')}" if own.get("read") else None}


def check_mesh(ctx: Context) -> dict[str, Any]:
    """Whether the mesh carries each value that is off: the result's own mesh checks on the walls the value lies on, its mesh study's
    record of that value, and the solve's own refinement of a displacement. A value neither followed is not shown settled; where no
    study has run, the study is the step that shows more."""
    walls = set(_gap_walls(ctx))
    study = ctx.result.get("mesh_study") if isinstance(ctx.result.get("mesh_study"), dict) else None
    step = FIXES["mesh.study"] if study is None else None
    for name in ("mesh at small features", "mesh quality", "stress at holes"):
        found = ctx.standing(name)
        ratio_only = name == "stress at holes" and not any(t.raw["quantity"] == "lowest_strength_ratio" for t, _ in ctx.gaps)
        if found is not None and found.get("verdict") in ("warn", "fail") and not ratio_only and (walls & set(found.get("walls") or []) or not found.get("walls")):
            return _found("mesh", "suspect", f"{_capital(str(found.get('says')))}.", step, situation="not-settled")
    settled, unfollowed = [], []
    for target, compared in ctx.gaps:
        number = (_study_number(study, target, ctx) if study is not None else None) or _settle_number(ctx, target)
        if number is None:
            unfollowed.append(_lower(compared["what"]))
            continue
        left = _finite(number.get("left"))
        if number.get("settled") is True:
            settled.append(f"{_lower(compared['what'])} has settled" + ("" if left is None else f", with {_sig(100 * left, 2)} % estimated left"))
            continue
        gap = abs(compared["percent"]) if compared["percent"] is not None else None
        explains = None if left is None or gap is None else (f"{'all' if 100 * left >= gap else 'part'} of the gap: the error estimated left in it, "
                                                             f"{_sig(100 * left, 2)} %, against the gap of {_sig(gap, 3)} %")
        return _found("mesh", "suspect", str(number.get("says") or f"{compared['what']} is not shown settled on the meshes solved").rstrip(".") + ".",
                      step, explains=explains, situation="not-settled")
    if unfollowed and study is None:
        return _found("mesh", "not run", "No mesh study has run on this model, and the solve's own refinement follows displacements alone, so the "
                      "mesh is not shown to carry: " + "; ".join(unfollowed) + ".", step, situation="study-not-run")
    if unfollowed:
        return _found("mesh", "not run", "The mesh study follows the largest displacement, each wall's lowest strength ratio and how far each point "
                      "moves; it does not follow: " + "; ".join(unfollowed) + ".")
    return _found("mesh", "clear", "On the meshes solved, " + "; ".join(settled) + "." if settled else "The mesh's own checks hold on the walls read.")


def check_element(ctx: Context) -> dict[str, Any]:
    """Whether the kind of model fits: a wall too thick for a shell, or a deflection too large for a linear answer (the result's own
    `shell` and `linear` checks)."""
    walls = set(_gap_walls(ctx))
    ran = False
    for name in ("shell", "linear"):
        found = ctx.standing(name)
        ran = ran or found is not None
        if found is not None and found.get("verdict") in ("warn", "fail") and (walls & set(found.get("walls") or []) or not found.get("walls")):
            return _found("element", "suspect", f"{_capital(str(found.get('says')))}.")
    if not ran:
        return _found("element", "not run", "This result holds no check of whether a shell and a linear answer fit the part.")
    return _found("element", "clear", "A shell and a linear answer fit the part: " + "; ".join(
        str(c.get("says")) for c in (ctx.standing("shell"), ctx.standing("linear")) if c is not None and c.get("verdict") == "pass") + ".")


def check_second_solver(ctx: Context) -> dict[str, Any]:
    """Whether a second solver gives the same answer on the same mesh (the result's own check). Where two solvers of ours differ, the
    gap may be ours, and that is said."""
    found = ctx.standing("second solver")
    if found is None or found.get("verdict") == "not run":
        return _found("second solver", "not run", _capital(str(found.get("says"))) + "." if found else "This result holds no second solver's check.")
    if found.get("verdict") in ("warn", "fail"):
        return _found("second solver", "suspect", f"{_capital(str(found.get('says')))}. Where two solvers differ on one model, part of the gap may be the "
                      "solve's own.", situation="our-solvers-differ")
    return _found("second solver", "clear", f"{_capital(str(found.get('says')))}: the model is solved as stated, so what differs is in what was stated.")


# The causes of a gap, cheapest first: what code reads from two numbers, then from the setup, then from the result's own checks, then
# what only a further solve shows.
CHECKS: tuple[tuple[str, Callable[[Context], dict[str, Any]]], ...] = (
    ("units", check_units), ("direction", check_direction), ("reading", check_reading), ("material", check_material), ("layup", check_layup),
    ("supports", check_supports), ("loads", check_loads), ("mesh", check_mesh), ("element", check_element), ("second solver", check_second_solver))


# ----------------------------------------------------------------------------------------------- a round

def _tried(earlier: list[dict[str, Any]]) -> set[str]:
    return {str(r["fix"]["key"]) for r in earlier if isinstance(r, dict) and isinstance(r.get("fix"), dict) and r["fix"].get("key")}


def read_rounds(earlier: Any) -> list[dict[str, Any]]:
    """The rounds before this one, as the caller holds them, read strictly enough to count them and to know what was offered: each a
    round of this schema with its number in order."""
    if earlier is None:
        return []
    if not isinstance(earlier, list) or len(earlier) > MAX_ROUNDS:
        raise RuleRefused(f"The earlier rounds are a list of at most {MAX_ROUNDS}")
    for n, entry in enumerate(earlier, 1):
        if not isinstance(entry, dict) or entry.get("schema") != ROUND_SCHEMA or entry.get("n") != n:
            raise RuleRefused(f"Earlier round {n} is not a round of this verification, in order")
    return earlier


def work_round(rule: dict[str, Any], result: dict[str, Any], setup: dict[str, Any], part_map: dict[str, Any],
               earlier: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """One round of a confirmed rule on a result (`anisotropy.verification-round.v1`): the comparison, every check in order with its
    verdict, the one fix offered (the first suspect check's that no earlier round offered, else the first check not run that a step
    can run), the state, and the answer in sentences code wrote. `earlier` are the rounds before it, in order; a round after an ended
    one, or past `MAX_ROUNDS`, is refused."""
    if not isinstance(result, dict) or result.get("schema") != RESULT_SCHEMA:
        raise RuleRefused("A verification reads a part's result, and this is not one")
    earlier = read_rounds(earlier)
    if earlier and earlier[-1].get("state") in ENDED:
        raise RuleRefused(f"This verification ended at round {len(earlier)}: {earlier[-1].get('state')}")
    if len(earlier) >= MAX_ROUNDS:
        raise RuleRefused(f"A verification takes {MAX_ROUNDS} rounds at most")
    kept = read_rule(rule, result)
    targets = kept.targets
    n = len(earlier) + 1
    compared = compare(targets, result, earlier[-1].get("compared") if earlier else None)
    ctx = Context(targets, compared, result, setup if isinstance(setup, dict) else {}, part_map if isinstance(part_map, dict) else {},
                  kept.article)
    checks = [check(ctx) for _, check in CHECKS]
    tried = _tried(earlier)
    unknown = [c for c in compared if not c["known"]]
    matched = all(c["inside"] for c in compared)
    suspects = [c for c in checks if c["verdict"] == "suspect"]
    fix: Fix | None = None
    if not matched and not unknown:
        fix = next((c["fix"] for c in suspects if c["fix"] is not None and c["fix"].key not in tried), None)
        if fix is None:
            fix = next((c["fix"] for c in checks if c["verdict"] == "not run" and c["fix"] is not None and c["fix"].key not in tried), None)
    if fix is not None and (fix.tool in NEVER or (fix.kind == "change" and fix.key not in FIXES)):
        raise AssertionError(f"{fix.key} is no step a verification may offer")  # held by the tests: never reached
    moved_away = [c for c in compared if c["moved"] == "further" and not c["inside"]]
    if unknown and not matched:
        state = "cannot compare"
    elif matched:
        state = "matched"
    elif n >= MAX_ROUNDS:
        state, fix = "round limit", None
    elif fix is None:
        state = "cannot match"
    else:
        state = "ask" if fix.kind == "ask" else "fix"
    situations = {c["situation"] for c in suspects if c["situation"]} | {c["situation"] for c in checks if c["fix"] is fix and fix is not None and c["situation"]}
    if state == "matched":
        situations = {"matched-with-cautions" if suspects else "matched"}
    situations |= {"cannot-match"} if state == "cannot match" else {"round-limit"} if state == "round limit" else set()
    situations |= {"moved-away"} if moved_away and state != "matched" else set()
    listed = [{**c, "fix": None if c["fix"] is None else c["fix"].listed()} for c in checks]
    return {"schema": ROUND_SCHEMA, "n": n, "of": MAX_ROUNDS, "rule": rule.get("digest"), "state": state, "compared": compared,
            "checks": [{k: v for k, v in c.items() if k != "situation"} for c in listed], "fix": None if fix is None else fix.listed(),
            "situations": [s for s in SITUATIONS if s in situations],
            "answer": _answer(state, n, compared, listed, fix, moved_away)}


def _answer(state: str, n: int, compared: list[dict[str, Any]], checks: list[dict[str, Any]], fix: Fix | None,
            moved_away: list[dict[str, Any]]) -> list[str]:
    """A round's answer, sentence by sentence, the verdict first: every word and number is code's."""
    inside = sum(1 for c in compared if c["inside"])
    many = len(compared) > 1
    suspects = [c for c in checks if c["verdict"] == "suspect"]
    clear = [c["name"] for c in checks if c["verdict"] == "clear"]
    confirm = [c for c in checks if c["verdict"] == "to confirm"]
    not_run = [c["name"] for c in checks if c["verdict"] == "not run"]
    out: list[str] = []
    if state == "matched":
        out.append("Matched: " + ("every line of the pass rule holds." if many else "the pass rule's line holds."))
    elif state == "cannot compare":
        out.append("Cannot compare yet: the result does not hold every value the pass rule names.")
    elif state == "cannot match":
        held = (f"{'no line holds' if inside == 0 else f'{inside} of {len(compared)} lines hold'}" if many else "the line does not hold")
        out.append(f"Cannot match on this result: {held}, and what stands in the way is named below, with no step here that removes it."
                   if suspects else f"Cannot match: {held}, and no check of this model points to a change that can be defended.")
    elif state == "round limit":
        out.append(f"Not matched after {n} rounds, the most one verification takes: {inside} of {len(compared)} lines hold." if many else
                   f"Not matched after {n} rounds, the most one verification takes.")
    else:
        out.append(f"Not matched yet: {inside} of {len(compared)} lines hold." if many else "Not matched yet: the line does not hold.")
    out += [c["says"] for c in compared]
    if moved_away:
        out.append("The last change moved " + "; ".join(c["what"][:1].lower() + c["what"][1:] for c in moved_away) + " further from its target: "
                   "a line that holds beside one that moved away is not a match.")
    if state == "matched":
        if suspects:
            out.append("Read it with care, since the model's own checks do not all hold: " + " ".join(c["says"] for c in suspects))
        return out
    if state == "cannot compare":
        return out
    for check in suspects:
        out.append(f"{_capital(check['name'])}: {_lower(check['says'])}" + (f" It would explain {check['explains']}." if check["explains"] else ""))
    if fix is not None:
        out.append(("One question: " if fix.kind == "ask" else "One step to take, on your approval: ") + fix.says)
        return out
    if clear:
        out.append("Checked, with nothing found: " + ", ".join(clear) + ".")
    if not_run:
        out.append("Not checked here: " + ", ".join(not_run) + ".")
    for check in confirm:
        out.append(check["says"])
    out += [f"{_capital(c['name'])}, for you to hold against the article: {_lower(c['says'])}" for c in checks
            if c["name"] in ("supports", "loads") and c["verdict"] == "clear"]
    if not suspects:
        out.append("What differs lies in what the model was told or in the target itself: the gap above is what remains.")
    return out
