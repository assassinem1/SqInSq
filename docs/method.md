# The relay method for packing unit squares in a square

This document describes the workflow implemented in the `sqrelay` package: what each stage
computes, the mathematics behind it, and why the stages are chained the way they are.
Section 12 says where each piece came from in the experiments and what was left out.

## 1. Problem and notation

Pack $n$ unit squares, each free to rotate, without overlap into the smallest axis-aligned square
container $[0, L]^2$. A layout is $P = (x_i, y_i, \theta_i)_{i=1}^n$ with centre $c_i = (x_i, y_i)$
and angle $\theta_i$; only $\theta_i \bmod \pi/2$ matters. Square $i$ has edge directions

$$e_1(\theta) = (\cos\theta, \sin\theta), \qquad e_2(\theta) = (-\sin\theta, \cos\theta).$$

The score of a set of layouts for $n = 1, \dots, N$ is $\sum_n (L_n/\sqrt n - 1)$; lower is better.
The trivial packing is the grid with $L = k := \lceil \sqrt n\, \rceil$.

## 2. Geometry

**Half-extent.** The projection of a unit square with angle $\theta$ onto a coordinate axis has
half-length

$$h(\theta) = \tfrac12\left(|\cos\theta| + |\sin\theta|\right) \in [\tfrac12, \tfrac{\sqrt2}{2}].$$

More generally, for a unit vector $u$ the half-length of the projection of square $i$ on $u$ is
$\tfrac12(|u\cdot e_1(\theta_i)| + |u\cdot e_2(\theta_i)|)$. If $u$ is an edge normal of square
$i$ this is $\tfrac12$, and for the other square $j$ it is $h(\theta_i - \theta_j)$.

**Containment.** Square $i$ lies in $[0, L]^2$ iff

$$h(\theta_i) \le x_i \le L - h(\theta_i), \qquad h(\theta_i) \le y_i \le L - h(\theta_i).$$

**Separation.** By the separating axis theorem two convex polygons have disjoint interiors iff
some edge normal of one of them separates them. For unit squares $i, j$ the four candidate axes
are $U_{ij} = \{e_1(\theta_i), e_2(\theta_i), e_1(\theta_j), e_2(\theta_j)\}$, and on each of them
the two half-projections add up to the same *reach*

$$\rho_{ij} = \tfrac12 + h(\theta_i - \theta_j) \;\ge\; 1 .$$

Define the signed gap

$$g_{ij}(P) = \max_{u \in U_{ij}} \; |u \cdot (c_j - c_i)| - \rho_{ij}. \tag{1}$$

Then $g_{ij} \ge 0$ iff the interiors are disjoint; $g_{ij} > 0$ is the separation distance on the
best axis and $-g_{ij} > 0$ is the penetration depth. Two consequences are used throughout:

* *Fixing the axis is conservative.* For any fixed $u \in U_{ij}$,
  $u\cdot(c_j - c_i) \ge \rho_{ij}$ is sufficient for disjointness, and it is **linear in the
  centres** when the angles are fixed.
* *Far pairs.* A unit square lies in the disc of radius $\sqrt2/2$ about its centre, so two squares
  with $\|c_i - c_j\| > \sqrt2$ cannot touch, whatever their angles.

A layout is feasible in side $L$ iff all containment inequalities hold and $g_{ij} \ge 0$ for all
pairs. `geom.pair_gaps` evaluates (1) for all pairs at once.

## 3. Overview

```
A  structure   candidate pool at side L  ->  integer program picks the squares
               -> translation LP compacts the layout                          (discrete choice)
B  closure     delete a square (n+1 -> n), strip extension (n -> n + 2 floor(L) + 1)
C  polish      rotation SLP ("squeeze") alternated with energy compression    (local optimum)
D  relay       per n, in time slices:
                 kicks on the incumbent        inflate, perturb, relax, compress, polish
                 hops on the seeds             basin hopping on the overlap energy at a side
                                               just below the incumbent
                 loose kicks                   the same with larger inflation
               every result goes back to the book and seeds the next slices
```

The **book** stores per $n$ the best feasible layout and up to six *seeds* of distinct structure.
The division of labour is the main idea: the integer program is good at choosing a structure and
bad at the last digits; the continuous stages are the opposite; and a layout that is locally
optimal for one stage is usually not for the next, so passing layouts around a loop keeps finding
gains that no single stage finds.

## 4. Stage A: structure selection by integer programming

### 4.1 Candidate pools

Fix a side $L$ and let $K = \lfloor L \rfloor$. A pool $C$ is a finite set of placements
$(x, y, \theta)$ inside $[0, L]^2$:

* **Wall-anchored axis squares.** Lower-left corner $(x_0, y_0)$ with
  $x_0 \in \{i\} \cup \{L - 1 - i\}$ and $y_0 \in \{j\} \cup \{L - 1 - j\}$, $i, j = 0, \dots, K-1$.
  These are the four unit lattices anchored at the four corners. Optionally a subset of corners,
  and *ragged lines*: a column with $x_0$ on a wall lattice and $y_0 = \delta + j$ for one offset
  $\delta \in (0,1)$ (or the transposed row).
* **Tilted lattices.** For an angle $t$, offsets $a, b \in [0,1)$, spacings $s_1, s_2 \ge 1$ and
  shear $\sigma$:

  $$c_{ij} = \left(\tfrac L2, \tfrac L2\right) + (a + i)\, s_1\, e_1(t) + (b + j)\,(\sigma\, e_1(t) + s_2\, e_2(t)), \qquad i, j \in \mathbb Z,$$

  keeping the members that satisfy the containment inequalities.

**Lemma 1 (a lattice is conflict-free).** Two distinct members of one lattice have disjoint
interiors. *Proof.* Their centres differ by $(i s_1 + j\sigma)\,e_1 + j s_2\, e_2$ with
$(i, j) \ne 0$. If $j \ne 0$ the $e_2$-component has absolute value $|j| s_2 \ge 1 = \rho$ (equal
angles give $\rho = 1$); if $j = 0$ the $e_1$-component is $|i| s_1 \ge 1$. In both cases an edge
normal separates them. $\square$

So conflicts only arise between different groups (two lattices, or a lattice and the axis
squares, or two axis squares from different corner lattices).

### 4.2 The integer program

With a binary $x_c$ per candidate:

$$
\begin{aligned}
\max\ & \sum_{c \in C} w_c x_c \\
\text{s.t. } & x_c + x_d \le 1 && \text{for all } \{c, d\} \text{ with } g_{cd} < -10^{-9} && \text{(conflict)} \\
& \sum_{c \in Q} x_c \le 1 && \text{for all point-cover cliques } Q && \text{(cover)} \\
& \sum_{c \in A(\ell)} x_c \le K - r && \text{for all interior lines } \ell && \text{(line, optional)} \\
& \sum_{c\ \mathrm{tilted}} x_c \ge m && && \text{(tilt floor, optional)} \\
& x \in \{0,1\}^C .
\end{aligned}
\tag{2}
$$

**Exactness.** The conflict test is the exact gap (1), so every feasible $x$ is an overlap-free
packing of $\sum_c x_c$ squares in $[0,L]^2$, and with $w \equiv 1$ problem (2) is a maximum
independent set in the conflict graph. The discretization only restricts *which* packings can be
represented; it never produces an invalid one.

**Weights.** $w_c = 1$ for tilted and $1 + 10^{-4}$ for axis candidates: among maximum sets the
solver prefers axis squares, so tilted squares appear only when they add a square.

**Cover cliques.** For a point $p$, let $Q(p)$ be the candidates containing $p$ strictly inside.
Any two of them share an interior point, so at most one can be chosen: $\sum_{c \in Q(p)} x_c \le 1$
is valid. We use $p$ = every candidate centre and keep sets with $|Q| \ge 3$. These inequalities
dominate the edge inequalities they cover and tighten the LP relaxation: with edges alone
$x_c = \tfrac12$ for all $c$ is feasible, so the LP optimum is at least $|C|/2$ whatever $L$ is.

**Line constraints.** Let $A(\ell)$ be the axis candidates whose interior is crossed by the
horizontal or vertical line $\ell$. The set $A(\ell)$ changes only when $\ell$ passes an end point
of a candidate's extent, so it suffices to take one line between each pair of consecutive distinct
end points (a line through an end point crosses a subset of a neighbouring line's candidates).
*Interior* lines are those at distance more than 1 from both walls. The constraint with $r = 2$
says: no interior line crosses more than $K - 2$ axis squares.

The reason is geometric. A row of $K$ axis-aligned unit squares spans length $K$; if it survives
into the final layout it pins $L \ge K$, and any later squeeze slides the layout back onto it.
Rows against a wall are harmless and are present in nearly all good layouts, which is why only
interior lines are constrained. In the experiments this single family of constraints was the
difference between layouts that could leave a lattice side and layouts that could not (section 12).

**Solver.** Gurobi, one thread, fixed seed. Pools for $L < 10$ have a few hundred candidates and
a solve takes milliseconds to tens of milliseconds.

### 4.3 The sweep

For each block $k = 3, \dots, \lceil\sqrt{N}\,\rceil$ (sides $L \in (k-1, k)$, counts
$n \in ((k-1)^2, k^2)$):

1. **Single-lattice sweep.** For each angle $t \in \{45^\circ, 40^\circ, \dots, 5^\circ\}$, each
   offset $(a, b)$ on a grid ($8 \times 8$ for $45^\circ$, $6 \times 6$ otherwise) and each side
   $L$ from $k - 0.6$ to $k$ in steps of 0.02 ($45^\circ$) or 0.03: solve (2) without optional
   constraints. Keep the layout if it contains a tilted square and beats the grid for its own
   count. Per count keep the 6 smallest distinct sides, 3 offsets each.
2. **Multi-lattice members.** 24 random members per block, of three kinds: *double* ($45^\circ$
   plus one angle in $[4^\circ, 36^\circ]$), *band* (two angles in $[36^\circ, 45^\circ]$,
   sometimes with axis squares at two opposite corners only), *block* (a shallow angle in
   $[10^\circ, 25^\circ]$, sometimes a second one $1$–$5^\circ$ away, with 2–6 ragged lines).
   Half of the members are solved with the line constraint $r = 2$. Sides run from $k - 0.6$ to
   $k + 0.09$: layouts slightly **above** the grid side are kept as seeds, because a non-grid
   structure at side $k + 0.03$ is what the relay needs to leave the grid.

Every kept layout is compacted by the translation LP of section 5 before it enters the book.

## 5. Translation LP (compaction)

Fix all angles, and for every near pair fix one axis: the maximizer $u_{ij}$ in (1), oriented from
$i$ to $j$. Then

$$
\begin{aligned}
\min_{c,\, L}\ & L + \frac{\gamma}{n}\sum_i (x_i + y_i) \\
\text{s.t. } & u_{ij}\cdot(c_j - c_i) \ge \rho_{ij} + \mu && \text{near pairs } (i,j) \\
& h(\theta_i) \le x_i,\ y_i \le L - h(\theta_i) \\
& \|c_i - c_i^0\|_\infty \le r
\end{aligned}
\tag{3}
$$

is a linear program. $\mu = 2\cdot10^{-9}$ is a safety margin and $\gamma = 10^{-4}$ a weak pull
towards the origin that consolidates free space.

**Lemma 2 (the LP is exact).** Every feasible point of (3) is a feasible layout. *Proof.* Pairs in
the LP are separated on a fixed edge normal, which is sufficient. A pair not in the LP has
$\|c_i^0 - c_j^0\| \ge \sqrt2 + 2\sqrt2\, r$; each centre moves at most $r$ in $\ell_\infty$, hence
at most $\sqrt2\, r$ in $\ell_2$, so the distance stays at least $\sqrt2$ and the pair cannot
overlap. $\square$

The near-pair list is therefore *all pairs with centre distance below* $\sqrt2 + 2\sqrt2\, r$, and
no global non-overlap constraints are needed. Problem (3) is solved repeatedly with re-selected
axes ($r = 0.25$) until $L$ stops decreasing. The axis assignment is the discrete "topology" of
the layout; re-selecting it is what lets squares slide past each other. The first solve also
repairs a slightly overlapping input, because (3) only needs the axes, not feasibility of $c^0$.

## 6. Rotation SLP (squeeze)

With angles free the fixed-axis constraint is

$$G_{ab}(c, \theta) = u_a(\theta_a)\cdot(c_b - c_a) - \tfrac12 - h(\theta_a - \theta_b) \ge \mu, \tag{4}$$

where $a$ is the square that owns the axis, $u_a(\theta_a) = \sigma\, e(\theta_a + m\pi/2)$ rotates
rigidly with it, and $\sigma = \pm1$ orients it towards $b$.

**Branches.** $h(\varphi) = \max_{s \in \{\pm1\}^2} \tfrac12 (s_1\cos\varphi + s_2\sin\varphi)$:
each sign pattern is one smooth *contact type* (which vertex of $b$ touches the edge of $a$). We
write one row per branch that is within $3 r_\theta$ of the maximum. This is enough: two branches
differ at rate at most $\sqrt2$ per radian, and $|\Delta(\theta_a - \theta_b)| \le 2 r_\theta$, so a
branch further than $2\sqrt2\, r_\theta < 3 r_\theta$ below the maximum cannot become active inside
the trust region. For containment the same holds with $1.5\, r_\theta$.

**Linearization.** With $d = c_b - c_a$ and $u = (u_x, u_y)$, for branch $s$ with value $h_s$ and
derivative $h_s'$:

$$
\frac{\partial G}{\partial c_b} = u, \qquad
\frac{\partial G}{\partial c_a} = -u, \qquad
\frac{\partial G}{\partial \theta_a} = (-u_y d_x + u_x d_y) - h_s', \qquad
\frac{\partial G}{\partial \theta_b} = h_s' .
$$

The row is $G^0 + \nabla G\cdot\delta \ge \mu$. Containment is linearized the same way:
$x_i + \delta x_i \mp (h_s + h_s'\,\delta\theta_i) \gtrless 0,\ L$.

**Iteration.** Solve the LP in $(\delta x, \delta y, \delta\theta, L)$ over the trust region
$|\delta x|, |\delta y| \le r$, $|\delta\theta| \le r_\theta$. The linearization is not exact in
$\theta$, so the candidate is **repaired**: three iterations of the translation LP (3) at the new,
now fixed, angles. By Lemma 2 the repaired layout is feasible. It is accepted only if the true side
decreased. With $\text{pred} = L - L_{\text{LP}}$ and $\text{ratio} = (L - L_{\text{new}})/\text{pred}$:

| Outcome | Trust radii |
|---|---|
| accepted, ratio > 0.5 | doubled (cap 0.3) |
| accepted, ratio < 0.1 | halved |
| rejected | multiplied by 0.3 |

Stop when $\text{pred} < 10^{-10}$ (LP-stationary for this topology), when $r < 10^{-6}$, or at the
time limit. The squeeze is monotone: its output is feasible and never larger than the repaired
input.

*Why it matters.* With angles fixed, layouts chosen from $45^\circ$ lattices have sides of the form
$a + b/\sqrt2$. The best layouts have other sides: their tilted squares sit at angles such as
$40.2^\circ$ or $16$–$24^\circ$ that no lattice sweep contains. The rotation step is what reaches
them. In the experiments the translation-only LP never improved on the grid by itself.

## 7. Overlap energy

For a fixed side $L$ define

$$
E(P; L) = \sum_{i<j} \big[\max(0, -g_{ij})\big]^2
+ \sum_i \sum_{z \in \{x_i, y_i\}} \Big( \big[\max(0, h(\theta_i) - z)\big]^2 + \big[\max(0, z + h(\theta_i) - L)\big]^2 \Big). \tag{5}
$$

$E \ge 0$, and $E(P; L) = 0$ iff $P$ is feasible in side $L$. $E$ is piecewise smooth; on each
piece the gradient is explicit. For an overlapping pair with penetration $p = -g_{ij} > 0$, best
axis $u$ (owned by $i$, say $u = e_1(\theta_i)$), $d = c_j - c_i$ and $\varsigma = \operatorname{sign}(u\cdot d)$:

$$
\frac{\partial E}{\partial c_j} = -2p\,\varsigma\, u, \quad
\frac{\partial E}{\partial c_i} = +2p\,\varsigma\, u, \quad
\frac{\partial E}{\partial \theta_i} = -2p\,\big(\varsigma\, e_2(\theta_i)\cdot d - h'(\theta_i - \theta_j)\big), \quad
\frac{\partial E}{\partial \theta_j} = -2p\, h'(\theta_i - \theta_j),
$$

with $h'(\varphi) = \tfrac12(-\operatorname{sign}(\cos\varphi)\sin\varphi + \operatorname{sign}(\sin\varphi)\cos\varphi)$;
if the axis is $e_2(\theta_i)$ replace $e_2(\theta_i)\cdot d$ by $-e_1(\theta_i)\cdot d$, and
symmetrically if $j$ owns the axis. Since the reach is the same on all four axes, the best axis is
simply the one with the largest $|u\cdot d|$.

**Evaluation.** Squares are binned in a cell grid of width at least $\sqrt2$; only pairs in
adjacent cells with $\|d\|^2 < 2$ are examined, so the cost is linear in $n$. The kernel is
compiled with numba.

**Minimization.** L-BFGS with memory 12 and Armijo backtracking ($c_1 = 10^{-4}$, step halved up to
40 times); the first step is capped so that nothing moves more than 0.1. It stops when
$E < E_{\text{feas}} = 10^{-22}$ (penetrations below about $10^{-11}$), when $E$ has dropped by less
than 2% over the last 150 iterations, or after `maxiter` iterations.

**Compression.** From a layout feasible at $L$: scale the centres to $L' = L(1 - \eta)$ and
minimize $E(\cdot; L')$. On success keep it and set $\eta \leftarrow \min(1.5\eta, \eta_0)$; on
failure $\eta \leftarrow \eta/2$; stop when $\eta < \eta_{\min}$. The final side is the layout's
*jamming side* under this dynamics.

**Why both the LP and the energy.** They fail differently. The LP moves along one fixed topology
and is exact, but it cannot let squares pass through each other. The energy lets them
interpenetrate on the way and changes contacts freely, but it only reaches feasibility to
$10^{-11}$ and stalls at flat contacts. *Polish* alternates them: squeeze, then compress, then
squeeze, for as long as the side decreases.

## 8. Hops: basin hopping at a fixed side

Kicks on a jammed layout (section 9) mostly return to the same jam. To change basin we fix a side
slightly **below** the incumbent,

$$L_{\text{try}} = L_n - \delta_n, \qquad \delta_n = \max\!\big(2\cdot10^{-4},\ 10^{-3}\,(L_n - \sqrt n)\big), \tag{6}$$

and search for a zero of $E(\cdot; L_{\text{try}})$. At this side the incumbent is infeasible, and
for a grid incumbent the grid itself is unavailable. Any zero is, by definition, an improvement.
The residual energy is a continuous measure of how far a structure is from fitting.

A seed is first mapped into $[0, L_{\text{try}}]^2$ by the affine map of the centres that sends
$[h_i, s - h_i]$ to $[h_i, L_{\text{try}} - h_i]$ ($s$ = its own side), then minimized. The walk is
a Metropolis chain on $\log E$:

$$\Pr[\text{accept } P \to P'] = \min\!\Big(1,\ \exp\!\big(-(\log E' - \log E)/T\big)\Big),$$

with a *cyclic* temperature $T_m = T_{\text{hi}}\,(T_{\text{lo}}/T_{\text{hi}})^{(m \bmod 40)/40}$,
$T_{\text{hi}} = 2$, $T_{\text{lo}} = 0.1$, and a return to the best layout after 80 steps without
progress. Each step applies one move and re-minimizes $E$:

| Move | Effect |
|---|---|
| shake | Gaussian noise on all centres and angles, scale $U(0.02, 0.2)$ |
| shift_line | the squares in a random row or column band slide along it by $N(0, 0.4)$ |
| retilt_group | the squares in a random disc get one common new angle |
| group_delta | a connected group of tilted squares rotates rigidly by a small angle |
| staircase | a diagonal band slides along the diagonal |
| replace_hot | the 1–3 squares with the largest local energy are re-placed uniformly |

Working on $\log E$ makes the acceptance scale-free: going from $10^{-6}$ to $10^{-8}$ counts as
much as from $10^{-2}$ to $10^{-4}$. On a hit ($E < E_{\text{feas}}$) the layout is *finished*:
compressed below $L_{\text{try}}$ and squeezed.

## 9. Kicks

A kick step on a feasible layout with side $L$: inflate the centres by a factor $1 + \epsilon$,
apply one move, minimize $E$ at side $(1+\epsilon)L$, compress, and (tight kicks only) polish.

| Kick | Effect |
|---|---|
| swap | exchange the angles of a tilted and an axis-aligned square |
| tilt | a square and its 2–6 nearest neighbours rotate rigidly by $N(0, 0.15)$ rad |
| shift | a row or column band slides by $U(-0.6, 0.6)$ |
| replace | 1–4 squares, preferably near a wall, are re-placed at random |

Acceptance is simulated annealing on the side: accept if $L' < L$, else with probability
$\exp(-(L' - L)/T)$, $T = T_{\text{rel}}\, L\,(1 - \text{elapsed}/\text{budget})$.

* **Tight kicks:** $\epsilon \in \{0.004, 0.01\}$, moves swap / tilt / shift, polish inside the
  loop, $T_{\text{rel}} = 2\cdot10^{-4}$.
* **Loose kicks:** $\epsilon \in \{0.01, 0.02, 0.04\}$, all four moves, no polish inside the loop
  (one polish at the end), $T_{\text{rel}} = 5\cdot10^{-4}$. While the layout is loose there is
  room for a swap to take effect; this moved layouts on which tight kicks had stalled.

## 10. Moves across n

* **Deletion.** $L_n \le L_{n+1}$: removing a square from a layout for $n+1$ gives a layout for
  $n$. We delete the squares with the most slack (largest minimum gap to neighbours), the tilted
  squares, and a few random ones, then compact. A deleted layout is rarely tight, so it is a seed
  as much as a result.
* **Strip extension.** From a layout in $[0, L]^2$ with $K = \lfloor L\rfloor$: add a top row of
  $K+1$ axis squares at $y \in [L, L+1]$, $x \in [0, K+1] \subseteq [0, L+1]$, and a right column
  of $K$ squares at $x \in [L, L+1]$, $y \in [0, K] \subseteq [0, L]$. The row lies above the old
  layout, the column to its right, and the column ends below the row, so nothing overlaps:
  $L_{n + 2K + 1} \le L_n + 1$.
* **Insertion.** For an $n$ with no seed at all: the layout for $n-1$ spread to the target side
  plus one square at the sampled point farthest from all centres. This overlaps in general; it is
  only a start for the hop.

## 11. The relay

**Book.** Per $n$: the best feasible layout below the grid side, and up to six seeds with distinct
*signatures*. The signature of a layout is the number of tilted squares together with their sorted
tilts in bins of 0.02 rad, where the tilt is the angle distance to the nearest axis-aligned
position. Seeds may have a side up to $k + 0.12$ if they contain a tilted square.

**Targets.** Within a block $((k-1)^2, k^2)$ the closure makes "below the grid" downward closed:
if $n+1$ is below the grid, deletion puts $n$ below it too. So the $n$ still on the grid form a
top segment of the block. The relay works on every $n$ below the grid and on the **frontier** of
each block, the smallest $n$ still on the grid. When a frontier falls, the next one becomes a
target.

**Priority.** With $s_n = L_n/\sqrt n - 1$, $f_n$ the number of consecutive slices without a gain
above $10^{-7}$, $t_n$ the time already spent and $\tau$ the slice length (120 s), the free worker
takes the target with the largest

$$p_n = \frac{s_n\, 2^{-f_n}}{1 + t_n/\tau}. \tag{7}$$

No $n$ runs in two workers at once.

**One slice for $n$.** Inputs: the incumbent, the seeds of $n$, and deletions of the best layout
for $n+1$.

1. *Incumbent below the grid:* polish, then tight kicks until 30% of the slice.
2. *Seeds, until 80% of the slice (all of it for a grid incumbent):* minimize each seed at
   $L_{\text{try}}$ from (6); finish the ones that reach zero; keep the lowest-energy layout per
   signature and hop them round-robin, fewest visits first, 30 s per visit; finish every hit and
   recompute $L_{\text{try}}$.
3. *Loose kicks* for the rest of the slice.

A grid incumbent gets no kicks: they cannot leave the grid.

**Certification.** Layouts are written only after `sqviz.verify` accepts them (a float pass, then
interval arithmetic for near-contacts). Exact contacts of rotated squares can fail the certified
check by $10^{-17}$, so a layout that fails is *finalized*: its centres are scaled about the origin
by $s = 1 + (\mu - g_{\min})/(1 + \min(g_{\min}, 0))$, $\mu = 2\cdot10^{-9}$.

**Lemma 3.** After this scaling every pair has gap at least $\mu$. *Proof.* On its best axis a pair
has $|u\cdot d| = \rho + g$ with $\rho \ge 1$. Scaling the centres by $s$ gives
$g' \ge s(\rho + g) - \rho = g + (s-1)(\rho + g) \ge g + (s - 1)(1 + g)$, which is increasing in
$g$ and equals $\mu$ at $g = g_{\min}$ when $g_{\min} \le 0$. $\square$ The side grows by a
relative $s - 1 \approx 10^{-9}$. Penetrations deeper than $10^{-6}$ are refused.

## 12. Provenance, and what was left out

The workflow was distilled from an experiment with nine first-round directions and thirteen
second-round climbers on $n = 1..100$.

| Stage | Origin in the experiments | Contribution there |
|---|---|---|
| Lattice pool + independent-set IP + LP compaction | D7 pattern library | 1.28 of the 1.30 first-round gain; 16 best-known sides |
| Cover cliques, contact-based candidates | D3 set packing | LP nearly integral; solves at the root |
| Translation LP and rotation SLP | D2 contact LP | improved 55 of 130 layouts of other methods, worsened none |
| Overlap energy, L-BFGS, compression | D8 penalty NLP | 9 best-known sides from random starts |
| Multi-lattice members | c2 | new structures for 54, 70, 88, 87, 39 |
| Hop at a fixed side on $\log E$ | c3 | 11 values of $n$ in one iteration |
| Tight kicks, polish | c1 | 14 values of $n$ |
| Relay over seeds and stored layouts | e1 | 55 and 71 off the grid |
| Line constraint | f2 | 83 off its lattice side |
| Loose kicks | f1 | 83 to its best-known side |

Left out, with the reason:

* Monolithic angle-discretized MILP (D1), LNS with sub-MIPs (D4): no usable dual bound; proven
  optimal only to $n = 6$–$8$.
* Constructive beam search (D9, c5) and IP refills of frozen layouts (c4): end 1–3 squares short
  below the incumbent side.
* Grow-insert homotopy (e4, f4): improved three $n$ but jams on full rows in 80–94% of runs.
* Solution pools with Hamming cuts (e2): little structural diversity; the lattice choice decides.
* The "every line must cross a tilted square" constraint (f2): no effect.
* Hop moves that never produced a hit (exchange, cross-band, mirror-block).

**Differences from the experimental workflow.** The experiments knew the best-known side of each
$n$ and used it to choose targets and the hop side. This package does not read those values:
the hop side comes from (6), and targets from the frontier rule and the priority (7). The
experiments also ran as separate agents over several hours with human-selected iterations; here it
is one program with one budget. The reference layouts in `results/reference_n1_100.csv` come from
the experiments, not from one run of this package. Section 13 records what the package does alone.

## 13. Results

**Reference layouts (from the experiments).** `results/reference_n1_100.csv`: score 6.310259 over
$n = 1..100$ (grid 7.672558, best known 6.304594), all 100 layouts certified.

**This package, cold start.** See `docs/verification.md` for independent runs. One smoke run by the
author: $n \le 30$, coarse sweep (`--quick`), 8 workers, 4 minutes: score 3.139284, against
3.134893 for the reference layouts restricted to $n \le 30$. It reached the reference side at
$n = 5, 10, 11, 17, 18, 19, 26, 27$ and left the grid at $n = 11$ and $n = 29$ unaided; it was
behind at $n = 28$ (5.828427 vs 5.824445) and $n = 29$ (5.953937 vs 5.934342).

## 14. Defaults

| Parameter | Value | Where |
|---|---|---|
| Sweep angles | 45, 40, ..., 5 degrees | `Config.angles_deg` |
| Offset grid | 8 x 8 (45 degrees), 6 x 6 (others) | `offsets_45`, `offsets` |
| Side step | 0.02 (45 degrees), 0.03 (others), from $k - 0.6$ | `L_step_45`, `L_step`, `L_from` |
| Kept per count | 6 sides x 3 offsets | `keep_L`, `keep_per_L` |
| Multi-lattice members per block | 24, sides up to $k + 0.09$ | `members_per_k`, `member_L_above` |
| Line constraint | $r = 2$, interior lines, half of the members | `structure.add_line_limit` |
| Seeds per $n$ | 6, sides below $k + 0.12$ | `seeds_per_n`, `seed_above_grid` |
| LP margin $\mu$ | $2\cdot10^{-9}$ | `lp.lp_step` |
| Feasible energy | $10^{-22}$ | `energy.E_FEAS` |
| Hop deficit | $\max(2\cdot10^{-4}, 10^{-3}(L - \sqrt n))$ | `search.deficit` |
| Slice | 120 s: 30% tight kicks, 50% hops, 20% loose kicks | `search.relay_slice` |

Phases A–C are deterministic for a given configuration. Phase D is time-sliced: its random streams
are seeded, but how many steps fit in a slice depends on the machine, so two runs differ.
