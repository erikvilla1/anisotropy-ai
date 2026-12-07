"""The quality checks of one coupon run, as the rows of its QA record, and the run's verdict (ADR-0137).

A check is one row: its layer (data, physics, fea, output, software), its id and the version of its rule, its verdict (pass, warn,
block), its label and message in the words a customer reads, the values it measured, and the decision record or clause behind it.
The run's verdict follows from its rows alone: "blocked" when a check blocks, "needs engineer" when one warns, "ready" when every
check passes, "unchecked" when there are none.

This first step writes the checks a run already makes into the record, and changes no run: the setup checklist (ADR-0051), the second
solver's comparison (ADR-0030) and the mesh study (ADR-0068). A run reaches its result only past the setup check, so of these only a
setup item can block, and a run it blocks is refused before its result; the comparison and the study warn. Every number here is read
from what the run computed; nothing is computed again.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from .case_pages import reaction_row, record_rows
from .explain import number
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


def second_solver_check(record: Path | None, not_run: str | None = None) -> dict[str, Any]:
    """Whether every value compared with the second solver agrees within the record's tolerance: pass, or warn with how many do not.
    `not_run`, why the second solver did not finish: a warning that says so, whatever record is on disk (ADR-0064 amendment 4)."""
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


def mesh_check(study: dict[str, Any] | None) -> dict[str, Any]:
    """Whether the answer settles as the mesh is refined: pass when every quantity the study follows moved by less than its limit on the
    last refinement, warn otherwise or when there was no study."""
    layer, check_id, basis = MESH_STUDY
    label = "Mesh converged"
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
    evidence = {"shear_share": share, "limit": limit}
    said = f"The shear through the laminate's thickness stores {share_words(share)} as much energy as its bending"
    if share <= limit:
        return check(layer, check_id, "pass", label, f"{said}, below {share_words(limit)}.", evidence, basis)
    return check(layer, check_id, "warn", label, f"{said}, above {share_words(limit)}: the laminate is thick for a shell, which keeps each "
                 "ply's in-plane stress straight through its thickness, so its stresses can be off by several percent. The second solver "
                 "is a shell model too, so where the two differ neither is the three-dimensional answer; a model with each ply as a solid "
                 "is the check.", evidence, basis)


def run_checks(checklist: dict[str, Any] | None, record: Path | None, study: dict[str, Any] | None,
               not_run: str | None = None, thickness: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Every check of a run that reached its result, in the record's order: the setup, the second solver (`not_run`, why it did not
    finish), the mesh, and a shell's thickness (`thickness`, the fields' `shell_thickness`; no row without one)."""
    shell = shell_thickness_check(thickness)
    return [*setup_checks(checklist), second_solver_check(record, not_run), mesh_check(study), *([shell] if shell else [])]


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
