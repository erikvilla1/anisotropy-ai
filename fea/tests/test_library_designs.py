"""Every design in the library (library/designs, ADR-0214) is drawn from its recipe and read back by the part reader as what its file
says its drawing reads as: the kind, each wall's two sizes and the holes. A design taken from a published example (source
"calculix-examples") also carries the example's setup in our form and the result the example states beside ours: its setup is ready on
its own drawing by the part solve's check, and the part job solves it, at the element size of the rule, to our stated value and within
1 % of the example's.

The designs are the library's own files, read here as plain JSON: the API reads them strictly (api/tests/test_design_library.py).
Every test that draws skips with a reason when Gmsh is not installed (`uv sync --extra mesh`).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from anisotropy_fea import part_solve
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_recipe import draw_recipe, read_recipe

DESIGNS = Path(__file__).resolve().parents[2] / "library" / "designs"
EXAMPLE_SOURCE = "calculix-examples"
OURS_WITHIN = 0.005  # our stated value was solved finer than the rule's size: the rule's answer is within half a per cent of it
THEIRS_WITHIN = 0.01
MM_WITHIN = 0.01

needs_gmsh = pytest.mark.skipif(gmsh_available() is None,
                                reason="Gmsh is not available: from fea/ run `uv sync --extra mesh` (on Linux also apt install libglu1-mesa)")


def lowest_buckling_factor(answer: dict) -> float:
    return answer["buckling"]["lowest_factor"]


def p1_deflection_down(answer: dict) -> float:
    return -next(probe for probe in answer["probes"] if probe["id"] == "P1")["displacement_mm"][2]


def largest_fibre_stress(answer: dict) -> float:
    return max(wall["largest_stress"]["sigma1_tension"]["MPa"] for wall in answer["walls"])


def mode_hz(n: int):
    return lambda answer: answer["modes"][n - 1]["hz"]


# each value a published example states (a design's here, an example of library/fe-examples in test_fe_examples.py), where the part
# job answers it
ANSWER_OF = {"lowest_buckling_factor": lowest_buckling_factor, "p1_deflection_down_mm": p1_deflection_down,
             "largest_fibre_stress_MPa": largest_fibre_stress, "mode_1_hz": mode_hz(1), "mode_3_hz": mode_hz(3)}


def designs() -> list[dict]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(DESIGNS.glob("*.json"))]


def drawn(design: dict, tmp_path: Path) -> tuple[Path, dict]:
    step = tmp_path / f"{design['id']}.step"
    draw_recipe(read_recipe(design["recipe"]), step)
    return step, read_part_map(step)


def fill(wall: dict) -> float | None:
    """How much of its bounding rectangle a flat wall's outline fills, its round holes filled in, as the API's
    `design_library.wall_fill` reads it (that function is not imported here: the fea package does not depend on the API)."""
    if wall["shape"]["is"] != "flat" or any("diameter_mm" not in hole for hole in wall.get("holes") or []):
        return None
    a, b = wall["size_mm"]
    return round((wall["area_mm2"] + sum(math.pi * hole["diameter_mm"] ** 2 / 4 for hole in wall.get("holes") or [])) / (a * b), 2)


def reads(part_map: dict) -> dict:
    kind = part_map["kind"]
    walls = sorted((sorted(wall["size_mm"], reverse=True), fill(wall)) for wall in part_map["walls"])
    return {"kind": kind.get("is") if isinstance(kind, dict) else kind, "walls": [sizes for sizes, _ in walls],
            "fills": [filled for _, filled in walls], "holes": sum(len(wall.get("holes") or []) for wall in part_map["walls"])}


def test_the_library_holds_designs_and_at_least_one_from_a_published_example():
    found = designs()
    assert len(found) >= 9 and all(design["schema"] == "anisotropy.design.v1" for design in found)
    assert any(design["source"] == EXAMPLE_SOURCE for design in found)


@needs_gmsh
@pytest.mark.parametrize("design", [design for design in designs() if design["recipe"] is not None], ids=lambda design: design["id"])
def test_each_designs_recipe_is_drawn_and_read_back_as_its_file_says(design, tmp_path):
    _, part_map = drawn(design, tmp_path)
    got, said = reads(part_map), design["reads_as"]
    assert got["kind"] == said["kind"] == design["kind"]
    assert got["holes"] == said["holes"]
    assert len(got["walls"]) == len(said["walls"]) == len(said["fills"])
    stated_walls = sorted((sorted(pair, reverse=True), filled) for pair, filled in zip(said["walls"], said["fills"], strict=True))
    for ours, our_fill, (stated, stated_fill) in zip(got["walls"], got["fills"], stated_walls, strict=True):
        assert ours == pytest.approx(stated, abs=MM_WITHIN)
        assert our_fill == stated_fill  # the outline's shape, which the find compares (ADR-0214 amendment 4)


@needs_gmsh
@pytest.mark.parametrize("design", [design for design in designs() if design["source"] == EXAMPLE_SOURCE], ids=lambda design: design["id"])
def test_a_published_examples_setup_is_ready_on_its_drawing_and_solves_to_the_result_it_states(design, tmp_path):
    model = design["model"]
    assert set(model["ours"]["values"]) <= set(ANSWER_OF) and set(model["ours"]["values"]) <= set(model["theirs"]["values"])
    step, part_map = drawn(design, tmp_path)
    part_solve.setup_ready(part_map, model["setup"])
    answer = part_solve.solve(step, part_map, model["setup"], None, tmp_path / "run").answer
    assert answer["state"] == "solved"
    for name, ours in model["ours"]["values"].items():
        got = ANSWER_OF[name](answer)
        assert got == pytest.approx(ours, rel=OURS_WITHIN), name
        assert got == pytest.approx(model["theirs"]["values"][name], rel=THEIRS_WITHIN), name
