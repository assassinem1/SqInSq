#!/bin/bash
cd /d/Files/SqInSq/.worktrees/relay-method
R=verification/v4_robustness/runcase.sh
Q="--workers 2 --quick --no-relay"
$R detA run --out out/v4_detA --n-max 30 --minutes 5 --seed 5 $Q
$R detB run --out out/v4_detB --n-max 30 --minutes 5 --seed 5 $Q
for n in 1 2 4 5 9; do $R nmax$n run --out out/v4_nmax$n --n-max $n --minutes 2 --seed 1 $Q; done
$R workers1 run --out out/v4_workers1 --n-max 12 --minutes 3 --seed 1 --workers 1 --quick --no-relay
$R relay05 run --out out/v4_relay05 --n-max 12 --minutes 0.5 --seed 1 --workers 2 --quick
$R seed0 run --out out/v4_seed0 --n-max 20 --minutes 4 --seed 0 $Q
$R seed9 run --out out/v4_seed9 --n-max 20 --minutes 4 --seed 9 $Q
$R warm_overlap run --out out/v4_warmov --n-max 12 --minutes 2 --seed 1 --warm verification/v4_robustness/in/overlap_warm.csv $Q

$R relay15 run --out out/v4_relay15 --n-max 12 --minutes 1.5 --seed 1 --workers 2 --quick
$R relay3_n30 run --out out/v4_relay3 --n-max 30 --minutes 3 --seed 1 --workers 2 --quick
echo ALLDONE > verification/v4_robustness/logs/ALLDONE
