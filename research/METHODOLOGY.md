# Experimental Methodology — Phase 4 Scientific Study

**Project:** A Stochastic Model of Traffic Flow: A Nagel–Schreckenberg Cellular Automaton Study  
**Model Context:** Single-lane Nagel–Schreckenberg cellular automaton (homogeneous baseline + two-class heterogeneous extension), retained for this study following consultation with the course professor regarding project scope and model selection (referencing the Stochastic Model of Traffic topic in Gordon & Guilfoos, 2017, Chapter 14).  
**Scope:** Controlled computational experiments and mathematical verification. No empirical real-world highway dataset is used, and no empirical validation is claimed.

---

## 1. Software, Hardware, and Provenance

All experiments were executed offline via [run_all_experiments.py](run_all_experiments.py), delegating strictly to the verified `traffic_sim` Python package (commit `308d2e1`, recorded in [experiment_manifest.json](config/experiment_manifest.json)):

- **Hardware / OS:** Apple Silicon (`arm64`), macOS (`Darwin 24.6.0`), suitable for an M1 MacBook Air (8 GB RAM) and ordinary Linux laptops.
- **Software Versions:** Python `3.12.16`, NumPy `2.5.5`, Matplotlib `3.11.2`, Flask `3.1.3`, Pytest `9.2.0`.
- **Total Suite Runtime:** `172.75 s` (~2.9 minutes) for `6,838` total simulation runs across Experiments A–F plus 3 representative space–time runs.

### Exact Reproduction Command

```bash
source .venv/bin/activate
python research/run_all_experiments.py
```

---

## 2. Parameter Selection and Scientific Justification

### Road Length ($L = 300$ Baseline; $L = 500$ Dilute; $L \in [50, 1000]$ Finite-Size)
- **Exact Discrete Densities and Class Proportions:** Selecting $L = 300$ cells ($2.25\text{ km}$ at $7.5\text{ m/cell}$) eliminates rounding discrepancies across every primary study condition:
  - Deterministic critical densities $\rho_c = 1 / (v_{\max} + 1)$ are **exact integers** for $v_{\max} \in \{1, 3, 5\}$ ($N_c = 150, 75, 50$ vehicles).
  - All 21 density points in Experiment A ($\rho = 0.00$ to $1.00$, with fine $0.02$ increments around $\rho_c = 0.1667$) map to exact integer vehicle counts.
  - All four densities in Experiment C ($N \in \{20, 40, 60, 120\}$) are multiples of `20`, making every slow-vehicle proportion $\alpha \in \{0\%, 10\%, 25\%, 50\%, 75\%, 100\%\}$ an **exact integer count** $N_{\text{slow}}$.
- **Finite-Size Justification:** Experiment F independently evaluates $L \in \{50, 100, 200, 300, 500, 1000\}$ at exact $\rho \in \{0.20, 0.40\}$ and confirms that mean flow at $L = 300$ agrees with $L = 1000$ within `0.19%` (at $\rho = 0.20$) and `0.07%` (at $\rho = 0.40$).

### Warm-Up ($T_{\text{warm}}$) and Measurement Duration ($T$)
- **Homogeneous Baseline (Experiments A, B):** $T_{\text{warm}} = 600$ steps ($2L$) and $T = 1000$ steps. Experiment E independently tests $T_{\text{warm}} \in [0, 1500]$ from both random and worst-case clustered-jam initial layouts, verifying that initial-condition bias drops below `0.5%` and within overlapping 95% confidence intervals by $T_{\text{warm}} = 400$–$600$.
- **Heterogeneous Platooning (Experiment C):** Extended to $T_{\text{warm}} = 1000$ steps ($> 3L$) because fast-to-slow catch-up times in a single-lane ring scale as $O(L / (v_{\max,\text{fast}} - v_{\max,\text{slow}})) \approx 150$–$300$ steps.
- **Dilute Stochastic Verification (Experiment D2):** Uses $L = 500$ and $T = 2000$ steps to achieve high precision down to the isolated single-vehicle limit ($N = 1$, $\rho = 0.0020$).
- **Finite-Size Scaling (Experiment F):** Scales warm-up proportionally with ring length via $T_{\text{warm}} = \max(400, 2L)$ so larger rings ($L = 500, 1000$) also reach steady state before measurement.

---

## 3. Reproducible Random-Number Hierarchy

Every simulation uses NumPy's isolated `PCG64` generator (`np.random.default_rng`), never touching global random state. All seeds derive deterministically from one master seed (`MASTER_SEED = 20260401`) via a three-level `np.random.SeedSequence` tree:

1. **Experiment Level:** `SeedSequence(20260401).spawn(6)` assigns a distinct 64-bit seed to each of Experiments A–F.
2. **Condition Level:** Each experiment spawns one independent 64-bit `condition_seed` per parameter combination.
3. **Replicate Level:** Each condition spawns $R = 30$ independent 64-bit replicate seeds (`seed`), each recorded as an exact decimal string in `research/data/raw/*.csv` and `*.json` to prevent floating-point truncation across tools.

---

## 4. Statistical Estimators and Correlation Discipline

### Primary Observables (Lattice and Physical Units)
For each replicate $r \in \{1, \dots, R\}$ over measurement steps $t = T_{\text{warm}} + 1, \dots, T_{\text{warm}} + T$:
- Step-averaged traffic flow (vehicles/step; $1\text{ veh/step} = 3600\text{ veh/h}$):
  $$J_r = \frac{1}{T}\sum_{t} \left(\frac{1}{L}\sum_{i=1}^N v_i(t)\right) = \rho \bar{v}_r$$
- Step-averaged mean speed (cells/step; $1\text{ cell/step} = 27.0\text{ km/h}$), defined for $N \ge 1$ and preserved as `NaN` (`null` in JSON, `N/A` in tables) when $N = 0$:
  $$\bar{v}_r = \frac{1}{T}\sum_{t} \left(\frac{1}{N}\sum_{i=1}^N v_i(t)\right)$$

### Independent Replications vs. Correlated Time Steps
Successive time steps $J(t), J(t+1)$ within a single run are strongly autocorrelated (Experiment E2 measures lag-1 autocorrelation $r_1 = 0.882$ at $T = 1000$). Consequently, treating within-run steps as independent observations (`within_run_std / sqrt(T)`) severely underestimates statistical uncertainty (by **5.2× to 6.0×** in Experiment E2).

All reported uncertainty intervals are therefore computed **strictly across the $R = 30$ independent replications** $\{X_1, \dots, X_R\}$ (implemented in [stats_utils.py](stats_utils.py)):
- **Sample Mean:** $\bar{X} = \frac{1}{R}\sum_{r=1}^R X_r$
- **Sample Standard Deviation (`ddof = 1`):** $s = \sqrt{\frac{1}{R - 1}\sum_{r=1}^R (X_r - \bar{X})^2}$
- **Standard Error of the Mean:** $\text{SEM} = s / \sqrt{R}$
- **Two-Sided 95% Student-$t$ Confidence Interval:** $\bar{X} \pm t_{0.975,\, R-1} \cdot \text{SEM}$ (for $R = 30$, $\text{df} = 29$, $t_{0.975,\, 29} = 2.045230$).

---

## 5. Experiment Matrix Overview

| ID | Study Focus | Fixed Controls | Varied Factors | $T_{\text{warm}} / T$ | $R$ | Total Runs |
| :--- | :--- | :--- | :--- | :---: | :---: | ---: |
| **A** | Fundamental Diagram | $L=300, v_{\max}=5, \alpha=0$ | 21 exact $\rho \in [0, 1]$ $\times$ 5 $p \in \{0.0, 0.1, 0.2, 0.3, 0.4\}$ | $600 / 1000$ | 30 | 3,150 |
| **B** | Stochastic Sensitivity | $L=300, v_{\max}=5, \alpha=0$ | 3 regimes ($\rho \in \{0.08, 0.20, 0.50\}$) $\times$ 11 $p \in [0, 1]$ | $600 / 1000$ | 30 | 990 |
| **C** | Heterogeneous Traffic | $L=300, v_{\max}=5/3, p=0.30$ | 4 exact $\rho \in \{0.0667, 0.1333, 0.20, 0.40\}$ $\times$ 6 $\alpha \in [0, 1]$ | $1000 / 1000$ | 30 | 720 |
| **D1** | Deterministic Verification | $L=300, p=0, \alpha=0$ | $v_{\max} \in \{1, 3, 5\}$ $\times$ 2 layouts $\times$ 9–10 densities | $600 / 200$ | 1 | 58 |
| **D2** | Dilute Eq. (7) Test | $L=500, v_{\max}=5, \alpha=0$ | $p \in \{0.1, 0.2, 0.3\}$ $\times$ 9 sub-critical $\rho \in [0.002, 0.15]$ | $600 / 2000$ | 30 | 810 |
| **E** | Numerical Convergence | $L=300, \rho=0.20, v_{\max}=5, p=0.30$ | E1: 9 $T_{\text{warm}} \times 2$ layouts; E2: 7 $T \in [50, 4000]$ | varied | 30 | 750 |
| **F** | Finite-Size Sensitivity | $v_{\max}=5, p=0.30, \alpha=0$ | 6 $L \in \{50..1000\}$ $\times$ 2 exact $\rho \in \{0.20, 0.40\}$ | $\max(400, 2L) / 1000$ | 30 | 360 |
