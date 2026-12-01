"""Core Nagel-Schreckenberg cellular automaton traffic simulation engine.

This module implements the single-lane periodic-ring Nagel-Schreckenberg (NaSch)
model with strictly simultaneous (parallel) updates across all vehicles,
supporting both the original homogeneous model (``slow_fraction = 0.0``) and
the two-class heterogeneous extension (fast and slow vehicles with distinct
individual maximum speeds ``v_max_i``):

    For every vehicle i (in cyclic spatial order around the ring of length L):
        g_i = (x_{(i + 1) mod N} - x_i - 1) mod L      (empty cells ahead)
        1. Acceleration:       v_i <- min(v_i + 1, v_max_i)
        2. Collision braking:  v_i <- min(v_i, g_i)
        3. Random slowdown:    v_i <- max(v_i - 1, 0)  with probability p
        4. Movement:           x_i <- (x_i + v_i) mod L

Note on cyclic ordering and class conservation:
    Vehicles are initialized in strictly increasing spatial order
    ``0 <= x_0 < x_1 < ... < x_{N-1} < L``. Because Rule (2) restricts each
    vehicle to move at most ``g_i`` cells (stopping at least one cell behind its
    leader's pre-update position), vehicles can never collide or overtake.
    Consequently, each array index ``i`` permanently tracks the same physical
    vehicle, preserving cyclic spatial order, vehicle class, and individual
    maximum speed ``v_max_i`` for all time steps ``t >= 0``.
"""

from __future__ import annotations

from dataclasses import replace
import math
from typing import Any, Sequence
import numpy as np

from traffic_sim.config import (
    DEFAULT_SLOW_MAX_SPEED,
    VEHICLE_CLASS_FAST,
    VEHICLE_CLASS_NAMES,
    VEHICLE_CLASS_SLOW,
    SimulationConfig,
    _validate_int,
)
from traffic_sim.metrics import (
    EnsembleResult,
    SimulationResult,
    StepMetrics,
    compute_step_metrics,
)
from traffic_sim.serialization import sanitize_for_json


def _as_strict_int_array(name: str, values: Sequence[int] | np.ndarray) -> np.ndarray:
    """Convert a 1D integer sequence or NumPy integer array to ``int64`` without truncation.

    Explicitly rejects floating-point numbers (even whole-valued floats such as
    ``1.0``), booleans, strings, and non-1D inputs so callers cannot silently
    truncate fractional coordinates or speeds.
    """
    if isinstance(values, (str, bytes)):
        raise TypeError(f"{name} must be a 1D sequence of integers, not {type(values).__name__}.")

    if isinstance(values, np.ndarray):
        if values.ndim != 1:
            raise ValueError(f"{name} must be a 1D sequence, got shape {values.shape}.")
        if values.size == 0:
            if values.dtype == np.bool_ or np.issubdtype(values.dtype, np.floating) or np.issubdtype(values.dtype, np.str_):
                raise TypeError(
                    f"{name} array must have an integer dtype, got {values.dtype}."
                )
            return np.empty(0, dtype=np.int64)
        if values.dtype == np.bool_:
            raise TypeError(f"{name} must contain integers, not booleans.")
        if np.issubdtype(values.dtype, np.integer):
            return values.astype(np.int64, copy=True)
        if values.dtype == object:
            items = values.tolist()
            for item in items:
                if isinstance(item, (bool, np.bool_)) or not isinstance(item, (int, np.integer)):
                    raise TypeError(
                        f"{name} must contain only integers, got element of type "
                        f"{type(item).__name__} ({item!r})."
                    )
            return np.array([int(item) for item in items], dtype=np.int64)
        raise TypeError(
            f"{name} must contain integers, got NumPy dtype {values.dtype}."
        )

    try:
        items_list = list(values)
    except TypeError as exc:
        raise TypeError(f"{name} must be a 1D sequence of integers.") from exc

    if len(items_list) == 0:
        return np.empty(0, dtype=np.int64)

    converted: list[int] = []
    for item in items_list:
        if isinstance(item, (list, tuple, np.ndarray)):
            raise ValueError(f"{name} must be a 1D sequence of integers.")
        if isinstance(item, (bool, np.bool_)) or not isinstance(item, (int, np.integer)):
            raise TypeError(
                f"{name} must contain only integers, got element of type "
                f"{type(item).__name__} ({item!r})."
            )
        converted.append(int(item))
    return np.array(converted, dtype=np.int64)


class NagelSchreckenbergModel:
    """Stateful Nagel-Schreckenberg single-lane circular traffic simulator.

    Maintains each vehicle's integer cell position ``x_i in [0, L - 1]``,
    integer speed ``v_i in [0, v_max_i]``, vehicle class (``0`` = fast,
    ``1`` = slow), and individual maximum speed ``v_max_i`` in parallel NumPy
    arrays ordered cyclically along the direction of travel.
    """

    def __init__(self, config: SimulationConfig) -> None:
        self.config = config
        self.road_length: int = config.road_length
        self.num_vehicles: int = config.num_vehicles
        self.actual_density: float = config.actual_density
        self.max_speed: int = config.max_speed
        self.fast_max_speed: int = config.fast_max_speed
        assert config.slow_max_speed is not None
        self.slow_max_speed: int = config.slow_max_speed
        self.slowdown_prob: float = config.slowdown_prob
        self.step_count: int = 0

        # Dedicated RNG instance (PCG64) so independent simulations never share
        # global random state.
        self._rng: np.random.Generator = np.random.default_rng(config.seed)

        (
            self._positions,
            self._speeds,
            self._vehicle_classes,
            self._vehicle_max_speeds,
        ) = self._initialize_vehicles()

    @classmethod
    def from_state(
        cls,
        road_length: int,
        max_speed: int,
        slowdown_prob: float,
        positions: Sequence[int] | np.ndarray,
        speeds: Sequence[int] | np.ndarray,
        *,
        seed: int | None = None,
        vehicle_classes: Sequence[int] | np.ndarray | None = None,
        slow_max_speed: int | None = None,
    ) -> "NagelSchreckenbergModel":
        """Construct a model directly from explicit initial positions, speeds, and classes.

        Input arrays must contain exact integers (floats and booleans are
        rejected rather than silently truncated). Input vehicles may be supplied
        in any spatial order; they are sorted internally by ascending initial
        position together with their speeds and classes to establish the cyclic
        spatial ordering invariant.
        """
        pos_arr = _as_strict_int_array("positions", positions)
        spd_arr = _as_strict_int_array("speeds", speeds)

        if pos_arr.size != spd_arr.size:
            raise ValueError(
                f"positions (len {pos_arr.size}) and speeds (len {spd_arr.size}) "
                "must have the same length."
            )

        n = int(pos_arr.size)
        validated_max_speed = _validate_int("max_speed", max_speed, minimum=1)

        if vehicle_classes is None:
            cls_arr = np.full(n, VEHICLE_CLASS_FAST, dtype=np.int64)
            n_slow = 0
        else:
            cls_arr = _as_strict_int_array("vehicle_classes", vehicle_classes)
            if cls_arr.size != n:
                raise ValueError(
                    f"vehicle_classes (len {cls_arr.size}) must match positions (len {n})."
                )
            if n > 0 and not np.all(
                (cls_arr == VEHICLE_CLASS_FAST) | (cls_arr == VEHICLE_CLASS_SLOW)
            ):
                raise ValueError(
                    f"vehicle_classes must contain only {VEHICLE_CLASS_FAST} (fast) "
                    f"or {VEHICLE_CLASS_SLOW} (slow)."
                )
            n_slow = int(np.count_nonzero(cls_arr == VEHICLE_CLASS_SLOW))

        if slow_max_speed is None:
            resolved_slow_max_speed = (
                DEFAULT_SLOW_MAX_SPEED
                if n_slow > 0
                else min(DEFAULT_SLOW_MAX_SPEED, validated_max_speed)
            )
        else:
            resolved_slow_max_speed = _validate_int(
                "slow_max_speed", slow_max_speed, minimum=1
            )

        slow_fraction = (n_slow / n) if n > 0 else 0.0

        # Validate road and model parameters through SimulationConfig.
        config = SimulationConfig.from_vehicle_count(
            road_length=road_length,
            num_vehicles=n,
            max_speed=validated_max_speed,
            slowdown_prob=slowdown_prob,
            steps=1,
            warmup_steps=0,
            seed=seed,
            slow_fraction=slow_fraction,
            slow_max_speed=resolved_slow_max_speed,
        )

        if n > 0:
            if np.any(pos_arr < 0) or np.any(pos_arr >= config.road_length):
                raise ValueError(
                    f"All positions must lie in [0, {config.road_length - 1}]."
                )
            if np.unique(pos_arr).size != n:
                raise ValueError(
                    "Initial positions must be strictly distinct (at most one vehicle per cell)."
                )

            assert config.slow_max_speed is not None
            vmax_arr = np.where(
                cls_arr == VEHICLE_CLASS_SLOW,
                config.slow_max_speed,
                config.max_speed,
            ).astype(np.int64)

            if np.any(spd_arr < 0) or np.any(spd_arr > vmax_arr):
                raise ValueError(
                    "Each vehicle's initial speed must lie in [0, v_max_i] for its class."
                )

            order = np.argsort(pos_arr, kind="stable")
            pos_arr = pos_arr[order].copy()
            spd_arr = spd_arr[order].copy()
            cls_arr = cls_arr[order].copy()
            vmax_arr = vmax_arr[order].copy()
        else:
            pos_arr = np.empty(0, dtype=np.int64)
            spd_arr = np.empty(0, dtype=np.int64)
            cls_arr = np.empty(0, dtype=np.int64)
            vmax_arr = np.empty(0, dtype=np.int64)

        model = cls.__new__(cls)
        model.config = config
        model.road_length = config.road_length
        model.num_vehicles = config.num_vehicles
        model.actual_density = config.actual_density
        model.max_speed = config.max_speed
        model.fast_max_speed = config.fast_max_speed
        assert config.slow_max_speed is not None
        model.slow_max_speed = config.slow_max_speed
        model.slowdown_prob = config.slowdown_prob
        model.step_count = 0
        model._rng = np.random.default_rng(config.seed)
        model._positions = pos_arr
        model._speeds = spd_arr
        model._vehicle_classes = cls_arr
        model._vehicle_max_speeds = vmax_arr
        return model

    def _initialize_vehicles(
        self,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Generate sorted initial positions, classes, max speeds, and speeds."""
        n = self.num_vehicles
        road_len = self.road_length

        if n == 0:
            empty = np.empty(0, dtype=np.int64)
            return empty.copy(), empty.copy(), empty.copy(), empty.copy()

        # 1. Spatial positions (sorted ascending to establish cyclic order).
        if self.config.initial_layout == "random":
            positions = np.sort(
                self._rng.choice(road_len, size=n, replace=False)
            ).astype(np.int64)
        elif self.config.initial_layout == "uniform":
            positions = ((np.arange(n, dtype=np.int64) * road_len) // n).astype(np.int64)
        elif self.config.initial_layout == "clustered":
            positions = np.arange(n, dtype=np.int64)
        else:  # pragma: no cover - guarded by SimulationConfig validation
            raise ValueError(f"Unsupported initial_layout: {self.config.initial_layout!r}")

        # 2. Vehicle class assignment (reproducible through dedicated RNG).
        #    When n_slow == 0 (homogeneous default) or n_slow == n (all slow),
        #    no RNG draws are consumed, preserving bit-for-bit Phase 1 parity.
        n_slow = self.config.num_slow_vehicles
        if n_slow == 0:
            vehicle_classes = np.full(n, VEHICLE_CLASS_FAST, dtype=np.int64)
            vehicle_max_speeds = np.full(n, self.fast_max_speed, dtype=np.int64)
        elif n_slow == n:
            vehicle_classes = np.full(n, VEHICLE_CLASS_SLOW, dtype=np.int64)
            vehicle_max_speeds = np.full(n, self.slow_max_speed, dtype=np.int64)
        else:
            vehicle_classes = np.full(n, VEHICLE_CLASS_FAST, dtype=np.int64)
            slow_indices = self._rng.choice(n, size=n_slow, replace=False)
            vehicle_classes[slow_indices] = VEHICLE_CLASS_SLOW
            vehicle_max_speeds = np.where(
                vehicle_classes == VEHICLE_CLASS_SLOW,
                self.slow_max_speed,
                self.fast_max_speed,
            ).astype(np.int64)

        # 3. Initial speeds respecting each vehicle's individual v_max_i.
        if self.config.initial_speed_mode == "zero":
            speeds = np.zeros(n, dtype=np.int64)
        elif self.config.initial_speed_mode == "random":
            eff_v_max = self.config.effective_homogeneous_max_speed
            if eff_v_max is not None:
                speeds = self._rng.integers(0, eff_v_max + 1, size=n, dtype=np.int64)
            else:
                speeds = self._rng.integers(
                    0, vehicle_max_speeds + 1, dtype=np.int64
                )
        elif self.config.initial_speed_mode == "max":
            speeds = vehicle_max_speeds.copy()
        else:  # pragma: no cover - guarded by SimulationConfig validation
            raise ValueError(
                f"Unsupported initial_speed_mode: {self.config.initial_speed_mode!r}"
            )

        return positions, speeds, vehicle_classes, vehicle_max_speeds

    @property
    def positions(self) -> np.ndarray:
        """Copy of the current vehicle cell positions (shape ``(N,)``)."""
        return self._positions.copy()

    @property
    def speeds(self) -> np.ndarray:
        """Copy of the current vehicle integer speeds (shape ``(N,)``)."""
        return self._speeds.copy()

    @property
    def vehicle_classes(self) -> np.ndarray:
        """Copy of vehicle class codes (shape ``(N,)``; 0=fast, 1=slow)."""
        return self._vehicle_classes.copy()

    @property
    def vehicle_class_names(self) -> tuple[str, ...]:
        """Readable vehicle class labels (``'fast'`` or ``'slow'``) in cyclic order."""
        return tuple(VEHICLE_CLASS_NAMES[int(code)] for code in self._vehicle_classes)

    @property
    def vehicle_max_speeds(self) -> np.ndarray:
        """Copy of individual vehicle speed limits ``v_max_i`` (shape ``(N,)``)."""
        return self._vehicle_max_speeds.copy()

    @property
    def num_slow_vehicles(self) -> int:
        """Number of slow-class vehicles currently on the road (conserved)."""
        return int(np.count_nonzero(self._vehicle_classes == VEHICLE_CLASS_SLOW))

    @property
    def num_fast_vehicles(self) -> int:
        """Number of fast-class vehicles currently on the road (conserved)."""
        return int(np.count_nonzero(self._vehicle_classes == VEHICLE_CLASS_FAST))

    @property
    def actual_slow_fraction(self) -> float:
        """Realized proportion of slow vehicles ``N_slow / N``, or ``NaN`` if ``N == 0``."""
        if self.num_vehicles == 0:
            return math.nan
        return self.num_slow_vehicles / self.num_vehicles

    @property
    def is_heterogeneous(self) -> bool:
        """True when both fast and slow vehicles exist with distinct speed limits."""
        return (
            self.num_fast_vehicles > 0
            and self.num_slow_vehicles > 0
            and self.slow_max_speed != self.fast_max_speed
        )

    def compute_gaps(self) -> np.ndarray:
        """Compute empty cells ahead of every vehicle simultaneously.

        For each vehicle ``i`` in cyclic spatial order:
            g_i = (x_{(i + 1) mod N} - x_i - 1) mod L
        """
        if self.num_vehicles == 0:
            return np.empty(0, dtype=np.int64)

        leader_positions = np.roll(self._positions, -1)
        gaps = (leader_positions - self._positions - 1) % self.road_length
        return gaps.astype(np.int64, copy=False)

    def step(self) -> StepMetrics:
        """Advance the entire traffic system by one discrete time step.

        All four Nagel-Schreckenberg rules are applied in parallel across all
        vehicles using pre-movement gaps and each vehicle's individual speed
        limit ``v_max_i``, then instantaneous metrics are computed from the
        post-update velocities (actual step displacements).
        """
        self.step_count += 1

        if self.num_vehicles == 0:
            return compute_step_metrics(
                step=self.step_count,
                speeds=self._speeds,
                road_length=self.road_length,
            )

        # Compute all leader gaps from pre-movement positions simultaneously.
        gaps = self.compute_gaps()

        # Rule 1 (Acceleration with individual speed limit): v_i <- min(v_i + 1, v_max_i)
        new_speeds = np.minimum(self._speeds + 1, self._vehicle_max_speeds)

        # Rule 2 (Collision-free braking): v_i <- min(v_i, g_i)
        new_speeds = np.minimum(new_speeds, gaps)

        # Rule 3 (Stochastic slowdown): v_i <- max(v_i - 1, 0) with probability p
        if self.slowdown_prob > 0.0:
            if self.slowdown_prob == 1.0:
                new_speeds = np.maximum(new_speeds - 1, 0)
            else:
                slowdown_mask = self._rng.random(self.num_vehicles) < self.slowdown_prob
                new_speeds = np.maximum(new_speeds - slowdown_mask.astype(np.int64), 0)

        # Rule 4 (Simultaneous movement with periodic boundary): x_i <- (x_i + v_i) mod L
        new_positions = (self._positions + new_speeds) % self.road_length

        self._speeds = new_speeds
        self._positions = new_positions

        return compute_step_metrics(
            step=self.step_count,
            speeds=self._speeds,
            road_length=self.road_length,
        )

    def to_road_grid(self) -> np.ndarray:
        """Return a 1D lattice view of length ``L`` (-1 = empty, >=0 = vehicle speed)."""
        grid = np.full(self.road_length, -1, dtype=np.int64)
        if self.num_vehicles > 0:
            grid[self._positions] = self._speeds
        return grid

    def to_class_grid(self) -> np.ndarray:
        """Return a 1D lattice view of length ``L`` (-1 = empty, 0 = fast, 1 = slow)."""
        grid = np.full(self.road_length, -1, dtype=np.int64)
        if self.num_vehicles > 0:
            grid[self._positions] = self._vehicle_classes
        return grid

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-safe snapshot of the current model state for UI visualization."""
        return sanitize_for_json(
            {
                "step": self.step_count,
                "road_length": self.road_length,
                "num_vehicles": self.num_vehicles,
                "num_fast_vehicles": self.num_fast_vehicles,
                "num_slow_vehicles": self.num_slow_vehicles,
                "actual_density": self.actual_density,
                "actual_slow_fraction": self.actual_slow_fraction,
                "is_heterogeneous": self.is_heterogeneous,
                "positions": self._positions,
                "speeds": self._speeds,
                "gaps": self.compute_gaps(),
                "vehicle_classes": self._vehicle_classes,
                "vehicle_class_names": list(self.vehicle_class_names),
                "vehicle_max_speeds": self._vehicle_max_speeds,
                "road_grid": self.to_road_grid(),
                "class_grid": self.to_class_grid(),
            }
        )


def run_simulation(
    config: SimulationConfig,
    *,
    record_space_time: bool = False,
) -> SimulationResult:
    """Execute one complete simulation (warm-up + measurement window).

    Args:
        config: Validated ``SimulationConfig`` specifying road parameters,
            vehicle-class composition, warm-up duration, measurement duration,
            and RNG seed.
        record_space_time: When ``True``, records 2D arrays of shape
            ``(config.steps, config.road_length)`` for both speeds
            (``space_time_grid``) and vehicle classes (``space_time_class_grid``)
            at every post-warm-up measurement step.

    Returns:
        A ``SimulationResult`` containing steady-state summary metrics,
        per-class mean speeds, vehicle class/limit arrays, and per-step series.
    """
    model = NagelSchreckenbergModel(config)

    # Phase A: Discard transient warm-up steps.
    for _ in range(config.warmup_steps):
        model.step()

    # Phase B: Record steady-state measurement steps.
    step_flows = np.empty(config.steps, dtype=np.float64)
    step_mean_speeds = np.empty(config.steps, dtype=np.float64)
    space_time_grid = (
        np.empty((config.steps, config.road_length), dtype=np.int64)
        if record_space_time
        else None
    )
    space_time_class_grid = (
        np.empty((config.steps, config.road_length), dtype=np.int64)
        if record_space_time
        else None
    )

    vehicle_classes = model.vehicle_classes
    fast_mask = vehicle_classes == VEHICLE_CLASS_FAST
    slow_mask = vehicle_classes == VEHICLE_CLASS_SLOW
    num_fast = int(np.count_nonzero(fast_mask))
    num_slow = int(np.count_nonzero(slow_mask))

    fast_speed_sum = 0.0
    slow_speed_sum = 0.0

    for idx in range(config.steps):
        metrics = model.step()
        step_flows[idx] = metrics.flow
        step_mean_speeds[idx] = metrics.mean_speed
        if num_fast > 0:
            fast_speed_sum += float(np.sum(model._speeds[fast_mask]))
        if num_slow > 0:
            slow_speed_sum += float(np.sum(model._speeds[slow_mask]))
        if space_time_grid is not None and space_time_class_grid is not None:
            space_time_grid[idx] = model.to_road_grid()
            space_time_class_grid[idx] = model.to_class_grid()

    mean_flow = float(np.mean(step_flows))
    flow_std = float(np.std(step_flows, ddof=0))

    if model.num_vehicles == 0:
        mean_speed = math.nan
        speed_std = math.nan
    else:
        mean_speed = float(np.mean(step_mean_speeds))
        speed_std = float(np.std(step_mean_speeds, ddof=0))

    fast_mean_speed = (
        fast_speed_sum / (num_fast * config.steps) if num_fast > 0 else math.nan
    )
    slow_mean_speed = (
        slow_speed_sum / (num_slow * config.steps) if num_slow > 0 else math.nan
    )

    return SimulationResult(
        config=config,
        num_vehicles=model.num_vehicles,
        actual_density=model.actual_density,
        mean_flow=mean_flow,
        mean_speed=mean_speed,
        flow_std=flow_std,
        speed_std=speed_std,
        step_flows=step_flows,
        step_mean_speeds=step_mean_speeds,
        final_positions=model.positions,
        final_speeds=model.speeds,
        space_time_grid=space_time_grid,
        num_fast_vehicles=num_fast,
        num_slow_vehicles=num_slow,
        actual_slow_fraction=model.actual_slow_fraction,
        vehicle_classes=vehicle_classes,
        vehicle_max_speeds=model.vehicle_max_speeds,
        fast_mean_speed=fast_mean_speed,
        slow_mean_speed=slow_mean_speed,
        space_time_class_grid=space_time_class_grid,
    )


def run_ensemble(
    config: SimulationConfig,
    num_runs: int = 10,
) -> EnsembleResult:
    """Execute ``num_runs`` independent replications and aggregate steady-state metrics.

    When ``config.seed`` is provided, child seeds are derived cleanly via
    ``np.random.SeedSequence(config.seed).spawn(num_runs)`` so every replicate
    is statistically independent yet 100% reproducible.
    """
    validated_runs = _validate_int("num_runs", num_runs, minimum=1)

    if config.seed is not None:
        seed_sequence = np.random.SeedSequence(config.seed)
        child_sequences = seed_sequence.spawn(validated_runs)
        run_seeds: tuple[int | None, ...] = tuple(
            int(child.generate_state(1, dtype=np.uint64)[0])
            for child in child_sequences
        )
    else:
        run_seeds = tuple(None for _ in range(validated_runs))

    run_flows = np.empty(validated_runs, dtype=np.float64)
    run_mean_speeds = np.empty(validated_runs, dtype=np.float64)
    run_fast_speeds = np.empty(validated_runs, dtype=np.float64)
    run_slow_speeds = np.empty(validated_runs, dtype=np.float64)

    for run_idx, run_seed in enumerate(run_seeds):
        run_config = replace(config, seed=run_seed)
        result = run_simulation(run_config, record_space_time=False)
        run_flows[run_idx] = result.mean_flow
        run_mean_speeds[run_idx] = result.mean_speed
        run_fast_speeds[run_idx] = result.fast_mean_speed
        run_slow_speeds[run_idx] = result.slow_mean_speed

    mean_flow = float(np.mean(run_flows))
    flow_std = float(np.std(run_flows, ddof=1)) if validated_runs > 1 else 0.0
    flow_sem = flow_std / math.sqrt(validated_runs)

    if config.num_vehicles == 0:
        mean_speed = math.nan
        speed_std = math.nan
        speed_sem = math.nan
    else:
        mean_speed = float(np.mean(run_mean_speeds))
        speed_std = float(np.std(run_mean_speeds, ddof=1)) if validated_runs > 1 else 0.0
        speed_sem = speed_std / math.sqrt(validated_runs)

    fast_mean_speed = (
        float(np.mean(run_fast_speeds)) if config.num_fast_vehicles > 0 else math.nan
    )
    slow_mean_speed = (
        float(np.mean(run_slow_speeds)) if config.num_slow_vehicles > 0 else math.nan
    )

    return EnsembleResult(
        config=config,
        num_runs=validated_runs,
        num_vehicles=config.num_vehicles,
        actual_density=config.actual_density,
        mean_flow=mean_flow,
        flow_std=flow_std,
        flow_sem=flow_sem,
        mean_speed=mean_speed,
        speed_std=speed_std,
        speed_sem=speed_sem,
        run_flows=run_flows,
        run_mean_speeds=run_mean_speeds,
        run_seeds=run_seeds,
        num_fast_vehicles=config.num_fast_vehicles,
        num_slow_vehicles=config.num_slow_vehicles,
        actual_slow_fraction=config.actual_slow_fraction,
        fast_mean_speed=fast_mean_speed,
        slow_mean_speed=slow_mean_speed,
    )
