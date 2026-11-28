from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from src.config import get_settings
from src.resilience.hri import (
    FOUR_DIMENSION_WEIGHTS,
    THREE_PILLAR_WEIGHTS,
    ces_aggregate,
    compute_hri_scores,
    fit_hri_bounds,
    validate_weights,
)
from src.resilience.scoring import run_stage5_resilience_pipeline
from src.resilience.sensitivity import run_hri_sensitivity_analysis


def test_weight_validation_enforces_sum_and_keys() -> None:
    assert validate_weights(FOUR_DIMENSION_WEIGHTS) == FOUR_DIMENSION_WEIGHTS
    assert validate_weights(THREE_PILLAR_WEIGHTS) == THREE_PILLAR_WEIGHTS

    with pytest.raises(ValueError):
        validate_weights({"a": 0.5, "b": 0.3})
    with pytest.raises(ValueError):
        validate_weights({"a": -0.2, "b": 1.2})
    with pytest.raises(ValueError):
        validate_weights({"wrong_key": 1.0}, expected_keys={"capacity_resilience"})


def test_ces_aggregation_penalises_bottlenecks() -> None:
    balanced = np.array([[60.0, 60.0, 60.0]])
    imbalanced = np.array([[90.0, 60.0, 30.0]])  # Same arithmetic mean = 60.0
    w = np.array([1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0])

    s_bal = ces_aggregate(balanced, w, rho=-0.5)[0]
    s_imb = ces_aggregate(imbalanced, w, rho=-0.5)[0]
    assert np.isclose(s_bal, 60.0, atol=1e-4)
    assert s_imb < s_bal


def test_indicator_directionality_and_missing_workforce_handling() -> None:
    settings = get_settings()
    panel = pd.read_pickle(settings.data_processed_dir / "panel_quarterly.pkl")
    bounds = fit_hri_bounds(panel.loc[panel["date_id"] >= 4])
    scored = compute_hri_scores(panel, bounds=bounds)

    # Pre-2018 Q4 rows have NaN causal workforce -> 3P CES requires all 3 pillars so is NaN,
    # while 4D renormalises available dimensions cleanly.
    early = scored.loc[scored["date_id"] < 4]
    assert early["hri_3p_ces_score"].isna().all()
    assert early["hri_4d_score"].notna().all()

    post = scored.loc[scored["date_id"] >= 4]
    assert post["hri_3p_ces_score"].between(0.0, 100.0).all()
    assert post["hri_4d_score"].between(0.0, 100.0).all()
    assert post["hri_vulnerability_adjusted"].between(0.0, 100.0).all()

    # Directionality check: lower ICU occupancy & lower burnout should yield higher scores
    sample = post.iloc[:2].copy().reset_index(drop=True)
    sample.loc[0, ["icu_occupancy_pct", "elective_wait_weeks", "burnout_index_causal", "vacancy_rate_pct_causal"]] = [55.0, 4.0, 30.0, 3.0]
    sample.loc[1, ["icu_occupancy_pct", "elective_wait_weeks", "burnout_index_causal", "vacancy_rate_pct_causal"]] = [92.0, 28.0, 82.0, 22.0]
    res = compute_hri_scores(sample, bounds=bounds)
    assert res.loc[0, "hri_3p_ces_score"] > res.loc[1, "hri_3p_ces_score"]
    assert res.loc[0, "hri_4d_score"] > res.loc[1, "hri_4d_score"]


def test_stage5_pipeline_outputs_and_sensitivity() -> None:
    settings = get_settings()
    out = run_stage5_resilience_pipeline(save_outputs=True)

    assert len(out["systems_df"]) == 212
    assert len(out["countries_df"]) == 32
    assert len(out["sensitivity_df"]) == 6
    assert out["summary"]["reconciliation"]["system_level_spearman_r_4d_vs_3p"] > 0.85
    assert out["summary"]["sensitivity_summary"]["min_spearman_r"] > 0.85

    expected_files = [
        settings.outputs_tables_dir / "hri_systems_2024q4.csv",
        settings.outputs_tables_dir / "hri_countries_2024q4.csv",
        settings.outputs_tables_dir / "hri_regional_summary_2024q4.csv",
        settings.outputs_tables_dir / "hri_longitudinal_trajectory.csv",
        settings.outputs_tables_dir / "hri_sensitivity_analysis.csv",
        settings.outputs_tables_dir / "hri_methodology_summary.json",
        settings.outputs_figures_dir / "fig_hri_resilience_overview.png",
    ]
    for fpath in expected_files:
        assert fpath.exists() and fpath.stat().st_size > 0

    meta = json.loads((settings.outputs_tables_dir / "hri_methodology_summary.json").read_text(encoding="utf-8"))
    assert "not an official who" in meta["methodology_disclosure"].lower()
    assert "synthetic" in meta["synthetic_data_disclosure"].lower()

