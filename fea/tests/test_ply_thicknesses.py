"""Plies that differ in thickness (ADR-0046 amendment 10): a layup gives one thickness per listed ply, bottom first, mirrored with the
angles when symmetric. The spec refuses a list of the wrong length, the form reads one number or one per ply row, every deck writes each
ply's own thickness, and a ply given twice the thickness solves exactly as two plies of the one thickness. Nothing here touches .local/."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

from anisotropy_fea import paths
from anisotropy_fea.convergence import solve
from anisotropy_fea.enabled import ALL_TESTS_VARIABLE
from anisotropy_fea.femodel import build_model, laminate_section
from anisotropy_fea.intake import check_form, read_values, values_of_spec
from anisotropy_fea.preview import preview_data
from anisotropy_fea.spec import (SpecError, coupon_card, laminate_thickness, parse_spec, spec_plies, spec_ply_thickness, spec_ply_thicknesses, to_si,
                                 uniform_ply_thickness)
from anisotropy_fea.write_abaqus import write_abaqus
from anisotropy_fea.write_ansys import write_ansys
from anisotropy_fea.write_calculix import write_calculix

from test_intake import PUBLIC_FILL
from test_values_input import specs_of, values_file

NODAL = (paths.spec_path("unnotched-im7-8552-nodal")).read_text(encoding="utf-8")
LAYUP = 'angles = [45, 0, -45, 90]\nangles_from = "length"'
LIBRARY = 'ply_thickness = "library"'
COARSE = "nx = 10\nny = 125"


def spec_of(angles: str, thickness: str, symmetric: bool = True, coarse: bool = False):
    text = NODAL.replace(LAYUP, f'angles = {angles}\nangles_from = "length"', 1).replace(LIBRARY, f"ply_thickness = {thickness}", 1)
    text = text.replace("symmetric = true", f"symmetric = {'true' if symmetric else 'false'}", 1)
    if coarse:
        text = text.replace(COARSE, "nx = 4\nny = 125", 1)
    return to_si(parse_spec(text))


# --------------------------------------------------------------------------------------------- the spec

def test_a_list_gives_each_listed_ply_its_thickness_mirrored_with_the_angles():
    spec = spec_of("[45, 0, -45, 90]", "[0.1, 0.2, 0.3, 0.4]")
    assert spec_ply_thicknesses(spec) == pytest.approx([1e-4, 2e-4, 3e-4, 4e-4, 4e-4, 3e-4, 2e-4, 1e-4])
    assert laminate_thickness(spec) == pytest.approx(2.0e-3)
    assert uniform_ply_thickness(spec) is None
    assert [p.thickness_m for p in spec_plies(spec)] == pytest.approx(spec_ply_thicknesses(spec))
    with pytest.raises(SpecError, match="differ in thickness"):
        spec_ply_thickness(spec)
    unmirrored = spec_of("[0, 90, 0]", "[0.2, 0.6, 0.2]", symmetric=False)
    assert spec_ply_thicknesses(unmirrored) == pytest.approx([2e-4, 6e-4, 2e-4])


def test_a_list_of_one_thickness_is_that_thickness_and_a_list_of_the_wrong_length_is_refused():
    same = spec_of("[45, 0, -45, 90]", "[0.15, 0.15, 0.15, 0.15]")
    assert spec_ply_thickness(same) == pytest.approx(1.5e-4) and uniform_ply_thickness(same) == pytest.approx(1.5e-4)
    with pytest.raises(SpecError, match="one thickness per listed ply"):
        spec_of("[45, 0, -45, 90]", "[0.1, 0.2]")


def test_the_card_names_each_listed_ply_and_the_total(tmp_path):
    spec, _ = specs_of(tmp_path, PUBLIC_FILL, ply_thickness="0.1, 0.2, 0.3, 0.4")
    card = dict(coupon_card(to_si(parse_spec(spec))))
    assert card["Layup"] == "[45/0/-45/90]s, 8 plies of 0.1/0.2/0.3/0.4 mm mirrored, 2 mm thick"


def test_the_package_states_each_plys_thickness_where_they_differ():
    """The package of a coupon whose plies differ named one ply thickness and failed (B04 runner, 2026-12-04): it states each, bottom first."""
    loader = importlib.util.spec_from_file_location("anisotropy_models_coupon_plies", Path(__file__).resolve().parents[2] / "docs/models/coupon.py")
    coupon = importlib.util.module_from_spec(loader)
    sys.modules[loader.name] = coupon
    loader.loader.exec_module(coupon)
    differ = spec_of("[0, 90, 0]", "[0.2, 0.6, 0.2]", symmetric=False)
    layup = dict(coupon.model_inputs(differ))["Layup"]
    assert layup.endswith("ply thicknesses, bottom first, 0.2, 0.6, 0.2 mm")
    assert coupon.ply_thickness_words(differ, "mm-MPa") == "The ply thicknesses, bottom first, 0.2, 0.6, 0.2 mm"
    same = spec_of("[45, 0, -45, 90]", "[0.15, 0.15, 0.15, 0.15]")
    assert dict(coupon.model_inputs(same))["Layup"].endswith("ply thickness 0.15 mm")
    assert coupon.ply_thickness_words(same, "mm-MPa") == "The ply thickness, 0.15 mm"


# --------------------------------------------------------------------------------------------- the form

def checked(tmp_path, **rows):
    return check_form(read_values(values_file(tmp_path, PUBLIC_FILL, **rows)))


def test_the_form_reads_one_thickness_or_one_per_ply_row(tmp_path):
    assert checked(tmp_path, ply_thickness="0.1, 0.2; 0.3 / 0.4").ply_thickness == [0.1, 0.2, 0.3, 0.4]
    assert checked(tmp_path, ply_thickness=[0.1, 0.2, 0.3, 0.4]).ply_thickness == [0.1, 0.2, 0.3, 0.4]  # a values file's list
    assert checked(tmp_path, ply_thickness="0.2, 0.2, 0.2, 0.2").ply_thickness == 0.2
    assert checked(tmp_path, ply_thickness="0,127").ply_thickness == pytest.approx(0.127)  # a lone number with a decimal comma, as always


@pytest.mark.parametrize("given, said", [
    ("0.1, 0.2", "2 thicknesses for 4 ply rows; give one per ply row, bottom first, or one for every ply"),
    ("0.1, 0, 0.1, 0.1", "a ply's thickness is a finite number greater than 0, not '0'"),
    ("0.1, thin, 0.1, 0.1", "a number in mm is needed for each ply, not 'thin'"),
])
def test_the_form_refuses_a_list_by_its_row(tmp_path, given, said):
    from anisotropy_fea.intake import IntakeError

    with pytest.raises(IntakeError, match="Ply thickness") as refused:
        checked(tmp_path, ply_thickness=given)
    assert said in str(refused.value)


def formed(folder, nodal: bool = False, **rows):
    """The spec the form makes of the public coupon's rows with these changed, in SI: the team's build, or its nodal twin."""
    return to_si(parse_spec(specs_of(folder, PUBLIC_FILL, **rows)[1 if nodal else 0]))


def test_a_spec_with_a_list_reads_back_into_the_list(tmp_path):
    assert values_of_spec(formed(tmp_path, ply_thickness="0.1, 0.2, 0.3, 0.4"))["ply_thickness"] == pytest.approx([0.1, 0.2, 0.3, 0.4])


# --------------------------------------------------------------------------------------------- the model and its decks

def test_every_deck_writes_each_plys_own_thickness(tmp_path):
    spec = formed(tmp_path, ply_thickness="0.1, 0.2, 0.3, 0.4")
    _, section = laminate_section(spec)
    assert [p.thickness_m for p in section.plies] == pytest.approx([1e-4, 2e-4, 3e-4, 4e-4, 4e-4, 3e-4, 2e-4, 1e-4])
    model = build_model(spec)
    twin = formed(tmp_path, nodal=True, ply_thickness="0.1, 0.2, 0.3, 0.4")
    second = twin.model_copy(update={"mesh": twin.mesh.model_copy(update={"element_order": 2})})  # CalculiX's S8R twin, as the runs write it
    lines = write_calculix(build_model(second)).splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith("*SHELL SECTION") and line.endswith("COMPOSITE")) + 1
    assert [line.split(",")[0] for line in lines[first:first + 8]] == ["0.1", "0.2", "0.3", "0.4", "0.4", "0.3", "0.2", "0.1"]
    lines = write_abaqus(model).splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith("*Shell Section") and "symmetric" in line) + 1
    assert [line.split(",")[0] for line in lines[first:first + 4]] == ["0.1", "0.2", "0.3", "0.4"]  # Abaqus mirrors the listed half
    assert [line.split(",")[1] for line in write_ansys(model).splitlines() if line.startswith("SECDATA")] == ["0.1", "0.2", "0.3", "0.4", "0.4", "0.3",
                                                                                                         "0.2", "0.1"]
    material = preview_data(model)["material"]
    assert material["ply_thickness"] is None and material["ply_thicknesses"] == pytest.approx([0.1, 0.2, 0.3, 0.4, 0.4, 0.3, 0.2, 0.1])


def test_a_ply_given_three_times_the_thickness_solves_as_three_plies():
    """[0 (0.1)/90 (0.3)]s is the laminate [0/90/90/90]s of 0.1 mm plies: the kernel, through our Abaqus deck read back as every run
    reads it, gives the same displacements to round-off."""
    _, _, thick = solve(spec_of("[0, 90]", "[0.1, 0.3]", coarse=True))
    _, _, split = solve(spec_of("[0, 90, 90, 90]", "0.1", coarse=True))
    scale = np.abs(split.displacement).max()
    assert scale > 0 and np.allclose(thick.displacement, split.displacement, rtol=0, atol=1e-9 * scale)


def test_a_tension_layup_whose_thicknesses_do_not_mirror_is_not_symmetric(tmp_path, monkeypatch):
    """The tension coupon takes a layup that reads the same from both faces (ADR-0089 amendment 4): [0/90/0] reads the same by its angles,
    not with plies of 0.1, 0.2 and 0.3 mm; with 0.1, 0.4 and 0.1 mm it does."""
    from anisotropy_fea.intake import IntakeError

    monkeypatch.setenv(ALL_TESTS_VARIABLE, "off")  # the workspace's own offer, which holds the rule
    rows = dict(angles=[0, 90, 0], symmetric="no")
    with pytest.raises(IntakeError, match="This layup is not symmetric"):
        checked(tmp_path, ply_thickness="0.1, 0.2, 0.3", **rows)
    assert checked(tmp_path, ply_thickness="0.1, 0.4, 0.1", **rows).ply_thickness == [0.1, 0.4, 0.1]

