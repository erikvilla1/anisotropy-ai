"""Ribs as a list (ADR-0150): a wing file states its ribs by a spacing or one by one, both read into the geometry's rib stations; the
hand calculation's buckling reads the bay each station lies in, so a rib moved changes the two bays it bounds and nothing else."""

import tomllib
from pathlib import Path

import numpy as np
import pytest

from anisotropy_engine.wing import analyze_wing, box_section, wing_from_dict, wing_report, wing_views
from anisotropy_engine.wing.description import even_rib_stations
from anisotropy_engine.wing.section import skin_buckling_load, web_shear_buckling_load

EXAMPLE = Path(__file__).parents[1] / "examples" / "example-wing.toml"


def example(ribs: list[float] | None = None, **geometry) -> dict:
    """The example wing file (half span 2 m, ribs every 0.5 m), its ribs listed one by one when `ribs` is given."""
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    if ribs is not None:
        del data["geometry"]["rib_spacing"]
        data["geometry"]["ribs"] = ribs
    data["geometry"].update(geometry)
    return data


def worked(data: dict) -> dict:
    wing, envelope = wing_from_dict(data)
    result = analyze_wing(wing, envelope)
    report = wing_report(result, data["units"], data["envelope"]["speed_unit"])
    report.pop("seconds")
    return {"report": report, "views": wing_views(result, data["units"])}


def test_ribs_listed_one_by_one_are_the_wing_the_spacing_states():
    spaced, listed = wing_from_dict(example())[0], wing_from_dict(example(ribs=[0, 0.25, 0.5, 0.75, 1]))[0]
    assert spaced.geometry.rib_stations_m == listed.geometry.rib_stations_m == (0.0, 0.5, 1.0, 1.5, 2.0)
    assert worked(example()) == worked(example(ribs=[0, 0.25, 0.5, 0.75, 1]))  # every number of the hand calculation, to the bit
    assert spaced.geometry.rib_bays_m == (0.5, 0.5, 0.5, 0.5)


def test_a_spacing_places_ribs_at_the_root_every_spacing_and_the_tip():
    assert even_rib_stations(2.0, 0.6) == pytest.approx((0.0, 0.6, 1.2, 1.8, 2.0))
    assert even_rib_stations(2.0, 0.5) == (0.0, 0.5, 1.0, 1.5, 2.0)
    assert even_rib_stations(2.0, 2.0) == (0.0, 2.0)
    assert even_rib_stations(2.0, 0.6666666)[-1] == 2.0 and len(even_rib_stations(2.0, 0.6666666)) == 4  # a last bay of a micrometre joins the one before


@pytest.mark.parametrize(("geometry", "reason"), [
    ({"ribs": [0, 0.5, 1], "rib_spacing": 0.5}, "give rib_spacing or ribs, not both"),
    ({"ribs": [0.1, 0.5, 1]}, "ribs start at the root (0) and end at the tip (1)"),
    ({"ribs": [0, 0.5, 0.9]}, "ribs start at the root (0) and end at the tip (1)"),
    ({"ribs": [0]}, "ribs start at the root (0) and end at the tip (1)"),
    ({"ribs": []}, "leave ribs out for none"),
    ({"ribs": [0, 0.6, 0.4, 1]}, "each a larger fraction of the half span than the one before"),
    ({"ribs": [0, 0.5, 0.5, 1]}, "each a larger fraction of the half span than the one before"),
    ({"ribs": [0, "half", 1]}, "ribs is a list of fractions of the half span"),
    ({"ribs": 0.5}, "ribs is a list of fractions of the half span"),
    ({"ribs": [0, True, 1]}, "ribs is a list of fractions of the half span"),
    ({"rib_spacing": 0}, "rib_spacing must be greater than 0"),
])
def test_ribs_the_wing_cannot_have_are_refused_in_the_files_words(geometry, reason):
    data = example()
    del data["geometry"]["rib_spacing"]
    data["geometry"].update(geometry)
    with pytest.raises(ValueError, match=reason.replace("(", r"\(").replace(")", r"\)")):
        wing_from_dict(data)


def test_a_rib_layup_without_ribs_is_refused_and_ribs_without_a_layup_are_not():
    data = example()
    del data["geometry"]["rib_spacing"]
    with pytest.raises(ValueError, match="A rib layup was given but no ribs"):
        wing_from_dict(data)
    del data["rib"]
    data["geometry"]["ribs"] = [0, 0.4, 1]
    wing, _ = wing_from_dict(data)  # the hand calculation needs no rib layup; the finite element model asks for one
    assert wing.rib is None and wing.geometry.rib_stations_m == pytest.approx((0.0, 0.8, 2.0))


def test_each_station_lies_in_a_bay_and_at_an_inner_rib_in_the_longer_of_its_two():
    geometry = wing_from_dict(example(ribs=[0, 0.2, 0.5, 1]))[0].geometry
    assert geometry.rib_bays_m == pytest.approx((0.4, 0.6, 1.0))
    bays = geometry.rib_bays_at([0.0, 0.1, 0.4, 0.5, 1.0, 1.5, 2.0])
    assert bays == pytest.approx([0.4, 0.4, 0.6, 0.6, 1.0, 1.0, 1.0])  # 0.4 m and 1.0 m are ribs: the longer bay beside each
    assert wing_from_dict(example(ribs=[0, 1]))[0].geometry.rib_bays_at([1.0]) == pytest.approx([2.0])  # ribs at the root and tip alone


def test_a_stations_buckling_is_its_own_bays_and_a_rib_moved_changes_only_the_bays_it_bounds():
    """The skin's buckling ratio at a station is the buckling load of its bay's panel over the panel's mean compression there; moving
    the rib at 1.0 m to 0.8 m changes the stations from 0.5 to 1.5 m, the two bays it bounds, and leaves every other station alone."""
    even = analyze_wing(*wing_from_dict(example(ribs=[0, 0.25, 0.5, 0.75, 1])))
    moved = analyze_wing(*wing_from_dict(example(ribs=[0, 0.25, 0.4, 0.75, 1])))
    case = 0
    y = even.cases[case].stations.y
    assert np.array_equal(y, moved.cases[case].stations.y)
    section = moved.section
    for station in (5, 18, 30):  # 0.2 m in the root bay (0.5 m long), 0.72 m in the bay 0.5 to 0.8 m, 1.2 m in the bay 0.8 to 1.5 m
        bay = {5: 0.5, 18: 0.3, 30: 0.7}[station]
        loads = moved.cases[case].stations.skin_load[:, station]
        expected = min(skin_buckling_load(section.skin.D, w, bay, section.skin.core_shear) / -n for w, n in zip(section.skin_panel_widths_m, loads) if n < 0)
        assert moved.cases[case].stations.buckling_ratio[station] == pytest.approx(expected, rel=1e-12)
        web = moved.cases[case].stations.web_buckling_ratio[0, station]
        flow = moved.cases[case].stations.web_shear_flow[0, station]
        assert web == pytest.approx(web_shear_buckling_load(section.spar.D, bay, section.spar_heights_m[0]) / flow, rel=1e-12)
    changed = ~np.isclose(even.cases[case].stations.buckling_ratio, moved.cases[case].stations.buckling_ratio, rtol=1e-14, atol=0)
    # at the rib at 0.5 m the longer bay is the root's either way; at 1.5 m it is now the 0.7 m bay
    assert set(np.flatnonzero(changed)) == set(np.flatnonzero((y > 0.5 + 1e-9) & (y < 1.5 + 1e-9)))
    assert moved.cases[case].stations.buckling_ratio[18] > even.cases[case].stations.buckling_ratio[18]  # a shorter bay buckles later


def test_the_design_summary_reads_the_root_bay():
    shorter = box_section(wing_from_dict(example(ribs=[0, 0.06, 1]))[0])
    longer = box_section(wing_from_dict(example(ribs=[0, 0.4, 1]))[0])
    assert shorter.skin_buckling_load > longer.skin_buckling_load
    assert shorter.skin_buckling_loads == shorter.bay_buckling_loads(0.12, 2.0)[0]
