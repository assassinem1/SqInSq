"""Check 5 (translation LP, Lemma 2) and check 6 (rotation SLP squeeze)."""
import math, time, sys
from common import *
import numpy as np
from sqrelay import lp, geom, store

res = {}
rng = np.random.default_rng(505)

# ------------------------------------------------------------------ check 5
st5 = dict(loose=0, ip=0, none_returned=0, infeasible=0, angle_changed=0, side_increased=0, worst_min_gap=math.inf,
           worst_side_increase=-math.inf, min_improvement=math.inf, mean_improvement=0.0, tight_pairs_in_output=0)
ex5 = []
cases = []
for it in range(150):
    n = int(rng.integers(5, 41))
    f = float(rng.uniform(0.05, 0.20))
    amax = float(rng.uniform(0.02, 0.4))
    cases.append(("loose", loose_grid(rng, n, f, amax)))
for it in range(40):
    P, L = ip_layout(rng, (2.7, 4.8))
    if len(P) >= 2:
        cases.append(("ip", P))
imps = []
t0 = time.time()
for kind, P in cases:
    assert min_gap_ref(P) >= -1e-12
    s_in = my_side(P)
    Q, Lq = lp.translate_squeeze(P.copy())
    st5[kind] += 1
    if Q is None:
        st5["none_returned"] += 1
        ex5.append(dict(kind=kind, P=P.tolist(), why="None returned"))
        continue
    mg = min_gap_ref(Q) if len(Q) > 1 else math.inf
    st5["worst_min_gap"] = min(st5["worst_min_gap"], mg)
    if mg < -1e-12:
        st5["infeasible"] += 1
        ex5.append(dict(kind=kind, P=P.tolist(), why="infeasible", gap=mg))
    if np.max(np.abs(Q[:, 2] - P[:, 2])) != 0.0:
        st5["angle_changed"] += 1
        ex5.append(dict(kind=kind, P=P.tolist(), why="angles changed", dmax=float(np.max(np.abs(Q[:, 2] - P[:, 2])))))
    s_out = my_side(Q)
    st5["worst_side_increase"] = max(st5["worst_side_increase"], s_out - s_in)
    if s_out > s_in + 1e-12:
        st5["side_increased"] += 1
        ex5.append(dict(kind=kind, P=P.tolist(), why="side increased", s_in=s_in, s_out=s_out))
    imps.append(s_in - s_out)
    # package side vs own side
    if abs(Lq - s_out) > 1e-9:
        st5.setdefault("reported_side_mismatch", 0)
        st5["reported_side_mismatch"] += 1
st5["min_improvement"] = float(min(imps)); st5["mean_improvement"] = float(np.mean(imps))
st5["instances"] = len(cases)
st5["seconds"] = time.time() - t0
st5["failures"] = ex5[:3]
res["check5"] = st5
save("check5_failures.json", ex5[:10])

# ------------------------------------------------------------------ check 6
st6 = dict(instances=0, infeasible=0, side_above_translate=0, none_or_nan=0, worst_min_gap=math.inf,
           worst_side_minus_translate=-math.inf, mean_gain_over_translate=0.0, angles_changed=0, verify_ok=0,
           verify_fail=0, wrong_n=0, max_seconds=0.0, rotation_gain_max=0.0)
ex6 = []
cases6 = []
for it in range(45):
    n = int(rng.integers(5, 41))
    cases6.append(("loose", loose_grid(rng, n, float(rng.uniform(0.05, 0.2)), float(rng.uniform(0.02, 0.4)))))
for it in range(30):
    P, L = ip_layout(rng, (2.9, 4.8))
    if len(P) >= 3:
        cases6.append(("ip", P))
gains = []
for kind, P in cases6:
    st6["instances"] += 1
    Pn = geom.normalize(P)
    Tq, Lt = lp.translate_squeeze(Pn)
    t1 = time.time()
    Q = lp.squeeze(P.copy(), time_limit=10)
    dt = time.time() - t1
    st6["max_seconds"] = max(st6["max_seconds"], dt)
    if len(Q) != len(P):
        st6["wrong_n"] += 1
        continue
    if Tq is None:
        st6["none_or_nan"] += 1
        s_ref = my_side(Pn)
    else:
        s_ref = my_side(Tq)
    mg = min_gap_ref(Q)
    st6["worst_min_gap"] = min(st6["worst_min_gap"], mg)
    if mg < -1e-12:
        st6["infeasible"] += 1
        ex6.append(dict(kind=kind, P=P.tolist(), gap=mg))
    s_out = my_side(Q)
    st6["worst_side_minus_translate"] = max(st6["worst_side_minus_translate"], s_out - s_ref)
    if s_out > s_ref + 1e-12:
        st6["side_above_translate"] += 1
        ex6.append(dict(kind=kind, P=P.tolist(), s_out=s_out, s_ref=s_ref))
    gains.append(s_ref - s_out)
    if np.max(np.abs(np.sort(geom.tilt_of(Q)) - np.sort(geom.tilt_of(Pn)))) > 1e-9:
        st6["angles_changed"] += 1
    v = store.verify(len(Q), Q)
    if v.ok:
        st6["verify_ok"] += 1
    else:
        st6["verify_fail"] += 1
        ex6.append(dict(kind=kind, P=Q.tolist(), why="verify", reason=v.reason))
st6["mean_gain_over_translate"] = float(np.mean(gains)); st6["rotation_gain_max"] = float(np.max(gains))
st6["failures"] = ex6[:3]
res["check6"] = st6
save("check6_failures.json", ex6[:10])
save("check56.json", res)
for k, v in res.items():
    print(k, v)
