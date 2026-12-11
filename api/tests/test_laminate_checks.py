"""The Composite and Layup agents' self-checks of a laminate's answer and the skills they load (ADR-0210 and its amendment 1), on
made-up laminates."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import laminate_checks as lc
from anisotropy_api import main, specialists
from anisotropy_api.main import app

HEADERS = {"X-Anisotropy-Actor": "test"}
IM7 = {"library": "im7-8552"}


def loads(nx=0.0, ny=0.0, nxy=0.0, mx=0.0):
    return {**{k: {"value": v, "unit": "N/mm"} for k, v in (("Nx", nx), ("Ny", ny), ("Nxy", nxy))},
            **{k: {"value": v, "unit": "N*mm/mm"} for k, v in (("Mx", mx), ("My", 0.0), ("Mxy", 0.0))}}


def own(e1=140.0, e2=9.0, g12=5.0, nu12=0.3, units=("GPa", "GPa", "GPa"), strengths=None):
    material = {"name": "made-up ply", "E1": {"value": e1, "unit": units[0]}, "E2": {"value": e2, "unit": units[1]},
                "G12": {"value": g12, "unit": units[2]}, "nu12": nu12, "source": "made up for a test"}
    for name, value in zip(("F1t", "F1c", "F2t", "F2c", "F6"), strengths or ()):
        material[name] = {"value": value, "unit": "MPa"}
    return material


def solve(material, layup, applied, thickness=(0.125, "mm"), **more):
    body = {"material": material, "layup": layup, "loads": applied, "report_units": "mm-MPa",
            "ply_thickness": {"value": thickness[0], "unit": thickness[1]}, **more}
    response = TestClient(app).post("/v1/laminates/solve", json=body, headers=HEADERS)
    assert response.status_code == 200, response.text
    return response.json()


def verdicts(answer):
    return {check["name"]: check["verdict"] for check in answer["checks"]}


QUASI = [0, 45, -45, 90, 90, -45, 45, 0]


def test_a_sound_laminate_finds_nothing_and_loads_no_skill():
    answer = solve(IM7, QUASI, loads(-200))
    assert answer["situations"] == [] and answer["skills"] == []
    assert set(verdicts(answer).values()) == {"pass", "not run"} and verdicts(answer)["bending twist"] == "not run"
    assert [c["name"] for c in answer["checks"]] == ["values", "fibre axes", "strengths", "first ply", "failure mode", "criteria agree",
                                                     "load along fibres", "10 % rule", "plies in a row", "balance", "symmetry",
                                                     "bending twist"]


def test_the_stated_loads_past_first_ply_failure_fail_and_a_matrix_crack_first_warns():
    answer = solve(IM7, [0, 45, -45, 90, 90, -45, 45, 0], loads(500))
    assert verdicts(answer)["first ply"] == "fail" and verdicts(answer)["failure mode"] == "warn"
    assert answer["situations"] == ["fails-at-load", "matrix-first"]
    assert [s["name"] for s in answer["skills"]] == ["reading-a-ply-result"]
    first = next(c for c in answer["checks"] if c["name"] == "first ply")
    ratio = answer["facts"][f"{answer['facts']['earliest']}_ratio"]
    assert f"R = {ratio:.4g}" in first["says"] and "counted from the bottom face" in first["says"]  # the fact sheet's own number


def test_pure_shear_on_a_cross_ply_runs_across_every_fibre():
    answer = solve(IM7, [0, 90, 90, 0], loads(nxy=100))
    assert "load-across-fibres" in answer["situations"]
    along = next(c for c in answer["checks"] if c["name"] == "load along fibres")
    assert "45 degrees from x" in along["says"]
    assert "fibre-direction" in [s["name"] for s in answer["skills"]]


def test_a_load_across_a_unidirectional_stack_runs_across_its_fibres():
    answer = solve(IM7, [0, 0, 0, 0], loads(ny=20))
    assert "load-across-fibres" in answer["situations"] and "90 degrees from x" in str(answer["checks"])


def test_criteria_far_apart_warn_and_load_the_criterion_skill():
    answer = solve(IM7, [30, -30, -30, 30], loads(100), f12_star=-0.5)
    assert "criteria-differ" in answer["situations"] and verdicts(answer)["criteria agree"] == "warn"
    assert "criterion-choice" in [s["name"] for s in answer["skills"]]


def test_a_value_a_unit_slipped_on_is_warned_with_the_factor_that_brings_it_in():
    answer = solve(own(e2=9.0, units=("GPa", "MPa", "GPa")), [0, 90, 90, 0], loads(100))
    values = next(c for c in answer["checks"] if c["name"] == "values")
    assert values["verdict"] == "warn" and "E2 = 0.009 GPa" in values["says"] and "1000 times larger" in values["says"]
    assert "values-unlikely" in answer["situations"] and "units-and-values" in [s["name"] for s in answer["skills"]]


def test_a_ply_thickness_in_inches_is_warned():
    answer = solve(own(strengths=(2200, 1400, 60, 200, 90)), [0, 90, 90, 0], loads(100), thickness=(0.15, "in"))
    values = next(c for c in answer["checks"] if c["name"] == "values")
    assert "ply thickness = 3.81 mm" in values["says"] and "25.4 times smaller" in values["says"]


def test_a_library_materials_constants_are_cited_not_judged():
    answer = solve(IM7, [0, 90, 90, 0], loads(100))
    assert verdicts(answer)["values"] == "pass" and "library" in answer["checks"][0]["says"]


def test_swapped_fibre_axes_are_warned():
    answer = solve(own(e1=9.0, e2=140.0, nu12=0.02), [0, 90, 90, 0], loads(100))
    assert "fibre-axes-swapped" in answer["situations"] and verdicts(answer)["fibre axes"] == "warn"


def test_no_strengths_judge_no_failure():
    answer = solve(own(), QUASI, loads(100))
    assert answer["situations"] == ["no-strengths"]
    assert verdicts(answer)["strengths"] == verdicts(answer)["first ply"] == "not run"
    assert [s["name"] for s in answer["skills"]] == ["strengths-missing"]


def test_no_in_plane_load_leaves_the_fibre_check_not_run():
    answer = solve(IM7, [0, 90, 90, 0], loads(mx=10))
    assert verdicts(answer)["load along fibres"] == "not run"


@pytest.mark.parametrize(("nx", "ny", "nxy", "value", "direction"), [
    (100, 0, 0, 100, 0), (0, 100, 0, 100, 90), (0, -100, 0, -100, 90), (0, 0, 100, 100, 45), (0, 0, -100, 100, -45),
    (100, -300, 0, -300, 90)])
def test_the_principal_resultant_is_the_largest_in_size_and_its_direction(nx, ny, nxy, value, direction):
    found = lc._principal({"Nx": nx, "Ny": ny, "Nxy": nxy})
    assert found == pytest.approx((value, direction))


def test_every_situation_a_check_can_find_loads_a_skill_of_its_agent():
    def loaded(agent):
        return {on for name in specialists.agent(agent).skills for on in specialists.skill(agent, name).on}
    assert set(lc.SITUATIONS) == loaded("composite")
    assert set(lc.LAYUP_SITUATIONS) | {"thick-wall"} == loaded("layup")  # a wall thick for a shell is the FEA reading's situation
    assert set(lc.RULE_SITUATIONS.values()) <= set(lc.LAYUP_SITUATIONS)


# ------------------------------------------------------------------------------------------------- the Layup agent (amendment 1)

@pytest.mark.parametrize(("layup", "applied", "found", "skills"), [
    ([45, 45, 45, 45, 45, -45, -45, -45, -45, -45], loads(100), ["unsymmetric", "few-directions", "plies-in-a-row"],
     ["symmetry", "ten-percent", "plies-in-a-row"]),
    ([0, 45, 90, -45], loads(100), ["unsymmetric"], ["symmetry"]),
    ([0, 45, 90, 90, 45, 0], loads(100), ["unbalanced", "few-directions"], ["balance", "ten-percent"]),
    (QUASI, loads(mx=10), ["bend-twist"], ["bend-twist"]),
    ([0, 0, 0, 0], loads(500), ["few-directions"], ["ten-percent"]),
])
def test_a_stack_breaking_a_design_rule_loads_the_layup_agents_skill(layup, applied, found, skills):
    answer = solve(IM7, layup, applied)
    layup_found = [s for s in answer["situations"] if s in lc.LAYUP_SITUATIONS]
    assert layup_found == found
    assert [s["name"] for s in answer["skills"] if s["name"] in specialists.agent("layup").skills] == skills


def test_a_rule_met_loads_nothing_and_drops_name_one_situation():
    assert lc.rule_situations([{"rule": "balance", "met": True}, {"rule": "drop_ratio", "met": False},
                               {"rule": "drop_cover", "met": False}, {"rule": "ten_percent", "met": False}]) == ["few-directions", "ply-drop"]


def test_the_wings_answer_carries_the_layup_agents_skills_for_its_rules_not_met():
    wing = (Path(__file__).resolve().parents[2] / "engine" / "examples" / "example-wing.toml").read_text(encoding="utf-8")
    answer = TestClient(app).post("/v1/wings/analyze", json={"toml": wing}, headers=HEADERS).json()
    unmet = {r["rule"] for r in answer["report"]["rules"] if not r["met"]}
    assert answer["situations"] == lc.rule_situations(answer["report"]["rules"]) and unmet
    assert all(set(skill["on"]) & set(answer["situations"]) for skill in answer["skills"])


def test_a_parts_layup_not_balanced_or_not_symmetric_is_a_layup_situation():
    reading = {"regions": {"regions": [{"balanced": False, "symmetric": True}, {"balanced": True, "symmetric": False}]}}
    assert main._layup_situations(reading) == ["unbalanced", "unsymmetric"]
    assert main._layup_situations({"regions": {"regions": [{"balanced": True, "symmetric": True}]}}) == []
    assert [s["name"] for s in main._skills_on(["thick-wall"])] == ["shell-or-solid", "thick-laminate"]
