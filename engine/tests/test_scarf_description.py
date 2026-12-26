"""A flush scarf stated value by value (`scarf_description.py`, ADR-0243 amendment 1): what each value stands in place of, its units, its words, and
one input at several values."""

import pytest

from anisotropy_engine.joint import MissingValues
from anisotropy_engine.scarf import Scarf, scarf_report
from anisotropy_engine.scarf_description import _TABLES, compare_scarf, describe_scarf, scarf_kind, scarf_left, scarf_path, scarf_words

PLY = {"E1": (160, "GPa"), "E2": (9, "GPa"), "G12": (5, "GPa"), "nu12": (0.32, None), "ply_thickness": (0.125, "mm"), "F1t": (2500, "MPa"), "F1c": (1500, "MPa"), "F2t": (64, "MPa"),
       "F2c": (280, "MPa"), "F6": (90, "MPa")}


def _entries(**values):
    """{"scarf__slope": 20, "adhesive__thickness": (0.15, "mm")} as a description's entries."""
    return [{"path": key.replace("__", "."), "value": value[0] if isinstance(value, tuple) else value, "unit": value[1] if isinstance(value, tuple) else None} for key, value in values.items()]


STATED = _entries(units="mm-MPa", laminate__layup="[45/0/-45/90]2s", scarf__slope=20, adhesive__shear_modulus=(0.8, "GPa"), adhesive__thickness=(0.15, "mm"),
                  adhesive__shear_strength=(35, "MPa"), adhesive__plastic_strain=0.4, **{f"both__{key}": value for key, value in PLY.items()})


def test_what_is_said_of_both_is_the_laminates_until_the_patch_has_something_of_its_own():
    table = describe_scarf(None, STATED)
    assert "patch" not in table and table["laminate"]["E1"] == 160e3 and table["adhesive"]["shear_modulus"] == 800
    assert scarf_left(table) == [] and scarf_report(Scarf(table))["strength"]["load"] > 0
    own = describe_scarf(None, [*STATED, *_entries(patch__layup="[0/45/-45/90]2s")])
    assert own["patch"]["E1"] == 160e3 and own["patch"]["layup"] == "[0/45/-45/90]2s" and scarf_left(own) == []


def test_each_way_of_stating_the_length_takes_the_place_of_the_last():
    table = describe_scarf(None, STATED)
    assert describe_scarf(table, _entries(scarf__angle=(3, "degrees")))["scarf"] == {"angle": 3}
    assert describe_scarf(table, _entries(scarf__length=(2, "in")))["scarf"] == {"length": 50.8}
    deep = describe_scarf(table, _entries(scarf__plies_removed=8, damage__length=(25, "mm")))
    assert deep["scarf"] == {"slope": 20, "plies_removed": 8} and describe_scarf(deep, _entries(scarf__depth=(0.5, "mm")))["scarf"] == {"slope": 20, "depth": 0.5}
    found = describe_scarf(table, _entries(scarf__find="length", applied__load=(300, "N/mm")))
    assert "scarf" not in found and scarf_report(Scarf(found))["shape"]["found"]
    with pytest.raises(ValueError, match="stated once"):
        describe_scarf(table, _entries(scarf__slope=20, scarf__length=(40, "mm")))
    with pytest.raises(ValueError, match="left to be found"):
        describe_scarf(table, _entries(scarf__slope=20, scarf__find="length"))


def test_the_load_is_a_load_a_stress_or_a_force_on_a_width_and_a_push_is_below_zero():
    table = describe_scarf(None, STATED)
    assert describe_scarf(table, _entries(applied__force=(10, "kN"), applied__width=(25, "mm")))["applied"] == {"load": 400}
    pushed = describe_scarf(table, _entries(applied__stress=(150, "MPa"), applied__direction="compression"))
    assert pushed["applied"] == {"stress": -150, "direction": "compression"}
    assert describe_scarf(pushed, _entries(applied__load=(300, "N/mm")))["applied"] == {"load": 300}
    assert describe_scarf(pushed, _entries(applied__direction="tension"))["applied"] == {"stress": 150, "direction": "tension"}
    assert "applied" not in describe_scarf(describe_scarf(table, _entries(applied__load=300)), _entries(applied__load=0))
    with pytest.raises(MissingValues) as missing:
        describe_scarf(table, _entries(applied__force=(10, "kN")))
    assert missing.value.missing == ["the width the force acts on"]


def test_plies_take_the_place_of_one_modulus_and_the_other_way():
    plate = describe_scarf(None, _entries(units="US", both__modulus=(10, "Msi"), laminate__thickness=(0.1, "in"), laminate__tension_strength=(60, "ksi")))
    plied = describe_scarf(plate, _entries(laminate__layup="[0/90]4s", laminate__library="t300-5208"))
    assert set(plied["laminate"]) == {"layup", "library"}
    typed = describe_scarf(plied, _entries(laminate__E1=(20, "Msi")))
    assert set(typed["laminate"]) == {"layup", "E1"}  # one typed value is not the library's ply: the rest is asked for
    assert "the laminate's ply modulus across the fibres" in scarf_left(typed)
    assert set(describe_scarf(plied, _entries(laminate__modulus=(9, "Msi")))["laminate"]) == {"modulus"}
    with pytest.raises(ValueError, match="not both"):
        describe_scarf(None, _entries(units="US", laminate__layup="[0/90]s", laminate__modulus=(9, "Msi")))


def test_temperatures_are_read_on_their_scale_and_a_change_takes_their_place():
    table = describe_scarf(None, [*STATED, *_entries(temperature__cure=(350, "degF"))])
    assert table["temperature"]["cure"] == pytest.approx(176.667, abs=1e-3) and scarf_left(table) == ["the temperature it is used at"]
    both = describe_scarf(table, _entries(temperature__service=(70, "degF")))
    assert both["temperature"]["service"] == pytest.approx(21.111, abs=1e-3) and scarf_left(both) == []
    assert describe_scarf(both, _entries(units="US"))["temperature"] == pytest.approx({"cure": 350, "service": 70})
    assert describe_scarf(both, _entries(temperature__change=(-280, "degF")))["temperature"] == pytest.approx({"change": -280 / 1.8})


def test_another_unit_system_states_the_same_scarf():
    table = describe_scarf(None, [*STATED, *_entries(applied__load=(300, "N/mm"))])
    one, other = scarf_report(Scarf(table)), scarf_report(Scarf(describe_scarf(table, _entries(units="US"))))
    assert other["strength"]["load"] * 175.126835 / 1e3 == pytest.approx(one["strength"]["load"], rel=1e-6)


def test_the_words_say_each_value_with_what_was_typed():
    entries = [*STATED, *_entries(applied__force=(10, "kN"), applied__width=(25, "mm"), scarf__find="length")]
    entries = [entry for entry in entries if entry["path"] != "scarf.slope"]
    words = scarf_words(describe_scarf(None, entries), entries)
    assert "the scarf: length to be found from the load" in words and "the load: 10 kN (400 N/mm in tension)" in words
    assert any(line.startswith("the laminate and the patch: modulus along the fibres 160 GPa (160000 MPa)") for line in words)
    assert "the scarf: slope 20 to 1" in scarf_words(describe_scarf(None, STATED), STATED)


def test_one_input_at_several_values():
    table = describe_scarf(None, [*STATED, *_entries(applied__load=(300, "N/mm"))])
    found = compare_scarf(table, "scarf.slope", [5, 10, 0.5])
    assert [row.get("length") for row in found["rows"][:2]] == [10, 20] and "refused" in found["rows"][2]
    assert found["rows"][0]["strength"]["load"] < found["rows"][1]["strength"]["load"]
    for path in ("scarf.find", "units", "applied.force", "nothing"):
        with pytest.raises(ValueError, match="not an input"):
            compare_scarf(table, path, [1, 2])


def test_every_path_has_a_kind_and_nothing_else_is_one():
    assert all(scarf_path(f"{table}.{key}") == (table, key) for table, keys in _TABLES.items() for key in keys)
    assert scarf_kind("applied.direction") == ("tension", "compression") and scarf_kind("laminate.layup") == "layup" and scarf_kind("patch.name") is None
    assert scarf_path("scarf") is None and scarf_path("scarf.width") is None and scarf_path(3) is None
    with pytest.raises(ValueError, match="not a value of a scarf"):
        describe_scarf(None, _entries(units="US", scarf__width=3))
