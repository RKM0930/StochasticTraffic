"""Headless Matplotlib renderer for exportable scientific figures (PNG).

Uses Matplotlib's non-interactive ``Agg`` backend so figures render safely
offline on macOS ARM64 and headless Linux servers without GUI dependencies.
Every figure is explicitly closed in a ``finally`` block to prevent memory leaks.
"""

from __future__ import annotations

import io
from typing import Any
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from traffic_sim import (  # noqa: E402
    deterministic_critical_density,
    deterministic_exact_flow,
    deterministic_exact_mean_speed,
)

# Restrained, colorblind-conscious scientific palette.
SERIES_COLORS: tuple[str, ...] = ("#1D4ED8", "#D97706", "#0F766E", "#B91C1C")
SERIES_MARKERS: tuple[str, ...] = ("o", "s", "^", "D")


def _configure_axes(ax: Any, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title, fontsize=11, fontweight="semibold", color="#16202A", pad=10)
    ax.set_xlabel(xlabel, fontsize=9.5, color="#2D3A48")
    ax.set_ylabel(ylabel, fontsize=9.5, color="#2D3A48")
    ax.grid(True, linestyle="--", linewidth=0.6, color="#D8DEE6", alpha=0.85)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#94A3B8")
    ax.spines["bottom"].set_color("#94A3B8")
    ax.tick_params(colors="#334155", labelsize=8.8)


def _fig_to_png_bytes(fig: Any) -> bytes:
    buf = io.BytesIO()
    try:
        fig.savefig(buf, format="png", dpi=160, bbox_inches="tight", facecolor="white")
        buf.seek(0)
        return buf.getvalue()
    finally:
        plt.close(fig)


def render_experiment_plot(result: dict[str, Any], plot_name: str) -> bytes:
    """Dispatch PNG figure rendering based on experiment type and plot name."""
    exp_type = result.get("experiment_type")
    if exp_type == "fundamental_diagram":
        if plot_name not in ("flow_density", "speed_density"):
            raise ValueError(f"Unknown plot {plot_name!r} for fundamental_diagram.")
        return _render_fundamental_diagram(result, plot_name)
    if exp_type == "slow_vehicle_impact":
        if plot_name not in ("slow_flow", "slow_speed"):
            raise ValueError(f"Unknown plot {plot_name!r} for slow_vehicle_impact.")
        return _render_slow_vehicle_impact(result, plot_name)
    if exp_type == "parameter_sensitivity":
        if plot_name not in ("sensitivity_flow", "sensitivity_speed"):
            raise ValueError(f"Unknown plot {plot_name!r} for parameter_sensitivity.")
        return _render_parameter_sensitivity(result, plot_name)
    if exp_type == "verification":
        if plot_name != "verification_comparison":
            raise ValueError(f"Unknown plot {plot_name!r} for verification.")
        return _render_verification_plot(result)
    raise ValueError(f"Unsupported experiment type for plotting: {exp_type!r}.")


def _render_fundamental_diagram(result: dict[str, Any], plot_name: str) -> bytes:
    cfg = result["config"]
    rows = result["rows"]
    slowdown_probs = cfg["slowdown_probs"]
    is_flow = plot_name == "flow_density"

    fig, ax = plt.subplots(figsize=(6.8, 4.3))
    try:
        # Plot homogeneous deterministic exact reference ONLY when p=0 is present
        # AND the simulated population is effectively homogeneous.
        eff_vmax = cfg.get("effective_homogeneous_max_speed")
        if eff_vmax is not None and any(abs(p) < 1e-12 for p in slowdown_probs):
            rho_grid = np.linspace(0.0, 1.0, 300)
            if is_flow:
                y_exact = [deterministic_exact_flow(float(r), int(eff_vmax)) for r in rho_grid]
                ax.plot(
                    rho_grid,
                    y_exact,
                    linestyle="--",
                    linewidth=1.3,
                    color="#475569",
                    label=f"Exact Eq. (6), p=0, v_max={eff_vmax}",
                    zorder=1,
                )
            else:
                rho_pos = rho_grid[rho_grid > 0.01]
                y_exact = [
                    deterministic_exact_mean_speed(float(r), int(eff_vmax)) for r in rho_pos
                ]
                ax.plot(
                    rho_pos,
                    y_exact,
                    linestyle="--",
                    linewidth=1.3,
                    color="#475569",
                    label=f"Exact v_bar (p=0, v_max={eff_vmax})",
                    zorder=1,
                )

        for idx, p_val in enumerate(slowdown_probs):
            subset = [r for r in rows if abs(r["slowdown_prob"] - p_val) < 1e-12]
            subset.sort(key=lambda r: r["actual_density"])

            xs: list[float] = []
            ys: list[float] = []
            yerrs: list[float] = []
            for row in subset:
                y_val = row["mean_flow"] if is_flow else row["mean_speed"]
                err_val = row["flow_sem"] if is_flow else row["speed_sem"]
                if y_val is None:
                    continue
                xs.append(float(row["actual_density"]))
                ys.append(float(y_val))
                yerrs.append(0.0 if err_val is None else float(err_val))

            color = SERIES_COLORS[idx % len(SERIES_COLORS)]
            marker = SERIES_MARKERS[idx % len(SERIES_MARKERS)]
            ax.errorbar(
                xs,
                ys,
                yerr=yerrs,
                fmt=f"-{marker}",
                color=color,
                linewidth=1.6,
                markersize=5,
                capsize=3,
                label=f"p = {p_val:.2f} (mean ± SEM)",
                zorder=3,
            )

        subtitle_pop = (
            f"homogeneous v_max={cfg['max_speed']}"
            if cfg["slow_fraction"] == 0.0
            else f"mixed: {cfg['slow_fraction']*100:.0f}% slow (v_max={cfg['slow_max_speed']}/{cfg['max_speed']})"
        )
        title = (
            f"Fundamental Diagram: Flow vs. Density (L={cfg['road_length']}, R={cfg['num_runs']}, {subtitle_pop})"
            if is_flow
            else f"Speed–Density Diagram (L={cfg['road_length']}, R={cfg['num_runs']}, {subtitle_pop})"
        )
        ylabel = "Mean Traffic Flow J (vehicles/step)" if is_flow else "Mean Vehicle Speed v̄ (cells/step)"
        _configure_axes(ax, title, "Actual Vehicle Density ρ = N / L (vehicles/cell)", ylabel)
        ax.set_xlim(-0.02, 1.02)
        ax.set_ylim(bottom=0.0)
        ax.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.2)
        return _fig_to_png_bytes(fig)
    except Exception:
        plt.close(fig)
        raise


def _render_slow_vehicle_impact(result: dict[str, Any], plot_name: str) -> bytes:
    cfg = result["config"]
    rows = sorted(result["rows"], key=lambda r: r["target_slow_fraction"])
    is_flow = plot_name == "slow_flow"

    xs: list[float] = []
    ys: list[float] = []
    yerrs: list[float] = []
    for row in rows:
        x_raw = row["actual_slow_fraction"]
        y_raw = row["mean_flow"] if is_flow else row["mean_speed"]
        e_raw = row["flow_sem"] if is_flow else row["speed_sem"]
        if x_raw is None or y_raw is None:
            continue
        xs.append(float(x_raw) * 100.0)
        ys.append(float(y_raw))
        yerrs.append(0.0 if e_raw is None else float(e_raw))

    fig, ax = plt.subplots(figsize=(6.8, 4.3))
    try:
        color = SERIES_COLORS[0] if is_flow else SERIES_COLORS[2]
        marker = "o" if is_flow else "s"
        ax.errorbar(
            xs,
            ys,
            yerr=yerrs,
            fmt=f"-{marker}",
            color=color,
            linewidth=1.8,
            markersize=6,
            capsize=3.5,
            label="Ensemble mean ± 1 SEM",
        )
        title = (
            f"Slow-Vehicle Impact on Traffic Flow (L={cfg['road_length']}, ρ={cfg['actual_density']:.3f}, p={cfg['slowdown_prob']:.2f}, R={cfg['num_runs']})"
            if is_flow
            else f"Slow-Vehicle Impact on Mean Speed (L={cfg['road_length']}, ρ={cfg['actual_density']:.3f}, p={cfg['slowdown_prob']:.2f}, R={cfg['num_runs']})"
        )
        ylabel = "Mean Traffic Flow J (vehicles/step)" if is_flow else "Mean Vehicle Speed v̄ (cells/step)"
        _configure_axes(
            ax,
            title,
            f"Actual Slow-Vehicle Proportion (%) [fast v_max={cfg['max_speed']}, slow v_max={cfg['slow_max_speed']}]",
            ylabel,
        )
        ax.set_xlim(-3.0, 103.0)
        ax.set_ylim(bottom=0.0)
        ax.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.5)
        return _fig_to_png_bytes(fig)
    except Exception:
        plt.close(fig)
        raise


def _render_parameter_sensitivity(result: dict[str, Any], plot_name: str) -> bytes:
    cfg = result["config"]
    rows = result["rows"]
    param = cfg["sweep_parameter"]
    is_flow = plot_name == "sensitivity_flow"

    param_labels = {
        "max_speed": "Maximum Fast Vehicle Speed v_max (cells/step)",
        "slowdown_prob": "Random Slowdown Probability p",
        "road_length": "Road Length L (cells)",
    }

    xs: list[float] = []
    ys: list[float] = []
    yerrs: list[float] = []
    for row in rows:
        y_raw = row["mean_flow"] if is_flow else row["mean_speed"]
        e_raw = row["flow_sem"] if is_flow else row["speed_sem"]
        if y_raw is None:
            continue
        xs.append(float(row["parameter_value"]))
        ys.append(float(y_raw))
        yerrs.append(0.0 if e_raw is None else float(e_raw))

    fig, ax = plt.subplots(figsize=(6.8, 4.3))
    try:
        color = SERIES_COLORS[1] if is_flow else SERIES_COLORS[0]
        ax.errorbar(
            xs,
            ys,
            yerr=yerrs,
            fmt="-o",
            color=color,
            linewidth=1.8,
            markersize=6,
            capsize=3.5,
            label="Ensemble mean ± 1 SEM",
        )
        title = (
            f"Sensitivity of Traffic Flow to {param} (R={cfg['num_runs']})"
            if is_flow
            else f"Sensitivity of Mean Speed to {param} (R={cfg['num_runs']})"
        )
        ylabel = "Mean Traffic Flow J (vehicles/step)" if is_flow else "Mean Vehicle Speed v̄ (cells/step)"
        _configure_axes(ax, title, param_labels.get(param, param), ylabel)
        ax.set_ylim(bottom=0.0)
        ax.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.5)
        return _fig_to_png_bytes(fig)
    except Exception:
        plt.close(fig)
        raise


def _render_verification_plot(result: dict[str, Any]) -> bytes:
    cfg = result["config"]
    rows = sorted(result["rows"], key=lambda r: r["actual_density"])
    v_max = int(cfg["max_speed"])
    rho_c = deterministic_critical_density(v_max)

    xs = [float(r["actual_density"]) for r in rows]
    sim_j = [float(r["simulated_flow"]) for r in rows]
    errs = [float(r["abs_flow_error"]) for r in rows]

    rho_grid = np.linspace(0.0, 1.0, 400)
    exact_j = [deterministic_exact_flow(float(r), v_max) for r in rho_grid]

    fig, (ax_top, ax_bot) = plt.subplots(
        2, 1, figsize=(7.0, 5.4), gridspec_kw={"height_ratios": [2.4, 1.0]}, sharex=True
    )
    try:
        ax_top.plot(
            rho_grid,
            exact_j,
            color="#334155",
            linewidth=1.8,
            label=f"Exact analytical J(ρ) = min({v_max}ρ, 1 − ρ)",
        )
        ax_top.scatter(
            xs,
            sim_j,
            color="#1D4ED8",
            s=42,
            zorder=4,
            label="Simulated steady-state flow (p = 0)",
        )
        ax_top.axvline(
            rho_c,
            linestyle=":",
            linewidth=1.3,
            color="#B91C1C",
            label=f"Critical density ρ_c = 1/({v_max}+1) = {rho_c:.4f}",
        )
        _configure_axes(
            ax_top,
            f"Deterministic Homogeneous Verification (L={cfg['road_length']}, v_max={v_max}, p=0)",
            "",
            "Traffic Flow J (vehicles/step)",
        )
        ax_top.set_ylim(-0.02, 1.02)
        ax_top.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.2)

        ax_bot.stem(xs, errs, linefmt="#0F766E", markerfmt="o", basefmt="#94A3B8")
        _configure_axes(
            ax_bot,
            "",
            "Actual Vehicle Density ρ = N / L (vehicles/cell)",
            "|J_sim − J_exact|",
        )
        max_err = max(errs) if errs else 0.0
        ax_bot.set_ylim(0.0, max(1e-12, max_err * 1.5))
        ax_bot.set_xlim(-0.02, 1.02)
        fig.tight_layout()
        return _fig_to_png_bytes(fig)
    except Exception:
        plt.close(fig)
        raise
