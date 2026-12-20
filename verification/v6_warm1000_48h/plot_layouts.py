"""Plot six certified packings from V6. Run as a module from the repository root."""
import csv
import json
import math
from pathlib import Path

import matplotlib as mpl
from matplotlib.collections import PolyCollection
from matplotlib.figure import Figure
from matplotlib.patches import Patch, Rectangle

from sqviz.geometry import corners
from sqviz.packing_io import build_square
from sqviz.verify import verify_layout

from .plot_score import CLOSURE, EARLY, HERE, INK, MOVES, MUTED, RELAY

ROOT = HERE.parents[1]
CSV = ROOT / "results" / "relay_1_1000_48h_w16_20261207.csv"
OUTPUT = ROOT / "docs" / "figures" / "layouts_48h"
ALIGNED, DIAGONAL, TILTED, STRIP = "#DCE8EF", "#F2AA59", "#46B3B4", "#C4ACE1"

# Keep the source checks beside the captions so a different run cannot silently
# inherit these descriptions. The first row varies the geometry at fixed method.
LATTICE = ("A", "Lattice searches")
PANELS = {
    109: ("Central diamond", "lattice(t=45,a=0.000,b=0.000,L=10.970)",
          LATTICE, ("", "49 tilted squares form a 7 × 7 block.")),
    174: ("Single diagonal", "lattice(t=45,a=0.000,b=0.400,L=13.730)",
          LATTICE, ("", "16 tilted squares form a single row.")),
    402: ("Twin diamonds", "lattice(t=45,a=0.000,b=0.500,L=20.600)",
          LATTICE, ("", "Two 5 × 5 blocks sit in opposite corners.")),
    847: ("Isolated diamonds", "del(polish(lattice(t=10,a=0.333,b=0.333,L=29.960)))",
          ("A", "Lattice searches (10° seed)"),
          ("C", "Continuous refinement"),
          ("B", "Transfer after Continuous refinement")),
    300: ("Unequal diagonal bands", "relay:loose_kick",
          ("D", f"{MOVES['hop']} (seed from n = 301)"),
          ("D", f"{MOVES['hop']} (line shift)"),
          ("D", MOVES["loose_kick"])),
    151: ("Double row with added strips", "ext(relay:hop:relay:loose_kick:shake)",
          ("D", MOVES["loose_kick"]),
          ("D", f"{MOVES['hop']} (n = 128)"),
          ("B", "Transfer (final transfer, +23 squares)")),
}


def read_layouts():
    report = json.loads((HERE / "reports/48h.json").read_text())
    rows = {r["n"]: r for r in report["per_n"]}
    layouts = {n: [] for n in PANELS}
    with CSV.open(newline="") as f:
        reader = csv.reader(f)
        next(reader)
        for _, count, sid, x, y, angle in reader:
            n = int(count)
            if n in layouts:
                if int(sid) != len(layouts[n]):
                    raise ValueError(f"Unexpected square order for n = {n}")
                layouts[n].append(build_square(n, int(sid), x, y, angle))

    for n, squares in layouts.items():
        row = rows[n]
        verdict = verify_layout(n, squares, use_mpmath=True)
        if not verdict.ok or not math.isclose(verdict.L, row["L"], rel_tol=0, abs_tol=1e-10):
            raise ValueError(f"Layout disagrees with the certified side for n = {n}")
        if row["source"] != PANELS[n][1] or not row["L"] < row["grid_L"]:
            raise ValueError(f"Unexpected 48 h result for n = {n}")
    # extend_strip appends the top row, then the right column. The subsequent
    # translation squeeze can shift squares in the original packing.
    parent = rows[128]
    if (rows[151]["source"] != f"ext({parent['source']})"
            or not math.isclose(rows[151]["L"], parent["L"] + 1, abs_tol=1e-7)
            or any(max(s.x, s.y) < parent["L"] for s in layouts[151][128:])):
        raise ValueError("Cannot identify the final strip extension from n = 128")
    return rows, layouts


def fill(n, i, angle):
    if n == 151 and i >= 128:
        return STRIP
    tilt = abs(math.degrees(math.remainder(angle, math.pi / 2)))
    if tilt < 1e-5:
        return ALIGNED
    return DIAGONAL if 45 - tilt < 1e-5 else TILTED


def draw_packing(ax, squares, side, colors, linewidth):
    ax.set(xlim=(0, side), ylim=(0, side))
    ax.set_axis_off()
    polys = [corners(s.x, s.y, s.a) for s in squares]
    xmin = min(x for poly in polys for x, y in poly)
    ymin = min(y for poly in polys for x, y in poly)
    polys = [[(x - xmin, y - ymin) for x, y in poly] for poly in polys]
    ax.add_collection(PolyCollection(polys, facecolors=colors, edgecolors=INK,
                                     linewidths=linewidth, joinstyle="miter"))
    ax.add_patch(Rectangle((0, 0), side, side, fill=False, edgecolor=INK,
                           linewidth=1, clip_on=False))


def save_figure(fig, output):
    output.parent.mkdir(exist_ok=True)
    for ext in ("png", "svg", "pdf"):
        fig.savefig(output.with_suffix("." + ext), dpi=300,
                    metadata={"Date": None} if ext == "svg" else None)
    svg = output.with_suffix(".svg")
    svg.write_text("".join(line.rstrip() + "\n" for line in svg.read_text().splitlines()))


def plot():
    rows, layouts = read_layouts()
    mpl.rcParams.update({"font.size": 10, "text.color": INK, "pdf.fonttype": 42,
                         "svg.hashsalt": "sqrelay-v6-layouts", "path.simplify": False})
    fig = Figure(figsize=(12, 10.4))
    legend = [(ALIGNED, "Axis-aligned"), (DIAGONAL, "45° tilt"),
              (TILTED, "Other tilts"), (STRIP, "Added in final transfer")]
    fig.legend(handles=[Patch(facecolor=c, edgecolor=INK, lw=.6, label=s) for c, s in legend],
               loc="upper center", bbox_to_anchor=(.5, .996), ncol=4, frameon=False,
               handlelength=1, columnspacing=3, handletextpad=.6, fontsize=11)

    for j, (n, squares) in enumerate(layouts.items()):
        title, _, *steps = PANELS[n]
        side = rows[n]["L"]
        left, top = .033 + (j % 3) * .325, .936 - (j // 3) * .46
        width = .284
        height = width * fig.get_figwidth() / fig.get_figheight()
        bottom = top - .051 - height
        fig.text(left, top, f"({chr(97 + j)})  {title}", weight="bold", fontsize=12, va="top")
        fig.text(left, top - .026, f"n = {n}      L = {side:.4f}      Grid = {rows[n]['grid_L']}",
                 color=MUTED, fontsize=10.5, va="top")
        ax = fig.add_axes([left, bottom, width, height], aspect="equal")
        colors = [fill(n, i, s.a) for i, s in enumerate(squares)]
        draw_packing(ax, squares, side, colors, linewidth=min(.65, 10 / side))
        for k, (phase, step) in enumerate(steps):
            y = bottom - .014 - k * .021
            if phase:
                color = RELAY if phase == "D" else EARLY
                if n == 151 and phase == "B":
                    color = CLOSURE
                fig.text(left, y, phase, va="top", color=color, weight="bold")
                fig.text(left + .019, y, step, va="top")
            else:
                fig.text(left, y, step, va="top", color=MUTED)

    save_figure(fig, OUTPUT)


if __name__ == "__main__":
    plot()
