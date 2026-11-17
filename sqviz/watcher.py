"""Poll results/ for Kaggle-format CSVs and save any n that beats the team best.

A file is processed only once its (mtime_ns, size) is unchanged between two
consecutive polls, so half-written files are never ingested.
"""
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .geometry import side_length
from .packing_io import ParsedFile, parse_csv_file
from .records import BAD_AUTHOR, NO_AUTHOR, RecordStore

EPS = 1e-12  # L tolerance for "better than"


@dataclass
class FileInfo:
    name: str
    mtime: float                  # st_mtime, seconds
    ns: list
    issues: dict                  # n -> validation failure text
    file_error: Optional[str]
    ingest: dict = field(default_factory=dict)   # n -> "saved" | rejection reason (attempted n only)

    def to_json(self) -> dict:
        """JSON-safe: the int keys of `issues` and `ingest` become strings."""
        return {"name": self.name, "mtime": self.mtime, "ns": list(self.ns),
                "issues": {str(n): s for n, s in self.issues.items()},
                "file_error": self.file_error,
                "ingest": {str(n): s for n, s in self.ingest.items()}}


class ResultsWatcher:
    def __init__(self, results_dir: Path, store: RecordStore, author: Callable[[], str]):
        self.dir = Path(results_dir)
        self.store = store
        self.author = author
        self._lock = threading.RLock()
        self._seen = {}        # name -> (mtime_ns, size) at previous poll
        self._stat = {}        # name -> stat at which it was last processed
        self._parsed = {}      # name -> ParsedFile
        self._info = {}        # name -> FileInfo

    def _ingest(self, name: str, parsed: ParsedFile) -> tuple:
        """Try to save every n that beats its baseline; returns (ingest dict, any_saved)."""
        ingest, saved_any = {}, False
        for n, sqs in parsed.puzzles.items():
            if side_length(sqs) >= self.store.baseline(n) - EPS:
                continue
            res = self.store.try_save(n, sqs, self.author(), f"results/{name}")
            ingest[n] = "saved" if res.saved else res.reason
            saved_any = saved_any or res.saved
        return ingest, saved_any

    def _process(self, name: str, st) -> bool:
        try:
            parsed = parse_csv_file(self.dir / name)
        except ValueError as e:   # e.g. UnicodeDecodeError: list the file, don't retry until it changes
            parsed = ParsedFile({}, {}, f"cannot read file: {e}")
        ingest, saved = self._ingest(name, parsed)
        self._parsed[name] = parsed
        self._stat[name] = (st.st_mtime_ns, st.st_size)
        self._info[name] = FileInfo(name, st.st_mtime, sorted(parsed.puzzles),
                                    dict(parsed.issues), parsed.file_error, ingest)
        return saved

    def poll(self) -> bool:
        with self._lock:
            changed = self.store.refresh()
            current = {}
            for p in self.dir.glob("*.csv"):
                try:
                    if p.is_file():
                        current[p.name] = p.stat()
                except OSError:
                    continue
            for name in list(self._seen):
                if name not in current:
                    for d in (self._seen, self._stat, self._parsed, self._info):
                        d.pop(name, None)
                    changed = True
            for name, st in current.items():
                cur = (st.st_mtime_ns, st.st_size)
                stable = self._seen.get(name) == cur
                self._seen[name] = cur
                if stable and self._stat.get(name) != cur:
                    try:
                        self._process(name, st)
                    except OSError:
                        continue   # vanished or locked mid-read; retry next poll
                    changed = True
            self.store.flush_cache()   # saves during this poll only marked the cache dirty
            return changed

    def files(self) -> list:
        with self._lock:
            return sorted(self._info.values(), key=lambda f: f.mtime, reverse=True)

    def parsed(self, name: str) -> ParsedFile:
        with self._lock:
            return self._parsed[name]   # KeyError for unknown names

    def pending_without_author(self) -> int:
        """Improvements found but not saved because no usable author name is set."""
        with self._lock:
            return sum(1 for info in self._info.values() for reason in info.ingest.values()
                       if reason in (NO_AUTHOR, BAD_AUTHOR))

    def reingest_all(self) -> None:
        with self._lock:
            for name, parsed in self._parsed.items():
                info = self._info[name]
                info.ingest, _ = self._ingest(name, parsed)
