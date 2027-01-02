"""Reads a repair's run card back into numbers with units of its own, and holds it to the record a run is given (`repair_from_dict`): shared by
`test_repair_run_card.py` and the approvals of `test_planner_kinds.py`. It uses none of the card's own words or factors."""

import dataclasses
import re

from pydantic import BaseModel

from wing_card_reader import NUMBER, rows_of

SI = {"mm": 1e-3, "in": 0.0254, "GPa": 1e9, "MPa": 1e6, "Msi": 6.894757293168e9, "ksi": 6.894757293168e6, "N/mm": 1e3, "N/m": 1.0, "lb/in": 4.4482216152605 / 0.0254,
      "MPa/mm": 1e9, "ksi/in": 6.894757293168e6 / 0.0254, "": 1.0}
ADHESIVE, PANEL, SHAPE, RESIN, BETWEEN = "Adhesive", "Panel", "Repair", "Resin in the deepest step", "Between the patch's plies"
PLIES = {"parent_material": "Laminate ply", "patch_material": "Patch ply", "cover_material": "Cover ply"}
OF_A_PLY = {
    "ply_thickness_m": "ply thickness", **{f"lamina.{k}": k for k in ("E1", "E2", "G12", "nu12")}, **{f"lamina.strengths.{k}": k for k in ("F1t", "F1c", "F2t", "F2c", "F6")},
    **{f"through.{k}": k for k in ("E3", "G13", "G23", "nu13", "nu23")}, "energies.fibre_tension": "fracture energy of the fibres pulled",
    "energies.fibre_compression": "fracture energy of the fibres crushed", "energies.matrix_tension": "fracture energy of a crack along the fibres pulled open",
    "energies.matrix_shear": "fracture energy of a crack along the fibres slid", "energies.weft_tension": "fracture energy of the weft pulled",
    "energies.weft_compression": "fracture energy of the weft crushed", "shear.yield_pa": "shear yields at", "shear.hardening_pa": "shear hardening",
    "shear.power": "shear hardening power", "shear.onset_pa": "shear softens from", "shear.rate": "shear softening rate", "shear.most": "largest shear softening"}
# each number of the record: the row it stands in and the words before it there
LABELS = {
    **{f"{table}.{key}": (row, label) for table, row in PLIES.items() for key, label in OF_A_PLY.items()},
    "damage_diameter_m": (SHAPE, "damage diameter"), "step_length_m": (SHAPE, "step length"), "patch_overlap_m": ("Patch", "reaches past the edge of the hole by"),
    "cover_overlap_m": ("Cover plies", "reach past the widest cut by"), "adhesive.shear_modulus_pa": (ADHESIVE, "shear modulus"),
    "adhesive.thickness_m": (ADHESIVE, "bondline thickness"), "adhesive.shear_strength_pa": (ADHESIVE, "shear strength"), "adhesive.poisson_ratio": (ADHESIVE, "Poisson's ratio"),
    "adhesive.peel_strength_pa": (ADHESIVE, "peel strength"), "adhesive.peel_energy_j_m2": (ADHESIVE, "fracture energy in peel"),
    "adhesive.shear_energy_j_m2": (ADHESIVE, "fracture energy in shear"), "panel_length_m": (PANEL, "length along the load"), "panel_width_m": (PANEL, "width"),
    "gauge_length_m": (PANEL, "gauge length"), "pocket.modulus_pa": (RESIN, "modulus"), "pocket.poisson_ratio": (RESIN, "Poisson's ratio"),
    **{f"delamination.{mode}_{law}_{unit}": (BETWEEN, f"{words} in {mode}") for mode in ("peel", "shear") for law, unit, words in
       (("stiffness", "pa_m", "stiffness"), ("strength", "pa", "strength"), ("energy", "j_m2", "fracture energy"))}}
STACKS = {"parent_angles": ("Laminate", "from the bottom face up"), "patch_angles": ("Patch", "from the laminate up"), "cover_angles": ("Cover plies", "from the patch up")}
COUNTS = {"steps": r"(?:^|, )(\d+) steps?", "plies_per_step": r"(?:^|, )(\d+) (?:ply|plies) in each step"}
WORDED = {"kind": (SHAPE, {"flush": "a flush patch in a stepped cut", "external": "a patch bonded on top over a hole"}),
          "patch_shape": (SHAPE, {"round": "round", "strip": "a strip across the whole panel"}),
          "panel_held": (PANEL, {"flat": "held flat on its back face", "ends": "gripped at its two ends"}), "gauge_face": (PANEL, {"back": "gauge on the back face", "front": "gauge on the front face"}),
          "delamination.between": (BETWEEN, {"plies": "between every two plies", "groups": "between one step's plies and the next"}), "pocket.name": (RESIN, {}),
          **{f"{table}.name": (row, {}) for table, row in PLIES.items()}, **{f"{table}.weave": (row, {"tape": "fibres one way", "woven": "woven, fibres both ways"}) for table, row in PLIES.items()}}
UNUSED = ", not used by this run"


def leaves(record, path: str = ""):
    for name in type(record).model_fields if isinstance(record, BaseModel) else [f.name for f in dataclasses.fields(record)]:
        value = getattr(record, name)
        if isinstance(value, BaseModel) or dataclasses.is_dataclass(value):
            yield from leaves(value, f"{path}{name}.")
        else:
            yield f"{path}{name}", value


def _near(read: str, unit: str, value: float) -> bool:
    return unit in SI and abs(float(read.replace("−", "-")) * SI[unit] - value) <= 1e-5 * abs(value) + 1e-12


def _found(words: str, label: str, value: float) -> bool:
    found = re.search(rf"(?i:(?:^|, ){re.escape(label)}) {NUMBER}(?: ([A-Za-z][\w/]*))?(?=,|$)", words)
    return bool(found) and _near(found.group(1), found.group(2) or "", value)


def unused_in(card: dict, repair) -> set[str]:
    """The numbers of the record the card says no run of the plan uses."""
    rows = rows_of(card)
    return {path for path, value in leaves(repair) if value is not None and path in LABELS and _found(rows.get(LABELS[path][0] + UNUSED, ""), LABELS[path][1], value)}


def wrong_in(card: dict, repair, load, own: dict | None = None) -> tuple[list[str], int]:
    """What of the record the card does not say, or says otherwise, and how many values were compared."""
    rows, wrong, n = rows_of(card), [], 0
    same = {table for table in ("patch_material", "cover_material") if getattr(repair, table) == repair.parent_material}
    for path, value in leaves(repair):
        table, key = path.split(".")[0], path.split(".")[-1]
        if table in same:
            path, value = f"{table}.name", "the same as the laminate's"
        if table == "cover_material" and not repair.cover_angles:
            continue
        n += 1
        row = next((t[path][0] for t in (LABELS, STACKS, WORDED) if path in t), SHAPE)
        words = ", ".join(rows[r] for r in (row, row + UNUSED) if r in rows)
        if path in LABELS and value is not None:
            ok = _found(words, LABELS[path][1], value)
            if path in ("patch_overlap_m", "cover_overlap_m") and not value:
                ok = LABELS[path][1] not in words
        elif path in STACKS:
            found = re.search(rf"\[([^\]]+)\], (\d+) (?:ply|plies), {STACKS[path][1]}", words, re.IGNORECASE)
            ok = not value if found is None else [float(a.replace("−", "-")) for a in found.group(1).split("/")] == list(value) and int(found.group(2)) == len(value)
        elif path in COUNTS:
            found = re.search(COUNTS[path], words)
            ok = bool(found) and int(found.group(1)) == value
        elif path == "step_lengths_m":
            found = re.search(r"step lengths from the widest step inward ((?:[\d.]+, )*[\d.]+) (\w+)", words)
            ok = not value if found is None else len(value) == len(found.group(1).split(", ")) and all(_near(a, found.group(2), v) for a, v in zip(found.group(1).split(", "), value))
        elif path in WORDED and value is not None:
            ok = WORDED[path][1].get(value, str(value)).lower() in words.lower() or path == "gauge_face" and repair.gauge_length_m is None
        else:  # a value the record leaves empty, or a field this reader must be taught
            ok = value is None or key == "plastic_strain" and value == 0
        wrong += [] if ok else [f"{path} = {value}: {words[:100]}"]
    said = re.search(rf"{NUMBER} (\S+) of width, (pulling|pushing)", rows.get("Load", ""))
    wrong += [] if (said is None and load is None or said and load is not None and _near(said.group(1), said.group(2), abs(load)) and (said.group(3) == "pushing") == (load < 0)) else [f"load {load}: {rows.get('Load')}"]
    return wrong, n + 1
