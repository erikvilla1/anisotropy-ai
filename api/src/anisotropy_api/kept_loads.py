"""A breaking load kept from before its answer said where its break starts (ADR-0205 amendment 10).

A part's plies followed to failure by their fracture energies read the ultimate load high where the break starts at one place, and
an answer made before that was known can say that the load had settled. The job's file is read as it was written, so the warning is
put on it here, for the page and for an outside agent alike. No number of the answer changes."""

from __future__ import annotations

from typing import Any

SAYS = ("the break starts at one place, as at a hole, a notch, a corner or a grip, where the largest load may read high, by up to 29 % on "
        "the plates checked, so it is not settled")
ULTIMATE_CHECK, HOLE_CHECK = "ultimate load", "stress at holes"  # `part_settle.PULL_CHECK` and `part_solve.HOLE_CHECK`


def unwarned(result: Any) -> bool:
    """Whether a part's result is such an answer: it holds a load, does not say where its break starts, and its part has a hole or a
    mode of failure that began in fewer elements than the part has, or modes it did not list. An evenly loaded strip whose last crack ran through one row of
    elements is taken for one too: the kept answer does not say which it was, and that errs on the safe side."""
    found = result.get("progressive") if isinstance(result, dict) else None
    if not isinstance(found, dict) or found.get("law") != "crack band" or "break_starts_at_one_place" in found \
            or found.get("first_failure_factor") is None:
        return False
    elements = (result.get("mesh") or {}).get("elements")
    return any(check.get("name") == HOLE_CHECK for check in result.get("checks") or []) \
        or elements is None or bool(found.get("events_not_listed")) or any((event.get("elements") or 0) < elements for event in found.get("events") or [])


def with_the_warning(result: dict[str, Any]) -> dict[str, Any]:
    """The result with the warning in its sentence, its check and its standing, and nothing in it said to have settled."""
    if not unwarned(result):
        return result
    sentence = f"{SAYS[0].upper()}{SAYS[1:]}."
    found = {**result["progressive"], "break_starts_at_one_place": True, "ultimate_settled": False, "mesh_settled": False, "says": sentence}
    if "meshes_settled" in found:
        found["meshes_settled"] = False
    checks = [{**check, "settled": False, "says": SAYS, **({"left": None} if "left" in check else {})} if check.get("name") == ULTIMATE_CHECK
              else check for check in result.get("checks") or []]
    out = {**result, "progressive": found, "checks": checks}
    standing = result.get("standing")
    if isinstance(standing, dict):
        judged = [{**check, "verdict": "warn" if check.get("verdict") == "pass" else check.get("verdict"), "says": SAYS}
                  if check.get("name") == ULTIMATE_CHECK else check for check in standing.get("checks") or []]
        out["standing"] = {**standing, "trusted": False, "checks": judged, "opening": f"{standing.get('opening') or ''} {sentence}".strip()}
    return out
