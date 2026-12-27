"""A part's plies followed to failure as its loads rise (F7a, ADR-0205): the setup's `"analysis": "progressive"`.

The part is solved on our shell as a static setup is (`part_shell.solve_model_kept`), then `facet_damage.progressive_failure` raises
its loads until it carries no more, each ply failing by Hashin's modes and discounted in the elements it failed in. The answer is
the static answer with `progressive`: the factor on the loads at the first ply failure by Hashin and at the ultimate load, why it
stopped, the failures between them (the factor, the walls, the ply counted from side A as the setup lists it, its angle, the mode,
how many elements and where the first lies, and whether the failure spread at a constant load), and the largest displacement at
each factor. Its check "ultimate load" passes where the ultimate factor is more than one.

With no load and a support that moves its edges (amendment 3) the moves are raised instead, by the crack band alone: the part is
pulled or pushed by its supports until it has broken. The factors are then on the stated moves, and `progressive` holds `raised`
"moves" and `moved`: for each moved support the direction it moves along, the force it puts on the part along it against its move
(from nothing, through the largest force, down to where the part has broken), the stiffness it starts at, the first ply failure
and the largest force with the move it is at; `stages`, each mode of each ply angle where it first begins, in the order they
begin, with the largest force among them; and `first_fibre_failure`.

The ultimate load of a ply discount depends on the mesh where the failure starts at a peak of stress (a hole's edge, a point
force, a held edge's end): the answer says so, and a mesh study settles it.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Sequence
from dataclasses import replace

import numpy as np

from .facet_damage import COLLAPSE, DISCOUNT, MODES, progressive_failure
from .facet_joined import WHOLE, Cut, NotHalf, cut_of, held_whole, join, merged, runs_on
from .facet_softening import FELL, Energies, Softening, soften_to_failure
from .mesh import KernelError
from .part_rigid import LATER_SAYS, turned_by_forces
from .part_shell import OurShell, our_holds, our_loads, our_shell, solve_model_kept, solve_refusal
from .part_setup import PUBLISHED_ENERGIES, cut_axis
from .part_solve import MM, PartModel, PartSolveRefused, Setup, Solved, _mm_point, _round

MOST_EVENTS = 60  # failures the answer lists, the first ones; the rest are counted
# The matrix modes soften in coarse teeth (TOOTH, TOGETHER in facet_softening); on a notched panel (ADR-0205 amendment 1) finer
# matrix teeth moved its ultimate load -3 % to +1.2 % (not one way), the finest measured read 3 % lowest, so the answer says the
# ultimate load may read high by a few per cent, this much on the one case measured, wherever a matrix crack gathers into part of a
# wall section: a measurement, never a bound or a margin
MATRIX_TEETH_HIGH = 0.03
STOPPED_WORDS = {
    "collapse": f"the work of the loads grew {COLLAPSE:g} times: a load path is broken and the part carries no more",
    "free to move": "the part came free to move: its failed plies left nothing holding it",
    "every ply failed": "every ply had failed",
    "solves": "it stopped after its most solves before the part gave way, so the ultimate load is at least the last factor",
    "gave way": "the loads could rise no further: the plies softened until the part gave way",
    "no load reaches a mode": "no load brings any ply to a failure mode",
}
def solve_progressive(model: PartModel, stated: Setup, part_map: dict, stage: Callable[[str], None], began: float) -> Solved:
    """The part's answer to its loads on our shell, then its plies followed to failure as the loads rise (see the module): the stages
    `solve` and `read` of `part_solve.solve`."""
    solved, _, _, _ = solve_model_kept(model, stated, part_map, stage, began)
    solving = time.perf_counter()
    ours = our_shell(model, stated)
    loads = our_loads(model, stated, ours)
    owned, held, axes = our_holds(model, stated, ours)
    moved = [support for support in stated.supports if support.moves_m is not None]
    pulled = bool(moved) and not stated.loads  # no load: the moves of the supports are raised (amendment 3)
    if pulled and stated.law != "crack band":
        raise PartSolveRefused("A part pulled to failure by a moving support is followed with its plies softened by their fracture "
                               "energies: state \"law\": \"crack band\"")
    if stated.law == "crack band":  # every ply softened by its fracture energies (ADR-0205 amendment 1)
        energies, used, lacking = energies_of(stated)
        if lacking:
            raise PartSolveRefused(f"The crack band softens each ply by its fracture energies, and none are known for {', '.join(lacking)}: "
                                   "state them in the setup's fracture_energies, or ask for the ply discount")
        try:
            cuts = cuts_of(model, stated, ours)
            put = {"forces": None if pulled else loads.forces, "pressure": None if pulled else loads.pressure, "ties": model.ties,
                   "glued": model.glued}
            if cuts:  # a part cut at a symmetry plane is followed whole, joined to its mirror image (amendment 10)
                others = replace(stated, supports=tuple(s for s in stated.supports if not any(s.id in cut.names for cut in cuts)))
                bare, own = our_holds(model, others, ours, whole=False)[1:]
                as_one = {key: 0.0 for key in held.keys() - our_holds(model, stated, ours, whole=False)[1].keys()}  # what the part
                # itself was held at to stop it moving as a whole, where nothing pushes it
                found = follow_joined(ours.shell, ours.plies, energies, held, axes, cuts, bare, own, as_one, stage=stage, **put)
            else:
                found = soften_to_failure(ours.shell, ours.plies, energies, held, stage=stage, axes=axes, **put)
        except NotHalf as exc:
            raise PartSolveRefused(f"{str(exc)[0].upper()}{str(exc)[1:]}") from exc
        except KernelError as exc:
            raise solve_refusal(exc) from exc
        if pulled and model.turns_stay is not None and found.pull:  # its free turns hang on its supports' forces (ADR-0169 am. 22)
            _, free, centre = model.turns_stay
            arms = ours.shell.nodes - centre
            if any(turned_by_forces(arms, reaction[:, :3], free) for reaction in found.reactions[: int(np.argmax(found.pull)) + 1]):
                raise PartSolveRefused(LATER_SAYS)
        answer = solved.answer
        answer["analysis"] = "progressive"
        answer["progressive"] = crack_band_answer(found, model, stated, ours.shell, used,
                                                  pulls_of(found, moved, owned) if pulled else None)
        said = answer["progressive"]
        if cuts:
            said["followed_whole"] = whole_words(cuts, [s.id for s in stated.supports if s.holds != "symmetry"])
            said["says"] += f" {said['followed_whole']}"
            answer["checks"].append({"name": "followed as a whole", "passed": True, "says": said["followed_whole"]})
        if pulled:
            answer["checks"].append(pulled_check(said))
        else:
            answer["checks"].append(ultimate_check(found.ultimate_factor, found.stopped, said["ultimate_settled"], found.first_factor,
                                                   said["element_needed_mm"], law="crack band",
                                                   high_percent=said["may_read_high_measured_percent"]))
        answer["solver"]["seconds"] = round(answer["solver"]["seconds"] + time.perf_counter() - solving, 3)
        answer["seconds"] = round(time.perf_counter() - began, 3)
        return solved
    try:
        progress = progressive_failure(ours.shell, ours.plies, held, loads.forces, pressure=loads.pressure, ties=model.ties,
                                       glued=model.glued, stage=stage, axes=axes)
    except KernelError as exc:
        raise solve_refusal(exc) from exc
    shell = ours.shell
    centre = shell.nodes[shell.elements].mean(axis=1)
    events = []
    for event in progress.events[:MOST_EVENTS]:
        region = stated.regions[event.section]
        walls = sorted({str(w) for w in model.wall_of[event.elements]})
        events.append({"factor": _round(event.factor), "walls": walls, "ply": len(region.plies) - event.ply,
                       "angle_degrees": event.angle_deg, "mode": event.mode, "elements": len(event.elements),
                       "at_mm": _mm_point(centre[event.elements[0]]), "spreading": event.spreading})
    first, ultimate = progress.first_factor, progress.ultimate_factor
    sizes = np.bincount(np.asarray(shell.section_of, dtype=int), minlength=len(ours.plies))
    settled = ultimate is not None and all(len(e.elements) == sizes[e.section] for e in progress.events)
    answer = solved.answer
    answer["analysis"] = "progressive"
    answer["progressive"] = {
        "law": "ply discount",
        "first_failure_factor": None if first is None else _round(first),
        "ultimate_factor": None if ultimate is None else _round(ultimate),
        "ultimate_settled": settled,
        "stopped": progress.stopped,
        "events": events,
        "events_not_listed": max(0, len(progress.events) - MOST_EVENTS),
        "curve": [{"factor": _round(f), "largest_displacement_mm": _round(u / MM)} for f, u in progress.curve],
        "solves": progress.solves,
        "says": progressive_words(first, ultimate, progress.stopped, events, settled),
    }
    answer["checks"].append(ultimate_check(ultimate, progress.stopped, settled, first))
    answer["solver"]["seconds"] = round(answer["solver"]["seconds"] + time.perf_counter() - solving, 3)
    answer["seconds"] = round(time.perf_counter() - began, 3)
    return solved


def cuts_of(model: PartModel, stated: Setup, ours: OurShell) -> list[Cut]:
    """The planes a setup cuts its part at (`facet_joined.Cut`). A support stated as a symmetry plane that is none, its edges off one
    plane or the part on both sides of it, is refused. An edge held in the same freedoms under another name is then only held."""
    cuts = []
    for support in stated.supports:
        axis = cut_axis(support.holds, support.freedoms, support.moves_m is not None)
        if axis is None:
            continue
        on = np.unique(np.concatenate([model.edge_lines[pair].ravel() for pair in support.on]))
        cut = cut_of(ours.shell.nodes, on[on < ours.corners], axis, support.id)
        if isinstance(cut, Cut):
            cuts.append(cut)
        elif support.holds == "symmetry":
            raise NotHalf(f"{cut}, so it is not a plane the part is cut in half at, and its mirror image cannot be joined on: {WHOLE}")
    return merged(ours.shell.nodes, cuts)


def follow_joined(shell, plies, energies, held: dict, axes: dict | None, cuts: list[Cut], bare: dict, own: dict | None = None,
                  as_one: dict | None = None, *, forces=None, pressure=None, ties=(), glued=(), stage=None, across=None) -> Softening:
    """`soften_to_failure` of a part cut at `cuts`, whole: joined to its mirror images (`facet_joined`), followed, and read back as the
    modelled part's. `held` and `axes` are the part's holds, `bare` and `own` those without the cuts', and `as_one` those of the part
    itself that stop it moving as a whole."""
    joined = join(shell, cuts)
    on_all, along = joined.held(bare, own)
    whole = held_whole(joined, on_all | (as_one or {}), along, joined.ties(ties))
    runs_on(shell, held, joined, whole, forces, pressure, ties, glued, axes, along)
    found = soften_to_failure(joined.shell, plies, energies, whole, None if forces is None else joined.forces(forces),
                              pressure=None if pressure is None else joined.pressure(pressure), ties=joined.ties(ties),
                              glued=joined.glued(glued), stage=stage, axes=along, across=across, seen=joined.mean)
    return joined.fold(found)


def whole_words(cuts: list[Cut], held: Sequence[str] = ()) -> str:
    """What a part followed whole says of its cuts; `held`, the supports that hold what a symmetry plane holds under another name."""
    names = [name for cut in cuts for name in cut.names]
    said = (f"The plies were followed on the whole part, the modelled part joined to its mirror image at {_and_words(names)}: the forces, "
            "the moves and the places are the modelled part's, and the plies run on through the plane.")
    taken = [name for name in names if name in held]
    if taken:
        said += (f" {_and_words(taken)} {'holds' if len(taken) == 1 else 'hold'} what a symmetry plane holds, and "
                 f"{'is' if len(taken) == 1 else 'are'} taken as one: the part may carry more if {'it is a grip' if len(taken) == 1 else 'they are grips'}.")
    return said


def progressive_words(first: float | None, ultimate: float | None, stopped: str, events: list[dict], settled: bool = False) -> str:
    """The analysis in a few sentences: the first ply failure, the ultimate load, why it stopped and how the failure went."""
    if first is None:
        return "No ply failed: " + STOPPED_WORDS.get(stopped, stopped)
    head = events[0]
    said = (f"The first ply fails at {first:.4g} times the loads, by Hashin's {head['mode']}, in ply {head['ply']} "
            f"({head['angle_degrees']:g} degrees) of {', '.join(head['walls'])}. ")
    if ultimate is None:
        return said + STOPPED_WORDS.get(stopped, stopped) + "."
    said += f"The part carries at most {ultimate:.4g} times the loads: {STOPPED_WORDS.get(stopped, stopped)}."
    last = [e for e in events if e["factor"] == events[-1]["factor"]]
    if last and ultimate == last[0]["factor"]:
        kinds = sorted({f"{e['mode']} of the {e['angle_degrees']:g} degree plies" for e in last})
        said += f" At the last factor: {', '.join(kinds)}."
    said += f" Each failed ply keeps {DISCOUNT:g} of its stiffness in what failed (the ply discount)."
    if settled:
        return said + " Every failure took its whole wall at once, so the ultimate load does not depend on the mesh."
    return said + " " + UNSETTLED_WORDS + f" The first ply failure, {first:.4g} times the loads, is the number to use."


UNSETTLED_WORDS = ("The ultimate load is not settled: the failure began at a peak of stress and gathers into the elements there, and a "
                   "ply discount has no length of its own, so as the elements shrink the load it gives falls.")


def ultimate_check(ultimate: float | None, stopped: str, settled: bool = False, first: float | None = None,
                   needed_mm: float | None = None, law: str = "ply discount", high_percent: float | None = None) -> dict:
    """The result's own check of its ultimate load: passed where the part carries more than its loads; `settled` false where the
    failure gathered into some elements of a wall, whose ultimate load the mesh decides (for the crack band, `needed_mm` is the
    longest element its plies can soften in)."""
    if ultimate is None:
        if first is None:
            return {"name": "ultimate load", "passed": True, "factor": None, "settled": False,
                    "says": "no ply failed: " + STOPPED_WORDS.get(stopped, stopped)}
        return {"name": "ultimate load", "passed": False, "factor": None, "settled": False,
                "says": "the ultimate load was not reached: " + STOPPED_WORDS.get(stopped, stopped)}
    if ultimate > 1:
        how = ("by its plies softened by their fracture energies" if law == "crack band" else
               "by the plies' failures followed one after another")
        says = f"the part carries {ultimate:.4g} times its loads before it gives way, {how}"
    else:
        says = f"the part gives way at {ultimate:.4g} times its loads: it does not carry them"
    if not settled and law == "crack band":
        why = []
        if needed_mm:
            why.append("some elements where the failure gathers are longer than their plies can soften in, so they failed at once; "
                       f"it needs elements of at most {needed_mm:.3g} mm there")
        if high_percent:
            why.append(f"the matrix cracks soften in coarse steps, which may read it high by a few per cent whatever the mesh ({high_percent:g} % "
                       "measured on one panel, not a limit)")
        says += "; the ultimate load is not settled: " + "; and ".join(why or ["the failure gathers into some elements"])
    elif not settled:
        says += f"; {UNSETTLED_WORDS[0].lower()}{UNSETTLED_WORDS[1:-1]}"
    return {"name": "ultimate load", "passed": bool(ultimate > 1), "factor": _round(ultimate), "settled": settled, "says": says}


def energies_of(stated: Setup) -> tuple[list[list[Energies]], list[dict], list[str]]:
    """Each section's plies' fracture energies, bottom first as the engine's plies are (the setup's, else `PUBLISHED_ENERGIES`), the
    materials used with where their energies came from, and the materials that have none."""
    own = dict(stated.fracture)
    per_section, used, lacking = [], {}, set()
    for region in stated.regions:
        stack = []
        for ply in reversed(region.plies):  # the engine's plies are side B first
            material = ply.material.split("/")[0]
            if ply.material in own or material in own:
                values, source = own.get(ply.material, own.get(material)), "stated in the setup"
            elif material in PUBLISHED_ENERGIES:
                values, source = PUBLISHED_ENERGIES[material]
            else:
                lacking.add(ply.material)
                stack.append(None)
                continue
            used[material] = {"material": material, "fibre_tension_kj_m2": values[0] / 1e3, "fibre_compression_kj_m2": values[1] / 1e3,
                              "matrix_mode_one_kj_m2": values[2] / 1e3, "matrix_mode_two_kj_m2": values[3] / 1e3, "from": source}
            stack.append(Energies(*values))
        per_section.append(stack)
    return per_section, list(used.values()), sorted(lacking)


def crack_band_answer(found: Softening, model: PartModel, stated: Setup, shell, used: list[dict],
                      pulls: list[dict] | None = None, from_bottom: bool = False) -> dict:
    """The answer's `progressive` for plies softened by their fracture energies (ADR-0205 amendment 1); `pulls`, where the moves of
    the supports were raised and not the loads, each moved support's `pulls_of` (amendment 3). `from_bottom`, where each region
    lists its plies bottom first and numbers them so, as a model read from a file does (`imported_pull`), and not from side A."""
    centre = shell.nodes[shell.elements].mean(axis=1)
    base = np.asarray(shell.section_of, dtype=int)
    ultimate, first = found.ultimate_factor, found.first_factor
    onset = found.onset if found.onset is not None else np.zeros((0, 0, 4))
    reached = np.isfinite(onset) & (onset <= (ultimate if ultimate is not None else np.inf) * (1 + 1e-9))
    began = found.step if found.step is not None else np.full(onset.shape, -1)
    top = int(np.argmax(found.pull)) if pulls is not None and found.pull else None  # the curve point of the largest force
    if pulls is not None:
        # a part pulled by its supports is followed past its largest force, where its move may turn back: a mode is reached by the
        # curve point it began at, not by its factor, and what began after the largest force is listed too, marked so
        listed = began >= 0
        reached = listed & (began <= (top if top is not None else -1))
    else:
        listed = reached
    events = []
    for s, region in enumerate(stated.regions):
        members = np.flatnonzero(base == s)
        for k in range(len(region.plies)):
            for m, mode in enumerate(MODES):
                rows = members[listed[members, k, m]] if members.size else members
                if not rows.size:
                    continue
                order = rows[np.lexsort((onset[rows, k, m], began[rows, k, m]))] if pulls is not None else \
                    rows[np.argsort(onset[rows, k, m])]
                damage = found.damage[rows, k, m] if found.damage is not None else np.zeros(rows.size)
                event = {"factor": _round(float(onset[order[0], k, m])), "walls": sorted({str(w) for w in model.wall_of[rows]}),
                         "ply": k + 1 if from_bottom else len(region.plies) - k,
                         "angle_degrees": region.plies[k if from_bottom else len(region.plies) - 1 - k].angle_deg,
                         "mode": mode, "elements": int(rows.size), "softened_through": int((damage >= 0.99).sum()),
                         "at_mm": _mm_point(centre[order[0]])}
                if pulls is not None:
                    event.update(_at_point(pulls[0], int(began[order[0], k, m]), top))
                    half = (members.size + 1) // 2  # where the mode had begun in half of the ply, a crack at one place no longer
                    if rows.size >= half:
                        event["half_the_ply"] = _at_point(pulls[0], int(began[order[half - 1], k, m]), top)
                events.append(event)
    events.sort(key=(lambda e: (e["curve_point"], e["factor"])) if pulls is not None else (lambda e: e["factor"]))
    # an element longer than its ply can soften in fails at once, as a ply discount: that hangs on the mesh only where the failure
    # stops short of its whole wall section (as F7a's settled rule): one state all over a section is the same on any mesh
    too_long = found.too_long if found.too_long is not None else np.zeros_like(reached)
    short = too_long & reached
    for s in range(len(stated.regions)):
        members = np.flatnonzero(base == s)
        whole = reached[members].all(axis=0)  # (ply, mode) reached in every element of the section
        short[members] &= ~whole[None, :, :]
    needed = float(found.longest[short].min()) / MM if short.any() else None
    # a matrix crack that gathers into part of a section is followed in coarse teeth, which move the ultimate load whatever the mesh
    gathered = np.zeros(reached.shape[0], dtype=bool)
    for s in range(len(stated.regions)):
        members = np.flatnonzero(base == s)
        matrix = reached[members][:, :, 2:]
        partial = matrix.any(axis=0) & ~matrix.all(axis=0)
        gathered[members] = (matrix & partial[None, :, :]).any(axis=(1, 2))
    coarse = ultimate is not None and bool(gathered.any())
    mesh_settled = ultimate is not None and not short.any()
    settled = mesh_settled and not coarse
    if pulls is not None and found.stopped in NOT_ENDED:
        settled = mesh_settled = False  # the part had not broken when the run stopped: what is largest so far is no ultimate
    out = {
        "law": "crack band",
        "raised": "loads" if pulls is None else "moves",
        "first_failure_factor": None if first is None else _round(first),
        "ultimate_factor": None if ultimate is None else _round(ultimate),
        "ultimate_settled": settled,
        "mesh_settled": mesh_settled,
        "may_read_high_measured_percent": round(100 * MATRIX_TEETH_HIGH) if coarse else None,
        "stopped": found.stopped,
        "events": events[:MOST_EVENTS],
        "events_not_listed": max(0, len(events) - MOST_EVENTS),
        "fracture_energies": used,
        "elements_too_long": int(short.any(axis=(1, 2)).sum()),
        "element_needed_mm": None if needed is None else _round(needed),
        "curve": [{"factor": _round(f), "largest_displacement_mm": _round(u / MM)} for f, u, _ in found.curve],
        "energy_cracks_took_j": _round(found.dissipated),
        "solves": found.solves,
    }
    if pulls is None:
        out["says"] = crack_band_words(first, ultimate, found.stopped, events, mesh_settled, needed, coarse)
        return out
    fibre = next((e for e in events if e["mode"] in MODES[:2]), None)
    fell = bool(found.pull) and found.pull[-1] < FELL * max(found.pull)
    out.update({
        "moved": [{key: value for key, value in pull.items() if key != "forces"} for pull in pulls],
        "stages": stages_of(events, pulls[0], top),
        "first_fibre_failure": None if fibre is None else {key: fibre[key] for key in (
            "factor", "move_mm", "force_n", "when", "ply", "angle_degrees", "mode", "walls", "at_mm")},
        "followed_down_to": FELL,
        "force_fell": fell,
    })
    out["says"] = pulled_words(out, mesh_settled, needed, coarse)
    return out


def pulls_of(found: Softening, moved: list, owned: dict[str, np.ndarray]) -> list[dict]:
    """Each moved support's pull as its moves are raised (amendment 3): the direction it moves along, its stated move, and at each
    point of the curve the force it puts on the part along that direction (N; positive where it does work on the part), with the
    stiffness the part starts at, the first ply failure and the largest force. The first point is the part at rest."""
    first = found.first_factor
    top = int(np.argmax(found.pull)) if found.pull else None
    out = []
    for support in moved:
        move = np.asarray(support.moves_m, dtype=float)
        stated = float(np.linalg.norm(move))
        along = move / stated
        nodes = owned[support.id]
        forces = [float((reaction[nodes, :3] @ along).sum()) for reaction in found.reactions]
        factors = [point[0] for point in found.curve]
        stiffness = forces[0] / (factors[0] * stated) if forces else None  # N/m: the part is linear up to its first tooth
        out.append({
            "support": support.id,
            "along": [_round(float(v)) for v in along],
            "stated_move_mm": _round(stated / MM),
            "start_stiffness_n_per_mm": None if stiffness is None else _round(stiffness * MM),
            "first_failure": None if first is None or stiffness is None else {
                "move_mm": _round(first * stated / MM), "force_n": _round(stiffness * first * stated)},
            "largest_force_n": None if top is None else _round(forces[top]),
            "at_move_mm": None if top is None else _round(factors[top] * stated / MM),
            "curve": [{"move_mm": 0.0, "force_n": 0.0}] + [{"move_mm": _round(f * stated / MM), "force_n": _round(force)}
                                                         for f, force in zip(factors, forces, strict=True)],
            "forces": forces,
        })
    return out


def _at_point(pull: dict, point: int, top: int | None) -> dict:
    """Where on the first moved support's curve a mode began: the curve point, its move and force, and whether that is before, at
    or after the largest force."""
    here = pull["curve"][point + 1]  # the curve's first point is the part at rest
    when = "before" if top is None or point < top else "at" if point == top else "after"
    return {"curve_point": point + 1, "move_mm": here["move_mm"], "force_n": here["force_n"], "when": when}


def stages_of(events: list[dict], pull: dict, top: int | None) -> list[dict]:
    """The pull's stages in the order they come: each mode of each ply angle where it first begins and, where that is later, where it
    has begun over half of a ply (a crack begins at a peak of stress, a corner of a held end, at a force that falls as the mesh is
    refined; the force at which it has spread is the one a test's curve bends at), and the largest force among them, each with the
    first moved support's move and force there. What begins at the largest force is what ends its rise."""
    found: dict[tuple, dict] = {}
    for event in events:
        for spread in (False, True):
            at = event.get("half_the_ply") if spread else event
            key = (event["angle_degrees"], event["mode"], spread)
            if at is None or (key in found and found[key]["point"] <= at["curve_point"]):
                continue
            did = "has begun over half of" if spread else "begins in"
            found[key] = {"point": at["curve_point"], "what": f"{event['mode']} {did} the {event['angle_degrees']:g} degree plies",
                          "move_mm": at["move_mm"], "force_n": at["force_n"], "when": at["when"]}
    listed = [stage for key, stage in found.items() if not key[2] or stage["point"] != found[(*key[:2], False)]["point"]]
    if top is not None:
        listed.append({"point": top + 1, "what": "the largest force", "move_mm": pull["at_move_mm"], "force_n": pull["largest_force_n"],
                       "when": "at"})
    listed.sort(key=lambda stage: (stage["point"], stage["what"] != "the largest force"))
    return [{key: value for key, value in stage.items() if key != "point"} for stage in listed]


NOT_ENDED = ("solves", "bent")  # a pull that stopped before the part had broken: its largest force so far is not known to be the largest
PULLED_STOPPED_WORDS = {
    "traced": "every crack that began has opened and the part is in two: its curve was followed to the end",
    "bent": ("the cracked plies let the part bend, and it is more than ten times softer than at the start, held by plies still whole. It is "
             "not in two: it bends further than this solve can follow, so its largest force is not known, and the one said is the largest until "
             "there. Hold its ends from turning, or make its laminate the same about its middle"),
    "solves": ("it was followed for as many steps again past its largest force, or for the most steps allowed, and the force had not "
               "fallen away: the break has spread, so the largest force is at least this"),
    "free to move": "the part came free to move: its softened plies left nothing holding it",
    "every ply failed": "every ply had failed",
}


def pulled_words(found: dict, settled: bool, needed: float | None, coarse: bool, study: str | None = None) -> str:
    """`pull_words`, and for a part cut at a symmetry plane that its plies were followed on the whole of it (`whole_words`)."""
    whole = found.get("followed_whole")
    return pull_words(found, settled, needed, coarse, study) + ("" if whole is None else f" {whole}")


def pull_words(found: dict, settled: bool, needed: float | None, coarse: bool, study: str | None = None) -> str:
    """A part pulled by its supports, in a few sentences: its stiffness, the first ply failure, the largest force and how it broke;
    `study`, what the study of its meshes says of the largest force (`part_settle.pull_study`), in place of the one mesh's words."""
    pull = found["moved"][0]
    if found["first_failure_factor"] is None or pull["largest_force_n"] is None:
        return "No ply reached a failure mode: " + STOPPED_WORDS.get(found["stopped"], found["stopped"]) + "."
    others = len(found["moved"]) - 1
    said = (f"The moves of {pull['support']}" + (f" and {others} more" if others else "") + " are raised until the part has broken; "
            f"the forces are {pull['support']}'s on the part along its move. The part starts at a stiffness of "
            f"{_figures(pull['start_stiffness_n_per_mm'])} N/mm. The first ply failure, by Hashin at the worst point of a ply, is at a move "
            f"of {_figures(pull['first_failure']['move_mm'])} mm, {_figures(pull['first_failure']['force_n'])} N. ")
    head = found["events"][0] if found["events"] else None
    if head:
        said += (f"The plies begin to soften where an element's middle reaches a mode, first at {_figures(head['move_mm'])} mm, by "
                 f"{head['mode']} in ply {head['ply']} ({head['angle_degrees']:g} degrees) of {', '.join(head['walls'])}. ")
    spread = next((stage for stage in found["stages"] if "has begun over half of" in stage["what"]), None)
    if spread:
        said += (f"{spread['what'][0].upper()}{spread['what'][1:]} at {_figures(spread['move_mm'])} mm, {_figures(spread['force_n'])} N: "
                 "what begins at one point begins at a lower force on a finer mesh, and this is where it has spread. ")
    said += f"The force is largest at {_figures(pull['largest_force_n'])} N, at a move of {_figures(pull['at_move_mm'])} mm"
    ends = [stage["what"] for stage in found["stages"] if stage["when"] == "at" and stage["what"] != "the largest force"]
    if ends:
        said += f", where {_and_words(ends)}"
    fibre = found["first_fibre_failure"]
    if fibre is not None and fibre["when"] == "before":
        said += (f"; the first fibres had broken at {_figures(fibre['move_mm'])} mm, {_figures(fibre['force_n'])} N, in the "
                 f"{fibre['angle_degrees']:g} degree plies, and the part carried more as the break spread")
    said += ". "
    if found["stopped"] == "gave way":
        said += (f"Past it the force fell under {FELL:g} of its largest with fibres breaking: the part has broken, and the rest of its "
                 "fall is not followed." if found["force_fell"] else
                 "Past it the part has broken: its cracks have opened, and pulling its remains further apart is not followed.")
    else:
        said += f"Past it {PULLED_STOPPED_WORDS.get(found['stopped'], found['stopped'])}."
    if found["stopped"] in NOT_ENDED:
        return said
    teeth = (f" The matrix cracks soften in coarse steps, which may read the largest force high by a few per cent "
             f"({round(100 * MATRIX_TEETH_HIGH)} % on the one panel measured) whatever the mesh, so it is not settled." if coarse else "")
    if study is not None and settled:
        return said + f" {study[0].upper()}{study[1:]}." + teeth
    if settled:
        return said + (" Each crack takes its fracture energy whatever the element's size, so the largest force does not hang on the "
                       "mesh as a ply discount's does; a finer mesh still refines it.") + teeth
    return said + (f" Some elements are longer than their ply can soften in, so they failed at once, as a ply discount: the largest "
                   f"force is not settled until the elements there are at most {needed:.3g} mm.") + teeth \
        + ("" if study is None else f" {study[0].upper()}{study[1:]}.")


def _and_words(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _figures(value: float, figures: int = 4) -> str:
    """A number in words at so many figures, never as a power of ten: 36,590 and 0.6922."""
    if not value:
        return "0"
    rounded = float(f"{value:.{figures}g}")
    places = max(0, figures - 1 - math.floor(math.log10(abs(rounded))))
    said = f"{rounded:,.{places}f}"
    return said.rstrip("0").rstrip(".") if "." in said else said


def pulled_check(found: dict) -> dict:
    """The result's own check of a pull's largest force: passed where the curve was followed past it (the force fell, or the part
    came apart), so the largest force is the part's and not only the largest so far; `settled` as the crack band's."""
    pull = found["moved"][0]
    if found["first_failure_factor"] is None or pull["largest_force_n"] is None:
        return {"name": "ultimate load", "passed": True, "factor": None, "settled": False,
                "says": "no ply failed: " + STOPPED_WORDS.get(found["stopped"], found["stopped"])}
    force, move, stated = pull["largest_force_n"], pull["at_move_mm"], pull["stated_move_mm"]
    if found["stopped"] in NOT_ENDED:
        return {"name": "ultimate load", "passed": False, "factor": found["ultimate_factor"], "settled": False,
                "says": f"the largest force was not reached: {PULLED_STOPPED_WORDS[found['stopped']]} ({_figures(force)} N at {_figures(move)} mm)"}
    says = (f"the part carries at most {_figures(force)} N on {pull['support']}, at a move of {_figures(move)} mm "
            f"({'past' if move > stated else 'within'} the {_figures(stated)} mm stated), by its plies softened by their fracture energies")
    if not found["ultimate_settled"]:
        why = []
        if found["element_needed_mm"]:
            why.append("some elements where the failure gathers are longer than their plies can soften in, so they failed at once; "
                       f"it needs elements of at most {found['element_needed_mm']:.3g} mm there")
        if found["may_read_high_measured_percent"]:
            why.append("the matrix cracks soften in coarse steps, which may read it high by a few per cent whatever the mesh "
                       f"({found['may_read_high_measured_percent']:g} % measured on one panel, not a limit)")
        says += "; the largest force is not settled: " + "; and ".join(why or ["the failure gathers into some elements"])
    return {"name": "ultimate load", "passed": True, "factor": found["ultimate_factor"], "settled": found["ultimate_settled"],
            "says": says}


def crack_band_words(first: float | None, ultimate: float | None, stopped: str, events: list[dict], settled: bool,
                     needed: float | None, coarse: bool = False) -> str:
    """The crack band's analysis in a few sentences; `settled` is the mesh's part, `coarse` where a matrix crack gathered into part
    of a wall section and its coarse teeth may read the ultimate load high whatever the mesh."""
    if first is None:
        return "No ply reached a failure mode: " + STOPPED_WORDS.get(stopped, stopped) + "."
    head = events[0] if events else None
    said = f"The first ply failure, by Hashin at the worst point of a ply, is at {first:.4g} times the loads. "
    if head:
        said += (f"The plies begin to soften where an element's middle reaches a mode, first at {head['factor']:.4g} times the loads, by "
                 f"{head['mode']} in ply {head['ply']} ({head['angle_degrees']:g} degrees) of {', '.join(head['walls'])}. ")
    if ultimate is None:
        return said + STOPPED_WORDS.get(stopped, stopped) + "."
    said += (f"The plies soften by their fracture energies past it (a crack band), and the part carries at most {ultimate:.4g} times "
             f"the loads: {STOPPED_WORDS.get(stopped, stopped)}.")
    teeth = (f" The matrix cracks there soften in coarse steps, which may read the ultimate load high by a few per cent "
             f"({round(100 * MATRIX_TEETH_HIGH)} % on the one panel measured) whatever the mesh, so it is not settled." if coarse else "")
    if settled:
        return said + (" Each crack takes its fracture energy whatever the element's size, so this ultimate load does not hang on the "
                       "mesh as a ply discount's does; a finer mesh still refines it.") + teeth
    return said + (f" Some elements are longer than their ply can soften in, so they failed at once, as a ply discount: the ultimate "
                   f"load is not settled until the elements there are at most {needed:.3g} mm.") + teeth
