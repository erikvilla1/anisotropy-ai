"""The published finite element examples (`library/fe-examples/`, ADR-0211 amendment 1), each held to its source: its part is drawn
from its recipe or read from its own STEP file, its setup is ready on that part by the part solve's check, and the part job solves it, at
the element size of the rule, to our stated values and within the share of its source's values the entry states (`within`, and the
entry's `differs` says why when that is more than a per cent). The shelf's sections are read in api/tests/test_theory.py.

Every test that meshes skips with a reason when Gmsh is not installed (`uv sync --extra mesh`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from test_library_designs import ANSWER_OF, OURS_WITHIN, needs_gmsh

from anisotropy_fea import part_solve
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_recipe import draw_recipe, read_recipe

LIBRARY = Path(__file__).resolve().parents[2] / "library" / "fe-examples"
KEYS = ["schema", "id", "name", "is", "means", "teaches", "check", "words", "part", "setup", "cites", "theirs", "ours", "within",
        "differs", "source", "licence"]
ANALYSES = ("static", "frequencies", "buckling")


def entries() -> list[dict]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(LIBRARY.glob("*.json"))]


def test_each_example_states_what_it_is_its_part_its_setup_and_both_results_and_credits_its_source():
    found = entries()
    assert len(found) >= 3 and [e["id"] for e in found] == [path.stem for path in sorted(LIBRARY.glob("*.json"))]
    for entry in found:
        assert list(entry) == KEYS and entry["schema"] == "anisotropy.fe-example.v1", entry["id"]
        assert entry["is"] in ANALYSES and entry["setup"].get("analysis", "static") == entry["is"], entry["id"]
        assert entry["setup"]["schema"] == "anisotropy.part-setup.v1"
        assert entry["source"] == "calculix-examples" and entry["licence"].startswith("MIT, Copyright (c) 2017 Martin Kraska: CalculiX examples, ")
        assert entry["licence"].endswith("at commit 316273e") and 0 < len(entry["cites"]) <= 600
        assert entry["teaches"] and entry["words"] and entry["check"] and entry["means"]
        (kind, value), = entry["part"].items()
        assert kind in ("recipe", "step")
        if kind == "step":
            assert re.fullmatch(r"[a-z0-9-]+\.step", value) and (LIBRARY / value).is_file()
        theirs, ours = entry["theirs"], entry["ours"]
        assert set(theirs) == {"solver", "values"} and set(ours) == {"values", "solved_by"}
        assert set(ours["values"]) == set(theirs["values"]) and set(theirs["values"]) <= set(ANSWER_OF), entry["id"]
        assert 0 < entry["within"] <= 0.05
        assert (entry["differs"] is None) == (entry["within"] <= 0.01), "a gap of more than a per cent says why"
        for value in (*theirs["values"].values(), *ours["values"].values()):
            assert isinstance(value, float) and value > 0


def step_and_map(entry: dict, tmp_path: Path) -> tuple[Path, dict]:
    if "recipe" in entry["part"]:
        step = tmp_path / f"{entry['id']}.step"
        draw_recipe(read_recipe(entry["part"]["recipe"]), step)
    else:
        step = LIBRARY / entry["part"]["step"]
    return step, read_part_map(step)


@needs_gmsh
@pytest.mark.parametrize("entry", entries(), ids=lambda entry: entry["id"])
def test_each_example_is_ready_on_its_part_and_solves_to_our_values_and_near_its_sources(entry, tmp_path):
    step, part_map = step_and_map(entry, tmp_path)
    part_solve.setup_ready(part_map, entry["setup"])
    answer = part_solve.solve(step, part_map, entry["setup"], None, tmp_path / "run").answer
    assert answer["state"] == "solved"
    for name, ours in entry["ours"]["values"].items():
        got = ANSWER_OF[name](answer)
        assert got == pytest.approx(ours, rel=OURS_WITHIN), name
        assert got == pytest.approx(entry["theirs"]["values"][name], rel=entry["within"]), name
