"""Per-author record store (best/n{n:04d}/{slug}.csv + .json) and the submission builder.

Each person only ever writes their own files, so Git merges never conflict.
"""
import hashlib
import json
import os
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from . import certify
from .geometry import grid_squares
from .packing_io import parse_csv_file, write_csv
from .verify import Verdict, grid_L, grid_score, verify_layout

BAD_AUTHOR = "author name has no usable characters for a file name; set a name with letters or digits"
NO_AUTHOR = "no author set"
EPS = 1e-12  # L tolerance for "better than"
MAX_N = 1000


def slugify(name: str) -> str:
    """Lowercase ASCII file-name slug; runs of other characters become one dash."""
    s = re.sub(r"[^a-z0-9_-]+", "-", name.strip().lower()).strip("-")
    if not s:
        raise ValueError(BAD_AUTHOR)
    return s


@dataclass
class AuthorRecord:
    n: int
    slug: str
    author: str
    L: float
    score: float
    source: str
    saved_at: str
    certified: bool
    valid: bool
    reason: str

    def to_json(self) -> dict:
        return dict(self.__dict__)


@dataclass
class SaveResult:
    saved: bool
    reason: str
    verdict: Optional[Verdict] = None

    def to_json(self) -> dict:
        return {"saved": self.saved, "reason": self.reason,
                "verdict": self.verdict.to_json() if self.verdict else None}


class RecordStore:
    def __init__(self, best_dir: Path, cache_path: Optional[Path] = None,
                 use_mpmath: Optional[bool] = None):
        self.best_dir = Path(best_dir)
        self.cache_path = Path(cache_path) if cache_path else None
        self.use_mpmath = certify.HAVE_MPMATH if use_mpmath is None else use_mpmath
        self._lock = threading.RLock()
        self._cache = self._load_cache()
        self._cache_dirty = False
        self._entries = {}       # csv path -> (signature, AuthorRecord)
        self._signature = None   # frozenset of (path, (csv sig, json sig))
        self.refresh()

    # ---- cache -------------------------------------------------------
    def _load_cache(self) -> dict:
        if self.cache_path is None:
            return {}
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_cache(self) -> None:
        if self.cache_path is None or not self._cache_dirty:
            return
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._cache), encoding="utf-8")
        os.replace(tmp, self.cache_path)
        self._cache_dirty = False

    # ---- scanning ----------------------------------------------------
    @staticmethod
    def _stat(p: Path):
        try:
            st = p.stat()
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def _scan(self) -> dict:
        """csv path -> (csv sig, json sig) for every best/n*/*.csv."""
        found = {}
        if not self.best_dir.is_dir():
            return found
        for folder in sorted(self.best_dir.glob("n*")):
            if not (folder.is_dir() and re.fullmatch(r"n\d+", folder.name)):
                continue
            for csv_path in sorted(folder.glob("*.csv")):
                found[csv_path] = (self._stat(csv_path), self._stat(csv_path.with_suffix(".json")))
        return found

    def refresh(self) -> bool:
        """Rescan the directory; re-verify only new or changed files. True if anything changed."""
        with self._lock:
            found = self._scan()
            signature = frozenset((str(p), s) for p, s in found.items())
            if signature == self._signature:
                return False
            entries = {}
            for path, sig in found.items():
                old = self._entries.get(path)
                entries[path] = old if old and old[0] == sig else (sig, self._build_record(path))
            self._entries = entries
            self._signature = signature
            self._save_cache()
            return True

    def _verdict_fields(self, n: int, data: bytes, squares: list) -> dict:
        key = hashlib.sha256(data).hexdigest() + ":" + ("mp" if self.use_mpmath else "float")
        hit = self._cache.get(key)
        if isinstance(hit, dict) and {"ok", "L", "score", "certified", "reason"} <= hit.keys():
            return hit
        v = verify_layout(n, squares, use_mpmath=self.use_mpmath)
        fields = {"ok": v.ok, "L": v.L, "score": v.score, "certified": v.certified,
                  "reason": v.reason}
        self._cache[key] = fields
        self._cache_dirty = True
        return fields

    def _build_record(self, csv_path: Path) -> AuthorRecord:
        n = int(csv_path.parent.name[1:])
        slug = csv_path.stem
        meta = {}
        try:
            meta = json.loads(csv_path.with_suffix(".json").read_text(encoding="utf-8"))
            if not isinstance(meta, dict):
                meta = {}
        except (OSError, ValueError):
            pass
        author = str(meta.get("author", slug))
        source = str(meta.get("source", "?"))
        saved_at = str(meta.get("saved_at", ""))

        def invalid(reason, L=0.0):
            return AuthorRecord(n, slug, author, L, grid_score(n), source, saved_at,
                                False, False, reason)

        try:
            data = csv_path.read_bytes()
            parsed = parse_csv_file(csv_path)
        except (OSError, ValueError) as e:
            return invalid(f"cannot read file: {e}")
        if parsed.file_error:
            return invalid(parsed.file_error)
        if n in parsed.issues:
            return invalid(parsed.issues[n])
        if set(parsed.puzzles) != {n}:
            return invalid(f"file for n={n} contains puzzles {sorted(parsed.puzzles)}")
        f = self._verdict_fields(n, data, parsed.puzzles[n])
        if not f["ok"]:
            return invalid(f["reason"], f["L"])
        return AuthorRecord(n, slug, author, f["L"], f["score"], source, saved_at,
                            bool(f["certified"]), True, "")

    # ---- queries -----------------------------------------------------
    def _records_unlocked(self, n: int) -> list:
        return sorted((r for _, r in self._entries.values() if r.n == n), key=lambda r: r.slug)

    def all_ns(self) -> list:
        with self._lock:
            return sorted({r.n for _, r in self._entries.values()})

    def records(self, n: int) -> list:
        with self._lock:
            return self._records_unlocked(n)

    def team_best(self, n: int) -> Optional[AuthorRecord]:
        with self._lock:
            valid = [r for r in self._records_unlocked(n) if r.valid]
            # min L, then earliest saved_at, then slug
            return min(valid, key=lambda r: (r.L, r.saved_at, r.slug), default=None)

    def baseline(self, n: int) -> float:
        """Best known side length: min(grid, team best)."""
        with self._lock:
            best = self.team_best(n)
            return float(min(grid_L(n), best.L)) if best else float(grid_L(n))

    def load(self, n: int, slug: Optional[str] = None) -> list:
        with self._lock:
            if slug is None:
                rec = self.team_best(n)
                if rec is None:
                    raise KeyError(f"no valid record for n={n}")
                slug = rec.slug
            path = self.best_dir / f"n{n:04d}" / f"{slug}.csv"
            if path not in self._entries:
                raise KeyError(f"no record file for n={n}, author {slug!r}")
            parsed = parse_csv_file(path)
            if n not in parsed.puzzles:
                raise KeyError(f"record for n={n}, author {slug!r} is not loadable")
            return parsed.puzzles[n]

    # ---- saving ------------------------------------------------------
    def try_save(self, n: int, squares: list, author: str, source: str) -> SaveResult:
        with self._lock:
            if not author or not author.strip():
                return SaveResult(False, NO_AUTHOR)
            try:
                slug = slugify(author)
            except ValueError:
                return SaveResult(False, BAD_AUTHOR)
            verdict = verify_layout(n, squares, use_mpmath=self.use_mpmath)
            if not verdict.ok:
                return SaveResult(False, verdict.reason, verdict)
            base = self.baseline(n)
            if verdict.L >= base - EPS:
                return SaveResult(False, f"not better than current best L={base:.10f}", verdict)
            folder = self.best_dir / f"n{n:04d}"
            write_csv(folder / f"{slug}.csv", {n: squares})
            meta = {
                "n": n, "L": verdict.L, "score": verdict.score, "author": author.strip(),
                "source": source,
                "saved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "certified": verdict.certified, "mpmath_version": certify.MPMATH_VERSION,
            }
            json_path = folder / f"{slug}.json"
            tmp = json_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(meta, indent=2), encoding="utf-8")
            os.replace(tmp, json_path)
            self.refresh()
            return SaveResult(True, "saved", verdict)


@dataclass
class SubmissionReport:
    path: str
    total_score: float
    used_records: int
    fallback: dict   # n -> reason the grid was used ("no record" / "record not better than grid")


def build_submission(store: RecordStore, out_path: Path) -> SubmissionReport:
    puzzles, fallback, used, total = {}, {}, 0, 0.0
    for n in range(1, MAX_N + 1):
        rec = store.team_best(n)
        if rec is not None and rec.L < grid_L(n) - EPS:
            puzzles[n] = store.load(n, rec.slug)
            total += rec.score
            used += 1
        else:
            puzzles[n] = grid_squares(n)
            total += grid_score(n)
            fallback[n] = "no record" if rec is None else "record not better than grid"
    write_csv(out_path, puzzles)
    return SubmissionReport(str(out_path), total, used, fallback)
