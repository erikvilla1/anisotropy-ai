"""Every ply's stress on both its faces, and its strength ratio, from our shell on walls in space (`facet_shell.facet_ply_faces` and
`facet_strength_ratios`, ADR-0182 amendment 1; fea/docs/theory.md, Section 19.5): the engine's laminate theory on uniform states
turned anywhere in space, on a laminated tube under pressure, and on every point of a tube bent at its clamped end."""

import math
import sys
from pathlib import Path

import numpy as np
import pytest

from anisotropy_engine.failure import first_ply_failure
from anisotropy_engine.laminate import Ply, abd_matrices
from anisotropy_engine.lamina import Lamina, Strengths
from anisotropy_engine.response import Loads, midplane_response, ply_surface_arrays, ply_surfaces
from anisotropy_fea.facet_shell import DOFS, IN_PLANE, FacetShell, Laminate, facet_ply_faces, facet_strength_ratios, solve_facet
from anisotropy_fea.mesh import KernelError, ply_shear_moduli, shear_stiffness_of_plies

sys.path.insert(0, str(Path(__file__).parent))
from test_facet_shell import TURN, grid, tube  # noqa: E402  the same shapes as the shell's own tests

# IM7's elastic constants with strengths of a carbon ply's size, Pa, made up for these tests: they only need to be a ply's
IM7 = Lamina(E1=161e9, E2=11.38e9, G12=5.17e9, nu12=0.32,
             strengths=Strengths(F1t=2.3e9, F1c=1.2e9, F2t=60e6, F2c=200e6, F6=90e6))


def stack(angles, ply_m: float, material: Lamina = IM7) -> list[Ply]:
    return [Ply(material=material, angle_deg=a, thickness_m=ply_m) for a in angles]


def section(plies: list[Ply]) -> Laminate:
    A, B, D = abd_matrices(plies)
    H = shear_stiffness_of_plies(plies, [ply_shear_moduli((p.material.G12, p.material.E2 / 3.0), p.angle_deg) for p in plies])
    return Laminate(A=A, B=B, D=D, H=H)


UNSYMMETRIC = stack([0, 30, -60, 90, 45], 0.2e-3)
EPS0 = np.array([1.2e-3, -0.4e-3, 0.9e-3])
KAPPA = np.array([0.8, -0.5, 1.1])  # 1/m


def uniform_patch(plies: list[Ply]):
    """A 2 by 3 patch of skewed elements in a plane turned anywhere in space, every dof held at the field of the uniform mid-surface
    strain EPS0 and curvature KAPPA in its laminate's axes (x along the turned x axis): u = eps_x x + gamma y / 2, v = gamma x / 2 +
    eps_y y, w = -(kappa_x x^2 + kappa_y y^2 + kappa_xy x y) / 2, theta_y = -w_x, theta_x = w_y, theta_z = 0."""
    nodes2, elements, _ = grid(2, 3, lambda a, b: (0.04 * a + 0.006 * b * b, 0.03 * b + 0.004 * a * a))
    x, y = nodes2[:, 0], nodes2[:, 1]
    origin = np.array([0.2, -0.1, 0.4])
    nodes = origin + x[:, None] * TURN[:, 0] + y[:, None] * TURN[:, 1]
    ex, ey, gxy = EPS0
    kx, ky, kxy = KAPPA
    local = np.zeros((len(x), DOFS))
    local[:, 0] = ex * x + gxy / 2 * y
    local[:, 1] = gxy / 2 * x + ey * y
    local[:, 2] = -(kx * x**2 + ky * y**2 + kxy * x * y) / 2
    local[:, 3] = -(ky * y + kxy * x / 2)  # theta_x = w_y
    local[:, 4] = kx * x + kxy * y / 2  # theta_y = -w_x
    moved = np.zeros_like(local)
    moved[:, :3] = local[:, :3] @ TURN.T
    moved[:, 3:] = local[:, 3:] @ TURN.T
    shell = FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (section(plies),), TURN[:, 0])
    held = {(n, d): float(moved[n, d]) for n in range(len(nodes)) for d in range(DOFS)}
    return shell, solve_facet(shell, held)


def test_a_uniform_state_turned_in_space_gives_every_ply_face_the_engines_laminate_theory():
    """Every face of every ply at every point of every element is the engine's `ply_surfaces` of EPS0 and KAPPA to 1e-10 of the largest
    stress, on an unsymmetric, unbalanced stack in a skewed patch turned anywhere in space; the faces lie on the plane at their
    heights, and each face's ratio is the engine's, the lowest its `first_ply_failure` of the same state."""
    shell, solved = uniform_patch(UNSYMMETRIC)
    faces = facet_ply_faces(solved, [UNSYMMETRIC])
    expected = np.array([s.stress_12 for s in ply_surfaces(UNSYMMETRIC, EPS0, KAPPA)])  # (2 plies, 3), bottom then top of each ply
    count = shell.element_count * len(IN_PLANE) * len(UNSYMMETRIC) * 2
    assert len(faces.element) == count
    got = faces.stress_12.reshape(shell.element_count * len(IN_PLANE), 2 * len(UNSYMMETRIC), 3)
    assert np.abs(got - expected[None]).max() <= 1e-10 * np.abs(expected).max()
    assert faces.face.tolist()[:4] == [0, 1, 0, 1] and faces.ply.tolist()[:4] == [0, 0, 1, 1] and faces.point[2 * len(UNSYMMETRIC)] == 1
    off = (faces.place - np.array([0.2, -0.1, 0.4])) @ TURN[:, 2]
    assert off == pytest.approx(faces.height, abs=1e-15)
    ratio = facet_strength_ratios(faces, solved, [UNSYMMETRIC])
    A, B, D = abd_matrices(UNSYMMETRIC)
    N, M = A @ EPS0 + B @ KAPPA, B @ EPS0 + D @ KAPPA
    engine = first_ply_failure(UNSYMMETRIC, Loads(Nx=N[0], Ny=N[1], Nxy=N[2], Mx=M[0], My=M[1], Mxy=M[2]))
    assert ratio.min() == pytest.approx(engine.strength_ratio, rel=1e-9)
    governing = int(np.argmin(ratio))
    assert faces.ply[governing] == engine.governing.ply_index
    assert faces.height[governing] == pytest.approx(engine.governing.z_m, abs=1e-15)


def test_a_laminated_tube_under_pressure_gives_its_plies_laminate_theorys_stress_and_ratio():
    """The [55/-55]s tube of the shell's test, pressed from inside and pulled by its end load: every face is the engine's laminate theory
    of the polygon's N_x and N_theta to 1e-9, and the lowest ratio is the engine's `first_ply_failure` of them to 1e-9."""
    plies = stack([55, -55, -55, 55], 0.25e-3)
    R, p, around = 0.05, 1.0e6, 64
    shell, index, m = tube(section(plies), R, np.linspace(0.0, 0.2, 21), around, quarter=False)
    held = {(index(0, j), 0): 0.0 for j in range(m)}
    held.update({(index(0, 0), 2): 0.0, (index(0, around // 2), 2): 0.0, (index(0, around // 4), 1): 0.0})
    forces = np.zeros((shell.node_count, DOFS))
    for j in range(m):
        forces[index(20, j), 0] = math.pi * R**2 * p / m
    solved = solve_facet(shell, held, forces, pressure=np.full(shell.element_count, -p))
    loads = Loads(Nx=math.pi * R**2 * p / (2 * around * R * math.sin(math.pi / around)), Ny=p * R * math.cos(math.pi / around))
    eps0, kappa = midplane_response(plies, loads)
    expected = ply_surface_arrays(plies, eps0[None], kappa[None])[3][0].reshape(-1, 3)
    faces = facet_ply_faces(solved, [plies])
    got = faces.stress_12.reshape(-1, 2 * len(plies), 3)
    assert np.abs(got - expected[None]).max() <= 1e-9 * np.abs(expected).max()
    ratio = facet_strength_ratios(faces, solved, [plies])
    assert ratio.min() == pytest.approx(first_ply_failure(plies, loads).strength_ratio, rel=1e-9)


def test_every_point_of_a_bent_curved_tube_is_laminate_theory_of_its_own_resultants():
    """A quarter of a [0/90/45/-45] tube (unsymmetric, so stretching and bending couple) clamped at one end with a pressure inside: at every point
    of every element the plies' stresses are the engine's laminate theory of that point's own N and M, solved back through the
    laminate's compliance (`midplane_response`), to 1e-8. This is what laminate theory by construction means: the plies share one
    mid-surface, and none slides against another. The quarter's symmetry holds are not the unbalanced tube's own, which would twist;
    any held state serves here, since the point is how a state is read."""
    plies = stack([0, 90, 45, -45], 0.5e-3)
    shell, _, _ = tube(section(plies), 0.1, np.arange(0.0, 0.0605, 2e-3), 8, quarter=True)
    held = {}
    for k, (x, y, z) in enumerate(shell.nodes):
        if abs(x) < 1e-12:
            held.update({(k, d): 0.0 for d in range(DOFS)})
        if abs(z) < 1e-12:
            held.update({(k, 2): 0.0, (k, 3): 0.0, (k, 4): 0.0})
        if abs(y) < 1e-12:
            held.update({(k, 1): 0.0, (k, 3): 0.0, (k, 5): 0.0})
    solved = solve_facet(shell, held, pressure=np.full(shell.element_count, -1.0e6))
    faces = facet_ply_faces(solved, [plies])
    from anisotropy_fea.facet_shell import facet_states

    strain, curvature, _ = facet_states(shell, solved.displacement, IN_PLANE, solved.frames)
    A, B, D = abd_matrices(plies)
    N = (A @ strain[..., None] + B @ curvature[..., None])[..., 0].reshape(-1, 3)
    M = (B @ strain[..., None] + D @ curvature[..., None])[..., 0].reshape(-1, 3)
    back = [midplane_response(plies, Loads(Nx=n[0], Ny=n[1], Nxy=n[2], Mx=m[0], My=m[1], Mxy=m[2])) for n, m in zip(N, M)]
    expected = ply_surface_arrays(plies, np.array([b[0] for b in back]), np.array([b[1] for b in back]))[3].reshape(len(back), -1, 3)
    got = faces.stress_12.reshape(len(back), -1, 3)
    assert np.abs(got - expected).max() <= 1e-8 * np.abs(expected).max()
    assert np.abs(curvature).max() > 0.5  # it does bend there: 0.89 1/m beside the clamp, against 3e-3 1/m of hoop strain


def test_another_laminate_than_the_one_solved_is_refused_and_a_ply_with_no_strengths_has_no_ratio():
    shell, solved = uniform_patch(UNSYMMETRIC)
    with pytest.raises(KernelError, match="not the laminate"):
        facet_ply_faces(solved, [stack([0, 30, -60, 90, 45], 0.21e-3)])
    with pytest.raises(KernelError, match="ply lists"):
        facet_ply_faces(solved, [UNSYMMETRIC, UNSYMMETRIC])
    plain = Lamina(E1=161e9, E2=11.38e9, G12=5.17e9, nu12=0.32)
    bare = [Ply(material=plain, angle_deg=p.angle_deg, thickness_m=p.thickness_m) for p in UNSYMMETRIC]
    faces = facet_ply_faces(solved, [bare])
    assert np.isinf(facet_strength_ratios(faces, solved, [bare])).all()
