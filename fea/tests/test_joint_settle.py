"""A solid stepped-lap joint refined until what is read from it settles (ADR-0231 amendment 2, theory Section 24.5): the series
refines every size together and starts coarser than the mesh asked for; every value judged is listed with its place and how it
moved; the bond's shear inside the steps moves little; the adhesive's peel at a single point, at a square corner, is never said
to have settled; and a series stopped by the ceiling of bricks says so."""

import pytest

from anisotropy_engine.joint import joint_from_dict
from anisotropy_fea import hole_study, joint_solid
from anisotropy_fea.calculix import ENV_VARIABLE, find_ccx
from anisotropy_fea.joint_settle import COARSER, MEAN_SHEAR, POINT_VALUE, RATIO, at_step, group, settle
from anisotropy_fea.joint_solid import SolidJointError, solid_joint

needs_ccx = pytest.mark.skipif(find_ccx() is None, reason=f"CalculiX not found: set {ENV_VARIABLE} or put ccx on PATH (docs/installation-fea-tools.md)")

# Test values only: a made-up joint of two steps, not any source's numbers.
TABLE = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 60000}, "load_out": {"modulus": 105000}},
         "steps": [{"length": 8, "load_in_thickness": 2.0, "load_out_thickness": 0.8}, {"length": 10, "load_in_thickness": 1.0, "load_out_thickness": 1.8}],
         "adhesives": [{"shear_modulus": 800, "thickness": 0.2}], "applied": {"load": 200}}


def model(**mesh):
    settings = {"layers": 2, "end_size_m": 0.15e-3, "across": 4, **mesh}
    return solid_joint(joint_from_dict(TABLE), 0, 200e3, 0.01, 0.3, 0.3, 0.35, **settings)


def test_a_step_coarser_makes_every_size_larger_and_every_count_smaller_together():
    joint = model(layers=4, across=6)
    coarser, finer = at_step(joint, 2), at_step(joint, -1)
    assert coarser.end_size == pytest.approx(joint.end_size * RATIO**2) and coarser.largest == pytest.approx(joint.largest * RATIO**2)
    assert (coarser.layers, coarser.across) == (2, 3)
    assert finer.end_size == pytest.approx(joint.end_size / RATIO) and (finer.layers, finer.across) == (6, 9)
    assert at_step(model(layers=1, across=2), 2).layers == 1 and at_step(model(layers=1, across=2), 2).across == 2
    assert RATIO == hole_study.RATIO and COARSER == 2


def test_the_quantities_judged_have_no_formal_order_so_the_rule_is_cautious_with_them():
    assert MEAN_SHEAR not in hole_study.FORMAL_ORDERS and POINT_VALUE not in hole_study.FORMAL_ORDERS
    assert [group(name) for name in ("inside 1 0.5", "start 2", "end 1", "point peel")] == ["inside", "near", "near", "point"]


def test_a_study_of_fewer_than_three_meshes_is_refused(tmp_path):
    with pytest.raises(SolidJointError, match="from 3 to 6 meshes"):
        settle(model(), tmp_path, most=2)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    return settle(model(), tmp_path_factory.mktemp("joint-settle"), most=3)


@needs_ccx
def test_the_series_is_three_meshes_each_finer_in_every_size_ending_at_the_mesh_asked_for(study):
    meshes = study["meshes"]
    assert len(meshes) == 3
    assert [mesh["end_size"] for mesh in meshes] == pytest.approx([0.15e-3 * RATIO**2, 0.15e-3 * RATIO, 0.15e-3])
    assert meshes[0]["elements"] < meshes[1]["elements"] < meshes[2]["elements"]
    assert [mesh["layers"] for mesh in meshes] == [1, 1, 2] and [mesh["across"] for mesh in meshes] == [2, 3, 4]
    assert study["answer"].nodes == meshes[-1]["nodes"]


@needs_ccx
def test_every_value_judged_is_listed_with_its_place_and_how_it_moved(study):
    values = study["values"]
    assert len(values) == 2 * (3 + 2) + 2
    for entry in values.values():
        assert len(entry["on_each_mesh"]) == 3 and entry["value"] == entry["on_each_mesh"][-1]
        assert 0 <= entry["x"] <= 0.018 and entry["last_step"] >= 0
        assert entry["settled"] == (entry["left"] is not None and entry["left"] < hole_study.SETTLED)
    assert 0 < values["start 1"]["x"] < 0.004 < values["end 1"]["x"] < 0.008
    assert study["settled"] == (study["inside_settled"] and study["near_ends_settled"])


@needs_ccx
def test_inside_the_steps_the_bonds_shear_moves_little_from_mesh_to_mesh(study):
    inside = [entry for name, entry in study["values"].items() if group(name) == "inside"]
    assert len(inside) == 6 and max(entry["last_step"] for entry in inside) < 0.02


@needs_ccx
def test_peel_at_a_single_point_is_never_said_to_have_settled_and_the_words_say_why(study):
    peel = study["values"]["point peel"]
    assert not peel["settled"] and not study["points_settled"]
    assert peel["on_each_mesh"][0] < peel["on_each_mesh"][1] < peel["on_each_mesh"][2]  # it rises with every refinement
    said = " ".join(study["words"])
    assert "square corner" in said and "not known from this model" in said
    assert "inside the steps" in said and "near the steps' ends" in said


@needs_ccx
def test_a_series_the_ceiling_of_bricks_stops_says_so(tmp_path, monkeypatch, study):
    if study["settled"]:
        pytest.skip("the three meshes settled, so no finer one is asked for")
    monkeypatch.setattr(joint_solid, "MOST_ELEMENTS", study["meshes"][-1]["elements"] + 1)
    capped = settle(model(), tmp_path, most=4)
    assert capped["capped"] and len(capped["meshes"]) == 3
    assert "most bricks" in " ".join(capped["words"])
