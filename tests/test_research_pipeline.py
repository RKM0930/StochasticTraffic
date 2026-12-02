"""Automated integrity tests for Phase 4 research utilities, artifacts, and UI hooks."""

from __future__ import annotations

import json
from pathlib import Path
import math
import numpy as np
import pytest

from research.stats_utils import (
    lag1_autocorrelation,
    student_t_critical,
    summarize_replicates,
)
from web.app import create_app

REPO_ROOT = Path(__file__).resolve().parent.parent
RESEARCH_DIR = REPO_ROOT / "research"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
PDF_MAGIC = b"%PDF-"


@pytest.mark.parametrize(
    "df,expected_t95",
    [
        (1, 12.7062047364),
        (9, 2.2621571627),
        (19, 2.0930240544),
        (29, 2.0452296421),
        (49, 2.0095752344),
    ],
)
def test_student_t_critical_matches_standard_tables(df: int, expected_t95: float) -> None:
    """Pure-Python two-sided 95% Student-t critical values match exact tables."""
    assert student_t_critical(df, confidence=0.95) == pytest.approx(expected_t95, abs=1e-6)


def test_summarize_replicates_and_autocorrelation() -> None:
    """Replicate statistics compute ddof=1 SD, SEM, 95% t-CI, and handle NaN safely."""
    sample = np.array([0.40, 0.42, 0.38, 0.41, 0.39], dtype=np.float64)
    stats = summarize_replicates(sample)
    assert stats["mean"] == pytest.approx(0.40, abs=1e-12)
    expected_sd = float(np.std(sample, ddof=1))
    assert stats["std"] == pytest.approx(expected_sd, abs=1e-12)
    assert stats["sem"] == pytest.approx(expected_sd / math.sqrt(5), abs=1e-12)
    assert stats["ci95_half"] == pytest.approx(
        student_t_critical(4, 0.95) * stats["sem"], abs=1e-12
    )

    # All-NaN input (e.g. empty road speeds) produces NaN without warnings
    nan_stats = summarize_replicates(np.array([math.nan, math.nan, math.nan]))
    assert math.isnan(nan_stats["mean"])
    assert math.isnan(nan_stats["ci95_half"])

    # Lag-1 autocorrelation distinguishes strongly correlated ramp vs constant series
    ramp = np.linspace(0.0, 10.0, 200)
    assert lag1_autocorrelation(ramp) > 0.95
    assert lag1_autocorrelation(np.ones(50)) == 0.0


def test_ui_finalization_hooks_present_in_html() -> None:
    """Verify simplified two-page hooks, About Model dialog, theme toggle, and live verification."""
    app = create_app()
    app.config["TESTING"] = True
    html = app.test_client().get("/").get_data(as_text=True)
    for required_id in (
        'id="page-simulation"',
        'id="page-research"',
        'id="about-dialog"',
        'id="btn-open-about"',
        'id="btn-toggle-theme"',
        'id="btn-step-one"',
        'id="pending-reset-banner"',
        'id="details-spacetime"',
        'id="btn-run-verification"',
        'id="live-verif-result"',
    ):
        assert required_id in html, f"Expected simplified UI hook {required_id} in HTML."


def test_phase4_research_artifacts_exist_and_are_valid() -> None:
    """Verify all generated Phase 4 manifests, datasets, tables, and PNG/PDF figures."""
    manifest_path = RESEARCH_DIR / "config" / "experiment_manifest.json"
    assert manifest_path.is_file()
    raw_manifest = manifest_path.read_text(encoding="utf-8")
    assert "NaN" not in raw_manifest
    manifest = json.loads(raw_manifest)
    assert manifest["master_seed"] == "20260401"
    assert set(manifest["experiments"].keys()) == {
        "exp_a_fundamental_diagram",
        "exp_b_stochastic_sensitivity",
        "exp_c_heterogeneous_traffic",
        "exp_d_mathematical_verification",
        "exp_e_numerical_convergence",
        "exp_f_finite_size_sensitivity",
    }

    expected_figures = [
        "fig_01_fundamental_diagram",
        "fig_02_stochastic_sensitivity",
        "fig_03_heterogeneous_traffic",
        "fig_04_mathematical_verification",
        "fig_05_numerical_convergence",
        "fig_06_finite_size_sensitivity",
        "fig_07_spacetime_regimes",
    ]
    for stem in expected_figures:
        png_path = RESEARCH_DIR / "figures" / f"{stem}.png"
        pdf_path = RESEARCH_DIR / "figures" / f"{stem}.pdf"
        assert png_path.is_file() and png_path.read_bytes().startswith(PNG_MAGIC)
        assert pdf_path.is_file() and pdf_path.read_bytes().startswith(PDF_MAGIC)

    expected_tables = [
        "table_1_fundamental_diagram_peaks.md",
        "table_2_stochastic_sensitivity.md",
        "table_3_heterogeneous_impact.md",
        "table_4_deterministic_verification.md",
        "table_5_dilute_approximation.md",
        "table_6_convergence_analysis.md",
        "table_7_finite_size_sensitivity.md",
    ]
    for name in expected_tables:
        assert (RESEARCH_DIR / "tables" / name).is_file()

    # Deterministic verification artifact must pass within 1e-10 tolerance.
    verif_summary = json.loads(
        (RESEARCH_DIR / "data" / "aggregated" / "exp_d_verification_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert verif_summary["deterministic_all_passed"] is True
    assert verif_summary["deterministic_max_abs_flow_error"] <= 1e-10
