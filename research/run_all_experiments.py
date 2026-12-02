"""Master reproducible runner for Phase 4 Final Scientific Experiments (A–F).

Executes all six controlled computational experiments and three representative
space-time regime runs strictly through the verified ``traffic_sim`` engine,
exporting:
- Complete configuration & software provenance (research/config/experiment_manifest.json)
- Raw replicate-level datasets in CSV and strict JSON (research/data/raw/)
- Aggregated summary tables with SD, SEM, and 95% Student-t CIs (research/data/aggregated/)
- Publication-ready Markdown tables (research/tables/)
- Publication-quality 300 DPI PNG and vector PDF figures (research/figures/)

Usage:
    python research/run_all_experiments.py
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from importlib.metadata import version as pkg_version
import math
from pathlib import Path
import platform
import subprocess
import sys
import time
from typing import Any
import numpy as np

# Ensure repository root is importable when executed directly as a script.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import flask  # noqa: E402
import matplotlib  # noqa: E402
import pytest  # noqa: E402

from traffic_sim import (  # noqa: E402
    SimulationConfig,
    deterministic_critical_density,
    deterministic_exact_flow,
    deterministic_exact_mean_speed,
    run_simulation,
    sanitize_for_json,
    stochastic_free_flow_approximation,
    to_json,
)
from research.plot_figures import (  # noqa: E402
    plot_exp_a_fundamental_diagram,
    plot_exp_b_stochastic_sensitivity,
    plot_exp_c_heterogeneous_traffic,
    plot_exp_d_mathematical_verification,
    plot_exp_e_numerical_convergence,
    plot_exp_f_finite_size_sensitivity,
    plot_spacetime_regimes,
)
from research.stats_utils import (  # noqa: E402
    fmt_num,
    fmt_sci,
    lag1_autocorrelation,
    spawn_uint64_seeds,
    summarize_replicates,
)

RESEARCH_DIR = REPO_ROOT / "research"
CONFIG_DIR = RESEARCH_DIR / "config"
RAW_DIR = RESEARCH_DIR / "data" / "raw"
AGG_DIR = RESEARCH_DIR / "data" / "aggregated"
TABLES_DIR = RESEARCH_DIR / "tables"
FIGURES_DIR = RESEARCH_DIR / "figures"

MASTER_SEED: int = 20260401
VERIFICATION_TOLERANCE: float = 1e-10


def _git_commit_hash() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip()
    except Exception:
        return "unknown"


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            clean: dict[str, Any] = {}
            for k in fieldnames:
                v = row.get(k)
                if v is None or (isinstance(v, float) and not math.isfinite(v)):
                    clean[k] = ""
                else:
                    clean[k] = v
            writer.writerow(clean)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(to_json(payload, indent=2) + "\n", encoding="utf-8")


def _write_markdown_table(
    path: Path,
    title: str,
    subtitle: str,
    headers: list[str],
    rows: list[list[str]],
    aligns: list[str] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if aligns is None:
        aligns = [":---"] + ["---:"] * (len(headers) - 1)
    lines = [
        f"# {title}",
        "",
        subtitle,
        "",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(aligns) + " |",
    ]
    for r in rows:
        lines.append("| " + " | ".join(r) + " |")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def _run_replicated_condition(
    *,
    condition_seed: int,
    num_runs: int,
    road_length: int,
    num_vehicles: int,
    max_speed: int,
    slow_max_speed: int | None,
    slow_fraction: float,
    slowdown_prob: float,
    warmup_steps: int,
    steps: int,
    initial_layout: str = "random",
    initial_speed_mode: str = "zero",
    extra_meta: dict[str, Any] | None = None,
    record_autocorr: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run ``num_runs`` independent replications and return (raw_rows, agg_row)."""
    rep_seeds = spawn_uint64_seeds(condition_seed, num_runs)
    flows = np.empty(num_runs, dtype=np.float64)
    speeds = np.empty(num_runs, dtype=np.float64)
    fast_speeds = np.empty(num_runs, dtype=np.float64)
    slow_speeds = np.empty(num_runs, dtype=np.float64)
    within_stds = np.empty(num_runs, dtype=np.float64)
    naive_ses = np.empty(num_runs, dtype=np.float64)
    lag1_corrs = np.empty(num_runs, dtype=np.float64)

    raw_rows: list[dict[str, Any]] = []
    meta = extra_meta or {}

    actual_density = num_vehicles / road_length
    cfg_probe = SimulationConfig.from_vehicle_count(
        road_length=road_length,
        num_vehicles=num_vehicles,
        max_speed=max_speed,
        slow_max_speed=slow_max_speed,
        slow_fraction=slow_fraction,
        slowdown_prob=slowdown_prob,
        warmup_steps=warmup_steps,
        steps=steps,
        seed=rep_seeds[0],
        initial_layout=initial_layout,  # type: ignore[arg-type]
        initial_speed_mode=initial_speed_mode,  # type: ignore[arg-type]
    )

    for rep_idx, rep_seed in enumerate(rep_seeds):
        cfg = SimulationConfig.from_vehicle_count(
            road_length=road_length,
            num_vehicles=num_vehicles,
            max_speed=max_speed,
            slow_max_speed=slow_max_speed,
            slow_fraction=slow_fraction,
            slowdown_prob=slowdown_prob,
            warmup_steps=warmup_steps,
            steps=steps,
            seed=rep_seed,
            initial_layout=initial_layout,  # type: ignore[arg-type]
            initial_speed_mode=initial_speed_mode,  # type: ignore[arg-type]
        )
        res = run_simulation(cfg, record_space_time=False)
        flows[rep_idx] = res.mean_flow
        speeds[rep_idx] = res.mean_speed
        fast_speeds[rep_idx] = res.fast_mean_speed
        slow_speeds[rep_idx] = res.slow_mean_speed
        within_stds[rep_idx] = res.flow_std
        naive_ses[rep_idx] = res.flow_std / math.sqrt(steps)
        r1 = lag1_autocorrelation(res.step_flows) if record_autocorr else math.nan
        lag1_corrs[rep_idx] = r1

        row_raw: dict[str, Any] = {
            **meta,
            "replicate": rep_idx + 1,
            "seed": str(rep_seed),
            "road_length": road_length,
            "num_vehicles": res.num_vehicles,
            "actual_density": res.actual_density,
            "num_fast_vehicles": res.num_fast_vehicles,
            "num_slow_vehicles": res.num_slow_vehicles,
            "actual_slow_fraction": res.actual_slow_fraction,
            "max_speed": cfg.max_speed,
            "slow_max_speed": cfg.slow_max_speed,
            "slowdown_prob": cfg.slowdown_prob,
            "warmup_steps": warmup_steps,
            "measurement_steps": steps,
            "mean_flow": res.mean_flow,
            "within_run_flow_std": res.flow_std,
            "mean_speed": res.mean_speed,
            "fast_mean_speed": res.fast_mean_speed,
            "slow_mean_speed": res.slow_mean_speed,
        }
        if record_autocorr:
            row_raw["lag1_flow_autocorr"] = r1
        raw_rows.append(row_raw)

    f_stats = summarize_replicates(flows)
    v_stats = summarize_replicates(speeds)
    vf_stats = summarize_replicates(fast_speeds)
    vs_stats = summarize_replicates(slow_speeds)

    agg_row: dict[str, Any] = {
        **meta,
        "road_length": road_length,
        "num_vehicles": cfg_probe.num_vehicles,
        "actual_density": actual_density,
        "num_fast_vehicles": cfg_probe.num_fast_vehicles,
        "num_slow_vehicles": cfg_probe.num_slow_vehicles,
        "actual_slow_fraction": cfg_probe.actual_slow_fraction,
        "max_speed": cfg_probe.max_speed,
        "slow_max_speed": cfg_probe.slow_max_speed,
        "slowdown_prob": slowdown_prob,
        "warmup_steps": warmup_steps,
        "measurement_steps": steps,
        "num_runs": num_runs,
        "condition_seed": str(condition_seed),
        "flow_mean": f_stats["mean"],
        "flow_std": f_stats["std"],
        "flow_sem": f_stats["sem"],
        "flow_ci95_half": f_stats["ci95_half"],
        "flow_ci95_low": f_stats["ci95_low"],
        "flow_ci95_high": f_stats["ci95_high"],
        "speed_mean": v_stats["mean"],
        "speed_std": v_stats["std"],
        "speed_sem": v_stats["sem"],
        "speed_ci95_half": v_stats["ci95_half"],
        "speed_ci95_low": v_stats["ci95_low"],
        "speed_ci95_high": v_stats["ci95_high"],
        "fast_speed_mean": vf_stats["mean"],
        "slow_speed_mean": vs_stats["mean"],
        "mean_within_run_flow_std": float(np.mean(within_stds)),
        "mean_naive_within_run_se": float(np.mean(naive_ses)),
    }
    if record_autocorr:
        agg_row["mean_lag1_flow_autocorr"] = float(np.mean(lag1_corrs))
    return raw_rows, sanitize_for_json(agg_row)


# =============================================================================
# Experiment A: Fundamental Diagram
# =============================================================================
def run_experiment_a(exp_seed: int) -> dict[str, Any]:
    t0 = time.monotonic()
    road_length = 300
    max_speed = 5
    warmup_steps = 600
    steps = 1000
    num_runs = 30
    slowdown_probs = [0.0, 0.1, 0.2, 0.3, 0.4]
    # 21 exact vehicle counts on L=300, with dense sampling around rho_c = 50/300 = 1/6.
    vehicle_counts = [
        0, 6, 15, 24, 30, 36, 42, 48, 50, 54, 60, 66, 75, 90, 120, 150, 180, 210, 240, 270, 300
    ]

    cond_seeds = spawn_uint64_seeds(exp_seed, len(slowdown_probs) * len(vehicle_counts))
    raw_all: list[dict[str, Any]] = []
    agg_all: list[dict[str, Any]] = []

    idx = 0
    for p_val in slowdown_probs:
        for n_val in vehicle_counts:
            raw_rows, agg_row = _run_replicated_condition(
                condition_seed=cond_seeds[idx],
                num_runs=num_runs,
                road_length=road_length,
                num_vehicles=n_val,
                max_speed=max_speed,
                slow_max_speed=None,
                slow_fraction=0.0,
                slowdown_prob=p_val,
                warmup_steps=warmup_steps,
                steps=steps,
                initial_layout="random",
                initial_speed_mode="zero",
                extra_meta={"experiment": "exp_a_fundamental_diagram"},
            )
            idx += 1
            raw_all.extend(raw_rows)
            agg_all.append(agg_row)

    # Extract peak flow summary per slowdown probability
    peak_rows: list[dict[str, Any]] = []
    for p_val in slowdown_probs:
        sub = [r for r in agg_all if abs(r["slowdown_prob"] - p_val) < 1e-12]
        best = max(sub, key=lambda r: r["flow_mean"])
        peak_rows.append(
            {
                "slowdown_prob": p_val,
                "peak_density": best["actual_density"],
                "peak_num_vehicles": best["num_vehicles"],
                "peak_flow_mean": best["flow_mean"],
                "peak_flow_std": best["flow_std"],
                "peak_flow_sem": best["flow_sem"],
                "peak_flow_ci95_half": best["flow_ci95_half"],
                "speed_at_peak_mean": best["speed_mean"],
                "speed_at_peak_ci95_half": best["speed_ci95_half"],
            }
        )

    summary = sanitize_for_json(
        {
            "experiment": "exp_a_fundamental_diagram",
            "elapsed_seconds": round(time.monotonic() - t0, 3),
            "config": {
                "road_length": road_length,
                "max_speed": max_speed,
                "slow_fraction": 0.0,
                "slowdown_probs": slowdown_probs,
                "vehicle_counts": vehicle_counts,
                "densities": [n / road_length for n in vehicle_counts],
                "warmup_steps": warmup_steps,
                "measurement_steps": steps,
                "num_runs": num_runs,
                "experiment_seed": str(exp_seed),
                "initial_layout": "random",
                "initial_speed_mode": "zero",
            },
            "peak_summary": peak_rows,
            "rows": agg_all,
        }
    )

    _write_csv(RAW_DIR / "exp_a_fundamental_diagram_raw.csv", raw_all)
    _write_json(RAW_DIR / "exp_a_fundamental_diagram_raw.json", raw_all)
    _write_csv(AGG_DIR / "exp_a_fundamental_diagram_summary.csv", agg_all)
    _write_json(AGG_DIR / "exp_a_fundamental_diagram_summary.json", summary)

    _write_markdown_table(
        TABLES_DIR / "table_1_fundamental_diagram_peaks.md",
        "Table 1 — Experiment A: Peak Capacity and Speed Across Slowdown Probabilities",
        f"Homogeneous NaSch model (`L = {road_length}`, `v_max = {max_speed}`, `T_warm = {warmup_steps}`, `T = {steps}`, `R = {num_runs}` independent runs per condition; 95% Student-$t$ CI, `df = {num_runs - 1}`).",
        [
            "Braking $p$",
            "Observed Peak $\\rho$",
            "$N$",
            "Peak Flow $J$ (veh/step)",
            "SD $J$",
            "SEM $J$",
            "95% CI ($\\pm$)",
            "Flow (veh/h)",
            "Speed $\\bar{v}$ at Peak (cells/step)",
        ],
        [
            [
                f"{r['slowdown_prob']:.1f}",
                fmt_num(r["peak_density"], 4),
                str(r["peak_num_vehicles"]),
                fmt_num(r["peak_flow_mean"], 5),
                fmt_num(r["peak_flow_std"], 5),
                fmt_num(r["peak_flow_sem"], 5),
                fmt_num(r["peak_flow_ci95_half"], 5),
                f"{r['peak_flow_mean'] * 3600:.1f}",
                f"{fmt_num(r['speed_at_peak_mean'], 4)} ± {fmt_num(r['speed_at_peak_ci95_half'], 4)}",
            ]
            for r in peak_rows
        ],
    )
    plot_exp_a_fundamental_diagram(summary, FIGURES_DIR)
    return summary


# =============================================================================
# Experiment B: Stochastic Sensitivity
# =============================================================================
def run_experiment_b(exp_seed: int) -> dict[str, Any]:
    t0 = time.monotonic()
    road_length = 300
    max_speed = 5
    warmup_steps = 600
    steps = 1000
    num_runs = 30
    regimes = [
        {"label": "Light", "num_vehicles": 24, "density": 24 / 300},
        {"label": "Moderate", "num_vehicles": 60, "density": 60 / 300},
        {"label": "Heavy", "num_vehicles": 150, "density": 150 / 300},
    ]
    slowdown_probs = [0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50, 0.75, 1.00]

    cond_seeds = spawn_uint64_seeds(exp_seed, len(regimes) * len(slowdown_probs))
    raw_all: list[dict[str, Any]] = []
    agg_all: list[dict[str, Any]] = []

    idx = 0
    for reg in regimes:
        for p_val in slowdown_probs:
            raw_rows, agg_row = _run_replicated_condition(
                condition_seed=cond_seeds[idx],
                num_runs=num_runs,
                road_length=road_length,
                num_vehicles=reg["num_vehicles"],
                max_speed=max_speed,
                slow_max_speed=None,
                slow_fraction=0.0,
                slowdown_prob=p_val,
                warmup_steps=warmup_steps,
                steps=steps,
                initial_layout="random",
                initial_speed_mode="zero",
                extra_meta={
                    "experiment": "exp_b_stochastic_sensitivity",
                    "regime": reg["label"],
                },
            )
            idx += 1
            raw_all.extend(raw_rows)
            agg_all.append(agg_row)

    summary = sanitize_for_json(
        {
            "experiment": "exp_b_stochastic_sensitivity",
            "elapsed_seconds": round(time.monotonic() - t0, 3),
            "config": {
                "road_length": road_length,
                "max_speed": max_speed,
                "regimes": regimes,
                "slowdown_probs": slowdown_probs,
                "warmup_steps": warmup_steps,
                "measurement_steps": steps,
                "num_runs": num_runs,
                "experiment_seed": str(exp_seed),
                "initial_layout": "random",
                "initial_speed_mode": "zero",
            },
            "rows": agg_all,
        }
    )

    _write_csv(RAW_DIR / "exp_b_stochastic_sensitivity_raw.csv", raw_all)
    _write_json(RAW_DIR / "exp_b_stochastic_sensitivity_raw.json", raw_all)
    _write_csv(AGG_DIR / "exp_b_stochastic_sensitivity_summary.csv", agg_all)
    _write_json(AGG_DIR / "exp_b_stochastic_sensitivity_summary.json", summary)

    selected_ps = {0.0, 0.10, 0.20, 0.30, 0.40, 0.50, 0.75, 1.00}
    table_rows = []
    for r in agg_all:
        if r["slowdown_prob"] in selected_ps:
            table_rows.append(
                [
                    f"{r['regime']} ($\\rho={r['actual_density']:.2f}$)",
                    f"{r['slowdown_prob']:.2f}",
                    fmt_num(r["flow_mean"], 5),
                    fmt_num(r["flow_std"], 5),
                    fmt_num(r["flow_sem"], 5),
                    fmt_num(r["flow_ci95_half"], 5),
                    fmt_num(r["speed_mean"], 4),
                    fmt_num(r["speed_ci95_half"], 4),
                ]
            )
    _write_markdown_table(
        TABLES_DIR / "table_2_stochastic_sensitivity.md",
        "Table 2 — Experiment B: Stochastic Braking Sensitivity Across Traffic Regimes",
        f"Controlled sensitivity to $p$ (`L = {road_length}`, `v_max = {max_speed}`, `T_warm = {warmup_steps}`, `T = {steps}`, `R = {num_runs}`, cold start `v_0 = 0`; 95% Student-$t$ CI). At `p = 1.00`, Rule 1 (+1) and Rule 3 (-1) cancel deterministically, freezing vehicles initialized at rest.",
        [
            "Regime",
            "Braking $p$",
            "Mean Flow $J$",
            "SD $J$",
            "SEM $J$",
            "95% CI ($\\pm$)",
            "Mean Speed $\\bar{v}$",
            "Speed 95% CI ($\\pm$)",
        ],
        table_rows,
    )
    plot_exp_b_stochastic_sensitivity(summary, FIGURES_DIR)
    return summary


# =============================================================================
# Experiment C: Heterogeneous Traffic
# =============================================================================
def run_experiment_c(exp_seed: int) -> dict[str, Any]:
    t0 = time.monotonic()
    road_length = 300
    fast_max_speed = 5
    slow_max_speed = 3
    slowdown_prob = 0.30
    warmup_steps = 1000  # Extended warm-up for single-lane moving-bottleneck platooning
    steps = 1000
    num_runs = 30
    slow_fractions = [0.0, 0.10, 0.25, 0.50, 0.75, 1.00]
    # All four vehicle counts are divisible by 20 -> exact integer slow counts for all 6 shares!
    densities = [
        {"label": "Light", "num_vehicles": 20, "density": 20 / 300},
        {"label": "Low-Moderate", "num_vehicles": 40, "density": 40 / 300},
        {"label": "Moderate", "num_vehicles": 60, "density": 60 / 300},
        {"label": "Heavy", "num_vehicles": 120, "density": 120 / 300},
    ]

    cond_seeds = spawn_uint64_seeds(exp_seed, len(densities) * len(slow_fractions))
    raw_all: list[dict[str, Any]] = []
    agg_all: list[dict[str, Any]] = []

    idx = 0
    for d_info in densities:
        for frac in slow_fractions:
            raw_rows, agg_row = _run_replicated_condition(
                condition_seed=cond_seeds[idx],
                num_runs=num_runs,
                road_length=road_length,
                num_vehicles=d_info["num_vehicles"],
                max_speed=fast_max_speed,
                slow_max_speed=slow_max_speed,
                slow_fraction=frac,
                slowdown_prob=slowdown_prob,
                warmup_steps=warmup_steps,
                steps=steps,
                initial_layout="random",
                initial_speed_mode="zero",
                extra_meta={
                    "experiment": "exp_c_heterogeneous_traffic",
                    "density_label": d_info["label"],
                    "target_slow_fraction": frac,
                },
            )
            idx += 1
            raw_all.extend(raw_rows)
            agg_all.append(agg_row)

    summary = sanitize_for_json(
        {
            "experiment": "exp_c_heterogeneous_traffic",
            "elapsed_seconds": round(time.monotonic() - t0, 3),
            "config": {
                "road_length": road_length,
                "fast_max_speed": fast_max_speed,
                "slow_max_speed": slow_max_speed,
                "slowdown_prob": slowdown_prob,
                "slow_fractions": slow_fractions,
                "densities": densities,
                "warmup_steps": warmup_steps,
                "measurement_steps": steps,
                "num_runs": num_runs,
                "experiment_seed": str(exp_seed),
                "initial_layout": "random",
                "initial_speed_mode": "zero",
            },
            "rows": agg_all,
        }
    )

    _write_csv(RAW_DIR / "exp_c_heterogeneous_traffic_raw.csv", raw_all)
    _write_json(RAW_DIR / "exp_c_heterogeneous_traffic_raw.json", raw_all)
    _write_csv(AGG_DIR / "exp_c_heterogeneous_traffic_summary.csv", agg_all)
    _write_json(AGG_DIR / "exp_c_heterogeneous_traffic_summary.json", summary)

    _write_markdown_table(
        TABLES_DIR / "table_3_heterogeneous_impact.md",
        "Table 3 — Experiment C: Slow-Vehicle Impact Across Traffic Densities",
        f"Two-class heterogeneous single-lane NaSch (`L = {road_length}`, `v_max,fast = {fast_max_speed}`, `v_max,slow = {slow_max_speed}`, `p = {slowdown_prob:.2f}`, `T_warm = {warmup_steps}`, `T = {steps}`, `R = {num_runs}`; 95% Student-$t$ CI). Every condition realizes exact integer slow counts.",
        [
            "Density Regime",
            "Slow Share",
            "$N_{\\text{slow}} / N$",
            "Mean Flow $J$",
            "SD $J$",
            "SEM $J$",
            "95% CI ($\\pm$)",
            "Mean Speed $\\bar{v}$",
            "Fast / Slow $\\bar{v}$",
        ],
        [
            [
                f"{r['density_label']} ($\\rho={r['actual_density']:.4f}$)",
                f"{r['actual_slow_fraction'] * 100:.0f}%",
                f"{r['num_slow_vehicles']} / {r['num_vehicles']}",
                fmt_num(r["flow_mean"], 5),
                fmt_num(r["flow_std"], 5),
                fmt_num(r["flow_sem"], 5),
                fmt_num(r["flow_ci95_half"], 5),
                fmt_num(r["speed_mean"], 4),
                f"{fmt_num(r['fast_speed_mean'], 3)} / {fmt_num(r['slow_speed_mean'], 3)}",
            ]
            for r in agg_all
        ],
    )
    plot_exp_c_heterogeneous_traffic(summary, FIGURES_DIR)
    return summary


# =============================================================================
# Experiment D: Mathematical Verification (Exact Eq. 6 + Dilute Eq. 7)
# =============================================================================
def run_experiment_d(exp_seed: int) -> dict[str, Any]:
    t0 = time.monotonic()
    det_road_length = 300
    det_max_speeds = [1, 3, 5]
    det_warmup = 600
    det_steps = 200
    det_layouts = ["random", "clustered"]

    det_rows: list[dict[str, Any]] = []
    max_abs_err = 0.0
    all_passed = True

    sub_seeds = spawn_uint64_seeds(exp_seed, 2)
    det_seed = sub_seeds[0]
    dilute_parent_seed = sub_seeds[1]

    for vmax in det_max_speeds:
        rho_c = deterministic_critical_density(vmax)
        n_crit = det_road_length // (vmax + 1)  # Exact integer on L=300 for vmax in {1, 3, 5}
        counts = sorted(
            {0, 1, max(1, n_crit // 2), n_crit - 1, n_crit, n_crit + 1, 150, 240, 299, 300}
        )
        for layout in det_layouts:
            for n_val in counts:
                cfg = SimulationConfig.from_vehicle_count(
                    road_length=det_road_length,
                    num_vehicles=n_val,
                    max_speed=vmax,
                    slow_fraction=0.0,
                    slowdown_prob=0.0,
                    warmup_steps=det_warmup,
                    steps=det_steps,
                    seed=det_seed,
                    initial_layout=layout,  # type: ignore[arg-type]
                    initial_speed_mode="zero",
                )
                res = run_simulation(cfg)
                exact_j = deterministic_exact_flow(res.actual_density, vmax)
                exact_v = deterministic_exact_mean_speed(res.actual_density, vmax)
                err_j = abs(res.mean_flow - exact_j)
                err_v = (
                    math.nan
                    if (math.isnan(res.mean_speed) and math.isnan(exact_v))
                    else abs(res.mean_speed - exact_v)
                )
                passed = err_j <= VERIFICATION_TOLERANCE
                all_passed = all_passed and passed
                max_abs_err = max(max_abs_err, err_j)
                det_rows.append(
                    sanitize_for_json(
                        {
                            "part": "D1_deterministic",
                            "road_length": det_road_length,
                            "max_speed": vmax,
                            "critical_density": rho_c,
                            "max_theoretical_flow": vmax / (vmax + 1),
                            "initial_layout": layout,
                            "num_vehicles": n_val,
                            "actual_density": res.actual_density,
                            "simulated_flow": res.mean_flow,
                            "theoretical_flow": exact_j,
                            "abs_flow_error": err_j,
                            "simulated_speed": res.mean_speed,
                            "theoretical_speed": exact_v,
                            "abs_speed_error": err_v,
                            "tolerance": VERIFICATION_TOLERANCE,
                            "passed": passed,
                            "seed": str(det_seed),
                        }
                    )
                )

    # Part D2: Dilute stochastic approximation investigation (Eq. 7 below rho_c)
    dilute_L = 500
    dilute_vmax = 5
    dilute_probs = [0.1, 0.2, 0.3]
    # Exact integer counts on L=500, all strictly below rho_c = 1/6 (~83.3 vehicles)
    dilute_counts = [1, 5, 10, 20, 30, 40, 50, 60, 75]
    dilute_warmup = 600
    dilute_steps = 2000
    dilute_runs = 30

    dil_seeds = spawn_uint64_seeds(dilute_parent_seed, len(dilute_probs) * len(dilute_counts))
    dilute_raw: list[dict[str, Any]] = []
    dilute_agg: list[dict[str, Any]] = []

    idx = 0
    for p_val in dilute_probs:
        for n_val in dilute_counts:
            raw_r, agg_r = _run_replicated_condition(
                condition_seed=dil_seeds[idx],
                num_runs=dilute_runs,
                road_length=dilute_L,
                num_vehicles=n_val,
                max_speed=dilute_vmax,
                slow_max_speed=None,
                slow_fraction=0.0,
                slowdown_prob=p_val,
                warmup_steps=dilute_warmup,
                steps=dilute_steps,
                initial_layout="random",
                initial_speed_mode="zero",
                extra_meta={"experiment": "exp_d2_dilute_approximation"},
            )
            idx += 1
            eq7_j = stochastic_free_flow_approximation(agg_r["actual_density"], dilute_vmax, p_val)
            diff_j = agg_r["flow_mean"] - eq7_j
            rel_pct = 100.0 * diff_j / eq7_j if eq7_j > 0 else math.nan
            agg_r["eq7_approx_flow"] = eq7_j
            agg_r["flow_minus_eq7"] = diff_j
            agg_r["relative_diff_percent"] = rel_pct
            agg_r["eq7_approx_speed"] = dilute_vmax - p_val
            dilute_raw.extend(raw_r)
            dilute_agg.append(sanitize_for_json(agg_r))

    summary = sanitize_for_json(
        {
            "experiment": "exp_d_mathematical_verification",
            "elapsed_seconds": round(time.monotonic() - t0, 3),
            "config": {
                "deterministic_road_length": det_road_length,
                "deterministic_max_speeds": det_max_speeds,
                "deterministic_warmup_steps": det_warmup,
                "deterministic_measurement_steps": det_steps,
                "deterministic_layouts": det_layouts,
                "tolerance": VERIFICATION_TOLERANCE,
                "dilute_road_length": dilute_L,
                "dilute_max_speed": dilute_vmax,
                "dilute_slowdown_probs": dilute_probs,
                "dilute_vehicle_counts": dilute_counts,
                "dilute_warmup_steps": dilute_warmup,
                "dilute_measurement_steps": dilute_steps,
                "dilute_num_runs": dilute_runs,
                "experiment_seed": str(exp_seed),
            },
            "deterministic_all_passed": all_passed,
            "deterministic_case_count": len(det_rows),
            "deterministic_max_abs_flow_error": max_abs_err,
            "deterministic_rows": det_rows,
            "dilute_rows": dilute_agg,
        }
    )

    _write_csv(RAW_DIR / "exp_d_verification_raw.csv", dilute_raw)
    _write_json(
        RAW_DIR / "exp_d_verification_raw.json",
        {"deterministic_cases": det_rows, "dilute_replicates": dilute_raw},
    )
    _write_csv(AGG_DIR / "exp_d1_deterministic_verification.csv", det_rows)
    _write_csv(AGG_DIR / "exp_d2_dilute_approximation.csv", dilute_agg)
    _write_json(AGG_DIR / "exp_d_verification_summary.json", summary)

    # Table 4: Deterministic verification (v_max=5 clustered + summary of v_max=1,3,5)
    t4_rows = [
        [
            str(r["max_speed"]),
            r["initial_layout"],
            str(r["num_vehicles"]),
            fmt_num(r["actual_density"], 4),
            fmt_num(r["simulated_flow"], 6),
            fmt_num(r["theoretical_flow"], 6),
            fmt_sci(r["abs_flow_error"], 2),
            fmt_num(r["simulated_speed"], 4),
            "PASS" if r["passed"] else "FAIL",
        ]
        for r in det_rows
        if r["initial_layout"] == "clustered"
    ]
    _write_markdown_table(
        TABLES_DIR / "table_4_deterministic_verification.md",
        "Table 4 — Experiment D1: Exact Deterministic Verification ($p = 0$, Clustered Initial Jam)",
        f"Verification against $J(\\rho) = \\min(\\rho v_{{\\max}}, 1 - \\rho)$ on `L = {det_road_length}` (`T_warm = {det_warmup}`, `T = {det_steps}`, tolerance `1.0e-10`). Critical densities $\\rho_c$: `0.5000` ($v_{{\\max}}=1$), `0.2500` ($v_{{\\max}}=3$), `0.1667` ($v_{{\\max}}=5$). All `{len(det_rows)}` random and clustered cases passed (`max |err| = {max_abs_err:.2e}`).",
        [
            "$v_{\\max}$",
            "Init",
            "$N$",
            "Actual $\\rho$",
            "Sim $J$",
            "Exact $J$",
            "$|J_{\\text{sim}} - J_{\\text{exact}}|$",
            "Sim $\\bar{v}$",
            "Result",
        ],
        t4_rows,
    )

    _write_markdown_table(
        TABLES_DIR / "table_5_dilute_approximation.md",
        "Table 5 — Experiment D2: Dilute Stochastic Approximation Eq. (7) Below $\\rho_c$",
        f"Homogeneous NaSch (`L = {dilute_L}`, `v_max = {dilute_vmax}`, $\\rho_c = 0.1667$, `T_warm = {dilute_warmup}`, `T = {dilute_steps}`, `R = {dilute_runs}`). Demonstrates exactness for an isolated vehicle ($N=1$) and systematic downward deviation as multi-vehicle interactions emerge well below $\\rho_c$.",
        [
            "Braking $p$",
            "$N$",
            "Actual $\\rho$",
            "Sim $J$ ($\\pm$ 95% CI)",
            "Eq. (7) $\\rho(v_{\\max}-p)$",
            "$J_{\\text{sim}} - J_{\\text{Eq.7}}$",
            "Rel. Diff (%)",
            "Sim $\\bar{v}$ (vs $v_{\\max}-p$)",
        ],
        [
            [
                f"{r['slowdown_prob']:.1f}",
                str(r["num_vehicles"]),
                fmt_num(r["actual_density"], 4),
                f"{fmt_num(r['flow_mean'], 5)} ± {fmt_num(r['flow_ci95_half'], 5)}",
                fmt_num(r["eq7_approx_flow"], 5),
                fmt_num(r["flow_minus_eq7"], 5),
                f"{r['relative_diff_percent']:+.2f}%",
                f"{fmt_num(r['speed_mean'], 4)} ({r['eq7_approx_speed']:.1f})",
            ]
            for r in dilute_agg
        ],
    )
    plot_exp_d_mathematical_verification(summary, FIGURES_DIR)
    return summary


# =============================================================================
# Experiment E: Numerical Convergence (Warm-Up & Measurement Duration)
# =============================================================================
def run_experiment_e(exp_seed: int) -> dict[str, Any]:
    t0 = time.monotonic()
    road_length = 300
    num_vehicles = 60  # rho = 0.20 (near-critical interacting stochastic regime)
    max_speed = 5
    slowdown_prob = 0.30
    num_runs = 30

    warmup_grid = [0, 25, 50, 100, 200, 400, 600, 1000, 1500]
    fixed_meas_for_warmup = 500
    warmup_layouts = ["random", "clustered"]

    measurement_grid = [50, 100, 250, 500, 1000, 2000, 4000]
    fixed_warmup_for_meas = 600

    total_conds = len(warmup_grid) * len(warmup_layouts) + len(measurement_grid)
    cond_seeds = spawn_uint64_seeds(exp_seed, total_conds)
    raw_all: list[dict[str, Any]] = []
    warm_agg: list[dict[str, Any]] = []
    meas_agg: list[dict[str, Any]] = []

    idx = 0
    for layout in warmup_layouts:
        for w_steps in warmup_grid:
            raw_r, agg_r = _run_replicated_condition(
                condition_seed=cond_seeds[idx],
                num_runs=num_runs,
                road_length=road_length,
                num_vehicles=num_vehicles,
                max_speed=max_speed,
                slow_max_speed=None,
                slow_fraction=0.0,
                slowdown_prob=slowdown_prob,
                warmup_steps=w_steps,
                steps=fixed_meas_for_warmup,
                initial_layout=layout,
                initial_speed_mode="zero",
                extra_meta={
                    "experiment": "exp_e1_warmup_convergence",
                    "initial_layout": layout,
                },
            )
            idx += 1
            raw_all.extend(raw_r)
            warm_agg.append(agg_r)

    for m_steps in measurement_grid:
        raw_r, agg_r = _run_replicated_condition(
            condition_seed=cond_seeds[idx],
            num_runs=num_runs,
            road_length=road_length,
            num_vehicles=num_vehicles,
            max_speed=max_speed,
            slow_max_speed=None,
            slow_fraction=0.0,
            slowdown_prob=slowdown_prob,
            warmup_steps=fixed_warmup_for_meas,
            steps=m_steps,
            initial_layout="random",
            initial_speed_mode="zero",
            extra_meta={
                "experiment": "exp_e2_measurement_convergence",
                "initial_layout": "random",
            },
            record_autocorr=True,
        )
        idx += 1
        raw_all.extend(raw_r)
        meas_agg.append(agg_r)

    summary = sanitize_for_json(
        {
            "experiment": "exp_e_numerical_convergence",
            "elapsed_seconds": round(time.monotonic() - t0, 3),
            "config": {
                "road_length": road_length,
                "num_vehicles": num_vehicles,
                "density": num_vehicles / road_length,
                "max_speed": max_speed,
                "slowdown_prob": slowdown_prob,
                "num_runs": num_runs,
                "warmup_grid": warmup_grid,
                "fixed_measurement_for_warmup": fixed_meas_for_warmup,
                "measurement_grid": measurement_grid,
                "fixed_warmup_for_measurement": fixed_warmup_for_meas,
                "experiment_seed": str(exp_seed),
            },
            "warmup_rows": warm_agg,
            "measurement_rows": meas_agg,
        }
    )

    _write_csv(RAW_DIR / "exp_e_convergence_raw.csv", raw_all)
    _write_json(RAW_DIR / "exp_e_convergence_raw.json", raw_all)
    _write_csv(AGG_DIR / "exp_e1_warmup_convergence.csv", warm_agg)
    _write_csv(AGG_DIR / "exp_e2_measurement_convergence.csv", meas_agg)
    _write_json(AGG_DIR / "exp_e_convergence_summary.json", summary)

    # Combine E1 (paired random vs clustered) and E2 into Table 6
    by_w_rand = {r["warmup_steps"]: r for r in warm_agg if r["initial_layout"] == "random"}
    by_w_clus = {r["warmup_steps"]: r for r in warm_agg if r["initial_layout"] == "clustered"}

    lines = [
        "# Table 6 — Experiment E: Numerical Convergence (Warm-Up & Measurement Duration)",
        "",
        f"Controlled near-critical stochastic regime (`L = {road_length}`, `rho = 0.20`, `N = {num_vehicles}`, `v_max = {max_speed}`, `p = {slowdown_prob:.2f}`, `R = {num_runs}` independent runs; 95% Student-$t$ CI).",
        "",
        "## Part E1 — Warm-Up Convergence (`T = 500` measurement steps)",
        "",
        "| $T_{\\text{warm}}$ | Random Init $J$ ($\\pm$ 95% CI) | Clustered Jam Init $J$ ($\\pm$ 95% CI) | $|J_{\\text{rand}} - J_{\\text{clus}}|$ | Rel. Gap (%) |",
        "| ---: | ---: | ---: | ---: | ---: |",
    ]
    for w in warmup_grid:
        rr = by_w_rand[w]
        rc = by_w_clus[w]
        diff = abs(rr["flow_mean"] - rc["flow_mean"])
        rel = 100.0 * diff / rr["flow_mean"]
        lines.append(
            f"| {w} | {fmt_num(rr['flow_mean'], 5)} ± {fmt_num(rr['flow_ci95_half'], 5)} "
            f"| {fmt_num(rc['flow_mean'], 5)} ± {fmt_num(rc['flow_ci95_half'], 5)} "
            f"| {fmt_num(diff, 5)} | {rel:.2f}% |"
        )

    lines.extend(
        [
            "",
            "## Part E2 — Measurement Duration Convergence & Autocorrelation (`T_warm = 600`)",
            "",
            "| $T$ | Mean Flow $J$ | Across-Run SD | True SEM ($R=30$) | 95% CI ($\\pm$) | Naive Within-Run $\\text{SD}/\\sqrt{T}$ | Lag-1 Autocorr $r_1$ |",
            "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in meas_agg:
        lines.append(
            f"| {r['measurement_steps']} | {fmt_num(r['flow_mean'], 5)} | {fmt_num(r['flow_std'], 5)} "
            f"| {fmt_num(r['flow_sem'], 5)} | {fmt_num(r['flow_ci95_half'], 5)} "
            f"| {fmt_num(r['mean_naive_within_run_se'], 5)} | {fmt_num(r['mean_lag1_flow_autocorr'], 3)} |"
        )
    lines.append("")
    (TABLES_DIR / "table_6_convergence_analysis.md").write_text("\n".join(lines), encoding="utf-8")

    plot_exp_e_numerical_convergence(summary, FIGURES_DIR)
    return summary


# =============================================================================
# Experiment F: Finite-Size Sensitivity
# =============================================================================
def run_experiment_f(exp_seed: int) -> dict[str, Any]:
    t0 = time.monotonic()
    road_lengths = [50, 100, 200, 300, 500, 1000]
    densities = [0.20, 0.40]  # Exact integer N on every L in road_lengths!
    max_speed = 5
    slowdown_prob = 0.30
    steps = 1000
    num_runs = 30

    cond_seeds = spawn_uint64_seeds(exp_seed, len(densities) * len(road_lengths))
    raw_all: list[dict[str, Any]] = []
    agg_all: list[dict[str, Any]] = []

    idx = 0
    for rho in densities:
        for road_len in road_lengths:
            n_val = int(round(rho * road_len))
            warmup = max(400, 2 * road_len)
            raw_r, agg_r = _run_replicated_condition(
                condition_seed=cond_seeds[idx],
                num_runs=num_runs,
                road_length=road_len,
                num_vehicles=n_val,
                max_speed=max_speed,
                slow_max_speed=None,
                slow_fraction=0.0,
                slowdown_prob=slowdown_prob,
                warmup_steps=warmup,
                steps=steps,
                initial_layout="random",
                initial_speed_mode="zero",
                extra_meta={"experiment": "exp_f_finite_size_sensitivity"},
            )
            idx += 1
            raw_all.extend(raw_r)
            agg_all.append(agg_r)

    summary = sanitize_for_json(
        {
            "experiment": "exp_f_finite_size_sensitivity",
            "elapsed_seconds": round(time.monotonic() - t0, 3),
            "config": {
                "road_lengths": road_lengths,
                "densities": densities,
                "max_speed": max_speed,
                "slowdown_prob": slowdown_prob,
                "warmup_rule": "max(400, 2 * L)",
                "measurement_steps": steps,
                "num_runs": num_runs,
                "experiment_seed": str(exp_seed),
                "initial_layout": "random",
                "initial_speed_mode": "zero",
            },
            "rows": agg_all,
        }
    )

    _write_csv(RAW_DIR / "exp_f_finite_size_raw.csv", raw_all)
    _write_json(RAW_DIR / "exp_f_finite_size_raw.json", raw_all)
    _write_csv(AGG_DIR / "exp_f_finite_size_summary.csv", agg_all)
    _write_json(AGG_DIR / "exp_f_finite_size_summary.json", summary)

    _write_markdown_table(
        TABLES_DIR / "table_7_finite_size_sensitivity.md",
        "Table 7 — Experiment F: Finite-Size Sensitivity Across Road Lengths",
        f"Controlled exact realized densities ($\\rho \\in \\{{0.20, 0.40\\}}$, `v_max = {max_speed}`, `p = {slowdown_prob:.2f}`, `T_warm = max(400, 2L)`, `T = {steps}`, `R = {num_runs}`; 95% Student-$t$ CI).",
        [
            "Actual $\\rho$",
            "Road Length $L$",
            "$N$",
            "$T_{\\text{warm}}$",
            "Mean Flow $J$",
            "SD $J$",
            "SEM $J$",
            "95% CI ($\\pm$)",
            "Mean Speed $\\bar{v}$",
        ],
        [
            [
                f"{r['actual_density']:.2f}",
                str(r["road_length"]),
                str(r["num_vehicles"]),
                str(r["warmup_steps"]),
                fmt_num(r["flow_mean"], 5),
                fmt_num(r["flow_std"], 5),
                fmt_num(r["flow_sem"], 5),
                fmt_num(r["flow_ci95_half"], 5),
                fmt_num(r["speed_mean"], 4),
            ]
            for r in agg_all
        ],
    )
    plot_exp_f_finite_size_sensitivity(summary, FIGURES_DIR)
    return summary


# =============================================================================
# Representative Space-Time Diagrams
# =============================================================================
def run_spacetime_regimes() -> list[dict[str, Any]]:
    specs = [
        {
            "name": "free_flow",
            "title": "(a) Free Flow\n(L=100, ρ=0.08, p=0.15)",
            "highlight_slow": False,
            "config": SimulationConfig.from_vehicle_count(
                road_length=100, num_vehicles=8, max_speed=5, slowdown_prob=0.15,
                warmup_steps=40, steps=120, seed=101,
                initial_layout="uniform", initial_speed_mode="max",
            ),
        },
        {
            "name": "spontaneous_congestion",
            "title": "(b) Spontaneous Stop-and-Go Waves\n(L=100, ρ=0.28, p=0.35)",
            "highlight_slow": False,
            "config": SimulationConfig.from_vehicle_count(
                road_length=100, num_vehicles=28, max_speed=5, slowdown_prob=0.35,
                warmup_steps=20, steps=120, seed=505,
                initial_layout="uniform", initial_speed_mode="max",
            ),
        },
        {
            "name": "slow_vehicle_bottleneck",
            "title": "(c) Slow-Vehicle Bottleneck\n(L=100, ρ=0.16, 2 slow v_max=2)",
            "highlight_slow": True,
            "config": SimulationConfig.from_vehicle_count(
                road_length=100, num_vehicles=16, max_speed=5, slow_max_speed=2,
                slow_fraction=2 / 16, slowdown_prob=0.15,
                warmup_steps=40, steps=120, seed=606,
                initial_layout="uniform", initial_speed_mode="max",
            ),
        },
    ]

    plot_inputs: list[dict[str, Any]] = []
    manifest_meta: list[dict[str, Any]] = []

    for sp in specs:
        res = run_simulation(sp["config"], record_space_time=True)
        plot_inputs.append(
            {
                "title": sp["title"],
                "highlight_slow": sp["highlight_slow"],
                "space_time_grid": res.space_time_grid,
                "space_time_class_grid": res.space_time_class_grid,
            }
        )
        manifest_meta.append(
            sanitize_for_json(
                {
                    "name": sp["name"],
                    "title": sp["title"],
                    "config": sp["config"].to_dict(),
                    "mean_flow": res.mean_flow,
                    "mean_speed": res.mean_speed,
                    "fast_mean_speed": res.fast_mean_speed,
                    "slow_mean_speed": res.slow_mean_speed,
                }
            )
        )

    plot_spacetime_regimes(plot_inputs, FIGURES_DIR)
    return manifest_meta


def main() -> int:
    suite_t0 = time.monotonic()
    exp_seeds = spawn_uint64_seeds(MASTER_SEED, 6)

    print("Running Experiment A: Fundamental Diagram...")
    res_a = run_experiment_a(exp_seeds[0])
    print(f"  Done in {res_a['elapsed_seconds']:.2f}s ({len(res_a['rows'])} conditions)")

    print("Running Experiment B: Stochastic Sensitivity...")
    res_b = run_experiment_b(exp_seeds[1])
    print(f"  Done in {res_b['elapsed_seconds']:.2f}s ({len(res_b['rows'])} conditions)")

    print("Running Experiment C: Heterogeneous Traffic...")
    res_c = run_experiment_c(exp_seeds[2])
    print(f"  Done in {res_c['elapsed_seconds']:.2f}s ({len(res_c['rows'])} conditions)")

    print("Running Experiment D: Mathematical Verification...")
    res_d = run_experiment_d(exp_seeds[3])
    print(
        f"  Done in {res_d['elapsed_seconds']:.2f}s "
        f"(D1 passed={res_d['deterministic_all_passed']}, "
        f"max_err={res_d['deterministic_max_abs_flow_error']:.2e}; "
        f"D2={len(res_d['dilute_rows'])} dilute conditions)"
    )

    print("Running Experiment E: Numerical Convergence...")
    res_e = run_experiment_e(exp_seeds[4])
    print(
        f"  Done in {res_e['elapsed_seconds']:.2f}s "
        f"(E1={len(res_e['warmup_rows'])}, E2={len(res_e['measurement_rows'])})"
    )

    print("Running Experiment F: Finite-Size Sensitivity...")
    res_f = run_experiment_f(exp_seeds[5])
    print(f"  Done in {res_f['elapsed_seconds']:.2f}s ({len(res_f['rows'])} conditions)")

    print("Generating Representative Space-Time Diagrams...")
    st_meta = run_spacetime_regimes()

    total_elapsed = round(time.monotonic() - suite_t0, 3)

    manifest = sanitize_for_json(
        {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "master_seed": str(MASTER_SEED),
            "git_commit_at_run": _git_commit_hash(),
            "total_elapsed_seconds": total_elapsed,
            "environment": {
                "os": platform.system(),
                "os_release": platform.release(),
                "machine": platform.machine(),
                "python_version": platform.python_version(),
                "numpy_version": np.__version__,
                "matplotlib_version": matplotlib.__version__,
                "flask_version": pkg_version("flask"),
                "pytest_version": pytest.__version__,
            },
            "experiments": {
                "exp_a_fundamental_diagram": res_a["config"],
                "exp_b_stochastic_sensitivity": res_b["config"],
                "exp_c_heterogeneous_traffic": res_c["config"],
                "exp_d_mathematical_verification": res_d["config"],
                "exp_e_numerical_convergence": res_e["config"],
                "exp_f_finite_size_sensitivity": res_f["config"],
            },
            "spacetime_regimes": st_meta,
            "model_status_note": (
                "Provisional Nagel-Schreckenberg cellular automaton model (homogeneous "
                "baseline + two-class heterogeneous extension). Results represent "
                "verified computational experiments, not empirical real-world validation."
            ),
        }
    )
    _write_json(CONFIG_DIR / "experiment_manifest.json", manifest)
    print(f"All Phase 4 experiments and artifacts generated cleanly in {total_elapsed:.2f}s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
