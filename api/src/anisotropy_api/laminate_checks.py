"""A laminate's answer judged by its own checks, read before anything is said of it: the Composite agent's self-checks (ADR-0210).

`/v1/laminates/solve` answers a laminate problem with the engine's numbers (ADR-0060). An engineer reads more than the numbers before
trusting them: whether the material's values look like a ply's at all (a unit slipped), whether the fibre and transverse axes were
swapped, whether there are strengths to fail by, whether the stated loads already break a ply, whether the first failure is a matrix
crack the laminate carries on past, whether the criteria agree, and whether the load runs along any fibre. This reads them into a list
of checks and the situations they find, as the FEA agent's standing does for a part (ADR-0186 amendment 1):

- `checks`: each by its name, with its verdict (`pass`, `warn`, `fail` or `not run`) and what it says, numbers included;
- `situations`: the names, in `SITUATIONS` order, that an agent's skills load on (`specialists.skills_for`, ADR-0186 amendment 2).

The checks, in the order they are said:

- `values`: a material typed by its constants, and every ply thickness, against the span a ply's values have (`SPANS`): a value outside
  it is warned as a unit that may have slipped, with the factor that would bring it in. A library material is cited, not judged.
- `fibre axes`: a typed material whose E2 is larger than its E1, or whose transverse tensile strength is larger than its fibre one, has
  its 1 and 2 axes the wrong way round for a fibre ply (1 is along the fibres).
- `strengths`: no failure is judged without the five strengths; `not run` says so.
- `first ply`: the lowest strength ratio of every criterion: `fail` below 1 (the stated loads already pass first-ply failure).
- `failure mode`: whether the first ply fails along its fibres or in its matrix (transverse or shear). A matrix crack first is a warning
  to read, not a failure of the laminate: the plies along the load still carry it.
- `criteria agree`: the criteria's lowest ratios within `CRITERIA_SPREAD` of each other and on plies of the same angle.
- `load along fibres`: the in-plane load's largest principal resultant against the plies' fibre directions: no ply within
  `FIBRE_NEAR_DEG` of it means the matrix carries it.

Nothing here computes a laminate quantity (ADR-0001): every stress, ratio and stiffness is the engine's, as the fact sheet prints it; the
checks compare them, and the load's principal direction is the stated resultants' own.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.laminate import Ply
from anisotropy_engine.layup_rules import layup_rules
from anisotropy_engine.summary import LaminateSummary

from .laminate_problems import CRITERION_WORDS, MODE_COMPONENTS

SITUATIONS = ("values-unlikely", "fibre-axes-swapped", "no-strengths", "fails-at-load", "matrix-first", "criteria-differ",
              "load-across-fibres")
# The Layup agent's situations (ADR-0210 amendment 1): a design rule of the stack not met (ADR-0123), named by `RULE_SITUATIONS`, and a
# bending-twisting coupling under a stated moment; a wall too thick for a shell is the FEA reading's own `thick-wall`.
LAYUP_SITUATIONS = ("unbalanced", "unsymmetric", "few-directions", "plies-in-a-row", "ply-drop", "bend-twist")
RULE_SITUATIONS = {"balance": "unbalanced", "symmetry": "unsymmetric", "ten_percent": "few-directions", "in_a_row": "plies-in-a-row",
                   "drop_count": "ply-drop", "drop_ratio": "ply-drop", "drop_cover": "ply-drop"}
RULE_NAMES = {"balance": "balance", "symmetry": "symmetry", "ten_percent": "10 % rule", "in_a_row": "plies in a row"}
MATRIX_MODES = ("transverse tension", "transverse compression", "in-plane shear")
FIBRE_MODES = ("longitudinal tension", "longitudinal compression")
CRITERIA_SPREAD = 0.10  # the criteria differ when the largest of their lowest ratios is more than 10 % above the smallest
FIBRE_NEAR_DEG = 15.0  # a ply carries a load along its fibres when its fibres lie within 15 degrees of the load's direction
# The span a ply's values fall in, in SI: carbon, glass and aramid plies and the metals a stack may hold (steel's E is 200 GPa), wide
# enough that no real ply is warned; a value outside is a unit slipped far more often than a material.
SPANS: dict[str, tuple[float, float, str, float]] = {  # name: (least, most, the unit it is said in, that unit in SI)
    "E1": (3e9, 7e11, "GPa", 1e9),
    "E2": (5e8, 4e11, "GPa", 1e9),
    "G12": (2e8, 1.5e11, "GPa", 1e9),
    "F1t": (1e6, 6e9, "MPa", 1e6), "F1c": (1e6, 6e9, "MPa", 1e6), "F2t": (1e6, 6e9, "MPa", 1e6), "F2c": (1e6, 6e9, "MPa", 1e6),
    "F6": (1e6, 6e9, "MPa", 1e6),
    "ply thickness": (2e-5, 1.5e-3, "mm", 1e-3),
}
# Factors a unit slips by: thousands (MPa for GPa, mm for m), inches for millimetres, ksi for MPa, psi for Pa.
SLIPS = ((1e3, "1000 times larger"), (1e-3, "1000 times smaller"), (1e6, "a million times larger"),
         (1e-6, "a million times smaller"), (25.4, "25.4 times larger"),
         (1 / 25.4, "25.4 times smaller"), (6.894757, "6.895 times larger"),
         (1 / 6.894757, "6.895 times smaller"), (6894.757, "6895 times larger"),
         (1 / 6894.757, "6895 times smaller"))


def _num(value: float) -> str:
    return f"{value:.4g}"


def _check(name: str, verdict: str, says: str) -> dict[str, str]:
    return {"name": name, "verdict": verdict, "says": says}


def _out_of_span(name: str, value_si: float) -> str | None:
    """The words of a value outside its span, with the factor that would bring it in, or None when it is inside."""
    least, most, unit, scale = SPANS[name]
    if least <= value_si <= most:
        return None
    slip = next((words for factor, words in SLIPS if least <= value_si * factor <= most), None)
    where = f"{name} = {_num(value_si / scale)} {unit} is outside what a ply's {name} is ({_num(least / scale)} to {_num(most / scale)} {unit})"
    return where + (f"; it would be in range if it were {slip}" if slip else "")


def _values(material: Lamina, typed: bool, plies: Sequence[Ply]) -> tuple[dict[str, str], bool]:
    found: list[str] = []
    if typed:
        for name in ("E1", "E2", "G12"):
            found.append(_out_of_span(name, getattr(material, name)) or "")
        if not 0 < material.nu12 <= 0.5:
            found.append(f"nu12 = {_num(material.nu12)} is outside what a ply's major Poisson's ratio is (above 0, at most 0.5)")
        if material.strengths is not None:
            for name in ("F1t", "F1c", "F2t", "F2c", "F6"):
                found.append(_out_of_span(name, getattr(material.strengths, name)) or "")
    for thickness in sorted({p.thickness_m for p in plies}):
        found.append(_out_of_span("ply thickness", thickness) or "")
    found = [f for f in found if f]
    if found:
        return _check("values", "warn", "; ".join(found) + ". A unit may have slipped: confirm before the numbers are used."), True
    if typed:
        return _check("values", "pass", "the typed constants and the ply thickness are in the span a ply's values have"), False
    return _check("values", "pass", "the material is the library's, as cited; the ply thickness is in the span a ply's has"), False


def _axes(material: Lamina, typed: bool) -> tuple[dict[str, str], bool]:
    if not typed:
        return _check("fibre axes", "pass", "the library material's 1 axis is along its fibres"), False
    swapped = []
    if material.E2 > 1.05 * material.E1:
        swapped.append(f"E2 ({_num(material.E2 / 1e9)} GPa) is larger than E1 ({_num(material.E1 / 1e9)} GPa)")
    s = material.strengths
    if s is not None and s.F2t > 1.05 * s.F1t:
        swapped.append(f"F2t ({_num(s.F2t / 1e6)} MPa) is larger than F1t ({_num(s.F1t / 1e6)} MPa)")
    if swapped:
        return _check("fibre axes", "warn", " and ".join(swapped) + ": in a fibre ply 1 is along the fibres, its stiffest and strongest "
                                                                    "direction, so the 1 and 2 values may be the wrong way round"), True
    return _check("fibre axes", "pass", "E1 is the stiffest direction, along the fibres"), False


def unlikely(material: Lamina, stated: Sequence[str], thickness_m: float | None) -> list[str]:
    """What is unlikely of a ply stated in values, by the names stated (`E1`, `F2t`) and its thickness where that is stated: a value outside the span a
    ply's has, and fibre axes the wrong way round. A value nobody stated is not judged."""
    held = {name: getattr(material, name) for name in ("E1", "E2", "G12") if name in stated}
    held |= {name: getattr(material.strengths, name) for name in ("F1t", "F1c", "F2t", "F2c", "F6") if name in stated and material.strengths is not None}
    found = [_out_of_span(name, value) for name, value in held.items()] + [None if thickness_m is None else _out_of_span("ply thickness", thickness_m)]
    lines = [f"{line}. A unit may have slipped: check it before you use these numbers." for line in found if line]
    if "E1" in held and "E2" in held and not lines:
        axes, swapped = _axes(material.model_copy(update={"strengths": None}) if not {"F1t", "F2t"} <= set(held) else material, True)
        lines += [f"{axes['says'][:1].upper()}{axes['says'][1:]}."] if swapped else []
    return lines


def _principal(facts: dict[str, Any]) -> tuple[float, float] | None:
    """The stated in-plane resultants' largest principal value and its direction in degrees from x, in (-90, 90], or None with no
    in-plane load."""
    nx, ny, nxy = float(facts.get("Nx") or 0), float(facts.get("Ny") or 0), float(facts.get("Nxy") or 0)
    if nx == ny == nxy == 0:
        return None
    mean, radius = (nx + ny) / 2, math.hypot((nx - ny) / 2, nxy)
    angle = math.degrees(0.5 * math.atan2(2 * nxy, nx - ny))  # the direction of the larger principal value, mean + radius
    value = mean + radius
    if abs(mean - radius) > abs(value):  # the smaller is the larger in size: it is at right angles
        value, angle = mean - radius, angle + 90.0
    folded = (angle + 90.0) % 180.0 - 90.0
    return value, 90.0 if folded <= -90.0 + 1e-9 else folded


def _apart(a: float, b: float) -> float:
    """The angle between two fibre directions, 0 to 90 degrees: a fibre at theta is the fibre at theta + 180."""
    d = abs((a - b) % 180.0)
    return min(d, 180.0 - d)


def _load_along(facts: dict[str, Any], plies: Sequence[Ply]) -> tuple[dict[str, str], bool]:
    principal = _principal(facts)
    if principal is None:
        return _check("load along fibres", "not run", "no in-plane load is stated"), False
    value, direction = principal
    near = [i + 1 for i, p in enumerate(plies) if _apart(p.angle_deg, direction) <= FIBRE_NEAR_DEG]
    sense = "tension" if value > 0 else "compression"
    where = f"the in-plane load's largest principal resultant is {sense} at {_num(direction)} degrees from x"
    if near:
        return _check("load along fibres", "pass", f"{where}; {len(near)} of {len(plies)} plies have their fibres within "
                                                   f"{_num(FIBRE_NEAR_DEG)} degrees of it"), False
    return _check("load along fibres", "warn", f"{where}, and no ply has its fibres within {_num(FIBRE_NEAR_DEG)} degrees of it: the "
                                               "matrix carries it, so the laminate is soft and weak that way"), True


def _failure(facts: dict[str, Any]) -> tuple[list[dict[str, str]], list[str]]:
    """The checks of the strength ratios: first ply, failure mode and criteria agree, with the situations they find."""
    earliest = facts.get("earliest")
    if "F1t" not in facts:
        reason = "the material has no strengths, so no failure is judged"
        return [_check("strengths", "not run", reason), _check("first ply", "not run", reason)], ["no-strengths"]
    checks = [_check("strengths", "pass", "the five strengths are given")]
    if earliest is None or facts.get(f"{earliest}_ratio") is None:
        return [*checks, _check("first ply", "not run", "no load reaches a criterion")], []
    found: list[str] = []
    ratio, ply, angle, mode = (facts[f"{earliest}_ratio"], facts[f"{earliest}_ply"], facts[f"{earliest}_angle"], facts[f"{earliest}_mode"])
    named = f"by {CRITERION_WORDS[earliest]} ply {ply} ({_num(angle)} degrees, counted from the bottom face) at R = {_num(ratio)}"
    if ratio < 1:
        checks.append(_check("first ply", "fail", f"the stated loads already pass first-ply failure: {named}, below 1"))
        found.append("fails-at-load")
    else:
        checks.append(_check("first ply", "pass", f"first ply fails {named}, at or above 1"))
    # the mode: the maximum-stress mode names the stress that limits the ply; an interactive criterion takes it from there when the same
    # ply governs both
    named_mode = mode if mode in MODE_COMPONENTS else facts.get("max_stress_mode") if facts.get("max_stress_ply") == ply else None
    if named_mode in MATRIX_MODES:
        checks.append(_check("failure mode", "warn", f"the first ply fails in its matrix ({named_mode}), a crack between its fibres: the "
                                                     "plies along the load may carry it on, so this is not the laminate's last load"))
        found.append("matrix-first")
    elif named_mode in FIBRE_MODES:
        checks.append(_check("failure mode", "pass", f"the first ply fails along its fibres ({named_mode})"))
    else:
        checks.append(_check("failure mode", "not run", "the criterion that governs names no mode, and maximum stress was not worked "
                                                        "on the same ply"))
    ratios = {c: facts[f"{c}_ratio"] for c in facts.get("criteria", []) if facts.get(f"{c}_ratio") is not None}
    if len(ratios) < 2:
        checks.append(_check("criteria agree", "not run", "only one criterion was worked"))
    else:
        low, high = min(ratios.values()), max(ratios.values())
        angles = {facts[f"{c}_angle"] for c in ratios}  # by angle: a mirrored ply under in-plane load is the same ply twice
        each = ", ".join(f"{CRITERION_WORDS[c]} R = {_num(r)} (ply {facts[f'{c}_ply']})" for c, r in ratios.items())
        if high > (1 + CRITERIA_SPREAD) * low or len(angles) > 1:
            checks.append(_check("criteria agree", "warn", f"the criteria differ: {each}"))
            found.append("criteria-differ")
        else:
            checks.append(_check("criteria agree", "pass", f"the criteria agree within {_num(CRITERIA_SPREAD * 100)} %: {each}"))
    return checks, found


def laminate_checks(facts: dict[str, Any], plies: Sequence[Ply], material: Lamina, typed: bool) -> dict[str, Any]:
    """The checks of a laminate's answer and the situations they find: `facts` is the answer's fact sheet (`laminate_problems.facts_of`),
    `plies` and `material` the engine's (in SI), `typed` whether the material was given by its constants rather than from the library."""
    values, unlikely = _values(material, typed, plies)
    axes, swapped = _axes(material, typed)
    failure, found = _failure(facts)
    along, across = _load_along(facts, plies)
    checks = [values, axes, *failure, along]
    present = set(found) | {name for name, on in (("values-unlikely", unlikely), ("fibre-axes-swapped", swapped),
                                                   ("load-across-fibres", across)) if on}
    return {"checks": checks, "situations": [name for name in SITUATIONS if name in present]}


def rule_situations(rules: Sequence[dict[str, Any]]) -> list[str]:
    """The Layup agent's situations of design rules as the engine judged them (`{rule, met, ...}`), in `LAYUP_SITUATIONS` order."""
    found = {RULE_SITUATIONS[r["rule"]] for r in rules if not r.get("met", True) and r.get("rule") in RULE_SITUATIONS}
    return [name for name in LAYUP_SITUATIONS if name in found]


def layup_checks(facts: dict[str, Any], plies: Sequence[Ply], summary: LaminateSummary) -> dict[str, Any]:
    """The stack's own checks (ADR-0210 amendment 1): the four design rules of one stack in the engine's words (`layup_rules`, ADR-0123),
    and, where a moment is stated, whether bending twists it (D16, D26 not zero). A rule not met warns; no number changes with it."""
    checks = [_check(RULE_NAMES[rule.rule], "pass" if rule.met else "warn", rule.words) for rule in layup_rules(plies)]
    found = rule_situations([{"rule": rule.rule, "met": rule.met} for rule in layup_rules(plies)])
    moments = any(float(facts.get(name) or 0) != 0 for name in ("Mx", "My", "Mxy"))
    if not moments:
        checks.append(_check("bending twist", "not run", "no moment is stated"))
    elif summary.coupling.bending_twisting:
        checks.append(_check("bending twist", "warn", "D16 and D26 are not zero: a moment also twists the laminate, so a plate of it held at "
                                                      "its corners or edges carries a twist the stated moment does not name"))
        found = [*found, "bend-twist"]
    else:
        checks.append(_check("bending twist", "pass", "D16 and D26 are zero: a moment bends the laminate without twisting it"))
    return {"checks": checks, "situations": [name for name in LAYUP_SITUATIONS if name in found]}
