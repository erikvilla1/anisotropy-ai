"""What a joint's table still needs is named in full (ADR-0184 amendment 31): asked for at once, never filled in."""
import copy

import pytest
from anisotropy_engine.joint import Joint, MissingValues, describe_joint, joint_missing

JOINT = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 70000}, "load_out": {"modulus": 60000}},
         "steps": [{"length": 20, "load_in_thickness": 2, "load_out_thickness": 1}, {"length": 20, "load_in_thickness": 1, "load_out_thickness": 2}],
         "adhesives": [{"shear_modulus": 700, "thickness": 0.2}], "applied": {"load": 100}}


def without(*path):
    table = copy.deepcopy(JOINT)
    row = table
    for key in path[:-1]:
        row = row[key]
    del row[path[-1]]
    return table


@pytest.mark.parametrize("path, words", [
    (("adherends", "load_out", "modulus"), ["the modulus of the adherend the load leaves through"]),
    (("steps", 1, "length"), ["the length of step 2"]),
    (("steps", 0, "load_in_thickness"), ["the thickness of the adherend the load comes in through in step 1"]),
    (("adhesives", 0, "shear_modulus"), ["the adhesive's shear modulus"]),
    (("applied",), ["the load, or the adhesive's shear strength to find the load it takes"]),
])
def test_each_value_the_engine_cannot_do_without_is_named_when_it_is_missing_and_only_then(path, words):
    assert joint_missing(JOINT) == [] and Joint(JOINT)
    table = without(*path)
    assert joint_missing(table) == words
    with pytest.raises(ValueError):
        Joint(table)


def test_a_table_that_states_enough_another_way_misses_nothing():
    strong = without("applied")
    strong["adhesives"][0]["shear_strength"] = 30
    sheared = copy.deepcopy(JOINT) | {"adherends": {"load_in": {"shear_modulus": 5000}, "load_out": {"shear_modulus": 4000}}, "applied": {"shear": 40}}
    warmed = without("applied") | {"temperature": {"change": -100}}
    for side in warmed["adherends"].values():
        side["thermal_expansion"] = 2e-5
    for table in (strong, sheared, warmed):
        assert joint_missing(table) == [] and Joint(table)
    assert joint_missing(sheared | {"adherends": {"load_in": {"shear_modulus": 5000}, "load_out": {}}}) == ["the in-plane shear modulus of the adherend the load leaves through"]


def test_an_adherend_stated_by_its_plies_is_asked_for_what_its_plies_lack_and_never_for_a_modulus_of_the_whole():
    plies = {"layup": "[0/45/-45/90]s", "ply_thickness": 0.25, "E1": 138000, "E2": 9200, "G12": 4800, "nu12": 0.31}
    step = {"length": 20, "load_in_thickness": 2, "load_out_thickness": 2}
    whole = JOINT | {"adherends": {"load_in": {"modulus": 70000}, "load_out": plies}, "steps": [step]}
    assert joint_missing(whole) == [] and Joint(whole)
    less = {key: value for key, value in plies.items() if key not in ("E2", "ply_thickness")}
    lacking = whole | {"adherends": {"load_in": {"modulus": 70000}, "load_out": less}, "steps": [{"length": 20, "load_in_thickness": 2}]}
    assert joint_missing(lacking) == ["the ply thickness of the adherend the load leaves through", "the ply modulus across the fibres of the adherend the load leaves through"]
    one_angle = lacking | {"adherends": {"load_in": {"modulus": 70000}, "load_out": plies | {"layup": "0"}}}
    assert joint_missing(one_angle) == ["the thickness of the adherend the load leaves through"]


def test_a_description_names_all_it_leaves_out_and_keeps_its_own_refusal_where_nothing_is_missing():
    with pytest.raises(MissingValues) as raised:
        describe_joint({}, [{"path": "applied.load", "value": 100, "unit": "N/mm"}], whole=True)
    assert raised.value.missing == joint_missing({"applied": {"load": 100}}) and len(raised.value.missing) == 5
    with pytest.raises(ValueError) as wrong:
        describe_joint(JOINT, [{"path": "steps.1.length", "value": -3, "unit": "mm"}])
    assert not isinstance(wrong.value, MissingValues)


def test_every_step_of_a_joint_with_none_yet_is_asked_for_by_number_and_the_one_adhesive_is_not():
    rows = [("units", "mm-MPa", None), ("adherends.load_in.modulus", 70, "GPa"), ("adherends.load_out.modulus", 70, "GPa"), ("steps.all.length", 20, "mm"), ("steps.all.load_in_thickness", 2, "mm"),
            ("steps.all.load_out_thickness", 2, "mm"), ("adhesives.all.shear_modulus", 700, "MPa"), ("adhesives.all.thickness", 0.2, "mm"), ("applied.load", 100, "N/mm")]
    entries = [{"path": path, "value": value, "unit": unit} for path, value, unit in rows]
    with pytest.raises(MissingValues) as found:
        describe_joint(None, entries, True)
    assert found.value.missing == ["the number of steps"]
    counted = describe_joint(None, [*entries, {"path": "steps.count", "value": 2, "unit": None}], True)
    assert len(counted["steps"]) == 2 and counted["adhesives"] == [{"shear_modulus": 700, "thickness": 0.2}]
    thinner = {"path": "steps.2.load_out_thickness", "value": 1, "unit": "mm"}  # a step stated by its number says how many there are
    for order in ([*entries, thinner], [thinner, *entries]):
        assert [step["length"] for step in describe_joint(None, order, True)["steps"]] == [20, 20]
