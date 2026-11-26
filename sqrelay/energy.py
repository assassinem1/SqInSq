"""Overlap energy of a layout in a container of fixed side L, and its minimization.

    E(P; L) = sum_{i<j} pen_ij^2 + sum_i sum_{4 walls} viol_i^2

    pen_ij = max(0, -gap_ij),
    gap_ij = max over the 4 edge normals u of  |u . (c_j - c_i)| - 1/2 - h(theta_i - theta_j),
    viol_i = max(0, h(theta_i) - x_i), max(0, x_i + h(theta_i) - L), and the same for y,
    h(t)   = (|cos t| + |sin t|) / 2          (half-extent of a rotated unit square).

E = 0 iff the layout is feasible in [0, L]^2. E is piecewise smooth (max over axes, absolute
values); the analytic gradient of the active piece is used with L-BFGS.

`compress` shrinks L geometrically with bisection: a feasible layout at L is scaled to
L (1 - step) and re-minimized; on failure the step is halved until it is below step_min.
The numba kernels are the ones used in the experiments (direction D8), unchanged.
"""
import math
import time

import numpy as np
from numba import njit

from . import geom

SQ2 = math.sqrt(2.0)
E_FEAS = 1e-22          # E below this = feasible (penetrations <= 1e-11)


# ----------------------------------------------------------------------------- energy

@njit(cache=True)
def _energy_grad(x, L, g):
    """E(P; L) and its gradient (written into g). x = P.ravel() (x0, y0, t0, x1, ...)."""
    n = x.size // 3
    for k in range(x.size):
        g[k] = 0.0
    E = 0.0
    # --- container walls
    for i in range(n):
        xi = x[3 * i]; yi = x[3 * i + 1]; t = x[3 * i + 2]
        c = math.cos(t); s = math.sin(t)
        h = 0.5 * (abs(c) + abs(s))
        dh = 0.5 * (-math.copysign(1.0, c) * s + math.copysign(1.0, s) * c)
        for d in range(2):
            p = xi if d == 0 else yi
            lo = h - p
            if lo > 0.0:
                E += lo * lo
                g[3 * i + d] -= 2.0 * lo
                g[3 * i + 2] += 2.0 * lo * dh
            hi = p + h - L
            if hi > 0.0:
                E += hi * hi
                g[3 * i + d] += 2.0 * hi
                g[3 * i + 2] += 2.0 * hi * dh
    if n < 2:
        return E
    # --- cell list (cell width >= sqrt(2): overlapping squares are in adjacent cells)
    nc = max(1, int(L / SQ2))
    w = L / nc
    head = np.full(nc * nc, -1, dtype=np.int64)
    nxt = np.empty(n, dtype=np.int64)
    cell = np.empty(n, dtype=np.int64)
    for i in range(n):
        a = min(nc - 1, max(0, int(math.floor(x[3 * i] / w))))
        b = min(nc - 1, max(0, int(math.floor(x[3 * i + 1] / w))))
        cell[i] = a * nc + b
        nxt[i] = head[a * nc + b]
        head[a * nc + b] = i
    for i in range(n):
        a0 = cell[i] // nc; b0 = cell[i] % nc
        xi = x[3 * i]; yi = x[3 * i + 1]; ti = x[3 * i + 2]
        ci = math.cos(ti); si = math.sin(ti)
        for a in range(max(0, a0 - 1), min(nc, a0 + 2)):
            for b in range(max(0, b0 - 1), min(nc, b0 + 2)):
                j = head[a * nc + b]
                while j >= 0:
                    if j > i:
                        dx = x[3 * j] - xi; dy = x[3 * j + 1] - yi
                        if dx * dx + dy * dy < 2.0:
                            tj = x[3 * j + 2]
                            cj = math.cos(tj); sj = math.sin(tj)
                            dt = ti - tj
                            cd = math.cos(dt); sd = math.sin(dt)
                            reach = 0.5 + 0.5 * (abs(cd) + abs(sd))
                            # four candidate axes: e1_i, e2_i, e1_j, e2_j
                            p0 = ci * dx + si * dy
                            p1 = -si * dx + ci * dy
                            p2 = cj * dx + sj * dy
                            p3 = -sj * dx + cj * dy
                            best = 0; pb = p0
                            if abs(p1) > abs(pb):
                                best = 1; pb = p1
                            if abs(p2) > abs(pb):
                                best = 2; pb = p2
                            if abs(p3) > abs(pb):
                                best = 3; pb = p3
                            gap = abs(pb) - reach
                            if gap < 0.0:
                                pen = -gap
                                E += pen * pen
                                f = -2.0 * pen          # dE/dgap
                                sg = 1.0 if pb >= 0.0 else -1.0
                                if best == 0:
                                    ux = ci; uy = si; dpi = p1; dpj = 0.0      # d a0/dti = a1
                                elif best == 1:
                                    ux = -si; uy = ci; dpi = -p0; dpj = 0.0    # d a1/dti = -a0
                                elif best == 2:
                                    ux = cj; uy = sj; dpi = 0.0; dpj = p3
                                else:
                                    ux = -sj; uy = cj; dpi = 0.0; dpj = -p2
                                dhdt = 0.5 * (-math.copysign(1.0, cd) * sd + math.copysign(1.0, sd) * cd)
                                g[3 * j] += f * sg * ux
                                g[3 * j + 1] += f * sg * uy
                                g[3 * i] -= f * sg * ux
                                g[3 * i + 1] -= f * sg * uy
                                g[3 * i + 2] += f * (sg * dpi - dhdt)
                                g[3 * j + 2] += f * (sg * dpj + dhdt)
                    j = nxt[j]
    return E


def energy(P, L):
    x = np.ascontiguousarray(P, dtype=float).ravel().copy()
    g = np.empty_like(x)
    return _energy_grad(x, float(L), g), g.reshape(-1, 3)


# ----------------------------------------------------------------------------- local solve

@njit(cache=True)
def _lbfgs(x, L, maxiter, m, e_tol, stall_window, stall_ratio):
    """In-place L-BFGS (two-loop recursion, Armijo backtracking) on E(.; L). Returns (E, nit).

    Same stopping rules as minimize_overlap. Pure numba: no Python call per iteration.
    """
    N = x.size
    S = np.zeros((m, N)); Y = np.zeros((m, N)); rho = np.zeros(m); al = np.zeros(m)
    g = np.empty(N); gn = np.empty(N); xn = np.empty(N); d = np.empty(N)
    E = _energy_grad(x, L, g)
    hist = np.empty(maxiter + 1)
    nmem = 0; head = 0; gamma = 1.0
    it = 0
    while it < maxiter and E >= e_tol:
        # two-loop recursion: d = -H g
        for k in range(N):
            d[k] = -g[k]
        for c in range(nmem):
            i = (head - 1 - c) % m
            a = rho[i] * np.dot(S[i], d)
            al[i] = a
            d -= a * Y[i]
        d *= gamma
        for c in range(nmem - 1, -1, -1):
            i = (head - 1 - c) % m
            b = rho[i] * np.dot(Y[i], d)
            d += (al[i] - b) * S[i]
        gd = np.dot(g, d)
        if gd >= 0.0:                      # not a descent direction: reset to steepest descent
            nmem = 0
            for k in range(N):
                d[k] = -g[k]
            gd = -np.dot(g, g)
        step = 1.0
        if nmem == 0:                      # first step: move at most 0.1 in length units
            gn2 = math.sqrt(-gd)
            if gn2 > 0:
                step = min(1.0, 0.1 / gn2)
        En = 0.0
        ok = False
        for _ in range(40):
            for k in range(N):
                xn[k] = x[k] + step * d[k]
            En = _energy_grad(xn, L, gn)
            if En <= E + 1e-4 * step * gd:
                ok = True
                break
            step *= 0.5
        if not ok:
            if nmem == 0:
                break                      # cannot decrease along steepest descent
            nmem = 0
            continue
        sy = 0.0; yy = 0.0
        for k in range(N):
            S[head, k] = xn[k] - x[k]
            Y[head, k] = gn[k] - g[k]
            sy += S[head, k] * Y[head, k]
            yy += Y[head, k] * Y[head, k]
        if sy > 1e-300 and yy > 0.0:
            rho[head] = 1.0 / sy
            gamma = sy / yy
            head = (head + 1) % m
            nmem = min(nmem + 1, m)
        for k in range(N):
            x[k] = xn[k]
            g[k] = gn[k]
        E = En
        hist[it] = E
        it += 1
        if it > stall_window and E > stall_ratio * hist[it - 1 - stall_window]:
            break
    return E, it


def minimize_overlap(P0, L, maxiter=4000, e_tol=E_FEAS, stall_window=150, stall_ratio=0.98):
    """L-BFGS on E(.; L) from P0. Returns (P, E, iterations).

    Stops when E < e_tol (feasible), when E fails to drop by a factor (1 - stall_ratio) over
    `stall_window` iterations (stuck at a positive-energy minimum), or at maxiter.
    """
    x = np.ascontiguousarray(P0, dtype=float).ravel().copy()
    E, nit = _lbfgs(x, float(L), int(maxiter), 12, e_tol, int(stall_window), stall_ratio)
    return x.reshape(-1, 3), E, nit


def compress(P, L, step0=0.02, step_min=2e-6, deadline=math.inf, maxiter=4000):
    """Shrink L from a layout P that is feasible (E < E_FEAS) at L.

    Returns (P_best, L_best): the smallest side at which E < E_FEAS was reached.
    """
    step = step0
    while step >= step_min and time.perf_counter() < deadline:
        Lt = L * (1.0 - step)
        Q = P.copy()
        Q[:, :2] *= Lt / L
        Q, E, _ = minimize_overlap(Q, Lt, maxiter=maxiter)
        if E < E_FEAS:
            P, L = Q, Lt
            step = min(step * 1.5, step0)
        else:
            step *= 0.5
    return P, L


def true_side(P):
    """Measured container side of P (penetrations are at most 1e-11 when E < E_FEAS)."""
    return geom.side_length(geom.normalize(P))
