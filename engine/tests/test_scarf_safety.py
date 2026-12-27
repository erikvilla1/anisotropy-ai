"""A stated factor of safety on a flush scarf (ADR-0243 amendment 5): it divides what the repair carries, and lengthens the scarf a load needs.

The numbers of two alike sides are by hand: the bond carries its strength times the length, a plate its strength times its thickness. Those of two
unlike sides with a temperature change come from two tapered bars in short pieces joined by springs, worked outside this engine."""

import pytest

from anisotropy_engine.joint import MissingValues
from anisotropy_engine.scarf import Scarf, scarf_report
from anisotropy_engine.scarf_description import compare_scarf, describe_scarf, scarf_words

PLATE = {"modulus": 60e3, "thickness": 3, "tension_strength": 500, "compression_strength": 400}
GLUE = {"shear_modulus": 800, "thickness": 0.15, "shear_strength": 35, "plastic_strain": 0.4}
UNLIKE = {"laminate": {"modulus": 110e3, "thickness": 3, "thermal_expansion": 2e-6}, "patch": {"modulus": 60e3, "thickness": 3, "thermal_expansion": 9e-6},
          "adhesive": {key: value for key, value in GLUE.items() if key != "plastic_strain"}, "temperature": {"change": -100}}


def _table(factor=None, load=None, slope=None, **change):
    return {"units": "mm-MPa", "laminate": PLATE, "adhesive": GLUE, **({} if slope is None else {"scarf": {"slope": slope}}), **({} if load is None else {"applied": {"load": load}}),
            **({} if factor is None else {"safety": {"factor": factor}}), **change}


def _report(*args, **change):
    return scarf_report(Scarf(_table(*args, **change)))


@pytest.mark.parametrize(("factor", "allows", "margin"), [(1.5, 700, 1 / 6), (2, 525, -0.125)])
def test_what_the_repair_carries_is_divided_by_the_factor_and_held_against_the_load(factor, allows, margin):
    plain, found = _report(None, 600, 10), _report(factor, 600, 10)
    assert plain["strength"]["load"] == pytest.approx(1050) and plain["strength"]["holds"] is True and not {"allows", "kept"} & set(plain["strength"]) and "safety" not in plain
    held = found["strength"]
    assert held["allows"] == pytest.approx(allows) and held["margin"] == pytest.approx(margin) and held["kept"] is (margin >= 0)
    assert found["safety"] == {"factor": factor, "load": 600, "needs": 600 * factor}
    assert found["bond"]["safety"]["failure"]["allows"] == pytest.approx(allows) and found["bond"]["safety"]["limit"]["allows"] == pytest.approx(found["bond"]["elastic_limit"] / factor)
    # nothing else moves: what it carries, whether that is above the load, and the bond along the scarf at the load stated
    assert {key: held[key] for key in plain["strength"]} == plain["strength"] and found["along"] == plain["along"] and found["adherends"] == plain["adherends"]


@pytest.mark.parametrize(("factor", "length"), [(None, 17.142857), (1.5, 25.714286), (2, 34.285714)])
def test_the_length_a_load_needs_carries_the_load_times_the_factor(factor, length):
    found = _report(factor, 600)
    assert found["shape"]["found"] and found["shape"]["length"] == pytest.approx(length, rel=1e-5)
    assert factor is None or found["strength"]["kept"] is True and found["strength"]["margin"] == pytest.approx(0, abs=1e-5)
    assert _report(factor, 600, 10)["lengths"]["adherend"] == _report(None, 600, 10)["lengths"]["adherend"]  # asks nothing of the load


def test_a_plate_that_keeps_the_load_but_not_the_factor_has_no_length_that_keeps_it():
    found = _report(2, 800, 20)
    assert found["strength"]["load"] == pytest.approx(1500) and found["strength"]["allows"] == pytest.approx(750) and found["strength"]["margin"] == pytest.approx(-0.0625)
    assert found["strength"]["holds"] is True and found["strength"]["kept"] is False
    assert found["lengths"]["whole"] is None and found["lengths"]["failure"]["length"] == pytest.approx(1600 / 35, rel=1e-5)


def test_a_push_of_exactly_the_strength_over_the_factor_keeps_it():
    held = _report(1.5, -800, 20)["strength"]
    assert held["load"] == pytest.approx(1200) and held["allows"] == pytest.approx(800) and held["kept"] is True and held["margin"] == pytest.approx(0, abs=1e-9)
    assert _report(1.5, -800.1, 20)["strength"]["kept"] is False


def test_a_temperature_change_is_not_multiplied():
    limit = {factor: _report(factor, 700, 20, **UNLIKE)["bond"] for factor in (1.5, 2)}
    assert limit[2]["elastic_limit"] == pytest.approx(1297.2, rel=2e-3)
    assert limit[1.5]["safety"]["limit"]["allows"] == pytest.approx(864.8, rel=2e-3)  # 905.5 with the change multiplied too
    assert limit[2]["safety"]["limit"]["allows"] == pytest.approx(648.6, rel=2e-3)
    for factor, length in ((None, 28.15), (1.5, 46.82), (2, 65.46)):
        assert _report(factor, 700, **UNLIKE)["lengths"]["elastic"]["length"] == pytest.approx(length, rel=5e-3)


def test_a_side_with_no_strength_is_never_said_to_keep_the_factor():
    held = _report(1.5, 600, 10, laminate={"modulus": 60e3, "thickness": 3})["strength"]
    assert held["holds"] is None and held["kept"] is None
    assert _report(2, 600, 10, laminate={"modulus": 60e3, "thickness": 3})["strength"]["kept"] is False


def test_the_answer_says_where_the_factor_counts_or_that_it_is_not_counted():
    found, load_free = _report(1.5, 600, 10), _report(2, None, 10)
    assert not any("factor of safety" in line for line in found["not_checked"]) and any("is on the load alone" in line for line in found["assumptions"])
    assert load_free["safety"] == {"factor": 2} and load_free["strength"]["allows"] == pytest.approx(525) and "margin" not in load_free["strength"]
    weak = _report(2, 600, 10, adhesive={"shear_modulus": 800, "thickness": 0.15})
    assert weak["strength"] is None and weak["not_checked"][0].startswith("the factor of safety of 2: it is on the load the repair carries")
    assert _report(1, 600, 10) == _report(None, 600, 10)


def test_a_factor_is_described_kept_and_taken_off():
    table = describe_scarf(_table(None, 600, 10), [{"path": "safety.factor", "value": 1.5, "unit": None}])
    assert table["safety"] == {"factor": 1.5} and scarf_words(table, [{"path": "safety.factor", "value": 1.5, "unit": None}]) == ["a factor of safety of 1.5 on the load"]
    moved = describe_scarf(table, [{"path": "units", "value": "psi", "unit": None}, {"path": "scarf.slope", "value": 20, "unit": None}])
    assert moved["safety"] == {"factor": 1.5}
    off = [{"path": "safety.factor", "value": 1, "unit": None}]
    assert "safety" not in describe_scarf(table, off) and scarf_words(describe_scarf(table, off), off) == ["no factor of safety"]
    assert "safety" not in describe_scarf(table, [{"path": "scarf.slope", "value": 20, "unit": None}], whole=True)
    for value, wrong in ((0.5, ValueError), (150, MissingValues)):
        with pytest.raises(wrong, match="factor of safety"):
            describe_scarf(table, [{"path": "safety.factor", "value": value, "unit": None}])


def test_every_row_compared_counts_the_factor():
    rows = compare_scarf(_table(2, 600), "scarf.slope", [10, 12])["rows"]
    assert [row["strength"]["kept"] for row in rows] == [False, True] and all(row["safety"] == {"factor": 2, "load": 600, "needs": 1200} for row in rows)
    factors = compare_scarf(_table(None, 600, 10), "safety.factor", [1, 1.5, 2])["rows"]
    assert [row["strength"].get("allows") for row in factors] == [None, pytest.approx(700), pytest.approx(525)] and "safety" not in factors[0]
