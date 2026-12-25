"""The material loader: cited library datasets become engine inputs in SI with their pages."""

from pathlib import Path

import pytest

from anisotropy_engine.cases import load_case, solve_case
from anisotropy_engine.library import find_dataset, library_material, list_datasets, load_library
from anisotropy_engine.units import DEG_F, INCH, PSI

CASES = Path(__file__).parents[1] / "validation" / "cases"


def test_library_file_is_a_schema_1_export_with_the_50_public_materials():
    data = load_library()
    assert data["schemaVersion"] == 1
    ids = {d["materialId"] for d in data["datasets"]}
    assert len(ids) == 50
    assert len({d["datasetId"] for d in data["datasets"]}) == len(data["datasets"])
    summaries = list_datasets()
    assert {s["material_id"] for s in summaries} == ids
    assert sum(s["primary"] for s in summaries) == 50


def test_im7_8552_measured_means_convert_printed_units_to_si():
    m = library_material("im7-8552", "ncamp-im7-8552-2019-rtd-measured-v1")  # named: no longer the primary dataset (ADR-0164)
    assert m.dataset_id == "ncamp-im7-8552-2019-rtd-measured-v1"
    assert m.lamina.E1 == pytest.approx(23.51e6 * PSI, rel=1e-12)
    assert m.lamina.E2 == pytest.approx(1.30e6 * PSI, rel=1e-12)
    assert m.lamina.G12 == pytest.approx(0.68e6 * PSI, rel=1e-12)
    assert m.lamina.nu12 == 0.316
    assert m.value("E1").source_value == 23.51 and m.value("E1").source_unit == "Msi"
    assert m.value("E1").page == 30 and m.value("E1").reference_url.endswith("#page=30")
    # Strengths: the direct values, the cross-ply back-out for F1c, and the 5%-strain shear for F6.
    assert m.lamina.strengths is not None
    assert m.lamina.strengths.F1t == pytest.approx(371.08e3 * PSI, rel=1e-12)
    assert m.value("F1c").key == "F1c-derived" and m.value("F1c").basis == "Derived lamina mean"
    assert m.lamina.strengths.F1c == pytest.approx(251.13e3 * PSI, rel=1e-12)
    assert m.value("F6").key == "F12-5pct"
    assert m.lamina.strengths.F6 == pytest.approx(13.22e3 * PSI, rel=1e-12)
    assert m.ply_thickness_m == pytest.approx(0.0072 * INCH, rel=1e-12)
    assert m.lamina.thermal_expansion is None
    assert any(item.startswith("thermal expansion") for item in m.not_provided)
    assert "CAM-RP-2009-015" in m.citation and m.rights == "open-publisher"


def test_im7_8552_defaults_to_ncamps_normalized_means_the_fibre_values_normalized_the_rest_as_measured():
    """ADR-0164: the material named alone takes NCAMP's normalized RTD means (Table 2-1, p. 28) for E1t, F1t, E1c and the derived F1c;
    every other value is the measured record's."""
    m, measured = library_material("im7-8552"), library_material("im7-8552", "ncamp-im7-8552-2019-rtd-measured-v1")
    assert m.dataset_id == "ncamp-im7-8552-2019-rtd-normalized-v1"
    assert m.lamina.E1 == pytest.approx(22.99e6 * PSI, rel=1e-12) and m.value("E1").page == 30
    assert m.lamina.strengths.F1t == pytest.approx(362.69e3 * PSI, rel=1e-12)
    assert m.lamina.strengths.F1c == pytest.approx(248.94e3 * PSI, rel=1e-12) and m.value("F1c").page == 28
    assert (m.lamina.E2, m.lamina.G12, m.lamina.nu12) == (measured.lamina.E2, measured.lamina.G12, measured.lamina.nu12)
    assert (m.lamina.strengths.F2t, m.lamina.strengths.F2c, m.lamina.strengths.F6) == (measured.lamina.strengths.F2t, measured.lamina.strengths.F2c,
                                                                                         measured.lamina.strengths.F6)
    assert m.ply_thickness_m == measured.ply_thickness_m == pytest.approx(0.0072 * INCH, rel=1e-12)
    assert "normalized" in m.value("E1").basis.lower() and m.value("E2").basis == "Measured mean"


def test_a_book_or_a_search_link_is_cited_by_printed_page_and_a_document_link_opens_at_its_page():
    # ADR-0018 amendment 2: the textbook links to its publisher and the dissertation to a search, so neither link is the
    # document; both are cited by printed page only, with no #page= anchor and no PDF page in the export.
    book = library_material("as4-3501")
    assert book.value("E1").page == 377 and book.value("E1").printed_page == 377
    assert "#page=" not in book.value("E1").reference_url
    assert find_dataset("as4-3501")["source"]["page"] == 377
    dissertation = library_material("x840-z60-pw")
    assert dissertation.value("E1").page == 79 and dissertation.value("E1").printed_page == 79
    assert "#page=" not in dissertation.value("E1").reference_url
    record = find_dataset("x840-z60-pw")
    assert record["source"]["page"] == 79 and record["source"]["linkKind"] == "search"
    assert {p["sourcePage"] for p in record["properties"]} == {79}
    # The NASA report's link is the public PDF itself: its value opens at the PDF page and also names the printed one.
    nasa = library_material("im7-8552", "nasa-tm-20230001560-im7-8552-rt-measured-v1")
    assert nasa.value("E1").page == 18 and nasa.value("E1").printed_page == 12
    assert nasa.value("E1").reference_url.endswith("TM-20230001560.pdf#page=18")


def test_the_nasa_dataset_of_the_same_material_is_a_separate_choice_with_direct_compression():
    m = library_material("im7-8552", "nasa-tm-20230001560-im7-8552-rt-measured-v1")
    assert m.lamina.E1 == pytest.approx(23.105148e6 * PSI, rel=1e-12)
    assert m.value("F1c").key == "F1c" and m.lamina.strengths.F1c == pytest.approx(116.744e3 * PSI, rel=1e-12)
    assert m.value("F6").key == "F12-5pct"
    assert m.ply_thickness_m == pytest.approx(0.18e-3, rel=1e-12)


def test_textbook_values_in_si_convert_without_change_and_carry_thermal_expansion():
    m = library_material("as4-3501")
    assert m.lamina.E1 == 147e9 and m.lamina.E2 == 10.3e9 and m.lamina.G12 == 7e9 and m.lamina.nu12 == 0.27
    assert m.value("F6").key == "F12" and m.lamina.strengths.F6 == 76e6
    assert m.lamina.strengths.F1c == 1725e6
    assert m.lamina.thermal_expansion.alpha1 == pytest.approx(-0.9e-6)
    assert m.lamina.thermal_expansion.alpha2 == pytest.approx(27e-6)
    assert m.ply_thickness_m is None and any(item.startswith("ply thickness") for item in m.not_provided)


def test_density_and_fiber_volume_fraction_are_cited_when_the_record_states_one_value():
    textbook = library_material("as4-3501")  # Table A.4: 1.6 g/cm^3 recorded in kg/m^3, Vf 63 %
    assert textbook.density_kg_per_m3 == 1600.0 and textbook.fiber_volume_fraction == pytest.approx(0.63)
    assert textbook.value("density").source_value == 1.6 and textbook.value("density").source_unit == "g/cm³"
    assert textbook.value("Vf").unit == "—" and textbook.value("Vf").key == "Vf"
    ncamp = library_material("im7-8552")  # the panel summary: density-LT 1.58 g/cm^3, Vf-LT 57.3 %
    assert ncamp.density_kg_per_m3 == pytest.approx(1580.0) and ncamp.fiber_volume_fraction == pytest.approx(0.573)
    assert ncamp.value("density").key == "density-LT" and ncamp.value("Vf").key == "Vf-LT"
    # Beside the values the analysis used, not among them: a deck header lists `values` and stays as it was.
    assert [v.role for v in ncamp.extra_values] == ["density", "Vf"]
    assert all(v.role not in ("density", "Vf") for v in ncamp.values)
    assert not any(item.startswith(("density", "fiber volume")) for item in ncamp.not_provided)


def test_a_record_without_a_density_or_a_fraction_says_so_instead_of_guessing():
    m = library_material("x840-z60-pw")  # a density, no fiber volume fraction
    assert m.density_kg_per_m3 == pytest.approx(1610.0) and m.fiber_volume_fraction is None
    assert any(item == "fiber volume fraction: none of Vf, Vf-LT, Vf-WT, Vf-nominal" for item in m.not_provided)
    nasa = library_material("im7-8552", "nasa-tm-20230001560-im7-8552-rt-measured-v1")  # neither
    assert nasa.density_kg_per_m3 is None and nasa.fiber_volume_fraction is None
    assert any(item.startswith("density: none of") for item in nasa.not_provided)
    assert nasa.extra_values == () and all(v.role not in ("density", "Vf") for v in nasa.values)


def test_fahrenheit_expansion_coefficients_convert_to_per_kelvin():
    assert (1e-6 / DEG_F) == pytest.approx(1.8e-6)


def test_the_offset_shear_strength_never_stands_in_for_f6():
    m = library_material("as4-8552s-pw")  # Reports only the 0.2% offset shear strength at RTD.
    assert m.lamina.strengths is None
    assert any("F6" in item for item in m.not_provided)
    assert all(v.key != "F12-offset" for v in m.values)


def test_a_report_s_hot_wet_column_is_its_own_dataset_beside_the_room_temperature_one():
    # ADR-0229: NCAMP's ETW column of IM7 / 8552 (250 °F after moisture equilibrium at 160 °F, 85% RH), Table 2-1 p. 28
    rtd = library_material("im7-8552", "ncamp-im7-8552-2019-rtd-measured-v1")
    etw = library_material("im7-8552", "ncamp-im7-8552-2019-etw-measured-v1")
    assert find_dataset("im7-8552", "ncamp-im7-8552-2019-etw-measured-v1")["environment"] == {"code": "ETW", "temperatureF": 250, "moisture": "wet"}
    assert etw.lamina.E2 == pytest.approx(0.81 * 1e6 * PSI) and etw.lamina.E2 < rtd.lamina.E2
    assert etw.lamina.strengths.F6 == pytest.approx(5.54 * 1e3 * PSI)  # ASTM D3518 at 5% strain, p. 34
    assert etw.value("F2c").page == 33 and etw.value("F2c").source_value == 19.02
    assert etw.ply_thickness_m == pytest.approx(0.0072 * INCH)  # the nominal ply of the same report


def test_a_shear_maximum_before_5_percent_strain_gives_f6_when_the_report_has_no_5_percent_value():
    # IM7 / 8552 cold dry: the ±45° specimens failed before 5% strain, so the report gives the maximum (16.56 ksi, p. 34)
    cold = library_material("im7-8552", "ncamp-im7-8552-2019-ctd-measured-v1")
    assert cold.value("F6").key == "F12-max"
    assert cold.lamina.strengths.F6 == pytest.approx(16.56 * 1e3 * PSI)


def test_a_cross_ply_back_out_gives_f1t_when_the_report_has_no_direct_tensile_strength():
    # ADR-0229 amendment 1: HTS40 / MTM45-1 (NCAMP CAM-RP-2009-010 Rev B) gives F1t only from [0/90] cross-ply tests, Table 2-1 p. 24
    m = library_material("hts40-mtm45-1")
    assert m.value("F1t").key == "F1t-derived" and m.value("F1t").basis == "Derived lamina mean"
    assert m.lamina.strengths.F1t == pytest.approx(306.84 * 1e3 * PSI)
    hot_wet = library_material("hts40-mtm45-1", "ncamp-hts40-mtm45-1-2016-etw2-measured-v1")  # 250 °F wet
    assert hot_wet.lamina.strengths.F1t == pytest.approx(317.64 * 1e3 * PSI)
    assert hot_wet.lamina.E2 < m.lamina.E2


def test_an_ambient_room_temperature_record_keeps_its_hot_wet_dataset_beside_it():
    # T1100G / 3960 (NCAMP CAM-RP-2023-002 Rev B): RTA is 70 °F in laboratory air; ETW2 is 250 °F after moisture equilibrium
    rta = find_dataset("t1100g-3960", "ncamp-t1100g-3960-2026-rta-measured-v1")
    assert rta["environment"] == {"code": "RTA", "temperatureF": 70, "moisture": "ambient"}
    etw2 = library_material("t1100g-3960", "ncamp-t1100g-3960-2026-etw2-measured-v1")
    assert etw2.lamina.E2 == pytest.approx(0.6996 * 1e6 * PSI)
    assert etw2.value("F2c").page == 40 and etw2.value("F2c").source_value == 15.45


def test_datasets_without_an_elastic_input_set_are_refused_with_the_reason():
    with pytest.raises(ValueError, match="no elastic input set.*no Poisson ratio"):
        library_material("t650-35-976")
    with pytest.raises(ValueError, match="no elastic input set"):
        library_material("7781-e765", "ncamp-e765-2025-rtd-measured-v2")


def test_unknown_ids_name_what_exists():
    with pytest.raises(ValueError, match="unknown library material 'im7'.*'im7-8552'"):
        library_material("im7")
    with pytest.raises(ValueError, match="has no dataset 'nope'.*ncamp-im7-8552"):
        library_material("im7-8552", "nope")
    assert find_dataset("7781-e765")["datasetId"] == "agate-e765-2001-rtd-measured-v2"


def test_a_case_can_name_a_library_dataset_and_take_its_ply_thickness():
    case = load_case(CASES / "library-im7-8552-axial-check.toml")
    solution = solve_case(case)
    item = solution.library["material"]
    assert item.dataset_id == "ncamp-im7-8552-2019-rtd-measured-v1"
    assert solution.plies[0].thickness_m == pytest.approx(0.0072 * INCH, rel=1e-12)
    assert solution.plies[0].material.E1 == pytest.approx(23.51e6 * PSI, rel=1e-12)


def test_library_tables_cannot_mix_typed_values_and_need_a_thickness_when_the_dataset_has_none():
    case = load_case(CASES / "library-im7-8552-axial-check.toml")
    mixed = {**case, "material": {"library": "im7-8552", "E1": 150.0}}
    with pytest.raises(ValueError, match="unknown fields \\['E1'\\]"):
        solve_case(mixed)
    no_thickness = {**case, "material": {"library": "as4-3501"}}
    with pytest.raises(ValueError, match="has no ply thickness; give laminate.ply_thickness"):
        solve_case(no_thickness)
    typed = {**case, "material": {"E1": 150.0, "E2": 10.0, "G12": 5.0, "nu12": 0.3}}
    with pytest.raises(ValueError, match="laminate.ply_thickness is required"):
        solve_case(typed)


def test_a_temperature_change_needs_a_dataset_with_expansion_coefficients():
    case = load_case(CASES / "library-im7-8552-axial-check.toml")
    thermal = {**case, "applied": {**case["applied"], "delta_T": -100.0}}
    with pytest.raises(ValueError, match="delta_T needs alpha1 and alpha2"):
        solve_case(thermal)
    ok = {**thermal, "material": {"library": "as4-3501"}, "laminate": {"layup": [0], "ply_thickness": 0.25}}
    assert solve_case(ok).delta_T == -100.0


def test_a_dataset_with_some_strengths_and_not_all_says_which_it_gives_and_what_it_reports_near_the_missing_one():
    from anisotropy_engine.library import partial_strengths

    held, near = partial_strengths("as4-8552s-pw")
    assert sorted(held) == ["F1c", "F1t", "F2c", "F2t"] and all(value.unit == "Pa" and value.value > 1e8 for value in held.values())
    assert list(near) == ["F6"] and near["F6"] == [{"label": "Shear strength · 0.2% offset", "value": 8.11, "unit": "ksi"}]
    assert library_material("as4-8552s-pw").lamina.strengths is None, "its ply still has all five or none"
    assert partial_strengths("im7-8552") == ({}, {}), "a dataset with all five has nothing partial"


def test_an_adhesive_is_listed_with_its_hot_wet_dataset_and_never_read_as_a_ply():
    # ADR-0230: FM 300 from DOT/FAA/AR-02/97 Table 2 (printed p. 14): 180 °F after 1000 h at 145 °F and 85% RH
    etw = find_dataset("fm-300", "faa-ar-02-97-fm-300-2002-etw-measured-v1")
    assert etw["environment"] == {"code": "ETW", "temperatureF": 180, "moisture": "wet"}
    values = {p["key"]: p["value"] for p in etw["properties"]}
    assert values["tau-apparent"] == 5.0003 and values["G-adhesive"] == 0.0826
    with pytest.raises(ValueError, match="no elastic input set"):
        library_material("fm-300")


def test_a_library_adhesive_gives_the_values_a_bond_is_worked_with_and_leaves_out_what_its_source_does_not_give():
    # ADR-0240: Metlbond 329 from NASA report 19740022823 p. 3 (9,400 psi, 0.34 Msi, 0.008 in), EA 9396 at 180 °F from DOT/FAA/AR-02/97, which gives no modulus
    from anisotropy_engine.library import library_adhesive, list_adhesives, list_plies

    held = library_adhesive("metlbond-329")
    assert held.value("shear_modulus").value == pytest.approx(0.34e6 * PSI) and held.value("shear_strength").value == pytest.approx(9400 * PSI)
    assert held.value("thickness").value == pytest.approx(0.008 * 0.0254) and all(item.page and held.citation for item in held.values)
    dry = library_adhesive("ea-9396", next(d["datasetId"] for d in load_library()["datasets"] if d["materialId"] == "ea-9396" and d["environment"]["code"] == "ETD"))
    assert dry.value("shear_modulus") is None and dry.value("shear_strength") is not None
    with pytest.raises(ValueError, match="not an adhesive"):
        library_adhesive("im7-8552")
    assert len(list_adhesives()) == 19 and {row["form"] for row in list_adhesives()} == {"Film adhesive", "Paste adhesive"}
    assert "t300-5208" in {row["id"] for row in list_plies()} and not {row["id"] for row in list_plies()} & {row["id"] for row in list_adhesives()}


def test_t300_5208_is_the_ply_as_its_nasa_report_prints_it():
    # NASA/TP-1999-209107 Table 13, printed p. 35
    held = library_material("t300-5208")
    assert held.lamina.E1 == pytest.approx(19.0e6 * PSI) and held.lamina.E2 == pytest.approx(1.89e6 * PSI) and held.lamina.G12 == pytest.approx(0.93e6 * PSI)
    assert held.lamina.nu12 == 0.38 and held.value("tply").source_value == 0.00535
    assert [held.value(role).source_value for role in ("F1t", "F1c", "F2t", "F2c", "F6")] == [200, 165, 11.74, 27.41, 10]
    assert held.value("E1").printed_page == 35 and held.value("E1").page == 41
