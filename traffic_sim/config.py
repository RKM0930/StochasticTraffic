"""Configuration and parameter validation for the Nagel-Schreckenberg traffic model.

This module defines the immutable ``SimulationConfig`` dataclass used to
configure single-lane circular road simulations. All parameters are validated
upon construction so invalid configurations fail immediately with clear error
messages.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Literal

# Physical scale constants from Assumption (A2) of the project paper.
# The core simulation runs in dimensionless lattice units (cells and steps);
# these constants support optional physical-unit interpretation.
CELL_LENGTH_METERS: float = 7.5
TIME_STEP_SECONDS: float = 1.0

InitialLayout = Literal["random", "uniform", "clustered"]
InitialSpeedMode = Literal["zero", "random", "max"]

VALID_INITIAL_LAYOUTS: tuple[InitialLayout, ...] = ("random", "uniform", "clustered")
VALID_INITIAL_SPEED_MODES: tuple[InitialSpeedMode, ...] = ("zero", "random", "max")


def _validate_int(name: str, value: object, minimum: int) -> None:
    """Ensure ``value`` is a true integer (not a bool) at least ``minimum``."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}.")
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}.")


def _validate_unit_interval_float(name: str, value: object) -> None:
    """Ensure ``value`` is a finite real number in [0.0, 1.0]."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a real number, got {type(value).__name__}.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be finite, got {value}.")
    if numeric < 0.0 or numeric > 1.0:
        raise ValueError(f"{name} must be in [0.0, 1.0], got {value}.")


@dataclass(frozen=True)
class SimulationConfig:
    """Validated parameters for a Nagel-Schreckenberg traffic simulation.

    Attributes:
        road_length: Number of discrete cells ``L`` in the periodic ring (``L >= 1``).
        density: Target vehicle density ``rho_target`` in ``[0.0, 1.0]``. The integer
            vehicle count is derived as ``N = round(density * road_length)``, and
            the realized density is ``actual_density = N / L``.
        max_speed: Maximum integer vehicle speed ``v_max`` in cells/step (``v_max >= 1``).
        slowdown_prob: Independent random braking probability ``p`` in ``[0.0, 1.0]``.
        steps: Number of post-warm-up measurement steps ``T`` (``T >= 1``).
        warmup_steps: Number of initial transient steps ``T_warm`` discarded before
            averaging performance measures (``T_warm >= 0``).
        seed: Optional integer seed for NumPy's ``default_rng`` (PCG64). When set,
            all stochastic placement and slowdown events are reproducible.
        initial_layout: Spatial placement strategy for initial vehicles:
            ``"random"`` (uniform without replacement), ``"uniform"`` (maximally
            spaced), or ``"clustered"`` (bumper-to-bumper jam at cells ``0..N-1``).
        initial_speed_mode: Initial speed assignment strategy:
            ``"zero"`` (all vehicles start at rest), ``"random"`` (uniform integers
            in ``0..v_max``), or ``"max"`` (all vehicles start at ``v_max``).
    """

    road_length: int = 100
    density: float = 0.2
    max_speed: int = 5
    slowdown_prob: float = 0.3
    steps: int = 200
    warmup_steps: int = 100
    seed: int | None = None
    initial_layout: InitialLayout = "random"
    initial_speed_mode: InitialSpeedMode = "zero"

    def __post_init__(self) -> None:
        _validate_int("road_length", self.road_length, minimum=1)
        _validate_unit_interval_float("density", self.density)
        _validate_int("max_speed", self.max_speed, minimum=1)
        _validate_unit_interval_float("slowdown_prob", self.slowdown_prob)
        _validate_int("steps", self.steps, minimum=1)
        _validate_int("warmup_steps", self.warmup_steps, minimum=0)

        if self.seed is not None:
            if isinstance(self.seed, bool) or not isinstance(self.seed, int):
                raise TypeError(
                    f"seed must be an integer or None, got {type(self.seed).__name__}."
                )
            if self.seed < 0:
                raise ValueError(f"seed must be a non-negative integer, got {self.seed}.")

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

        # Normalize numeric floats for consistent equality and serialization.
        object.__setattr__(self, "density", float(self.density))
        object.__setattr__(self, "slowdown_prob", float(self.slowdown_prob))

    @classmethod
    def from_vehicle_count(
        cls,
        road_length: int,
        num_vehicles: int,
        *,
        max_speed: int = 5,
        slowdown_prob: float = 0.3,
        steps: int = 200,
        warmup_steps: int = 100,
        seed: int | None = None,
        initial_layout: InitialLayout = "random",
        initial_speed_mode: InitialSpeedMode = "zero",
    ) -> "SimulationConfig":
        """Create a ``SimulationConfig`` from an exact integer vehicle count ``N``."""
        _validate_int("road_length", road_length, minimum=1)
        _validate_int("num_vehicles", num_vehicles, minimum=0)
        if num_vehicles > road_length:
            raise ValueError(
                f"num_vehicles ({num_vehicles}) cannot exceed road_length ({road_length})."
            )
        return cls(
            road_length=road_length,
            density=num_vehicles / road_length,
            max_speed=max_speed,
            slowdown_prob=slowdown_prob,
            steps=steps,
            warmup_steps=warmup_steps,
            seed=seed,
            initial_layout=initial_layout,
            initial_speed_mode=initial_speed_mode,
        )

    @property
    def num_vehicles(self) -> int:
        """Integer number of vehicles ``N`` placed on the road."""
        count = int(round(self.density * self.road_length))
        return max(0, min(self.road_length, count))

    @property
    def actual_density(self) -> float:
        """Realized discrete vehicle density ``rho_actual = N / L``."""
        return self.num_vehicles / self.road_length

    @property
    def total_steps(self) -> int:
        """Total number of time steps executed (``warmup_steps + steps``)."""
        return self.warmup_steps + self.steps
