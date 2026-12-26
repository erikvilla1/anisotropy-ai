"""The load a round repair's whole panel slides apart at (ADR-0141 amendment 13).

A slice through the repair's middle carries its load through the patch and the laminate there. It does not see the panel's
width: where a hole takes a large share of it and a thin patch gives little back, the panel beside the hole must carry what the
slice says, and in plies that lie across the load at an angle it can part along one straight line, from side to side through the
hole, at less. That load is found here by statics alone, from the strengths and the thickness the line crosses: no stress that
the plies can hold balances a greater one, however the load finds its way round the hole and whatever the bond does. It is a
bound from above, not the load at which the panel fails.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from anisotropy_engine.repair.description import Repair, RepairMaterial

from .repair_shape import SliceMesh

STEEPEST_DEG = 85.0  # from the line straight across the panel, how far a line is turned
ROUNDS = 5  # the lines and movements tried are spaced a degree or two apart, then as many again round the least found, closer each time
TRIED = 61  # angles of the line, and of the movement, in a round


@dataclass(frozen=True)
class PanelSlip:
    """The least load per unit width of panel (N/m) at which the two halves of the panel come apart along a straight line through
    the hole, and that line's angle from the load's direction, degrees, 0 to 90."""

    load: float
    line_deg: float


def ply_work(material: RepairMaterial, angle_deg: float, normal: np.ndarray, moved: np.ndarray) -> np.ndarray:
    """The most work per unit area (N/m, the movement a unit one) a ply does as its two sides move apart by `moved` across a cut whose
    normal is `normal`, both (..., 2) with the load along the first: each strength times the strain-like part of the movement it works
    on. A tape's crack along its fibres is one law of its opening and its slip, as the slice's is (`ply_damage`)."""
    s, turn = material.lamina.strengths, math.radians(angle_deg)
    fibre, across = np.array([math.cos(turn), math.sin(turn)]), np.array([-math.sin(turn), math.cos(turn)])
    nf, na, mf, ma = normal @ fibre, normal @ across, moved @ fibre, moved @ across
    along, open_, slip = nf * mf, na * ma, nf * ma + na * mf
    fibres = np.where(along > 0, s.F1t, s.F1c) * np.abs(along)
    apart = s.F2t * open_ + s.F6 * np.abs(slip) if material.woven else np.hypot(s.F2t * open_, s.F6 * slip)
    return fibres + np.where(open_ > 0, apart, s.F2c * np.abs(open_) + s.F6 * np.abs(slip))


def resin_work(shear_strength: float, normal: np.ndarray, moved: np.ndarray) -> np.ndarray:
    """The same of a pocket's resin, of von Mises's strength, in plane stress: its shear strength k on the slip, twice that on the opening."""
    opened = np.sum(normal * moved, axis=-1)
    return shear_strength * np.sqrt(np.sum(moved * moved, axis=-1) + 3 * opened**2)


def panel_slip(repair: Repair, mesh: SliceMesh) -> PanelSlip | None:
    """The load at which a round repair's panel comes apart along a straight line through its hole; None for a strip, whose slice is
    the same all across the panel, and where the panel's width is not stated. The line crosses the plies the slice's mesh has at each
    distance from the middle, and the laminate past the mesh; it leaves the panel by its two sides, so it is no steeper than the
    panel's length allows."""
    if repair.patch_shape == "strip" or repair.panel_width_m is None:
        return None
    half, lines = repair.panel_width_m / 2, mesh.r_lines_m
    height = np.diff(mesh.z_lines_m)[mesh.cell[:, 1]]
    areas: dict[int, np.ndarray] = {}  # each rectangle's height at every column of the mesh
    for region in range(len(mesh.regions)):
        inside = mesh.region == region
        areas[region] = np.bincount(mesh.cell[inside, 0], weights=height[inside], minlength=len(lines) - 1)

    def crossed(reach: np.ndarray, column: np.ndarray) -> np.ndarray:
        """The area of a rectangle, or of a stack, that half a line of length `reach` crosses."""
        return np.sum(np.clip(reach[..., None] - lines[:-1], 0, np.diff(lines)) * column, axis=-1)

    def loads(line: np.ndarray, way: np.ndarray) -> np.ndarray:
        """The load for lines turned by `line` from straight across and movements turned by `way` from the load, radians."""
        normal = np.stack([np.cos(line), np.sin(line)], axis=-1)
        moved = np.stack([np.cos(way), np.sin(way)], axis=-1)
        reach, work = half / np.cos(line), np.zeros(np.broadcast(line, way).shape)
        for region, column in areas.items():
            part = mesh.regions[region]
            if part.kind in ("adhesive", "resin"):  # a pocket's resin states no strength: it is given the adhesive's
                each = resin_work(repair.adhesive.shear_strength_pa, normal, moved)
            else:
                each = ply_work(repair.material(part.kind), part.angle_deg, normal, moved)
            work = work + crossed(reach, column) * each
        beyond = np.maximum(reach - lines[-1], 0)
        if beyond.max() > 0:
            work = work + beyond * repair.parent_material.ply_thickness_m * sum(ply_work(repair.parent_material, angle, normal, moved)
                                                                                       for angle in repair.parent_angles)
        return work / (half * np.cos(way))

    steepest = min(math.radians(STEEPEST_DEG), math.atan2(repair.panel_length_m / 2, half))
    most = math.radians(89.0)
    line_at, way_at, line_step, way_step = 0.0, 0.0, steepest, most
    best = math.inf
    for _ in range(ROUNDS):
        line = np.clip(np.linspace(line_at - line_step, line_at + line_step, TRIED), -steepest, steepest)[:, None]
        way = np.clip(np.linspace(way_at - way_step, way_at + way_step, TRIED), -most, most)[None, :]
        found = loads(line, way)
        i, j = np.unravel_index(int(np.argmin(found)), found.shape)
        if found[i, j] < best:
            best, line_at, way_at = float(found[i, j]), float(line[i, 0]), float(way[0, j])
        line_step, way_step = 3 * line_step / (TRIED // 2), 3 * way_step / (TRIED // 2)
    return PanelSlip(best, 90.0 - abs(math.degrees(line_at)))
