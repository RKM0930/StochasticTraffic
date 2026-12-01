"""Automated verification tests for Phase 2 scientific hardening and serialization.

Covers:
- Rejecting misleading dilute free-flow approximation at slowdown_prob == 1.0
- Analytical-reference applicability (homogeneous vs. heterogeneous, p=0, p=1, congested)
- Rejecting non-integer positions, speeds, and vehicle classes in from_state (no truncation)
- Preserving internal NaN for undefined empty-road metrics while serializing safely to JSON null
- Rejecting bool / NaN inputs in analytical helper functions
"""

from __future__ import annotations

import json
import math
import numpy as np
import pytest

from traffic_sim import (
    VEHICLE_CLASS_FAST,
    VEHICLE_CLASS_SLOW,
    NagelSchreckenbergModel,
    SimulationConfig,
    compute_analytical_reference,
    deterministic_critical_density,
    deterministic_exact_flow,
    deterministic_exact_mean_speed,
    run_ensemble,
    run_simulation,
    sanitize_for_json,
    stochastic_free_flow_approximation,
    to_json,
)


def test_dilute_free_flow_approximation_rejects_p_equals_one() -> None:
    """Eq. (7) must reject slowdown_prob == 1.0 due to non-ergodic cancellation."""
    with pytest.raises(ValueError, match="\\[0.0, 1.0\\)"):
        stochastic_free_flow_approximation(density=0.05, max_speed=5, slowdown_prob=1.0)

    # Strictly below 1.0 remains valid.
    assert stochastic_free_flow_approximation(0.05, 5, 0.0) == pytest.approx(0.25)
    assert stochastic_free_flow_approximation(0.05, 5, 0.99) == pytest.approx(0.05 * 4.01)


def test_analytical_functions_reject_booleans_and_non_finite() -> None:
    """Analytical reference functions reject bool and NaN/Inf inputs cleanly."""
    with pytest.raises(ValueError):
        deterministic_exact_flow(True, 5)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        deterministic_exact_flow(float("nan"), 5)
    with pytest.raises(ValueError):
        deterministic_exact_mean_speed(False, 5)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        stochastic_free_flow_approximation(0.1, 5, True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        stochastic_free_flow_approximation(0.1, 5, float("nan"))
    with pytest.raises(ValueError):
        deterministic_critical_density(True)  # type: ignore[arg-type]


def test_analytical_reference_applicability_guards() -> None:
    """compute_analytical_reference never misapplies homogeneous equations."""
    # 1. Homogeneous deterministic (all fast) -> Eq. (6) applies with v_max=5
    ref_hom_det = compute_analytical_reference(
        SimulationConfig(road_length=100, density=0.25, max_speed=5, slowdown_prob=0.0)
    )
    assert ref_hom_det.applicable is True
    assert ref_hom_det.formula == "deterministic_exact_eq6"
    assert ref_hom_det.effective_max_speed == 5
    assert ref_hom_det.reference_flow == pytest.approx(0.75)

    # 2. All-slow deterministic (100% slow) -> effectively homogeneous with v_max=3
    ref_all_slow = compute_analytical_reference(
        SimulationConfig(
            road_length=100,
            density=0.20,
            max_speed=5,
            slow_max_speed=3,
            slow_fraction=1.0,
            slowdown_prob=0.0,
        )
    )
    assert ref_all_slow.applicable is True
    assert ref_all_slow.formula == "deterministic_exact_eq6"
    assert ref_all_slow.effective_max_speed == 3
    assert ref_all_slow.reference_flow == pytest.approx(0.60)

    # 3. Mixed heterogeneous population at p=0 -> Eq. (6) MUST NOT apply
    ref_het_det = compute_analytical_reference(
        SimulationConfig(
            road_length=100,
            density=0.10,
            max_speed=5,
            slow_max_speed=3,
            slow_fraction=0.25,
            slowdown_prob=0.0,
        )
    )
    assert ref_het_det.applicable is False
    assert ref_het_det.formula is None
    assert math.isnan(ref_het_det.reference_flow)
    assert "heterogeneous" in ref_het_det.reason.lower()

    # 4. Mixed heterogeneous population at p=0.2 -> Eq. (7) MUST NOT apply
    ref_het_stoch = compute_analytical_reference(
        SimulationConfig(
            road_length=100,
            density=0.05,
            max_speed=5,
            slow_max_speed=3,
            slow_fraction=0.5,
            slowdown_prob=0.2,
        )
    )
    assert ref_het_stoch.applicable is False
    assert ref_het_stoch.formula is None
    assert math.isnan(ref_het_stoch.reference_flow)

    # 5. Homogeneous p = 1.0 -> Eq. (7) MUST NOT apply
    ref_p_one = compute_analytical_reference(
        SimulationConfig(road_length=100, density=0.05, max_speed=5, slowdown_prob=1.0)
    )
    assert ref_p_one.applicable is False
    assert ref_p_one.formula is None
    assert math.isnan(ref_p_one.reference_flow)
    assert "non-ergodic" in ref_p_one.reason.lower()

    # 6. Homogeneous dilute stochastic (rho < rho_c, 0 < p < 1) -> Eq. (7) applies
    ref_dilute = compute_analytical_reference(
        SimulationConfig(road_length=100, density=0.05, max_speed=5, slowdown_prob=0.2)
    )
    assert ref_dilute.applicable is True
    assert ref_dilute.formula == "stochastic_free_flow_eq7"
    assert ref_dilute.reference_flow == pytest.approx(0.05 * 4.8)

    # 7. Homogeneous congested stochastic (rho >= rho_c) -> dilute Eq. (7) MUST NOT apply
    ref_congested = compute_analytical_reference(
        SimulationConfig(road_length=100, density=0.25, max_speed=5, slowdown_prob=0.3)
    )
    assert ref_congested.applicable is False
    assert ref_congested.formula is None
    assert math.isnan(ref_congested.reference_flow)


@pytest.mark.parametrize(
    "bad_positions,bad_speeds,bad_classes,exc_type",
    [
        ([1.5, 4.2], [0, 1], None, TypeError),
        ([1.0, 4.0], [0, 1], None, TypeError),
        (np.array([1.0, 4.0]), [0, 1], None, TypeError),
        ([0, 4], [1.7, 2.3], None, TypeError),
        ([0, 4], [1.0, 2.0], None, TypeError),
        ([0, 4], np.array([1.0, 2.0]), None, TypeError),
        ([True, False], [0, 1], None, TypeError),
        ([0, 4], [True, False], None, TypeError),
        (np.array([True, False]), [0, 1], None, TypeError),
        (["0", "4"], [0, 1], None, TypeError),
        ("04", [0, 1], None, TypeError),
        ([[0, 4]], [0, 1], None, ValueError),
        ([0, 4], [0, 1], [0.0, 1.0], TypeError),
        ([0, 4], [0, 1], [True, False], TypeError),
        ([0, 4], [0, 1], [0, 2], ValueError),
        ([0, 4], [0, 1], [0], ValueError),
        # Slow car with initial speed 4 exceeds slow_max_speed=3
        ([0, 4], [4, 2], [VEHICLE_CLASS_SLOW, VEHICLE_CLASS_FAST], ValueError),
    ],
)
def test_from_state_rejects_non_integer_and_invalid_inputs_without_truncation(
    bad_positions: object,
    bad_speeds: object,
    bad_classes: object,
    exc_type: type[Exception],
) -> None:
    """from_state rejects floats, booleans, strings, bad classes, and class-speed violations."""
    with pytest.raises(exc_type):
        NagelSchreckenbergModel.from_state(
            road_length=20,
            max_speed=5,
            slow_max_speed=3,
            slowdown_prob=0.0,
            positions=bad_positions,  # type: ignore[arg-type]
            speeds=bad_speeds,  # type: ignore[arg-type]
            vehicle_classes=bad_classes,  # type: ignore[arg-type]
        )


def test_undefined_empty_road_metrics_preserve_nan_internally_and_serialize_to_null() -> None:
    """Empty roads keep math.nan in Python objects and serialize strictly to JSON null."""
    cfg = SimulationConfig(
        road_length=20,
        density=0.0,
        max_speed=5,
        slow_max_speed=3,
        slow_fraction=0.5,
        slowdown_prob=0.3,
        warmup_steps=5,
        steps=4,
        seed=42,
    )
    model = NagelSchreckenbergModel(cfg)
    step_metrics = model.step()
    result = run_simulation(cfg, record_space_time=True)
    ensemble = run_ensemble(cfg, num_runs=3)
    ref = compute_analytical_reference(cfg)

    # Internal Python representation preserves math.nan for undefined quantities.
    assert math.isnan(step_metrics.mean_speed)
    assert math.isnan(result.mean_speed)
    assert math.isnan(result.speed_std)
    assert math.isnan(result.actual_slow_fraction)
    assert math.isnan(ensemble.mean_speed)
    assert math.isnan(ensemble.speed_std)
    assert math.isnan(ensemble.speed_sem)
    assert math.isnan(ref.reference_flow)

    # Strict JSON serialization converts every NaN to null and never emits NaN tokens.
    for obj in (step_metrics, result, ensemble, ref, model.snapshot()):
        raw_json = to_json(obj)
        assert "NaN" not in raw_json
        assert "Infinity" not in raw_json
        parsed = json.loads(raw_json)
        assert isinstance(parsed, dict)

    parsed_step = json.loads(to_json(step_metrics))
    assert parsed_step["flow"] == 0.0
    assert parsed_step["mean_speed"] is None

    parsed_result = json.loads(to_json(result))
    assert parsed_result["mean_flow"] == 0.0
    assert parsed_result["mean_speed"] is None
    assert parsed_result["speed_std"] is None
    assert parsed_result["actual_slow_fraction"] is None
    assert parsed_result["fast_mean_speed"] is None
    assert parsed_result["slow_mean_speed"] is None
    assert parsed_result["step_mean_speeds"] == [None, None, None, None]

    parsed_ens = json.loads(to_json(ensemble))
    assert parsed_ens["mean_flow"] == 0.0
    assert parsed_ens["mean_speed"] is None
    assert parsed_ens["speed_std"] is None
    assert parsed_ens["speed_sem"] is None
    assert parsed_ens["run_mean_speeds"] == [None, None, None]

    # Direct sanitizer also handles numpy floating NaN/Inf cleanly.
    sanitized = sanitize_for_json(
        {"nan": np.float64("nan"), "inf": float("inf"), "ok": np.int64(7)}
    )
    assert sanitized == {"nan": None, "inf": None, "ok": 7}
