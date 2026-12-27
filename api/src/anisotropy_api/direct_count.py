"""A number of bolts worked back (ADR-0248). It is found from what one bolt carries, and the plate across the holes is not in that: how much of it there is turns on how many bolts are put in
it. So the joint with that many is put to the solver again, with the way of failing that comes first counted, and the number goes up until the joint carries the load."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from anisotropy_engine.bolted import CONCENTRATION_WORDS, EVEN, Bolted, bolted_missing, bolted_report, describe_bolted

from .direct_across import Across
from .direct_choices import NO_CONCENTRATION
from .worked_values import unit_of

MOST = 200  # bolts in a row: beyond it the plate and not the bolts is what is short
TENSION = "tension across the holes with that many bolts"
_LOADS = ("applied.", "safety.")


@dataclass(frozen=True)
class Holes:
    """Where the stress concentration at the holes comes from in each plate whose tension across the holes is worked: the plate in words, the source, and what the plate is."""

    plates: tuple[tuple[str, str, str], ...] = ()

    @classmethod
    def of(cls, joint: Bolted) -> Holes:
        out = []
        for side in joint.sides:
            values, source = joint.concentrations(side)
            if "tension_strength" in joint.members[side] and any(value is not None for value in values):
                out.append((joint.called(side), source, "relieved" if joint.relieved(side) else str(joint.members[side].get("material"))))
        return cls(tuple(out))

    @property
    def apart(self) -> bool:
        """Whether one plate has the concentration counted and the other has not: then neither is said of the whole joint."""
        return len({source in EVEN for _, source, _ in self.plates}) == 2

    def words(self) -> str:
        """Which plate has it counted, by what, and which has not, in a result's name."""
        how = lambda source: "the value stated" if source == "stated" else CONCENTRATION_WORDS[source].partition(",")[0]  # noqa: E731
        counted = [f"counted in {name} by {how(source)}" for name, source, _ in self.plates if source not in EVEN]
        none = [name for name, source, _ in self.plates if source in EVEN]
        return f"with the stress concentration at the holes {' and '.join(counted)}, and none counted in {' and '.join(none)}"

    def why(self) -> list[str]:
        """The reason for each plate by itself, where one has it counted and the other has not. A value that is stated is its own reason, and the result's name says that."""
        if not self.apart:
            return []
        out = []
        for name, source, plate in sorted(self.plates, key=lambda one: one[1] in EVEN):
            if source == "average":
                out.append(f"no stress concentration at the holes of {name}, as the stress there is taken at its average where no value is stated")
            elif source in EVEN:
                out.append(f"no stress concentration at the holes of {name}, as a ductile metal evens it out by yielding under one steady load; it is counted in full where the distance from the holes to "
                           "that plate's end is stated, and the joint can then carry less")
            elif source != "stated":
                metal = "" if plate in ("composite", "relieved") else ", where a ductile metal evens it out by yielding under one steady load and the joint can carry more"
                out.append(f"the stress concentration is counted in {name} because the distance from its holes to its end is stated{metal}")
        return out


@dataclass(frozen=True)
class Put:
    """A joint with a number of bolts put into it: the load the whole joint, or the half that is asked of, first fails at, in SI, and what fails; with the entries and the solver's
    report it was worked with, for what the answer says of it."""

    force: float
    fails: str
    kept: list[dict[str, Any]]
    report: dict[str, Any]
    holes: Holes

    @property
    def even(self) -> bool:
        """Whether tension across the holes was worked with no stress concentration in any plate."""
        return any(source in EVEN for _, source, _ in self.holes.plates) and not self.holes.apart

    def why(self) -> list[str]:
        """Why the stress concentration at the holes is counted or not, where the distance to the plate's end decides it: that alone can turn 4 bolts into 16."""
        if self.holes.apart:
            return self.holes.why()
        sources = {source for _, source, _ in self.holes.plates}
        if sources & {"yielded", "averaged"}:
            return ["no stress concentration at the holes, as a ductile metal evens it out by yielding under one steady load; it is counted in full where the distance from the holes to the plate's end "
                    "is stated, and more bolts can then be needed"]
        metal = "composite" not in {str(entry["value"]) for entry in self.kept if str(entry["path"]).endswith(".material")}
        if "end_distance" in sources and metal and not any(str(entry["path"]) == "concentration.relief" for entry in self.kept):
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
        return Put(whole, report["failure"]["words"], kept, report, Holes.of(joint))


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
    return f", {found.holes.words()}" if found.holes.apart else f", {NO_CONCENTRATION}" if found.even else ""


def _kilo(force: float, kept: list[dict[str, Any]]) -> str:
    american = any(str(entry.get("unit") or "").lower() in ("in", "inch", "ksi", "psi", "msi", "lb", "lbf", "kip", "kips") for entry in kept)
    return f"{force / 4.4482216152605:.0f} lb" if american else f"{force / 1000:.4g} kN"


__all__ = ["TENSION", "Holes", "Put", "worked_back"]
