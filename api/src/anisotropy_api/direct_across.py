"""How the bolts of a joint lie across its width, where the message leaves a part of it out (ADR-0248, VR-201). Four values say it, and three of them settle the fourth: the width, the
spacing across the load, the number of bolts in a row and the distance from the outer holes to the sides. The solver knows only the first three, and fills one of them in by itself: a
width of one spacing for each bolt, or as many bolts as spacings go into the width. Here a value that the message's own numbers settle is worked from them and goes in as worked out; numbers
that cannot all hold, and a number of bolts nothing settles, are asked for. What is left for the solver to take is a width, and `taken_across` gives it for the answer to say."""

from __future__ import annotations

import math
from typing import Any

from .worked_values import unit_of

_CLOSE = 1e-3  # a message rounds its numbers


def _alike(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=_CLOSE)


def _written(value: float, unit: str) -> str:
    return f"{value:.6g} {unit}"


class Across:
    """The four as the entries state them, each length in one unit: the spacing's own, or the width's."""

    def __init__(self, kept: list[dict[str, Any]]):
        at = {str(entry["path"]): entry for entry in kept}
        lengths = {key: at[path] for key, path in (("pitch", "layout.pitch"), ("width", "layout.width"), ("side", "layout.side_distance")) if path in at}
        self.unit = next((str(entry["unit"]) for entry in lengths.values() if entry.get("unit") and unit_of(str(entry["unit"]))), "mm")
        bolt = at.get("bolt.diameter")
        self.pitch, self.width, self.side = (self._length(lengths.get(key), bolt) for key in ("pitch", "width", "side"))
        rows = int(at["rows.count"]["value"]) if "rows.count" in at else 1
        counts = [at.get(f"rows.{row}.bolts", at.get("rows.all.bolts", {})).get("value") for row in range(1, rows + 1)]
        self.counted = None not in counts
        self.count = int(counts[0]) if self.counted and len(set(counts)) == 1 else None  # of every row alike
        self.strip = "applied.width" in at

    def _length(self, entry: dict[str, Any] | None, bolt: dict[str, Any] | None) -> float | None:
        if entry is None:
            return None
        value, unit = float(entry["value"]), str(entry.get("unit") or self.unit)
        if unit_of(unit) is None:  # in bolt diameters
            if bolt is None:
                return None
            value, unit = value * float(bolt["value"]), str(bolt.get("unit") or self.unit)
        return value * unit_of(unit)[0] / unit_of(self.unit)[0]

    def settle(self) -> tuple[list[dict[str, Any]], list[str]]:
        """What the message's own numbers settle, as entries, and what has to be asked."""
        pitch, width, side, count = self.pitch, self.width, self.side, self.count
        if width is not None and pitch is not None and not self.counted:
            across = None if side is None else (width - 2 * side) / pitch + 1
            if across is None or round(across) < 1 or abs(across - round(across)) > 0.01:
                return [], ["how many bolts each row has"]
            said = f"{_written(width, self.unit)} less twice {_written(side, self.unit)}, over {_written(pitch, self.unit)}, and one more"
            return [{"path": "rows.all.bolts", "value": round(across), "unit": None, "worked": said}], []
        if side is None or count is None:
            return [], []
        if width is None:
            if pitch is None or count == 1 and _alike(pitch, 2 * side):
                return [], []
            if count > 1:
                between = f"{count - 1} times {_written(pitch, self.unit)}" if count > 2 else _written(pitch, self.unit)
                return [{"path": "layout.width", "value": float(f"{(count - 1) * pitch + 2 * side:.9g}"), "unit": self.unit, "worked": f"{between} and twice {_written(side, self.unit)}"}], []
        fits = 2 * side + (count - 1) * (pitch or 0.0)
        if count == 1 and not _alike(fits, width or pitch) or count > 1 and (not _alike(fits, width) if pitch is not None else width - fits <= 0):
            spaced = f"{count} bolts{f' {_written(pitch, self.unit)} apart' if pitch is not None else ''} with {_written(side, self.unit)} to each side take" if count > 1 else f"1 bolt with {_written(side, self.unit)} to each side takes"
            return [], [f"whether the width is {_written(width or pitch, self.unit)} or the {_written(fits, self.unit)} that {spaced}"]
        return [], []


def taken_across(kept: list[dict[str, Any]]) -> dict[str, str]:
    """The widths the solver takes by itself, in words: `width`, the joint's, and `each`, that of one bolt; `even`, a bolt's even part of a stated width."""
    own = Across(kept)
    out = {}
    if own.pitch is not None and own.width is None:
        out["each"] = _written(own.pitch, own.unit)
        if own.count is not None and not own.strip:
            out["width"] = _written(own.pitch * own.count, own.unit)
    if own.width is not None and own.count is not None and own.count > 1 and not (own.pitch is not None and _alike(own.pitch * own.count, own.width)):
        out["even"] = _written(own.width / own.count, own.unit)
    return out


__all__ = ["Across", "taken_across"]
