"""A bonded joint stated by the engineer and worked by hand (ADR-0184): two adherends bonded along a stepped lap, solved on the
stepped lap's shear-lag model of ADR-0130 for each adhesive stated, one at a time.

    units = "mm-MPa"                 # or "SI", "US", "psi": the systems of units.py
    middle = "load_in" (optional)    # or "load_out": the joint is a double lap stated whole, this adherend in its middle, bonded on both
                                     # faces to two of the other; left out, a single bond between the two adherends
    doubler = "load_out" (optional)  # the load-out adherend is a doubler: it ends at both ends of the bond, and the load-in one runs on past both
    [adherends.load_in]   modulus, shear_modulus, transverse_shear_modulus, thermal_expansion, tension_strength, compression_strength, free_length, name  # the adherend the load comes in through; it ends at the joint's far end
    [adherends.load_out]  modulus, shear_modulus, transverse_shear_modulus, thermal_expansion, tension_strength, compression_strength, free_length, name  # the adherend the load leaves through; its tip is at the joint's start
                          # both adherends' modulus for a load along the joint, both in-plane shear moduli for a shear load; name optional;
                          # both transverse shear moduli where the adherends are to shear through their thickness too;
                          # both coefficients of thermal expansion along the joint with a temperature change; one may be negative;
                          # an adherend's strength along the load, in tension and in compression, where the load that breaks it is asked for
                          # or its plies in place of a strength, and of a modulus if wanted: see "An adherend of plies" below;
                          # how far it runs on alone outside the bond, to an end that is held but can turn (amendment 46): not stated, taken as far enough
    [[steps]]   length, load_in_thickness, load_out_thickness, and optional: load_in_modulus, load_out_modulus, load_in_shear_modulus,
                load_out_shear_modulus, load_in_transverse_shear_modulus, load_out_transverse_shear_modulus,
                load_in_thermal_expansion, load_out_thermal_expansion, load_in_layup, load_out_layup
    [[adhesives]]  shear_modulus, thickness, shear_strength (optional), name (optional)
                   plastic_strain (optional)  # the shear strain it takes past its elastic limit, a ratio (0.5 is 50 %), before it fails
                   peel_strength (optional)  # the stress across the bondline it takes, held against the peel at the bond's ends (amendment 46)
                   tensile_modulus (optional)  # the peel is worked with it; three times the shear modulus, the most an isotropic adhesive has, when not stated
                   design_strain or design_share (optional)  # a shear strain the load is asked at: the whole strain, or the share of the plastic
                                     # strain used past the elastic one (0.25 is the elastic strain and a quarter of the plastic one)
    [applied]   load (optional)      # along the joint, per unit width, tension positive
                shear (optional)     # the in-plane shear load, per unit width
                width (optional)     # the width the load acts on: the answer then gives each load as a total on it too
                force_on (optional)  # the load was a total force on that width: "joint", "strip" or "unclear", which says what another width does to it
                strip (optional)     # the width of the strip that force is on, once the joint's own is stated
    [safety]    factor (optional)    # the factor of safety asked for, on the load alone: 1.5 is one and a half times the load stated; 1 when not stated (amendment 50)
    [temperature]  change            # the joint's temperature less the one at which it is free of stress, below zero on cooling
                   cure, service     # or the two temperatures: where it is free of stress, its cure's, and where it is loaded
    [stations]  divisions (optional) # equal parts of every step whose ends are reported; 1, the steps' ends alone, when not stated
                at (optional)        # places reported besides, each {step, fraction} (0 its start, 1 its end) or {x, unit (optional)}
    [[held]]    load, load_share, shear or shear_share  # one of them: a load held while the other is raised to the elastic limit, a share
                                     # being of that load's own elastic limit alone (0.25 is a quarter of it)
    [transverse] share (optional)    # the share of each adherend's thickness that shears with the bond, a third when not stated
    [bondline]  from, to, count (optional)  # bondline thicknesses each adhesive is worked at besides its own, from the thinnest to the
                                     # thickest, evenly spaced in ratio, 25 when not stated
    [check]     criterion, f12_star (both optional)  # how plies are checked: max_stress when not stated, tsai_hill, or tsai_wu with its f12*
    [axis]      from (optional)      # "load_in" (the joint's start, when not stated) or "load_out": the end positions are measured from
                offset (optional)    # the position written for that end, 0 when not stated

x runs along the joint from its start, where the load-out adherend's tip is and the load-in adherend carries the whole load, to
its far end, where the load-in adherend ends and the load-out adherend carries it all. The steps are listed from x = 0. In the
lap's own terms (`step_lap`), the load-out adherend is the outer one and the load-in adherend the inner one. A modulus is the
adherend's along the load: an isotropic metal's Young's modulus, or a laminate's in-plane modulus as a whole. A step's own
modulus, where it is stated, replaces the adherend's in that step.

A position is where the engineer's own drawing puts a point (amendment 12): measured from the end `axis.from` names, where the
position `axis.offset` is written. A place asked for by its x is such a position, and every place of the answer carries it as `at`
beside its `x` from the joint's start, so an engineer who dimensions from the other end reads the answer at their own positions.
The steps are numbered from the joint's start whichever end the positions are measured from.

A double lap is stated whole (amendment 34): `middle` names the adherend in its middle, whose thickness is the whole of it, and the other
one's is that of each of the two outside. The load is the whole joint's. The joint is the same on both sides of the plane through the
middle adherend's half thickness, so it is solved as one bond between half of that adherend and one of the others under half the load
(`half`), and every load of the answer, given or taken, is the whole joint's again: the elastic limit, the load it fails at, each
adherend's force (the two outside together) and the load a step passes (its two bonds together). The stresses are each bond's.
The strengths and the plies stated are used as they are: a load an adherend breaks at is the whole joint's, the middle adherend's layup is
the whole of it, and in a thinner step its plies have ended at both bonds, as many at each. The two outside are each other's mirror image.

A doubler is bonded to an adherend that is not cut (amendment 40): with `doubler` the load-in adherend runs on past both ends of the bond and carries
the whole load at each, and the load-out one, its two tips free, carries only what the bond passes into it over one end and back out of it over
the other (`with_doubler`). Every load of the answer, given or taken, is the load of the adherend that runs on, and every state says what the
doubler takes of it (`doubler_load`): the most it carries, and where. The steps are the whole doubler's, from one tip to the other. With `middle` = "load_in" as well
there is one on each face, and `doubler_load` is the two together.

Each adhesive is answered under the load stated, and at its own elastic limit load when its shear strength is stated: the model
is linear, so the shear stress and the forces at that load are those under any load scaled by the same factor. The answer
gives, for each, the largest shear stress and its place, the shear stress at the stations (both ends of every step and the
points that divide each step into `divisions` equal parts), each adherend's force at every step boundary, the load each step's
adhesive passes from the load-in adherend to the load-out one, the shear stress and both forces at each place asked for (`at`),
and the shear stress at 24 equal parts of every step to draw it by.

An adhesive with its plastic strain stated is worked past its elastic limit too (amendment 21, `repair/yielding_lap.py`): its shear
stress stays at its strength until its shear strain reaches the elastic strain and the plastic one together, where it fails. Its
answer then also gives the load it fails at and the joint there (`failure_load`, `at_failure`), with the shear strain and the lengths
that have yielded; under the load stated it is solved as yielded where that load is past the elastic limit, and has no state under a
load past the one it fails at (`past_failure`). An adhesive with no plastic strain is answered as before.

A design strain (ADR-0238) is a shear strain the engineer allows the adhesive, at its elastic limit or past it and short of its failure: `design` gives the
load that brings the largest strain there and the joint under it (`strained_lap`). `long_bond` is what a lap of one step carries at that strain and
at its failure however long its overlap (`long_overlap_strength`, Hart-Smith's closed form), beside the solved ones: what a longer overlap could add.

`equations` (ADR-0238) are the steps' own constants and the equations the loads between them are solved from (`boundary_equations`), with their numbers: for
each step its lambda and the load the load-out adherend tends to in a long one (`long_load`), and for each boundary between two steps the row that
makes the shear stress one there, as what each load is multiplied by and what they add up to, the known load at the joint's end on the right.

A shear load in the plane (amendment 22) is worked by the same equations with the in-plane shear moduli in place of the moduli, so a
joint under it alone is answered as any other (`loading` is "shear"). Under both loads the adhesive's shear stress is the root of the
sum of the squares of the two, which act at right angles, and it yields by von Mises' rule where that is its shear strength
(`repair/combined_lap.py`): the answer then gives both parts of the stress, the elastic limit with both loads raised together, and
under `interaction` each load's limit alone, the two at every step boundary, and the limit of one with the other held. With both, the
load past the elastic limit is not worked.

Adherends whose transverse shear moduli are stated shear through their thickness too (amendment 23, `with_adherend_shear`): a share of each
thickness, a third unless stated, shears in series with the adhesive, which lowers the peaks. The answer is then worked so, and under
`transverse` each adhesive gives its largest stress and its limits with that shear and without it, and with the other share in use (a
quarter, or a third). The two answers bound the largest stress: within about an adherend's thickness of the bond's end the stress
is above what the correction gives (`engine/docs/theory.md` Section 16). With `bondline` stated, each adhesive is worked at each of those
thicknesses besides (`bondline`): the elastic limit, the largest stress under the load, the load it fails at, and all of it
without the adherends' shear where they have it.

A temperature change (amendment 24, `with_temperature`) strains the bond with no load where the adherends expand differently, and stays
as the load is applied, so its stress adds to the load's with its sign and the joint takes one load in tension and another in compression.
Every number of the answer then has it in: a joint with no load is answered under the change alone, `elastic_limit_load` is the limit in
the direction of the load stated, or in tension with none, and under `temperature` each adhesive gives its stress from the change
alone and from the load alone, its limits and the loads it fails at in both directions, the range of loads it stays elastic in, and the
same without the change. Where the change alone takes the adhesive past its elastic limit there is no limit to give (None), and the
load it fails at is not worked. A temperature change beside a shear load in the plane is refused.

An adherend whose strength along the load is stated is checked for its break (amendment 28, `repair/plate_failure.py`): under `breaks` each
adhesive gives the load at which each adherend reaches its strength and where, raised in the direction of the load stated, or in tension with
none, and `first`, what fails at the least load, with that load: the load the joint is expected to fail at. The adhesive's part in it
is the load it fails at, which needs its plastic strain. Without it the answer has an expected load only where an adherend breaks with
the adhesive still elastic; past that it gives the adhesive's elastic limit and the adherend's load, the bond worked elastic, and says
what is missing. An adherend with no strength stated is listed as not checked, and so is every one under a shear load in the plane.

An adherend of plies (amendment 29, `repair/ply_failure.py`) states its `layup`, bottom face first as the joint is drawn, the load-in adherend under the
bond and the load-out one over it, each angle from the load; the layup is a list of angles or as it is written ("[0/45/-45/90]s"), and
one angle alone ("0") is every ply's, however many a step holds. Its ply is `E1`, `E2`, `G12`, `nu12` and `ply_thickness`, or a `library` material
(with its `dataset`, and a `ply_thickness` of its own, if wanted), and its strengths are `F1t`, `F1c`, `F2t`, `F2c` and `F6`. The plies in a step are its
thickness over a ply's: a thickness that is no whole number of them within 1 % is refused. A step thinner than the whole layup holds the
part of it that is left where `plies_dropped_at` says its plies end, "bond" (those next to the adhesive, as in a flush stepped lap) or
"outside" (those farthest from it), unless every ply lies at one angle, or states its own `load_in_layup` or `load_out_layup`. With no `modulus`
stated each step's is its plies' own along the load, held flat. The adherend is then held against its plies: `breaks` gives the load at
which its first ply reaches its strength by `check.criterion`, and `ply`, which it is, its angle, its mode and its three stresses. That
is where damage begins, not the last load the laminate carries. Without all five strengths it is not checked, and `needs` says what is missing.

The adhesive only shears, uniformly through its thickness, and the adherends only stretch, or shear in their plane or through their thickness. Not covered: peel and the bending from
the load path's offset, an adherend that yields, what a laminate carries past its first ply's failure, the stresses between plies and the stress a hole or a cut raises in it, the stress concentration at the bondline's ends through its thickness,
what the adhesive creeps, or its constants change by, with temperature, and any change across the width (ADR-0130). Nothing is guessed: a missing value, an unknown key or an unknown unit
system is refused (ADR-0003).
"""

import copy
import math
import re
from dataclasses import replace

import numpy as np

from .lamina import Lamina
from .lamina import Strengths as PlyStrengths
from .laminate import Ply
from .layup_text import layup_angles
from .library import library_material
from .repair.bent_lap import BentLap, bent_states, even_sheet, loads_reaching
from .repair.combined_lap import CombinedLap, combined_lap, least
from .another_material import left_behind, says_which
from .repair.plate_failure import Strength, break_load, taken_load, unstated, whole_load
from .repair.ply_failure import laminate_modulus, ply_limits, stack_strength
from .repair.step_lap import (ADHEREND_SHARE, Adhesive, Step, StepLap, at_boundaries, boundary_equations, elastic_limit_load, elastic_range, long_overlap_strength,
                              step_constants, step_lap, with_adherend_shear, with_doubler, with_temperature)
from .repair.yielding_lap import YieldingLap, failure_lap, strained_lap, yielding_lap
from .units import DEG_F, LBF, UNIT_SYSTEMS, to_si, units_of

ADHEREND_KEYS = {"modulus": "modulus", "shear_modulus": "modulus", "transverse_shear_modulus": "modulus", "thermal_expansion": "alpha",
                 "tension_strength": "stress", "compression_strength": "stress", "free_length": "length", "name": None}
# An adherend's plies (amendment 29): its layup, where its plies end from step to step, and its ply, typed or from the library.
PLY_ELASTIC = {"E1": "modulus", "E2": "modulus", "G12": "modulus", "nu12": "poisson"}
PLY_STRENGTHS = {"F1t": "stress", "F1c": "stress", "F2t": "stress", "F2c": "stress", "F6": "stress"}
PLY_KEYS = {"layup": "layup", "plies_dropped_at": "face", "ply_thickness": "length", **PLY_ELASTIC, **PLY_STRENGTHS, "library": None, "dataset": None}
PLY_WORDS = {"E1": "ply modulus along the fibres", "E2": "ply modulus across the fibres", "G12": "ply in-plane shear modulus", "nu12": "ply Poisson's ratio",
             "F1t": "ply tension strength along the fibres", "F1c": "ply compression strength along the fibres", "F2t": "ply tension strength across the fibres",
             "F2c": "ply compression strength across the fibres", "F6": "ply in-plane shear strength"}
STEP_LAYUPS = {"load_in_layup": "layup", "load_out_layup": "layup"}
DROPPED_AT = ("bond", "outside")
CHECK_KEYS = {"criterion": "criterion", "f12_star": "share"}
JOINT_CRITERIA = ("max_stress", "tsai_hill", "tsai_wu")
CRITERION_WORDS = {"max_stress": "maximum stress", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu"}
STEP_KEYS = {"length": "length", "load_in_thickness": "length", "load_out_thickness": "length", "load_in_modulus": "modulus",
             "load_out_modulus": "modulus", "load_in_shear_modulus": "modulus", "load_out_shear_modulus": "modulus",
             "load_in_transverse_shear_modulus": "modulus", "load_out_transverse_shear_modulus": "modulus",
             "load_in_thermal_expansion": "alpha", "load_out_thermal_expansion": "alpha"}
STEP_REQUIRED = {"length", "load_in_thickness", "load_out_thickness"}
ADHESIVE_KEYS = {"shear_modulus": "stress", "thickness": "length", "shear_strength": "stress", "plastic_strain": "strain", "design_strain": "strain", "design_share": "portion",
                 "tensile_modulus": "stress", "peel_strength": "stress", "name": None}
APPLIED_KEYS = {"load": "N", "shear": "N", "width": "length", "force_on": None, "strip": "length"}
FORCE_ON = ("joint", "strip", "unclear")  # whose width a total force was given with: the whole joint's, a strip's of it, or nobody has said (amendment 48)
HELD_KEYS = {"load": "N", "load_share": "share", "shear": "N", "shear_share": "share"}
BONDLINE_KEYS = {"from": "length", "to": "length", "count": "count"}
TEMPERATURE_KEYS = {"change": "delta_T", "cure": "temperature", "service": "temperature"}
TOP_KEYS = {"units", "middle", "doubler", "adherends", "steps", "adhesives", "applied", "held", "stations", "axis", "transverse", "bondline", "temperature", "check", "safety"}
SAFETY_KEYS = {"factor": "ratio"}
KEPT_CLOSE = 1e-8  # a size is given to ten digits, and carries the load it was found for
MOST_FACTOR = 20.0  # above any factor of safety in use: one stated above it is a percentage, or another number
AXIS_ENDS = ("load_in", "load_out")
MIDDLES = ("load_in", "load_out")  # the adherend in the middle of a double lap (amendment 34)
SINGLE = "none"  # what a description says in its place to make the joint a single bond again
DOUBLER = "load_out"  # the adherend that is the doubler where the joint is one on an adherend that runs on (amendment 40)
MAX_STEPS = 50
MAX_ADHESIVES = 8
MAX_DIVISIONS = 20
MAX_PLACES = 20
MAX_HELD = 10
MAX_THICKNESSES = 60
MAX_PLIES = 500
SHORTEST_LAP = 2.0  # of the thicker adherend: on a shorter lap the peel of a beam reads low, so its bending is not worked (amendment 46)
MOST_UNLIKE = 2.0  # how many times as thick as the other one adherend may be, both of one modulus, before their free lengths have to be stated (amendment 46)
SOFTEST = 300e6  # Pa: the peel of an adhesive of a lower shear modulus is not worked, for it hardly changes its volume (amendment 46)
MOST_STRETCH = 0.05  # an adherend's mean strain, past which no load the peel reaches its strength at is looked for
FULLY_YIELDED = 1e-6  # how near the load of a bond yielded from end to end its bending is worked: at that load the strain has no end
PLY_TOLERANCE = 0.01  # how far a step's thickness may be from a whole number of plies, as a share of it
THICKNESSES = 25  # the bondline thicknesses worked between two, unless the count is stated
OTHER_SHARE = 1 / 4  # the other share of an adherend's thickness in use: the mean shear strain over half the thickness
MAX_PLASTIC_STRAIN = 5.0  # above it a percentage was written as a ratio: the most ductile structural adhesives take about 2 (200 %)
MAX_EXPANSION = 2e-4  # 1/K: above it a coefficient was written without its power of ten; the softest plastics reach about this
ZERO_CELSIUS, ZERO_FAHRENHEIT = 273.15, 459.67  # each scale's own zero in its own degrees above the absolute one
CURVE_PARTS = 24  # the drawing's points: each step cut into this many equal parts at least, whatever stations are asked for
CURVE_POINTS = 72  # and the whole bond into about this many, so that a bond of one step or two is drawn as smooth as one of many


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


def _factor(value: object) -> float:
    number = _number(value, "The factor of safety")
    if number < 1:
        raise ValueError(f"A factor of safety is 1 or more, got {number:g}")
    if number > MOST_FACTOR:
        raise MissingValues(f"A factor of safety of {number:g} is not usable", [f"the factor of safety as a number ({number:g} is not one in use: 150 % is 1.5)"])
    return number


def keeps(ratio: float, factor: float = 1.0) -> bool:
    """Whether a failure load that is `ratio` times the load stated keeps the factor of safety: one kept exactly is."""
    return ratio >= factor * (1 - KEPT_CLOSE)


def factored(load: float, stated: float | None, factor: float, total: float | None = None) -> dict:
    """A load a joint fails at, or reaches its elastic limit at, held against a factor of safety: the load it `allows` (that load over the factor), the
    same as a total force on a width stated, and beside a load stated the `margin` of safety with the factor in it and whether the factor is `kept`."""
    out = {"allows": abs(load) / factor, **({} if total is None else {"allows_total": abs(total) / factor})}
    if stated:
        ratio = abs(load) / abs(stated) / factor
        out |= {"margin": 0.0 if abs(ratio - 1) < KEPT_CLOSE else ratio - 1, "kept": keeps(ratio)}
    return out


def row_factored(row: dict, safety: dict | None, names: dict[str, str]) -> dict:
    """What a row of joints set side by side says of the factor of safety: under `safety`, each load the row gives held against it (`factored`), `names`
    saying which of the row's is which. Nothing with no factor stated (`safety`, a report's own); a load the row does not give is left out."""
    if safety is None:
        return row
    return row | {"safety": {name: factored(row[key], safety.get("load"), safety["factor"]) for name, key in names.items() if row.get(key) is not None}}


def _name(value: object, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > 80:
        raise ValueError(f"{name}'s name must be words of at most 80 characters")
    return value.strip()


def _layup(value: object, name: str) -> list[float]:
    """A layup's angles, bottom ply first: a list of them, or the layup as it is written ("[0/45/-45/90]s")."""
    angles = layup_angles(value) if isinstance(value, str) else [_number(angle, f"{name}'s angle", positive=False) for angle in value] if isinstance(value, list) else None
    if not angles:
        raise ValueError(f"{name} is not one that can be read, got {value!r}: write its angles as [0/45/-45/90]s, [0/90]4 or 0, 45, -45, 90")
    if len(angles) > MAX_PLIES or any(abs(angle) > 90 for angle in angles):
        raise ValueError(f"{name} has at most {MAX_PLIES} plies, each at an angle from -90 to 90 degrees")
    return angles


class Joint:
    """A joint as its table states it, in SI: its adherends' names, its steps, its adhesives with their names, the load (N/m, or
    None) and the stations' divisions. `loading` is the load it is answered under: "load" along the joint, "shear" in its plane, or
    "both"; `steps` and `load_n_per_m` are those of the shear load where it is "shear", and of the load along the joint otherwise."""

    def __init__(self, data: dict):
        _table(data, "The joint", TOP_KEYS, {"units", "adherends", "steps", "adhesives"})
        if data["units"] not in UNIT_SYSTEMS:
            raise ValueError(f"units must be one of {', '.join(UNIT_SYSTEMS)}, got {data['units']!r}")
        self.units = data["units"]
        # a double lap stated whole (amendment 34): the adherend in its middle, and the bonds that share its load. It is solved as its half, one
        # bond, so its unit of load is half the one it is written in: what is read is halved and what is given is the whole joint's
        self.middle = data.get("middle")
        if self.middle not in (None, *MIDDLES):
            raise ValueError(f"The adherend in the middle of a double lap is one of {', '.join(MIDDLES)}, got {self.middle!r}")
        self.bonds = 1 if self.middle is None else 2
        self.doubler = data.get("doubler")
        if self.doubler not in (None, DOUBLER):
            raise ValueError(f"A doubler is stated as the load-out adherend ({DOUBLER}), and the one that runs on under it as the load-in adherend, got {self.doubler!r}")
        if self.doubler and self.middle == DOUBLER:
            raise ValueError("Doublers on both faces have the adherend that runs on in the middle (middle load_in), not the doubler")
        whole = UNIT_SYSTEMS[self.units]
        self.system = system = {**whole, "N": (whole["N"][0] / self.bonds, whole["N"][1])}
        self.total_n = TOTAL_FORCE[whole["N"][1]][0] / self.bonds  # a total force's unit, in newtons on one bond
        si = lambda value, quantity, name, positive=True: _number(value, name, positive) * system[quantity][0]  # noqa: E731

        adherends = _table(data["adherends"], "The adherends", {"load_in", "load_out"}, {"load_in", "load_out"})
        load_in = _table(adherends["load_in"], "The adherend the load comes in through", set(ADHEREND_KEYS) | set(PLY_KEYS), set())
        load_out = _table(adherends["load_out"], "The adherend the load leaves through", set(ADHEREND_KEYS) | set(PLY_KEYS), set())
        self.names = {"load_in": _name(load_in.get("name"), "The load-in adherend"), "load_out": _name(load_out.get("name"), "The load-out adherend")}
        # each adherend's strength along the load, None where it states neither (amendment 28)
        self.strengths: dict[str, Strength | list[Strength] | None] = {side: Strength(*(si(row[key], "stress", f"The {side.replace('_', '-')} adherend's {key.replace('_', ' ')}") if key in row else None
                                           for key in ("tension_strength", "compression_strength")))
                          if {"tension_strength", "compression_strength"} & set(row) else None for side, row in (("load_in", load_in), ("load_out", load_out))}
        # how far each runs on alone outside the bond, None where it is not stated (amendment 46)
        self.free_m = {side: si(row["free_length"], "length", f"The {side.replace('_', '-')} adherend's free length") if "free_length" in row else None
                       for side, row in (("load_in", load_in), ("load_out", load_out))}
        # each adherend's plies (amendment 29): its ply and its layup, None where it states neither; what its check leaves missing (`needs`)
        self.plies = {side: self._plied(row, f"The {side.replace('_', '-')} adherend", si) for side, row in (("load_in", load_in), ("load_out", load_out))}
        # the moduli each kind of load is worked with, None for a kind whose moduli no adherend states (amendment 22)
        moduli: dict[str, dict | None] = {}
        for key, words in (("modulus", "modulus"), ("shear_modulus", "in-plane shear modulus")):
            own = lambda side, row, key=key: key in row or key == "modulus" and self.plies[side] is not None  # noqa: E731
            every = own("load_in", load_in) and own("load_out", load_out)
            for side, row in (("load_in", load_in), ("load_out", load_out)):
                if not own(side, row) and (key in load_in or key in load_out or (key == "modulus" and "shear_modulus" not in load_in)):
                    raise ValueError(f"The adherend the load {'comes in' if side == 'load_in' else 'leaves'} through is missing: {key}")
            # a modulus left out is its plies' own in each step, None here
            moduli[key] = None if not every else {name: si(row[key], "modulus", f"The load-{name} adherend's {words}") if key in row else None
                                                  for name, row in (("in", load_in), ("out", load_out))}

        rows = data["steps"]
        if not isinstance(rows, list) or not rows:
            raise ValueError("A joint needs at least one step")
        if len(rows) > MAX_STEPS:
            raise ValueError(f"A joint has at most {MAX_STEPS} steps, got {len(rows)}")
        self.stretched: list[Step] | None = None if moduli["modulus"] is None else []  # the steps with the moduli along the load
        self.sheared: list[Step] | None = None if moduli["shear_modulus"] is None else []  # and with the in-plane shear moduli
        for number, row in enumerate(rows, 1):
            stated = _table(row, f"Step {number}", set(STEP_KEYS) | set(STEP_LAYUPS), STEP_REQUIRED)
            value = {key: si(stated[key], quantity, f"Step {number}'s {key.replace('_', ' ')}", quantity != "alpha") for key, quantity in STEP_KEYS.items() if key in stated}
            for side, plied in self.plies.items():
                held = self._in_step(plied, stated.get(f"{side}_layup"), value[f"{side}_thickness"], number, side, system, side == self.middle)
                if held is not None:
                    plied["steps"].append(held)
                    if moduli["modulus"] is not None and moduli["modulus"][side.removeprefix("load_")] is None:
                        value.setdefault(f"{side}_modulus", laminate_modulus(held))
            if self.middle is not None:
                value[f"{self.middle}_thickness"] /= 2
            for key, into in (("modulus", self.stretched), ("shear_modulus", self.sheared)):
                if into is not None:
                    into.append(Step(value["length"], value["load_out_thickness"], value.get(f"load_out_{key}", moduli[key]["out"]),
                                     value["load_in_thickness"], value.get(f"load_in_{key}", moduli[key]["in"])))
                elif f"load_in_{key}" in value or f"load_out_{key}" in value:
                    raise ValueError(f"Step {number} states a {key.replace('_', ' ')} of its own: each adherend's {key.replace('_', ' ')} is stated with it")

        if self.doubler:
            for steps in (self.stretched, self.sheared):
                if steps is not None:
                    steps[:] = with_doubler(steps)
        self.factor = _factor(_table(data.get("safety") or {}, "The factor of safety", set(SAFETY_KEYS), set()).get("factor", 1.0))
        self._held_against(data.get("check"))
        self.change_k = self._heated(data.get("temperature"), load_in, load_out, rows, si)
        self._shear_through(data.get("transverse"), load_in, load_out, rows, si)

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
                None if strength is None else si(strength, "stress", f"Adhesive {number}'s shear strength"), self._plastic(stated, number),
                peel_strength_pa=si(stated["peel_strength"], "stress", f"Adhesive {number}'s peel strength") if "peel_strength" in stated else None)))
        # each one's modulus in tension, None where it is not stated (amendment 46)
        self.tensile_moduli = [si(row["tensile_modulus"], "stress", f"Adhesive {number}'s tensile modulus") if "tensile_modulus" in row else None
                               for number, row in enumerate(given, 1)]

        # the adhesives worked past their elastic limit: those with a plastic strain stated (amendment 21)
        self.yields = ["plastic_strain" in row for row in given]
        # the shear strain each one's load is asked at besides, None where none is stated (ADR-0238)
        self.designs = [self._design(row, number, adhesive) for number, (row, (_, adhesive)) in enumerate(zip(given, self.adhesives, strict=True), 1)]

        applied = data.get("applied")
        applied = None if applied is None else _table(applied, "The applied load", set(APPLIED_KEYS), set())
        if applied is not None and "load" not in applied and "shear" not in applied:
            raise ValueError("The applied load is missing: load")
        along = None if applied is None or "load" not in applied else si(applied["load"], "N", "The load", False)
        shear = None if applied is None or "shear" not in applied else si(applied["shear"], "N", "The shear load", False)
        # the width the load acts on, where it is stated: the answer then also gives each load as a total on that width
        self.width_m = None if applied is None or "width" not in applied else si(applied["width"], "length", "The width the load acts on")
        if applied is not None and "force_on" in applied and (applied["force_on"] not in FORCE_ON or "width" not in applied or "load" not in applied):
            raise ValueError(f"What a total force is on is one of {', '.join(FORCE_ON)}, beside the load and the width it gives")
        if applied is not None and "strip" in applied and (applied.get("force_on") != "strip" or not _number(applied["strip"], "The width of the strip a force is on") > 0):
            raise ValueError("The width of the strip a force is on is stated beside a force on each strip")
        if 0 in (along, shear) and not (along or shear) and not self.change_k:  # with a temperature change, a load of zero is none
            raise ValueError("The load must not be zero: state a load, or leave it out and state each adhesive's shear strength")
        along, shear = along or None, shear or None  # beside another load, a load of zero is no load
        if shear is not None and self.sheared is None:
            raise ValueError("A shear load in the plane is worked with each adherend's in-plane shear modulus: state both (shear_modulus)")
        if along is not None and self.stretched is None:
            raise ValueError("A load along the joint is worked with each adherend's modulus along it: state both (modulus)")
        self.loading = "both" if along and shear else "shear" if shear or self.stretched is None else "load"
        if self.change_k and self.loading != "load":
            raise ValueError("A temperature change is worked with a load along the joint, or with none, and not yet with a shear load in the plane")
        self.thicknesses_m = self._bondline(data.get("bondline"), si)
        self.steps: list[Step] = self.sheared if self.loading == "shear" else self.stretched
        thick = {"load_in": "inner_thickness_m", "load_out": "outer_thickness_m"}
        # the middle adherend of a double lap holds its whole layup and is solved as half its thickness, under half the force
        self.strengths |= {side: [stack_strength(limit, getattr(step, thick[side]) * (2 if side == self.middle else 1)) for limit, step in zip(limits, self.steps, strict=True)]
                           for side, limits in self.limits.items()}
        self.load_n_per_m = shear if self.loading == "shear" else along
        self.shear_n_per_m = shear
        self.held = self._held(data.get("held", []), si)
        if self.held and any(adhesive.shear_strength_pa is None for _, adhesive in self.adhesives):
            raise ValueError("One load is held while the other is raised to the elastic limit, so each adhesive's shear strength is stated")
        if self.change_k and self.held:
            raise ValueError("One load held while the other is raised is not yet worked with a temperature change")
        if self.load_n_per_m is None and not self.change_k and any(adhesive.shear_strength_pa is None for _, adhesive in self.adhesives):
            raise ValueError("State the load, or each adhesive's shear strength so that the joint is answered at its elastic limit")

        # the end the engineer's positions are measured from, and the position written there (amendment 12)
        axis = data.get("axis")
        axis = {} if axis is None else _table(axis, "The axis", {"from", "offset"}, set())
        self.axis_from = axis.get("from", "load_in")
        if self.axis_from not in AXIS_ENDS:
            raise ValueError(f"The axis is measured from one of {', '.join(AXIS_ENDS)}, got {self.axis_from!r}")
        self.axis_offset_m = si(axis["offset"], "length", "The axis' offset", False) if "offset" in axis else 0.0
        self.length_m = sum(step.length_m for step in self.steps)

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

    @staticmethod
    def _plied(row: dict, whose: str, si) -> dict | None:
        """An adherend's plies (amendment 29), None with none stated: its ply in SI, its name where it is the library's, its thickness, the
        layup's angles, where its plies end, the strengths it lacks for a check (`needs`), and each step's stack, put there as it is read."""
        given = set(PLY_KEYS) & set(row)
        if not given:
            return None
        if "layup" not in row:
            raise ValueError(f"{whose} states its ply, so its layup is stated with it: each ply's angle from the load, bottom face first")
        angles = _layup(row["layup"], f"{whose}'s layup")
        if row.get("plies_dropped_at", DROPPED_AT[0]) not in DROPPED_AT:
            raise ValueError(f"{whose}'s plies end at one of {', '.join(DROPPED_AT)} from step to step, got {row['plies_dropped_at']!r}")
        if {"tension_strength", "compression_strength"} & set(row):
            raise ValueError(f"{whose} is held against its plies' strengths or against one strength along the load, not both: state one of them")
        thickness = si(row["ply_thickness"], "length", f"{whose}'s ply thickness") if "ply_thickness" in row else None
        name = None
        if "library" in row:
            typed = [key for key in (*PLY_ELASTIC, *PLY_STRENGTHS) if key in row]
            if typed:
                raise ValueError(f"{whose}'s ply is a library material or typed, not both: it names one and states {', '.join(typed)}")
            record = library_material(row["library"], row.get("dataset"))
            name, lamina, thickness = record.name, record.lamina, record.ply_thickness_m if thickness is None else thickness
            needs = [] if lamina.strengths is not None else list(PLY_STRENGTHS)
        else:
            missing = [key for key in PLY_ELASTIC if key not in row]
            if missing:
                raise ValueError(f"{whose}'s ply is missing: {', '.join(missing)}")
            needs = [key for key in PLY_STRENGTHS if key not in row]
            stated = {key: si(row[key], "stress", f"{whose}'s {key}") for key in PLY_STRENGTHS if key in row}
            lamina = Lamina(**{key: si(row[key], "modulus", f"{whose}'s {key}") for key in PLY_ELASTIC if key != "nu12"},
                            nu12=_number(row["nu12"], f"{whose}'s nu12", positive=False), strengths=None if needs else PlyStrengths(**stated))
        if thickness is None:
            raise ValueError(f"{whose}'s ply is missing: ply_thickness")
        return {"lamina": lamina, "name": name, "thickness": thickness, "angles": angles, "dropped_at": row.get("plies_dropped_at"), "needs": needs, "steps": []}

    @staticmethod
    def _in_step(plied: dict | None, own: object, thickness: float, number: int, side: str, system: dict, middle: bool = False) -> list[Ply] | None:
        """A step's stack of one adherend, bottom ply first (amendment 29): the layup the step states, or as much of the adherend's as its
        thickness is plies, less those that ended where the adherend says its plies end. The one in the `middle` of a double lap has a bond
        on each face, so its plies end at both alike (amendment 34)."""
        words = f"Step {number}'s {side.replace('_', '-')}"
        if plied is None:
            if own is not None:
                raise ValueError(f"{words} layup is stated, so the {side.replace('_', '-')} adherend's ply and its layup are stated with it")
            return None
        held = thickness / plied["thickness"]
        count, unit = round(held), system["length"]
        thick = f"{words} thickness, {_tidy(thickness / unit[0]):.6g} {unit[1]}"
        if count < 1 or abs(held - count) > PLY_TOLERANCE * count:
            raise ValueError(f"{thick}, is not a whole number of plies of {_tidy(plied['thickness'] / unit[0]):.6g} {unit[1]}: it is {held:.4g} of them")
        angles = plied["angles"] if own is None else _layup(own, f"{words} layup")
        if len(angles) == 1:  # one angle is every ply's, however many
            angles = angles * count
        if own is not None and len(angles) != count or len(angles) < count:
            raise ValueError(f"{thick}, is {count} plies, and {'its' if own is not None else 'the whole'} layup has {len(angles)}")
        if len(angles) > count and len(set(angles)) > 1:
            if plied["dropped_at"] is None:
                raise ValueError(f"{words} adherend holds {count} of its {len(angles)} plies: state where its plies end from step to step, at the bond "
                                 f"or at the outside (plies_dropped_at), or the step's own layup ({side}_layup)")
            if middle:
                ended = len(angles) - count
                if plied["dropped_at"] != "bond" or ended % 2:
                    raise ValueError(f"{words} adherend is in the middle of a double lap and holds {count} of its {len(angles)} plies: they end at both bonds, "
                                     f"as many at each, or the step's own layup is stated ({side}_layup)")
                angles = angles[ended // 2:ended // 2 + count]
            # the load-in adherend is under the bond, so its plies next to it are the last listed; the load-out one's are the first
            elif (side == "load_out") == (plied["dropped_at"] == "bond"):
                angles = angles[len(angles) - count:]
            else:
                angles = angles[:count]
        return [Ply(material=plied["lamina"], angle_deg=angle, thickness_m=plied["thickness"]) for angle in angles[:count]]

    def _held_against(self, given: object) -> None:
        """The criterion plies are checked by (amendment 29), and what each step's stack takes before its first ply reaches its strength
        (`limits`), which is then its adherend's strength there."""
        given = {} if given is None else _table(given, "The plies' check", set(CHECK_KEYS), set())
        self.criterion = given.get("criterion", JOINT_CRITERIA[0])
        if self.criterion not in JOINT_CRITERIA:
            raise ValueError(f"The plies are checked by one of {', '.join(JOINT_CRITERIA)}, got {self.criterion!r}")
        self.f12_star = _number(given["f12_star"], "The plies' f12*", positive=False) if "f12_star" in given else None
        self.limits: dict[str, list] = {}
        for side, plied in self.plies.items():
            if plied is None or plied["needs"]:
                continue
            if self.criterion == "tsai_wu" and self.f12_star is None:
                raise ValueError("Tsai-Wu needs its interaction term f12*, measured or assumed: state it (f12_star)")
            known: dict[tuple, dict] = {}  # steps of one stack take the same
            for stack in plied["steps"]:
                angles = tuple(ply.angle_deg for ply in stack)
                if angles not in known:
                    known[angles] = ply_limits(stack, self.criterion, self.f12_star)
                self.limits.setdefault(side, []).append(known[angles])

    def _heated(self, given: object, load_in: dict, load_out: dict, rows: list[dict], si) -> float | None:
        """The temperature change in K (amendment 24), None with none stated or one of zero, and the steps along the load strained by it."""
        key = "thermal_expansion"
        for name, row in (("The load-in adherend's", load_in), ("The load-out adherend's", load_out), *((f"Step {n}'s", row) for n, row in enumerate(rows, 1))):
            for each in (key, f"load_in_{key}", f"load_out_{key}"):
                if each in row and abs(si(row[each], "alpha", f"{name} {each.replace('_', ' ')}", False)) > MAX_EXPANSION:
                    raise ValueError(f"{name} {each.replace('_', ' ')} is a strain per degree, such as 5e-6, got {row[each]:g}")
        if given is None:
            return None
        given = _table(given, "The temperature change", set(TEMPERATURE_KEYS), set())
        if "change" in given and len(given) > 1 or "change" not in given and len(given) != 2:
            raise ValueError("The temperature change is stated once: as the change, or as both temperatures, the cure's (where the joint is free of stress) and the service one")
        if "change" in given:
            self.temperatures = {}
            change = si(given["change"], "delta_T", "The temperature change", False)
        else:
            self.temperatures = {name: _number(given[name], f"The {name} temperature", False) for name in ("cure", "service")}
            zero = ZERO_FAHRENHEIT if UNIT_SYSTEMS[self.units]["delta_T"][0] == DEG_F else ZERO_CELSIUS
            for name, value in self.temperatures.items():
                if value < -zero:
                    raise ValueError(f"The {name} temperature is below absolute zero, got {value:g}")
            change = si(self.temperatures["service"] - self.temperatures["cure"], "delta_T", "The temperature change", False)
        if not change:
            return None
        if self.stretched is None:
            raise ValueError("A temperature change is worked with each adherend's modulus along the joint: state both (modulus)")
        for side, row in (("comes in", load_in), ("leaves", load_out)):
            if key not in row:
                raise ValueError(f"The adherend the load {side} through is missing: {key}. A temperature change is worked with both adherends' coefficients of thermal expansion")
        own = {side: [si(row.get(f"{side}_{key}", stated[key]), "alpha", "A thermal expansion", False) for row in rows] for side, stated in (("load_in", load_in), ("load_out", load_out))}
        self.stretched = with_temperature(self.stretched, own["load_out"], own["load_in"], change)
        return change

    def _shear_through(self, given: object, load_in: dict, load_out: dict, rows: list[dict], si) -> None:
        """The adherends' shear through their thickness (amendment 23): `share`, the share of each thickness that shears with the bond, None
        where no transverse shear modulus is stated; the steps with it in their place, and `through`, which gives them with another share."""
        key = "transverse_shear_modulus"
        given = {} if given is None else _table(given, "The adherends' shear through their thickness", {"share"}, {"share"})
        self.share: float | None = None
        plain = {"load": self.stretched, "shear": self.sheared}
        self.through = lambda kind, share: plain[kind]
        if key not in load_in and key not in load_out:
            if given or any(f"{side}_{key}" in row for row in rows for side in ("load_in", "load_out")):
                raise ValueError("The adherends' shear through their thickness is worked with each one's transverse shear modulus: state both (transverse_shear_modulus)")
            return
        for side, row in (("comes in", load_in), ("leaves", load_out)):
            if key not in row:
                raise ValueError(f"The adherend the load {side} through is missing: {key}. Both adherends state it: a metal's is its shear modulus")
        self.share = _number(given.get("share", ADHEREND_SHARE), "The share of each adherend's thickness that shears with the bond")
        if self.share > 1:
            raise ValueError(f"The share of each adherend's thickness that shears with the bond is at most 1 (a third is 0.3333), got {self.share:g}")
        own = {side: si(row[key], "modulus", f"The {side.replace('_', '-')} adherend's transverse shear modulus") for side, row in (("load_in", load_in), ("load_out", load_out))}
        moduli = {side: [si(row[f"{side}_{key}"], "modulus", f"Step {n}'s {side.replace('_', '-')} transverse shear modulus") if f"{side}_{key}" in row else own[side]
                         for n, row in enumerate(rows, 1)] for side in own}
        self.through = lambda kind, share: plain[kind] if share is None or plain[kind] is None else \
            with_adherend_shear(plain[kind], moduli["load_out"], moduli["load_in"], share)
        self.stretched, self.sheared = self.through("load", self.share), self.through("shear", self.share)

    @staticmethod
    def _bondline(given: object, si) -> list[float]:
        """The bondline thicknesses each adhesive is worked at besides its own (amendment 23), in metres, thinnest first and evenly spaced in
        ratio, since the peak of a thin bond changes fastest."""
        if given is None:
            return []
        given = _table(given, "The bondline thicknesses", set(BONDLINE_KEYS), {"from", "to"})
        low, high = (si(given[key], "length", f"The {word} bondline thickness") for key, word in (("from", "thinnest"), ("to", "thickest")))
        count = given.get("count", THICKNESSES)
        if isinstance(count, bool) or not isinstance(count, int) or not 2 <= count <= MAX_THICKNESSES:
            raise ValueError(f"The number of bondline thicknesses must be a whole number from 2 to {MAX_THICKNESSES}, got {count!r}")
        if not high > low:
            raise ValueError("The bondline thicknesses run from the thinnest to the thickest")
        return [low, *(low * (high / low) ** (k / (count - 1)) for k in range(1, count - 1)), high]

    def _held(self, given: object, si) -> list[tuple[str, float | None, float | None]]:
        """The loads held while the other is raised to the elastic limit (amendment 22), each as which of the two it is, its value in N/m
        and its share of its own elastic limit alone: one of the last two, the other None. A load applied is held too, first."""
        if not isinstance(given, list) or len(given) > MAX_HELD:
            raise ValueError(f"The loads held must be a list of at most {MAX_HELD}")
        if given and (self.stretched is None or self.sheared is None):
            raise ValueError("One load is held beside the other, so each adherend's modulus and its in-plane shear modulus are both stated")
        out = []
        for number, row in enumerate(given, 1):
            name = f"Held load {number}"
            row = _table(row, name, set(HELD_KEYS), set())
            if len(row) != 1:
                raise ValueError(f"{name} is one value: {', '.join(HELD_KEYS)}")
            (key, value), = row.items()
            which = key.removesuffix("_share")
            if key != which:
                share = _number(value, name, positive=False)
                if not 0 <= share <= 1:
                    raise ValueError(f"{name} is a share of that load's own elastic limit, from 0 to 1 (0.25 is a quarter), got {share:g}")
                out.append((which, None, share))
            else:
                out.append((which, abs(si(value, "N", name, False)), None))
        return out

    @staticmethod
    def _plastic(stated: dict, number: int) -> float:
        """An adhesive's plastic shear strain, none where it states none."""
        if "plastic_strain" not in stated:
            return 0.0
        name = f"Adhesive {number}'s plastic strain"
        value = _number(stated["plastic_strain"], name, positive=False)
        if not 0 <= value <= MAX_PLASTIC_STRAIN:
            raise ValueError(f"{name} is a ratio from 0 to {MAX_PLASTIC_STRAIN:g} (0.5 is 50 %), got {value:g}")
        if stated.get("shear_strength") is None:
            raise ValueError(f"{name} is what it takes past its elastic limit, so its shear strength is stated with it")
        return value

    @staticmethod
    def _design(stated: dict, number: int, adhesive: Adhesive) -> float | None:
        """The shear strain an adhesive's load is asked at (ADR-0238), None where none is stated: the whole strain as stated, or its elastic strain
        and the share stated of its plastic one."""
        if "design_strain" not in stated and "design_share" not in stated:
            return None
        name = f"Adhesive {number}'s design strain"
        if "design_strain" in stated and "design_share" in stated:
            raise ValueError(f"{name} is stated once: as a whole shear strain, or as a share of the plastic strain")
        if adhesive.shear_strength_pa is None:
            raise ValueError(f"{name} is held beside its elastic strain, so its shear strength is stated with it")
        if "design_share" in stated:
            share = _number(stated["design_share"], name, positive=False)
            if "plastic_strain" not in stated:
                raise ValueError(f"{name} is a share of its plastic strain, so its plastic strain is stated with it")
            if not 0 <= share <= 1:
                raise ValueError(f"{name} uses a share of its plastic strain from 0 to 1 (0.25 is a quarter), got {share:g}")
            return adhesive.elastic_strain + share * adhesive.plastic_strain
        strain, failure = _number(stated["design_strain"], name), adhesive.elastic_strain + adhesive.plastic_strain
        if "plastic_strain" in stated and strain > failure * (1 + 1e-9):
            raise ValueError(f"{name}, {strain:g}, is above the strain it fails at, {failure:.4g}: its elastic strain and its plastic one together")
        if strain > MAX_PLASTIC_STRAIN:
            raise ValueError(f"{name} is a ratio up to {MAX_PLASTIC_STRAIN:g} (0.5 is 50 %), got {strain:g}")
        return strain

    def _places(self, given: object, system: dict) -> list[tuple[int, float]]:
        """The places asked for, each as its step and how far along it: a step and a fraction of it, or a distance from the joint's start in
        the table's length unit or the unit it names, read as a position on the joint's axis (`from_position`). A distance on a boundary between two steps is the end of the first, as the stations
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
                x = self.from_position(to_si(_number(place["x"], f"{name}'s x", positive=False), unit, "length"))
                if x < -total * 1e-9 or x > total * (1 + 1e-9):
                    low, high = sorted((self.position(0.0), self.position(total)))
                    raise ValueError(f"{name}, x = {place['x']:g} {unit}, is not on the joint: it runs from {_tidy(low / length_unit[0]):g} to "
                                     f"{_tidy(high / length_unit[0]):g} {length_unit[1]}")
                x = min(total, max(0.0, x))
                k, start = 0, 0.0
                while k < len(self.steps) - 1 and x > start + self.steps[k].length_m * (1 + 1e-12):
                    start += self.steps[k].length_m
                    k += 1
                fraction = min(1.0, max(0.0, (x - start) / self.steps[k].length_m))
                # a position turned from the other end lands on a step's end to the last bits: it is that end
                places.append((k, 1.0 if abs(fraction - 1) < 1e-9 else 0.0 if abs(fraction) < 1e-9 else fraction))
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

    def position(self, x_m: float) -> float:
        """A distance from the joint's start as the position the engineer's axis gives it, in metres."""
        return self.axis_offset_m + (x_m if self.axis_from == "load_in" else self.length_m - x_m)

    def from_position(self, position_m: float) -> float:
        """A position on the engineer's axis as the distance from the joint's start, in metres."""
        along = position_m - self.axis_offset_m
        return along if self.axis_from == "load_in" else self.length_m - along


def _along(lap: StepLap, scale: float, divisions: int, length: float, stress: float, at=None) -> list[dict]:
    """The shear stress at both ends of every step and the points dividing each into `divisions` equal parts, a boundary between two
    steps listed once (where the shear is continuous, ADR-0130)."""
    places = []
    for k, part in enumerate(lap.steps):
        for i in range(0 if k == 0 else 1, divisions + 1):
            x = -part.length_m / 2 + part.length_m * i / divisions
            along = float(lap.starts[k] + part.length_m * i / divisions)
            places.append({"x": along / length, **({} if at is None else {"at": at(along)}), "step": k + 1, "fraction": i / divisions,
                           "shear": lap.shear(k, x) * scale / stress})
    return places


def _curve_parts(lap: StepLap | YieldingLap) -> int:
    return max(CURVE_PARTS, CURVE_POINTS // len(lap.steps))


def _state(lap: StepLap, scale: float, divisions: int, system: dict, places: list[tuple[int, float]] = (), position=None) -> dict:
    """The joint under the lap's load times `scale`, in a unit system: the load, the largest shear stress and its place, the shear
    stress at the stations, each adherend's force at every step boundary, the load each step's adhesive passes from the load-in
    adherend to the load-out one (`step_loads`), with the average shear stress that is and the length the bond hands load across over
    (`transfer_length`, 1/lambda of its shear lag), the shear stress and both forces at each place asked for (`places`), and the shear
    stress and both forces at `_curve_parts` equal parts of every step (`curve`), for drawing them; the stations and the places are what is reported.
    Every place but the curve's carries `at`, its position on the engineer's axis (`position`, amendment 12), beside `x` from the start."""
    force, stress, length = system["N"][0], system["stress"][0], system["length"][0]
    starts = lap.starts
    value, step, end = lap.peak_shear
    at = lambda x_m: _tidy((x_m if position is None else position(x_m)) / length)  # noqa: E731
    stations = _along(lap, scale, divisions, length, stress, at)
    load = lap.load_n_per_m * scale
    curve = []
    for place in _along(lap, scale, _curve_parts(lap), length, stress):
        k = place["step"] - 1
        out = lap.outer_force(k, lap.steps[k].length_m * (place["fraction"] - 0.5)) * scale
        curve.append({"x": place["x"], "shear": place["shear"], "load_in_force": (load - out) / force, "load_out_force": out / force})
    boundaries = [{"x": float(starts[k]) / length, "at": at(float(starts[k])), "load_in_force": (load - float(out) * scale) / force, "load_out_force": float(out) * scale / force}
                  for k, out in enumerate(lap.forces)]
    step_loads = [{"step": k + 1, "load": (passed := float(lap.forces[k + 1] - lap.forces[k]) * scale) / force, "average_shear": passed / part.length_m / stress,
                   "transfer_length": 1 / step_constants(part, lap.adhesive, load)[0] / length} for k, part in enumerate(lap.steps)]
    asked = []
    for k, fraction in places:
        part = lap.steps[k]
        local = -part.length_m / 2 + part.length_m * fraction
        out = lap.outer_force(k, local) * scale
        asked.append({"x": float(starts[k] + part.length_m * fraction) / length, "at": at(float(starts[k] + part.length_m * fraction)), "step": k + 1, "fraction": fraction,
                      "shear": lap.shear(k, local) * scale / stress, "load_in_force": (load - out) / force, "load_out_force": out / force})
    peak_x = float(starts[step] + (0 if end == "start" else lap.steps[step].length_m))
    taken = {}
    if not lap.steps[-1].end_share:  # a doubler (amendment 40): the most it carries of the load, all of it passed by the bond, in place of
        # `step_loads`, which are what a lap hands on: over a doubler's step the bond passes load in and back out
        most, k, local = taken_load(lap)
        x = float(starts[k] + lap.steps[k].length_m / 2 + local)
        taken = {"doubler_load": {"load": most * scale / force, "step": k + 1, "x": _tidy(x / length), "at": at(x)},
                 "transfer_lengths": [row["transfer_length"] for row in step_loads]}
    if not taken and load:  # the load over the whole bond, and how many times that the largest is
        average = abs(load) / float(starts[-1])
        taken = {"average": {"shear": average / stress, "times": abs(value * scale) / average}}
    return {"load": load / force, **taken, "peak_shear": {"value": value * scale / stress, "step": step + 1, "end": end, "x": peak_x / length, "at": at(peak_x)},
            "stations": stations, "boundaries": boundaries, **({} if "doubler_load" in taken else {"step_loads": step_loads}), "places": asked, "curve": curve}


def _strained(lap: StepLap | YieldingLap, scale: float, system: dict, position) -> dict:
    """What the state of an adhesive that yields says besides (amendment 21): its largest shear strain and where, the lengths that have
    yielded, each from and to with its own length, and the length still elastic between them, and the strain along the curve. Up to the
    elastic limit the strain is the shear stress over the shear modulus and nothing has yielded."""
    length, starts = system["length"][0], lap.starts
    at = lambda x_m: _tidy(position(x_m) / length)  # noqa: E731
    glue = lap.adhesive
    yielding = isinstance(lap, YieldingLap)
    strain = lap.strain if yielding else lambda k, x: lap.shear(k, x) * scale / glue.shear_modulus_pa
    step, end = lap.peak_place if yielding else lap.peak_shear[1:]
    peak_x = float(starts[step] + (0 if end == "start" else lap.steps[step].length_m))
    value = lap.peak_strain if yielding else lap.peak_shear[0] * scale / glue.shear_modulus_pa
    zones = [zone for zone in lap.yielded if zone[1] - zone[0] > 1e-9 * float(starts[-1])] if yielding else []
    curve = []
    for k, part in enumerate(lap.steps):
        for i in range(0 if k == 0 else 1, _curve_parts(lap) + 1):
            curve.append(strain(k, -part.length_m / 2 + part.length_m * i / _curve_parts(lap)))
    return {"peak_strain": {"value": value, "step": step + 1, "end": end, "x": peak_x / length, "at": at(peak_x)},
            "yielded": [{"from": low / length, "to": high / length, "from_at": at(low), "to_at": at(high), "length": (high - low) / length} for low, high in zones],
            "elastic_length": (float(starts[-1]) - sum(high - low for low, high in zones)) / length, "strain_curve": curve}


def _reserve(limit: float, load: float, force: float) -> dict:
    """The elastic limit load beside the load stated, both in N/m: `factor` (the limit over the load), `margin` (that less 1, the margin of safety), `percent` (what the limit is
    above the load, as a share of the load) and `above` (the limit less the load, in the joint's unit of load)."""
    return {"factor": limit / load, "margin": limit / load - 1, "percent": (limit / load - 1) * 100, "above": (limit - load) / force}


def _yielding(joint: Joint, adhesive: Adhesive, lap: StepLap, limit: float, system: dict, limited: StepLap | None = None) -> dict:
    """What an adhesive with a plastic strain adds to its answer (amendment 21): under `answer`, the strains it takes (`strains`), the
    load it fails at (`failure_load`, with its total on a width stated), that load beside the elastic limit (`failure_over_limit`) and
    beside the load stated (`failure_reserve`), the joint at it (`at_failure`), and the load stated where it is past it
    (`past_failure`, else None); the state under the load stated (`at_load`, None past the failure); and what the state at the elastic
    limit says besides (`limit`). `lap` is the elastic lap under the load stated; `limited` the one at the elastic limit where it is not
    `lap` scaled, after a temperature change."""
    force = system["N"][0]
    state = lambda solved, scale=1.0: _state(solved, scale, joint.divisions, system, joint.places, joint.position) | \
        _strained(solved, scale, system, joint.position)  # noqa: E731
    load = joint.load_n_per_m
    failed = failure_lap(joint.steps, adhesive, 1.0 if load is None else load)
    failure = abs(failed.load_n_per_m)
    past = load is not None and abs(load) > failure
    under = None if past or load is None and limited is None else lap if load is None or abs(load) <= limit else yielding_lap(joint.steps, adhesive, load)
    return {
        "at_load": None if under is None else state(under),
        "limit": _strained(lap, limit / abs(lap.load_n_per_m), system, joint.position) if limited is None else _strained(limited, 1.0, system, joint.position),
        "answer": {
            "strains": {"elastic": adhesive.elastic_strain, "plastic": adhesive.plastic_strain, "failure": adhesive.elastic_strain + adhesive.plastic_strain},
            "failure_load": failure / force,
            "failure_total": None if joint.width_m is None else failure * joint.width_m / joint.total_n,
            "failure_over_limit": _reserve(failure, limit, force),
            "failure_reserve": None if load is None else _reserve(failure, abs(load), force),
            "past_failure": load / force if past else None,
            "at_failure": state(failed)},
    }


def _designed(joint: Joint, adhesive: Adhesive, strain: float, limit: float | None, yields: bool, system: dict) -> dict:
    """The load that brings an adhesive's largest shear strain to the one asked for (ADR-0238), with its total on a width stated, that load beside the
    elastic limit (`over_limit`) and beside the load stated (`reserve`), the share of the plastic strain it uses, and the joint under it (`state`). None
    for the load where two loads act at once or a temperature change has the adhesive past its elastic limit, which are not worked past it."""
    force = system["N"][0]
    over = strain - adhesive.elastic_strain
    out = {"strain": strain, "elastic": adhesive.elastic_strain, "share": over / adhesive.plastic_strain if yields and adhesive.plastic_strain and over >= -1e-12 else None}
    if joint.loading == "both" or limit is None or joint.change_k and over < 0:
        return out | {"load": None}
    lap = strained_lap(joint.steps, adhesive, strain, 1.0 if joint.load_n_per_m is None else joint.load_n_per_m)
    load = abs(lap.load_n_per_m)
    return out | {"load": load / force, "total": None if joint.width_m is None else load * joint.width_m / joint.total_n, "over_limit": _reserve(load, limit, force),
                  "reserve": None if joint.load_n_per_m is None else _reserve(load, abs(joint.load_n_per_m), force),
                  "state": _state(lap, 1.0, joint.divisions, system, joint.places, joint.position) | _strained(lap, 1.0, system, joint.position)}


def _long_bond(joint: Joint, adhesive: Adhesive, design: float | None, system: dict) -> dict | None:
    """What a lap of one step would carry at its adhesive's failure, and at the strain asked for, however long its overlap (ADR-0238), by the closed form of
    a long bond (`long_overlap_strength`). None where that form does not hold: several steps, a doubler, a temperature change, two loads at once,
    or adherends that shear through their thickness."""
    if len(joint.steps) != 1 or joint.doubler or joint.change_k or joint.loading == "both" or joint.share is not None:
        return None
    step, force = joint.steps[0], system["N"][0]
    carries = lambda plastic: long_overlap_strength(step.outer_stiffness, step.inner_stiffness, replace(adhesive, plastic_strain=plastic)) / force  # noqa: E731
    past = None if design is None else design - adhesive.elastic_strain
    return {"failure": carries(adhesive.plastic_strain), **({} if past is None or past < 0 else {"design": carries(past)})}


def _equations(joint: Joint, adhesive: Adhesive, load: float, system: dict) -> dict:
    """The steps' constants and the equations the loads at their borders are solved from, with their numbers, under a load in N/m (ADR-0238). The
    unknowns are what the load-out adherend carries at each border, `number` 2 for the one after step 1; `loads` are all of them, the known ones
    at the joint's two ends among them."""
    force, length = system["N"][0], system["length"][0]
    steps = joint.steps
    lap = step_lap(steps, adhesive, load)
    constants = [step_constants(step, adhesive, load) for step in steps]
    matrix, right = boundary_equations(steps, adhesive, load) if len(steps) > 1 else (np.zeros((0, 0)), np.zeros(0))
    rows = [{"after_step": k + 1, "x": float(lap.starts[k + 1]) / length, "at": _tidy(joint.position(float(lap.starts[k + 1])) / length),
             "terms": [{"number": n + 2, "times": float(matrix[k, n]) * length} for n in range(max(0, k - 1), min(len(right), k + 2))],
             "value": float(right[k]) * length / force} for k in range(len(right))]
    return {"load": load / force, "constants": [{"step": k + 1, "lambda": lam * length, "long_load": shared / force} for k, (lam, shared) in enumerate(constants)],
            "rows": rows, "loads": [float(out) / force for out in lap.forces]}


def _place(joint: Joint, boundaries, system: dict) -> dict:
    """A step boundary (from 0) as a place of the answer: the first of `boundaries`, and beside it (`also`) the others that yield, or
    reach the largest stress, at once."""
    starts = [0.0]
    for step in joint.steps:
        starts.append(starts[-1] + step.length_m)
    length = system["length"][0]
    rows = [{"step": max(1, k), "end": "end" if k else "start", "x": starts[k] / length, "at": _tidy(joint.position(starts[k]) / length)} for k in boundaries]
    return rows[0] | ({"also": rows[1:]} if len(rows) > 1 else {})


def _warmed(joint: Joint, adhesive: Adhesive, yields: bool, system: dict) -> dict:
    """One adhesive after a temperature change (amendment 24): its state under the load stated, or with none (`at_load`), its elastic
    limit in the load's direction and the state there (`limit`, `at_limit`), what its yielding adds (`yielding`) and, under
    `temperature`, what the change does: `peak`, the largest stress from it alone and where; `past`, whether that is past the elastic limit; `range`, the loads the
    adhesive stays elastic in; `tension` and `compression`, each its elastic limit and where it yields first, with the load it fails at
    where it states a plastic strain; `without`, the largest stress under the load and the limits with no temperature change; `boundaries`, the stress at every
    step boundary from the change, from the load and from both; and `curve`, the stress of the change alone at the curve's points."""
    force, stress = system["N"][0], system["stress"][0]
    state = lambda lap: _state(lap, 1.0, joint.divisions, system, joint.places, joint.position)  # noqa: E731
    load = joint.load_n_per_m or 0.0
    sign = -1.0 if load < 0 else 1.0
    lap, alone = (step_lap(joint.steps, adhesive, each) for each in (load, 0.0))
    has_strength = adhesive.shear_strength_pa is not None
    found = elastic_range(joint.steps, adhesive) if has_strength else None
    limit = None if found is None else found.limit(sign)
    limited = None if limit is None else step_lap(joint.steps, adhesive, sign * limit)
    yielding = _yielding(joint, adhesive, lap, limit, system, limited) if yields and limited is not None else {}
    warm = at_boundaries(alone)
    most = np.flatnonzero(np.abs(warm) >= np.abs(warm).max() * (1 - 1e-9))  # both ends of a lap of one step reach it at once
    warm = np.where(np.abs(warm) < 1e-9 * np.abs(warm).max(), 0.0, warm)  # the middle of an even lap is at rest, not at a rounding's worth
    plain = [replace(step, mismatch=0.0) for step in joint.steps]
    unheated = step_lap(plain, adhesive, load or force)
    free = elastic_limit_load(unheated) if has_strength else None

    def way(direction: float) -> dict:
        own = found.limit(direction) if found else None
        row = {"limit": None if own is None else own / force}
        if own is not None:
            row |= _place(joint, found.at_high if direction > 0 else found.at_low, system)
            if yields:
                row["failure"] = abs(failure_lap(joint.steps, adhesive, direction).load_n_per_m) / force
        return row

    return {
        "at_load": yielding["at_load"] if yielding else state(lap), "limit": limit,
        "at_limit": None if limited is None else state(limited) | yielding.get("limit", {}), "yielding": yielding,
        "temperature": {
            "peak": {"value": float(warm[most[0]]) / stress, **_place(joint, [int(k) for k in most], system)},
            "past": None if not has_strength else limit is None,
            "range": None if found is None else {"from": found.low / force, "to": found.high / force},
            **({"tension": way(1.0), "compression": way(-1.0)} if has_strength else {}),
            "without": {"peak": None if not load else abs(unheated.peak_shear[0]) / stress, "limit": None if free is None else free / force,
                        **({"failure": abs(failure_lap(plain, adhesive, sign).load_n_per_m) / force} if yields else {})},
            "boundaries": [_place(joint, [k], system) | {"temperature": float(a) / stress, "load": float(b) / stress, "shear": float(a + b) / stress}
                           for k, (a, b) in enumerate(zip(warm, at_boundaries(unheated) * (1.0 if load else 0.0), strict=True))],
            "curve": [place["shear"] for place in _along(alone, 1.0, _curve_parts(alone), system["length"][0], stress)]},
    }


def _both(joint: Joint, lap: CombinedLap, system: dict, load: float, shear: float) -> dict:
    """The joint under a load along it and a shear load in its plane, in N/m (amendment 22): what `_state` gives under the first, with
    every shear stress that of both loads together (`shear`) and its two parts beside it, along the joint (`along`) and across it
    (`across`), the shear load each adherend carries beside its force, and the largest stress at the step's end it is at."""
    one = _state(lap.along, load, joint.divisions, system, joint.places, joint.position)
    two = _state(lap.across, shear, joint.divisions, system, joint.places, joint.position)
    force = system["N"][0]

    def rows(key: str) -> list[dict]:
        out = []
        for a, b in zip(one[key], two[key], strict=True):
            row = a | {"shear": math.hypot(a["shear"], b["shear"]), "along": a["shear"], "across": b["shear"]}
            out.append(row | ({"load_in_shear": b["load_in_force"], "load_out_shear": b["load_out_force"]} if key == "places" else {}))
        return out

    value, boundary = lap.peak(load, shear)
    step, end = (0, "start") if boundary == 0 else (boundary - 1, "end")
    x = float(lap.along.starts[boundary])
    peak = {"value": value / system["stress"][0], "step": step + 1, "end": end, "x": x / system["length"][0],
            "at": _tidy(joint.position(x) / system["length"][0])}
    taken = {} if not joint.doubler else {"doubler_load": one["doubler_load"], "doubler_shear": two["doubler_load"]}
    return {"load": load / force, "shear_load": shear / force, **taken, "peak_shear": peak, "stations": rows("stations"),
            "boundaries": [a | {"load_in_shear": b["load_in_force"], "load_out_shear": b["load_out_force"]}
                           for a, b in zip(one["boundaries"], two["boundaries"], strict=True)],
            # each load has its own average and its own transfer length, so neither is said of both together
            **({} if joint.doubler else {"step_loads": [{"step": a["step"], "load": a["load"], "shear_load": b["load"]} for a, b in zip(one["step_loads"], two["step_loads"], strict=True)]}),
            "places": rows("places"), "curve": rows("curve")}


def _interaction(joint: Joint, lap: CombinedLap, system: dict, yields: bool) -> dict:
    """The elastic limit under the two loads (amendment 22), each load in the joint's unit: `alone`, each load's own limit and where the
    adhesive yields first, with the load it fails at where it states a plastic strain; `ends`, both loads' limits at every step
    boundary, the half axes of the ellipse of loads the adhesive takes there; and `held`, for each load applied or asked held, the
    limit of the other beside it and where, None where the load held is past its own limit. Where the adhesive reaches the limit at
    other boundaries at the same time, they are listed beside the first (`also`)."""
    force = system["N"][0]
    limits = lap.limits
    first = lambda boundaries: _place(joint, boundaries, system)  # noqa: E731

    alone = {}
    for column, (key, steps) in enumerate((("load", joint.stretched), ("shear", joint.sheared))):
        value, boundaries = least(limits[:, column])
        alone[key] = {"limit": value / force, **first(boundaries)}
        if yields:
            alone[key]["failure"] = abs(failure_lap(steps, lap.along.adhesive, 1.0).load_n_per_m) / force
    rows = [(which, abs(value), None, "applied") for which, value in (("load", None if joint.loading == "shear" else joint.load_n_per_m),
                                                                      ("shear", joint.shear_n_per_m)) if value is not None]
    held = []
    for which, value, share, source in rows + [(*row, "held") for row in joint.held]:
        own = alone[which]["limit"] * force
        value = own * share if value is None else value
        found = lap.limit_beside(which, value)
        held.append({"held": which, "value": value / force, "share": value / own, "from": source,
                     "limit": None if found is None else found[0] / force, **({} if found is None else first(found[1]))})
    return {"alone": alone, "ends": [{**first([k]), "load": float(row[0]) / force, "shear": float(row[1]) / force} for k, row in enumerate(limits)],
            "held": held}


def _shears(joint: Joint, adhesive: Adhesive, yields: bool, share: float | None, system: dict) -> dict:
    """An adhesive's largest shear stress and its limits with a share of each adherend's thickness shearing with it, or None (amendment 23):
    `peak`, in size, under the load stated (None with none), `limit`, the elastic limit load (None with no shear strength; under both loads
    the load along the joint, both raised together), and `failure`, where it states a plastic strain and one load acts."""
    force, stress = system["N"][0], system["stress"][0]
    if joint.change_k:  # the stress is not in proportion to the load: the limit is the one in the load's direction, and the ratio that of the largest stresses
        load = joint.load_n_per_m or 0.0
        sign = -1.0 if load < 0 else 1.0
        steps = joint.through(joint.loading, share)
        peak = abs(step_lap(steps, adhesive, load).peak_shear[0])
        found = None if adhesive.shear_strength_pa is None else elastic_range(steps, adhesive)
        limit = None if found is None else found.limit(sign)
        out = {"peak": peak / stress, "limit": None if limit is None else limit / force}
        if yields:
            out["failure"] = None if limit is None else abs(failure_lap(steps, adhesive, sign).load_n_per_m) / force
        return out | {"per_load": peak}
    if joint.loading == "both":
        load, (peak, _) = abs(joint.load_n_per_m), combined_lap(joint.through("load", share), joint.through("shear", share), adhesive).peak(joint.load_n_per_m, joint.shear_n_per_m)
    else:
        load = system["N"][0] if joint.load_n_per_m is None else abs(joint.load_n_per_m)
        steps = joint.through(joint.loading, share)
        peak = abs(step_lap(steps, adhesive, load).peak_shear[0])
    out = {"peak": None if joint.load_n_per_m is None else peak / stress,
           "limit": None if adhesive.shear_strength_pa is None else load * adhesive.shear_strength_pa / peak / force}
    if yields and joint.loading != "both":
        out["failure"] = abs(failure_lap(steps, adhesive, 1.0).load_n_per_m) / force
    return out | {"per_load": peak / load}


def other_share(share: float) -> float:
    """The other share of an adherend's thickness in use beside the one worked: a quarter beside a third, else a third."""
    return ADHEREND_SHARE if abs(share - ADHEREND_SHARE) > 1e-3 else OTHER_SHARE


def _parameter(joint: Joint, adhesive: Adhesive, share: float | None) -> list[float]:
    """The shear parameter of each step (ADR-0238 amendment 4): its lambda without the adherends' shear through their thickness over its lambda with
    it, sqrt(1 + (Ga/ta) share (to/Go + ti/Gi)). In a long step it is how many times that shear lowers the largest stress."""
    each = lambda own: [step_constants(step, adhesive, 1.0)[0] for step in joint.through(joint.loading if joint.loading != "both" else "load", own)]  # noqa: E731
    return [plain / own for plain, own in zip(each(None), each(share), strict=True)]


def _through(joint: Joint, adhesive: Adhesive, yields: bool, system: dict) -> dict:
    """What the adherends' shear through their thickness does to one adhesive's answer (amendment 23): the largest stress and the limits
    with it, without it and with the other share in use, each with its largest stress over the one without (`ratio`), by what percentage it is lower (`lower`) and its largest over the
    average along the joint (`over_average`), the load over its length. `parameter` is the shear parameter of each step (`_parameter`)."""
    average = None if joint.change_k else (1.0 if joint.loading != "both" else math.hypot(joint.load_n_per_m, joint.shear_n_per_m) / abs(joint.load_n_per_m)) / joint.length_m
    other = other_share(joint.share)
    found = {name: _shears(joint, adhesive, yields, share, system) for name, share in (("with", joint.share), ("without", None), ("other", other))}
    plain = found["without"]["per_load"]
    for row in found.values():
        each = row.pop("per_load")
        # the average is the load's alone, which says nothing of a bond the temperature strains with no load
        row |= {"ratio": each / plain if plain else None, "lower": (1 - each / plain) * 100 if plain else None, "over_average": None if average is None else each / average}
    for name, share in (("with", joint.share), ("other", other)):
        found[name]["parameter"] = _parameter(joint, adhesive, share)
    if joint.loading == "both" or joint.change_k:
        return {"share": joint.share, **found, "other": found["other"] | {"share": other}}
    # the shear stress along the bond over its average, with that shear, without it and with the other share (ADR-0238): the same under any load
    length = system["length"][0]
    laps = {name: step_lap(joint.through(joint.loading, share), adhesive, joint.length_m) for name, share in (("with", joint.share), ("without", None), ("other", other))}
    drawn = {name: _along(lap, 1.0, _curve_parts(lap), length, 1.0) for name, lap in laps.items()}
    profile = [{"x": place["x"], **{name: rows[k]["shear"] for name, rows in drawn.items()}} for k, place in enumerate(drawn["with"])]
    return {"share": joint.share, **found, "other": found["other"] | {"share": other}, "profile": profile}


def _by_thickness(joint: Joint, adhesive: Adhesive, yields: bool, system: dict) -> list[dict]:
    """One adhesive at each bondline thickness asked for (amendment 23): the thickness, the largest stress under the load stated and the
    limits, as `_shears` gives them, and, where the adherends shear through their thickness, the same without that (`without`), the one
    largest stress over the other (`ratio`), and the same ratio with the other share in use (`other`, with its `share`)."""
    out = []
    other = None if joint.share is None else other_share(joint.share)
    for thickness in joint.thicknesses_m:
        glue = replace(adhesive, thickness_m=thickness)
        row = _shears(joint, glue, yields, joint.share, system)
        each = row.pop("per_load")
        row = {"thickness": _tidy(thickness / system["length"][0]), **row}
        if joint.share is not None:
            plain = _shears(joint, glue, yields, None, system)
            beside = plain.pop("per_load")
            second = _shears(joint, glue, yields, other, system)
            each_other = second.pop("per_load")
            row |= {"ratio": each / beside if beside else None, "without": plain, "other": second | {"share": other, "ratio": each_other / beside if beside else None}}
        out.append(row)
    return out


def _breaks(joint: Joint, adhesive: Adhesive, yields: bool, limit: float | None, failure: float | None, system: dict) -> dict:
    """What fails first with one adhesive (amendment 28), each load in size and in the joint's unit: `adherends`, for each the strength it
    is held against, the load it breaks at and where, None with no strength stated in the load's direction (`checked` says it) or where
    the adhesive fails before it (`held`: the load it would break at in a bond that held and stayed elastic), and for one of plies the first `ply` to fail there (amendment 29), its number from the bottom of the step's
    stack, whether every ply lies `alike` there, its angle, mode and stresses, or the strengths its check `needs`; `load` and `first`, the least load anything fails at and which (an adherend, or "adhesive"), None where
    an adherend breaks past the elastic limit of an adhesive with no plastic strain; and `missing`, what the answer would need."""
    sign = -1.0 if (joint.load_n_per_m or 0.0) < 0 else 1.0
    out: dict = {"direction": "compression" if sign < 0 else "tension", "load": None, "first": None, "missing": []}
    if joint.loading != "load":
        return out | {"not_worked": "shear"}
    if limit is None and yields:
        return out | {"not_worked": "temperature"}
    force, stress, length = system["N"][0], system["stress"][0], system["length"][0]
    total = None if joint.width_m is None else joint.width_m / joint.total_n
    loads = lambda value: {"load": value / force, "total": None if total is None else value * total,  # noqa: E731
                           "reserve": None if joint.load_n_per_m is None else _reserve(value, abs(joint.load_n_per_m), force)}
    def where(place) -> dict:
        x = sum(step.length_m for step in joint.steps[:place.step]) + joint.steps[place.step].length_m / 2 + place.x
        return {"step": place.step + 1, "end": place.end, "x": _tidy(x / length), "at": _tidy(joint.position(x) / length)}

    rows, found = {}, {}
    for side, own in (("load_in", "inner"), ("load_out", "outer")):
        strength, limits = joint.strengths[side], joint.limits.get(side)
        if strength is None or limits is None and strength.of(sign) is None:
            rows[side] = {"checked": False, **({} if joint.plies[side] is None else {"needs": joint.plies[side]["needs"]})}
            out["missing"].append(side)
            continue
        rows[side] = {"checked": True, **({"strength": strength.of(sign) / stress} if limits is None else {"criterion": joint.criterion}), "whole": None if (whole := whole_load(joint.steps, own, strength, sign)) is None else whole / force}
        if whole:  # what the bond holds, as a part of what this adherend holds by itself (amendment 43)
            rows[side]["bond_holds"] = {key: value / whole for key, value in (("limit", limit), ("failure", failure)) if value is not None}
        if (each := break_load(joint.steps, adhesive, own, strength, sign, yields)) is None:
            # the load it would break at were the bond to hold that far and stay elastic, to set beside the adhesive's own (ADR-0238)
            held = break_load(joint.steps, adhesive, own, strength, sign, False)
            rows[side] |= {"load": None, **({} if held is None else {"held": {"load": abs(held.load_n_per_m) / force, **where(held.place)}})}
            continue
        value, place = abs(each.load_n_per_m), each.place
        rows[side] |= {**loads(value), "stress": place.stress_pa / stress, **where(place), "past_limit": each.beyond}
        if limits is not None:  # the ply that fails there, in the stack the step holds
            first = limits[place.step][-1 if place.stress_pa < 0 else 1]
            stack = joint.plies[side]["steps"][place.step]
            alike = len({ply.angle_deg for ply in stack}) == 1
            rows[side]["ply"] = {"number": first.ply + 1, "of": len(stack), "angle": first.angle_deg, "mode": first.mode, "alike": alike,
                                 "stress": [_tidy(value / stress) if abs(value) > 1e-9 * max(map(abs, first.stress_pa)) else 0.0 for value in first.stress_pa]}
        lap = step_lap(joint.steps, adhesive, sign * value) if each.beyond or limit is None or value <= limit else yielding_lap(joint.steps, adhesive, sign * value)
        if unstated(lap, own, strength):
            rows[side]["other_sign_unchecked"] = True
        if joint.doubler:  # what the bond passes into the doubler as this adherend breaks
            rows[side]["doubler_load"] = abs(taken_load(lap)[0]) / force
        found[side] = (value, each.beyond)
    if yields:
        found["adhesive"] = (failure, False)
    if found:
        first = min(found, key=lambda name: found[name][0])
        value, beyond = found[first]
        out |= {"first": None if beyond else first, **({} if beyond else loads(value))}
        if beyond:
            out["missing"].append("plastic_strain" if adhesive.shear_strength_pa is not None else "shear_strength")
    return out | {"adherends": rows}


def _straight(joint: Joint) -> str | None:
    """Why the bending of the joint is not worked (amendment 46), None where it is: a single bond of even thickness between two adherends of
    one modulus each, pulled."""
    if joint.loading != "load":
        return "shear"
    if joint.middle is not None:
        return "double"
    if joint.doubler:
        return "doubler"
    if joint.change_k:
        return "temperature"
    if (joint.load_n_per_m or 0.0) < 0:
        return "compression"
    if any(plied is not None for plied in joint.plies.values()):
        return "plies"
    first = joint.steps[0]
    if any(not math.isclose(getattr(step, key), getattr(first, key), rel_tol=1e-9) for step in joint.steps
           for key in ("outer_thickness_m", "inner_thickness_m", "outer_modulus_pa", "inner_modulus_pa", "adherend_m_per_pa")):
        return "steps"
    if sum(step.length_m for step in joint.steps) < SHORTEST_LAP * max(first.outer_thickness_m, first.inner_thickness_m):
        return "short"
    if None in joint.free_m.values() and max(stiff := (first.outer_modulus_pa * first.outer_thickness_m**3, first.inner_modulus_pa * first.inner_thickness_m**3)) > MOST_UNLIKE**3 * min(stiff) * (1 + 1e-9):
        return "free_length"  # the stiffer one comes back to the line of the load only far from the lap, so how far it runs on decides
    return None


def _bending(joint: Joint, adhesive: Adhesive, tensile: float | None, yields: bool, limit: float | None, failure: float | None, system: dict) -> dict:
    """What the offset between the two adherends does to a joint of one bond (amendment 46), in the joint's units, or `worked` False and `why`.
    `at_load`, None with no load or past the one the adhesive fails at: the bending moment `factor` and largest `moment` of each adherend, the
    largest stress on its `surface`, the adhesive's largest shear stress and strain and its largest `peel`. Then the load each adherend's surface
    reaches its strength at (`past_limit` where the adhesive would have to yield first and nothing says how far it can), the adhesive's elastic limit
    and the load it fails at with the bending in them, the load the peel reaches its strength at, and the least of the last three kinds with what it
    is of (`first`: an adherend, "adhesive" or "peel"), None past that same limit, with what the answer would need (`missing`). `free_length` says for
    each adherend how far it runs on outside the bond, or `at_least` how far it has to for these numbers to hold.

    The peel is an elastic adhesive's at every load, also past its elastic limit: there the solid models give less, never more."""
    why = _straight(joint)
    if why is not None:
        return {"worked": False, "why": why}
    step, length = joint.steps[0], sum(step.length_m for step in joint.steps)
    sides, found = ("load_in", "load_out"), {}
    lap = BentLap(even_sheet(step.inner_thickness_m, step.inner_modulus_pa), even_sheet(step.outer_thickness_m, step.outer_modulus_pa), adhesive,
                  3 * adhesive.shear_modulus_pa if tensile is None else tensile, length, step.layer_m_per_pa + step.adherend_m_per_pa,
                  free_m=tuple(math.inf if joint.free_m[side] is None else joint.free_m[side] for side in sides))
    force, stress, long = system["N"][0], system["stress"][0], system["length"][0]
    loads = lambda value: {"load": float(value) / force, "total": None if joint.width_m is None else float(value) * joint.width_m / joint.total_n,  # noqa: E731
                           "reserve": None if joint.load_n_per_m is None else _reserve(float(value), joint.load_n_per_m, force)}
    soft = adhesive.shear_modulus_pa < SOFTEST
    out: dict = {"worked": True, "offset": lap.offset_m / long, "tensile_modulus": {"value": lap.tensile_modulus_pa / stress, "stated": tensile is not None}}
    rows: dict = {side: {"checked": False} for side in sides}
    used, tops = {}, {}  # what is swept for: what is used of each strength, and the load it is reached by at the latest
    for i, side in enumerate(sides):
        pull, push = (None, None) if joint.strengths[side] is None else (joint.strengths[side].of(1.0), joint.strengths[side].of(-1.0))
        if pull is not None:
            rows[side] = {"checked": True, "strength": pull / stress}
            used[side] = lambda states, i=i, pull=pull, push=push: np.maximum(states.surfaces_pa(i)[0] / pull, 0.0 if push is None else states.surfaces_pa(i)[1] / push)  # noqa: E731
            tops[side] = pull * (lap.load_in, lap.load_out)[i].thickness_m
    if limit is not None:  # where the bending would lower the shear at the bond's ends, the limit stays the one worked without it, the lower
        used["limit"], tops["limit"] = lambda states: states.largest_shear_pa() / adhesive.strength, limit
    stretched = MOST_STRETCH * min(lap.load_in.stretch_n_per_m, lap.load_out.stretch_n_per_m)
    if adhesive.peel_strength_pa is not None and not soft:
        used["peel"], tops["peel"] = lambda states: states.largest_peel_pa() / adhesive.peel_strength_pa, min(adhesive.peel_strength_pa * length, stretched)
    reached = loads_reaching(lap, used, tops)
    while "peel" in used and reached["peel"] is None and tops["peel"] < stretched:
        tops["peel"] = min(8 * tops["peel"], stretched)
        reached |= loads_reaching(lap, {"peel": used["peel"]}, {"peel": tops["peel"]})
    for side in sides:
        if side in used:
            found[side] = tops[side] if reached[side] is None else reached[side]
            rows[side] |= loads(found[side])
            if joint.strengths[side].of(-1.0) is None:  # bent, its other face may be pushed: said where no strength is held against that
                states = bent_states(lap, found[side], yields and failure is not None and found[side] < failure)
                if states.surfaces_pa(sides.index(side))[1][0] > 1e-6 * tops[side] / (lap.load_in, lap.load_out)[sides.index(side)].thickness_m:
                    rows[side]["other_sign_unchecked"] = True
    elastic = None if limit is None else limit if reached["limit"] is None else reached["limit"]
    if elastic is not None:
        out["elastic_limit"] = loads(elastic)
    if yields and failure is not None:
        strain = adhesive.elastic_strain + adhesive.plastic_strain
        own = loads_reaching(lap, {"strain": lambda states: states.largest_strain() / strain}, {"strain": failure * (1 - FULLY_YIELDED)}, True)["strain"]
        found["adhesive"] = failure if own is None else own if elastic is None else max(own, elastic)
        out["failure"] = loads(found["adhesive"])
    out["peel"] = {"checked": False, **({"why": "soft"} if soft else {})}
    if "peel" in used:  # with no load where it is not reached while the adherends still stretch as solids do, `up_to` the load looked to
        out["peel"] = {"checked": True, "strength": adhesive.peel_strength_pa / stress, "load": None}
        if reached["peel"] is None:
            out["peel"]["up_to"] = tops["peel"] / force
        else:
            found["peel"] = reached["peel"]
            out["peel"] |= loads(found["peel"])
    # past the elastic limit of an adhesive nothing says the failure of, or of one with no strength at all, the bond may fail first
    beyond = lambda value: "adhesive" not in found and (elastic is None or bool(value > elastic))  # noqa: E731
    for name, row in (*rows.items(), ("peel", out["peel"])):
        if name in found:
            row["past_limit"] = beyond(found[name])
    out |= {"adherends": rows, "at_load": None, "first": None, "load": None, "missing": [side for side in sides if not rows[side]["checked"]]}
    if soft and adhesive.peel_strength_pa is not None:  # a strength stated that nothing is held against: the peel may be what fails first
        out["missing"].append("peel")
    if found:
        first = min(found, key=lambda name: found[name])
        if beyond(found[first]):
            out["missing"].append("shear_strength" if elastic is None else "plastic_strain")
        else:
            out |= {"first": first, **loads(found[first])}
    if joint.load_n_per_m is not None and joint.load_n_per_m < found.get("adhesive", math.inf):
        states = bent_states(lap, joint.load_n_per_m, yields)
        pulled = bent_states(lap, joint.load_n_per_m) if yields else states
        if not (states.settled.all() and pulled.settled.all()):
            raise ArithmeticError("The bending of the lap did not settle under the load")
        out["at_load"] = {"load": joint.load_n_per_m / force, "peak_shear": float(states.largest_shear_pa()[0]) / stress, "peak_strain": float(states.largest_strain()[0]),
                          "peel": None if soft else float(pulled.largest_peel_pa()[0]) / stress,
                          **{side: {"factor": float(states.factors()[i][0]), "moment": float(states.largest_moment(i)[0]) / (force * long),
                                    "surface": float(states.surfaces_pa(i)[0][0]) / stress} for i, side in enumerate(sides)}}
    least = min(value for value in (*found.values(), elastic, joint.load_n_per_m) if value is not None)  # the lowest load a number is given at asks the most
    out["free_length"] = {side: {"stated": False, "at_least": needed / long} if joint.free_m[side] is None else {"stated": True, "length": joint.free_m[side] / long}
                          for side, needed in zip(sides, lap.needed_free_m(least), strict=True)}
    return out


def _bent_answer(joint: Joint, adhesive: Adhesive, answer: dict, system: dict) -> dict:
    """An adhesive's loads with the bending of the overlap in them (`_bending`), under the names `joint_report` gives them of the bond held flat, so
    what says one says the other: the elastic limit, the load the adhesive fails at, and what fails first (`breaks`), where a strength it can be of
    is stated. There `first` may be "peel" too, a load the adhesive fails before is None, and `first` is None, with what is `missing`, past the
    elastic limit of an adhesive whose failure is not worked out."""
    bent, force = answer["bending"], system["N"][0]
    limit, failure = bent.get("elastic_limit"), bent.get("failure")
    out = {"elastic_limit_load": None if limit is None else limit["load"], "elastic_limit_total": None if limit is None else limit["total"],
           "reserve": None if limit is None else limit["reserve"]}
    if failure is not None:
        load = None if joint.load_n_per_m is None else joint.load_n_per_m / force
        out |= {"failure_load": failure["load"], "failure_total": failure["total"], "failure_reserve": failure["reserve"],
                "failure_over_limit": _reserve(failure["load"] * force, limit["load"] * force, force), "past_failure": load if load is not None and load > failure["load"] else None}
    if "breaks" not in answer and not bent["peel"]["checked"]:
        return {"bent": out}
    rows, found, missing = {}, {}, []
    for side in ("load_in", "load_out"):
        rows[side] = dict(bent["adherends"][side])
        if not rows[side]["checked"]:
            missing.append(side)
            continue
        whole = answer["breaks"]["adherends"][side].get("whole")
        if whole:
            rows[side] |= {"whole": whole, "bond_holds": {key: value["load"] / whole for key, value in (("limit", limit), ("failure", failure)) if value is not None}}
        found[side] = dict(rows[side])
    if "peel" in bent["missing"]:
        missing.append("peel")
    peel = dict(bent["peel"])
    if peel.get("load") is not None:
        found["peel"] = dict(peel)
    if failure is not None:
        found["adhesive"] = failure
        for row in (rows["load_in"], rows["load_out"], peel):  # what the adhesive fails before is not reached
            if row.get("load") is not None and row["load"] > failure["load"]:
                row |= {"load": None, "total": None, "reserve": None}
    breaks = {"direction": "tension", "load": None, "first": None, "missing": missing}
    if found:
        first = min(found, key=lambda name: found[name]["load"])
        if failure is None and (limit is None or found[first]["load"] > limit["load"]):
            missing.append("shear_strength" if limit is None else "plastic_strain")
        else:
            breaks |= {"first": first, **{key: found[first][key] for key in ("load", "total", "reserve")}}
    return {"bent": out | {"breaks": breaks | {"adherends": rows, "peel": peel}}}


NOT_WORKED = {  # why a pulled lap that does bend has no bending worked, in words; every other reason of `_straight` is another kind of joint
    "short": "the overlap is too short beside the parts' thickness", "unsettled": "the calculation does not settle there",
    "free_length": "one part is much stiffer than the other, so how far each runs on outside the overlap has to be stated"}


def not_bent(answer: dict) -> str | None:
    """Why an adhesive's answer has no loads with the bending of the overlap in them, None where it has."""
    return None if "bent" in answer else answer["bending"]["why"]


def loads_of(answers: list[dict]) -> str | None:
    """Which loads answers set side by side may be compared by (amendment 47): "bent" where the bending is worked, an answer of the same lap it could
    not be worked for (`NOT_WORKED`) then having none, as the bond held flat reads as a gain beside a bent one; "flat" where that would mix a lap
    that bends with a joint of another kind, or where the bending of none could be worked; None where none of them is a lap whose bending counts."""
    whys = {not_bent(answer) for answer in answers}
    if None in whys:
        return "flat" if whys - {None} - NOT_WORKED.keys() else "bent"
    return "flat" if whys & NOT_WORKED.keys() else None


def with_bending(answer: dict) -> dict:
    """An adhesive's answer with its loads those with the bending in them, under the names they have of the bond held flat."""
    return {key: value for key, value in answer.items() if key not in ("breaks", "failure_load", "failure_total", "failure_reserve")} | answer["bent"]


def peel_of(answer: dict) -> str:
    """Whether the peel is in an adhesive's loads: "checked", "soft" where the adhesive is too soft for it, or "unstated" with no peel strength."""
    peel = answer["bending"]["peel"]
    return "checked" if peel["checked"] else "soft" if peel.get("why") == "soft" else "unstated"


def runs_on(answers: list[dict]) -> dict:
    """How far each adherend has to run on outside the overlap for the loads of every one of these answers to hold (`at_least`), or how far it was
    said to (`stated`), where every answer has the same."""
    rows, out = [answer["bending"]["free_length"] for answer in answers if "bent" in answer], {}
    for side in ("load_in", "load_out"):
        lengths, least = {row[side]["length"] for row in rows if row[side]["stated"]}, [row[side]["at_least"] for row in rows if not row[side]["stated"]]
        out[side] = {"stated": not least, "length": lengths.pop() if len(lengths) == 1 and not least else None, "at_least": max(least, default=None)}
    return out


def side_by_side(sets: list[list[dict]]) -> tuple[dict | None, list[bool]]:
    """What the loads of answers set side by side are of, one list of them (an answer for each adhesive) for each joint worked: `loads` (`loads_of`), `why`
    some have no bending worked, the `peel` of each adhesive and the `free_length` they hold for, or None where no bending counts; and whether each
    adhesive's peel counts in the loads of one of them, where one too soft for it has no load of failure beside it."""
    answers = [answer for each in sets for answer in each]
    loads, by_adhesive = loads_of(answers), [list(each) for each in zip(*sets, strict=True)]
    peels = [loads == "bent" and any("bent" in answer and peel_of(answer) == "checked" for answer in each) for each in by_adhesive]
    if loads is None:
        return None, peels
    bent = loads == "bent"
    return {"loads": loads, "why": sorted({why for answer in answers if (why := not_bent(answer))}),
            "peel": ["checked" if peels[k] else next((peel_of(answer) for answer in each if "bent" in answer), None) for k, each in enumerate(by_adhesive)] if bent else None,
            "free_length": runs_on(answers) if bent else None}, peels


def _with_factor(answer: dict, stated: float | None, factor: float) -> dict:
    """Every load of an adhesive's answer held against the factor of safety (amendment 50, `factored`), one that is not known left out: its elastic
    `limit` (with the shear load it allows, under both loads), the load it fails at (`failure`), the load anything `breaks` at first and the one at a `design` strain."""
    breaks, design = answer.get("breaks") or {}, answer.get("design") or {}
    loads = {"limit": (answer["elastic_limit_load"], answer["elastic_limit_total"]), "failure": (answer.get("failure_load"), answer.get("failure_total")),
             "breaks": (breaks.get("load"), breaks.get("total")), "design": (design.get("load"), design.get("total"))}
    out = {name: factored(load, stated, factor, total) for name, (load, total) in loads.items() if load is not None}
    if answer.get("elastic_limit_shear") is not None:
        out["limit"]["allows_shear"] = answer["elastic_limit_shear"] / factor
    return out


def joint_report(joint: Joint, bending: bool = True) -> dict:
    """The joint's answer in its own units: its length and steps, and for each adhesive in the order stated, its name, the state
    under the load stated (`at_load`, None with no load), its elastic limit load (None with no shear strength) and the state at
    that load (`at_limit`); with two limits or more, each limit beside the lowest (`above_lowest`: how many times it, what it is above
    it as a share of it, and by how much in the joint's unit of load). A joint whose adherends state in-plane shear moduli says which load
    it is answered under (`loading`), and, with both kinds of moduli, how the two limit each other (`interaction`); under both loads its
    elastic limit is both of them raised together (`elastic_limit_load`, `elastic_limit_shear`). `bending`, unless it is not wanted, what the
    offset between the two adherends does to a joint of one bond (`_bending`), and its loads with that in them (`bent`, `_bent_answer`): every other number is of the bond held flat.
    With a factor of safety stated, `safety` gives it and the load it asks for, and each answer's `safety`, and its `bent`'s, holds the loads against it
    (`_with_factor`). It is on the load alone: no stress and no temperature change is multiplied, and every other number here is without it."""
    system = joint.system
    length = system["length"][0]
    unit = joint.load_n_per_m if joint.load_n_per_m is not None else system["N"][0]  # with no load stated: solved at one unit of load
    total = joint.total_n
    answers = []
    two = joint.stretched is not None and joint.sheared is not None and not joint.change_k
    for (name, adhesive), yields, design, tensile in zip(joint.adhesives, joint.yields, joint.designs, joint.tensile_moduli, strict=True):
        has_strength = adhesive.shear_strength_pa is not None
        combined = combined_lap(joint.stretched, joint.sheared, adhesive) if two else None
        warmed = _warmed(joint, adhesive, yields, system) if joint.change_k else None
        if warmed is not None:
            at_load, limit, at_limit, yielding = (warmed[key] for key in ("at_load", "limit", "at_limit", "yielding"))
        elif joint.loading == "both":  # raised together to the elastic limit; past it the two loads at once are not worked (amendment 22)
            under = lambda times, lap=combined: _both(joint, lap, system, joint.load_n_per_m * times, joint.shear_n_per_m * times)  # noqa: E731
            factor = combined.factor(joint.load_n_per_m, joint.shear_n_per_m) if has_strength else None
            limit = None if factor is None else factor * abs(joint.load_n_per_m)
            at_load, at_limit, yielding = under(1.0), None if factor is None else under(factor), {}
        else:
            lap = step_lap(joint.steps, adhesive, unit)
            limit = elastic_limit_load(lap) if has_strength else None
            yielding = _yielding(joint, adhesive, lap, limit, system) if yields else {}
            at_load = None if joint.load_n_per_m is None else yielding["at_load"] if yields else _state(lap, 1.0, joint.divisions, system, joint.places, joint.position)
            at_limit = None if limit is None else _state(lap, limit / abs(unit), joint.divisions, system, joint.places, joint.position) | yielding.get("limit", {})
        answers.append({
            "name": name,
            "at_load": at_load,
            "elastic_limit_load": None if limit is None else limit / system["N"][0],
            "elastic_limit_total": None if limit is None or joint.width_m is None else limit * joint.width_m / total,
            # the limit beside the load stated (amendment 10): how many times the load it is, what it is above the load as a share
            # of it, and by how much; below 1 and negative when the load is past the limit
            "reserve": None if limit is None or joint.load_n_per_m is None else _reserve(limit, abs(joint.load_n_per_m), system["N"][0]),
            "at_limit": at_limit,
            **yielding.get("answer", {}),
            **({"elastic_limit_shear": None if limit is None else factor * abs(joint.shear_n_per_m) / system["N"][0]} if joint.loading == "both" else {}),
            **({"interaction": _interaction(joint, combined, system, yields)} if two and has_strength else {}),
            **({"transverse": _through(joint, adhesive, yields, system)} if joint.share is not None else {}),
            **({"temperature": warmed["temperature"]} if warmed is not None else {}),
            **({"bondline": _by_thickness(joint, adhesive, yields, system)} if joint.thicknesses_m else {}),
            **({} if design is None else {"design": _designed(joint, adhesive, design, limit, yields, system)}),
        })
        long_bond = _long_bond(joint, adhesive, design, system) if yields else None
        if long_bond is not None:
            answers[-1]["long_bond"] = long_bond
        # the equations are the elastic bond's: under the load stated where the adhesive is still elastic there, else at its elastic limit
        solved = joint.load_n_per_m if joint.load_n_per_m is not None and not (yields and limit is not None and abs(joint.load_n_per_m) > limit) \
            else None if limit is None else math.copysign(limit, joint.load_n_per_m or 1.0)
        if joint.loading != "both" and solved is not None:
            answers[-1]["equations"] = _equations(joint, adhesive, solved, system)
        if any(joint.strengths.values()) or any(joint.plies.values()):
            failure = answers[-1].get("failure_load")
            answers[-1]["breaks"] = _breaks(joint, adhesive, yields, limit, None if failure is None else abs(failure) * system["N"][0], system)
        failure = answers[-1].get("failure_load")
        if bending:
            try:
                answers[-1]["bending"] = _bending(joint, adhesive, tensile, yields, limit, None if failure is None else abs(failure) * system["N"][0], system)
            except (ArithmeticError, np.linalg.LinAlgError):
                answers[-1]["bending"] = {"worked": False, "why": "unsettled"}
            if answers[-1]["bending"]["worked"]:
                answers[-1] |= _bent_answer(joint, adhesive, answers[-1], system)
    stated = None if joint.load_n_per_m is None else abs(joint.load_n_per_m) / system["N"][0]
    if joint.factor > 1:
        for answer in answers:
            answer["safety"] = _with_factor(answer, stated, joint.factor)
            if "bent" in answer:
                answer["bent"]["safety"] = _with_factor(answer["bent"], stated, joint.factor)
    # each limit beside the lowest of the joint's (amendment 11): asked by what percentage one adhesive's limit is above another's,
    # the number is the engine's; None with fewer than two limits to compare
    bent = [a["bent"] for a in answers if "bent" in a]
    for each in (answers, bent if len(bent) == len(answers) else []):  # the bond held flat, and with the bending in it
        limits = [a["elastic_limit_load"] for a in each if a["elastic_limit_load"] is not None]
        lowest = min(limits, key=abs) if len(limits) > 1 else None
        for a in each:
            own = a["elastic_limit_load"]
            a["above_lowest"] = None if lowest is None or own is None else {
                "factor": abs(own) / abs(lowest), "percent": (abs(own) / abs(lowest) - 1) * 100, "above": abs(own) - abs(lowest)}
        # the loads the adhesives fail at beside the lowest of them, the same way, where two or more are worked to their failure
        failures = [a["failure_load"] for a in each if "failure_load" in a]
        if len(failures) > 1:
            for a in each:
                if "failure_load" in a:
                    a["failure_above_lowest"] = _reserve(a["failure_load"], min(failures), 1.0)
    return {
        "units": {"force": system["N"][1], "stress": system["stress"][1], "length": system["length"][1], "modulus": system["modulus"][1]},
        "adherends": joint.names,
        # a double lap stated whole (amendment 34): the adherend in its middle, the bonds that share every load above, and what each of
        # the two outside carries of the load stated where it carries it all
        **({} if joint.middle is None else {"middle": joint.middle, "bonds": joint.bonds,
                                            "load_each": None if joint.load_n_per_m is None else joint.load_n_per_m / (system["N"][0] * joint.bonds)}),
        **({} if joint.doubler is None else {"doubler": joint.doubler}),  # a doubler on an adherend that runs on past it (amendment 40)
        # the load it is answered under, said where the adherends state in-plane shear moduli (amendment 22)
        **({} if joint.sheared is None else {"loading": joint.loading}),
        # the temperature change, with the two temperatures where they are stated (amendment 24)
        **({} if joint.change_k is None else {"temperature": {"change": _tidy(joint.change_k / system["delta_T"][0]), "unit": system["delta_T"][1], **joint.temperatures}}),
        # the factor of safety stated, and the load the joint has to carry with it (amendment 50)
        **({} if joint.factor == 1 else {"safety": {"factor": joint.factor, **({} if stated is None else {"load": stated, "needs": _tidy(stated * joint.factor)})}}),
        "length": sum(step.length_m for step in joint.steps) / length,
        "divisions": joint.divisions,
        # the end the positions (`at`) are measured from, and the position written there (amendment 12)
        "axis": {"from": joint.axis_from, "offset": _tidy(joint.axis_offset_m / length)},
        # with the width the load acts on stated: the width, the unit of a total force on it and the load stated as that total
        "width": None if joint.width_m is None else joint.width_m / length,
        "total": None if joint.width_m is None else {"unit": TOTAL_FORCE[system["N"][1]][1], "load": (joint.load_n_per_m or 0.0) * joint.width_m / total},
        "adhesives": answers,
    }


def joint_from_dict(data: dict) -> Joint:
    """The joint a table states, read by the rules above; a ValueError in the engine's words when it cannot be read."""
    return Joint(data)


# ----------------------------------------------------------------------------------------------- a joint stated in values (ADR-0184 amendment 2)

# A total force's units, each in newtons, and for each unit of load per unit width the unit a total on a stated width is given in.
FORCE_UNITS = {"N": 1.0, "kN": 1e3, "lb": LBF, "kip": 1e3 * LBF}
TOTAL_FORCE = {"N/m": (1.0, "N"), "N/mm": (1.0, "N"), "lb/in": (LBF, "lb")}

# What each table's values are: the quantity a number is converted as, None for words.
_GROUPS = {"adherends": {**ADHEREND_KEYS, **PLY_KEYS}, "steps": {**STEP_KEYS, **STEP_LAYUPS}, "adhesives": ADHESIVE_KEYS}
# What a description may state that the table does not keep: an adherend's ply thickness, and a step's thickness as a number of those
# plies, which the description multiplies out here, so a thickness given in plies is never worked out by whoever reads the sentence.
# An adherend that takes the same number of plies in every step is stated by that number, with all its plies where they are given
# (amendment 27): its thickness in each step is counted here from its own tip, the load-in adherend's at the far end, the load-out one's at the start.
_PLIES = {"adherends": {"ply_thickness": "length", "plies_per_step": "count", "plies": "count"}, "steps": {"load_in_plies": "count", "load_out_plies": "count"}}
# Where a step starts and ends, as positions on the engineer's axis (amendment 12): the description works each length out of them here,
# so a length that is the difference of two written positions is never worked out by whoever reads the sentence.
_POSITIONS = {"steps": {"from": "position", "to": "position"}}
# A step stated by half its length, the c of an overlap written 2c (amendment 20), or by half an adherend's thickness, the t of a middle plate
# written 2t (ADR-0238): it is doubled here, never by whoever reads the sentence.
_HALVES = {"steps": {"half_length": "length", "load_in_half_thickness": "length", "load_out_half_thickness": "length"}}
# An adhesive's plastic strain as a sentence may give it instead (amendment 21): how many times its elastic strain it is, or the whole
# shear strain it fails at, elastic and plastic together. The engine works the plastic strain out of either, never whoever reads it.
_STRAINS = {"adhesives": {"plastic_ratio": "ratio", "failure_strain": "strain"}}
STRAIN_UNITS = {"%": 0.01, "percent": 0.01, "in/in": 1.0, "mm/mm": 1.0, "m/m": 1.0}
# The share of each adherend's thickness that shears with the bond, as a formula writes it (amendment 23): the 4 of G t / (4 eta Gt).
_SHARES = {"share": "part", "divisor": "ratio"}
# The units a temperature is written in (amendment 24): the degrees of the change's, each with its scale's zero.
_DEGREES = {"degC": "°C", "K": "K", "degF": "°F"}
_SCALES = {"degC": (1.0, ZERO_CELSIUS), "K": (1.0, 0.0), "degF": (DEG_F, ZERO_FAHRENHEIT)}
_WHOLE = {"steps": STEP_REQUIRED, "adhesives": {"shear_modulus", "thickness"}}  # a row stated whole
# What each part holds that is its material's own (amendment 49): a layup, a thickness and a free length are the joint's.
_OF_THE_MATERIAL = {"adherends": tuple(key for key in (*ADHEREND_KEYS, *PLY_KEYS) if key not in ("free_length", "layup", "plies_dropped_at")),
                    "adhesives": tuple(key for key in ADHESIVE_KEYS if key != "thickness")}


def stated_path(path: object) -> tuple[str, object, str] | None:
    """A path a description states, read: ("units", None, "units"), ("middle", None, "middle"), ("doubler", None, "doubler"), ("applied", None, "load", "shear", "force", "width" or "force_on"), ("held", n from 1, key), ("stations", None, "divisions"),
    ("transverse", None, "share" or "divisor"), ("temperature", None, "change", "cure" or "service"), ("safety", None, "factor"), ("bondline", None, "from", "to" or "count"), ("check", None, "criterion" or "f12_star"),
    ("adherends", "load_in" or "load_out", key), ("steps" or "adhesives", n from 1 or "all", key), or ("steps" or "adhesives", None,
    "count"); None for any other."""
    if not isinstance(path, str):
        return None
    parts = path.split(".")
    if parts in (["units"], ["middle"], ["doubler"]):
        return parts[0], None, parts[0]
    if parts in (["applied", "load"], ["applied", "shear"], ["applied", "force"], ["applied", "width"], ["applied", "force_on"], ["stations", "divisions"], ["axis", "from"], ["safety", "factor"]):
        return parts[0], None, parts[1]
    if len(parts) == 2 and parts[1] in {"transverse": _SHARES, "bondline": BONDLINE_KEYS, "temperature": TEMPERATURE_KEYS, "check": CHECK_KEYS}.get(parts[0], {}):
        return parts[0], None, parts[1]
    if len(parts) == 3 and parts[0] == "adherends" and parts[1] in ("load_in", "load_out") and parts[2] in _keys("adherends"):
        return "adherends", parts[1], parts[2]
    if parts[0] == "held":
        return ("held", int(parts[1]), parts[2]) if len(parts) == 3 and parts[2] in HELD_KEYS and parts[1].isdigit() and 1 <= int(parts[1]) <= MAX_HELD else None
    if parts[0] in ("steps", "adhesives"):
        if parts[1:] == ["count"]:
            return parts[0], None, "count"
        if len(parts) == 3 and parts[2] in _keys(parts[0]) and (parts[1] == "all" or (parts[1].isdigit() and 1 <= int(parts[1]) <= MAX_STEPS)):
            return parts[0], "all" if parts[1] == "all" else int(parts[1]), parts[2]
    return None


def _keys(table: str) -> dict:
    """The values a description may state in a table's rows, with what each is."""
    return {**{key: kind for key, kind in _GROUPS[table].items() if key not in ("library", "dataset")}, **_PLIES.get(table, {}), **_POSITIONS.get(table, {}), **_HALVES.get(table, {}), **_STRAINS.get(table, {})}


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


def _degrees(value: float, unit: str, units: str) -> float:
    """A temperature written in one unit, in the degrees of a unit system."""
    (size, zero), (own, base) = _SCALES[unit], _SCALES[UNIT_SYSTEMS[units]["delta_T"][1]]
    return _tidy((value + zero) * size / own - base) if (size, zero) != (own, base) else value


def _in_units(data: dict, units: str) -> dict:
    """The joint's table in another unit system: every number it keeps converted, so it states the same joint."""
    old, new = UNIT_SYSTEMS[data["units"]], UNIT_SYSTEMS[units]
    out = copy.deepcopy(data)
    out["units"] = units

    def convert(row: dict, kinds: dict) -> None:
        for key, kind in kinds.items():
            value = row.get(key)
            if kind not in (None, "strain", "share", "portion", "poisson") and isinstance(value, (int, float)) and not isinstance(value, bool):  # a strain has no unit
                row[key] = _degrees(value, old["delta_T"][1], units) if kind == "temperature" else _tidy(value * old[kind][0] / new[kind][0])

    for row in (out.get("adherends") or {}).values():
        if isinstance(row, dict):
            convert(row, _GROUPS["adherends"])
    for table in ("steps", "adhesives"):
        for row in out.get(table) or []:
            if isinstance(row, dict):
                convert(row, _GROUPS[table])
    if isinstance(out.get("applied"), dict):
        convert(out["applied"], APPLIED_KEYS)
    for row in out.get("held") or []:
        if isinstance(row, dict):
            convert(row, HELD_KEYS)
    if isinstance(out.get("bondline"), dict):
        convert(out["bondline"], {"from": "length", "to": "length"})
    if isinstance(out.get("temperature"), dict):
        convert(out["temperature"], TEMPERATURE_KEYS)
    if isinstance(out.get("axis"), dict):
        convert(out["axis"], {"offset": "length"})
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
    if kind in ("layup", "face", "criterion"):
        text = _as_typed(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else value
        if unit is not None or not isinstance(text, str) or not text.strip():
            raise ValueError(f"{where} is written with no unit")
        return text.strip()
    if kind == "poisson":
        if unit is not None:
            raise ValueError(f"{where} is a ratio, with no unit")
        return _number(value, where, positive=False)
    if kind == "count":
        if unit is not None or isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value) or value < 1:
            raise ValueError(f"{where} is a whole number of 1 or more, with no unit")
        return int(value)
    if kind in ("part", "portion"):
        number = _number(value, where, positive=kind == "part")
        if unit not in (None, "%", "percent"):
            raise ValueError(f"{where} is a share of the {'thickness' if kind == 'part' else 'plastic strain'}, as a ratio or a percentage, not in {unit!r}")
        return number if unit is None else _tidy(number / 100)
    number = _number(value, where, positive=kind not in ("N", "force", "position", "strain", "ratio", "share", "alpha", "delta_T", "temperature"))
    if kind == "share":
        if unit not in (None, "%", "percent"):
            raise ValueError(f"{where} is a share of that load's own elastic limit, as a ratio or a percentage, not in {unit!r}")
        return number if unit is None else _tidy(number / 100)
    if kind in ("strain", "ratio"):
        if unit is not None and (kind == "ratio" or unit not in STRAIN_UNITS):
            raise ValueError(f"{where} is a ratio, with no unit" if kind == "ratio" else f"{where} is a ratio or a percentage, not in {unit!r}")
        return number if unit is None else _tidy(number * STRAIN_UNITS[unit])
    kind = "length" if kind == "position" else kind  # a position is a length from the axis' zero, and may be 0 or below it
    if kind == "force":  # a total force, kept in newtons until it is divided by its width
        if unit is None:
            raise ValueError(f"{where} is stated with its unit: {', '.join(FORCE_UNITS)}")
        if unit not in FORCE_UNITS:
            raise ValueError(f"{where} is in {unit!r}, which is not one of its units: {', '.join(FORCE_UNITS)}")
        return number * FORCE_UNITS[unit]
    if unit is None:
        return number
    if kind == "temperature":
        if unit not in _SCALES:
            raise ValueError(f"{where} is in {unit!r}, which is not one of its units: {', '.join(_SCALES)}")
        return _degrees(number, unit, units)
    if unit not in units_of(kind):
        raise ValueError(f"{where} is in {unit!r}, which is not one of its units: {', '.join(units_of(kind))}")
    return _tidy(to_si(number, unit, kind) / UNIT_SYSTEMS[units][kind][0])


def _applied(stated: dict[str, dict], held: object, units: str) -> dict:
    """The loads a description states, as the table keeps them (amendment 9). Each of the two, along the joint and in its plane, is kept
    where only the other is stated, and taken off by a value of 0 (amendment 22). The load along the joint is a load per unit width; or a total force with the width it
    acts on, which is divided out here, so a load given as a force on a width is never worked out by whoever reads the sentence. The
    width is kept beside the load, so the answer can give each load as a total on it too. A width alone is the width of the load the
    joint holds; a load per unit width stated anew with no width leaves no width beside it. A total force stays that force when the width
    changes (amendment 48): `force_on` keeps whose width it was given with, and where nobody has said, another width is asked about. A
    total force stated with no width acts on the width the joint has, and never on that of a strip: after a force on each strip it is asked whose it
    is, and how wide the joint is where only the strip's width is known (`strip` keeps that beside the joint's own)."""
    held = held if isinstance(held, dict) else {}
    shear = _value(stated["shear"], "N", units, "The shear load") if "shear" in stated else held.get("shear")
    beside = {"shear": shear} if shear else {}
    if "force" in stated and "load" in stated:
        raise ValueError("The load is stated once: per unit width, or as a total force with the width it acts on")
    on = stated["force_on"].get("value") if "force_on" in stated else None
    if "force_on" in stated and (on not in FORCE_ON or stated["force_on"].get("unit") is not None):
        raise ValueError(f"What a total force is on is one of {', '.join(FORCE_ON)}, got {on!r}")
    width = _value(stated["width"], "length", units, "The width the load acts on") if "width" in stated else None
    system = UNIT_SYSTEMS[units]
    had, strip = held.get("force_on"), held.get("strip", held.get("width") if held.get("force_on") == "strip" else None)
    whose_is = lambda newtons, wide: f"whether the {_force_said(newtons, system['N'][1])} is on the whole joint or on each {wide:.6g} {system['length'][1]} of its width"  # noqa: E731
    if "force" in stated:
        force = _value(stated["force"], "force", units, "The total force")
        if width is not None:
            whose, across = on or "unclear", width
        elif held.get("width") is None:
            raise ValueError("The load is a total force, so the width it acts on is stated with it")
        elif had == "strip" and on is None:
            asked = whose_is(force, strip)
            raise MissingValues(f"The load before was on a strip of the joint, and it is not said {asked}", [asked])
        elif on == "joint" and (had == "unclear" or had == "strip" and "strip" not in held):  # the width the table has is a strip's, or may be
            raise MissingValues("The load is on the whole joint, and only the width of a strip of it is stated", ["the joint's whole width"])
        else:
            whose, across = on or held.get("force_on", "joint"), strip if on == "strip" and strip is not None else held["width"]
            width = held["width"]
        apart = {"strip": strip} if whose == "strip" and across != width else {}
        return {"load": _tidy(force / (across * system["length"][0]) / system["N"][0]), "width": width, "force_on": whose} | apart | beside
    if "load" in stated:
        load = _value(stated["load"], "N", units, "The load")
        return ({"load": load} if load or not beside else {}) | ({} if width is None else {"width": width}) | beside
    kept = {} if held.get("load") is None else {"load": held["load"]}
    whose = had if kept and "width" in held else None
    whose = on if whose == "unclear" and on else whose
    said = ({"force_on": whose} if whose else {}) | ({"strip": held["strip"]} if whose and "strip" in held else {})
    if width is None:
        return kept | ({"width": held["width"]} if kept and "width" in held else {}) | said | (beside or ({} if kept else {"shear": 0.0}))
    if not kept and not beside:
        raise ValueError("The width the load acts on is stated with the load: a load per unit width, or a total force")
    if whose and abs(width - held["width"]) > 1e-9 * held["width"]:
        if whose == "unclear":
            asked = whose_is(held["load"] * system["N"][0] * held["width"] * system["length"][0], held["width"])
            raise MissingValues(f"The joint has another width, and it is not said {asked}", [asked])
        if whose == "strip":  # the same per unit width on any joint, and the strip's width is kept beside the joint's own
            said = {"force_on": "strip", "strip": held.get("strip", held["width"])}
        else:
            kept = {"load": _tidy(held["load"] * held["width"] / width)}
    return kept | {"width": width} | said | beside


def _force_said(newtons: float, line: str) -> str:
    """A total force in words, in the units of the joint's loads."""
    force, unit = abs(newtons) / FORCE_UNITS["lb" if line == "lb/in" else "N"], "lb" if line == "lb/in" else "N"
    force, unit = (force / 1e3, "kN") if unit == "N" and force >= 1000 else (force, unit)
    return f"{force:.6g} {unit}"


class MissingValues(ValueError):
    """A joint that cannot be worked for want of values nobody stated: `missing` names each in an engineer's words, so that all of them
    are asked for at once and none is filled in (ADR-0184 amendment 31). `table` is the joint as far as it is stated."""

    def __init__(self, message: str, missing: list[str], table: dict | None = None):
        super().__init__(message)
        self.missing, self.table = missing, table or {}


def _counted_thickness(adherend: dict, own: object) -> bool:
    """Whether a step's thickness follows from the plies it holds once the ply's thickness is known (`_thick_as_plies`): a layup of more than
    one angle is that many plies. One angle is every ply's, however many, so it says no thickness."""
    layup = adherend.get("layup") if own is None else own
    try:
        return "layup" in adherend and len(_layup(layup, "The layup")) > 1
    except ValueError:
        return False


def joint_missing(table: dict) -> list[str]:
    """What a joint's table still needs before it can be worked, each in an engineer's words, in the order a joint is stated; none for a
    table that states enough. It reads which values are there, not whether they are right: that is `Joint`'s to say."""
    row = lambda value: value if isinstance(value, dict) else {}  # noqa: E731
    adherends, applied = row(table.get("adherends")), row(table.get("applied"))
    middle = table.get("middle")
    sides = tuple((side, words if middle not in MIDDLES else "the middle adherend" if side == middle else "each outer adherend")
                  for side, words in (("load_in", "the adherend the load comes in through"), ("load_out", "the adherend the load leaves through")))
    sheared = "shear" in applied or any(isinstance(held, dict) and ("shear" in held or "shear_share" in held) for held in table.get("held") or [])
    along = "load" in applied or not sheared
    if table.get("doubler") == DOUBLER:
        sides = (("load_in", "the adherend that runs on under the doubler"), ("load_out", "the doubler"))
    out = []
    if not adherends.get("load_in") and not adherends.get("load_out"):
        out += [f"each adherend's {words}" for words, needed in (("modulus", along), ("in-plane shear modulus", sheared)) if needed]
    else:
        for side, words in sides:
            stated = row(adherends.get(side))
            if "modulus" not in stated and set(PLY_KEYS) & set(stated):  # stated by its plies (amendment 29): its modulus follows from them
                ply = [] if "library" in stated else [key for key in ("ply_thickness", *PLY_ELASTIC) if key not in stated]
                out += [f"{what} of {words}" for what in
                        [*([] if "layup" in stated else ["the layup"]), *(f"the {PLY_WORDS.get(key, 'ply thickness')}" for key in ply)]]
            elif along and "modulus" not in stated and not (not applied and "shear_modulus" in stated):
                out.append(f"the modulus of {words}")
            if sheared and "shear_modulus" not in stated:
                out.append(f"the in-plane shear modulus of {words}")
    steps = [row(step) for step in table.get("steps") or []]
    if not steps:
        out += ["the doubler's length" if table.get("doubler") == DOUBLER else "the overlap's length, or each step's", "each adherend's thickness"]
    for number, step in enumerate(steps, 1):
        where = f" in step {number}" if len(steps) > 1 else ""
        if "length" not in step:
            out.append(f"the length of step {number}" if len(steps) > 1 else "the doubler's length" if table.get("doubler") == DOUBLER else "the overlap's length")
        # a thickness counted from the plies is not asked for where the plies are: their own values are what is missing (amendment 29)
        lacks = [words for side, words in sides if f"{side}_thickness" not in step and not _counted_thickness(row(adherends.get(side)), step.get(f"{side}_layup"))]
        if len(lacks) == 2:
            out.append(f"each adherend's thickness{where}")
        elif lacks:
            out.append(f"the thickness of {lacks[0]}{where}")
    adhesives = [row(adhesive) for adhesive in table.get("adhesives") or []] or [{}]
    for number, adhesive in enumerate(adhesives, 1):
        whose = "the adhesive's" if len(adhesives) == 1 else f"adhesive {number}'s"
        out += [f"{whose} {words}" for key, words in (("shear_modulus", "shear modulus"), ("thickness", "thickness")) if key not in adhesive]
    if "load" not in applied and "shear" not in applied and not table.get("temperature") and not all("shear_strength" in adhesive for adhesive in adhesives):
        out.append("the load, or the adhesive's shear strength to find the load it takes")
    return out


# What nothing that is bonded reaches, in SI (amendment 48): such a value is asked for again. They are wide, from a foam or a rubber to a carbon fibre and from
# a gel to a braze, and no check of a unit: 20 ksi written for 20 MPa is within them. Values that are rare but real are the planner's to ask about.
CREDIBLE = {("adhesives", "shear_strength"): (0.0, 1e9, "adhesive's"), ("adhesives", "peel_strength"): (0.0, 1e9, "adhesive's"), ("adhesives", "shear_modulus"): (1e3, 60e9, "adhesive's"),
            ("adhesives", "tensile_modulus"): (3e3, 150e9, "adhesive's"), ("adherends", "modulus"): (1e5, 1.5e12, "adherend's"), ("adherends", "E1"): (1e8, 1.5e12, "adherend's"),
            **{("adherends", key): (0.0, 1e10, "adherend's") for key in ("tension_strength", "compression_strength", "F1t", "F1c", "F2t", "F2c", "F6")}}


def _incredible(read: list, units: str) -> list[str]:
    """The strengths and moduli a description states that no such material has, each in words, as what is to be asked for again."""
    out = []
    for (table, index, key), entry in read:
        least, most, whose = CREDIBLE.get((table, key), (None, None, ""))
        if least is None:
            continue
        value = _value(entry, _keys(table)[key], units, _where(table, index, key)) * UNIT_SYSTEMS[units][_keys(table)[key]][0]
        if not least <= value <= most:
            where = _where(table, index, key)
            said = f"{entry['value']:.6g} {entry.get('unit') or ''}".strip()
            out.append(f"{where[0].lower()}{where[1:]} ({said} is far {'below' if value < least else 'above'} any {whose})")
    return out


def _entries_read(data: dict | None, entries: list[dict]) -> tuple[dict, list, str]:
    """A description's entries with the joint they change: that joint (an empty one with none), each entry with its path read, and the unit system
    the joint is left in."""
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
    return held, read, units


def _held_whole(held: dict, units: str) -> dict:
    return _in_units({**held, "adherends": held.get("adherends") or {}, "steps": held.get("steps") or [], "adhesives": held.get("adhesives") or []}, units)


def _left(out: dict, read: list) -> tuple[dict[str, object], dict[str, dict[str, object]]]:
    """What each adherend and adhesive of `out`, the joint before a change in the units after it, holds of a material the change makes another
    (`another_material.left_behind`; amendment 49), by path. A ply is another where its library name or its modulus along the fibres is, or where its four
    constants are stated anew; on its modulus along the fibres alone it keeps the other three and its thickness. An adhesive stated by its shear modulus and its
    thickness is stated whole. With it, each part that is another ("load_in", "adhesive 1") and what it keeps by path, which the change has to say. A step's own modulus, shear moduli and thermal expansion are the adherend's material's too,
    and a strength is asked for anew where one step alone is given another modulus. An adherend's modulus and its plies are two
    ways to state it, so one stated in place of the other is not left behind: it is replaced (`_plies_or_plate`)."""
    now: dict[tuple[str, object], dict] = {}
    for (table, index, key), entry in read:
        if key in _OF_THE_MATERIAL.get(table, ()) or (table, key) == ("adhesives", "thickness"):
            kind = _GROUPS[table][key]
            now.setdefault((table, index), {})[key] = entry.get("value") if key in ("library", "dataset") else _value(entry, kind, out["units"], _where(table, index, key))
        elif table == "adhesives" and key in _STRAINS["adhesives"]:
            now.setdefault((table, index), {})["plastic_strain"] = None  # stated another way
        elif table == "steps" and key in ("load_in_modulus", "load_out_modulus"):
            side, value = key.removesuffix("_modulus"), _value(entry, "modulus", out["units"], _where(table, index, key))
            had = out["steps"][index - 1].get(key, (out["adherends"].get(side) or {}).get("modulus")) if isinstance(index, int) and index <= len(out["steps"]) else None
            if index == "all" or len(out["steps"]) == 1 or had is not None and had != value:  # another stiffness in one step is another material there, and the strength is the whole adherend's
                now.setdefault(("adherends", side), {}).setdefault("modulus", value)
    paths, left, parts = {found for found, _ in read}, {}, {}
    another = "another material"  # stands for the part itself: left behind wherever it is another, also where it held no value of its own
    for side in ("load_in", "load_out"):
        row, values = out["adherends"].get(side), now.get(("adherends", side))
        if not isinstance(row, dict) or not values:
            continue
        stays = (*(key for key in PLY_ELASTIC if key != "E1"), "ply_thickness")
        ways = PLY_ELASTIC if set(PLY_ELASTIC) <= set(values) else ("E1",)
        keys = left_behind({**row, another: True}, values, set(values), (*_OF_THE_MATERIAL["adherends"], another), stiffness=("modulus", *ways), names=("name", "library"), stays=stays,
                           lacked=not {"modulus", "E1", "library"} & set(row), sized=False)
        if another not in keys:
            continue
        keys = [key for key in keys if key != another and not (key == "name" and says_which(row[key]))]
        left |= {f"adherends.{side}.{key}": row[key] for key in keys}
        parts[side] = {f"adherends.{side}.{key}": row[key] for key in stays if key in row and key not in keys and key not in values and "modulus" not in values}
        for n, step in enumerate(out["steps"], 1):
            left |= {f"steps.{n}.{key}": step[key] for own in ("modulus", "shear_modulus", "transverse_shear_modulus", "thermal_expansion")
                     if (key := f"{side}_{own}") in step and not {("steps", n, key), ("steps", "all", key)} & paths}
    for n, row in enumerate(out["adhesives"], 1):
        values = now.get(("adhesives", "all"), {}) | now.get(("adhesives", n), {})
        if not isinstance(row, dict) or not values:
            continue
        keys = left_behind({**row, another: True}, values, set(values), (*_OF_THE_MATERIAL["adhesives"], another), stiffness=("shear_modulus", "tensile_modulus"), stays=("shear_modulus",), lacked=True, sized=False)
        if another not in keys:
            continue
        keys = [key for key in keys if key != another and not (key == "name" and says_which(row[key]))]
        left |= {f"adhesives.{n}.{key}": row[key] for key in keys}
        parts[f"adhesive {n}"] = {} if "shear_modulus" in {*keys, *values} else {f"adhesives.{n}.shear_modulus": row["shear_modulus"]}
    return left, parts


def _drop(out: dict, left: dict[str, object]) -> None:
    for path in left:
        table, index, key = path.split(".")
        out[table][index if table == "adherends" else int(index) - 1].pop(key, None)


def joint_left_behind(data: dict | None, entries: list[dict], whole: bool = False) -> dict[str, object]:
    """What `describe_joint` drops of the materials a joint had, by path, in the units the joint is left in: these values are not the new material's
    (amendment 49). The plies a modulus replaces, or a modulus and strengths that plies replace, are not among them."""
    if whole or not data:
        return {}
    held, read, units = _entries_read(data, entries)
    out, told = _held_whole(held, units), {found for found, _ in read}
    plies = {side for table, side, key in told if table == "adherends" and key in PLY_KEYS and key != "ply_thickness"}
    replaced = lambda side, key: key in PLY_KEYS and ("adherends", side, "modulus") in told or side in plies and key in ("modulus", "tension_strength", "compression_strength")  # noqa: E731
    return {path: value for path, value in _left(out, read)[0].items() if not path.startswith("adherends.") or not replaced(*path.split(".")[1:])}


def joint_other_parts(data: dict | None, entries: list[dict], whole: bool = False) -> dict[str, dict[str, object]]:
    """The adherends and adhesives a change gives another material ("load_in", "load_out", "adhesive 1"), each with what it still holds of the one before by path,
    as a ply stated by another modulus along its fibres alone holds the other three constants: whoever shows the change says that these stand."""
    if whole or not data:
        return {}
    held, read, units = _entries_read(data, entries)
    return _left(_held_whole(held, units), read)[1]


def joint_left_words(table: dict, left: dict[str, object]) -> list[tuple[str, str, str, object]]:
    """What `joint_left_behind` found, for each value the part it was given for, the value in words, its path and itself, as ("the adhesive", "shear strength of 35
    MPa", "adhesives.1.shear_strength", 35): the values, without the names they were given under. `table` is any table of the joint in the units of `left`. Two adherends that held the
    same are one part, said once."""
    system, doubler, middle = UNIT_SYSTEMS[table["units"]], table.get("doubler") == DOUBLER, table.get("middle")
    sides = {"load_in": "the adherend that runs on under the doubler", "load_out": "the doubler"} if doubler else \
        {side: "the middle adherend" if side == middle else "each outer adherend" for side in MIDDLES} if middle in MIDDLES else \
        {"load_in": "the adherend the load comes in through", "load_out": "the adherend the load leaves through"}
    held = {side: {path.split(".")[-1]: value for path, value in left.items() if path.startswith(f"adherends.{side}.")} for side in sides}
    without = lambda row: {key: value for key, value in row.items() if key != "name"}  # noqa: E731
    if without(held["load_in"]) and without(held["load_in"]) == without(held["load_out"]):
        sides = dict.fromkeys(sides, "each adherend")
    out = []
    for path, value in left.items():
        name, index, key = path.split(".")
        if key in ("name", "library", "dataset"):
            continue
        part = sides[index] if name == "adherends" else ("the adhesive" if len(table.get("adhesives") or []) == 1 else f"adhesive {index}") if name == "adhesives" else f"step {index}"
        kind = _GROUPS[name][key]
        words = PLY_WORDS.get(key) or key.replace("load_in_", "load-in ").replace("load_out_", "load-out ").replace("_", " ")
        unit = system[kind][1] if kind in system and kind not in ("strain", "share", "portion", "poisson") else ""
        out.append((part, f"{words} of {f'{_tidy(value * 1e6):.6g} x 10^-6 per {_DEGREES[unit.split("/")[-1]]}' if kind == 'alpha' else f'{value:.6g} {unit}'.strip()}", path, value))
    return out


def describe_joint(data: dict | None, entries: list[dict], whole: bool = False, keep: bool = False) -> dict:
    """The joint a description gives (ADR-0184 amendment 2), as a new table read by the rules above: each entry a path (`stated_path`),
    a value and the unit it was written in (None: the table's own). `whole` starts from no joint, keeping only the units, for a
    sentence that states a joint of its own; otherwise what is not stated is kept. The units come first and every value kept is
    converted to them; then the counts, which cut a table or add empty rows to it; then the values, each converted from its own unit.
    A step's thickness may be stated as a number of plies, with the adherend's ply thickness: it is multiplied out here, and the
    table keeps the thickness. A row stated whole (a step's length and both thicknesses, an adhesive's shear modulus and thickness) replaces
    the row it falls on, so nothing of the row before is left beside it; a value on its own changes its row. A step or adhesive past the
    last adds a row, and a step added with one adherend's thickness keeps the other's where that is the same in every step before; steps cut to one are
    the joint with no steps, as long and as thick as it is in all. "all" is every row there is or that is stated by number; with none, it is the one adhesive, and of steps their number is
    asked for. The table is read as `joint_from_dict` reads it, so a value still missing is refused in words, with every value
    that is missing named (`MissingValues`). An adherend or an adhesive of another material leaves what was given for the one before (`_left`):
    without a strength its check is left out and named. `keep` holds those values, for one input varied on purpose while the rest stands still."""
    held, read, units = _entries_read(data, entries)
    if beyond := _incredible(read, units):
        raise MissingValues(f"No material has this: {'; '.join(beyond)}", beyond)
    if whole:  # a joint of its own is measured its own way: the axis of the joint before is not kept
        out = {"units": units, "adherends": {}, "steps": [], "adhesives": []}
    else:
        out = _held_whole(held, units)
        if not keep:
            _drop(out, _left(out, read)[0])
    for (table, _, _), entry in read:
        if table == "middle":
            if entry.get("value") not in (*MIDDLES, SINGLE) or entry.get("unit") is not None:
                raise ValueError(f"The adherend in the middle of a double lap is one of {', '.join(MIDDLES)}, or {SINGLE} for a single bond, got {entry.get('value')!r}")
            out.pop("middle", None)
            if entry["value"] != SINGLE:
                out["middle"] = entry["value"]
        if table == "doubler":
            if entry.get("value") not in (DOUBLER, SINGLE) or entry.get("unit") is not None:
                raise ValueError(f"The doubler is the load-out adherend ({DOUBLER}), or {SINGLE} where each adherend ends at the bond, got {entry.get('value')!r}")
            out.pop("doubler", None)
            if entry["value"] != SINGLE:
                out["doubler"] = entry["value"]
        if table == "safety":
            out["safety"] = {"factor": _factor(_value(entry, "ratio", units, "The factor of safety"))}
            if out["safety"]["factor"] == 1:
                out.pop("safety")
    for (table, _, key), entry in read:
        if key == "count" and table in ("steps", "adhesives"):
            count = _value(entry, "count", units, f"The number of {table}")
            limit = MAX_STEPS if table == "steps" else MAX_ADHESIVES
            if count > limit:
                raise ValueError(f"A joint has at most {limit} {table}, got {count}")
            rows = out[table]
            out[table] = [_unstepped(rows)] if table == "steps" and count == 1 < len(rows) else rows[:count] + [{} for _ in range(count - len(rows))]
    ply = {index: _value(entry, "length", units, _where(table, index, key)) for (table, index, key), entry in read if key == "ply_thickness"}
    laid = {index for (table, index, key), _ in read if table == "adherends" and key in PLY_KEYS and key != "ply_thickness"}  # adherends stated by their plies
    for side, row in out["adherends"].items():  # an adherend that has its plies keeps their thickness, and counts in it
        if side not in ply and isinstance(row, dict) and (side in laid or "layup" in row) and "ply_thickness" in row:
            ply[side] = row["ply_thickness"]
    tapered = {name: {index: _value(entry, "count", units, _where(table, index, key)) for (table, index, key), entry in read if key == name}
               for name in ("plies_per_step", "plies")}
    load = {key: entry for (table, _, key), entry in read if table == "applied"}
    if load:
        out["applied"] = _applied(load, out.get("applied"), units)
    rows: dict[int, dict] = {}  # the loads held, each a row of its own; those stated take the place of the ones before (amendment 22)
    for (table, index, key), entry in read:
        if table == "held":
            rows.setdefault(index, {})[key] = _value(entry, HELD_KEYS[key], units, f"Held load {index}")
    if rows:
        out["held"] = [rows[index] for index in sorted(rows)]
    for table, words in (("transverse", "The share of each adherend's thickness that shears with the bond"), ("bondline", "The bondline thickness")):
        given = {key: _value(entry, (_SHARES if table == "transverse" else BONDLINE_KEYS)[key], units, words) for (name, _, key), entry in read if name == table}
        if table == "transverse" and len(given) > 1:
            raise ValueError(f"{words} is stated once")
        if "divisor" in given:
            if not given["divisor"] >= 1:
                raise ValueError(f"{words} is one part in a number of 1 or more, got {given['divisor']:g}")
            given = {"share": 1 / given["divisor"]}
        if given:
            out[table] = {**(out.get(table) or {}), **given}
    given = {key: _value(entry, TEMPERATURE_KEYS[key], units, "The temperature change" if key == "change" else f"The {key} temperature") for (name, _, key), entry in read if name == "temperature"}
    if given:  # one of the two temperatures stated anew keeps the other; a change stated takes the place of both
        out["temperature"] = given if "change" in given else {**{key: value for key, value in (out.get("temperature") or {}).items() if key != "change"}, **given}
        if "change" not in given and len(out["temperature"]) == 1:
            only, = out["temperature"]
            raise ValueError(f"The {only} temperature is stated alone: the change is from the cure temperature, where the joint is free of stress, to the service one, so state the other as well, or the change")
    stated: dict[tuple[str, object], dict] = {}
    endless: list = []  # the steps said to be long
    ends: dict[int, dict[str, float]] = {}  # each step stated by positions: where it starts and ends, as written
    for (table, index, key), entry in read:
        if table == "axis":
            if entry.get("value") not in AXIS_ENDS or entry.get("unit") is not None:
                raise ValueError(f"The end the positions are measured from is one of {', '.join(AXIS_ENDS)}, got {entry.get('value')!r}")
            out["axis"] = {**(out.get("axis") or {}), "from": entry["value"]}
            continue
        if table == "steps" and key in _POSITIONS["steps"]:
            if index == "all":
                raise ValueError("Where a step starts and ends is stated for each step by its number")
            ends.setdefault(index, {})[key] = _value(entry, "position", units, _where(table, index, key))
            continue
        if table == "check":
            out[table] = {**(out.get(table) or {}), key: _value(entry, CHECK_KEYS[key], units, "The plies' f12*" if key == "f12_star" else "The plies' criterion")}
            continue
        if table in ("units", "middle", "doubler", "applied", "held", "transverse", "bondline", "temperature", "safety") or key in ("count", "ply_thickness", "plies_per_step", "plies"):
            continue
        if table == "stations":
            out[table] = {key: _value(entry, "count", units, "The stations' divisions")}
            continue
        if (table, key, entry.get("value")) == ("steps", "length", LONG):
            endless += [index]
            continue
        value = _value(entry, _keys(table)[key], units, _where(table, index, key))
        if key.endswith("_plies"):
            side = key.removesuffix("_plies")
            if side not in ply:
                raise ValueError(f"{_where(table, index, key)} are counted in plies, so the {side.replace('_', '-')} adherend's ply thickness "
                                 "is stated with them")
            key, value = f"{side}_thickness", _tidy(value * ply[side])
        half = key in _HALVES.get(table, {})
        if half:
            key, value = key.replace("half_", ""), _tidy(2 * value)
        if key == "length" and key in stated.get((table, index), {}):
            raise ValueError(f"{'Every step' if index == 'all' else f'Step {index}'} is stated once: by its length, or by half of it")
        if half and key != "length" and any(at == (table, index, key) for at, _ in read):
            raise ValueError(f"{_where(table, index, key)} is stated once: whole, or by half of it")
        stated.setdefault((table, index), {})[key] = value
    if out.get("doubler") and tapered["plies_per_step"]:
        raise ValueError("A doubler's thickness is stated for each of its steps, from one tip to the other. An adherend that takes a number of plies more in each step "
                         "is built up from its tip to its full thickness and takes the whole load over: a lap, with no doubler stated")
    _taper(tapered["plies_per_step"], tapered["plies"], ply, stated, len(out["steps"]))
    if ends:
        lengths, offset = _lengths(ends, (out.get("axis") or {}).get("from", "load_in"), stated, len(out["steps"]),
                                   (out.get("axis") or {}).get("offset", 0.0), UNIT_SYSTEMS[units]["length"][1])
        for index, length in lengths.items():
            stated.setdefault(("steps", index), {})["length"] = length
        out["axis"] = {**(out.get("axis") or {}), "offset": offset}
    if "axis" in out:  # the axis as the table keeps it: left out where it is the joint's own, from its start at 0
        kept = {key: value for key, value in out["axis"].items() if (key, value) not in (("from", "load_in"), ("offset", 0.0), ("offset", 0))}
        out.pop("axis") if not kept else out.__setitem__("axis", kept)
    for side in laid:  # the ply's thickness is the table's where the adherend is stated by its plies
        if side in ply:
            stated.setdefault(("adherends", side), {})["ply_thickness"] = ply[side]
    uncounted = False  # every step stated alike, and nothing says how many there are
    for table in ("steps", "adhesives"):
        if (table, "all") in stated and not out[table]:  # on a joint with no row yet, "all" is of the rows stated by number, or of the first
            numbers = [index for name, index in stated if name == table and index != "all"]
            uncounted = uncounted or table == "steps" and not numbers
            out[table] = [{} for _ in range(max(numbers, default=1))]
    for (table, index), values in stated.items():
        if table == "adherends":
            row = _plies_or_plate(out["adherends"].get(index) if isinstance(out["adherends"].get(index), dict) else {}, values)
            if index in laid and "modulus" not in values:
                for held in out["steps"]:  # nor a step's own modulus from before
                    held.pop(f"{index}_modulus", None)
            out["adherends"][index] = {**row, **values}
            continue
        rows = out[table]
        targets = range(1, len(rows) + 1) if index == "all" else [index]
        for k in targets:
            while len(rows) < k:
                rows.append({})
            row = dict(values) if table == "steps" and _WHOLE[table] <= set(values) and index != "all" else {**rows[k - 1], **values}
            rows[k - 1] = _strained_row(row, k, units) if table == "adhesives" else row
    _even_thickness(out["steps"], 0 if whole else len(held.get("steps") or []))
    _thick_as_plies(out)
    for index in endless:
        if index == "all" or index > 1 or len(out["steps"]) > 1:
            raise ValueError("A bond is taken as long where it has one step: state the length of each of its steps")
        out["steps"] = out["steps"] or [{}]
        lacks = joint_missing(out | {"steps": [out["steps"][0] | {"length": 1.0}]})
        if lacks:
            raise MissingValues("The joint is not all stated", lacks, out)
        out["steps"][0]["length"] = _long(out, index)
    if uncounted:
        raise MissingValues("Every step is stated alike, and not how many there are", ["the number of steps", *joint_missing(out)], out)
    try:
        Joint(out)  # read as any table is read: what is missing or unknown is refused in words
    except ValueError as exc:
        missing = joint_missing(out)
        if missing:
            raise MissingValues(str(exc), missing, out) from exc
        raise
    return out


LONG = "long"  # a step whose length a sentence gives as long enough that a longer one carries no more


def _long(table: dict, index: int) -> float:
    """The length of a long step, in the table's units (ADR-0238 amendment 6): so many times the length its bond hands load across over (1/lambda of
    its shear lag) that its two ends no longer feel each other, with room for the length an adhesive that yields does so over. The stress at
    each end is then within 0.001 % of an endless bond's."""
    table = copy.deepcopy(table)
    table["steps"][index - 1]["length"] = 1.0
    joint = Joint(table)
    most = 0.0
    for steps in filter(None, (joint.stretched, joint.sheared)):
        for _, adhesive in joint.adhesives:
            ductility = 0.0 if not adhesive.plastic_strain or not adhesive.shear_strength_pa else adhesive.plastic_strain * adhesive.shear_modulus_pa / adhesive.shear_strength_pa
            most = max(most, (12 + 2 * math.sqrt(2 * ductility)) / step_constants(steps[index - 1], adhesive, 1.0)[0])
    most /= UNIT_SYSTEMS[table["units"]]["length"][0]
    tens = 10 ** (math.floor(math.log10(most)) - 1)
    return _tidy(math.ceil(most / tens) * tens)


def _unstepped(steps: list[dict]) -> dict:
    """The one step a stepped joint has once it is said to have no steps (ADR-0238 amendment 3): as long as all of them, and each adherend as thick as where it is
    thickest, with what that step states of it. The first step alone would leave the load-out adherend at its thinnest."""
    row = {} if any("length" not in step for step in steps) else {"length": _tidy(sum(step["length"] for step in steps))}
    for side, ends in (("load_in", steps), ("load_out", steps[::-1])):  # each is whole at its own end, where the others are alike
        full = max(ends, key=lambda step: step.get(f"{side}_thickness") or 0)
        row |= {key: value for key, value in full.items() if key.startswith(side)}
    return row


def _even_thickness(steps: list[dict], before: int) -> None:
    """A step added to the `before` a joint had, stated with one adherend's thickness only: the other keeps the thickness it has in every step before
    (ADR-0238 amendment 3), as a skin under a patch that gets one more ply. One that differs from step to step, or has a layup or a modulus of its own in one,
    is asked for as before, and so are both where neither is stated."""
    for row in steps[before:] if before else ():
        for side, other in (("load_in", "load_out"), ("load_out", "load_in")):
            key, found = f"{side}_thickness", [step.get(f"{side}_thickness") for step in steps[:before]]
            own = {f"{side}_layup", f"{side}_modulus"}
            if key not in row and f"{other}_thickness" in row and found[0] is not None and len(set(found)) == 1 and not own & set().union(row, *steps[:before]):
                row[key] = found[0]
                break


def _plies_or_plate(row: dict, values: dict) -> dict:
    """What an adherend keeps beside the values stated for it (amendment 29): its plies and a modulus or a strength of the whole are two ways to
    state one adherend, so the one stated anew takes the place of the other, and a new layup or ply is not left with the modulus of the one before."""
    drop: set[str] = set()
    if set(PLY_KEYS) & set(values):
        drop |= {"modulus", "tension_strength", "compression_strength"}
        if set(PLY_ELASTIC) <= set(values):  # another ply: nothing of the one before
            drop |= set(PLY_ELASTIC) | set(PLY_STRENGTHS) | {"library", "dataset"}
    elif "modulus" in values:
        drop |= set(PLY_KEYS)
    elif {"tension_strength", "compression_strength"} & set(values) and "modulus" in row:
        drop |= set(PLY_KEYS)
    return {key: value for key, value in row.items() if key not in drop or key in values}


def _thick_as_plies(table: dict) -> None:
    """A step's thickness left out, counted from the plies it holds (amendment 29): its own layup's, or the whole adherend's where that lists
    them. One angle for every ply says no number of them, and the thickness is then stated."""
    for side, row in table["adherends"].items():
        ply = row.get("ply_thickness") if isinstance(row, dict) else None
        if not isinstance(ply, (int, float)) or "layup" not in row:
            continue
        for step in table["steps"]:
            angles = _layup(step.get(f"{side}_layup", row["layup"]), "The layup")
            if f"{side}_thickness" not in step and len(angles) > 1:
                step[f"{side}_thickness"] = _tidy(ply * len(angles))


def _taper(per_step: dict[str, int], plies: dict[str, int], ply: dict[str, float], stated: dict, count: int) -> None:
    """The thickness in each step of an adherend that takes the same number of plies in every one (amendment 27), counted from its own
    tip and put with the steps' other values. Its plies in all, where they are stated too, are the ones its last step has."""
    for side in dict.fromkeys([*per_step, *plies]):
        whose, key = f"the {side.replace('_', '-')} adherend", f"{side}_thickness"
        if side not in per_step:
            raise ValueError(f"{whose[0].upper()}{whose[1:]}'s plies are stated in all, so state how many each step takes, or its plies in each step")
        if side not in ply:
            raise ValueError(f"The plies {whose} takes in each step are counted in plies, so its ply thickness is stated with them")
        steps = max([count, *(index for table, index in stated if table == "steps" and index != "all")])
        if not steps:
            raise ValueError(f"The plies {whose} takes in each step are stated with the number of steps")
        if side in plies and plies[side] != steps * per_step[side]:
            raise ValueError(f"{steps} steps of {per_step[side]} plies each are {steps * per_step[side]} plies, and {whose} is stated with {plies[side]}: "
                             "state its plies in each step")
        if any(key in values for (table, _), values in stated.items() if table == "steps"):
            raise ValueError(f"{whose[0].upper()}{whose[1:]}'s thickness is stated once: by its plies in every step, or in each step")
        for step in range(1, steps + 1):
            stated.setdefault(("steps", step), {})[key] = _tidy((step if side == "load_out" else steps - step + 1) * per_step[side] * ply[side])


def _strained_row(row: dict, number: int, units: str) -> dict:
    """An adhesive's row with its plastic strain worked out of the way a sentence gave it (`_STRAINS`), which needs its elastic strain:
    its shear strength over its shear modulus."""
    given = [key for key in ("plastic_strain", *_STRAINS["adhesives"]) if key in row]
    if not given or given == ["plastic_strain"]:
        return row
    out = {key: value for key, value in row.items() if key not in _STRAINS["adhesives"]}
    way = next(key for key in given if key != "plastic_strain")
    if len(given) > 2:
        raise ValueError(f"Adhesive {number}'s plastic strain is stated once: as a ratio to its elastic strain, or as the strain it fails at")
    if "shear_strength" not in row or "shear_modulus" not in row:
        raise ValueError(f"Adhesive {number}'s {way.replace('_', ' ')} is worked with its elastic strain, so its shear strength and its shear modulus are stated with it")
    system = UNIT_SYSTEMS[units]["stress"][0]
    elastic = row["shear_strength"] * system / (row["shear_modulus"] * system)
    if way == "failure_strain" and row[way] < elastic * (1 - 1e-9):
        raise ValueError(f"Adhesive {number}'s failure strain, {row[way]:g}, is below its elastic strain, {elastic:.4g}: its shear strength over its shear modulus")
    out["plastic_strain"] = _tidy(row[way] * elastic if way == "plastic_ratio" else max(0.0, row[way] - elastic))
    return out


def _lengths(ends: dict[int, dict[str, float]], measured_from: str, stated: dict, count: int, offset: float, unit: str) -> tuple[dict[int, float], float]:
    """Each step's length from the positions a description states (amendment 12), and the position of the axis' own end of the joint.
    A step with both positions is as long as they are apart. A step with one takes the other from the step beside it: where it ends
    alone ("the steps finish at ..."), it starts where the step before it along the axis ends, the first at the axis' offset; where it
    starts alone, it ends where the next one starts. The steps follow one another: a gap or an overlap between two is refused, and so
    is a step stated both by a length and by positions."""
    for index in ends:
        if "length" in stated.get(("steps", index), {}):
            raise ValueError(f"Step {index} is stated once: by its length, or by where it starts and ends")
    order = sorted(ends, reverse=measured_from == "load_out")  # along the axis, from its zero: the steps are numbered from the joint's start
    first = 1 if measured_from == "load_in" else max(count, max(ends))
    said = lambda value: f"{_tidy(value):g} {unit}"  # noqa: E731
    spans: dict[int, tuple[float, float]] = {}
    for n, index in enumerate(order):
        here = ends[index]
        before = order[n - 1] if n and abs(order[n - 1] - index) == 1 else None
        after = order[n + 1] if n + 1 < len(order) and abs(order[n + 1] - index) == 1 else None
        if "from" in here and "to" in here:
            low, high = sorted((here["from"], here["to"]))
        elif "to" in here:
            if before is not None:
                low = spans[before][1]
            elif index == first:
                low = offset
            else:
                raise ValueError(f"Step {index} is stated by where it ends alone, and the step before it along the axis by no position: state where step {index} starts")
            high = here["to"]
        else:
            if after is None or "from" not in ends[after]:
                raise ValueError(f"Step {index} is stated by where it starts alone: state where it ends")
            low, high = here["from"], ends[after]["from"]
        if not high > low:
            raise ValueError(f"Step {index} runs from {said(low)} to {said(high)}: a step ends past where it starts along the axis")
        if before is not None and abs(low - spans[before][1]) > 1e-9 * max(1.0, abs(high)):
            raise ValueError(f"Step {index} starts at {said(low)}, where step {before} ends at {said(spans[before][1])}: the steps follow one another")
        spans[index] = (low, high)
    if first in spans:
        offset = spans[first][0]
    return {index: _tidy(high - low) for index, (low, high) in spans.items()}, _tidy(offset)


def _as_typed(value: object) -> str:
    """A number as the engineer wrote it: words kept, a whole number without its point."""
    if isinstance(value, str):
        return value.strip()
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def _powered(value: float) -> str:
    """A number to six figures, a large one with its power of ten as it is written by hand: "10^7", "1.03 x 10^7"."""
    figures, _, power = f"{value:.6g}".partition("e+")
    return figures if not power else f"10^{int(power)}" if figures == "1" else f"{figures} x 10^{int(power)}"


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
        if kind == "alpha":  # read as it is written, in millionths: 5e-06 1/degF is 5 x 10^-6 per °F
            own = system["alpha"][1].split("/")[-1]
            typed = to_si(float(entry["value"]), entry["unit"], "alpha") if (entry or {}).get("unit") else None
            other = None if typed is None else entry["unit"].split("/")[-1]
            held = f"{_tidy(value * 1e6):.6g} x 10^-6 per {_DEGREES[own]}"
            return held if other in (None, own) else f"{_tidy(typed * (DEG_F if other == 'degF' else 1.0) * 1e6):.6g} x 10^-6 per {_DEGREES[other]} ({held})"
        held = f"{_powered(value)} {system[kind][1]}"
        unit = (entry or {}).get("unit")
        if unit is None or not plain(unit) or plain(unit) == plain(system[kind][1]):
            return held
        return f"{_as_typed(entry['value'])} {str(unit).strip()} ({held})"

    rows: dict[tuple, list[str]] = {}
    for entry in entries:
        name, index, key = stated_path(entry["path"])
        if name == "units":
            rows[("units",)] = [f"in {entry['value']} ({', '.join(dict.fromkeys(system[kind][1] for kind in ('length', 'modulus', 'stress', 'N')))})"]
        elif name == "middle":
            rows[("middle",)] = [f"a double lap, the {table['middle'].replace('_', '-')} adherend in the middle, bonded on both faces" if "middle" in table else "a single bond between the two adherends"]
        elif name == "doubler":
            rows[("doubler",)] = ["the load-out adherend is a doubler: it ends at both ends of the bond, and the load-in one runs on past both" if "doubler" in table
                                  else "each adherend ends at the bond"]
        elif name == "transverse":
            whole = 1 / table["transverse"]["share"]
            rows[("transverse",)] = [f"{f'1/{whole:.6g}' if abs(whole - round(whole)) < 1e-9 else format(table['transverse']['share'], '.6g')} of each adherend's thickness shears with the bond"]
        elif name == "temperature":
            typed, row = {stated_path(e["path"])[2]: e for e in entries if stated_path(e["path"])[0] == "temperature"}, table["temperature"]
            own = system["delta_T"][1]

            def degrees(key: str, row=row, typed=typed, own=own) -> str:
                held, unit = f"{row[key]:.6g} {_DEGREES[own]}", typed.get(key, {}).get("unit")
                return held if unit in (None, own) else f"{_as_typed(typed[key]['value'])} {_DEGREES[unit]} ({held})"

            rows[("temperature",)] = [f"a temperature change of {degrees('change')}" if "change" in row else
                                      f"free of stress at {degrees('cure')} and used at {degrees('service')}, a change of {_tidy(row['service'] - row['cure']):.6g} {_DEGREES[own]}"]
        elif name == "check":
            held = table["check"]
            rows[("check",)] = [f"the plies checked by {CRITERION_WORDS[held.get('criterion', JOINT_CRITERIA[0])]}{f' with f12* {held['f12_star']:.6g}' if 'f12_star' in held else ''}"]
        elif name == "bondline":
            held = table["bondline"]
            ends = {k: next((e for e in entries if stated_path(e["path"]) == ("bondline", None, k)), None) for k in ("from", "to")}
            rows[("bondline",)] = [f"worked at {held.get('count', THICKNESSES)} bondline thicknesses from {said(held['from'], 'length', ends['from'])} to {said(held['to'], 'length', ends['to'])}"]
        elif name == "safety":
            rows[("safety",)] = [f"a factor of safety of {table['safety']['factor']:.6g} on the load" if table.get("safety") else "no factor of safety"]
        elif key == "count":
            count = len(table[name])
            rows[(name, "count")] = [f"{count} {name if count != 1 else name[:-1]}"]
        elif name == "applied":
            applied, typed = table["applied"], {stated_path(e["path"])[2]: e for e in entries if stated_path(e["path"])[0] == "applied"}
            # the width as typed; where its unit is not the joint's, what the joint holds is said beside it, as for every value
            held = f"{applied['width']:.6g} {system['length'][1]}" if "width" in applied else ""
            width = said(applied["width"], "length", typed.get("width")) if "width" in applied else ""
            other = width != held  # typed in another unit: "3 in (76.2 mm)"
            if "shear" in typed:
                rows[("applied", "shear", None)] = [f"the in-plane shear load {said(applied.get('shear', 0.0), 'N', typed['shear'])}"]
            if not {"load", "force", "width", "force_on"} & set(typed):
                continue
            if "force" in typed:  # a total force as typed, with the load per unit width the engine made of it
                rows[("applied",)] = [f"the load {_as_typed(typed['force']['value'])} {str(typed['force'].get('unit')).strip()} on {'each' if applied.get('force_on') == 'strip' else 'a width of'} "
                                      f"{_as_typed(applied['strip']) + ' ' + system['length'][1] if 'strip' in applied else width.split(' (')[0]} ({applied['load']:.6g} {system['N'][1]}{f' on {held}' if other else ''})"]
            else:
                on = f" on a width of {width}" if width else ""
                rows[("applied",)] = [f"the load {said(applied.get('load', 0.0), 'N', typed['load'])}{on}" if "load" in typed else
                                      f"the load{on}, the same force as before ({applied['load']:.6g} {system['N'][1]})" if applied.get("force_on") == "joint" and "load" in applied else f"the load{on}"]
        elif name == "held":
            which, share = key.removesuffix("_share"), key.endswith("_share")
            row = [r for r in table["held"] if key in r]
            nth = [stated_path(e["path"])[1] for e in entries if stated_path(e["path"])[0] == "held" and stated_path(e["path"])[2] == key]
            value = row[sorted(set(nth)).index(index)][key]
            words = {"load": "the load along the joint", "shear": "the in-plane shear load"}[which]
            rows[("held", index, None)] = [f"{words} held at {f'{value:.6g} times its own elastic limit' if share else said(value, 'N', entry)}"]
        elif name == "axis":
            rows[("axis",)] = [f"positions measured from the {table.get('axis', {}).get('from', 'load_in').replace('_', '-')} end"]
        elif key in _POSITIONS.get(name, {}):
            parts = rows.setdefault((name, index), [])
            parts.append(f"{'from' if key == 'from' else 'to'} {said(_value(entry, 'position', table['units'], key), 'length', entry)}")
            if not any(e is not entry and stated_path(e["path"])[:2] == (name, index) and stated_path(e["path"])[2] in _POSITIONS[name]
                       for e in entries[entries.index(entry) + 1:]):  # after the step's last position: the length the engine made of them
                parts.append(f"so {table[name][index - 1]['length']:.6g} {system['length'][1]} long")
        elif key == "length" and entry["value"] == LONG:
            rows.setdefault((name, index), []).append(f"long, worked at {table[name][0]['length']:.6g} {system['length'][1]}, past which a longer bond changes nothing")
        elif key == "half_length":
            length = table[name][0 if index == "all" else index - 1]["length"]
            rows.setdefault((name, index), []).append(f"half length {said(length / 2, 'length', entry)}, so {length:.6g} {system['length'][1]} long")
        elif key in _HALVES.get(name, {}):
            thickness = table[name][0 if index == "all" else index - 1][key.replace("half_", "")]
            rows.setdefault((name, index), []).append(f"{key.removesuffix('_half_thickness').replace('_', '-')} twice {said(thickness / 2, 'length', entry)}, so {thickness:.6g} {system['length'][1]}")
        elif key in ("design_strain", "design_share"):
            typed = f"{_as_typed(entry['value'])}{' ' + str(entry['unit']).strip() if entry.get('unit') else ''}"
            rows.setdefault((name, index), []).append(f"its load at a shear strain of {typed}" if key == "design_strain" else f"its load at the elastic strain and {typed} of the plastic one")
        elif key in ("plastic_strain", *_STRAINS["adhesives"]):
            held = f"plastic strain {table[name][0 if index == 'all' else index - 1]['plastic_strain']:.6g}"
            typed = f"{_as_typed(entry['value'])}{' ' + str(entry['unit']).strip() if entry.get('unit') else ''}"
            part = {"plastic_strain": f"plastic strain {typed} ({held.split()[-1]})" if entry.get("unit") else held,
                    "plastic_ratio": f"plastic strain {typed} times the elastic strain, so {held}",
                    "failure_strain": f"fails at a shear strain of {typed}, so {held}"}[key]
            rows.setdefault((name, index), []).append(part)
        elif name == "stations":
            rows[("stations",)] = [f"each step in {table['stations']['divisions']} equal parts"]
        elif key == "plies":
            continue  # said with the plies in each step
        elif key == "plies_per_step":
            each, own = int(entry["value"]), [row[f"{index}_thickness"] for row in table["steps"]]
            rows.setdefault((name, index), []).append(
                f"{each} {'ply' if each == 1 else 'plies'} more in each step from its tip, {len(own) * each} in all, so "
                f"{', '.join(f'{t:.6g}' for t in own)} {system['length'][1]} thick in steps 1 to {len(own)}")
        elif key == "plies_dropped_at":
            rows.setdefault((name, index), []).append(f"its plies end {'at the bond' if entry['value'] == 'bond' else 'at the outside'} from step to step")
        elif key == "layup" or key in STEP_LAYUPS:
            whose = "" if key == "layup" else f"{key.removesuffix('_layup').replace('_', '-')} "
            one = len(_layup(str(entry["value"]), "The layup")) == 1
            rows.setdefault((name, index), []).append(f"{whose}{'every ply at' if one else 'layup'} {str(entry['value']).strip()}{'°' if one else ''}")
        elif key == "nu12":
            rows.setdefault((name, index), []).append(f"{PLY_WORDS[key]} {_as_typed(entry['value'])}")
        elif key in PLY_ELASTIC or key in PLY_STRENGTHS:
            rows.setdefault((name, index), []).append(f"{PLY_WORDS[key]} {said(table[name][index][key], PLY_KEYS[key], entry)}")
        elif key == "ply_thickness":
            rows.setdefault((name, index), []).append(f"plies {said(_value(entry, 'length', table['units'], key), 'length', entry)} thick")
        else:
            shown = key if not key.endswith("_plies") else f"{key.removesuffix('_plies')}_thickness"
            row = table["adherends"][index] if name == "adherends" else table[name][0 if index == "all" else index - 1]
            words = {"load_in_thermal_expansion": "load-in thermal expansion {}", "load_out_thermal_expansion": "load-out thermal expansion {}", "thermal_expansion": "thermal expansion {}",
                     "load_in_transverse_shear_modulus": "load-in transverse shear modulus {}", "load_out_transverse_shear_modulus": "load-out transverse shear modulus {}",
                     "transverse_shear_modulus": "transverse shear modulus {}", "load_in_shear_modulus": "load-in in-plane shear modulus {}", "load_out_shear_modulus": "load-out in-plane shear modulus {}",
                     "length": "{} long", "thickness": "{} thick", "load_in_thickness": "load-in {}", "load_out_thickness": "load-out {}",
                     "load_in_modulus": "load-in modulus {}", "load_out_modulus": "load-out modulus {}", "shear_modulus": "in-plane shear modulus {}" if name == "adherends" else "shear modulus {}",
                     "shear_strength": "shear strength {}", "tension_strength": "tension strength {}", "compression_strength": "compression strength {}", "free_length": "free for {} outside the bond",
                     "tensile_modulus": "tensile modulus {}", "peel_strength": "peel strength {}", "modulus": "{}", "name": "{}"}[shown]
            part = words.format(said(row[shown], _keys(name)[shown], entry if shown == key else None)) + (f" ({entry['value']:g} {'ply' if entry['value'] == 1 else 'plies'})" if shown != key else "")
            rows.setdefault((name, index), []).append(part)
    out = []
    # a doubler's joint is said in its own names (amendment 40): the doubler, and the adherend that runs on under it
    names = (("load-in adherend", "adherend that runs on"), ("load-out adherend", "doubler"), ("load-in ", "adherend "), ("load-out ", "doubler ")) if "doubler" in table else ()
    for where, parts in rows.items():
        if where != ("doubler",):
            for old, new in names:
                parts = [part.replace(old, new) for part in parts]
        if len(where) != 2 or where[1] == "count":
            out.append(parts[0])
            continue
        name, index = where
        side = f"{str(index).replace('_', '-')} adherend"
        whose = f"the {dict(names).get(side, side)}" if name == "adherends" else \
            f"{'every ' + name[:-1] if index == 'all' else name[:-1] + ' ' + str(index)}"
        out.append(f"{whose}: {', '.join(parts)}")
    return out
