"""Recompute the numbers quoted in docs/method.md section 13 / README (cheap geometry only, no mpmath)."""
import json, math, sys
sys.path.insert(0, '.')
import numpy as np
from sqrelay import geom, store
ref = store.read_layouts('results/reference_n1_100.csv')
bk = {int(k): float(v) for k, v in json.load(open('data/best_known.json')).items()}
sc = lambda n, L: max(0.0, L / math.sqrt(n) - 1)
refL = {n: min(geom.grid_side(n), geom.L_of(ref[n])) for n in range(1, 101)}
print('ref total (geom side)', sum(sc(n, refL[n]) for n in range(1, 101)))
print('grid total', sum(sc(n, geom.grid_side(n)) for n in range(1, 101)))
print('best known total', sum(bk[n] / math.sqrt(n) - 1 for n in range(1, 101)))
print('ref n<=30', sum(sc(n, refL[n]) for n in range(1, 31)))
d = json.load(open('out/smoke/summary.json'))
sm = {r['n']: r['L'] for r in d['per_n']}
print('smoke total', d['total_score'], 'n<=30 best known', sum(bk[n]/math.sqrt(n)-1 for n in range(1,31)))
for n in range(1, 31):
    if abs(sm[n] - refL[n]) < 1e-6 and sm[n] < geom.grid_side(n) - 1e-9: print('smoke==ref below grid', n, sm[n])
for n in (28, 29):
    print(n, 'smoke', sm[n], 'ref', refL[n])
print('smoke below grid', [n for n in sm if sm[n] < geom.grid_side(n) - 1e-9])
print('ref below grid n<=30', [n for n in range(1,31) if refL[n] < geom.grid_side(n)-1e-9])
