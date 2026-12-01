"""Core Nagel-Schreckenberg cellular automaton traffic simulation engine.

This module implements the single-lane periodic-ring Nagel-Schreckenberg (NaSch)
model with strictly simultaneous (parallel) updates across all vehicles at each
discrete time step:

    For every vehicle i (in cyclic spatial order around the ring of length L):
        g_i = (x_{(i + 1) mod N} - x_i - 1) mod L      (empty cells ahead)
        1. Acceleration:       v_i <- min(v_i + 1, v_max)
        2. Collision braking:  v_i <- min(v_i, g_i)
        3. Random slowdown:    v_i <- max(v_i - 1, 0)  with probability p
        4. Movement:           x_i <- (x_i + v_i) mod L

Note on cyclic ordering:
    Vehicles are initialized in strictly increasing spatial order
    ``0 <= x_0 < x_1 < ... < x_{N-1} < L``. Because Rule (2) restricts each
    vehicle to move at most ``g_i`` cells (stopping at least one cell behind its
    leader's pre-update position), vehicles can never collide or overtake.
    Consequently, cyclic spatial order is an exact invariant of the dynamics:
    vehicle ``(i + 1) mod N`` is ALWAYS the immediate leader ahead of vehicle ``i``.
"""

from __future__ import annotations

import math
from typing import Sequence
import numpy as np

from traffic_sim.config import SimulationConfig
from traffic_sim.metrics import (
    EnsembleResult,
    SimulationResult,
    StepMetrics,
    compute_step_metrics,
)


class NagelSchreckenbergModel:
    """Stateful Nagel-Schreckenberg single-lane circular traffic simulator.

    The model maintains each vehicle's integer cell position ``x_i in [0, L - 1]``
    and integer velocity ``v_i in [0, v_max]`` in parallel NumPy arrays ordered
    cyclically along the direction of travel.
    """

    def __init__(self, config: SimulationConfig) -> None:
        self.config = config
        self.road_length: int = config.road_length
        self.num_vehicles: int = config.num_vehicles
        self.actual_density: float = config.actual_density
        self.max_speed: int = config.max_speed
        self.slowdown_prob: float = config.slowdown_prob
        self.step_count: int = 0

        # Dedicated RNG instance (PCG64) so independent simulations never share
        # global random state.
        self._rng: np.random.Generator = np.random.default_rng(config.seed)

        self._positions, self._speeds = self._initialize_vehicles()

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
    ) -> "NagelSchreckenbergModel":
        """Construct a model directly from explicit initial positions and speeds.

        This factory is especially useful for deterministic rule verification,
        boundary testing, and custom classroom scenarios. Input vehicles may be
        supplied in any order; they are sorted internally by ascending initial
        position to establish the cyclic spatial ordering invariant.
        """
        pos_arr = np.asarray(positions, dtype=np.int64)
        spd_arr = np.asarray(speeds, dtype=np.int64)

        if pos_arr.ndim != 1 or spd_arr.ndim != 1:
            raise ValueError("positions and speeds must be 1D sequences.")
        if pos_arr.size != spd_arr.size:
            raise ValueError(
                f"positions (len {pos_arr.size}) and speeds (len {spd_arr.size}) "
                "must have the same length."
            )

        # Validate road/model parameters through SimulationConfig.
        config = SimulationConfig.from_vehicle_count(
            road_length=road_length,
            num_vehicles=int(pos_arr.size),
            max_speed=max_speed,
            slowdown_prob=slowdown_prob,
            steps=1,
            warmup_steps=0,
            seed=seed,
        )

        if pos_arr.size > 0:
            if np.any(pos_arr < 0) or np.any(pos_arr >= road_length):
                raise ValueError(
                    f"All positions must lie in [0, {road_length - 1}]."
                )
            if np.unique(pos_arr).size != pos_arr.size:
                raise ValueError(
                    "Initial positions must be strictly distinct (at most one vehicle per cell)."
                )
            if np.any(spd_arr < 0) or np.any(spd_arr > max_speed):
                raise ValueError(f"All speeds must lie in [0, {max_speed}].")

            order = np.argsort(pos_arr, kind="stable")
            pos_arr = pos_arr[order].copy()
            spd_arr = spd_arr[order].copy()
        else:
            pos_arr = np.empty(0, dtype=np.int64)
            spd_arr = np.empty(0, dtype=np.int64)

        model = cls.__new__(cls)
        model.config = config
        model.road_length = config.road_length
        model.num_vehicles = config.num_vehicles
        model.actual_density = config.actual_density
        model.max_speed = config.max_speed
        model.slowdown_prob = config.slowdown_prob
        model.step_count = 0
        model._rng = np.random.default_rng(config.seed)
        model._positions = pos_arr
        model._speeds = spd_arr
        return model

    def _initialize_vehicles(self) -> tuple[np.ndarray, np.ndarray]:
        """Generate sorted initial positions and initial speeds."""
        n = self.num_vehicles
        road_len = self.road_length

        if n == 0:
            return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int64)

        if self.config.initial_layout == "random":
            # Choose N distinct cells uniformly without replacement, then sort
            # ascending so cyclic order x_0 < x_1 < ... < x_{N-1} holds.
            positions = np.sort(
                self._rng.choice(road_len, size=n, replace=False)
            ).astype(np.int64)
        elif self.config.initial_layout == "uniform":
            # Maximally spaced distinct integers in [0, L - 1].
            positions = ((np.arange(n, dtype=np.int64) * road_len) // n).astype(np.int64)
        elif self.config.initial_layout == "clustered":
            # Bumper-to-bumper platoon occupying cells 0, 1, ..., N - 1.
            positions = np.arange(n, dtype=np.int64)
        else:  # pragma: no cover - guarded by SimulationConfig validation
            raise ValueError(f"Unsupported initial_layout: {self.config.initial_layout!r}")

        if self.config.initial_speed_mode == "zero":
            speeds = np.zeros(n, dtype=np.int64)
        elif self.config.initial_speed_mode == "random":
            speeds = self._rng.integers(
                0, self.max_speed + 1, size=n, dtype=np.int64
            )
        elif self.config.initial_speed_mode == "max":
            speeds = np.full(n, self.max_speed, dtype=np.int64)
        else:  # pragma: no cover - guarded by SimulationConfig validation
            raise ValueError(
                f"Unsupported initial_speed_mode: {self.config.initial_speed_mode!r}"
            )

        return positions, speeds

    @property
    def positions(self) -> np.ndarray:
        """Copy of the current vehicle cell positions (shape ``(N,)``)."""
        return self._positions.copy()

    @property
    def speeds(self) -> np.ndarray:
        """Copy of the current vehicle integer speeds (shape ``(N,)``)."""
        return self._speeds.copy()

    def compute_gaps(self) -> np.ndarray:
        """Compute empty cells ahead of every vehicle simultaneously.

        For each vehicle ``i`` in cyclic spatial order:
            g_i = (x_{(i + 1) mod N} - x_i - 1) mod L

        Notes:
            - Python/NumPy modulo ``% L`` always returns the least non-negative
              residue in ``{0, 1, ..., L - 1}``.
            - For ``N == 1``, ``np.roll(x, -1)`` equals ``x``, giving
              ``g_0 = (-1) mod L = L - 1``, the number of empty cells ahead of
              the lone vehicle around the ring.
            - For ``N == 0``, returns an empty ``int64`` array.
        """
        if self.num_vehicles == 0:
            return np.empty(0, dtype=np.int64)

        leader_positions = np.roll(self._positions, -1)
        gaps = (leader_positions - self._positions - 1) % self.road_length
        return gaps.astype(np.int64, copy=False)

    def step(self) -> StepMetrics:
        """Advance the entire traffic system by one discrete time step.

        All four Nagel-Schreckenberg rules are applied in parallel across all
        vehicles using pre-movement gaps, then instantaneous metrics are
        computed from the post-update velocities (actual step displacements).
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

        # Rule 1 (Acceleration): v_i <- min(v_i + 1, v_max)
        new_speeds = np.minimum(self._speeds + 1, self.max_speed)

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


def run_simulation(
    config: SimulationConfig,
    *,
    record_space_time: bool = False,
) -> SimulationResult:
    """Execute one complete simulation (warm-up + measurement window).

    Args:
        config: Validated ``SimulationConfig`` specifying road parameters,
            warm-up duration, measurement duration, and RNG seed.
        record_space_time: When ``True``, records a 2D array of shape
            ``(config.steps, config.road_length)`` containing the road lattice
            at every post-warm-up measurement step (``-1`` for empty cells,
            integer speed ``0..v_max`` for occupied cells).

    Returns:
        A ``SimulationResult`` containing steady-state summary metrics and the
        per-step measurement time series.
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

    for idx in range(config.steps):
        metrics = model.step()
        step_flows[idx] = metrics.flow
        step_mean_speeds[idx] = metrics.mean_speed
        if space_time_grid is not None:
            space_time_grid[idx] = model.to_road_grid()

    mean_flow = float(np.mean(step_flows))
    flow_std = float(np.std(step_flows, ddof=0))

    if model.num_vehicles == 0:
        mean_speed = math.nan
        speed_std = math.nan
    else:
        mean_speed = float(np.mean(step_mean_speeds))
        speed_std = float(np.std(step_mean_speeds, ddof=0))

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
    if isinstance(num_runs, bool) or not isinstance(num_runs, int) or num_runs < 1:
        raise ValueError(f"num_runs must be an integer >= 1, got {num_runs!r}.")

    if config.seed is not None:
        seed_sequence = np.random.SeedSequence(config.seed)
        child_sequences = seed_sequence.spawn(num_runs)
        run_seeds: tuple[int | None, ...] = tuple(
            int(child.generate_state(1, dtype=np.uint64)[0])
            for child in child_sequences
        )
    else:
        run_seeds = tuple(None for _ in range(num_runs))

    run_flows = np.empty(num_runs, dtype=np.float64)
    run_mean_speeds = np.empty(num_runs, dtype=np.float64)

    for run_idx, run_seed in enumerate(run_seeds):
        run_config = SimulationConfig(
            road_length=config.road_length,
            density=config.density,
            max_speed=config.max_speed,
            slowdown_prob=config.slowdown_prob,
            steps=config.steps,
            warmup_steps=config.warmup_steps,
            seed=run_seed,
            initial_layout=config.initial_layout,
            initial_speed_mode=config.initial_speed_mode,
        )
        result = run_simulation(run_config, record_space_time=False)
        run_flows[run_idx] = result.mean_flow
        run_mean_speeds[run_idx] = result.mean_speed

    mean_flow = float(np.mean(run_flows))
    flow_std = float(np.std(run_flows, ddof=1)) if num_runs > 1 else 0.0
    flow_sem = flow_std / math.sqrt(num_runs)

    if config.num_vehicles == 0:
        mean_speed = math.nan
        speed_std = math.nan
        speed_sem = math.nan
    else:
        mean_speed = float(np.mean(run_mean_speeds))
        speed_std = float(np.std(run_mean_speeds, ddof=1)) if num_runs > 1 else 0.0
        speed_sem = speed_std / math.sqrt(num_runs)

    return EnsembleResult(
        config=config,
        num_runs=num_runs,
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
    )
