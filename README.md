# A Stochastic Model of Traffic Flow: A Nagel–Schreckenberg Cellular Automaton Study

Phase 1 foundational simulation engine for the Computational Science final project. The simulator models single-lane circular road traffic using the stochastic Nagel–Schreckenberg cellular automaton with simultaneous (parallel) vehicle updates, reproducible NumPy random streams, and automated verification tests.

> **Provisional Model Notice:** The Nagel–Schreckenberg cellular automaton is implemented provisionally in Phase 1 based on the project draft paper while alignment with Gordon & Guilfoos (2017), Chapter 14 (*Introduction to Modeling and Simulation with MATLAB and Python*) is confirmed. See [docs/mathematical_audit.md](docs/mathematical_audit.md) for the full mathematical specification, paper audit, and documented implementation clarifications.

## Project Structure

```text
StochasticTraffic/
├── .gitignore
├── README.md
├── pyproject.toml
├── requirements.txt
├── docs/
│   └── mathematical_audit.md
├── traffic_sim/
│   ├── __init__.py
│   ├── config.py
│   ├── metrics.py
│   ├── model.py
│   └── cli.py
└── tests/
    ├── test_deterministic_theory.py
    ├── test_edge_cases.py
    ├── test_reproducibility.py
    └── test_rules_and_invariants.py
```

## Requirements

- **Python:** 3.10 or newer (verified on macOS ARM64; compatible with Linux)
- **Phase 1 Dependencies:** `numpy>=1.26`, `pytest>=8.0`
- **Offline Operation:** Once dependencies are installed into the local virtual environment, the simulation engine, CLI, and automated test suite run entirely offline with no external APIs or network access.

## Installation

Create a virtual environment and install the Phase 1 dependencies:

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

Or without activating the environment:

```bash
.venv/bin/pytest -v
```

`pyproject.toml` configures `pythonpath = ["."]` so `pytest` discovers `traffic_sim` directly without requiring an editable package install.

## Running Simulations (CLI)

### 1. Single Stochastic Simulation with ASCII Space-Time Snapshot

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

### 2. Deterministic Flow–Density Verification ($p = 0$)

Compares simulated steady-state flow and mean speed against the exact deterministic solution $J(\rho) = \min(\rho v_{\max}, 1 - \rho)$:

```bash
python -m traffic_sim.cli \
  --verify-deterministic \
  --road-length 120 \
  --max-speed 5 \
  --warmup-steps 240 \
  --steps 100 \
  --seed 42
```

### 3. Reproducible Multi-Run Ensemble ($R = 20$)

```bash
python -m traffic_sim.cli \
  --road-length 200 \
  --density 0.20 \
  --max-speed 5 \
  --slowdown-prob 0.3 \
  --warmup-steps 200 \
  --steps 500 \
  --runs 20 \
  --seed 42
```

## Python API Usage

```python
from traffic_sim import SimulationConfig, run_ensemble, run_simulation

config = SimulationConfig(
    road_length=100,
    density=0.25,
    max_speed=5,
    slowdown_prob=0.3,
    warmup_steps=100,
    steps=200,
    seed=42,
)

single = run_simulation(config, record_space_time=True)
print(single.actual_density, single.mean_flow, single.mean_speed)

ensemble = run_ensemble(config, num_runs=10)
print(ensemble.mean_flow, ensemble.flow_sem)
```

## Documentation

- [docs/mathematical_audit.md](docs/mathematical_audit.md) — complete parameter table, parallel update rules and collision-freeness proof, identified ambiguities in the draft paper, and differences between the draft paper and the Phase 1 implementation.
