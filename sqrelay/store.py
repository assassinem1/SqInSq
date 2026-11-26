"""Certification and file I/O. The judge is sqviz.verify (the Kaggle-style check with the
certified mpmath stage); nothing is written to disk as a result unless it passes."""
import math
from pathlib import Path

import numpy as np

from sqviz.geometry import Sq
from sqviz.packing_io import atomic_write_text, csv_text, parse_csv_file
from sqviz.verify import Verdict, verify_layout

from . import geom

MAX_REPAIR = 1e-6    # finalize refuses layouts with a deeper penetration than this


def to_sqs(P) -> list:
    return [Sq.from_floats(float(x), float(y), float(a)) for x, y, a in geom.as_layout(P)]


def from_sqs(sqs) -> np.ndarray:
    return np.array([[q.x, q.y, q.a] for q in sqs], dtype=float).reshape(-1, 3)


def verify(n: int, P) -> Verdict:
    """Verdict of the Kaggle-style check with the certified stage on."""
    return verify_layout(n, to_sqs(P), use_mpmath=True)


def finalize(P, margin: float = 2e-9) -> np.ndarray:
    """Scale centres about the origin so that every pair has a gap of at least `margin`.

    On its best axis a pair has |u . dc| = reach + gap with reach >= 1, so scaling the centres
    by s raises the gap by (s - 1)(reach + gap) >= (s - 1)(1 + gap). The side grows by a
    relative (s - 1), about 1e-9.
    """
    P = geom.normalize(P)
    g = geom.min_gap(P)
    if g >= margin:
        return P
    if g < -MAX_REPAIR:
        raise ValueError(f"layout overlaps by {-g:.3e}; too deep to repair by scaling")
    P[:, :2] *= 1.0 + (margin - g) / (1.0 + min(g, 0.0))
    return P


def certify(n: int, P):
    """Return (layout, verdict) with verdict.ok True, or (None, verdict / None) if P cannot be
    certified. The layout is tried as given first (exact contacts certify as they are when the
    coordinates are exactly representable, as in the integer grid), then after finalize."""
    P = geom.normalize(P)
    if len(P) != n:
        return None, None
    v = verify(n, P)
    if v.ok:
        return P, v
    try:
        Q = finalize(P)
    except ValueError:
        return None, v
    v = verify(n, Q)
    return (Q, v) if v.ok else (None, v)


def read_layouts(path) -> dict:
    """{n: layout} from a Kaggle-schema CSV (partial files are fine).

    Raises ValueError with a readable message if the file is missing, is not such a CSV, or
    contains no usable puzzle.
    """
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"layout file not found: {path}")
    try:
        parsed = parse_csv_file(path)
    except (UnicodeDecodeError, OSError) as e:
        raise ValueError(f"cannot read {path} as a layout CSV: {e}") from None
    if parsed.file_error:
        raise ValueError(f"{path}: {parsed.file_error}")
    if not parsed.puzzles:
        raise ValueError(f"{path}: no valid puzzle found ({len(parsed.issues)} with issues)")
    return {n: from_sqs(sqs) for n, sqs in parsed.puzzles.items()}


def write_layouts(path, layouts: dict) -> None:
    """Write {n: layout} as a Kaggle-schema CSV (atomic)."""
    atomic_write_text(Path(path), csv_text({n: to_sqs(geom.normalize(P)) for n, P in sorted(layouts.items())}))


def score(n: int, L: float) -> float:
    return max(0.0, L / math.sqrt(n) - 1.0)
