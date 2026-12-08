"""The coupon input form (ADR-0046): the blank form writes and reads back, a filled-in form on the public stand-in gives the stand-in's
spec, an element size seeds the tab lines, every refusal names its row, the open-hole block is read, and a coupon's name follows
the rules of the coupon tests. Nothing here touches .local/."""

import re
from pathlib import Path

import pytest
from openpyxl import load_workbook

from anisotropy_fea import paths
from anisotropy_fea.forms import labelled
from anisotropy_fea.case_pages import read_case
from anisotropy_fea.intake import (DEFINITIONS, FIELDS, FORM_VERSION, GLOSSARY, HOWTO, INPUT, LIBRARY, LIBRARY_HELP, PLIES, RECORD, IntakeError,
                                   build_specs, check_form, convert, designation_for, fill_form, library_records, read_form, render_toml, spec_data,
                                   write_blank_form)
from anisotropy_fea.femodel import build_model
from anisotropy_fea.spec import CouponSpec, coupon_card, load_spec, node_lines, parse_spec, row_coordinates, spec_material, to_si
from anisotropy_fea.write_abaqus import write_abaqus


def load_spec_text(text: str):
    return to_si(parse_spec(text))
from anisotropy_engine.library import library_material

from public_coupon import DESIGNATION, PUBLIC_COUPON

PUBLIC_FILL = dict(filled_by="A. Engineer", date="2026-10-25", test="unnotched tension", material_code="IM7", layup_code="L1", standard="none",
                   size_from="the public IM7/8552 check fea/checks/unnotched-im7-8552/", team_model="not built yet", test_data="none",
                   length=250.0, width=25.0, tab_length=56.0, angles=[45, 0, -45, 90], symmetric="yes", library="im7-8552", G13=4688.43, G23=3000.0,
                   control="displacement", value=1.0, element_size=None, mesh_nx=10, mesh_partitions="56, 110, 140, 194", mesh_seeds="28, 27, 10, 27, 28",
                   name_part="Strip", name_instance="Strip-1", name_material="IM7-8552-Lamina", name_layup="Layup-A", name_section="Layup-A-1")
OHT_FILL = dict(filled_by="A. Engineer", date="2026-10-25", test="open-hole tension", material_code="IM7", layup_code="L1",
                size_from="the proportions of ASTM D5766", length=300.0, width=36.0, tab_length=50.0, hole_diameter=6.0, angles=[45, 0, -45, 90],
                symmetric="yes", library="im7-8552", G13=4688.43, G23=3000.0, control="displacement", value=1.0, element_size=2.0)


@pytest.fixture(scope="module", autouse=True)
def local_untouched():
    before = sorted(p.name for p in paths.LOCAL.iterdir()) if paths.LOCAL.is_dir() else None
    yield
    after = sorted(p.name for p in paths.LOCAL.iterdir()) if paths.LOCAL.is_dir() else None
    assert before == after, "the intake tests must not write under .local/"


@pytest.fixture(scope="module")
def blank(tmp_path_factory) -> Path:
    return write_blank_form(tmp_path_factory.mktemp("forms") / "coupon-input-form.xlsx")


def filled(blank: Path, folder: Path, values: dict, **changes) -> Path:
    return fill_form(blank, {**values, **changes}, folder / "filled.xlsx")


def specs_of(blank: Path, folder: Path, values: dict, root: Path | None = None, **changes) -> tuple[str, str]:
    form = read_form(filled(blank, folder, values, **changes))
    checked = check_form(form)
    return build_specs(checked, designation_for(checked, root or folder / "no-coupons"), form.path.name)


# --------------------------------------------------------------------------------------------- the blank form

def test_the_blank_form_has_its_sheets_rows_lists_and_record(blank):
    book = load_workbook(blank)
    assert book.sheetnames == [INPUT, HOWTO, DEFINITIONS, LIBRARY, RECORD] and book[RECORD].sheet_state == "hidden"
    assert labelled(book[RECORD])["Form version"] == FORM_VERSION and labelled(book[RECORD])["Library materials listed"] == str(len(library_records()))
    sheet = book[INPUT]
    labels = [sheet.cell(r, 1).value for r in range(1, sheet.max_row + 1) if sheet.cell(r, 1).value in {f.label for f in FIELDS.values()}]
    assert labels == [f.label for f in FIELDS.values()]  # every row once, in the order of the blocks
    rows = {sheet.cell(r, 1).value: r for r in range(1, sheet.max_row + 1)}
    for f in FIELDS.values():
        assert not sheet.cell(rows[f.label], 2).protection.locked and sheet.cell(rows[f.label], 1).protection.locked, f.label
        assert sheet.cell(rows[f.label], 2).value == f.default, f.label
    assert sheet.protection.sheet and sheet.cell(rows["Length (mm)"], 3).value.startswith("required")
    lists = {str(v.sqref): v.formula1 for v in sheet.data_validations.dataValidation if v.type == "list"}
    assert lists[f"B{rows['Library material']}"] == f"'{LIBRARY}'!$A$2:$A${len(library_records()) + 1}"
    assert lists[f"B{rows['Test']}"] == '"unnotched tension,unnotched compression,open-hole tension,in-plane shear,three-point bending,four-point bending,plate,fibre tow tension"'
    assert str(sheet.cell(rows["Library material"], 3).value).startswith("=IFERROR(INDEX(")
    assert str(sheet.cell(rows["Library material"], 3).value).endswith(f',"{LIBRARY_HELP}")')  # the instruction until a material is picked
    library = book[LIBRARY]
    assert [library.cell(r, 1).value for r in range(2, library.max_row + 1)] == [m.material_id for m in library_records()]
    assert library.cell(1, 1).value == "Id" and library.auto_filter.ref and library.protection.sheet
    for name in (INPUT, HOWTO, DEFINITIONS, LIBRARY):
        for cells in book[name].iter_rows():
            for cell in cells:
                if isinstance(cell.value, str):
                    assert "kernel" not in cell.value.lower() and "ADR" not in cell.value, (name, cell.coordinate)


def test_every_row_says_what_it_means(blank):
    sheet = load_workbook(blank)[INPUT]
    rows = {sheet.cell(r, 1).value: r for r in range(1, sheet.max_row + 1)}
    later_plies = {f"Ply {i}" for i in range(3, PLIES + 1)}  # one ply per row: the first two rows say how, the rest stay quiet
    for f in FIELDS.values():
        if f.label not in later_plies:
            assert sheet.cell(rows[f.label], 3).value, f"the row {f.label!r} has no explanation beside it"
    ply = sheet.cell(rows["Ply 1 (bottom)"], 3).value
    assert "measured from the coupon's length" in ply and "0 = fibres along the pull" in ply  # the direction an engineer asks about first (ADR-0065)


def test_the_definitions_answer_the_first_questions(blank):
    sheet = load_workbook(blank)[DEFINITIONS]
    terms = {sheet.cell(r, 1).value: (sheet.cell(r, 2).value, sheet.cell(r, 3).value) for r in range(5, sheet.max_row + 1)}
    for group, entries in GLOSSARY:
        assert group in terms, group
        for term, meaning, _ in entries:
            assert terms[term][0] == meaning and meaning, term
    for asked in ("Unnotched tension", "Open-hole tension", "In-plane shear", "Ply angle", "Symmetric", "Element size", "Finer mesh",
                  "Your Abaqus mesh", "G13, G23", "Library material", "Empty cell on the sheet Library materials", "Coupling grip",
                  "Where we read results", "First-ply failure"):
        assert asked in terms, asked
    assert "G23 = E2 / 3" in terms["G13, G23"][1] and "MIL-HDBK-17-3F" in terms["G13, G23"][1]
    assert sheet.protection.sheet and sheet.freeze_panes == "A5"


def test_a_form_of_version_0_1_still_reads(blank, tmp_path):
    path = filled(blank, tmp_path, PUBLIC_FILL)
    book = load_workbook(path)
    record = book[RECORD]
    row = next(r for r in range(1, record.max_row + 1) if record.cell(r, 1).value == "Form version")
    record.cell(row, 2, "0.1")  # the form the team may still hold: same labels, older explanations
    book.save(path)
    form = read_form(path)
    assert form.version == "0.1" and check_form(form).library == "im7-8552"


# --------------------------------------------------------------------------------------------- the public stand-in, round trip

def test_the_public_coupon_filled_in_gives_its_spec(blank, tmp_path):
    main, twin = specs_of(blank, tmp_path, PUBLIC_FILL)
    ours, public = parse_spec(main), parse_spec(PUBLIC_COUPON)
    assert ours.coupon == public.coupon and ours.coupon.designation == DESIGNATION
    assert ours.title.startswith(f"{DESIGNATION}, unnotched tension: ")
    assert ours.geometry == public.geometry and ours.mesh == public.mesh and ours.layup == public.layup
    # the public check names the measured means; the form names the material alone and takes the library's default (ADR-0164)
    assert ours.material.library == public.material.library and ours.material.dataset == library_material(public.material.library).dataset_id
    assert (ours.material.transverse.G13, ours.material.transverse.G23) == (public.material.transverse.G13, public.material.transverse.G23)
    assert ours.grips == public.grips and ours.loading == public.loading and ours.names == public.names and ours.probes == public.probes
    # our defaults, stated on the form's instructions
    assert ours.units == "mm-MPa" and ours.mesh.element_order == 1 and ours.material.transverse.plane_stress and ours.material.transverse.transverse_isotropy
    assert ours.output.fpf_criteria == ["max_stress", "tsai_hill"] and ours.material.f12_star is None
    assert ours.output.calculix.normal == "stiff" and "normal = \"stiff\": on a membrane run the twin keeps the normal straight" in twin  # ADR-0030 amendment 11
    # the CalculiX twin differs only in its grips and its title
    other = parse_spec(twin)
    skip = {"title", "grips", "source_sha256", "source_path"}
    assert other.grips.kind == "nodal" and "nodal grips" in other.title
    assert other.model_dump(exclude=skip) == ours.model_dump(exclude=skip)
    assert "# IM7-UNT-L1, unnotched tension: built from the coupon input form filled.xlsx, filled in by A. Engineer on 2026-10-25." in main


def test_under_a_force_the_twin_says_its_top_grip_moves_as_one(blank, tmp_path):
    """ADR-0030 amendment 7: a coupled grip under a force is rigid, so its twin with nodal grips states the same; a displacement needs no word."""
    main, twin = (parse_spec(text) for text in specs_of(blank, tmp_path, PUBLIC_FILL, control="force", value=10000.0))
    assert main.grips.kind == "coupling" and main.loading.control == "force" and not main.loading.rigid_grip
    assert twin.grips.kind == "nodal" and twin.loading.rigid_grip and twin.loading.value == main.loading.value == 10000.0
    assert "rigid_grip = true  # the top grip's nodes move together" in specs_of(blank, tmp_path, PUBLIC_FILL, control="force", value=10000.0)[1]
    nodal_main, nodal_twin = (parse_spec(text) for text in specs_of(blank, tmp_path, PUBLIC_FILL, grips="nodal", control="force", value=10000.0))
    assert nodal_main.loading.rigid_grip and nodal_twin.loading.rigid_grip  # the form's nodal grip is a gripped tab too
    assert all("rigid_grip" not in text for text in specs_of(blank, tmp_path, PUBLIC_FILL))


def test_the_writer_and_the_parser_agree(blank, tmp_path):
    form = read_form(filled(blank, tmp_path, PUBLIC_FILL))
    values = check_form(form)
    data, comments, header = spec_data(values, designation_for(values, tmp_path / "none"), values.grips, form.path.name)
    rendered = render_toml(data, comments, header)
    skip = {"source_sha256", "source_path"}
    assert parse_spec(rendered).model_dump(exclude=skip) == CouponSpec(**data).model_dump(exclude=skip)
    assert rendered.count("[material.transverse]") == 1 and "abaqus = { field_preselect = true" in rendered


# --------------------------------------------------------------------------------------------- an element size seeds the tab lines

@pytest.mark.parametrize("size, seeds", [(2.0, [28, 69, 28]), (3.0, [19, 46, 19])])
def test_an_element_size_puts_a_node_row_on_each_tab_line(blank, tmp_path, size, seeds):
    main, _ = specs_of(blank, tmp_path, PUBLIC_FILL, element_size=size, mesh_nx=None, mesh_partitions=None, mesh_seeds=None)
    spec = parse_spec(main)
    assert spec.mesh.y_partitions == [56.0, 194.0] and spec.mesh.y_seeds == seeds and spec.mesh.nx == max(1, round(25.0 / size))
    rows = row_coordinates(spec)
    for y in node_lines(spec).values():
        assert any(abs(y - row) <= 1e-9 * 250.0 for row in rows)


def test_the_hole_rows_are_ignored_for_the_other_tests(blank, tmp_path):
    spec = parse_spec(specs_of(blank, tmp_path, PUBLIC_FILL, hole_diameter=6.0)[0])
    assert spec.kind == "unnotched_tension" and spec.geometry.hole_diameter is None and spec.mesh.hole is None


def test_without_tabs_the_mesh_is_uniform(blank, tmp_path):
    main, _ = specs_of(blank, tmp_path, PUBLIC_FILL, tab_length=0.0, region="line", element_size=2.0, mesh_nx=None, mesh_partitions=None, mesh_seeds=None)
    spec = parse_spec(main)
    assert spec.mesh.y_seeds is None and spec.mesh.ny == 125 and spec.grips.region == "line"


# --------------------------------------------------------------------------------------------- refusals name their rows

def own_constants() -> dict:
    lib = library_material("im7-8552")
    s = lib.lamina.strengths
    return dict(library=None, own_name="IM7-8552-Lamina", own_E1=lib.lamina.E1 / 1e6, own_E2=lib.lamina.E2 / 1e6, own_G12=lib.lamina.G12 / 1e6,
                own_nu12=lib.lamina.nu12, own_F1t=s.F1t / 1e6, own_F1c=s.F1c / 1e6, own_F2t=s.F2t / 1e6, own_F2c=s.F2c / 1e6, own_F6=s.F6 / 1e6,
                own_source="the public NCAMP report, typed in by the team", ply_thickness=0.18288)


@pytest.mark.parametrize("changes, message", [
    (dict(length=None), "Length (mm): required"),
    (dict(width="wide"), "Width (mm): a number is needed, not 'wide'"),
    (dict(own_E1=100.0), "Library material and Own material: give one of the two, not both"),
    (dict(library=None), "Library material or Own material: one of the two is needed"),
    ({**own_constants(), "own_F6": None}, "Own material strengths: enter all five, or none; F1t, F1c, F2t, F2c given"),
    (dict(angles=[45, None, -45, 90]), "Ply 3: a blank ply row above it"),
    (dict(mesh_seeds="28, 27"), "rows per segment: 2 counts for 4 partition lines"),
    (dict(element_size=2.0), "Element size and Your Abaqus mesh: give one of the two, not both"),
    (dict(G13=0), "G13 (MPa): must be greater than 0, not 0"),
    (dict(test="open-hole tension"), "Hole diameter (mm): required for open-hole tension"),
    (dict(test="open-hole tension", hole_diameter=6.0, hole_circumferential=30), "mesh.hole.circumferential must be a multiple of 4, at least 8 (form rows: Nodes around the hole)"),
    (dict(value=-1.0), "Value (mm or N): must be greater than 0, not -1"),
    (dict(tab_length=0.0), 'grips.region = "tabs" needs a positive geometry.tab_length (form rows: Grip region, Tab length (mm))'),
    (dict(name_part="1bad"), "Abaqus name: part: '1bad' must start with a letter"),
    (dict(test="bending"), "Test: 'bending' is not one of unnotched tension, unnotched compression, open-hole tension, in-plane shear"),
    (dict(material_code="im7 prepreg"), "Material code: 'IM7 PREPREG' is not capital letters and digits"),
    (dict(date="last Tuesday"), "Date: 'last Tuesday' is not a date"),
    (dict(length=25.0, width=250.0), "Length (mm) and Tab length (mm): the two tabs, 112 mm, must be shorter than the length, 25 mm"),
    # the rows are laid out before the spec's rules are read, so a coupon too short for its strain measurement is refused here (ADR-0046 amendment 9)
    (dict(length=60.0, tab_length=28.0, strain_device="extensometer", strain_length=25.0),
     "Length (mm) and Strain measurement length (mm): the 25 mm extensometer must fit between the tabs, 4 mm apart"),
])
def test_a_refusal_names_its_row(blank, tmp_path, changes, message):
    with pytest.raises(IntakeError, match=re.escape(message)):
        specs_of(blank, tmp_path, PUBLIC_FILL, **changes)


def test_several_problems_are_named_at_once(blank, tmp_path):
    with pytest.raises(IntakeError) as refused:
        specs_of(blank, tmp_path, PUBLIC_FILL, length=None, width="wide", symmetric=None, G23=None)
    text = str(refused.value)
    assert all(part in text for part in ("Length (mm): required", "Width (mm): a number is needed", "Symmetric: required; one of yes, no", "G23 (MPa): required"))


def test_a_file_that_is_not_the_form_is_refused(tmp_path):
    (tmp_path / "notes.xlsx").write_text("not a workbook", encoding="utf-8")
    with pytest.raises(IntakeError, match="not a coupon input form"):
        read_form(tmp_path / "notes.xlsx")
    from openpyxl import Workbook

    book = Workbook()
    book.active.title = INPUT
    book.create_sheet(RECORD)
    book.save(tmp_path / "other.xlsx")
    with pytest.raises(IntakeError, match="no form version"):
        read_form(tmp_path / "other.xlsx")


# --------------------------------------------------------------------------------------------- the open-hole block and own constants

def test_an_open_hole_form_meshes_the_hole(blank, tmp_path):
    main, _ = specs_of(blank, tmp_path, OHT_FILL)
    spec = parse_spec(main)
    assert spec.kind == "open_hole_tension" and spec.mesh.mesher == "gmsh" and spec.mesh.element_size == 2.0 and spec.geometry.hole_diameter == 6.0
    # the form's default rows, raised to those that resolve a hole, with the rings' grading kept (ADR-0030 amendment 10)
    assert spec.mesh.hole.model_dump() == {"circumferential": 64, "radial_layers": 12, "ring_ratio": 2.0, "growth": 1.0954451}
    assert spec.coupon.designation == "IM7-OHT-L1" and "6 mm hole in 36 mm" in spec.title and spec.names is None
    assert set(spec.probes.nodes) == {"centre_top", "hole_side", "gauge"} and set(spec.probes.elements) == {"hole_side", "hole_top", "far"}


def test_own_constants_make_a_spec_without_a_library_record(blank, tmp_path):
    main, _ = specs_of(blank, tmp_path, PUBLIC_FILL, **own_constants())
    spec = parse_spec(main)
    assert spec.material.library is None and spec.material.E1 == pytest.approx(library_material("im7-8552").lamina.E1 / 1e6)
    assert spec.material.F6 is not None and spec.output.fpf_criteria == ["max_stress", "tsai_hill"] and spec.layup.ply_thickness == 0.18288
    assert spec.material.source == "the public NCAMP report, typed in by the team" and spec.names.material == "IM7-8552-Lamina"
    without = parse_spec(specs_of(blank, tmp_path, PUBLIC_FILL, **{**own_constants(), **{k: None for k in ("own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6")}})[0])
    assert without.material.F1t is None and without.output.fpf_criteria == []
    # without the Abaqus names, the deck still names the material as the team named it, with our other names
    unnamed = load_spec_text(specs_of(blank, tmp_path, PUBLIC_FILL, **own_constants(), **{k: None for k in ("name_part", "name_instance", "name_material",
                                                                                                         "name_layup", "name_section")})[0])
    assert unnamed.names.material == "IM7-8552-Lamina" and unnamed.names.part == "Coupon"
    material = spec_material(unnamed)
    assert material.rights == "user-supplied" and material.name == "IM7-8552-Lamina"
    heading = write_abaqus(build_model(unnamed))
    assert "the team's own constants: the public NCAMP report, typed in by the team; rights class user-supplied" in heading
    assert dict(coupon_card(unnamed))["Material"] == "IM7-8552-Lamina (the team's own constants; source: the public NCAMP report, typed in by the team)"


# --------------------------------------------------------------------------------------------- the coupon's name

def seeded_root(blank: Path, folder: Path) -> Path:
    root = folder / "root"
    main, _ = specs_of(blank, folder / "seed", PUBLIC_FILL)
    (root / DESIGNATION / "ours").mkdir(parents=True)
    (root / DESIGNATION / "ours" / f"{DESIGNATION}.toml").write_text(main, encoding="utf-8", newline="\n")
    return root


def test_a_code_is_reused_proposed_or_refused_by_what_the_machine_already_has(blank, tmp_path):
    root = seeded_root(blank, tmp_path)
    name = lambda **changes: parse_spec(specs_of(blank, tmp_path / "a", PUBLIC_FILL, root, **changes)[0]).coupon.designation  # noqa: E731
    assert name(material_code=None, layup_code=None) == "IM7-UNT-L1"  # the same material and stacking sequence: both codes reused
    assert name(material_code=None, layup_code=None, angles=[0, 90]) == "IM7-UNT-L2"  # a new stacking sequence: the next free code
    assert name(material_code=None, layup_code=None, angles=[0, 90], test="unnotched compression", value=0.1) == "IM7-UNC-L2"
    assert name(material_code=None, library="as4-8552", ply_thickness=0.18) == "AS48552-UNT-L1"  # a new library material names itself from its id
    assert name(material_code=None, **own_constants()) == "M1-UNT-L1"  # own constants are numbered
    with pytest.raises(IntakeError, match="Material code: IM7 already names another material on this machine"):
        name(material_code="IM7", library="as4-8552", ply_thickness=0.18)
    with pytest.raises(IntakeError, match="Material code: this material already has the code IM7; use it"):
        name(material_code="HEXCEL")
    with pytest.raises(IntakeError, match="Layup code: L1 already names another stacking sequence"):
        name(layup_code="L1", angles=[0, 90])
    with pytest.raises(IntakeError, match="Layup code: this stacking sequence already has the code L1; use it"):
        name(layup_code="L3")


def test_twenty_ply_rows_take_a_40_ply_stack_and_a_0_9_form_of_sixteen_still_reads(blank, tmp_path):
    """Form 0.10 holds 20 ply rows: 40 plies mirrored (ADR-0046 amendment 11). A 0.9 form has sixteen and reads as it is, its four
    new rows blank; the current version without them is refused by name."""
    half = [45, -45, 0, 0, 0, 0, 45, -45, 90, 90, 45, -45, 0, 0, 0, 0, 45, -45, 0, 0]  # a published 40-ply wing skin's half
    spec = parse_spec(specs_of(blank, tmp_path / "forty", PUBLIC_FILL, layup_code=None, angles=half)[0])
    assert len(half) == PLIES == 20 and len(spec.layup.angles) == 20 and spec.layup.symmetric
    path = filled(blank, tmp_path / "old", PUBLIC_FILL)
    book = load_workbook(path)
    sheet, record = book[INPUT], book[RECORD]
    for r in range(1, sheet.max_row + 1):  # a 0.9 form has no rows past Ply 16
        if sheet.cell(r, 1).value in {FIELDS[f"ply_{i}"].label for i in range(17, PLIES + 1)}:
            sheet.cell(r, 1).value = None
    row = next(r for r in range(1, record.max_row + 1) if record.cell(r, 1).value == "Form version")
    record.cell(row, 2, "0.9")
    book.save(path)
    assert parse_spec(build_specs(check_form(read_form(path)), designation_for(check_form(read_form(path)), tmp_path / "none"),
                                  "filled.xlsx")[0]).layup.angles == [45, 0, -45, 90]
    record.cell(row, 2, FORM_VERSION)
    book.save(path)
    with pytest.raises(IntakeError, match="rows missing from the form: Ply 17"):
        read_form(path)


def test_own_constants_typed_past_nine_figures_are_the_same_material_when_typed_again(blank, tmp_path):
    """The spec keeps a typed number to nine significant figures (`toml_value`). Constants typed to more figures, converted from psi
    say, are the same material when they are typed again: their code is kept, or found when none is given, never refused as another
    material's (found by a benchmark on 2026-12-04, where a coupon's finer mesh was refused under its own code)."""
    many = dict(own_constants(), own_E1=129345.64681983845, own_E2=10824.768950274327, own_G12=5653.700980398055, own_nu12=0.3123456789)
    root = tmp_path / "root"
    main, _ = specs_of(blank, tmp_path / "seed", PUBLIC_FILL, material_code="X29", **many)
    seeded = parse_spec(main).coupon.designation
    (root / seeded / "ours").mkdir(parents=True)
    (root / seeded / "ours" / f"{seeded}.toml").write_text(main, encoding="utf-8", newline="\n")
    name = lambda **changes: parse_spec(specs_of(blank, tmp_path / "a", PUBLIC_FILL, root, **changes)[0]).coupon.designation  # noqa: E731
    assert name(material_code="X29", **many) == seeded == "X29-UNT-L1"
    assert name(material_code=None, **many) == seeded
    with pytest.raises(IntakeError, match="Material code: X29 already names another material on this machine"):
        name(material_code="X29", **dict(many, own_E1=129345.7))  # a tenth of a megapascal apart is another material


# --------------------------------------------------------------------------------------------- filing a form

def test_a_filled_form_is_filed_and_its_coupon_started(blank, tmp_path):
    root = tmp_path / "root"
    form = filled(blank, tmp_path, PUBLIC_FILL)
    intake = convert(form, root=root, day="2026-10-25")
    folder = root / DESIGNATION
    assert intake.folder == folder and sorted(p.relative_to(folder).as_posix() for p in intake.written) == [
        "README.md", f"ours/{DESIGNATION}-nodal.toml", f"ours/{DESIGNATION}.toml", "team/2026-10-25/README.md", "team/2026-10-25/filled.xlsx"]
    assert (folder / "team/2026-10-25/filled.xlsx").read_bytes() == form.read_bytes()
    readme = (folder / "team/2026-10-25/README.md").read_text(encoding="utf-8")
    assert "filled.xlsx" in readme and "A. Engineer on 2026-10-25" in readme and "library record im7-8552" in readme and "rights class open-publisher" in readme
    case = read_case(folder)  # the skeleton is a case page the tools read
    assert case.status == "in progress" and case.attempts == 1 and case.accepted == "01" and case.category == "team test"
    page = (folder / "README.md").read_text(encoding="utf-8")
    assert page.startswith(f"# {DESIGNATION}, unnotched tension (`{DESIGNATION}`)\n") and "<!-- generated: result -->" in page and "## Rebuild" in page
    assert "250 mm long, 25 mm wide, 56 mm tabs at each end; layup [45/0/-45/90]s; material IM7 / 8552" in page
    assert intake.commands[0] == f"uv run python tools/regenerate_decks.py {DESIGNATION} {DESIGNATION}-nodal --ccx" and intake.commands[0] in page
    assert load_spec(folder / "ours" / f"{DESIGNATION}.toml").coupon.designation == DESIGNATION
    # a second reading refuses to overwrite the specs unless asked; then it rewrites the two specs and nothing else
    with pytest.raises(IntakeError, match="already exist"):
        convert(form, root=root, day="2026-10-26")
    (folder / "README.md").write_text(page + "\nHand-written.\n", encoding="utf-8")
    again = convert(form, root=root, day="2026-10-26", replace=True)  # the two specs and the input they came from; no README, no page
    assert sorted(p.relative_to(folder).as_posix() for p in again.written) == [f"ours/{DESIGNATION}-nodal.toml", f"ours/{DESIGNATION}.toml",
                                                                                "team/2026-10-26/filled.xlsx"]
    assert "Hand-written." in (folder / "README.md").read_text(encoding="utf-8") and not (folder / "team/2026-10-26/README.md").exists()
    # a dry run writes nothing
    dry = convert(form, root=tmp_path / "dry", day="2026-10-25", dry_run=True)
    assert dry.written == () and not (tmp_path / "dry").exists() and dry.main == intake.main and dry.twin == intake.twin


def test_a_form_already_in_the_team_folder_is_not_copied_onto_itself(blank, tmp_path):
    root = tmp_path / "root"
    received = root / DESIGNATION / "team" / "2026-10-25"
    received.mkdir(parents=True)
    form = fill_form(blank, PUBLIC_FILL, received / "coupon-input-form.xlsx")
    intake = convert(form, root=root, day="2026-10-25")
    assert form.read_bytes() and sorted(p.name for p in intake.written) == [f"{DESIGNATION}-nodal.toml", f"{DESIGNATION}.toml", "README.md", "README.md"]


def test_the_deck_tool_skips_the_calculix_deck_of_a_coupling_spec():
    """`regenerate_decks.py <coupon> <coupon>-nodal --ccx`, the documented step, must not stop at the coupling spec. The tool is run
    in-process with a writer that writes nothing, so the committed decks stay as they are."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("regenerate_decks", paths.FEA / "tools" / "regenerate_decks.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    written = []
    lines = tool.regenerate(paths.spec_path("unnotched-im7-8552-coupling"), ccx=True, writer=lambda path, text: written.append(path) or "unchanged")
    assert [line.split()[0] for line in lines] == ["unchanged", "skipped"] and "coupled reference node" in lines[1]
    assert [p.name for p in written] == ["unnotched-im7-8552-coupling-abaqus.inp"]


# --------------------------------------------------------------------------------------------- the units a coupon is stated in (ADR-0061)

INCH_MM = 25.4
PSI_PA = 6894.757293168


def in_inches(values: dict) -> dict:
    """The public fill restated in in-psi: every length in inches, every modulus in psi, the Units row set."""
    psi = lambda mpa: mpa * 1e6 / PSI_PA  # noqa: E731
    changed = {**values, "units": "in-psi", "length": values["length"] / INCH_MM, "width": values["width"] / INCH_MM, "tab_length": values["tab_length"] / INCH_MM,
               "G13": psi(values["G13"]), "G23": psi(values["G23"]), "value": values["value"] / INCH_MM}
    if values.get("mesh_partitions"):
        changed["mesh_partitions"] = ", ".join(f"{float(p) / INCH_MM:.12g}" for p in values["mesh_partitions"].split(","))
    if values.get("element_size") is not None:
        changed["element_size"] = values["element_size"] / INCH_MM
    if values.get("hole_diameter") is not None:
        changed["hole_diameter"] = values["hole_diameter"] / INCH_MM
    return changed


def test_the_units_row_defaults_to_mm_mpa_and_is_read_whatever_its_case(blank, tmp_path):
    form = read_form(filled(blank, tmp_path, PUBLIC_FILL))
    assert form.units == "mm-MPa" and check_form(form).units == "mm-MPa" and form.label("length") == "Length (mm)"
    form = read_form(filled(blank, tmp_path / "upper", PUBLIC_FILL, units="IN-PSI"))
    assert form.units == "in-psi" and check_form(form).units == "in-psi"
    assert form.label("length") == "Length (in)" and form.label("own_E1") == "Own material: E1 (psi)" and form.label("value") == "Value (in or lbf)"
    assert FIELDS["units"].words == ("mm-MPa", "m-Pa", "in-psi", "in-ksi") and FIELDS["units"].default == "mm-MPa"
    with pytest.raises(IntakeError, match="Units: 'SI' is not one of mm-MPa, m-Pa, in-psi, in-ksi"):
        check_form(read_form(filled(blank, tmp_path / "bad", PUBLIC_FILL, units="SI")))


def test_a_coupon_stated_in_inches_is_the_same_coupon_in_si(blank, tmp_path):
    main_mm, _ = specs_of(blank, tmp_path / "mm", PUBLIC_FILL)
    main_in, twin_in = specs_of(blank, tmp_path / "in", in_inches(PUBLIC_FILL))
    spec_in = parse_spec(main_in)
    assert spec_in.units == "in-psi" and spec_in.geometry.length == pytest.approx(250.0 / INCH_MM) and spec_in.material.transverse.G13 == pytest.approx(4688.43e6 / PSI_PA)
    assert "in tabs" in spec_in.title and "0.0393701 in pull" in spec_in.title and "mm" not in spec_in.title
    assert main_in.splitlines()[-1] != "" and "Units in-psi; the decks are written in mm-MPa" in main_in
    si_mm, si_in = load_spec_text(main_mm), load_spec_text(main_in)
    for field in ("length", "width", "tab_length"):
        assert getattr(si_in.geometry, field) == pytest.approx(getattr(si_mm.geometry, field))
    assert si_in.mesh.y_partitions == pytest.approx(si_mm.mesh.y_partitions) and si_in.mesh.y_seeds == si_mm.mesh.y_seeds
    assert si_in.material.transverse.G13 == pytest.approx(si_mm.material.transverse.G13) and si_in.loading.value == pytest.approx(si_mm.loading.value)
    assert si_in.probes.elements["near_grip"][1] == pytest.approx(si_mm.probes.elements["near_grip"][1])  # the fixed 1 mm offset past the tab
    # the deck is written in mm-MPa whatever the coupon is stated in, and says so
    deck_in, deck_mm = write_abaqus(build_model(si_in)), write_abaqus(build_model(si_mm))
    assert "** units of this deck: mm-MPa (the coupon is stated in in-psi)" in deck_in and "** units of this deck: mm-MPa\n" in deck_mm
    nodes = lambda text: [line for line in text.splitlines()[text.splitlines().index("*Node") + 1:][:3]]  # noqa: E731
    for line_in, line_mm in zip(nodes(deck_in), nodes(deck_mm)):
        assert [float(v) for v in line_in.split(",")] == pytest.approx([float(v) for v in line_mm.split(",")], rel=1e-8, abs=1e-8)
    # the card and the words a reader sees are in inches
    card = dict(coupon_card(si_in))
    assert card["Size"].startswith("9.84252 in long, 0.984252 in wide, 2.20472 in tabs")


def test_own_constants_in_psi_mean_the_same_material(blank, tmp_path):
    own = own_constants()
    psi = lambda mpa: mpa * 1e6 / PSI_PA  # noqa: E731
    own_in = {**in_inches({**PUBLIC_FILL, **own}), **{key: psi(own[key]) for key in ("own_E1", "own_E2", "own_G12", "own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6")},
              "ply_thickness": own["ply_thickness"] / INCH_MM}
    main_in, _ = specs_of(blank, tmp_path / "in", own_in)
    main_mm, _ = specs_of(blank, tmp_path / "mm", {**PUBLIC_FILL, **own})
    si_in, si_mm = load_spec_text(main_in), load_spec_text(main_mm)
    assert si_in.material.E1 == pytest.approx(si_mm.material.E1) and si_in.material.F6 == pytest.approx(si_mm.material.F6)
    assert si_in.layup.ply_thickness == pytest.approx(si_mm.layup.ply_thickness)
    form = read_form(filled(blank, tmp_path / "form", own_in))
    checked = check_form(form)
    assert designation_for(checked, tmp_path / "none").material_code == "IM7"  # the same material gets the same meaning, so no clash with the mm statement


def test_a_refusal_names_the_rows_in_the_stated_units(blank, tmp_path):
    with pytest.raises(IntakeError) as caught:
        check_form(read_form(filled(blank, tmp_path, in_inches(PUBLIC_FILL), length=None, G23="soft", test="open-hole tension")))
    text = str(caught.value)
    assert "Length (in): required" in text and "G23 (psi): a number is needed" in text and "Hole diameter (in): required for open-hole tension" in text
    with pytest.raises(IntakeError, match=r"Length \(in\) and Tab length \(in\): the two tabs, 4.40945 in, must be shorter than the length, 0.984252 in"):
        check_form(read_form(filled(blank, tmp_path / "short", in_inches(PUBLIC_FILL), length=25.0 / INCH_MM, width=250.0 / INCH_MM)))


def test_the_default_element_size_follows_the_stated_units(blank, tmp_path):
    from anisotropy_fea.intake import element_size_default

    assert element_size_default("mm-MPa") == 2.0 and element_size_default("in-psi") == pytest.approx(2.0 / INCH_MM) and element_size_default("m-Pa") == pytest.approx(0.002)
    main_in, _ = specs_of(blank, tmp_path, in_inches(OHT_FILL))  # the open-hole mesh takes its element size from the row, in inches
    spec = parse_spec(main_in)
    assert spec.mesh.element_size == pytest.approx(2.0 / INCH_MM) and spec.probes.elements["hole_side"][0] == pytest.approx((36.0 / 2 + 3.0 + 0.2) / INCH_MM)
