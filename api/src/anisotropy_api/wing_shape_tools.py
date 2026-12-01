"""A wing's shape judged as CAD changes it (ADR-0150), as a coupon's is by its setup check (ADR-0148).

The engine reads the shape and makes the typed changes (`anisotropy_engine.wing.shape_changes`); here the wing is worked and judged by
three things that already hold the wing's rules, none of them copied: the engine's reading of the wing file (the spars' order, the caps'
fit, the airfoil's height at each spar, the ribs), the fea package's shape built from it in Gmsh's OpenCASCADE (a skin thicker than the
airfoil, a spar aft of where the skins meet) and the hand calculation (ADR-0115). The shape is built by a warm worker of the live solver
(`LiveSolver.wing_shape`); the API itself depends on the engine alone (ADR-0051).

`judged` gives the states of `shape_tools.judged`, with a wing's meaning:

- `fail`: the description refuses the changed shape, the shape cannot be built, or the hand calculation cannot work it.
- `incomplete`: nothing is wrong with the shape, but something outside it stops the wing being built or checked in full, named in
  `waiting_on`: the shape could not be built here (no Gmsh, or no worker), or the finite element check needs what FEA sets (the ribs'
  layup, a core's stiffness).
- `warn`: the shape is built, and the hand calculation finds a margin below zero.
- `pass`: the shape is built and the hand calculation finds every margin zero or more.
- `unchecked`: nothing was worked (a change was refused, so nothing changed).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from anisotropy_engine.wing.analysis import analyze_wing
from anisotropy_engine.wing.changes import wing_summary
from anisotropy_engine.wing.wing_file import wing_from_dict, wing_report

UNSOLVABLE = "These values do not give a finite, solvable wing. Check the values and their units."
NOT_BUILT_HERE = "The 3D shape could not be built here just now, so it is checked by the description and the hand calculation alone."


def _finite(value: Any) -> bool:
    if isinstance(value, dict):
        return all(_finite(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return all(_finite(v) for v in value)
    return not isinstance(value, float) or math.isfinite(value)


class Refusal(str):
    """The reason a wing cannot be worked, in the engine's words, and what refused it: its description, or the hand calculation."""

    by: str

    def __new__(cls, words: str, by: str) -> "Refusal":
        made = super().__new__(cls, words)
        made.by = by
        return made


def worked(data: dict) -> tuple[dict[str, Any] | None, Refusal | None]:
    """The hand calculation's summary of a wing file (the passes, the lowest margin and where, each check's lowest margin, the mass, the
    largest tip deflection, the first bending frequency, the strengths' basis) with its units, or the reason it cannot be worked."""
    try:
        wing, envelope = wing_from_dict(data)
    except (ValueError, TypeError, KeyError) as exc:
        return None, Refusal(str(exc) or exc.__class__.__name__, "The wing's description")
    try:
        result = analyze_wing(wing, envelope)
        report = wing_report(result, data["units"], data["envelope"]["speed_unit"])
        if not _finite(report):
            raise FloatingPointError("Non-finite result")
    except (FloatingPointError, OverflowError, ZeroDivisionError, np.linalg.LinAlgError):
        return None, Refusal(UNSOLVABLE, "The hand calculation")
    except (ValueError, TypeError, KeyError) as exc:
        return None, Refusal(str(exc) or exc.__class__.__name__, "The hand calculation")
    return {**wing_summary(report), "units": {k: report["units"][k] for k in ("mass", "deflection")}}, None


def _margin(value: float | None) -> str:
    return "none" if value is None else f"{value:+.3f}".replace("-", "−")


def judged(refused: Refusal | str | None, built: dict[str, Any] | None, summary: dict[str, Any] | None, *, worked_out: bool = True) -> dict[str, Any]:
    """What the description, the shape built and the hand calculation say of a wing's shape (the states above). `refused` is the engine's
    reason when it refuses the description or cannot work it; `built` the fea package's answer (None when it could not be asked);
    `summary` the hand calculation's. `worked_out` False: nothing was worked, so `unchecked`."""
    if not worked_out:
        return {"state": "unchecked", "problems": [], "waiting_on": []}
    problems: list[dict[str, Any]] = []
    waiting_on: list[dict[str, Any]] = []
    if refused is not None:
        problems.append({"item": getattr(refused, "by", "The wing's description"), "state": "fail", "message": str(refused)})
    elif built is not None and built.get("state") == "refused":
        problems.append({"item": "The shape", "state": "fail", "message": built.get("reason") or "the shape cannot be built"})
    else:
        if built is None or built.get("state") != "built":
            waiting_on.append({"item": "The shape", "message": NOT_BUILT_HERE})
        else:
            waiting_on += [{"item": "The finite element check", "message": message} for message in built.get("waiting_on") or []]
        if summary is not None and summary.get("passes") is False:
            governing = summary.get("governing") or {}
            margin = governing.get("margin_ultimate")
            if margin is not None and margin < 0:
                message = (f"The hand calculation finds a margin below zero: {_margin(margin)} at ultimate load, {governing.get('check')}, "
                           f"case {governing.get('case')} ({governing.get('label')})")
            else:
                message = "The hand calculation finds a margin at proof load below zero; every margin at ultimate load is zero or more"
            problems.append({"item": "The hand calculation", "state": "warn", "message": message})
    if any(p["state"] == "fail" for p in problems):
        state = "fail"
    elif waiting_on:
        state = "incomplete"
    else:
        state = "warn" if problems else "pass"
    return {"state": state, "problems": problems, "waiting_on": waiting_on}


def parts_of(built: dict[str, Any] | None) -> dict[str, Any] | None:
    """The parts the shape was built of, as the STEP file names them, each with its layup and area, and the mass: the zones FEA fills."""
    if built is None or built.get("state") != "built":
        return None
    return {"units": built.get("units"), "parts": [{k: part.get(k) for k in ("name", "layup", "thickness", "area", "mass")} for part in built.get("parts") or []],
            "mass": built.get("mass")}
