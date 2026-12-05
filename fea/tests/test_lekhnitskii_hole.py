"""The Lekhnitskii regression test: an orthotropic open-hole coupon, set up as the workspace's tension screen sends it (ADR-0089
amendment 9) and solved by the product's path on every change, is answered at the hole's edge (ADR-0085 amendment 2) within 2 % of
Lekhnitskii's closed form for an infinite plate (Yeh, NASA CR-179435, Eqs. (1) to (5)), and holds the value it gave when this file was set.

The coupon is a public model of our own: nominal constants (E1 60000, E2 20000, G12 8000 MPa, nu12 0.3; no dataset), one ply of 1 mm,
100 by 300 mm with 50 mm tabs and a 5 mm hole, its axis 1 along the pull (Kt 4.2193) or across it (Kt 2.8587). The closed form is
`tools/lekhnitskii_hole.py`, which imports nothing from the package. The convergence study (`tools/lekhnitskii_hole.py --element-size`,
2026-12-02; the package sets the hole's rings from the element size) gives the run's stress at the edge against Kt S:

    element size (mm)          3        2 (the product's)   1.5       1         0.75
    axis 1 along the pull    -2.15 %   -1.91 %              -0.46 %   +0.85 %   +1.04 %
    axis 1 across the pull   -0.85 %   -0.57 %              -0.05 %   +0.40 %   +0.46 %

The finest meshes settle about 1 % and 0.5 % above the infinite plate's Kt, which is what a finite plate (d/w = 0.05) gripped at its ends
adds; on the product's 2 mm elements the edge is read 1.9 % and 0.6 % below it, inside the 2 % mark of the open-hole benchmark's brief.
A change that moves either value more than 0.1 % sets the new value here and says why in its pull request.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

from anisotropy_fea.explain import fact_sheet, result_sentences
from anisotropy_fea.fields import HOLE_PEAK_MEASURED, run_answer
from anisotropy_fea.mesher import gmsh_available

sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
from lekhnitskii_hole import (  # noqa: E402
    NOMINAL, compared, compliance, coupon_values, field, kirsch, kt, pull_constants, roots, self_check, solved,
)

needs_gmsh = pytest.mark.skipif(gmsh_available() is None,
                                reason="Gmsh is not available: from fea/ run `uv sync --extra mesh` (on Linux also apt install libglu1-mesa)")

MARK = 0.02  # the open-hole benchmark's pass mark: the stress at the hole's edge within 2 % of Kt S
HELD_TO = 0.001  # within 0.1 % of the value set
SET = {0.0: 0.805107319323806, 90.0: 3.518851854308789}  # the run's maximum stress R, set on 2026-12-02 with the change that offers the test


# ---------------------------------------------------------------------------------------------------------------- the closed form

@pytest.mark.parametrize("angle", [0.0, 90.0])
def test_the_closed_form_is_free_of_traction_on_the_hole_matches_yeh_and_tends_to_the_far_field(angle):
    for name, value in self_check(**pull_constants(**NOMINAL, angle=angle)).items():
        assert value < 1e-8, name


def test_kt_is_three_for_a_plate_isotropic_in_its_plane_and_above_or_below_it_as_the_stiff_axis_lies_along_or_across_the_pull():
    E, nu = 70000.0, 0.25
    assert kt(E, E, E / (2 * (1 + nu)), nu) == pytest.approx(3.0, abs=1e-12)
    assert kt(**pull_constants(**NOMINAL, angle=0.0)) == pytest.approx(4.219332, abs=5e-7)
    assert kt(**pull_constants(**NOMINAL, angle=90.0)) == pytest.approx(2.858682, abs=5e-7)
    # across the pull the closed form's Ex is E2 and its Poisson's ratio nu21 = nu12 E2 / E1
    assert pull_constants(**NOMINAL, angle=90.0)["nu_xy"] == pytest.approx(0.1)


def test_a_plate_a_hair_off_isotropic_has_kirschs_field():
    E, nu = 70000.0, 0.25
    a = compliance(E, E, E / (2 * (1 + nu)) * (1 + 1e-4), nu)  # its shear modulus nudged, so the roots part but stay close
    mu1, mu2 = roots(a)
    assert 0 < abs(mu1 - mu2) < 0.05
    S, R = 100.0, 3.0
    for r in np.linspace(1.0, 10.0, 7) * R:
        for th in np.radians(np.arange(0.0, 360.0, 22.5)):
            x, y = r * math.cos(th), r * math.sin(th)
            assert field(a, S, R, x, y) == pytest.approx(kirsch(S, R, x, y), abs=1e-3 * S)


def test_the_hoop_stress_beside_the_hole_is_kt_s_and_the_hole_top_is_compressed():
    c = pull_constants(**NOMINAL, angle=0.0)
    a, S, R = compliance(**c), 100.0, 2.5
    assert field(a, S, R, 0.0, R)[0] == pytest.approx(kt(**c) * S, rel=1e-12)  # x along the pull: beside the hole is on the y axis
    assert field(a, S, R, R, 0.0)[1] < 0  # at the top of the hole, on the pull's axis, the hoop stress is compressive


# ---------------------------------------------------------------------------------------------------------------- the product's run

@needs_gmsh
@pytest.mark.parametrize("angle", [0.0, 90.0])
def test_an_orthotropic_open_hole_coupon_is_answered_at_the_holes_edge_within_the_mark_of_lekhnitskii(angle, tmp_path):
    summary = solved(coupon_values(angle), tmp_path)
    first = summary["fpf"]["max_stress"]
    result = compared(summary, angle)
    beside = (f"axis 1 at {angle:g} degrees to the pull: R {first['factor']:.6f}, {first['factor'] / SET[angle] - 1:+.4%} from the "
              f"{SET[angle]:.6f} set; the stress at the edge is {result['difference']:+.3%} from Lekhnitskii's Kt S (Kt {result['Kt']:.6f}, "
              f"S {result['S']:.6g} MPa)")
    assert abs(first["factor"] / SET[angle] - 1) <= HELD_TO, (f"{beside}. It moved more than {HELD_TO:.1%}: a change that moves it on "
                                                             "purpose sets the new value in this file and says why in its pull request.")
    assert abs(result["difference"]) <= MARK, f"{beside}. It is outside the {MARK:.0%} mark."
    # read at the hole's edge, beside the hole on the diameter across the pull, from the stress along the pull
    assert first["edge_point"] is not None and first["place"] == "beside the hole", beside
    assert first["mode"] == ("longitudinal tension" if angle == 0.0 else "transverse tension"), beside
    x, y = first["xy"][0] - 50.0, first["xy"][1] - 150.0
    assert 2.49 < math.hypot(x, y) <= 2.5 and math.degrees(math.atan2(abs(y), abs(x))) < 5.0, beside
    # the laminate's peak beside the hole, the closed form's Kt, within what the hole mesh is measured for: this case sets that bound
    assert summary["hole_peak"] == {"peak": pytest.approx(result["Kt"], abs=5e-5), "measured_to": HOLE_PEAK_MEASURED, "beyond": False}, beside


# A [0/90]2s laminate of IM7/8552 (the library's NCAMP normalized values), entered as its in-plane stiffness A/t on one ply, which gives
# the laminate's own membrane field: Kt 5.458, past every case the hole mesh was measured on.
CROSS_PLY = {"E1": 84115.98, "E2": 84115.98, "G12": 4688.435, "nu12": 0.033797}


@needs_gmsh
def test_a_laminate_whose_peak_beside_the_hole_is_past_what_its_mesh_is_measured_for_is_not_known_yet(tmp_path):
    """ADR-0030 amendment 12. The default hole mesh, 64 nodes and 12 rings, was set at Kirsch's peak of 3 and is measured up to this
    file's 4.219, where it reads 1.9 % under. A [0/90]2s laminate's peak is 5.458: on the same coupon its stress at the edge read
    6.95 % under Kt S at the product's mesh (4.1 % at 1.5 mm, 1.2 % at 1 mm, 0.4 % at 0.75 mm; 2026-12-04), so its factor reads about 7 %
    high, on the unsafe side. The result says so: the summary carries the peak, the run's answer is not known, and the explanation says
    the laminate reads as holding and why whether it holds is not known from this mesh."""
    summary = solved({**coupon_values(0.0, CROSS_PLY), "own_F1t": 3000.0}, tmp_path)  # strong enough to read as holding at 1 mm
    assert summary["hole_peak"] == {"peak": pytest.approx(kt(**pull_constants(**CROSS_PLY, angle=0.0)), abs=5e-5), "measured_to": HOLE_PEAK_MEASURED,
                                    "beyond": True}
    assert summary["hole_peak"]["peak"] == pytest.approx(5.458, abs=5e-4)
    answer = run_answer(summary)
    assert answer["not_known"] is True and answer["fails"] is False and answer["factor"] > 1
    (tmp_path / "weak").mkdir()
    assert "not_known" not in run_answer(solved(coupon_values(0.0, CROSS_PLY), tmp_path / "weak")), "a ply that fails as read fails all the same"
    facts = fact_sheet(summary, {}, "mm-N-MPa", {"length": "mm", "force": "N", "stress": "MPa"})
    said = " ".join(result_sentences(facts))
    assert "the laminate reads as holding at the applied loading" in said and "the laminate holds at the applied loading" not in said
    assert ("Beside the hole this laminate's stress peaks at 5.458 times the far stress, past the 4.219 the mesh round the hole is measured "
            "for: a peak this sharp is read low there, so the factor can read high and whether the laminate holds is not known from this mesh") in said
