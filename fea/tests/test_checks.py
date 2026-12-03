"""The setup check (ADR-0051): every item judged from the tools' own refusals and the model, a failed row named under its item, a
warning that does not block, and what is installed. Mesh quality and the preview are checked here too. Nothing touches .local/."""

import json
from pathlib import Path

import numpy as np
import pytest

from anisotropy_fea import paths
from anisotropy_fea.checks import ITEM_OF_KEY, ITEMS, coupon_attempts, setup_checklist, row_label_of, row_labels_of, split_problems
from anisotropy_fea.femodel import build_model
from anisotropy_fea.intake import FIELDS, FORM_VERSION, convert, form_rows_of, read_values
from anisotropy_fea.mesher import structured_rectangle
from anisotropy_fea.preview import preview_data
from anisotropy_fea.quality import THRESHOLDS, element_quality, quality_summary, quality_words

from public_coupon import DESIGNATION
from test_intake import OHT_FILL, PUBLIC_FILL, own_constants

CCX = lambda: Path("ccx")  # noqa: E731
TOOLS = dict(ccx=CCX, tectonic=lambda: "tectonic", gmsh=lambda: "4.15")


@pytest.fixture(scope="module", autouse=True)
def local_untouched():
    before = sorted(p.name for p in paths.LOCAL.iterdir()) if paths.LOCAL.is_dir() else None
    yield
    after = sorted(p.name for p in paths.LOCAL.iterdir()) if paths.LOCAL.is_dir() else None
    assert before == after, "the check tests must not write under .local/"


@pytest.fixture(autouse=True)
def versions(monkeypatch):
    monkeypatch.setattr("anisotropy_fea.checks.ccx_version", lambda ccx: "2.22" if ccx is not None else None)


def values_file(folder: Path, values: dict, **changes) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "values.json"
    path.write_text(json.dumps({"form_version": FORM_VERSION, **values, **changes}), encoding="utf-8")
    return path


def checklist(folder: Path, values: dict, root: Path | None = None, **changes):
    return setup_checklist(read_values(values_file(folder, values, **changes)), root or folder / "none", **TOOLS)


def by_id(checked) -> dict:
    return {item.id: item for item in checked.items}


# --------------------------------------------------------------------------------------------- a good setup

def test_a_complete_setup_passes_every_item(tmp_path):
    checked, model, quality = checklist(tmp_path, PUBLIC_FILL)
    items = by_id(checked)
    assert [item.id for item in checked.items] == [item_id for item_id, _ in ITEMS] and checked.state == "ready" and checked.problems == ()
    assert {item.state for item in checked.items} == {"pass"} and checked.designation == DESIGNATION and not checked.coupon_exists and checked.attempts == 0
    assert items["identity"].message == "IM7 / 8552, unnotched tension"  # the material and the test, no record or attempt (ADR-0091 amendment 2)
    assert items["units"].message == "every value in mm, MPa and N; results come back in the same units"
    assert "250 by 25 mm, 56 mm tabs with a node row on each tab line" in items["geometry"].message
    assert items["material"].message.startswith("IM7 / 8552: Hexcel 8552 IM7") and items["material"].message.endswith("; strengths given")
    assert "rights class" not in items["material"].message and "library im7-8552" not in items["material"].message
    assert "8 plies [45/0/-45/90]s" in items["laminate"].message and items["laminate"].message.endswith("symmetric, so stretching and bending do not couple")
    assert "through a reference point at each end" in items["constraints"].message and "no rigid-body motion is left" in items["constraints"].message
    assert items["load"].message == "displacement of 1 mm on the top grip along the coupon, a pull"
    assert items["mesh"].message.startswith("1200 elements, 1331 nodes (structured mesh, order 1); aspect ratio")
    assert items["criterion"].message == "first-ply failure by maximum stress and Tsai-Hill"
    assert items["probes"].message == "results are read at the coupon centre and near a grip"
    assert items["solver"].message == "version 2.22" and items["document"].message == "the report is written as a PDF"
    assert [label for _, label in ITEMS][0] == "Coupon" and [label for _, label in ITEMS][-3:] == ["Result points", "Reference solver ready", "Report ready to write"]
    assert model is not None and model.mesh.element_count == 1200 and quality is not None and quality.element_count == 1200
    as_dict = checked.as_dict()
    assert as_dict["state"] == "ready" and as_dict["items"][0] == {"id": "identity", "label": "Coupon", "state": "pass",
                                                                   "message": items["identity"].message, "rows": [], "requirements": []}
    assert items["standard"].message.startswith("no standard picked: the size comes from") and items["standard"].requirements == ()
    json.dumps(as_dict)


def test_an_existing_coupon_counts_its_attempts(tmp_path):
    root = tmp_path / "root"
    convert(values_file(tmp_path / "first", PUBLIC_FILL), root=root, day="2026-10-28")
    checked, _, _ = checklist(tmp_path / "second", PUBLIC_FILL, root=root)
    assert checked.coupon_exists and checked.attempts == 1 and "attempt" not in by_id(checked)["identity"].message  # the record stays out of the words
    assert coupon_attempts(root, DESIGNATION) == (True, 1) and coupon_attempts(root, "NONE-UNT-L9") == (False, 0)


# --------------------------------------------------------------------------------------------- refusals land under their items

def test_blank_and_wrong_rows_block_the_run_under_their_items(tmp_path):
    checked, model, quality = checklist(tmp_path, PUBLIC_FILL, length=None, width="wide", G23=None, value=-1.0, criteria="tsai-wu")
    items = by_id(checked)
    assert checked.state == "blocked" and model is None and quality is None and checked.designation is None
    assert items["geometry"].state == "missing" and items["geometry"].rows == ("Length (mm)", "Width (mm)")
    assert "Length (mm): required" in items["geometry"].message and "Width (mm): a number is needed, not 'wide'" in items["geometry"].message
    assert items["material"].state == "missing" and items["material"].rows == ("G23 (MPa)",)
    assert items["load"].state == "fail" and items["load"].message == "Value (mm or N): must be greater than 0, not -1"
    assert items["criterion"].state == "missing" and items["criterion"].rows == ("Tsai-Wu interaction f12*",)
    assert {items[i].state for i in ("units", "laminate", "constraints", "mesh", "probes")} == {"pending"}
    assert items["solver"].state == "pass"  # what is installed is judged whatever the inputs say
    assert len(checked.problems) == 1 and checked.problems[0].startswith("values.json: ")


def test_blank_choices_keep_their_own_words(tmp_path):
    # the founder's first try of the studio on main (2026-10-29): three blank choices, and Test's message carried the other rows' words
    checked, _, _ = checklist(tmp_path, PUBLIC_FILL, test=None, symmetric=None, control=None)
    items = by_id(checked)
    assert items["identity"].rows == ("Test",) and items["identity"].message == (
        "Test: required; one of unnotched tension, unnotched compression, open-hole tension, in-plane shear, three-point bending, four-point bending, plate")
    assert items["laminate"].rows == ("Symmetric",) and items["laminate"].message == "Symmetric: required; one of yes, no"
    assert items["load"].rows == ("Loading type",) and items["load"].message == "Loading type: required; one of displacement, force"


def test_a_short_length_is_refused_by_the_geometry_rows(tmp_path):
    # the founder's third try (2026-10-29): length and width swapped; the spec's mesh rule had named the Abaqus partition rows instead
    items = by_id(checklist(tmp_path, PUBLIC_FILL, length=25, width=250)[0])
    # "Length (mm) and Tab length (mm): the two tabs ... must be shorter than the length": either row fixes it (ADR-0062 amendment 2)
    assert items["geometry"].state == "fail" and items["geometry"].rows == ("Length (mm)", "Tab length (mm)")
    assert items["geometry"].message.startswith("Length (mm) and Tab length (mm): the two tabs, 112 mm, must be shorter than the length, 25 mm")
    assert items["mesh"].state == "pending"


def test_a_mesh_refusal_lands_under_the_mesh_item(tmp_path):
    # the founder's second try (2026-10-29): an element size and the Abaqus mesh rows both given; the refusal had shown under "Who and which coupon"
    items = by_id(checklist(tmp_path, PUBLIC_FILL, element_size=2.0)[0])  # the public fill states the Abaqus mesh rows; now the size too
    assert items["mesh"].state == "fail" and items["mesh"].rows == ("Element size (mm)",)
    assert items["mesh"].message.startswith("Element size and Your Abaqus mesh: give one of the two, not both")
    assert "Element size" not in items["identity"].message
    items = by_id(checklist(tmp_path, PUBLIC_FILL, mesh_partitions=None, mesh_seeds=None)[0])  # one of the three mesh rows alone
    assert items["mesh"].state == "fail" and items["mesh"].rows == ("Your Abaqus mesh: elements across the width",)
    assert items["mesh"].message.startswith("Your Abaqus mesh: give all three rows")


def test_a_spec_rule_lands_on_the_rows_it_names(tmp_path):
    checked, _, _ = checklist(tmp_path, PUBLIC_FILL, tab_length=0.0)  # tabs region with no tabs: refused by the spec, not the form
    items = by_id(checked)
    assert checked.state == "blocked" and items["constraints"].state == "fail"
    assert items["constraints"].rows == ("Grip region", "Tab length (mm)") and 'grips.region = "tabs" needs a positive geometry.tab_length' in items["constraints"].message


def test_a_name_clash_lands_on_the_identity(tmp_path):
    root = tmp_path / "root"
    convert(values_file(tmp_path / "first", PUBLIC_FILL), root=root, day="2026-10-28")
    checked, _, _ = checklist(tmp_path / "second", PUBLIC_FILL, root=root, layup_code="L1", angles=[0, 90])
    items = by_id(checked)
    assert checked.state == "blocked" and items["identity"].state == "fail" and "L1 already names another stacking sequence" in items["identity"].message
    assert items["identity"].rows == ("Layup code", "Material code")


def test_a_warning_does_not_block(tmp_path):
    without = {**own_constants(), **{k: None for k in ("own_F1t", "own_F1c", "own_F2t", "own_F2c", "own_F6")}}
    checked, _, _ = checklist(tmp_path, PUBLIC_FILL, **without)
    items = by_id(checked)
    assert checked.state == "ready" and items["criterion"].state == "warn" and "the material has no strengths" in items["criterion"].message
    assert items["material"].state == "pass" and "no strengths" in items["material"].message


def test_a_modulus_in_the_wrong_unit_warns(tmp_path):
    own = own_constants()
    own = {**own, "own_E1": own["own_E1"] / 1e3, "own_E2": own["own_E2"] / 1e3, "own_G12": own["own_G12"] / 1e3}  # GPa typed on the MPa rows
    checked, _, _ = checklist(tmp_path, PUBLIC_FILL, **own)
    items = by_id(checked)
    assert items["units"].state == "warn" and "E1 = 158.51 MPa" in items["units"].message and "GPa typed as MPa" in items["units"].message
    assert items["units"].rows == ("Own material: E1 (MPa)", "Own material: E2 (MPa)", "Own material: G12 (MPa)") and checked.state == "ready"


def test_a_structured_twin_past_where_spooles_failed_warns(tmp_path):
    # 2026-11-08: a 4000-element, 6-ply structured coupon (55,733 equations) stopped SPOOLES in CalculiX 2.21 and 2.22; 2975 elements solved, and so
    # did the open-hole check's mesh (50,162 equations), so the count is a warning, not a refusal. 2026-12-02: the same 4000-element mesh stopped
    # alike with 2 and 16 plies (CalculiX solves the plies as one brick), and 2975 elements of 16 plies solved: the mesh counts, not the plies.
    # The D3039 check's coupon at 4000 elements solved, so the stop follows the mesh's shape too, and the count only warns.
    # The public coupon's mesh with 26 elements across instead of 12: 26 by 120 = 3120 elements
    checked, model, _ = checklist(tmp_path, PUBLIC_FILL, mesh_nx=26)
    items = by_id(checked)
    assert checked.state == "ready" and model is not None and items["mesh"].state == "warn"
    assert "the mesh has 3120 elements" in items["mesh"].message and "whatever the plies" in items["mesh"].message
    assert "may stop while verifying" in items["mesh"].message and "a coarser mesh solves" in items["mesh"].message
    assert items["mesh"].rows == ("Element size (mm)", "Your Abaqus mesh: elements across the width")
    for nx in (None, 24):  # its own mesh, and 2880 elements of 8 plies (warned as 23,040 "solid elements" before 2026-12-02)
        fine, _, _ = checklist(tmp_path, PUBLIC_FILL, **({} if nx is None else {"mesh_nx": nx}))
        assert by_id(fine)["mesh"].state == "pass" and "may stop while verifying" not in by_id(fine)["mesh"].message
    hole, _, _ = checklist(tmp_path, OHT_FILL)  # a Gmsh mesh: no such warning, SPOOLES ordered the open-hole check's
    assert "SPOOLES" not in by_id(hole)["mesh"].message


def test_a_twin_past_the_second_solvers_memory_is_said_before_the_run(tmp_path, monkeypatch):
    """ADR-0064 amendment 5: where CalculiX would need more memory than its machine (ANISOTROPY_SOLVER_MEMORY_GIB) leaves it beside our
    engine, the setup says the run gives our engine's result without that check, names the element size that keeps it, and does not
    block; unset, nothing is said."""
    from anisotropy_fea.calculix import MACHINE_MEMORY_VARIABLE, twin_memory_gib, twin_room_gib

    plain, _, _ = checklist(tmp_path, PUBLIC_FILL)
    assert by_id(plain)["solver"].state == "pass" and "memory" not in by_id(plain)["solver"].message
    monkeypatch.setenv(MACHINE_MEMORY_VARIABLE, "8")
    roomy, _, _ = checklist(tmp_path, PUBLIC_FILL)  # the public coupon's 1200 elements of 8 plies: about 0.2 GiB
    assert by_id(roomy)["solver"].state == "pass"
    monkeypatch.setenv(MACHINE_MEMORY_VARIABLE, "0.75")  # less our engine's 0.14 and 0.5 for the rest: 0.1 GiB left
    checked, model, _ = checklist(tmp_path, PUBLIC_FILL)
    solver = by_id(checked)["solver"]
    need, room = twin_memory_gib(1200, 8), twin_room_gib(1200, 8, 0.75)
    assert checked.state == "ready" and model is not None and solver.state == "warn" and solver.rows == ("Element size (mm)",)
    assert (f"the second solver's check needs about {need:.1f} GB of memory on this mesh (1,200 elements, 8 plies), more than the "
            f"{room:.1f} GB its machine has left for it, so the run will give our engine's result without that check; an element size of "
            "about") in solver.message
    size = float(solver.message.split("an element size of about ")[1].split(" mm")[0])
    assert size > 2.0  # coarser than the coupon's own 2.08 mm by the square root of the elements' share
    assert "CalculiX" not in solver.message and "reference" not in solver.message


def test_a_transverse_shear_modulus_far_from_g12_warns(tmp_path):
    # the form that stopped on 2026-11-08 gave G13 = G23 = 100 MPa (G12 about 4,900 MPa): CalculiX's brick uses them, our membrane does not
    checked, _, _ = checklist(tmp_path, PUBLIC_FILL, G13=100.0, G23=100.0)
    items = by_id(checked)
    assert checked.state == "ready" and items["material"].state == "warn"
    assert items["material"].message.startswith("G13 = 100 MPa, G23 = 100 MPa against G12 = ")
    assert items["material"].message.endswith("far from G12, so the reference solver check may differ more than usual")
    assert items["material"].rows == ("G13 (MPa)", "G23 (MPa)")


def test_some_of_the_own_strengths_are_refused_under_the_material_on_all_five_rows(tmp_path):
    """fea-run-33: the refusal is filed under Material defined, not the coupon, and marks each strength's row."""
    checked, _, _ = checklist(tmp_path, PUBLIC_FILL, **{**own_constants(), "own_F6": None})
    items = by_id(checked)
    assert checked.state == "blocked" and items["material"].state == "fail" and "enter all five, or none" in items["material"].message
    assert {f"Own material: {s} (MPa)" for s in ("F1t", "F1c", "F2t", "F2c", "F6")} <= set(items["material"].rows)
    assert items["identity"].state != "fail" and "enter all five" not in items["identity"].message


def test_constants_the_engine_refuses_fail_the_material(tmp_path):
    checked, model, _ = checklist(tmp_path, PUBLIC_FILL, **{**own_constants(), "own_E1": 162.0})  # E1 alone in GPa: nu12^2 < E1/E2 no longer holds
    items = by_id(checked)
    assert checked.state == "blocked" and model is None and items["material"].state == "fail"
    assert "these constants are not physically valid: Elastic constants violate positive compliance" in items["material"].message
    assert items["material"].rows[0] == "Own material: E1 (MPa)" and checked.problems == ("Elastic constants violate positive compliance: need nu12**2 < E1/E2",)


def test_what_is_not_installed_is_named(tmp_path):
    form = read_values(values_file(tmp_path, PUBLIC_FILL))
    checked, _, _ = setup_checklist(form, tmp_path / "none", ccx=lambda: None, tectonic=lambda: None, gmsh=lambda: None)
    items = by_id(checked)
    assert checked.state == "blocked" and items["solver"].state == "fail" and "CalculiX not found" in items["solver"].message
    assert items["document"].state == "warn" and items["document"].message == "the report PDF cannot be written here; the results are still kept"
    checked, _, _ = setup_checklist(read_values(values_file(tmp_path / "oht", OHT_FILL)), tmp_path / "none", ccx=CCX, tectonic=lambda: "t", gmsh=lambda: None)
    items = by_id(checked)
    assert items["mesh"].state == "fail" and "Gmsh is not installed" in items["mesh"].message and items["mesh"].rows == ("Hole diameter (mm)",)


def test_every_form_row_belongs_to_an_item():
    assert set(ITEM_OF_KEY) == set(FIELDS) and set(ITEM_OF_KEY.values()) <= {item_id for item_id, _ in ITEMS}
    assert split_problems("values.json: Length (mm): required; Library material and Own material: give one of the two") == [
        ("Length (mm)", "Length (mm): required"), ("Library material", "Library material and Own material: give one of the two")]
    # a row's words list is part of its problem, not the next rows' (found on the first run of the studio on main, 2026-10-29)
    assert split_problems("values.json: Test: required; one of unnotched tension, plate; Symmetric: required; one of yes, no") == [
        ("Test", "Test: required; one of unnotched tension, plate"), ("Symmetric", "Symmetric: required; one of yes, no")]
    assert row_label_of("Element size and Your Abaqus mesh: give one of the two, not both") == "Element size (mm)"
    assert row_label_of("Your Abaqus mesh: give all three rows (elements across the width, partition lines, rows per segment)") == "Your Abaqus mesh: elements across the width"
    assert row_label_of("Library material or Own material: one of the two is needed") == "Library material"
    assert row_label_of("form_version is required") == ""


def test_a_problem_is_split_outside_parentheses_and_names_every_row_it_opens_with():
    """The studio's chat offers an input for each row a failing item names (ADR-0062 amendment 2). Found 2026-11-10: the dog-bone's
    "required" problem was cut at the '; ' inside its parentheses, so its tail showed as a Geometry failure of its own, and its two rows,
    written "A, B: required", were read as none and filed under Who and which coupon."""
    dogbone = ("Narrow width (mm), Fillet radius (mm): required for a dog-bone (with Narrow width (mm), Narrow length (mm) and Fillet radius (mm) "
               "together; Outer radius (mm) only for a reverse curve)")
    strain = "Strain measurement and Strain measurement length (mm): give both, or neither"
    assert split_problems(f"values.json: {dogbone}; {strain}") == [("Narrow width (mm)", dogbone), ("Strain measurement", strain)]
    assert row_labels_of(dogbone) == ["Narrow width (mm)", "Fillet radius (mm)"], "rows named in the explanation are not the problem's"
    assert row_labels_of(strain) == ["Strain measurement", "Strain measurement length (mm)"]
    assert row_labels_of("Thickness (mm), Own material: E (MPa), Own material: nu: belong to an isotropic material") == [
        "Thickness (mm)", "Own material: E (MPa)", "Own material: nu"]
    assert row_labels_of("Narrow width (mm) and the other dog-bone rows: belong to unnotched tension only") == ["Narrow width (mm)"]
    assert row_labels_of("Length (in): required") == ["Length (in)"] and row_labels_of("form_version is required") == []


def test_a_dog_bone_missing_its_rows_names_them_under_geometry_and_nothing_else(tmp_path):
    from test_dogbone import PLASTIC
    checked, _, _ = checklist(tmp_path, {k: v for k, v in PLASTIC.items() if k not in ("form_version", "narrow_width", "radius", "strain_length")})
    items = by_id(checked)
    assert items["geometry"].state == "missing" and items["geometry"].rows == ("Narrow width (mm)", "Fillet radius (mm)")
    assert "Outer radius (mm) only for a reverse curve)" in items["geometry"].message and items["identity"].state != "missing"
    assert items["standard"].state == "fail" and items["standard"].rows == ("Strain measurement", "Strain measurement length (mm)")


def test_a_spec_key_names_its_own_row_down_to_the_dog_bones_sizes():
    message = "strain.gauge_length (44) must lie within the dog-bone's narrow section, geometry.dogbone.narrow_length = 5"
    assert form_rows_of(message) == ["Strain measurement length (mm)", "Narrow length (mm)"]
    assert form_rows_of("geometry.dogbone: narrow_length (5) must be less than", "in-psi") == ["Narrow width (in)"]
    assert form_rows_of("geometry.width (25) and mesh.nx (3)") == ["Width (mm)", "Your Abaqus mesh: elements across the width"]


# --------------------------------------------------------------------------------------------- mesh quality

def test_quality_measures_a_square_a_stretched_and_a_skewed_element():
    square = structured_rectangle(1.0, 1.0, 1, 1)
    q = element_quality(square.xy, square.corners)
    assert q.aspect_ratio[0] == pytest.approx(1.0) and q.min_angle_deg[0] == pytest.approx(90.0) and q.max_angle_deg[0] == pytest.approx(90.0)
    assert q.jacobian_ratio[0] == pytest.approx(1.0)
    stretched = structured_rectangle(12.0, 1.0, 1, 1)
    assert element_quality(stretched.xy, stretched.corners).aspect_ratio[0] == pytest.approx(12.0)
    xy = np.array([[0.0, 0.0], [1.0, 0.0], [1.5, 1.0], [0.0, 1.0]])  # a trapezium: angles 90, 90, 63.4, 116.6; Jacobian 0.25 to 0.375
    q = element_quality(xy, np.array([[0, 1, 2, 3]]))
    assert q.min_angle_deg[0] == pytest.approx(63.4349, abs=1e-3) and q.max_angle_deg[0] == pytest.approx(116.5651, abs=1e-3)
    assert q.jacobian_ratio[0] == pytest.approx(0.25 / 0.375)
    summary = quality_summary(q)
    assert summary["acceptable"] and summary["measures"]["aspect_ratio"]["threshold"] == THRESHOLDS["aspect_ratio"]
    over = quality_summary(element_quality(stretched.xy, stretched.corners))
    assert not over["acceptable"] and over["measures"]["aspect_ratio"] == {"word": "aspect ratio", "worst": 12.0, "element": 0, "threshold": 10.0,
                                                                            "warns": "above", "over": 1}
    assert quality_words(over).startswith("aspect ratio 12 at worst (warns above 10): 1 element past it; smallest angle 90° at worst")


def test_the_public_coupon_mesh_is_within_every_threshold(tmp_path):
    _, model, quality = checklist(tmp_path, PUBLIC_FILL)
    summary = quality_summary(quality)
    assert summary["acceptable"] and summary["elements"] == 1200
    assert summary["measures"]["aspect_ratio"]["worst"] == pytest.approx(2.5 / 2.0)  # the tabs' 2 mm rows against the 2.5 mm columns


# --------------------------------------------------------------------------------------------- the preview

def test_the_preview_says_what_is_drawn_held_and_loaded(tmp_path):
    checked, model, quality = checklist(tmp_path, PUBLIC_FILL)
    data = preview_data(model, quality)
    json.dumps(data)
    assert data["units"] == "mm-MPa" and data["labels"]["force"] == "N" and data["coupon"]["designation"] == DESIGNATION
    assert data["coupon"]["test"] == "unnotched tension" and data["coupon"]["layup"] == "[45/0/-45/90]s" and ("Coupon", DESIGNATION) in map(tuple, data["coupon"]["card"])
    assert data["geometry"] == {"length": 250.0, "width": 25.0, "tab_length": 56.0, "hole_diameter": None, "thickness": pytest.approx(8 * 0.18288),
                                "span": None, "overhang": None, "load_span": None}
    mesh = data["mesh"]
    assert len(mesh["nodes"]) == 1331 and len(mesh["quads"]) == 1200 and mesh["node_count"] == 1331 and mesh["element_count"] == 1200
    assert mesh["nodes"][0] == [0.0, 0.0] and max(max(q) for q in mesh["quads"]) == 1330 and mesh["order"] == 1 and mesh["mesher"] == "structured"
    assert set(mesh["node_sets"]) >= {"Grip-Bottom", "Grip-Top", "Edge-Left", "Edge-Right", "Tab-Bottom-Line", "Probe-centre"}
    assert set(mesh["element_sets"]) >= {"Tab-Bottom", "Gauge", "Tab-Top", "Probe-centre", "Probe-near_grip"}
    assert data["held"] == [{"set": "Grip-Bottom", "through": "RF-Bottom", "dofs": [1, 2, 3, 4, 5, 6],
                             "directions": ["x", "y", "z", "rotation about x", "rotation about y", "rotation about z"], "nodes": len(mesh["node_sets"]["Grip-Bottom"])},
                            {"set": "Grip-Top", "through": "RF-Top", "dofs": [1], "directions": ["x"], "nodes": len(mesh["node_sets"]["Grip-Top"])},
                            {"set": "Grip-Top", "through": "RF-Top", "dofs": [3, 4, 5, 6], "directions": ["z", "rotation about x", "rotation about y", "rotation about z"],
                             "nodes": len(mesh["node_sets"]["Grip-Top"])}]
    assert data["loaded"] == {"set": "Grip-Top", "through": "RF-Top", "control": "displacement", "dof": 2, "direction": "+y", "value": 1.0, "unit": "mm",
                              "nodes": len(mesh["node_sets"]["Grip-Top"])}
    assert [p["angle"] for p in data["plies"]] == [45, 0, -45, 90, 90, -45, 0, 45] and data["plies"][0]["z_bottom"] == pytest.approx(-4 * 0.18288)
    assert data["plies"][-1]["z_top"] == pytest.approx(4 * 0.18288) and data["plies"][0]["material"] == "IM7-8552-Lamina"
    material = data["material"]
    assert material["name"] == "IM7-8552-Lamina" and material["rights"] == "open-publisher" and material["E1"] == pytest.approx(158510.0, rel=1e-3)
    assert material["strengths"]["F1t"] > 0 and material["criteria"] == ["max_stress", "tsai_hill"] and material["plies"] == 8
    assert data["probes"]["nodes"]["centre"]["xy"] == [12.5, 125.0] and data["probes"]["elements"]["near_grip"]["index"] >= 0
    assert data["quality"]["summary"]["acceptable"] and len(data["quality"]["per_element"]["aspect_ratio"]) == 1200


def test_the_preview_of_a_force_controlled_nodal_coupon(tmp_path):
    _, model, _ = checklist(tmp_path, PUBLIC_FILL, grips="nodal", control="force", value=10000.0)
    data = preview_data(model, None)
    assert data["held"][0] == {"set": "Grip-Bottom", "through": None, "dofs": [1, 2, 3, 4, 5, 6],
                               "directions": ["x", "y", "z", "rotation about x", "rotation about y", "rotation about z"], "nodes": data["held"][0]["nodes"]}
    assert data["loaded"]["control"] == "force" and data["loaded"]["value"] == pytest.approx(10000.0) and data["loaded"]["unit"] == "N"
    # under a force the nodal grip is a gripped tab: its nodes move as one, through a reference point that carries the force (ADR-0030 amendment 7)
    assert data["loaded"]["set"] == "Grip-Top" and data["loaded"]["through"] == "RF-Top" and "quality" not in data
    assert [(h["set"], h["through"], h["dofs"]) for h in data["held"][1:]] == [("Grip-Top", "RF-Top", [1]), ("Grip-Top", "RF-Top", [3, 4, 5, 6])]
    assert build_model(model.spec).mesh.element_count == model.mesh.element_count


# --------------------------------------------------------------------------------------------- a coupon stated in inches (ADR-0061)

def test_a_coupon_stated_in_inches_is_checked_and_named_in_inches(tmp_path):
    from test_intake import in_inches

    checked, model, quality = checklist(tmp_path, in_inches(PUBLIC_FILL))
    items = by_id(checked)
    assert checked.state == "ready" and {item.state for item in checked.items} == {"pass"} and model.spec.units == "in-psi"
    assert items["units"].message == ("every value in in, psi and lbf; results come back in the same units; the solver input is written in "
                                      "mm, MPa and N")
    assert items["geometry"].message.startswith("9.84252 by 0.984252 in, 2.20472 in tabs")
    assert "displacement of 0.0393701 in on the top grip" in items["load"].message and items["probes"].message.startswith("results are read at")
    preview = preview_data(model, quality)
    assert preview["units"] == "in-psi" and preview["loaded"]["unit"] == "in"
    checked, _, _ = checklist(tmp_path / "blank", in_inches(PUBLIC_FILL), length=None, width="wide", G23=None)
    items = by_id(checked)
    assert items["geometry"].rows == ("Length (in)", "Width (in)") and items["material"].rows == ("G23 (psi)",) and "Length (in): required" in items["geometry"].message
    own = own_constants()
    msi = {key: own[key] * 1e6 / 6894.757293168 / 1e6 for key in ("own_E1", "own_E2", "own_G12")}  # the moduli in Msi, typed on the psi rows
    checked, _, _ = checklist(tmp_path / "psi", in_inches({**PUBLIC_FILL, **own}), **msi)
    items = by_id(checked)
    assert items["units"].state == "warn" and "E1 = 22.99 psi" in items["units"].message and "Msi typed as psi, or the reverse" in items["units"].message
    assert items["units"].rows == ("Own material: E1 (psi)", "Own material: E2 (psi)", "Own material: G12 (psi)") and checked.state == "ready"
