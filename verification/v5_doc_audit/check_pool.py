import sys; sys.path.insert(0, ".")
from sqrelay import candidates as cand, structure
import math
for L in (4.5, 7.4, 9.4, 9.99):
    C, t, g = cand.build_pool(L, [(math.radians(45), .3, .3)])
    cl = cand.point_cliques(C)
    print(L, "candidates", len(C), "tilted", int(t.sum()), "cliques", len(cl), "conflicts", len(cand.conflicts(C, g)))
