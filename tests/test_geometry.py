import json
import math
import random
import unittest
from pathlib import Path

from sqviz.geometry import (Sq, candidate_pairs, classify, corners,
                            grid_squares, sat_float, side_length)

FIXTURE = Path(__file__).resolve().parent.parent / "viewer" / "fixtures" / "geometry_cases.json"


def load_fixture():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


class TestGeometry(unittest.TestCase):
    def test_fixture_pairs(self):
        for case in load_fixture()["pairs"]:
            with self.subTest(case["name"]):
                a, b = Sq.of(*case["a"]), Sq.of(*case["b"])
                self.assertEqual(sat_float(a, b), case["expect"])
                self.assertEqual(sat_float(b, a), case["expect"])

    def test_fixture_layouts(self):
        for lay in load_fixture()["layouts"]:
            with self.subTest(lay["name"]):
                sqs = [Sq.of(*s) for s in lay["squares"]]
                self.assertLess(abs(side_length(sqs) - lay["L"]), 1e-12)
                rep = classify(sqs)
                self.assertEqual([list(p) for p in rep.overlapping], lay["overlapping"])
                self.assertEqual(len(rep.undecided), lay["undecided_count"])

    def test_corners_order(self):
        got = [(round(x, 1), round(y, 1)) for x, y in corners(0.5, 0.5, 0.0)]
        self.assertEqual(got, [(1.0, 1.0), (0.0, 1.0), (0.0, 0.0), (1.0, 0.0)])

    def test_grid_squares(self):
        g = grid_squares(5)
        self.assertEqual(len(g), 5)
        self.assertEqual((g[4].x_str, g[4].y_str, g[4].a_str), ("1.5", "1.5", "0"))
        self.assertEqual(side_length(g), 3.0)
        self.assertEqual(classify(grid_squares(10)).overlapping, [])

    def test_candidate_pairs_superset(self):
        rng = random.Random(0)
        sqs = [Sq.from_floats(rng.uniform(0, 15), rng.uniform(0, 15),
                              rng.uniform(0, math.pi / 2)) for _ in range(200)]
        brute = {(i, j) for i in range(200) for j in range(i + 1, 200)
                 if sat_float(sqs[i], sqs[j]) != "separated"}
        self.assertTrue(brute)
        self.assertTrue(brute <= set(candidate_pairs(sqs)))


if __name__ == "__main__":
    unittest.main()
