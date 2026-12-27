"""What a setup holds that its run does not take (ADR-0144 amendment 43): `run_rows.not_used` against the values the page sends."""

import pytest

from anisotropy_api import planner, setup_tools
from anisotropy_api.run_rows import not_used

FORM = {"test": "unnotched tension", "units": "mm-MPa", "length": "250", "width": "25", "library": "im7-8552", "ply_1": "0", "ply_2": "90",
        "symmetric": "yes", "control": "displacement", "value": "1", "filled_by": "A. Engineer", "notes": "for the north site"}
OWN = {**{k: v for k, v in FORM.items() if k != "library"}, "own_E1": "150000", "own_E2": "9000", "own_G12": "5000", "own_nu12": "0.3"}


def missed(form, keys=None, every=False):
    return [(n.key, n.held, n.sent) for n in not_used(form, planner.run_values({"form": form, "plate": None}, every), keys)]


def test_a_setup_the_run_takes_whole_has_nothing_left_out():
    assert missed(FORM) == [] and missed(OWN) == []
    assert missed({**OWN, "own_F1t": "1800"}) == []


def test_an_own_constant_beside_a_library_material_is_not_used():
    assert missed({**FORM, "own_F1t": "1800", "width": "30"}) == [("own_F1t", "1800", None)]
    assert missed({**FORM, "own_F1t": "1800"}, ["width"]) == []  # only the rows asked about
    found = not_used({**FORM, "own_F1t": "1800"}, planner.run_values({"form": {**FORM, "own_F1t": "1800"}, "plate": None}, False))
    assert found[0].label == "Own material: F1t (MPa)"


@pytest.mark.parametrize("key, value", [("narrow_width", "12"), ("strain_length", "50"), ("mesh_nx", "40"), ("grips", "coupling"), ("criteria", "tsai-wu"),
                                        ("test", "four-point bending"), ("material_kind", "isotropic")])
def test_a_row_the_coupon_screen_leaves_to_the_software_is_not_used(key, value):
    assert (key, value, None) in missed({**FORM, key: value})


def test_what_a_run_takes_unsaid_is_not_a_difference():
    """The blank form's units, element size and overhang, the pulled coupon, its plies and every criterion go unsaid and are what is run."""
    assert missed({**FORM, "element_size": "2.0", "criteria": "all", "material_kind": "plies"}) == []
    assert missed({**FORM, "test": "three-point bending", "span": "100", "overhang": "0", "standard": "none"}) == []
    assert missed({**FORM, "test": "three-point bending", "span": "100", "standard": "ASTM D3039/D3039M-17"}, ["standard"]) != []
    assert missed({**FORM, "element_size": "1.5", "width": "25.0"}) == []  # sent, and one number however it is written


def test_a_value_sent_otherwise_than_held_is_named_with_what_was_sent():
    values = {**planner.run_values({"form": FORM, "plate": None}, False), "width": 20}
    assert [(n.key, n.held, n.sent) for n in not_used(FORM, values)] == [("width", "25", 20)]


def test_every_row_a_form_can_hold_is_judged_and_none_raises():
    """With every test offered the form sends each row it shows, so nothing it shows is left out."""
    for f in setup_tools._fields():
        form = {**FORM, f["key"]: (f.get("words") or ["1"])[0]}
        not_used(form, planner.run_values({"form": form, "plate": None}, False))
        if setup_tools._visible(f["key"], form):
            assert missed(form, [f["key"]], every=True) == [], f["key"]
