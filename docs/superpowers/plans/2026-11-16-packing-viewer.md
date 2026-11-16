# Packing Viewer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local browser tool to view, hand-build and check square packings (Kaggle `squares-in-squares` CSV), with a watched `results/` folder and per-author best-L records shared via Git.

**Architecture:** A Python standard-library HTTP server (`sqviz/` package, entry `viewer.py`) does parsing, Kaggle-identical validation, optional mpmath certification, record storage, results-folder watching, and submission building. A plain HTML/JS page (`viewer/`, no build step) renders a Canvas 2D view, runs the float-stage overlap check live, and edits layouts. Number strings from CSVs are carried verbatim end to end.

**Tech Stack:** Python ≥ 3.10 stdlib (`http.server`, `csv`, `json`, `threading`, `subprocess`); optional `mpmath` (1.3 tested); vanilla JS + Canvas 2D; dev-only: Node ≥ 18 (`node --test`) for JS unit tests.

**Spec:** `docs/superpowers/specs/2026-11-16-packing-viewer-design.md`. Read it first, especially §3 (Kaggle metric facts) and §6.

## Global Constraints

- Runtime deps: Python stdlib only. `mpmath` is optional and detected with `try: import mpmath`. No pip packages, no Node, no build step for users.
- Server binds `127.0.0.1` only. Default port 8000. If it's busy, try 8001..8009.
- CSV header written: `id,n,square_id,x,y,angle`. Read: required columns `{n, square_id, x, y, angle}`, matched by name. `id` is ignored.
- Decimal regex: `^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$`, applied to the stripped string, ≤ 100 chars. |x|, |y| ≤ 1e4. |angle| ≤ 100.
- Float-stage tolerance `1e-8`. AABB pad `1e-7`. Lower-bound rejection `L < √n − 1e-7`. Record improvement margin `1e-12`.
- Certified escalation digits `[50, 100, 200, 500]`. Exact L at 60 digits.
- Number strings loaded from any CSV are written back **verbatim**. Builder-edited values are written as the shortest round-trip decimal (`repr(float)` in Python, `String(number)` in JS).
- Records: `best/n{n:04d}/{slug}.csv` + `{slug}.json`. Slug: lowercase, each run of chars outside `[a-z0-9_-]` → `-`, strip `-`.
- Submission: `out/submission.csv`. `out/` is git-ignored.
- Reason texts copied from the metric (exact strings are in Tasks 2 and 3).
- Dev Python: `C:\Users\wwg20\anaconda3\envs\wenwg\python.exe` (called `PY` below; in Git Bash `/c/Users/wwg20/anaconda3/envs/wenwg/python.exe`). Tests use `unittest` style and run with `PY -m unittest discover -s tests -v`.

## Review Focus

1. **Half-written results file:** a solver is still writing a 12 MB CSV when the watcher polls. Expected: the file is ingested only after its (mtime, size) is unchanged across two consecutive polls. → Task 5 test `test_unstable_file_not_ingested`.
2. **CSV from other tools:** CRLF line endings, UTF-8 BOM, extra columns, reordered columns, trailing blank line. Expected: parsed exactly like the metric (`csv.DictReader` by column name). → Task 2 test `test_quirky_csv_formats`.
3. **Path traversal:** `/api/file?name=../best/n0005/wen.csv` or `/../sqviz/server.py`. Expected: 400/404, nothing read outside `results/` or `viewer/`. → Task 6 test `test_rejects_path_traversal`.
4. **Non-numeric client values:** builder sends `"NaN"`, `"Infinity"`, `""` or `"1/2"` (bad typed input). Expected: the server rejects them with the metric's "not a decimal number" reason and never saves. The JS refuses non-finite input fields. → Task 6 test `test_check_rejects_non_decimal`; Task 7 test `fmt rejects non-finite`.
5. **Author name that slugs to nothing:** e.g. a git user.name written only in Chinese characters. Expected: no crash; saving returns reason `"author name has no usable characters for a file name; set a name with letters or digits"` and the page asks for another name. → Task 4 test `test_unusable_author_name`.

---

## File Structure

```
viewer.py                      # entry: from sqviz.server import main; main()
sqviz/__init__.py
sqviz/geometry.py              # Sq, corners, side_length, sat_float, candidate_pairs, classify, grid_squares
sqviz/packing_io.py            # CSV parse/validate (metric rules), CSV write (verbatim strings, atomic)
sqviz/certify.py               # optional mpmath: certify_pairs, side_length_exact
sqviz/verify.py                # Verdict, verify_layout, grid_L, grid_score
sqviz/records.py               # slugify, RecordStore, build_submission
sqviz/watcher.py               # ResultsWatcher (poll results/, ingest)
sqviz/server.py                # App, HTTP handler, JSON API, main()
viewer/index.html, style.css   # layout B
viewer/geometry.js             # SQ.geom: float stage + L + grid broad phase (mirrors sqviz/geometry.py)
viewer/model.js                # SQ.model: layout edits, snapping, history, CSV text
viewer/canvas.js               # SQ.CanvasView: render, view transform, mouse/keyboard
viewer/app.js                  # toolbar, status line, side panel, API, polling
viewer/selftest.js             # ?selftest: runs fixtures in browser
viewer/fixtures/geometry_cases.json   # shared Python/JS fixtures
tests/test_*.py, tests/js/*.test.js
README.md, .gitignore
```

Placing the Python code in a `sqviz/` package (rather than a root-level `geometry.py` as in spec §5.1) is a plan-level call. It keeps the project root clean for solver code, and solvers can `from sqviz.verify import verify_layout` to self-check.

---

### Task 1: Repo setup, float geometry, shared fixtures

**Files:**
- Create: `.gitignore`, `sqviz/__init__.py`, `sqviz/geometry.py`, `viewer/fixtures/geometry_cases.json`, `tests/__init__.py`, `tests/test_geometry.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Sq: x_str: str; y_str: str; a_str: str; x: float; y: float; a: float`, plus `Sq.of(x_str, y_str, a_str) -> Sq` (floats via `float()`; no validation here) and `Sq.from_floats(x, y, a) -> Sq` (strings via `repr`).
  - `FLOAT_TOL = 1e-8`, `AABB_PAD = 1e-7`
  - `corners(x: float, y: float, a: float) -> list[tuple[float, float]]`: metric order, with `dx1,dy1 = h·c−h·s, h·s+h·c`, `dx2,dy2 = −h·c−h·s, −h·s+h·c`, returning `[(cx+dx1,cy+dy1),(cx+dx2,cy+dy2),(cx−dx1,cy−dy1),(cx−dx2,cy−dy2)]`
  - `side_length(squares: Sequence[Sq]) -> float`: the float L, coordinates taken relative to square 0's center as the metric does
  - `sat_float(p: Sq, q: Sq) -> str`: one of `'separated' | 'overlapping' | 'undecided'`
  - `candidate_pairs(squares) -> list[tuple[int, int]]`: sort-and-sweep on padded AABBs, `i < j`
  - `@dataclass class PairReport: overlapping: list[tuple[int,int]]; undecided: list[tuple[int,int]]`
  - `classify(squares) -> PairReport`: checks **all** candidate pairs, no early exit
  - `grid_squares(n: int) -> list[Sq]`: `k = ceil(√n)` (use `math.isqrt`); square i at `(i % k + 0.5, i // k + 0.5)`, angle `"0"`, strings via `repr` (`"0.5"`, `"1.5"`)

- [ ] **Step 1: Init repo and ignore file**

Run in project root: `git init`. Create `.gitignore` with lines `out/`, `.superpowers/`, `__pycache__/`, `*.pyc`.

- [ ] **Step 2: Write the shared fixture file `viewer/fixtures/geometry_cases.json`**

Squares are `[x_str, y_str, angle_str]`. `A = ["0.5","0.5","0"]`, `Q = "0.7853981633974483"`.

```json
{
  "pairs": [
    {"name": "far apart",         "a": A, "b": ["5","5","0"],                   "expect": "separated"},
    {"name": "deep overlap",      "a": A, "b": ["0.6","0.6","0"],               "expect": "overlapping"},
    {"name": "edge touch",        "a": A, "b": ["1.5","0.5","0"],               "expect": "undecided"},
    {"name": "corner touch",      "a": A, "b": ["1.5","1.5","0"],               "expect": "undecided"},
    {"name": "overlap 1e-6",      "a": A, "b": ["1.499999","0.5","0"],          "expect": "overlapping"},
    {"name": "gap 1e-6",          "a": A, "b": ["1.500001","0.5","0"],          "expect": "separated"},
    {"name": "gap 1e-10",         "a": A, "b": ["1.5000000001","0.5","0"],      "expect": "undecided"},
    {"name": "overlap 1e-10",     "a": A, "b": ["1.4999999999","0.5","0"],      "expect": "undecided"},
    {"name": "45deg touch",       "a": A, "b": ["1.7071067811865475","0.5",Q],  "expect": "undecided"},
    {"name": "45deg gap",         "a": A, "b": ["1.71","0.5",Q],                "expect": "separated"},
    {"name": "45deg overlap",     "a": A, "b": ["1.70","0.5",Q],                "expect": "overlapping"}
  ],
  "layouts": [
    {"name": "n1", "squares": [A], "L": 1.0, "overlapping": [], "undecided_count": 0},
    {"name": "n9 grid", "squares": "<grid 3x3: x,y in {0.5,1.5,2.5}, angle 0, row-major>",
     "L": 3.0, "overlapping": [], "undecided_count": 20},
    {"name": "n5 diamond, 1e-6 gaps",
     "squares": [A, ["2.2071077811865476","0.5","0"], ["0.5","2.2071077811865476","0"],
                 ["2.2071077811865476","2.2071077811865476","0"],
                 ["1.3535538905932738","1.3535538905932738",Q]],
     "L": 2.7071077811865476, "overlapping": [], "undecided_count": 0},
    {"name": "n3 one overlap", "squares": [A, ["0.6","0.6","0"], ["5","5","0"]],
     "L": 5.0, "overlapping": [[0,1]], "undecided_count": 0}
  ]
}
```

In the real file, write every literal out in full (no `A`/`Q` shorthand, the 9-grid listed square by square). The expected values above were verified with a scratch float-SAT run. L comparisons use abs tolerance `1e-12`.

- [ ] **Step 3: Write failing tests `tests/test_geometry.py`**

- `test_fixture_pairs`: for each pair, `sat_float(Sq.of(*a), Sq.of(*b)) == expect`. Also check symmetry: `sat_float(b, a) == expect`.
- `test_fixture_layouts`: `abs(side_length(sqs) - L) < 1e-12`; `classify(sqs).overlapping == overlapping`; `len(classify(sqs).undecided) == undecided_count`.
- `test_corners_order`: `corners(0.5, 0.5, 0.0)` rounded to 1 decimal place `== [(1.0,1.0),(0.0,1.0),(0.0,0.0),(1.0,0.0)]` (metric doctest).
- `test_grid_squares`: `n=5` → 5 squares, `k=3`, square 4 at `("1.5","1.5","0")`; `side_length(grid_squares(5)) == 3.0`; `classify(grid_squares(10)).overlapping == []`.
- `test_candidate_pairs_superset`: on a random layout of 200 squares (seed 0, centers uniform in [0,15]², angles uniform in [0, π/2)), the pairs that `sat_float` says aren't `'separated'`, found by brute force over all i<j, are a subset of `candidate_pairs`.

- [ ] **Step 4: Run tests and confirm they fail**

Run: `PY -m unittest tests.test_geometry -v`. Expected: ImportError / FAIL.

- [ ] **Step 5: Implement `sqviz/geometry.py`**

`sat_float` uses the 4 axes `(cos a1, sin a1), (−sin a1, cos a1), (cos a2, sin a2), (−sin a2, cos a2)`. Per axis, `o = min(max1,max2) − max(min1,min2)`. If `o < −FLOAT_TOL` return `'separated'` immediately. After all axes: `'overlapping'` if `min o > FLOAT_TOL`, else `'undecided'`.

- [ ] **Step 6: Run tests and confirm they pass**

Run: `PY -m unittest tests.test_geometry -v`. Expected: all PASS.

- [ ] **Step 7: Commit**

`git add .gitignore sqviz tests viewer/fixtures && git commit -m "feat: float-stage geometry and shared fixtures"`

---

### Task 2: CSV parsing and writing with metric validation

**Files:**
- Create: `sqviz/packing_io.py`, `tests/test_packing_io.py`

**Interfaces:**
- Consumes: `Sq`
- Produces:
  - `DECIMAL_RE`, `MAX_LITERAL_CHARS = 100`, `MAX_COORD = 1e4`, `MAX_ANGLE = 100.0`, `MAX_N = 1000`
  - `check_decimal(s: str) -> str`: returns the stripped string, or raises `ValueError(f"not a decimal number: {shown!r}")`, where `shown` is `s` cut to 40 chars + `'...'` if longer. A value that is infinite as a float raises `ValueError(f"value out of range for a double: {s!r}")`.
  - `build_square(n: int, sid: int, x: str, y: str, a: str) -> Sq`: raises `ValueError` with the metric texts: `f"n={n}, square {sid}: cannot parse coordinates: {e}"`, `f"n={n}, square {sid}: coordinate out of bounds (|x|, |y| must be <= 10000)"`, `f"n={n}, square {sid}: angle out of bounds (|angle| must be <= 100 radians)"`
  - `@dataclass class ParsedFile: puzzles: dict[int, list[Sq]]; issues: dict[int, str]; file_error: str | None`. In `puzzles`, each list is ordered by square_id.
  - `parse_csv_text(text: str) -> ParsedFile`, `parse_csv_file(path: Path) -> ParsedFile` (reads `utf-8-sig`)
  - `csv_text(puzzles: dict[int, list[Sq]]) -> str`: header + rows, n ascending, ids 0.., strings verbatim, `\n` line endings
  - `write_csv(path: Path, puzzles: dict[int, list[Sq]]) -> None`: atomic (write `path.with_suffix('.tmp')`, then `os.replace`); creates parent dirs

- [ ] **Step 1: Write failing tests `tests/test_packing_io.py`**

- `test_roundtrip_verbatim`: input rows with x `"2.70710678118654752440084436210484903928483593768847"` (50 digits), `"1.5e-3"`, `"-0.25"` → `csv_text(parse_csv_text(t).puzzles)` contains those exact strings.
- `test_wrong_row_count`: n=3 with 2 rows → `issues[3] == "n=3: expected 3 rows, got 2"` and `3 not in puzzles`.
- `test_bad_square_ids`: n=2 with ids 0,0 → `issues[2] == "n=2: square_ids should be 0..1, got [0]"`. A non-int id `"a"` → `"n=2: invalid square_id: 'a'"`.
- `test_bad_value`: `x="1+sqrt(2)"` → issue starts with `"n=1, square 0: cannot parse coordinates: not a decimal number: '1+sqrt(2)'"`.
- `test_bounds`: `x="20000"` → the coordinate-out-of-bounds text. `angle="101"` → the angle text.
- `test_file_errors`: missing column `x` → `file_error == "Missing columns: {'x'}"`. `n="abc"` on data row 1 → `file_error == "Row 2: invalid n value: 'abc'"`. `n="1001"` → `"Row 2: n=1001 out of range [1, 1000]"`.
- `test_one_bad_n_isolated`: a file with valid n=1 and invalid n=2 → `1 in puzzles`, `2 in issues`.
- `test_quirky_csv_formats` (Review Focus 2): the same valid content parses identically with CRLF line endings, a UTF-8 BOM (via `parse_csv_file` on a temp file), an extra column `note`, columns in order `angle,x,y,square_id,n,id`, and a trailing blank line.
- `test_write_csv_atomic_and_ids`: `write_csv` of `{2: [...2 squares], 1: [...1]}` → the file's rows have `id` 0,1,2 with n order 1,2,2, and no `.tmp` file is left behind.

- [ ] **Step 2: Run tests and confirm they fail**

Run: `PY -m unittest tests.test_packing_io -v`. Expected: FAIL.

- [ ] **Step 3: Implement `sqviz/packing_io.py`**

Use `csv.DictReader` (row numbers start at 2, as in the metric). A bad `n` sets `file_error` and returns an empty `puzzles`, because the metric rejects the whole file in that case. Per-n checks run in metric order: row count, square_id ints, set equals `range(n)`, then `build_square` for each id. The first failure is the issue text.

- [ ] **Step 4: Run tests and confirm they pass**

Run: `PY -m unittest tests.test_packing_io -v`. Expected: PASS.

- [ ] **Step 5: Commit**

`git add sqviz/packing_io.py tests/test_packing_io.py && git commit -m "feat: Kaggle CSV parse/validate/write with verbatim strings"`

---

### Task 3: Optional mpmath certification and layout verdict

**Files:**
- Create: `sqviz/certify.py`, `sqviz/verify.py`, `tests/test_verify.py`

**Interfaces:**
- Consumes: `Sq`, `classify`, `side_length`, `PairReport`
- Produces:
  - `certify.HAVE_MPMATH: bool`, `certify.MPMATH_VERSION: str | None`
  - `certify.certify_pairs(squares: Sequence[Sq], pairs: list[tuple[int,int]]) -> bool | None`: `True` all separated, `False` some pair certified overlapping, `None` undecidable at 500 digits. Raises `RuntimeError` if mpmath is missing.
  - `certify.side_length_exact(squares) -> float`: 60-digit L from the strings, relative to square 0, returned as a float
  - `verify.NEED_MPMATH = "near-contact pairs need mpmath to certify: pip install mpmath"`
  - `@dataclass class Verdict: ok: bool; L: float; score: float; certified: bool; reason: str; overlapping: list[tuple[int,int]]; undecided: list[tuple[int,int]]` with `to_json() -> dict`
  - `verify.verify_layout(n: int, squares: Sequence[Sq], use_mpmath: bool | None = None) -> Verdict` (`None` → `HAVE_MPMATH`)
  - `verify.grid_L(n) -> int` (`ceil(√n)` via `isqrt`), `verify.grid_score(n) -> float`

- [ ] **Step 1: Write failing tests `tests/test_verify.py`**

Float-only (always run):
- `test_n5_diamond_ok_without_mpmath`: fixture "n5 diamond" with `use_mpmath=False` → `ok`, `reason == "feasible"`, `abs(L - 2.7071077811865476) < 1e-12`, `abs(score - (L/√5 - 1)) < 1e-15`, `certified is False`.
- `test_overlap_reason`: fixture "n3 one overlap" → `not ok`, `reason == "Squares 0 and 1 overlap (float check)"`.
- `test_undecided_without_mpmath`: 9-grid, `use_mpmath=False` → `not ok`, `reason == NEED_MPMATH`, `len(undecided) == 20`.
- `test_row_count`: n=3 with 2 squares → `reason == "n=3: expected 3 rows, got 2"`.
- `test_below_area_bound`: squares that overlap heavily but are float-undecided can't easily be built. Instead, patch `classify` to return an empty report for a 2-square layout at identical centers (L=1 < √2 − 1e-7) → `reason == "infeasible: L=1.000000 is below area lower bound sqrt(2)=1.414214"`.

mpmath (`@unittest.skipUnless(HAVE_MPMATH)`):
- `test_grid_certified`: 9-grid → `ok`, `certified`, `L == 3.0`.
- `test_axis_touch_certified_separated`: `A` vs `["1.5","0.5","0"]` → `certify_pairs(..., [(0,1)]) is True`.
- `test_axis_overlap_1e30_rejected`: `A` vs `["1.499999999999999999999999999999","0.5","0"]` → `False`. Verdict reason `"Squares overlap (certified)"`.
- `test_axis_gap_1e30_ok`: `A` vs `["1.500000000000000000000000000001","0.5","0"]` → `True`.
- `test_rotated_contact_truncated_angle`: angle `"0.785398163397448"`. The exact contact is x0 = 1.7071067811865475244008443621048151… (computed with mpmath, 50 digits). `A` vs `["1.70710678118654752440084436210481","0.5","0.785398163397448"]` (overlap ≈ +5e-33) → `False`. `A` vs `["1.70710678118654752440084436210482","0.5","0.785398163397448"]` → `True`.
- `test_exact_L`: `side_length_exact` of the 9-grid `== 3.0`.

- [ ] **Step 2: Run tests and confirm they fail**

Run: `PY -m unittest tests.test_verify -v`. Expected: FAIL.

- [ ] **Step 3: Implement `sqviz/certify.py` (port of the metric's certified stage; Apache-2.0 attribution header naming the Kaggle "Squares in Squares" metric notebook, v20)**

Algorithm (the metric's behavior, reproduced exactly):
- A `working_dps(dps)` context manager sets **both** `mpmath.iv.dps` and `mpmath.mp.dps`, and restores them afterward.
- Escalation: for `dps in [50, 100, 200, 500]`, run the full pair loop **inside** `working_dps(dps)`. Any `False` → return `False`. If none are still undecided → `True`. If some are still undecided, go to the next dps. After 500 → `None`.
- Per pair: parse x, y and angle strings with `mpmath.iv.mpf(str)`. Interval corners use the same formula as `corners`, with `h = iv.mpf('0.5')` and `iv.cos/iv.sin`. Axes are `(c1,s1), (−s1,c1), (c2,s2), (−s2,c2)` from interval trig.
- Projections: `iv_min(vals) = iv.mpf([min(v.a), min(v.b)])`, `iv_max(vals) = iv.mpf([max(v.a), max(v.b)])`, computed endpoint-wise. Never compare overlapping intervals with `<`.
- Per axis, `overlap = iv_min([max1,max2]) − iv_max([min1,min2])`. `le = (overlap <= iv.mpf('0'))` inside `try`, where `ValueError` means `None`. A private `_pair_status(...) -> 'separated' | 'overlapping' | 'undecided'` returns `'separated'` as soon as some axis gives `le is True`. If any axis gave `None` it returns `'undecided'`. Otherwise (every axis certified `> 0`) it returns `'overlapping'`.
- `side_length_exact`: at `mp.dps = 60`, parse with `mpmath.mpf(str)`, subtract square 0's x/y, compute corners with `mpmath.cos/sin`, take `max(Δx, Δy)`, return `float`.

- [ ] **Step 4: Implement `sqviz/verify.py`**

Order: row count → `classify` → first overlapping pair → undecided handling (certify, or `NEED_MPMATH`) → L (exact if mpmath, else float) → lower-bound check → `ok`. `score = max(0.0, L/√n − 1)`. `certified = use_mpmath`. `reason = "feasible"` when ok. `overlapping` and `undecided` are always filled from `classify` for the UI.

- [ ] **Step 5: Run tests and confirm they pass**

Run: `PY -m unittest tests.test_verify -v`. Expected: PASS, with no mpmath tests skipped in `wenwg`.

- [ ] **Step 6: Commit**

`git add sqviz/certify.py sqviz/verify.py tests/test_verify.py && git commit -m "feat: layout verdict with optional mpmath certification"`

---

### Task 4: Record store and submission builder

**Files:**
- Create: `sqviz/records.py`, `tests/test_records.py`

**Interfaces:**
- Consumes: `Sq`, `grid_squares`, `parse_csv_file`, `write_csv`, `verify_layout`, `Verdict`, `grid_L`, `grid_score`, `HAVE_MPMATH`, `MPMATH_VERSION`
- Produces:
  - `slugify(name: str) -> str`: raises `ValueError` if the result is empty
  - `BAD_AUTHOR = "author name has no usable characters for a file name; set a name with letters or digits"`, `NO_AUTHOR = "no author set"`
  - `@dataclass class AuthorRecord: n: int; slug: str; author: str; L: float; score: float; source: str; saved_at: str; certified: bool; valid: bool; reason: str` with `to_json()`
  - `@dataclass class SaveResult: saved: bool; reason: str; verdict: Verdict | None` with `to_json()`
  - `class RecordStore(best_dir: Path, cache_path: Path | None = None, use_mpmath: bool | None = None)`. Methods: `refresh() -> bool`, `all_ns() -> list[int]`, `records(n) -> list[AuthorRecord]`, `team_best(n) -> AuthorRecord | None`, `baseline(n) -> float`, `load(n, slug: str | None = None) -> list[Sq]`, `try_save(n, squares, author: str, source: str) -> SaveResult`. Internally guarded by a `threading.RLock`.
  - `@dataclass class SubmissionReport: path: str; total_score: float; used_records: int; fallback: dict[int, str]`
  - `build_submission(store: RecordStore, out_path: Path) -> SubmissionReport`

- [ ] **Step 1: Write failing tests `tests/test_records.py`** (each uses a `tempfile.TemporaryDirectory` as `best_dir`, with `use_mpmath=False` unless noted)

- `test_slugify`: `"Wen W." → "wen-w"`, `"  Zhang_Z  " → "zhang_z"`, `"N. Nguyen" → "n-nguyen"`.
- `test_unusable_author_name` (Review Focus 5): `slugify("温伟")` raises `ValueError`. `try_save(5, n5, "温伟", "builder")` → `saved False`, `reason == BAD_AUTHOR`, no files written. Author `""` → `reason == NO_AUTHOR`.
- `test_save_beats_grid`: saving n5-diamond as `"Wen W."` → `saved`. Files `n0005/wen-w.csv` and `.json` exist. The json has keys `n, L, score, author, source, saved_at, certified, mpmath_version`. `team_best(5).slug == "wen-w"`.
- `test_reject_not_better`: saving the same layout again → `saved False`, and the reason starts with `"not better than current best L="`. Saving `grid_squares(5)` with no record → rejected (it doesn't beat the baseline `grid_L(5) = 3`).
- `test_reject_overlap`: "n3 one overlap" → `saved False`, `reason == "Squares 0 and 1 overlap (float check)"`.
- `test_only_own_file_written`: by hand, write a valid `n0005/zhang.csv`: the n5 diamond construction with gap 1e-5 instead of 1e-6, i.e. corners at `"2.2071167811865476"` and diamond center `"1.3535583905932738"`, so L ≈ 2.7071167811865476. Then `"Wen W."` saves a better one → `zhang.csv` is unchanged (same bytes), and `team_best(5).slug == "wen-w"`.
- `test_team_best_min_over_authors`: two authors' files by hand with different L → `team_best` is the smaller one, and `records(5)` lists both.
- `test_invalid_author_file_excluded`: a hand-written `n0005/bad.csv` with only 4 rows → `records` includes it with `valid False` and reason `"n=5: expected 5 rows, got 4"`. `team_best` ignores it. A missing `.json` → `author == slug`, `source == "?"`.
- `test_refresh_detects_external_change`: after the store is built, write a new author file (as a `git pull` would) → `refresh()` returns `True` and the new record appears. A second `refresh()` returns `False`.
- `test_verify_cache`: with `cache_path`, a second `RecordStore` on the same dir doesn't call `verify_layout` again for unchanged files (patch it and count calls). The cache is keyed by sha256 of the csv bytes plus a `use_mpmath` flag.
- `test_build_submission`: with only the n5 record present → the file has `sum(range(1,1001)) = 500500` rows plus a header. The n=5 rows equal the record's strings verbatim. n=2 rows equal `grid_squares(2)`. `used_records == 1`, `fallback[2] == "no record"`, and `abs(total_score - (sum(grid_score(n) for n != 5) + record.score)) < 1e-9`.

- [ ] **Step 2: Run tests and confirm they fail**

Run: `PY -m unittest tests.test_records -v`. Expected: FAIL.

- [ ] **Step 3: Implement `sqviz/records.py`**

- `refresh()`: scan `best_dir/n*/*.csv`. The signature is the set of `(path, mtime_ns, size)`. Re-verify only new or changed files. n comes from the folder name. A file whose parse has `file_error` or an issue for n, or a puzzle `n` that doesn't match the folder, is recorded as `valid False` with that text.
- `try_save` order: author empty → `NO_AUTHOR`; `slugify` fails → `BAD_AUTHOR`; `verify_layout` not ok → its reason; `verdict.L >= baseline(n) - 1e-12` → `f"not better than current best L={baseline:.10f}"`. Otherwise `write_csv` the squares, then write the json (`saved_at` = UTC ISO-8601 to seconds, e.g. `2026-11-16T20:15:03Z`), then `refresh()`.
- `build_submission`: for n in 1..1000, use the team best if its `L < grid_L(n) - 1e-12`. Otherwise use `grid_squares(n)`, with reason `"no record"` or `"record not better than grid"`. Write with `write_csv(out_path, …)`.

- [ ] **Step 4: Run tests and confirm they pass**

Run: `PY -m unittest tests.test_records -v`. Expected: PASS.

- [ ] **Step 5: Commit**

`git add sqviz/records.py tests/test_records.py && git commit -m "feat: per-author record store and submission builder"`

---

### Task 5: Results-folder watcher

**Files:**
- Create: `sqviz/watcher.py`, `tests/test_watcher.py`

**Interfaces:**
- Consumes: `parse_csv_file`, `ParsedFile`, `side_length`, `RecordStore`, `SaveResult`
- Produces:
  - `@dataclass class FileInfo: name: str; mtime: float; ns: list[int]; issues: dict[int, str]; file_error: str | None; ingest: dict[int, str]` with `to_json()`. `ingest` maps n → `"saved"` or the rejection reason, and holds only the n that were attempted.
  - `class ResultsWatcher(results_dir: Path, store: RecordStore, author: Callable[[], str])`. Methods: `poll() -> bool` (True if any file was added, changed or removed, or a record saved), `files() -> list[FileInfo]` (sorted by mtime desc), `parsed(name: str) -> ParsedFile` (KeyError if the name isn't a known file), `reingest_all() -> None`

- [ ] **Step 1: Write failing tests `tests/test_watcher.py`** (temp `results/` and `best/`; store with `use_mpmath=False`; `author=lambda: "Wen W."`)

- `test_unstable_file_not_ingested` (Review Focus 1): write the n5-diamond csv, then `poll()` → the file isn't yet in `files()` (first sighting). Without changing it, `poll()` again → listed, and `ingest[5] == "saved"`. Append a row (changes size), `poll()` → not re-processed on that poll. The next `poll()` → re-processed.
- `test_only_better_attempted`: a file with n=5 (diamond) and n=2 (grid) → after two polls, `ingest == {5: "saved"}`, because n=2 doesn't beat its baseline and is skipped before verification.
- `test_rejected_reason_recorded`: n=3 with an overlap but L < 2 isn't constructible, so use a hand-built n=2 pair at `["0.5","0.5","0"],["1.2","0.5","0.3"]` (L < 2, overlapping) → `ingest[2] == "Squares 0 and 1 overlap (float check)"`.
- `test_deleted_file_removed`: delete the file and `poll()` → it's gone from `files()`, and the record stays in `best/`.
- `test_no_author_then_reingest`: `author=lambda: ""` → `ingest[5] == "no author set"`. Switch the callable to return a name and call `reingest_all()` → `ingest[5] == "saved"`.
- `test_parsed_unknown_name`: `parsed("../x.csv")` raises `KeyError`.

- [ ] **Step 2: Run tests and confirm they fail**

Run: `PY -m unittest tests.test_watcher -v`. Expected: FAIL.

- [ ] **Step 3: Implement `sqviz/watcher.py`**

Only `*.csv` directly in `results_dir`. Keep `_seen[name] = (mtime_ns, size)` from the previous poll, and process a name only when its current stat equals `_seen[name]` and differs from the last processed stat. Ingest: for each n in `parsed.puzzles`, skip unless `side_length < store.baseline(n) - 1e-12`. Otherwise `store.try_save(n, sqs, author(), f"results/{name}")`, and record `"saved"` or the reason. Cache `ParsedFile` per name, keyed by processed stat.

- [ ] **Step 4: Run tests and confirm they pass**

Run: `PY -m unittest tests.test_watcher -v`. Expected: PASS.

- [ ] **Step 5: Commit**

`git add sqviz/watcher.py tests/test_watcher.py && git commit -m "feat: results folder watcher with stable-file ingest"`

---

### Task 6: HTTP server and JSON API

**Files:**
- Create: `sqviz/server.py`, `viewer.py`, `tests/test_server.py`, `viewer/index.html` (placeholder `<h1>Packing Viewer</h1>`, replaced in Task 8)

**Interfaces:**
- Consumes: everything above
- Produces: `class App(root: Path, author: str | None, use_mpmath: bool | None = None)` with `.store`, `.watcher`, `.counter: int`, `.author: str`, `.tick() -> None` (one poll + refresh; bumps the counter if anything changed). Also `make_handler(app: App) -> type[BaseHTTPRequestHandler]`, `resolve_author(root: Path, cli: str | None) -> str` (CLI → `git config user.name` with timeout 5 s → `""`), and `main(argv: list[str] | None = None) -> None`.

API. All JSON, all squares as `[[x_str, y_str, a_str], ...]`, errors as `{"error": text}` with status 400/404:

| Method & path | Response |
|---|---|
| `GET /api/state` | `{counter, author, author_slug (or null), mpmath: bool, mpmath_version, files: [FileInfo.to_json()]}` |
| `GET /api/file?name=X&n=N` | `{name, n, squares, issue (or null)}`. The name must be one of `watcher.files()` (else 404). Per-n only, so 500k-row files are never sent whole. |
| `GET /api/records` | `{author_slug, total_score, records: [{n, best: AuthorRecord or null, authors: [AuthorRecord]}]}` where `total_score = Σ_{n=1}^{1000}` (team-best score if better than grid, else `grid_score`) |
| `GET /api/record?n=N[&author=slug]` | `{n, slug, squares}` (404 if none) |
| `POST /api/check` `{n, squares}` | `Verdict.to_json()`. Strings are validated with `build_square` first; on failure → `{ok: false, reason}` |
| `POST /api/record` `{n, squares}` | `SaveResult.to_json()`, source `"builder"`, after the same `build_square` validation |
| `POST /api/author` `{name}` | sets `app.author`, calls `watcher.reingest_all()` → `{author, author_slug}`, or `{error: BAD_AUTHOR}` |
| `POST /api/submission` | `SubmissionReport` as JSON (fallback keys as strings) |
| `GET /<path>` | static file from `viewer/` only (resolved path must stay inside `viewer/`), else 404 |

- [ ] **Step 1: Write failing tests `tests/test_server.py`** (start `ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))` in a thread on a temp root containing a copy of `viewer/`; use `urllib.request`; `use_mpmath=False`)

- `test_state_and_file`: drop the n5 csv into `results/` and call `app.tick()` twice → `/api/state` lists the file with `ns == [5]`. `/api/file?name=…&n=5` returns the 5 verbatim string triples.
- `test_rejects_path_traversal` (Review Focus 3): `/api/file?name=../best/x.csv&n=5` → 404. `GET /../sqviz/server.py` and `GET /%2e%2e/sqviz/server.py` → 404.
- `test_check_and_save`: `POST /api/check` with the diamond → `ok true`. `POST /api/record` → `saved true`. A repeat → `saved false`.
- `test_check_rejects_non_decimal` (Review Focus 4): squares containing `"NaN"`, `"Infinity"`, `""`, `"1/2"` → `ok false`, and the reason contains `"not a decimal number"`.
- `test_author_endpoint`: `POST /api/author {"name":"温伟"}` → 400 with `BAD_AUTHOR`. `{"name":"Wen W."}` → `author_slug == "wen-w"`.
- `test_submission_endpoint`: `POST /api/submission` → `path` ends with `out/submission.csv` and the file exists.

- [ ] **Step 2: Run tests and confirm they fail**

Run: `PY -m unittest tests.test_server -v`. Expected: FAIL.

- [ ] **Step 3: Implement `sqviz/server.py` and `viewer.py`**

`main`: argparse `--port 8000 --root . --author --no-browser`. Create `results/`, `best/`, `out/`. `RecordStore(best, cache_path=out/".verify_cache.json")`. Try ports `port..port+9`. Run a daemon thread calling `app.tick()` every 2.0 s. Print `Packing Viewer on http://127.0.0.1:<port>  (exact check: on|off)`. `webbrowser.open` unless `--no-browser`. Handlers hold `app.lock` around store and watcher calls.

- [ ] **Step 4: Run tests and confirm they pass**

Run: `PY -m unittest tests.test_server -v`. Expected: PASS.

- [ ] **Step 5: Smoke run**

Run: `PY viewer.py --no-browser --port 8765` in the background, then `curl -s http://127.0.0.1:8765/api/state`. Expected: JSON with `"mpmath": true`. Stop the server.

- [ ] **Step 6: Commit**

`git add sqviz/server.py viewer.py viewer/index.html tests/test_server.py && git commit -m "feat: local HTTP server and JSON API"`

---

### Task 7: JS geometry and layout model (unit-tested with Node)

**Files:**
- Create: `viewer/geometry.js`, `viewer/model.js`, `tests/js/geometry.test.js`, `tests/js/model.test.js`

Each file is a plain script: `(function (root) { … root.SQ = root.SQ || {}; root.SQ.geom = api; if (typeof module !== 'undefined') module.exports = api; })(typeof window !== 'undefined' ? window : globalThis);` with the same pattern for `SQ.model`.

**Interfaces:**
- Produces `SQ.geom`:
  - `corners(x, y, a) -> [[x,y]×4]` (same order as Python)
  - `sideLength(sqs) -> number`, where `sqs` is an array of `{x, y, a}` numbers
  - `satFloat(p, q) -> 'separated'|'overlapping'|'undecided'`
  - `classify(sqs) -> {overlapping: [[i,j]], undecided: [[i,j]]}`: uniform grid on centers with cell `1.5`, checking the 3×3 neighboring cells, then the padded AABB test (`1e-7`), then `satFloat`. Pairs have `i<j` and are sorted lexicographically.
- Produces `SQ.model`. A square is `{x, y, a, xs, ys, as}`, where `xs`/`ys`/`as` are the verbatim strings, or `null` once that coordinate is edited:
  - `fromRows(rows) -> sqs`, `toRows(sqs) -> [[xs,ys,as]]` (`null` → `fmt(number)`)
  - `fmt(v: number) -> string`: `String(v)`, throws `Error('non-finite value')` for NaN/±Infinity
  - `snapAngle(a, stepDeg) -> number` (radians), `snapValue(v, step) -> number`, `displayDeg(a) -> number` in `[0, 90)`
  - `newGrid(n) -> sqs` (same placement as Python `grid_squares`), `centroid(sqs, ids) -> {x, y}`
  - `moveSel(sqs, ids, dx, dy) -> sqs`, `rotateSel(sqs, ids, dA, cx, cy) -> sqs`, `setField(sqs, ids, field: 'x'|'y'|'deg', value) -> sqs`, `addSquare(sqs) -> sqs`, `deleteSel(sqs, ids) -> sqs`. All are pure and return new arrays. Only the changed fields get `null` strings.
  - `class History { push(sqs); undo() -> sqs|null; redo() -> sqs|null; }`
  - `toCsv(sqs) -> string`: header `id,n,square_id,x,y,angle`, `n = sqs.length`, ids 0..n−1

- [ ] **Step 1: Write failing tests**

`tests/js/geometry.test.js` (`node:test` + `node:assert`; reads `viewer/fixtures/geometry_cases.json`, parsing strings with `Number`): every fixture pair and layout gives the same result as the Python tests (L to 1e-12, overlapping list, undecided count). Also: on 1000 random squares (seeded LCG, centers in [0,32]²), `classify` equals the brute-force all-pairs classification.

`tests/js/model.test.js`:
- `fmt rejects non-finite` (Review Focus 4): `fmt(NaN)` and `fmt(Infinity)` throw. `fmt(1e-7) === "1e-7"`, which matches the decimal regex.
- `verbatim strings survive untouched squares`: `toRows(fromRows(rows))` equals `rows` for the 50-digit string.
- `move nulls only x,y`: after `moveSel`, `xs`/`ys` are `null` and `as` is kept.
- `rotate group about centroid`: two squares at (0,0) and (2,0) rotated by π/2 about the centroid → (1,−1) and (1,1) to 1e-12, with each `a` increased by π/2.
- `snap`: `snapAngle(0.80, 15)` equals 45° in radians. `snapValue(1.337, 0.05) === 1.35` to 1e-12.
- `displayDeg(-0.1)` lies in [0, 90).
- `history`: push A, push B, `undo()` → A, `redo()` → B, push C after an undo clears redo.
- `addSquare` places the new square with no overlap against the existing layout (`SQ.geom.classify` shows no pair involving the new index).

- [ ] **Step 2: Run tests and confirm they fail**

Run: `node --test tests/js/`. Expected: FAIL.

- [ ] **Step 3: Implement `viewer/geometry.js` and `viewer/model.js`**

`addSquare`: center at `(bboxMaxX + 1.0, bboxMinY + 0.5)` of the current layout, angle 0, or `(0.5, 0.5)` if the layout is empty.

- [ ] **Step 4: Run tests and confirm they pass**

Run: `node --test tests/js/`. Expected: PASS.

- [ ] **Step 5: Commit**

`git add viewer/geometry.js viewer/model.js tests/js && git commit -m "feat: JS float geometry and layout model"`

---

### Task 8: Page shell — toolbar, view-only canvas, status line, records, polling

**Files:**
- Create/replace: `viewer/index.html`, `viewer/style.css`, `viewer/canvas.js` (render + view transform only in this task), `viewer/app.js`, `viewer/selftest.js`

**Interfaces:**
- Consumes: API (Task 6), `SQ.geom`, `SQ.model`
- Produces: `SQ.CanvasView(canvasEl)` with `.setLayout(sqs, report, selection: Set<number>)`, `.fit()`, `.worldToScreen(x,y)`, `.screenToWorld(px,py)`. The y-axis points up. The dashed tight bounding square is drawn from the layout's AABB, with side `L` anchored at (minX, minY). Squares are filled red for overlapping pairs, outlined amber for undecided pairs, and drawn neutral otherwise.

Behavior (spec §5.4, layout B):
- **Toolbar:** source `<select>`: each results file (newest first, "● new" when its mtime is newer than the last time the page saw it), `best (team)`, `builder`. n `<select>` lists the n's of the chosen source (`best` → `/api/records` ns). `Open CSV…` uses `<input type=file>`, parses client-side into a read-only source `local: <filename>`, with a minimal client CSV parse by column name. `Export CSV` / `Build submission` buttons. Snap and edit controls are added in Task 9.
- **Status line:** `L = 2.70711 · score 0.21068 · ✓ no overlap` or `✗ 2 overlapping (0,1) (3,4) …` (first 10 pairs + "and K more") `· ⚠ 3 near-contact`; then `· best for n=5: 2.70711 (Wen W., 2026-11-16, builder)`; then `· exact check: on|off`. If the server reports no author, a red "Set author name" link opens a `prompt()` and posts it to `/api/author`.
- **Side panel tabs:** `Square` (empty until Task 9) and `Records`: a table with n, best L (6 decimals), score (5 decimals), holder, date, source, your L, and a total Σ row. Clicking a row loads `best` for that n. A ▸ toggle on the row lists each author's file (L, valid, or ⚠ with the reason as a tooltip). Clicking an author loads that author's record via `/api/record?n=…&author=slug` as source `best: <slug>`.
- **Polling:** `GET /api/state` every 2000 ms. If the counter changed, refresh the file list and records. If the currently viewed results file's mtime changed, reload it, unless the builder has unsaved edits (Task 9 sets `app.dirty`), in which case show the banner "Source file changed — Reload?". Per-file ingest results are shown as a tooltip on the source option (e.g. `n=7: Squares 2 and 5 overlap (float check)`).
- **Export CSV:** `SQ.model.toCsv(current sqs)` → Blob download named `packing_n{n}.csv`.
- **Build submission:** POST, then an alert: `Wrote out/submission.csv · total score 412.37 · records used 37 · grid fallback 963`.
- **Selftest:** `index.html?selftest` loads `selftest.js`, which fetches the fixtures, runs `SQ.geom` on them, and replaces the page with a PASS/FAIL list.

- [ ] **Step 1: Implement the files above**

- [ ] **Step 2: Browser check with the preview tools**

Start `PY viewer.py --no-browser --port 8765`, then open `http://127.0.0.1:8765/?selftest` in the browser pane. Expected: all fixtures PASS. Copy the n5-diamond fixture CSV into `results/`. Within about 4 s it appears in the source list, the canvas shows 5 squares with the diamond, and the status line reads `L = 2.70711 · score 0.21068 · ✓ no overlap … exact check: on`. The Records tab shows n=5 held by the git user name. Export downloads a CSV that byte-matches the input rows (ids renumbered from 0).

- [ ] **Step 3: Commit**

`git add viewer && git commit -m "feat: viewer page with sources, status line, records tab and polling"`

---

### Task 9: Builder interactions

**Files:**
- Modify: `viewer/canvas.js` (interaction), `viewer/app.js` (builder controls, Square tab, save/check), `viewer/index.html`, `viewer/style.css`

**Interfaces:**
- Consumes: `SQ.model` edit functions and `History`, `SQ.geom.classify`, `POST /api/check`, `POST /api/record`
- Produces: the `app.dirty` flag, `true` after any builder edit since the last load or save

Behavior (spec §6.2):
- Any edit on a non-builder source first copies its squares into the `builder` source (strings kept) and switches the source picker to `builder`.
- **Select:** click hit-tests in square-local coordinates (`|u|, |v| ≤ 0.5`, topmost first). Shift-click toggles. Dragging on empty space draws a box, and squares whose centers fall inside are selected (shift adds to the selection).
- **Move:** dragging a selected square moves the selection. With grid snap on, the grabbed square's center snaps to multiples of the grid step and the others keep their offsets. Arrow keys nudge by the grid step (0.01 if snap is off). Shift+arrow moves ×10.
- **Rotate:** a circular handle 0.4 units outside the selection's top-right AABB corner. Dragging it rotates about the centroid (one square: its own center). With angle snap on, the grabbed square's absolute angle snaps to multiples of the step (default 15°).
- **Snap controls:** `θ step [15]°` + checkbox, `grid [0.05]` + checkbox, both on by default.
- **Square tab:** x, y, θ° inputs (θ shown via `displayDeg`, 6 decimals). With more than one selected, it shows `k squares` and the centroid x, y; editing them moves the group, and θ° applies a relative rotation to the group. Typed values are never snapped. Non-numeric input turns the field red and doesn't apply.
- **New grid** (asks for n), **Add**, **Delete** (Delete/Backspace keys too). **Undo/Redo**: Ctrl+Z / Ctrl+Y, with a history push before each drag starts and at each discrete edit.
- **Zoom/pan:** the wheel zooms around the cursor. Space+drag or middle-drag pans. A `Fit` button.
- **Live check:** the float-stage `classify` + `sideLength` run on every edit frame, and the status line updates.
- **Check exactly:** POST `/api/check` → the status line shows `exact: feasible` or the reason.
- **Save as record:** enabled when the local check shows no overlapping pairs and `L < best L − 1e-12` (or the grid L if there's no record). POST `/api/record` → on `saved`, set `app.dirty=false`, refresh the records and show `Saved as record (L=…)`; otherwise show the reason.

- [ ] **Step 1: Implement**

- [ ] **Step 2: Browser check with the preview tools**

On `http://127.0.0.1:8765/`, with source `builder`, click New grid, n=5 → L=3, and `⚠` near-contacts appear because the squares touch. Build the n=5 construction: move the four squares to the corners at 2.2071077811865476 by typing in the Square tab, then select square 4, type θ=45, x=y=1.3535538905932738. The status line should read `L = 2.70711 … ✓ no overlap`, and Save as record should be enabled. Click it and expect `Saved`. Ctrl+Z restores the previous position. Drag a square onto another: it turns red, and Save is disabled. Box-select 2 squares and rotate them by the handle: they rotate about the centroid in 15° steps. Then load a 1000-square layout (`grid_squares(1000)` written to `results/big.csv`) and drag one square. Expected: no visible lag (frame update under about 30 ms, checked in the console with `performance.now()` around `classify`).

- [ ] **Step 3: Commit**

`git add viewer && git commit -m "feat: builder editing — select, drag, rotate, snap, undo, save as record"`

---

### Task 10: Large-file check, README, full test run

**Files:**
- Create: `README.md`, `tests/make_grid_submission.py` (dev helper: writes `grid_squares(n)` for n=1..1000 into a given path)

- [ ] **Step 1: Write `README.md`**

Sections: what it is (1 paragraph) · run: `python viewer.py` (flags) · folders (`results/` watched, `best/` committed, `out/` ignored) · the record rule, including that a record must beat the team best and the grid · exact check (mpmath optional; without it, near-contact layouts aren't recorded) · Kaggle facts the tool follows (link to spec §3), including "leave tiny positive gaps at rotated contacts" · tests: `python -m unittest discover -s tests -v` and `node --test tests/js/` (dev only) · attribution for the certified-stage port (Apache-2.0).

- [ ] **Step 2: 500k-row performance check**

Run: `PY tests/make_grid_submission.py results/grid_all.csv` with the server running. Expected: the file appears in the source list within about 6 s (two polls + parse), no records are written (grid never beats the baseline), and `/api/file?...&n=1000` responds in under 1 s. Record the measured times in the commit message. If parsing takes more than 10 s, measure where the time goes before changing anything.

- [ ] **Step 3: Full test run**

Run: `PY -m unittest discover -s tests -v` and `node --test tests/js/`. Expected: all PASS, with 0 skipped in `wenwg`.

- [ ] **Step 4: Commit**

`git add README.md tests/make_grid_submission.py && git commit -m "docs: README and large-file check"`
