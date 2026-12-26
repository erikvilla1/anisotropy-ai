"""A stepped patch repair on any wall of a part, at the load the wall has there (ADR-0175, slice 6a of the general part agent).

A part mapped from its STEP file (ADR-0167), set up (`anisotropy.part-setup.v1`, ADR-0168) and solvable by the part flow (ADR-0169,
ADR-0182 amendment 4) is given a repair here: the engine's stepped patch repair (ADR-0130, ADR-0131), flush in a stepped cut or bonded on
top over a hole, cut from one wall's own layup and worked by hand at the load that wall has where the repair goes. The method:

1. The part is solved as it is set up, once, as a layup design solves its first round (`part_design`): the same ceiling on elements,
   sized for the setup's own plies, and the solve's own time.
2. The site is the point of the wall's mid-surface nearest the point the request writes (`site_on_wall`), or the place of the wall's
   lowest strength ratio in the solve. A point farther from the wall than `point_tolerance_mm` is refused, with the distance.
3. The repair's reach is the engine's (`Repair.cover_radius_m`: the cover plies' edge, or the widest cut; a strip patch's corners). It
   must lie on the wall: the nearest of the wall's edges and holes, measured on the drawn curves (`nearest_map_edge`), and of the joints
   where another wall meets it, measured on the mesh (`nearest_line`), must be at least the reach from the site; otherwise it is
   refused in words naming that line and the wall it meets.
4. The load is the largest principal in-plane running load of the wall's resultants (`part_design.resultants`) within the reach of
   the site, signed, with its direction from the wall's 0 degree direction (`principal_loads`, `load_at_site`).
5. The wall's stack, listed from side A in its own axes, is turned into the load's axes and listed from the lowest ply up, the side
   cut from on top, as the engine's repair takes it (`stack_in_load_axes`, `turned`).
6. The repair file is the engine's repair file, the repair page's own (`anisotropy_engine.repair.repair_file`, mm-MPa; written by
   `repair_file`), read back by the engine's `repair_from_dict` and worked by hand at that load, a push below zero, by its
   `repair_report` (`repair_part`).

Nothing in the answer is computed but by the engine (the repair, its lap, its elastic limit load) and by `part_solve` (the solve);
this module finds the site, the load and its direction, and turns the stack. It gives no strength: the adhesive yields before it
fails (`NOT_THE_STRENGTH`).

Units at the boundary: millimetres, newtons, megapascals, N/mm for a running load and degrees; SI inside (ADR-0002).
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from anisotropy_engine.repair import RepairError, repair_from_dict, repair_report

from .part_design import _write, resultants
from .part_setup import MATERIAL_ID
from .part_solve import (
    MM,
    PartSolveRefused,
    Solved,
    build_model,
    default_element_size,
    expected_elements,
    most_elements_for,
    narrow_floor,
    read_setup,
    setup_ready,
    size_within_ceiling,
    solve,
    surface_walls,
    too_many_elements,
    offsets_of,
)

SCHEMA = "anisotropy.part-repair.v1"
NOT_THE_STRENGTH = "Not the repair's strength: the adhesive yields before it fails."  # lib/repair.ts, NOT_THE_STRENGTH (ADR-0136)
KINDS = ("flush", "external")  # the engine's two kinds (`repair.description.REPAIR_KINDS`)
SIDES = ("side_a", "side_b")
SHAPES = ("round", "strip")  # an external patch's shapes (`repair.description.PATCH_SHAPES`)
REPAIR_KEYS = ("wall", "at", "damage_diameter_mm", "kind", "cut_from", "steps", "step_length_mm", "adhesive")
REPAIR_OPTIONAL = ("plies_per_step", "cover", "patch")
ADHESIVE_KEYS = ("shear_modulus_MPa", "thickness_mm", "shear_strength_MPa")
ADHESIVE_OPTIONAL = ("poisson", "peel_strength_MPa")
NEAREST_MM = 5.0  # a point may be this far from the wall's mid-surface, or one element when the elements are larger (`point_tolerance_mm`)
PANEL_STEP_MM = 10.0  # the repair file's panel: a square of the smallest whole 10 mm at or above twice the repair's width
UNITS = "mm-MPa"
# The most elements a repair's solve takes, for 8 plies, and fewer for thicker laminates (`part_solve.most_elements_for`): a hosted job's
# ceiling, as a layup design's (`part_design.MOST_ELEMENTS`, ADR-0173). A repair solves once, so its time is the solve's own: CalculiX
# is stopped at `part_solve.SOLVER_TIMEOUT_S`, 600 s, within the queue's 12 minutes.
MOST_ELEMENTS = 30_000


class PartRepairRefused(PartSolveRefused):
    """A repair that cannot be made or worked as asked; the message says why, in plain words."""


# ------------------------------------------------------------------------------------------------------------------------- the request

@dataclass(frozen=True)
class RepairAsked:
    """What a repair is asked for (`read_repair`), and what the wall it is on gives it: the wall's region, ply material and stack."""

    wall: str
    wall_name: str | None
    region: str
    kind: str
    cut_from: str
    at_point_mm: tuple[float, float, float] | None  # None when the site is the wall's lowest strength ratio
    damage_diameter_mm: float
    steps: int
    step_length_mm: float
    plies_per_step: int
    cover_angles: tuple[float, ...]  # flush only, in the wall's own axes, lowest first; () for none
    cover_overlap_mm: float | None
    patch_angles: tuple[float, ...] | None  # external only, in the wall's own axes, from the ply on the wall upward
    patch_overlap_mm: float | None
    patch_shape: str | None
    adhesive: dict  # the request's adhesive, as written
    material: str  # the library id of the wall's plies
    dataset: str | None
    ply_thickness_mm: float
    wall_stack: tuple[float, ...]  # the wall's plies' angles, from side A, in its own axes
    cover_radius_mm: float  # the engine's `Repair.cover_radius_m`: how far the repair reaches from its middle
    reach_mm: float  # how far the repair reaches on the wall: the cover radius; a strip patch, to its band's corners (`repair_reach_mm`)
    panel_mm: float

    @property
    def at_lowest(self) -> bool:
        return self.at_point_mm is None

    def said(self) -> dict:
        """What was read, as a request's answer states it."""
        return {"wall": self.wall, "wall_name": self.wall_name, "region": self.region, "kind": self.kind, "cut_from": self.cut_from,
                "at": {"lowest_strength_ratio": True} if self.at_lowest else {"point_mm": list(self.at_point_mm)},
                "damage_diameter_mm": self.damage_diameter_mm, "steps": self.steps, "step_length_mm": self.step_length_mm,
                "plies_per_step": self.plies_per_step, "reach_mm": _round(self.reach_mm), "width_mm": _round(2 * self.cover_radius_mm)}


def read_repair(repair, setup: dict, part_map: dict) -> RepairAsked:
    """The request's `repair`, refused in a plain sentence unless it is one, without meshing anything (the API reads it before it
    starts a job, ADR-0176):

    - `wall` (required): a wall of the part map, in a region of the setup whose plies are of one library material and one thickness,
      since the engine's repair has one parent material (ADR-0131);
    - `at` (required): `{"point_mm": [x, y, z]}` in the part's own frame, or `{"lowest_strength_ratio": true}`;
    - `damage_diameter_mm` and `step_length_mm` (required): more than 0; `steps` (required) and `plies_per_step` (1 when not stated, as
      the engine reads it): whole numbers, 1 or more;
    - `kind` (required): `flush` or `external`; `cut_from` (required): `side_a` or `side_b`, the side cut from or the patch is bonded on;
    - `cover`: flush only, optional: `{angles_degrees, overlap_mm}`, the angles in the wall's own axes, lowest first;
    - `patch`: external only, required there: `{angles_degrees, overlap_mm, shape}`, the angles in the wall's own axes from the ply on
      the wall upward, `shape` `round` or `strip`; a flush patch is the wall's own plies in the angles of those cut (the engine's);
    - `adhesive` (required): `shear_modulus_MPa`, `thickness_mm` and `shear_strength_MPa`, and optionally `poisson` and
      `peel_strength_MPa`, which pass to the repair file for the repair page's solved slice.

    The repair is then given to the engine as it would be cut along the wall's 0 degree direction, so every check of the engine's that
    does not depend on the load's direction refuses it here, in the engine's words; and one wider than the wall is refused. An optional
    key given as null is not stated, as a page's plan writes every key."""
    if not isinstance(repair, dict):
        raise PartRepairRefused("The request's repair is not an object")
    repair = {key: value for key, value in repair.items() if not (key in REPAIR_OPTIONAL and value is None)}
    for key in repair:
        if key not in REPAIR_KEYS and key not in REPAIR_OPTIONAL:
            raise PartRepairRefused(f"The repair has {_quoted(key)}, which it does not take: it takes {', '.join(REPAIR_KEYS + REPAIR_OPTIONAL)}")
    for key in REPAIR_KEYS:
        if key not in repair:
            raise PartRepairRefused(f"The repair has no {key}")
    try:
        walls = surface_walls(part_map)
    except PartSolveRefused as refused:
        raise PartRepairRefused(str(refused)) from None
    wall_id = repair["wall"]
    if not isinstance(wall_id, str) or wall_id not in walls:
        raise PartRepairRefused(f"The repair's wall {str(wall_id)[:20]} is not a wall of the part map")
    wall = walls[wall_id]
    listed = setup.get("regions") if isinstance(setup, dict) else None
    region = next((r for r in listed if isinstance(r, dict) and isinstance(r.get("walls"), list) and wall_id in r["walls"]), None) \
        if isinstance(listed, list) else None
    if region is None:
        raise PartRepairRefused(f"{_wall_words(wall)} is in no region of the setup, so it has no layup to repair")
    try:
        read_setup(part_map, setup)
    except PartSolveRefused as refused:
        raise PartRepairRefused(str(refused)) from None
    plies = region["plies"]
    if any("core" in ply for ply in plies):  # ADR-0169 amendment 14
        raise PartRepairRefused(f"Region {region['id']}, which holds {_wall_words(wall, lower=True)}, has a sandwich core layer: the "
                                "engine's repair cuts a laminate of one ply material")
    materials = {(ply["material"], ply.get("dataset")) for ply in plies}
    if len(materials) > 1:
        raise PartRepairRefused(f"Region {region['id']}, which holds {_wall_words(wall, lower=True)}, has plies of {len(materials)} materials: "
                                "the engine's repair cuts a laminate of one ply material")
    thicknesses = sorted({float(ply["thickness_mm"]) for ply in plies})
    if not math.isclose(thicknesses[0], thicknesses[-1], rel_tol=1e-9):
        raise PartRepairRefused(f"Region {region['id']}, which holds {_wall_words(wall, lower=True)}, has plies of {len(thicknesses)} "
                                "thicknesses: the engine's repair cuts a laminate of one ply thickness")
    (material, dataset), = materials
    if MATERIAL_ID.fullmatch(str(material)):
        raise PartRepairRefused(f"Region {region['id']}, which holds {_wall_words(wall, lower=True)}, is of {material}, a material the setup "
                                "states by its constants: the engine's repair cuts a laminate of a library ply material, whose strengths and "
                                "repair values it takes from the library")

    at = repair["at"]
    if not isinstance(at, dict) or len(at) != 1 or not ({"point_mm"} == set(at) or {"lowest_strength_ratio"} == set(at)):
        raise PartRepairRefused("The repair's at is {\"point_mm\": [x, y, z]} or {\"lowest_strength_ratio\": true}")
    if "point_mm" in at:
        point = at["point_mm"]
        if not isinstance(point, list) or len(point) != 3:
            raise PartRepairRefused("The repair's point_mm is three numbers, x, y and z in millimetres in the part's own frame")
        at_point = tuple(_number(v, "A coordinate of the repair's point_mm") for v in point)
    elif at["lowest_strength_ratio"] is not True:
        raise PartRepairRefused("The repair's lowest_strength_ratio is true, to put the repair where the wall's strength ratio is lowest")
    else:
        at_point = None

    damage = _positive(repair["damage_diameter_mm"], "The repair's damage_diameter_mm")
    length = _positive(repair["step_length_mm"], "The repair's step_length_mm")
    steps = _whole(repair["steps"], "The repair's steps")
    per_step = _whole(repair.get("plies_per_step", 1), "The repair's plies_per_step")
    kind = repair["kind"]
    if kind not in KINDS:
        raise PartRepairRefused("The repair's kind is flush (a stepped cut filled level) or external (a stepped patch bonded on top over a hole)")
    cut_from = repair["cut_from"]
    if cut_from not in SIDES:
        raise PartRepairRefused("The repair's cut_from is side_a or side_b: the side the steps are cut from, or the patch is bonded on")
    cover_angles, cover_overlap, patch_angles, patch_overlap, shape = (), None, None, None, None
    if kind == "flush":
        if "patch" in repair:
            raise PartRepairRefused("A flush repair's patch is the wall's own plies in the angles of those cut: it takes no patch")
        if "cover" in repair:
            cover = _table(repair["cover"], "The repair's cover", ("angles_degrees", "overlap_mm"))
            cover_angles = _angles(cover["angles_degrees"], "The repair's cover")
            cover_overlap = _positive(cover["overlap_mm"], "The cover's overlap_mm")
    else:
        if "cover" in repair:
            raise PartRepairRefused("An external patch has no cover plies: its longest plies are its first step")
        if "patch" not in repair:
            raise PartRepairRefused("An external repair needs its patch: its angles_degrees from the ply on the wall upward, its overlap_mm "
                                    "past the hole's edge and its shape, round or strip")
        patch = _table(repair["patch"], "The repair's patch", ("angles_degrees", "overlap_mm", "shape"))
        patch_angles = _angles(patch["angles_degrees"], "The repair's patch")
        patch_overlap = _positive(patch["overlap_mm"], "The patch's overlap_mm")
        shape = patch["shape"]
        if shape not in SHAPES:
            raise PartRepairRefused("The patch's shape is round, or strip: a band across the panel's width")
    adhesive = _table(repair["adhesive"], "The repair's adhesive", ADHESIVE_KEYS, ADHESIVE_OPTIONAL)
    for key in adhesive:
        _number(adhesive[key], f"The adhesive's {key}")

    stack = tuple(float(ply["angle_degrees"]) for ply in plies)
    words = {"wall": wall_id, "wall_name": wall.get("name"), "region": region["id"], "kind": kind, "cut_from": cut_from,
             "at_point_mm": at_point, "damage_diameter_mm": damage, "steps": steps, "step_length_mm": length, "plies_per_step": per_step,
             "cover_angles": cover_angles, "cover_overlap_mm": cover_overlap, "patch_angles": patch_angles, "patch_overlap_mm": patch_overlap,
             "patch_shape": shape, "adhesive": dict(adhesive), "material": material, "dataset": dataset,
             "ply_thickness_mm": thicknesses[0], "wall_stack": stack}
    # The engine's reach, from the repair cut along the wall's 0 degree direction on a panel wide enough for any repair of these sizes;
    # then the panel the reach gives, and the repair read again on it: every check of the engine's but the lap's, which needs a load.
    wide = 10 * (damage + 2 * steps * length + 2 * (cover_overlap or 0.0) + 2 * (patch_overlap or 0.0))
    trial = RepairAsked(**words, cover_radius_mm=wide / 10, reach_mm=wide / 10, panel_mm=wide)
    cover_radius = _engine_repair(repair_file(trial, 0.0))[0].cover_radius_m / MM
    panel = panel_side_mm(cover_radius)
    asked = RepairAsked(**words, cover_radius_mm=cover_radius, reach_mm=repair_reach_mm(cover_radius, panel, shape), panel_mm=panel)
    _engine_repair(repair_file(asked, 0.0))
    narrowest = float(wall["size_mm"][1])
    if 2 * asked.reach_mm > narrowest:
        raise PartRepairRefused(f"The repair reaches {_shown(asked.reach_mm)} mm from its middle, and {_wall_words(wall, lower=True)} is "
                                f"{_shown(narrowest)} mm across at its narrowest: it cannot lie on that wall")
    return asked


def panel_side_mm(cover_radius_mm: float) -> float:
    """The side of the repair file's square panel: the smallest whole `PANEL_STEP_MM` at or above twice the repair's width."""
    return PANEL_STEP_MM * math.ceil(round(4 * cover_radius_mm / PANEL_STEP_MM, 9))


def repair_reach_mm(cover_radius_mm: float, panel_mm: float, shape: str | None) -> float:
    """How far the repair reaches on the wall from its middle: the engine's cover radius; a strip patch is a band across the panel's
    whole width, so it reaches to the band's corners, half the panel's width across the load and its own radius along it."""
    return math.hypot(cover_radius_mm, panel_mm / 2) if shape == "strip" else cover_radius_mm


def _engine_repair(file: dict):
    """The engine's repair and its load (N/m) from a repair file, its refusal in plain words."""
    try:
        return repair_from_dict(file)
    except RepairError as error:
        raise PartRepairRefused(f"This repair cannot be made: {str(error).rstrip('.')}") from None


def _table(value, what: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    if not isinstance(value, dict):
        raise PartRepairRefused(f"{what} is an object of {', '.join(required + optional)}")
    value = {key: item for key, item in value.items() if not (key in optional and item is None)}
    unknown = [key for key in value if key not in required and key not in optional]
    if unknown:
        raise PartRepairRefused(f"{what} has {_quoted(unknown[0])}, which it does not take: it takes {', '.join(required + optional)}")
    missing = [key for key in required if key not in value]
    if missing:
        raise PartRepairRefused(f"{what} has no {missing[0]}")
    return value


def _angles(value, what: str) -> tuple[float, ...]:
    if not isinstance(value, list) or not value:
        raise PartRepairRefused(f"{what}'s angles_degrees is a list of ply angles in degrees, in the wall's own axes")
    angles = tuple(_number(a, f"An angle of {what[0].lower()}{what[1:]}") for a in value)
    if any(not -90 <= a <= 90 for a in angles):
        raise PartRepairRefused(f"{what}'s angles are from -90 to 90 degrees, from the region's 0 degree direction")
    return angles


def _number(value, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise PartRepairRefused(f"{what} is not a number")
    return float(value)


def _positive(value, what: str) -> float:
    number = _number(value, what)
    if number <= 0:
        raise PartRepairRefused(f"{what} is more than 0")
    return number


def _whole(value, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise PartRepairRefused(f"{what} is a whole number, 1 or more")
    return value


def _quoted(key) -> str:
    text = str(key)
    return repr(text if len(text) <= 40 else text[:40] + "...")


# --------------------------------------------------------------------------------------------------------------------------- the site

def point_tolerance_mm(element_size_mm: float) -> float:
    """How far a point written may be from the wall's mid-surface: `NEAREST_MM`, or one element when the elements are larger."""
    return max(NEAREST_MM, float(element_size_mm))


def closest_on_triangles(point: np.ndarray, a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """The point of each triangle (a, b, c), rows, nearest `point`: its projection on the triangle's plane when that lies inside the
    triangle, and otherwise the nearest point of its three sides."""
    normal = np.cross(b - a, c - a)
    area = np.einsum("ij,ij->i", normal, normal)
    on_plane = point - (np.einsum("ij,ij->i", point - a, normal) / area)[:, None] * normal
    inside = np.ones(len(a), dtype=bool)
    for p, q in ((a, b), (b, c), (c, a)):
        inside &= np.einsum("ij,ij->i", np.cross(q - p, on_plane - p), normal) >= 0
    best, nearest = np.full(len(a), np.inf), on_plane.copy()
    for p, q in ((a, b), (b, c), (c, a)):
        along = q - p
        t = np.clip(np.einsum("ij,ij->i", point - p, along) / np.einsum("ij,ij->i", along, along), 0.0, 1.0)
        found = p + t[:, None] * along
        distance = np.linalg.norm(found - point, axis=1)
        better = ~inside & (distance < best)
        best[better], nearest[better] = distance[better], found[better]
    return nearest


def site_on_wall(mesh, wall_of: np.ndarray, wall: str, point_m: np.ndarray) -> tuple[np.ndarray, float]:
    """The point of the wall's meshed mid-surface nearest `point_m` (m), and how far it is: each element's corners as two
    triangles, the element's sides being straight (`wing_model.quadratic`)."""
    corners = mesh.nodes[mesh.elements[wall_of == wall][:, :4]]
    a = np.vstack([corners[:, 0], corners[:, 0]])
    b = np.vstack([corners[:, 1], corners[:, 2]])
    c = np.vstack([corners[:, 2], corners[:, 3]])
    found = closest_on_triangles(np.asarray(point_m, dtype=float), a, b, c)
    distance = np.linalg.norm(found - point_m, axis=1)
    k = int(np.argmin(distance))
    return found[k], float(distance[k])


def lowest_ratio_site(solved: Solved, wall: str) -> tuple[np.ndarray, float]:
    """The place of the wall's lowest strength ratio in the solve, taken to the mid-surface under it (m), and the ratio."""
    faces = solved.points
    rows = np.nonzero(solved.model.wall_of[faces.element] == wall)[0]
    rows = rows[np.isfinite(faces.ratio[rows])]
    if rows.size == 0:
        raise PartRepairRefused("No ply of the wall is stressed in the solve, so it has no lowest strength ratio to put the repair at")
    k = int(rows[np.argmin(faces.ratio[rows])])
    lift = faces.height[k] + offsets_of(solved.model, solved.setup, faces.element[k:k + 1])[0]  # to the drawn surface (ADR-0169 am. 15)
    return faces.place[k] - lift * solved.model.normals[faces.element[k]], float(faces.ratio[k])


@dataclass(frozen=True)
class Line:
    """The nearest line to a site of a wall's boundary or of a joint inside it (`nearest_line`, `nearest_map_edge`): how far it is
    (m), its point nearest the site (m), what it is (`edge`, the wall's boundary; `hole`, the edge of one of its holes; `joint`, where
    another wall meets it away from its boundary), the walls that meet the wall along it, and the map's id of the edge or hole."""

    distance_m: float
    at: np.ndarray
    is_: str
    meets: tuple[str, ...]
    ident: str | None = None


def nearest_line(mesh, wall_of: np.ndarray, wall: str, site_m: np.ndarray, kinds: tuple[str, ...] = ("edge", "joint")) -> Line | None:
    """The nearest line of the wall's boundary (`edge`) or of a joint (`joint`) to the site, of the kinds asked for, from the mesh;
    None when the wall has none. The mesh is conforming along every seam (`part_solve` cuts the surfaces where they meet), so a node of
    the wall that another wall's elements hold is on a joint; and a side of the wall's elements that only one of them has is on its
    boundary. Each element side, corner, middle and corner, is two straight pieces between nodes on the line; a node shared alone, off
    any shared side, is a point of a joint. The distance is straight from the site, never more than along the wall."""
    mine = mesh.elements[wall_of == wall]
    first, second, middle = mine[:, :4].ravel(), np.roll(mine[:, :4], -1, axis=1).ravel(), mine[:, 4:].ravel()
    size = int(mesh.nodes.shape[0])
    key = np.minimum(first, second) * size + np.maximum(first, second)
    _, index, inverse, counts = np.unique(key, return_index=True, return_inverse=True, return_counts=True)
    own_nodes = np.unique(mine)
    others = mesh.elements[wall_of != wall]
    walls_of_others = np.repeat(wall_of[wall_of != wall], others.shape[1])
    flat = others.ravel()
    chosen = np.isin(flat, own_nodes)
    met: dict[int, set[str]] = {}
    for node, other in zip(flat[chosen].tolist(), walls_of_others[chosen].tolist(), strict=True):
        met.setdefault(node, set()).add(str(other))

    lines: list[tuple[int, int, str, tuple[str, ...]]] = []  # (from, to, is, meets): the two pieces of each side kept
    on_lines: set[int] = set()
    for k in index.tolist():
        a, m, b = int(first[k]), int(middle[k]), int(second[k])
        common = met.get(a, set()) & met.get(m, set()) & met.get(b, set())
        if counts[inverse[k]] == 1:
            kind = "edge"
        elif common:
            kind = "joint"
        else:
            continue
        meets = tuple(sorted(common))
        lines += [(a, m, kind, meets), (m, b, kind, meets)]
        on_lines.update((a, m, b))
    for node in sorted(set(met) - on_lines):  # a node another wall touches off any shared side
        lines.append((node, node, "joint", tuple(sorted(met[node]))))
    lines = [line for line in lines if line[2] in kinds]
    if not lines:
        return None
    start = mesh.nodes[[line[0] for line in lines]]
    end = mesh.nodes[[line[1] for line in lines]]
    along = end - start
    length = np.einsum("ij,ij->i", along, along)
    t = np.clip(np.einsum("ij,ij->i", site_m - start, along) / np.where(length > 0, length, 1.0), 0.0, 1.0)
    found = start + t[:, None] * along
    distance = np.linalg.norm(found - site_m, axis=1)
    k = int(np.argmin(distance))
    return Line(float(distance[k]), found[k], lines[k][2], lines[k][3])


def nearest_map_edge(step_path: Path, part_map: dict, wall: str, site_m: np.ndarray, leaving_out: tuple[str, ...] = ()) -> Line | None:
    """The part map's edge or hole of a wall nearest the site, by the file's own curves, exactly: the file is read again as the solve
    reads it, and each curve's point nearest the site found by the kernel. The walls it meets are the map's (an edge's `meets`; a hole
    meets none). The holes `leaving_out` names are not measured. None when the map gives the wall no edge and no hole."""
    from .wing_shape import _gmsh, _quiet

    found = next(w for w in part_map["walls"] if w["id"] == wall)
    lines = [(edge, "edge") for edge in found.get("edges", [])] + [(hole, "hole") for hole in found.get("holes", []) if hole["id"] not in leaving_out]
    if not lines:
        return None
    gmsh = _gmsh()
    owned = not gmsh.isInitialized()
    if owned:
        gmsh.initialize()
    before = gmsh.option.getString("Geometry.OCCTargetUnit")
    labels = gmsh.option.getNumber("Geometry.OCCImportLabels")
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.Verbosity", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")  # as the map and the solve read it
        gmsh.option.setNumber("Geometry.OCCImportLabels", 0)
        gmsh.model.add("part-edges")
        with _quiet():
            gmsh.model.occ.importShapes(str(step_path), highestDimOnly=False)
        gmsh.model.occ.synchronize()
        point = np.asarray(site_m, dtype=float) / MM
        best: Line | None = None
        for line, kind in lines:
            for curve in line["curves"]:
                reached = np.asarray(gmsh.model.getClosestPoint(1, curve, list(point))[0], dtype=float)
                distance = float(np.linalg.norm(reached - point)) * MM
                if best is None or distance < best.distance_m:
                    best = Line(distance, reached * MM, kind, tuple(line.get("meets", [])) if kind == "edge" else (), line["id"])
        return best
    finally:
        gmsh.option.setString("Geometry.OCCTargetUnit", before)
        gmsh.option.setNumber("Geometry.OCCImportLabels", labels)
        if owned:
            gmsh.finalize()
        else:
            try:
                gmsh.model.setCurrent("part-edges")
                gmsh.model.remove()
            except Exception:  # noqa: S110  a model that was never added
                pass


# --------------------------------------------------------------------------------------------------------------------------- the load

def wrap(angle):
    """An angle, degrees, taken to (-90, 90]: a ply's direction is the same turned half a turn."""
    return angle - 180.0 * np.ceil((np.asarray(angle, dtype=float) - 90.0) / 180.0)


def principal_loads(N: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For rows [Nx, Ny, Nxy] in a wall's own axes: the principal in-plane running load of the larger size (signed), the other one,
    across it, and the larger's direction in degrees from x, in (-90, 90], positive about the normal out of side A. With
    N1,2 = (Nx + Ny) / 2 +- sqrt(((Nx - Ny) / 2)^2 + Nxy^2), N1 lies at theta1 = atan2(2 Nxy, Nx - Ny) / 2 and N2 square to it."""
    N = np.atleast_2d(np.asarray(N, dtype=float))
    nx, ny, nxy = N[:, 0], N[:, 1], N[:, 2]
    centre, radius = (nx + ny) / 2, np.hypot((nx - ny) / 2, nxy)
    n1, n2 = centre + radius, centre - radius
    theta1 = np.degrees(0.5 * np.arctan2(2 * nxy, nx - ny))
    first = np.abs(n1) >= np.abs(n2)
    return np.where(first, n1, n2), np.where(first, n2, n1), wrap(np.where(first, theta1, theta1 + 90.0))


@dataclass(frozen=True)
class SiteLoad:
    """The load at the repair (`load_at_site`): the resultants' row it is at, the principal running load of larger size (N/m,
    signed), the one across it, its direction (degrees from the wall's 0 degree direction), and how many of the wall's points lie
    within the reach."""

    row: int
    running: float
    across: float
    direction: float
    points: int


def load_at_site(N: np.ndarray, place: np.ndarray, site_m: np.ndarray, reach_m: float) -> SiteLoad:
    """Of the rows within `reach_m` of the site (a wall's resultants and where they are, m), the one whose principal running load of
    larger size is the largest: that load, signed, the one across it and its direction (`principal_loads`)."""
    within = np.nonzero(np.linalg.norm(place - site_m, axis=1) <= reach_m)[0]
    if within.size == 0:
        raise PartRepairRefused("No point of the solve lies within the repair's reach of the site: give a smaller element size")
    big, across, direction = principal_loads(N[within])
    k = int(np.argmax(np.abs(big)))
    if big[k] == 0:
        raise PartRepairRefused("The wall has no in-plane running load within the repair's reach of the site, so there is no load to work "
                                "the repair at")
    return SiteLoad(int(within[k]), float(big[k]), float(across[k]), float(direction[k]), int(within.size))


# -------------------------------------------------------------------------------------------------------------------------- the stack

def turned(angles, theta: float, cut_from: str) -> tuple[float, ...]:
    """Angles in a wall's own axes (degrees from its 0 degree direction, positive about the normal out of side A) in the axes of a
    load at `theta` there, as the engine's repair reads them: from x, the load's direction, positive about the repair's upward normal,
    the normal out of the side cut from. Cut from side A that normal is side A's, and an angle is wrap(angle - theta); cut from side B
    it is the other way, and an angle is wrap(theta - angle)."""
    if cut_from not in SIDES:
        raise ValueError(f"cut_from is side_a or side_b, not {cut_from!r}")
    sign = 1.0 if cut_from == "side_a" else -1.0
    return tuple(round(float(wrap(sign * (a - theta))), 9) + 0.0 for a in angles)


def stack_in_load_axes(from_side_a, theta: float, cut_from: str) -> tuple[float, ...]:
    """A wall's stack, listed from side A in its own axes, as the engine's repair lists its laminate: from the lowest ply up, the
    side cut from on top (the engine cuts the top plies, or bonds the patch on top), each angle `turned` into the load's axes. Cut
    from side A the list is the setup's reversed; cut from side B it is the setup's order."""
    listed = list(from_side_a)[::-1] if cut_from == "side_a" else list(from_side_a)
    return turned(listed, theta, cut_from)


# ------------------------------------------------------------------------------------------------------------------------- the file

def repair_file(asked: RepairAsked, theta: float, load_n_per_mm: float | None = None, title: str | None = None,
                source: str | None = None) -> dict:
    """The engine's repair table (`anisotropy_engine.repair.repair_file`, mm-MPa) of a repair cut from the wall along a load at
    `theta` degrees from its 0 degree direction: the wall's library material at the setup's ply thickness, its stack in the load's axes
    (`stack_in_load_axes`), the damage, the steps, the cover or the patch turned the same way, the adhesive as written, a square panel
    (`panel_side_mm`) and, when given, the load per unit width, a push below zero."""
    parent = {"library": asked.material, **({"dataset": asked.dataset} if asked.dataset is not None else {}),
              "ply_thickness": asked.ply_thickness_mm, "layup": list(stack_in_load_axes(asked.wall_stack, theta, asked.cut_from))}
    adhesive = {"shear_modulus": asked.adhesive["shear_modulus_MPa"], "thickness": asked.adhesive["thickness_mm"],
                "shear_strength": asked.adhesive["shear_strength_MPa"]}
    if "poisson" in asked.adhesive:
        adhesive["poisson"] = asked.adhesive["poisson"]
    if "peel_strength_MPa" in asked.adhesive:
        adhesive["peel_strength"] = asked.adhesive["peel_strength_MPa"]
    file = {"units": UNITS, **({"title": title} if title else {}), **({"source": source} if source else {}), "kind": asked.kind,
            "parent": parent, "damage": {"diameter": asked.damage_diameter_mm},
            "steps": {"count": asked.steps, "length": asked.step_length_mm, "plies": asked.plies_per_step}}
    if asked.kind == "flush" and asked.cover_angles:
        file["cover"] = {"layup": list(turned(asked.cover_angles, theta, asked.cut_from)), "overlap": asked.cover_overlap_mm}
    if asked.kind == "external":
        file["patch"] = {"layup": list(turned(asked.patch_angles, theta, asked.cut_from)), "overlap": asked.patch_overlap_mm,
                         "shape": asked.patch_shape}
    file["adhesive"] = adhesive
    file["panel"] = {"length": asked.panel_mm, "width": asked.panel_mm}
    if load_n_per_mm is not None:
        file["applied"] = {"load": load_n_per_mm}
    return file


# --------------------------------------------------------------------------------------------------------------------------- the repair

def repair_part(step_path: Path | str, part_map: dict, setup: dict, repair: dict, element_size_mm: float | None = None,
                most_elements: int | None = None, on_stage: Callable[[str, str | None], None] | None = None, ccx: str | None = None) -> dict:
    """The part-repair (`anisotropy.part-repair.v1`, see the module and ADR-0175) of a repair on one wall of a part under its setup.

    `element_size_mm` is the request's; without it, the solve's rule, made larger when a ceiling of `most_elements` (stated for 8 plies,
    lowered for the setup's thicker laminates, `part_solve.most_elements_for`) would refuse it, as a layup design's first solve is
    sized. `on_stage` is told each stage (`check`, `mesh`, `solve`, `site`, `repair`) as it begins, and within the solve its own steps.
    Raises `PartRepairRefused` (a `part_solve.PartSolveRefused`) in a plain sentence for a repair that cannot be made or worked."""
    began = time.monotonic()
    tell = on_stage or (lambda _stage, _step: None)
    tell("check", None)
    surface_walls(part_map)
    start_check = setup_ready(part_map, setup)
    asked = read_repair(repair, setup, part_map)
    stated = read_setup(part_map, setup)
    if element_size_mm is not None and (isinstance(element_size_mm, bool) or not isinstance(element_size_mm, (int, float))
                                        or not math.isfinite(element_size_mm) or element_size_mm <= 0):
        raise PartRepairRefused("The element size must be a positive number of millimetres")

    size_rule, across = None, None
    if most_elements is not None:
        plies_of = {wall: len(region.plies) for region in stated.regions for wall in region.walls}
        plies = [plies_of[wall["id"]] for wall in part_map["walls"]]
        most = most_elements_for(most_elements, plies, [float(wall["area_mm2"]) for wall in part_map["walls"]])
        lowered = plies if most < most_elements else None
        if element_size_mm is None:
            element_size_mm, size_rule = size_within_ceiling(part_map, most, lowered)
        expected = expected_elements(part_map, element_size_mm)
        if expected > most:
            raise too_many_elements(expected, most, element_size_mm, about=True, plies=lowered)
        across = narrow_floor(part_map, element_size_mm, most - expected)  # our shell's rows across narrow walls (ADR-0182 amendment 9)
    elif element_size_mm is None:
        element_size_mm, size_rule = default_element_size(part_map)
    tell("mesh", None)
    model = build_model(Path(step_path), part_map, stated, float(element_size_mm), size_rule, across=across)
    tell("solve", None)
    solved = solve(step_path, part_map, setup, most_elements=most_elements, model=model, ccx=ccx, on_stage=lambda step: tell("solve", step))

    tell("site", None)
    wall = next(w for w in part_map["walls"] if w["id"] == asked.wall)
    mesh, wall_of = model.mesh, model.wall_of
    tolerance = point_tolerance_mm(model.element_size_mm)
    lowest_ratio = None
    if asked.at_lowest:
        site, lowest_ratio = lowest_ratio_site(solved, asked.wall)
        off_by = None
    else:
        site, off_by = site_on_wall(mesh, wall_of, asked.wall, np.asarray(asked.at_point_mm) * MM)
        if off_by / MM > tolerance:
            raise PartRepairRefused(f"The point {_point_words(np.asarray(asked.at_point_mm))} is {_shown(off_by / MM)} mm from "
                                    f"{_wall_words(wall, lower=True)}'s mid-surface, more than the {_shown(tolerance)} mm a site may be off "
                                    f"it: its nearest point there is {_point_words(site / MM)}")
    # The wall's boundary exactly, by the file's curves (by the mesh when the map lists no edge), and its joints by the mesh.
    boundary = nearest_map_edge(Path(step_path), part_map, asked.wall, site) or nearest_line(mesh, wall_of, asked.wall, site, ("edge",))
    joint = nearest_line(mesh, wall_of, asked.wall, site, ("joint",))
    line = min((found for found in (boundary, joint) if found is not None), key=lambda found: found.distance_m)
    names = {w["id"]: w for w in part_map["walls"]}
    if line.distance_m / MM < asked.reach_mm:
        raise PartRepairRefused(_does_not_fit(wall, line, names, site, asked))

    loads = resultants(solved)
    rows = np.nonzero(wall_of[loads.element] == asked.wall)[0]
    found = load_at_site(loads.N[rows], loads.place[rows], site, asked.reach_mm * MM)
    row = int(rows[found.row])
    running = found.running / 1e3  # N/mm
    direction = _round(found.direction)
    sense = "tension" if running > 0 else "compression"

    tell("repair", None)
    title = f"{wall.get('name') or wall['id']} repair, cut from a part's wall"
    # the repair page shows the file's source to the engineer (`components/workspace/repair-report.tsx`): no solver's name in it
    source = (f"Cut from wall {wall['id']}{_named(wall)} of a part solved as it is set up: the wall's own layup in region "
              f"{asked.region}, turned into the axes of its largest principal in-plane running load within {_shown(asked.reach_mm)} mm of the "
              f"site, {_shown(running)} N/mm at {_shown(direction)} degrees from the wall's 0 degree direction ({sense}). The adhesive's values are the request's.")
    file = repair_file(asked, direction, _round(running), title, source)  # a push keeps its sign: a run that follows a pull alone refuses it
    engine_repair, load_si = _engine_repair(file)
    try:
        report = repair_report(engine_repair, UNITS, load_si)
    except RepairError as error:
        raise PartRepairRefused(f"This repair cannot be worked by hand: {str(error).rstrip('.')}") from None
    answer = report["lap"]["answer"]
    limit = float(answer["elastic_limit_load"])
    peak = answer["peak_shear"]
    step_name = report["lap"]["steps"][peak["step"] - 1]["name"]
    at_words = f"the {'outer' if peak['end'] == 'start' else 'inner'} end of {_in_sentence(step_name)}"
    elastic = bool(abs(running) < limit)
    called = _wall_words(wall, lower=True, possessive=True)
    says = (f"The adhesive {'stays elastic' if elastic else 'is past its elastic limit'} at {called} load at the repair: {_shown(abs(running))} "
            f"N/mm of {sense} there, and its elastic limit load is {_shown(limit)} N/mm.")
    basis = [f"The part was solved once as it is set up, without the repair in it. The load at the repair is the largest principal "
             f"in-plane running load of {_wall_words(wall, lower=True)} within {_shown(asked.reach_mm)} mm of the site, from "
             f"{found.points} points of the solve, at {_shown(direction)} degrees from its 0 degree direction"
             + (", the site being the place of its lowest strength ratio in the solve" if asked.at_lowest else "") + ".",
             "The repair is cut from the wall's own layup, turned into that load's axes, and worked by hand along it at the load's size: "
             "the engine's stepped lap, shear lag, elastic.",
             f"The load across it ({_shown(found.across / 1e3)} N/mm) and the wall's bending there are not in the repair's slice, and the wall "
             "is taken flat at the repair."]
    if sense == "compression":
        basis.append("The load is compressive: the elastic stepped lap gives a shear of the same size for a load of either sign, and the "
                     "wall's buckling at the repair is not checked.")
    shape = asked.patch_shape if asked.kind == "external" else None
    return {
        "schema": SCHEMA,
        "state": "checked",
        "says": says,
        "elastic": elastic,
        "wall": {"id": wall["id"], "name": wall.get("name"), "region": asked.region},
        "site": {"asked_mm": None if asked.at_lowest else list(asked.at_point_mm), "lowest_strength_ratio": asked.at_lowest,
                 "strength_ratio": None if lowest_ratio is None else _round(lowest_ratio), "at_mm": _mm(site),
                 "off_by_mm": None if off_by is None else _round(off_by / MM), "within_mm": tolerance,
                 "edge_mm": _round(line.distance_m / MM), "edge": _line_words(line, names)},
        "load": {"running_N_per_mm": _round(running), "sense": sense, "direction_degrees": direction, "at_mm": _mm(loads.place[row]),
                 "across_N_per_mm": _round(found.across / 1e3), "N_N_per_mm": [_round(v / 1e3) for v in loads.N[row]],
                 "M_N": [_round(v) for v in loads.M[row]], "points": found.points, "reach_mm": _round(asked.reach_mm)},
        "repair": {"kind": asked.kind, "cut_from": asked.cut_from, "damage_diameter_mm": asked.damage_diameter_mm, "steps": asked.steps,
                   "step_length_mm": asked.step_length_mm, "plies_per_step": asked.plies_per_step, "patch_shape": shape,
                   "width_mm": _round(2 * asked.cover_radius_mm), "reach_mm": _round(asked.reach_mm), "panel_mm": asked.panel_mm,
                   "wall_stack_degrees": list(asked.wall_stack), "stack_in_load_axes_degrees": list(engine_repair.parent_angles),
                   "patch_in_load_axes_degrees": list(engine_repair.patch_angles),
                   "cover_in_load_axes_degrees": list(engine_repair.cover_angles)},
        "repair_file": file,
        "hand": {"largest_shear_MPa": _round(abs(float(peak["value"]))), "at": at_words, "elastic_limit_load_N_per_mm": _round(limit),
                 "report": report},
        "basis": " ".join(basis),
        "not_the_strength": NOT_THE_STRENGTH,
        "setup": setup,
        "setup_check": start_check["state"],
        "part_result": solved.answer,
        "seconds": round(time.monotonic() - began, 1),
    }


def _does_not_fit(wall: dict, line: Line, names: dict, site: np.ndarray, asked: RepairAsked) -> str:
    """Why a repair does not lie on its wall, in a plain sentence."""
    met = _met_words(line.meets, names)
    if line.is_ == "hole":
        what = f"the edge of its hole {line.ident}"
    elif line.is_ == "edge":
        what = f"its edge{f' {line.ident}' if line.ident else ''}" + (f", where it meets {met}," if met else ", which meets no other wall,")
    else:
        what = f"the line where {met} {'joins' if len(line.meets) == 1 else 'join'} it"
    return (f"The repair does not fit on {_wall_words(wall, lower=True)} there: {what} is {_shown(line.distance_m / MM)} mm from the site at "
            f"{_point_words(site / MM)}, and the repair reaches {_shown(asked.reach_mm)} mm from its middle. A repair must lie on its wall, "
            "clear of its edges and of every wall joined to it, and one across a joint is not one this check makes: choose a site at least "
            f"{_shown(asked.reach_mm)} mm from them, or a smaller repair")


def _line_words(line: Line, names: dict) -> dict:
    """The nearest line, as the answer states it: `is` `edge`, `hole` (the edge of one of the wall's holes) or `joint`; the map's id of
    the edge or hole (null for a joint); the walls met there, by id and by name; and its point nearest the site."""
    return {"is": line.is_, "edge": line.ident, "meets": list(line.meets), "names": [names[w].get("name") for w in line.meets],
            "at_mm": _mm(line.at)}


def _met_words(meets: tuple[str, ...], names: dict) -> str:
    said = [_wall_words(names[w], lower=True) for w in meets]
    if len(said) <= 1:
        return "".join(said)
    return ", ".join(said[:-1]) + " and " + said[-1]


def _wall_words(wall: dict, lower: bool = False, possessive: bool = False, the: bool = True) -> str:
    """A wall as a sentence names it: "the lower skin (W2)", or "wall W2" when the file gives it no name."""
    name = wall.get("name")
    if not name:
        words = f"wall {wall['id']}"
        return (words[0].upper() + words[1:] if not lower else words) + ("'s" if possessive else "")
    shown = name[0].lower() + name[1:] if len(name) > 1 and name[1:2].islower() else name
    words = f"{'the ' if the else ''}{shown}"
    words = words[0].upper() + words[1:] if not lower else words
    return f"{words}'s" if possessive else f"{words} ({wall['id']})"


def _named(wall: dict) -> str:
    return f" ({wall['name']})" if wall.get("name") else ""


def _in_sentence(name: str) -> str:
    """A step of the engine's lap in a sentence, as the repair page words it (`inSentence`, lib/repair.ts)."""
    if name.startswith("The "):
        return name[0].lower() + name[1:]
    return f"the {name[0].lower()}{name[1:]}"


def _shown(value: float) -> str:
    """A number to four significant figures, as written: no exponent, no trailing zeros."""
    text = np.format_float_positional(float(f"{float(value):.4g}"), trim="-")
    return "0" if text == "-0" else text


def _point_words(point_mm: np.ndarray) -> str:
    return "(" + ", ".join(np.format_float_positional(round(float(v), 1) + 0.0, trim="-") for v in point_mm) + ") mm"


def _round(value: float) -> float:
    return float(f"{float(value):.6g}") + 0.0


def _mm(point: np.ndarray) -> list[float]:
    return [round(float(v) / MM, 6) + 0.0 for v in point]


# ------------------------------------------------------------------------------------------------------------------------- the job

STAGES = ("check", "mesh", "solve", "site", "repair")
REPORT = "part-repair.json"
OUTPUT_KEY = "part_repair"


def read_request(path: Path) -> tuple[Path, dict, dict, object, object]:
    """The request's STEP file, part map, setup, repair and element size (None when it names none), as a layup design reads its own
    (`part_design.read_request`): refused, in a plain sentence, when the request is not JSON or lacks one of the four, or names its STEP
    file by anything but its name in the request's own folder, or that file is not there. The rest is the repair's to judge."""
    import json

    try:
        request = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise PartRepairRefused("The request is not a JSON file") from None
    if not isinstance(request, dict) or not {"step", "part_map", "setup", "repair"} <= set(request) or not isinstance(request["step"], str):
        raise PartRepairRefused("The request names the STEP file (step), its part map (part_map), the setup (setup) and the repair (repair)")
    if Path(request["step"]).name != request["step"] or request["step"] in ("", ".", ".."):
        raise PartRepairRefused("The request names its STEP file by the file's name alone, in the request's own folder")
    step = path.parent / request["step"]
    if not step.is_file():
        raise PartRepairRefused("The request's STEP file is not there")
    return step, request["part_map"], request["setup"], request["repair"], request.get("element_size_mm")


def main(argv: list[str] | None = None) -> int:
    """`python -m anisotropy_fea.part_repair request.json --out DIR --result outcome.json --progress progress.json [--most N]`: a repair on
    a part's wall as a job, as a part's solve and its layup design run (`part_job`, ADR-0170; `part_design`, ADR-0173). The request is
    {step, part_map, setup, repair, element_size_mm?}, the STEP file named by its name in the request's own folder. DIR/part-repair.json
    is the answer; the progress is written after every stage (`STAGES`, the stage running and the solve's own step within it) and the
    outcome at the end: `done` with the file, `refused` with the repair's or the solve's own sentence (a repair that does not fit on its
    wall is refused), or `stopped` when this machine could not run it, in words that name no folder."""
    import argparse
    import traceback

    from .calculix import CalculixError
    from .wing_shape import ShapeError

    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.part_repair",
                                     description="Work a repair on a wall of a part at the load the wall has there, as a job (ADR-0175).")
    parser.add_argument("request", type=Path, help="request.json: {step, part_map, setup, repair, element_size_mm?}, the STEP file beside it")
    parser.add_argument("--out", type=Path, required=True, help="folder for part-repair.json")
    parser.add_argument("--result", type=Path, required=True, help="the outcome, written at the end")
    parser.add_argument("--progress", type=Path, required=True, help="the stage, rewritten after every step")
    parser.add_argument("--most", type=int, default=MOST_ELEMENTS,
                        help=f"the most elements the solve takes, fewer past 8 plies (default {MOST_ELEMENTS:,})")
    args = parser.parse_args(argv)
    began = time.monotonic()
    done: list[str] = []
    timings: dict[str, float] = {}
    clock: dict = {"stage": None, "at": began, "step": None}

    def progress(stage: str | None, step: str | None = None) -> None:
        now = time.monotonic()
        if stage != clock["stage"]:
            if clock["stage"] is not None:
                done.append(clock["stage"])
                timings[f"{clock['stage']}_s"] = round(now - clock["at"], 1)
            clock.update(stage=stage, at=now)
        clock["step"] = step
        _write(args.progress, {"stage": stage, "step": step, "done": list(done), "stages": list(STAGES), "outputs": {}, "coupon": None,
                               "attempt": None, "timings": dict(timings)})

    def end(status: str, message: str, outputs: dict | None = None, summary: dict | None = None) -> int:
        progress(None)
        _write(args.result, {"status": status, "message": message, "result": message if status == "done" else None, "coupon": None,
                             "attempt": None, "outputs": outputs or {}, "documents": None, "seconds": round(time.monotonic() - began, 1),
                             "summary": summary})
        print(f"{status}: {message}", flush=True)
        return 0 if status == "done" else 2

    progress(None)
    try:
        step, part_map, setup, repair, size = read_request(args.request)
        answer = repair_part(step, part_map, setup, repair, size, most_elements=args.most, on_stage=progress)
    except PartSolveRefused as error:  # the repair's or the solve's own sentence: what the request, the setup or the part does not allow
        return end("refused", str(error))
    except CalculixError as error:
        print(f"CalculiX could not be run: {error}", flush=True)
        return end("stopped", "The part could not be solved here: CalculiX is not installed where this job ran")
    except ShapeError as error:
        print(f"Gmsh could not be run: {error}", flush=True)
        return end("stopped", "The part could not be meshed here: Gmsh is not installed where this job ran")
    except Exception as error:  # a fault of ours or the machine's: the cause goes to the console, the outcome names no folder
        traceback.print_exc()
        return end("stopped", f"The repair could not be worked: it stopped on a fault of its own ({type(error).__name__})")
    report = args.out / REPORT
    _write(report, answer)
    mesh = answer["part_result"]["mesh"]
    summary = {"state": answer["state"], "elastic": answer["elastic"], "elements": mesh["elements"], "element_size_mm": mesh["element_size_mm"],
               "seconds": answer["seconds"]}
    return end("done", answer["says"], {OUTPUT_KEY: str(report.resolve())}, summary)


if __name__ == "__main__":
    raise SystemExit(main())
