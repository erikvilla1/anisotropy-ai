"""A stepped patch repair stated as a table (a TOML file or a dict) in a unit system, and what it works out to in the same
units (ADR-0131).

    units = "mm-MPa"                 # or "SI", "US", "psi": the systems of units.py
    [parent]    library = "im7-8552" (with dataset and ply_thickness if wanted), or name, E1, E2, G12, nu12, ply_thickness;
                layup = [...]        # degrees from the load, bottom face first
    [damage]    diameter             # of the deepest cut
    [steps]     count, length, plies (the plies each step removes; 1 unless said). The length is one number, or a list of one
                length for each ledge, the steps less one, from the widest step inward, when the ledges differ
    [patch]     optional: a material as in [parent], and layup, deepest ply first. Left out, the patch is the laminate's own
                material in the angles of the plies removed. `shape = "strip"` cuts every step straight across the panel's
                whole width (ADR-0131 amendment 4); "round" unless said
    [cover]     optional: layup (lowest first) and overlap, how far the cover plies reach past the widest cut; and a material as
                in [parent] when the cover plies are not of the patch's material, with a ply thickness of their own
    [adhesive]  shear_modulus, thickness, shear_strength (optional), poisson and peel_strength (optional, for the solve),
                peel_energy and shear_energy (optional, to follow the bond until it lets go); `library`, the id of the library's
                adhesive whose published values these are (ADR-0240), for the answers to name: the numbers beside it are what is worked
    [delamination] optional (ADR-0200): where the patch's plies may part from each other, `between = "plies"` (every two of
                the patch's plies and cover plies that lie one on the other) or "groups" (only where one group lies on another,
                a step's plies and the cover plies each one group), and the law between them: `peel_stiffness` and
                `shear_stiffness` (the system's stress per length: MPa/mm in "mm-MPa" and "SI", ksi/in in "US"), `peel_strength`,
                `shear_strength`, `peel_energy` and `shear_energy` (force per length, as the adhesive's). The two stiffnesses may
                be left out together (amendment 1): the repair sets them to 50 E3 / t and 50 G13 / t of the plies beside the line
    [panel]     optional: length (along the load) and width, which the hand calculation does not use and the solve, the solid and the
                volumes need (ADR-0136 amendment 10); `held = "ends"` grips a strip at its two ends, free to bend between them, the
                length then the length free between the grips (ADR-0195); "flat", held flat on its back face, unless said.
                A gripped strip may state `gauge`, the length of a gauge centred on the repair, and `gauge_face`, "back"
                (unless said) or "front", the face it reads (ADR-0196)
    [applied]   optional: load, per unit width, tension positive

The solve of the slice (ADR-0132) needs more than the hand calculation, and a file that leaves these out is still worked by
hand: in a material's table its constants through the thickness, `nu23` alone for a unidirectional ply (E3 = E2,
G13 = G12, nu13 = nu12 and G23 = E2 / (2 (1 + nu23)) follow) or all of `E3`, `G13`, `G23`, `nu13`, `nu23`; and the
adhesive's `poisson`. The adhesive's `peel_strength`, the stress pulling the patch off that the bond can take (the
adhesive's, or the laminate's own strength through its thickness when that is lower), is optional: with it the solve
judges the peel stress, without it the peel stress is reported and not judged. To follow the bond until it lets go
(ADR-0140) the adhesive needs all of `shear_strength`, `poisson`, `peel_strength` and its two fracture energies,
`peel_energy` and `shear_energy`: the energy it takes to part a unit area of the bond by pulling it open and by sliding it,
in the unit system's force per length (N/mm in "mm-MPa", which is kJ/m^2; N/m in "SI", which is J/m^2; lb/in in "US" and
"psi"). A material typed in full may also state its ply strengths, all of `F1t`, `F1c`, `F2t`, `F2c`, `F6`,
for the check of which ply fails first; a library material brings its own. To follow the plies as they damage (ADR-0141) a
material needs its five strengths and, beside them, its four fracture energies, `fibre_tension_energy`,
`fibre_compression_energy`, `matrix_tension_energy` and `matrix_shear_energy`: the energy it takes to part a unit area of
one crack, in the same unit as the adhesive's.

A material may say how its fibres run (ADR-0197): `weave = "woven"` for a fabric, whose fibres run both ways, or "tape", a
unidirectional ply, unless said; a library material's record says it, and a table that says otherwise is refused. A woven
ply's `F2t` and `F2c` are its weft's strengths, it states all five of its constants through the thickness, and to be followed
as it damages its fracture energies are five: `fibre_tension_energy` and `fibre_compression_energy` (its warp's),
`weft_tension_energy` and `weft_compression_energy`, and `matrix_shear_energy` (a crack slid between the two).

A material may say how its shear yields and softens before any crack (ADR-0203), as a fabric's resin does, for following the
plies as they damage, in two groups, each all or none (amendment 1): how it yields, `shear_yield`, `shear_hardening`
(stresses) and `shear_hardening_power`; how it softens, `shear_damage_onset` (a stress), `shear_damage_rate` and
`shear_damage_most` (at most 1). A ply with only the first yields and never softens; one with only the second softens and
never yields. The effective shear stress yields at shear_yield and
hardens as shear_yield + shear_hardening e^power, e the plastic shear strain so far; the shear damage begins at
shear_damage_onset and grows as min(rate ln(r), most), r the largest effective stress so far over the onset.

A patch bonded on top over a hole (ADR-0131 amendment 1) says so and states its patch in full:

    kind = "external"                # "flush", the stepped cut above, unless said
    [damage]    diameter             # of the hole
    [steps]     count, length, plies (the patch plies of each step; 1 unless said)
    [patch]     layup (from the ply on the laminate upward), overlap (how far the shortest plies reach past the hole's
                edge) and shape ("round", unless said, or "strip", a band across the panel's width); a material as in [parent] when it
                is not the laminate's
    no [cover]

Nothing is guessed: a missing value, an unknown key or an unknown unit system is refused (ADR-0003).
"""

from __future__ import annotations

import re

from ..lamina import Lamina, Strengths
from ..library import library_material
from ..units import UNIT_SYSTEMS
from .description import DELAMINATION_PLACES, PATCH_SHAPES, POCKET_FILLS, REPAIR_KINDS, WEAVES, Delamination, PlyEnergies, PlyShear, PocketResin, Repair, RepairError, RepairMaterial, ThroughThickness, tape_through_thickness
from .lap_file import lap_report
from .patch_lap import lap_steps, repair_lap
from .ranges import at_ends, check_ranges
from .section import areas, bond_lengths, check_regions, interfaces, regions, volumes
from .solid import shear_held
from .step_lap import Adhesive

TABLES = ("parent", "damage", "steps", "patch", "pocket", "cover", "adhesive", "delamination", "panel", "applied", "range")
DELAMINATION_LAW = ("peel_stiffness", "shear_stiffness", "peel_strength", "shear_strength", "peel_energy", "shear_energy")
TYPED_MATERIAL = ("name", "E1", "E2", "G12", "nu12", "ply_thickness")
THROUGH = ("E3", "G13", "G23", "nu13", "nu23")  # a ply's constants through the thickness, for the solve of the slice (ADR-0132)
STRENGTHS = ("F1t", "F1c", "F2t", "F2c", "F6")
# a ply's fracture energies, for following the plies as they damage (ADR-0141): the energy to part a unit area of one crack
ENERGIES = ("fibre_tension_energy", "fibre_compression_energy", "matrix_tension_energy", "matrix_shear_energy")
# a woven ply's (ADR-0197): its warp's and its weft's breaks, each pulled and crushed, and a crack slid between them
WOVEN_ENERGIES = ("fibre_tension_energy", "fibre_compression_energy", "weft_tension_energy", "weft_compression_energy", "matrix_shear_energy")
EVERY_ENERGY = tuple(dict.fromkeys(ENERGIES + WOVEN_ENERGIES))
# how a ply's shear yields and softens, for following the plies as they damage (ADR-0203): three stresses and three numbers
SHEAR_LAW = ("shear_yield", "shear_hardening", "shear_hardening_power", "shear_damage_onset", "shear_damage_rate", "shear_damage_most")
# the values that may be stated with a low and a high (ADR-0141 amendment 14): what a test measures with scatter, or nobody measured
RANGED = frozenset(f"{table}.{key}" for tables, keys in (
    (("adhesive",), ("shear_modulus", "thickness", "shear_strength", "peel_strength", "peel_energy", "shear_energy")),
    (("parent", "patch", "cover"), STRENGTHS + EVERY_ENERGY), (("delamination",), DELAMINATION_LAW[2:])) for table in tables for key in keys)


def _keys(table: object, where: str, required: set[str], optional: set[str] = frozenset()) -> dict:
    if not isinstance(table, dict):
        raise RepairError(f"The repair needs [{where}], a table of values")
    missing = sorted(required - set(table))
    unknown = sorted(set(table) - required - optional)
    if missing:
        raise RepairError(f"[{where}] is missing: {', '.join(missing)}")
    if unknown:
        raise RepairError(f"[{where}] has values a repair does not read: {', '.join(unknown)}")
    return table


def _through(table: dict, where: str, lamina: Lamina, si, woven: bool = False) -> ThroughThickness | None:
    """A material's constants through the thickness: none stated, `nu23` alone (a unidirectional ply), or all five. A woven
    ply's do not follow from its plane's, so it states all five (ADR-0197)."""
    stated = [key for key in THROUGH if key in table]
    if not stated:
        return None
    if woven and len(stated) != len(THROUGH):
        raise RepairError(f"[{where}]: a woven ply's constants through the thickness do not follow from its plane's: give all of "
                          f"{', '.join(THROUGH)}; the table gives {', '.join(stated)}")
    for key in ("nu13", "nu23"):
        if key in table and (isinstance(table[key], bool) or not isinstance(table[key], (int, float))):
            raise RepairError(f"[{where}]: {key} must be a number, got {table[key]!r}")
    try:
        if stated == ["nu23"]:
            return tape_through_thickness(lamina, table["nu23"])
        if len(stated) == len(THROUGH):
            return ThroughThickness(E3=si(table["E3"], "modulus"), G13=si(table["G13"], "modulus"), G23=si(table["G23"], "modulus"),
                                    nu13=table["nu13"], nu23=table["nu23"])
    except RepairError as error:
        raise RepairError(f"[{where}]: {error}") from error
    raise RepairError(f"[{where}]: through the thickness, give nu23 alone (a unidirectional ply) or all of {', '.join(THROUGH)}; "
                      f"the table gives {', '.join(stated)}")


def _energies(table: dict, where: str, si, woven: bool = False) -> PlyEnergies | None:
    """A ply's fracture energies when the table states them: a unidirectional ply's four, or a woven ply's five
    (ADR-0197). All of them or none, as the strengths are."""
    names, other = (WOVEN_ENERGIES, "a unidirectional") if woven else (ENERGIES, "a woven")
    foreign = [key for key in EVERY_ENERGY if key in table and key not in names]
    if foreign:
        raise RepairError(f"[{where}]: {', '.join(foreign)} {'is' if len(foreign) == 1 else 'are'} {other} ply's; this ply's fracture "
                          f"energies are {', '.join(names)}")
    stated = [key for key in names if key in table]
    if not stated:
        return None
    if len(stated) != len(names):
        raise RepairError(f"[{where}]: give all of the ply's fracture energies {', '.join(names)} or none; the table gives "
                          f"{', '.join(stated)}")
    try:
        values = {key[: -len("_energy")]: si(table[key], "N", "fracture energy") for key in names}
        return PlyEnergies(**({"matrix_tension": None} if woven else {}), **values)
    except RepairError as error:
        raise RepairError(f"[{where}]: {error}") from error


def _shear(table: dict, where: str, si) -> PlyShear | None:
    """How a ply's shear yields and softens when the table states it (ADR-0203 amendment 1): its yield (the first three
    names) and its damage (the last three), each all or none, either or both."""
    stated = [key for key in SHEAR_LAW if key in table]
    if not stated:
        return None
    for group, what in ((SHEAR_LAW[:3], "yields"), (SHEAR_LAW[3:], "softens")):
        given = [key for key in group if key in table]
        if given and len(given) != len(group):
            raise RepairError(f"[{where}]: give all of {', '.join(group)} for a ply whose shear {what}, or none; the table gives "
                              f"{', '.join(given)}")
    try:
        stress = {key: si(table[key], "stress") for key in ("shear_yield", "shear_hardening", "shear_damage_onset") if key in table}
        return PlyShear(stress.get("shear_yield"), stress.get("shear_hardening"), table.get("shear_hardening_power"),
                        stress.get("shear_damage_onset"), table.get("shear_damage_rate"), table.get("shear_damage_most"))
    except RepairError as error:
        raise RepairError(f"[{where}]: {error}") from error


def _weave(table: dict, where: str, record=None) -> str:
    """How a material's fibres run: as its library record says, or as the table states it (a tape unless said, ADR-0197)."""
    stated = table.get("weave")
    if stated is not None and stated not in WEAVES:
        raise RepairError(f"[{where}]: weave is one of {', '.join(WEAVES)}, got {stated!r}")
    if record is None:
        return stated or "tape"
    found = "woven" if record.woven else "tape"
    if stated is not None and stated != found:
        raise RepairError(f"[{where}]: the library record of {table['library']!r} is {record.architecture or 'a unidirectional ply'}, "
                          f"so its weave is {found!r}, not {stated!r}")
    return found


def _material(table: dict, where: str, si) -> RepairMaterial:
    """A library material by its id (its ply thickness may be replaced by a typed one), or one typed in full; either with
    its constants through the thickness when the table states them."""
    if "library" in table:
        try:
            record = library_material(table["library"], table.get("dataset"))
        except ValueError as error:
            raise RepairError(f"[{where}]: {error}") from error
        thickness = si(table["ply_thickness"], "length") if "ply_thickness" in table else record.ply_thickness_m
        if thickness is None:
            raise RepairError(f"[{where}]: the library record of {table['library']!r} has no ply thickness; give ply_thickness")
        name, lamina, weave = record.name, record.lamina, _weave(table, where, record)
    else:
        strengths = [key for key in STRENGTHS if key in table]
        if strengths and len(strengths) != len(STRENGTHS):
            raise RepairError(f"[{where}]: give all of the ply strengths {', '.join(STRENGTHS)} or none; the table gives {', '.join(strengths)}")
        try:
            lamina = Lamina(E1=si(table["E1"], "modulus"), E2=si(table["E2"], "modulus"), G12=si(table["G12"], "modulus"), nu12=table["nu12"],
                            strengths=Strengths(**{key: si(table[key], "stress") for key in STRENGTHS}) if strengths else None)
        except ValueError as error:
            raise RepairError(f"[{where}]: the ply constants E1, E2, G12 and nu12 and the strengths do not make a material: {error}") from error
        name, thickness, weave = table["name"], si(table["ply_thickness"], "length"), _weave(table, where)
    woven = weave == "woven"
    try:
        return RepairMaterial(name, lamina, thickness, _through(table, where, lamina, si, woven), _energies(table, where, si, woven), weave,
                              _shear(table, where, si))
    except RepairError as error:
        raise error if str(error).startswith(f"[{where}]") else RepairError(f"[{where}]: {error}") from error


def _material_keys(table: object, where: str, also: set[str], optional: set[str] = frozenset()) -> dict:
    """The keys of a table that names a material: by the library, or typed in full, never half of each."""
    if isinstance(table, dict) and "library" in table:
        return _keys(table, where, {"library"} | also, {"dataset", "ply_thickness", "weave"} | set(THROUGH) | set(EVERY_ENERGY) | set(SHEAR_LAW) | optional)
    return _keys(table, where, set(TYPED_MATERIAL) | also, {"weave"} | set(THROUGH) | set(STRENGTHS) | set(EVERY_ENERGY) | set(SHEAR_LAW) | optional)


def repair_from_dict(data: dict) -> tuple[Repair, float | None]:
    """The repair a table states, and its load per unit width in N/m when one is stated."""
    if not isinstance(data, dict):
        raise RepairError("A repair is a table of values")
    units = data.get("units")
    if units not in UNIT_SYSTEMS:
        raise RepairError(f"units must be one of {', '.join(UNIT_SYSTEMS)}, got {units!r}")
    unknown = sorted(set(data) - set(TABLES) - {"units", "title", "source", "kind"})
    if unknown:
        raise RepairError(f"The repair has tables it does not read: {', '.join(unknown)}")
    if "range" in data:
        check_ranges(data["range"], data, RANGED)
        for which, end in enumerate(("low", "high")):
            try:
                repair_from_dict(at_ends(data, which))
            except RepairError as error:
                raise RepairError(f"[range]: with its {end} values the repair cannot be read: {error}") from error
    system = UNIT_SYSTEMS[units]

    def si(value, quantity, called=None):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise RepairError(f"A {called or (quantity if quantity != 'N' else 'load')} must be a number, got {value!r}")
        return value * system[quantity][0]

    parent = _material_keys(data.get("parent"), "parent", {"layup"})
    damage = _keys(data.get("damage"), "damage", {"diameter"})
    steps = _keys(data.get("steps"), "steps", {"count", "length"}, {"plies"})
    stated = _keys(data.get("adhesive"), "adhesive", {"shear_modulus", "thickness"}, {"shear_strength", "poisson", "peel_strength", "peel_energy", "shear_energy", "library"})
    panel = _keys(data.get("panel", {}), "panel", set(), {"length", "width", "held", "gauge", "gauge_face"})
    if "gauge_face" in panel and "gauge" not in panel:
        raise RepairError("[panel]: gauge_face says which face a gauge reads, and no gauge length is stated")
    try:
        adhesive = Adhesive(si(stated["shear_modulus"], "stress"), si(stated["thickness"], "length"),
                            si(stated["shear_strength"], "stress") if "shear_strength" in stated else None,
                            poisson_ratio=stated.get("poisson"),
                            peel_strength_pa=si(stated["peel_strength"], "stress") if "peel_strength" in stated else None,
                            peel_energy_j_m2=si(stated["peel_energy"], "N", "fracture energy") if "peel_energy" in stated else None,
                            shear_energy_j_m2=si(stated["shear_energy"], "N", "fracture energy") if "shear_energy" in stated else None)
    except ValueError as error:
        raise RepairError(f"[adhesive]: {error}") from error
    kind = data.get("kind", "flush")
    if kind not in REPAIR_KINDS:
        raise RepairError(f"kind must be one of {', '.join(REPAIR_KINDS)}, got {kind!r}")
    patch_material = patch_angles = None
    patch_overlap, patch_shape = 0.0, "round"
    if kind == "external":
        if "cover" in data:
            raise RepairError("An external patch has no [cover]: its longest plies are its first step")
        patch = data.get("patch")
        if not isinstance(patch, dict):
            raise RepairError("An external repair needs [patch]: its layup and overlap")
        own = {"layup", "overlap"}
        if set(patch) <= own | {"shape"}:  # the laminate's material
            _keys(patch, "patch", own, {"shape"})
        else:
            patch_material = _material(_material_keys(patch, "patch", own, {"shape"}), "patch", si)
        patch_shape = patch.get("shape", "round")
        if patch_shape not in PATCH_SHAPES:
            raise RepairError(f"[patch]: shape must be one of {', '.join(PATCH_SHAPES)}, got {patch_shape!r}")
        patch_angles, patch_overlap = patch["layup"], si(patch["overlap"], "length")
    elif "patch" in data:
        patch = data["patch"]
        if isinstance(patch, dict) and "shape" in patch:  # a flush strip (ADR-0131 amendment 4)
            if patch["shape"] not in PATCH_SHAPES:
                raise RepairError(f"[patch]: shape must be one of {', '.join(PATCH_SHAPES)}, got {patch['shape']!r}")
            patch_shape, patch = patch["shape"], {key: value for key, value in patch.items() if key != "shape"}
        if not isinstance(patch, dict) or set(patch) <= {"layup"}:  # the laminate's material, in the patch's own angles when listed
            patch_angles = _keys(patch, "patch", set(), {"layup"}).get("layup")
        else:
            patch = _material_keys(patch, "patch", set(), {"layup"})
            patch_material, patch_angles = _material(patch, "patch", si), patch.get("layup")
    cover_angles, cover_overlap, cover_material = (), 0.0, None
    if "cover" in data:
        cover = data["cover"]
        if isinstance(cover, dict) and set(cover) <= {"layup", "overlap"}:  # the patch's material
            cover = _keys(cover, "cover", {"layup", "overlap"})
        else:  # a material of its own (ADR-0131 amendment 3)
            cover = _material_keys(cover, "cover", {"layup", "overlap"})
            cover_material = _material(cover, "cover", si)
        cover_angles, cover_overlap = cover["layup"], si(cover["overlap"], "length")
    step_length, step_lengths = _step_lengths(steps["length"], si)
    pocket = _pocket(data.get("pocket"), si) if "pocket" in data else None
    delamination = _delamination(data.get("delamination"), system) if "delamination" in data else None
    load = None
    if "applied" in data:
        load = si(_keys(data["applied"], "applied", {"load"})["load"], "N")
    parent_material = _material(parent, "parent", si)
    try:
        repair = Repair(
            parent_material=parent_material, parent_angles=parent["layup"], damage_diameter_m=si(damage["diameter"], "length"),
            steps=steps["count"], step_length_m=step_length, plies_per_step=steps.get("plies", 1), adhesive=adhesive,
            panel_length_m=si(panel["length"], "length") if "length" in panel else None,
            panel_width_m=si(panel["width"], "length") if "width" in panel else None, patch_material=patch_material,
            patch_angles=patch_angles, cover_angles=cover_angles, cover_overlap_m=cover_overlap, kind=kind, patch_overlap_m=patch_overlap,
            patch_shape=patch_shape, step_lengths_m=step_lengths, cover_material=cover_material, panel_held=panel.get("held", "flat"),
            gauge_length_m=si(panel["gauge"], "length", "gauge length") if "gauge" in panel else None, gauge_face=panel.get("gauge_face", "back"),
            pocket=pocket, delamination=delamination,
        )
        check_regions(repair)
    except RepairError as error:
        raise RepairError(_lengths_as_written(str(error), system)) from error
    return repair, load


def _pocket(table: object, si) -> PocketResin | None:
    """[pocket]: what fills the deepest step (ADR-0199). `fill = "patch"` is what every step holds unless said, and states
    nothing else; `fill = "resin"` states the resin cast into it: its Young's modulus `E`, its Poisson's ratio `nu`, and its
    `name` when one is given."""
    if not isinstance(table, dict) or "fill" not in table:
        raise RepairError("[pocket]: say what fills the deepest step: fill = \"resin\" with the resin's E and nu, or fill = \"patch\"")
    if table["fill"] not in POCKET_FILLS:
        raise RepairError(f"[pocket]: fill must be one of {', '.join(POCKET_FILLS)}, got {table['fill']!r}")
    if table["fill"] == "patch":
        _keys(table, "pocket", {"fill"})
        return None
    stated = _keys(table, "pocket", {"fill", "E", "nu"}, {"name"})
    try:
        return PocketResin(si(stated["E"], "modulus", "Young's modulus"), stated["nu"], stated.get("name", "Resin"))
    except RepairError as error:
        raise RepairError(f"[pocket]: {error}") from error


def _delamination(table: object, system: dict) -> Delamination:
    """[delamination]: where the patch's plies may part from each other (ADR-0200), and the law between them. The two
    stiffnesses are stated together or left out together (amendment 1: the repair then sets them from the plies beside the
    line). A fracture energy under the energy the law holds at its strength is refused with the least it may be, in the
    file's units."""
    stiffness = DELAMINATION_LAW[:2]
    stated = _keys(table, "delamination", {"between", *DELAMINATION_LAW[2:]}, set(stiffness))
    if stated["between"] not in DELAMINATION_PLACES:
        raise RepairError(f"[delamination]: between must be one of {', '.join(DELAMINATION_PLACES)}, got {stated['between']!r}")
    given = [key for key in stiffness if key in stated]
    if len(given) == 1:
        raise RepairError(f"[delamination]: give both {stiffness[0]} and {stiffness[1]}, or leave both out and the repair sets them from "
                          f"the plies beside the line; the table gives {given[0]}")
    scale = {"stiffness": system["stress"][0] / system["length"][0], "strength": system["stress"][0], "energy": system["N"][0]}
    values = {}
    for key in DELAMINATION_LAW:
        if key not in stated:
            values[key] = None
            continue
        value = stated[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not value > 0:
            raise RepairError(f"[delamination]: {key} must be a positive number, got {value!r}")
        values[key] = value * scale[key.split("_")[1]]
    for mode in ("peel", "shear") if given else ():
        least = values[f"{mode}_strength"] ** 2 / (2 * values[f"{mode}_stiffness"])
        if not values[f"{mode}_energy"] > least:
            raise RepairError(f"[delamination]: {mode}_energy is under the energy the plies hold when they reach their {mode} strength: "
                              f"it must be above {least / system['N'][0]:.4g} {system['N'][1]}")
    try:
        return Delamination(stated["between"], values["peel_stiffness"], values["shear_stiffness"], values["peel_strength"],
                            values["shear_strength"], values["peel_energy"], values["shear_energy"])
    except RepairError as error:  # pragma: no cover - every check is made above, in the file's units
        raise RepairError(f"[delamination]: {error}") from error


def delamination_report(repair: Repair, units: str) -> dict | None:
    """Where the patch's plies may part and the law between them (ADR-0200), in a unit system: the law's six numbers, with their
    units, the stiffnesses as stated or as the repair sets them (`stiffness_set`, amendment 1), and every length where two plies
    may part. None when the repair says nothing of it."""
    law = repair.delamination
    if law is None:
        return None
    system = UNIT_SYSTEMS[units]
    length, stress, force = system["length"], system["stress"], system["N"]
    peel_k, shear_k = repair.delamination_stiffness()
    return {"between": law.between, "stiffness_set": not law.stated_stiffness, "units": {"stiffness": f"{stress[1]}/{length[1]}", "strength": stress[1], "energy": force[1], "length": length[1]},
            "peel_stiffness": peel_k / (stress[0] / length[0]), "shear_stiffness": shear_k / (stress[0] / length[0]),
            "peel_strength": law.peel_strength_pa / stress[0], "shear_strength": law.shear_strength_pa / stress[0],
            "peel_energy": law.peel_energy_j_m2 / force[0], "shear_energy": law.shear_energy_j_m2 / force[0],
            "interfaces": [{"name": one.name, "r0": one.r0 / length[0], "r1": one.r1 / length[0], "z": one.z / length[0]} for one in interfaces(repair)]}


def _step_lengths(stated, si) -> tuple[float, tuple[float, ...]]:
    """[steps] length: one number, the length of every ledge; or a list, one length for each ledge from the widest step inward
    (ADR-0131 amendment 3), whose shortest is the step length the description's checks use."""
    if isinstance(stated, (list, tuple)):
        if not stated:
            raise RepairError("[steps] length: give one length, or a list of one length for each ledge")
        lengths = tuple(si(value, "length", "step length") for value in stated)
        return min(lengths), lengths
    return si(stated, "length", "step length"), ()


METRES = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?(?:e[-+]?\d+)?) m\b")


def _lengths_as_written(words: str, system: dict) -> str:
    """A refusal's lengths in the file's unit (ADR-0131 amendment 2). The repair's own checks work in SI and say their sizes in metres
    (ADR-0002); an engineer who wrote 60 mm, or 2.4 in, reads the refusal in the unit they wrote."""
    scale, unit = system["length"]
    return METRES.sub(lambda found: f"{float(found.group(1)) / scale:.4g} {unit}", words)


def repair_report(repair: Repair, units: str, load_n_per_m: float | None = None) -> dict:
    """What the repair works out to, in a unit system: its sizes, every rectangle of the slice, the areas and volumes of
    each kind of part, the bondline's lengths, the steps of its lap and, when a load is given, the lap's answer; with none, the load
    at the adhesive's elastic limit where its strength is stated."""
    if units not in UNIT_SYSTEMS:
        raise RepairError(f"units must be one of {', '.join(UNIT_SYSTEMS)}, got {units!r}")
    system = UNIT_SYSTEMS[units]
    length, modulus = system["length"][0], system["modulus"][0]
    steps, names, continues = lap_steps(repair)
    report = {
        "units": {"length": system["length"][1], "area": f"{system['length'][1]}^2", "volume": f"{system['length'][1]}^3",
                  "modulus": system["modulus"][1], "force": system["N"][1], "stress": system["stress"][1]},
        "kind": repair.kind,
        "patch_shape": repair.patch_shape,
        "panel_held": repair.panel_held,
        "gauge": None if repair.gauge_length_m is None else {"length": repair.gauge_length_m / length, "face": repair.gauge_face},
        "pocket": None if repair.pocket is None else {"fill": "resin", "name": repair.pocket.name, "E": repair.pocket.modulus_pa / modulus,
                                                      "nu": repair.pocket.poisson_ratio},
        "delamination": delamination_report(repair, units),
        "sizes": {
            "thickness": repair.thickness_m / length, "patch_thickness": repair.patch_thickness_m / length,
            "depth": repair.depth_m / length, "through": repair.through,
            "plies_removed": repair.plies_removed, "plies_left": repair.plies - repair.plies_removed,
            "cut_radii": [repair.cut_radius_m(step) / length for step in range(1, repair.steps + 1)],
            "patch_diameter": 2 * repair.patch_radius_m / length, "repair_diameter": 2 * repair.cover_radius_m / length,
        },
        "patch_layup": list(repair.patch_angles),
        "regions": [{"kind": r.kind, "name": r.name, "r0": r.r0 / length, "r1": r.r1 / length, "z0": r.z0 / length, "z1": r.z1 / length,
                     "angle": r.angle_deg, "step": r.step} for r in regions(repair)],
        "areas": {kind: value / length**2 for kind, value in areas(repair).items()},
        "volumes": {kind: value / length**3 for kind, value in volumes(repair).items()},
        "bond_lengths": {name: value / length for name, value in bond_lengths(repair).items()},
        "lap": {
            "ends_at_the_middle": continues,
            "steps": [{"name": name, "length": step.length_m / length, "patch_thickness": step.outer_thickness_m / length,
                       "patch_modulus": step.outer_modulus_pa / modulus, "laminate_thickness": step.inner_thickness_m / length,
                       "laminate_modulus": step.inner_modulus_pa / modulus} for name, step in zip(names, steps)],
        },
    }
    if load_n_per_m is not None:
        report["lap"]["load"] = load_n_per_m / system["N"][0]
        report["lap"]["answer"] = lap_report(repair_lap(repair, load_n_per_m), units)
    elif repair.adhesive.shear_strength_pa is not None:  # the model is linear, so the load at the elastic limit needs no load stated
        report["lap"]["elastic_limit_load"] = lap_report(repair_lap(repair, 1.0), units)["elastic_limit_load"]
    # what the answer leaves out, a sentence each (ADR-0141 amendments 11 and 12)
    left = [words for words, so in ((PUSHED, load_n_per_m is not None and load_n_per_m < 0), (UNBALANCED, not balanced(repair))) if so]
    if left:
        report["not_checked"] = left
    return report


def repair_views(repair: Repair, units: str, load_n_per_m: float | None = None, points_per_step: int = 41) -> dict:
    """What a page draws beside the slice's rectangles (ADR-0135), in a unit system: the half panel's length (None where it is not stated), the lap's reach
    from the repair's middle, every step boundary of the lap and, when a load is given, the hand calculation's shear stress
    in the adhesive and the patch's force along the lap. `r` is the distance from the repair's middle, as in the
    rectangles, so the curve runs from the repair's edge inward; each step has `points_per_step` points with both its ends."""
    if units not in UNIT_SYSTEMS:
        raise RepairError(f"units must be one of {', '.join(UNIT_SYSTEMS)}, got {units!r}")
    system = UNIT_SYSTEMS[units]
    length, stress, force = system["length"][0], system["stress"][0], system["N"][0]
    steps, names, _ = lap_steps(repair)
    outer = repair.patch_radius_m if repair.external else repair.cover_radius_m
    boundaries, r = [{"name": "Edge of the repair", "r": outer / length}], outer
    for name, step in zip(names, steps):
        r -= step.length_m
        boundaries.append({"name": name, "r": (r if r > 1e-9 * outer else 0.0) / length})  # the steps' sum ends at the middle but for rounding
    views = {"half_length": None if repair.panel_length_m is None else repair.panel_length_m / 2 / length, "outer": outer / length, "boundaries": boundaries}
    if load_n_per_m is not None:
        x, shear, patch_force = repair_lap(repair, load_n_per_m).distribution(points_per_step)
        views["lap"] = {"r": [max(float(outer - value), 0.0) / length for value in x], "shear": [float(value) / stress for value in shear],
                        "patch_force": [float(value) / force for value in patch_force]}
    return views


def _ply_materials(repair: Repair) -> list[tuple[RepairMaterial, str, str]]:
    """Each ply material of the repair once, with its table in the repair file and its name in words: the laminate's,
    the patch's when it is its own, and the cover's when the cover plies have their own (ADR-0131 amendment 3)."""
    materials = [(repair.parent_material, "parent", "the laminate ply's")]
    if repair.patch_material is not repair.parent_material:
        materials.append((repair.patch_material, "patch", "the patch ply's"))
    cover = repair.cover_material
    if cover is not None and all(cover is not material for material, _, _ in materials):
        materials.append((cover, "cover", "the cover ply's"))
    return materials


def solve_needs(repair: Repair, load_n_per_m: float | None = None) -> list[dict]:
    """What the solve of the slice (ADR-0132) still needs that the hand calculation does not, each with the place in the
    repair file where it is stated and the need in words, to follow "needs"; empty when the slice can be solved."""
    needs = []

    def through(material: RepairMaterial, table: str, whose: str) -> None:
        if material.through is None and material.woven:
            needs.append({"path": f"{table}.E3", "words": f"{whose} constants through the thickness, all of {', '.join(THROUGH)} for a woven ply"})
        elif material.through is None:
            needs.append({"path": f"{table}.nu23", "words": f"{whose} constants through the thickness: nu23 for a unidirectional ply, or all of "
                                                            f"{', '.join(THROUGH)}"})

    for material, table, whose in _ply_materials(repair):
        through(material, table, whose)
    if repair.adhesive.poisson_ratio is None:
        needs.append({"path": "adhesive.poisson", "words": "the adhesive's Poisson's ratio"})
    if repair.panel_length_m is None:
        needs.append({"path": "panel.length", "words": "the panel's length along the load"})
    if load_n_per_m is None or load_n_per_m == 0:
        needs.append({"path": "applied.load", "words": "a load per unit width that is not zero"})
    return needs


# Said of a pushed repair where a run follows it to its end (ADR-0141 amendment 11): words that follow "needs"
A_PULL = {"path": "applied.load", "words": "a pull, since this run follows a pull alone and the load stated is a push, under which "
                                           "plies can crush and the panel can buckle first"}
PUSHED = "The load is a push, and whether the panel buckles before it is reached was not checked."
# A laminate with more plies at an angle than at its opposite shears as it is pulled; the hand calculation lets it, and every slice holds it
# from that (`far_field`), which its plies could only take with a force along the panel's sides that nothing gives (ADR-0141 amendment 12).
A_BALANCED = {"path": "laminate.layup", "words": "a balanced laminate, with as many plies at each angle as at its opposite, since this run "
                                                "keeps the laminate from shearing, and one that is not balanced shears as it is pulled and carries less"}
UNBALANCED = ("The laminate is not balanced, so it shears as it is pulled. The hand calculation lets it; the solved slice keeps it from "
              "shearing, as if it were stiffer than it is.")
SHEAR_HELD = 1.01  # an unbalanced laminate is one this much stiffer kept from shearing than free (`solid.shear_held`)


def balanced(repair: Repair) -> bool:
    """Whether keeping the laminate from shearing in its plane changes its stiffness along the load by next to nothing. A repair whose
    plies lack a constant this needs is not judged: the runs ask for the constant first."""
    try:
        return shear_held(repair) < SHEAR_HELD
    except RepairError:
        return True


def ply_needs(repair: Repair, load_n_per_m: float | None = None) -> list[dict]:
    """What following the plies as they damage (ADR-0141) still needs, as `solve_needs` words it; empty when they can be
    followed. It needs what following the bond does, and of every ply material its five strengths and its four fracture
    energies; and, as `bond_needs`, a load that pulls."""
    needs = bond_needs(repair, load_n_per_m)
    for material, table, whose in _ply_materials(repair):
        if material.lamina.strengths is None:
            needs.append({"path": f"{table}.F1t", "words": f"{whose} strengths, all of {', '.join(STRENGTHS)}"})
        if material.energies is None:
            names = WOVEN_ENERGIES if material.woven else ENERGIES
            needs.append({"path": f"{table}.{names[0]}", "words": f"{whose} fracture energies, all of {', '.join(names)}"})
    return needs


def bond_needs(repair: Repair, load_n_per_m: float | None = None) -> list[dict]:
    """What following the bond until it lets go (ADR-0140) still needs, as `solve_needs` words it; empty when it can be
    followed. It needs what the solve of the slice does, but no load (the load is what it finds), and the adhesive's six
    numbers whole: its two strengths and its two fracture energies beside the stiffness. The run raises a pull, so a
    repair whose stated load (`load_n_per_m`) is a push is not followed: a pull's load is not a pushed repair's answer. Nor is one
    in a laminate that is not balanced (`balanced`)."""
    needs = solve_needs(repair, 1.0)
    if load_n_per_m is not None and load_n_per_m < 0:
        needs.append(dict(A_PULL))
    if not balanced(repair):
        needs.append(dict(A_BALANCED))
    adhesive = repair.adhesive
    for value, key, words in ((adhesive.shear_strength_pa, "shear_strength", "the adhesive's shear strength"),
                              (adhesive.peel_strength_pa, "peel_strength", "the bond's peel strength"),
                              (adhesive.peel_energy_j_m2, "peel_energy", "the bond's fracture energy in peel"),
                              (adhesive.shear_energy_j_m2, "shear_energy", "the bond's fracture energy in shear")):
        if value is None:
            needs.append({"path": f"adhesive.{key}", "words": words})
    return needs
