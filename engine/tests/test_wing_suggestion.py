"""One change to try after a wing's result (ADR-0165): written rules offer ply changes for the check that governs, each is worked on a
copy by the hand calculation, and the founder's rule picks one: a failing wing the lightest change that makes it pass, a passing wing
the most margin per unit of mass added."""

import copy
import tomllib
from pathlib import Path

import pytest

from anisotropy_engine.library import library_material
from anisotropy_engine.wing.changes import PlyChange, change_wing
from anisotropy_engine.wing.suggestion import LEAST_RISE, STRETCHES, Offer, _title, lowest_margin, offers, suggest, worked

EXAMPLE = tomllib.loads((Path(__file__).parents[1] / "examples" / "example-wing.toml").read_text(encoding="utf-8"))
CAPS = {**EXAMPLE, "spar_caps": {"front_width": 0.045, "rear_width": 0.045, "half_stack": [0, 0, 45, -45, 0]}}
THIN = {**EXAMPLE, "skin": {**EXAMPLE["skin"], "half_stack": [0, 45, -45]}}  # one 0° ply a face: fails at its root in compression
WEBS = {**EXAMPLE, "spar": {**EXAMPLE["spar"], "half_stack": [0, 0]}}  # webs with no ±45° plies buckle in shear


def margin(summary: dict) -> float:
    return summary["governing"]["margin_ultimate"]


def test_a_passing_wing_gets_the_most_margin_for_each_kilogram_added():
    answer = suggest(EXAMPLE)
    assert answer["state"] == "found" and answer["basis"] == "per_mass" and answer["passes"] is True
    assert answer["lowest"]["check"] == "skin plies" and answer["lowest"]["mode"] == "longitudinal compression"
    picked = answer["suggestion"]
    assert picked["title"] == "Add 2 0° plies to the skin from the root to 25 % span"
    assert picked["changes"] == [PlyChange(action="add_plies", part="skin", angle=0, count=2, end=0.25).model_dump()]
    # Every stretch from the root raises the root's margin alike; the shortest weighs least, so it adds the most margin per kilogram.
    stretches = [t for t in answer["tried"] if t["rule"] == picked["rule"]]
    assert len(stretches) == len(STRETCHES) - 1
    for other in stretches:
        assert margin(other["after"]) == pytest.approx(margin(picked["after"]), rel=1e-9)
        assert other["mass_added"] > picked["mass_added"] and other["per_mass"] < picked["per_mass"]
    assert margin(answer["before"]) == pytest.approx(0.06116, abs=5e-5) and margin(picked["after"]) == pytest.approx(0.25618, abs=5e-5)  # its skins' buckling now comes first
    assert picked["per_mass"] == pytest.approx(picked["margin_added"] / picked["mass_added"], rel=1e-12)


def test_the_mass_a_change_adds_is_its_plies_over_the_box_skins_by_the_librarys_thickness_and_density():
    """Checked outside the change: two plies a skin (one on each face) over the box's two skin widths and the stretch's length. The
    webs between the skins grow shorter by the plies' thickness, so the wing gains a little less than the skins do."""
    record = library_material("im7-8552", None)
    report = worked(EXAMPLE)
    widths = sum(report["design"]["skin_widths"])
    for end in STRETCHES:
        changed = worked(change_wing(EXAMPLE, PlyChange(action="add_plies", part="skin", angle=0, count=2, end=end)))["design"]
        skins = changed["mass_skins"] - report["design"]["mass_skins"]
        expected = widths * end * EXAMPLE["geometry"]["half_span"] * 2 * record.ply_thickness_m * record.density_kg_per_m3
        assert skins == pytest.approx(expected, rel=1e-5)
        webs = changed["mass_spars"] - report["design"]["mass_spars"]
        assert webs < 0 and changed["mass"] - report["design"]["mass"] == pytest.approx(skins + webs, abs=1e-6)


def test_on_a_wing_with_spar_caps_the_caps_are_offered_and_the_lighter_change_per_margin_is_picked():
    answer = suggest(CAPS)
    picked = answer["suggestion"]
    assert answer["basis"] == "per_mass" and picked["rule"] == "caps 0°"
    skin = min((t for t in answer["tried"] if t["rule"] == "skin 0°"), key=lambda t: t["mass_added"])
    # The skin raises the lowest margin further, the caps raise it more for each kilogram: the founder's rule takes the caps.
    assert skin["margin_added"] > picked["margin_added"] and skin["per_mass"] < picked["per_mass"]


def test_a_failing_wing_gets_the_lightest_change_that_makes_every_margin_zero_or_more():
    answer = suggest(THIN)
    assert answer["passes"] is False and answer["basis"] == "passes"
    picked = answer["suggestion"]
    assert margin(answer["before"]) < 0 and picked["after"]["passes"] is True and margin(picked["after"]) >= 0
    lighter = [t for t in answer["tried"] if t["state"] == "worked" and t["after"]["passes"] and t["mass_added"] < picked["mass_added"]]
    assert lighter == []


def test_when_no_change_tried_makes_a_failing_wing_pass_the_one_that_raises_it_most_is_offered_as_the_closest():
    answer = suggest(WEBS)
    assert answer["lowest"]["check"] == "web buckling" and answer["passes"] is False
    assert answer["basis"] == "closest"
    picked = answer["suggestion"]
    assert picked["title"] == "Add 4 ±45° plies to the spar webs along the whole span"
    assert picked["after"]["passes"] is False and margin(picked["after"]) > margin(answer["before"])
    # Four plies ending at one place break the rule of at most two (ADR-0125): the shorter stretches are refused in its words.
    refused = [t for t in answer["tried"] if t["state"] == "refused"]
    assert len(refused) == 3 and all("at most 2 at one place" in t["reason"] for t in refused)


def test_a_change_counts_only_past_a_one_percent_rise_and_none_is_said_with_the_reason(monkeypatch):
    assert LEAST_RISE == 0.01
    import anisotropy_engine.wing.suggestion as module

    monkeypatch.setattr(module, "LEAST_RISE", 10.0)  # no change raises the lowest strength ratio elevenfold
    answer = suggest(EXAMPLE)
    assert answer["state"] == "none" and answer["reason"] == "None of the changes tried raises the lowest margin by more than 1 %."
    assert "suggestion" not in answer and len(answer["tried"]) == len(STRETCHES)
    monkeypatch.setattr(module, "offers", lambda data, lowest, units: [])
    answer = suggest(EXAMPLE)
    assert answer["state"] == "none" and answer["reason"].startswith("No written rule offers a change for skin plies")


def test_the_rules_offer_plies_for_the_mode_that_governs_and_caps_only_on_a_wing_that_has_them():
    units = worked(EXAMPLE)["units"]
    base = {"case": 1, "label": "x", "altitude": 0.0, "margin_ultimate": 0.1, "station": 0.0, "member": "upper skin", "ply_angle": 0.0}
    rules = lambda data, **kw: [o.rule for o in offers(data, {**base, **kw}, units)]  # noqa: E731
    assert rules(EXAMPLE, check="skin plies", mode="longitudinal tension") == ["skin 0°"]
    assert rules(CAPS, check="skin plies", mode="longitudinal compression") == ["skin 0°", "caps 0°"]
    assert rules(EXAMPLE, check="skin plies", mode="in-plane shear") == ["skin ±45°"]
    assert rules(EXAMPLE, check="skin plies", mode="transverse tension") == ["skin 0°", "skin ±45°"]
    assert rules(EXAMPLE, check="spar plies", mode="in-plane shear") == ["webs ±45°"]
    assert rules(EXAMPLE, check="skin buckling", mode="compression buckling") == ["skin 0° against buckling", "skin ±45° against buckling"]
    assert rules(EXAMPLE, check="web buckling", mode="shear buckling") == ["webs ±45° against buckling"]


def test_the_lowest_margin_is_the_reports_governing_check_with_its_place_and_mode():
    report = worked(EXAMPLE)
    lowest = lowest_margin(report)
    assert {k: lowest[k] for k in ("case", "check")} == {"case": report["governing"]["case"], "check": report["governing"]["check"]}
    assert lowest["member"] == "upper skin" and lowest["station"] == 0.0 and lowest["ply_angle"] == 0.0


def test_the_wing_given_is_never_changed():
    given = copy.deepcopy(EXAMPLE)
    suggest(given)
    assert given == EXAMPLE


def test_each_change_is_named_in_a_headings_words_of_sixty_characters_at_most():
    titles = [_title(Offer("x", part, angles, ""), end) for part in ("skin", "spar", "spar_caps") for angles in ((0.0,), (45.0, -45.0))
              for end in STRETCHES]
    assert max(len(t) for t in titles) <= 60, max(titles, key=len)
    assert "Add 4 ±45° plies to the spar webs from the root to 75 % span" in titles
    assert "Add 2 0° plies to the spar caps along the whole span" in titles
