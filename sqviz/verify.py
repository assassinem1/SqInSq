"""Layout verdict: feasibility and score the way the Kaggle metric decides them."""
import math
from dataclasses import dataclass
from typing import Optional, Sequence

from sqviz import certify
from sqviz.geometry import Sq, classify, side_length

NEED_MPMATH = "near-contact pairs need mpmath to certify: pip install mpmath"
CERT_OVERLAP = "Squares overlap (certified)"
CERT_UNDECIDED = "near-contact pairs still undecided at 500 digits (rejected)"
AREA_TOL = 1e-7  # metric rejects L < sqrt(n) - 1e-7


@dataclass
class Verdict:
    ok: bool
    L: float
    score: float
    certified: bool
    reason: str
    overlapping: list
    undecided: list

    def to_json(self) -> dict:
        return {
            "ok": self.ok, "L": self.L, "score": self.score, "certified": self.certified,
            "reason": self.reason,
            "overlapping": [list(p) for p in self.overlapping],
            "undecided": [list(p) for p in self.undecided],
        }


def grid_L(n: int) -> int:
    """Side of the trivial grid packing, ceil(sqrt(n))."""
    k = math.isqrt(n)
    return k if k * k == n else k + 1


def grid_score(n: int) -> float:
    return grid_L(n) / math.sqrt(n) - 1


def verify_layout(n: int, squares: Sequence[Sq], use_mpmath: Optional[bool] = None) -> Verdict:
    """Verdict for puzzle n. ok=False layouts carry the grid score (what Kaggle assigns)."""
    if use_mpmath is None:
        use_mpmath = certify.HAVE_MPMATH
    if use_mpmath and not certify.HAVE_MPMATH:
        raise RuntimeError("use_mpmath=True but mpmath is not installed: pip install mpmath")

    def reject(reason, L, rep=None):
        return Verdict(False, L, grid_score(n), use_mpmath, reason,
                       rep.overlapping if rep else [], rep.undecided if rep else [])

    if len(squares) != n:
        L = side_length(squares) if squares else 0.0
        return reject(f"n={n}: expected {n} rows, got {len(squares)}", L)

    rep = classify(squares)
    float_L = side_length(squares)
    if rep.overlapping:
        i, j = rep.overlapping[0]
        return reject(f"Squares {i} and {j} overlap (float check)", float_L, rep)
    if rep.undecided:
        if not use_mpmath:
            return reject(NEED_MPMATH, float_L, rep)
        cert = certify.certify_pairs(squares, rep.undecided)
        if cert is False:
            return reject(CERT_OVERLAP, float_L, rep)
        if cert is None:
            return reject(CERT_UNDECIDED, float_L, rep)

    L = certify.side_length_exact(squares) if use_mpmath else float_L
    bound = math.sqrt(n)
    if L < bound - AREA_TOL:
        return reject(f"infeasible: L={L:.6f} is below area lower bound sqrt({n})={bound:.6f}", L, rep)

    score = max(0.0, L / math.sqrt(n) - 1)
    return Verdict(True, L, score, use_mpmath, "feasible", rep.overlapping, rep.undecided)
