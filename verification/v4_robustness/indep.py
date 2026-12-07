"""Independent verification of a CSV of layouts using sqviz only. Usage: indep.py file.csv [--json out]"""
import sys, json, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from sqviz.packing_io import parse_csv_file
from sqviz.verify import verify_layout

def analyse(path, best_path="data/best_known.json"):
    p = parse_csv_file(Path(path))
    res = {"file_error": p.file_error, "n_puzzles": len(p.puzzles)}
    if p.file_error: return res
    best = {int(k): float(v) for k, v in json.load(open(best_path)).items()}
    Ls, rej, wrongcount = {}, [], []
    for n in sorted(p.puzzles):
        sq = p.puzzles[n]
        if len(sq) != n: wrongcount.append(n)
        v = verify_layout(n, sq, use_mpmath=True)
        if v.ok: Ls[n] = v.L
        else: rej.append((n, v.reason))
    score = sum(max(0.0, Ls[n]/math.sqrt(n)-1) for n in Ls)
    res.update(Ls=Ls, rejected=rej, wrongcount=wrongcount, score=score)
    res["below_grid"] = [n for n in Ls if Ls[n] < math.ceil(math.sqrt(n)) - 1e-9]
    res["n_below_grid_strict"] = sum(Ls[n] < math.ceil(math.sqrt(n)) for n in Ls)
    res["match_best"] = [n for n in res["below_grid"] if n in best and abs(Ls[n]-best[n]) <= 1e-6]
    res["beats_best"] = [(n, Ls[n], best[n]) for n in Ls if n in best and Ls[n] < best[n]-1e-7]
    res["nonmono"] = [n for n in Ls if n+1 in Ls and Ls[n+1] < Ls[n]-1e-12]
    return res

if __name__ == "__main__":
    r = analyse(sys.argv[1])
    Ls = r.pop("Ls", {})
    print(json.dumps(r, indent=1, default=str))
    if "--json" in sys.argv:
        json.dump(Ls, open(sys.argv[sys.argv.index("--json")+1], "w"))
