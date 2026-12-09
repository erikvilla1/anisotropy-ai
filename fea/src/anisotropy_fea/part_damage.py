"""A part's plies followed to failure as its loads rise (F7a, ADR-0205): the setup's `"analysis": "progressive"`.

The part is solved on our shell as a static setup is (`part_shell.solve_model_kept`), then `facet_damage.progressive_failure` raises
its loads until it carries no more, each ply failing by Hashin's modes and discounted in the elements it failed in. The answer is
the static answer with `progressive`: the factor on the loads at the first ply failure by Hashin and at the ultimate load, why it
stopped, the failures between them (the factor, the walls, the ply counted from side A as the setup lists it, its angle, the mode,
how many elements and where the first lies, and whether the failure spread at a constant load), and the largest displacement at
each factor. Its check "ultimate load" passes where the ultimate factor is more than one.

The ultimate load of a ply discount depends on the mesh where the failure starts at a peak of stress (a hole's edge, a point
force, a held edge's end): the answer says so, and a mesh study settles it.
"""

from __future__ import annotations

import time
from collections.abc import Callable

import numpy as np

from .facet_damage import COLLAPSE, DISCOUNT, progressive_failure
from .mesh import KernelError
from .part_shell import our_holds, our_loads, our_shell, solve_model_kept, solve_refusal
from .part_solve import MM, PartModel, Setup, Solved, _mm_point, _round

MOST_EVENTS = 60  # failures the answer lists, the first ones; the rest are counted
STOPPED_WORDS = {
    "collapse": f"the work of the loads grew {COLLAPSE:g} times: a load path is broken and the part carries no more",
    "free to move": "the part came free to move: its failed plies left nothing holding it",
    "every ply failed": "every ply had failed",
    "solves": "it stopped after its most solves before the part gave way, so the ultimate load is at least the last factor",
}


def solve_progressive(model: PartModel, stated: Setup, part_map: dict, stage: Callable[[str], None], began: float) -> Solved:
    """The part's answer to its loads on our shell, then its plies followed to failure as the loads rise (see the module): the stages
    `solve` and `read` of `part_solve.solve`."""
    solved, _, _ = solve_model_kept(model, stated, part_map, stage, began)
    solving = time.perf_counter()
    ours = our_shell(model, stated)
    loads = our_loads(model, stated, ours)
    _, held = our_holds(model, stated, ours)
    try:
        progress = progressive_failure(ours.shell, ours.plies, held, loads.forces, pressure=loads.pressure, ties=model.ties,
                                       glued=model.glued, stage=stage)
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


def ultimate_check(ultimate: float | None, stopped: str, settled: bool = False, first: float | None = None) -> dict:
    """The result's own check of its ultimate load: passed where the part carries more than its loads; `settled` false where the
    failure gathered into some elements of a wall, whose ultimate load the mesh decides."""
    if ultimate is None:
        if first is None:
            return {"name": "ultimate load", "passed": True, "factor": None, "settled": False,
                    "says": "no ply failed: " + STOPPED_WORDS.get(stopped, stopped)}
        return {"name": "ultimate load", "passed": False, "factor": None, "settled": False,
                "says": "the ultimate load was not reached: " + STOPPED_WORDS.get(stopped, stopped)}
    if ultimate > 1:
        says = f"the part carries {ultimate:.4g} times its loads before it gives way, by the plies' failures followed one after another"
    else:
        says = f"the part gives way at {ultimate:.4g} times its loads: it does not carry them"
    if not settled:
        says += f"; {UNSETTLED_WORDS[0].lower()}{UNSETTLED_WORDS[1:-1]}"
    return {"name": "ultimate load", "passed": bool(ultimate > 1), "factor": _round(ultimate), "settled": settled, "says": says}
