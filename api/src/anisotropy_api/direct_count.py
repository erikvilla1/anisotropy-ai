"""A number of bolts worked back (ADR-0248). It is found from what one bolt carries, and the plate across the holes is not in that: how much of it there is turns on how many bolts are put in
it. So the joint with that many is put to the solver again, with the way of failing that comes first counted, and the number goes up until the joint carries the load."""

from __future__ import annotations

import math
from typing import Any

from anisotropy_engine.bolted import Bolted, bolted_missing, bolted_report, describe_bolted

from .direct_across import Across
from .worked_values import unit_of

MOST = 200  # bolts in a row: beyond it the plate and not the bolts is what is short
TENSION = "tension across the holes with that many bolts"
_LOADS = ("applied.", "safety.")


class Back:
    """What a joint carries with a number of bolts, from the entries it was described with. `carries` is None where that cannot be worked, and `why` says so."""

    def __init__(self, kept: list[dict[str, Any]], half: bool):
        self.half, across = half, Across(kept)
        given = {str(entry["path"]): entry for entry in kept}
        self.rows = int(given["rows.count"]["value"]) if "rows.count" in given else 1
        self.unit, self.pitch, self.side = across.unit, across.pitch, across.side
        self.width = across.width if "layout.width" in given and not given["layout.width"].get("worked") else None
        self.base = [entry for entry in kept if not str(entry["path"]).startswith(_LOADS) and not str(entry["path"]).endswith((".bolts", ".bolt_load", ".share")) and entry["path"] != "layout.width" or entry["path"] == "applied.on"]
        self.known = (self.width is not None or self.pitch is not None) and "applied.width" not in given

    def wide(self, across: int) -> float:
        """The width that a number of bolts side by side stands in: the one stated, or the one their spacing makes."""
        if self.width is not None:
            return self.width
        return (across - 1) * self.pitch + 2 * self.side if self.side is not None else across * self.pitch

    def carries(self, across: int) -> tuple[float, str] | None:
        """The load the whole joint, or the half that is asked of, first fails at, in SI, and what fails; None where tension across the holes cannot be worked."""
        entries = [*self.base, {"path": "rows.all.bolts", "value": across, "unit": None}, {"path": "layout.width", "value": float(f"{self.wide(across):.9g}"), "unit": self.unit}]
        table = describe_bolted(None, entries, True)
        if bolted_missing(table):
            return None
        joint = Bolted(table)
        report = bolted_report(joint)
        if {check["member"] for check in report["checks"] if check["mode"] == "net_section"} != set(joint.sides) or not report["failure"]:
            return None
        force = report["failure"].get("force")
        if force is None:
            return None
        return force * unit_of(report["units"]["force"])[0] * (1 if self.half or not report.get("half") else 2), report["failure"]["words"]


def worked_back(kept: list[dict[str, Any]], half: bool, count: int, load: float) -> tuple[int | None, str]:
    """The number of bolts that carries a load, from the one that the load on one bolt gives, and what is said of it. None for the number: no number does. The same number with no words: this
    could not be worked, and the answer says that tension across the holes is not checked."""
    back = Back(kept, half)
    if not back.known:
        return count, ""
    first = max(1, math.ceil(count / back.rows))
    lowest: tuple[float, str, int] | None = None
    for across in range(first, MOST + 1):
        if back.width is not None and back.pitch is not None and (across - 1) * back.pitch > back.width * (1 + 1e-9):
            break  # no more of them go in side by side
        try:
            found = back.carries(across)
        except (ValueError, ZeroDivisionError):
            break  # the holes take up the plate
        if found is None:
            return count, ""
        if lowest is None or found[0] > lowest[0]:
            lowest = (*found, across)
        if found[0] >= load * (1 - 1e-9):
            total = across * back.rows
            rows = f" in {back.rows} rows" if back.rows > 1 else ""
            return total, f"put back into the joint, {total}{rows} in a width of {back.wide(across):.4g} {back.unit} carry {_kilo(found[0], kept)}"
        if back.width is not None and found[0] < lowest[0]:
            break  # each more in the same width leaves less of the plate
    if lowest is None:
        return None, "that many bolts do not go into the width stated"
    return None, f"in a width of {back.wide(lowest[2]):.4g} {back.unit} the most is {_kilo(lowest[0], kept)}, with {lowest[2] * back.rows} bolts, by {lowest[1]}"


def _kilo(force: float, kept: list[dict[str, Any]]) -> str:
    american = any(str(entry.get("unit") or "").lower() in ("in", "inch", "ksi", "psi", "msi", "lb", "lbf", "kip", "kips") for entry in kept)
    return f"{force / 4.4482216152605:.0f} lb" if american else f"{force / 1000:.4g} kN"


__all__ = ["TENSION", "worked_back"]
