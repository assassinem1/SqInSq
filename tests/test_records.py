import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sqviz import records
from sqviz.geometry import Sq, grid_squares
from sqviz.packing_io import write_csv
from sqviz.records import (BAD_AUTHOR, NO_AUTHOR, RecordStore, build_submission, slugify)
from sqviz.verify import grid_L, grid_score

FIXTURE = Path(__file__).resolve().parent.parent / "viewer" / "fixtures" / "geometry_cases.json"


def layout(name):
    with open(FIXTURE, encoding="utf-8") as f:
        lays = {lay["name"]: lay for lay in json.load(f)["layouts"]}
    return [Sq.of(*s) for s in lays[name]["squares"]]


def diamond_1e5():
    """n5 diamond with 1e-5 gaps: L = 2.7071167811865476 (worse than the 1e-6 fixture)."""
    c, m = "2.2071167811865476", "1.3535583905932738"
    return [Sq.of("0.5", "0.5", "0"), Sq.of(c, "0.5", "0"), Sq.of("0.5", c, "0"),
            Sq.of(c, c, "0"), Sq.of(m, m, "0.7853981633974483")]


class RecordsCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "best"

    def store(self, **kw):
        kw.setdefault("use_mpmath", False)
        return RecordStore(self.dir, **kw)

    def hand_write(self, n, slug, squares, meta=True):
        write_csv(self.dir / f"n{n:04d}" / f"{slug}.csv", {n: squares})
        if meta:
            (self.dir / f"n{n:04d}" / f"{slug}.json").write_text(
                json.dumps({"author": slug, "source": "hand", "saved_at": "2026-01-01T00:00:00Z"}),
                encoding="utf-8")


class TestSlug(unittest.TestCase):
    def test_slugify(self):
        self.assertEqual(slugify("Wen W."), "wen-w")
        self.assertEqual(slugify("  Zhang_Z  "), "zhang_z")
        self.assertEqual(slugify("N. Nguyen"), "n-nguyen")
        self.assertEqual(slugify("a--b"), "a--b")
        self.assertEqual(slugify("a - b"), "a---b")


class TestSave(RecordsCase):
    def test_unusable_author_name(self):
        with self.assertRaises(ValueError):
            slugify("温伟")
        s = self.store()
        r = s.try_save(5, layout("n5 diamond, 1e-6 gaps"), "温伟", "builder")
        self.assertFalse(r.saved)
        self.assertEqual(r.reason, BAD_AUTHOR)
        self.assertEqual(list(self.dir.rglob("*.csv")), [])
        r = s.try_save(5, layout("n5 diamond, 1e-6 gaps"), "", "builder")
        self.assertEqual(r.reason, NO_AUTHOR)

    def test_save_beats_grid(self):
        s = self.store()
        r = s.try_save(5, layout("n5 diamond, 1e-6 gaps"), "Wen W.", "builder")
        self.assertTrue(r.saved, r.reason)
        folder = self.dir / "n0005"
        self.assertTrue((folder / "wen-w.csv").exists())
        meta = json.loads((folder / "wen-w.json").read_text(encoding="utf-8"))
        for k in ("n", "L", "score", "author", "source", "saved_at", "certified", "mpmath_version"):
            self.assertIn(k, meta)
        self.assertEqual(s.team_best(5).slug, "wen-w")
        self.assertAlmostEqual(meta["L"], 2.7071077811865476)

    def test_reject_not_better(self):
        s = self.store()
        self.assertTrue(s.try_save(5, layout("n5 diamond, 1e-6 gaps"), "Wen W.", "b").saved)
        r = s.try_save(5, layout("n5 diamond, 1e-6 gaps"), "Wen W.", "b")
        self.assertFalse(r.saved)
        self.assertTrue(r.reason.startswith("not better than current best L="), r.reason)
        s2 = RecordStore(Path(self.tmp.name) / "empty", use_mpmath=False)
        r = s2.try_save(5, grid_squares(5), "Wen W.", "b")
        # grid squares touch, so without mpmath they fail certification first; either way: rejected
        self.assertFalse(r.saved)
        self.assertEqual(s2.baseline(5), grid_L(5))
        s3 = RecordStore(Path(self.tmp.name) / "empty3", use_mpmath=True) if records.certify.HAVE_MPMATH else None
        if s3:
            r = s3.try_save(5, grid_squares(5), "Wen W.", "b")
            self.assertTrue(r.reason.startswith("not better than current best L="), r.reason)

    def test_reject_overlap(self):
        r = self.store().try_save(3, layout("n3 one overlap"), "Wen W.", "b")
        self.assertFalse(r.saved)
        self.assertEqual(r.reason, "Squares 0 and 1 overlap (float check)")

    def test_only_own_file_written(self):
        self.hand_write(5, "zhang", diamond_1e5())
        zhang = self.dir / "n0005" / "zhang.csv"
        before = zhang.read_bytes()
        s = self.store()
        self.assertEqual(s.team_best(5).slug, "zhang")
        self.assertTrue(s.try_save(5, layout("n5 diamond, 1e-6 gaps"), "Wen W.", "b").saved)
        self.assertEqual(zhang.read_bytes(), before)
        self.assertEqual(s.team_best(5).slug, "wen-w")


class TestQueries(RecordsCase):
    def test_team_best_min_over_authors(self):
        self.hand_write(5, "zhang", diamond_1e5())
        self.hand_write(5, "wen", layout("n5 diamond, 1e-6 gaps"))
        s = self.store()
        self.assertEqual(s.team_best(5).slug, "wen")
        self.assertEqual([r.slug for r in s.records(5)], ["wen", "zhang"])
        self.assertEqual(s.records(7), [])
        self.assertEqual(s.all_ns(), [5])
        self.assertEqual(len(s.load(5)), 5)
        self.assertEqual(s.load(5, "zhang")[1].x_str, "2.2071167811865476")
        with self.assertRaises(KeyError):
            s.load(5, "nobody")
        with self.assertRaises(KeyError):
            s.load(6)

    def test_team_best_tie_earliest_saved_at(self):
        self.hand_write(5, "b-late", layout("n5 diamond, 1e-6 gaps"))
        self.hand_write(5, "z-early", layout("n5 diamond, 1e-6 gaps"))
        p = self.dir / "n0005" / "z-early.json"
        p.write_text(json.dumps({"author": "Z", "saved_at": "2025-01-01T00:00:00Z"}), encoding="utf-8")
        self.assertEqual(self.store().team_best(5).slug, "z-early")

    def test_invalid_author_file_excluded(self):
        self.hand_write(5, "bad", layout("n5 diamond, 1e-6 gaps")[:4], meta=False)
        self.hand_write(5, "good", layout("n5 diamond, 1e-6 gaps"))
        s = self.store()
        bad = [r for r in s.records(5) if r.slug == "bad"][0]
        # a 4-row file is parsed as a puzzle with n=5 rows missing
        self.assertFalse(bad.valid)
        self.assertEqual(bad.reason, "n=5: expected 5 rows, got 4")
        self.assertEqual((bad.author, bad.source), ("bad", "?"))
        self.assertEqual(s.team_best(5).slug, "good")

    def test_refresh_detects_external_change(self):
        s = self.store()
        self.assertFalse(s.refresh())
        self.hand_write(5, "zhang", diamond_1e5())
        self.assertTrue(s.refresh())
        self.assertEqual(s.team_best(5).slug, "zhang")
        self.assertFalse(s.refresh())

    def test_verify_cache(self):
        self.hand_write(5, "zhang", diamond_1e5())
        cache = Path(self.tmp.name) / "cache" / "verify.json"
        real = records.verify_layout
        with mock.patch.object(records, "verify_layout", side_effect=real) as m:
            self.store(cache_path=cache)
            self.assertEqual(m.call_count, 1)
        data = json.loads(cache.read_text(encoding="utf-8"))
        key = hashlib.sha256((self.dir / "n0005" / "zhang.csv").read_bytes()).hexdigest() + ":float"
        self.assertIn(key, data)
        with mock.patch.object(records, "verify_layout", side_effect=real) as m:
            s = self.store(cache_path=cache)
            self.assertEqual(m.call_count, 0)
            self.assertEqual(s.team_best(5).slug, "zhang")
        cache.write_text("not json", encoding="utf-8")
        with mock.patch.object(records, "verify_layout", side_effect=real) as m:
            self.store(cache_path=cache)
            self.assertEqual(m.call_count, 1)


class TestSubmission(RecordsCase):
    def test_build_submission(self):
        self.hand_write(5, "wen", layout("n5 diamond, 1e-6 gaps"))
        s = self.store()
        out = Path(self.tmp.name) / "sub" / "submission.csv"
        rep = build_submission(s, out)
        with open(out, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), sum(range(1, 1001)))
        n5 = [r for r in rows if r["n"] == "5"]
        rec = layout("n5 diamond, 1e-6 gaps")
        self.assertEqual([(r["x"], r["y"], r["angle"]) for r in n5],
                         [(q.x_str, q.y_str, q.a_str) for q in rec])
        n2 = [r for r in rows if r["n"] == "2"]
        self.assertEqual([(r["x"], r["y"], r["angle"]) for r in n2],
                         [(q.x_str, q.y_str, q.a_str) for q in grid_squares(2)])
        self.assertEqual(rep.used_records, 1)
        self.assertEqual(rep.fallback[2], "no record")
        self.assertNotIn(5, rep.fallback)
        expect = sum(grid_score(n) for n in range(1, 1001) if n != 5) + s.team_best(5).score
        self.assertLess(abs(rep.total_score - expect), 1e-9)


if __name__ == "__main__":
    unittest.main()
