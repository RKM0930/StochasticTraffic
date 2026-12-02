"""Authoritative Phase 4 research artifact loader for the Research Results page.

Reads precomputed aggregated datasets directly from ``research/data/aggregated/``
and ``research/config/experiment_manifest.json`` so the browser interface never
hardcodes duplicate experimental numbers and remains 100% offline.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from traffic_sim import (
    deterministic_critical_density,
    deterministic_exact_flow,
    deterministic_exact_mean_speed,
    sanitize_for_json,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
RESEARCH_DIR = REPO_ROOT / "research"
AGG_DIR = RESEARCH_DIR / "data" / "aggregated"
CONFIG_DIR = RESEARCH_DIR / "config"

ARTIFACT_FILES: dict[str, Path] = {
    "manifest": CONFIG_DIR / "experiment_manifest.json",
    "exp_a": AGG_DIR / "exp_a_fundamental_diagram_summary.json",
    "exp_b": AGG_DIR / "exp_b_stochastic_sensitivity_summary.json",
    "exp_c": AGG_DIR / "exp_c_heterogeneous_traffic_summary.json",
    "exp_d": AGG_DIR / "exp_d_verification_summary.json",
    "exp_e": AGG_DIR / "exp_e_convergence_summary.json",
    "exp_f": AGG_DIR / "exp_f_finite_size_summary.json",
}


def _load_json_file(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Required research artifact not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _build_exact_deterministic_curve(max_speed: int, num_points: int = 121) -> dict[str, list[float | None]]:
    """Compute exact p = 0 homogeneous reference curve from ``traffic_sim``."""
    densities = [i / (num_points - 1) for i in range(num_points)]
    flows = [deterministic_exact_flow(rho, max_speed) for rho in densities]
    speeds = [
        None if rho == 0.0 else deterministic_exact_mean_speed(rho, max_speed)
        for rho in densities
    ]
    return {
        "max_speed": max_speed,
        "critical_density": deterministic_critical_density(max_speed),
        "densities": densities,
        "flows": flows,
        "speeds": speeds,
    }


def load_research_results(base_dir: Path | None = None) -> dict[str, Any]:
    """Load and assemble authoritative aggregated results for Experiments A–F.

    Args:
        base_dir: Optional override for the ``research/`` directory (useful in tests).

    Returns:
        JSON-safe dictionary containing provenance metadata, authoritative
        aggregated summaries for Experiments A–F, and exact p = 0 reference
        curves generated strictly by ``traffic_sim``.
    """
    research_root = base_dir if base_dir is not None else RESEARCH_DIR
    agg_root = research_root / "data" / "aggregated"
    cfg_root = research_root / "config"

    manifest = _load_json_file(cfg_root / "experiment_manifest.json")
    exp_a = _load_json_file(agg_root / "exp_a_fundamental_diagram_summary.json")
    exp_b = _load_json_file(agg_root / "exp_b_stochastic_sensitivity_summary.json")
    exp_c = _load_json_file(agg_root / "exp_c_heterogeneous_traffic_summary.json")
    exp_d = _load_json_file(agg_root / "exp_d_verification_summary.json")
    exp_e = _load_json_file(agg_root / "exp_e_convergence_summary.json")
    exp_f = _load_json_file(agg_root / "exp_f_finite_size_summary.json")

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
            str(v): _build_exact_deterministic_curve(v)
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
    return sanitize_for_json(payload)
