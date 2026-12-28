"""A flush scarf stated by the engineer (`scarf.py`, ADR-0243): the length a load needs, what fails first, and what the table lacks."""

import copy
import json

import numpy as np
import pytest

from anisotropy_engine.joint import MissingValues
from anisotropy_engine.laminate import abd_matrices
from anisotropy_engine.repair.ply_failure import ply_limits
from anisotropy_engine.repair.taper_lap import State, first_largest
from anisotropy_engine.scarf import Scarf, scarf_from_dict, scarf_missing, scarf_report
from anisotropy_engine.scarf_description import compare_scarf

PLY = dict(E1=160e3, E2=9e3, G12=5e3, nu12=0.32, ply_thickness=0.125, F1t=2500, F1c=1500, F2t=64, F2c=280, F6=90)
GLUE = dict(shear_modulus=800, thickness=0.15, shear_strength=35, plastic_strain=0.4)
PLATE = dict(modulus=60e3, thickness=3, tension_strength=500, compression_strength=400)


def _plate(**change):
    return {"units": "mm-MPa", "laminate": PLATE, "scarf": {"slope": 20}, "adhesive": GLUE, **change}


def _plied(layup="[45/0/-45/90]2s", **change):
    return {"units": "mm-MPa", "laminate": {"layup": layup, **PLY}, "scarf": {"slope": 20}, "adhesive": GLUE, **change}


# NASA CR-112238 (1973), Example 4, page 33: the scarf a metal's composite reinforcement needs, printed 3.780 in for 24,747 lb/in pushed, the
# adhesive yielded all along. Its elastic part is not in the report, so the length comes from above as the modulus grows.
def test_the_search_returns_the_scarf_length_nasa_prints():
    found = scarf_report(Scarf({
        "units": "psi", "laminate": {"modulus": 10e6, "thickness": 0.36, "thermal_expansion": 13e-6},
        "patch": {"modulus": 30e6, "thickness": 0.1, "thermal_expansion": 2.7e-6}, "scarf": {"depth": 0.3}, "damage": {"length": 40},
        "adhesive": {"shear_modulus": 1e6, "thickness": 0.005, "shear_strength": 6000, "plastic_strain": 1.994},
        "temperature": {"change": -400}, "applied": {"load": -24_747}}))
    assert found["shape"]["found"] and found["shape"]["length"] == pytest.approx(3.780, rel=1e-3)
    assert found["strength"]["first"] == "bond" and found["strength"]["reserve"] == pytest.approx(1, abs=1e-5)
    assert found["strength"]["holds"] is None  # neither adherend's strength is stated, so it is not said to hold


def test_a_plate_put_back_as_it_was_is_the_closed_form():
    r = scarf_report(Scarf(_plate(scarf={"slope": 10}, applied={"load": 1200})))
    assert r["bond"]["elastic_limit"] == pytest.approx(35 * 30) and r["bond"]["failure"] == pytest.approx(35 * 30)
    assert r["strength"]["first"] == "bond" and r["strength"]["holds"] is False
    lengths = {key: r["lengths"][key]["length"] for key in ("whole", "failure", "elastic", "adherend")}
    assert lengths == pytest.approx({"whole": 1200 / 35, "failure": 1200 / 35, "elastic": 1200 / 35, "adherend": 500 * 3 / 35}, rel=1e-5)
    longer = scarf_report(Scarf(_plate(scarf={"slope": 20}, applied={"load": 1200})))
    assert longer["strength"]["load"] == pytest.approx(1500) and set([longer["strength"]["first"], *longer["strength"]["also"]]) == {"laminate", "patch"}
    assert longer["strength"]["holds"] is True and longer["pull_across"] == pytest.approx(400 / 401)
    pushed = scarf_report(Scarf(_plate(applied={"load": -1300})))
    assert pushed["strength"]["load"] == pytest.approx(1200) and pushed["strength"]["holds"] is False
    assert pushed["lengths"]["whole"] is None  # the laminate itself takes less, whatever the scarf


def test_the_two_adherends_exchanged_carry_the_same():
    stiff, soft = {**PLATE, "modulus": 110e3, "thermal_expansion": 2e-6}, {**PLATE, "thermal_expansion": 9e-6}
    one, other = (scarf_report(Scarf(_plate(laminate=a, patch=b, temperature={"cure": 180, "service": 20}))) for a, b in ((stiff, soft), (soft, stiff)))
    assert one["bond"]["failure"] == pytest.approx(other["bond"]["failure"], rel=5e-4)  # as closely as the lap is divided
    assert one["bond"]["elastic_limit"] == pytest.approx(other["bond"]["elastic_limit"], rel=1e-3)
    assert one["strength"]["load"] == pytest.approx(other["strength"]["load"], rel=5e-4)
    assert one["bond"]["elastic_limit"] < scarf_report(Scarf(_plate()))["bond"]["elastic_limit"]


def test_the_units_and_the_ways_a_slope_is_written_do_not_change_the_answer():
    r = scarf_report(Scarf(_plied()))
    for slope in ({"length": 40}, {"length_per_ply": 2.5}, {"angle": float(np.degrees(np.arctan(1 / 20)))}, {"slope": 20, "depth": 2.0}, {"slope": 20, "plies_removed": 16}):
        assert scarf_report(Scarf(_plied(scarf=slope)))["strength"]["load"] == pytest.approx(r["strength"]["load"], rel=1e-8)
    si = {"units": "SI", "laminate": {"layup": "[45/0/-45/90]2s", **PLY, "E1": 160, "E2": 9, "G12": 5}, "scarf": {"slope": 20}, "adhesive": GLUE}
    assert scarf_report(Scarf(si))["strength"]["load"] == pytest.approx(1000 * r["strength"]["load"], rel=1e-8)


def test_a_long_scarf_takes_what_the_laminate_takes():
    flat = Scarf(_plied(scarf={"slope": 900}))
    plies = flat.laminate.stack(0.0, flat.laminate.thickness_m)
    assert flat.undamaged() == pytest.approx(ply_limits(plies)[1].force_n_per_m)
    shares = [scarf_report(Scarf(_plied(scarf={"slope": n})))["strength"]["of_undamaged"] for n in (30, 90, 900)]
    assert shares[0] < shares[1] < shares[2] < 1 and 1 - shares[2] == pytest.approx((1 - shares[1]) / 10, rel=0.1)  # what a ply's end adds falls as 1 / length


def test_a_ply_at_a_feather_edge_is_held_at_the_strain_the_section_gives_it():
    """The outermost 45 of the patch, alone at its tip, takes what a 45 takes inside the whole laminate, and not what it would take by itself."""
    scarf = Scarf(_plied("[45/0/-45/90]s"))
    inside = scarf.laminate.stack(0.0, scarf.laminate.thickness_m)
    a = np.linalg.inv(abd_matrices(inside)[0])
    first = scarf._ply_strains("patch", 0.05, a[:, 0] / a[0, 0], False)[1.0]
    assert scarf._limits("patch")[0][1.0][0] <= first[0] * (1 + 1e-12) and first[1:3] == (8, 45.0)
    alone = ply_limits(inside[-1:])[1].force_n_per_m * np.linalg.inv(abd_matrices(inside[-1:])[0])[0, 0]
    assert alone < 0.8 * first[0] or alone > 1.2 * first[0]


def test_the_strain_at_an_edge_is_the_force_there_over_the_stiffness():
    scarf = Scarf(_plied(patch={"layup": "[0/45/-45/90]2s", **PLY, "E1": 120e3}, applied={"load": 700}))
    lap = scarf.lap(scarf.length_m)
    for state in (lap.elastic(scarf.load), lap.at_load(1.5 * scarf.load)):
        for edge, inside in ((state.outer_edge, state.outer_strain), (state.inner_edge, state.inner_strain)):
            inside = inside.reshape(-1, 3)
            out = 5 / 3  # from the points inside an element to its ends, along the parabola through them: at xi = 1, over sqrt(0.6)
            t = out**0.5
            beyond = np.stack([inside @ [t * (t + 1) / 2, 1 - t * t, t * (t - 1) / 2], inside @ [t * (t - 1) / 2, 1 - t * t, t * (t + 1) / 2]], axis=1)
            assert np.median(np.abs(edge / beyond - 1)) < 2e-3 and np.max(np.abs(edge - beyond)) < 0.03 * np.max(np.abs(edge))


def test_the_needed_length_is_the_shortest_that_holds():
    table = _plied(scarf={}, applied={"load": 900})
    r = scarf_report(Scarf(table))
    length = r["shape"]["length"]
    assert r["shape"]["found"] and r["strength"]["holds"] and length == r["lengths"]["whole"]["length"]
    assert r["lengths"]["failure"]["length"] < length
    assert scarf_report(Scarf({**table, "scarf": {"length": 0.98 * length}}))["strength"]["holds"] is False
    assert scarf_report(Scarf({**table, "scarf": {"length": 1.02 * length}}))["strength"]["holds"] is True
    weak = scarf_report(Scarf(_plied(scarf={"length": 0.99 * r["lengths"]["fibres"]["length"]})))
    assert weak["adherends"]["patch"]["fibres"] is None and weak["adherends"]["laminate"]["fibres"] is None
    strong = scarf_report(Scarf(_plied(scarf={"length": 1.01 * r["lengths"]["fibres"]["length"]})))
    assert strong["adherends"]["patch"]["fibres"]["load"] < strong["bond"]["failure"]


def test_a_part_depth_scarf_leaves_the_plies_under_it_their_share():
    r = scarf_report(Scarf(_plied(scarf={"slope": 20, "plies_removed": 6}, damage={"length": 25})))
    whole = scarf_report(Scarf(_plied()))
    assert not r["shape"]["full"] and r["shape"]["depth"] == pytest.approx(0.75) and r["shape"]["length"] == pytest.approx(15)
    assert r["bond"]["failure"] > whole["bond"]["failure"]
    assert any("bending" in one for one in r["not_checked"])
    with pytest.raises(MissingValues, match="flat bottom"):
        Scarf(_plied(scarf={"slope": 20, "plies_removed": 6}))


def test_a_patch_of_the_plies_removed_has_no_stress_from_the_cure():
    warm = {"temperature": {"cure": 180, "service": 20}}
    for scarf in ({"slope": 20}, {"slope": 20, "plies_removed": 5}):
        table = _plied(scarf=scarf, damage={"length": 20})
        assert scarf_report(Scarf({**table, **warm}))["strength"] == scarf_report(Scarf(table))["strength"]
    other = {"layup": "[45/0/-45/90]2s", **PLY, "E1": 70e3}
    with pytest.raises(MissingValues, match="the laminate's thermal expansion, along the load or its ply's two; the patch's"):
        Scarf(_plied(patch=other, **warm))
    grown = {"alpha1": 0.0, "alpha2": 30e-6}
    cured = Scarf(_plied(patch={**other, **grown}, laminate={"layup": "[45/0/-45/90]2s", **PLY, **grown}, **warm))
    assert cured.mismatch > 0 and any("curing" in one for one in scarf_report(Scarf(_plied(patch=other)))["not_checked"])


def test_with_no_plastic_strain_the_bond_is_followed_to_its_elastic_limit():
    glue = {key: value for key, value in GLUE.items() if key != "plastic_strain"}
    r = scarf_report(Scarf(_plied(adhesive=glue)))
    assert r["bond"]["failure"] is None and r["strength"]["mode"] == "adhesive elastic limit"
    assert r["strength"]["load"] == pytest.approx(r["bond"]["elastic_limit"]) and any("past its elastic limit" in one for one in r["not_checked"])
    shear = scarf_report(Scarf(_plied(adhesive={"shear_modulus": 800, "thickness": 0.15}, applied={"load": 500})))
    assert shear["strength"] is None and shear["along"]["peak"]["shear_stress"] > 500 / 40
    json.dumps(r, allow_nan=False)


def test_what_a_scarf_lacks_is_asked_for_at_once():
    assert scarf_missing({"units": "US"}) == [
        "the laminate's modulus along the load, or its layup and ply", "the laminate's thickness", "the adhesive's shear modulus", "the adhesive's thickness",
        "the scarf's slope, angle or length, or the load it must carry; to find the length instead, the adhesive's shear strength too"]
    assert scarf_missing(_plied()) == [] and scarf_missing(_plate(scarf={}, applied={"load": 100})) == []
    lacking = _plied()
    lacking["laminate"] = {"layup": "[0/90]s", "E1": 1e5}
    assert len(scarf_missing(lacking)) == 4
    with pytest.raises(MissingValues) as told:
        scarf_from_dict(lacking)
    assert told.value.missing == scarf_missing(lacking)


@pytest.mark.parametrize("change, words", [
    ({"scarf": {"slope": 20, "length": 40}}, "stated once"), ({"scarf": {"slope": 0.5}}, "1 to 1 or flatter"), ({"scarf": {"angle": 60}}, "45 degrees at most"),
    ({"scarf": {"slope": 20, "depth": 9}}, "deeper"), ({"scarf": {"slope": 20, "plies_removed": 2}}, "counted from the laminate's layup"),
    ({"applied": {"load": 0}}, "zero"), ({"applied": {"load": 5, "stress": 5}}, "not both"), ({"temperature": {"cure": 180}}, "the cure's and the service's"),
    ({"laminate": {**PLATE, **PLY, "layup": "[0]4"}}, "not both"), ({"glue": {}}, "does not read"), ({"units": "furlongs"}, "units are one of"),
    ({"applied": {"load": -5, "direction": "tension"}}, "compression, and as tension")])
def test_a_scarf_that_contradicts_itself_is_refused(change, words):
    table = copy.deepcopy(_plate())
    table.update(change)
    with pytest.raises(ValueError, match=words):
        Scarf(table)


# Aluminium under a stiffer patch, cooled and pushed: the load found is carried at 21 to 1 and not at 26 to 1.
def test_an_answer_says_that_a_longer_scarf_can_carry_less():
    table = {"units": "mm-MPa", "laminate": {"modulus": 70e3, "thickness": 3, "thermal_expansion": 23e-6, "tension_strength": 450, "compression_strength": 450},
             "patch": {"modulus": 200e3, "thickness": 3, "thermal_expansion": 5e-6, "tension_strength": 600, "compression_strength": 500},
             "adhesive": dict(shear_modulus=800, thickness=0.15, shear_strength=20, plastic_strain=0.05), "temperature": {"change": -120}, "applied": {"load": -250}}
    found = scarf_report(Scarf(table))
    longer = scarf_report(Scarf({**table, "scarf": {"slope": 26}}))
    assert found["strength"]["holds"] and not longer["strength"]["holds"] and found["shape"]["slope"] < 26
    says = [one for one in found["assumptions"] if "not always a stronger one" in one]
    assert len(says) == 1 and "from 25 to 1 on" in says[0]
    assert not any("stronger one" in one for one in scarf_report(Scarf(_plate()))["assumptions"])


def test_strengths_that_go_unused_are_named():
    glue = {key: GLUE[key] for key in ("shear_modulus", "thickness")}
    found = scarf_report(Scarf(_plate(adhesive=glue, applied={"load": 100})))
    assert found["strength"] is None
    assert {"the load the repair carries: the adhesive's shear strength is not stated", "the laminate's strength, though it is stated: that load is needed for it",
            "the patch's strength, though it is stated: that load is needed for it"} <= set(found["not_checked"])


@pytest.mark.parametrize(("change", "words"), [
    ({"adhesive": {**GLUE, "plastic_strain": 30}}, "ratio from 0 to 5"),
    ({"adhesive": {**GLUE, "plastic_strain": -0.1}}, "ratio from 0 to 5"),
    ({"laminate": {**PLATE, "thermal_expansion": 23}}, "strain per degree"),
    ({"laminate": {"layup": "[0/90]s", **PLY, "alpha1": 0, "alpha2": 28}}, "strain per degree"),
    ({"laminate": {"layup": "[0/90]s", **PLY, "alpha1": 0, "alpha2": 28e-6, "thermal_expansion": 2e-6}}, "not both"),
])
def test_a_value_out_of_its_scale_or_said_two_ways_is_refused(change, words):
    with pytest.raises(ValueError, match=words):
        Scarf(_plate(**change))


# Two sides alike share the load evenly, so the bond's two ends, every place along a plate, and the laminate and the patch reach what they take
# together. Rounding picked one of them, and another processor's rounding another: the first is named, and the size stays the largest.
def test_the_first_of_equal_places_is_named_whatever_the_rounding():
    for tiny in (0.0, 3e-9, -3e-9):
        assert first_largest(np.array([[0.1, 1.0], [0.2, 1.0 + tiny]])) == 1 and first_largest(-np.array([2.0, 2.0 + tiny])) == 0
        strain = np.array([-1.0, 0.2, 1.0 + tiny])
        peak = State(1.0, np.array([0.0, 0.5, 1.0]), strain, *[None] * 7).peak
        assert peak == (-max(1.0, 1.0 + tiny), 0.0)
    assert first_largest(np.array([1.0, 1.0 + 1e-5])) == 1  # another load is another place


def test_a_scarf_the_same_both_ways_names_its_first_places():
    r = scarf_report(Scarf(_plate()))
    assert r["strength"]["first"] == "laminate" and r["strength"]["also"] == ["patch"] and r["strength"]["x"] == 0
    plied = scarf_report(Scarf(_plied("[45/0/-45/90]s", scarf={"slope": 20.8})))
    assert plied["bond"]["x"] < plied["shape"]["length"] / 2 and plied["along"]["peak"]["x"] == plied["bond"]["x"]


def test_shear_through_the_plies_is_named_as_left_out_where_a_side_has_plies():
    left_out = "the plies' shear through their own thickness, which can lower the load the bond fails at by several percent"
    assert left_out in scarf_report(Scarf(_plied()))["not_checked"] and left_out not in scarf_report(Scarf(_plate()))["not_checked"]


def test_each_side_contracting_on_its_own_is_said_where_a_bond_of_plies_yields():
    said = lambda table: any("contract across the width on their own" in line for line in scarf_report(Scarf(table))["assumptions"])  # noqa: E731
    elastic = _plied(adhesive={key: value for key, value in GLUE.items() if key != "plastic_strain"})
    assert said(_plied()) and not said(elastic) and not said(_plate())


def test_every_answer_says_that_no_factor_of_safety_is_applied_and_how_its_load_read_against_tests():
    """Read from the raw report or a comparison's row, with no page to say it: first in the list, and once each."""
    glue = {key: GLUE[key] for key in ("shear_modulus", "thickness")}
    answers = [scarf_report(Scarf(_plied())), scarf_report(Scarf(_plate(scarf={}, applied={"load": 900}))), *compare_scarf(_plate(), "scarf.slope", [10, 20])["rows"]]
    for one in answers:
        assert one["not_checked"][0].startswith("a factor of safety: none is applied") and "upper estimate" in one["not_checked"][1]
        assert sum("factor of safety" in line or "upper estimate" in line for line in one["not_checked"]) == 2
    unworked = scarf_report(Scarf(_plate(adhesive=glue, applied={"load": 100})))["not_checked"]  # the bond's shear alone, no load it carries
    assert unworked[0].startswith("a factor of safety: none is applied") and not any("upper estimate" in line for line in unworked)
