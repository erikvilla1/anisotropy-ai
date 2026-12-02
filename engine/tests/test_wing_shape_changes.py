"""A wing's shape as CAD reads and changes it (ADR-0150): the shape map of a wing file, and typed shape changes made on a copy, every
one or none, each with a line that says its arithmetic. Whether the changed wing can be built and carries its loads is judged by the
engine's reading of the file and the hand calculation, which the last tests ask."""

import copy

import pytest

from anisotropy_engine.wing import analyze_wing, wing_from_dict
from anisotropy_engine.wing.shape_changes import MAX_SHAPE_CHANGES, WingShapeChange, change_wing_shape, wing_digest, wing_shape_map
from test_wing import example
from test_wing_caps import capped

LOADS_NOTE = "The aileron's stations and the gust's wing area are stated with the loads and stay as they are."


def sizes_of(reading: dict) -> dict[str, dict]:
    return {s["key"]: s for s in reading["sizes"]}


def changed(changes: list[dict], data: dict | None = None):
    data = example() if data is None else data
    kept = copy.deepcopy(data)
    out = change_wing_shape(data, changes)
    assert data == kept, "the wing sent is never changed"
    return out


def us_wing() -> dict:
    return example(**{"units": "US", "geometry.half_span": 80, "geometry.chord": 18, "geometry.rib_spacing": 20})


# ------------------------------------------------------------------------------------------- the shape map

def test_the_example_is_read_by_its_sizes_with_the_span_and_the_spars_places_worked_out():
    reading = wing_shape_map(example())
    sizes = sizes_of(reading)
    assert reading["template"] == "wing" and reading["units"] == {"system": "SI", "length": "m"}
    assert list(sizes) == ["half_span", "span", "chord", "airfoil", "front_spar", "rear_spar", "rib_spacing"]
    assert sizes["half_span"]["value"] == 2.0 and sizes["half_span"]["label"] == "Half span (m)" and sizes["half_span"]["rule"] == "above 0"
    assert sizes["span"]["value"] == 4 and "changes the half span" in sizes["span"]["derived"]
    assert "width" in sizes["chord"]["names"] and sizes["airfoil"]["value"] == "naca-2412" and sizes["airfoil"]["unit"] == ""
    assert sizes["front_spar"]["unit"] == "share of the chord" and sizes["front_spar"]["from_leading_edge"] == 0.1125
    assert sizes["rear_spar"]["from_leading_edge"] == 0.2925
    assert reading["digest"] == wing_digest(example()) and reading["spar_caps"] is None and reading["zones"] == []


def test_the_ribs_are_numbered_from_the_root_and_placed_in_the_files_unit():
    ribs = wing_shape_map(example())["ribs"]
    assert ribs["by"] == "spacing" and ribs["spacing"] == 0.5 and ribs["layup"] is True and ribs["unit"] == "m"
    assert [(r["rib"], r["fraction"], r["at"], r["where"]) for r in ribs["ribs"]] == [
        (1, 0, 0, "root"), (2, 0.25, 0.5, None), (3, 0.5, 1, None), (4, 0.75, 1.5, None), (5, 1, 2, "tip")]
    listed = wing_shape_map(example(**{"geometry.rib_spacing": None, "geometry.ribs": [0, 0.4, 1]}))
    assert listed["ribs"]["by"] == "list" and [r["at"] for r in listed["ribs"]["ribs"]] == [0, 0.8, 2]
    assert "rib_spacing" not in sizes_of(listed)  # ribs listed one by one have no spacing to change
    none = wing_shape_map(example(**{"geometry.rib_spacing": None, "rib": None}))
    assert none["ribs"] is None and {f["id"]: f["on"] for f in none["features"]} == {"ribs": False, "spar_caps": False}


def test_a_wing_with_caps_offers_their_widths_and_its_zones_are_placed_from_the_root():
    data = capped()
    data["skin"]["zones"] = [{"start": 0.0, "end": 0.4, "half_stack": [0, 0, 45, -45, 0]}]
    reading = wing_shape_map(data)
    sizes = sizes_of(reading)
    assert sizes["front_cap_width"]["value"] == 0.045 and sizes["front_cap_width"]["unit"] == "m"
    assert reading["spar_caps"]["front_width"] == 0.045 and {f["id"]: f["on"] for f in reading["features"]}["spar_caps"]
    assert reading["zones"] == [{"part": "skin", "title": "Skins", "start": 0.0, "end": 0.4, "from": 0, "to": 0.8,
                                 "half_stack": [0, 0, 45, -45, 0]}]


def test_a_wing_in_us_units_is_read_in_inches():
    sizes = sizes_of(wing_shape_map(us_wing()))
    assert sizes["half_span"]["label"] == "Half span (in)" and sizes["span"]["value"] == 160 and sizes["front_spar"]["from_leading_edge"] == 4.5


# ------------------------------------------------------------------------------------------- sizes

@pytest.mark.parametrize(("change", "line"), [
    ({"action": "scale", "size": "half_span", "factor": 1.2}, "Half span (m): 2 → 2.4 (2 × 1.2)"),
    ({"action": "add", "size": "half_span", "value": -100, "unit": "mm"}, "Half span (m): 2 → 1.9 (2 − 100 mm)"),
    ({"action": "set", "size": "span", "value": 5}, "Span, tip to tip (m): 4 → 5, so the half span is 2.5 m"),
    ({"action": "set", "size": "chord", "value": 500, "unit": "millimetres"}, "Chord (m): 0.45 → 0.5 (500 mm)"),
    ({"action": "add", "size": "front_spar", "value": 20, "unit": "mm"}, "Front spar (share of the chord): 0.25 → 0.294444444444 (0.25 + 0.02 m ÷ chord 0.45 m)"),
    ({"action": "set", "size": "rear_spar", "value": 70, "unit": "%"}, "Rear spar (share of the chord): 0.65 → 0.7 (70 % of the chord)"),
    ({"action": "set", "size": "airfoil", "value": "NACA 4412"}, "Airfoil: naca-2412 → naca-4412"),
    ({"action": "set", "size": "rib_spacing", "value": 400, "unit": "mm"}, "Rib spacing (m): 0.5 → 0.4 (400 mm)"),
])
def test_a_size_is_set_scaled_or_added_to_with_its_arithmetic_on_its_line(change, line):
    out = changed([change])
    assert out.ok and out.done == [line]


def test_a_span_or_chord_change_says_what_it_leaves_alone():
    longer = changed([{"action": "scale", "size": "half_span", "factor": 1.2}])
    assert longer.wing["geometry"]["half_span"] == 2.4 and longer.wing["geometry"]["rib_spacing"] == 0.5
    assert longer.notes == ["The ribs stay 0.5 m apart, from the root.", LOADS_NOTE]
    assert longer.wing["envelope"]["aileron"] == example()["envelope"]["aileron"]
    wider = changed([{"action": "set", "size": "chord", "value": 0.5}])
    assert wider.wing["geometry"]["front_spar"] == 0.25 and wider.notes[0].startswith("The spars keep their shares of the chord")
    span = changed([{"action": "set", "size": "span", "value": 5}])
    assert span.wing["geometry"]["half_span"] == 2.5


def test_a_change_is_worked_in_decimals_and_kept_to_twelve_figures():
    third = changed([{"action": "scale", "size": "chord", "factor": "0.333333333333333333"}])
    assert third.wing["geometry"]["chord"] == 0.15 and third.done == ["Chord (m): 0.45 → 0.15 (0.45 × 0.333333333333333333)"]
    tenth = changed([{"action": "add", "size": "half_span", "value": 0.1}])
    assert tenth.wing["geometry"]["half_span"] == 2.1  # 2 + 0.1, not 2.1000000000000001


def test_units_of_the_wings_own_system_are_converted_and_the_other_systems_refused():
    assert changed([{"action": "set", "size": "half_span", "value": 0.5, "unit": "ft"}]).refused == [
        {"change": 1, "reason": "ft belongs to the other unit system, and this wing is stated in m: give it in m"}]
    us = changed([{"action": "add", "size": "half_span", "value": 1, "unit": "ft"}], us_wing())
    assert us.done == ["Half span (in): 80 → 92 (80 + 1 ft)"] and us.wing["geometry"]["half_span"] == 92
    assert "belongs to the other unit system" in changed([{"action": "set", "size": "chord", "value": 400, "unit": "mm"}], us_wing()).refused[0]["reason"]
    assert "is not a length unit" in changed([{"action": "set", "size": "chord", "value": 4, "unit": "kg"}]).refused[0]["reason"]


def test_the_caps_widths_change_only_on_a_wing_with_caps():
    out = changed([{"action": "add", "size": "rear_cap_width", "value": 5, "unit": "mm"}], capped())
    assert out.ok and out.done == ["Rear spar cap width (m): 0.045 → 0.05 (0.045 + 5 mm)"] and out.wing["spar_caps"]["rear_width"] == 0.05
    assert changed([{"action": "set", "size": "front_cap_width", "value": 0.04}]).refused == [
        {"change": 1, "reason": "the wing has no spar caps: they are added on the Layup step, with their plies"}]


# ------------------------------------------------------------------------------------------- ribs

def test_a_rib_added_to_ribs_placed_by_a_spacing_lists_them_one_by_one():
    out = changed([{"action": "add_rib", "at": 0.8}])
    assert out.done == ["Rib added at 0.8 m (40 % of the half span): it is rib 3 of 6 from the root; the ribs every 0.5 m are now listed one by one"]
    assert "rib_spacing" not in out.wing["geometry"] and out.wing["geometry"]["ribs"] == [0, 0.25, 0.4, 0.5, 0.75, 1]
    assert wing_from_dict(out.wing)[0].geometry.rib_stations_m == pytest.approx((0.0, 0.5, 0.8, 1.0, 1.5, 2.0))


def test_ribs_are_added_moved_and_removed_in_order_by_their_number_from_the_root():
    out = changed([{"action": "add_rib", "at": 0.8}, {"action": "move_rib", "rib": 4, "by": -10, "unit": "cm"},
                   {"action": "remove_rib", "rib": 2}])
    assert out.done[1:] == ["Rib 4 moved from 1 m (50 % of the half span) to 0.9 m (45 % of the half span)",
                            "Rib 2 at 0.5 m (25 % of the half span) removed: 5 ribs"]
    assert out.wing["geometry"]["ribs"] == [0, 0.4, 0.45, 0.75, 1]
    moved = changed([{"action": "move_rib", "rib": 3, "at": 40, "unit": "%"}])
    assert moved.wing["geometry"]["ribs"] == [0, 0.25, 0.4, 0.75, 1]


@pytest.mark.parametrize(("change", "reason"), [
    ({"action": "add_rib", "at": 25, "unit": "%"}, "rib 2 stands there already"),
    ({"action": "add_rib", "at": 2.0}, "a rib is added between the root and the tip"),
    ({"action": "add_rib"}, "a rib needs a place"),
    ({"action": "remove_rib", "rib": 1}, "rib 1 is the root's"),
    ({"action": "remove_rib", "rib": 5}, "rib 5 is the tip's"),
    ({"action": "remove_rib", "rib": 6}, "the wing has 5 ribs, numbered 1 (the root) to 5 (the tip)"),
    ({"action": "remove_rib"}, "name the rib by its number from the root, 1 to 5"),
    ({"action": "move_rib", "rib": 3, "at": 1.6}, "rib 3 stays between rib 2 at 0.5 m (25 % of the half span) and rib 4 at 1.5 m"),
    ({"action": "move_rib", "rib": 3, "at": 0.8, "by": 0.1}, "a rib is moved to a place (at) or by an amount (by), one of them"),
    ({"action": "move_rib", "rib": 3, "at": 1.0}, "rib 3 is at 1 m (50 % of the half span) already"),
])
def test_a_rib_change_the_ribs_cannot_take_is_refused_in_words(change, reason):
    out = changed([change])
    assert not out.ok and out.wing == example() and reason in out.refused[0]["reason"]


def test_the_ribs_are_turned_off_with_their_layup_and_on_by_a_spacing_none_chosen_for_you():
    off = changed([{"action": "feature", "feature": "ribs", "on": False}])
    assert off.done == ["Ribs off: the 5 ribs are taken away; their layup, [45/-45]s, goes with them"]
    assert "rib_spacing" not in off.wing["geometry"] and "rib" not in off.wing
    wing, _ = wing_from_dict(off.wing)  # a rib layup without ribs is refused; so it goes with them
    assert wing.geometry.rib_stations_m == () and wing.rib is None
    on = changed([{"action": "feature", "feature": "ribs", "on": True, "sizes": {"rib_spacing": 0.4}}], off.wing)
    assert on.done == ["Ribs on, every 0.4 m from the root, and at the tip"]
    assert on.notes == ["The ribs have no layup yet: FEA sets it before the finite element check."]
    assert "turning the ribs on needs rib_spacing" in changed([{"action": "feature", "feature": "ribs", "on": True}], off.wing).refused[0]["reason"]
    assert changed([{"action": "add_rib", "at": 0.8}], off.wing).refused[0]["reason"] == "the wing has no ribs: turn them on with a rib spacing first"
    assert "the ribs are there already" in changed([{"action": "feature", "feature": "ribs", "on": True, "sizes": {"rib_spacing": 0.4}}]).refused[0]["reason"]


def test_a_spacing_set_on_listed_ribs_places_them_evenly_again():
    listed = changed([{"action": "add_rib", "at": 0.8}]).wing
    out = changed([{"action": "set", "size": "rib_spacing", "value": 0.4}], listed)
    assert out.done == ["Ribs: 6 listed one by one → every 0.4 m from the root, and at the tip"]
    assert out.wing["geometry"]["rib_spacing"] == 0.4 and "ribs" not in out.wing["geometry"]
    assert "placed one by one, not by a spacing" in changed([{"action": "add", "size": "rib_spacing", "value": 0.1}], listed).refused[0]["reason"]


# ------------------------------------------------------------------------------------------- every change or none

@pytest.mark.parametrize(("change", "reason"), [
    ({"action": "set", "size": "width", "value": 1}, "width is not a size of this wing; its sizes are half_span, span, chord"),
    ({"action": "set", "size": "half_span", "value": 20, "unit": "%"}, "Half span (m) is a length: give it in m, or scale it by a factor"),
    ({"action": "scale", "size": "chord", "factor": 1}, "a scale is a factor above 0 other than 1"),
    ({"action": "add", "size": "chord", "value": 0}, "0 is not an amount to add"),
    ({"action": "set", "size": "chord", "value": 0}, "Chord (m) must be above 0; it would be 0"),
    ({"action": "add", "size": "chord", "value": -0.45}, "Chord (m) must be above 0; it would be 0"),
    ({"action": "set", "size": "front_spar", "value": 1.2}, "is a share of the chord, between 0 and 1"),
    ({"action": "set", "size": "chord", "value": 0.45}, "Chord (m) is 0.45 already"),
    ({"action": "set", "size": "chord", "value": "wide"}, "wide is not a number"),
    ({"action": "set", "size": "chord", "value": "1e999"}, "1e999 is not a number"),
    ({"action": "set", "size": "airfoil", "value": "clark-y"}, "is not a NACA four-digit airfoil"),
    ({"action": "scale", "size": "airfoil", "factor": 2}, "the airfoil is changed by its name"),
    ({"action": "set", "size": "airfoil", "value": "naca 2412"}, "the airfoil is naca-2412 already"),
])
def test_a_change_the_shape_cannot_take_is_refused_in_words(change, reason):
    out = changed([change])
    assert not out.ok and out.wing == example() and reason in out.refused[0]["reason"]


def test_one_refused_change_refuses_them_all_and_names_each():
    out = changed([{"action": "set", "size": "chord", "value": 0.5}, {"action": "set", "size": "width", "value": 1},
                   {"action": "stretch"}])
    assert not out.ok and out.done == [] and out.wing == example()
    assert [r["change"] for r in out.refused] == [2, 3] and out.refused[1]["reason"].startswith("not a shape change")


def test_no_changes_too_many_or_none_that_changes_anything_are_refused():
    assert changed([]).refused == [{"change": 0, "reason": "no change was given"}]
    many = [{"action": "add", "size": "chord", "value": 0.001}] * (MAX_SHAPE_CHANGES + 1)
    assert changed(many).refused == [{"change": 0, "reason": f"at most {MAX_SHAPE_CHANGES} changes at a time; {MAX_SHAPE_CHANGES + 1} were given"}]
    there_and_back = [{"action": "add", "size": "chord", "value": 0.05}, {"action": "add", "size": "chord", "value": -0.05}]
    assert changed(there_and_back).refused == [{"change": 0, "reason": "these changes leave the shape as it is"}]
    assert changed([{"action": "set", "size": "chord", "value": 1}], {"title": "no geometry"}).refused[0]["reason"].startswith("the wing file has no [geometry]")


def test_a_change_is_typed_extra_keys_and_numbers_that_are_not_finite_are_refused():
    for bad in ({"action": "set", "size": "chord", "value": 1, "colour": "red"}, {"action": "set", "size": "chord", "value": float("inf")},
                {"action": "feature", "feature": "hole", "on": True}, {"action": "remove_rib", "rib": 0}):
        with pytest.raises(ValueError):
            WingShapeChange.model_validate(bad)


# ------------------------------------------------------------------------------------------- the engine judges the wing after

def test_the_engine_refuses_what_only_the_whole_wing_can_say():
    """A spar ahead of the other, or a web with no height, is not a size's own rule: the change is made, and the engine's reading or the
    hand calculation refuses the wing after (the API judges it `fail`)."""
    crossed = changed([{"action": "set", "size": "front_spar", "value": 0.8}])
    assert crossed.ok
    with pytest.raises(ValueError, match="front < rear"):
        wing_from_dict(crossed.wing)
    aft = changed([{"action": "set", "size": "rear_spar", "value": 0.95}])
    with pytest.raises(ValueError, match="no height"):
        analyze_wing(*wing_from_dict(aft.wing))


def test_a_rib_moved_by_a_change_is_the_wing_the_list_states():
    moved = changed([{"action": "move_rib", "rib": 3, "at": 0.8}])
    listed = example(**{"geometry.rib_spacing": None, "geometry.ribs": [0, 0.25, 0.4, 0.75, 1]})
    assert moved.wing == listed
