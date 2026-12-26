"""A flush scarf stated value by value (`scarf_description.py`, ADR-0243 amendment 1): what each value stands in place of, its units, its words, and
one input at several values."""

import random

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
    assert describe_scarf(pushed, _entries(applied__load=(300, "N/mm")))["applied"] == {"load": -300, "direction": "compression"}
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


PLATES = _entries(units="mm-MPa", laminate__modulus=(70, "GPa"), laminate__thickness=(3, "mm"), laminate__thermal_expansion=(23, "1e-6/K"), laminate__tension_strength=(450, "MPa"),
                  laminate__compression_strength=(450, "MPa"), patch__modulus=(200, "GPa"), patch__thermal_expansion=(5, "1e-6/K"), patch__tension_strength=(1300, "MPa"),
                  patch__compression_strength=(2500, "MPa"), scarf__slope=15, temperature__change=(-120, "degC"), adhesive__shear_modulus=(800, "MPa"), adhesive__thickness=(0.15, "mm"),
                  adhesive__shear_strength=(20, "MPa"), adhesive__plastic_strain=0.05)
GLASS = {"E1": (42, "GPa"), "E2": (11, "GPa"), "G12": (4, "GPa"), "nu12": 0.28, "ply_thickness": (0.25, "mm"), "F1t": (1000, "MPa"), "F1c": (700, "MPa"), "F2t": (40, "MPa"),
         "F2c": (140, "MPa"), "F6": (70, "MPa"), "alpha1": (6, "1e-6/K"), "alpha2": (26, "1e-6/K")}


def _load(table):
    return scarf_report(Scarf(table))["strength"]["load"]


def test_a_push_stays_a_push_when_its_size_is_changed():
    table = describe_scarf(None, [*PLATES, *_entries(applied__load=(100, "N/mm"), applied__direction="compression")])
    more = describe_scarf(table, _entries(applied__load=(200, "N/mm")))
    report = scarf_report(Scarf(more))
    assert report["direction"] == "compression" and report["strength"]["holds"] is False and report["strength"]["load"] == pytest.approx(140.2, abs=0.1)
    assert scarf_words(more, _entries(applied__load=(200, "N/mm"))) == ["the load: 200 N/mm in compression"]
    said = describe_scarf(describe_scarf(None, PLATES), _entries(applied__direction="compression"))
    assert describe_scarf(said, _entries(applied__stress=(50, "MPa")))["applied"]["stress"] == -50
    off = describe_scarf(describe_scarf(table, _entries(applied__load=(-150, "N/mm"))), _entries(applied__load=0))
    assert off["applied"] == {"direction": "compression"} and describe_scarf(off, _entries(applied__load=90))["applied"]["load"] == -90
    rows = compare_scarf(table, "applied.load", [100, 200], "N/mm")["rows"]
    assert [(row["direction"], row["strength"]["holds"]) for row in rows] == [("compression", True), ("compression", False)]
    assert describe_scarf(table, _entries(applied__load=200, applied__direction="tension"))["applied"]["load"] == 200


def test_what_the_old_material_expanded_by_goes_with_it():
    plate = describe_scarf(None, _entries(units="mm-MPa", laminate__modulus=(60, "GPa"), laminate__thickness=(4, "mm"), laminate__thermal_expansion=(2, "1e-6/K"), patch__modulus=(20, "GPa"),
                                          patch__thermal_expansion=(2, "1e-6/K"), scarf__slope=10, temperature__cure=(180, "degC"), temperature__service=(-55, "degC"),
                                          adhesive__shear_modulus=(1200, "MPa"), adhesive__thickness=(0.1, "mm"), adhesive__shear_strength=(15, "MPa"), adhesive__plastic_strain=0.02))
    plies = {f"laminate__{key}": value for key, value in GLASS.items()}
    plied = describe_scarf(plate, _entries(laminate__layup="[45/90/-45/0/45/90/-45/0]s", **plies))
    assert "thermal_expansion" not in plied["laminate"] and _load(plied) == pytest.approx(139.4, abs=0.1)
    stated = describe_scarf(plied, _entries(laminate__thermal_expansion=(2, "1e-6/K")))["laminate"]
    assert not {"alpha1", "alpha2"} & set(stated)  # a stated expansion of the whole stands in place of the ply's two, and the other way
    assert "thermal_expansion" not in describe_scarf({**plied, "laminate": stated}, _entries(laminate__alpha1=6e-6, laminate__alpha2=26e-6))["laminate"]
    for new in (_entries(laminate__layup="[0/90]4s"), _entries(laminate__modulus=(70, "GPa")), _entries(laminate__library="t300-5208")):
        assert "thermal_expansion" not in describe_scarf({**plied, "laminate": stated}, new)["laminate"]
    assert "thermal_expansion" in describe_scarf({**plied, "laminate": stated}, _entries(laminate__layup=stated["layup"], laminate__E1=(43, "GPa")))["laminate"]


def test_a_value_said_of_both_stays_the_patchs_when_the_laminates_changes():
    table = describe_scarf(None, STATED)
    for new in (_entries(laminate__F2t=(100, "MPa")), _entries(laminate__E1=(60, "GPa")), _entries(laminate__layup="[0/45/-45/90]2s", both__layup="[45/0/-45/90]2s")):
        later = describe_scarf(table, new)
        at_once = describe_scarf(None, [entry for entry in STATED if entry["path"] not in {one["path"] for one in new}] + new)
        spelled = describe_scarf(None, STATED)
        spelled["patch"] = dict(spelled["laminate"])
        spelled["laminate"] = later["laminate"]
        assert later["patch"]["as_laminate"] and _load(later) == pytest.approx(_load(spelled), rel=1e-9) == pytest.approx(_load(at_once), rel=1e-9)
        assert _load(describe_scarf(later, _entries(units="US"))) * 175.126835 / 1e3 == pytest.approx(_load(later), rel=1e-6)
    softer = describe_scarf(table, _entries(laminate__E1=(60, "GPa")))
    assert softer["patch"] == {"E1": 160e3, "as_laminate": True} and "E1" not in softer["both"]
    assert any("but for what was said of it: its modulus along the fibres" in line for line in scarf_report(Scarf(softer))["assumptions"])
    assert "patch" not in describe_scarf(softer, _entries(both__E1=(150, "GPa")))  # said of both again
    ply = describe_scarf(softer, _entries(patch__E2=(8, "GPa")))["patch"]  # now of its own, from what was said of both
    assert "as_laminate" not in ply and (ply["E1"], ply["E2"], ply["F1t"]) == (160e3, 8e3, 2500) and "layup" not in ply


def test_a_patch_that_keeps_some_values_takes_as_many_plies_as_the_cut():
    table = describe_scarf(None, [*STATED, *_entries(scarf__plies_removed=8, damage__length=(25, "mm"))])
    later = describe_scarf(table, _entries(laminate__F2t=(100, "MPa")))
    scarf = Scarf(later)
    assert scarf.patch.angles == scarf.laminate.angles[-8:] and scarf.patch.lamina.strengths.F2t == 64e6 and scarf.laminate.lamina.strengths.F2t == 100e6
    kept = Scarf(describe_scarf(later, [*_entries(both__layup="[45/0/-45/90]2s"), *_entries(laminate__layup="[0]16")]))
    assert kept.patch.angles == (90, -45, 0, 45, 90, -45, 0, 45) and set(kept.laminate.angles) == {0}
    with pytest.raises(ValueError, match="state the layup of the patch"):
        Scarf(describe_scarf(later, [*_entries(both__layup="[45/0]s"), *_entries(laminate__layup="[0]16")]))


def test_a_patch_that_keeps_an_expansion_keeps_it_only_with_its_layup():
    warm = [*STATED, *_entries(both__alpha1=0, both__alpha2=(30, "1e-6/K"), temperature__change=(-150, "degC"))]
    table = describe_scarf(None, warm)
    assert Scarf(describe_scarf(table, _entries(laminate__F2t=(100, "MPa")))).mismatch == 0  # a strength alone is no other expansion
    assert Scarf(describe_scarf(table, _entries(laminate__E1=(60, "GPa")))).mismatch != 0
    whole = describe_scarf(None, [*STATED, *_entries(both__thermal_expansion=(2, "1e-6/K"), temperature__change=(-150, "degC"))])
    assert describe_scarf(whole, _entries(laminate__thermal_expansion=(5, "1e-6/K")))["patch"]["thermal_expansion"] == pytest.approx(2e-6)
    assert whole["laminate"]["thermal_expansion"] == pytest.approx(2e-6)  # said beside the layup, in one description
    own = describe_scarf(None, [*STATED, *_entries(both__thermal_expansion=(2, "1e-6/K"), patch__layup="[0/45/-45/90]2s", laminate__alpha1=0, laminate__alpha2=3e-5)])
    assert own["patch"]["thermal_expansion"] == pytest.approx(2e-6) and "thermal_expansion" not in own["laminate"]
    other = describe_scarf(whole, _entries(laminate__layup="[0]16"))  # both follow the new layup, and the old one's expansion is nobody's
    assert "patch" not in other and "thermal_expansion" not in other["laminate"]
    lone = describe_scarf(None, [*STATED, *_entries(laminate__thermal_expansion=(2, "1e-6/K"), temperature__change=(-150, "degC"))])
    assert scarf_left(describe_scarf(lone, _entries(laminate__E1=(60, "GPa")))) == ["the patch's thermal expansion, along the load or its ply's two"]


WEAK = _entries(units="mm-MPa", both__layup="[45/0/-45/90]2s", both__alpha1=(-0.5, "1e-6/K"), both__alpha2=(28, "1e-6/K"), scarf__slope=20, damage__length=(20, "mm"), adhesive__shear_modulus=(700, "MPa"),
                adhesive__thickness=(0.15, "mm"), adhesive__shear_strength=(25, "MPa"), adhesive__plastic_strain=0.3, temperature__change=(-120, "degC"), applied__load=(900, "N/mm"),
                **{f"both__{key}": value for key, value in {**PLY, "E1": (150, "GPa"), "nu12": 0.3, "ply_thickness": (0.2, "mm"), "F1t": (2200, "MPa"), "F1c": (1300, "MPa"), "F2t": (60, "MPa"),
                                                            "F2c": (220, "MPa")}.items()})


def test_a_cut_said_after_the_patchs_own_values_takes_its_plies_from_what_was_said_of_both():
    table = describe_scarf(describe_scarf(None, WEAK), _entries(patch__F2t=(30, "MPa")))
    assert table["both"] == ["layup"] and len(Scarf(table).patch.angles) == 16
    rows = compare_scarf(table, "scarf.plies_removed", [4, 6, 8])["rows"]
    top = [90, -45, 0, 45, 90, -45, 0, 45]
    for row in rows:
        spelled = {key: value for key, value in describe_scarf(table, _entries(scarf__plies_removed=row["value"])).items() if key != "both"}
        spelled["patch"] = {**spelled["patch"], "layup": f"[{'/'.join(map(str, ([0, 45, *top] if row['value'] == 6 else top)[-row['value']:]))}]"}
        assert row["strength"]["load"] == pytest.approx(_load(spelled), rel=1e-9) and row["strength"]["holds"] is False
        assert any(f"the top {row['value']} of its plies" in line for line in row["assumptions"])
    assert [row["strength"]["load"] for row in rows] == pytest.approx([668.6, 603.5, 598.1], abs=0.1)
    own = describe_scarf(table, _entries(patch__layup="[45/0/-45/90]2s", scarf__plies_removed=4))  # a layup said of the patch is the one it has
    assert "both" not in own and any("not flush" in line for line in scarf_report(Scarf(own))["assumptions"])


def test_a_thickness_said_of_both_is_the_patchs_only_in_a_cut_right_through():
    plate = [entry for entry in WEAK if not entry["path"].startswith("both.") and entry["path"] != "temperature.change"] + _entries(both__modulus=(70, "GPa"), both__thickness=(5, "mm"),
                                                                                                                               both__tension_strength=(450, "MPa"))
    table = describe_scarf(describe_scarf(None, plate), _entries(patch__tension_strength=(300, "MPa")))
    assert [row["strength"]["load"] for row in compare_scarf(table, "scarf.depth", [1, 2, 3], "mm")["rows"]] == pytest.approx([1500, 1500, 1500], rel=1e-3)
    thicker = describe_scarf(describe_scarf(None, plate), _entries(laminate__thickness=(6, "mm")))
    assert Scarf(thicker).patch.thickness_m == pytest.approx(5e-3) and Scarf(describe_scarf(thicker, _entries(scarf__depth=(1, "mm")))).patch.thickness_m == pytest.approx(1e-3)
    own = describe_scarf(thicker, _entries(patch__thickness=(2, "mm")))  # said of the patch, it is the patch's in any cut, whatever the laminate's is made later
    for later in (_entries(scarf__depth=(1, "mm")), _entries(laminate__thickness=(7, "mm"))):
        assert Scarf(describe_scarf(own, later)).patch.thickness_m == pytest.approx(2e-3)
    with pytest.raises(ValueError, match="a list of the keys"):
        Scarf({**own, "both": "layup"})


def test_the_same_facts_in_any_order_and_any_number_of_messages_give_one_answer():
    order = random.Random(1)
    both, rest = [entry for entry in WEAK if entry["path"].startswith("both.")], [entry for entry in WEAK if not entry["path"].startswith(("both.", "units"))]
    for own in (_entries(patch__F2t=(30, "MPa")), _entries(laminate__layup="[0/90]4s"), _entries(patch__G12=(4, "GPa"), laminate__E1=(60, "GPa"))):
        found = set()
        for _ in range(8):
            after = {entry["path"].partition(".")[2] for entry in own}
            facts = [entry for entry in both if entry["path"].partition(".")[2] not in after] + rest + own + _entries(scarf__plies_removed=4)
            order.shuffle(facts)
            facts = [entry for entry in both if entry["path"].partition(".")[2] in after] + facts  # a side's own value is said after the same one of both
            table = describe_scarf(None, _entries(units="mm-MPa"))
            while facts:
                size = order.randint(1, len(facts))
                table, facts = describe_scarf(table, facts[:size]), facts[size:]
            scarf = Scarf(table)
            found.add((scarf.patch.angles, scarf.patch.lamina, scarf.patch.thickness_m, scarf.laminate.angles, scarf.laminate.lamina, scarf.mismatch, tuple(scarf.patch_own)))
        assert len(found) == 1


def test_a_push_beside_a_pull_is_compared_by_its_sign_and_a_part_depth_scarf_warns_of_its_length():
    pushed = describe_scarf(describe_scarf(None, WEAK), _entries(applied__load=(-300, "N/mm")))
    assert [row["direction"] for row in compare_scarf(pushed, "applied.load", [-400, 400], "N/mm")["rows"]] == ["compression", "tension"]
    assert [row["direction"] for row in compare_scarf(pushed, "applied.load", [300, 400], "N/mm")["rows"]] == ["compression", "compression"]
    warns = lambda table: any(line.startswith("A longer scarf is not always a stronger one here") for line in scarf_report(Scarf(table))["assumptions"])  # noqa: E731
    assert not warns(pushed) and warns(describe_scarf(pushed, _entries(scarf__plies_removed=4)))
    unheld = describe_scarf(None, [entry for entry in WEAK if entry["path"] != "both.F2t"])
    assert any("strength, which is not stated" in line for line in compare_scarf(unheld, "scarf.slope", [10, 20])["rows"][0]["not_checked"])
