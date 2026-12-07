"""The mesh convergence study of a coupon (ADR-0068): the kernel solves the coupon on its own mesh and on refinements of it, and the
validation quantities of ADR-0066 are read on every mesh beside the clamped-edge peaks, so an engineer sees which numbers settle as the
mesh is refined and which keep growing.

The refinements divide every element of a structured mesh in two along each axis (the counts doubled, or the element size halved), so
the node rows on the tab lines stay where they are and the gauge-centre element shrinks around the same point. The quantities are the
reaction, the strain and every ply's sigma_1, sigma_2, tau_12 at the element nearest the centre probe, every ply's largest |sigma_1| over
the mesh (at the tab corner, the clamped edge), and the first-ply-failure factor over the whole mesh and over the gauge section. A
quantity has settled when its last refinement changes it by less than SETTLED of its value (a triple: of the triple's largest component,
so a component that is noise beside the others does not count). Nothing here judges a model: the page and the document print the table
and these flags, and the ADR says what they mean.

An open-hole coupon's O-grid (ADR-0068 amendment 1) is studied the other way round: its own mesh is the finest, and the two before it are
coarser by HOLE_STEP each (about two thirds of the nodes around the hole and of its rings, the element size 1.5 times larger, the rings'
grading kept), because the band and the column through the hole carry its nodes across the whole plate and the setup already raises them
towards the element limit. Beside the quantities above, read at the far-field probe, each mesh carries the hole's own values as the answer
reads them (`places`): the concentration factor, the tangential stress around a quarter of the edge and the stress along the load out
across the width, each set's change read against its largest value.
"""

from __future__ import annotations

import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np

from .abaqus_reader import read_deck
from .femodel import FEModel, build_model
from .fields import answer_edges, elements_touching_grips, gauge_failures
from .fields import field_data
from .mesher import MeshError
from .places import PlaceError, value_at
from .recovery import at_edges, deck_f12_star, element_ply_states, strength_ratios
from .results import ShellSolution
from .spec import IN_PLANE_KINDS, MOST_ELEMENTS, CouponSpec, SpecError, element_estimate, mesh_counts
from .units import deck_units_of, from_si
from .write_abaqus import write_abaqus

FACTORS = (1, 2, 4)  # the spec's mesh, then each element split in two along both axes, then in four
CAP = MOST_ELEMENTS  # elements: a refinement past this is left out of the study and the table says so
SETTLED = 0.01  # a quantity has settled when the last refinement moves it by less than this fraction of its value
HOLE_STEP = 1.5  # an open-hole O-grid's meshes: each coarser than the next by this much, the coupon's own mesh the finest (amendment 1)
HOLE_FACTORS = (1 / HOLE_STEP ** 2, 1 / HOLE_STEP, 1.0)
HOLE_ANGLES = (0.0, 15.0, 30.0, 45.0, 60.0, 75.0, 90.0)  # degrees from the load: a quarter of the hole's edge, every 15 degrees
HOLE_RADII = (1.5, 2.0, 3.0)  # hole radii from the hole's centre, across the load: where the stress falls back towards the far field


class ConvergenceError(ValueError):
    """The study does not apply to this coupon as stated; the message says why, and the result carries it as `reason`."""


def hole_grid(spec: CouponSpec) -> bool:
    """Whether the coupon is meshed by the O-grid around a hole (Gmsh's blocks), which the study steps down from rather than refines."""
    return spec.mesh.mesher == "gmsh" and spec.mesh.hole is not None and spec.geometry.hole_diameter is not None


def coarser_hole_grid(spec: CouponSpec, factor: float) -> CouponSpec:
    """The O-grid with `factor` (at most 1) of its nodes around the hole and of its rings, whole and at least 8 and 1, and its element
    size over `factor`; where the rings change, their growth is eased so the ringed square is graded as before, as the setup eases it."""
    if not 0.0 < factor <= 1.0:
        raise ConvergenceError(f"an open-hole coupon's meshes step down from its own: a factor above 0 and at most 1, not {factor!r}")
    if factor == 1.0:
        return spec
    m = spec.mesh
    h = m.hole
    quarter = max(2, round(h.circumferential / 4 * factor))
    rings = max(1, round(h.radial_layers * factor))
    growth = h.growth if rings == h.radial_layers else float(f"{h.growth ** (h.radial_layers / rings):.8g}")
    hole = h.model_copy(update={"circumferential": 4 * quarter, "radial_layers": rings, "growth": growth})
    return spec.model_copy(update={"mesh": m.model_copy(update={"element_size": m.element_size / factor, "hole": hole})})


def refined(spec: CouponSpec, factor: float) -> CouponSpec:
    """The spec with every element of its structured mesh divided `factor` times along each axis: the counts multiplied, the seeds per
    segment multiplied, or the element size divided, so each tab line and partition line keeps its node row. An open-hole O-grid steps
    down instead (`coarser_hole_grid`)."""
    if hole_grid(spec):
        return coarser_hole_grid(spec, factor)
    if factor < 1 or int(factor) != factor:
        raise ConvergenceError(f"a refinement factor is a whole number of 1 or more, not {factor!r}")
    m = spec.mesh
    if m.mesher != "structured":
        raise ConvergenceError(f"the study refines a structured mesh or an open-hole coupon's O-grid; this coupon is meshed by {m.mesher} "
                               "without a hole")
    if factor == 1:
        return spec
    if m.y_seeds is not None:
        update = {"nx": m.nx * factor, "y_seeds": [n * factor for n in m.y_seeds]}
    elif m.nx is not None:
        update = {"nx": m.nx * factor, "ny": m.ny * factor}
    else:
        update = {"element_size": m.element_size / factor}
    return spec.model_copy(update={"mesh": m.model_copy(update=update)})


def solve(spec: CouponSpec) -> tuple[FEModel, Any, Any]:
    """The model, the deck our kernel read and its solution: the spec written as our Abaqus deck and read back, as every run does, so
    the study solves exactly what the job solves."""
    model = build_model(spec)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "convergence.inp"
        path.write_text(write_abaqus(model), encoding="utf-8", newline="\n")
        deck = read_deck(path, deck_units_of(spec.units))
    from .kernel import solve_deck  # noqa: E402  (the kernel imports the readers; kept local as build_model.py keeps it)

    return model, deck, solve_deck(deck)


def centroids(mesh) -> np.ndarray:
    return mesh.xy[mesh.connectivity[:, :4]].mean(axis=1)


def mesh_values(spec: CouponSpec, factor: int, model: FEModel, deck, solution) -> dict[str, Any]:
    """The quantities of ADR-0066 on one mesh, in the coupon's units, with the mesh's size and the solve's seconds filled in by the caller."""
    if isinstance(solution, ShellSolution):
        raise ConvergenceError("the study reads a membrane state; a bending coupon or a plate is a later step")
    units = spec.units
    mesh = solution.mesh
    g = spec.geometry
    xy = centroids(mesh)
    # the record's gauge-centre element, by the deck label the model gives it (ADR-0066); an open-hole coupon's centre is the hole, so its
    # strain and ply stresses are read at its far-field probe, halfway between the tab and the hole (amendment 1)
    probe = next((name for name in ("centre", "far") if name in model.probe_elements), None)
    if probe is not None:
        label = model.probe_elements[probe] + 1
        gauge = next(e for e, key in enumerate(mesh.element_keys) if key[1] == label)
    else:  # no probe: the coupon's centre, or on an open-hole coupon the far-field point the setup's probe sits at
        at = [g.width / 2.0, ((g.tab_length or 0.0) + g.length / 2.0) / 2.0 if hole_grid(spec) else g.length / 2.0]
        gauge = int(np.argmin(np.linalg.norm(xy - np.array(at), axis=1)))
    reaction_set = model.reaction_set
    reaction = solution.reaction_of(deck.nsets[reaction_set])
    field = element_ply_states(solution)
    stress_12 = np.stack(field.stress_12)  # (ne, plies, 3), Pa
    angles = [float(a) for a in field.angles_deg[gauge]]
    gripped = elements_touching_grips(deck, solution)
    peaks = []
    for k in range(stress_12.shape[1]):
        e = int(np.argmax(np.abs(stress_12[:, k, 0])))
        peaks.append({"ply": k + 1, "angle": angles[k], "s1": float(from_si(stress_12[e, k, 0], "stress", units)), "element": int(mesh.element_keys[e][1]),
                      "touches_grip": e in gripped})
    f12 = deck_f12_star(deck)
    edges = answer_edges(deck, solution)  # the answer is read at the free edges too (ADR-0085 amendment 2)
    failures = {}
    for criterion in spec.output.fpf_criteria:
        try:
            failures[criterion] = at_edges(strength_ratios(solution, criterion, f12, field), solution, edges, f12)
        except Exception as exc:  # a criterion the deck's strengths do not allow: the summary leaves it out the same way (build_model.py)
            if "allow" not in str(exc) and "strength" not in str(exc).lower():
                raise
    in_gauge = gauge_failures(deck, solution, failures, shell=False)
    hole = hole_values(spec, deck, solution) if hole_grid(spec) else None
    return {"factor": factor, "elements": int(mesh.element_count), "nodes": int(mesh.node_count),
            "reaction": float(abs(from_si(reaction[1], "force", units))), "reaction_set": reaction_set,
            "gauge_element": int(mesh.element_keys[gauge][1]), "gauge_probe": probe, "gauge_xy": [float(from_si(v, "length", units)) for v in xy[gauge]],
            "gauge_strain": [float(v) for v in solution.strain[gauge]],
            "plies": [{"ply": k + 1, "angle": angles[k], "stress_12": [float(from_si(v, "stress", units)) for v in stress_12[gauge, k]]}
                      for k in range(stress_12.shape[1])],
            "peaks": peaks,
            "fpf": {criterion: float(f.factor) for criterion, f in failures.items()},
            "fpf_gauge": {criterion: float(f.factor) for criterion, f in in_gauge.items()},
            **({"hole": hole} if hole is not None else {})}


def hole_values(spec: CouponSpec, deck, solution) -> dict[str, Any]:
    """The hole's own values on one mesh, read from the mesh's fields as the answer reads them (`places`): the concentration factor, the
    tangential stress at the edge every 15 degrees from the load over a quarter, and the stress along the load out across the width at
    HOLE_RADII hole radii from the centre (those inside the plate's edge), all the laminate's mean through the thickness."""
    fields = field_data(deck, solution, spec.units, criteria=())
    radius = spec.geometry.hole_diameter / 2
    out = [m for m in HOLE_RADII if m * radius < spec.geometry.width / 2]  # the hole sits at the centre of the width
    try:
        kt = value_at(fields, {"concentration": {}}, "laminate_sigma_load")[0]
        edge = value_at(fields, {"hole_edge": {}, "angles_deg": list(HOLE_ANGLES)}, "tangential")
        across = value_at(fields, {"from_hole": {"angle_deg": 90.0}, "radii": out}, "laminate_sigma_load") if out else []
    except PlaceError as exc:
        raise ConvergenceError(f"the hole's values could not be read on this mesh: {exc}") from exc
    return {"kt": float(kt["value"]),
            "edge": [{"angle": a, "value": float(v["value"])} for a, v in zip(HOLE_ANGLES, edge)],
            "across": [{"radii": m, "value": float(v["value"])} for m, v in zip(out, across)]}


def relative_change(before: float, after: float, scale: float | None = None) -> float | None:
    """(after - before) as a fraction of |after| (or of `scale` when given, the triple's largest component); None when the scale is zero."""
    scale = abs(after) if scale is None else abs(scale)
    return None if scale == 0.0 else float((after - before) / scale)


def changes_of(meshes: list[dict[str, Any]]) -> dict[str, Any]:
    """Each quantity's change from one mesh to the next, as a fraction (None for the first mesh and where the value is zero)."""
    pairs = list(zip(meshes, meshes[1:]))

    def scalar(get) -> list[float | None]:
        return [None] + [relative_change(get(a), get(b)) for a, b in pairs]

    def triple(get) -> list[list[float | None] | None]:
        out: list[list[float | None] | None] = [None]
        for a, b in pairs:
            va, vb = get(a), get(b)
            scale = max(abs(float(v)) for v in vb)
            out.append([relative_change(float(x), float(y), scale) for x, y in zip(va, vb)])
        return out

    plies = range(len(meshes[0]["plies"]))
    criteria = [c for c in meshes[0]["fpf"] if all(c in m["fpf"] for m in meshes)]
    gauge_criteria = [c for c in meshes[0]["fpf_gauge"] if all(c in m["fpf_gauge"] for m in meshes)]
    out = {"reaction": scalar(lambda m: m["reaction"]),
           "gauge_strain": triple(lambda m: m["gauge_strain"]),
           "plies": [{"ply": k + 1, "stress_12": triple(lambda m, k=k: m["plies"][k]["stress_12"])} for k in plies],
           "peaks": [{"ply": k + 1, "s1": scalar(lambda m, k=k: m["peaks"][k]["s1"])} for k in plies],
           "fpf": {c: scalar(lambda m, c=c: m["fpf"][c]) for c in criteria},
           "fpf_gauge": {c: scalar(lambda m, c=c: m["fpf_gauge"][c]) for c in gauge_criteria}}
    if all("hole" in m for m in meshes):  # an open-hole coupon (amendment 1): the edge and the line each read against their largest value
        values = lambda m, key: [p["value"] for p in m["hole"][key]]  # noqa: E731
        out["hole"] = {"kt": scalar(lambda m: m["hole"]["kt"]), "edge": triple(lambda m: values(m, "edge")),
                       **({"across": triple(lambda m: values(m, "across"))} if meshes[0]["hole"]["across"] else {})}
    return out


def _last_settled(series: list) -> bool:
    last = series[-1]
    if last is None:
        return False
    values = last if isinstance(last, list) else [last]
    return all(v is None or abs(v) < SETTLED for v in values)


def settled_of(changes: dict[str, Any]) -> dict[str, bool]:
    """Per quantity group, whether the last refinement moved every value by less than SETTLED."""
    hole = changes.get("hole") or {}
    return {"reaction": _last_settled(changes["reaction"]),
            "gauge_strain": _last_settled(changes["gauge_strain"]),
            "plies": all(_last_settled(p["stress_12"]) for p in changes["plies"]),
            "peaks": all(_last_settled(p["s1"]) for p in changes["peaks"]),
            "fpf": all(_last_settled(s) for s in changes["fpf"].values()),
            "fpf_gauge": all(_last_settled(s) for s in changes["fpf_gauge"].values()),
            **{f"hole_{key}": _last_settled(series) for key, series in hole.items()}}


# why a model other than a gripped in-plane coupon has no study, as the page, the QA record and the plan's checks say it after "not studied, "
NOT_COVERED = "these values come from one mesh; the automatic mesh study refines gripped in-plane coupons only"


def not_studied(reason: str, factors: tuple[int, ...] = FACTORS, cap: int = CAP, units: str | None = None) -> dict[str, Any]:
    return {"studied": False, "reason": reason, "units": units, "factors": list(factors), "cap": cap, "settled_below": SETTLED, "meshes": [], "left_out": []}


def convergence_study(spec: CouponSpec, factors: tuple[float, ...] = FACTORS, cap: int = CAP) -> dict[str, Any]:
    """The study: one mesh per factor, the finest left out past `cap` elements, the changes between meshes and the settled flags.
    A coupon the study does not cover gets `studied: false` with the reason, never an error, so a run reports the rest. An open-hole
    coupon's O-grid steps down from its own mesh (HOLE_FACTORS, amendment 1): a coarser mesh the mesher cannot make is left out with its
    reason, and the study compares those that remain."""
    if spec.kind not in IN_PLANE_KINDS:
        return not_studied(NOT_COVERED, factors, cap, spec.units)
    hole = hole_grid(spec)
    if hole and tuple(factors) == FACTORS:
        factors = HOLE_FACTORS
    if len(factors) < 2 or list(factors) != sorted(set(factors)):
        raise ConvergenceError(f"the factors are two or more distinct {'numbers' if hole else 'whole numbers'} in rising order, not {list(factors)}")
    meshes: list[dict[str, Any]] = []
    left_out: list[dict[str, Any]] = []
    for factor in factors:
        label = mesh_label(factor, hole)
        try:
            spec_f = refined(spec, factor)
            nx, ny = mesh_counts(spec_f)
            count = element_estimate(spec_f)
        except ConvergenceError as exc:
            return not_studied(str(exc), factors, cap, spec.units)
        if count > cap:
            left_out.append({"factor": factor, "label": label, "elements": count, "reason": f"{count} elements is past the study's cap of {cap}"})
            continue
        started = time.perf_counter()
        try:
            model, deck, solution = solve(spec_f)
            values = mesh_values(spec_f, factor, model, deck, solution)
        except (ConvergenceError, SpecError, MeshError) as exc:
            if hole and factor < 1.0:  # a coarser mesh is evidence, not the answer: the study goes on without it
                left_out.append({"factor": factor, "label": label, "elements": count, "reason": f"the {label} could not be made: {exc}"})
                continue
            return not_studied(str(exc), factors, cap, spec.units)
        values["label"] = label
        values["nx"], values["ny"], values["solve_s"] = nx, ny, round(time.perf_counter() - started, 2)
        if hole:
            h = spec_f.mesh.hole
            values.update(hole_nodes=h.circumferential, rings=h.radial_layers, element_size=float(f"{from_si(spec_f.mesh.element_size, 'length', spec.units):.6g}"))
        meshes.append(values)
    if len(meshes) < 2:
        return {**not_studied("fewer than two meshes fit under the cap: nothing to compare", factors, cap, spec.units), "meshes": meshes, "left_out": left_out}
    changes = changes_of(meshes)
    return {"studied": True, "kernel": "membrane", "units": spec.units, "factors": list(factors), "cap": cap, "settled_below": SETTLED,
            "steps": "coarser" if hole else "finer", "meshes": meshes, "left_out": left_out, "changes": changes, "settled": settled_of(changes),
            "note": HOLE_NOTE if hole else NOTE}


def mesh_label(factor: float, hole: bool) -> str:
    """A mesh as the table heads its column: "2x" for a refinement; for an open-hole coupon, its own mesh or how much coarser."""
    if not hole:
        return f"{factor:g}x"
    return "own mesh" if factor == 1.0 else f"mesh coarser by {1 / factor:.3g}"


NOTE = ("the kernel on the coupon's mesh and on refinements that split every element along both axes; the validation quantities "
        "of ADR-0066 at the element nearest the centre probe, every ply's largest |sigma_1| over the mesh (the clamped edge), and the "
        "first-ply-failure factor over the mesh and over the gauge section; a change is the step from the previous mesh as a fraction "
        "of the value (of a triple's largest component)")
HOLE_NOTE = ("the kernel on the coupon's own mesh and on two coarser before it, each with about two thirds of the nodes around the hole and of "
             "its rings and elements 1.5 times larger, so the last step ends on the answer's own mesh; the validation quantities of ADR-0066 "
             "at the far-field probe, every ply's largest |sigma_1| over the mesh, the first-ply-failure factor, and the hole's own values as "
             "the answer reads them: the concentration factor, the tangential stress around a quarter of the edge every 15 degrees, and the "
             "stress along the load out across the width; a change is the step from the previous mesh as a fraction of the value (of a "
             "set's largest value)")
