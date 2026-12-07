"""Checks 2 (Lemma 1: lattices conflict-free) and 3 (conflicts == brute force, cliques pairwise overlapping)."""
import math
from common import *
import numpy as np
from sqrelay import candidates as cand

res = {}
rng = np.random.default_rng(202)

# ---------------- check 2
worst, nfail, nlat, npairs, nsh, worst_area = math.inf, 0, 0, 0, 0, 0.0
fails, notin, empty = [], 0, 0
for it in range(1000):
    L = float(rng.uniform(2, 7))
    t = float(rng.choice([rng.uniform(0.001, math.pi / 2 - 0.001), math.pi / 4, rng.uniform(0.01, 0.2)]))
    a, b = float(rng.random()), float(rng.random())
    s1 = 1.0 + (float(rng.uniform(0, .6)) if rng.random() < .5 else 0.0)
    s2 = 1.0 + (float(rng.uniform(0, .6)) if rng.random() < .5 else 0.0)
    sh = float(rng.uniform(-1.2, 1.2)) if rng.random() < .5 else 0.0
    T = cand.lattice(L, t, a, b, s1, s2, sh)
    nlat += 1
    if len(T) == 0:
        empty += 1
        continue
    if not contained(T, L, 1e-9):
        notin += 1
    pr = close_pairs(T)
    npairs += len(pr)
    g = my_gap_pairs(T, pr)
    if len(g):
        worst = min(worst, float(g.min()))
        if g.min() < -1e-9:
            nfail += 1
            fails.append(dict(L=L, t=t, a=a, b=b, s1=s1, s2=s2, shear=sh, min_gap=float(g.min())))
    if it % 5 == 0:       # Sutherland-Hodgman areas on all close pairs
        for i, j in pr:
            ar = sh_area(T[i], T[j])
            worst_area = max(worst_area, ar)
            nsh += 1
res["check2"] = dict(lattices=nlat, empty=empty, pairs_checked=int(npairs), lattices_with_overlap=nfail,
                     worst_min_gap_own_SAT=worst, SH_pairs=nsh, worst_SH_overlap_area=worst_area,
                     lattices_with_members_outside_container=notin, failures=fails[:5])

# ---------------- check 3
def rand_pool(rng):
    L = float(rng.uniform(2.3, 6.0))
    specs = []
    for _ in range(int(rng.integers(1, 4))):
        t = float(rng.choice([math.pi / 4, rng.uniform(0.05, 1.5), rng.uniform(0.6, 0.79)]))
        s = [float(rng.random()), float(rng.random())]
        if rng.random() < .4:
            specs.append((t, s[0], s[1], 1 + float(rng.uniform(0, .5)), 1 + float(rng.uniform(0, .5)), float(rng.uniform(-1, 1))))
        else:
            specs.append((t, s[0], s[1]))
    corners = cand.CORNER_SETS[str(rng.choice(["all", "diagA", "diagB"]))]
    K = int(L)
    ragged = [(str(rng.choice(["col", "row"])), float(rng.choice([0, L - 1])), float(rng.uniform(.05, .95)))
              for _ in range(int(rng.integers(0, 3)))]
    return L, specs, corners, ragged


npool, nconf, mism, mism_ex = 0, 0, 0, []
mism_slack, ncl, cl_bad, cl_ex, cl_pairs, sh_pairs, sh_bad = 0, 0, 0, [], 0, 0, 0
min_gap_clique = math.inf
sizes = []
for it in range(300):
    L, specs, corners, ragged = rand_pool(rng)
    C, tilted, gid = cand.build_pool(L, specs, corners, ragged)
    if len(C) > 1400 or len(C) < 5:
        continue
    npool += 1
    sizes.append(len(C))
    # brute force
    ii, jj = np.triu_indices(len(C), 1)
    pr_all = np.stack([ii, jj], 1)
    d = np.hypot(C[ii, 0] - C[jj, 0], C[ii, 1] - C[jj, 1])
    pr = pr_all[d < 1.5]
    g = my_gap_pairs(C, pr)
    ref = {tuple(p) for p in pr[g < -1e-9]}
    got = {tuple(p) for p in cand.conflicts(C, gid)}
    nconf += len(ref)
    if ref != got:
        mism += 1
        diff = (ref ^ got)
        gp = {tuple(p): float(x) for p, x in zip(pr, g)}
        mism_ex.append(dict(L=L, specs=specs, n_only_ref=len(ref - got), n_only_pkg=len(got - ref),
                            examples=[(p, gp.get(p)) for p in list(diff)[:3]]))
    # slack variant
    sl = 0.05
    got_s = {tuple(p) for p in cand.conflicts(C, gid, slack=sl)}
    diffgid = gid[pr[:, 0]] != gid[pr[:, 1]]
    ref_s = {tuple(p) for p in pr[(g < -1e-9) | (diffgid & (g < sl - 1e-9))]}
    if ref_s != got_s:
        mism_slack += 1
    # cliques
    for K_ in cand.point_cliques(C):
        ncl += 1
        K_ = list(K_)
        a, b = np.triu_indices(len(K_), 1)
        pp = np.stack([np.array(K_)[a], np.array(K_)[b]], 1)
        gg = my_gap_pairs(C, pp)
        cl_pairs += len(pp)
        min_gap_clique = min(min_gap_clique, float(gg.max()))
        if (gg >= 0).any():
            cl_bad += 1
            cl_ex.append(dict(L=L, specs=specs, clique=K_[:6]))
        if sh_pairs < 3000:
            for p, q in pp[:5]:
                sh_pairs += 1
                if sh_area(C[p], C[q]) <= 1e-12:
                    sh_bad += 1
res["check3"] = dict(pools=npool, pool_size_min_max=(min(sizes), max(sizes)), brute_force_conflicts_total=nconf,
                     pools_where_conflicts_differ=mism, examples=mism_ex[:3],
                     pools_where_conflicts_slack0p05_differ=mism_slack,
                     cliques=ncl, clique_pairs=cl_pairs, cliques_with_nonoverlapping_pair=cl_bad,
                     max_gap_over_clique_pairs=min_gap_clique, clique_ex=cl_ex[:3],
                     SH_clique_pairs=sh_pairs, SH_clique_pairs_area_le_1em12=sh_bad)
save("check23.json", res)
for k, v in res.items():
    print(k, v)
