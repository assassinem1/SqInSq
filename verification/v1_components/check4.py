"""Check 4: StructureIP solutions, solve_exact, line limit, exhaustive MIS on tiny pools."""
import math, time, itertools
from common import *
import numpy as np
from sqrelay import candidates as cand, structure as st, store

rng = np.random.default_rng(404)
res = {}


def rand_pool(rng, Lrange=(2.5, 4.6), maxN=450):
    while True:
        L = float(rng.uniform(*Lrange))
        specs = []
        for _ in range(int(rng.integers(1, 3))):
            t = float(rng.choice([math.pi / 4, rng.uniform(0.05, 1.5), rng.uniform(0.6, 0.79)]))
            if rng.random() < .3:
                specs.append((t, float(rng.random()), float(rng.random()), 1 + float(rng.uniform(0, .3)), 1 + float(rng.uniform(0, .3)), 0.0))
            else:
                specs.append((t, float(rng.random()), float(rng.random())))
        corners = cand.CORNER_SETS[str(rng.choice(["all", "all", "diagA", "diagB"]))]
        C, tilted, gid = cand.build_pool(L, specs, corners)
        if 4 <= len(C) <= maxN:
            return L, C, tilted, gid


def line_scan_max(P, L, tol=0.0, eps=0.0):
    """Own scan: max number of axis-aligned squares (angle = multiple of pi/2) crossed by an interior
    horizontal or vertical line (distance > 1 + tol from both walls). A line crosses a square when it is
    inside its extent by more than eps. Lines: midpoints between consecutive distinct endpoints (gaps
    > 4 eps) plus a dense grid of 4000 lines."""
    ax = np.abs(np.remainder(P[:, 2] + 1e-12, math.pi / 2)) < 1e-9
    A = P[ax]
    best = 0
    if len(A) == 0 or L <= 2:
        return 0
    for d in (0, 1):
        lo, hi = A[:, d] - .5, A[:, d] + .5
        bp = np.unique(np.r_[lo, hi, 1.0, L - 1.0])
        ok = np.diff(bp) > 4 * eps
        mids = 0.5 * (bp[:-1] + bp[1:])[ok]
        dense = np.linspace(1.0, L - 1.0, 4001)[1:-1]
        for c in np.r_[mids, dense]:
            if c > 1.0 + tol and c < L - 1.0 - tol:
                cnt = int(((lo < c - eps) & (hi > c + eps)).sum())
                best = max(best, cnt)
    return best


NP = 150
stat = dict(pools=0, nonoptimal=0, overlap_fail=0, notcontained=0, verify_fail=0, verify_fail_rescued_by_certify=0,
            worst_gap=math.inf, exact_wrong_count=0, exact_tested=0, exact_status_bad=0, infeasible_n_plus1_ok=0, infeasible_checked=0,
            line_pools=0, line_viol=0, **{'line_viol_robust': 0}, line_worst_excess=-99, constrained_gt_unconstrained=0, constrained_nonopt=0, line_rows_total=0,
            line_pools_binding=0)
ex = {}
t0 = time.time()
for it in range(NP):
    L, C, tilted, gid = rand_pool(rng)
    K = int(math.floor(L + 1e-9))
    stat["pools"] += 1
    ip = st.StructureIP(C, tilted, gid)
    sel, status, bound = ip.max_count(time_limit=10)
    if status != "OPTIMAL":
        stat["nonoptimal"] += 1
    S = C[sel]
    mg = min_gap_ref(S) if len(S) > 1 else math.inf
    stat["worst_gap"] = min(stat["worst_gap"], mg)
    if mg < -1e-9:
        stat["overlap_fail"] += 1
        ex.setdefault("overlap", []).append(dict(L=L, sel=S.tolist(), gap=mg))
    if not contained(S, L, 1e-9):
        stat["notcontained"] += 1
    v = store.verify(len(S), S)
    if not v.ok:
        stat["verify_fail"] += 1
        Q, v2 = store.certify(len(S), S)
        if Q is not None:
            stat["verify_fail_rescued_by_certify"] += 1
        else:
            ex.setdefault("verify_unrescued", []).append(dict(L=L, sel=S.tolist(), reason=v.reason, gap=mg))
    # solve_exact
    nopt = len(sel)
    for nn in sorted({1, max(1, nopt - 2), max(1, nopt - 1), nopt}):
        sol, s2 = ip.solve_exact(nn, time_limit=10)
        stat["exact_tested"] += 1
        if sol is None or len(sol) != nn:
            stat["exact_wrong_count"] += 1
            ex.setdefault("exact", []).append(dict(L=L, n=nn, status=s2, got=None if sol is None else len(sol)))
        else:
            if min_gap_ref(C[sol]) < -1e-9 and nn > 1:
                stat["overlap_fail"] += 1
    if status == "OPTIMAL":
        sol, s2 = ip.solve_exact(nopt + 1, time_limit=10)
        stat["infeasible_checked"] += 1
        if sol is not None:
            stat["infeasible_n_plus1_ok"] += 1
            ex.setdefault("n_plus1", []).append(dict(L=L, n=nopt + 1))
    # line limit
    if K >= 3:
        ip2 = st.StructureIP(C, tilted, gid)
        rows = ip2.add_line_limit(L, r=2)
        sel2, status2, _ = ip2.max_count(time_limit=10)
        S2 = C[sel2]
        stat["line_pools"] += 1
        stat["line_rows_total"] += rows
        if status2 != "OPTIMAL":
            stat["constrained_nonopt"] += 1
        if rows > 0:
            stat["line_pools_binding"] += 1
        if len(S2) > 1 and min_gap_ref(S2) < -1e-9:
            stat["overlap_fail"] += 1
        m = line_scan_max(S2, L)
        mt = line_scan_max(S2, L, 1e-6, 1e-8)
        if mt > K - 2:
            stat['line_viol_robust'] += 1
        stat["line_worst_excess"] = max(stat["line_worst_excess"], m - (K - 2))
        stat["line_worst_excess_robust"] = max(stat.get("line_worst_excess_robust", -99), mt - (K - 2))
        if m > K - 2:
            stat["line_viol"] += 1
            ex.setdefault("line", []).append(dict(L=L, max_line=m, limit=K - 2, sel=S2.tolist()))
        # and the unconstrained solution's own line count (to show the constraint matters)
        if status == "OPTIMAL" and status2 == "OPTIMAL" and len(sel2) > len(sel):
            stat["constrained_gt_unconstrained"] += 1
            ex.setdefault("cgt", []).append(dict(L=L, un=len(sel), con=len(sel2)))
stat["unconstrained_solutions_that_violate_limit"] = None
stat["seconds"] = time.time() - t0
res["4abc_pools"] = stat

# how often the limit is actually binding on the unconstrained optimum (sanity that line test is not vacuous)
rng2 = np.random.default_rng(405)
viol_un = 0
tested = 0
for it in range(60):
    L, C, tilted, gid = rand_pool(rng2, (3.0, 4.6))
    K = int(math.floor(L + 1e-9))
    ip = st.StructureIP(C, tilted, gid)
    sel, status, _ = ip.max_count(time_limit=10)
    tested += 1
    if line_scan_max(C[sel], L, 1e-6, 1e-8) > K - 2:
        viol_un += 1
res["4c_nonvacuous"] = dict(pools=tested, unconstrained_optimum_exceeds_line_limit=viol_un)

# exhaustive MIS on tiny pools
def exhaustive_mis(n, adj):
    best = 0
    def rec(avail, size):
        nonlocal best
        if size + bin(avail).count("1") <= best:
            return
        if avail == 0:
            best = max(best, size)
            return
        v = (avail & -avail).bit_length() - 1
        rec(avail & ~(1 << v) & ~adj[v], size + 1)      # take v
        rec(avail & ~(1 << v), size)                      # skip v
    rec((1 << n) - 1, 0)
    return best


ntiny, bad_tiny, ex_tiny, sizes = 0, 0, [], []
for it in range(300):
    L, C, tilted, gid = rand_pool(rng, (2.4, 4.0), 400)
    # a local cluster of m nearest candidates to a random candidate
    m = int(rng.integers(9, 17))
    c0 = C[rng.integers(len(C)), :2]
    idx = np.argsort(np.hypot(C[:, 0] - c0[0], C[:, 1] - c0[1]))[:m]
    m = len(idx)
    Cs, ts, gs_ = C[idx], tilted[idx], gid[idx]
    pr = close_pairs(Cs)
    g = my_gap_pairs(Cs, pr)
    adj = [0] * m
    for (i, j), gg in zip(pr.tolist(), g):
        if gg < -1e-9:
            adj[i] |= 1 << j
            adj[j] |= 1 << i
    ref = exhaustive_mis(m, adj)
    ip = st.StructureIP(Cs, ts, gs_)
    sel, status, _ = ip.max_count(time_limit=10)
    ntiny += 1
    sizes.append(m)
    if len(sel) != ref or status != "OPTIMAL":
        bad_tiny += 1
        ex_tiny.append(dict(m=m, ref=ref, got=len(sel), status=status))
res["4d_exhaustive"] = dict(pools=ntiny, sizes=(min(sizes), max(sizes)), mismatches=bad_tiny, examples=ex_tiny[:3])
res["examples"] = {k: v[:2] for k, v in ex.items()}
save("check4.json", res)
for k, v in res.items():
    print(k, v)
