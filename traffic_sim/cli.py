"""Command-line interface for running Nagel-Schreckenberg traffic simulations offline.

Usage examples:
    python -m traffic_sim.cli --road-length 100 --density 0.25 --max-speed 5 --slowdown-prob 0.3 --seed 42
    python -m traffic_sim.cli --road-length 100 --density 0.20 --slow-fraction 0.25 --slow-max-speed 3 --seed 42
    python -m traffic_sim.cli --verify-deterministic --road-length 120 --max-speed 5 --seed 42
    python -m traffic_sim.cli --compare-slow-fractions --road-length 400 --density 0.15 --runs 30 --seed 2026
"""

from __future__ import annotations

import argparse
import math
from typing import Sequence
import numpy as np

from traffic_sim.config import (
    DEFAULT_FAST_MAX_SPEED,
    VALID_INITIAL_LAYOUTS,
    VALID_INITIAL_SPEED_MODES,
    SimulationConfig,
)
from traffic_sim.metrics import (
    compute_analytical_reference,
    deterministic_critical_density,
    deterministic_exact_flow,
    deterministic_exact_mean_speed,
    flow_per_step_to_vehicles_per_hour,
    speed_cells_per_step_to_kmh,
)
from traffic_sim.model import run_ensemble, run_simulation
from traffic_sim.serialization import to_json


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
    """Print a table comparing homogeneous p=0 steady-state flow against Eq. (6)."""
    densities = [0.0, 0.05, 0.10, 1.0 / (max_speed + 1), 0.25, 0.40, 0.60, 0.80, 1.0]
    rho_c = deterministic_critical_density(max_speed)

    print(
        f"Homogeneous Deterministic Verification (p = 0.0, L = {road_length}, "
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


def run_slow_fraction_comparison(
    *,
    road_length: int,
    density: float,
    max_speed: int,
    slow_max_speed: int,
    slowdown_prob: float,
    warmup_steps: int,
    steps: int,
    num_runs: int,
    seed: int,
    proportions: Sequence[float] = (0.0, 0.10, 0.25, 0.50, 0.75, 1.0),
) -> list[dict[str, object]]:
    """Run a controlled comparison across slow-vehicle proportions with independent seeds."""
    seed_seq = np.random.SeedSequence(seed)
    condition_seeds = [
        int(child.generate_state(1, dtype=np.uint64)[0])
        for child in seed_seq.spawn(len(proportions))
    ]

    rows: list[dict[str, object]] = []
    print(
        f"Preliminary Heterogeneous Traffic Comparison "
        f"(L = {road_length}, target rho = {density:.4f}, "
        f"v_max_fast = {max_speed}, v_max_slow = {slow_max_speed}, "
        f"p = {slowdown_prob:.2f}, warmup = {warmup_steps}, "
        f"steps = {steps}, R = {num_runs}, base_seed = {seed})"
    )
    print(
        f"{'Slow %':>7} {'N_slow/N':>9} "
        f"{'Mean J (veh/step)':>18} {'SD J':>9} {'SEM J':>9} "
        f"{'Mean v (cells/step)':>20} {'SD v':>9} {'SEM v':>9}"
    )
    print("-" * 100)

    for proportion, cond_seed in zip(proportions, condition_seeds):
        cfg = SimulationConfig(
            road_length=road_length,
            density=density,
            max_speed=max_speed,
            slow_max_speed=slow_max_speed,
            slow_fraction=proportion,
            slowdown_prob=slowdown_prob,
            warmup_steps=warmup_steps,
            steps=steps,
            seed=cond_seed,
        )
        ens = run_ensemble(cfg, num_runs=num_runs)
        rows.append(
            {
                "slow_fraction": proportion,
                "actual_slow_fraction": ens.actual_slow_fraction,
                "num_slow_vehicles": ens.num_slow_vehicles,
                "num_fast_vehicles": ens.num_fast_vehicles,
                "num_vehicles": ens.num_vehicles,
                "actual_density": ens.actual_density,
                "mean_flow": ens.mean_flow,
                "flow_std": ens.flow_std,
                "flow_sem": ens.flow_sem,
                "mean_speed": ens.mean_speed,
                "speed_std": ens.speed_std,
                "speed_sem": ens.speed_sem,
                "fast_mean_speed": ens.fast_mean_speed,
                "slow_mean_speed": ens.slow_mean_speed,
            }
        )
        count_label = f"{ens.num_slow_vehicles}/{ens.num_vehicles}"
        print(
            f"{proportion * 100:6.1f}% {count_label:>9} "
            f"{ens.mean_flow:18.6f} {ens.flow_std:9.6f} {ens.flow_sem:9.6f} "
            f"{_fmt_float(ens.mean_speed, 6):>20} "
            f"{_fmt_float(ens.speed_std, 6):>9} {_fmt_float(ens.speed_sem, 6):>9}"
        )

    return rows


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Nagel-Schreckenberg single-lane stochastic traffic simulator."
    )
    parser.add_argument("--road-length", type=int, default=100, help="Number of road cells L.")
    parser.add_argument("--density", type=float, default=0.2, help="Target density in [0, 1].")
    parser.add_argument(
        "--max-speed",
        type=int,
        default=DEFAULT_FAST_MAX_SPEED,
        help="Maximum integer speed for fast vehicles v_max_fast (default: 5).",
    )
    parser.add_argument(
        "--slow-fraction",
        type=float,
        default=0.0,
        help="Target proportion of slow vehicles in [0, 1] (default: 0.0, homogeneous).",
    )
    parser.add_argument(
        "--slow-max-speed",
        type=int,
        default=None,
        help="Maximum integer speed for slow vehicles v_max_slow (default: 3 when slow-fraction > 0).",
    )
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
        help="Run a homogeneous deterministic (p = 0) verification sweep against Eq. (6).",
    )
    parser.add_argument(
        "--compare-slow-fractions",
        action="store_true",
        help="Run a controlled ensemble comparison over 0%%, 10%%, 25%%, 50%%, 75%%, 100%% slow vehicles.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit strict JSON output (converting undefined NaN metrics to null).",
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

    if args.compare_slow_fractions:
        slow_v = 3 if args.slow_max_speed is None else args.slow_max_speed
        num_runs = args.runs if args.runs > 1 else 20
        rows = run_slow_fraction_comparison(
            road_length=args.road_length,
            density=args.density,
            max_speed=args.max_speed,
            slow_max_speed=slow_v,
            slowdown_prob=args.slowdown_prob,
            warmup_steps=args.warmup_steps,
            steps=args.steps,
            num_runs=num_runs,
            seed=args.seed,
        )
        if args.json:
            print(to_json(rows))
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
        slow_fraction=args.slow_fraction,
        slow_max_speed=args.slow_max_speed,
    )
    ref = compute_analytical_reference(config)

    if args.runs == 1:
        record_st = args.show_space_time > 0
        res = run_simulation(config, record_space_time=record_st)
        if args.json:
            payload = res.to_dict(include_series=False, include_space_time=False)
            payload["analytical_reference"] = ref.to_dict()
            print(to_json(payload))
            return 0

        print("Nagel-Schreckenberg Single Run Summary")
        print("-" * 52)
        print(f"Road length (L)       : {config.road_length} cells")
        print(f"Target density        : {config.density:.4f} veh/cell")
        print(
            f"Vehicles (N)          : {res.num_vehicles} "
            f"(fast={res.num_fast_vehicles}, slow={res.num_slow_vehicles})"
        )
        print(f"Actual density (rho)  : {res.actual_density:.4f} veh/cell")
        print(
            f"Speed limits          : fast={config.fast_max_speed}, "
            f"slow={config.slow_max_speed} cells/step "
            f"(actual slow % = {_fmt_float(res.actual_slow_fraction * 100.0, 1)}%)"
        )
        print(f"Slowdown prob (p)     : {config.slowdown_prob:.4f}")
        print(f"Warm-up / Measure     : {config.warmup_steps} / {config.steps} steps")
        print(f"Seed                  : {config.seed}")
        print(
            f"Mean flow (J)         : {res.mean_flow:.6f} vehicles/step "
            f"({flow_per_step_to_vehicles_per_hour(res.mean_flow):.1f} veh/h)"
        )
        print(f"Flow std (within run) : {res.flow_std:.6f} vehicles/step")
        print(
            f"Mean speed (v_bar)    : {_fmt_float(res.mean_speed, 6)} cells/step "
            f"({_fmt_float(speed_cells_per_step_to_kmh(res.mean_speed), 1)} km/h)"
        )
        if config.is_heterogeneous:
            print(
                f"Class mean speeds     : fast={_fmt_float(res.fast_mean_speed, 4)}, "
                f"slow={_fmt_float(res.slow_mean_speed, 4)} cells/step"
            )
        print(f"Speed std (within run): {_fmt_float(res.speed_std, 6)} cells/step")
        if ref.applicable:
            print(
                f"Analytical ref        : {ref.reference_flow:.6f} vehicles/step "
                f"({ref.formula}; |diff| = {abs(res.mean_flow - ref.reference_flow):.2e})"
            )
        else:
            print(f"Analytical ref        : N/A ({ref.reason})")

        if record_st and res.space_time_grid is not None:
            rows = min(args.show_space_time, res.space_time_grid.shape[0])
            print(
                f"\nASCII Space-Time Snapshot (last {rows} measurement steps, "
                "'.'=empty, digit=speed):"
            )
            start_idx = res.space_time_grid.shape[0] - rows
            for offset in range(rows):
                step_num = config.warmup_steps + start_idx + offset + 1
                print(
                    f"t={step_num:4d} | "
                    f"{format_road_row(res.space_time_grid[start_idx + offset])}"
                )
    else:
        ens = run_ensemble(config, num_runs=args.runs)
        if args.json:
            payload = ens.to_dict(include_runs=True)
            payload["analytical_reference"] = ref.to_dict()
            print(to_json(payload))
            return 0

        print(f"Nagel-Schreckenberg Ensemble Summary (R = {ens.num_runs} runs)")
        print("-" * 60)
        print(f"Road length (L)       : {config.road_length} cells")
        print(
            f"Vehicles (N)          : {ens.num_vehicles} "
            f"(fast={ens.num_fast_vehicles}, slow={ens.num_slow_vehicles}, "
            f"actual rho = {ens.actual_density:.4f} veh/cell)"
        )
        print(
            f"Speed limits / p      : fast={config.fast_max_speed}, "
            f"slow={config.slow_max_speed} cells/step, p = {config.slowdown_prob:.4f}"
        )
        print(f"Warm-up / Measure     : {config.warmup_steps} / {config.steps} steps per run")
        print(f"Base seed             : {config.seed}")
        print(
            f"Ensemble flow (J)     : {ens.mean_flow:.6f} +/- {ens.flow_sem:.6f} (SEM), "
            f"std = {ens.flow_std:.6f} vehicles/step"
        )
        print(
            f"Ensemble speed (v_bar): {_fmt_float(ens.mean_speed, 6)} +/- "
            f"{_fmt_float(ens.speed_sem, 6)} (SEM), "
            f"std = {_fmt_float(ens.speed_std, 6)} cells/step"
        )
        if config.is_heterogeneous:
            print(
                f"Class mean speeds     : fast={_fmt_float(ens.fast_mean_speed, 4)}, "
                f"slow={_fmt_float(ens.slow_mean_speed, 4)} cells/step"
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
