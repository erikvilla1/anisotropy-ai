"""A part's shape judged before it is analysed (the CAD agent, ADR-0208 amendment 1): the rules of thumb a designer reads off a drawing
before anyone meshes it, said in the part's own sizes, with the situations they find, each the trigger of one of the CAD agent's skills
(`api/specialists/cad/skills/`, whose `on` names them).

Two inputs, one answer (`anisotropy.shape-standing.v1`): a part stated in sizes (`anisotropy.drawn-part.v1`, ADR-0206, before it is
drawn) by `drawn_standing`, and a part read from a STEP file (`anisotropy.part-map.v1`, ADR-0167) by `map_standing`. Four checks, each
`pass`, `warn` or `not run`:

- `edge distance`: each round hole's centre against the edges beside it, square to the edge. Under `EDGE_DIAMETERS` diameters the stress
  the hole raises meets the free edge's, and a fastener there has less edge distance than composite design guides ask (2 to 3
  diameters). A hole is beside an edge when its centre lies within the edge's length, along it.
- `hole spacing`: each pair of round holes in one wall, centre to centre, against `SPACING_DIAMETERS` times the larger diameter: closer,
  the stresses each raises meet.
- `hole width`: each round hole against the wall's narrower side: under `WIDTH_DIAMETERS` diameters the panel's width, not the hole
  alone, sets the stress beside it (open-hole coupons are cut about six diameters wide, ASTM D5766).
- `units`: a part stated in words whose longest side is under `SMALLEST_SIDE_MM` or over `LARGEST_SIDE_MM`, or a hole under
  `SMALLEST_HOLE_MM` across, reads as a size written in one unit and meant in another (inches for millimetres, metres for
  millimetres): asked, never changed. A part read from a file states its own unit; its sizes are judged the same way.

Sizes are in millimetres. Each check says what it found in plain words; nothing is computed that a solve computes (ADR-0001), no limit
is a strength, and nothing is changed: a warning is said, and the engineer decides. A wall that is not flat is not judged for edges or
width (its sides are not straight lines in one plane), and a hole that is not round is not judged.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

SCHEMA = "anisotropy.shape-standing.v1"
EDGE_DIAMETERS = 2.0
SPACING_DIAMETERS = 3.0
WIDTH_DIAMETERS = 4.0
SMALLEST_SIDE_MM = 10.0
LARGEST_SIDE_MM = 20_000.0
SMALLEST_HOLE_MM = 0.5
SNAP = math.cos(math.radians(10))  # an edge's inward direction within 10 degrees of the wall's own axes is taken as that axis
SITUATIONS = ("hole-near-edge", "holes-close", "hole-large-for-width", "size-looks-like-another-unit")
_SITUATION = {"edge distance": "hole-near-edge", "hole spacing": "holes-close", "hole width": "hole-large-for-width",
              "units": "size-looks-like-another-unit"}


def _num(value: float) -> str:
    return f"{value:.3g}" if abs(value) < 100 else f"{value:.0f}"


def _check(name: str, verdict: str, says: str, where: list[str] | None = None) -> dict[str, Any]:
    return {"name": name, "verdict": verdict, "says": says, "where": where or []}


def _answer(checks: list[dict[str, Any]]) -> dict[str, Any]:
    situations = list(dict.fromkeys(_SITUATION[c["name"]] for c in checks if c["verdict"] == "warn"))
    return {"schema": SCHEMA, "checks": checks, "situations": situations}


def _edge_checks(walls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The edge distance of each round hole of each flat wall, the nearest edge it lies beside."""
    found, judged = [], 0
    for wall in walls:
        holes = [h for h in wall["holes"] if h.get("diameter")]
        if not holes or not wall["flat"] or not wall["edges"]:
            continue
        for hole in holes:
            near = None
            for edge in wall["edges"]:
                inward = edge["inward"]
                offset = hole["centre"] - edge["centre"]
                if wall.get("normal") is not None:  # in the wall's plane: a solid's hole is read on one side, its edge at mid-thickness
                    offset = offset - float(offset @ wall["normal"]) * wall["normal"]
                across = float(offset @ inward)
                along = float(np.linalg.norm(offset - across * inward))
                if across > 0 and along <= edge["length"] / 2 + 1e-9 and (near is None or across < near[0]):
                    near = (across, edge["id"])
            if near is None:
                continue
            judged += 1
            ratio = near[0] / hole["diameter"]
            if ratio < EDGE_DIAMETERS:
                found.append(_check("edge distance", "warn",
                                    f"hole {hole['id']} on {wall['id']} ({_num(hole['diameter'])} mm across) has its centre {_num(near[0])} mm from edge "
                                    f"{near[1]}, {_num(ratio)} times its diameter; under {_num(EDGE_DIAMETERS)} times the stress the hole raises meets the edge's",
                                    [wall["id"], hole["id"], near[1]]))
    if found:
        return found
    if not judged:
        return [_check("edge distance", "not run", "no round hole lies beside a straight edge of a flat wall")]
    return [_check("edge distance", "pass", f"every round hole's centre is at least {_num(EDGE_DIAMETERS)} diameters from the edges beside it")]


def _spacing_checks(walls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found, pairs = [], 0
    for wall in walls:
        holes = [h for h in wall["holes"] if h.get("diameter")]
        for n, one in enumerate(holes):
            for other in holes[n + 1:]:
                pairs += 1
                gap = float(np.linalg.norm(one["centre"] - other["centre"]))
                larger = max(one["diameter"], other["diameter"])
                if gap < SPACING_DIAMETERS * larger:
                    found.append(_check("hole spacing", "warn",
                                        f"holes {one['id']} and {other['id']} on {wall['id']} are {_num(gap)} mm apart, centre to centre, "
                                        f"{_num(gap / larger)} times the larger diameter ({_num(larger)} mm); under {_num(SPACING_DIAMETERS)} the "
                                        "stresses each raises meet", [wall["id"], one["id"], other["id"]]))
    if found:
        return found
    if not pairs:
        return [_check("hole spacing", "not run", "no wall has two round holes")]
    return [_check("hole spacing", "pass", f"every two round holes of a wall are at least {_num(SPACING_DIAMETERS)} diameters apart")]


def _width_checks(walls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    found, judged = [], 0
    for wall in walls:
        if not wall["flat"] or wall.get("narrower") is None:
            continue
        for hole in (h for h in wall["holes"] if h.get("diameter")):
            judged += 1
            ratio = wall["narrower"] / hole["diameter"]
            if ratio < WIDTH_DIAMETERS:
                found.append(_check("hole width", "warn",
                                    f"{wall['id']} is {_num(wall['narrower'])} mm across its narrower side, {_num(ratio)} times hole {hole['id']} "
                                    f"({_num(hole['diameter'])} mm); under {_num(WIDTH_DIAMETERS)} the width, not the hole alone, sets the stress "
                                    "beside it", [wall["id"], hole["id"]]))
    if found:
        return found
    if not judged:
        return [_check("hole width", "not run", "no round hole in a flat wall")]
    return [_check("hole width", "pass", f"every flat wall is at least {_num(WIDTH_DIAMETERS)} times as wide as each of its round holes")]


def _unit_check(longest: float | None, smallest_hole: float | None, small: str, large: str) -> dict[str, Any]:
    """The part's size against the sizes parts have: `small` and `large` say what would look like this, a part too small or too large."""
    if longest is None:
        return _check("units", "not run", "no size of the part is known")
    if longest < SMALLEST_SIDE_MM:
        return _check("units", "warn", f"the part's longest side is {_num(longest)} mm, under {_num(SMALLEST_SIDE_MM)} mm: {small}")
    if longest > LARGEST_SIDE_MM:
        return _check("units", "warn", f"the part's longest side is {_num(longest)} mm, over {_num(LARGEST_SIDE_MM / 1000)} m: {large}")
    if smallest_hole is not None and smallest_hole < SMALLEST_HOLE_MM:
        return _check("units", "warn", f"the smallest hole is {_num(smallest_hole)} mm across, under {_num(SMALLEST_HOLE_MM)} mm: {small}")
    return _check("units", "pass", f"the part's longest side, {_num(longest)} mm, and its holes are sizes a part has")


def drawn_standing(description: dict[str, Any]) -> dict[str, Any]:
    """A part stated in sizes (`anisotropy.drawn-part.v1`) judged before it is drawn: one flat wall `W1`, its four edges (E1 along y = 0,
    E2 along x = width, E3 along y = length, E4 along x = 0, as the drawn panel's), its holes H1, H2, ... in order."""
    panel = description.get("panel") or {}
    length, width = float(panel.get("length_mm") or 0.0), float(panel.get("width_mm") or 0.0)
    edges = [{"id": "E1", "centre": np.array([width / 2, 0.0]), "inward": np.array([0.0, 1.0]), "length": width},
             {"id": "E2", "centre": np.array([width, length / 2]), "inward": np.array([-1.0, 0.0]), "length": length},
             {"id": "E3", "centre": np.array([width / 2, length]), "inward": np.array([0.0, -1.0]), "length": width},
             {"id": "E4", "centre": np.array([0.0, length / 2]), "inward": np.array([1.0, 0.0]), "length": length}]
    holes = [{"id": f"H{n}", "diameter": float(h["diameter_mm"]), "centre": np.array([float(v) for v in h["at_mm"]])}
             for n, h in enumerate(description.get("holes") or [], start=1)]
    walls = [{"id": "W1", "flat": True, "edges": edges, "holes": holes, "narrower": min(length, width)}]
    checks = [*_edge_checks(walls), *_spacing_checks(walls), *_width_checks(walls),
              _unit_check(max(length, width) or None, min((h["diameter"] for h in holes), default=None),
                          "sizes written in inches or metres and read as millimetres would look like this",
                          "sizes written in millimetres and read as inches or metres would look like this")]
    return _answer(checks)


def _unit(vector: Any) -> np.ndarray | None:
    found = np.asarray(vector, dtype=float)
    size = float(np.linalg.norm(found))
    return None if not math.isfinite(size) or size == 0 else found / size


def map_standing(part_map: dict[str, Any]) -> dict[str, Any]:
    """A part read from a STEP file judged by its map: each flat wall's round holes against its edges, each other and its narrower side,
    and the part's size against the unit its file states. An edge's inward direction is its face's facing turned in, where the map
    gives one, or else from the edge's middle to the wall's, in the wall's plane; within 10 degrees of the wall's own axes (its `along`
    and the direction across it) it is taken as that axis, as a rectangle's sides run (the wall's middle is its area's, which its holes
    move off the rectangle's)."""
    walls = []
    for wall in part_map.get("walls") or []:
        flat = (wall.get("shape") or {}).get("is") == "flat"
        normal = _unit(wall.get("normal")) if wall.get("normal") else None
        centre = np.asarray(wall.get("centre_mm") or [0, 0, 0], dtype=float)
        along = _unit(wall.get("along")) if wall.get("along") else None
        edges = []
        for edge in wall.get("edges") or []:
            middle = np.asarray(edge.get("centre_mm") or [0, 0, 0], dtype=float)
            inward = -np.asarray(edge["facing"], dtype=float) if edge.get("facing") else centre - middle
            if normal is not None:
                inward = inward - float(inward @ normal) * normal
            inward = _unit(inward)
            if inward is not None and along is not None and normal is not None:  # a side of a wall cut to a rectangle runs along it or across it
                nearest = max((d for a in (along, np.cross(normal, along)) for d in (a, -a)), key=lambda d: float(d @ inward))
                if float(nearest @ inward) >= SNAP:
                    inward = nearest
            if inward is not None and edge.get("length_mm"):
                edges.append({"id": edge["id"], "centre": middle, "inward": inward, "length": float(edge["length_mm"])})
        holes = [{"id": h["id"], "diameter": float(h["diameter_mm"]), "centre": np.asarray(h["centre_mm"], dtype=float)}
                 for h in wall.get("holes") or [] if h.get("is") == "round" and h.get("diameter_mm")]
        sizes = wall.get("size_mm") or []
        walls.append({"id": wall["id"], "flat": flat, "normal": normal, "edges": edges, "holes": holes, "narrower": min(sizes) if len(sizes) == 2 else None})
    boxes = [b.get("box_mm") for b in part_map.get("bodies") or [] if b.get("box_mm")]
    longest = max((max(abs(hi - lo) for lo, hi in zip(*box)) for box in boxes), default=None)
    if longest is None:
        longest = max((max(w.get("size_mm") or [0]) for w in part_map.get("walls") or []), default=None) or None
    holes = [h["diameter"] for w in walls for h in w["holes"]]
    unit = part_map.get("file_unit")
    checks = [*_edge_checks(walls), *_spacing_checks(walls), *_width_checks(walls),
              _unit_check(longest, min(holes, default=None),
                          f"a file drawn in inches or metres that states {unit or 'another unit'} would look like this",
                          f"a file drawn in millimetres that states {unit or 'another unit'} would look like this")]
    return _answer(checks)
