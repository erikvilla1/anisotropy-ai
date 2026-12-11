"""A repair's hand calculation judged by its own checks, read before anything is said of it (the Repair agent's self-checks, ADR-0207).

The repair's page and the repair tools answer from the hand calculation (ADR-0130): the largest shear stress in the adhesive and the load
at its elastic limit. An engineer reads more before trusting those numbers or the repair: whether the load is past what an elastic
model follows, whether the bondline has a lightly loaded stretch, whether the patch is as stiff as what it replaces, whether its plies
are the plies removed, how steep the steps are, whether the bondline is thicker than its strength was likely measured at, and, for a
patch bonded on top, the peel the hand calculation does not give. This reads them into one standing, `anisotropy.repair-standing.v1`:

- `checks`: each check by its name, its verdict (`pass`, `warn` or `not run`) and what it says, in the file's units;
- `situations`: the words for the situations the repair is in, each the trigger of one of the Repair agent's skills
  (`api/specialists/repair/skills/`, whose `on` names them; a test holds every situation to a skill);
- `trusted`: false when a check warns that the hand calculation's own answer does not stand as an answer (`ANSWER_CHECKS`).

The checks, in the order they are said:

- `elastic`: the load stated against the load at the adhesive's elastic limit. Past it the adhesive yields and the elastic model's
  numbers are not the repair's: warns (`past-elastic-limit`). `not run` with no load or no shear strength (`no-load`,
  `no-adhesive-strength`).
- `elastic trough`: in the step where the shear is largest, its smallest shear stress over the largest. The model is linear, so the
  ratio is the same at any load, and at the elastic limit it is the trough over the adhesive's strength: Hart-Smith's rule (NASA
  CR-112236) asks for a stretch loaded to no more than a tenth of it, where the adhesive does not creep and a flaw does not matter. At or
  above `TROUGH_SHARE` it warns (`no-elastic-trough`). Across the whole lap the shear changes sign between steps, so only the governing
  step's own trough says anything.
- `stiffness balance`: the patch's stiffness along the load (E t, from its plies' A matrix) over what it stands in for: the plies it
  replaces in a flush repair, the laminate under a patch bonded on top. Outside `BALANCE_FLUSH` (flush) or `BALANCE_EXTERNAL` (on top)
  it warns (`stiffness-imbalance`): a stiffer patch draws load to its edge, a softer one leaves the load in the laminate around it.
- `patch plies`: a flush patch's angles against the angles of the plies it replaces, ply for ply from the deepest. Any that differ warn
  (`patch-plies-differ`): replacing ply for ply keeps the laminate's stiffness and its coupling.
- `step slope`: each ledge's length over the thickness its step cuts (the steps' slope as a scarf's ratio). Under `STEEPEST` it warns
  (`steep-steps`).
- `bondline`: the adhesive's thickness against `THICKEST`. Thicker warns (`thick-bondline`): an adhesive's stated shear strength is
  usually measured on a thin film, and a thick bondline holds voids; the hand calculation takes the strength as stated.
- `peel`: a patch bonded on top is pulled off at its edge as well as sheared; the hand calculation gives the shear alone. It warns
  (`peel-not-checked`) until the slice is solved, whose answer has the peel. `not run` (pass, not needed) for a flush repair, whose
  patch lies in the laminate's plane.

Nothing here computes a stress the hand calculation does not (ADR-0001): the ratios are of its own numbers or of the description's
stiffnesses. No load is called a strength.
"""

from __future__ import annotations

import math

import numpy as np

from .description import Repair
from .patch_lap import lap_steps, repair_lap, stretching_matrix
from .repair_file import UNIT_SYSTEMS

SCHEMA = "anisotropy.repair-standing.v1"
VERDICTS = ("pass", "warn", "not run")
POINTS = 41  # points along each step where the shear is read for its trough
TROUGH_SHARE = 0.1  # Hart-Smith: a stretch of the bondline loaded to no more than a tenth of the adhesive's strength
BALANCE_FLUSH = (0.8, 1.25)  # patch E t over the plies it replaces: within a fifth either way (rule of thumb)
BALANCE_EXTERNAL = (0.8, 1.5)  # patch E t over the laminate under it: a patch on top is usually made somewhat stiffer (rule of thumb)
STEEPEST = 20.0  # a ledge at least 20 times as long as the thickness its step cuts (a 1:20 scarf; repair manuals ask 1:20 to 1:50)
THICKEST = 0.25e-3  # m: the thickest bondline we offer (the founder, 2026-12-01); a stated thicker one is not wrong, only judged
ANSWER_CHECKS = ("elastic",)  # a warning here means the hand calculation's own numbers do not stand as the answer
SITUATIONS = ("past-elastic-limit", "no-load", "no-adhesive-strength", "no-elastic-trough", "stiffness-imbalance", "patch-plies-differ",
              "steep-steps", "thick-bondline", "peel-not-checked")


def _shown(value: float) -> str:
    return f"{value:.4g}"


def _stiffness(material, angles: tuple[float, ...]) -> float:
    """E t along the load of a stack of plies (N/m): 1 / a11 of its A matrix."""
    return 1.0 / float(np.linalg.inv(stretching_matrix(material, angles))[0, 0])


def _replaced(repair: Repair) -> tuple[float, ...]:
    """The angles of the laminate's plies a flush patch replaces, lowest first (the description's own rule: above the pocket's resin)."""
    removed = repair.parent_angles[len(repair.parent_angles) - repair.plies_removed:]
    return removed[repair.plies_per_step:] if repair.pocket is not None else removed


def repair_standing(repair: Repair, units: str, load_n_per_m: float | None = None, *, slice_solved: bool = False) -> dict:
    """The repair's standing (`anisotropy.repair-standing.v1`): its checks in order, the situations they found and whether the hand
    calculation's answer stands. `slice_solved` says the slice has been solved, whose answer holds the peel."""
    system = UNIT_SYSTEMS[units]
    length, stress, force = system["length"], system["stress"], system["N"]
    checks: list[dict] = []
    situations: list[str] = []

    def check(name: str, verdict: str, says: str, situation: str | None = None) -> None:
        checks.append({"name": name, "verdict": verdict, "says": says})
        if situation is not None and situation not in situations:
            situations.append(situation)

    strength = repair.adhesive.shear_strength_pa
    loaded = load_n_per_m is not None and load_n_per_m != 0
    lap = repair_lap(repair, load_n_per_m) if loaded else None
    names = lap_steps(repair)[1]

    # elastic: the load against the adhesive's elastic limit
    if not loaded:
        check("elastic", "not run", "The repair states no load, so nothing of the bondline is worked out yet.", "no-load")
    elif strength is None:
        check("elastic", "not run", "The adhesive states no shear strength, so there is no elastic limit to hold the load to.", "no-adhesive-strength")
    else:
        peak = abs(lap.peak_shear[0])
        limit = abs(load_n_per_m) * strength / peak
        if abs(load_n_per_m) > limit:
            check("elastic", "warn", f"The load, {_shown(abs(load_n_per_m) / force[0])} {force[1]}, is past the adhesive's elastic limit at "
                                     f"{_shown(limit / force[0])} {force[1]}: there the adhesive yields, and the hand calculation's stresses are "
                                     "an elastic model's, not the repair's.", "past-elastic-limit")
        else:
            check("elastic", "pass", f"The load, {_shown(abs(load_n_per_m) / force[0])} {force[1]}, is within the adhesive's elastic limit at "
                                     f"{_shown(limit / force[0])} {force[1]}.")

    # elastic trough: the least shear along the lap over the largest (the same at any load: the model is linear)
    if lap is None:
        check("elastic trough", "not run", "Needs a load to work the bondline's shear along the lap.")
    else:
        _, shear, _ = lap.distribution(POINTS)
        sizes = np.abs(shear).reshape(len(lap.steps), POINTS)
        step = lap.peak_shear[1]
        share = float(sizes[step].min() / sizes.max()) if sizes.max() > 0 else 0.0
        name = names[step]
        if share >= TROUGH_SHARE:
            check("elastic trough", "warn", f"In the step where the shear is largest ({name.lower()}), it never falls below {share * 100:.0f} % of "
                                            f"its largest, so no stretch of that bondline is lightly loaded (a tenth or less is asked): the "
                                            "adhesive can creep along all of it and a flaw anywhere in it matters.", "no-elastic-trough")
        else:
            check("elastic trough", "pass", f"In the step where the shear is largest ({name.lower()}), it falls to {share * 100:.0f} % of its largest: "
                                            "that bondline has a lightly loaded stretch.")

    # stiffness balance: the patch against what it stands in for
    patch = _stiffness(repair.patch_material, tuple(repair.patch_angles))
    if repair.external:
        base, band, what = _stiffness(repair.parent_material, tuple(repair.parent_angles)), BALANCE_EXTERNAL, "the laminate under it"
    else:
        base, band, what = _stiffness(repair.parent_material, _replaced(repair)), BALANCE_FLUSH, "the plies it replaces"
    ratio = patch / base
    words = f"The patch is {ratio:.2f} times as stiff along the load as {what}"
    if band[0] <= ratio <= band[1]:
        check("stiffness balance", "pass", f"{words}, within {band[0]:g} to {band[1]:g}.")
    else:
        way = "stiffer: it draws load to its edge" if ratio > band[1] else "softer: the load stays in the laminate around it"
        check("stiffness balance", "warn", f"{words}, outside {band[0]:g} to {band[1]:g}; it is {way}.", "stiffness-imbalance")

    # patch plies: ply for ply, a flush patch's angles against the plies it replaces
    if repair.external:
        check("patch plies", "not run", "A patch bonded on top replaces no plies.")
    else:
        replaced = _replaced(repair)
        differ = [n for n, (a, b) in enumerate(zip(repair.patch_angles, replaced), 1) if not math.isclose(a, b, abs_tol=1e-9)]
        same_material = repair.patch_material is repair.parent_material
        if differ:
            listed = ", ".join(f"ply {n} ({repair.patch_angles[n - 1]:g} for {replaced[n - 1]:g})" for n in differ)
            check("patch plies", "warn", f"The patch's plies, from the deepest, differ from the plies they replace at {listed} (degrees).",
                  "patch-plies-differ")
        else:
            check("patch plies", "pass", "The patch's plies are the angles of the plies they replace, ply for ply"
                                         + ("." if same_material else ", in a material of their own."))

    # step slope: each ledge over the thickness its step cuts
    cut = repair.plies_per_step * repair.parent_material.ply_thickness_m
    ledges = list(repair.ledge_lengths_m)
    if not ledges:
        check("step slope", "not run", "The repair has no ledge between steps.")
    else:
        slope = min(ledges) / cut
        if slope < STEEPEST:
            check("step slope", "warn", f"The shortest ledge, {_shown(min(ledges) / length[0])} {length[1]}, is {slope:.0f} times the "
                                        f"{_shown(cut / length[0])} {length[1]} its step cuts: steeper than 1:{STEEPEST:g}.", "steep-steps")
        else:
            check("step slope", "pass", f"The shortest ledge is {slope:.0f} times the thickness its step cuts, 1:{STEEPEST:g} or gentler.")

    # bondline: thicker than we offer
    t = repair.adhesive.thickness_m
    if t > THICKEST * (1 + 1e-9):
        check("bondline", "warn", f"The bondline is {_shown(t / length[0])} {length[1]} thick, past the {_shown(THICKEST / length[0])} "
                                  f"{length[1]} a film adhesive's stated strength is usually measured near; the hand calculation takes the "
                                  "strength as stated.", "thick-bondline")
    else:
        check("bondline", "pass", f"The bondline is {_shown(t / length[0])} {length[1]} thick.")

    # peel: a patch bonded on top is pulled off at its edge, which the hand calculation does not give
    if not repair.external:
        check("peel", "not run", "A flush patch lies in the laminate's plane; the solved slice gives its peel all the same.")
    elif slice_solved:
        check("peel", "pass", "The slice is solved: its answer holds the peel stress at the patch's edge.")
    else:
        check("peel", "warn", "A patch bonded on top is pulled off at its edge as well as sheared, and the hand calculation gives the shear "
                              "alone: the solved slice gives the peel.", "peel-not-checked")

    trusted = not any(c["verdict"] == "warn" and c["name"] in ANSWER_CHECKS for c in checks)
    return {"schema": SCHEMA, "units": {"length": length[1], "force": force[1], "stress": stress[1]}, "checks": checks,
            "situations": situations, "trusted": trusted}
