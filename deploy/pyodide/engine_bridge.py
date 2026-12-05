"""In-browser Pyodide bridge matching the Flask routes in ``web/app.py``.

Delegates strictly to the unmodified ``traffic_sim``, ``web.session``, and
``web.experiments`` modules so every calculation runs in Python with NumPy
PCG64 and serializes with strict RFC 8259 JSON (``allow_nan=False``).
"""

from __future__ import annotations

import json
from typing import Any

from traffic_sim import to_json
from web.experiments import ExperimentManager
from web.session import SimulationSession, StaleRevisionError, parse_live_config

_session = SimulationSession(initial_preset_id="moderate_traffic")
_experiments = ExperimentManager()


def _response(ok: bool, status: int, data: Any) -> str:
    return to_json({"ok": ok, "status": status, "data": data}, indent=None)


def dispatch(action: str, payload_json: str = "{}") -> str:
    """Dispatch a TrafficAPI action and return a strict RFC 8259 JSON envelope."""
    try:
        payload = json.loads(payload_json) if payload_json else {}
    except Exception:
        return _response(False, 400, {"error": "Request body must be valid JSON."})

    if action == "get_state":
        return _response(True, 200, _session.get_state())

    if action == "init":
        if not isinstance(payload, dict):
            return _response(False, 400, {"error": "Request body must be valid JSON."})
        try:
            config, preset_id = parse_live_config(payload)
            state = _session.initialize(config, preset_id=preset_id)
            return _response(True, 200, state)
        except (TypeError, ValueError) as exc:
            return _response(False, 400, {"error": str(exc)})

    if action == "reset":
        state = _session.reset()
        return _response(True, 200, state)

    if action == "step":
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return _response(False, 400, {"error": "Request body must be a JSON object."})

        raw_count = payload.get("count", 1)
        raw_rev = payload.get("revision")

        if raw_rev is not None and (isinstance(raw_rev, bool) or not isinstance(raw_rev, int)):
            return _response(False, 400, {"error": "revision must be an integer."})

        try:
            state = _session.step(count=raw_count, expected_revision=raw_rev)
            return _response(True, 200, state)
        except StaleRevisionError as exc:
            return _response(
                False,
                409,
                {
                    "error": str(exc),
                    "code": "stale_revision",
                    "current_revision": exc.actual,
                },
            )
        except (TypeError, ValueError) as exc:
            return _response(False, 400, {"error": str(exc)})

    if action == "run_verification":
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return _response(False, 400, {"error": "Request body must be a JSON object."})
        try:
            job = _experiments.run_verification(payload)
            return _response(True, 200, job.to_status_dict())
        except (TypeError, ValueError) as exc:
            return _response(False, 400, {"error": str(exc)})

    return _response(False, 400, {"error": f"Unknown action: {action!r}"})
