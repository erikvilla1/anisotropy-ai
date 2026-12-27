"""A number of bolts worked back (ADR-0248). It is found from what one bolt carries, and the plate across the holes is not in that: how much of it there is turns on how many bolts are put in
it. So the joint with that many is put to the solver again, with the way of failing that comes first counted, and the number goes up until the joint carries the load."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from anisotropy_engine.bolted import Bolted, bolted_missing, bolted_report, describe_bolted

from .direct_across import Across
from .direct_choices import NO_CONCENTRATION
from .worked_values import unit_of

MOST = 200  # bolts in a row: beyond it the plate and not the bolts is what is short
TENSION = "tension across the holes with that many bolts"
_LOADS = ("applied.", "safety.")


@dataclass(frozen=True)
class Put:
    """A joint with a number of bolts put into it: the load the whole joint, or the half that is asked of, first fails at, in SI, and what fails; with the entries and the solver's
    report it was worked with, for what the answer says of it."""

    force: float
    fails: str
    kept: list[dict[str, Any]]
    report: dict[str, Any]
    holes: frozenset[str]  # where each plate's stress concentration at the holes comes from

    @property
    def even(self) -> bool:
        """Whether tension across the holes was worked with no stress concentration in a plate."""
        return bool(self.holes & {"average", "yielded", "averaged"})

    def why(self) -> list[str]:
        """Why the stress concentration at the holes is counted or not, where the distance to the plate's end decides it: that alone can turn 4 bolts into 16."""
        if self.holes & {"yielded", "averaged"}:
            return ["no stress concentration at the holes, as a ductile metal evens it out by yielding under one steady load; it is counted in full where the distance from the holes to the plate's end "
                    "is stated, and more bolts can then be needed"]
        metal = "composite" not in {str(entry["value"]) for entry in self.kept if str(entry["path"]).endswith(".material")}
        if "end_distance" in self.holes and metal and not any(str(entry["path"]) == "concentration.relief" for entry in self.kept):
            return ["it is counted because the distance from the holes to the plate's end is stated, where a ductile metal evens it out by yielding under one steady load and fewer bolts can be enough"]
        return []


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

    def carries(self, across: int) -> Put | None:
        """The joint with that many bolts side by side; None where tension across the holes cannot be worked."""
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
        whole = force * unit_of(report["units"]["force"])[0] * (1 if self.half or not report.get("half") else 2)
        kept = entries if self.width is not None or self.side is not None else entries[:-1]  # a width the spacing alone makes is one the solver takes, and is said as that
        return Put(whole, report["failure"]["words"], kept, report, frozenset(joint.concentrations(side)[1] for side in joint.sides))


def worked_back(kept: list[dict[str, Any]], half: bool, count: int, load: float) -> tuple[int | None, str, Put | None]:
    """The number of bolts that carries a load, from the one that the load on one bolt gives, what is said of it, and the joint with that many. None for the number: no number does, and the
    joint is the one that carries the most. The same number with no words: this could not be worked, and the answer says that tension across the holes is not checked."""
    back = Back(kept, half)
    if not back.known:
        return count, "", None
    first = max(1, math.ceil(count / back.rows))
    most: tuple[Put, int] | None = None
    for across in range(first, MOST + 1):
        if back.width is not None and back.pitch is not None and (across - 1) * back.pitch > back.width * (1 + 1e-9):
            break  # no more of them go in side by side
        try:
            found = back.carries(across)
        except (ValueError, ZeroDivisionError):
            break  # the holes take up the plate
        if found is None:
            return count, "", None
        if most is None or found.force > most[0].force:
            most = (found, across)
        if found.force >= load * (1 - 1e-9):
            total = across * back.rows
            rows = f" in {back.rows} rows" if back.rows > 1 else ""
            return total, f"put back into the joint, {total}{rows} in a width of {back.wide(across):.4g} {back.unit} carry {_kilo(found.force, kept)}{_holes(found)}", found
        if back.width is not None and found.force < most[0].force:
            break  # each more in the same width leaves less of the plate
    if most is None:
        return None, "that many bolts do not go into the width stated", None
    found, across = most
    return None, f"in a width of {back.wide(across):.4g} {back.unit} the most is {_kilo(found.force, kept)}, with {across * back.rows} bolts, by {found.fails}{_holes(found)}", found


def _holes(found: Put) -> str:
    return f", {NO_CONCENTRATION}" if found.even else ""


def _kilo(force: float, kept: list[dict[str, Any]]) -> str:
    american = any(str(entry.get("unit") or "").lower() in ("in", "inch", "ksi", "psi", "msi", "lb", "lbf", "kip", "kips") for entry in kept)
    return f"{force / 4.4482216152605:.0f} lb" if american else f"{force / 1000:.4g} kN"


__all__ = ["TENSION", "Put", "worked_back"]
