"""The two lists of a coupon's and a plate's plan (ADR-0251): what the run takes of the setup beside the message, and what the message says that
it does not. Made-up plans, held to the planner's own checks."""

import copy
import sys
from pathlib import Path

import pytest

from anisotropy_api import coupon_chosen, coupon_run_lists, planner, setup_tools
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
    assert said.not_used == ["20 mm wide and 1.04 mm thick"]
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
    assert says(said, "stand-in") == ["No load is given: the top grip is moved 1 mm, which the software sets"]
    assert says(said, "standard")[:3] == ["Width 25 mm and length 250 mm, from ASTM D3039/D3039M-17 Table 2 (balanced and symmetric)",
                                          "A tab length of 56 mm in each grip, the software's choice, as ASTM D3039/D3039M-17 Table 2 gives none",
                                          "Strain read over a gauge length of 25 mm, centred on the coupon"]
    none = lists("run it", RUN, content=of(COUPON, length=None, width=None, standard="none"))
    assert not any("D3039" in line for line in says(none, "standard"))
    assert says(none, "stand-in") == ["The length, width and tab length are not given, and the software sets none: the check asks for them"]
    assert "Standard: none, the form's starting value" in says(none, "standard")


def test_an_own_ply_short_of_its_strengths_says_that_no_failure_is_judged():
    own = of(COUPON, library=None, own_E1="150000", own_E2="9000", own_G12="5000", own_nu12="0.3", ply_thickness="0.13")
    said = lists(WIDER, WIDTH, RUN, content=own)
    assert says(said, "stand-in") == ["Not all five strengths of your own ply are given, so no failure is judged"]
    assert "Your own ply material: E1 150000 MPa, E2 9000 MPa, G12 5000 MPa, nu12 0.3, as the setup has it" in says(said, "kept")
    assert not any("criterion" in line for line in says(said, "standard")) and "G13 and G23 taken as your G12, 5000 MPa" in says(said, "standard")


@pytest.mark.parametrize("written", ["[0/90]s", "[0/90/90/0]", "[0₁/90]s"])
def test_the_layup_the_run_has_is_not_listed_however_it_is_written(written):
    assert lists(f"the layup is {written} already, {WIDER}", WIDTH, RUN).not_used == []


@pytest.mark.parametrize("written", ["[0/45]s", "[90/0]s", "[0/90]"])
def test_another_layup_is_listed(written):
    assert any(written in words for words in lists(f"for a {written} coupon {WIDER}", WIDTH, RUN).not_used)


def test_where_0_degrees_points_is_not_listed_where_the_plan_read_it():
    laid = step("layup", "[0/45/-45/90]s", value="[0/45/-45/90]s")
    solve = step("run", "solve it")
    for way in ("along the length", "along x"):
        assert lists(f"Lay the panel up as [0/45/-45/90]s with 0 {way} and solve it.", laid, solve, content=PLATE).not_used == []


@pytest.mark.parametrize("hold,dofs,listed", [("clamped", [3], True), ("clamped", [1, 2, 3, 4, 5, 6], False), ("clamped", [1, 2, 3, 4, 5], False),
                                              ("simply supported", [3], False), ("simply supported", [1, 2, 3, 4, 5, 6], True)])
def test_a_clamp_and_a_free_turn_never_answer_for_each_other(hold, dofs, listed):
    line = {"tool": "hold", "line": planner.setup_tools.held_line("Edge-Left", dofs), "quote": f"The left edge is {hold}",
            "change": {"action": "support", "region": "Edge-Left", "dofs": dofs}}
    held = {**copy.deepcopy(PLATE), "plate": {"supports": [{"region": "Edge-Left", "dofs": dofs, "value": ""}], "loads": [], "regions": []}}
    unused = coupon_run_lists.not_used(f"The left edge is {hold}.", [line], [], held, False, [])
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
    assert "An overhang of 12 mm past each support: half the length less the span" in says(said, "standard")
    assert "The three-point bending coupon: length 96 mm, support span 72 mm, as the setup has it" in says(said, "kept")
    assert "No load is given: the loading nose is moved 1 mm, which the software sets" in says(said, "stand-in")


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
    assert "The coupon: length 96 mm, width 25 mm, as the setup has it" in says(said, "kept") and any("80 mm apart" in words for words in said.not_used)
    offered = lists(ask, *steps, content=four, every=True)  # with every test offered the run takes it
    assert says(offered, "stand-in") == [] and any(line.startswith("The four-point bending coupon") for line in says(offered, "kept"))


@pytest.mark.parametrize("ply,total,listed", [("0.125", "1", False), ("0.125", "0.5", True), ("0.15, 0.3, 0.15, 0.15", "1.5", False), ("0.15, 0.3, 0.15, 0.15", "0.75", True)])
def test_a_stated_total_thickness_is_listed_only_where_the_stack_is_another(ply, total, listed):
    said = lists(f"The stack is {total} mm thick in total. {WIDER}", WIDTH, RUN, content=of(PULLED, ply_thickness=ply))
    assert any(f"{total} mm" in words for words in said.not_used) is listed, said.not_used


@pytest.mark.parametrize("said,quote,listed", [
    ("Use a wet 30 mm wide strip and run it", "Use a wet 30 mm wide strip", ["wet"]),
    ("Use a 30 mm wet strip and run it", "Use a 30 mm wet strip", ["wet"]),
    ("Set a hot wet 30 mm width and run it", "Set a hot wet 30 mm width", ["hot", "wet"]),
    ("Make it a 30 mm wide strip and run it", "Make it a 30 mm wide strip", []),
    ("The new 30 mm width please. run it", "new 30 mm width", []),
])
def test_a_test_condition_beside_a_size_the_run_takes_is_shown(said, quote, listed):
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


OWN = dict(library=None, own_E1="150000", own_E2="9000", own_G12="5000", own_nu12="0.3", ply_thickness="0.13")
ALL_BLANK = dict(length=None, width=None, value=None, control=None)
WOVEN = "agp370-5h-3501-6s"


@pytest.mark.parametrize("rows", [
    {}, ALL_BLANK, {**ALL_BLANK, "units": "in-ksi"}, {**ALL_BLANK, "units": "m-Pa"}, {**ALL_BLANK, "units": "in-psi", "ply_2": None, "symmetric": "no"},
    {**ALL_BLANK, "ply_1": "90", "ply_2": "-90"}, {**ALL_BLANK, "ply_1": "30"}, {"length": None}, {"width": None, "tab_length": "40"}, {"standard": "none"}, {**ALL_BLANK, "standard": "none"},
    OWN, {**OWN, **ALL_BLANK, "ply_2": None}, {"library": WOVEN}, {**ALL_BLANK, "library": WOVEN, "ply_2": None}, {"element_size": "2"}, {"element_size": "1.5"},
    {"test": "open-hole tension", "hole_diameter": "6"}, {**ALL_BLANK, "test": "open-hole tension", "hole_diameter": "6"},
    {"test": "three-point bending", "span": "72", "length": "96", "width": "13", "value": None, "control": None},
    {"test": "three-point bending", "span": "2.8", "length": "4", "width": "0.5", "units": "in-ksi", "overhang": "0"}, {"test": "three-point bending", "span": "40", "overhang": "8"},
    *({"test": "plate", "value": None, "control": None, "length": a, "width": b} for a, b in (("250", "25"), ("300", "200"), ("2000", "8"), ("1", "1"), (None, "25"))),
    {"test": "plate", "element_size": "2.0"}, {"test": "plate", "units": "in-psi", "length": "12", "width": "8", "library": WOVEN}, {**OWN, "test": "plate"},
])
def test_what_the_software_chooses_is_what_the_run_chooses(rows, monkeypatch):
    """Every number a card gives for a blank row is held to the module that chooses it for the run."""
    monkeypatch.setattr(sys, "path", [str(Path(__file__).parents[2] / "fea/src"), *sys.path])
    from anisotropy_fea import intake, tension_input
    content = of(COUPON, **rows)
    values = planner.run_values(content, False)
    complete = tension_input.complete_plate if values.pop("input") == "plate" else tension_input.complete_tension
    built = {b.row: b.value for b in complete(values)[1]}
    mine = coupon_chosen.chosen({k: str(v) for k, v in content["form"].items() if str(v or "").strip()})
    said = {"standard", "width", "length", "tab_length", "strain_length", "value", "overhang", "element_size", "G13", "G23"}
    assert (coupon_chosen.ROUND_THE_HOLE, coupon_chosen.RINGS) == (intake.HOLE_DEFAULTS["circumferential"], intake.HOLE_DEFAULTS["radial_layers"])
    assert mine == {k: v for k, v in built.items() if k in said and not (k == "standard" and v == "none")}


def test_every_line_of_what_the_software_sets_has_its_number():
    said = lists("run it", RUN, content=of(COUPON, length=None, width=None, value=None))
    assert all(any(c.isdigit() for c in line) for line in says(said, "library", "standard", "stand-in") if "criteria" not in line)
    library, = says(said, "library")
    assert "E1 158.5 GPa" in library and "F6 91.15 MPa" in library and "ply thickness 0.1829 mm" in library
    assert "G13 = G12 = 4688 MPa and G23 = E2 / 3 = 2988 MPa, estimated, as the library gives none" in says(said, "standard")
    assert "The maximum stress and Tsai-Hill criteria, all that the ply's strengths allow" in says(said, "standard")


@pytest.mark.parametrize("asked,listed", [("Judge it by Tsai-Wu.", ["Tsai-Wu"]), ("Judge it by Tsai-Hill.", []), ("Does it hold by Tsai-Wu?", ["Tsai-Wu"]), ("Does it hold wet?", ["wet"]), ("Judge it with maximum strain.", ["maximum strain"]),
                                          ("The rate is 2 mm/min.", ["rate is 2 mm/min"]), ("Use a nose of 3 mm radius.", ["nose of 3 mm radius"]), ("Use the Hashin criterion.", ["Hashin"]), ("Use 2 mm elements.", []),
                                          ("Use 1 mm elements.", ["1 mm elements"]), ("It is tested in compression.", ["compression"]), ("It is tested in tension.", []),
                                          ("The plies are 0.183 mm thick.", []), ("The plies are 0.13 mm thick.", ["0.13 mm thick"]), ("The grips hold 56 mm.", []),
                                          ("Lay it up with 4 plies.", []), ("Lay it up with 8 plies.", ["8 plies"]), ("It is a glass coupon.", ["glass"]),
                                          ("Use a safety factor of 1.5.", ["safety factor of 1.5"]), ("It spent years in storage.", [])])
def test_what_the_software_sets_is_held_and_its_absence_is_listed(asked, listed):
    assert lists(f"{asked} {WIDER}", WIDTH, RUN).not_used == listed


@pytest.mark.parametrize("total,said,listed", [("2000", "compression", True), ("2000", "tension", False), ("-2000", "compression", False), ("-2000", "tension", True)])
def test_a_pull_and_a_push_on_a_plates_edge_never_answer_for_each_other(total, said, listed):
    held = copy.deepcopy(PULLED)
    held["plate"]["loads"][0]["total"] = total
    assert (lists(f"The plate is in {said}. {WIDER}", WIDTH, RUN, content=held).not_used == [said]) is listed


def test_the_factors_of_a_worked_out_force_are_held_and_its_sizes_are_not():
    steps = [{"tool": "setting", "line": "Value (mm or N): 1 → 1200 (Value: 15 % × 8 kN = 1200 N)", "quote": "with 15 % of the 8 kN load", "change": {"action": "row", "key": "value", "value": "1200"}},
             {"tool": "setting", "line": "Loading type: displacement → force", "quote": "Pull", "change": {"action": "row", "key": "control", "value": "force"}},
             {"tool": "run", "line": "Run the analysis", "quote": "Run it"}]
    said = planner.with_setup_lists(planner.Planned("proposed", steps=steps, unread=[]), "Pull a [0/45]s coupon of 0.13 mm plies with 15 % of the 8 kN load. Run it.", COUPON)
    assert said.not_used == ["[0/45]s", "coupon of 0.13 mm plies"]


def test_a_row_that_holds_the_forms_starting_value_is_never_said_to_be_as_the_setup_has_it():
    said = lists(WIDER, WIDTH, RUN, content=of(PULLED, element_size="2.0", standard="none"))
    assert "Element size: 2.0 mm, the form's starting value" in says(said, "standard")
    assert not any("lement size" in line for line in says(said, "kept"))
