# Paper-Revision Handoff Report

**Project:** *A Stochastic Model of Traffic Flow: A Nagel–Schreckenberg Cellular Automaton Study*  
**Revision Branch:** `refactor/simplified-scientific-demo`  
**Preserved Baseline Release:** `v1.0.0` (commit `c04152d`, untouched)

This report documents every software, visualization, and figure change made during the final simplification pass so the existing ACM Google Docs manuscript can be updated accurately without altering its title, authors, eight mandatory sections, ACM formatting, legitimate numerical results, or scientific limitations.

---

## 1. Scientific Integrity Confirmations

| Component | Status | Verification Evidence |
| :--- | :--- | :--- |
| **Mathematical Engine (`traffic_sim/`)** | **UNCHANGED** (0 lines modified) | All 4 Nagel–Schreckenberg rules, two-class heterogeneous extension, periodic ring, gap calculation, metrics, and PCG64 RNG remain identical to `v1.0.0`. |
| **Experimental Configurations (`research/config/experiment_manifest.json`, `research/run_all_experiments.py`)** | **UNCHANGED** | Master seed `20260401`, baseline $L = 300$, $v_{\max,\text{fast}} = 5$, $v_{\max,\text{slow}} = 3$, $R = 30$, and all six experiment designs remain identical to `v1.0.0`. |
| **Authoritative Experimental Findings (`research/data/raw/*`, `research/data/aggregated/*`, `research/tables/*`)** | **UNCHANGED** | Targeted replay tests (`tests/test_simplified_ui_and_paper_v2.py`) re-executed seeded runs from Experiments A–F and all 3 space–time regimes and confirmed exact agreement (`abs_tol = 1e-12`). |
| **Original `v1.0.0` Figures (`research/figures/fig_01..fig_07.*`)** | **PRESERVED** | Stored intact in `research/figures/`; revised paper figures are versioned separately in `research/figures/paper_v2/`. |

---

## 2. Exact Application Changes

### Features Retained & Refined in the Primary Browser Interface
- **Two-page structure:** `Simulation` (default) and `Research Results` (replacing the former `Analysis` sweep laboratory), plus a small **About Model** modal accessible via a subtle top-right `(i)` icon.
- **Simulation Page:**
  - Dominant HiDPI **circular road visualization** driven strictly by the Python backend, with clear empty-cell contrast, upright `"S"` slow-vehicle badges, stopped-vehicle emphasis, clockwise travel direction indicator, and `Cell 0 (loop seam)` marker.
  - **Four essential live measurements** (`Number of Vehicles`, `Average Speed` in `km/h`, `Traffic Flow` in `veh/h`, `Stopped Vehicles` in `%`), explicitly distinguishing current-step (instantaneous) values from cumulative session averages and displaying `N/A` for undefined quantities (e.g., flow at Step 0 or average speed on an empty road).
  - **Essential transport controls:** `Start / Pause / Resume`, `Single Step` (promoted from Advanced Settings to the primary bar), and `Reset`.
  - **Three directly accessible presets:** *Light Traffic*, *Heavy Traffic*, and *Slow Vehicle Bottleneck*.
  - **Three primary sliders** with numerical values and plain-English descriptions: *Traffic Density*, *Random Braking Probability*, and *Slow Vehicle Proportion*.
  - **Explicit reinitialization guard:** Adjusting a slider while `step > 0` displays an explicit `Apply & Reset` / `Cancel` banner instead of silently mutating or resetting an active run.
  - **Small collapsed Advanced Settings:** Retains only `Road length`, `Fast max speed`, `Slow max speed`, and `Random seed` with full validation.
  - **Collapsed Space–Time Diagram:** Positioned below the main simulation stage with concise interpretation text, labeled axes (`Road Position` and `Time`), dynamic legend, and `Color by Speed` (default) / `Color by Class` toggle.
- **Research Results Page:**
  - Loads precomputed authoritative data from `GET /api/research/results` (`research/data/aggregated/*.json` and `research/config/experiment_manifest.json`) rather than hardcoding numbers or requiring lengthy live sweeps.
  - Organized into **three research areas**:
    1. *Traffic Density and Random Braking* (Experiments A & B)
    2. *Effects of Slow Vehicles* (Experiment C, emphasizing fixed total vehicle count $N$)
    3. *Mathematical Correctness and Reliability* (Experiments D, E, and F)
  - Retains a single-click **Run Live Verification** button (`L = 120, v_max = 5, p = 0`) that clearly distinguishes `Current Session` live verification results from `Study Dataset (Precomputed)` findings and reports `VERIFIED PASS` only when every deterministic case passes within `1.0e-10`.
- **Subtle Light / Dark Mode Toggle:** Unobtrusive sun/moon icon in the top-right header respecting OS `prefers-color-scheme` on first visit, persisting to `localStorage` safely (with fallback when storage is unavailable), preventing theme flash on load, respecting `prefers-reduced-motion`, and redrawing all Canvas visualizations cleanly without altering simulation state.

### Features Removed from the Primary Browser Interface
- Live rolling historical line graphs (`Average Speed`, `Traffic Flow`, `Stopped Vehicles` sparklines) and the secondary `Detailed Metrics` panel.
- Hover-based vehicle inspection readout on the circular road.
- Display animation playback speed slider (fixed to a clean 6 steps/s classroom cadence).
- Additional scenario presets dropdown (`Moderate Traffic`, `Deterministic`, `Stop-and-Go Waves`, `Complete Gridlock`).
- `Initial layout` and `Initial speeds` selectors in the browser UI.
- Custom live sweep configuration UI (custom parameter sensitivity mode, user-configurable repetition counts, warm-up steps, measurement durations, sweep grids).
- Browser `Export CSV`, `Export JSON`, and `Export PNG` buttons.
- Unused frontend script `web/static/js/experiments.js`.

### Features Retained Internally (Backend, CLI, Research Scripts, Tests)
- All 7 reproducible presets in `web/presets.py` and `/api/presets`.
- `initial_layout` and `initial_speed_mode` support in `traffic_sim`, CLI, `web/session.py`, and `/api/sim/init`.
- Bounded step history (`deque(maxlen=500)`) and session averages in `web/session.py`.
- Background sweep engine, verification engine, CSV/JSON/PNG exporters (`web/experiments.py`, `web/plotting.py`, `/api/experiments/*`, `/api/verification/run`) for automated regression testing and internal reproducibility.
- Full CLI (`traffic_sim/cli.py`) and complete Phase 4 reproduction pipeline (`research/run_all_experiments.py`, `research/plot_figures.py`).

---

## 3. Authoritative Revised Figures (`research/figures/paper_v2/`)

All six figures intended for the ACM manuscript are stored in `research/figures/paper_v2/` (with vector PDF + 300 DPI PNG for plots/diagrams and 2× HiDPI `2560×1600` PNG for the application screenshot).

| Paper Figure | Authoritative File Paths | Underlying Source / Provenance | Key Refinements vs. `v1.0.0` |
| :--- | :--- | :--- | :--- |
| **Figure 1** — Conceptual Model | `research/figures/paper_v2/fig_01_conceptual_model.pdf`<br>`research/figures/paper_v2/fig_01_conceptual_model.png` | Generated by `research/generate_paper_figures.py` | **Newly created** clean flowchart (Inputs $\to$ 4-rule simultaneous step + state feedback loop $\to$ Outputs); resolves missing Figure 1 in the draft paper. |
| **Figure 2** — Application Screenshot | `research/figures/paper_v2/fig_02_application_screenshot.png`<br>*(Light copy: `docs/screenshots/app_simulation_light.png`; Dark docs copy: `docs/screenshots/app_simulation_dark.png`)* | Live simplified web app at `1280×800` CSS (`2560×1600` 2× HiDPI), Light theme; preset `slow_bottleneck` ($L=80$, $\rho=0.15$, $N=12$, $10$ fast $v_{\max}=5$, $2$ slow $v_{\max}=2$, $p=0.15$, `uniform`/`max`, `seed=606`), captured at **Step 40**. | Replaces older screenshot with the simplified, uncluttered two-page classroom simulator showing live queue formation behind 2 slow vehicles (`45.0 km/h`, `900 veh/h`, `8.3% stopped`; session averages `57.2 km/h`, `1,144 veh/h`, `8.8%`). |
| **Figure 3** — Traffic Density vs. Flow & Speed | `research/figures/paper_v2/fig_03_density_flow_speed.pdf`<br>`research/figures/paper_v2/fig_03_density_flow_speed.png` | `research/data/aggregated/exp_a_fundamental_diagram_summary.json` (Experiment A, unchanged data) | **Corrected outdated equation label**: reference line now reads **`Exact flow, p = 0`** / **`Exact speed, p = 0`** instead of `Exact Eq. (6)` (the deterministic flow equation is Equation (7) in the current paper). Improved ACM font sizing, $\rho_c = 1/6$ annotation, and marker contrast. |
| **Figure 4** — Random Braking Sensitivity | `research/figures/paper_v2/fig_04_random_braking.pdf`<br>`research/figures/paper_v2/fig_04_random_braking.png` | `research/data/aggregated/exp_b_stochastic_sensitivity_summary.json` (Experiment B, unchanged data) | Clearer comparison of Light ($\rho=0.08$), Moderate ($\rho=0.20$), and Heavy ($\rho=0.50$) regimes; clean non-overlapping callouts for the crossover near $p \approx 0.40$ and zero motion at $p = 1$ from $v_0 = 0$. |
| **Figure 5** — Effects of Slow Vehicles | `research/figures/paper_v2/fig_05_slow_vehicles.pdf`<br>`research/figures/paper_v2/fig_05_slow_vehicles.png` | `research/data/aggregated/exp_c_heterogeneous_traffic_summary.json` (Experiment C, unchanged data) | Explicit fixed-$N$ x-axis labeling (`Slow-Vehicle Share (%) [fixed total vehicles N]`), cleaner density labels, and concise callout highlighting the $-42.3\%$ light-traffic drop at only $10\%$ slow vehicles. |
| **Figure 6** — Space–Time Diagrams | `research/figures/paper_v2/fig_06_spacetime_diagrams.pdf`<br>`research/figures/paper_v2/fig_06_spacetime_diagrams.png` | Exact replay of `spacetime_regimes` in `research/config/experiment_manifest.json` (`seeds 101, 505, 606`; verified to `1e-12`) | Explicit vehicle-motion ($\rightarrow$) and time ($\downarrow$) axis cues, clear callouts for backward-moving congestion waves in panel (b) and queues behind slow leaders in panel (c), higher contrast, and larger ACM-legible typography. |

*Note: Supporting methodological figures from `v1.0.0` (`fig_04_mathematical_verification`, `fig_05_numerical_convergence`, `fig_06_finite_size_sensitivity` in `research/figures/`) remain preserved intact if referenced in an appendix or supplementary section.*

---

## 4. Recommended Figure Captions for the ACM Paper

- **Figure 1:** *Conceptual flowchart of the single-lane heterogeneous Nagel–Schreckenberg cellular automaton model. Model inputs define road occupancy, random braking probability $p$, and slow-vehicle proportion $\alpha$. At each discrete time step ($t \to t+1$), all vehicles compute their headway gap $g_i$ and apply the four update rules simultaneously, with updated positions and speeds feeding back into the next step.*
- **Figure 2:** *Simplified offline web interface displaying the Slow Vehicle Bottleneck demonstration preset ($L = 80$ cells, $\rho = 0.15$, $N = 12$ vehicles with $2$ slow vehicles at $v_{\max} = 2$ and $10$ fast vehicles at $v_{\max} = 5$, $p = 0.15$, seed `606`, captured at Step 40 in light mode). Faster vehicles accumulate behind slow leaders (`S`) while live measurements display instantaneous step values alongside 40-step session averages.*
- **Figure 3:** *Experiment A: (a) mean traffic flow $J$ and (b) average speed $\bar{v}$ versus realized vehicle density $\rho = N/L$ for homogeneous traffic ($L = 300$, $v_{\max} = 5$) across random braking probabilities $p \in \{0.0, 0.1, 0.2, 0.3, 0.4\}$. Points show means across $R = 30$ independent replications ($T_{\text{warm}} = 600$, $T = 1{,}000$) with 95% Student-$t$ confidence intervals; the dashed reference curve shows the exact deterministic solution ($p = 0$, Equation (7)), peaking at $\rho_c = 1/6$.*
- **Figure 4:** *Experiment B: sensitivity of (a) mean traffic flow $J$ and (b) average speed $\bar{v}$ to random braking probability $p \in [0, 1]$ across Light ($\rho = 0.08$, $N = 24$), Moderate ($\rho = 0.20$, $N = 60$), and Heavy ($\rho = 0.50$, $N = 150$) traffic regimes ($L = 300$, $v_{\max} = 5$, $R = 30$ independent runs; error bars denote 95% Student-$t$ CIs). Moderate-density flow falls below light-density flow near $p \approx 0.40$, and all runs initialized from rest freeze at $p = 1$.*
- **Figure 5:** *Experiment C: effect of replacing fast vehicles ($v_{\max} = 5$) with slow vehicles ($v_{\max} = 3$) while holding total vehicle count $N$ fixed at four densities ($L = 300$, $p = 0.30$, $T_{\text{warm}} = 1{,}000$, $T = 1{,}000$, $R = 30$; error bars denote 95% Student-$t$ CIs). In light traffic ($\rho = 0.067$, $N = 20$), replacing just $10\%$ of vehicles reduces flow by $42.3\%$ because passing is forbidden, whereas heavy traffic ($\rho = 0.400$, $N = 120$) is virtually unaffected ($-0.3\%$) because limited spacing already restricts speed.*
- **Figure 6:** *Representative space–time diagrams ($L = 100$, $120$ measurement steps; vehicles move left to right, time progresses downward): (a) free-flowing traffic ($\rho = 0.08$, $p = 0.15$, seed `101`); (b) spontaneous stop-and-go congestion with backward-propagating jam waves ($\rho = 0.28$, $p = 0.35$, seed `505`); and (c) moving-bottleneck queues forming behind two slow vehicles ($v_{\max} = 2$, $\rho = 0.16$, $p = 0.15$, seed `606`).*

---

## 5. Required Corrections to Paper Text During Google Docs Revision

1. **Equation Number Alignment:** Ensure all text references to the deterministic exact flow equation match **Equation (7)** in the current manuscript. Figure 3 intentionally avoids hardcoding an equation number on the plot legend (`Exact flow, p = 0`) to prevent future numbering drift.
2. **Implementation / Interface Description:** Update any description of the web interface to reflect the simplified two-page design (`Simulation` and `Research Results`), three visible presets, three primary sliders with explicit reinitialization, four live measurements (instantaneous + session average), collapsed Space–Time Diagram, collapsed four-field Advanced Settings, subtle light/dark theme toggle, and single-click live verification. Remove mentions of browser-side hover inspection, historical live sparklines, animation FPS sliders, custom sensitivity sweep forms, or in-browser CSV/JSON/PNG export buttons.
3. **Methodology / Experiment C Clarity:** Explicitly note when discussing Experiment C that total vehicle count $N$ is held constant at each density so changes isolate *vehicle-speed heterogeneity* (replacing fast cars with slow cars) rather than density increases.
4. **Demo vs. Research Setting Distinction:** If describing Figure 2 alongside Experiment C, note clearly that the *Slow Vehicle Bottleneck* classroom demo uses $L = 80$ and $v_{\max,\text{slow}} = 2$ for quick visual legibility on a ring, whereas the formal Experiment C study uses the standard research configuration ($L = 300$, $v_{\max,\text{fast}} = 5$, $v_{\max,\text{slow}} = 3$).

---

## 6. Remaining Discrepancies & Scientific Limitations

1. **Course Context & Textbook Reference:** The Nagel–Schreckenberg cellular automaton (with two-class heterogeneous speeds) was retained for the final study following consultation with the course professor regarding project scope and model selection. Do **not** fabricate specific instructor approval quotes or claim an archived line-by-line match against Gordon & Guilfoos (2017), Chapter 14 (Section 14.3.7), whose full text is not stored in this repository.
2. **No Empirical Real-World Validation:** All verification checks (automated Pytest suite, Experiment D, and the live verification button) confirm *computational verification* against exact model equations—not *empirical validation* against real highway loop-detector or trajectory datasets.
3. **Internal Legacy Docstrings / Tables:** Earlier Phase 1–4 internal docstrings and Markdown tables in `research/tables/` and `docs/mathematical_audit.md` retain the earlier draft's `Eq. (6)` / `Eq. (7)` numbering from `v1.0.0`. Because `research/data/`, `research/tables/`, and `traffic_sim/` were intentionally kept untouched to preserve `v1.0.0` reproducibility, keep track of the current paper's Equation (7) numbering when citing deterministic flow in Google Docs.
4. **Idealized Model Boundaries:** Single lane with no overtaking, uniform $7.5\text{ m}$ cell size and shared $p$ across both vehicle classes, coarse $1\text{ s}$ discrete stepping, closed periodic ring without ramps/signals, and no velocity-dependent randomization (slow-to-start metastability).
