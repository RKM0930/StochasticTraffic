"""Automated tests for the Flask live simulation API, presets, and offline assets.

Covers:
- HTML index rendering & offline asset verification (zero external URLs)
- Health, limits, and all 7 verified demo presets
- Simulation initialization, stepping, reset, and stale-revision protection (409)
- Reproducibility across reset & exact 64-bit decimal-string seed preservation
- JSON safety (no NaN/Infinity tokens) on empty and fully occupied roads
- Heterogeneous vehicle visualization payloads (classes, speed limits, grids)
- Parameter validation, live resource limits, and bounded history memory caps
- Analytical reference restrictions exposed via the API
"""

from __future__ import annotations

import json
import re
import pytest

from web.app import create_app
from web.session import (
    JS_MAX_SAFE_INTEGER,
    MAX_HISTORY_POINTS,
    MAX_LIVE_ROAD_LENGTH,
    MAX_SPACE_TIME_ROWS,
    MAX_STEP_BATCH,
)


@pytest.fixture()
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_index_html_served_offline_with_zero_external_assets(client) -> None:
    """Main page loads locally and references zero external http/https assets."""
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Stochastic Traffic Flow Laboratory" in html
    # No external CDN links for scripts, stylesheets, or fonts.
    assert not re.search(r'(src|href)\s*=\s*["\']https?://', html, flags=re.IGNORECASE)


def test_health_and_presets_endpoints(client) -> None:
    """Health reports offline status + limits; all 7 required presets exist and initialize."""
    health = client.get("/api/health")
    assert health.status_code == 200
    hdata = health.get_json()
    assert hdata["status"] == "ok"
    assert hdata["offline"] is True
    assert hdata["live_limits"]["max_road_length"] == MAX_LIVE_ROAD_LENGTH

    presets_resp = client.get("/api/presets")
    assert presets_resp.status_code == 200
    presets = presets_resp.get_json()["presets"]
    preset_ids = {p["id"] for p in presets}
    assert preset_ids == {
        "light_traffic",
        "moderate_traffic",
        "heavy_congestion",
        "deterministic",
        "stop_and_go_waves",
        "slow_bottleneck",
        "complete_gridlock",
    }

    for preset in presets:
        init_resp = client.post("/api/sim/init", json={"preset_id": preset["id"]})
        assert init_resp.status_code == 200
        state = init_resp.get_json()
        assert state["preset_id"] == preset["id"]
        assert state["snapshot"]["step"] == 0


def test_step_reset_reproducibility_and_stale_revision_guard(client) -> None:
    """Step advances deterministically; reset reproduces exact sequence; stale rev returns 409."""
    init_resp = client.post(
        "/api/sim/init",
        json={
            "road_length": 60,
            "density": 0.25,
            "max_speed": 5,
            "slow_max_speed": 3,
            "slow_fraction": 0.2,
            "slowdown_prob": 0.3,
            "seed": 42,
        },
    )
    assert init_resp.status_code == 200
    state0 = init_resp.get_json()
    rev1 = state0["revision"]
    assert state0["snapshot"]["step"] == 0
    assert state0["instantaneous"]["flow"] is None
    assert state0["averaged"]["steps_averaged"] == 0
    assert state0["averaged"]["mean_flow"] is None

    # Advance 5 steps with valid revision
    step1 = client.post("/api/sim/step", json={"count": 5, "revision": rev1})
    assert step1.status_code == 200
    s1 = step1.get_json()
    assert s1["snapshot"]["step"] == 5
    assert s1["averaged"]["steps_averaged"] == 5
    assert len(s1["history"]) == 5
    assert len(s1["space_time"]) == 6  # t=0 + 5 steps

    # Reset increments revision and reproduces exact trajectory after 5 steps
    reset_resp = client.post("/api/sim/reset")
    assert reset_resp.status_code == 200
    reset_state = reset_resp.get_json()
    rev2 = reset_state["revision"]
    assert rev2 == rev1 + 1
    assert reset_state["snapshot"]["step"] == 0
    assert reset_state["snapshot"]["positions"] == state0["snapshot"]["positions"]
    assert reset_state["snapshot"]["vehicle_classes"] == state0["snapshot"]["vehicle_classes"]

    # Stale revision from before reset is rejected with 409 Conflict
    stale_resp = client.post("/api/sim/step", json={"count": 1, "revision": rev1})
    assert stale_resp.status_code == 409
    assert stale_resp.get_json()["code"] == "stale_revision"
    assert stale_resp.get_json()["current_revision"] == rev2

    # Replay 5 steps under new revision -> identical positions, speeds, flows
    step2 = client.post("/api/sim/step", json={"count": 5, "revision": rev2})
    assert step2.status_code == 200
    s2 = step2.get_json()
    assert s2["snapshot"]["positions"] == s1["snapshot"]["positions"]
    assert s2["snapshot"]["speeds"] == s1["snapshot"]["speeds"]
    assert s2["averaged"]["mean_flow"] == pytest.approx(s1["averaged"]["mean_flow"])


def test_large_64bit_seed_precision_preserved_as_decimal_string(client) -> None:
    """Seeds exceeding JS Number.MAX_SAFE_INTEGER round-trip without losing precision."""
    huge_seed_str = "18446744073709551615"  # 2**64 - 1 > 9007199254740991
    assert int(huge_seed_str) > JS_MAX_SAFE_INTEGER

    resp1 = client.post(
        "/api/sim/init",
        json={"road_length": 50, "density": 0.2, "slowdown_prob": 0.3, "seed": huge_seed_str},
    )
    assert resp1.status_code == 200
    data1 = resp1.get_json()
    # Represented as exact string (never rounded to float/53-bit int).
    assert data1["config"]["seed"] == huge_seed_str
    assert data1["config"]["seed_str"] == huge_seed_str

    # Neighboring seed differing only in the least significant digit must differ!
    huge_seed_minus_one = "18446744073709551614"
    resp2 = client.post(
        "/api/sim/init",
        json={"road_length": 50, "density": 0.2, "slowdown_prob": 0.3, "seed": huge_seed_minus_one},
    )
    assert resp2.status_code == 200
    data2 = resp2.get_json()
    assert data2["config"]["seed"] == huge_seed_minus_one
    assert data2["snapshot"]["positions"] != data1["snapshot"]["positions"]


def test_empty_road_and_full_gridlock_json_safety(client) -> None:
    """Empty road serializes undefined speeds/percentages as JSON null; gridlock halts cleanly."""
    # Empty road (rho = 0)
    empty_init = client.post(
        "/api/sim/init",
        json={
            "road_length": 40,
            "density": 0.0,
            "slow_fraction": 0.5,
            "slowdown_prob": 0.3,
            "seed": 7,
        },
    )
    assert empty_init.status_code == 200
    step_resp = client.post("/api/sim/step", json={"count": 3})
    assert step_resp.status_code == 200
    raw = step_resp.get_data(as_text=True)
    assert "NaN" not in raw
    assert "Infinity" not in raw

    parsed = json.loads(raw)
    assert parsed["snapshot"]["num_vehicles"] == 0
    assert parsed["snapshot"]["actual_slow_fraction"] is None
    assert parsed["instantaneous"]["flow"] == 0.0
    assert parsed["instantaneous"]["mean_speed"] is None
    assert parsed["instantaneous"]["stopped_percent"] is None
    assert parsed["averaged"]["mean_flow"] == 0.0
    assert parsed["averaged"]["mean_speed"] is None

    # Full gridlock (rho = 1)
    full_init = client.post("/api/sim/init", json={"preset_id": "complete_gridlock"})
    assert full_init.status_code == 200
    full_step = client.post("/api/sim/step", json={"count": 2})
    assert full_step.status_code == 200
    fdata = full_step.get_json()
    assert fdata["snapshot"]["num_vehicles"] == 60
    assert fdata["instantaneous"]["flow"] == 0.0
    assert fdata["instantaneous"]["mean_speed"] == 0.0
    assert fdata["instantaneous"]["stopped_vehicles"] == 60
    assert fdata["instantaneous"]["stopped_percent"] == pytest.approx(100.0)


def test_heterogeneous_visualization_data_and_analytical_restrictions(client) -> None:
    """Mixed traffic exposes classes, limits, class grids, and marks homogeneous ref N/A."""
    resp = client.post("/api/sim/init", json={"preset_id": "slow_bottleneck"})
    assert resp.status_code == 200
    data = resp.get_json()

    snap = data["snapshot"]
    assert snap["is_heterogeneous"] is True
    assert snap["num_slow_vehicles"] == 2
    assert snap["num_fast_vehicles"] == 10
    assert len(snap["vehicle_classes"]) == 12
    assert set(snap["vehicle_class_names"]) == {"fast", "slow"}
    assert set(snap["vehicle_max_speeds"]) == {2, 5}
    assert len(snap["road_grid"]) == 80
    assert len(snap["class_grid"]) == 80
    assert data["space_time"][0]["class_grid"] == snap["class_grid"]

    # Homogeneous analytical reference MUST NOT apply to mixed population.
    assert data["analytical_reference"]["applicable"] is False

    # Dilute homogeneous stochastic config labels Eq. (7) as approximate upper bound.
    dilute = client.post(
        "/api/sim/init",
        json={
            "road_length": 100,
            "density": 0.05,
            "max_speed": 5,
            "slow_fraction": 0.0,
            "slowdown_prob": 0.2,
            "seed": 1,
        },
    ).get_json()
    assert dilute["analytical_reference"]["applicable"] is True
    assert dilute["analytical_reference"]["formula"] == "stochastic_free_flow_eq7"
    assert "approximate upper-bound" in dilute["analytical_reference"]["reason"].lower()

    # p = 1.0 MUST mark analytical reference not applicable.
    p_one = client.post(
        "/api/sim/init",
        json={"road_length": 80, "density": 0.1, "slowdown_prob": 1.0, "seed": 1},
    ).get_json()
    assert p_one["analytical_reference"]["applicable"] is False


def test_bounded_history_and_live_resource_limit_validation(client) -> None:
    """Bounded history caps prevent memory growth; invalid parameters return 400."""
    # Invalid configs & resource limits
    bad_payloads = [
        {"road_length": 0},
        {"road_length": MAX_LIVE_ROAD_LENGTH + 1},
        {"density": 1.5},
        {"max_speed": 20},
        {"max_speed": 3, "slow_max_speed": 5},
        {"slow_fraction": -0.1},
        {"slowdown_prob": 1.2},
        {"seed": "not-a-number"},
        {"seed": -5},
        {"preset_id": "nonexistent"},
    ]
    for bad in bad_payloads:
        r = client.post("/api/sim/init", json=bad)
        assert r.status_code == 400, f"Expected 400 for {bad}, got {r.status_code}"

    # Invalid step counts
    assert client.post("/api/sim/step", json={"count": 0}).status_code == 400
    assert client.post("/api/sim/step", json={"count": MAX_STEP_BATCH + 1}).status_code == 400
    assert client.post("/api/sim/step", json={"count": True}).status_code == 400

    # Verify history and space_time stay strictly bounded after >500 steps
    client.post("/api/sim/init", json={"road_length": 20, "density": 0.2, "seed": 1})
    for _ in range(28):  # 28 * 20 = 560 steps > MAX_HISTORY_POINTS (500)
        resp = client.post("/api/sim/step", json={"count": 20})
        assert resp.status_code == 200
    final_state = resp.get_json()
    assert final_state["snapshot"]["step"] == 560
    assert len(final_state["history"]) == MAX_HISTORY_POINTS
    assert len(final_state["space_time"]) == MAX_SPACE_TIME_ROWS
