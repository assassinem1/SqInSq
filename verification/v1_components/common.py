"""Independent reference geometry for the v1 component checks (does NOT use sqrelay.geom)."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
import numpy as np  # noqa: E402
from sqrelay import structure as st  # noqa: E402

OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)

_LOCAL = np.array([[.5, .5], [-.5, .5], [-.5, -.5], [.5, -.5]])   # CCW


def my_corners(P):
    """(n,4,2) corners of unit squares (x,y,theta): own rotation matrix, CCW order."""
    P = np.asarray(P, float).reshape(-1, 3)
    c, s = np.cos(P[:, 2]), np.sin(P[:, 2])
    R = np.stack([np.stack([c, -s], -1), np.stack([s, c], -1)], -2)     # (n,2,2)
    return np.einsum("nij,kj->nki", R, _LOCAL) + P[:, None, :2]


def my_gap_pairs(P, pairs):
    """Signed SAT gap by projecting the actual corners on the 4 edge normals (independent of
    geom.pair_gaps): max over axes of  max(min_B - max_A, min_A - max_B)."""
    P = np.asarray(P, float).reshape(-1, 3)
    pairs = np.asarray(pairs, int).reshape(-1, 2)
    if len(pairs) == 0:
        return np.zeros(0)
    C = my_corners(P)
    A, B = C[pairs[:, 0]], C[pairs[:, 1]]                                 # (m,4,2)
    ti, tj = P[pairs[:, 0], 2], P[pairs[:, 1], 2]
    best = np.full(len(pairs), -np.inf)
    for th in (ti, ti + np.pi / 2, tj, tj + np.pi / 2):
        u = np.stack([np.cos(th), np.sin(th)], -1)[:, None, :]            # (m,1,2)
        pa, pb = (A * u).sum(-1), (B * u).sum(-1)
        sep = np.maximum(pb.min(1) - pa.max(1), pa.min(1) - pb.max(1))
        best = np.maximum(best, sep)
    return best


def close_pairs(P, cutoff=1.5):
    P = np.asarray(P, float).reshape(-1, 3)
    i, j = np.triu_indices(len(P), 1)
    d = np.hypot(P[i, 0] - P[j, 0], P[i, 1] - P[j, 1])
    k = d < cutoff
    return np.stack([i[k], j[k]], 1)


def overlap_pairs(P, tol=1e-9):
    pr = close_pairs(P)
    g = my_gap_pairs(P, pr)
    return pr[g < -tol], g


def min_gap_ref(P):
    P = np.asarray(P, float).reshape(-1, 3)
    pr = close_pairs(P)
    return float(my_gap_pairs(P, pr).min()) if len(pr) else math.inf


def my_side(P):
    C = my_corners(P).reshape(-1, 2)
    return float(max(np.ptp(C[:, 0]), np.ptp(C[:, 1])))


def my_bbox(P):
    C = my_corners(P).reshape(-1, 2)
    return C[:, 0].min(), C[:, 0].max(), C[:, 1].min(), C[:, 1].max()


def contained(P, L, tol=1e-12):
    C = my_corners(P)
    return bool((C >= -tol).all() and (C <= L + tol).all())


# ---- Sutherland-Hodgman convex clipping (independent area reference)
def _clip(subject, a, b):
    out = []

    def inside(p):
        return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= 0

    def inter(p, q):
        x1, y1, x2, y2 = p[0], p[1], q[0], q[1]
        x3, y3, x4, y4 = a[0], a[1], b[0], b[1]
        den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
        if den == 0:
            return q
        t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
    for k in range(len(subject)):
        p, q = subject[k], subject[(k + 1) % len(subject)]
        if inside(q):
            if not inside(p):
                out.append(inter(p, q))
            out.append(q)
        elif inside(p):
            out.append(inter(p, q))
    return out


def sh_area(sq1, sq2):
    """Area of the intersection of two unit squares given as (x,y,theta)."""
    A = [tuple(p) for p in my_corners([sq1])[0]]
    B = [tuple(p) for p in my_corners([sq2])[0]]
    poly = A
    for k in range(4):
        if not poly:
            return 0.0
        poly = _clip(poly, B[k], B[(k + 1) % 4])
    if len(poly) < 3:
        return 0.0
    s = 0.0
    for k in range(len(poly)):
        x1, y1 = poly[k]
        x2, y2 = poly[(k + 1) % len(poly)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


# ---- generators of feasible layouts
def loose_grid(rng, n, f, amax):
    """n random cells of a k x k grid of spacing 1+f with random angles in [-amax, amax];
    amax is shrunk until the layout is overlap-free by the independent test."""
    k = math.isqrt(n)
    k = k if k * k >= n else k + 1
    cells = rng.choice(k * k, n, replace=False)
    s = 1.0 + f
    while True:
        P = np.column_stack([(cells % k + .5) * s, (cells // k + .5) * s, rng.uniform(-amax, amax, n)])
        if min_gap_ref(P) >= 0.0:
            return P
        amax *= 0.7


def ip_layout(rng, Lrange=(2.7, 4.6), time_limit=st.IP_TIME_LIMIT_SECONDS):
    """Layout from the structure IP (tilted lattice(s) + axis squares). Returns (P, L)."""
    from sqrelay import candidates as cand
    L = float(rng.uniform(*Lrange))
    specs = [(float(rng.choice([45.0, rng.uniform(5, 85)])) * cand.DEG, float(rng.random()), float(rng.random()))
             for _ in range(int(rng.integers(1, 3)))]
    C, tilted, gid = cand.build_pool(L, specs)
    ip = st.StructureIP(C, tilted, gid)
    sel, status, _ = ip.max_count(weights=np.where(tilted, 1.0, 1.0 + 1e-4), time_limit=time_limit)
    return C[sel].copy(), L


def save(name, obj):
    with open(os.path.join(OUT, name), "w") as f:
        json.dump(obj, f, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
