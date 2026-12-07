"""Continuous search stages built on the LP squeeze (lp.py) and the overlap energy (energy.py).

polish       squeeze, then alternate compress and squeeze while the side decreases
hop          basin hopping on log E at a fixed side, cyclic temperature
finish       a layout feasible at side L: compress, squeeze
kick_climb   inflate, kick, relax, compress, polish; simulated-annealing acceptance on the side
loose_kicks  the same with larger inflation and no polish inside the loop
relay_slice  one time slice of the relay for one n (the unit of work of pipeline.py)
"""
import math
import time

import numpy as np

from . import energy, geom, moves
from .lp import squeeze

E_FEAS = energy.E_FEAS
GAP_TOL = -1e-9


def feasible(P):
    return P is not None and geom.min_gap(P) >= GAP_TOL


def polish(P, sq_time=8.0, nlp_time=6.0, rounds=3):
    """Squeeze, then alternate compress -> squeeze while the side decreases.

    Returns (P, L), or (None, inf) if the squeeze could not make the input feasible.
    Both steps are monotone, so the result is never larger than the repaired input.
    """
    P = squeeze(P, rotate=True, time_limit=sq_time)
    if not feasible(P):
        return None, math.inf
    best = (P, geom.L_of(P))
    for _ in range(rounds):
        Q = geom.normalize(best[0])
        Q, _ = energy.compress(Q, geom.side_length(Q) * (1 + 1e-12), step0=0.004, step_min=1e-9,
                               deadline=time.perf_counter() + nlp_time)
        if energy.true_side(Q) > best[1] - 1e-10:
            break
        R = squeeze(geom.normalize(Q), rotate=True, time_limit=sq_time)
        if feasible(R) and geom.L_of(R) < best[1] - 1e-11:
            best = (R, geom.L_of(R))
        else:
            break
    return best


def hop(P, L, rng, deadline, T_hi=2.0, T_lo=0.1, cycle=40, reset=80, maxiter=6000):
    """Basin hopping on log E(.; L) at fixed L.

    A move is accepted if it lowers E, else with probability exp(-(log E' - log E) / T), where
    T falls geometrically from T_hi to T_lo over `cycle` steps and then restarts. After `reset`
    steps without a new best the walk returns to the best layout.
    Returns (P_best, E_best, info); E_best < E_FEAS means a feasible layout at side L.
    """
    P, E, _ = energy.minimize_overlap(P, L, maxiter=maxiter)
    best, cur = (P.copy(), E), (P, E)
    steps, since, hit = 0, 0, None
    while time.perf_counter() < deadline and best[1] >= E_FEAS:
        T = T_hi * (T_lo / T_hi) ** ((steps % cycle) / cycle)
        Q, mv = moves.hop_move(cur[0], L, rng)
        Q, Eq, _ = energy.minimize_overlap(Q, L, maxiter=maxiter)
        steps += 1
        dl = math.log(max(Eq, 1e-300)) - math.log(max(cur[1], 1e-300))
        if dl < 0 or rng.random() < math.exp(-dl / T):
            cur = (Q, Eq)
            if Eq < best[1]:
                best, since = (Q.copy(), Eq), 0
                if Eq < E_FEAS:
                    hit = mv
                continue
        since += 1
        if since >= reset:
            cur, since = (best[0].copy(), best[1]), 0
    return best[0], best[1], {"steps": steps, "hit_move": hit}


def finish(P, L, deadline):
    """P feasible at side L (E < E_FEAS): compress further, then squeeze. Returns (P, L) or None."""
    P, _ = energy.compress(P, L, step0=0.002, step_min=1e-7,
                           deadline=min(deadline, time.perf_counter() + 20))
    P = geom.normalize(P)
    Ps = squeeze(P, rotate=True, time_limit=20.0)
    if feasible(Ps) and geom.L_of(Ps) <= geom.L_of(P) + 1e-9:
        P = Ps
    return (P, geom.L_of(P)) if feasible(P) else None


def _kick_once(P, L, rng, inflations, kicks, compress_step, compress_time):
    """Inflate, kick, relax, compress. Returns (layout, side) or None if the kick stays infeasible."""
    mv = kicks[int(rng.integers(len(kicks)))]
    L0 = L * (1 + float(rng.choice(inflations)))
    R = geom.normalize(P)
    R[:, :2] *= L0 / L
    R = moves.kick_move(R, L0, mv, rng)
    R, E, _ = energy.minimize_overlap(R, L0, maxiter=6000)
    if E >= E_FEAS:
        return None
    R, _ = energy.compress(R, L0, step0=compress_step, step_min=1e-6,
                           deadline=time.perf_counter() + compress_time)
    R = geom.normalize(R)
    return R, energy.true_side(R), mv


def kick_climb(P, L, rng, deadline, T_rel=2e-4, window=0.01):
    """Tight kicks with polish. P must be feasible with side L.

    Step: inflate by 0.4% or 1%, apply swap / tilt / shift, relax, compress; if the result is
    within `window` of the current side, polish it. Accept if the side decreased, else with
    probability exp(-(L' - L) / T), T falling linearly from T_rel * L to 0.
    Returns (P_best, L_best).
    """
    best = cur = (P, L)
    t0, budget = time.perf_counter(), max(1.0, deadline - time.perf_counter())
    while time.perf_counter() < deadline:
        r = _kick_once(cur[0], cur[1], rng, (0.004, 0.01), ("swap", "tilt", "tilt", "shift"), 0.01, 5.0)
        if r is None or r[1] > cur[1] + window:
            continue
        Q, Lq = polish(r[0], sq_time=5.0, nlp_time=3.0)
        if Q is None:
            continue
        T = T_rel * cur[1] * max(0.0, 1 - (time.perf_counter() - t0) / budget)
        if Lq < cur[1] - 1e-10 or (T > 0 and rng.random() < math.exp(-(Lq - cur[1]) / T)):
            cur = (Q, Lq)
        if Lq < best[1] - 1e-10:
            best = (Q, Lq)
    return best


def loose_kicks(P, L, rng, deadline, T_rel=5e-4):
    """Kicks while the layout is loose: inflate by 1-4%, kick, relax, compress (no polish inside).
    The best layout is polished once at the end. Returns (P_best, L_best)."""
    best = cur = (P, L)
    t0, budget = time.perf_counter(), max(1.0, deadline - time.perf_counter())
    while time.perf_counter() < deadline:
        r = _kick_once(cur[0], cur[1], rng, (0.01, 0.02, 0.04), ("swap", "tilt", "shift", "swap", "replace"),
                       0.004, 6.0)
        if r is None:
            continue
        T = T_rel * cur[1] * max(0.0, 1 - (time.perf_counter() - t0) / budget)
        if r[1] < cur[1] - 1e-10 or (T > 0 and rng.random() < math.exp(-(r[1] - cur[1]) / T)):
            cur = (r[0], r[1])
        if r[1] < best[1] - 1e-10:
            best = (r[0], r[1])
    if best[1] < L - 1e-10:
        Q, Lq = polish(best[0], sq_time=8.0, nlp_time=5.0)
        if Q is not None and Lq <= best[1] + 1e-9:
            best = (Q, Lq)
        elif not feasible(best[0]):
            best = (P, L)
    return best


def deficit(n, L, d_min=2e-4, rel=1e-3):
    """How far below the incumbent side the hop is run: max(d_min, rel * (L - sqrt(n)))."""
    return max(d_min, rel * (L - math.sqrt(n)))


def relay_slice(n, P_inc, seeds, seconds, seed):
    """One time slice of the relay for n.

    P_inc : incumbent layout for n (may be the grid).
    seeds : list of (tag, layout with n squares); they need not be feasible or tight.
    Schedule for a non-grid incumbent: 30% tight kicks, 50% seed screening and hops, 20% loose
    kicks. A grid incumbent gets no kicks (they cannot leave the grid); all time goes to seeds.

    Returns {"n", "L0", "L", "P", "how", "events"}: the best feasible layout found (the incumbent
    if nothing improved) and a short provenance string.
    """
    t0 = time.perf_counter()
    end = t0 + seconds
    rng = np.random.default_rng(seed)
    events = []
    best = (geom.normalize(P_inc), geom.L_of(P_inc))
    L0 = best[1]
    how = "incumbent"
    on_grid = L0 >= geom.grid_side(n) - 1e-9

    def offer(Q, Lq, tag):
        nonlocal best, how
        if Q is not None and feasible(Q) and Lq < best[1] - 1e-10:
            best, how = (geom.normalize(Q), Lq), tag
            events.append((round(time.perf_counter() - t0, 1), tag, Lq))

    if not on_grid:
        Q, Lq = polish(best[0], sq_time=6.0, nlp_time=4.0)
        offer(Q, Lq, "polish")
        Q, Lq = kick_climb(best[0], best[1], rng, t0 + 0.30 * seconds)
        offer(Q, Lq, "kick")

    # --- seeds: screen at the hop side, then hop the lowest-energy structure clusters
    hop_end = end if on_grid else t0 + 0.80 * seconds
    Lt = best[1] - deficit(n, best[1])
    queue = {}
    pool = [("incumbent", best[0])] + list(seeds)
    for tag, S in pool:
        if time.perf_counter() > hop_end - 2:
            break
        if len(S) != n:
            continue
        Q, E, _ = energy.minimize_overlap(geom.fit(S, Lt), Lt, maxiter=6000)
        if E < E_FEAS:
            r = finish(Q, Lt, hop_end)
            if r is not None:
                offer(r[0], r[1], f"seed:{tag}")
                Lt = best[1] - deficit(n, best[1])
            continue
        sig = geom.signature(S)
        if sig not in queue or E < queue[sig]["E"]:
            queue[sig] = {"tag": tag, "P": Q, "E": E, "visits": 0}
    queue = list(queue.values())
    while queue and time.perf_counter() < hop_end - 3:
        queue.sort(key=lambda q: (q["visits"], q["E"]))
        q = queue[0]
        q["visits"] += 1
        Lt = best[1] - deficit(n, best[1])
        Pb, Eb, info = hop(geom.fit(q["P"], Lt), Lt, rng, min(hop_end, time.perf_counter() + 30.0))
        if Eb < E_FEAS:
            r = finish(Pb, Lt, hop_end)
            if r is not None:
                offer(r[0], r[1], f"hop:{q['tag']}:{info['hit_move']}")
                q.update(P=r[0], E=1.0)
        elif Eb < q["E"]:
            q.update(P=Pb, E=Eb)

    if best[1] < geom.grid_side(n) - 1e-9 and time.perf_counter() < end - 5:
        Q, Lq = loose_kicks(best[0], best[1], rng, end)
        offer(Q, Lq, "loose_kick")
    return {"n": n, "L0": L0, "L": best[1], "P": best[0], "how": how, "events": events}
