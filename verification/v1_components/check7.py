"""Check 7: overlap energy, gradient, minimize_overlap, compress."""
import math, time
from common import *
import numpy as np
from sqrelay import energy as en, lp, geom

rng = np.random.default_rng(707)
res = {}


def E_ref(P, L):
    """Own overlap energy: own SAT gaps (all pairs within 1.5) + wall violations from own corner extents."""
    P = np.asarray(P, float).reshape(-1, 3)
    pr = close_pairs(P, 1.5)
    g = my_gap_pairs(P, pr)
    E = float((np.maximum(0, -g) ** 2).sum())
    C = my_corners(P)                        # (n,4,2)
    lo = C.min(1)                            # (n,2)
    hi = C.max(1)
    E += float((np.maximum(0, -lo) ** 2).sum()) + float((np.maximum(0, hi - L) ** 2).sum())
    return E


def to_origin(P):
    x0, _, y0, _ = my_bbox(P)
    Q = np.array(P, float)
    Q[:, 0] -= x0
    Q[:, 1] -= y0
    return Q


# ---------------- 7a: E == 0 on feasible, > 0 on infeasible, and E == own reference
feas = []
for it in range(60):
    n = int(rng.integers(3, 40))
    feas.append(to_origin(loose_grid(rng, n, float(rng.uniform(0.0, .2)), float(rng.uniform(0.0, 0.4)))))
for it in range(40):
    P, L = ip_layout(rng, (2.7, 4.8))
    if len(P) >= 2:
        feas.append(to_origin(P))
for P in list(feas[:30]):
    Q, _ = lp.translate_squeeze(P)
    feas.append(Q)
    feas.append(lp.squeeze(P, time_limit=5))
Ez_max, nz, worst_ref_rel = 0.0, 0, 0.0
bad_feas = []
for P in feas:
    mg = min_gap_ref(P)
    if mg < -1e-13:
        continue            # not feasible by own test, skip
    s = my_side(P)
    for slack in (0.0, 0.3):
        L = s + slack
        E, g = en.energy(P, L)
        nz += 1
        Ez_max = max(Ez_max, E)
        if E >= 1e-20:
            bad_feas.append(dict(P=P.tolist(), L=L, E=E))
infeas, n_pos, bad_pos, rel = 0, 0, [], 0.0
for it in range(400):
    n = int(rng.integers(2, 30))
    L = float(rng.uniform(0.6, 1.3) * math.sqrt(n)) + 0.5
    spread = rng.choice([1.0, 1.3])
    P = np.column_stack([rng.uniform(-0.3, L + 0.3, n) * spread, rng.uniform(-0.3, L + 0.3, n) * spread, rng.uniform(0, 2 * math.pi, n)])
    E, _ = en.energy(P, L)
    Er = E_ref(P, L)
    rel = max(rel, abs(E - Er) / max(Er, 1e-30))
    infeasible_ref = Er > 0
    if infeasible_ref:
        n_pos += 1
        if not E > 0:
            bad_pos.append(dict(P=P.tolist(), L=L, E=E, Er=Er))
# tiny penetration > 1e-6 on tight layout is positive
tiny_pos = 0
for it in range(100):
    P, L = ip_layout(rng, (2.7, 4.6))
    if len(P) < 3:
        continue
    P = to_origin(P)
    Q = P.copy()
    Q[:, :2] *= 1 - 1e-4          # shrinks, creates overlaps >= ~1e-4 * (some contact)
    E, _ = en.energy(Q, my_side(P))
    if E_ref(Q, my_side(P)) > 1e-12:
        tiny_pos += 1
        assert E > 1e-14, (E,)
res["7a_zero_and_positive"] = dict(feasible_instances=len(feas), evaluations_feasible=nz, max_E_on_feasible=Ez_max, n_E_ge_1e20_on_feasible=len(bad_feas),
                                    random_infeasible=400, infeasible_with_own_E_positive=n_pos, E_not_positive_on_infeasible=len(bad_pos),
                                    max_rel_diff_E_vs_own_reference=rel, shrunk_layouts_positive_E=tiny_pos, examples=bad_feas[:2] + bad_pos[:2])

# ---------------- 7b: gradient at ALL coordinates vs central differences
H1, H2 = 1e-6, 1e-5
worst_rel_smooth, worst_abs_smooth = 0.0, 0.0
n_coords, n_kink, kink_rel = 0, 0, []
worst_case = None
n_layouts = 300
for it in range(n_layouts):
    n = int(rng.integers(3, 16))
    L = float(rng.uniform(0.7, 1.2) * math.sqrt(n) + 0.3)
    P = np.column_stack([rng.uniform(0, L, n), rng.uniform(0, L, n), rng.uniform(0, 2 * math.pi, n)])
    E0, G = en.energy(P, L)
    x0 = P.ravel().copy()
    for k in range(3 * n):
        fds = []
        for h in (H1, H2):
            xp, xm = x0.copy(), x0.copy()
            xp[k] += h
            xm[k] -= h
            fds.append((en.energy(xp.reshape(-1, 3), L)[0] - en.energy(xm.reshape(-1, 3), L)[0]) / (2 * h))
        g = G.ravel()[k]
        n_coords += 1
        scale = max(abs(g), abs(fds[0]), 1.0)
        # kink detector: two step sizes of central FD disagree -> a non-smooth point lies within 1e-5
        kink = abs(fds[0] - fds[1]) > 1e-4 * scale
        rel = abs(g - fds[0]) / scale
        if kink:
            n_kink += 1
            kink_rel.append(rel)
        else:
            if rel > worst_rel_smooth:
                worst_rel_smooth = rel
                worst_case = dict(it=it, coord=k, grad=g, fd1=fds[0], fd2=fds[1], n=n, L=L, P=P.tolist())
            worst_abs_smooth = max(worst_abs_smooth, abs(g - fds[0]))
res["7b_gradient"] = dict(layouts=n_layouts, coordinates=n_coords, smooth_coords=n_coords - n_kink,
                          worst_rel_err_smooth_coords=worst_rel_smooth, worst_abs_err_smooth=worst_abs_smooth,
                          kink_flagged_coords=n_kink, kink_median_rel=float(np.median(kink_rel)) if kink_rel else None,
                          kink_max_rel=float(np.max(kink_rel)) if kink_rel else None, worst_case_smooth=worst_case)
save("check7_gradient_worst.json", worst_case)


# ---------------- 7b2: gradient at exact kinks, two squares only (one pair, no wall terms): the gradient should equal
# a one-sided slope of E along each coordinate (a kink in a single piece selects one side)
ncoord, n_dis_central, n_match_onesided, n_bad = 0, 0, 0, 0
worst_bad = None
for it in range(1500):
    L = 20.0
    ang = rng.choice([0.0, math.pi / 2, math.pi, 0.3, math.pi / 4, math.pi / 4 + 0.5], 2)
    d = np.round(rng.uniform(-1.3, 1.3, 2) * 8) / 8
    P = np.array([[10.0, 10.0, ang[0]], [10.0 + d[0], 10.0 + d[1], ang[1]]])
    E0, G = en.energy(P, L)
    if E0 == 0:
        continue
    x0 = P.ravel().copy()
    h = 1e-7
    for k in range(6):
        xp, xm = x0.copy(), x0.copy()
        xp[k] += h
        xm[k] -= h
        Ep = en.energy(xp.reshape(-1, 3), L)[0]
        Em = en.energy(xm.reshape(-1, 3), L)[0]
        fwd, bwd = (Ep - E0) / h, (E0 - Em) / h
        cen = (Ep - Em) / (2 * h)
        g = G.ravel()[k]
        sc = max(1.0, abs(g), abs(fwd), abs(bwd))
        ncoord += 1
        if abs(g - cen) > 1e-4 * sc:
            n_dis_central += 1
            lo, hi = min(fwd, bwd), max(fwd, bwd)
            if abs(g - fwd) <= 1e-4 * sc or abs(g - bwd) <= 1e-4 * sc:
                n_match_onesided += 1
            else:
                n_bad += 1
                worst_bad = dict(P=P.tolist(), L=L, coord=k, g=g, fwd=fwd, bwd=bwd, cen=cen)
res["7b2_kinks_two_squares"] = dict(coordinates=ncoord, central_fd_disagrees_at_kink=n_dis_central,
                        g_equals_one_sided_slope=n_match_onesided, g_matches_neither=n_bad, worst=worst_bad)


# is -g still a descent direction at those kink layouts? (what L-BFGS relies on)
nk, ndesc, nfail_desc = 0, 0, 0
for it in range(1500):
    ang = rng.choice([0.0, math.pi / 2, math.pi, 0.3, math.pi / 4, math.pi / 4 + 0.5], 2)
    d = np.round(rng.uniform(-1.3, 1.3, 2) * 8) / 8
    P = np.array([[10.0, 10.0, ang[0]], [10.0 + d[0], 10.0 + d[1], ang[1]]])
    E0, G = en.energy(P, 20.0)
    if E0 == 0:
        continue
    nk += 1
    gn = np.linalg.norm(G)
    if gn == 0:
        continue
    al = 1e-6 / gn
    E1 = en.energy(P - al * G, 20.0)[0]
    if E1 < E0:
        ndesc += 1
    else:
        nfail_desc += 1
res["7b2_kinks_two_squares"].update(layouts=nk, minus_g_is_descent=ndesc, minus_g_not_descent=nfail_desc)

# ---------------- 7c: minimize_overlap never increases E; returned E consistent; feasibility when E < 1e-22
n_min, inc, e_mismatch, feas_hits, hit_gap, hit_cont = 0, 0, 0, 0, math.inf, 0
reached = 0
for it in range(120):
    n = int(rng.integers(4, 25))
    L = float(rng.uniform(1.0, 1.3) * math.sqrt(n) + 0.3)
    P = np.column_stack([rng.uniform(0.5, L - .5, n), rng.uniform(0.5, L - .5, n), rng.uniform(0, math.pi / 2, n)])
    E0, _ = en.energy(P, L)
    Q, E1, nit = en.minimize_overlap(P, L)
    n_min += 1
    Ec, _ = en.energy(Q, L)
    if E1 > E0:
        inc += 1
    if abs(Ec - E1) > 1e-12 * max(1.0, abs(E1)) + 1e-30:
        e_mismatch += 1
    if E1 < en.E_FEAS:
        feas_hits += 1
        hit_gap = min(hit_gap, min_gap_ref(Q))
        if not contained(Q, L, 1e-10):
            hit_cont += 1
res["7c_minimize"] = dict(runs=n_min, E_increased=inc, returned_E_differs_from_recomputed=e_mismatch, reached_feasible=feas_hits,
                          worst_own_min_gap_when_E_below_1e22=hit_gap, not_contained_within_1e10=hit_cont)

# ---------------- 7d: compress
srcs = []
for P in feas:
    if min_gap_ref(P) >= -1e-13 and len(P) >= 3 and len(P) <= 30:
        srcs.append(P)
srcs = srcs[:60]
ncomp, Ebad, Lup, gapw, contbad, shrunk = 0, 0, 0, math.inf, 0, 0
Emax = 0.0
worst_ex = None
t0 = time.time()
for P in srcs:
    L0 = my_side(P) * (1 + 1e-9)
    E0, _ = en.energy(P, L0)
    if E0 >= en.E_FEAS:
        continue
    Q, L1 = en.compress(P.copy(), L0)
    ncomp += 1
    E1, _ = en.energy(Q, L1)
    Emax = max(Emax, E1)
    if not E1 < 1e-22:
        Ebad += 1
        worst_ex = dict(P=P.tolist(), L0=L0, L1=L1, E1=E1)
    if L1 > L0 + 1e-15:
        Lup += 1
    if L1 < L0 - 1e-6:
        shrunk += 1
    gapw = min(gapw, min_gap_ref(Q))
    if not contained(Q, L1, 1e-10):
        contbad += 1
res["7d_compress"] = dict(runs=ncomp, E_not_below_1e22=Ebad, max_E_at_returned_side=Emax, side_increased=Lup, strictly_shrunk=shrunk,
                          worst_own_min_gap=gapw, not_contained_within_1e10=contbad, seconds=time.time() - t0, example=worst_ex)
save("check7.json", res)
for k, v in res.items():
    print(k, v)
