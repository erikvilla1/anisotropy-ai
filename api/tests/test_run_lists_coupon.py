"""The two lists of a coupon's and a plate's plan (ADR-0251): what the run takes of the setup beside the message, and what the message says that
it does not. Made-up plans, held to the planner's own checks."""

import copy

import pytest

from anisotropy_api import planner
from test_planner import COUPON, PLATE, PULLED, plan, step


def lists(ask: str, *steps, content: dict | None = None, unread=(), every: bool = False) -> planner.Planned:
    content = copy.deepcopy(content or COUPON)
    checked = planner.check_plan(plan(*steps, unread=unread), ask, content, None, every)
    assert checked.ok, checked.reasons
    made = planner.Planned("proposed", steps=checked.steps, unread=checked.unread, cases=checked.cases, case=checked.case)
    held, before = copy.deepcopy(content), copy.deepcopy(checked.steps)
    said = planner.with_setup_lists(made, ask, content, every)
    assert (content, said.steps) == (held, before)  # nothing of the setup or of the plan moves (VR-101)
    return said


def says(said: planner.Planned, *how: str) -> list[str]:
    return [u["says"] for u in said.also_uses if not how or u["how"] in how]


def of(content: dict, **rows) -> dict:
    form = {k: v for k, v in {**content["form"], **rows}.items() if v is not None}
    return {**copy.deepcopy(content), "form": form}


RUN = step("run", "run it")
WIDER = "set the width to 30 mm and run it"
WIDTH = step("size", "set the width to 30 mm", key="width", value="30", unit="mm")


def test_a_size_inside_a_worked_out_force_that_the_coupon_does_not_have_is_listed():
    ask = "A strip 20 mm wide and 1.04 mm thick is pulled to a mean stress of 90 MPa. Run it."
    inputs = [{"name": "stress", "value": "90", "unit": "MPa"}, {"name": "width", "value": "20", "unit": "mm"}, {"name": "thickness", "value": "1.04", "unit": "mm"}]
    steps = [{"tool": "setting", "line": "Value (mm or N): 1 → 1872 (Value: 90 MPa × 20 mm × 1.04 mm = 1872 N)", "quote": "mean stress of 90 MPa",
              "change": {"action": "row", "key": "value", "value": "1872"}, "inputs": inputs},
             {"tool": "setting", "line": "Loading type: displacement → force", "quote": "pulled", "change": {"action": "row", "key": "control", "value": "force"}},
             {"tool": "run", "line": "Run the analysis", "quote": "Run it"}]
    said = planner.with_setup_lists(planner.Planned("proposed", steps=steps, unread=[]), ask, COUPON)
    assert said.not_used == ["strip 20 mm wide and 1.04 mm thick"]
    assert "The unnotched tension coupon: length 250 mm, width 25 mm, as the setup has it" in says(said, "kept")
    same = planner.with_setup_lists(planner.Planned("proposed", steps=steps, unread=[]), ask, of(COUPON, width="20", ply_thickness="0.26"))
    assert same.not_used == []


def test_the_size_the_layup_the_ply_and_the_load_kept_from_the_setup_are_listed():
    said = lists(WIDER, WIDTH, RUN)
    assert says(said, "kept") == ["The unnotched tension coupon: length 250 mm, as the setup has it", "Layup, bottom ply first: [0/90]s, as the setup has it",
                                  "Ply material IM7 / 8552, as the setup has it", "Load: the top grip moved 1 mm, as the setup has it"]
    assert said.not_used == []


def test_a_load_the_plan_left_out_is_listed_beside_the_one_kept():
    said = lists("pull it with 3 kN and run it", step("setting", "pull it with 3 kN", key="control", value="force"), RUN)
    assert said.not_used == ["3 kN"] and "Load: 1 N, a force, as the setup has it" in says(said, "kept")


def test_a_coupon_with_no_size_says_its_test_and_what_the_software_sets():
    said = lists("run it", RUN, content=of(COUPON, length=None, width=None, value=None))
    assert "Test: unnotched tension, as the setup has it" in says(said, "kept")
    assert says(said, "stand-in") == ["No load is given: the top grip is moved the small amount the software chooses"]
    assert any("ASTM D3039" in line for line in says(said, "standard"))
    assert not any("ASTM D3039" in line for line in says(lists("run it", RUN, content=of(COUPON, length=None, width=None, standard="none")), "standard"))


def test_an_own_ply_short_of_its_strengths_says_that_no_failure_is_judged():
    own = of(COUPON, library=None, own_E1="150000", own_E2="9000", own_G12="5000", own_nu12="0.3", ply_thickness="0.13")
    said = lists(WIDER, WIDTH, RUN, content=own)
    assert says(said, "stand-in") == ["Not all five strengths of your own ply are given, so no failure is judged"]
    assert "Your own ply material: E1 150000 MPa, E2 9000 MPa, G12 5000 MPa, nu12 0.3, as the setup has it" in says(said, "kept")
    assert not any("criterion" in line for line in says(said, "standard")) and "G13 and G23 taken as your G12" in says(said, "standard")


@pytest.mark.parametrize("written", ["[0/90]s", "[0/90/90/0]", "[0₁/90]s"])
def test_the_layup_the_run_has_is_not_listed_however_it_is_written(written):
    assert lists(f"the layup is {written} already, {WIDER}", WIDTH, RUN).not_used in ([], ["already"])


@pytest.mark.parametrize("written", ["[0/45]s", "[90/0]s", "[0/90]"])
def test_another_layup_is_listed(written):
    assert any(written in words for words in lists(f"for a {written} coupon {WIDER}", WIDTH, RUN).not_used)


def test_where_0_degrees_points_is_listed_only_where_the_plan_did_not_read_it():
    laid = step("layup", "[0/45/-45/90]s", value="[0/45/-45/90]s")
    solve = step("run", "solve it")
    for way in ("along the length", "along x"):
        assert lists(f"Lay the panel up as [0/45/-45/90]s with 0 {way} and solve it.", laid, solve, content=PLATE).not_used == []
    kept = lists("The angles are counted from the x axis. Set the width to 30 mm and run it", step("size", "Set the width to 30 mm", key="width", value="30", unit="mm"),
                 RUN, content=PLATE, unread=[])
    assert any("angles" in words or "x" in words.split() for words in kept.not_used), kept.not_used


@pytest.mark.parametrize("hold,dofs,listed", [("clamped", [3], True), ("clamped", [1, 2, 3, 4, 5, 6], False), ("clamped", [1, 2, 3, 4, 5], False),
                                              ("simply supported", [3], False), ("simply supported", [1, 2, 3, 4, 5, 6], True)])
def test_a_clamp_and_a_free_turn_never_answer_for_each_other(hold, dofs, listed):
    line = {"tool": "hold", "line": planner.setup_tools.held_line("Edge-Left", dofs), "quote": f"The left edge is {hold}",
            "change": {"action": "support", "region": "Edge-Left", "dofs": dofs}}
    from anisotropy_api import coupon_run_lists
    unused = coupon_run_lists.not_used(f"The left edge is {hold}.", [line], [], PLATE, False, [])
    assert bool(unused) is listed, unused


def test_a_plates_kept_hold_and_load_are_listed():
    said = lists(WIDER, WIDTH, RUN, content=PULLED)
    kept = says(said, "kept")
    assert any(line.startswith("Edge-Bottom: fixed (encastre)") for line in kept) and any(line.startswith("Edge-Top: force of 2000 N along y") for line in kept)


def test_a_plan_that_runs_nothing_uses_nothing():
    said = lists("set the width to 30 mm for the wet coupons at 82 °C", WIDTH)
    assert said.also_uses == [] and any("82 °C" in words for words in said.not_used)


def test_a_setup_in_inches_says_its_own_units():
    said = lists("set the width to 1.5 in and run it", step("size", "set the width to 1.5 in", key="width", value="1.5", unit="in"), RUN,
                 content=of(COUPON, units="in-ksi", length="10", width="1", value="0.04"))
    assert "The unnotched tension coupon: length 10 in, as the setup has it" in says(said, "kept") and said.not_used == []


def test_a_bending_coupon_says_its_span_and_no_overhang_the_blank_form_holds():
    said = lists(WIDER, WIDTH, RUN, content=of(COUPON, test="three-point bending", span="72", overhang="0", length="96", value=None, control=None))
    assert "The three-point bending coupon: length 96 mm, support span 72 mm, as the setup has it" in says(said, "kept")
    assert "No load is given: the loading nose is moved the small amount the software chooses" in says(said, "stand-in")


def test_a_hole_kept_from_the_setup_is_listed():
    said = lists(WIDER, WIDTH, RUN, content=of(COUPON, test="open-hole tension", hole_diameter="6"))
    assert any("hole diameter 6 mm" in line for line in says(said, "kept"))


def test_a_test_the_run_does_not_take_is_never_named_as_the_runs():
    """A setup whose test is not on offer is sent as a tension strip: the card says so, and what the message says of the bending is not used."""
    four = of(COUPON, test="four-point bending", span="80", load_span="40", overhang="8", length="96", value="200", control="force")
    ask = "It rests on two supports 80 mm apart and two noses push it with 300 N. Run it"
    steps = (step("setting", "push it with 300 N", key="value", value="300", unit="N"), step("run", "Run it"))
    said = lists(ask, *steps, content=four)
    assert says(said, "stand-in") == ["The setup's test is four-point bending, and this run does not take it: it is run as an unnotched tension coupon, "
                                      "without the support span 80 mm, overhang 8 mm and the loading span 40 mm"]
    assert "The coupon: length 96 mm, width 25 mm, as the setup has it" in says(said, "kept") and any("supports 80 mm apart" in words for words in said.not_used)
    offered = lists(ask, *steps, content=four, every=True)  # with every test offered the run takes it
    assert says(offered, "stand-in") == [] and any(line.startswith("The four-point bending coupon") for line in says(offered, "kept"))


@pytest.mark.parametrize("ply,total,listed", [("0.125", "1", False), ("0.125", "0.5", True), ("0.15, 0.3, 0.15, 0.15", "1.5", False), ("0.15, 0.3, 0.15, 0.15", "0.75", True)])
def test_a_stated_total_thickness_is_listed_only_where_the_stack_is_another(ply, total, listed):
    said = lists(f"The stack is {total} mm thick in total. {WIDER}", WIDTH, RUN, content=of(PULLED, ply_thickness=ply))
    assert any(f"{total} mm" in words for words in said.not_used) is listed, said.not_used


@pytest.mark.parametrize("said,quote,listed", [
    ("Use a wet 30 mm wide strip and run it", "Use a wet 30 mm wide strip", ["wet"]),
    ("Use a 30 mm wet strip and run it", "Use a 30 mm wet strip", ["wet strip"]),
    ("Set a hot wet 30 mm width and run it", "Set a hot wet 30 mm width", ["hot wet"]),
    ("Make it a 30 mm wide strip and run it", "Make it a 30 mm wide strip", []),
    ("The new 30 mm width please. run it", "new 30 mm width", []),
])
def test_a_word_beside_a_size_the_run_takes_is_shown_where_it_says_something_of_its_own(said, quote, listed):
    assert lists(said, step("size", quote, key="width", value="30", unit="mm"), RUN).not_used == listed


@pytest.mark.parametrize("load,value,unit", [("5 kN", "5", "kN"), ("5000 N", "5000", "N")])
def test_the_unit_of_a_load_the_run_takes_is_no_name_of_the_number_after_it(load, value, unit):
    said = f"Pull it with {load} at 82 °C and run it"
    steps = (step("setting", f"Pull it with {load}", key="control", value="force"), step("setting", f"with {load}", key="value", value=value, unit=unit), RUN)
    assert lists(said, *steps).not_used == ["82 °C"]


@pytest.mark.parametrize("how,listed", [("by a cyclic 2 mm stroke", ["cyclic"]), ("2 mm cyclically", ["cyclically"]), ("2 mm", [])])
def test_how_a_load_is_put_on_is_shown_where_the_run_does_not_take_it(how, listed):
    said = f"Move the top grip {how}. run it"
    assert lists(said, step("setting", f"Move the top grip {how}", key="value", value="2", unit="mm"), RUN).not_used == listed
