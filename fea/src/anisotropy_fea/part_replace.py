"""A part's setup carried to the same description drawn at other sizes (ADR-0213 amendment 2): every region, support, load, probe,
path, connection, piece and refine the setup (`anisotropy.part-setup.v1`, `part_setup`) states on the old drawing's map is stated again
on the new drawing's map, and anything that cannot be is listed, never dropped unsaid.

Both drawings are of one description (`part_recipe.draw_recipe`, the new one after `with_sizes`), so what each move became is known on
both sides (`Drawn.features`), and so is the name each edge has from its moves (`Drawn.edge_names`). They are carried so:

- a wall by the move or feature it is (the sheet `web`, the flange `lip`, the profile's wall `channel.2`): a wall whose feature the new
  drawing does not hold is not found;
- a hole by the cutout it is (`lightening.3`): a hole whose cutout is no longer a hole (fewer copies, or now a notch) is not found;
- an edge by its name: `side.2` is `side.2`; a side that was one edge and is now cut in pieces is all its pieces where a list of
  edges is stated (a support's, an edge force's), and not found where one edge is (a piece, a refine), since one of them would not
  be the edge meant; a piece of a side (`side.2/1`) is carried only when the side is cut in as many pieces in both;
- a point (a probe, a point force, a path's ends, a piece's box) near a hole, within the hole's largest size of its centre, moves
  with that hole and scales with its size, so a point at a hole's rim stays at its rim; any other point keeps its place in its wall's
  box (`Drawn.boxes`), each axis scaled from the old box to the new. A probe's, a point force's or a path end's new place must lie on
  its new wall, measured on the new file, as near as the old place lay on the old wall (and within a micrometre more): else it is
  not found, since a point moved into a hole or off the wall is no longer the point meant.

Whatever refers to something not found goes with it (a support whose edge is gone, a refine of a piece not carried), and a region
loses only the walls not found; a region left without walls is not found itself. Each entry of `not_found` says where it was
(`in`, the setup's list, and `id`), what it was (`was`, as the old setup stated it) and why in a sentence (`says`). A new wall the old
drawing did not have is in no region: `part_setup.check_part_setup` names it, as it names any wall in no region.
"""

from __future__ import annotations

import copy
import math
from pathlib import Path
from typing import Any

import numpy as np

from .part_map import _area_and_centre
from .part_recipe import READ_MM, Drawn, RecipeRefused, _gmsh

ON_WALL_MM = 1e-3  # a carried point may lie this much further from its new wall than the old point lay from its old one


class _Carry:
    """What the two drawings say of each other: walls, holes and edges of the old map by the new map's ids, and how points move."""

    def __init__(self, old: Drawn, new: Drawn):
        self.old, self.new = old, new
        self.walls: dict[str, str] = {}
        self.feature_of: dict[str, str] = {}
        for feature, found in old.features.items():
            if found["is"] == "wall":
                self.feature_of[found["wall"]] = feature
                there = new.features.get(feature)
                if there is not None and there["is"] == "wall":
                    self.walls[found["wall"]] = there["wall"]
        self.holes: dict[tuple[str, str], tuple[str, str] | None] = {}
        self.cut_of: dict[tuple[str, str], str] = {}
        for feature, found in old.features.items():
            if found["is"] == "hole":
                key = (found["wall"], found["hole"])
                self.cut_of[key] = feature
                there = new.features.get(feature)
                self.holes[key] = (there["wall"], there["hole"]) if there is not None and there["is"] == "hole" else None
        self.old_walls = {w["id"]: w for w in old.part_map["walls"]}
        self.new_walls = {w["id"]: w for w in new.part_map["walls"]}

    def wall_words(self, wall: str) -> str:
        feature = self.feature_of.get(wall)
        return f"wall {wall}" + (f" ({feature})" if feature else "")

    def wall(self, wall: str) -> tuple[str | None, str]:
        if wall not in self.old_walls:
            return None, f"the old part has no wall {wall}"
        if wall not in self.walls:
            return None, f"{self.wall_words(wall)} is not drawn at the new sizes"
        return self.walls[wall], ""

    def hole(self, wall: str, hole: str) -> tuple[tuple[str, str] | None, str]:
        key = (wall, hole)
        if key not in self.holes:
            return None, f"{self.wall_words(wall)} has no hole {hole} made by a cutout"
        if self.holes[key] is None:
            return None, f"the hole {hole} of {self.wall_words(wall)} (cutout {self.cut_of[key]}) is not a hole at the new sizes"
        return self.holes[key], ""

    def edges(self, wall: str, edge: str, several: bool) -> tuple[list[tuple[str, str]] | None, str]:
        """The new edges an old edge is: one, or with `several` every piece of a side now cut in pieces."""
        new_wall, why = self.wall(wall)
        if new_wall is None:
            return None, why
        names_old = self.old.edge_names.get(wall, {})
        if edge not in names_old:
            return None, f"{self.wall_words(wall)} has no edge {edge}"
        name = names_old[edge]
        names_new = self.new.edge_names.get(new_wall, {})
        by_name = {n: e for e, n in names_new.items()}
        side, _, piece = name.partition("/")
        if piece:
            count_old = sum(1 for n in names_old.values() if n.partition("/")[0] == side)
            count_new = sum(1 for n in names_new.values() if n.partition("/")[0] == side)
            if count_old == count_new and name in by_name:
                return [(new_wall, by_name[name])], ""
            return None, (f"the edge {edge} of {self.wall_words(wall)} is piece {piece} of its {side}, which is cut in {count_new} pieces "
                          f"at the new sizes and {count_old} before")
        if name in by_name:
            return [(new_wall, by_name[name])], ""
        pieces = sorted((e for e, n in names_new.items() if n.partition("/")[0] == name), key=lambda e: int(e[1:]))
        if pieces and several:
            return [(new_wall, e) for e in pieces], ""
        if pieces:
            return None, f"the edge {edge} of {self.wall_words(wall)} ({name}) is cut in {len(pieces)} pieces at the new sizes"
        return None, f"the edge {edge} of {self.wall_words(wall)} ({name}) is not drawn at the new sizes"

    def point(self, wall: str, point: Any) -> tuple[np.ndarray | None, str]:
        """An old point of a wall at its new place: with the hole it lies near (the nearest, by its distance over the hole's size), else
        at its place in the wall's box. A point near a hole that is not a hole at the new sizes is not found: it was that hole's."""
        p = np.asarray(point, dtype=float)
        near = [(float(np.linalg.norm(p - np.asarray(h["centre_mm"], dtype=float))) / _hole_size(h), h)
                for h in self.old_walls[wall].get("holes") or []]
        near = [(share, h) for share, h in near if share <= 1.0]
        if not near:
            return self.in_box(wall, p), ""
        hole = min(near, key=lambda found: found[0])[1]
        key = (wall, hole["id"])
        moved = self.holes.get(key)
        if moved is None:
            cut = self.cut_of.get(key)
            return None, (f"its point {_where(point)} is at the hole {hole['id']} of {self.wall_words(wall)}"
                          + (f" (cutout {cut}), which is not a hole at the new sizes" if cut else ", which no cutout made"))
        there = next(h for h in self.new_walls[moved[0]]["holes"] if h["id"] == moved[1])
        scale = _hole_size(there) / _hole_size(hole)
        return np.asarray(there["centre_mm"], dtype=float) + (p - np.asarray(hole["centre_mm"], dtype=float)) * scale, ""

    def in_box(self, wall: str, p: np.ndarray) -> np.ndarray:
        low, high = (np.asarray(v, dtype=float) for v in self.old.boxes[wall])
        new_low, new_high = (np.asarray(v, dtype=float) for v in self.new.boxes[self.walls[wall]])
        span, new_span = high - low, new_high - new_low
        flat = span <= READ_MM
        scale = np.where(flat, 1.0, new_span / np.where(flat, 1.0, span))
        return new_low + (p - low) * scale

    def hole_box(self, wall: str, hole: str, box: Any) -> list[list[float]]:
        """A piece's box of a hole, moved and scaled with the hole."""
        old = next(h for h in self.old_walls[wall]["holes"] if h["id"] == hole)
        new_wall, new_hole = self.holes[(wall, hole)]
        there = next(h for h in self.new_walls[new_wall]["holes"] if h["id"] == new_hole)
        scale = _hole_size(there) / _hole_size(old)
        corners = [np.asarray(there["centre_mm"], dtype=float) + (np.asarray(c, dtype=float) - np.asarray(old["centre_mm"], dtype=float)) * scale
                   for c in box]
        return _box(corners)


def _hole_size(hole: dict) -> float:
    return float(hole["diameter_mm"]) if hole.get("is") == "round" else float(max(hole["size_mm"]))


def _box(corners: list[np.ndarray]) -> list[list[float]]:
    stacked = np.array(corners)
    return [[float(v) for v in stacked.min(axis=0)], [float(v) for v in stacked.max(axis=0)]]


class _Surfaces:
    """Each wall's surface in a drawing's own file, found by its centre, to measure how far a point lies from it."""

    def __init__(self, gmsh, drawn: Drawn):
        self.gmsh, self.model = gmsh, f"replace {id(drawn)}"
        gmsh.model.add(self.model)
        gmsh.model.occ.importShapes(str(Path(drawn.path)))
        gmsh.model.occ.synchronize()
        self.tags: dict[str, int] = {}
        surfaces = [t for _, t in gmsh.model.getEntities(2)]
        for wall in drawn.part_map["walls"]:
            centre = np.asarray(wall["centre_mm"], dtype=float)
            near = [t for t in surfaces if np.max(np.abs(_area_and_centre(gmsh, t)[1] - centre)) <= 1e-3]  # as the map reads it
            if len(near) == 1:
                self.tags[wall["id"]] = near[0]

    def distance(self, wall: str, point: np.ndarray) -> float:
        self.gmsh.model.setCurrent(self.model)
        occ = self.gmsh.model.occ
        if wall not in self.tags:
            return math.inf
        tag = occ.addPoint(*(float(v) for v in point))
        try:
            return float(occ.getDistance(0, tag, 2, self.tags[wall])[0])
        finally:
            occ.remove([(0, tag)])


def replace_setup(setup: dict[str, Any], old: Drawn, new: Drawn) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The setup stated on `old`'s map carried to `new`'s, and what could not be carried (see the module). `old` and `new` are one
    description drawn at two sets of sizes; the setup given is not changed."""
    if not isinstance(setup, dict):
        raise RecipeRefused("A setup is a JSON object")
    carry = _Carry(old, new)
    found = copy.deepcopy(setup)
    lost: list[dict[str, Any]] = []

    def gone(where: str, item: Any, says: str) -> None:
        ident = item.get("id") if isinstance(item, dict) else None
        lost.append({"in": where, "id": ident, "was": copy.deepcopy(item), "says": says[:1].upper() + says[1:]})

    gmsh = _gmsh()
    owned = not gmsh.isInitialized()
    if owned:
        gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    try:
        before, after = _Surfaces(gmsh, old), _Surfaces(gmsh, new)

        def on_wall(wall: str, new_wall: str, point: Any, moved: np.ndarray) -> str:
            was = before.distance(wall, np.asarray(point, dtype=float))
            now = after.distance(new_wall, moved)
            if now > was + ON_WALL_MM:
                return (f"its point {_where(point)} of {carry.wall_words(wall)} would be at {_where(moved)}, {now:.3g} mm off the wall at "
                        "the new sizes")
            return ""

        # pieces first: supports, edge loads and refines may name them
        pieces_kept: set[str] = set()
        pieces = []
        for item in setup.get("pieces") or []:
            new_wall, why = carry.wall(item["wall"])
            moved = copy.deepcopy(item)
            if new_wall is not None and "hole" in item:
                hole, why = carry.hole(item["wall"], item["hole"])
                if hole is not None:
                    moved["wall"], moved["hole"] = hole
                    if item.get("within_mm") is not None:
                        moved["within_mm"] = carry.hole_box(item["wall"], item["hole"], item["within_mm"])
            elif new_wall is not None:
                edges, why = carry.edges(item["wall"], item["edge"], several=False)
                if edges is not None:
                    moved["wall"], moved["edge"] = edges[0]
                    if item.get("within_mm") is not None:
                        moved["within_mm"] = _box([carry.in_box(item["wall"], np.asarray(c, dtype=float)) for c in item["within_mm"]])
            if why:
                gone("pieces", item, why)
                continue
            pieces_kept.add(item["id"])
            pieces.append(moved)

        def pairs(listed: list, several: bool = True) -> tuple[list | None, str]:
            out: list[dict] = []
            for entry in listed:
                if "piece" in entry:
                    if entry["piece"] not in pieces_kept:
                        return None, f"its piece {entry['piece']} is not carried"
                    out.append(dict(entry))
                    continue
                edges, why = carry.edges(entry["wall"], entry["edge"], several)
                if edges is None:
                    return None, why
                for wall, edge in edges:
                    if {"wall": wall, "edge": edge} not in out:
                        out.append({"wall": wall, "edge": edge})
            return out, ""

        def walls(listed: list) -> tuple[list | None, str]:
            out = []
            for wall in listed:
                new_wall, why = carry.wall(wall)
                if new_wall is None:
                    return None, why
                out.append(new_wall)
            return out, ""

        if "regions" in setup:
            regions = []
            for item in setup["regions"] or []:
                kept = []
                for wall in item.get("walls") or []:
                    new_wall, why = carry.wall(wall)
                    if new_wall is None:
                        gone("regions", {"id": item.get("id"), "walls": [wall]}, f"region {item.get('id')}'s {why}")
                    else:
                        kept.append(new_wall)
                if not kept:
                    gone("regions", item, f"region {item.get('id')} has no wall left at the new sizes")
                    continue
                regions.append({**item, "walls": kept})
            found["regions"] = regions
        if "supports" in setup:
            supports = []
            for item in setup["supports"] or []:
                on, why = pairs(item.get("on") or [])
                if on is None:
                    gone("supports", item, why)
                else:
                    supports.append({**item, "on": on})
            found["supports"] = supports
        if "loads" in setup:
            loads = []
            for item in setup["loads"] or []:
                kind = item.get("is")
                if kind == "point force":
                    new_wall, why = carry.wall(item["wall"])
                    if new_wall is not None:
                        moved, why = carry.point(item["wall"], item["at_mm"])
                        why = why or on_wall(item["wall"], new_wall, item["at_mm"], moved)
                        if not why:
                            loads.append({**item, "wall": new_wall, "at_mm": _rounded(moved)})
                            continue
                    gone("loads", item, why)
                elif kind in ("edge force", "edge moment"):
                    on, why = pairs(item.get("on") or [])
                    if on is None:
                        gone("loads", item, why)
                    else:
                        loads.append({**item, "on": on})
                else:  # pressure, acceleration: walls
                    on, why = walls(item.get("on") or [])
                    if on is None:
                        gone("loads", item, why)
                    else:
                        loads.append({**item, "on": on})
            found["loads"] = loads
        for key in ("probes", "paths"):
            if key not in setup:
                continue
            kept = []
            for item in setup[key] or []:
                new_wall, why = carry.wall(item["wall"])
                moved = dict(item, wall=new_wall)
                if new_wall is not None:
                    for field in ("at_mm",) if key == "probes" else ("from_mm", "to_mm"):
                        place, why = carry.point(item["wall"], item[field])
                        why = why or on_wall(item["wall"], new_wall, item[field], place)
                        if why:
                            break
                        moved[field] = _rounded(place)
                if why:
                    gone(key, item, why)
                else:
                    kept.append(moved)
            found[key] = kept
        if "connections" in setup:
            connections = []
            for item in setup["connections"] or []:
                on, why = walls(item.get("walls") or [])
                if on is None:
                    gone("connections", item, why)
                else:
                    connections.append({**item, "walls": on})
            found["connections"] = connections
        if "pieces" in setup:
            found["pieces"] = pieces
        if "refine" in setup:
            refine = []
            for item in setup["refine"] or []:
                moved, why = dict(item), ""
                if "piece" in item:
                    why = "" if item["piece"] in pieces_kept else f"its piece {item['piece']} is not carried"
                elif "hole" in item:
                    hole, why = carry.hole(item["wall"], item["hole"])
                    if hole is not None:
                        moved["wall"], moved["hole"] = hole
                else:
                    edges, why = carry.edges(item["wall"], item["edge"], several=False)
                    if edges is not None:
                        moved["wall"], moved["edge"] = edges[0]
                if why:
                    gone("refine", item, why)
                else:
                    refine.append(moved)
            found["refine"] = refine
    finally:
        if owned:
            gmsh.finalize()
        else:
            for name in (before.model, after.model) if "after" in locals() else ():
                gmsh.model.setCurrent(name)
                gmsh.model.remove()
    return found, lost


def _rounded(point: np.ndarray) -> list[float]:
    return [round(float(v), 6) for v in point]


def _where(point: Any) -> str:
    return "[" + ", ".join(f"{float(v):.6g}" for v in point) + "] mm"
