"""What a description of a bonded joint keeps of the words it was given (ADR-0184 amendment 48): a total force stays that force on another width, and a
strength or a modulus no material has is asked for again. The joint is our own: two 3 mm plates of 70 GPa, a 25 mm lap, a paste of 800 MPa and 35 MPa."""

import pytest

from anisotropy_engine.joint import Joint, MissingValues, describe_joint, described_words, joint_from_dict, joint_report


def said(path, value, unit=None):
    return {"path": path, "value": value, "unit": unit}


def lap(*more):
    return describe_joint(None, [said("adherends.load_in.modulus", 70, "GPa"), said("adherends.load_out.modulus", 70, "GPa"), said("steps.1.length", 25, "mm"),
                                 said("steps.1.load_in_thickness", 3, "mm"), said("steps.1.load_out_thickness", 3, "mm"), said("adhesives.1.shear_modulus", 800, "MPa"),
                                 said("adhesives.1.thickness", 0.2, "mm"), said("adhesives.1.shear_strength", 35, "MPa"), said("adhesives.1.plastic_strain", 0.4), *more], True)


FORCE = (said("applied.force", 30, "kN"), said("applied.width", 100, "mm"))


@pytest.mark.parametrize("width, unit, load", [(30, "mm", 1000.0), (3, "cm", 1000.0), (200, "mm", 150.0)])
def test_a_force_on_the_whole_joint_stays_that_force_on_another_width(width, unit, load):
    if unit == "cm":
        width, unit = 0.03, "m"
    table = describe_joint(lap(*FORCE, said("applied.force_on", "joint")), [said("applied.width", width, unit)])
    assert table["applied"]["load"] == pytest.approx(load) and table["applied"]["force_on"] == "joint"
    assert joint_report(joint_from_dict(table))["total"]["load"] == pytest.approx(30000)


def test_the_words_of_the_change_say_the_load_the_force_becomes():
    held, change = lap(*FORCE, said("applied.force_on", "joint")), [said("applied.width", 30, "mm")]
    assert described_words(describe_joint(held, change), change) == ["the load on a width of 30 mm, the same force as before (1000 N/mm)"]


def test_a_force_whose_width_nobody_named_is_asked_about_once_the_width_changes_and_not_before():
    held = lap(*FORCE)
    assert held["applied"] == {"load": 300.0, "width": 100, "force_on": "unclear"}
    assert describe_joint(held, [said("applied.width", 100, "mm")])["applied"] == held["applied"]
    with pytest.raises(MissingValues) as asked:
        describe_joint(held, [said("applied.width", 30, "mm")])
    assert asked.value.missing == ["whether the 30 kN is on the whole joint or on each 100 mm of its width"]
    for whose, load in (("joint", 1000.0), ("strip", 300.0)):
        assert describe_joint(held, [said("applied.width", 30, "mm"), said("applied.force_on", whose)])["applied"]["load"] == pytest.approx(load)


def test_a_force_on_each_strip_and_a_load_per_unit_width_are_the_same_on_every_width():
    strip = describe_joint(lap(*FORCE, said("applied.force_on", "strip")), [said("applied.width", 30, "mm")])
    assert strip["applied"] == {"load": 300.0, "width": 30, "force_on": "strip", "strip": 100}
    line = describe_joint(lap(said("applied.load", 300, "N/mm"), said("applied.width", 100, "mm")), [said("applied.width", 30, "mm")])
    assert line["applied"] == {"load": 300.0, "width": 30}


def test_a_new_force_with_no_width_is_on_the_width_the_joint_has():
    assert describe_joint(lap(*FORCE), [said("applied.force", 45, "kN")])["applied"] == {"load": 450.0, "width": 100, "force_on": "unclear"}
    assert describe_joint(lap(said("applied.load", 300, "N/mm"), said("applied.width", 100, "mm")), [said("applied.force", 45, "kN")])["applied"] == {"load": 450.0, "width": 100, "force_on": "joint"}
    with pytest.raises(ValueError, match="so the width it acts on is stated"):
        lap(said("applied.force", 45, "kN"))


def test_a_force_stays_itself_in_other_units_and_beside_a_shear_load():
    held = lap(*FORCE, said("applied.force_on", "joint"))
    american = describe_joint(held, [said("units", "US"), *(said(f"adherends.{side}.shear_modulus", 26, "GPa") for side in ("load_in", "load_out")), said("applied.shear", 100, "lb/in"), said("applied.width", 2, "in")])
    assert american["applied"]["load"] * 2 * 4.4482216152605 == pytest.approx(30000, rel=1e-6) and american["applied"]["shear"] == 100
    assert "force_on" not in describe_joint(held, [said("applied.load", 200, "N/mm")])["applied"]


@pytest.mark.parametrize("path, value, unit, words", [
    ("adhesives.1.shear_strength", 35, "GPa", "adhesive 1's shear strength (35 GPa is far above any adhesive's)"),
    ("adhesives.1.shear_modulus", 800, "GPa", "adhesive 1's shear modulus (800 GPa is far above any adhesive's)"),
    ("adherends.load_in.modulus", 70, "Pa", "the load-in adherend's modulus (70 Pa is far below any adherend's)"),
    ("adherends.load_out.tension_strength", 300, "GPa", "the load-out adherend's tension strength (300 GPa is far above any adherend's)")])
def test_a_value_no_material_has_is_asked_for_again(path, value, unit, words):
    with pytest.raises(MissingValues) as asked:
        describe_joint(lap(), [said(path, value, unit)])
    assert asked.value.missing == [words]


def test_what_a_total_force_is_on_is_read_strictly():
    for wrong in ({"load": 300, "width": 100, "force_on": "both"}, {"load": 300, "force_on": "joint"}):
        with pytest.raises(ValueError, match="What a total force is on"):
            Joint(lap() | {"applied": wrong})


def test_a_new_force_after_one_on_each_strip_is_never_put_on_a_width_nobody_gave_it():
    strip = lap(*FORCE, said("applied.force_on", "strip"))
    wide, new = describe_joint(strip, [said("applied.width", 1000, "mm")]), said("applied.force", 45, "kN")
    for held in (strip, wide):
        with pytest.raises(MissingValues) as asked:
            describe_joint(held, [new])
        assert asked.value.missing == ["whether the 45 kN is on the whole joint or on each 100 mm of its width"]
        on_each = describe_joint(held, [new, said("applied.force_on", "strip")])
        assert on_each["applied"]["load"] == pytest.approx(450) and described_words(on_each, [new]) == ["the load 45 kN on each 100 mm (450 N/mm)"]
    assert describe_joint(wide, [new, said("applied.force_on", "joint")])["applied"] == {"load": 45.0, "width": 1000, "force_on": "joint"}
    for held in (strip, lap(*FORCE)):  # the one width there is, is a strip's or may be
        with pytest.raises(MissingValues) as asked:
            describe_joint(held, [new, said("applied.force_on", "joint")])
        assert asked.value.missing == ["the joint's whole width"]


def test_a_strips_width_goes_with_the_units_and_with_its_force():
    wide = describe_joint(lap(*FORCE, said("applied.force_on", "strip")), [said("applied.width", 1000, "mm")])
    american = describe_joint(wide, [said("units", "US")])["applied"]
    assert american["strip"] == pytest.approx(100 / 25.4) and american["load"] * american["strip"] * 4.4482216152605 == pytest.approx(30000, rel=1e-6)
    assert describe_joint(wide, [said("applied.load", 200, "N/mm")])["applied"] == {"load": 200.0}
    assert describe_joint(wide, [said("applied.width", 500, "mm")])["applied"] == {"load": 300.0, "width": 500, "force_on": "strip", "strip": 100}


def test_soft_cores_and_brazes_are_worked():
    for path, value, unit in (("adherends.load_in.modulus", 40, "MPa"), ("adhesives.1.shear_strength", 200, "MPa"), ("adhesives.1.shear_modulus", 28, "GPa"), ("adhesives.1.shear_modulus", 0.005, "MPa")):
        assert describe_joint(lap(), [said(path, value, unit)], keep=True)
