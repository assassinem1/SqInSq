"""Numerical checks of the mathematics in docs/method.md (single core, short).
Run from the worktree root:  python verification/v5_doc_audit/check_math.py
"""
import math
import os
import sys

os.environ["NUMBA_NUM_THREADS"] = "1"
sys.path.insert(0, ".")
import numpy as np

from sqrelay import geom, energy, candidates as cand, moves, store

rng = np.random.default_rng(1)


def h(p):
    return 0.5 * (abs(math.cos(p)) + abs(math.sin(p)))


def hp(p):
    return 0.5 * (-np.sign(math.cos(p)) * math.sin(p) + np.sign(math.sin(p)) * math.cos(p))


def e1(t):
    return np.array([math.cos(t), math.sin(t)])


def e2(t):
    return np.array([-math.sin(t), math.cos(t)])


# ---- 1. section 2: reach identical on all four axes
worst = 0
for _ in range(2000):
    ti, tj = rng.uniform(0, 7, 2)
    for u in (e1(ti), e2(ti), e1(tj), e2(tj)):
        pi_ = 0.5 * (abs(u @ e1(ti)) + abs(u @ e2(ti)))
        pj = 0.5 * (abs(u @ e1(tj)) + abs(u @ e2(tj)))
        worst = max(worst, abs(pi_ + pj - (0.5 + h(ti - tj))))
print("1. max |sum of half-projections - (1/2+h(ti-tj))| over the 4 axes:", worst)


# ---- 2. section 6: the four partial derivatives of G
def G(c, th, k, sigma):
    ua = sigma * e1(th[0] + k * math.pi / 2)
    return ua @ (c[1] - c[0]) - 0.5 - h(th[0] - th[1])


mx = 0
eps = 1e-6
for _ in range(500):
    c = rng.uniform(0, 3, (2, 2))
    th = rng.uniform(0, 6, 2)
    k = int(rng.integers(4))
    s = rng.choice([-1, 1])
    u = s * e1(th[0] + k * math.pi / 2)
    d = c[1] - c[0]
    an = {"cb": u, "ca": -u, "tha": (-u[1] * d[0] + u[0] * d[1]) - hp(th[0] - th[1]), "thb": hp(th[0] - th[1])}
    fd = {}
    for name, idx in (("cb", 1), ("ca", 0)):
        g = []
        for q in range(2):
            c2 = c.copy(); c2[idx, q] += eps
            c3 = c.copy(); c3[idx, q] -= eps
            g.append((G(c2, th, k, s) - G(c3, th, k, s)) / (2 * eps))
        fd[name] = np.array(g)
    for name, idx in (("tha", 0), ("thb", 1)):
        t2 = th.copy(); t2[idx] += eps
        t3 = th.copy(); t3[idx] -= eps
        fd[name] = (G(c, t2, k, s) - G(c, t3, k, s)) / (2 * eps)
    for key in an:
        mx = max(mx, np.max(np.abs(np.asarray(an[key]) - fd[key])))
print("2. max |analytic - FD| for dG/dc_b, dG/dc_a, dG/dtheta_a, dG/dtheta_b:", mx)

# ---- 3. branch argument
S = np.array([[1, 1], [1, -1], [-1, 1], [-1, -1]], float)


def vals(p):
    return 0.5 * (S[:, 0] * math.cos(p) + S[:, 1] * math.sin(p))


viol = 0
maxrate = 0
for _ in range(20000):
    rth = rng.uniform(0.01, 0.3)
    p0 = rng.uniform(0, 7)
    dp = rng.uniform(-2 * rth, 2 * rth)
    v0, v1 = vals(p0), vals(p0 + dp)
    m = int(np.argmax(v0))
    for s in range(4):
        if v0[m] - v0[s] > 2 * math.sqrt(2) * rth and v1[s] > v1[m] + 1e-15:
            viol += 1
        if abs(dp) > 1e-9:
            maxrate = max(maxrate, abs((v1[s] - v0[s]) - (v1[m] - v0[m])) / abs(dp))
print("3. pair-row branch-drop violations (2 sqrt2 r_th):", viol, "; max rate of branch difference:", maxrate, "(sqrt2 = 1.4142)")
viol = 0
for _ in range(20000):
    rth = rng.uniform(0.01, 0.3)
    p0 = rng.uniform(0, 7)
    dp = rng.uniform(-rth, rth)
    v0, v1 = vals(p0), vals(p0 + dp)
    m = int(np.argmax(v0))
    for s in range(4):
        if v0[m] - v0[s] > 1.5 * rth and v1[s] > v1[m] + 1e-15:
            viol += 1
print("   containment branch-drop violations (1.5 r_th):", viol)


# ---- 4. energy gradient: formulas of the document vs energy.energy vs finite differences
def doc_E_grad(P, L):
    n = len(P)
    E = 0.0
    g = np.zeros_like(P)
    for i in range(n):
        x, y, t = P[i]
        hh, hd = h(t), hp(t)
        for d, z in ((0, x), (1, y)):
            lo, hi = hh - z, z + hh - L
            if lo > 0:
                E += lo ** 2; g[i, d] -= 2 * lo; g[i, 2] += 2 * lo * hd
            if hi > 0:
                E += hi ** 2; g[i, d] += 2 * hi; g[i, 2] += 2 * hi * hd
    for i in range(n):
        for j in range(i + 1, n):
            d = P[j, :2] - P[i, :2]
            if d @ d >= 2:
                continue
            ti, tj = P[i, 2], P[j, 2]
            axes = [(e1(ti), "i", 1), (e2(ti), "i", 2), (e1(tj), "j", 1), (e2(tj), "j", 2)]
            u, own, k = max(axes, key=lambda a: abs(a[0] @ d))
            p = 0.5 + h(ti - tj) - abs(u @ d)
            if p <= 0:
                continue
            E += p * p
            vs = np.sign(u @ d)
            g[j, :2] += -2 * p * vs * u
            g[i, :2] += 2 * p * vs * u
            if own == "i":
                e2d = (e2(ti) @ d) if k == 1 else -(e1(ti) @ d)
                g[i, 2] += -2 * p * (vs * e2d - hp(ti - tj))
                g[j, 2] += -2 * p * hp(ti - tj)
            else:  # "symmetrically": swap i<->j (d -> -d, phi -> tj - ti)
                dd = -d
                vs2 = np.sign(u @ dd)
                e2d = (e2(tj) @ dd) if k == 1 else -(e1(tj) @ dd)
                g[j, 2] += -2 * p * (vs2 * e2d - hp(tj - ti))
                g[i, 2] += -2 * p * hp(tj - ti)
    return E, g


mxd = mxf = 0
for trial in range(60):
    n = int(rng.integers(3, 14))
    L = rng.uniform(2, 4)
    P = np.column_stack([rng.uniform(0.3, L - 0.3, n), rng.uniform(0.3, L - 0.3, n), rng.uniform(0, 7, n)])
    E0, G0 = energy.energy(P, L)
    Ed, Gd = doc_E_grad(P, L)
    mxd = max(mxd, abs(E0 - Ed), np.max(np.abs(G0 - Gd)))
    Gf = np.zeros_like(P)
    for a in range(n):
        for b in range(3):
            P2 = P.copy(); P2[a, b] += 1e-6
            P3 = P.copy(); P3[a, b] -= 1e-6
            Gf[a, b] = (energy.energy(P2, L)[0] - energy.energy(P3, L)[0]) / 2e-6
    mxf = max(mxf, np.max(np.abs(G0 - Gf)) / (1 + np.max(np.abs(G0))))
print("4. |code - document formulas| (E and gradient):", mxd, "; rel |code gradient - FD|:", mxf)

# ---- 5. Lemma 1
mn = 1
for _ in range(60):
    L = rng.uniform(4, 8)
    t = rng.uniform(0.05, 1.5)
    s1, s2 = 1 + rng.uniform(0, .5, 2)
    sh = rng.uniform(-1.5, 1.5)
    C = cand.lattice(L, t, rng.random(), rng.random(), s1, s2, sh)
    if len(C) > 1:
        _, g, _ = geom.pair_gaps(C)
        mn = min(mn, g.min())
print("5. min pair gap over random sheared lattices with s1,s2>=1:", mn)
C = cand.lattice(6, 0.4, 0.2, 0.3, 1.0, 0.9, 0.0)
_, g, _ = geom.pair_gaps(C)
print("   same with s2=0.9 (must be negative):", g.min())

# ---- 6. Lemma 3
bad = 0
mn = 9
cnt = 0
for _ in range(300):
    n = int(rng.integers(4, 10))
    L = 3.5
    P = np.column_stack([rng.uniform(0.4, L - .4, n), rng.uniform(0.4, L - .4, n), rng.uniform(0, 7, n)])
    P, _, _ = energy.minimize_overlap(P, L, maxiter=300)
    g0 = geom.min_gap(P)
    if g0 > 2e-9 or g0 < -1e-6:
        continue
    cnt += 1
    Q = store.finalize(P)
    g1 = geom.min_gap(Q)
    mn = min(mn, g1 - 2e-9)
    if g1 < 2e-9 - 1e-15:
        bad += 1
print("6. finalize on %d relaxed layouts: violations of gap >= mu: %d; min(g'-mu) = %.3e" % (cnt, bad, mn))
for g in (-1e-7, -1e-9, 0.0, 1e-9, 1.9e-9):
    s = 1 + (2e-9 - g) / (1 + min(g, 0))
    rho = 1 + rng.uniform(0, .4)
    gp = s * (rho + g) - rho
    print("   g_min=%+.1e  s-1=%.3e  worst-case g'-mu=%.3e" % (g, s - 1, gp - 2e-9))

# ---- 7. strip extension
for L in (2.7071067811865475, 3.0, 4.0, 3.9999999999, 5.5):
    P = np.array([[0.5, 0.5, 0.0], [L - 0.5, L - 0.5, 0.0]])
    Q = moves.extend_strip(P)
    K = int(math.floor(L + 1e-9))
    _, g, _ = geom.pair_gaps(Q)
    print("7. L=%.10f K=%d added=%d (2K+1=%d) side=%.10f (L+1=%.10f) min gap=%.3e"
          % (L, K, len(Q) - 2, 2 * K + 1, geom.side_length(Q), L + 1, g.min()))

# ---- 8. Lemma 2 radius
r = 0.25
cut = 2 * math.sqrt(2) * r + 1e-9
worst = 9
for _ in range(20000):
    d0 = math.sqrt(2) + cut + rng.uniform(0, 0.1)
    ang = rng.uniform(0, 6.3)
    c1 = d0 * np.array([math.cos(ang), math.sin(ang)])
    s = rng.uniform(-r, r, 4)
    worst = min(worst, np.hypot(*(c1 + s[2:] - s[:2])))
print("8. min post-move centre distance of pairs left out of the LP:", worst, "; sqrt2 =", math.sqrt(2))

# ---- 9. fit(): the affine map of section 8 (document: [h_i, s-h_i] -> [h_i, L-h_i])
P = np.array([[0.5, 0.5, 0.0], [2.2, 2.2, math.pi / 4], [0.5, 2.5, 0.0], [2.5, 0.5, 0.0]])
P = geom.normalize(P)
s = geom.side_length(P)
Lt = s - 0.1
Q = geom.fit(P, Lt)
hq = geom.half_extent(Q[:, 2])
print("9. tilted square at the far wall: centre %.6f -> %.6f, document target L-h = %.6f (side %.4f -> %.4f)"
      % (P[1, 0], Q[1, 0], Lt - hq[1], s, Lt))

# ---- 9b. proper case: a tilted square whose centre is at the far wall, s - h
P = np.array([[0.5, 0.5, 0.0], [3 - math.sqrt(2) / 2, 1.5, math.pi / 4], [0.5, 2.5, 0.0]])
P = geom.normalize(P)
s = geom.side_length(P)
Lt = s - 0.1
Q = geom.fit(P, Lt)
hq = geom.half_extent(Q[:, 2])
print("9b. tilted square at far wall: x %.6f -> %.6f; document target L_try-h = %.6f; overshoot of the wall = %.3e"
      % (P[1, 0], Q[1, 0], Lt - hq[1], Q[1, 0] + hq[1] - Lt))
