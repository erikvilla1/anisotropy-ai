"""What a wing's answer leaves out of its cores (ADR-0117 amendment 3): every answer on a cored wing says its core's shear is not
checked, and a stored finite element check from before that keeps no core margin."""

import tomllib
from pathlib import Path

from anisotropy_engine.wing import analyze_wing, wing_from_dict, wing_report
from anisotropy_engine.wing.wing_file import CORE_WITHHELD, core_withheld

EXAMPLE = Path(__file__).parents[1] / "examples" / "example-wing.toml"


def report(change=lambda data: None) -> dict:
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    change(data)
    return wing_report(analyze_wing(*wing_from_dict(data)), "SI", "m/s")


def test_an_answer_names_each_part_whose_core_is_not_checked_and_a_wing_of_plies_alone_says_nothing():
    def bare(data):
        for key in ("core", "core_thickness"):
            del data["skin"][key]

    def both(data):
        data["spar"] |= {"core": data["skin"]["core"], "core_thickness": 3.0}

    assert report()["not_checked"] == ["The core of the skins is not checked in shear: its strength there is not known from this answer, "
                                       "so check it separately."]
    assert report(both)["not_checked"][0].startswith("The core of the skins and spar webs is not checked in shear")
    assert report(bare)["not_checked"] == []


def test_a_stored_check_loses_its_core_margins_and_a_new_one_is_left_as_it_is():
    where = {"case": 6, "check": "skin plies", "margin_ultimate": 0.1}
    old = {"lowest": where, "lowest_root": where, "cases": [{"rib": 2.0, "core": 32.25}, {"rib": 1.0, "core": 125.2}]}
    read = core_withheld(old)
    assert read["not_checked"] == [CORE_WITHHELD] and read["lowest"] == where
    assert read["cases"] == [{"rib": 2.0, "core": None}, {"rib": 1.0, "core": None}]
    governed = core_withheld({**old, "lowest": {**where, "check": "core shear"}})
    assert governed["lowest"]["margin_ultimate"] is None and governed["lowest_root"] == where
    plain = core_withheld({"lowest": where, "lowest_root": where, "cases": [{"rib": 2.0, "core": None}]})
    assert plain["not_checked"] == [] and core_withheld(read) is read
