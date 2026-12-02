"""Pure-Python statistical utilities for Phase 4 scientific experiments.

Avoids external dependencies beyond NumPy and the Python standard library while
computing exact two-sided Student-t 95% confidence intervals, across-run sample
standard deviations (ddof=1), standard errors of the mean, lag-1 temporal
autocorrelation, and reproducible SeedSequence hierarchies.
"""

from __future__ import annotations

import math
from typing import Any
import numpy as np


def _betacf(a: float, b: float, x: float) -> float:
    """Evaluate continued fraction for regularized incomplete beta I_x(a, b) (Lentz)."""
    max_iter = 200
    eps = 3.0e-12
    fpmin = 1.0e-30

    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d

    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c

        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    """Compute I_x(a, b) for x in [0, 1]."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def student_t_two_sided_cdf(t_abs: float, df: int) -> float:
    """Return P(|T| <= t_abs) for Student's t distribution with ``df`` degrees of freedom."""
    if df < 1:
        raise ValueError(f"df must be >= 1, got {df}.")
    if t_abs <= 0.0:
        return 0.0
    x = df / (df + t_abs * t_abs)
    # Two-sided tail P(|T| >= t_abs) = I_x(df/2, 1/2)
    two_sided_tail = _regularized_incomplete_beta(0.5 * df, 0.5, x)
    return 1.0 - two_sided_tail


def student_t_critical(df: int, confidence: float = 0.95) -> float:
    """Compute exact two-sided Student-t critical value t_{1 - alpha/2, df} via bisection."""
    if df < 1:
        raise ValueError(f"df must be >= 1, got {df}.")
    if not (0.0 < confidence < 1.0):
        raise ValueError(f"confidence must be in (0, 1), got {confidence}.")

    lo = 0.0
    hi = 1.0
    while student_t_two_sided_cdf(hi, df) < confidence:
        hi *= 2.0

    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if student_t_two_sided_cdf(mid, df) < confidence:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def summarize_replicates(values: np.ndarray | list[float]) -> dict[str, float]:
    """Compute mean, sample SD (ddof=1), SEM, and two-sided 95% Student-t CI.

    All NaN values (e.g., empty-road mean speed when N == 0) propagate cleanly as
    ``math.nan`` without emitting NumPy runtime warnings.
    """
    arr = np.asarray(values, dtype=np.float64)
    n = int(arr.size)
    if n == 0 or np.all(np.isnan(arr)):
        return {
            "mean": math.nan,
            "std": math.nan,
            "sem": math.nan,
            "t_crit_95": math.nan,
            "ci95_half": math.nan,
            "ci95_low": math.nan,
            "ci95_high": math.nan,
            "min": math.nan,
            "max": math.nan,
        }

    mean_val = float(np.mean(arr))
    min_val = float(np.min(arr))
    max_val = float(np.max(arr))

    if n == 1:
        return {
            "mean": mean_val,
            "std": 0.0,
            "sem": 0.0,
            "t_crit_95": math.nan,
            "ci95_half": math.nan,
            "ci95_low": mean_val,
            "ci95_high": mean_val,
            "min": min_val,
            "max": max_val,
        }

    std_val = float(np.std(arr, ddof=1))
    sem_val = std_val / math.sqrt(n)
    t_crit = student_t_critical(df=n - 1, confidence=0.95)
    half = t_crit * sem_val
    return {
        "mean": mean_val,
        "std": std_val,
        "sem": sem_val,
        "t_crit_95": t_crit,
        "ci95_half": half,
        "ci95_low": mean_val - half,
        "ci95_high": mean_val + half,
        "min": min_val,
        "max": max_val,
    }


def lag1_autocorrelation(series: np.ndarray) -> float:
    """Compute empirical lag-1 autocorrelation r_1 of a 1D time series.

    Used in Experiment E to quantify temporal correlation across successive
    within-run time steps and contrast it with independent replications.
    """
    arr = np.asarray(series, dtype=np.float64)
    if arr.size < 2 or np.any(np.isnan(arr)):
        return math.nan
    centered = arr - float(np.mean(arr))
    denom = float(np.dot(centered, centered))
    if denom <= 1e-18:
        return 0.0
    numer = float(np.dot(centered[:-1], centered[1:]))
    return numer / denom


def spawn_uint64_seeds(parent_seed: int, count: int) -> list[int]:
    """Derive ``count`` independent deterministic 64-bit seeds via SeedSequence."""
    seq = np.random.SeedSequence(parent_seed)
    return [
        int(child.generate_state(1, dtype=np.uint64)[0])
        for child in seq.spawn(count)
    ]


def fmt_num(value: Any, digits: int = 4) -> str:
    """Format finite float for Markdown tables, returning 'N/A' for None/NaN."""
    if value is None:
        return "N/A"
    numeric = float(value)
    if not math.isfinite(numeric):
        return "N/A"
    return f"{numeric:.{digits}f}"


def fmt_sci(value: Any, digits: int = 2) -> str:
    """Format finite float in scientific notation, returning 'N/A' for None/NaN."""
    if value is None:
        return "N/A"
    numeric = float(value)
    if not math.isfinite(numeric):
        return "N/A"
    return f"{numeric:.{digits}e}"
