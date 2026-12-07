"""Independent verification + comparison of out/v3_cold100 against reference and best known."""
import json, math, sys, subprocess, collections
from pathlib import Path
sys.path.insert(0, ".")
from sqviz.packing_io import parse_csv_file
from sqviz.verify import verify_layout

OUT = Path("out/v3_cold100"); VD = Path("verification/v3_cold100")
PY = r"C:\Users\wwg20\anaconda3\envs\sqinsq\python.exe"

def verdicts(path):
    pf = parse_csv_file(Path(path))
    res = {}
    for n in range(1, 101):
        sq = pf.puzzles.get(n)
        if sq is None: res[n] = ("missing", None, 0); continue
        v = verify_layout(n, sq, use_mpmath=True)
        res[n] = ("ok" if v.ok else "REJ:" + v.reason, v.L if v.ok else None, len(sq))
    return res, pf.issues

def sc(n, L): return L / math.sqrt(n) - 1
grid = {n: math.isqrt(n) if math.isqrt(n)**2 == n else math.isqrt(n) + 1 for n in range(1, 101)}

run, issues = verdicts(OUT / "submission.csv")
ref, _ = verdicts("results/reference_n1_100.csv")
bk = {int(k): v for k, v in json.load(open("data/best_known.json")).items()}
S = json.load(open(OUT / "summary.json"))
src = {r["n"]: r["source"] for r in S["per_n"]}
R = []
def w(s=""): R.append(s)

# step 2
probs = []
for n in range(1, 101):
    st, L, cnt = run[n]
    if st != "ok": probs.append(f"n={n}: {st}")
    elif cnt != n: probs.append(f"n={n}: {cnt} squares")
    elif L > grid[n] + 1e-12: probs.append(f"n={n}: L {L} above grid")
    elif L < math.sqrt(n) - 1e-7: probs.append(f"n={n}: L below sqrt(n)")
if issues: probs.append(f"parse issues: {issues}")
Lr = {n: run[n][1] for n in run if run[n][1] is not None}
tot_run = sum(sc(n, Lr[n]) for n in Lr)
tot_ref = sum(sc(n, ref[n][1]) for n in range(1, 101))
tot_bk = sum(sc(n, bk[n]) for n in range(1, 101))
tot_grid = sum(sc(n, grid[n]) for n in range(1, 101))
cli = subprocess.run([PY, "-m", "sqrelay", "score", str(OUT / "submission.csv")], capture_output=True, text=True).stdout.strip()
(VD / "cli_score.txt").write_text(cli)
w("# Cold-start reproduction n=1..100 (seed 2, 6 workers, 60 min)\n")
w("## 1. Independent verification\n")
w(f"- puzzles present: {sum(1 for n in run if run[n][0] != 'missing')}/100; problems: {probs or 'none'}")
w(f"- my total (verify_layout, mpmath): {tot_run:.9f}")
w(f"- summary.json total_score: {S['total_score']:.9f}  (|diff| = {abs(tot_run - S['total_score']):.2e})")
w(f"- `python -m sqrelay score`: `{cli.splitlines()[0] if cli else ''}`")
w(f"- summary elapsed_seconds: {S['elapsed_seconds']}\n")

# step 3
cls = {}
w("## 2. Per-n table (non-square n)\n")
w("| n | grid | run L | ref L | best-known L | run-ref | class | source |")
w("|---|---|---|---|---|---|---|---|")
flag = []
for n in range(1, 101):
    if math.isqrt(n)**2 == n: continue
    g, a, b, c = grid[n], Lr[n], ref[n][1], bk[n]
    d = a - b
    at_grid_run, at_grid_ref = a > g - 1e-9, b > g - 1e-9
    if at_grid_run and at_grid_ref: c_ = "grid both"
    elif abs(d) <= 1e-6: c_ = "matches"
    elif d > 0: c_ = "worse"
    else: c_ = "better"
    if a < c - 1e-7: flag.append((n, a, c))
    cls[n] = c_
    w(f"| {n} | {g} | {a:.9f} | {b:.9f} | {c:.9f} | {d:+.2e} | {c_} | {src[n]} |")
w("")
cnt = collections.Counter(cls.values())
w("Class counts: " + ", ".join(f"{k}={v}" for k, v in sorted(cnt.items())) + "\n")
w("**RUN BELOW BEST KNOWN by >1e-7:** " + (str(flag) if flag else "none") + "\n")

# step 4
w("## 3. Totals\n")
w("| set | score over n=1..100 |\n|---|---|")
for nm, t in [("grid", tot_grid), ("run", tot_run), ("reference", tot_ref), ("best known", tot_bk)]:
    w(f"| {nm} | {t:.6f} |")
w(f"\nFraction (grid-run)/(grid-ref) = {(tot_grid - tot_run) / (tot_grid - tot_ref):.4f}; "
  f"vs best known: {(tot_grid - tot_run) / (tot_grid - tot_bk):.4f}\n")
w("| block k | n range | grid | run | ref | best known | (grid-run)/(grid-ref) |\n|---|---|---|---|---|---|---|")
for k in range(1, 11):
    ns = [n for n in range(1, 101) if grid[n] == k]
    g = sum(sc(n, grid[n]) for n in ns); r_ = sum(sc(n, Lr[n]) for n in ns)
    f_ = sum(sc(n, ref[n][1]) for n in ns); b_ = sum(sc(n, bk[n]) for n in ns)
    fr = f"{(g - r_) / (g - f_):.3f}" if g - f_ > 1e-12 else "n/a"
    w(f"| {k} | {ns[0]}-{ns[-1]} | {g:.6f} | {r_:.6f} | {f_:.6f} | {b_:.6f} | {fr} |")
w("")

# step 5
w("## 4. Phases and relay events\n")
w("| phase | seconds | total after | n below grid |\n|---|---|---|---|")
for p in S["phases"]: w(f"| {p['phase']} | {p['seconds']} | {p['total']:.6f} | {p['n_below_grid']} |")
w(f"\n(total at 'start' = grid {S['grid_score']:.6f}; final {S['total_score']:.6f})\n")
ev = [json.loads(l) for l in open(OUT / "log.jsonl") if l.strip()]
imps = [e for e in ev if e["event"] == "improve"]
def stage(how):
    for key in ("hop", "seed", "loose_kick", "kick", "polish"):
        if how.startswith(key): return key
    return "other:" + how
c2 = collections.Counter(stage(e["how"]) for e in imps)
w(f"improve events: {len(imps)}; per stage keyword: {dict(c2)}\n")
w("| t | n | L_before | L | gain | how |\n|---|---|---|---|---|---|")
for e in imps:
    w(f"| {e['t']} | {e['n']} | {e['L_before']:.9f} | {e['L']:.9f} | {e['L_before'] - e['L']:.2e} | {e['how']} |")
w("")
errs = [e for e in ev if e["event"] in ("slice_error", "certify_failed")]
w("slice_error / certify_failed events (verbatim):\n")
w("```\n" + ("\n".join(json.dumps(e) for e in errs) if errs else "none") + "\n```\n")
done = [e for e in ev if e["event"] == "done"]
w(f"done event: {done}\n")

# step 6
w("## 5. Hard n\n\n| n | grid | run | ref | best known | run-ref | source |\n|---|---|---|---|---|---|---|")
for n in (29, 41, 55, 71, 83, 68):
    w(f"| {n} | {grid[n]} | {Lr[n]:.9f} | {ref[n][1]:.9f} | {bk[n]:.9f} | {Lr[n] - ref[n][1]:+.2e} | {src[n]} |")
w("")
# frontier events: improvements from grid
fr_ev = [e for e in imps if e["L_before"] >= grid[e["n"]] - 1e-9]
w("Relay improvements whose L_before was at the grid side (left the grid during relay): "
  + (", ".join(f"n={e['n']} ({e['how']})" for e in fr_ev) if fr_ev else "none") + "\n")
# which n were left on grid after the structure/closure/polish phases - from source strings
rel = [n for n in range(1, 101) if src[n].startswith("relay")]
w(f"n whose final source is relay:*: {rel}\n")

# step 7
w("## 6. Structure checks\n")
viol = []
for k in range(3, 11):
    ns = [n for n in range(1, 101) if (k - 1)**2 < n < k * k]
    on = [n for n in ns if Lr[n] > k - 1e-9]
    seg = ns[len(ns) - len(on):] if on else []
    ok = on == seg
    w(f"- block k={k} ({ns[0]}..{ns[-1]}): on grid = {on}; top segment: {ok}")
    if not ok: viol.append(k)
mono = [(n, Lr[n], Lr[n + 1]) for n in range(1, 100) if Lr[n] > Lr[n + 1] + 1e-12]
w(f"\nTop-segment violations: {viol or 'none'}")
w(f"Monotonicity violations (L_n > L_(n+1)): {mono or 'none'}")
# also reference
mref = [(n, ref[n][1], ref[n + 1][1]) for n in range(1, 100) if ref[n][1] > ref[n + 1][1] + 1e-12]
w(f"(reference monotonicity violations for comparison: {mref or 'none'})")
(VD / "REPORT.md").write_text("\n".join(R), encoding="utf-8")
print("\n".join(R[:12]), "\n", dict(cnt), "\n", tot_run, tot_ref, tot_bk, tot_grid)
