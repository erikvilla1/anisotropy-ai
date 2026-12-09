"""The coupon document and its package folder, docs/models/coupon.py (ADR-0041, ADR-0043), built in a temporary folder: the public
stand-in as a coupon the team has not built, and a fixture coupon with a team comparison. The coupon models themselves are local
(ADR-0042): the command line is run on one when this machine has it."""

import dataclasses
import json
import importlib.util
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from openpyxl import load_workbook

from public_coupon import DESIGNATION, PUBLIC_COUPON
from test_equivalence import FIXTURE_SPEC, GRIPS_FIXTURE
from test_side_by_side import kernel_reports

from anisotropy_fea import paths  # where the files live (ADR-0036)
from anisotropy_fea.audit import COVER, DIGEST, RUBRIC_COLUMNS, RUBRIC_SHEET, Row, results_digest, verdict_of
from anisotropy_fea.audit import RECORD as RECORD_SHEET  # the form's Record sheet; RECORD below is the CalculiX record
from anisotropy_fea.compare import load_record
from anisotropy_fea.femodel import build_model
from anisotropy_fea.spec import load_spec
from anisotropy_fea.write_abaqus import write_abaqus

ROOT = Path(__file__).parents[2]
COUPON = ROOT / "docs/models/coupon.py"
TEAM = ROOT / "docs/models/team.py"
RECORD = ROOT / "fea/checks/unnotched-im7-8552/records/unnotched-im7-8552-nodal-calculix.toml"
CARD = """[coupon]
designation = "IM7-UNT-L9"
standard = "none"
size_from = "the grips fixture"
team_model = "the grips fixture deck"
test_data = "none"
"""
LIBRARY_SPEC = FIXTURE_SPEC.replace("E1 = 162095.74\nE2 = 8963.18\nG12 = 4688.43\nnu12 = 0.316\nF1t = 2558.51\nF1c = 1731.48\nF2t = 64.05\nF2c = 285.72\nF6 = 91.15\n",
                                    'library = "im7-8552"\ndataset = "ncamp-im7-8552-2019-rtd-measured-v1"\n')
NAMED_SPEC = LIBRARY_SPEC.replace('title = "The grips fixture as a spec"', 'title = "IM7-UNT-L9, unnotched tension: the grips fixture as a spec"', 1) \
    .replace("[geometry]", CARD + "[geometry]", 1)
CHAPTERS = ("The problem", "The physics: how our engine solves it", "Building the part in our engine", "Building the part in Abaqus/CAE",
            "Results from our engine", "Verification against other solvers", "What this shows and what it does not", "The audit")
def today() -> str:
    """The UTC day the package folder carries (its README, cover and audit form print it). Read when a test asserts, not when the module
    loads: a run that crosses midnight UTC built its folders on the new day and failed against the day it started (2026-12-09)."""
    return datetime.now(timezone.utc).date().isoformat()


@pytest.fixture(scope="module")
def coupon():
    spec = importlib.util.spec_from_file_location("anisotropy_models_coupon", COUPON)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_librarys_superscript_units_are_typeset(coupon):
    """Latin Modern has no glyphs for ⁻ or ⁶, so an AS4/3501 coupon's PDF printed its expansion coefficients in 10/°C."""
    before = set(coupon.manual.UNMAPPED)
    assert coupon.manual.escape("alpha1 = -0.9 10⁻⁶/°C & 2 mm²") == r"alpha1 = -0.9 10$^{-6}$/°C \& 2 mm²"
    assert not {"⁻", "⁶"} & (coupon.manual.UNMAPPED - before)


def team_sources(coupon, tmp: Path, spec_text: str = NAMED_SPEC):
    """A fixture coupon `grips` with a team comparison: the team's 2 by 8 deck and kernel-made field reports, our spec, and a
    committed CalculiX record standing in for the twin's."""
    (tmp / "team").mkdir(exist_ok=True)
    (tmp / "ours").mkdir(exist_ok=True)
    deck = tmp / "team" / GRIPS_FIXTURE.name
    deck.write_bytes(GRIPS_FIXTURE.read_bytes())
    reports = kernel_reports(GRIPS_FIXTURE, tmp / "team")
    spec = tmp / "ours" / "grips-coupon.toml"
    spec.write_text(spec_text, encoding="utf-8")
    manifest = tmp / "team-comparison.toml"
    manifest.write_text("\n".join([
        'name = "grips"', 'units = "mm-MPa"', "node_tolerance = 1e-5", "agreement = 0.01", "edge_band = 10.0", "map_layer = 10",
        "[locations]", '"centre" = [6.25, 56.25]',  # an element centroid of the 25 by 100 mm fixture
        "[team]", f'deck = "team/{deck.name}"', 'solver = "a fixture"', 'run_by = "the test"', 'run_date = "2026-10-20"',
        "reports = [" + ", ".join(f'"team/{p.name}"' for p in reports) + "]",
        "[ours]", 'spec = "ours/grips-coupon.toml"', f'calculix_record = "{RECORD.as_posix()}"',
    ]) + "\n", encoding="utf-8")
    twin = (RECORD.parent / load_record(RECORD)["spec"]).resolve()
    return coupon.Sources(coupon="grips", spec=spec, twin=twin, record=RECORD, manifest=manifest, documents=tmp / paths.DOCUMENTS,
                          team_files=tmp / paths.TEAM_FILES, latex=tmp / paths.OURS / paths.LATEX)


def files_in(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


def public_sources(coupon, tmp: Path, spec_text: str = PUBLIC_COUPON):
    """The public stand-in as a coupon the team has not built: its spec with its deck in decks/, as in a coupon's folder, and the
    IM7/8552 check's CalculiX record for its twin."""
    spec = tmp / f"{DESIGNATION}.toml"
    spec.write_text(spec_text, encoding="utf-8")
    paths.deck_path(spec, "abaqus").parent.mkdir()
    paths.deck_path(spec, "abaqus").write_text(write_abaqus(build_model(load_spec(spec))), encoding="utf-8", newline="\n")
    twin = (RECORD.parent / load_record(RECORD)["spec"]).resolve()
    return coupon.Sources(coupon=DESIGNATION, spec=spec, twin=twin, record=RECORD, manifest=None, documents=tmp / DESIGNATION / paths.DOCUMENTS,
                          team_files=tmp / DESIGNATION / paths.TEAM_FILES, latex=tmp / DESIGNATION / paths.OURS / paths.LATEX)


OWN_PUBLIC = (PUBLIC_COUPON.replace('library = "im7-8552"\ndataset = "ncamp-im7-8552-2019-rtd-measured-v1"\n',
                                     'E1 = 162095.74\nE2 = 8963.18\nG12 = 4688.43\nnu12 = 0.316\nF1t = 2558.51\nF1c = 1731.48\nF2t = 64.05\n'
                                     'F2c = 285.72\nF6 = 91.15\nsource = "the NCAMP report, typed in by the team"\n')
              .replace('ply_thickness = "library"', "ply_thickness = 0.18288"))
OWN_FIXTURE = NAMED_SPEC.replace('library = "im7-8552"\ndataset = "ncamp-im7-8552-2019-rtd-measured-v1"\n',
                                 "E1 = 162095.74\nE2 = 8963.18\nG12 = 4688.43\nnu12 = 0.316\nF1t = 2558.51\nF1c = 1731.48\nF2t = 64.05\nF2c = 285.72\n"
                                 'F6 = 91.15\nsource = "the fixture\'s own constants"\n')


D3039_PUBLIC = (PUBLIC_COUPON.replace('standard = "none"', 'standard = "ASTM D3039/D3039M-17"')
                .replace("[geometry]", '[test_method]\nid = "astm-d3039"\n\n[geometry]', 1)
                .replace("nodes = { centre = [12.5, 125.0] }", "nodes = { centre = [12.5, 125.0], extensometer_bottom = [12.5, 110.0], extensometer_top = [12.5, 140.0] }")
                .replace("[output]", '[strain]\ndevice = "extensometer"\ngauge_length = 30.0\n\n[output]', 1))


def test_a_coupon_under_a_test_standard_gets_its_test_method_section(coupon, tmp_path):
    """ADR-0072: the specimen judged clause by clause, the laboratory's clauses listed, and the quantities the standard reduces a test to at
    three significant figures, the first-ply-failure stress named apart from the ultimate strength; one sentence on the cover."""
    tex_path, _ = coupon.build_document(public_sources(coupon, tmp_path, D3039_PUBLIC), pdf=False, theory=False)
    tex = tex_path.read_text(encoding="utf-8")
    assert r"\section{The test method: ASTM D3039/D3039M-17}\label{sec:test-method}" in tex
    section = tex.split(r"\label{sec:test-method}")[1].split(r"\chapter{")[0]
    assert "4 of 4 requirements a model can meet are met" in section and "Table 2" in section and "not followed" in section
    assert r"\item §8.1".replace("§", r"\S{}") in section and "Chord modulus, 1000 to 3000 microstrain" in section
    assert "Laminate modulus along the pull" in section and "Poisson's ratio" in section and "mm²" in section
    assert "not the ultimate strength the standard takes at the maximum force of a test" in section and "conforms" not in section
    assert r"\textbf{Test method.} Checked against ASTM D3039/D3039M-17" in tex
    (tmp_path / "plain").mkdir()
    plain = coupon.build_document(public_sources(coupon, tmp_path / "plain"), pdf=False, theory=False)[0].read_text(encoding="utf-8")
    assert "sec:test-method" not in plain and "Test method." not in plain


def test_the_teams_own_constants_make_a_document_and_a_package_without_a_library_record(coupon, tmp_path):
    """A coupon from an input form with the team's own constants (ADR-0046): the material section, the deck heading, the package's
    material file and the audit's material row all say where the values come from; no library citation anywhere."""
    assert "library" not in OWN_PUBLIC.split("[material]")[1].split("[material.transverse]")[0]
    tex_path, package = coupon.build_document(public_sources(coupon, tmp_path, OWN_PUBLIC), pdf=False, theory=False)
    tex = tex_path.read_text(encoding="utf-8")
    assert r"\section{The material, as given by the team}\label{sec:material}" in tex and "the NCAMP report, typed in by the team" in tex
    assert "Rights class user-supplied" in tex and "under the name" in tex and "With the strengths the team gave the engine finds the first ply to fail" in tex
    material = (package / "3-material" / "IM7-8552-Lamina.csv").read_text(encoding="utf-8-sig").splitlines()
    assert material[:3] == ["material,IM7-8552-Lamina,the team's own constants", "source,\"the NCAMP report, typed in by the team\"",
                            "rights class,user-supplied,the team's values: kept with this coupon and never published"]
    assert "E1,162095.74,MPa,as given by the team" in material and "F6,91.15,MPa,as given by the team" in material and "G23,3000,MPa,as given by the team" in material
    assert not (package / "3-material" / "im7-8552.csv").exists()
    deck = (package / "2-our-model" / "abaqus" / f"{DESIGNATION}-abaqus.inp").read_text(encoding="utf-8")
    assert "the team's own constants: the NCAMP report, typed in by the team; rights class user-supplied" in deck
    form = load_workbook(package / f"{package.name}-audit.xlsx")["Rubric"]
    rows = {form.cell(r, 1).value: r for r in range(2, form.max_row + 1) if form.cell(r, 1).value}
    assert form.cell(rows["B6"], RUBRIC_COLUMNS.index("Ours") + 1).value.startswith("Material: the team's own constants: the NCAMP report")
    readme = (package / "README.txt").read_text(encoding="utf-8")
    assert "3-material/IM7-8552-Lamina.csv" in readme and "the team's own constants as given on the coupon input form" in readme


def test_a_coupon_stated_in_inches_is_read_in_inches_and_its_decks_stay_in_millimetres(coupon, tmp_path):
    """A coupon stated in in-psi (ADR-0061): the document's problem and results read in inches, psi and pounds; the decks, the deck
    chapters, the audit and the package's files stay in mm, MPa and N, and the document and the README say so."""
    from anisotropy_fea.intake import build_specs, check_form, designation_for, read_values, values_of_spec
    from anisotropy_fea.spec import parse_spec
    from test_values_input import plane_stress, values_file

    public = plane_stress(parse_spec(PUBLIC_COUPON))
    values = values_of_spec(public.model_copy(update={"units": "in-psi"}))
    values.update(filled_by="A. Engineer", date="2026-11-06")
    form = read_values(values_file(tmp_path / "form", values))
    checked = check_form(form)
    assert checked.units == "in-psi"
    main, _ = build_specs(checked, designation_for(checked, tmp_path / "none"), form.path.name)
    assert 'units = "in-psi"' in main
    tex_path, package = coupon.build_document(public_sources(coupon, tmp_path, main), pdf=False, theory=False)
    tex = tex_path.read_text(encoding="utf-8")
    assert "lengths are in in, stresses in psi, forces in lbf" in tex
    assert "The coupon is stated in in, psi and lbf, and this document reads it so" in tex and "is in mm, MPa and N, so the decks" in tex
    deck = (package / "2-our-model" / "abaqus" / f"{DESIGNATION}-abaqus.inp").read_text(encoding="utf-8")
    assert "units of this deck: mm-MPa (the coupon is stated in in-psi)" in deck
    readme = (package / "README.txt").read_text(encoding="utf-8")
    assert "Numbers in the files are in mm, MPa and N; the PDF states the coupon in in, psi and lbf, as the team did." in readme


def test_the_teams_own_constants_are_set_beside_their_deck_in_the_team_comparison(coupon, tmp_path):
    src = team_sources(coupon, tmp_path, OWN_FIXTURE)
    tex_path, package = coupon.build_document(src, pdf=False, theory=False, write_summary=False)
    tex = tex_path.read_text(encoding="utf-8")
    assert "The team gave this material's constants on the coupon input form" in tex and "the fixture's own constants" in tex
    material = tex.split(r"\label{sec:material}")[1].split(r"\section")[0]
    assert material.count(r"\textcolor{passgreen}{same}") >= 4 and r"\textbf{differs}" not in material  # the deck types the same constants
    assert (package / "3-material" / "EXPLICIT.csv").is_file()  # the fixture names no material, so the deck's name is ours
    block = coupon.team.title_block(coupon.team.Comparison(src.manifest))  # the team comparison's own title block names the source too
    assert "Material source & the team" in block and "own constants: the fixture" in block


def test_a_coupon_the_team_has_not_built_gets_its_chapters_and_one_package(coupon, tmp_path):
    tex_path, package = coupon.build_document(public_sources(coupon, tmp_path), pdf=False, theory=False)
    documents = tmp_path / DESIGNATION / "documents"
    tex = tex_path.read_text(encoding="utf-8")
    assert all(rf"\chapter{{{title}}}" in tex for title in CHAPTERS)
    assert "The team has not built this coupon yet" in tex and r"\label{sec:results}" not in tex  # no team side by side
    assert package == documents / f"{today()}_{DESIGNATION}"
    assert sorted(p.name for p in documents.iterdir()) == [package.name]  # the packages only: no zip, no loose PDF
    assert sorted(p.name for p in (tmp_path / DESIGNATION / paths.OURS / paths.LATEX).iterdir()) == [f"{DESIGNATION}.tex", "figures"]  # the source is ours
    names = files_in(package)
    for name in ("README.txt", f"{package.name}-audit.xlsx", f"2-our-model/abaqus/{DESIGNATION}-abaqus.inp", "2-our-model/calculix/unnotched-im7-8552-nodal-ccx.inp",
                 "2-our-model/calculix/unnotched-im7-8552-nodal-abaqus.inp",  # the twin our engine compared with CalculiX
                 "3-material/im7-8552.csv", "4-results/ours-all-plies.csv"):
        assert name in names, name
    assert not any(name.startswith("2-our-model/spec") or name.endswith(".toml") for name in names)  # our specs stay with us (ADR-0112)
    # what the team reads: numbered figures the text refers to, no decision-record numbers, the hand check where the record compares
    prose = coupon.VERBATIM.sub("", tex)
    assert "ADR-" not in prose and "engine theory, Section" not in prose and r"Sections~\ref{sec:engine-3} and~\ref{sec:engine-4}" in prose
    assert all(rf"\label{{sec:engine-{n}}}" in tex for n in "12345")  # each pointer lands on a step of the hand calculation
    for label in ("fig:model", "fig:solution", "fig:differences"):
        assert rf"\label{{{label}}}" in tex, label
    assert r"Figure~\ref{fig:solution}" in tex and r"Figure~\ref{fig:differences}" in tex
    assert "The kernel's values are read at element" in tex and "the centre probe" in tex
    # the page's two tables, printed from the same engine summary (ADR-0066): the validation set with a column per source, the peaks apart
    assert r"\section{The validation table}\label{sec:validation}" in tex and r"\textbf{Laminate theory}" in tex
    validation = tex[tex.index(r"\label{sec:validation}"):tex.index(r"\label{sec:peaks}")]
    assert r"Ply 2 (0°) $\sigma_1$ & MPa & 1180.8 & 1180.8 & " in validation  # laminate theory and the kernel agree to the digit at the centre
    header = next(line for line in validation.splitlines() if line.startswith(r"\textbf{Quantity}"))
    assert "Abaqus" not in header and header.count("&") == 4  # no team fields for the public coupon: no Abaqus column (the founder, 2026-11-08)
    assert all(line.count("&") == 4 for line in validation.splitlines() if line.startswith("Ply "))
    assert not re.search(r"10\^\{-(1[2-9]|[2-9]\d)\}", validation)  # the noise beside a triple's real values prints as 0, not as 4 x 10^-15
    assert coupon.settled([479.2, -0.2514, 4.078e-15]) == [479.2, -0.2514, 0.0] and coupon.settled([-0.001127, 0.003641, 5.883e-7])[2] == 5.883e-7
    # the mesh convergence study (ADR-0068), computed while the document is built: a column per mesh, a last step per row, the words
    convergence = tex[tex.index(r"\label{sec:convergence}"):tex.index(r"\section{CalculiX: every group of compared numbers}")]
    assert r"1$\times$: " in convergence and ", settled" in convergence and ", still moving" in convergence and "numbers a finer mesh confirms" in convergence
    assert "still moved by more than 1" in convergence and ", and the" not in convergence  # the moving quantities read as one list
    assert coupon.percent_change(-0.00023590981) == r"$-$0.024\,\%" and coupon.percent_change(0.11390684) == r"+11.4\,\%" and coupon.percent_change(None) == "--"
    assert r"\section{Stress concentration at the clamped edge: not a validation value}\label{sec:peaks}" in tex
    assert "touches a grip" in tex and "Von Mises is not a laminate quantity" in tex
    assert r"\evidence{MANUAL" not in tex  # the guide for the team is Abaqus/CAE only: no PrePoMax tags, not even in the legend
    assert "The full CalculiX comparison table" not in tex  # every group of 69 values is printed in Chapter 6 already
    assert r"of the larger of its CalculiX value and 2\% of its group's largest value" in tex  # the floor rule, said as the record applies it
    assert "Attempt:" in (package / "README.txt").read_text(encoding="utf-8")
    assert not any(name.endswith(".frd") for name in names) and not any(name.startswith("1-team-model") for name in names)  # one layout, no team deck
    readme = (package / "README.txt").read_text(encoding="utf-8").splitlines()
    assert readme[0] == "Anisotropy package" and readme[1].startswith(f"{DESIGNATION}, unnotched tension")
    assert any(line.startswith(f"{package.name}-audit.xlsx ") for line in readme) and "There is no 1-team-model folder" in "\n".join(readme)
    plies = (package / "4-results/ours-all-plies.csv").read_text(encoding="utf-8").splitlines()
    assert plies[0].startswith("team element,our element,x (mm),y (mm),ply (1 = bottom),angle (deg),S11 (MPa)") and plies[1].startswith(",")  # no team numbers


NOT_RUN = "it was stopped before it finished, most likely because this model needs more memory than its machine has"


def test_a_coupon_whose_second_solver_did_not_finish_gets_its_document_with_that_check_open(coupon, tmp_path):
    """ADR-0064 amendment 4: CalculiX failing leaves the result standing, and the package is written all the same, without a record: the
    cover and Chapter 6 say the check is open and why, the mesh study and the deck to run it stay, and nothing points at what is left out."""
    src = dataclasses.replace(public_sources(coupon, tmp_path), record=None, not_run=NOT_RUN)
    tex_path, package = coupon.build_document(src, pdf=False, theory=False)
    tex = tex_path.read_text(encoding="utf-8")
    assert all(rf"\chapter{{{title}}}" in tex for title in CHAPTERS)
    assert rf"\textbf{{Not checked by a second solver.}} CalculiX did not finish on this attempt: {NOT_RUN}." in tex
    assert "Verified against CalculiX" not in tex and "Not compared with a second solver on this attempt" in tex
    chapter6 = tex[tex.index(r"\chapter{Verification against other solvers}"):tex.index(r"\chapter{What this shows and what it does not}")]
    assert "not run on this attempt" in chapter6 and r"\label{sec:convergence}" in chapter6 and r"\texttt{2-our-model/calculix/}" in chapter6
    assert "CalculiX did not finish on this attempt, so its column is empty" in tex  # the hand check beside the twin, its CalculiX column empty
    assert "The CalculiX record" not in tex and r"\label{sec:method}" not in tex and "fig:differences" not in tex
    assert "There is no CalculiX comparison to read on this attempt" in tex
    labels = set(re.findall(r"\\label\{([^}]+)\}", tex))
    assert set(re.findall(r"\\ref\{([^}]+)\}", tex)) <= labels  # no pointer to a section that is not written
    assert {"2-our-model/calculix/unnotched-im7-8552-nodal-ccx.inp", "README.txt"} <= files_in(package)
    (tmp_path / "full").mkdir()
    full = coupon.build_document(public_sources(coupon, tmp_path / "full"), pdf=False, theory=False)[0].read_text(encoding="utf-8")
    assert tex.split(r"\chapter{Results from our engine}")[1].split(r"\chapter{")[0] == full.split(r"\chapter{Results from our engine}")[1].split(r"\chapter{")[0]


EVERY_LAYER_PUBLIC = D3039_PUBLIC.replace("abaqus = { field_preselect = true, node_print = true, el_print = true }",
                                          'abaqus = { field_preselect = true, node_print = true, el_print = true, every_layer = true, element = "S4" }')


def test_a_tension_package_carries_every_output_and_the_scripts_the_engineers_compare_their_run_with(coupon, tmp_path):
    """ADR-0089 amendment 3: the team's engineers verify from the package alone. A coupon whose deck asks Abaqus for every ply's
    middle gets our every output, the two scripts that read their ODB and compare it, the README's steps and the CAE steps for S4; the
    package names the attempt that built it."""
    assert EVERY_LAYER_PUBLIC != D3039_PUBLIC
    src = public_sources(coupon, tmp_path, EVERY_LAYER_PUBLIC)
    tex_path, package = coupon.build_document(src, pdf=False, theory=False, attempt="02")
    names = files_in(package)
    for name in ("4-results/ours-every-output.csv", "4-results/ours-every-output.json", "4-results/ours-all-plies.csv",
                 *(f"5-verify/{tool}" for tool in coupon.VERIFY_TOOLS)):
        assert name in names, name
    for tool in coupon.VERIFY_TOOLS:  # the same scripts as the repository's, byte for byte
        assert (package / "5-verify" / tool).read_bytes() == (paths.FEA / "tools" / tool).read_bytes()
    readme = (package / "README.txt").read_text(encoding="utf-8")
    # the script that builds the coupon in Abaqus/CAE sits beside the deck, written from the same model (ADR-0094)
    built = [name for name in names if name.startswith("2-our-model/abaqus/") and name.endswith("-build.py")]
    assert len(built) == 1 and built[0] in readme and "builds that model for you (File, Run Script)" in readme
    script = (package / built[0]).read_text(encoding="utf-8")
    assert script == coupon.cae_script(load_spec(src.spec))
    assert script.isascii() and "sketch.rectangle(point1=(0.0, 0.0), point2=(WIDTH, LENGTH))" in script
    assert "build.py" in tex_path.read_text(encoding="utf-8")  # the document's list of files names it too
    assert "Attempt:       02 (our attempt this package delivers)" in readme
    assert "How to verify every output" in readme and "abaqus python 5-verify/compare_every_output.py 4-results/ours-every-output.csv" in readme
    assert all(name in readme for name in names if name.startswith(("4-results/", "5-verify/")))
    header = (package / "4-results/ours-every-output.csv").read_text(encoding="utf-8").splitlines()[0]
    assert header.startswith("Element,Layer,Section Point,X,Y,S11,S22,S12,Mises,Tresca,Pressure") and header.endswith(",E11,E22,E12,Zone")
    tex = tex_path.read_text(encoding="utf-8")
    assert "Reduced integration unticked" in tex and "Specify: 2, 5, 8, 11, 14, 17, 20, 23" in tex
    assert "To check every output" in tex and "To send results back" not in tex
    assert "Job.odb --out" not in tex  # code type breaks the two hyphens apart; a bare -- would print as a dash
    assert "ADR-" not in coupon.VERBATIM.sub("", tex)
    form = load_workbook(package / f"{package.name}-audit.xlsx")
    cover = form[COVER]
    assert any("attempt 02" in str(cell.value) for row in cover.iter_rows() for cell in row if cell.value)
    rubric = {form[RUBRIC_SHEET].cell(r, 1).value: r for r in range(2, form[RUBRIC_SHEET].max_row + 1)}
    ours = form[RUBRIC_SHEET].cell(rubric["C8"], RUBRIC_COLUMNS.index("Ours") + 1).value  # every other output, for the engineer to judge
    assert ours.startswith("Every element and ply: 4-results/ours-every-output.csv") and "compare_every_output.py" in ours


def test_the_record_note_of_our_script_stays_out_of_the_document(coupon, tmp_path):
    """Every coupon run's CalculiX record notes the script that wrote it ("written by fea/tools/run_coupon.py, attempt 08; ..."), and the
    document prints the record's facts, so every package named our code and its build warned of it (ADR-0112). The note's script goes
    from the document and its rest stays; our own pages, which list our files, keep it."""
    record = {"solver": {"name": "calculix", "notes": "written by fea/tools/run_coupon.py, attempt 08; gauge node and far element only"},
              "deck_reference": "a.inp", "deck_kernel": "a.inp", "deck_reference_sha256": "0" * 64}
    named = lambda listings: coupon.documents.reference_section(record, tmp_path / "r.toml", where=lambda p: p.name, listings=listings)  # noqa: E731
    assert coupon.our_code_named(named(False)) == [] and "attempt 08; gauge node and far element only" in named(False)
    assert "run\\_coupon.py" in named(True)


def test_the_reader_gets_hand_calculations_and_no_code_of_ours(coupon, tmp_path):
    """ADR-0112 (the founder, 2026-11-18): no line of our code and no file of ours in the PDF, its LaTeX or the package; in their place
    the coupon worked by hand with its own numbers. The package keeps the Abaqus scripts the engineer runs (his choice, the same day)."""
    src = public_sources(coupon, tmp_path, EVERY_LAYER_PUBLIC)
    tex_path, package = coupon.build_document(src, pdf=False, theory=True)
    tex = tex_path.read_text(encoding="utf-8")
    body = tex.split(r"\begin{document}", 1)[1].replace("fea/checks/unnotched-im7-8552/", "")  # the stand-in's card says where its size came from
    allowed = coupon.package_scripts(src, load_spec(src.spec))
    assert coupon.our_code_named(body, allowed) == []
    assert not re.search(r"^%", tex, re.M) and "enginecode}" not in body and r"\begin{plainfile}" in body  # the Abaqus keyword boxes stay
    readme = (package / "README.txt").read_text(encoding="utf-8").replace("fea/checks/unnotched-im7-8552/", "")
    assert coupon.our_code_named(readme, allowed) == []
    form = load_workbook(package / f"{package.name}-audit.xlsx")
    cells = " ".join(str(cell.value) for sheet in form for row in sheet.iter_rows() for cell in row if cell.value is not None)
    assert coupon.our_code_named(cells.replace("fea/checks/unnotched-im7-8552/", ""), allowed) == []
    names = files_in(package)
    assert not any(name.endswith((".toml", ".md")) for name in names) and f"2-our-model/abaqus/{DESIGNATION}-build.py" in names
    # the hand calculation, step by step, with the coupon's numbers and the engine's results
    hand = tex[tex.index(r"\label{sec:hand}"):tex.index(r"\label{sec:clt}")]
    for title in ("The ply's stiffness in its fibre axes", "Each ply angle's stiffness in the coupon's axes", "The laminate's membrane stiffness",
                  "The force and the strain the loading gives", "Every ply's stress in its fibre axes", "The loading at first-ply failure"):
        assert title in hand, title
    assert r"\begin{align*}" in hand and r"\times" in hand and "98842.3" in hand  # A11 in N/mm, worked from the plies
    assert "Daniel and Ishai" in hand and r"\label{sec:engine-5}" in hand
    # the finite element model in equations, beside the hand result
    theory = tex[tex.index(r"\label{sec:theory}"):tex.index(r"\chapter{", tex.index(r"\label{sec:theory}"))]
    assert r"\mathbf{K}\,\mathbf{u} = \mathbf{f}" in theory and "Gauss" in theory
    assert "By hand" in tex[tex.index(r"\label{sec:clt}"):tex.index(r"\label{sec:theory}")]
    # the record and the conventions as tables of what they hold
    assert "Our record of the CalculiX run is kept with us" in tex and "Layer order" in tex and "first-line-bottom" in tex
    # a note that names a file of ours is caught
    assert coupon.our_code_named(r"see \texttt{docs/\allowbreak{}models/\allowbreak{}build.py}") == ["docs/models/build.py"]
    assert coupon.our_code_named(r"\begin{enginecode}") == [r"\begin{enginecode}"]
    assert coupon.our_code_named("2-our-model/abaqus/X-build.py", ("X-build.py",)) == []


def test_the_coupon_document_compiles_where_tectonic_is_installed(coupon, tmp_path):
    """The other tests write the LaTeX only; a brace too many in the cover reached the PDF build. Skipped where Tectonic is absent (CI)."""
    if coupon.manual.tectonic() is None:
        pytest.skip("Tectonic is not installed")
    pdf, package = coupon.build_document(public_sources(coupon, tmp_path), pdf=True, theory=False)
    assert pdf == package / f"{DESIGNATION}.pdf" and pdf.is_file()


LOCAL_COUPONS = [d.name for d in paths.model_dirs() if (d / paths.OURS / paths.VERIFICATION / f"{d.name}-calculix.toml").is_file()
                 and load_spec(d / paths.OURS / f"{d.name}.toml").mesh.mesher == "structured"]  # a coupon just started from its form has no record yet


@pytest.mark.skipif(not LOCAL_COUPONS, reason="no coupon model on this machine: the team's coupons are local (.local/fea/<coupon>/, ADR-0042)")
def test_a_local_coupon_builds_from_the_command_line(tmp_path):
    name = LOCAL_COUPONS[0]
    result = subprocess.run([sys.executable, str(COUPON), name, "--root", str(tmp_path), "--no-pdf", "--no-theory"],
                            capture_output=True, text=True, cwd=ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    documents = tmp_path / name / "documents"
    assert sorted(p.name for p in documents.iterdir()) == [f"{today()}_{name}"]
    tex = tmp_path / name / paths.OURS / paths.LATEX / f"{name}.tex"
    assert all(rf"\chapter{{{title}}}" in tex.read_text(encoding="utf-8") for title in CHAPTERS)
    assert (documents / f"{today()}_{name}" / f"{today()}_{name}-audit.xlsx").is_file()


def test_the_team_comparison_joins_the_document_and_the_package(coupon, tmp_path):
    src = team_sources(coupon, tmp_path)
    tex_path, package = coupon.build_document(src, pdf=False, theory=False)
    tex = tex_path.read_text(encoding="utf-8")
    assert all(rf"\chapter{{{title}}}" in tex for title in CHAPTERS)
    for label in ("sec:models", "sec:results", "sec:material", "sec:files", "sec:rebuild", "sec:summary", "sec:reading", "sec:open", "ch:audit"):
        assert rf"\label{{{label}}}" in tex, label
    assert "IM7-UNT-L9" in tex and "What the team built" in tex and "Step by step in Abaqus/CAE" in tex
    validation = tex[tex.index(r"\label{sec:validation}"):tex.index(r"\label{sec:peaks}")]
    ply_1 = [line for line in validation.splitlines() if line.startswith(r"Ply 1 (")]
    ends = [line.rstrip(r" \\").rsplit("& ", 1)[-1] for line in ply_1]  # noqa: B005 (spaces and backslashes of the row's end) the Abaqus cells of ply 1: the team's S11 and S22 fill them, the fixture has no S12
    assert len(ends) == 3 and ends[0] != "--" and ends[1] != "--" and ends[2] == "--"
    assert all(line.rstrip(r" \\").endswith("--") for line in validation.splitlines() if line.startswith(r"Ply 2 ("))  # noqa: B005  layers the team did not export stay empty
    assert "PrePoMax 2.6}" not in tex  # the Abaqus chapter writes the Abaqus/CAE steps only
    assert package == tmp_path / "documents" / f"{today()}_grips"
    expected = ["README.txt", f"{package.name}-audit.xlsx", "1-team-model/coupon-2x8-grips-im7-8552.inp", "2-our-model/abaqus/grips-coupon-abaqus.inp",
                "3-material/im7-8552.csv", "4-results/ours-S11.csv", "4-results/ours-S22.csv", "4-results/ours-Mises.csv",
                "4-results/team-vs-ours.csv", "4-results/ours-all-plies.csv"]
    names = files_in(package)
    assert set(expected) <= names and not any(name.endswith((".frd", ".toml")) for name in names)  # no spec of ours (ADR-0112)
    ours = (package / "4-results/ours-S22.csv").read_text(encoding="utf-8").splitlines()[0]
    assert ours == (tmp_path / "team/Test_S22.csv").read_text(encoding="utf-8").splitlines()[0]  # the team's columns, in the team's order
    readme = (package / "README.txt").read_text(encoding="utf-8").splitlines()
    assert readme[1] == "IM7-UNT-L9, unnotched tension: the team's Abaqus model and ours" and "Test data:     none" in readme
    summary = paths.team_summary(tmp_path / paths.OURS).read_text(encoding="utf-8")  # the figures for the case page, in ours/verification/ (ADR-0039)
    assert 'coupon = "IM7-UNT-L9"' in summary and "[equivalence]" in summary
    form = load_workbook(package / f"{package.name}-audit.xlsx")
    cover = {form["Cover"].cell(r, 1).value: form["Cover"].cell(r, 2).value for r in range(1, form["Cover"].max_row + 1)}
    record = {form[RECORD_SHEET].cell(r, 1).value: form[RECORD_SHEET].cell(r, 2).value for r in range(1, form[RECORD_SHEET].max_row + 1)}
    assert cover["Package"] == package.name and record["Team deck"] == "coupon-2x8-grips-im7-8552.inp"  # the digest and the build: Record sheet
    assert cover["Team's deck"].startswith("coupon-2x8-grips-im7-8552.inp (") and cover["Our deck"] == "grips-coupon-abaqus.inp, written by our model generator"
    assert "/" not in cover["Team's deck"] and "/" not in cover["Our deck"]  # file names only, as the founder asked
    rows = {form["Rubric"].cell(r, 1).value: r for r in range(2, form["Rubric"].max_row + 1)}
    result = lambda item: form["Rubric"].cell(rows[item], RUBRIC_COLUMNS.index("Result") + 1).value  # noqa: E731
    assert result("B1") == "Pass" and result("C3") == "Pass" and result("B6") is None  # the same mesh and stresses; the auditor judges B6
    assert result("C2") is None  # the fixture reports no S12: the row waits for the team, as rows C1, C4 and C7 do
    # the fixture deck types the constants to two decimals in MPa, our library carries more digits: a real difference, sized for the auditor
    assert result("B5") == "Fail" and "Largest relative difference" in form["Rubric"].cell(rows["B5"], RUBRIC_COLUMNS.index("Difference") + 1).value
    assert r"Audit} (rubric 0.6" in tex
    assert coupon.build_document(src, pdf=False, theory=False)[1] == package  # a second build replaces the package it wrote


def test_a_document_names_its_coupon(coupon, tmp_path):
    with pytest.raises(SystemExit, match="has no \\[coupon\\] table"):
        coupon.build_document(team_sources(coupon, tmp_path, LIBRARY_SPEC), pdf=False, theory=False)


def test_a_folder_the_project_did_not_write_is_never_replaced(coupon, tmp_path):
    foreign = tmp_path / "documents" / f"{today()}_grips"
    foreign.mkdir(parents=True)
    (foreign / "notes.txt").write_text("keep me\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="was not written by this project"):
        coupon.build_document(team_sources(coupon, tmp_path), pdf=False, theory=False)
    assert files_in(foreign) == {"notes.txt"}


def test_the_team_comparison_is_not_a_document_of_its_own():
    result = subprocess.run([sys.executable, str(TEAM)], capture_output=True, text=True, cwd=ROOT)
    assert result.returncode != 0 and "chapters of the coupon document" in result.stdout + result.stderr


# --------------------------------------------------------------------------------------------- after the audit (ADR-0043)

def form_rows(path: Path) -> dict[str, str]:
    sheet = load_workbook(path)[RUBRIC_SHEET]
    return {sheet.cell(r, 1).value: sheet.cell(r, RUBRIC_COLUMNS.index("Result") + 1).value for r in range(2, sheet.max_row + 1)}


def returned_form(package: Path, folder: Path, changes: dict[str, str] | None = None) -> Path:
    """The package's form as an auditor returns it: every row of theirs Pass and the verdict the rule gives; `changes` alters
    our tools' results, with the digest, as an earlier build of the coupon would have given them."""
    book = load_workbook(package / f"{package.name}-audit.xlsx")
    sheet = book[RUBRIC_SHEET]
    column = {name: RUBRIC_COLUMNS.index(name) + 1 for name in RUBRIC_COLUMNS}
    rows = []
    for r in range(2, sheet.max_row + 1):
        item, ours = sheet.cell(r, 1).value, sheet.cell(r, column["Judged by"]).value == "our tools"
        if not item:
            continue  # a section's banner row
        cell = sheet.cell(r, column["Result"])
        cell.value = (changes or {}).get(item, cell.value) if ours else "Pass"
        if cell.value == "Fail":
            sheet.cell(r, column["Cause"]).value = "engine"  # a failed row names its cause
        rows.append(Row(item, sheet.cell(r, column["Judged by"]).value, sheet.cell(r, column["Required"]).value == "yes", cell.value, "", ""))
    cover = book[COVER]
    labels = {cover.cell(r, 1).value: r for r in range(1, cover.max_row + 1)}
    for label, value in (("Auditor", "A. Engineer"), ("Audit date", "2026-10-24"), ("Verdict", verdict_of(tuple(rows)))):
        cover.cell(labels[label], 2).value = value
    record = book[RECORD_SHEET]
    digest_row = next(r for r in range(1, record.max_row + 1) if record.cell(r, 1).value == DIGEST)
    record.cell(digest_row, 2).value = results_digest([(row.id, row.result) for row in rows if row.judged_by == "our tools"])
    folder.mkdir(parents=True, exist_ok=True)
    book.save(folder / f"{package.name}-audit.xlsx")
    return folder / f"{package.name}-audit.xlsx"


def test_a_rebuilt_deck_folder_is_read_while_section_e_is_off_the_rubric(coupon, tmp_path):
    """Rubric 0.3 defers section E (the rebuild check, E2), so a rebuilt deck adds no row; the folder is still read, so two decks there are refused."""
    src = team_sources(coupon, tmp_path)
    rebuilt = tmp_path / paths.TEAM_FILES / "2026-10-24" / "rebuilt"
    rebuilt.mkdir(parents=True)
    (rebuilt / "Job-1.inp").write_text(write_abaqus(build_model(load_spec(src.spec))), encoding="utf-8")  # rebuilt exactly as our deck
    _, package = coupon.build_document(src, pdf=False, theory=False)
    assert not any(item.startswith("E") for item in form_rows(package / f"{package.name}-audit.xlsx") if item)
    (rebuilt / "Job-3.inp").write_bytes(GRIPS_FIXTURE.read_bytes())
    with pytest.raises(SystemExit, match="holds 2 .inp files"):
        coupon.build_document(src, pdf=False, theory=False)


def test_the_regression_check_compares_with_the_newest_returned_audit(coupon, tmp_path, capsys):
    src = team_sources(coupon, tmp_path)
    assert coupon.check(src) == [] and "no audit form has come back" in capsys.readouterr().out
    _, package = coupon.build_document(src, pdf=False, theory=False)
    returned_form(package, tmp_path / paths.TEAM_FILES / "2026-10-24")
    summary = paths.team_summary(tmp_path / paths.OURS)
    summary.unlink()  # the check builds in a scratch folder and writes nothing beside the model
    assert coupon.check(src) == [] and "still pass" in capsys.readouterr().out
    assert not summary.exists()
    returned_form(package, tmp_path / paths.TEAM_FILES / "2026-10-25", changes={"B5": "Pass"})  # an earlier engine passed B5
    assert coupon.check(src) == ["B5"]
    assert "REGRESSION" in capsys.readouterr().out


def test_the_document_says_how_the_tension_screen_built_the_coupon(coupon, tmp_path):
    from anisotropy_fea.intake import FORM_VERSION

    """ADR-0090: the rows the software chose for a coupon set up on the tension screen, read again from the values file the job filed."""
    team = tmp_path / "team"
    (team / "2026-11-11").mkdir(parents=True)
    (team / "2026-11-11" / "values-job.json").write_text(json.dumps({"form_version": FORM_VERSION, "input": "tension", "library": "im7-8552",
                                                                      "angles": [45, 0, -45, 90], "symmetric": "yes"}), encoding="utf-8")
    built = coupon.tension_choices(team)
    rows = {b.row: b for b in built}
    assert rows["width"].value == 25.0 and rows["date"].value == "2026-11-11"  # the folder's day, so a rebuild writes the same table
    section = coupon.built_section(built, "mm-MPa")
    assert r"\section{How we built it}" in section and "Width (mm)" in section and "Table 2, balanced and symmetric" in section
    (team / "2026-11-12").mkdir()
    (team / "2026-11-12" / "values-panels.json").write_text(json.dumps({"form_version": FORM_VERSION, "test": "unnotched tension"}), encoding="utf-8")
    assert coupon.tension_choices(team) == ()  # the latest delivery came from the panels: nothing was chosen for it
    assert coupon.built_section((), "mm-MPa") == ""

# --------------------------------------------------------------------------------------------- the package audit's fixes (2026-11-12)

def test_the_chapters_the_form_points_to_are_the_documents(coupon):
    """The document is built from one list of chapters, and the audit form's chapter numbers are read from it (row C4)."""
    assert tuple(title for _, title in coupon.CHAPTERS) == CHAPTERS
    assert coupon.chapter_number("ch:abaqus") == CHAPTERS.index("Building the part in Abaqus/CAE") + 1 == 4
    assert coupon.chapter("ch:abaqus") == r"\chapter{Building the part in Abaqus/CAE}\label{ch:abaqus}"


def test_the_verify_steps_are_complete_commands(coupon):
    """Every command of the README's steps pastes as it is: the job is named for the coupon, and nothing is left to invent."""
    run, read, compare = coupon.verify_commands("IM78552-UNT-L1")
    assert run == "abaqus job=IM78552-UNT-L1 input=2-our-model/abaqus/IM78552-UNT-L1-abaqus.inp interactive"
    assert read == "abaqus python 5-verify/abaqus_every_output.py IM78552-UNT-L1.odb --out results"
    assert compare.endswith("results/IM78552-UNT-L1-every-output.csv --out results/IM78552-UNT-L1-comparison.csv")
    lines = coupon.verify_lines("IM78552-UNT-L1")
    text = "\n".join(lines)
    assert "<Job>" not in text and "<folder>" not in text and "not checked by us" not in text
    # row C7 has its own paragraph: the deck as written asks for no failure indices, so it says where to add CFAILURE before step 1 (the
    # command route included, on the deck's *Element Output line) and where to read the indices after the job; step 1 itself runs the deck
    step1 = lines[lines.index(f"1. {run}"):lines.index(f"2. {read}")]
    assert not any("CFAILURE" in line for line in step1)
    c7 = text[text.index("row (C7)"):]
    assert "asks for no failure indices" in c7 and "Before step 1" in c7 and "S, E, SF, SE, CFAILURE" in c7
    assert "2-our-model/abaqus/IM78552-UNT-L1-abaqus.inp" in c7 and "TSAIH and MSTRS" in c7 and "Chapter 4, Job and outputs" in c7
    assert "CFAILURE" not in "\n".join(coupon.verify_lines("IM78552-UNT-L1", failure=False))  # no strengths in the deck: no row C7 to feed


def test_a_package_written_before_the_rename_is_still_ours(coupon, tmp_path):
    """The package's first line names the company as it is now (ADR-0058); a package written before still counts as ours."""
    team = coupon.team
    for name, first in (("old", "Anisotropy AI share folder"), ("new", team.README_MARK), ("other", "Someone else's folder")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "README.txt").write_text(first + "\nmore\n", encoding="utf-8")
    assert team.README_MARK == "Anisotropy package"
    assert team.package_is_ours(tmp_path / "old") and team.package_is_ours(tmp_path / "new") and not team.package_is_ours(tmp_path / "other")


def test_the_documents_carry_the_companys_name():
    """No generator writes the company's old name into a document, a form or its metadata (ADR-0058); the old package mark, kept only to
    recognise an earlier package, is the one exception."""
    root = Path(__file__).resolve().parents[2]
    sources = [*root.glob("docs/models/*.py"), root / "docs/models/preamble.tex", root / "docs/manual/build.py", root / "docs/manual/main.tex",
               *root.glob("docs/problems/*.py"), root / "fea/src/anisotropy_fea/audit.py", root / "fea/src/anisotropy_fea/intake.py"]
    for path in sources:
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if "OLD_README_MARKS" not in line]
        assert not [line for line in lines if "Anisotropy AI" in line or "ANISOTROPY AI" in line], path.name


def test_every_builder_stamps_the_day_in_utc(coupon):
    """The same commit is stamped with one date whether CI (UTC) or a laptop builds it."""
    stamped = coupon.manual.build_date()
    assert stamped.endswith(" UTC") and datetime.fromisoformat(stamped[:10])
    # the package folder, and so the audit form's file name, carry the same day as the README, cover and audit form inside them
    assert coupon.team.package_folder(Path("documents"), "X").name == f"{stamped[:10]}_X"
    # no builder stamps the local day instead
    root = Path(__file__).resolve().parents[2]
    builders = [*root.glob("docs/models/*.py"), *root.glob("docs/problems/*.py"), root / "docs/manual/build.py"]
    assert not [path.name for path in builders if "date.today()" in path.read_text(encoding="utf-8")]


def test_a_math_span_that_crosses_a_line_stops_the_build(coupon):
    manual = coupon.manual
    assert manual.broken_math_spans("a $`x`$ b\n$`E_y`$ and $`\n" + r"\nu_{yx}`$") == [2, 3]  # the span theory.md had: \nu read as a line break
    root = Path(__file__).resolve().parents[2]
    for theory in ("fea/docs/theory.md", "engine/docs/theory.md"):
        assert manual.broken_math_spans((root / theory).read_text(encoding="utf-8")) == [], theory


def test_the_manual_prints_the_engines_and_the_finite_element_layers_records_only(coupon):
    """D28: every decision record names its areas; the manual prints those of the engine and the finite element layer."""
    manual = coupon.manual
    root = Path(__file__).resolve().parents[2]
    known = {"engine", "fea", "website", "api", "assistant", "data", "docs", "process", "hosting"}
    for path in sorted((root / "docs/decisions").glob("ADR-*.md")):
        found = set(manual.areas(path.read_text(encoding="utf-8")))
        assert found and found <= known, path.name
    printed = manual.decisions()
    assert "A tested Python engine computes every number" in printed and "Coupon ply angles are counted from the coupon" in printed
    assert "The licensed hero clip" not in printed and "Services menu is a full-width panel" not in printed


def test_the_risk_register_prints_one_block_per_risk_in_its_order(coupon):
    manual = coupon.manual
    header = ["ID", "Risk", "Likelihood", "Impact", "Mitigation", "Status"]
    text = manual.risk_blocks(header, [["R-2", "Second", "low", "high", "Do this.", "open"], ["R-1", "First", "high", "low", "Do that.", "closed"]])
    assert text.index("R-2: Second") < text.index("R-1: First") and "Likelihood: low; impact: high; status: open." in text


def test_a_nested_list_stays_nested(coupon):
    tex = coupon.manual.convert("- one\n  - one a\n  - one b\n- two")
    assert tex.count(r"\begin{itemize}") == 2 and tex.index(r"\item one a") > tex.index(r"\item one") and "- one a" not in tex


def test_a_source_formula_keeps_its_operators(coupon):
    """The validation table escapes a case's source, and inline() itself reads a star inside a word as a product: 0.27*10.3/147 is a
    formula, not emphasis, for every caller (the problem documents' cover and problem section among them)."""
    assert coupon.manual.escape("nu21 = 0.27*10.3/147") == "nu21 = 0.27*10.3/147"
    assert coupon.manual.inline("nu21 = 0.27*10.3/147*2") == "nu21 = 0.27*10.3/147*2"  # inline() made '0.27\emph{10.3/147}2' of it
    assert coupon.manual.inline("a *stated* choice") == r"a \emph{stated} choice"  # emphasis outside a word stays



# ---------------------------------------------------------------- the report reads a plate where the page reads it (ADR-0108 amendment 6)

STRIP = {"test": "plate", "library": "im7-8552", "angles": [45, 0, -45, 90], "symmetric": "yes", "length": 250, "width": 25, "units": "mm-MPa",
         "filled_by": "a test", "date": "2026-12-01", "size_from": "a test", "element_size": 4.2, "G13": 4688.43, "G23": 2987.73, "criteria": "all",
         "supports": [{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}], "loads": [{"region": "Edge-Top", "dof": 2, "total": 10000}]}
CORNER = ("The first failure is where a held edge meets a free one: the stress there has no single value and keeps changing with the mesh, so "
          "this number depends on the mesh and the real support decides.")
EDGE = "The first failure is at a held edge, where the stress changes as the mesh is refined: solve again with a smaller element size before relying on it."


def plate_chapter(coupon, tmp_path, **changes):
    """A plate from the page's rows: the page's summary of it, the report's Results chapter of the same solve and its title page's verdict."""
    from anisotropy_fea.abaqus_reader import read_deck
    from anisotropy_fea.fields import field_data
    from anisotropy_fea.intake import FORM_VERSION, check_form, designation_for, read_values, spec_from_values
    from anisotropy_fea.kernel import solve_deck
    (tmp_path / "values.json").write_text(json.dumps({"form_version": FORM_VERSION, **STRIP, **changes}), encoding="utf-8")
    values = check_form(read_values(tmp_path / "values.json"))
    spec = spec_from_values(values, designation_for(values, tmp_path / "none"), "values.json")
    spec = spec.model_copy(update={"material": spec.material.model_copy(update={"dataset": "ncamp-im7-8552-2019-rtd-measured-v1"})})  # main's numbers' dataset (ADR-0164)
    (tmp_path / "plate.inp").write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(tmp_path / "plate.inp", spec.units)
    solution = solve_deck(deck)
    text, summary = coupon.results_chapter(spec, deck, solution, "mm-MPa", tmp_path)
    # the title page from the summary exactly as the Results chapter returns it: a plate's has no grip's reaction (fourth review, M1)
    cover = coupon.title_page({"Coupon": "IM7-PLT-L1", "Test": "plate", "Test data": "none"}, {"solver": {"version": "-", "element_type": "-"},
                              "expected": {"tolerance": 0.01}}, [], summary, None, "mm-MPa", [], "-")
    return field_data(deck, solution, "mm-MPa")["summary"], text, summary, cover


@pytest.mark.parametrize("case, changes, sentence", [
    ("the strip clamped at one end, its first failure at a clamped corner", {}, CORNER),
    ("the review's square clamped all round under pressure, its first failure on a clamped edge",
     {"length": 200, "width": 200, "element_size": 12.5, "loads": [{"region": "Face", "pressure": 0.03}],
      "supports": [{"region": f"Edge-{side}", "dofs": [1, 2, 3, 4, 5, 6]} for side in ("Bottom", "Top", "Left", "Right")]}, EDGE),
])
def test_the_report_of_a_plate_gives_the_pages_answer_and_its_held_edge_sentence_and_no_gauge_section(coupon, tmp_path, case, changes, sentence):
    """A plate is answered over its whole model on the page and in the report (ADR-0108 amendment 6), the same factor, ply and criterion,
    and where its first failure is at a held edge the report says what the page says, in its First-ply failure section and on its title
    page (third review, S3: the report of the 200 mm square clamped all round said nothing of it). A plate has no gauge section, and the
    report says nothing of one, nor of grips or tab lines (S3: "The coupon has no gauge section")."""
    page, text, summary, cover = plate_chapter(coupon, tmp_path, **changes)
    verdict = page["verdict"]
    assert verdict["basis"] == "whole" and summary["fpf_basis"] == "the whole model" and summary["fpf_clamped"] == {}
    criterion, factor, ply, angle = summary["fpf"]
    first = page["fpf"][verdict["earliest"]]
    assert (criterion, ply, angle) == (verdict["earliest"], first["ply"], first["angle"]) and factor == pytest.approx(verdict["factor"], rel=1e-12)
    assert first["touches_held"] and first["at_held_corner"] is (sentence == CORNER) and summary["fpf_held"] == sentence
    section = text[text.index(r"\section{First-ply failure}"):]  # the chapter's figure caption is one text for every model and is not read here
    assert "The answer is read over the whole model. " + sentence in section
    assert "gauge section" not in section and "grip" not in section and "tab line" not in section and "grows" not in section
    assert sentence in cover and "gauge section" not in cover


def test_the_report_of_a_plate_whose_first_failure_touches_no_held_node_says_nothing_of_a_held_edge(coupon, tmp_path):
    """A square of eight 0 degree plies simply supported on its four edges, on 25 mm elements, fails first inside the plate (2.1259), on the
    page and in the report: nothing to say of an edge. (This test was the square clamped all round on 25 mm elements, which read 5.2878
    at its middle while a clamped edge was read at its centroids; read at the edge itself (ADR-0108 amendment 7) it fails first at its
    clamped edge, at 2.8017, and the test above covers that.)"""
    page, text, summary, cover = plate_chapter(coupon, tmp_path, length=200, width=200, element_size=25, angles=[0, 0, 0, 0],
                                               loads=[{"region": "Face", "pressure": 0.03}],
                                               supports=[{"region": "Edge-Left", "dofs": [2, 3, 4]}, {"region": "Edge-Right", "dofs": [2, 3, 4]},
                                                         {"region": "Edge-Bottom", "dofs": [1, 3, 5]}, {"region": "Edge-Top", "dofs": [1, 3, 5]}])
    assert page["verdict"]["factor"] == pytest.approx(2.1259, abs=5e-5) and summary["fpf"][1] == pytest.approx(page["verdict"]["factor"], rel=1e-12)
    assert summary["fpf_held"] is None and not page["fpf"][page["earliest"]]["touches_held"]
    section = text[text.index(r"\section{First-ply failure}"):]
    assert "The answer is read over the whole model. " in section and "held edge" not in section and "mesh is refined" not in section
    assert "held edge" not in cover


PAD_PLATE = {"length": 200, "width": 200, "element_size": 10, "regions": [{"name": "Pad", "x0": 90, "x1": 110, "y0": 140, "y1": 160}],
             "supports": [{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}, {"region": "Pad", "dofs": [1, 2, 3, 4, 5, 6]}],
             "loads": [{"region": "Edge-Top", "dof": 2, "total": 80000}]}


def test_the_cover_of_a_plate_held_by_its_supports_gives_its_answer_and_its_warning(coupon, tmp_path):
    """Fourth review, M1: a plate has no grip whose reaction the Results chapter could name, and the title page wrote its "Our engine"
    verdict only beside that reaction, so a plate's report lost the answer main's had. The 200 mm square clamped along its bottom and
    held over a 20 mm pad under 80 kN: the cover leads with the whole model's first ply to fail, 0.939 of the applied loading as main's,
    with the sentence the page shows, and names no grip and no force it does not know."""
    page, text, summary, cover = plate_chapter(coupon, tmp_path, **PAD_PLATE)
    assert "reaction" not in summary and page["verdict"]["factor"] == pytest.approx(0.9392, abs=5e-5)
    lead = cover[cover.index(r"\textbf{Our engine.}"):]
    lead = lead[:lead.index("No other solver has checked first-ply failure")]
    assert lead.startswith(r"\textbf{Our engine.} Over the whole model the first ply to fail is ply 4 (90°, tied with ply 5) by Tsai-Hill, at 0.939 of the applied loading, at a held edge, so the loading of this model is past first-ply failure.")
    assert CORNER in lead and "carries" not in lead and "grip" not in cover and "tab line" not in cover


def test_a_plates_hand_calculation_and_model_chapters_name_no_grip_and_say_why_no_closed_form(coupon, tmp_path):
    """Fourth review, S4 and S5: the hand calculation of a plate held by its supports stops at the laminate's stiffness because no closed
    form gives its strain, not because it is loaded out of its plane (the pad plate is loaded in its plane), and the chapters that say
    how the model works speak of its supports, not of grips, tab lines or a gauge section."""
    from anisotropy_fea.abaqus_reader import read_deck
    from anisotropy_fea.intake import FORM_VERSION, check_form, designation_for, read_values, spec_from_values
    from anisotropy_fea.kernel import solve_deck
    (tmp_path / "values.json").write_text(json.dumps({"form_version": FORM_VERSION, **STRIP, **PAD_PLATE}), encoding="utf-8")
    values = check_form(read_values(tmp_path / "values.json"))
    spec = spec_from_values(values, designation_for(values, tmp_path / "none"), "values.json")
    (tmp_path / "plate.inp").write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(tmp_path / "plate.inp", spec.units)
    solution = solve_deck(deck)
    hand, calculation, _ = coupon.hand_section(spec, deck, solution, "mm-MPa")
    assert "not loaded in its plane" not in hand and "no closed form" in hand and "held by its supports" in hand
    # the same square clamped all round under a pressure is held by its supports and loaded out of its plane: the sentence says both
    pressed = {**PAD_PLATE, "element_size": 25, "regions": [], "loads": [{"region": "Face", "pressure": 0.03}],
               "supports": [{"region": f"Edge-{side}", "dofs": [1, 2, 3, 4, 5, 6]} for side in ("Bottom", "Top", "Left", "Right")]}
    (tmp_path / "values.json").write_text(json.dumps({"form_version": FORM_VERSION, **STRIP, **pressed}), encoding="utf-8")
    values = check_form(read_values(tmp_path / "values.json"))
    bent = spec_from_values(values, designation_for(values, tmp_path / "none"), "values.json")
    (tmp_path / "bent.inp").write_text(write_abaqus(build_model(bent)), encoding="utf-8")
    bent_deck = read_deck(tmp_path / "bent.inp", bent.units)
    bent_hand = coupon.hand_section(bent, bent_deck, solve_deck(bent_deck), "mm-MPa")[0]
    assert "held by its supports, not by grips at its ends, and is not loaded in its plane alone, so" in bent_hand and "no closed form" in bent_hand
    physics = coupon.finite_element_physics(spec, deck, solution, "mm-MPa")
    text, _ = coupon.results_chapter(spec, deck, solution, "mm-MPa", tmp_path)
    for words in (physics, text[:text.index(r"\section{First-ply failure}")]):
        assert not any(word in words for word in ("grip", "tab line", "gauge")), words
    # a plate whose supports hold both its tab regions along the pull has grips and a gauge section (amendment 5): a coupon's words
    gripped = {"tab_length": 50, "element_size": 5, "loads": [], "supports": [{"region": "Tab-Bottom", "dofs": [1, 2, 3, 4, 5, 6]},
               {"region": "Tab-Top", "dofs": [2], "value": 0.5}, {"region": "Tab-Top", "dofs": [1, 3, 4, 5, 6]}]}
    (tmp_path / "values.json").write_text(json.dumps({"form_version": FORM_VERSION, **STRIP, **gripped}), encoding="utf-8")
    values = check_form(read_values(tmp_path / "values.json"))
    spec = spec_from_values(values, designation_for(values, tmp_path / "none"), "values.json")
    (tmp_path / "plate.inp").write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(tmp_path / "plate.inp", spec.units)
    physics = coupon.finite_element_physics(spec, deck, solve_deck(deck), "mm-MPa")
    assert "between the grips" in physics and "gauge section" in physics and "divides the plate" not in physics and "over the whole plate" not in physics


# Main's (02d9eab) "Our engine" verdict on the cover of each public coupon check, as its title page wrote it from the Results chapter's
# summary of the check's own spec, the words after it ("Verified against CalculiX") left out: a coupon's cover is main's word for word, and
# three-point bending, whose summary names no reaction, has no such verdict (the fourth review's open point 1). Copied from main's output,
# never edited by hand.
MAINS_COVERS = {
    "d3039-im7-8552": ("d3039-im7-8552/d3039-im7-8552.toml",
        "\\textbf{Our engine.} The coupon carries 16211.2 N in tension; over the gauge section the first ply to fail is ply 4 (90°, tied with ply 5) by Tsai-Hill, at 1.03 of the applied loading, 13 mm from the nearer tab line. By maximum stress it fails at 1.06, 11 mm from the nearer tab line. Beside the answer, not as it: at the clamped edge of a gripped tab ply 4 (90°) reaches Tsai-Hill earlier, at 0.897, where the stress grows as the mesh is refined. No other solver has checked first-ply failure. \\textbf{Test method.} Checked against ASTM D3039/D3039M-17 (Section~\\ref{sec:test-method}): the stress on the gross area is 443 MPa, the chord modulus 60.8 GPa."),
    "unnotched-im7-8552-coupling": ("unnotched-im7-8552/unnotched-im7-8552-coupling.toml",
        "\\textbf{Our engine.} The coupon carries 16211.7 N in tension; over the gauge section the first ply to fail is ply 4 (90°, tied with ply 5) by Tsai-Wu, at 0.981 of the applied loading, 15 mm from the nearer tab line, so the loading of this model is past first-ply failure. By Tsai-Hill it fails at 1.03, 13 mm from the nearer tab line. By maximum stress it fails at 1.06, 11 mm from the nearer tab line. Beside the answer, not as it: at the clamped edge of a gripped tab ply 4 (90°) reaches Tsai-Wu earlier, at 0.886, where the stress grows as the mesh is refined. No other solver has checked first-ply failure."),
    "unnotched-im7-8552-nodal": ("unnotched-im7-8552/unnotched-im7-8552-nodal.toml",
        "\\textbf{Our engine.} The coupon carries 16211.7 N in tension; over the gauge section the first ply to fail is ply 4 (90°, tied with ply 5) by Tsai-Wu, at 0.981 of the applied loading, 15 mm from the nearer tab line, so the loading of this model is past first-ply failure. By Tsai-Hill it fails at 1.03, 13 mm from the nearer tab line. By maximum stress it fails at 1.06, 11 mm from the nearer tab line. Beside the answer, not as it: at the clamped edge of a gripped tab ply 4 (90°) reaches Tsai-Wu earlier, at 0.886, where the stress grows as the mesh is refined. No other solver has checked first-ply failure."),
    "open-hole-im7-8552": ("open-hole-im7-8552/open-hole-im7-8552.toml",
        "\\textbf{Our engine.} The coupon carries 15915.1 N in tension; over the gauge section the first ply to fail is ply 4 (90°, tied with ply 5) by Tsai-Wu, at 0.552 of the applied loading, beside the hole, so the loading of this model is past first-ply failure. By Tsai-Hill it fails at 0.577, beside the hole. By maximum stress it fails at 0.59, beside the hole. No other solver has checked first-ply failure."),
    "compression-im7-8552": ("compression-im7-8552/compression-im7-8552.toml",
        "\\textbf{Our engine.} The coupon carries 8439.74 N in compression; over the gauge section the first ply to fail is ply 2 (0°, tied with ply 7) by maximum stress, at 1.3 of the applied loading, 6.3 mm from the nearer tab line. By Tsai-Hill it fails at 1.3, 6.3 mm from the nearer tab line. By Tsai-Wu it fails at 1.32, 6.3 mm from the nearer tab line. Beside the answer, not as it: at the clamped edge of a gripped tab ply 2 (0°) reaches Tsai-Hill earlier, at 1.13, where the stress grows as the mesh is refined. No other solver has checked first-ply failure."),
    "three-point-im7-8552": ("three-point-im7-8552/three-point-im7-8552.toml",
        None),
    "d638-type-i-plastic": ("d638-type-i-plastic/d638-type-i-plastic.toml",
        "\\textbf{Our engine.} The coupon carries 594.972 N in tension. \\textbf{Test method.} Checked against ASTM D638-22 (Section~\\ref{sec:test-method}): the stress on the area of the narrow section is 14.3 MPa, the modulus of elasticity 3 GPa."),
}


@pytest.mark.parametrize("check", list(MAINS_COVERS))
def test_a_public_coupon_checks_cover_gives_mains_verdict_word_for_word(coupon, tmp_path, check):
    """The fourth review's open point 1: the cover's "Our engine" verdict is written beside a known reaction, as on main, or for a plate
    held by its supports, which has none (`plate_without_grips`); every coupon's cover keeps main's words, and three-point bending, whose
    summary has no reaction, gets no verdict it did not have."""
    from anisotropy_fea.abaqus_reader import read_deck
    from anisotropy_fea.kernel import solve_deck
    spec_file, expected = MAINS_COVERS[check]
    spec = load_spec(paths.FEA / "checks" / spec_file)
    (tmp_path / "m.inp").write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(tmp_path / "m.inp", spec.units)
    _, summary = coupon.results_chapter(spec, deck, solve_deck(deck), spec.units, tmp_path)
    cover = coupon.title_page({"Coupon": check, "Test": "-", "Test data": "none"}, {"solver": {"version": "-", "element_type": "-"},
                              "expected": {"tolerance": 0.01}}, [], summary, None, spec.units, [], "-")
    verdict = cover[cover.index(r"\verdict{"):]
    verdict = verdict[:verdict.index(r" \textbf{Verified against CalculiX}")]
    ours = verdict[verdict.index(r"\textbf{Our engine.}"):] if r"\textbf{Our engine.}" in verdict else None
    assert ours == expected
