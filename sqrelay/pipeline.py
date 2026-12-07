"""The relay workflow, end to end.

    A  structure   sweep lattice pools over (side L, angle, offset) and random multi-lattice
                   members; an IP picks the squares; a translation LP compacts each layout
    B  closure     delete one square (n+1 -> n) and strip extension (n -> n + 2 floor(L) + 1)
    C  polish      rotation squeeze alternated with energy compression
    D  relay       time slices per n: kicks on the incumbent, hops on the seeds at a side just
                   below the incumbent, loose kicks; results feed the book, and through deletion
                   the next slice of n - 1

The Book keeps, per n, the best feasible layout and a few seeds of distinct structure. Seeds may
be worse than the grid: a non-grid layout slightly above the grid side is what the relay needs to
leave the grid.

Nothing in the workflow uses known record values. Phases A-C are deterministic for a given
configuration; phase D is time-sliced and therefore depends on machine speed.
"""
import json
import math
import time
from dataclasses import asdict, dataclass, field
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from . import geom, moves, search, store, structure
from .lp import squeeze, translate_squeeze

DEG = math.pi / 180


@dataclass
class Config:
    n_max: int = 100
    minutes: float = 30.0                 # total wall-clock budget
    workers: int = 4
    seed: int = 0
    # --- phase A: single-lattice sweep
    angles_deg: tuple = (45.0, 40.0, 35.0, 30.0, 25.0, 20.0, 15.0, 10.0, 5.0)
    offsets_45: int = 8                   # offset grid per axis for the 45-degree lattice
    offsets: int = 6                      # ... for the other angles
    L_step_45: float = 0.02
    L_step: float = 0.03
    L_from: float = 0.40                  # sweep L in [k - 1 + L_from, k)
    keep_L: int = 6                       # distinct sides kept per count
    keep_per_L: int = 3                   # offsets kept per side
    # --- phase A: random multi-lattice members
    members_per_k: int = 24
    member_L_step: float = 0.03
    member_L_above: float = 0.09          # members are also solved up to k + this (seeds above the grid)
    # --- book
    seeds_per_n: int = 6
    seed_above_grid: float = 0.12
    # --- phases B-D
    closure_rounds: int = 2
    slice_seconds: float = 120.0
    polish_seconds: float = 20.0
    relay: bool = True


# ----------------------------------------------------------------------------- the book

class Book:
    """Best layout and structurally distinct seeds per n."""

    def __init__(self, n_max, seeds_per_n=6, seed_above_grid=0.12):
        self.n_max, self.cap, self.above = n_max, seeds_per_n, seed_above_grid
        self.best = {}        # n -> (L, P, tag)       only layouts that beat the grid
        self.seeds = {}       # n -> list of (L, P, tag, signature)

    def side(self, n):
        return self.best[n][0] if n in self.best else float(geom.grid_side(n))

    def layout(self, n):
        return self.best[n][1] if n in self.best else geom.grid(n)

    def offer(self, P, tag):
        """Record a feasible layout. Returns True if it is a new best for its n."""
        if P is None or len(P) < 1 or len(P) > self.n_max or not search.feasible(P):
            return False
        P = geom.normalize(P)
        n, L = len(P), geom.side_length(P)
        k = geom.grid_side(n)
        sig = geom.signature(P)
        if L < k + self.above and (L < k - 1e-9 or sig[0] > 0):
            lst = self.seeds.setdefault(n, [])
            same = [i for i, s in enumerate(lst) if s[3] == sig]
            if not same:
                lst.append((L, P, tag, sig))
            elif L < lst[same[0]][0] - 1e-10:
                lst[same[0]] = (L, P, tag, sig)
            lst.sort(key=lambda s: s[0])
            del lst[self.cap:]
        if L < self.side(n) - 1e-10 and L < k - 1e-9:
            self.best[n] = (L, P, tag)
            return True
        return False

    def total(self):
        return sum(store.score(n, self.side(n)) for n in range(1, self.n_max + 1))


# ----------------------------------------------------------------------------- worker tasks

def _compact(P):
    Q, L = translate_squeeze(P)
    return Q if Q is not None else None


def task_sweep(args):
    """Phase A, one (k, angle): sweep offsets and sides, keep the best layouts per count, compact."""
    k, tdeg, cfg = args
    th = tdeg * DEG
    is45 = abs(tdeg - 45.0) < 1e-9
    no = cfg.offsets_45 if is45 else cfg.offsets
    Ls = np.arange(k - 1 + cfg.L_from, k - 1e-9, cfg.L_step_45 if is45 else cfg.L_step)
    found = {}                                        # count -> list of (L, a, b)
    for a in np.arange(no) / no:
        for b in np.arange(no) / no:
            for L in Ls:
                P, _, nt = structure.lattice_fill(float(L), th, float(a), float(b))
                if nt and L < geom.grid_side(len(P)) - 1e-9:
                    found.setdefault(len(P), []).append((float(L), float(a), float(b)))
    out = []
    for N, lst in found.items():
        lst.sort()
        count = {}
        for L, a, b in lst:
            key = round(L, 6)
            if len(count) >= cfg.keep_L and key not in count:
                break
            if count.get(key, 0) < cfg.keep_per_L:
                count[key] = count.get(key, 0) + 1
                P, _, _ = structure.lattice_fill(L, th, a, b)
                Q = _compact(P)
                if Q is not None:
                    out.append((Q, f"lattice(t={tdeg:g},a={a:.3f},b={b:.3f},L={L:.3f})"))
    return out


def task_members(args):
    """Phase A, random multi-lattice members for one k; half of them with the line limit."""
    k, cfg = args
    Ls = np.arange(k - 0.6, k + cfg.member_L_above + 1e-9, cfg.member_L_step)
    out = []
    for j in range(cfg.members_per_k):
        kind = ("double", "band", "block")[j % 3]
        line_r = 2 if (j // 3) % 2 else 0
        best = {}                                     # count -> (L, layout)
        for L in Ls:
            m = structure.random_member(np.random.default_rng([cfg.seed, k, j]), kind, float(L))
            P, _, nt, _ = structure.member_fill(float(L), m, line_r=line_r, time_limit=3.0)
            if nt and len(P) > (k - 1) ** 2 and len(P) not in best:
                best[len(P)] = (float(L), P)          # sides ascend: first hit is the smallest
        for N, (L, P) in best.items():
            Q = _compact(P)
            if Q is not None:
                out.append((Q, f"{kind}(k={k},j={j},line_r={line_r},L={L:.3f})"))
    return out


def task_closure(args):
    """Phase B for one n: delete one square from each parent (layouts for n + 1), and
    strip-extend the layout for n. Returns compacted layouts."""
    n, parents, own, seed = args
    rng = np.random.default_rng([seed, n])
    out = []
    for P, tag in parents:
        for i, Q in moves.deletions(P, rng, n_slack=3, n_tilted=6, n_random=1):
            Q = _compact(Q)
            if Q is not None:
                out.append((Q, f"del({tag})"))
    if own is not None:
        Q = _compact(moves.extend_strip(own[0]))
        if Q is not None:
            out.append((Q, f"ext({own[1]})"))
    return out


def task_polish(args):
    """Phase C for one n: polish the best layout (first entry when first_is_best),
    rotation-squeeze the seeds."""
    n, layouts, seconds, first_is_best = args
    out = []
    for i, (P, tag) in enumerate(layouts):
        if i == 0 and first_is_best:
            Q, _ = search.polish(P, sq_time=seconds, nlp_time=seconds / 2)
        else:
            Q = squeeze(P, rotate=True, time_limit=seconds / 2)
        if Q is not None and search.feasible(Q):
            out.append((Q, f"polish({tag})"))
    return out


def task_relay(args):
    n, P, seeds, seconds, seed = args
    return search.relay_slice(n, P, seeds, seconds, seed)


# ----------------------------------------------------------------------------- driver

class Run:
    def __init__(self, cfg: Config, out_dir, warm=None):
        self.cfg = cfg
        warm_layouts = store.read_layouts(warm) if warm else {}   # fail before anything is written
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.book = Book(cfg.n_max, cfg.seeds_per_n, cfg.seed_above_grid)
        self.t0 = time.perf_counter()
        self.deadline = self.t0 + 60 * cfg.minutes
        self.phases = []
        self._log = open(self.out / "log.jsonl", "a", encoding="utf-8")
        self.log(event="start", config=asdict(cfg))
        if warm:
            for n, P in warm_layouts.items():
                if n <= cfg.n_max:
                    self.book.offer(P, f"warm:{Path(warm).name}")
            self.log(event="warm", file=str(warm), total=self.book.total())

    def log(self, **rec):
        rec = {"t": round(time.perf_counter() - self.t0, 1), **rec}
        self._log.write(json.dumps(rec, default=str) + "\n")
        self._log.flush()
        if rec.get("event") in ("start", "phase", "improve", "done", "warm"):
            print(json.dumps({k: v for k, v in rec.items() if k != "config"}, default=str), flush=True)

    def absorb(self, results, phase):
        new = 0
        for Q, tag in results:
            if self.book.offer(Q, tag):
                new += 1
        return new

    def phase_done(self, name, t_start):
        rec = {"phase": name, "seconds": round(time.perf_counter() - t_start, 1),
               "total": self.book.total(), "n_below_grid": len(self.book.best)}
        self.phases.append(rec)
        self.log(event="phase", **rec)
        self.write()

    # ------------------------------------------------------------------ phases
    def structure(self, pool):
        t = time.perf_counter()
        K = geom.grid_side(self.cfg.n_max)
        tasks = [(k, a, self.cfg) for k in range(K, 2, -1) for a in self.cfg.angles_deg]
        for res in pool.imap(task_sweep, tasks):
            self.absorb(res, "sweep")
        self.phase_done("A1 lattice sweep", t)
        if self.cfg.members_per_k:
            t = time.perf_counter()
            for res in pool.imap(task_members, [(k, self.cfg) for k in range(K, 2, -1)]):
                self.absorb(res, "members")
            self.phase_done("A2 multi-lattice members", t)

    def closure(self, pool, rounds=None):
        t = time.perf_counter()
        for r in range(rounds or self.cfg.closure_rounds):
            tasks = []
            for n in range(2, self.cfg.n_max + 1):
                parents = [(P, tag) for _, P, tag, _ in self.book.seeds.get(n + 1, [])[:2]
                           if len(P) == n + 1] if n < self.cfg.n_max else []
                own = (self.book.best[n][1], self.book.best[n][2]) if n in self.book.best else None
                if parents or own:
                    tasks.append((n, parents, own, self.cfg.seed + r))
            new = sum(self.absorb(res, "closure") for res in pool.imap(task_closure, tasks))
            if new == 0:
                break
        self.phase_done("B closure", t)

    def polish(self, pool):
        t = time.perf_counter()
        tasks = []
        for n, seeds in self.book.seeds.items():
            lay = ([(self.book.best[n][1], self.book.best[n][2])] if n in self.book.best else [])
            lay += [(P, tag) for L, P, tag, _ in seeds if n not in self.book.best or L > self.book.best[n][0] + 1e-9]
            if lay:                                    # grid-held n: only its seeds are squeezed
                tasks.append((n, lay[:3], self.cfg.polish_seconds, n in self.book.best))
        for res in pool.imap(task_polish, tasks):
            self.absorb(res, "polish")
        self.phase_done("C polish", t)

    def targets(self):
        """Relay targets: every n that beats the grid, plus the frontier of each block
        ((k-1)^2, k^2): the smallest n still on the grid. After closure all larger n of the
        block are on the grid too, so the frontier is where the next gain must come from."""
        out = []
        for k in range(3, geom.grid_side(self.cfg.n_max) + 1):
            block = [n for n in range((k - 1) ** 2 + 1, min(k * k, self.cfg.n_max + 1))]
            below = [n for n in block if n in self.book.best]
            out += below
            on_grid = [n for n in block if n not in self.book.best]
            if on_grid:
                out.append(min(on_grid))
        return out

    def relay_seeds(self, n, rng):
        seeds = [(tag, P) for L, P, tag, _ in self.book.seeds.get(n, [])]
        if n + 1 <= self.cfg.n_max and n + 1 in self.book.best:
            _, P1, tag1 = self.book.best[n + 1]
            seeds += [(f"del{i}({tag1})", Q) for i, Q in moves.deletions(P1, rng, 2, 4, 1)]
        if not seeds and n >= 2:                       # grid-held with nothing else: n - 1 plus one square
            Pm = self.book.layout(n - 1)
            seeds = [(f"insert{r}", moves.insert_far(Pm, self.book.side(n), rng)) for r in range(4)]
        return seeds

    def relay(self, pool):
        t = time.perf_counter()
        cfg = self.cfg
        rng = np.random.default_rng(cfg.seed + 77)
        spent, fails, running, k = {}, {}, {}, 0
        last_write = time.perf_counter()
        while True:
            for n, ar in list(running.items()):
                if ar.ready():
                    del running[n]
                    try:
                        r = ar.get()
                    except Exception as ex:           # a failed slice must not stop the run
                        self.log(event="slice_error", n=n, error=repr(ex))
                        fails[n] = fails.get(n, 0) + 1
                        continue
                    spent[n] = spent.get(n, 0.0) + cfg.slice_seconds
                    before = self.book.side(n)
                    if self.book.offer(r["P"], f"relay:{r['how']}") and r["L"] < before - 1e-7:
                        fails[n] = 0                  # a real gain; smaller ones still enter the book
                        self.log(event="improve", n=n, L_before=r["L0"], L=r["L"], how=r["how"],
                                 total=self.book.total())
                    else:
                        fails[n] = fails.get(n, 0) + 1
            now = time.perf_counter()
            if now > self.deadline - 15:
                if not running:
                    break
                time.sleep(1.0)
                continue
            if len(running) < cfg.workers:
                cand = []
                for n in self.targets():
                    if n in running:
                        continue
                    s = store.score(n, self.book.side(n))
                    cand.append((s * 0.5 ** fails.get(n, 0) / (1.0 + spent.get(n, 0.0) / cfg.slice_seconds), n))
                cand.sort(reverse=True)
                for _, n in cand[: cfg.workers - len(running)]:
                    sec = min(cfg.slice_seconds, self.deadline - time.perf_counter() - 10)
                    if sec < 20:
                        break
                    k += 1
                    args = (n, self.book.layout(n), self.relay_seeds(n, rng), sec, 31000 + 100 * k + n + cfg.seed)
                    running[n] = pool.apply_async(task_relay, (args,))
            if time.perf_counter() - last_write > 120:
                self.write()
                last_write = time.perf_counter()
            time.sleep(0.5)
        self.phase_done("D relay", t)

    # ------------------------------------------------------------------ output
    def write(self, final=False):
        """Certify the best layouts and write layouts/, submission.csv and summary.json."""
        rows, layouts = [], {}
        for n in range(1, self.cfg.n_max + 1):
            k = geom.grid_side(n)
            P, tag, L = geom.grid(n), "grid", float(k)
            if n in self.book.best:
                Q, v = store.certify(n, self.book.best[n][1])
                if Q is not None and v.L < k - 1e-9:
                    P, tag, L = Q, self.book.best[n][2], v.L
                elif final:
                    self.log(event="certify_failed", n=n, reason=None if v is None else v.reason)
            layouts[n] = P
            rows.append({"n": n, "L": L, "grid_L": k, "score": store.score(n, L), "source": tag})
        store.write_layouts(self.out / "submission.csv", layouts)
        summary = {"config": asdict(self.cfg), "elapsed_seconds": round(time.perf_counter() - self.t0, 1),
                   "total_score": sum(r["score"] for r in rows),
                   "grid_score": sum(store.score(n, geom.grid_side(n)) for n in range(1, self.cfg.n_max + 1)),
                   "n_below_grid": sum(r["L"] < r["grid_L"] - 1e-9 for r in rows),
                   "phases": self.phases, "per_n": rows}
        (self.out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
        if final:
            seeds = {}
            for n, lst in self.book.seeds.items():
                for j, (L, P, tag, _) in enumerate(lst):
                    seeds[f"n{n:04d}_{j}"] = {"n": n, "L": L, "source": tag}
                    store.write_layouts(self.out / "seeds" / f"n{n:04d}_{j}.csv", {n: P})
            (self.out / "seeds.json").write_text(json.dumps(seeds, indent=1), encoding="utf-8")
        return summary

    def go(self):
        cfg = self.cfg
        with get_context("spawn").Pool(cfg.workers) as pool:
            self.structure(pool)
            self.closure(pool)
            self.polish(pool)
            self.closure(pool, rounds=1)
            left = self.deadline - time.perf_counter()
            if cfg.relay and left > 60:
                self.relay(pool)
                self.closure(pool, rounds=1)
            elif cfg.relay:                           # say so: a short budget must not look like a full run
                self.log(event="relay_skipped", seconds_left=round(left, 1),
                         reason="less than 60 s of the budget left after phases A-C")
                print(f"relay skipped: {left:.0f} s of the budget left after phases A-C", flush=True)
        summary = self.write(final=True)
        self.log(event="done", total=summary["total_score"], n_below_grid=summary["n_below_grid"],
                 elapsed=summary["elapsed_seconds"])
        self._log.close()
        return summary


def run(out_dir, warm=None, **overrides):
    """Run the workflow. Keyword arguments override Config fields. Returns the summary dict."""
    return Run(Config(**overrides), out_dir, warm=warm).go()
