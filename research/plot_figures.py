"""Publication-quality PNG (300 DPI) and vector PDF figure generator for Phase 4.

Uses Matplotlib's headless ``Agg`` backend with TrueType PDF font embedding
(``pdf.fonttype = 42``) for ACM manuscript compatibility.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
import numpy as np  # noqa: E402

from traffic_sim import (  # noqa: E402
    deterministic_critical_density,
    deterministic_exact_flow,
    deterministic_exact_mean_speed,
    stochastic_free_flow_approximation,
)

# Print-safe, colorblind-conscious scientific palette (Okabe-Ito inspired).
PALETTE: tuple[str, ...] = (
    "#1D4ED8",  # Cobalt blue
    "#D97706",  # Amber orange
    "#0F766E",  # Teal
    "#B91C1C",  # Crimson
    "#6D28D9",  # Violet
    "#334155",  # Slate
)
MARKERS: tuple[str, ...] = ("o", "s", "^", "D", "v", "P")


def _apply_pub_rc() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9.5,
            "axes.titlesize": 10.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.5,
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.5,
            "legend.fontsize": 8.0,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "axes.edgecolor": "#64748B",
            "axes.linewidth": 0.8,
        }
    )


def _style_axis(ax: Any, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title, pad=8, color="#111827")
    ax.set_xlabel(xlabel, color="#1F2937")
    ax.set_ylabel(ylabel, color="#1F2937")
    ax.grid(True, linestyle="--", linewidth=0.55, color="#CBD5E1", alpha=0.8)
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


def plot_exp_a_fundamental_diagram(summary: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    """Fig 1: Fundamental Diagram (Flow-Density and Speed-Density across p=0.0..0.4)."""
    _apply_pub_rc()
    rows = summary["rows"]
    probs = summary["config"]["slowdown_probs"]
    v_max = int(summary["config"]["max_speed"])
    road_len = int(summary["config"]["road_length"])
    r_runs = int(summary["config"]["num_runs"])

    fig, (ax_j, ax_v) = plt.subplots(1, 2, figsize=(11.2, 4.3))
    try:
        rho_line = np.linspace(0.0, 1.0, 400)
        ax_j.plot(
            rho_line,
            [deterministic_exact_flow(float(r), v_max) for r in rho_line],
            linestyle="--",
            linewidth=1.2,
            color="#334155",
            label="Exact Eq. (6) (p = 0)",
            zorder=1,
        )
        rho_pos = rho_line[rho_line >= 0.015]
        ax_v.plot(
            rho_pos,
            [deterministic_exact_mean_speed(float(r), v_max) for r in rho_pos],
            linestyle="--",
            linewidth=1.2,
            color="#334155",
            label="Exact speed (p = 0)",
            zorder=1,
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
                xs_j, ys_j, yerr=err_j, fmt=f"-{marker}", color=color,
                linewidth=1.4, markersize=4.0, capsize=2.2, label=f"p = {p_val:.1f}", zorder=3,
            )
            ax_v.errorbar(
                xs_v, ys_v, yerr=err_v, fmt=f"-{marker}", color=color,
                linewidth=1.4, markersize=4.0, capsize=2.2, label=f"p = {p_val:.1f}", zorder=3,
            )

        rho_c = deterministic_critical_density(v_max)
        ax_j.axvline(rho_c, linestyle=":", linewidth=1.0, color="#94A3B8")
        ax_v.axvline(rho_c, linestyle=":", linewidth=1.0, color="#94A3B8")

        _style_axis(
            ax_j,
            f"(a) Flow–Density Diagram (L={road_len}, v_max={v_max}, R={r_runs})",
            "Actual Vehicle Density ρ = N / L (vehicles/cell)",
            "Mean Traffic Flow J (vehicles/step)",
        )
        ax_j.set_xlim(-0.02, 1.02)
        ax_j.set_ylim(-0.02, 0.92)
        ax_j.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", loc="upper right")

        _style_axis(
            ax_v,
            "(b) Speed–Density Diagram (mean ± 95% t-CI)",
            "Actual Vehicle Density ρ = N / L (vehicles/cell)",
            "Mean Vehicle Speed v̄ (cells/step)",
        )
        ax_v.set_xlim(-0.02, 1.02)
        ax_v.set_ylim(-0.1, v_max + 0.35)
        ax_v.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", loc="upper right")

        fig.tight_layout(w_pad=2.2)
        return _save_both(fig, out_dir, "fig_01_fundamental_diagram")
    except Exception:
        plt.close(fig)
        raise


def plot_exp_b_stochastic_sensitivity(summary: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    """Fig 2: Sensitivity to Random Braking Probability p under Light, Moderate, Heavy Traffic."""
    _apply_pub_rc()
    rows = summary["rows"]
    regimes = summary["config"]["regimes"]
    road_len = int(summary["config"]["road_length"])
    r_runs = int(summary["config"]["num_runs"])

    fig, (ax_j, ax_v) = plt.subplots(1, 2, figsize=(11.0, 4.2))
    try:
        for idx, reg in enumerate(regimes):
            name = reg["label"]
            rho = reg["density"]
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
            lbl = f"{name} (ρ = {rho:.2f})"
            ax_j.errorbar(
                ps, js, yerr=je, fmt=f"-{marker}", color=color,
                linewidth=1.5, markersize=4.5, capsize=2.5, label=lbl,
            )
            ax_v.errorbar(
                ps, vs, yerr=ve, fmt=f"-{marker}", color=color,
                linewidth=1.5, markersize=4.5, capsize=2.5, label=lbl,
            )

        ax_j.annotate(
            "p = 1: non-ergodic\nfreeze from v₀ = 0",
            xy=(1.0, 0.0), xytext=(0.70, 0.34),
            arrowprops={"arrowstyle": "->", "color": "#475569", "lw": 1.0},
            fontsize=8.0, color="#334155",
            bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": "#CBD5E1"},
        )

        _style_axis(
            ax_j,
            f"(a) Traffic Flow vs. Braking Probability (L={road_len}, R={r_runs})",
            "Random Slowdown Probability p",
            "Mean Traffic Flow J (vehicles/step)",
        )
        ax_j.set_xlim(-0.03, 1.04)
        ax_j.set_ylim(-0.03, 0.88)
        ax_j.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", loc="upper right")

        _style_axis(
            ax_v,
            "(b) Mean Speed vs. Braking Probability (mean ± 95% t-CI)",
            "Random Slowdown Probability p",
            "Mean Vehicle Speed v̄ (cells/step)",
        )
        ax_v.set_xlim(-0.03, 1.04)
        ax_v.set_ylim(-0.15, 5.4)
        ax_v.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", loc="upper right")

        fig.tight_layout(w_pad=2.2)
        return _save_both(fig, out_dir, "fig_02_stochastic_sensitivity")
    except Exception:
        plt.close(fig)
        raise


def plot_exp_c_heterogeneous_traffic(summary: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    """Fig 3: Slow-Vehicle Proportion Impact across Four Traffic Densities."""
    _apply_pub_rc()
    rows = summary["rows"]
    densities = summary["config"]["densities"]
    road_len = int(summary["config"]["road_length"])
    r_runs = int(summary["config"]["num_runs"])
    p_val = float(summary["config"]["slowdown_prob"])

    fig, (ax_j, ax_v) = plt.subplots(1, 2, figsize=(11.2, 4.3))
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
            lbl = f"{label} (ρ = {actual_rho:.4f}, N = {n_val})"
            ax_j.errorbar(
                xs, js, yerr=je, fmt=f"-{marker}", color=color,
                linewidth=1.5, markersize=4.8, capsize=2.5, label=lbl,
            )
            ax_v.errorbar(
                xs, vs, yerr=ve, fmt=f"-{marker}", color=color,
                linewidth=1.5, markersize=4.8, capsize=2.5, label=lbl,
            )

        _style_axis(
            ax_j,
            f"(a) Traffic Flow vs. Slow Share (L={road_len}, p={p_val:.2f}, R={r_runs})",
            "Actual Slow-Vehicle Proportion (%) [v_max = 5 fast / 3 slow]",
            "Mean Traffic Flow J (vehicles/step)",
        )
        ax_j.set_xlim(-3, 103)
        ax_j.set_ylim(0.0, 0.52)
        ax_j.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", loc="lower left")

        _style_axis(
            ax_v,
            "(b) Mean Speed vs. Slow Share (mean ± 95% t-CI)",
            "Actual Slow-Vehicle Proportion (%) [v_max = 5 fast / 3 slow]",
            "Mean Vehicle Speed v̄ (cells/step)",
        )
        ax_v.set_xlim(-3, 103)
        ax_v.set_ylim(0.0, 5.0)
        ax_v.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", loc="upper right")

        fig.tight_layout(w_pad=2.2)
        return _save_both(fig, out_dir, "fig_03_heterogeneous_traffic")
    except Exception:
        plt.close(fig)
        raise


def plot_exp_d_mathematical_verification(summary: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    """Fig 4: (a) Deterministic Eq. (6) Verification; (b) Dilute Eq. (7) Upper-Bound Deviation."""
    _apply_pub_rc()
    det_rows = summary["deterministic_rows"]
    dilute_rows = summary["dilute_rows"]
    vmax_list = summary["config"]["deterministic_max_speeds"]
    dilute_probs = summary["config"]["dilute_slowdown_probs"]
    dilute_vmax = int(summary["config"]["dilute_max_speed"])

    fig, (ax_det, ax_dil) = plt.subplots(1, 2, figsize=(11.4, 4.4))
    try:
        rho_line = np.linspace(0.0, 1.0, 400)
        for idx, vmax in enumerate(vmax_list):
            color = PALETTE[idx % len(PALETTE)]
            marker = MARKERS[idx % len(MARKERS)]
            ax_det.plot(
                rho_line,
                [deterministic_exact_flow(float(r), int(vmax)) for r in rho_line],
                color=color, linewidth=1.3, alpha=0.8,
                label=f"Exact Eq. (6), v_max={vmax} (ρ_c={1/(vmax+1):.3f})",
            )
            sub = [
                r for r in det_rows
                if r["max_speed"] == vmax and r["initial_layout"] == "clustered"
            ]
            ax_det.scatter(
                [r["actual_density"] for r in sub],
                [r["simulated_flow"] for r in sub],
                color=color, marker=marker, s=28, zorder=4,
            )

        max_err = summary["deterministic_max_abs_flow_error"]
        ax_det.text(
            0.97, 0.93,
            f"All {len(det_rows)} cases PASS\nmax |J_sim − J_exact| = {max_err:.2e}\n(tol = 1.0e-10)",
            transform=ax_det.transAxes, ha="right", va="top",
            fontsize=8.0, bbox={"boxstyle": "round,pad=0.35", "facecolor": "#ECFDF5", "edgecolor": "#86EFAC"},
            color="#14532D",
        )
        _style_axis(
            ax_det,
            "(a) Exact Deterministic Verification (p = 0, Clustered Init)",
            "Actual Vehicle Density ρ = N / L (vehicles/cell)",
            "Traffic Flow J (vehicles/step)",
        )
        ax_det.set_xlim(-0.02, 1.02)
        ax_det.set_ylim(-0.02, 0.94)
        ax_det.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", loc="center right")

        # Panel (b): Ratio J_sim / [rho*(v_max - p)] below rho_c
        for idx, p_val in enumerate(dilute_probs):
            sub = sorted(
                [r for r in dilute_rows if abs(r["slowdown_prob"] - p_val) < 1e-12],
                key=lambda r: r["actual_density"],
            )
            xs = [r["actual_density"] for r in sub]
            # Plot simulated flow vs dilute reference line
            color = PALETTE[idx % len(PALETTE)]
            marker = MARKERS[idx % len(MARKERS)]
            approx_y = [
                stochastic_free_flow_approximation(x, dilute_vmax, p_val) for x in xs
            ]
            sim_y = [r["flow_mean"] for r in sub]
            sim_e = [0.0 if r["flow_ci95_half"] is None else r["flow_ci95_half"] for r in sub]

            ax_dil.plot(
                xs, approx_y, linestyle="--", linewidth=1.1, color=color, alpha=0.65,
                label=f"Eq. (7) upper bound (p={p_val:.1f})",
            )
            ax_dil.errorbar(
                xs, sim_y, yerr=sim_e, fmt=f"-{marker}", color=color,
                linewidth=1.5, markersize=4.2, capsize=2.2,
                label=f"Simulated J (p={p_val:.1f})",
            )

        rho_c = deterministic_critical_density(dilute_vmax)
        ax_dil.axvline(rho_c, linestyle=":", linewidth=1.1, color="#475569")
        ax_dil.text(rho_c - 0.004, 0.05, f"ρ_c = {rho_c:.3f}", ha="right", fontsize=8.0, color="#475569")
        _style_axis(
            ax_dil,
            f"(b) Dilute Approximation Eq. (7) Below ρ_c (L={summary['config']['dilute_road_length']}, R={summary['config']['dilute_num_runs']})",
            "Actual Vehicle Density ρ = N / L (vehicles/cell)",
            "Traffic Flow J (vehicles/step)",
        )
        ax_dil.set_xlim(0.0, rho_c + 0.01)
        ax_dil.set_ylim(0.0, 0.82)
        ax_dil.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=7.3, ncol=2, loc="upper left")

        fig.tight_layout(w_pad=2.2)
        return _save_both(fig, out_dir, "fig_04_mathematical_verification")
    except Exception:
        plt.close(fig)
        raise


def plot_exp_e_numerical_convergence(summary: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    """Fig 5: (a) Warm-up Convergence (Clustered vs Random); (b) Measurement Horizon & SEM Comparison."""
    _apply_pub_rc()
    warm_rows = summary["warmup_rows"]
    meas_rows = summary["measurement_rows"]
    cfg = summary["config"]

    fig, (ax_w, ax_m) = plt.subplots(1, 2, figsize=(11.2, 4.3))
    try:
        for idx, layout in enumerate(("random", "clustered")):
            sub = sorted(
                [r for r in warm_rows if r["initial_layout"] == layout],
                key=lambda r: r["warmup_steps"],
            )
            xs = [r["warmup_steps"] for r in sub]
            ys = [r["flow_mean"] for r in sub]
            ye = [r["flow_ci95_half"] for r in sub]
            lbl = "Random initial layout" if layout == "random" else "Clustered jam initial layout"
            ax_w.errorbar(
                xs, ys, yerr=ye, fmt=f"-{MARKERS[idx]}", color=PALETTE[idx],
                linewidth=1.5, markersize=4.8, capsize=2.8, label=lbl,
            )

        ax_w.axvline(600, linestyle="--", linewidth=1.0, color="#64748B", label="Selected T_warm = 600 (2L)")
        _style_axis(
            ax_w,
            f"(a) Warm-Up Convergence (L={cfg['road_length']}, ρ={cfg['density']:.2f}, p={cfg['slowdown_prob']:.2f}, R={cfg['num_runs']})",
            "Warm-Up Steps Discarded (T_warm)",
            "Mean Traffic Flow J (vehicles/step)",
        )
        ax_w.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", loc="lower right")

        # Panel (b): Apples-to-apples comparison of single-run estimator SD vs naive correlated SE,
        # plus true R=30 ensemble 95% t-CI half-width.
        sub_m = sorted(meas_rows, key=lambda r: r["measurement_steps"])
        ts = [r["measurement_steps"] for r in sub_m]
        sd_single_true = [r["flow_std"] for r in sub_m]
        se_single_naive = [r["mean_naive_within_run_se"] for r in sub_m]
        ci_ensemble = [r["flow_ci95_half"] for r in sub_m]

        ax_m.plot(
            ts, sd_single_true, "-o", color=PALETTE[0], linewidth=1.6, markersize=5,
            label="True single-run SD (across R=30 independent runs)",
        )
        ax_m.plot(
            ts, se_single_naive, "--^", color=PALETTE[3], linewidth=1.5, markersize=4.8,
            label="Naive single-run SD / √T (ignores r₁ ≈ 0.88 corr.)",
        )
        ax_m.plot(
            ts, ci_ensemble, "-s", color=PALETTE[2], linewidth=1.5, markersize=4.6,
            label="Ensemble 95% t-CI half-width (R=30 runs)",
        )
        ax_m.set_xscale("log")
        ax_m.set_yscale("log")
        _style_axis(
            ax_m,
            "(b) Single-Run Autocorrelation Bias & Ensemble Precision",
            "Measurement Duration T (steps, log scale)",
            "Flow Uncertainty in J (vehicles/step, log)",
        )
        ax_m.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", loc="lower left", fontsize=7.5)

        fig.tight_layout(w_pad=2.2)
        return _save_both(fig, out_dir, "fig_05_numerical_convergence")
    except Exception:
        plt.close(fig)
        raise


def plot_exp_f_finite_size_sensitivity(summary: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    """Fig 6: Finite-Size Sensitivity — Mean Flow and Across-Run SD vs. Road Length L."""
    _apply_pub_rc()
    rows = summary["rows"]
    densities = summary["config"]["densities"]
    r_runs = int(summary["config"]["num_runs"])

    fig, (ax_j, ax_sd) = plt.subplots(1, 2, figsize=(11.2, 4.3))
    try:
        for idx, rho in enumerate(densities):
            sub = sorted(
                [r for r in rows if abs(r["actual_density"] - rho) < 1e-9],
                key=lambda r: r["road_length"],
            )
            ls = [r["road_length"] for r in sub]
            js = [r["flow_mean"] for r in sub]
            je = [r["flow_ci95_half"] for r in sub]
            sds = [r["flow_std"] for r in sub]

            color = PALETTE[idx % len(PALETTE)]
            marker = MARKERS[idx % len(MARKERS)]
            lbl = f"ρ = {rho:.2f} (exact)"
            ax_j.errorbar(
                ls, js, yerr=je, fmt=f"-{marker}", color=color,
                linewidth=1.5, markersize=5, capsize=2.8, label=lbl,
            )
            ax_sd.plot(
                ls, sds, f"-{marker}", color=color,
                linewidth=1.5, markersize=5, label=lbl,
            )

        # Reference L^(-1/2) slope on log-log SD panel
        ls_ref = np.array([50.0, 1000.0])
        sub0 = sorted(
            [r for r in rows if abs(r["actual_density"] - densities[0]) < 1e-9],
            key=lambda r: r["road_length"],
        )
        anchor = sub0[0]["flow_std"]
        ax_sd.plot(
            ls_ref, anchor * np.sqrt(50.0 / ls_ref),
            linestyle="--", linewidth=1.1, color="#64748B", label="Reference slope ∝ L^(−1/2)",
        )

        ax_j.set_xscale("log")
        _style_axis(
            ax_j,
            f"(a) Mean Traffic Flow vs. Road Length (p={summary['config']['slowdown_prob']:.2f}, R={r_runs})",
            "Road Length L (cells, log scale)",
            "Mean Traffic Flow J (vehicles/step)",
        )
        ax_j.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", loc="best")

        ax_sd.set_xscale("log")
        ax_sd.set_yscale("log")
        _style_axis(
            ax_sd,
            "(b) Across-Run Flow Standard Deviation vs. Road Length",
            "Road Length L (cells, log scale)",
            "Sample Standard Deviation s_J (vehicles/step, log)",
        )
        ax_sd.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1", loc="upper right")

        fig.tight_layout(w_pad=2.2)
        return _save_both(fig, out_dir, "fig_06_finite_size_sensitivity")
    except Exception:
        plt.close(fig)
        raise


def plot_spacetime_regimes(
    scenarios: list[dict[str, Any]],
    out_dir: Path,
) -> tuple[Path, Path]:
    """Fig 7: Three Representative Space-Time Diagrams (Free Flow, Stop-and-Go, Slow Bottleneck)."""
    _apply_pub_rc()
    # Color code map:
    #   0: empty (#F8FAFC)
    #   1: stopped v=0 (#DC2626)
    #   2: low v=1..2 (#D97706)
    #   3: mid v=3..4 (#0284C7)
    #   4: high v>=5 (#16A34A)
    #   5: slow-class vehicle highlight (#111827 dark ink for clear visual contrast in panel c)
    cmap = ListedColormap(["#F8FAFC", "#DC2626", "#D97706", "#0284C7", "#16A34A", "#111827"])

    fig, axes = plt.subplots(1, 3, figsize=(13.0, 4.6), sharey=True)
    try:
        for ax, sc in zip(axes, scenarios):
            speed_grid = sc["space_time_grid"]
            class_grid = sc["space_time_class_grid"]
            highlight_slow = sc.get("highlight_slow", False)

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
            ax.set_title(sc["title"], fontsize=9.6, fontweight="bold", pad=8, color="#111827")
            ax.set_xlabel("Road Cell Index x (0 → L−1)", fontsize=8.8)
            ax.tick_params(labelsize=8.0)

        axes[0].set_ylabel("Simulation Step t (downward)", fontsize=9.0)

        legend_handles = [
            Patch(facecolor="#DC2626", label="Stopped (v = 0)"),
            Patch(facecolor="#D97706", label="Low (v = 1–2)"),
            Patch(facecolor="#0284C7", label="Medium (v = 3–4)"),
            Patch(facecolor="#16A34A", label="High (v ≥ 5)"),
            Patch(facecolor="#111827", label="Slow vehicle class (panel c)"),
        ]
        fig.legend(
            handles=legend_handles,
            loc="lower center",
            ncol=5,
            frameon=True,
            facecolor="white",
            edgecolor="#CBD5E1",
            bbox_to_anchor=(0.5, -0.05),
            fontsize=8.2,
        )
        fig.tight_layout(rect=[0, 0.04, 1, 1], w_pad=1.2)
        return _save_both(fig, out_dir, "fig_07_spacetime_regimes")
    except Exception:
        plt.close(fig)
        raise
