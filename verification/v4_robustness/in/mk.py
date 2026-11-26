import csv
rows=list(csv.reader(open('results/reference_n1_100.csv')))
h,body=rows[0],rows[1:]
def sel(ns): return [r for r in body if int(r[1]) in ns]
def write(p,rs):
    with open(p,'w',newline='') as f:
        w=csv.writer(f); w.writerow(h)
        for i,r in enumerate(rs): w.writerow([i]+r[1:])
write('verification/v4_robustness/in/partial.csv', sel({1,2,5,10,11}))
# overlapping: n=5 layout with square 4 moved onto square 0; plus good n=2
rs=sel({2,5})
for r in rs:
    if r[1]=='5' and r[2]=='4': r[3]='0.6'; r[4]='0.6'
write('verification/v4_robustness/in/overlap.csv', rs)
# overlap for warm test (n=10 only overlapping, plus valid 5)
rs=sel({5,10})
for r in rs:
    if r[1]=='10' and r[2]=='3': r[3]=r[3]; 
for r in rs:
    if r[1]=='10' and r[2]=='1': r[3]=rs[[x[1:3] for x in rs].index(['10','0'])][3]; r[4]=rs[[x[1:3] for x in rs].index(['10','0'])][4]
write('verification/v4_robustness/in/overlap_warm.csv', rs)
