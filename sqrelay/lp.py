"""Contact-LP squeeze: a local polisher for layouts of unit squares (direction D2, unchanged).

Layout P: (n, 3) array of centre x, centre y, angle theta. Container is [0, L]^2.

Separation model (one fixed axis per pair). For pair (i, j) choose the edge normal with the
largest separating-axis gap (the "owner" a is the square the normal belongs to, b is the other):
    u = sigma (cos(theta_a + k pi/2), sin(theta_a + k pi/2)),   u . (c_b - c_a) > 0
    g = u . (c_b - c_a) - 1/2 - h(phi),   phi = theta_a - theta_b,
    h(phi) = 1/2 (|cos phi| + |sin phi|) = max over signs s of 1/2 (s1 cos phi + s2 sin phi).
g >= 0 on a fixed axis is SUFFICIENT for the pair to be disjoint (separating axis theorem), so
fixing the axis is conservative. With all angles fixed, g is linear in the centres, so
    min L  s.t.  g_ij >= margin (near pairs),  h(theta_i) <= x_i, y_i <= L - h(theta_i)
is an exact LP (translation LP). Each sign branch s of h is a smooth "contact type" (vertex of
b against an edge of a); we write one row per branch that is near-active, so the max is exact.

Rotation SLP: linearize every branch row in (x, y, theta) and solve the LP inside the trust
region |dx|, |dy| <= r, |dtheta| <= r_th. The candidate is then made exactly feasible by the
translation LP at its new (fixed) angles and accepted only if the true L decreased.

Far pairs: a unit square lies inside the disc of radius sqrt(2)/2 about its centre for every
angle, so two squares with centre distance > sqrt(2) cannot meet. With each centre moving at
most r in L-inf (<= sqrt(2) r in L2), pairs with distance >= sqrt(2) + 2 sqrt(2) r + 1e-9 cannot
collide inside the trust region and are left out of the LP. The trust region therefore makes the
LP exact with respect to far pairs; no global constraints are needed.
"""
import math
import time

import numpy as np
import scipy.sparse as sp
from scipy.optimize import linprog

from . import geom

SQRT2 = math.sqrt(2.0)
SIGNS = np.array([[1.0, 1.0], [1.0, -1.0], [-1.0, 1.0], [-1.0, -1.0]])
# Tolerances 1e-10 made HiGHS cycle for minutes on some degenerate SLP LPs (n = 96); 1e-9 with
# a 2e-9 margin keeps true gaps >= ~1e-9, and every LP is capped at 2 s (timeout = rejected step).
LP_OPTS = {"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9,
           "presolve": True, "time_limit": 2.0}


def _branches(phi, tol):
    """Sign branches of h(phi) = max_s 1/2 (s1 cos + s2 sin) within tol of the max.

    Returns (rows, signs index, value, derivative wrt phi) for the active branches.
    """
    c, s = np.cos(phi), np.sin(phi)
    val = 0.5 * (SIGNS[None, :, 0] * c[:, None] + SIGNS[None, :, 1] * s[:, None])   # (m, 4)
    der = 0.5 * (-SIGNS[None, :, 0] * s[:, None] + SIGNS[None, :, 1] * c[:, None])
    act = val >= val.max(axis=1, keepdims=True) - tol - 1e-12
    rows, br = np.nonzero(act)
    return rows, val[rows, br], der[rows, br]


def contact_axes(P, pairs):
    """Best edge-normal axis of each pair as (owner a, other b, axis angle alpha, sign sigma)."""
    I, J = pairs[:, 0], pairs[:, 1]
    d = P[J, :2] - P[I, :2]
    ti, tj = P[I, 2], P[J, 2]
    alpha = np.stack([ti, ti + geom.HALF_PI, tj, tj + geom.HALF_PI], axis=1)
    proj = np.cos(alpha) * d[:, 0:1] + np.sin(alpha) * d[:, 1:2]
    g = np.abs(proj) - (0.5 + geom.half_extent(ti - tj))[:, None]
    best = np.argmax(g, axis=1)
    rows = np.arange(len(pairs))
    pj = proj[rows, best]
    own_j = best >= 2
    a = np.where(own_j, J, I)
    b = np.where(own_j, I, J)
    sigma = np.where(pj >= 0, 1.0, -1.0) * np.where(own_j, -1.0, 1.0)
    return a, b, alpha[rows, best], sigma


def lp_step(P, r, r_th, margin=2e-9, gravity=1e-4, axes_from=None):
    """One linearized LP around P. Returns (P_new, L_lp) or (None, nan) if the LP failed.

    r_th = 0 gives the exact translation LP. Variables: dx (n), dy (n), dtheta (n), L.
    axes_from: optional layout to read the contact axes from (default P).
    """
    n = len(P)
    nv = 3 * n + 1
    IX, IY, IT, IL = 0, n, 2 * n, 3 * n
    rows_i, rows_j, rows_v, rhs = [], [], [], []
    nrow = 0

    def add(cols, vals, b):
        # rows_* lists of arrays; each call adds len(b) rows, cols/vals are lists of (m,) arrays
        nonlocal nrow
        m = len(b)
        ridx = np.arange(nrow, nrow + m)
        for c_, v_ in zip(cols, vals):
            rows_i.append(ridx)
            rows_j.append(np.asarray(c_, dtype=int) * np.ones(m, dtype=int))
            rows_v.append(np.asarray(v_, dtype=float) * np.ones(m))
        rhs.append(b)
        nrow += m

    # --- separation rows: -grad . delta <= g0 - margin ---
    if n >= 2:
        pairs = geom.near_pairs(P, cutoff=2 * SQRT2 * r + 1e-9)
        if len(pairs):
            Q = P if axes_from is None else axes_from
            a, b, alpha, sigma = contact_axes(Q, pairs)
            # owner's axis rotates rigidly with theta_a: alpha - theta_a is a multiple of pi/2
            off = alpha - Q[a, 2]
            alpha = P[a, 2] + off
            ux, uy = sigma * np.cos(alpha), sigma * np.sin(alpha)
            dxab, dyab = P[b, 0] - P[a, 0], P[b, 1] - P[a, 1]
            proj = ux * dxab + uy * dyab
            phi = P[a, 2] - P[b, 2]
            k, hv, hd = _branches(phi, 3.0 * r_th)
            a, b, ux, uy, proj = a[k], b[k], ux[k], uy[k], proj[k]
            dxab, dyab = dxab[k], dyab[k]
            g0 = proj - 0.5 - hv
            dth_a = (-uy * dxab + ux * dyab) - hd
            dth_b = hd
            add([IX + b, IY + b, IX + a, IY + a, IT + a, IT + b],
                [-ux, -uy, ux, uy, -dth_a, -dth_b], g0 - margin)

    # --- containment rows (h(theta) has the same branch structure) ---
    k, hv, hd = _branches(P[:, 2], 1.5 * r_th)
    x, y = P[k, 0], P[k, 1]
    one = np.ones(len(k))
    # x - h - h' dth + dx >= 0  ->  -dx + h' dth <= x - h
    add([IX + k, IT + k], [-one, hd], x - hv)
    add([IY + k, IT + k], [-one, hd], y - hv)
    # x + dx + h + h' dth <= L  ->  dx + h' dth - L <= -x - h
    add([IX + k, IT + k, np.full(len(k), IL)], [one, hd, -one], -x - hv)
    add([IY + k, IT + k, np.full(len(k), IL)], [one, hd, -one], -y - hv)

    A = sp.csr_matrix((np.concatenate(rows_v), (np.concatenate(rows_i), np.concatenate(rows_j))),
                      shape=(nrow, nv))
    bvec = np.concatenate(rhs)
    cvec = np.zeros(nv)
    cvec[IL] = 1.0
    cvec[IX:IT] = gravity / max(n, 1)     # weak pull towards the origin: consolidates holes
    bounds = [(-r, r)] * (2 * n) + [(-r_th, r_th)] * n + [(0, None)]
    res = linprog(cvec, A_ub=A, b_ub=bvec, bounds=bounds, method="highs", options=LP_OPTS)
    if res.status != 0:
        return None, math.nan
    dv = res.x
    Pn = P.copy()
    Pn[:, 0] += dv[IX:IY]
    Pn[:, 1] += dv[IY:IT]
    Pn[:, 2] += dv[IT:IL]
    return Pn, float(dv[IL])


def translate_squeeze(P, r=0.25, max_iter=30, tol=1e-10, margin=2e-9):
    """Pure-translation contact LP, iterated with re-chosen axes. Angles are never changed.

    Accepts an overlapping P (the first LP repairs it). Returns (P, L) or (None, nan).
    """
    P = geom.as_layout(P).copy()
    best, Lbest = None, math.inf
    cur = P
    for it in range(max_iter):
        Pn, _ = lp_step(cur, r, 0.0, margin=margin)
        if Pn is None:
            break
        Ln = geom.side_length(Pn)
        if geom.min_gap(Pn) < -1e-9:      # should not happen: the LP is exact
            break
        if Ln < Lbest - tol:
            best, Lbest, cur = Pn, Ln, Pn
        else:
            break
    return best, Lbest


def squeeze(P, rotate=True, r0=0.05, r_th0=0.05, r_max=0.3, r_min=1e-6, max_iter=400,
            time_limit=None, margin=2e-9, verbose=False):
    """Locally shrink the container of a layout with the Contact-LP squeeze.

    Parameters
    ----------
    P : (n, 3) array, centre x, centre y, theta. May overlap slightly (it is repaired first by
        the translation LP with trust region 0.25).
    rotate : if False, only the pure-translation LP is iterated (angles fixed).
    r0, r_th0 : initial trust radii for centre moves (L-inf) and angle moves (radians).
    r_max, r_min : trust-radius cap and stopping threshold.
    max_iter, time_limit : iteration cap and wall-clock cap in seconds.

    Returns
    -------
    P : (n, 3) layout, normalized (bbox at origin), min gap >= ~margin, and side length never
        larger than the repaired input. If the input cannot be repaired, it is returned unchanged.
    """
    t0 = time.perf_counter()
    P = geom.normalize(geom.as_layout(P))
    n = len(P)
    if n == 1:
        return np.array([[0.5, 0.5, 0.0]])
    Pt, L = translate_squeeze(P, margin=margin)
    if Pt is None:
        return P
    P = Pt
    if not rotate:
        return geom.normalize(P)
    r, rth = r0, r_th0
    for it in range(max_iter):
        if time_limit is not None and time.perf_counter() - t0 > time_limit:
            break
        cand, Lpred = lp_step(P, r, rth, margin=margin)
        if cand is None:
            r *= 0.5; rth *= 0.5
            if r < r_min:
                break
            continue
        pred = L - Lpred
        if pred < 1e-10:
            break       # LP-stationary for this topology
        pol, Ln = translate_squeeze(cand, r=max(0.05, 2 * r), max_iter=3, margin=margin)
        if pol is not None and Ln < L - 1e-12:
            ratio = (L - Ln) / pred
            P, L = pol, Ln
            if ratio > 0.5:
                r, rth = min(2 * r, r_max), min(2 * rth, r_max)
            elif ratio < 0.1:
                r, rth = 0.5 * r, 0.5 * rth
        else:
            r, rth = 0.3 * r, 0.3 * rth
        if verbose:
            print(f"it {it:3d} L {L:.9f} pred {pred:.2e} r {r:.2e}")
        if r < r_min:
            break
    return geom.normalize(P)
