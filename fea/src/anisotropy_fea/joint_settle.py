"""A solid stepped-lap joint solved on finer and finer meshes until what is read from it settles (ADR-0231 amendment 2), by
the one rule that settles every other answer (`hole_study.estimate`, ADR-0030).

One mesh proves nothing about itself. The joint (`joint_solid`) is solved on a series of meshes, each with every size the
answer depends on `RATIO` times smaller than the one before: the bricks' length at a step's ends, the longest brick, and with
them the bricks through the adhesive and across the width, to whole numbers. The series starts two steps coarser than the
mesh asked for, since the rule needs three meshes and the coarse ones cost little, and goes one step finer when the three do
not settle, up to `MOST_MESHES` or the model's ceiling of bricks.

What is judged, each on the series' last three meshes:

- inside every step, the bond's shear (mean through the bondline and across the width) at its quarter points and middle;
- near each end of every step, the largest of that mean shear in that half of the step. The mean shear falls to nothing at
  the bond's very end and peaks just inside it, so this is a value of the joint with a place, not a value at a corner;
- the largest shear and the largest peel at any one integration point of the adhesive. These sit at a square corner, where
  the elastic stress has no finite value: they rise with every refinement and are expected not to settle.

Each is estimated as a share of the largest mean shear judged, so a place that carries little is judged against what the bond
carries, not against itself. None of these quantities has a formal order of convergence shown for it, so none is named in
`hole_study.FORMAL_ORDERS` and each takes the rule's cautious branch. A value has settled when the error the rule estimates
is under `hole_study.SETTLED`. The answer is the finest mesh's; a value that has not settled is said to be not known from
this model, with its place and how it moved, and is never left out.
"""

from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path

from . import hole_study
from .joint_solid import SolidJoint, SolidJointError, SolidJointResult, shear_at, solve_joint
from .part_settle import share_estimate

RATIO = hole_study.RATIO
COARSER = 2  # the series starts this many steps coarser than the mesh asked for
MOST_MESHES = 4  # the most meshes solved: a cost limit, which can only end in "not settled"
MEAN_SHEAR = "joint bond mean shear"  # not in `hole_study.FORMAL_ORDERS`: no order shown, so the cautious branch
POINT_VALUE = "joint adhesive value at a point"  # likewise; at a square corner it has no finite value
INSIDE = (0.25, 0.5, 0.75)
TOO_MANY = "more than the"  # `joint_solid.build_mesh`'s words for a mesh past the ceiling of bricks


def at_step(joint: SolidJoint, steps_coarser: int) -> SolidJoint:
    """The joint's mesh `steps_coarser` steps of `RATIO` coarser (finer when negative): the lengths times the factor, the whole
    numbers of bricks divided by it and rounded, never fewer than one through the adhesive or two across the width."""
    factor = RATIO ** steps_coarser
    return replace(joint, end_size_m=joint.end_size * factor, largest_m=joint.largest * factor,
                   layers=max(1, min(8, round(joint.layers / factor))), across=max(2, min(20, round(joint.across / factor))))


def read(joint: SolidJoint, result: SolidJointResult) -> dict[str, tuple[float, float]]:
    """What is judged on one mesh, each a value and its x: `inside k f` the mean shear at fraction f of step k, `start k` and
    `end k` the largest mean shear in that half of step k, `point shear` and `point peel` the adhesive's extremes at a point."""
    found: dict[str, tuple[float, float]] = {}
    start = 0.0
    for k, step in enumerate(joint.steps, 1):
        length = step[0]
        for fraction in INSIDE:
            x = start + length * fraction
            found[f"inside {k} {fraction:g}"] = (shear_at(result, x), x)
        own = [column for column in result.along if column.step == k]
        for name, half in (("start", [c for c in own if c.x_m <= start + length / 2]), ("end", [c for c in own if c.x_m > start + length / 2])):
            peak = max(half, key=lambda column: abs(column.shear))
            found[f"{name} {k}"] = (peak.shear, peak.x_m)
        start += length
    found["point shear"] = result.largest_shear
    found["point peel"] = result.largest_peel
    return found


def judged(series: list[dict]) -> dict:
    """The rule on the series' last three meshes: every value's estimate as a share of the largest mean shear on the finest."""
    three = series[-3:]
    sizes = [mesh["end_size"] for mesh in three]
    names = list(three[-1]["read"])
    scale = max(abs(three[-1]["read"][name][0]) for name in names if not name.startswith("point")) or 1.0
    values = {}
    for name in names:
        quantity = POINT_VALUE if name.startswith("point") else MEAN_SHEAR
        found = share_estimate([mesh["read"][name][0] for mesh in three], sizes, scale, quantity=quantity)
        value, x = three[-1]["read"][name]
        values[name] = {"value": value, "x": x, "on_each_mesh": [mesh["read"][name][0] for mesh in series], "left": found.get("left"),
                        "settled": bool(found["settled"]), "last_step": abs(three[-1]["read"][name][0] - three[-2]["read"][name][0]) / scale}
    done = lambda key: all(entry["settled"] for name, entry in values.items() if group(name) == key)  # noqa: E731
    return {"scale": scale, "values": values, "inside_settled": done("inside"), "near_ends_settled": done("near"),
            "settled": done("inside") and done("near"), "points_settled": done("point")}


GROUPS = (("inside", "inside the steps"), ("near", "near the steps' ends"))


def group(name: str) -> str:
    return "point" if name.startswith("point") else "inside" if name.startswith("inside") else "near"


def words(check: dict) -> list[str]:
    """What the study found, in sentences an engineer reads: for the bond's mean shear inside the steps and near their ends,
    whether it settled, the error left where the rule estimates one and the most it moved on the last refinement; and for a
    value at a point that did not settle, that it is not known from this model and why."""
    said = []
    count = len(check["meshes"])
    for key, label in GROUPS:
        entries = [entry for name, entry in check["values"].items() if group(name) == key]
        moved = max(entry["last_step"] for entry in entries)
        if all(entry["settled"] for entry in entries):
            left = max(entry["left"] for entry in entries)
            said.append(f"The bond's shear {label} has settled on {count} meshes: the error left is estimated at {100 * left:.2g} % of the bond's largest shear "
                        f"or less at each of {len(entries)} places.")
        else:
            open_ = sum(not entry["settled"] for entry in entries)
            said.append(f"The bond's shear {label} has not settled at {open_} of {len(entries)} places on {count} meshes; on the last refinement it moved "
                        f"{100 * moved:.2g} % of the bond's largest shear at most.")
    for name, label in (("point shear", "shear"), ("point peel", "peel")):
        entry = check["values"][name]
        if not entry["settled"]:
            said.append(f"The largest {label} at a single point of the adhesive is not known from this model: it sits at a square corner, where the stress has "
                        f"no finite value, and moved {100 * entry['last_step']:.2g} % of the bond's largest shear on the last refinement.")
    if check.get("capped"):
        said.append("A finer mesh would pass the most bricks this model solves, so the study ended there.")
    return said


def settle(joint: SolidJoint, workdir: Path | str, ccx: str | Path | None = None, most: int = MOST_MESHES, timeout_s: float = 1800.0) -> dict:
    """Solve the joint on the series of meshes and judge it. The check: `meshes` (bricks, sizes, seconds), `values` (each judged
    value with its place, its value on every mesh, the error left as a share of `scale`, its last step and whether it settled),
    `inside_settled` and `near_ends_settled` for the bond's mean shear and `settled` for both, `points_settled` for the values at
    a point, `capped` where a finer mesh would pass the ceiling of
    bricks, and `words`. `answer` is the finest mesh's result."""
    if isinstance(most, bool) or not isinstance(most, int) or not 3 <= most <= 6:
        raise SolidJointError(f"The study solves from 3 to 6 meshes, got {most!r}")
    workdir = Path(workdir)
    series: list[dict] = []
    answer: SolidJointResult | None = None
    capped = False
    check: dict = {}
    for number in range(most):
        mesh = at_step(joint, COARSER - number)
        began = time.monotonic()
        try:
            result = solve_joint(mesh, workdir / f"mesh-{number + 1}", ccx=ccx, timeout_s=timeout_s, job=f"joint-solid-{number + 1}")
        except SolidJointError as error:
            if TOO_MANY in str(error) and len(series) >= 3:
                capped = True
                break
            raise
        answer = result
        series.append({"elements": sum(result.elements.values()), "nodes": result.nodes, "end_size": mesh.end_size, "largest": mesh.largest, "layers": mesh.layers,
                       "across": mesh.across, "seconds": time.monotonic() - began, "read": read(mesh, result)})
        if len(series) >= 3:
            check = judged(series)
            if check["settled"]:
                break
    check["meshes"] = [{key: value for key, value in mesh.items() if key != "read"} for mesh in series]
    check["capped"] = capped
    check["words"] = words(check)
    check["answer"] = answer
    return check
