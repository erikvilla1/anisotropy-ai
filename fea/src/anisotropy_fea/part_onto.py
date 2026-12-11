"""A setup stated on a part's own file carried onto the drawing of the description that is that part (ADR-0226 amendment 1).

A customer's file that is a design of the library (ADR-0215), or that was rebuilt from itself as named sizes (ADR-0226), is the
description's drawing to within `SAME_PART_MM`, laid in the description's own axes by a motion (place in the description = rotation x
place in the file + shift_mm). When the engineer takes the named sizes, the model moves onto that drawing, so that every later change of
size is a drawing of one description to another (`part_replace.replace_setup`) and a size study holds the part's map to its description.
What was set up on the file before then is carried onto the drawing here:

- a wall, an edge and a hole by the proof's own pairing (`part_recipe.paired_parts`): the drawing's wall at the file's wall's centre,
  each edge and hole of it at theirs. Where the drawing cuts a stretch of the outline into edges at other places than the file
  (amendment 9: a run of edges paired with a run), a support or an edge load that names every edge of the file's run is carried onto
  every edge of the drawing's (amendment 11): it is the same stretch, and an edge force is a total spread evenly along it. One that
  names only some of the run, and a piece or a finer mesh, which name one edge, are not carried yet, and are listed as such;
- a point (a probe, a point force, a path's ends) moved by the motion, then laid on its new wall's mid-surface: it must lie within the
  proof's tolerance, half the file's wall thickness (a solid file's point may be on its face) and a micrometre of it, else it is not
  found;
- a direction (a force, a moment, an acceleration, a support's set movement, a ply's zero degrees, the way a pressure acts or varies)
  turned by the motion's rotation, and a place measured along a direction (`varies`'s points) shifted with it;
- what names the part's axes themselves (a support's held freedoms, a symmetry plane's normal, a piece's box) renamed to the axes they
  become, where the rotation lays each axis on an axis; where it does not, it is not found, since no axis of the drawing is the one meant;
- a pressure's side (`pushes_on`) kept on the same face: where the drawing's wall faces the other way, side_a and side_b swap. A region
  of such a wall is not found, since its plies are listed from side A and its angles turn out of it.

A file that is the drawing's mirror image carries nothing: a mirror turns every ply's angle the other way. Everything not carried is
listed, each with where it was (`in`, `id`), what it was (`was`) and why (`says`), as `replace_setup` lists it.
"""

from __future__ import annotations

import copy
from typing import Any

import numpy as np

from .part_recipe import Drawn, RecipeRefused, _gmsh, _moved, as_mid_surface, paired_parts
from .part_replace import ON_WALL_MM, _Surfaces

SAME_PART_MM = 0.01  # the proof's tolerance (`part_rebuild.SAME_PART_MM`, `part_fit`'s): the drawing is the file's part within it
AXES = ("x", "y", "z")
UNIT = 1e-9


class _Onto:
    """The file's walls, edges and holes by the drawing's ids, and how a place, a direction and an axis move."""

    def __init__(self, part_map: dict[str, Any], drawn: Drawn, motion: dict[str, Any]):
        self.file = as_mid_surface(part_map)
        pairs = paired_parts(drawn.part_map, self.file, SAME_PART_MM, motion=motion)
        if pairs is None:
            raise RecipeRefused("The drawing is not this file's part, so nothing set up on the file can be carried onto it")
        self.walls: dict[str, str] = pairs["walls"]
        self.edges: dict[tuple[str, str], tuple[str, str]] = pairs["edges"]
        self.holes: dict[tuple[str, str], tuple[str, str]] = pairs["holes"]
        self.runs: dict[tuple[str, tuple[str, ...]], tuple[str, tuple[str, ...]]] = pairs.get("edge_runs") or {}
        self.rotation, self.shift = _moved(motion)
        self.mirror = float(np.linalg.det(self.rotation)) < 0
        self.file_walls = {w["id"]: w for w in self.file.get("walls") or []}
        self.drawn_walls = {w["id"]: w for w in drawn.part_map.get("walls") or []}
        # each file axis's drawing axis and sign, where the rotation lays it on one
        self.axis: dict[str, tuple[str, float] | None] = {}
        for j, name in enumerate(AXES):
            column = self.rotation[:, j]
            i = int(np.argmax(np.abs(column)))
            self.axis[name] = (AXES[i], float(np.sign(column[i]))) if abs(abs(column[i]) - 1.0) <= UNIT else None

    def wall(self, wall: Any) -> tuple[str | None, str]:
        if wall not in self.file_walls:
            return None, f"the file has no wall {wall}"
        if wall not in self.walls:
            return None, f"wall {wall} has no wall of the drawing at its place"
        return self.walls[wall], ""

    def edge(self, wall: Any, edge: Any) -> tuple[tuple[str, str] | None, str]:
        found = self.edges.get((wall, edge))
        if found is not None:
            return found, ""
        # an edge of a run the drawing cuts at other places (an airfoil's outline drawn as one curve, ours cut at its nose): a piece or a
        # finer mesh names one edge, and the drawing has several there (a support or an edge load is carried by `along`)
        run = next((drawn for (own, edges), drawn in self.runs.items() if own == wall and edge in edges), None)
        if run is not None:
            return None, (f"the edge {edge} of wall {wall} is drawn cut into edges at other places ({', '.join(run[1])} of wall "
                          f"{run[0]}), and a piece of it or a finer mesh along it names one edge, so it is not carried onto them yet")
        return None, f"the edge {edge} of wall {wall} has no edge of the drawing at its place"

    def along(self, wall: Any, edge: Any, named: set[tuple[Any, Any]]) -> tuple[list[tuple[str, str]], list[tuple[str, str]], str]:
        """The drawing's edges for the file's edge in a list that names `named` (a support's or an edge load's): its own pair, or, for
        an edge of a run the drawing cuts at other places, every edge of the drawing's run where the list names every edge of the
        file's (the same stretch of outline, amendment 11); with the file's edges that answer covers, or why none."""
        found = self.edges.get((wall, edge))
        if found is not None:
            return [found], [(wall, edge)], ""
        for (own, edges), (drawn_wall, drawn_edges) in self.runs.items():
            if own != wall or edge not in edges:
                continue
            missing = [e for e in edges if (own, e) not in named]
            if missing:
                return [], [], (f"the edge {edge} of wall {wall} is part of a stretch of its outline that the drawing cuts at other places "
                                f"(its {', '.join(edges)} are the drawing's {', '.join(drawn_edges)} of wall {drawn_wall}), and the setup "
                                f"names it without {', '.join(missing)}: a setup along part of that stretch is not carried yet")
            return [(drawn_wall, e) for e in drawn_edges], [(own, e) for e in edges], ""
        return [], [], f"the edge {edge} of wall {wall} has no edge of the drawing at its place"

    def hole(self, wall: Any, hole: Any) -> tuple[tuple[str, str] | None, str]:
        found = self.holes.get((wall, hole))
        return (found, "") if found is not None else (None, f"the hole {hole} of wall {wall} has no hole of the drawing at its place")

    def flipped(self, wall: str) -> bool:
        """Whether the drawing's wall faces the other way from the file's: its side A is the file's side B."""
        old, new = self.file_walls[wall], self.drawn_walls[self.walls[wall]]
        if not old.get("normal") or not new.get("normal"):
            return False
        return float(np.dot(self.rotation @ np.asarray(old["normal"], dtype=float), np.asarray(new["normal"], dtype=float))) < 0

    def place(self, point: Any) -> np.ndarray:
        return self.rotation @ np.asarray(point, dtype=float) + self.shift

    def way(self, vector: Any) -> list[float]:
        return _rounded(self.rotation @ np.asarray(vector, dtype=float))

    def name(self, axis: str) -> tuple[str, float] | None:
        """A file axis's name (x, y, z, or a turn about one, rx ...) in the drawing's axes, with its sign."""
        turn = axis.startswith("r")
        found = self.axis.get(axis[1:] if turn else axis)
        return None if found is None else (("r" if turn else "") + found[0], found[1])

    def box(self, box: Any) -> list[list[float]] | None:
        if any(found is None for found in self.axis.values()):
            return None
        corners = np.array([self.place(c) for c in box])
        return [_rounded(corners.min(axis=0)), _rounded(corners.max(axis=0))]


def setup_onto_drawing(setup: dict[str, Any], part_map: dict[str, Any], motion: dict[str, Any], drawn: Drawn) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The setup stated on the file's map (`part_map`) carried onto `drawn`, the description's drawing that the proof found to be the
    file's part laid by `motion`, and what could not be carried (see the module). The setup given is not changed."""
    if not isinstance(setup, dict):
        raise RecipeRefused("A setup is a JSON object")
    onto = _Onto(part_map, drawn, motion)
    found = copy.deepcopy(setup)
    lost: list[dict[str, Any]] = []

    def gone(where: str, item: Any, says: str) -> None:
        ident = item.get("id") if isinstance(item, dict) else None
        lost.append({"in": where, "id": ident, "was": copy.deepcopy(item), "says": says[:1].upper() + says[1:]})

    listed = ("regions", "supports", "loads", "probes", "paths", "connections", "pieces", "refine")
    if onto.mirror:
        for key in listed:
            for item in setup.get(key) or []:
                gone(key, item, "the file is the drawing's mirror image, and a mirror turns every ply's angle the other way")
            if key in setup:
                found[key] = []
        return found, lost

    gmsh = _gmsh()
    owned = not gmsh.isInitialized()
    if owned:
        gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    try:
        surfaces = _Surfaces(gmsh, drawn)

        def on_wall(wall: str, point: Any) -> tuple[list[float] | None, str]:
            """A file's point of a wall at its place on the drawing's wall: moved, then laid on a flat wall's mid-surface."""
            new_wall = onto.walls[wall]
            moved = onto.place(point)
            old = onto.file_walls[wall]
            allowed = SAME_PART_MM + ON_WALL_MM + (float(old.get("thickness_mm") or 0.0) / 2 if old.get("drawn_as") in ("solid", "mid-surface") else 0.0)
            far = surfaces.distance(new_wall, moved)
            if far > allowed:
                return None, f"its point {_where(point)} of wall {wall} would be at {_where(moved)}, {far:.3g} mm off the drawing's wall {new_wall}"
            new = onto.drawn_walls[new_wall]
            if (new.get("shape") or {}).get("is") == "flat" and new.get("normal") and new.get("centre_mm"):
                normal = np.asarray(new["normal"], dtype=float)
                moved = moved - float((moved - np.asarray(new["centre_mm"], dtype=float)) @ normal) * normal
            return _rounded(moved), ""

        # pieces first: supports, edge loads and refines may name them
        pieces_kept: set[str] = set()
        pieces = []
        for item in setup.get("pieces") or []:
            moved, why = dict(item), ""
            if "hole" in item:
                hole, why = onto.hole(item["wall"], item["hole"])
                if hole is not None:
                    moved["wall"], moved["hole"] = hole
            else:
                edge, why = onto.edge(item["wall"], item["edge"])
                if edge is not None:
                    moved["wall"], moved["edge"] = edge
            if not why and item.get("within_mm") is not None:
                box = onto.box(item["within_mm"])
                if box is None:
                    why = f"its box {item['within_mm']} lies along the file's axes, which the drawing's axes are not"
                else:
                    moved["within_mm"] = box
            if why:
                gone("pieces", item, why)
                continue
            pieces_kept.add(item["id"])
            pieces.append(moved)

        def pairs(listed_pairs: list) -> tuple[list | None, str]:
            out: list[dict] = []
            named = {(entry["wall"], entry["edge"]) for entry in listed_pairs if "piece" not in entry}
            covered: set[tuple[Any, Any]] = set()
            for entry in listed_pairs:
                if "piece" in entry:
                    if entry["piece"] not in pieces_kept:
                        return None, f"its piece {entry['piece']} is not carried"
                    out.append(dict(entry))
                    continue
                if (entry["wall"], entry["edge"]) in covered:  # an edge of a run already carried whole
                    continue
                edges, done, why = onto.along(entry["wall"], entry["edge"], named)
                if why:
                    return None, why
                covered.update(done)
                out += [{"wall": wall, "edge": edge} for wall, edge in edges if {"wall": wall, "edge": edge} not in out]
            return out, ""

        def walls(listed_walls: list) -> tuple[list | None, str]:
            out = []
            for wall in listed_walls:
                new_wall, why = onto.wall(wall)
                if new_wall is None:
                    return None, why
                out.append(new_wall)
            return out, ""

        if "regions" in setup:
            regions = []
            for item in setup["regions"] or []:
                on, why = walls(item.get("walls") or [])
                if on is not None:
                    turned = [wall for wall in item.get("walls") or [] if onto.flipped(wall)]
                    if turned:
                        why = (f"region {item.get('id')}'s wall {turned[0]} faces the other way in the drawing, and a region's plies are "
                               "listed from side A")
                if why:
                    gone("regions", item, why)
                    continue
                moved = {**item, "walls": on}
                if item.get("zero_degrees") is not None:
                    moved["zero_degrees"] = onto.way(item["zero_degrees"])
                regions.append(moved)
            found["regions"] = regions
        if "supports" in setup:
            supports = []
            for item in setup["supports"] or []:
                on, why = pairs(item.get("on") or [])
                moved = {**item, "on": on}
                if on is not None and item.get("holds") == "held":
                    named = [onto.name(f) for f in item.get("freedoms") or []]
                    if any(n is None for n in named):
                        why = f"its freedoms {', '.join(item.get('freedoms') or [])} name the file's axes, which the drawing's axes are not"
                    else:
                        moved["freedoms"] = [n[0] for n in named]
                if on is not None and not why and item.get("holds") == "symmetry":
                    named = onto.name(str(item.get("normal")))
                    if named is None:
                        why = f"its symmetry plane's normal {item.get('normal')} is a file's axis, which no axis of the drawing is"
                    else:
                        moved["normal"] = named[0]
                if on is not None and not why and item.get("moves_mm") is not None:
                    moved["moves_mm"] = onto.way(item["moves_mm"])
                if on is None or why:
                    gone("supports", item, why)
                else:
                    supports.append(moved)
            found["supports"] = supports
        if "loads" in setup:
            loads = []
            for item in setup["loads"] or []:
                kind = item.get("is")
                moved, why = dict(item), ""
                if kind == "point force":
                    new_wall, why = onto.wall(item["wall"])
                    if new_wall is not None:
                        place, why = on_wall(item["wall"], item["at_mm"])
                        moved.update(wall=new_wall, at_mm=place, force_N=onto.way(item["force_N"]))
                elif kind in ("edge force", "edge moment"):
                    on, why = pairs(item.get("on") or [])
                    moved["on"] = on
                    for key in ("force_N", "moment_N_mm"):
                        if item.get(key) is not None:
                            moved[key] = onto.way(item[key])
                else:  # pressure, acceleration: walls
                    on, why = walls(item.get("on") or [])
                    moved["on"] = on
                    if on is not None and item.get("acceleration_m_s2") is not None:
                        moved["acceleration_m_s2"] = onto.way(item["acceleration_m_s2"])
                    if on is not None and item.get("pushes_on") in ("side_a", "side_b"):
                        turned = {onto.flipped(wall) for wall in item.get("on") or []}
                        if len(turned) > 1:
                            why = "its walls face different ways in the drawing, so no one side of them is the side it pushes on"
                        elif turned == {True}:
                            moved["pushes_on"] = "side_b" if item["pushes_on"] == "side_a" else "side_a"
                    if on is not None and isinstance(item.get("acts"), dict):
                        moved["acts"] = {**item["acts"], "along": onto.way(item["acts"]["along"])}
                    if on is not None and isinstance(item.get("varies"), list):
                        varies = []
                        for entry in item["varies"]:
                            along = onto.way(entry["along"])
                            ahead = float(onto.shift @ np.asarray(along, dtype=float)) / float(np.linalg.norm(along))
                            varies.append({**entry, "along": along, "points": [[round(float(s) + ahead, 6), f] for s, f in entry["points"]]})
                        moved["varies"] = varies
                if why:
                    gone("loads", item, why)
                else:
                    loads.append(moved)
            found["loads"] = loads
        for key in ("probes", "paths"):
            if key not in setup:
                continue
            kept = []
            for item in setup[key] or []:
                new_wall, why = onto.wall(item["wall"])
                moved = dict(item, wall=new_wall)
                if new_wall is not None:
                    for field in ("at_mm",) if key == "probes" else ("from_mm", "to_mm"):
                        place, why = on_wall(item["wall"], item[field])
                        if why:
                            break
                        moved[field] = place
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
                    hole, why = onto.hole(item["wall"], item["hole"])
                    if hole is not None:
                        moved["wall"], moved["hole"] = hole
                else:
                    edge, why = onto.edge(item["wall"], item["edge"])
                    if edge is not None:
                        moved["wall"], moved["edge"] = edge
                if why:
                    gone("refine", item, why)
                else:
                    refine.append(moved)
            found["refine"] = refine
    finally:
        if owned:
            gmsh.finalize()
        elif "surfaces" in locals():
            gmsh.model.setCurrent(surfaces.model)
            gmsh.model.remove()
    return found, lost


def _rounded(point: Any) -> list[float]:
    return [round(float(v), 6) + 0.0 for v in point]


def _where(point: Any) -> str:
    return "[" + ", ".join(f"{float(v):.6g}" for v in point) + "] mm"
