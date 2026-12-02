"""Generate revised publication-ready figures (paper_v2) for the ACM research paper.

Reads strictly from the authoritative v1.0.0 aggregated datasets in
``research/data/aggregated/`` and ``research/config/experiment_manifest.json``
without modifying any experimental data or overwriting the original v1.0.0
figures in ``research/figures/``.

Outputs (stored in ``research/figures/paper_v2/`` as vector PDF + 300 DPI PNG):
- Figure 1: ``fig_01_conceptual_model`` (Inputs -> 4-Rule Process + Feedback -> Outputs)
- Figure 3: ``fig_03_density_flow_speed`` (Experiment A, corrected reference label)
- Figure 4: ``fig_04_random_braking`` (Experiment B, regime comparison)
- Figure 5: ``fig_05_slow_vehicles`` (Experiment C, fixed-N slow-share impact)
- Figure 6: ``fig_06_spacetime_diagrams`` (3 representative space-time regimes)

Note: Figure 2 (``fig_02_application_screenshot.png``) is captured directly from
the running simplified web application in light mode.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch  # noqa: E402
import numpy as np  # noqa: E402

from traffic_sim import (  # noqa: E402
    SimulationConfig,
    deterministic_critical_density,
    deterministic_exact_flow,
    deterministic_exact_mean_speed,
    run_simulation,
)

RESEARCH_DIR = Path(__file__).resolve().parent
AGG_DIR = RESEARCH_DIR / "data" / "aggregated"
CONFIG_DIR = RESEARCH_DIR / "config"
OUT_DIR = RESEARCH_DIR / "figures" / "paper_v2"

# Colorblind-safe Okabe-Ito-inspired publication palette (pure white background).
PALETTE: tuple[str, ...] = (
    "#1D4ED8",  # Cobalt blue
    "#D97706",  # Amber orange
    "#0F766E",  # Teal
    "#B91C1C",  # Crimson
    "#6D28D9",  # Violet
)
MARKERS: tuple[str, ...] = ("o", "s", "^", "D", "v")


def _apply_acm_rc() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "mathtext.fontset": "dejavusans",
            "font.size": 10.5,
            "axes.titlesize": 11.2,
            "axes.titleweight": "bold",
            "axes.labelsize": 10.5,
            "xtick.labelsize": 9.5,
            "ytick.labelsize": 9.5,
            "legend.fontsize": 9.0,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "axes.edgecolor": "#475569",
            "axes.linewidth": 0.9,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
        }
    )


def _style_axis(ax: Any, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title, pad=9, color="#0F172A")
    ax.set_xlabel(xlabel, color="#1E293B", labelpad=6)
    ax.set_ylabel(ylabel, color="#1E293B", labelpad=6)
    ax.grid(True, linestyle="--", linewidth=0.6, color="#CBD5E1", alpha=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(colors="#334155")


def _save_both(fig: Any, out_dir: Path, stem: str) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / f"{stem}.png"
    pdf_path = out_dir / f"{stem}.pdf"
    try:
        fig.savefig(png_path, dpi=300, bbox_inches="tight", facecolor="white")
        fig.savefig(pdf_path, bbox_inches="tight", facecolor="white")
    finally:
        plt.close(fig)
    return png_path, pdf_path


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


# =============================================================================
# Figure 1 — Conceptual Model Flowchart
# =============================================================================
def generate_fig_01_conceptual_model(out_dir: Path = OUT_DIR) -> tuple[Path, Path]:
    """Generate a clean Inputs -> Process (+ Feedback) -> Outputs flowchart."""
    _apply_acm_rc()
    fig, ax = plt.subplots(figsize=(11.4, 5.1))
    try:
        ax.set_xlim(0, 100)
        ax.set_ylim(0, 50)
        ax.axis("off")

        def draw_box(
            x: float,
            y: float,
            w: float,
            h: float,
            *,
            fc: str,
            ec: str,
            lw: float = 1.2,
            pad: float = 0.45,
            zorder: int = 2,
        ) -> None:
            patch = FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle=f"round,pad={pad},rounding_size=1.1",
                facecolor=fc,
                edgecolor=ec,
                linewidth=lw,
                zorder=zorder,
            )
            ax.add_patch(patch)

        def draw_arrow(
            p1: tuple[float, float],
            p2: tuple[float, float],
            *,
            color: str = "#334155",
            lw: float = 1.6,
            zorder: int = 4,
        ) -> None:
            arrow = FancyArrowPatch(
                p1,
                p2,
                arrowstyle="-|>,head_length=6.5,head_width=3.8",
                color=color,
                linewidth=lw,
                zorder=zorder,
            )
            ax.add_patch(arrow)

        # Column headers
        ax.text(14.0, 47.2, "MODEL INPUTS", ha="center", va="center", fontsize=10.5, fontweight="bold", color="#1E3A8A")
        ax.text(50.5, 47.2, r"SIMULATION STEP ($t \to t+1$, simultaneous update)", ha="center", va="center", fontsize=10.5, fontweight="bold", color="#0F172A")
        ax.text(86.5, 47.2, "MODEL OUTPUTS", ha="center", va="center", fontsize=10.5, fontweight="bold", color="#115E59")

        # --- LEFT: Inputs panel ---
        draw_box(2.0, 14.5, 24.0, 29.8, fc="#EFF6FF", ec="#93C5FD", lw=1.3)
        input_items = [
            ("Road Length & Density", r"$L$ cells ($7.5\ \mathrm{m}$), $\rho = N / L$"),
            ("Random Braking Prob.", r"$p \in [0, 1]$ per vehicle per step"),
            ("Slow Vehicle Share", r"$\alpha \in [0, 1]$ ($v_{\max} = 3$ vs. $5$)"),
        ]
        for idx, (title, sub) in enumerate(input_items):
            by = 35.8 - idx * 9.6
            draw_box(3.6, by, 20.8, 7.0, fc="#FFFFFF", ec="#BFDBFE", lw=1.0, pad=0.32, zorder=3)
            ax.text(14.0, by + 4.5, title, ha="center", va="center", fontsize=9.6, fontweight="bold", color="#1E293B", zorder=4)
            ax.text(14.0, by + 1.9, sub, ha="center", va="center", fontsize=8.6, color="#475569", zorder=4)

        # --- CENTER: Process container + 4 driving rules ---
        draw_box(31.0, 12.5, 39.0, 31.8, fc="#F8FAFC", ec="#94A3B8", lw=1.4)
        ax.text(
            50.5,
            42.3,
            r"Empty gap ahead:  $g_i = (x_{(i+1)\ \mathrm{mod}\ N} - x_i - 1)\ \mathrm{mod}\ L$",
            ha="center",
            va="center",
            fontsize=8.8,
            color="#334155",
            zorder=4,
        )

        rules = [
            ("1. Acceleration", r"$v_i \leftarrow \min(v_i + 1,\ v_{\max,i})$"),
            ("2. Gap Braking", r"$v_i \leftarrow \min(v_i,\ g_i)$   [no collisions or overtaking]"),
            ("3. Random Braking", r"With prob. $p$:  $v_i \leftarrow \max(v_i - 1,\ 0)$"),
            ("4. Movement", r"$x_i \leftarrow (x_i + v_i)\ \mathrm{mod}\ L$   [periodic ring]"),
        ]
        for idx, (r_title, r_eq) in enumerate(rules):
            ry = 34.8 - idx * 7.0
            draw_box(33.0, ry, 35.0, 5.0, fc="#FFFFFF", ec="#CBD5E1", lw=1.0, pad=0.25, zorder=3)
            ax.text(34.4, ry + 3.35, r_title, ha="left", va="center", fontsize=9.4, fontweight="bold", color="#0F172A", zorder=4)
            ax.text(34.4, ry + 1.35, r_eq, ha="left", va="center", fontsize=8.5, color="#334155", zorder=4)
            if idx < len(rules) - 1:
                draw_arrow((50.5, ry - 0.15), (50.5, ry - 1.85), color="#64748B", lw=1.3, zorder=4)

        # --- RIGHT: Outputs panel ---
        draw_box(74.8, 14.5, 23.4, 29.8, fc="#F0FDFA", ec="#99F6E4", lw=1.3)
        output_items = [
            ("Average Speed", r"$\bar{v} = \frac{1}{N}\sum v_i$  (cells/step, km/h)"),
            ("Traffic Flow", r"$J = \rho\bar{v}$  (veh/step, veh/h)"),
            ("Congestion Behavior", "Stopped %, jam waves & queues"),
        ]
        for idx, (title, sub) in enumerate(output_items):
            by = 35.8 - idx * 9.6
            draw_box(76.3, by, 20.4, 7.0, fc="#FFFFFF", ec="#99F6E4", lw=1.0, pad=0.32, zorder=3)
            ax.text(86.5, by + 4.5, title, ha="center", va="center", fontsize=9.6, fontweight="bold", color="#0F172A", zorder=4)
            ax.text(86.5, by + 1.9, sub, ha="center", va="center", fontsize=8.5, color="#475569", zorder=4)

        # Main connecting arrows: Inputs -> Process -> Outputs
        draw_arrow((26.5, 29.2), (30.5, 29.2), color="#1D4ED8", lw=2.0)
        draw_arrow((70.5, 29.2), (74.3, 29.2), color="#0F766E", lw=2.0)

        # --- BOTTOM: Clean feedback loop routed cleanly around the label box ---
        fb_mid_y = 4.6
        # Right leg down from Process into right side of feedback label box
        ax.plot([68.0, 68.0, 65.8], [12.0, fb_mid_y, fb_mid_y], color="#334155", lw=1.6, zorder=3)
        # Left leg out of left side of feedback label box and up into Process
        ax.plot([35.2, 33.0, 33.0], [fb_mid_y, fb_mid_y, 11.4], color="#334155", lw=1.6, zorder=3)
        draw_arrow((33.0, 9.5), (33.0, 12.0), color="#334155", lw=1.6, zorder=4)

        draw_box(35.6, 1.9, 29.8, 5.4, fc="#FFFFFF", ec="#94A3B8", lw=1.1, pad=0.25, zorder=5)
        ax.text(
            50.5,
            5.45,
            r"State Feedback Loop  (next step $t + 1$)",
            ha="center",
            va="center",
            fontsize=9.0,
            fontweight="bold",
            color="#0F172A",
            zorder=6,
        )
        ax.text(
            50.5,
            3.15,
            r"Updated positions $x_i(t+1)$ and speeds $v_i(t+1)$",
            ha="center",
            va="center",
            fontsize=8.3,
            color="#475569",
            zorder=6,
        )

        fig.tight_layout(pad=0.3)
        return _save_both(fig, out_dir, "fig_01_conceptual_model")
    except Exception:
        plt.close(fig)
        raise


# =============================================================================
# Figure 3 — Traffic Density vs. Flow and Speed (Experiment A)
# =============================================================================
def generate_fig_03_density_flow_speed(out_dir: Path = OUT_DIR) -> tuple[Path, Path]:
    """Refined Experiment A figure with corrected 'Exact flow, p = 0' label."""
    _apply_acm_rc()
    summary = _load_json(AGG_DIR / "exp_a_fundamental_diagram_summary.json")
    rows = summary["rows"]
    probs = summary["config"]["slowdown_probs"]
    v_max = int(summary["config"]["max_speed"])
    road_len = int(summary["config"]["road_length"])
    r_runs = int(summary["config"]["num_runs"])
    rho_c = deterministic_critical_density(v_max)

    fig, (ax_j, ax_v) = plt.subplots(1, 2, figsize=(11.4, 4.5))
    try:
        rho_line = np.linspace(0.0, 1.0, 400)
        ax_j.plot(
            rho_line,
            [deterministic_exact_flow(float(r), v_max) for r in rho_line],
            linestyle="--",
            linewidth=1.45,
            color="#334155",
            label="Exact flow, p = 0",
            zorder=2,
        )
        rho_pos = rho_line[rho_line >= 0.015]
        ax_v.plot(
            rho_pos,
            [deterministic_exact_mean_speed(float(r), v_max) for r in rho_pos],
            linestyle="--",
            linewidth=1.45,
            color="#334155",
            label="Exact speed, p = 0",
            zorder=2,
        )

        for idx, p_val in enumerate(probs):
            sub = sorted(
                [r for r in rows if abs(r["slowdown_prob"] - p_val) < 1e-12],
                key=lambda r: r["actual_density"],
            )
            xs_j = [r["actual_density"] for r in sub]
            ys_j = [r["flow_mean"] for r in sub]
            err_j = [0.0 if r["flow_ci95_half"] is None else r["flow_ci95_half"] for r in sub]

            xs_v = [r["actual_density"] for r in sub if r["speed_mean"] is not None]
            ys_v = [r["speed_mean"] for r in sub if r["speed_mean"] is not None]
            err_v = [
                0.0 if r["speed_ci95_half"] is None else r["speed_ci95_half"]
                for r in sub
                if r["speed_mean"] is not None
            ]

            color = PALETTE[idx % len(PALETTE)]
            marker = MARKERS[idx % len(MARKERS)]
            ax_j.errorbar(
                xs_j,
                ys_j,
                yerr=err_j,
                fmt=f"-{marker}",
                color=color,
                linewidth=1.65,
                markersize=4.8,
                markeredgecolor="white",
                markeredgewidth=0.5,
                capsize=2.4,
                label=f"$p = {p_val:.1f}$",
                zorder=3,
            )
            ax_v.errorbar(
                xs_v,
                ys_v,
                yerr=err_v,
                fmt=f"-{marker}",
                color=color,
                linewidth=1.65,
                markersize=4.8,
                markeredgecolor="white",
                markeredgewidth=0.5,
                capsize=2.4,
                label=f"$p = {p_val:.1f}$",
                zorder=3,
            )

        ax_j.axvline(rho_c, linestyle=":", linewidth=1.15, color="#64748B", zorder=1)
        ax_j.text(rho_c + 0.018, 0.875, r"$\rho_c = 1/6$", fontsize=9.0, color="#475569", va="top")

        ax_v.axvline(rho_c, linestyle=":", linewidth=1.15, color="#64748B", zorder=1)
        ax_v.text(rho_c + 0.018, 5.18, r"$\rho_c = 1/6$", fontsize=9.0, color="#475569", va="top")

        _style_axis(
            ax_j,
            rf"(a) Traffic Flow vs. Vehicle Density ($L = {road_len},\ v_{{\max}} = {v_max}$)",
            r"Vehicle Density $\rho = N / L$ (vehicles/cell)",
            r"Traffic Flow $J$ (vehicles/step)",
        )
        ax_j.set_xlim(-0.02, 1.02)
        ax_j.set_ylim(-0.02, 0.93)
        ax_j.legend(
            frameon=True,
            facecolor="white",
            edgecolor="#CBD5E1",
            loc="upper right",
            title=rf"Mean $\pm$ 95% $t$-CI ($R = {r_runs}$)",
            title_fontsize=8.3,
        )

        _style_axis(
            ax_v,
            rf"(b) Average Speed vs. Vehicle Density ($L = {road_len},\ v_{{\max}} = {v_max}$)",
            r"Vehicle Density $\rho = N / L$ (vehicles/cell)",
            r"Average Speed $\bar{v}$ (cells/step)",
        )
        ax_v.set_xlim(-0.02, 1.02)
        ax_v.set_ylim(-0.12, v_max + 0.42)
        ax_v.legend(
            frameon=True,
            facecolor="white",
            edgecolor="#CBD5E1",
            loc="upper right",
            title=rf"Mean $\pm$ 95% $t$-CI ($R = {r_runs}$)",
            title_fontsize=8.3,
        )

        fig.tight_layout(w_pad=2.4)
        return _save_both(fig, out_dir, "fig_03_density_flow_speed")
    except Exception:
        plt.close(fig)
        raise


# =============================================================================
# Figure 4 — Random Braking Sensitivity (Experiment B)
# =============================================================================
def generate_fig_04_random_braking(out_dir: Path = OUT_DIR) -> tuple[Path, Path]:
    """Refined Experiment B figure comparing Light, Moderate, and Heavy traffic."""
    _apply_acm_rc()
    summary = _load_json(AGG_DIR / "exp_b_stochastic_sensitivity_summary.json")
    rows = summary["rows"]
    regimes = summary["config"]["regimes"]
    road_len = int(summary["config"]["road_length"])
    r_runs = int(summary["config"]["num_runs"])

    fig, (ax_j, ax_v) = plt.subplots(1, 2, figsize=(11.4, 4.4))
    try:
        for idx, reg in enumerate(regimes):
            name = reg["label"]
            rho = reg["density"]
            n_val = reg["num_vehicles"]
            sub = sorted(
                [r for r in rows if r["regime"] == name],
                key=lambda r: r["slowdown_prob"],
            )
            ps = [r["slowdown_prob"] for r in sub]
            js = [r["flow_mean"] for r in sub]
            je = [0.0 if r["flow_ci95_half"] is None else r["flow_ci95_half"] for r in sub]
            vs = [r["speed_mean"] for r in sub]
            ve = [0.0 if r["speed_ci95_half"] is None else r["speed_ci95_half"] for r in sub]

            color = PALETTE[idx % len(PALETTE)]
            marker = MARKERS[idx % len(MARKERS)]
            lbl = rf"{name} ($\rho = {rho:.2f},\ N = {n_val}$)"
            ax_j.errorbar(
                ps,
                js,
                yerr=je,
                fmt=f"-{marker}",
                color=color,
                linewidth=1.7,
                markersize=5.2,
                markeredgecolor="white",
                markeredgewidth=0.5,
                capsize=2.6,
                label=lbl,
            )
            ax_v.errorbar(
                ps,
                vs,
                yerr=ve,
                fmt=f"-{marker}",
                color=color,
                linewidth=1.7,
                markersize=5.2,
                markeredgecolor="white",
                markeredgewidth=0.5,
                capsize=2.6,
                label=lbl,
            )

        # Clean callouts positioned in open whitespace without crossing curves
        ax_j.annotate(
            "Moderate drops below\nlight flow near $p \\approx 0.40$",
            xy=(0.40, 0.372),
            xytext=(0.45, 0.51),
            arrowprops={"arrowstyle": "->", "color": "#475569", "lw": 1.15},
            fontsize=8.4,
            color="#1E293B",
            bbox={"boxstyle": "round,pad=0.3", "facecolor": "white", "edgecolor": "#CBD5E1"},
        )
        ax_j.annotate(
            r"$p = 1$: zero motion" "\n" r"from $v_0 = 0$",
            xy=(1.0, 0.012),
            xytext=(0.68, 0.30),
            arrowprops={"arrowstyle": "->", "color": "#475569", "lw": 1.15},
            fontsize=8.4,
            color="#1E293B",
            bbox={"boxstyle": "round,pad=0.3", "facecolor": "white", "edgecolor": "#CBD5E1"},
        )

        _style_axis(
            ax_j,
            rf"(a) Traffic Flow vs. Random Braking ($L = {road_len},\ R = {r_runs}$)",
            r"Random Braking Probability $p$",
            r"Traffic Flow $J$ (vehicles/step)",
        )
        ax_j.set_xlim(-0.03, 1.04)
        ax_j.set_ylim(-0.03, 0.88)
        ax_j.legend(
            frameon=True,
            facecolor="white",
            edgecolor="#CBD5E1",
            loc="upper right",
            title=r"Mean $\pm$ 95% $t$-CI",
            title_fontsize=8.3,
        )

        _style_axis(
            ax_v,
            rf"(b) Average Speed vs. Random Braking ($L = {road_len},\ R = {r_runs}$)",
            r"Random Braking Probability $p$",
            r"Average Speed $\bar{v}$ (cells/step)",
        )
        ax_v.set_xlim(-0.03, 1.04)
        ax_v.set_ylim(-0.15, 5.45)
        ax_v.legend(
            frameon=True,
            facecolor="white",
            edgecolor="#CBD5E1",
            loc="upper right",
            title=r"Mean $\pm$ 95% $t$-CI",
            title_fontsize=8.3,
        )

        fig.tight_layout(w_pad=2.4)
        return _save_both(fig, out_dir, "fig_04_random_braking")
    except Exception:
        plt.close(fig)
        raise


# =============================================================================
# Figure 5 — Effects of Slow Vehicles (Experiment C)
# =============================================================================
def generate_fig_05_slow_vehicles(out_dir: Path = OUT_DIR) -> tuple[Path, Path]:
    """Refined Experiment C figure emphasizing fixed total vehicle count N."""
    _apply_acm_rc()
    summary = _load_json(AGG_DIR / "exp_c_heterogeneous_traffic_summary.json")
    rows = summary["rows"]
    densities = summary["config"]["densities"]
    road_len = int(summary["config"]["road_length"])
    r_runs = int(summary["config"]["num_runs"])
    p_val = float(summary["config"]["slowdown_prob"])

    fig, (ax_j, ax_v) = plt.subplots(1, 2, figsize=(11.4, 4.5))
    try:
        for idx, d_info in enumerate(densities):
            label = d_info["label"]
            n_val = d_info["num_vehicles"]
            actual_rho = n_val / road_len
            sub = sorted(
                [r for r in rows if r["density_label"] == label],
                key=lambda r: r["actual_slow_fraction"],
            )
            xs = [r["actual_slow_fraction"] * 100.0 for r in sub]
            js = [r["flow_mean"] for r in sub]
            je = [0.0 if r["flow_ci95_half"] is None else r["flow_ci95_half"] for r in sub]
            vs = [r["speed_mean"] for r in sub]
            ve = [0.0 if r["speed_ci95_half"] is None else r["speed_ci95_half"] for r in sub]

            color = PALETTE[idx % len(PALETTE)]
            marker = MARKERS[idx % len(MARKERS)]
            lbl = rf"{label} ($\rho = {actual_rho:.3f},\ N = {n_val}$)"
            ax_j.errorbar(
                xs,
                js,
                yerr=je,
                fmt=f"-{marker}",
                color=color,
                linewidth=1.7,
                markersize=5.2,
                markeredgecolor="white",
                markeredgewidth=0.5,
                capsize=2.6,
                label=lbl,
            )
            ax_v.errorbar(
                xs,
                vs,
                yerr=ve,
                fmt=f"-{marker}",
                color=color,
                linewidth=1.7,
                markersize=5.2,
                markeredgecolor="white",
                markeredgewidth=0.5,
                capsize=2.6,
                label=lbl,
            )

        light_rows = [r for r in rows if r["density_label"] == "Light"]
        l0 = next(r for r in light_rows if abs(r["actual_slow_fraction"] - 0.0) < 1e-6)
        l10 = next(r for r in light_rows if abs(r["actual_slow_fraction"] - 0.1) < 1e-6)
        drop_pct = 100.0 * (l10["flow_mean"] - l0["flow_mean"]) / l0["flow_mean"]

        ax_j.annotate(
            f"Light traffic: {drop_pct:.1f}% drop\nwith only 10% slow vehicles",
            xy=(10.5, l10["flow_mean"] + 0.004),
            xytext=(34.0, 0.245),
            arrowprops={"arrowstyle": "->", "color": PALETTE[0], "lw": 1.25},
            fontsize=8.5,
            color="#1E293B",
            bbox={"boxstyle": "round,pad=0.3", "facecolor": "white", "edgecolor": "#BFDBFE"},
        )

        _style_axis(
            ax_j,
            rf"(a) Traffic Flow vs. Slow-Vehicle Share ($L = {road_len},\ p = {p_val:.2f}$)",
            r"Slow-Vehicle Share (%)  [fixed total vehicles $N$]",
            r"Traffic Flow $J$ (vehicles/step)",
        )
        ax_j.set_xlim(-3, 103)
        ax_j.set_ylim(0.0, 0.53)
        ax_j.legend(
            frameon=True,
            facecolor="white",
            edgecolor="#CBD5E1",
            loc="lower left",
            title=rf"Mean $\pm$ 95% $t$-CI ($R = {r_runs}$)",
            title_fontsize=8.2,
        )

        _style_axis(
            ax_v,
            r"(b) Average Speed vs. Slow-Vehicle Share ($v_{\max} = 5$ fast / $3$ slow)",
            r"Slow-Vehicle Share (%)  [fixed total vehicles $N$]",
            r"Average Speed $\bar{v}$ (cells/step)",
        )
        ax_v.set_xlim(-3, 103)
        ax_v.set_ylim(0.0, 5.1)
        ax_v.legend(
            frameon=True,
            facecolor="white",
            edgecolor="#CBD5E1",
            loc="upper right",
            title=rf"Mean $\pm$ 95% $t$-CI ($R = {r_runs}$)",
            title_fontsize=8.2,
        )

        fig.tight_layout(w_pad=2.4)
        return _save_both(fig, out_dir, "fig_05_slow_vehicles")
    except Exception:
        plt.close(fig)
        raise


# =============================================================================
# Figure 6 — Space–Time Diagrams (3 Representative Regimes)
# =============================================================================
def generate_fig_06_spacetime_diagrams(out_dir: Path = OUT_DIR) -> tuple[Path, Path]:
    """Replay exact manifest space-time regimes and render readable publication panels."""
    _apply_acm_rc()
    manifest = _load_json(CONFIG_DIR / "experiment_manifest.json")
    manifest_regimes = manifest["spacetime_regimes"]

    display_titles = {
        "free_flow": r"(a) Free-Flowing Traffic" "\n" r"($\rho = 0.08,\ p = 0.15,\ L = 100$)",
        "spontaneous_congestion": r"(b) Stop-and-Go Congestion" "\n" r"($\rho = 0.28,\ p = 0.35,\ L = 100$)",
        "slow_vehicle_bottleneck": r"(c) Queues Behind Slow Vehicles" "\n" r"($\rho = 0.16$, 2 slow $v_{\max} = 2,\ p = 0.15$)",
    }

    cmap = ListedColormap(["#F8FAFC", "#C82829", "#D97706", "#0284C7", "#16A34A", "#111827"])
    fig, axes = plt.subplots(1, 3, figsize=(13.0, 4.95), sharey=True)
    try:
        for ax, entry in zip(axes, manifest_regimes):
            cfg_d = entry["config"]
            cfg = SimulationConfig.from_vehicle_count(
                road_length=int(cfg_d["road_length"]),
                num_vehicles=int(cfg_d["num_vehicles"]),
                max_speed=int(cfg_d["max_speed"]),
                slow_max_speed=int(cfg_d["slow_max_speed"]),
                slow_fraction=float(cfg_d["slow_fraction"]),
                slowdown_prob=float(cfg_d["slowdown_prob"]),
                warmup_steps=int(cfg_d["warmup_steps"]),
                steps=int(cfg_d["steps"]),
                seed=int(cfg_d["seed"]),
                initial_layout=cfg_d["initial_layout"],
                initial_speed_mode=cfg_d["initial_speed_mode"],
            )
            res = run_simulation(cfg, record_space_time=True)

            # Safeguard: verify exact agreement with authoritative manifest metrics
            assert math.isclose(res.mean_flow, entry["mean_flow"], rel_tol=0.0, abs_tol=1e-12), (
                f"Space-time replay mismatch for {entry['name']}: "
                f"{res.mean_flow} vs {entry['mean_flow']}"
            )
            assert res.space_time_grid is not None and res.space_time_class_grid is not None

            speed_grid = res.space_time_grid
            class_grid = res.space_time_class_grid
            highlight_slow = entry["name"] == "slow_vehicle_bottleneck"

            img = np.zeros_like(speed_grid, dtype=np.int64)
            img[speed_grid == 0] = 1
            img[(speed_grid >= 1) & (speed_grid <= 2)] = 2
            img[(speed_grid >= 3) & (speed_grid <= 4)] = 3
            img[speed_grid >= 5] = 4
            if highlight_slow:
                img[class_grid == 1] = 5

            ax.imshow(
                img,
                cmap=cmap,
                vmin=0,
                vmax=5,
                aspect="auto",
                interpolation="nearest",
                origin="upper",
            )
            ax.set_title(
                display_titles.get(entry["name"], entry["title"]),
                fontsize=10.2,
                fontweight="bold",
                pad=9,
                color="#0F172A",
            )
            ax.set_xlabel(r"Road Position $x$ (cells)   [vehicles move $\rightarrow$]", fontsize=9.3, color="#1E293B", labelpad=6)
            ax.tick_params(labelsize=8.8, colors="#334155")
            for spine in ax.spines.values():
                spine.set_edgecolor("#64748B")
                spine.set_linewidth(0.9)

        axes[0].set_ylabel(r"Simulation Time Step $t$   [time advances $\downarrow$]", fontsize=9.8, color="#1E293B", labelpad=6)

        # Crisp directional annotations placed in clear regions
        axes[1].annotate(
            "\u2190 Congestion wave\nmoves backward",
            xy=(22, 53),
            xytext=(43, 17),
            arrowprops={"arrowstyle": "->", "color": "#0F172A", "lw": 1.35},
            fontsize=8.3,
            fontweight="bold",
            color="#0F172A",
            bbox={"boxstyle": "round,pad=0.28", "facecolor": "white", "edgecolor": "#94A3B8", "alpha": 0.95},
        )

        # Panel (c): Place annotation inside the wide-open empty corridor ahead of the slow leader
        axes[2].annotate(
            "Slow leader\n(queue behind)",
            xy=(43, 55),
            xytext=(54, 41),
            arrowprops={"arrowstyle": "->", "color": "#0F172A", "lw": 1.35},
            fontsize=8.3,
            fontweight="bold",
            color="#0F172A",
            bbox={"boxstyle": "round,pad=0.28", "facecolor": "white", "edgecolor": "#94A3B8", "alpha": 0.96},
        )

        legend_handles = [
            Patch(facecolor="#C82829", label="Stopped ($v = 0$)"),
            Patch(facecolor="#D97706", label="Low ($v = 1$–$2$)"),
            Patch(facecolor="#0284C7", label="Medium ($v = 3$–$4$)"),
            Patch(facecolor="#16A34A", label="Fast ($v = 5$)"),
            Patch(facecolor="#111827", label="Slow vehicle class (panel c)"),
        ]
        fig.legend(
            handles=legend_handles,
            loc="lower center",
            ncol=5,
            frameon=True,
            facecolor="white",
            edgecolor="#CBD5E1",
            bbox_to_anchor=(0.5, -0.045),
            fontsize=8.9,
        )
        fig.tight_layout(rect=[0, 0.045, 1, 1], w_pad=1.4)
        return _save_both(fig, out_dir, "fig_06_spacetime_diagrams")
    except Exception:
        plt.close(fig)
        raise


def main() -> int:
    print(f"Generating revised paper figures in {OUT_DIR} ...")
    outputs = [
        ("Figure 1 (Conceptual Model)", generate_fig_01_conceptual_model(OUT_DIR)),
        ("Figure 3 (Density vs Flow/Speed)", generate_fig_03_density_flow_speed(OUT_DIR)),
        ("Figure 4 (Random Braking)", generate_fig_04_random_braking(OUT_DIR)),
        ("Figure 5 (Slow Vehicles)", generate_fig_05_slow_vehicles(OUT_DIR)),
        ("Figure 6 (Space-Time Diagrams)", generate_fig_06_spacetime_diagrams(OUT_DIR)),
    ]
    for label, (png_path, pdf_path) in outputs:
        print(f"  {label}: {png_path.name}, {pdf_path.name}")
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
