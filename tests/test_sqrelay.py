"""Unit tests for the sqrelay package (needs numpy, scipy, numba, gurobipy, mpmath)."""
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from sqrelay import candidates as cand
from sqrelay import energy, geom, lp, moves, pipeline, search, store, structure

L5 = 2 + 1 / math.sqrt(2)


def diamond5():
    """Four axis-aligned corner squares and a 45-degree square in the middle."""
    return np.array([[0.5, 0.5, 0], [L5 - 0.5, 0.5, 0], [0.5, L5 - 0.5, 0], [L5 - 0.5, L5 - 0.5, 0],
                     [L5 / 2, L5 / 2, math.pi / 4]])


class GeomTest(unittest.TestCase):
    def test_gaps(self):
        _, g, ax = geom.pair_gaps(np.array([[0, 0, 0], [1.0, 0, 0]]))
        self.assertAlmostEqual(g[0], 0.0, places=14)
        self.assertAlmostEqual(ax[0, 0], 1.0)
        _, g, _ = geom.pair_gaps(np.array([[0, 0, 0], [0.9, 0, 0]]))
        self.assertAlmostEqual(g[0], -0.1, places=14)
        _, g, _ = geom.pair_gaps(np.array([[0, 0, 0], [2.0, 0, math.pi / 4]]))
        self.assertAlmostEqual(g[0], 1.5 - math.sqrt(2) / 2, places=14)

    def test_side_fit_signature(self):
        P = diamond5()
        self.assertAlmostEqual(geom.side_length(P), L5, places=14)
        Q = geom.fit(P, 3.0)
        self.assertAlmostEqual(geom.side_length(Q), 3.0, places=12)
        self.assertEqual(geom.signature(P)[0], 1)
        self.assertEqual(geom.signature(geom.grid(9)), (0, ()))
        self.assertEqual([geom.grid_side(n) for n in (1, 2, 4, 5, 9, 10)], [1, 2, 2, 3, 3, 4])


class StoreTest(unittest.TestCase):
    def test_certify_and_roundtrip(self):
        Q, v = store.certify(5, diamond5())
        self.assertIsNotNone(Q)
        self.assertTrue(v.ok)
        self.assertAlmostEqual(v.L, L5, delta=1e-8)
        Q, v = store.certify(9, geom.grid(9))
        self.assertEqual(v.score, 0.0)
        bad = np.array([[0.5, 0.5, 0], [0.9, 0.5, 0]])
        self.assertIsNone(store.certify(2, bad)[0])
        with tempfile.TemporaryDirectory() as d:
            store.write_layouts(Path(d) / "a.csv", {5: diamond5(), 9: geom.grid(9)})
            back = store.read_layouts(Path(d) / "a.csv")
            self.assertEqual(sorted(back), [5, 9])
            self.assertAlmostEqual(geom.L_of(back[5]), L5, places=12)


class CandidateTest(unittest.TestCase):
    def test_same_lattice_never_conflicts(self):
        T = cand.lattice(6.3, 0.4, 0.2, 0.7)
        self.assertGreater(len(T), 10)
        self.assertEqual(len(cand.conflicts(T)), 0)

    def test_conflicts_match_brute_force(self):
        C, tilted, gid = cand.build_pool(3.7, [(math.pi / 4, 0.0, 0.5)])
        pairs = {tuple(p) for p in cand.conflicts(C)}
        _, gaps, _ = geom.pair_gaps(C)                       # all pairs
        brute = {tuple(p) for p, g in zip(geom.all_pairs(len(C)), gaps) if g < -1e-9}
        self.assertEqual(pairs, brute)

    def test_point_cliques_are_cliques(self):
        C, tilted, gid = cand.build_pool(4.7, [(math.pi / 4, 0.0, 0.0), (0.5, 0.3, 0.1)])
        conf = {tuple(p) for p in cand.conflicts(C)}
        cl = cand.point_cliques(C)
        self.assertGreater(len(cl), 0)
        for K in cl:
            for a in range(len(K)):
                for b in range(a + 1, len(K)):
                    self.assertIn((K[a], K[b]), conf)

    def test_axis_pool_inside_container(self):
        A = cand.axis_pool(4.3, ragged=[("col", 0.0, 0.25)])
        self.assertTrue(np.all(A[:, :2] >= 0.5 - 1e-9) and np.all(A[:, :2] <= 4.3 - 0.5 + 1e-9))
        self.assertTrue(np.any(np.isclose(A[:, 1], 0.75)))


class StructureTest(unittest.TestCase):
    def test_lattice_fill_finds_the_n5_structure(self):
        P, status, nt = structure.lattice_fill(2.70, math.pi / 4, 0.0, 0.0)
        self.assertEqual((len(P), nt), (4, 0))               # below 2 + 1/sqrt(2): only 4 fit
        P, status, nt = structure.lattice_fill(2.71, math.pi / 4, 0.0, 0.0)
        self.assertEqual((len(P), nt, status), (5, 1, "OPTIMAL"))
        self.assertGreaterEqual(geom.min_gap(P), -1e-9)

    def test_line_limit_is_enforced(self):
        L, K = 8.7, 8
        member = {"kind": "double", "specs": [(math.pi / 4, 0.1, 0.2), (0.3, 0.6, 0.4)], "corners": "all", "ragged": []}
        P0, _, _, _ = structure.member_fill(L, member, line_r=0)
        P2, _, nt, stats = structure.member_fill(L, member, line_r=2)
        self.assertGreater(stats["line_rows"], 0)
        self.assertLessEqual(cand.max_axis_line(P2), K - 2)
        self.assertLessEqual(len(P2), len(P0))               # a constraint cannot add squares
        self.assertGreaterEqual(geom.min_gap(P2), -1e-9)

    def test_exact_count_and_bound(self):
        C, tilted, gid = cand.build_pool(3.72, [(math.pi / 4, 0.0, 0.5)])
        ip = structure.StructureIP(C, tilted, gid)
        sel, status, bound = ip.max_count()
        self.assertEqual(len(sel), 10)
        self.assertGreaterEqual(ip.lp_bound(), 10 - 1e-6)
        sol, _ = ip.solve_exact(9)
        self.assertEqual(len(sol), 9)
        self.assertIsNone(ip.solve_exact(11)[0])


class LpTest(unittest.TestCase):
    def test_translation_lp_closes_a_gap_exactly(self):
        P = np.array([[0.5, 0.5, 0.0], [1.8, 0.5, 0.0]])
        Q, L = lp.translate_squeeze(P)
        self.assertAlmostEqual(L, 2.0, delta=1e-7)
        self.assertGreaterEqual(geom.min_gap(Q), 0.0)

    def test_squeeze_is_monotone_and_feasible(self):
        rng = np.random.default_rng(0)
        P = geom.grid(10).astype(float)
        P[:, :2] *= 1.15
        P[:, 2] = rng.normal(0, 0.05, 10)
        L0 = geom.side_length(geom.normalize(P))
        Q = lp.squeeze(P, time_limit=20)
        self.assertGreaterEqual(geom.min_gap(Q), -1e-9)
        self.assertLess(geom.L_of(Q), L0)

    def test_squeeze_reaches_the_n5_optimum_from_the_lattice_fill(self):
        P, _, _ = structure.lattice_fill(2.75, math.pi / 4, 0.0, 0.0)
        Q = lp.squeeze(P, time_limit=20)
        self.assertAlmostEqual(geom.L_of(Q), L5, delta=1e-7)


class EnergyTest(unittest.TestCase):
    def test_zero_iff_feasible(self):
        E, _ = energy.energy(diamond5() + [0, 0, 0], L5 + 1e-9)
        self.assertLess(E, 1e-20)
        E, _ = energy.energy(diamond5(), L5 - 0.05)
        self.assertGreater(E, 1e-6)

    def test_gradient_matches_finite_differences(self):
        rng = np.random.default_rng(1)
        L = 3.2
        P = np.column_stack([rng.uniform(0.3, L - 0.3, 9), rng.uniform(0.3, L - 0.3, 9), rng.uniform(0, 1.5, 9)])
        E, g = energy.energy(P, L)
        self.assertGreater(E, 1e-3)
        h = 1e-6
        for i, j in [(0, 0), (3, 1), (5, 2), (8, 2), (2, 0)]:
            Pp, Pm = P.copy(), P.copy()
            Pp[i, j] += h
            Pm[i, j] -= h
            fd = (energy.energy(Pp, L)[0] - energy.energy(Pm, L)[0]) / (2 * h)
            self.assertAlmostEqual(g[i, j], fd, delta=1e-5 * max(1.0, abs(fd)))

    def test_minimize_and_compress(self):
        P = geom.fit(geom.grid(7), 3.2)
        Q, E, _ = energy.minimize_overlap(P, 3.2)
        self.assertLess(E, energy.E_FEAS)
        R, L = energy.compress(Q, 3.2, step0=0.01, step_min=1e-5)
        self.assertLessEqual(L, 3.2)
        self.assertLess(energy.energy(R, L)[0], energy.E_FEAS)


class MovesTest(unittest.TestCase):
    def test_counts(self):
        rng = np.random.default_rng(0)
        P = diamond5()
        D = moves.deletions(P, rng)
        self.assertTrue(all(len(Q) == 4 for _, Q in D))
        self.assertIn(4, [i for i, _ in D])                  # the tilted square is tried
        X = moves.extend_strip(P)
        self.assertEqual(len(X), 5 + 2 * 2 + 1)
        self.assertGreaterEqual(geom.min_gap(X), -1e-12)
        self.assertAlmostEqual(geom.side_length(X), L5 + 1, places=12)
        self.assertEqual(len(moves.insert_far(P, 3.0, rng)), 6)
        for mv in moves.KICKS:
            self.assertEqual(moves.kick_move(P, L5, mv, rng).shape, P.shape)
        Q, name = moves.hop_move(P, L5, rng)
        self.assertEqual(Q.shape, P.shape)


class SearchAndBookTest(unittest.TestCase):
    def test_polish_never_worsens(self):
        P, _, _ = structure.lattice_fill(3.75, math.pi / 4, 0.0, 0.5)
        Q, L = search.polish(P, sq_time=5, nlp_time=3)
        self.assertTrue(search.feasible(Q))
        self.assertLessEqual(L, geom.L_of(P) + 1e-9)
        self.assertAlmostEqual(L, 3 + 1 / math.sqrt(2), delta=1e-6)

    def test_book(self):
        book = pipeline.Book(20)
        self.assertEqual(book.side(5), 3.0)
        self.assertFalse(book.offer(geom.grid(5), "grid"))                       # not below the grid
        loose = diamond5().copy()
        loose[:, :2] *= 1.02
        self.assertTrue(book.offer(loose, "loose"))
        self.assertTrue(book.offer(diamond5(), "tight"))
        self.assertFalse(book.offer(loose, "loose again"))
        self.assertAlmostEqual(book.side(5), L5, places=12)
        self.assertEqual(len(book.seeds[5]), 1)                                  # same structure: one seed
        overlapping = diamond5().copy()
        overlapping[4, 0] -= 0.3
        self.assertFalse(book.offer(overlapping, "bad"))
        self.assertAlmostEqual(book.total(), sum(store.score(n, book.side(n)) for n in range(1, 21)))

    def test_deficit(self):
        self.assertEqual(search.deficit(5, 2.2360680), 2e-4)
        self.assertAlmostEqual(search.deficit(55, 8.0), 1e-3 * (8 - math.sqrt(55)))


class EndToEndTest(unittest.TestCase):
    def test_structure_closure_polish_for_small_n(self):
        with tempfile.TemporaryDirectory() as d:
            s = pipeline.run(d, n_max=11, minutes=2, workers=2, relay=False, angles_deg=(45.0,),
                             offsets_45=2, L_step_45=0.04, members_per_k=0, polish_seconds=4.0)
            L = {r["n"]: r["L"] for r in s["per_n"]}
            self.assertAlmostEqual(L[5], L5, delta=1e-6)
            self.assertAlmostEqual(L[10], 3 + 1 / math.sqrt(2), delta=1e-6)
            self.assertEqual(L[9], 3.0)
            self.assertLess(s["total_score"], s["grid_score"])
            back = store.read_layouts(Path(d) / "submission.csv")
            self.assertEqual(sorted(back), list(range(1, 12)))
            self.assertTrue(all(store.verify(n, back[n]).ok for n in back))


class RobustnessTest(unittest.TestCase):
    """Defects found by the independent verification (docs/verification.md)."""

    def test_bad_warm_file_fails_before_anything_is_written(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "out"
            with self.assertRaisesRegex(ValueError, "not found"):
                pipeline.Run(pipeline.Config(), out, warm=Path(d) / "missing.csv")
            self.assertFalse(out.exists())
            junk = Path(d) / "junk.csv"
            junk.write_text("this is not a layout file\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                pipeline.Run(pipeline.Config(), out, warm=junk)
            self.assertFalse(out.exists())

    def test_score_lists_missing_n_and_rejects_overlap(self):
        import contextlib
        import io
        from sqrelay.__main__ import main
        with tempfile.TemporaryDirectory() as d:
            part = Path(d) / "part.csv"
            store.write_layouts(part, {5: store.certify(5, diamond5())[0]})   # exact contacts need finalize
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(["score", str(part), "--n-max", "6", "--known", "none"])
            self.assertFalse(code)
            self.assertIn("5 n not in the file", buf.getvalue())
            bad = Path(d) / "bad.csv"
            store.write_layouts(bad, {2: np.array([[0.5, 0.5, 0], [0.9, 0.5, 0]])})
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["score", str(bad)]), 1)

    def test_short_budget_says_that_the_relay_was_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            import contextlib
            import io
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                pipeline.run(d, n_max=5, minutes=0.01, workers=1, relay=True, angles_deg=(45.0,),
                             offsets_45=2, L_step_45=0.04, members_per_k=0, polish_seconds=2.0)
            self.assertIn("relay skipped", buf.getvalue())
            self.assertIn("relay_skipped", (Path(d) / "log.jsonl").read_text(encoding="utf-8"))
            self.assertTrue(store.verify(5, store.read_layouts(Path(d) / "submission.csv")[5]).ok)


if __name__ == "__main__":
    unittest.main()
