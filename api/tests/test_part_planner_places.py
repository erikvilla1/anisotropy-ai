"""A place the sentence names in words, and the solve's words (ADR-0171 amendment 12): a probe at the middle of a wall's end or edge
("how far the loaded end of the stiffener moves"), and a study's line that does not say it is no mesh study. On the made-up stiffened
skin (`stiffened-skin-surfaces`, a 200 by 100 mm skin with a 30 mm stiffener standing on its middle), never on a practice problem."""

from __future__ import annotations

from test_part_planner import checked, plan, step

from anisotropy_api import part_planner as pp

PART = "stiffened-skin-surfaces"
LAYUP = step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s")
CLAMP = step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped")
PUSH = step("pressure", "press the skin with 5 kPa on side A", walls=["W1"], value="5", unit="kPa", side="side_a")
ASK = ("Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, press the skin with 5 kPa on side A, solve and tell me how far "
       "the free end of the stiffener moves")


def test_a_point_named_by_a_walls_end_is_read_at_the_middle_of_that_edge():
    raw = plan(LAYUP, CLAMP, PUSH, step("probe", "how far the free end of the stiffener moves", walls=["W2"], edges=["end-x-high"]),
               step("solve", "solve"), step("answer", "tell me how far the free end of the stiffener moves",
                                                 question="How far does the free end of the stiffener move?"))
    out = checked(raw, ASK, PART)
    assert out.ok, out.reasons
    probe = next(s for s in out.steps if s["tool"] == "probe")
    assert probe["change"] == {"action": "probe", "wall": "W2", "at_mm": [200.0, 50.0, 15.0], "effect": probe["change"]["effect"]}
    assert probe["line"].startswith("Read the middle of ") and "edge at the end at x = 200 mm (200, 50, 15 mm)" in probe["line"]


def test_an_edge_group_holding_no_or_several_edges_of_the_wall_is_refused_with_why():
    none = plan(LAYUP, CLAMP, PUSH, step("probe", "how far the free end of the stiffener moves", walls=["W2"], edges=["end-y-low"]),
                step("solve", "solve"))
    out = checked(none, ASK, PART)
    assert not out.ok and any("none of W2's edges is in the end at y = 0 mm" in r for r in out.reasons)
    several = plan(LAYUP, CLAMP, PUSH, step("probe", "how far the free end of the stiffener moves", walls=["W1"], edges=["end-z-low"]),
                   step("solve", "solve"))
    out = checked(several, ASK, PART)
    assert not out.ok and any("W1 has 4 edges in the end at z = 0 mm" in r for r in out.reasons)


def test_a_studys_line_says_what_the_model_leaves_out_but_not_that_it_is_no_mesh_study():
    line = pp.study_line({"criterion": "max_stress"})
    assert line.endswith("Static and linear only: no buckling or large displacement")
    assert "mesh study" not in line.split(". ", 1)[1]
