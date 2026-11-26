# Packing Viewer

A local tool for the Kaggle "Squares in Squares" project (pack n unit squares into the smallest
square, n = 1..1000). It shows packings from solver output, lets you edit them by hand, keeps the
best layout per n for the whole team, and builds the final `submission.csv`.
Python standard library only; the page is plain JS. Design details: `docs/superpowers/specs/2026-11-16-packing-viewer-design.md`.

## Run

```
python viewer.py [--port 8000] [--root .] [--author "Your Name"] [--no-browser]
```

It binds to 127.0.0.1 only and opens your browser. The author name defaults to `git config user.name`;
without a name, records are not written. If the port is taken, the next free one is used.

## Folders

| Folder | Role |
|---|---|
| `results/` | Watched (polled every ~2 s). Drop solver CSVs here. Source files are never modified. |
| `best/` | Records, one folder per n (`best/n0005/<author>.csv` + `.json`). Commit this. |
| `out/` | `submission.csv` from "Build submission". Git-ignored (regenerated). |
| `viewer/`, `sqviz/` | Page and server code. |

## Records

A layout becomes a record for n only if it is overlap-free, has exactly n squares, and has a side
L smaller than the current team best for that n (margin 1e-12). With no record yet the baseline is
the grid, side ceil(sqrt(n)), so a layout must beat the grid. For n = k^2 nothing beats it.

- Files in `results/` are checked automatically; the builder saves via "Save as record".
- The record goes into your own file pair only, replacing your previous one. Nobody writes
  another person's files, so `git pull` of `best/` does not conflict.
- Records are re-derived from the CSVs on start and after `best/` changes; the `.json` is metadata.
  An invalid file is flagged and ignored.
- "Build submission" uses the team best per n if it re-validates, else the grid.

## Exact check (mpmath, optional)

`pip install mpmath` enables Kaggle's certified overlap stage (status line shows "exact check: on").
Without it only the float stage runs: layouts with near-contact (undecided) pairs are not recorded
or used for the submission, and the page says so. Viewing and editing still work.

## Kaggle facts the tool follows (spec section 3)

- Header `id,n,square_id,x,y,angle`; x, y are square **centers**; angle is in **radians**.
  L is computed from the squares, not stored. Partial files are fine.
- Number strings are kept **verbatim** (records and submission copy them unchanged). Only squares
  you edit in the builder get new values, written with `repr(float)`.
- The real metric has **no 1e-9 tolerance**: a float pass, then a certified decimal pass for
  undecided pairs; still undecided means rejected. A rotated contact whose true overlap is
  +1e-30 is rejected, so solvers should **leave tiny positive gaps at rotated contacts**.
- Each n is scored independently; a bad n falls back to the grid score only for that n.

## Builder controls

- Select: click; Shift-click toggles; drag on empty space for a selection box.
- Move: drag selected squares; arrows nudge (grid step, or 0.01 with snap off); Shift = 10x step.
- Rotate: drag the rotation handle (group rotates about its centroid) or type theta.
- Delete removes the selection; Ctrl+Z / Ctrl+Y undo/redo.
- Wheel zooms at the cursor; Space+drag or middle-drag pans; **Fit** resets the view.
- Snap: angle step (default 15 deg) and position grid (default 0.05), each toggleable. Typed values are never snapped.
- **Check exactly** asks the server for the certified verdict; **Save as record** (enabled only
  when valid and better than the team best) re-checks on the server first.
- Overlapping squares are red.

## Tests (dev)

```
python -m unittest discover -s tests -v
node --test "tests/js/*.test.js"
python tests/make_grid_submission.py <out.csv>   # 500k-row grid file for a large-file check
```

## The relay method (`sqrelay`)

`sqrelay/` is a standalone implementation of the workflow that performed best in our experiments
on n = 1..100: an integer program chooses a structure, an LP and an energy minimization polish it,
and a relay of kicks and hops moves layouts between basins. The mathematics is in
[docs/method.md](docs/method.md); independent test results are in
[docs/verification.md](docs/verification.md).

Needs Python 3.11 with numpy, scipy, numba, gurobipy (with a licence) and mpmath
(conda env `sqinsq` on the development machine).

```
python -m sqrelay run --out out/run1 --n-max 100 --minutes 60 --workers 8
python -m sqrelay run --out out/smoke --n-max 30 --minutes 4 --workers 8 --quick
python -m sqrelay run --out out/warm --warm results/reference_n1_100.csv --minutes 20 --workers 8
python -m sqrelay score results/reference_n1_100.csv -v
python -m unittest tests.test_sqrelay
```

A run writes `submission.csv` (certified layouts for every n, the grid where nothing better was
found), `summary.json`, `seeds/` and `log.jsonl` into its `--out` folder (`out/` is git-ignored).
Open a `submission.csv` in the viewer by copying it into `results/`.

| Module | Role |
|---|---|
| `geom.py` | separating-axis gaps, sides, signatures |
| `candidates.py`, `structure.py` | candidate pools and the structure IP |
| `lp.py` | translation LP and rotation SLP ("squeeze") |
| `energy.py` | overlap energy, L-BFGS, compression |
| `moves.py`, `search.py` | hops, kicks, polish, one relay slice |
| `pipeline.py` | the phases, the book, the scheduler |
| `store.py` | certification through `sqviz.verify`, CSV files |

`results/reference_n1_100.csv` holds the best certified layouts from the experiments
(score 6.310259; grid 7.672558; best known 6.304594). `data/best_known.json` holds published
best-known side lengths, values only; the method does not read it.

## Attribution

The certified overlap stage in `sqviz/certify.py` is ported from the Kaggle "Squares in Squares"
metric notebook (`kaggle.com/code/metric/squares-in-squares`, v20), licensed under Apache-2.0.
