"""Thread-safe live simulation session manager for the Flask backend.

All mathematical traffic updates are delegated strictly to ``traffic_sim``.
This module provides:
- Validation of web API payloads and live computational bounds
- Monotonic ``revision`` tokens to prevent stale responses after reset/apply
- Bounded ring-buffer histories (preventing uncontrolled memory growth)
- Separation of instantaneous step metrics vs. cumulative session averages
- Precision-safe handling of large random seeds across JavaScript JSON
"""

from __future__ import annotations

from collections import deque
import math
import threading
from typing import Any
import numpy as np

from traffic_sim import (
    VEHICLE_CLASS_FAST,
    VEHICLE_CLASS_SLOW,
    NagelSchreckenbergModel,
    SimulationConfig,
    compute_analytical_reference,
    flow_per_step_to_vehicles_per_hour,
    sanitize_for_json,
    speed_cells_per_step_to_kmh,
)
from web.presets import get_preset_by_id

# Safe computational & memory bounds for M1 MacBook Air (8 GB RAM) and laptops.
MIN_LIVE_ROAD_LENGTH: int = 1
MAX_LIVE_ROAD_LENGTH: int = 500
MIN_LIVE_SPEED: int = 1
MAX_LIVE_SPEED: int = 15
MAX_STEP_BATCH: int = 20
MAX_HISTORY_POINTS: int = 500
MAX_SPACE_TIME_ROWS: int = 150

# Largest integer representable exactly in IEEE-754 double (JavaScript Number).
JS_MAX_SAFE_INTEGER: int = 9_007_199_254_740_991


class StaleRevisionError(RuntimeError):
    """Raised when a step request references a superseded simulation revision."""

    def __init__(self, expected: int, actual: int) -> None:
        super().__init__(
            f"Stale simulation revision: client sent {expected}, current is {actual}."
        )
        self.expected = expected
        self.actual = actual


def parse_seed(raw_seed: Any) -> int | None:
    """Parse an optional non-negative integer seed from int or decimal string.

    Accepting decimal strings preserves exact 64-bit (or larger) seeds across
    JavaScript JSON without IEEE-754 precision loss.
    """
    if raw_seed is None:
        return None
    if isinstance(raw_seed, bool):
        raise ValueError("seed must be a non-negative integer or null, not a boolean.")
    if isinstance(raw_seed, int):
        if raw_seed < 0:
            raise ValueError(f"seed must be a non-negative integer, got {raw_seed}.")
        return raw_seed
    if isinstance(raw_seed, str):
        stripped = raw_seed.strip()
        if stripped == "":
            return None
        if not stripped.isdigit():
            raise ValueError(
                f"seed must be a non-negative integer (digits only), got {raw_seed!r}."
            )
        return int(stripped)
    raise ValueError(
        f"seed must be a non-negative integer, decimal string, or null; "
        f"got {type(raw_seed).__name__}."
    )


def format_seed_for_json(seed: int | None) -> int | str | None:
    """Represent seeds exceeding JS MAX_SAFE_INTEGER as decimal strings."""
    if seed is None:
        return None
    if seed > JS_MAX_SAFE_INTEGER:
        return str(seed)
    return seed


def format_seed_list_for_json(seeds: tuple[int | None, ...] | list[int | None]) -> list[str | None]:
    """Always represent ensemble child seeds as exact decimal strings in JSON."""
    return [None if s is None else str(s) for s in seeds]


def _parse_int_field(payload: dict[str, Any], key: str, default: int, minimum: int, maximum: int) -> int:
    raw = payload.get(key, default)
    if isinstance(raw, bool):
        raise ValueError(f"{key} must be an integer, not a boolean.")
    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped == "":
            raise ValueError(f"{key} cannot be empty.")
        try:
            # Reject fractional strings such as "10.5".
            if "." in stripped or "e" in stripped.lower():
                raise ValueError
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


def _parse_float_field(payload: dict[str, Any], key: str, default: float, minimum: float, maximum: float) -> float:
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


def parse_live_config(payload: dict[str, Any]) -> tuple[SimulationConfig, str | None]:
    """Validate an incoming live-simulation payload and return a ``SimulationConfig``.

    If ``preset_id`` is provided, loads that verified preset's parameters as
    defaults (any explicit overrides in ``payload`` are still validated).
    """
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")

    preset_id = payload.get("preset_id")
    merged: dict[str, Any] = {}
    if preset_id is not None:
        if not isinstance(preset_id, str):
            raise ValueError("preset_id must be a string.")
        preset = get_preset_by_id(preset_id)
        if preset is None:
            raise ValueError(f"Unknown preset_id: {preset_id!r}.")
        merged.update(preset.params)

    for key, val in payload.items():
        if key != "preset_id":
            merged[key] = val

    road_length = _parse_int_field(
        merged, "road_length", default=80, minimum=MIN_LIVE_ROAD_LENGTH, maximum=MAX_LIVE_ROAD_LENGTH
    )
    density = _parse_float_field(merged, "density", default=0.20, minimum=0.0, maximum=1.0)
    max_speed = _parse_int_field(
        merged, "max_speed", default=5, minimum=MIN_LIVE_SPEED, maximum=MAX_LIVE_SPEED
    )
    slow_fraction = _parse_float_field(merged, "slow_fraction", default=0.0, minimum=0.0, maximum=1.0)

    raw_slow_max = merged.get("slow_max_speed")
    if raw_slow_max is None or (isinstance(raw_slow_max, str) and raw_slow_max.strip() == ""):
        slow_max_speed: int | None = None
    else:
        slow_max_speed = _parse_int_field(
            merged, "slow_max_speed", default=3, minimum=MIN_LIVE_SPEED, maximum=MAX_LIVE_SPEED
        )

    slowdown_prob = _parse_float_field(
        merged, "slowdown_prob", default=0.25, minimum=0.0, maximum=1.0
    )
    initial_layout = str(merged.get("initial_layout", "random"))
    initial_speed_mode = str(merged.get("initial_speed_mode", "zero"))
    seed = parse_seed(merged.get("seed", 202))

    config = SimulationConfig(
        road_length=road_length,
        density=density,
        max_speed=max_speed,
        slow_max_speed=slow_max_speed,
        slow_fraction=slow_fraction,
        slowdown_prob=slowdown_prob,
        steps=1,
        warmup_steps=0,
        seed=seed,
        initial_layout=initial_layout,  # type: ignore[arg-type]
        initial_speed_mode=initial_speed_mode,  # type: ignore[arg-type]
    )
    return config, preset_id if isinstance(preset_id, str) else None


def get_live_limits() -> dict[str, int]:
    """Expose live simulation computational & memory limits for UI and tests."""
    return {
        "min_road_length": MIN_LIVE_ROAD_LENGTH,
        "max_road_length": MAX_LIVE_ROAD_LENGTH,
        "min_speed": MIN_LIVE_SPEED,
        "max_speed": MAX_LIVE_SPEED,
        "max_step_batch": MAX_STEP_BATCH,
        "max_history_points": MAX_HISTORY_POINTS,
        "max_space_time_rows": MAX_SPACE_TIME_ROWS,
    }


class SimulationSession:
    """Thread-safe holder for the active live classroom simulation."""

    def __init__(self, initial_preset_id: str = "moderate_traffic") -> None:
        self._lock = threading.RLock()
        self._revision: int = 0
        self._active_preset_id: str | None = None
        self._history: deque[dict[str, Any]] = deque(maxlen=MAX_HISTORY_POINTS)
        self._space_time: deque[dict[str, Any]] = deque(maxlen=MAX_SPACE_TIME_ROWS)

        preset = get_preset_by_id(initial_preset_id)
        if preset is not None:
            cfg, _ = parse_live_config({"preset_id": initial_preset_id})
            self.initialize(cfg, preset_id=initial_preset_id)
        else:  # pragma: no cover
            self.initialize(SimulationConfig(road_length=80, density=0.2, seed=42))

    def _compute_class_instantaneous_speeds(self) -> tuple[float, float]:
        classes = self._model.vehicle_classes
        speeds = self._model.speeds
        fast_mask = classes == VEHICLE_CLASS_FAST
        slow_mask = classes == VEHICLE_CLASS_SLOW
        fast_speed = float(np.mean(speeds[fast_mask])) if np.any(fast_mask) else math.nan
        slow_speed = float(np.mean(speeds[slow_mask])) if np.any(slow_mask) else math.nan
        return fast_speed, slow_speed

    def initialize(
        self,
        config: SimulationConfig,
        *,
        preset_id: str | None = None,
    ) -> dict[str, Any]:
        """Safely reinitialize the Python simulation engine with a new revision."""
        with self._lock:
            self._revision += 1
            self._config = config
            self._active_preset_id = preset_id
            self._model = NagelSchreckenbergModel(config)

            self._steps_executed: int = 0
            self._flow_sum: float = 0.0
            self._speed_sum: float = 0.0
            self._speed_count: int = 0
            self._stopped_sum: int = 0
            self._fast_speed_sum: float = 0.0
            self._fast_speed_count: int = 0
            self._slow_speed_sum: float = 0.0
            self._slow_speed_count: int = 0
            self._last_instantaneous: dict[str, Any] = self._build_initial_instantaneous()

            self._history.clear()
            self._space_time.clear()
            self._space_time.append(
                {
                    "step": 0,
                    "road_grid": self._model.to_road_grid().tolist(),
                    "class_grid": self._model.to_class_grid().tolist(),
                }
            )
            return self.get_state()

    def _build_initial_instantaneous(self) -> dict[str, Any]:
        """At t = 0, no displacement step has occurred yet, so flow is undefined."""
        n = self._model.num_vehicles
        speeds = self._model.speeds
        if n == 0:
            mean_speed = math.nan
            stopped = 0
            stopped_pct = math.nan
        else:
            mean_speed = float(np.mean(speeds))
            stopped = int(np.count_nonzero(speeds == 0))
            stopped_pct = 100.0 * stopped / n
        fast_speed, slow_speed = self._compute_class_instantaneous_speeds()
        return {
            "step": 0,
            "flow": math.nan,
            "flow_veh_per_hour": math.nan,
            "mean_speed": mean_speed,
            "mean_speed_kmh": speed_cells_per_step_to_kmh(mean_speed),
            "stopped_vehicles": stopped,
            "stopped_percent": stopped_pct,
            "fast_mean_speed": fast_speed,
            "slow_mean_speed": slow_speed,
        }

    def reset(self) -> dict[str, Any]:
        """Reset the active simulation to t = 0 with the same configuration & seed."""
        with self._lock:
            return self.initialize(self._config, preset_id=self._active_preset_id)

    def step(
        self,
        count: int = 1,
        *,
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        """Advance the simulation by ``count`` steps, rejecting stale revisions."""
        if isinstance(count, bool) or not isinstance(count, int):
            raise ValueError("count must be an integer.")
        if count < 1 or count > MAX_STEP_BATCH:
            raise ValueError(f"count must be between 1 and {MAX_STEP_BATCH}, got {count}.")

        with self._lock:
            if expected_revision is not None and expected_revision != self._revision:
                raise StaleRevisionError(expected_revision, self._revision)

            n = self._model.num_vehicles
            for _ in range(count):
                metrics = self._model.step()
                self._steps_executed += 1
                self._flow_sum += metrics.flow
                self._stopped_sum += metrics.stopped_vehicles

                if not math.isnan(metrics.mean_speed):
                    self._speed_sum += metrics.mean_speed
                    self._speed_count += 1

                stopped_pct = (100.0 * metrics.stopped_vehicles / n) if n > 0 else math.nan
                fast_speed, slow_speed = self._compute_class_instantaneous_speeds()
                if not math.isnan(fast_speed):
                    self._fast_speed_sum += fast_speed
                    self._fast_speed_count += 1
                if not math.isnan(slow_speed):
                    self._slow_speed_sum += slow_speed
                    self._slow_speed_count += 1

                self._last_instantaneous = {
                    "step": metrics.step,
                    "flow": metrics.flow,
                    "flow_veh_per_hour": flow_per_step_to_vehicles_per_hour(metrics.flow),
                    "mean_speed": metrics.mean_speed,
                    "mean_speed_kmh": speed_cells_per_step_to_kmh(metrics.mean_speed),
                    "stopped_vehicles": metrics.stopped_vehicles,
                    "stopped_percent": stopped_pct,
                    "fast_mean_speed": fast_speed,
                    "slow_mean_speed": slow_speed,
                }

                self._history.append(
                    {
                        "step": metrics.step,
                        "flow": metrics.flow,
                        "mean_speed": metrics.mean_speed,
                        "stopped_vehicles": metrics.stopped_vehicles,
                        "stopped_percent": stopped_pct,
                    }
                )
                self._space_time.append(
                    {
                        "step": metrics.step,
                        "road_grid": self._model.to_road_grid().tolist(),
                        "class_grid": self._model.to_class_grid().tolist(),
                    }
                )

            return self.get_state()

    def _build_averaged_metrics(self) -> dict[str, Any]:
        """Compute cumulative session averages strictly over executed steps (1..t)."""
        t = self._steps_executed
        n = self._model.num_vehicles
        if t == 0:
            return {
                "steps_averaged": 0,
                "mean_flow": math.nan,
                "mean_flow_veh_per_hour": math.nan,
                "mean_speed": math.nan,
                "mean_speed_kmh": math.nan,
                "mean_stopped_vehicles": math.nan,
                "mean_stopped_percent": math.nan,
                "fast_mean_speed": math.nan,
                "slow_mean_speed": math.nan,
            }

        avg_flow = self._flow_sum / t
        avg_speed = (self._speed_sum / self._speed_count) if self._speed_count > 0 else math.nan
        avg_stopped = self._stopped_sum / t
        avg_stopped_pct = (100.0 * avg_stopped / n) if n > 0 else math.nan
        avg_fast = (
            self._fast_speed_sum / self._fast_speed_count
            if self._fast_speed_count > 0
            else math.nan
        )
        avg_slow = (
            self._slow_speed_sum / self._slow_speed_count
            if self._slow_speed_count > 0
            else math.nan
        )
        return {
            "steps_averaged": t,
            "mean_flow": avg_flow,
            "mean_flow_veh_per_hour": flow_per_step_to_vehicles_per_hour(avg_flow),
            "mean_speed": avg_speed,
            "mean_speed_kmh": speed_cells_per_step_to_kmh(avg_speed),
            "mean_stopped_vehicles": avg_stopped,
            "mean_stopped_percent": avg_stopped_pct,
            "fast_mean_speed": avg_fast,
            "slow_mean_speed": avg_slow,
        }

    def get_state(
        self,
        *,
        include_history: bool = True,
        include_space_time: bool = True,
    ) -> dict[str, Any]:
        """Return a complete, strictly JSON-safe state dictionary."""
        with self._lock:
            config_dict = self._config.to_dict()
            config_dict["seed"] = format_seed_for_json(self._config.seed)
            config_dict["seed_str"] = (
                None if self._config.seed is None else str(self._config.seed)
            )

            ref = compute_analytical_reference(self._config).to_dict()

            payload: dict[str, Any] = {
                "revision": self._revision,
                "preset_id": self._active_preset_id,
                "config": config_dict,
                "snapshot": self._model.snapshot(),
                "instantaneous": dict(self._last_instantaneous),
                "averaged": self._build_averaged_metrics(),
                "analytical_reference": ref,
                "history_capacity": MAX_HISTORY_POINTS,
                "space_time_capacity": MAX_SPACE_TIME_ROWS,
            }
            if include_history:
                payload["history"] = list(self._history)
            if include_space_time:
                payload["space_time"] = list(self._space_time)
            return sanitize_for_json(payload)
