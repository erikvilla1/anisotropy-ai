"""The values of a library material in one line of a plan's card, each with its number and unit (ADR-0251 amendment 1). Every page that lists
"the library's" writes them here, from the dataset the run takes, so that no card names a value and leaves its number out."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from anisotropy_engine.library import library_material

STIFFNESS, STRENGTHS = ("E1", "E2", "G12", "nu12"), ("F1t", "F1c", "F2t", "F2c", "F6")


def figure(value: float) -> str:
    """A number to four figures, as a card writes a library's: "158.5"."""
    return f"{float(f'{value:.4g}'):g}" if abs(value) < 1e6 else f"{value:.4g}"


def constants_line(si: Mapping[str, float], *, shear_rule: bool = False) -> str:
    """The constants and strengths given (in SI, by the engine's names) in words: "E1 158.5 GPa, ..., nu12 0.316; strengths F1t 2501 MPa, ...".
    `shear_rule` adds what a shell takes through the thickness where nothing states it: G13 = G12 and G23 = E2 / 3."""
    parts = [f"{k} {figure(si[k] if k == 'nu12' else si[k] / 1e9)}{'' if k == 'nu12' else ' GPa'}" for k in STIFFNESS if k in si]
    if shear_rule and "G12" in si and "E2" in si:
        parts.append(f"G13 = G12 and G23 = E2 / 3 = {figure(si['E2'] / 3e9)} GPa")
    strengths = [f"{k} {figure(si[k] / 1e6)} MPa" for k in STRENGTHS if k in si]
    return ", ".join(parts) + (("; " if parts else "") + "strengths " + ", ".join(strengths) if strengths else "")


def library_line(name: str, material_id: str, dataset_id: str | None = None, *, only: Iterable[str] | None = None, shear_rule: bool = False,
                 density: bool = False) -> str:
    """What a run takes of a library material: its constants and strengths from one dataset, and that dataset's name. `only` names those the run
    takes; `density` for a run that weighs the part."""
    material = library_material(material_id, dataset_id)
    wanted = None if only is None else set(only)
    si: dict[str, Any] = {v.role: v.value for v in material.values if wanted is None or v.role in wanted}
    said = constants_line(si, shear_rule=shear_rule)
    if density and material.density_kg_per_m3 is not None:
        said += f"; density {figure(material.density_kg_per_m3)} kg/m³"
    if not any(k in si for k in STRENGTHS) and wanted is None:
        said += "; no strengths, as its record states no full set"
    return f"{name}, the library's ({material.dataset}): {said}"
