"""The benchmark tests (ADR-0166). A file in `checks/benchmarks/` holds public cases as a customer sets them up, the source's means
with the pass mark fixed before the first run, and the value our engine gave on the day the file was set. Every change solves each case
again by the path a run in the product takes (the values file, the tension screen's completion, the spec, the deck, our engine and the
test method's reduction) and fails when the value moves more than the file allows from the value set, or leaves the pass mark."""

from __future__ import annotations

import json
import math
import tomllib
from pathlib import Path

import pytest

from anisotropy_fea import paths
from anisotropy_fea.abaqus_reader import read_deck
from anisotropy_fea.femodel import build_model
from anisotropy_fea.fields import field_data
from anisotropy_fea.intake import FORM_VERSION, check_form, designation_for, read_values, spec_from_values
from anisotropy_fea.kernel import solve_deck
from anisotropy_fea.test_quantities import method_inputs
from anisotropy_fea.units import UNIT_LABEL, deck_units_of, from_si, to_si
from anisotropy_fea.write_abaqus import write_abaqus

FILES = sorted(paths.BENCHMARKS.glob("*.toml"))
TOP = ("title", "quantity", "read", "unit", "dataset", "source", "source_url", "source_units", "layups_from", "mark", "held_to", "set_on",
       "set_at", "case")
CASE = ("name", "layup", "table", "page", "measured", "normalized", "value", "values", "loadings")


def benchmarks() -> list[tuple[Path, dict]]:
    return [(path, tomllib.loads(path.read_text(encoding="utf-8"))) for path in FILES]


def runs() -> list:
    return [pytest.param(path, data, case, loading, id=f"{path.stem}-{case['name']}-{loading['control']}")
            for path, data in benchmarks() for case in data["case"] for loading in case["loadings"]]


def solved(values: dict, folder: Path) -> tuple[dict, str, str]:
    """A run's summary, by the product's path: the values file the screen sends, its completion and the spec (`intake`), the deck our
    engine reads, the solve, and the fields with the test method's quantities (`examples/build_model.py`). Also the spec's units and
    the library dataset the material opened on."""
    (folder / "values.json").write_text(json.dumps({"form_version": FORM_VERSION, **values}), encoding="utf-8")
    checked = check_form(read_values(folder / "values.json"))
    spec = spec_from_values(checked, designation_for(checked, folder / "none"), "values.json")
    (folder / "deck.inp").write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(folder / "deck.inp", deck_units_of(spec.units))
    data = field_data(deck, solve_deck(deck), spec.units, criteria=(), method=method_inputs(spec))
    return data["summary"], spec.units, spec.material.dataset


def read(summary: dict, where: str) -> float:
    for key in where.split("."):
        summary = summary[key]
    return float(summary)


def test_each_benchmark_holds_its_source_its_marks_and_the_value_set():
    assert FILES, f"no benchmark file in {paths.BENCHMARKS}"
    for path, data in benchmarks():
        assert [key for key in TOP if key not in data] == [], path.name
        assert 0 < data["held_to"] < data["mark"] < 1, f"{path.name}: the regression holds tighter than the pass mark, both shares of one"
        assert data["source_url"].startswith("https://"), path.name
        assert data["source_units"] in UNIT_LABEL and data["case"], path.name
        for case in data["case"]:
            assert [key for key in CASE if key not in case] == [], f"{path.name}: {case.get('name')}"
            assert isinstance(case["page"], int) and math.isfinite(case["value"]) and case["value"] > 0, f"{path.name}: {case['name']}"
            assert "control" not in case["values"] and all({"control", "value"} == set(loading) for loading in case["loadings"]), \
                f"{path.name}: {case['name']}: each loading is a control and its value, run on the case's values"


@pytest.mark.parametrize("path, data, case, loading", runs())
def test_a_benchmark_case_gives_the_value_set_and_stays_within_its_pass_mark(path, data, case, loading, tmp_path):
    summary, units, dataset = solved({**case["values"], **loading}, tmp_path)
    assert UNIT_LABEL[units]["modulus"] == data["unit"], f"the run states its modulus in {UNIT_LABEL[units]['modulus']}, the file in {data['unit']}"
    assert dataset == data["dataset"], f"{case['name']} opened on the dataset {dataset}; the value was set on {data['dataset']}"
    got = read(summary, data["read"])
    measured, normalized = (from_si(to_si(case[key], "modulus", data["source_units"]), "modulus", units) for key in ("measured", "normalized"))
    moved, off = got / case["value"] - 1, got / measured - 1
    unit = data["unit"]
    beside = (f"{data['title']}, {case['name']} {case['layup']}, {loading['control']} {loading['value']:g}: our engine gives {got:.6g} {unit}, "
              f"{moved:+.4%} from the {case['value']:.6g} set on {data['set_on']} at {data['set_at']}. NCAMP's as-measured mean is "
              f"{measured:.4g} {unit} (Table {case['table']}, p. {case['page']}), {off:+.2%} against the {data['mark']:.0%} mark; its "
              f"normalized mean is {normalized:.4g} {unit}, {got / normalized - 1:+.2%}.")
    assert abs(moved) <= data["held_to"], (f"{beside} It moved more than {data['held_to']:.1%}: a change that moves it on purpose sets "
                                           f"the new value in {path.relative_to(paths.ROOT).as_posix()} and says why in its pull request.")
    assert abs(off) <= data["mark"], f"{beside} It is outside the pass mark."
