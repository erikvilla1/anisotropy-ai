"""A bonded joint's hand-worked answer checked by its solid model as one command (ADR-0231 amendment 3): the report keeps the
three steps apart, in the table's units; nothing a solid needs is guessed; a joint or a setting that cannot be modelled is
refused in words on the last line, with status 2."""

import json

import pytest

from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_fea import joint_check
from anisotropy_fea.calculix import ENV_VARIABLE, find_ccx
from anisotropy_fea.joint_check import PARTS, REFUSED, REPORT, check, main
from anisotropy_fea.joint_solid import AGREES_WITHIN, SolidJointError

needs_ccx = pytest.mark.skipif(find_ccx() is None, reason=f"CalculiX not found: set {ENV_VARIABLE} or put ccx on PATH (docs/installation-fea-tools.md)")

# Test values only: a made-up joint of two steps, not any source's numbers.
TABLE = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 60000}, "load_out": {"modulus": 105000}},
         "steps": [{"length": 8, "load_in_thickness": 2.0, "load_out_thickness": 0.8}, {"length": 10, "load_in_thickness": 1.0, "load_out_thickness": 1.8}],
         "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 24, "name": "paste"}], "applied": {"load": 200}}
STATED = {"width": 10.0, "poisson_load_in": 0.3, "poisson_load_out": 0.3, "poisson_adhesive": 0.35}


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    return check(TABLE, 0, out=tmp_path_factory.mktemp("joint-check"), meshes=3, **STATED)


@needs_ccx
def test_the_model_is_first_held_to_the_hand_answer_under_the_hand_calculations_assumptions(report):
    held = report["hand_assumptions"]
    assert held["agrees"] and held["agrees_within"] == AGREES_WITHIN
    assert held["largest_shear_difference"] < AGREES_WITHIN and held["largest_force_difference"] < AGREES_WITHIN
    hand = joint_report(joint_from_dict(TABLE | {"stations": {"divisions": 4}}))["adhesives"][0]["at_load"]
    assert [row["hand"] for row in held["stations"]] == pytest.approx([station["shear"] for station in hand["stations"]], rel=1e-9)


@needs_ccx
def test_the_solid_as_stated_is_a_series_of_meshes_with_every_value_judged_and_the_bond_carrying_the_load(report):
    solid = report["solid"]
    assert len(solid["meshes"]) == 3 and solid["meshes"][0]["elements"] < solid["meshes"][-1]["elements"]
    assert solid["meshes"][-1]["end_size"] == pytest.approx(0.2), "the finest mesh's bricks at a step's end are the adhesive's thickness long, in mm"
    assert {value["name"] for value in solid["values"]} >= {"inside 1 0.5", "start 1", "end 2", "point shear", "point peel"}
    assert all(isinstance(value["settled"], bool) and len(value["on_each_mesh"]) == 3 for value in solid["values"])
    assert solid["bond_carries_the_load_within"] < 1e-6
    assert solid["settled"] == (solid["inside_settled"] and solid["near_ends_settled"]) and solid["words"]
    assert not solid["points_settled"], "a value at a square corner is never said to have settled"
    assert solid["along"][0]["x"] > 0 and solid["along"][-1]["x"] < 18 and {"shear", "peel", "step"} <= set(solid["along"][0])


@needs_ccx
def test_the_two_answers_stand_side_by_side_in_the_tables_units_at_the_ends_and_quarter_points_of_every_step(report):
    beside = report["beside"]
    places = beside["places"]
    assert len(places) == 2 * PARTS + 1 and [row["x"] for row in places] == pytest.approx([0, 2, 4, 6, 8, 10.5, 13, 15.5, 18])
    assert [row["at"] for row in places] == ["start", "inside", "inside", "inside", "end", "inside", "inside", "inside", "end"]
    assert beside["largest_hand_shear"] == pytest.approx(max(abs(row["hand"]) for row in places))
    for row in places:
        assert row["difference"] == pytest.approx((row["solid"] - row["hand"]) / beside["largest_hand_shear"])
    assert beside["largest_difference_inside"] < 0.1 <= beside["largest_difference"], "inside the steps the two are close; at the bond's free ends they are not"
    assert report["units"] == {"force": "N/mm", "stress": "MPa", "length": "mm"} and report["load"] == 200 and report["load_is"] == "the load stated"
    assert report["adhesive"] == {"number": 1, "name": "paste"} and report["stated"] == STATED
    assert report["headline"].startswith("Under the hand calculation's assumptions the solid agrees with it within") and report["leaves_out"]


@needs_ccx
def test_a_joint_with_no_load_is_checked_at_the_adhesives_elastic_limit_load(tmp_path):
    table = {key: value for key, value in TABLE.items() if key != "applied"}
    report = check(table, 0, out=tmp_path, meshes=3, **STATED)
    limit = joint_report(joint_from_dict(table))["adhesives"][0]["elastic_limit_load"]
    assert report["load"] == pytest.approx(limit) and report["load_is"] == "the adhesive's elastic limit load"
    assert report["beside"]["largest_hand_shear"] == pytest.approx(24)


def test_what_a_solid_needs_is_never_guessed_and_what_cannot_be_is_refused_in_words(tmp_path):
    for change, words in (({"width": 0.0}, "width must be greater than zero"), ({"poisson_adhesive": 0.5}, "adhesive's Poisson's ratio must be from 0 to less than 0.5"),
                          ({"poisson_load_in": -0.1}, "load-in adherend's Poisson's ratio"), ({"width": float("nan")}, "width must be a number")):
        with pytest.raises(SolidJointError, match=words):
            check(TABLE, 0, out=tmp_path, **(STATED | change))
    with pytest.raises(SolidJointError, match="adhesive 2 is not one of them"):
        check(TABLE, 1, out=tmp_path, **STATED)


def test_a_hand_answer_past_the_adhesives_yield_is_not_held_to_an_elastic_solid(tmp_path):
    yielding = TABLE | {"adhesives": [TABLE["adhesives"][0] | {"plastic_strain": 0.5}], "applied": {"load": 230}}
    limit = joint_report(joint_from_dict(yielding))["adhesives"][0]["elastic_limit_load"]
    assert limit < 230  # past the elastic limit and below the load it fails at
    with pytest.raises(SolidJointError, match="past the adhesive's elastic limit"):
        check(yielding, 0, out=tmp_path, **STATED)


def test_a_joint_sheared_in_its_plane_is_not_held_to_a_strip_pulled_along_it(tmp_path):
    sheared = TABLE | {"adherends": {side: row | {"shear_modulus": 5000} for side, row in TABLE["adherends"].items()}, "applied": {"shear": 50}}
    with pytest.raises(SolidJointError, match="in shear in its plane"):
        check(sheared, 0, out=tmp_path, **STATED)


def test_a_joint_worked_with_its_adherends_shear_through_their_thickness_is_not_held_to_the_solid_model(tmp_path):
    thick = TABLE | {"adherends": {side: row | {"transverse_shear_modulus": 4000} for side, row in TABLE["adherends"].items()}}
    with pytest.raises(SolidJointError, match="transverse shear moduli"):
        check(thick, 0, out=tmp_path, **STATED)


def test_a_joint_worked_after_a_temperature_change_is_not_held_to_the_solid_model(tmp_path):
    cooled = TABLE | {"adherends": {side: row | {"thermal_expansion": value} for (side, row), value in zip(TABLE["adherends"].items(), (9e-6, 2e-6), strict=True)}, "temperature": {"change": -100}}
    with pytest.raises(SolidJointError, match="temperature change"):
        check(cooled, 0, out=tmp_path, **STATED)


def test_the_command_refuses_on_its_last_line_with_status_2_and_asks_for_every_stated_value(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(joint_check, "find_ccx", lambda: "ccx")
    stated = tmp_path / "joint.json"
    stated.write_text(json.dumps(TABLE | {"steps": []}), encoding="utf-8")
    options = ["--out", str(tmp_path / "out"), "--width", "10", "--poisson-load-in", "0.3", "--poisson-load-out", "0.3", "--poisson-adhesive", "0.35"]
    assert main([str(stated), *options]) == REFUSED
    assert capsys.readouterr().out.strip().splitlines()[-1] == "refused: A joint needs at least one step"
    assert not (tmp_path / "out" / REPORT).exists()
    stated.write_text(json.dumps(TABLE), encoding="utf-8")
    assert main([str(stated), *options, "--adhesive", "3"]) == REFUSED and "adhesive 3 is not one of them" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main([str(stated), "--out", str(tmp_path / "out"), "--width", "10"])  # the Poisson's ratios are not optional


@needs_ccx
def test_the_finest_mesh_is_kept_as_a_pictures_data_with_every_brick_placed_and_valued(report):
    view, solid = report["view"], report["solid"]
    parts = {part["region"]: part for part in view["parts"]}
    assert list(parts) == ["load_out", "adhesive", "load_in"]
    assert sum(len(part["cells"]) // 3 for part in parts.values()) == solid["meshes"][-1]["elements"]
    for part in parts.values():
        count = len(part["cells"]) // 3
        assert count and all(len(part[key]) == count for key in ("axial", "shear", "peel", "equivalent"))
        assert max(part["cells"][0::3]) < len(view["xs"]) - 1 and max(part["cells"][1::3]) < len(view["ys"]) - 1 and max(part["cells"][2::3]) < len(view["zs"]) - 1
        assert all(value >= 0 for value in part["equivalent"])
    assert view["xs"][0] < 0 < view["xs"][-1] and view["ys"][0] == 0 and view["ys"][-1] == pytest.approx(STATED["width"]) and view["zs"][0] == 0
    # the bricks of the adhesive, weighed by their size, give the mean shear the report's own profile gives
    glue = parts["adhesive"]
    ys, zs = view["ys"], view["zs"]
    i, j, k = glue["cells"][0::3], glue["cells"][1::3], glue["cells"][2::3]
    first = [n for n in range(len(i)) if i[n] == min(i)]
    weight = [(ys[j[n] + 1] - ys[j[n]]) * (zs[k[n] + 1] - zs[k[n]]) for n in first]
    mean = sum(glue["shear"][n] * w for n, w in zip(first, weight)) / sum(weight)
    assert mean == pytest.approx(solid["along"][0]["shear"], rel=2e-3)
    assert glue["shear_strain"] == pytest.approx([value / 800 for value in glue["shear"]], rel=2e-3) and "shear_strain" not in parts["load_in"]
    setup = view["setup"]
    assert setup["held"]["x"] == pytest.approx(view["xs"][-1]) and setup["pulled"]["x"] == pytest.approx(view["xs"][0])
    assert setup["pulled"]["traction"] == pytest.approx(report["load"] / TABLE["steps"][0]["load_in_thickness"])


# A double lap stated whole (ADR-0231 amendment 6): a made-up plate of 4 mm stepped between two straps, the plate carrying the load out.
DOUBLE = {"units": "mm-MPa", "middle": "load_out", "adherends": {"load_in": {"modulus": 60000}, "load_out": {"modulus": 105000}},
          "steps": [{"length": 8, "load_in_thickness": 2.0, "load_out_thickness": 2.4}, {"length": 10, "load_in_thickness": 1.0, "load_out_thickness": 4.0}],
          "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 24}], "applied": {"load": 400}}


def turned(table: dict) -> dict:
    """The same double lap written from its other end: the plate carries the load in."""
    other = {"load_in": "load_out", "load_out": "load_in"}
    return table | {"middle": other[table["middle"]], "adherends": {other[side]: row for side, row in table["adherends"].items()},
                    "steps": [{"length": s["length"], "load_in_thickness": s["load_out_thickness"], "load_out_thickness": s["load_in_thickness"]} for s in reversed(table["steps"])]}


@pytest.fixture(scope="module")
def whole(tmp_path_factory):
    return check(DOUBLE, 0, out=tmp_path_factory.mktemp("double"), meshes=3, **STATED | {"poisson_load_out": 0.25})


@needs_ccx
def test_a_double_lap_stated_whole_is_checked_as_its_half_with_every_load_the_whole_joints(whole, tmp_path):
    half = {key: value for key, value in DOUBLE.items() if key != "middle"} | {
        "steps": [step | {"load_out_thickness": step["load_out_thickness"] / 2} for step in DOUBLE["steps"]], "applied": {"load": 200}}
    alone = check(half, 0, out=tmp_path, meshes=3, **STATED | {"poisson_load_out": 0.25})
    assert (whole["middle"], whole["bonds"]) == ("load_out", 2) and whole["load"] == pytest.approx(400) and alone["load"] == pytest.approx(200)
    assert whole["hand_assumptions"]["agrees"] and whole["hand_assumptions"]["stations"] == alone["hand_assumptions"]["stations"]
    assert [f["solid"] for f in whole["hand_assumptions"]["forces"]] == pytest.approx([2 * f["solid"] for f in alone["hand_assumptions"]["forces"]])
    assert whole["solid"]["along"] == alone["solid"]["along"] and whole["beside"] == alone["beside"]
    assert whole["view"]["mirrored"] is True and "mirrored" not in alone["view"]
    # and the hand answer beside it is the one the joint's own report gives
    stations = joint_report(joint_from_dict(DOUBLE | {"stations": {"divisions": PARTS}}))["adhesives"][0]["at_load"]["stations"]
    assert [place["hand"] for place in whole["beside"]["places"]] == pytest.approx([s["shear"] for s in stations])


@needs_ccx
def test_a_double_lap_whose_middle_carries_the_load_in_is_the_same_joint_from_its_other_end(whole, tmp_path):
    other = check(turned(DOUBLE), 0, out=tmp_path, meshes=3, **STATED | {"poisson_load_in": 0.25})
    assert other["hand_assumptions"]["agrees"] and other["middle"] == "load_in"
    there, here = whole["solid"]["along"], other["solid"]["along"][::-1]
    assert [c["shear"] for c in here] == pytest.approx([c["shear"] for c in there], rel=1e-9) and [c["peel"] for c in here] == pytest.approx([c["peel"] for c in there], rel=1e-9)
    assert [c["x"] for c in here] == pytest.approx([18 - c["x"] for c in there]) and [c["step"] for c in here] == [3 - c["step"] for c in there]
    assert other["beside"]["largest_difference"] == pytest.approx(whole["beside"]["largest_difference"])
    view, first = other["view"], whole["view"]
    parts, others = ({part["region"]: part for part in each["parts"]} for each in (view, first))
    # the plate in the middle is the load-in adherend, its middle plane at height 0, and it is the end held
    assert {parts["load_in"]["cells"][n + 2] for n in range(0, len(parts["load_in"]["cells"]), 3)} >= {0} and len(parts["load_in"]["cells"]) == len(others["load_out"]["cells"])
    assert view["xs"] == pytest.approx([18 - x for x in first["xs"][::-1]], abs=1e-5) and view["zs"] == first["zs"]
    assert (view["setup"]["held"]["region"], view["setup"]["pulled"]["region"]) == ("load_in", "load_out") and view["setup"]["held"]["x"] == pytest.approx(view["xs"][0])
    assert view["setup"]["pulled"]["traction"] == pytest.approx(first["setup"]["pulled"]["traction"]) and view["setup"]["pulled"]["x"] == pytest.approx(view["xs"][-1])
    cells = lambda part: sorted(zip(part["cells"][0::3], part["cells"][1::3], part["cells"][2::3], part["shear"], strict=True))  # noqa: E731
    last = len(view["xs"]) - 2
    assert cells(parts["adhesive"]) == cells(others["adhesive"] | {"cells": [last - n if k % 3 == 0 else n for k, n in enumerate(others["adhesive"]["cells"])]})
