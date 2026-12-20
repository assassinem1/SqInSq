"""Rebuild the V6 report figure from the archived checkpoints and run log (Matplotlib)."""
import json
import math
from collections import Counter
from pathlib import Path

import matplotlib as mpl
from matplotlib.figure import Figure

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parents[1] / "docs" / "figures" / "score_48h"
INK, MUTED, GRID = "#172E42", "#466174", "#DAE3E9"
EARLY, RELAY, CLOSURE = "#9B4A06", "#006E79", "#7245A0"
MOVES = {"loose_kick": "Perturbation and recompression", "kick": "Perturbation and recompression",
         "hop": "Basin hopping", "seed": "Basin hopping", "polish": "Continuous refinement"}


def read_run():
    reports = [json.loads((HERE / "reports" / f"{h:02d}h.json").read_text())
               for h in range(0, 49, 3)]
    log = [json.loads(line) for line in (HERE / "log.jsonl").read_text().splitlines()]
    starts = {e["phase"]: e["t"] for e in log if e["event"] == "phase_start"}
    events = [e for e in log if e["event"] == "improve"]
    gains = Counter()
    times, cumulative = [starts["D relay"]], [0.0]
    for e in events:
        # The slice's winning move gets credit for the net change for this n.
        gain = (e["L_before"] - e["L"]) / math.sqrt(e["n"])
        gains[MOVES[e["how"].split(":")[0]]] += gain
        times.append(e["t"])
        cumulative.append(cumulative[-1] + gain)
    times.append(starts["B final closure"])
    cumulative.append(cumulative[-1])
    if times != sorted(times):
        raise ValueError("Improvements must be in chronological order within phase D")

    # Back out the changes before the first post-warm-start checkpoint. The log
    # omits side changes <= 1e-7 and precedes the small certification adjustments.
    first = reports[1]
    start = first["total_score"] + max(c for t, c in zip(times, cumulative)
                                       if t <= first["elapsed_seconds"])
    scores = [start - c for c in cumulative]
    for report in reports[1:-1]:
        estimate = min(s for t, s in zip(times, scores) if t <= report["elapsed_seconds"])
        if abs(estimate - report["total_score"]) > 1e-6:
            raise ValueError(f"Relay reconstruction disagrees at {report['elapsed_seconds']} s")

    # The final pass replaced seven layouts by strip extensions. Check that
    # none had a logged relay gain since 45 h before using the 45 h scores.
    previous, final = reports[-2:]
    late = {e["n"] for e in events if e["t"] > previous["elapsed_seconds"]}
    closure = 0.0
    for a, b in zip(previous["per_n"], final["per_n"], strict=True):
        if b["score"] < a["score"] and b["source"].startswith("ext("):
            if b["n"] in late or a["n"] != b["n"]:
                raise ValueError("Cannot isolate the final extension gain")
            closure += a["score"] - b["score"]
    if abs(scores[-1] - closure - final["total_score"]) > 1e-6:
        raise ValueError("Final score disagrees with the relay and closure gains")
    return reports, [t / 3600 for t in times], scores, gains, closure


def plot():
    reports, hours, scores, gains, closure = read_run()
    x = [r["elapsed_seconds"] / 3600 for r in reports]
    y = [r["total_score"] for r in reports]
    early = y[0] - scores[0]
    mpl.rcParams.update({"font.size": 10, "text.color": INK, "axes.labelcolor": INK,
                         "xtick.color": MUTED, "ytick.color": MUTED, "pdf.fonttype": 42,
                         "svg.hashsalt": "sqrelay-v6", "path.simplify": False})
    fig = Figure(figsize=(12, 5.7))
    full = fig.add_axes([.072, .205, .329, .60])
    zoom = fig.add_axes([.502, .205, .466, .60])
    # fig.text(.026, .932, "Score over 48 hours", fontsize=18, weight="bold")
    # fig.text(.968, .936, "Squares in Squares    /    n = 1–1,000    /    16 workers",
    #          ha="right", color=MUTED, fontsize=11)
    for ax, title in [(full, "(a)  Full run"), (zoom, "(b)  Stochastic Search and final closure")]:
        ax.set_title(title, loc="left", pad=13, weight="bold", fontsize=12)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color=GRID, linewidth=.8)
        ax.set_xlabel("Elapsed time (hours)", labelpad=8)
        ax.set_ylabel("Total score", labelpad=9)
        ax.step(hours, scores, where="post", color=RELAY, lw=1.8)
        ax.plot(x[1:-1], y[1:-1], "o", ms=5.5, color=RELAY, mec="white", mew=.8)
        ax.plot(hours[0], scores[0], "o", ms=6, mfc="white", mec=RELAY, mew=1.6)
        ax.plot([hours[-1], x[-1]], [scores[-1], y[-1]], color=CLOSURE, lw=2)
        ax.plot(x[-1], y[-1], "D", color=CLOSURE, ms=6, mec="white", mew=.7)

    full.set(xticks=[0, 12, 24, 36, 48], yticks=[23, 24, 25, 26, 27, 28],
             xlim=(-1, 49), ylim=(23, 28))
    full.plot([x[0], hours[0]], [y[0], scores[0]], "--", color=EARLY, lw=1.7, zorder=1)
    full.plot(x[0], y[0], "o", color=EARLY, ms=6)
    full.text(2.2, y[0], f"Warm start   {y[0]:.4f}", va="center", weight="bold")
    full.text(5, 26.45, f"{early / (y[0] - y[-1]):.1%} of the decrease",
              color=EARLY, weight="bold", fontsize=13)
    # full.text(5, 26.04, f"First {hours[0]:.2f} h   ·   −{early:.4f} points", color=EARLY)
    for i, (phase, name) in enumerate([("A", "Lattice searches"), ("B", "Transfer"),
                                       ("C", "Continuous refinement"), ("B", "Transfer after Continuous refinement")]):
        full.text(5, 25.42 - i * .31, phase, color=EARLY, weight="bold", va="center")
        full.text(10.5, 25.42 - i * .31, name, va="center")
    full.text(47.6, 23.62, f"{y[-1]:.4f}", ha="right", color=CLOSURE, weight="bold")

    zoom.set(xticks=[2, 6, 12, 18, 24, 30, 36, 42, 48], xlim=(1, 49),
             yticks=[23.30, 23.35, 23.40, 23.45], ylim=(23.28, 23.50))
    # zoom.text(4, scores[0], f"D   Relay   ·   −{gains.total():.4f} points",
    #           color=RELAY, weight="bold", va="center")
    # zoom.text(4, scores[0] - .015, f"Start ≈ {scores[0]:.4f} at {hours[0]:.2f} h",
    #           color=MUTED, fontsize=9, va="center")
    # zoom.annotate(f"B   Final closure   ·   −{closure:.4f}", (x[-1], y[-1]),
    #               (46.8, 23.322), ha="right", color=CLOSURE, weight="bold",
    #               arrowprops={"arrowstyle": "-", "color": CLOSURE, "shrinkB": 6})
    # Compact, zero-based bars keyed to the winning move of each relay slice.
    bars = zoom.inset_axes([.19, .44, .81, .49])
    bars.spines[:].set_visible(False)
    bars.set(xticks=[], yticks=[])
    bars.set(xlim=(0, 1), ylim=(-.6, len(gains) + .6))
    bars.text(.035, len(gains), "Score decrease by method", weight="bold", fontsize=9.5)
    for row, (name, value) in enumerate(reversed(gains.most_common())):
        bars.text(.035, row, name, va="center", fontsize=9)
        bars.barh(row, .255 * value / max(gains.values()), left=.56, height=.42, color=RELAY)
        bars.text(.995, row, f"{value:.5f}", ha="right", va="center", fontsize=9)
    # fig.text(.026, .038, "Filled markers show certified scores. The dashed line spans stages without "
    #          "separate scores. Relay steps show logged improvements.", color=MUTED, fontsize=9.5)
    OUTPUT.parent.mkdir(exist_ok=True)
    for ext in ("png", "svg", "pdf"):
        fig.savefig(OUTPUT.with_suffix("." + ext), dpi=300,
                    metadata={"Date": None} if ext == "svg" else None)
    # Matplotlib leaves trailing spaces on SVG path commands.
    svg = OUTPUT.with_suffix(".svg")
    svg.write_text("".join(line.rstrip() + "\n" for line in svg.read_text().splitlines()))


if __name__ == "__main__":
    plot()
