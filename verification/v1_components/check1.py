"""Check 1: geom.pair_gaps vs independent references (own SAT, Sutherland-Hodgman area, verify_layout)."""
import math
from common import *
import numpy as np
from sqrelay import geom, store
from sqviz.verify import verify_layout

rng = np.random.default_rng(101)
res = {}


def hext(d):
    return 0.5 * (abs(math.cos(d)) + abs(math.sin(d)))


cases = []
for _ in range(4000):
    r = rng.uniform(0, 1.8) if rng.random() < .8 else rng.uniform(0, 2)
    ph = rng.uniform(0, 2 * math.pi)
    cases.append(((0.0, 0.0, rng.uniform(0, 2 * math.pi)),
                  (r * math.cos(ph), r * math.sin(ph), rng.uniform(0, 2 * math.pi)), "random"))
deltas = [1e-12, 1e-10, 1e-9, 1e-8, 1e-6, 1e-4, 1e-2]
for _ in range(4000):
    ti, tj = rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi)
    rho = 0.5 + hext(ti - tj)
    dl = rng.choice(deltas) * rng.choice([-1, 1])
    ax = rng.integers(4)
    base = (ti if ax < 2 else tj) + (math.pi / 2) * (ax % 2)
    e = np.array([math.cos(base), math.sin(base)])
    nn = np.array([-e[1], e[0]])
    c = (rho + dl) * e + rng.uniform(-0.9, 0.9) * nn
    cases.append(((0.0, 0.0, ti), (c[0], c[1], tj), "near"))

gap_diff, bad_sign, bad_area, tot = 0.0, [], [], 0
n_ver, ver_bad = 0, []
gs = []
for k, (a, b, kind) in enumerate(cases):
    P = np.array([a, b], float)
    g = float(geom.pair_gaps(P)[1][0])
    gs.append(g)
    mg = float(my_gap_pairs(P, np.array([[0, 1]]))[0])
    gap_diff = max(gap_diff, abs(g - mg))
    if (g < -1e-9 and mg > 1e-9) or (g > 1e-9 and mg < -1e-9):
        bad_sign.append((k, kind, g, mg))
    if abs(mg) > 1e-6 or abs(g) > 1e-6:
        ar = sh_area(a, b)
        if (g < -1e-6 and ar <= 1e-14) or (g > 1e-6 and ar > 1e-12):
            bad_area.append((k, kind, g, mg, ar))
    if k % 8 == 0 and abs(g) > 1e-9 and abs(mg) > 1e-9:
        n_ver += 1
        v = verify_layout(2, store.to_sqs(P), use_mpmath=True)
        if v.ok != (mg > 0):
            ver_bad.append((k, kind, g, mg, v.ok, v.reason))
    tot += 1
gs = np.array(gs)
res["1ab_random_and_near_contact"] = dict(
    n=tot, overlapping=int((gs < -1e-9).sum()), separated=int((gs > 1e-9).sum()),
    within_band_1em9=int((abs(gs) <= 1e-9).sum()), within_1em6=int((abs(gs) <= 1e-6).sum()),
    max_abs_gap_diff_vs_own_SAT=gap_diff, n_sign_disagree_vs_SAT=len(bad_sign), examples=bad_sign[:5],
    n_disagree_vs_SH_area=len(bad_area), area_examples=bad_area[:5],
    verify_layout_compared=n_ver, n_verify_disagree=len(ver_bad), verify_examples=ver_bad[:5])

# axis-aligned pairs: gap = max(|dx|,|dy|) - 1 (single-axis separation = true distance), penetration < 0
mx, bad, ncase, dist_dev = 0.0, 0, 0, 0.0
for _ in range(2000):
    ti = rng.integers(4) * math.pi / 2 * rng.choice([-1, 1])
    tj = rng.integers(4) * math.pi / 2 * rng.choice([-1, 1])
    mode = int(rng.integers(3))
    if mode == 0:
        dx, dy = rng.choice([-1, 1]) * (1 + rng.uniform(0, 1.5)), rng.uniform(-.999, .999)
    elif mode == 1:
        dx, dy = rng.uniform(-.999, .999), rng.uniform(-.999, .999)
    else:
        dx, dy = rng.choice([-1, 1]) * (1 + rng.uniform(0, 1)), rng.choice([-1, 1]) * (1 + rng.uniform(0, 1))
    P = np.array([[0.3, 0.2, ti], [0.3 + dx, 0.2 + dy, tj]])
    g = float(geom.pair_gaps(P)[1][0])
    mx = max(mx, abs(g - (max(abs(dx), abs(dy)) - 1.0)))
    if mode == 0:     # true Euclidean distance between the two squares is |dx| - 1
        dist_dev = max(dist_dev, abs(g - (abs(dx) - 1)))
    if mode == 1 and g >= 0:
        bad += 1
    ncase += 1
res["1c_axis_aligned"] = dict(n=ncase, max_dev_from_max_abs_dx_dy_minus_1=mx, max_dev_from_true_axis_distance=dist_dev,
                              penetration_cases_with_nonneg_gap=bad)
save("check1.json", res)
for k, v in res.items():
    print(k, v)
