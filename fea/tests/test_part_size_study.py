"""A part drawn again at each of listed values of one named size and solved at each (ADR-0224): the study read whole, a sheet's
narrowest web round its holes measured on the shape drawn (two holes in a plate, where the web is the gap between them or between a hole
and an edge, by plain arithmetic), the rules judged, and a study of a plate's hole where the plate gets lighter as the hole grows by the
hole's area times the layup's mass per area, a size that cannot be drawn is kept with its sentence, and the lightest that passes is the
answer."""

from __future__ import annotations

import json
import math

import pytest
from test_part_job import arguments
from test_part_recipe import cutout, needs_gmsh, part, rectangle
from test_part_replace import QUASI

from anisotropy_fea.part_job import REPORT, main
from anisotropy_fea.part_recipe import draw_recipe, read_recipe, with_sizes
from anisotropy_fea.part_setup import SCHEMA, check_part_setup
from anisotropy_fea.part_size_study import MOST_SAMPLES, judge, read_study, solve_study
from anisotropy_fea.part_solve import PartSolveRefused, solve

PLY_MM = 0.18288


def plate(hole_d=20.0, pitch=32.0) -> dict:
    """A 120 mm wide (x) by 50 mm long (y) plate with two round holes on y = 25, 30 mm and 30 + pitch from its x = 0 side."""
    hole = {"is": "round", "diameter_mm": {"size": "hole_d_mm"}}
    return part(rectangle(50, 120), cutout("hole", [30, 25], repeat={"count": 2, "step_mm": [{"size": "pitch_mm"}, 0]}, **hole),
                sizes={"hole_d_mm": hole_d, "pitch_mm": pitch})


def study(**changed) -> dict:
    return {"what": "size", "size": "hole_d_mm", "values": [10, 20], "description": plate()} | changed


@pytest.mark.parametrize("raw,said", [
    ({"what": "thickness"}, "says what it changes"),
    (study(values=[10]), "from 2 to"),
    (study(values=list(range(1, MOST_SAMPLES + 2))), "from 2 to"),
    (study(values=[10, 10.0]), "each value once"),
    (study(values=[10, math.inf]), "as numbers"),
    (study(size="flange_mm"), "names no size flange_mm"),
    (study(rules={"least_mass_g": 3}), "rules are"),
    (study(rules={"least_web_mm": 0}), "above 0"),
    (study(goal="least cost"), "not goal"),
    (study(description={"schema": "anisotropy.drawn-part.v2", "moves": []}), "description cannot be read"),
])
def test_a_study_that_cannot_stand_is_refused_in_a_plain_sentence(raw, said):
    with pytest.raises(PartSolveRefused, match=said):
        read_study(raw)


def test_a_study_names_its_unit_by_its_size_and_keeps_only_the_rules_stated():
    read = read_study(study(rules={"least_web_mm": 5}))
    assert (read["unit"], read["values"], read["rules"]) == ("mm", [10.0, 20.0], {"least_web_mm": 5.0})


def test_a_sample_passes_when_every_rule_stated_holds_and_says_which_it_cannot_be_judged_on():
    numbers = {"lowest_strength_ratio": 2.0, "buckling_factor": None, "web_mm": 4.0}
    passes, fails, unjudged = judge(numbers, {"least_strength_ratio": 1.5, "least_web_mm": 5, "least_buckling_factor": 1})
    assert not passes and fails == ["web 4 mm, under 5 mm"]
    assert unjudged == ["its buckling factor is not known, so it is not judged on the buckling factor of at least 1"]
    assert judge(numbers, {})[0] and judge(numbers, {"least_strength_ratio": 2.0})[0]


@needs_gmsh
def test_a_sheets_narrowest_web_is_the_gap_between_two_holes_or_a_hole_and_an_edge(tmp_path):
    """Two holes 32 mm apart on the plate's middle line, 25 mm from its long sides and 30 mm from its short one: at 20 mm the holes
    are 12 mm apart and 15 mm from the sides, so the web lies between them; at 10 mm they are 22 apart and 20 from the sides."""
    recipe = read_recipe(plate())
    wide = draw_recipe(recipe, tmp_path / "wide.step")
    assert wide.webs["W1"]["least_mm"] == pytest.approx(12.0, abs=1e-6)
    assert sorted(wide.webs["W1"]["between"]) == ["hole.1", "hole.2"]
    narrow = draw_recipe(with_sizes(recipe, {"hole_d_mm": 10}), tmp_path / "narrow.step")
    assert narrow.webs["W1"] == {"least_mm": pytest.approx(20.0, abs=1e-6), "between": [narrow.webs["W1"]["between"][0], "edge"]}
    plain = draw_recipe(read_recipe(part(rectangle(50, 120))), tmp_path / "plain.step")
    assert plain.webs == {}


def clamped_and_pulled(drawn) -> dict:
    """The plate clamped along its y = 0 side and pulled along y by 2 kN on its y = 50 side, eight plies of IM7/8552."""
    edges = {name: edge for edge, name in drawn.edge_names["W1"].items()}
    low = min(edges.values(), key=lambda e: next(x for x in drawn.part_map["walls"][0]["edges"] if x["id"] == e)["centre_mm"][1])
    high = max(edges.values(), key=lambda e: next(x for x in drawn.part_map["walls"][0]["edges"] if x["id"] == e)["centre_mm"][1])
    return {"schema": SCHEMA,
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [0, 1, 0],
                         "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": PLY_MM} for a in QUASI]}],
            "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": low}], "holds": "clamped"}],
            "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": high}], "force_N": [0, 2000, 0]}]}


def quick(step, part_map, setup, element_size_mm=None, most_elements=None, on_stage=None):
    return solve(step, part_map, setup, 4.0, most_elements=most_elements, on_stage=on_stage)


@needs_gmsh
def test_a_study_draws_solves_and_weighs_each_size_and_answers_the_lightest_that_passes(tmp_path):
    """Holes of 10, 16 and 22 mm, and 40 mm, which cannot be drawn (the two holes would meet): the plate loses the holes' area times
    its mass per area as they grow, the web shrinks by the growth, the rule of 11 mm of web rules out 22 mm (10 mm left), and 16 mm is
    the lightest that passes and the answer, its field written beside it as each sample's is."""
    base = draw_recipe(read_recipe(plate()), tmp_path / "base.step")
    setup = clamped_and_pulled(base)
    checked = check_part_setup(base.part_map, setup)
    assert checked["state"] == "ready"
    raw = study(values=[10, 16, 22, 40], rules={"least_web_mm": 11, "least_strength_ratio": 1})
    answer, own, found, fields = solve_study(base.path, base.part_map, setup, raw, out=tmp_path / "out", solve_at=quick)
    samples = found["samples"]
    assert [s["solved"] for s in samples] == [True, True, True, False]
    assert "meet" in samples[3]["problem"] and samples[3]["field"] is None
    masses = [s["numbers"]["mass_g"] for s in samples[:3]]
    areal = checked["regions"][0]["areal_mass_kg_per_m2"]  # the plies' own mass per area, from the library's density
    assert areal == pytest.approx(8 * PLY_MM * 1e-3 * 1580, rel=1e-3)  # eight plies of IM7/8552 at 1.58 g/cm^3
    for d, mass in zip((10, 16, 22), masses):
        assert mass == pytest.approx((120 * 50 - 2 * math.pi * d**2 / 4) * 1e-6 * areal * 1e3, rel=2e-3)
    assert [s["numbers"]["web_mm"] for s in samples[:3]] == pytest.approx([20.0, 16.0, 10.0], abs=1e-6)
    assert [s["passes"] for s in samples[:3]] == [True, True, False] and samples[2]["fails"] == ["web 10 mm, under 11 mm"]
    assert found["best"] == 1 and found["shown"] == 1
    assert answer.answer["mesh"]["elements"] == samples[1]["numbers"]["elements"]
    assert own["step"].is_file() and own["part_map"]["walls"][0]["holes"][0]["diameter_mm"] == pytest.approx(16)
    assert sorted(fields) == ["result_field_sample_1", "result_field_sample_2", "result_field_sample_3"]
    written = json.loads(fields["result_field_sample_2"].read_text(encoding="utf-8"))
    assert written["shows"] == {"swept": "size", "size": "hole_d_mm", "value": 16.0, "unit": "mm"}


@needs_gmsh
def test_a_study_of_a_part_whose_map_is_not_its_descriptions_drawing_is_refused(tmp_path):
    base = draw_recipe(read_recipe(plate()), tmp_path / "base.step")
    other = draw_recipe(read_recipe(plate(pitch=40)), tmp_path / "other.step")
    with pytest.raises(PartSolveRefused, match="not the drawing its description makes"):
        solve_study(other.path, other.part_map, clamped_and_pulled(base), study(), out=tmp_path / "out", solve_at=quick)


@needs_gmsh
def test_the_job_answers_a_study_with_every_samples_field_among_its_outputs(tmp_path):
    base = draw_recipe(read_recipe(plate()), tmp_path / "plate.step")
    setup = clamped_and_pulled(base)
    request = {"step": "plate.step", "part_map": base.part_map, "setup": setup, "element_size_mm": 6.0,
               "sweep": study(values=[12, 18], rules={"least_strength_ratio": 1})}
    file = tmp_path / "request.json"
    file.write_text(json.dumps(request), encoding="utf-8")
    assert main(arguments(tmp_path, file)) == 0
    outcome = json.loads((tmp_path / "outcome.json").read_text(encoding="utf-8"))
    written = json.loads((tmp_path / "model" / REPORT).read_text(encoding="utf-8"))
    found = written["size_study"]
    assert found["best"] == 1 and len(found["samples"]) == 2  # both pass; the lighter is the larger hole
    assert {"result_field", "result_field_sample_1", "result_field_sample_2"} <= set(outcome["outputs"])
    assert outcome["message"].startswith("Studied hole_d_mm at 2 values, 2 solved: the lightest that passes its rules is 18 mm")
    assert outcome["summary"]["samples"] == 2
