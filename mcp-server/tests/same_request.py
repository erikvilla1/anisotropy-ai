"""Requests the API answers alike, put in one form (ADR-0121): the MCP server's stand-in (`conftest.py`) and the real-model check's grader
(`scripts/assistant-live-mcp.py`) compare a client's request with the ones they hold in this form, so a number sent as text ("0.8") or a
unit that is the file's own ("m" on a wing, "mm" on a coupon) is the request the API takes it for, not one "not in this stand-in".
`api/tests/test_same_requests.py` holds the rules to the API: each variant gives the API's own answer unchanged, but a repair's
number written as text, which the repair's API refuses and the MCP server's own types turn into the number before the API sees it
(`mcp-server/tests/test_same_request.py`), and a setup's plies given as an `angles` list, which the MCP server writes as the ply rows
the workspace keeps before the API sees them. The standard library only, so the API's tests load it by its path."""

from __future__ import annotations

import math
from typing import Any

# The fields of a typed change that hold a number, and those of a shape change's `sizes`.
NUMBERED = ("value", "factor", "at", "by", "count", "rib")
# The unit each tool's file states its lengths in: the example wing's metres, a coupon's or a plate's millimetres (the mm-MPa system the
# stand-in's setups are in), a repair file's millimetres. A unit named there is the file's own, the same as none.
OWN_UNIT = {"preview_wing_shape_change": "m", "preview_shape_change": "mm", "preview_repair_shape_change": "mm", "preview_repair_change": "mm"}
# A wing's spar is placed by a share of the chord: a length unit there makes the value a length from the leading edge, never the same.
SHARES = frozenset({"front_spar", "rear_spar"})


def number(value: Any) -> Any:
    """Text that is a plain finite number, as that number ("95" is 95, "0.8" is 0.8); anything else as it was."""
    if not isinstance(value, str):
        return value
    try:
        found = float(value.strip())
    except ValueError:
        return value
    return found if math.isfinite(found) else value


def plain_change(change: Any, tool: str) -> Any:
    """One typed change in the form the API answers alike: its numbers as numbers and a unit that is the file's own left out (but for a
    spar's place)."""
    if not isinstance(change, dict):
        return change
    out = dict(change)
    out.update({key: number(out[key]) for key in NUMBERED if key in out})
    if isinstance(out.get("sizes"), dict):
        out["sizes"] = {key: number(value) for key, value in out["sizes"].items()}
    unit = out.get("unit")
    if isinstance(unit, str) and unit.strip() == OWN_UNIT.get(tool) and out.get("size") not in SHARES:
        del out["unit"]
    return out


def plain_changes(changes: Any, tool: str) -> Any:
    """A list of typed changes, each in the form the API answers alike."""
    return [plain_change(change, tool) for change in changes] if isinstance(changes, list) else changes


def plain_setup(setup: Any) -> Any:
    """A setup with its plies given as an `angles` list written as the ply rows the workspace keeps ("ply_1": "45", ...), as the MCP
    server sends it (`plies_as_rows`); any other setup as it was."""
    if not isinstance(setup, dict) or not isinstance(setup.get("form"), dict):
        return setup
    form = setup["form"]
    angles = form.get("angles")
    if (not isinstance(angles, list) or not 1 <= len(angles) <= 16
            or not all(isinstance(angle, (int, float)) and not isinstance(angle, bool) for angle in angles)
            or any(key.startswith("ply_") and key != "ply_thickness" for key in form)):
        return setup
    rows = {key: value for key, value in form.items() if key != "angles"}
    rows.update({f"ply_{i}": str(int(angle)) if float(angle).is_integer() else str(angle) for i, angle in enumerate(angles, start=1)})
    return {**setup, "form": rows}


def plain_args(args: dict[str, Any], tool: str) -> dict[str, Any]:
    """A tool's arguments with its changes (a list, or the repair tool's one) and its setup in the form the API answers alike."""
    out = dict(args)
    if "setup" in out:
        out["setup"] = plain_setup(out["setup"])
    if "changes" in out:
        out["changes"] = plain_changes(out["changes"], tool)
    if "change" in out:
        out["change"] = plain_change(out["change"], tool)
    if tool == "preview_repair_change" and isinstance(out.get("unit"), str) and out["unit"].strip() == OWN_UNIT[tool]:
        del out["unit"]  # the tool's own arguments are the change's fields
    return out


def same_rows(sent: Any, held: Any, rows: list[str]) -> bool:
    """Whether two setups agree on the rows named, a number as a number ("1.0" is "1"), and on the plate's lists: the rows a question
    turns on, where the client may state the others as the engineer told it (who filled it in, the date, where the size comes from)."""
    if not isinstance(sent, dict) or not isinstance(held, dict):
        return False
    form, wanted = sent.get("form") or {}, held.get("form") or {}
    if any(number(str(form.get(key, "")).strip()) != number(str(wanted.get(key, "")).strip()) for key in rows):
        return False
    plate, kept = sent.get("plate") or {}, held.get("plate") or {}
    return all((plate.get(key) or []) == (kept.get(key) or []) for key in ("supports", "loads"))
