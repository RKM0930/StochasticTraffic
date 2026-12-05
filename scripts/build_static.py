"""Build a deployable static + Pyodide bundle in ``dist/`` for Vercel / static hosts.

Uses Python 3 standard library only so it runs cleanly on Vercel build containers
without needing ``pip install`` of Flask/Matplotlib/NumPy. When ``numpy`` is
available (for example in the local ``.venv``), it uses ``web.research_data``
directly; otherwise it runs the exact same JSON assembly and deterministic curve
formulas using stdlib math.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import re
import shutil
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = REPO_ROOT / "dist"
DEPLOY_PYODIDE_DIR = REPO_ROOT / "deploy" / "pyodide"

URL_FOR_STATIC_RE = re.compile(
    r"""\{\{\s*url_for\(\s*['"]static['"]\s*,\s*filename\s*=\s*['"]([^'"]+)['"]\s*\)\s*\}\}"""
)

PYTHON_BUNDLE_SOURCES: list[tuple[str, Path]] = [
    ("traffic_sim/__init__.py", REPO_ROOT / "traffic_sim" / "__init__.py"),
    ("traffic_sim/config.py", REPO_ROOT / "traffic_sim" / "config.py"),
    ("traffic_sim/metrics.py", REPO_ROOT / "traffic_sim" / "metrics.py"),
    ("traffic_sim/model.py", REPO_ROOT / "traffic_sim" / "model.py"),
    ("traffic_sim/serialization.py", REPO_ROOT / "traffic_sim" / "serialization.py"),
    ("web/presets.py", REPO_ROOT / "web" / "presets.py"),
    ("web/session.py", REPO_ROOT / "web" / "session.py"),
    ("web/experiments.py", REPO_ROOT / "web" / "experiments.py"),
    ("engine_bridge.py", DEPLOY_PYODIDE_DIR / "engine_bridge.py"),
]


def _sanitize_stdlib(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return None if not math.isfinite(value) else value
    if isinstance(value, dict):
        return {str(k): _sanitize_stdlib(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_stdlib(item) for item in value]
    raise TypeError(f"Unsupported type for JSON sanitization: {type(value).__name__}")


def _build_exact_curve_stdlib(max_speed: int, num_points: int = 121) -> dict[str, Any]:
    densities = [i / (num_points - 1) for i in range(num_points)]
    flows = [float(min(rho * max_speed, 1.0 - rho)) for rho in densities]
    speeds = [
        None if rho == 0.0 else float(min(float(max_speed), (1.0 - rho) / rho))
        for rho in densities
    ]
    return {
        "max_speed": max_speed,
        "critical_density": 1.0 / (max_speed + 1),
        "densities": densities,
        "flows": flows,
        "speeds": speeds,
    }


def _load_research_results_payload() -> dict[str, Any]:
    # Prefer the repository's canonical loader when numpy is available.
    try:
        sys.path.insert(0, str(REPO_ROOT))
        from web.research_data import load_research_results  # noqa: PLC0415

        return load_research_results()
    except ModuleNotFoundError:
        pass

    research_root = REPO_ROOT / "research"
    agg_root = research_root / "data" / "aggregated"
    cfg_root = research_root / "config"

    def _read_json(path: Path) -> dict[str, Any]:
        if not path.is_file():
            raise FileNotFoundError(f"Required research artifact not found: {path}")
        return json.loads(path.read_text(encoding="utf-8"))

    manifest = _read_json(cfg_root / "experiment_manifest.json")
    exp_a = _read_json(agg_root / "exp_a_fundamental_diagram_summary.json")
    exp_b = _read_json(agg_root / "exp_b_stochastic_sensitivity_summary.json")
    exp_c = _read_json(agg_root / "exp_c_heterogeneous_traffic_summary.json")
    exp_d = _read_json(agg_root / "exp_d_verification_summary.json")
    exp_e = _read_json(agg_root / "exp_e_convergence_summary.json")
    exp_f = _read_json(agg_root / "exp_f_finite_size_summary.json")

    exp_a_vmax = int(exp_a["config"]["max_speed"])
    det_vmax_list = [int(v) for v in exp_d["config"]["deterministic_max_speeds"]]

    payload: dict[str, Any] = {
        "source": "precomputed_research_artifacts",
        "provenance": {
            "generated_at_utc": manifest.get("generated_at_utc"),
            "master_seed": manifest.get("master_seed"),
            "git_commit_at_run": manifest.get("git_commit_at_run"),
            "model_status_note": manifest.get("model_status_note"),
            "artifact_directory": "research/data/aggregated/",
            "index_document": "research/INDEX.md",
            "reproduction_command": "python research/run_all_experiments.py",
        },
        "exact_references": {
            str(v): _build_exact_curve_stdlib(v)
            for v in sorted(set(det_vmax_list + [exp_a_vmax]))
        },
        "exp_a": {
            "config": exp_a["config"],
            "peak_summary": exp_a["peak_summary"],
            "rows": [
                {
                    "slowdown_prob": r["slowdown_prob"],
                    "actual_density": r["actual_density"],
                    "num_vehicles": r["num_vehicles"],
                    "flow_mean": r["flow_mean"],
                    "flow_ci95_half": r["flow_ci95_half"],
                    "flow_std": r["flow_std"],
                    "speed_mean": r["speed_mean"],
                    "speed_ci95_half": r["speed_ci95_half"],
                }
                for r in exp_a["rows"]
            ],
        },
        "exp_b": {
            "config": exp_b["config"],
            "rows": [
                {
                    "regime": r["regime"],
                    "actual_density": r["actual_density"],
                    "num_vehicles": r["num_vehicles"],
                    "slowdown_prob": r["slowdown_prob"],
                    "flow_mean": r["flow_mean"],
                    "flow_ci95_half": r["flow_ci95_half"],
                    "speed_mean": r["speed_mean"],
                    "speed_ci95_half": r["speed_ci95_half"],
                }
                for r in exp_b["rows"]
            ],
        },
        "exp_c": {
            "config": exp_c["config"],
            "rows": [
                {
                    "density_label": r["density_label"],
                    "num_vehicles": r["num_vehicles"],
                    "actual_density": r["actual_density"],
                    "num_slow_vehicles": r["num_slow_vehicles"],
                    "actual_slow_fraction": r["actual_slow_fraction"],
                    "flow_mean": r["flow_mean"],
                    "flow_ci95_half": r["flow_ci95_half"],
                    "speed_mean": r["speed_mean"],
                    "speed_ci95_half": r["speed_ci95_half"],
                    "fast_speed_mean": r["fast_speed_mean"],
                    "slow_speed_mean": r["slow_speed_mean"],
                }
                for r in exp_c["rows"]
            ],
        },
        "exp_d": {
            "config": exp_d["config"],
            "deterministic_all_passed": exp_d["deterministic_all_passed"],
            "deterministic_case_count": exp_d["deterministic_case_count"],
            "deterministic_max_abs_flow_error": exp_d["deterministic_max_abs_flow_error"],
            "deterministic_rows": [
                {
                    "max_speed": r["max_speed"],
                    "initial_layout": r["initial_layout"],
                    "num_vehicles": r["num_vehicles"],
                    "actual_density": r["actual_density"],
                    "simulated_flow": r["simulated_flow"],
                    "theoretical_flow": r["theoretical_flow"],
                    "abs_flow_error": r["abs_flow_error"],
                    "passed": r["passed"],
                }
                for r in exp_d["deterministic_rows"]
            ],
        },
        "exp_e": {
            "config": exp_e["config"],
            "warmup_rows": [
                {
                    "initial_layout": r["initial_layout"],
                    "warmup_steps": r["warmup_steps"],
                    "flow_mean": r["flow_mean"],
                    "flow_ci95_half": r["flow_ci95_half"],
                }
                for r in exp_e["warmup_rows"]
            ],
            "measurement_rows": [
                {
                    "measurement_steps": r["measurement_steps"],
                    "flow_mean": r["flow_mean"],
                    "flow_std": r["flow_std"],
                    "flow_sem": r["flow_sem"],
                    "flow_ci95_half": r["flow_ci95_half"],
                    "mean_naive_within_run_se": r["mean_naive_within_run_se"],
                    "mean_lag1_flow_autocorr": r["mean_lag1_flow_autocorr"],
                }
                for r in exp_e["measurement_rows"]
            ],
        },
        "exp_f": {
            "config": exp_f["config"],
            "rows": [
                {
                    "road_length": r["road_length"],
                    "num_vehicles": r["num_vehicles"],
                    "actual_density": r["actual_density"],
                    "warmup_steps": r["warmup_steps"],
                    "flow_mean": r["flow_mean"],
                    "flow_std": r["flow_std"],
                    "flow_ci95_half": r["flow_ci95_half"],
                    "speed_mean": r["speed_mean"],
                }
                for r in exp_f["rows"]
            ],
        },
    }
    return _sanitize_stdlib(payload)


def build_static_site(output_dir: Path = DIST_DIR) -> None:
    if output_dir.exists():
        shutil.rmtree(output_dir)

    static_css_dir = output_dir / "static" / "css"
    static_js_dir = output_dir / "static" / "js"
    data_dir = output_dir / "data"
    static_css_dir.mkdir(parents=True, exist_ok=True)
    static_js_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    # 1. Render index.html with relative static paths (keeps web/templates/index.html untouched).
    template_html = (REPO_ROOT / "web" / "templates" / "index.html").read_text(encoding="utf-8")
    rendered_html = URL_FOR_STATIC_RE.sub(r"./static/\1", template_html)
    if "{{" in rendered_html or "{%" in rendered_html:
        raise RuntimeError("Unresolved Jinja expression remained in rendered index.html.")
    (output_dir / "index.html").write_text(rendered_html, encoding="utf-8")

    # 2. Copy CSS and unchanged frontend controllers.
    shutil.copy2(REPO_ROOT / "web" / "static" / "css" / "styles.css", static_css_dir / "styles.css")
    for js_name in ("canvas_renderer.js", "research_results.js", "app.js"):
        shutil.copy2(REPO_ROOT / "web" / "static" / "js" / js_name, static_js_dir / js_name)

    # 3. Install browser Pyodide TrafficAPI adapter and Web Worker.
    shutil.copy2(DEPLOY_PYODIDE_DIR / "api_pyodide.js", static_js_dir / "api.js")
    shutil.copy2(DEPLOY_PYODIDE_DIR / "pyodide_worker.js", static_js_dir / "pyodide_worker.js")

    # 4. Pre-export authoritative research dataset as strict RFC 8259 JSON.
    research_payload = _load_research_results_payload()
    (data_dir / "research_results.json").write_text(
        json.dumps(research_payload, separators=(",", ":"), allow_nan=False),
        encoding="utf-8",
    )

    # 5. Bundle unmodified Python engine modules into a single JSON file for Pyodide worker.
    python_bundle: dict[str, str] = {
        "web/__init__.py": '"""Static browser runtime package marker (avoids importing Flask)."""\n',
    }
    for rel_path, src_path in PYTHON_BUNDLE_SOURCES:
        if not src_path.is_file():
            raise FileNotFoundError(f"Missing Python engine source file: {src_path}")
        python_bundle[rel_path] = src_path.read_text(encoding="utf-8")

    (data_dir / "python_bundle.json").write_text(
        json.dumps(python_bundle, separators=(",", ":"), allow_nan=False),
        encoding="utf-8",
    )

    total_bytes = sum(p.stat().st_size for p in output_dir.rglob("*") if p.is_file())
    print(f"Built static Pyodide site in {output_dir} ({total_bytes / 1024:.1f} KiB).")


if __name__ == "__main__":
    build_static_site()
