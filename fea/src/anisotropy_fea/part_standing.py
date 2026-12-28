"""A part's answer judged by its own checks, read before anything is said of it (ADR-0186 amendment 1, slice S2 of the FEA agent: its
self-checks).

A solve answers `anisotropy.part-result.v1` with checks of its own (`part_solve`, `part_shell`, `part_job`): the reactions balance the
loads in force and in moment, the mesh is fine enough beside small features, and, where our shell answered, a second solver agrees. Those
are facts from code. An analyst reads more before trusting a number: whether its peak sits where the model makes a stress rise without
limit, whether the part was held at all, whether a linear answer still holds, whether a wall is too thick for a shell. This reads them
all into one standing, `anisotropy.part-standing.v1`, that every answer about the result opens with:

- `checks`: each check by its name, with its verdict (`pass`, `warn`, `fail` or `not run`), what it says and what it touches (the walls);
- `trusted`: false when a check fails, or warns on the wall whose strength ratio governs;
- `governing`: the wall with the lowest strength ratio, its ratio, ply and place, or null when no wall has one;
- `opening`: the answer's first sentences: the governing value, what held, and what did not.

The checks, in the order they are said:

- `balance`: the result's own `equilibrium` and `moment equilibrium` checks; a part whose reactions do not balance its loads fails.
- `held`: the supports against every rigid motion, by the reading's rigid body check (`part_reading`); a part left free to move fails,
  however the solver answered (it held the part by its numbers alone), and one that "may" be free warns. A part the solve held as a
  whole where no load pushes it (its `held as a whole` check, `part_rigid`, ADR-0169 amendments 10 and 17) passes: those holds carry
  no force and change no stress (ADR-0186 amendment 6).
- `mesh at small features`: the result's own check (`part_solve.MESH_CHECK`), warning on the walls it names.
- `stress at holes`, where the result has it (`part_solve.HOLE_CHECK`: a flat sheet's holes refined until the answer settles, ADR-0169
  amendment 6): pass when it passed, or when a ply fails however the holes are read; otherwise a warning on the walls whose ratio is
  not known from the mesh.
- `mesh study`, where the result has one (`mesh_study`, asked for with the solve: `part_mesh_study`, ADR-0189): pass when every
  number it followed settled; otherwise a warning on the governing wall, naming each number that did not settle and why.
- `mesh quality`: the result's element shapes (`mesh.quality`, `mesh_quality`, ADR-0190): pass when no element passes a limit, or
  when none that does lies beside a wall's lowest strength ratio (said all the same); otherwise a warning on the walls whose lowest
  strength ratio lies beside one. `not run` on a result that holds none.
- `second solver`: the result's twin check (`part_shell.twin_check`): pass, warn where the two differ, `not run` with why, or `not run`
  where CalculiX answered (a support on an edge along none of the part's axes, or a part solved as solid layers: no second solver
  there). A part's natural frequencies are compared mode by mode, and a buckling answer adds its factors' comparison to the line
  (`part_modes.modes_twin_check`): the line warns where the factors differ, and says so where they were not compared.
- `singular point`: a wall's lowest strength ratio lies within `NEAR_ELEMENTS` elements of a point force, an end of a held edge, or an
  edge where walls meet at an angle. A stress there rises each time the mesh is refined (a point load, the corner of a support, a sharp
  joint): the value is the mesh's, not the part's. It warns, and names the place; reading a short distance away is the agent's skill (S3).
  Along a held edge away from its ends the stress is the bending the support carries, a value a finer mesh settles on: not a warning.
- `linear`: the largest displacement against the part. Past `LARGE_TURN` of the part's longest side the part turns enough that a linear
  answer no longer follows it; past `LINEAR_SHARE` of the laminate's thickness, where the part is held at two edges or more, it stiffens
  as it stretches and a linear answer can read high. Either warns, naming the large deflection solve as the check. The second is
  judged on the largest displacement out of the walls' own surface where the result states it (`displacement.out_of_plane`,
  amendment 7): a coupon stretched in its own plane by more than half its thickness does not stiffen for it.
- `shell`: a wall less than `part_reading.THICK_SPAN` times as wide as its laminate is thick warns: a shell holds its shear through the
  thickness to one fixed share.
  A part solved as solid layers (ADR-0201) has no shell: `bricks through the plies` instead, the result's own check, a warning where
  its bricks are too long for the stresses between plies, which never counts against the answer (its displacements and its plies'
  own stresses stand).
- A part's natural frequencies (ADR-0202) have no loads and no stress: `mass` (the result's own check that the modes move the walls'
  whole mass) stands in place of `balance`, and `singular point` and `linear` are not said; the opening gives the lowest frequency.
- A part's buckling (ADR-0202 amendment 1) is its static answer with one check more, `buckling`, the result's own: it fails where the
  loads times the lowest buckling factor are at or below the loads, since the part buckles before they are reached and the static answer
  does not stand; the opening gives the lowest factor after the governing value. Beside it, `buckling factor` (amendment 4): the
  result's own check of the lowest factor as the whole mesh was refined (`part_settle`), pass where it settled, a warning on every wall
  where it did not, and `not run` where the mesh was not refined, so the factor is one mesh's.
- A static answer, or a part's plies followed to failure, on walls its loads push (`part_pressed`, ADR-0202 amendment 5): `buckling` warns,
  naming the walls, that the buckling was not checked. It counts against an answer followed to failure, whose largest load it can put far
  too high; a static answer's stresses stand, and the warning is said beside them. Where our shell found the lowest factor beside the
  answer (`part_beside`, amendment 7), `buckling` fails where the loads as stated buckle the part, warns where it buckles before its
  plies fail or that is not known from the mesh, and passes else; the opening says first that it buckles first.
- `hand value` and `solver warnings`: `not run`, with why (no hand value for a general part yet; the solvers' warnings are not read yet).

Nothing here computes a stress or a strength ratio (ADR-0001): every number is the result's, the map's or the setup's, and the distances
are geometry. A result that is not one is refused (`PartStandingRefused`).
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .part_damage import ONE_PLACE_BY
from .part_reading import SITUATIONS, THICK_SPAN, edge_points, held_line, nameless, pieces_of, read_part_model

SCHEMA = "anisotropy.part-standing.v1"
VERDICTS = ("pass", "warn", "fail", "not run")
NEAR_ELEMENTS = 1.5  # a governing place this many elements from a point force, a support's end or a joint is in an element touching it
LINEAR_SHARE = 0.5  # a largest displacement past half the laminate's thickness, held at two edges or more: membrane stiffening (rule of thumb)
LARGE_TURN = 0.1  # a largest displacement past a tenth of the part's longest side: large rotation (rule of thumb)
BALANCE = ("equilibrium", "moment equilibrium")
MESH_CHECK = "mesh at small features"
HOLE_CHECK = "stress at holes"  # `part_solve.HOLE_CHECK`
TWIN = "twin"
BUCKLING_TWIN = "buckling twin"  # a buckling answer's factors by a second solver (part_modes.BUCKLING_TWIN, ADR-0202 amendment 2)
BUCKLING_FACTOR = "buckling factor"  # its lowest factor as the mesh was refined (part_settle.BUCKLING_CHECK, ADR-0202 amendment 4)
SOLID_ELEMENT = "C3D20R"  # the element of a part solved as solid layers (part_solid.ELEMENT, ADR-0201)
BRICK_CHECK = "bricks through the plies"  # its check (part_solid.brick_check)
CORNER_JOINS = ("corner", "tee", "crossing")  # joins at an angle; `smooth` runs on
SHORT = {"balance": "the reactions balance the loads", "held": "the supports hold the part against every rigid motion",
         "mesh at small features": "the mesh is fine enough at its small features", "stress at holes": "the stress at its holes is known",
         "mesh study": "a mesh study shows its numbers settled", "mesh quality": "its elements are well shaped", "second solver": "a second solver agrees",
         "singular point": "no lowest strength ratio sits on a singular point", "linear": "the deflection is small enough for a linear answer",
         "shell": "every wall is thin enough for a shell", "mass": "the modes move the walls' whole mass",
         "buckling": "it carries its loads without buckling", BUCKLING_FACTOR: "its lowest buckling factor settled as the mesh was refined",
         "ultimate load": "it carries its loads as its plies fail one after another",
         BRICK_CHECK: "its bricks are short enough for the stresses between plies"}

WHOLE_CHECK = "held as a whole"  # `part_rigid.held_check`
WHOLE_SAYS = ("the loads balance one another where the supports leave the part free, so the solve held it only against moving as a "
              "whole, at the fewest points, where the holds carry no force and change no stress")
WHOLE_SHORT = "it is held against moving as a whole where its loads balance"
MOVED_SAYS = ("the supports' moves do not push the part where the supports leave it free, so the solve held it only against moving as "
              "a whole, at the fewest points, where the holds carry no force and change no stress")  # no load, a support that moves
MOVED_SHORT = "it is held against moving as a whole where its supports' moves do not push it"


class PartStandingRefused(ValueError):
    """A result, a map or a setup that cannot be read for a standing."""


def _check(name: str, verdict: str, says: str, walls: list[str] | None = None) -> dict[str, Any]:
    return {"name": name, "verdict": verdict, "says": says, "walls": walls or []}


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _num(value: float, figures: int = 3) -> str:
    return f"{value:.{figures}g}"


def _segments(wall: dict, edge: dict) -> tuple[np.ndarray, np.ndarray, bool] | None:
    """An edge as a straight piece (its two ends), or a point (both ends its middle); and whether it is known to be straight."""
    points, straight = edge_points(wall, edge)
    if not points:
        return None
    return (points[0], points[-1], straight)


def _distance(point: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    ab = b - a
    length2 = float(np.dot(ab, ab))
    t = 0.0 if length2 == 0 else min(1.0, max(0.0, float(np.dot(point - a, ab)) / length2))
    return float(np.linalg.norm(point - (a + t * ab)))


def _laminate_thickness(setup: dict) -> dict[str, float]:
    """Each wall's laminate thickness, mm, from its region's plies."""
    out: dict[str, float] = {}
    for region in setup.get("regions") or []:
        if not isinstance(region, dict):
            continue
        total = sum(float(p.get("thickness_mm") or 0.0) for p in region.get("plies") or [] if isinstance(p, dict))
        for wall in region.get("walls") or []:
            out[wall] = total
    return out


def _singular_places(part_map: dict, setup: dict) -> list[tuple[str, str, np.ndarray, np.ndarray, bool]]:
    """Where a stress rises without limit in the model, each as (what, words, end, end, known straight): the ends of the held edges (where
    the map gives them) and of the held pieces of straight edges, the point forces and the edges where a wall meets another at an
    angle. The ends of a held piece of a hole are not found yet."""
    walls = {w["id"]: w for w in part_map["walls"]}
    pieces = pieces_of(setup)
    places = []
    for support in setup.get("supports") or []:
        for pair in support.get("on") or []:
            if isinstance(pair, dict) and "piece" in pair:  # a piece of a straight edge ends where its box cuts it (ADR-0187)
                line = held_line(walls, pieces, pair)
                if line and line["ends"]:
                    words = f"an end of the {support.get('holds')} piece {line['name']}"
                    places.extend(("support end", words, end, end, True) for end in line["ends"])
                continue
            wall = walls.get(pair.get("wall"))
            edge = next((e for e in (wall or {}).get("edges") or [] if e.get("id") == pair.get("edge")), None)
            found = _segments(wall, edge) if edge else None
            if found and found[2]:  # a straight edge's two ends; an edge whose ends are unknown is not guessed at
                words = f"an end of the {support.get('holds')} edge {pair['wall']} {pair['edge']}"
                places.extend(("support end", words, end, end, True) for end in found[:2])
    for load in setup.get("loads") or []:
        if load.get("is") == "point force" and isinstance(load.get("at_mm"), list):
            at = np.asarray(load["at_mm"], dtype=float)
            places.append(("point force", f"the point force {load.get('id')}", at, at, True))
    angled = {frozenset((j.get("wall"), j.get("with"))) for j in part_map.get("wall_joins") or [] if j.get("is") in CORNER_JOINS}
    for wall_id, wall in walls.items():
        for edge in wall.get("edges") or []:
            meets = [m for m in edge.get("meets") or [] if frozenset((wall_id, m)) in angled]
            found = _segments(wall, edge) if meets else None
            if found:
                places.append(("corner", f"the corner where {wall_id} meets {_and(meets)}", *found))
    return places


def part_standing(result: dict, part_map: dict, setup: dict) -> dict[str, Any]:
    """The standing of a part's answer (see the module)."""
    if not isinstance(result, dict) or result.get("schema") != "anisotropy.part-result.v1" or not isinstance(result.get("walls"), list):
        raise PartStandingRefused("This is not a part's result")
    checks_by_name = {c.get("name"): c for c in result.get("checks") or [] if isinstance(c, dict)}
    size = float((result.get("mesh") or {}).get("element_size_mm") or 0.0)
    rated = [w for w in result["walls"] if w.get("lowest_strength_ratio") is not None]
    lowest = min(rated, key=lambda w: w["lowest_strength_ratio"]) if rated else None
    checks: list[dict[str, Any]] = []

    modes = result.get("analysis") == "frequencies"  # a part's natural frequencies (ADR-0202): no loads, so no balance and no stress

    # balance, or the mass a part's modes move
    balance = [checks_by_name[name] for name in BALANCE if name in checks_by_name]
    if modes:
        mass = checks_by_name.get("mass")
        if mass is None:
            checks.append(_check("mass", "not run", "the result holds no check of the mass its modes move"))
        else:
            checks.append(_check("mass", "pass" if mass.get("passed") else "fail", str(mass.get("says"))))
    elif not balance:
        checks.append(_check("balance", "not run", "the result holds no balance check"))
    elif all(c.get("passed") for c in balance):
        checks.append(_check("balance", "pass", "the supports' reactions balance the loads in force and in moment"))
    else:
        checks.append(_check("balance", "fail", "the supports' reactions do not balance the loads: a support or a load is not what was meant"))

    # held
    reading = read_part_model(nameless(part_map), setup, size or None)
    rigid = reading["supports_and_loads"]["rigid_body"]
    whole = checks_by_name.get(WHOLE_CHECK)
    if rigid["held"]:
        checks.append(_check("held", "pass", "the supports hold the part against every rigid motion"))
    elif whole is not None and whole.get("passed") and not rigid["loads_push_it"]:  # held as a whole by the solve (ADR-0169 am. 10, 17)
        moved = not setup.get("loads") and any(s.get("moves_mm") for s in setup.get("supports") or [])  # (ADR-0169 amendment 20)
        checks.append(_check("held", "pass", MOVED_SAYS if moved else WHOLE_SAYS))
    else:
        words = "; ".join(rigid["free_words"])
        if rigid["certain"]:
            checks.append(_check("held", "fail", f"the supports leave the part free to {words}: the solver held it by its numbers alone, so "
                                                 "this answer is not one to use; hold one more edge"))
        else:
            checks.append(_check("held", "warn", f"the supports may leave the part free to {words} (an edge's ends are not known from the "
                                                 "map): if the reactions are tiny against the loads, it was not held"))

    # mesh at small features
    mesh = checks_by_name.get(MESH_CHECK)
    if mesh is None:
        checks.append(_check(MESH_CHECK, "not run", "the result holds no check of its mesh at small features"))
    elif mesh.get("passed"):
        checks.append(_check(MESH_CHECK, "pass", str(mesh.get("says") or "the mesh is fine enough at the part's small features")))
    else:
        checks.append(_check(MESH_CHECK, "warn", str(mesh.get("says")), list(mesh.get("walls") or [])))

    # stress at holes, where the result's study says it
    holes = checks_by_name.get(HOLE_CHECK)
    if holes is not None:
        if holes.get("passed") or holes.get("fails_all_the_same"):
            checks.append(_check(HOLE_CHECK, "pass", str(holes.get("says") or "the stress at the holes is known")))
        else:
            checks.append(_check(HOLE_CHECK, "warn", str(holes.get("says")), list(holes.get("walls") or [])))

    # mesh study, where the solve was asked for one
    study = result.get("mesh_study")
    if isinstance(study, dict):
        checks.append(study_check(study))

    # mesh quality
    checks.append(quality_check((result.get("mesh") or {}).get("quality")))

    # second solver
    twin = checks_by_name.get(TWIN)
    solver = (result.get("solver") or {}).get("name")
    solid = (result.get("mesh") or {}).get("element") == SOLID_ELEMENT
    if twin is None:
        why = ("the part is solved as solid layers, which no second solver solves here yet" if solid else
               "this answer comes from the solver that would check it" if solver == "CalculiX" else
               "no second solver was run for this answer")
        checks.append(_check("second solver", "not run", why))
    elif twin.get("run") is False:
        checks.append(_check("second solver", "not run", str(twin.get("why") or "it could not run")))
    elif modes:  # its natural frequencies, mode by mode (ADR-0202 amendment 2)
        checks.append(_check("second solver", "pass" if twin.get("passed") else "warn", str(twin.get("says")),
                             [] if twin.get("passed") else [w["id"] for w in result["walls"]]))
    elif twin.get("passed"):
        checks.append(_check("second solver", "pass", "a second solver gives the same displacements and stresses away from supports, loads, "
                                                      "joints and free edges"))
    else:
        checks.append(_check("second solver", "warn", "a second solver differs on some values: treat this answer with care",
                             [w["id"] for w in result["walls"]]))
    factors = checks_by_name.get(BUCKLING_TWIN) if result.get("analysis") == "buckling" else None
    if factors is not None:  # and a buckling answer's factors, by CalculiX's buckle step (ADR-0202 amendment 2)
        line = checks[-1]
        if factors.get("run") is False:
            line["says"] += f"; its buckling factors were not compared: {factors.get('why')}"
        else:
            found = str(factors.get("says")).replace("a second solver, on the same mesh, finds", "it also finds", 1)
            if factors.get("passed"):
                line["says"] += f"; {found}"
            else:
                line.update(verdict="warn", says=f"{line['says']}; but {found}", walls=[w["id"] for w in result["walls"]])

    # singular point
    if modes:
        pass  # a mode's shape has no size of its own, so no stress of the part's: no peak to place, and no deflection to judge
    elif size <= 0:
        checks.append(_check("singular point", "not run", "the result states no element size"))
    else:
        reach = NEAR_ELEMENTS * size
        found = []
        places = _singular_places(part_map, setup)
        for wall in rated:
            at = wall.get("at_mm")
            if not isinstance(at, list):
                continue
            point = np.asarray(at, dtype=float)
            for what, words, a, b, _ in places:
                if _distance(point, a, b) <= reach:
                    found.append((wall["id"], what, words))
                    break
        if found:
            said = "; ".join(f"{wall}'s lowest strength ratio lies at {words}" for wall, _, words in found)
            checks.append(_check("singular point", "warn", f"{said}: a stress there can rise each time the mesh is refined, so the value may be "
                                                           "the mesh's, not the part's; read it a short distance away, refine the mesh there, "
                                                           "or give the real radius or bearing area", [wall for wall, _, _ in found]))
        else:
            checks.append(_check("singular point", "pass", "no wall's lowest strength ratio lies at a point force, the end of a held edge "
                                                           "or a joint at an angle"))

    # linear
    thickness = _laminate_thickness(setup) if not modes else {}
    d = result.get("displacement") or {}
    largest, on = d.get("largest_mm"), d.get("wall")
    t = thickness.get(on)
    # what stiffens a part as it stretches is its displacement out of its walls' own surface: one stretched in its own plane moves
    # far and stiffens not at all (amendment 7). A result that does not state it is judged by its largest displacement, as before
    out = d.get("out_of_plane") if isinstance(d.get("out_of_plane"), dict) else {}
    across, on_across = out.get("largest_mm"), out.get("wall")
    t_across = thickness.get(on_across)
    if not t_across:
        across = None
    longest = max((float(v) for v in ((reading["shape"].get("box") or {}).get("size_mm") or [])), default=0.0)
    edges_held = len({p.get("piece") or (p.get("wall"), p.get("edge")) for s in setup.get("supports") or [] for p in s.get("on") or []
                      if isinstance(p, dict)})
    if modes:
        pass
    elif largest is None or not t or longest <= 0:
        checks.append(_check("linear", "not run", "the result or the setup states no largest displacement or no laminate thickness"))
    elif float(largest) > LARGE_TURN * longest:
        checks.append(_check("linear", "warn", f"the largest displacement, {_num(float(largest))} mm on {on}, is {_num(100 * float(largest) / longest, 2)} % "
                                               f"of the part's longest side, {_num(longest)} mm: past about a tenth the part turns too far "
                                               "for a linear answer to follow it; a large deflection solve checks it", [on]))
    elif across is not None and float(across) > LINEAR_SHARE * t_across and edges_held >= 2:
        checks.append(_check("linear", "warn", f"the largest displacement out of a wall's own surface, {_num(float(across))} mm on {on_across}, is "
                                               f"{_num(float(across) / t_across, 2)} times its laminate's {_num(t_across)} mm thickness: past about half, a part "
                                               "held at two edges or more stiffens as it stretches and a linear answer can read high; a "
                                               "large deflection solve checks it", [on_across]))
    elif across is None and float(largest) > LINEAR_SHARE * t and edges_held >= 2:
        checks.append(_check("linear", "warn", f"the largest displacement, {_num(float(largest))} mm on {on}, is {_num(float(largest) / t, 2)} "
                                               f"times its laminate's {_num(t)} mm thickness: past about half, a part held at two edges or "
                                               "more stiffens as it stretches and a linear answer can read high; a large deflection solve "
                                               "checks it", [on]))
    else:
        checks.append(_check("linear", "pass", f"the largest displacement, {_num(float(largest))} mm on {on}, is small enough for a linear "
                                               "answer"))

    # shell, or the solid's bricks through its plies (ADR-0201)
    thick = [w["id"] for w in reading["shape"]["walls"] if w["thick_for_a_shell"]]
    bricks = checks_by_name.get(BRICK_CHECK)
    if solid:
        if bricks is None:
            checks.append(_check(BRICK_CHECK, "not run", "the result holds no check of its bricks through the plies"))
        else:
            checks.append(_check(BRICK_CHECK, "pass" if bricks.get("passed") else "warn", str(bricks.get("says")),
                                 [] if bricks.get("passed") else [w["id"] for w in result["walls"]]))  # never against the answer
    elif thick:
        checks.append(_check("shell", "warn", f"{_and(thick)} {'is' if len(thick) == 1 else 'are'} less than {THICK_SPAN:g} times as wide as "
                                              "thick: a shell holds the shear through the thickness to one fixed share, so the stresses there "
                                              "can be off", thick))
    else:
        checks.append(_check("shell", "pass", f"every wall is at least {THICK_SPAN:g} times as wide as its laminate is thick"))

    # buckling, where the solve found it (ADR-0202 amendment 1)
    if result.get("analysis") == "buckling":
        buckles = checks_by_name.get("buckling")
        if buckles is None:
            checks.append(_check("buckling", "not run", "the result holds no check of its buckling"))
        else:
            # none found on a mesh too coarse to show one is not known, no failure (amendment 7)
            verdict = "pass" if buckles.get("passed") else "warn" if buckles.get("factor") is None else "fail"
            checks.append(_check("buckling", verdict, str(buckles.get("says")),
                                 [] if buckles.get("passed") else [w["id"] for w in result["walls"]]))
        factor = checks_by_name.get(BUCKLING_FACTOR)  # its lowest factor as the mesh was refined (amendment 4), where it has one
        if (result.get("buckling") or {}).get("lowest_factor") is None:
            pass
        elif factor is None:
            checks.append(_check(BUCKLING_FACTOR, "not run", "the lowest buckling factor is one mesh's: the mesh was not refined to show "
                                                             "that it settled"))
        else:
            checks.append(_check(BUCKLING_FACTOR, "pass" if factor.get("passed") else "warn", str(factor.get("says")),
                                 [] if factor.get("passed") else [w["id"] for w in result["walls"]]))

    pushed = checks_by_name.get("buckling") if result.get("analysis", "static") in ("static", "progressive") else None
    if pushed is not None and pushed.get("run") is False:  # pushed walls whose buckling was not checked (ADR-0202 amendment 5)
        checks.append(_check("buckling", "warn", str(pushed.get("says")), list(pushed.get("walls") or [])))
    elif pushed is not None:  # its lowest factor found beside the answer (amendment 7): at or below its loads the answer does not stand
        verdict = "pass" if pushed.get("passed") else "warn" if pushed.get("factor") is None or float(pushed["factor"]) > 1 else "fail"
        checks.append(_check("buckling", verdict, str(pushed.get("says")), [] if verdict == "pass" else list(pushed.get("walls") or [])))

    # the ultimate load, where the solve followed the plies to failure (ADR-0205)
    if result.get("analysis") == "progressive":
        ultimate = checks_by_name.get("ultimate load")
        if ultimate is None:
            checks.append(_check("ultimate load", "not run", "the result holds no check of its ultimate load"))
        else:
            verdict = ("pass" if ultimate.get("settled") else "warn") if ultimate.get("passed") else "fail"
            checks.append(_check("ultimate load", verdict, str(ultimate.get("says")),
                                 [] if verdict == "pass" else [w["id"] for w in result["walls"]]))

    checks.append(_check("hand value", "not run", "no hand value is worked for a part of any shape yet"))
    checks.append(_check("solver warnings", "not run", "the solvers' own warnings are not read yet"))

    governing = None if lowest is None else {"wall": lowest["id"], "ratio": lowest["lowest_strength_ratio"], "ply": lowest.get("ply"),
                                             "at_mm": lowest.get("at_mm"), "criterion": lowest.get("criterion"), "mode": lowest.get("mode")}
    gov_wall = lowest["id"] if lowest else None
    beside = {BRICK_CHECK} | ({"buckling"} if result.get("analysis", "static") == "static" else set())  # warnings said, not held against it
    against = [c for c in checks if c["verdict"] == "fail"
               or (c["verdict"] == "warn" and c["name"] not in beside  # long bricks blur the stresses between plies alone
                   and (not c["walls"] or gov_wall in c["walls"] or c["name"] in ("held", "linear", "buckling")))]
    trusted = not against
    verdict = {c["name"]: c["verdict"] for c in checks}
    found = {"thick-wall": verdict.get("shell") == "warn", "coarse-at-feature": verdict[MESH_CHECK] == "warn",
             "free-to-move": verdict["held"] in ("fail", "warn"), "point-force": "point-force" in reading["situations"],
             "peak-at-singular-point": verdict.get("singular point") == "warn",
             "unsettled": "warn" in (verdict[MESH_CHECK], verdict.get(HOLE_CHECK), verdict.get("mesh study"), verdict.get("singular point"),
                                     verdict["second solver"], verdict.get(BUCKLING_FACTOR))}
    return {"schema": SCHEMA, "trusted": trusted, "governing": governing, "checks": checks,
            "opening": opening(result, checks, governing, trusted), "situations": [name for name in SITUATIONS if found[name]]}


def study_check(study: dict) -> dict[str, Any]:
    """The standing's line for a mesh study (`part_mesh_study`, ADR-0189): each number it followed, settled, not settling (a singular
    point's) or not known, on how many meshes."""
    meshes = study.get("meshes") or []
    numbers = study.get("numbers") or []
    said = [f"the {n['name']} {'settled' if n.get('settled') else 'is not settling, as at a singular point' if n.get('singular') else 'has not settled'}"
            for n in numbers]
    on = f"a mesh study on {len(meshes)} mesh{'es' if len(meshes) != 1 else ''}"
    if study.get("settled"):
        return _check("mesh study", "pass", f"{on}: {'; '.join(said)}")
    if len(meshes) < 3:
        why = "a finer mesh would pass the elements a solve here may hold" if study.get("at_the_limit") else "a finer mesh could not be made"
        return _check("mesh study", "warn", f"{on} only: {why}, so nothing is estimated")
    walls = [str(meshes[-1]["wall"])] if meshes[-1].get("wall") and not next((n for n in numbers if n["name"] == "lowest strength ratio"), {}).get("settled") else []
    return _check("mesh study", "warn", f"{on}: {'; '.join(said)}", walls)


def quality_check(quality: Any) -> dict[str, Any]:
    """The standing's line for the elements' shapes (`mesh_quality`, ADR-0190)."""
    if not isinstance(quality, dict) or "poor" not in quality:
        return _check("mesh quality", "not run", "the result holds no measure of its elements' shapes")
    says = str(quality.get("says") or "")
    says = says[0].lower() + says[1:] if says else "the elements' shapes are measured"
    beside = [str(w) for w in quality.get("beside_lowest") or []]
    if beside:
        return _check("mesh quality", "warn", f"{says}: a stress read in a badly shaped element can be off; mesh it again there, finer "
                                              "or with another element size", beside)
    return _check("mesh quality", "pass", says)


def opening(result: dict, checks: list[dict], governing: dict | None, trusted: bool) -> str:
    """The answer's first sentences: the governing value, what held, what did not."""
    if result.get("analysis") == "frequencies" and result.get("modes"):  # ADR-0202
        mode = result["modes"][0]
        moves = mode.get("moves_most") or {}
        first = f"Lowest natural frequency {_num(float(mode['hz']), 4)} Hz (mode 1; it moves most on {moves.get('wall')}, {moves.get('how')})."
    elif governing:
        first = f"Lowest strength ratio {_num(float(governing['ratio']), 3)} on {governing['wall']}, ply {governing['ply']}."
    else:
        d = result.get("displacement") or {}
        first = f"Largest displacement {_num(float(d.get('largest_mm') or 0.0))} mm on {d.get('wall')}; no wall has a strength ratio."
    buckling = result.get("buckling") if result.get("analysis") == "buckling" else None
    if isinstance(buckling, dict):  # ADR-0202 amendment 1
        lowest, modes = buckling.get("lowest_factor"), buckling.get("modes") or []
        if lowest is None:
            first += " The loads as stated do not buckle it: they pull more than they press."
        else:
            moves = modes[0].get("moves_most") or {} if modes else {}
            first += (f" Lowest buckling factor {_num(float(lowest), 4)} (mode 1; it moves most on {moves.get('wall')}, "
                      f"{moves.get('how')}).")
    beside = next((c for c in result.get("checks") or [] if c.get("name") == "buckling" and c.get("first")), None)
    if beside is not None:  # it buckles before its plies fail (ADR-0202 amendment 7): said before the load its plies carry
        first = f"It buckles first, at {_at_most(beside)}{_num(float(beside['factor']), 3)} times {_loads_of(beside)}. {first}"
    found = result.get("progressive") if result.get("analysis") == "progressive" else None
    pull = (found.get("moved") or [None])[0] if isinstance(found, dict) and found.get("raised") == "moves" else None
    if pull is not None and found.get("first_failure_factor") is not None and pull.get("largest_force_n") is not None:
        # pulled by its supports (ADR-0205 amendment 3): the move and the force, not factors on loads there are none of
        first += (f" Pulled by {pull['support']}: first ply failure by Hashin at a move of "
                  f"{_num(float(pull['first_failure']['move_mm']), 4)} mm, {_num(float(pull['first_failure']['force_n']), 5)} N; "
                  f"largest force {_num(float(pull['largest_force_n']), 5)} N at {_num(float(pull['at_move_mm']), 4)} mm"
                  + ("." if found.get("ultimate_settled") else " on this mesh, not settled."))
    elif isinstance(found, dict) and found.get("first_failure_factor") is not None:  # ADR-0205
        first += f" First ply failure by Hashin at {_num(float(found['first_failure_factor']), 4)} times the loads"
        ultimate = found.get("ultimate_factor")
        if ultimate is None:
            first += "."
        elif found.get("ultimate_settled"):
            first += f"; ultimate load at {_num(float(ultimate), 4)} times them."
        else:
            first += f"; ultimate load {_num(float(ultimate), 4)} times them on this mesh, not settled."
    if isinstance(found, dict) and found.get("break_starts_at_one_place") and found.get("ultimate_factor") is not None:  # ADR-0205 amendment 10
        first += f" That load may read high, {ONE_PLACE_BY.format(float(found['may_read_high_measured_percent']))}, since the break starts at one place."
    held = [{WHOLE_SAYS: WHOLE_SHORT, MOVED_SAYS: MOVED_SHORT}.get(c["says"], SHORT[c["name"]])
            for c in checks if c["verdict"] == "pass" and c["name"] in SHORT]
    out = [first]
    if not trusted:
        out.append("Not to be trusted yet:")
    bad = [c for c in checks if c["verdict"] in ("fail", "warn")]
    out.extend(f"{c['says'][0].upper()}{c['says'][1:]}." for c in bad)
    if held:
        out.append(f"{held[0][0].upper()}{held[0][1:]}" + (f"; {'; '.join(held[1:])}." if len(held) > 1 else "."))
    not_run = [c["name"] for c in checks if c["verdict"] == "not run"]
    if not_run:
        out.append(f"Not checked: {_and(not_run)}.")
    return " ".join(out)


def _at_most(check: dict) -> str:
    """Said before a factor its meshes do not show to be settled: a finer mesh can only bring it lower."""
    return "no more than " if check.get("settled") is False else ""


def _loads_of(check: dict) -> str:
    return "the loads" if check.get("case") is None else f"load case {check['case']}"


def standing_of(answer: dict, part_map: dict, setup: dict) -> dict[str, Any] | None:
    """The standing to add to a job's answer, or None when it cannot be read (the answer stands without one)."""
    try:
        return part_standing(answer, part_map, setup)
    except Exception:  # noqa: BLE001  a standing that cannot be read never stops an answer
        return None


__all__ = ["SCHEMA", "VERDICTS", "PartStandingRefused", "part_standing", "standing_of", "opening"]
