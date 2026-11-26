import sys,json,hashlib,glob,os
sys.path.insert(0,'verification/v4_robustness'); sys.path.insert(0,'.')
import indep
for d in ['detA','detB','nmax1','nmax2','nmax4','nmax5','nmax9','workers1','relay05','relay15','relay3','seed0','seed9','warmov']:
    p=f'out/v4_{d}'
    r=indep.analyse(p+'/submission.csv'); Ls=r.pop('Ls',{})
    s=json.load(open(p+'/summary.json'))
    ph=[(x['phase'].split()[0], x['seconds']) for x in s['phases']]
    mism=[ (row['n'],row['L'],Ls[row['n']]) for row in s['per_n'] if abs(row['L']-Ls[row['n']])>1e-9]
    logs=open(p+'/log.jsonl').read()
    print(d,'puzzles',r['n_puzzles'],'rej',r['rejected'],'badcount',r['wrongcount'],'score %.6f'%r['score'],'summary %.6f'%s['total_score'],'mism',mism,'elapsed',s['elapsed_seconds'],'cfg_min',s['config']['minutes'],'phases',ph,'below',len(r['below_grid']),'slice_err' in logs, 'certify_failed' in logs, 'improve' in logs)
# determinism
a,b=[open(f'out/v4_det{x}/submission.csv','rb').read() for x in 'AB']
print('submission byte-identical:',a==b, hashlib.md5(a).hexdigest(), hashlib.md5(b).hexdigest())
sa,sb=[json.load(open(f'out/v4_det{x}/summary.json')) for x in 'AB']
diff=[(x['n'],x['L'],y['L'],x['source'],y['source']) for x,y in zip(sa['per_n'],sb['per_n']) if x['L']!=y['L'] or x['source']!=y['source']]
print('per-n diffs',diff)
print('totals',sa['total_score'],sb['total_score'])
