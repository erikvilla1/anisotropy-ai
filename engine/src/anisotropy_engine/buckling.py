"""Buckling of a simply supported rectangular laminated plate under uniform in-plane loads.

Classical laminated plate theory, midplane-symmetric laminates (B = 0), all four edges simply
supported, uniform resultants Nx, Ny and Nxy. The plate occupies 0 <= x <= a, 0 <= y <= b.
Reference loads follow the engine's sign convention, tension positive, so compression is
negative. The result is the load factor lambda such that lambda * (Nx, Ny, Nxy) is the lowest
load at which a slightly bent shape is in equilibrium with the flat one.

Three solutions (the first two: Whitney, Structural Analysis of Laminated Anisotropic Plates, 1987):

- Navier closed form for a specially orthotropic plate, D16 = D26 = 0 and Nxy = 0 (Section 5.5,
  Eq. 5.72): one mode sin(m pi x/a) sin(n pi y/b) per (m, n), the smallest factor governs.
- Ritz (Galerkin) double sine series for a general symmetric laminate with D16, D26 and shear
  (Sections 6.5 and 6.6, Eq. 6.38): K w = lambda G w with analytic integrals; the series only
  satisfies the geometric boundary conditions, so the factor converges from above as the
  number of terms grows and is an upper bound on the exact value.
- `strip_buckling`, for a plate many widths long: one wave of any length along the plate, a sine series across it.

Each takes the plate's transverse shear stiffness S (`shear_stiffness_N_per_m`, the same in every
direction), which a sandwich's soft core makes small: first-order shear theory, in which the deflection's
slope is a rotation of the normals plus a shear strain. With the rotations eliminated each solution keeps
its form, its bending stiffness K_b, a matrix over the slopes, replaced by (K_b^-1 + K_s^-1)^-1, bending
and shear in series (Allen, Analysis and Design of Structural Sandwich Panels, 1969, Chapters 4 and 5).
However short the waves, the load never passes the one the shear alone carries, the core's shear
crimping, S over the largest compression in any direction (`crimping_factor`). Without S the plate is
taken as stiff in shear, the thin plate's answer.

Not covered: other edge conditions, unsymmetric laminates (Whitney Chapter 7), postbuckling,
imperfections, the faces of a sandwich wrinkling on their core.
"""

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import numpy as np

from ._validation import finite_vector
from .laminate import Ply, abd_matrices

Method = Literal["navier", "ritz", "strip"]
ORTHOTROPIC_TOLERANCE = 1e-9  # |D16|, |D26| relative to the largest D entry
SYMMETRY_TOLERANCE = 1e-9  # |B| relative to max|A| * h
STRIP_HALF_WAVES = np.geomspace(0.02, 20.0, 241)  # half-wave lengths over the width a long plate is tried in, 3 % apart: the load, flat at its lowest, is within 0.1 %


@dataclass(frozen=True)
class BucklingResult:
    """Lowest buckling load of the plate under the reference loads, and how it was found."""

    method: Method
    load_factor: float  # lambda: critical resultants = lambda * reference
    critical_loads: np.ndarray  # [Nx, Ny, Nxy] at buckling, N/m, tension positive
    mode: tuple[int, int] | None  # (m, n) half-waves for the Navier solution
    terms: int | None  # Ritz terms per direction, or the strip's across it
    mode_shape: np.ndarray | None  # Ritz coefficients W[m-1, n-1], largest normalized to 1
    orthotropic_factor: float | None  # Navier factor with D16 and D26 dropped, for comparison


def plate_bending_stiffness(plies: list[Ply]) -> np.ndarray:
    """D of a symmetric laminate. An unsymmetric laminate couples bending to stretching and is refused."""
    A, B, D = abd_matrices(plies)
    h = sum(ply.thickness_m for ply in plies)
    if np.abs(B).max() > SYMMETRY_TOLERANCE * np.abs(A).max() * h:
        raise ValueError("Plate buckling needs a midplane-symmetric laminate (B = 0); "
                         "the stability of unsymmetric laminates is not implemented")
    return D


def is_specially_orthotropic(D: np.ndarray) -> bool:
    return max(abs(D[0, 2]), abs(D[1, 2])) <= ORTHOTROPIC_TOLERANCE * np.abs(D).max()


def _check_plate(D, a, b, loads) -> tuple[np.ndarray, float, float, np.ndarray]:
    D = np.asarray(D, dtype=float)
    if D.shape != (3, 3) or not np.all(np.isfinite(D)) or not np.allclose(D, D.T):
        raise ValueError("D must be a finite symmetric 3x3 bending stiffness matrix")
    if not (math.isfinite(a) and math.isfinite(b) and a > 0 and b > 0):
        raise ValueError("Plate dimensions a and b must be positive")
    loads = finite_vector(loads, "reference loads [Nx, Ny, Nxy]")
    if not np.any(loads):
        raise ValueError("Give at least one nonzero reference load")
    return D, float(a), float(b), loads


def _check_shear(shear: float | None) -> float | None:
    if shear is not None and (isinstance(shear, bool) or not math.isfinite(shear) or shear <= 0):
        raise ValueError("The transverse shear stiffness must be a positive number")
    return shear


def crimping_factor(shear_stiffness_N_per_m: float, loads) -> float:
    """The factor on the loads at which a plate gives way by its transverse shear alone, in waves too short for its bending to
    matter: S over the largest compression in any direction of the plane, the largest eigenvalue of -[[Nx, Nxy], [Nxy, Ny]]. Infinite
    when no direction is compressed. No plate buckles above it, whatever its size and its edges."""
    Nx, Ny, Nxy = finite_vector(loads, "reference loads [Nx, Ny, Nxy]")
    most = float(np.linalg.eigvalsh(-np.array([[Nx, Nxy], [Nxy, Ny]]))[-1])
    return _check_shear(shear_stiffness_N_per_m) / most if most > 0 else math.inf


def orthotropic_mode_stiffness(D: np.ndarray, alpha, beta, shear: float | None):
    """What resists the mode sin(alpha x) sin(beta y) of a specially orthotropic plate, per unit deflection squared, alpha and beta
    numbers or arrays of one shape: v^T K_b v with v = (alpha, beta), which is D11 alpha^4 + 2 (D12 + 2 D66) alpha^2 beta^2 +
    D22 beta^4; with a shear stiffness, v^T (K_b^-1 + I / S)^-1 v = S (S v^T K_b v + |K_b| v^T v) / |S I + K_b|."""
    thin = D[0, 0] * alpha**4 + 2 * (D[0, 1] + 2 * D[2, 2]) * alpha**2 * beta**2 + D[1, 1] * beta**4
    if shear is None:
        return thin
    k11, k22 = D[0, 0] * alpha**2 + D[2, 2] * beta**2, D[2, 2] * alpha**2 + D[1, 1] * beta**2
    k12 = (D[0, 1] + D[2, 2]) * alpha * beta
    return shear * (shear * thin + (k11 * k22 - k12**2) * (alpha**2 + beta**2)) / ((shear + k11) * (shear + k22) - k12**2)


def navier_buckling(D, a: float, b: float, loads, max_half_waves: tuple[int, int] = (10, 10),
                    shear_stiffness_N_per_m: float | None = None) -> BucklingResult:
    """Closed-form buckling of a specially orthotropic simply supported plate, Whitney Eq. 5.72.

    For the mode (m, n), with alpha = m pi/a and beta = n pi/b,
      lambda(m, n) = [D11 alpha^4 + 2 (D12 + 2 D66) alpha^2 beta^2 + D22 beta^4] / (-Nx alpha^2 - Ny beta^2),
    counted only when the denominator is positive (the load does compress that mode). The
    smallest lambda over 1 <= m, n <= max_half_waves governs. Nxy must be zero: the sine
    series does not solve the shear problem (Whitney Section 5.7). With a transverse shear
    stiffness the numerator is `orthotropic_mode_stiffness`'s, and where every shorter wave buckles lower
    still, the factor is their limit, `crimping_factor`, and there is no mode.
    """
    D, a, b, loads = _check_plate(D, a, b, loads)
    shear = _check_shear(shear_stiffness_N_per_m)
    if not is_specially_orthotropic(D):
        raise ValueError("Navier buckling needs D16 = D26 = 0 (specially orthotropic); use the Ritz solution")
    if loads[2] != 0:
        raise ValueError("Navier buckling takes Nx and Ny only; shear needs the Ritz solution")
    best = None
    for m in range(1, max_half_waves[0] + 1):
        for n in range(1, max_half_waves[1] + 1):
            alpha, beta = m * math.pi / a, n * math.pi / b
            denominator = -loads[0] * alpha**2 - loads[1] * beta**2
            if denominator <= 0:
                continue
            factor = orthotropic_mode_stiffness(D, alpha, beta, shear) / denominator
            if best is None or factor < best[0]:
                best = (factor, (m, n))
    if best is None:
        raise ValueError("The reference loads do not compress the plate in any mode; no buckling")
    factor, mode = best
    if shear is not None and (crimps := crimping_factor(shear, loads)) < factor:
        factor, mode = crimps, None
    return BucklingResult("navier", factor, factor * loads, mode, None, None, factor)


def _sine_integrals(length: float, terms: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """1D integrals over [0, L] of products of sin(i pi x/L) and cos(p pi x/L), i, p = 1..terms.

    SS[i,p] = int sin_i sin_p, CC[i,p] = int cos_i cos_p (both L/2 on the diagonal, else 0);
    SC[i,p] = int sin_i cos_p = 2 L i / (pi (i^2 - p^2)) when i + p is odd, else 0.
    """
    i = np.arange(1, terms + 1)
    SS = CC = np.eye(terms) * length / 2
    I, P = np.meshgrid(i, i, indexing="ij")
    with np.errstate(divide="ignore", invalid="ignore"):
        SC = np.where((I + P) % 2 == 1, 2 * length * I / (math.pi * (I**2 - P**2)), 0.0)
    return SS, CC, SC


def ritz_buckling(D, a: float, b: float, loads, terms: int, shear_stiffness_N_per_m: float | None = None) -> BucklingResult:
    """Buckling of a simply supported symmetric laminate by a double sine series (Whitney Eq. 6.38).

    w = sum W_mn sin(m pi x/a) sin(n pi y/b), m, n = 1..terms. The bending energy gives
    K_ij = int [D11 w_i,xx w_j,xx + D12 (w_i,xx w_j,yy + w_i,yy w_j,xx) + D22 w_i,yy w_j,yy
                + 4 D66 w_i,xy w_j,xy + 2 D16 (w_i,xx w_j,xy + w_i,xy w_j,xx)
                + 2 D26 (w_i,yy w_j,xy + w_i,xy w_j,yy)] dA
    and the in-plane loads (tension positive) give
    G_ij = -int [Nx w_i,x w_j,x + Ny w_i,y w_j,y + Nxy (w_i,x w_j,y + w_i,y w_j,x)] dA.
    K w = lambda G w; the smallest positive lambda governs. With D16 = D26 = 0 and Nxy = 0 the
    equations uncouple and reproduce navier_buckling exactly. The D16 and D26 terms couple
    modes whose m (or n) differ by an odd number, and so does Nxy.

    With a transverse shear stiffness S the rotations of the normals are series of their own,
    X_mn cos(m pi x/a) sin(n pi y/b) and Y_mn sin(m pi x/a) cos(n pi y/b), and
    K = V^T K_b (I + 4 K_b / (S a b))^-1 V: K_b is the bending stiffness over (X, Y), V takes W to the
    slopes (m pi / a W, n pi / b W), and the shear energy is a b S / 8 times the square of the
    slopes less the rotations, no two modes together. The factor is never above `crimping_factor`.
    """
    D, a, b, loads = _check_plate(D, a, b, loads)
    shear = _check_shear(shear_stiffness_N_per_m)
    if not isinstance(terms, int) or isinstance(terms, bool) or terms < 1:
        raise ValueError("terms must be a positive integer (terms per direction)")
    SSx, CCx, SCx = _sine_integrals(a, terms)
    SSy, CCy, SCy = _sine_integrals(b, terms)
    alpha = np.arange(1, terms + 1) * math.pi / a
    beta = np.arange(1, terms + 1) * math.pi / b
    n = terms * terms
    Nx, Ny, Nxy = loads
    # Every entry K[(i, j), (p, q)] and G[(i, j), (p, q)] at once: arrays indexed [i, j, p, q], i and p along x, j and q along y.
    ai, aj = alpha[:, None, None, None], beta[None, :, None, None]
    bp, bq = alpha[None, None, :, None], beta[None, None, None, :]
    SS = SSx[:, None, :, None] * SSy[None, :, None, :]
    CC = CCx[:, None, :, None] * CCy[None, :, None, :]
    SC_ip_jq = SCx[:, None, :, None] * SCy[None, :, None, :]  # SCx[i, p] SCy[j, q]
    SC_pi_qj = SCx.T[:, None, :, None] * SCy.T[None, :, None, :]  # SCx[p, i] SCy[q, j]
    SC_pi_jq = SCx.T[:, None, :, None] * SCy[None, :, None, :]  # SCx[p, i] SCy[j, q]
    SC_ip_qj = SCx[:, None, :, None] * SCy.T[None, :, None, :]  # SCx[i, p] SCy[q, j]
    # Products of derivatives integrate to products of 1D integrals.
    xx_xx = ai**2 * bp**2 * SS
    xx_yy = ai**2 * bq**2 * SS
    yy_xx = aj**2 * bp**2 * SS
    yy_yy = aj**2 * bq**2 * SS
    xy_xy = ai * aj * bp * bq * CC
    xx_xy = -ai**2 * bp * bq * SC_ip_jq  # w_i,xx (sin sin) times w_j,xy (cos cos)
    xy_xx = -ai * aj * bp**2 * SC_pi_qj
    yy_xy = -aj**2 * bp * bq * SC_ip_jq
    xy_yy = -ai * aj * bq**2 * SC_pi_qj
    K = (D[0, 0] * xx_xx + D[0, 1] * (xx_yy + yy_xx) + D[1, 1] * yy_yy + 4 * D[2, 2] * xy_xy
         + 2 * D[0, 2] * (xx_xy + xy_xx) + 2 * D[1, 2] * (yy_xy + xy_yy)).reshape(n, n)
    if shear is not None:
        # over the slopes: the same integrals with one derivative of each side left to V (rotation X of w,x and Y of w,y)
        XX = D[0, 0] * ai * bp * SS + D[2, 2] * aj * bq * CC - D[0, 2] * (ai * bq * SC_ip_jq + aj * bp * SC_pi_qj)
        YY = D[1, 1] * aj * bq * SS + D[2, 2] * ai * bp * CC - D[1, 2] * (aj * bp * SC_ip_jq + ai * bq * SC_pi_qj)
        XY = D[0, 1] * ai * bq * SS + D[2, 2] * aj * bp * CC - D[0, 2] * ai * bp * SC_ip_jq - D[1, 2] * aj * bq * SC_pi_qj
        bending = np.block([[XX.reshape(n, n), XY.reshape(n, n)], [XY.reshape(n, n).T, YY.reshape(n, n)]])
        slopes = np.vstack([np.diag(np.repeat(alpha, terms)), np.diag(np.tile(beta, terms))])
        K = slopes.T @ bending @ np.linalg.solve(np.eye(2 * n) + 4 / (shear * a * b) * bending, slopes)
    x_x = ai * bp * CCx[:, None, :, None] * SSy[None, :, None, :]
    y_y = aj * bq * SSx[:, None, :, None] * CCy[None, :, None, :]
    x_y = ai * bq * SC_pi_jq  # w_i,x (cos sin) times w_j,y (sin cos)
    y_x = aj * bp * SC_ip_qj
    G = -(Nx * x_x + Ny * y_y + Nxy * (x_y + y_x)).reshape(n, n)
    # K is symmetric positive definite for a stable laminate. Reduce K w = lambda G w to a symmetric
    # standard problem: with K = L L^T, (L^-1 G L^-T) v = mu v and lambda = 1/mu for mu > 0.
    L = np.linalg.cholesky((K + K.T) / 2)
    Linv = np.linalg.inv(L)
    M = Linv @ ((G + G.T) / 2) @ Linv.T
    mu, vectors = np.linalg.eigh(M)
    positive = mu > 1e-12 * np.abs(mu).max()
    if not np.any(positive):
        raise ValueError("The reference loads do not compress the plate in any mode; no buckling")
    k = int(np.argmax(np.where(positive, mu, -np.inf)))
    factor = 1 / mu[k]
    w = Linv.T @ vectors[:, k]
    shape = w.reshape(terms, terms)
    shape = shape / shape.flat[np.argmax(np.abs(shape))]
    orthotropic = None
    if loads[2] == 0:
        D0 = D.copy()
        D0[0, 2] = D0[2, 0] = D0[1, 2] = D0[2, 1] = 0.0
        orthotropic = navier_buckling(D0, a, b, loads, (terms, terms), shear).load_factor
    if shear is not None and (crimps := crimping_factor(shear, loads)) < factor:
        return BucklingResult("ritz", crimps, crimps * loads, None, terms, None, orthotropic)
    return BucklingResult("ritz", float(factor), factor * loads, None, terms, shape, orthotropic)


@lru_cache(maxsize=64)
def _strip_stiffness(D: tuple[float, ...], b: float, terms: int, shear: float | None) -> tuple[np.ndarray, ...]:
    """What `strip_buckling` needs of the plate whatever its loads, kept for the next loads: for each wave number, the matrices that a
    unit Nx, Ny and Nxy give, L^-1 G L^-H with K = L L^H."""
    D = np.reshape(D, (3, 3))
    SS, CC, SC = _sine_integrals(b, terms)
    beta = np.arange(1, terms + 1) * math.pi / b
    a = np.r_[0.0, math.pi / (STRIP_HALF_WAVES * b)][:, None, None]
    bi, bj = beta[:, None], beta[None, :]
    adjoint = lambda matrix: np.conj(np.swapaxes(matrix, 1, 2))  # noqa: E731
    odd = 1j * a * (bi * SC.T - bj * SC)  # w_i,x* w_j,y + w_i,y* w_j,x across the plate
    XX = D[0, 0] * a**2 * SS + D[2, 2] * bi * bj * CC + D[0, 2] * odd
    YY = D[1, 1] * bi * bj * SS + D[2, 2] * a**2 * CC + D[1, 2] * 1j * a * (bj * SC.T - bi * SC)
    XY = 1j * a * (D[0, 1] * bj * SS + D[2, 2] * bi * CC) + D[0, 2] * a**2 * SC - D[1, 2] * bi * bj * SC.T
    bending = np.block([[XX, XY], [adjoint(XY), YY]])
    slopes = np.concatenate([1j * a * np.eye(terms), np.broadcast_to(np.diag(beta), (a.size, terms, terms))], axis=1)
    K = adjoint(slopes) @ bending @ (slopes if shear is None else np.linalg.solve(np.eye(2 * terms) + 2 / (shear * b) * bending, slopes))
    Linv = np.linalg.inv(np.linalg.cholesky((K + adjoint(K)) / 2))
    return tuple(Linv @ load @ adjoint(Linv) for load in (a**2 * SS, bi * bj * CC, odd))


def strip_buckling(D, b: float, loads, terms: int, shear_stiffness_N_per_m: float | None = None,
                   longest_half_wave_m: float | None = None) -> BucklingResult:
    """Buckling of a plate so long along x that its short edges do not matter, its long edges y = 0 and y = b simply supported.

    w = Re[exp(i alpha x) sum W_n sin(n pi y/b)], n = 1..terms, W complex: the shape along x of an endless plate, D16, D26 and
    shear with it, so no number of waves along the plate has to be guessed as `ritz_buckling`'s sines must. For each wave number
    alpha, K(alpha) W = lambda G(alpha) W with K = V^H K_b V, K_b the bending stiffness over the rotations X_n and Y_n, V = (i alpha, n pi / b)
    their slopes, and with a transverse shear stiffness S, K = V^H K_b (I + 2 K_b / (S b))^-1 V. The lowest factor over the wave
    numbers governs, the endless wave (alpha = 0) included, or over those whose half-wave is no longer than `longest_half_wave_m`, for a
    buckle that has no more room than that. A plate of a finite length on four simple supports buckles at or above it. Like
    `ritz_buckling` it reads high, up to 14 %, on a soft core whose faces' plies all lean one way: the sines across the plate leave out
    a rotation that is the same all across it."""
    D, _, b, loads = _check_plate(D, 1.0, b, loads)
    shear = _check_shear(shear_stiffness_N_per_m)
    if not isinstance(terms, int) or isinstance(terms, bool) or terms < 1:
        raise ValueError("terms must be a positive integer (terms across the plate)")
    Nx, Ny, Nxy = loads
    per_load = _strip_stiffness(tuple(D.ravel().tolist()), b, terms, shear)
    if longest_half_wave_m is not None:
        if not longest_half_wave_m > 0:
            raise ValueError("The longest half-wave must be a positive length")
        waves = max(1, int(np.count_nonzero(STRIP_HALF_WAVES * b <= longest_half_wave_m * (1 + 1e-9))))
        per_load = tuple(load[1:1 + waves] for load in per_load)  # shortest first, after the endless one
    along, across, sheared = per_load
    mu = np.linalg.eigvalsh(-(Nx * along + Ny * across + Nxy * sheared))
    most = float(mu.max())
    if most <= 1e-12 * float(np.abs(mu).max()):
        raise ValueError("The reference loads do not compress the plate in any mode; no buckling")
    factor = 1 / most
    if shear is not None:
        factor = min(factor, crimping_factor(shear, loads))
    return BucklingResult("strip", factor, factor * loads, None, terms, None, None)


def plate_buckling(plies: list[Ply], a: float, b: float, loads, terms: int | None = None) -> BucklingResult:
    """Buckling of a simply supported plate made of the given laminate.

    A specially orthotropic laminate without shear uses the closed form. Otherwise the Ritz
    solution is used and `terms` must be given; the engine does not pick a series length.
    """
    D = plate_bending_stiffness(plies)
    loads = finite_vector(loads, "reference loads [Nx, Ny, Nxy]")
    if is_specially_orthotropic(D) and loads[2] == 0:
        return navier_buckling(D, a, b, loads)
    if terms is None:
        raise ValueError("This laminate has bending-twisting coupling (D16, D26) or the loads include shear: "
                         "give the number of Ritz terms per direction, and check convergence by increasing it")
    return ritz_buckling(D, a, b, loads, terms)
