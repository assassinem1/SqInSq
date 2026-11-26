# Cold-start reproduction, n = 1..49

Command: `python -m sqrelay run --out out/v2_cold49 --n-max 49 --minutes 30 --workers 5 --seed 1` (elapsed 1786.7 s, completed, no crash; stdout in run_stdout.txt). Verification script: analyze.py (run with PYTHONPATH=. since `sqviz` is not installed). Everything below is produced by that script from submission.csv via sqviz.verify (mpmath), independent of summary.json except where stated.

Summary: all 49 puzzles present with n squares, none rejected, no L above grid or below sqrt(n); my total equals summary total_score (diff 0.0) and `sqrelay score` (4.104794). 12 match reference, 3 worse (29, 39, 41), 0 better, 27 at grid in both. Nothing below best-known. Fraction (grid-run)/(grid-ref) = 0.988. Square n (1,4,9,...,49) have L = k.

Caveats: "match" includes values 1e-9 above best-known (certification scaling, mu=2e-9). The improve-event list covers only events logged as "improve"; layouts for n=5,10,18,19,26,27,38,40 arrive via lattice/polish/kick sources (see source column). Phase totals are the book's logged figures.

file_error=None issues={}
puzzles present: 49, extra n: []; problems: none
my total = 4.104793617365; summary total_score = 4.104793617365; diff = 0.00e+00
`sqrelay score` output: score over n = 1..49: 4.104794   rejected layouts: 0 | best-known score: 4.095514

## Per-n table (non-square n)

| n | grid | run L | ref L | best-known L | run-ref | run-bk | class | source |
|---|---|---|---|---|---|---|---|---|
| 2 | 2 | 2.000000000 | 2.000000000 | 2.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 3 | 2 | 2.000000000 | 2.000000000 | 2.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 5 | 3 | 2.707106784 | 2.707106783 | 2.707106781 | +1.414e-09 | +2.828e-09 | match | lattice(t=45,a=0.000,b=0.000,L=2.720) |
| 6 | 3 | 3.000000000 | 3.000000000 | 3.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 7 | 3 | 3.000000000 | 3.000000000 | 3.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 8 | 3 | 3.000000000 | 3.000000000 | 3.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 10 | 4 | 3.707106786 | 3.707106784 | 3.707106781 | +2.414e-09 | +4.828e-09 | match | lattice(t=45,a=0.000,b=0.375,L=3.720) |
| 11 | 4 | 3.877083598 | 3.877083595 | 3.877083590 | +2.759e-09 | +7.797e-09 | match | relay:loose_kick |
| 12 | 4 | 4.000000000 | 4.000000000 | 4.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 13 | 4 | 4.000000000 | 4.000000000 | 4.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 14 | 4 | 4.000000000 | 4.000000000 | 4.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 15 | 4 | 4.000000000 | 4.000000000 | 4.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 17 | 5 | 4.675530100 | 4.675530100 | 4.675530094 | +1.321e-11 | +6.487e-09 | match | relay:hop:lattice(t=45,a=0.000,b=0.125,L=4.720):shake |
| 18 | 5 | 4.822875663 | 4.822875659 | 4.822875656 | +3.580e-09 | +7.159e-09 | match | polish(lattice(t=25,a=0.000,b=0.500,L=4.910)) |
| 19 | 5 | 4.885618090 | 4.885618090 | 4.885618083 | -2.905e-10 | +6.814e-09 | match | relay:kick |
| 20 | 5 | 5.000000000 | 5.000000000 | 5.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 21 | 5 | 5.000000000 | 5.000000000 | 5.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 22 | 5 | 5.000000000 | 5.000000000 | 5.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 23 | 5 | 5.000000000 | 5.000000000 | 5.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 24 | 5 | 5.000000000 | 5.000000000 | 5.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 26 | 6 | 5.621320352 | 5.621320352 | 5.621320344 | -3.080e-10 | +8.349e-09 | match | relay:kick |
| 27 | 6 | 5.707106790 | 5.707106790 | 5.707106781 | +8.882e-16 | +8.828e-09 | match | lattice(t=45,a=0.000,b=0.000,L=5.720) |
| 28 | 6 | 5.824444626 | 5.824444626 | 5.824444617 | -4.084e-11 | +9.030e-09 | match | relay:hop:lattice(t=45,a=0.500,b=0.500,L=5.840):retilt_group |
| 29 | 6 | 5.953936564 | 5.934341815 | 5.933833463 | +1.959e-02 | +2.010e-02 | worse | relay:hop:incumbent:shift_line |
| 30 | 6 | 6.000000000 | 6.000000000 | 6.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 31 | 6 | 6.000000000 | 6.000000000 | 6.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 32 | 6 | 6.000000000 | 6.000000000 | 6.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 33 | 6 | 6.000000000 | 6.000000000 | 6.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 34 | 6 | 6.000000000 | 6.000000000 | 6.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 35 | 6 | 6.000000000 | 6.000000000 | 6.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 37 | 7 | 6.598619620 | 6.598619620 | 6.598619609 | -2.503e-10 | +1.047e-08 | match | relay:kick |
| 38 | 7 | 6.707106792 | 6.707106792 | 6.707106781 | -1.221e-10 | +1.071e-08 | match | relay:kick |
| 39 | 7 | 6.822875667 | 6.810722094 | 6.810722083 | +1.215e-02 | +1.215e-02 | worse | relay:kick |
| 40 | 7 | 6.828427136 | 6.828427136 | 6.828427125 | -1.424e-10 | +1.085e-08 | match | relay:kick |
| 41 | 7 | 6.949747479 | 6.926693106 | 6.926693094 | +2.305e-02 | +2.305e-02 | worse | relay:kick |
| 42 | 7 | 7.000000000 | 7.000000000 | 7.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 43 | 7 | 7.000000000 | 7.000000000 | 7.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 44 | 7 | 7.000000000 | 7.000000000 | 7.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 45 | 7 | 7.000000000 | 7.000000000 | 7.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 46 | 7 | 7.000000000 | 7.000000000 | 7.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 47 | 7 | 7.000000000 | 7.000000000 | 7.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |
| 48 | 7 | 7.000000000 | 7.000000000 | 7.000000000 | +0.000e+00 | +0.000e+00 | grid_both | grid |

Class counts: match=12 [5, 10, 11, 17, 18, 19, 26, 27, 28, 37, 38, 40], worse=3 [29, 39, 41], better=0 [], grid_both=27 [2, 3, 6, 7, 8, 12, 13, 14, 15, 20, 21, 22, 23, 24, 30, 31, 32, 33, 34, 35, 42, 43, 44, 45, 46, 47, 48]
BELOW BEST-KNOWN by >1e-7: none
Square n (trivial) run L == k check: True

## Totals n=1..49

| grid | run | reference | best known |
|---|---|---|---|
| 4.861348 | 4.104794 | 4.095608 | 4.095514 |

fraction (grid-run)/(grid-ref) = 0.9880; (grid-run)/(grid-bk) = 0.9879; run-ref = +0.009185; run-bk = +0.009280

## Phases

| phase | seconds | total score after | n below grid |
|---|---|---|---|
| A1 lattice sweep | 37.3 | 4.144162 | 14 |
| A2 multi-lattice members | 56.0 | 4.143224 | 14 |
| B closure | 0.9 | 4.143224 | 14 |
| C polish | 1.0 | 4.125596 | 14 |
| B closure | 0.4 | 4.125596 | 14 |
| D relay | 1688.6 | 4.104794 | 15 |
| B closure | 0.4 | 4.104794 | 15 |

Note: 'total' in phases is the book's own figure (as logged), not independently verified.

Per-phase contribution (delta of logged total; first is vs grid 4.861348):
- A1 lattice sweep: -0.717187
- A2 multi-lattice members: -0.000938
- B closure: -0.000000
- C polish: -0.017628
- B closure: +0.000000
- D relay: -0.020802
- B closure: +0.000000

Event counts: {'start': 1, 'phase': 7, 'improve': 7, 'done': 1}

### improve events

| t | n | L_before | L | how |
|---|---|---|---|---|
| 216.9 | 11 | 3.8867460337224946 | 3.877083592058822 | loose_kick |
| 337.2 | 17 | 4.7071067880149755 | 4.675530100091315 | hop:lattice(t=45,a=0.000,b=0.125,L=4.720):shake |
| 337.2 | 29 | 6.0 | 5.96037857119649 | hop:del(double(k=6,j=3,line_r=2,L=6.000)):replace_hot |
| 457.6 | 39 | 6.828427135695943 | 6.822875666723237 | hop:del15(lattice(t=45,a=0.500,b=0.500,L=6.900)):shake |
| 578.1 | 37 | 6.598831433370669 | 6.598619619832577 | kick |
| 698.6 | 29 | 5.96037857119649 | 5.953936564280484 | hop:incumbent:shift_line |
| 1059.5 | 28 | 5.828427133513106 | 5.824444625703901 | hop:lattice(t=45,a=0.500,b=0.500,L=5.840):retilt_group |

slice_error events: 0

certify_failed events: 0

## Top-segment claim (method.md sec. 11)

k=3: block n=5..9 (k^2 itself always grid); on grid [6, 7, 8, 9]; below grid [5]; top-segment holds: True
k=4: block n=10..16 (k^2 itself always grid); on grid [12, 13, 14, 15, 16]; below grid [10, 11]; top-segment holds: True
k=5: block n=17..25 (k^2 itself always grid); on grid [20, 21, 22, 23, 24, 25]; below grid [17, 18, 19]; top-segment holds: True
k=6: block n=26..36 (k^2 itself always grid); on grid [30, 31, 32, 33, 34, 35, 36]; below grid [26, 27, 28, 29]; top-segment holds: True
k=7: block n=37..49 (k^2 itself always grid); on grid [42, 43, 44, 45, 46, 47, 48, 49]; below grid [37, 38, 39, 40, 41]; top-segment holds: True