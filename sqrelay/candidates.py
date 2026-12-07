"""Candidate placements for the structure IP at a fixed container side L.

A pool is the union of
  * axis-aligned unit squares anchored to the walls: lower-left corner (x0, y0) with
    x0 in {i} or {L - 1 - i}, y0 in {j} or {L - 1 - j}, i, j = 0..floor(L) - 1
    (the four corner-anchored unit lattices), plus optional "ragged" lines;
  * one or more tilted lattices: centres  c0 + (a + i) s1 e1 + (b + j) (shear e1 + s2 e2),
    e1 = (cos t, sin t), e2 = (-sin t, cos t). With s1, s2 >= 1 two members of the same lattice
    never overlap, so conflicts only arise between different groups.

Everything here is geometry; the integer program is in structure.py.
"""
import math

import numpy as np

from . import geom

DEG = math.pi / 180
ALL_CORNERS = ((0, 0), (0, 1), (1, 0), (1, 1))      # (anchored to right wall?, to top wall?)
CORNER_SETS = {"all": ALL_CORNERS, "diagA": ((0, 0), (1, 1)), "diagB": ((0, 1), (1, 0))}


def _offsets(L, far_wall):
    K = int(math.floor(L + 1e-9))
    return [L - 1 - i for i in range(K)] if far_wall else [float(i) for i in range(K)]


def axis_pool(L, corners=ALL_CORNERS, ragged=()):
    """Axis-aligned candidates, (m, 3) with angle 0.

    corners: which corner-anchored unit lattices to use.
    ragged:  extra lines (orient, wall_offset, delta). orient "col" keeps x0 = wall_offset and
             takes y0 = delta + j, j = 0, 1, ...; "row" is the transpose. These are columns/rows
             that sit on a wall lattice in one coordinate and are shifted in the other.
    """
    pts = set()
    for right, top in corners:
        for x0 in _offsets(L, right):
            for y0 in _offsets(L, top):
                pts.add((round(x0, 9), round(y0, 9)))
    for orient, w, d in ragged:
        j = 0
        while d + j <= L - 1 + 1e-12:
            pts.add((round(w, 9), round(d + j, 9)) if orient == "col" else (round(d + j, 9), round(w, 9)))
            j += 1
    pts = [p for p in pts if -1e-9 <= p[0] <= L - 1 + 1e-9 and -1e-9 <= p[1] <= L - 1 + 1e-9]
    A = np.array(sorted(pts), float).reshape(-1, 2) + 0.5
    return np.column_stack([A, np.zeros(len(A))])


def lattice(L, t, a, b, s1=1.0, s2=1.0, shear=0.0):
    """Tilted lattice candidates inside [0, L]^2, (m, 3) with angle t.

    s1 = s2 = 1, shear = 0 is the edge-to-edge lattice; s2 > 1 separates the rows (strips);
    shear shifts consecutive rows along their length.
    """
    h = float(geom.half_extent(t))
    e1 = np.array([math.cos(t), math.sin(t)])
    e2 = np.array([-math.sin(t), math.cos(t)])
    R = (int(math.ceil(L / min(s1, s2))) + 2) * (2 if shear else 1)
    I, J = np.meshgrid(np.arange(-R, R + 1), np.arange(-R, R + 1), indexing="ij")
    Iv, Jv = a + I.ravel(), b + J.ravel()
    C = L / 2 + (Iv * s1 + Jv * shear)[:, None] * e1 + (Jv * s2)[:, None] * e2
    keep = np.all((C >= h - 1e-12) & (C <= L - h + 1e-12), axis=1)
    C = C[keep]
    return np.column_stack([C, np.full(len(C), t)])


def build_pool(L, specs, corners=ALL_CORNERS, ragged=()):
    """Candidate pool for side L.

    specs: list of lattice parameter tuples (t, a, b[, s1, s2, shear]).
    Returns (C, tilted, gid): candidates (m, 3), boolean tilted flag, group id per candidate
    (k for lattice k, -1 for axis-aligned).
    """
    parts, ids = [], []
    for k, s in enumerate(specs):
        if abs(math.remainder(s[0], math.pi / 2)) < 1e-9:    # an untilted lattice adds nothing
            continue
        T = lattice(L, *s)
        parts.append(T)
        ids.append(np.full(len(T), k))
    T = np.vstack(parts) if parts else np.zeros((0, 3))
    gid = np.concatenate(ids) if ids else np.zeros(0, int)
    if len(T):                                                # drop duplicates across lattices
        key = np.round(np.column_stack([T[:, :2], np.mod(T[:, 2], math.pi / 2)]) / 1e-7).astype(np.int64)
        _, idx = np.unique(key, axis=0, return_index=True)
        idx = np.sort(idx)
        T, gid = T[idx], gid[idx]
    A = axis_pool(L, corners, ragged)
    C = np.vstack([T, A])
    return C, np.r_[np.ones(len(T), bool), np.zeros(len(A), bool)], np.r_[gid, np.full(len(A), -1)].astype(int)


def conflicts(C, gid=None, tol=1e-9, slack=0.0):
    """Pairs of candidates that cannot both be chosen, as an (m, 2) index array.

    A pair conflicts when its exact separating-axis gap is below -tol (the interiors overlap).
    With slack > 0, pairs from different groups also conflict when their gap is below slack,
    which leaves room where two structures meet.
    """
    pairs = geom.near_pairs(C, cutoff=0.05 + slack)
    if len(pairs) == 0:
        return pairs
    _, gaps, _ = geom.pair_gaps(C, pairs)
    bad = gaps < -tol
    if slack > 0 and gid is not None:
        bad |= (gid[pairs[:, 0]] != gid[pairs[:, 1]]) & (gaps < slack - tol)
    return pairs[bad]


def point_cliques(C, depth=1e-6):
    """Point-cover cliques: for every candidate centre p, the candidates that contain p strictly
    inside. Any two of them overlap, so at most one can be chosen. Only sets of 3 or more are
    returned (a pair is already a conflict edge)."""
    d = C[None, :, :2] - C[:, None, :2]
    c, s = np.cos(C[:, 2]), np.sin(C[:, 2])
    u = np.abs(d[..., 0] * c[None, :] + d[..., 1] * s[None, :])
    v = np.abs(-d[..., 0] * s[None, :] + d[..., 1] * c[None, :])
    inside = (u < 0.5 - depth) & (v < 0.5 - depth)
    out, seen = [], set()
    for p in range(len(C)):
        K = np.flatnonzero(inside[p])
        if len(K) >= 3 and tuple(K) not in seen:
            seen.add(tuple(K))
            out.append(K)
    return out


# ----------------------------------------------------------------------------- line structure

def extents(C):
    """(x_lo, x_hi, y_lo, y_hi) of each candidate's bounding box."""
    h = geom.half_extent(C[:, 2])
    return C[:, 0] - h, C[:, 0] + h, C[:, 1] - h, C[:, 1] + h


def axis_lines(lo, hi):
    """Midpoints between consecutive distinct end points of the intervals [lo, hi].

    Every distinct set of intervals that one line can cross is crossed by one of these lines.
    """
    b = np.unique(np.round(np.r_[lo, hi], 7))
    return 0.5 * (b[:-1] + b[1:]) if len(b) > 1 else b


def crossing(lo, hi, c, eps=1e-6):
    """Boolean (lines, intervals): line c lies strictly inside interval (lo, hi)."""
    return (lo[None, :] < c[:, None] - eps) & (hi[None, :] > c[:, None] + eps)


def max_axis_line(P, tilt_tol=2 * DEG, interior_only=True):
    """Largest number of axis-aligned squares of layout P crossed by one horizontal or vertical
    line (interior lines 1 < c < L - 1 only, by default)."""
    P = geom.normalize(P)
    ax = geom.tilt_of(P) <= tilt_tol
    L = geom.side_length(P)
    best = 0
    if not ax.any():
        return 0
    xlo, xhi, ylo, yhi = extents(P)
    for lo, hi in ((ylo, yhi), (xlo, xhi)):
        c = axis_lines(lo[ax], hi[ax])
        if interior_only:
            c = c[(c > 1 + 1e-6) & (c < L - 1 - 1e-6)]
        if len(c):
            best = max(best, int(crossing(lo[ax], hi[ax], c).sum(1).max()))
    return best
