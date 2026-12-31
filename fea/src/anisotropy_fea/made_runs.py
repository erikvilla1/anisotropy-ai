"""Solves of our own library parts made in number, each kept as one row of data (ADR-0252).

`plan` writes one run down from its number alone: a design of the library with its sizes changed at random, a ply material of the
engine's library, a layup, and a way to hold and load the part. `make` draws it, reads it back, solves it on two meshes and answers
one record (`SCHEMA`), and `main` makes many at once, a record a line. Nothing here asks a language model, and nothing here computes a
result: the part's reader, our shell and the engine do, as for any part.

What a record may say:

- A run is `solved` or `refused`; a refused one keeps the reason and no result. Neither is left out.
- The finer mesh has elements `RATIO` times smaller, and as many times more round each hole and across each narrow wall. The movement
  is `settled` where the two differ by at most `SETTLED`; the finer mesh's value is the one kept.
- `strength_ratio` is the whole part's, and only a straight pull has one: its stress is even (`even`) on both meshes. Any other part's
  lowest ratio may lie at a held edge, a joint or a corner, where a shell's stress has no settled value and two meshes that agree do not
  show it. `strength_why` says why there is none.
- `strength_away_ratio` is the lowest ratio away from all of those (`read_away`), and never the part's strength. It is kept where it does
  not change with how far away is (`AWAY`, `FARTHER`), three meshes agree within `SETTLED` one after the other (`on_a_third_mesh`), and no check of the finer answer leaves a
  wall's ratio untrusted (`untrusted`); else `strength_away_why` says why. The finer answer of a part with holes is the end of the
  solver's own study of the rings round them (`part_hole_study.settle`): one read too early reads the strength high. That study follows
  one value, the lowest of the walls with holes (`at_holes_ratio`), so a ratio away from the peaks that lies above it is not kept: it may
  be another hole's rim, which no study settled.
- A part too thick for a shell keeps no result and says so: one that bends too much by shear through its thickness (`SHEAR_MOST`), or a
  wall curved too tightly for its thickness (`RADIUS_OVER_THICKNESS`). `shear_share` is the first of these, where the part bends.
- The stress is even where the lowest ratio read anywhere is within `EVEN` of the lowest read farther than the solver's own reach from
  every place it calls singular (`part_solve.singular_places`), on both meshes. A straight part pulled with its ends free to narrow has
  no peak at its held edge, but the solver marks every value there as unknown by where it lies.
- `small_movement` says whether a linear answer still holds (`small`); where it does not, the movement kept is the linear one, which can be
  far too large, and no ratio is kept. A ratio scales a linear answer up to its own load: `small_at_strength` says whether the movement
  would still be small there.
- `buckling_not_checked` is true where a wall is pushed: the part may buckle before the load its strength ratio speaks of.
- `by_hand` is laminate theory's answer for a straight part that is only pulled, for comparison; None for every other run.

The ways (`WAYS`) take a part map and no design's name: which edges are an end, what is held and what is pushed come from where the
edges lie. A way that a part cannot take is not offered for it."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

SCHEMA = "anisotropy.made-run.v1"
MADE_BY = "made_runs"
DESIGNS = Path(__file__).resolve().parents[3] / "library" / "designs"
# Every design of ours that is one part; the bonded joints wait for a rule of their own.
PARTS = ("angle-bracket", "box-spar", "c-channel", "flat-wing-rib", "hat-stringer", "i-beam", "l-shaped-plate", "lightened-plate",
         "t-stiffener", "tube-spar", "wing-rib-box-spar", "wing-rib-spar-caps", "z-stiffener")
# Unidirectional tapes of the library with a complete set of strengths, and a common cured ply thickness for each kind of tape, mm.
MATERIALS = ("im7-8552", "as4-8552", "as4-3501", "t700gc-tc1225", "t1100g-3960", "hts40-mtm45-1")
PLY_MM = (0.125, 0.14, 0.183)
LAYUPS = {"cross-ply": (0, 90), "quasi-isotropic": (0, 45, -45, 90), "mostly 0": (0, 0, 45, -45, 0, 90), "angle-ply": (45, -45),
          "shallow angle-ply": (30, -30), "mostly 45": (45, -45, 0, 45, -45, 90)}
HALF_PLIES = (4, 6, 8, 12)  # the plies of half a stack, the other half its mirror: the nearest whole repeats of the layup are laid
SIZE_RANGE = (0.85, 1.20)  # what each length is multiplied by
RATIO = 1.5
SETTLED = 0.03
DIGITS = 6  # significant digits kept of what this module works out itself; the last ones a solve gives differ from one process to the next
# A hole is clamped round its edge only where it is this many times as wide as its wall is thick. What bends a wall round a narrower one
# is mostly shear through its thickness, which a shell only estimates: beside the same plates with every ply solid, our shell moved
# 0.6 % less at 10 times, 2.2 % less at 5 and 6 % less at 3, and CalculiX's 2.2, 7 and 14 to 15 % less (ADR-0252).
HOLE_OVER_THICKNESS = 10.0
# A part too thick for a shell keeps no result. One is a part whose shear through the thickness stores more than this share of what its
# bending does: CalculiX's shell, stiffer that way, moved up to 2.1 % less than ours below it and 3.2 % less at 0.23, and a plate with
# every ply solid moved 0.6 % more than ours at 0.08, 2.2 % more at 0.25 and 6 % more at 0.57. The other is a wall curved to a radius
# under this many times its thickness, a rule of thumb: at 3.2 the bricks CalculiX makes of its shells turned inside out (ADR-0252).
SHEAR_MOST = 0.15
RADIUS_OVER_THICKNESS = 5.0
# Beside a held or loaded edge, a joint of walls or an inward corner, sharp or rounded, a shell's stress has no finite value, or one that depends on how the hold is
# modelled, and it reaches the lowest ratio one mesh late: a hat's read 78.1 and 77.9 on two meshes and 67.5 on a third, at its clamp. So
# the lowest ratio is read farther than `AWAY` wall thicknesses from every such place, and kept where the lowest farther than `FARTHER`
# agrees within `EVEN`: one that does not is still riding on the peak.
AWAY, FARTHER = 3.0, 6.0
INWARD_DEGREES = (210.0, 330.0)  # what a wall's elements turn through about a node of its edge where the outline has an inward corner
THIRD_MOST = 30_000  # the most elements of the third mesh, the ceiling the study of holes keeps too (`part_hole_study.STUDY_MOST`)
SAME_VALUE = 1e-4  # two readings of one value, each rounded its own way
EVEN = 0.01
SMALL = 0.02  # a movement past this share of the part's longest size is outside the small-movement solve
HELD_APART = ("pressed", "held at its holes")  # the ways that hold a part in two places or all round: it stiffens as it stretches between them
COARSE_MOST = 3000  # about the most elements of the first mesh; the second's are about RATIO squared times as many
NEAR_END = 1e-2  # an edge's centre within this share of the part's length of its end lies at the end
LEAST_END = 0.2  # an end's edges are together at least this share of the part's width
AXES = "xyz"
STRAIGHT_PULL_EVERY = 3  # of a straight part's runs, one in this many is a pull, which a hand formula already answers


class NotOffered(ValueError):
    """The way cannot be put on this part."""


# ------------------------------------------------------------------------------------------------------------------ where things lie


def free_edges(part_map: dict) -> list[dict]:
    """Every edge that meets no other wall, with its wall, centre and length."""
    return [{"wall": w["id"], "edge": e["id"], "at": np.array(e["centre_mm"], float), "length": float(e["length_mm"])}
            for w in part_map["walls"] for e in w["edges"] if e.get("centre_mm") and not e.get("meets")]


def ends(part_map: dict) -> tuple[int, list[dict], list[dict], float]:
    """The axis the part is longest along, the free edges at its low end and at its high end, and the length between, mm. A part whose
    outline only comes to a point there, or whose side merely curves round, has no such end and is `NotOffered`."""
    boxes = np.array([body["box_mm"] for body in part_map["bodies"]], float)
    low, high = boxes[:, 0].min(axis=0), boxes[:, 1].max(axis=0)
    axis = int(np.argmax(high - low))
    length = float(high[axis] - low[axis])
    across = float(np.delete(high - low, axis).max())
    edges = free_edges(part_map)
    first = [e for e in edges if e["at"][axis] < low[axis] + NEAR_END * length]
    last = [e for e in edges if e["at"][axis] > high[axis] - NEAR_END * length]
    if any(sum(e["length"] for e in end) < LEAST_END * across for end in (first, last)):
        raise NotOffered("the part has no two ends")
    return axis, first, last, length


def straight(part_map: dict) -> bool:
    """Whether every wall is a flat rectangle with no hole that runs from one end of the part to the other: what a pull stretches
    evenly, so that laminate theory alone answers it."""
    try:
        axis, low, high, length = ends(part_map)
    except NotOffered:
        return False
    for wall in part_map["walls"]:
        sizes = wall.get("size_mm") or []
        if (wall.get("shape") or {}).get("is") != "flat" or wall.get("holes") or len(wall["edges"]) != 4 or len(sizes) != 2:
            return False
        if not math.isclose(float(wall["area_mm2"]), sizes[0] * sizes[1], rel_tol=1e-6):
            return False
        if not any(e["wall"] == wall["id"] for e in low) or not any(e["wall"] == wall["id"] for e in high):
            return False
        if not any(math.isclose(size, length, rel_tol=1e-6) for size in sizes):
            return False
    return True


def on(edges: list[dict]) -> list[dict]:
    return [{"wall": e["wall"], "edge": e["edge"]} for e in edges]


def normal_of(part_map: dict, wall: str) -> np.ndarray:
    found = next(w for w in part_map["walls"] if w["id"] == wall)
    return np.array(found.get("normal") or (0.0, 0.0, 0.0), float)


def zero_degrees(wall: dict, axis: int) -> list[float]:
    """The 0 degree direction of a wall's plies: the part's long axis, or the next axis on a wall that stands across it."""
    normal = wall.get("normal")
    if normal is not None and abs(float(normal[axis])) > 0.99:
        axis = (axis + 1) % 3
    return [1.0 if i == axis else 0.0 for i in range(3)]


# --------------------------------------------------------------------------------------------------------------------------- the ways


def pulled(part_map: dict, rng: random.Random, thick_mm: float = 0.0) -> tuple[list[dict], list[dict], dict]:
    """One end held along the pull alone and the other pulled along it, so both are free to narrow. What stops the part from sliding
    or turning is held along one edge of the held end for each of the other two directions, an edge whose wall stands across that
    direction, so nothing holds an edge's own width."""
    axis, low, high, _ = ends(part_map)
    supports, taken = [], {}
    for other in (i for i in range(3) if i != axis):
        across = [e for e in low if abs(normal_of(part_map, e["wall"])[other]) > 0.99]
        if not across:  # a flat plate is held across its own plane by a free edge along the pull's middle
            middle = 0.5 * (low[0]["at"][axis] + high[0]["at"][axis])
            reach = 1e-3 * abs(high[0]["at"][axis] - low[0]["at"][axis])
            named = {(e["wall"], e["edge"]) for e in low + high}
            across = [e for e in free_edges(part_map) if (e["wall"], e["edge"]) not in named and abs(e["at"][axis] - middle) < reach]
        if not across:
            raise NotOffered(f"no edge holds the part along {AXES[other]} and leaves its end free to narrow")
        taken.setdefault((across[0]["wall"], across[0]["edge"]), []).append(AXES[other])
    ends_held = {(e["wall"], e["edge"]) for e in low}
    alone = [pair for pair in ends_held if pair not in taken]
    if alone:
        supports.append({"on": [{"wall": w, "edge": e} for w, e in sorted(alone)], "holds": "held", "freedoms": [AXES[axis]]})
    for pair, freedoms in taken.items():
        supports.append({"on": [{"wall": pair[0], "edge": pair[1]}], "holds": "held",
                         "freedoms": sorted(freedoms + ([AXES[axis]] if pair in ends_held else []))})
    force = rng.uniform(20.0, 200.0) * sum(e["length"] for e in high)  # N per mm of edge
    return supports, [{"is": "edge force", "on": on(high), "force_N": along(axis, force)}], {}


def along(axis: int, value: float) -> list[float]:
    return [round(value, 3) if i == axis else 0.0 for i in range(3)]


def bent(part_map: dict, rng: random.Random, thick_mm: float = 0.0) -> tuple[list[dict], list[dict], dict]:
    """One end clamped, the other pushed across the part's length."""
    axis, low, high, length = ends(part_map)
    other = rng.choice([i for i in range(3) if i != axis])
    force = rng.choice((-1, 1)) * rng.uniform(0.05, 0.5) * sum(e["length"] for e in high) * min(1.0, 200.0 / length)
    return [{"on": on(low), "holds": "clamped"}], [{"is": "edge force", "on": on(high), "force_N": along(other, force)}], {}


def pressed(part_map: dict, rng: random.Random, thick_mm: float = 0.0) -> tuple[list[dict], list[dict], dict]:
    """The largest wall under an even pressure: a part of one flat wall held round its outside, any other part at both ends."""
    walls = part_map["walls"]
    wall = max(walls, key=lambda w: float(w["area_mm2"]))
    if (wall.get("shape") or {}).get("is") != "flat":
        raise NotOffered("the part's largest wall is not flat")
    alone = len(walls) == 1
    supports = [{"on": on(free_edges(part_map) if alone else [e for end in ends(part_map)[1:3] for e in end]),
                 "holds": rng.choice(("simply supported", "clamped")) if alone else "clamped"}]
    return supports, [{"is": "pressure", "on": [wall["id"]], "pressure_kPa": round(rng.uniform(1.0, 20.0), 3),
                       "pushes_on": rng.choice(("side_a", "side_b"))}], {}


def held_at_holes(part_map: dict, rng: random.Random, thick_mm: float = 0.0) -> tuple[list[dict], list[dict], dict]:
    """The first and the last round hole clamped round their edges, as bolts or spars hold them, and the longest free edge pushed: a
    bracket's far flange, a rib's upper side. A hole of several curves is left out: the solver cannot hold one whole yet; so is one too narrow for the wall's
    thickness (`HOLE_OVER_THICKNESS`)."""
    holes = [(w["id"], h) for w in part_map["walls"] for h in w.get("holes") or []
             if h.get("is") == "round" and h["diameter_mm"] >= HOLE_OVER_THICKNESS * thick_mm]
    if len(holes) < 2:
        raise NotOffered("the part has no two round holes wide enough for its thickness")
    at = np.array([h["centre_mm"] for _, h in holes], float)
    line = at[:, int(np.argmax(np.ptp(at, axis=0)))]
    first, last = int(np.argmin(line)), int(np.argmax(line))
    edges = sorted(free_edges(part_map), key=lambda e: (-round(e["length"], 3), e["wall"], e["edge"]))
    held_walls = {holes[first][0], holes[last][0]}
    far = [e for e in edges if e["wall"] not in held_walls] or edges
    pushed = far[0]
    direction = rng.choice([i for i in range(3) if i != int(np.argmax(np.ptp(at, axis=0)))])
    in_plane = abs(normal_of(part_map, pushed["wall"])[direction]) < 0.01
    force = rng.choice((-1, 1)) * pushed["length"] * (rng.uniform(1.0, 10.0) if in_plane else rng.uniform(0.02, 0.2))
    pieces = [{"id": f"C{n}", "wall": holes[i][0], "hole": holes[i][1]["id"]} for n, i in enumerate((first, last), start=1)]
    supports = [{"on": [{"piece": piece["id"]} for piece in pieces], "holds": "clamped"}]
    return supports, [{"is": "edge force", "on": on([pushed]), "force_N": along(direction, force)}], {"pieces": pieces}


WAYS = {"pulled": pulled, "bent by its end": bent, "pressed": pressed, "held at its holes": held_at_holes}


def ways_for(part_map: dict, thick_mm: float = 0.0) -> list[str]:
    """The ways this part can take, its walls `thick_mm` thick."""
    found = []
    for name, way in WAYS.items():
        try:
            way(part_map, random.Random(0), thick_mm)
        except NotOffered:
            continue
        found.append(name)
    return found


# -------------------------------------------------------------------------------------------------------------------------- one run


def design(name: str) -> dict:
    return json.loads((DESIGNS / f"{name}.json").read_text(encoding="utf-8"))


def plan(seed: int, number: int) -> dict:
    """The run's part, sizes, material and layup, from its seed and number alone. The first run of each design keeps its own sizes."""
    rng = random.Random(f"{seed}:{number}")
    name, turn = PARTS[number % len(PARTS)], number // len(PARTS)
    described = design(name)
    sizes = {s["name"]: s["value"] for s in described["sizes"]}
    changed = {} if turn == 0 else {s["name"]: round(s["value"] * rng.uniform(*SIZE_RANGE), 2) for s in described["sizes"] if s.get("unit") == "mm"}
    layup = rng.choice(sorted(LAYUPS))
    half = list(LAYUPS[layup]) * max(1, round(rng.choice(HALF_PLIES) / len(LAYUPS[layup])))
    material, ply_mm = rng.choice(MATERIALS), rng.choice(PLY_MM)
    return {"seed": seed, "number": number, "turn": turn, "design": name, "sizes": {**sizes, **changed}, "changed": changed, "layup": layup,
            "plies": [{"material": material, "angle_degrees": a, "thickness_mm": ply_mm} for a in half + half[::-1]]}


def draw(planned: dict, step_path: Path) -> dict:
    """The planned part drawn at `step_path`; its part map as our reader reads the file back."""
    from .part_recipe import draw_recipe, read_recipe

    recipe = design(planned["design"])["recipe"]
    return draw_recipe(read_recipe({**recipe, "sizes": {**(recipe.get("sizes") or {}), **planned["sizes"]}}), step_path).part_map


def setup_of(planned: dict, part_map: dict) -> tuple[str, dict]:
    """The way the run holds and loads its part, and the part's setup. A straight part is pulled in one of `STRAIGHT_PULL_EVERY` of its
    runs; any other part takes one of its ways by chance."""
    rng = random.Random(f"{planned['seed']}:{planned['number']}:way")
    thick = sum(ply["thickness_mm"] for ply in planned["plies"])
    offered = ways_for(part_map, thick)
    if not offered:
        raise NotOffered("no way to hold and load this part")
    others = [w for w in offered if w != "pulled"]
    if straight(part_map):
        way = "pulled" if planned["turn"] % STRAIGHT_PULL_EVERY == 0 else rng.choice(others)
    else:
        way = rng.choice(offered)
    supports, loads, more = WAYS[way](part_map, rng, thick)
    boxes = np.array([body["box_mm"] for body in part_map["bodies"]], float)
    axis = int(np.argmax(boxes[:, 1].max(axis=0) - boxes[:, 0].min(axis=0)))
    regions = [{"id": f"R{i}", "name": w["id"], "walls": [w["id"]], "zero_degrees": zero_degrees(w, axis), "plies": planned["plies"]}
               for i, w in enumerate(part_map["walls"], start=1)]
    return way, {"schema": "anisotropy.part-setup.v1", "regions": regions, "supports": [{"id": f"S{i}", **s} for i, s in enumerate(supports, start=1)],
                 "loads": [{"id": f"L{i}", **load} for i, load in enumerate(loads, start=1)], **more}


def place(part_map: dict, wall: str, ident: str) -> dict:
    """An edge or a hole as our tables name a place: what it is, its wall, its id, its one size and its centre, as the map states them."""
    found = next(w for w in part_map["walls"] if w["id"] == wall)
    for hole in found.get("holes") or []:
        if hole["id"] == ident:
            size = hole["diameter_mm"] if hole.get("diameter_mm") is not None else max(hole["size_mm"])
            return {"is": "hole", "wall": wall, "id": ident, "size": size, "centre_mm": hole["centre_mm"]}
    edge = next(e for e in found["edges"] if e["id"] == ident)
    return {"is": "edge", "wall": wall, "id": ident, "size": edge["length_mm"], "centre_mm": edge["centre_mm"]}


def places_of(part_map: dict, entries: list[dict], pieces: list[dict]) -> list[dict]:
    """Every place the supports or the loads name, in their order; a piece here is a whole hole."""
    hole_of = {piece["id"]: (piece["wall"], piece["hole"]) for piece in pieces}
    out = []
    for entry in entries:
        for item in entry["on"]:
            if isinstance(item, str):
                wall = next(w for w in part_map["walls"] if w["id"] == item)
                out.append({"is": "wall", "wall": item, "id": None, "size": wall["area_mm2"], "centre_mm": wall["centre_mm"]})
            else:
                out.append(place(part_map, *(hole_of[item["piece"]] if "piece" in item else (item["wall"], item["edge"]))))
    return out


def library_places() -> list[dict]:
    """Every wall, edge and hole of every design of the library at its own sizes, a design an entry, as our tables hold them."""
    out = []
    for path in sorted(DESIGNS.glob("*.json")):
        described = json.loads(path.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="made-") as folder:
            part_map = draw({"design": described["id"], "sizes": {s["name"]: s["value"] for s in described["sizes"]}}, Path(folder) / "part.step")
        entries = [{"on": [item for w in part_map["walls"]
                           for item in (w["id"], *({"wall": w["id"], "edge": x["id"]} for x in [*w["edges"], *(w.get("holes") or [])]))]}]
        out.append({"design": described["id"], "places": places_of(part_map, entries, [])})
    return out


def by_hand(planned: dict, part_map: dict, setup: dict) -> dict:
    """A straight part's stretch and lowest strength ratio (maximum stress) under its pull, by laminate theory: the pull per width N, the
    strain a N with a the laminate's in-plane compliance, each ply's stress from that strain."""
    from anisotropy_engine.failure import scaled_strength_ratios
    from anisotropy_engine.laminate import abd_matrices
    from anisotropy_engine.library import library_material

    from .part_setup import engine_plies

    axis, _, high, length = ends(part_map)
    lamina = library_material(planned["plies"][0]["material"]).lamina
    laminate = engine_plies([(lamina, float(p["angle_degrees"]), p["thickness_mm"]) for p in planned["plies"]])
    running = abs(setup["loads"][0]["force_N"][axis]) / sum(e["length"] for e in high) * 1e3  # N/mm to N/m
    strain = np.linalg.inv(abd_matrices(laminate)[0]) @ np.array([running, 0.0, 0.0])
    stresses = []
    for angle in (ply.angle_deg for ply in laminate):
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        turned = np.array([[c * c, s * s, c * s], [s * s, c * c, -c * s], [-2 * c * s, 2 * c * s, c * c - s * s]]) @ strain
        nu21 = lamina.nu12 * lamina.E2 / lamina.E1
        q = 1.0 - lamina.nu12 * nu21
        stresses.append([(lamina.E1 * turned[0] + nu21 * lamina.E1 * turned[1]) / q, (lamina.nu12 * lamina.E2 * turned[0] + lamina.E2 * turned[1]) / q,
                         lamina.G12 * turned[2]])
    ratios, _ = scaled_strength_ratios("max_stress", lamina, np.array(stresses), None)
    return {"along_load_mm": float(strain[0]) * length, "strength_ratio": float(np.min(ratios))}


def ratios_of(solved) -> tuple[np.ndarray, np.ndarray]:
    """Every strength ratio the answer reads and its place, m."""
    read = faces_of(solved)
    return np.concatenate([points.ratio[rows] for points, rows in read]), np.concatenate([points.place[rows] for points, rows in read])


def faces_of(solved) -> list[tuple]:
    """The answer's ply faces, inside the elements and at their edges, each with the rows whose ratio is finite."""
    return [(points, np.flatnonzero(np.isfinite(points.ratio))) for points in (solved.points, solved.edges) if points is not None]


def mode_at(solved, k: int) -> str:
    """How the face of row `k` of `ratios_of` first fails."""
    from anisotropy_engine.failure import scaled_strength_ratios

    for points, rows in faces_of(solved):
        if k < rows.size:
            row, region = int(rows[k]), solved.setup.regions[int(solved.model.region_of[points.element[rows[k]]])]
            lamina = region.plies[int(points.ply[row])].lamina
            return scaled_strength_ratios(solved.setup.criterion, lamina, points.stress_12[row:row + 1], solved.setup.f12_star)[1][0]
        k -= rows.size
    raise IndexError(k)


def inward_corners(nodes: np.ndarray, elements: np.ndarray, wall_of: np.ndarray) -> np.ndarray:
    """The nodes of a wall's edge where its outline turns inward: the wall's elements turn through more than half a circle about them."""
    found = []
    for wall in np.unique(wall_of):
        quads = elements[wall_of == wall, :4]
        turned = np.zeros(nodes.shape[0])
        for k in range(4):
            a, b = (nodes[quads[:, (k + step) % 4]] - nodes[quads[:, k]] for step in (1, 3))
            cosine = (a * b).sum(axis=1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
            np.add.at(turned, quads[:, k], np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0))))
        found.append(np.flatnonzero((turned > INWARD_DEGREES[0]) & (turned < INWARD_DEGREES[1])))
    return np.unique(np.concatenate(found))


def read_away(solved, part_map: dict) -> dict:
    """The lowest ratio farther than `AWAY` wall thicknesses from every held or loaded edge, every place the solver calls singular, every
    inward corner and the rim of every hole that is not round (the study of the rings refines round ones alone), how it fails, and the
    lowest farther than `FARTHER`; None where no ply is read that far away."""
    from .part_solve import held_nodes, singular_places

    mesh = solved.model.mesh
    held = [np.asarray(nodes, dtype=int) for nodes in held_nodes(solved.model, solved.setup)[0].values()]
    held += [solved.model.edge_lines[pair].ravel() for load in solved.setup.loads for pair in load.on if pair in solved.model.edge_lines]
    held += [np.asarray(hole["nodes"], dtype=int) for hole in solved.model.holes if hole["is"] != "round"]
    singular, _ = singular_places(solved.model, solved.setup, part_map)
    places = np.concatenate([*(mesh.nodes[nodes] for nodes in held), np.reshape(singular, (-1, 3)),
                             mesh.nodes[inward_corners(mesh.nodes, mesh.elements, solved.model.wall_of)]])
    ratio, where = ratios_of(solved)
    thick = max(region.thickness_m for region in solved.setup.regions)
    distance = cKDTree(places).query(where)[0] if len(places) else np.full(ratio.size, np.inf)
    away, farther = (np.flatnonzero(distance > times * thick) for times in (AWAY, FARTHER))
    lowest = int(away[np.argmin(ratio[away])]) if away.size else None
    return {"away_ratio": None if lowest is None else rounded(float(ratio[lowest])), "away_mode": None if lowest is None else mode_at(solved, lowest),
            "farther_ratio": rounded(float(ratio[farther].min())) if farther.size else None}


def lowest_ratios(solved, part_map: dict) -> tuple[float | None, float | None]:
    """The lowest strength ratio read anywhere on the part, and the lowest read farther from every singular place than the solver's own
    reach; None where nothing was read."""
    from .part_solve import MM, SINGULAR_REACH, singular_places

    ratio, where = ratios_of(solved)
    if not ratio.size:
        return None, None
    singular, _ = singular_places(solved.model, solved.setup, part_map)
    reach = SINGULAR_REACH * solved.model.element_size_mm * MM
    away = np.ones(ratio.size, dtype=bool) if not len(singular) else cKDTree(singular).query(where, distance_upper_bound=reach)[0] > reach
    return float(ratio.min()), float(ratio[away].min()) if away.any() else None


def even(lowest: float | None, away: float | None) -> bool:
    return lowest is not None and away is not None and away <= lowest * (1.0 + EVEN)


def along_load(solved) -> float | None:
    """How far the loaded place moves along its load, mm: the nodal forces' work over the force, which on an evenly pulled edge is the
    part's stretch. None for a pressure, which acts along no one direction on a part that bends."""
    if any(load.kind != "edge force" for load in solved.setup.loads):
        return None
    forces = solved.applied.nodal
    return float(np.sum(forces * solved.displacements) / np.linalg.norm(forces.sum(axis=0)) * 1e3)


def rounded(value: float | None) -> float | None:
    """A value at `DIGITS` significant digits: the same run made again then writes the same number."""
    return None if value is None else float(f"{value:.{DIGITS}g}")


def share(coarse: float | None, fine: float | None) -> float | None:
    """How far the finer mesh's value lies from the coarser one's, as a share of the finer's."""
    if coarse is None or fine is None:
        return None
    return abs(fine - coarse) / abs(fine) if fine else (0.0 if coarse == 0 else None)


def too_curved(part_map: dict, thick_mm: float) -> str | None:
    """Why a wall is curved too tightly for a shell of its thickness; None where none is."""
    radii = [min(radius) for wall in part_map["walls"] if (radius := (wall.get("shape") or {}).get("radius_mm"))]
    if not radii or min(radii) >= RADIUS_OVER_THICKNESS * thick_mm:
        return None
    return (f"too thick for a shell: a wall {thick_mm:g} mm thick curves at a {min(radii):g} mm radius, under {RADIUS_OVER_THICKNESS:g} "
            "times its thickness")


def too_sheared(share_of_bending: float | None) -> str | None:
    """Why a part bends too much by shear for a shell; None where it does not, or hardly bends."""
    if share_of_bending is None or share_of_bending <= SHEAR_MOST:
        return None
    return (f"too thick for a shell: the shear through its walls' thickness stores {100 * share_of_bending:.0f} % of the energy its bending "
            f"does, over {100 * SHEAR_MOST:.0f} %")


def read(solved, part_map: dict) -> dict:
    """What the run keeps of one mesh's answer."""
    answer = solved.answer
    failure = answer.get("first_ply_failure") or {}
    lowest, away = lowest_ratios(solved, part_map)
    return {"element_mm": answer["mesh"]["element_size_mm"], "elements": answer["mesh"]["elements"], "seconds": answer["seconds"],
            "movement_mm": answer["displacement"]["largest_mm"], "along_load_mm": rounded(along_load(solved)), "strength_ratio": failure.get("ratio"), "value_known": failure.get("value_known"),
            "why": failure.get("why"), "mode": failure.get("mode"), "wall": failure.get("wall"),
            "lowest_away": rounded(away), "even": even(lowest, away), **read_away(solved, part_map),
            "at_holes_ratio": at_holes(solved), "untrusted": untrusted(answer)}


def at_holes(solved) -> float | None:
    """The one value the solver's study of the holes follows: the lowest ratio of the walls with a hole. None for a part without."""
    from . import part_hole_study

    found = part_hole_study.lowest(solved) if solved.model.holes else None
    return None if found is None else rounded(float(found[0]))


def untrusted(answer: dict) -> str | None:
    """What the checks of the stress at holes and of the mesh at small features say of a wall whose strength ratio they do not trust;
    None where they trust every wall's. One such wall is enough: its ratio can read high, so it may be the part's lowest whatever another
    wall's says. That a pushed wall's buckling was not checked is another matter (`buckling_not_checked`): the ratio is right as read."""
    from .part_solve import HOLE_CHECK, MESH_CHECK

    said = [check["says"] for check in answer["checks"] if check["name"] in (HOLE_CHECK, MESH_CHECK) and not check.get("passed")]
    return "; ".join(said) or None


def strength(coarse: dict, fine: dict, straight_pull: bool, small_movement: bool = True) -> dict:
    """The part's strength ratio, which only the even stress of a straight pull gives, and the lowest ratio away from every peak; for
    each, why there is none where there is none."""
    whole = why = None
    moved = share(coarse["strength_ratio"], fine["strength_ratio"])
    if not straight_pull:
        why = "the part's lowest ratio may lie at a held edge, a joint or a corner, where its stress has no settled value"
    elif fine["untrusted"]:
        why = fine["untrusted"]
    elif not (coarse["even"] and fine["even"]):
        why = "the stress is not even on both meshes"
    elif moved is None or moved > SETTLED:
        why = between(moved)
    else:
        whole = fine["strength_ratio"]
    away = away_why = None
    changed = share(coarse["away_ratio"], fine["away_ratio"])
    if not small_movement:
        whole, why = None, "the part moves too far for a linear answer, so its stresses are not known"
    if not small_movement:
        away_why = why
    elif fine["untrusted"]:
        away_why = fine["untrusted"]
    elif coarse["farther_ratio"] is None or fine["farther_ratio"] is None:
        away_why = f"no ply is read farther than {FARTHER:g} wall thicknesses from every held or loaded edge, joint and inward corner"
    elif not all(even(mesh["away_ratio"], mesh["farther_ratio"]) for mesh in (coarse, fine)):
        away_why = (f"the lowest ratio still changes with the distance from a held or loaded edge, a joint or an inward corner, between {AWAY:g} and "
                    f"{FARTHER:g} wall thicknesses")
    elif changed is None or changed > SETTLED:
        away_why = between(changed)
    elif fine["at_holes_ratio"] is not None and fine["away_ratio"] > fine["at_holes_ratio"] * (1.0 + SAME_VALUE):
        away_why = "the study of the holes followed a lower ratio elsewhere on their wall, so this one, which may lie at a hole, is not settled"
    else:
        away = fine["away_ratio"]
    return {"strength_ratio": whole, "strength_why": why, "strength_away_ratio": away, "strength_away_why": away_why, "strength_away_change": changed,
            "failure_mode": fine["away_mode"] if away is not None else fine["mode"] if whole is not None else None}


def small(movement_mm: float, way: str, longest_mm: float, thick_mm: float) -> bool:
    """Whether a linear answer still holds at this movement: under `SMALL` of the part's length, and where it is held in more than one
    place, under the share of its thickness past which the product warns too (`part_standing.LINEAR_SHARE`)."""
    from .part_standing import LINEAR_SHARE

    return movement_mm <= SMALL * longest_mm and (way not in HELD_APART or movement_mm <= LINEAR_SHARE * thick_mm)


def between(moved: float | None) -> str:
    return f"it moved {100 * (moved or 0):.3g} % between the two meshes, past the {100 * SETTLED:g} % taken as settled"


def solve_twice(step: Path, part_map: dict, setup: dict) -> tuple:
    """The part on the rule's mesh, and on one `RATIO` times finer, its holes' rings refined there until the solver's study of them ends."""
    from .part_solve import ACROSS_OURS, TURN_A_CURVE_DEG, default_element_size, expected_elements, narrow_floor, solve

    size, _ = default_element_size(part_map)
    count = expected_elements(part_map, size)
    if count > COARSE_MOST:  # rings and rows do not shrink with the size, so the size is raised until the estimate fits or stops falling
        for _ in range(12):
            size = float(f"{size * 1.15:.4g}")
            count, last = expected_elements(part_map, size), count
            if count <= COARSE_MOST or count >= last:
                break
    tightest = [min(radius) for wall in part_map["walls"] if (radius := (wall.get("shape") or {}).get("radius_mm"))]
    if tightest:  # the finer mesh follows every curve as closely as the solver asks before it trusts the stress there
        size = min(size, float(f"{0.999 * RATIO * min(tightest) * math.radians(TURN_A_CURVE_DEG):.4g}"))
    rows = narrow_floor(part_map, size, max(0.0, COARSE_MOST - count), most_rows=ACROSS_OURS)  # rows across narrow walls, as the solve lays them
    coarse = solve(step, part_map, setup, element_size_mm=size, across=rows, size_rule="the first of a made run's two meshes")
    return coarse, finer_than(step, part_map, setup, coarse, RATIO)


def finer_than(step: Path, part_map: dict, setup: dict, coarse, times: float):
    """The part on a mesh so many times finer than the first, its holes' rings refined there until the solver's study of them ends."""
    from . import part_hole_study
    from .part_settle import rows_at
    from .part_solve import solve

    size = coarse.model.element_size_mm
    rows = rows_at(size / times, size, coarse.model.across)
    rule = f"the first mesh's {size:g} mm over {times:g}"

    def finer(*args, **kwargs):
        return solve(*args, **{"across": rows, "size_rule": rule, **kwargs})

    if any(wall.get("holes") for wall in part_map["walls"]):
        return part_hole_study.settle(step, part_map, setup, float(f"{size / times:.6g}"), solve_at=finer)
    return finer(step, part_map, setup, float(f"{size / times:.6g}"))


def on_a_third_mesh(kept: dict, fine: dict, third) -> tuple[dict, dict | None]:
    """What `strength` kept of two meshes, `kept`, held to a third `RATIO` times finer again, which `third` answers with its reading: its
    own ratio where the last two agree by the same rules, else none and why. Two that agree are not enough: of 278 kept on two meshes,
    four moved by 3 to 9 % on the third."""
    from .part_setup import PartSetupRefused
    from .wing_shape import ShapeError

    try:
        finest = third()
    except (ShapeError, PartSetupRefused, NotOffered) as refusal:
        return {**kept, "strength_away_ratio": None, "failure_mode": None, "strength_away_why": f"a third mesh cannot be solved: {refusal}"}, None
    last = strength(fine, finest, False)
    if last["strength_away_why"]:
        last["strength_away_why"] = "on a third mesh, " + last["strength_away_why"]
    changes = [change for change in (kept["strength_away_change"], last["strength_away_change"]) if change is not None]
    return {**last, "strength_away_change": max(changes)}, finest


def commit() -> str | None:
    """The commit the solver stands at, with a plus sign after it where a file of the code differs from it."""
    root = Path(__file__).resolve().parents[3]
    try:
        at = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True, timeout=20).stdout.strip()
        changed = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no", "--", "fea/src", "engine/src", "library"], cwd=root,
                                 capture_output=True, text=True, check=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return at + ("+" if changed else "")


def digest(record: dict) -> str:
    """The run's id: what was asked, and the code that answered. The same run made again has the same id."""
    asked = {key: record[key] for key in ("schema", "seed", "number", "design", "sizes", "plies", "way", "setup", "solver", "commit")}
    return hashlib.sha256(json.dumps(asked, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def make(seed: int, number: int) -> dict:
    """One run made: its record. What the drawer, the reader or the solver refuses is a refused run, in their own words."""
    from . import __version__
    from .part_setup import PartSetupRefused
    from .part_shell import SOLVER
    from .wing_shape import ShapeError

    began = time.perf_counter()
    planned = plan(seed, number)
    record = {"schema": SCHEMA, "made_by": MADE_BY, "seed": seed, "number": number, **{k: planned[k] for k in ("design", "sizes", "changed", "layup", "plies")},
              "way": None, "setup": None, "held_at": [], "loaded_at": [], "part": None, "straight_pull": False, "by_hand": None,
              "solver": {"name": SOLVER, "version": __version__}, "commit": commit(), "state": "refused", "why_not": None, "settled": None, "movement_mm": None,
              "along_load_mm": None, "movement_change": None, "small_movement": None, "strength_ratio": None, "strength_why": None, "strength_away_ratio": None, "strength_away_why": None, "strength_away_change": None, "small_at_strength": None,
              "failure_mode": None, "buckling_not_checked": None, "shear_share": None, "meshes": [], "checks": []}
    try:
        with tempfile.TemporaryDirectory(prefix="made-") as folder:
            step = Path(folder) / "part.step"
            part_map = draw(planned, step)
            record["part"] = shape(part_map)
            if refusal := too_curved(part_map, sum(ply["thickness_mm"] for ply in planned["plies"])):
                raise NotOffered(refusal)
            record["way"], record["setup"] = way, setup = setup_of(planned, part_map)
            pieces = setup.get("pieces", [])
            record["held_at"], record["loaded_at"] = (places_of(part_map, setup[key], pieces) for key in ("supports", "loads"))
            if way == "pulled" and straight(part_map):
                record["straight_pull"], record["by_hand"] = True, by_hand(planned, part_map, setup)
            solved = solve_twice(step, part_map, setup)
            record["shear_share"] = rounded(solved[1].shear_share)
            if refusal := too_sheared(solved[1].shear_share):
                raise NotOffered(refusal)
            coarse, fine = (read(one, part_map) for one in solved)
            moved = share(coarse["movement_mm"], fine["movement_mm"])
            thick = sum(ply["thickness_mm"] for ply in planned["plies"])
            is_small = small(fine["movement_mm"], way, record["part"]["longest_mm"], thick)
            record |= {"state": "solved", "meshes": [coarse, fine], "movement_mm": fine["movement_mm"], "along_load_mm": fine["along_load_mm"], "movement_change": moved,
                       "settled": moved is not None and moved <= SETTLED, "small_movement": is_small,
                       "buckling_not_checked": any(c["name"] == "buckling" and not c.get("passed") for c in solved[1].answer["checks"]),
                       "checks": [{"name": c["name"], "passed": c.get("passed")} for c in solved[1].answer["checks"]]}
            strengths = strength(coarse, fine, record["straight_pull"], is_small)
            if strengths["strength_away_ratio"] is not None and not record["straight_pull"]:  # a straight pull has laminate theory beside it
                strengths, third = on_a_third_mesh(strengths, fine, lambda: third_reading(step, part_map, setup, solved[0]))
                record["meshes"] += [third] if third else []
            record |= strengths
            if (kept := record["strength_ratio"] or record["strength_away_ratio"]) is not None:
                record["small_at_strength"] = small(kept * fine["movement_mm"], way, record["part"]["longest_mm"], thick)
    except (ShapeError, PartSetupRefused, NotOffered) as refusal:
        record["why_not"] = str(refusal)
    record["seconds"] = round(time.perf_counter() - began, 1)
    record["id"] = digest(record)
    return record


def third_reading(step: Path, part_map: dict, setup: dict, coarse) -> dict:
    from .part_solve import expected_elements

    count = expected_elements(part_map, coarse.model.element_size_mm / RATIO**2)
    if count > THIRD_MOST:
        raise NotOffered(f"it takes about {count:,.0f} elements, over {THIRD_MOST:,}")
    return read(finer_than(step, part_map, setup, coarse, RATIO**2), part_map)


def shape(part_map: dict) -> dict:
    from .part_record import shape_of

    return {key: value for key, value in shape_of(part_map).items() if key in ("kind", "walls", "holes", "longest_mm", "area_mm2")}


def second_solver(record: dict) -> dict:
    """The same part and setup solved by CalculiX on a mesh of the run's first size, beside the movement the run keeps and
    our shell's on that first mesh. CalculiX's eight-node elements need no finer mesh for a movement; our four-node ones can."""
    from .part_solve import solve

    with tempfile.TemporaryDirectory(prefix="made-") as folder:
        step = Path(folder) / "part.step"
        part_map = draw(record, step)
        answer = solve(step, part_map, record["setup"], element_size_mm=record["meshes"][0]["element_mm"], shell="calculix").answer
    ours, theirs = record["movement_mm"], answer["displacement"]["largest_mm"]
    return {"id": record["id"], "number": record["number"], "design": record["design"], "way": record["way"], "solver": answer["solver"]["name"],
            "version": answer["solver"]["version"], "movement_mm": theirs, "ours_mm": ours, "difference": share(theirs, ours),
            "first_mesh_mm": record["meshes"][0]["movement_mm"], "first_mesh_difference": share(theirs, record["meshes"][0]["movement_mm"])}


# ------------------------------------------------------------------------------------------------------------------------ many runs


@cache
def same_addresses() -> tuple[str, ...]:
    """The command that starts a process with its memory laid out alike each time, where the machine has it and allows it; else none."""
    command = ("setarch", platform.machine(), "-R")
    try:
        return command if subprocess.run([*command, "true"], capture_output=True, timeout=20).returncode == 0 else ()
    except (OSError, subprocess.SubprocessError):
        return ()


def apart(arguments: list[str], limit_s: float) -> dict:
    """One run in a process of its own on one thread, so a run can neither stop another nor change its last digits. The mesher numbers a
    part's nodes by where they fall in memory, so the process's memory is laid out alike each time (`same_addresses`), and it is given the
    same few variables whatever shell it was started from, as those lie in its memory too: with one more of them, a strength read
    55.2309 in place of 55.2313."""
    variables = {**{f"{name}_NUM_THREADS": "1" for name in ("OMP", "OPENBLAS", "MKL")}, "PYTHONHASHSEED": "0", "PATH": "/usr/local/bin:/usr/bin:/bin",
                 "PYTHONPATH": os.environ.get("PYTHONPATH", "")}
    try:
        done = subprocess.run([*same_addresses(), sys.executable, "-m", "anisotropy_fea.made_runs", *arguments], capture_output=True, text=True, timeout=limit_s,
                              env=variables)
    except subprocess.TimeoutExpired:
        return {"why_not": f"not finished in {limit_s:g} s"}
    lines = [line for line in done.stdout.splitlines() if line.startswith("{")]
    return json.loads(lines[-1]) if done.returncode == 0 and lines else {"why_not": (done.stderr.strip().splitlines() or ["the process ended"])[-1][:300]}


def stopped(seed: int, number: int, why: str) -> dict:
    """The record of a run whose process ended without one: what was asked, and why there is no answer."""
    from . import __version__
    from .part_shell import SOLVER

    planned = plan(seed, number)
    record = {"schema": SCHEMA, "made_by": MADE_BY, "seed": seed, "number": number, **{k: planned[k] for k in ("design", "sizes", "changed", "layup", "plies")},
              "way": None, "setup": None, "solver": {"name": SOLVER, "version": __version__}, "commit": commit(), "state": "stopped", "why_not": why}
    return {**record, "id": digest(record)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.made_runs", description="Make solves of our library parts, a record a line.")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--places", type=Path, help="write every place of every library design to this file, a design a line, and make no run")
    parser.add_argument("--numbers", default="0:100", help="first:end, the end left out")
    parser.add_argument("--out", type=Path, help="the file the records are added to; a number it already holds is not made again")
    parser.add_argument("--at-once", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--limit", type=float, default=300.0, help="seconds a run may take")
    parser.add_argument("--one", type=int, help="make this number alone and print its record")
    parser.add_argument("--second", type=int, help="solve this many of the file's solved runs, chosen by the seed, again with CalculiX")
    parser.add_argument("--again", type=int, help="make this many of the file's solved runs, chosen by the seed, once more")
    parser.add_argument("--second-of", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.second_of is not None:
        print("\n" + json.dumps(second_solver(json.loads(args.second_of.read_text(encoding="utf-8")))))
        return 0
    if args.one is not None:
        print("\n" + json.dumps(make(args.seed, args.one)))
        return 0
    if args.places is not None:
        args.places.write_text("".join(json.dumps(entry) + "\n" for entry in library_places()), encoding="utf-8")
        return 0
    if args.out is None:
        parser.error("--out names the file of records")
    held = [json.loads(line) for line in args.out.read_text(encoding="utf-8").splitlines()] if args.out.exists() else []
    if args.again is not None:
        numbers = random.Random(f"{args.seed}:again").sample(sorted(r["number"] for r in held if r["state"] == "solved"), args.again)
        with ThreadPoolExecutor(args.at_once) as pool, args.out.with_suffix(".again.jsonl").open("w", encoding="utf-8") as out:
            for row in pool.map(lambda number: apart(["--seed", str(args.seed), "--one", str(number)], args.limit), numbers):
                out.write(json.dumps(row) + "\n")
        return 0
    if args.second is not None:
        chosen = random.Random(f"{args.seed}:second").sample(sorted((r for r in held if r["state"] == "solved"), key=lambda r: r["number"]), args.second)
        with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(args.at_once) as pool:
            def again(record: dict) -> dict:
                path = Path(folder) / f"{record['number']}.json"
                path.write_text(json.dumps(record), encoding="utf-8")
                return {"id": record["id"], "number": record["number"], **apart(["--seed", str(args.seed), "--second-of", str(path)], args.limit)}

            with args.out.with_suffix(".second.jsonl").open("w", encoding="utf-8") as out:
                for row in pool.map(again, chosen):
                    out.write(json.dumps(row) + "\n")
                    out.flush()
        return 0
    first, end = (int(part) for part in args.numbers.split(":"))
    done = {record["number"] for record in held if record["seed"] == args.seed}

    def one(number: int) -> dict:
        record = apart(["--seed", str(args.seed), "--one", str(number)], args.limit)
        return record if "id" in record else stopped(args.seed, number, record["why_not"])

    with ThreadPoolExecutor(args.at_once) as pool, args.out.open("a", encoding="utf-8") as out:
        for record in pool.map(one, (n for n in range(first, end) if n not in done)):
            out.write(json.dumps(record) + "\n")
            out.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
