"""Background experiment orchestration, resource guards, and export for Phase 3.

All simulations execute strictly through ``traffic_sim`` (never duplicated in JS).
Features:
- Experiment A: Fundamental diagram (density sweep across multiple slowdown probabilities)
- Experiment B: Slow-vehicle impact (slow proportion sweep from 0% to 100%)
- Experiment C: Parameter sensitivity (max_speed, slowdown_prob, or road_length)
- Verification: Homogeneous deterministic (p=0) comparison against Eq. (6)
- Background worker thread with per-replicate progress and cooperative cancellation
- Resource and memory limits sized for M1 MacBook Air (8 GB RAM) and ordinary laptops
- Complete configuration provenance, exact decimal-string seeds, and CSV/JSON export
"""

from __future__ import annotations

from collections import OrderedDict
import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
import io
import math
import threading
import time
from typing import Any
import uuid
import numpy as np

from traffic_sim import (
    SimulationConfig,
    deterministic_critical_density,
    deterministic_exact_flow,
    deterministic_exact_mean_speed,
    run_simulation,
    sanitize_for_json,
    to_json,
)
from web.session import (
    format_seed_for_json,
    format_seed_list_for_json,
    parse_seed,
)

# Computational & memory limits (M1 MacBook Air 8 GB / ordinary Linux laptop).
MIN_EXP_ROAD_LENGTH: int = 10
MAX_EXP_ROAD_LENGTH: int = 1000
MIN_EXP_SPEED: int = 1
MAX_EXP_SPEED: int = 15
MAX_EXP_WARMUP: int = 5000
MIN_EXP_STEPS: int = 10
MAX_EXP_STEPS: int = 5000
MIN_EXP_RUNS: int = 1
MAX_EXP_RUNS: int = 50
MIN_EXP_POINTS: int = 2
MAX_EXP_POINTS: int = 25
MAX_EXP_CURVES: int = 4
MAX_TOTAL_SIM_STEPS: int = 2_500_000
MAX_STORED_JOBS: int = 8

VERIFICATION_TOLERANCE: float = 1e-10


def get_experiment_limits() -> dict[str, int]:
    """Return all computational and memory limits for UI display and tests."""
    return {
        "min_road_length": MIN_EXP_ROAD_LENGTH,
        "max_road_length": MAX_EXP_ROAD_LENGTH,
        "min_speed": MIN_EXP_SPEED,
        "max_speed": MAX_EXP_SPEED,
        "max_warmup_steps": MAX_EXP_WARMUP,
        "min_measurement_steps": MIN_EXP_STEPS,
        "max_measurement_steps": MAX_EXP_STEPS,
        "min_runs": MIN_EXP_RUNS,
        "max_runs": MAX_EXP_RUNS,
        "min_points": MIN_EXP_POINTS,
        "max_points": MAX_EXP_POINTS,
        "max_curves": MAX_EXP_CURVES,
        "max_total_sim_steps": MAX_TOTAL_SIM_STEPS,
        "max_stored_jobs": MAX_STORED_JOBS,
    }


def _parse_int(payload: dict[str, Any], key: str, default: int, minimum: int, maximum: int) -> int:
    raw = payload.get(key, default)
    if isinstance(raw, bool):
        raise ValueError(f"{key} must be an integer, not a boolean.")
    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped == "" or "." in stripped or "e" in stripped.lower():
            raise ValueError(f"{key} must be an integer, got {raw!r}.")
        try:
            value = int(stripped)
        except ValueError as exc:
            raise ValueError(f"{key} must be an integer, got {raw!r}.") from exc
    elif isinstance(raw, int):
        value = raw
    else:
        raise ValueError(f"{key} must be an integer, got {type(raw).__name__}.")

    if value < minimum or value > maximum:
        raise ValueError(f"{key} must be between {minimum} and {maximum}, got {value}.")
    return value


def _parse_float(payload: dict[str, Any], key: str, default: float, minimum: float, maximum: float) -> float:
    raw = payload.get(key, default)
    if isinstance(raw, bool):
        raise ValueError(f"{key} must be a real number, not a boolean.")
    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped == "":
            raise ValueError(f"{key} cannot be empty.")
        try:
            value = float(stripped)
        except ValueError as exc:
            raise ValueError(f"{key} must be a real number, got {raw!r}.") from exc
    elif isinstance(raw, (int, float)):
        value = float(raw)
    else:
        raise ValueError(f"{key} must be a real number, got {type(raw).__name__}.")

    if not math.isfinite(value):
        raise ValueError(f"{key} must be finite, got {raw!r}.")
    if value < minimum or value > maximum:
        raise ValueError(f"{key} must be between {minimum} and {maximum}, got {value}.")
    return value


def _parse_number_list(
    raw: Any,
    name: str,
    *,
    as_int: bool,
    minimum: float,
    maximum: float,
    min_len: int,
    max_len: int,
) -> list[int] | list[float]:
    if isinstance(raw, str):
        items_raw: list[Any] = [part.strip() for part in raw.split(",") if part.strip() != ""]
    elif isinstance(raw, (list, tuple)):
        items_raw = list(raw)
    else:
        raise ValueError(f"{name} must be a list or comma-separated string of numbers.")

    if len(items_raw) < min_len or len(items_raw) > max_len:
        raise ValueError(
            f"{name} must contain between {min_len} and {max_len} values, "
            f"got {len(items_raw)}."
        )

    parsed_int: list[int] = []
    parsed_float: list[float] = []
    for item in items_raw:
        if isinstance(item, bool):
            raise ValueError(f"{name} cannot contain booleans.")
        if as_int:
            if isinstance(item, str):
                if "." in item or "e" in item.lower():
                    raise ValueError(f"{name} values must be integers, got {item!r}.")
                try:
                    val_i = int(item)
                except ValueError as exc:
                    raise ValueError(f"{name} values must be integers, got {item!r}.") from exc
            elif isinstance(item, int):
                val_i = item
            else:
                raise ValueError(f"{name} values must be integers, got {item!r}.")
            if val_i < minimum or val_i > maximum:
                raise ValueError(
                    f"{name} value {val_i} out of allowed range [{int(minimum)}, {int(maximum)}]."
                )
            parsed_int.append(val_i)
        else:
            try:
                val_f = float(item)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{name} values must be real numbers, got {item!r}.") from exc
            if not math.isfinite(val_f):
                raise ValueError(f"{name} values must be finite, got {item!r}.")
            if val_f < minimum or val_f > maximum:
                raise ValueError(
                    f"{name} value {val_f} out of allowed range [{minimum}, {maximum}]."
                )
            parsed_float.append(val_f)

    if as_int:
        # Preserve ascending unique order cleanly without silent drops: reject duplicates.
        if len(set(parsed_int)) != len(parsed_int):
            raise ValueError(f"{name} must not contain duplicate values.")
        return sorted(parsed_int)
    if len({round(v, 10) for v in parsed_float}) != len(parsed_float):
        raise ValueError(f"{name} must not contain duplicate values.")
    return sorted(parsed_float)


def _check_work_budget(num_conditions: int, num_runs: int, warmup_steps: int, steps: int) -> int:
    total_sim_steps = num_conditions * num_runs * (warmup_steps + steps)
    if total_sim_steps > MAX_TOTAL_SIM_STEPS:
        raise ValueError(
            f"Requested workload ({total_sim_steps:,} total simulation steps) exceeds "
            f"the safety limit of {MAX_TOTAL_SIM_STEPS:,} steps. Reduce grid points, "
            f"repetitions, warm-up steps, or measurement steps."
        )
    return total_sim_steps


def parse_experiment_request(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate an Experiment A, B, or C request and normalize its spec."""
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")

    exp_type = payload.get("experiment_type")
    if exp_type not in ("fundamental_diagram", "slow_vehicle_impact", "parameter_sensitivity"):
        raise ValueError(
            "experiment_type must be one of 'fundamental_diagram', "
            "'slow_vehicle_impact', or 'parameter_sensitivity'."
        )

    warmup_steps = _parse_int(payload, "warmup_steps", 200, 0, MAX_EXP_WARMUP)
    steps = _parse_int(payload, "steps", 300, MIN_EXP_STEPS, MAX_EXP_STEPS)
    num_runs = _parse_int(payload, "num_runs", 10, MIN_EXP_RUNS, MAX_EXP_RUNS)
    seed = parse_seed(payload.get("seed", 2026))
    if seed is None:
        seed = 2026
    initial_layout = str(payload.get("initial_layout", "random"))
    initial_speed_mode = str(payload.get("initial_speed_mode", "zero"))

    if exp_type == "fundamental_diagram":
        road_length = _parse_int(payload, "road_length", 120, MIN_EXP_ROAD_LENGTH, MAX_EXP_ROAD_LENGTH)
        max_speed = _parse_int(payload, "max_speed", 5, MIN_EXP_SPEED, MAX_EXP_SPEED)
        slow_fraction = _parse_float(payload, "slow_fraction", 0.0, 0.0, 1.0)
        raw_slow_max = payload.get("slow_max_speed")
        slow_max_speed = (
            None
            if raw_slow_max is None or (isinstance(raw_slow_max, str) and raw_slow_max.strip() == "")
            else _parse_int(payload, "slow_max_speed", 3, MIN_EXP_SPEED, MAX_EXP_SPEED)
        )
        # Validate consistency via SimulationConfig.
        probe_cfg = SimulationConfig(
            road_length=road_length,
            density=0.2,
            max_speed=max_speed,
            slow_max_speed=slow_max_speed,
            slow_fraction=slow_fraction,
            slowdown_prob=0.0,
            warmup_steps=warmup_steps,
            steps=steps,
            seed=seed,
            initial_layout=initial_layout,  # type: ignore[arg-type]
            initial_speed_mode=initial_speed_mode,  # type: ignore[arg-type]
        )

        densities = _parse_number_list(
            payload.get("densities", [0.0, 0.05, 0.10, 0.15, 0.20, 0.30, 0.40, 0.55, 0.70, 0.85, 1.0]),
            "densities",
            as_int=False,
            minimum=0.0,
            maximum=1.0,
            min_len=MIN_EXP_POINTS,
            max_len=MAX_EXP_POINTS,
        )
        slowdown_probs = _parse_number_list(
            payload.get("slowdown_probs", [0.0, 0.2, 0.4]),
            "slowdown_probs",
            as_int=False,
            minimum=0.0,
            maximum=1.0,
            min_len=1,
            max_len=MAX_EXP_CURVES,
        )
        total_sim_steps = _check_work_budget(
            len(densities) * len(slowdown_probs), num_runs, warmup_steps, steps
        )
        return {
            "experiment_type": exp_type,
            "road_length": road_length,
            "max_speed": max_speed,
            "slow_max_speed": probe_cfg.slow_max_speed,
            "slow_fraction": slow_fraction,
            "effective_homogeneous_max_speed": probe_cfg.effective_homogeneous_max_speed,
            "densities": densities,
            "slowdown_probs": slowdown_probs,
            "warmup_steps": warmup_steps,
            "steps": steps,
            "num_runs": num_runs,
            "seed": seed,
            "initial_layout": initial_layout,
            "initial_speed_mode": initial_speed_mode,
            "total_conditions": len(densities) * len(slowdown_probs),
            "total_units": len(densities) * len(slowdown_probs) * num_runs,
            "total_sim_steps": total_sim_steps,
        }

    if exp_type == "slow_vehicle_impact":
        road_length = _parse_int(payload, "road_length", 200, MIN_EXP_ROAD_LENGTH, MAX_EXP_ROAD_LENGTH)
        density = _parse_float(payload, "density", 0.15, 0.0, 1.0)
        max_speed = _parse_int(payload, "max_speed", 5, MIN_EXP_SPEED, MAX_EXP_SPEED)
        slow_max_speed = _parse_int(payload, "slow_max_speed", 3, MIN_EXP_SPEED, MAX_EXP_SPEED)
        slowdown_prob = _parse_float(payload, "slowdown_prob", 0.30, 0.0, 1.0)
        probe_cfg = SimulationConfig(
            road_length=road_length,
            density=density,
            max_speed=max_speed,
            slow_max_speed=slow_max_speed,
            slow_fraction=0.5,
            slowdown_prob=slowdown_prob,
            warmup_steps=warmup_steps,
            steps=steps,
            seed=seed,
            initial_layout=initial_layout,  # type: ignore[arg-type]
            initial_speed_mode=initial_speed_mode,  # type: ignore[arg-type]
        )
        slow_fractions = _parse_number_list(
            payload.get("slow_fractions", [0.0, 0.10, 0.25, 0.50, 0.75, 1.0]),
            "slow_fractions",
            as_int=False,
            minimum=0.0,
            maximum=1.0,
            min_len=MIN_EXP_POINTS,
            max_len=MAX_EXP_POINTS,
        )
        total_sim_steps = _check_work_budget(len(slow_fractions), num_runs, warmup_steps, steps)
        return {
            "experiment_type": exp_type,
            "road_length": road_length,
            "density": density,
            "actual_density": probe_cfg.actual_density,
            "num_vehicles": probe_cfg.num_vehicles,
            "max_speed": max_speed,
            "slow_max_speed": slow_max_speed,
            "slowdown_prob": slowdown_prob,
            "slow_fractions": slow_fractions,
            "warmup_steps": warmup_steps,
            "steps": steps,
            "num_runs": num_runs,
            "seed": seed,
            "initial_layout": initial_layout,
            "initial_speed_mode": initial_speed_mode,
            "total_conditions": len(slow_fractions),
            "total_units": len(slow_fractions) * num_runs,
            "total_sim_steps": total_sim_steps,
        }

    # Experiment C: parameter_sensitivity
    sweep_parameter = payload.get("sweep_parameter", "slowdown_prob")
    if sweep_parameter not in ("max_speed", "slowdown_prob", "road_length"):
        raise ValueError(
            "sweep_parameter must be one of 'max_speed', 'slowdown_prob', or 'road_length'."
        )

    road_length = _parse_int(payload, "road_length", 150, MIN_EXP_ROAD_LENGTH, MAX_EXP_ROAD_LENGTH)
    density = _parse_float(payload, "density", 0.20, 0.0, 1.0)
    max_speed = _parse_int(payload, "max_speed", 5, MIN_EXP_SPEED, MAX_EXP_SPEED)
    slow_fraction = _parse_float(payload, "slow_fraction", 0.0, 0.0, 1.0)
    raw_slow_max = payload.get("slow_max_speed")
    slow_max_speed = (
        None
        if raw_slow_max is None or (isinstance(raw_slow_max, str) and raw_slow_max.strip() == "")
        else _parse_int(payload, "slow_max_speed", 3, MIN_EXP_SPEED, MAX_EXP_SPEED)
    )
    slowdown_prob = _parse_float(payload, "slowdown_prob", 0.30, 0.0, 1.0)

    if sweep_parameter == "max_speed":
        sweep_values = _parse_number_list(
            payload.get("sweep_values", [1, 2, 3, 4, 5, 6, 7]),
            "sweep_values",
            as_int=True,
            minimum=MIN_EXP_SPEED,
            maximum=MAX_EXP_SPEED,
            min_len=MIN_EXP_POINTS,
            max_len=MAX_EXP_POINTS,
        )
    elif sweep_parameter == "slowdown_prob":
        sweep_values = _parse_number_list(
            payload.get("sweep_values", [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]),
            "sweep_values",
            as_int=False,
            minimum=0.0,
            maximum=1.0,
            min_len=MIN_EXP_POINTS,
            max_len=MAX_EXP_POINTS,
        )
    else:  # road_length
        sweep_values = _parse_number_list(
            payload.get("sweep_values", [50, 100, 150, 200, 300, 500]),
            "sweep_values",
            as_int=True,
            minimum=MIN_EXP_ROAD_LENGTH,
            maximum=MAX_EXP_ROAD_LENGTH,
            min_len=MIN_EXP_POINTS,
            max_len=MAX_EXP_POINTS,
        )

    # Validate every swept configuration upfront so errors fail cleanly before launch.
    for val in sweep_values:
        SimulationConfig(
            road_length=int(val) if sweep_parameter == "road_length" else road_length,
            density=density,
            max_speed=int(val) if sweep_parameter == "max_speed" else max_speed,
            slow_max_speed=slow_max_speed,
            slow_fraction=slow_fraction,
            slowdown_prob=float(val) if sweep_parameter == "slowdown_prob" else slowdown_prob,
            warmup_steps=warmup_steps,
            steps=steps,
            seed=seed,
            initial_layout=initial_layout,  # type: ignore[arg-type]
            initial_speed_mode=initial_speed_mode,  # type: ignore[arg-type]
        )

    total_sim_steps = _check_work_budget(len(sweep_values), num_runs, warmup_steps, steps)
    return {
        "experiment_type": exp_type,
        "sweep_parameter": sweep_parameter,
        "sweep_values": sweep_values,
        "road_length": road_length,
        "density": density,
        "max_speed": max_speed,
        "slow_max_speed": slow_max_speed,
        "slow_fraction": slow_fraction,
        "slowdown_prob": slowdown_prob,
        "warmup_steps": warmup_steps,
        "steps": steps,
        "num_runs": num_runs,
        "seed": seed,
        "initial_layout": initial_layout,
        "initial_speed_mode": initial_speed_mode,
        "total_conditions": len(sweep_values),
        "total_units": len(sweep_values) * num_runs,
        "total_sim_steps": total_sim_steps,
    }


def parse_verification_request(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate a deterministic homogeneous verification request."""
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")

    road_length = _parse_int(payload, "road_length", 120, MIN_EXP_ROAD_LENGTH, MAX_EXP_ROAD_LENGTH)
    max_speed = _parse_int(payload, "max_speed", 5, MIN_EXP_SPEED, MAX_EXP_SPEED)
    warmup_steps = _parse_int(payload, "warmup_steps", 2 * road_length, 0, MAX_EXP_WARMUP)
    steps = _parse_int(payload, "steps", 100, MIN_EXP_STEPS, MAX_EXP_STEPS)
    seed = parse_seed(payload.get("seed", 42))
    if seed is None:
        seed = 42
    initial_layout = str(payload.get("initial_layout", "random"))
    initial_speed_mode = str(payload.get("initial_speed_mode", "zero"))

    rho_c = deterministic_critical_density(max_speed)
    default_densities = sorted(
        {0.0, 0.05, 0.10, round(rho_c, 6), 0.25, 0.40, 0.60, 0.80, 1.0}
    )
    densities = _parse_number_list(
        payload.get("densities", default_densities),
        "densities",
        as_int=False,
        minimum=0.0,
        maximum=1.0,
        min_len=MIN_EXP_POINTS,
        max_len=MAX_EXP_POINTS,
    )
    # Validate layout & speed mode cleanly.
    SimulationConfig(
        road_length=road_length,
        density=0.2,
        max_speed=max_speed,
        slowdown_prob=0.0,
        warmup_steps=warmup_steps,
        steps=steps,
        seed=seed,
        initial_layout=initial_layout,  # type: ignore[arg-type]
        initial_speed_mode=initial_speed_mode,  # type: ignore[arg-type]
    )
    total_sim_steps = _check_work_budget(len(densities), 1, warmup_steps, steps)
    return {
        "experiment_type": "verification",
        "road_length": road_length,
        "max_speed": max_speed,
        "slowdown_prob": 0.0,
        "slow_fraction": 0.0,
        "densities": densities,
        "warmup_steps": warmup_steps,
        "steps": steps,
        "num_runs": 1,
        "seed": seed,
        "initial_layout": initial_layout,
        "initial_speed_mode": initial_speed_mode,
        "total_conditions": len(densities),
        "total_units": len(densities),
        "total_sim_steps": total_sim_steps,
    }


@dataclass
class ExperimentJob:
    """State container for a background experiment or verification job."""

    job_id: str
    experiment_type: str
    spec: dict[str, Any]
    status: str = "queued"  # queued | running | completed | cancelled | failed
    completed_units: int = 0
    total_units: int = 1
    current_stage: str = "Queued"
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    started_at: float | None = None
    finished_at: float | None = None
    error: str | None = None
    result: dict[str, Any] | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def to_status_dict(self) -> dict[str, Any]:
        elapsed = None
        if self.started_at is not None:
            end = self.finished_at if self.finished_at is not None else time.monotonic()
            elapsed = round(end - self.started_at, 3)

        pct = (
            round(100.0 * self.completed_units / self.total_units, 1)
            if self.total_units > 0
            else 100.0
        )
        return sanitize_for_json(
            {
                "job_id": self.job_id,
                "experiment_type": self.experiment_type,
                "status": self.status,
                "completed_units": self.completed_units,
                "total_units": self.total_units,
                "progress_percent": pct,
                "current_stage": self.current_stage,
                "created_at": self.created_at,
                "elapsed_seconds": elapsed,
                "error": self.error,
                "result": self.result if self.status == "completed" else None,
            }
        )


def _run_cancellable_ensemble(
    base_cfg: SimulationConfig,
    num_runs: int,
    job: ExperimentJob,
    lock: threading.RLock,
    stage_label: str,
) -> dict[str, Any] | None:
    """Execute ``num_runs`` independent replications while supporting cancellation.

    Produces mathematically identical results to ``traffic_sim.run_ensemble``
    by using the exact same ``SeedSequence(base_cfg.seed).spawn(num_runs)``
    protocol and ``ddof=1`` across-run statistics.
    """
    assert base_cfg.seed is not None
    seed_seq = np.random.SeedSequence(base_cfg.seed)
    child_seeds = [
        int(child.generate_state(1, dtype=np.uint64)[0])
        for child in seed_seq.spawn(num_runs)
    ]

    run_flows = np.empty(num_runs, dtype=np.float64)
    run_speeds = np.empty(num_runs, dtype=np.float64)
    run_fast_speeds = np.empty(num_runs, dtype=np.float64)
    run_slow_speeds = np.empty(num_runs, dtype=np.float64)

    for idx, child_seed in enumerate(child_seeds):
        if job.cancel_event.is_set():
            return None
        with lock:
            job.current_stage = f"{stage_label} (run {idx + 1}/{num_runs})"
        run_cfg = SimulationConfig(
            road_length=base_cfg.road_length,
            density=base_cfg.density,
            max_speed=base_cfg.max_speed,
            slow_max_speed=base_cfg.slow_max_speed,
            slow_fraction=base_cfg.slow_fraction,
            slowdown_prob=base_cfg.slowdown_prob,
            warmup_steps=base_cfg.warmup_steps,
            steps=base_cfg.steps,
            seed=child_seed,
            initial_layout=base_cfg.initial_layout,
            initial_speed_mode=base_cfg.initial_speed_mode,
        )
        res = run_simulation(run_cfg, record_space_time=False)
        run_flows[idx] = res.mean_flow
        run_speeds[idx] = res.mean_speed
        run_fast_speeds[idx] = res.fast_mean_speed
        run_slow_speeds[idx] = res.slow_mean_speed
        with lock:
            job.completed_units += 1

    mean_flow = float(np.mean(run_flows))
    flow_std = float(np.std(run_flows, ddof=1)) if num_runs > 1 else 0.0
    flow_sem = flow_std / math.sqrt(num_runs)

    if base_cfg.num_vehicles == 0:
        mean_speed = math.nan
        speed_std = math.nan
        speed_sem = math.nan
    else:
        mean_speed = float(np.mean(run_speeds))
        speed_std = float(np.std(run_speeds, ddof=1)) if num_runs > 1 else 0.0
        speed_sem = speed_std / math.sqrt(num_runs)

    fast_mean_speed = (
        float(np.mean(run_fast_speeds)) if base_cfg.num_fast_vehicles > 0 else math.nan
    )
    slow_mean_speed = (
        float(np.mean(run_slow_speeds)) if base_cfg.num_slow_vehicles > 0 else math.nan
    )

    return {
        "num_vehicles": base_cfg.num_vehicles,
        "num_fast_vehicles": base_cfg.num_fast_vehicles,
        "num_slow_vehicles": base_cfg.num_slow_vehicles,
        "actual_density": base_cfg.actual_density,
        "actual_slow_fraction": base_cfg.actual_slow_fraction,
        "mean_flow": mean_flow,
        "flow_std": flow_std,
        "flow_sem": flow_sem,
        "mean_speed": mean_speed,
        "speed_std": speed_std,
        "speed_sem": speed_sem,
        "fast_mean_speed": fast_mean_speed,
        "slow_mean_speed": slow_mean_speed,
        "run_seeds": format_seed_list_for_json(child_seeds),
    }


class ExperimentManager:
    """Manages bounded background scientific experiment and verification jobs."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._jobs: OrderedDict[str, ExperimentJob] = OrderedDict()

    def _prune_old_jobs(self) -> None:
        while len(self._jobs) > MAX_STORED_JOBS:
            oldest_key = next(
                (k for k, j in self._jobs.items() if j.status not in ("queued", "running")),
                None,
            )
            if oldest_key is None:
                break
            del self._jobs[oldest_key]

    def has_active_job(self) -> bool:
        with self._lock:
            return any(j.status in ("queued", "running") for j in self._jobs.values())

    def start_experiment(self, payload: dict[str, Any], *, wait: bool = False) -> ExperimentJob:
        spec = parse_experiment_request(payload)
        with self._lock:
            if self.has_active_job():
                raise RuntimeError(
                    "Another experiment is already running. Wait for completion or cancel it first."
                )
            job_id = uuid.uuid4().hex[:12]
            job = ExperimentJob(
                job_id=job_id,
                experiment_type=spec["experiment_type"],
                spec=spec,
                status="queued",
                total_units=spec["total_units"],
            )
            self._jobs[job_id] = job
            self._prune_old_jobs()

        if wait:
            self._execute_job(job)
        else:
            worker = threading.Thread(
                target=self._execute_job,
                args=(job,),
                name=f"traffic-exp-{job_id}",
                daemon=True,
            )
            worker.start()
        return job

    def run_verification(self, payload: dict[str, Any]) -> ExperimentJob:
        """Execute deterministic homogeneous verification and store it for export/plotting."""
        spec = parse_verification_request(payload)
        with self._lock:
            job_id = uuid.uuid4().hex[:12]
            job = ExperimentJob(
                job_id=job_id,
                experiment_type="verification",
                spec=spec,
                status="running",
                total_units=spec["total_units"],
                started_at=time.monotonic(),
                current_stage="Running deterministic verification",
            )
            self._jobs[job_id] = job
            self._prune_old_jobs()

        self._execute_verification(job)
        return job

    def get_job(self, job_id: str) -> ExperimentJob | None:
        with self._lock:
            return self._jobs.get(job_id)

    def cancel_job(self, job_id: str) -> ExperimentJob | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.status in ("queued", "running"):
                job.cancel_event.set()
                job.current_stage = "Cancelling..."
            return job

    def _execute_job(self, job: ExperimentJob) -> None:
        with self._lock:
            job.status = "running"
            job.started_at = time.monotonic()

        try:
            exp_type = job.experiment_type
            if exp_type == "fundamental_diagram":
                result = self._run_fundamental_diagram(job)
            elif exp_type == "slow_vehicle_impact":
                result = self._run_slow_vehicle_impact(job)
            elif exp_type == "parameter_sensitivity":
                result = self._run_parameter_sensitivity(job)
            else:  # pragma: no cover
                raise ValueError(f"Unsupported experiment type: {exp_type!r}")

            with self._lock:
                job.finished_at = time.monotonic()
                if result is None or job.cancel_event.is_set():
                    job.status = "cancelled"
                    job.current_stage = "Cancelled by user"
                    job.result = None
                else:
                    job.status = "completed"
                    job.current_stage = "Completed"
                    job.result = sanitize_for_json(result)
        except Exception as exc:  # pragma: no cover - defensive guard
            with self._lock:
                job.finished_at = time.monotonic()
                job.status = "failed"
                job.error = str(exc)
                job.current_stage = "Failed"

    def _run_fundamental_diagram(self, job: ExperimentJob) -> dict[str, Any] | None:
        spec = job.spec
        densities = spec["densities"]
        slowdown_probs = spec["slowdown_probs"]
        num_runs = spec["num_runs"]

        total_conditions = len(slowdown_probs) * len(densities)
        cond_seeds = [
            int(child.generate_state(1, dtype=np.uint64)[0])
            for child in np.random.SeedSequence(spec["seed"]).spawn(total_conditions)
        ]

        rows: list[dict[str, Any]] = []
        cond_idx = 0
        for p_val in slowdown_probs:
            for target_rho in densities:
                if job.cancel_event.is_set():
                    return None
                cond_seed = cond_seeds[cond_idx]
                cond_idx += 1
                cfg = SimulationConfig(
                    road_length=spec["road_length"],
                    density=target_rho,
                    max_speed=spec["max_speed"],
                    slow_max_speed=spec["slow_max_speed"],
                    slow_fraction=spec["slow_fraction"],
                    slowdown_prob=p_val,
                    warmup_steps=spec["warmup_steps"],
                    steps=spec["steps"],
                    seed=cond_seed,
                    initial_layout=spec["initial_layout"],
                    initial_speed_mode=spec["initial_speed_mode"],
                )
                stats = _run_cancellable_ensemble(
                    cfg,
                    num_runs,
                    job,
                    self._lock,
                    stage_label=f"p={p_val:.2f}, rho={cfg.actual_density:.3f}",
                )
                if stats is None:
                    return None
                rows.append(
                    {
                        "slowdown_prob": p_val,
                        "target_density": target_rho,
                        **stats,
                    }
                )

        config_out = dict(spec)
        config_out["seed"] = format_seed_for_json(spec["seed"])
        config_out["seed_str"] = str(spec["seed"])
        return {
            "experiment_type": "fundamental_diagram",
            "config": config_out,
            "plots": ["flow_density", "speed_density"],
            "rows": rows,
            "scientific_note": (
                "Preliminary ensemble experiment computed directly by the Python "
                "Nagel-Schreckenberg engine. Error bars represent ±1 SEM across "
                "independent seeded replications."
            ),
        }

    def _run_slow_vehicle_impact(self, job: ExperimentJob) -> dict[str, Any] | None:
        spec = job.spec
        slow_fractions = spec["slow_fractions"]
        num_runs = spec["num_runs"]

        cond_seeds = [
            int(child.generate_state(1, dtype=np.uint64)[0])
            for child in np.random.SeedSequence(spec["seed"]).spawn(len(slow_fractions))
        ]

        rows: list[dict[str, Any]] = []
        for target_frac, cond_seed in zip(slow_fractions, cond_seeds):
            if job.cancel_event.is_set():
                return None
            cfg = SimulationConfig(
                road_length=spec["road_length"],
                density=spec["density"],
                max_speed=spec["max_speed"],
                slow_max_speed=spec["slow_max_speed"],
                slow_fraction=target_frac,
                slowdown_prob=spec["slowdown_prob"],
                warmup_steps=spec["warmup_steps"],
                steps=spec["steps"],
                seed=cond_seed,
                initial_layout=spec["initial_layout"],
                initial_speed_mode=spec["initial_speed_mode"],
            )
            stats = _run_cancellable_ensemble(
                cfg,
                num_runs,
                job,
                self._lock,
                stage_label=f"slow={target_frac * 100:.0f}%",
            )
            if stats is None:
                return None
            rows.append(
                {
                    "target_slow_fraction": target_frac,
                    **stats,
                }
            )

        config_out = dict(spec)
        config_out["seed"] = format_seed_for_json(spec["seed"])
        config_out["seed_str"] = str(spec["seed"])
        return {
            "experiment_type": "slow_vehicle_impact",
            "config": config_out,
            "plots": ["slow_flow", "slow_speed"],
            "rows": rows,
            "scientific_note": (
                "Controlled slow-vehicle proportion sweep in an idealized single-lane "
                "periodic ring without overtaking. All other parameters are held constant."
            ),
        }

    def _run_parameter_sensitivity(self, job: ExperimentJob) -> dict[str, Any] | None:
        spec = job.spec
        sweep_param = spec["sweep_parameter"]
        sweep_values = spec["sweep_values"]
        num_runs = spec["num_runs"]

        cond_seeds = [
            int(child.generate_state(1, dtype=np.uint64)[0])
            for child in np.random.SeedSequence(spec["seed"]).spawn(len(sweep_values))
        ]

        rows: list[dict[str, Any]] = []
        for param_val, cond_seed in zip(sweep_values, cond_seeds):
            if job.cancel_event.is_set():
                return None
            cfg = SimulationConfig(
                road_length=int(param_val) if sweep_param == "road_length" else spec["road_length"],
                density=spec["density"],
                max_speed=int(param_val) if sweep_param == "max_speed" else spec["max_speed"],
                slow_max_speed=spec["slow_max_speed"],
                slow_fraction=spec["slow_fraction"],
                slowdown_prob=(
                    float(param_val) if sweep_param == "slowdown_prob" else spec["slowdown_prob"]
                ),
                warmup_steps=spec["warmup_steps"],
                steps=spec["steps"],
                seed=cond_seed,
                initial_layout=spec["initial_layout"],
                initial_speed_mode=spec["initial_speed_mode"],
            )
            stats = _run_cancellable_ensemble(
                cfg,
                num_runs,
                job,
                self._lock,
                stage_label=f"{sweep_param}={param_val}",
            )
            if stats is None:
                return None
            rows.append(
                {
                    "parameter_name": sweep_param,
                    "parameter_value": param_val,
                    **stats,
                }
            )

        config_out = dict(spec)
        config_out["seed"] = format_seed_for_json(spec["seed"])
        config_out["seed_str"] = str(spec["seed"])
        return {
            "experiment_type": "parameter_sensitivity",
            "config": config_out,
            "plots": ["sensitivity_flow", "sensitivity_speed"],
            "rows": rows,
            "scientific_note": (
                f"One-at-a-time sensitivity sweep over {sweep_param} while holding "
                "all other parameters fixed."
            ),
        }

    def _execute_verification(self, job: ExperimentJob) -> None:
        spec = job.spec
        v_max = spec["max_speed"]
        rho_c = deterministic_critical_density(v_max)
        max_theoretical_flow = v_max / (v_max + 1)

        rows: list[dict[str, Any]] = []
        max_abs_err = 0.0
        all_passed = True

        for target_rho in spec["densities"]:
            cfg = SimulationConfig(
                road_length=spec["road_length"],
                density=target_rho,
                max_speed=v_max,
                slow_fraction=0.0,
                slowdown_prob=0.0,
                warmup_steps=spec["warmup_steps"],
                steps=spec["steps"],
                seed=spec["seed"],
                initial_layout=spec["initial_layout"],
                initial_speed_mode=spec["initial_speed_mode"],
            )
            res = run_simulation(cfg)
            exact_j = deterministic_exact_flow(res.actual_density, v_max)
            exact_v = deterministic_exact_mean_speed(res.actual_density, v_max)
            abs_err_j = abs(res.mean_flow - exact_j)
            if math.isnan(res.mean_speed) and math.isnan(exact_v):
                abs_err_v = math.nan
            else:
                abs_err_v = abs(res.mean_speed - exact_v)

            passed = abs_err_j <= VERIFICATION_TOLERANCE
            all_passed = all_passed and passed
            max_abs_err = max(max_abs_err, abs_err_j)
            rows.append(
                {
                    "target_density": target_rho,
                    "num_vehicles": res.num_vehicles,
                    "actual_density": res.actual_density,
                    "simulated_flow": res.mean_flow,
                    "theoretical_flow": exact_j,
                    "abs_flow_error": abs_err_j,
                    "simulated_mean_speed": res.mean_speed,
                    "theoretical_mean_speed": exact_v,
                    "abs_speed_error": abs_err_v,
                    "passed": passed,
                }
            )
            with self._lock:
                job.completed_units += 1

        config_out = dict(spec)
        config_out["seed"] = format_seed_for_json(spec["seed"])
        config_out["seed_str"] = str(spec["seed"])
        result = {
            "experiment_type": "verification",
            "config": config_out,
            "plots": ["verification_comparison"],
            "critical_density": rho_c,
            "max_theoretical_flow": max_theoretical_flow,
            "max_abs_flow_error": max_abs_err,
            "tolerance": VERIFICATION_TOLERANCE,
            "all_passed": all_passed,
            "rows": rows,
            "verification_vs_validation_note": (
                "This test performs computational verification—confirming that the "
                "implementation reproduces the exact homogeneous deterministic "
                "steady-state solution J(rho) = min(rho * v_max, 1 - rho) at p = 0. "
                "It is NOT empirical real-world validation, which requires comparison "
                "against real highway traffic measurements."
            ),
            "analytical_domain_note": (
                "Exact Eq. (6) applies only to homogeneous deterministic traffic (p = 0) "
                "in steady state. The dilute stochastic formula J ≈ rho * (v_max - p) "
                "(Eq. 7) is only an approximate upper-bound reference for homogeneous "
                "0 <= p < 1 at very low density—being below rho_c alone does not "
                "guarantee negligible vehicle interactions, and Eq. (7) is invalid at p = 1. "
                "Neither homogeneous formula applies to heterogeneous mixed-speed traffic."
            ),
        }

        with self._lock:
            job.finished_at = time.monotonic()
            job.status = "completed"
            job.current_stage = "Completed"
            job.result = sanitize_for_json(result)


def export_job_to_csv(job: ExperimentJob) -> tuple[str, str]:
    """Export a completed experiment or verification job as CSV with config provenance."""
    if job.status != "completed" or job.result is None:
        raise ValueError("Cannot export CSV until job is completed.")

    result = job.result
    rows: list[dict[str, Any]] = result["rows"]
    cfg = result["config"]
    exp_type = result["experiment_type"]

    buf = io.StringIO()
    buf.write(f"# experiment_type: {exp_type}\n")
    buf.write(f"# job_id: {job.job_id}\n")
    buf.write(f"# created_at: {job.created_at}\n")
    buf.write(f"# config_json: {to_json(cfg, indent=None)}\n")

    if rows:
        fieldnames = [k for k in rows[0].keys() if k != "run_seeds"]
        if "run_seeds" in rows[0]:
            fieldnames.append("run_seeds")
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            clean_row: dict[str, Any] = {}
            for key in fieldnames:
                val = row.get(key)
                if val is None:
                    clean_row[key] = ""
                elif key == "run_seeds" and isinstance(val, list):
                    clean_row[key] = ";".join("" if s is None else str(s) for s in val)
                else:
                    clean_row[key] = val
            writer.writerow(clean_row)

    filename = f"stochastic_traffic_{exp_type}_{job.job_id}.csv"
    return filename, buf.getvalue()


def export_job_to_json(job: ExperimentJob) -> tuple[str, str]:
    """Export a completed experiment or verification job as strict RFC 8259 JSON."""
    if job.status != "completed" or job.result is None:
        raise ValueError("Cannot export JSON until job is completed.")
    payload = {
        "job_id": job.job_id,
        "created_at": job.created_at,
        "status": job.status,
        **job.result,
    }
    filename = f"stochastic_traffic_{job.experiment_type}_{job.job_id}.json"
    return filename, to_json(payload, indent=2)
