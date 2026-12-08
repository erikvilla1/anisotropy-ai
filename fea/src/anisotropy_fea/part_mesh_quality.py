"""How well a part's elements are shaped (ADR-0190): each quadrilateral's corner angles and the ratio of its longest side to its
shortest, against the limits an analyst's pre-processor flags a quadrilateral at, and which walls' lowest strength ratios lie beside
one that passes them.

An element far from a square reads its stresses less well: a corner near flat or near folded, or sides very unequal, stiffens or
softens it in one direction and spoils the stress recovered at its points. The solve's mesher already refuses a mesh with any corner
nearly flat (`part_solve.LEAST_QUALITY`), so a badly shaped element is rare; what the agent needs is the measure itself, and whether
one lies where the answer is read.

- `ASPECT_RATIO_MOST`, `CORNER_ANGLE_LEAST` and `CORNER_ANGLE_MOST` are the common pre-processor defaults for a quadrilateral
  (longest side over shortest above 10; a corner under 10 or over 160 degrees).
- The corners are an element's first four nodes (S8R order); the angles are measured in three dimensions between its sides, so a
  shell's element on a curved wall is measured as it lies.
- An element is beside a wall's lowest strength ratio when that point lies within `BESIDE_SIDES` of the element's longest sides from
  its centre: the element the point is read in or one touching it.
"""

from __future__ import annotations

from typing import Any

import numpy as np

ASPECT_RATIO_MOST = 10.0  # longest side over shortest past which a quadrilateral is flagged
CORNER_ANGLE_LEAST = 10.0  # degrees: a corner under it is flagged
CORNER_ANGLE_MOST = 160.0  # degrees: a corner over it is flagged
BESIDE_SIDES = 1.5  # a point this many of an element's longest sides from its centre is in it or in one touching it
FIGURES = 4


def _round(value: float) -> float:
    return float(f"{value:.{FIGURES}g}") + 0.0


def measures(nodes_mm: np.ndarray, elements: np.ndarray) -> dict[str, np.ndarray]:
    """Each element's corner angles' least and most in degrees, its longest side over its shortest, its longest side in mm and its
    centre: (ne,) arrays, and (ne, 3) for the centre."""
    corners = np.asarray(nodes_mm, dtype=float)[np.asarray(elements)[:, :4]]  # (ne, 4, 3)
    sides = np.roll(corners, -1, axis=1) - corners  # side k runs from corner k to corner k + 1
    lengths = np.linalg.norm(sides, axis=2)
    before = -np.roll(sides, 1, axis=1)  # from corner k back to corner k - 1
    cos = np.einsum("eki,eki->ek", sides, before) / np.maximum(lengths * np.roll(lengths, 1, axis=1), 1e-300)
    angles = np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))
    longest = lengths.max(axis=1)
    return {"least_angle": angles.min(axis=1), "most_angle": angles.max(axis=1),
            "aspect": longest / np.maximum(lengths.min(axis=1), 1e-300), "longest": longest, "centre": corners.mean(axis=1)}


def poor(m: dict[str, np.ndarray]) -> np.ndarray:
    """Which elements pass a limit."""
    return (m["aspect"] > ASPECT_RATIO_MOST) | (m["least_angle"] < CORNER_ANGLE_LEAST) | (m["most_angle"] > CORNER_ANGLE_MOST)


def mesh_quality(nodes_mm: np.ndarray, elements: np.ndarray, wall_of: np.ndarray, lowest_at_mm: dict[str, Any]) -> dict[str, Any]:
    """The mesh's quality for the part-result: the worst corner angles and side ratio and where, how many elements pass a limit and
    on which walls, and the walls whose lowest strength ratio (`lowest_at_mm`, wall to point in mm or None) lies beside one."""
    m = measures(nodes_mm, elements)
    walls = np.asarray(wall_of).astype(str)
    bad = poor(m)
    worst = int(np.argmax(m["aspect"]))
    sharp, flat = int(np.argmin(m["least_angle"])), int(np.argmax(m["most_angle"]))
    beside = []
    if bad.any():
        centres, reach = m["centre"][bad], BESIDE_SIDES * m["longest"][bad]
        for wall, at in lowest_at_mm.items():
            if at is not None and (np.linalg.norm(centres - np.asarray(at, dtype=float), axis=1) <= reach).any():
                beside.append(str(wall))
    on = {str(w): int(n) for w, n in zip(*np.unique(walls[bad], return_counts=True), strict=True)} if bad.any() else {}
    answer = {
        "elements": int(len(elements)),
        "corner_angle_degrees": {"least": _round(float(m["least_angle"][sharp])), "least_wall": str(walls[sharp]),
                                 "most": _round(float(m["most_angle"][flat])), "most_wall": str(walls[flat])},
        "aspect_ratio": {"most": _round(float(m["aspect"][worst])), "wall": str(walls[worst]),
                         "at_mm": [_round(float(v)) for v in m["centre"][worst]]},
        "limits": {"aspect_ratio_most": ASPECT_RATIO_MOST, "corner_angle_least_degrees": CORNER_ANGLE_LEAST,
                   "corner_angle_most_degrees": CORNER_ANGLE_MOST},
        "poor": int(bad.sum()), "poor_on": on, "beside_lowest": beside,
    }
    answer["says"] = says(answer)
    return answer


def says(q: dict[str, Any]) -> str:
    """The quality in one sentence."""
    angles, aspect = q["corner_angle_degrees"], q["aspect_ratio"]
    shape = (f"corners between {angles['least']:.3g} and {angles['most']:.3g} degrees, sides at most {aspect['most']:.3g} to 1")
    if not q["poor"]:
        return f"All {q['elements']:,} elements are well shaped: {shape}"
    count = f"{q['poor']:,} of the {q['elements']:,} elements {'is' if q['poor'] == 1 else 'are'} badly shaped"
    limits = (f"a corner under {CORNER_ANGLE_LEAST:g} or over {CORNER_ANGLE_MOST:g} degrees, or sides past {ASPECT_RATIO_MOST:g} to 1")
    where = ", ".join(f"{n} on {wall}" for wall, n in q["poor_on"].items())
    near = (f"; one lies beside the lowest strength ratio of {', '.join(q['beside_lowest'])}" if q["beside_lowest"]
            else "; none lies beside a wall's lowest strength ratio")
    return f"{count} ({limits}): {where}{near}; the worst have {shape}"
