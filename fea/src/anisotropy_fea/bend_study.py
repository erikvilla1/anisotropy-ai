"""A bending coupon's mesh refined until its answer and its deflection settle (ADR-0030 amendment 16), the open-hole coupon's rule
(amendment 13, `hole_study`) on a strip on two supports.

A bending coupon's answer is read on its loading nose's line (ADR-0085 amendment 4) and its deflection at the nose's nodes, so neither
waits on an element's centroid to reach a line; but each still closes as the mesh is refined, the deflection at about second order and
the answer by as much as a percent on an angle-ply strip, so one mesh does not say how far either is from its limit. The coupon is
solved by our kernel alone with its rows as built, then with an element size `RATIO` times smaller, and so on, each mesh laid as the
form lays one from a size (`mesh_at`: as many columns and as many rows in each span between the support and nose lines as the size goes
into it, to the nearest whole, a half rounded up so a symmetric strip keeps a symmetric mesh). The run's files, and a model the page
downloads, state the columns and rows the study settled on, not a size. From the last three solves the error left in each of
two quantities is estimated by the open-hole coupon's own rule, one rule in one place (`hole_study.estimate`: Celik et al.'s grid
convergence index for uneven steps, with the order and factor of safety of `hole_study.order_and_safety`): the answer (the first-ply
failure factor the verdict reads, or with no criterion the largest sigma_1 on the nose's line, `Peak`) and how the strip bends (the
deflection under the nose, or under a nose moved by a set travel the force the noses carry, `bend_of`). The mesh has settled when both
estimates are under `hole_study.SETTLED` of their last value, each made on three that move one way, their steps shrinking as the mesh
does, or for the answer on the last three of four or more that close by turns (`hole_study.oscillating`). The run then uses the
last mesh.

Where the next size would pass the kernel's element limit before both settle, the study solves the series of three that ends at the
finest size that fits, and where its answer closes by turns, one mesh a step coarser than the three so that the turns can be bounded
(`hole_study.turns_unbounded`, amendment 18); if that has not settled either, the answer is not known from this mesh and the series is
shown, never its last value as the answer. A ply that fails all the same is said to: its factor fell at every finer mesh.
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
from .fields import flexure_readings, verdict_factor
from .recovery import deck_f12_star, element_ply_states, strength_ratios
from .spec import BENDING_KINDS, MOST_ELEMENTS, CouponSpec
from .units import deck_units_of, from_si
from .write_abaqus import write_abaqus

RATIO = hole_study.RATIO  # each step of the series: the element size over this
NOSES = ("Nose", "Nose-1", "Nose-2")  # the node sets a loading nose is (`femodel.FEModel.nose_sets`)
FINEST_STEPS = 400  # how finely the finest size that fits is searched: the size as built over 1 + k / FINEST_STEPS
ANSWER = "nose line"  # the answer read on the nose's line: no formal order (`hole_study.FORMAL_ORDERS` does not name it), so its estimate
# always takes the rule's unsure factor of safety (`estimates`)
BENDS = {"deflection": "nose deflection", "force": "nose force"}  # how the strip bends, as the rule names each quantity


class Peak(float):
    """The largest sigma_1 on the loading nose's line in the spec's units (`fields.nose_line_extremes`, its magnitude): what a study
    settles where no criterion gives the run a factor, as the open-hole study settles the peak at its hole (`hole_study.Peak`)."""


def applies(spec: CouponSpec) -> bool:
    """Whether the mesh is refined until the answer settles: a bending coupon on the structured mesher, seeded by segment between its
    support and nose lines, as every bending coupon the form states is (`intake.mesh_data`)."""
    m = spec.mesh
    return spec.kind in BENDING_KINDS and m.mesher == "structured" and m.y_seeds is not None and m.y_partitions is not None and m.nx is not None


def size_of(spec: CouponSpec) -> float:
    """The element size a seeded mesh is laid at: the coupon's length over its rows, the size the form stated to the rounding of each
    span's rows. In the spec's length unit as the spec states it."""
    return float(spec.geometry.length) / sum(spec.mesh.y_seeds)


HALF = 1e-6  # a span over the size within this of a half is a half: its rows round up, whichever side the arithmetic left it


def counts(spec: CouponSpec, size: float) -> tuple[int, list[int]]:
    """The columns and each span's rows at an element size, as the form lays them (`intake.mesh_data`: the width, and each span between the
    support and nose lines, over the size to the nearest whole, at least one), a half rounded up: the spans either side of the nose of a
    symmetric strip are equal, and the arithmetic in metres can leave one a hair under a half and the other a hair over."""
    g, m = spec.geometry, spec.mesh
    edges = [0.0, *m.y_partitions, float(g.length)]
    rows = lambda length: max(1, math.floor(length / size + 0.5 + HALF))  # noqa: E731
    return rows(float(g.width)), [rows(b - a) for a, b in zip(edges, edges[1:])]


def mesh_at(spec: CouponSpec, size: float) -> CouponSpec:
    """The spec with its mesh laid at `size` as the form lays one (`counts`), its partition lines kept."""
    nx, seeds = counts(spec, size)
    return spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"nx": nx, "y_seeds": seeds})})


def elements(spec: CouponSpec) -> int:
    return int(spec.mesh.nx) * sum(spec.mesh.y_seeds)


def bend_of(deck, solution, spec: CouponSpec, field) -> tuple[str, float] | None:
    """How the strip bends on this mesh, in the spec's units: under a force, the deflection under the nose (between the noses in four-point
    bending, `fields.flexure_readings`, the nodes' w carried to the point); under a nose moved by a set travel, which fixes that
    deflection, the force the noses carry (their reaction across the strip's plane). None where the deck has no nose."""
    if spec.loading.control == "displacement":
        keys = [key for name in NOSES if name in deck.nsets for key in deck.nsets[name]]
        if not keys:
            return None
        return "force", abs(float(from_si(float(solution.reaction_of(keys)[2]), "force", spec.units)))
    flexure = flexure_readings(deck, solution, np.stack(field.stress_12), np.asarray(field.angles_deg[0], dtype=float), spec.units)
    if flexure is None:
        return None
    return "deflection", abs(float(flexure["deflection"]))


def answer_and_bend(spec: CouponSpec) -> dict[str, Any] | None:
    """The run's answer on this spec, as the run reads it (`fields.verdict_factor`: the factor at first-ply failure by the criterion that
    governs, read on the nose's line where the moment peaks), or with no criterion the largest sigma_1 on that line (`Peak`), and how the
    strip bends (`bend_of`). None where there is neither an answer nor a bend to read."""
    model = build_model(spec)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "bend-study.inp"
        path.write_text(write_abaqus(model), encoding="utf-8", newline="\n")
        deck = read_deck(path, deck_units_of(spec.units))
    from .kernel import solve_deck  # noqa: E402  (the kernel imports the readers; kept local as build_model.py keeps it)

    solution = solve_deck(deck)
    field = element_ply_states(solution)
    available = []
    for criterion in spec.output.fpf_criteria:
        try:
            strength_ratios(solution, criterion, deck_f12_star(deck), field)
            available.append(criterion)
        except Exception:  # noqa: BLE001  a criterion the deck's strengths do not allow is left out, as build_model.py leaves it
            continue
    bend = bend_of(deck, solution, spec, field)
    if available:
        factor: float | None = verdict_factor(deck, solution, tuple(available))
    else:
        flexure = flexure_readings(deck, solution, np.stack(field.stress_12), np.asarray(field.angles_deg[0], dtype=float), spec.units)
        line = None if flexure is None else flexure.get("nose_line")
        factor = None if line is None else Peak(max(abs(line["S11"]["tension"]["value"]), abs(line["S11"]["compression"]["value"])))
    if factor is None or bend is None:
        return None
    return {"factor": factor, "bend": bend[0], "bend_value": bend[1]}


def estimates(series: list[dict[str, Any]]) -> dict[str, dict[str, Any] | None]:
    """The estimate of each quantity on the last three of a series (`hole_study.estimate`, the one rule), the sizes one over the square
    root of the elements, as a two-dimensional study measures a mesh by its cells. The bend closes at the formal second order of the
    elements' displacement. The answer has no formal order (`ANSWER`): it is the largest reading over the points on the nose's line,
    and it is largest where that line meets the strip's free side, inside the layer of about the laminate's thickness where the plate's
    edge bends it, so as the mesh is refined the point it is read at moves within that layer and the order three meshes show is chance;
    it may close by turns from either side, which the rule bounds by the range of the three (`hole_study.oscillating`)."""
    sizes = [1.0 / math.sqrt(e["elements"]) for e in series]
    bend = BENDS[series[0]["bend"]] if series else ""
    return {"answer": hole_study.estimate([e["factor"] for e in series], sizes, quantity=ANSWER),
            "bend": hole_study.estimate([e["bend_value"] for e in series], sizes, quantity=bend)}


def settled(found: dict[str, dict[str, Any] | None]) -> bool:
    """Both the answer and the bend settled by the one rule (`hole_study.settled`)."""
    return hole_study.settled(found["answer"]) and hole_study.settled(found["bend"])


def left(found: dict[str, dict[str, Any] | None]) -> float | None:
    """The larger estimated error left of the two, a fraction; None where either cannot be estimated."""
    values = [None if f is None else f.get("left") for f in found.values()]
    return None if any(v is None for v in values) else float(max(values))


def watch(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rule watched on a run, as on an open-hole run (`hole_study.watch`): for every four meshes in a row, each quantity's error left in
    the third as the first three estimated it, against the step the fourth made, as a fraction of the third. Where the fourth turns back
    past the limit the step is longer than the third's error, so an estimate under it there need not have been too small."""
    found = []
    for k in range(3, len(series)):
        three, fourth = series[k - 3:k], series[k]
        made = estimates(three)
        for name, key in (("answer", "factor"), ("bend", "bend_value")):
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
    k = 0
    while elements(mesh_at(spec, built / (1.0 + (k + 1) / FINEST_STEPS))) <= most:
        k += 1
    return built / (1.0 + k / FINEST_STEPS)


def settle(spec: CouponSpec, solve: Callable[[CouponSpec], dict[str, Any] | None] = answer_and_bend, most: int = MOST_ELEMENTS) -> dict[str, Any]:
    """The coupon's answer and bend as its element size is divided by `RATIO`, from the mesh as built, until both settle; where the next
    size would pass `most` elements first, the series of three that ends at the finest size that fits (four, one a step coarser, where
    its answer closes by turns: `hole_study.turns_unbounded`). Returns every solve in the order
    made (its size, columns, rows, elements, answer, bend and seconds), what the answer is (`on`: "factor", or "peak" with no criterion)
    and what the bend is (`bend`: "deflection", or "force" under a set travel), the series the estimates are made on, the estimates,
    whether both settled, the larger error left, the rule watched on the series refined from the mesh as built, the partition lines, and
    the mesh the run uses: the last of the series. Sizes and lines are in the spec's length unit as the spec states it (SI for a spec read
    by `load_spec`)."""
    solved: dict[tuple[int, tuple[int, ...]], dict[str, Any]] = {}
    order: list[dict[str, Any]] = []
    built = size_of(spec)

    def answer(level: CouponSpec, size: float) -> dict[str, Any] | None:
        key = (int(level.mesh.nx), tuple(int(n) for n in level.mesh.y_seeds))
        if key not in solved:
            began = time.perf_counter()
            found = solve(level)
            if found is None:
                return None
            solved[key] = {"size": float(size), "nx": key[0], "rows": sum(key[1]), "y_seeds": list(key[1]), "elements": elements(level), **found,
                           "seconds": round(time.perf_counter() - began, 2)}
            order.append(solved[key])
        return solved[key]

    def result(chosen: list[dict[str, Any]], finest: bool) -> dict[str, Any]:
        found = estimates(chosen)
        on = "peak" if isinstance(order[0]["factor"], Peak) else "factor"
        return {"applies": True, "on": on, "bend": order[0]["bend"], "solves": order, "series": chosen, "estimate": found,
                "settled": settled(found), "left": left(found), "mark": hole_study.SETTLED, "ratio": RATIO, "most": most, "at_the_limit": finest,
                "watch": watch(series), "partitions": [float(v) for v in spec.mesh.y_partitions],
                "mesh": {key: chosen[-1][key] for key in ("size", "nx", "y_seeds", "rows", "elements")},
                "first": {key: order[0][key] for key in ("size", "nx", "y_seeds", "rows", "elements")}}

    if not applies(spec):
        return {"applies": False, "why": "not a bending coupon seeded by segment", "solves": [], "series": []}
    if elements(spec) > most:
        return {"applies": False, "why": f"the mesh as built passes {most:,} elements", "solves": [], "series": []}
    series: list[dict[str, Any]] = []
    level, size = spec, built
    while True:
        entry = answer(level, size)
        if entry is None:
            return {"applies": False, "why": "no answer to settle: no criterion and no point on the nose's line, or no nose", "solves": order,
                    "series": series}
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
    """A spec's TOML text with its [mesh] columns and rows set to the study's (`nx` and `y_seeds`), each line saying so; every other line
    as it was. Refused when the text has no [mesh] table with those two keys."""
    lines = text.split("\n")
    try:
        start = lines.index("[mesh]")
    except ValueError:
        raise ValueError("the spec has no [mesh] table") from None
    values = {"nx": int(chosen["nx"]), "y_seeds": [int(n) for n in chosen["y_seeds"]]}
    seen = set()
    for i in range(start + 1, len(lines)):
        line = lines[i].strip()
        if line.startswith("["):
            break
        key = line.split("=", 1)[0].strip()
        if key in values:
            lines[i] = f"{key} = {values[key]!r}  # the mesh the answer settled on (ADR-0030 amendment 16)"
            seen.add(key)
    if seen != set(values):
        raise ValueError(f"the spec's [mesh] table lacks {', '.join(sorted(set(values) - seen))}")
    return "\n".join(lines)
