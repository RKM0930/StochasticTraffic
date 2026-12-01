"""Automated tests for Experiments A/B/C, Verification, exports, plots, and limits.

Covers:
- Experiment A (Fundamental Diagram): multi-p sweep, actual densities, SD/SEM, PNG/CSV/JSON
- Experiment B (Slow Vehicle Impact): 0%..100% slow sweep, actual fractions, PNG/CSV/JSON
- Experiment C (Parameter Sensitivity): max_speed, slowdown_prob, and road_length sweeps
- Deterministic Verification endpoint: exact Eq. (6) match, critical density, PNG/CSV/JSON
- Decimal-string run_seeds in JSON exports (no 64-bit precision loss)
- Resource limits & cooperative job cancellation
"""

from __future__ import annotations

import csv
import io
import json
import time
import pytest

from web.app import create_app
from web.experiments import (
    MAX_EXP_ROAD_LENGTH,
    MAX_EXP_RUNS,
    VERIFICATION_TOLERANCE,
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


@pytest.fixture()
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _wait_for_job(client, job_id: str, timeout_sec: float = 15.0) -> dict:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        resp = client.get(f"/api/experiments/{job_id}")
        assert resp.status_code == 200
        data = resp.get_json()
        if data["status"] in ("completed", "cancelled", "failed"):
            return data
        time.sleep(0.03)
    raise AssertionError(f"Job {job_id} did not finish within {timeout_sec}s.")


def test_experiment_a_fundamental_diagram_and_exports(client) -> None:
    """Experiment A computes flow/speed vs. density across p values and exports CSV/JSON/PNG."""
    start = client.post(
        "/api/experiments/start",
        json={
            "experiment_type": "fundamental_diagram",
            "road_length": 48,
            "max_speed": 5,
            "slow_fraction": 0.0,
            "slowdown_probs": [0.0, 0.3],
            "densities": [0.0, 0.125, 0.25, 0.5, 1.0],
            "warmup_steps": 60,
            "steps": 40,
            "num_runs": 3,
            "seed": "18446744073709551615",
        },
    )
    assert start.status_code == 202
    job_id = start.get_json()["job_id"]
    job = _wait_for_job(client, job_id)
    assert job["status"] == "completed"

    res = job["result"]
    assert res["experiment_type"] == "fundamental_diagram"
    assert res["config"]["seed_str"] == "18446744073709551615"
    assert len(res["rows"]) == 10  # 2 probs * 5 densities

    # Empty-road row has flow 0 and mean_speed null (JSON-safe)
    empty_row = next(r for r in res["rows"] if r["actual_density"] == 0.0)
    assert empty_row["mean_flow"] == 0.0
    assert empty_row["mean_speed"] is None

    # Every row stores run_seeds as exact decimal strings
    for row in res["rows"]:
        assert len(row["run_seeds"]) == 3
        assert all(isinstance(s, str) and s.isdigit() for s in row["run_seeds"])

    # Export CSV
    csv_resp = client.get(f"/api/experiments/{job_id}/export.csv")
    assert csv_resp.status_code == 200
    csv_text = csv_resp.get_data(as_text=True)
    assert "# experiment_type: fundamental_diagram" in csv_text
    assert "# config_json:" in csv_text
    data_lines = [line for line in csv_text.splitlines() if not line.startswith("#")]
    parsed_rows = list(csv.DictReader(io.StringIO("\n".join(data_lines))))
    assert len(parsed_rows) == 10

    # Export strict JSON
    json_resp = client.get(f"/api/experiments/{job_id}/export.json")
    assert json_resp.status_code == 200
    raw_json = json_resp.get_data(as_text=True)
    assert "NaN" not in raw_json
    parsed_json = json.loads(raw_json)
    assert parsed_json["experiment_type"] == "fundamental_diagram"
    assert len(parsed_json["rows"]) == 10

    # Render PNG plots
    for plot_name in ("flow_density", "speed_density"):
        png_resp = client.get(f"/api/experiments/{job_id}/plot/{plot_name}.png")
        assert png_resp.status_code == 200
        assert png_resp.mimetype == "image/png"
        assert png_resp.get_data().startswith(PNG_MAGIC)


def test_experiment_b_slow_vehicle_impact(client) -> None:
    """Experiment B sweeps slow-vehicle proportion 0%..100% with statistical uncertainty."""
    start = client.post(
        "/api/experiments/start",
        json={
            "experiment_type": "slow_vehicle_impact",
            "road_length": 60,
            "density": 0.20,  # N = 12 -> exact for 0, 0.25, 0.5, 0.75, 1.0
            "max_speed": 5,
            "slow_max_speed": 2,
            "slowdown_prob": 0.2,
            "slow_fractions": [0.0, 0.25, 0.50, 1.0],
            "warmup_steps": 80,
            "steps": 60,
            "num_runs": 4,
            "seed": 2026,
        },
    )
    assert start.status_code == 202
    job_id = start.get_json()["job_id"]
    job = _wait_for_job(client, job_id)
    assert job["status"] == "completed"

    rows = job["result"]["rows"]
    assert len(rows) == 4
    assert rows[0]["actual_slow_fraction"] == pytest.approx(0.0)
    assert rows[-1]["actual_slow_fraction"] == pytest.approx(1.0)
    # All-fast flow exceeds all-slow flow in this low-moderate density regime
    assert rows[0]["mean_flow"] > rows[-1]["mean_flow"]

    for plot_name in ("slow_flow", "slow_speed"):
        png_resp = client.get(f"/api/experiments/{job_id}/plot/{plot_name}.png?download=1")
        assert png_resp.status_code == 200
        assert png_resp.get_data().startswith(PNG_MAGIC)
        assert "attachment;" in png_resp.headers.get("Content-Disposition", "")


@pytest.mark.parametrize(
    "sweep_parameter,sweep_values",
    [
        ("max_speed", [2, 4, 6]),
        ("slowdown_prob", [0.0, 0.25, 0.5]),
        ("road_length", [40, 80, 120]),
    ],
)
def test_experiment_c_parameter_sensitivity_all_three_modes(
    client, sweep_parameter: str, sweep_values: list
) -> None:
    """Experiment C supports sweeping max_speed, slowdown_prob, and road_length."""
    start = client.post(
        "/api/experiments/start",
        json={
            "experiment_type": "parameter_sensitivity",
            "sweep_parameter": sweep_parameter,
            "sweep_values": sweep_values,
            "road_length": 60,
            "density": 0.20,
            "max_speed": 5,
            "slow_fraction": 0.0,
            "slowdown_prob": 0.25,
            "warmup_steps": 40,
            "steps": 40,
            "num_runs": 2,
            "seed": 77,
        },
    )
    assert start.status_code == 202
    job_id = start.get_json()["job_id"]
    job = _wait_for_job(client, job_id)
    assert job["status"] == "completed"
    rows = job["result"]["rows"]
    assert [r["parameter_value"] for r in rows] == sweep_values
    png = client.get(f"/api/experiments/{job_id}/plot/sensitivity_flow.png")
    assert png.status_code == 200
    assert png.get_data().startswith(PNG_MAGIC)


def test_verification_endpoint_passes_exact_eq6_and_exports(client) -> None:
    """Deterministic verification matches J(rho) = min(rho*v_max, 1-rho) to tolerance."""
    resp = client.post(
        "/api/verification/run",
        json={
            "road_length": 60,
            "max_speed": 5,
            "warmup_steps": 120,
            "steps": 50,
            "seed": 42,
        },
    )
    assert resp.status_code == 200
    job = resp.get_json()
    assert job["status"] == "completed"

    res = job["result"]
    assert res["all_passed"] is True
    assert res["critical_density"] == pytest.approx(1 / 6)
    assert res["max_theoretical_flow"] == pytest.approx(5 / 6)
    assert res["max_abs_flow_error"] <= VERIFICATION_TOLERANCE
    assert "not empirical" in res["verification_vs_validation_note"].lower()
    assert "upper-bound" in res["analytical_domain_note"].lower()

    job_id = job["job_id"]
    assert client.get(f"/api/experiments/{job_id}/plot/verification_comparison.png").get_data().startswith(PNG_MAGIC)
    assert client.get(f"/api/experiments/{job_id}/export.csv").status_code == 200
    assert client.get(f"/api/experiments/{job_id}/export.json").status_code == 200


def test_experiment_resource_limits_and_validation(client) -> None:
    """Resource budgets and invalid inputs return HTTP 400 before running simulations."""
    bad_requests = [
        {"experiment_type": "unknown"},
        {
            "experiment_type": "fundamental_diagram",
            "road_length": MAX_EXP_ROAD_LENGTH + 1,
        },
        {
            "experiment_type": "slow_vehicle_impact",
            "num_runs": MAX_EXP_RUNS + 1,
        },
        {
            "experiment_type": "fundamental_diagram",
            "slowdown_probs": [0.0, 0.1, 0.2, 0.3, 0.4],  # > max 4 curves
        },
        {
            # Exceeds MAX_TOTAL_SIM_STEPS (2,500,000): 4 * 20 * 50 * 2000 = 8,000,000
            "experiment_type": "fundamental_diagram",
            "road_length": 100,
            "densities": [i / 20 for i in range(20)],
            "slowdown_probs": [0.0, 0.1, 0.2, 0.3],
            "warmup_steps": 1000,
            "steps": 1000,
            "num_runs": 50,
        },
        {
            # Sweeping max_speed below configured slow_max_speed when slow_fraction > 0
            "experiment_type": "parameter_sensitivity",
            "sweep_parameter": "max_speed",
            "sweep_values": [2, 4, 6],
            "slow_fraction": 0.5,
            "slow_max_speed": 3,
        },
    ]
    for payload in bad_requests:
        resp = client.post("/api/experiments/start", json=payload)
        assert resp.status_code == 400, f"Expected 400 for {payload}, got {resp.status_code}"


def test_experiment_cancellation(client) -> None:
    """A running background experiment responds to POST /cancel cleanly."""
    start = client.post(
        "/api/experiments/start",
        json={
            "experiment_type": "fundamental_diagram",
            "road_length": 200,
            "densities": [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7],
            "slowdown_probs": [0.1, 0.2, 0.3, 0.4],
            "warmup_steps": 300,
            "steps": 300,
            "num_runs": 30,
            "seed": 123,
        },
    )
    assert start.status_code == 202
    job_id = start.get_json()["job_id"]

    cancel_resp = client.post(f"/api/experiments/{job_id}/cancel")
    assert cancel_resp.status_code == 200

    final_job = _wait_for_job(client, job_id)
    assert final_job["status"] in ("cancelled", "completed")
    if final_job["status"] == "cancelled":
        assert final_job["result"] is None
        assert client.get(f"/api/experiments/{job_id}/export.csv").status_code == 409
