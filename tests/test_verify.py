import json
import math
import unittest
from pathlib import Path
from unittest import mock

from sqviz import certify
from sqviz.certify import HAVE_MPMATH, certify_pairs, side_length_exact
from sqviz.geometry import PairReport, Sq, grid_squares
from sqviz.verify import NEED_MPMATH, grid_L, grid_score, verify_layout

FIXTURE = Path(__file__).resolve().parent.parent / "viewer" / "fixtures" / "geometry_cases.json"

A = ["0.5", "0.5", "0"]
Q_TRUNC = "0.785398163397448"  # pi/4 truncated to 15 decimals


def layout(name):
    with open(FIXTURE, encoding="utf-8") as f:
        lays = {lay["name"]: lay for lay in json.load(f)["layouts"]}
    return [Sq.of(*s) for s in lays[name]["squares"]]


def pair_status(b):
    return certify_pairs([Sq.of(*A), Sq.of(*b)], [(0, 1)])


class TestVerifyFloat(unittest.TestCase):
    def test_n5_diamond_ok_without_mpmath(self):
        v = verify_layout(5, layout("n5 diamond, 1e-6 gaps"), use_mpmath=False)
        self.assertTrue(v.ok)
        self.assertEqual(v.reason, "feasible")
        self.assertLess(abs(v.L - 2.7071077811865476), 1e-12)
        self.assertLess(abs(v.score - (v.L / math.sqrt(5) - 1)), 1e-15)
        self.assertIs(v.certified, False)

    def test_overlap_reason(self):
        v = verify_layout(3, layout("n3 one overlap"), use_mpmath=False)
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, "Squares 0 and 1 overlap (float check)")
        self.assertEqual(v.overlapping, [(0, 1)])

    def test_undecided_without_mpmath(self):
        v = verify_layout(9, layout("n9 grid"), use_mpmath=False)
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, NEED_MPMATH)
        self.assertEqual(len(v.undecided), 20)

    def test_row_count(self):
        sqs = layout("n3 one overlap")[:2]
        v = verify_layout(3, sqs, use_mpmath=False)
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, "n=3: expected 3 rows, got 2")

    def test_below_area_bound(self):
        sqs = [Sq.of("0.5", "0.5", "0"), Sq.of("0.5", "0.5", "0")]
        with mock.patch("sqviz.verify.classify", return_value=PairReport([], [])):
            v = verify_layout(2, sqs, use_mpmath=False)
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, "infeasible: L=1.000000 is below area lower bound sqrt(2)=1.414214")

    def test_grid_baseline(self):
        self.assertEqual(grid_L(5), 3)
        self.assertEqual(grid_L(9), 3)
        self.assertEqual(grid_L(10), 4)
        self.assertLess(abs(grid_score(5) - (3 / math.sqrt(5) - 1)), 1e-15)
        self.assertEqual(grid_score(9), 0.0)

    def test_to_json(self):
        d = verify_layout(3, layout("n3 one overlap"), use_mpmath=False).to_json()
        self.assertEqual(set(d), {"ok", "L", "score", "certified", "reason", "overlapping", "undecided"})
        self.assertEqual(d["overlapping"], [[0, 1]])
        json.dumps(d)

    def test_missing_mpmath_raises(self):
        with mock.patch.object(certify, "HAVE_MPMATH", False):
            with self.assertRaises(RuntimeError):
                certify_pairs([Sq.of(*A), Sq.of("1.5", "0.5", "0")], [(0, 1)])
            with self.assertRaises(RuntimeError):
                verify_layout(9, layout("n9 grid"), use_mpmath=True)


@unittest.skipUnless(HAVE_MPMATH, "mpmath not installed")
class TestCertified(unittest.TestCase):
    def test_grid_certified(self):
        v = verify_layout(9, layout("n9 grid"))
        self.assertTrue(v.ok, v.reason)
        self.assertTrue(v.certified)
        self.assertEqual(v.L, 3.0)

    def test_axis_touch_certified_separated(self):
        self.assertIs(pair_status(["1.5", "0.5", "0"]), True)

    def test_axis_overlap_1e30_rejected(self):
        b = ["1.499999999999999999999999999999", "0.5", "0"]
        self.assertIs(pair_status(b), False)
        v = verify_layout(2, [Sq.of(*A), Sq.of(*b)])
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, "Squares overlap (certified)")

    def test_axis_gap_1e30_ok(self):
        self.assertIs(pair_status(["1.500000000000000000000000000001", "0.5", "0"]), True)

    def test_rotated_contact_truncated_angle(self):
        # exact contact x0 = 1.7071067811865475244008443621048151... for this truncated angle
        self.assertIs(pair_status(["1.70710678118654752440084436210481", "0.5", Q_TRUNC]), False)
        self.assertIs(pair_status(["1.70710678118654752440084436210482", "0.5", Q_TRUNC]), True)

    def test_undecided_at_max_precision_rejected(self):
        b = ["1.4" + "9" * 599, "0.5", "0"]  # overlap 1e-600, beyond 500 digits
        self.assertIsNone(pair_status(b))
        v = verify_layout(2, [Sq.of(*A), Sq.of(*b)])
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, "Overlap undecidable at max precision")

    def test_exact_L(self):
        self.assertEqual(side_length_exact(layout("n9 grid")), 3.0)

    def test_undecided_comparison_both_mpmath_versions(self):
        from mpmath import iv
        self.assertIsNone(certify._le_zero(iv.mpf(["-1e-40", "1e-40"])))  # 1.3: returns None

        class Raises:  # 1.4: comparing overlapping intervals raises ValueError
            def __le__(self, other):
                raise ValueError("ambiguous")
        self.assertIsNone(certify._le_zero(Raises()))

    def test_dps_restored(self):
        import mpmath
        mp0, iv0 = mpmath.mp.dps, mpmath.iv.dps
        pair_status(["1.5", "0.5", "0"])
        side_length_exact(grid_squares(4))
        self.assertEqual((mpmath.mp.dps, mpmath.iv.dps), (mp0, iv0))


if __name__ == "__main__":
    unittest.main()
