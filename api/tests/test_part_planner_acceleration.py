"""The part planner sets an acceleration of the walls' own mass, in g or m/s², and a mass fastened on as that mass times it at its point
(ADR-0171 amendment 22, FINDINGS part 2: a crash case in g with a mass in kg was not set up, and the engineer was asked for the load
they gave). On the made-up skin panel (200 by 80 mm, flat, side A facing +z), never on a practice problem."""

from __future__ import annotations

import pytest
from test_part_planner import checked, offer, plan, step

from anisotropy_api import part_planner as pp
from part_check import checker, empty

LAYUP = step("layup", "Lay up IM7/8552 [0/90]2s on the panel", walls=["W1"], material="im7-8552", layup="[0/90]2s")
CLAMP = step("hold", "clamp the end at x = 0 mm", edges=["end-x-low"], holds="clamped")
SHOCK = "a shock of 12 g acts normal to the panel, its own mass included"
GAUGE = "a 0.25 kg gauge is bonded at the middle of the end at x = 200 mm"


def _shock(**changed) -> dict:
    given = dict(walls=["W1"], value="12", unit="g", direction="-z", quantities=[{"what": "mass", "text": "0.25 kg"}],
                 edges=["end-x-high"])
    given.update(changed)
    return step("acceleration", f"{SHOCK}; {GAUGE}", **given)


def _planned(*steps):
    sentence = ", ".join(s["quote"] for s in steps if s["tool"] != "solve") + (", solve" if any(s["tool"] == "solve" for s in steps) else "")
    return checked(plan(*steps), sentence)


def test_a_shock_in_g_normal_to_the_panel_with_a_gauge_bonded_on_is_its_own_mass_accelerated_and_the_gauge_a_force_at_its_place():
    out = _planned(LAYUP, CLAMP, _shock(), step("solve", "solve"))
    assert out.ok, out.reasons
    change = {k: v for k, v in out.steps[2]["change"].items() if k != "effect"}
    a = 12 * 9.80665
    assert change["action"] == "acceleration" and change["walls"] == ["W1"]
    assert change["acceleration_m_s2"] == pytest.approx([0, 0, -a])
    (gauge,) = change["masses"]
    assert gauge["wall"] == "W1" and gauge["at_mm"] == pytest.approx([200, 40, 0]) and gauge["mass_kg"] == pytest.approx(0.25)
    assert gauge["force_N"] == pytest.approx([0, 0, -0.25 * a])
    line = out.steps[2]["line"]
    assert line.startswith("An acceleration of 12 g (117.68 m/s²) normal to W1 (-z) on the own mass of"), line
    assert "the 0.25 kg fastened at the middle of the end at x = 200 mm" in line and "a force of 29.42 N there" in line, line
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    assert setup["loads"] == [{"id": "L1", "is": "acceleration", "on": ["W1"], "acceleration_m_s2": pytest.approx([0, 0, -a])},
                              {"id": "L2", "is": "point force", "wall": "W1", "at_mm": pytest.approx([200, 40, 0]),
                               "force_N": pytest.approx([0, 0, -0.25 * a])}]
    assert checker(offer("skin-panel-surface").nameless_map, setup)["state"] == "ready"


def test_an_acceleration_again_takes_the_place_of_the_one_its_walls_had_and_an_unload_of_the_wall_takes_it_off():
    out = _planned(LAYUP, CLAMP, _shock(), step("solve", "solve"))
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(out.steps))
    again, effects = pp.change_part_setup(setup, [{"action": "acceleration", "walls": ["W1"], "acceleration_m_s2": [0, 0, -9.80665],
                                                   "masses": []}])
    assert [load["is"] for load in again["loads"]] == ["point force", "acceleration"] and effects[0]["emptied"] == ["L1"]
    gone, _ = pp.change_part_setup(again, [{"action": "unload", "on": [], "walls": ["W1"]}])
    assert gone["loads"] == []


@pytest.mark.parametrize(("changed", "said"), [
    ({"unit": "m/s^2"}, "does not write 12 with m/s^2 beside it"),
    ({"direction": "-x"}, "does not say which way the acceleration acts"),
    ({"quantities": [{"what": "mass", "text": "0.5 kg"}]}, "0.5 is not a number the sentence writes"),
    ({"edges": ["hole-W1-H1"]}, "a mass is fastened at a point"),
    ({"quantities": [{"what": "height", "text": "0.25 kg"}]}, "it takes only a mass fastened on"),
])
def test_an_acceleration_or_a_mass_the_sentence_does_not_give_so_is_refused(changed, said):
    out = _planned(LAYUP, CLAMP, _shock(**changed), step("solve", "solve"))
    assert not out.ok and any(said in reason for reason in out.reasons), out.reasons


def test_gravity_acts_down_and_a_weight_given_with_no_sense_is_not_pushed_up():
    weight = step("acceleration", "the panel hangs under its own weight, 1 g", walls=["W1"], value="1", unit="g", direction="+z")
    out = _planned(LAYUP, CLAMP, weight, step("solve", "solve"))
    assert not out.ok and any("gravity and a weight act down" in r for r in out.reasons), out.reasons
    down = _planned(LAYUP, CLAMP, step("acceleration", "the panel hangs under its own weight, 1 g", walls=["W1"], value="1", unit="g",
                                       direction="-z"), step("solve", "solve"))
    assert down.ok, down.reasons
    assert down.steps[2]["line"].startswith("An acceleration of 1 g (9.80665 m/s²) down (-z) on the own mass of"), down.steps[2]["line"]


def test_a_mass_hung_at_a_corner_is_its_weight_down_at_that_point():
    hang = step("point_force", "a 2 kg bag hangs from the corner at x = 200 mm, y = 80 mm", walls=["W1"],
                at=["200 mm", "80 mm", "0"], value="2", unit="kg", direction="-z")
    out = _planned(LAYUP, CLAMP, hang, step("solve", "solve"))
    assert out.ok, out.reasons
    change = {k: v for k, v in out.steps[2]["change"].items() if k != "effect"}
    assert change == {"action": "point force", "wall": "W1", "at_mm": [200.0, 80.0, 0.0], "force_N": pytest.approx([0, 0, -2 * 9.80665])}
    assert out.steps[2]["line"].startswith("A force of 2 kg's weight (19.6133 N)"), out.steps[2]["line"]
    up = _planned(LAYUP, CLAMP, step("point_force", hang["quote"], walls=["W1"], at=["200 mm", "80 mm", "0"], value="2", unit="kg",
                                     direction="+z"), step("solve", "solve"))
    assert not up.ok and any("its weight, which acts down" in r for r in up.reasons), up.reasons
