"""Which values of a repair each of its runs reads (ADR-0251): every number of the record is made another in turn, and what the run builds, or what it
reports, either moves or does not. The plan card of the API says so of a repair from `tests/fixtures/repair/run-reads.json`, which this test holds
to the runs as they are; write it again with ANISOTROPY_WRITE_RUN_READS=1."""

from __future__ import annotations

import copy
import dataclasses
import json
import os
import tomllib
from pathlib import Path

import numpy as np
import pytest
from pydantic import BaseModel

from anisotropy_engine.repair import Repair, repair_from_dict
from anisotropy_fea import repair_bond, repair_model
from anisotropy_fea.repair_bond import build_bond_model
from anisotropy_fea.repair_grips import gripped_answer
from anisotropy_fea.repair_model import build_slice_model, slice_report
from anisotropy_fea.repair_panel import panel_slip
from anisotropy_fea.repair_plies import build_plies_model

ROOT = Path(__file__).parents[2]
KEPT = ROOT / "tests" / "fixtures" / "repair" / "run-reads.json"
WRITE = "ANISOTROPY_WRITE_RUN_READS"
COARSE = {"fine_m": 2e-4, "element_size_m": 4e-3}
PLY = {"E1": 158000.0, "E2": 9000.0, "G12": 4700.0, "nu12": 0.316, "nu23": 0.45, "ply_thickness": 0.183, "F1t": 2500.0, "F1c": 1500.0, "F2t": 60.0, "F2c": 200.0, "F6": 90.0,
       "fibre_tension_energy": 80.0, "fibre_compression_energy": 80.0, "matrix_tension_energy": 0.3, "matrix_shear_energy": 0.8, "shear_yield": 50.0,
       "shear_hardening": 300.0, "shear_hardening_power": 0.5, "shear_damage_onset": 40.0, "shear_damage_rate": 0.1, "shear_damage_most": 0.5}


def _repairs() -> dict[str, dict]:
    """A round repair held flat and a strip gripped at its ends with a gauge and a pocket of resin, each with every value a file may state."""
    flat = tomllib.loads((ROOT / "engine/examples/example-patch-repair.toml").read_text(encoding="utf-8"))
    flat["parent"] = {**PLY, "name": "A", "layup": flat["parent"]["layup"]}
    flat["patch"], flat["cover"] = {**PLY, "name": "B"}, {**PLY, "name": "C", "layup": [45, 0], "overlap": 12.5}
    flat["adhesive"] = {"shear_modulus": 1000.0, "thickness": 0.1, "shear_strength": 30.0, "poisson": 0.35, "peel_strength": 40.0, "peel_energy": 0.5, "shear_energy": 2.0}
    flat["delamination"] = {"between": "plies", "peel_stiffness": 1e5, "shear_stiffness": 1e5, "peel_strength": 40.0, "shear_strength": 60.0, "peel_energy": 0.3, "shear_energy": 0.8}
    ends = copy.deepcopy(flat)
    ends["patch"]["shape"] = "strip"
    ends["panel"] = {"length": 300.0, "width": 60.0, "held": "ends", "gauge": 200.0}
    ends["pocket"] = {"fill": "resin", "E": 3000.0, "nu": 0.35}
    return {"flat": flat, "ends": ends}


REPAIRS = _repairs()


# What each run is tried on. The three plies are read alike, so the long runs are tried on the laminate's alone; the strip, on what only it has and, in
# its solve, on what the answer is judged with.
STRIPS = ("panel_width_m", "panel_length_m", "gauge_length_m", "pocket")
JUDGED = ("parent_material.lamina.strengths", "parent_material.energies", "parent_material.shear", "adhesive", "delamination")
TRIED = {("flat", "solve"): ("",), ("flat", "bond"): ("",), ("flat", "plies"): ("parent", "adhesive", "panel", "delamination", "cover_overlap", "step", "damage"),
         ("ends", "solve"): STRIPS + JUDGED, ("ends", "bond"): STRIPS, ("ends", "plies"): STRIPS}


def moved(record, made=lambda r: r):
    """Every number of a record and of the records in it, with the whole repair made again with another number there; None where no other is taken."""
    names = list(type(record).model_fields) if isinstance(record, BaseModel) else [f.name for f in dataclasses.fields(record)]
    for name in names:
        value = getattr(record, name)

        def remake(new, name=name):
            return made(record.model_copy(update={name: new}) if isinstance(record, BaseModel) else dataclasses.replace(record, **{name: new}))

        if isinstance(value, BaseModel) or dataclasses.is_dataclass(value):
            yield from ((f"{name}.{path}", other) for path, other in moved(value, remake))
        elif isinstance(value, float) and value:
            try:
                yield name, remake(value * 1.01)
            except ValueError:
                yield name, None  # the patch's plies are as thick as the laminate's: one alone cannot be another


def numbers_of(model) -> bytes:
    """Every number a built model holds, without the repair it was built from."""
    out, seen = [], set()

    def walk(value):
        if isinstance(value, np.ndarray):
            out.append(value.tobytes() if value.dtype != object else repr(value).encode())
        elif isinstance(value, (Repair, BaseModel)) or callable(value) or id(value) in seen:
            return
        elif isinstance(value, (dict, list, tuple)):
            for item in value.items() if isinstance(value, dict) else value:
                walk(item)
        elif hasattr(value, "__dict__"):
            seen.add(id(value))
            walk(vars(value))
        else:
            out.append(repr(value).encode())

    walk(model)
    return b"|".join(out)


def solve(repair: Repair, load: float) -> bytes:
    """What the solve is given; and, of a strip gripped at its ends, which our own solver carries, what it reports."""
    model = build_slice_model(repair, load, **COARSE)
    if model.hold != "ends":
        return model.deck.encode()
    report = slice_report(gripped_answer(model)[0], "mm-MPa")
    return json.dumps({k: v for k, v in report.items() if k not in ("model", "hand")}, sort_keys=True, default=str).encode()


def bond(repair: Repair, load: float) -> bytes:
    return numbers_of(build_bond_model(repair, **COARSE))


def plies(repair: Repair, load: float) -> bytes:
    built = build_plies_model(repair, **COARSE)
    return numbers_of(built) + repr(panel_slip(repair, built.built.mesh)).encode()


RUNS = {"solve": solve, "bond": bond, "plies": plies}


def reads_of(case: str, run: str) -> dict[str, bool]:
    repair, load = repair_from_dict(REPAIRS[case])
    base = RUNS[run](repair, load)
    assert RUNS[run](repair, load) == base, "the same repair gives the same run"
    return {path: RUNS[run](other, load) != base for path, other in moved(repair) if path.startswith(TRIED[case, run]) and other is not None}


@pytest.mark.parametrize(("case", "run"), TRIED)
def test_each_run_reads_the_values_the_plan_card_says_it_does(case, run):
    found = reads_of(case, run)
    if os.environ.get(WRITE):
        kept = json.loads(KEPT.read_text(encoding="utf-8")) if KEPT.exists() else {"repairs": REPAIRS, "fine_per_bondline": {"solve": repair_model.FINE_PER_BONDLINE, "bond": repair_bond.FINE_PER_BONDLINE}, "reads": {}}
        kept["reads"].setdefault(case, {})[run] = found
        KEPT.write_text(json.dumps(kept, indent=1) + "\n", encoding="utf-8")
    kept = json.loads(KEPT.read_text(encoding="utf-8"))
    assert kept["repairs"] == REPAIRS and kept["reads"][case][run] == found


def test_the_elements_beside_an_edge_are_the_share_of_the_bondline_the_plan_card_says():
    assert json.loads(KEPT.read_text(encoding="utf-8"))["fine_per_bondline"] == {"solve": repair_model.FINE_PER_BONDLINE, "bond": repair_bond.FINE_PER_BONDLINE}
