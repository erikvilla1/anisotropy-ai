"""A repair message as its card shows it before anything is worked, and what one yes on the card works (ADR-0254 amendment 1): each field with the
words it was read from, all that is still open in one go, the repair drawn from the engine's own report, and, once confirmed, the repair's table for
its page with an answer to every question in the order asked. Code alone; no model is asked here."""

from __future__ import annotations

from typing import Any

from anisotropy_engine.repair import repair_from_dict, repair_report, repair_views
from anisotropy_engine.scarf import Scarf, scarf_report

from .repair_reader import _ask_words, worked
from .repair_setup import case

PAGES = {"external": "repair", "flush": "repair", "scarf": "scarf"}  # the page that holds a repair of each kind


def needs_of(reading: dict[str, Any]) -> list[dict[str, str]]:
    """What the engineer has to say or pick first, each on its field: the same things `repair_reader.to_settle` lists."""
    return [{"field": name, "words": flag["words"]} for name, one in reading["fields"].items() for flag in one["flags"]
            if flag["state"] == "missing" or flag["state"] == "check" and "choice" in flag]


def drawing_of(reading: dict[str, Any]) -> dict[str, Any] | None:
    """The repair as the engine lays it out, for the page's own drawings; None while a size is missing or the engine cannot work it."""
    if reading["kind"] is None or reading["setup"].get("cannot"):
        return None
    table = case(reading["setup"]["said"], reading["setup"]["asks"]).table
    if table is None or "size_only" in table:
        return None
    try:
        if reading["kind"] == "scarf":
            return {"scarf": {"report": scarf_report(Scarf(table)), "table": table}}
        repair, load = repair_from_dict(table)
        return {"repair": {"report": repair_report(repair, table["units"], load), "views": repair_views(repair, table["units"], load)}}
    except (ValueError, TypeError, KeyError, ArithmeticError):
        return None  # the card says what it read with no drawing; confirming says why it cannot be worked


def card(reading: dict[str, Any], choices: dict[str, str] | None = None) -> dict[str, Any]:
    """The reading as the card shows it: what is open, why it cannot be worked where it cannot, and the questions it will answer."""
    setup, needs = reading["setup"], needs_of(reading)
    cannot = [words for words in (setup.get("cannot"), setup.get("problem")) if words]
    return {"schema": reading["schema"], "kind": "repair", "repair": reading["kind"], "fields": reading["fields"], "drawing": drawing_of(reading),
            "ready": not needs and not cannot, "needs": needs, "cannot": cannot, "left": [], "choices": dict(choices or {}),
            "answers": [_ask_words(one) for one in setup["asks"]]}


def confirmed(reading: dict[str, Any]) -> dict[str, Any]:
    """What a confirmed reading comes to: the page that holds the repair, its table there (None where only its size could be worked) and every
    question answered."""
    out = worked(reading)
    table = case(reading["setup"]["said"], reading["setup"]["asks"]).table
    return {"page": PAGES[reading["kind"]], "kind": reading["kind"], "table": None if table is None or "size_only" in table else table,
            "answers": out["answers"], "limits": out["limits"], "caution": out["caution"], "not_used": list(reading["setup"].get("not_used", []))}
