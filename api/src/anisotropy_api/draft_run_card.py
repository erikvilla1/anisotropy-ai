"""What a first draft's card says before its shape is applied (`run_card`, ADR-0251 amendment 3): each size the sentence changes with the template's
own before it, and, open beside it, every load, criterion and ply the part still holds from its template. A draft runs nothing: those stand until
FEA sets them, and an example's loads taken for the engineer's own is the unsafe case."""

from __future__ import annotations

from typing import Any

from anisotropy_engine.repair import repair_from_dict
from anisotropy_engine.wing import wing_from_dict
from anisotropy_engine.wing.shape_changes import change_wing_shape

from . import coupon_run_card, draft, repair_run_card, repair_shape_tools, run_card, shape_tools, wing_run_card
from .run_card import Said


def _made(template: str, start: dict[str, Any], changes: list[dict[str, Any]], every: bool) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The part the draft's shape changes make of its template, by the functions that checked them (`draft.made_on`), and the changes it refuses."""
    if not changes:
        return start, []
    page = draft.PAGES[template]
    if page == "coupon":
        made = shape_tools.change_shape(start, changes, every=every)
        return made.content, made.refused
    if page == "wing":
        wing = change_wing_shape(start, changes)
        return wing.wing, wing.refused
    repair = repair_shape_tools.change_repair_shape(start, changes)
    return repair.repair, repair.refused


def _said(template: str, part: dict[str, Any], every: bool) -> list[Said]:
    page = draft.PAGES[template]
    if page == "coupon":
        return coupon_run_card.said_of(part, every)
    if page == "wing":
        return wing_run_card.said_of(*wing_from_dict(part), part)
    return [*repair_run_card.said_of(*repair_from_dict(part), part, set()), *repair_run_card.tested_at(part)]


def of(offered: dict[str, dict[str, Any]], steps: list[dict[str, Any]], every: bool) -> dict[str, Any]:
    """The card of a draft, from the templates on offer and its checked steps, the first of which names the template."""
    begun, *rest = (dict(step.get("change") or {}) for step in steps)
    template = begun["template"]
    start = offered[template]
    if begun.get("units"):
        start = draft.blank_content(start["form"]["test"], begun["units"])
    changes = [change for change in rest if change and "words" not in change]
    part, refused = _made(template, start, changes, every)
    if refused:  # a checked draft's changes are all taken: one that is not is never shown as a draft that changes nothing
        return run_card.card_of(None, [], [], f"The template does not take this draft's changes: {'; '.join(str(r['reason']) for r in refused)}")
    return run_card.card_of(_said(template, start, every), _said(template, part, every), [], held=True)
