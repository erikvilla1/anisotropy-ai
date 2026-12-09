"""The shell's transverse shear stiffness from the plies' equilibrium (ADR-0053 amendment 3): 5/6 G h for one material however it is
split, a laminate's own factor checked by an independent integration, the Abaqus and Ansys files stating the stiffness the kernel solves
with, and a deck's own *Transverse Shear Stiffness read and kept."""

import numpy as np
import pytest

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.laminate import Ply
from anisotropy_fea.abaqus_reader import parse_deck, read_deck
from anisotropy_fea.femodel import build_model, section_shear_stiffness
from anisotropy_fea.mesh import mesh_from_deck, own_axes, ply_shear_moduli, shear_stiffness_of_plies, shear_through_thickness
from anisotropy_fea.model import DeckError
from anisotropy_fea.write_abaqus import write_abaqus
from anisotropy_fea.write_ansys import write_ansys

from test_varying_pressure import plate as sine_plate

E2 = 6.9e9
CARBON = Lamina(E1=25 * E2, E2=E2, G12=0.5 * E2, nu12=0.25)
G13, G23 = 0.5 * E2, 0.2 * E2


def test_one_material_gets_five_sixths_however_it_is_split():
    """A homogeneous plate carries the parabolic shear, whose energy gives Reissner's 5/6 G h, in one layer or in four turned ones."""
    E, nu, h = 70e9, 0.3, 0.002
    G = E / (2 * (1 + nu))
    steel = Lamina(E1=E, E2=E, G12=G, nu12=nu)
    one = shear_stiffness_of_plies([Ply(material=steel, angle_deg=0.0, thickness_m=h)], [ply_shear_moduli((G, G), 0.0)])
    angles = [0.0, 30.0, -60.0, 90.0]
    four = shear_stiffness_of_plies([Ply(material=steel, angle_deg=a, thickness_m=h / 4) for a in angles], [ply_shear_moduli((G, G), a) for a in angles])
    assert one == pytest.approx(5 / 6 * G * h * np.eye(2), rel=1e-12)
    assert four == pytest.approx(5 / 6 * G * h * np.eye(2), rel=1e-12, abs=1e-6 * G * h)


def independent_cross_ply(angles: list[float], h: float, n: int = 20000) -> tuple[float, float]:
    """H_xx and H_yy of a cross-ply laminate by a midpoint sum written here: bending about y alone, sigma_x = (Qbar z D^-1)_11 M_x, so
    tau_xz(z) = -Q_x times the integral of (Qbar11 d11 + Qbar12 d21) z from the bottom; then 1 / H = the integral of tau^2 / G_xz."""
    n21 = 0.25 * E2 / (25 * E2)
    den = 1 - 0.25 * n21
    Q0 = np.array([[25 * E2 / den, 0.25 * E2 / den, 0], [0.25 * E2 / den, E2 / den, 0], [0, 0, 0.5 * E2]])
    Q90 = Q0[[1, 0, 2]][:, [1, 0, 2]]
    t = h / len(angles)
    bounds = [-h / 2 + k * t for k in range(len(angles) + 1)]
    D = sum((Q0 if a == 0 else Q90) * (bounds[k + 1] ** 3 - bounds[k] ** 3) / 3 for k, a in enumerate(angles))
    d = np.linalg.inv(D)
    z = np.linspace(-h / 2, h / 2, n + 1)
    mid, dz = 0.5 * (z[1:] + z[:-1]), z[1] - z[0]
    gx = gy = 0.0
    fx = fy = 0.0
    for zm in mid:
        k = min(int((zm + h / 2) / t), len(angles) - 1)
        Q = Q0 if angles[k] == 0 else Q90
        Gxz, Gyz = (G13, G23) if angles[k] == 0 else (G23, G13)
        gx -= (Q[0, 0] * d[0, 0] + Q[0, 1] * d[1, 0]) * zm * dz
        gy -= (Q[1, 0] * d[0, 1] + Q[1, 1] * d[1, 1]) * zm * dz
        fx += gx * gx / Gxz * dz
        fy += gy * gy / Gyz * dz
    return 1 / fx, 1 / fy


def test_a_cross_ply_gets_its_own_factor_as_an_independent_integration_gives():
    """[0/90/90/0] of E1/E2 = 25, G12 = G13 = 0.5 E2, G23 = 0.2 E2: 0.595 along x and 0.720 along y of the plies' sum, in place of 5/6."""
    h, angles = 0.01, [0.0, 90.0, 90.0, 0.0]
    plies = [Ply(material=CARBON, angle_deg=a, thickness_m=h / 4) for a in angles]
    H = shear_stiffness_of_plies(plies, [ply_shear_moduli((G13, G23), a) for a in angles])
    hx, hy = independent_cross_ply(angles, h)
    assert H[0, 0] == pytest.approx(hx, rel=1e-6) and H[1, 1] == pytest.approx(hy, rel=1e-6) and abs(H[0, 1]) < 1e-9 * H[0, 0]
    plain = h * (G13 + G23) / 2  # the plies' sum, the same in both directions here
    assert H[0, 0] / plain == pytest.approx(0.5952, abs=5e-5) and H[1, 1] / plain == pytest.approx(0.7203, abs=5e-5)


@pytest.mark.parametrize("turn", [30.0, 45.0, -72.5])
def test_the_rule_is_evaluated_in_the_laminates_own_axes_and_turned_to_global(turn):
    """The plies' rule bends the plate cylindrically about two lines, so its stiffness and stresses depend on which two (up to a fifth on a
    thick cross-ply between its own axes and axes 45 degrees off): it is evaluated once in the laminate's own axes, the 0 degree direction
    of the layup as stated, and turned to global, H = R^T H_own R and T = R^T T_own R (ADR-0053 amendment 7). A quarter turn changes
    nothing: the same two lines."""
    stated = [0.0, 90.0, 90.0, 0.0]
    own = [Ply(material=CARBON, angle_deg=a, thickness_m=0.25e-3) for a in stated]
    turned = [ply.model_copy(update={"angle_deg": ply.angle_deg + turn}) for ply in own]
    R = own_axes(turn)
    H_own = shear_stiffness_of_plies(own, [ply_shear_moduli((G13, G23), a) for a in stated])
    H = shear_stiffness_of_plies(turned, [ply_shear_moduli((G13, G23), ply.angle_deg) for ply in turned], turn)
    assert H == pytest.approx(R.T @ H_own @ R, rel=1e-12, abs=1e-12 * H_own[0, 0])
    assert np.trace(H) == pytest.approx(np.trace(H_own), rel=1e-12)
    T = shear_through_thickness(turned, turn)
    assert T == pytest.approx(np.einsum("ji,kjl,lm->kim", R, shear_through_thickness(own), R), abs=1e-12 * np.abs(T).max())
    in_global = shear_stiffness_of_plies(turned, [ply_shear_moduli((G13, G23), ply.angle_deg) for ply in turned])
    assert abs(np.trace(in_global) / np.trace(H) - 1.0) > 1e-3  # the rule evaluated in global axes is another stiffness
    quarter = [ply.model_copy(update={"angle_deg": ply.angle_deg + 90.0}) for ply in own]
    assert shear_stiffness_of_plies(quarter, [ply_shear_moduli((G13, G23), ply.angle_deg) for ply in quarter], 90.0) == pytest.approx(
        own_axes(90.0).T @ H_own @ own_axes(90.0), rel=1e-9, abs=1e-9 * H_own[0, 0])


def test_a_ply_without_shear_stiffness_is_refused():
    with pytest.raises(np.linalg.LinAlgError):
        shear_stiffness_of_plies([Ply(material=CARBON, angle_deg=0.0, thickness_m=0.001)], [np.zeros((2, 2))])


def written_stiffness(text: str, keyword: str) -> list[float]:
    lines = text.splitlines()
    at = next(i for i, line in enumerate(lines) if line.upper().startswith(keyword))
    data = lines[at + 1] if keyword.startswith("*") else lines[at].split(",", 1)[1]
    return [float(v) for v in data.split(",")]


def test_the_files_state_the_stiffness_the_kernel_solves_with(tmp_path):
    """The cross-ply plate: the Abaqus file's *Transverse Shear Stiffness and the Ansys file's SECCONTROL hold H turned to their local axes
    (1 along +y, 2 along -x), in N/mm; the kernel reading the Abaqus file solves with the same H."""
    spec = sine_plate()
    model = build_model(spec)
    H = section_shear_stiffness(model)  # SI
    abaqus = write_abaqus(model)
    k = written_stiffness(abaqus, "*TRANSVERSE SHEAR STIFFNESS")
    # Abaqus gives no TSHR for a section that states it (ADR-0053 amendment 4): the file says so just above, and how to trade it
    note = " ".join(line.removeprefix("**").strip() for line in abaqus.splitlines()[:abaqus.splitlines().index("*Transverse Shear Stiffness")]
                    if line.startswith("**"))
    assert "Abaqus gives no shear stress between the plies (TSHR13, TSHR23)" in note and "put '** ' in front of the two lines below" in note
    assert "less accurate approximation for plies not symmetric about the midsurface" in note and "slightly" not in note
    assert k == pytest.approx([H[1, 1] / 1e3, H[0, 0] / 1e3, -H[0, 1] / 1e3], rel=1e-9, abs=1e-12)
    ansys = write_ansys(model)
    assert written_stiffness(ansys, "SECCONTROL") == pytest.approx(k, rel=1e-9, abs=1e-12)
    assert ansys.index("SECCONTROL") > ansys.index("SECDATA")
    path = tmp_path / "plate.inp"
    path.write_text(abaqus, encoding="utf-8")
    mesh = mesh_from_deck(read_deck(path, spec.units), shell=True)
    assert mesh.sections[0].H == pytest.approx(H, rel=1e-9, abs=1e-9 * float(H.max()))


DECK = """*Heading
*Part, name=P
*Node
1, 0., 0., 0.
2, 10., 0., 0.
3, 10., 10., 0.
4, 0., 10., 0.
*Element, type=S4R
1, 1, 2, 3, 4
*Elset, elset=All
1
*Orientation, name=Ori-1
0., 1., 0., -1., 0., 0.
3, 0.
*Shell Section, elset=All, composite, orientation=Ori-1, layup=L
0.5, 3, M, 0., A
0.5, 3, M, 90., B
{shear}*End Part
*Assembly, name=A
*Instance, name=I, part=P
*End Instance
*End Assembly
*Material, name=M
*Elastic, type=LAMINA
172500., 6900., 0.25, 3450., 3450., 1380.
*Step, name=S
*Static
*End Step
"""


def test_a_deck_that_states_its_stiffness_keeps_it_turned_to_the_laminate_axes():
    """K11 = 300, K22 = 200, K12 = 50 N/mm in Ori-1's axes (1 along +y): H_xx = K22, H_yy = K11, H_xy = -K12, in N/m."""
    deck = parse_deck(DECK.format(shear="*Transverse Shear Stiffness\n300., 200., 50.\n"))
    from anisotropy_fea.model import to_si

    mesh = mesh_from_deck(to_si(deck, "mm-MPa"), shell=True)
    assert mesh.sections[0].H == pytest.approx(np.array([[200e3, -50e3], [-50e3, 300e3]]), rel=1e-12)
    without = mesh_from_deck(to_si(parse_deck(DECK.format(shear="")), "mm-MPa"), shell=True)
    assert without.sections[0].H[0, 0] != pytest.approx(200e3)  # computed from the plies when the deck states none


@pytest.mark.parametrize("shear, words", [
    ("*Transverse Shear Stiffness\n-1., 200.\n", "positive definite"),
    ("*Transverse Shear Stiffness\n300., 200., 0., 0.5\n", "slenderness"),
    ("*Transverse Shear Stiffness\n300.\n", "one line"),
])
def test_a_wrong_stiffness_line_is_refused(shear, words):
    with pytest.raises(DeckError, match=words):
        parse_deck(DECK.format(shear=shear))


def test_a_stiffness_away_from_its_section_is_refused():
    text = DECK.replace("*End Part\n*Assembly", "*End Part\n*Transverse Shear Stiffness\n1., 1.\n*Assembly").format(shear="")
    with pytest.raises(DeckError, match="must follow"):
        parse_deck(text)
