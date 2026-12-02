# Scientific Findings and Interpretation — Phase 4 Experiments

All numerical claims below are traced directly to generated artifacts in `research/data/aggregated/` and `research/tables/`. Confidence intervals denote two-sided 95% Student-$t$ intervals across $R = 30$ independent replications (`df = 29`). These findings characterize the idealized single-lane Nagel–Schreckenberg model and **do not constitute empirical real-world highway validation**.

---

## 1. Experiment A — Fundamental Diagram (Flow–Density & Speed–Density)

**Source Artifacts:** [exp_a_fundamental_diagram_summary.csv](data/aggregated/exp_a_fundamental_diagram_summary.csv), [table_1_fundamental_diagram_peaks.md](tables/table_1_fundamental_diagram_peaks.md), [fig_01_fundamental_diagram.png](figures/fig_01_fundamental_diagram.png)

### Key Findings
1. **Sharp Capacity Collapse Under Stochastic Braking:**
   In the deterministic limit ($p = 0.0$), flow attains the exact theoretical triangular peak $J_{\max} = 0.83333\text{ veh/step}$ ($3000.0\text{ veh/h}$) at critical density $\rho_c = 50/300 = 0.1667$ with zero variance ($\text{SD} = 0.00000$). Introducing random braking sharply lowers maximum capacity:
   - $p = 0.1$: peak $J = 0.67125 \pm 0.00255\text{ veh/step}$ ($2416.5\text{ veh/h}$, **$-19.5\%$** vs. $p = 0$) at $\rho = 0.1600$.
   - $p = 0.2$: peak $J = 0.56310 \pm 0.00389\text{ veh/step}$ ($2027.2\text{ veh/h}$, **$-32.4\%$**) at $\rho = 0.1400$.
   - $p = 0.3$: peak $J = 0.47718 \pm 0.00534\text{ veh/step}$ ($1717.8\text{ veh/h}$, **$-42.7\%$**) at $\rho = 0.1200$.
   - $p = 0.4$: peak $J = 0.42165 \pm 0.00628\text{ veh/step}$ ($1517.9\text{ veh/h}$, **$-49.4\%$**) at $\rho = 0.1000$.
2. **Leftward Shift of Critical Density:**
   As $p$ rises from `0.0` to `0.4`, the density at which maximum flow occurs shifts systematically downward from $\rho = 0.1667$ to $\rho = 0.1000$. Random slowdowns destabilize dense free-flowing platoons well before deterministic headway exhaustion occurs, triggering premature breakdown into congested stop-and-go flow.
3. **Peak Statistical Variability Near the Phase Transition:**
   Across-run standard deviation peaks right around the free-flow-to-congestion transition (e.g., for $p = 0.4$, $s_J = 0.01681$ at $\rho = 0.1000$ vs. $s_J = 0.00043$ at $\rho = 0.0500$ and $s_J = 0.00171$ at $\rho = 0.6000$), reflecting intermittent nucleation and dissipation of spontaneous jam waves near criticality.
4. **Speed–Density Regimes:**
   Mean speed exhibits a nearly flat free-flow plateau near $v_{\max} - p$ at very low density, a steep transition cliff around $\rho \in [0.10, 0.22]$, and a concave congested tail approaching $0.0000\text{ cells/step}$ at $\rho = 1.0000$ (complete gridlock). At $\rho = 0.0000$, flow is identically $0.00000$ and mean speed is properly recorded as undefined (`N/A`).

---

## 2. Experiment B — Stochastic Sensitivity Across Traffic Regimes

**Source Artifacts:** [exp_b_stochastic_sensitivity_summary.csv](data/aggregated/exp_b_stochastic_sensitivity_summary.csv), [table_2_stochastic_sensitivity.md](tables/table_2_stochastic_sensitivity.md), [fig_02_stochastic_sensitivity.png](figures/fig_02_stochastic_sensitivity.png)

### Key Findings
1. **Regime-Dependent Nonlinearity and Crossover:**
   - **Light traffic ($\rho = 0.08$, $N = 24$):** Flow decreases gently and nearly linearly from $0.40000$ ($p = 0.0$) to $0.35216 \pm 0.00176$ ($p = 0.50$, a modest $-12.0\%$ reduction), because wide headways absorb isolated braking events. Between $p = 0.50$ and $p = 0.75$, however, flow undergoes a sharp breakdown to $0.16434 \pm 0.00303$ (speed plunges from $4.402$ to $2.054\text{ cells/step}$) as frequent braking induces congestion even at low density.
   - **Moderate traffic ($\rho = 0.20$, $N = 60$):** Exhibits the steepest immediate sensitivity to noise. Increasing $p$ from `0.0` to `0.30` cuts flow by **$-45.4\%$** ($0.80000 \to 0.43698 \pm 0.00196$). Notably, by $p = 0.40$, moderate-density flow ($0.36081 \pm 0.00221$) falls **below** light-density flow ($0.36436 \pm 0.00027$)—demonstrating a noise-driven capacity inversion.
   - **Heavy traffic ($\rho = 0.50$, $N = 150$):** Already gap-constrained at $p = 0$ ($J = 0.50000$, $\bar{v} = 1.0000$), flow declines smoothly and monotonically to $0.29727 \pm 0.00069$ at $p = 0.30$ and $0.20069 \pm 0.00064$ at $p = 0.50$.
2. **Non-Ergodic Boundary at $p = 1.00$:**
   Across all three regimes initialized from rest ($v_0 = 0$), setting $p = 1.00$ yields identically $J = 0.00000$ and $\bar{v} = 0.0000$ ($\text{SD} = 0$). Because Rule 1 (+1) and Rule 3 (−1) cancel deterministically, vehicles starting from rest can never accelerate, confirming why the dilute approximation Eq. (7) is invalid at $p = 1$.

---

## 3. Experiment C — Heterogeneous Two-Class Traffic

**Source Artifacts:** [exp_c_heterogeneous_traffic_summary.csv](data/aggregated/exp_c_heterogeneous_traffic_summary.csv), [table_3_heterogeneous_impact.md](tables/table_3_heterogeneous_impact.md), [fig_03_heterogeneous_traffic.png](figures/fig_03_heterogeneous_traffic.png)

### Key Findings
1. **Severe Single-Lane Moving-Bottleneck Effect at Low and Moderate Densities:**
   Because overtaking is forbidden on a single lane, adding just **10% slow vehicles** ($v_{\max,\text{slow}} = 3$ vs. $v_{\max,\text{fast}} = 5$, $p = 0.30$) causes fast vehicles to accumulate in platoons behind slow leaders:
   - **Light ($\rho = 0.0667$, $N = 20$):** Introducing just 2 slow vehicles (10%) slashes mean flow by **$-42.3\%$** ($0.31166 \pm 0.00015 \to 0.17970 \pm 0.00040$) and drags fast vehicles' average speed from $4.675$ down to $2.695\text{ cells/step}$—virtually identical to slow vehicles ($2.698\text{ cells/step}$). Those first 10% slow vehicles account for **99.3%** of the entire drop from 0% to 100% slow ($0.17875 \pm 0.00011$).
   - **Low-Moderate ($\rho = 0.1333$, $N = 40$):** Adding 4 slow vehicles (10%) lowers flow by **$-23.1\%$** ($0.46440 \pm 0.00341 \to 0.35719 \pm 0.00063$), representing **92.6%** of the total drop to 100% slow ($0.34858 \pm 0.00043$), while cutting across-run SD by **5.5×** ($0.00913 \to 0.00167$) as slow vehicles suppress fast-mode jam fluctuations.
   - **Moderate ($\rho = 0.2000$, $N = 60$):** Already partially congested at 0% slow ($\bar{v} = 2.187 < 3$), flow drops by a modest **$-3.7\%$** at 10% slow ($0.43742 \to 0.42116$) and **$-5.0\%$** at 100% slow ($0.41538$).
2. **Complete Speed-Limit Insensitivity in Heavy Congestion:**
   - **Heavy ($\rho = 0.4000$, $N = 120$):** Mean flow is statistically invariant across the entire 0%–100% spectrum: $0.34704 \pm 0.00100$ (0% slow) vs. $0.34588 \pm 0.00096$ (100% slow), a difference of only $-0.33\%$ with overlapping 95% CIs. Because average speed ($\sim 0.865\text{ cells/step}$) is strictly gap-limited far below $v_{\max,\text{slow}} = 3$, individual maximum speeds rarely bind.
3. **Class Speed Equalization:**
   Across every mixed single-lane steady state (10%–75% slow), fast-class mean speed and slow-class mean speed converge within $\le 0.003\text{ cells/step}$ (Table 3), quantitatively confirming that no-overtaking single-lane geometry enforces complete platoon locking.

---

## 4. Representative Space–Time Regimes

**Source Artifacts:** [fig_07_spacetime_regimes.png](figures/fig_07_spacetime_regimes.png), [experiment_manifest.json](config/experiment_manifest.json) (`spacetime_regimes`)

Three deterministic-seed trajectories (`L = 100`, `120` measurement steps) visually illustrate the macroscopic mechanisms quantified in Experiments A–C:
- **(a) Free Flow ($\rho = 0.08, p = 0.15$, seed `101`):** Smooth forward-sloping trajectories (`mean_flow = 0.3867`, `mean_speed = 4.833 cells/step`) with zero stopped vehicles.
- **(b) Spontaneous Stop-and-Go Waves ($\rho = 0.28, p = 0.35$, seed `505`):** Starting from uniform high-speed flow with no road obstacle, random slowdowns nucleate dense crimson stopped clusters (`v = 0`) that propagate **backward** (opposite vehicle motion) around the periodic ring (`mean_flow = 0.3609`, `mean_speed = 1.289 cells/step`).
- **(c) Slow-Vehicle Bottleneck ($\rho = 0.16$, 2 slow vehicles with $v_{\max} = 2$, $p = 0.15$, seed `606`):** Dark slow-vehicle diagonals act as moving dams with wide empty gaps ahead and compressed queues of faster vehicles stacked directly behind (`fast_mean_speed = 1.816` vs. `slow_mean_speed = 1.808 cells/step`).
