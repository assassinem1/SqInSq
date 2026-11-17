import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sqviz import packing_io
from sqviz.geometry import Sq
from sqviz.packing_io import (atomic_write_text, csv_text, parse_csv_file, parse_csv_text,
                              write_csv)

HDR = "id,n,square_id,x,y,angle\n"
LONG = "2.70710678118654752440084436210484903928483593768847"


class TestPackingIO(unittest.TestCase):
    def test_roundtrip_verbatim(self):
        t = HDR + f"0,1,0,{LONG},1.5e-3,-0.25\n"
        out = csv_text(parse_csv_text(t).puzzles)
        for s in (LONG, "1.5e-3", "-0.25"):
            self.assertIn(s, out)

    def test_wrong_row_count(self):
        p = parse_csv_text(HDR + "0,3,0,0,0,0\n1,3,1,1,0,0\n")
        self.assertEqual(p.issues[3], "n=3: expected 3 rows, got 2")
        self.assertNotIn(3, p.puzzles)

    def test_bad_square_ids(self):
        p = parse_csv_text(HDR + "0,2,0,0,0,0\n1,2,0,1,0,0\n")
        self.assertEqual(p.issues[2], "n=2: square_ids should be 0..1, got [0]")
        p = parse_csv_text(HDR + "0,2,a,0,0,0\n1,2,1,1,0,0\n")
        self.assertEqual(p.issues[2], "n=2: invalid square_id: 'a'")

    def test_bad_value(self):
        p = parse_csv_text(HDR + "0,1,0,1+sqrt(2),0,0\n")
        self.assertTrue(p.issues[1].startswith(
            "n=1, square 0: cannot parse coordinates: not a decimal number: '1+sqrt(2)'"))

    def test_bounds(self):
        p = parse_csv_text(HDR + "0,1,0,20000,0,0\n")
        self.assertEqual(p.issues[1],
                         "n=1, square 0: coordinate out of bounds (|x|, |y| must be <= 10000)")
        p = parse_csv_text(HDR + "0,1,0,0,0,101\n")
        self.assertEqual(p.issues[1],
                         "n=1, square 0: angle out of bounds (|angle| must be <= 100 radians)")

    def test_infinite(self):
        p = parse_csv_text(HDR + "0,1,0,1e999,0,0\n")
        self.assertIn("value out of range for a double", p.issues[1])

    def test_file_errors(self):
        p = parse_csv_text("id,n,square_id,y,angle\n0,1,0,0,0\n")
        self.assertEqual(p.file_error, "Missing columns: {'x'}")
        p = parse_csv_text(HDR + "0,abc,0,0,0,0\n")
        self.assertEqual(p.file_error, "Row 2: invalid n value: 'abc'")
        self.assertEqual(p.puzzles, {})
        p = parse_csv_text(HDR + "0,1001,0,0,0,0\n")
        self.assertEqual(p.file_error, "Row 2: n=1001 out of range [1, 1000]")

    def test_id_column_not_required(self):
        p = parse_csv_text("n,square_id,x,y,angle\n1,0,0.5,0.25,0.1\n")
        self.assertIsNone(p.file_error)
        self.assertEqual(p.puzzles[1], [Sq.of("0.5", "0.25", "0.1")])

    def test_one_bad_n_isolated(self):
        p = parse_csv_text(HDR + "0,1,0,0,0,0\n1,2,0,0,0,0\n")
        self.assertIn(1, p.puzzles)
        self.assertIn(2, p.issues)

    def test_quirky_csv_formats(self):
        base = HDR + "0,1,0,0.5,0.25,0.1\n1,2,0,0,0,0\n2,2,1,2,0,0\n"
        ref = parse_csv_text(base)
        self.assertIsNone(ref.file_error)
        self.assertEqual(set(ref.puzzles), {1, 2})
        variants = [
            base.replace("\n", "\r\n"),
            base + "\n",
            "id,n,square_id,x,y,angle,note\n0,1,0,0.5,0.25,0.1,hi\n"
            "1,2,0,0,0,0,\n2,2,1,2,0,0,\n",
            "angle,x,y,square_id,n,id\n0.1,0.5,0.25,0,1,0\n0,0,0,0,2,1\n0,2,0,1,2,2\n",
            "﻿" + base,
        ]
        for v in variants:
            self.assertEqual(parse_csv_text(v).puzzles, ref.puzzles)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "bom.csv"
            f.write_bytes(b"\xef\xbb\xbf" + base.encode())
            self.assertEqual(parse_csv_file(f).puzzles, ref.puzzles)

    def test_write_csv_atomic_and_ids(self):
        sq = Sq.of("0", "0", "0")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "sub" / "out.csv"
            write_csv(f, {2: [sq, sq], 1: [sq]})
            lines = f.read_text().splitlines()
            self.assertEqual(lines[0], "id,n,square_id,x,y,angle")
            rows = [l.split(",") for l in lines[1:]]
            self.assertEqual([r[0] for r in rows], ["0", "1", "2"])
            self.assertEqual([r[1] for r in rows], ["1", "2", "2"])
            self.assertEqual(list(f.parent.glob("*.tmp")), [])

    def test_write_failure_leaves_no_tmp(self):
        sq = Sq.of("0", "0", "0")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "out.csv"
            with mock.patch.object(packing_io.os, "replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    write_csv(f, {1: [sq]})
                with self.assertRaises(OSError):
                    atomic_write_text(Path(d) / "m.json", "{}")
            self.assertEqual(list(Path(d).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
