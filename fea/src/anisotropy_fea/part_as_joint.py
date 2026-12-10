"""A part on the one model that is two flat walls bonded along a lap and pulled along it, stated as the joint the joint's page
holds (ADR-0206 amendment 17).

The joint's hand calculation (`anisotropy_engine.joint`, ADR-0184) works a bonded lap per unit width: two adherends, each a modulus
along the load and a thickness in every step, an adhesive with its shear modulus and thickness, and the load per unit width. The one
model (`part_map`, `part_setup`) states any part: walls, the layup of each, walls bonded face to face through an adhesive
(`connections`, ADR-0204 amendment 1), supports and loads in the part's own axes.

`joint_of` reads a part map and its setup and answers the joint's table for the same problem, or the reasons this model is no joint
worked by hand. It changes nothing and solves nothing. The setup's check answers a ready setup that bonds walls with it
(`studio_tool.py part-setup`) and `POST /v1/part-joints` answers it (amendment 18); nothing the product's AI is shown reads it.

What is carried, and how:

- the axis: the edge force is on one edge of the wall bonded on, and the joint runs along that edge's normal in the wall's plane,
  out of the wall; the walls are rectangles with sides along and across it, of one width across it;
- the lap: where the two walls lie one over the other along that axis is the joint's one step, its length; what either wall has past
  the lap carries all the load or none of it and is no part of the joint;
- the adherends: the wall the force is on is the one the load comes in through, the wall held the one it leaves through; each one's
  thickness is its layup's, and its modulus the laminate's along the load as a whole, free to bend as it stretches
  (`engineering.engineering_constants`), found by the setup's own check on the layup turned to the load;
- the adhesive: its shear modulus, thickness, name and shear strength as the connection states them;
- the load: the force's component along the axis over the walls' width, tension positive, in N/mm; the table is in millimetres and
  megapascals.

What makes a model no joint worked by hand is said in a sentence each (`reasons`): walls other than two bonded through an adhesive,
walls that are no rectangles along the load or of two widths, a hole, a load other than one force on a whole edge of the wall bonded
on, a force with a part across the joint or out of its plane, a support that carries load along the joint anywhere but on the held
wall's edge at its far end, a support that is moved, an analysis other than the static one. What the table cannot carry and the hand
calculation does not read (`left_out`) is named too: the adhesive's Poisson's ratio and peel strength, the bending the two
mid-surfaces' offset brings, which the hand calculation leaves out and the part's own solve follows, and supports that carry
nothing along the joint.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field
from typing import Any

from .part_setup import check_part_setup, held_freedoms

UNITS = "mm-MPa"  # the joint page's own units: millimetres, megapascals and N/mm
SIZE_TOLERANCE_MM = 1e-3  # sizes and places in the map are rounded to a micrometre and beyond
AREA_SHARE = 1e-6  # a wall's area agrees with its rectangle's within this share
ACROSS_SHARE = 1e-9  # a force lies along the joint when what it has across it is below this share of it


@dataclass(frozen=True)
class AsJoint:
    """`values`: the joint's table, None when the model is no joint worked by hand; `reasons`: why it is none, one sentence each;
    `left_out`: what the setup holds that the table does not."""

    values: dict[str, Any] | None
    reasons: tuple[str, ...] = ()
    left_out: tuple[str, ...] = field(default=())


def _plain(value: float) -> float:
    """A number without the last-digit noise a sum or a conversion leaves (25.000000000000004 is 25)."""
    return float(f"{value:.12g}") + 0.0


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _less(a, b) -> list[float]:
    return [x - y for x, y in zip(a, b, strict=True)]


def _unit(vector) -> list[float]:
    length = math.sqrt(_dot(vector, vector))
    return [v / length for v in vector]


def _cross(a, b) -> list[float]:
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _extent(wall: dict, origin, along, across) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """A wall's reach along and across the joint, each (least, greatest) from `origin`, or None when it is no rectangle whose sides
    run along and across it: four straight sides, each with its middle on the rectangle's box and of the box's length, and the
    wall's area the rectangle's."""
    edges = wall["edges"]
    if len(edges) != 4 or wall.get("holes"):
        return None
    s = [_dot(_less(edge["centre_mm"], origin), along) for edge in edges]
    t = [_dot(_less(edge["centre_mm"], origin), across) for edge in edges]
    (s0, s1), (t0, t1) = (min(s), max(s)), (min(t), max(t))
    length, width = s1 - s0, t1 - t0
    seen = set()
    for edge, at_s, at_t in zip(edges, s, t, strict=True):
        ends = abs(at_t - (t0 + t1) / 2) < SIZE_TOLERANCE_MM and abs(edge["length_mm"] - width) < SIZE_TOLERANCE_MM
        sides = abs(at_s - (s0 + s1) / 2) < SIZE_TOLERANCE_MM and abs(edge["length_mm"] - length) < SIZE_TOLERANCE_MM
        if ends and abs(at_s - s0) < SIZE_TOLERANCE_MM:
            seen.add("start")
        elif ends and abs(at_s - s1) < SIZE_TOLERANCE_MM:
            seen.add("end")
        elif sides and abs(at_t - t0) < SIZE_TOLERANCE_MM:
            seen.add("right")
        elif sides and abs(at_t - t1) < SIZE_TOLERANCE_MM:
            seen.add("left")
        else:
            return None
    if len(seen) != 4 or abs(wall["area_mm2"] - length * width) > AREA_SHARE * length * width:
        return None
    return (s0, s1), (t0, t1)


def _edge(setup: dict, entry: dict) -> tuple[str, str] | None:
    """The whole edge an entry of a support's or a force's `on` names, (wall, edge), or None for a hole or a piece of an edge."""
    if "piece" in entry:
        piece = next(p for p in setup.get("pieces") or [] if p["id"] == entry["piece"])
        if piece.get("within_mm") is not None:
            return None
        entry = piece
    return None if entry.get("edge") is None else (entry["wall"], entry["edge"])


def _modulus_along(part_map: dict, setup: dict, region: dict, normal, along) -> float:
    """A region's laminate modulus along the joint, MPa: the setup's own check of the layup with its 0 degree direction turned to
    the load and every ply's angle counted from there, which is the same laminate."""
    zero = region["zero_degrees"]
    flat = _unit(_less(zero, [_dot(zero, normal) * n for n in normal]))
    turn = math.degrees(math.atan2(_dot(_cross(flat, along), normal), _dot(flat, along)))  # from 0 degrees to the load, about side A's normal
    turned = copy.deepcopy(region)
    turned["zero_degrees"] = [_plain(v) for v in along]
    for ply in turned["plies"]:
        angle = (ply["angle_degrees"] - turn + 90.0) % 180.0 - 90.0
        ply["angle_degrees"] = 90.0 if abs(angle + 90.0) < 1e-9 else angle
    others = [r for r in setup["regions"] if r["id"] != region["id"]]
    checked = check_part_setup(part_map, {**setup, "regions": [*others, turned]})
    return next(r for r in checked["regions"] if r["id"] == region["id"])["Ex_MPa"]


def joint_of(part_map: dict, setup: dict) -> AsJoint:
    """The joint's table of a part map and its setup (see the module), or why the model is no joint worked by hand. Raises
    `PartSetupRefused` for a map or a setup that is not one, as the setup's check does; a setup that is one but not ready is
    answered with its problems."""
    check = check_part_setup(part_map, setup)
    if check["state"] != "ready":
        return AsJoint(None, tuple(f"The setup is not ready: {problem['says']}" for problem in check["problems"]))
    connections = setup.get("connections") or []
    walls = {wall["id"]: wall for wall in part_map["walls"]}
    if len(connections) != 1 or len(walls) != 2:
        return AsJoint(None, (f"The part has {len(walls)} walls and {len(connections)} bonds, and a joint worked by hand is two walls "
                              "bonded to each other once",))
    connection = connections[0]
    adhesive = connection.get("adhesive")
    if adhesive is None:
        return AsJoint(None, (f"{connection['id']} bonds its walls with no adhesive between them, and a joint worked by hand is passed "
                              "its load by an adhesive's shear: state the adhesive's thickness and shear modulus",))
    held_id, loaded_id = connection["walls"]  # the wall bonded on holds no support, so the load comes in through it
    held, loaded = walls[held_id], walls[loaded_id]
    reasons: list[str] = []
    left_out: list[str] = []
    if setup.get("analysis", "static") != "static":
        reasons.append("Its analysis is not the static one, and a joint is worked by hand under its load alone")

    loads = setup["loads"]
    on = [_edge(setup, entry) for entry in loads[0]["on"]] if len(loads) == 1 and loads[0]["is"] == "edge force" else []
    if len(on) != 1 or on[0] is None or on[0][0] != loaded_id:
        return AsJoint(None, (f"Its loads are not one force on a whole edge of {loaded_id}, the wall bonded on, which is how a joint "
                              "worked by hand is pulled",))
    load = loads[0]
    pulled = next(edge for edge in loaded["edges"] if edge["id"] == on[0][1])
    normal = held["normal"]
    out = _less(pulled["centre_mm"], loaded["centre_mm"])
    along = _unit(_less(out, [_dot(out, normal) * n for n in normal]))  # out of the loaded wall through the pulled edge
    across = _cross(normal, along)
    origin = held["centre_mm"]
    reach = {wall["id"]: _extent(wall, origin, along, across) for wall in (held, loaded)}
    for ident, found in reach.items():
        if found is None:
            reasons.append(f"{ident} is not a rectangle with no hole whose sides run along and across the load, and a joint worked by hand "
                           "is the same at every place across it")
    if reasons:
        return AsJoint(None, tuple(reasons))
    (h0, h1), held_across = reach[held_id]
    (l0, l1), loaded_across = reach[loaded_id]
    if abs(_dot(_less(pulled["centre_mm"], origin), along) - l1) > SIZE_TOLERANCE_MM:
        reasons.append(f"{load['id']} is on a side of {loaded_id} that runs along the lap, not on its end")
    if any(abs(a - b) > SIZE_TOLERANCE_MM for a, b in zip(held_across, loaded_across, strict=True)):
        reasons.append(f"{held_id} and {loaded_id} are not of one width across the load, and a joint worked by hand is per unit width")
    width = held_across[1] - held_across[0]
    start, end = max(h0, l0), min(h1, l1)
    if end - start <= SIZE_TOLERANCE_MM:
        reasons.append(f"{loaded_id} does not lie over {held_id} anywhere along the load")
    if h1 > l1 + SIZE_TOLERANCE_MM:
        left_out.append(f"what {held_id} has past the pulled edge, which carries no load")
    if l0 < h0 - SIZE_TOLERANCE_MM:
        left_out.append(f"what {loaded_id} has past {held_id}'s held end, which carries no load")

    force = load["force_N"]
    pull = _dot(force, along)
    rest = _less(force, [pull * a for a in along])
    if math.sqrt(_dot(rest, rest)) > ACROSS_SHARE * math.sqrt(_dot(force, force)):
        reasons.append(f"{load['id']} has a part across the joint or out of its plane, and a joint worked by hand carries a load along it")

    holds_along = False
    for support in setup["supports"]:
        moved = any(v != 0.0 for v in support.get("moves_mm") or [])
        carries = []
        for entry in support["on"]:
            edge = _edge(setup, entry)
            if edge is None:
                reasons.append(f"{support['id']} is on a piece of an edge, and a joint worked by hand is held across its whole width")
                continue
            line = next(e for e in walls[edge[0]]["edges"] if e["id"] == edge[1])
            at = _dot(_less(line["centre_mm"], origin), along)
            far_end = abs(at - h0) < SIZE_TOLERANCE_MM and abs(line["length_mm"] - width) < SIZE_TOLERANCE_MM
            if support["holds"] == "simply supported":
                takes = not far_end and abs(at - h1) > SIZE_TOLERANCE_MM  # it holds along the edge's own line: a side's runs along the joint
            else:
                takes = any(abs(along[freedom]) > ACROSS_SHARE for freedom in held_freedoms(support) if freedom < 3)
            if takes and not far_end:
                reasons.append(f"{support['id']} holds {held_id} along the load away from its far end, so the load does not all pass "
                               "through the lap")
            carries.append(takes and far_end)
        if any(carries):
            holds_along = True
            if moved:
                reasons.append(f"{support['id']} is moved by a stated amount, and a joint worked by hand is under a load")
        elif carries:
            left_out.append(f"{support['id']}, which carries nothing along the joint")
    if not holds_along and not reasons:
        reasons.append(f"No support holds {held_id}'s far end along the load")
    if reasons:
        return AsJoint(None, tuple(reasons), tuple(left_out))

    region_of = {wall: region for region in setup["regions"] for wall in region["walls"]}
    thickness = {r["id"]: r["thickness_mm"] for r in check["regions"]}
    moduli = {ident: _modulus_along(part_map, setup, region_of[ident], walls[ident]["normal"], along) for ident in (loaded_id, held_id)}
    values: dict[str, Any] = {
        "units": UNITS,
        "adherends": {"load_in": {"modulus": _plain(moduli[loaded_id])}, "load_out": {"modulus": _plain(moduli[held_id])}},
        "steps": [{"length": _plain(end - start), "load_in_thickness": _plain(thickness[region_of[loaded_id]["id"]]),
                   "load_out_thickness": _plain(thickness[region_of[held_id]["id"]])}],
        "adhesives": [{**({"name": adhesive["name"]} if adhesive.get("name") else {}), "shear_modulus": adhesive["shear_modulus_mpa"],
                       "thickness": adhesive["thickness_mm"],
                       **({"shear_strength": adhesive["shear_strength_mpa"]} if adhesive.get("shear_strength_mpa") is not None else {})}],
        "applied": {"load": _plain(pull / width)},
    }
    for key, wall in (("load_in", loaded), ("load_out", held)):
        if wall.get("name"):
            values["adherends"][key] = {"name": str(wall["name"])[:80], **values["adherends"][key]}
    left_out.append("the adhesive's Poisson's ratio" + (" and peel strength" if adhesive.get("peel_strength_mpa") is not None else "") +
                    ": the hand calculation works the adhesive in shear alone")
    left_out.append("the bending that the offset between the two walls' mid-surfaces brings, which the part's own solve follows")
    for key, words in (("probes", "its probes"), ("paths", "its paths"), ("refine", "where its mesh is made finer"),
                       ("criterion", "the plies' failure criterion")):
        if setup.get(key):
            left_out.append(words)
    return AsJoint(values, (), tuple(left_out))
