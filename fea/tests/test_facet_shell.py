"""Our laminate shell on walls in space (`facet_shell.py`, ADR-0182; fea/docs/theory.md, Section 19): the element alone, its membrane's
patch test and a web bent in its own plane, the flat kernel's cases in the plane, a sheet pulled in its plane beside a hole, two curved
shells of MacNeal and Harder's standard set, a laminated tube under pressure, a tube clamped at one end against the shear-deformable
closed form, a box beam against beam theory, turned in space, and a strip bent across its width against the law of its elements."""

import math
import tomllib
from types import SimpleNamespace

import numpy as np
import pytest

from anisotropy_engine.laminate import Ply, abd_matrices
from anisotropy_engine.lamina import Lamina
from anisotropy_fea import facet_shell, part_solve, paths
from anisotropy_fea.abaqus_reader import read_deck
from anisotropy_fea.facet_shell import (DOFS, IN_PLANE, FacetShell, Laminate, element_frames, element_stiffness_facet, facet_ply_faces,
                                        facet_pressure_loads, facet_states, facet_traction_loads, recovered_curvature, solve_facet)
from anisotropy_fea.membrane import constraint_map, solve_membrane
from anisotropy_fea.mesh import KernelError, mesh_from_deck, ply_shear_moduli, shear_stiffness_of_plies
from anisotropy_fea.shell import constraint_map_shell, needs_shell, solve_shell

CASES = paths.FEA / "checks" / "cases"
TURN = np.linalg.qr(np.random.default_rng(3).normal(size=(3, 3)))[0]  # an arbitrary orientation in space
IM7 = Lamina(E1=161e9, E2=11.38e9, G12=5.17e9, nu12=0.32)  # the plate closed forms' IM7 (tools/plate_closed_forms.py), G23 = E2 / 3


def isotropic(E: float, nu: float, h: float) -> Laminate:
    G = E / (2.0 * (1.0 + nu))
    Q = E / (1.0 - nu**2) * np.array([[1.0, nu, 0.0], [nu, 1.0, 0.0], [0.0, 0.0, (1.0 - nu) / 2.0]])
    return Laminate(A=Q * h, B=np.zeros((3, 3)), D=Q * h**3 / 12.0, H=5.0 / 6.0 * G * h * np.eye(2))


def laminate(angles, ply_m: float) -> Laminate:
    plies = [Ply(material=IM7, angle_deg=a, thickness_m=ply_m) for a in angles]
    A, B, D = abd_matrices(plies)
    H = shear_stiffness_of_plies(plies, [ply_shear_moduli((IM7.G12, IM7.E2 / 3.0), a) for a in angles])
    return Laminate(A=A, B=B, D=D, H=H)


def grid(n: int, m: int, point):
    """Nodes point(i / n, j / m) and the quadrilaterals between them, with the index of node (i, j)."""
    index = lambda i, j: i * (m + 1) + j  # noqa: E731
    nodes = np.array([point(i / n, j / m) for i in range(n + 1) for j in range(m + 1)], dtype=float)
    elements = np.array([[index(i, j), index(i + 1, j), index(i + 1, j + 1), index(i, j + 1)] for i in range(n) for j in range(m)])
    return nodes, elements, index


def outward(nodes: np.ndarray, elements: np.ndarray, centre_of) -> np.ndarray:
    """The elements listed counterclockwise about the normal pointing away from `centre_of(element centres)`."""
    corners = nodes[elements]
    normal = np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1])
    away = corners.mean(axis=1) - centre_of(corners.mean(axis=1))
    return np.where((np.einsum("ki,ki->k", normal, away) < 0.0)[:, None], elements[:, ::-1], elements)


# ------------------------------------------------------------------------------------------------------------------------- the element

WARPED = np.array([[0.0, 0.0, 0.5e-3], [0.1, 0.01, -0.5e-3], [0.12, 0.06, 0.5e-3], [-0.01, 0.05, -0.5e-3]])


def one_element(section: Laminate) -> FacetShell:
    nodes = WARPED @ TURN.T + np.array([0.3, -0.2, 1.0])
    return FacetShell(nodes=nodes, elements=np.array([[0, 1, 2, 3]]), section_of=np.array([0]), sections=(section,), reference=TURN[:, 0])


@pytest.mark.parametrize("section", [isotropic(70e9, 0.3, 1e-3), laminate([0, 45, 90], 0.2e-3)], ids=["isotropic", "unsymmetric"])
def test_a_warped_element_in_space_is_symmetric_with_exactly_six_rigid_motions(section):
    shell = one_element(section)
    k = element_stiffness_facet(shell, np.array([0]), element_frames(shell))[0]
    assert np.abs(k - k.T).max() < 1e-14 * np.abs(k).max()
    eigenvalues = np.linalg.eigvalsh(k)
    assert int(np.sum(np.abs(eigenvalues) < 1e-9 * eigenvalues.max())) == 6  # three translations and three rotations, no spurious mode
    for axis in range(3):  # each translation and each rigid rotation about the global axes, the rotation dofs turning with it
        moved = np.zeros((4, DOFS))
        moved[:, axis] = 1e-3
        assert np.abs(k @ moved.ravel()).max() < 1e-14 * np.abs(k).max()
        turned = np.zeros((4, DOFS))
        theta = np.eye(3)[axis] * 1e-3
        turned[:, :3], turned[:, 3:] = np.cross(theta, shell.nodes), theta
        assert np.abs(k @ turned.ravel()).max() < 1e-14 * np.abs(k).max()


def test_an_element_frame_takes_the_reference_direction_onto_its_plane():
    frames = element_frames(one_element(isotropic(70e9, 0.3, 1e-3)))
    e1, e2, e3 = frames.rotation[0]
    assert e3 == pytest.approx(TURN[:, 2], abs=0.02)  # the warped element's normal stays near the plane it was drawn in
    assert e1 @ e3 == pytest.approx(0.0, abs=1e-15) and np.cross(e3, e1) == pytest.approx(e2, abs=1e-15)
    assert frames.heights[0] == pytest.approx(frames.heights[0, 0] * np.array([1, -1, 1, -1]), abs=1e-15)  # +h, -h, +h, -h off the plane


def test_a_too_warped_element_and_a_reference_along_the_normal_are_refused():
    section = isotropic(70e9, 0.3, 1e-3)
    bent = WARPED * np.array([1.0, 1.0, 40.0])  # corners 20 mm off a plane whose shorter diagonal is 117 mm
    with pytest.raises(KernelError, match="warped"):
        element_frames(FacetShell(bent, np.array([[0, 1, 2, 3]]), np.array([0]), (section,), np.array([1.0, 0, 0])))
    with pytest.raises(KernelError, match="along its normal"):
        element_frames(FacetShell(WARPED, np.array([[0, 1, 2, 3]]), np.array([0]), (section,), np.array([0.0, 0, 1.0])))


def test_a_pressure_pushes_against_the_normal_and_a_traction_adds_up_to_its_force():
    shell = one_element(isotropic(70e9, 0.3, 1e-3))
    frames = element_frames(shell)
    area = 0.5 * np.linalg.norm(np.cross(shell.nodes[2] - shell.nodes[0], shell.nodes[3] - shell.nodes[1]))
    f = facet_pressure_loads(shell, np.array([2.0e3]))
    assert f[:, :3].sum(axis=0) == pytest.approx(-2.0e3 * area * frames.rotation[0, 2], rel=1e-12)
    assert np.abs(f[:, 3:]).max() == 0.0
    g = facet_traction_loads(shell, np.array([[0.0, 0.0, -90.0]]))
    assert g[:, :3].sum(axis=0) == pytest.approx([0.0, 0.0, -90.0 * area], rel=1e-12, abs=1e-12)


# ---------------------------------------------------------------------------------------------------------------- flat, in the plane

def facet_of_deck(deck):
    """The flat kernel's mesh, holds and loads as a facet shell in the plane z = 0 with x as every element's laminate axis."""
    mesh = mesh_from_deck(deck, shell=True)
    dofmap = constraint_map_shell(deck, mesh)
    assert (dofmap.representative == np.arange(dofmap.representative.size)).all()  # no couplings in these decks
    n = mesh.node_count
    forces = np.zeros((n, DOFS))
    forces[:, :5] = dofmap.loads.reshape(n, 5)
    sections = tuple(Laminate(s.A, s.B, s.D, s.H) for s in mesh.sections)
    shell = FacetShell(np.column_stack([mesh.xy, np.zeros(n)]), mesh.connectivity, mesh.element_section, sections, np.array([1.0, 0.0, 0.0]))
    return mesh, shell, {divmod(r, 5): value for r, value in dofmap.prescribed.items()}, forces


SHELL_CASES = [path for path in sorted(CASES.glob("*.toml"))
               if needs_shell(read_deck((CASES / tomllib.loads(path.read_text())["mesh"]["deck"]).resolve(), "mm-MPa"))]


@pytest.mark.parametrize("path", SHELL_CASES, ids=[path.stem for path in SHELL_CASES])
def test_every_flat_shell_case_is_the_flat_kernels_answer(path):
    """Each committed case the flat kernel solves (Navier plates, the cantilever strip, the bending patch) gives the same
    displacements, rotations and moments in the plane: the element in its own axes is the flat shell's, and the drilling rotation of
    a flat sheet carries nothing."""
    case = tomllib.loads(path.read_text())
    deck = read_deck((CASES / case["mesh"]["deck"]).resolve(), case["units"])
    mesh, shell, held, forces = facet_of_deck(deck)
    flat = solve_shell(deck, mesh)
    ours = solve_facet(shell, held, forces)
    assert np.abs(ours.displacement[:, :5] - flat.displacement).max() <= 1e-9 * np.abs(flat.displacement).max()
    assert np.abs(ours.moment - flat.moment).max() <= 1e-9 * np.abs(flat.moment).max()
    assert np.abs(ours.displacement[:, 5]).max() <= 1e-12 * np.abs(flat.displacement).max()


def test_a_sheet_pulled_in_its_plane_beside_a_hole_reads_the_membrane_kernels_stresses(monkeypatch):
    """The Kirsch case's plate (`open-hole-isotropic-kirsch`), its bending dofs held, on the membrane kernel's own bilinear element (the
    incompatible modes off): the drilling penalty ties the drilling rotation to the membrane's own rotation, so it stiffens the sheet
    by a little; at `DRILLING` the section forces stay within 1e-4 of the membrane kernel's on 7,056 elements (2.3e-5 measured). With
    the modes on, the element is another one and reads within 0.7 % of it (0.61 % measured, at the hole)."""
    case = tomllib.loads((CASES / "open-hole-isotropic-kirsch.toml").read_text())
    deck = read_deck((CASES / case["mesh"]["deck"]).resolve(), case["units"])
    membrane_mesh = mesh_from_deck(deck)
    dofmap = constraint_map(deck, membrane_mesh)
    assert (dofmap.representative == np.arange(dofmap.representative.size)).all()
    reference = solve_membrane(deck, membrane_mesh)
    mesh = mesh_from_deck(deck, shell=True)
    n = mesh.node_count
    held = {divmod(r, 2): value for r, value in dofmap.prescribed.items()}
    held.update({(i, d): 0.0 for i in range(n) for d in (2, 3, 4)})
    forces = np.zeros((n, DOFS))
    forces[:, :2] = dofmap.loads.reshape(n, 2)
    sections = tuple(Laminate(s.A, s.B, s.D, s.H) for s in mesh.sections)
    sheet = FacetShell(np.column_stack([mesh.xy, np.zeros(n)]), mesh.connectivity, mesh.element_section, sections, np.array([1.0, 0.0, 0.0]))
    largest = np.abs(reference.section_force).max()
    assert np.abs(solve_facet(sheet, held, forces).section_force - reference.section_force).max() <= 0.007 * largest
    monkeypatch.setattr(facet_shell, "INCOMPATIBLE", False)
    ours = solve_facet(sheet, held, forces)
    assert np.abs(ours.section_force - reference.section_force).max() <= 1e-4 * largest
    assert np.abs(ours.displacement[:, :2] - reference.displacement).max() <= 1e-5 * np.abs(reference.displacement).max()


QUASI_WEB, CROSS_WEB, ANGLE_WEB = ([45, 0, -45, 90, 90, -45, 0, 45], [0, 90, 0, 90, 90, 0, 90, 0], [45, -45, 45, -45, -45, 45, -45, 45])


def bent_web(angles, across: int, couple: float = 10.0) -> tuple[np.ndarray, np.ndarray]:
    """A web 200 mm long and 20 mm deep in its own plane, of IM7 plies 0.18288 mm thick, held at its end x = 0 along x (and at one corner
    across) and bent by a couple at its other end, the force per unit depth N_x = 12 M y / h^3 put on its nodes consistently: square
    elements, `across` of them through the depth. Answers the far end's nodes' movement across the web, and that of elasticity's pure
    bending, v = -kappa x^2 / 2 + (a12 / a11) kappa (y^2 - h^2 / 4) / 2 with kappa = 12 a11 M / h^3 (a = A^-1; the laminates are
    balanced, so a16 = 0)."""
    L, h = 0.2, 0.02
    section = laminate(angles, 0.18288e-3)
    along = round(across * L / h)
    nodes, elements, index = grid(along, across, lambda a, b: (L * a, h * (b - 0.5), 0.0))
    shell = FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (section,), np.array([1.0, 0.0, 0.0]))
    held = {(k, d): 0.0 for k in range(len(nodes)) for d in (2, 3, 4)}
    held.update({(index(0, j), 0): 0.0 for j in range(across + 1)})
    held[(index(0, 0), 1)] = 0.0
    forces = np.zeros((len(nodes), DOFS))
    y = nodes[[index(along, j) for j in range(across + 1)], 1]
    q = 12.0 * couple * y / h**3
    for j in range(across):
        span = y[j + 1] - y[j]
        forces[index(along, j), 0] += span * (2 * q[j] + q[j + 1]) / 6
        forces[index(along, j + 1), 0] += span * (q[j] + 2 * q[j + 1]) / 6
    far = solve_facet(shell, held, forces).displacement[[index(along, j) for j in range(across + 1)], 1]
    a = np.linalg.inv(section.A)
    kappa = 12.0 * a[0, 0] * couple / h**3
    return far, -kappa * L**2 / 2 + a[0, 1] / a[0, 0] * kappa * (y**2 - h**2 / 4) / 2


@pytest.mark.parametrize("angles", [QUASI_WEB, CROSS_WEB, ANGLE_WEB], ids=["quasi-isotropic", "cross-ply", "angle-ply"])
def test_a_web_bent_in_its_own_plane_is_read_at_one_element_across(monkeypatch, angles):
    """The incompatible modes bend a rectangle in its plane as elasticity does: one element across reads the far end within 0.6 % and
    two within 0.2 % (0.53 % and 0.14 % measured, on the [+-45] web, all of it the drilling penalty: at a thousandth of it, 0.06 %). The
    bilinear membrane alone, two elements across, read the [+-45] web 52 % stiff, the quasi-isotropic 11 % and the cross-ply 1.4 %."""
    for across, within in ((1, 0.006), (2, 0.002)):
        far, exact = bent_web(angles, across)
        assert far == pytest.approx(exact, rel=within)
    monkeypatch.setattr(facet_shell, "INCOMPATIBLE", False)
    far, exact = bent_web(angles, 2)
    assert np.abs(far / exact).max() < 0.99


def test_the_membrane_passes_the_patch_test_on_distorted_elements(monkeypatch):
    """A sheet of five distorted elements whose boundary nodes are moved by a linear field, u = 1e-3 x + 2e-4 y, v = -3e-4 x + 5e-4 y:
    the inner nodes follow the field and every element carries its constant strain to 1e-9, so the incompatible modes, with Taylor's
    correction, add no strain of their own where the strain is constant (Taylor, Beresford and Wilson, 1976). Without the correction
    they do, and the inner nodes miss the field."""
    nodes = np.array([[0.0, 0.0, 0.0], [0.24, 0.0, 0.0], [0.24, 0.12, 0.0], [0.0, 0.12, 0.0],
                      [0.04, 0.02, 0.0], [0.18, 0.03, 0.0], [0.16, 0.08, 0.0], [0.08, 0.08, 0.0]])
    elements = np.array([[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 6, 7]])
    shell = FacetShell(nodes, elements, np.zeros(5, dtype=int), (laminate([0, 45, -45, 90], 0.25e-3),), np.array([1.0, 0.0, 0.0]))
    field = lambda x, y: (1e-3 * x + 2e-4 * y, -3e-4 * x + 5e-4 * y)  # noqa: E731
    held = {(k, d): 0.0 for k in range(8) for d in (2, 3, 4)}
    for k in range(4):
        u, v = field(*nodes[k, :2])
        held.update({(k, 0): u, (k, 1): v})
    solved = solve_facet(shell, held)
    inner = np.array([field(*nodes[k, :2]) for k in range(4, 8)])
    assert solved.displacement[4:, :2] == pytest.approx(inner, rel=1e-9, abs=1e-15)
    strain = facet_states(shell, solved.displacement, IN_PLANE)[0]  # at the Gauss points, where the modes' strain is not zero
    assert strain == pytest.approx(np.tile([1e-3, 5e-4, 2e-4 - 3e-4], (5, 4, 1)), rel=1e-9, abs=1e-15)
    monkeypatch.setattr(facet_shell, "TAYLOR", False)  # Wilson's modes as they were first written fail it
    assert np.abs(solve_facet(shell, held).displacement[4:, :2] - inner).max() > 1e-3 * np.abs(inner).max()


# --------------------------------------------------------------------------------------------------------------- curved, in space

def scordelis_lo(n: int) -> float:
    """MacNeal and Harder's Scordelis-Lo roof (Finite Elem. Anal. Des. 1, 1985, 3-20): a cylindrical roof, R 25, length 50, half-angle
    40 degrees, t 0.25, E 4.32e8, nu 0, its own weight 90 per unit area, its curved ends on diaphragms (u_y = u_z = 0), its straight edges
    free; a quarter of it by symmetry. Answers the free edge's middle's sag, 0.3024 in their table."""
    R, L, phi = 25.0, 50.0, math.radians(40.0)
    nodes, elements, index = grid(n, n, lambda a, b: (L / 2 * a, R * math.sin(phi * b), R * math.cos(phi * b)))
    elements = outward(nodes, elements, lambda c: c * np.array([1.0, 0.0, 0.0]))
    shell = FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (isotropic(4.32e8, 0.0, 0.25),), np.array([1.0, 0.0, 0.0]))
    held = {}
    for k, (x, y, _) in enumerate(nodes):
        if abs(x) < 1e-9:
            held.update({(k, 0): 0.0, (k, 4): 0.0, (k, 5): 0.0})  # symmetry about the plane x = 0
        if abs(y) < 1e-9:
            held.update({(k, 1): 0.0, (k, 3): 0.0, (k, 5): 0.0})  # symmetry about the plane y = 0
        if abs(x - L / 2) < 1e-9:
            held.update({(k, 1): 0.0, (k, 2): 0.0})  # the diaphragm
    weight = np.zeros((len(elements), 3))
    weight[:, 2] = -90.0
    return -float(solve_facet(shell, held, traction=weight).displacement[index(0, n), 2])


def hemisphere(n: int) -> float:
    """MacNeal and Harder's pinched hemisphere with an 18 degree hole at its top: R 10, t 0.04, E 6.825e7, nu 0.3, two pairs of opposite
    forces of 2 on its equator; a quarter of it by symmetry, so 1 each. Answers the loaded point's movement along its force, 0.094."""
    R, top = 10.0, math.radians(18.0)
    nodes, elements, index = grid(n, n, lambda a, b: (R * math.sin(top + a * (math.pi / 2 - top)) * math.cos(b * math.pi / 2),
                                                      R * math.sin(top + a * (math.pi / 2 - top)) * math.sin(b * math.pi / 2),
                                                      R * math.cos(top + a * (math.pi / 2 - top))))
    elements = outward(nodes, elements, lambda c: 0.0 * c)
    shell = FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (isotropic(6.825e7, 0.3, 0.04),), np.array([0.0, 0.0, 1.0]))
    held = {}
    for k, (x, y, _) in enumerate(nodes):
        if abs(y) < 1e-9:
            held.update({(k, 1): 0.0, (k, 3): 0.0, (k, 5): 0.0})
        if abs(x) < 1e-9:
            held.update({(k, 0): 0.0, (k, 4): 0.0, (k, 5): 0.0})
    held[(index(n, 0), 2)] = 0.0  # the one vertical hold
    forces = np.zeros((len(nodes), DOFS))
    forces[index(n, 0), 0], forces[index(n, n), 1] = 1.0, -1.0
    return float(solve_facet(shell, held, forces).displacement[index(n, 0), 0])


def test_the_scordelis_lo_roof_converges_to_its_reference():
    """0.3024 within 1.5 % at 16 by 16 elements on the quarter and within 1 % at 32 by 32 (0.998 and 0.997 measured; 0.989 and 0.995 on
    the bilinear membrane)."""
    assert scordelis_lo(16) == pytest.approx(0.3024, rel=0.015)
    assert scordelis_lo(32) == pytest.approx(0.3024, rel=0.01)


def test_the_pinched_hemisphere_converges_to_its_reference():
    """0.094 within 1.5 % at 16 by 16 and within 1 % at 32 by 32 (0.990 and 0.994 measured). A shell whose drilling rotation were tied
    with the whole of A66 read 0.67 at 8 by 8: the penalty's size is why `DRILLING` is a hundredth."""
    assert hemisphere(16) == pytest.approx(0.094, rel=0.015)
    assert hemisphere(32) == pytest.approx(0.094, rel=0.01)


def tube(section: Laminate, R: float, xs: np.ndarray, around: int, quarter: bool):
    """A tube along x of radius R through the stations xs, `around` elements round the whole of it or round a quarter of it."""
    span = math.pi / 2 if quarter else 2 * math.pi
    ring = [(R * math.cos(span * j / around), R * math.sin(span * j / around)) for j in range(around + (1 if quarter else 0))]
    m = len(ring)
    nodes = np.array([(x, y, z) for x in xs for (y, z) in ring])
    index = lambda i, j: i * m + (j % m)  # noqa: E731
    elements = np.array([[index(i, j), index(i + 1, j), index(i + 1, j + 1), index(i, j + 1)] for i in range(len(xs) - 1) for j in range(around)])
    elements = outward(nodes, elements, lambda c: c * np.array([1.0, 0.0, 0.0]))
    return FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (section,), np.array([1.0, 0.0, 0.0])), index, m


def test_a_laminated_tube_under_pressure_and_its_end_load_carries_them_as_laminate_theory_does():
    """A [55/-55]s tube pressed from inside and pulled by its closed ends' load, free to swell: every element carries N_x and N_theta
    alone, no shear and no moment. The facets are chords of the circle, so each carries the hoop force p R cos(pi / m) of the polygon
    and the end load over the polygon's perimeter; both to 1e-9, and the supports carry nothing but the end load."""
    R, p, around = 0.05, 1.0e6, 64
    shell, index, m = tube(laminate([55, -55, -55, 55], 0.25e-3), R, np.linspace(0.0, 0.2, 21), around, quarter=False)
    held = {(index(0, j), 0): 0.0 for j in range(m)}
    held.update({(index(0, 0), 2): 0.0, (index(0, around // 2), 2): 0.0, (index(0, around // 4), 1): 0.0})  # no rigid motion, free to swell
    forces = np.zeros((shell.node_count, DOFS))
    end = math.pi * R**2 * p
    for j in range(m):
        forces[index(20, j), 0] = end / m
    solved = solve_facet(shell, held, forces, pressure=np.full(shell.element_count, -p))  # from inside: against the outward normal's face
    perimeter = 2 * around * R * math.sin(math.pi / around)
    assert solved.section_force[:, 0] == pytest.approx(np.full(shell.element_count, end / perimeter), rel=1e-9)
    assert solved.section_force[:, 1] == pytest.approx(np.full(shell.element_count, p * R * math.cos(math.pi / around)), rel=1e-9)
    assert np.abs(solved.section_force[:, 2]).max() < 1e-9 * p * R and np.abs(solved.moment).max() < 1e-9 * p * R * 1e-3
    assert solved.reaction.sum(axis=0)[:3] == pytest.approx([-end, 0.0, 0.0], abs=1e-6 * end)


def clamped_tube_moment(section: Laminate, R: float, p: float, x: np.ndarray) -> np.ndarray:
    """M_x along a long tube clamped at x = 0 (w = psi = 0) under an inside pressure p, no axial force, by the first-order shear
    deformation theory of an axisymmetric shell: N_theta = (A22 - A12^2 / A11) w / R, M_x = D11 psi', Q_x = H11 (w' + psi),
    M_x' = Q_x and Q_x' = N_theta / R - p. Away from the end w = p R^2 / (A22 - A12^2 / A11); near it w - that = sum of C e^(lambda x) over
    the two decaying roots of D11 H11 lambda^4 - k D11 lambda^2 + k H11 = 0, k = (A22 - A12^2 / A11) / R^2. With H11 infinite it is the
    beam on an elastic foundation (Timoshenko and Woinowsky-Krieger, Section 114), M_x(0) = -p / (2 beta^2)."""
    A, D, H = section.A, section.D[0, 0], section.H[0, 0]
    k = (A[1, 1] - A[0, 1] ** 2 / A[0, 0]) / R**2
    root = np.sqrt(complex((k / H) ** 2 - 4.0 * k / D))
    roots = [-np.sqrt((k / H + sign * root) / 2.0) for sign in (1.0, -1.0)]
    roots = [r if r.real < 0 else -r for r in roots]
    psi = [H * r / (D * r * r - H) for r in roots]  # psi per unit of w's coefficient
    C = np.linalg.solve(np.array([[1.0, 1.0], psi], dtype=complex), np.array([-p / k, 0.0], dtype=complex))
    return np.real(sum(D * r * s * c * np.exp(r * x) for r, s, c in zip(roots, psi, C)))


@pytest.mark.parametrize("section", [isotropic(70e9, 0.3, 2e-3), laminate([0, 90, 90, 0], 0.5e-3)], ids=["isotropic", "cross-ply"])
def test_a_tube_clamped_at_one_end_bends_there_as_the_shear_deformable_closed_form(section):
    """R = 100 mm, 2 mm thick, 1 MPa inside, 64 facets round it (a quarter by symmetry) and 1 mm stations: M_x along the tube within
    0.5 % of the end moment everywhere (0.09 % isotropic, 0.05 % cross-ply measured; 0.3 % isotropic on the bilinear membrane). The shear-deformable end moment is 2 % (isotropic)
    and 15 % (cross-ply) below the thin-shell one, and the shell reads it."""
    R, p = 0.1, 1.0e6
    shell, _, _ = tube(section, R, np.arange(0.0, 0.2005, 1e-3), 16, quarter=True)
    held = {}
    for k, (x, y, z) in enumerate(shell.nodes):
        if abs(x) < 1e-12:
            held.update({(k, d): 0.0 for d in range(DOFS)})
        if abs(z) < 1e-12:
            held.update({(k, 2): 0.0, (k, 3): 0.0, (k, 4): 0.0})
        if abs(y) < 1e-12:
            held.update({(k, 1): 0.0, (k, 3): 0.0, (k, 5): 0.0})
    solved = solve_facet(shell, held, pressure=np.full(shell.element_count, -p))
    x = shell.nodes[shell.elements].mean(axis=1)[:, 0]
    exact = clamped_tube_moment(section, R, p, x)
    end = abs(float(clamped_tube_moment(section, R, p, np.zeros(1))[0]))
    assert np.abs(solved.moment[:, 0] - exact).max() <= 0.005 * end
    far = shell.nodes[:, 0] == pytest.approx(0.1, abs=1e-9)
    swell = np.linalg.norm(solved.displacement[far, 1:3], axis=1)
    assert swell == pytest.approx(p * R**2 / (section.A[1, 1] - section.A[0, 1] ** 2 / section.A[0, 0]), rel=2e-3)


def box_beam(along: int, across: int, turn: np.ndarray | None = None, section: Laminate | None = None, zero_turned: float = 0.0):
    """A square tube 100 mm wide on its walls' mid-lines, 2 mm thick, 2 m long, clamped at one end, 1 kN across it at the other spread
    over its two side walls' end nodes. Answers the end's mean movement along the load, and N_x at the middle of the top wall at
    half-length, turned back from `turn`. `zero_turned` states the laminate from a zero turned that many degrees in each wall from the
    tube's axis toward the wall's normal crossed with it."""
    b, t, L, P = 0.1, 2e-3, 2.0, 1000.0
    turn = np.eye(3) if turn is None else turn
    section = section or isotropic(70e9, 0.3, t)
    corners = [(-b / 2, -b / 2), (b / 2, -b / 2), (b / 2, b / 2), (-b / 2, b / 2)]
    ring = np.array([np.array(corners[k]) + (np.array(corners[(k + 1) % 4]) - np.array(corners[k])) * j / across for k in range(4) for j in range(across)])
    shell, index, m = tube(section, 1.0, np.linspace(0.0, L, along + 1), 4 * across, quarter=False)
    nodes = np.array([(x, y, z) for x in np.linspace(0.0, L, along + 1) for (y, z) in ring])
    elements = outward(nodes, shell.elements, lambda c: c * np.array([1.0, 0.0, 0.0]))
    zero = turn @ np.array([1.0, 0.0, 0.0])
    if zero_turned:
        corners = (nodes @ turn.T)[elements]
        normal = np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1])
        normal /= np.linalg.norm(normal, axis=1)[:, None]
        zero = math.cos(math.radians(zero_turned)) * zero + math.sin(math.radians(zero_turned)) * np.cross(normal, zero)
    turned = FacetShell(nodes @ turn.T, elements, shell.section_of, shell.sections, zero)
    held = {(n, d): 0.0 for n in range(m) for d in range(DOFS)}
    forces = np.zeros((len(nodes), DOFS))
    sides = [index(along, j) for j in range(m) if abs(abs(ring[j, 0]) - b / 2) < 1e-12]
    for n in sides:
        forces[n, :3] = turn @ np.array([0.0, 0.0, -P / len(sides)])
    solved = solve_facet(turned, held, forces)
    end = np.mean([turn.T @ solved.displacement[index(along, j), :3] for j in range(m)], axis=0)
    centre = nodes[elements].mean(axis=1)
    top = np.flatnonzero((np.abs(centre[:, 0] - L / 2) < L / along) & (np.abs(centre[:, 2] - b / 2) < 1e-9) & (np.abs(centre[:, 1]) < b / across))
    return -float(end[2]), float(solved.section_force[top, 0].mean())


def test_a_box_beam_bends_as_a_beam_and_reads_the_same_turned_in_space():
    """Thin-walled beam theory: I = 2 t b^3 / 3 on the mid-lines, the end's movement P L^3 / (3 E I) + P L / (G 2 b t) and the top wall's
    N_x = M (b / 2) t / I at half-length. 160 stations and 16 elements across each wall read both within 0.2 % (0.08 % and 0.01 %
    measured), and 20 stations and 2 across within 0.5 % (0.41 % and 0.03 %), the side walls bending in their own plane: the bilinear
    membrane alone read those 9.6 % and 9.3 % stiff. The same beam turned in space reads the same to 1e-9."""
    b, t, L, P, E, nu = 0.1, 2e-3, 2.0, 1000.0, 70e9, 0.3
    I = 2.0 * t * b**3 / 3.0
    for (along, across), within in (((160, 16), 0.002), ((20, 2), 0.005)):
        sag, Nx = box_beam(along, across)
        assert sag == pytest.approx(P * L**3 / (3 * E * I) + P * L / (E / (2 * (1 + nu)) * 2 * b * t), rel=within)
        assert Nx == pytest.approx(P * L / 2 * (b / 2) * t / I, rel=within)
    straight, turned = box_beam(40, 4), box_beam(40, 4, TURN)
    assert turned == pytest.approx(straight, rel=1e-9)


def thick_cross_ply(turn: np.ndarray, roll: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A [0/90/90/0] plate 100 mm square and 20 mm thick whose 0 degree direction lies 30 degrees from its edges, clamped along one edge
    and pushed across its plane at the far one, 8 by 8 elements, turned in space by `turn` and each element's corners listed from its
    `roll`-th. Answers the far corner's movement turned back, and every element's shear forces and moments, in its laminate's axes."""
    nodes, elements, index = grid(8, 8, lambda s, t: (0.1 * s, 0.1 * t, 0.0))
    reference = np.array([np.cos(np.radians(30.0)), np.sin(np.radians(30.0)), 0.0])
    shell = FacetShell(nodes @ turn.T, np.roll(elements, roll, axis=1), np.zeros(len(elements), dtype=int), (laminate([0, 90, 90, 0], 5e-3),),
                       turn @ reference)
    held = {(index(0, j), d): 0.0 for j in range(9) for d in range(DOFS)}
    forces = np.zeros((len(nodes), DOFS))
    forces[[index(8, j) for j in range(9)], :3] = turn @ np.array([0.0, 0.0, -1000.0])
    solved = solve_facet(shell, held, forces)
    return turn.T @ solved.displacement[index(8, 8), :3], solved.shear_force, solved.moment


def test_a_laminates_shear_stiffness_is_its_own_wherever_the_part_lies_and_however_its_elements_are_listed():
    """The plies' transverse shear rule is evaluated once, in the laminate's own axes, and the element's axes are those axes projected
    onto its plane (ADR-0053 amendment 7): the same thick cross-ply part turned in space, with every element's corners listed from another
    corner, moves the same and carries the same shear forces and moments to round-off."""
    corner, shear, moment = thick_cross_ply(np.eye(3), 0)
    for turn, roll in ((TURN, 0), (np.eye(3), 1), (TURN, 3)):
        c, q, m = thick_cross_ply(turn, roll)
        assert c == pytest.approx(corner, rel=1e-9, abs=1e-15)
        assert q == pytest.approx(shear, rel=1e-8, abs=1e-6 * float(np.abs(shear).max()))
        assert m == pytest.approx(moment, rel=1e-8, abs=1e-6 * float(np.abs(moment).max()))


@pytest.mark.parametrize("factor", [0.1, 10.0], ids=["tenth", "ten times"])
def test_the_curved_and_folded_answers_hardly_depend_on_the_drilling_penalty(monkeypatch, factor):
    """The drilling penalty is a numerical device: a tenth of it or ten times it moves the roof, the hemisphere and the box beam by
    0.3 % or less (0.25 % on the roof at 32 by 32, the most)."""
    roof, sphere, box = scordelis_lo(32), hemisphere(32), box_beam(40, 4)[0]
    monkeypatch.setattr(facet_shell, "DRILLING", facet_shell.DRILLING * factor)
    assert scordelis_lo(32) == pytest.approx(roof, rel=0.003)
    assert hemisphere(32) == pytest.approx(sphere, rel=0.003)
    assert box_beam(40, 4)[0] == pytest.approx(box, rel=0.003)


def test_a_fold_is_found_where_walls_meet_and_not_where_a_curved_wall_turns():
    """The elements beside the box beam's four corners are beside a fold, and its walls' others are not; no element of the pinched
    hemisphere's coarsest mesh, 8 by 8, is (its facets turn 11 degrees between neighbours, 16 across a corner)."""
    shell, index, m = tube(isotropic(70e9, 0.3, 2e-3), 1.0, np.linspace(0.0, 2.0, 11), 16, quarter=False)
    b = 0.1
    corners = [(-b / 2, -b / 2), (b / 2, -b / 2), (b / 2, b / 2), (-b / 2, b / 2)]
    ring = np.array([np.array(corners[k]) + (np.array(corners[(k + 1) % 4]) - np.array(corners[k])) * j / 4 for k in range(4) for j in range(4)])
    nodes = np.array([(x, y, z) for x in np.linspace(0.0, 2.0, 11) for (y, z) in ring])
    box = FacetShell(nodes, outward(nodes, shell.elements, lambda c: c * np.array([1.0, 0.0, 0.0])), shell.section_of, shell.sections,
                     np.array([1.0, 0.0, 0.0]))
    beside = facet_shell.fold_elements(box)
    around = np.arange(box.element_count) % 16  # the elements of a station, round the ring from a corner
    assert np.array_equal(beside, np.isin(around % 4, (0, 3)))
    R, top = 10.0, math.radians(18.0)
    nodes, elements, _ = grid(8, 8, lambda a, c: (R * math.sin(top + a * (math.pi / 2 - top)) * math.cos(c * math.pi / 2),
                                                  R * math.sin(top + a * (math.pi / 2 - top)) * math.sin(c * math.pi / 2),
                                                  R * math.cos(top + a * (math.pi / 2 - top))))
    sphere = FacetShell(nodes, outward(nodes, elements, lambda c: 0.0 * c), np.zeros(64, dtype=int), (isotropic(6.825e7, 0.3, 0.04),),
                        np.array([0.0, 0.0, 1.0]))
    assert not facet_shell.fold_elements(sphere).any()


@pytest.mark.parametrize("factor", [0.1, 10.0], ids=["tenth", "ten times"])
def test_the_curved_answers_do_not_depend_on_the_folds_grip(monkeypatch, factor):
    """The roof and the hemisphere have no fold, so the folds' grip is not in them: a tenth of it or ten times it leaves them as they
    were, to the last digit."""
    roof, sphere = scordelis_lo(16), hemisphere(16)
    monkeypatch.setattr(facet_shell, "FOLD_GRIP", facet_shell.FOLD_GRIP * factor)
    assert scordelis_lo(16) == roof and hemisphere(16) == sphere


def twisted_beam(along: int, across: int, t: float, load: str, drilling: float | None = None, arc: bool = False):
    """MacNeal and Harder's twisted beam (Finite Elements Anal. Des. 1, 1985, 3-20): 12 long, 1.1 wide, twisted 90 degrees from root to
    tip, E 29e6, nu 0.22, clamped at its root, a unit force at its tip along z (in the tip's plane) or -y (across it), spread over the
    tip's nodes. `arc` bends the same strip round a quarter circle 12 long instead (radius 7.64, the twist's rate as its curvature), its
    width along z. Answers the tip's mean movement along the force and the solution."""
    L, w = 12.0, 1.1
    if arc:
        R = 2.0 * L / math.pi
        point = lambda a, b: (R * math.cos(math.pi / 2 * a), R * math.sin(math.pi / 2 * a), (b - 0.5) * w)  # noqa: E731
    else:
        point = lambda a, b: (L * a, (b - 0.5) * w * math.cos(math.pi / 2 * a), (b - 0.5) * w * math.sin(math.pi / 2 * a))  # noqa: E731
    nodes, elements, index = grid(along, across, point)
    shell = FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (isotropic(29e6, 0.22, t),), np.array([0.0, 0.0, 1.0]) if arc
                       else np.array([1.0, 0.0, 0.0]), drilling=drilling)
    held = {(index(0, j), d): 0.0 for j in range(across + 1) for d in range(DOFS)}
    force = {"z": np.array([0.0, 0.0, 1.0]), "y": np.array([0.0, -1.0, 0.0])}[load]
    tip = [index(along, j) for j in range(across + 1)]
    forces = np.zeros((len(nodes), DOFS))
    forces[tip, :3] = force / len(tip)
    solved = solve_facet(shell, held, forces)
    return float(np.mean(solved.displacement[tip, :3] @ force)), solved


def test_a_firmer_tie_moves_a_solution_by_no_more_than_its_share_bounds_and_a_flat_plate_not_at_all():
    """`tie_share` (Section 20.11): with no solve, the most a firmer drilling tie can move a solution, in the energy norm. On a
    strip kinked by 5 degrees at its middle, a joint the fold finder does not see, clamped at one end and pushed across and out of
    its plane at the other, the tie works: solved again with the tie five times firmer the strip moves by less than the bound. On a
    flat plate bent by a pressure the tie holds nothing, the bound is round-off, and the plate solved again is the same plate."""
    firmer = 5.0 * facet_shell.DRILLING

    def kinked(drilling):
        rise = math.tan(math.radians(5.0))
        nodes, elements, index = grid(16, 4, lambda a, b: (0.2 * a, 0.05 * b, rise * abs(0.2 * a - 0.1)))
        shell = FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (isotropic(70e9, 0.3, 2e-3),), np.array([1.0, 0.0, 0.0]),
                           drilling=drilling)
        tip = [index(16, j) for j in range(5)]
        forces = np.zeros((len(nodes), DOFS))
        forces[tip, 1], forces[tip, 2] = 10.0 / len(tip), 3.0 / len(tip)
        return solve_facet(shell, {(index(0, j), d): 0.0 for j in range(5) for d in range(DOFS)}, forces)

    base, again = kinked(None), kinked(firmer)
    assert not facet_shell.fold_elements(base.shell).any(), "a kink under the fold finder's 20 degrees"
    K = facet_shell.assemble_facet(base.shell)
    u, du = base.displacement.ravel(), (again.displacement - base.displacement).ravel()
    moved = math.sqrt(float(du @ (K @ du)) / float(u @ (K @ u)))
    bound = facet_shell.tie_share(base, firmer)
    assert 1e-3 < moved <= bound * (1 + 1e-9) and bound < 0.01, (moved, bound)
    assert facet_shell.tie_share(base, facet_shell.DRILLING) == 0.0, "the tie as solved gains nothing"

    nodes, elements, index = grid(8, 6, lambda a, b: (0.3 * a, 0.2 * b, 0.0))
    held = {(index(i, j), d): 0.0 for i in range(9) for j in range(7) if i in (0, 8) or j in (0, 6) for d in range(DOFS)}
    plates = [solve_facet(FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (laminate([0, 45, -45, 90, 90, -45, 45, 0], 0.125e-3),),
                                     np.array([1.0, 0.0, 0.0]), drilling=drilling), held, pressure=np.full(len(elements), 2.0e3))
              for drilling in (None, firmer)]
    assert facet_shell.tie_share(plates[0], firmer) < 1e-12
    assert np.abs(plates[1].displacement - plates[0].displacement).max() < 1e-9 * np.abs(plates[0].displacement).max()


def stored_twice(solved) -> float:
    """Twice the strain energy of a solution, the sum of its elements' stretching, bending and shear at their centres times their area."""
    corners = solved.shell.nodes[solved.shell.elements]
    area = 0.5 * np.linalg.norm(np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1]), axis=1)
    return float((((solved.strain * solved.section_force).sum(axis=1) + (solved.curvature * solved.moment).sum(axis=1)
                   + (solved.shear_strain * solved.shear_force).sum(axis=1)) * area).sum())


def test_the_tie_inside_a_wall_whose_normal_turns_lets_it_go_soft_as_estimated(monkeypatch):
    """Where a wall's normal turns along it, the drilling tie enters its bending as a stiffness that stays as the elements shrink
    (Section 19.3), so the wall reads soft by about D k^2 / gamma: with the tie at DRILLING everywhere (its curved raise held at the
    base), MacNeal and Harder's twisted beam 0.32 thick (t k = 0.042) reads 3.29 % softer than with one a hundred times firmer at 48 by
    8 elements, and `tie_softening` estimates 3.17 % (within 5 %); quadratic bricks read the beam within 0.05 % of the published values,
    the firm tie's side. The same strip round a quarter circle pushed along its axis lets go 0.95 % (about 1.0 % measured refined), and
    pushed out from its centre, bending only along its curve, nothing; the thin twisted beam (0.0032) nothing either."""
    monkeypatch.setattr(facet_shell, "CURVED_TIE_MOST", facet_shell.DRILLING)
    shipped, solved = twisted_beam(48, 8, 0.32, "z")
    firm, _ = twisted_beam(48, 8, 0.32, "z", drilling=1.0)
    estimate = facet_shell.tie_softening(solved).sum() / stored_twice(solved)
    assert shipped / firm - 1.0 == pytest.approx(0.0329, abs=0.0005)
    assert estimate == pytest.approx(shipped / firm - 1.0, rel=0.05)
    _, along = twisted_beam(48, 8, 0.32, "z", arc=True)
    _, across = twisted_beam(48, 8, 0.32, "y", arc=True)
    _, thin = twisted_beam(48, 8, 0.0032, "z")
    assert facet_shell.tie_softening(along).sum() / stored_twice(along) == pytest.approx(0.0095, abs=0.0005)
    assert facet_shell.tie_softening(across).sum() / stored_twice(across) < 1e-4
    assert facet_shell.tie_softening(thin).sum() / stored_twice(thin) < 1e-4


def test_the_tie_raised_where_a_wall_curves_lets_go_a_tenth_as_much():
    """ADR-0182 amendment 15. Inside a curved wall the tie is raised until what it lets go, about rotational_mean(D) k^2 / gamma, is
    CURVED_TIE_SHARE of the membrane's shear_mean(A) (Section 19.3): the twisted beam 0.32 thick then reads 0.42 % softer than with the
    firm tie at 48 by 8 (3.29 % at DRILLING), `tie_softening` estimating it within 10 % (6 % measured), and the quarter circle pushed
    along its axis lets go 0.13 % (0.95 %); what let go nothing still lets go nothing."""
    shipped, solved = twisted_beam(48, 8, 0.32, "z")
    firm, _ = twisted_beam(48, 8, 0.32, "z", drilling=1.0)
    estimate = facet_shell.tie_softening(solved).sum() / stored_twice(solved)
    assert shipped / firm - 1.0 == pytest.approx(0.0042, abs=0.0005)
    assert estimate == pytest.approx(shipped / firm - 1.0, rel=0.1)
    _, along = twisted_beam(48, 8, 0.32, "z", arc=True)
    _, across = twisted_beam(48, 8, 0.32, "y", arc=True)
    _, thin = twisted_beam(48, 8, 0.0032, "z")
    assert facet_shell.tie_softening(along).sum() / stored_twice(along) == pytest.approx(0.0013, abs=0.0003)
    assert facet_shell.tie_softening(across).sum() / stored_twice(across) < 1e-4
    assert facet_shell.tie_softening(thin).sum() / stored_twice(thin) < 1e-4


def tie_shares(shell: FacetShell) -> np.ndarray:
    """Each element's tie over shear_mean(A) of its laminate."""
    everyone = np.arange(shell.element_count)
    A, _, D, _ = facet_shell.facet_sections(shell, everyone)
    return facet_shell.drilling_tie(shell, everyone, A, D, np.ones(shell.element_count)) / facet_shell.shear_mean(A)


def test_the_tie_is_raised_only_where_a_wall_curves_and_never_past_its_ceilings():
    """ADR-0182 amendment 15. A flat wall keeps DRILLING exactly (k = 0); in a curved one the raise stays between DRILLING and the
    smaller of CURVED_TIE_MOST and CURVED_TIE_TURN / turn^2, turn the angle between neighbouring elements' normals, so a coarse facet is
    not locked against its own turn: the twisted beam at 12 by 2 (7.5 degrees between elements) is held by that turn's ceiling, at 96
    by 16 it is raised to what its curvature asks."""
    plate, cells, _ = grid(8, 4, lambda a, b: (0.6 * a, 0.3 * b, 0.0))
    flat = FacetShell(plate, cells, np.zeros(len(cells), dtype=int), (laminate([45, -45, 0, 90], 0.25e-3),), np.array([1.0, 0.0, 0.0]))
    assert (facet_shell.element_bends(flat)[0] == 0.0).all() and (tie_shares(flat) == facet_shell.DRILLING).all()
    for along, across in ((12, 2), (96, 16)):
        _, solved = twisted_beam(along, across, 0.32, "z")
        share = tie_shares(solved.shell)
        k, turn = facet_shell.element_bends(solved.shell)
        ceiling = np.minimum(facet_shell.CURVED_TIE_MOST, facet_shell.CURVED_TIE_TURN / turn**2)
        A, _, D, _ = facet_shell.facet_sections(solved.shell, np.arange(solved.shell.element_count))
        need = facet_shell.rotational_mean(D) * k**2 / (facet_shell.CURVED_TIE_SHARE * facet_shell.shear_mean(A))
        assert (share >= facet_shell.DRILLING).all() and (share <= np.maximum(facet_shell.DRILLING, ceiling) * (1 + 1e-12)).all()
        assert share.max() > facet_shell.DRILLING
        assert np.allclose(share, np.clip(need, facet_shell.DRILLING, np.maximum(facet_shell.DRILLING, ceiling)), rtol=1e-12)
        if along == 12:
            assert np.allclose(share[need > ceiling], ceiling[need > ceiling], rtol=1e-12) and (need > ceiling).any()


def test_a_fold_holds_the_same_plies_alike_however_their_zero_is_stated():
    """The fold's grip is the rotational mean of the bending stiffness (`facet_shell.rotational_mean`), so the same plies stated from two
    zeros give one answer: a box beam of [0/90/90/0] walls two elements across, every element beside a fold, and the same plies stated
    from a zero turned 45 degrees in each wall ([-45/45/45/-45]) sag the same to 1e-9 (4e-12 measured), where (D11 + D22) / 2, 1.7 times
    larger as first stated, read them 4e-8 apart. The second laminate's transverse shear stiffness is the first's turned as a tensor:
    the plies' rule for it is read along the stated axes (Section 19.3)."""
    first = laminate([0, 90, 90, 0], 0.5e-3)
    stated = laminate([-45, 45, 45, -45], 0.5e-3)
    c = s = math.sqrt(0.5)
    turn = np.array([[c, -s], [s, c]])
    second = Laminate(A=stated.A, B=stated.B, D=stated.D, H=turn.T @ first.H @ turn)
    assert facet_shell.rotational_mean(first.D) == pytest.approx(facet_shell.rotational_mean(second.D), rel=1e-12)
    assert box_beam(20, 2, section=second, zero_turned=45.0)[0] == pytest.approx(box_beam(20, 2, section=first)[0], rel=1e-9)


def curved_panel(section: Laminate, zero_turned: float = 0.0) -> tuple[float, float]:
    """A cylindrical panel 2 mm thick on a radius of 40 mm (t/R 0.05), a 60 degree arc as long as it is wide, 16 by 16 elements, one
    straight edge (along the axis) clamped and 1 N along the axis spread over the other, so the panel bends in its own curved plane.
    Its zero lies along the axis, or turned `zero_turned` degrees
    toward the hoop in every element. Answers the loaded edge's mean movement along the axis and what the tie inside it lets go over
    twice the strain energy (`facet_shell.tie_softening`)."""
    R, n = 0.04, 16
    span = math.pi / 3.0
    nodes, elements, index = grid(n, n, lambda a, b: (R * span * a, R * math.sin(span * (b - 0.5)), R * math.cos(span * (b - 0.5))))
    centre = nodes[elements].mean(axis=1)
    hoop = np.stack([np.zeros(len(centre)), centre[:, 2], -centre[:, 1]], axis=1)
    hoop /= np.linalg.norm(hoop, axis=1)[:, None]
    c, s = math.cos(math.radians(zero_turned)), math.sin(math.radians(zero_turned))
    shell = FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (section,), c * np.array([1.0, 0.0, 0.0]) + s * hoop)
    held = {(index(i, 0), d): 0.0 for i in range(n + 1) for d in range(DOFS)}
    forces = np.zeros((len(nodes), DOFS))
    for i in range(n + 1):
        forces[index(i, n), 0] = (0.5 if i in (0, n) else 1.0) / n
    solved = solve_facet(shell, held, forces)
    return float(np.mean([solved.displacement[index(i, n), 0] for i in range(n + 1)])), facet_shell.tie_softening(solved).sum() / stored_twice(solved)


def test_the_tie_inside_a_curved_wall_holds_the_same_plies_alike_however_their_zero_is_stated(monkeypatch):
    """ADR-0182 amendment 13. The tie inside a wall is DRILLING times the laminate's in-plane shear stiffness averaged over every direction
    in its plane (`facet_shell.shear_mean`), so a curved panel of [0/90/0/90]s plies, its zero along the axis, and the same plies stated
    as [-45/45/-45/45]s from a zero turned 45 degrees toward the hoop move the same to 1e-9 (5e-13 measured), and the tie lets go the
    same of them, 0.019 % with its curved raise (amendment 15, which reads the same invariants) and 0.16 % at DRILLING. A66 itself, eight
    times smaller as first stated, read them 0.63 % apart at DRILLING. The second laminate's transverse shear stiffness is the first's
    turned as a tensor: the plies' rule for it is read along the stated axes (Section 19.3)."""
    first = laminate([0, 90, 0, 90, 90, 0, 90, 0], 0.25e-3)
    stated = laminate([-45, 45, -45, 45, 45, -45, 45, -45], 0.25e-3)
    c = s = math.sqrt(0.5)
    turn = np.array([[c, -s], [s, c]])
    second = Laminate(A=stated.A, B=stated.B, D=stated.D, H=turn.T @ first.H @ turn)
    assert facet_shell.shear_mean(first.A) == pytest.approx(facet_shell.shear_mean(second.A), rel=1e-12)
    assert facet_shell.shear_mean(first.A) == pytest.approx(4.8 * first.A[2, 2], rel=0.1)
    (moved, let_go), (moved_turned, let_go_turned) = curved_panel(first), curved_panel(second, zero_turned=45.0)
    assert moved_turned == pytest.approx(moved, rel=1e-9)
    assert let_go_turned == pytest.approx(let_go, rel=1e-6) and let_go == pytest.approx(0.00019, abs=0.00003)
    monkeypatch.setattr(facet_shell, "CURVED_TIE_MOST", facet_shell.DRILLING)
    (moved, let_go), (moved_turned, let_go_turned) = curved_panel(first), curved_panel(second, zero_turned=45.0)
    assert moved_turned == pytest.approx(moved, rel=1e-9)
    assert let_go_turned == pytest.approx(let_go, rel=1e-6) and let_go == pytest.approx(0.0016, abs=0.0001)
    monkeypatch.setattr(facet_shell, "shear_mean", lambda M: M[..., 2, 2])  # the tie as first stated, A66 in the stated axes
    assert curved_panel(first)[0] / curved_panel(second, zero_turned=45.0)[0] - 1.0 == pytest.approx(0.0063, abs=0.0005)


def strip_sway(across: int, section: Laminate) -> float:
    """A strip 600 mm long and 60 mm wide, 20 elements along and `across` across, bent across its width only (cylindrical bending): one
    long edge held, the other moved 1 mm out of the strip's plane, both edges' rotations held, the in-plane movements and the rotation
    about the width held everywhere. Answers the moved edge's force per metre of length at mid-length over that of Timoshenko's strip,
    12 D22 / b^3 / (1 + 12 D22 / (H22 b^2)) a metre, less one."""
    L, b, along, moved = 0.6, 0.06, 20, 1e-3
    nodes, elements, index = grid(along, across, lambda s, t: (L * s, b * t, 0.0))
    shell = FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (section,), np.array([1.0, 0.0, 0.0]))
    held = {(k, d): 0.0 for k in range(len(nodes)) for d in (0, 1, 4, 5)}
    for i in range(along + 1):
        held.update({(index(i, 0), 2): 0.0, (index(i, 0), 3): 0.0, (index(i, across), 2): moved, (index(i, across), 3): 0.0})
    force = solve_facet(shell, held).reaction[index(along // 2, across), 2] / (L / along) / moved
    D22, H22 = section.D[1, 1], section.H[1, 1]
    return force / (12.0 * D22 / b**3 / (1.0 + 12.0 * D22 / (H22 * b**2))) - 1.0


@pytest.mark.parametrize("angles", [[45, -45, -45, 45], [60, -60, -60, 60], [0, 90, 90, 0], [30, 90, 30, 45, 90, 45, 90, 90, 45, 90, 45, 30, 90, 30]],
                         ids=["+-45", "+-60", "cross-ply", "unbalanced"])
def test_a_strip_bent_across_its_width_is_stiff_by_at_most_one_over_n_squared_less_one(angles):
    """A wall bent across its span, as a closed box's walls are when it racks (Section 20.10), bends there as a beam of n linear elements
    with one shear strain each: against a sway of one edge with both edges' rotations held, 1 / (n^2 - 1) stiff, 6.7 % at the 4 elements
    across the size rule gives (`ACROSS_NARROWEST`) and 0.23 % at 21 (`ACROSS_OURS`), the fewest under a quarter of the 1 % pass mark. The
    strips read 80 to 100 % of that, never more (6.43 to 6.66 % at 4 and 0.194 to 0.227 % at 21 measured, the unbalanced laminate's and
    the [+-45]'s the least); an isotropic strip reads the law within a thousandth of itself."""
    plies = laminate(angles, 0.18288e-3)
    for across in (part_solve.ACROSS_NARROWEST, part_solve.ACROSS_OURS):
        law = 1.0 / (across**2 - 1)
        assert 0.8 * law <= strip_sway(across, plies) <= law
    assert strip_sway(4, isotropic(70e9, 0.3, 0.73e-3)) == pytest.approx(1.0 / 15.0, rel=1e-3)
    assert 1.0 / (part_solve.ACROSS_OURS**2 - 1) < 0.0025 < 1.0 / ((part_solve.ACROSS_OURS - 1) ** 2 - 1)


# ------------------------------------------------------------------------------------------------------- the curvature recovered at the nodes

def turned(value: np.ndarray, cosine: np.ndarray, sine: np.ndarray) -> np.ndarray:
    """Curvatures (k, 3), the twist an engineering one, in axes turned by the angle of the cosine and sine given (the hand's own)."""
    c, s = cosine, sine
    return np.column_stack([c * c * value[:, 0] + s * s * value[:, 1] + c * s * value[:, 2],
                            s * s * value[:, 0] + c * c * value[:, 1] - c * s * value[:, 2],
                            2 * c * s * (value[:, 1] - value[:, 0]) + (c * c - s * s) * value[:, 2]])


def linear_field_recovered(shell: FacetShell, axes: tuple[np.ndarray, np.ndarray], field, walls=None) -> float:
    """The recovery of a curvature field linear in space, given in the axes (e1, e2), set at the elements' middles in each one's own
    axes: its largest error at a corner over the field's largest value there."""
    frames = element_frames(shell)
    e1, e2 = axes
    cosine, sine = frames.rotation[:, 0] @ e1, frames.rotation[:, 0] @ e2
    size = np.hypot(cosine, sine)
    in_element = lambda points: turned(field(points), cosine / size, sine / size)  # noqa: E731
    solution = SimpleNamespace(shell=shell, frames=frames, curvature=in_element(shell.nodes[shell.elements].mean(axis=1)))
    got = recovered_curvature(solution, walls)
    want = np.stack([in_element(shell.nodes[shell.elements[:, a]]) for a in range(4)], axis=1)
    return float(np.abs(got - want).max() / np.abs(want).max())


def test_a_curvature_linear_in_space_is_recovered_exactly_at_every_corner():
    """Zienkiewicz and Zhu's patch recovery fits a plane through each node's elements' middle values, so a field linear in space comes
    back exactly (1e-12) at every corner: on distorted elements turned in space whose x axes turn from element to element (each value
    turned into its patch's axes and back), with the elements split into two walls along a line through the sheet (a node on the line
    has one patch for each wall, and its middles do not span a plane), and round a quarter of a tube, where every patch is curved."""
    rng = np.random.default_rng(1)
    nodes, elements, _ = grid(12, 9, lambda u, v: (0.2 * u, 0.1 * v, 0.0))
    inside = (nodes[:, 0] > 1e-9) & (nodes[:, 0] < 0.2 - 1e-9) & (nodes[:, 1] > 1e-9) & (nodes[:, 1] < 0.1 - 1e-9)
    nodes[inside, :2] += rng.uniform(-0.004, 0.004, size=(int(inside.sum()), 2))
    e1, e2 = TURN[:, 0], TURN[:, 1]
    field = lambda p: np.column_stack([1 + 30 * (p @ e1) - 5 * (p @ e2), -2 + 4 * (p @ e1), 0.5 + 10 * (p @ e2)])  # noqa: E731
    angle = np.linspace(0.0, 1.0, len(elements))
    reference = np.cos(angle)[:, None] * e1 + np.sin(angle)[:, None] * e2
    flat = FacetShell(nodes @ TURN.T, elements, np.zeros(len(elements), dtype=int), (isotropic(70e9, 0.3, 1e-3),), reference)
    assert linear_field_recovered(flat, (e1, e2), field) < 1e-12
    walls = (flat.nodes[flat.elements].mean(axis=1) @ e1 > 0.1).astype(int)
    assert linear_field_recovered(flat, (e1, e2), field, walls) < 1e-12
    curved, _, _ = tube(isotropic(70e9, 0.3, 1e-3), 0.1, np.linspace(0.0, 0.2, 11), 8, quarter=True)
    along = lambda p: np.column_stack([3 + 20 * p[:, 0], -1 + 5 * p[:, 0], 2 - 8 * p[:, 0]])  # noqa: E731
    x = np.array([1.0, 0.0, 0.0])
    frames = element_frames(curved)
    assert np.allclose(frames.rotation[:, 0], x)  # every element's x axis along the tube, so the field's axes need no turn
    assert linear_field_recovered(curved, (x, frames.rotation[0, 1]), along) < 1e-12


def test_a_cantilever_strips_curvature_is_recovered_as_the_beams_at_every_node_and_read_so_at_the_gauss_points():
    """A strip 200 by 20 mm, 2 mm thick, with no Poisson's ratio, clamped at one end and pushed at the other by F, turned in space: its
    elements' own curvature is constant along each, the beam's at its middle (1e-9), so at a Gauss point a fifth of an element from
    its middle it is that far off; recovered it is the beam's -F (L - x) / (b D) at every node (1e-9 of the root's), and the ply faces
    read with it give E z kappa at each Gauss point's own x."""
    L, b, F, h = 0.2, 0.02, 10.0, 2e-3
    section = isotropic(70e9, 0.0, h)
    nodes, elements, _ = grid(10, 2, lambda u, v: (L * u, b * v, 0.0))
    shell = FacetShell(nodes @ TURN.T, elements, np.zeros(len(elements), dtype=int), (section,), TURN[:, 0])
    held = {(k, d): 0.0 for k in np.flatnonzero(nodes[:, 0] < 1e-12) for d in range(DOFS)}
    forces = np.zeros((len(nodes), DOFS))
    for k in np.flatnonzero(nodes[:, 0] > L - 1e-12):  # consistent with a force spread evenly across the end
        forces[k, :3] = F * (0.25 if nodes[k, 1] in (0.0, b) else 0.5) * TURN[:, 2]
    solved = solve_facet(shell, held, forces)
    beam = lambda x: -F * (L - x) / (b * section.D[0, 0])  # noqa: E731
    root = abs(beam(0.0))
    middle = nodes[elements].mean(axis=1)[:, 0]
    assert solved.curvature[:, 0] == pytest.approx(beam(middle), rel=1e-9)
    corners = recovered_curvature(solved)
    assert np.abs(corners[:, :, 0] - beam(nodes[elements][:, :, 0])).max() < 1e-9 * root
    assert np.abs(corners[:, :, 1:]).max() < 1e-9 * root
    plies = [[Ply(material=Lamina(E1=70e9, E2=70e9, G12=35e9, nu12=0.0), angle_deg=0.0, thickness_m=h)]]
    faces = facet_ply_faces(solved, plies, corner_curvature=corners)
    x = (faces.place @ TURN)[:, 0]
    z = faces.height
    assert faces.stress_12[:, 0] == pytest.approx(70e9 * z * beam(x), abs=1e-9 * 70e9 * h / 2 * root)


def test_a_shell_held_nowhere_is_refused():
    shell = one_element(isotropic(70e9, 0.3, 1e-3))
    with pytest.raises(KernelError, match="rigid body"):
        solve_facet(shell, {}, pressure=np.array([1.0e3]))
