"""Minimal command-line interface for running Phase 1 traffic simulations offline.

Usage examples:
    python -m traffic_sim.cli --road-length 100 --density 0.25 --max-speed 5 --slowdown-prob 0.3 --seed 42
    python -m traffic_sim.cli --verify-deterministic --road-length 120 --max-speed 5 --seed 42
"""

from __future__ import annotations

import argparse
import math
from typing import Sequence
import numpy as np

from traffic_sim.config import (
    VALID_INITIAL_LAYOUTS,
    VALID_INITIAL_SPEED_MODES,
    SimulationConfig,
)
from traffic_sim.metrics import (
    deterministic_critical_density,
    deterministic_exact_flow,
    deterministic_exact_mean_speed,
    flow_per_step_to_vehicles_per_hour,
    speed_cells_per_step_to_kmh,
    stochastic_free_flow_approximation,
)
from traffic_sim.model import run_ensemble, run_simulation


def format_road_row(road_grid: np.ndarray) -> str:
    """Render a 1D road grid as a compact ASCII string ('.' = empty, speed digit = car)."""
    chars: list[str] = []
    for cell in road_grid:
        if cell < 0:
            chars.append(".")
        elif cell <= 9:
            chars.append(str(int(cell)))
        else:
            chars.append("*")
    return "".join(chars)


def _fmt_float(value: float, precision: int = 4) -> str:
    if math.isnan(value):
        return "NaN"
    return f"{value:.{precision}f}"


def run_deterministic_verification(
    road_length: int,
    max_speed: int,
    warmup_steps: int,
    steps: int,
    seed: int,
) -> None:
    """Print a table comparing simulated p=0 steady-state flow against Eq. (6)."""
    densities = [0.0, 0.05, 0.10, 1.0 / (max_speed + 1), 0.25, 0.40, 0.60, 0.80, 1.0]
    rho_c = deterministic_critical_density(max_speed)

    print(
        f"Deterministic Verification (p = 0.0, L = {road_length}, "
        f"v_max = {max_speed}, rho_c = {rho_c:.4f}, "
        f"warmup = {warmup_steps}, steps = {steps}, seed = {seed})"
    )
    print(
        f"{'Target rho':>10} {'N':>5} {'Actual rho':>10} "
        f"{'Sim J':>10} {'Exact J':>10} {'|Err J|':>10} "
        f"{'Sim v_bar':>10} {'Exact v_bar':>11}"
    )
    print("-" * 86)

    for target_rho in densities:
        cfg = SimulationConfig(
            road_length=road_length,
            density=target_rho,
            max_speed=max_speed,
            slowdown_prob=0.0,
            steps=steps,
            warmup_steps=warmup_steps,
            seed=seed,
        )
        res = run_simulation(cfg)
        exact_j = deterministic_exact_flow(res.actual_density, max_speed)
        exact_v = deterministic_exact_mean_speed(res.actual_density, max_speed)
        err_j = abs(res.mean_flow - exact_j)
        print(
            f"{target_rho:10.4f} {res.num_vehicles:5d} {res.actual_density:10.4f} "
            f"{res.mean_flow:10.6f} {exact_j:10.6f} {err_j:10.2e} "
            f"{_fmt_float(res.mean_speed, 4):>10} {_fmt_float(exact_v, 4):>11}"
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Nagel-Schreckenberg single-lane stochastic traffic simulator (Phase 1)."
    )
    parser.add_argument("--road-length", type=int, default=100, help="Number of road cells L.")
    parser.add_argument("--density", type=float, default=0.2, help="Target density in [0, 1].")
    parser.add_argument("--max-speed", type=int, default=5, help="Maximum integer speed v_max.")
    parser.add_argument(
        "--slowdown-prob",
        type=float,
        default=0.3,
        help="Random slowdown probability p in [0, 1].",
    )
    parser.add_argument("--steps", type=int, default=200, help="Measurement steps T after warm-up.")
    parser.add_argument("--warmup-steps", type=int, default=100, help="Warm-up steps discarded.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility.")
    parser.add_argument(
        "--runs",
        type=int,
        default=1,
        help="Number of independent ensemble runs R (default: 1).",
    )
    parser.add_argument(
        "--initial-layout",
        choices=VALID_INITIAL_LAYOUTS,
        default="random",
        help="Initial vehicle placement mode.",
    )
    parser.add_argument(
        "--initial-speed-mode",
        choices=VALID_INITIAL_SPEED_MODES,
        default="zero",
        help="Initial vehicle speed assignment mode.",
    )
    parser.add_argument(
        "--show-space-time",
        type=int,
        default=0,
        help="Display the last K measurement steps as an ASCII space-time diagram (single run).",
    )
    parser.add_argument(
        "--verify-deterministic",
        action="store_true",
        help="Run a deterministic (p = 0) flow-density verification sweep against Eq. (6).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.verify_deterministic:
        run_deterministic_verification(
            road_length=args.road_length,
            max_speed=args.max_speed,
            warmup_steps=args.warmup_steps,
            steps=args.steps,
            seed=args.seed,
        )
        return 0

    config = SimulationConfig(
        road_length=args.road_length,
        density=args.density,
        max_speed=args.max_speed,
        slowdown_prob=args.slowdown_prob,
        steps=args.steps,
        warmup_steps=args.warmup_steps,
        seed=args.seed,
        initial_layout=args.initial_layout,
        initial_speed_mode=args.initial_speed_mode,
    )

    if args.runs == 1:
        record_st = args.show_space_time > 0
        res = run_simulation(config, record_space_time=record_st)
        print("Nagel-Schreckenberg Single Run Summary")
        print("-" * 45)
        print(f"Road length (L)       : {config.road_length} cells")
        print(f"Target density        : {config.density:.4f}")
        print(f"Vehicles (N)          : {res.num_vehicles}")
        print(f"Actual density (rho)  : {res.actual_density:.4f}")
        print(f"Max speed (v_max)     : {config.max_speed} cells/step")
        print(f"Slowdown prob (p)     : {config.slowdown_prob:.4f}")
        print(f"Warm-up / Measure     : {config.warmup_steps} / {config.steps} steps")
        print(f"Seed                  : {config.seed}")
        print(f"Mean flow (J)         : {res.mean_flow:.6f} veh/step "
              f"({flow_per_step_to_vehicles_per_hour(res.mean_flow):.1f} veh/h)")
        print(f"Flow std (within run) : {res.flow_std:.6f}")
        print(f"Mean speed (v_bar)    : {_fmt_float(res.mean_speed, 6)} cells/step "
              f"({_fmt_float(speed_cells_per_step_to_kmh(res.mean_speed), 1)} km/h)")
        print(f"Speed std (within run): {_fmt_float(res.speed_std, 6)}")
        if config.slowdown_prob == 0.0:
            exact_j = deterministic_exact_flow(res.actual_density, config.max_speed)
            print(f"Exact Eq. (6) flow    : {exact_j:.6f} (|err| = {abs(res.mean_flow - exact_j):.2e})")
        else:
            approx_j = stochastic_free_flow_approximation(
                res.actual_density, config.max_speed, config.slowdown_prob
            )
            print(f"Eq. (7) free-flow ref : {approx_j:.6f} (dilute low-density limit)")

        if record_st and res.space_time_grid is not None:
            rows = min(args.show_space_time, res.space_time_grid.shape[0])
            print(f"\nASCII Space-Time Snapshot (last {rows} measurement steps, '.'=empty, digit=speed):")
            start_idx = res.space_time_grid.shape[0] - rows
            for offset in range(rows):
                step_num = config.warmup_steps + start_idx + offset + 1
                print(f"t={step_num:4d} | {format_road_row(res.space_time_grid[start_idx + offset])}")
    else:
        ens = run_ensemble(config, num_runs=args.runs)
        print(f"Nagel-Schreckenberg Ensemble Summary (R = {ens.num_runs} runs)")
        print("-" * 55)
        print(f"Road length (L)       : {config.road_length} cells")
        print(f"Vehicles (N)          : {ens.num_vehicles} (actual rho = {ens.actual_density:.4f})")
        print(f"Max speed / p         : v_max = {config.max_speed}, p = {config.slowdown_prob:.4f}")
        print(f"Warm-up / Measure     : {config.warmup_steps} / {config.steps} steps per run")
        print(f"Base seed             : {config.seed}")
        print(f"Ensemble flow (J)     : {ens.mean_flow:.6f} +/- {ens.flow_sem:.6f} (SEM), std = {ens.flow_std:.6f}")
        print(f"Ensemble speed (v_bar): {_fmt_float(ens.mean_speed, 6)} +/- {_fmt_float(ens.speed_sem, 6)} (SEM), std = {_fmt_float(ens.speed_std, 6)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
