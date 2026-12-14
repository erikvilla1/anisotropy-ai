"""Any flat part read from a file, rebuilt as building moves whose numbers are named sizes (ADR-0226).

A customer's STEP file holds a shape and no sizes: no history, no parameters, nothing an engineer can change by name. The design
library (ADR-0214, ADR-0215) gives sizes to a part that is one of its designs. This module gives them to any part of the kind it reads:
it writes the part's own description (`anisotropy.drawn-part.v2`, `part_recipe`) from what the reader traced of it (`part_map`, each
flat wall's `loops`), so that every number of the description is a named size or follows from one, and the description drawn again
is the same part (`prove`).

What it reads today is one flat wall, drawn as a solid of one thickness or as a surface: a sheet whose outline is a rectangle, a
polygon of straight edges, a circle or a NACA four-digit airfoil, its corners sharp or rounded, with holes that are round, slots,
rectangles or polygons, their corners sharp or rounded alike (ADR-0226 amendments 2 and 3); and flat walls of a file of surfaces joined
edge to edge as a tree (a bracket, a channel, a Z or a hat section): the wall at the middle is the sheet, every other wall a flange,
a rectangle along a straight side of the wall it stands on (amendment 4), the whole of it or part of it (a tab, amendment 7); and the
same walls joined by round bends, drawn as a solid of one thickness (read at its mid-surfaces) or as surfaces, rebuilt as the part
drawn sharp with each bend's radius a size (amendment 5); a flange's holes placed in its own axes (amendment 6); and walls of a file of
surfaces standing on each other (a tee), each a rectangle as long as the others, as one section swept along the part (`_section`,
amendment 15), a wall stopping short of the part's ends standing where the wall under it runs (amendment 21: a stiffener running
out), with holes in its walls placed in each wall's own axes (amendment 16), a wall drawn in two pieces where another
stands (amendment 17) and flat walls closing round a cell at corners (amendment 18: a box beam, a box with a web inside it); and the
same walls drawn as a solid, meeting sharp (machined, extruded or welded: a T, an I, an angle, a box, amendment 19), read at their
mid-surfaces as a surface model drawn sharp meets (`_carried`, `part_recipe.as_mid_surface`). A solid whose walls meet both at bends
and sharp, curved walls that close round (a tube), walls that meet along part of a side of each, an outline of curves that is no
four-digit airfoil or an arc that is not a rounded corner is said not to be read yet, never guessed.

How a description is written (`rebuild`):

- The part's own axes: z is the way its side A faces (`normal`), y the way it runs (`along`), x across it (y x z), so x, y, z turn as
  the right hand does; the origin is the corner of the box round its outline where x and y are least (a circle's centre for a round
  part). `motion` lays a place of the file in these axes: place = rotation x (place in the file) + shift_mm.
- The outline: a rectangle by its `width_mm` (across x) and `length_mm` (along y); a circle by its `diameter_mm`; a polygon by its
  corners, each coordinate the place it shares with other corners: the least x is 0, the largest `width_mm`, every other place across
  x a size of its own (`step_x1_mm`, ...), and the same along y. So one size moves every corner on one line, as an engineer moves an
  edge. A rounded corner is an arc between two sides that runs on from both: its corner is where those sides would meet, as a
  drawing dimensions it, and its radius a size: `corner_radius_mm` for an outside corner, `inside_corner_radius_mm` for an inside one,
  one size for the corners rounded alike (a letter each where corners of one kind are rounded to several radii, `corner_a_radius_mm`,
  in the order met going round from the corner nearest the origin). A rectangle rounded alike at all four corners stays a rectangle.
  An outline of curves is an airfoil (`_airfoil`): the NACA four-digit airfoil, drawn as its definition draws it (each surface laid
  off square to the camber line), that lies within `AIRFOIL_SHARE` of its chord of every point traced, by its digits and `chord_mm`;
  a chord found by fitting alone is stated round where the file cannot tell it from the round one (`_round_chord`);
  the axes then have their origin at its nose, x along its chord and y toward its upper surface, as the description draws an airfoil.
- The flanges (`_flanges`): each wall standing on the sheet, or on a flange, as the wall it stands on and which straight side, its
  height from that side and its angle from that wall's plane, turned toward that wall's side A or away from it, as the description
  draws a flange. Flanges of one height and angle, along whole sides or along parts of sides of one length, are one family:
  `flange_height_mm` and `flange_angle_degrees` for one flange, `flanges_height_mm` and `flanges_angle_degrees` where several
  share them, a letter each where there are several families (`flange_a_height_mm`, ...), in the order they are built. The point
  that names the side a flange stands on is a sum of the sizes that place that side, so the flange follows its side when a size
  changes. The wall each other wall stands on is the one whose side it shares only part of (a tab stands on its sheet), so the base
  is the wall at the middle of those it can be. A flange along part of a side (amendment 7) is its family's `flange_length_mm`
  long, its middle placed along the side from the end its holes' u runs from: half the side where it is centred, half its own
  length where it runs to that end, the side less half its length where it runs to the other, else `flange_along_mm` (in a family
  of several, `flanges_along_mm`, `flanges_along_2_mm`, ... for each place). A bent tab's sheet is notched under its bend; folded
  sharp, the notch is gone. A tab as a CAD program draws it (`_set_in`, amendment 12) stands in from its sheet's edge, the sheet
  beside it reaching past the line the walls meet on (half the thickness, where the tab's outside face is flush with the edge),
  with a bend relief beside each end of it: its `tab_inset_mm`, and its reliefs' `relief_width_mm` along the edge and
  `relief_depth_mm` into the sheet from that line (letters where tabs differ, `tab_inset_a_mm`, `relief_a_width_mm`, ...), the
  sheet's outline read as the edge it stands in from; a relief whose end is a half circle as wide as it is "obround" (amendment 13),
  its depth to the bottom of that round. A sheet notched otherwise is read as its outline's own corners.
- The bends (`_sharpened`): each wall curved one way between two flat walls, tangent to both along their whole edges, is folded into
  the corner where the two walls' planes meet, so heights and widths are those of the part drawn sharp at the middle of the wall's
  thickness (not the outside mould lines a sheet-metal drawing often uses); its radius there is `bend_radius_mm` where all
  bends share it, `bend_a_radius_mm`, `bend_b_radius_mm`, ... in the order the flanges are built where they differ.
- The holes: those of one shape are one family (round holes of one diameter, slots of one length, width and angle, ...); each family's
  shape is its sizes (`hole_diameter_mm`, `slot_length_mm`, `cutout_width_mm`, `cutout_corner_radius_mm`, ...). A family's holes are placed as a row (equal
  steps along a line: the first one's place, its step, its `count`), a grid (rows of one count and step, the rows equal steps apart: one
  cutout per row, each row's place the first row's plus a whole number of `row_pitch_mm`) or one by one. A place where a hole is
  centred on the part (half its width or length) follows that size; a place another hole family already sizes is that size again;
  a step another row already sizes is that size again. A hole in a flange (amendment 6) is placed in the flange's own axes, as the
  description draws it: `along_mm` along the edge it stands on, from the end that edge runs from toward +z, else +y, else +x, and
  `up_mm` up it from that edge (from where the walls would meet drawn sharp), each half the edge's length or the flange's height where
  it is centred; a hole in a wall of a section (amendment 16) is placed in that wall's own axes as the description draws it: `along_mm`
  along the part from where it starts, and `across_mm` across the wall from its end where its segment runs toward +z, else +x, each
  half the part's length or the wall's width where it is centred (the wall's width as the sizes that place its ends make it); a family
  of holes is one shape whatever wall each is in, and its places on each wall are its rows there. An arc cut
  in two or more pieces, as the description's own slot is drawn, is read as one. A hole of a part cut to an airfoil whose centre lies
  on its camber line (amendment 23, `_on_camber`) is placed `from` it (ADR-0213 amendment 5): its x along the chord, its y 0 from the
  camber line, so it stays on that line as the airfoil's camber, thickness or chord changes; holes so placed in equal steps along the
  chord are a row whatever the line's curve.
- Names say what each size is, so that the API can say it in words from the name alone (`rebuilt_part.size_role`, ADR-0226): a kind
  of hole (`hole`, `slot`, `cutout`), a letter when the part has more than one family of that kind, a number when a family is placed
  in more than one row or one by one, then what it is.

Nothing here is a tolerance on a result: `SAME_MM` is how close two places of the file are to be one place, `SAME_PART_MM` how near
the description drawn again must lie to the file for its sizes to be offered (`part_fit.SAME_PART_MM`).
"""

from __future__ import annotations

import copy
import functools
import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

SCHEMA = "anisotropy.drawn-part.v2"
SAME_MM = 1e-3  # two places, sizes or steps of a part closer than this are one: the map states its places to a nanometre
SAME_DEGREES = 1e-3  # two angles closer than this are one
AIRFOIL_SHARE = 5e-4  # an outline of curves is a NACA four-digit airfoil when every point traced lies this share of its chord from it
AIRFOIL_STATIONS = 1001  # chord stations of a NACA airfoil's surface a traced point is measured from (closer at the nose)
SHARP_DEGREES = 30.0  # where an outline of curves turns this much or more between two pieces, it has a corner: a closed trailing edge
TANGENT_DEGREES = 0.1  # an arc between two sides that runs on from each within this is a rounded corner (drawn again, the proof decides)
HALF_TURN = 180.0
DIGITS = 4  # a size is stated to a tenth of a micrometre
MOST_WALLS = 12  # walls of a part rebuilt as a sheet and the flanges on it
SAME_PART_MM = 0.01  # how near the description drawn again must lie to the file for its sizes to be offered (part_fit's)
KIND_ORDER = ("round", "slot", "rectangle", "polygon", "notch")
# a notch: a rectangle cut into an airfoil's surface, centred on it (amendment 23), by its width along the chord and its depth
KIND_WORD = {"round": "hole", "slot": "slot", "rectangle": "cutout", "polygon": "cutout", "notch": "notch"}
PLATE = "plate"

__all__ = ["SAME_PART_MM", "Rebuilt", "prove", "rebuild", "rebuild_part", "size_unit"]


class _NotRead(Exception):
    """Why the part cannot be rebuilt, as one sentence."""


@dataclass(frozen=True)
class Rebuilt:
    """A part rebuilt as building moves: `description` (`anisotropy.drawn-part.v2`) at the part's sizes, `sizes` each named size with
    its value and its unit, `motion` laying the file in the description's axes, and `notes` what the description leaves to the setup
    (a solid's thickness); or no description, with `reasons` saying why."""

    description: dict[str, Any] | None
    sizes: tuple[dict[str, Any], ...] = ()
    motion: dict[str, Any] | None = None
    notes: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()


# --- reading the part ------------------------------------------------------------------------------------------------------------

def _vector(value: Any, what: str) -> np.ndarray:
    if not isinstance(value, list) or len(value) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value):
        raise _NotRead(f"{what} is not three finite numbers")
    return np.asarray(value, dtype=float)


def _checked(wall: Any, what: str) -> dict[str, Any]:
    """A flat wall of one thickness whose outline was traced, or why it is not one."""
    if not isinstance(wall, dict) or (wall.get("shape") or {}).get("is") != "flat":
        raise _NotRead(f"{what} is curved, and a part is rebuilt into named sizes from flat walls today")
    if wall.get("drawn_as") == "solid" and wall.get("constant_thickness") is not True:
        raise _NotRead(f"{what}'s thickness changes across it, and a part is rebuilt into named sizes from walls of one thickness")
    if not isinstance(wall.get("loops"), list) or not wall["loops"]:
        raise _NotRead(f"{what}'s outline could not be traced from the file (read it again: a file read before outlines were traced has "
                       "none)")
    return wall


Bends = dict[frozenset[str], float]  # each bend's radius at the mid-surface, by the two flat walls it joins
_JOIN_WORDS = {"smooth": "run on from each other in one plane (one wall drawn in pieces)", "crossing": "pass through each other"}


def _walls(part_map: Any) -> tuple[dict[str, Any], list[tuple[dict[str, Any], dict[str, Any]]], Bends]:
    """The wall a part is drawn from first (its base) and every other wall with the wall it stands on, in the order they are built: one
    flat wall alone, or flat walls joined edge to edge as a tree (ADR-0226 amendment 4), the base the wall at its middle (fewest joins
    from it to the farthest wall), then the one with most holes, then the largest; walls joined by bends as the part drawn sharp, with
    each bend's radius (`_sharpened`, amendment 5). Anything else is said, never guessed."""
    if not isinstance(part_map, dict) or not isinstance(part_map.get("walls"), list) or not part_map["walls"]:
        raise _NotRead("The part map holds no walls")
    for body in part_map.get("bodies") or []:
        if isinstance(body, dict) and body.get("is") not in ("walls", "surfaces"):
            raise _NotRead("Part of the file is not a wall (a block, or faces no wall explains), so the part cannot be rebuilt from its walls")
    walls = part_map["walls"]
    if len(walls) == 1:
        return _checked(walls[0], "Its wall"), [], {}
    if len(walls) > MOST_WALLS:
        raise _NotRead(f"The part has {len(walls)} walls, and a part is rebuilt from at most {MOST_WALLS}")
    part_map, bends = _sharpened(part_map)
    walls = part_map["walls"]
    by_id = {}
    for wall in walls:
        ident = wall.get("id") if isinstance(wall, dict) else None
        by_id[str(ident)] = _checked(wall, f"Its wall {ident}")
    near: dict[str, list[str]] = {ident: [] for ident in by_id}
    for join in part_map.get("wall_joins") or []:
        a, b = (str(join.get(k)) for k in ("wall", "with")) if isinstance(join, dict) else ("", "")
        if a not in by_id or b not in by_id:
            raise _NotRead("The part map's joins name walls it does not hold")
        kind = join.get("is")
        if kind != "corner":
            raise _NotRead(f"Its walls {a} and {b} {_JOIN_WORDS.get(kind, f'meet as a {kind}')}, which is not rebuilt yet")
        near[a].append(b)
        near[b].append(a)

    def reach(start: str) -> dict[str, int]:  # how many joins from `start` each wall is
        found, edge = {start: 0}, [start]
        while edge:
            nxt = []
            for w in edge:
                for n in sorted(near[w]):
                    if n not in found:
                        found[n] = found[w] + 1
                        nxt.append(n)
            edge = nxt
        return found

    if len(reach(next(iter(by_id)))) != len(by_id):
        raise _NotRead("Its walls are not all joined into one part (sheets laid on each other, or apart), and a part is rebuilt from "
                       "walls joined at their edges today")
    if sum(len(n) for n in near.values()) // 2 != len(by_id) - 1:
        raise _NotRead("Its walls close round on themselves (a tube, a box or a ring of walls), which is not rebuilt yet")
    holes = lambda ident: sum(1 for lp in by_id[ident]["loops"] if isinstance(lp, dict) and lp.get("is") == "hole")  # noqa: E731

    def stands_on(start: str) -> bool:  # each wall, built out from `start`, stands along a whole side of its own (amendment 7)
        found, edge = {start}, [start]
        while edge:
            nxt = []
            for parent in edge:
                for child in near[parent]:
                    if child not in found:
                        if _part_of_side(by_id[child], by_id[parent]):
                            return False
                        found.add(child)
                        nxt.append(child)
            edge = nxt
        return True

    bases = [i for i in by_id if stands_on(i)]
    if not bases:
        raise _NotRead("Its walls meet along part of a side of each, and a flange stands along a whole side of its own today")
    base = min(bases, key=lambda i: (max(reach(i).values()), -holes(i), -float(by_id[i].get("area_mm2") or 0), i))
    order, done, edge = [], {base}, [base]
    while edge:
        nxt = []
        for parent in edge:
            for child in sorted(near[parent]):
                if child not in done:
                    done.add(child)
                    order.append((by_id[child], by_id[parent]))
                    nxt.append(child)
        edge = nxt
    return by_id[base], order, bends


def _part_of_side(wall: dict[str, Any], other: dict[str, Any]) -> bool:
    """Whether the edge a wall shares with another is only part of a straight side of it: a straight piece of its outline that is a
    piece of the other's, with a piece beside it running straight on (a tab on a sheet is part of the sheet's side, its own whole)."""
    mine = [pc for pc in _outline_pieces(wall) if isinstance(pc, dict)]
    theirs = [(_vector(pc.get("from_mm"), "A piece's start"), _vector(pc.get("to_mm"), "A piece's end"))
              for pc in _outline_pieces(other) if isinstance(pc, dict) and pc.get("is") == "line"]

    def run(piece: dict[str, Any]) -> np.ndarray | None:
        if piece.get("is") != "line":
            return None
        a, b = _vector(piece.get("from_mm"), "A piece's start"), _vector(piece.get("to_mm"), "A piece's end")
        return _way(b - a) if float(np.linalg.norm(b - a)) > SAME_MM else None

    for k, piece in enumerate(mine):
        own = run(piece)
        if own is None:
            continue
        a, b = _vector(piece.get("from_mm"), "A piece's start"), _vector(piece.get("to_mm"), "A piece's end")
        if not any(min(np.linalg.norm(a - c) + np.linalg.norm(b - d), np.linalg.norm(a - d) + np.linalg.norm(b - c)) <= 2 * SAME_MM
                   for c, d in theirs):
            continue
        beside = [run(mine[k - 1]), run(mine[(k + 1) % len(mine)])]
        return any(way is not None and _runs_on(way, own) for way in beside)
    return False


def _carried(part_map: Any) -> Any:
    """A part of solid walls meeting sharp (a T, an I, an angle, a box: machined, extruded or welded) as its mid-surfaces read it
    (amendment 19, `part_recipe.as_mid_surface`): each wall's side at a join carried to the other wall's mid-surface, as a surface
    model drawn sharp meets there, a wall standing inside another's outline its stem (a tee), a blade through a skin a cross of four
    pieces (amendment 22). The map as it is where no solid's walls meet sharp; a solid whose walls cannot be so carried is said."""
    from .part_recipe import as_mid_surface

    if not isinstance(part_map, dict):
        return part_map
    joins = [j for j in part_map.get("wall_joins") or [] if isinstance(j, dict)]
    solids = [b for b in part_map.get("bodies") or [] if isinstance(b, dict) and b.get("is") == "walls" and len(b.get("walls") or []) > 1]
    sharp = [j for body in solids for j in joins if {j.get("wall"), j.get("with")} <= set(body["walls"]) and j.get("is") != "smooth"]
    if not sharp:
        return part_map
    if any(j.get("is") == "smooth" for body in solids for j in joins if {j.get("wall"), j.get("with")} <= set(body["walls"])):
        raise _NotRead(f"Its walls {sharp[0]['wall']} and {sharp[0]['with']} meet sharp in a solid whose other walls meet at bends, "
                       "which is not rebuilt yet")
    carried = as_mid_surface(part_map)
    if any(isinstance(b, dict) and b.get("is") == "walls" and len(b.get("walls") or []) > 1 for b in carried.get("bodies") or []):
        raise _NotRead(f"Its walls {sharp[0]['wall']} and {sharp[0]['with']} meet at a sharp {sharp[0].get('is')} in a solid, and such a "
                       "solid is rebuilt where its walls are each flat, of one thickness and edged straight, and each two meet once, "
                       "at a corner, one standing on the other inside its outline, or as a blade through a skin")
    return carried


def _thick(part_map: Any) -> tuple[str, ...]:
    """What the sizes of a solid of walls meeting sharp are (amendment 19): its walls' mid-surfaces', where they meet drawn sharp."""
    if not isinstance(part_map, dict):
        return ()
    solids = {w for b in part_map.get("bodies") or [] if isinstance(b, dict) and b.get("is") == "walls" and len(b.get("walls") or []) > 1
              for w in b.get("walls") or []}
    joins = part_map.get("wall_joins") or []
    if not solids or not any(isinstance(j, dict) and j.get("is") != "smooth" and j.get("wall") in solids for j in joins):
        return ()
    found = sorted({float(w["thickness_mm"]) for w in part_map.get("walls") or []
                    if isinstance(w, dict) and w.get("id") in solids and isinstance(w.get("thickness_mm"), (int, float))}, reverse=True)
    if not found:
        return ()
    said = f"{found[0]:g}" if len(found) == 1 else ", ".join(f"{t:g}" for t in found[:-1]) + f" and {found[-1]:g}"
    return (f"The file's walls are {said} mm thick. The sizes are their mid-surfaces', where the walls meet drawn sharp: the layup "
            "gives the thickness.",)


def _sharpened(part_map: dict[str, Any]) -> tuple[dict[str, Any], Bends]:
    """A part whose flat walls are joined by bends as the same part drawn sharp (ADR-0226 amendment 5), and each bend's radius: a solid
    first carried to its mid-surfaces (`part_recipe.as_mid_surface`); then each bend, a wall curved one way joined smoothly to two flat
    walls, gone, those two walls' outlines carried out along it to the edge where their mid-surfaces meet (by its radius times the
    tangent of half its turn) and the two joined there at the angle the bend turns, as the description draws a bent flange. A solid
    whose walls meet at sharp corners, or a bend that is not round and tangent to both its walls, is said, never guessed."""
    from .part_recipe import as_mid_surface

    joins = [j for j in part_map.get("wall_joins") or [] if isinstance(j, dict)]
    solids = [b for b in part_map.get("bodies") or [] if isinstance(b, dict) and b.get("is") == "walls" and len(b.get("walls") or []) > 1]
    for body in solids:
        inside = set(body["walls"])
        sharp = next((j for j in joins if j.get("wall") in inside and j.get("with") in inside and j.get("is") != "smooth"), None)
        if sharp is not None:
            raise _NotRead(f"Its walls {sharp['wall']} and {sharp['with']} meet at a sharp {sharp.get('is')} in a solid (a welded or "
                           "machined part), and a solid of several walls is rebuilt when they are joined by bends today")
    if solids:
        part_map = as_mid_surface(part_map)
        if any(isinstance(b, dict) and b.get("is") == "walls" and len(b.get("walls") or []) > 1 for b in part_map.get("bodies") or []):
            raise _NotRead("It is a solid of several walls whose bends are not each a round bend of one thickness between two flat walls, "
                           "which is not rebuilt yet")
    else:
        part_map = copy.deepcopy(part_map)
    walls = {str(w.get("id")): w for w in part_map["walls"] if isinstance(w, dict)}
    joins = [j for j in part_map.get("wall_joins") or [] if isinstance(j, dict)]
    flat = {i for i, w in walls.items() if (w.get("shape") or {}).get("is") == "flat"}
    bends: Bends = {}
    gone: set[str] = set()
    for ident, wall in walls.items():
        meets = [j for j in joins if ident in (j.get("wall"), j.get("with"))]
        others = [str(j["with"] if j["wall"] == ident else j["wall"]) for j in meets]
        if ((wall.get("shape") or {}).get("is") != "curved one way" or len(meets) != 2 or any(j.get("is") != "smooth" for j in meets)
                or any(o not in flat for o in others) or len(set(others)) != 2):
            continue
        one, two = (walls[o] for o in others)
        axis = _way(_vector(wall.get("along"), f"The way its bend {ident} runs"))
        centre = _vector(wall.get("centre_mm"), f"Its bend {ident}'s centre")
        seam_one, seam_two = _seam(one, axis, centre), _seam(two, axis, centre)
        what = f"Its bend {ident}, between {others[0]} and {others[1]},"
        if seam_one is None or seam_two is None:
            raise _NotRead(f"{what} does not end along a straight edge of each, which is not rebuilt yet")
        (k1, a1, b1), (k2, a2, b2) = seam_one, seam_two
        normals = [_vector(w.get("normal"), "A wall's facing") for w in (one, two)]
        system = np.vstack([*normals, axis])
        if abs(float(np.linalg.det(system))) < 1e-9:
            raise _NotRead(f"{what} joins two walls in one plane, which is not rebuilt yet")
        sharp = np.linalg.solve(system, [float(normals[0] @ _vector(one.get("centre_mm"), "A wall's centre")),
                                         float(normals[1] @ _vector(two.get("centre_mm"), "A wall's centre")), float(a1 @ axis)])
        start_two = a2 + float((a1 - a2) @ axis) * axis
        back_one, back_two = float(np.linalg.norm(sharp - a1)), float(np.linalg.norm(sharp - start_two))
        turn = math.acos(max(-1.0, min(1.0, float((sharp - a1) @ (start_two - sharp)) / max(back_one * back_two, 1e-300))))
        stated = float(np.mean((wall.get("shape") or {}).get("radius_mm") or [0.0]))
        radius = back_one / math.tan(turn / 2) if turn > 0 else 0.0
        if (abs(back_one - back_two) > SAME_MM or abs(float((a1 - a2) @ axis)) > SAME_MM or abs(float((b1 - b2) @ axis)) > SAME_MM
                or abs(radius - stated) > SAME_MM):
            raise _NotRead(f"{what} is not a round bend tangent to both of them along their whole edges, which is not rebuilt yet")
        for other, k, start in ((one, k1, a1), (two, k2, start_two)):
            _carry_out(other, k, sharp - start, what)
        bends[frozenset(others)] = radius
        joins = [j for j in joins if j not in meets] + [{"wall": others[0], "with": others[1], "is": "corner",
                                                          "angle_degrees": math.degrees(turn), "length_mm": float(np.linalg.norm(b1 - a1))}]
        gone.add(ident)
    part_map["walls"] = [w for w in part_map["walls"] if not (isinstance(w, dict) and str(w.get("id")) in gone)]
    part_map["wall_joins"] = joins
    return part_map, bends


def _outline_pieces(wall: dict[str, Any]) -> list[dict[str, Any]]:
    outer = [lp for lp in wall.get("loops") or [] if isinstance(lp, dict) and lp.get("is") == "outline"]
    return outer[0].get("pieces") or [] if len(outer) == 1 else []


def _seam(wall: dict[str, Any], axis: np.ndarray, near: np.ndarray) -> tuple[int, np.ndarray, np.ndarray] | None:
    """The straight piece of a wall's outline along a bend (running its way, beside the bend's middle, the nearest such to the bend's
    centre; a wall notched under a bend along part of its side has others along it, beyond the bend's ends): its place in the outline
    and its ends, first the one less far along."""
    found = []
    middle = float(near @ axis)
    for k, piece in enumerate(_outline_pieces(wall)):
        if not isinstance(piece, dict) or piece.get("is") != "line":
            continue
        a, b = _vector(piece.get("from_mm"), "A piece's start"), _vector(piece.get("to_mm"), "A piece's end")
        if abs(float((b - a) @ axis)) < math.cos(math.radians(TANGENT_DEGREES)) * float(np.linalg.norm(b - a)):
            continue
        if not min(float(a @ axis), float(b @ axis)) - SAME_MM <= middle <= max(float(a @ axis), float(b @ axis)) + SAME_MM:
            continue
        off = (near - a) - float((near - a) @ axis) * axis
        found.append((float(np.linalg.norm(off)), k, *sorted((a, b), key=lambda p: float(p @ axis))))
    return min(found, key=lambda f: f[0])[1:] if found else None


def _carry_out(wall: dict[str, Any], k: int, by: np.ndarray, what: str) -> None:
    """A wall's outline carried out across its piece k by `by` (square to it), the straight pieces beside it lengthened to meet it (or
    gone, where they were the sides of a notch under a bend along part of a side, as deep as the strip), an arc beside it leaving it
    square (a round-ended bend relief whose round starts where the bend ends, ADR-0226 amendment 13) met by a straight piece of the
    strip's width, and its area and centre with the strip added."""
    pieces = _outline_pieces(wall)
    n = len(pieces)
    reach = float(np.linalg.norm(by))
    if reach <= SAME_MM:
        return
    out = by / reach
    square = math.cos(math.radians(TANGENT_DEGREES))
    normal = _way(_vector(wall.get("normal"), "A wall's facing"))
    met: list[bool] = []  # each side met by a new straight piece, not lengthened
    for side, toward in ((pieces[(k - 1) % n], 1.0), (pieces[(k + 1) % n], -1.0)):
        a, b = _vector(side.get("from_mm"), "A piece's start"), _vector(side.get("to_mm"), "A piece's end")
        if n >= 3 and side.get("is") == "line" and abs(float((b - a) @ out)) >= square * float(np.linalg.norm(b - a)):
            met.append(False)
        elif n >= 3 and side.get("is") == "arc" and float(_arc_way(side, normal, b if toward > 0 else a) @ out) * toward >= square:
            met.append(True)  # it runs into the seam along `out` (the piece before) or away from it (the piece after)
        else:
            raise _NotRead(f"{what} ends where the edges beside it are not straight and square to it, which is not rebuilt yet")
    seam = pieces[k]
    a, b = _vector(seam["from_mm"], "A piece's start"), _vector(seam["to_mm"], "A piece's end")
    length = float(np.linalg.norm(b - a))
    seam["from_mm"], seam["to_mm"] = [float(v) for v in a + by], [float(v) for v in b + by]
    if met[1]:
        pieces.insert(k + 1, {"is": "line", "from_mm": seam["to_mm"], "to_mm": [float(v) for v in b]})
    else:
        pieces[(k + 1) % len(pieces)]["from_mm"] = seam["to_mm"]
    if met[0]:
        pieces.insert(k, {"is": "line", "from_mm": [float(v) for v in a], "to_mm": seam["from_mm"]})
    else:
        pieces[(k - 1) % len(pieces)]["to_mm"] = seam["from_mm"]
    pieces[:] = [pc for pc in pieces if pc.get("is") != "line" or float(np.linalg.norm(_vector(pc["to_mm"], "A piece's end")
                                                                                       - _vector(pc["from_mm"], "A piece's start"))) > SAME_MM]
    area = float(wall.get("area_mm2") or 0.0)
    strip = reach * length
    centre = _vector(wall.get("centre_mm"), "A wall's centre")
    wall["centre_mm"] = [float(v) for v in (area * centre + strip * ((a + b) / 2 + by / 2)) / (area + strip)]
    wall["area_mm2"] = area + strip


@dataclass
class _Frame:
    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    origin: np.ndarray = field(default_factory=lambda: np.zeros(2))
    depth: float = 0.0

    def flat(self, point: Any) -> np.ndarray:
        p = np.asarray(point, dtype=float)
        return np.asarray([float(p @ self.x), float(p @ self.y)]) - self.origin

    def turn(self, towards: np.ndarray) -> None:
        """Turn x about z to point at `towards` (a place in these axes, from the origin), keeping the origin where it lies."""
        middle = self.origin[0] * self.x + self.origin[1] * self.y
        way = towards / float(np.linalg.norm(towards))
        x = way[0] * self.x + way[1] * self.y
        self.x, self.y = x / float(np.linalg.norm(x)), np.cross(self.z, x) / float(np.linalg.norm(x))
        self.origin = np.asarray([float(middle @ self.x), float(middle @ self.y)])

    def flip(self) -> None:
        """Turn the axes half a turn about x: y and z the other way, the origin where it lies."""
        self.y, self.z = -self.y, -self.z
        self.origin = np.asarray([self.origin[0], -self.origin[1]])
        self.depth = -self.depth

    def place(self, point: Any) -> np.ndarray:
        """A place of the file in the description's axes, x, y and z."""
        p = np.asarray(point, dtype=float)
        return np.asarray([float(p @ self.x) - self.origin[0], float(p @ self.y) - self.origin[1], float(p @ self.z) - self.depth])

    def way(self, direction: Any) -> np.ndarray:
        d = np.asarray(direction, dtype=float)
        return np.asarray([float(d @ self.x), float(d @ self.y), float(d @ self.z)])

    def motion(self) -> dict[str, Any]:
        rotation = np.vstack([self.x, self.y, self.z])
        shift = -np.asarray([self.origin[0], self.origin[1], self.depth])
        return {"rotation": [[round(float(v), 9) + 0.0 for v in line] for line in rotation], "shift_mm": [_n(v) for v in shift]}


def _frame(wall: dict[str, Any]) -> _Frame:
    z = _vector(wall.get("normal"), "The wall's facing")
    along = _vector(wall.get("along"), "The way the wall runs")
    y = along - float(along @ z) * z
    if float(np.linalg.norm(y)) < 1e-9:
        raise _NotRead("The way the wall runs is not in its plane")
    y /= np.linalg.norm(y)
    x = np.cross(y, z)
    return _Frame(x=x / np.linalg.norm(x), y=y, z=z / np.linalg.norm(z), depth=float(_vector(wall.get("centre_mm"), "The wall's centre") @ z))


@dataclass
class _Plane:
    """A flange's own axes in the description's (ADR-0226 amendment 6), where its holes are placed as `part_recipe` places them: u
    along the edge it stands on, running toward +z, else +y, else +x, from the end it runs from; v up the flange from that edge."""

    frame: _Frame
    origin: np.ndarray
    u: np.ndarray
    v: np.ndarray
    sense: float = 1.0  # 1 where u x v is the wall's side A as the map reads it, so its arcs turn as they are read; else -1

    def flat(self, point: Any) -> np.ndarray:
        d = self.frame.place(point) - self.origin
        return np.asarray([float(d @ self.u), float(d @ self.v)])


@dataclass
class _Piece:
    is_: str
    start: np.ndarray
    end: np.ndarray
    centre: np.ndarray | None = None
    radius: float | None = None
    turn: float | None = None
    points: np.ndarray | None = None

    def samples(self) -> np.ndarray:
        """Points along the piece, ends included, close enough to find the box round it."""
        if self.is_ == "line":
            return np.vstack([self.start, self.end])
        if self.is_ == "arc":
            a0 = math.atan2(*(self.start - self.centre)[::-1])
            n = max(2, int(abs(self.turn)) + 1)
            angles = a0 + np.radians(np.linspace(0.0, self.turn, n))
            return self.centre + self.radius * np.column_stack([np.cos(angles), np.sin(angles)])
        return self.points


def _pieces(loop: Any, frame: _Frame | _Plane, what: str) -> list[_Piece]:
    pieces = loop.get("pieces") if isinstance(loop, dict) else None
    sense = frame.sense if isinstance(frame, _Plane) else 1.0
    if not isinstance(pieces, list) or not pieces:
        raise _NotRead(f"{what} is traced as no pieces")
    out = []
    for piece in pieces:
        kind = piece.get("is") if isinstance(piece, dict) else None
        if kind == "line":
            out.append(_Piece("line", frame.flat(piece["from_mm"]), frame.flat(piece["to_mm"])))
        elif kind == "arc":
            # an arc is turned counterclockwise seen from side A; the frame's z is side A, so its turn is the frame's too
            out.append(_Piece("arc", frame.flat(piece["from_mm"]), frame.flat(piece["to_mm"]), centre=frame.flat(piece["centre_mm"]),
                              radius=float(piece["radius_mm"]), turn=sense * float(piece["turn_degrees"])))
        elif kind == "curve":
            points = np.asarray([frame.flat(p) for p in piece["points_mm"]])
            out.append(_Piece("curve", points[0], points[-1], points=points))
        else:
            raise _NotRead(f"{what} holds a piece that is no line, arc or curve")
    return out


# --- writing the description -----------------------------------------------------------------------------------------------------

def _n(value: float) -> float:
    return round(float(value), DIGITS) + 0.0


@dataclass
class _Sizes:
    """The named sizes as they are made, and the places already sized, by axis, so that one place is one size."""

    values: dict[str, float] = field(default_factory=dict)
    places: dict[str, list[tuple[float, str]]] = field(default_factory=lambda: {"x": [], "y": [], "along": [], "up": [], "across": [],
                                                                                "pitch": []})

    def size(self, name: str, value: float) -> dict[str, Any]:
        if name in self.values:
            raise _NotRead(f"Two sizes of the part would both be called {name}")
        self.values[name] = _n(value)
        return {"size": name}

    def place(self, axis: str, value: float, name: str, centred: dict[str, Any] | None = None) -> Any:
        """A hole's place along `axis` ("x", "y"; in a flange "along", "up"; in a wall of a section "along", "across") or a row's
        step ("pitch"): 0 at the origin, half the part's width or length (a flange's edge or height, a section's wall's length or
        width) when it is there (`centred`: its size, or `ref` a sum of sizes, and its value), the place already sized, or a new size
        called `name`. A size is a length, so a place before the origin (a round part's, whose origin is its centre) is its size taken
        back: times -1."""
        if abs(value) <= SAME_MM and axis != "pitch":
            return 0
        if centred is not None and abs(value - 0.5 * centred["value"]) <= SAME_MM:
            if "ref" in centred:
                return _Lin.of(centred["ref"]).times(0.5).ref()
            return {"size": centred["size"], "times": 0.5}
        sign, length = (-1, -value) if value < 0 else (1, value)
        for known, name_known in self.places[axis]:
            if abs(known - length) <= SAME_MM:
                return {"size": name_known} if sign > 0 else {"size": name_known, "times": -1}
        self.size(name, length)
        self.places[axis].append((length, name))
        return {"size": name} if sign > 0 else {"size": name, "times": -1}


def _levels(values: list[float]) -> list[float]:
    """The distinct places among values, least first, each the mean of those within `SAME_MM` of it."""
    out: list[list[float]] = []
    for value in sorted(values):
        if out and value - out[-1][-1] <= SAME_MM:
            out[-1].append(value)
        else:
            out.append([value])
    return [float(np.mean(group)) for group in out]


def _way(v: np.ndarray) -> np.ndarray:
    return v / float(np.linalg.norm(v))


def _arc_way(piece: dict[str, Any], normal: np.ndarray, at: np.ndarray) -> np.ndarray:
    """The way an arc of a wall's outline runs at a point of it: square to its radius there, turning counterclockwise seen from side A
    (the wall's normal) where its turn is positive."""
    radial = at - _vector(piece.get("centre_mm"), "An arc's centre")
    return _way(np.cross(normal, radial)) * (1.0 if float(piece.get("turn_degrees") or 0.0) > 0 else -1.0)


def _runs_on(one: np.ndarray, two: np.ndarray) -> bool:
    return float(one @ two) >= math.cos(math.radians(TANGENT_DEGREES))


def _corners(pieces: list[_Piece], what: str) -> tuple[np.ndarray, list[float]]:
    """A loop of straight sides as its corners in order round it, each with its radius: 0 where two sides meet; an arc's radius where
    an arc between two sides runs on from both (a rounded corner), the corner then where those sides would meet. Anything else in the
    loop is said, never guessed: a curved edge, or an arc that is not a rounded corner."""
    kinds = {piece.is_ for piece in pieces}
    if "curve" in kinds:
        raise _NotRead(f"{what} has curved edges, and an outline is rebuilt from straight edges, rounded corners and whole circles today")
    corners: list[np.ndarray] = []
    radii: list[float] = []
    for k, piece in enumerate(pieces):
        if piece.is_ != "line":
            continue
        before = pieces[k - 1]
        if before.is_ == "line":
            if not _runs_on(_way(before.end - before.start), _way(piece.end - piece.start)):  # one side cut in two is no corner
                corners.append(piece.start)
                radii.append(0.0)
            continue
        side = pieces[k - 2]
        if side.is_ != "line" or side is piece:
            raise _NotRead(f"{what} has arcs that are not rounded corners between straight sides, which is not rebuilt yet")
        sign = 1.0 if before.turn > 0 else -1.0
        leaves = sign * _way(np.array([-(before.start - before.centre)[1], (before.start - before.centre)[0]]))
        arrives = sign * _way(np.array([-(before.end - before.centre)[1], (before.end - before.centre)[0]]))
        if (abs(before.turn) >= HALF_TURN - TANGENT_DEGREES or not _runs_on(leaves, _way(side.end - side.start))
                or not _runs_on(arrives, _way(piece.end - piece.start))):
            raise _NotRead(f"{what} has an arc that does not run on smoothly from the sides beside it, which is not rebuilt yet")
        d1, d2 = _way(side.end - side.start), _way(piece.end - piece.start)
        along = np.linalg.solve(np.column_stack([d1, -d2]), piece.start - side.end)
        corners.append(side.end + along[0] * d1)
        radii.append(float(before.radius))
    if len(corners) < 3:
        raise _NotRead(f"{what} has arcs that are not rounded corners between straight sides, which is not rebuilt yet")
    return np.asarray(corners), radii


def _corner_radii(corners: np.ndarray, radii: list[float], sizes: _Sizes) -> list[Any]:
    """Each corner's radius as a named size, 0 where it is sharp: an outside corner's `corner_radius_mm`, an inside corner's
    `inside_corner_radius_mm`; where corners of one kind are rounded to several radii, a letter for each radius (`corner_a_radius_mm`,
    `corner_b_radius_mm`, ...), in the order they are met going round the outline (counterclockwise) from its corner nearest the
    origin."""
    n = len(corners)
    start = min(range(n), key=lambda k: (round(float(np.linalg.norm(corners[k])) / SAME_MM), k))
    kinds: dict[int, str] = {}
    met: dict[str, list[float]] = {"corner": [], "inside_corner": []}
    for k in ((start + i) % n for i in range(n)):
        if radii[k] <= 0:
            continue
        into, out = corners[k] - corners[k - 1], corners[(k + 1) % n] - corners[k]
        kinds[k] = "corner" if float(into[0] * out[1] - into[1] * out[0]) > 0 else "inside_corner"  # the loop runs counterclockwise
        if not any(abs(r - radii[k]) <= SAME_MM for r in met[kinds[k]]):
            met[kinds[k]].append(radii[k])
    named: dict[str, list[tuple[float, Any]]] = {}
    for word, values in met.items():
        named[word] = [(r, sizes.size(f"{word}_{letter}_radius_mm" if letter else f"{word}_radius_mm", r))
                       for letter, r in zip(_letters(len(values)), values, strict=True)]
    return [copy.deepcopy(next(ref for r, ref in named[kinds[k]] if abs(r - radii[k]) <= SAME_MM)) if k in kinds else 0
            for k in range(n)]


def _outline(loop: Any, frame: _Frame, sizes: _Sizes,
             notches: list[_Hole] | None = None) -> tuple[dict[str, Any], dict[str, dict[str, Any] | None]]:
    """The sheet's outline, with the origin set on its box; and the sizes a hole's place may be half of (`width`, `length`). The
    notches an airfoil's surfaces are cut by (`_airfoil`) are added to `notches`, placed as the holes are."""
    pieces = _pieces(loop, frame, "The outline")
    if len(pieces) == 1 and pieces[0].is_ == "arc" and abs(abs(pieces[0].turn) - 360.0) <= SAME_DEGREES:
        frame.origin = frame.origin + pieces[0].centre
        return {"is": "circle", "diameter_mm": sizes.size("diameter_mm", 2 * pieces[0].radius)}, {"x": None, "y": None}
    if any(piece.is_ == "curve" for piece in pieces):
        return _airfoil(pieces, frame, sizes, notches if notches is not None else []), {"x": None, "y": None}
    corners, radii = _corners(pieces, "Its outline")
    low = corners.min(axis=0)
    frame.origin = frame.origin + low
    corners = corners - low
    width, length = (float(v) for v in corners.max(axis=0))
    rectangle = len(corners) == 4 and all(min(abs(a[0] - b[0]), abs(a[1] - b[1])) <= SAME_MM
                                          for a, b in zip(corners, np.roll(corners, -1, axis=0), strict=True))
    w, l = sizes.size("width_mm", width), sizes.size("length_mm", length)
    centred = {"x": {"size": "width_mm", "value": width}, "y": {"size": "length_mm", "value": length}}
    if rectangle and all(r <= 0 for r in radii):
        return {"is": "rectangle", "width_mm": w, "length_mm": l}, centred
    if rectangle and all(abs(r - radii[0]) <= SAME_MM for r in radii):
        return {"is": "rectangle", "width_mm": w, "length_mm": l, "corner_radius_mm": sizes.size("corner_radius_mm", radii[0])}, centred
    named: dict[str, list[tuple[float, Any]]] = {}
    for axis, k, top, reference in (("x", 0, width, w), ("y", 1, length, l)):
        inner = [v for v in _levels([float(c[k]) for c in corners]) if SAME_MM < v < top - SAME_MM]
        named[axis] = [(0.0, 0), (top, reference)] + [(v, sizes.size(f"step_{axis}{n}_mm", v)) for n, v in enumerate(inner, start=1)]

    def at(axis: str, value: float) -> Any:
        return copy.deepcopy(min(named[axis], key=lambda level: abs(level[0] - value))[1])

    outline = {"is": "polygon", "points_mm": [[at("x", float(c[0])), at("y", float(c[1]))] for c in corners]}
    if any(r > 0 for r in radii):
        outline["corner_radii_mm"] = _corner_radii(corners, radii, sizes)
    return outline, centred


def _tangent(piece: _Piece, at_end: bool) -> np.ndarray:
    """The way a piece runs where it starts or ends."""
    if piece.is_ == "line":
        return _way(piece.end - piece.start)
    if piece.is_ == "arc":
        d = (piece.end if at_end else piece.start) - piece.centre
        return (1.0 if piece.turn > 0 else -1.0) * _way(np.array([-d[1], d[0]]))
    points = piece.points
    return _way(points[-1] - points[-2]) if at_end else _way(points[1] - points[0])


@functools.lru_cache(maxsize=64)
def _naca_line(digits: str) -> tuple[np.ndarray, Any]:
    """The NACA four-digit airfoil of these digits as its definition draws it (`Airfoil.outline_points`), as fractions of the chord:
    one line of `AIRFOIL_STATIONS` points a surface from the upper surface's end round the nose to the lower's, and a tree to find
    the point of it nearest any other."""
    from anisotropy_engine.wing.airfoil import Airfoil
    from scipy.spatial import cKDTree

    upper, lower = Airfoil(name=f"NACA {digits}", naca=digits).outline_points(
        [float(v) for v in (1 - np.cos(np.linspace(0.0, math.pi, AIRFOIL_STATIONS))) / 2])
    line = np.vstack([np.array(upper)[::-1], np.array(lower)[1:]])
    return line, cKDTree(line)


def _off_line(points: np.ndarray, digits: str) -> np.ndarray:
    """How far each point lies from the airfoil of these digits (`_naca_line`): from the nearer of the two pieces of the line that
    meet at its point nearest it."""
    line, tree = _naca_line(digits)
    _, k = tree.query(points)
    far = np.full(len(points), np.inf)
    for a, b in ((np.maximum(k - 1, 0), k), (k, np.minimum(k + 1, len(line) - 1))):
        run = line[b] - line[a]
        span = np.maximum(np.einsum("ij,ij->i", run, run), 1e-30)
        t = np.clip(np.einsum("ij,ij->i", points - line[a], run) / span, 0.0, 1.0)
        far = np.minimum(far, np.linalg.norm(points - line[a] - t[:, None] * run, axis=1))
    return far


def _naca_digits(chain: np.ndarray, at: int) -> list[str]:
    """The four-digit airfoils to try for an outline laid in the formula's axes (fractions of the chord, the point `at` its nose): its
    largest thickness and camber, and where that camber is, estimated between the two halves of it either side of the nose, and each
    digit one either side."""
    halves = [chain[: at + 1], chain[at:]]
    halves = [h[np.argsort(h[:, 0])] for h in halves]
    x = np.linspace(0.02, 0.98, 49)
    one, two = (np.interp(x, h[:, 0], h[:, 1]) for h in halves)
    top, bottom = np.maximum(one, two), np.minimum(one, two)
    thickness, camber = float(np.max(top - bottom)), (top + bottom) / 2
    m, p, t = round(100 * float(np.max(camber))), round(10 * float(x[int(np.argmax(camber))])), round(100 * thickness)
    tried = []
    for mm in sorted({max(0, min(9, m + k)) for k in (-1, 0, 1)}):
        for pp in ([0] if mm == 0 else sorted({max(1, min(9, p + k)) for k in (-1, 0, 1)})):
            tried += [f"{mm}{pp}{tt:02d}" for tt in sorted({max(1, min(99, t + k)) for k in (-1, 0, 1)})]
    return tried


ROUND_CHORD_MM = (1.0, 0.1, 0.01)  # the round chords a fitted one is tried at, coarsest first


def _round_chord(off: Callable[[float, float], np.ndarray], far: float, turn: float, chord: float) -> tuple[float, float, float]:
    """The chord a fit found (`_airfoil`), made round where the file cannot tell the two apart: the coarsest of a whole millimetre, a
    tenth or a hundredth nearest it whose outline, its way found again with that chord held, lies no more than `SAME_MM` farther from
    the traced points than the fitted one's. A fit's chord is the nearest of all, and so a hair off what the file was drawn at (a
    thousand millimetres read 1000.0007): where a round one fits as well as the file can tell, it is that one. Else the fit's stands.
    `off` gives each traced point's distance from the outline as a share of the chord, `far` its largest at the fit."""
    from scipy.optimize import least_squares

    for step in ROUND_CHORD_MM:
        rounded = round(round(chord / step) * step, 6)  # 457.2, not 457.20000000000005
        if abs(rounded - chord) <= 1e-9:
            return far, turn, chord
        fit = least_squares(lambda v, c=rounded: off(turn + v[0], c), [0.0], x_scale=[1e-3], xtol=1e-12, ftol=1e-12, max_nfev=40)
        held = turn + float(fit.x[0])
        out = float(np.max(off(held, rounded)))
        if out * rounded <= far * chord + SAME_MM:
            return out, held, rounded
    return far, turn, chord


def _line_runs(pieces: list[_Piece]) -> list[list[int]]:
    """The straight pieces of a closed outline in runs of pieces that follow each other, each run's pieces in order round it."""
    n = len(pieces)
    start = next((k for k in range(n) if pieces[k].is_ != "line"), None)
    if start is None:
        return [list(range(n))]
    runs: list[list[int]] = []
    for k in ((start + i) % n for i in range(1, n + 1)):
        if pieces[k].is_ != "line":
            continue
        if runs and runs[-1][-1] == (k - 1) % n:
            runs[-1].append(k)
        else:
            runs.append([k])
    return runs


def _notch(sides: list[_Piece], laid: Callable[[np.ndarray], np.ndarray], foil: Any, chord: float) -> _Hole:
    """A run of straight pieces between two curves of an airfoil's outline read as a notch cut into its surface (amendment 23), as the
    description draws one (ADR-0213 amendment 5): a rectangle placed `from` the upper or the lower surface at its centre's x, centred
    on it, so it cuts in half its height. In the description's axes (`laid`: a point of the file's to them, fractions of the chord) its
    sides run square to the chord, into the airfoil, and its bottom along the chord; its width is its bottom's, its depth how far that
    lies inside the surface at its middle. Any other run of straight pieces is said, never guessed."""
    said = ("Its airfoil's outline is cut by straight edges that are no notch, which is rebuilt only as a rectangle cut square into "
            "its upper or lower surface today")
    if len(sides) != 3:
        raise _NotRead(said)
    points = [chord * laid(np.asarray(p)) for p in (sides[0].start, sides[1].start, sides[2].start, sides[2].end)]
    p0, p1, p2, p3 = points
    if (abs(p0[0] - p1[0]) > SAME_MM or abs(p2[0] - p3[0]) > SAME_MM or abs(p1[1] - p2[1]) > SAME_MM
            or abs(p1[0] - p2[0]) <= SAME_MM):
        raise _NotRead(said)
    x, bottom = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
    upward = p0[1] > bottom and p3[1] > bottom
    if not (upward or (p0[1] < bottom and p3[1] < bottom)) or not 0.0 < x < chord:
        raise _NotRead(said)
    upper, lower = (chord * height for height in foil.surface_heights(x / chord))
    depth = upper - bottom if upward else bottom - lower
    if depth <= SAME_MM:
        raise _NotRead(said)
    return _Hole("a notch", "notch", (abs(p2[0] - p1[0]), depth), np.asarray([x, 0.0]), line="upper" if upward else "lower")


def _airfoil(pieces: list[_Piece], frame: _Frame, sizes: _Sizes, notches: list[_Hole]) -> dict[str, Any]:
    """An outline of curves read as a NACA four-digit airfoil: its trailing edge the straight piece that closes it (an open trailing
    edge) or the one corner where its pieces meet at an angle (a closed one). The formula's airfoil, drawn as its definition draws it
    (`_naca_line`), has the middle of its trailing edge on its chord, at its end: that middle is laid on the file's, and the chord's
    length and the way it runs are found so that the traced points lie nearest the formula's outline (least squares, from the chord
    to the point farthest from that middle), for each set of digits near those the points' thickness and camber suggest
    (`_naca_digits`) and either way up. The nearest airfoil names the outline; where the file's curves meet at its nose, the chord
    runs from that point (a file drawn through the definition's points has one there). The axes turn to the description's: the nose the
    origin, x along the chord, y toward the upper surface (the axes turned half a turn about x where the camber lies the other way).
    Anything else is said, never guessed. Straight edges in runs of three between its curves are notches cut into its surfaces
    (amendment 23, `_notch`), added to `notches`; the airfoil is fitted to its curves alone."""
    from scipy.optimize import least_squares

    curved = ("Its outline has curved edges that are no NACA four-digit airfoil, and an outline is rebuilt from straight edges, rounded "
              "corners, whole circles and NACA four-digit airfoils today")
    runs = _line_runs(pieces)
    ends = [run[0] for run in runs if len(run) == 1]  # an open trailing edge; a notch's sides are a run of three
    cut = [[pieces[k] for k in run] for run in runs if len(run) > 1]
    if any(piece.is_ == "arc" for piece in pieces) or len(ends) > 1:
        raise _NotRead(curved)
    if ends:
        first = (ends[0] + 1) % len(pieces)
        tail = (pieces[ends[0]].start + pieces[ends[0]].end) / 2
    else:
        sharp = [k for k in range(len(pieces)) if pieces[k - 1].is_ != "line" and pieces[k].is_ != "line"
                 and math.degrees(math.acos(max(-1.0, min(1.0, float(_tangent(pieces[k - 1], True) @ _tangent(pieces[k], False))))))
                 >= SHARP_DEGREES]
        if len(sharp) != 1:
            raise _NotRead(curved)
        first = sharp[0]
        tail = pieces[first].start
    # the curves in turn from one end of the trailing edge round to the other; the point farthest from its middle is near the nose
    curves = [piece for piece in pieces[first:] + pieces[:first] if piece.is_ != "line"]
    chain = np.vstack([piece.samples() for piece in curves])
    joints = [piece.end for piece, after in zip(curves[:-1], curves[1:], strict=True)  # where one curve of the outline ends and the
              if float(np.linalg.norm(piece.end - after.start)) <= SAME_MM]  # next begins (not across a notch)
    reach = np.linalg.norm(chain - tail, axis=1)
    at = int(np.argmax(reach))
    turn0, chord0 = math.atan2(*(tail - chain[at])[::-1]), float(reach[at])

    def laid(turn: float, chord: float, sign: float, point: np.ndarray | None = None) -> np.ndarray:
        # the traced points (or one `point`) in the formula's axes, the middle of the trailing edge at (1, 0) and the chord running
        # `turn` in the file
        along = np.array([math.cos(turn), math.sin(turn)])
        across = np.array([-along[1], along[0]])
        at = chain if point is None else np.atleast_2d(point)
        out = np.column_stack([(at - tail) @ along / chord + 1.0, sign * ((at - tail) @ across) / chord])
        return out if point is None else out[0]

    best: tuple[float, str, float, float, float] | None = None
    for sign in (1.0, -1.0):
        for digits in _naca_digits(laid(turn0, chord0, sign), at):
            try:
                _naca_line(digits)
            except ValueError:  # no four-digit airfoil: a camber without its place, or the other way round
                continue
            fit = least_squares(lambda v, d=digits, s=sign: _off_line(laid(turn0 + v[0], chord0 * (1 + v[1]), s), d), [0.0, 0.0],
                                x_scale=[1e-3, 1e-3], xtol=1e-12, ftol=1e-12, max_nfev=60)
            turn, chord = turn0 + float(fit.x[0]), chord0 * (1 + float(fit.x[1]))
            far = float(np.max(_off_line(laid(turn, chord, sign), digits)))
            if best is None or far < best[0] - 1e-12:
                best = (far, digits, sign, turn, chord)
    if best is None:
        raise _NotRead(curved)
    far, digits, sign, turn, chord = best
    # A file drawn through the definition's points has a point at its nose, where its upper and lower curves meet: a joint of the
    # outline within the formula's share of the chord of the nose found is that point, and the chord runs from it.
    nose = tail - chord * np.array([math.cos(turn), math.sin(turn)])
    jointed = False
    for joint in sorted(joints, key=lambda j: float(np.linalg.norm(j - nose))):
        if float(np.linalg.norm(joint - nose)) > AIRFOIL_SHARE * chord:
            break
        at_joint = (math.atan2(*(tail - joint)[::-1]), float(np.linalg.norm(tail - joint)))
        off = float(np.max(_off_line(laid(*at_joint, sign), digits)))
        if off <= AIRFOIL_SHARE:
            far, (turn, chord), jointed = off, at_joint, True
        break
    if not jointed and far <= AIRFOIL_SHARE:
        far, turn, chord = _round_chord(lambda t, c: _off_line(laid(t, c, sign), digits), far, turn, chord)
    if far > AIRFOIL_SHARE:
        raise _NotRead(f"Its outline has curved edges that are no NACA four-digit airfoil (the nearest, NACA {digits}, lies "
                       f"{far * chord:.3g} mm from it), and an outline is rebuilt from straight edges, rounded corners, whole circles and "
                       "NACA four-digit airfoils today")
    along = np.array([math.cos(turn), math.sin(turn)])
    if cut:
        from anisotropy_engine.wing.airfoil import naca4

        foil = naca4(digits)
        notches += [_notch(sides, lambda point: laid(turn, chord, sign, point), foil, chord) for sides in cut]
    frame.origin = frame.origin + tail - chord * along
    frame.turn(along)
    if sign < 0:
        frame.flip()
    # its digits as the three numbers they stand for, each a size (ADR-0226 amendment 14): a sentence changes its camber or thickness
    from .part_recipe import NACA_SHARES

    shares = (int(digits[0]), 10 * int(digits[1]), int(digits[2:]))
    return {"is": "airfoil", "chord_mm": sizes.size("chord_mm", chord),
            "naca": {key: sizes.size(key, share) for key, share in zip(NACA_SHARES, shares)}}


@dataclass
class _Hole:
    ident: str
    kind: str  # round, slot, rectangle, polygon
    dims: tuple[float, ...]  # round (d,), slot (length, width, angle), rectangle (width, height), polygon (offsets flattened)
    centre: np.ndarray
    radius: float = 0.0  # a rectangle's corners rounded alike; a polygon's rounded corners, all to this radius
    rounded: tuple[bool, ...] = ()  # a polygon's corners that are rounded, in the order of its offsets
    line: str | None = None  # the airfoil line its centre's y is measured from (`_on_camber`): None, from the chord


def _hole(loop: Any, frame: _Frame | _Plane) -> _Hole:
    ident = str(loop.get("hole") or "a hole")
    pieces = _pieces(loop, frame, f"The hole {ident}")
    kinds = [piece.is_ for piece in pieces]
    if (set(kinds) == {"arc"} and abs(abs(sum(p.turn for p in pieces)) - 360.0) <= SAME_DEGREES
            and all(abs(p.radius - pieces[0].radius) <= SAME_MM and float(np.linalg.norm(p.centre - pieces[0].centre)) <= SAME_MM
                    for p in pieces)):  # a circle, whether the file draws it as one arc or several
        return _Hole(ident, "round", (_n(2 * pieces[0].radius),), pieces[0].centre)
    pieces = _merged(pieces)
    kinds = [piece.is_ for piece in pieces]
    if sorted(kinds) == ["arc", "arc", "line", "line"] and kinds[0] != kinds[1]:
        arcs = [p for p in pieces if p.is_ == "arc"]
        lines = [p for p in pieces if p.is_ == "line"]
        half = all(abs(abs(a.turn) - HALF_TURN) <= SAME_DEGREES for a in arcs)
        if half and abs(arcs[0].radius - arcs[1].radius) <= SAME_MM and abs(
                float(np.linalg.norm(lines[0].end - lines[0].start)) - float(np.linalg.norm(lines[1].end - lines[1].start))) <= SAME_MM:
            one, two = arcs[0].centre, arcs[1].centre
            between = float(np.linalg.norm(two - one))
            angle = math.degrees(math.atan2(float(two[1] - one[1]), float(two[0] - one[0]))) % 180.0
            if abs(angle - 180.0) <= SAME_DEGREES:
                angle = 0.0
            radius = (arcs[0].radius + arcs[1].radius) / 2
            return _Hole(ident, "slot", (_n(between + 2 * radius), _n(2 * radius), round(angle, 6) + 0.0), (one + two) / 2)
    try:
        corners, radii = _corners(pieces, f"The hole {ident}")
    except _NotRead as stopped:
        raise _NotRead(f"The hole {ident} has an outline that is no circle, slot or polygon of straight edges and rounded corners, "
                       "which is not rebuilt yet") from stopped
    rounded = [r for r in radii if r > 0]
    if any(abs(r - rounded[0]) > SAME_MM for r in rounded):
        raise _NotRead(f"The hole {ident} has corners rounded to different radii, which is not rebuilt yet")
    radius = _n(rounded[0]) if rounded else 0.0
    low, high = corners.min(axis=0), corners.max(axis=0)
    centre = (low + high) / 2
    if len(corners) == 4 and len(rounded) in (0, 4) and all(min(abs(a[0] - b[0]), abs(a[1] - b[1])) <= SAME_MM
                                                            for a, b in zip(corners, np.roll(corners, -1, axis=0), strict=True)):
        return _Hole(ident, "rectangle", (_n(high[0] - low[0]), _n(high[1] - low[1])), centre, radius)
    return _Hole(ident, "polygon", tuple(_n(v) for c in corners - centre for v in c), centre, radius,
                 tuple(r > 0 for r in radii) if rounded else ())


def _merged(pieces: list[_Piece]) -> list[_Piece]:
    """A loop's pieces with an arc cut in two or more read as one arc, and a side cut in two as one side, as a CAD program (or the
    description's own slot, drawn a quarter of a circle at a time) may cut them; wherever the loop starts."""
    def same(a: _Piece, b: _Piece) -> bool:
        if a.is_ == "arc" and b.is_ == "arc":
            return (abs(a.radius - b.radius) <= SAME_MM and float(np.linalg.norm(a.centre - b.centre)) <= SAME_MM
                    and a.turn * b.turn > 0)
        return a.is_ == "line" and b.is_ == "line" and _runs_on(_way(a.end - a.start), _way(b.end - b.start))

    if len(pieces) < 2:
        return list(pieces)
    first = next((k for k in range(len(pieces)) if not same(pieces[k - 1], pieces[k])), None)
    if first is None:  # one piece cut all round: a whole circle, read as it is
        return list(pieces)
    out: list[_Piece] = []
    for piece in pieces[first:] + pieces[:first]:
        if out and same(out[-1], piece):
            last = out[-1]
            out[-1] = (_Piece("arc", last.start, piece.end, centre=last.centre, radius=last.radius, turn=last.turn + piece.turn)
                       if piece.is_ == "arc" else _Piece("line", last.start, piece.end))
        else:
            out.append(piece)
    return out


def _same_shape(a: _Hole, b: _Hole) -> bool:
    if a.kind != b.kind or len(a.dims) != len(b.dims) or abs(a.radius - b.radius) > SAME_MM:
        return False
    if a.kind == "polygon":  # the same corners, each rounded or sharp alike, from wherever each loop starts
        def corners(hole: _Hole) -> list[tuple]:
            rounded = hole.rounded or (False,) * (len(hole.dims) // 2)
            return sorted((*point, round_) for point, round_ in zip(map(tuple, np.round(np.asarray(hole.dims).reshape(-1, 2) / SAME_MM)),
                                                                     rounded, strict=True))
        return corners(a) == corners(b)
    return all(abs(x - y) <= (SAME_DEGREES if a.kind == "slot" and n == 2 else SAME_MM) for n, (x, y) in enumerate(zip(a.dims, b.dims, strict=True)))


@dataclass
class _Placed:
    """Holes of one family placed together: one (`first` alone), a row (`count`, `step`) or a grid (`rows`, `row_step` too)."""

    first: np.ndarray
    count: int = 1
    step: np.ndarray | None = None
    rows: int = 1
    row_step: np.ndarray | None = None
    line: str | None = None  # the airfoil line the holes' y is measured from (`_Hole.line`)


def _row(centres: np.ndarray) -> _Placed | None:
    """Centres in a row of equal steps, the first and the step so that the step runs toward +x (or +y across x)."""
    n = len(centres)
    if n < 2:
        return None
    far = max(((i, j) for i in range(n) for j in range(i + 1, n)), key=lambda ij: float(np.linalg.norm(centres[ij[0]] - centres[ij[1]])))
    way = centres[far[1]] - centres[far[0]]
    if way[0] < -SAME_MM or (abs(way[0]) <= SAME_MM and way[1] < 0):
        way = -way
    order = np.argsort(centres @ way, kind="stable")
    ordered = centres[order]
    step = (ordered[-1] - ordered[0]) / (n - 1)
    if all(float(np.linalg.norm(ordered[k] - (ordered[0] + k * step))) <= SAME_MM for k in range(n)):
        return _Placed(first=ordered[0], count=n, step=step)
    return None


def _lines(centres: np.ndarray, axis: int) -> list[np.ndarray]:
    """Centres gathered into lines of one place along `axis` (1: lines across x, at one y), in order of that place."""
    out: list[list[np.ndarray]] = []
    for c in sorted(centres, key=lambda c: (float(c[axis]), float(c[1 - axis]))):
        if out and abs(float(c[axis]) - float(out[-1][0][axis])) <= SAME_MM:
            out[-1].append(c)
        else:
            out.append([c])
    return [np.asarray(line) for line in out]


def _placements(centres: np.ndarray) -> list[_Placed]:
    """A family's holes placed in as few moves as their places allow: one row, one grid (a move for each of its rows, so its rows run
    the way that makes fewer of them), else rows along lines of one place and the rest one by one, along x or along y, whichever takes
    fewer moves."""
    if len(centres) == 1:
        return [_Placed(first=centres[0])]
    row = _row(centres)
    if row is not None:
        return [row]
    tries = []
    for axis in (1, 0):
        lines = _lines(centres, axis)
        rows = [_row(line) if len(line) > 1 else None for line in lines]
        if len(lines) > 1 and all(r is not None for r in rows):
            firsts = np.asarray([r.first for r in rows])
            down = _row(firsts) if len(firsts) > 1 else None
            if (down is not None and len({r.count for r in rows}) == 1
                    and all(float(np.linalg.norm(r.step - rows[0].step)) <= SAME_MM for r in rows)):
                tries.append([_Placed(first=down.first, count=rows[0].count, step=rows[0].step, rows=len(rows), row_step=down.step)])
                continue
        placed = []
        for line, r in zip(lines, rows, strict=True):
            placed += [r] if r is not None else [_Placed(first=c) for c in line]
        tries.append(placed)
    return min(tries, key=lambda placed: sum(p.rows for p in placed))  # a grid is drawn a row a move: the fewer rows, the fewer moves


def _letters(n: int) -> list[str]:
    return [""] if n == 1 else [chr(ord("a") + k) for k in range(n)]


@dataclass
class _Family:
    """Holes of one shape, on any of the part's flat walls: its name's stem, its shape once sized, and where it is placed, each
    group on one wall (the wall's place in the order they are drawn: 0 the base, then the flanges)."""

    holes: list[tuple[int, _Hole]]
    stem: str = ""
    shape: dict[str, Any] | None = None
    groups: list[tuple[int, _Placed]] = field(default_factory=list)


def _families(walled: list[list[_Hole]]) -> list[_Family]:
    """The part's holes in families of one shape, whatever wall each is on, each family named and placed wall by wall."""
    families: list[_Family] = []
    for w, holes in enumerate(walled):
        for hole in holes:
            family = next((f for f in families if _same_shape(f.holes[0][1], hole)), None)
            if family is None:
                families.append(_Family([(w, hole)]))
            else:
                family.holes.append((w, hole))
    families.sort(key=lambda f: (KIND_ORDER.index(f.holes[0][1].kind),
                                 -max(f.holes[0][1].dims[:2] if f.holes[0][1].kind != "polygon" else (0.0,)), f.holes[0][0],
                                 float(f.holes[0][1].centre[0]), float(f.holes[0][1].centre[1])))
    by_word: dict[str, list[_Family]] = {}
    for family in families:
        by_word.setdefault(KIND_WORD[family.holes[0][1].kind], []).append(family)
    for word, kin in by_word.items():
        for letter, family in zip(_letters(len(kin)), kin, strict=True):
            family.stem = word + (f"_{letter}" if letter else "")
            for w in sorted({w for w, _ in family.holes}):
                for line in sorted({h.line for v, h in family.holes if v == w}, key=lambda line: line or ""):
                    centres = np.asarray([h.centre for v, h in family.holes if v == w and h.line == line])
                    family.groups += [(w, replace(place, line=line)) for place in _placements(centres)]
    return [family for kin in by_word.values() for family in kin]


def _cutouts(families: list[_Family], wall: int, into: str, sizes: _Sizes, centred: dict[str, dict[str, Any] | None],
             axes: tuple[str, str] = ("x", "y")) -> list[dict[str, Any]]:
    """The cutout moves of the holes on one wall (`wall`, its move `into`), each place along that wall's axes (`axes`: x and y on the
    base, along and up on a flange) a size; a family's shape is sized where it is first placed."""
    moves: list[dict[str, Any]] = []
    for family in families:
        for k, (w, place) in enumerate(family.groups, start=1):
            if w != wall:
                continue
            if family.shape is None:
                family.shape = _shape(family.holes[0][1], family.stem, sizes)
            prefix = family.stem + (f"_{k}" if len(family.groups) > 1 else "")
            ident = prefix.replace("_", "-")
            x = sizes.place(axes[0], float(place.first[0]), f"{prefix}_{axes[0]}_mm", centred[axes[0]])
            y = sizes.place(axes[1], float(place.first[1]), f"{prefix}_{axes[1]}_mm", centred[axes[1]])
            repeat = None
            if place.count > 1:
                count = sizes.size(f"{prefix}_count", place.count)
                repeat = {"count": count, "step_mm": _step(place.step, prefix, sizes, axes)}
            line = {"from": place.line} if place.line else {}
            if place.rows == 1:
                moves.append({"id": ident, "move": "cutout", "in": into, **line, "shape": copy.deepcopy(family.shape), "at_mm": [x, y],
                              **({"repeat": repeat} if repeat else {})})
                continue
            between = _step(place.row_step, f"{prefix}_row", sizes, axes)
            for r in range(place.rows):
                at = [_plus(x, between[0], r), _plus(y, between[1], r)]
                moves.append({"id": f"{ident}-row-{r + 1}", "move": "cutout", "in": into, **line, "shape": copy.deepcopy(family.shape),
                              "at_mm": at, **({"repeat": copy.deepcopy(repeat)} if repeat else {})})
    return moves


def _on_camber(holes: list[_Hole], sizes: _Sizes) -> list[_Hole]:
    """The holes of a part cut to an airfoil, each whose centre lies within `SAME_MM` of its camber line placed from that line (ADR-0226
    amendment 23, the description's `from`, ADR-0213 amendment 5): its y the height above the line, which is 0, so a rib's spar and
    lightening holes stay on the camber line as its camber, thickness or chord changes, and a row of them along the chord is one row
    however the line curves. A hole off the line stays placed from the chord: where it was meant to be is not read from one hole."""
    from anisotropy_engine.wing.airfoil import naca4

    from .part_recipe import NACA_SHARES, naca_digits

    chord = float(sizes.values["chord_mm"])
    foil = naca4(naca_digits(*(sizes.values[key] for key in NACA_SHARES), "Its outline"))
    placed = []
    for hole in holes:
        x, y = float(hole.centre[0]), float(hole.centre[1])
        above = y - chord * foil.camber_height(x / chord) if 0.0 <= x <= chord else math.inf
        placed.append(replace(hole, centre=np.asarray([x, above, *hole.centre[2:]]), line="camber") if abs(above) <= SAME_MM else hole)
    return placed


def _plus(base: Any, step: Any, times: int) -> Any:
    """base + times x step, as a number or a reference: `step` is 0 or a reference to one size."""
    if times == 0 or step == 0:
        return copy.deepcopy(base)
    return {"size": step["size"], "times": times * step.get("times", 1), "plus": copy.deepcopy(base)}


def _step(step: np.ndarray, prefix: str, sizes: _Sizes, axes: tuple[str, str] = ("x", "y")) -> list[Any]:
    """A row's step: along one of the wall's axes, one size (`<prefix>_pitch_mm`); slanting, a size each way."""
    dx, dy = float(step[0]), float(step[1])
    if abs(dy) <= SAME_MM:
        return [sizes.place("pitch", dx, f"{prefix}_pitch_mm"), 0]
    if abs(dx) <= SAME_MM:
        return [0, sizes.place("pitch", dy, f"{prefix}_pitch_mm")]
    return [sizes.place("pitch", dx, f"{prefix}_pitch_{axes[0]}_mm"), sizes.place("pitch", dy, f"{prefix}_pitch_{axes[1]}_mm")]  # either may run back


def _shape(hole: _Hole, stem: str, sizes: _Sizes) -> dict[str, Any]:
    if hole.kind == "round":
        return {"is": "round", "diameter_mm": sizes.size(f"{stem}_diameter_mm", hole.dims[0])}
    if hole.kind == "slot":
        return {"is": "slot", "length_mm": sizes.size(f"{stem}_length_mm", hole.dims[0]), "width_mm": sizes.size(f"{stem}_width_mm", hole.dims[1]),
                "angle_degrees": hole.dims[2]}
    if hole.kind == "rectangle":
        shape = {"is": "rectangle", "width_mm": sizes.size(f"{stem}_width_mm", hole.dims[0]),
                 "height_mm": sizes.size(f"{stem}_height_mm", hole.dims[1])}
        if hole.radius > 0:
            shape["corner_radius_mm"] = sizes.size(f"{stem}_corner_radius_mm", hole.radius)
        return shape
    if hole.kind == "notch":  # centred on the surface it is placed from, so cut in half its height: its depth (amendment 23)
        return {"is": "rectangle", "width_mm": sizes.size(f"{stem}_width_mm", hole.dims[0]),
                "height_mm": {"size": sizes.size(f"{stem}_depth_mm", hole.dims[1])["size"], "times": 2}}
    shape = {"is": "polygon", "points_mm": [[hole.dims[k], hole.dims[k + 1]] for k in range(0, len(hole.dims), 2)]}
    if hole.radius > 0:
        radius = sizes.size(f"{stem}_corner_radius_mm", hole.radius)
        shape["corner_radii_mm"] = [copy.deepcopy(radius) if rounded else 0 for rounded in hole.rounded]
    return shape


@dataclass
class _Lin:
    """A number as the named sizes make it: each size times its factor, plus a number; written as a reference (`part_recipe`)."""

    terms: dict[str, float] = field(default_factory=dict)
    const: float = 0.0

    @staticmethod
    def of(ref: Any) -> _Lin:
        if not isinstance(ref, dict):
            return _Lin({}, float(ref))
        inner = _Lin.of(ref.get("plus", 0))
        terms = dict(inner.terms)
        terms[ref["size"]] = terms.get(ref["size"], 0.0) + float(ref.get("times", 1))
        return _Lin(terms, inner.const)

    def __add__(self, other: _Lin) -> _Lin:
        terms = dict(self.terms)
        for name, k in other.terms.items():
            terms[name] = terms.get(name, 0.0) + k
        return _Lin(terms, self.const + other.const)

    def times(self, k: float) -> _Lin:
        return _Lin({name: v * k for name, v in self.terms.items()}, self.const * k)

    def value(self, values: dict[str, float]) -> float:
        return self.const + sum(k * values[name] for name, k in self.terms.items())

    def ref(self) -> Any:
        named = [(name, k) for name, k in sorted(self.terms.items()) if abs(k) > 1e-6]  # a smaller factor is a direction's rounding
        out: Any = _n(self.const) if abs(self.const) > 1e-9 or not named else None
        for name, k in reversed(named):
            reference: dict[str, Any] = {"size": name}
            if abs(k - 1) > 1e-12:
                reference["times"] = round(k, 6) + 0.0
            if out is not None:
                reference["plus"] = out
            out = reference
        return out


def _side_a(normal: np.ndarray) -> np.ndarray:
    """A flat wall's normal turned to the side the description's reader calls A: up (+z), else +y, else +x (`part_recipe`). A file's
    walls are read to about a micrometre a metre, so a smaller part of the normal is no part of it: the description draws it as 0."""
    for axis in (2, 1, 0):
        if abs(float(normal[axis])) > 1e-6:
            return normal if normal[axis] > 0 else -normal
    return normal


@dataclass
class _Flange:
    wall: dict[str, Any]
    parent: str  # the id of the wall it stands on, in the part map
    side_of: int  # the side of that wall it stands on, counted round its corners
    height: float
    angle: float  # degrees from the plane of the wall it stands on, toward `turn`
    turn: str  # "a" or "b"
    way: np.ndarray  # from its edge across it, in the description's axes
    normal: np.ndarray  # its side A, as the description's reader names it
    plane: _Plane  # its own axes, where its holes are placed (amendment 6)
    holes: list[_Hole]
    span: tuple[float, float] | None = None  # along part of the side (amendment 7): from and to, from that side's first corner
    set_in: _Set | None = None  # a tab standing in from its sheet's edge, with its reliefs (amendment 12)
    out: np.ndarray | None = None  # across the side it stands on, away from that wall's middle, in the description's axes


@dataclass
class _Set:
    """A tab's place on its sheet as the sheet's outline shows it (ADR-0226 amendment 12): how far in from the sheet's edge the walls
    meet drawn sharp, the way out across that edge in the file's axes, and its bend reliefs' width along the edge and depth into
    the sheet from that line (None: none)."""

    inset: float
    out: np.ndarray
    relief: tuple[float, float] | None
    relief_shape: str = "rectangle"  # its reliefs' ends square, or "obround": a half circle as wide as the relief (amendment 13)


def _set_in(base: dict[str, Any], order: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, _Set]:
    """Each tab on the base that a CAD program has set in from the sheet's edge or relieved, read from the sheet's outline beside
    each end of it short of a corner: a step out to a line running on beyond it (set in), or a notch back from the line the walls
    meet on, along the edge and out past that line to the edge running on beyond it (a relief, and the inset where it steps out
    past the line). Both ends alike, the outline is redrawn as the edge the tab stands in from: the notches filled, the line under
    the tab carried out to the edge. A sheet notched any other way is left as it is, its corners its own (amendment 12)."""
    found: dict[str, _Set] = {}
    normal = _way(_vector(base.get("normal"), "The wall's facing"))
    middle = _vector(base.get("centre_mm"), "The wall's centre")
    for child, parent in order:
        if parent is not base:
            continue
        own = [pc for pc in _outline_pieces(child) if isinstance(pc, dict)]
        if len(own) != 4 or any(pc.get("is") != "line" for pc in own):
            continue
        feet = [(_vector(pc["from_mm"], "A piece's start"), _vector(pc["to_mm"], "A piece's end")) for pc in own]
        pieces = _outline_pieces(base)
        n = len(pieces)
        seam = next((k for k, pc in enumerate(pieces) if isinstance(pc, dict) and pc.get("is") == "line"
                     and any(min(np.linalg.norm(_vector(pc["from_mm"], "A piece's start") - c) + np.linalg.norm(_vector(pc["to_mm"], "A piece's end") - d),
                                 np.linalg.norm(_vector(pc["from_mm"], "A piece's start") - d) + np.linalg.norm(_vector(pc["to_mm"], "A piece's end") - c))
                             <= 2 * SAME_MM for c, d in feet)), None)
        if seam is None or n < 5:
            continue
        a, b = _vector(pieces[seam]["from_mm"], "A piece's start"), _vector(pieces[seam]["to_mm"], "A piece's end")
        along = _way(b - a)
        out = _way(np.cross(along, normal))  # the outline runs counterclockwise seen from side A, so the sheet lies to its left
        if float((middle - a) @ out) >= 0:  # and the flange's way out is away from the sheet's middle, as the description draws it
            continue
        ends = [_set_end(pieces, seam, step, along * step, out) for step in (1, -1)]
        if any(end is None for end in ends) or all(end == "corner" for end in ends):
            continue
        read = [end for end in ends if isinstance(end, _End)]
        if any(not end.same(read[0]) for end in read[1:]) or (read[0].inset <= SAME_MM and read[0].relief is None):
            continue
        inset, relief, shape = max(read[0].inset, 0.0), read[0].relief, read[0].shape
        cut = [end.pieces if isinstance(end, _End) else 0 for end in ends]
        if n < 1 + sum(cut) + 2:
            continue
        _fill(base, seam, cut, inset, out, relief, [end == "corner" for end in ends], shape)
        found[str(child["id"])] = _Set(inset, out, relief, shape)
    return found


@dataclass(frozen=True)
class _End:
    """How a sheet's outline runs on from one end of a tab (`_set_end`): the inset, the relief (width, depth) or None, its ends' shape,
    and how many pieces of the outline the step or the relief takes."""

    inset: float
    relief: tuple[float, float] | None
    shape: str
    pieces: int

    def same(self, other: _End) -> bool:
        if abs(self.inset - other.inset) > SAME_MM or (self.relief is None) != (other.relief is None) or self.shape != other.shape:
            return False
        return self.relief is None or other.relief is None or max(abs(a - b) for a, b in zip(self.relief, other.relief)) <= SAME_MM


def _set_end(pieces: list[dict[str, Any]], seam: int, step: int, away: np.ndarray, out: np.ndarray) -> _End | str | None:
    """How a sheet's outline runs on from one end of the line a tab stands on (`step` 1: on from its end; -1: back from its start),
    `away` along it from the tab, `out` across it: "corner" where it turns into the sheet at a corner of it (the tab runs to the
    corner); an inset alone where it steps out by it and runs on (0 where it runs straight on); a relief where it is notched back,
    along (square, or round across a half circle as wide as the notch, amendment 13) and out past the line; None for anything else."""
    n = len(pieces)

    def half_round(j: int) -> tuple[float, int] | None:  # a half circle from the j-th piece on, in one arc or more, its ends `away`
        first = pieces[(seam + step * j) % n]
        if not isinstance(first, dict) or first.get("is") != "arc":
            return None
        centre, radius = _vector(first["centre_mm"], "An arc's centre"), float(first["radius_mm"])
        used, turned, last = 1, abs(float(first["turn_degrees"])), first
        while turned < 180.0 - TANGENT_DEGREES and used < 4:
            more = pieces[(seam + step * (j + used)) % n]
            if (not isinstance(more, dict) or more.get("is") != "arc" or abs(float(more["radius_mm"]) - radius) > SAME_MM
                    or float(np.linalg.norm(_vector(more["centre_mm"], "An arc's centre") - centre)) > SAME_MM):
                return None
            used, turned, last = used + 1, turned + abs(float(more["turn_degrees"])), more
        a = _vector(first["from_mm"] if step > 0 else first["to_mm"], "An arc's start")
        b = _vector(last["to_mm"] if step > 0 else last["from_mm"], "An arc's end")
        width = float(np.linalg.norm(b - a))
        if (abs(turned - 180.0) > TANGENT_DEGREES or abs(width - 2 * radius) > SAME_MM or width <= SAME_MM
                or not _runs_on((b - a) / width, away) or float(np.linalg.norm((a + b) / 2 - centre)) > SAME_MM):
            return None
        return width, used

    def run(j: int, way: np.ndarray) -> float | None:  # the length of the j-th piece on from that end, where it is a line running `way`
        pc = pieces[(seam + step * j) % n]
        if not isinstance(pc, dict) or pc.get("is") != "line":
            return None
        a, b = _vector(pc["from_mm"], "A piece's start"), _vector(pc["to_mm"], "A piece's end")
        v = (b - a) if step > 0 else (a - b)
        length = float(np.linalg.norm(v))
        return length if length > SAME_MM and _runs_on(v / length, way) else None

    if run(1, away) is not None:
        return _End(0.0, None, "rectangle", 0)
    stepped = run(1, out)
    if stepped is not None:
        return _End(stepped, None, "rectangle", 1) if run(2, away) is not None else None
    depth = run(1, -out)
    if depth is None:
        return None
    width, used, shape = run(2, away), 1, "rectangle"
    if width is None:
        rounded = half_round(2)
        if rounded is None:
            return "corner" if run(2, -away) is not None else None
        (width, used), shape = rounded, "obround"
    back = run(2 + used, out)
    if back is None or run(3 + used, away) is None or back - depth < -SAME_MM:
        return None
    return _End(back - depth, (width, depth + (width / 2 if shape == "obround" else 0.0)), shape, 2 + used)


def _fill(base: dict[str, Any], seam: int, cut: list[int], inset: float, out: np.ndarray, relief: tuple[float, float] | None,
          corner: list[bool], shape: str = "rectangle") -> None:
    """A sheet's outline redrawn as the edge a tab stands in from (`_set_in`): the `cut` pieces on from each end of the line it
    stands on gone (the relief's notch, or the step out), that line carried out by `inset` to the edge, the pieces it now meets
    running on to it; and the sheet's area and centre with the strip and the notches filled."""
    pieces = _outline_pieces(base)
    n = len(pieces)
    a, b = _vector(pieces[seam]["from_mm"], "A piece's start"), _vector(pieces[seam]["to_mm"], "A piece's end")
    shift = inset * out
    pieces[seam]["from_mm"], pieces[seam]["to_mm"] = [float(v) for v in a + shift], [float(v) for v in b + shift]
    pieces[(seam + cut[0] + 1) % n]["from_mm"] = pieces[seam]["to_mm"]
    pieces[(seam - cut[1] - 1) % n]["to_mm"] = pieces[seam]["from_mm"]
    gone = {(seam + j) % n for j in range(1, cut[0] + 1)} | {(seam - j) % n for j in range(1, cut[1] + 1)}
    pieces[:] = [pc for k, pc in enumerate(pieces) if k not in gone]
    added = [(float(np.linalg.norm(b - a)) * inset, (a + b) / 2 + shift / 2)]
    if relief is not None:
        width, depth = relief
        for end, away, is_corner in ((b, _way(b - a), corner[0]), (a, _way(a - b), corner[1])):
            if not is_corner and shape == "obround":  # a strip as deep as its straight sides, and a half circle below it
                r = width / 2
                added += [(width * (inset + depth - r), end + r * away + (inset - depth + r) / 2 * out),
                          (math.pi * r * r / 2, end + r * away - (depth - r + 4 * r / (3 * math.pi)) * out)]
            elif not is_corner:
                added.append((width * (inset + depth), end + width / 2 * away + (inset - depth) / 2 * out))
    area = float(base.get("area_mm2") or 0.0)
    centre = _vector(base.get("centre_mm"), "A wall's centre")
    more = sum(w for w, _ in added)
    if area + more > 0:
        base["centre_mm"] = [float(v) for v in (area * centre + sum(w * c for w, c in added)) / (area + more)]
    base["area_mm2"] = area + more


def _corner_lins(outline: dict[str, Any]) -> list[list[_Lin]] | None:
    """A rectangle's or a polygon's corners in the description, as sums of named sizes (x, y, z); None for any other outline."""
    zero = _Lin()
    if outline["is"] == "rectangle":
        w, length = _Lin.of(outline["width_mm"]), _Lin.of(outline["length_mm"])
        return [[zero, zero, zero], [w, zero, zero], [w, length, zero], [zero, length, zero]]
    if outline["is"] == "polygon":
        return [[_Lin.of(x), _Lin.of(y), zero] for x, y in outline["points_mm"]]
    return None


def _stands(own: list[np.ndarray], lines: list[tuple[np.ndarray, np.ndarray]], sides: list[np.ndarray]) -> tuple[int, int] | None:
    """Which side k of a flange's four corners is a straight edge (one of `lines`) of the wall it stands on, and on which side j of that
    wall's corners it lies; None when no side is."""
    for k in range(4):
        a, b = own[k], own[(k + 1) % 4]
        if not any(min(np.linalg.norm(a - c) + np.linalg.norm(b - d), np.linalg.norm(a - d) + np.linalg.norm(b - c)) <= 2 * SAME_MM
                   for c, d in lines):
            continue
        for j in range(len(sides)):
            p, q = sides[j], sides[(j + 1) % len(sides)]
            run = float(np.linalg.norm(q - p))
            t = (q - p) / run
            off = [float(np.linalg.norm((point - p) - float((point - p) @ t) * t)) for point in (a, b)]
            if max(off) <= SAME_MM and -SAME_MM <= float(((a + b) / 2 - p) @ t) <= run + SAME_MM:
                return k, j
    return None


def _standing(order: list[tuple[dict[str, Any], dict[str, Any]]], base: dict[str, Any], outline: dict[str, Any], frame: _Frame,
              sizes: _Sizes, set_in: dict[str, _Set] | None = None) -> list[_Flange]:
    """The walls standing on the base, and on each other, as flanges (ADR-0226 amendment 4): each a rectangle along a straight side
    of the wall it stands on, the whole of it or part of it (amendment 7), by its height from that side and its angle from that wall's
    plane, with its holes in its own axes (amendment 6); a tab set in from its sheet's edge (`set_in`, amendment 12) standing on the
    side it is set in from. Anything else is said, never guessed."""
    set_in = set_in or {}
    corners_lin = _corner_lins(outline)
    if corners_lin is None:
        raise _NotRead(f"Walls stand on its {outline['is']} outline, and a flange is drawn on a straight side of a rectangle or a "
                       "polygon today")
    corners = {str(base["id"]): [np.asarray([c.value(sizes.values) for c in corner]) for corner in corners_lin]}
    normals = {str(base["id"]): np.asarray([0.0, 0.0, 1.0])}
    found: list[_Flange] = []
    for wall, parent in order:
        ident, under = str(wall["id"]), str(parent["id"])
        what = f"The wall {ident}, standing on {under},"
        loops = [lp for lp in wall["loops"] if isinstance(lp, dict)]
        outer = [lp for lp in loops if lp.get("is") == "outline"]
        pieces = outer[0].get("pieces") if len(outer) == 1 else None
        if not isinstance(pieces, list) or len(pieces) != 4 or any(not isinstance(pc, dict) or pc.get("is") != "line" for pc in pieces):
            raise _NotRead(f"{what} is no rectangle, and a flange is drawn as a rectangle along a straight side today")
        own = [frame.place(pc["from_mm"]) for pc in pieces]
        lines = [(frame.place(pc["from_mm"]), frame.place(pc["to_mm"]))
                 for lp in parent["loops"] if isinstance(lp, dict) and lp.get("is") == "outline"
                 for pc in lp.get("pieces") or [] if isinstance(pc, dict) and pc.get("is") == "line"]
        sides = corners[under]
        placed = set_in.get(ident)
        shift = frame.way(placed.inset * placed.out) if placed is not None else np.zeros(3)
        stood = _stands([corner + shift for corner in own], lines, sides)
        if stood is None:
            raise _NotRead(f"{what} does not stand along one straight side of it, and a flange is drawn along a straight side today")
        k, j = stood
        a, b = own[k], own[(k + 1) % 4]
        far = (own[(k + 2) % 4] + own[(k + 3) % 4]) / 2
        across = far - (a + b) / 2
        height = float(np.linalg.norm(across))
        way = across / height
        if (min(np.linalg.norm(own[(k + 2) % 4] - (b + across)), np.linalg.norm(own[(k + 2) % 4] - (a + across))) > SAME_MM
                or abs(float(way @ (b - a))) > SAME_MM):
            raise _NotRead(f"{what} is no rectangle square to the side it stands on, and a flange is drawn so today")
        p, q = sides[j], sides[(j + 1) % len(sides)]
        along = (q - p) / float(np.linalg.norm(q - p))
        span = None
        s0, s1 = sorted(float((e - p) @ along) for e in (a, b))
        if s0 > SAME_MM or s1 < float(np.linalg.norm(q - p)) - SAME_MM:
            p, q, span = p + s0 * along, p + s1 * along, (s0, s1)
        normal = normals[under]
        out = np.cross(along, normal)
        if float((frame.place(parent["centre_mm"]) - p) @ out) > 0:  # away from the middle of the wall it stands on, as it is drawn
            out = -out
        lift = float(way @ normal)
        angle = math.degrees(math.atan2(abs(lift), float(way @ out)))
        if not SAME_DEGREES < angle < 180 - SAME_DEGREES:
            raise _NotRead(f"{what} lies in that wall's plane, so it is no flange")
        if placed is not None and placed.inset > SAME_MM and float(shift @ out) <= 0:
            raise _NotRead(f"{what} is set in from that side toward the middle of it, and a tab is set in from the side it stands on")
        p, q = p - shift, q - shift  # where the walls meet drawn sharp
        corners[ident] = [p, q, q + height * way, p + height * way]
        normals[ident] = _side_a(np.cross(along, way))
        u = _side_a(along)  # its holes' axes, as the description draws them: along its edge from the end it runs from, up from it
        read = frame.way(_vector(wall.get("normal"), f"The facing of {ident}"))
        plane = _Plane(frame, p if float(u @ along) > 0 else q, u, way, 1.0 if float(np.cross(u, way) @ read) > 0 else -1.0)
        holes = [_hole(lp, plane) for lp in loops if lp.get("is") == "hole"]
        found.append(_Flange(wall, under, j, height, angle, "a" if lift > 0 else "b", way, normals[ident], plane, holes, span, placed,
                             out))
    return found


def _flanges(found: list[_Flange], base: dict[str, Any], outline: dict[str, Any], sizes: _Sizes, bends: Bends
             ) -> tuple[list[dict[str, Any]], list[dict[str, dict[str, Any] | None]]]:
    """The flanges' moves: flanges of one height and angle, along whole sides or along parts of sides of one length, are one family
    and share those sizes; each bend's radius a size. A flange along part of a side (amendment 7) by its length and the place of its
    middle along that side, from the end its holes' u runs from: half the side where it is centred, half its own length where it
    runs to that end, the side less half its length where it runs to the other, else a size of its own. And for each flange the
    sizes a hole's place in it may be half of: its edge's length (`along`) where one size is it, its height (`up`)."""
    corners_lin = {str(base["id"]): _corner_lins(outline)}
    families: list[list[_Flange]] = []

    def run(flange: _Flange) -> float | None:  # its length along a part of a side; None along the whole side
        return None if flange.span is None else flange.span[1] - flange.span[0]

    for flange in found:
        family = next((f for f in families if abs(f[0].height - flange.height) <= SAME_MM and abs(f[0].angle - flange.angle) <= SAME_DEGREES
                       and (run(f[0]) is None) == (run(flange) is None) and abs((run(f[0]) or 0.0) - (run(flange) or 0.0)) <= SAME_MM),
                      None)
        if family is None:
            families.append([flange])
        else:
            family.append(flange)
    named: dict[str, tuple[str, str, str | None, str]] = {}
    for n, family in enumerate(families):
        stem = ("flanges" if len(family) > 1 else "flange") + ("" if len(families) == 1 else f"_{chr(ord('a') + n)}")
        height = sizes.size(f"{stem}_height_mm", float(np.mean([f.height for f in family])))["size"]
        angle = sizes.size(f"{stem}_angle_degrees", float(np.mean([f.angle for f in family])))["size"]
        length = (None if family[0].span is None
                  else sizes.size(f"{stem}_length_mm", float(np.mean([run(f) or 0.0 for f in family])))["size"])
        for flange in family:
            named[str(flange.wall["id"])] = (height, angle, length, stem)
    radii: list[float] = []
    for flange in found:  # the bends' radii in the order the flanges are built, one size for each radius
        radius = bends.get(frozenset((str(flange.wall["id"]), flange.parent)), 0.0)
        if radius > 0 and not any(abs(radius - r) <= SAME_MM for r in radii):
            radii.append(radius)
    bend_names = [(r, sizes.size(f"bend_{letter}_radius_mm" if letter else "bend_radius_mm", r)) for letter, r in
                  zip(_letters(len(radii)), radii, strict=True)]
    insets: list[float] = []  # the tabs' insets and reliefs, likewise (amendment 12)
    reliefs: list[tuple[float, float]] = []
    for flange in found:
        placed = flange.set_in
        if placed is not None and placed.inset > SAME_MM and not any(abs(placed.inset - i) <= SAME_MM for i in insets):
            insets.append(placed.inset)
        if placed is not None and placed.relief is not None and not any(max(abs(placed.relief[0] - w), abs(placed.relief[1] - d)) <= SAME_MM
                                                                         for w, d in reliefs):
            reliefs.append(placed.relief)
    inset_names = [(i, sizes.size(f"tab_inset_{letter}_mm" if letter else "tab_inset_mm", i)) for letter, i in
                   zip(_letters(len(insets)), insets, strict=True)]
    relief_names = [((w, d), sizes.size(f"relief_{letter}_width_mm" if letter else "relief_width_mm", w),
                     sizes.size(f"relief_{letter}_depth_mm" if letter else "relief_depth_mm", d))
                    for letter, (w, d) in zip(_letters(len(reliefs)), reliefs, strict=True)]
    moves, ids, centred = [], {str(base["id"]): PLATE}, []
    places: dict[str, list[tuple[float, str]]] = {}  # each family's places along a side, as named
    for n, flange in enumerate(found, start=1):
        ident = str(flange.wall["id"])
        ids[ident] = f"flange-{n}"
        stands = corners_lin[flange.parent]
        p, q = stands[flange.side_of], stands[(flange.side_of + 1) % len(stands)]
        height, angle, length, stem = named[ident]
        move = {"id": ids[ident], "move": "flange",
                "on": {"wall": ids[flange.parent], "edge_at_mm": [(c + d).times(0.5).ref() for c, d in zip(p, q)]},
                "height_mm": {"size": height}, "angle_degrees": {"size": angle}, "side": flange.turn}
        radius = bends.get(frozenset((ident, flange.parent)), 0.0)
        if radius > 0:
            move["bend_radius_mm"] = copy.deepcopy(next(ref for r, ref in bend_names if abs(r - radius) <= SAME_MM))
        edge = [d + c.times(-1) for c, d in zip(p, q)]  # the side it stands on, start to end, as sums of sizes
        axis = int(np.argmax(np.abs(flange.plane.u)))
        square = abs(abs(flange.plane.u[axis]) - 1.0) <= 1e-9  # it runs along an axis: its length is a sum of sizes
        side = edge[axis].times(1.0 if edge[axis].value(sizes.values) >= 0 else -1.0)
        named_side = [(name, k) for name, k in side.terms.items() if abs(k) > 1e-6]
        one = square and len(named_side) == 1 and abs(named_side[0][1] - 1.0) <= 1e-9 and abs(side.const) <= 1e-9
        a, b = p, q
        if flange.span is not None and length is not None:
            ends = np.asarray([[c.value(sizes.values) for c in point] for point in (p, q)])
            whole = float(np.linalg.norm(ends[1] - ends[0]))
            t = (ends[1] - ends[0]) / whole
            forward = float(flange.plane.u @ t) > 0
            s0, s1 = flange.span
            low, high = (s0, s1) if forward else (whole - s1, whole - s0)
            middle, own = (low + high) / 2, _Lin({length: 1.0})
            if one and abs(middle - whole / 2) <= SAME_MM:
                place = side.times(0.5)
            elif abs(low) <= SAME_MM:
                place = own.times(0.5)
            elif square and abs(high - whole) <= SAME_MM:
                place = side + own.times(-0.5)
            else:
                known = places.setdefault(stem, [])
                name = next((nm for v, nm in known if abs(v - middle) <= SAME_MM), None)
                if name is None:
                    name = f"{stem}_along_mm" if not known else f"{stem}_along_{len(known) + 1}_mm"
                    sizes.size(name, middle)
                    known.append((middle, name))
                place = _Lin({name: 1.0})
            move["length_mm"], move["along_mm"] = {"size": length}, place.ref()
            span = side if square else _Lin({}, whole)
            from_low, from_high = place + own.times(-0.5), place + own.times(0.5)
            first, last = (from_low, from_high) if forward else (span + from_high.times(-1.0), span + from_low.times(-1.0))
            a = [c + first.times(float(k)) for c, k in zip(p, t)]
            b = [c + last.times(float(k)) for c, k in zip(p, t)]
        placed = flange.set_in
        if placed is not None and placed.relief is not None:
            _, width, depth = next(named for named in relief_names if max(abs(named[0][0] - placed.relief[0]),
                                                                          abs(named[0][1] - placed.relief[1])) <= SAME_MM)
            move["relief_width_mm"], move["relief_depth_mm"] = copy.deepcopy(width), copy.deepcopy(depth)
            if placed.relief_shape != "rectangle":
                move["relief_shape"] = placed.relief_shape
        if placed is not None and placed.inset > SAME_MM and flange.out is not None:
            inset = next(ref for i, ref in inset_names if abs(i - placed.inset) <= SAME_MM)
            move["inset_mm"] = copy.deepcopy(inset)
            back = [_Lin({inset["size"]: -float(v)}) if abs(float(v)) > 1e-9 else _Lin() for v in flange.out]
            a, b = [c + k for c, k in zip(a, back)], [c + k for c, k in zip(b, back)]  # where the walls meet drawn sharp
        moves.append(move)
        rise = [_Lin({height: float(v)}) for v in flange.way]
        corners_lin[ident] = [a, b, [c + r for c, r in zip(b, rise)], [c + r for c, r in zip(a, rise)]]
        along = ({"size": length, "value": sizes.values[length]} if length is not None
                 else {"size": named_side[0][0], "value": sizes.values[named_side[0][0]]} if one else None)
        centred.append({"along": along, "up": {"size": height, "value": sizes.values[height]}})
    return moves, centred


# --- a section swept along a length (amendment 15) --------------------------------------------------------------------------------

SECTION = "section"  # the id of the profile move a part of one section is rebuilt as


def _stands_in(part_map: Any) -> bool:
    """Whether the part is rebuilt as a section swept along its length (`_section`): a wall of it stands on another inside it, a tee
    (a web on a skin, a blade on a panel); two flat walls run on from each other in one plane (amendment 17), as a surface model drawn
    for meshing draws a flange in two pieces where its web stands; two flat walls pass through each other (amendment 20, a blade
    drawn through a skin); or its walls, every one flat, close round on themselves at corners (amendment 18: a box beam, a cell)."""
    joins = part_map.get("wall_joins") if isinstance(part_map, dict) else None
    if not isinstance(joins, list):
        return False
    flat = {str(w.get("id")) for w in part_map.get("walls") or [] if isinstance(w, dict) and (w.get("shape") or {}).get("is") == "flat"}
    if any(isinstance(j, dict) and (j.get("is") == "tee" or j.get("is") in ("smooth", "crossing")
                                    and {str(j.get("wall")), str(j.get("with"))} <= flat) for j in joins):
        return True  # a crossing too (amendment 20): a blade drawn through a skin
    # flat walls closing round on themselves at corners (amendment 18): a box beam, a cell of a section
    root = {ident: ident for ident in flat}

    def top(ident: str) -> str:
        while root[ident] != ident:
            ident = root[ident]
        return ident

    for j in joins:
        a, b = (str(j.get(k)) for k in ("wall", "with")) if isinstance(j, dict) else ("", "")
        if isinstance(j, dict) and j.get("is") == "corner" and a in flat and b in flat:
            if top(a) == top(b):
                return len(flat) == len(part_map.get("walls") or [])
            root[top(a)] = top(b)
    return False


def _rectangle(wall: dict[str, Any], what: str) -> np.ndarray:
    """A flat wall's four corners, in order round it, where its outline is a rectangle of four straight sides (its holes aside)."""
    pieces = _outline_pieces(wall)
    if len(pieces) != 4 or any(not isinstance(pc, dict) or pc.get("is") != "line" for pc in pieces):
        raise _NotRead(f"{what} is not a rectangle of four straight sides, and a part whose walls stand on each other is rebuilt from "
                       "walls of one section swept along one length")
    corners = np.asarray([_vector(pc.get("from_mm"), "A piece's start") for pc in pieces])
    for k in range(4):
        one, two = corners[(k + 1) % 4] - corners[k], corners[(k + 2) % 4] - corners[(k + 1) % 4]
        if abs(float(_way(one) @ _way(two))) > math.sin(math.radians(TANGENT_DEGREES)):
            raise _NotRead(f"{what} is not a rectangle of four straight sides, and a part whose walls stand on each other is rebuilt "
                           "from walls of one section swept along one length")
    return corners


def _splits(joins: list[tuple[str, str, str, str | None]], corners: dict[str, np.ndarray]) -> list[tuple[str, str, str]]:
    """Each wall drawn in two pieces running on from each other in one plane (a smooth join of two flat walls), with the one wall
    that stands where they meet, joined at a corner to each (amendment 17): as (the wall standing, one piece, the other). The pieces
    run on in one polyline of the section and the wall standing is a branch whose end stands there, as an I beam drawn for meshing
    has its flanges in two pieces each side of its web. Two walls standing there, one on each face, that themselves run on from each
    other through it (amendment 20: a cross, a skin with a blade on each face in line) are each answered, and so are the skin's pieces
    standing between theirs: each pair runs on in one polyline, the two crossing where each runs straight on. Two pieces each standing
    on one face of a whole wall where they meet are no split either: they run on in one polyline through the wall's segment, each
    piece a tee on it. Two pieces with no wall standing between them, or more walls than these, are not rebuilt."""
    corner = {frozenset((a, b)) for a, b, kind, _ in joins if kind == "corner"}
    smooth = {frozenset((a, b)) for a, b, kind, _ in joins if kind == "smooth"}
    tee = {frozenset((a, b)) for a, b, kind, _ in joins if kind == "tee"}
    found: list[tuple[str, str, str]] = []
    for a, b, kind, _ in joins:
        if kind != "smooth":
            continue
        line = [p for p in corners[a] if min(float(np.linalg.norm(p - q)) for q in corners[b]) <= SAME_MM]
        if len(line) != 2:
            raise _NotRead(f"Its walls {a} and {b} run on from each other in one plane but do not meet along a side of each, which is not "
                           "rebuilt yet")
        on_it = [w for w, c in corners.items() if w not in (a, b)
                 and sum(min(float(np.linalg.norm(p - q)) for q in c) <= SAME_MM for p in line) == 2]
        standing = [w for w in on_it if {frozenset((w, a)), frozenset((w, b))} <= corner]
        if not on_it and any({frozenset((w, a)), frozenset((w, b))} <= tee for w in corners if w not in (a, b)):
            continue  # two pieces standing on the two faces of a whole wall where they meet (amendment 20): one polyline through it
        if not standing:
            raise _NotRead(f"Its walls {a} and {b} {_JOIN_WORDS['smooth']} with no wall standing where they meet, which is not rebuilt yet")
        crossing = len(on_it) == 2 and len(standing) == 2 and frozenset(standing) in smooth  # a blade on each face, in line (am. 20)
        if len(on_it) > 1 and not crossing:
            raise _NotRead(f"More than one wall stands where its walls {a} and {b} run on from each other, which is not rebuilt yet")
        found += [(stem, a, b) for stem in standing]
    return found


def _ring(start: str, near: dict[str, list[str]], ends: dict[str, list[np.ndarray]], key) -> tuple[list[str], list[np.ndarray]]:
    """Walls joined at corners round a cell (amendment 18), as one closed polyline: its walls in order and its points, the last its
    first, from the corner whose place comes first (`key`) toward the nearer of its two neighbours, so the polyline does not depend on
    the order the file lists its walls in."""
    chain, previous = [start], None
    while True:
        onward = [n for n in near[chain[-1]] if n != previous]
        if onward[0] == start or len(chain) > len(near):
            break
        previous, chain = chain[-1], chain + onward[:1]
    corners = []  # corners[k]: where chain[k - 1] meets chain[k], so chain[k] runs from corners[k] to corners[k + 1]
    for k, ident in enumerate(chain):
        a, b = ends[ident]
        corners.append(a if min(float(np.linalg.norm(a - q)) for q in ends[chain[k - 1]]) <= SAME_MM else b)
    n = len(chain)
    first = min(range(n), key=lambda k: key(corners[k]))
    if key(corners[(first + 1) % n]) <= key(corners[(first - 1) % n]):
        order = [(first + k) % n for k in range(n)]
        walls = [chain[k] for k in order]
    else:
        order = [(first - k) % n for k in range(n)]
        walls = [chain[(k - 1) % n] for k in order]
    points = [corners[k] for k in order]
    return walls, points + [points[0]]


def _section(part_map: dict[str, Any]) -> tuple[dict[str, Any], _Frame]:
    """A part whose walls stand on each other (a tee) rebuilt as one section swept straight along its length (amendment 15): every wall
    flat, a rectangle square to the section, two of its sides along the part (an I or T beam, a panel with blades, a wing box whose
    skins run past its spars). A wall may start or end short of the part's ends (amendment 21: a stiffener running out on a skin): its
    polyline runs along part of the length, `branches_along_mm`, each place where a wall starts or ends a size along y as places
    across and up are (`step_y1_mm`, ...); the walls of one polyline run alike, and the first runs the whole length. The section is the walls' segments in it: the segments joined at
    corners are one polyline, and each polyline stands on another, or another on it, where a tee joins them. Two walls running on
    from each other in one plane with one wall standing where they meet are one polyline through that point, and the wall standing
    a branch whose end stands there (amendment 17, `_splits`: an I beam drawn for meshing, its flanges in two pieces at its web). Walls
    joined at corners round a cell are one closed polyline (amendment 18, `_ring`: a box beam, a box with webs inside it), its last
    point its first, from its corner whose place comes first; a section closes round one cell, and walls closing round two apart are
    not rebuilt yet. The first polyline is the closed one, or else the one with the wall most walls stand on (the base); the others
    follow as they meet those before them. The base is the wall most walls stand on, then the one most others are square or
    parallel to (amendment 18, so a tapering box lies on its square side), then the widest. Axes: y
    along the length, z the base wall's normal turned toward the walls standing on it, x across (y x z); the origin where x, y and z
    are least. Where walls tie as the base, or the section is alike both ways across or up, the choice whose places come first from
    the least, then whose holes do (amendment 16), so that the description does not depend on how the file was turned. Each wall's
    holes are cutouts in it, in its own axes (amendment 16): along the part, and across the wall from its lower end (its end where x
    is least, where it lies flat). Every place in the section is a size it shares with the places in line with it: x from 0 to `width_mm`, z from 0 to
    `height_mm`, a place half way across the size's half, a place as far from the far side as one before it is from the near side that
    size taken back from the far side's, and each other place `step_x1_mm`, `step_z1_mm`, ... in turn; `length_mm` along y."""
    for body in part_map.get("bodies") or []:
        if isinstance(body, dict) and body.get("is") not in ("walls", "surfaces"):
            raise _NotRead("Part of the file is not a wall (a block, or faces no wall explains), so the part cannot be rebuilt from its walls")
    walls = part_map.get("walls")
    if not isinstance(walls, list) or len(walls) < 2:
        raise _NotRead("The part map holds no walls joined to each other")
    if len(walls) > MOST_WALLS:
        raise _NotRead(f"The part has {len(walls)} walls, and a part is rebuilt from at most {MOST_WALLS}")
    by_id: dict[str, dict[str, Any]] = {}
    for wall in walls:
        ident = str(wall.get("id")) if isinstance(wall, dict) else ""
        by_id[ident] = _checked(wall, f"Its wall {ident}")
        if wall.get("drawn_as") == "solid":
            raise _NotRead("Its walls stand on each other in a solid, and such a part is rebuilt from a model of surfaces today")
    corners = {ident: _rectangle(wall, f"Its wall {ident}") for ident, wall in by_id.items()}
    joins: list[tuple[str, str, str, str | None]] = []
    for join in part_map.get("wall_joins") or []:
        a, b = (str(join.get(k)) for k in ("wall", "with")) if isinstance(join, dict) else ("", "")
        if a not in by_id or b not in by_id:
            raise _NotRead("The part map's joins name walls it does not hold")
        kind = join.get("is")
        if kind not in ("corner", "tee", "smooth", "crossing"):
            raise _NotRead(f"Its walls {a} and {b} {_JOIN_WORDS.get(kind, f'meet as a {kind}')}, which is not rebuilt yet")
        joins.append((a, b, str(kind), str(join.get("stem")) if kind == "tee" else None))
    splits = _splits(joins, corners)
    taken = {frozenset((stem, piece)) for stem, *pieces in splits for piece in pieces}

    # the length: a way every wall runs along, two sides of each along it; the part's length from where the first wall starts to where
    # the last ends. A wall may start or end short of the part's ends (amendment 21, a stiffener running out); where both ways would
    # do (walls in one plane), the way they all start and end alike, then the longer
    first = corners[next(iter(by_id))]
    found: list[tuple[bool, float, np.ndarray]] = []
    for side in (first[1] - first[0], first[2] - first[1]):
        y = _way(side)
        y = y if float(y[int(np.argmax(np.abs(y)))]) > 0 else -y
        spans = []
        for ident, c in corners.items():
            normal = _vector(by_id[ident].get("normal"), "A wall's facing")
            along = sum(1 for k in range(4) if abs(float(_way(c[(k + 1) % 4] - c[k]) @ y)) >= math.cos(math.radians(TANGENT_DEGREES)))
            if abs(float(normal @ y)) > math.sin(math.radians(TANGENT_DEGREES)) or along != 2:
                break
            spans.append((float((c @ y).min()), float((c @ y).max())))
        else:
            low, high = np.asarray(spans).T
            found.append((float(np.ptp(low)) <= SAME_MM and float(np.ptp(high)) <= SAME_MM, float(high.max() - low.min()), y))
    if not found:
        raise _NotRead("Its walls are not one section swept along one length (each square to the section, two sides of each along "
                       "the part), and a part whose walls stand on each other is rebuilt as such a section today")
    _, length, y = max(found, key=lambda f: (f[0], f[1]))
    whole = {ident: float(np.ptp(c @ y)) >= length - SAME_MM for ident, c in corners.items()}

    stems = {ident: 0 for ident in by_id}
    for a, b, kind, stem in joins:
        if kind == "tee":
            stems[b if stem == a else a] += 1
    for _, *pieces in splits:
        for piece in pieces:
            stems[piece] += 1
    width_of = {ident: float(np.ptp(c - np.outer(c @ y, y), axis=0).max()) for ident, c in corners.items()}
    def levels(way: np.ndarray) -> list[int]:  # the places across a way, from the least, as the sizes will name them
        found = [float(p @ way) for c in corners.values() for p in c]
        return [round((v - min(found)) / SAME_MM) for v in _levels(found)]

    def least(way: np.ndarray) -> list[np.ndarray]:  # the way, or the other, whose places come first from the least; both where alike
        one, other = levels(way), levels(-way)
        return [way] if one < other else [-way] if other < one else [way, -way]

    centres = [_vector(h.get("centre_mm"), "A hole's centre") for wall in by_id.values() for h in wall.get("holes") or []
               if isinstance(h, dict)]

    def holes_at(x: np.ndarray, z: np.ndarray) -> list[tuple[int, ...]]:  # the holes' centres in these axes, from the least corner
        axes = (x, np.cross(z, x), z)
        low = [min(float(p @ a) for c in corners.values() for p in c) for a in axes]
        return sorted(tuple(round((float(c @ a) - lo) / SAME_MM) for a, lo in zip(axes, low, strict=True)) for c in centres)

    # The base: the wall most walls stand on, then the most lined up with, then the widest; z its normal toward the walls standing on
    # it (where as many stand each way, the way whose places come first from the least), x across (y x z), the way whose places come
    # first from the least. Where walls tie as the base, or a way is alike both ways, the choice whose places, then whose holes
    # (amendment 16), come first: so the description does not depend on how the file was turned, nor on the order its walls are listed.
    facing = {ident: _vector(wall.get("normal"), "A wall's facing") for ident, wall in by_id.items()}
    square = math.sin(math.radians(TANGENT_DEGREES))
    aligned = {ident: sum(1 for other in by_id if other != ident and (abs(float(facing[ident] @ facing[other])) <= square
                                                                      or abs(float(facing[ident] @ facing[other])) >= 1 - square))
               for ident in by_id}  # the walls square or parallel to it: a ring's base is a wall the others line up with (amendment 18)
    rank = {ident: (not whole[ident], -stems[ident], -aligned[ident], -round(width_of[ident] / SAME_MM)) for ident in by_id}
    tied = sorted((i for i in by_id if rank[i] == min(rank.values())), key=lambda i: (int(i[1:]) if i[1:].isdigit() else 0, i))
    choices = []
    for n, ident in enumerate(tied):
        normal = _vector(by_id[ident].get("normal"), "A wall's facing")
        up = _way(normal - float(normal @ y) * y)
        centre = _vector(by_id[ident].get("centre_mm"), "A wall's centre")
        standing = [b if a == ident else a for a, b, kind, stem in joins if kind == "tee" and ident in (a, b) and stem != ident]
        standing += [stem for stem, *pieces in splits if ident in pieces]
        toward = sum(float((_vector(by_id[other].get("centre_mm"), "A wall's centre") - centre) @ up) for other in standing)
        for z in ([up if toward > 0 else -up] if abs(toward) > SAME_MM else least(up)):
            choices += [((levels(z), levels(x)), holes_at(x, z), n, ident, x, z) for x in least(_way(np.cross(y, z)))]
    *_, base, x, z = min(choices, key=lambda choice: choice[:3])
    y = np.cross(z, x)
    y0 = min(float(p @ y) for c in corners.values() for p in c)

    # each wall a segment of the section, in (x, z) from the least place
    ends: dict[str, list[np.ndarray]] = {}
    for ident, c in corners.items():
        flat = [np.asarray([float(p @ x), float(p @ z)]) for p in c]
        pair = [flat[0]] + [q for q in flat[1:] if float(np.linalg.norm(q - flat[0])) > SAME_MM][:1]
        if len(pair) != 2:
            raise _NotRead(f"Its wall {ident} is not square to the section")
        ends[ident] = pair
    every = np.asarray([p for pair in ends.values() for p in pair])
    low = every.min(axis=0)
    ends = {ident: [p - low for p in pair] for ident, pair in ends.items()}

    # the polylines: walls joined at corners, end to end, and the pieces of a wall drawn in two where a wall stands between them
    near: dict[str, list[str]] = {ident: [] for ident in by_id}
    for a, b, kind, _ in joins:
        if kind == "smooth" or kind == "corner" and frozenset((a, b)) not in taken:
            shared = [(i, j) for i in range(2) for j in range(2) if float(np.linalg.norm(ends[a][i] - ends[b][j])) <= SAME_MM]
            if len(shared) != 1:
                raise _NotRead(f"Its walls {a} and {b} meet at a corner that is not an end of each in the section")
            near[a].append(b)
            near[b].append(a)
    for ident, others in near.items():
        at_ends = [min(range(2), key=lambda i, o=o: min(float(np.linalg.norm(ends[ident][i] - q)) for q in ends[o])) for o in others]
        if len(at_ends) != len(set(at_ends)):
            raise _NotRead(f"Three or more of its walls meet at one corner (at {ident}), which is not rebuilt yet")
    lines: list[list[np.ndarray]] = []
    chains: list[list[str]] = []  # each polyline's walls, in the order its segments run
    ring: int | None = None  # the polyline closed round a cell, which the description states first (its section)
    line_of: dict[str, int] = {}
    key = lambda p: (round(float(p[0]) / SAME_MM), round(float(p[1]) / SAME_MM))  # noqa: E731
    for start in sorted(by_id, key=lambda i: (len(near[i]), i)):
        if start in line_of:
            continue
        if len(near[start]) == 2:  # every wall of it between two others: a ring round a cell (amendment 18)
            if ring is not None:
                raise _NotRead("Its walls close round two cells at corners apart from each other, and a section is rebuilt with one "
                               "closed polyline, its branches standing on it, today")
            ring = len(lines)
            chain, points = _ring(start, near, ends, key)
            for ident in chain:
                line_of[ident] = len(lines)
            lines.append(points)
            chains.append(chain)
            continue
        chain, previous = [start], None
        while True:
            onward = [n for n in near[chain[-1]] if n != previous]
            if not onward:
                break
            previous, chain = chain[-1], chain + onward[:1]
        points = []
        for k, ident in enumerate(chain):
            a, b = ends[ident]
            if k + 1 < len(chain):
                after = ends[chain[k + 1]]
                a, b = (b, a) if min(float(np.linalg.norm(a - q)) for q in after) < min(float(np.linalg.norm(b - q)) for q in after) else (a, b)
            elif k:
                a, b = (a, b) if float(np.linalg.norm(a - points[-1])) <= SAME_MM else (b, a)
            points += [a, b] if not points else [b]
        if key(points[-1]) < key(points[0]):
            points.reverse()
            chain.reverse()
        for ident in chain:
            line_of[ident] = len(lines)
        lines.append(points)
        chains.append(chain)
    linked: dict[int, set[int]] = {n: set() for n in range(len(lines))}
    for a, b, kind, _ in joins:
        if kind in ("tee", "crossing"):  # one standing on the other, or passing through it (amendment 20)
            linked[line_of[a]].add(line_of[b])
            linked[line_of[b]].add(line_of[a])
    for stem, piece, _ in splits:
        linked[line_of[stem]].add(line_of[piece])
        linked[line_of[piece]].add(line_of[stem])
    order = [line_of[base] if ring is None else ring]
    edge = list(order)
    while edge:
        nxt = sorted({m for n in edge for m in linked[n] if m not in order}, key=lambda m: key(lines[m][0]))
        order += nxt
        edge = nxt
    if len(order) != len(lines):
        raise _NotRead("Its walls are not all joined into one part, and a part is rebuilt from walls joined to each other")

    # where each polyline runs along the part (amendment 21): its walls from one place to another, alike; the first the whole length
    runs: list[tuple[float, float]] = []
    for chain in chains:
        spans = [(float((corners[i] @ y).min()) - y0, float((corners[i] @ y).max()) - y0) for i in chain]
        apart = next((i for i, span in zip(chain[1:], spans[1:], strict=True) if max(abs(span[0] - spans[0][0]),
                                                                                    abs(span[1] - spans[0][1])) > SAME_MM), None)
        if apart is not None:
            raise _NotRead(f"Its walls {chain[0]} and {apart} are joined in its section and run along different lengths of the part, "
                           "which is not rebuilt yet")
        runs.append(spans[0])
    if runs[order[0]][0] > SAME_MM or runs[order[0]][1] < length - SAME_MM:
        raise _NotRead(f"Its walls {', '.join(chains[order[0]])}, which the others stand on, stop short of the part's ends, and the "
                       "section a part is rebuilt from runs its whole length today")

    # the sizes: each place across (x) and up (z) a size it shares with the places in line with it
    sizes = _Sizes()
    width, height = (float(v) for v in every.max(axis=0) - low)
    axes = (("x", width, "width_mm"), ("z", height, "height_mm"))
    named: dict[int, list[tuple[float, Any]]] = {k: [(0.0, 0)] + ([(top, sizes.size(size, top))] if top > SAME_MM else [])
                                                 for k, (_, top, size) in enumerate(axes)}
    sizes.size("length_mm", length)
    for k, (letter, top, size) in enumerate(axes):
        known = named[k]
        inner = [v for v in _levels([float(p[k]) for line in lines for p in line]) if SAME_MM < v < top - SAME_MM]
        steps: list[tuple[float, str]] = []
        for value in inner:
            if abs(value - top / 2) <= SAME_MM:
                known.append((value, {"size": size, "times": 0.5}))
                continue
            mirror = next((name for v, name in steps if abs(top - v - value) <= SAME_MM), None)
            if mirror is not None:
                known.append((value, {"size": size, "plus": {"size": mirror, "times": -1}}))
                continue
            name = f"step_{letter}{len(steps) + 1}_mm"
            steps.append((value, name))
            known.append((value, sizes.size(name, value)))

    # along the part (amendment 21): where a wall starts or ends short of its ends, a size shared as across and up
    named[2] = [(0.0, 0), (length, {"size": "length_mm"})]
    steps = []
    for value in _levels([v for run in runs for v in run]):
        if SAME_MM < value < length - SAME_MM:
            mirror = next((name for v, name in steps if abs(length - v - value) <= SAME_MM), None)
            if abs(value - length / 2) <= SAME_MM:
                named[2].append((value, {"size": "length_mm", "times": 0.5}))
            elif mirror is not None:
                named[2].append((value, {"size": "length_mm", "plus": {"size": mirror, "times": -1}}))
            else:
                steps.append((value, f"step_y{len(steps) + 1}_mm"))
                named[2].append((value, sizes.size(steps[-1][1], value)))

    def at(k: int, value: float) -> Any:
        return copy.deepcopy(min(named[k], key=lambda level: abs(level[0] - value))[1])

    section = [[[at(0, float(p[0])), at(1, float(p[1]))] for p in lines[n]] for n in order]
    move: dict[str, Any] = {"id": SECTION, "move": "profile", "section_mm": section[0]}
    if len(section) > 1:
        move["branches_mm"] = section[1:]
    if any(runs[n][0] > SAME_MM or runs[n][1] < length - SAME_MM for n in order):  # a branch along part of the length (amendment 21)
        move["branches_along_mm"] = [None if runs[n][0] <= SAME_MM and runs[n][1] >= length - SAME_MM else
                                     [at(2, runs[n][0]), at(2, runs[n][1])] for n in order[1:]]
    move.update({"length_mm": {"size": "length_mm"}, "along": "y"})
    frame = _Frame(x=x, y=y, z=z, origin=np.asarray([float(low[0]), y0]), depth=float(low[1]))

    # the holes of each wall, in its own axes as the description places them (amendment 16): along the part from where it starts,
    # and across the wall from its end where its segment runs toward +z, else +x; a family of holes one shape on whichever walls
    walled, centred = [], []
    for ident in (ident for n in order for ident in chains[n]):
        a, b = (np.asarray([float(p[0]), 0.0, float(p[1])]) for p in ends[ident])
        v = _side_a(_way(b - a))
        start, end = (a, b) if float(v @ (b - a)) > 0 else (b, a)
        read = frame.way(_vector(by_id[ident].get("normal"), f"The facing of {ident}"))
        u = np.asarray([0.0, 1.0, 0.0])
        plane = _Plane(frame, start, u, v, 1.0 if float(np.cross(u, v) @ read) > 0 else -1.0)
        walled.append([_hole(lp, plane) for lp in by_id[ident]["loops"] if isinstance(lp, dict) and lp.get("is") == "hole"])
        width = None
        for k, place in ((0, 0), (2, 1)):  # a wall along x or up z: as wide as the places its ends share sizes with are apart
            if abs(float(end[2 - k] - start[2 - k])) <= SAME_MM:
                apart = _Lin.of(at(place, float(end[k]))) + _Lin.of(at(place, float(start[k]))).times(-1)
                width = {"ref": apart.ref(), "value": float(end[k] - start[k])}
        centred.append({"along": {"size": "length_mm", "value": length}, "across": width})
    moves = [move]
    families = _families(walled)
    for k in range(len(walled)):
        moves += _cutouts(families, k, f"{SECTION}.{k + 1}", sizes, centred[k], ("along", "across"))
    from .part_recipe import MOST_SIZES

    if len(sizes.values) > MOST_SIZES:
        raise _NotRead(f"The part would need {len(sizes.values)} named sizes, and a part is drawn from at most {MOST_SIZES}")
    description = {"schema": SCHEMA, "sizes": {name: (int(v) if name.endswith("_count") else v) for name, v in sizes.values.items()},
                   "moves": moves}
    return description, frame


def rebuild(part_map: Any, tabs_set_in: bool = True) -> Rebuilt:
    """The part as building moves whose numbers are named sizes (see the module), or why it cannot be rebuilt yet. Nothing is drawn: a
    description is offered only once it is drawn again and found to be the same part (`prove`, `rebuild_part`). Where tabs read as
    set in from their sheet's edge or relieved (`_set_in`) leave the part unread, it is read again with the sheet's outline as its
    own corners (`tabs_set_in` False), as it was read before amendment 12."""
    from .part_recipe import MOST_SIZES, NACA_SHARES, RecipeRefused, naca_digits, read_recipe

    set_in: dict[str, _Set] = {}
    given = part_map
    try:
        part_map = _carried(part_map)
        if _stands_in(part_map):
            description, frame = _section(part_map)
            try:
                read_recipe(description)
            except RecipeRefused as refused:
                raise _NotRead(f"Its description cannot be drawn: {refused}") from refused
            return Rebuilt(description, tuple({"name": name, "value": value, "unit": size_unit(name)}
                                              for name, value in description["sizes"].items()), frame.motion(), _thick(given))
        wall, standing, bends = _walls(part_map)
        set_in = _set_in(wall, standing) if tabs_set_in else {}
        frame = _frame(wall)
        loops = wall["loops"]
        outer = [loop for loop in loops if isinstance(loop, dict) and loop.get("is") == "outline"]
        if len(outer) != 1:
            raise _NotRead("Its outline is not traced as one closed loop")
        sizes = _Sizes()
        notches: list[_Hole] = []
        outline, centred = _outline(outer[0], frame, sizes, notches)
        holes = [_hole(loop, frame) for loop in loops if isinstance(loop, dict) and loop.get("is") == "hole"]
        off = [hole for hole in holes if float(np.linalg.norm(hole.centre)) > SAME_MM]
        if outline["is"] == "circle" and off:
            # a round part has no way it runs: x points at the hole farthest from its centre (the first of those as far), so a row
            # through the centre runs along x and the description does not depend on how the file was turned
            frame.turn(max(off, key=lambda hole: round(float(np.linalg.norm(hole.centre)) / SAME_MM)).centre)
            holes = [_hole(loop, frame) for loop in loops if isinstance(loop, dict) and loop.get("is") == "hole"]
        if outline["is"] == "airfoil":
            holes = _on_camber(holes, sizes) + notches
        found = _standing(standing, wall, outline, frame, sizes, set_in) if standing else []
        families = _families([holes] + [f.holes for f in found])
        moves = [{"id": PLATE, "move": "sheet", "outline": outline}, *_cutouts(families, 0, PLATE, sizes, centred)]
        if found:
            flanges, around = _flanges(found, wall, outline, sizes, bends)
            moves += flanges
            for n, (move, sized) in enumerate(zip(flanges, around, strict=True), start=1):
                moves += _cutouts(families, n, move["id"], sizes, sized, ("along", "up"))
        if len(sizes.values) > MOST_SIZES:
            raise _NotRead(f"The part would need {len(sizes.values)} named sizes, and a part is drawn from at most {MOST_SIZES}")
        description = {"schema": SCHEMA, "sizes": {name: (int(v) if name.endswith("_count") else v) for name, v in sizes.values.items()},
                       "moves": moves}
        try:
            read_recipe(description)
        except RecipeRefused as refused:
            raise _NotRead(f"Its description cannot be drawn: {refused}") from refused
    except _NotRead as stopped:
        if set_in:
            return rebuild(given, tabs_set_in=False)
        return Rebuilt(None, reasons=(str(stopped),))
    except (KeyError, TypeError, ValueError, IndexError) as exc:  # a map that is not one: said, never a traceback
        if set_in:
            return rebuild(given, tabs_set_in=False)
        return Rebuilt(None, reasons=(f"The part map could not be read as one ({type(exc).__name__})",))
    notes: tuple[str, ...] = ()
    if outline["is"] == "airfoil":
        digits = naca_digits(*(description["sizes"][key] for key in NACA_SHARES), "Its outline")
        notes += (f"Its outline is the NACA {digits} airfoil, {description['sizes']['chord_mm']:g} mm chord, as the four-digit "
                  "formula draws it.",)
        lines = {move.get("from") for move in description["moves"]}
        surfaces = [surface for surface in ("upper", "lower") if surface in lines]
        placed = ((["its holes on the airfoil's camber line"] if "camber" in lines else [])
                  + ([f"its notches in its {' and '.join(surfaces)} surface{'s' if len(surfaces) > 1 else ''}"] if surfaces else []))
        if placed:
            one = len(placed) == 1 and len(surfaces) < 2
            said = " and ".join(placed)
            notes += (f"{said[0].upper()}{said[1:]} are placed from {'that line' if one else 'those lines'}, so they stay on "
                      f"{'it' if one else 'them'} when the camber, thickness or chord changes.",)
    read = next((w for w in given["walls"] if isinstance(w, dict) and w.get("id") == wall.get("id")), wall)
    thickness = read.get("thickness_mm") if read.get("drawn_as") == "solid" else None
    sharp = _thick(given) if given is not part_map else ()
    if sharp:
        notes += sharp
    elif isinstance(thickness, (int, float)):
        notes += (f"The file's wall is {float(thickness):g} mm thick. The sizes are its mid-surface's: the layup gives the thickness.",)
    radii = sorted({v for name, v in description["sizes"].items() if name.startswith("bend_")})
    if radii and isinstance(thickness, (int, float)):
        notes += (f"Its bends' radius is taken at the middle of the wall's thickness: {', '.join(f'{r:g}' for r in radii)} mm, "
                  f"{float(thickness) / 2:g} mm more than inside the bend and {float(thickness) / 2:g} mm less than outside it.",)
    elif radii:
        notes += ("Its bends' radius is the radius of the surface drawn, the middle of the wall's thickness.",)
    insets = sorted({v for name, v in description["sizes"].items() if name.startswith("tab_inset")})
    if insets:
        half = isinstance(thickness, (int, float)) and all(abs(i - float(thickness) / 2) <= SAME_MM for i in insets)
        notes += (f"A tab stands {', '.join(f'{i:g}' for i in insets)} mm in from the edge of the sheet beside it, where the walls meet "
                  "drawn sharp" + (": half the wall's thickness, its outside face flush with that edge." if half else "."),)
    listed = tuple({"name": name, "value": value, "unit": size_unit(name)}
                   for name, value in description["sizes"].items())
    return Rebuilt(description, listed, frame.motion(), notes)


# --- proving it ------------------------------------------------------------------------------------------------------------------

def prove(description: dict[str, Any], motion: dict[str, Any], part_map: dict[str, Any], step_path: Path | str,
          tolerance_mm: float = SAME_PART_MM) -> tuple[bool, list[str]]:
    """Whether the description, drawn as `step_path` and read back, is the part: its map compared with the file's at its mid-surface
    (`as_mid_surface`), the file laid in the description's axes by `motion`, every wall, edge, hole and join within `tolerance_mm`
    (`part_recipe.same_part`). Answers whether it is, and the differences in sentences."""
    from .part_map import PartMapRefused
    from .part_recipe import as_mid_surface, draw_recipe, read_recipe, same_part
    from .wing_shape import ShapeError

    try:
        drawn = draw_recipe(read_recipe(description), step_path)
    except (ShapeError, PartMapRefused) as refused:  # a `RecipeRefused` is a `ShapeError`
        return False, [f"The description cannot be drawn: {refused}"]
    return same_part(drawn.part_map, as_mid_surface(part_map), tolerance_mm, motion=motion)


def rebuild_part(part_map: Any, step_path: Path | str) -> dict[str, Any]:
    """`rebuild`, then `prove`: answered `rebuilt` (true only when the description drawn again is the part), `sizes`, `description`,
    `motion`, `notes`, and `why_not`, the sentences that say why the part is not rebuilt."""
    found = rebuild(part_map)
    if found.description is None:
        return {"rebuilt": False, "sizes": [], "description": None, "motion": None, "notes": [], "why_not": list(found.reasons)}
    same, differences = prove(found.description, found.motion, part_map, step_path)
    if not same:
        return {"rebuilt": False, "sizes": [], "description": None, "motion": found.motion, "notes": list(found.notes),
                "why_not": ["Its description drawn again is not the part", *differences]}
    return {"rebuilt": True, "sizes": [dict(s) for s in found.sizes], "description": found.description, "motion": found.motion,
            "notes": list(found.notes), "why_not": []}


# --- each size's unit -------------------------------------------------------------------------------------------------------------

_UNITS = {"_mm": "mm", "_degrees": "degrees", "_count": "count", "_percent": "percent"}


def size_unit(name: str) -> str:
    """A named size's unit, from its name's ending."""
    return next((unit for ending, unit in _UNITS.items() if name.endswith(ending)), "mm")
