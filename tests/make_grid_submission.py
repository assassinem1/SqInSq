"""Dev helper: write grid_squares(n) for n = 1..1000 as one Kaggle CSV (~500k rows).

Usage: python tests/make_grid_submission.py <out_path>
Used for the large-file performance check; the grid never beats the baseline,
so dropping this file into results/ must not create any record.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqviz.geometry import grid_squares  # noqa: E402
from sqviz.packing_io import write_csv  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python tests/make_grid_submission.py <out_path>")
    write_csv(Path(sys.argv[1]), {n: grid_squares(n) for n in range(1, 1001)})


if __name__ == "__main__":
    main()
