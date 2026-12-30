"""A ply of another material leaves what was measured on the one before (ADR-0136 amendment 19)."""

import copy

import pytest

from anisotropy_engine.repair import MissingRepairValues, RepairChange, change_repair, ply_needs, preview_change, repair_from_dict
from anisotropy_engine.repair.changes import Stated, in_units, left_of_before
from anisotropy_engine.repair.repair_file import EVERY_ENERGY, STRENGTHS

PLY = {"name": "carbon epoxy A", "E1": 151000.0, "E2": 8700.0, "G12": 4600.0, "nu12": 0.31, "ply_thickness": 0.19, "nu23": 0.43, "F1t": 2450.0, "F1c": 1380.0,
       "F2t": 61.0, "F2c": 212.0, "F6": 93.0, "fibre_tension_energy": 71.0, "fibre_compression_energy": 64.0, "matrix_tension_energy": 0.27, "matrix_shear_energy": 0.71,
       "shear_yield": 47.0, "shear_hardening": 410.0, "shear_hardening_power": 0.53}
MEASURED = {*STRENGTHS, *EVERY_ENERGY, "shear_yield", "shear_hardening", "shear_hardening_power"}
HELD = MEASURED & set(PLY)
LAW = {"between": "plies", "peel_strength": 52.0, "shear_strength": 81.0, "peel_energy": 0.24, "shear_energy": 0.83}
BASE = {"units": "mm-MPa", "parent": {**PLY, "layup": [0, 90, 0, 90, 90, 0, 90, 0]}, "damage": {"diameter": 22.0}, "steps": {"count": 4, "length": 11.0},
        "patch": {**PLY, "name": "carbon epoxy B", "F1t": 2310.0}, "cover": {**PLY, "layup": [0], "overlap": 11.0},
        "adhesive": {"shear_modulus": 870.0, "thickness": 0.14, "shear_strength": 33.0, "poisson": 0.36, "peel_strength": 41.0, "peel_energy": 0.6, "shear_energy": 1.9},
        "delamination": LAW, "panel": {"length": 260.0, "width": 180.0}, "applied": {"load": 90.0}}
TABLES = ("parent", "patch", "cover")


def said(path, value=None, unit=None, text=None):
    return Stated(path=path, value=value, unit=unit, text=text)


def changed(*stated, data=BASE):
    return change_repair(data, RepairChange(action="describe", stated=stated))


def words(*stated, data=BASE):
    return preview_change(data, RepairChange(action="describe", stated=stated))["words"]


def constants(table, **more):
    values = {"E1": 43.0, "E2": 11.0, "G12": 4.2}
    return (*(said(f"{table}.{key}", value, "GPa") for key, value in values.items()), said(f"{table}.nu12", 0.27))


@pytest.mark.parametrize("table", TABLES)
def test_another_name_another_modulus_or_four_constants_leave_every_measured_value_behind(table):
    for stated in ((said(f"{table}.name", text="glass epoxy"), *constants(table), said(f"{table}.ply_thickness", 0.19, "mm")), (said(f"{table}.E1", 43.0, "GPa"),), constants(table),
                   (said(f"{table}.E1", 151.0, "GPa"),)):  # stated again at the value it had: nobody states what stays
        out = changed(*stated)
        assert not MEASURED & set(out[table]), stated
        for other in set(TABLES) - {table}:
            assert out[other] == BASE[other], "a ply the change does not name keeps its own"
        repair, load = repair_from_dict(out)
        assert any(need["path"] == f"{table}.F1t" for need in ply_needs(repair, load)), "the run to failure asks for the new strengths"


def test_a_modulus_alone_keeps_what_the_ply_cannot_be_worked_without_and_says_so():
    out = changed(said("patch.E1", 43.0, "GPa"))["patch"]
    assert out == {"E1": 43000.0, "E2": 8700.0, "G12": 4600.0, "nu12": 0.31, "ply_thickness": 0.19, "nu23": 0.43, "name": "The patch ply as described"}
    assert "(E2, G12, nu12, nu23 and the ply's thickness as before)" in words(said("patch.E1", 43.0, "GPa"))
    whole = changed(*constants("patch"))["patch"]
    assert "nu23" not in whole and whole["ply_thickness"] == 0.19
    assert "(the ply's thickness as before)" in words(*constants("patch"))


def test_another_material_by_name_asks_for_every_constant_it_leaves_out():
    with pytest.raises(MissingRepairValues) as raised:
        changed(said("parent.name", text="glass epoxy"), said("parent.E1", 43.0, "GPa"))
    assert raised.value.missing == ["the laminate's E2, G12 and \u03bd12", "the laminate's ply thickness"]
    with pytest.raises(MissingRepairValues, match="the cover plies' material"):
        changed(said("cover.name", text="glass epoxy"))


@pytest.mark.parametrize("stated", [(said("parent.ply_thickness", 0.21, "mm"), said("patch.ply_thickness", 0.21, "mm"), said("cover.ply_thickness", 0.21, "mm")), (said("patch.nu23", 0.4),), (said("patch.name", text="patch ply"),), (said("patch.name", text="Carbon Epoxy B"),),
                                    (said("steps.length", 9.0, "mm"),), (said("applied.load", 120.0),), (said("units", text="US"),), (said("adhesive.shear_strength", 28.0, "MPa"),)])
def test_what_is_no_other_material_leaves_nothing_behind(stated):
    out = changed(*stated)
    assert all(HELD <= set(out[table]) for table in TABLES) and set(out["delamination"]) == set(LAW)
    assert left_of_before(BASE, out) == {} and "Not used" not in words(*stated)


def test_every_value_taken_out_is_said_with_its_number_in_the_units_the_repair_is_left_in():
    line = words(said("patch.E1", 43.0, "GPa"))
    for part in ("the patch, F1t 2,310 MPa, F1c 1,380 MPa", "F6 93 MPa", "matrix shear energy 0.71 N/mm", "shear yield 47 MPa", "shear hardening power 0.53",
                 "between the patch\u2019s plies, strength in peel 52 MPa, strength in shear 81 MPa, fracture energy in peel 0.24 N/mm", "one solid that cannot part"):
        assert part in line, part
    us = in_units(BASE, "US")
    out = changed(said("units", text="US"), said("patch.E1", 6.0, "Msi"))
    left = left_of_before(BASE, out)
    assert left["patch.F1t"] == us["patch"]["F1t"] and set(left) == {f"patch.{key}" for key in HELD} | {f"delamination.{key}" for key in LAW if key != "between"}


def test_the_law_between_the_patchs_plies_goes_with_the_patchs_and_the_covers_material():
    assert "delamination" not in changed(said("patch.library", text="im7-8552"))
    assert "delamination" in changed(said("parent.E1", 43.0, "GPa"))
    assert "delamination" not in changed(said("cover.E1", 43.0, "GPa")), "the cover plies part from the patch's by the same law"
    alike = {**copy.deepcopy(BASE), "patch": {"layup": [0, 90, 90, 0]}}  # a patch of the laminate's own ply
    assert "delamination" not in changed(said("parent.E1", 43.0, "GPa"), data=alike)
    assert "delamination" in BASE and "F1t" in BASE["patch"], "the repair changed is a copy"


def test_a_woven_ply_changed_for_another_is_said_to_be_a_tape_unless_its_weave_is_stated():
    cloth = {key: value for key, value in PLY.items() if "energy" not in key and key != "nu23"} | {"weave": "woven"}
    data = {**copy.deepcopy(BASE), "patch": cloth}
    del data["delamination"]
    stated = (said("patch.name", text="glass"), *constants("patch"), said("patch.ply_thickness", 0.19, "mm"))
    assert "weave" not in changed(*stated, data=data)["patch"] and "a unidirectional tape, as no weave is stated for it" in words(*stated, data=data)
    assert changed(*stated, said("patch.weave", text="woven"), data=data)["patch"]["weave"] == "woven"
    assert changed(said("patch.E1", 60.0, "GPa"), data=data)["patch"]["weave"] == "woven"
    assert "its other values stand as they were" in words(said("patch.weave", text="tape"), data=data)


def test_a_low_and_a_high_of_the_adhesive_before_do_not_pass_to_a_new_one():
    data = {**copy.deepcopy(BASE), "range": {"adhesive.shear_strength": [25.0, 40.0], "patch.F1t": [2100.0, 2500.0], "parent.F1t": [2100.0, 2600.0]}}
    out = changed(said("adhesive.shear_modulus", 700.0, "MPa"), said("adhesive.thickness", 0.14, "mm"), said("adhesive.shear_strength", 30.0, "MPa"), said("patch.E1", 43.0, "GPa"), data=data)
    assert out["range"] == {"parent.F1t": [2100.0, 2600.0]}


@pytest.mark.parametrize("name", ["new material", "the new ply", "New laminate material", "as the laminate", "parent material", "the laminate", "the skin's ply"])
def test_a_name_that_is_more_than_the_plies_own_is_another_material(name):
    out = changed(said("patch.name", text=name), *constants("patch"), said("patch.ply_thickness", 0.19, "mm"))["patch"]
    assert out["name"] == name and not set(out) & {"F1t", "matrix_tension_energy", "nu23"}
    with pytest.raises(MissingRepairValues):  # none of the constants before stands in for one left out
        changed(said("patch.name", text=name), said("patch.E2", 8.7, "GPa"), said("patch.G12", 4.6, "GPa"), said("patch.nu12", 0.31))


@pytest.mark.parametrize("name", ["patch ply", "The patch's plies", "The patch ply as described", "our patch"])
def test_a_name_of_the_plies_themselves_leaves_the_material_and_says_what_stands(name):
    out = changed(said("patch.name", text=name), said("patch.E2", 9.1, "GPa"))["patch"]
    assert (out["E1"], out["F1t"], out["E2"]) == (151000.0, 2310.0, 9100.0)
    assert "its other values stand as they were" in words(said("patch.name", text=name), said("patch.E2", 9.1, "GPa"))
    assert "(E2, G12, nu12, nu23 and the ply's thickness as before)" in words(said("patch.name", text=name), said("patch.E1", 43.0, "GPa"))


def test_a_constant_corrected_keeps_the_strengths_and_says_so():
    line = words(said("parent.E2", 9.1, "GPa"), said("parent.G12", 4.7, "GPa"), said("parent.nu12", 0.3))
    assert "its other values stand as they were" in line and "Not used" not in line
