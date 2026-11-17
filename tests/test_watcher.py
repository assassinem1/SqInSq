import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sqviz import records
from sqviz.geometry import Sq, grid_squares
from sqviz.packing_io import csv_text
from sqviz.records import RecordStore
from sqviz.watcher import ResultsWatcher

FIXTURE = Path(__file__).resolve().parent.parent / "viewer" / "fixtures" / "geometry_cases.json"


def diamond():
    with open(FIXTURE, encoding="utf-8") as f:
        lays = {lay["name"]: lay for lay in json.load(f)["layouts"]}
    return [Sq.of(*s) for s in lays["n5 diamond, 1e-6 gaps"]["squares"]]


class WatcherCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.results = root / "results"
        self.best = root / "best"
        self.results.mkdir()
        self.who = "Wen W."
        self.store = RecordStore(self.best, use_mpmath=False)
        self.w = ResultsWatcher(self.results, self.store, lambda: self.who)

    def write(self, name, puzzles):
        (self.results / name).write_text(csv_text(puzzles), encoding="utf-8")

    def names(self):
        return [f.name for f in self.w.files()]

    def test_unstable_file_not_ingested(self):
        self.write("a.csv", {5: diamond()})
        self.w.poll()
        self.assertEqual(self.names(), [])           # first sighting
        self.assertTrue(self.w.poll())
        info = self.w.files()[0]
        self.assertEqual(info.ns, [5])
        self.assertEqual(info.ingest[5], "saved")
        self.assertFalse(self.w.poll())              # nothing new
        self.write("a.csv", {5: diamond(), 2: grid_squares(2)})   # size changes
        self.w.poll()
        self.assertEqual(self.w.files()[0].ns, [5])  # not re-processed yet
        self.assertTrue(self.w.poll())
        self.assertEqual(self.w.files()[0].ns, [2, 5])

    def test_only_better_attempted(self):
        self.write("a.csv", {5: diamond(), 2: grid_squares(2)})
        self.w.poll()
        self.w.poll()
        self.assertEqual(self.w.files()[0].ingest, {5: "saved"})

    def test_rejected_reason_recorded(self):
        sqs = [Sq.of("0.5", "0.5", "0"), Sq.of("1.2", "0.5", "0.3")]
        self.write("a.csv", {2: sqs})
        self.w.poll()
        self.w.poll()
        self.assertEqual(self.w.files()[0].ingest[2], "Squares 0 and 1 overlap (float check)")

    def test_deleted_file_removed(self):
        self.write("a.csv", {5: diamond()})
        self.w.poll()
        self.w.poll()
        (self.results / "a.csv").unlink()
        self.assertTrue(self.w.poll())
        self.assertEqual(self.names(), [])
        self.assertTrue(list(self.best.rglob("*.csv")))

    def test_no_author_then_reingest(self):
        self.who = ""
        self.write("a.csv", {5: diamond()})
        self.w.poll()
        self.w.poll()
        self.assertEqual(self.w.files()[0].ingest[5], "no author set")
        self.who = "Wen W."
        self.w.reingest_all()
        self.assertEqual(self.w.files()[0].ingest[5], "saved")

    def test_undecodable_file_listed_and_does_not_block_others(self):
        (self.results / "a_bad.csv").write_bytes(b"\xff\xfe")
        self.write("b_good.csv", {5: diamond()})
        self.w.poll()
        self.w.poll()
        by = {f.name: f for f in self.w.files()}
        bad = by["a_bad.csv"]
        self.assertTrue(bad.file_error.startswith("cannot read file:"), bad.file_error)
        self.assertEqual(bad.ns, [])
        self.assertEqual(bad.ingest, {})
        self.assertEqual(by["b_good.csv"].ingest[5], "saved")
        self.assertFalse(self.w.poll())   # bad file is not retried

    def test_parsed_unknown_name(self):
        with self.assertRaises(KeyError):
            self.w.parsed("../x.csv")

    def test_parsed_known_and_to_json(self):
        self.write("a.csv", {5: diamond()})
        self.w.poll()
        self.w.poll()
        self.assertIn(5, self.w.parsed("a.csv").puzzles)
        js = self.w.files()[0].to_json()
        json.dumps(js)
        self.assertEqual(js["ingest"], {"5": "saved"})

    def test_bulk_ingest_one_refresh_and_cache_write_per_poll(self):
        """A file improving many n saves them all without a full rescan per save (finding I2)."""
        from tests.test_records import beats_grid
        ks = range(2, 13)
        cache = Path(self.tmp.name) / "out" / "verify.json"
        self.store = RecordStore(self.best, cache, use_mpmath=False)
        self.w = ResultsWatcher(self.results, self.store, lambda: self.who)
        self.write("many.csv", {k * k + 1: beats_grid(k) for k in ks})
        real_write = records.atomic_write_text
        cache_writes = []

        def spy(path, text):
            if Path(path) == cache:
                cache_writes.append(1)
            return real_write(path, text)
        with mock.patch.object(self.store, "refresh", wraps=self.store.refresh) as refresh,                 mock.patch.object(records, "atomic_write_text", side_effect=spy):
            self.w.poll()
            self.assertTrue(self.w.poll())
            self.assertEqual(refresh.call_count, 2)       # one per poll, none per save
            self.assertEqual(len(cache_writes), 1)        # flushed once, at the end of the poll
            self.assertFalse(self.w.poll())               # nothing new
        ns = [k * k + 1 for k in ks]
        self.assertEqual(self.w.files()[0].ingest, {n: "saved" for n in ns})
        self.assertEqual(self.store.all_ns(), ns)
        self.assertTrue(all(self.store.team_best(n).slug == "wen-w" for n in ns))
        self.assertEqual(len(json.loads(cache.read_text(encoding="utf-8"))), len(ns))

    def test_pending_without_author(self):
        self.who = ""
        self.write("a.csv", {5: diamond()})
        self.w.poll()
        self.w.poll()
        self.assertEqual(self.w.pending_without_author(), 1)
        self.who = "Wen W."
        self.w.reingest_all()
        self.assertEqual(self.w.pending_without_author(), 0)


if __name__ == "__main__":
    unittest.main()
