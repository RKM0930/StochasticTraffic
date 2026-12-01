"""Automated tests for boundary conditions, extreme densities, and input validation.

Covers:
- Empty road (rho = 0, N = 0): zero flow, NaN mean speed, no warnings
- Single vehicle (N = 1), including short rings where v_max >= L and L = 1
- Full gridlock / bumper-to-bumper jam (rho = 1, N = L)
- Near-jam density (N = L - 1, single empty hole propagating backward)
- Target density vs. actual discrete density rounding
- Slowdown boundary p = 1.0 non-ergodic freeze behavior
- Invalid parameter rejection
"""

from __future__ import annotations

import math
import warnings
import numpy as np
import pytest

from traffic_sim import (
    NagelSchreckenbergModel,
    SimulationConfig,
    deterministic_exact_flow,
    run_ensemble,
    run_simulation,
)


def test_empty_road_zero_density() -> None:
    """At rho=0 (N=0), flow is 0.0, mean speed is NaN, and zero warnings occur."""
    cfg = SimulationConfig(
        road_length=50,
        density=0.0,
        max_speed=5,
        slowdown_prob=0.3,
        steps=40,
        warmup_steps=20,
        seed=7,
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = run_simulation(cfg, record_space_time=True)
        ensemble = run_ensemble(cfg, num_runs=4)

    assert len(caught) == 0
    assert result.num_vehicles == 0
    assert result.actual_density == 0.0
    assert result.mean_flow == 0.0
    assert result.flow_std == 0.0
    assert math.isnan(result.mean_speed)
    assert math.isnan(result.speed_std)
    assert result.final_positions.size == 0
    assert result.final_speeds.size == 0
    assert result.space_time_grid is not None
    assert result.space_time_grid.shape == (40, 50)
    assert np.all(result.space_time_grid == -1)

    assert ensemble.mean_flow == 0.0
    assert ensemble.flow_std == 0.0
    assert math.isnan(ensemble.mean_speed)
    assert math.isnan(ensemble.speed_std)


def test_full_gridlock_unit_density() -> None:
    """At rho=1 (N=L), all vehicles immediately brake to speed 0 even if started at v_max."""
    for p in (0.0, 0.3, 1.0):
        cfg = SimulationConfig(
            road_length=30,
            density=1.0,
            max_speed=5,
            slowdown_prob=p,
            steps=50,
            warmup_steps=0,
            seed=11,
            initial_speed_mode="max",
        )
        result = run_simulation(cfg)
        assert result.num_vehicles == 30
        assert result.actual_density == 1.0
        assert result.mean_flow == 0.0
        assert result.mean_speed == 0.0
        assert result.flow_std == 0.0
        assert np.all(result.final_speeds == 0)
        assert np.all(result.step_flows == 0.0)
        assert np.all(result.step_mean_speeds == 0.0)


def test_single_vehicle_short_ring_and_unit_ring() -> None:
    """Single vehicle gap is L-1, matching Eq. (6) even when v_max >= L."""
    # Short ring L=4, v_max=5, N=1: gap = 3, steady speed = 3, J = 3/4 = 1 - rho.
    cfg_short = SimulationConfig.from_vehicle_count(
        road_length=4,
        num_vehicles=1,
        max_speed=5,
        slowdown_prob=0.0,
        warmup_steps=10,
        steps=20,
        seed=1,
    )
    res_short = run_simulation(cfg_short)
    assert res_short.mean_speed == pytest.approx(3.0)
    assert res_short.mean_flow == pytest.approx(
        deterministic_exact_flow(res_short.actual_density, cfg_short.max_speed)
    )

    # Degenerate 1-cell ring L=1, N=1: gap = 0, cannot move.
    cfg_unit = SimulationConfig.from_vehicle_count(
        road_length=1,
        num_vehicles=1,
        max_speed=5,
        slowdown_prob=0.0,
        warmup_steps=0,
        steps=10,
        seed=1,
    )
    res_unit = run_simulation(cfg_unit)
    assert res_unit.actual_density == 1.0
    assert res_unit.mean_flow == 0.0
    assert res_unit.mean_speed == 0.0


def test_near_jam_single_hole_propagation() -> None:
    """With N = L - 1 and p = 0, exactly one vehicle advances by 1 cell per step."""
    road_length = 25
    cfg = SimulationConfig.from_vehicle_count(
        road_length=road_length,
        num_vehicles=road_length - 1,
        max_speed=5,
        slowdown_prob=0.0,
        warmup_steps=5,
        steps=50,
        seed=99,
    )
    res = run_simulation(cfg)
    assert res.actual_density == pytest.approx((road_length - 1) / road_length)
    assert res.mean_flow == pytest.approx(1.0 / road_length)
    assert res.mean_speed == pytest.approx(1.0 / (road_length - 1))
    assert np.allclose(res.step_flows, 1.0 / road_length)


def test_target_density_vs_actual_density_discretization() -> None:
    """When target_density * L is non-integer, actual_density = round(rho*L)/L is reported."""
    cfg = SimulationConfig(road_length=7, density=0.2, max_speed=5, slowdown_prob=0.0)
    assert cfg.num_vehicles == 1  # round(1.4) = 1
    assert cfg.actual_density == pytest.approx(1 / 7)
    assert cfg.actual_density != pytest.approx(cfg.density)

    exact_cfg = SimulationConfig.from_vehicle_count(road_length=13, num_vehicles=5)
    assert exact_cfg.num_vehicles == 5
    assert exact_cfg.actual_density == pytest.approx(5 / 13)


def test_slowdown_prob_one_non_ergodic_behavior() -> None:
    """At p=1.0, Rule 1 (+1) and Rule 3 (-1) cancel, making speed depend on initial speed."""
    # Starting from rest (v=0): vehicles stay frozen forever.
    cfg_zero = SimulationConfig(
        road_length=40,
        density=0.2,
        max_speed=5,
        slowdown_prob=1.0,
        warmup_steps=20,
        steps=30,
        seed=5,
        initial_speed_mode="zero",
    )
    res_zero = run_simulation(cfg_zero)
    assert res_zero.mean_flow == 0.0
    assert res_zero.mean_speed == 0.0

    # Isolated vehicle starting at v_max=5 with p=1.0 stays permanently at v=4.
    cfg_max = SimulationConfig.from_vehicle_count(
        road_length=30,
        num_vehicles=1,
        max_speed=5,
        slowdown_prob=1.0,
        warmup_steps=5,
        steps=30,
        seed=5,
        initial_speed_mode="max",
    )
    res_max = run_simulation(cfg_max)
    assert res_max.mean_speed == pytest.approx(4.0)
    assert res_max.mean_flow == pytest.approx(4.0 / 30)


@pytest.mark.parametrize(
    "kwargs,exc_type",
    [
        ({"road_length": 0}, ValueError),
        ({"road_length": -10}, ValueError),
        ({"road_length": True}, TypeError),
        ({"road_length": 10.5}, TypeError),
        ({"density": -0.01}, ValueError),
        ({"density": 1.01}, ValueError),
        ({"density": float("nan")}, ValueError),
        ({"density": float("inf")}, ValueError),
        ({"density": False}, TypeError),
        ({"max_speed": 0}, ValueError),
        ({"max_speed": -2}, ValueError),
        ({"max_speed": True}, TypeError),
        ({"slowdown_prob": -0.1}, ValueError),
        ({"slowdown_prob": 1.1}, ValueError),
        ({"slowdown_prob": float("nan")}, ValueError),
        ({"steps": 0}, ValueError),
        ({"warmup_steps": -1}, ValueError),
        ({"seed": -5}, ValueError),
        ({"seed": True}, TypeError),
        ({"initial_layout": "zigzag"}, ValueError),
        ({"initial_speed_mode": "half"}, ValueError),
    ],
)
def test_invalid_simulation_config_rejected(
    kwargs: dict[str, object], exc_type: type[Exception]
) -> None:
    """Invalid configuration values raise informative TypeError or ValueError."""
    with pytest.raises(exc_type):
        SimulationConfig(**kwargs)  # type: ignore[arg-type]


def test_invalid_from_state_and_ensemble_arguments() -> None:
    """Invalid explicit state arrays or run counts are rejected."""
    with pytest.raises(ValueError):
        NagelSchreckenbergModel.from_state(10, 5, 0.0, positions=[1, 1], speeds=[0, 0])
    with pytest.raises(ValueError):
        NagelSchreckenbergModel.from_state(10, 5, 0.0, positions=[-1, 2], speeds=[0, 0])
    with pytest.raises(ValueError):
        NagelSchreckenbergModel.from_state(10, 5, 0.0, positions=[0, 10], speeds=[0, 0])
    with pytest.raises(ValueError):
        NagelSchreckenbergModel.from_state(10, 5, 0.0, positions=[0, 2], speeds=[0, 6])
    with pytest.raises(ValueError):
        NagelSchreckenbergModel.from_state(10, 5, 0.0, positions=[0, 2], speeds=[0])
    with pytest.raises(ValueError):
        SimulationConfig.from_vehicle_count(road_length=10, num_vehicles=11)
    with pytest.raises(ValueError):
        run_ensemble(SimulationConfig(), num_runs=0)
