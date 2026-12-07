import sys, json, math
sys.path.insert(0,'verification/v4_robustness'); sys.path.insert(0,'.')
import indep
r = indep.analyse('out/v4_warm/submission.csv'); Ls = r.pop('Ls')
ref = json.load(open('verification/v4_robustness/ref_L.json'))
print({k: (v if k not in ('below_grid','match_best') else len(v)) for k,v in r.items()})
worse=[(int(n), Ls[int(n)]-ref[n]) for n in ref if Ls[int(n)]-ref[n] > 0]
print('max positive diff', max([d for _,d in worse], default=0), 'n worse count', len(worse))
print('violations >3e-9:', [(n,d) for n,d in worse if d>3e-9])
imp=[(int(n), ref[n], Ls[int(n)]) for n in ref if ref[n]-Ls[int(n)]>1e-7]
print('improved >1e-7:', imp)
print('total score', r['score'])
