"""A bonded joint stated by the engineer and worked by hand (ADR-0184): two adherends bonded along a stepped lap, solved on the
stepped lap's shear-lag model of ADR-0130 for each adhesive stated, one at a time.

    units = "mm-MPa"                 # or "SI", "US", "psi": the systems of units.py
    [adherends.load_in]   modulus, name (optional)    # the adherend the load comes in through; it ends at the joint's far end
    [adherends.load_out]  modulus, name (optional)    # the adherend the load leaves through; its tip is at the joint's start
    [[steps]]   length, load_in_thickness, load_out_thickness, load_in_modulus (optional), load_out_modulus (optional)
    [[adhesives]]  shear_modulus, thickness, shear_strength (optional), name (optional)
    [applied]   load (optional)      # per unit width, tension positive
    [stations]  divisions (optional) # equal parts of every step whose ends are reported; 1, the steps' ends alone, when not stated

x runs along the joint from its start, where the load-out adherend's tip is and the load-in adherend carries the whole load, to
its far end, where the load-in adherend ends and the load-out adherend carries it all. The steps are listed from x = 0. In the
lap's own terms (`step_lap`), the load-out adherend is the outer one and the load-in adherend the inner one. A modulus is the
adherend's along the load: an isotropic metal's Young's modulus, or a laminate's in-plane modulus as a whole. A step's own
modulus, where it is stated, replaces the adherend's in that step.

Each adhesive is answered under the load stated, and at its own elastic limit load when its shear strength is stated: the model
is linear, so the shear stress and the forces at that load are those under any load scaled by the same factor. The answer
gives, for each, the largest shear stress and its place, the shear stress at the stations (both ends of every step and the
points that divide each step into `divisions` equal parts), each adherend's force at every step boundary, and the shear stress at
24 equal parts of every step to draw it by.

The model is elastic: the adhesive only shears, uniformly through its thickness, and the adherends only stretch. Not covered:
peel and the bending from the load path's offset, a yielding adhesive, the stress concentration at the bondline's ends through
its thickness, residual stresses, and any change across the width (ADR-0130). Nothing is guessed: a missing value, an unknown
key or an unknown unit system is refused (ADR-0003).
"""

import math

from .repair.step_lap import Adhesive, Step, StepLap, elastic_limit_load, step_lap
from .units import UNIT_SYSTEMS

ADHEREND_KEYS = {"modulus": "modulus", "name": None}
STEP_KEYS = {"length": "length", "load_in_thickness": "length", "load_out_thickness": "length", "load_in_modulus": "modulus",
             "load_out_modulus": "modulus"}
STEP_REQUIRED = {"length", "load_in_thickness", "load_out_thickness"}
ADHESIVE_KEYS = {"shear_modulus": "stress", "thickness": "length", "shear_strength": "stress", "name": None}
TOP_KEYS = {"units", "adherends", "steps", "adhesives", "applied", "stations"}
MAX_STEPS = 50
MAX_ADHESIVES = 8
MAX_DIVISIONS = 20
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
        load_in = _table(adherends["load_in"], "The adherend the load comes in through", set(ADHEREND_KEYS), {"modulus"})
        load_out = _table(adherends["load_out"], "The adherend the load leaves through", set(ADHEREND_KEYS), {"modulus"})
        self.names = {"load_in": _name(load_in.get("name"), "The load-in adherend"), "load_out": _name(load_out.get("name"), "The load-out adherend")}
        moduli = {"load_in": si(load_in["modulus"], "modulus", "The load-in adherend's modulus"),
                  "load_out": si(load_out["modulus"], "modulus", "The load-out adherend's modulus")}

        rows = data["steps"]
        if not isinstance(rows, list) or not rows:
            raise ValueError("A joint needs at least one step")
        if len(rows) > MAX_STEPS:
            raise ValueError(f"A joint has at most {MAX_STEPS} steps, got {len(rows)}")
        self.steps: list[Step] = []
        for number, row in enumerate(rows, 1):
            stated = _table(row, f"Step {number}", set(STEP_KEYS), STEP_REQUIRED)
            value = {key: si(stated[key], quantity, f"Step {number}'s {key.replace('_', ' ')}") for key, quantity in STEP_KEYS.items() if key in stated}
            self.steps.append(Step(value["length"], value["load_out_thickness"], value.get("load_out_modulus", moduli["load_out"]),
                                   value["load_in_thickness"], value.get("load_in_modulus", moduli["load_in"])))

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
        if stations is not None:
            divisions = _table(stations, "The stations", {"divisions"}, {"divisions"})["divisions"]
            if isinstance(divisions, bool) or not isinstance(divisions, int) or not 1 <= divisions <= MAX_DIVISIONS:
                raise ValueError(f"The stations' divisions must be a whole number from 1 to {MAX_DIVISIONS}, got {divisions!r}")
            self.divisions = divisions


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


def _state(lap: StepLap, scale: float, divisions: int, system: dict) -> dict:
    """The joint under the lap's load times `scale`, in a unit system: the load, the largest shear stress and its place, the shear
    stress at the stations, each adherend's force at every step boundary, and the shear stress at `CURVE_PARTS` equal parts of every
    step (`curve`), for drawing it; the stations are the places reported."""
    force, stress, length = system["N"][0], system["stress"][0], system["length"][0]
    starts = lap.starts
    value, step, end = lap.peak_shear
    stations = _along(lap, scale, divisions, length, stress)
    curve = [{"x": place["x"], "shear": place["shear"]} for place in _along(lap, scale, CURVE_PARTS, length, stress)]
    load = lap.load_n_per_m * scale
    boundaries = [{"x": float(starts[k]) / length, "load_in_force": (load - float(out) * scale) / force, "load_out_force": float(out) * scale / force}
                  for k, out in enumerate(lap.forces)]
    return {"load": load / force, "peak_shear": {"value": value * scale / stress, "step": step + 1, "end": end,
                                                 "x": float(starts[step] + (0 if end == "start" else lap.steps[step].length_m)) / length},
            "stations": stations, "boundaries": boundaries, "curve": curve}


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
            "at_load": None if joint.load_n_per_m is None else _state(lap, 1.0, joint.divisions, system),
            "elastic_limit_load": None if limit is None else limit / system["N"][0],
            "at_limit": None if limit is None else _state(lap, limit / abs(unit), joint.divisions, system),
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
