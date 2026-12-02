# Research Artifact Index — Phase 4

Complete manifest of all reproducible scripts, configurations, raw datasets, aggregated statistics, Markdown tables, publication-quality figures, and analysis documents generated for the ACM research paper **A Stochastic Model of Traffic Flow: A Nagel–Schreckenberg Cellular Automaton Study**.

---

## 1. Documentation Reports

| File | Description |
| :--- | :--- |
| [INDEX.md](INDEX.md) | This file — complete catalog of every research artifact. |
| [METHODOLOGY.md](METHODOLOGY.md) | Experimental design, justification of $L, T_{\text{warm}}, T, R$, SeedSequence hierarchy, Student-$t$ 95% CI formulas, and reproduction steps. |
| [FINDINGS.md](FINDINGS.md) | Detailed scientific findings and interpretation for Experiments A, B, C, and Space–Time Regimes, traced directly to generated tables and CSVs. |
| [VERIFICATION_AND_CONVERGENCE.md](VERIFICATION_AND_CONVERGENCE.md) | Dedicated report for Experiment D (exact deterministic & dilute Eq. 7 tests), Experiment E (warm-up, horizon, and autocorrelation bias), and Experiment F (finite-size scaling). |
| [LIMITATIONS.md](LIMITATIONS.md) | Modeling, statistical, and academic limitations (including provisional NaSch status and non-claim of empirical validation). |

---

## 2. Reproducible Python Scripts

| File | Description |
| :--- | :--- |
| [run_all_experiments.py](run_all_experiments.py) | Master runner executing Experiments A–F + representative space–time regimes via `traffic_sim`, writing all raw/aggregated data, Markdown tables, figures, and manifest. |
| [stats_utils.py](stats_utils.py) | Pure-Python exact two-sided Student-$t$ critical values, replicate summarizer (`ddof=1`, SEM, 95% CI), lag-1 autocorrelation, and `SeedSequence` helpers. |
| [plot_figures.py](plot_figures.py) | Headless Matplotlib (`Agg`) generator producing 300 DPI PNG and vector PDF (`pdf.fonttype=42`) figures. |

---

## 3. Configuration & Software Provenance

| File | Description |
| :--- | :--- |
| [config/experiment_manifest.json](config/experiment_manifest.json) | Complete parameter provenance, master seed (`20260401`), per-experiment seeds, Python/NumPy/Matplotlib/Flask/Pytest versions, OS/architecture, Git commit hash, and wall-clock runtimes. |

---

## 4. Raw Replicate Datasets (`data/raw/`)

Every row records one independent simulation run alongside its exact decimal 64-bit random seed, realized density $\rho = N/L$, realized slow share $\alpha = N_{\text{slow}}/N$, mean flow, mean speed, and within-run flow SD.

| CSV File | JSON File | Contents |
| :--- | :--- | :--- |
| [exp_a_fundamental_diagram_raw.csv](data/raw/exp_a_fundamental_diagram_raw.csv) | [exp_a_fundamental_diagram_raw.json](data/raw/exp_a_fundamental_diagram_raw.json) | 3,150 replicate runs (5 $p$ $\times$ 21 $\rho$ $\times$ 30 runs). |
| [exp_b_stochastic_sensitivity_raw.csv](data/raw/exp_b_stochastic_sensitivity_raw.csv) | [exp_b_stochastic_sensitivity_raw.json](data/raw/exp_b_stochastic_sensitivity_raw.json) | 990 replicate runs (3 regimes $\times$ 11 $p$ $\times$ 30 runs). |
| [exp_c_heterogeneous_traffic_raw.csv](data/raw/exp_c_heterogeneous_traffic_raw.csv) | [exp_c_heterogeneous_traffic_raw.json](data/raw/exp_c_heterogeneous_traffic_raw.json) | 720 replicate runs (4 densities $\times$ 6 slow shares $\times$ 30 runs). |
| [exp_d_verification_raw.csv](data/raw/exp_d_verification_raw.csv) | [exp_d_verification_raw.json](data/raw/exp_d_verification_raw.json) | 58 deterministic cases (in JSON) + 810 dilute Eq. (7) replicates (CSV & JSON). |
| [exp_e_convergence_raw.csv](data/raw/exp_e_convergence_raw.csv) | [exp_e_convergence_raw.json](data/raw/exp_e_convergence_raw.json) | 750 convergence replicates (E1 warm-up + E2 measurement horizon with lag-1 autocorrelation). |
| [exp_f_finite_size_raw.csv](data/raw/exp_f_finite_size_raw.csv) | [exp_f_finite_size_raw.json](data/raw/exp_f_finite_size_raw.json) | 360 finite-size replicates (6 road lengths $\times$ 2 densities $\times$ 30 runs). |

---

## 5. Aggregated Experimental Summaries (`data/aggregated/`)

Condition-level means, sample standard deviations (`ddof = 1`), standard errors (SEM), and two-sided 95% Student-$t$ confidence intervals across independent runs.

| CSV File(s) | JSON File | Experiment |
| :--- | :--- | :--- |
| [exp_a_fundamental_diagram_summary.csv](data/aggregated/exp_a_fundamental_diagram_summary.csv) | [exp_a_fundamental_diagram_summary.json](data/aggregated/exp_a_fundamental_diagram_summary.json) | Experiment A (105 conditions + peak capacity summary). |
| [exp_b_stochastic_sensitivity_summary.csv](data/aggregated/exp_b_stochastic_sensitivity_summary.csv) | [exp_b_stochastic_sensitivity_summary.json](data/aggregated/exp_b_stochastic_sensitivity_summary.json) | Experiment B (33 regime $\times p$ conditions). |
| [exp_c_heterogeneous_traffic_summary.csv](data/aggregated/exp_c_heterogeneous_traffic_summary.csv) | [exp_c_heterogeneous_traffic_summary.json](data/aggregated/exp_c_heterogeneous_traffic_summary.json) | Experiment C (24 density $\times$ slow-share conditions). |
| [exp_d1_deterministic_verification.csv](data/aggregated/exp_d1_deterministic_verification.csv), [exp_d2_dilute_approximation.csv](data/aggregated/exp_d2_dilute_approximation.csv) | [exp_d_verification_summary.json](data/aggregated/exp_d_verification_summary.json) | Experiment D (58 exact deterministic checks + 27 dilute Eq. 7 conditions). |
| [exp_e1_warmup_convergence.csv](data/aggregated/exp_e1_warmup_convergence.csv), [exp_e2_measurement_convergence.csv](data/aggregated/exp_e2_measurement_convergence.csv) | [exp_e_convergence_summary.json](data/aggregated/exp_e_convergence_summary.json) | Experiment E (18 warm-up + 7 measurement-horizon conditions). |
| [exp_f_finite_size_summary.csv](data/aggregated/exp_f_finite_size_summary.csv) | [exp_f_finite_size_summary.json](data/aggregated/exp_f_finite_size_summary.json) | Experiment F (12 road-length $\times$ density conditions). |

---

## 6. Formatted Publication Tables (`tables/`)

| File | Description |
| :--- | :--- |
| [table_1_fundamental_diagram_peaks.md](tables/table_1_fundamental_diagram_peaks.md) | Peak flow, peak density, SD, SEM, 95% CI, and speed at peak for $p = 0.0 \dots 0.4$. |
| [table_2_stochastic_sensitivity.md](tables/table_2_stochastic_sensitivity.md) | Flow and speed sensitivity to $p \in [0, 1]$ across Light, Moderate, and Heavy regimes. |
| [table_3_heterogeneous_impact.md](tables/table_3_heterogeneous_impact.md) | Flow, speed, and per-class speeds across 0%–100% slow vehicles at 4 exact densities. |
| [table_4_deterministic_verification.md](tables/table_4_deterministic_verification.md) | Exact deterministic verification ($p = 0$, clustered jam init) for $v_{\max} \in \{1, 3, 5\}$. |
| [table_5_dilute_approximation.md](tables/table_5_dilute_approximation.md) | Comparison of simulated flow vs. dilute Eq. (7) $\rho(v_{\max}-p)$ below $\rho_c$. |
| [table_6_convergence_analysis.md](tables/table_6_convergence_analysis.md) | Warm-up convergence (random vs. clustered) and measurement-duration autocorrelation audit. |
| [table_7_finite_size_sensitivity.md](tables/table_7_finite_size_sensitivity.md) | Mean flow, SD, SEM, and 95% CI across $L \in \{50, 100, 200, 300, 500, 1000\}$. |

---

## 7. Publication Figures (`figures/` — 300 DPI PNG + Vector PDF)

| PNG (300 DPI) | Vector PDF | Figure Description |
| :--- | :--- | :--- |
| [fig_01_fundamental_diagram.png](figures/fig_01_fundamental_diagram.png) | [fig_01_fundamental_diagram.pdf](figures/fig_01_fundamental_diagram.pdf) | Experiment A: Flow–Density & Speed–Density diagrams ($p = 0.0 \dots 0.4$, 95% CIs). |
| [fig_02_stochastic_sensitivity.png](figures/fig_02_stochastic_sensitivity.png) | [fig_02_stochastic_sensitivity.pdf](figures/fig_02_stochastic_sensitivity.pdf) | Experiment B: Flow & Speed vs. braking probability $p$ across 3 traffic regimes. |
| [fig_03_heterogeneous_traffic.png](figures/fig_03_heterogeneous_traffic.png) | [fig_03_heterogeneous_traffic.pdf](figures/fig_03_heterogeneous_traffic.pdf) | Experiment C: Flow & Speed vs. slow-vehicle share across 4 densities. |
| [fig_04_mathematical_verification.png](figures/fig_04_mathematical_verification.png) | [fig_04_mathematical_verification.pdf](figures/fig_04_mathematical_verification.pdf) | Experiment D: Exact Eq. (6) verification ($v_{\max}=1,3,5$) & Dilute Eq. (7) upper-bound comparison. |
| [fig_05_numerical_convergence.png](figures/fig_05_numerical_convergence.png) | [fig_05_numerical_convergence.pdf](figures/fig_05_numerical_convergence.pdf) | Experiment E: Warm-up convergence & single-run autocorrelation bias vs. ensemble CI. |
| [fig_06_finite_size_sensitivity.png](figures/fig_06_finite_size_sensitivity.png) | [fig_06_finite_size_sensitivity.pdf](figures/fig_06_finite_size_sensitivity.pdf) | Experiment F: Finite-size flow stability & across-run SD scaling ($L = 50 \dots 1000$). |
| [fig_07_spacetime_regimes.png](figures/fig_07_spacetime_regimes.png) | [fig_07_spacetime_regimes.pdf](figures/fig_07_spacetime_regimes.pdf) | Representative Space–Time Diagrams: Free Flow, Spontaneous Stop-and-Go Waves, Slow Bottleneck. |
