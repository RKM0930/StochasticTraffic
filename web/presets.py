"""Reproducible, verified classroom demonstration presets.

Each preset pairs a documented configuration with a verified integer seed so
classroom presentations reliably illustrate the intended traffic regime.
Descriptions deliberately characterize what each seeded preset demonstrates
rather than claiming guaranteed emergence across arbitrary parameters.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DemoPreset:
    """Metadata and validated parameters for a one-click demonstration preset."""

    preset_id: str
    name: str
    short_label: str
    summary: str
    phenomenon_note: str
    recommended_playback_fps: int
    params: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.preset_id,
            "name": self.name,
            "short_label": self.short_label,
            "summary": self.summary,
            "phenomenon_note": self.phenomenon_note,
            "recommended_playback_fps": self.recommended_playback_fps,
            "params": dict(self.params),
        }


DEMO_PRESETS: tuple[DemoPreset, ...] = (
    DemoPreset(
        preset_id="light_traffic",
        name="Light Traffic",
        short_label="Light",
        summary="Low-density free flow (L=80, rho=0.075, N=6, p=0.15, seed=101).",
        phenomenon_note=(
            "Under this seeded configuration, vehicles maintain wide gaps and "
            "cruise near v_max with occasional single-step stochastic slowdowns "
            "and no stops."
        ),
        recommended_playback_fps=6,
        params={
            "road_length": 80,
            "density": 0.075,
            "max_speed": 5,
            "slow_max_speed": 3,
            "slow_fraction": 0.0,
            "slowdown_prob": 0.15,
            "initial_layout": "uniform",
            "initial_speed_mode": "max",
            "seed": 101,
        },
    ),
    DemoPreset(
        preset_id="moderate_traffic",
        name="Moderate Traffic",
        short_label="Moderate",
        summary="Near-critical interacting traffic (L=80, rho=0.20, N=16, p=0.25, seed=202).",
        phenomenon_note=(
            "Demonstrates transitional flow where vehicle interactions and random "
            "braking produce intermittent speed drops and localized clusters."
        ),
        recommended_playback_fps=6,
        params={
            "road_length": 80,
            "density": 0.20,
            "max_speed": 5,
            "slow_max_speed": 3,
            "slow_fraction": 0.0,
            "slowdown_prob": 0.25,
            "initial_layout": "random",
            "initial_speed_mode": "zero",
            "seed": 202,
        },
    ),
    DemoPreset(
        preset_id="heavy_congestion",
        name="Heavy Congestion",
        short_label="Heavy",
        summary="High-density congested flow (L=80, rho=0.65, N=52, p=0.30, seed=303).",
        phenomenon_note=(
            "At 65% occupancy, short gaps force persistent queues and low mean "
            "speed across the ring, with more than half of vehicles stopped at "
            "typical steps."
        ),
        recommended_playback_fps=6,
        params={
            "road_length": 80,
            "density": 0.65,
            "max_speed": 5,
            "slow_max_speed": 3,
            "slow_fraction": 0.0,
            "slowdown_prob": 0.30,
            "initial_layout": "random",
            "initial_speed_mode": "zero",
            "seed": 303,
        },
    ),
    DemoPreset(
        preset_id="deterministic",
        name="Deterministic Traffic",
        short_label="Deterministic (p=0)",
        summary="Zero-noise critical density (L=72, rho=1/6, N=12, p=0.0, seed=404).",
        phenomenon_note=(
            "Starts from a clustered jam at exact critical density rho_c = 1/6 "
            "with p = 0 and relaxes cleanly to the exact deterministic steady state "
            "J = 5/6 (0.8333 veh/step), v_bar = 5.0."
        ),
        recommended_playback_fps=8,
        params={
            "road_length": 72,
            "density": 12 / 72,
            "max_speed": 5,
            "slow_max_speed": 3,
            "slow_fraction": 0.0,
            "slowdown_prob": 0.0,
            "initial_layout": "clustered",
            "initial_speed_mode": "zero",
            "seed": 404,
        },
    ),
    DemoPreset(
        preset_id="stop_and_go_waves",
        name="Stochastic Stop-and-Go Waves",
        short_label="Stop-and-Go Waves",
        summary="Phantom jam formation from uniform flow (L=80, rho=0.275, N=22, p=0.35, seed=505).",
        phenomenon_note=(
            "Begins with evenly spaced vehicles at maximum speed and no road "
            "obstacles; with seed=505, random braking amplifies into backward-"
            "propagating stop-and-go jam waves clearly visible in the space-time plot."
        ),
        recommended_playback_fps=7,
        params={
            "road_length": 80,
            "density": 0.275,
            "max_speed": 5,
            "slow_max_speed": 3,
            "slow_fraction": 0.0,
            "slowdown_prob": 0.35,
            "initial_layout": "uniform",
            "initial_speed_mode": "max",
            "seed": 505,
        },
    ),
    DemoPreset(
        preset_id="slow_bottleneck",
        name="Slow Vehicle Bottleneck",
        short_label="Slow Bottleneck",
        summary="Mixed fast/slow traffic (L=80, rho=0.15, N=12, 2 slow v_max=2, p=0.15, seed=606).",
        phenomenon_note=(
            "Only 2 of 12 vehicles are slow (v_max=2), yet because overtaking is "
            "forbidden on a single lane, fast vehicles (v_max=5) queue behind them "
            "into moving-bottleneck platoons."
        ),
        recommended_playback_fps=6,
        params={
            "road_length": 80,
            "density": 0.15,
            "max_speed": 5,
            "slow_max_speed": 2,
            "slow_fraction": 2 / 12,
            "slowdown_prob": 0.15,
            "initial_layout": "uniform",
            "initial_speed_mode": "max",
            "seed": 606,
        },
    ),
    DemoPreset(
        preset_id="complete_gridlock",
        name="Complete Gridlock",
        short_label="Gridlock (rho=1)",
        summary="100% road occupancy (L=60, rho=1.0, N=60, p=0.30, seed=707).",
        phenomenon_note=(
            "Every cell is occupied (g_i = 0 for all vehicles). Even when initialized "
            "at maximum speed, collision-free braking halts all vehicles immediately "
            "(J = 0, v_bar = 0, 100% stopped)."
        ),
        recommended_playback_fps=4,
        params={
            "road_length": 60,
            "density": 1.0,
            "max_speed": 5,
            "slow_max_speed": 3,
            "slow_fraction": 0.0,
            "slowdown_prob": 0.30,
            "initial_layout": "uniform",
            "initial_speed_mode": "max",
            "seed": 707,
        },
    ),
)

_PRESETS_BY_ID: dict[str, DemoPreset] = {p.preset_id: p for p in DEMO_PRESETS}


def get_presets_list() -> list[dict[str, Any]]:
    """Return all presets as JSON-serializable dictionaries."""
    return [preset.to_dict() for preset in DEMO_PRESETS]


def get_preset_by_id(preset_id: str) -> DemoPreset | None:
    """Look up a preset by its identifier."""
    return _PRESETS_BY_ID.get(preset_id)
