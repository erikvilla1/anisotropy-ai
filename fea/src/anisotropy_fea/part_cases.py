"""A part solved once for each of listed values of one stated quantity, as cases (ADR-0171 amendment 7): a layup's total thickness on
the walls named, or the size of one load. An engineer asks the same part at five thicknesses, or at three loads, and reads the cases
side by side; nothing here computes a result: each case is the setup with that one value changed, solved as any setup is.

- `read_sweep`: the sweep as a request carries it, {"what": "total_thickness", "walls": [...], "values": [mm, ...]} or {"what": "load",
  "load": a load's id, "values": [N for a force, kPa for a pressure, ...]}: two to `MOST_CASES` values, each above 0, none twice.
- `case_setup`: the setup with the one value changed, a pure function. A total thickness scales every ply of each region on the walls
  named by one factor, so the plies keep their share of the thickness and their order; a region that holds a wall named and a wall not
  named is refused (it would change the wall not named too). A load's size scales its force, or sets its pressure, along the same
  direction and on the same side.
- `case_numbers`: what one case's answer gives to set beside the others: the lowest strength ratio and its wall and ply, the largest
  displacement, and every value read at a point (`part_mesh_study.point_values`).
- `solve_cases`: each case solved in turn (the `cases` stage), the first case's solve returned whole, with the cases' numbers beside.

A setup's own load cases (ADR-0169 amendment 13) are solved the same way: `load_case_setups` makes each case's setup, its patterns'
loads times their factors summed (a load in two patterns of a case takes both factors), a load whose factor comes to 0 left out; a
force, a moment or an acceleration times its factor, a pressure's size times the factor's size, pushing from the other side (or along
the other way) where the factor is below 0. `solve_load_cases` solves them all on each mesh its study takes (`part_solve.solve` with
`load_cases`): on our shell a static solve is linear, so each load is solved once and each case summed from those solutions, its
ratios read from its own stresses; elsewhere each case's setup is solved in turn. It answers the governing case whole, the one whose
lowest strength ratio is lowest, or whose largest displacement is largest where no ply has a ratio, with every case's numbers, loads,
point readings and paths, and the solver that answered it, beside.
"""

from __future__ import annotations

import copy
import math
from functools import partial
from collections.abc import Callable
from pathlib import Path

from .part_mesh_study import point_values
from .part_settle import settle
from .part_solve import PartSolveRefused, Solved, setup_ready

CASES_STAGE = "cases"
MOST_CASES = 8  # the cases one sweep solves, one after another, within one job's ceiling (as a coupon's sentence of several cases)
WHATS = ("total_thickness", "load")
UNITS = {"total_thickness": "mm", "edge force": "N", "point force": "N", "pressure": "kPa"}


def read_sweep(raw: object) -> dict:
    """The sweep as a request carries it, checked whole (see the module); PartSolveRefused, in a plain sentence, when it is not one."""
    if not isinstance(raw, dict) or raw.get("what") not in WHATS:
        raise PartSolveRefused("A sweep names what it changes: total_thickness or load")
    values = raw.get("values")
    if not isinstance(values, list) or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values):
        raise PartSolveRefused("A sweep lists its values as numbers")
    if not 2 <= len(values) <= MOST_CASES:
        raise PartSolveRefused(f"A sweep lists from 2 to {MOST_CASES} values")
    if any(v <= 0 for v in values):
        raise PartSolveRefused("A sweep's values are each above 0")
    if len({float(v) for v in values}) != len(values):
        raise PartSolveRefused("A sweep lists each value once")
    if raw["what"] == "total_thickness":
        walls = raw.get("walls")
        if not isinstance(walls, list) or not walls or not all(isinstance(w, str) and w for w in walls):
            raise PartSolveRefused("A sweep of a total thickness names its walls")
        return {"what": "total_thickness", "walls": list(dict.fromkeys(walls)), "values": [float(v) for v in values]}
    if not isinstance(raw.get("load"), str) or not raw["load"]:
        raise PartSolveRefused("A sweep of a load names the load, by its id")
    return {"what": "load", "load": raw["load"], "values": [float(v) for v in values]}


def unit_of(setup: dict, sweep: dict) -> str:
    """The unit of the sweep's values: mm for a thickness, N for a force, kPa for a pressure."""
    if sweep["what"] == "total_thickness":
        return UNITS["total_thickness"]
    load = _load(setup, sweep["load"])
    return UNITS[load["is"]]


def _load(setup: dict, ident: str) -> dict:
    load = next((entry for entry in setup.get("loads") or [] if isinstance(entry, dict) and entry.get("id") == ident), None)
    if load is None:
        raise PartSolveRefused(f"The sweep's load {ident} is not one of the setup's loads")
    if load.get("is") not in ("edge force", "point force", "pressure"):
        raise PartSolveRefused(f"The sweep's load {ident} is a {load.get('is')}: a sweep changes the size of a force or a pressure")
    return load


def case_setup(setup: dict, sweep: dict, value: float) -> dict:
    """The setup with the sweep's one value set (see the module); the setup given is never changed."""
    new = copy.deepcopy(setup)
    if sweep["what"] == "total_thickness":
        named = set(sweep["walls"])
        found = set()
        for region in new.get("regions") or []:
            walls = set(region.get("walls") or [])
            if not walls & named:
                continue
            if walls - named:
                raise PartSolveRefused(f"Region {region.get('id')} holds walls swept and walls not swept "
                                       f"({', '.join(sorted(walls - named))}): give those walls a layup of their own first")
            total = sum(float(ply["thickness_mm"]) for ply in region.get("plies") or [])
            if total <= 0:
                raise PartSolveRefused(f"Region {region.get('id')} has no thickness to scale")
            for ply in region["plies"]:
                ply["thickness_mm"] = float(ply["thickness_mm"]) * value / total
            found |= walls
        missing = sorted(named - found)
        if missing:
            raise PartSolveRefused(f"The sweep's wall{'s' if len(missing) > 1 else ''} {', '.join(missing)} "
                                   f"{'have' if len(missing) > 1 else 'has'} no layup to make thicker or thinner")
        return new
    load = _load(new, sweep["load"])
    if load["is"] == "pressure":
        load["pressure_kPa"] = value
        return new
    force = [float(v) for v in load.get("force_N") or [0, 0, 0]]
    size = math.sqrt(sum(v * v for v in force))
    if size == 0:
        raise PartSolveRefused(f"The sweep's load {load['id']} has no direction to scale along")
    load["force_N"] = [v * value / size for v in force]
    return new


def case_numbers(answer: dict) -> dict:
    """What one case's answer gives to set beside the others (see the module)."""
    rated = [wall for wall in answer.get("walls") or [] if wall.get("lowest_strength_ratio") is not None]
    lowest = min(rated, key=lambda wall: wall["lowest_strength_ratio"]) if rated else None
    moved = answer.get("displacement") or {}
    return {"lowest_strength_ratio": None if lowest is None else lowest["lowest_strength_ratio"],
            "wall": None if lowest is None else lowest["id"], "ply": None if lowest is None else lowest.get("ply"),
            "criterion": None if lowest is None else lowest.get("criterion"),
            "largest_displacement_mm": moved.get("largest_mm"), "displaced_wall": moved.get("wall"),
            "points": list(point_values(answer).values())}


def solve_cases(step_path: Path | str, part_map: dict, setup: dict, sweep: dict, element_size_mm: float | None = None,
                most_elements: int | None = None, on_stage: Callable[[str], None] | None = None,
                solve_at: Callable[..., Solved] = settle) -> tuple[Solved, dict]:
    """Each case solved in turn, as any setup is (`part_settle.settle`: its holes' rings, then its whole mesh where our shell answers a
    static setup, refined until they settle, ADR-0182 amendments 8 and 10): the first case's solve, whole, and the cases, {what, unit,
    walls or load, values, cases: [{value, numbers}]}. Every case's setup is made before the first is solved, so a sweep that cannot
    stand is refused before any solve."""
    sweep = read_sweep(sweep)
    unit = unit_of(setup, sweep)
    setups = [case_setup(setup, sweep, value) for value in sweep["values"]]
    first: Solved | None = None
    cases = []
    for value, each in zip(sweep["values"], setups):
        solved = solve_at(step_path, part_map, each, element_size_mm, most_elements=most_elements,
                          on_stage=on_stage if first is None else None)
        if first is None:
            first = solved
            if on_stage is not None:
                on_stage(CASES_STAGE)
        cases.append({"value": value, "numbers": case_numbers(solved.answer)})
    found = {"what": sweep["what"], "unit": unit, **({"walls": sweep["walls"]} if sweep["what"] == "total_thickness" else
                                                    {"load": sweep["load"]}),
             "values": sweep["values"], "cases": cases}
    return first, found


FLIPPED = {"side_a": "side_b", "side_b": "side_a"}
LOAD_CASES_STAGE = CASES_STAGE  # the page names it as a sweep's


def has_load_cases(setup: object) -> bool:
    """Whether the setup states load cases (ADR-0169 amendment 13)."""
    return isinstance(setup, dict) and bool(setup.get("cases"))


def _scaled(load: dict, factor: float) -> dict:
    """The load times the factor: its force, moment or acceleration, or its pressure's size, the side it pushes from (or the way it
    acts) turned where the factor is below 0."""
    new = copy.deepcopy(load)
    for key in ("force_N", "moment_N_mm", "acceleration_m_s2"):
        if key in new:
            new[key] = [float(v) * factor for v in new[key]]
    if new.get("is") == "pressure":
        new["pressure_kPa"] = float(new["pressure_kPa"]) * abs(factor)
        if factor < 0:
            if isinstance(new.get("acts"), dict):
                new["acts"]["along"] = [-float(v) for v in new["acts"]["along"]]
            elif new.get("pushes_on") in FLIPPED:
                new["pushes_on"] = FLIPPED[new["pushes_on"]]
    return new


def load_case_setups(setup: dict) -> list[tuple[dict, dict, dict[str, float]]]:
    """Each load case, its own setup and each load's factor in it (see the module): the setup without its patterns and cases, its loads
    those the case puts on, each times its summed factor, in the setup's order. A pure function: the setup given is never changed."""
    patterns = {pattern["id"]: pattern for pattern in setup.get("patterns") or []}
    base = all_loads(setup)
    out = []
    for case in setup.get("cases") or []:
        factor_of: dict[str, float] = {}
        for item in case["sum"]:
            for load in patterns[item["pattern"]]["loads"]:
                factor_of[load] = factor_of.get(load, 0.0) + float(item["factor"])
        each = copy.deepcopy(base)
        each["loads"] = [_scaled(load, factor_of[load["id"]]) for load in setup.get("loads") or [] if factor_of.get(load["id"], 0.0) != 0.0]
        out.append((case, each, factor_of))
    return out


def all_loads(setup: dict) -> dict:
    """The setup without its patterns and cases: every load at its stated size, as no case need put them on."""
    return copy.deepcopy({key: value for key, value in setup.items() if key not in ("patterns", "cases")})


def load_case_row(case: dict, answer: dict) -> dict:
    """What one load case's answer gives to set beside the others: its id and name, the solver that answered it, the numbers a sweep's
    case gives (`case_numbers`), each load's total, and the paths' readings where the setup states paths."""
    from .part_solve import lowest_core_ratio

    core = {"lowest_core_shear_ratio": lowest_core_ratio(answer)} if "core_shear" in answer else {}  # ADR-0169 amendment 14
    return {"id": case["id"], "name": case.get("name"), "solver": (answer.get("solver") or {}).get("name"), **case_numbers(answer), **core,
            "loads": answer.get("loads") or [], **({"paths": answer["paths"]} if answer.get("paths") else {})}


def governing(rows: list[dict]) -> int:
    """The governing case's place in `rows`: the lowest strength ratio where a case has one, a ply's or a core's shear (ADR-0169
    amendment 14), else the largest displacement."""
    def lowest(row: dict) -> float | None:
        ratios = [r for r in (row["lowest_strength_ratio"], row.get("lowest_core_shear_ratio")) if r is not None]
        return min(ratios) if ratios else None

    rated = [k for k, row in enumerate(rows) if lowest(row) is not None]
    if rated:
        return min(rated, key=lambda k: lowest(rows[k]))
    return max(range(len(rows)), key=lambda k: rows[k]["largest_displacement_mm"] or 0.0)


def solve_load_cases(step_path: Path | str, part_map: dict, setup: dict, element_size_mm: float | None = None,
                     most_elements: int | None = None, on_stage: Callable[[str], None] | None = None,
                     solve_at: Callable[..., Solved] | None = None, study: Callable[..., Solved] = settle) -> tuple[Solved, dict, dict]:
    """The setup's load cases solved (see the module), after its check passes whole, patterns and cases with it: the governing case's
    solve and setup, and the cases, {"governing": its id, "cases": a row per case (`load_case_row`)}. The mesh is studied as any
    setup's is (`study`, `part_settle.settle`), each mesh solving every case (`part_solve.solve` with `load_cases`: on our shell each
    load once, the cases summed from them), the governing case's answer the one the study reads; every case is on the one mesh and from
    one solver. `solve_at` stands in for `part_solve.solve` (a test's, or one shell's)."""
    from .part_solve import solve

    setup_ready(part_map, setup)
    cases = load_case_setups(setup)
    one = partial(solve_at or solve, load_cases=cases)
    solved = study(step_path, part_map, all_loads(setup), element_size_mm, most_elements=most_elements, on_stage=on_stage, solve_at=one)
    if on_stage is not None:
        on_stage(LOAD_CASES_STAGE)
    ident = solved.answer["governing_case"]
    return solved, next(own for case, own, _ in cases if case["id"] == ident), {"governing": ident, "cases": solved.answer["load_cases"]}
