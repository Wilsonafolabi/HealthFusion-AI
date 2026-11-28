from __future__ import annotations

import pandas as pd

from src.config import SYNTHETIC_DATA_DISCLOSURE, get_settings
from src.data.audit import load_raw_tables
from src.data.preprocessing import (
    WORKFORCE_COLS,
    build_annual_workforce_panel,
    build_quarterly_panel,
    compute_strain_score,
    fit_strain_bounds,
    save_processed_datasets,
)
from src.data.validation import assert_valid_raw_tables, validate_raw_tables


def test_settings_and_paths():
    settings = get_settings()
    assert settings.data_raw_dir.exists()
    assert settings.random_seed == 42
    assert settings.synthetic_data_disclosure == SYNTHETIC_DATA_DISCLOSURE


def test_raw_validation_passes():
    tables = load_raw_tables("data/raw")
    res = assert_valid_raw_tables(tables)
    assert res.passed is True
    assert all(res.checks.values())


def test_raw_validation_catches_bad_bounds():
    tables = load_raw_tables("data/raw")
    broken = {k: v.copy() for k, v in tables.items()}
    broken["health_performance"].loc[0, "icu_occupancy_pct"] = 125.0
    res = validate_raw_tables(broken)
    assert res.passed is False
    assert res.checks["percentage_bounds_valid"] is False


def test_quarterly_panel_shape_and_causal_workforce():
    df = build_quarterly_panel("data/raw")
    assert len(df) == 5936
    assert df["system_id"].nunique() == 212
    assert df["date_id"].nunique() == 28

    for col in WORKFORCE_COLS:
        assert int(df[col].notna().sum()) == 1484
        assert df.loc[df["quarter"] != 4, col].isna().all()
        assert df.loc[df["quarter"] == 4, col].notna().all()

        early_2018 = (df["year"] == df["year"].min()) & (df["quarter"] < 4)
        assert df.loc[early_2018, f"{col}_causal"].isna().all()
        assert df.loc[~early_2018, f"{col}_causal"].notna().all()
        assert df[f"{col}_ffill_bfill"].notna().all()

    assert df["strain_score"].between(0, 100).all()
    assert df["strain_score_causal"].dropna().between(0, 100).all()


def test_train_only_strain_bounds_helper():
    df = build_quarterly_panel("data/raw")
    train = df[df["date_id"] <= 20]
    bounds = fit_strain_bounds(train, burnout_col="burnout_index_causal")
    scored = compute_strain_score(df, burnout_col="burnout_index_causal", bounds=bounds)
    assert scored.dropna().between(0, 100).all()


def test_annual_workforce_panel_no_duplication():
    wf = build_annual_workforce_panel("data/raw")
    assert len(wf) == 1484
    assert wf["system_id"].nunique() == 212
    assert wf["survey_year"].nunique() == 7
    assert wf["burnout_index"].notna().all()
    assert wf["elective_wait_weeks"].notna().all()


def test_save_processed_datasets(tmp_path):
    paths = save_processed_datasets(raw_dir="data/raw", out_dir=tmp_path)
    for p in paths.values():
        assert p.exists() and p.stat().st_size > 0
    q = pd.read_pickle(paths["quarterly_pkl"])
    assert len(q) == 5936
