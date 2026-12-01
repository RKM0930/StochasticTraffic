"""Performance measures and analytical reference formulas for Nagel-Schreckenberg traffic.

All quantities are expressed in standard dimensionless cellular-automaton units:
- Density ``rho``: vehicles per cell (``N / L`` in ``[0, 1]``).
- Mean speed ``v_bar``: cells per time step (in ``[0, v_max]``, or ``NaN`` when ``N == 0``).
- Flow ``J``: vehicles per cell per time step (equivalently, average vehicles
  passing a fixed road cross-section per time step: ``J = (1 / L) * sum(v_i) = rho * v_bar``).
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import numpy as np

from traffic_sim.config import (
    CELL_LENGTH_METERS,
    TIME_STEP_SECONDS,
    SimulationConfig,
)


@dataclass(frozen=True)
class StepMetrics:
    """Instantaneous macroscopic metrics computed immediately after a single step.

    Attributes:
        step: 1-based step index since model initialization.
        flow: Space-averaged traffic flow ``J(t) = (1 / L) * sum(v_i(t))``.
        mean_speed: Mean vehicle speed ``v_bar(t) = (1 / N) * sum(v_i(t))``,
            or ``math.nan`` when the road is empty (``N == 0``).
        actual_density: Conserved vehicle density ``rho = N / L``.
        stopped_vehicles: Count of vehicles with ``v_i == 0`` after the step.
    """

    step: int
    flow: float
    mean_speed: float
    actual_density: float
    stopped_vehicles: int


@dataclass(frozen=True)
class SimulationResult:
    """Summary metrics and time series from a single simulation run.

    All steady-state averages (``mean_flow``, ``mean_speed``, standard deviations,
    and per-step arrays) are computed strictly over the ``config.steps`` measurement
    steps *after* discarding ``config.warmup_steps`` transient steps.
    """

    config: SimulationConfig
    num_vehicles: int
    actual_density: float
    mean_flow: float
    mean_speed: float
    flow_std: float
    speed_std: float
    step_flows: np.ndarray
    step_mean_speeds: np.ndarray
    final_positions: np.ndarray
    final_speeds: np.ndarray
    space_time_grid: np.ndarray | None = None


@dataclass(frozen=True)
class EnsembleResult:
    """Aggregated statistics across ``R`` independent simulation runs.

    Matches Section 3.4 of the research paper: metrics are first averaged over
    ``T`` measurement steps after warm-up for each run, and then averaged across
    ``R`` independent runs.
    """

    config: SimulationConfig
    num_runs: int
    num_vehicles: int
    actual_density: float
    mean_flow: float
    flow_std: float
    flow_sem: float
    mean_speed: float
    speed_std: float
    speed_sem: float
    run_flows: np.ndarray
    run_mean_speeds: np.ndarray
    run_seeds: tuple[int | None, ...]


def compute_step_metrics(
    step: int,
    speeds: np.ndarray,
    road_length: int,
) -> StepMetrics:
    """Compute instantaneous flow, mean speed, density, and stopped count.

    Uses the post-update speeds ``v_i`` (the exact cell displacements realized
    during the current step) so that:
        J(t) = (1 / L) * sum(v_i)
    which equals ``rho * v_bar`` for all ``N >= 1`` and evaluates cleanly to
    ``0.0`` without division by zero when ``N == 0``.
    """
    num_vehicles = int(speeds.size)
    actual_density = num_vehicles / road_length

    if num_vehicles == 0:
        return StepMetrics(
            step=step,
            flow=0.0,
            mean_speed=math.nan,
            actual_density=0.0,
            stopped_vehicles=0,
        )

    total_displacement = int(np.sum(speeds))
    mean_speed = total_displacement / num_vehicles
    flow = total_displacement / road_length
    stopped_vehicles = int(np.count_nonzero(speeds == 0))

    return StepMetrics(
        step=step,
        flow=flow,
        mean_speed=mean_speed,
        actual_density=actual_density,
        stopped_vehicles=stopped_vehicles,
    )


def deterministic_critical_density(max_speed: int) -> float:
    """Return the exact deterministic critical density ``rho_c = 1 / (v_max + 1)``.

    Reference: Section 3.4 of the draft research paper.
    """
    if isinstance(max_speed, bool) or not isinstance(max_speed, int) or max_speed < 1:
        raise ValueError(f"max_speed must be an integer >= 1, got {max_speed!r}.")
    return 1.0 / (max_speed + 1)


def deterministic_exact_flow(density: float, max_speed: int) -> float:
    """Return the exact steady-state flow for the deterministic case (``p = 0``).

    Equation (6) of the draft paper:
        J(rho) = min(rho * v_max, 1 - rho)
    """
    if isinstance(max_speed, bool) or not isinstance(max_speed, int) or max_speed < 1:
        raise ValueError(f"max_speed must be an integer >= 1, got {max_speed!r}.")
    if not (0.0 <= density <= 1.0):
        raise ValueError(f"density must be in [0.0, 1.0], got {density!r}.")
    return float(min(density * max_speed, 1.0 - density))


def deterministic_exact_mean_speed(density: float, max_speed: int) -> float:
    """Return the exact steady-state mean speed for ``p = 0`` and ``rho > 0``.

    Derived from ``J(rho) = rho * v_bar(rho)`` and Equation (6):
        v_bar(rho) = min(v_max, (1 - rho) / rho)    for rho > 0
        v_bar(0)   = NaN                            (no vehicles on road)
    """
    if isinstance(max_speed, bool) or not isinstance(max_speed, int) or max_speed < 1:
        raise ValueError(f"max_speed must be an integer >= 1, got {max_speed!r}.")
    if not (0.0 <= density <= 1.0):
        raise ValueError(f"density must be in [0.0, 1.0], got {density!r}.")
    if density == 0.0:
        return math.nan
    return float(min(float(max_speed), (1.0 - density) / density))


def stochastic_free_flow_approximation(
    density: float,
    max_speed: int,
    slowdown_prob: float,
) -> float:
    """Return the dilute free-flow approximation ``J ≈ rho * (v_max - p)``.

    Equation (7) of the draft paper. Strictly accurate in the low-density limit
    where vehicle interactions are negligible and ``0 <= p < 1``.
    """
    if isinstance(max_speed, bool) or not isinstance(max_speed, int) or max_speed < 1:
        raise ValueError(f"max_speed must be an integer >= 1, got {max_speed!r}.")
    if not (0.0 <= density <= 1.0):
        raise ValueError(f"density must be in [0.0, 1.0], got {density!r}.")
    if not (0.0 <= slowdown_prob <= 1.0):
        raise ValueError(
            f"slowdown_prob must be in [0.0, 1.0], got {slowdown_prob!r}."
        )
    return float(density * (max_speed - slowdown_prob))


def speed_cells_per_step_to_kmh(speed_cells_per_step: float) -> float:
    """Convert lattice speed (cells/step) to km/h using 7.5 m/cell and 1 s/step."""
    if math.isnan(speed_cells_per_step):
        return math.nan
    meters_per_second = speed_cells_per_step * (CELL_LENGTH_METERS / TIME_STEP_SECONDS)
    return meters_per_second * 3.6


def flow_per_step_to_vehicles_per_hour(flow_per_step: float) -> float:
    """Convert lattice flow (vehicles/step) to vehicles/hour using 1 s/step."""
    return flow_per_step * (3600.0 / TIME_STEP_SECONDS)
