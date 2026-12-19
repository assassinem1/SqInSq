"""Structure selection by integer programming.

For a fixed container side L and a candidate pool C (candidates.py):

    max  sum_c w_c x_c
    s.t. x_c + x_d <= 1                    for every conflicting pair (c, d)            (conflict)
         sum_{c in K} x_c <= 1             for every point-cover clique K               (cover)
         sum_{c axis, c crosses l} x_c <= floor(L) - r   for interior lines l           (line, optional)
         sum_{c tilted} x_c >= m                                                         (tilt, optional)
         sum_c x_c = n                                                                   (count, optional)
         x binary.

Any feasible x is an overlap-free packing of sum x squares in [0, L]^2, because every pair of
chosen candidates has a non-negative separating-axis gap. With w = 1 this is a maximum
independent set of the conflict graph.

Solver: Gurobi, one thread, fixed seed.
"""
import math

import numpy as np
import scipy.sparse as sp

from . import candidates as cand

STATUS = {2: "OPTIMAL", 3: "INFEASIBLE", 9: "TIME_LIMIT", 15: "OBJ_STOP", 16: "BD_STOP"}
IP_TIME_LIMIT_SECONDS = 60.0
_ENV = None


def _env():
    global _ENV
    if _ENV is None:
        import gurobipy as gp
        _ENV = gp.Env(params={"OutputFlag": 0, "Threads": 1, "Seed": 0})
    return _ENV


class StructureIP:
    """The set-packing model for one candidate pool."""

    def __init__(self, C, tilted, gid=None, slack=0.0, cliques=True):
        import gurobipy as gp
        self.C, self.tilted = C, np.asarray(tilted, bool)
        N = len(C)
        self.m = gp.Model(env=_env())
        self.x = self.m.addMVar(N, vtype=gp.GRB.BINARY)
        pairs = cand.conflicts(C, gid, slack=slack)
        if len(pairs):
            A = sp.csr_matrix((np.ones(2 * len(pairs)), (np.repeat(np.arange(len(pairs)), 2), pairs.ravel())),
                              shape=(len(pairs), N))
            self.m.addMConstr(A, self.x, "<", np.ones(len(pairs)))
        cl = cand.point_cliques(C) if cliques and 0 < N <= 3000 else []
        if cl:
            r = np.concatenate([np.full(len(k), i) for i, k in enumerate(cl)])
            A = sp.csr_matrix((np.ones(len(r)), (r, np.concatenate(cl))), shape=(len(cl), N))
            self.m.addMConstr(A, self.x, "<", np.ones(len(cl)))
        self.stats = {"candidates": N, "tilted_candidates": int(self.tilted.sum()),
                      "conflicts": int(len(pairs)), "cliques": len(cl), "line_rows": 0}

    # ------------------------------------------------------------------ optional constraints
    def add_min_tilted(self, m):
        """At least m tilted squares (forbids the plain grid)."""
        idx = np.flatnonzero(self.tilted)
        if len(idx) < m:
            self.m.addConstr(self.x.sum() <= -1)          # impossible: make the model infeasible
        else:
            self.m.addConstr(self.x[idx].sum() >= m)

    def add_line_limit(self, L, r=2, interior_only=True):
        """At most floor(L) - r axis-aligned squares on any horizontal or vertical line.

        With interior_only, only lines 1 < c < L - 1 are constrained: rows and columns that lie
        against a wall may stay full. Returns the number of rows added.
        """
        K = int(math.floor(L + 1e-9))
        ax = np.flatnonzero(~self.tilted)
        if len(ax) == 0:
            return 0
        xlo, xhi, ylo, yhi = cand.extents(self.C)
        nrow = 0
        for lo, hi in ((ylo, yhi), (xlo, xhi)):
            c = cand.axis_lines(lo[ax], hi[ax])
            if interior_only:
                c = c[(c > 1 + 1e-6) & (c < L - 1 - 1e-6)]
            if len(c) == 0:
                continue
            M = cand.crossing(lo[ax], hi[ax], c)
            M = np.unique(M[M.sum(1) > K - r], axis=0)     # only rows that can be violated
            if len(M):
                rr, cc = np.nonzero(M)
                A = sp.csr_matrix((np.ones(len(rr)), (rr, cc)), shape=M.shape)
                self.m.addMConstr(A, self.x[ax], "<", np.full(len(M), float(K - r)))
                nrow += len(M)
        self.stats["line_rows"] += nrow
        return nrow

    # ------------------------------------------------------------------ solves
    def max_count(self, weights=None, target=None, time_limit=IP_TIME_LIMIT_SECONDS):
        """Maximum (weighted) number of squares. Returns (chosen indices, status, bound).

        target: stop as soon as `target` squares are found, or the bound proves it impossible.
        """
        import gurobipy as gp
        m, x = self.m, self.x
        w = np.ones(len(self.C)) if weights is None else np.asarray(weights, float)
        m.setObjective(w @ x, gp.GRB.MAXIMIZE)
        m.Params.TimeLimit = time_limit
        if target is not None:
            m.Params.BestObjStop, m.Params.BestBdStop = target - 0.5, target - 0.6
        m.optimize()
        if target is not None:
            m.Params.BestObjStop, m.Params.BestBdStop = math.inf, -math.inf
        status = STATUS.get(m.Status, str(m.Status))
        if m.SolCount == 0:
            return np.zeros(0, int), status, (m.ObjBound if m.Status != 3 else -1.0)
        return np.flatnonzero(x.X > 0.5), status, m.ObjBound

    def lp_bound(self, time_limit=5.0):
        """Value of the LP relaxation of max sum x (None if it did not solve)."""
        import gurobipy as gp
        self.m.setObjective(self.x.sum(), gp.GRB.MAXIMIZE)
        self.m.update()
        r = self.m.relax()
        r.Params.TimeLimit = time_limit
        r.optimize()
        return r.ObjVal if r.Status == 2 else None

    def solve_exact(self, n, weights=None, time_limit=IP_TIME_LIMIT_SECONDS):
        """Exactly n squares, maximizing weights @ x. Returns (indices or None, status)."""
        import gurobipy as gp
        m, x = self.m, self.x
        con = m.addConstr(x.sum() == n)
        w = np.zeros(len(self.C)) if weights is None else np.asarray(weights, float)
        m.setObjective(w @ x, gp.GRB.MAXIMIZE)
        m.Params.TimeLimit = time_limit
        m.optimize()
        status = STATUS.get(m.Status, str(m.Status))
        sol = np.flatnonzero(x.X > 0.5) if m.SolCount else None
        m.remove(con)
        return sol, status


# ----------------------------------------------------------------------------- one-call helpers

def lattice_fill(L, theta, a, b, time_limit=IP_TIME_LIMIT_SECONDS):
    """Single tilted lattice plus corner-anchored axis squares, chosen by a maximum independent
    set. Axis squares get weight 1 + 1e-4, so tilted squares appear only when they add a square.

    Returns (layout (N, 3), status, number of tilted squares).
    """
    C, tilted, gid = cand.build_pool(L, [(theta, a, b)])
    ip = StructureIP(C, tilted, gid, cliques=False)
    sel, status, _ = ip.max_count(weights=np.where(tilted, 1.0, 1.0 + 1e-4), time_limit=time_limit)
    return C[sel], status, int(tilted[sel].sum())


def member_fill(L, member, line_r=0, min_tilted=0, target=None, time_limit=IP_TIME_LIMIT_SECONDS):
    """Several lattices and optional ragged lines, with optional line limit and tilt floor.

    member: dict with "specs" (lattice tuples), "corners" (corner-set name), "ragged" (list).
    Returns (layout, status, number of tilted squares, model statistics).
    """
    C, tilted, gid = cand.build_pool(L, member["specs"], cand.CORNER_SETS[member.get("corners", "all")],
                                     member.get("ragged", ()))
    ip = StructureIP(C, tilted, gid)
    if line_r:
        ip.add_line_limit(L, r=line_r)
    if min_tilted:
        ip.add_min_tilted(min_tilted)
    sel, status, bound = ip.max_count(weights=np.where(tilted, 1.0, 1.0 + 1e-4), target=target,
                                      time_limit=time_limit)
    return C[sel], status, int(tilted[sel].sum()), dict(ip.stats, bound=bound)


def random_member(rng, kind, L):
    """A random multi-lattice member. Kinds:

    double  45 degrees plus one angle in [4, 36] degrees
    band    two angles in [36, 45] degrees (a two-row tilted band), sometimes two opposite corners only
    block   a shallow angle in [10, 25] degrees, half the time a second one 1-5 degrees away,
            with 2-6 ragged lines (a tilted block in a ragged frame)
    """
    lat = lambda t: (float(t), float(rng.random()), float(rng.random()))
    flip = lambda t: math.pi / 2 - t if rng.random() < 0.5 else t
    K = int(math.floor(L + 1e-9))
    corners, nr = "all", 0
    if kind == "double":
        specs = [lat(45 * cand.DEG), lat(flip(rng.uniform(4, 36) * cand.DEG))]
    elif kind == "band":
        specs = [lat(rng.uniform(36, 45) * cand.DEG), lat(rng.uniform(36, 45) * cand.DEG)]
        corners = str(rng.choice(["all", "diagA", "diagB"]))
        nr = int(rng.integers(0, 4))
    elif kind == "block":
        t = rng.uniform(10, 25) * cand.DEG
        specs = [lat(flip(t))]
        if rng.random() < 0.5:
            specs.append(lat(flip(t + rng.uniform(1, 5) * cand.DEG)))
        nr = int(rng.integers(2, 7))
    else:
        raise ValueError(kind)
    ragged = []
    for _ in range(nr):
        i = float(rng.integers(0, max(1, K // 2)))
        w = L - 1 - i if rng.random() < 0.5 else i
        ragged.append((str(rng.choice(["col", "row"])), w, float(rng.uniform(0.05, 0.95))))
    return {"kind": kind, "specs": specs, "corners": corners, "ragged": ragged}
