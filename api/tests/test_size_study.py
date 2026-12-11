"""The Optimization agent's study of a part's named size (ADR-0224 amendment 1): `size_study.py`'s view, its checks and the plan it keeps,
what the engineer lets change held by code (a study's and a size change's), and the orchestrator's offer of the study's stage."""

from __future__ import annotations

import pytest

from anisotropy_api import design_library, orchestrator, part_start, size_study, specialists, tool_list
from anisotropy_api.schemas import PartDesignHeld, model_problem

RIB = design_library.design("flat-wing-rib")
SIZES = RIB["recipe"]["sizes"]
PART = part_start.part_shown(RIB, SIZES)
DESCRIPTION = {**RIB["recipe"], "sizes": SIZES}
SETUP = {"analysis": "static"}
SENTENCE = ("Find the lightest lightening hole diameter from 20 to 40 mm in steps of 4 mm that keeps a strength ratio of at least 1.5 "
            "and a 5 mm web.")


def study(name="hole_d_mm", values=(), start="20", end="40", step="4", unit="mm", ratio="1.5", factor=None, web="5", web_unit="mm",
          quote="the lightest lightening hole diameter from 20 to 40 mm in steps of 4 mm"):
    return {"steps": [{"tool": "size_study", "quote": quote, "args": {"name": name, "values": list(values), "from": start, "to": end, "step": step,
                                                                      "unit": unit, "strength_ratio": ratio, "buckling_factor": factor,
                                                                      "web": web, "web_unit": web_unit}}],
            "question": None, "unread": []}


def checked(raw, sentence=SENTENCE, may_change=None, setup=SETUP):
    return size_study.check_study(raw, sentence, PART, DESCRIPTION, setup, may_change)


def test_the_study_is_the_optimization_agents_own_call_with_one_tool_that_only_reads():
    tool = tool_list.tool("start.size_study")
    assert (tool.kind, tool.fits, tool.doors) == ("reads", ("part",), ()), "offered by no door: the orchestrator gives it a stage"
    agent = specialists.agent("optimization")
    assert "start.size_study" in agent.tools and list(agent.words) == ["study"] and specialists.AGENT_CALLS["optimization"] == ("study",)
    assert size_study.words().startswith(agent.words["study"]) and specialists.rule("voice") in size_study.words()
    view = size_study.study_view("Study the hole.", size_study.study_part(PART, {"hole_d_mm": {"from": 20, "to": 38}, "spar_d_mm": False}))
    assert set(view) == {"statement", "part", "tools", "part_rule"} and list(view["tools"]) == ["size_study"]
    said = {s["name"]: s["may_change"] for s in view["part"]["sizes"]}
    assert said["hole_d_mm"] == "from 20 to 38 mm" and said["spar_d_mm"] == "fixed" and said["chord_mm"] == "any value"
    assert size_study.WORDS.record() == {"planner": "optimization", "planner_version": agent.version, "agents": {"optimization": agent.version}}


def test_the_schema_stays_inside_what_structured_outputs_take():
    from anisotropy_api.part_planner import MOST_UNIONS

    def unions(node):
        if isinstance(node, dict):
            return (isinstance(node.get("type"), list) or "anyOf" in node) + sum(unions(v) for v in node.values())
        return sum(unions(v) for v in node) if isinstance(node, list) else 0
    assert unions(size_study.study_schema()) <= MOST_UNIONS


def test_a_range_is_counted_out_by_code_and_kept_as_the_check_and_a_solve_carrying_the_study():
    found = checked(study())
    assert found.ok and found.question is None, found.reasons
    check, solve = found.steps
    assert (check["tool"], check["line"]) == ("check", "Check the setup before the study") and solve["tool"] == "solve"
    sweep = solve["sweep"]
    assert sweep["what"] == "size" and sweep["size"] == "hole_d_mm" and sweep["values"] == [20, 24, 28, 32, 36, 40]
    assert sweep["rules"] == {"least_strength_ratio": 1.5, "least_web_mm": 5.0} and sweep["description"] == DESCRIPTION
    assert "analysis" not in solve, "no buckling factor is asked: the setup is solved as it is"
    assert solve["line"].startswith("Study the ") and "20, 24, 28, 32, 36, 40 mm (6 sizes)" in solve["line"]
    assert "a strength ratio of at least 1.5 and at least 5 mm of web" in solve["line"]
    assert solve["quote"] == "the lightest lightening hole diameter from 20 to 40 mm in steps of 4 mm"


def test_a_range_whose_step_does_not_land_on_its_end_studies_the_end_too():
    sentence = SENTENCE.replace("steps of 4 mm", "steps of 6 mm")
    found = checked(study(step="6", quote="from 20 to 40 mm in steps of 6 mm"), sentence)
    assert found.ok and found.steps[1]["sweep"]["values"] == [20, 26, 32, 38, 40], found.reasons


def test_listed_values_in_inches_become_millimetres_and_a_buckling_factor_solves_buckling():
    sentence = "Try the lightening holes at 1 in, 1.25 in and 1.5 in and keep a buckling factor of 2."
    raw = study(values=("1", "1.25", "1.5"), start=None, end=None, step=None, unit="in", ratio=None, factor="2", web=None, web_unit=None,
                quote="the lightening holes at 1 in, 1.25 in and 1.5 in")
    found = checked(raw, sentence)
    assert found.ok, found.reasons
    solve = found.steps[1]
    assert solve["sweep"]["values"] == [25.4, 31.75, 38.1] and solve["sweep"]["rules"] == {"least_buckling_factor": 2.0}
    assert solve["analysis"] == "buckling"
    assert "analysis" not in checked(raw, sentence, setup={"analysis": "buckling"}).steps[1], "a buckling setup is solved as it is"


@pytest.mark.parametrize("raw, sentence, asked", [
    (study(step=None), SENTENCE, "From 20 to 40 mm: which step should the study take, or which values of the"),
    (study(step="1", quote="from 20 to 40 mm in steps of 1 mm"), SENTENCE.replace("steps of 4 mm", "steps of 1 mm"),
     "is 21 values, and a study takes at most 10. Which step should it take?"),
    (study(ratio=None, web=None, web_unit=None), SENTENCE, size_study.NO_RULE),
])
def test_what_only_the_engineer_can_say_is_asked_back_in_the_servers_words(raw, sentence, asked):
    found = checked(raw, sentence)
    assert found.ok and found.steps == [] and found.question is not None and asked in found.question, (found.reasons, found.question)


def test_what_the_engineer_lets_change_holds_a_fixed_size_and_a_range():
    fixed = checked(study(), may_change={"hole_d_mm": False})
    assert fixed.question == ("The diameter of each lightening hole is fixed on this part, so no study changes it. May it change, and over "
                              "what range?")
    narrow = checked(study(), may_change={"hole_d_mm": {"from": 20, "to": 32}})
    assert narrow.steps == [] and "may change from 20 to 32 mm on this part, and the study asks for 20 to 40 mm" in narrow.question
    inside = checked(study(), may_change={"hole_d_mm": {"from": 18, "to": 42}, "spar_d_mm": False})
    assert inside.ok and inside.question is None and len(inside.steps) == 2


@pytest.mark.parametrize("raw, says", [
    (study(name="span_mm"), "'span_mm' is not a named size of the Flat wing rib"),
    (study(start="22"), "22 is not a number the sentence writes"),
    (study(unit="in"), "is not written after a number in its quote"),  # the "in" of "40 mm in steps" is no unit
    (study(web_unit="in"), "the unit 'in' of the least web is not written after a number in the sentence"),
    (study(start="40", end="20"), "its end is not above its start"),
    (study(web_unit=None), "the least web has no unit of length written beside it"),
    (study(values=("20",)), "the step gives values and a range: one or the other"),
    (study(quote="a lighter rib"), "is not words of the sentence"),
    ({"steps": [study()["steps"][0], study()["steps"][0]], "question": None, "unread": []}, "a study is one size_study step"),
    ({"steps": [], "question": None, "unread": []}, "the plan has no step and asks no question"),
])
def test_a_study_that_is_not_the_sentences_own_is_refused_with_the_reason(raw, says):
    found = checked(raw)
    assert not found.ok and any(says in reason for reason in found.reasons), found.reasons


def test_a_count_is_not_studied_yet_and_says_so_at_once():
    found = checked(study(name="hole_count"))
    assert found.final and "A study of a count" in found.said


def test_a_setup_not_ready_is_asked_back_before_any_model_is_asked():
    class NoModel:
        def __getattr__(self, name):
            raise AssertionError("no model is asked")
    check = {"state": "not_ready", "problems": [{"says": "The setup has no support."}]}
    made = size_study.make_study(NoModel(), SENTENCE, [], PART, DESCRIPTION, SETUP, check)
    assert made.state == "question" and made.question == "The setup is not ready to solve: the setup has no support. What should be added before the study?"


def test_a_size_change_keeps_to_what_the_engineer_lets_change():
    raw = {"steps": [{"tool": "change_size", "args": {"name": "hole_d_mm", "value": "34", "unit": "mm", "how": "to"}, "quote": "holes 34 mm"}],
           "question": None, "unread": []}
    sentence = "Make the holes 34 mm."
    assert part_start.check_resize(raw, sentence, PART, DESCRIPTION).ok, "nothing marked: any value"
    fixed = part_start.check_resize(raw, sentence, PART, DESCRIPTION, may_change={"hole_d_mm": False})
    assert fixed.steps == [] and fixed.question == "The diameter of each lightening hole is fixed on this part, so it is not changed. May it change?"
    outside = part_start.check_resize(raw, sentence, PART, DESCRIPTION, may_change={"hole_d_mm": {"from": 20, "to": 32}})
    assert outside.steps == [] and "may change from 20 to 32 mm on this part, and 34 mm is outside that" in outside.question
    inside = part_start.check_resize(raw, sentence, PART, DESCRIPTION, may_change={"hole_d_mm": {"from": 20, "to": 38}})
    assert inside.ok and inside.question is None and inside.steps


def test_what_may_change_is_kept_with_the_model_and_sent_with_a_held_design_checked_whole():
    held = {"id": "flat-wing-rib", "sizes": dict(SIZES), "description": DESCRIPTION}
    assert PartDesignHeld(**held, may_change={"hole_d_mm": {"from": 20, "to": 38}, "spar_d_mm": False}).may_change["spar_d_mm"] is False
    for wrong in ({"span_mm": False}, {"hole_d_mm": {"from": 38, "to": 20}}, {"hole_d_mm": True}, {"hole_d_mm": {"from": 20}}, []):
        with pytest.raises(ValueError):
            PartDesignHeld(**held, may_change=wrong)
    model = {"schema": "anisotropy.model.v1", "part_map": {}, "setup": {}, "sources": {},
             "design": {"id": "flat-wing-rib", "sizes": dict(SIZES), "may_change": {"hole_d_mm": {"from": 20, "to": 38}}}}
    model_problem({"model": model})
    with pytest.raises(ValueError, match="may_change"):
        model_problem({"model": {**model, "design": {**model["design"], "may_change": {"hole_d_mm": {"from": 20, "to": "38"}}}}})


def test_a_held_library_design_offers_the_study_as_the_optimization_agents_stage_alone_and_last():
    offered = orchestrator.offer("part", True, sized=True)
    names = [a["name"] for a in offered]
    assert names[:2] == ["cad", "optimization"] and names.count("optimization") == 1
    study_entry = offered[1]
    assert study_entry["only_reads"] is False and [t["name"] for t in study_entry["tools"]] == ["size_study"]
    assert "optimization" not in [a["name"] for a in orchestrator.offer("part")], "a part that is no library design is offered no study"
    assert "alone and last" in orchestrator.stages_view("x", "part", sized=True)["part_is_a_design"]

    sentence = "Clamp the spar holes, then find the lightest lightening hole from 20 to 40 mm in steps of 4 mm with a 5 mm web."

    def stage(agents, words):
        return {"agents": agents, "does": "Works the sentence", "words": words, "from_result": False}
    setup = stage(["fea"], ["Clamp the spar holes"])
    studied = stage(["optimization"], ["find the lightest lightening hole from 20 to 40 mm in steps of 4 mm with a 5 mm web"])
    kept = orchestrator.check_stages({"stages": [setup, studied], "question": None}, sentence, "part", True, sized=True)
    assert kept.ok and [s["agents"] for s in kept.stages] == [["fea"], ["optimization"]], kept.reasons
    assert orchestrator.is_study_stage(kept.stages[1]) and not orchestrator.is_shape_stage(kept.stages[1])
    first = orchestrator.check_stages({"stages": [studied, setup], "question": None}, sentence, "part", True, sized=True)
    assert any("comes last" in r for r in first.reasons)
    mixed = orchestrator.check_stages({"stages": [stage(["fea", "optimization"], ["Clamp the spar holes"])], "question": None}, sentence, "part", True,
                                      sized=True)
    assert any("a study of a size is a stage of its own" in r for r in mixed.reasons)
    unsized = orchestrator.check_stages({"stages": [setup, studied], "question": None}, sentence, "part", True)
    assert any("optimization, which is not on offer here" in r for r in unsized.reasons)
