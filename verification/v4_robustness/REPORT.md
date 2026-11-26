# v4 robustness report (reference file, warm start, determinism, CLI robustness, budgets)

Interpreter: envs\sqinsq. All runs `--workers 2` (or 1). Scripts and raw logs are in this folder
(`indep.py` independent verifier via `sqviz.packing_io.parse_csv_file` + `sqviz.verify.verify_layout(use_mpmath=True)`,
`runcase.sh`/`cases.sh` drivers, `logs/*.meta|out|err|procs_*`, `step*.txt`). Outputs under `out/v4_*`.
The machine was shared with other long runs, so wall times include their load.

## 1. Reference file: PASS
- 100 puzzles, n squares each (n = 1..100), 0 rejected by `verify_layout(..., use_mpmath=True)`.
- Score 6.310258838 (6.310259). `python -m sqrelay score results/reference_n1_100.csv` prints `6.310259`, 0 rejected, best-known score 6.304594.
- 36 n strictly below ceil(sqrt n): 5,10,11,17,18,19,26-29,37-41,50-55,65-71,82-89.
- Of these 29 are within 1e-6 of best known (all except 29, 51, 54, 68, 70, 71, 87). No n below best known by more than 1e-7. L is non-decreasing in n (tolerance 1e-12).

## 2. Warm start never worsens: PASS
`run --out out/v4_warm --warm results/reference_n1_100.csv --n-max 100 --minutes 12 --workers 2 --seed 3 --quick`
- rc 0, wall 12 m 01.3 s (summary elapsed 720.0 s). submission.csv: 100 puzzles, 0 rejected, independent score 6.3102588383 (summary agrees, 36 n below grid).
- Per n: no n is worse than the reference (largest positive difference 0). Two n are lower by less than 1e-9: n=17 (-1.2e-10), n=19 (-4.2e-10). No n improved by more than 1e-7; the relay logged 0 `improve` events, no slice_error, no certify_failed.
- Phases: A1 24.8 s, A2 189.0 s, B 3.3, C 3.8, B 3.1, D relay 477.3 s, final B 3.5 s.

## 3. Determinism of phases A-C: PASS (for n<=30, quick)
detA and detB (`--n-max 30 --minutes 5 --workers 2 --seed 5 --quick --no-relay`): `submission.csv` byte-identical (md5 510d6a39e3faf399aa2c74ac24734f46); per-n L and source strings identical in both summary.json; total 3.23140387617525 in both (an earlier identical pair, since deleted, gave the same total). Only elapsed_seconds/phase seconds differ (11.0 vs 10.9 s). No difference in layouts or floating-point digits.

## 4. Robustness
All outputs verified with the independent verifier (0 rejected; independent L equals summary L to 1e-9 for every n). No python process of mine was left running after any run (per-run before/after process lists in `logs/*.procs_*`; the only new PIDs seen belong to other testers' `time.sleep` scripts).

| case | rc | outputs | submission valid | wall (s) | score |
|---|---|---|---|---|---|
| --n-max 1 | 0 | yes | yes (1 puzzle) | 0.9 | 0 |
| --n-max 2 | 0 | yes | yes | 0.9 | 0.414214 |
| --n-max 4 | 0 | yes | yes | 0.9 | 0.568914 |
| --n-max 5 | 0 | yes | yes (n=5 off grid) | 3.2 | 0.779569 |
| --n-max 9 | 0 | yes | yes | 3.3 | 1.198868 |
| --workers 1, n-max 12 | 0 | yes | yes | 6.1 | 1.731904 |
| --minutes 0.5, relay on, n-max 12 | 0 | yes | yes | 4.2 | 1.731904 (relay NOT run, see D1) |
| --minutes 1.5, relay on, n-max 12 (extra) | 0 | yes | yes | 81.0 | 1.731904 |
| --minutes 3, relay on, n-max 30 (extra) | 0 | yes | yes | 172.2 | 3.194343 |
| --seed 0, n-max 20 | 0 | yes | yes | 7.0 | 2.461728 |
| --seed 9, n-max 20 | 0 | yes | yes | 6.7 | 2.487969 (4 n below grid vs 5 for seed 0) |
| --warm with a layout file containing one overlapping n=10 (extra) | 0 | yes | yes | 4.4 | 1.731904 (overlapping warm layout dropped) |

Errors (no hang, all 1-2 s, rc 1, no submission written, out dir holds only an empty-ish `log.jsonl`):
- `--warm` missing file: `FileNotFoundError ... nonexistent.csv` (traceback, from sqrelay/pipeline.py:216).
- `--warm` text file / binary file / empty file: `ValueError: Missing columns: {...}` (sqrelay/store.py:69 via pipeline.py:216).

`score`:
- Overlapping layout (n=5, square 4 moved onto square 0, plus a valid n=2): prints `n=5: Squares 0 and 4 overlap (float check)`, `rejected layouts: 1`, rc 1. PASS.
- Partial file (n = 1,2,5,10,11): rc 0, prints `score over n = 1..11: 1.540142`, best-known score 1.540142. Missing n (3,4,6-9) are silently scored as the grid (see D2). `--n-max 12` works too.
- Missing file / non-CSV file: traceback, rc 1.

## 5. Budget adherence: PASS with caveat
| run | --minutes | summary elapsed | wall | relay phase |
|---|---|---|---|---|
| v4_warm | 12 | 720.0 | 721.3 | 477 s, ended 710 s; last closure ended at 720.2 s (about 0.2 s over, plus process start-up) |
| relay15 (n 12) | 1.5 (90 s) | 80.1 | 81.0 | 76.5 s, ends about 10 s before the deadline |
| relay3 (n 30) | 3 (180 s) | 171.3 | 172.2 | 160.7 s |
| relay05 | 0.5 | 3.3 | 4.2 | skipped |

Non-interruptible phases (quick, 2 workers, shared machine), seconds A1/A2/B/C/B:
n-max 1,2,4: 0 each; n-max 5 and 9: 1.5/0.4/0.0/0.3/0.0; n-max 12: 2.1-3.0/0.6-1.2/0.1/0.4-0.7/0.1 (workers 1: 3.0/1.2/0.1/0.7/0.1); n-max 20: 3.0/1.5/0.2/0.8/0.3; n-max 30: 4.4/4.3/0.4/0.9/0.4; n-max 100 (warm): 24.8/189.0/3.3/3.8/3.1 (this is the cold-start cost of A1+A2 alone; 3.7 min, so any `--minutes` below about 4 overruns for n-max 100; I did not run that case). With minutes >= 1 at n-max 12 and >= 3 at n-max 30, no overrun was seen; the structure/closure/polish phases never exceeded the budget in tested configurations.

## Defects / observations
- D1 (minor): `--minutes 0.5` with relay on (any budget under 60 s after phases C) silently skips the relay (pipeline.py:396, `deadline - 60`); no message. Not documented.
- D2 (minor): `score` on a partial file scores missing n as the grid and silently sets the range to 1..max(n in file) (`__main__.py:34, 38`); output does not say which n were absent, and the "best-known score" line is printed for the truncated range.
- D3 (cosmetic): bad `--warm` input ends in a Python traceback rather than a one-line message, and leaves the out dir with `log.jsonl` (pipeline.py:213-217; the `ValueError` text is clear for non-CSV, but the missing-file case names only the path).
- No contradiction with README or docs/method.md found. Statements checked: reference score 6.310259 / grid 7.672558 / 36 and 29 counts, "phases A-C are deterministic for a given configuration" (held), warm start does not worsen (held within 0 here).
