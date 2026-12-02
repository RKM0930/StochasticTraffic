# A Stochastic Model of Traffic Flow: A Nagel–Schreckenberg Cellular Automaton Study

An offline scientific traffic simulation and research presentation application built for an undergraduate Computational Science final project.

The system implements the single-lane circular **Nagel–Schreckenberg cellular automaton** with simultaneous vehicle updates, a two-class heterogeneous vehicle-speed extension (fast and slow vehicles without overtaking), reproducible NumPy random streams (`PCG64`), an intuitive two-page browser interface, precomputed multi-run research evidence, and an automated Pytest verification suite.

> **Model Scope & Course Context:** The single-lane Nagel–Schreckenberg cellular automaton (with a two-class heterogeneous vehicle-speed extension) is implemented as the project's stochastic traffic flow model following consultation with the course professor regarding project scope and model selection (associated with the Stochastic Model of Traffic topic in Gordon & Guilfoos, 2017, Chapter 14). Direct text from the textbook chapter is not archived in this repository.

> **Computational Verification vs. Empirical Validation:** Automated tests and the verification checks confirm mathematical and computational correctness of the implementation against model invariants and the exact deterministic flow formula. No real-world highway traffic dataset is included; therefore, **no claim of empirical real-world validation is made**.

---

## Interface Preview

| Light Mode (Simulation) | Dark Mode (Simulation) |
| :---: | :---: |
| ![Simulation Page in Light Mode](docs/screenshots/app_simulation_light.png) | ![Simulation Page in Dark Mode](docs/screenshots/app_simulation_dark.png) |

---

## What the Project Does

A small set of four discrete driving rules on a circular single-lane road ($7.5\text{ m}$ per cell, $1\text{ s}$ per time step) reproduces key emergent traffic phenomena:

1. **Acceleration:** Each vehicle increases speed by 1 cell/step up to its individual speed limit ($v_{\max,\text{fast}} = 5$ cells/step = $135\text{ km/h}$; $v_{\max,\text{slow}} = 3$ cells/step = $81\text{ km/h}$ in the main study).
2. **Gap braking:** Each vehicle limits its speed to the number of empty cells ahead, preventing collisions and overtaking.
3. **Random braking:** With probability $p$, each vehicle randomly slows down by 1 cell/step (not below 0).
4. **Simultaneous movement:** All vehicles advance together around the periodic ring.

All simulation mathematics execute strictly in the Python `traffic_sim` package (the single source of truth). The browser interface runs 100% offline with zero external CDNs or network dependencies.

---

## Installation

### Prerequisites
- Python **3.10 or newer** (tested on macOS ARM64 and Linux).

### Option A — Reproducible Installation (Exact Tested Versions)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-lock.txt
```

### Option B — Compatible Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Starting the Application

```bash
source .venv/bin/activate
python app.py
```

Open **http://127.0.0.1:5000** in a modern browser.

If port `5000` is already in use (for example, by macOS AirPlay Receiver), specify another local port:

```bash
python app.py --host 127.0.0.1 --port 5050
```

Press `Ctrl+C` in the terminal to stop the server.

---

## Using the Application

The browser interface contains **two primary pages** plus an unobtrusive **About Model** dialog (`i` icon) and a subtle **Light / Dark theme toggle** (sun/moon icon) in the top-right header.

### 1. Simulation Page (Default)
- **Circular Road Visualization:** Shows the actual Python simulation state on the periodic ring (`Cell 0` seam at top, clockwise travel direction). Rounded capsules represent fast vehicles; bordered `S` squares represent slow vehicles; colors indicate instantaneous speed (`Stopped`, `Slow`, `Medium`, `Fast`).
- **Live Traffic Measurements:** Displays four measurements directly beneath the road:
  - **Number of Vehicles** (with realized density $\rho$ and fast/slow breakdown when mixed)
  - **Average Speed** (`km/h`)
  - **Traffic Flow** (`veh/h`)
  - **Stopped Vehicles** (`%`)
  - Both instantaneous (current step) values and cumulative session averages are displayed clearly; undefined metrics (such as flow at Step 0 or average speed on an empty road) display `N/A`.
- **Essential Controls:**
  - **Start / Pause**, **Single Step**, and **Reset**
  - **3 Scenario Presets:** *Light Traffic*, *Heavy Traffic*, and *Slow Vehicle Bottleneck*
  - **3 Model Parameters:** *Traffic Density* ($\rho$), *Random Braking Probability* ($p$), and *Slow Vehicle Proportion* ($\alpha$)
  - Changing a parameter while a simulation has already stepped displays an explicit **Apply & Reset** prompt so active measurements are never mixed across configurations.
- **Collapsed Advanced Settings:** Optionally adjust *Road length*, *Fast max speed*, *Slow max speed*, and *Random seed*.
- **Collapsed Space–Time Diagram:** Expand below the main simulation stage to observe vehicle trajectories moving left-to-right and backward-moving congestion waves over time (colorable by speed or vehicle class).

### 2. Research Results Page
Loads the precomputed experimental evidence directly from `research/data/aggregated/` and organizes the study into three research areas:
1. **Traffic Density and Random Braking (Experiments A & B):** Flow–density and speed–density curves ($p = 0.0\text{–}0.4$) alongside braking sensitivity across light, moderate, and heavy traffic.
2. **Effects of Slow Vehicles (Experiment C):** Controlled replacement of fast vehicles with slow vehicles at fixed total vehicle count $N$ across four densities.
3. **Mathematical Correctness and Reliability (Experiments D, E, & F):** Exact deterministic verification ($p = 0$), warm-up convergence, independent-run uncertainty vs. correlated single-run bias, road-length justification ($L = 300$), and a one-click **Run Live Verification** check computed live in the current session.

---

## Summary of Research Results

All baseline research experiments use $L = 300$ cells ($2.25\text{ km}$), $v_{\max,\text{fast}} = 5$, $v_{\max,\text{slow}} = 3$, and $R = 30$ independent seeded runs per stochastic condition (95% Student-$t$ confidence intervals):

- **Density and Capacity (Experiment A):** Deterministic flow ($p = 0$) peaks exactly at $J_{\max} = 0.8333\text{ veh/step}$ ($3{,}000\text{ veh/h}$) at critical density $\rho_c = 1/6 \approx 0.167$. Adding random braking cuts peak flow sharply ($-32.4\%$ at $p = 0.2$; $-49.4\%$ at $p = 0.4$) and shifts breakdown to lower densities.
- **Regime-Dependent Braking Sensitivity (Experiment B):** Moderate traffic ($\rho = 0.20$) loses $45.4\%$ of its flow as $p$ increases from $0$ to $0.30$ and drops below light-traffic flow near $p \approx 0.40$; light traffic ($\rho = 0.08$) stays resilient until high braking; heavy traffic ($\rho = 0.50$) is already limited by tight vehicle gaps.
- **Moving Bottlenecks from Slow Vehicles (Experiment C):** Because overtaking is prohibited on a single lane, replacing just $10\%$ of fast vehicles with slow vehicles (holding total count $N$ constant) cuts light-traffic flow by $-42.3\%$ ($\rho = 0.067, N = 20$), capturing nearly the full drop to $100\%$ slow. In heavy traffic ($\rho = 0.40, N = 120$), spacing already keeps average speed below $1\text{ cell/step}$, so flow changes by only $-0.3\%$.
- **Verification and Reliability (Experiments D, E, & F):** All $58 / 58$ deterministic test cases match exact $J(\rho) = \min(\rho v_{\max}, 1 - \rho)$ to float64 machine precision ($\le 2.22 \times 10^{-16}$). Warm-up of $600$ steps ($2L$) eliminates clustered-start transient bias; $R = 30$ independent runs avoid the $5.2\times$ uncertainty underestimation caused by temporal autocorrelation ($r_1 \approx 0.88$); and $L = 300$ agrees with $L = 1{,}000$ within $0.19\%$ while keeping all study densities and slow shares exact integer vehicle counts.

---

## Reproducing Experiments and Figures

### Regenerate All Six Experiments (Raw Data, Aggregated Summaries, Tables, v1.0.0 Figures)

```bash
source .venv/bin/activate
python research/run_all_experiments.py
```

### Regenerate Revised Publication Figures (`research/figures/paper_v2/`)

```bash
source .venv/bin/activate
python research/generate_paper_figures.py
```

### Optional Command-Line Simulation Runner

```bash
python -m traffic_sim.cli \
  --road-length 80 --density 0.20 --max-speed 5 --slowdown-prob 0.25 \
  --warmup-steps 100 --steps 200 --seed 42 --show-space-time 10
```

---

## Running Automated Tests

```bash
pytest
```

Or without activating the virtual environment:

```bash
.venv/bin/pytest -v
```

The test suite verifies Nagel–Schreckenberg update rules, conservation invariants, collision prevention, heterogeneous class behavior, exact deterministic theory, serialization safety, web API endpoints, UI simplification & theme safeguards, publication figure integrity, and targeted reproduction against the authoritative v1.0.0 datasets.

---

## Scientific Assumptions and Limitations

1. **No empirical real-world validation:** Computational verification confirms accuracy relative to model equations, not calibration against real highway detector data.
2. **Single-lane geometry without overtaking:** Passing is forbidden, so slow vehicles create strict moving bottlenecks and larger capacity drops than on multi-lane highways.
3. **Uniform cell footprint and braking probability:** Both vehicle classes occupy one $7.5\text{ m}$ cell and share the same random braking probability $p$.
4. **Coarse space–time discretization:** $7.5\text{ m}$ cells and $1\text{ s}$ steps approximate continuous acceleration, reaction times, and braking coarsely; the closed ring omits ramps, intersections, and road grade.
5. **Textbook reference scope:** Model selection was refined in consultation with the course professor; because the text of Gordon & Guilfoos (2017), Chapter 14 is not archived in this repository, exact equation-by-equation comparison against the textbook text is outside the repository artifacts.

---

## Supporting Research Documentation

Detailed technical and research documentation is kept separately from this introductory guide:

- [research/INDEX.md](research/INDEX.md) — Catalog of all raw/aggregated datasets, tables, and figures.
- [research/METHODOLOGY.md](research/METHODOLOGY.md) — Experimental design, seed hierarchy, and statistical estimators.
- [research/FINDINGS.md](research/FINDINGS.md) — Full numerical findings for Experiments A–C and space–time regimes.
- [research/VERIFICATION_AND_CONVERGENCE.md](research/VERIFICATION_AND_CONVERGENCE.md) — Detailed report for Experiments D, E, and F.
- [research/LIMITATIONS.md](research/LIMITATIONS.md) — Complete scientific, modeling, and statistical limitations.
- [docs/mathematical_audit.md](docs/mathematical_audit.md) — Mathematical specification, units, and hardening audit.
- [docs/paper_revision_handoff.md](docs/paper_revision_handoff.md) — Handoff guide for updating the ACM research paper.
