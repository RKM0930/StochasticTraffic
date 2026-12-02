# Mathematical Audit, Phase 2 Hardening, and Heterogeneous Extension Specification

## 1. Model Selection Context and Textbook Reference

Two project documents were reviewed before implementation:

1. **Course Project Guidelines (`FINAL PROJECT IN COMPUTATIONAL SCIENCE`)** — assigns the topic **Stochastic Model of Traffic** and specifies:
   > *"The detailed description of each project is in Chapter 14 of the textbook Introduction to Modeling and Simulation with MATLAB and Python [Gordon & Guilfoos, 2017]. Use the assigned chapter as the main guide for the specific problem, assumptions, variables, and equations."*
   It also requires *"the addition of one or more additional model components to relax some of the initial assumptions."*
2. **Project Paper (`A Stochastic Model of Traffic Flow: A Nagel–Schreckenberg Cellular Automaton Study`)** — adopts the classic single-lane **Nagel–Schreckenberg (1992)** cellular automaton (NaSch).

During Phases 1–2, because the full text of Gordon & Guilfoos (2017) Chapter 14 (Section 14.3.7) was not archived in the repository PDFs, the Nagel–Schreckenberg formulation was initially recorded as provisional. Following consultation with the course professor regarding project scope and model selection, the team retained the Nagel–Schreckenberg model with its two-class heterogeneous extension for the final study (without claiming fabricated instructor approval statements or archiving a line-by-line comparison against the textbook chapter text):

- **Foundational model:** Single-lane periodic Nagel–Schreckenberg cellular automaton (`slow_fraction = 0.0`).
- **Phase 2 assumption-relaxing component:** Relaxes Assumption (A3) (identical vehicle maximum speeds) via a two-class heterogeneous vehicle population (fast and slow vehicles) while keeping the original homogeneous model (`slow_fraction = 0.0`) 100% available and backward-compatible.

---

## 2. Verification vs. Empirical Validation

To maintain scientific rigor, this project explicitly distinguishes two fundamentally different activities:

- **Mathematical & Computational Verification** (*"Are we solving the model equations correctly?"*):
  Checked rigorously by the automated Pytest suite (`141` tests across engine invariants, heterogeneous extension, Flask API, and background experiment/verification workflows), covering parallel update semantics, collision prevention, cyclic spatial ordering, vehicle and class conservation, individual speed limits, boundary conditions, RNG reproducibility, JSON serialization safety, and agreement with analytical steady-state limits (homogeneous Eq. (6) at $p = 0$ and isolated-vehicle Eq. (7) for $0 \le p < 1$).
- **Empirical Real-World Validation** (*"Does this model accurately represent real highway traffic?"*):
  Requires quantitative comparison against empirical real-world traffic datasets (e.g., highway loop-detector flow–density measurements, trajectory datasets such as NGSIM, or observed jam-wave propagation speeds). **Empirical validation has NOT been performed in Phases 1–3 because no real-world traffic dataset is included in this repository.** All simulation results reported here are model outputs for verification and preliminary numerical exploration, not empirically validated real-world forecasts.

---

## 3. Complete Variables, Parameters, Domains, and Corrected Units

Section 3.2 (*Variables and Parameters*) of the draft paper is currently empty. The table below provides the complete specification for both the homogeneous baseline (`slow_fraction = 0.0`) and the Phase 2 heterogeneous extension.

| Symbol | Code Identifier | Domain / Type | Units (Lattice / Physical) | Definition |
| :--- | :--- | :--- | :--- | :--- |
| $L$ | `road_length` | $\mathbb{Z}_{\ge 1}$ | cells ($7.5\text{ m/cell}$) | Number of cells in the periodic single-lane ring. |
| $\rho_{\text{target}}$ | `density` | $[0.0, 1.0]$ | vehicles/cell | Requested target density. |
| $N$ | `num_vehicles` | $\{0, 1, \dots, L\}$ | vehicles | Conserved vehicle count $N = \text{round}(\rho_{\text{target}} L)$ (Python round-half-to-even). |
| $\rho$ | `actual_density` | $\{0, 1/L, \dots, 1\}$ | vehicles/cell ($\approx 133.33\,\rho\text{ veh/km}$) | Realized discrete density $\rho = N / L$. |
| $v_{\max,\text{fast}}$ | `max_speed` (`fast_max_speed`) | $\mathbb{Z}_{\ge 1}$ | cells/step ($27.0\text{ km/h}$ per cell/step) | Maximum speed of fast vehicles (and all vehicles when homogeneous); default `5`. |
| $v_{\max,\text{slow}}$ | `slow_max_speed` | $\{1, \dots, v_{\max,\text{fast}}\}$ | cells/step ($27.0\text{ km/h}$ per cell/step) | Maximum speed of slow vehicles; default `3` when `slow_fraction > 0`. |
| $\alpha_{\text{target}}$ | `slow_fraction` | $[0.0, 1.0]$ | dimensionless | Target proportion of slow vehicles (`0.0` = original homogeneous model). |
| $N_{\text{slow}}, N_{\text{fast}}$ | `num_slow_vehicles`, `num_fast_vehicles` | $\{0, \dots, N\}$ | vehicles | Conserved counts $N_{\text{slow}} = \text{round}(\alpha_{\text{target}} N)$, $N_{\text{fast}} = N - N_{\text{slow}}$. |
| $\alpha$ | `actual_slow_fraction` | $[0.0, 1.0]$ or `NaN` | dimensionless | Realized slow proportion $N_{\text{slow}} / N$ (`NaN` when $N = 0$). |
| $c_i$ | `vehicle_classes[i]` | $\{0, 1\}$ | `0` = fast, `1` = slow | Permanent vehicle class assigned to vehicle $i$. |
| $v_{\max,i}$ | `vehicle_max_speeds[i]` | $\{v_{\max,\text{slow}}, v_{\max,\text{fast}}\}$ | cells/step | Permanent individual maximum speed of vehicle $i$. |
| $p$ | `slowdown_prob` | $[0.0, 1.0]$ | dimensionless | Independent per-vehicle, per-step random slowdown probability. |
| $T_{\text{warm}}$ | `warmup_steps` | $\mathbb{Z}_{\ge 0}$ | steps ($1.0\text{ s/step}$) | Transient steps executed and discarded before measurement. |
| $T$ | `steps` | $\mathbb{Z}_{\ge 1}$ | steps ($1.0\text{ s/step}$) | Post-warm-up steps over which metrics are averaged. |
| $R$ | `num_runs` | $\mathbb{Z}_{\ge 1}$ | runs | Number of independent replications in an ensemble. |
| $x_i(t)$ | `positions[i]` | $\{0, 1, \dots, L-1\}$ | cell index | Position of vehicle $i$ at step $t$ (in permanent cyclic order). |
| $v_i(t)$ | `speeds[i]` | $\{0, 1, \dots, v_{\max,i}\}$ | cells/step | Integer speed of vehicle $i$ at step $t$. |
| $g_i(t)$ | `gaps[i]` | $\{0, 1, \dots, L-1\}$ | empty cells | Empty cells strictly between vehicle $i$ and leader $(i+1)\bmod N$. |
| $\bar{v}(t)$ | `mean_speed` | $[0, v_{\max,\text{fast}}]$ or `NaN` | cells/step ($27.0\,\bar{v}\text{ km/h}$) | Mean vehicle speed $\frac{1}{N}\sum_{i=0}^{N-1} v_i(t)$ (`NaN` if $N = 0$). |
| $J(t)$ | `flow` | $[0, v_{\max,\text{fast}}]$ | **vehicles/step** ($3600\,J\text{ veh/h}$) | Space-averaged traffic flow $\frac{1}{L}\sum_{i=0}^{N-1} v_i(t) = \rho \bar{v}(t)$ ($0.0$ if $N = 0$). |

**Dimensional Correction (Phase 2):**
Because $\rho = N/L$ has units of $\text{vehicles/cell}$ and $\bar{v}$ has units of $\text{cells/step}$, their product has units of **vehicles per time step (`vehicles/step`)**, not "vehicles per cell per time step":
$$[\rho]\cdot[\bar{v}] = \left(\frac{\text{vehicles}}{\text{cell}}\right)\cdot\left(\frac{\text{cells}}{\text{step}}\right) = \frac{\text{vehicles}}{\text{step}}.$$
With $\Delta t = 1\text{ s/step}$, multiplying by $3600\text{ steps/hour}$ yields physical traffic flow in $\text{vehicles/hour}$ (`veh/h`).

---

## 4. Extended Parallel Update Rules (Heterogeneous Two-Class NaSch)

### 4.1 Assumptions Modified vs. Retained
- **Relaxed Assumption (A3):** Vehicles are no longer required to share a single maximum speed. Instead, each vehicle $i \in \{0, \dots, N-1\}$ is permanently assigned a class $c_i \in \{0\text{ (fast)},\; 1\text{ (slow)}\}$ with individual maximum speed:
  $$v_{\max,i} = \begin{cases} v_{\max,\text{fast}} & \text{if } c_i = 0, \\ v_{\max,\text{slow}} & \text{if } c_i = 1, \end{cases} \qquad 1 \le v_{\max,\text{slow}} \le v_{\max,\text{fast}}.$$
  Setting `slow_fraction = 0.0` sets $c_i = 0$ and $v_{\max,i} = v_{\max,\text{fast}}$ for all $i$, recovering the original homogeneous NaSch model bit-for-bit.
- **Retained Assumptions:** Single lane with no overtaking, no entries/exits, periodic ring of $L$ cells (A1); one vehicle per occupied cell, $\Delta x = 7.5\text{ m}$, $\Delta t = 1\text{ s}$ (A2); integer speeds $0 \le v_i(t) \le v_{\max,i}$ (A4); simultaneous parallel updates (A5); identical independent random slowdown probability $p$ across both vehicle classes (A6); no traffic lights, slopes, or lane changes (A7).

### 4.2 Class Assignment and Initialization
1. $N$ distinct cell positions are generated (`"random"`, `"uniform"`, or `"clustered"`) and sorted ascending ($0 \le x_0 < \dots < x_{N-1} < L$).
2. Exactly $N_{\text{slow}} = \text{round}(\alpha_{\text{target}} N)$ distinct vehicle indices are chosen uniformly without replacement using the model's dedicated seeded `np.random.default_rng` (`PCG64`) and assigned class `1` (`slow`); the remaining $N_{\text{fast}} = N - N_{\text{slow}}$ indices receive class `0` (`fast`). When $N_{\text{slow}} \in \{0, N\}$, no extra RNG draws are consumed, preserving exact Phase 1 random streams.
3. Initial speeds obey each vehicle's individual limit $0 \le v_i(0) \le v_{\max,i}$: `"zero"` sets $v_i(0)=0$; `"max"` sets $v_i(0)=v_{\max,i}$; `"random"` draws $v_i(0) \sim \text{Uniform}\{0, \dots, v_{\max,i}\}$.

### 4.3 Simultaneous Four-Rule Step
At step $t \to t+1$, for all $N \ge 1$ vehicles in cyclic spatial order:

1. **Gap computation (from pre-movement positions $x(t)$):**
   $$g_i(t) = \bigl(x_{(i+1)\bmod N}(t) - x_i(t) - 1\bigr) \bmod L \in \{0, 1, \dots, L-1\}.$$
2. **Rule 1 (Individual Acceleration):**
   $$v_i^{(1)} = \min\bigl(v_i(t) + 1,\; v_{\max,i}\bigr).$$
3. **Rule 2 (Collision-Free Braking):**
   $$v_i^{(2)} = \min\bigl(v_i^{(1)},\; g_i(t)\bigr).$$
4. **Rule 3 (Stochastic Slowdown):**
   Independently per vehicle, draw $u_i \sim \text{Uniform}[0, 1)$:
   $$v_i(t+1) = \begin{cases} \max\bigl(v_i^{(2)} - 1,\; 0\bigr) & \text{if } u_i < p, \\ v_i^{(2)} & \text{otherwise.} \end{cases}$$
5. **Rule 4 (Simultaneous Movement with Periodic Boundary):**
   $$x_i(t+1) = \bigl(x_i(t) + v_i(t+1)\bigr) \bmod L.$$

**Collision-Freeness, Non-Overtaking, and Class Conservation Proof ($N \ge 2$):**
Because $0 \le v_i(t+1) \le g_i(t)$ and $v_{(i+1)\bmod N}(t+1) \ge 0$, vehicle $i$'s unwrapped position satisfies
$$x_i(t) + v_i(t+1) \le x_i(t) + g_i(t) = x_{(i+1)\bmod N}(t) - 1 < x_{(i+1)\bmod N}(t) \le x_{(i+1)\bmod N}(t) + v_{(i+1)\bmod N}(t+1).$$
Therefore, no two vehicles can occupy the same cell, no vehicle can overtake its leader, array index $i$ permanently tracks the same physical vehicle across wrap-arounds, and both $c_i$ and $v_{\max,i}$ are exactly conserved for all $t \ge 0$.

---

## 5. Analytical Reference Applicability and Phase 1–2 Hardening

### 5.1 Analytical Reference Boundaries (`compute_analytical_reference`)
- **Homogeneous Deterministic Eq. (6)** ($J(\rho) = \min(\rho v_{\max}, 1 - \rho)$, $\rho_c = 1/(v_{\max}+1)$):
  Applies **strictly** when $p = 0$ and all vehicles on the road share a single uniform speed limit $v_{\max}^{\text{eff}}$ (all fast, all slow, or $v_{\max,\text{slow}} = v_{\max,\text{fast}}$), in steady state after warm-up, using realized $\rho = N/L$.
  It **does NOT apply to heterogeneous mixed traffic**: on a single lane without overtaking, even a small fraction of slow vehicles acts as moving bottlenecks, causing faster vehicles to platoon behind them and depressing steady-state flow below $\min(\rho v_{\max,\text{fast}}, 1 - \rho)$ (at $p = 0$, down to $\min(\rho v_{\max,\text{slow}}, 1 - \rho)$ once platooning completes).
- **Homogeneous Dilute Free-Flow Approximation Eq. (7)** ($J \approx \rho (v_{\max} - p)$):
  Applies **strictly** to homogeneous traffic with $0 \le p < 1$ in the dilute regime $\rho < \rho_c$ (exact for an isolated vehicle $N = 1, L > v_{\max}$, and an upper bound for $N \ge 2$).
  - At **$p = 1.0$**, Rule 1 ($+1$) and Rule 3 ($-1$) cancel deterministically, making the chain non-ergodic (vehicles starting at rest remain permanently frozen at $v = 0$). Accordingly, `stochastic_free_flow_approximation` now **raises `ValueError` for $p = 1.0$**, and `compute_analytical_reference` reports `applicable = False`.
  - For **$\rho \ge \rho_c$**, vehicles interact heavily and Eq. (7) can exceed the physical maximum flow ($> 1.0$); `compute_analytical_reference` marks Eq. (7) as not applicable outside $\rho < \rho_c$.

### 5.2 Draft Paper Gaps & Phase 1–2 Engineering Corrections
The attached draft research paper (left unmodified) still contains incomplete text (truncated Section 1.1, missing Figure 1, empty Section 3.2 and Sections 4–7, truncated References). In the codebase, the following hardening corrections are enforced:

| Area | Issue Identified | Resolution in `traffic_sim` |
| :--- | :--- | :--- |
| Dilute Eq. (7) at $p = 1$ | Previously returned $\rho(v_{\max}-1)$ despite non-ergodic freeze at $p = 1$. | `stochastic_free_flow_approximation` strictly enforces $0 \le p < 1$; `compute_analytical_reference` guards $p = 1$, $\rho \ge \rho_c$, and heterogeneous traffic. |
| Explicit states (`from_state`) | `np.asarray(..., dtype=np.int64)` silently truncated floats (`1.7 -> 1`) and converted bools. | Strict `_as_strict_int_array` validator rejects floats (including `1.0`), bools, strings, and 2D arrays with `TypeError`/`ValueError`. |
| Undefined empty-road metrics | Internal `NaN` is mathematically correct but non-standard in JSON. | Preserves `math.nan` internally in Python/NumPy; `traffic_sim/serialization.py` (`sanitize_for_json`, `to_json(..., allow_nan=False)`) and `.to_dict()` convert all non-finite floats strictly to JSON `null`. |
| Traffic flow units | Phase 1 docstring mislabeled $J$ as "vehicles per cell per time step". | Corrected throughout code and docs to `vehicles/step` (and `veh/h` in physical units). |
| Correlated within-run SD | Single-run time series steps are temporally autocorrelated. | Documented distinction between within-run temporal SD (`SimulationResult.flow_std`, `ddof=0`) and independent across-run SD/SEM (`EnsembleResult.flow_std`, `ddof=1`; `flow_sem = std / sqrt(R)`). |
| Reproducible dependencies | Only unpinned bounds existed in `requirements.txt`. | Recorded exact tested versions in `requirements-lock.txt` alongside bounded `requirements.txt` and `pyproject.toml`. |

---

## 6. Model Limitations (Phase 2)

1. **Textbook reference scope:** Model selection was discussed in consultation with the course professor; the full text of Gordon & Guilfoos (2017) Chapter 14 is not archived in this repository, so equation-by-equation textbook comparison is outside the repository artifacts.
2. **No overtaking / single-lane moving-bottleneck severity:** Because Assumption (A1) forbids passing, even a small fraction of slow vehicles dominates long-run single-lane speed at moderate densities; real multi-lane highways allow faster vehicles to pass slow trucks, softening this drop.
3. **Homogeneous vehicle length and slowdown probability:** Slow vehicles currently share the same cell length ($7.5\text{ m}$) and randomization probability $p$ as fast vehicles; trucks in real traffic are longer (2–3 cells) and may have different acceleration/braking behavior.
4. **Finite-size and warm-up sensitivity in heterogeneous rings:** In single-lane mixed traffic, platoon formation time scales as $O(L / (v_{\max,\text{fast}} - v_{\max,\text{slow}}))$, requiring longer warm-up periods than homogeneous free flow.
5. **No empirical validation yet:** Quantitative comparison against real highway traffic observations has not been conducted.
