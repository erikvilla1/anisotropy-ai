"""A laminate stated by the engineer in values and worked by hand with laminate theory (ADR-0247): its stiffness, its strain and curvature, the stress
in each ply, the load its first ply fails at, and the load it still carries after that. A strip pulled with a force is one, its width and a hole in it stated.

    units = "mm-MPa"                 # or "SI", "US", "psi": the systems of units.py
    [laminate]    layup (first ply listed at the bottom face), E1, E2, G12, nu12, ply_thickness or thickness (the whole laminate's)
                  optional: F1t, F1c, F2t, F2c, F6; eps1t, eps1c, eps2t, eps2c, gamma12 (strains at failure); alpha1, alpha2; name
                  library, dataset                       # a ply from the library in place of the typed one
    [strip]       optional: width, hole (its diameter), length (the length a stretch is asked over)
    [applied]     one of: force (a total one along x, on the strip's width); Nx, Ny, Nxy, Mx, My, Mxy (per unit width); sx, sy, sxy (stresses over
                  the laminate's whole thickness); ex, ey, gxy (strains the laminate is held to)
                  section = "net": the stress over the width left beside the hole is what loads the laminate
                  direction: tension (when not stated), compression, shear, tension_across or compression_across: the way a load with no number acts,
                  and the sign of the one stated along it (`directed`)
    [temperature] change, or cure and service
    [check]       criterion: max_stress (when not stated), max_strain, tsai_hill or tsai_wu; f12_star; factor (of safety)

Only what the answer needs. A value that is not stated is no reason to refuse: `plies_report` works the laminate twice, with two different
values in its place, and keeps the numbers that come out the same. What moved is null in the report, and `plies_left` says which unstated value moved
what a question asks for. A strength is the least of many ways to fail, and the least can come out the same twice while another way becomes the least
at the real value: so it is kept only where every stress it was picked from comes out the same too. So a ply's thickness is not asked for where only a modulus or the plies' stress under a stated stress is wanted, nor a shear
modulus where every ply lies along or across the pull. No filled-in value is ever given, nor a number that depends on one.

A strain alone along x is a pull that stretches the strip by it, free to contract. Two or three strains hold the laminate flat to them.

Failing. The first ply is the one that reaches its strength at the lowest load; what is held, the stress left by a temperature change, does not grow with the
load; where it breaks a ply by itself the load is nought. A strength that is not stated and that a ply is loaded towards, by the load or by the temperature
before it, is named as not checked, the load is then `at_most`, and it is never said to hold. After the first ply: a ply that has cracked along its
fibres keeps its stiffness along them and loses it across them and in shear, one whose fibres have broken loses all of it, the load is put on again, and
the largest load any of these laminates carries is the last (by maximum stress, with no stress from a temperature).

A hole. Its stress is not the plies' stress worked here. The net section's average stress is given beside the gross one, a strength is checked on the net
section, at most the one given where no width is stated, and the peak at the hole's edge is that of a wide plate that acts as one material (Lekhnitskii), for a laminate with no shear coupling and a load along x alone.
"""

import math

import numpy as np

from .engineering import engineering_constants
from .failure import CRITERIA, _mechanical_strain_12, face_strength_ratio, first_ply_failure_combined, first_ply_failure_thermal, margin_of_safety, tsai_hill_index
from .joint import MAX_EXPANSION, PLY_ELASTIC, PLY_STRENGTHS, MissingValues, _layup, _name, _number, _table
from .lamina import Lamina, StrainLimits, Strengths, ThermalExpansion, strain_limits_from_strengths
from .laminate import Ply
from .library import library_material
from .response import Loads, PlySurface, abd_compliance, abd_matrix, midplane_response, ply_surfaces
from .summary import is_balanced, is_symmetric
from .thermal import thermal_ply_surfaces, thermal_resultants, thermomechanical_response
from .units import LBF, UNIT_SYSTEMS

TOP_KEYS = {"units", "laminate", "strip", "applied", "temperature", "check"}
STRAIN_LIMITS = {"eps1t": "strain", "eps1c": "strain", "eps2t": "strain", "eps2c": "strain", "gamma12": "strain"}
PLY_EXPANSION = {"alpha1": "alpha", "alpha2": "alpha"}
LAMINATE_KEYS = {"layup": None, "ply_thickness": "length", "thickness": "length", **PLY_ELASTIC, **PLY_STRENGTHS, **STRAIN_LIMITS, **PLY_EXPANSION, "library": None, "dataset": None, "name": None}
STRIP_KEYS = {"width": "length", "hole": "length", "length": "length"}
RESULTANTS = {"Nx": "N", "Ny": "N", "Nxy": "N", "Mx": "M", "My": "M", "Mxy": "M"}
STRESSES = {"sx": "stress", "sy": "stress", "sxy": "stress"}
STRAINS = {"ex": "strain", "ey": "strain", "gxy": "strain"}
WAYS = {"force": ("force",), "load": tuple(RESULTANTS), "stress": tuple(STRESSES), "strain": tuple(STRAINS)}
SECTIONS = ("gross", "net")
DIRECTIONS = {"tension": ("Nx", 1.0), "compression": ("Nx", -1.0), "shear": ("Nxy", 1.0), "tension_across": ("Ny", 1.0), "compression_across": ("Ny", -1.0)}
ALONG = {"force": "x", "Nx": "x", "sx": "x", "ex": "x", "Ny": "y", "sy": "y", "ey": "y", "Nxy": "xy", "sxy": "xy", "gxy": "xy"}  # what each load acts along, a moment along none
AXIS = {"tension": "x", "compression": "x", "tension_across": "y", "compression_across": "y", "shear": "xy"}
DIRECTION_WORDS = {"tension": "in tension", "compression": "in compression", "shear": "in shear", "tension_across": "in tension along y", "compression_across": "in compression along y"}
PLIES_CRITERIA = CRITERIA
F12_TAKEN = -0.5  # Tsai-Wu's F12* where none is stated: Daniel & Ishai's Eq. 6.40, said with the answer
UNFILLED = 1e6  # how many times a ply's modulus stands for a strength that is not stated
CRACKED = 1e-8  # what is left of a stiffness that a ply has lost: less than two workings are held to agree by (SAME), so it moves no answer
LOOSE = 0.2  # a strain above this, at any depth, is no laminate that carries its load, but plies too few left to hold it in every direction
SAME = 1e-7  # how closely two workings agree for a number to be one that nothing unstated moves
ASKS = ("strength", "last", "stress", "strain", "stiffness", "matrices", "section", "hole", "outside", "whole")
ELASTIC_WORDS = {"E1": "the ply's modulus along its fibres", "E2": "the ply's modulus across its fibres", "G12": "the ply's shear modulus", "nu12": "the ply's Poisson's ratio"}
STRENGTH_WORDS = {"F1t": "along the fibres in tension", "F1c": "along the fibres in compression", "F2t": "across the fibres in tension", "F2c": "across the fibres in compression", "F6": "in shear"}
MODES = {"F1t": "longitudinal tension", "F1c": "longitudinal compression", "F2t": "transverse tension", "F2c": "transverse compression", "F6": "in-plane shear"}
_LIMIT_OF = dict(zip(PLY_STRENGTHS, STRAIN_LIMITS, strict=True))
# what stands for a value that is not stated, in the first working and in the second: SI, and a ply's moduli as shares of the ones it does state
_FILL = {"E1": (120e9, 171e9), "E2": (0.071, 0.113), "G12": (0.47, 0.71), "nu12": (0.27, 0.34), "thickness": (0.11e-3, 0.173e-3)}


def _units(units: str) -> dict:
    """The units a report's numbers are in, a factor to SI and a name for each: a system's own, with moduli in GPa where it is metric, and a force."""
    if units not in UNIT_SYSTEMS:
        raise ValueError(f"The units are one of {', '.join(UNIT_SYSTEMS)}, got {units!r}")
    system = dict(UNIT_SYSTEMS[units])
    if units in ("mm-MPa", "SI"):
        system |= {"N": UNIT_SYSTEMS["mm-MPa"]["N"], "M": UNIT_SYSTEMS["mm-MPa"]["M"], "kappa": UNIT_SYSTEMS["mm-MPa"]["kappa"], "modulus": UNIT_SYSTEMS["SI"]["modulus"], "force": (1e3, "kN")}
        return system | {key: UNIT_SYSTEMS["mm-MPa"][key] for key in ("A", "B", "D", "a", "b", "d")}
    return system | {"modulus": UNIT_SYSTEMS["US"]["modulus"], "force": (LBF, "lb")}


def turned_by(loads: dict, direction: str) -> list[str]:
    """The loads a direction is about: those along its own axis, or for a pull or a push with none along x, those along y ("80 MPa of compression across it").
    A load of nought acts along nothing."""
    acts = {key: ALONG.get(key) for key, value in loads.items() if value}
    axis = "y" if direction in ("tension", "compression") and "x" not in acts.values() else AXIS[direction]
    return [key for key, along in acts.items() if along == axis]


def directed(loads: dict, direction: str | None) -> dict:
    """The loads with the direction said of them, which is the sign of the ones it is about. One that is about none of them is refused: the load would be worked as another."""
    if direction is None or not any(loads.values()):
        return dict(loads)
    turned = turned_by(loads, direction)
    if not turned:
        raise ValueError(f"The load is said to act {DIRECTION_WORDS[direction]}, and none stated in numbers does: state its size in that direction, or its direction anew. A total force is along x; a load that only bends "
                         "has no such direction, so state the laminate and its load from the start")
    return dict(loads) if direction == "shear" else loads | {key: DIRECTIONS[direction][1] * abs(loads[key]) for key in turned}


def force_unit(units: str) -> tuple[float, str]:
    """The unit a table keeps a total force in."""
    return (LBF, "lb") if units in ("US", "psi") else (1.0, "N")


class Laminate:
    """A laminate read from its table, in SI. `unstated` is the values it needs that nobody stated, each with a value of the `fill` given in its
    place. A ValueError says what is wrong with the table; `MissingValues` that there is no layup."""

    def __init__(self, data: dict, fill: dict[str, int] | None = None):
        _table(data, "The laminate", TOP_KEYS, {"units"})
        self.units, self.out = data["units"], _units(data["units"])
        system = UNIT_SYSTEMS[self.units]
        row = lambda key, words, keys: _table(data.get(key) or {}, words, set(keys), set())  # noqa: E731
        stated, strip = row("laminate", "The laminate", LAMINATE_KEYS), row("strip", "The strip", STRIP_KEYS)
        applied = row("applied", "The load", {*(key for keys in WAYS.values() for key in keys), "section", "direction"})
        warmth, check = row("temperature", "The temperature", ("change", "cure", "service")), row("check", "The check", ("criterion", "f12_star", "factor"))
        if "layup" not in stated:
            raise MissingValues("The laminate has no layup", ["the layup"])
        self.name = _name(stated.get("name"), "The laminate")
        self.angles = tuple(_layup(stated["layup"], "The layup"))
        self.fill, self.unstated = fill or {}, []
        self.lacking: dict[str, list[str]] = {}  # for a load that something fails at, the strengths it cannot do without and nobody stated
        si = lambda key, positive=True: _number(stated[key], _words(key), positive) * (1.0 if LAMINATE_KEYS[key] in ("poisson", "strain") else system[LAMINATE_KEYS[key]][0])  # noqa: E731
        record = None
        if "library" in stated:
            typed = sorted({*PLY_ELASTIC, *PLY_STRENGTHS, *STRAIN_LIMITS, *PLY_EXPANSION} & set(stated))
            if typed:
                raise ValueError(f"The ply is a library material or typed, not both: it names one and states {', '.join(typed)}")
            record = library_material(stated["library"], stated.get("dataset"))
            self.name = self.name or record.name
        self.ply_m = self._thickness(stated, si, record)
        self.lamina = record.lamina if record else self._lamina(stated, si)
        self.held_strengths = [key for key in PLY_STRENGTHS if record and record.lamina.strengths or key in stated]
        self.held_limits = [key for key in STRAIN_LIMITS if record and record.lamina.strain_limits or key in stated]
        if record is None or record.lamina.strengths is None or record.lamina.strain_limits is None:
            self.lamina = self._with_limits(self.lamina, stated, si)
        self.plies = [Ply(material=self.lamina, angle_deg=angle, thickness_m=self.ply_m) for angle in self.angles]
        self.thickness_m = len(self.angles) * self.ply_m
        for key in strip:
            _number(strip[key], f"The strip's {key}")
        self.width_m, self.hole_m, self.length_m = (strip[key] * system["length"][0] if key in strip else None for key in ("width", "hole", "length"))
        if self.width_m and self.hole_m and self.hole_m >= self.width_m:
            raise ValueError(f"The hole, {strip['hole']:g} across, is as wide as the strip, {strip['width']:g}")
        self.left = 1 - self.hole_m / self.width_m if self.hole_m and self.width_m else 1.0  # of the width, beside the hole
        self.section = applied.get("section")
        if self.section not in (None, *SECTIONS):
            raise ValueError(f"The load's section is one of {', '.join(SECTIONS)}, got {self.section!r}")
        self.direction = applied.get("direction")
        if self.direction not in (None, *DIRECTIONS):
            raise ValueError(f"The load's direction is one of {', '.join(DIRECTIONS)}, got {self.direction!r}")
        self.way = self._way(applied)
        self.applied = {key: _number(applied[key], f"The load's {key}", False) * self._factor(key) for key in (WAYS[self.way] if self.way else ()) if key in applied}
        if any(self.applied.values()):  # the signs say it from here on
            self.applied, self.direction = directed(self.applied, self.direction), None
        self.change_k = self._change(warmth)
        if self.direction and self.applied and self.change_k:
            raise MissingValues("The load has a direction and no size", [f"the size of the load {DIRECTION_WORDS[self.direction]}"])
        self.criterion = check.get("criterion") or ("max_strain" if self.held_limits and not self.held_strengths else "max_stress")
        if self.criterion not in PLIES_CRITERIA:
            raise ValueError(f"The criterion is one of {', '.join(PLIES_CRITERIA)}, got {self.criterion!r}")
        self.f12_star = _number(check["f12_star"], "Tsai-Wu's F12*", False) if "f12_star" in check else None
        if self.f12_star is not None and not -1 < self.f12_star < 1:
            raise ValueError(f"Tsai-Wu's F12* is between -1 and 1, got {self.f12_star:g}")
        self.factor = _number(check["factor"], "The factor of safety") if "factor" in check else None
        if self.factor is not None and self.factor < 1:
            raise ValueError(f"The factor of safety is 1 or more, got {self.factor:g}")

    def _factor(self, key: str) -> float:
        if key == "force":
            return force_unit(self.units)[0]
        kind = {**RESULTANTS, **STRESSES}.get(key)
        return UNIT_SYSTEMS[self.units][kind][0] if kind else 1.0

    def _thickness(self, stated: dict, si, record) -> float:
        whole = si("thickness") / len(self.angles) if "thickness" in stated else None
        ply = si("ply_thickness") if "ply_thickness" in stated else None
        if ply and whole and abs(whole / ply - 1) > 0.01:
            raise ValueError(f"The laminate is stated {stated['thickness']:g} thick, and its {len(self.angles)} plies make {len(self.angles) * stated['ply_thickness']:g}: state one of them")
        found = ply or whole or (record.ply_thickness_m if record else None)
        return found or self._filled("thickness", 1.0)

    def _filled(self, key: str, of: float) -> float:
        self.unstated.append(key)
        return _FILL[key][self.fill.get(key, 0)] * of

    def _lamina(self, stated: dict, si) -> Lamina:
        E1 = si("E1") if "E1" in stated else None
        E2 = si("E2") if "E2" in stated else None
        G12 = si("G12") if "G12" in stated else None
        E1 = E1 or self._filled("E1", 1.0 if not E2 else E2 / 9e9)
        E2 = E2 or self._filled("E2", E1)
        G12 = G12 or self._filled("G12", E2)
        nu12 = _number(stated["nu12"], _words("nu12"), positive=False) if "nu12" in stated else self._filled("nu12", 1.0)
        for key in PLY_EXPANSION:
            if key in stated and abs(si(key, False)) > MAX_EXPANSION:
                raise ValueError(f"{_words(key)} is a strain per degree, such as 5e-6, got {stated[key]:g}")
        warm = ThermalExpansion(**{key: si(key, False) for key in PLY_EXPANSION}) if set(PLY_EXPANSION) <= set(stated) else None
        return Lamina(E1=E1, E2=E2, G12=G12, nu12=nu12, thermal_expansion=warm)

    def _with_limits(self, lamina: Lamina, stated: dict, si) -> Lamina:
        """The ply with its strengths and its strains at failure, a number no load here reaches in place of each that is not stated. Strains that are
        not stated are the strengths over the moduli, the ply being linear to failure."""
        far = {key: UNFILLED * getattr(lamina, "G12" if key == "F6" else "E1" if key.startswith("F1") else "E2") for key in PLY_STRENGTHS}
        own = lamina.strengths.model_dump() if lamina.strengths else {}
        strengths = Strengths(**{key: si(key) if key in stated else own.get(key, far[key]) for key in PLY_STRENGTHS})
        lamina = lamina.model_copy(update={"strengths": strengths})
        by_strength = strain_limits_from_strengths(lamina).model_dump()
        held = lamina.strain_limits.model_dump() if lamina.strain_limits else {}
        limits = {key: si(key) if key in stated else held.get(key, by_strength[key]) for key in STRAIN_LIMITS}
        if any(key in stated and limits[key] > LOOSE for key in STRAIN_LIMITS):
            raise ValueError("A strain at failure is a ratio, 0.015 for 1.5 %")
        return lamina.model_copy(update={"strain_limits": StrainLimits(**limits)})

    def _way(self, applied: dict) -> str | None:
        ways = [way for way, keys in WAYS.items() if set(keys) & set(applied)]
        if len(ways) > 1:
            raise ValueError("The load is stated one way: a total force, loads per unit width, stresses over the laminate, or strains")
        return ways[0] if ways else None

    def _change(self, warmth: dict) -> float | None:
        if not warmth:
            return None
        if "change" in warmth:
            if len(warmth) > 1:
                raise ValueError("The temperature is stated as a change, or as the cure's and the one in use")
            return _number(warmth["change"], "The temperature change", False) * UNIT_SYSTEMS[self.units]["delta_T"][0]
        if set(warmth) != {"cure", "service"}:
            missing = ["the temperature it is used at" if "cure" in warmth else "the temperature it cured at"]
            raise MissingValues(f"The temperature is missing: {missing[0]}", missing)
        return (_number(warmth["service"], "The temperature in use", False) - _number(warmth["cure"], "The cure's temperature", False)) * UNIT_SYSTEMS[self.units]["delta_T"][0]

    # ---- the load on the laminate

    def loads(self) -> Loads | None:
        """The forces and moments per unit width the plies' stress is worked from; None where no load is stated. Over the net section where the load says so."""
        if self.way is None:
            return None
        if self.way == "force":
            loads = Loads(Nx=self.applied["force"] / self._width("the width the force acts on"))
        elif self.way == "load":
            loads = Loads(**self.applied)
        elif self.way == "stress":
            loads = Loads(Nx=self.applied.get("sx", 0.0) * self.thickness_m, Ny=self.applied.get("sy", 0.0) * self.thickness_m, Nxy=self.applied.get("sxy", 0.0) * self.thickness_m)
        else:
            return self._strained()
        if self.section == "net" and self.way != "stress" and self.hole_m:
            self._width("the strip's width, for the section beside the hole")
            loads = Loads(**{key: value / self.left for key, value in loads.model_dump().items()})
        return loads

    def _width(self, words: str) -> float:
        if self.width_m is None:
            raise MissingValues(f"The load needs {words}", [words])
        return self.width_m

    def _strained(self) -> Loads:
        """The loads that give the strains stated: one along x or along y alone, or a shear, as a pull free to contract; more than one, held flat."""
        if len(self.applied) == 1:
            key, strain = next(iter(self.applied.items()))
            at = list(STRAINS).index(key)
            unit = Loads(**{list(RESULTANTS)[at]: 1.0})
            each = midplane_response(self.plies, unit)[0][at]
            held = thermomechanical_response(self.plies, Loads(), self.change_k)[0][at] if self._warm() else 0.0
            return Loads(**{list(RESULTANTS)[at]: float((strain - held) / each)})
        eps0 = np.array([self.applied.get(key, 0.0) for key in STRAINS])
        whole = abd_matrix(self.plies) @ np.concatenate([eps0, np.zeros(3)])
        if self._warm():
            whole = whole - np.concatenate(thermal_resultants(self.plies, self.change_k))
        return Loads(**{key: float(value) for key, value in zip(RESULTANTS, whole, strict=True)})

    def lacks(self) -> list[str]:
        """What the load or the temperature change stated needs to be worked."""
        try:
            self.loads()
        except MissingValues as exc:
            return list(exc.missing)
        return ["the ply's thermal expansion along and across its fibres"] if self.change_k and self.lamina.thermal_expansion is None else []

    def _warm(self) -> bool:
        return self.change_k is not None and self.change_k != 0 and self.lamina.thermal_expansion is not None


def _words(key: str) -> str:
    if key in ELASTIC_WORDS:
        return ELASTIC_WORDS[key].capitalize()
    if key in STRENGTH_WORDS:
        return f"The ply's strength {STRENGTH_WORDS[key]}"
    return {"ply_thickness": "The ply's thickness", "thickness": "The laminate's thickness", "alpha1": "The ply's expansion along its fibres", "alpha2": "The ply's expansion across its fibres"}.get(key, f"The ply's {key}")


# ---- the numbers of one working


def _surfaces(lam: Laminate, loads: Loads) -> tuple[np.ndarray, np.ndarray, list[PlySurface]]:
    if lam._warm():
        eps0, kappa = thermomechanical_response(lam.plies, loads, lam.change_k)
        return eps0, kappa, thermal_ply_surfaces(lam.plies, eps0, kappa, lam.change_k)
    eps0, kappa = midplane_response(lam.plies, loads)
    return eps0, kappa, ply_surfaces(lam.plies, eps0, kappa)


def _list(values, factor: float = 1.0) -> list[float]:
    """Numbers in the report's units, with a trace of round-off beside the largest given as nought."""
    values = np.asarray(values, dtype=float) / factor
    most = float(np.max(np.abs(values))) if values.size else 0.0
    return np.where(np.abs(values) <= 1e-9 * most, 0.0, values).tolist()


def _constants(lam: Laminate) -> dict:
    found, unit = engineering_constants(lam.plies), lam.out["modulus"][0]
    out = {"Ex": found.Ex / unit, "Ey": found.Ey / unit, "Gxy": found.Gxy / unit, "nu_xy": found.nu_xy, "nu_yx": found.nu_yx, "eta_xs": found.eta_xs, "eta_ys": found.eta_ys}
    out = {key: 0.0 if key.startswith("eta") and abs(value) < 1e-9 else value for key, value in out.items()}
    _a, _b, d = abd_compliance(lam.plies)
    h3 = lam.thickness_m**3
    out |= {"bending_Ex": float(12 / (h3 * d[0, 0])) / unit, "bending_Ey": float(12 / (h3 * d[1, 1])) / unit}
    if lam.lamina.thermal_expansion is not None:
        alpha = lam.out["alpha"][0]
        out["expansion"] = _list(thermomechanical_response(lam.plies, Loads(), 1.0)[0], alpha)
    return out


def _matrices(lam: Laminate) -> dict:
    whole = abd_matrix(lam.plies)
    a, b, d = abd_compliance(lam.plies)
    blocks = {"A": whole[:3, :3], "B": whole[:3, 3:], "D": whole[3:, 3:], "a": a, "b": b, "d": d}
    A, B = blocks["A"], blocks["B"]
    if float(np.max(np.abs(B))) <= 1e-9 * float(np.max(np.abs(A))) * lam.thickness_m:
        blocks["B"], blocks["b"] = np.zeros((3, 3)), np.zeros((3, 3))
    for key in ("A", "D", "a", "d"):
        block = blocks[key]
        scale = np.sqrt(np.outer(np.abs(np.diag(block)), np.abs(np.diag(block))))
        blocks[key] = np.where(np.abs(block) <= 1e-9 * scale, 0.0, block)
    return {key: (block / lam.out[key][0]).tolist() for key, block in blocks.items()}


def _limits_met(states) -> set[str]:
    """The strengths that any of these states, each a ply's stress or its strain where that is what is held to a limit, goes towards."""
    s1, s2, t12 = np.reshape(states, (-1, 3)).T
    small = 1e-6 * max(float(np.max(np.abs(states))), 1e-300)
    met = {"F1t": s1 > small, "F1c": s1 < -small, "F2t": s2 > small, "F2c": s2 < -small, "F6": np.abs(t12) > small}
    return {key for key, where in met.items() if np.any(where)}


def _held(lam: Laminate, criterion: str) -> list[str]:
    """The strengths a criterion can be worked with, by the strengths' names: for the strains, those stated or a strength over its modulus."""
    if criterion != "max_strain":
        return lam.held_strengths
    return [key for key in PLY_STRENGTHS if key in lam.held_strengths or _LIMIT_OF[key] in lam.held_limits]


def _toward(lam: Laminate, criterion: str, stress_12) -> np.ndarray:
    """What a criterion holds to its limits in a ply: its strain for the maximum strain, its stress for the others."""
    return _mechanical_strain_12(lam.lamina, stress_12) if criterion == "max_strain" else np.asarray(stress_12, dtype=float)


def _picked_from(lam: Laminate, criterion: str, stresses) -> list[float]:
    """What a criterion picks the first to fail from: each stress's parts that a stated strength can hold, a strain as a share of its limit, and nought for
    one so far below the largest that no strength it is held to is near."""
    held = PLY_STRENGTHS if criterion in ("tsai_hill", "tsai_wu") else _held(lam, criterion)
    kept = [any(key in held for key in keys) for keys in (("F1t", "F1c"), ("F2t", "F2c"), ("F6",))]
    limits = lam.lamina.strain_limits
    size = np.array([limits.eps1t, limits.eps2t, limits.gamma12]) if criterion == "max_strain" else np.ones(3)
    parts = np.concatenate([np.where(kept, _toward(lam, criterion, stress) / size, 0.0) for stress in stresses])
    return np.where(np.abs(parts) <= SAME * np.max(np.abs(parts)), 0.0, parts).tolist()


def _workable(lam: Laminate, criterion: str) -> bool:
    """Whether a criterion can be worked at all with the strengths stated: Tsai-Wu's one curve takes the five of them, whatever way a ply is loaded."""
    return criterion != "tsai_wu" or len(_held(lam, criterion)) == len(PLY_STRENGTHS)


def _unheld(lam: Laminate, criterion: str, faces) -> set[str]:
    """The strengths that nobody stated and that a ply is loaded towards in any of these faces."""
    return _limits_met([_toward(lam, criterion, face.stress_12) for face in faces]) - set(_held(lam, criterion))


def _beyond(lam: Laminate, stress_12) -> bool:
    """Whether a stress is one that only the number standing for a strength nobody stated could bear."""
    return float(np.max(np.abs(stress_12))) > 1e-3 * UNFILLED * lam.lamina.E1


def _failure(lam: Laminate, loads: Loads, criterion: str, f12_star: float | None):
    """The first ply to fail; None where nothing takes a ply to the criterion: all it is loaded towards are strengths nobody stated, or it carries no stress."""
    try:
        if not np.any(loads.as_vector()):
            return first_ply_failure_thermal(lam.plies, lam.change_k, criterion, f12_star)
        return first_ply_failure_combined(lam.plies, Loads(), loads, lam.change_k if lam._warm() else None, criterion, f12_star)
    except ValueError:  # what they say of such a load; the plies, the criterion and F12* are checked before
        return None


def _first(found):
    """The first in the stack of the plies that fail together, so that round-off does not choose between them."""
    return next(check for check in found.checks if check.strength_ratio <= found.strength_ratio * (1 + SAME))


def _strength(lam: Laminate, loads: Loads | None) -> dict | None:
    """The first ply's failure, on the net section where there is a hole; None where no strength is stated, or none that a ply is loaded towards, and by
    Tsai-Wu where one of the five it takes is not."""
    if not _held(lam, lam.criterion) or not _workable(lam, lam.criterion):
        return None
    out, given = lam.out, loads is not None and bool(np.any(loads.as_vector()))
    thermal_only = not given and lam._warm() and lam.direction is None
    if not given and not thermal_only:
        key, sign = DIRECTIONS[lam.direction or "tension"]
        loads = Loads(**{key: sign * 1e6 * lam.thickness_m})  # 1 MPa over the laminate
    elif thermal_only:
        loads = Loads()
    left = 1.0 if thermal_only else lam.left
    net = 1.0 if lam.section == "net" else left  # the plies' own loads are the net section's already, or grow to it beside the hole
    f12 = (F12_TAKEN if lam.f12_star is None else lam.f12_star) if lam.criterion == "tsai_wu" else None
    found = _failure(lam, loads, lam.criterion, f12)
    if found is None:
        return None
    ratio = found.strength_ratio * net
    if not math.isfinite(ratio) or _beyond(lam, found.governing.stress_12):
        return None
    first = _first(found)
    applied = loads.as_vector() * found.strength_ratio  # what the laminate itself carries, over the section that fails
    whole = applied * left  # and per unit of the whole width
    per_angle: dict[float, dict] = {}
    for check in found.checks:
        held = per_angle.get(check.angle_deg)
        if held is None or check.strength_ratio * net < held["ratio"]:
            per_angle[check.angle_deg] = {"angle": check.angle_deg, "ratio": check.strength_ratio * net, "mode": _mode(lam, check.stress_12, check.mode)}
    eps0, _kappa, faces = _surfaces(lam, Loads(**dict(zip(RESULTANTS, applied, strict=True))))
    at_rest = _surfaces(lam, Loads())[2] if lam._warm() else []  # what the temperature leaves alone, and does not grow with the load
    unstated = _unheld(lam, lam.criterion, [*faces, *at_rest])  # each stress goes straight from the one at rest to the one at failure
    no_width = lam.hole_m is not None and lam.width_m is None  # what the hole takes out of the section is not known
    given_net = no_width and lam.section == "net"
    state = next(face for face in faces if face.ply_index == first.ply_index and math.isclose(face.z_m, first.z_m, abs_tol=1e-15))
    rows = {
        "criterion": lam.criterion, "f12_star": f12, "f12_taken": lam.criterion == "tsai_wu" and lam.f12_star is None,
        "ratio": ratio if given or thermal_only else None, "ply": first.ply_index + 1, "angle": first.angle_deg, "mode": _mode(lam, first.stress_12, first.mode),
        "also": sorted(({angle for angle, row in per_angle.items() if math.isclose(row["ratio"], ratio, rel_tol=1e-6)} - {first.angle_deg})),
        "stress_12": _list(state.stress_12, out["stress"][0]), "load": None if given_net else _resultants(lam, whole), "stress": _list(applied[:3] / lam.thickness_m, out["stress"][0]),
        "gross_stress": None if given_net else _list(whole[:3] / lam.thickness_m, out["stress"][0]), "strain": _list(eps0),
        "force": whole[0] * lam.width_m / out["force"][0] if lam.width_m and not thermal_only and np.any(whole[:1]) and not np.any(whole[1:]) else None,
        "temperature_change": lam.change_k * found.strength_ratio / out["delta_T"][0] if thermal_only else None,
        "section": "net" if lam.hole_m and lam.width_m or given_net else "gross",
        "by_angle": [per_angle[angle] for angle in sorted(per_angle, key=lambda a: per_angle[a]["ratio"])],
        "unstated": [key for key in PLY_STRENGTHS if key in unstated],
        "at_most": bool(unstated) or no_width and not given_net, "temperature_alone": bool(ratio == 0),
        "holds": None, "factor": lam.factor,
        "margin": margin_of_safety(ratio, lam.factor or 1.0) if given else None, "index": _index(lam, state.stress_12 / ratio, lam.criterion, f12) if given and not lam._warm() else None,
        "others": [], "picked_from": _picked_from(lam, lam.criterion, [face.stress_12 for face in (*faces, *at_rest)]),
    }
    if given and (ratio < (lam.factor or 1.0) or not rows["at_most"]):  # with a strength or a width not stated it can be said to fail, never to hold
        rows["holds"] = bool(ratio >= (lam.factor or 1.0))
    one = loads.as_vector() / net  # the load at a ratio of 1
    along, pulled = float(one[0] / lam.thickness_m / out["stress"][0]), lam.width_m and not thermal_only and one[0] and not np.any(one[1:])
    for row in rows["by_angle"]:  # the load each angle's plies would fail at with every other ply whole
        row |= {"stress": along * row["ratio"] if along and not thermal_only else None, "force": one[0] * left * row["ratio"] * lam.width_m / out["force"][0] if pulled else None}
    for criterion in () if rows["temperature_alone"] else PLIES_CRITERIA:
        if criterion == lam.criterion or not _workable(lam, criterion):
            continue
        f12 = (F12_TAKEN if lam.f12_star is None else lam.f12_star) if criterion == "tsai_wu" else None
        other = _failure(lam, loads, criterion, f12)
        if other and not _unheld(lam, criterion, [*_surfaces(lam, Loads(**dict(zip(RESULTANTS, loads.as_vector() * other.strength_ratio, strict=True))))[2], *at_rest]):
            other_first = _first(other)
            size, each = other.strength_ratio * net, one * other.strength_ratio * net
            rows["others"].append({"criterion": criterion, "ratio": size if given or thermal_only else None, "angle": other_first.angle_deg, "f12_star": f12,
                                   "mode": _mode(lam, other_first.stress_12, other_first.mode), "stress": _list(each[:3] / lam.thickness_m, out["stress"][0]), "force": each[0] * left * lam.width_m / out["force"][0] if pulled else None,
                                   "load": None if given_net else _resultants(lam, each * left), "picked_from": _picked_from(lam, criterion, [face.stress_12 for face in (*faces, *at_rest)])})
    return rows


def _index(lam: Laminate, stress_12, criterion: str, f12_star: float | None) -> float:
    """The criterion's own index at the load stated, 1 at failure: its quadratic for Tsai-Wu and Tsai-Hill, the largest share of a limit for the others."""
    if criterion == "tsai_hill":
        return tsai_hill_index(stress_12, lam.lamina.strengths)
    if criterion == "tsai_wu":
        s = lam.lamina.strengths
        f1, f2, f11, f22 = 1 / s.F1t - 1 / s.F1c, 1 / s.F2t - 1 / s.F2c, 1 / (s.F1t * s.F1c), 1 / (s.F2t * s.F2c)
        s1, s2, t12 = stress_12
        return f1 * s1 + f2 * s2 + f11 * s1**2 + f22 * s2**2 + (t12 / s.F6) ** 2 + 2 * f12_star * math.sqrt(f11 * f22) * s1 * s2
    zero, state = np.zeros(3), np.asarray(stress_12, dtype=float)
    blank = PlySurface(0, 0.0, 0.0, zero, zero, zero, zero)
    return 1 / face_strength_ratio(criterion, lam.lamina, blank, PlySurface(0, 0.0, 0.0, zero, zero, zero, state), None)[0]


def _mode(lam: Laminate, stress_12, mode: str) -> str:
    """How a ply fails: the criterion's own word, or for one that gives none, the strength its stress is the largest share of."""
    if mode not in ("interactive", "none"):
        return {"longitudinal tensile strain": MODES["F1t"], "longitudinal compressive strain": MODES["F1c"], "transverse tensile strain": MODES["F2t"],
                "transverse compressive strain": MODES["F2c"], "in-plane shear strain": MODES["F6"]}.get(mode, mode)
    s = lam.lamina.strengths
    shares = {"F1t": stress_12[0] / s.F1t, "F1c": -stress_12[0] / s.F1c, "F2t": stress_12[1] / s.F2t, "F2c": -stress_12[1] / s.F2c, "F6": abs(stress_12[2]) / s.F6}
    return MODES[max(shares, key=shares.get)]


def _resultants(lam: Laminate, vector) -> list[float]:
    return [*_list(vector[:3], lam.out["N"][0]), *_list(vector[3:], lam.out["M"][0])]


def _last(lam: Laminate, loads: Loads | None) -> dict | None:
    """The laminate after its first ply: each ply that fails loses what its mode takes, and the load is put on again. The largest load carried is the last."""
    if not lam.held_strengths:
        return None
    given = loads is not None and bool(np.any(loads.as_vector()))
    if not given:
        key, sign = DIRECTIONS[lam.direction or "tension"]
        loads = Loads(**{key: sign * 1e6 * lam.thickness_m})
    net = 1.0 if lam.section == "net" else lam.left
    cracked, broken, steps, reaches, best = set(), set(), [], [], 0.0
    own = lam.lamina
    along = Lamina(E1=own.E1, E2=own.E2 * CRACKED, G12=own.G12 * CRACKED, nu12=0.0, strengths=own.strengths)
    gone = Lamina(E1=own.E1 * CRACKED, E2=own.E2 * CRACKED, G12=own.G12 * CRACKED, nu12=0.0, strengths=own.strengths)
    unstated: set[str] = set()
    states: list = []
    whole = lam.hole_m is None or lam.width_m is not None or lam.section != "net"  # whether what the whole width carries is known
    for _round in range(2 * len(lam.plies)):
        plies = [ply.model_copy(update={"material": gone if n in broken else along if n in cracked else own}) for n, ply in enumerate(lam.plies)]
        eps0, kappa = midplane_response(plies, loads)
        reach: dict[int, tuple[float, str]] = {}
        now: list = []
        for face in ply_surfaces(plies, eps0, kappa):
            n = face.ply_index
            if n in broken:
                continue
            zero = np.zeros(3)
            stress = face.stress_12 * ([1.0, 0.0, 0.0] if n in cracked else [1.0, 1.0, 1.0])
            ratio, mode = face_strength_ratio("max_stress", own, PlySurface(n, 0.0, 0.0, zero, zero, zero, zero), PlySurface(n, 0.0, 0.0, zero, zero, zero, stress), None)
            if n not in reach or ratio < reach[n][0]:
                reach[n] = (ratio, mode)
            now.append(stress)
        if now:
            unstated |= _limits_met(now) - set(lam.held_strengths)
        states += now
        if not reach:
            break
        least = min(ratio for ratio, _mode_ in reach.values())
        strain = max(float(np.max(np.abs(eps0 + side * lam.thickness_m / 2 * kappa))) for side in (-1, 1))  # at its two outer faces: bent, its middle need not stretch
        if not math.isfinite(least) or _beyond(lam, [least * stress for stress in now]) or least * strain > LOOSE:
            break
        failed = {n: mode for n, (ratio, mode) in reach.items() if ratio <= least * (1 + 1e-6)}
        best = max(best, least)
        reaches.append(least)
        load = loads.as_vector() * least
        steps.append({"ratio": least * net if given else None, "angles": sorted({lam.angles[n] for n in failed}), "mode": failed[min(failed)], "stress": _list(load[:3] / lam.thickness_m, lam.out["stress"][0]),
                      "load": _resultants(lam, load * lam.left) if whole else None})
        fibres = {n for n, mode in failed.items() if mode in (MODES["F1t"], MODES["F1c"])}
        broken |= fibres
        cracked |= set(failed) - fibres
    if not steps:
        return None
    first = reaches[0]
    load = loads.as_vector() * best
    return {"ratio": best * net if given else None, "stress": _list(load[:3] / lam.thickness_m, lam.out["stress"][0]), "load": _resultants(lam, load * lam.left) if whole else None,
            "force": load[0] * lam.left * lam.width_m / lam.out["force"][0] if lam.width_m and not np.any(load[1:]) else None, "after_first": bool(best > first * (1 + 1e-6)), "steps": steps,
            "unstated": [key for key in PLY_STRENGTHS if key in unstated],
            "at_most": bool(unstated) or lam.hole_m is not None and lam.width_m is None and lam.section != "net", "picked_from": _picked_from(lam, "max_stress", states)}


def _along(lam: Laminate) -> bool:
    """Whether the load is a pull or a push along x and nothing else, which is what is taken where none is stated."""
    return lam.direction in (None, "tension", "compression") and all(key in ("force", "Nx", "sx", "ex") for key, value in lam.applied.items() if value or lam.way == "strain")


def _hole(lam: Laminate) -> dict | None:
    """The stress at a hole's edge over the gross section's, for a load along x alone or none stated; none for any other, whose peak is another."""
    if lam.hole_m is None or not _along(lam):
        return None
    c = engineering_constants(lam.plies)
    if not is_symmetric(lam.plies) or abs(c.eta_xs) > 1e-6:
        return None
    wide = 1 + math.sqrt(2 * (math.sqrt(c.Ex / c.Ey) - c.nu_xy) + c.Ex / c.Gxy)
    share = lam.hole_m / lam.width_m if lam.width_m else None
    return {"wide": wide, "strip": wide * (2 + (1 - share) ** 3) / (3 * (1 - share)) if share else None}


def _worked(lam: Laminate) -> dict:
    """Everything one working gives, with whatever it was filled with."""
    out, loads = lam.out, None if lam.lacks() else lam.loads()
    h = lam.thickness_m
    report: dict = {"constants": _constants(lam), "matrices": _matrices(lam), "thickness": h / out["length"][0], "ply_thickness": lam.ply_m / out["length"][0]}
    warm = lam._warm()
    report |= {"load": None, "section": None, "stress": None, "force": None, "strain": None, "plies": None, "hole": _hole(lam)}
    if loads is not None or warm:
        carried = (loads or Loads()).as_vector()
        eps0, kappa, faces = _surfaces(lam, loads or Loads())
        kappa = np.where(np.abs(kappa) * h <= 1e-9 * np.max(np.abs(eps0)), 0.0, kappa)
        report["strain"] = {"eps": _list(eps0), "kappa": _list(kappa, out["kappa"][0]), "stretch": eps0[0] * lam.length_m / out["length"][0] if lam.length_m else None,
                            "contraction": eps0[1] * lam.width_m / out["length"][0] if lam.width_m else None}
        report["plies"] = [{"n": n + 1, "angle": lam.angles[n], "faces": [{"z": face.z_m / out["length"][0], "strain_12": _list(face.strain_12), "strain_xy": _list(face.strain_xy),
                                                                          "stress_12": _list(face.stress_12, out["stress"][0]), "stress_xy": _list(face.stress_xy, out["stress"][0])} for face in faces[2 * n:2 * n + 2]]}
                           for n in range(len(lam.angles))]
        if loads is not None:
            net_loaded = lam.section == "net" and lam.hole_m is not None
            gross = carried * lam.left
            if not net_loaded:
                gross = carried
            elif not lam.width_m:
                gross = None  # the stress beside the hole is stated, and what the whole width carries is not known
            report["load"] = None if gross is None else _resultants(lam, gross)
            report["stress"] = _list(carried[:3] / h, out["stress"][0])
            report["section"] = {"gross": None, "net": carried[0] / h / out["stress"][0]} if gross is None else {"gross": gross[0] / h / out["stress"][0], "net": gross[0] / h / lam.left / out["stress"][0] if lam.hole_m and lam.width_m else None}
            report["force"] = gross[0] * lam.width_m / out["force"][0] if lam.width_m else None
    ready = not lam.lacks()  # else a load would be worked without the load or the temperature stated
    report["strength"] = _strength(lam, loads) if ready else None
    report["last"] = _last(lam, loads) if ready else None
    return _plain(report)


# ---- what nothing unstated moves


def _plain(value):
    """A report in Python's own numbers."""
    if isinstance(value, dict):
        return {key: _plain(held) for key, held in value.items()}
    if isinstance(value, list):
        return [_plain(held) for held in value]
    return value.item() if isinstance(value, np.generic) else value


def _agree(one, other, size: float = 0.0):
    """A report's numbers that are the same in both workings; null for one that is not."""
    if isinstance(one, dict) and isinstance(other, dict):
        return {key: _agree(one[key], other.get(key)) for key in one}
    if isinstance(one, list) and isinstance(other, list):
        if len(one) != len(other):
            return None
        numbers = [abs(value) for value in (*one, *other) if isinstance(value, (int, float)) and not isinstance(value, bool)]
        return [_agree(a, b, max(numbers, default=0.0)) for a, b in zip(one, other, strict=True)]
    if isinstance(one, bool) or isinstance(other, bool) or not (isinstance(one, (int, float)) and isinstance(other, (int, float))):
        return one if one == other else None
    return one if abs(one - other) <= SAME * max(abs(one), abs(other), 1e-3 * size) else None


def _both(data: dict, moved: list[str] | None = None) -> tuple[Laminate, dict]:
    """The laminate and its report with only what nothing unstated moves, or nothing of those named in `moved`."""
    lam = Laminate(data)
    moved = lam.unstated if moved is None else moved
    workings = [_worked(lam), *(_worked(Laminate(data, {key: 1})) for key in moved)]
    if len(moved) > 1:
        workings.append(_worked(Laminate(data, dict.fromkeys(moved, 1))))
    found = workings[0]
    for other in workings[1:]:
        found = _agree(found, other)
    for ask in ("strength", "last"):
        found[ask] = _settled(found[ask], [working[ask] for working in workings])
    # a strength left out can lower a load as well as raise it in Tsai-Hill's cross term, and after a first ply that would have cracked and passed its load on
    for ask in ("last", "strength") if lam.criterion == "tsai_hill" else ("last",):
        if found[ask] and found[ask]["unstated"]:
            lam.lacking[ask], found[ask] = found[ask]["unstated"], None
    return lam, found


def _settled(row: dict | None, workings: list[dict | None]) -> dict | None:
    """A load that something fails at, kept only where everything it was picked from is the same in every working: the least of many can be alike in
    two of them and another one's at the real value."""
    if row is None or not _whole(row.pop("picked_from")) or not _whole(row["stress"]) or "mode" in row and (row["mode"] is None or row["angle"] is None) or "steps" in row and row["steps"] is None:
        return None
    row["unstated"] = [key for key in PLY_STRENGTHS if any(key in working["unstated"] for working in workings)]
    row["at_most"] = any(working["at_most"] for working in workings)
    moves = row["ratio"] is None and any(working["ratio"] is not None for working in workings)  # the load stated over the one it fails at
    if moves and not any(row["stress"]):  # a laminate that only bends, whose load at failure is not known either
        return None
    if moves or row["at_most"] and row.get("holds"):
        row["holds"] = None  # alike in both workings, which are not the real value's
    if "others" in row:
        row["others"] = [other for other in row["others"] or [] if other and _whole(other.pop("picked_from")) and _whole(other["stress"]) and (other["ratio"] is not None or any(other["stress"]))]
    return row


def _whole(value) -> bool:
    if isinstance(value, dict):
        return all(_whole(v) for v in value.values())
    return all(_whole(v) for v in value) if isinstance(value, list) else value is not None


def _answers(report: dict, asks: str, lam: Laminate) -> bool:
    """Whether a report holds what a question asks for."""
    if asks == "stiffness":
        return _whole({key: report["constants"][key] for key in ("Ex",)})
    if asks == "matrices":
        return _whole({key: report["matrices"][key] for key in "ABD"})
    if asks == "section":
        return bool(report["section"]) and report["section"]["gross"] is not None and (report["section"]["net"] is not None or not (lam.hole_m and lam.width_m))
    if asks == "strain":
        return bool(report["strain"]) and _whole(report["strain"]["eps"][:1])
    if asks == "stress":
        return bool(report["plies"]) and all(_whole(face["stress_12"]) for ply in report["plies"] for face in ply["faces"])
    if asks in ("strength", "last"):
        found = report[asks]
        if found and found["ratio"] is None and any(lam.applied.values()):
            return False  # whether it holds the load stated is not known
        return bool(found) and _whole(found["stress"]) and (lam.width_m is None or lam.direction not in (None, "tension", "compression") or found["force"] is not None or found["load"] is not None and _whole(found["load"]))
    if asks == "hole":
        return bool(report["hole"]) and report["hole"]["wide"] is not None
    return True


def _needs(lam: Laminate, asks: str) -> list[str]:
    """What a question asks for that no value stands in place of: a load, a strength, a hole."""
    loaded = lam.way is not None
    if asks in ("strength", "last", "stress", "strain", "section") and lam.lacks():
        return lam.lacks()
    if asks in ("strength", "last", "section") and lam.hole_m is not None and lam.width_m is None and (asks == "section" or lam.section != "net"):
        return ["the strip's width, for the section beside the hole"]
    if asks in ("stress", "strain") and not loaded and not lam._warm() or asks == "section" and not loaded:
        return ["the load"]
    if asks in ("strength", "last"):
        held = _held(lam, lam.criterion) if asks == "strength" else lam.held_strengths
        if not held:
            return ["the ply's strengths: along and across its fibres in tension and in compression, and in shear"]
        if asks == "strength" and not _workable(lam, lam.criterion):
            return [f"the ply's strength {STRENGTH_WORDS[key]}, which Tsai-Wu takes" for key in PLY_STRENGTHS if key not in held]
    if asks == "hole" and lam.hole_m is None:
        return ["the hole's diameter"]
    return []


def _what_whole_asks(lam: Laminate) -> list[str]:
    """What an answer to a statement with no question of its own gives: its strength where strengths are stated, else its strain or its stiffness."""
    if _held(lam, lam.criterion):
        return ["strength"]
    return ["strain", "stress"] if lam.way or lam._warm() else ["stiffness"]


def plies_left(data: dict, asks: tuple[str, ...] | list[str] = ("whole",)) -> list[str]:
    """What a question still needs, each in an engineer's words, and nothing that its answer does not depend on."""
    try:
        lam = Laminate(data)
    except MissingValues as exc:
        return list(exc.missing)
    out: list[str] = []
    wanted = [part for ask in asks for part in (_what_whole_asks(lam) if ask == "whole" else [ask])]
    for ask in dict.fromkeys(wanted):
        out += _needs(lam, ask)
    if out:
        return list(dict.fromkeys(out))
    lam, whole = _both(data)
    for ask in dict.fromkeys(wanted):
        if _answers(whole, ask, lam):
            continue
        if ask in ("strength", "last") and (ask in lam.lacking or not lam.unstated):  # else a ply is loaded towards none of the strengths stated
            held = _held(lam, lam.criterion) if ask == "strength" else lam.held_strengths
            out += [f"the ply's strength {STRENGTH_WORDS[key]}" for key in lam.lacking.get(ask, PLY_STRENGTHS) if key not in held]
            continue
        if not lam.unstated:
            continue
        moved = [key for key in lam.unstated if not _answers(_both(data, [key])[1], ask, lam)] or lam.unstated
        out += [ELASTIC_WORDS.get(key, "the ply's thickness") for key in moved]
    return list(dict.fromkeys(out))


def plies_report(data: dict) -> dict:
    """The laminate worked: every number that what is stated gives, null where one not stated moves it, in the table's units with their names."""
    lam, found = _both(data)
    symmetric = is_symmetric(lam.plies)
    found |= {
        "units": {key: name for key, (_factor, name) in lam.out.items()}, "angles": list(lam.angles), "symmetric": bool(symmetric), "balanced": bool(is_balanced(lam.plies)),
        "way": lam.way, "given": lam.section or ("gross" if lam.hole_m else None), "direction": lam.direction, "width": _shown(lam, lam.width_m), "hole_size": _shown(lam, lam.hole_m), "length": _shown(lam, lam.length_m),
        "temperature_change": None if lam.change_k is None else lam.change_k / lam.out["delta_T"][0], "unstated": list(lam.unstated),
        "even": found["plies"] is not None and all(np.allclose(np.nan_to_num(np.array(ply["faces"][0]["stress_12"], dtype=float)), np.nan_to_num(np.array(ply["faces"][1]["stress_12"], dtype=float)), rtol=1e-6, atol=1e-9) for ply in found["plies"]),
    }
    return found | {"assumptions": _assumptions(lam, found, symmetric), "not_checked": _not_checked(lam, found)}


def _shown(lam: Laminate, value: float | None) -> float | None:
    return None if value is None else value / lam.out["length"][0]


def _assumptions(lam: Laminate, found: dict, symmetric: bool) -> list[str]:
    out = ["Laminate theory: the plies are bonded perfectly, each is in plane stress and elastic up to its strength, and plane sections stay plane. It holds away from edges, grips and holes.",
           "Angles are from the load's direction, x. Ply 1 is the first listed and lies at the bottom face."]
    if len(lam.applied) == 1 and lam.way == "strain":
        out.append("One strain is stated, so the laminate is taken as pulled along it alone, free to contract.")
    elif lam.way == "strain":
        out.append("The laminate is taken as held flat to the strains stated, and one that is not stated as nought.")
    if not symmetric:
        out.append("The layup is not symmetric, so it is taken as free to bend and twist as it is loaded. Grips that hold it flat make it stiffer.")
    if lam._warm():
        out.append("The stress left by the temperature change is held as the load grows, and the ply's values are taken as the same at both temperatures.")
    strength = found["strength"]
    if strength and lam.criterion == "max_strain" and not lam.held_limits:
        out.append("The strains at failure are the strengths over the moduli: the ply is taken as linear to failure.")
    if strength and strength["temperature_alone"]:
        out.append("The temperature change alone takes a ply to its strength, before any load.")
    if strength and strength["f12_taken"]:
        out.append(f"Tsai-Wu's interaction term is not stated, so F12* = {F12_TAKEN:g} is taken.")
    if strength and lam.hole_m and lam.width_m:
        out.append("The strength is checked with the load over the width left beside the hole, as an average.")
    if found["last"]:
        out.append("After the first ply: a ply that cracks along its fibres keeps its stiffness along them only, and one whose fibres break keeps none. Maximum stress decides each, and no stress from a temperature change is in it.")
    if found["hole"]:
        out.append("The peak at the hole's edge is for a load along x, and takes the laminate as one material and elastic, with a correction for the strip's width that is exact for an isotropic strip only.")
    return out


def _not_checked(lam: Laminate, found: dict) -> list[str]:
    out = []
    unstated = [key for key in PLY_STRENGTHS if any(found[ask] and key in found[ask]["unstated"] for ask in ("strength", "last"))]
    if unstated:
        out.append("failure " + " or ".join(STRENGTH_WORDS[key] for key in unstated) + ", whose strength is not stated though plies are loaded that way")
    if lam.hole_m and lam.width_m is None and lam.section != "net":
        out.append("the width the hole takes out of the section, since no width is stated: every strength is over the whole section, and at most the one given")
    if lam.hole_m:
        out.append("the peak of stress at the hole's edge, which the plies' stress here does not hold" + ("" if _along(lam) else ", nor is it given for a load that is not along x alone"))
    out.append("plies that part from each other, at a free edge above all")
    down = lam.way and any(value < 0 for key, value in lam.applied.items() if key in ("force", "Nx", "Ny", "sx", "sy", "ex", "ey")) or lam.direction in ("compression", "compression_across")
    if down:
        out.append("buckling")
    if lam.change_k is None:
        out.append("the stress left by the cure")
    return [*out, "moisture, fatigue and impact"]

