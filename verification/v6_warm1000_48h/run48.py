"""Run the repository's relay phases under a fixed wall-clock budget."""
import argparse
import faulthandler
import json
import math
import os
import time
from collections import Counter
from dataclasses import asdict, replace
from datetime import datetime, timezone
from functools import partial
from multiprocessing import TimeoutError as PoolTimeout, get_context
from pathlib import Path

import numpy as np

from sqrelay import geom, pipeline, store, structure
from sqviz.packing_io import atomic_write_text, parse_csv_file, write_csv
from sqviz.verify import verify_layout


def stamp(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds")


def report_label(seconds):
    if seconds >= 3600 and seconds % 3600 == 0:
        return f"{int(seconds // 3600):02d}h"
    return f"{int(seconds):06d}s"


def configure_worker():
    structure.lattice_fill = partial(structure.lattice_fill, time_limit=8.0)
    structure.member_fill = partial(structure.member_fill, time_limit=15.0)


def structure_budget(cfg, k):
    if k <= 9:
        return cfg
    if k <= 18:
        return replace(cfg, offsets_45=5, offsets=4, L_step_45=0.03, L_step=0.06,
                       members_per_k=12, member_L_step=0.05)
    return replace(cfg, offsets_45=4, offsets=3, L_step_45=0.05, L_step=0.08,
                   members_per_k=9, member_L_step=0.06)


class TimedRun(pipeline.Run):
    def __init__(self, cfg, out, workspace, interval):
        super().__init__(cfg, out)
        self.workspace = workspace
        self.start_epoch = time.time()
        self.end_epoch = self.start_epoch + 60 * cfg.minutes
        self.interval = interval
        self.checkpoint_every = min(900, interval)
        self.next_checkpoint = self.t0
        self.report_number = 1
        self.results = {}
        self.tested = {}
        self.baseline_score = None
        self.attempted = Counter()
        self.slices = Counter()
        self.failed_slices = Counter()
        self.errors = 0
        self.phase_label = "Warm start"
        self.work = {}
        self.last_status = 0.0
        self.total_grid = sum(store.score(n, geom.grid_side(n)) for n in range(1, cfg.n_max + 1))
        self.totals = {"total_score": self.total_grid, "n_below_grid": 0}

    def save_json(self, filename, data):
        atomic_write_text(self.out / filename, json.dumps(data, indent=1, allow_nan=False) + "\n")

    def status(self, state="running", force=False):
        now = time.perf_counter()
        if force or now >= self.last_status + 15:
            self.last_status = now
            self.save_json("status.json", {
                "pid": os.getpid(), "state": state, "phase": self.phase_label,
                "updated_at": stamp(time.time()), "started_at": stamp(self.start_epoch),
                "scheduled_end": stamp(self.end_epoch), "elapsed_seconds": round(now - self.t0, 1),
                "workers": self.cfg.workers, "progress": self.work, **self.totals,
                "relay_slices": sum(self.slices.values()), "counts_with_relay_slices": len(self.slices),
                "eligible_counts": self.cfg.n_max - math.isqrt(self.cfg.n_max), "worker_errors": self.errors,
            })

    def warm_start(self):
        sources = [
            *sorted((self.workspace / "results").glob("*.csv")),
            *sorted((self.workspace / "best").glob("n*/*.csv")),
            self.workspace / "out/large_991_1000_20261207/submission.csv",
            self.workspace / "out/large_991_1000_budget_followup/submission.csv",
        ]
        for path in sources:
            if not path.is_file():
                continue
            parsed = parse_csv_file(path)
            if parsed.file_error:
                self.log(event="warm_file_error", file=str(path), error=parsed.file_error)
                continue
            for n, squares in parsed.puzzles.items():
                if n > self.cfg.n_max or math.isqrt(n) ** 2 == n:
                    continue
                verdict = verify_layout(n, squares, use_mpmath=True)
                if not verdict.ok:
                    self.log(event="warm_rejected", file=str(path), n=n, reason=verdict.reason)
                    continue
                source = f"warm:{path.relative_to(self.workspace)}"
                previous = self.results.get(n)
                if verdict.L < (previous[0] if previous else geom.grid_side(n)) - 1e-12:
                    self.results[n] = (verdict.L, squares, source)
                self.book.offer(store.from_sqs(squares), source)
            self.status()
        write_csv(self.out / "warm_start.csv", {n: row[1] for n, row in self.results.items()})
        self.baseline_score = self.total_grid - sum(
            store.score(n, geom.grid_side(n)) - store.score(n, row[0])
            for n, row in self.results.items()
        )
        self.log(event="warm", total=self.baseline_score, n_below_grid=len(self.results))

    def checkpoint(self, state="running", baseline=False, final=False):
        for n, (side, packing, tag) in self.book.best.items():
            if self.tested.get(n) is packing:
                continue
            self.tested[n] = packing
            previous = self.results.get(n)
            old_side = previous[0] if previous else geom.grid_side(n)
            if side >= old_side - 1e-12:
                continue
            candidate, verdict = store.certify(n, packing)
            if candidate is None:
                self.log(event="certify_failed", n=n, reason=verdict.reason if verdict else "invalid candidate")
            elif verdict.L < old_side - 1e-12:
                self.results[n] = (verdict.L, store.to_sqs(candidate), tag)
                self.results_updated = True

        rows = []
        for n in range(1, self.cfg.n_max + 1):
            grid = geom.grid_side(n)
            side, _, tag = self.results.get(n, (float(grid), None, "grid"))
            rows.append({"n": n, "L": side, "grid_L": grid, "score": store.score(n, side),
                         "source": tag, "relay_slices": self.slices[n]})
        self.totals = {"total_score": sum(row["score"] for row in rows),
                       "n_below_grid": len(self.results)}
        elapsed = time.perf_counter() - self.t0
        summary = {
            "config": asdict(self.cfg), "state": state, "phase": self.phase_label,
            "updated_at": stamp(time.time()), "started_at": stamp(self.start_epoch),
            "scheduled_end": stamp(self.end_epoch), "elapsed_seconds": round(elapsed, 1),
            **self.totals, "grid_score": self.total_grid, "warm_start_score": self.baseline_score,
            "relay_slices": sum(self.slices.values()), "counts_with_relay_slices": len(self.slices),
            "eligible_counts": self.cfg.n_max - math.isqrt(self.cfg.n_max), "worker_errors": self.errors,
            "progress": self.work, "phases": self.phases, "per_n": rows,
        }
        if baseline or final or not (self.out / "submission.csv").exists() or self.results_updated:
            layouts = {
                n: self.results[n][1] if n in self.results else store.to_sqs(geom.grid(n))
                for n in range(1, self.cfg.n_max + 1)
            }
            write_csv(self.out / "submission.csv", layouts)
            self.results_updated = False
        self.save_json("summary.json", summary)
        if baseline:
            self.save_json("reports/00h.json", summary)
        if final:
            self.save_json(f"reports/{report_label(60 * self.cfg.minutes)}.json", summary)
        else:
            while self.report_number * self.interval <= elapsed:
                scheduled = self.report_number * self.interval
                if scheduled < 60 * self.cfg.minutes:
                    self.save_json(f"reports/{report_label(scheduled)}.json", summary)
                self.report_number += 1
        self.next_checkpoint = time.perf_counter() + self.checkpoint_every
        self.status(state, force=True)

    def tick(self):
        now = time.perf_counter()
        elapsed = now - self.t0
        if now >= self.next_checkpoint or self.report_number * self.interval <= elapsed:
            self.checkpoint()
        self.status()

    def bounded_phase(self, name, handler, args, seconds):
        start = time.perf_counter()
        cap = min(start + seconds, self.prepare_deadline)
        self.phase_label = name
        self.work = {"total_tasks": len(args), "finished_tasks": 0}
        self.log(event="phase_start", phase=name, tasks=len(args), budget_seconds=round(max(0, cap-start)))
        self.status(force=True)
        completed = 0
        with get_context("spawn").Pool(self.cfg.workers, initializer=configure_worker) as pool:
            iterator = pool.imap_unordered(handler, args)
            while completed < len(args) and time.perf_counter() < cap:
                try:
                    results = iterator.next(timeout=2)
                except PoolTimeout:
                    self.tick()
                    continue
                except Exception as exc:
                    self.errors += 1
                    self.log(event="task_error", phase=name, error=repr(exc))
                else:
                    self.absorb(results, name)
                completed += 1
                self.work["finished_tasks"] = completed
                self.tick()
        details = {"phase": name, "finished_tasks": completed, "total_tasks": len(args),
                   "seconds": round(time.perf_counter() - start, 1)}
        self.phases.append(details)
        self.log(event="phase", **details)
        self.checkpoint()

    def closure_args(self):
        args = []
        for n in range(2, self.cfg.n_max + 1):
            seeds = self.book.seeds.get(n + 1, []) if n < self.cfg.n_max else []
            parents = [(packing, tag) for _, packing, tag, _ in seeds[:2]]
            own = (self.book.best[n][1], self.book.best[n][2]) if n in self.book.best else None
            if parents or own:
                args.append((n, parents, own, self.cfg.seed))
        return args

    def polish_args(self):
        args = []
        for n, seeds in self.book.seeds.items():
            incumbent = self.book.best.get(n)
            layout = [(incumbent[1], incumbent[2])] if incumbent else []
            layout += [(packing, tag) for side, packing, tag, _ in seeds
                       if not incumbent or side > incumbent[0] + 1e-9]
            if layout:
                args.append((n, layout[:3], self.cfg.polish_seconds, bool(incumbent)))
        return args

    def relay(self, pool):
        start = time.perf_counter()
        self.phase_label = "D relay"
        targets = [n for n in range(2, self.cfg.n_max + 1) if math.isqrt(n) ** 2 != n]
        running = {}
        rng = np.random.default_rng(self.cfg.seed + 77)
        job = 0
        self.log(event="phase_start", phase=self.phase_label, targets=len(targets))
        while time.perf_counter() < self.relay_end:
            for n, result in list(running.items()):
                if not result.ready():
                    continue
                del running[n]
                try:
                    row = result.get()
                except Exception as exc:
                    self.errors += 1
                    self.failed_slices[n] += 1
                    self.log(event="slice_error", n=n, error=repr(exc))
                    continue
                self.slices[n] += 1
                before = self.book.side(n)
                if self.book.offer(row["P"], f"relay:{row['how']}") and row["L"] < before - 1e-7:
                    self.failed_slices[n] = 0
                    self.log(event="improve", n=n, L_before=before, L=row["L"], how=row["how"])
                else:
                    self.failed_slices[n] += 1

            seconds = min(self.cfg.slice_seconds, self.relay_end - time.perf_counter() - 12)
            available = self.cfg.workers - len(running)
            if available > 0 and seconds >= min(20, self.cfg.slice_seconds):
                priorities = [
                    (self.attempted[n] == 0,
                     store.score(n, self.book.side(n)) * 0.5 ** self.failed_slices[n] / (1 + self.attempted[n]), n)
                    for n in targets if n not in running
                ]
                for _, _, n in sorted(priorities, reverse=True)[:available]:
                    job += 1
                    self.attempted[n] += 1
                    args = (n, self.book.layout(n), self.relay_seeds(n, rng), seconds,
                            31000 + 100 * job + n + self.cfg.seed)
                    running[n] = pool.apply_async(pipeline.task_relay, (args,))
            self.work = {"running_n": sorted(running), "launched_slices": job}
            self.tick()
            if not running and seconds < min(20, self.cfg.slice_seconds):
                break
            time.sleep(0.5)
        details = {"phase": self.phase_label, "seconds": round(time.perf_counter() - start, 1),
                   "finished_slices": sum(self.slices.values()), "counts_searched": len(self.slices),
                   "slices_still_in_flight": len(running)}
        self.phases.append(details)
        self.log(event="phase", **details)

    def go(self):
        budget = 60 * self.cfg.minutes
        self.prepare_deadline = self.t0 + 0.29 * budget
        self.relay_end = self.deadline - min(160, 0.12 * budget)
        self.results_updated = True
        self.status(force=True)
        try:
            self.warm_start()
            self.checkpoint(baseline=True)

            k_values = list(range(3, geom.grid_side(self.cfg.n_max) + 1))
            lattice = [(k, angle, structure_budget(self.cfg, k))
                       for angle in self.cfg.angles_deg for k in k_values]
            self.bounded_phase("A1 lattice sweep", pipeline.task_sweep, lattice, 0.13 * budget)
            members = [(k, structure_budget(self.cfg, k)) for k in reversed(k_values)]
            self.bounded_phase("A2 multi-lattice members", pipeline.task_members, members, 0.09 * budget)
            self.bounded_phase("B closure", pipeline.task_closure, self.closure_args(), 0.02 * budget)
            self.bounded_phase("C polish", pipeline.task_polish, self.polish_args(), 0.03 * budget)
            self.bounded_phase("B closure after polish", pipeline.task_closure,
                               self.closure_args(), 0.02 * budget)
            with get_context("spawn").Pool(self.cfg.workers, initializer=configure_worker) as pool:
                self.relay(pool)
            self.prepare_deadline = self.deadline - min(45, 0.04 * budget)
            self.bounded_phase("B final closure", pipeline.task_closure,
                               self.closure_args(), max(0, self.prepare_deadline - time.perf_counter()))
            self.phase_label = "Complete"
            self.work = {}
            self.checkpoint(state="complete", final=True)
            self.log(event="done", elapsed=round(time.perf_counter() - self.t0, 1), **self.totals)
        except BaseException as exc:
            self.work = {**self.work, "error": repr(exc)}
            self.log(event="failed", error=repr(exc))
            self.status("failed", force=True)
            raise
        finally:
            self._log.close()


def main():
    faulthandler.enable()
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--minutes", type=float, default=2880)
    parser.add_argument("--n-max", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--slice-seconds", type=float, default=240)
    parser.add_argument("--report-seconds", type=float, default=10800)
    args = parser.parse_args()
    cfg = pipeline.Config(n_max=args.n_max, minutes=args.minutes, workers=args.workers,
                          slice_seconds=args.slice_seconds)
    TimedRun(cfg, args.out, args.workspace, args.report_seconds).go()


if __name__ == "__main__":
    main()
