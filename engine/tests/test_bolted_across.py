"""How the bolts lie across a joint's width (ADR-0236 amendment 14), against closed forms: two 2 mm plates of 100 MPa held by 10 mm bolts part between the holes at
(width - bolts x 10) x 2 x 100, whatever way the width was told."""

from __future__ import annotations

import math

import pytest

from anisotropy_engine.bolted import Bolted, bolted_missing, bolted_report, bolts_open, describe_bolted
from anisotropy_engine.bolted_across import Across, settle
from anisotropy_engine.bolted_design import size_bolted


def joint(layout: dict, bolts: int | None = 2, **applied) -> dict:
    plate = {"thickness": 2, "tension_strength": 100, "bearing_strength": 2000, "shear_strength": 1000, "edge_distance": 60, "concentration": 1}
    return {"kind": "joint", "units": "mm-MPa", "shear": "single", "members": {"inner": dict(plate), "outer": dict(plate)}, "bolt": {"diameter": 10, "shear_strength": 2000}, "layout": layout,
            "rows": [{} if bolts is None else {"bolts": bolts}], "applied": applied or {"force": 18000}}


@pytest.mark.parametrize("given, found", [
    ((60, None, 20, 2), Across(width=100)), ((60, None, 30, 2), Across(width=120)), ((40, None, 9, 4), Across(width=138)),
    ((60, 100, 20, 2), Across()), ((60, 120, 20, 2), Across(fits=100)), ((60, 100.05, 20, 2), Across()),
    ((60, 100, 20, None), Across(bolts=2)), ((40, 120, 20, None), Across(bolts=3)), ((60, 130, 20, None), Across(asks_bolts=True)), ((60, 100, None, None), Across(asks_bolts=True)),
    ((60, None, None, 2), Across()), ((60, 100, None, 2), Across()), ((None, 100, 20, 2), Across()), ((None, 30, 20, 2), Across(fits=40)),
    ((60, None, 20, 1), Across(fits=40)), ((40, None, 20, 1), Across()), ((None, 50, 20, 1), Across(fits=40)), ((None, 40, 20, 1), Across())])
def test_three_of_the_four_values_settle_the_fourth_and_four_that_cannot_all_hold_are_found(given, found):
    assert settle(*given) == found


def test_the_width_worked_from_the_sides_is_the_one_the_plates_part_at():
    """The fault: 120 mm, one spacing for each bolt, gave 20 kN and a margin of 0.111 for a joint of 100 mm that carries 16 kN of its 18."""
    told, worked = bolted_report(Bolted(joint({"pitch": 60, "width": 100}))), bolted_report(Bolted(joint({"pitch": 60, "side_distance": 20})))
    for report in (told, worked):
        assert report["failure"]["mode"] == "net_section" and report["failure"]["load"] * report["width"] == pytest.approx(16000) and report["failure"]["margin"] == pytest.approx(16 / 18 - 1)
    assert "settled" not in told and worked["settled"] == {"width": 100}
    assert any("No width is stated" in line and "distance to the sides" in line for line in worked["assumptions"])
    for bolts, side in ((3, 20), (2, 55), (5, 12.5)):  # wider at the sides than between the bolts, too
        report = bolted_report(Bolted(joint({"pitch": 60, "side_distance": side}, bolts)))
        assert report["failure"]["load"] * report["width"] == pytest.approx(((bolts - 1) * 60 + 2 * side - bolts * 10) * 200)


def test_a_width_nobody_can_know_is_taken_and_the_report_says_that_the_load_turns_on_it():
    report = bolted_report(Bolted(joint({"pitch": 60})))
    assert report["settled"] == {"taken": 120, "total": True} and report["failure"]["margin"] == pytest.approx(20 / 18 - 1)
    assert bolted_report(Bolted(joint({"pitch": 60}, load=150)))["settled"] == {"taken": 120, "total": False}  # so much per unit width: each spacing carries its own
    assert bolted_report(Bolted(joint({"pitch": 60}, force=18000, strip=120)))["settled"] == {"taken": 120, "total": False}
    for layout, bolts in (({"pitch": 60}, 1), ({"pitch": 60, "width": 120}, 2), ({"width": 120}, 2)):
        assert "settled" not in bolted_report(Bolted(joint(layout, bolts)))
    size = size_bolted(joint({"pitch": 60}), "members.all.thickness")
    assert size["value"] == pytest.approx(1.8) and size["width_taken"] == 120
    assert "width_taken" not in size_bolted(joint({"pitch": 60, "side_distance": 20}), "members.all.thickness")
    assert size_bolted(joint({"pitch": 60, "side_distance": 20}), "members.all.thickness")["value"] == pytest.approx(2.25)


def test_the_bolts_across_are_worked_from_the_width_and_the_sides_and_are_open_where_nothing_settles_them():
    worked = bolted_report(Bolted(joint({"pitch": 40, "width": 120, "side_distance": 20}, None)))
    assert worked["settled"] == {"bolts": 3} and worked["failure"]["load"] * 120 == pytest.approx((120 - 30) * 200)
    for layout, open_ in (({"pitch": 40, "width": 120}, True), ({"pitch": 40, "width": 130, "side_distance": 20}, True), ({"pitch": 40, "width": 120, "side_distance": 20}, False), ({"pitch": 40}, False)):
        assert bolts_open(joint(layout, None)) is open_
    assert not bolts_open(joint({"pitch": 40, "width": 120}, None, load=100))


def test_four_values_that_cannot_all_hold_are_asked_about():
    assert bolted_missing(joint({"pitch": 40, "width": 160, "side_distance": 9}, 4)) == ["whether the width is 160 mm or the 138 mm that 4 bolts 40 mm apart with 9 mm to each side take"]
    assert bolted_missing(joint({"pitch": 40, "width": 138, "side_distance": 9}, 4)) == []


def test_a_value_told_later_is_worked_with_those_told_before_that_still_hold():
    first = describe_bolted({"units": "mm-MPa"}, [{"path": path, "value": value, "unit": unit} for path, value, unit in (
        ("shear", "single", None), ("members.all.thickness", 2, "mm"), ("members.all.tension_strength", 100, "MPa"), ("members.all.concentration", 1, None), ("bolt.diameter", 10, "mm"), ("rows.count", 1, None), ("rows.all.bolts", 2, None),
        ("layout.pitch", 60, "mm"), ("layout.side_distance", 20, "mm"), ("layout.edge_distance", 60, "mm"), ("applied.force", 18000, "N"))])
    widths = {path: bolted_report(Bolted(describe_bolted(first, [{"path": path, "value": value, "unit": unit}])))["width"]
              for path, value, unit in (("layout.pitch", 50, "mm"), ("rows.all.bolts", 3, None), ("layout.side_distance", 25, "mm"), ("layout.width", 150, "mm"))}
    assert bolted_report(Bolted(first))["width"] == pytest.approx(100)
    assert widths == {"layout.pitch": pytest.approx(90), "rows.all.bolts": pytest.approx(160), "layout.side_distance": pytest.approx(110), "layout.width": pytest.approx(150)}


@pytest.mark.parametrize("seed", range(40))
def test_the_width_told_and_the_width_worked_give_the_same_joint(seed):
    pitch, side, bolts = 30 + 7.3 * (seed % 9), 8 + 3.1 * (seed % 7), 2 + seed % 5
    width = (bolts - 1) * pitch + 2 * side
    told, worked = (bolted_report(Bolted(joint({"pitch": pitch, **more}, bolts))) for more in ({"width": width}, {"side_distance": side}))
    assert math.isclose(told["failure"]["load"], worked["failure"]["load"], rel_tol=1e-9) and told["failure"]["mode"] == worked["failure"]["mode"]
