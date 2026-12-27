"""A lap's and a bolted joint's numbers worked again by our own formulas, for the tests of the direct answers (ADR-0248). Nothing here is read from the engine.
Lengths in mm, stresses in MPa, loads in N, loads for each unit of width in N/mm."""

import math
from functools import lru_cache

import numpy as np

NODES = 44  # of a Chebyshev grid: twelve more move no number by 1e-6


def shear_lag(gi, go, length, shear, film):
    """The two end stresses for a load of 1 N/mm, at the start (where the load-out part stops) and at the end, with the bond held flat: Volkersen."""
    lam = math.sqrt(shear / film * (1 / gi + 1 / go))
    a, b = math.cosh(lam * length), lam / math.sinh(lam * length)
    return lam, b * (a * go + gi) / (gi + go), b * (a * gi + go) / (gi + go)


def _grid():
    x = np.cos(np.pi * np.arange(NODES + 1) / NODES)[::-1]
    c = np.ones(NODES + 1)
    c[[0, -1]] = 2
    c *= (-1.0) ** np.arange(NODES + 1)
    apart = x[:, None] - x[None, :] + np.eye(NODES + 1)
    d = np.outer(c, 1 / c) / apart
    return x, d - np.diag(d.sum(axis=1))


GRID, SLOPE = _grid()


def bent(load, ti, ei, to, eo, length, shear, film, stretch):
    """A lap bonded on one side under a pull, its two parts free to bend: the largest shear and peel of the adhesive, and the largest stress at each part's bonded or
    outer surface. The parts are beams that run on for ever, the bond a layer of springs, and the load acts on the bent shape (Goland and Reissner's, for two parts
    that need not be alike); solved on a Chebyshev grid, again until the shape is the one the equations were written with."""
    ai, ao, di, do = ei * ti, eo * to, ei * ti**3 / 12, eo * to**3 / 12
    hi, ho = (ti + film) / 2, (to + film) / 2
    ki, ko = math.sqrt(load / di), math.sqrt(load / do)
    n, one, d = NODES + 1, np.eye(NODES + 1), SLOPE * 2 / length
    force, open_ = load * (1 - GRID) / 2, np.zeros(n)
    N, S, W, T, M, Q, V, R, O = range(9)  # force, slip, deflection, its slope, moment and cross force of the load-in part; the same of the load-out part
    for _ in range(60):
        a, b = np.zeros((9 * n, 9 * n)), np.zeros(9 * n)

        def put(row, col, block, a=a):
            a[row * n:(row + 1) * n, col * n:(col + 1) * n] += block

        for one_of in range(9):
            put(one_of, one_of, d)
        tau, peel = shear / film, stretch / film
        put(N, S, tau * one)
        put(S, N, (1 / ao + 1 / ai) * one), put(S, M, -hi / di * one), put(S, O, -ho / do * one)
        b[S * n:(S + 1) * n] = load / ao
        put(W, T, -one), put(T, M, -one / di), put(V, R, -one), put(R, O, -one / do)
        put(Q, V, peel * one), put(Q, W, -peel * one)
        put(M, Q, one), put(M, T, -np.diag(force)), put(M, S, -tau * np.diag(hi + open_ / 2))
        put(O, Q, -one), put(O, R, -np.diag(load - force)), put(O, S, -tau * np.diag(ho + open_ / 2))

        def end(row, at, of, value=0.0, a=a, b=b):
            a[row * n + at] = 0
            b[row * n + at] = value
            for col, times in of.items():
                a[row * n + at, col * n + at] = times

        end(N, 0, {N: 1}, load), end(S, -1 % n, {N: 1})
        end(M, 0, {M: 1, W: -load}), end(T, 0, {T: 1, W: -ki}), end(O, 0, {O: 1}), end(Q, 0, {Q: 1})
        end(W, -1 % n, {M: 1}), end(V, -1 % n, {Q: 1}), end(R, -1 % n, {R: 1, V: ko}, -ko * (hi + ho))
        y = np.linalg.solve(a, b).reshape(9, n)
        moved = np.abs(y[N] - force).max() / load + np.abs(y[V] - y[W] - open_).max() / (ti + to)
        force, open_ = y[N], y[V] - y[W]
        if moved < 1e-9:
            break
    else:
        raise ValueError("the bent shape did not settle")
    at = (np.linspace(-1, 1, 801)[:, None] - GRID[None, :])
    w = np.ones(n)
    w[[0, -1]] = 0.5
    w *= (-1.0) ** np.arange(n)
    with np.errstate(divide="ignore", invalid="ignore"):
        k = w / at
        k = np.where(np.isfinite(k).all(axis=1, keepdims=True), k / k.sum(axis=1, keepdims=True), (at == 0).astype(float))
    y = y @ k.T
    skin = lambda pull, moment, t: float((np.abs(pull) / t + 6 * np.abs(moment) / t**2).max())  # noqa: E731
    return float(np.abs(y[S]).max() * shear / film), float((y[V] - y[W]).max() * stretch / film), skin(y[N], y[M], ti), skin(load - y[N], y[O], to)


@lru_cache(None)
def bent_limit(strength, *lap):
    """The load for each unit of width at which the largest shear stress, with the bending counted, is the adhesive's strength."""
    low, high = 0.0, 1.0
    while bent(high, *lap)[0] < strength:
        low, high = high, high * 2
    flow, fhigh = (bent(low, *lap)[0] if low else 0) - strength, bent(high, *lap)[0] - strength
    for _ in range(60):  # false position, Illinois
        mid = high - fhigh * (high - low) / (fhigh - flow)
        f = bent(mid, *lap)[0] - strength
        if abs(f) < 1e-7 * strength:
            return mid
        if f * fhigh < 0:
            low, flow = high, fhigh
        else:
            flow /= 2
        high, fhigh = mid, f
    raise ValueError("no limit found")
