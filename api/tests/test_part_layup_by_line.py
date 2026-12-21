"""A part's layup listed one ply to a line by its fibre axis and its own thickness (ADR-0171 amendment 27), made-up statements only."""
from __future__ import annotations

from test_part_planner import TAPE, checked, plan, step
from anisotropy_api import part_planner as pp
from part_check import empty

LINES = "layer A: parallel to y, 0.25 mm\nlayer B: parallel to x, 0.5 mm\nlayer C: parallel to x, 0.4 mm"
ASK = ("A skin of our tape, E1 = 150 GPa, E2 = 9 GPa, G12 = 5 GPa, nu12 = 0.3. Its layers, counted from the underside up:\n" + LINES
       + "\nclamp the end at x = 0, push the corner at x = 200 mm, y = 80 mm, z = 0 up with 50 N and solve")


def layup_plan(lines: str = LINES) -> dict:
    return plan(step("material", "of our tape, E1 = 150 GPa, E2 = 9 GPa, G12 = 5 GPa, nu12 = 0.3", quantities=TAPE),
                step("layup", lines, walls=["all"], material="stated", layup=lines),
                step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                step("point_force", "push the corner at x = 200 mm, y = 80 mm, z = 0 up with 50 N", walls=["W1"],
                     at=["200 mm", "80 mm", "0"], value="50", unit="N", direction="+z"),
                step("solve", "solve"))


def test_a_list_of_plies_by_fibre_axis_and_own_thickness_is_laid_from_side_a_with_each_ply_its_own():
    out = checked(layup_plan(), ASK)
    assert out.ok, out.reasons
    layup = out.steps[1]
    # the panel's side A faces +z: a list from the underside is turned over, each ply keeping its own thickness
    assert layup["change"]["angles"] == [0.0, 0.0, 90.0]
    assert layup["change"]["thicknesses_mm"] == [0.4, 0.5, 0.25]
    assert "read ply by ply from the list's fibre axes" in layup["line"] and "0.4 / 0.5 / 0.25 mm, ply by ply" in layup["line"]
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    plies = setup["regions"][0]["plies"]
    assert [(p["angle_degrees"], p["thickness_mm"]) for p in plies] == [(0.0, 0.4), (0.0, 0.5), (90.0, 0.25)]
    assert setup["regions"][0]["zero_degrees"] == [1.0, 0.0, 0.0]


def test_a_list_with_no_face_named_that_differs_turned_over_is_asked_not_guessed():
    out = checked(layup_plan(), ASK.replace(", counted from the underside up", ""))
    assert not out.ok and any("without the face the list starts at" in r for r in out.reasons), out.reasons
