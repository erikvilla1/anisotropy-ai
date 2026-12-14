"""A part's mesh study (ADR-0189, slice F2b of the FEA agent): the part solved on three meshes, each finer everywhere than the one
before, and what its answer does as the mesh shrinks.

An analyst who is asked whether a result can be trusted solves the model again on a finer mesh, and again, and looks at whether the
numbers stop moving. This is that study on a part. The first mesh is the solve's own (`part_solve.solve`, at the request's size or the
solve's rule); each next one has its element size divided by `RATIO` and the elements round each hole (`part_solve.ring_edge`)
multiplied by it, and the rows a narrow wall is laid in across its narrowest span on our shell (`part_solve.ACROSS_OURS`) multiplied by
it too (ADR-0189 amendment 3: a smaller size alone leaves the rows as they were, so a point read inside a row beside a held edge read
the same on every mesh and was said settled far from its value), so the whole mesh, rings and rows and all, shrinks by one factor. Any refinement the setup states (ADR-0188) is kept, as an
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
    HOLE_CHECK,
    ROUND_A_HOLE,
    PartSolveRefused,
    PartTooLarge,
    Solved,
    _and,
    expected_elements,
    most_elements_for,
    narrow_elements,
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
SMALL = 0.01  # a value read at a point under this share of the largest read at its height is small: its relative change is not judged
WALL_COMPONENTS = ("sigma_x", "sigma_y", "tau_xy")  # a point read's in-plane stress in the wall's 0 and 90 degree directions
SHEAR_COMPONENTS = ("tau_xz", "tau_yz")  # and its transverse shear
TRANSVERSE_LIMIT = ("The transverse shear at a point is estimated from its element's shear forces, the plies sharing them as in "
                    "cylindrical bending: where the wall bends both ways at once, or near a support or an edge, the true share differs, "
                    "and a model with each ply as a solid is the check.")
# the quantity each followed number is in `hole_study.FORMAL_ORDERS`, the one table of the orders a study settles at (ADR-0030 amendment 16)
QUANTITY = {"lowest_strength_ratio": "part lowest strength ratio", "largest_displacement_mm": "part largest displacement"}
# each value read at a point (`point_values`, ADR-0189 amendment 2): a displacement closes at the elements' second order; a stress at a
# point has shown no order on a part's mesh, so it is estimated as a quantity with none (`hole_study.FORMAL_ORDERS`, ADR-0182 amendment 16)
POINT_DISPLACEMENT = "part displacement at a point"
POINT_STRESS = "part stress at a point"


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
    rows0 = int(getattr(first.model, "across", 0) or 0)  # the rows the first laid across its narrow walls: each mesh lays more by RATIO
    meshes = [mesh_entry(first, size, round_a_hole, float(first.answer.get("seconds") or 0.0))]
    last, limit, refused = first, False, None
    for k in range(1, MESHES):
        finer, rings = size / RATIO**k, int(round(round_a_hole * RATIO**k))
        rows = int(round(rows0 * RATIO**k))
        if (expected_elements(part_map, finer, rings) + (narrow_elements(part_map, finer, rows) if rows0 else 0.0)) * GROWN_SPARE > most:
            limit = True
            break
        started = time.perf_counter()
        try:
            last = run(step_path, part_map, setup, finer, workdir, ccx, most_elements, None, round_a_hole=rings,
                       **({"across": rows} if rows0 else {}))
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
    found = study_answer(meshes, limit, refused, most, thickest if shells_differ else None, time.perf_counter() - began,
                         model_limits(last.answer))
    holes_by_study(last.answer, found)
    return last, found


def holes_by_study(answer: dict, found: dict) -> None:
    """The check of the stress at the holes (`part_solve.hole_peaks`) on the study's last mesh, judged by the study where it can be
    (ADR-0189 amendment 4). One mesh's check knows only how closely `ROUND_A_HOLE` elements round a hole read a peak, so on a study's
    finer meshes, whose rings it refined with the rest (96, 144 round), it said the count was not measured, beside the study's own
    sentence that every value had settled. Where the study followed the part's lowest strength ratio on a wall the check names, over
    `MESHES` meshes, that series is the measure: settled, the check holds for that wall; not settled, it says so. A wall the check names
    whose ratio the study did not follow (the lowest lies elsewhere) stays not known from this mesh, said so. Changed in place."""
    checks = answer.get("checks") or []
    hole = next((c for c in checks if isinstance(c, dict) and c.get("name") == HOLE_CHECK), None)
    ratio = next((n for n in found.get("numbers") or [] if n.get("name") == RATIO_NAME), None)
    meshes = found.get("meshes") or []
    if hole is None or hole.get("passed") or ratio is None or len(meshes) < MESHES:
        return
    past = list(hole.get("walls") or [])
    wall = meshes[-1].get("wall")
    if wall not in past:
        return
    rest = [w for w in past if w != wall]
    rings = _and([str(m["elements_round"]) for m in meshes if m.get("elements_round")])
    told = (f"the study refined the elements round each hole with the rest of the mesh ({rings} round) and followed the lowest "
            f"strength ratio, beside the holes of {wall}: ")
    told += (f"it settled over the {len(meshes)} meshes, so the stress beside them is read as closely as the study says"
             if ratio.get("settled") else f"it did not settle over the {len(meshes)} meshes, so it is not known from them")
    if rest:
        told += f"; the strength ratio of {_and(rest)} was not followed, so it is not known from this mesh"
    kept = rest + ([] if ratio.get("settled") else [wall])
    answer["checks"] = [c for c in checks if c is not hole] + [{
        **hole, "passed": not kept, "walls": kept, "by_study": True, "says": told}]


def mesh_entry(solved: Solved, size: float, round_a_hole: int, seconds: float) -> dict:
    """One mesh of the study: its size, its elements round a hole and in all, and the two numbers it reads."""
    rated = [(wall["lowest_strength_ratio"], wall["id"]) for wall in solved.answer["walls"] if wall.get("lowest_strength_ratio") is not None]
    lowest = min(rated) if rated else (None, None)
    holes = [hole["elements"] for hole in getattr(solved.model, "holes", None) or []]
    return {"element_size_mm": size, "round_a_hole": round_a_hole if holes else None, "elements_round": min(holes) if holes else None,
            "elements": int(solved.answer["mesh"]["elements"]), "lowest_strength_ratio": lowest[0], "wall": lowest[1],
            "largest_displacement_mm": float(solved.answer["displacement"]["largest_mm"]), "seconds": round(seconds, 2),
            "read": point_values(solved.answer)}


def point_values(answer: dict) -> dict[str, dict]:
    """The values a solve read at its points (ADR-0189 amendment 2), each by a key the same on every mesh: how far each point moves, and
    at each height asked (ADR-0198 amendment 4) each ply's stress in the wall's 0 and 90 degree directions and the transverse shear,
    with its words, where it is, its unit and its value."""
    out: dict[str, dict] = {}
    for probe in answer.get("probes") or []:
        at = probe.get("name") or f"{probe['id']} on {probe['wall']}"
        moved = probe.get("displacement_mm")
        if moved is not None:
            out[f"{probe['id']} moves"] = {"name": f"how far {probe['id']} moves", "where": at, "unit": "mm",
                                           "value": float(sum(v * v for v in moved) ** 0.5)}
        for k, height in enumerate(probe.get("at_heights") or []):
            where = f"{at}, {height['asked']}"
            for ply in height["plies"]:
                for c, component in enumerate(WALL_COMPONENTS):
                    out[f"{probe['id']} h{k} ply {ply['ply']} {component}"] = {
                        "name": f"{component} of ply {ply['ply']}", "where": where, "unit": "MPa", "value": float(ply["stress_wall_MPa"][c])}
            for c, component in enumerate(SHEAR_COMPONENTS if height.get("transverse_shear_MPa") is not None else ()):
                out[f"{probe['id']} h{k} {component}"] = {"name": component, "where": where, "unit": "MPa",
                                                          "value": float(height["transverse_shear_MPa"][c])}
    return out


def followed_values(values: list[float], meshes: list[dict], name: str, where: str | None = None, unit: str = "",
                    small: bool = False, *, quantity: str) -> dict:
    """One series as `followed` judges it, from its values on the meshes, with where it is, its unit and its sentence; a value `small`
    beside the others read with it is given and not judged (its relative change says nothing of the values that matter there).
    `quantity` names what the values are in `hole_study.FORMAL_ORDERS`."""
    found = (hole_study.estimate(values, [entry["element_size_mm"] for entry in meshes], quantity=quantity)
             if len(values) >= 3 and not small else None)
    steps = [abs(b - a) for a, b in zip(values, values[1:])]
    growing = not small and len(steps) >= 2 and steps[-1] > steps[-2] > hole_study.STILL * (abs(values[-1]) or 1.0)
    slow = found is not None and found.get("order") is not None and found["order"] < SLOW_ORDER
    settled = hole_study.settled(found)
    number = {"name": name, "where": where, "unit": unit, "values": values, "estimate": found, "settled": settled,
              "singular": not settled and (growing or slow), "left": None if found is None else found.get("left"), "small": small}
    number["says"] = number_words(number, len(meshes))
    return number


def number_words(number: dict, meshes: int) -> str:
    """One number's series in a sentence."""
    unit = f" {number['unit']}" if number.get("unit") else ""
    read = ", ".join(f"{value:.4g}" for value in number["values"]) + unit
    named = number["name"] + (f" at {number['where']}" if number.get("where") else "")
    if number.get("small"):
        return f"The {named} read {read}: small beside the others read there, so its change is not judged."
    if meshes < MESHES:
        return f"The {named} read {read}: too few meshes to estimate what is left."
    if number["settled"]:
        return (f"The {named} read {read} and has settled: the error left in the last is estimated at {100 * number['left']:.2g} %, "
                f"under the {100 * hole_study.SETTLED:g} % taken as settled.")
    if number["singular"]:
        return (f"The {named} read {read} and is not settling: it keeps moving as a value at a singular point does, where the mesh "
                "decides the value, not the part.")
    if number["left"] is not None:
        return (f"The {named} read {read} and has not settled: the error left in the last is estimated at {100 * number['left']:.2g} %, "
                f"past the {100 * hole_study.SETTLED:g} % taken as settled.")
    return f"The {named} read {read} and has not settled: the three do not move one way with shrinking steps, so the error left cannot be estimated."


def followed(meshes: list[dict], key: str, name: str) -> dict | None:
    """One number's series over the meshes, its estimate on the last three (`hole_study.estimate`, the sizes the meshes' element
    sizes) and whether it settled; `singular` when it has not settled and its steps grow as the mesh shrinks, or shrink at an order
    under `SLOW_ORDER`, the marks of a singular point. None when a mesh reads no such number."""
    values = [entry[key] for entry in meshes]
    if any(value is None for value in values):
        return None
    where = meshes[-1].get("wall") if key == "lowest_strength_ratio" else None
    return followed_values(values, meshes, name, where, "mm" if key == "largest_displacement_mm" else "", quantity=QUANTITY[key])


def point_numbers(meshes: list[dict]) -> list[dict]:
    """Every value read at a point on every mesh (`point_values`), followed; a stress under `SMALL` of the largest read at its height
    on the last mesh is small."""
    keys = [key for key in (meshes[-1].get("read") or {}) if all(key in (entry.get("read") or {}) for entry in meshes)]
    largest: dict[str, float] = {}
    for key in keys:
        found = meshes[-1]["read"][key]
        if found["unit"] == "MPa":
            largest[found["where"]] = max(largest.get(found["where"], 0.0), abs(found["value"]))
    out = []
    for key in keys:
        found = meshes[-1]["read"][key]
        small = found["unit"] == "MPa" and abs(found["value"]) < SMALL * largest.get(found["where"], 0.0)
        out.append(followed_values([entry["read"][key]["value"] for entry in meshes], meshes, found["name"], found["where"], found["unit"],
                                   small, quantity=POINT_DISPLACEMENT if found["unit"] == "mm" else POINT_STRESS))
    return out


def model_limits(answer: dict) -> list[dict]:
    """What the model itself leaves out, beside what the mesh does (the second half of how far a value can be trusted): the transverse
    shear's estimate where a point read gives it, and what the second solver found where it checked the answer."""
    out = []
    if any(height.get("transverse_shear_MPa") is not None for probe in answer.get("probes") or [] for height in probe.get("at_heights") or []):
        out.append({"kind": "theory limit", "says": TRANSVERSE_LIMIT})
    for check in answer.get("checks") or []:
        if check.get("name") == "twin" and check.get("run", True) is not False and check.get("says"):
            entry = {"kind": "second solver", "says": check["says"]}
            if check.get("displacement") is not None:
                entry["difference"] = check["displacement"]
            out.append(entry)
    return out


def study_answer(meshes: list[dict], limit: bool, refused: str | None, most: int, thick_mm: float | None, seconds: float,
                 model: list[dict] | None = None) -> dict:
    """The study as the part-result and the FEA agent read it (`SCHEMA`), with its sentence: `numbers` the part's two and `read` each
    value read at a point (ADR-0189 amendment 2), every one in one shape (its name, where, unit, values, estimate, settled, singular,
    left and sentence), and `model` what the model leaves out beside the mesh."""
    numbers = [n for n in (followed(meshes, "lowest_strength_ratio", RATIO_NAME), followed(meshes, "largest_displacement_mm", DISPLACEMENT_NAME))
               if n is not None]
    read = point_numbers(meshes) if meshes else []
    sizes = _and([f"{entry['element_size_mm']:.4g}" for entry in meshes]) + " mm"
    out = [f"Solved on {len(meshes)} mesh{'es' if len(meshes) != 1 else ''}, the elements {sizes}"
           + (f" ({_and([str(entry['elements']) for entry in meshes])} elements)." if meshes else ".")]
    for number in numbers:
        out.append(number_words({**number, "where": None, "unit": ""}, len(meshes)))
    judged = [n for n in read if not n["small"]]
    if judged and len(meshes) >= MESHES:
        held = sum(1 for n in judged if n["settled"])
        out.append(f"Of the {len(judged)} values read at points, {held} {'has' if held == 1 else 'have'} settled"
                   + (f"; {len(judged) - held} {'has' if len(judged) - held == 1 else 'have'} not (each says so)." if held < len(judged) else "."))
    if limit:
        out.append(f"A finer mesh would pass the {most:,} elements a solve here may hold.")
    if refused:
        out.append(f"A finer mesh could not be made: {refused}")
    if thick_mm is not None:
        out.append(f"Its finest elements are smaller than the thickest laminate ({thick_mm:.3g} mm), where CalculiX's expanded shells read "
                   "differently, so part of the change may be the shells', not the mesh's.")
    return {"schema": SCHEMA, "ratio": RATIO, "meshes": meshes, "numbers": numbers, "read": read, "model": list(model or []),
            "settled": len(meshes) >= MESHES and bool(numbers) and all(n["settled"] for n in numbers),
            "at_the_limit": limit, "refused": refused, "most": most, "mark": hole_study.SETTLED,
            "shells_may_differ": thick_mm is not None, "seconds": round(seconds, 1), "says": " ".join(out)}
