"""Verification tests for the exact deterministic flow-density theory and stochastic limits.

Covers:
- Equation (6): J(rho) = min(rho * v_max, 1 - rho) at p = 0 across free-flow,
  critical, and congested regimes for multiple v_max values (including Rule 184)
- Exact deterministic mean speed v_bar(rho) = min(v_max, (1 - rho) / rho)
- Critical density peak flow J_max = v_max / (v_max + 1) at rho_c = 1 / (v_max + 1)
- Independence of steady-state deterministic flow from initial layout & speeds
- Necessity of warm-up period to eliminate initial transients
- Dilute stochastic free-flow behavior relative to Equation (7): J ≈ rho * (v_max - p)
"""

from __future__ import annotations

import math
import pytest

from traffic_sim import (
    SimulationConfig,
    deterministic_critical_density,
    deterministic_exact_flow,
    deterministic_exact_mean_speed,
    run_ensemble,
    run_simulation,
    stochastic_free_flow_approximation,
)


@pytest.mark.parametrize("max_speed", [1, 2, 3, 5, 7])
def test_deterministic_fundamental_diagram_matches_eq6_exactly(max_speed: int) -> None:
    """Verify J(rho) = min(rho * v_max, 1 - rho) across the full density range."""
    # Choose road_length as a multiple of (v_max + 1) so rho_c is realized exactly.
    road_length = 12 * (max_speed + 1)
    rho_c = deterministic_critical_density(max_speed)
    n_crit = road_length // (max_speed + 1)

    vehicle_counts = sorted(
        {
            0,
            1,
            max(1, n_crit // 2),
            max(1, n_crit - 1),
            n_crit,
            min(road_length - 1, n_crit + 1),
            road_length // 2,
            (3 * road_length) // 4,
            road_length - 1,
            road_length,
        }
    )

    for num_vehicles in vehicle_counts:
        cfg = SimulationConfig.from_vehicle_count(
            road_length=road_length,
            num_vehicles=num_vehicles,
            max_speed=max_speed,
            slowdown_prob=0.0,
            warmup_steps=2 * road_length,
            steps=100,
            seed=42,
            initial_layout="random",
            initial_speed_mode="zero",
        )
        res = run_simulation(cfg)
        rho = res.actual_density

        expected_flow = deterministic_exact_flow(rho, max_speed)
        expected_speed = deterministic_exact_mean_speed(rho, max_speed)

        assert res.mean_flow == pytest.approx(expected_flow, abs=1e-12)
        if num_vehicles == 0:
            assert math.isnan(res.mean_speed)
            assert math.isnan(expected_speed)
        else:
            assert res.mean_speed == pytest.approx(expected_speed, abs=1e-12)

    # Confirm the exact peak flow occurs at critical density rho_c.
    cfg_crit = SimulationConfig.from_vehicle_count(
        road_length=road_length,
        num_vehicles=n_crit,
        max_speed=max_speed,
        slowdown_prob=0.0,
        warmup_steps=2 * road_length,
        steps=50,
        seed=42,
    )
    cfg_below = SimulationConfig.from_vehicle_count(
        road_length=road_length,
        num_vehicles=n_crit - 1,
        max_speed=max_speed,
        slowdown_prob=0.0,
        warmup_steps=2 * road_length,
        steps=50,
        seed=42,
    )
    cfg_above = SimulationConfig.from_vehicle_count(
        road_length=road_length,
        num_vehicles=n_crit + 1,
        max_speed=max_speed,
        slowdown_prob=0.0,
        warmup_steps=2 * road_length,
        steps=50,
        seed=42,
    )

    j_crit = run_simulation(cfg_crit).mean_flow
    j_below = run_simulation(cfg_below).mean_flow
    j_above = run_simulation(cfg_above).mean_flow

    assert cfg_crit.actual_density == pytest.approx(rho_c)
    assert j_crit == pytest.approx(max_speed / (max_speed + 1), abs=1e-12)
    assert j_crit > j_below
    assert j_crit > j_above


@pytest.mark.parametrize("layout", ["random", "uniform", "clustered"])
@pytest.mark.parametrize("speed_mode", ["zero", "random", "max"])
def test_deterministic_steady_state_independent_of_initial_conditions(
    layout: str, speed_mode: str
) -> None:
    """After sufficient warm-up, p=0 steady-state flow matches Eq. (6) for any initialization."""
    road_length = 60
    max_speed = 5
    for num_vehicles in (5, 10, 15, 30, 48):
        cfg = SimulationConfig.from_vehicle_count(
            road_length=road_length,
            num_vehicles=num_vehicles,
            max_speed=max_speed,
            slowdown_prob=0.0,
            warmup_steps=3 * road_length,
            steps=60,
            seed=314,
            initial_layout=layout,  # type: ignore[arg-type]
            initial_speed_mode=speed_mode,  # type: ignore[arg-type]
        )
        res = run_simulation(cfg)
        expected = deterministic_exact_flow(res.actual_density, max_speed)
        assert res.mean_flow == pytest.approx(expected, abs=1e-12)


def test_warmup_eliminates_clustered_transient_bias() -> None:
    """Without warm-up, a clustered jam underestimates steady-state flow; warm-up removes bias."""
    base = dict(
        road_length=100,
        density=0.25,
        max_speed=5,
        slowdown_prob=0.0,
        steps=10,
        seed=1,
        initial_layout="clustered",
        initial_speed_mode="zero",
    )
    exact_flow = deterministic_exact_flow(0.25, 5)  # 1 - 0.25 = 0.75

    res_no_warmup = run_simulation(SimulationConfig(warmup_steps=0, **base))
    res_with_warmup = run_simulation(SimulationConfig(warmup_steps=150, **base))

    assert res_no_warmup.mean_flow < exact_flow - 0.2
    assert res_with_warmup.mean_flow == pytest.approx(exact_flow, abs=1e-12)


def test_stochastic_dilute_free_flow_behavior_relative_to_eq7() -> None:
    """At very low density and small p, simulated flow closely tracks Eq. (7) from below."""
    cfg = SimulationConfig(
        road_length=500,
        density=0.02,  # 10 vehicles on 500 cells -> average gap ~ 49 >> v_max = 5
        max_speed=5,
        slowdown_prob=0.2,
        warmup_steps=200,
        steps=1000,
        seed=2026,
    )
    ens = run_ensemble(cfg, num_runs=10)
    eq7_approx = stochastic_free_flow_approximation(
        ens.actual_density, cfg.max_speed, cfg.slowdown_prob
    )
    det_exact = deterministic_exact_flow(ens.actual_density, cfg.max_speed)

    # Stochastic braking strictly reduces flow relative to deterministic p = 0.
    assert ens.mean_flow < det_exact
    # In the dilute limit, ensemble flow should lie closely near rho * (v_max - p).
    assert abs(ens.mean_flow - eq7_approx) / eq7_approx < 0.03
