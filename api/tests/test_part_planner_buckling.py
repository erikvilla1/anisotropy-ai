"""Buckling asked in words on a part (ADR-0171 amendment 11): a buckling step stands in place of the solve, carried to the page as its
solve with the setup's analysis set to buckling; the setup is checked with its buckling; the step stands on the sentence's own words for
buckling; the static check's service says it finds buckling when asked. On a made-up panel, 200 by 80 mm (`skin-panel-surface`), never
on a practice problem."""

from __future__ import annotations

from test_part_planner import PANEL_PLAN, checked, plan, step

from anisotropy_api import part_planner as pp
from anisotropy_api import part_services

ASK = ("Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, push the end at x = 200 with 2 kN and find the load it "
       "buckles at")
CHANGES = [PANEL_PLAN["steps"][0], PANEL_PLAN["steps"][1],
           step("force", "push the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="-x")]


def test_buckling_asked_is_a_buckling_step_carried_as_the_solve_with_its_analysis():
    raw = plan(*CHANGES, step("buckling", "find the load it buckles at"),
               step("answer", "find the load it buckles at", question="At what load does it buckle?"), service="static_check")
    out = checked(raw, ASK)
    assert out.ok and out.question is None, out.reasons
    solve = next(s for s in out.steps if s["tool"] == "solve")
    assert solve["analysis"] == "buckling"
    assert solve["line"].startswith("Solve the part, then find the 4 lowest factors on its loads that buckle it")
    assert "a real part can buckle at a lower load" in solve["line"]
    assert [s["tool"] for s in out.steps][-3:] == ["check", "solve", "answer"]
    assert not any("analysis" in s for s in out.steps if s is not solve)
    assert pp.buckling_setup({"schema": "x", "loads": []}) == {"schema": "x", "loads": [], "analysis": "buckling", "modes": 4}


def test_a_buckling_step_beside_another_run_or_without_the_words_for_it_is_refused():
    both = plan(*CHANGES, step("solve", "find the load it buckles at"), step("buckling", "find the load it buckles at"))
    out = checked(both, ASK)
    assert not out.ok and any("buckling step solves the part and then finds its buckling" in r for r in out.reasons)
    plain = ASK.replace("find the load it buckles at", "solve it")
    out = checked(plan(*CHANGES, step("buckling", "solve it")), plain)
    assert not out.ok and any("the sentence asks for no buckling" in r for r in out.reasons)


def test_a_setup_not_ready_is_asked_back_for_its_buckling():
    ask = "clamp the end at x = 0, push the end at x = 200 with 2 kN and find its buckling load"
    raw = plan(CHANGES[1], CHANGES[2], step("buckling", "find its buckling load"))
    out = checked(raw, ask)
    assert out.question is not None and out.question.startswith("The setup is not ready to find its buckling:")
    assert out.question.endswith("What should be added before the buckling?")


def test_buckling_is_the_static_checks_on_offer_and_a_tool_of_the_planner():
    assert "buckle the part" in part_services.BY_ID["static_check"].answers
    assert "buckling" in pp.TOOLS
    assert "buckling" in pp.RUNS
