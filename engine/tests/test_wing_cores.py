"""What a wing's answer leaves out of its cores (ADR-0117 amendments 3 and 4): the hand answer on a cored wing says its core's shear
is the finite element check's, and that its faces' wrinkling is not checked; a stored check from before the core was checked right
keeps no core margin. And what the core's softness in shear does to the skins' buckling load."""

import tomllib
from pathlib import Path

import pytest

from anisotropy_engine.wing import analyze_wing, wing_from_dict, wing_report
from anisotropy_engine.wing.wing_file import (
    CORE_WITHHELD, CORE_WORKED, LONG_PANELS_WITHHELD, PANELS_WITHHELD, PANELS_WORKED, core_withheld, panels_withheld,
)

EXAMPLE = Path(__file__).parents[1] / "examples" / "example-wing.toml"


def changed(change) -> dict:
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    change(data)
    return data


def report(change=lambda data: None) -> dict:
    return wing_report(analyze_wing(*wing_from_dict(changed(change))), "SI", "m/s")


TYPED = ("core_density", "core_modulus", "core_shear_modulus", "core_shear_strength")
BY_HAND = "The core of the {} is not checked in shear by hand: the finite element check does that."
ALIKE = ("The core of the {} is taken as alike in shear along and across the span: for a honeycomb, give the lower of its two stiffnesses "
         "and strengths.")
FACES = "Whether the thin faces of the {} wrinkle on their core, dimple into its cells, crush it or come off it is not checked."


def test_an_answer_names_each_part_whose_core_is_not_checked_and_a_wing_of_plies_alone_says_nothing():
    def bare(data):
        for key in ("core_thickness", *TYPED):
            del data["skin"][key]

    def both(data):
        data["spar"] |= {"core": "divinycell-h45", "core_thickness": 3.0}

    def soft(data):
        for key in ("core_modulus", "core_shear_modulus", "core_shear_strength"):
            del data["skin"][key]

    assert report()["not_checked"] == [BY_HAND.format("skins"), ALIKE.format("skins"), FACES.format("skins")]
    assert report(both)["not_checked"][0] == BY_HAND.format("skins and spar webs")
    assert report(bare)["not_checked"] == []
    lean = report(lambda data: data["skin"].update(half_stack=[45, 45, 0]))["not_checked"]
    assert any(line.startswith("The plies in each face of the skins lean more one way") for line in lean), "its buckling load can read high"
    assert not any("lean more" in line for line in report(lambda data: data["skin"].update(half_stack=[45, 90, -45, 0]))["not_checked"])
    said = report(soft)["not_checked"]
    assert any("shear" in line and "buckl" in line for line in said), said  # its softness is not in the buckling load, so the answer says so


def test_a_foam_core_lowers_the_skins_buckling_load_to_what_its_own_shear_carries():
    """A 48 kg/m3 foam has a twentieth of the example honeycomb's shear stiffness: the skins' load falls to its crimping load G d^2 / c."""
    wing = lambda change: analyze_wing(*wing_from_dict(changed(change))).section  # noqa: E731

    def foam(data):
        for key in TYPED:
            del data["skin"][key]
        data["skin"]["core"] = "divinycell-h45"

    def forgotten(data):
        for key in ("core_modulus", "core_shear_modulus", "core_shear_strength"):
            del data["skin"][key]

    stiff, soft, none = wing(lambda data: None), wing(foam), wing(forgotten)
    crimps = soft.skin.core_shear
    assert soft.skin_buckling_load == pytest.approx(crimps)  # its faces slide over each other in a wave as short as one likes
    assert soft.skin_buckling_load < 0.25 * stiff.skin_buckling_load < 0.25 * none.skin_buckling_load
    assert none.skin.core_shear is None


def test_a_stored_check_loses_its_core_margins_and_its_panels_buckling_and_a_new_one_is_left_as_it_is():
    where = {"case": 6, "check": "skin plies", "margin_ultimate": 0.1}
    panels = [{"case": 6, "part": "Upper skin", "factor": 5.0, "margin_ultimate": 2.3}]
    old = {"lowest": where, "lowest_root": where, "cases": [{"rib": 2.0, "core": 32.25}, {"rib": 1.0, "core": 125.2}], "buckling": panels}
    read = core_withheld(old)
    assert read["not_checked"] == [CORE_WITHHELD, PANELS_WITHHELD] and read["lowest"] == where and read["buckling"] == []
    assert read["cases"] == [{"rib": 2.0, "core": None}, {"rib": 1.0, "core": None}]
    assert core_withheld(read) == read
    governed = core_withheld({**old, "lowest": {**where, "check": "core shear"}})
    assert governed["lowest"]["margin_ultimate"] is None and governed["lowest_root"] == where
    # one of amendment 3 has its core's sentence already: its panels go too
    warned = {**old, "cases": [{"rib": 2.0, "core": None}], "not_checked": ["The core of the skins is not checked in shear: check it separately."]}
    assert core_withheld(warned)["not_checked"] == [*warned["not_checked"], PANELS_WITHHELD] and core_withheld(warned)["buckling"] == []
    # a report that says nothing of a core: the description it was made from tells
    plain = {"lowest": where, "lowest_root": where, "cases": [{"rib": 2.0, "core": None}], "buckling": panels}
    assert core_withheld(plain) is plain and core_withheld(plain, {"skin": {"half_stack": [0]}}) is plain
    assert core_withheld(plain, {"skin": {"half_stack": [0], "core_thickness": 6.0}})["buckling"] == []
    new = {**old, CORE_WORKED: True}
    assert core_withheld(new, {"skin": {"core_thickness": 6.0}}) is new


def test_a_stored_check_loses_the_buckling_of_a_panel_longer_than_it_is_wide():
    old = {"cases": [], "buckling": [{"case": 6, "part": "Upper skin", "factor": 5.0, "margin_ultimate": 2.3}], "not_checked": ["A sentence."]}

    def none(data):
        del data["geometry"]["rib_spacing"], data["rib"]

    def close(data):
        data["geometry"]["rib_spacing"] = 0.125
    for wing in (changed(none), changed(lambda data: None), None, {"skin": {}}):  # no ribs, ribs 2.8 widths apart, not known, not read
        read = panels_withheld(old, wing)
        assert read["buckling"] == [] and read["not_checked"] == ["A sentence.", LONG_PANELS_WITHHELD]
        assert panels_withheld(read, wing) is read
    assert panels_withheld(old, changed(close)) is old
    new = {**old, PANELS_WORKED: True}
    assert panels_withheld(new, changed(none)) is new
