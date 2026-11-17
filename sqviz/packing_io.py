"""Kaggle squares-in-squares CSV parsing/writing, with the metric's validation texts."""
import csv
import io
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .geometry import Sq

DECIMAL_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
MAX_LITERAL_CHARS = 100
MAX_COORD = 1e4
MAX_ANGLE = 100.0
MAX_N = 1000
REQUIRED = ("n", "square_id", "x", "y", "angle")


def check_decimal(s: str) -> str:
    """Return stripped s if it is a plain decimal literal of bounded length, else ValueError."""
    t = s.strip()
    if len(t) > MAX_LITERAL_CHARS or not DECIMAL_RE.match(t):
        shown = s if len(s) <= 40 else s[:40] + "..."
        raise ValueError(f"not a decimal number: {shown!r}")
    if float(t) in (float("inf"), float("-inf")):
        raise ValueError(f"value out of range for a double: {s!r}")
    return t


def build_square(n: int, sid: int, x: str, y: str, a: str) -> Sq:
    try:
        xs, ys, as_ = check_decimal(x), check_decimal(y), check_decimal(a)
    except ValueError as e:
        raise ValueError(f"n={n}, square {sid}: cannot parse coordinates: {e}")
    sq = Sq.of(xs, ys, as_)
    if abs(sq.x) > MAX_COORD or abs(sq.y) > MAX_COORD:
        raise ValueError(f"n={n}, square {sid}: coordinate out of bounds "
                         f"(|x|, |y| must be <= {MAX_COORD:g})")
    if abs(sq.a) > MAX_ANGLE:
        raise ValueError(f"n={n}, square {sid}: angle out of bounds "
                         f"(|angle| must be <= {MAX_ANGLE:g} radians)")
    return sq


@dataclass
class ParsedFile:
    puzzles: dict   # n -> list[Sq], ordered by square_id
    issues: dict    # n -> first validation failure text
    file_error: "str | None" = None


def parse_csv_text(text: str) -> ParsedFile:
    if text.startswith("﻿"):
        text = text[1:]
    reader = csv.DictReader(io.StringIO(text, newline=""))
    missing = set(REQUIRED) - set(reader.fieldnames or [])
    if missing:
        return ParsedFile({}, {}, f"Missing columns: {missing}")
    rows_by_n = {}
    for rownum, row in enumerate(reader, start=2):
        if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue  # blank line
        raw_n = row["n"] or ""
        try:
            n = int(raw_n)
        except ValueError:
            return ParsedFile({}, {}, f"Row {rownum}: invalid n value: {raw_n!r}")
        if not 1 <= n <= MAX_N:
            return ParsedFile({}, {}, f"Row {rownum}: n={n} out of range [1, {MAX_N}]")
        rows_by_n.setdefault(n, []).append(row)
    puzzles, issues = {}, {}
    for n in sorted(rows_by_n):
        rows = rows_by_n[n]
        if len(rows) != n:
            issues[n] = f"n={n}: expected {n} rows, got {len(rows)}"
            continue
        try:
            ids = [int(r["square_id"]) for r in rows]
        except ValueError:
            bad = next(r["square_id"] for r in rows if not _is_int(r["square_id"]))
            issues[n] = f"n={n}: invalid square_id: {bad!r}"
            continue
        if set(ids) != set(range(n)):
            issues[n] = f"n={n}: square_ids should be 0..{n - 1}, got {sorted(set(ids))}"
            continue
        try:
            by_id = {i: build_square(n, i, r["x"] or "", r["y"] or "", r["angle"] or "")
                     for i, r in zip(ids, rows)}
        except ValueError as e:
            issues[n] = str(e)
            continue
        puzzles[n] = [by_id[i] for i in range(n)]
    return ParsedFile(puzzles, issues, None)


def _is_int(s):
    try:
        int(s)
        return True
    except (TypeError, ValueError):
        return False


def parse_csv_file(path: Path) -> ParsedFile:
    return parse_csv_text(Path(path).read_text(encoding="utf-8-sig"))


def csv_text(puzzles: dict) -> str:
    lines = ["id,n,square_id,x,y,angle"]
    i = 0
    for n in sorted(puzzles):
        for sid, sq in enumerate(puzzles[n]):
            lines.append(f"{i},{n},{sid},{sq.x_str},{sq.y_str},{sq.a_str}")
            i += 1
    return "\n".join(lines) + "\n"


def atomic_write_text(path: Path, text: str) -> None:
    """UTF-8 write via <name>.tmp + os.replace; the tmp file is removed if anything fails."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8", newline="")
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def write_csv(path: Path, puzzles: dict) -> None:
    atomic_write_text(path, csv_text(puzzles))
