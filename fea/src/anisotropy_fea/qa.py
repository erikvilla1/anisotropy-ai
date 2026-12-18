"""The quality checks of one coupon run, as the rows of its QA record, and the run's verdict (ADR-0137).

A check is one row: its layer (data, physics, fea, output, software), its id and the version of its rule, its verdict (pass, warn,
block), its label and message in the words a customer reads, the values it measured, and the decision record or clause behind it.
The run's verdict follows from its rows alone: "blocked" when a check blocks, "needs engineer" when one warns, "ready" when every
check passes, "unchecked" when there are none.

This first step writes the checks a run already makes into the record, and changes no run: the setup checklist (ADR-0051), the second
solver's comparison (ADR-0030), the mesh study (ADR-0068) and, for an open-hole coupon, the study of the rows round its hole (ADR-0030
amendment 13). A run reaches its result only past the setup check, so of these only a
setup item can block, and a run it blocks is refused before its result; the comparison and the study warn. Every number here is read
from what the run computed; nothing is computed again.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from .case_pages import reaction_row, record_rows
from .explain import SPREAD_FROM, number, off_by, printed, spread_sentence
from .report import differing, differing_words

LAYERS = ("data", "physics", "fea", "output", "software")
VERDICTS = ("pass", "warn", "block")
RUN_VERDICTS = ("blocked", "needs engineer", "ready", "unchecked")
VERSION = 1  # the rules' version: a check whose rule changes raises it, so an old row says which rule judged it

SETUP_STATE = {"pass": "pass", "warn": "warn", "pending": "warn", "fail": "block", "missing": "block"}  # checks.STATES to a verdict
SETUP = {  # the checklist's items (checks.ITEMS) as checks: layer, id, the record or clause behind it
    "identity": ("data", "DATA-IDENTITY", "ADR-0051"),
    "units": ("data", "DATA-UNITS", "ADR-0002"),
    "geometry": ("data", "DATA-GEOMETRY", "ADR-0003"),
    "standard": ("data", "DATA-STANDARD", "ADR-0072"),
    "material": ("data", "DATA-MATERIAL", "ADR-0003"),
    "laminate": ("data", "DATA-LAMINATE", "ADR-0003"),
    "constraints": ("physics", "PHYS-SUPPORTS", "ADR-0051"),
    "load": ("data", "DATA-LOAD", "ADR-0003"),
    "mesh": ("fea", "FEA-MESH-QUALITY", "ADR-0051"),
    "criterion": ("data", "DATA-CRITERION", "ADR-0051"),
    "probes": ("data", "DATA-PROBES", "ADR-0051"),
    "solver": ("software", "SW-SOLVER-READY", "ADR-0030"),
    "document": ("output", "OUT-REPORT-READY", "ADR-0064"),
}
SECOND_SOLVER = ("fea", "FEA-SECOND-SOLVER", "ADR-0030")
MESH_STUDY = ("fea", "FEA-MESH-CONVERGED", "ADR-0068")
HOLE_STUDY = ("fea", "FEA-HOLE-SETTLED", "ADR-0030")  # amendment 13: the rows round an open-hole coupon's hole, refined until the answer settles
HOLE_WATCH = ("fea", "FEA-HOLE-WATCH", "ADR-0030")  # amendment 13: the estimate from three meshes against the step a fourth made
BEND_STUDY = ("fea", "FEA-BEND-SETTLED", "ADR-0030")  # amendment 16: a bending coupon's mesh, refined until its answer and its bend settle
BEND_WATCH = ("fea", "FEA-BEND-WATCH", "ADR-0030")  # amendment 16: the same estimate against a fourth mesh, on a bending coupon
PLATE_STUDY = ("fea", "FEA-PLATE-SETTLED", "ADR-0030")  # amendment 17: a plate's mesh, refined until its answer and its deflection settle
PLATE_WATCH = ("fea", "FEA-PLATE-WATCH", "ADR-0030")  # amendment 17: the same estimate against a fourth mesh, on a plate
SHELL_THICKNESS = ("physics", "PHYS-SHELL-THICKNESS", "ADR-0053 amendment 5")
MESH_WORDS = {"reaction": "the reaction", "gauge_strain": "the strain in the gauge section", "plies": "the plies' shear stress",
              "peaks": "the peak fibre stresses", "fpf": "the first-ply failure load", "fpf_gauge": "the first-ply failure load in the gauge section",
              # an open-hole coupon's own values (ADR-0068 amendment 1)
              "hole_kt": "the stress concentration factor at the hole", "hole_edge": "the stress around the hole's edge",
              "hole_across": "the stress across the width beside the hole"}


class QAError(ValueError):
    """A check that cannot be written as asked."""


def check(layer: str, check_id: str, verdict: str, label: str, message: str, evidence: dict[str, Any] | None = None, basis: str = "") -> dict[str, Any]:
    """One row of the QA record, refused when its layer or verdict is not one of the record's."""
    if layer not in LAYERS:
        raise QAError(f"a check's layer is one of {', '.join(LAYERS)}, not {layer!r}")
    if verdict not in VERDICTS:
        raise QAError(f"a check's verdict is one of {', '.join(VERDICTS)}, not {verdict!r}")
    return {"layer": layer, "check": check_id, "version": VERSION, "verdict": verdict, "label": _text(label), "message": _text(message),
            "evidence": _finite(evidence or {}), "basis": basis}


TEXT_LIMIT = 4000  # the longest label or message the QA record keeps (api/src/anisotropy_api/records.py, qa_rows)


def _text(words: str) -> str:
    """A label or message the record keeps whole: cut at its limit, never refused for its length."""
    words = str(words)
    return words if len(words) <= TEXT_LIMIT else words[:TEXT_LIMIT - 1] + "…"


def _finite(value: Any) -> Any:
    """Evidence the record keeps: a number that is not finite becomes null, which JSON and the database both hold, wherever it sits."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): _finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    return value


def setup_checks(checklist: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The setup checklist's items as checks; one warning when the run had none (a run started by a coupon's name)."""
    if checklist is None:
        return [check("data", "DATA-SETUP", "warn", "Setup check", "This run started from a stored coupon, so its setup was not checked again.",
                      {}, "ADR-0051")]
    out = []
    for item in checklist.get("items", []):
        state = item.get("state")
        if state not in SETUP_STATE:
            raise QAError(f"the setup item {item.get('id')!r} has the state {state!r}")
        layer, check_id, basis = SETUP.get(item["id"], ("data", "DATA-" + str(item["id"]).upper(), "ADR-0051"))
        out.append(check(layer, check_id, SETUP_STATE[state], item.get("label", item["id"]), item.get("message", ""),
                         {"state": state, "rows": list(item.get("rows", []))}, basis))
    return out


def second_solver_check(record: Path | None, not_run: str | None = None, hole: dict[str, Any] | None = None,
                        bend: dict[str, Any] | None = None, plate: dict[str, Any] | None = None) -> dict[str, Any]:
    """Whether every value compared with the second solver agrees within the record's tolerance: pass, or warn with how many do not.
    `not_run`, why the second solver did not finish: a warning that says so, whatever record is on disk (ADR-0064 amendment 4). `hole`, the
    study of an open-hole coupon's rows (ADR-0030 amendment 13): where the answer is on finer rows than the first, the check says that
    the second solver compared the first mesh, which shows that the two solve one model alike, not that the answer's mesh is fine enough;
    `bend`, the study of a bending coupon's mesh (amendment 16), and `plate`, a plate's (amendment 17), the same."""
    checked = second_solver_words(record, not_run)
    studied = next((s for s in (bend, plate) if s and s.get("applies") and s["first"]["elements"] != s["mesh"]["elements"]), None)
    if studied is not None:  # a bending coupon's study (amendment 16) or a plate's (amendment 17)
        first, answer = studied["first"], studied["mesh"]
        words = (f" It compared the first mesh ({first['elements']} elements), not the finer one the answer is on ({answer['elements']} "
                 "elements); the study of the mesh judges that one.")
        return {**checked, "message": checked["message"] + words,
                "evidence": {**checked["evidence"], "mesh": {"compared": {"elements": first["elements"]}, "answer": {"elements": answer["elements"]}}}}
    first, rows = first_and_answer_rows(hole)
    if first is None or (first["nodes"], first["rings"]) == (rows["nodes"], rows["rings"]):
        return checked
    words = (f" It compared the first mesh round the hole ({first['nodes']} nodes, {first['rings']} rings), not the finer one the answer is on "
             f"({rows['nodes']} nodes, {rows['rings']} rings); the study of the hole's rows judges that mesh.")
    return {**checked, "message": checked["message"] + words,
            "evidence": {**checked["evidence"], "mesh": {"compared": {"nodes": first["nodes"], "rings": first["rings"]},
                                                         "answer": {"nodes": rows["nodes"], "rings": rows["rings"]}}}}


def first_and_answer_rows(hole: dict[str, Any] | None) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    if not hole or not hole.get("applies") or not hole.get("solves"):
        return None, {}
    return hole["solves"][0], hole["rows"]


def second_solver_words(record: Path | None, not_run: str | None = None) -> dict[str, Any]:
    layer, check_id, basis = SECOND_SOLVER
    label = "Second solver agrees"
    if not_run is not None:
        return check(layer, check_id, "warn", label, f"The second solver's check was not run: {not_run}. This result is not cross-checked; "
                     "an engineer should look at it before it is used.", {"run": False, "why": not_run}, "ADR-0064")
    if record is None or not record.is_file():
        return check(layer, check_id, "warn", label, "The second solver's comparison was not written, so this result is not cross-checked.", {}, basis)
    _, rows, data = record_rows(record)
    expected = data["expected"]
    agree, compared = sum(row.agrees for row in rows), len(rows)
    evidence: dict[str, Any] = {"agree": agree, "compared": compared, "tolerance": expected["tolerance"], "floor": expected.get("floor", 0.0)}
    reaction = reaction_row(rows)
    if reaction is not None and reaction[0].reference != 0:
        row, sign = reaction
        evidence["reaction"] = {"ours": sign * row.kernel, "second_solver": sign * row.reference,  # in the load's sense, as the tables print it
                                "difference": sign * (row.kernel - row.reference) / abs(row.reference)}
    percent = f"{100 * expected['tolerance']:g} %"
    if compared and agree == compared:
        return check(layer, check_id, "pass", label, f"All {compared} compared values agree with the second solver within {percent}.", evidence, basis)
    # the values that differ, named with their size, so an engineer judges them in one line (the B02 benchmark: a 7 microstrain shear
    # beside 7280 along the coupon read only as "treat this result with care")
    evidence["differs"] = [{"quantity": d.quantity, "where": d.name, "values": d.count, "plies": list(d.plies), "ours": d.worst.kernel,
                            "second_solver": d.worst.reference, "of_largest": d.of_largest} for d in differing(rows)]
    return check(layer, check_id, "warn", label, f"{agree} of {compared} compared values agree with the second solver within {percent}. "
                 f"{differing_words(rows, data['units'])} An engineer should look at them before this result is used.", evidence, basis)


def mesh_check(study: dict[str, Any] | None, bend: dict[str, Any] | None = None, plate: dict[str, Any] | None = None) -> dict[str, Any]:
    """Whether the answer settles as the mesh is refined: pass when every quantity the study follows moved by less than its limit on the
    last refinement, warn otherwise or when there was no study. A bending coupon, which the table of quantities does not refine, is judged
    by its run's study of the mesh (`bend`, ADR-0030 amendment 16): pass when its answer and its bend settled, warn when they did not; a
    plate by its own (`plate`, amendment 17), where the table did not run, the same."""
    layer, check_id, basis = MESH_STUDY
    label = "Mesh converged"
    if plate and plate.get("applies") and (study is None or not study.get("studied")):
        settled = bool(plate["settled"])
        return check(layer, check_id, "pass" if settled else "warn", label,
                     "The run refined this plate's mesh until its answer and its largest deflection " + ("settled" if settled else "reached the "
                     "element limit without settling") + "; the row of that study says how far.", {"studied": False, "plate_study": True,
                                                                                                   "settled": settled}, "ADR-0030")
    if bend and bend.get("applies") and (study is None or not study.get("studied")):
        settled = bool(bend["settled"])
        return check(layer, check_id, "pass" if settled else "warn", label,
                     "The run refined this bending coupon's mesh until its answer and its bend " + ("settled" if settled else "reached the element "
                     "limit without settling") + "; the row of that study says how far.", {"studied": False, "bend_study": True, "settled": settled},
                     "ADR-0030")
    if study is None:
        return check(layer, check_id, "warn", label, "The mesh study did not run, so the answer's dependence on the mesh is unknown.", {}, basis)
    if not study.get("studied"):
        return check(layer, check_id, "warn", label, f"The mesh was not studied: {study.get('reason', 'no reason given')}.",
                     {"studied": False}, basis)
    settled = {key: bool(value) for key, value in study.get("settled", {}).items()}
    limit = study.get("settled_below")
    evidence = {"studied": True, "settled": settled, "settled_below": limit}
    within = f"{100 * limit:g} %" if isinstance(limit, (int, float)) and math.isfinite(limit) else "its limit"
    moving = [MESH_WORDS.get(key, key.replace("_", " ")) for key, ok in settled.items() if not ok]
    if settled and not moving:
        return check(layer, check_id, "pass", label, f"Every quantity followed changed by less than {within} on the last refinement.", evidence, basis)
    if not settled:
        return check(layer, check_id, "warn", label, "The mesh study gave no quantities to compare.", evidence, basis)
    return check(layer, check_id, "warn", label, "Still changing by more than " + within + " on the last refinement: " + ", ".join(moving) + ".",
                 evidence, basis)


def hole_check(hole: dict[str, Any] | None) -> dict[str, Any] | None:
    """Whether the answer settled as the rows round an open-hole coupon's hole were refined (ADR-0030 amendment 13), or with no criterion
    the peak stress at the hole (amendment 14): pass when it did, warn when it did not within the element limit. None for a run with no
    such study."""
    if not hole or not hole.get("applies"):
        return None
    layer, check_id, basis = HOLE_STUDY
    solves, rows, found = hole["solves"], hole["rows"], hole.get("estimate") or {}
    left = found.get("left")
    on = hole.get("on", "factor")
    what = "the peak stress at the hole" if on == "peak" else "the answer"
    evidence = {"on": on, "settled": bool(hole["settled"]), "left": left, "mark": hole["mark"], "at_the_limit": bool(hole["at_the_limit"]),
                "most": hole["most"], "meshes": len(solves), "rows": {"nodes": rows["nodes"], "rings": rows["rings"], "elements": rows["elements"]},
                "series": [{"nodes": e["nodes"], "rings": e["rings"], "elements": e["elements"], "factor": e["factor"]} for e in hole["series"]]}
    meshes = f"{len(solves)} meshes, from {solves[0]['nodes']} to {rows['nodes']} nodes round the hole"
    checks = hole.get("ring_checks") or []
    if checks:  # the ring checked on the settled rows (ADR-0030 amendment 15)
        evidence["ring"] = {**hole["ring"], "checks": [{key: c.get(key) for key in ("ring", "wider", "move", "held")} for c in checks]}
        last = checks[-1]
        widened = f" Its refined ring was widened from {hole['ring']['built']:g} to {hole['ring']['used']:g} hole radii." if hole["ring"]["used"] != hole["ring"]["built"] else ""
        if last.get("held") is None:
            return check(layer, check_id, "warn", "Mesh round the hole settled", f"The mesh round the hole was refined until {what} settled, {meshes}, "
                         f"but a refined ring of {last['wider']:g} hole radii, to check it, would pass the element limit ({hole['most']:,} elements).{widened} "
                         "An engineer should look at it before it is used.", evidence, basis)
        if not last["held"]:
            return check(layer, check_id, "warn", "Mesh round the hole settled", f"The mesh round the hole was refined until {what} settled, {meshes}, "
                         f"but a refined ring of {last['wider']:g} hole radii, not {last['ring']:g}, still moved it {100 * abs(last['move']):.2g} %, past "
                         f"{100 * hole['mark']:g} %.{widened} An engineer should look at it before it is used.", evidence, basis)
        ring = (f" A refined ring of {last['wider']:g} hole radii, not {last['ring']:g}, moved it {100 * abs(last['move']):.2g} %." if last.get("wider")
                else " Its refined ring reaches the plate's sides, so no wider ring could check it.")
    else:
        widened = ring = ""
    if hole["settled"]:
        return check(layer, check_id, "pass", "Mesh round the hole settled", f"The mesh round the hole was refined until {what} settled: {meshes}, "
                     f"the error left estimated at {100 * left:.2g} %, under {100 * hole['mark']:g} %.{widened}{ring}", evidence, basis)
    return check(layer, check_id, "warn", "Mesh round the hole settled", f"The mesh round the hole was refined to the finest the element limit "
                 f"allows ({hole['most']:,} elements), {meshes}, and {what} did not settle within {100 * hole['mark']:g} %. "
                 "An engineer should look at it before it is used.", evidence, basis)


def watch_check(hole: dict[str, Any] | None) -> dict[str, Any] | None:
    """The settle rule watched on this run (ADR-0030 amendment 13): where the series refined from the rows as built had four meshes or
    more, each estimate three meshes in a row made of the error left in the third, against the step the next mesh made. Pass when every
    estimate covered its step; warn when one fell under it, since the rule's factor of safety stands on the amendment's cases and is
    checked on each laminate it is used on. None for a run with fewer than four meshes in that series."""
    if not hole or not hole.get("applies") or not hole.get("watch"):
        return None
    layer, check_id, basis = HOLE_WATCH
    windows = hole["watch"]
    # the windows by the nodes round the hole of each mesh, so the evidence stays a check's few values however long the series
    evidence = {"windows": [{"nodes": [m["nodes"] for m in w["meshes"]] + [w["next"]["nodes"]], "estimate": w["estimate"], "step": w["step"],
                             "one_way": w["one_way"], "covered": w["covered"]} for w in windows],
                "safety": hole.get("safety"), "covered": all(w["covered"] is not False for w in windows)}
    made = [w for w in windows if w["estimate"] is not None]
    pairs = "; ".join(f"{100 * w['estimate']:.2g} % against {100 * w['step']:.2g} % (from {w['meshes'][0]['nodes']} nodes round the hole)" for w in made)
    if not made:
        return check(layer, check_id, "pass", "Mesh estimate against a further mesh", "The study refined the mesh round the hole "
                     f"{len(windows) + 3} times from the rows as built, but no three meshes in a row moved one way, so none made an estimate "
                     "to compare with the next.", evidence, basis)
    if evidence["covered"]:
        return check(layer, check_id, "pass", "Mesh estimate against a further mesh", "Each estimate three meshes in a row made of the "
                     f"error left covered the step the next mesh made: {pairs}.", evidence, basis)
    return check(layer, check_id, "warn", "Mesh estimate against a further mesh", "An estimate three meshes in a row made of the error "
                 f"left fell under the step the next mesh made: {pairs}. The rule's factor of safety fell short on this laminate; an "
                 "engineer should look at the answer before it is used.", evidence, basis)


def bend_check(bend: dict[str, Any] | None) -> dict[str, Any] | None:
    """Whether a bending coupon's answer and its bend settled as its mesh was refined (ADR-0030 amendment 16): pass when both did, warn
    when they did not within the element limit. None for a run with no such study."""
    if not bend or not bend.get("applies"):
        return None
    layer, check_id, basis = BEND_STUDY
    solves, mesh = bend["solves"], bend["mesh"]
    left = bend.get("left")
    what = "the largest sigma_1 on the loading nose's line" if bend.get("on") == "peak" else "the answer"
    how = "the force the loading nose carries" if bend.get("bend") == "force" else "the deflection under the loading nose"
    evidence = {"on": bend.get("on"), "bend": bend.get("bend"), "settled": bool(bend["settled"]), "left": left, "mark": bend["mark"],
                "at_the_limit": bool(bend["at_the_limit"]), "most": bend["most"], "meshes": len(solves),
                "mesh": {"nx": mesh["nx"], "y_seeds": mesh["y_seeds"], "elements": mesh["elements"]},
                "series": [{"elements": e["elements"], "factor": e["factor"], "bend": e["bend_value"]} for e in bend["series"]]}
    meshes = f"{len(solves)} meshes, from {solves[0]['elements']} to {mesh['elements']} elements"
    if bend["settled"]:
        return check(layer, check_id, "pass", "Mesh of the strip settled", f"The mesh was refined until {what} and {how} settled: {meshes}, "
                     f"the error left estimated at {100 * left:.2g} %, under {100 * bend['mark']:g} %.", evidence, basis)
    return check(layer, check_id, "warn", "Mesh of the strip settled", f"The mesh was refined to the finest the element limit allows "
                 f"({bend['most']:,} elements), {meshes}, and {what} and {how} did not both settle within {100 * bend['mark']:g} %. "
                 "An engineer should look at it before it is used.", evidence, basis)


def plate_check(plate: dict[str, Any] | None) -> dict[str, Any] | None:
    """Whether a plate's answer and its largest deflection settled as its mesh was refined (ADR-0030 amendment 17): pass when both did,
    warn when they did not within the element limit, and say so where the answer grows at a corner of the supports, whose stress has no
    finite value in the plate model (ADR-0108 amendment 8). None for a run with no such study."""
    if not plate or not plate.get("applies"):
        return None
    layer, check_id, basis = PLATE_STUDY
    solves, mesh = plate["solves"], plate["mesh"]
    left = plate.get("left")
    what = "the largest sigma_1 over the plate" if plate.get("on") == "peak" else "the answer"
    evidence = {"on": plate.get("on"), "settled": bool(plate["settled"]), "corner": bool(plate.get("corner")), "where": plate.get("where"),
                "left": left, "mark": plate["mark"], "at_the_limit": bool(plate["at_the_limit"]), "most": plate["most"], "meshes": len(solves),
                "mesh": {"nx": mesh["nx"], "ny": mesh["ny"], "elements": mesh["elements"]},
                "series": [{"elements": e["elements"], "factor": e["factor"], "deflection": e["deflection"]} for e in plate["series"]]}
    meshes = f"{len(solves)} meshes, from {solves[0]['elements']} to {mesh['elements']} elements"
    label = "Mesh of the plate settled"
    if plate["settled"]:
        return check(layer, check_id, "pass", label, f"The mesh was refined until {what} and the largest deflection settled: {meshes}, the "
                     f"error left estimated at {100 * left:.2g} %, under {100 * plate['mark']:g} %.", evidence, basis)
    if plate.get("corner"):
        return check(layer, check_id, "warn", label, f"The mesh was refined to the finest the element limit allows ({plate['most']:,} elements), "
                     f"{meshes}: {what} keeps moving at a corner of the supports, where the plate model's stress has no finite value, so it is "
                     "not known from this model. An engineer should judge that corner from what its real support does.", evidence, basis)
    return check(layer, check_id, "warn", label, f"The mesh was refined to the finest the element limit allows ({plate['most']:,} elements), "
                 f"{meshes}, and {what} and the largest deflection did not both settle within {100 * plate['mark']:g} %. An engineer should "
                 "look at it before it is used.", evidence, basis)


def plate_watch_check(plate: dict[str, Any] | None) -> dict[str, Any] | None:
    """The settle rule watched on a plate's run (ADR-0030 amendment 17), as on a bending coupon's (`bend_watch_check`)."""
    return bend_watch_check(plate, PLATE_WATCH, "plate's")


def bend_watch_check(bend: dict[str, Any] | None, row: tuple[str, str, str] = BEND_WATCH, whose: str = "strip's") -> dict[str, Any] | None:
    """The settle rule watched on a bending coupon's run (ADR-0030 amendment 16), as on an open-hole coupon's (`watch_check`): each estimate
    three meshes in a row made of the error left in the third, of the answer and of the bend, against the step the next mesh made. None
    for a run with fewer than four meshes in the series refined from the mesh as built."""
    if not bend or not bend.get("applies") or not bend.get("watch"):
        return None
    layer, check_id, basis = row
    windows = bend["watch"]
    evidence = {"windows": [{"quantity": w["quantity"], "elements": [*w["meshes"], w["next"]], "estimate": w["estimate"], "step": w["step"],
                             "one_way": w["one_way"], "covered": w["covered"]} for w in windows],
                "covered": all(w["covered"] is not False for w in windows)}
    made = [w for w in windows if w["estimate"] is not None]
    pairs = "; ".join(f"{w['quantity']}: {100 * w['estimate']:.2g} % against {100 * w['step']:.2g} % (from {w['meshes'][0]} elements)" for w in made)
    if not made:
        return check(layer, check_id, "pass", "Mesh estimate against a further mesh", f"The study refined the {whose} mesh {len(windows) // 2 + 3} "
                     "times from the mesh as built, but no three meshes in a row moved one way, so none made an estimate to compare with the "
                     "next.", evidence, basis)
    if evidence["covered"]:
        return check(layer, check_id, "pass", "Mesh estimate against a further mesh", "Each estimate three meshes in a row made of the "
                     f"error left covered the step the next mesh made: {pairs}.", evidence, basis)
    return check(layer, check_id, "warn", "Mesh estimate against a further mesh", "An estimate three meshes in a row made of the error "
                 f"left fell under the step the next mesh made: {pairs}. The rule's factor of safety fell short on this laminate; an "
                 "engineer should look at the answer before it is used.", evidence, basis)


def share_words(share: float) -> str:
    """A share as the checks and the explanation say it, by the site's one number rule: in percent below one ("18.72 %", "5 %"), else as
    a multiple ("2.456 times")."""
    return f"{number(share)} times" if share >= 1.0 else f"{number(100 * share)} %"


def shell_thickness_check(thickness: dict[str, Any] | None) -> dict[str, Any] | None:
    """Whether the laminate is thin enough for the shell's first-order theory (ADR-0053 amendment 5), from the share of the energy its
    result stores in transverse shear against bending (`fields.summary["shell_thickness"]`): pass below the limit, warn above it.
    None for a result that is not a shell's, or a shell that barely bends: no row."""
    if not thickness:
        return None
    layer, check_id, basis = SHELL_THICKNESS
    label = "Thin enough for a shell"
    share, limit = float(thickness["shear_share"]), float(thickness["limit"])
    evidence = {"shear_share": share, "limit": limit} | ({"direction_spread": float(thickness["direction_spread"])}
                                                          if thickness.get("direction_spread") is not None else {})
    said = f"The shear through the laminate's thickness stores {share_words(share)} as much energy as its bending"
    if share <= limit:
        return check(layer, check_id, "pass", label, f"{said}, below {share_words(limit)}.", evidence, basis)
    return check(layer, check_id, "warn", label, f"{said}, above {share_words(limit)}: the laminate is thick for a shell, which keeps each "
                 f"ply's in-plane stress straight through its thickness, so its stresses can be off by {off_by(share)}. The second solver "
                 "is a shell model too, so where the two differ neither is the three-dimensional answer; a model with each ply as a solid "
                 "is the check." + spread_words(thickness), evidence, basis)


def spread_words(thickness: dict[str, Any]) -> str:
    """The thick laminate's shear flexibility that one shear stiffness cannot follow, after a space, or nothing below `SPREAD_FROM`."""
    spread = thickness.get("direction_spread")
    return "" if spread is None or float(spread) < SPREAD_FROM else " " + spread_sentence(printed(100.0 * float(spread)))


def run_checks(checklist: dict[str, Any] | None, record: Path | None, study: dict[str, Any] | None,
               not_run: str | None = None, thickness: dict[str, Any] | None = None, hole: dict[str, Any] | None = None,
               bend: dict[str, Any] | None = None, plate: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Every check of a run that reached its result, in the record's order: the setup, the second solver (`not_run`, why it did not
    finish), the mesh, for an open-hole coupon the rows round its hole (`hole`, its study) and the study's rule watched, for a bending
    coupon its mesh (`bend`, its study) and the rule watched, for a plate its mesh (`plate`, its study) and the rule watched, and a
    shell's thickness (`thickness`, the fields' `shell_thickness`; no row without one)."""
    found = [c for c in (hole_check(hole), watch_check(hole), bend_check(bend), bend_watch_check(bend), plate_check(plate), plate_watch_check(plate),
                         shell_thickness_check(thickness)) if c is not None]
    return [*setup_checks(checklist), second_solver_check(record, not_run, hole, bend, plate), mesh_check(study, bend, plate), *found]


def run_verdict(checks: list[dict[str, Any]]) -> str:
    """The run's verdict from its checks alone."""
    verdicts = {c["verdict"] for c in checks}
    if not checks:
        return "unchecked"
    if "block" in verdicts:
        return "blocked"
    if "warn" in verdicts:
        return "needs engineer"
    return "ready"


def qa_record(checks: list[dict[str, Any]]) -> dict[str, Any]:
    """The run's QA file: its checks, their counts and its verdict."""
    counts = {verdict: sum(c["verdict"] == verdict for c in checks) for verdict in VERDICTS}
    return {"version": VERSION, "verdict": run_verdict(checks), "counts": counts, "checks": checks}
