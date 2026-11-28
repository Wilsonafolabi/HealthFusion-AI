from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.config import get_settings
from src.ml.features import (
    FORBIDDEN_LEAKAGE_EXACT,
    FORBIDDEN_LEAKAGE_SUBSTRINGS,
    assert_no_leakage_features,
    build_annual_workforce_ml_dataset,
    build_quarterly_ml_dataset,
)
from src.ml.predict import (
    MODEL_KEYS,
    load_ml_registry,
    predict_all_systems_next_quarter,
    predict_next_quarter_system,
)


def test_chronological_splits_have_zero_temporal_overlap() -> None:
    q = build_quarterly_ml_dataset()
    assert int(q.train["date_id"].max()) < int(q.val["date_id"].min())
    assert int(q.val["date_id"].max()) < int(q.test["date_id"].min())
    assert int(q.train["target_date_id"].max()) < int(q.val["target_date_id"].min())
    assert int(q.val["target_date_id"].max()) < int(q.test["target_date_id"].min())
    assert len(q.live_inference) == 212
    assert q.live_inference["year_quarter"].nunique() == 1

    a = build_annual_workforce_ml_dataset()
    assert int(a.train["target_year"].max()) < int(a.val["target_year"].min())
    assert int(a.val["target_year"].max()) < int(a.test["target_year"].min())
    assert len(a.live_inference) == 212


def test_zero_leakage_columns_in_feature_lists() -> None:
    q = build_quarterly_ml_dataset()
    assert_no_leakage_features(q.feature_cols, allow_exact_workforce=False)
    for col in q.feature_cols:
        assert col not in FORBIDDEN_LEAKAGE_EXACT
        for sub in FORBIDDEN_LEAKAGE_SUBSTRINGS:
            assert sub not in col

    with pytest.raises(ValueError):
        assert_no_leakage_features(["burnout_index_ffill_bfill"])
    with pytest.raises(ValueError):
        assert_no_leakage_features(["strain_score"])


def test_strain_bounds_fit_strictly_on_training_slice() -> None:
    q = build_quarterly_ml_dataset()
    assert q.strain_bounds is not None
    lo, hi = q.strain_bounds["icu_occupancy_pct"]
    assert np.isclose(lo, float(q.train["icu_occupancy_pct"].min()))
    assert np.isclose(hi, float(q.train["icu_occupancy_pct"].max()))


def test_saved_model_artefacts_and_registry_exist() -> None:
    settings = get_settings()
    reg_path = settings.models_dir / "ml_registry.json"
    assert reg_path.exists(), "Run `python -m src.ml.train` before running Stage 4 tests."

    registry = load_ml_registry()
    assert "synthetic_data_disclosure" in registry
    for mkey in MODEL_KEYS:
        assert mkey in registry["models"]
        info = registry["models"][mkey]
        assert (settings.project_root / info["artifact_path"]).exists()
        assert "persistence_test_metrics" in info
        assert "verdict" in info
        assert len(info["top_5_shap_features"]) == 5

        shap_csv = settings.outputs_tables_dir / f"ml_shap_importance_{mkey}.csv"
        assert shap_csv.exists()
        sdf = pd.read_csv(shap_csv)
        assert not sdf.empty
        assert np.isfinite(sdf["mean_abs_shap"]).all()

    for fig_rel in registry["figures"].values():
        assert (settings.project_root / fig_rel).exists()


def test_inference_api_deterministic_and_complete() -> None:
    df_all = predict_all_systems_next_quarter(save_csv=False)
    assert len(df_all) == 212
    assert df_all["pred_icu_occupancy_pct"].between(0.0, 100.0).all()
    assert df_all["pred_icu_high_strain_prob"].between(0.0, 1.0).all()
    assert (df_all["pred_elective_wait_weeks"] >= 0.0).all()
    assert df_all["pred_burnout_index_2025"].between(0.0, 100.0).all()

    p1 = predict_next_quarter_system("GBR-R01", include_shap=True)
    p2 = predict_next_quarter_system("GBR-R01", include_shap=True)
    assert p1["model_a_icu_occupancy"]["predicted_next_quarter_pct"] == p2["model_a_icu_occupancy"]["predicted_next_quarter_pct"]
    assert p1["model_b_icu_strain"]["high_strain_probability"] == p2["model_b_icu_strain"]["high_strain_probability"]
    assert len(p1["local_shap_drivers"]["model_a_icu_occupancy"]) == 5
    assert "synthetic" in p1["synthetic_data_disclosure"].lower()
