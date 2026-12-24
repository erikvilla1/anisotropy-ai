"""A stepped patch repair described from nothing (ADR-0136 amendment 10): every value the hand calculation needs is stated or named as
missing, none is filled in, and the panel, which the hand calculation does not use, is asked for only by what does."""

import re

import pytest
from anisotropy_engine.repair import (MissingRepairValues, RepairChange, RepairError, preview_change, repair_from_dict, repair_missing, repair_report,
                                      repair_standing, repair_unstated, repair_views, solve_needs, volumes)
from anisotropy_engine.repair.changes import Stated


def one(path, value=None, unit=None, text=None):
    return Stated(path=path, value=value, unit=unit, text=text)


FLUSH = (one("kind", text="flush"), one("parent.library", text="im7-8552"), *(one("parent.layup", a) for a in (45, 0, -45, 90, 90, -45, 0, 45)),
         one("damage.diameter", 25.0, "mm"), one("steps.count", 4), one("steps.plies", 1), one("steps.length", 12.5, "mm"),
         one("adhesive.shear_modulus", 1.0, "GPa"), one("adhesive.thickness", 0.1, "mm"), one("adhesive.shear_strength", 30.0, "MPa"), one("applied.load", 100.0, "N/mm"))
TOP = (one("kind", text="external"), one("parent.E1", 60.0, "GPa"), one("parent.E2", 60.0, "GPa"), one("parent.G12", 23.0, "GPa"), one("parent.nu12", 0.3),
       one("parent.ply_thickness", 0.25, "mm"), *(one("parent.layup", 0.0) for _ in range(6)), *(one("patch.layup", 0.0) for _ in range(4)), one("patch.overlap", 15.0, "mm"),
       one("damage.diameter", 20.0, "mm"), one("steps.count", 2), one("steps.length", 10.0, "mm"),
       one("adhesive.shear_modulus", 800.0, "MPa"), one("adhesive.thickness", 0.2, "mm"), one("applied.load", 80.0, "N/mm"))
LEFT_OUT = {
    "kind": "the patch's kind: flush in a stepped cut, or bonded on top", "parent.library": "the laminate's material", "parent.layup": "the laminate's layup", "damage.diameter": "the diameter of the damage",
    "steps.count": "the number of steps", "steps.plies": "the number of plies in each step", "steps.length": "the length of each step",
    "adhesive.shear_modulus": "the adhesive's shear modulus", "adhesive.thickness": "the adhesive's thickness",
}


def begun(stated, data=None):
    return preview_change(data or {}, RepairChange(action="describe", stated=stated))


@pytest.mark.parametrize("path", LEFT_OUT)
def test_a_value_left_out_is_named_and_never_filled_in(path):
    with pytest.raises(MissingRepairValues, match=re.escape(LEFT_OUT[path])) as refused:
        begun(tuple(entry for entry in FLUSH if entry.path != path))
    assert len(refused.value.missing) == 1 + (path == "parent.library")  # with no material, its ply's thickness is not known either


def test_everything_left_out_is_named_at_once_in_the_order_a_repair_is_stated():
    with pytest.raises(MissingRepairValues) as refused:
        begun((one("steps.count", 4),))
    missing = refused.value.missing
    assert [words.split(" ")[-1] for words in missing[:1]] == ["laminate"] and "the number of steps" not in missing
    assert missing[-1] == "the load, or the adhesive's shear strength to find the load it takes" and repair_missing({}) != missing
    with pytest.raises(MissingRepairValues, match=re.escape("the laminate's G12 and ν12")):
        begun(tuple(entry for entry in TOP if entry.path not in ("parent.G12", "parent.nu12")))
    with pytest.raises(MissingRepairValues, match="how far the shortest patch plies reach past the hole's edge"):
        begun(tuple(entry for entry in TOP if entry.path != "patch.overlap"))


def test_a_repair_begun_by_a_description_is_worked_as_the_same_repair_file_is():
    made = begun(FLUSH)
    assert made["before"] is None and repair_unstated({"units": "psi"}) and not repair_unstated(made["repair"])
    assert "already holds" not in made["words"]
    repair, load = repair_from_dict(made["repair"])
    report = repair_report(repair, made["repair"]["units"], load)
    with_panel = {**made["repair"], "panel": {"length": 300.0, "width": 200.0}}
    same = repair_report(repair_from_dict(with_panel)[0], "mm-MPa", load)
    assert report["lap"] == same["lap"] and report["sizes"] == same["sizes"]  # the panel is no part of the hand calculation
    # the plies of a step are counted where the patch's plies are listed
    assert begun(TOP)["repair"]["steps"] == {"count": 2, "plies": 2, "length": 10.0}
    # in inches, said by its units: the same stress
    us = begun((one("units", text="psi"), *FLUSH))
    assert us["after"]["peak_shear"]["value"] * 0.006894757293168361 == pytest.approx(made["after"]["peak_shear"]["value"], rel=1e-9)


def test_the_panel_is_asked_for_by_what_uses_it():
    repair, load = repair_from_dict(begun(FLUSH)["repair"])
    assert repair.panel_length_m is None and {"path": "panel.length", "words": "the panel's length along the load"} in solve_needs(repair, load)
    assert "parent" not in volumes(repair) and volumes(repair)["patch"] > 0
    views = repair_views(repair, "mm-MPa", load)
    assert views["half_length"] is None and views["lap"]["r"][0] == pytest.approx(views["outer"])
    assert repair_standing(repair, "mm-MPa", load)["trusted"]
    with pytest.raises(RepairError, match="gripped at its ends needs its length"):
        begun((*FLUSH, one("patch.shape", text="strip"), one("panel.held", text="ends")))
    with pytest.raises(RepairError, match=re.escape("(it is 90 mm wide)")):
        begun((*FLUSH, one("panel.width", 90.0, "mm")))


def test_the_load_at_the_elastic_limit_needs_no_load_stated():
    loaded = begun(FLUSH)
    free = begun(tuple(entry for entry in FLUSH if entry.path != "applied.load"))
    assert free["after"]["load"] is None and free["after"]["peak_shear"] is None
    assert free["after"]["elastic_limit_load"] == pytest.approx(loaded["after"]["elastic_limit_load"], rel=1e-12)
    with pytest.raises(MissingRepairValues, match="the load, or the adhesive's shear strength"):
        begun(tuple(entry for entry in FLUSH if entry.path not in ("applied.load", "adhesive.shear_strength")))
