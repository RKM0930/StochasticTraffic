"""Public package interface for the Nagel-Schreckenberg traffic simulator."""

from traffic_sim.config import (
    CELL_LENGTH_METERS,
    TIME_STEP_SECONDS,
    InitialLayout,
    InitialSpeedMode,
    SimulationConfig,
)
from traffic_sim.metrics import (
    EnsembleResult,
    SimulationResult,
    StepMetrics,
    compute_step_metrics,
    deterministic_critical_density,
    deterministic_exact_flow,
    deterministic_exact_mean_speed,
    flow_per_step_to_vehicles_per_hour,
    speed_cells_per_step_to_kmh,
    stochastic_free_flow_approximation,
)
from traffic_sim.model import (
    NagelSchreckenbergModel,
    run_ensemble,
    run_simulation,
)

__all__ = [
    "CELL_LENGTH_METERS",
    "TIME_STEP_SECONDS",
    "EnsembleResult",
    "InitialLayout",
    "InitialSpeedMode",
    "NagelSchreckenbergModel",
    "SimulationConfig",
    "SimulationResult",
    "StepMetrics",
    "compute_step_metrics",
    "deterministic_critical_density",
    "deterministic_exact_flow",
    "deterministic_exact_mean_speed",
    "flow_per_step_to_vehicles_per_hour",
    "run_ensemble",
    "run_simulation",
    "speed_cells_per_step_to_kmh",
    "stochastic_free_flow_approximation",
]
