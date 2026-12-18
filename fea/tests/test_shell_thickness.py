"""How thick a laminate is for a shell (ADR-0053 amendment 5): the share of the bending energy that the shear through the thickness
stores, read from the shell's own result. On a simply supported plate under a sine pressure it is the shear's deflection over the
bending's, which for one material has a closed form; it grows as the square of the thickness and with the plies' stiffness along the
fibre over their transverse shear stiffness; a shell that barely bends has none. The summary, the quality check and the explanation say a
thick laminate in plain words, and that a model with each ply as a solid is the check, never that the second solver is nearer."""

import dataclasses
import math
import re

import numpy as np
import pytest

from anisotropy_fea.abaqus_reader import read_deck
from anisotropy_engine.lamina import Lamina
from anisotropy_engine.laminate import Ply
from anisotropy_fea.explain import explanation, off_by, printed, spread_sentence
from anisotropy_fea.femodel import build_model
from anisotropy_fea.fields import THICK_FROM, field_data
from anisotropy_fea.kernel import solve_deck
from anisotropy_fea.mesh import ply_shear_moduli, shear_direction_spread
from anisotropy_fea.qa import run_checks, share_words, shell_thickness_check
from anisotropy_fea.spec import parse_spec, to_si
from anisotropy_fea.write_abaqus import write_abaqus

from test_qa import FORBIDDEN, RECORD
from test_shear_stiffness import E2, independent_cross_ply
from test_varying_pressure import PLATE

CROSS_PLY = {"E1 = 162095.74": "E1 = 172500.0", "E2 = 8963.18": "E2 = 6900.0", "G12 = 4688.43": "G12 = 3450.0", "nu12 = 0.316": "nu12 = 0.25",
             "G13 = 4688.43": "G13 = 3450.0", "G23 = 3000.0": "G23 = 1380.0"}
NU = 0.3
ONE_MATERIAL = {"E1 = 162095.74": "E1 = 70000.0", "E2 = 8963.18": "E2 = 70000.0", "G12 = 4688.43": "G12 = 26923.08", "nu12 = 0.316": "nu12 = 0.3",
                "G13 = 4688.43": "G13 = 26923.08", "G23 = 3000.0": "G23 = 26923.08"}


def solved(tmp_path, span_over_thickness: float, material: dict[str, str], n: int = 16):
    """The 100 mm square sine plate of `test_varying_pressure`, four plies [90/0]s as thick in all as 100 mm over `span_over_thickness`."""
    text = PLATE.replace("ply_thickness = 0.18288", f"ply_thickness = {100.0 / span_over_thickness / 4}")
    for old, new in {**material, "nx = 32": f"nx = {n}", "ny = 32": f"ny = {n}"}.items():
        assert old in text
        text = text.replace(old, new)
    spec = to_si(parse_spec(text, "sine-plate.toml"))
    path = tmp_path / f"plate-{span_over_thickness:g}.inp"
    path.write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(path, spec.units)
    return deck, solve_deck(deck)


def test_one_materials_share_is_the_shear_deflection_over_the_bending_deflection_and_grows_as_the_thickness_squared(tmp_path):
    # a square plate of one material under sin(pi x / a) sin(pi y / a): the bending deflects it p / (D (2 pi^2 / a^2)^2), the shear
    # p / (k G h (2 pi^2 / a^2)), so the shear's share is 2 pi^2 (h / a)^2 D / (k G h^3) = pi^2 (h / a)^2 / (3 (1 - nu) k) with k = 5 / 6
    shares = {}
    for s in (10.0, 20.0):
        _, solution = solved(tmp_path, s, ONE_MATERIAL)
        shares[s] = solution.shear_share()
        assert shares[s] == pytest.approx(math.pi ** 2 / s ** 2 / (3 * (1 - NU) * 5 / 6), rel=0.015), s
    assert shares[10.0] / shares[20.0] == pytest.approx(4.0, rel=0.01)


def navier_share(span_over_thickness: float) -> float:
    """The share in closed form, written here: the first-order Navier solution of the square [0/90/90/0] plate (E1/E2 = 25, G12 = G13 =
    0.5 E2, G23 = 0.2 E2, nu12 = 0.25) under sin(pi x / a) sin(pi y / a), with the laminate's own H by `independent_cross_ply`. w, phi_x
    and phi_y are W sin sin, X cos sin and Y sin cos; the shear stores K55 (X + alpha W)^2 + K44 (Y + alpha W)^2 and the bending
    D11 (alpha X)^2 + 2 D12 alpha^2 X Y + D22 (alpha Y)^2 + D66 (alpha X + alpha Y)^2, both times the same integral of the sines."""
    a, angles = 0.1, [0.0, 90.0, 90.0, 0.0]
    h = a / span_over_thickness
    den = 1 - 0.25 * 0.25 / 25
    q0 = np.array([[25 * E2 / den, 0.25 * E2 / den, 0], [0.25 * E2 / den, E2 / den, 0], [0, 0, 0.5 * E2]])
    q90 = q0[[1, 0, 2]][:, [1, 0, 2]]
    z = np.linspace(-h / 2, h / 2, 5)
    D = sum((q0 if angle == 0 else q90) * (z[k + 1] ** 3 - z[k] ** 3) / 3 for k, angle in enumerate(angles))
    k55, k44 = independent_cross_ply(angles, h, n=4000)
    alpha = math.pi / a
    system = np.array([[(k55 + k44) * alpha ** 2, k55 * alpha, k44 * alpha],
                       [k55 * alpha, (D[0, 0] + D[2, 2]) * alpha ** 2 + k55, (D[0, 1] + D[2, 2]) * alpha ** 2],
                       [k44 * alpha, (D[0, 1] + D[2, 2]) * alpha ** 2, (D[2, 2] + D[1, 1]) * alpha ** 2 + k44]])
    w, x, y = np.linalg.solve(system, [1.0, 0.0, 0.0])
    bending = alpha ** 2 * (D[0, 0] * x * x + 2 * D[0, 1] * x * y + D[1, 1] * y * y + D[2, 2] * (x + y) ** 2)
    return (k55 * (x + alpha * w) ** 2 + k44 * (y + alpha * w) ** 2) / bending


def test_a_cross_ply_is_thick_for_a_shell_at_a_span_ten_times_its_thickness_and_thin_at_fifty(tmp_path):
    shares = {}
    for s in (10.0, 50.0):
        deck, solution = solved(tmp_path, s, CROSS_PLY)
        shares[s] = solution.shear_share()
        assert shares[s] == pytest.approx(navier_share(s), rel=0.015), s  # the closed form: 0.6541 and 0.0311
        summary = field_data(deck, solution, "mm-MPa")["summary"]
        thickness = dict(summary["shell_thickness"])
        assert 0.01 < thickness.pop("direction_spread") < 0.2  # the plies' own, the same at either span (ADR-0053 amendment 8)
        assert thickness == {"shear_share": pytest.approx(shares[s]), "limit": THICK_FROM, "thick": s == 10.0}
    assert shares[10.0] > 10 * THICK_FROM and shares[50.0] < THICK_FROM
    # the plies are 25 times stiffer along the fibre than in transverse shear, against 2.6 for one material: about eleven times the share
    _, one = solved(tmp_path, 10.0, ONE_MATERIAL)
    assert shares[10.0] > 10 * one.shear_share()


def test_a_shell_that_barely_bends_has_no_share(tmp_path):
    _, solution = solved(tmp_path, 20.0, CROSS_PLY, n=8)
    zero = np.zeros_like
    assert dataclasses.replace(solution, curvature=zero(solution.curvature), moment=zero(solution.moment)).shear_share() is None
    # stretching a hundred times what it bends and shears: a plate pulled in its plane, whose bending is a by-product
    bending = float(np.abs(solution.curvature * solution.moment).sum())
    pulled = dataclasses.replace(solution, strain=np.full_like(solution.strain, 1.0),
                                 section_force=np.full_like(solution.section_force, 1e3 * bending))
    assert pulled.shear_share() is None and solution.shear_share() == pytest.approx(0.1872, rel=0.05)


def test_the_share_is_said_in_percent_below_one_and_as_a_multiple_above():
    assert [share_words(x) for x in (0.0078, 0.05, 0.1872, 0.6549, 2.4563)] == ["0.78 %", "5 %", "18.72 %", "65.49 %", "2.456 times"]


def test_how_far_off_a_thick_laminate_can_be_grows_with_its_share():
    """ADR-0053 amendment 9: amendment 5's cross-ply plate is off by about a fifth of its share in the top face's stress, so the words
    grow at a share of a half (about ten percent) and of one and a half (about thirty)."""
    assert [off_by(x) for x in (0.06, 0.49, 0.5, 1.49, 1.5, 4.0)] == [
        "several percent", "several percent", "ten percent or more", "ten percent or more", "tens of percent", "tens of percent"]


def test_the_quality_check_passes_a_thin_shell_and_warns_on_a_thick_one_naming_the_check_that_settles_it():
    thin = shell_thickness_check({"shear_share": 0.0311, "limit": THICK_FROM, "thick": False})
    assert thin["verdict"] == "pass" and thin["check"] == "PHYS-SHELL-THICKNESS" and thin["layer"] == "physics"
    assert thin["message"] == "The shear through the laminate's thickness stores 3.11 % as much energy as its bending, below 5 %."
    thick = shell_thickness_check({"shear_share": 0.6549, "limit": THICK_FROM, "thick": True})
    assert thick["verdict"] == "warn" and thick["evidence"] == {"shear_share": 0.6549, "limit": THICK_FROM}
    assert "stores 65.49 % as much energy as its bending, above 5 %" in thick["message"]
    assert "The second solver is a shell model too" in thick["message"] and thick["message"].endswith("a model with each ply as a solid is the check.")
    assert not re.search(r"\bnearer\b|\bcloser\b|\bmore accurate\b", thick["message"])
    assert "so its stresses can be off by ten percent or more." in thick["message"]
    for c in (thin, thick):
        assert not any(word in c["message"] or word in c["label"] for word in FORBIDDEN), c
    assert shell_thickness_check(None) is None
    study = {"studied": False, "reason": "a stand-in"}
    assert len(run_checks(None, RECORD, study)) == 3  # the setup, the second solver, the mesh; a result silent on its thickness: no row
    with_row = run_checks(None, RECORD, study, thickness={"shear_share": 0.6549, "limit": THICK_FROM, "thick": True})
    assert len(with_row) == 4 and with_row[-1] == thick


def test_the_explanation_says_a_thick_laminate_and_nothing_of_a_thin_one(tmp_path):
    said, shares = {}, {}
    for s in (10.0, 50.0):
        deck, solution = solved(tmp_path, s, CROSS_PLY)
        data = field_data(deck, solution, "mm-MPa")
        shares[s] = data["summary"]["shell_thickness"]["shear_share"]
        said[s] = " ".join(explanation(data["summary"], {"designation": "TST-PLT-L1", "test": "plate"}, "mm-MPa", data["labels"])["sentences"])
    # the same words as the quality check's, in the site's one number rule
    assert (f"The laminate is thick for a shell: the shear through its thickness stores {share_words(shares[10.0])} as much energy as its "
            "bending, above 5 %." in said[10.0]), said[10.0]
    assert "a model with each ply as a solid is the check." in said[10.0]
    assert f"its stresses can be off by {off_by(shares[10.0])};" in said[10.0] and off_by(shares[10.0]) == "ten percent or more"
    assert "thick for a shell" not in said[50.0] and "as a solid" not in said[50.0]


def test_a_thick_laminate_says_what_one_shear_stiffness_cannot_follow_and_one_material_says_nothing(tmp_path):
    """The plies' rule bent along each direction gives a shear flexibility that one stiffness holds only in its mean and second harmonic
    (ADR-0053 amendment 8): the share it cannot follow is the same in any axes, none for one material or plies all one way, 5.33 % for
    [0/90]s and 9.88 % for [0/45/-45/90]s of IM7, and a thick laminate's check, explanation and report say it from 1 %."""
    im7 = Lamina(E1=161e9, E2=11.38e9, G12=5.17e9, nu12=0.32)
    G = (5.17e9, 11.38e9 / 3.0)

    def spread(angles, turn=0.0):
        plies = [Ply(material=im7, angle_deg=a + turn, thickness_m=1e-3) for a in angles]
        return shear_direction_spread(plies, [ply_shear_moduli(G, ply.angle_deg) for ply in plies])

    assert spread([0, 90, 90, 0]) == pytest.approx(0.0533, abs=5e-5)
    assert spread([0, 45, -45, 90, 90, -45, 45, 0]) == pytest.approx(0.0988, abs=5e-5)
    assert spread([0, 90, 90, 0], 27.0) == pytest.approx(spread([0, 90, 90, 0]), rel=1e-4)
    assert spread([0, 0, 0, 0]) < 1e-12 and spread([30, 30]) < 1e-12
    thick = {"shear_share": 0.6549, "limit": THICK_FROM, "thick": True}
    said = shell_thickness_check({**thick, "direction_spread": 0.0533})
    assert said["message"].endswith("a model with each ply as a solid is the check. The shell carries the shear through the thickness in one "
                                    "stiffness, taken in the laminate's own axes; this laminate's plies change their shear flexibility with "
                                    "direction by up to 5.33 % more than one stiffness can follow, so the shear's part of the answer is "
                                    "uncertain by about that much."), said["message"]
    assert said["evidence"]["direction_spread"] == 0.0533
    assert shell_thickness_check({**thick, "direction_spread": 0.004})["message"].endswith("is the check.")
    deck, solution = solved(tmp_path, 10.0, CROSS_PLY)
    data = field_data(deck, solution, "mm-MPa")
    spread_of = data["summary"]["shell_thickness"]["direction_spread"]
    assert 0.01 < spread_of < 0.2
    sentences = explanation(data["summary"], {"designation": "TST-PLT-L1", "test": "plate"}, "mm-MPa", data["labels"])["sentences"]
    assert spread_sentence(printed(100.0 * spread_of)) in sentences
