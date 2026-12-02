# Verification, Numerical Convergence, and Finite-Size Analysis (Experiments D, E, F)

This document summarizes the mathematical verification, transient/horizon convergence, autocorrelation, and finite-size scaling evidence generated in Phase 4. All results are traced to `research/data/aggregated/` and `research/tables/`.

> **Verification vs. Validation:** Experiments D–F establish **computational verification** (correctness of the discrete update rules, steady-state convergence, and statistical estimators relative to the mathematical model). They do **not** establish empirical real-world validation against highway traffic measurements.

---

## 1. Experiment D — Mathematical Verification

**Source Artifacts:** [exp_d1_deterministic_verification.csv](data/aggregated/exp_d1_deterministic_verification.csv), [exp_d2_dilute_approximation.csv](data/aggregated/exp_d2_dilute_approximation.csv), [table_4_deterministic_verification.md](tables/table_4_deterministic_verification.md), [table_5_dilute_approximation.md](tables/table_5_dilute_approximation.md), [fig_04_mathematical_verification.png](figures/fig_04_mathematical_verification.png)

### Part D1 — Exact Deterministic Verification ($p = 0$)
Tested homogeneous deterministic traffic ($p = 0$, $L = 300$, $T_{\text{warm}} = 600$, $T = 200$) across three speed limits ($v_{\max} \in \{1\text{ [Rule 184]},\; 3,\; 5\}$), two initializations (`random` and worst-case `clustered` jam), and 9–10 densities each including exact boundaries ($N = 0, 1, N_c - 1, N_c, N_c + 1, 299, 300$):

| $v_{\max}$ | Theoretical $\rho_c = 1/(v_{\max}+1)$ | Peak Exact $J_{\max} = v_{\max}/(v_{\max}+1)$ | Cases Tested | Pass Count (tol `1.0e-10`) | Max $|J_{\text{sim}} - J_{\text{exact}}|$ |
| ---: | ---: | ---: | ---: | :---: | ---: |
| 1 | 0.5000 | 0.500000 | 18 | 18 / 18 | `5.55e-17` |
| 3 | 0.2500 | 0.750000 | 20 | 20 / 20 | `1.11e-16` |
| 5 | 0.1667 | 0.833333 | 20 | 20 / 20 | `2.22e-16` |
| **Total** | — | — | **58** | **58 / 58 (PASS)** | **`2.22e-16`** |

Every single case—including complete relaxation from bumper-to-bumper clustered jams at exact critical density $\rho_c$—matches Equation (6) to IEEE-754 float64 machine precision ($\le 2.22 \times 10^{-16} \ll 10^{-10}$).

### Part D2 — Dilute Stochastic Approximation Investigation (Eq. 7: $J \approx \rho (v_{\max} - p)$)
Evaluated homogeneous traffic ($L = 500$, $v_{\max} = 5$, $\rho_c = 0.1667$, $T_{\text{warm}} = 600$, $T = 2000$, $R = 30$) strictly below $\rho_c$ for $p \in \{0.1, 0.2, 0.3\}$:

1. **Exactness in the Isolated-Vehicle Limit ($N = 1$, $\rho = 0.0020$):**
   - $p = 0.1$: $\bar{v} = 4.9000$ vs. exact $4.9000$ ($+0.00\%$).
   - $p = 0.2$: $\bar{v} = 4.8028$ vs. exact $4.8000$ ($+0.06\%$, within 95% CI).
   - $p = 0.3$: $\bar{v} = 4.7003$ vs. exact $4.7000$ ($+0.01\%$).
2. **Tight Dilute Accuracy Only for $\rho \le 0.08$:**
   At $\rho = 0.0800$ ($N = 40$), relative error remains modest: $-0.33\%$ ($p = 0.1$), $-0.57\%$ ($p = 0.2$), and $-0.79\%$ ($p = 0.3$).
3. **Systematic Breakdown Well Below $\rho_c$:**
   Even strictly below $\rho_c = 0.1667$, multi-vehicle braking interactions cause simulated flow to fall sharply below $\rho(v_{\max} - p)$:
   - At $\rho = 0.1200$ ($N = 60$): $-0.88\%$ ($p = 0.1$), $-3.19\%$ ($p = 0.2$), **$-17.20\%$** ($p = 0.3$).
   - At $\rho = 0.1500$ ($N = 75$): **$-8.23\%$** ($p = 0.1$), **$-23.21\%$** ($p = 0.2$), **$-35.15\%$** ($p = 0.3$).
   - Across all $N \ge 5$, $J_{\text{sim}} < \rho(v_{\max} - p)$ strictly. This quantitatively confirms why Equation (7) must be treated strictly as an **approximate dilute upper-bound reference**, never as an exact relation across $(0, \rho_c)$.

---

## 2. Experiment E — Numerical Convergence & Temporal Autocorrelation

**Source Artifacts:** [exp_e1_warmup_convergence.csv](data/aggregated/exp_e1_warmup_convergence.csv), [exp_e2_measurement_convergence.csv](data/aggregated/exp_e2_measurement_convergence.csv), [table_6_convergence_analysis.md](tables/table_6_convergence_analysis.md), [fig_05_numerical_convergence.png](figures/fig_05_numerical_convergence.png)

Tested at a challenging near-critical stochastic condition ($L = 300$, $\rho = 0.20$, $N = 60$, $v_{\max} = 5$, $p = 0.30$, $R = 30$):

### Part E1 — Warm-Up Convergence ($T = 500$)
- **Severe Bias Without Warm-Up:** At $T_{\text{warm}} = 0$, clustered-jam initialization underestimates steady-state flow by **$-6.87\%$** relative to random initialization ($0.40979 \pm 0.00446$ vs. $0.44000 \pm 0.00251$, non-overlapping 95% CIs). Even at $T_{\text{warm}} = 25$, a $-2.37\%$ gap persists ($0.42572$ vs. $0.43605$).
- **Convergence Criterion Met by $T_{\text{warm}} \ge 400$–$600$:** Starting at $T_{\text{warm}} = 400$, the clustered-vs.-random relative gap falls below `0.5%` (`0.31%` at $400$, `0.46%` at $600$, `0.10%` at $1000$, `0.16%` at $1500$) with fully overlapping 95% CIs centered on $J \approx 0.437$–$0.439\text{ veh/step}$. This justifies selecting $T_{\text{warm}} = 600$ ($2L$) for homogeneous experiments (and $T_{\text{warm}} = 1000$ for heterogeneous platooning).

### Part E2 — Measurement Duration & Correlated-Step Bias ($T_{\text{warm}} = 600$)
- Mean flow stabilizes consistently around $0.437$–$0.438\text{ veh/step}$ for $T \ge 250$, while the $R = 30$ ensemble 95% $t$-CI half-width shrinks cleanly from $\pm 0.00866$ ($T = 50$) to $\pm 0.00227$ ($T = 1000$, relative precision `±0.52%`) and $\pm 0.00135$ ($T = 4000$, `±0.31%`).
- **Quantitative Proof of Autocorrelation Error:** Within a single run, step flows exhibit strong lag-1 temporal autocorrelation ($r_1 = 0.882$ at $T = 1000$, $0.891$ at $T = 4000$). Consequently:
  - At $T = 1000$, the **true single-run estimator SD** measured across 30 independent runs is `0.00609`, whereas the naive within-run formula $\text{SD}_{\text{step}} / \sqrt{T}$ yields only `0.00117`—**underestimating single-run uncertainty by a factor of `5.2×`** (rising to **`6.0×`** at $T = 4000$: `0.00360` vs. `0.00060`).
  - Independent replications (`ddof = 1` across $R = 30$ seeds) are therefore mandatory for valid confidence intervals.

---

## 3. Experiment F — Finite-Size Sensitivity

**Source Artifacts:** [exp_f_finite_size_summary.csv](data/aggregated/exp_f_finite_size_summary.csv), [table_7_finite_size_sensitivity.md](tables/table_7_finite_size_sensitivity.md), [fig_06_finite_size_sensitivity.png](figures/fig_06_finite_size_sensitivity.png)

Tested road lengths $L \in \{50, 100, 200, 300, 500, 1000\}$ at exact controlled densities $\rho \in \{0.20, 0.40\}$ ($v_{\max} = 5$, $p = 0.30$, $T_{\text{warm}} = \max(400, 2L)$, $T = 1000$, $R = 30$):

1. **Positive Small-Ring Bias for $L \le 100$:**
   - At $\rho = 0.20$: $L = 50$ yields $J = 0.44568 \pm 0.00320$ and $L = 100$ yields $0.44346 \pm 0.00343$, exceeding the large-ring plateau ($L = 1000$: $0.43658 \pm 0.00138$) by **$+2.08\%$** and **$+1.58\%$**, respectively.
   - At $\rho = 0.40$: $L = 50$ ($0.35046 \pm 0.00134$) exceeds $L = 1000$ ($0.34697 \pm 0.00061$) by **$+1.01\%$**.
   - Short rings constrain jam-cluster lengths and suppress full jam coexistence, slightly inflating mean flow.
2. **Stabilization at $L \ge 200$–$300$:**
   - By $L = 300$, mean flow ($0.43740 \pm 0.00242$ at $\rho = 0.20$; $0.34723 \pm 0.00074$ at $\rho = 0.40$) agrees with $L = 1000$ within `0.19%` and `0.07%` (overlapping 95% CIs), validating $L = 300$ as an accurate and laptop-efficient baseline.
3. **Variance Reduction With System Size:**
   - Across-run sample SD decreases consistently with $L$ (from `0.00857` at $L = 50$ to `0.00369` at $L = 1000$ for $\rho = 0.20$, and from `0.00358` to `0.00165` for $\rho = 0.40$), consistent with self-averaging across independent spatial regions of the ring.
