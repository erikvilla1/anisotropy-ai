"""A repair stated on the repair's page, stated on the one model (ADR-0206 amendment 19): the panel drawn, set up and given its
repair is, read back by the part's own repair, the repair file it was but for its panel, and the engine works both by hand alike;
what the one model cannot state yet is said."""

from __future__ import annotations

import copy

import pytest
from test_part_solve import needs_gmsh

from anisotropy_engine.repair import repair_from_dict, repair_report
from anisotropy_fea.drawn_part import draw_part, read_drawn_part
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_repair import repair_part
from anisotropy_fea.part_setup import check_part_setup
from anisotropy_fea.repair_as_part import part_of_repair

PLY = 0.18288  # mm, the library's cured ply of IM7/8552
ADHESIVE = {"shear_modulus": 1000.0, "thickness": 0.1, "shear_strength": 30.0, "poisson": 0.35, "peel_strength": 40.0}
FLUSH = {"units": "mm-MPa", "parent": {"library": "im7-8552", "ply_thickness": PLY, "layup": [45, 0, -45, 90, 90, -45, 0, 45]},
         "damage": {"diameter": 25.0}, "steps": {"count": 4, "length": 12.5}, "cover": {"layup": [45], "overlap": 12.5},
         "adhesive": ADHESIVE, "panel": {"length": 300.0, "width": 200.0}, "applied": {"load": 100.0}}
EXTERNAL = {"units": "mm-MPa", "kind": "external", "parent": {"library": "im7-8552", "ply_thickness": PLY, "layup": [0, 45, 90, -45, -45, 90, 45, 0]},
            "damage": {"diameter": 25.0}, "steps": {"count": 3, "length": 12.5, "plies": 2},
            "patch": {"layup": [0, 45, -45, 0, 0, 90], "overlap": 15.0, "shape": "round"},
            "adhesive": ADHESIVE, "panel": {"length": 300.0, "width": 200.0}, "applied": {"load": -80.0}}


def on_the_model(file: dict, folder):
    found = part_of_repair(file)
    assert found.reasons == ()
    path = draw_part(read_drawn_part(found.drawn), folder / "panel.step")
    mapped = read_part_map(path)
    return found, path, mapped, found.setup_on(mapped)


@needs_gmsh
def test_a_repair_is_a_panel_drawn_a_setup_that_is_ready_and_a_repair_at_its_middle(tmp_path):
    found, _, mapped, setup = on_the_model(FLUSH, tmp_path)
    assert found.drawn["panel"] == {"length_mm": 300.0, "width_mm": 200.0}
    assert check_part_setup(mapped, setup)["state"] == "ready"
    assert [ply["angle_degrees"] for ply in setup["regions"][0]["plies"]] == [45, 0, -45, 90, 90, -45, 0, 45][::-1]
    assert setup["loads"][0]["force_N"] == [0.0, 20000.0, 0.0]
    assert found.repair["at"] == {"point_mm": [100.0, 150.0, 0.0]} and found.repair["cut_from"] == "side_a"
    assert found.repair["cover"] == {"angles_degrees": [45.0], "overlap_mm": 12.5}
    assert any("panel's size" in words for words in found.left_out)


@needs_gmsh
@pytest.mark.parametrize("file", [FLUSH, EXTERNAL], ids=["flush", "external"])
def test_read_back_by_the_parts_own_repair_it_is_the_file_it_was_but_for_its_panel_and_worked_by_hand_alike(file, tmp_path):
    """The proof of the mapping: the laminate's order and angles, the side cut from, the load's size, sign and direction. The file
    the part's repair writes holds the same tables but the panel's, its load within a thousandth, and the engine's hand calculation
    of it gives the same elastic limit load and the same largest shear as of the file stated."""
    found, path, mapped, setup = on_the_model(file, tmp_path)
    answer = repair_part(path, mapped, setup, found.repair, element_size_mm=10.0)
    back = copy.deepcopy(answer["repair_file"])
    stated = copy.deepcopy(file)
    assert back.pop("panel")["length"] > 0 and stated.pop("panel")
    back.pop("source", None), back.pop("title", None)
    load, asked = back.pop("applied")["load"], stated.pop("applied")["load"]
    assert abs(load) == pytest.approx(abs(asked), rel=1e-3)
    assert answer["load"]["sense"] == ("tension" if asked > 0 else "compression")
    if "plies" not in stated["steps"]:
        assert back["steps"].pop("plies") == 1
    stated.setdefault("kind", "flush")  # the part's repair always writes the kind
    assert back == stated
    ours, theirs = (repair_report(*_read(table), ) for table in (answer["repair_file"], file))
    for key in ("elastic_limit_load",):
        assert ours["lap"]["answer"][key] == pytest.approx(theirs["lap"]["answer"][key], rel=1e-9)
    assert abs(ours["lap"]["answer"]["peak_shear"]["value"]) == pytest.approx(abs(theirs["lap"]["answer"]["peak_shear"]["value"]), rel=1e-3)


def _read(table: dict):
    repair, load = repair_from_dict(table)
    return repair, table["units"], load


def test_a_file_in_other_units_is_the_same_panel_and_repair():
    inches = copy.deepcopy(FLUSH)
    inches["units"] = "US"
    inches["parent"]["ply_thickness"] = PLY / 25.4
    for table, key in (("damage", "diameter"), ("steps", "length"), ("cover", "overlap"), ("adhesive", "thickness"), ("panel", "length"), ("panel", "width")):
        inches[table][key] = FLUSH[table][key] / 25.4
    for key in ("shear_modulus", "shear_strength", "peel_strength"):
        inches["adhesive"][key] = FLUSH["adhesive"][key] / 6.894757293168361  # ksi
    inches["applied"]["load"] = 100.0 / 0.1751268369864  # lb/in
    plain, other = part_of_repair(FLUSH), part_of_repair(inches)
    assert other.reasons == ()
    assert other.drawn["panel"] == pytest.approx(plain.drawn["panel"])
    assert other.force_n == pytest.approx(plain.force_n, rel=1e-6)
    assert other.repair["adhesive"] == pytest.approx(plain.repair["adhesive"], rel=1e-6)
    assert other.repair["step_length_mm"] == pytest.approx(12.5)


@pytest.mark.parametrize("change, says", [
    (lambda f: f.update(parent={"name": "a ply", "E1": 140000.0, "E2": 9000.0, "G12": 5000.0, "nu12": 0.3, "ply_thickness": PLY, "layup": [0, 90, 90, 0]}),
     "stated by its constants"),
    (lambda f: f["steps"].update(length=[12.5, 10.0, 12.5]), "ledges are of several lengths"),
    (lambda f: f.update(pocket={"fill": "resin", "E": 3800.0, "nu": 0.35}), "pocket is filled with resin"),
    (lambda f: f["panel"].update(held="ends", width=200.0) or f.update(patch={"shape": "strip"}), "gripped at its ends"),
    (lambda f: f["adhesive"].pop("shear_strength"), "no shear strength"),
    (lambda f: f.pop("applied"), "states no load"),
])
def test_what_the_one_model_cannot_state_of_a_repair_yet_is_said(change, says):
    file = copy.deepcopy(FLUSH)
    change(file)
    found = part_of_repair(file)
    assert found.drawn is None and found.repair is None
    assert any(says in reason for reason in found.reasons), found.reasons
    with pytest.raises(ValueError, match="read its reasons"):
        found.setup_on({"walls": []})


def test_a_table_that_is_no_repair_is_refused_in_the_engines_words_and_what_is_left_out_is_named():
    with pytest.raises(ValueError):
        part_of_repair({"units": "mm-MPa", "parent": {}})
    more = copy.deepcopy(FLUSH)
    more["adhesive"].update(peel_energy=0.5, shear_energy=2.0)
    more["title"] = "A repair"
    more["parent"].update(nu23=0.45)
    del more["parent"]["ply_thickness"]  # the library record's own, as the engine reads it
    found = part_of_repair(more)
    left = found.left_out
    assert found.region["plies"][0]["thickness_mm"] == pytest.approx(PLY)
    assert any("peel energy" in words for words in left) and any("its title" == words for words in left)
    assert any(words.startswith("the laminate's nu23") for words in left)
