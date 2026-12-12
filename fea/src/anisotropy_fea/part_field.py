"""A part's result field (ADR-0223): what a part's solve computed at each element and node, written beside its part-result so the page
can colour the part element by element, not one colour per wall.

The part-result answers each wall's lowest strength ratio, the largest displacement and, for a buckling solve, the lowest factor
(`part_solve`, `part_shell`, `part_modes`). The field holds the values those come from, on the mesh the answer came from:

- `mesh`: the corner nodes (mm, the part's own axes, as the answer's points), each element's four corners in the order the solve lists
  them, so element k here is element k + 1 of the model's Abaqus and Ansys files (`part_files`), and each element's wall.
- `strength_used`: for each element, 100 over the lowest strength ratio of its plies' faces, read where the answer reads them: at the
  four Gauss points and, on our shell, at the free, held and hole edges (`Solved.edges`, ADR-0182 amendments 3, 8 and 14); with the
  ply (counted from side A, from 1), its angle and the side of the ply the face lies on. An element whose plies have no strength ratio
  (a core layer, a material with no strengths) holds NaN. Its largest is 100 over the answer's own lowest ratio.
- `displacement`: each corner node's displacement (mm), and the answer's largest with its node.
- `mode`: mode 1's shape at the corner nodes, its largest translation 1: a buckling solve's with its factor, or a natural mode's with
  its frequency.
- `shows`: which of several solves the field is: the governing load case, or the first value of a sweep, as the answer is; for a
  study of a size, the sample's size and value (`{"swept": "size", "size", "value", "unit"}`, ADR-0224), as the study writes it.

Each quantity is left out, with the reason in `left_out`, where the answer has none, or where the field's own largest is not the
answer's: the page labels every view with the answer's number, so a field that disagrees with it is not drawn (lesson 9 of the
benchmarks: everything that prints an answer reads it the same way). Nothing here computes a result: it gathers what the solve kept.

The arrays are little-endian, base64 in the JSON as {"dtype", "shape", "base64"}: a part at the job's element ceiling is about 2.5 MB,
where the same numbers as JSON text are about three times that.
"""

from __future__ import annotations

import base64
import json
import math
from pathlib import Path

import numpy as np

from .part_solve import MM, Points, Solved, _toward

SCHEMA = "anisotropy.part-field.v1"
FILE = "part-field.json"
OUTPUT_KEY = "result_field"  # the key the job lists the field under among its outputs (`part_job`)
AGREES = 1e-5  # the field's largest and the answer's agree within this share: the answer prints six significant figures (`part_solve._round`)
DTYPES = {"float32": "<f4", "uint32": "<u4", "uint16": "<u2", "uint8": "u1"}


def array(values, dtype: str) -> dict:
    """An array as the field holds it: its type, its shape and its bytes, little-endian, in base64."""
    a = np.ascontiguousarray(np.asarray(values).astype(DTYPES[dtype]))
    return {"dtype": dtype, "shape": list(a.shape), "base64": base64.b64encode(a.tobytes()).decode("ascii")}


def read_array(entry: dict) -> np.ndarray:
    """An array of the field back, as `array` wrote it."""
    return np.frombuffer(base64.b64decode(entry["base64"]), dtype=DTYPES[entry["dtype"]]).reshape(entry["shape"])


def _agrees(mine: float, answered: float) -> bool:
    return abs(mine - answered) <= AGREES * max(abs(answered), 1e-300)


def _faces(solved: Solved) -> tuple[Points, np.ndarray]:
    """Every ply face the answer's lowest ratios are read from, and each face's side within its ply (True toward side A): the Gauss
    points' and, where the solve kept them, the edges' (`Solved.edges`)."""
    sets = [solved.points] + ([solved.edges] if solved.edges is not None and solved.edges.element.size else [])
    toward = np.concatenate([_toward(points) for points in sets])
    joined = Points(*(np.concatenate([np.asarray(getattr(points, name)) for points in sets]) for name in Points.__dataclass_fields__))
    return joined, toward


def strength_used(solved: Solved, walls: list[str]) -> tuple[dict | None, str | None]:
    """Each element's strength used (see the module), or None and why it is left out."""
    rated = [wall for wall in solved.answer.get("walls") or [] if wall.get("lowest_strength_ratio") is not None]
    if not rated:
        return None, "no ply has a strength ratio in this answer"
    lowest_wall = min(rated, key=lambda wall: wall["lowest_strength_ratio"])
    answered = float(lowest_wall["lowest_strength_ratio"])
    faces, toward = _faces(solved)
    count = int(solved.model.mesh.elements.shape[0])
    ratio = np.asarray(faces.ratio, dtype=float)
    keep = ~np.isnan(ratio)  # an infinite ratio is a face with no stress: its element uses none of its strength
    element, ratio, ply, toward = faces.element[keep].astype(np.int64), ratio[keep], faces.ply[keep].astype(np.int64), toward[keep]
    order = np.lexsort((ratio, element))  # by element, its lowest first
    element, ratio, ply, toward = element[order], ratio[order], ply[order], toward[order]
    first = np.r_[True, element[1:] != element[:-1]]
    lowest = np.full(count, np.nan)
    lowest[element[first]] = ratio[first]
    finite = np.isfinite(lowest)
    if not finite.any() or not _agrees(float(lowest[finite].min()), answered):
        print(f"result field: the elements' lowest ratio {float(lowest[finite].min()) if finite.any() else None} is not the answer's "
              f"{answered}", flush=True)
        return None, "the elements' strength ratios do not give the answer's lowest, so they are not drawn"
    percent = np.full(count, np.nan)
    percent[~np.isnan(lowest)] = 100.0 / lowest[~np.isnan(lowest)]  # an infinite ratio is 0 % used
    plies = np.zeros(count, dtype=np.int64)
    plies[element[first]] = ply[first] + 1
    side_a = np.zeros(count, dtype=np.int64)
    side_a[element[first]] = toward[first]
    regions = solved.setup.regions
    angle = np.full(count, np.nan)
    for e in np.flatnonzero(plies):
        stack = regions[int(solved.model.region_of[e])].plies
        angle[e] = stack[plies[e] - 1].angle_deg if not stack[plies[e] - 1].core else np.nan
    at = int(np.nanargmin(lowest))
    return {"percent": array(percent, "float32"), "ply": array(plies, "uint16"), "toward_side_a": array(side_a, "uint8"),
            "angle_degrees": array(angle, "float32"), "criterion": lowest_wall.get("criterion"), "lowest_ratio": answered,
            "largest_percent": 100.0 / answered, "element": at, "wall": walls[_wall_index(solved, walls)[at]]}, None


def _wall_index(solved: Solved, walls: list[str]) -> np.ndarray:
    index = {wall: k for k, wall in enumerate(walls)}
    return np.array([index[str(wall)] for wall in solved.model.wall_of], dtype=np.int64)


def displacement(solved: Solved, corners: int) -> tuple[dict | None, str | None]:
    """Each corner node's displacement (mm) and the answer's largest, or None and why it is left out."""
    answered = (solved.answer.get("displacement") or {}).get("largest_mm")
    if solved.answer.get("analysis") == "frequencies" or answered is None:
        return None, "this answer has no displacement under loads"
    moved = np.asarray(solved.displacements[:corners, :3], dtype=float) / MM
    size = np.linalg.norm(moved, axis=1)
    node = int(np.argmax(size))
    if not _agrees(float(size[node]), float(answered)):  # the answer's largest lies at a middle node CalculiX solved for itself
        print(f"result field: the corner nodes' largest displacement {float(size[node])} mm is not the answer's {answered} mm", flush=True)
        return None, "the corner nodes' displacements do not give the answer's largest, so they are not drawn"
    return {"mm": array(moved, "float32"), "largest_mm": float(answered), "node": node}, None


def mode(solved: Solved) -> tuple[dict | None, str | None]:
    """Mode 1's shape, its largest translation 1, with its factor or frequency; or None and why it is left out."""
    analysis = solved.answer.get("analysis")
    if analysis not in ("buckling", "frequencies"):
        return None, None
    if solved.mode_shape is None:
        return None, ("the loads as stated buckle the part at none of the factors found" if analysis == "buckling"
                      else "no natural mode was found")
    shape = np.asarray(solved.mode_shape, dtype=float)
    size = np.linalg.norm(shape, axis=1)
    node = int(np.argmax(size))
    shape = shape / size[node]
    if analysis == "buckling":
        return {"kind": "buckling", "number": 1, "factor": solved.answer["buckling"]["lowest_factor"], "hz": None,
                "shape": array(shape, "float32"), "node": node}, None
    return {"kind": "natural", "number": 1, "factor": None, "hz": solved.answer["modes"][0]["hz"], "shape": array(shape, "float32"),
            "node": node}, None


def shows(answer: dict) -> dict | None:
    """Which of several solves the field is, as the answer is: the governing load case, or a sweep's first value."""
    if answer.get("governing_case") is not None:
        return {"load_case": answer["governing_case"]}
    cases = answer.get("cases")
    if isinstance(cases, dict) and cases.get("values"):
        return {"swept": cases.get("what"), "value": cases["values"][0], "unit": cases.get("unit")}
    return None


def result_field(solved: Solved, shown: dict | None = None) -> dict:
    """The field of a solve kept whole (see the module); `shown` says which of several solves it is where the answer cannot (a sample
    of a study of a size, ADR-0224)."""
    mesh = solved.model.mesh
    corners = int(mesh.elements[:, :4].max()) + 1
    walls = [str(wall["id"]) for wall in solved.answer.get("walls") or []]
    walls += sorted({str(wall) for wall in solved.model.wall_of} - set(walls))
    left_out = []
    used, why_used = strength_used(solved, walls)
    moved, why_moved = displacement(solved, corners)
    first, why_mode = mode(solved)
    for why in (why_used, why_moved, why_mode):
        if why:
            left_out.append(why)
    return {
        "schema": SCHEMA,
        "analysis": solved.answer.get("analysis", "static"),
        "shows": shown if shown is not None else shows(solved.answer),
        "mesh": {"nodes_mm": array(mesh.nodes[:corners] / MM, "float32"), "elements": array(mesh.elements[:, :4], "uint32"),
                 "wall_of": array(_wall_index(solved, walls), "uint16"), "walls": walls, "element": solved.answer["mesh"]["element"],
                 "element_size_mm": solved.answer["mesh"]["element_size_mm"]},
        "strength_used": used,
        "displacement": moved,
        "mode": first,
        "left_out": left_out,
    }


def write_field(solved: Solved, folder: Path, name: str = FILE, shows: dict | None = None) -> Path:
    """The field into `folder` as `name` (`FILE` unless said), written whole: to a neighbour first, then moved into place."""
    field = result_field(solved, shows)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    draft = path.with_name(path.name + ".draft")
    draft.write_text(json.dumps(field, separators=(",", ":"), allow_nan=False, default=_plain), encoding="utf-8")
    draft.replace(path)
    return path


def _plain(value):
    """numpy's scalars as JSON's numbers; a number that is not finite has no place in the file."""
    if isinstance(value, np.generic):
        value = value.item()
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("a number of the field is not finite")
        return value
    raise TypeError(f"{type(value).__name__} is not JSON")
