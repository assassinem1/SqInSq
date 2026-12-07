"""Command line for the relay workflow.

    python -m sqrelay run --out out/run1 --n-max 100 --minutes 30 --workers 8
    python -m sqrelay run --out out/run2 --warm results/reference_n1_100.csv --minutes 10
    python -m sqrelay score results/reference_n1_100.csv
"""
import os

os.environ.setdefault("NUMBA_NUM_THREADS", "1")     # one core per worker process
os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse
import json
import math
import sys


def cmd_run(a):
    from . import pipeline
    over = {"n_max": a.n_max, "minutes": a.minutes, "workers": a.workers, "seed": a.seed,
            "relay": not a.no_relay}
    if a.slice_seconds:
        over["slice_seconds"] = a.slice_seconds
    if a.quick:           # coarse sweep for smoke tests: a few minutes instead of tens
        over.update(angles_deg=(45.0, 30.0, 20.0), offsets_45=4, offsets=3, L_step_45=0.04, L_step=0.06,
                    members_per_k=6, polish_seconds=6.0)
    try:
        s = pipeline.run(a.out, warm=a.warm, **over)
    except ValueError as e:                 # a bad --warm file: say what is wrong, write nothing
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"total score {s['total_score']:.6f} (grid {s['grid_score']:.6f}), "
          f"{s['n_below_grid']} n below the grid, {s['elapsed_seconds']:.0f} s -> {a.out}")


def cmd_score(a):
    from . import geom, store
    try:
        layouts = store.read_layouts(a.file)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    total, bad = 0.0, []
    known = {}
    if a.known and os.path.exists(a.known):
        known = {int(k): float(v) for k, v in json.load(open(a.known)).items()}
    n_max = a.n_max or max(layouts)
    for n in range(1, n_max + 1):
        k = geom.grid_side(n)
        L = float(k)
        if n in layouts:
            v = store.verify(n, layouts[n])
            if v.ok:
                L = min(L, v.L)
            else:
                bad.append((n, v.reason))
        total += store.score(n, L)
        if a.verbose and L < k - 1e-9:
            extra = f"  best known {known[n]:.6f}  diff {L - known[n]:+.2e}" if n in known else ""
            print(f"n={n:4d}  L={L:.9f}  grid {k}{extra}")
    missing = [n for n in range(1, n_max + 1) if n not in layouts]
    print(f"score over n = 1..{n_max}: {total:.6f}   rejected layouts: {len(bad)}")
    if missing:
        shown = ", ".join(map(str, missing[:20])) + (" ..." if len(missing) > 20 else "")
        print(f"{len(missing)} n not in the file, scored as the grid: {shown}")
    for n, reason in bad:
        print(f"  n={n}: {reason}")
    if known and all(n in known for n in range(1, n_max + 1)):
        print(f"best-known score: {sum(known[n] / math.sqrt(n) - 1 for n in range(1, n_max + 1)):.6f}")
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m sqrelay")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the workflow")
    r.add_argument("--out", required=True)
    r.add_argument("--n-max", type=int, default=100)
    r.add_argument("--minutes", type=float, default=30.0)
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--warm", help="Kaggle-schema CSV of layouts to start from")
    r.add_argument("--slice-seconds", type=float)
    r.add_argument("--no-relay", action="store_true", help="stop after structure, closure and polish")
    r.add_argument("--quick", action="store_true", help="coarse structure sweep (smoke test)")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("score", help="certify a CSV of layouts and print its score")
    s.add_argument("file")
    s.add_argument("--n-max", type=int)
    s.add_argument("--known", default="data/best_known.json")
    s.add_argument("-v", "--verbose", action="store_true")
    s.set_defaults(fn=cmd_score)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
