"""Certified (mpmath interval) stage of the overlap check, plus 60-digit L.

Ported logic from the Kaggle "Squares in Squares" competition metric notebook
(kaggle.com/code/metric/squares-in-squares, version 20), Apache License 2.0.
Changes: restructured into functions over `Sq` objects; behavior kept the same.

mpmath is optional. Without it, HAVE_MPMATH is False and every function here
raises RuntimeError.
"""
from contextlib import contextmanager
from typing import Sequence

from sqviz.geometry import Sq

try:
    import mpmath
    from mpmath import iv
    HAVE_MPMATH = True
    MPMATH_VERSION = mpmath.__version__
except ImportError:  # pragma: no cover - depends on the environment
    mpmath = iv = None
    HAVE_MPMATH = False
    MPMATH_VERSION = None

DPS_LADDER = (50, 100, 200, 500)  # escalation of interval precision (decimal digits)
L_DPS = 60                         # precision for measuring L from the strings


def _require():
    if not HAVE_MPMATH:
        raise RuntimeError("mpmath is not installed: pip install mpmath")


@contextmanager
def working_dps(dps):
    """Set both iv.dps and mp.dps to `dps`, restoring both afterward."""
    old_iv, old_mp = iv.dps, mpmath.mp.dps
    iv.dps, mpmath.mp.dps = dps, dps
    try:
        yield
    finally:
        iv.dps, mpmath.mp.dps = old_iv, old_mp


def _iv_min(vals):
    """Interval enclosing min(vals), computed endpoint-wise (no interval comparisons)."""
    return iv.mpf([min(v.a for v in vals), min(v.b for v in vals)])


def _iv_max(vals):
    """Interval enclosing max(vals), computed endpoint-wise."""
    return iv.mpf([max(v.a for v in vals), max(v.b for v in vals)])


def _iv_corners(x, y, c, s):
    """Interval corners of the unit square; same formula and order as geometry.corners."""
    h = iv.mpf("0.5")
    dx1, dy1 = h * c - h * s, h * s + h * c
    dx2, dy2 = -h * c - h * s, -h * s + h * c
    return [(x + dx1, y + dy1), (x + dx2, y + dy2), (x - dx1, y - dy1), (x - dx2, y - dy2)]


def _le_zero(v):
    """True / False if v <= 0 is certified either way, None if the interval straddles 0."""
    try:
        return v <= iv.mpf("0")  # mpmath 1.3 returns None when undecided
    except ValueError:           # mpmath 1.4 raises instead
        return None


def _pair_status(p: Sq, q: Sq) -> str:
    """Interval SAT on the 4 edge normals at the current iv.dps.

    'separated' if some axis has overlap certified <= 0; 'undecided' if any axis is
    uncertain; otherwise (overlap certified > 0 on every axis) 'overlapping'.
    """
    trig, polys = [], []
    for sq in (p, q):
        x, y, a = iv.mpf(sq.x_str), iv.mpf(sq.y_str), iv.mpf(sq.a_str)
        c, s = iv.cos(a), iv.sin(a)
        trig.append((c, s))
        polys.append(_iv_corners(x, y, c, s))
    (c1, s1), (c2, s2) = trig
    axes = [(c1, s1), (-s1, c1), (c2, s2), (-s2, c2)]
    any_undecided = False
    for ax, ay in axes:
        proj1 = [ax * cx + ay * cy for cx, cy in polys[0]]
        proj2 = [ax * cx + ay * cy for cx, cy in polys[1]]
        min1, max1 = _iv_min(proj1), _iv_max(proj1)
        min2, max2 = _iv_min(proj2), _iv_max(proj2)
        overlap = _iv_min([max1, max2]) - _iv_max([min1, min2])
        le = _le_zero(overlap)
        if le is True:
            return "separated"
        if le is None:
            any_undecided = True
    return "undecided" if any_undecided else "overlapping"


def certify_pairs(squares: Sequence[Sq], pairs):
    """Certified verdict for float-undecided pairs, escalating 50 -> 100 -> 200 -> 500 digits.

    Returns True (all pairs certified separated), False (some pair certified overlapping),
    or None (some pair still undecided at 500 digits; the metric rejects this).
    Pairs already certified separated are not re-run at higher precision.
    """
    _require()
    pending = list(pairs)
    for dps in DPS_LADDER:
        with working_dps(dps):
            still = []
            for i, j in pending:
                status = _pair_status(squares[i], squares[j])
                if status == "overlapping":
                    return False
                if status == "undecided":
                    still.append((i, j))
        if not still:
            return True
        pending = still
    return None


def side_length_exact(squares: Sequence[Sq]) -> float:
    """L from the decimal strings at 60 digits, coordinates relative to square 0's center."""
    _require()
    with working_dps(L_DPS):
        x0, y0 = mpmath.mpf(squares[0].x_str), mpmath.mpf(squares[0].y_str)
        xs, ys = [], []
        h = mpmath.mpf("0.5")
        for sq in squares:
            x = mpmath.mpf(sq.x_str) - x0
            y = mpmath.mpf(sq.y_str) - y0
            a = mpmath.mpf(sq.a_str)
            c, s = mpmath.cos(a), mpmath.sin(a)
            dx1, dy1 = h * c - h * s, h * s + h * c
            dx2, dy2 = -h * c - h * s, -h * s + h * c
            for cx, cy in ((x + dx1, y + dy1), (x + dx2, y + dy2),
                           (x - dx1, y - dy1), (x - dx2, y - dy2)):
                xs.append(cx)
                ys.append(cy)
        return float(max(max(xs) - min(xs), max(ys) - min(ys)))
