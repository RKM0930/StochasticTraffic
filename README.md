# A Stochastic Model of Traffic Flow: A Nagel–Schreckenberg Cellular Automaton Study

Offline scientific simulation engine (Phases 1–2), interactive browser-based scientific laboratory (Phase 3 / 3.1), and reproducible scientific experiment suite & research evidence package (Phase 4) for the Computational Science final project.

The application implements the single-lane circular **Nagel–Schreckenberg cellular automaton** with simultaneous (parallel) vehicle updates, a two-class heterogeneous vehicle-speed extension, reproducible NumPy random streams (`PCG64`), strict RFC 8259 JSON serialization, exportable Matplotlib figures, and an automated Pytest verification suite.

> **Provisional Model Notice:** The Nagel–Schreckenberg cellular automaton is implemented provisionally as the team's selected traffic model while exact alignment with Gordon & Guilfoos (2017), Chapter 14 (*Introduction to Modeling and Simulation with MATLAB and Python*) remains academically unresolved. No claim of instructor approval is made.

> **Computational Verification vs. Empirical Validation:** Automated tests and the Model Verification module confirm mathematical and computational correctness of the implementation (invariants, boundary behavior, and exact deterministic steady-state Equation (6)). No real-world highway traffic dataset is included; therefore, **no claim of empirical real-world validation is made**.

---

## Project Structure

```text
StochasticTraffic/
├── .gitignore
├── README.md
├── app.py                                    # Single-command offline web app entry point
├── pyproject.toml
├── requirements.txt                          # Compatible dependency bounds (Python 3.10+)
├── requirements-lock.txt                     # Exact pinned versions verified in testing
├── docs/
│   └── mathematical_audit.md                 # Full mathematical audit, equations, & hardening notes
├── traffic_sim/                              # Mathematical simulation engine (SINGLE SOURCE OF TRUTH)
│   ├── __init__.py
│   ├── config.py                             # Validated SimulationConfig & two-class parameters
│   ├── metrics.py                            # Metrics, analytical references & domain guards
│   ├── model.py                              # Vectorized parallel Nagel-Schreckenberg engine
│   ├── serialization.py                      # Strict JSON sanitizer (NaN -> null, allow_nan=False)
│   └── cli.py                                # Offline CLI runner & sweeps
├── web/                                      # Offline Flask + HTML Canvas + Matplotlib UI layer
│   ├── __init__.py
│   ├── app.py                                # Flask application factory & HTTP API endpoints
│   ├── presets.py                            # 7 verified reproducible classroom presets
│   ├── session.py                            # Thread-safe live session, revision guards, ring buffers
│   ├── experiments.py                        # Background Experiments A/B/C, Verification, CSV/JSON export
│   ├── plotting.py                           # Headless Matplotlib (Agg) PNG figure generator
│   ├── templates/
│   │   └── index.html                        # Offline HTML5 laboratory interface
│   └── static/
│       ├── css/styles.css                    # Print-grade scientific laboratory stylesheet
│       └── js/
│           ├── api.js                        # Thin HTTP client (zero simulation math)
│           ├── canvas_renderer.js            # HiDPI circular road, space-time, & bounded live charts
│           ├── experiments.js                # Experiment Lab & Model Verification UI controller
│           └── app.js                        # Live Simulation controls & sequential step loop
├── research/                                 # Phase 4 reproducible experiments & paper artifacts
│   ├── INDEX.md                              # Master index of figures, tables, data & reports
│   ├── METHODOLOGY.md                        # Experimental design, seeds & statistical definitions
│   ├── FINDINGS.md                           # Numerical results & scientific findings (Exps A-F)
│   ├── VERIFICATION_AND_CONVERGENCE.md       # Eq. (6)/(7) verification, warm-up, autocorrelation, size
│   ├── LIMITATIONS.md                        # Explicit scientific & model limitations
│   ├── run_all_experiments.py                # Single-command reproducible runner (Exps A-F)
│   ├── plot_figures.py                       # Publication figure generator (300 DPI PNG + vector PDF)
│   ├── stats_utils.py                        # Exact Student-t CIs, SEM & lag-1 autocorrelation
│   ├── config/experiment_manifest.json       # Run provenance, versions, seeds & parameter registry
│   ├── data/                                 # Raw per-replicate & aggregated CSV/JSON datasets
│   ├── tables/                               # Publication Markdown summary tables (Tables 1-7)
│   └── figures/                              # Publication figures (Figs 1-7 in PNG & vector PDF)
└── tests/
    ├── test_deterministic_theory.py          # Phase 1: exact Eq. (6), critical density, warm-up
    ├── test_edge_cases.py                    # Phase 1: empty road, gridlock, single car, validation
    ├── test_reproducibility.py               # Phase 1: seed reproducibility, RNG isolation
    ├── test_rules_and_invariants.py          # Phase 1: Rules (1)-(4), collisions, conservation
    ├── test_heterogeneous_model.py           # Phase 2: two-class limits, platooning, snapshots
    ├── test_hardening_and_serialization.py   # Phase 2: Eq. (7) guards, strict ints, NaN -> null
    ├── test_web_api.py                       # Phase 3: Flask API, presets, revision 409, 64-bit seeds
    ├── test_web_experiments.py               # Phase 3: Experiments A/B/C, verification, CSV/JSON/PNG
    └── test_research_pipeline.py             # Phase 4: stats helpers, UI hooks & research artifacts
```

---

## Architecture

- **Single Source of Truth (`traffic_sim/`):** All vehicle updates, gap calculations, random slowdowns, performance metrics, and analytical reference checks execute strictly inside the Python `traffic_sim` package. JavaScript never duplicates simulation physics.
- **Race-Free Live Session (`web/session.py`):** Protected by a `threading.RLock`, every `init` or `reset` increments a monotonic `revision` token. Step requests carrying an outdated revision are rejected with HTTP `409 Conflict`, and the browser uses sequential non-overlapping `fetch` ticks with `AbortController` so stale responses cannot overwrite a reset simulation.
- **Bounded Memory:** Live historical graphs retain at most `500` recent steps (`collections.deque(maxlen=500)`) and the space–time diagram retains at most `150` rows. Stored background experiment jobs are capped at `8`.
- **Precision-Safe Seeds:** Random seeds exceeding JavaScript's `Number.MAX_SAFE_INTEGER` ($2^{53} - 1$) and all 64-bit ensemble `run_seeds` are transferred as exact decimal strings.
- **100% Offline Operation:** All CSS, JavaScript, Canvas rendering, and headless Matplotlib (`Agg`) PNG generation run locally with zero external CDNs, fonts, or network APIs.

---

## Installation (macOS ARM64 & Linux)

### Prerequisites
- Python **3.10 or newer** (tested on Python `3.12.16`, macOS ARM64)

### Option A — Reproducible Installation (Exact Tested Versions)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-lock.txt
```

### Option B — Compatible Installation (Python 3.10+ on macOS / Linux)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Verified Package Versions (`requirements-lock.txt`):**
`numpy==2.5.5`, `flask==3.1.3`, `matplotlib==3.11.2`, `pytest==9.2.0` (plus their transitive dependencies pinned in [requirements-lock.txt](requirements-lock.txt)).

---

## Starting the Offline Web Laboratory

### macOS & Linux

```bash
source .venv/bin/activate
python app.py
```

Then open **http://127.0.0.1:5000** in any modern browser.

To run on a custom local port (for example, if macOS AirPlay Receiver uses port `5000`):

```bash
python app.py --host 127.0.0.1 --port 5050
```

Press `Ctrl+C` in the terminal to stop the server.

---

## User Guide

The browser interface is organized around **two primary pages** plus an optional **About Model** dialog so first-time users can operate the simulation immediately while keeping every scientific tool accessible:

### 1. Simulation Page
- **Dominant Circular Road:** Displays vehicles moving around the periodic ring (`Loop start (0)` marked at top) with plain-English speed colors (`Stopped`, `Slow`, `Medium`, `Fast`) and distinct vehicle shapes (rounded capsules for fast cars; dark-bordered `"S"` blocks for slow vehicles). Hover over any vehicle to inspect its speed, class, and headway gap.
- **Essential Controls:** Simple **Start / Pause** and **Reset** controls, **3 one-click presets** (*Light Traffic*, *Heavy Traffic*, *Slow Vehicle Bottleneck*), and **3 primary sliders** (*Traffic density*, *Random braking*, *Slow vehicles*).
- **4 Essential Live Measurements:** Displays *Vehicles*, *Average Speed* (`km/h`), *Traffic Flow* (`veh/h`), and *Stopped* (`%`), showing `N/A` whenever a metric is mathematically undefined.
- **Collapsed Advanced Settings:** Keeps technical parameters (road length, fast/slow maximum speeds, random seed, initial layout, initial speeds, additional scenarios, single-step control, and display-only animation speed) out of the default view without removing any capability.
- **Expandable Secondary Views:** Open **Space–Time Diagram** (toggleable *Color by Speed* / *Color by Type*) or **Historical Graphs & Detailed Metrics** (rolling 500-step graphs, lattice-unit instantaneous vs. session averages, and guarded analytical reference) whenever needed.

### 2. Analysis Page
Provides simple one-click access to three scientific analyses using sensible defaults (computed live by the Python engine in a background worker with progress tracking, cancellation, and laptop safety limits):
- **Density vs. Traffic Flow:** Fundamental diagram & speed–density sweeps across multiple random-braking levels with $\pm 1\text{ SEM}$ error bars.
- **Slow Vehicles vs. Traffic Flow:** Controlled 0%–100% slow-vehicle proportion sweep showing moving-bottleneck effects.
- **Mathematical Verification:** Compares deterministic ($p = 0$) steady-state simulations against exact $J(\rho) = \min(\rho v_{\max}, 1 - \rho)$ and reports critical density, max numerical error, `VERIFIED PASS` status, and a residual plot.
- **Plain-English Interpretation & Collapsed Details:** Each completed analysis displays a concise, data-derived plain-English summary above the charts while keeping the full numerical data table collapsed under **Detailed Numerical Table** by default.
- **Collapsed Advanced Settings & Exports:** Customize warm-up duration, measurement steps, repetitions $R$, base seed, sweep grids, or run a custom **Parameter Sensitivity** sweep (`max_speed`, `slowdown_prob`, `road_length`). Every completed run supports one-click **Export PNG**, **Export CSV**, and **Export JSON**.

### 3. About Model Dialog
Click **About Model** in the top bar for a concise explanation of the conceptual model, four simultaneous update rules, periodic boundaries, stop-and-go waves, units, limitations, and provisional Nagel–Schreckenberg status.

---

## Running Simulations via CLI (Optional)

Single stochastic run with ASCII space-time snapshot:

```bash
python -m traffic_sim.cli \
  --road-length 60 --density 0.25 --max-speed 5 --slowdown-prob 0.3 \
  --warmup-steps 100 --steps 200 --seed 42 --show-space-time 10
```

Preliminary controlled slow-vehicle sweep (0%, 10%, 25%, 50%, 75%, 100%):

```bash
python -m traffic_sim.cli \
  --compare-slow-fractions --road-length 400 --density 0.15 \
  --max-speed 5 --slow-max-speed 3 --slowdown-prob 0.30 \
  --warmup-steps 1000 --steps 1000 --runs 30 --seed 2026
```

---

## Reproducing Phase 4 Scientific Experiments

All six research experiments (Fundamental Diagram, Stochastic Sensitivity, Heterogeneous Traffic, Mathematical Verification, Numerical Convergence, and Finite-Size Sensitivity), raw & aggregated CSV/JSON datasets, Markdown tables, and 300 DPI PNG + vector PDF figures can be regenerated offline with a single command:

```bash
source .venv/bin/activate
python research/run_all_experiments.py
```

See [research/INDEX.md](research/INDEX.md) for the complete inventory of generated artifacts, methodology, findings, verification results, and limitations.

---

## Running Automated Tests

```bash
pytest
```

Or without activating the virtual environment:

```bash
.venv/bin/pytest -v
```

`pyproject.toml` configures `pythonpath = ["."]` so `pytest` discovers both `traffic_sim` and `web` directly.

---

## Troubleshooting

- **Port 5000 already in use (common on macOS due to AirPlay Receiver):** Start the app on another local port with `python app.py --port 5050` and open `http://127.0.0.1:5050`.
- **Matplotlib cache warning in restricted directories:** Set a writable cache directory via `MPLCONFIGDIR=/tmp/matplotlib python app.py`.
- **Experiment rejected with HTTP 400 ("workload exceeds safety limit"):** Reduce the number of grid points, repetitions $R$, warm-up steps, or measurement steps so `conditions × runs × (warmup + steps) <= 2,500,000`.
- **Experiment rejected with HTTP 409 ("Another experiment is already running"):** Wait for the active experiment to finish or click **Cancel** before launching a new run.

---

## Model Limitations

1. **Textbook alignment unresolved:** The Nagel–Schreckenberg model remains provisional pending direct verification against Gordon & Guilfoos (2017), Chapter 14.
2. **Idealized single lane without overtaking:** Passing is forbidden; slow vehicles act as strict moving bottlenecks, producing stronger flow reductions than on multi-lane highways.
3. **Uniform vehicle length & slowdown noise:** Fast and slow classes share identical cell length ($7.5\text{ m}$) and randomization probability $p$.
4. **Discrete space and time:** $7.5\text{ m}$ cells and $1\text{ s}$ steps approximate continuous vehicle acceleration and human reaction time coarsely.
5. **No empirical real-world validation:** Mathematical verification confirms code accuracy against model equations and invariants, not calibration against real highway detector data.

See [docs/mathematical_audit.md](docs/mathematical_audit.md) for the complete mathematical audit and implementation notes.
