"""Three-point bending offered on the workspace's coupon screen (ADR-0089 amendment 10): the nose pushes the strip by a set travel or a
force, the screen's values are completed under no standard with the supports centred, and the result is read on the coupon's centre line
under the nose, where a flexure test reports it. The strip here is a constructed [0/90/0] of our own numbers, checked against laminated
beam theory, which this file computes itself. Nothing here touches .local/."""

import json
from datetime import date

import numpy as np
import pytest

from anisotropy_fea.convergence import solve
from anisotropy_fea.explain import explanation, flexure_sentence, interface_words, numbers_in
from anisotropy_fea.femodel import build_model
from anisotropy_fea.fields import field_data
from anisotropy_fea.intake import FORM_VERSION, IntakeError, build_specs, check_form, designation_for, read_values
from anisotropy_fea.preview import preview_data
from anisotropy_fea.recovery import deck_f12_star, element_ply_states, strength_ratios
from anisotropy_fea.spec import parse_spec, to_si
from anisotropy_fea.tension_input import complete_tension

E1, E2, G12, NU12 = 120000.0, 8000.0, 4000.0, 0.3  # MPa, constructed
THICK = (0.25, 0.5, 0.25)  # mm, bottom first: [0/90/0]
LENGTH, WIDTH, SPAN, FORCE = 60.0, 10.0, 40.0, 50.0  # mm, N

SCREEN = {"input": "tension", "form_version": FORM_VERSION, "test": "three-point bending", "own_name": "PLY-A",
          "own_source": "constructed for this test", "own_E1": E1, "own_E2": E2, "own_G12": G12, "own_nu12": NU12, "angles": [0, 90, 0],
          "symmetric": "no", "ply_thickness": ", ".join(f"{t:g}" for t in THICK), "length": LENGTH, "width": WIDTH, "span": SPAN}


def spec_from(tmp_path, **changes):
    path = tmp_path / "values.json"
    path.write_text(json.dumps({**SCREEN, **changes}), encoding="utf-8")
    form = read_values(path)
    checked = check_form(form)
    text, _ = build_specs(checked, designation_for(checked, tmp_path / "no-coupons"), path.name)
    return to_si(parse_spec(text)), form


def beam(moment_per_width: float) -> tuple[float, float]:
    """sigma_1 on the bottom face of the bottom 0 degree ply, and sigma_2 there, of a laminated strip whose width is free (M_y = M_xy = 0)
    under a sagging moment, which stretches the bottom face: the curvatures from the inverted bending stiffness D, the plies' stresses from
    their reduced stiffness Q."""
    nu21 = NU12 * E2 / E1
    q = np.array([[E1, NU12 * E2, 0.0], [NU12 * E2, E2, 0.0], [0.0, 0.0, G12 * (1 - NU12 * nu21)]]) / (1 - NU12 * nu21)
    q90 = q[[1, 0, 2]][:, [1, 0, 2]]
    z = np.concatenate([[0.0], np.cumsum(THICK)]) - sum(THICK) / 2
    D = sum((qk * (z[k + 1] ** 3 - z[k] ** 3) / 3) for k, qk in enumerate((q, q90, q)))
    kappa = np.linalg.solve(D, [moment_per_width, 0.0, 0.0])  # along the strip first
    strain = -z[0] * kappa  # the bottom face, half the thickness below the middle, stretched
    stress = q @ strain
    return float(stress[0]), float(stress[1])


def beam_shear(shear_per_width: float) -> list[float]:
    """The shear stress between the plies at each interface, bottom first, of the same strip under a shear force per width (the moment's
    rate along the strip): the plies' stress along the strip integrated up from the free bottom face, tau(z) = -V int Q (z D^-1 e1) dz."""
    nu21 = NU12 * E2 / E1
    q = np.array([[E1, NU12 * E2, 0.0], [NU12 * E2, E2, 0.0], [0.0, 0.0, G12 * (1 - NU12 * nu21)]]) / (1 - NU12 * nu21)
    q90 = q[[1, 0, 2]][:, [1, 0, 2]]
    z = np.concatenate([[0.0], np.cumsum(THICK)]) - sum(THICK) / 2
    plies = (q, q90, q)
    D = sum((qk * (z[k + 1] ** 3 - z[k] ** 3) / 3) for k, qk in enumerate(plies))
    rate = np.linalg.solve(D, [1.0, 0.0, 0.0])
    out, below = [], 0.0
    for k, qk in enumerate(plies[:-1]):
        below += float((qk @ rate)[0]) * (z[k + 1] ** 2 - z[k] ** 2) / 2
        out.append(-shear_per_width * below)
    return out


# --------------------------------------------------------------------------------------------- the screen's values completed

def test_the_screens_bending_coupon_is_completed_under_no_standard_with_the_supports_centred():
    out, built = complete_tension({k: v for k, v in SCREEN.items() if k != "input"}, today=date(2026, 12, 4))
    chosen = {b.row: b.value for b in built}
    assert out["standard"] == "none" and "D7264" in next(b.reason for b in built if b.row == "standard")
    assert chosen["overhang"] == pytest.approx((LENGTH - SPAN) / 2)
    assert chosen["element_size"] == pytest.approx(min(2.0, WIDTH / 8, SPAN / 30), rel=1e-3)
    assert (chosen["control"], chosen["value"]) == ("displacement", 1.0)  # the nose's travel, when no loading is given
    for row in ("tab_length", "grips", "region", "strain_device", "strain_length"):
        assert row not in out, row  # the supports and the nose replace grips, tabs and strain measurement
    given, _ = complete_tension({**{k: v for k, v in SCREEN.items() if k != "input"}, "overhang": 4.0, "length": 48.0})
    assert given["overhang"] == 4.0, "an overhang the engineer gives is kept"


def test_a_strip_shorter_than_its_span_is_left_for_the_check_to_name(tmp_path):
    _, built = complete_tension({**{k: v for k, v in SCREEN.items() if k != "input"}, "length": 30.0})
    assert "overhang" not in {b.row for b in built}
    with pytest.raises(IntakeError, match="must equal the support span plus twice the overhang"):
        spec_from(tmp_path, length=30.0)


# --------------------------------------------------------------------------------------------- the nose pushed by a force

def test_a_force_on_the_nose_is_spread_across_the_width_and_the_supports_answer_it(tmp_path):
    spec, _ = spec_from(tmp_path, control="force", value=FORCE)
    model = build_model(spec)
    assert not any(b.target.startswith("Nose") for b in model.boundaries), "a pushed nose is loaded, not held"
    nose = {load.target for load in model.loads}
    assert {load.dof for load in model.loads} == {3} and sum(load.value for load in model.loads) == pytest.approx(-FORCE), \
        "the whole force, along z, down onto the strip"
    assert len(nose) == len(model.node_sets["Nose"]), "on every node of the nose line, spread across the width"
    assert model.support_sets == ("Support-Left", "Support-Right"), "the supports alone carry a reaction to compare"
    travel, _ = spec_from(tmp_path, control="displacement", value=1.0)
    assert "Nose" in build_model(travel).support_sets, "a nose moved by a set travel is held, and its reaction compared"


@pytest.mark.parametrize("control, value, unit", [("force", FORCE, "N"), ("displacement", 1.0, "mm")])
def test_the_preview_names_the_nose_as_what_is_loaded(tmp_path, control, value, unit):
    """The page lists what is applied from the preview (ADR-0110): a pushed nose is the loading nose, never a grip the strip does not have."""
    spec, _ = spec_from(tmp_path, control=control, value=value)
    model = build_model(spec)
    preview = preview_data(model)
    assert [load["set"] for load in preview["loads"]] == ["Nose"] and preview["loaded"]["set"] == "Nose"
    loaded = preview["loaded"]
    assert (loaded["control"], loaded["direction"], loaded["unit"]) == (control, "-z", unit)
    assert loaded["value"] == pytest.approx(-value), "the whole force, or the set travel, down onto the strip"
    assert loaded["nodes"] == len(model.node_sets["Nose"])


# --------------------------------------------------------------------------------------------- the answer on the nose's line

STRENGTHS = {"own_F1t": 2000.0, "own_F1c": 1500.0, "own_F2t": 60.0, "own_F2c": 200.0, "own_F6": 90.0}  # MPa, constructed


def test_the_answer_is_read_on_the_loading_noses_line_where_the_moment_peaks(tmp_path):
    """ADR-0085 amendment 4: the moment peaks on the nose's line in a kink, linear on each side, so every centroid beside it reads it half
    an element short and a strength factor read there comes late, on the unsafe side. Read on the line from each side, the largest
    sigma_1 there and the first-ply failure factor follow laminated beam theory within 1 % on the screen's own mesh; the centroids alone
    read the factor more than 2 % late."""
    spec, _ = spec_from(tmp_path, control="force", value=FORCE, criteria="maximum stress", **STRENGTHS)
    _, deck, solution = solve(spec)
    summary = field_data(deck, solution, "mm-MPa")["summary"]
    s1, _ = beam(FORCE * SPAN / 4 / WIDTH)
    line = summary["flexure"]["nose_line"]
    tension, compression = line["S11"]["tension"], line["S11"]["compression"]
    assert (tension["ply"], tension["face"], compression["ply"], compression["face"]) == (1, "bottom", 3, "top")
    assert tension["value"] == pytest.approx(s1, rel=0.01) and compression["value"] == pytest.approx(-s1, rel=0.01)
    assert tension["xy"][1] == pytest.approx(LENGTH / 2) and compression["xy"][1] == pytest.approx(LENGTH / 2), "on the line itself"
    assert line["points"] == 2 * round(WIDTH / min(2.0, WIDTH / 8, SPAN / 30)), "every side on the line, read from each side of it"
    found = summary["fpf"]["max_stress"]
    assert found["edge_point"] is not None and found["xy"][1] == pytest.approx(LENGTH / 2), "read on the line itself"
    assert found["mode"] == "longitudinal compression" and found["place"].startswith("under the loading nose")
    assert found["factor"] == pytest.approx(STRENGTHS["own_F1c"] / s1, rel=0.01), "R is F1c over the beam's sigma_1 on the top face"
    at_centroids = strength_ratios(solution, "max_stress", deck_f12_star(deck), element_ply_states(solution)).factor
    assert found["factor"] < at_centroids * (1 - 0.02), "the centroids beside the line read the answer more than 2 % late"


def test_a_nose_moved_by_a_set_travel_is_read_on_its_line_too(tmp_path):
    """A nose moved by a set travel holds the strip's deflection even across the width there, so the strip is no free-width beam at the
    nose and beam theory is no reference; the line is still read from each side, its largest sigma_1 is the centre line's, and the
    factor is read there, past the centroids beside it."""
    spec, _ = spec_from(tmp_path, control="displacement", value=1.0, criteria="maximum stress", **STRENGTHS)
    _, deck, solution = solve(spec)
    summary = field_data(deck, solution, "mm-MPa")["summary"]
    flexure = summary["flexure"]
    line = flexure["nose_line"]
    assert line["S11"]["tension"]["value"] == pytest.approx(flexure["bottom"]["S11"], rel=0.002), "largest at the centre line"
    found = summary["fpf"]["max_stress"]
    assert found["edge_point"] is not None and found["xy"][1] == pytest.approx(LENGTH / 2), "read on the line itself"
    assert found["factor"] == pytest.approx(STRENGTHS["own_F1c"] / -line["S11"]["compression"]["value"], rel=1e-6)
    at_centroids = strength_ratios(solution, "max_stress", deck_f12_star(deck), element_ply_states(solution)).factor
    assert found["factor"] < at_centroids * (1 - 0.02)


# --------------------------------------------------------------------------------------------- the readings on the centre line

def test_the_centre_line_under_the_nose_reads_as_laminated_beam_theory(tmp_path):
    spec, _ = spec_from(tmp_path, control="force", value=FORCE)
    _, deck, solution = solve(spec)
    data = field_data(deck, solution, "mm-MPa")
    flexure = data["summary"]["flexure"]
    assert flexure["place"] == "under the loading nose"
    assert (flexure["x"], flexure["y"]) == pytest.approx((WIDTH / 2, LENGTH / 2))
    assert flexure["supports"] == pytest.approx([(LENGTH - SPAN) / 2, (LENGTH + SPAN) / 2]) and flexure["noses"] == pytest.approx([LENGTH / 2])
    s1, s2 = beam(FORCE * SPAN / 4 / WIDTH)
    bottom, top = flexure["bottom"], flexure["top"]
    assert (bottom["ply"], bottom["angle"], top["ply"], top["angle"]) == (1, 0.0, 3, 0.0)
    assert bottom["S11"] == pytest.approx(s1, rel=0.01), "sigma_1 under the nose within 1 % of beam theory"
    assert top["S11"] == pytest.approx(-s1, rel=0.01)
    assert bottom["S22"] == pytest.approx(s2, rel=0.25)  # across the fibres the plate's free edges let it differ more than a beam
    assert bottom["S12"] == 0.0 and top["S12"] == 0.0, "no in-plane shear on the centre line of a cross-ply strip, said as zero, not round-off"
    assert flexure["deflection"] < 0, "the strip moves down under the nose"
    assert abs(flexure["deflection"]) == pytest.approx(abs(data["summary"]["max_displacement"]["components"][2]), rel=0.02)
    assert data["summary"]["applied"]["control"] == "force" and data["summary"]["applied"]["value"] == pytest.approx(-FORCE)
    assert data["summary"]["reaction"]["value"] == pytest.approx(FORCE, rel=1e-6)


def test_the_shear_between_the_plies_halfway_along_each_shear_span_reads_as_laminated_beam_theory(tmp_path):
    spec, _ = spec_from(tmp_path, control="force", value=FORCE)
    _, deck, solution = solve(spec)
    shear = field_data(deck, solution, "mm-MPa")["summary"]["flexure"]["shear"]
    left, right = (LENGTH - SPAN) / 2, (LENGTH + SPAN) / 2
    assert shear["plane"] == "length-thickness" and shear["y"] == pytest.approx([(left + LENGTH / 2) / 2, (right + LENGTH / 2) / 2])
    assert [(i["below"], i["above"], i["angles"]) for i in shear["interfaces"]] == [(1, 2, [0.0, 90.0]), (2, 3, [90.0, 0.0])]
    assert [i["z"] for i in shear["interfaces"]] == pytest.approx([-0.25, 0.25])
    expected = beam_shear(FORCE / 2 / WIDTH)
    for interface, tau in zip(shear["interfaces"], expected):
        a, b = interface["values"]
        assert a == pytest.approx(-b, rel=1e-6), "the shear turns its sign across the nose"
        assert abs(a) == pytest.approx(abs(tau), rel=0.02), "within 2 % of beam theory on the centre line, where a plate's shear force dips"
    top = shear["largest"]
    assert abs(top["value"]) == pytest.approx(max(abs(v) for i in shear["interfaces"] for v in i["values"]))


def test_the_explanation_says_the_centre_line_readings(tmp_path):
    spec, _ = spec_from(tmp_path, control="force", value=FORCE)
    _, deck, solution = solve(spec)
    data = field_data(deck, solution, "mm-MPa")
    said = explanation(data["summary"], data.get("coupon", {}), "mm-MPa", data["labels"])
    facts, sentences = said["facts"], " ".join(said["sentences"])
    assert facts["flex_place"] == "under the loading nose" and facts["flex_bottom_ply"] == 1 and facts["flex_top_ply"] == 3
    assert "On the coupon's centre line under the loading nose (5 mm across, 30 mm along), the deflection is" in sentences
    assert "the bottom face (ply 1, 0 degrees) carries sigma_1 =" in sentences
    assert ("Halfway between each support and the loading nose (20 and 40 mm along), the shear stress between the plies in the "
            "length-thickness plane is largest between plies") in sentences
    assert "At each interface, at the two places in turn: between plies 1 and 2 (z = -0.25 mm), " in sentences
    # an answer names an interface by the plies beside it, counted from the bottom face, and its z (ADR-0102 amendment 9)
    assert facts["flex_shear_1_where"] == "over the bottom ply (1)" and facts["flex_shear_2_where"] == "under the top ply (3)"
    printed = {text for v in facts.values() if isinstance(v, (int, float)) and not isinstance(v, bool) for text in (f"{v:.4g}", str(v), f"{v:g}")}
    for token in numbers_in(flexure_sentence(facts)):
        assert token in printed or token.lstrip("-+") in printed, token  # every number the reading says is quoted from the facts


def test_an_interface_is_named_counting_from_the_bottom_face():
    assert interface_words(1, 2, 2, 0.0) == "under the top ply (2) and over the bottom ply (1) and at the mid-plane"
    assert interface_words(3, 4, 4, 0.1829) == "under the top ply (4)"
    assert interface_words(1, 2, 4, -0.1829) == "over the bottom ply (1)"
    assert interface_words(2, 3, 4, 0.0) == "at the mid-plane"
    assert interface_words(2, 3, 6, -0.1) == ""  # an interface inside the laminate is named by its plies and its z alone


def test_a_tension_coupon_has_no_centre_line_readings(tmp_path):
    spec, _ = spec_from(tmp_path, test="unnotched tension", standard="none", tab_length=10.0, span=None)
    _, deck, solution = solve(spec)
    assert "flexure" not in field_data(deck, solution, "mm-MPa")["summary"]
