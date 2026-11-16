# Packing Viewer — Design

Date: 2026-11-16
Context: IE 8531 Course Project 2 (Squares in Squares), Team 2. Kaggle competition
`squares-in-squares`.

## 1. Intent

An interactive tool to **look at** packings of n unit squares in a square container:
the layout, whether squares overlap, and the container side L. It has two uses:

1. **Builder** for small cases (n = 2, 3, 5, 10, 11, ...): place, drag and rotate squares by
   hand to explore constructions before writing any IP or heuristic code.
2. **Visualizer** for computed results: solvers (any language, any teammate) write
   Kaggle-format CSVs into a folder, and the tool shows them automatically.

For every n it keeps the **smallest L achieved so far** (overlap-free layouts only), shared
across the team through Git.

The tool **does not optimize or solve anything**. It shows, checks and records.

## 2. Goals, non-goals, anti-goals

**Goals**
- Read Kaggle-format CSVs (any subset of n = 1..1000, up to ~500k rows) and render any n.
- Live L, score `L/√n − 1`, and overlap status while editing.
- Drag, rotate, multi-select, snapping, and exact numeric entry of x / y / θ.
- Pick up solver output automatically from a watched `results/` folder.
- Per-n best-L records stored as files, safe to share via Git with no merge conflicts across different n.
- Export the current layout as a Kaggle CSV. Build a full `submission.csv` from the records.
- Simple to run for teammates: no installs beyond Python 3. mpmath is optional and enables
  the exact Kaggle check (§6.5).

**Non-goals**
- No optimization, LP squeeze, local search, or snap-to-contact.
- No multi-user live server, accounts or auth. Sharing is through Git.
- No Kaggle API integration (no auto-submit).

**Anti-goals** (failure even if it "works")
- The tool calls a layout overlap-free when Kaggle would reject it. Validity must match the
  Kaggle check.
- A record silently lost because a solver overwrote its output file.
- Teammates hitting Git merge conflicts when they improve different n.
- Needing pip installs, Node, or a build step to run it. (mpmath only adds the exact check.)

## 3. Problem facts the tool must respect

From the course PDF and the Kaggle Overview/Data pages (read 2026-11-16):

- CSV header is exactly `id,n,square_id,x,y,angle`.
  - `id`: row index 0..rows−1. `n`: puzzle 1..1000. `square_id`: 0..n−1.
  - `x`, `y`: **center** of the unit square. `angle`: rotation in **radians**.
  - Values are plain decimal literals, optionally in scientific notation.
  - Partial files are allowed. A missing puzzle scores as the grid packing with side ⌈√n⌉.
- L is **not** in the file. It is computed from the squares:
  `L = max(max_i xmax_i − min_i xmin_i, max_i ymax_i − min_i ymin_i)`, where a unit square at
  angle θ has half-extent `h(θ) = 0.5·(|cos θ| + |sin θ|)` in both x and y.
- Score per n: `max(0, L/√n − 1)`. Leaderboard score is the sum over n = 1..1000.

**Kaggle metric notebook** (`kaggle.com/code/metric/squares-in-squares`, v20, read 2026-11-16).
This replaces the PDF's "SAT tolerance 1e-9", which the actual metric does not use:
- **Per-n independence:** each n is scored separately. A bad n (wrong row count, square_ids
  not exactly 0..n−1, unparseable value, overlap) gets the grid score `⌈√n⌉/√n − 1` and does
  not affect other n. The `id` column is ignored.
- **Value limits:** values must match `^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$`, ≤ 100 chars.
  |x|, |y| ≤ 1e4. |angle| ≤ 100 rad. **There is no [0, π/2) requirement**; angle is reduced
  mod 2π internally.
- **L** is measured from the **submitted decimal strings** at 60 digits (mpmath), relative to
  square 0's center. A result with L < √n − 1e-7 is rejected.
- **Overlap, two stages:**
  1. *Float stage:* AABB sort-and-sweep (pad 1e-7) finds candidate pairs. A float SAT on the 4
     edge normals gives the per-axis overlap `o = min(max1,max2) − max(min1,min2)`. Any axis
     with `o < −1e-8` → **separated**. Otherwise, if min over axes of `o` is `> 1e-8` →
     **overlapping** (rejected). Otherwise → **undecided**.
  2. *Certified stage* (undecided pairs only): the same SAT in mpmath interval arithmetic from
     the decimal strings at 50 → 100 → 200 → 500 digits. The pair is separated only if some
     axis is *certified* to have overlap ≤ 0. If it is certified > 0 on all axes it overlaps.
     If it is still undecided at 500 digits it is **rejected**.
- **Consequence for contacts:** an exact touch (overlap exactly 0) passes only if it can be
  certified, which is typical for axis-aligned squares with exact decimals. A rotated contact
  whose true overlap is +1e-30 because of rounding (e.g. 45° written as a truncated π/4) is
  **rejected**. Practical layouts therefore leave tiny positive gaps at rotated contacts.
- **Consequence for precision:** feasibility of near-contacts depends on the exact decimal
  strings, not on a double. Rounding a 50-digit value to a double and re-printing it can turn
  a certified-separated pair into an overlapping one.

**Tool rules derived from this** (replace the earlier "θ reduced to [0, π/2)" call, which
would have rewritten valid digits):
- **Strings are preserved verbatim.** Squares loaded from any CSV keep their original x / y /
  angle strings. Records and `submission.csv` write those strings unchanged. Only a square
  the user edits in the builder gets new strings, written with `repr(float)` (shortest
  round-trip, ≤ 17 significant digits).
- **No angle normalization in files.** The display shows θ mod 90° in degrees. Files keep the
  original angle string (edited squares: the edited radians value).
- The tool applies the same validation as `_validate_puzzle` / `_build_squares` (row count,
  ids, regex, magnitude limits, L ≥ √n − 1e-7) and shows the same reason texts.

## 4. Approaches considered

| Decision | Options | Picked | Why |
|---|---|---|---|
| How results reach the tool | **A. Watched `results/` folder** · B. Python `show()` push API | **A** | Any language or teammate can write a CSV. Solvers stay decoupled from the tool. A `show()` helper can later just write into the folder. |
| Tech stack | **Python stdlib server + plain HTML/JS** · Streamlit/Dash · Jupyter widget | **stdlib + HTML/JS** | Teammates install nothing. Streamlit/Dash need installs and handle drag/rotate poorly. A Jupyter widget only works inside notebooks. |
| Screen layout | A. three panes · **B. toolbar + big canvas + side panel** · C. two pages (records → canvas) | **B** (user's pick) | Largest canvas, which matters for large n. Records stay one tab away. |
| Edit precision | 1. drag + numeric fields · **2. + angle/grid snapping** · 3. + snap-to-contact | **2** (user's pick) | Exact constructions are easy. Option 3 drifts toward solving, which is a non-goal. |
| Record storage | single `records.csv` · one file pair per n (+ conflict detection/fix) · **one file pair per n per author** | **per n per author** (user's pick) | Each person only writes their own files, so Git never conflicts. The team best is the minimum over authors. Costs more small files (≤ 3 per n). |

## 5. Architecture

```
solver (any language) ──writes──▶ results/*.csv
                                      │  server polls mtimes (~2 s)
                                      ▼
   viewer.py (stdlib HTTP server) ── validates, updates ──▶ best/nNNNN/<author>.csv + .json
          ▲  JSON API                                            │
          ▼                                                      ▼
   viewer/index.html + app.js (browser) ── "Build submission" ─▶ out/submission.csv
```

### 5.1 Files and folders (project root `D:\Files\SqInSq`)

```
viewer.py              # entry point: python viewer.py [--port 8000] [--root .]
viewer/                # static page: index.html, app.js, style.css
geometry.py            # L, half-extent, SAT overlap, broad-phase grid (pure Python, stdlib)
results/               # WATCHED. Solvers drop Kaggle CSVs here.
best/                  # records, committed to Git; one folder per n, one file pair per author
  n0005/
    wen.csv            #   Kaggle-format layout for n=5 (ids 0..n−1), wen's best
    wen.json           #   {"n":5,"L":2.70710678,"score":...,"author":"Wen W.","source":"results/run3.csv" | "builder","saved_at":"ISO-8601"}
    zhang.csv / .json  #   another teammate's best for n=5 (if any)
out/submission.csv     # written by "Build submission" (out/ is git-ignored)
tests/                 # unittest for geometry + CSV I/O
```

- `viewer.py` opens the browser on start (`webbrowser.open`). It binds to 127.0.0.1 only.
- Whether `results/` is committed to Git is the team's choice. `best/` is meant to be committed.
  `.superpowers/` (brainstorm mockups) goes in `.gitignore`.

### 5.2 Server responsibilities (Python stdlib, + optional mpmath per §6.5)

- Serve static files from `viewer/`.
- **Watch** `results/`: poll file mtimes every ~2 s. On a new or changed CSV:
  1. Parse it. Group rows by n. Record per-n parse problems (bad numbers, wrong square count,
     duplicate square_id) and skip those n for records.
  2. For each n, compute L (cheap). **Only if** L < team best L − 1e-12 (§6.3), run the full
     overlap check. If it is overlap-free, write `best/nNNNN/<author-slug>.csv` + `.json`
     (source = file path, author = configured author). Files of other authors are never
     written or deleted.
  3. Bump a change counter so the page can refresh its file list and records.
- **Author name:** `git config user.name` via `subprocess`. If unavailable, use a `--author`
  flag. The page can also set it. The file name uses a slug (lowercase, `[a-z0-9_-]` only,
  e.g. "Wen W." → `wen-w`). The full name goes in the json. If no author is set, records are
  not written and the page asks for a name. This stops anonymous files from piling up.
- **Record writes from the builder:** recompute L and re-run the overlap check server-side.
  Never trust numbers from the client. Reject if it overlaps or is not better.
- **Build submission:** for n = 1..1000, take the team-best record if present **and** it re-validates
  (exactly n squares, overlap-free, L < ⌈√n⌉). Otherwise use the ⌈√n⌉ grid packing (row-major,
  axis-aligned, centers at k+0.5). Report how many n fell back and why. Write the file with
  ids 0..rows−1 in n order, x / y / angle strings copied verbatim from the record files (§3).
  *Builder's call:* output goes to `out/submission.csv`. `out/` is in `.gitignore`, because the
  file is regenerated from records and would conflict on every teammate's commit.
- Records are always re-derived from the layout files. The `.json` is metadata only. On
  startup, and whenever `best/` changes (e.g. after a `git pull`), recompute L from each
  `best/nNNNN/*.csv`. A file that overlaps, has the wrong square count, or doesn't parse is
  flagged and excluded. **Team best for n** = the smallest L among valid author files.

### 5.3 JSON API (names are a suggestion)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/state` | change counter, author, list of result files (name, mtime, n's present) |
| GET | `/api/file?name=…` | parsed squares for a file: `{n: [[x,y,angle],...]}` plus parse issues |
| GET | `/api/records` | per-n: team best (L, score, author, source, saved_at) + each author's L + flags |
| GET | `/api/record?n=…&author=…` | layout for a record (author omitted → team best) |
| POST | `/api/record` | `{n, squares}` from the builder. The server validates and saves. |
| POST | `/api/submission` | build `submission.csv`. Returns its path, total score, and the count of grid-fallback n. |

Large files: send one file's parsed data on demand, or per n (`/api/file?name=…&n=…`) if
whole-file transfer is too slow. The builder decides after measuring a 500k-row file.

### 5.4 Page (layout B)

```
┌ toolbar ─────────────────────────────────────────────────────────────────────────┐
│ n [5▾]  source [results/run3.csv ▾ | best | builder]  Open CSV…                  │
│ snap θ [15°] ☑  grid [0.05] ☑   New grid · Add · Delete   Export CSV   Save as   │
│ record   Build submission                                                         │
├──────────────────────────────────────────────────────────┬───────────────────────┤
│ L = 2.70711 · score 0.21068 · ✓ no overlap ·               │ [Square] | Records    │
│ best for n=5: 2.70711 (Wen, 2026-11-16, builder)           │ selected: 1 square    │
│                                                            │ x [1.353553]          │
│                canvas (y up, dashed bounding square)       │ y [1.353553]          │
│                                                            │ θ° [45]               │
└──────────────────────────────────────────────────────────┴───────────────────────┘
```

- **Toolbar:** n picker (lists n's in the current source). Source picker: any file in
  `results/`, `best`, or the current builder layout. "Open CSV…" loads a local file from
  anywhere through a browser file picker, read-only, so it doesn't touch records. Snap
  settings. Builder actions. Export. Save as record. Build submission.
- **Status line:** L, score, overlap verdict with the overlapping pairs listed (truncated for
  large n, with a count), and the best record for this n.
- **Side panel, Square tab:** x, y, θ (degrees in the UI, radians in files) for the
  selection. With multiple squares selected it shows the count and the group centroid.
  Editing moves or rotates the group.
- **Side panel, Records tab:** table of n, team-best L, score, holder (author), date, source,
  plus a column for your own L on that n. Click a row to open the team best for that n. The
  source picker can also open any one author's record for that n. Shows the total score Σ over n = 1..1000, using the grid value for
  missing n.
- **Auto-refresh:** the page polls `/api/state` every ~2 s. If the currently shown file
  changed, re-render it, unless the user has unsaved edits, in which case show a "file
  changed — reload?" notice. A small "● new" badge appears on newly changed files.

## 6. Behavior details

### 6.1 Geometry (identical in Python and JS)
- Corners of square i: center ± rotated (±0.5, ±0.5).
- **Overlap test, float stage:** identical to Kaggle's float stage (§3): per-axis overlap `o`,
  separated if some `o < −1e-8`, overlapping if min `o > 1e-8`, otherwise **undecided**.
- **Display:** overlapping pairs are filled red. Undecided pairs ("near contact") are outlined
  amber, because Kaggle will decide them by exact arithmetic and they may fail. The status
  line counts both, e.g. `✗ 2 overlapping · ⚠ 3 near-contact`.
- **Certified stage:** see §6.5 (optional mpmath).
- **Broad phase:** uniform grid with cell size ~1.5 (≥ the square's diameter √2), so each
  square is tested only against squares in neighboring cells. Needed for n ≈ 1000 during
  drags.
- **Cross-check:** a shared fixture file of test cases (JSON) is checked by both the Python
  unittests and a JS self-test (e.g. `?selftest` on the page). The two implementations must
  agree.

### 6.2 Editing
- **Select:** click a square. Shift-click toggles it in or out of the selection. Drag on
  empty space draws a selection box.
- **Move:** drag a selected square to move the whole selection. Arrow keys nudge by the grid
  step (or 0.01 when grid snap is off).
- **Rotate:** drag a rotation handle on the selection (a single square rotates about its
  center, a group about the group centroid), or type θ.
- **Snapping (option 2):** while dragging, θ snaps to multiples of the chosen step (default
  15°) and positions snap to the chosen grid (default 0.05). For a group, the dragged
  square's center snaps and the others keep their offsets. Either snap can be toggled off.
  Typed values are never snapped.
- **New grid:** n squares in the ⌈√n⌉ grid. **Add:** append a square at a free spot beside
  the container. **Delete:** remove the selection.
- **Undo/redo:** Ctrl+Z / Ctrl+Y, unlimited within the session.
- **Zoom/pan:** mouse wheel zooms around the cursor. Space+drag or middle-drag pans. "Fit"
  button.
- **Builder n:** the builder's n is the number of squares on the canvas. Editing a loaded
  result copies it into the builder first. Source files are never modified.
- Overlapping squares are filled red, others neutral. The selection is outlined.

### 6.3 Records
- A record is written only for an **overlap-free** layout with **exactly n squares** and L
  strictly smaller than the **team best** for that n (margin 1e-12). The new layout always
  goes into the current author's own file pair, `best/nNNNN/<slug>.*`, replacing that
  author's previous one. *Builder's call:* comparing against the team best rather than your
  own best means files are written only when the team actually gains. When no record exists,
  the baseline is the grid value ⌈√n⌉, so a layout must beat the grid to count. For perfect
  squares n = k², nothing beats the grid, and Build submission simply uses the grid.
- Results folder: automatic (§5.2). Builder: only via "Save as record", which is enabled only
  when the layout is valid and beats the team best.
- Git history keeps older versions of each author's file. Because each person writes only
  their own files, `git pull` never conflicts on `best/` (unless one person commits from two
  machines without pulling).

### 6.4 Export
- **Export CSV:** downloads the current layout through the browser as a Kaggle CSV for that
  single n (ids 0..n−1). The file can be dropped into `results/` or merged later.
- **Build submission:** §5.2.

### 6.5 Certified check — optional mpmath (user's pick)
- `geometry.py` tries `import mpmath`. **If available**, the server runs Kaggle's certified
  stage for undecided pairs, ported from the metric notebook (Apache-2.0, attribution in a
  header comment). That covers the interval SAT, escalation 50/100/200/500 digits, the
  `working_dps` handling of both `mp` and `iv` precision, and the endpoint-wise
  `iv_min`/`iv_max`. It also measures L with 60-digit mpmath from the strings, as the metric
  does.
- **If not available**, the server works with the float stage only. Any layout that still has
  undecided pairs is **not** saved as a record and is **not** used by Build submission (grid
  fallback). The UI shows "near-contact pairs need mpmath to certify: `pip install mpmath`".
  Layouts with no undecided pairs are saved normally. Viewing and editing are unaffected.
- The page shows whether certification is active (e.g. "exact check: on/off" in the status
  line). The browser never runs the certified stage. It shows the float-stage classification
  live and asks the server for a certified verdict on demand ("Check exactly" button,
  plus automatically on Save as record).
- A record's `.json` stores `"certified": true/false` and the mpmath version used.
- Both the record rule (§6.3) and Build submission use the **final** verdict. Overlapping or
  undecided-without-mpmath → rejected.

## 7. Verification expectations
- Python unittests: half-extent / L for θ = 0, 45°; n=5 diamond (L = 2 + 1/√2,
  overlap-free); n=9 grid (L = 3); a pair overlapping by 1e-6 (float stage: overlapping); a
  pair 1e-6 apart (separated); a pair overlapping or apart by 1e-10 (float stage: undecided);
  the metric's own doctest cases; CSV round-trip that keeps strings verbatim, including
  scientific notation and 50-digit values; validation reasons matching the metric; submission builder with grid fallback; the record rule (worse or
  overlapping layouts are rejected, only the current author's file is written, team best =
  min over authors, an invalid author file is excluded); with mpmath: a 45° contact
  written with truncated π/4 and true overlap > 0 is rejected, and an exact axis-aligned touch
  is accepted; without mpmath: an undecided layout is not saved.
- JS self-test runs the same fixtures.
- Manual check: load a 500k-row CSV (generate a grid submission for all n) and confirm load
  time and drag smoothness at n = 1000.

## 8. Left to the builder
- Canvas 2D vs SVG rendering. Exact visuals and colors.
- Exact API shapes and the polling interval.
- Whether large files are sent whole or per n.
- File-watch implementation details (polling is assumed, since there are no deps).
- Default port, and behavior if the port is busy.
