"""Vectorized geometry for layouts of unit squares.

A layout P is a float array of shape (n, 3): centre x, centre y, angle theta in radians.
Square i has edge directions e1 = (cos t, sin t), e2 = (-sin t, cos t) and half-side 0.5.
"""
import math

import numpy as np

HALF_PI = math.pi / 2


def as_layout(P) -> np.ndarray:
    return np.asarray(P, dtype=float).reshape(-1, 3)


def half_extent(theta):
    """Half-width of the axis-aligned bounding box of a unit square rotated by theta."""
    return 0.5 * (np.abs(np.cos(theta)) + np.abs(np.sin(theta)))


def corners(P) -> np.ndarray:
    """Corners of every square, shape (n, 4, 2), counter-clockwise."""
    P = as_layout(P)
    c, s = np.cos(P[:, 2]), np.sin(P[:, 2])
    signs = np.array([[1, 1], [-1, 1], [-1, -1], [1, -1]], dtype=float) * 0.5
    dx = signs[None, :, 0] * c[:, None] - signs[None, :, 1] * s[:, None]
    dy = signs[None, :, 0] * s[:, None] + signs[None, :, 1] * c[:, None]
    return np.stack([P[:, 0:1] + dx, P[:, 1:2] + dy], axis=2)


def bbox(P):
    """(xmin, xmax, ymin, ymax) of the whole layout."""
    P = as_layout(P)
    h = half_extent(P[:, 2])
    return (float((P[:, 0] - h).min()), float((P[:, 0] + h).max()),
            float((P[:, 1] - h).min()), float((P[:, 1] + h).max()))


def side_length(P) -> float:
    """Side L of the smallest axis-aligned square container."""
    xmin, xmax, ymin, ymax = bbox(P)
    return max(xmax - xmin, ymax - ymin)


def all_pairs(n: int) -> np.ndarray:
    i, j = np.triu_indices(n, k=1)
    return np.stack([i, j], axis=1)


def near_pairs(P, cutoff: float = 0.0) -> np.ndarray:
    """Pairs whose centres are closer than sqrt(2) + cutoff (the only ones that can touch)."""
    P = as_layout(P)
    pairs = all_pairs(len(P))
    if len(pairs) == 0:
        return pairs
    d = P[pairs[:, 0], :2] - P[pairs[:, 1], :2]
    keep = np.hypot(d[:, 0], d[:, 1]) < math.sqrt(2) + cutoff
    return pairs[keep]


def pair_gaps(P, pairs=None):
    """Signed separating-axis gap for each pair.

    For a unit axis u, squares i and j are separated by
        g(u) = |u . (c_j - c_i)| - (h_i(u) + h_j(u)),   h_k(u) = 0.5 (|u . e1_k| + |u . e2_k|).
    By the separating axis theorem only the 4 edge normals matter. The gap of the pair is
    max_u g(u): positive = separation distance on the best axis, negative = penetration depth.

    Returns (pairs (m, 2), gaps (m,), axes (m, 2)); axes[k] is the best unit axis, oriented
    from square i towards square j.
    """
    P = as_layout(P)
    if pairs is None:
        pairs = all_pairs(len(P))
    pairs = np.asarray(pairs, dtype=int).reshape(-1, 2)
    if len(pairs) == 0:
        return pairs, np.zeros(0), np.zeros((0, 2))
    I, J = pairs[:, 0], pairs[:, 1]
    d = P[J, :2] - P[I, :2]
    ti, tj = P[I, 2], P[J, 2]
    # Four candidate axes: e1_i, e2_i, e1_j, e2_j.
    ax = np.stack([np.cos(ti), -np.sin(ti), np.cos(tj), -np.sin(tj)], axis=1)
    ay = np.stack([np.sin(ti), np.cos(ti), np.sin(tj), np.cos(tj)], axis=1)
    proj = ax * d[:, 0:1] + ay * d[:, 1:2]
    # On an edge normal of one square its own half-extent is 0.5; the other square's is
    # 0.5 (|cos(dt)| + |sin(dt)|) with dt the angle difference.
    reach = 0.5 + half_extent(ti - tj)
    g = np.abs(proj) - reach[:, None]
    best = np.argmax(g, axis=1)
    rows = np.arange(len(pairs))
    sign = np.where(proj[rows, best] >= 0, 1.0, -1.0)
    axes = np.stack([ax[rows, best] * sign, ay[rows, best] * sign], axis=1)
    return pairs, g[rows, best], axes


def min_gap(P) -> float:
    """Smallest pair gap of the layout (inf for n = 1). Negative means some pair overlaps."""
    P = as_layout(P)
    if len(P) < 2:
        return math.inf
    _, gaps, _ = pair_gaps(P, near_pairs(P, cutoff=0.1))
    return float(gaps.min()) if len(gaps) else math.inf


def normalize(P) -> np.ndarray:
    """Angles into [0, pi/2) (a square has 4-fold symmetry); bounding box moved to the origin."""
    P = as_layout(P).copy()
    P[:, 2] = np.mod(P[:, 2], HALF_PI)
    P[P[:, 2] >= HALF_PI, 2] = 0.0   # guard against mod rounding up to pi/2
    xmin, _, ymin, _ = bbox(P)
    P[:, 0] -= xmin
    P[:, 1] -= ymin
    return P


def grid(n: int) -> np.ndarray:
    """Trivial axis-aligned packing with k = ceil(sqrt(n)) columns."""
    k = math.isqrt(n)
    if k * k < n:
        k += 1
    i = np.arange(n)
    return np.stack([i % k + 0.5, i // k + 0.5, np.zeros(n)], axis=1)


# ----------------------------------------------------------------------------- derived helpers

def L_of(P) -> float:
    """Container side of P after normalization."""
    return side_length(normalize(P))


def tilt_of(P) -> np.ndarray:
    """Tilt of each square in [0, pi/4]: its angle distance to the nearest axis-aligned position."""
    t = np.mod(as_layout(P)[:, 2], HALF_PI)
    return np.minimum(t, HALF_PI - t)


def signature(P, bin_width: float = 0.02):
    """Structure key of a layout: number of tilted squares and their sorted tilts in bins.

    Two layouts with the same key are treated as the same structure when seeds are clustered.
    """
    t = tilt_of(P)
    m = t > 1e-3
    return int(m.sum()), tuple(np.round(np.sort(t[m]) / bin_width).astype(int).tolist())


def slack(P) -> np.ndarray:
    """Per-square minimum gap to its neighbours (inf if none is within reach)."""
    P = as_layout(P)
    s = np.full(len(P), np.inf)
    pairs = near_pairs(P, cutoff=1.0)
    if len(pairs):
        _, g, _ = pair_gaps(P, pairs)
        np.minimum.at(s, pairs[:, 0], g)
        np.minimum.at(s, pairs[:, 1], g)
    return s


def fit(P, L: float) -> np.ndarray:
    """Normalize P (side s) and rescale its centres towards side L:

        z -> h_i + (z - h_i) (L - 1) / (s - 1)        for z = x_i, y_i.

    For axis-aligned squares (h = 1/2) this maps the centre range [1/2, s - 1/2] exactly onto
    [1/2, L - 1/2]. A tilted square near the far wall can stick out of [0, L]^2 by a few
    hundredths, and the result overlaps when L < s: it is a start for the energy minimization,
    not a feasible layout.
    """
    P = normalize(P)
    s = side_length(P)
    h = half_extent(P[:, 2])
    Q = P.copy()
    if s > 1.0:
        Q[:, :2] = h[:, None] + (P[:, :2] - h[:, None]) * (L - 1.0) / (s - 1.0)
    return Q


def grid_side(n: int) -> int:
    """Side of the trivial grid packing, ceil(sqrt(n))."""
    k = math.isqrt(n)
    return k if k * k == n else k + 1
