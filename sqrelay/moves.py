"""Random moves on layouts. Every move returns a new layout that may overlap; the caller
relaxes it with the overlap energy.

hop_move   moves used at a fixed container side L while basin hopping on the overlap energy
kick_move  moves applied to a slightly inflated feasible layout before it is re-compressed
"""
import math

import numpy as np

from . import geom

HALF_PI = math.pi / 2
KICKS = ("swap", "tilt", "shift", "replace")


def local_energy(P, L):
    """Per-square share of the overlap energy (pair penetrations and wall violations)."""
    e = np.zeros(len(P))
    pairs = geom.near_pairs(P, 0.0)
    if len(pairs):
        _, gaps, _ = geom.pair_gaps(P, pairs)
        pen = np.maximum(0.0, -gaps) ** 2
        np.add.at(e, pairs[:, 0], pen)
        np.add.at(e, pairs[:, 1], pen)
    h = geom.half_extent(P[:, 2])
    for d in range(2):
        e += np.maximum(0, h - P[:, d]) ** 2 + np.maximum(0, P[:, d] + h - L) ** 2
    return e


def tilted_groups(P, thr=0.03, link=1.5):
    """Connected components of tilted squares (centres closer than `link`), as index arrays."""
    idx = np.nonzero(geom.tilt_of(P) > thr)[0]
    if len(idx) == 0:
        return []
    C = P[idx, :2]
    D = np.hypot(C[:, None, 0] - C[None, :, 0], C[:, None, 1] - C[None, :, 1]) < link
    lab = -np.ones(len(idx), int)
    g = 0
    for s in range(len(idx)):
        if lab[s] >= 0:
            continue
        stack = [s]
        lab[s] = g
        while stack:
            u = stack.pop()
            for v in np.nonzero(D[u] & (lab < 0))[0]:
                lab[v] = g
                stack.append(v)
        g += 1
    return [idx[lab == k] for k in range(g)]


def _rotate(Q, idx, centre, a):
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    Q[idx, :2] = (Q[idx, :2] - centre) @ R.T + centre
    Q[idx, 2] += a


def hop_move(P, L, rng):
    """One move at fixed side L. Returns (layout, move name).

    shake         Gaussian noise on all centres and angles, scale U(0.02, 0.2)
    shift_line    the squares in a random row or column band slide along it by N(0, 0.4)
    retilt_group  the squares in a random disc get one common new angle
    group_delta   a connected group of tilted squares rotates rigidly by a small angle
    staircase     a diagonal band of squares slides along the diagonal
    replace_hot   the 1-3 squares with the largest local energy are re-placed uniformly
    """
    Q = P.copy()
    n = len(Q)
    u = rng.random()
    if u < 0.30:
        sg = rng.uniform(0.02, 0.2)
        Q[:, :2] += rng.normal(0, sg, (n, 2))
        Q[:, 2] += rng.normal(0, sg, n)
        return Q, "shake"
    if u < 0.50:
        d = int(rng.integers(2))
        c = rng.uniform(0.5, L - 0.5)
        idx = np.abs(Q[:, 1 - d] - c) < 0.5
        Q[idx, d] = np.clip(Q[idx, d] + rng.normal(0, 0.4), 0.5, L - 0.5)
        return Q, "shift_line"
    if u < 0.65:
        c = rng.uniform(0, L, 2)
        idx = np.hypot(Q[:, 0] - c[0], Q[:, 1] - c[1]) < rng.uniform(1.0, 2.5)
        Q[idx, 2] = rng.uniform(0, HALF_PI) + rng.normal(0, 0.02, idx.sum())
        return Q, "retilt_group"
    if u < 0.78:
        groups = tilted_groups(Q)
        if groups:
            g = groups[rng.integers(len(groups))]
            a = rng.normal(0, 0.05) if rng.random() < 0.7 else rng.uniform(-0.25, 0.25)
            _rotate(Q, g, Q[g, :2].mean(axis=0), a)
            return Q, "group_delta"
    if u < 0.90:
        s = rng.choice([-1.0, 1.0])
        along = np.array([1.0, s]) / math.sqrt(2)
        across = np.array([-s, 1.0]) / math.sqrt(2)
        proj = Q[:, :2] @ across
        idx = np.abs(proj - rng.uniform(proj.min(), proj.max())) < rng.uniform(0.5, 1.0)
        Q[idx, :2] += rng.uniform(-0.5, 0.5) * along
        Q[:, :2] = np.clip(Q[:, :2], 0.5, L - 0.5)
        return Q, "staircase"
    m = int(rng.integers(1, 4))
    idx = np.argsort(-local_energy(Q, L))[:m]
    Q[idx, 0] = rng.uniform(0.5, L - 0.5, len(idx))
    Q[idx, 1] = rng.uniform(0.5, L - 0.5, len(idx))
    Q[idx, 2] = rng.uniform(0, HALF_PI, len(idx))
    return Q, "replace_hot"


def kick_move(P, L, move, rng):
    """One kick on a layout inside [0, L]^2. Returns the new layout.

    swap     exchange the angles of a tilted and an axis-aligned square (positions kept)
    tilt     a square and its 2-6 nearest neighbours rotate rigidly about their centroid by
             N(0, 0.15) rad, plus angle noise N(0, 0.03)
    shift    the squares in a random row or column band slide along it by U(-0.6, 0.6)
    replace  1-4 squares, preferably near a wall, are re-placed uniformly at random
    """
    Q = P.copy()
    n = len(Q)
    if move == "swap":
        t = geom.tilt_of(Q)
        A, B = np.nonzero(t > 0.05)[0], np.nonzero(t <= 0.05)[0]
        if len(A) and len(B):
            i, j = rng.choice(A), rng.choice(B)
            Q[i, 2], Q[j, 2] = Q[j, 2], Q[i, 2]
        else:
            Q[rng.integers(n), 2] = rng.uniform(0, HALF_PI)
    elif move == "tilt":
        i = rng.integers(n)
        k = int(rng.integers(3, 8))
        idx = np.argsort(np.hypot(Q[:, 0] - Q[i, 0], Q[:, 1] - Q[i, 1]))[:k]
        a = rng.normal(0, 0.15)
        _rotate(Q, idx, Q[idx, :2].mean(axis=0), a)
        Q[idx, 2] += rng.normal(0, 0.03, len(idx))
    elif move == "shift":
        ax = int(rng.integers(2))
        idx = np.nonzero(np.abs(Q[:, 1 - ax] - rng.uniform(0, L)) < 0.5)[0]
        if len(idx):
            Q[idx, ax] = np.clip(Q[idx, ax] + rng.uniform(-0.6, 0.6), 0.5, L - 0.5)
    elif move == "replace":
        h = geom.half_extent(Q[:, 2])
        wall = np.minimum.reduce([Q[:, 0] - h, Q[:, 1] - h, L - Q[:, 0] - h, L - Q[:, 1] - h])
        p = np.exp(-wall / 0.5)
        idx = rng.choice(n, size=min(int(rng.integers(1, 5)), n), replace=False, p=p / p.sum())
        Q[idx, 0] = rng.uniform(0.5, L - 0.5, len(idx))
        Q[idx, 1] = rng.uniform(0.5, L - 0.5, len(idx))
        Q[idx, 2] = rng.uniform(0, HALF_PI, len(idx))
    else:
        raise ValueError(move)
    return Q


# ----------------------------------------------------------------------------- cross-n moves

def deletions(P, rng, n_slack=3, n_tilted=10, n_random=2):
    """Layouts with one square fewer: delete the squares with the most slack, the tilted squares
    (most slack first) and a few random ones. Returns a list of (deleted index, layout)."""
    P = geom.normalize(P)
    m = len(P)
    order = list(np.argsort(-geom.slack(P)))
    tl = geom.tilt_of(P)
    idx = order[:n_slack]
    idx += [i for i in order if tl[i] > 1e-3 and i not in idx][:n_tilted]
    idx += [int(i) for i in rng.choice(m, min(n_random, m), replace=False) if i not in idx]
    return [(int(i), np.delete(P, [i], axis=0)) for i in idx]


def extend_strip(P):
    """Strip extension: a row on top and a column on the right of a layout with side L give
    n + 2 floor(L) + 1 squares in side L + 1."""
    P = geom.normalize(P)
    L = geom.side_length(P)
    K = int(math.floor(L + 1e-9))
    top = [[i + 0.5, L + 0.5, 0.0] for i in range(K + 1)]
    right = [[L + 0.5, j + 0.5, 0.0] for j in range(K)]
    return np.vstack([P, top, right])


def insert_far(P, L, rng, samples=4000):
    """Layout P spread to side L plus one square at the sampled point farthest from all centres
    (overlapping in general; the energy minimization resolves it)."""
    Q = geom.fit(P, L)
    pts = rng.uniform(0.5, L - 0.5, (samples, 2))
    d = np.min(np.hypot(pts[:, None, 0] - Q[None, :, 0], pts[:, None, 1] - Q[None, :, 1]), axis=1)
    i = int(np.argmax(d))
    return np.vstack([Q, [pts[i, 0], pts[i, 1], rng.uniform(0, HALF_PI)]])
