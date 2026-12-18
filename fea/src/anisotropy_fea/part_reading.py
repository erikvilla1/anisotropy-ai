"""The whole model of a part read at once, as an analyst's first look at the screen (ADR-0186, slice S1 of the FEA agent: its sight).

The FEA agent sees a part through its map (`part_map`, ADR-0167) and its setup (`anisotropy.part-setup.v1`, ADR-0168). Each answers a
part of the question "what is this model?": the map the shape, the setup's check (`part_setup.check_part_setup`) the problems and the
engine's numbers of each layup. This reads them together into one answer, `anisotropy.part-reading.v1`, in six parts:

- `shape`: what the part is and how large, each wall's role, shape, thickness, size and how wide it is against its thickness, its holes,
  how walls join, where the thickness changes, and what the map could not read;
- `regions`: each layup, the walls it is on, its plies from side A, its thickness, whether it is symmetric and balanced, its 0 degree
  direction; the walls with no layup yet;
- `supports_and_loads`: each support and load with where it acts; the total applied force and its moment about the middle of the part's
  box; whether the supports leave the part free to move as a rigid body (`rigid_body`), and if they do, whether the loads push it that
  way; the walls nothing holds or loads;
- `mesh`: the element size the solve will take (the request's, or the solve's own rule, `part_solve.default_element_size`), the rings
  of elements the solve lays round each hole of a surface (`part_solve.ring_edge`, ADR-0169 amendment 6), about how many elements, the
  shell that will answer, and the features the mesh will be too coarse beside: a hole with fewer
  elements round it than reading the stress beside it takes, a curve turned in too few, a wall too narrow, by the solve's own rules
  (`part_solve.small_features`), read here before the solve;
- `missing`: what stops the solve (the check's problems, and a part free to move as a rigid body) and what does not stop it but should be
  said (the check's notes, a wall thick for a shell);
- `says`: the whole reading in a few plain sentences.

Nothing is computed that the engine computes (ADR-0001): the layups' numbers are the check's, read from it. What is worked here is
geometry: the sums of forces and moments, and the rigid body motions the supports leave free.

The rigid body check (`rigid_motions`). A rigid motion moves every point p by t + w x p (a translation t, a turn w). A pinned point
stops it where t + w x p = 0; a clamped point also where w = 0; a point held in chosen freedoms (ADR-0193) stops only those rows. Each held edge is a straight piece from its middle along its direction,
held at its two ends and its middle; the motions left are the null space of those equations, by a singular value decomposition, and are
said as a translation along a direction or a turn about an axis through a point. The map keeps an edge's middle and length, not its ends:
an edge's direction is found from its wall (a flat wall: across its normal from the side's facing, or from the wall's middle to the
edge's; a curved wall: its length's direction, for an edge as long as the wall), and an edge whose direction cannot be found is held at
its middle only. A held curved edge is read as its chord, which holds less than the edge does, so where an edge's direction was found
from the wall's middle or not at all the answer says the motion "may" be free (`certain` false): the solve settles it.

Pieces (ADR-0187). A support or an edge force may act on a named piece of an edge or a hole, the part of it inside a box
(`supports_and_loads.pieces`). A straight edge's piece is its held line clipped to the box: its ends, middle and length are exact. A
round hole's piece is the points of its circle (`HOLE_POINTS` round it, in its wall's plane) that lie in the box, its length the
circle's arcs between them whose middles lie in the box; a piece of a curved edge is the edge's points that lie in the box, its length not known, and a hole that
is not round gives no points, so what holds it "may" leave the part free.

The loads' sums. An edge force acts at the middle of its edges (each edge's middle weighted by its length, as the solve spreads it); a
point force at its point; a pressure on a flat wall is the pressure times the wall's area in the map, at the wall's middle, along its
normal, pushing from the side named toward the other. A pressure on a curved wall is not summed here (the map gives no normal to
integrate) and the answer says so. An acceleration is each wall's mass per area (its region's, from the setup's check) times its area
times the acceleration, at the wall's middle; a wall whose plies' densities are not all known is not summed. An edge moment is a couple:
no force, and the same moment about any point.

Names. The map keeps the names the file gives its parts; nothing here says one (R-11): a wall is its id, and the part's own words
(`kind.says`) are left out when a name found its way into them, as the planner leaves them out.

Sizes are in millimetres, forces in newtons, moments in newton millimetres, pressures in kilopascals and angles in degrees, as the map and
the setup state them. A request that is not a map and a setup is refused by the check's own sentence (`part_setup.PartSetupRefused`).
"""

from __future__ import annotations

import copy
import math
import re
import unicodedata
from typing import Any

import numpy as np

from .part_setup import FREEDOMS, SIMPLY_FREE, PartSetupRefused, _object, _read_json, check_part_setup, held_freedoms
from .part_solve import (
    FEWEST_ACROSS,
    ROUND_A_HOLE,
    TURN_A_CURVE_DEG,
    answering_shell,
    default_element_size,
    refined_count,
    ring_edge,
    ring_elements,
)

SCHEMA = "anisotropy.part-reading.v1"
KPA_MM2_TO_N = 1e-3  # a pressure in kPa over an area in mm2 is this many newtons: 1e3 Pa x 1e-6 m2
# A wall is thick for a shell below this span (its narrowest width) over its thickness: the shear through its thickness, which a shell
# keeps to one fixed share, then matters (B03's thick plate missed mostly by that share, ADR-0186). A rule of thumb, said as one.
THICK_SPAN = 10.0
SNAP = math.cos(math.radians(10.0))  # a side whose direction from the wall's middle is this close to its wall's length or width runs along it
SAME_LENGTH = 0.01  # an edge is as long as its wall when their lengths differ by less than this share: a straight edge along it
RANK_SHARE = 1e-9  # a singular value under this share of the largest is zero: the motion it stands for is free
SAME_THICKNESS = 0.01  # two walls joined at thicknesses that differ by this share or more are a change of thickness
AXES = "xyz"
ALIGNED = math.cos(math.radians(1.0))  # a direction this close to x, y or z is said as that axis
ANGLES_LISTED = 24  # a layup's angles listed in its reading; past them, how many more
HOLE_POINTS = 72  # points round a round hole a piece of it is read at: 5 degrees apart


def read_part_model(part_map: dict, setup: dict, element_size_mm: float | None = None) -> dict:
    """The part's whole model read at once (see the module). The map and the setup are checked first by the setup's own check, whose
    refusal (`PartSetupRefused`) is this one's. `element_size_mm` is the size a solve will be asked for, or None for the solve's own."""
    checked = check_part_setup(nameless(part_map), setup)  # its problems name a wall by its id alone
    walls = {wall["id"]: wall for wall in part_map["walls"]}
    thickness = _thicknesses(walls, checked)
    shape = _shape(part_map, walls, thickness)
    regions = _regions(setup, checked, walls)
    mass_of = {wall: region.get("areal_mass_kg_per_m2") for region in checked.get("regions") or [] for wall in region.get("walls") or []}
    supports_and_loads = _supports_and_loads(part_map, setup, walls, mass_of)
    mesh = _mesh(part_map, walls, element_size_mm, setup)
    missing = _missing(checked, shape, supports_and_loads, mesh)
    reading = {"schema": SCHEMA, "state": checked["state"], "shape": shape, "regions": regions,
               "supports_and_loads": supports_and_loads, "mesh": mesh, "missing": missing}
    reading["says"] = says(reading)
    reading["situations"] = situations(reading, setup)
    return reading


# The situations a reading or a standing can find a part in, each the name a skill of the FEA agent loads on
# (`api/specialists/fea/skills/*.md`, its `on`; ADR-0186 amendment 2). Every one has a skill, and a skill names only these.
SITUATIONS = ("thick-wall", "coarse-at-feature", "free-to-move", "point-force", "peak-at-singular-point", "unsettled")


def situations(reading: dict, setup: dict) -> list[str]:
    """The situations a reading finds the part in, in `SITUATIONS` order: a wall thick for a shell, a feature the mesh is too coarse
    beside, supports that leave a rigid motion free, a point force."""
    found = {"thick-wall": any(w["thick_for_a_shell"] for w in reading["shape"]["walls"]),
             "coarse-at-feature": bool(reading["mesh"]["coarse_beside"]),
             "free-to-move": not reading["supports_and_loads"]["rigid_body"]["held"],
             "point-force": any(isinstance(load, dict) and load.get("is") == "point force" for load in setup.get("loads") or [])}
    return [name for name in SITUATIONS if found.get(name)]


def read_request(data: bytes) -> tuple[dict, dict, float | None]:
    """The map, the setup and the element size of a request to read, `{"part_map", "setup", "element_size_mm"?}` as JSON in UTF-8 (the
    studio tool's `part-reading`), read strictly as the setup's check reads its own (`part_setup.read_request`); the size, when given, a
    number of millimetres above zero."""
    top = _object(_read_json(data), "The request", ("part_map", "setup"), ("element_size_mm",))
    size = top.get("element_size_mm")
    if size is not None and (isinstance(size, bool) or not isinstance(size, (int, float)) or not math.isfinite(size) or size <= 0):
        raise PartSetupRefused("The element size is a number of millimetres above zero")
    return top["part_map"], top["setup"], None if size is None else float(size)


# ===================================================================================================== the shape

def nameless(part_map: Any) -> Any:
    """A copy of a part map with no name in it: the part's, each wall's and each body's (R-11), as the part planner's checker is given
    one (`api/src/anisotropy_api/part_planner.py`, `nameless`)."""
    out = copy.deepcopy(part_map)
    if not isinstance(out, dict):
        return out
    if "name" in out:
        out["name"] = None
    for key in ("walls", "bodies"):
        for entry in out.get(key) if isinstance(out.get(key), list) else []:
            if isinstance(entry, dict) and "name" in entry:
                entry["name"] = None
    return out


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text).casefold()).strip()


def _own_words(part_map: dict) -> str | None:
    """The part's own words for itself (`kind.says`), unless a name of the file is in them."""
    kind = part_map.get("kind") if isinstance(part_map.get("kind"), dict) else {}
    return _nameless(kind.get("says"), part_map)


def _nameless(says_: Any, part_map: dict) -> str | None:
    """A text of the map's, unless a name the file gives the part, a body or a wall is in it."""
    if not isinstance(says_, str) or not says_.strip():
        return None
    names = [entry.get("name") for key in ("walls", "bodies") for entry in part_map.get(key) or [] if isinstance(entry, dict)]
    names.append(part_map.get("name"))
    plain = _plain(says_)
    for name in names:
        if isinstance(name, str) and name.strip() and re.search(rf"(?<![a-z0-9]){re.escape(_plain(name))}(?![a-z0-9])", plain):
            return None
    return says_


def _thicknesses(walls: dict[str, dict], checked: dict) -> dict[str, float | None]:
    """Each wall's thickness: its layup's where it has one (a surface has no other), else the thickness the map measured."""
    of_region = {region["id"]: region.get("thickness_mm") for region in checked.get("regions") or []}
    out: dict[str, float | None] = {}
    for entry in checked.get("walls") or []:
        laid = of_region.get(entry.get("region"))
        drawn = walls[entry["id"]].get("thickness_mm")
        out[entry["id"]] = float(laid) if laid else (float(drawn) if drawn else None)
    for wall_id, wall in walls.items():
        out.setdefault(wall_id, float(wall["thickness_mm"]) if wall.get("thickness_mm") else None)
    return out


def _r(value: float | None, digits: int = 3) -> float | None:
    """A value to `digits` significant figures."""
    if value is None:
        return None
    return float(f"{value:.{digits}g}") + 0.0


def _at(value: float) -> float:
    """A coordinate or a sum to a thousandth of its unit (a micrometre, a thousandth of a newton), so a sum that is zero reads 0."""
    return round(float(value), 3) + 0.0


def _signed(v: np.ndarray) -> np.ndarray:
    """A free motion's direction turned so that its largest component is positive: an axis said once, +y rather than -y."""
    k = int(np.argmax(np.abs(v)))
    return -v if v[k] < 0 else v


def _shape(part_map: dict, walls: dict[str, dict], thickness: dict[str, float | None]) -> dict:
    kind = part_map.get("kind") if isinstance(part_map.get("kind"), dict) else {}
    lows, highs = [], []
    for body in part_map.get("bodies") or []:
        box = body.get("box_mm")
        if isinstance(box, list) and len(box) == 2:
            lows.append(box[0])
            highs.append(box[1])
    box = None
    if lows:
        low = [min(b[k] for b in lows) for k in range(3)]
        high = [max(b[k] for b in highs) for k in range(3)]
        box = {"from_mm": [_r(v, 6) for v in low], "to_mm": [_r(v, 6) for v in high],
               "size_mm": [_r(high[k] - low[k], 6) for k in range(3)]}
    listed = []
    for wall_id, wall in walls.items():
        t = thickness.get(wall_id)
        narrowest = float(wall["size_mm"][1]) if len(wall.get("size_mm") or []) > 1 else None
        span = narrowest / t if t and narrowest else None
        shape = wall.get("shape") or {}
        entry = {"id": wall_id, "role": (wall.get("role") or {}).get("is"), "shape": shape.get("is"),
                 "drawn": "at its mid-surface" if wall.get("drawn_as") == "mid-surface" else "solid",
                 "thickness_mm": _r(t), "thickness_from": ("its layup" if wall.get("drawn_as") == "mid-surface" else "the shape") if t else None,
                 "tapers": wall.get("constant_thickness") is False, "size_mm": [_r(v, 6) for v in wall.get("size_mm") or []],
                 "area_mm2": _r(float(wall["area_mm2"]), 6), "span_over_thickness": _r(span),
                 "thick_for_a_shell": span is not None and span < THICK_SPAN,
                 "holes": [{"id": hole["id"], "is": hole.get("is"),
                            **({"diameter_mm": hole["diameter_mm"]} if hole.get("is") == "round" else {"size_mm": hole.get("size_mm")})}
                           for hole in wall.get("holes") or []]}
        if shape.get("radius_mm"):
            entry["tightest_radius_mm"] = _r(float(min(shape["radius_mm"])), 6)
        listed.append(entry)
    joins = []
    for join in part_map.get("wall_joins") or []:
        a, b = join.get("wall"), join.get("with")
        ta, tb = thickness.get(a), thickness.get(b)
        changes = bool(ta and tb and abs(ta - tb) >= SAME_THICKNESS * max(ta, tb))
        joins.append({"walls": [a, b], "is": join.get("is"), "angle_degrees": join.get("angle_degrees"),
                      "length_mm": join.get("length_mm"), "thickness_changes": changes})
    not_read = [{"body": body["id"], "faces": len(body.get("faces_not_read") or []), "is": body.get("is")}
                for body in part_map.get("bodies") or []
                if body.get("faces_not_read") or body.get("is") in ("block", "walls and more")]
    return {"is": kind.get("is"), "says": _own_words(part_map), "open": [o for o in kind.get("open") or [] if _nameless(o, part_map)],
            "box": box, "bodies": len(part_map.get("bodies") or []), "walls": listed, "joins": joins,
            "holes": sum(len(w["holes"]) for w in listed), "not_read": not_read}


# ===================================================================================================== the layups

def _regions(setup: dict, checked: dict, walls: dict[str, dict]) -> dict:
    stated = {region.get("id"): region for region in setup.get("regions") or [] if isinstance(region, dict)}
    out = []
    for region in checked.get("regions") or []:
        plies = (stated.get(region["id"]) or {}).get("plies") or []
        angles = [p.get("angle_degrees") for p in plies if isinstance(p, dict)]
        zero = (stated.get(region["id"]) or {}).get("zero_degrees")
        out.append({"id": region["id"], "walls": list(region.get("walls") or []), "plies": len(plies),
                    "angles_from_side_a": angles[:ANGLES_LISTED], "angles_more": max(0, len(angles) - ANGLES_LISTED),
                    "materials": sorted({str(p.get("material")) for p in plies if isinstance(p, dict)}),
                    "thickness_mm": _r(region.get("thickness_mm")), "symmetric": region.get("symmetric"),
                    "balanced": region.get("balanced"),
                    "zero_degrees": zero, "zero_degrees_is": direction_words(zero) if _vector(zero) is not None else None})
    laid = {wall_id for region in out for wall_id in region["walls"]}
    return {"regions": out, "walls_without_layup": [w for w in walls if w not in laid], "criterion": checked.get("criterion"),
            "criterion_stated": checked.get("criterion_stated")}


# ===================================================================================================== supports and loads

def _vector(value: Any) -> np.ndarray | None:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None
    try:
        out = np.asarray([float(v) for v in value], dtype=float)
    except (TypeError, ValueError):
        return None
    return out if np.all(np.isfinite(out)) else None


def direction_words(value: Any) -> str:
    """A direction said as an axis (+x) when it is within a degree of one, else as its unit vector to two places."""
    v = _vector(value)
    if v is None or not np.linalg.norm(v):
        return "no direction"
    u = v / np.linalg.norm(v)
    for k, axis in enumerate(AXES):
        if abs(u[k]) >= ALIGNED:
            return ("+" if u[k] > 0 else "-") + axis
    return "(" + ", ".join(f"{c:.2f}" for c in u) + ")"


def _edge(walls: dict[str, dict], wall_id: str, edge_id: str) -> dict | None:
    return next((e for e in walls[wall_id].get("edges") or [] if e.get("id") == edge_id), None) if wall_id in walls else None


def edge_points(wall: dict, edge: dict) -> tuple[list[np.ndarray], bool]:
    """An edge's ends and middle, as far as the map tells them, and whether the edge is known to be straight between them (see the
    module): its middle alone when its direction cannot be found."""
    centre = _vector(edge.get("centre_mm"))
    length = float(edge.get("length_mm") or 0.0)
    if centre is None:
        return [], False
    normal = _vector(wall.get("normal"))
    along = _vector(wall.get("along"))
    sizes = [float(s) for s in wall.get("size_mm") or []]
    direction, straight = None, False
    facing = _vector(edge.get("facing"))
    if normal is not None and facing is not None and np.linalg.norm(np.cross(normal, facing)) > 0.5:
        direction, straight = np.cross(normal, facing), True  # a plane side face of a flat solid wall: a straight edge
    elif normal is not None:
        middle = _vector(wall.get("centre_mm"))
        if middle is not None:
            out = centre - middle
            out = out - np.dot(out, normal) * normal / np.dot(normal, normal)
            if np.linalg.norm(out) > 1e-9:
                direction = np.cross(normal, out)
                direction = direction / np.linalg.norm(direction)
                if along is not None:  # a side of a wall cut to a rectangle runs along it or across it: the nearer of the two
                    across = np.cross(normal, along)
                    nearer = max((along, across), key=lambda d: abs(float(np.dot(d, direction))) / float(np.linalg.norm(d)))
                    if abs(float(np.dot(nearer, direction))) >= SNAP * float(np.linalg.norm(nearer)):
                        direction = nearer
                straight = any(abs(length - s) <= SAME_LENGTH * s for s in sizes if s > 0)  # a rectangle's side
    elif along is not None and sizes and abs(length - sizes[0]) <= SAME_LENGTH * sizes[0]:
        direction, straight = along, True  # a curved wall's edge as long as the wall: along its length
    if direction is None or not length:
        return [centre], False
    direction = direction / np.linalg.norm(direction)
    return [centre - direction * length / 2, centre, centre + direction * length / 2], straight


def pieces_of(setup: dict) -> dict[str, dict]:
    """The setup's pieces by id, as stated (ADR-0187)."""
    return {p["id"]: p for p in setup.get("pieces") or [] if isinstance(p, dict) and isinstance(p.get("id"), str)}


def _box(value: Any) -> tuple[np.ndarray, np.ndarray] | None:
    if not isinstance(value, list) or len(value) != 2:
        return None
    low, high = _vector(value[0]), _vector(value[1])
    return None if low is None or high is None else (low, high)


def _in_box(point: np.ndarray, box: tuple[np.ndarray, np.ndarray], tolerance: float = 1e-6) -> bool:
    return bool(np.all(point >= box[0] - tolerance) and np.all(point <= box[1] + tolerance))


def _clip(a: np.ndarray, b: np.ndarray, box: tuple[np.ndarray, np.ndarray]) -> tuple[np.ndarray, np.ndarray] | None:
    """The part of the segment from a to b inside the box (Liang and Barsky's clipping), or None when none of it is."""
    t0, t1, d = 0.0, 1.0, b - a
    for k in range(3):
        for p, q in ((-d[k], a[k] - box[0][k]), (d[k], box[1][k] - a[k])):
            if abs(p) < 1e-12:
                if q < -1e-6:
                    return None
                continue
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
    return None if t0 > t1 else (a + t0 * d, a + t1 * d)


def hole_points(wall: dict, hole: dict, offset: float = 0.0) -> list[np.ndarray]:
    """`HOLE_POINTS` points round a round hole of a flat wall, in the wall's plane, `offset` of a step past the first; none for a hole of
    another shape or a curved wall."""
    normal, centre = _vector(wall.get("normal")), _vector(hole.get("centre_mm"))
    if hole.get("is") != "round" or normal is None or centre is None or not hole.get("diameter_mm"):
        return []
    normal = normal / np.linalg.norm(normal)
    u = np.cross(normal, [1.0, 0.0, 0.0] if abs(normal[0]) < 0.9 else [0.0, 1.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(normal, u)
    radius = float(hole["diameter_mm"]) / 2
    step = 2 * math.pi / HOLE_POINTS
    return [centre + radius * (math.cos(a) * u + math.sin(a) * v) for a in (np.arange(HOLE_POINTS) + offset) * step]


def held_line(walls: dict[str, dict], pieces: dict[str, dict], item: Any) -> dict | None:
    """Where an item of a support's or an edge force's `on` lies, as {wall, name, points, known, length_mm, centre, ends}: an edge's
    (`edge_points`), or a piece's (see the module); None for one the map or the setup does not hold. `known` is whether the points
    hold all the edge or piece holds (a straight line, or a round hole's circle); `ends` the two ends of a piece of a straight edge,
    where a support stops short of its edge's corners."""
    if not isinstance(item, dict):
        return None
    if "piece" not in item:
        edge = _edge(walls, item.get("wall"), item.get("edge"))
        if edge is None:
            return None
        points, straight = edge_points(walls[item["wall"]], edge)
        return {"wall": item["wall"], "name": f"{item['wall']} {item['edge']}", "points": points, "known": straight,
                "length_mm": float(edge.get("length_mm") or 0.0), "centre": _vector(edge.get("centre_mm")), "ends": None}
    piece = pieces.get(item["piece"])
    wall = walls.get(piece.get("wall")) if piece else None
    if wall is None:
        return None
    box = _box(piece.get("within_mm"))
    found = {"wall": wall["id"], "name": f"{wall['id']} {piece['id']}"}
    if piece.get("edge") is None and piece.get("hole") is None:
        return {**found, **_area_points(wall, box)}
    if piece.get("edge") is not None:
        edge = _edge(walls, wall["id"], piece["edge"])
        if edge is None:
            return None
        points, straight = edge_points(wall, edge)
        if box is None:
            return {**found, "points": points, "known": straight, "length_mm": float(edge.get("length_mm") or 0.0),
                    "centre": _vector(edge.get("centre_mm")), "ends": None}
        if straight and len(points) == 3:
            clipped = _clip(points[0], points[2], box)
            if clipped is None:
                return {**found, "points": [], "known": True, "length_mm": 0.0, "centre": None, "ends": None}
            a, b = clipped
            return {**found, "points": [a, (a + b) / 2, b], "known": True, "length_mm": float(np.linalg.norm(b - a)),
                    "centre": (a + b) / 2, "ends": (a, b)}
        inside = [p for p in points if _in_box(p, box)]
        return {**found, "points": inside, "known": False, "length_mm": None,
                "centre": np.mean(inside, axis=0) if inside else None, "ends": None}
    hole = next((h for h in wall.get("holes") or [] if h.get("id") == piece.get("hole")), None)
    if hole is None:
        return None
    points = hole_points(wall, hole)
    if not points:
        return {**found, "points": [], "known": False, "length_mm": None, "centre": _vector(hole.get("centre_mm")), "ends": None}
    inside = [p for p in points if box is None or _in_box(p, box)]
    arcs = sum(1 for p in hole_points(wall, hole, 0.5) if box is None or _in_box(p, box))  # each step's middle: its arc is in the box
    return {**found, "points": inside, "known": True, "length_mm": math.pi * float(hole["diameter_mm"]) * arcs / len(points),
            "centre": np.mean(inside, axis=0) if inside else None, "ends": None}


def _area_points(wall: dict, box: tuple[np.ndarray, np.ndarray] | None) -> dict:
    """A piece of a flat wall's area (ADR-0187 amendment 2) as points held: the corners of its box, cut to the box round the wall's
    edges, laid onto the wall's plane; the corners of that box round the edges without a box. Three corners not in a line hold all a
    held area holds of the part's rigid motions, so the points are known; a curved wall's are not found."""
    normal, middle = _vector(wall.get("normal")), _vector(wall.get("centre_mm"))
    ends = [p for edge in wall.get("edges") or [] for p in edge_points(wall, edge)[0]]
    if normal is None or middle is None or not ends:
        return {"points": [], "known": False, "length_mm": None, "centre": None, "ends": None}
    low, high = np.min(ends, axis=0), np.max(ends, axis=0)
    if box is not None:
        low, high = np.maximum(low, box[0]), np.minimum(high, box[1])
    if np.any(low > high + 1e-6):
        return {"points": [], "known": True, "length_mm": 0.0, "centre": None, "ends": None}
    normal = normal / np.linalg.norm(normal)
    corners = [np.array([(low, high)[i][0], (low, high)[j][1], (low, high)[k][2]]) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    points = []
    for corner in corners:
        on = corner - float(np.dot(corner - middle, normal)) * normal
        if all(float(np.linalg.norm(on - p)) > 1e-6 for p in points):
            points.append(on)
    return {"points": points, "known": True, "length_mm": None, "centre": np.mean(points, axis=0), "ends": None}


def _area_size(wall: dict, box: tuple[np.ndarray, np.ndarray] | None) -> tuple[float | None, np.ndarray | None]:
    """A piece of a wall's area as a pressure pushes on it (ADR-0187 amendment 2): its area (mm2) and middle where the map tells them,
    the whole wall's without a box; with one, on a flat wall square to an axis and with no hole reaching into the box, the box's extent
    across that axis cut to the box round the wall's edges. None where they are not known here: the solve adds the pressure up on the
    mesh."""
    if box is None:
        return float(wall["area_mm2"]), _vector(wall.get("centre_mm"))
    found = _area_points(wall, box)
    normal = _vector(wall.get("normal"))
    if not found["points"] or normal is None:
        return (0.0, None) if found["known"] else (None, None)
    normal = normal / np.linalg.norm(normal)
    axis = int(np.argmax(np.abs(normal)))
    if abs(float(normal[axis])) < 1 - 1e-9:
        return None, None
    points = np.asarray(found["points"])
    low, high = points.min(axis=0), points.max(axis=0)
    for hole in wall.get("holes") or []:
        centre = _vector(hole.get("centre_mm"))
        reach = float(hole.get("diameter_mm") or max(hole.get("size_mm") or [0.0]) or 0.0) / 2
        if centre is None or (np.all(centre >= low - reach) and np.all(centre <= high + reach)):
            return None, None
    extent = np.delete(high - low, axis)
    return float(extent[0] * extent[1]), (low + high) / 2


def _piece_words(piece: dict, line: dict | None) -> dict:
    """A piece as the reading lists it: what it is cut from, its box, its length and ends where they are known."""
    of = (f"edge {piece.get('edge')}" if piece.get("edge") is not None else f"hole {piece.get('hole')}" if piece.get("hole") is not None
          else "the area")
    box = _box(piece.get("within_mm"))
    return {"id": piece.get("id"), "name": piece.get("name"), "wall": piece.get("wall"), "of": of,
            "within_mm": None if box is None else [[_at(v) for v in corner] for corner in box],
            "length_mm": None if line is None or line["length_mm"] is None else _r(line["length_mm"], 6),
            "ends_mm": None if line is None or line["ends"] is None else [[_at(v) for v in end] for end in line["ends"]]}


def _holds_words(support: dict) -> str:
    """How a support holds, said: clamped or pinned, or the freedoms it holds (ADR-0193), and where it moves its edges to (amendment 2)."""
    holds, freedoms = support.get("holds"), support.get("freedoms") or []
    if holds == "symmetry":
        said = f"as a symmetry plane (held in {', '.join(freedoms)})"
    elif holds == "held":
        said = f"held in {', '.join(freedoms)} only"
    else:
        said = str(holds)
    moves = support.get("moves_mm")
    if moves:
        said += " and moved by (" + ", ".join(f"{v:g}" for v in moves) + ") mm"
    return said


def _cross_matrix(p: np.ndarray) -> np.ndarray:
    return np.array([[0.0, -p[2], p[1]], [p[2], 0.0, -p[0]], [-p[1], p[0], 0.0]])


def rigid_motions(held: list[tuple[np.ndarray, tuple[int, ...]]], origin: np.ndarray, scale: float) -> np.ndarray:
    """The rigid motions (t, w) the held points leave free, as columns (6, k): each point held in its freedoms (indices into
    `part_setup.FREEDOMS`: 0 to 2 its translations, 3 to 5 its turns; ADR-0193), or, for a simply supported edge, in directions of
    its own, given as (the displacements' directions, the turnings' directions) (`_simply_held`). Positions are taken from `origin` over `scale`, so the
    equations are of one size; a column's t is then in `scale` units per unit turn."""
    rows = []
    for point, freedoms in held:
        p = (point - origin) / scale
        moves = np.hstack([np.eye(3), -_cross_matrix(p)])  # t + w x p = t - [p]x w
        turns = np.hstack([np.zeros((3, 3)), np.eye(3)])
        if freedoms and not isinstance(freedoms[0], (int, np.integer)):  # directions of the point's own: (displacements, turnings)
            rows.extend(np.asarray(d, dtype=float) @ moves for d in freedoms[0])
            rows.extend(np.asarray(d, dtype=float) @ turns for d in freedoms[1])
            continue
        rows.extend(moves[d] for d in freedoms if d < 3)
        rows.extend(turns[d - 3] for d in freedoms if d >= 3)
    if not rows:
        return np.eye(6)
    a = np.vstack(rows)
    _, s, vt = np.linalg.svd(a)
    rank = int(np.sum(s > RANK_SHARE * s[0])) if s.size else 0
    return vt[rank:].T


def _motion_words(null: np.ndarray, origin: np.ndarray, scale: float) -> list[dict]:
    """The free motions said plainly: first the translations (motions with no turn), then each turn about its axis through a point."""
    if null.shape[1] == 0:
        return []
    t, w = null[:3], null[3:]
    out = []
    # the translations: combinations of the null space with no turn
    _, s, vt = np.linalg.svd(w) if w.size else (None, np.zeros(0), np.eye(null.shape[1]))
    rank = int(np.sum(s > RANK_SHARE * (s[0] if s.size and s[0] > 0 else 1.0)))
    no_turn = vt[rank:].T
    for k in range(no_turn.shape[1]):
        move = _signed(t @ no_turn[:, k])
        out.append({"is": "translation", "along": direction_words(move.tolist())})
    turning = vt[:rank].T
    for k in range(turning.shape[1]):
        tk, wk = t @ turning[:, k], w @ turning[:, k]
        axis_point = origin + scale * np.cross(wk, tk) / float(np.dot(wk, wk))
        out.append({"is": "turn", "about": direction_words(_signed(wk).tolist()), "through_mm": [_at(v) for v in axis_point]})
    return out


def _words_of_motion(motion: dict) -> str:
    if motion["is"] == "translation":
        return f"move along {motion['along']}"
    point = ", ".join(f"{v:g}" for v in motion["through_mm"])
    return f"turn about an axis along {motion['about']} through ({point}) mm"


def _simply_held(wall: dict, points: list, free: bool = False) -> list | None:
    """A simply supported edge's points, each with the directions it is held in (ADR-0169 amendment 8): the displacement along the
    wall's normal and along the edge's line, and the turning about the wall's in-plane normal to the edge; with `free`, free in its
    plane (amendment 18), the displacement along the normal and the turning alone. The line at a point is the chord of its neighbours.
    None where the wall has no one normal (a curved wall), which the solve's own nodes settle."""
    normal = _vector(wall.get("normal"))
    if normal is None or not np.linalg.norm(normal) or len(points) < 2:
        return None
    n = normal / np.linalg.norm(normal)
    out = []
    for k, point in enumerate(points):
        chord = np.asarray(points[min(k + 1, len(points) - 1)], dtype=float) - np.asarray(points[max(k - 1, 0)], dtype=float)
        chord = chord - float(chord @ n) * n
        if not np.linalg.norm(chord):
            return None
        t = chord / np.linalg.norm(chord)
        out.append((point, ((n,) if free else (n, t), (np.cross(t, n),))))
    return out


def _flat_held(walls: dict[str, dict], pieces: dict[str, dict], item: dict, line: dict, freedoms: tuple[int, ...]) -> tuple | None:
    """The directions a support holds the points of an item of its `on` in, as (the displacements' directions, the turnings'), where
    the item lies on a flat wall away from any other wall: its turns held only across the wall's normal (ADR-0169 amendment 19), since
    a thin wall has no turn of its own about its normal and holding it does not hold the wall from turning in its plane
    (`part_rigid.held_rows`). None where the wall is curved, the item's edge meets another wall (whose bending that turn is), or no turn
    is held: the freedoms then stand as stated."""
    if not any(d >= 3 for d in freedoms):
        return None
    normal = _vector(walls[line["wall"]].get("normal"))
    if normal is None or not np.linalg.norm(normal):
        return None
    edge_id = item.get("edge") if "piece" not in item else (pieces.get(item["piece"]) or {}).get("edge")
    edge = _edge(walls, line["wall"], edge_id) if edge_id is not None else None
    if edge is not None and edge.get("meets"):
        return None
    n = normal / np.linalg.norm(normal)
    turns = [a - float(a @ n) * n for a in (np.eye(3)[d - 3] for d in freedoms if d >= 3)]
    return tuple(np.eye(3)[d] for d in freedoms if d < 3), tuple(a for a in turns if np.linalg.norm(a) > 1e-9)


def _supports_and_loads(part_map: dict, setup: dict, walls: dict[str, dict], mass_of: dict[str, float | None] | None = None) -> dict:
    lows, highs = [], []
    for body in part_map.get("bodies") or []:
        box = body.get("box_mm")
        if isinstance(box, list) and len(box) == 2 and _vector(box[0]) is not None and _vector(box[1]) is not None:
            lows.append(_vector(box[0]))
            highs.append(_vector(box[1]))
    if lows:
        origin = (np.min(lows, axis=0) + np.max(highs, axis=0)) / 2
        scale = float(np.linalg.norm(np.max(highs, axis=0) - np.min(lows, axis=0))) or 1.0
    else:
        centres = [c for w in walls.values() if (c := _vector(w.get("centre_mm"))) is not None]
        origin = np.mean(centres, axis=0) if centres else np.zeros(3)
        scale = 1.0
    supports, held, certain = [], [], True
    touched: set[str] = set()
    pieces = pieces_of(setup)
    for support in setup.get("supports") or []:
        if not isinstance(support, dict):
            continue
        on = [p for p in support.get("on") or [] if isinstance(p, dict)]
        length, names = 0.0, []
        for pair in on:
            line = held_line(walls, pieces, pair)
            names.append(line["name"] if line else str(pair["piece"]) if "piece" in pair else f"{pair.get('wall')} {pair.get('edge')}")
            if line is None:
                continue
            touched.add(line["wall"])
            length = None if length is None or line["length_mm"] is None else length + line["length_mm"]
            certain = certain and line["known"]
            if support.get("holds") in ("simply supported", SIMPLY_FREE):
                own = _simply_held(walls[line["wall"]], line["points"], free=support.get("holds") == SIMPLY_FREE)
                certain = certain and own is not None  # a wall with no one normal: its simply supported edge is not read here
                held.extend(own or [])
                continue
            stated = _flat_held(walls, pieces, pair, line, held_freedoms(support)) or held_freedoms(support)
            held.extend((p, stated) for p in line["points"])
        freedoms = held_freedoms(support)
        supports.append({"id": support.get("id"), "holds": support.get("holds"), "freedoms": [FREEDOMS[d] for d in freedoms], "edges": names,
                         "length_mm": None if length is None else _r(length, 6)})
        moves = _vector(support.get("moves_mm"))
        if moves is not None and np.any(moves):  # a support that moves its edges (ADR-0193 amendment 2)
            supports[-1]["moves_mm"] = [float(v) for v in moves]
    loads, total_f, total_m, unsummed = [], np.zeros(3), np.zeros(3), []
    for load in setup.get("loads") or []:
        if not isinstance(load, dict):
            continue
        kind = load.get("is")
        force, at, on_walls = None, None, []
        if kind == "edge force":
            weighted, length = np.zeros(3), 0.0
            for pair in load.get("on") or []:
                line = held_line(walls, pieces, pair)
                if line is None or line["centre"] is None:
                    continue
                on_walls.append(line["wall"])
                if length is None or line["length_mm"] is None:
                    length = None
                    continue
                weighted += line["centre"] * line["length_mm"]
                length += line["length_mm"]
            force = _vector(load.get("force_N"))
            at = weighted / length if length else None
        elif kind == "point force":
            force, at = _vector(load.get("force_N")), _vector(load.get("at_mm"))
            on_walls = [load.get("wall")]
        elif kind == "edge moment":  # a couple: no force, the same moment about any point (ADR-0193 amendment 3)
            for pair in load.get("on") or []:
                line = held_line(walls, pieces, pair)
                if line is not None:
                    on_walls.append(line["wall"])
            moment = _vector(load.get("moment_N_mm"))
            if moment is None:
                unsummed.append(f"{load.get('id')}'s moment")
            else:
                total_m += moment
            touched.update(w for w in on_walls if w)
            loads.append({"id": load.get("id"), "is": kind, "walls": [w for w in dict.fromkeys(on_walls) if w], "force_N": [0.0, 0.0, 0.0],
                          "moment_N_mm": None if moment is None else [_at(v) for v in moment]})
            continue
        elif kind == "acceleration":  # each wall's mass, its mass per area times its area, times the acceleration (ADR-0193 am. 1)
            on_walls = [w for w in load.get("on") or [] if w in walls]
            accel, force, moment_sum = _vector(load.get("acceleration_m_s2")), np.zeros(3), np.zeros(3)
            for wall_id in on_walls:
                mass, centre = (mass_of or {}).get(wall_id), _vector(walls[wall_id].get("centre_mm"))
                if accel is None or mass is None or centre is None:
                    unsummed.append(f"{load.get('id')} on {wall_id}")
                    force = None
                    break
                f = mass * float(walls[wall_id]["area_mm2"]) * 1e-6 * accel
                force = force + f
                moment_sum += np.cross(centre - origin, f)
            if force is not None:
                total_f += force
                total_m += moment_sum
            touched.update(on_walls)
            loads.append({"id": load.get("id"), "is": kind, "walls": on_walls, "acceleration_m_s2": load.get("acceleration_m_s2"),
                          "force_N": None if force is None else [_at(v) for v in force]})
            continue
        elif kind == "pressure":
            on_walls = [w for w in load.get("on") or [] if isinstance(w, str) and w in walls]
            patches = []  # its pieces of a wall's area (ADR-0187 amendment 2): (wall, area mm2 or None, centre)
            for item in load.get("on") or []:
                piece = pieces.get(item.get("piece")) if isinstance(item, dict) else None
                if piece and piece.get("edge") is None and piece.get("hole") is None and piece.get("wall") in walls:
                    patches.append((piece["wall"], *_area_size(walls[piece["wall"]], _box(piece.get("within_mm")))))
            force, moment_sum = np.zeros(3), np.zeros(3)
            pressure = float(load.get("pressure_kPa") or 0.0)
            sign = -1.0 if load.get("pushes_on") == "side_a" else 1.0  # side A's normal points out of it: pushed on A, it moves toward B
            acts = _vector((load.get("acts") or {}).get("along")) if isinstance(load.get("acts"), dict) else None
            if load.get("varies") or load.get("distribution") == "sine":  # its size over the walls is the mesh's to add up (am. 12)
                unsummed.append(f"{load.get('id')}, which varies over its walls")
                force = None
            spread = [(w, float(walls[w]["area_mm2"]), _vector(walls[w].get("centre_mm"))) for w in on_walls] + patches
            for wall_id, size, centre in spread if force is not None else []:
                normal = _vector(walls[wall_id].get("normal"))
                if normal is None or centre is None or size is None or (load.get("acts") is not None and acts is None):
                    unsummed.append(f"{load.get('id')} on {wall_id}")
                    force = None
                    break
                unit = normal / np.linalg.norm(normal)
                if acts is not None and np.linalg.norm(acts) > 0:  # along its direction, per the area seen along it (am. 12)
                    along = acts / np.linalg.norm(acts)
                    f = pressure * size * KPA_MM2_TO_N * abs(float(unit @ along)) * along
                else:
                    f = sign * pressure * size * KPA_MM2_TO_N * unit
                force = force + f
                moment_sum += np.cross(centre - origin, f)
            if force is not None:
                total_f += force
                total_m += moment_sum
            on_walls = list(dict.fromkeys(on_walls + [w for w, _, _ in patches]))
            touched.update(on_walls)
            loads.append({"id": load.get("id"), "is": kind, "walls": on_walls, "pressure_kPa": load.get("pressure_kPa"),
                          "pushes_on": load.get("pushes_on"),
                          "force_N": None if force is None else [_at(v) for v in force]})
            continue
        touched.update(w for w in on_walls if w)
        if force is not None:
            total_f += force
            if at is not None:
                total_m += np.cross(at - origin, force)
            else:
                unsummed.append(f"{load.get('id')}'s moment")
        loads.append({"id": load.get("id"), "is": kind, "walls": [w for w in dict.fromkeys(on_walls) if w],
                      "force_N": None if force is None else [_at(v) for v in force],
                      "at_mm": None if at is None else [_at(v) for v in at]})
    null = rigid_motions(held, origin, scale)
    free = _motion_words(null, origin, scale)
    pushed = False
    if null.shape[1]:
        f_scaled, m_scaled = total_f, total_m / scale  # the work a load does on each free motion, in one unit
        work = np.hstack([f_scaled, m_scaled]) @ null
        size = float(np.linalg.norm(f_scaled) + np.linalg.norm(m_scaled))
        pushed = bool(size > 0 and np.max(np.abs(work)) > 1e-6 * size)
    rigid = {"held": not free, "free": free, "free_words": [_words_of_motion(m) for m in free],
             "certain": certain or not free, "loads_push_it": pushed}
    return {"supports": supports, "loads": loads, "pieces": [_piece_words(p, held_line(walls, pieces, {"piece": p["id"]}))
                                                             for p in pieces.values()],
            "total_force_N": [_at(v) for v in total_f],
            "total_moment_Nmm": [_at(v) for v in total_m], "moment_about_mm": [_at(v) for v in origin],
            "not_summed": unsummed, "rigid_body": rigid,
            "walls_untouched": [w for w in walls if w not in touched]}


# ===================================================================================================== the mesh

def _refined(setup: dict, size: float, walls: dict[str, dict]) -> list[dict]:
    """The places the setup makes the mesh finer (ADR-0188), each with its id, where, its size, the wall and hole it is on, and its
    length (a piece's as `held_line` reads it, 0 where it is not known)."""
    pieces = pieces_of(setup)
    out = []
    for item in setup.get("refine") or []:
        if not isinstance(item, dict) or not isinstance(item.get("size_mm"), (int, float)):
            continue
        piece = pieces.get(item.get("piece")) if item.get("piece") is not None else None
        wall = piece.get("wall") if piece else item.get("wall")
        hole = piece.get("hole") if piece else item.get("hole")
        on = (f"piece {item['piece']}" if item.get("piece") is not None else
              f"edge {item.get('edge')} of {wall}" if item.get("edge") is not None else f"hole {hole} of {wall}")
        if piece:
            line = held_line(walls, pieces, {"piece": item["piece"]})
            length = (line or {}).get("length_mm") or 0.0
        elif hole is not None:
            found = next((h for h in (walls.get(wall) or {}).get("holes") or [] if h.get("id") == hole), {})
            length = (math.pi * float(found.get("diameter_mm") or 0.0) if found.get("is") == "round"
                      else 2.0 * sum(float(v) for v in found.get("size_mm") or []))
        else:
            edge = _edge(walls, wall, item.get("edge")) or {}
            length = float(edge.get("length_mm") or 0.0)
        out.append({"id": item.get("id"), "on": on, "wall": wall, "hole": hole, "size_mm": min(float(item["size_mm"]), size),
                    "length_mm": length, "whole_hole": piece is None and item.get("edge") is None and hole is not None})
    return out


def _mesh(part_map: dict, walls: dict[str, dict], element_size_mm: float | None, setup: dict | None = None) -> dict:
    if element_size_mm is None:
        size, rule = default_element_size(part_map)
    else:
        size, rule = float(element_size_mm), "the request"
    refined = _refined(setup or {}, size, walls)
    finer = {(r["wall"], r["hole"]): r["size_mm"] for r in refined if r["whole_hole"]}  # a whole hole made finer is ringed at that size
    surfaces = all(wall.get("drawn_as") == "mid-surface" for wall in walls.values())
    coarse, rings = [], []
    for wall_id, wall in walls.items():
        for hole in wall.get("holes") or []:
            across = float(hole["diameter_mm"]) if hole.get("is") == "round" else float(min(hole.get("size_mm") or [0.0]))
            if across <= 0:
                continue
            perimeter = math.pi * across if hole.get("is") == "round" else 2.0 * sum(float(v) for v in hole.get("size_mm") or [])
            longest = math.pi * across / ROUND_A_HOLE
            needed = math.ceil(round(perimeter / longest, 6))
            edge = min(ring_edge(hole), finer.get((wall_id, hole["id"]), math.inf))  # the solve's ring round it (ADR-0169 am. 6)
            ringed = surfaces and edge < size
            if ringed:
                rings.append({"wall": wall_id, "hole": hole["id"], "elements": math.ceil(round(perimeter / edge, 6)), "size_mm": _r(edge)})
            there = min([edge if ringed else size, *(r["size_mm"] for r in refined if r["wall"] == wall_id and r["hole"] == hole["id"])])
            elements = perimeter / there
            if elements < needed:
                coarse.append({"wall": wall_id, "feature": f"hole {hole['id']}", "elements": _r(elements), "needed": needed,
                               "size_there_mm": _r(longest)})
        radius = (wall.get("shape") or {}).get("radius_mm")
        if radius and float(min(radius)) > 0:
            per_turn = 2 * math.pi * float(min(radius)) / size
            needed = math.ceil(round(360.0 / TURN_A_CURVE_DEG, 6))
            if round(per_turn, 2) < needed:
                coarse.append({"wall": wall_id, "feature": "curve", "elements": _r(per_turn), "needed": needed,
                               "size_there_mm": _r(2 * math.pi * float(min(radius)) / needed)})
        narrowest = float(wall["size_mm"][1]) if len(wall.get("size_mm") or []) > 1 else None
        if narrowest and narrowest / size < FEWEST_ACROSS:
            coarse.append({"wall": wall_id, "feature": "width", "elements": _r(narrowest / size), "needed": FEWEST_ACROSS,
                           "size_there_mm": _r(narrowest / FEWEST_ACROSS)})
    shell = answering_shell(part_map) if surfaces else None
    area = sum(float(wall["area_mm2"]) for wall in part_map["walls"])
    places = [([], r["size_mm"], r["length_mm"]) for r in refined if not r["whole_hole"]]
    about = math.ceil(refined_count(area, size, places) + ring_elements(part_map, size, ROUND_A_HOLE, finer))
    return {"element_size_mm": size, "size_from": rule, "elements_about": about, "one_size_everywhere": not rings and not refined,
            "rings": rings, "refined": [{k: r[k] for k in ("id", "on", "size_mm")} for r in refined],
            "shell": {"ours": "our own shell (MITC4)", "calculix": "CalculiX (S8R)"}.get(shell) if shell else None,
            "solved_here": surfaces, "coarse_beside": coarse}


# ===================================================================================================== what is missing

def _missing(checked: dict, shape: dict, loads: dict, mesh: dict) -> dict:
    stops = [{"where": p.get("where"), "says": p.get("says")} for p in checked.get("problems") or []]
    rigid = loads["rigid_body"]
    if not rigid["held"]:
        may = "" if rigid["certain"] else "may "
        stops.append({"where": "supports", "says": (f"the supports {may}leave the part free to " + "; ".join(rigid["free_words"])
                                                    + (", and the loads push it that way" if rigid["loads_push_it"] else ""))})
    if not mesh["solved_here"]:
        stops.append({"where": "walls", "says": "a part with solid walls is not solved here yet: only walls drawn as surfaces"})
    said = [{"where": n.get("where"), "says": n.get("says")} for n in checked.get("notes") or []]
    thick = [w["id"] for w in shape["walls"] if w["thick_for_a_shell"]]
    if thick:
        said.append({"where": ", ".join(thick), "says": (f"{_and(thick)} {'is' if len(thick) == 1 else 'are'} less than {THICK_SPAN:g} "
                                                         "times as wide as thick: a shell holds their shear through the thickness to "
                                                         "one fixed share, so their stresses can be off")})
    for entry in mesh["coarse_beside"]:
        said.append({"where": entry["wall"], "says": (f"{entry['feature']} of {entry['wall']} gets about {entry['elements']:g} elements "
                                                      f"at {mesh['element_size_mm']:g} mm, where reading the stress there takes "
                                                      f"{entry['needed']}")})
    if loads["not_summed"]:
        said.append({"where": "loads", "says": "not in the totals: " + ", ".join(loads["not_summed"])})
    return {"stops_the_solve": stops, "to_say": said}


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _vec_words(v: list[float], unit: str) -> str:
    return "(" + ", ".join(f"{x:.4g}" for x in v) + f") {unit}"


def says(reading: dict) -> str:
    """The reading in a few plain sentences, in the order an analyst looks: the part, its layups, how it is held and loaded, the mesh,
    and what is missing."""
    shape, regions, sl, mesh, missing = (reading[k] for k in ("shape", "regions", "supports_and_loads", "mesh", "missing"))
    out = []
    size = shape["box"]["size_mm"] if shape["box"] else None
    named = shape["is"] or "part"
    part = shape["says"] or f"{'an' if named[0] in 'aeiou' else 'a'} {named}"
    out.append(f"The part is {part}" + (f", {' x '.join(f'{v:.4g}' for v in size if v > 0)} mm overall" if size else "") +
               f": {len(shape['walls'])} wall{'s' if len(shape['walls']) != 1 else ''}, {shape['holes']} hole{'s' if shape['holes'] != 1 else ''}"
               + (f", {len(shape['joins'])} join{'s' if len(shape['joins']) != 1 else ''}" if shape["joins"] else "") + ".")
    laid = regions["regions"]
    if laid:
        out.append("Layups: " + "; ".join(f"{r['id']} on {_and(r['walls'])}, {r['plies']} plies, {r['thickness_mm']:g} mm"
                                          + (", symmetric" if r["symmetric"] else ", not symmetric")
                                          + (" and balanced" if r["balanced"] else ", not balanced")
                                          + (f", 0 degrees along {r['zero_degrees_is']}" if r["zero_degrees_is"] else "")
                                          for r in laid) + ".")
    if regions["walls_without_layup"]:
        out.append(f"No layup yet on {_and(regions['walls_without_layup'])}.")
    if sl["pieces"]:
        out.append("Pieces: " + "; ".join(f"{p['id']} is {'the part' if p['within_mm'] else 'all'} of {p['of']} of {p['wall']}"
                                          + (f" between ({', '.join(f'{v:g}' for v in p['ends_mm'][0])}) and "
                                             f"({', '.join(f'{v:g}' for v in p['ends_mm'][1])}) mm" if p["ends_mm"] else
                                             f" within x {p['within_mm'][0][0]:g} to {p['within_mm'][1][0]:g}, y {p['within_mm'][0][1]:g} to "
                                             f"{p['within_mm'][1][1]:g}, z {p['within_mm'][0][2]:g} to {p['within_mm'][1][2]:g} mm" if p["within_mm"] else "")
                                          + (f", {p['length_mm']:.4g} mm long" if p["length_mm"] is not None else "")
                                          for p in sl["pieces"]) + ".")
    if sl["supports"]:
        out.append("Held: " + "; ".join(f"{s['id']} {_holds_words(s)} on {_and(s['edges'])}" for s in sl["supports"]) + ".")
    else:
        out.append("Nothing holds the part.")
    if sl["loads"]:
        out.append(f"Loaded: {len(sl['loads'])} load{'s' if len(sl['loads']) != 1 else ''}, in all {_vec_words(sl['total_force_N'], 'N')}"
                   f" and {_vec_words(sl['total_moment_Nmm'], 'N mm')} about the middle of the part"
                   + (f", not counting {_and(sl['not_summed'])}." if sl["not_summed"] else "."))
    elif any(s.get("moves_mm") for s in sl["supports"]):  # a support that moves its edges is the load (ADR-0193 amendment 2)
        out.append("No load is stated: " + _and([s["id"] for s in sl["supports"] if s.get("moves_mm")]) + " moving its edges loads the part.")
    else:
        out.append("Nothing loads the part.")
    rigid = sl["rigid_body"]
    if sl["supports"]:
        if rigid["held"]:
            out.append("The supports hold it against every rigid motion.")
        else:
            out.append(f"The supports {'' if rigid['certain'] else 'may '}leave it free to {'; '.join(rigid['free_words'])}"
                       + (", and the loads push it that way." if rigid["loads_push_it"] else "."))
    counts = sorted({r["elements"] for r in mesh["rings"]})
    rings = ("" if not counts else f", in rings of {counts[0]} elements round each hole" if len(counts) == 1 else
             ", in rings round each hole (" + _and([f"{r['elements']} round hole {r['hole']} of {r['wall']}" for r in mesh["rings"]]) + ")")
    finer = (", finer along " + _and([f"{r['on']} ({r['size_mm']:g} mm)" for r in mesh["refined"]])) if mesh["refined"] else ""
    out.append(f"Mesh: {mesh['element_size_mm']:g} mm elements{' everywhere' if not rings and not finer else ''} "
               f"({mesh['size_from'] if mesh['size_from'] == 'the request' else 'the solve’s own size'}){rings}{finer}, "
               f"about {mesh['elements_about']:,}" + (f", solved on {mesh['shell']}" if mesh["shell"] else "") + "."
               + (f" Too coarse beside {_and([c['feature'] + ' of ' + c['wall'] for c in mesh['coarse_beside']])}." if mesh["coarse_beside"] else ""))
    thick = [w for w in shape["walls"] if w["thick_for_a_shell"]]
    if thick:
        out.append(f"{_and([w['id'] for w in thick])} {'is' if len(thick) == 1 else 'are'} less than {THICK_SPAN:g} times as wide as "
                   "thick, where a shell can be off.")
    stops = missing["stops_the_solve"]
    out.append("Nothing stops the solve." if not stops else
               f"Before a solve: {'; '.join(s['says'].rstrip('.') for s in stops[:4])}" + (f"; and {len(stops) - 4} more." if len(stops) > 4 else "."))
    return " ".join(out)
