"""The two lists of what a part's run really uses (`run_lists`, ADR-0251), made for a part's plan from the plan and the setup it starts from."""

from __future__ import annotations

import re
from typing import Any, Iterable

from . import account, part_planner, run_lists, tool_list
from .part_planner import Offer

# What each step does in the words engineers use for it, where the step's own line writes another: a line says "a move of 4 mm", an
# engineer "stroke control". Only words the step really takes belong here. A word that asks for more than the step does (cyclic, wet,
# buckling on a plain solve) never does: it is what the card has to show.
MEANS: dict[str, str] = {
    "material": "tape ply lamina laminate properties constants modulus moduli stiffness longitudinal transverse poisson ratio strengths fibre matrix "
                "tension compression in-plane shear density",
    "layup": "lay laid layup laminate stack ply plies walls all over allowables",
    "hold": "hold held fixed clamped encastre pinned support supported bolted solidly root",
    "move": "stroke displacement control controlled grip gripped pull pulled move moved load",
    "force": "load loaded pull pulled push pushed tension compression compress fitting actuator",
    "point_force": "load loaded weight actuator pull push",
    "moment": "moment couple bending bend bends plane load",
    "pressure": "pressure load suction pushes",
    "acceleration": "gravity shock inertia load mass gauge sensor box weight bonded glued bolted fastened attached",
    "bond_walls": "bond bonded glue glued adhesive bondline",
    "solve": "solve run static check strength stress displacement deflection reactions",
    "study": "solve run mesh convergence study trust",
    "cases": "solve run compare cases sweep",
    "buckling": "solve run buckle buckles buckling load running nx ny factor compress",
    "progressive": "pull carry carries follow damage failure fails separation rupture peak ultimate load fracture energy energies gft gfc gmt gmc",
    "design": "design layup sizing lightest",
    "repair": "repair patch",
    "damage": "damage damaged carry carries load still left undamaged patch repair repaired dropped hit struck knocked impact tool move moved suggested",
}


# "will it break?" is answered by the lowest strength ratio; the same words outside a question ask for a run to failure
ASKS = "break breaks fail fails survive hold holds safe strong enough"
PHRASES = ("first ply failure", "first ply to fail")
LOADS = {"edge force": "force", "point force": "point_force", "edge moment": "moment", "pressure": "pressure", "acceleration": "acceleration"}


def kind_of(step: dict[str, Any]) -> str:
    """The tool a kept step was planned with: a run that stands in the solve's place is kept as a solve that says which."""
    if step.get("tool") == "solve" and (step.get("mesh_study") or step.get("sweep")):
        return "study" if step.get("mesh_study") else "cases"
    return str(step.get("analysis") or step.get("tool"))


def words_for(sentence: str, steps: Iterable[dict[str, Any]], offer: Offer) -> list[str]:
    """The words the page itself writes for this plan: what its steps do (`MEANS`), the names of the walls they touch, the names the
    sentence writes of the part, how the part is held, and the sides and shapes a line writes in its own way."""
    steps = list(steps)
    tools = {kind_of(s) for s in steps}
    # a sentence that follows a run speaks of the loads and supports that run had ("near the pulled end")
    tools |= {LOADS[load["is"]] for load in offer.setup.get("loads") or [] if isinstance(load, dict) and load.get("is") in LOADS}
    touched = {w for s in steps for w in [*(s.get("regions") or []), *re.findall(r"\bW\d+\b", s.get("line") or "")]}
    for first, last in (m for s in steps for m in re.findall(r"\bW(\d+) to W(\d+)\b", s.get("line") or "")):
        touched |= {f"W{n}" for n in range(int(first), int(last) + 1)}
    named = [name for name, walls in offer.names if touched & set(walls)]
    held = [str(s.get("holds") or "") for s in offer.setup.get("supports") or [] if isinstance(s, dict)]
    return [*(MEANS[t] for t in tools if t in MEANS), *named, *(n["words"] for n in part_planner.names_in(sentence, offer)), *held, "part panel top bottom inside outside back front left right doubler curve"]


def not_used(sentence: str, steps: list[dict[str, Any]], unread: Iterable[str], offer: Offer) -> list[str]:
    """What the sentence says that the part's run does not take."""
    if any(s.get("tool") == "coupon" for s in steps):  # the step only opens the coupon page, whose own plan lists what it leaves out
        return []
    runs = [kind for s in steps if (kind := kind_of(s)) in part_planner.RUNS]
    words = tool_list.step_words("part_planner", part_planner.RUNS, "part")
    return run_lists.not_used(sentence, steps, runs=part_planner.RUNS, unread=unread, lengths_mm=account.part_lengths(offer.part_map),
                              run_words=[words[t][0] for t in dict.fromkeys(runs)], names=words_for(sentence, steps, offer), asks=ASKS, phrases=PHRASES)
