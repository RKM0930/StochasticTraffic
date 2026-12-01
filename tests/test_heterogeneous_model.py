"""Automated verification tests for the two-class heterogeneous traffic model.

Covers:
- Backward compatibility with the original homogeneous Phase 1 model
- Individual vehicle maximum speeds (fast vs. slow) in acceleration & initialization
- Conservation of vehicle classes and individual speed limits across all steps
- All-fast (0% slow) and all-slow (100% slow) configurations
- Mixed vehicle populations, moving-bottleneck platooning, and no-overtaking
- Reproducible class assignments across single runs and ensembles
- Collision prevention and cyclic ordering in heterogeneous traffic
- Empty and fully occupied roads with heterogeneous settings
- Invalid vehicle-class configuration parameters
- Exposure of vehicle classes and limits in API & snapshots for future UI use
"""

from __future__ import annotations

import math
import numpy as np
import pytest

from traffic_sim import (
    VEHICLE_CLASS_FAST,
    VEHICLE_CLASS_SLOW,
    NagelSchreckenbergModel,
    SimulationConfig,
    deterministic_exact_flow,
    run_ensemble,
    run_simulation,
)


def test_backward_compatibility_homogeneous_default_matches_phase1() -> None:
    """Default config (slow_fraction=0.0) reproduces Phase 1 homogeneous outputs exactly."""
    cfg = SimulationConfig(
        road_length=60,
        density=0.25,
        max_speed=5,
        slowdown_prob=0.3,
        warmup_steps=100,
        steps=200,
        seed=42,
    )
    assert cfg.slow_fraction == 0.0
    assert cfg.fast_max_speed == 5
    assert cfg.slow_max_speed == 3
    assert cfg.num_fast_vehicles == 15
    assert cfg.num_slow_vehicles == 0
    assert cfg.actual_slow_fraction == 0.0
    assert not cfg.is_heterogeneous
    assert cfg.effective_homogeneous_max_speed == 5

    res = run_simulation(cfg, record_space_time=True)
    # Exact Phase 1 reference values for seed=42, L=60, rho=0.25, v_max=5, p=0.3.
    assert res.mean_flow == pytest.approx(0.4295833333333333, abs=1e-12)
    assert res.mean_speed == pytest.approx(1.7183333333333333, abs=1e-12)
    assert res.num_fast_vehicles == 15
    assert res.num_slow_vehicles == 0
    assert math.isnan(res.slow_mean_speed)
    assert res.fast_mean_speed == pytest.approx(res.mean_speed, abs=1e-12)
    assert res.vehicle_classes is not None
    assert np.all(res.vehicle_classes == VEHICLE_CLASS_FAST)
    assert res.vehicle_max_speeds is not None
    assert np.all(res.vehicle_max_speeds == 5)


def test_individual_vehicle_speed_limits_enforced() -> None:
    """Fast and slow vehicles each accelerate up to and never exceed their own v_max_i."""
    model = NagelSchreckenbergModel.from_state(
        road_length=100,
        max_speed=5,
        slow_max_speed=3,
        slowdown_prob=0.0,
        positions=[0, 50],
        speeds=[0, 0],
        vehicle_classes=[VEHICLE_CLASS_FAST, VEHICLE_CLASS_SLOW],
    )

    assert np.array_equal(model.vehicle_classes, np.array([0, 1]))
    assert model.vehicle_class_names == ("fast", "slow")
    assert np.array_equal(model.vehicle_max_speeds, np.array([5, 3]))

    expected_fast = [1, 2, 3, 4, 5, 5, 5]
    expected_slow = [1, 2, 3, 3, 3, 3, 3]
    for exp_f, exp_s in zip(expected_fast, expected_slow):
        model.step()
        assert int(model.speeds[0]) == exp_f
        assert int(model.speeds[1]) == exp_s


def test_from_state_sorts_classes_and_limits_with_positions() -> None:
    """Unsorted explicit vehicles keep positions, speeds, classes, and limits aligned."""
    model = NagelSchreckenbergModel.from_state(
        road_length=30,
        max_speed=6,
        slow_max_speed=2,
        slowdown_prob=0.0,
        positions=[20, 4, 12],
        speeds=[2, 5, 1],
        vehicle_classes=[VEHICLE_CLASS_SLOW, VEHICLE_CLASS_FAST, VEHICLE_CLASS_SLOW],
    )
    assert np.array_equal(model.positions, np.array([4, 12, 20]))
    assert np.array_equal(model.speeds, np.array([5, 1, 2]))
    assert np.array_equal(model.vehicle_classes, np.array([0, 1, 1]))
    assert np.array_equal(model.vehicle_max_speeds, np.array([6, 2, 2]))
    assert model.vehicle_class_names == ("fast", "slow", "slow")


def test_all_fast_and_all_slow_configurations_match_homogeneous_theory() -> None:
    """0% slow matches homogeneous fast Eq. (6); 100% slow matches homogeneous slow Eq. (6)."""
    road_length = 60

    # All-fast (0% slow): v_max = 5
    cfg_fast = SimulationConfig.from_vehicle_count(
        road_length=road_length,
        num_vehicles=8,
        max_speed=5,
        slow_max_speed=3,
        slow_fraction=0.0,
        slowdown_prob=0.0,
        warmup_steps=150,
        steps=60,
        seed=10,
    )
    res_fast = run_simulation(cfg_fast)
    assert not cfg_fast.is_heterogeneous
    assert cfg_fast.effective_homogeneous_max_speed == 5
    assert res_fast.num_fast_vehicles == 8
    assert res_fast.num_slow_vehicles == 0
    assert res_fast.mean_flow == pytest.approx(
        deterministic_exact_flow(res_fast.actual_density, 5), abs=1e-12
    )
    assert math.isnan(res_fast.slow_mean_speed)

    # All-slow (100% slow): v_max = 3
    cfg_slow = SimulationConfig.from_vehicle_count(
        road_length=road_length,
        num_vehicles=8,
        max_speed=5,
        slow_max_speed=3,
        slow_fraction=1.0,
        slowdown_prob=0.0,
        warmup_steps=150,
        steps=60,
        seed=10,
    )
    cfg_hom_3 = SimulationConfig.from_vehicle_count(
        road_length=road_length,
        num_vehicles=8,
        max_speed=3,
        slow_fraction=0.0,
        slowdown_prob=0.0,
        warmup_steps=150,
        steps=60,
        seed=10,
    )
    res_slow = run_simulation(cfg_slow)
    res_hom_3 = run_simulation(cfg_hom_3)

    assert not cfg_slow.is_heterogeneous
    assert cfg_slow.effective_homogeneous_max_speed == 3
    assert res_slow.num_fast_vehicles == 0
    assert res_slow.num_slow_vehicles == 8
    assert res_slow.actual_slow_fraction == 1.0
    assert math.isnan(res_slow.fast_mean_speed)
    assert res_slow.mean_flow == pytest.approx(
        deterministic_exact_flow(res_slow.actual_density, 3), abs=1e-12
    )
    assert np.array_equal(res_slow.step_flows, res_hom_3.step_flows)
    assert np.array_equal(res_slow.final_positions, res_hom_3.final_positions)


def test_mixed_population_moving_bottleneck_platooning_without_overtaking() -> None:
    """In single-lane traffic without overtaking, a slow leader caps a fast follower's speed."""
    # Fast car at x=0 behind slow car at x=10 on L=60, p=0.0.
    model = NagelSchreckenbergModel.from_state(
        road_length=60,
        max_speed=5,
        slow_max_speed=3,
        slowdown_prob=0.0,
        positions=[0, 10],
        speeds=[5, 3],
        vehicle_classes=[VEHICLE_CLASS_FAST, VEHICLE_CLASS_SLOW],
    )
    for _ in range(30):
        model.step()
        # No overtaking: fast car stays behind slow car in cyclic order, gap >= 0.
        assert np.unique(model.positions).size == 2
        assert int(np.sum(model.compute_gaps())) == 58

    # After catching up, both cars travel at the slow leader's speed (3 cells/step).
    for _ in range(15):
        metrics = model.step()
        assert int(model.speeds[0]) == 3
        assert int(model.speeds[1]) == 3
        assert metrics.mean_speed == pytest.approx(3.0)
        assert metrics.flow == pytest.approx(6 / 60)


def test_deterministic_heterogeneous_deviates_from_homogeneous_eq6() -> None:
    """Homogeneous fast Eq. (6) overpredicts steady-state flow in mixed single-lane traffic."""
    cfg = SimulationConfig.from_vehicle_count(
        road_length=100,
        num_vehicles=10,  # rho = 0.10 < rho_c_fast = 1/6
        max_speed=5,
        slow_max_speed=3,
        slow_fraction=0.20,  # 2 slow vehicles act as moving bottlenecks
        slowdown_prob=0.0,
        warmup_steps=300,
        steps=100,
        seed=42,
    )
    res = run_simulation(cfg)
    hom_fast_eq6 = deterministic_exact_flow(res.actual_density, 5)  # 0.50

    assert cfg.is_heterogeneous
    # Platooning behind slow vehicles caps steady-state flow well below 0.50 (at ~0.30).
    assert res.mean_flow < hom_fast_eq6 - 0.15
    assert res.mean_flow == pytest.approx(res.actual_density * 3.0, abs=1e-12)


@pytest.mark.parametrize("slow_fraction", [0.10, 0.25, 0.50, 0.75])
@pytest.mark.parametrize("speed_mode", ["zero", "random", "max"])
@pytest.mark.parametrize("slowdown_prob", [0.0, 0.3])
def test_heterogeneous_invariants_class_conservation_collisions_and_limits(
    slow_fraction: float,
    speed_mode: str,
    slowdown_prob: float,
) -> None:
    """Verify class conservation, individual limits, collision-freeness, and cyclic order."""
    cfg = SimulationConfig(
        road_length=50,
        density=0.40,  # N = 20
        max_speed=6,
        slow_max_speed=2,
        slow_fraction=slow_fraction,
        slowdown_prob=slowdown_prob,
        steps=80,
        warmup_steps=0,
        seed=123,
        initial_layout="random",
        initial_speed_mode=speed_mode,  # type: ignore[arg-type]
    )
    model = NagelSchreckenbergModel(cfg)
    initial_classes = model.vehicle_classes
    initial_max_speeds = model.vehicle_max_speeds
    expected_n = cfg.num_vehicles
    expected_slow = cfg.num_slow_vehicles
    expected_fast = cfg.num_fast_vehicles

    # Initial speeds must already obey per-vehicle speed limits.
    assert np.all(model.speeds >= 0)
    assert np.all(model.speeds <= initial_max_speeds)

    for _ in range(80):
        old_positions = model.positions
        old_gaps = model.compute_gaps()
        metrics = model.step()

        new_positions = model.positions
        new_speeds = model.speeds
        class_grid = model.to_class_grid()
        road_grid = model.to_road_grid()

        # Vehicle & class conservation
        assert model.num_vehicles == expected_n
        assert model.num_slow_vehicles == expected_slow
        assert model.num_fast_vehicles == expected_fast
        assert np.array_equal(model.vehicle_classes, initial_classes)
        assert np.array_equal(model.vehicle_max_speeds, initial_max_speeds)
        assert int(np.count_nonzero(class_grid == VEHICLE_CLASS_FAST)) == expected_fast
        assert int(np.count_nonzero(class_grid == VEHICLE_CLASS_SLOW)) == expected_slow
        assert np.array_equal(class_grid >= 0, road_grid >= 0)

        # Collision prevention & periodic boundaries
        assert np.unique(new_positions).size == expected_n
        assert np.all((new_positions >= 0) & (new_positions < cfg.road_length))
        assert int(np.sum(model.compute_gaps())) == cfg.road_length - expected_n

        # Individual speed limits & braking bound
        assert np.all(new_speeds >= 0)
        assert np.all(new_speeds <= initial_max_speeds)
        assert np.all(new_speeds <= old_gaps)

        # Parallel periodic movement & exact flow identity
        assert np.array_equal((old_positions + new_speeds) % cfg.road_length, new_positions)
        assert metrics.flow == pytest.approx(metrics.actual_density * metrics.mean_speed)


def test_reproducible_class_assignment_single_and_ensemble() -> None:
    """Same seed produces identical class layouts; different seeds vary class placement."""
    base = dict(
        road_length=80,
        density=0.25,  # N = 20
        max_speed=5,
        slow_max_speed=3,
        slow_fraction=0.35,  # 7 slow, 13 fast
        slowdown_prob=0.3,
        warmup_steps=40,
        steps=60,
        initial_layout="uniform",
        initial_speed_mode="random",
    )

    r1 = run_simulation(SimulationConfig(seed=99, **base), record_space_time=True)
    r2 = run_simulation(SimulationConfig(seed=99, **base), record_space_time=True)
    r3 = run_simulation(SimulationConfig(seed=100, **base), record_space_time=True)

    assert r1.vehicle_classes is not None and r2.vehicle_classes is not None and r3.vehicle_classes is not None
    assert np.array_equal(r1.vehicle_classes, r2.vehicle_classes)
    assert np.array_equal(r1.vehicle_max_speeds, r2.vehicle_max_speeds)
    assert np.array_equal(r1.step_flows, r2.step_flows)
    assert r1.space_time_class_grid is not None and r2.space_time_class_grid is not None
    assert np.array_equal(r1.space_time_class_grid, r2.space_time_class_grid)

    # Different seed preserves counts but chooses a different class assignment.
    assert r3.num_slow_vehicles == r1.num_slow_vehicles == 7
    assert not np.array_equal(r1.vehicle_classes, r3.vehicle_classes)

    # Ensemble reproducibility and replicate replay preserve heterogeneous config.
    ens1 = run_ensemble(SimulationConfig(seed=555, **base), num_runs=5)
    ens2 = run_ensemble(SimulationConfig(seed=555, **base), num_runs=5)
    assert ens1.num_slow_vehicles == 7
    assert ens1.num_fast_vehicles == 13
    assert ens1.mean_flow == ens2.mean_flow
    assert np.array_equal(ens1.run_flows, ens2.run_flows)

    replay = run_simulation(SimulationConfig(seed=ens1.run_seeds[3], **base))
    assert replay.mean_flow == ens1.run_flows[3]
    assert replay.mean_speed == ens1.run_mean_speeds[3]


def test_heterogeneous_empty_and_full_roads() -> None:
    """Empty and fully occupied roads behave cleanly with heterogeneous settings."""
    cfg_empty = SimulationConfig(
        road_length=40,
        density=0.0,
        max_speed=5,
        slow_max_speed=3,
        slow_fraction=0.5,
        slowdown_prob=0.3,
        warmup_steps=10,
        steps=20,
        seed=1,
    )
    res_empty = run_simulation(cfg_empty, record_space_time=True)
    assert res_empty.num_vehicles == 0
    assert res_empty.num_fast_vehicles == 0
    assert res_empty.num_slow_vehicles == 0
    assert res_empty.mean_flow == 0.0
    assert math.isnan(res_empty.mean_speed)
    assert math.isnan(res_empty.actual_slow_fraction)
    assert math.isnan(res_empty.fast_mean_speed)
    assert math.isnan(res_empty.slow_mean_speed)
    assert res_empty.space_time_class_grid is not None
    assert np.all(res_empty.space_time_class_grid == -1)

    cfg_full = SimulationConfig(
        road_length=30,
        density=1.0,
        max_speed=5,
        slow_max_speed=3,
        slow_fraction=0.5,
        slowdown_prob=0.3,
        warmup_steps=0,
        steps=20,
        seed=1,
        initial_speed_mode="max",
    )
    res_full = run_simulation(cfg_full)
    assert res_full.num_vehicles == 30
    assert res_full.num_fast_vehicles == 15
    assert res_full.num_slow_vehicles == 15
    assert res_full.actual_slow_fraction == pytest.approx(0.5)
    assert res_full.mean_flow == 0.0
    assert res_full.mean_speed == 0.0
    assert res_full.fast_mean_speed == 0.0
    assert res_full.slow_mean_speed == 0.0


def test_snapshot_exposes_classes_and_speed_limits_for_ui() -> None:
    """model.snapshot() provides complete JSON-safe per-vehicle and lattice views."""
    cfg = SimulationConfig(
        road_length=20,
        density=0.3,  # N = 6
        max_speed=5,
        slow_max_speed=3,
        slow_fraction=0.5,  # 3 fast, 3 slow
        slowdown_prob=0.2,
        seed=7,
    )
    model = NagelSchreckenbergModel(cfg)
    model.step()
    snap = model.snapshot()

    assert snap["step"] == 1
    assert snap["num_vehicles"] == 6
    assert snap["num_fast_vehicles"] == 3
    assert snap["num_slow_vehicles"] == 3
    assert snap["is_heterogeneous"] is True
    assert len(snap["positions"]) == 6
    assert len(snap["speeds"]) == 6
    assert len(snap["vehicle_classes"]) == 6
    assert len(snap["vehicle_class_names"]) == 6
    assert set(snap["vehicle_class_names"]) == {"fast", "slow"}
    assert set(snap["vehicle_max_speeds"]) == {3, 5}
    assert len(snap["road_grid"]) == 20
    assert len(snap["class_grid"]) == 20


@pytest.mark.parametrize(
    "kwargs,exc_type",
    [
        ({"slow_fraction": -0.01}, ValueError),
        ({"slow_fraction": 1.01}, ValueError),
        ({"slow_fraction": float("nan")}, ValueError),
        ({"slow_fraction": float("inf")}, ValueError),
        ({"slow_fraction": True}, TypeError),
        ({"slow_fraction": "0.5"}, TypeError),
        ({"slow_max_speed": 0}, ValueError),
        ({"slow_max_speed": -3}, ValueError),
        ({"slow_max_speed": True}, TypeError),
        ({"slow_max_speed": 2.5}, TypeError),
        ({"max_speed": 4, "slow_max_speed": 5}, ValueError),
        ({"max_speed": 2, "slow_fraction": 0.5}, ValueError),  # default slow_max_speed=3 > 2
    ],
)
def test_invalid_vehicle_class_parameters_rejected(
    kwargs: dict[str, object], exc_type: type[Exception]
) -> None:
    """Invalid slow_fraction or slow_max_speed parameters raise clear exceptions."""
    with pytest.raises(exc_type):
        SimulationConfig(**kwargs)  # type: ignore[arg-type]
