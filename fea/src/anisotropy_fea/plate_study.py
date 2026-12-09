"""A plate's mesh refined until its answer and its largest deflection settle (ADR-0030 amendment 17), the open-hole coupon's rule
(amendment 13, `hole_study`) and the bending coupon's (amendment 16, `bend_study`) on a plate loaded out of its plane.

A plate's answer is read over its whole model, at the element centroids, its free edges and its held edges (ADR-0108 amendments 6 and
7), and its largest deflection at the nodes; each closes as the mesh is refined, the deflection at about second order and the answer by
several percent on a clamped plate's default mesh, so one mesh does not say how far either is from its limit. The plate is solved by our
kernel alone with its columns and rows as built, then with an element size `RATIO` times smaller, and so on, each mesh laid as the form
lays one from a size (`counts`: as many columns and rows as the size goes into the width and the length, to the nearest even count, so a
plate keeps a node at its middle, and where one near it does, a count that keeps every drawn region's sides on node lines, so a pad or a
patch covers the same area on every mesh). The run's files, and a model the page downloads, state the columns and rows the study settled on,
the rows in two halves either side of mid-length as the form's "Your Abaqus mesh" takes them (`with_mesh`). From the last
three solves the error left in each quantity is estimated by the one rule (`hole_study.estimate`): the answer (the first-ply failure
factor the verdict reads, or with no criterion the largest stress along the fibres over the plate, `Peak`), which has no formal order,
and the largest deflection, which closes at the bilinear element's second order (`hole_study.FORMAL_ORDERS`, "plate deflection"). The
mesh has settled when both are under `hole_study.SETTLED` of their last value. The run then uses the last mesh.

Where the next size would pass the kernel's element limit before both settle, the study solves the series of three that ends at the
finest size that fits, in the study's own steps even where the first of them is coarser than the mesh as built (amendment 20: a series
clamped at the mesh as built stepped 1.05 then 1.5 and was said not to settle), and where its answer closes by turns, one mesh a step coarser than the three so that the turns can be bounded
(`hole_study.turns_unbounded`, ADR-0030 amendment 18); if the answer has not settled either, it is not known from this mesh and the series is shown, never its last value
as the answer. Where the answer sits at a corner of the supports (`corner_nodes`: a plate corner held out of its plane, a held edge's end
at a free one, a held region's convex corner) and falls on every finer mesh, the model's stress there has no finite value: a simply
supported corner of a laminate that bends and twists together (D16 and D26 not zero) grows without limit in this plate theory, with the
edge's rotation held or free, and the second solver's shells show the same (ADR-0108 amendment 8). That answer is not known from this
model, the corner is named, and the deflection, which settles all the same, is kept. A ply that fails all the same is said to: its factor
fell at every finer mesh.
"""

from __future__ import annotations

import math
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from . import hole_study
from .abaqus_reader import read_deck
from .femodel import build_model
from .fields import answer_edges, failures_of, held_runs, held_region_corners
from .model import all_boundaries, resolve_nodes
from .recovery import deck_f12_star, element_ply_states, strength_ratios
from .spec import MOST_ELEMENTS, PLATE_KINDS, CouponSpec, mesh_counts, parse_spec, region_bounds
from .units import deck_units_of, from_si
from .write_abaqus import write_abaqus

RATIO = hole_study.RATIO  # each step of the series: the element size over this
FINEST_STEPS = 400  # how finely the finest size that fits is searched: the size as built over 1 + k / FINEST_STEPS
ANSWER = "plate answer"  # the answer over the plate: no formal order (`hole_study.FORMAL_ORDERS` does not name it), so its estimate always
# takes the rule's unsure factor of safety: it is the least over the plate's points, and where it lies can move as the mesh is refined
DEFLECTION = "plate deflection"  # the largest deflection, as the rule names it: the formal second order of the elements' displacement
WINDOW = 12  # how far from the count a size asks for the study looks for one that keeps every drawn region's sides on node lines
LINE_TOLERANCE = 1e-6  # a region's side within this share of an element of a node line is on it


class Peak(float):
    """The largest stress along the fibres (sigma_1, its magnitude) over the plate in the spec's units, at the element centroids and at
    the edge points the answer is read at: what a study settles where no criterion gives the run a factor, as the open-hole study
    settles the peak at its hole (`hole_study.Peak`) and the bending study the peak on its nose's line (`bend_study.Peak`)."""


def out_of_plane(spec: CouponSpec) -> bool:
    """Whether a plate is loaded only out of its plane, as `fields.loaded_in_plane` reads it from the deck: no force along x or y and no
    support that moves the plate a set amount along x or y. Read from the spec, so it is the same on every mesh."""
    for load in spec.loads:
        if load.pressure is None and load.dof in (1, 2) and load.total:
            return False
    return not any(s.value and set(s.dofs) & {1, 2} for s in spec.supports)


def applies(spec: CouponSpec) -> bool:
    """Whether the mesh is refined until the answer settles: a plate on the structured mesher with its columns and rows stated (`nx` and
    `ny`, as the form states them from an element size: no tabs, no hole, no mesh of the team's), loaded only out of its plane
    (`out_of_plane`)."""
    m = spec.mesh
    return (spec.kind in PLATE_KINDS and m.mesher == "structured" and m.nx is not None and m.ny is not None and m.y_seeds is None
            and spec.geometry.hole_diameter is None and not spec.geometry.tab_length and out_of_plane(spec))


def boxes(spec: CouponSpec) -> list[tuple[float, float, float, float]]:
    """The drawn regions' rectangles (x0, x1, y0, y1) in the spec's length unit."""
    return [region_bounds(spec, r.name) for r in spec.regions]


def on_line(value: float, length: float, count: int) -> bool:
    position = value / length * count
    return abs(position - round(position)) <= LINE_TOLERANCE * count


def nearest(length: float, size: float, keeps: Callable[[int], bool]) -> int:
    """The even count nearest length / size (at least 2) that `keeps` holds for, looking up to `WINDOW` either side, the larger of two as
    near; where none in the window does (a region a hair wide that holds a corner node alone), the nearest even count."""
    target = max(2, 2 * round(length / size / 2))
    for step in range(0, WINDOW + 1, 2):
        for count in (target + step, target - step):
            if count >= 2 and keeps(count):
                return count
    return target


def counts(spec: CouponSpec, size: float) -> tuple[int, int]:
    """The columns and rows at an element size: the width and the length over the size, each to the nearest even count that keeps every
    drawn region's sides on node lines where one near it does (`nearest`)."""
    g = spec.geometry
    nx = nearest(g.width, size, lambda n: all(on_line(x, g.width, n) for b in boxes(spec) for x in b[:2]))
    ny = nearest(g.length, size, lambda n: all(on_line(y, g.length, n) for b in boxes(spec) for y in b[2:]))
    return nx, ny


def size_of(spec: CouponSpec) -> float:
    """The element size a mesh is laid at: the square root of the plate's area over its elements, in the spec's length unit."""
    nx, ny = mesh_counts(spec)
    return math.sqrt(float(spec.geometry.width) * float(spec.geometry.length) / (nx * ny))


def mesh_at(spec: CouponSpec, size: float) -> CouponSpec:
    """The spec with its mesh laid at `size` (`counts`)."""
    nx, ny = counts(spec, size)
    return spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"nx": nx, "ny": ny})})


def elements(spec: CouponSpec) -> int:
    nx, ny = mesh_counts(spec)
    return int(nx) * int(ny)


def corner_nodes(deck, mesh) -> set[int]:
    """The nodes at a corner of the supports, where a plate's stress may have no finite value (ADR-0108 amendments 6 and 8): a corner of
    the plate held out of its plane (two supported edges meet there, or a supported edge ends there at a free one), an end of a held
    run along an edge (`fields.held_runs`), and a convex corner of a region held inside the plate (`fields.held_region_corners`)."""
    across = {mesh.node(key) for boundary in all_boundaries(deck) if boundary.dof_first <= 3 <= boundary.dof_last
              for key in resolve_nodes(deck, boundary.target, boundary.line)}
    low, high = mesh.xy.min(axis=0), mesh.xy.max(axis=0)
    span = float(np.max(high - low)) or 1.0
    at_corner = {i for i in across if all(min(abs(float(mesh.xy[i, k] - low[k])), abs(float(mesh.xy[i, k] - high[k]))) <= 1e-9 * span
                                          for k in (0, 1))}
    return at_corner | {node for node, _ in held_runs(deck, mesh)[1]} | held_region_corners(deck, mesh)


TIE = 1e-9  # two values this close, relative to the larger, are the same value: they differ by round-off alone


def _peak_of(points: list[tuple[float, int, Any]], nodes: Any) -> tuple[float, int, Any]:
    """The largest of (value, element, xy) and where it is named. A peak reached at several points to within round-off (`TIE`; a plate
    bent one way has two whole rows of equal centroids beside its middle line, and which is largest by the last digit differs from one
    machine to the next) is named at the one nearest the middle of the plate, then the lowest y, then the lowest x, so the same plate
    names the same place on every machine. The value is the largest found."""
    top = max(value for value, _, _ in points)
    middle = (np.min(nodes, axis=0) + np.max(nodes, axis=0)) / 2.0
    tied = [point for point in points if point[0] >= top * (1.0 - TIE)]
    _, e, xy = min(tied, key=lambda point: (round(float(np.hypot(*(np.asarray(point[2]) - middle))), 9), round(float(point[2][1]), 9),
                                            round(float(point[2][0]), 9)))
    return top, e, xy


def answer_and_deflection(spec: CouponSpec) -> dict[str, Any] | None:
    """The run's answer on this spec, as the run reads it (`fields.verdict_factor`: the factor at first-ply failure by the criterion that
    governs, over the whole plate, at its centroids and its edge points), or with no criterion the largest sigma_1 over the same points
    (`Peak`); where it is read, and whether that is at a corner of the supports (`corner_nodes`); and the largest deflection, the nodes'
    largest |w|, in the spec's length unit. None where there is no answer to read."""
    model = build_model(spec)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "plate-study.inp"
        path.write_text(write_abaqus(model), encoding="utf-8", newline="\n")
        deck = read_deck(path, deck_units_of(spec.units))
    from .kernel import solve_deck  # noqa: E402  (the kernel imports the readers; kept local as build_model.py keeps it)

    solution = solve_deck(deck)
    mesh = solution.mesh
    field = element_ply_states(solution)
    edges = answer_edges(deck, solution)
    available = []
    for criterion in spec.output.fpf_criteria:
        try:
            strength_ratios(solution, criterion, deck_f12_star(deck), field)
            available.append(criterion)
        except Exception:  # noqa: BLE001  a criterion the deck's strengths do not allow is left out, as build_model.py leaves it
            continue
    corners = corner_nodes(deck, mesh)
    if available:
        failures = failures_of(deck, solution, field, tuple(available), edges)
        found = min(failures.values(), key=lambda f: f.factor)  # a plate has no gauge section: the whole model's least, as the verdict reads it
        if not math.isfinite(found.factor):
            return None
        e = mesh.element_keys.index(found.element)
        xy = edges.xy[found.point] if found.point is not None else mesh.xy[mesh.connectivity[e, :4]].mean(axis=0)
        factor: float = float(found.factor)
    else:
        centroid = np.abs(np.asarray(field.stress_12)[..., 0]).reshape(len(field.stress_12), -1).max(axis=1)
        points = [(float(centroid[k]), k, mesh.xy[mesh.connectivity[k, :4]].mean(axis=0)) for k in range(len(centroid))]
        points += [(float(np.max(np.abs(np.asarray(edges.stress_12[p])[..., 0]))), int(edges.element[p]), edges.xy[p])
                   for p in range(edges.count)]
        peak, e, xy = _peak_of(points, mesh.xy)
        factor = Peak(float(from_si(peak, "stress", spec.units)))
    deflection = float(from_si(float(np.max(np.abs(solution.displacement[:, 2]))), "length", spec.units))
    return {"factor": factor, "deflection": deflection, "xy": [float(from_si(float(v), "length", spec.units)) for v in xy],
            "corner": bool(corners & set(mesh.connectivity[e, :4].tolist()))}


def estimates(series: list[dict[str, Any]]) -> dict[str, dict[str, Any] | None]:
    """The estimate of each quantity on the last three of a series (`hole_study.estimate`, the one rule), the sizes one over the square
    root of the elements. The deflection closes at the formal second order of the elements' displacement (`DEFLECTION`). The answer has
    none (`ANSWER`): it is the least over every point of the plate, and where it lies may move as the mesh is refined."""
    sizes = [1.0 / math.sqrt(e["elements"]) for e in series]
    return {"answer": hole_study.estimate([e["factor"] for e in series], sizes, quantity=ANSWER),
            "deflection": hole_study.estimate([e["deflection"] for e in series], sizes, quantity=DEFLECTION)}


def settled(found: dict[str, dict[str, Any] | None]) -> bool:
    """Both the answer and the deflection settled by the one rule (`hole_study.settled`)."""
    return hole_study.settled(found["answer"]) and hole_study.settled(found["deflection"])


def left(found: dict[str, dict[str, Any] | None]) -> float | None:
    """The larger estimated error left of the two, a fraction; None where either cannot be estimated."""
    values = [None if f is None else f.get("left") for f in found.values()]
    return None if any(v is None for v in values) else float(max(values))


def at_a_corner(series: list[dict[str, Any]]) -> bool:
    """Whether the answer grows at a corner of the supports: on the last three meshes of a series it is read beside such a corner
    (`corner_nodes`) and moves toward failure at every step (the factor, or the peak stress with no criterion, each step further than
    the last would leave it). The model's stress there has no finite value (ADR-0108 amendment 8)."""
    last = series[-3:]
    if len(last) < 3 or not all(e["corner"] for e in last):
        return False
    values = [e["factor"] for e in last]
    toward = (lambda a, b: b > a) if isinstance(values[0], Peak) else (lambda a, b: b < a)
    return all(toward(a, b) for a, b in zip(values, values[1:]))


def watch(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rule watched on a run, as on an open-hole run (`hole_study.watch`): for every four meshes in a row, each quantity's error left in
    the third as the first three estimated it, against the step the fourth made, as a fraction of the third."""
    found = []
    for k in range(3, len(series)):
        three, fourth = series[k - 3:k], series[k]
        made = estimates(three)
        for name, key in (("answer", "factor"), ("deflection", "deflection")):
            third, second = three[-1][key], three[-2][key]
            step = abs(fourth[key] - third) / (abs(third) or 1.0)
            estimate = None if made[name] is None else made[name]["left"]
            found.append({"quantity": name, "meshes": [e["elements"] for e in three], "next": fourth["elements"], "estimate": estimate,
                          "step": float(step), "one_way": bool((fourth[key] - third) * (third - second) > 0.0),
                          "covered": None if estimate is None else bool(estimate >= step)})
    return found


def finest_size(spec: CouponSpec, most: int) -> float | None:
    """The smallest element size, as built over 1 + k / `FINEST_STEPS`, whose mesh keeps within `most` elements; None where even the
    mesh as built does not."""
    built = size_of(spec)
    if elements(spec) > most:
        return None

    def fits(k: int) -> bool:
        return elements(mesh_at(spec, built / (1.0 + k / FINEST_STEPS))) <= most

    low, high = 0, FINEST_STEPS
    while fits(high):  # the counts grow with k, so the last k that fits is found by halving
        low, high = high, 2 * high
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if fits(middle) else (low, middle)
    return built / (1.0 + low / FINEST_STEPS)


def settle(spec: CouponSpec, solve: Callable[[CouponSpec], dict[str, Any] | None] = answer_and_deflection, most: int = MOST_ELEMENTS) -> dict[str, Any]:
    """The plate's answer and largest deflection as its element size is divided by `RATIO`, from the mesh as built, until both settle;
    where the next size would pass `most` elements first, the series of three that ends at the finest size that fits (four, one a step
    coarser, where its answer closes by turns: `hole_study.turns_unbounded`). Returns every solve
    in the order made (its size, columns, rows, elements, answer, deflection, where the answer is read, whether beside a corner of the
    supports, and seconds), what the answer is (`on`: "factor", or "peak" with no criterion), the series the estimates are made on, the
    estimates, whether both settled, whether the answer grows at a corner (`at_a_corner`), the larger error left, the rule watched, and the
    mesh the run uses: the last of the series. Sizes are in the spec's length unit as the spec states it (SI for a spec read by
    `load_spec`)."""
    solved: dict[tuple[int, int], dict[str, Any]] = {}
    order: list[dict[str, Any]] = []
    built = size_of(spec)

    def answer(level: CouponSpec, size: float) -> dict[str, Any] | None:
        key = (int(level.mesh.nx), int(level.mesh.ny))
        if key not in solved:
            began = time.perf_counter()
            found = solve(level)
            if found is None:
                return None
            solved[key] = {"size": float(size), "nx": key[0], "ny": key[1], "elements": key[0] * key[1], **found,
                           "seconds": round(time.perf_counter() - began, 2)}
            order.append(solved[key])
        return solved[key]

    def result(chosen: list[dict[str, Any]], finest: bool) -> dict[str, Any]:
        found = estimates(chosen)
        on = "peak" if isinstance(order[0]["factor"], Peak) else "factor"
        done = settled(found)
        return {"applies": True, "on": on, "solves": order, "series": chosen, "estimate": found, "settled": done,
                "corner": not done and at_a_corner(chosen), "where": chosen[-1]["xy"], "left": left(found), "mark": hole_study.SETTLED,
                "ratio": RATIO, "most": most, "at_the_limit": finest, "watch": watch(series),
                "mesh": {key: chosen[-1][key] for key in ("size", "nx", "ny", "elements")},
                "first": {key: order[0][key] for key in ("size", "nx", "ny", "elements")}}

    if not applies(spec):
        return {"applies": False, "why": "not a plate loaded out of its plane with its columns and rows stated, its regions on node lines",
                "solves": [], "series": []}
    if elements(spec) > most:
        return {"applies": False, "why": f"the mesh as built passes {most:,} elements", "solves": [], "series": []}
    series: list[dict[str, Any]] = []
    level, size = spec, built
    while True:
        entry = answer(level, size)
        if entry is None:
            return {"applies": False, "why": "no answer to settle", "solves": order, "series": series}
        if not series or entry is not series[-1]:
            series.append(entry)
        if settled(estimates(series)):
            return result(series, False)
        following = mesh_at(spec, size / RATIO)
        if elements(following) > most:
            break
        level, size = following, size / RATIO
    finest = finest_size(spec, most)
    last: list[dict[str, Any]] = []
    for step in (RATIO**2, RATIO, 1.0):  # in even steps, a size coarser than the mesh as built included (ADR-0030 amendment 20)
        at = finest * step
        level = mesh_at(spec, at)
        entry = answer(level, at)
        if entry is None:
            return {"applies": False, "why": "no answer to settle", "solves": order, "series": series}
        if not last or entry is not last[-1]:
            last.append(entry)
    if hole_study.turns_unbounded(estimates(last)["answer"], len(last)):
        coarser = last[0]["size"] * RATIO
        entry = answer(mesh_at(spec, coarser), coarser)
        if entry is not None and entry is not last[0]:
            last = [entry, *last]
    return result(last, True)


def with_mesh(text: str, chosen: dict[str, Any]) -> str:
    """A spec's TOML text with its [mesh] set to the study's columns and rows: `nx`, and the rows (`ny`, always even) stated as the page's
    model download states them (lib/model-shape.ts `withSettledPlateMesh`), seeded by segment in two halves either side of a partition
    at mid-length, each line saying so. The mesh is the same uniform one (the middle row is a node row of it anyway), and the run's files
    and the file the page downloads are then made by one path, to the last digit and the last set. Every other line as it was. Refused
    when the text has no [mesh] table with `nx` and `ny`, or the rows are odd."""
    lines = text.split("\n")
    try:
        start = lines.index("[mesh]")
    except ValueError:
        raise ValueError("the spec has no [mesh] table") from None
    nx, ny = int(chosen["nx"]), int(chosen["ny"])
    if ny % 2:
        raise ValueError(f"the study's rows are even; got {ny}")
    length = parse_spec(text).geometry.length  # in the text's own units, as its partitions are written
    note = "  # the mesh the answer settled on (ADR-0030 amendment 17)"
    values = {"nx": [f"nx = {nx!r}{note}"],
              "ny": [f"y_partitions = [{length / 2!r}]{note}: {ny} rows, in two halves either side of mid-length, as the page's download "
                     "states them", f"y_seeds = [{ny // 2}, {ny // 2}]"]}
    seen: dict[str, int] = {}
    for i in range(start + 1, len(lines)):
        line = lines[i].strip()
        if line.startswith("["):
            break
        key = line.split("=", 1)[0].strip()
        if key in values:
            seen[key] = i
    if set(seen) != set(values):
        raise ValueError(f"the spec's [mesh] table lacks {', '.join(sorted(set(values) - set(seen)))}")
    for key in sorted(seen, key=seen.get, reverse=True):  # from the bottom, so the earlier line's place holds
        lines[seen[key]:seen[key] + 1] = values[key]
    return "\n".join(lines)
