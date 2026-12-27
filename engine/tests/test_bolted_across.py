"""How the bolts lie across a joint's width (ADR-0236 amendment 14), against closed forms: two 2 mm plates of 100 MPa held by 10 mm bolts part between the holes at
(width - bolts x 10) x 2 x 100, whatever way the width was told."""

from __future__ import annotations

import math

import pytest

from anisotropy_engine.bolted import Bolted, bolted_missing, bolted_report, bolts_open, compare_bolted, describe_bolted
from anisotropy_engine.bolted_across import Across, settle
from anisotropy_engine.bolted_design import design_bolted, size_bolted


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
    assert "settled" not in told and worked["settled"] == {"width": 100, "side": 20}
    assert any("No width is stated" in line and "distance to the sides" in line for line in worked["assumptions"])
    for bolts, side in ((3, 20), (2, 55), (5, 12.5)):  # wider at the sides than between the bolts, too
        report = bolted_report(Bolted(joint({"pitch": 60, "side_distance": side}, bolts)))
        assert report["failure"]["load"] * report["width"] == pytest.approx(((bolts - 1) * 60 + 2 * side - bolts * 10) * 200)


def test_a_width_nobody_can_know_is_taken_and_the_report_says_that_the_load_turns_on_it():
    report = bolted_report(Bolted(joint({"pitch": 60})))
    assert report["settled"] == {"taken": 120} and report["failure"]["margin"] == pytest.approx(20 / 18 - 1)
    for applied in ({"load": 150}, {"force": 18000, "strip": 120}):  # a load per unit width turns on it too: at 100 mm wide the two holes leave 80 % of the plate, not 83
        assert bolted_report(Bolted(joint({"pitch": 60}, **applied)))["settled"] == {"taken": 120}
    for layout, bolts in (({"pitch": 60, "width": 120}, 2), ({"width": 120}, 2)):
        assert "settled" not in bolted_report(Bolted(joint(layout, bolts)))
    assert bolted_report(Bolted(joint({"pitch": 60}, 1)))["settled"] == {"each": 60}  # a lone bolt's spacing is its width, and nobody said width
    size = size_bolted(joint({"pitch": 60}), "members.all.thickness")
    assert size["value"] == pytest.approx(1.8) and size["width_taken"] == 120
    size = size_bolted(joint({"pitch": 60, "side_distance": 20}), "members.all.thickness")
    assert size["width_taken"] == 100 and size["settled"] == {"width": 100, "side": 20}
    assert size_bolted(joint({"pitch": 60, "side_distance": 20}), "members.all.thickness")["value"] == pytest.approx(2.25)


def test_the_bolts_across_are_worked_from_the_width_and_the_sides_and_are_open_where_nothing_settles_them():
    worked = bolted_report(Bolted(joint({"pitch": 40, "width": 120, "side_distance": 20}, None)))
    assert worked["settled"] == {"bolts": 3, "side": 20} and worked["failure"]["load"] * 120 == pytest.approx((120 - 30) * 200)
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
              for path, value, unit in (("layout.pitch", 50, "mm"), ("rows.all.bolts", 1, None), ("layout.side_distance", 25, "mm"), ("layout.width", 150, "mm"))}
    assert bolted_report(Bolted(first))["width"] == pytest.approx(100)
    assert widths == {"layout.pitch": pytest.approx(100), "rows.all.bolts": pytest.approx(100), "layout.side_distance": pytest.approx(110), "layout.width": pytest.approx(150)}


@pytest.mark.parametrize("seed", range(40))
def test_the_width_told_and_the_width_worked_give_the_same_joint(seed):
    pitch, side, bolts = 30 + 7.3 * (seed % 9), 8 + 3.1 * (seed % 7), 2 + seed % 5
    width = (bolts - 1) * pitch + 2 * side
    told, worked = (bolted_report(Bolted(joint({"pitch": pitch, **more}, bolts))) for more in ({"width": width}, {"side_distance": side}))
    assert math.isclose(told["failure"]["load"], worked["failure"]["load"], rel_tol=1e-9) and told["failure"]["mode"] == worked["failure"]["mode"]


def described(*stated, thickness=2):
    return describe_bolted({"units": "mm-MPa"}, [{"path": path, "value": value, "unit": None} for path, value in (
        ("shear", "single"), ("members.all.thickness", thickness), ("members.all.tension_strength", 100), ("members.all.concentration", 1), ("bolt.diameter", 10), ("rows.count", 1), *stated)] +
        [{"path": "applied.force", "value": 18000, "unit": "N"}])


def changed(table, path, value):
    return describe_bolted(table, [{"path": path, "value": value, "unit": None}])


def test_a_joint_keeps_its_width_where_its_bolts_change_and_the_report_says_that_nobody_stated_it():
    """Two bolts 60 mm apart with 15 mm to each side, then one: the plates are still 90 mm wide, and were taken as 60 with nothing said."""
    first = described(("rows.all.bolts", 2), ("layout.pitch", 60), ("layout.side_distance", 15))
    assert bolted_report(Bolted(first))["settled"] == {"width": 90, "side": 15}
    one = changed(first, "rows.all.bolts", 1)
    report = bolted_report(Bolted(one))
    assert report["settled"] == {"kept": 90} and report["failure"]["force"] == pytest.approx((90 - 10) * 200) and "side_distance" not in one["layout"]
    for table in (changed(one, "members.all.thickness", 2), changed(one, "rows.all.bolts", 2), changed(first, "layout.pitch", 40)):
        assert bolted_report(Bolted(table))["settled"] == {"kept": 90}
    assert bolted_missing(changed(first, "rows.all.bolts", 3)) == ["the joint's width with 3 bolts 60 mm apart, as they do not fit in the 90 mm it had"]
    for path, value, width in (("layout.width", 30, 30), ("layout.width", 90, 90)):
        report = bolted_report(Bolted(changed(one, path, value)))
        assert report["width"] == width and "settled" not in report  # now it is stated
    sides = changed(changed(first, "layout.pitch", 40), "layout.side_distance", 25)
    assert bolted_report(Bolted(sides))["settled"] == {"width": 90, "side": 25} and "width_from" not in sides["layout"]


def test_one_bolt_left_of_a_row_with_sides_nobody_told_has_one_spacing_and_the_report_says_so():
    first = described(("rows.all.bolts", 2), ("layout.pitch", 60))
    one = changed(first, "rows.all.bolts", 1)
    assert bolted_report(Bolted(first))["settled"] == {"taken": 120} and bolted_report(Bolted(one))["settled"] == {"taken": 60}
    assert bolted_report(Bolted(changed(one, "rows.all.bolts", 2)))["settled"] == {"taken": 120}
    assert "settled" not in bolted_report(Bolted(changed(one, "layout.width", 60)))


def test_a_number_of_bolts_looked_for_is_spread_over_the_width_there_is_and_says_it():
    first = described(("rows.all.bolts", 2), ("layout.pitch", 60), ("layout.side_distance", 15), ("bolt.shear_strength", 100), thickness=4)
    size = size_bolted(first, "rows.all.bolts")
    assert size["value"] == 3 and size["width_taken"] == 90  # each bolt takes 7.85 kN, so three carry the 18; the plates with three holes take 24 kN
    rows = compare_bolted(first, "rows.all.bolts", [1, 2, 3])["rows"]
    assert [row["width"] for row in rows] == [90] * 3 and [row["in_all"] for row in rows] == pytest.approx([100 * math.pi * 25 * n for n in (1, 2, 3)])


def test_sides_told_before_any_number_of_bolts_still_hold_when_it_is_told_and_a_conflict_stays_asked():
    open_ = described(("layout.pitch", 60), ("layout.side_distance", 15))
    assert bolted_report(Bolted(changed(open_, "rows.all.bolts", 2)))["settled"] == {"width": 90, "side": 15}
    assert bolted_missing(changed(open_, "rows.all.bolts", 1)) == ["whether the width is 60 mm or the 30 mm that 1 bolt with 15 mm to each side takes"]
    assert bolted_missing(changed(described(("rows.all.bolts", 1), ("layout.pitch", 30), ("layout.side_distance", 15)), "layout.pitch", 60)) == bolted_missing(changed(open_, "rows.all.bolts", 1))
    four = described(("rows.all.bolts", 4), ("layout.pitch", 40), ("layout.side_distance", 9), ("layout.width", 160))
    asked = bolted_missing(four)
    assert asked and bolted_missing(changed(four, "members.all.thickness", 6)) == asked  # another value answers nothing
    assert not bolted_missing(changed(four, "layout.width", 160)) and not bolted_missing(changed(four, "layout.width", 138))


def test_a_metal_plate_with_no_concentration_counted_is_not_said_to_keep_it_whole():
    table = joint({"width": 100, "side_distance": 20}, 2)
    table |= {"members": {"inner": {"thickness": 2, "tension_strength": 100, "material": "metal"}, "outer": {"thickness": 2, "tension_strength": 100, "material": "composite", "edge_distance": 40}}, "concentration": {"relief": 0.25}}
    said = next(line for line in bolted_report(Bolted(table))["assumptions"] if line.startswith("That relief"))
    assert "none is counted in the plate the load comes in through" in said and "whole" not in said
    table["members"]["inner"]["edge_distance"] = 40
    assert any("the whole concentration stays in the plate the load comes in through." in line for line in bolted_report(Bolted(table))["assumptions"])


def test_a_number_of_bolts_looked_for_with_only_the_spacing_and_the_sides_told_is_found():
    """One bolt is tried first, and has no other to be spaced from: 15 mm to each side is 30 mm of plate. It is no question back."""
    told = described(("layout.pitch", 60), ("layout.side_distance", 15), ("bolt.shear_strength", 100), thickness=4)
    size = size_bolted(told, "rows.all.bolts")
    assert size["value"] == 3 and size["width_taken"] == 150
    rows = compare_bolted(told, "rows.all.bolts", [1, 2, 3])["rows"]
    assert [row["width"] for row in rows] == [30, 90, 150] and rows[0]["in_all"] == pytest.approx(min(100 * math.pi * 25, (30 - 10) * 4 * 100))


def test_a_width_and_a_strength_the_plan_worked_are_kept_with_how_until_they_are_stated_again():
    """They move no number: the answer says what it stands on (ADR-0236 amendments 14 and 16)."""
    first = joint({"width": 120, "pitch": 60})
    plain = bolted_report(Bolted(first))
    entries = [{"path": "layout.width", "value": 120, "unit": "mm", "worked": "60 mm + 60 mm = 120 mm"}, {"path": "members.all.tension_strength", "value": 200, "unit": "MPa", "worked": "400 MPa / 2 = 200 MPa"}]
    table = describe_bolted(first, entries)
    report = bolted_report(Bolted(table))
    assert report["settled"] == {"worked": 120, "from": "60 mm + 60 mm"} and all("from" not in s for s in plain["strengths"])
    assert [(s["of"], s["kind"], s["value"], s.get("from")) for s in report["strengths"] if s["kind"] == "tension"] == [("inner", "tension", pytest.approx(200), "400 MPa / 2"), ("outer", "tension", pytest.approx(200), "400 MPa / 2")]
    same = bolted_report(Bolted(describe_bolted(first, [{"path": "members.all.tension_strength", "value": 200, "unit": "MPa"}])))
    assert [{key: value for key, value in one.items() if key not in ("settled", "strengths")} for one in (report, same)] == [{key: value for key, value in same.items() if key != "strengths"}] * 2
    later = describe_bolted(table, [{"path": "applied.force", "value": 9, "unit": "kN"}])
    assert bolted_report(Bolted(later))["settled"] == report["settled"] and later["worked_from"] == table["worked_from"]
    one = describe_bolted(table, [{"path": "members.outer.tension_strength", "value": 300, "unit": "MPa"}, {"path": "layout.width", "value": 120, "unit": "mm"}])
    assert one["worked_from"] == {"members.inner.tension_strength": "400 MPa / 2"} and "settled" not in bolted_report(Bolted(one))
    assert "worked_from" not in describe_bolted(table, [{"path": "units", "value": "mm-MPa", "unit": None}, *({k: v for k, v in entry.items() if k != "worked"} for entry in entries)])
    assert "strengths" in bolted_report(Bolted(first | {"change_said": True})), "all as written, and a change spoken of"


@pytest.mark.parametrize("strip", [{"value": 100, "worked": "50 mm + 50 mm = 100 mm"}, {"value": 100}])
def test_the_strip_a_load_is_given_on_is_never_the_source_of_the_joints_width(strip):
    """Solver review of PR 1053, fault D: nobody said how wide the joint is, and the answer said it was worked from the strip's 50 mm + 50 mm, also after the load of the strip was gone."""
    first = joint({"pitch": 100}, 1)
    table = describe_bolted(first, [{"path": "applied.force", "value": 8, "unit": "kN"}, {"path": "applied.width", "unit": "mm", **strip}, {"path": "applied.width_is", "value": "strip", "unit": None}])
    whole = describe_bolted(table, [{"path": "applied.force", "value": 20, "unit": "kN"}])
    closer = describe_bolted(table, [{"path": "layout.pitch", "value": 60, "unit": "mm"}])
    for told, each in ((table, 100), (whole, 100), (closer, 60)):
        report = bolted_report(Bolted(told))
        assert "worked_from" not in told and report["settled"] == {"each": each} and report["wide"]["bolts"] == [1]
    # a joint kept from before that still holds the strip's working says nothing of it either
    assert bolted_report(Bolted(whole | {"worked_from": {"applied.width": "50 mm + 50 mm"}}))["settled"] == {"each": 100}


def test_every_answer_holds_the_width_and_the_bolts_it_stands_on_whatever_became_of_the_joint():
    alone = size_bolted(joint({"pitch": 50, "side_distance": 40}, None, force=5000), "rows.all.bolts")
    assert alone["value"] == 1 and alone["wide"] == {"width": 80, "bolts": [1]}
    later = bolted_report(Bolted(describe_bolted(alone["table"], [{"path": "applied.force", "value": 4000, "unit": "N"}])))
    assert later["wide"] == {"width": 80, "bolts": [1]} and "settled" not in later, "the size wrote the joint anew: where its width came from is not known, and the width is said all the same"
    one = changed(joint({"pitch": 50, "side_distance": 40}, 2), "rows.all.bolts", 1)
    laid = design_bolted(one)
    assert bolted_report(Bolted(laid["table"]))["wide"] == {"width": 130, "bolts": [1]}
    # a width the plan worked that decides the number of bolts: both are said, with what the width was worked from
    both = bolted_report(Bolted(joint({"pitch": 50, "side_distance": 25, "width": 200}, None) | {"worked_from": {"layout.width": "2 × 100 mm"}}))
    assert both["wide"] == {"width": 200, "bolts": [4]} and both["settled"] == {"bolts": 4, "side": 25, "worked": 200, "from": "2 × 100 mm"}
    # one spacing with its bolt where the joint is worked on no width of its own, and neither where no width is told
    assert bolted_report(Bolted(joint({"pitch": 60}, 1)))["wide"] == {"each": 60, "bolts": [1]}
    assert bolted_report(Bolted(joint({"pitch": 60}, 2)))["wide"] == {"width": 120, "bolts": [2]}
    bare = joint({}, 2)
    for plate in bare["members"].values():
        plate.pop("tension_strength")
    assert bolted_report(Bolted(bare))["wide"] == {"bolts": [2]}
