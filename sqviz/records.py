"""Per-author record store (best/n{n:04d}/{slug}.csv + .json) and the submission builder.

Each person only ever writes their own files, so Git merges never conflict.
"""
import hashlib
import json
import re
import sys
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from . import certify
from .geometry import grid_squares
from .packing_io import atomic_write_text, csv_text, parse_csv_file, parse_csv_text, write_csv
from .verify import Verdict, grid_L, grid_score, verify_layout

BAD_AUTHOR = "author name has no usable characters for a file name; set a name with letters or digits"
NO_AUTHOR = "no author set"
EPS = 1e-12  # L tolerance for "better than"
MAX_N = 1000
VERIFY_VERSION = "1"  # part of the verify-cache key: bump when the verdict logic changes
CHANGED = "record changed since verification"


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
        self._cache_error = None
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

    def flush_cache(self) -> None:
        """Write the verify cache if it changed. Called once per refresh() and per watcher poll,
        never per save. A write failure is logged (once per distinct error), never raised."""
        with self._lock:
            if self.cache_path is None or not self._cache_dirty:
                return
            try:
                atomic_write_text(self.cache_path, json.dumps(self._cache))
            except OSError as e:
                if str(e) != self._cache_error:
                    self._cache_error = str(e)
                    print(f"cannot write verify cache {self.cache_path}: {e}", file=sys.stderr)
                return
            self._cache_dirty = False
            self._cache_error = None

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
            # only best/nNNNN/ (the folder name load() and try_save() use), n in 1..MAX_N
            if not (folder.is_dir() and re.fullmatch(r"n\d{4}", folder.name)
                    and 1 <= int(folder.name[1:]) <= MAX_N):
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
                self.flush_cache()
                return False
            entries = {}
            for path, sig in found.items():
                old = self._entries.get(path)
                entries[path] = old if old and old[0] == sig else (sig, self._build_record(path))
            self._entries = entries
            self._signature = signature
            self.flush_cache()
            return True

    def _update_entry(self, csv_path: Path) -> None:
        """Rebuild one entry after our own write (no full rescan) and keep the scan signature
        in step, so the next refresh() only reports changes made by others."""
        sig = (self._stat(csv_path), self._stat(csv_path.with_suffix(".json")))
        self._entries[csv_path] = (sig, self._build_record(csv_path))
        self._signature = frozenset((str(p), s) for p, (s, _) in self._entries.items())

    def _cache_key(self, data: bytes) -> str:
        mode = "mp" if self.use_mpmath else "float"
        return f"{hashlib.sha256(data).hexdigest()}:{mode}:v{VERIFY_VERSION}"

    def _remember(self, data: bytes, v: Verdict) -> dict:
        fields = {"ok": v.ok, "L": v.L, "score": v.score, "certified": v.certified,
                  "reason": v.reason}
        self._cache[self._cache_key(data)] = fields
        self._cache_dirty = True
        return fields

    def _verdict_fields(self, n: int, data: bytes, squares: list) -> dict:
        """Verdict for the layout parsed from exactly `data` (cached by its sha256)."""
        hit = self._cache.get(self._cache_key(data))
        if isinstance(hit, dict) and {"ok", "L", "score", "certified", "reason"} <= hit.keys():
            return hit
        return self._remember(data, verify_layout(n, squares, use_mpmath=self.use_mpmath))

    def read_verified(self, n: int, csv_path: Path) -> tuple:
        """Read csv_path ONCE -> (squares, verdict fields, None), or (None, None, problem).

        Hash, parse and verdict all come from the same bytes, so a cached verdict can never be
        bound to different content."""
        try:
            data = csv_path.read_bytes()
            parsed = parse_csv_text(data.decode("utf-8-sig"))
        except (OSError, ValueError) as e:   # ValueError includes UnicodeDecodeError
            return None, None, f"cannot read file: {e}"
        problem = parsed.file_error or parsed.issues.get(n)
        if not problem and set(parsed.puzzles) != {n}:
            problem = f"file for n={n} contains puzzles {sorted(parsed.puzzles)}"
        if problem:
            return None, None, problem
        squares = parsed.puzzles[n]
        return squares, self._verdict_fields(n, data, squares), None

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

        _, f, problem = self.read_verified(n, csv_path)
        if problem:
            return invalid(problem)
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
            csv_path, json_path = folder / f"{slug}.csv", folder / f"{slug}.json"
            text = csv_text({n: squares})
            # these exact bytes carry `verdict`: seed the cache so the entry below is built
            # from the file on disk without verifying the layout a second time
            self._remember(text.encode("utf-8"), verdict)
            atomic_write_text(csv_path, text)
            meta = {
                "n": n, "L": verdict.L, "score": verdict.score, "author": author.strip(),
                "source": source,
                "saved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "certified": verdict.certified, "mpmath_version": certify.MPMATH_VERSION,
            }
            atomic_write_text(json_path, json.dumps(meta, indent=2))
            self._update_entry(csv_path)   # cache is flushed by the next refresh() / poll
            return SaveResult(True, "saved", verdict)


@dataclass
class SubmissionReport:
    path: str
    total_score: float
    used_records: int
    fallback: dict   # n -> reason the grid was used: "no record", "record not better than grid",
                     #      or "record changed since verification: <reason>"


def build_submission(store: RecordStore, out_path: Path) -> SubmissionReport:
    """Team best per n if it beats the grid, else the grid. Each used record file is read once
    and verified for exactly those bytes, so only verified layouts are ever written."""
    puzzles, fallback, used, total = {}, {}, 0, 0.0
    with store._lock:
        store.refresh()
        for n in range(1, MAX_N + 1):
            rec, squares = store.team_best(n), None
            if rec is None:
                fallback[n] = "no record"
            elif not rec.L < grid_L(n) - EPS:
                fallback[n] = "record not better than grid"
            else:
                path = store.best_dir / f"n{n:04d}" / f"{rec.slug}.csv"
                squares, f, problem = store.read_verified(n, path)
                if problem or not f["ok"]:
                    squares, fallback[n] = None, f"{CHANGED}: {problem or f['reason']}"
                elif not f["L"] < grid_L(n) - EPS:
                    squares, fallback[n] = None, "record not better than grid"
            if squares is None:
                puzzles[n] = grid_squares(n)
                total += grid_score(n)
            else:
                puzzles[n] = squares
                total += f["score"]
                used += 1
        store.flush_cache()
    write_csv(out_path, puzzles)
    return SubmissionReport(str(out_path), total, used, fallback)
