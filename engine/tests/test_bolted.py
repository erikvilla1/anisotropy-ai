"""A bolted joint and a bolted patch worked by hand (ADR-0236): one row against NASA's tests of single bolts in graphite/epoxy, several rows
against the bolt loads NACA printed and measured and NASA's three and four-bolt joints, the closed forms each check is, and what a
description states and lacks."""

import math

import numpy as np
import pytest

from anisotropy_engine.bolted import (Bolted, MissingValues, bolted_missing, bolted_path, bolted_report, bolted_words, compare_bolted, describe_bolted, huth_stiffness,
                                      loaded_hole_concentration, one_bolt, spring_loads)
from anisotropy_engine.bolted_design import size_bolted


def answer(table: dict) -> dict:
    return bolted_report(Bolted(table))


def stated(path: str, value: object, unit: str | None = None) -> dict:
    return {"path": path, "value": value, "unit": unit}


def one_row(**changes) -> dict:
    """Two plates, one on the other, every strength stated, sizes chosen for the test."""
    table = {"units": "mm-MPa", "shear": "single",
             "members": {"inner": {"thickness": 4.0, "tension_strength": 400.0, "bearing_strength": 600.0, "shear_strength": 250.0},
                         "outer": {"thickness": 3.0, "tension_strength": 500.0, "bearing_strength": 700.0, "shear_strength": 100.0}},
             "bolt": {"diameter": 8.0, "shear_strength": 600.0}, "layout": {"pitch": 40.0, "edge_distance": 24.0}, "rows": [{}]}
    return table | changes


def four_rows(**changes) -> dict:
    table = {"units": "mm-MPa", "shear": "double", "members": {"inner": {"thickness": 6.0, "modulus": 70000.0}, "outer": {"thickness": 4.0, "modulus": 70000.0}},
             "bolt": {"diameter": 8.0, "modulus": 200000.0}, "layout": {"pitch": 40.0}, "rows": [{"spacing": 32.0}] * 3 + [{}], "applied": {"load": 250.0}}
    return table | changes


# ---------------------------------------------------------------------------------------------------------------------------- one row

def test_each_check_of_one_row_is_its_closed_form():
    report = answer(one_row())
    loads = {(check["mode"], check["member"]): check["load"] for check in report["checks"]}
    kte = 2 + 4 - 1.5 * 4 / 6 * (1.5 - 0.5 * 40 / 24)
    assert loads[("bolt_shear", None)] == pytest.approx(600 * math.pi * 16 / 40)
    assert loads[("bearing", "inner")] == pytest.approx(600 * 8 * 4 / 40)
    assert loads[("bearing", "outer")] == pytest.approx(700 * 8 * 3 / 40)
    assert loads[("net_section", "inner")] == pytest.approx(400 * 4 * 32 / (kte * 40))
    assert loads[("net_section", "outer")] == pytest.approx(500 * 3 * 32 / (kte * 40))
    assert loads[("shear_out", "inner")] == pytest.approx(250 * 2 * 4 * 20 / 40)
    assert loads[("shear_out", "outer")] == pytest.approx(100 * 2 * 3 * 20 / 40)
    assert report["checks"] == sorted(report["checks"], key=lambda check: check["load"])
    assert report["failure"] == report["checks"][0] and report["not_checked"] == [] and report["asks"] == []
    assert report["rows"][0]["bolt_load"] == pytest.approx(report["failure"]["load"] * 40)


def test_double_shear_takes_both_outer_plates_and_two_planes_of_the_bolt():
    single, double = answer(one_row()), answer(one_row(shear="double"))
    of = lambda report, mode, member: next(check["load"] for check in report["checks"] if (check["mode"], check["member"]) == (mode, member))  # noqa: E731
    for mode, member, times in (("bolt_shear", None, 2), ("bearing", "outer", 2), ("net_section", "outer", 2), ("shear_out", "outer", 2), ("bearing", "inner", 1), ("net_section", "inner", 1)):
        assert of(double, mode, member) == pytest.approx(times * of(single, mode, member))
    assert double["names"] == {"inner": "the middle plate", "outer": "each outer plate"}


def test_a_hole_wider_than_its_bolt_changes_the_net_section_and_not_the_bearing():
    tight, loose = answer(one_row()), answer(one_row(bolt={"diameter": 8.0, "hole_diameter": 8.5, "shear_strength": 600.0}))
    of = lambda report, mode: next(check for check in report["checks"] if (check["mode"], check["member"]) == (mode, "inner"))  # noqa: E731
    assert of(loose, "bearing")["load"] == of(tight, "bearing")["load"]
    assert of(loose, "net_section")["load"] == pytest.approx(400 * 4 * (40 - 8.5) / (of(loose, "net_section")["concentration"] * 40))
    with pytest.raises(ValueError, match="smaller than the bolt"):
        answer(one_row(bolt={"diameter": 8.0, "hole_diameter": 0.8}))


# NASA CR-144899, table II: single bolts in double shear, 25/50/25 graphite/epoxy, failing across the hole or in bearing. Hole, bolt, width,
# end distance and thickness in mm, the failure load in kN and how it failed.
CR_144899 = {
    "THS-1-1 B": (6.454, 6.340, 38.17, 38.41, 2.304, 14.3233, "bearing"), "THS-1-2 B": (6.464, 6.340, 38.29, 38.41, 2.349, 13.9007, "bearing"),
    "THS-1-2 C": (6.449, 6.340, 38.32, 38.40, 2.306, 13.2112, "bearing"),
    "THS-1-3 B": (6.403, 6.340, 25.47, 25.52, 2.222, 11.4542, "net_section"), "THS-1-3 C": (6.375, 6.340, 25.24, 25.50, 2.268, 11.3652, "net_section"),
    "THS-1-4 B": (6.406, 6.340, 25.56, 25.55, 2.352, 11.5876, "net_section"), "THS-1-4 C": (6.375, 6.340, 25.52, 25.55, 2.276, 11.4764, "net_section"),
    "THS-1-5 B": (6.431, 6.314, 19.12, 25.55, 2.327, 8.3627, "net_section"), "THS-1-5 C": (6.406, 6.314, 19.20, 25.55, 2.296, 8.9632, "net_section"),
    "THS-1-6 B": (6.398, 6.340, 19.30, 25.54, 2.299, 8.8964, "net_section"), "THS-1-6 C": (6.403, 6.340, 19.34, 25.54, 2.309, 8.9632, "net_section"),
}


@pytest.mark.parametrize("specimen", CR_144899)
def test_nasa_single_bolt_strengths_and_the_way_they_failed(specimen):
    """The laminate's strength is the report's own (table XXI, 468 MPa); its concentration relief is the 0.26 another programme measured for
    this pattern (NASA CR-3711); its bearing strength is the mean of the wide specimens. Tests within 9 % of the prediction."""
    hole, bolt, width, end, thickness, load, mode = CR_144899[specimen]
    report = answer({"units": "mm-MPa", "shear": "double", "members": {"inner": {"thickness": thickness, "tension_strength": 468.0, "bearing_strength": 939.0}, "outer": {"thickness": 10.0}},
                     "bolt": {"diameter": bolt, "hole_diameter": hole}, "layout": {"width": width, "edge_distance": end}, "rows": [{"bolts": 1}], "concentration": {"relief": 0.26}})
    assert report["failure"]["mode"] == mode
    assert report["failure"]["force"] == pytest.approx(load * 1000, rel=0.09)


def test_the_stress_concentration_of_a_loaded_hole():
    assert loaded_hole_concentration(5, 1, 5) == pytest.approx(2 + 4 - 1.5 * 4 / 6)
    assert loaded_hole_concentration(5, 1, 50) == loaded_hole_concentration(5, 1, 5)
    assert loaded_hole_concentration(5, 1, 3) > loaded_hole_concentration(5, 1, 5)  # nearer the end is worse
    assert loaded_hole_concentration(5, 1, None, "width_only") == pytest.approx(5.2)
    report = answer(one_row(concentration={"relief": 0.25}))
    whole = answer(one_row())
    peak = lambda found: next(check["concentration"] for check in found["checks"] if check["mode"] == "net_section")  # noqa: E731
    assert peak(report) == pytest.approx(1 + 0.25 * (peak(whole) - 1))


# ----------------------------------------------------------------------------------------------------------------------- several rows

def test_naca_five_bolt_example():
    """NACA TN 1051, appendix B: five 1/4 in steel bolts, a 5/16 in plate between two of 3/16 in, 1 in apart. Its flexibility gives 874 kip/in."""
    table = {"units": "US", "shear": "double", "members": {"inner": {"thickness": 0.313, "modulus": 10.5}, "outer": {"thickness": 0.188, "modulus": 10.5}},
             "bolt": {"diameter": 0.25, "stiffness": 874e3}, "layout": {"pitch": 2.0}, "rows": [{"spacing": 1.0}] * 4 + [{}]}
    assert [row["share"] for row in answer(table)["rows"]] == pytest.approx([0.256, 0.185, 0.159, 0.173, 0.228], abs=0.002)


@pytest.mark.parametrize("plate, measured", [(0.374, 0.3655), (0.501, 0.3495), (0.188, 0.3895)])
def test_naca_measured_end_bolt_loads(plate, measured):
    """NACA TN 1051's three-bolt specimens B-1 to B-3, the end bolts' mean share over both ends and both tests, with the bolts' stiffness by
    Huth's formula on the whole joint; the half-joint method is further from every one of them."""
    table = {"units": "US", "shear": "double", "members": {"inner": {"thickness": plate, "modulus": 10.5}, "outer": {"thickness": plate / 2, "modulus": 10.5}},
             "bolt": {"diameter": 0.25, "modulus": 29.0}, "layout": {"pitch": 1.25}, "rows": [{"spacing": 2.0}] * 2 + [{}], "applied": {"load": 1000.0}}
    report = answer(table)
    assert report["stiffness"]["method"] == "whole_joint" and report["other"]["method"] == "half_joint"
    assert report["rows"][0]["share"] == pytest.approx(measured, rel=0.05)
    assert abs(report["other"]["shares"][0] - measured) > abs(report["rows"][0]["share"] - measured)


def test_nasa_three_and_four_bolt_joints():
    """AIAA 2004-1703 (NASA Langley): aluminium 0.31 in to a 0.12 in laminate, 5/16 in steel bolts, solved there in two dimensions around each hole.
    Three bolts, one then two, in double shear; four, two rows of two, in single shear. Its shares of each row."""
    aluminium, laminate = {"thickness": 0.31, "modulus": 10.1, "material": "metal"}, {"thickness": 0.12, "modulus": 11.15, "material": "composite"}
    three = answer({"units": "US", "shear": "double", "members": {"inner": aluminium, "outer": laminate}, "bolt": {"diameter": 0.3125, "modulus": 30.0},
                    "layout": {"width": 2.05}, "rows": [{"bolts": 1, "spacing": 0.95}, {"bolts": 2}]})
    assert [row["share"] for row in three["rows"]] == pytest.approx([0.321, 0.681], abs=0.035)
    four = answer({"units": "US", "shear": "single", "members": {"inner": aluminium, "outer": laminate}, "bolt": {"diameter": 0.3125, "modulus": 30.0},
                   "layout": {"width": 3.125}, "rows": [{"bolts": 2, "spacing": 1.25}, {"bolts": 2}]})
    assert [row["share"] for row in four["rows"]] == pytest.approx([0.454, 0.547], abs=0.03)


def test_the_spring_solution_balances_and_moves_as_its_springs_say():
    inner, outer, bolts = [3.0, 2.0, 5.0], [1.5, 4.0, 2.5], [0.7, 0.9, 0.4, 1.3]
    shares, pulled, held = spring_loads(inner, outer, bolts)
    assert sum(shares) == pytest.approx(1)
    for row, bolt in enumerate(bolts):
        assert shares[row] == pytest.approx(bolt * (pulled[row] - held[row]))
    for row in range(3):
        assert inner[row] * (pulled[row] - pulled[row + 1]) == pytest.approx(1 - sum(shares[: row + 1]))
        assert outer[row] * (held[row] - held[row + 1]) == pytest.approx(sum(shares[: row + 1]))


def test_soft_bolts_share_equally_and_alike_plates_share_alike_from_both_ends():
    soft = answer(four_rows(bolt={"diameter": 8.0, "stiffness": 1e-6}))
    assert [row["share"] for row in soft["rows"]] == pytest.approx([0.25] * 4)
    stiff = answer(four_rows(bolt={"diameter": 8.0, "stiffness": 1e12}))  # two like plates locked together: the end rows take it all
    assert [row["share"] for row in stiff["rows"]] == pytest.approx([4 / 7, 0, 0, 3 / 7], abs=1e-6)
    alike = answer(four_rows(members={"inner": {"thickness": 8.0, "modulus": 70000.0}, "outer": {"thickness": 4.0, "modulus": 70000.0}}))
    shares = [row["share"] for row in alike["rows"]]
    assert shares == pytest.approx(shares[::-1]) and shares[0] > shares[1]


def test_every_row_is_checked_at_the_force_its_plate_carries_there():
    table = four_rows(members={"inner": {"thickness": 6.0, "modulus": 70000.0, "tension_strength": 400.0}, "outer": {"thickness": 4.0, "modulus": 70000.0, "tension_strength": 400.0}},
                      concentration={"method": "width_only"})
    report = answer(table)
    first, last = report["rows"][0], report["rows"][-1]
    assert first["inner"]["load"] == pytest.approx(250) and last["outer"]["load"] == pytest.approx(250)
    assert last["inner"]["load"] == pytest.approx(250 * last["share"]) and first["outer"]["load"] == pytest.approx(250 * first["share"])
    kte = 5 + 1 / 5
    assert first["inner"]["peak"] == pytest.approx(kte * 250 * 40 / (6 * 32)) and last["outer"]["peak"] == pytest.approx(kte * 250 * 40 / (8 * 32))
    worst = {check["member"]: check for check in report["checks"]}
    assert worst["inner"]["row"] == 1 and worst["outer"]["row"] == 4
    assert worst["inner"]["load"] == pytest.approx(400 * 6 * 32 / (kte * 40)) and worst["inner"]["margin"] == pytest.approx(worst["inner"]["load"] / 250 - 1)
    assert sum(row["bolt_load"] for row in report["rows"]) == pytest.approx(250 * 40)


def test_the_half_joint_method_leads_where_it_is_stated():
    whole, half = answer(four_rows()), answer(four_rows(stiffness={"method": "half_joint"}))
    assert half["stiffness"]["bolt"] == pytest.approx(whole["other"]["bolt"]) and whole["stiffness"]["bolt"] == pytest.approx(half["other"]["bolt"])
    assert [row["share"] for row in half["rows"]] == pytest.approx(whole["other"]["shares"])
    assert whole["other"]["bolt"] * 1e3 == pytest.approx(2 * huth_stiffness(0.003, 0.004, 0.008, 70e9, 70e9, 200e9, 2, "bolted_metal"))
    with pytest.raises(ValueError, match="double shear"):
        answer(four_rows(shear="single", stiffness={"method": "half_joint"}))


# --------------------------------------------------------------------------------------------------------------- the patch and the rules

def patch(**changes) -> dict:
    table = {"units": "mm-MPa", "kind": "patch", "shear": "single",
             "members": {"inner": {"thickness": 3.0, "modulus": 50000.0, "tension_strength": 400.0, "bearing_strength": 500.0, "material": "composite"},
                         "outer": {"thickness": 3.0, "modulus": 70000.0, "tension_strength": 450.0, "bearing_strength": 700.0, "material": "metal"}},
             "bolt": {"diameter": 6.0, "modulus": 110000.0, "shear_strength": 600.0}, "layout": {"pitch": 30.0, "edge_distance": 18.0, "width": 150.0},
             "rows": [{"bolts": 5, "spacing": 24.0}, {"bolts": 5}], "patch": {"hole_diameter": 50.0}}
    return table | changes


def test_a_patch_is_one_side_of_its_hole_worked_as_a_joint():
    report, joint = answer(patch()), answer({key: value for key, value in patch(kind="joint").items() if key != "patch"})
    assert report["failure"]["load"] == joint["failure"]["load"] and [row["share"] for row in report["rows"]] == [row["share"] for row in joint["rows"]]
    assert report["patch"] | {"of_whole_skin": 0} == {"rows_each_side": 2, "hole": pytest.approx(50), "length": pytest.approx(50 + 2 * (2 * 18 + 24)), "bolts": 20, "of_whole_skin": 0}
    assert report["patch"]["of_whole_skin"] == pytest.approx(report["failure"]["load"] / (400 * 3))
    assert report["names"] == {"inner": "the skin", "outer": "the patch"}
    assert any("not been checked against a published test" in line for line in report["assumptions"])
    assert not any("not been checked" in line for line in joint["assumptions"])
    with pytest.raises(ValueError, match="no wider than the hole"):
        answer(patch(patch={"hole_diameter": 160.0}))
    with pytest.raises(ValueError, match="for a patch, not for a joint"):
        answer(patch(kind="joint"))


def test_the_layout_is_set_beside_the_design_rules():
    rules = {rule["rule"]: rule for rule in answer(patch())["rules"]}
    assert {name: rule["meets"] for name, rule in rules.items()} == {"end_distance": True, "side_distance": False, "spacing_across": True, "spacing_along": True, "bolt_diameter": True}
    assert rules["side_distance"]["value"] == pytest.approx(15 / 6) and rules["side_distance"]["limit"] == "at least 2.75 D"
    near = {rule["rule"]: rule for rule in answer(patch(layout={"pitch": 20.0, "edge_distance": 13.0}, rows=[{"spacing": 20.0}, {}]))["rules"]}
    assert near["spacing_across"]["meets"] is False and near["spacing_along"]["meets"] is False and near["end_distance"]["meets"] is False
    unnamed = one_row(layout={"pitch": 40.0, "edge_distance": 20.0})  # 2.5 D with no material stated: enough in metal, short in a composite
    rule = next(rule for rule in answer(unnamed)["rules"] if rule["rule"] == "end_distance")
    assert rule["meets"] is None and rule["limit"] == "at least 3 D in a composite, 2 D in metal"


# ------------------------------------------------------------------ what is not checked is said, and when it would come first (amendment 5)

def loose(**layout) -> dict:
    """A joint of three metal plates in double shear with no strength in shear stated for any of them."""
    table = one_row(shear="double", layout={"pitch": 60.0, "edge_distance": 10.0} | layout)
    for side in table["members"].values():
        side["material"] = "metal"
        del side["shear_strength"]
    return table


def test_a_hole_near_the_end_with_no_shear_strength_gives_only_the_most_the_joint_can_carry():
    table = loose()
    for side in table["members"].values():
        side["concentration"] = 1.0
    report = answer(table)
    left = {entry["member"]: entry for entry in report["unchecked"]}
    assert report["at_most"] and set(left) == {"inner", "outer"} and not any(entry["kept"] for entry in left.values())
    assert report["asks"] == ["the shear strength of the middle plate and each outer plate"] and "shear-out behind the holes of the middle plate and each outer plate" in report["not_checked"]
    # by hand: the shear stress on the two planes behind a hole, 10 - 4 mm long, at the load given
    assert left["inner"]["below"] == pytest.approx(report["failure"]["load"] * 60 / (2 * 4 * 6)) and left["outer"]["below"] == pytest.approx(report["failure"]["load"] * 60 / (2 * 2 * 3 * 6))
    table["members"]["inner"]["shear_strength"] = 260.0
    table["members"]["outer"]["shear_strength"] = 1e6
    told = answer(table)
    assert told["failure"]["mode"] == "shear_out" and told["failure"]["load"] == pytest.approx(2 * 4 * 6 * 260 / 60) and told["failure"]["load"] < report["failure"]["load"] and "at_most" not in told


@pytest.mark.parametrize("missing", ["bolt.shear_strength", "inner.shear_strength", "outer.bearing_strength", "inner.tension_strength", "outer.shear_strength"])
@pytest.mark.parametrize("rows", [[{}], [{"spacing": 34.0, "bolts": 3}, {"spacing": 40.0, "bolts": 2}, {"bolts": 3}]])
def test_the_strength_named_is_the_one_at_which_it_comes_first(missing, rows):
    of, key = missing.split(".")
    table = one_row(rows=rows, layout={"pitch": 40.0, "edge_distance": 13.0} | ({"width": 140.0} if len(rows) > 1 else {}), applied={"load": 20.0})
    for side in table["members"].values():
        side["modulus"] = 70000.0
    table["bolt"]["modulus"] = 200000.0
    held = table["bolt"] if of == "bolt" else table["members"][of]
    del held[key]
    report = answer(table)
    entry, = report["unchecked"]
    first = report["failure"]["load"]
    assert report["at_most"] and entry["wants"] == ["strength"]
    for times, comes in ((1.0001, False), (0.9999, True)):
        held[key] = entry["below"] * times
        assert (answer(table)["failure"]["load"] < first * (1 - 1e-6)) is comes
    for times, carries in ((1.0001, True), (0.9999, False)):
        held[key] = entry["needed"] * times
        assert (answer(table)["failure"]["margin"] >= 0) is carries


@pytest.mark.parametrize("side", ["inner", "outer"])
def test_with_the_strength_known_the_distance_to_the_end_at_which_it_comes_first_is_named(side):
    table = one_row(layout={"pitch": 40.0}, applied={"load": 15.0})
    for member in table["members"].values():
        member["concentration"] = 1.0
        member["edge_distance"] = 60.0
    del table["members"][side]["edge_distance"]
    report = answer(table)
    entry, = report["unchecked"]
    first = report["failure"]["load"]
    assert report["at_most"] and entry["wants"] == ["end"] and report["asks"] == [f"the distance from the last holes to the end of {report['names'][side]}"]
    for times, comes in ((1.0001, False), (0.9999, True)):
        table["members"][side]["edge_distance"] = entry["end"] * times
        assert (answer(table)["failure"]["load"] < first * (1 - 1e-6)) is comes
    table["members"][side]["edge_distance"] = entry["end_needed"] * 1.0001
    assert answer(table)["failure"]["margin"] >= 0


def test_shear_out_is_kept_from_coming_first_by_the_rules_distance_and_not_for_a_strength_a_metal_may_not_have():
    kept = answer(loose(edge_distance=24.0))
    assert "at_most" in kept and not kept["at_most"] and all(entry["kept"] for entry in kept["unchecked"]) and kept["asks"] == []
    assert any("shear-out" in words for words in kept["not_checked"])  # said all the same
    # with no stress concentration the plates carry more, and shear-out at the rule's distance would need more than half of a metal's strength in tension
    strong = loose(edge_distance=16.0)
    for side in strong["members"].values():
        side |= {"concentration": 1.0, "bearing_strength": 900.0}
    report = answer(strong)
    assert report["at_most"] and any(entry["below"] > 0.5 * strong["members"][entry["member"]]["tension_strength"] for entry in report["unchecked"])
    # a composite's distance, 3 D, is enough only where the strength it takes is one every laminate has: a 0/90 one may shear out before it bears
    laminate = loose(edge_distance=24.0)
    for side in laminate["members"].values():
        side |= {"material": "composite", "concentration": 1.0, "bearing_strength": 500.0}
    assert answer(laminate)["at_most"] and max(entry["below"] for entry in answer(laminate)["unchecked"]) > 50
    for side in laminate["members"].values():
        side["bearing_strength"] = 200.0
    assert not answer(laminate)["at_most"] and max(entry["below"] for entry in answer(laminate)["unchecked"]) <= 50
    # rows that crowd each other leave as little behind a hole as a short end does
    crowded = loose(edge_distance=40.0) | {"rows": [{"spacing": 12.0}, {}]}
    for side in crowded["members"].values():
        side["modulus"] = 70000.0
    crowded["bolt"]["modulus"] = 200000.0
    assert answer(crowded)["at_most"]


def test_staggered_rows_nearer_than_a_hole_shear_out_to_the_row_after_them():
    """A row of 2 and one of 3 may be nearer than a hole's diameter, for no hole is behind another; the plate behind each runs to the next row that can be, or to the end."""
    table = one_row(rows=[{"spacing": 7.0, "bolts": 2}, {"bolts": 3}], layout={"width": 120.0, "edge_distance": 24.0}, stiffness={"method": "equal"})
    out = {(check["member"], check["row"]): check["load"] / 1000 for check in Bolted(table).checks(Bolted(table).shares()[0]) if check["mode"] == "shear_out"}
    each = 120 / 5  # mm of the joint's load on each bolt
    assert out[("inner", 1)] == pytest.approx(250 * 2 * 4 * (7 + 24 - 4) / each) and out[("inner", 2)] == pytest.approx(250 * 2 * 4 * 20 / each) == out[("outer", 1)] * 250 * 4 / (100 * 3)
    assert answer(table)["failure"]["load"] > 0
    del table["members"]["inner"]["shear_strength"]
    assert answer(table)["failure"]["load"] > 0
    table["rows"].insert(1, {"spacing": 7.0, "bolts": 3})
    assert Bolted(table | {"rows": [{"spacing": 7.0, "bolts": 2}, {"spacing": 9.0, "bolts": 3}, {"bolts": 2}]}).behind("inner") == pytest.approx([0.008, 0.001, 0.02])


def test_a_row_that_takes_no_load_fails_nothing_and_a_hole_out_of_the_plate_is_refused_with_no_width_too():
    idle = answer(one_row(rows=[{"spacing": 32.0, "share": 1.0}, {"share": 0.0}]))
    assert idle["failure"]["load"] == pytest.approx(min(check["load"] for check in idle["checks"])) and idle["failure"]["row"] == 1
    with pytest.raises(ValueError, match="distance to its end"):
        answer({"units": "mm-MPa", "shear": "single", "bolt": {"diameter": 8.0, "shear_strength": 600.0}, "members": {"inner": {"thickness": 4.0, "bearing_strength": 600.0}}, "layout": {"edge_distance": 4.0}, "rows": [{"bolts": 1}],
                "applied": {"force": 900.0}})


def test_little_plate_beside_the_holes_is_said_and_none_is_refused():
    table = one_row(layout={"width": 160.0, "pitch": 40.0, "edge_distance": 24.0, "side_distance": 9.0}, rows=[{"bolts": 4}])
    report = answer(table)
    assert report["at_most"] and [entry["mode"] for entry in report["unchecked"]] == ["side"] and report["not_checked"] == ["the plate breaking out at its side"]
    assert "unchecked" not in answer(one_row(layout={"width": 160.0, "pitch": 40.0, "edge_distance": 24.0, "side_distance": 20.0}, rows=[{"bolts": 4}]))
    with pytest.raises(ValueError, match="distance to its side"):
        answer(one_row(layout={"pitch": 40.0, "edge_distance": 24.0, "side_distance": 4.0}))


def test_every_comparison_size_and_trial_says_what_it_leaves_out():
    from anisotropy_engine.bolted_design import improve_bolted
    ends = compare_bolted(loose(edge_distance=30.0), "layout.edge_distance", [9, 30])
    assert "shear-out" in ends["rows"][0]["not_checked"][0] and "not_checked" not in ends["rows"][1]
    assert "shear-out" in improve_bolted(loose())["not_checked"][0] and "not_checked" not in improve_bolted(one_row())
    with pytest.raises(MissingValues) as lacking:  # the distance to the end is there for shear-out
        size_bolted(loose() | {"applied": {"load": 20.0}}, "layout.edge_distance")
    assert lacking.value.missing == ["each plate's shear strength"]
    assert "shear-out" in size_bolted(loose() | {"applied": {"load": 120.0}}, "bolt.diameter")["not_checked"][0]


# ------------------------------------------------------------------------- each plate's own distance to its end (amendment 5)

def test_plates_with_their_own_distance_to_the_end_are_each_checked_at_it():
    at = lambda table: {(check["mode"], check["member"]): check["load"] for check in answer(table)["checks"]}  # noqa: E731
    table = one_row(layout={"pitch": 40.0, "edge_distance": 30.0})
    table["members"]["inner"]["edge_distance"] = 11.0
    apart, near, far = at(table), at(one_row(layout={"pitch": 40.0, "edge_distance": 11.0})), at(one_row(layout={"pitch": 40.0, "edge_distance": 30.0}))
    assert {key: load for key, load in apart.items() if key[1] == "inner"} == {key: load for key, load in near.items() if key[1] == "inner"}
    assert {key: load for key, load in apart.items() if key[1] == "outer"} == {key: load for key, load in far.items() if key[1] == "outer"}
    assert [rule["value"] for rule in answer(table)["rules"] if rule["rule"] == "end_distance"] == pytest.approx([11 / 8, 30 / 8])
    drawn = answer(table)["drawing"]
    assert (drawn["end"], drawn["outer_end"]) == pytest.approx((11.0, 30.0)) and "outer_end" not in answer(one_row())["drawing"]


def test_a_description_states_one_plates_end_or_both():
    entries = [stated("members.inner.edge_distance", 12, "mm"), stated("members.outer.edge_distance", 4, "D")]
    table = describe_bolted(one_row(), entries)
    assert (table["members"]["inner"]["edge_distance"], table["members"]["outer"]["edge_distance"]) == (12.0, 32.0)
    assert "distance to the plate's end 12 mm" in bolted_words(table, entries)[0]
    both = describe_bolted(table, [stated("layout.edge_distance", 20, "mm")])  # said of the plates alike, it is every plate's
    assert both["layout"]["edge_distance"] == 20 and not any("edge_distance" in member for member in both["members"].values())
    bare = one_row(layout={"pitch": 40.0})
    bare["members"]["outer"]["edge_distance"] = 20.0
    assert bolted_missing(bare) == []  # of a plate not said to be a composite nothing is asked for (amendment 8)
    bare["members"]["inner"]["material"] = "composite"
    assert bolted_missing(bare) == ["the distance from the last holes to the end of the plate the load comes in through, or the stress concentration Kte to use"]
    skin = patch()
    skin["members"]["outer"]["edge_distance"] = 40.0
    own = skin["layout"]["edge_distance"]
    assert answer(skin)["patch"]["length"] - answer(patch())["patch"]["length"] == pytest.approx(2 * (40 - own))


# --------------------------------------------------------------------- a total force is the same whatever the joint becomes (amendment 5)

def forced(**layout) -> dict:
    table = four_rows(rows=[{"spacing": 32.0, "bolts": 3}, {"bolts": 3}])
    del table["applied"]
    return describe_bolted(table, [stated("applied.force", 60, "kN"), *(stated(f"layout.{key}", value, "mm") for key, value in layout.items())])


def test_a_total_force_stays_the_same_when_the_width_the_spacing_or_the_bolts_change():
    carried = lambda table: sum(row["bolt_load"] * row["bolts"] for row in answer(table)["rows"])  # noqa: E731
    wide = forced(width=150)
    narrow = describe_bolted(wide, [stated("layout.width", 125, "mm")])
    assert carried(wide) == pytest.approx(60000) == carried(narrow) and answer(narrow)["at"]["load"] == pytest.approx(60000 / 125) and answer(narrow)["at"]["stated"] == "force"
    assert answer(narrow)["rows"] == answer(forced(width=125))["rows"]  # as when it is stated afresh
    assert carried(describe_bolted(wide, [stated("rows.all.bolts", 2)])) == pytest.approx(60000)
    assert compare_bolted(wide, "layout.width", [125, 150])["rows"][0]["shares"] == pytest.approx([row["share"] for row in answer(narrow)["rows"]])
    whole = describe_bolted(wide, [stated("applied.force", 60, "kN"), stated("applied.width", 150, "mm")])  # on the joint's own width it is the whole force
    assert whole["applied"] == {"force": pytest.approx(60000)}
    per_width = describe_bolted(four_rows(), [stated("layout.width", 90, "mm")])
    assert per_width["applied"] == {"load": 250.0}  # a load per unit width stays that
    inches = describe_bolted(wide, [stated("units", "US")])
    assert answer(inches)["at"]["force"] == pytest.approx(60000 / 4.4482216152605)


def test_a_force_on_each_strip_of_width_is_a_load_per_unit_width_whatever_the_joints_width():
    """The solver review's case: 30 kN on every 100 mm, then a joint 400 mm wide, is 120 kN in all."""
    entries = [stated("applied.force", 30, "kN"), stated("applied.width", 100, "mm"), stated("applied.width_is", "strip")]
    strip = describe_bolted(one_row(), entries)
    assert strip["applied"] == {"load": pytest.approx(300)} and "width" not in strip["layout"]
    assert bolted_words(strip, entries) == ["the load: 30 kN on each 100 mm of width (300 N/mm on the whole joint)"]
    joint = describe_bolted(strip, [stated("layout.width", 400, "mm")])
    assert answer(joint)["at"]["load"] == pytest.approx(300) and answer(joint)["failure"]["margin"] == pytest.approx(answer(strip)["failure"]["margin"])
    counted = describe_bolted(one_row(rows=[{"bolts": 4}], layout={"pitch": 25.0, "edge_distance": 24.0}), [stated("applied.force", 5, "kN"), stated("applied.width", 50, "mm"), stated("applied.width_is", "strip")])
    assert answer(counted)["at"]["load"] == pytest.approx(100)
    apart = describe_bolted(one_row(layout={"pitch": 40.0, "width": 150.0, "edge_distance": 24.0}), [stated("applied.force", 60, "kN"), stated("applied.width", 300, "mm")])
    assert apart["applied"] == {"load": pytest.approx(200)}


def test_a_force_on_a_width_nobody_says_the_joints_is_asked_about_once_the_width_is_another():
    """The second look's case: "30 kN on a strip 100 mm wide", then a joint 400 mm wide. The two readings are one at 100 mm and a factor of 4 apart at 400."""
    entries = [stated("applied.force", 30, "kN"), stated("applied.width", 100, "mm")]
    table = describe_bolted(one_row(), entries)
    assert table["applied"] == {"force": 30000.0, "strip": 100.0} and bolted_words(table, entries) == ["the load: 30 kN on 100 mm of width"]
    report = answer(table)
    assert report["at"]["load"] == pytest.approx(300) and "force" not in report["at"] and "stated" not in report["at"] and bolted_missing(table) == []
    asked = "whether the 30 kN is on the whole joint or on each 100 mm of its width"
    for changes in ([stated("layout.width", 400, "mm")], [stated("rows.all.bolts", 2)]):  # 2 bolts 40 mm apart are 80 mm of width
        wider = describe_bolted(table, changes)
        assert asked in bolted_missing(wider)
        with pytest.raises(MissingValues) as needed:
            Bolted(wider)
        assert needed.value.missing == [asked]
    wider = describe_bolted(table, [stated("layout.width", 400, "mm")])
    strip, joint = (describe_bolted(table, [stated("layout.width", 400, "mm"), stated("applied.width_is", which)]) for which in ("strip", "joint"))
    assert strip["applied"] == {"load": pytest.approx(300)} and joint["applied"] == {"force": 30000.0}
    assert answer(strip)["at"]["load"] == pytest.approx(300) and answer(joint)["at"]["load"] == pytest.approx(75)
    assert describe_bolted(wider, [stated("applied.width", 100, "mm")])["applied"] == {"load": pytest.approx(300)}  # "on every 100 mm" answers it too
    assert bolted_missing(describe_bolted(table, [stated("layout.width", 100, "mm")])) == []  # the same width: still one load
    assert describe_bolted(table, [stated("applied.width_is", "joint")])["layout"]["width"] == 100
    with pytest.raises(MissingValues):
        compare_bolted(table, "layout.width", [100, 200], "mm")
    inches = describe_bolted(table, [stated("units", "US")])
    assert inches["applied"]["strip"] == pytest.approx(100 / 25.4) and answer(inches)["failure"]["margin"] == pytest.approx(report["failure"]["margin"])


def test_bolts_counted_in_a_width_with_no_spacing_are_in_the_width_the_force_is_on():
    table = describe_bolted(one_row(rows=[{"bolts": 4}], layout={"edge_distance": 24.0}), [stated("applied.force", 30, "kN"), stated("applied.width", 100, "mm")])
    assert bolted_missing(table) == [] and answer(table)["rows"][0]["bolt_load"] == pytest.approx(7500)
    fewer = describe_bolted(table, [stated("rows.all.bolts", 2)])  # still 30 kN on that width
    assert answer(fewer)["rows"][0]["bolt_load"] == pytest.approx(15000)


def test_half_of_a_joint_under_a_force_of_two_readings_is_asked_about_by_the_force_as_it_was_said():
    table = describe_bolted(one_row(shear="double"), [stated("applied.force", 30, "kN"), stated("applied.width", 100, "mm"), stated("applied.on", "half")])
    assert table["applied"] == {"force": 60000.0, "on": "half", "strip": 100.0}
    wider = describe_bolted(table, [stated("layout.width", 400, "mm")])
    assert bolted_missing(wider)[-1].startswith("whether the 30 kN is on the whole joint")
    assert describe_bolted(wider, [stated("applied.width_is", "strip")])["applied"] == {"load": pytest.approx(600), "on": "half"}


def test_joints_under_one_total_force_are_set_beside_each_other_by_the_force_they_fail_at():
    from anisotropy_engine.bolted_design import improve_bolted
    table = one_row(rows=[{"bolts": 4}], layout={"width": 120.0, "edge_distance": 24.0}, applied={"force": 40000.0})
    compared = compare_bolted(table, "layout.width", [80, 120, 200], "mm")
    fresh = [answer(table | {"layout": {"width": width, "edge_distance": 24.0}}) for width in (80.0, 120.0, 200.0)]
    assert [row["in_all"] for row in compared["rows"]] == pytest.approx([report["failure"]["load"] * width for report, width in zip(fresh, (80, 120, 200))])
    assert [row["in_all"] for row in compared["rows"]] == pytest.approx([(report["failure"]["margin"] + 1) * 40000 for report in fresh])
    assert "in_all" not in compare_bolted(one_row(), "bolt.diameter", [6, 8])["rows"][0]
    helps = improve_bolted(table)
    assert helps["unit"] == "N" and helps["present"] == pytest.approx(fresh[1]["failure"]["load"] * 120)
    more = next(row for row in helps["rows"] if row["path"] == "rows.all.bolts")
    assert more["options"][1]["result"] == pytest.approx((answer(table | {"rows": [{"bolts": 5}]})["failure"]["margin"] + 1) * 40000)


def test_a_total_force_with_the_bolts_counted_and_no_width_is_on_all_of_them():
    table = forced()
    report = answer(table)
    assert sum(row["bolt_load"] * 3 for row in report["rows"]) == pytest.approx(60000) and "one_line" not in report
    assert report["rows"][0]["bolt_load"] == pytest.approx(answer(forced(width=120))["rows"][0]["bolt_load"])  # 3 bolts, 40 mm apart, are 120 mm wide
    line = describe_bolted(four_rows(), [stated("applied.force", 8, "kN")])  # neither a width nor a count: one line of bolts takes it, and the answer says so
    assert answer(line)["one_line"] and sum(row["bolt_load"] for row in answer(line)["rows"]) == pytest.approx(8000)
    assert sum(row["bolt_load"] for row in answer(describe_bolted(line, [stated("layout.pitch", 60, "mm")]))["rows"]) == pytest.approx(8000)


# ------------------------------------------------------------------------------------------------------- what is stated, and what is not

def test_a_strength_nobody_stated_is_asked_for_and_never_filled_in():
    table = one_row()
    del table["members"]["outer"]["bearing_strength"], table["bolt"]["shear_strength"], table["members"]["inner"]["shear_strength"]
    report = answer(table)
    assert report["asks"] == ["the bolts' shear strength", "the bearing strength of the plate the load leaves through", "the shear strength of the plate the load comes in through"]
    assert "the bolts in shear" in report["not_checked"] and "shear-out behind the holes of the plate the load comes in through" in report["not_checked"]
    assert {(check["mode"], check["member"]) for check in report["checks"]} == {("bearing", "inner"), ("net_section", "inner"), ("net_section", "outer"), ("shear_out", "outer")}


def test_everything_missing_is_named_at_once():
    assert bolted_missing({"units": "US"})[0].startswith("whether the bolts are in single shear")
    assert len(bolted_missing({"units": "US"})) == 6
    with pytest.raises(MissingValues) as lacking:
        answer({"units": "US", "shear": "single", "members": {"inner": {"thickness": 0.1}, "outer": {"thickness": 0.1, "modulus": 10}}, "bolt": {"diameter": 0.25},
                "layout": {"pitch": 1}, "rows": [{}, {}]})
    assert lacking.value.missing == ["the spacing between the rows", "the modulus of the plate the load comes in through", "the bolts' modulus"]
    no_end = one_row(layout={"pitch": 40.0})
    assert bolted_missing(no_end) == []
    for side in no_end["members"].values():
        side["material"] = "composite"
    assert bolted_missing(no_end) == ["the distance from the last holes to the plate's end, or the stress concentration Kte to use"]
    for side in no_end["members"].values():
        side["concentration"] = 3.0
    assert bolted_missing(no_end) == []


# ------------------------------------------------------------------------------------------------- one bolt, with no number of them stated (ADR-0236 amendment 9)

def forces(found: dict) -> dict:
    return {(check["mode"], check["member"]): check["force"] for check in found["checks"]}


def test_what_one_bolt_carries_needs_no_number_of_bolts():
    table = {"units": "US", "shear": "single", "members": {"inner": {"thickness": 0.08, "bearing_strength": 100.0}, "outer": {"thickness": 0.05, "bearing_strength": 70.0}},
             "bolt": {"diameter": 0.25, "shear_strength": 40.0}, "applied": {"force": 7000.0}, "safety": {"factor": 1.5}}
    found = one_bolt(table)
    assert forces(found) == pytest.approx({("bolt_shear", None): 40000 * math.pi * 0.25**2 / 4, ("bearing", "inner"): 0.25 * 0.08 * 100000, ("bearing", "outer"): 0.25 * 0.05 * 70000})
    assert found["least"]["words"] == "bearing in the plate the load leaves through" and found["units"]["force"] == "lb"
    assert found["missing"] and found["missing"] == bolted_missing(table)  # the joint itself still waits for them
    assert found["at_most"] and found["not_checked"] == ["shear-out behind the holes of both plates"]
    assert found["safety"] == {"factor": 1.5}  # told beside the forces, and in none of them
    assert not {"failure", "margin", "rows", "at", "patch", "width"} & (set(found) | set(found["least"]))


@pytest.mark.parametrize("shear", ["single", "double"])
def test_one_bolt_is_that_of_the_joint_however_many_bolts_it_has(shear):
    bare = one_row(shear=shear, layout={"width": 200.0, "edge_distance": 24.0}, applied={"force": 9000.0})
    alone = forces(one_bolt(bare))
    assert set(alone) == {("bolt_shear", None), *((mode, side) for mode in ("bearing", "shear_out") for side in ("inner", "outer"))}  # and no net section
    for bolts in (1, 2, 5, 9):
        counted = answer(bare | {"rows": [{"bolts": bolts}]})
        assert {(check["mode"], check["member"]): check["bolt"] for check in counted["checks"] if check["mode"] != "net_section"} == pytest.approx(alone)
    assert not one_bolt(bare)["at_most"] and one_bolt(bare)["not_checked"] == []


def test_the_shear_out_of_several_rows_is_the_one_with_the_least_plate_behind_it():
    spaced = one_row(layout={"edge_distance": 24.0}, rows=[{"spacing": 20.0}, {}])
    assert forces(one_bolt(spaced))[("shear_out", "inner")] == pytest.approx(250 * 2 * 4 * (20 - 8))
    shares = one_row(layout={"edge_distance": 24.0}, rows=[{"spacing": 20.0, "share": 0.9}, {"share": 0.1}])
    assert forces(one_bolt(shares)) == pytest.approx(forces(one_bolt(spaced)))  # what a bolt can carry is not what it is given
    uneven = one_row(layout={"edge_distance": 24.0}, rows=[{"spacing": 6.0, "bolts": 3}, {"bolts": 2}])  # staggered, so not behind each other
    assert forces(one_bolt(uneven))[("shear_out", "inner")] == pytest.approx(250 * 2 * 4 * (24 - 4))


def test_shear_out_that_could_be_worked_counts_where_the_rows_or_their_spacing_are_not_stated():
    for end in (24.0, 9.0):  # the last row is there however many rows there are, and it may be the weakest place
        for rows in ({"rows": [{}, {}]}, {"rows": []}):
            found = one_bolt(one_row(layout={"edge_distance": end}) | rows)
            assert forces(found)[("shear_out", "inner")] == pytest.approx(250 * 2 * 4 * (end - 4))
            assert found["at_most"] and found["not_checked"] == ["shear-out behind the holes of both plates"]
            assert {check["mode"] for check in found["checks"] if check.get("some")} == {"shear_out"}
        assert found["least"]["force"] == min(forces(found).values())
    assert found["least"]["words"].startswith("shear-out behind the holes that could be checked in ")
    close = one_bolt(one_row(layout={}, rows=[{"spacing": 11.0}, {}]))  # no end distance, and little plate between the rows
    assert forces(close)[("shear_out", "inner")] == pytest.approx(250 * 2 * 4 * (11 - 8))
    assert close["least"]["mode"] == "shear_out" and close["least"]["force"] == min(forces(close).values()) and close["at_most"]


def test_one_bolt_says_that_tension_across_the_holes_is_not_in_it():
    settled = one_bolt(one_row(layout={"edge_distance": 24.0, "pitch": 9.0}))
    assert not settled["at_most"] and settled["not_checked"] == []
    assert settled["joint_only"] == ["tension across the holes in both plates, which turns on how many bolts there are across the width"]
    assert one_bolt({"units": "mm-MPa", "shear": "double", "bolt": {"diameter": 5.0, "shear_strength": 400.0}})["joint_only"]


def test_one_bolt_of_half_a_joint_and_of_a_metal_with_no_bearing_strength():
    table = one_row(shear="double", layout={})
    halved = one_bolt(table | {"applied": {"force": 9000.0, "on": "half"}})
    assert halved["half"] and {key: 2 * force for key, force in forces(halved).items()} == pytest.approx(forces(one_bolt(table)))
    metal = {"units": "mm-MPa", "shear": "single", "members": {"inner": {"thickness": 2.0, "tension_strength": 300.0, "material": "metal"}}, "bolt": {"diameter": 5.0}}
    found = one_bolt(metal)
    assert forces(found) == pytest.approx({("bearing", "inner"): 5 * 2 * 300}) and any("strength in tension" in said for said in found["assumptions"])
    assert found["at_most"] and "the bolts in shear" in found["not_checked"]


def test_one_bolt_with_too_little_stated_says_what_it_needs():
    with pytest.raises(MissingValues) as lacking:
        one_bolt({"units": "mm-MPa", "shear": "single", "members": {"inner": {"thickness": 2.0, "tension_strength": 300.0}}, "bolt": {"diameter": 5.0}, "applied": {"force": 100.0}})
    assert lacking.value.missing == ["the plates' strengths in bearing, or the bolts' in shear"]
    with pytest.raises(MissingValues) as lacking:
        one_bolt({"units": "mm-MPa", "bolt": {"shear_strength": 400.0}, "applied": {"force": 100.0}})
    assert lacking.value.missing[0].startswith("whether the bolts are in single shear") and "the bolts' diameter" in lacking.value.missing
    alone = one_bolt({"units": "mm-MPa", "shear": "double", "bolt": {"diameter": 5.0, "shear_strength": 400.0}})
    assert forces(alone) == pytest.approx({("bolt_shear", None): 2 * 400 * math.pi * 25 / 4}) and alone["at_most"]


def test_a_new_bolt_in_holes_not_said_to_stay_is_told_for_the_weaker_hole():
    table = one_row(layout={"edge_distance": 24.0}, bolt={"diameter": 6.0, "hole_diameter": 8.0, "hole_other": 6.0, "holes": "open", "shear_strength": 600.0})
    found = one_bolt(table)
    assert forces(found)[("shear_out", "inner")] == pytest.approx(250 * 2 * 4 * (24 - 4)) and found["holes"]["said"] is False


def test_a_stated_width_asks_only_for_the_bolts_across_it():
    table = one_row(layout={"width": 40.0, "edge_distance": 24.0})
    assert bolted_missing(table) == ["how many bolts each row has across the width"]
    table["rows"] = [{"bolts": 1}]
    assert bolted_missing(table) == []


def test_a_double_shear_failure_is_also_given_on_half_of_the_joint():
    double = answer(one_row(shear="double"))
    assert double["failure"]["on_half"] == pytest.approx(double["failure"]["load"] / 2)
    assert "on_half" not in answer(one_row(shear="single"))["failure"]


@pytest.mark.parametrize("changes, words", [
    ({"layout": {"pitch": 8.0, "edge_distance": 24.0}}, "wider than the width"), ({"layout": {"pitch": 40.0, "edge_distance": 4.0}}, "run out of the plate"),
    ({"rows": [{"bolts": 3}], "layout": {"pitch": 40.0, "width": 80.0, "edge_distance": 24.0}}, "do not fit"), ({"applied": {"load": -5.0}}, "in tension"),
    ({"concentration": {"relief": 1.2}}, "from 0 to 1"), ({"layout": {"pitch": -1.0, "edge_distance": 24.0}}, "positive"), ({"glue": {}}, "does not read"), ({"units": "furlong"}, "units are one of")])
def test_a_joint_that_cannot_be_is_refused_in_words(changes, words):
    with pytest.raises(ValueError, match=words):
        answer(one_row(**changes))


def test_a_description_is_worked_out_here():
    table = describe_bolted(None, [
        stated("units", "mm-MPa"), stated("layout.pitch", 5, "D"), stated("layout.edge_distance", 1, "in"), stated("bolt.diameter", 0.25, "in"), stated("shear", "double"),
        stated("members.inner.half_thickness", 3.0), stated("members.outer.thickness", 2.5), stated("members.all.modulus", 72, "GPa"), stated("members.inner.modulus", 50, "GPa"),
        stated("bolt.modulus", 210, "GPa"), stated("rows.count", 3), stated("rows.all.spacing", 4, "D"), stated("applied.force", 2, "kN"), stated("applied.on", "half")])
    assert table["bolt"]["diameter"] == pytest.approx(6.35) and table["layout"] == {"pitch": pytest.approx(31.75), "edge_distance": pytest.approx(25.4)}
    assert table["members"] == {"inner": {"thickness": 6.0, "modulus": pytest.approx(50000)}, "outer": {"thickness": 2.5, "modulus": pytest.approx(72000)}}
    assert table["rows"] == [{"spacing": pytest.approx(25.4)}, {"spacing": pytest.approx(25.4)}, {}]
    assert table["applied"] == {"force": pytest.approx(4000), "on": "half"} and Bolted(table).load == pytest.approx(4000 / 0.03175)
    longer = describe_bolted(table, [stated("rows.count", 5)])
    assert longer["rows"] == [{"spacing": pytest.approx(25.4)}] * 4 + [{}]
    inches = describe_bolted(table, [stated("units", "US")])
    assert answer(inches)["rows"][0]["share"] == pytest.approx(answer(table)["rows"][0]["share"]) and inches["bolt"]["diameter"] == pytest.approx(0.25)
    assert describe_bolted(table, [stated("applied.load", 0)])["applied"] == {"on": "half"}  # the load is off; the next one is counted as this was
    assert "applied" not in describe_bolted(four_rows(), [stated("applied.load", 0)])
    assert describe_bolted(table, [stated("shear", "single")], whole=True) == {"units": "mm-MPa", "shear": "single"}


def test_what_a_description_cannot_state():
    with pytest.raises(ValueError, match="not a value"):
        describe_bolted(None, [stated("units", "US"), stated("bolt.colour", "red")])
    with pytest.raises(ValueError, match="stated twice"):
        describe_bolted(None, [stated("units", "US"), stated("bolt.diameter", 1), stated("bolt.diameter", 2)])
    with pytest.raises(MissingValues, match="bolt diameters"):
        describe_bolted(None, [stated("units", "US"), stated("layout.pitch", 5, "D")])
    with pytest.raises(ValueError, match="two halves"):
        describe_bolted(four_rows(shear="single"), [stated("applied.load", 5), stated("applied.on", "half")])
    with pytest.raises(ValueError, match="is in 'kg'"):
        describe_bolted(None, [stated("units", "US"), stated("bolt.diameter", 1, "kg")])
    assert bolted_path("rows.0.spacing") is None and bolted_path("members.middle.thickness") is None and bolted_path(3) is None


def test_the_words_of_a_description_say_what_each_value_became():
    entries = [stated("units", "US"), stated("kind", "patch"), stated("shear", "single"), stated("bolt.diameter", 6.35, "mm"), stated("members.outer.thickness", 0.08), stated("rows.count", 2),
               stated("layout.pitch", 5, "D"), stated("applied.load", 900)]
    assert bolted_words(describe_bolted(None, entries), entries) == [
        "in US", "a bolted patch over a hole", "the bolts in single shear", "the bolts: diameter 6.35 mm (0.25 in)", "the patch: thickness 0.08 in", "2 rows of bolts on each side of the hole",
        "the layout: spacing across the load 5 bolt diameters (1.25 in)", "the load: 900 lb/in on the whole joint"]


def test_a_load_is_said_as_it_was_typed_beside_what_it_became():
    said = lambda table, *entries: bolted_words(describe_bolted(table, list(entries)), list(entries))  # noqa: E731
    assert said(four_rows(), stated("applied.force", 90, "kN"), stated("layout.width", 210, "mm"))[0] == "the load: 90 kN in all"
    assert said(four_rows(), stated("applied.load", 0.25, "kN/mm")) == ["the load: 0.25 kN/mm (250 N/mm on the whole joint)"]
    assert said(four_rows(), stated("applied.load", 100, "N/mm"), stated("applied.on", "half")) == ["the load: 100 N/mm on half of it (200 N/mm on the whole joint)"]
    assert said(four_rows(), stated("applied.load", 0)) == ["no load"]


def test_values_of_one_input_are_compared():
    compared = compare_bolted(patch(), "rows.count", [1, 2, 3])
    assert [len(row["shares"]) for row in compared["rows"]] == [1, 2, 3]
    assert compared["rows"][2]["highest_bolt"] < compared["rows"][1]["highest_bolt"] < compared["rows"][0]["highest_bolt"]
    pitches = compare_bolted(patch(), "layout.edge_distance", [2, 15, 18])
    assert "refused" in pitches["rows"][0] and pitches["rows"][1]["rules_missed"] and "failure" in pitches["rows"][2]
    with pytest.raises(ValueError, match="2 to 12"):
        compare_bolted(patch(), "rows.count", [1])


# --------------------------------------------------------------------------------- the matrix, and loads counted on half (amendment 1)

@pytest.mark.parametrize("held", ["last_outer", "first_inner"])
def test_the_stiffness_matrix_gives_the_movements_and_the_bolt_loads(held):
    table = four_rows(members={"inner": {"thickness": 6.0, "modulus": 70000.0}, "outer": {"thickness": 2.0, "modulus": 110000.0}}, stiffness={"held": held})
    report = answer(table)
    matrix = report["matrix"]
    places = [(point["member"], point["row"]) for point in matrix["points"]]
    assert len(places) == 7 and (("inner", 1) if held == "first_inner" else ("outer", 4)) not in places
    rows = np.array(matrix["rows"])
    assert rows == pytest.approx(rows.T) and rows.shape == (7, 7)
    # each diagonal is the springs that meet at the point: the bolt, and the plate on either side of it
    bolt, inner, outer = matrix["bolt"], matrix["inner"], matrix["outer"]
    assert rows[places.index(("inner", 2)), places.index(("inner", 2))] == pytest.approx(bolt[1] + inner[0] + inner[1])
    assert rows[places.index(("outer", 1)), places.index(("outer", 1))] == pytest.approx(bolt[0] + outer[0])
    assert inner[0] == pytest.approx(70000 * 6 * 40 / 32) and outer[0] == pytest.approx(110000 * 2 * 2 * 40 / 32)
    # the matrix times the movements is the load on the one point it comes in at or leaves by, and nothing on the others
    forces = rows @ np.array(matrix["movement"])
    pulled = places.index(("outer", 4) if held == "first_inner" else ("inner", 1))
    assert forces[pulled] == pytest.approx(250 * 40) == pytest.approx(matrix["force"]) and np.delete(forces, pulled) == pytest.approx(np.zeros(6), abs=1e-6)
    moved = dict(zip(places, matrix["movement"])) | {("inner", 1) if held == "first_inner" else ("outer", 4): 0.0}
    for row in report["rows"]:
        slip = abs(moved[("inner", row["row"])] - moved[("outer", row["row"])])
        assert slip * bolt[row["row"] - 1] == pytest.approx(row["bolt_load"])


def test_loads_counted_on_half_are_answered_on_half_by_the_half_joint_method():
    whole = answer(four_rows(stiffness={"method": "half_joint"}, bolt={"diameter": 8.0, "modulus": 200000.0, "shear_strength": 600.0}))
    half = answer(four_rows(applied={"load": 250.0, "on": "half"}, bolt={"diameter": 8.0, "modulus": 200000.0, "shear_strength": 600.0}))
    assert half["half"] and half["stiffness"]["method"] == "half_joint" and "half" not in whole
    assert [row["bolt_load"] for row in half["rows"]] == pytest.approx([row["bolt_load"] / 2 for row in whole["rows"]])
    assert half["at"]["load"] == pytest.approx(125) and half["stiffness"]["bolt"] == pytest.approx(whole["stiffness"]["bolt"] / 2)
    assert half["failure"]["load"] == pytest.approx(whole["failure"]["load"] / 2) and half["failure"]["on_whole"] == pytest.approx(whole["failure"]["load"])
    assert half["failure"]["margin"] == pytest.approx(whole["failure"]["margin"])
    assert half["matrix"]["movement"] == pytest.approx(whole["matrix"]["movement"]) and half["matrix"]["force"] == pytest.approx(whole["matrix"]["force"] / 2)
    assert [row["inner"]["bearing"] for row in half["rows"]] == pytest.approx([row["inner"]["bearing"] for row in whole["rows"]])
    with pytest.raises(ValueError, match="two halves"):
        answer(one_row(applied={"on": "half"}))
    table = describe_bolted(four_rows(), [stated("applied.load", 100, "N/mm"), stated("applied.on", "half")])
    assert table["applied"] == {"load": 200.0, "on": "half"} and describe_bolted(table, [stated("applied.load", 60)])["applied"] == {"load": 120.0, "on": "half"}
    assert describe_bolted(table, [stated("shear", "single")])["applied"] == {"load": 200.0}


def test_a_metal_with_no_bearing_strength_bears_at_its_tension_strength_and_says_so():
    table = one_row()
    del table["members"]["outer"]["bearing_strength"]
    assert ("bearing", "outer") not in {(check["mode"], check["member"]) for check in answer(table)["checks"]}, "nothing is taken for a plate of no stated material"
    table["members"]["outer"]["material"] = "metal"
    report = answer(table)
    bearing = next(check for check in report["checks"] if (check["mode"], check["member"]) == ("bearing", "outer"))
    assert bearing["load"] == pytest.approx(500 * 8 * 3 / 40) and report["bearing_taken"] == ["the plate the load leaves through"] and report["asks"] == []
    assert any("on the safe side" in line and "bearing" in line for line in report["assumptions"])


# ------------------------------------------------------------------------------------- only what the answer turns on (amendment 3)

def test_one_plate_alone_is_checked_and_nothing_of_the_other_is_asked_for():
    table = {"units": "mm-MPa", "members": {"inner": {"thickness": 5.0, "bearing_strength": 500.0}}, "bolt": {"diameter": 9.0}, "rows": [{"bolt_load": 9000.0}]}
    assert bolted_missing(table) == []
    report = answer(table)
    assert report["units"]["load"] == "N" and report["strip"]["width"] is None and report["drawing"] is None  # with no width every load is a force
    assert report["rows"][0]["inner"]["bearing"] == pytest.approx(9000 / 45) and report["failure"]["load"] == pytest.approx(500 * 45)
    assert report["failure"]["margin"] == pytest.approx(1.5) and report["failure"]["words"] == "bearing in the plate" and report["names"]["outer"] == "the other plate"


def test_stated_bolt_loads_and_shares_need_no_stiffness():
    loads = [5000.0, 3000.0, 4000.0]
    table = {"units": "mm-MPa", "members": {"inner": {"thickness": 4.0}}, "bolt": {"diameter": 6.0}, "layout": {"pitch": 24.0}, "rows": [{"bolt_load": load} for load in loads]}
    assert bolted_missing(table) == []
    report = answer(table)
    assert [row["bolt_load"] for row in report["rows"]] == pytest.approx(loads) and report["shared"] == "stated"
    carried = [sum(loads[k:]) for k in range(3)]  # each row takes its bolt load out of the plate
    assert [row["inner"]["load"] for row in report["rows"]] == pytest.approx([load / 24 for load in carried])
    assert [row["inner"]["bearing"] for row in report["rows"]] == pytest.approx([load / 24 for load in loads])
    parts = {**table, "rows": [{"share": 0.5}, {"share": 0.2}, {"share": 0.3}], "applied": {"load": 500.0}}
    assert [row["bolt_load"] for row in answer(parts)["rows"]] == pytest.approx([6000, 2400, 3600])


def test_bolts_said_to_share_equally_need_no_moduli():
    table = {"units": "US", "shear": "double", "bolt": {"diameter": 0.25, "shear_strength": 90.0}, "rows": [{"bolts": 3}, {"bolts": 3}], "stiffness": {"method": "equal"}}
    assert bolted_missing(table) == []
    report = answer(table)
    assert report["shared"] == "equal" and [row["share"] for row in report["rows"]] == pytest.approx([0.5, 0.5])
    assert report["failure"]["load"] == pytest.approx(6 * 2 * 90e3 * math.pi * 0.25**2 / 4)
    assert report["rows"][0]["bolt_shear"] == pytest.approx(90.0)
    unlike = {**table, "stiffness": {}}
    assert any("modulus" in value for value in bolted_missing(unlike))


def test_the_net_section_at_its_average_and_a_metal_evened_out():
    metal = one_row()
    metal["members"] = {side: {**row, "material": "metal"} for side, row in metal["members"].items()}
    report, plain = answer(metal), answer({**metal, "concentration": {"method": "none"}})
    assert report["failure"]["mode"] == "net_section" and report["yielded"]["load"] == pytest.approx(plain["failure"]["load"])
    net = next(check for check in plain["checks"] if (check["mode"], check["member"]) == ("net_section", "inner"))
    assert net["load"] == pytest.approx(400 * 4 * 32 / 40) and "concentration" not in net
    assert "yielded" not in answer(one_row())  # of plates whose material is not stated nothing is said


def test_a_new_load_scales_the_bolt_loads_stated():
    table = {"units": "mm-MPa", "members": {"inner": {"thickness": 4.0}}, "bolt": {"diameter": 6.0}, "layout": {"pitch": 30.0}, "rows": [{"bolt_load": 6000.0}, {"bolt_load": 3000.0}]}
    after = describe_bolted(table, [stated("applied.load", 600, "N/mm")], False)
    assert [row["bolt_load"] for row in answer(after)["rows"]] == pytest.approx([12000, 6000])


def test_parts_stated_of_one_joint_are_not_another_joints():
    """ADR-0236 amendment 3: the parts of the load are the joint's as it was stated. One row takes all of it, and bolts set wider take more each."""
    shear, area = 300.0, math.pi * 64 / 4
    two = {"units": "mm-MPa", "shear": "single", "members": {"inner": {"thickness": 4.0, "bearing_strength": 500.0}}, "bolt": {"diameter": 8.0, "shear_strength": shear}, "layout": {"pitch": 32.0},
           "rows": [{"share": 0.6}, {"share": 0.4}], "applied": {"load": 600.0}}
    one = answer(describe_bolted(two, [stated("rows.count", 1)], False))
    assert one["rows"][0]["share"] == 1 and one["failure"]["load"] == pytest.approx(shear * area / 32)  # 471 N/mm, under the 600 on it
    assert one["failure"]["margin"] == pytest.approx(shear * area / 32 / 600 - 1)
    three = describe_bolted(two, [stated("rows.count", 3)], False)
    assert any("modulus" in value for value in bolted_missing(three))  # how three rows share is not what was said of two
    loads = {**two, "rows": [{"bolt_load": 9000.0}, {"bolt_load": 6000.0}, {"bolt_load": 5000.0}]}
    del loads["applied"]
    assert answer(loads)["at"]["load"] == pytest.approx(625)
    wider = answer(describe_bolted(loads, [stated("layout.pitch", 48, "mm")], False))
    assert wider["at"]["load"] == pytest.approx(625) and wider["rows"][0]["bolt_load"] == pytest.approx(0.45 * 625 * 48)
    assert wider["failure"]["margin"] == pytest.approx(shear * area / (0.45 * 625 * 48) - 1)
    fewer = answer(describe_bolted(loads, [stated("rows.count", 1)], False))
    assert fewer["at"]["load"] == pytest.approx(625) and fewer["rows"][0]["bolt_load"] == pytest.approx(20000)
    assert size_bolted(loads, "layout.pitch")["value"] == pytest.approx(shear * area / (0.45 * 625), rel=1e-6)  # 53.6 mm


def test_the_force_on_a_joint_of_known_width_stays_when_it_is_made_narrower():
    """ADR-0236 amendment 3: 9, 6 and 5 kN on the bolts of a 96 mm strap are 20 kN on a 60 mm one too, so narrowing cures nothing."""
    area = math.pi * 64 / 4
    strap = {"units": "mm-MPa", "shear": "single", "members": {"inner": {"thickness": 4.0, "bearing_strength": 500.0}}, "bolt": {"diameter": 8.0, "shear_strength": 300.0}, "layout": {"width": 96.0},
             "rows": [{"bolts": 1, "bolt_load": load} for load in (9000.0, 6000.0, 5000.0)]}
    for strength in (300.0, 150.0):
        table = {**strap, "bolt": {"diameter": 8.0, "shear_strength": strength}}
        for joint in (table, describe_bolted(table, [stated("layout.width", 60, "mm")], False)):
            report = answer(joint)
            assert report["at"]["force"] == pytest.approx(20000) and report["failure"]["margin"] == pytest.approx(strength * area / 9000 - 1)
    tension = {**strap, "members": {"inner": {"thickness": 4.0, "tension_strength": 90.0, "bearing_strength": 500.0, "material": "metal"}}, "layout": {"width": 60.0}}
    for row in compare_bolted(tension, "layout.width", [40, 80], "mm")["rows"]:
        assert row["failure"]["margin"] == pytest.approx(min(90 * (row["value"] - 8) * 4, 300 * area / 0.45) / 20000 - 1)
    # three across at a spacing are a whole joint as well: 60 kN however close they stand
    three = {**strap, "layout": {"pitch": 32.0}, "rows": [{**row, "bolts": 3} for row in strap["rows"]]}
    closer = answer(describe_bolted(three, [stated("layout.pitch", 24, "mm")], False))
    assert closer["at"]["force"] == pytest.approx(60000) and closer["rows"][0]["bolt_load"] == pytest.approx(9000)
    # so is a width with the spacing on it, with no bolts counted
    spaced = {**strap, "layout": {"width": 96.0, "pitch": 32.0}, "rows": [{"bolt_load": row["bolt_load"]} for row in strap["rows"]]}
    assert answer(spaced)["at"]["force"] == pytest.approx(60000)
    narrow = answer(describe_bolted(spaced, [stated("layout.width", 60, "mm")], False))
    assert narrow["at"]["force"] == pytest.approx(60000) and narrow["rows"][0]["bolt_load"] == pytest.approx(9000 * 96 / 60)


def test_a_total_force_stays_the_same_where_each_bolts_load_is_stated_too():
    """8 and 4 kN on the bolts of two rows, two in each, are the 24 kN stated in all. On a wider joint, or with three bolts across, it is still 24 kN,
    and with one row that row takes it all; a force given with a width nobody says is the joint's is so until the width is another."""
    table = {"units": "mm-MPa", "members": {"inner": {"thickness": 4.0, "bearing_strength": 600.0}}, "bolt": {"diameter": 6.0}, "layout": {"width": 60.0},
             "rows": [{"bolt_load": 8000.0, "bolts": 2}, {"bolt_load": 4000.0, "bolts": 2}]}
    for applied in ({"force": 24000.0}, {"force": 24000.0, "strip": 60.0}):
        loads = lambda *entries: [row["bolt_load"] for row in answer(describe_bolted(table | {"applied": applied}, list(entries)))["rows"]]  # noqa: B023, E731
        assert loads() == pytest.approx([8000, 4000])
        assert loads(stated("rows.all.bolts", 3)) == pytest.approx([16000 / 3, 8000 / 3])
        assert loads(stated("rows.count", 1)) == pytest.approx([12000])
    assert [row["bolt_load"] for row in answer(describe_bolted(table | {"applied": {"force": 24000.0}}, [stated("layout.width", 120, "mm")]))["rows"]] == pytest.approx([8000, 4000])
    # a spacing on a width that is stated is a whole joint too, with no count said: 60 kN on 96 mm is 32 kN on each 32 mm of a 60 mm one
    spaced = table | {"layout": {"pitch": 32.0, "width": 96.0}, "rows": [{"bolt_load": 9000.0}, {"bolt_load": 6000.0}, {"bolt_load": 5000.0}]}
    narrower = answer(describe_bolted(spaced, [stated("layout.width", 60, "mm")]))
    assert narrower["at"]["force"] == pytest.approx(60000) and [row["bolt_load"] for row in narrower["rows"]] == pytest.approx([14400, 9600, 8000])


def test_a_bolts_load_on_half_of_the_joint_is_on_one_plane_of_the_bolt():
    """ADR-0236 amendment 3: 5 kN on half of a double shear joint is 5 kN on the one plane there."""
    entries = [stated("units", "mm-MPa"), stated("shear", "double"), stated("applied.on", "half"), stated("rows.count", 2), stated("rows.all.bolts", 1), stated("rows.1.bolt_load", 5, "kN"),
               stated("rows.2.bolt_load", 3, "kN"), stated("bolt.diameter", 6, "mm"), stated("bolt.shear_strength", 200, "MPa"), stated("members.inner.thickness", 8, "mm"),
               stated("members.inner.bearing_strength", 260, "MPa"), stated("layout.width", 24, "mm")]
    report = answer(describe_bolted({}, entries, True))
    assert report["rows"][0]["bolt_shear"] == pytest.approx(5000 / (math.pi * 9)) and report["rows"][0]["bolt_load"] == pytest.approx(5000)
    assert report["failure"]["margin"] == pytest.approx(200 * math.pi * 9 / 5000 - 1)


def test_one_spacing_of_several_and_a_count_nobody_stated():
    table = {"units": "mm-MPa", "members": {"inner": {"thickness": 3.0, "bearing_strength": 500.0}}, "bolt": {"diameter": 6.0}, "layout": {"width": 30.0},
             "rows": [{"bolts": 1, "bolt_load": 5000.0, "spacing": 24.0}, {"bolts": 1, "bolt_load": 4000.0}, {"bolts": 1, "bolt_load": 3000.0}]}
    assert [row["inner"]["bearing"] for row in answer(table)["rows"]] == pytest.approx([5000 / 18, 4000 / 18, 3000 / 18])
    said = answer({**table, "rows": [{"bolt_load": 5000.0}, {"bolt_load": 3000.0}]})["assumptions"]
    assert any(line.startswith("It is not stated how many bolts each row has") for line in said) and "Each row is taken to have one bolt, as no number is stated." in said


# ------------------------------------------------------------------------------------------------------ one size found from the load (ADR-0236 amendment 4)

def test_a_size_is_the_one_whose_joint_just_carries_the_load():
    pitch = size_bolted({"units": "mm-MPa", "shear": "single", "bolt": {"diameter": 6.0, "shear_strength": 300.0}, "rows": [{}], "applied": {"load": 200.0}}, "layout.pitch")
    assert pitch["value"] == pytest.approx(300 * math.pi * 9 / 200, rel=1e-6) and pitch["sense"] == "most" and pitch["first"] == "shear of the bolts"
    pin = {"units": "mm-MPa", "shear": "double", "bolt": {"shear_strength": 420.0}, "rows": [{"bolts": 1}], "applied": {"force": 50000.0}}
    diameter = size_bolted(pin, "bolt.diameter")
    assert diameter["value"] == pytest.approx(math.sqrt(2 * 50000 / 420 / math.pi), rel=1e-6) and diameter["table"]["bolt"]["diameter"] == diameter["value"]
    lug = {"units": "mm-MPa", "bolt": {"diameter": 12.0}, "members": {"inner": {"bearing_strength": 600.0, "tension_strength": 400.0}}, "layout": {"width": 30.0}, "rows": [{"bolts": 1}],
           "concentration": {"method": "none"}, "applied": {"load": 1200.0}}
    thick = size_bolted(lug, "members.inner.thickness")
    assert thick["value"] == pytest.approx(max(1200 * 30 / (600 * 12), 1200 * 30 / (400 * 18)), rel=1e-6)
    assert [row["failure"]["margin"] > -1e-9 for row in thick["rows"]] == [False, True, True]


def test_a_spacing_under_a_total_force_is_a_least_and_a_size_past_which_the_joint_fails_again_is_named():
    """The solver review's case: all of the force is on one line of bolts, so the wider its strip the better."""
    plate = {"thickness": 4.0, "tension_strength": 400.0, "bearing_strength": 600.0, "shear_strength": 200.0, "concentration": 3.0, "material": "composite"}
    line = one_row(members={"inner": dict(plate), "outer": dict(plate)}, bolt={"diameter": 8.0, "shear_strength": 900.0}, applied={"force": 15000.0})
    found = size_bolted(line, "layout.pitch")
    assert found["sense"] == "least" and found["value"] == pytest.approx(8 + 3 * 15000 / (4 * 400), rel=1e-6) and found["one_line"] and "bolts" not in found
    assert (found["load"], found["load_unit"]) == (pytest.approx(15000), "N") and found["rows"][1]["failure"]["load"] == pytest.approx(15000)
    # a bolt big enough in bearing and small enough to leave the plate between the holes
    band = size_bolted(one_row(members={"inner": dict(plate, concentration=1.0), "outer": dict(plate, concentration=1.0)}, applied={"load": 700.0}) | {"layout": {"pitch": 40.0, "edge_distance": 60.0}}, "bolt.diameter")
    assert band["value"] == pytest.approx(700 * 40 / (600 * 4), rel=1e-6) and band["until"] == pytest.approx(40 - 700 * 40 / (400 * 4), rel=1e-6)
    assert "until" not in found


def test_a_count_is_the_fewest_that_carry_the_load_and_bolts_with_no_rows_stated_share_it_alike():
    table = {"units": "mm-MPa", "shear": "double", "bolt": {"diameter": 6.0, "shear_strength": 620.0}, "applied": {"force": 80000.0},
             "members": {"inner": {"thickness": 6.0, "bearing_strength": 400.0}, "outer": {"thickness": 4.0, "bearing_strength": 400.0}}}
    found = size_bolted(table, "rows.all.bolts")
    assert found["value"] == math.ceil(80000 / min(400 * 6 * 6, 400 * 2 * 4 * 6, 620 * 2 * math.pi * 9)) == 6 and found["assumed_row"]
    assert [row["value"] for row in found["rows"]] == [5, 6, 7] and found["stated"] is None
    rows = size_bolted({"units": "mm-MPa", "shear": "single", "bolt": {"diameter": 6.0, "shear_strength": 300.0}, "layout": {"pitch": 30.0}, "stiffness": {"method": "equal"}, "rows": [{}],
                        "applied": {"load": 700.0}}, "rows.count")
    assert rows["value"] == math.ceil(700 * 30 / (300 * math.pi * 9)) == 3


def test_a_size_that_no_value_makes_good_or_that_lacks_its_load_says_so():
    table = one_row(applied={"load": 5000.0})
    with pytest.raises(ValueError, match="No value carries that load: the most it reaches is"):
        size_bolted(table, "layout.edge_distance")
    with pytest.raises(MissingValues) as lacks:
        size_bolted(one_row(), "bolt.diameter")
    assert lacks.value.missing == ["the load the joint has to carry"]
    with pytest.raises(ValueError, match="is not a size that is worked out"):
        size_bolted(table, "members.inner.modulus")
    enough = size_bolted(one_row(applied={"load": 100.0}), "bolt.diameter")
    assert enough["stated"] == 8.0 and enough["value"] < 8.0


def test_past_the_size_found_the_joint_fails_again_and_the_size_says_where():
    """ADR-0236 amendment 4: a hole too wide or too close leaves too little plate, so a size may be held from both sides."""
    sheet = {"units": "mm-MPa", "shear": "double", "members": {"inner": {"thickness": 6.0, "tension_strength": 420.0, "bearing_strength": 800.0, "material": "metal"}}, "rows": [{}],
             "bolt": {"diameter": 20.0, "shear_strength": 600.0}, "layout": {"pitch": 32.0}, "applied": {"load": 1200.0}}
    big = size_bolted(sheet, "bolt.diameter")
    assert big["value"] == pytest.approx(1200 * 32 / (800 * 6), rel=1e-6) == pytest.approx(8) and big["stated"] == 20
    assert big["until"] == pytest.approx(32 * (1 - 1200 / (420 * 6)), rel=1e-6) and answer(sheet)["failure"]["margin"] < 0
    assert "each outer plate" in big["not_checked"] and big["assumptions"]
    close = size_bolted({**sheet, "bolt": {"diameter": 10.0, "shear_strength": 600.0}, "layout": {"pitch": 13.0}}, "layout.pitch")
    assert (close["value"], close["until"]) == (pytest.approx(800 * 6 * 10 / 1200, rel=1e-6), pytest.approx(10 / (1 - 1200 / (420 * 6)), rel=1e-6))


def test_the_bolts_across_a_width_are_a_whole_number_that_carries_the_load():
    """ADR-0236 amendment 4: the largest spacing need not divide the width, and one bolt more may leave too little plate."""
    strap = {"units": "mm-MPa", "shear": "double", "members": {"inner": {"thickness": 6.0, "tension_strength": 420.0, "bearing_strength": 1200.0, "material": "metal"}}, "rows": [{}],
             "bolt": {"diameter": 10.0, "shear_strength": 433.0}, "layout": {"width": 50.0}, "applied": {"load": 1700.0}}
    found = size_bolted(strap, "layout.pitch")
    assert found["value"] == pytest.approx(433 * 2 * math.pi * 25 / 1700, rel=1e-6) and found["over"] == 50 and found["bolts"] is None
    two = answer({**strap, "rows": [{"bolts": 2}]})
    assert two["failure"]["load"] == pytest.approx(420 * 6 * 30 / 50) and two["failure"]["load"] < 1700  # 1512 N/mm
    light = {**strap, "applied": {"load": 1450.0}}
    assert size_bolted(light, "layout.pitch")["bolts"] == 2


# ------------------------------------------------------------------- a stated Kte relieved, another bolt, strengths beyond any (amendment 6)

def test_a_composites_relief_is_taken_from_a_stated_concentration_too_and_is_never_a_metals():
    table = {"units": "mm-MPa", "shear": "double", "members": {"inner": {"thickness": 7.0, "tension_strength": 410.0, "bearing_strength": 5000.0, "concentration": 3.8, "material": "composite"},
                                                              "outer": {"thickness": 5.0, "tension_strength": 360.0, "bearing_strength": 5000.0, "concentration": 3.8, "material": "metal"}},
             "bolt": {"diameter": 9.0, "shear_strength": 5000.0}, "layout": {"pitch": 42.0, "edge_distance": 60.0}, "rows": [{}], "concentration": {"relief": 0.3}}
    at = lambda found, side: next(check for check in found["checks"] if (check["mode"], check["member"]) == ("net_section", side))  # noqa: E731
    found = answer(table)
    assert at(found, "inner")["concentration"] == pytest.approx(1 + 0.3 * 2.8) and at(found, "inner")["load"] == pytest.approx(410 * 7 * 33 / 42 / 1.84)
    assert at(found, "outer")["concentration"] == 3.8 and at(found, "outer")["load"] == pytest.approx(2 * 360 * 5 * 33 / 42 / 3.8), "a metal keeps its whole one"
    assert "Of the elastic stress concentration's excess over 1, 0.3 is kept in the middle plate, as you state." in found["assumptions"]
    assert "That relief is a composite's: the whole concentration stays in each outer plate." in found["assumptions"]
    assert found["relieved"] == [{"member": "the middle plate", "side": "inner", "stated": 3.8, "used": pytest.approx(1.84)}] and "relieved" not in answer(table | {"concentration": {"relief": 1.0}})
    # by the formula it is the composite's alone too, and with no material said it is both plates'
    bare = {side: {key: value for key, value in member.items() if key != "concentration"} for side, member in table["members"].items()}
    whole = answer({key: value for key, value in table.items() if key != "concentration"} | {"members": bare})
    eased = answer(table | {"members": bare})
    assert at(eased, "inner")["concentration"] == pytest.approx(1 + 0.3 * (at(whole, "inner")["concentration"] - 1)) and at(eased, "outer") == at(whole, "outer")
    unsaid = answer(table | {"members": {side: {key: value for key, value in member.items() if key != "material"} for side, member in table["members"].items()}})
    assert at(unsaid, "inner")["concentration"] == at(unsaid, "outer")["concentration"] == pytest.approx(1.84)


def in_holes(table, bolt, hole):
    return answer(table | {"bolt": {key: value for key, value in table["bolt"].items() if key not in ("holes", "hole_other")} | {"diameter": bolt, "hole_diameter": hole}})


def test_another_bolt_goes_in_the_holes_there_are_or_in_new_ones_and_the_weaker_counts_where_nothing_says_which():
    table = one_row(bolt={"diameter": 8.0, "hole_diameter": 9.0, "shear_strength": 1500.0}, layout={"pitch": 24.0, "edge_distance": 24.0}, concentration={"method": "none"}, applied={"load": 1200.0})
    for side in ("inner", "outer"):
        table["members"][side] |= {"thickness": 4.0, "tension_strength": 440.0, "bearing_strength": 1500.0, "shear_strength": 260.0}
    six = stated("bolt.diameter", 6, "mm")
    kept, new, unsaid = (describe_bolted(table, [six, *holes]) for holes in ([stated("bolt.holes", "kept")], [stated("bolt.holes", "new")], []))
    # by hand: 440 x 4 x (24 - hole) / 24, and in the new holes shear-out, 2 x 4 x 260 x (24 - 3.5) / 24 no less
    assert answer(kept)["failure"]["load"] == pytest.approx(1100) and answer(new)["failure"]["load"] == pytest.approx(440 * 4 * 17 / 24)
    assert answer(kept)["holes"] == {"hole": 9.0, "is": "kept", "said": True} and answer(new)["holes"] == {"hole": pytest.approx(7.0), "is": "new", "said": True}
    weaker = answer(unsaid)
    assert weaker["failure"]["load"] == pytest.approx(1100) and weaker["failure"]["margin"] == pytest.approx(1100 / 1200 - 1)
    assert weaker["holes"] == {"hole": 9.0, "is": "kept", "said": False, "other": pytest.approx(7.0), "other_load": pytest.approx(440 * 4 * 17 / 24)}
    assert bolted_words(kept, [six, stated("bolt.holes", "kept")]) == ["the bolts: diameter 6 mm, in the 9 mm holes there are"]
    assert bolted_words(new, [six, stated("bolt.holes", "new")]) == ["the bolts: diameter 6 mm, in new holes of 7 mm, the clearance as before"]
    assert bolted_words(unsaid, [six]) == ["the bolts: diameter 6 mm, in the 9 mm holes there are or in new ones of 7 mm, whichever is weaker, as it is not clear whether the holes stay"]
    # what is said later settles it, either way round
    for start in (kept, new, unsaid):
        for word, load in (("kept", 1100), ("new", 440 * 4 * 17 / 24)):
            assert answer(describe_bolted(start, [stated("bolt.holes", word)]))["failure"]["load"] == pytest.approx(load), (start["bolt"], word)
    # with the full stress concentration a wider hole may be the stronger: the weaker is still the one taken
    full = {key: value for key, value in table.items() if key != "concentration"}
    either = [in_holes(full, 6.0, hole)["failure"]["load"] for hole in (9.0, 7.0)]
    assert answer(describe_bolted(full, [six]))["failure"]["load"] == pytest.approx(min(either)) and either[0] > either[1]


def test_the_holes_said_to_stay_do_so_for_the_next_bolt_and_one_that_does_not_fit_them_has_new_ones():
    table = one_row(bolt={"diameter": 8.0, "hole_diameter": 9.0, "shear_strength": 600.0})
    kept = describe_bolted(table, [stated("bolt.diameter", 6, "mm"), stated("bolt.holes", "kept")])
    assert describe_bolted(kept, [stated("bolt.diameter", 5, "mm")])["bolt"] == {"diameter": 5.0, "hole_diameter": 9.0, "shear_strength": 600.0, "holes": "kept", "hole_other": pytest.approx(6.0)}
    unsaid = describe_bolted(describe_bolted(table, [stated("bolt.diameter", 6, "mm")]), [stated("bolt.diameter", 5, "mm")])
    assert unsaid["bolt"]["holes"] == "open" and unsaid["bolt"]["hole_other"] == 9.0 and unsaid["bolt"]["hole_diameter"] == pytest.approx(6.0)
    assert describe_bolted(unsaid, [stated("bolt.diameter", 8, "mm")])["bolt"] == table["bolt"], "back to the bolt the holes were drilled for"
    ten = describe_bolted(table, [stated("bolt.diameter", 10, "mm")])
    assert answer(ten)["holes"] == {"hole": pytest.approx(11.0), "is": "new", "said": True} and answer(ten)["failure"]["load"] == pytest.approx(in_holes(table, 10.0, 11.0)["failure"]["load"])
    with pytest.raises(ValueError, match="A bolt of 10 mm does not go in a hole of 9 mm"):
        describe_bolted(table, [stated("bolt.diameter", 10, "mm"), stated("bolt.holes", "kept")])
    for start in (kept, unsaid, ten):  # a hole that is stated stands
        assert describe_bolted(start, [stated("bolt.hole_diameter", 11, "mm")])["bolt"] == {"diameter": start["bolt"]["diameter"], "hole_diameter": 11.0, "shear_strength": 600.0}
    # with no hole stated each bolt has one of its own size, unless the holes are said to stay
    assert "hole_diameter" not in describe_bolted(one_row(), [stated("bolt.diameter", 6, "mm")])["bolt"] and "hole_diameter" not in describe_bolted(one_row(), [stated("bolt.diameter", 6, "mm"), stated("bolt.holes", "new")])["bolt"]
    assert describe_bolted(one_row(), [stated("bolt.diameter", 6, "mm"), stated("bolt.holes", "kept")])["bolt"]["hole_diameter"] == one_row()["bolt"]["diameter"]
    assert describe_bolted({"units": "mm-MPa", "bolt": {"hole_diameter": 8.3}}, [stated("bolt.diameter", 8, "mm")])["bolt"]["hole_diameter"] == 8.3, "the first bolt told goes in the hole told before it"
    inches = describe_bolted(kept, [stated("units", "US"), stated("bolt.diameter", 0.25, "in")])
    assert inches["bolt"]["hole_diameter"] == pytest.approx(9 / 25.4) and inches["bolt"]["hole_other"] - 0.25 == pytest.approx(1 / 25.4)


def test_bolts_compared_and_a_bolt_found_say_which_holes_they_are_in():
    table = one_row(bolt={"diameter": 8.0, "hole_diameter": 8.3, "shear_strength": 600.0})
    compared = compare_bolted(table, "bolt.diameter", [6, 8, 10], "mm")
    fresh = [min(in_holes(table, 6.0, 6.3)["failure"]["load"], in_holes(table, 6.0, 8.3)["failure"]["load"]), answer(table)["failure"]["load"], in_holes(table, 10.0, 10.3)["failure"]["load"]]
    assert [row["failure"]["load"] for row in compared["rows"]] == pytest.approx(fresh) and compared["clearance"] == pytest.approx(0.3)
    assert [(row["holes"]["is"], row["holes"]["said"]) for row in compared["rows"]][1:] == [("kept", True), ("new", True)] and not compared["rows"][0]["holes"]["said"]
    assert "clearance" not in compare_bolted(one_row(), "bolt.diameter", [6, 8]) and "clearance" not in compare_bolted(table, "layout.pitch", [40, 45])
    stays = compare_bolted(table, "bolt.diameter", [6, 8, 10], "mm", [stated("bolt.holes", "kept")])
    assert "clearance" not in stays and "does not go in a hole of 8.3 mm" in stays["rows"][2]["refused"] and stays["rows"][0]["holes"]["is"] == "kept"
    loaded = table | {"applied": {"load": 100.0}}
    sized = size_bolted(loaded, "bolt.diameter")
    assert sized["holes"]["is"] == "new" and sized["table"]["bolt"]["hole_diameter"] == pytest.approx(sized["value"] + 0.3)
    old = in_holes(loaded, sized["value"], 8.3)["failure"]
    assert sized["in_old"] == {"hole": 8.3, "load": pytest.approx(old["load"]), "enough": old["margin"] >= -1e-9}
    # in the holes there are the plate between them carries the same whatever the bolt: no bolt is enough where that is too little
    tight = one_row(bolt={"diameter": 8.0, "hole_diameter": 9.0, "shear_strength": 1500.0}, layout={"pitch": 24.0, "edge_distance": 24.0}, concentration={"method": "none"}, applied={"load": 1200.0})
    for side in ("inner", "outer"):
        tight["members"][side] |= {"thickness": 4.0, "tension_strength": 440.0, "bearing_strength": 1500.0, "shear_strength": 260.0}
    assert size_bolted(tight, "bolt.diameter")["in_old"]["enough"] is False
    with pytest.raises(ValueError, match="No value carries that load: the most it reaches is 1100 N/mm"):
        size_bolted(tight, "bolt.diameter", [stated("bolt.holes", "kept")])


@pytest.mark.parametrize("path, value, unit, asked", [
    ("bolt.shear_strength", 640, "GPa", "the bolts' shear strength (640 GPa is far above any material's)"),
    ("members.inner.tension_strength", 70, "Msi", "the inner plate's strength in tension (70 Msi is far above any material's)"),
    ("members.all.modulus", 72, "MPa", "the plates' modulus (72 MPa is far below a metal's or a composite's)"),
    ("bolt.modulus", 210000, "GPa", "the bolts' modulus (210000 GPa is far above any material's)")])
def test_a_strength_or_a_modulus_no_material_has_is_asked_for_again(path, value, unit, asked):
    with pytest.raises(MissingValues) as odd:
        describe_bolted(one_row(), [stated(path, value, unit)])
    assert odd.value.missing == [asked]


def test_a_metals_strength_in_the_wrong_unit_that_only_a_fibre_has_is_asked_for_again():
    with pytest.raises(MissingValues) as odd:
        describe_bolted(one_row(), [stated("members.inner.tension_strength", 440, "ksi"), stated("members.inner.material", "metal")])
    assert odd.value.missing == ["the inner plate's strength in tension (440 ksi is far above any metal's)"]
    assert describe_bolted(one_row(), [stated("members.inner.tension_strength", 440, "ksi"), stated("members.inner.material", "composite")])["members"]["inner"]["material"] == "composite"
    assert describe_bolted(one_row(), [stated("members.inner.tension_strength", 350, "ksi"), stated("members.inner.material", "metal")])["members"]["inner"]["tension_strength"] == pytest.approx(2413.2, rel=1e-4)


def test_the_strongest_materials_there_are_pass():
    table = describe_bolted(one_row(), [stated("members.inner.tension_strength", 5.8, "GPa"), stated("members.inner.modulus", 590, "GPa"), stated("members.outer.modulus", 1.1, "GPa")])
    assert table["members"]["inner"]["tension_strength"] == pytest.approx(5800)


# ------------------------------------------------------------------------------------------- two holes with one load (amendment 6, the second look)

def _smaller_bolt(diameter: float, hole: float, pitch: float, end: float, new: float, load: float | None, shear: float | None = None, **more) -> dict:
    """One row in single shear at average stress, plates 4 mm thick, whose bolts of 300 MPa decide; then a smaller bolt, with nothing said of the holes."""
    plate = {"thickness": 4.0, "tension_strength": 440.0, "bearing_strength": 800.0, "material": "metal"} | ({} if shear is None else {"shear_strength": shear})
    table = {"units": "mm-MPa", "shear": "single", "members": {"inner": dict(plate), "outer": dict(plate)}, "bolt": {"diameter": diameter, "hole_diameter": hole, "shear_strength": 300.0},
             "layout": {"pitch": pitch, "edge_distance": end}, "rows": [{}], "concentration": {"method": "none"}} | ({} if load is None else {"applied": {"load": load}}) | more
    return describe_bolted(table, [stated("bolt.diameter", new, "mm")])


def test_where_two_holes_carry_one_load_the_stresses_are_the_worse_ones():
    """10 mm bolts in 10.5 mm holes, then 6 mm bolts: 200 x 20 / (4 x (20 - 10.5)) = 105.3 MPa between the holes there are, 74.1 between new ones."""
    report = answer(_smaller_bolt(10, 10.5, 20, 30, 6, 200, 260))
    assert report["failure"]["mode"] == "bolt_shear" and report["holes"]["worst"] and not report["holes"]["said"]
    assert report["holes"]["other_load"] == pytest.approx(report["failure"]["load"])
    for side in ("inner", "outer"):
        assert report["rows"][0][side]["average"] == pytest.approx(200 * 20 / (4 * 9.5))
        assert report["rows"][0][side]["bearing"] == pytest.approx(200 * 20 / (4 * 6))  # on the bolt, whichever hole it is in
    kept, new = (answer(describe_bolted(_smaller_bolt(10, 10.5, 20, 30, 6, 200, 260), [stated("bolt.holes", which)])) for which in ("kept", "new"))
    lower = {(check["mode"], check["member"]): check["load"] for check in kept["checks"]}
    for check in new["checks"]:
        lower[check["mode"], check["member"]] = min(check["load"], lower[check["mode"], check["member"]])
    assert {(check["mode"], check["member"]): check["load"] for check in report["checks"]} == pytest.approx(lower)
    assert "worst" not in kept["holes"] and "worst" not in new["holes"]


def test_the_shear_strength_an_answer_names_does_for_both_holes():
    """20 mm bolts in 20 mm holes, 13 mm from the end, then 8 mm bolts at 100 N/mm: the holes there are need 100 x 60 / (2 x 4 x (13 - 10)) = 250 MPa, new
    ones 83.3. With 110 MPa stated the joint does not carry that load."""
    table = _smaller_bolt(20, 20, 60, 13, 8, 100)
    report = answer(table)
    assert report["at_most"] and report["holes"]["worst"]
    assert [entry["needed"] for entry in report["unchecked"] if entry["mode"] == "shear_out"] == pytest.approx([250, 250])
    stated_too = answer(describe_bolted(table, [stated("members.all.shear_strength", 249, "MPa")]))
    assert stated_too["failure"]["mode"] == "shear_out" and stated_too["failure"]["margin"] < 0 and stated_too["holes"]["is"] == "kept"
    assert answer(describe_bolted(table, [stated("members.all.shear_strength", 251, "MPa")]))["failure"]["margin"] > 0


@pytest.mark.parametrize("load", [None, 100.0])
def test_a_strength_named_for_the_weaker_hole_is_the_one_for_the_other_where_that_is_higher(load):
    """12 mm bolts in 12.5 mm holes, then 6 mm bolts of 1,500 MPa: the new hole decides by its higher stress concentration, and shear-out comes below that load
    first in the holes there are."""
    table = _smaller_bolt(12, 12.5, 60, 19, 6, load, concentration={"method": "end_distance"})
    table["bolt"]["shear_strength"] = 1500.0
    for plate in table["members"].values():
        plate["bearing_strength"] = 1500.0
    report = answer(table)
    assert report["failure"]["mode"] == "net_section" and report["holes"]["is"] == "new" and "worst" not in report["holes"]
    below = next(entry["below"] for entry in report["unchecked"] if entry["mode"] == "shear_out")
    assert below == pytest.approx(report["failure"]["load"] * 60 / (2 * 4 * (19 - 6.25)))
    under, over = (answer(describe_bolted(table, [stated("members.all.shear_strength", below * by, "MPa")])) for by in (0.99, 1.01))
    assert under["failure"]["mode"] == "shear_out" and over["failure"]["load"] == pytest.approx(report["failure"]["load"])


def test_with_no_strength_each_stress_is_the_higher_of_the_two_holes():
    table = _smaller_bolt(10, 10.5, 20, 30, 6, 200, concentration={"method": "end_distance"})
    table["bolt"].pop("shear_strength")
    for plate in table["members"].values():
        plate.pop("tension_strength"), plate.pop("bearing_strength")
    row = answer(table)["rows"][0]["inner"]
    both = [answer(describe_bolted(table, [stated("bolt.holes", which)]))["rows"][0]["inner"] for which in ("kept", "new")]
    assert row["average"] == pytest.approx(max(one["average"] for one in both)) and row["peak"] == pytest.approx(max(one["peak"] for one in both))


# ------------------------------------------------------------------------------------------------------------------ the factor of safety

SAME = ("failure", "checks", "rows", "at", "rules", "not_checked", "asks")


def test_a_factor_of_safety_changes_no_load_and_gives_the_margin_with_it():
    """The margin with the factor is the margin the same joint has under that many times the load, worked as a joint of its own."""
    for table in (one_row(applied={"load": 100.0}), one_row(shear="double", applied={"force": 9000.0}, layout={"width": 80.0, "edge_distance": 24.0}, rows=[{"bolts": 2}])):
        bare = answer(table)
        assert "safety" not in bare and "safety" not in answer(table | {"safety": {"factor": 1}})
        for factor in (1.25, 1.5, 3.0):
            kept = answer(table | {"safety": {"factor": factor}})
            more = answer(table | {"applied": {key: value * factor for key, value in table["applied"].items()}})
            assert all(kept[key] == bare[key] for key in SAME)
            assert kept["safety"]["margin"] == pytest.approx(more["failure"]["margin"]) and kept["safety"]["kept"] is (more["failure"]["margin"] >= 0)
            assert kept["safety"]["allows"] == pytest.approx(bare["failure"]["load"] / factor)
    assert set(answer(one_row(safety={"factor": 2.0}))["safety"]) == {"factor", "allows"}  # no load stated: what it allows


def test_a_factor_of_safety_kept_exactly_is_kept():
    """Bearing alone decides, at 600 x 8 x 4 / 40 = 480 N/mm: the load is 480 over the factor, whatever its last digit."""
    joint = one_row(members={"inner": {"thickness": 4.0, "tension_strength": 5000.0, "bearing_strength": 600.0, "shear_strength": 2500.0}, "outer": {"thickness": 30.0, "tension_strength": 5000.0, "bearing_strength": 700.0, "shear_strength": 1000.0}},
                    bolt={"diameter": 8.0, "shear_strength": 2000.0})
    assert answer(joint)["failure"]["load"] == pytest.approx(480)
    for factor in (1.1, 1.25, 1.28, 1.6, 2.0, 2.5, 3.2, 4.0, 5.0, 6.4):
        assert answer(joint | {"applied": {"load": 480 / factor}, "safety": {"factor": factor}})["safety"] == {"factor": factor, "allows": pytest.approx(480 / factor), "margin": 0.0, "kept": True}
        over = answer(joint | {"applied": {"load": 480.1 / factor}, "safety": {"factor": factor}})["safety"]
        assert over["kept"] is False and over["margin"] < 0


def test_a_factor_of_safety_is_stated_kept_and_taken_off():
    table = describe_bolted(one_row(applied={"load": 100.0}), [stated("safety.factor", 1.5)])
    assert table["safety"] == {"factor": 1.5} and "a factor of safety of 1.5 on the load" in " ".join(bolted_words(table, [stated("safety.factor", 1.5)]))
    assert describe_bolted(table, [stated("applied.load", 120, "N/mm")])["safety"] == {"factor": 1.5}
    off = describe_bolted(table, [stated("safety.factor", 1)])
    assert "safety" not in off and "no factor of safety" in " ".join(bolted_words(off, [stated("safety.factor", 1)]))
    with pytest.raises(ValueError, match="1 or more"):
        describe_bolted(table, [stated("safety.factor", 0.5)])
    with pytest.raises(MissingValues, match="150 is not usable"):
        describe_bolted(table, [stated("safety.factor", 150)])


def test_a_size_is_found_for_the_load_times_its_factor_of_safety():
    """The size at 1.5 times the load, worked as a load of its own, and the joint made with it keeps the factor and no more."""
    table = one_row(applied={"load": 160.0}, bolt={"shear_strength": 600.0})
    found, more = size_bolted(table | {"safety": {"factor": 1.5}}, "bolt.diameter"), size_bolted(table | {"applied": {"load": 240.0}}, "bolt.diameter")
    assert found["value"] == pytest.approx(more["value"]) and found["factor"] == 1.5 and "factor" not in more
    made = answer(describe_bolted(table | {"safety": {"factor": 1.5}}, [stated("bolt.diameter", found["value"], "mm")]))
    assert made["safety"]["kept"] is True and made["safety"]["margin"] == pytest.approx(0, abs=1e-3)


def test_the_strength_a_load_needs_is_for_the_load_with_its_factor():
    open_end = {"pitch": 40.0, "edge_distance": 24.0}
    members = {side: {key: value for key, value in one_row()["members"][side].items() if key != "shear_strength"} for side in ("inner", "outer")}
    needed = lambda **more: {one["mode"]: one["needed"] for one in answer(one_row(members=members, layout=open_end, applied={"load": 100.0}, **more))["unchecked"] if "needed" in one}  # noqa: E731
    bare, kept = needed(), needed(safety={"factor": 1.5})
    assert bare and kept == {mode: pytest.approx(1.5 * value) for mode, value in bare.items()}


# --------------------------------------------------------- what one bolt carries, a plate nothing settles (amendment 8)

def test_what_one_bolt_carries_is_its_strength_over_its_own_area():
    checks = {(check["mode"], check.get("member")): check for check in answer(one_row())["checks"]}
    assert checks[("bolt_shear", None)]["bolt"] == pytest.approx(600 * math.pi * 8**2 / 4)
    assert checks[("bearing", "inner")]["bolt"] == pytest.approx(600 * 8 * 4) and checks[("bearing", "outer")]["bolt"] == pytest.approx(700 * 8 * 3)
    assert not any("bolt" in check for (mode, _), check in checks.items() if mode == "net_section")
    # in double shear a bolt has two cuts
    assert {check["mode"]: check for check in answer(one_row(shear="double"))["checks"]}["bolt_shear"]["bolt"] == pytest.approx(2 * 600 * math.pi * 8**2 / 4)


def test_a_plate_said_to_be_nothing_with_no_end_is_worked_at_its_average_stress_and_says_so():
    bare = answer(one_row(layout={"pitch": 40.0}))
    net = {check["member"]: check for check in bare["checks"] if check["mode"] == "net_section"}
    assert net["inner"]["load"] == pytest.approx(400 * 4 * (40 - 8) / 40) and net["outer"]["load"] == pytest.approx(500 * 3 * (40 - 8) / 40)
    assert len(bare["averaged"]) == 2 and bare["at_most"], "shear-out behind the holes is not checked, so the load is the most it can be"
    assert any("A composite does not, and fails at less" in line for line in bare["assumptions"])
    metal = one_row(layout={"pitch": 40.0})
    for side in metal["members"].values():
        side["material"] = "metal"
    assert "averaged" not in answer(metal)
