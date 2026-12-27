"""An adherend or an adhesive of another material: what was given for the one before is dropped (ADR-0184 amendment 49)."""

import copy

import pytest

from anisotropy_engine.joint import MissingValues, describe_joint, joint_from_dict, joint_left_behind, joint_left_words, joint_other_parts, joint_report
from anisotropy_engine.joint_cases import joint_cases
from anisotropy_engine.joint_compare import compare_joint

LAP = {"units": "mm-MPa", "adherends": {"load_in": {"name": "steel", "modulus": 200000.0, "tension_strength": 900.0},
                                        "load_out": {"name": "right laminate", "modulus": 60000.0, "tension_strength": 900.0, "thermal_expansion": 2e-6, "free_length": 50.0}},
       "steps": [{"length": 20.0, "load_in_thickness": 2.0, "load_out_thickness": 2.0}],
       "adhesives": [{"name": "film adhesive", "shear_modulus": 700.0, "thickness": 0.15, "shear_strength": 35.0, "plastic_strain": 0.5, "peel_strength": 40.0, "tensile_modulus": 1900.0}], "applied": {"load": 250.0}}
PLY = {"layup": "[0/90/90/0]", "ply_thickness": 0.5, "E1": 140000.0, "E2": 9000.0, "G12": 5000.0, "nu12": 0.3, "F1t": 2000.0}


def said(path, value, unit=None):
    return {"path": path, "value": value, "unit": unit}


def out(key, value, unit=None):
    return said(f"adherends.load_out.{key}", value, unit)


def glue(key, value, unit=None):
    return said(f"adhesives.1.{key}", value, unit)


def of_plies():
    held = copy.deepcopy(LAP)
    held["adherends"]["load_out"] = dict(PLY)
    return held


@pytest.mark.parametrize("stated", [[out("modulus", 110, "GPa")], [out("modulus", 110, "GPa"), out("name", "right laminate titanium")], [out("modulus", 60, "GPa"), out("name", "glass laminate")],
                                    [said("steps.all.load_out_modulus", 110, "GPa")], [out("modulus", 60, "GPa")], [out("modulus", 8.702, "Msi")]])  # as stiff as the one before: nobody states again what stays
def test_another_adherend_leaves_its_strength_and_its_expansion(stated):
    assert {"adherends.load_out.tension_strength", "adherends.load_out.thermal_expansion"} <= set(joint_left_behind(LAP, stated))
    made = describe_joint(LAP, stated)
    assert "tension_strength" not in made["adherends"]["load_out"] and made["adherends"]["load_in"] == LAP["adherends"]["load_in"]
    assert made["adherends"]["load_out"]["free_length"] == 50.0  # the joint's, not the material's
    assert "load_out" in joint_report(joint_from_dict(made))["adhesives"][0]["breaks"]["missing"]


@pytest.mark.parametrize("stated", [[said("steps.1.length", 30, "mm")], [out("tension_strength", 500, "MPa")],
                                    [glue("thickness", 0.3, "mm")], [said("units", "US")]])
def test_what_is_no_other_material_leaves_nothing(stated):
    assert joint_left_behind(LAP, stated) == {}


def test_a_name_alone_leaves_the_modulus_too_and_asks_for_it():
    with pytest.raises(MissingValues, match="modulus"):
        describe_joint(LAP, [out("name", "titanium")])


@pytest.mark.parametrize("stated", [[glue("shear_modulus", 400, "MPa")], [glue("name", "paste adhesive")], [glue("shear_modulus", 700, "MPa"), glue("thickness", 0.3, "mm")], [glue("shear_modulus", 700, "MPa")], [said("adhesives.all.shear_modulus", 400, "MPa")]])
def test_another_adhesive_leaves_its_strengths_and_its_strains(stated):
    assert {f"adhesives.1.{key}" for key in ("shear_strength", "peel_strength", "plastic_strain", "tensile_modulus")} <= set(joint_left_behind(LAP, stated))


def test_an_adhesives_first_modulus_in_tension_completes_it():
    held = copy.deepcopy(LAP)
    del held["adhesives"][0]["tensile_modulus"]
    assert joint_left_behind(held, [glue("tensile_modulus", 1900, "MPa")]) == {}
    assert "adhesives.1.shear_modulus" not in joint_left_behind(LAP, [glue("tensile_modulus", 2500, "MPa")])


def test_another_ply_leaves_its_strengths_and_keeps_what_it_cannot_be_worked_without():
    assert joint_left_behind(of_plies(), [out("E1", 160, "GPa")]) == {"adherends.load_out.F1t": 2000.0}
    assert describe_joint(of_plies(), [out("E1", 160, "GPa")])["adherends"]["load_out"] == {**{k: v for k, v in PLY.items() if k != "F1t"}, "E1": 160000.0}
    four = [out("E1", 140, "GPa"), out("E2", 8, "GPa"), out("G12", 5, "GPa"), out("nu12", 0.3)]
    assert joint_left_behind(of_plies(), four) == {"adherends.load_out.F1t": 2000.0}
    assert joint_left_behind(of_plies(), [out("layup", "[0/0/0/0]")]) == {}


def test_what_a_new_modulus_leaves_standing_is_told_to_whoever_shows_the_change():
    assert joint_other_parts(of_plies(), [out("E1", 160, "GPa")]) == {"load_out": {f"adherends.load_out.{key}": PLY[key] for key in ("E2", "G12", "nu12", "ply_thickness")}}
    assert joint_other_parts(LAP, [glue("tensile_modulus", 2500, "MPa")]) == {"adhesive 1": {"adhesives.1.shear_modulus": 700.0}}
    assert joint_other_parts(LAP, [out("modulus", 110, "GPa"), glue("thickness", 0.3, "mm")]) == {"load_out": {}} and joint_other_parts(LAP, [out("free_length", 60, "mm")]) == {}


def test_plies_in_place_of_a_modulus_leave_the_rest_of_the_plate():
    made = describe_joint(LAP, [out(key, value) for key, value in PLY.items()])
    assert made["adherends"]["load_out"] == {**PLY, "free_length": 50.0}


def test_a_steps_own_modulus_goes_with_the_adherends():
    held = copy.deepcopy(LAP)
    held["steps"][0]["load_out_modulus"] = 50000.0
    assert "load_out_modulus" not in describe_joint(held, [out("modulus", 110, "GPa")])["steps"][0]


def test_keep_and_a_comparison_hold_everything_else_still():
    assert describe_joint(LAP, [out("modulus", 110, "GPa")], keep=True)["adherends"]["load_out"] == {**LAP["adherends"]["load_out"], "modulus": 110000.0}
    rows = compare_joint(LAP, "adhesives.1.shear_modulus", [{"value": 400, "unit": "MPa"}, {"value": 900, "unit": "MPa"}])["rows"]
    assert all(answer["elastic_limit_load"] for row in rows for answer in row["adhesives"])


def test_cases_of_another_material_say_what_they_do_not_use():
    found = joint_cases(LAP, [{"stated": []}, {"stated": [glue("shear_modulus", 400, "MPa")]}])["cases"]
    assert found[0]["differs"] == [] and found[1]["adhesives"][0]["elastic_limit_load"] is None
    assert "not used, as given for the material before: the shear strength of 35 MPa of the adhesive" in found[1]["differs"][-1]


def test_the_words_say_each_value_once_for_two_alike():
    held = copy.deepcopy(LAP)
    held["adherends"]["load_out"] = dict(held["adherends"]["load_in"])
    left = joint_left_behind(held, [said(f"adherends.{side}.modulus", 110, "GPa") for side in ("load_in", "load_out")])
    assert [row[:2] for row in joint_left_words(held, left)] == [("each adherend", "tension strength of 900 MPa")] * 2



def test_a_modulus_stated_step_by_step_leaves_the_strength_behind():
    held = {"units": "mm-MPa", "adherends": {side: {"modulus": 70000.0, "tension_strength": 300.0} for side in ("load_in", "load_out")},
            "steps": [{"length": 12.0, "load_in_thickness": 4.0, "load_out_thickness": 1.0}, {"length": 13.0, "load_in_thickness": 2.0, "load_out_thickness": 2.0}],
            "adhesives": [{"shear_modulus": 800.0, "thickness": 0.2, "shear_strength": 60.0}]}
    entry = lambda step, value: {"path": f"steps.{step}.load_out_modulus", "value": value, "unit": "MPa"}  # noqa: E731
    for stated in ([entry(1, 45000), entry(2, 45000)], [entry(1, 45000)], [entry("all", 45000)]):
        assert joint_left_behind(held, stated) == {"adherends.load_out.tension_strength": 300.0}
    assert joint_left_behind(held, [entry(1, 70000)]) == {}


def test_a_name_like_a_bolts_size_is_a_material_where_there_is_no_bolt():
    from anisotropy_engine.another_material import renamed
    assert not renamed("steel", "M50") and renamed("steel", "M50", sized=False) and not renamed("steel", "steel plate", sized=False)
