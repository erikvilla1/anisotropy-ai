"""The engineer's one yes to a scarf's values, before the first load worked with them (ADR-0243 amendment 8).

The model reads the message and gives each value to a side, the laminate or the patch, and to a way, along or across the fibres, in tension or in
compression. `scarf_sides` holds that against the words, but no reading of words catches every wording. So the plan of a new statement gives no
number until the engineer has seen its values beside their sides and ways and said yes to them. The yes works the plan that was shown: nothing is
read again. Nothing here depends on how the message is worded.

- `to_confirm`: whether a plan waits for the yes. One made in a conversation that holds no scarf, one that states the scarf anew, and one that gives
  a value of the laminate or of the patch, to change it or to compare it: one value alone can be put on the wrong side or in the wrong way too.
- `shown_first`: what the page shows for it: the scarf it leaves with the patch as it is worked, which way it is loaded and the scarf's own size,
  never a load, a length that was found or a compared value.
"""

from __future__ import annotations

from typing import Any

from anisotropy_engine.scarf import UNSTATED, patch_row

SIDES = ("laminate", "patch")
_NAMES = ("name", "as_laminate")
SHAPE = ("thickness", "patch_thickness", "depth", "length", "slope", "angle")
FOUND = ("length", "slope", "angle")  # an answer, not a value stated, where the length was searched for


def to_confirm(held: dict[str, Any], steps: list[dict[str, Any]]) -> bool:
    told = next((step["change"] for step in steps if step["tool"] == "describe"), None)
    if not held or told and told["whole"]:
        return True
    given = {*(entry["path"] for entry in (told or {}).get("stated", ())), *(step["change"]["path"] for step in steps if step["tool"] == "compare")}
    return any(path.partition(".")[0] in (*SIDES, "both") and path.partition(".")[2] not in _NAMES for path in given)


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
