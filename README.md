# A Stochastic Model of Traffic Flow: A Nagel–Schreckenberg Cellular Automaton Study

Foundational simulation engine (Phase 1) and scientific hardening + two-class heterogeneous extension (Phase 2) for the Computational Science final project. The simulator implements the single-lane circular Nagel–Schreckenberg cellular automaton with simultaneous (parallel) updates, reproducible NumPy random streams (`PCG64`), strict JSON-safe serialization, and an automated Pytest verification suite.

> **Provisional Model Notice:** The Nagel–Schreckenberg cellular automaton is implemented provisionally based on the project draft paper while alignment with Gordon & Guilfoos (2017), Chapter 14 (*Introduction to Modeling and Simulation with MATLAB and Python*) is confirmed. See [docs/mathematical_audit.md](docs/mathematical_audit.md) for the complete mathematical specification, paper audit, verification-vs.-validation note, and Phase 2 changes.

> **Verification vs. Empirical Validation:** Automated tests verify mathematical and computational correctness of the model equations, invariants, and analytical limits. No real-world highway traffic dataset is included; therefore, no claim of empirical real-world validation is made.

## Project Structure

```text
StochasticTraffic/
├── .gitignore
├── README.md
├── pyproject.toml
├── requirements.txt
├── requirements-lock.txt
├── docs/
│   └── mathematical_audit.md
├── traffic_sim/
│   ├── __init__.py
│   ├── config.py
│   ├── metrics.py
│   ├── model.py
│   ├── serialization.py
│   └── cli.py
└── tests/
    ├── test_deterministic_theory.py
    ├── test_edge_cases.py
    ├── test_hardening_and_serialization.py
    ├── test_heterogeneous_model.py
    ├── test_reproducibility.py
    └── test_rules_and_invariants.py
```

## Requirements & Tested Environment

- **Python:** 3.10 or newer (compatible with macOS ARM64 and Linux)
- **Tested Environment:** Python `3.12.16` on macOS ARM64 (`darwin arm64`)
  - `numpy==2.5.5`
  - `pytest==9.2.0` (`iniconfig==2.3.1`, `packaging==26.4`, `pluggy==1.7.0`, `pygments==2.21.0`)
- **Offline Operation:** After installing dependencies into `.venv`, all simulations, CLI experiments, and tests run 100% offline with zero external APIs or network calls.

## Installation

### Reproducible Installation (Exact Tested Versions)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-lock.txt
```

### Compatible Installation (Python 3.10+ on macOS ARM64 / Linux)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Running Automated Tests

With the virtual environment activated:

```bash
pytest
```

Or directly without activating:

```bash
.venv/bin/pytest -v
```

`pyproject.toml` sets `pythonpath = ["."]` so `pytest` discovers `traffic_sim` without an editable install.

## Running Simulations (CLI)

### 1. Homogeneous Single Stochastic Run with ASCII Space-Time Snapshot

```bash
python -m traffic_sim.cli \
  --road-length 60 \
  --density 0.25 \
  --max-speed 5 \
  --slowdown-prob 0.3 \
  --warmup-steps 100 \
  --steps 200 \
  --seed 42 \
  --show-space-time 10
```

### 2. Heterogeneous Two-Class Traffic Run (Fast `v_max=5`, Slow `v_max=3`)

```bash
python -m traffic_sim.cli \
  --road-length 200 \
  --density 0.15 \
  --max-speed 5 \
  --slow-max-speed 3 \
  --slow-fraction 0.25 \
  --slowdown-prob 0.3 \
  --warmup-steps 500 \
  --steps 500 \
  --seed 42
```

Add `--json` to emit strict RFC 8259 JSON (where undefined empty-road metrics serialize to `null` rather than `NaN`).

### 3. Homogeneous Deterministic Flow–Density Verification ($p = 0$)

```bash
python -m traffic_sim.cli \
  --verify-deterministic \
  --road-length 120 \
  --max-speed 5 \
  --warmup-steps 240 \
  --steps 100 \
  --seed 42
```

### 4. Preliminary Controlled Slow-Vehicle Proportion Sweep (0%, 10%, 25%, 50%, 75%, 100%)

```bash
python -m traffic_sim.cli \
  --compare-slow-fractions \
  --road-length 400 \
  --density 0.15 \
  --max-speed 5 \
  --slow-max-speed 3 \
  --slowdown-prob 0.30 \
  --warmup-steps 1000 \
  --steps 1000 \
  --runs 30 \
  --seed 2026
```

## Python API Usage

### Homogeneous (Backward-Compatible Default) & Heterogeneous Simulations

```python
from traffic_sim import (
    NagelSchreckenbergModel,
    SimulationConfig,
    compute_analytical_reference,
    run_ensemble,
    run_simulation,
    to_json,
)

# Original homogeneous model (slow_fraction defaults to 0.0)
hom_cfg = SimulationConfig(
    road_length=100,
    density=0.20,
    max_speed=5,
    slowdown_prob=0.3,
    warmup_steps=100,
    steps=200,
    seed=42,
)
hom_res = run_simulation(hom_cfg)

# Two-class heterogeneous extension (25% slow vehicles, v_max_slow = 3)
het_cfg = SimulationConfig(
    road_length=200,
    density=0.15,
    max_speed=5,
    slow_max_speed=3,
    slow_fraction=0.25,
    slowdown_prob=0.3,
    warmup_steps=500,
    steps=500,
    seed=42,
)
het_res = run_simulation(het_cfg, record_space_time=True)
ens_res = run_ensemble(het_cfg, num_runs=20)

# Analytical reference guard (returns applicable=False for heterogeneous traffic or p=1.0)
ref = compute_analytical_reference(het_cfg)

# Step-by-step state snapshot exposing classes & individual speed limits for future UI use
model = NagelSchreckenbergModel(het_cfg)
model.step()
frame_json = to_json(model.snapshot())
```

### Units Summary

- **Density** (`actual_density`, $\rho = N/L$): `vehicles/cell` ($\approx 133.33\,\rho\text{ veh/km}$ at $7.5\text{ m/cell}$)
- **Mean speed** (`mean_speed`, $\bar{v}$): `cells/step` ($27.0\,\bar{v}\text{ km/h}$ at $7.5\text{ m/cell}, 1\text{ s/step}$; `math.nan` internally / JSON `null` when $N = 0$)
- **Traffic flow** (`mean_flow`, $J = \rho \bar{v} = \frac{1}{L}\sum v_i$): `vehicles/step` ($3600\,J\text{ veh/h}$ at $1\text{ s/step}$)

## Documentation

- [docs/mathematical_audit.md](docs/mathematical_audit.md) — full mathematical specification, heterogeneous extension equations, analytical reference applicability guards, Phase 1–2 hardening summary, verification vs. validation distinction, and limitations.
