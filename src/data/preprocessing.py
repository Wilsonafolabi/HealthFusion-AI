from __future__ import annotations

from pathlib import Path
from typing import Mapping

import numpy as np
import pandas as pd

from src.config import ensure_project_dirs, get_settings
from src.data.audit import load_raw_tables
from src.data.validation import assert_valid_raw_tables

WORKFORCE_COLS = [
    "doctors_per_1000",
    "nurses_per_1000",
    "vacancy_rate_pct",
    "burnout_index",
    "international_recruit_pct",
]

STRAIN_WEIGHTS: dict[str, float] = {
    "icu_occupancy_pct": 0.30,
    "elective_wait_weeks": 0.25,
    "ed_breach_pct": 0.20,
    "burnout_index": 0.15,
    "avg_length_of_stay_days": 0.10,
}

QUARTER_DAYS = 91.25
ASSUMED_BASE_OCCUPANCY = 0.80
CO2_TONNES_PER_BED_DAY = 0.125
CLINICAL_WASTE_TONNES_PER_BED_DAY = 0.0035
MAX_AVOIDABLE_SHARE = 0.45


def _to_bool(series: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(series):
        return series
    return series.astype(str).str.strip().str.lower().isin({"true", "1", "yes"})


def fit_minmax_bounds(
    df: pd.DataFrame,
    cols: list[str],
) -> dict[str, tuple[float, float]]:
    """Compute (min, max) scaling bounds on a reference/training slice."""
    bounds: dict[str, tuple[float, float]] = {}
    for col in cols:
        obj = df[col]
        if isinstance(obj, pd.DataFrame):
            raise ValueError(f"Duplicate column name detected for '{col}'.")
        s = obj.dropna()
        bounds[col] = (float(s.min()), float(s.max()))
    return bounds


def fit_strain_bounds(
    df: pd.DataFrame,
    burnout_col: str = "burnout_index_causal",
) -> dict[str, tuple[float, float]]:
    """Fit strain component (min, max) bounds on a training/reference split."""
    component_map = {
        "icu_occupancy_pct": "icu_occupancy_pct",
        "elective_wait_weeks": "elective_wait_weeks",
        "ed_breach_pct": "ed_breach_pct",
        "burnout_index": burnout_col,
        "avg_length_of_stay_days": "avg_length_of_stay_days",
    }
    bounds: dict[str, tuple[float, float]] = {}
    for key, col in component_map.items():
        s = df[col].dropna()
        bounds[key] = (float(s.min()), float(s.max()))
    return bounds


def compute_strain_score(
    df: pd.DataFrame,
    burnout_col: str = "burnout_index_ffill_bfill",
    bounds: Mapping[str, tuple[float, float]] | None = None,
) -> pd.Series:
    """
    Compute the 0-100 composite operational strain score.

    Pass `bounds` from `fit_strain_bounds(train_df)` during ML workflows
    to eliminate distributional leakage.
    """
    component_map = {
        "icu_occupancy_pct": "icu_occupancy_pct",
        "elective_wait_weeks": "elective_wait_weeks",
        "ed_breach_pct": "ed_breach_pct",
        "burnout_index": burnout_col,
        "avg_length_of_stay_days": "avg_length_of_stay_days",
    }

    active_bounds = dict(bounds) if bounds is not None else fit_strain_bounds(df, burnout_col=burnout_col)

    score = pd.Series(0.0, index=df.index, dtype="float64")
    for key, weight in STRAIN_WEIGHTS.items():
        col = component_map[key]
        lo, hi = active_bounds[key]
        denom = (hi - lo) if (hi - lo) > 1e-9 else 1.0
        norm = ((df[col] - lo) / denom).clip(lower=0.0, upper=1.0)
        score = score + weight * norm

    return (score * 100.0).round(4)


def fit_peer_efficiency_benchmarks(ref_df: pd.DataFrame) -> pd.DataFrame:
    """Compute 25th-percentile ALOS and 30-day readmission benchmarks per income group."""
    return (
        ref_df.groupby("income_group", as_index=False)
        .agg(
            alos_p25=("avg_length_of_stay_days", lambda s: float(np.percentile(s, 25))),
            readm_p25=("readmission_30d_pct", lambda s: float(np.percentile(s, 25))),
        )
    )


def build_quarterly_panel(
    raw_dir: str | Path | None = None,
    validate: bool = True,
) -> pd.DataFrame:
    """
    Build the canonical 5,936-row quarterly analytical panel.

    Workforce alignment conventions:
    - `<col>`: Exact Q4 survey observation (NaN in Q1-Q3). Never duplicated.
    - `<col>_causal`: Strictly causal forward-fill per health system (2018 Q1-Q3 remain NaN).
    - `<col>_ffill_bfill`: Full-span descriptive series for dashboards/descriptive summaries only.
    """
    settings = get_settings()
    base = Path(raw_dir) if raw_dir is not None else settings.data_raw_dir
    tables = load_raw_tables(base)
    if validate:
        assert_valid_raw_tables(tables)

    country = tables["country"].copy()
    date = tables["date"].copy()
    hs = tables["health_system"].drop(columns=["country_id"]).copy()
    wf = tables["workforce"].drop(columns=["workforce_id", "country_id", "survey_year"]).copy()
    perf = tables["health_performance"].copy()

    country["is_oecd_member"] = _to_bool(country["is_oecd_member"])
    country["is_eu_member"] = _to_bool(country["is_eu_member"])
    date["is_acute_pandemic"] = _to_bool(date["is_acute_pandemic"])
    date["quarter_start_date"] = pd.to_datetime(date["quarter_start_date"])
    date["quarter_end_date"] = pd.to_datetime(date["quarter_end_date"])

    df = (
        perf.merge(date, on="date_id", how="left")
        .merge(country, on="country_id", how="left")
        .merge(hs, on="system_id", how="left")
        .merge(wf, on=["system_id", "date_id"], how="left")
        .sort_values(["system_id", "date_id"])
        .reset_index(drop=True)
    )

    g = df.groupby("system_id", sort=False)
    for col in WORKFORCE_COLS:
        df[f"{col}_causal"] = g[col].ffill()
        df[f"{col}_ffill_bfill"] = df[f"{col}_causal"].groupby(df["system_id"]).bfill()

    df["ed_breach_pct"] = (100.0 - df["ed_4hr_pct"]).round(4)
    df["nurse_to_doctor_ratio_causal"] = df["nurses_per_1000_causal"] / df["doctors_per_1000_causal"]
    df["total_beds"] = df["beds_per_1000"] * df["population_thousands"]
    df["quarterly_bed_days_est"] = df["total_beds"] * QUARTER_DAYS * ASSUMED_BASE_OCCUPANCY

    peer_bench = fit_peer_efficiency_benchmarks(df)
    df = df.merge(peer_bench, on="income_group", how="left")

    df["excess_alos_days"] = (df["avg_length_of_stay_days"] - df["alos_p25"]).clip(lower=0.0)
    df["excess_alos_share"] = df["excess_alos_days"] / df["avg_length_of_stay_days"]
    df["excess_readm_pct"] = (df["readmission_30d_pct"] - df["readm_p25"]).clip(lower=0.0) / 100.0
    df["avoidable_bed_days"] = df["quarterly_bed_days_est"] * (
        df["excess_alos_share"] + 0.5 * df["excess_readm_pct"]
    ).clip(upper=MAX_AVOIDABLE_SHARE)
    df["avoidable_co2_tonnes"] = df["avoidable_bed_days"] * CO2_TONNES_PER_BED_DAY
    df["avoidable_waste_tonnes"] = df["avoidable_bed_days"] * CLINICAL_WASTE_TONNES_PER_BED_DAY

    df["strain_score"] = compute_strain_score(df, burnout_col="burnout_index_ffill_bfill")
    df["strain_score_causal"] = compute_strain_score(df, burnout_col="burnout_index_causal")

    g = df.groupby("system_id", sort=False)
    lag_targets = [
        "icu_occupancy_pct",
        "elective_wait_weeks",
        "ed_4hr_pct",
        "avg_length_of_stay_days",
        "readmission_30d_pct",
        "excess_mortality_per_100k",
        "strain_score_causal",
    ]
    for col in lag_targets:
        df[f"{col}_lag1"] = g[col].shift(1)
        df[f"{col}_lag4"] = g[col].shift(4)
        df[f"{col}_roll4"] = g[col].transform(lambda s: s.rolling(4, min_periods=1).mean())

    return df


def build_annual_workforce_panel(
    raw_dir: str | Path | None = None,
    validate: bool = True,
) -> pd.DataFrame:
    """
    Build the exact 1,484-row annual (Q4-aligned) workforce + annual-averaged
    performance panel with zero survey duplication or imputation.
    """
    settings = get_settings()
    base = Path(raw_dir) if raw_dir is not None else settings.data_raw_dir
    tables = load_raw_tables(base)
    if validate:
        assert_valid_raw_tables(tables)

    country = tables["country"].copy()
    date = tables["date"].copy()
    hs = tables["health_system"].drop(columns=["country_id"]).copy()
    wf = tables["workforce"].copy()
    perf = tables["health_performance"].merge(date[["date_id", "year", "pandemic_phase"]], on="date_id", how="left")

    country["is_oecd_member"] = _to_bool(country["is_oecd_member"])
    country["is_eu_member"] = _to_bool(country["is_eu_member"])

    annual_perf = (
        perf.groupby(["system_id", "year"], as_index=False)
        .agg(
            beds_per_1000=("beds_per_1000", "mean"),
            icu_occupancy_pct=("icu_occupancy_pct", "mean"),
            ed_4hr_pct=("ed_4hr_pct", "mean"),
            elective_wait_weeks=("elective_wait_weeks", "mean"),
            excess_mortality_per_100k=("excess_mortality_per_100k", "mean"),
            mortality_per_1000=("mortality_per_1000", "mean"),
            readmission_30d_pct=("readmission_30d_pct", "mean"),
            avg_length_of_stay_days=("avg_length_of_stay_days", "mean"),
            health_spend_per_capita_usd=("health_spend_per_capita_usd", "mean"),
        )
    )

    df = (
        wf.merge(country, on="country_id", how="left")
        .merge(hs, on="system_id", how="left")
        .merge(annual_perf, left_on=["system_id", "survey_year"], right_on=["system_id", "year"], how="left")
        .sort_values(["system_id", "survey_year"])
        .reset_index(drop=True)
    )
    df["ed_breach_pct"] = (100.0 - df["ed_4hr_pct"]).round(4)
    df["nurse_to_doctor_ratio"] = df["nurses_per_1000"] / df["doctors_per_1000"]
    df["total_clinicians_per_1000"] = df["doctors_per_1000"] + df["nurses_per_1000"]
    return df


def save_processed_datasets(
    raw_dir: str | Path | None = None,
    out_dir: str | Path | None = None,
) -> dict[str, Path]:
    settings = ensure_project_dirs()
    target_dir = Path(out_dir) if out_dir is not None else settings.data_processed_dir
    target_dir.mkdir(parents=True, exist_ok=True)

    quarterly = build_quarterly_panel(raw_dir=raw_dir, validate=True)
    annual_wf = build_annual_workforce_panel(raw_dir=raw_dir, validate=True)

    paths = {
        "quarterly_pkl": target_dir / "panel_quarterly.pkl",
        "quarterly_csv": target_dir / "panel_quarterly.csv",
        "annual_wf_pkl": target_dir / "panel_annual_workforce.pkl",
        "annual_wf_csv": target_dir / "panel_annual_workforce.csv",
    }
    quarterly.to_pickle(paths["quarterly_pkl"])
    quarterly.to_csv(paths["quarterly_csv"], index=False)
    annual_wf.to_pickle(paths["annual_wf_pkl"])
    annual_wf.to_csv(paths["annual_wf_csv"], index=False)
    return paths


if __name__ == "__main__":
    written = save_processed_datasets()
    for name, path in written.items():
        print(f"Saved {name}: {path}")
