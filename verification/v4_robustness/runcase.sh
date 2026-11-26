#!/bin/bash
# usage: runcase.sh NAME args...   (runs python -m sqrelay args, logs to verification/v4_robustness/logs/NAME.*)
cd /d/Files/SqInSq/.worktrees/relay-method
PY=/c/Users/wwg20/anaconda3/envs/sqinsq/python.exe
name=$1; shift
D=verification/v4_robustness/logs; mkdir -p $D
powershell -NoProfile -File verification/v4_robustness/procs.ps1 > $D/$name.procs_before.txt
s=$(date +%s.%N)
timeout 1500 $PY -m sqrelay "$@" > $D/$name.out 2> $D/$name.err
rc=$?
e=$(date +%s.%N)
sleep 3
powershell -NoProfile -File verification/v4_robustness/procs.ps1 > $D/$name.procs_after.txt
echo "$name rc=$rc wall=$(awk "BEGIN{print $e-$s}")" | tee $D/$name.meta
