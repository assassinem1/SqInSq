"""Show the changing square orientations in the n = 51 warm-start packing."""
import csv
import json
import math

import matplotlib as mpl
from matplotlib.figure import Figure

from sqviz.geometry import corners
from sqviz.packing_io import build_square
from sqviz.verify import verify_layout

from .plot_layouts import ALIGNED, CSV, OUTPUT, draw_packing, save_figure
from .plot_score import HERE, INK, MUTED, RELAY


def read_squares(path, n):
    with path.open(newline="") as f:
        return [build_square(n, int(r["square_id"]), r["x"], r["y"], r["angle"])
                for r in csv.DictReader(f) if r["n"] == str(n)]


def plot():
    n = 51
    report = json.loads((HERE / "reports/48h.json").read_text())
    row = next(r for r in report["per_n"] if r["n"] == n)
    squares = read_squares(CSV, n)
    if not row["source"].startswith("warm:") or squares != read_squares(HERE / "warm_start.csv", n):
        raise ValueError("Expected the warm-start layout to survive unchanged")
    verdict = verify_layout(n, squares, use_mpmath=True)
    side = verdict.L
    if not verdict.ok or not math.isclose(side, row["L"], abs_tol=1e-10, rel_tol=0) or side >= row["grid_L"]:
        raise ValueError("The packing does not match the certified below-grid result")

    # Tilt is the absolute angle from the nearest axis, modulo square symmetry.
    tilts = [abs(math.degrees(math.remainder(s.a, math.pi / 2))) for s in squares]
    mpl.rcParams.update({"text.color": INK, "pdf.fonttype": 42, "svg.hashsalt": "sqrelay-v6-irregular"})
    fig = Figure(figsize=(7.2, 8.0))
    fig.text(.045, .949, f"n = {n}", fontsize=17, weight="bold")
    fig.text(.955, .949, f"L = {side:.4f}      Grid = {row['grid_L']}",
             fontsize=12, color=MUTED, ha="right")
    ax = fig.add_axes([.045, .106, .91, .91 * 7.2 / 8], aspect="equal")
    colors = [mpl.colormaps["GnBu"](.36 + .63 * t / 37) if round(t, 1) else ALIGNED
              for t in tilts]
    draw_packing(ax, squares, side, colors, linewidth=.95)
    vertices = [p for s in squares for p in corners(s.x, s.y, s.a)]
    xmin, ymin = map(min, zip(*vertices))
    for s, t in zip(squares, tilts):
        if round(t, 1):
            ax.text(s.x - xmin, s.y - ymin, f"{t:.1f}°", ha="center", va="center",
                    color="white" if t > 20 else INK, fontsize=11, weight="bold")
    fig.text(.5, .058, "Labels show tilt from the nearest axis, rounded to 0.1°.",
             color=MUTED, fontsize=11, ha="center")
    # fig.text(.5, .022, "Warm start   ·   Unchanged after 48 hours", color=RELAY,
    #          fontsize=11, ha="center")
    save_figure(fig, OUTPUT.with_name("irregular_48h"))


if __name__ == "__main__":
    plot()
