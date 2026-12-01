"""Automated tests for Nagel-Schreckenberg update rules and core physical invariants.

Covers:
- Individual step-by-step verification of Rules (1)-(4)
- Strict simultaneous (parallel) update semantics vs. sequential pitfalls
- Collision prevention (at most one vehicle per cell)
- Vehicle conservation (constant N and actual_density)
- Periodic ring boundaries and non-overtaking cyclic order
- Integer speed bounds 0 <= v_i <= v_max
- Exact fundamental identity J = rho * v_bar
"""

from __future__ import annotations

import math
import numpy as np
import pytest

from traffic_sim import (
    NagelSchreckenbergModel,
    SimulationConfig,
    run_simulation,
)


def test_rule1_acceleration_and_speed_cap() -> None:
    """Rule (1): Vehicles with ample gap accelerate by +1 per step up to v_max."""
    model = NagelSchreckenbergModel.from_state(
        road_length=50,
        max_speed=3,
        slowdown_prob=0.0,
        positions=[0],
        speeds=[0],
    )

    expected_speeds = [1, 2, 3, 3, 3]
    expected_positions = [1, 3, 6, 9, 12]

    for exp_v, exp_x in zip(expected_speeds, expected_positions):
        metrics = model.step()
        assert int(model.speeds[0]) == exp_v
        assert int(model.positions[0]) == exp_x
        assert metrics.mean_speed == pytest.approx(exp_v)
        assert metrics.flow == pytest.approx(exp_v / 50)


def test_rule2_collision_free_braking_and_parallel_update_semantics() -> None:
    """Rule (2) must use pre-movement gaps simultaneously, not sequential positions.

    Scenario (L=10, v_max=5, p=0):
        Vehicle 0 at x=0, v=3 -> pre-movement gap g_0 = 2 - 0 - 1 = 1
        Vehicle 1 at x=2, v=3 -> pre-movement gap g_1 = (0 - 2 - 1) % 10 = 7

    Under simultaneous (parallel) updates:
        Vehicle 0: accel to 4 -> brake to min(4, 1) = 1 -> moves to 1
        Vehicle 1: accel to 4 -> brake to min(4, 7) = 4 -> moves to 6

    A buggy sequential update that moved Vehicle 1 first would let Vehicle 0
    see gap 5 and jump to x=4, which this test explicitly rejects.
    """
    model = NagelSchreckenbergModel.from_state(
        road_length=10,
        max_speed=5,
        slowdown_prob=0.0,
        positions=[0, 2],
        speeds=[3, 3],
    )

    assert np.array_equal(model.compute_gaps(), np.array([1, 7]))
    metrics = model.step()

    assert np.array_equal(model.speeds, np.array([1, 4]))
    assert np.array_equal(model.positions, np.array([1, 6]))
    assert metrics.mean_speed == pytest.approx(2.5)
    assert metrics.flow == pytest.approx(5 / 10)


def test_rule3_stochastic_slowdown_extremes_and_non_negativity() -> None:
    """Rule (3): p=1 decrements every positive speed by 1 and clamps 0 at 0."""
    model = NagelSchreckenbergModel.from_state(
        road_length=20,
        max_speed=5,
        slowdown_prob=1.0,
        positions=[0, 8],
        speeds=[0, 4],
    )
    # Pre-movement gaps: g_0 = 7, g_1 = 11.
    # Rule 1 (accel): [1, 5]
    # Rule 2 (brake): [1, 5]
    # Rule 3 (p=1.0): [0, 4]
    # Rule 4 (move):  [0, 12]
    model.step()
    assert np.array_equal(model.speeds, np.array([0, 4]))
    assert np.array_equal(model.positions, np.array([0, 12]))


def test_rule3_isolated_vehicle_exact_stochastic_mean_speed() -> None:
    """For an isolated vehicle (N=1, L > v_max) with 0 < p < 1, E[v] = v_max - p exactly."""
    p = 0.35
    v_max = 5
    cfg = SimulationConfig.from_vehicle_count(
        road_length=30,
        num_vehicles=1,
        max_speed=v_max,
        slowdown_prob=p,
        warmup_steps=50,
        steps=20_000,
        seed=2026,
    )
    result = run_simulation(cfg)

    expected_speed = v_max - p
    # Bernoulli variance across steps is p(1-p); standard error over 20,000 steps is ~0.0034.
    se = math.sqrt(p * (1.0 - p) / cfg.steps)
    assert abs(result.mean_speed - expected_speed) < 5.0 * se
    assert result.mean_flow == pytest.approx(result.actual_density * result.mean_speed)


def test_rule4_periodic_boundary_wrap_and_cyclic_gap_preservation() -> None:
    """Vehicles wrapping past cell L-1 preserve cyclic leader ordering and exact gaps."""
    model = NagelSchreckenbergModel.from_state(
        road_length=10,
        max_speed=5,
        slowdown_prob=0.0,
        positions=[2, 8],
        speeds=[0, 2],
    )
    # Step 1:
    #   g = [(8 - 2 - 1) % 10, (2 - 8 - 1) % 10] = [5, 3]
    #   accel -> [1, 3], brake -> [1, 3], move -> [3, (8 + 3) % 10 = 1]
    model.step()
    assert np.array_equal(model.positions, np.array([3, 1]))
    assert np.array_equal(model.speeds, np.array([1, 3]))

    # Cyclic order is preserved:
    #   Vehicle 0 at 3 has leader Vehicle 1 at 1 -> empty cells 4,5,6,7,8,9,0 -> g_0 = 7
    #   Vehicle 1 at 1 has leader Vehicle 0 at 3 -> empty cell 2             -> g_1 = 1
    gaps = model.compute_gaps()
    assert np.array_equal(gaps, np.array([7, 1]))
    assert int(np.sum(gaps)) == 10 - 2

    # Step 2:
    #   accel -> [2, 4], brake -> [2, 1], move -> [5, 2]
    model.step()
    assert np.array_equal(model.positions, np.array([5, 2]))
    assert np.array_equal(model.speeds, np.array([2, 1]))
    assert int(np.sum(model.compute_gaps())) == 10 - 2


@pytest.mark.parametrize(
    "road_length,density,max_speed,slowdown_prob,layout,speed_mode",
    [
        (50, 0.15, 5, 0.0, "random", "zero"),
        (50, 0.45, 5, 0.3, "random", "random"),
        (40, 0.75, 5, 0.5, "clustered", "max"),
        (30, 0.33, 3, 0.25, "uniform", "max"),
        (25, 0.92, 5, 0.4, "random", "max"),
        (15, 0.50, 1, 0.2, "clustered", "zero"),
    ],
)
def test_multi_step_invariants_conservation_collisions_bounds_and_identity(
    road_length: int,
    density: float,
    max_speed: int,
    slowdown_prob: float,
    layout: str,
    speed_mode: str,
) -> None:
    """Verify all fundamental invariants hold at every single time step."""
    cfg = SimulationConfig(
        road_length=road_length,
        density=density,
        max_speed=max_speed,
        slowdown_prob=slowdown_prob,
        steps=120,
        warmup_steps=0,
        seed=12345,
        initial_layout=layout,  # type: ignore[arg-type]
        initial_speed_mode=speed_mode,  # type: ignore[arg-type]
    )
    model = NagelSchreckenbergModel(cfg)
    expected_n = cfg.num_vehicles
    expected_rho = expected_n / road_length

    for step_idx in range(1, 121):
        old_positions = model.positions
        old_gaps = model.compute_gaps()

        metrics = model.step()
        new_positions = model.positions
        new_speeds = model.speeds
        new_gaps = model.compute_gaps()
        grid = model.to_road_grid()

        # 1. Vehicle conservation
        assert model.num_vehicles == expected_n
        assert new_positions.size == expected_n
        assert new_speeds.size == expected_n
        assert int(np.count_nonzero(grid >= 0)) == expected_n
        assert metrics.actual_density == pytest.approx(expected_rho)

        # 2. Collision prevention (strictly distinct occupied cells)
        assert np.unique(new_positions).size == expected_n

        # 3. Periodic boundary bounds and exact gap conservation
        assert np.all(new_positions >= 0)
        assert np.all(new_positions < road_length)
        assert np.all(new_gaps >= 0)
        assert int(np.sum(new_gaps)) == road_length - expected_n

        # 4. Speed constraints and collision-free braking bound (v_new <= old_gap)
        assert np.issubdtype(new_speeds.dtype, np.integer)
        assert np.all(new_speeds >= 0)
        assert np.all(new_speeds <= max_speed)
        assert np.all(new_speeds <= old_gaps)

        # 5. Movement consistency with periodic boundary
        expected_moved = (old_positions + new_speeds) % road_length
        assert np.array_equal(new_positions, expected_moved)

        # 6. Exact step-level flow identity J = rho * v_bar
        assert metrics.step == step_idx
        assert metrics.flow == pytest.approx(metrics.actual_density * metrics.mean_speed)
        assert metrics.stopped_vehicles == int(np.count_nonzero(new_speeds == 0))


def test_from_state_sorts_unsorted_inputs_consistently() -> None:
    """from_state accepts unsorted input arrays and sorts positions with paired speeds."""
    model = NagelSchreckenbergModel.from_state(
        road_length=12,
        max_speed=5,
        slowdown_prob=0.0,
        positions=[9, 2, 5],
        speeds=[4, 1, 3],
    )
    assert np.array_equal(model.positions, np.array([2, 5, 9]))
    assert np.array_equal(model.speeds, np.array([1, 3, 4]))
    assert np.array_equal(model.compute_gaps(), np.array([2, 3, 4]))
