"""Performance measures and analytical reference formulas for Nagel-Schreckenberg traffic.

All quantities are expressed in standard lattice units:
- Density ``rho``: vehicles per cell (``N / L`` in ``[0, 1]``).
- Mean speed ``v_bar``: cells per time step (``cells/step``; ``NaN`` when ``N == 0``).
- Traffic flow ``J``: vehicles per time step (``vehicles/step``), representing
  the space-averaged number of vehicles passing a fixed road cross-section per
  time step:
      J = rho * v_bar = (N / L) * ((1 / N) * sum(v_i)) = (1 / L) * sum(v_i)
  Note that cell units cancel out: ``(vehicles/cell) * (cells/step) = vehicles/step``.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any
import numpy as np

from traffic_sim.config import (
    CELL_LENGTH_METERS,
    TIME_STEP_SECONDS,
    VEHICLE_CLASS_NAMES,
    SimulationConfig,
)
from traffic_sim.serialization import sanitize_for_json


def _validate_positive_int_speed(max_speed: object) -> int:
    if isinstance(max_speed, (bool, np.bool_)) or not isinstance(
        max_speed, (int, np.integer)
    ):
        raise ValueError(f"max_speed must be an integer >= 1, got {max_speed!r}.")
    int_speed = int(max_speed)
    if int_speed < 1:
        raise ValueError(f"max_speed must be an integer >= 1, got {max_speed!r}.")
    return int_speed


def _validate_probability_or_density(
    name: str,
    value: object,
    *,
    strict_upper: bool = False,
) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(
        value, (int, float, np.integer, np.floating)
    ):
        raise ValueError(f"{name} must be a finite real number, got {value!r}.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be finite, got {value!r}.")
    if strict_upper:
        if not (0.0 <= numeric < 1.0):
            raise ValueError(f"{name} must be in [0.0, 1.0), got {value!r}.")
    else:
        if not (0.0 <= numeric <= 1.0):
            raise ValueError(f"{name} must be in [0.0, 1.0], got {value!r}.")
    return numeric


@dataclass(frozen=True)
class StepMetrics:
    """Instantaneous macroscopic metrics computed immediately after a single step.

    Attributes:
        step: 1-based step index since model initialization.
        flow: Space-averaged traffic flow ``J(t) = (1 / L) * sum(v_i(t))``
            in vehicles per time step (``vehicles/step``).
        mean_speed: Mean vehicle speed ``v_bar(t) = (1 / N) * sum(v_i(t))``
            in ``cells/step``, or ``math.nan`` when the road is empty (``N == 0``).
        actual_density: Conserved vehicle density ``rho = N / L`` in ``vehicles/cell``.
        stopped_vehicles: Count of vehicles with ``v_i == 0`` after the step.
    """

    step: int
    flow: float
    mean_speed: float
    actual_density: float
    stopped_vehicles: int

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dictionary (``NaN`` serialized as ``None`` / JSON ``null``)."""
        return sanitize_for_json(
            {
                "step": self.step,
                "flow": self.flow,
                "mean_speed": self.mean_speed,
                "actual_density": self.actual_density,
                "stopped_vehicles": self.stopped_vehicles,
            }
        )


@dataclass(frozen=True)
class SimulationResult:
    """Summary metrics and time series from a single simulation run.

    All steady-state averages (``mean_flow``, ``mean_speed``, standard deviations,
    and per-step arrays) are computed strictly over the ``config.steps`` measurement
    steps *after* discarding ``config.warmup_steps`` transient steps.

    Note: ``flow_std`` and ``speed_std`` measure within-run temporal variability
    across correlated time steps (``ddof=0``). Uncertainty estimates across
    independent replications should use ``EnsembleResult.flow_sem`` and
    ``EnsembleResult.speed_sem``.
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
    num_fast_vehicles: int = 0
    num_slow_vehicles: int = 0
    actual_slow_fraction: float = math.nan
    vehicle_classes: np.ndarray | None = None
    vehicle_max_speeds: np.ndarray | None = None
    fast_mean_speed: float = math.nan
    slow_mean_speed: float = math.nan
    space_time_class_grid: np.ndarray | None = None

    def to_dict(
        self,
        *,
        include_series: bool = True,
        include_space_time: bool = False,
    ) -> dict[str, Any]:
        """Return a JSON-safe dictionary representation of this simulation result."""
        class_names: list[str] | None = None
        if self.vehicle_classes is not None:
            class_names = [
                VEHICLE_CLASS_NAMES[int(code)] for code in self.vehicle_classes
            ]

        payload: dict[str, Any] = {
            "config": self.config.to_dict(),
            "num_vehicles": self.num_vehicles,
            "num_fast_vehicles": self.num_fast_vehicles,
            "num_slow_vehicles": self.num_slow_vehicles,
            "actual_density": self.actual_density,
            "actual_slow_fraction": self.actual_slow_fraction,
            "mean_flow": self.mean_flow,
            "mean_speed": self.mean_speed,
            "fast_mean_speed": self.fast_mean_speed,
            "slow_mean_speed": self.slow_mean_speed,
            "flow_std": self.flow_std,
            "speed_std": self.speed_std,
            "final_positions": self.final_positions,
            "final_speeds": self.final_speeds,
            "vehicle_classes": self.vehicle_classes,
            "vehicle_class_names": class_names,
            "vehicle_max_speeds": self.vehicle_max_speeds,
        }
        if include_series:
            payload["step_flows"] = self.step_flows
            payload["step_mean_speeds"] = self.step_mean_speeds
        if include_space_time:
            payload["space_time_grid"] = self.space_time_grid
            payload["space_time_class_grid"] = self.space_time_class_grid
        return sanitize_for_json(payload)


@dataclass(frozen=True)
class EnsembleResult:
    """Aggregated statistics across ``R`` independent simulation runs.

    Matches Section 3.4 of the research paper: metrics are first averaged over
    ``T`` measurement steps after warm-up for each run, and then averaged across
    ``R`` independent runs. Sample standard deviation (``ddof=1``) and standard
    error of the mean (``std / sqrt(R)``) quantify across-run statistical variability.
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
    num_fast_vehicles: int = 0
    num_slow_vehicles: int = 0
    actual_slow_fraction: float = math.nan
    fast_mean_speed: float = math.nan
    slow_mean_speed: float = math.nan

    def to_dict(self, *, include_runs: bool = True) -> dict[str, Any]:
        """Return a JSON-safe dictionary representation of this ensemble result."""
        payload: dict[str, Any] = {
            "config": self.config.to_dict(),
            "num_runs": self.num_runs,
            "num_vehicles": self.num_vehicles,
            "num_fast_vehicles": self.num_fast_vehicles,
            "num_slow_vehicles": self.num_slow_vehicles,
            "actual_density": self.actual_density,
            "actual_slow_fraction": self.actual_slow_fraction,
            "mean_flow": self.mean_flow,
            "flow_std": self.flow_std,
            "flow_sem": self.flow_sem,
            "mean_speed": self.mean_speed,
            "speed_std": self.speed_std,
            "speed_sem": self.speed_sem,
            "fast_mean_speed": self.fast_mean_speed,
            "slow_mean_speed": self.slow_mean_speed,
        }
        if include_runs:
            payload["run_flows"] = self.run_flows
            payload["run_mean_speeds"] = self.run_mean_speeds
            payload["run_seeds"] = list(self.run_seeds)
        return sanitize_for_json(payload)


@dataclass(frozen=True)
class AnalyticalReference:
    """Applicability-checked analytical reference for a ``SimulationConfig``.

    Prevents applying homogeneous Equation (6) to heterogeneous mixtures or
    applying dilute Equation (7) at ``p = 1.0`` or in the congested regime.
    """

    applicable: bool
    formula: str | None
    effective_max_speed: int | None
    reference_flow: float
    reference_mean_speed: float
    critical_density: float
    reason: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dictionary (``NaN`` converted to ``None``)."""
        return sanitize_for_json(
            {
                "applicable": self.applicable,
                "formula": self.formula,
                "effective_max_speed": self.effective_max_speed,
                "reference_flow": self.reference_flow,
                "reference_mean_speed": self.reference_mean_speed,
                "critical_density": self.critical_density,
                "reason": self.reason,
            }
        )


def compute_step_metrics(
    step: int,
    speeds: np.ndarray,
    road_length: int,
) -> StepMetrics:
    """Compute instantaneous flow, mean speed, density, and stopped count.

    Uses the post-update speeds ``v_i`` (the exact cell displacements realized
    during the current step) so that:
        J(t) = (1 / L) * sum(v_i)   [vehicles/step]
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
    """Return the exact homogeneous deterministic critical density ``rho_c = 1 / (v_max + 1)``.

    Applies only to homogeneous traffic with uniform ``v_max`` and ``p = 0``.
    """
    v_max = _validate_positive_int_speed(max_speed)
    return 1.0 / (v_max + 1)


def deterministic_exact_flow(density: float, max_speed: int) -> float:
    """Return the exact steady-state flow for homogeneous deterministic traffic (``p = 0``).

    Equation (6) of the draft paper (in ``vehicles/step``):
        J(rho) = min(rho * v_max, 1 - rho)

    Applies only to homogeneous traffic with uniform ``v_max`` in steady state.
    """
    v_max = _validate_positive_int_speed(max_speed)
    rho = _validate_probability_or_density("density", density)
    return float(min(rho * v_max, 1.0 - rho))


def deterministic_exact_mean_speed(density: float, max_speed: int) -> float:
    """Return the exact steady-state mean speed for homogeneous ``p = 0`` traffic.

    Derived from ``J(rho) = rho * v_bar(rho)`` and Equation (6) (in ``cells/step``):
        v_bar(rho) = min(v_max, (1 - rho) / rho)    for rho > 0
        v_bar(0)   = NaN                            (no vehicles on road)
    """
    v_max = _validate_positive_int_speed(max_speed)
    rho = _validate_probability_or_density("density", density)
    if rho == 0.0:
        return math.nan
    return float(min(float(v_max), (1.0 - rho) / rho))


def stochastic_free_flow_approximation(
    density: float,
    max_speed: int,
    slowdown_prob: float,
) -> float:
    """Return the homogeneous dilute free-flow approximation ``J ≈ rho * (v_max - p)``.

    Equation (7) of the draft paper (in ``vehicles/step``). Strictly valid only
    for homogeneous traffic in the dilute free-flow limit (low ``rho`` where
    vehicle interactions are negligible) and ``0.0 <= p < 1.0``.

    Raises:
        ValueError: If ``slowdown_prob == 1.0`` (where Rule 1 and Rule 3 cancel
            deterministically, causing non-ergodic initial-speed dependence and
            complete freeze from rest) or if parameters are out of domain.
    """
    v_max = _validate_positive_int_speed(max_speed)
    rho = _validate_probability_or_density("density", density)
    p = _validate_probability_or_density(
        "slowdown_prob", slowdown_prob, strict_upper=True
    )
    return float(rho * (v_max - p))


def compute_analytical_reference(config: SimulationConfig) -> AnalyticalReference:
    """Determine whether a homogeneous analytical reference applies to ``config``.

    Rules enforced:
    1. Heterogeneous populations (mixed fast and slow vehicles with distinct
       ``v_max``) have no closed-form homogeneous Equation (6) or Equation (7)
       reference and return ``applicable=False``.
    2. For effectively homogeneous traffic (all fast, all slow, or equal limits):
       - When ``p == 0.0``: exact steady-state Equation (6) applies using
         ``effective_homogeneous_max_speed``.
       - When ``p == 1.0``: non-ergodic deterministic cancellation; neither
         Eq. (6) nor Eq. (7) applies (``applicable=False``).
       - When ``0.0 < p < 1.0`` and ``actual_density < rho_c``: dilute free-flow
         approximation Eq. (7) is returned as a low-density upper-bound reference.
       - When ``0.0 < p < 1.0`` and ``actual_density >= rho_c``: traffic is outside
         the dilute free-flow regime, so Eq. (7) is not applicable.
    """
    eff_v_max = config.effective_homogeneous_max_speed
    if eff_v_max is None:
        if config.num_vehicles == 0:
            reason = (
                "Road is empty (N = 0: flow J = 0.0 and mean speed is undefined); "
                "a mixed slow_fraction has no unique uniform v_max."
            )
        else:
            reason = (
                "Homogeneous analytical formulas (Eq. 6 / Eq. 7) do not apply "
                "to heterogeneous traffic with mixed vehicle speed limits."
            )
        return AnalyticalReference(
            applicable=False,
            formula=None,
            effective_max_speed=None,
            reference_flow=math.nan,
            reference_mean_speed=math.nan,
            critical_density=math.nan,
            reason=reason,
        )

    rho = config.actual_density
    rho_c = deterministic_critical_density(eff_v_max)

    if config.slowdown_prob == 0.0:
        return AnalyticalReference(
            applicable=True,
            formula="deterministic_exact_eq6",
            effective_max_speed=eff_v_max,
            reference_flow=deterministic_exact_flow(rho, eff_v_max),
            reference_mean_speed=deterministic_exact_mean_speed(rho, eff_v_max),
            critical_density=rho_c,
            reason=(
                f"Exact homogeneous deterministic steady-state solution Eq. (6) "
                f"with uniform v_max = {eff_v_max}."
            ),
        )

    if config.slowdown_prob == 1.0:
        return AnalyticalReference(
            applicable=False,
            formula=None,
            effective_max_speed=eff_v_max,
            reference_flow=math.nan,
            reference_mean_speed=math.nan,
            critical_density=rho_c,
            reason=(
                "Dilute free-flow approximation Eq. (7) is invalid at p = 1.0 "
                "because acceleration (+1) and slowdown (-1) cancel deterministically, "
                "producing non-ergodic, initial-speed-dependent dynamics."
            ),
        )

    if rho < rho_c:
        ref_flow = stochastic_free_flow_approximation(rho, eff_v_max, config.slowdown_prob)
        ref_speed = math.nan if rho == 0.0 else float(eff_v_max - config.slowdown_prob)
        return AnalyticalReference(
            applicable=True,
            formula="stochastic_free_flow_eq7",
            effective_max_speed=eff_v_max,
            reference_flow=ref_flow,
            reference_mean_speed=ref_speed,
            critical_density=rho_c,
            reason=(
                f"Approximate upper-bound reference (Eq. 7, dilute free-flow limit) for "
                f"rho = {rho:.4f} < rho_c = {rho_c:.4f}; not an exact result because "
                f"vehicle interactions can reduce flow even below rho_c."
            ),
        )

    return AnalyticalReference(
        applicable=False,
        formula=None,
        effective_max_speed=eff_v_max,
        reference_flow=math.nan,
        reference_mean_speed=math.nan,
        critical_density=rho_c,
        reason=(
            f"Dilute free-flow approximation Eq. (7) is not applicable at "
            f"rho = {rho:.4f} >= rho_c = {rho_c:.4f} (congested/interacting regime)."
        ),
    )


def speed_cells_per_step_to_kmh(speed_cells_per_step: float) -> float:
    """Convert lattice speed (``cells/step``) to ``km/h`` (7.5 m/cell, 1 s/step)."""
    if math.isnan(speed_cells_per_step):
        return math.nan
    meters_per_second = speed_cells_per_step * (CELL_LENGTH_METERS / TIME_STEP_SECONDS)
    return meters_per_second * 3.6


def flow_per_step_to_vehicles_per_hour(flow_per_step: float) -> float:
    """Convert lattice flow (``vehicles/step``) to ``vehicles/hour`` (1 s/step)."""
    if math.isnan(flow_per_step):
        return math.nan
    return flow_per_step * (3600.0 / TIME_STEP_SECONDS)
