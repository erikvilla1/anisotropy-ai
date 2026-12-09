"""A part's mesh study (ADR-0189, slice F2b of the FEA agent): the part solved on three meshes, each finer everywhere than the one
before, and what its answer does as the mesh shrinks.

An analyst who is asked whether a result can be trusted solves the model again on a finer mesh, and again, and looks at whether the
numbers stop moving. This is that study on a part. The first mesh is the solve's own (`part_solve.solve`, at the request's size or the
solve's rule); each next one has its element size divided by `RATIO` and the elements round each hole (`part_solve.ring_edge`)
multiplied by it, so the whole mesh, rings and all, shrinks by one factor. Any refinement the setup states (ADR-0188) is kept, as an
analyst keeps a local seed while the global seed shrinks.

Two numbers of the answer are followed: the lowest strength ratio of the part and its wall, and the largest displacement. Each series
of three is judged by the coupon's own rule, one rule in one place (`hole_study.estimate`: Celik et al.'s grid convergence index for
uneven steps, with the order and factor of safety `hole_study.order_and_safety` gives): a number has settled when the three move one
way, the steps shrinking as the mesh does, and the error estimated left in the last is under `hole_study.SETTLED` of it. A number whose
steps do not shrink, or shrink far slower than the elements' order (`SLOW_ORDER`), is not settling: at a singular point (a point
force, the end of a held edge, ADR-0186) the stress grows without end as the mesh shrinks, so the study says so in place of an
estimate. A displacement settles first; a peak stress last.

The study stops where the next mesh would pass the solve's ceiling on elements (`part_solve.most_elements_for`, `STUDY_MOST` where none
is stated), or the part cannot be meshed finer, and says how many meshes it solved; with fewer than three, nothing is estimated.

Elements much smaller than a laminate is thick change what CalculiX's expanded shells read (ADR-0169 amendment 5), so when the part is
answered on CalculiX's shells (S8R; a flat sheet loaded in its plane is one layer, CPS8R, and has none) and the finest element is
smaller than the thickest wall's laminate, the study says that its series may move for
that reason as well as the mesh's.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from . import hole_study
from .part_solve import (
    GROWN_SPARE,
    ROUND_A_HOLE,
    PartSolveRefused,
    PartTooLarge,
    Solved,
    _and,
    expected_elements,
    most_elements_for,
    solve,
)

SCHEMA = "anisotropy.part-mesh-study.v1"
RATIO = hole_study.RATIO  # each mesh's element size is the one before over this, and its elements round a hole the one before times it
MESHES = 3  # the meshes the study solves: the fewest the rule estimates from
STUDY_MOST = 30_000  # the ceiling where the solve states none: the hosted job's (`part_job.MOST_ELEMENTS`)
STUDY_STAGE = "study"  # the stage a job is told while the study solves its finer meshes
SLOW_ORDER = 1.0  # a series closing at an order below this, half the elements' own (`hole_study.FORMAL_ORDER`), closes as a singular
# point's does: a stress growing as the element size to a power under one (a point force's, a held edge's end), not the mesh's error
RATIO_NAME = "lowest strength ratio"
DISPLACEMENT_NAME = "largest displacement"
# the quantity each followed number is in `hole_study.FORMAL_ORDERS`, the one table of the orders a study settles at (ADR-0030 amendment 16)
QUANTITY = {"lowest_strength_ratio": "part lowest strength ratio", "largest_displacement_mm": "part largest displacement"}


def study(step_path: Path | str, part_map: dict, setup: dict, element_size_mm: float | None = None, workdir: Path | str | None = None,
          ccx: str | None = None, most_elements: int | None = None, on_stage: Callable[[str], None] | None = None,
          solve_at: Callable[..., Solved] | None = None) -> tuple[Solved, dict]:
    """The part solved (`part_solve.solve`, the same arguments) and solved again on finer meshes (see the module). Answers the last
    solve and the study (`SCHEMA`): each mesh's size, elements round a hole, elements, numbers and seconds; each number's series, its
    estimate and whether it settled; whether the study stopped at the ceiling or where the part could not be meshed finer; and its
    sentence. `solve_at` stands in for `part_solve.solve` (a test's)."""
    run = solve_at or solve
    began = time.perf_counter()
    first = run(step_path, part_map, setup, element_size_mm, workdir, ccx, most_elements, on_stage)
    stage = on_stage or (lambda _: None)
    stage(STUDY_STAGE)
    size = first.model.element_size_mm
    round_a_hole = int(getattr(first.model, "round_a_hole", ROUND_A_HOLE) or ROUND_A_HOLE)
    plies_of = {wall: len(region.plies) for region in first.setup.regions for wall in region.walls}
    most = most_elements_for(most_elements or STUDY_MOST, [plies_of.get(wall["id"], 1) for wall in part_map["walls"]],
                             [float(wall["area_mm2"]) for wall in part_map["walls"]])
    meshes = [mesh_entry(first, size, round_a_hole, float(first.answer.get("seconds") or 0.0))]
    last, limit, refused = first, False, None
    for k in range(1, MESHES):
        finer, rings = size / RATIO**k, int(round(round_a_hole * RATIO**k))
        if expected_elements(part_map, finer, rings) * GROWN_SPARE > most:
            limit = True
            break
        started = time.perf_counter()
        try:
            last = run(step_path, part_map, setup, finer, workdir, ccx, most_elements, None, round_a_hole=rings)
        except PartTooLarge:
            limit = True
            break
        except PartSolveRefused as why:
            refused = str(why)
            break
        meshes.append(mesh_entry(last, finer, rings, time.perf_counter() - started))
    thickest = max((region.thickness_m for region in first.setup.regions), default=0.0) * 1e3
    shells_differ = (last.answer["mesh"].get("element") == "S8R" and (last.answer.get("solver") or {}).get("name") == "CalculiX"
                     and meshes[-1]["element_size_mm"] < thickest)
    return last, study_answer(meshes, limit, refused, most, thickest if shells_differ else None, time.perf_counter() - began)


def mesh_entry(solved: Solved, size: float, round_a_hole: int, seconds: float) -> dict:
    """One mesh of the study: its size, its elements round a hole and in all, and the two numbers it reads."""
    rated = [(wall["lowest_strength_ratio"], wall["id"]) for wall in solved.answer["walls"] if wall.get("lowest_strength_ratio") is not None]
    lowest = min(rated) if rated else (None, None)
    holes = [hole["elements"] for hole in getattr(solved.model, "holes", None) or []]
    return {"element_size_mm": size, "round_a_hole": round_a_hole if holes else None, "elements_round": min(holes) if holes else None,
            "elements": int(solved.answer["mesh"]["elements"]), "lowest_strength_ratio": lowest[0], "wall": lowest[1],
            "largest_displacement_mm": float(solved.answer["displacement"]["largest_mm"]), "seconds": round(seconds, 2)}


def followed(meshes: list[dict], key: str, name: str) -> dict | None:
    """One number's series over the meshes, its estimate on the last three (`hole_study.estimate`, the sizes the meshes' element
    sizes) and whether it settled; `singular` when it has not settled and its steps grow as the mesh shrinks, or shrink at an order
    under `SLOW_ORDER`, the marks of a singular point. None when a mesh reads no such number."""
    values = [entry[key] for entry in meshes]
    if any(value is None for value in values):
        return None
    found = hole_study.estimate(values, [entry["element_size_mm"] for entry in meshes], quantity=QUANTITY[key]) if len(values) >= 3 else None
    steps = [abs(b - a) for a, b in zip(values, values[1:])]
    growing = len(steps) >= 2 and steps[-1] > steps[-2] > hole_study.STILL * (abs(values[-1]) or 1.0)
    slow = found is not None and found.get("order") is not None and found["order"] < SLOW_ORDER
    settled = hole_study.settled(found)
    return {"name": name, "values": values, "estimate": found, "settled": settled, "singular": not settled and (growing or slow),
            "left": None if found is None else found.get("left")}


def study_answer(meshes: list[dict], limit: bool, refused: str | None, most: int, thick_mm: float | None, seconds: float) -> dict:
    """The study as the part-result and the FEA agent read it (`SCHEMA`), with its sentence."""
    numbers = [n for n in (followed(meshes, "lowest_strength_ratio", RATIO_NAME), followed(meshes, "largest_displacement_mm", DISPLACEMENT_NAME))
               if n is not None]
    sizes = _and([f"{entry['element_size_mm']:.4g}" for entry in meshes]) + " mm"
    out = [f"Solved on {len(meshes)} mesh{'es' if len(meshes) != 1 else ''}, the elements {sizes}"
           + (f" ({_and([str(entry['elements']) for entry in meshes])} elements)." if meshes else ".")]
    for number in numbers:
        read = ", ".join(f"{value:.4g}" for value in number["values"])
        if len(meshes) < MESHES:
            out.append(f"The {number['name']} read {read}: too few meshes to estimate what is left.")
        elif number["settled"]:
            out.append(f"The {number['name']} read {read} and has settled: the error left in the last is estimated at "
                       f"{100 * number['left']:.2g} %, under the {100 * hole_study.SETTLED:g} % taken as settled.")
        elif number["singular"]:
            out.append(f"The {number['name']} read {read} and is not settling: it keeps moving as a value at a singular point does, "
                       "where the mesh decides the value, not the part.")
        elif number["left"] is not None:
            out.append(f"The {number['name']} read {read} and has not settled: the error left in the last is estimated at "
                       f"{100 * number['left']:.2g} %, past the {100 * hole_study.SETTLED:g} % taken as settled.")
        else:
            out.append(f"The {number['name']} read {read} and has not settled: the three do not move one way with shrinking steps, so the "
                       "error left cannot be estimated.")
    if limit:
        out.append(f"A finer mesh would pass the {most:,} elements a solve here may hold.")
    if refused:
        out.append(f"A finer mesh could not be made: {refused}")
    if thick_mm is not None:
        out.append(f"Its finest elements are smaller than the thickest laminate ({thick_mm:.3g} mm), where CalculiX's expanded shells read "
                   "differently, so part of the change may be the shells', not the mesh's.")
    return {"schema": SCHEMA, "ratio": RATIO, "meshes": meshes, "numbers": numbers,
            "settled": len(meshes) >= MESHES and bool(numbers) and all(n["settled"] for n in numbers),
            "at_the_limit": limit, "refused": refused, "most": most, "mark": hole_study.SETTLED,
            "shells_may_differ": thick_mm is not None, "seconds": round(seconds, 1), "says": " ".join(out)}
