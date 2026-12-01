"""Configuration and parameter validation for homogeneous and heterogeneous NaSch models.

This module defines the immutable ``SimulationConfig`` dataclass used to
configure single-lane circular road simulations. The original homogeneous
Nagel-Schreckenberg model corresponds to the default ``slow_fraction=0.0``.
Setting ``slow_fraction > 0.0`` activates the two-class heterogeneous extension
with fast vehicles (default ``v_max = 5`` cells/step) and slow vehicles
(default ``v_max = 3`` cells/step).
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Literal
import numpy as np

# Physical scale constants from Assumption (A2) of the project paper.
# The core simulation runs in lattice units (cells and steps); these constants
# support optional physical-unit interpretation:
#   - 1 cell/step = 7.5 m/s = 27.0 km/h
#   - 1 vehicle/step = 3600 vehicles/hour
CELL_LENGTH_METERS: float = 7.5
TIME_STEP_SECONDS: float = 1.0

# Vehicle class identifiers (integer codes for compact NumPy storage + UI mapping).
VEHICLE_CLASS_FAST: int = 0
VEHICLE_CLASS_SLOW: int = 1
VEHICLE_CLASS_NAMES: dict[int, str] = {
    VEHICLE_CLASS_FAST: "fast",
    VEHICLE_CLASS_SLOW: "slow",
}

DEFAULT_FAST_MAX_SPEED: int = 5
DEFAULT_SLOW_MAX_SPEED: int = 3

InitialLayout = Literal["random", "uniform", "clustered"]
InitialSpeedMode = Literal["zero", "random", "max"]

VALID_INITIAL_LAYOUTS: tuple[InitialLayout, ...] = ("random", "uniform", "clustered")
VALID_INITIAL_SPEED_MODES: tuple[InitialSpeedMode, ...] = ("zero", "random", "max")


def _validate_int(name: str, value: object, minimum: int) -> int:
    """Ensure ``value`` is a true integer (not a bool or float) >= ``minimum``."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}.")
    int_value = int(value)
    if int_value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {int_value}.")
    return int_value


def _validate_unit_interval_float(name: str, value: object) -> float:
    """Ensure ``value`` is a finite real number in [0.0, 1.0]."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(
        value, (int, float, np.integer, np.floating)
    ):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be finite, got {value}.")
    if numeric < 0.0 or numeric > 1.0:
        raise ValueError(f"{name} must be in [0.0, 1.0], got {value}.")
    return numeric


@dataclass(frozen=True)
class SimulationConfig:
    """Validated parameters for a Nagel-Schreckenberg traffic simulation.

    Attributes:
        road_length: Number of discrete cells ``L`` in the periodic ring (``L >= 1``).
        density: Target vehicle density ``rho_target`` in ``[0.0, 1.0]``. The integer
            vehicle count is derived as ``N = round(density * road_length)``, and
            the realized density is ``actual_density = N / L``.
        max_speed: Maximum integer speed ``v_max_fast`` in cells/step (``>= 1``)
            for fast vehicles (and for all vehicles in the homogeneous model).
            Defaults to 5 cells/step.
        slowdown_prob: Independent random braking probability ``p`` in ``[0.0, 1.0]``.
        steps: Number of post-warm-up measurement steps ``T`` (``T >= 1``).
        warmup_steps: Number of initial transient steps ``T_warm`` discarded before
            averaging performance measures (``T_warm >= 0``).
        seed: Optional non-negative integer seed for NumPy's ``default_rng`` (PCG64).
        initial_layout: Spatial placement strategy for initial vehicles:
            ``"random"``, ``"uniform"``, or ``"clustered"``.
        initial_speed_mode: Initial speed assignment strategy:
            ``"zero"``, ``"random"`` (drawn in ``0..v_max_i`` per vehicle), or
            ``"max"`` (set to each vehicle's individual ``v_max_i``).
        slow_fraction: Target proportion of slow vehicles ``alpha`` in ``[0.0, 1.0]``.
            Defaults to ``0.0`` (original homogeneous model). Integer slow count
            is ``N_slow = round(slow_fraction * N)``.
        slow_max_speed: Maximum integer speed ``v_max_slow`` in cells/step for slow
            vehicles (``1 <= slow_max_speed <= max_speed``). When omitted (``None``),
            defaults to 3 cells/step if ``slow_fraction > 0`` (validated against
            ``max_speed``) or ``min(3, max_speed)`` when ``slow_fraction == 0``
            for backward compatibility with small homogeneous ``max_speed`` values.
    """

    road_length: int = 100
    density: float = 0.2
    max_speed: int = DEFAULT_FAST_MAX_SPEED
    slowdown_prob: float = 0.3
    steps: int = 200
    warmup_steps: int = 100
    seed: int | None = None
    initial_layout: InitialLayout = "random"
    initial_speed_mode: InitialSpeedMode = "zero"
    slow_fraction: float = 0.0
    slow_max_speed: int | None = None

    def __post_init__(self) -> None:
        road_length = _validate_int("road_length", self.road_length, minimum=1)
        density = _validate_unit_interval_float("density", self.density)
        max_speed = _validate_int("max_speed", self.max_speed, minimum=1)
        slowdown_prob = _validate_unit_interval_float("slowdown_prob", self.slowdown_prob)
        steps = _validate_int("steps", self.steps, minimum=1)
        warmup_steps = _validate_int("warmup_steps", self.warmup_steps, minimum=0)
        slow_fraction = _validate_unit_interval_float("slow_fraction", self.slow_fraction)

        seed: int | None
        if self.seed is not None:
            seed = _validate_int("seed", self.seed, minimum=0)
        else:
            seed = None

        if self.slow_max_speed is None:
            if slow_fraction > 0.0:
                resolved_slow_max_speed = DEFAULT_SLOW_MAX_SPEED
            else:
                resolved_slow_max_speed = min(DEFAULT_SLOW_MAX_SPEED, max_speed)
        else:
            resolved_slow_max_speed = _validate_int(
                "slow_max_speed", self.slow_max_speed, minimum=1
            )

        if resolved_slow_max_speed > max_speed:
            raise ValueError(
                f"slow_max_speed ({resolved_slow_max_speed}) cannot exceed "
                f"fast max_speed ({max_speed})."
            )

        if self.initial_layout not in VALID_INITIAL_LAYOUTS:
            raise ValueError(
                f"initial_layout must be one of {VALID_INITIAL_LAYOUTS}, "
                f"got {self.initial_layout!r}."
            )

        if self.initial_speed_mode not in VALID_INITIAL_SPEED_MODES:
            raise ValueError(
                f"initial_speed_mode must be one of {VALID_INITIAL_SPEED_MODES}, "
                f"got {self.initial_speed_mode!r}."
            )

        object.__setattr__(self, "road_length", road_length)
        object.__setattr__(self, "density", density)
        object.__setattr__(self, "max_speed", max_speed)
        object.__setattr__(self, "slowdown_prob", slowdown_prob)
        object.__setattr__(self, "steps", steps)
        object.__setattr__(self, "warmup_steps", warmup_steps)
        object.__setattr__(self, "seed", seed)
        object.__setattr__(self, "slow_fraction", slow_fraction)
        object.__setattr__(self, "slow_max_speed", resolved_slow_max_speed)

    @classmethod
    def from_vehicle_count(
        cls,
        road_length: int,
        num_vehicles: int,
        *,
        max_speed: int = DEFAULT_FAST_MAX_SPEED,
        slowdown_prob: float = 0.3,
        steps: int = 200,
        warmup_steps: int = 100,
        seed: int | None = None,
        initial_layout: InitialLayout = "random",
        initial_speed_mode: InitialSpeedMode = "zero",
        slow_fraction: float = 0.0,
        slow_max_speed: int | None = None,
    ) -> "SimulationConfig":
        """Create a ``SimulationConfig`` from an exact integer vehicle count ``N``."""
        road_len = _validate_int("road_length", road_length, minimum=1)
        count = _validate_int("num_vehicles", num_vehicles, minimum=0)
        if count > road_len:
            raise ValueError(
                f"num_vehicles ({count}) cannot exceed road_length ({road_len})."
            )
        return cls(
            road_length=road_len,
            density=count / road_len,
            max_speed=max_speed,
            slowdown_prob=slowdown_prob,
            steps=steps,
            warmup_steps=warmup_steps,
            seed=seed,
            initial_layout=initial_layout,
            initial_speed_mode=initial_speed_mode,
            slow_fraction=slow_fraction,
            slow_max_speed=slow_max_speed,
        )

    @property
    def fast_max_speed(self) -> int:
        """Maximum integer speed for fast vehicles (alias for ``max_speed``)."""
        return self.max_speed

    @property
    def num_vehicles(self) -> int:
        """Integer number of vehicles ``N`` placed on the road."""
        count = int(round(self.density * self.road_length))
        return max(0, min(self.road_length, count))

    @property
    def actual_density(self) -> float:
        """Realized discrete vehicle density ``rho_actual = N / L`` (vehicles/cell)."""
        return self.num_vehicles / self.road_length

    @property
    def num_slow_vehicles(self) -> int:
        """Integer number of slow-class vehicles ``N_slow = round(slow_fraction * N)``."""
        n = self.num_vehicles
        if n == 0:
            return 0
        count = int(round(self.slow_fraction * n))
        return max(0, min(n, count))

    @property
    def num_fast_vehicles(self) -> int:
        """Integer number of fast-class vehicles ``N_fast = N - N_slow``."""
        return self.num_vehicles - self.num_slow_vehicles

    @property
    def actual_slow_fraction(self) -> float:
        """Realized proportion of slow vehicles ``N_slow / N``, or ``NaN`` when ``N == 0``."""
        if self.num_vehicles == 0:
            return math.nan
        return self.num_slow_vehicles / self.num_vehicles

    @property
    def is_heterogeneous(self) -> bool:
        """True when both fast and slow vehicles exist with distinct speed limits."""
        assert self.slow_max_speed is not None
        return (
            self.num_fast_vehicles > 0
            and self.num_slow_vehicles > 0
            and self.slow_max_speed != self.max_speed
        )

    @property
    def effective_homogeneous_max_speed(self) -> int | None:
        """Uniform speed limit when all vehicles share one ``v_max``, else ``None``.

        Returns:
            - ``max_speed`` when ``slow_fraction == 0.0`` (all fast) or
              ``slow_max_speed == max_speed``.
            - ``slow_max_speed`` when ``slow_fraction == 1.0`` (all slow).
            - ``max_speed`` / ``slow_max_speed`` when ``N > 0`` and rounding
              leaves only one speed class on the road.
            - ``None`` when the vehicle population is mixed with distinct limits
              (or when ``N == 0`` with ``0 < slow_fraction < 1`` and distinct limits).
        """
        assert self.slow_max_speed is not None
        if self.slow_max_speed == self.max_speed:
            return self.max_speed
        if self.slow_fraction == 0.0:
            return self.max_speed
        if self.slow_fraction == 1.0:
            return self.slow_max_speed
        if self.num_vehicles == 0:
            return None
        if self.num_slow_vehicles == 0:
            return self.max_speed
        if self.num_fast_vehicles == 0:
            return self.slow_max_speed
        return None

    @property
    def total_steps(self) -> int:
        """Total number of time steps executed (``warmup_steps + steps``)."""
        return self.warmup_steps + self.steps

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dictionary representation of this configuration."""
        from traffic_sim.serialization import sanitize_for_json

        return sanitize_for_json(
            {
                "road_length": self.road_length,
                "density": self.density,
                "num_vehicles": self.num_vehicles,
                "actual_density": self.actual_density,
                "max_speed": self.max_speed,
                "fast_max_speed": self.fast_max_speed,
                "slow_max_speed": self.slow_max_speed,
                "slow_fraction": self.slow_fraction,
                "num_fast_vehicles": self.num_fast_vehicles,
                "num_slow_vehicles": self.num_slow_vehicles,
                "actual_slow_fraction": self.actual_slow_fraction,
                "is_heterogeneous": self.is_heterogeneous,
                "slowdown_prob": self.slowdown_prob,
                "steps": self.steps,
                "warmup_steps": self.warmup_steps,
                "seed": self.seed,
                "initial_layout": self.initial_layout,
                "initial_speed_mode": self.initial_speed_mode,
            }
        )
