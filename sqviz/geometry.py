"""Float-stage geometry mirroring the Kaggle squares-in-squares metric."""
import math
from dataclasses import dataclass
from typing import Sequence

FLOAT_TOL = 1e-8   # SAT per-axis tolerance (metric float stage)
AABB_PAD = 1e-7    # padding of AABBs in the sort-and-sweep broad phase


@dataclass(frozen=True)
class Sq:
    """Unit square: center (x, y), angle a (radians); *_str keep the original decimal text."""
    x_str: str
    y_str: str
    a_str: str
    x: float
    y: float
    a: float

    @staticmethod
    def of(x_str, y_str, a_str):
        return Sq(x_str, y_str, a_str, float(x_str), float(y_str), float(a_str))

    @staticmethod
    def from_floats(x, y, a):
        return Sq(repr(x), repr(y), repr(a), x, y, a)


def corners(x, y, a):
    """Four corners of the unit square, in the metric's order."""
    h = 0.5
    c, s = math.cos(a), math.sin(a)
    dx1, dy1 = h * c - h * s, h * s + h * c
    dx2, dy2 = -h * c - h * s, -h * s + h * c
    return [(x + dx1, y + dy1), (x + dx2, y + dy2), (x - dx1, y - dy1), (x - dx2, y - dy2)]


def _half_extent(a):
    return 0.5 * (abs(math.cos(a)) + abs(math.sin(a)))


def side_length(squares: Sequence[Sq]) -> float:
    """L = max(x-extent, y-extent), coordinates relative to square 0's center."""
    x0, y0 = squares[0].x, squares[0].y
    xmin = ymin = math.inf
    xmax = ymax = -math.inf
    for q in squares:
        h = _half_extent(q.a)
        dx, dy = q.x - x0, q.y - y0
        xmin, xmax = min(xmin, dx - h), max(xmax, dx + h)
        ymin, ymax = min(ymin, dy - h), max(ymax, dy + h)
    return max(xmax - xmin, ymax - ymin)


def sat_float(p: Sq, q: Sq) -> str:
    """'separated' | 'overlapping' | 'undecided' by SAT on the 4 edge normals."""
    cp, cq = corners(p.x, p.y, p.a), corners(q.x, q.y, q.a)
    axes = []
    for a in (p.a, q.a):
        c, s = math.cos(a), math.sin(a)
        axes += [(c, s), (-s, c)]
    min_o = math.inf
    for ax, ay in axes:
        pp = [ax * x + ay * y for x, y in cp]
        qq = [ax * x + ay * y for x, y in cq]
        o = min(max(pp), max(qq)) - max(min(pp), min(qq))
        if o < -FLOAT_TOL:
            return "separated"
        min_o = min(min_o, o)
    return "overlapping" if min_o > FLOAT_TOL else "undecided"


def candidate_pairs(squares: Sequence[Sq]):
    """Sort-and-sweep on x over padded AABBs; returns pairs (i, j), i < j, overlapping in x and y."""
    boxes = []
    for i, q in enumerate(squares):
        h = _half_extent(q.a) + AABB_PAD
        boxes.append((q.x - h, q.x + h, q.y - h, q.y + h, i))
    boxes.sort()
    pairs = []
    for k, (_, xmax, ylo, yhi, i) in enumerate(boxes):
        for m in range(k + 1, len(boxes)):
            xmin2, _, ylo2, yhi2, j = boxes[m]
            if xmin2 > xmax:
                break
            if ylo2 <= yhi and ylo <= yhi2:
                pairs.append((min(i, j), max(i, j)))
    return pairs


@dataclass
class PairReport:
    overlapping: list
    undecided: list


def classify(squares: Sequence[Sq]) -> PairReport:
    """Float-stage verdict for every candidate pair (no early exit)."""
    rep = PairReport([], [])
    for i, j in sorted(candidate_pairs(squares)):
        v = sat_float(squares[i], squares[j])
        if v == "overlapping":
            rep.overlapping.append((i, j))
        elif v == "undecided":
            rep.undecided.append((i, j))
    return rep


def grid_squares(n: int):
    """Trivial grid packing with k = ceil(sqrt(n)) columns, angle 0."""
    k = math.isqrt(n)
    if k * k < n:
        k += 1
    return [Sq.of(repr(i % k + 0.5), repr(i // k + 0.5), "0") for i in range(n)]
