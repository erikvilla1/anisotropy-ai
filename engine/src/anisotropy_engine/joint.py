"""A bonded joint stated by the engineer and worked by hand (ADR-0184): two adherends bonded along a stepped lap, solved on the
stepped lap's shear-lag model of ADR-0130 for each adhesive stated, one at a time.

    units = "mm-MPa"                 # or "SI", "US", "psi": the systems of units.py
    [adherends.load_in]   modulus, name (optional)    # the adherend the load comes in through; it ends at the joint's far end
    [adherends.load_out]  modulus, name (optional)    # the adherend the load leaves through; its tip is at the joint's start
                          layup and a ply material (optional): see "The plies" below
    [[steps]]   length, load_in_thickness, load_out_thickness, load_in_modulus (optional), load_out_modulus (optional),
                load_in_layup, load_out_layup (optional)
    [check]     criterion (optional), f12_star (optional)   # how the adherends' plies are checked
    [[adhesives]]  shear_modulus, thickness, shear_strength (optional), name (optional)
    [applied]   load (optional)      # per unit width, tension positive
    [stations]  divisions (optional) # equal parts of every step whose ends are reported; 1, the steps' ends alone, when not stated
                at (optional)        # places reported besides, each {step, fraction} (0 its start, 1 its end) or {x, unit (optional)}

x runs along the joint from its start, where the load-out adherend's tip is and the load-in adherend carries the whole load, to
its far end, where the load-in adherend ends and the load-out adherend carries it all. The steps are listed from x = 0. In the
lap's own terms (`step_lap`), the load-out adherend is the outer one and the load-in adherend the inner one. A modulus is the
adherend's along the load: an isotropic metal's Young's modulus, or a laminate's in-plane modulus as a whole. A step's own
modulus, where it is stated, replaces the adherend's in that step.

Each adhesive is answered under the load stated, and at its own elastic limit load when its shear strength is stated: the model
is linear, so the shear stress and the forces at that load are those under any load scaled by the same factor. The answer
gives, for each, the largest shear stress and its place, the shear stress at the stations (both ends of every step and the
points that divide each step into `divisions` equal parts), each adherend's force at every step boundary, the load each step's
adhesive passes from the load-in adherend to the load-out one, the shear stress and both forces at each place asked for (`at`),
and the shear stress at 24 equal parts of every step to draw it by.

The plies (ADR-0184 amendment 6). An adherend of plies states its `layup` (degrees from the load, bottom face first, the whole
adherend) and its ply material: `library` (with `dataset` and `ply_thickness` if wanted), or `E1`, `E2`, `G12`, `nu12` and
`ply_thickness` typed, with all of the strengths `F1t`, `F1c`, `F2t`, `F2c`, `F6` or none (a library material brings its own). A step
whose adherend is not the whole layup states the plies it holds there (`load_in_layup`, `load_out_layup`); a step that states none
holds the whole layup, and its thickness must be that layup's, within 1 %, or it is refused in words. With plies, the adherend's
modulus may be left out: each step's is then its plies' own along the load. Each step's plies are checked at both of its ends under
the adherend's force there, by `[check] criterion` (maximum stress unless stated; Tsai-Wu needs `f12_star`), the adherend held flat as
the lap holds it: the strength ratio of every ply, and the first ply to reach a strength with the load it does so at, which is the
load stated times its strength ratio (the model is linear). Not covered beside what follows: the bending from the load path's offset
and the stress through the plies' thickness, which load the plies at the bondline's ends.

The model is elastic: the adhesive only shears, uniformly through its thickness, and the adherends only stretch. Not covered:
peel and the bending from the load path's offset, a yielding adhesive, the stress concentration at the bondline's ends through
its thickness, residual stresses, and any change across the width (ADR-0130). Nothing is guessed: a missing value, an unknown
key or an unknown unit system is refused (ADR-0003).
"""

import copy
import math
import re

import numpy as np

from .failure import CRITERIA, check_criterion, scaled_strength_ratios
from .lamina import Lamina, Strengths
from .laminate import Ply, abd_matrices
from .library import library_material
from .repair.step_lap import Adhesive, Step, StepLap, elastic_limit_load, step_lap
from .rotation import stress_transformation, transformed_reduced_stiffness
from .units import UNIT_SYSTEMS, to_si, units_of

ADHEREND_KEYS = {"modulus": "modulus", "name": None}
STEP_KEYS = {"length": "length", "load_in_thickness": "length", "load_out_thickness": "length", "load_in_modulus": "modulus",
             "load_out_modulus": "modulus"}
STEP_REQUIRED = {"length", "load_in_thickness", "load_out_thickness"}
ADHESIVE_KEYS = {"shear_modulus": "stress", "thickness": "length", "shear_strength": "stress", "name": None}
TOP_KEYS = {"units", "adherends", "steps", "adhesives", "applied", "stations", "check"}
# An adherend of plies (amendment 6): its ply material, by the library or typed, and its layup; each value's quantity, None for words
PLY_MATERIAL_KEYS = {"library": None, "dataset": None, "ply_thickness": "length", "E1": "modulus", "E2": "modulus", "G12": "modulus", "nu12": None,
                     "F1t": "stress", "F1c": "stress", "F2t": "stress", "F2c": "stress", "F6": "stress"}
STRENGTH_KEYS = ("F1t", "F1c", "F2t", "F2c", "F6")
TYPED_PLY = ("E1", "E2", "G12", "nu12", "ply_thickness")
STEP_LAYUP_KEYS = {"load_in_layup", "load_out_layup"}
MAX_PLIES = 200
LAYUP_TOLERANCE = 0.01  # how far a step's stated thickness may be from its plies' before it is refused
MAX_STEPS = 50
MAX_ADHESIVES = 8
MAX_DIVISIONS = 20
MAX_PLACES = 20
CURVE_PARTS = 24  # the drawing's points: each step cut into this many equal parts, whatever stations are asked for


def _table(data: object, name: str, keys: set[str], required: set[str]) -> dict:
    if not isinstance(data, dict):
        raise ValueError(f"{name} must be a table of values")
    unknown = sorted(set(data) - keys)
    if unknown:
        raise ValueError(f"{name} has values this calculation does not read: {', '.join(unknown)}")
    missing = sorted(required - set(data))
    if missing:
        raise ValueError(f"{name} is missing: {', '.join(missing)}")
    return data


def _number(value: object, name: str, positive: bool = True) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or (positive and value <= 0):
        raise ValueError(f"{name} must be a {'positive, ' if positive else ''}finite number, got {value!r}")
    return float(value)


def _name(value: object, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > 80:
        raise ValueError(f"{name}'s name must be words of at most 80 characters")
    return value.strip()


def _adherend_plies(row: dict, where: str, si) -> tuple[str, Lamina, float, list[float]] | None:
    """An adherend's ply material and its whole layup (amendment 6): (the material's name, its ply, its ply thickness in m, the angles
    bottom face first); None when the adherend states neither. A layup without its material, or a material without its layup, is refused."""
    has_material = "library" in row or any(key in row for key in TYPED_PLY + STRENGTH_KEYS + ("dataset",))
    if "layup" not in row and not has_material:
        return None
    if "layup" not in row:
        raise ValueError(f"{where} states a ply material: state its layup too, the angles from the load, bottom face first")
    if not has_material:
        raise ValueError(f"{where} states a layup: state its ply material too, by the library or E1, E2, G12, nu12 and ply_thickness")
    angles = _layup(row["layup"], f"{where}'s layup")
    if "library" in row:
        typed = sorted(key for key in TYPED_PLY[:4] + STRENGTH_KEYS if key in row)
        if typed:
            raise ValueError(f"{where} names a library material and types {', '.join(typed)}: name it, or type it in full")
        record = library_material(row["library"], row.get("dataset"))
        thickness = si(row["ply_thickness"], "length", f"{where}'s ply thickness") if "ply_thickness" in row else record.ply_thickness_m
        if thickness is None:
            raise ValueError(f"The library record of {row['library']!r} has no ply thickness: state {where.lower()}'s ply_thickness")
        return record.name, record.lamina, thickness, angles
    missing = [key for key in TYPED_PLY if key not in row]
    if missing:
        raise ValueError(f"{where}'s ply material is missing: {', '.join(missing)}")
    strengths = [key for key in STRENGTH_KEYS if key in row]
    if strengths and len(strengths) != len(STRENGTH_KEYS):
        raise ValueError(f"{where}'s ply material gives some strengths: give all of {', '.join(STRENGTH_KEYS)} or none")
    nu12 = _number(row["nu12"], f"{where}'s nu12", positive=False)
    lamina = Lamina(E1=si(row["E1"], "modulus", f"{where}'s E1"), E2=si(row["E2"], "modulus", f"{where}'s E2"), G12=si(row["G12"], "modulus", f"{where}'s G12"),
                    nu12=nu12, strengths=Strengths(**{key: si(row[key], "stress", f"{where}'s {key}") for key in STRENGTH_KEYS}) if strengths else None)
    return "the typed ply", lamina, si(row["ply_thickness"], "length", f"{where}'s ply thickness"), angles


def _layup(value: object, where: str) -> list[float]:
    """A layup as a list of angles in degrees."""
    if not isinstance(value, list) or not value:
        raise ValueError(f"{where} must be a list of ply angles in degrees, bottom face first")
    if len(value) > MAX_PLIES:
        raise ValueError(f"{where} has at most {MAX_PLIES} plies, got {len(value)}")
    angles = [_number(angle, f"{where}'s angle", positive=False) for angle in value]
    if any(abs(angle) > 90 for angle in angles):
        raise ValueError(f"{where}'s angles are from -90 to 90 degrees")
    return angles


def _step_plies(plies: tuple[str, Lamina, float, list[float]] | None, stated: object, thickness: float, number: int, side: str,
                system: dict) -> list[Ply] | None:
    """A step's plies of one adherend: the layup the step states, else the adherend's whole layup; the step's thickness must be the
    plies' within `LAYUP_TOLERANCE`, or it is refused with both thicknesses in the table's unit."""
    words = side.replace("_", "-")
    if plies is None:
        if stated is not None:
            raise ValueError(f"Step {number} states its {words} layup: state the {words} adherend's ply material and layup too")
        return None
    _, lamina, ply_thickness, whole = plies
    angles = whole if stated is None else _layup(stated, f"Step {number}'s {words} layup")
    total = ply_thickness * len(angles)
    if abs(total - thickness) > LAYUP_TOLERANCE * thickness:
        unit = system["length"]
        raise ValueError(f"Step {number}'s {words} thickness, {_tidy(thickness / unit[0]):g} {unit[1]}, is not its {len(angles)} plies' "
                         f"{_tidy(total / unit[0]):g} {unit[1]}: state the plies the step holds as {side}_layup, or its thickness")
    return [Ply(material=lamina, angle_deg=angle, thickness_m=ply_thickness) for angle in angles]


def _modulus_along(plies: list[Ply] | None) -> float:
    """A laminate's modulus along the load, held flat: 1 / (h a11), a = A^-1 (amendment 6)."""
    a, _, _ = abd_matrices(plies)
    h = sum(ply.thickness_m for ply in plies)
    return float(1 / (h * np.linalg.inv(a)[0, 0]))


def _ply_stresses(plies: list[Ply], force: float) -> np.ndarray:
    """Each ply's [sigma1, sigma2, tau12] in Pa under a force per unit width along the load, the laminate held flat (its curvature
    restrained, as the lap holds an adherend): strains a = A^-1 [N, 0, 0], the same through the thickness."""
    a, _, _ = abd_matrices(plies)
    strain = np.linalg.solve(a, np.array([force, 0.0, 0.0]))
    return np.array([stress_transformation(ply.angle_deg) @ (transformed_reduced_stiffness(ply.material, ply.angle_deg) @ strain) for ply in plies])


class Joint:
    """A joint as its table states it, in SI: its adherends' names, its steps, its adhesives with their names, the load (N/m, or
    None) and the stations' divisions."""

    def __init__(self, data: dict):
        _table(data, "The joint", TOP_KEYS, {"units", "adherends", "steps", "adhesives"})
        if data["units"] not in UNIT_SYSTEMS:
            raise ValueError(f"units must be one of {', '.join(UNIT_SYSTEMS)}, got {data['units']!r}")
        self.units = data["units"]
        system = UNIT_SYSTEMS[self.units]
        si = lambda value, quantity, name, positive=True: _number(value, name, positive) * system[quantity][0]  # noqa: E731

        adherends = _table(data["adherends"], "The adherends", {"load_in", "load_out"}, {"load_in", "load_out"})
        allowed = set(ADHEREND_KEYS) | set(PLY_MATERIAL_KEYS) | {"layup"}
        load_in = _table(adherends["load_in"], "The adherend the load comes in through", allowed, set())
        load_out = _table(adherends["load_out"], "The adherend the load leaves through", allowed, set())
        self.names = {"load_in": _name(load_in.get("name"), "The load-in adherend"), "load_out": _name(load_out.get("name"), "The load-out adherend")}
        # each adherend's plies (amendment 6): its ply material and its whole layup, or None for an adherend stated by its modulus alone
        self.plies: dict[str, tuple[str, Lamina, float, list[float]] | None] = {
            side: _adherend_plies(row, f"The {side.replace('_', '-')} adherend", si) for side, row in (("load_in", load_in), ("load_out", load_out))}
        moduli = {side: si(row["modulus"], "modulus", f"The {side.replace('_', '-')} adherend's modulus") if "modulus" in row else None
                  for side, row in (("load_in", load_in), ("load_out", load_out))}
        for side, modulus in moduli.items():
            if modulus is None and self.plies[side] is None:
                raise ValueError(f"The {side.replace('_', '-')} adherend is missing: modulus, or a layup and its ply material")

        rows = data["steps"]
        if not isinstance(rows, list) or not rows:
            raise ValueError("A joint needs at least one step")
        if len(rows) > MAX_STEPS:
            raise ValueError(f"A joint has at most {MAX_STEPS} steps, got {len(rows)}")
        self.steps: list[Step] = []
        # each step's plies of each adherend (amendment 6), bottom face first, as the engine's laminate takes them; None without plies
        self.step_plies: list[dict[str, list[Ply] | None]] = []
        for number, row in enumerate(rows, 1):
            stated = _table(row, f"Step {number}", set(STEP_KEYS) | STEP_LAYUP_KEYS, STEP_REQUIRED)
            value = {key: si(stated[key], quantity, f"Step {number}'s {key.replace('_', ' ')}") for key, quantity in STEP_KEYS.items() if key in stated}
            held: dict[str, list[Ply] | None] = {}
            for side in ("load_in", "load_out"):
                held[side] = _step_plies(self.plies[side], stated.get(f"{side}_layup"), value[f"{side}_thickness"], number, side, system)
                if f"{side}_modulus" not in value and moduli[side] is None:
                    value[f"{side}_modulus"] = _modulus_along(held[side])
            self.step_plies.append(held)
            self.steps.append(Step(value["length"], value["load_out_thickness"], value.get("load_out_modulus", moduli["load_out"]),
                                   value["load_in_thickness"], value.get("load_in_modulus", moduli["load_in"])))

        check = _table(data.get("check", {}), "The check", {"criterion", "f12_star"}, set())
        self.criterion = check.get("criterion", "max_stress")
        if self.criterion not in CRITERIA:
            raise ValueError(f"The check's criterion must be one of {', '.join(CRITERIA)}, got {self.criterion!r}")
        self.f12_star = None if "f12_star" not in check else _number(check["f12_star"], "The check's f12_star", positive=False)
        if "check" in data and not any(self.plies.values()):
            raise ValueError("The check needs an adherend of plies: state an adherend's layup and its ply material")
        for side, plies in self.plies.items():
            if plies is not None:
                every = [ply for held in self.step_plies for ply in (held[side] or [])]
                if self.criterion != "max_strain" and plies[1].strengths is None:
                    raise ValueError(f"The {side.replace('_', '-')} adherend's ply material states no strengths, so its plies cannot be checked: "
                                     "pick a dataset that has them, or type F1t, F1c, F2t, F2c and F6")
                check_criterion(every, self.criterion, self.f12_star)

        given = data["adhesives"]
        if not isinstance(given, list) or not given:
            raise ValueError("A joint needs at least one adhesive")
        if len(given) > MAX_ADHESIVES:
            raise ValueError(f"A joint is worked for at most {MAX_ADHESIVES} adhesives, got {len(given)}")
        self.adhesives: list[tuple[str | None, Adhesive]] = []
        for number, row in enumerate(given, 1):
            stated = _table(row, f"Adhesive {number}", set(ADHESIVE_KEYS), {"shear_modulus", "thickness"})
            strength = stated.get("shear_strength")
            self.adhesives.append((_name(stated.get("name"), f"Adhesive {number}"), Adhesive(
                si(stated["shear_modulus"], "stress", f"Adhesive {number}'s shear modulus"), si(stated["thickness"], "length", f"Adhesive {number}'s thickness"),
                None if strength is None else si(strength, "stress", f"Adhesive {number}'s shear strength"))))

        applied = data.get("applied")
        self.load_n_per_m = None if applied is None else si(_table(applied, "The applied load", {"load"}, {"load"})["load"], "N", "The load", False)
        if self.load_n_per_m == 0:
            raise ValueError("The load must not be zero: state a load, or leave it out and state each adhesive's shear strength")
        if self.load_n_per_m is None and any(adhesive.shear_strength_pa is None for _, adhesive in self.adhesives):
            raise ValueError("State the load, or each adhesive's shear strength so that the joint is answered at its elastic limit")

        stations = data.get("stations")
        self.divisions = 1
        self.places: list[tuple[int, float]] = []  # each place asked for: its step (from 0) and how far along it, 0 to 1
        if stations is not None:
            stations = _table(stations, "The stations", {"divisions", "at"}, set())
            divisions = stations.get("divisions", 1)
            if isinstance(divisions, bool) or not isinstance(divisions, int) or not 1 <= divisions <= MAX_DIVISIONS:
                raise ValueError(f"The stations' divisions must be a whole number from 1 to {MAX_DIVISIONS}, got {divisions!r}")
            self.divisions = divisions
            self.places = self._places(stations.get("at", []), system)

    def _places(self, given: object, system: dict) -> list[tuple[int, float]]:
        """The places asked for, each as its step and how far along it: a step and a fraction of it, or a distance from the joint's start in
        the table's length unit or the unit it names. A distance on a boundary between two steps is the end of the first, as the stations
        list it; the shear stress and the forces are continuous there (ADR-0130)."""
        if not isinstance(given, list):
            raise ValueError("The places asked for (at) must be a list")
        if len(given) > MAX_PLACES:
            raise ValueError(f"At most {MAX_PLACES} places are reported besides the stations, got {len(given)}")
        length_unit = system["length"]
        total = sum(step.length_m for step in self.steps)
        places = []
        for number, place in enumerate(given, 1):
            name = f"Place {number}"
            if not isinstance(place, dict):
                raise ValueError(f"{name} must be a step and a fraction of it, or a distance x")
            if "x" in place:
                place = _table(place, name, {"x", "unit"}, {"x"})
                unit = place.get("unit", length_unit[1])
                if unit not in units_of("length"):
                    raise ValueError(f"{name} is in {unit!r}, which is not one of its units: {', '.join(units_of('length'))}")
                x = to_si(_number(place["x"], f"{name}'s x", positive=False), unit, "length")
                if x < 0 or x > total * (1 + 1e-9):
                    raise ValueError(f"{name}, x = {place['x']:g} {unit}, is not on the joint: it runs from 0 to "
                                     f"{_tidy(total / length_unit[0]):g} {length_unit[1]}")
                k, start = 0, 0.0
                while k < len(self.steps) - 1 and x > start + self.steps[k].length_m * (1 + 1e-12):
                    start += self.steps[k].length_m
                    k += 1
                places.append((k, min(1.0, max(0.0, (x - start) / self.steps[k].length_m))))
                continue
            place = _table(place, name, {"step", "fraction"}, {"step", "fraction"})
            step, fraction = place["step"], place["fraction"]
            if isinstance(step, bool) or not isinstance(step, int) or not 1 <= step <= len(self.steps):
                raise ValueError(f"{name}'s step must be a whole number from 1 to {len(self.steps)}, got {step!r}")
            fraction = _number(fraction, f"{name}'s fraction", positive=False)
            if not 0 <= fraction <= 1:
                raise ValueError(f"{name}'s fraction must be from 0, the step's start, to 1, its end, got {fraction:g}")
            places.append((step - 1, fraction))
        return places


def _along(lap: StepLap, scale: float, divisions: int, length: float, stress: float) -> list[dict]:
    """The shear stress at both ends of every step and the points dividing each into `divisions` equal parts, a boundary between two
    steps listed once (where the shear is continuous, ADR-0130)."""
    places = []
    for k, part in enumerate(lap.steps):
        for i in range(0 if k == 0 else 1, divisions + 1):
            x = -part.length_m / 2 + part.length_m * i / divisions
            places.append({"x": float(lap.starts[k] + part.length_m * i / divisions) / length, "step": k + 1, "fraction": i / divisions,
                           "shear": lap.shear(k, x) * scale / stress})
    return places


def _state(lap: StepLap, scale: float, divisions: int, system: dict, places: list[tuple[int, float]] = ()) -> dict:
    """The joint under the lap's load times `scale`, in a unit system: the load, the largest shear stress and its place, the shear
    stress at the stations, each adherend's force at every step boundary, the load each step's adhesive passes from the load-in
    adherend to the load-out one (`step_loads`), the shear stress and both forces at each place asked for (`places`), and the shear
    stress at `CURVE_PARTS` equal parts of every step (`curve`), for drawing it; the stations and the places are what is reported."""
    force, stress, length = system["N"][0], system["stress"][0], system["length"][0]
    starts = lap.starts
    value, step, end = lap.peak_shear
    stations = _along(lap, scale, divisions, length, stress)
    curve = [{"x": place["x"], "shear": place["shear"]} for place in _along(lap, scale, CURVE_PARTS, length, stress)]
    load = lap.load_n_per_m * scale
    boundaries = [{"x": float(starts[k]) / length, "load_in_force": (load - float(out) * scale) / force, "load_out_force": float(out) * scale / force}
                  for k, out in enumerate(lap.forces)]
    step_loads = [{"step": k + 1, "load": float(lap.forces[k + 1] - lap.forces[k]) * scale / force} for k in range(len(lap.steps))]
    asked = []
    for k, fraction in places:
        part = lap.steps[k]
        local = -part.length_m / 2 + part.length_m * fraction
        out = lap.outer_force(k, local) * scale
        asked.append({"x": float(starts[k] + part.length_m * fraction) / length, "step": k + 1, "fraction": fraction,
                      "shear": lap.shear(k, local) * scale / stress, "load_in_force": (load - out) / force, "load_out_force": out / force})
    return {"load": load / force, "peak_shear": {"value": value * scale / stress, "step": step + 1, "end": end,
                                                 "x": float(starts[step] + (0 if end == "start" else lap.steps[step].length_m)) / length},
            "stations": stations, "boundaries": boundaries, "step_loads": step_loads, "places": asked, "curve": curve}


def _plies_check(joint: Joint, lap: StepLap, system: dict) -> dict | None:
    """The adherends' plies under the load stated, or one unit of load when none is (amendment 6): for each step and adherend of
    plies, its ply nearest a strength over the step's two ends, held flat under the adherend's force there; and the first of them, with
    the load it reaches its strength at (the load times its strength ratio: the model is linear). None without an adherend of plies."""
    if not any(joint.plies.values()):
        return None
    force_unit, stress_unit, length_unit = system["N"][0], system["stress"][0], system["length"][0]
    load = lap.load_n_per_m
    rows = []
    for k, held in enumerate(joint.step_plies):
        for side in ("load_in", "load_out"):
            plies = held[side]
            if plies is None:
                continue
            best = None
            for end, index in (("start", k), ("end", k + 1)):
                out = float(lap.forces[index])
                force = load - out if side == "load_in" else out
                if abs(force) <= 1e-12 * abs(load):
                    continue
                stress = _ply_stresses(plies, force)
                ratios, modes = scaled_strength_ratios(joint.criterion, plies[0].material, stress, joint.f12_star)
                i = int(np.argmin(ratios))
                if math.isfinite(float(ratios[i])) and (best is None or ratios[i] < best["ratio"]):
                    best = {"ratio": float(ratios[i]), "end": end, "x": float(lap.starts[k] + (0 if end == "start" else lap.steps[k].length_m)),
                            "force": force, "ply": i, "angle": plies[i].angle_deg, "mode": modes[i] if modes else None, "stress": stress[i]}
            if best is not None:
                rows.append({"step": k + 1, "adherend": side, "end": best["end"], "x": best["x"] / length_unit, "force": best["force"] / force_unit,
                             "ply": best["ply"] + 1, "plies": len(plies), "angle": best["angle"], "mode": best["mode"],
                             "strength_ratio": best["ratio"], "load": best["ratio"] * load / force_unit,
                             "stress": [float(v) / stress_unit for v in best["stress"]]})
    first = min(rows, key=lambda row: row["strength_ratio"]) if rows else None
    stated = joint.load_n_per_m is not None
    return {"criterion": joint.criterion, "f12_star": joint.f12_star, "under": "load" if stated else "unit",
            "steps": rows, "first": None if first is None else {**first, "name": joint.names[first["adherend"]],
                                                                 "material": joint.plies[first["adherend"]][0]}}


def joint_report(joint: Joint) -> dict:
    """The joint's answer in its own units: its length and steps, and for each adhesive in the order stated, its name, the state
    under the load stated (`at_load`, None with no load), its elastic limit load (None with no shear strength) and the state at
    that load (`at_limit`)."""
    system = UNIT_SYSTEMS[joint.units]
    length = system["length"][0]
    unit = joint.load_n_per_m if joint.load_n_per_m is not None else system["N"][0]  # with no load stated: solved at one unit of load
    answers = []
    for name, adhesive in joint.adhesives:
        lap = step_lap(joint.steps, adhesive, unit)
        limit = elastic_limit_load(lap) if adhesive.shear_strength_pa is not None else None
        answers.append({
            "name": name,
            "at_load": None if joint.load_n_per_m is None else _state(lap, 1.0, joint.divisions, system, joint.places),
            "elastic_limit_load": None if limit is None else limit / system["N"][0],
            "at_limit": None if limit is None else _state(lap, limit / abs(unit), joint.divisions, system, joint.places),
            "plies": _plies_check(joint, lap, system),
        })
    return {
        "units": {"force": system["N"][1], "stress": system["stress"][1], "length": system["length"][1], "modulus": system["modulus"][1]},
        "adherends": joint.names,
        "length": sum(step.length_m for step in joint.steps) / length,
        "divisions": joint.divisions,
        "adhesives": answers,
    }


def joint_from_dict(data: dict) -> Joint:
    """The joint a table states, read by the rules above; a ValueError in the engine's words when it cannot be read."""
    return Joint(data)


# ----------------------------------------------------------------------------------------------- a joint stated in values (ADR-0184 amendment 2)

# What each table's values are: the quantity a number is converted as, None for words.
_GROUPS = {"adherends": ADHEREND_KEYS, "steps": STEP_KEYS, "adhesives": ADHESIVE_KEYS}
# What a description may state that the table does not keep: an adherend's ply thickness, and a step's thickness as a number of those
# plies, which the description multiplies out here, so a thickness given in plies is never worked out by whoever reads the sentence.
_PLIES = {"adherends": {"ply_thickness": "length"}, "steps": {"load_in_plies": "count", "load_out_plies": "count"}}
_WHOLE = {"adherends": {"modulus"}, "steps": STEP_REQUIRED, "adhesives": {"shear_modulus", "thickness"}}  # a row stated whole


def stated_path(path: object) -> tuple[str, object, str] | None:
    """A path a description states, read: ("units", None, "units"), ("applied", None, "load"), ("stations", None, "divisions"),
    ("adherends", "load_in" or "load_out", key), ("steps" or "adhesives", n from 1 or "all", key), or ("steps" or "adhesives", None,
    "count"); None for any other."""
    if not isinstance(path, str):
        return None
    parts = path.split(".")
    if parts == ["units"]:
        return "units", None, "units"
    if parts in (["applied", "load"], ["stations", "divisions"]):
        return parts[0], None, parts[1]
    if len(parts) == 3 and parts[0] == "adherends" and parts[1] in ("load_in", "load_out") and parts[2] in _keys("adherends"):
        return "adherends", parts[1], parts[2]
    if parts[0] in ("steps", "adhesives"):
        if parts[1:] == ["count"]:
            return parts[0], None, "count"
        if len(parts) == 3 and parts[2] in _keys(parts[0]) and (parts[1] == "all" or (parts[1].isdigit() and 1 <= int(parts[1]) <= MAX_STEPS)):
            return parts[0], "all" if parts[1] == "all" else int(parts[1]), parts[2]
    return None


def _keys(table: str) -> dict:
    """The values a description may state in a table's rows, with what each is."""
    return {**_GROUPS[table], **_PLIES.get(table, {})}


def _where(table: str, index: object, key: str) -> str:
    """A value's place in words: "The load-in adherend's modulus", "Step 2's load-in thickness", "Every adhesive's thickness"."""
    words = key.replace("_", " ").replace("load in", "load-in").replace("load out", "load-out")
    if table == "adherends":
        return f"The {str(index).replace('_', '-')} adherend's {words}"
    noun = "step" if table == "steps" else "adhesive"
    return f"{f'Every {noun}' if index == 'all' else f'{noun.capitalize()} {index}'}'s {words}"


def _tidy(value: float) -> float:
    """A converted value without the last bits of the conversion: 0.5 in is 12.7 mm, not 12.699999999999998."""
    return float(f"{value:.12g}")


def _in_units(data: dict, units: str) -> dict:
    """The joint's table in another unit system: every number it keeps converted, so it states the same joint."""
    old, new = UNIT_SYSTEMS[data["units"]], UNIT_SYSTEMS[units]
    out = copy.deepcopy(data)
    out["units"] = units

    def convert(row: dict, kinds: dict) -> None:
        for key, kind in kinds.items():
            value = row.get(key)
            if kind is not None and isinstance(value, (int, float)) and not isinstance(value, bool):
                row[key] = _tidy(value * old[kind][0] / new[kind][0])

    for row in (out.get("adherends") or {}).values():
        if isinstance(row, dict):
            convert(row, {**ADHEREND_KEYS, **PLY_MATERIAL_KEYS})
    for table in ("steps", "adhesives"):
        for row in out.get(table) or []:
            if isinstance(row, dict):
                convert(row, _GROUPS[table])
    if isinstance(out.get("applied"), dict):
        convert(out["applied"], {"load": "N"})
    stations = out.get("stations")
    for place in (stations.get("at") if isinstance(stations, dict) else None) or []:
        if isinstance(place, dict) and "unit" not in place:  # a distance in the table's own unit; one with its unit is kept as stated
            convert(place, {"x": "length"})
    return out


def _value(entry: dict, kind: str | None, units: str, where: str) -> object:
    """An entry's value as the table states it: a number in the table's units (converted from the unit it carries), a whole number,
    or words."""
    value, unit = entry.get("value"), entry.get("unit")
    if kind is None:
        if unit is not None or not isinstance(value, str) or not value.strip():
            raise ValueError(f"{where} is words, with no unit")
        return value.strip()
    if kind == "count":
        if unit is not None or isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value) or value < 1:
            raise ValueError(f"{where} is a whole number of 1 or more, with no unit")
        return int(value)
    number = _number(value, where, positive=kind != "N")
    if unit is None:
        return number
    if unit not in units_of(kind):
        raise ValueError(f"{where} is in {unit!r}, which is not one of its units: {', '.join(units_of(kind))}")
    return _tidy(to_si(number, unit, kind) / UNIT_SYSTEMS[units][kind][0])


def describe_joint(data: dict | None, entries: list[dict], whole: bool = False) -> dict:
    """The joint a description gives (ADR-0184 amendment 2), as a new table read by the rules above: each entry a path (`stated_path`),
    a value and the unit it was written in (None: the table's own). `whole` starts from no joint, keeping only the units, for a
    sentence that states a joint of its own; otherwise what is not stated is kept. The units come first and every value kept is
    converted to them; then the counts, which cut a table or add empty rows to it; then the values, each converted from its own unit.
    A step's thickness may be stated as a number of plies, with the adherend's ply thickness: it is multiplied out here, and the
    table keeps the thickness. A row stated whole (an adherend's modulus, a step's length and both thicknesses, an adhesive's shear modulus and thickness) replaces
    the row it falls on, so nothing of the row before is left beside it; a value on its own changes its row. A step or adhesive past the
    last adds a row. The table is read as `joint_from_dict` reads it, so a value still missing is refused in words."""
    if not isinstance(entries, list) or not entries:
        raise ValueError("A description states at least one value")
    held = data if isinstance(data, dict) and data.get("units") in UNIT_SYSTEMS else {"units": "mm-MPa"}
    read = []
    for n, entry in enumerate(entries, 1):
        found = stated_path(entry.get("path")) if isinstance(entry, dict) else None
        if found is None:
            raise ValueError(f"Value {n}'s path {entry.get('path') if isinstance(entry, dict) else entry!r} is not one a joint states")
        read.append((found, entry))
    units = held["units"]
    for (table, _, _), entry in read:
        if table == "units":
            if entry.get("value") not in UNIT_SYSTEMS or entry.get("unit") is not None:
                raise ValueError(f"units must be one of {', '.join(UNIT_SYSTEMS)}, got {entry.get('value')!r}")
            units = entry["value"]
    if whole:
        out = {"units": units, "adherends": {}, "steps": [], "adhesives": []}
    else:
        out = _in_units({**held, "adherends": held.get("adherends") or {}, "steps": held.get("steps") or [], "adhesives": held.get("adhesives") or []}, units)
    for (table, _, key), entry in read:
        if key == "count":
            count = _value(entry, "count", units, f"The number of {table}")
            limit = MAX_STEPS if table == "steps" else MAX_ADHESIVES
            if count > limit:
                raise ValueError(f"A joint has at most {limit} {table}, got {count}")
            rows = out[table]
            out[table] = rows[:count] + [{} for _ in range(count - len(rows))]
    ply = {index: _value(entry, "length", units, _where(table, index, key)) for (table, index, key), entry in read if key == "ply_thickness"}
    stated: dict[tuple[str, object], dict] = {}
    for (table, index, key), entry in read:
        if table == "units" or key in ("count", "ply_thickness"):
            continue
        if table in ("applied", "stations"):
            kind = "N" if table == "applied" else "count"
            out[table] = {key: _value(entry, kind, units, "The load" if table == "applied" else "The stations' divisions")}
            continue
        value = _value(entry, _keys(table)[key], units, _where(table, index, key))
        if key.endswith("_plies"):
            side = key.removesuffix("_plies")
            if side not in ply:
                raise ValueError(f"{_where(table, index, key)} are counted in plies, so the {side.replace('_', '-')} adherend's ply thickness "
                                 "is stated with them")
            key, value = f"{side}_thickness", _tidy(value * ply[side])
        stated.setdefault((table, index), {})[key] = value
    for (table, index), values in stated.items():
        if table == "adherends":
            row = out["adherends"].get(index) if isinstance(out["adherends"].get(index), dict) else {}
            out["adherends"][index] = values if _WHOLE[table] <= set(values) else {**row, **values}
            continue
        rows = out[table]
        targets = range(1, len(rows) + 1) if index == "all" else [index]
        for k in targets:
            while len(rows) < k:
                rows.append({})
            rows[k - 1] = dict(values) if _WHOLE[table] <= set(values) and index != "all" else {**rows[k - 1], **values}
    Joint(out)  # read as any table is read: what is missing or unknown is refused in words
    return out


def _as_typed(value: object) -> str:
    """A number as the engineer wrote it: words kept, a whole number without its point."""
    if isinstance(value, str):
        return value.strip()
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def described_words(table: dict, entries: list[dict]) -> list[str]:
    """What a description stated, in words, one part for each row it touched, in the order first stated, each value as the table
    `describe_joint` made holds it, in its units, so the engineer sees what each number became: "step 1: load-in 0.07 in (7 plies)".
    A value typed in another unit is shown as typed, with what it is in the joint's units beside it: "the load 3000 lb/in (525.381
    N/mm)", as a repair's line shows it."""
    system = UNIT_SYSTEMS[table["units"]]
    plain = lambda unit: re.sub(r"\s+", "", str(unit)).lower()  # noqa: E731

    def said(value: object, kind: str | None, entry: dict | None = None) -> str:
        if kind is None:
            return f"“{value}”"
        held = f"{value:.6g} {system[kind][1]}"
        unit = (entry or {}).get("unit")
        if unit is None or not plain(unit) or plain(unit) == plain(system[kind][1]):
            return held
        return f"{_as_typed(entry['value'])} {str(unit).strip()} ({held})"

    rows: dict[tuple, list[str]] = {}
    for entry in entries:
        name, index, key = stated_path(entry["path"])
        if name == "units":
            rows[("units",)] = [f"in {entry['value']} ({', '.join(dict.fromkeys(system[kind][1] for kind in ('length', 'modulus', 'stress', 'N')))})"]
        elif key == "count":
            count = len(table[name])
            rows[(name, "count")] = [f"{count} {name if count != 1 else name[:-1]}"]
        elif name == "applied":
            rows[("applied",)] = [f"the load {said(table['applied']['load'], 'N', entry)}"]
        elif name == "stations":
            rows[("stations",)] = [f"each step in {table['stations']['divisions']} equal parts"]
        elif key == "ply_thickness":
            rows.setdefault((name, index), []).append(f"plies {said(_value(entry, 'length', table['units'], key), 'length', entry)} thick")
        else:
            shown = key if not key.endswith("_plies") else f"{key.removesuffix('_plies')}_thickness"
            row = table["adherends"][index] if name == "adherends" else table[name][0 if index == "all" else index - 1]
            words = {"length": "{} long", "thickness": "{} thick", "load_in_thickness": "load-in {}", "load_out_thickness": "load-out {}",
                     "load_in_modulus": "load-in modulus {}", "load_out_modulus": "load-out modulus {}", "shear_modulus": "shear modulus {}",
                     "shear_strength": "shear strength {}", "modulus": "{}", "name": "{}"}[shown]
            part = words.format(said(row[shown], _keys(name)[shown], entry if shown == key else None)) + (f" ({entry['value']} plies)" if shown != key else "")
            rows.setdefault((name, index), []).append(part)
    out = []
    for where, parts in rows.items():
        if len(where) == 1 or where[1] == "count":
            out.append(parts[0])
            continue
        name, index = where
        whose = f"the {index.replace('_', '-')} adherend" if name == "adherends" else \
            f"{'every ' + name[:-1] if index == 'all' else name[:-1] + ' ' + str(index)}"
        out.append(f"{whose}: {', '.join(parts)}")
    return out
