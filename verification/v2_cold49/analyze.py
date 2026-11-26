"""Independent verification of out/v2_cold49 (run from worktree root)."""
import csv, json, math, subprocess, sys
from pathlib import Path
from sqviz.packing_io import parse_csv_file
from sqviz.verify import verify_layout

OUT = Path("out/v2_cold49")
NMAX = 49
lines = []
def P(s=""):
    print(s); lines.append(s)

def grid_L(n):
    return math.ceil(math.sqrt(n) - 1e-12) if math.isqrt(n) ** 2 != n else math.isqrt(n)
def score(n, L): return L / math.sqrt(n) - 1

# ---- step 2: independent verification
pf = parse_csv_file(OUT / "submission.csv")
P(f"file_error={pf.file_error} issues={pf.issues}")
run = {}
problems = []
for n in range(1, NMAX + 1):
    if n not in pf.puzzles:
        problems.append(f"n={n} missing"); continue
    sq = pf.puzzles[n]
    if len(sq) != n: problems.append(f"n={n} has {len(sq)} squares")
    v = verify_layout(n, sq, use_mpmath=True)
    if not v.ok: problems.append(f"n={n} rejected: {v.reason}")
    if v.L > grid_L(n) + 1e-12: problems.append(f"n={n} L={v.L} > grid")
    if v.L < math.sqrt(n) - 1e-7: problems.append(f"n={n} L={v.L} < sqrt(n)")
    run[n] = v.L
extra = sorted(set(pf.puzzles) - set(range(1, NMAX + 1)))
P(f"puzzles present: {len(pf.puzzles)}, extra n: {extra}; problems: {problems or 'none'}")
my_total = sum(score(n, run[n]) for n in range(1, NMAX + 1))
summ = json.loads((OUT / "summary.json").read_text())
P(f"my total = {my_total:.12f}; summary total_score = {summ['total_score']:.12f}; diff = {abs(my_total - summ['total_score']):.2e}")
r = subprocess.run([sys.executable, "-m", "sqrelay", "score", str(OUT / "submission.csv")], capture_output=True, text=True)
P("`sqrelay score` output: " + (r.stdout + r.stderr).strip().replace("\n", " | "))

# ---- reference
ref_pf = parse_csv_file("results/reference_n1_100.csv")
ref = {}
for n in range(1, NMAX + 1):
    v = verify_layout(n, ref_pf.puzzles[n], use_mpmath=True)
    assert v.ok, (n, v.reason)
    ref[n] = v.L
bk = {int(k): v for k, v in json.load(open("data/best_known.json")).items()}
src = {r_["n"]: r_["source"] for r_ in summ["per_n"]}

# ---- step 3
P("\n## Per-n table (non-square n)\n")
P("| n | grid | run L | ref L | best-known L | run-ref | run-bk | class | source |")
P("|---|---|---|---|---|---|---|---|---|")
cls = {"match": [], "worse": [], "better": [], "grid_both": []}
flag = []
for n in range(1, NMAX + 1):
    if math.isqrt(n) ** 2 == n: continue
    g = grid_L(n); d = run[n] - ref[n]
    if run[n] >= g - 1e-9 and ref[n] >= g - 1e-9: c = "grid_both"
    elif abs(d) <= 1e-6: c = "match"
    elif d > 0: c = "worse"
    else: c = "better"
    cls[c].append(n)
    if run[n] < bk[n] - 1e-7: flag.append(n)
    P(f"| {n} | {g} | {run[n]:.9f} | {ref[n]:.9f} | {bk[n]:.9f} | {d:+.3e} | {run[n]-bk[n]:+.3e} | {c} | {src[n]} |")
P("\nClass counts: " + ", ".join(f"{k}={len(v)} {v}" for k, v in cls.items()))
P("BELOW BEST-KNOWN by >1e-7: " + (str(flag) if flag else "none"))
sq_ns = [n for n in range(1, NMAX + 1) if math.isqrt(n) ** 2 == n]
P(f"Square n (trivial) run L == k check: " + str(all(abs(run[n] - math.isqrt(n)) < 1e-9 for n in sq_ns)))

# ---- step 4
tot = lambda f: sum(score(n, f(n)) for n in range(1, NMAX + 1))
tg, tr, tref, tbk = tot(grid_L), tot(lambda n: run[n]), tot(lambda n: ref[n]), tot(lambda n: bk[n])
P("\n## Totals n=1..49\n")
P(f"| grid | run | reference | best known |\n|---|---|---|---|\n| {tg:.6f} | {tr:.6f} | {tref:.6f} | {tbk:.6f} |")
P(f"\nfraction (grid-run)/(grid-ref) = {(tg-tr)/(tg-tref):.4f}; (grid-run)/(grid-bk) = {(tg-tr)/(tg-tbk):.4f}; run-ref = {tr-tref:+.6f}; run-bk = {tr-tbk:+.6f}")

# ---- step 5
P("\n## Phases\n")
P("| phase | seconds | total score after | n below grid |\n|---|---|---|---|")
prev = tg
for ph in summ["phases"]:
    P(f"| {ph['phase']} | {ph['seconds']} | {ph['total']:.6f} | {ph['n_below_grid']} |")
P("\nNote: 'total' in phases is the book's own figure (as logged), not independently verified.")
P("\nPer-phase contribution (delta of logged total; first is vs grid {:.6f}):".format(tg))
prev = tg
for ph in summ["phases"]:
    P(f"- {ph['phase']}: {ph['total']-prev:+.6f}"); prev = ph["total"]
events = [json.loads(l) for l in open(OUT / "log.jsonl", encoding="utf-8")]
from collections import Counter
P("\nEvent counts: " + str(dict(Counter(e["event"] for e in events))))
P("\n### improve events\n")
P("| t | n | L_before | L | how |\n|---|---|---|---|---|")
for e in events:
    if e["event"] == "improve":
        P(f"| {e['t']} | {e['n']} | {e['L_before']} | {e['L']} | {e['how']} |")
for name in ("slice_error", "certify_failed"):
    ev = [e for e in events if e["event"] == name]
    P(f"\n{name} events: {len(ev)}")
    for e in ev: P("    " + json.dumps(e))

# ---- step 6
P("\n## Top-segment claim (method.md sec. 11)\n")
for k in range(3, 8):
    ns = [n for n in range(k*k - 2*k + 2, k*k + 1) if n <= NMAX]  # block ((k-1)^2, k^2]
    if not ns: P(f"k={k}: block beyond n={NMAX}"); continue
    on = [n for n in ns if run[n] >= grid_L(n) - 1e-9]
    below = [n for n in ns if n not in on]
    ok = (not on) or (on == list(range(min(on), max(ns) + 1)))
    P(f"k={k}: block n={ns[0]}..{ns[-1]} (k^2 itself always grid); on grid {on}; below grid {below}; top-segment holds: {ok}"
      + ("" if k*k <= NMAX else f"  [block truncated at {NMAX}]"))
Path("verification/v2_cold49/analysis_output.md").write_text("\n".join(lines), encoding="utf-8")
