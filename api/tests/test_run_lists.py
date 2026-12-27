"""What the sentence says that the run does not hold (`run_lists.not_used`, ADR-0251 and its amendment 1), on parts' plans as `check_part_plan` keeps them."""

from __future__ import annotations

import copy

import pytest

from anisotropy_api import part_run_lists, run_lists

from test_part_planner import PANEL_PLAN, checked, offer, plan, step

HEAD = "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and "


def left(raw: dict, ask: str) -> list[str]:
    out = checked(raw, ask)
    assert out.ok, out.reasons
    return part_run_lists.not_used(ask, out.steps, [u["quote"] for u in out.unread], offer("skin-panel-surface"))


@pytest.mark.parametrize("tail, said", [
    ("solve", []),
    ("solve it with a safety factor of 1.5", ["safety factor of 1.5"]),
    ("solve for its natural frequencies", ["natural frequencies"]),
    ("solve for the interlaminar shear stress at the free edge", []),  # words with no number and no named choice are never listed
    ("solve it at 82 degC wet", ["82 degC wet"]),
    ("solve with the part heated by 50 degC", ["50 degC"]),
    ("solve with 0.5 mm elements at the free edge", ["0.5 mm elements"]),
    ("solve for the fatigue life at 10000 cycles", ["fatigue", "10000 cycles"]),
])
@pytest.mark.parametrize("quoted", ["whole", "short"])
def test_numbers_and_named_choices_the_run_never_receives_are_listed_whether_or_not_the_run_quotes_them(tail, said, quoted):
    quote = tail if quoted == "whole" else "solve it" if tail.startswith("solve it") else "solve"
    found = left(plan(*PANEL_PLAN["steps"][:3], step("solve", quote)), HEAD + tail)
    assert len(found) == len(said) and all(words in shown for words, shown in zip(said, found)), found


def test_a_number_received_as_another_quantity_is_not_received():
    """2 kN is sent; 2 mm is not."""
    assert left(plan(*PANEL_PLAN["steps"][:3], step("solve", "solve with 2 mm elements")), HEAD + "solve with 2 mm elements") == ["2 mm elements"]


def test_a_number_the_sentence_sets_aside_is_not_listed():
    ask = HEAD.replace("2 kN", "2 kN, not 3 kN,") + "solve"
    assert left(plan(*PANEL_PLAN["steps"][:2], step("force", "pull the end at x = 200 with 2 kN", edges=["end-x-high"], value="2", unit="kN",
                                                     direction="+x"), step("solve", "solve")), ask) == []


def test_what_the_plan_lists_as_not_read_is_not_said_twice():
    ask = HEAD + "solve for its natural frequencies"
    raw = plan(*PANEL_PLAN["steps"][:3], step("solve", "solve"), unread=[{"quote": "natural frequencies", "reason": "not_offered"}])
    assert left(raw, ask) == []


@pytest.mark.parametrize("tail, said", [
    # units written another way, lengths of the part and words the steps take: nothing to say
    (" and solve. The panel is 200 mm long and 80 mm wide.", []),
    (" and solve for first ply failure", []),
    (" and solve. Allowables are B-basis.", []),
    # a word of what the line says the run leaves out is not a word of what it does
    (" and solve it for buckling", ["buckling"]),
    (" and solve, large displacements on", ["large displacements"]),
    # a criterion the plan never set, a ply thickness it left out, a stop between a unit and the next word
    (" and solve using Tsai-Wu", ["Tsai-Wu"]),
    (" and solve. Each ply is 0.0075 in thick.", ["ply is 0.0075 in thick"]),
    (". Wet, 180 °F service. Solve", ["Wet", "180 °F service"]),
    (" and solve. The load is cyclic.", ["cyclic"]),
    (" and solve. The deflection must stay under 3 mm.", ["3 mm"]),
    (" and solve. A second force of 500 N pushes the middle down.", ["second force of 500 N"]),
])
def test_what_stands_outside_every_quote(tail, said):
    assert left(plan(*PANEL_PLAN["steps"][:3], step("solve", "Solve" if "Solve" in tail else "solve")), HEAD.removesuffix(" and ") + tail) == said


@pytest.mark.parametrize("a, b", [("3 in-lb", "3 lbf·in"), ("3 inch-pounds", "338.9545 N·mm"), ("4 N/mm", "4 N per mm of width"), ("50 lbf/in", "50 lb/in"),
                                  ("78 kJ/m2", "78 N/mm"), ("5 mil", "0.005 in"), ("2 kN-m", "2000 N·m"), ("30 lbf/in^2", "30 psi"), ("82 deg C", "82 °C")])
def test_one_value_in_two_ways_of_writing_its_unit_is_one_value(a, b):
    one, two = run_lists.values_of(a)[0], run_lists.values_of(b)[0]
    assert one.is_one(two, run_lists.account._SAME), (one, two)


@pytest.mark.parametrize("a, b", [("10 in all", "10 in"), ("71 in-plane", "71 in"), ("2 kN", "2 kN/m"), ("3 N·m", "3 N/m"), ("82 mm", "82 °C")])
def test_two_quantities_are_never_one_value(a, b):
    assert not run_lists.values_of(a)[0].is_one(run_lists.values_of(b)[0], run_lists.account._SAME)


def test_a_heading_gives_its_unit_to_the_list_after_it():
    assert {(v.of, int(v.size)) for v in run_lists.values_of("Strengths in MPa: 1080 fibre tension, 71 in-plane shear")} == {("Pa", 1080 * 10**6), ("Pa", 71 * 10**6)}


def test_a_phrase_ends_at_its_last_unused_word():
    """The first card said "0.0075 in plies on all walls", though all the walls are laid up."""
    ask = "Lay up IM7/8552 [0/90]2s with 0.0075 in plies on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve"
    raw = plan(step("layup", "Lay up IM7/8552 [0/90]2s", walls=["all"], material="im7-8552", layup="[0/90]2s"), *PANEL_PLAN["steps"][1:3], step("solve", "solve"))
    out = checked(raw, ask)
    assert out.ok, out.reasons
    assert part_run_lists.not_used(ask, out.steps, [], offer("skin-panel-surface")) == ["0.0075 in plies"]


@pytest.mark.parametrize("tail, said", [
    # an equal number the run holds for something else does not hold an element size or a factor
    (" and solve with 8 mm elements", ["8 mm elements"]),
    (" and solve with an element size of 200 mm", ["element size of 200 mm"]),
    (" and solve with a factor of safety of 2", ["factor of safety of 2"]),
    # a temperature keeps its sign, and is one value in either scale
    (" at -55 °C and solve", ["-55 °C"]),
    (" at -67 °F and solve it hot/wet", ["-67 °F", "hot/wet"]),
    # a bending asked of a part that is only pulled, a count with its whole noun
    (" and solve in three-point bending", ["bending"]),
    (" and solve with 3 load cases", ["3 load cases"]),
    (" and solve with 4 plies of E-glass on top", ["4 plies", "E-glass"]),
    # how the part is loaded, where the run pulls it, and never a strength or a failure "in compression"
    (". The panel works in tension. Solve", []),
    (". It must not fail in compression. Solve", []),
    # a result asked for by the name of a load, and the same word for a load
    (" and solve. The shear in the lower ply matters.", []),
    (" and solve. The shear on the top edge is left out.", ["shear"]),
    (" and solve. Axis 3 runs through the thickness.", []),
    # families of materials: IM7 is carbon
    (". The panel is a carbon laminate. Solve", []),
    (". The panel is a glass laminate. Solve", ["glass"]),
    (". It is an aluminium panel. Solve", ["aluminium"]),
    # what holds or drives the part is not its material, and a word that is no choice is never listed
    (". The steel frame takes the clamp. Solve", []),
    (" slowly in the test machine and solve overnight please", []),
    # the end condition the run has, and one it does not
    (" and solve. The other sides are pinned.", ["pinned"]),
    (" and solve. The end at x = 0 is built in.", []),
])
def test_only_numbers_and_named_choices_are_listed(tail, said):
    assert left(plan(*PANEL_PLAN["steps"][:3], step("solve", "Solve" if "Solve" in tail else "solve")), HEAD.removesuffix(" and ") + tail) == said


@pytest.mark.parametrize("a, b, same", [("-55 °C", "-67 °F", True), ("82.2222 °C", "180 °F", True), ("-55 °C", "55 °C", False), ("cooled by 180 °F", "100 °C", False),
                                        ("20 °C", "293.15 K", True)])
def test_temperatures_are_compared_on_one_scale_with_their_sign(a, b, same):
    one, two = run_lists.values_of(a), run_lists.values_of(b)
    assert one[0].is_one(two[0], run_lists.account._SAME) is same


def test_what_the_other_list_says_the_run_takes_is_held():
    held = "A pull of 3 kN (+x) on the end at x = 200 mm, kept from before"
    assert run_lists.not_used("With the 3 kN pull, solve", []) == ["3 kN pull"]
    assert run_lists.not_used("With the 3 kN pull, solve", [], holds=[held]) == []


@pytest.mark.parametrize("beside,listed", [("at -55 °C", "-55 °C"), ("at −55 °C and dry", "−55 °C"), ("±5 %", "±5 %"), ("± 5 %", "± 5 %"), ("every 2 s", "2 s"), ("at 82 °C", "82 °C")])
def test_a_condition_after_a_load_keeps_its_sign_and_is_no_number_of_the_layup(beside, listed):
    """The panel is laid up [0/90]2s and pulled with 2 kN: neither is the 2 of "every 2 s"."""
    steps = copy.deepcopy(PANEL_PLAN["steps"][:3])
    steps[2]["quote"] = "with 2 kN"
    ask = HEAD.replace("with 2 kN", f"with 2 kN {beside}") + "solve"
    assert left(plan(*steps, step("solve", "solve")), ask) == [listed]
