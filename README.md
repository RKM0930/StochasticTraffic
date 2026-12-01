# A Stochastic Model of Traffic Flow: A Nagel–Schreckenberg Cellular Automaton Study

Offline scientific simulation engine (Phases 1–2) and interactive browser-based scientific laboratory (Phase 3) for the Computational Science final project.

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
└── tests/
    ├── test_deterministic_theory.py          # Phase 1: exact Eq. (6), critical density, warm-up
    ├── test_edge_cases.py                    # Phase 1: empty road, gridlock, single car, validation
    ├── test_reproducibility.py               # Phase 1: seed reproducibility, RNG isolation
    ├── test_rules_and_invariants.py          # Phase 1: Rules (1)-(4), collisions, conservation
    ├── test_heterogeneous_model.py           # Phase 2: two-class limits, platooning, snapshots
    ├── test_hardening_and_serialization.py   # Phase 2: Eq. (7) guards, strict ints, NaN -> null
    ├── test_web_api.py                       # Phase 3: Flask API, presets, revision 409, 64-bit seeds
    └── test_web_experiments.py               # Phase 3: Experiments A/B/C, verification, CSV/JSON/PNG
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

### 1. Live Simulation Tab
- **Verified Demo Presets:** Click any of the 7 one-click classroom presets (*Light Traffic*, *Moderate Traffic*, *Heavy Congestion*, *Deterministic Traffic*, *Stochastic Stop-and-Go Waves*, *Slow Vehicle Bottleneck*, *Complete Gridlock*) to load a verified seeded scenario immediately.
- **Simulation Controls:** Use **Start / Resume**, **Pause**, **Step +1**, and **Reset**.
- **Animation Playback Speed vs. Modeled Speed:** The *Animation Playback Speed* slider (`1–20 steps/s`) adjusts only the browser display cadence and never alters modeled vehicle speeds or physics.
- **Model Parameters:** Edit road length $L$, target density $\rho$, fast/slow maximum speeds, slow proportion $\alpha$, slowdown probability $p$, initial layout, initial speeds, or random seed. Edits highlight an **Unapplied changes** badge until you click **Apply Parameters & Reinitialize**, safely pausing playback and resetting cleanly at $t = 0$.
- **Visualizations:**
  - **Circular Periodic Road:** Displays discrete cells around the periodic ring (`Cell 0 / L` seam marked at top), speed colors (`0` crimson, `1–2` amber, `3–4` cerulean, $\ge 5$ emerald), and distinct vehicle-class shapes (rounded capsule for fast vehicles; dark-bordered `"S"` block for slow vehicles). Hover over any vehicle to inspect its exact Python state.
  - **Space–Time Diagram:** Shows vehicle trajectories over the last 150 steps (toggleable *By Speed* or *By Class*), revealing backward-propagating phantom jam waves and slow-vehicle platoons.
- **Real-Time Measurements & Bounded Graphs:** Clearly separates conserved composition, instantaneous step-$t$ metrics, and cumulative session averages across steps $1 \dots t$, displaying `N/A` whenever a metric is mathematically undefined (e.g., mean speed or stopped % when $N = 0$, or instantaneous flow at $t = 0$).

### 2. Experiment Lab Tab
All experiments execute in a background Python worker thread with live progress feedback, cooperative cancellation, and resource limits sized for an 8 GB RAM laptop (`max 2,500,000` total simulation steps, `max 50` repetitions, `max L = 1000`):
- **Experiment A — Fundamental Diagram:** Varies density $\rho$ across up to 4 slowdown probabilities $p$, producing Flow–Density and Speed–Density Matplotlib PNG figures with $\pm 1\text{ SEM}$ error bars and full numerical tables.
- **Experiment B — Slow Vehicle Impact:** Sweeps slow-vehicle proportion from 0% to 100% under controlled density, speed limits, and $p$, plotting Slow Share vs. Mean Flow and Mean Speed.
- **Experiment C — Parameter Sensitivity:** One-at-a-time sweep of `max_speed`, `slowdown_prob`, or `road_length`.
- **Exports:** After completion, download publication-quality **PNG** plots, provenance-annotated **CSV** tables, or strict **JSON** files (`NaN` represented as `null`, 64-bit `run_seeds` as decimal strings).

### 3. Model Verification Tab
Runs deterministic homogeneous ($p = 0$) steady-state simulations across densities including exact critical density $\rho_c = 1 / (v_{\max} + 1)$ and compares numerical flow against exact Equation (6): $J(\rho) = \min(\rho v_{\max}, 1 - \rho)$, displaying a `VERIFIED PASS` badge, maximum absolute error, Matplotlib comparison + residual plot, and CSV/JSON/PNG exports.

### 4. Model Explanation Tab
Accessible undergraduate reference covering the conceptual model, assumptions (A1–A7 + relaxed A3), variables and units, the four simultaneous update rules, periodic boundaries, homogeneous vs. heterogeneous traffic, slowdown probability $p$, stop-and-go waves, and model limitations.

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
