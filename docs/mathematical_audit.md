# Mathematical Audit and Implementation Specification (Phase 1)

## 1. Provisional Model Status and Textbook Alignment

Two project documents were reviewed before implementation:

1. **Course Project Guidelines (`FINAL PROJECT IN COMPUTATIONAL SCIENCE`)** — assigns the topic **Stochastic Model of Traffic** and specifies:
   > *"The detailed description of each project is in Chapter 14 of the textbook Introduction to Modeling and Simulation with MATLAB and Python [Gordon & Guilfoos, 2017]. Use the assigned chapter as the main guide for the specific problem, assumptions, variables, and equations."*
   It also expects *"the addition of one or more additional model components to relax some of the initial assumptions."*
2. **Draft Project Paper (`A Stochastic Model of Traffic Flow: A Nagel–Schreckenberg Cellular Automaton Study`)** — adopts the classic single-lane **Nagel–Schreckenberg (1992)** cellular automaton (NaSch).

Because the full text of Gordon & Guilfoos (2017) Chapter 14 (Section 14.3.7) is not included in the provided PDFs, alignment between the textbook's assigned stochastic traffic model and the Nagel–Schreckenberg cellular automaton **cannot yet be verified from the attached documents alone**. Accordingly:

- **Nagel–Schreckenberg is implemented strictly as the provisional foundational model** in Phase 1.
- The codebase is kept modular and clean so that any required textbook modifications or assumption-relaxing extensions (e.g., heterogeneous speed limits, slow-to-start dynamics, bottlenecks, or signalized intersections) can be incorporated cleanly once confirmed with the textbook/instructor.

---

## 2. Complete Variables, Parameters, and Domains

Section 3.2 (*Variables and Parameters*) of the draft paper is currently empty. The table below supplies the complete, unambiguous mathematical specification used by the Phase 1 engine.

| Symbol | Code Identifier | Domain / Type | Units (Lattice / Physical) | Definition |
| :--- | :--- | :--- | :--- | :--- |
| $L$ | `road_length` | $\mathbb{Z}_{\ge 1}$ | cells ($7.5\text{ m/cell}$) | Number of cells in the periodic single-lane ring. |
| $\rho_{\text{target}}$ | `density` | $[0.0, 1.0]$ | vehicles/cell | Requested target density. |
| $N$ | `num_vehicles` | $\{0, 1, \dots, L\}$ | vehicles | Integer vehicle count $N = \text{round}(\rho_{\text{target}} L)$, conserved across all steps. |
| $\rho$ | `actual_density` | $\{0, 1/L, \dots, 1\}$ | vehicles/cell | Realized discrete density $\rho = N / L$. |
| $v_{\max}$ | `max_speed` | $\mathbb{Z}_{\ge 1}$ | cells/step ($7.5\text{ m/s}$ per cell/step) | Uniform maximum integer vehicle speed. |
| $p$ | `slowdown_prob` | $[0.0, 1.0]$ | dimensionless | Independent per-vehicle, per-step random slowdown probability. |
| $T_{\text{warm}}$ | `warmup_steps` | $\mathbb{Z}_{\ge 0}$ | steps ($1\text{ s/step}$) | Transient steps executed and discarded before measurement. |
| $T$ | `steps` | $\mathbb{Z}_{\ge 1}$ | steps ($1\text{ s/step}$) | Post-warm-up steps over which metrics are averaged. |
| $R$ | `num_runs` | $\mathbb{Z}_{\ge 1}$ | runs | Number of independent stochastic replications in an ensemble. |
| $x_i(t)$ | `positions[i]` | $\{0, 1, \dots, L-1\}$ | cell index | Position of vehicle $i$ at time step $t$ (cyclically ordered). |
| $v_i(t)$ | `speeds[i]` | $\{0, 1, \dots, v_{\max}\}$ | cells/step | Integer speed of vehicle $i$ at time step $t$. |
| $g_i(t)$ | `gaps[i]` | $\{0, 1, \dots, L-1\}$ | empty cells | Empty cells strictly between vehicle $i$ and its leader $(i+1)\bmod N$. |
| $\bar{v}(t)$ | `mean_speed` | $[0, v_{\max}]$ or `NaN` | cells/step | Mean speed $\frac{1}{N}\sum_{i=0}^{N-1} v_i(t)$ (`NaN` if $N = 0$). |
| $J(t)$ | `flow` | $[0, v_{\max}]$ | vehicles/step | Space-averaged traffic flow $\frac{1}{L}\sum_{i=0}^{N-1} v_i(t) = \rho \bar{v}(t)$ ($0.0$ if $N = 0$). |

Physical scaling from Assumption (A2): $\Delta x = 7.5\text{ m}$, $\Delta t = 1\text{ s}$, so $1\text{ cell/step} = 7.5\text{ m/s} = 27\text{ km/h}$ (giving $135\text{ km/h}$ at $v_{\max} = 5$) and $1\text{ veh/step} = 3600\text{ veh/h}$.

---

## 3. Parallel Update Rules and Collision-Freeness Proof

At step $t \to t+1$, assuming $N \ge 1$ vehicles in cyclic spatial order along the ring:

1. **Gap computation (from pre-movement positions $x(t)$)**:
   $$g_i(t) = \bigl(x_{(i+1)\bmod N}(t) - x_i(t) - 1\bigr) \bmod L \in \{0, 1, \dots, L-1\}.$$
2. **Rule 1 (Acceleration)**:
   $$v_i^{(1)} = \min\bigl(v_i(t) + 1,\; v_{\max}\bigr).$$
3. **Rule 2 (Collision-free braking)**:
   $$v_i^{(2)} = \min\bigl(v_i^{(1)},\; g_i(t)\bigr).$$
4. **Rule 3 (Stochastic slowdown)**:
   Independently for each vehicle $i$, draw $u_i \sim \text{Uniform}[0, 1)$:
   $$v_i(t+1) = \begin{cases} \max\bigl(v_i^{(2)} - 1,\; 0\bigr) & \text{if } u_i < p, \\ v_i^{(2)} & \text{otherwise.} \end{cases}$$
5. **Rule 4 (Simultaneous movement with periodic boundary)**:
   $$x_i(t+1) = \bigl(x_i(t) + v_i(t+1)\bigr) \bmod L.$$

**Collision-freeness and cyclic-order invariance ($N \ge 2$)**:
Because $0 \le v_i(t+1) \le g_i(t)$ and $v_{(i+1)\bmod N}(t+1) \ge 0$, vehicle $i$'s unwrapped displacement satisfies
$$x_i(t) + v_i(t+1) \le x_i(t) + g_i(t) = x_{(i+1)\bmod N}(t) - 1 < x_{(i+1)\bmod N}(t) \le x_{(i+1)\bmod N}(t) + v_{(i+1)\bmod N}(t+1).$$
Thus no two vehicles can ever occupy the same cell, no vehicle can overtake its leader, and the cyclic leader relationship $i \mapsto (i+1)\bmod N$ is preserved identically at every time step without re-sorting.

---

## 4. Mathematical Inconsistencies, Ambiguities, and Missing Definitions in the Draft Paper

The following gaps and subtleties were identified in the attached draft paper (which was left unmodified per project constraints):

### 4.1 Missing / Incomplete Sections in the Draft Paper
- **Section 1.1** terminates mid-sentence (*"...the Greenshields speed–density relation [2], describe"*).
- **Section 2** references *Figure 1 (concept map)*, which is absent from the PDF.
- **Section 3.2 (*Variables and Parameters*)** has no body text.
- **Sections 4, 5, 6.1–6.4, and 7** are currently empty section headings.
- **Section 8 (*References*)** cuts off at entry `5.`; references `[5]` (Lighthill–Whitham–Richards), `[7]` (Nagel & Schreckenberg 1992), and Gordon & Guilfoos (2017) are missing.

### 4.2 Mathematical Ambiguities and Edge Cases in Section 3

1. **Undefined density $\rho$ and discretization mismatch**:
   The paper uses $\rho$ in Equations (5)–(7) without defining $\rho = N / L$ or specifying how a continuous target density maps to an integer vehicle count $N \in \{0, \dots, L\}$. When $\rho_{\text{target}} L \notin \mathbb{Z}$, $\rho_{\text{actual}} = N/L \ne \rho_{\text{target}}$.
2. **Unspecified vehicle ordering, cyclic indexing, and modulo sign in $g_i$**:
   Section 3.3 writes $g_i = x_{i+1} - x_i - 1 \pmod L$ without specifying:
   - that vehicles must be ordered spatially along the ring ($0 \le x_0 < \dots < x_{N-1} < L$ initially);
   - that $x_{i+1}$ wraps cyclically modulo $N$ ($x_{(i+1)\bmod N}$);
   - that $\bmod L$ must produce the **least non-negative residue** in $\{0, \dots, L-1\}$ (important in languages where `%` can return negative remainders).
3. **Single-vehicle boundary case ($N = 1$) when $v_{\max} \ge L$**:
   Under $g_0 = (x_0 - x_0 - 1) \bmod L = L - 1$, a lone vehicle sees $L - 1$ empty cells ahead before its own cell and is capped at speed $\min(v_{\max}, L - 1)$. Remarkably, this matches the paper's Equation (6) at $\rho = 1/L$:
   $$J(1/L) = \min\!\left(\frac{v_{\max}}{L},\; 1 - \frac{1}{L}\right) = \frac{\min(v_{\max}, L - 1)}{L}.$$
   Treating $g_0 = \infty$ instead would violate Equation (6) whenever $v_{\max} \ge L$.
4. **Empty-road division by zero ($N = 0, \rho = 0$)**:
   Equation (5) writes $\bar{v} = (1/N)\sum v_i$ and $J = \rho \bar{v}$, which evaluates to $0/0$ when $N = 0$. Rewriting flow as $J = \frac{1}{L}\sum_{i=1}^N v_i$ is algebraically identical for $N \ge 1$ and cleanly gives $J = 0.0$ for $N = 0$, while $\bar{v}$ is properly undefined (`NaN`), avoiding a physically misleading speed of `0.0` at $\rho = 0$ (where the right-hand limit $\lim_{\rho \to 0^+} \bar{v}(\rho) = v_{\max} - p$).
5. **Unspecified initial conditions**:
   Neither initial vehicle placement (random, uniform, clustered) nor initial speeds ($0$, random, $v_{\max}$) are defined in the paper.
6. **Ambiguous velocity measurement timing (pre-update vs. post-update)**:
   Section 3.4 does not state whether $\bar{v}$ uses pre-update speeds $v_i(t)$ or post-update speeds $v_i(t+1)$ (the actual displacements moved in Rule 4). Using post-update speeds ensures $J(t) = \frac{1}{L}\sum_i \Delta x_i(t)$ is the exact realized flux for step $t$ (e.g., immediately yielding $J = 0$ at jam density $\rho = 1$ even if initial speeds were nonzero).
7. **Verbal definition vs. mathematical formula for flow $J$**:
   Section 3.4 describes flow verbally as *"vehicles passing a point per step"* (a local cross-section count), while Equation (5) computes the **space-averaged flow** $J = \rho \bar{v} = \frac{1}{L}\sum_i v_i$. On a periodic ring, space-averaged flow equals the exact average of local cross-section counts over all $L$ cell boundaries and achieves much lower variance for finite $T$.
8. **Unspecified warm-up ($T_{\text{warm}}$), measurement horizon ($T$), and run count ($R$)**:
   Section 3.4 mentions averaging over $T$ steps after a warm-up period and then over $R$ runs, without defining parameter symbols or warm-up scaling rules. Near $\rho_c$ or for clustered initial layouts, transient relaxation scales as $O(L)$ steps.
9. **Unstated domain of validity for Equations (6) and (7)**:
   - **Equation (6)** ($J(\rho) = \min(\rho v_{\max}, 1 - \rho)$ at $p = 0$) applies strictly **in steady state** (after transient relaxation) using the **actual discrete density** $\rho = N/L$.
   - **Equation (7)** ($J \approx \rho(v_{\max} - p)$): The paper calls this an approximation for *"small $p$ and low density."* In fact, for a completely isolated vehicle ($N = 1, L > v_{\max}$) and **any** $0 \le p < 1$, the steady-state speed chain alternates strictly between $v_{\max}$ (prob. $1-p$) and $v_{\max}-1$ (prob. $p$), so $\mathbb{E}[v] = v_{\max} - p$ is **exact** for all $0 \le p < 1$! Conversely, at the boundary **$p = 1$**, the dynamics become deterministic and **non-ergodic**: Rule 1 ($+1$) and Rule 3 ($-1$) cancel identically, so any vehicle starting at (or ever stopping at) $v_i = 0$ remains frozen at $v_i = 0$ forever ($J = 0 \ne \rho(v_{\max}-1)$). For multiple interacting vehicles ($N \ge 2$), braking interactions reduce mean speed strictly below $v_{\max} - p$, making Equation (7) a dilute-limit upper bound.
10. **Parameter domain edge $v_{\max} = 0$**:
    Assumption (A4) writes *"speeds are integers $0 \dots v_{\max}$"* without explicitly restricting $v_{\max} \ge 1$. Our implementation enforces $v_{\max} \ge 1$ so traffic motion is physically non-degenerate.

---

## 5. Summary of Differences and Clarifications: Paper vs. Phase 1 Implementation

| Aspect | Draft Research Paper | Phase 1 Implementation (`traffic_sim`) |
| :--- | :--- | :--- |
| Density parameter | Uses $\rho$ without defining discretization | Accepts `density` $\in [0, 1]$, sets $N = \text{round}(\rho_{\text{target}} L)$, and reports both `num_vehicles` and `actual_density` $= N / L$ (plus `from_vehicle_count` helper). |
| Gap modulo & indexing | Writes $g_i = x_{i+1} - x_i - 1 \pmod L$ informally | Maintains cyclic spatial order; computes `((np.roll(x, -1) - x - 1) % L)` using non-negative modulo (`0..L-1`). |
| Empty road ($N = 0$) | $\bar{v} = (1/N)\sum v_i$ divides by zero | Computes $J = \frac{1}{L}\sum v_i = 0.0$ directly and returns `mean_speed = math.nan` (no warnings, no division by zero). |
| Step metric timing | Unspecified (pre- vs. post-update) | Measures post-update velocities $v_i(t+1)$ (actual cell displacements in Rule 4). |
| Slowdown at $p = 0$ / $p = 1$ | Single stochastic statement Eq. (3) | Skips RNG draws when $p = 0$ (strict determinism regardless of seed given fixed initial state) and applies deterministic decrement when $p = 1$; for $0 < p < 1$, draws independent $u_i \sim \text{Uniform}[0, 1)$ per vehicle (`u_i < p`) using isolated `np.random.default_rng`. |
| Initial conditions | Unspecified | Configurable `initial_layout` (`"random"`, `"uniform"`, `"clustered"`) and `initial_speed_mode` (`"zero"`, `"random"`, `"max"`), plus explicit `from_state(...)` constructor. Defaults: `"random"` positions, `"zero"` speeds. |
| Warm-up & duration | Mentions warm-up and $T$ without symbol for warm-up | Explicit `warmup_steps` ($T_{\text{warm}} \ge 0$) followed by `steps` ($T \ge 1$); total executed steps $= T_{\text{warm}} + T$. |
| Ensemble reproducibility | Mentions $R$ independent runs without seeding protocol | `run_ensemble(config, num_runs=R)` uses `np.random.SeedSequence(seed).spawn(R)` to produce independent, reproducible child seeds. |
| Maximum speed lower bound | Not explicitly stated | Enforces integer `max_speed >= 1`. |
