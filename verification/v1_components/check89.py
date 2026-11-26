"""Check 8 (Lemma 3 / certification) and check 9 (cross-n moves)."""
import math, time
from common import *
import numpy as np
from sqrelay import store, lp, moves, geom

rng = np.random.default_rng(808)
res = {}


def scale_to_penetration(P, p):
    """Scale centres about the origin so that the own min gap is exactly -p (bisection; gap is increasing in the scale)."""
    pr = close_pairs(P, 1.6)
    lo, hi = 0.5, 1.5
    f = lambda s: float(my_gap_pairs(np.column_stack([P[:, :2] * s, P[:, 2]]), pr).min()) + p
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if f(mid) < 0:
            lo = mid
        else:
            hi = mid
    s = 0.5 * (lo + hi)
    Q = np.column_stack([P[:, :2] * s, P[:, 2]])
    return Q


def tight_layouts():
    out = []
    for _ in range(40):
        n = int(rng.integers(5, 36))
        P = loose_grid(rng, n, float(rng.uniform(0.05, .2)), float(rng.uniform(0.02, 0.4)))
        Q = lp.squeeze(P, time_limit=3)          # tight, with tilted squares in contact
        out.append(("squeezed", Q))
    for _ in range(25):
        P, L = ip_layout(rng, (2.7, 4.8))
        if len(P) >= 3:
            out.append(("ip", geom.normalize(P)))
    return out


base = tight_layouts()
st8 = dict(cases=0, finalize_min_gap_worst=math.inf, finalize_below_2e9=0, certify_ok=0, certify_rejected=0, side_growth_rel_max=0.0,
           side_growth_rel_min=math.inf, input_verify_ok=0, finalize_changes_n=0, certify_Q_feasible_by_own=0)
ex8 = []
t0 = time.time()
for kind, P in base:
    pr = close_pairs(P, 1.6)
    if len(pr) == 0 or min_gap_ref(P) > 1e-6:
        continue
    for p in (1e-12, 1e-11, 1e-10, 1e-9, 1e-8, 1e-7):
        Q = scale_to_penetration(P, p * rng.uniform(1, 1.5) if p < 1e-7 else p)
        mgin = min_gap_ref(Q)
        assert -1.6e-7 < mgin < 0, mgin
        st8["cases"] += 1
        F = store.finalize(Q)
        mg = min_gap_ref(F)
        st8["finalize_min_gap_worst"] = min(st8["finalize_min_gap_worst"], mg)
        if mg < 2e-9 - 1e-13:
            st8["finalize_below_2e9"] += 1
            ex8.append(dict(kind="finalize", p=mgin, out_gap=mg, P=Q.tolist()))
        g_side = my_side(F) / my_side(Q) - 1
        st8["side_growth_rel_max"] = max(st8["side_growth_rel_max"], g_side)
        st8["side_growth_rel_min"] = min(st8["side_growth_rel_min"], g_side)
        if store.verify(len(Q), Q).ok:
            st8["input_verify_ok"] += 1
        C, v = store.certify(len(Q), Q)
        if C is not None and v.ok:
            st8["certify_ok"] += 1
            if min_gap_ref(C) >= 0:
                st8["certify_Q_feasible_by_own"] += 1
        else:
            st8["certify_rejected"] += 1
            ex8.append(dict(kind="certify", p=mgin, reason=None if v is None else v.reason, P=Q.tolist()))
st8["seconds"] = time.time() - t0
st8["failures"] = ex8[:3]
res["8a_small_penetration"] = st8

# deep penetrations must be refused
ref = dict(cases=0, finalize_refused=0, certify_refused=0, accepted=[])
base2 = [(k, P) for k, P in base if len(close_pairs(P, 1.6)) and min_gap_ref(P) < 1e-6]
for kind, P in base2[:30]:
    for p in (2e-6, 1e-5, 1e-3):
        Q = scale_to_penetration(P, p)
        ref["cases"] += 1
        try:
            store.finalize(Q)
            ref["accepted"].append(("finalize", p, kind))
        except ValueError:
            ref["finalize_refused"] += 1
        C, v = store.certify(len(Q), Q)
        if C is None:
            ref["certify_refused"] += 1
        else:
            ref["accepted"].append(("certify", p, kind))
# boundary: just below / above MAX_REPAIR = 1e-6
bd = []
for kind, P in base2[:10]:
    for p in (5e-7, 9e-7, 1.1e-6):
        Q = scale_to_penetration(P, p)
        try:
            F = store.finalize(Q)
            bd.append((p, "finalized", min_gap_ref(F)))
        except ValueError:
            bd.append((p, "refused", None))
ref["boundary_examples"] = bd[:9]
ref["boundary_below_1e6_all_finalized"] = all(s == "finalized" for p, s, _ in bd if p < 1e-6)
ref["boundary_above_1e6_all_refused"] = all(s == "refused" for p, s, _ in bd if p > 1e-6)
res["8b_deep_penetration_refused"] = ref

# ---------------------------------------------------------------- check 9
sources = []
for _ in range(60):
    n = int(rng.integers(3, 31))
    sources.append(("loose", loose_grid(rng, n, float(rng.uniform(0.0, .2)), float(rng.uniform(0.0, 0.4)))))
for _ in range(40):
    P, L = ip_layout(rng, (2.4, 5.2))
    if len(P) >= 2:
        sources.append(("ip", P))
for kind, P in list(sources[:30]):
    sources.append(("squeezed", lp.squeeze(P, time_limit=3)))
st9 = dict(instances=0, count_wrong=0, side_wrong=0, infeasible=0, worst_gap=math.inf, worst_side_dev=0.0, not_contained=0,
           input_infeasible_skipped=0, verify_ok=0, verify_fail=0, floorL_values=set())
ex9 = []
for kind, P in sources:
    if min_gap_ref(P) < -1e-12:
        st9["input_infeasible_skipped"] += 1
        continue
    n = len(P)
    Pn = to = None
    x0, _, y0, _ = my_bbox(P)
    Pn = np.array(P, float)
    Pn[:, 0] -= x0
    Pn[:, 1] -= y0
    L = my_side(Pn)
    K = int(math.floor(L + 1e-9))
    Q = moves.extend_strip(P)
    st9["instances"] += 1
    st9["floorL_values"].add(K)
    if len(Q) != n + 2 * K + 1:
        st9["count_wrong"] += 1
        ex9.append(dict(why="count", kind=kind, n=n, L=L, got=len(Q), expect=n + 2 * K + 1, P=P.tolist()))
    sd = my_side(Q) - (L + 1)
    st9["worst_side_dev"] = max(st9["worst_side_dev"], abs(sd))
    if abs(sd) > 1e-9:
        st9["side_wrong"] += 1
        ex9.append(dict(why="side", kind=kind, L=L, side=my_side(Q), P=P.tolist()))
    mg = min_gap_ref(Q)
    st9["worst_gap"] = min(st9["worst_gap"], mg)
    if mg < -1e-12:
        st9["infeasible"] += 1
        ex9.append(dict(why="overlap", kind=kind, gap=mg, P=P.tolist()))
    x1, x2, y1, y2 = my_bbox(Q)
    if not contained(Q - np.array([x1, y1, 0.0]), my_side(Q), 1e-9):
        st9["not_contained"] += 1
    v = store.verify(len(Q), Q)
    st9["verify_ok" if v.ok else "verify_fail"] += 1
st9["floorL_values"] = sorted(st9["floorL_values"])
st9["failures"] = ex9[:3]
res["9a_extend_strip"] = st9

# deletions
dl = dict(layouts=0, deletions=0, wrong_n=0, infeasible=0, worst_gap=math.inf, not_a_subset=0, duplicate_index=0, empty_list=0,
          n_deletions_min=10 ** 9, n_deletions_max=0)
for kind, P in sources:
    if len(P) < 2 or min_gap_ref(P) < -1e-12:
        continue
    dl["layouts"] += 1
    Pn = geom.normalize(P)
    out = moves.deletions(P, np.random.default_rng(int(rng.integers(1 << 30))))
    if not out:
        dl["empty_list"] += 1
    dl["n_deletions_min"] = min(dl["n_deletions_min"], len(out))
    dl["n_deletions_max"] = max(dl["n_deletions_max"], len(out))
    idxs = [i for i, _ in out]
    if len(set(idxs)) != len(idxs):
        dl["duplicate_index"] += 1
    for i, Q in out:
        dl["deletions"] += 1
        if len(Q) != len(P) - 1:
            dl["wrong_n"] += 1
            continue
        mg = min_gap_ref(Q) if len(Q) > 1 else math.inf
        dl["worst_gap"] = min(dl["worst_gap"], mg)
        if mg < -1e-12:
            dl["infeasible"] += 1
        if not np.array_equal(Q, np.delete(Pn, [i], axis=0)):
            dl["not_a_subset"] += 1
res["9b_deletions"] = dl

# 8c: positive but sub-margin gaps are lifted to >= 2e-9; gaps >= margin are untouched
c8 = dict(cases=0, lifted_ok=0, worst_out_gap=math.inf, untouched_ok=0, untouched_cases=0, certify_ok=0)
for kind, P in base2[:25]:
    for gpos in (1e-11, 1e-10, 1e-9, 1.9e-9, 5e-9, 1e-7):
        Q = scale_to_penetration(P, -gpos)
        mg_in = min_gap_ref(Q)
        F = store.finalize(Q)
        mg = min_gap_ref(F)
        if gpos < 2e-9:
            c8["cases"] += 1
            c8["lifted_ok"] += int(mg >= 2e-9 - 1e-13)
            c8["worst_out_gap"] = min(c8["worst_out_gap"], mg)
        else:
            c8["untouched_cases"] += 1
            c8["untouched_ok"] += int(np.allclose(F[:, :2], geom.normalize(Q)[:, :2], atol=0, rtol=0))
        C, v = store.certify(len(Q), Q)
        c8["certify_ok"] += int(C is not None)
res["8c_positive_submargin_gaps"] = c8
save("check89.json", res)
for k, v in res.items():
    print(k, v)
