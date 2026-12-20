# Verification of `sqrelay`

Date: 2026-11-25. Five independent test agents (Claude Sonnet 5.5) checked the package after it
was extracted. Each wrote its own scripts under `verification/`, was not allowed to change
`sqrelay/`, `sqviz/`, `tests/`, `docs/`, `results/` or `data/`, and used the certified judge
`sqviz.verify.verify_layout(..., use_mpmath=True)` or its own brute-force code as the reference.
The agents tested commit `3fac905` (package code); the fixes listed in section 6 were made after.

## 1. Summary

| Agent | Subject | Outcome |
|---|---|---|
| V1 | Building blocks against independent references | 9 of 9 checks pass; no defect |
| V2 | Cold start, n = 1..49, 30 min, 5 workers | completes; 98.8% of the reference gain |
| V3 | Cold start, n = 1..100, 60 min, 6 workers | completes; 97.6% of the reference gain |
| V4 | Reference file, warm start, determinism, CLI edge cases | 5 of 5 steps pass; 3 minor defects |
| V5 | `docs/method.md` against the code and the mathematics | no wrong mathematics; 9 text/code mismatches |

"Reference gain" is (grid score − reference score), where the reference layouts are
`results/reference_n1_100.csv` from the multi-agent experiments, which knew the best-known side
lengths. The cold-start runs did not.

**What this does and does not establish.** The building blocks are numerically correct and the
method description now matches the code. One run of the package from scratch reproduces most of
the reference quality, but not all of it: it did not find the reference layouts for n = 50, 55,
71 and 83, which in the experiments took several iterations of hand-selected climbers. Each
cold-start figure is one run with one seed on a machine shared with the other test agents.

## 2. V1: building blocks

References: the agent's own corner-projection separating-axis test, Sutherland–Hodgman polygon
clipping, and the certified judge.

| Check | Instances | Result |
|---|---|---|
| Gap function (sign and value) | 8000 random pairs + 2000 axis-aligned | 0 sign disagreements outside 1e-9; value within 6.7e-16 of the reference |
| Lemma 1: a lattice never conflicts with itself | 1000 lattices, 18067 pairs | worst gap −2.7e-15 |
| Conflict lists and cover cliques | 300 pools, 8679 cliques | conflicts equal brute force (also with slack); every clique pairwise overlapping |
| Structure IP | 150 pools; 600 exact-count solves; 114 line-limited pools; 300 tiny pools vs exhaustive search | all overlap-free and optimal; n + 1 infeasible; 0 line-limit violations; constrained optimum never larger |
| Lemma 2: translation LP | 190 layouts | angles unchanged, side never larger, minimum gap +1.98e-9 |
| Rotation squeeze | 75 layouts | feasible, never above the translation result; judge accepts 75 of 75 |
| Overlap energy and gradient | 8040 coordinates; 120 minimizations; 60 compressions | E ≤ 1.8e-30 on feasible layouts; worst relative gradient error 2.3e-9 away from kinks; E never increases; compression ends at E ≤ 8.4e-23 |
| Lemma 3: finalize and certify | 348 tiny penetrations | minimum gap ≥ 2e-9 − 7e-16 after scaling; all certified; penetrations ≥ 2e-6 refused |
| Strip extension, deletions | 130 and 1064 layouts | counts, side and feasibility correct |

At exact kinks of the energy (axis-aligned angles, tied axes) the analytic gradient differs from
central differences at 663 of 5814 coordinates. That is expected for a piecewise-smooth function;
the negative gradient was still a descent direction.

Remarks it made, all about wording: raw IP solutions certify without scaling only when their
coordinates are exactly representable (114 of 150 needed the scaling step, and all then
certified); "interior line" is implemented with a 1e-6 tolerance; IP solutions may overlap by up
to the 1e-9 conflict tolerance (worst seen 9e-16).

Scripts and raw numbers: `verification/v1_components/`. The agent's report file was refused by
its harness, so this section is the record of it.

## 3. V2 and V3: cold-start runs

Commands:

```
python -m sqrelay run --out out/v2_cold49  --n-max 49  --minutes 30 --workers 5 --seed 1
python -m sqrelay run --out out/v3_cold100 --n-max 100 --minutes 60 --workers 6 --seed 2
```

Both completed without a slice error or a certification failure. Every layout in both
`submission.csv` files was re-verified by the agents' own scripts; their recomputed totals equal
`summary.json` exactly and agree with `python -m sqrelay score`.

| | n = 1..49 (V2) | n = 1..100 (V3) |
|---|---|---|
| Grid | 4.861348 | 7.672558 |
| **Cold-start run** | **4.104794** | **6.342721** |
| Reference layouts | 4.095608 | 6.310259 |
| Best known | 4.095514 | 6.304594 |
| (grid − run) / (grid − reference) | 0.988 | 0.976 |
| Non-square n matching the reference within 1e-6 | 12 | 23 |
| Worse than the reference | 3 | 13 |
| Better than the reference | 0 | 0 |
| On the grid in both | 27 | 54 |
| Below a best-known value by more than 1e-7 | none | none |

V3 by block $k = \lceil\sqrt n\,\rceil$: blocks 3, 4, 5 match the reference exactly; blocks 6 to
10 recover 0.968, 0.980, 0.937, 0.967, 0.979 of the reference gain.

**Where the cold start falls short (V3), largest first:**

| n | Run L − reference L | Note |
|---|---|---|
| 55 | 5.4e-2 | still on the grid |
| 71 | 4.4e-2 | still on the grid |
| 29 | 3.0e-2 | left the grid (hop on a multi-lattice seed), not as far as the reference |
| 50 | 2.7e-2 | |
| 41 | 2.3e-2 | |
| 83 | 2.2e-2 | |
| 87 | 1.3e-2 | |
| 70 | 8.3e-3 | |
| 53 | 5.6e-3 | |
| 86 | 4.3e-3 | |
| 68 | 3.2e-3 | |
| 51 | 2.4e-3 | |
| 39 | 2.6e-4 | |

In V2 (smaller range, same per-n effort or more) the shortfalls were n = 29, 39 and 41 only.

**Contribution of each phase:**

| Phase | V2 seconds | V2 score after | V3 seconds | V3 score after |
|---|---|---|---|---|
| A1 lattice sweep (IP + LP) | 37 | 4.1442 | 95 | 6.416377 |
| A2 multi-lattice members | 56 | 4.1432 | 605 | 6.416377 |
| B closure | ~0 | 4.1432 | 2 | 6.416377 |
| C polish | 1 | 4.1256 | 3 | 6.389214 |
| B closure | ~0 | 4.1256 | 1 | 6.388418 |
| D relay | 1689 | 4.1048 | 2878 | 6.342854 |
| Final closure | – | – | 1 | 6.342721 |

Readings:

* The lattice sweep delivers 94–95% of the gain in under two minutes.
* The multi-lattice members cost 10 minutes at n = 100 and add nothing to the score directly.
  Their value is as seeds: the only block frontier that fell during V3's relay, n = 29, fell to a
  hop on a `double` member seed. Whether they are worth their time at n = 100 is not settled by
  one run.
* The relay gained 0.046 in 48 minutes in V3, through 14 logged improvements (6 from hops, 4 from
  tight kicks, 3 from loose kicks, 1 from a seed that fitted directly).

**Structural checks on both runs.** Within every block the n still on the grid form a top segment
(the heuristic behind the frontier rule), and V3's sides are non-decreasing in n.

Reports: `verification/v2_cold49/REPORT.md`, `verification/v3_cold100/REPORT.md` (full per-n tables).

## 4. V4: reference file, warm start, determinism, robustness

| Step | Result |
|---|---|
| Reference file, checked without the package | 100 puzzles, 0 rejected; score 6.310259; 36 n below the grid, 29 within 1e-6 of best known; none below best known; L non-decreasing |
| Warm start never worsens (12 min, 2 workers, `--quick`) | no n worse than the reference (largest positive difference 0); no gain above 1e-7 (n = 17 and 19 moved by about 1e-10) |
| Determinism of phases A–C (two identical runs, n ≤ 30) | `submission.csv` byte-identical; per-n sides and sources identical |
| Edge cases: n-max 1, 2, 4, 5, 9; one worker; seeds 0 and 9; 30 s budget | all exit 0 with valid submissions; no stray processes |
| Bad input: missing or non-CSV `--warm`; overlapping layout to `score`; partial file | error exit; overlap reported as rejected with exit 1; partial file scored |
| Budget | relay stops about 9 s before its deadline; a 12-minute run overran by 0.2 s plus start-up |

Minor defects it reported are in section 6. Report: `verification/v4_robustness/REPORT.md`.

## 5. V5: audit of the method description

Mathematics, 20 items: 12 correct, 8 imprecise, 0 incorrect. The four partial derivatives of the
LP constraint and the energy gradient were re-derived and confirmed by finite differences (errors
4e-16 to 5e-10, including the case where the other square owns the axis). The branch-dropping
rules had 0 violations in 20000 trials. Lemmas 1–3 and the strip extension (including integer
sides) held numerically.

Text against code, 28 items: 19 matched, 9 did not. Omissions: 14.

The findings that changed the document:

| Finding | Correction made |
|---|---|
| The seed rescaling before a hop was described as an exact map of each square's range; the code's map is exact only for axis-aligned squares (a tilted square stuck out by 0.021 in a test) | formula stated as implemented, with the consequence |
| The single-lattice sweep was said to use the cover cliques; it uses conflict rows only | stated |
| "Exactness" of the IP ignored the 1e-9 conflict tolerance and the solve time limits | stated |
| Closure was said to make "below the grid" downward closed; it is not guaranteed | frontier rule now described as a heuristic |
| Member kinds: ragged lines for bands, independent mirroring, parameters reused across sides | described as implemented |
| Move probabilities were missing | added to the hop and kick tables |
| Phases A–C were called deterministic | replaced by a reproducibility note; results are now merged in task order (section 6) |
| Repair radius, insertion side, first-step cap, meaning of a positive gap, Lemma 3 for 0 < g_min < μ | corrected |
| Tolerances, silent drops, time limits, budget semantics, `--quick`, warm start | new section 15 |

The agent's report file was refused by its harness; its scripts are in `verification/v5_doc_audit/`
and this section is the record of its findings.

## 6. Changes made after verification

| Source | Change |
|---|---|
| V5 | `docs/method.md` corrected as listed above |
| V5 | worker results are merged in task order (`imap` instead of `imap_unordered`) |
| V4 | a budget too short for the relay now logs and prints `relay skipped` |
| V4 | `score` lists the n that are missing from a partial file |
| V4 | a bad `--warm` file gives a one-line error and creates no output folder |
| V1 | comment on which contacts certify without scaling corrected |

Three unit tests cover the V4 fixes (`RobustnessTest` in `tests/test_sqrelay.py`). After the
changes: 24 package tests and the full suite of 102 tests pass, and a quick run for n ≤ 30 gives
the same score as before the changes (3.139284).

The two cold-start runs of section 3 were **not** repeated after these changes. None of the
changes touches a solver or a search stage; the switch to ordered merging can change which of two
equally good layouts is kept.

## 7. Not verified in V1–V5

* Run-to-run variation: each cold-start figure is a single run.
* Scaling beyond n = 100.
* Timings on an idle machine: the cold-start runs shared 16 threads with the other test agents.
* The numbers quoted in `docs/method.md` section 12, which come from the experiments on branch
  `direction-testing`.

## 8. V6: 48-hour warm start, n = 1–1000

The 16-worker run reduced the total score from **27.575371 to 23.292112** (15.53%).
The baseline includes the warm-start layouts. The all-grid score was 28.937670.

![Score over 48 hours. The first 1.70 hours account for 95.6% of the decrease. The enlarged relay curve shows the remaining gain by move and the final closure.](figures/score_48h.svg)

**Figure.** The lattice searches, closure, polish and second closure together lowered the
score by about 4.09505 points before the relay began. The run saved no separate scores for
those stages. Basin hopping accounted for 0.11446 of the 0.18622 points gained during
the relay (61.46%). This includes both direct fits during seed screening and improvements
found through subsequent hops. Perturbation and recompression combines tight and loose
kicks for a decrease of 0.07171 points. Continuous refinement contributed 0.00005 points.
The final closure saved another 0.00198 points by extending seven layouts with strips.

**How the curve was reconstructed.** The filled markers come from the [certified
checkpoints](../verification/v6_warm1000_48h/reports/). For each of 839 improvements in
the [run log](../verification/v6_warm1000_48h/log.jsonl), the decrease is
`(L_before − L) / sqrt(n)`. Each relay slice credits its full decrease to the move that
returned its best layout. Earlier moves may have helped produce that layout.
Adding the logged decreases before hour 3 back to the hour-3 score gives the estimated
relay start of 23.48032. The log omits side changes of at most 1e-7 and precedes certification.
The reconstructed scores agree with the hour-6 through hour-45 checkpoints within 0.000001.
The last seven strip extensions are measured against hour 45, since none of those seven
counts had a logged relay improvement after that checkpoint.

To regenerate the SVG, PNG and PDF with Matplotlib, run
`python verification/v6_warm1000_48h/plot_score.py` from the repository root.

### Representative layouts at 48 hours

Of the 1,000 final layouts, 401 beat the grid side $\lceil\sqrt{n}\rceil$. These six
illustrate how tilted squares cluster, spread out or form bands. Each panel scales its
own enclosing square to the same width. $L$ is the certified side in unit-square lengths.

![Six packings below the grid side. The top row shows a central diamond, a single diagonal and twin diamonds. The bottom row shows seven isolated diamonds, two unequal bands and a double row extended with strips.](figures/layouts_48h.svg)

**(a–c) Lattice searches.** The same 45° search produced three arrangements. At
n = 109, four groups of axis-aligned squares surround a tilted 7 × 7 block. At n = 174,
just 16 tilted squares separate two staircases. At n = 402, two tilted 5 × 5 blocks
occupy opposite corners, leaving the centre axis-aligned. All three retained their
stage A layouts through hour 48.

**(d) Seven isolated diamonds.** Lattice searches produced an 848-square seed with a
10° tilt. Continuous refinement allowed the angles to change. Transfer after Continuous
refinement removed one square and compacted the rest. The final layout has seven
isolated squares at 45° and 840 axis-aligned squares.

**(e) Unequal diagonal bands.** During Stochastic Search (D), Basin hopping improved
n = 300 at 6.05 h using a seed made by deleting one square from an n = 301 layout.
A second hop shifted a line at 6.53 h. Perturbation and recompression gave the final
improvement at 7.07 h. The longer band narrows near its upper end.

**(f) Double row with added strips.** At n = 128, Perturbation and recompression
improved the layout at 2.04 h and Basin hopping improved it again at 5.92 h. During
final closure, Transfer added 12 squares across the top and 11 down the right, then
compacted the result. This reduced the side for n = 151 from 12.8284 to 12.8251.

The panels use the [final coordinates](../results/relay_1_1000_48h_w16_20261207.csv),
the [48-hour source tags](../verification/v6_warm1000_48h/reports/48h.json) and the
[logged improvements](../verification/v6_warm1000_48h/log.jsonl). The steps shown for
Stochastic Search summarize winning moves. The log does not record every intermediate
layout. To verify the six packings and regenerate the SVG, PNG and PDF, run
`python -m verification.v6_warm1000_48h.plot_layouts` from the repository root with
Matplotlib and mpmath installed.
