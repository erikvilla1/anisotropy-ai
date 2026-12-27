"""The engineer's one yes to a scarf's values, before the first load worked with them (ADR-0243 amendment 8).

The model reads the message and gives each value to a side, the laminate or the patch, and to a way, along or across the fibres, in tension or in
compression. `scarf_sides` holds that against the words, but no reading of words catches every wording. So the plan of a new statement gives no
number until the engineer has seen its values beside their sides and ways and said yes to them. The yes works the plan that was shown: nothing is
read again. Nothing here depends on how the message is worded.

- `to_confirm`: whether a plan is a new statement. One made in a conversation that holds no scarf, one that states the scarf anew, and one that
  gives two values which could change places with each other: the same value of both sides, or two of the values of one side that are alike.
- `shown_first`: what the page shows for it: the scarf it leaves with the patch as it is worked, which way it is loaded and the scarf's own size,
  never a load, a length that was found or a compared value.
"""

from __future__ import annotations

from typing import Any

from anisotropy_engine.scarf import UNSTATED, patch_row

SIDES = ("laminate", "patch")
ALIKE = ({"E1", "E2", "G12"}, {"F1t", "F1c", "F2t", "F2c", "F6"}, {"tension_strength", "compression_strength"}, {"alpha1", "alpha2"})
_NAMES = ("name", "as_laminate")
SHAPE = ("thickness", "patch_thickness", "depth", "length", "slope", "angle")
FOUND = ("length", "slope", "angle")  # an answer, not a value stated, where the length was searched for


def _kind(path: str) -> tuple | None:
    """What a value of a side could be mistaken for: the values alike it, and always the same one of the other side."""
    side, _, key = path.partition(".")
    if side not in (*SIDES, "both") or key in _NAMES:
        return None
    return next((tuple(sorted(group)) for group in ALIKE if key in group), (key,))


def to_confirm(held: dict[str, Any], steps: list[dict[str, Any]]) -> bool:
    told = next((step["change"] for step in steps if step["tool"] == "describe"), None)
    if not held or told and told["whole"]:
        return True
    given = {*(entry["path"] for entry in (told or {}).get("stated", ())), *(step["change"]["path"] for step in steps if step["tool"] == "compare")}
    kinds = [kind for path in given if (kind := _kind(path))]
    return len(set(kinds)) < len(kinds)


def shown_first(found: dict[str, Any]) -> dict[str, Any]:
    """`found` is the plan carried out (`scarf_planner.worked`). `patch` is its values as they are worked, the laminate's where it is what was removed."""
    table, report = found["table"], found["report"]
    laminate, patch = (dict(table.get(side) or {}) for side in SIDES)
    whole = {key: value for key, value in laminate.items() if key not in UNSTATED}
    worked = patch_row(table) if set(patch) - UNSTATED else whole | {key: value for key, value in patch.items() if key != "as_laminate"}
    applied = table.get("applied") or {}
    pushes = applied.get("direction") == "compression" or min(applied.get("load", 0), applied.get("stress", 0)) < 0
    shape = {key: report["shape"][key] for key in SHAPE if not (report["shape"]["found"] and key in FOUND)} if report else None
    return {"direction": report["direction"] if report else "compression" if pushes else "tension", "patch": worked, "shape": shape}
