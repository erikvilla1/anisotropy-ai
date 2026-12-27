"""A repair whose unmeasured values are stated with a low and a high (ADR-0141 amendment 14): the `[range]` table of the repair file,
as `"adhesive.shear_energy" = [3.0, 9.0]` in the file's units. Nothing here is guessed: the engineer gives the low and the high beside
the value itself, and each end is a repair of its own that the reader reads as any other."""

from __future__ import annotations

import copy

from .description import RepairError

TABLE_NAMES = {"adhesive": "the adhesive's", "parent": "the laminate's", "patch": "the patch's", "cover": "the cover plies'",
               "delamination": "between the patch's plies, the"}
KEY_NAMES = {"shear_energy": "fracture energy in shear", "peel_energy": "fracture energy in peel", "F1t": "tension strength along the fibres",
             "F1c": "compression strength along the fibres", "F2t": "tension strength across the fibres", "F2c": "compression strength across the fibres",
             "F6": "shear strength", "fibre_tension_energy": "fracture energy of the fibres in tension",
             "fibre_compression_energy": "fracture energy of the fibres in compression", "matrix_tension_energy": "fracture energy of a crack along the fibres",
             "matrix_shear_energy": "fracture energy in shear of a crack along the fibres", "weft_tension_energy": "fracture energy of the weft in tension",
             "weft_compression_energy": "fracture energy of the weft in compression"}


def ranged_name(path: str) -> str:
    """A value's name in a sentence: "the adhesive's fracture energy in shear"."""
    table, key = path.split(".", 1)
    return f"{TABLE_NAMES[table]} {KEY_NAMES.get(key, key.replace('_', ' '))}"


def value_at(data: dict, path: str) -> object:
    table, key = path.split(".", 1)
    held = data.get(table)
    return held.get(key) if isinstance(held, dict) else None


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def check_ranges(table: object, data: dict, may: frozenset[str]) -> None:
    """Refuses, in words, a range the run could not carry: of a value that takes none or is not stated, or that does not hold the value."""
    if not isinstance(table, dict):
        raise RepairError('The repair\'s [range] is a table of values with a low and a high, as "adhesive.shear_energy" = [3.0, 9.0]')
    for path, ends in table.items():
        if path not in may:
            raise RepairError(f"[range]: {path} takes no range: a strength or a fracture energy does, and the adhesive's modulus and thickness")
        if not (isinstance(ends, (list, tuple)) and len(ends) == 2 and all(is_number(end) for end in ends) and 0 < ends[0] < ends[1]):
            raise RepairError(f"[range]: {path} needs a low and a high, both more than zero and the low first, got {ends!r}")
        value = value_at(data, path)
        if not is_number(value):
            raise RepairError(f"[range]: {path} has a low and a high, and the repair does not state the value itself")
        if not ends[0] <= value <= ends[1]:
            raise RepairError(f"[range]: {path} is stated as {value:g}, outside its own low and high, {ends[0]:g} to {ends[1]:g}")


def at_ends(data: dict, ends: int | dict[str, int]) -> dict:
    """The repair with its ranged values at their low (0) or their high (1), stating no range itself: `ends` is one end for all of them,
    or the end of each by its path, a value it does not name staying as stated."""
    out = copy.deepcopy(data)
    for path, pair in (out.pop("range", None) or {}).items():
        which = ends.get(path) if isinstance(ends, dict) else ends
        if which is not None:
            table, key = path.split(".", 1)
            out[table][key] = pair[which]
    return out


def repair_ends(data: dict) -> list[dict]:
    """What the repair states a range for, in the file's units, each with its path, its name in a sentence and its three values."""
    return [{"path": path, "name": ranged_name(path), "low": ends[0], "stated": value_at(data, path), "high": ends[1]}
            for path, ends in (data.get("range") or {}).items()]


MATERIAL_IS = ("library", "dataset", "name")  # what says which material a table's values are of


def kept_ranges(data: dict, before: dict | None = None) -> dict:
    """The repair without the ranges a change has left behind: of a value now gone, or changed to one outside its low and high, or of a
    table whose material is another than `before` the change, whose low and high were the old material's."""
    if not isinstance(data.get("range"), dict):
        return data

    def another(table: str) -> bool:
        was, now = (before or data).get(table), data.get(table)
        return isinstance(was, dict) and isinstance(now, dict) and any(was.get(key) != now.get(key) for key in MATERIAL_IS)

    kept = {path: ends for path, ends in data["range"].items()
            if is_number(value_at(data, path)) and ends[0] <= value_at(data, path) <= ends[1] and not another(path.split(".", 1)[0])}
    return {key: value for key, value in data.items() if key != "range"} | ({"range": kept} if kept else {})
