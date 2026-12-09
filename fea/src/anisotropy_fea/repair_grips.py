"""A strip gripped at its ends and free to bend between them, solved by our own plane elements stiffened by its pull (ADR-0195).

A coupon in a test machine is gripped at its two ends and pulled. A patch on one side of it, or a flush repair whose cover
plies lie on one side, moves the strip's neutral axis away from the line the grips pull along, so the load bends the strip;
the pull then straightens it again, the more the harder it pulls. A linear solve leaves the second part out and bends the
strip many times too far (2.1 mm against 0.1 mm on the example repair at 100 N/mm). The slice of ADR-0132 is solved here
with three changes:

- The laminate's bottom face is free. The panel's end is the grip's edge (the panel's length is the free length between the
  grips): its nodes are held from moving through the thickness and move along the load as one, so the grip holds the end
  straight and square, and the load is one force on that movement. Each ply at the end takes its share by its stiffness.
- The solids' matrix is stiffened by the stress the pull leaves in them, the initial-stress (geometric) matrix of a
  linearised large-rotation solve (`bond_solver.stress_stiffness`). The stress is the slice's held flat (ADR-0132) under the
  same load, so the stiffening is that stress times the load over the load it was solved at:

      (K + (N / N0) K_sigma) u = (N / N0) f0

  The answer does not grow in proportion to the load, so the load at which a stress reaches its strength is found by solving
  again until it does (`gripped_limits`).
- What is read: the stresses as before (in the slice's axes, which the strip's small turns leave as they are), and the force
  along the load on a cut across the slice as the first row of the stress turned with the element: the stress along the load
  plus the held-flat stress times the turn, (N / N0) (S0_xx du_x/dx + S0_xz du_x/dz) (`along_load`).

CalculiX's own large-rotation solve of the same model (NLGEOM, `repair_model`'s deck for hold "ends") is the twin: its stress
turned back to the slice's axes agrees with ours within half a percent on the largest bondline shear and the deflection, and
within about two percent on the largest peel stress, on the example repair and a published coupon's (ADR-0195). The width
strain is each station's own, uniform through the thickness: a narrow strip's anticlastic curl as it bends is not modelled.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, replace

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

from anisotropy_engine.repair import far_field

from .bond_solver import FACTOR, element_strains, point_gradients, point_stresses, solid_stiffness, stress_stiffness
from .repair_bond import end_forces, width_forces
from .repair_model import (
    SliceAnswer, SliceModel, SliceModelError, SliceResults, _stress_in_slice_axes, element_kinds, gauge_row, grip_nodes, held_nodes,
    slice_answer,
)

PLANE = [0, 2, 4]  # of a stiffness's six rows (xx, yy, zz, yz, xz, xy): along the load, through the thickness, the shear between
LIMIT_TOLERANCE = 1e-5  # of the strength: how near a stress must come to it for its load to be found
LIMIT_SOLVES = 12  # the most solves the search for one load may take
SOLVER = "anisotropy_fea.bond_solver, stiffened by the pull"
# The gauge's strains its chord modulus is taken between (ADR-0196): the range ASTM D3039 sets for a tensile chord modulus,
# 1,000 to 3,000 microstrain (UNVERIFIED against the standard's own text, which this container could not reach).
GAUGE_CHORD = (0.001, 0.003)


@dataclass
class GrippedSlice:
    """A gripped strip's slice ready to solve at any load. `matrix` is the solids' stiffness and `stiffening` the initial-stress
    matrix of the slice held flat under the model's load, both on the movements left free, the grip's movements as one;
    `unit` the forces at the model's load on those movements (the load on the grip less the width strain's)."""

    model: SliceModel
    matrix: sp.csc_matrix
    stiffening: sp.csc_matrix
    unit: np.ndarray
    spread: sp.csr_matrix  # from the free movements to every node's two
    flat: list[np.ndarray]  # the held-flat stress at each of the four integration points, (m, 3): along, through, shear
    solves: int = 0

    @property
    def load(self) -> float:
        return float(self.model.load_n_per_m)

    def at(self, load: float) -> SliceModel:
        """The model under another load: the width strain and the far field scaled to it."""
        if load == self.load:
            return self.model
        return replace(self.model, load_n_per_m=float(load), width=self.model.width * (load / self.load),
                       far=far_field(self.model.repair, float(load)))

    def displacement(self, load: float) -> np.ndarray:
        """Every node's two movements (m) under `load` (N/m)."""
        scale = load / self.load
        solved = spla.splu((self.matrix + scale * self.stiffening).tocsc(), **FACTOR).solve(scale * self.unit)
        self.solves += 1
        return self.spread @ solved

    def results(self, load: float) -> tuple[SliceModel, SliceResults]:
        """The model under `load` and its answer as the elastic solve's results: each element's mean strain and stress, the
        stress along the load on a cut across the slice, and the movements."""
        started = time.perf_counter()
        model = self.at(load)
        moved = self.displacement(load)
        strain = element_strains(model.nodes_m, model.elements, moved)
        stress = _stress_in_slice_axes(model, strain)[:, [0, 1, 2, 4]]
        along = stress[:, 0] + along_load(model.nodes_m, model.elements, moved, self.flat, load / self.load)
        return model, SliceResults(strain, stress, time.perf_counter() - started, len(self.unit), SOLVER, along, moved.reshape(-1, 2))


def along_load(nodes: np.ndarray, elements: np.ndarray, displacement: np.ndarray, flat: list[np.ndarray], scale: float) -> np.ndarray:
    """Each element's mean of the stress the turn adds along the load on a cut across the slice: the held-flat stress times
    the turn, scale (S0_xx du_x/dx + S0_xz du_x/dz), the stiffening's own share of the force the cut carries."""
    total = np.zeros(len(elements))
    for gradient, stress in zip(point_gradients(nodes, elements, displacement), flat):
        total += stress[:, 0] * gradient[:, 0, 0] + stress[:, 2] * gradient[:, 0, 1]
    return scale * total / 4


def flat_stress(model: SliceModel) -> list[np.ndarray]:
    """The stress at each integration point of the slice held flat on its bottom face (ADR-0132) under the model's load, the
    load on the panel's end as each ply's far-field stress: the stress the pull leaves in the strip before it bends."""
    nodes, elements, mesh = model.nodes_m, model.elements, model.mesh
    solid = list(model.stiffness)
    plane = np.array([solid[index][np.ix_(PLANE, PLANE)] for index in mesh.region])
    across = np.array([solid[index][PLANE, 1] for index in mesh.region]) * model.width[:, None]
    load = end_forces(mesh, nodes, elements, model.far) - width_forces(mesh, nodes, elements, solid, model.width)
    middle, bottom = held_nodes(nodes)
    free = np.setdiff1d(np.arange(2 * len(nodes)), np.concatenate([2 * middle, 2 * bottom + 1]))
    moved = np.zeros(2 * len(nodes))
    moved[free] = spla.splu(solid_stiffness(nodes, elements, plane)[free][:, free].tocsc(), **FACTOR).solve(load[free])
    return point_stresses(nodes, elements, plane, moved, across)


def gripped_slice(model: SliceModel) -> GrippedSlice:
    """The gripped strip's matrices: the middle held along the load, the grip's edge held through the thickness and its nodes
    tied to move along the load as one, the load one force on that movement."""
    if model.hold != "ends":
        raise SliceModelError("Only a strip gripped at its ends is solved stiffened by its pull")
    nodes, elements, mesh = model.nodes_m, model.elements, model.mesh
    solid = list(model.stiffness)
    plane = np.array([solid[index][np.ix_(PLANE, PLANE)] for index in mesh.region])
    middle = held_nodes(nodes)[0]
    grip = grip_nodes(nodes)
    size = 2 * len(nodes)
    fixed = np.concatenate([2 * middle, 2 * grip + 1])
    tied = np.setdiff1d(2 * grip, fixed)
    free = np.setdiff1d(np.arange(size), np.concatenate([fixed, tied[1:]]))
    position = np.full(size, -1)
    position[free] = np.arange(len(free))
    position[tied[1:]] = position[tied[0]]
    moving = np.flatnonzero(position >= 0)
    spread = sp.coo_matrix((np.ones(len(moving)), (moving, position[moving])), shape=(size, len(free))).tocsr()
    load = -width_forces(mesh, nodes, elements, solid, model.width)
    load[tied[0]] += float(model.load_n_per_m)
    flat = flat_stress(model)
    shrink = spread.T.tocsr()
    return GrippedSlice(model, (shrink @ solid_stiffness(nodes, elements, plane) @ spread).tocsc(),
                        (shrink @ stress_stiffness(nodes, elements, flat) @ spread).tocsc(), shrink @ load, spread, flat)


def _found(gripped: GrippedSlice, value, start: float, criterion: str) -> float | None:
    """The load at which value(answer) reaches 1, from a first guess (`_reached`); value returns None where nothing reaches the
    strength."""
    return _reached(lambda load: value(slice_answer(*gripped.results(load), criterion)), start)


def _reached(value, start: float) -> float | None:
    """The load at which value(load) reaches 1, from a first guess: each next guess moves the load's logarithm by the
    logarithm still missing over the slope of the last two guesses (1 at first, as if the stresses grew with the load)."""
    loads, logs = [], []
    load = float(start)
    for _ in range(LIMIT_SOLVES):
        now = value(load)
        if now is None or not now > 0:
            return None
        if abs(math.log(now)) < LIMIT_TOLERANCE:
            return load
        loads.append(math.log(load))
        logs.append(math.log(now))
        slope = 1.0 if len(loads) < 2 or loads[-1] == loads[-2] else (logs[-1] - logs[-2]) / (loads[-1] - loads[-2])
        if not slope > 0.05:
            slope = 1.0
        load = math.exp(loads[-1] + logs[-1] / slope)
    raise RuntimeError(f"The load at which the gripped strip reaches what was asked was not found in {LIMIT_SOLVES} solves")


def gripped_limits(gripped: GrippedSlice, answer: SliceAnswer) -> dict:
    """The loads per unit width (N/m) at which the largest bondline shear reaches the adhesive's shear strength, the largest
    peel stress the peel strength, and the first ply a strength, each found by solving again (the answer does not grow in
    proportion to the load), with the first ply's name. Each search starts where the stresses would reach the strength if
    they grew with the load."""
    adhesive = answer.model.repair.adhesive
    found = {"adhesive": None, "peel": None, "ply": None, "ply_name": None}
    if adhesive.shear_strength_pa is not None:
        found["adhesive"] = _found(gripped, lambda now: adhesive.shear_strength_pa / abs(now.peak_shear.value_pa),
                                   gripped.load * adhesive.shear_strength_pa / abs(answer.peak_shear.value_pa), answer.criterion)
    if adhesive.peel_strength_pa is not None and answer.peak_peel.value_pa > 0:
        found["peel"] = _found(gripped, lambda now: adhesive.peel_strength_pa / now.peak_peel.value_pa if now.peak_peel.value_pa > 0 else None,
                               gripped.load * adhesive.peel_strength_pa / answer.peak_peel.value_pa, answer.criterion)
    checked = [ply for ply in answer.plies if ply.ratio is not None]
    if checked:
        names = {}

        def lowest(now: SliceAnswer) -> float:
            ply = min((one for one in now.plies if one.ratio is not None), key=lambda one: one.ratio)
            names["last"] = ply.name
            return ply.ratio

        found["ply"] = _found(gripped, lowest, gripped.load * min(ply.ratio for ply in checked), answer.criterion)
        found["ply_name"] = names.get("last")
    return found


def gauge_reading(gripped: GrippedSlice, displacement: np.ndarray) -> dict:
    """A gripped strip's gauge as its test reads it (ADR-0196), in SI: the strain over the gauge's length under the model's load,
    and the chord modulus, the change of the load over the laminate's thickness between the loads at which the gauge reads the
    two strains of `GAUGE_CHORD` over the change of strain, each load found by solving again (the strain does not grow in
    proportion to the load)."""
    model = gripped.model
    repair = model.repair
    row = gauge_row(model.nodes_m, model.elements, element_kinds(model.mesh), repair.gauge_length_m, repair.gauge_face)
    strain = float(row @ displacement.reshape(-1)) / repair.gauge_length_m
    if not strain > 0:
        raise SliceModelError(f"The gauge on the {repair.gauge_face} face shortens under the pull ({strain:.3g}): a chord modulus is read "
                              "where the gauge stretches")
    loads = []
    for target in GAUGE_CHORD:
        def value(load: float, target: float = target) -> float:
            return target / (float(row @ gripped.displacement(load)) / repair.gauge_length_m)

        loads.append(_reached(value, gripped.load * target / strain))
    thickness = repair.thickness_m
    return {"length": repair.gauge_length_m, "face": repair.gauge_face, "strain": strain, "from": GAUGE_CHORD[0], "to": GAUGE_CHORD[1],
            "modulus": (loads[1] - loads[0]) / thickness / (GAUGE_CHORD[1] - GAUGE_CHORD[0]), "thickness": thickness, "loads": loads}


def gripped_answer(model: SliceModel, criterion: str = "max_stress") -> tuple[SliceAnswer, GrippedSlice]:
    """A gripped strip's slice solved by our own elements under the model's load, read as the elastic solve's answer is
    (`slice_answer`), with the three limit loads found by solving again and, when the strip states a gauge, its reading."""
    started = time.perf_counter()
    gripped = gripped_slice(model)
    at, results = gripped.results(gripped.load)
    answer = slice_answer(at, results, criterion)
    limits = gripped_limits(gripped, answer)
    gauge = None if model.repair.gauge_length_m is None else gauge_reading(gripped, results.displacement)
    return replace(answer, results=replace(answer.results, seconds=time.perf_counter() - started), found_limits=limits, gauge=gauge), gripped


def twin_differences(ours: SliceAnswer, twin: SliceAnswer) -> dict:
    """How far CalculiX's large-rotation solve is from ours, each as a fraction of ours: the largest bondline shear, the
    largest peel stress and the deflection at the repair's middle, and, when the strip states a gauge, the strain it reads
    (ADR-0196), read from CalculiX's printed movements by the same row."""
    def apart(a: float, b: float) -> float:
        return abs(b - a) / abs(a) if a else (0.0 if b == a else math.inf)

    found = {"peak_shear": apart(ours.peak_shear.value_pa, twin.peak_shear.value_pa), "peak_peel": apart(ours.peak_peel.value_pa, twin.peak_peel.value_pa),
             "deflection": apart(ours.deflection_m, twin.deflection_m)}
    if ours.gauge is not None and twin.results.displacement is not None:
        model, repair = twin.model, twin.model.repair
        row = gauge_row(model.nodes_m, model.elements, element_kinds(model.mesh), repair.gauge_length_m, repair.gauge_face)
        found["gauge"] = apart(ours.gauge["strain"], float(row @ twin.results.displacement.reshape(-1)) / repair.gauge_length_m)
    return found
