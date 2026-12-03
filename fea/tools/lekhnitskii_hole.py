"""Lekhnitskii's closed form for an orthotropic plate with a circular hole, beside an open-hole coupon solved by the product's path: the
source of the Lekhnitskii regression test (tests/test_lekhnitskii_hole.py).

    uv run python tools/lekhnitskii_hole.py                       # both cases of the test, on the product's mesh
    uv run python tools/lekhnitskii_hole.py --element-size 1      # a finer mesh, for the convergence study

An infinite plate of an orthotropic material whose axes lie along and across a far-field stress S has, at the edge of a circular hole
on the diameter across the pull, the hoop stress Kt S with

    Kt = 1 + sqrt( 2 ( sqrt(Ex/Ey) - nu_xy ) + Ex/Gxy )

x along the pull (S. G. Lekhnitskii, Anisotropic Plates, 1968; restated in H.-Y. Yeh, NASA CR-179435, 1988, Eqs. (1) to (5), report
pages 2-3). The whole field follows from two complex potentials in z_k = x + mu_k y, where mu_1 and mu_2 are the roots with positive
imaginary part of a11 mu^4 + (2 a12 + a66) mu^2 + a22 = 0 (a the plate's compliance), mapped onto the outside of the unit circle by
z_k = R (1 - i mu_k) / 2 xi_k + R (1 + i mu_k) / 2 / xi_k (V. Kradinov, A. Barut and E. Madenci, NASA NAG-1-2052, 2000, Appendix C,
Eqs. (C2), (C5), (C11) and (C12)). An unloaded hole needs one term of each potential, Phi_k = C_k / xi_k; the traction-free hole gives
C_1 = -i S R / (2 (mu_1 - mu_2)) and C_2 = -C_1, derived here from the boundary conditions, not copied, and checked by `self_check`.
When the roots meet (a plate isotropic in its plane) the field is Kirsch's (tools/kirsch_hole.py), the limit of this one.

The closed form imports nothing from the package (the convention of engine/validation/closed_forms.py); `main` builds and solves the
coupon through the package, as a run in the product does, to set the closed form beside it. The material is nominal, not a cited
dataset: Kt depends on the ratios of its constants alone. The plate is finite (d/w = 0.05) and gripped at its ends, which the closed
form is not; the convergence study in the test's docstring says how much of the difference that leaves.
"""

from __future__ import annotations

import argparse
import cmath
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

ISOTROPIC_ROOT_GAP = 1e-6  # |mu_1 - mu_2| below this: the plate is isotropic in its plane, and Kirsch's field is the exact one

# The orthotropic plate of the test: nominal constants (MPa), its axis 1 along the pull at 0 degrees and across it at 90.
NOMINAL = {"E1": 60000.0, "E2": 20000.0, "G12": 8000.0, "nu12": 0.3}


def pull_constants(E1: float, E2: float, G12: float, nu12: float, angle: float) -> dict[str, float]:
    """Ex, Ey, Gxy and nu_xy with x along the pull, for one ply whose axis 1 lies along the pull (0) or across it (90)."""
    if angle not in (0.0, 90.0):
        raise ValueError("the closed form is written for a plate whose material axes lie along and across the pull: 0 or 90 degrees")
    nu21 = nu12 * E2 / E1
    return {"Ex": E1, "Ey": E2, "Gxy": G12, "nu_xy": nu12} if angle == 0.0 else {"Ex": E2, "Ey": E1, "Gxy": G12, "nu_xy": nu21}


def compliance(Ex: float, Ey: float, Gxy: float, nu_xy: float) -> np.ndarray:
    """The plane-stress compliance [a11 a12 a16; a12 a22 a26; a16 a26 a66] in the pull's axes, engineering shear strain."""
    return np.array([[1 / Ex, -nu_xy / Ex, 0.0], [-nu_xy / Ex, 1 / Ey, 0.0], [0.0, 0.0, 1 / Gxy]])


def kt(Ex: float, Ey: float, Gxy: float, nu_xy: float) -> float:
    """The hoop stress at the hole's edge across the pull, over the far-field stress (Yeh, Eq. (1) with Eq. (4) at phi = 0)."""
    return 1.0 + math.sqrt(2.0 * (math.sqrt(Ex / Ey) - nu_xy) + Ex / Gxy)


def roots(a: np.ndarray) -> tuple[complex, complex]:
    """mu_1, mu_2: the roots of a11 mu^4 - 2 a16 mu^3 + (2 a12 + a66) mu^2 - 2 a26 mu + a22 = 0 above the real axis, mu_1 the higher."""
    found = np.roots([a[0, 0], -2 * a[0, 2], 2 * a[0, 1] + a[2, 2], -2 * a[1, 2], a[1, 1]])
    upper = sorted((complex(z) for z in found if z.imag > 0), key=lambda z: -z.imag)
    if len(upper) != 2:
        raise ValueError(f"expected two roots above the real axis, found {found}")
    return upper[0], upper[1]


def kirsch(S: float, R: float, x: float, y: float) -> tuple[float, float, float]:
    """Kirsch's (sigma_x, sigma_y, tau_xy) at (x, y) from the hole's centre, x along the pull."""
    r, th = math.hypot(x, y), math.atan2(y, x)
    q2, q4, c2, s2 = (R / r) ** 2, (R / r) ** 4, math.cos(2 * th), math.sin(2 * th)
    rr = S / 2 * (1 - q2) + S / 2 * (1 - 4 * q2 + 3 * q4) * c2
    tt = S / 2 * (1 + q2) - S / 2 * (1 + 3 * q4) * c2
    rt = -S / 2 * (1 + 2 * q2 - 3 * q4) * s2
    c, s = math.cos(th), math.sin(th)
    return rr * c * c + tt * s * s - 2 * rt * s * c, rr * s * s + tt * c * c + 2 * rt * s * c, (rr - tt) * s * c + rt * (c * c - s * s)


def field(a: np.ndarray, S: float, R: float, x: float, y: float) -> tuple[float, float, float]:
    """(sigma_x, sigma_y, tau_xy) at (x, y) from the hole's centre, x along the pull, for the far-field stress S along x."""
    mu1, mu2 = roots(a)
    if abs(mu1 - mu2) < ISOTROPIC_ROOT_GAP:
        return kirsch(S, R, x, y)
    c1 = -1j * S * R / (2 * (mu1 - mu2))
    d = {}
    for k, mu, c in ((1, mu1, c1), (2, mu2, -c1)):
        z = x + mu * y
        rk, sk = R * (1 - 1j * mu) / 2, R * (1 + 1j * mu) / 2
        root = cmath.sqrt(z * z - 4 * rk * sk)
        xi = max(((z + root) / (2 * rk), (z - root) / (2 * rk)), key=abs)  # the branch outside the unit circle
        d[k] = -c / xi**2 / (rk - sk / xi**2)  # dPhi_k / dz_k
    return (S + 2 * (mu1**2 * d[1] + mu2**2 * d[2]).real, 2 * (d[1] + d[2]).real, -2 * (mu1 * d[1] + mu2 * d[2]).real)


def polar(sx: float, sy: float, txy: float, th: float) -> tuple[float, float, float]:
    """(sigma_rr, sigma_tt, tau_rt) at the angle th from x."""
    c, s = math.cos(th), math.sin(th)
    return (sx * c * c + sy * s * s + 2 * txy * s * c, sx * s * s + sy * c * c - 2 * txy * s * c, (sy - sx) * s * c + txy * (c * c - s * s))


def yeh_hoop(Ex: float, Ey: float, Gxy: float, nu_xy: float, alpha: float) -> float:
    """Yeh's Eq. (1) with Eqs. (2) to (4) at phi = 0: the hoop stress over S on the hole's edge at alpha from the pull."""
    k, n = math.sqrt(Ex / Ey), math.sqrt(2 * (math.sqrt(Ex / Ey) - nu_xy) + Ex / Gxy)
    e = 1.0 / (math.sin(alpha) ** 4 + Ex / Ey * math.cos(alpha) ** 4 + 0.25 * (Ex / Gxy - 2 * nu_xy) * math.sin(2 * alpha) ** 2)
    return e * (-k * math.cos(alpha) ** 2 + (1 + n) * math.sin(alpha) ** 2)


def self_check(Ex: float, Ey: float, Gxy: float, nu_xy: float, S: float = 100.0, R: float = 3.0) -> dict[str, float]:
    """The numbers that show the field is the exact one, each over S: the hole's edge free of traction, its hoop stress against Yeh's
    Eq. (1), the far field, and Kt read from the field against the formula."""
    a = compliance(Ex, Ey, Gxy, nu_xy)
    edge = [(th, polar(*field(a, S, R, R * (1 + 1e-12) * math.cos(th), R * (1 + 1e-12) * math.sin(th)), th))
            for th in np.radians(np.arange(0.0, 360.0, 3.0))]
    far = [field(a, S, R, *p) for p in ((1e5 * R, 0.0), (0.0, 1e5 * R), (7e4 * R, 7e4 * R))]
    return {
        "traction on the edge": max(max(abs(rr), abs(rt)) for _, (rr, _, rt) in edge) / S,
        "hoop stress against Yeh's Eq. (1)": max(abs(tt / S - yeh_hoop(Ex, Ey, Gxy, nu_xy, th)) for th, (_, tt, _) in edge),
        "far field against (S, 0, 0)": max(max(abs(sx - S), abs(sy), abs(txy)) for sx, sy, txy in far) / S,
        "Kt from the field against the formula": abs(field(a, S, R, 0.0, R)[0] / S - kt(Ex, Ey, Gxy, nu_xy)),
    }


# --------------------------------------------------------------------------------------------- the coupon, by the product's path

def coupon_values(angle: float, material: dict[str, float] = NOMINAL) -> dict:
    """The open-hole coupon as the workspace's tension screen sends it (ADR-0089 amendment 9): the engineer's own nominal material, one
    ply of 1 mm, 100 mm wide and 300 mm long with 50 mm tabs and a 5 mm hole (d/w = 0.05), pulled 1 mm. Only the plies' strength along
    the pull is finite, so the maximum stress answer is read from the stress along the pull and nothing else."""
    along = "F1t" if angle == 0.0 else "F2t"
    strengths = {f"own_{key}": 1.0e6 for key in ("F1t", "F1c", "F2t", "F2c", "F6")} | {f"own_{along}": 1000.0}
    return {"input": "tension", "test": "open-hole tension", "own_name": "Nominal-orthotropic", "own_source": "nominal constants, not a dataset",
            **{f"own_{key}": value for key, value in material.items()}, **strengths, "ply_thickness": 1.0, "angles": [angle], "symmetric": "no",
            "length": 300.0, "width": 100.0, "tab_length": 50.0, "hole_diameter": 5.0, "criteria": "maximum stress"}


def solved(values: dict, folder: Path) -> dict:
    """The run's summary by the product's path: the screen's completion, the values file and its spec, the deck, the solve and the
    fields (as `tests/test_benchmarks.py` solves a benchmark)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from anisotropy_fea.abaqus_reader import read_deck
    from anisotropy_fea.femodel import build_model
    from anisotropy_fea.fields import field_data
    from anisotropy_fea.intake import FORM_VERSION, check_form, designation_for, read_values, spec_from_values
    from anisotropy_fea.kernel import solve_deck
    from anisotropy_fea.tension_input import complete_tension
    from anisotropy_fea.test_quantities import method_inputs
    from anisotropy_fea.units import deck_units_of
    from anisotropy_fea.write_abaqus import write_abaqus

    completed, _ = complete_tension(values)
    (folder / "values.json").write_text(json.dumps({"form_version": FORM_VERSION, **completed}), encoding="utf-8")
    checked = check_form(read_values(folder / "values.json"))
    spec = spec_from_values(checked, designation_for(checked, folder / "none"), "values.json")
    (folder / "deck.inp").write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(folder / "deck.inp", deck_units_of(spec.units))
    return field_data(deck, solve_deck(deck), spec.units, method=method_inputs(spec))["summary"]


def compared(summary: dict, angle: float, material: dict[str, float] = NOMINAL) -> dict[str, float]:
    """The run's answer beside the closed form's: the far-field stress S (the reaction over the gross section), Kt, the closed form's
    strength ratio R = strength / (Kt S), the run's, and how far the stress the run's R is read from (strength / R) lies from Kt S."""
    method = summary["test_method"]
    S = method["force"] / method["area"]
    c = pull_constants(**material, angle=angle)
    k = kt(**c)
    run = summary["fpf"]["max_stress"]["factor"]
    return {"S": S, "Kt": k, "R closed form": 1000.0 / (k * S), "R run": run, "difference": 1000.0 / (run * k * S) - 1.0}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--element-size", type=float, help="mm; the package sets the hole's rings from it, as in the product")
    args = parser.parse_args()
    mesh = {} if args.element_size is None else {"element_size": args.element_size}
    for angle in (0.0, 90.0):
        c = pull_constants(**NOMINAL, angle=angle)
        mu1, mu2 = roots(compliance(**c))
        print(f"axis 1 at {angle:g} degrees to the pull: Ex {c['Ex']:g}, Ey {c['Ey']:g}, Gxy {c['Gxy']:g} MPa, nu_xy {c['nu_xy']:.6g}; "
              f"mu1 {mu1:.6g}, mu2 {mu2:.6g}; Kt {kt(**c):.6f}")
        print("  self-check (each over S): " + ", ".join(f"{key} {value:.2g}" for key, value in self_check(**c).items()))
        with tempfile.TemporaryDirectory() as folder:
            summary = solved({**coupon_values(angle), **mesh}, Path(folder))
        result = compared(summary, angle)
        place = summary["fpf"]["max_stress"]
        print(f"  run{' (' + ', '.join(f'{k} {v:g}' for k, v in mesh.items()) + ')' if mesh else ''}: S {result['S']:.6g} MPa, R {result['R run']:.6f} "
              f"at {place['place']} ({place['xy'][0]:.4f}, {place['xy'][1]:.4f}), edge point {place['edge_point'] is not None}; closed form "
              f"R {result['R closed form']:.6f}; the run's stress at the edge is {result['difference']:+.3%} from Kt S")


if __name__ == "__main__":
    main()
