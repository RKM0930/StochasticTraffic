"""Flask web application factory and JSON/export API routes.

The Flask layer is intentionally thin: every simulation step, verification check,
and statistical sweep delegates strictly to the Python ``traffic_sim`` engine.
All JSON responses are serialized with ``allow_nan=False`` so undefined metrics
always map cleanly to RFC 8259 JSON ``null``.
"""

from __future__ import annotations

from typing import Any
from flask import Flask, Response, render_template, request

from traffic_sim import to_json
from web.experiments import (
    ExperimentManager,
    export_job_to_csv,
    export_job_to_json,
    get_experiment_limits,
)
from web.plotting import render_experiment_plot
from web.presets import get_presets_list
from web.research_data import load_research_results
from web.session import (
    SimulationSession,
    StaleRevisionError,
    get_live_limits,
    parse_live_config,
)


def _json_response(payload: Any, status: int = 200) -> Response:
    """Return a strict RFC 8259 JSON Flask Response (``allow_nan=False``)."""
    body = to_json(payload, indent=None)
    return Response(body, status=status, mimetype="application/json")


def create_app() -> Flask:
    """Create and configure the offline StochasticTraffic Flask application."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )

    session = SimulationSession(initial_preset_id="moderate_traffic")
    experiments = ExperimentManager()

    # Expose managers on app.extensions for clean testing/inspection.
    app.extensions["traffic_session"] = session
    app.extensions["traffic_experiments"] = experiments

    @app.get("/")
    def index() -> str:
        return render_template("index.html")

    @app.get("/api/health")
    def health() -> Response:
        return _json_response(
            {
                "status": "ok",
                "offline": True,
                "live_limits": get_live_limits(),
                "experiment_limits": get_experiment_limits(),
            }
        )

    @app.get("/api/presets")
    def presets() -> Response:
        return _json_response({"presets": get_presets_list()})

    @app.get("/api/research/results")
    def research_results() -> Response:
        try:
            cached = app.extensions.get("research_results_cache")
            if cached is None:
                cached = load_research_results()
                app.extensions["research_results_cache"] = cached
            return _json_response(cached, status=200)
        except FileNotFoundError as exc:
            return _json_response({"error": str(exc)}, status=500)

    @app.get("/api/sim/state")
    def sim_state() -> Response:
        return _json_response(session.get_state())

    @app.post("/api/sim/init")
    def sim_init() -> Response:
        payload = request.get_json(silent=True)
        if payload is None:
            return _json_response({"error": "Request body must be valid JSON."}, status=400)
        try:
            config, preset_id = parse_live_config(payload)
            state = session.initialize(config, preset_id=preset_id)
            return _json_response(state, status=200)
        except (TypeError, ValueError) as exc:
            return _json_response({"error": str(exc)}, status=400)

    @app.post("/api/sim/reset")
    def sim_reset() -> Response:
        state = session.reset()
        return _json_response(state, status=200)

    @app.post("/api/sim/step")
    def sim_step() -> Response:
        payload = request.get_json(silent=True)
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return _json_response({"error": "Request body must be a JSON object."}, status=400)

        raw_count = payload.get("count", 1)
        raw_rev = payload.get("revision")

        if raw_rev is not None and (isinstance(raw_rev, bool) or not isinstance(raw_rev, int)):
            return _json_response({"error": "revision must be an integer."}, status=400)

        try:
            state = session.step(count=raw_count, expected_revision=raw_rev)
            return _json_response(state, status=200)
        except StaleRevisionError as exc:
            return _json_response(
                {
                    "error": str(exc),
                    "code": "stale_revision",
                    "current_revision": exc.actual,
                },
                status=409,
            )
        except (TypeError, ValueError) as exc:
            return _json_response({"error": str(exc)}, status=400)

    @app.get("/api/experiments/limits")
    def experiment_limits() -> Response:
        return _json_response(
            {
                "live_limits": get_live_limits(),
                "experiment_limits": get_experiment_limits(),
            }
        )

    @app.post("/api/experiments/start")
    def experiment_start() -> Response:
        payload = request.get_json(silent=True)
        if payload is None:
            return _json_response({"error": "Request body must be valid JSON."}, status=400)
        try:
            job = experiments.start_experiment(payload, wait=False)
            return _json_response(job.to_status_dict(), status=202)
        except RuntimeError as exc:
            return _json_response({"error": str(exc), "code": "job_in_progress"}, status=409)
        except (TypeError, ValueError) as exc:
            return _json_response({"error": str(exc)}, status=400)

    @app.get("/api/experiments/<job_id>")
    def experiment_status(job_id: str) -> Response:
        job = experiments.get_job(job_id)
        if job is None:
            return _json_response({"error": f"Unknown job_id: {job_id!r}."}, status=404)
        return _json_response(job.to_status_dict(), status=200)

    @app.post("/api/experiments/<job_id>/cancel")
    def experiment_cancel(job_id: str) -> Response:
        job = experiments.cancel_job(job_id)
        if job is None:
            return _json_response({"error": f"Unknown job_id: {job_id!r}."}, status=404)
        return _json_response(job.to_status_dict(), status=200)

    @app.get("/api/experiments/<job_id>/export.csv")
    def experiment_export_csv(job_id: str) -> Response:
        job = experiments.get_job(job_id)
        if job is None:
            return _json_response({"error": f"Unknown job_id: {job_id!r}."}, status=404)
        try:
            filename, csv_text = export_job_to_csv(job)
        except ValueError as exc:
            return _json_response({"error": str(exc)}, status=409)
        return Response(
            csv_text,
            status=200,
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/experiments/<job_id>/export.json")
    def experiment_export_json(job_id: str) -> Response:
        job = experiments.get_job(job_id)
        if job is None:
            return _json_response({"error": f"Unknown job_id: {job_id!r}."}, status=404)
        try:
            filename, json_text = export_job_to_json(job)
        except ValueError as exc:
            return _json_response({"error": str(exc)}, status=409)
        return Response(
            json_text,
            status=200,
            mimetype="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/experiments/<job_id>/plot/<plot_name>.png")
    def experiment_plot_png(job_id: str, plot_name: str) -> Response:
        job = experiments.get_job(job_id)
        if job is None:
            return _json_response({"error": f"Unknown job_id: {job_id!r}."}, status=404)
        if job.status != "completed" or job.result is None:
            return _json_response(
                {"error": "Plot is available only after the job completes."}, status=409
            )
        try:
            png_bytes = render_experiment_plot(job.result, plot_name)
        except ValueError as exc:
            return _json_response({"error": str(exc)}, status=400)

        headers: dict[str, str] = {"Cache-Control": "no-store"}
        if request.args.get("download") == "1":
            filename = f"stochastic_traffic_{plot_name}_{job.job_id}.png"
            headers["Content-Disposition"] = f'attachment; filename="{filename}"'
        return Response(png_bytes, status=200, mimetype="image/png", headers=headers)

    @app.post("/api/verification/run")
    def verification_run() -> Response:
        payload = request.get_json(silent=True)
        if payload is None:
            payload = {}
        try:
            job = experiments.run_verification(payload)
            return _json_response(job.to_status_dict(), status=200)
        except (TypeError, ValueError) as exc:
            return _json_response({"error": str(exc)}, status=400)

    return app
