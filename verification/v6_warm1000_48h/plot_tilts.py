"""Find and plot the 48 h packing with the most tilts away from 0° and 45°."""
import csv
import json
import math
from collections import Counter

import matplotlib as mpl
from matplotlib.figure import Figure
from matplotlib.patches import Patch

from sqviz.packing_io import build_square
from sqviz.verify import verify_layout

from .plot_layouts import ALIGNED, CSV, OUTPUT, draw_packing, save_figure
from .plot_score import HERE, INK, MOVES, MUTED, RELAY

# Apply the solver's axis tolerance (sqrelay.geom.signature) symmetrically at 45°.
TOL = 1e-3  # radians
COLORS = {"Non-45° tilts": "#269D9F", "Near 45°": "#F8DCB7", "Near 0°": ALIGNED}


def category(angle):
    tilt = abs(math.remainder(angle, math.pi / 2))
    if tilt <= TOL:
        return "Near 0°"
    if math.pi / 4 - tilt <= TOL:
        return "Near 45°"
    return "Non-45° tilts"


def select_layout():
    report = json.loads((HERE / "reports/48h.json").read_text())
    rows = {r["n"]: r for r in report["per_n"] if r["L"] < r["grid_L"]}
    counts = Counter()
    sizes = Counter()
    with CSV.open(newline="") as f:
        reader = csv.reader(f)
        next(reader)
        for _, count, _, _, _, angle in reader:
            n = int(count)
            if n in rows:
                sizes[n] += 1
                if category(float(angle)) == "Non-45° tilts":
                    counts[n] += 1
        if len(rows) != report["n_below_grid"] or any(sizes[n] != n for n in rows):
            raise ValueError("Incomplete below-grid results")
        (n, best), (_, second) = counts.most_common(2)
        if best == second:
            raise ValueError("Several layouts share the largest count")
        f.seek(0)
        squares = [build_square(n, int(sid), x, y, a)
                   for _, count, sid, x, y, a in csv.reader(f) if count == str(n)]
    verdict = verify_layout(n, squares, use_mpmath=True)
    if not verdict.ok or not math.isclose(verdict.L, rows[n]["L"], rel_tol=0, abs_tol=1e-10):
        raise ValueError(f"Cannot verify the archived layout for n = {n}")
    return rows[n], squares


def plot():
    row, squares = select_layout()
    n, side = row["n"], row["L"]
    groups = [category(s.a) for s in squares]
    counts = Counter(groups)
    print(f"n = {n}, L = {side}, {dict(counts)}")
    mpl.rcParams.update({"text.color": INK, "pdf.fonttype": 42,
                         "svg.hashsalt": "sqrelay-v6-tilts", "path.simplify": False})
    fig = Figure(figsize=(8, 9))
    fig.text(.045, .954, f"n = {n}", fontsize=17, weight="bold")
    fig.text(.955, .954, f"L = {side:.4f}      Grid = {row['grid_L']}",
             fontsize=12, color=MUTED, ha="right")
    ax = fig.add_axes([.045, .127, .91, .91 * 8 / 9], aspect="equal")
    draw_packing(ax, squares, side, [COLORS[g] for g in groups], linewidth=.53)
    handles = [Patch(facecolor=color, edgecolor=INK, lw=.6, label=f"{counts[g]}  {g.lower()}")
               for g, color in COLORS.items()]
    fig.legend(handles=handles, ncol=3, loc="upper center", bbox_to_anchor=(.5, .119),
               frameon=False, handlelength=1, columnspacing=2, fontsize=11)
    fig.text(.5, .061, f"Angles within {math.degrees(TOL):.3f}° of 0° or 45° are excluded.",
             color=MUTED, fontsize=10, ha="center")
    move = row["source"].removeprefix("relay:").split(":")[0]
    fig.text(.5, .024, f"Final improvement   ·   D   {MOVES[move]}",
             color=RELAY, fontsize=11, ha="center")
    save_figure(fig, OUTPUT.with_name("tilts_48h"))


if __name__ == "__main__":
    plot()
