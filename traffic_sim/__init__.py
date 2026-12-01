"""Public package interface for the Nagel-Schreckenberg traffic simulator."""

from traffic_sim.config import (
    CELL_LENGTH_METERS,
    DEFAULT_FAST_MAX_SPEED,
    DEFAULT_SLOW_MAX_SPEED,
    TIME_STEP_SECONDS,
    VEHICLE_CLASS_FAST,
    VEHICLE_CLASS_NAMES,
    VEHICLE_CLASS_SLOW,
    InitialLayout,
    InitialSpeedMode,
    SimulationConfig,
)
from traffic_sim.metrics import (
    AnalyticalReference,
    EnsembleResult,
    SimulationResult,
    StepMetrics,
    compute_analytical_reference,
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
from traffic_sim.serialization import (
    sanitize_for_json,
    to_json,
)

__all__ = [
    "CELL_LENGTH_METERS",
    "DEFAULT_FAST_MAX_SPEED",
    "DEFAULT_SLOW_MAX_SPEED",
    "TIME_STEP_SECONDS",
    "VEHICLE_CLASS_FAST",
    "VEHICLE_CLASS_NAMES",
    "VEHICLE_CLASS_SLOW",
    "AnalyticalReference",
    "EnsembleResult",
    "InitialLayout",
    "InitialSpeedMode",
    "NagelSchreckenbergModel",
    "SimulationConfig",
    "SimulationResult",
    "StepMetrics",
    "compute_analytical_reference",
    "compute_step_metrics",
    "deterministic_critical_density",
    "deterministic_exact_flow",
    "deterministic_exact_mean_speed",
    "flow_per_step_to_vehicles_per_hour",
    "run_ensemble",
    "run_simulation",
    "sanitize_for_json",
    "speed_cells_per_step_to_kmh",
    "stochastic_free_flow_approximation",
    "to_json",
]
