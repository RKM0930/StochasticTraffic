"""Automated tests for simulation reproducibility, RNG isolation, and determinism.

Covers:
- Bit-for-bit reproducibility of single runs for identical seeds
- Distinct stochastic trajectories for different seeds
- Isolation from NumPy's legacy global random state
- Ensemble reproducibility and exact per-replicate replay via child seeds
- Complete seed-invariance of deterministic (p = 0) dynamics from fixed initial states
"""

from __future__ import annotations

import numpy as np

from traffic_sim import (
    NagelSchreckenbergModel,
    SimulationConfig,
    run_ensemble,
    run_simulation,
)


def test_single_run_reproducibility_with_same_seed() -> None:
    """Two runs with the same configuration and seed are bit-for-bit identical."""
    cfg = SimulationConfig(
        road_length=80,
        density=0.25,
        max_speed=5,
        slowdown_prob=0.3,
        steps=100,
        warmup_steps=50,
        seed=42,
        initial_layout="random",
        initial_speed_mode="random",
    )

    res1 = run_simulation(cfg, record_space_time=True)
    # Perturb legacy global NumPy RNG between runs to confirm strict isolation.
    np.random.seed(99999)
    _ = np.random.random(100)
    res2 = run_simulation(cfg, record_space_time=True)

    assert res1.mean_flow == res2.mean_flow
    assert res1.mean_speed == res2.mean_speed
    assert np.array_equal(res1.step_flows, res2.step_flows)
    assert np.array_equal(res1.step_mean_speeds, res2.step_mean_speeds)
    assert np.array_equal(res1.final_positions, res2.final_positions)
    assert np.array_equal(res1.final_speeds, res2.final_speeds)
    assert res1.space_time_grid is not None and res2.space_time_grid is not None
    assert np.array_equal(res1.space_time_grid, res2.space_time_grid)


def test_different_seeds_produce_distinct_stochastic_trajectories() -> None:
    """Different integer seeds produce independent stochastic trajectories."""
    base = dict(
        road_length=100,
        density=0.3,
        max_speed=5,
        slowdown_prob=0.35,
        steps=80,
        warmup_steps=40,
        initial_layout="uniform",
        initial_speed_mode="zero",
    )
    res_a = run_simulation(SimulationConfig(seed=101, **base))
    res_b = run_simulation(SimulationConfig(seed=202, **base))

    assert not np.array_equal(res_a.step_flows, res_b.step_flows)
    assert not np.array_equal(res_a.final_positions, res_b.final_positions)


def test_ensemble_reproducibility_and_individual_replicate_replay() -> None:
    """Ensemble runs reproduce identically from a base seed and replay per child seed."""
    cfg = SimulationConfig(
        road_length=60,
        density=0.25,
        max_speed=5,
        slowdown_prob=0.3,
        steps=60,
        warmup_steps=30,
        seed=777,
    )
    ens1 = run_ensemble(cfg, num_runs=5)
    ens2 = run_ensemble(cfg, num_runs=5)

    assert ens1.run_seeds == ens2.run_seeds
    assert len(set(ens1.run_seeds)) == 5
    assert ens1.mean_flow == ens2.mean_flow
    assert ens1.flow_std == ens2.flow_std
    assert np.array_equal(ens1.run_flows, ens2.run_flows)
    assert np.array_equal(ens1.run_mean_speeds, ens2.run_mean_speeds)

    # Replaying replicate #2 standalone with its child seed must match exactly.
    child_seed = ens1.run_seeds[2]
    replay_cfg = SimulationConfig(
        road_length=cfg.road_length,
        density=cfg.density,
        max_speed=cfg.max_speed,
        slowdown_prob=cfg.slowdown_prob,
        steps=cfg.steps,
        warmup_steps=cfg.warmup_steps,
        seed=child_seed,
    )
    replay = run_simulation(replay_cfg)
    assert replay.mean_flow == ens1.run_flows[2]
    assert replay.mean_speed == ens1.run_mean_speeds[2]


def test_deterministic_p_zero_is_seed_invariant_for_fixed_initial_state() -> None:
    """When p=0 and initial state is fixed, stepping never depends on the RNG seed."""
    for layout in ("uniform", "clustered"):
        for speed_mode in ("zero", "max"):
            res_1 = run_simulation(
                SimulationConfig(
                    road_length=50,
                    density=0.3,
                    max_speed=5,
                    slowdown_prob=0.0,
                    steps=60,
                    warmup_steps=20,
                    seed=1,
                    initial_layout=layout,  # type: ignore[arg-type]
                    initial_speed_mode=speed_mode,  # type: ignore[arg-type]
                )
            )
            res_2 = run_simulation(
                SimulationConfig(
                    road_length=50,
                    density=0.3,
                    max_speed=5,
                    slowdown_prob=0.0,
                    steps=60,
                    warmup_steps=20,
                    seed=999999,
                    initial_layout=layout,  # type: ignore[arg-type]
                    initial_speed_mode=speed_mode,  # type: ignore[arg-type]
                )
            )
            assert np.array_equal(res_1.step_flows, res_2.step_flows)
            assert np.array_equal(res_1.final_positions, res_2.final_positions)
            assert np.array_equal(res_1.final_speeds, res_2.final_speeds)

    # Also verify directly via from_state with two arbitrary seeds.
    m1 = NagelSchreckenbergModel.from_state(
        road_length=25, max_speed=4, slowdown_prob=0.0,
        positions=[0, 3, 4, 10, 17, 22], speeds=[2, 0, 4, 1, 3, 2], seed=1
    )
    m2 = NagelSchreckenbergModel.from_state(
        road_length=25, max_speed=4, slowdown_prob=0.0,
        positions=[0, 3, 4, 10, 17, 22], speeds=[2, 0, 4, 1, 3, 2], seed=54321
    )
    for _ in range(50):
        s1 = m1.step()
        s2 = m2.step()
        assert s1 == s2
        assert np.array_equal(m1.positions, m2.positions)
        assert np.array_equal(m1.speeds, m2.speeds)
