from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.config import get_settings
from src.data.preprocessing import compute_strain_score, fit_strain_bounds

FORBIDDEN_LEAKAGE_SUBSTRINGS = (
    "_ffill_bfill",
    "avoidable_",
    "excess_alos",
    "excess_readm",
)
FORBIDDEN_LEAKAGE_EXACT = {
    "strain_score",
    "strain_score_causal",
    "strain_score_causal_lag1",
    "strain_score_causal_lag4",
    "strain_score_causal_roll4",
    "alos_p25",
    "readm_p25",
    "doctors_per_1000",
    "nurses_per_1000",
    "vacancy_rate_pct",
    "burnout_index",
    "international_recruit_pct",
}

QUARTERLY_NUMERIC_FEATURES = [
    # Current operational & capacity state (dropped exact inverse ed_breach_pct)
    "beds_per_1000",
    "icu_occupancy_pct",
    "ed_4hr_pct",
    "elective_wait_weeks",
    "excess_mortality_per_100k",
    "mortality_per_1000",
    "readmission_30d_pct",
    "avg_length_of_stay_days",
    # Epidemiological & structural context
    "cardiovascular_prevalence_pct",
    "diabetes_prevalence_pct",
    "cancer_incidence_per_100k",
    "respiratory_illness_pct",
    "health_spend_per_capita_usd",
    "population_thousands",
    "hospitals_count",
    # Strictly causal workforce (most recent observed Q4 survey)
    "doctors_per_1000_causal",
    "nurses_per_1000_causal",
    "vacancy_rate_pct_causal",
    "burnout_index_causal",
    "international_recruit_pct_causal",
    "nurse_to_doctor_ratio_causal",
    # Orthogonal temporal dynamics (dropped raw *_lag1/*_lag4/*_roll4 and composite strain_score_tb_*)
    "icu_occupancy_pct_diff1",
    "icu_occupancy_pct_diff4",
    "icu_occupancy_pct_dev_roll4",
    "elective_wait_weeks_diff1",
    "elective_wait_weeks_diff4",
    "elective_wait_weeks_dev_roll4",
    "ed_4hr_pct_diff1",
    "ed_4hr_pct_diff4",
    "ed_4hr_pct_dev_roll4",
    "avg_length_of_stay_days_dev_roll4",
    "readmission_30d_pct_dev_roll4",
    "excess_mortality_per_100k_dev_roll4",
    # Seasonality & regime indicators
    "quarter_sin",
    "quarter_cos",
    "is_acute_pandemic_int",
    "is_oecd_member_int",
    "is_eu_member_int",
]

QUARTERLY_CATEGORICAL_FEATURES = [
    "income_group",
    "healthcare_model",
    "area_type",
    "who_region",
]

ANNUAL_WORKFORCE_NUMERIC_FEATURES = [
    # Dropped total_clinicians_per_1000 (exact sum) and ed_breach_pct (exact inverse)
    "doctors_per_1000",
    "nurses_per_1000",
    "vacancy_rate_pct",
    "burnout_index",
    "international_recruit_pct",
    "nurse_to_doctor_ratio",
    "beds_per_1000",
    "icu_occupancy_pct",
    "ed_4hr_pct",
    "elective_wait_weeks",
    "excess_mortality_per_100k",
    "mortality_per_1000",
    "readmission_30d_pct",
    "avg_length_of_stay_days",
    "health_spend_per_capita_usd",
    "population_thousands",
    "hospitals_count",
    # Orthogonal YoY changes (dropped raw *_lag1)
    "burnout_index_diff1",
    "vacancy_rate_pct_diff1",
    "icu_occupancy_pct_diff1",
    "is_oecd_member_int",
    "is_eu_member_int",
]

ANNUAL_WORKFORCE_CATEGORICAL_FEATURES = [
    "income_group",
    "healthcare_model",
    "area_type",
    "who_region",
]

DEFAULT_ICU_STRAIN_THRESHOLD = 85.0


@dataclass(frozen=True)
class ChronologicalDataset:
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame
    live_inference: pd.DataFrame
    numeric_features: list[str]
    categorical_features: list[str]
    strain_bounds: dict[str, tuple[float, float]] | None
    metadata: dict[str, Any]

    @property
    def feature_cols(self) -> list[str]:
        return self.numeric_features + self.categorical_features


def assert_no_leakage_features(feature_cols: list[str], allow_exact_workforce: bool = False) -> None:
    """Fail fast if any known leakage or non-causal column enters ML features."""
    for col in feature_cols:
        if col.startswith("target_"):
            raise ValueError(f"Target column leaked into features: {col}")
        for sub in FORBIDDEN_LEAKAGE_SUBSTRINGS:
            if sub in col:
                raise ValueError(f"Forbidden leakage column '{col}' matched '{sub}'.")
        if not allow_exact_workforce and col in FORBIDDEN_LEAKAGE_EXACT:
            raise ValueError(f"Forbidden non-causal / full-panel column in quarterly features: '{col}'.")


def load_processed_panels(processed_dir: str | Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    settings = get_settings()
    base = Path(processed_dir) if processed_dir is not None else settings.data_processed_dir
    quarterly = pd.read_pickle(base / "panel_quarterly.pkl")
    annual_wf = pd.read_pickle(base / "panel_annual_workforce.pkl")
    return quarterly, annual_wf


def build_quarterly_ml_dataset(
    quarterly_df: pd.DataFrame | None = None,
    icu_strain_threshold: float = DEFAULT_ICU_STRAIN_THRESHOLD,
    train_end_target_year: int = 2022,
    val_target_year: int = 2023,
    test_target_year: int = 2024,
) -> ChronologicalDataset:
    """
    Build leakage-free next-quarter (t -> t+1) supervised datasets and live
    inference slice from panel_quarterly.

    Chronological target-year splits:
      - Train: target_year <= 2022 (feature quarters 2018 Q4 .. 2022 Q3)
      - Val:   target_year == 2023 (feature quarters 2022 Q4 .. 2023 Q3)
      - Test:  target_year == 2024 (feature quarters 2023 Q4 .. 2024 Q3)
      - Live:  latest feature quarter (predicting next quarter)
    """
    if quarterly_df is None:
        quarterly_df, _ = load_processed_panels()

    df = quarterly_df.sort_values(["system_id", "date_id"]).reset_index(drop=True).copy()
    g = df.groupby("system_id", sort=False)

    # Next-quarter targets (strictly t+1)
    df["target_date_id"] = g["date_id"].shift(-1)
    df["target_year"] = g["year"].shift(-1)
    df["target_quarter"] = g["quarter"].shift(-1)
    df["target_year_quarter"] = g["year_quarter"].shift(-1)
    df["target_icu_occupancy_pct"] = g["icu_occupancy_pct"].shift(-1)
    df["target_elective_wait_weeks"] = g["elective_wait_weeks"].shift(-1)

    # Strictly causal orthogonal engineered features at time t
    df["icu_occupancy_pct_diff1"] = df["icu_occupancy_pct"] - df["icu_occupancy_pct_lag1"]
    df["icu_occupancy_pct_diff4"] = df["icu_occupancy_pct"] - df["icu_occupancy_pct_lag4"]
    df["icu_occupancy_pct_dev_roll4"] = df["icu_occupancy_pct"] - df["icu_occupancy_pct_roll4"]

    df["elective_wait_weeks_diff1"] = df["elective_wait_weeks"] - df["elective_wait_weeks_lag1"]
    df["elective_wait_weeks_diff4"] = df["elective_wait_weeks"] - df["elective_wait_weeks_lag4"]
    df["elective_wait_weeks_dev_roll4"] = df["elective_wait_weeks"] - df["elective_wait_weeks_roll4"]

    df["ed_4hr_pct_diff1"] = df["ed_4hr_pct"] - df["ed_4hr_pct_lag1"]
    df["ed_4hr_pct_diff4"] = df["ed_4hr_pct"] - df["ed_4hr_pct_lag4"]
    df["ed_4hr_pct_dev_roll4"] = df["ed_4hr_pct"] - df["ed_4hr_pct_roll4"]

    df["avg_length_of_stay_days_dev_roll4"] = (
        df["avg_length_of_stay_days"] - df["avg_length_of_stay_days_roll4"]
    )
    df["readmission_30d_pct_dev_roll4"] = (
        df["readmission_30d_pct"] - df["readmission_30d_pct_roll4"]
    )
    df["excess_mortality_per_100k_dev_roll4"] = (
        df["excess_mortality_per_100k"] - df["excess_mortality_per_100k_roll4"]
    )

    df["quarter_sin"] = np.sin(2.0 * np.pi * df["quarter"] / 4.0)
    df["quarter_cos"] = np.cos(2.0 * np.pi * df["quarter"] / 4.0)
    df["is_acute_pandemic_int"] = df["is_acute_pandemic"].astype(int)
    df["is_oecd_member_int"] = df["is_oecd_member"].astype(int)
    df["is_eu_member_int"] = df["is_eu_member"].astype(int)

    # Fit strain normalization bounds ONLY on training feature rows (kept for diagnostics/audit)
    train_bound_mask = (df["date_id"] >= 4) & (df["target_year"] <= train_end_target_year)
    train_bounds = fit_strain_bounds(df.loc[train_bound_mask], burnout_col="burnout_index_causal")

    df["strain_score_train_bounded"] = compute_strain_score(
        df, burnout_col="burnout_index_causal", bounds=train_bounds
    )
    g = df.groupby("system_id", sort=False)
    df["strain_score_tb_lag1"] = g["strain_score_train_bounded"].shift(1)
    df["strain_score_tb_roll4"] = g["strain_score_train_bounded"].transform(
        lambda s: s.rolling(4, min_periods=1).mean()
    )

    # Determine ICU high-strain threshold (fixed clinical 85%, fallback only if degenerate in train)
    train_targets_icu = df.loc[train_bound_mask, "target_icu_occupancy_pct"].dropna()
    pos_rate_default = float((train_targets_icu >= icu_strain_threshold).mean())
    active_threshold = float(icu_strain_threshold)
    threshold_basis = "clinical_fixed_85pct"
    if pos_rate_default < 0.05 or pos_rate_default > 0.95:
        active_threshold = float(np.percentile(train_targets_icu, 75))
        threshold_basis = "train_p75_fallback"

    df["target_icu_high_strain"] = np.where(
        df["target_icu_occupancy_pct"].notna(),
        (df["target_icu_occupancy_pct"] >= active_threshold).astype(float),
        np.nan,
    )

    assert_no_leakage_features(
        QUARTERLY_NUMERIC_FEATURES + QUARTERLY_CATEGORICAL_FEATURES,
        allow_exact_workforce=False,
    )

    # Supervised rows require date_id >= 4 (first causal workforce survey observed in 2018 Q4)
    supervised = df.loc[(df["date_id"] >= 4) & df["target_date_id"].notna()].copy()
    assert (supervised["target_date_id"] == supervised["date_id"] + 1).all(), (
        "Non-contiguous quarterly target detected in panel_quarterly."
    )

    train_df = supervised.loc[supervised["target_year"] <= train_end_target_year].reset_index(drop=True)
    val_df = supervised.loc[supervised["target_year"] == val_target_year].reset_index(drop=True)
    test_df = supervised.loc[supervised["target_year"] == test_target_year].reset_index(drop=True)

    max_date_id = int(df["date_id"].max())
    live_df = df.loc[df["date_id"] == max_date_id].reset_index(drop=True)

    # Hard chronological assertions
    assert int(train_df["target_date_id"].max()) < int(val_df["target_date_id"].min())
    assert int(val_df["target_date_id"].max()) < int(test_df["target_date_id"].min())
    assert int(train_df["date_id"].max()) < int(val_df["date_id"].min())
    assert int(val_df["date_id"].max()) < int(test_df["date_id"].min())

    live_year = int(live_df["year"].iloc[0])
    live_quarter = int(live_df["quarter"].iloc[0])
    next_year, next_q = (live_year + 1, 1) if live_quarter == 4 else (live_year, live_quarter + 1)
    live_horizon = f"{next_year} Q{next_q}"

    metadata = {
        "panel": "panel_quarterly",
        "icu_strain_threshold": round(active_threshold, 4),
        "icu_strain_threshold_basis": threshold_basis,
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "test_rows": int(len(test_df)),
        "live_rows": int(len(live_df)),
        "train_feature_quarters": [str(train_df["year_quarter"].min()), str(train_df["year_quarter"].max())],
        "train_target_quarters": [str(train_df["target_year_quarter"].min()), str(train_df["target_year_quarter"].max())],
        "val_target_quarters": [str(val_df["target_year_quarter"].min()), str(val_df["target_year_quarter"].max())],
        "test_target_quarters": [str(test_df["target_year_quarter"].min()), str(test_df["target_year_quarter"].max())],
        "live_feature_quarter": str(live_df["year_quarter"].iloc[0]),
        "live_forecast_horizon": live_horizon,
        "train_positive_rate_model_b": round(float(train_df["target_icu_high_strain"].mean()), 4),
        "val_positive_rate_model_b": round(float(val_df["target_icu_high_strain"].mean()), 4),
        "test_positive_rate_model_b": round(float(test_df["target_icu_high_strain"].mean()), 4),
    }

    return ChronologicalDataset(
        train=train_df,
        val=val_df,
        test=test_df,
        live_inference=live_df,
        numeric_features=list(QUARTERLY_NUMERIC_FEATURES),
        categorical_features=list(QUARTERLY_CATEGORICAL_FEATURES),
        strain_bounds=train_bounds,
        metadata=metadata,
    )


def build_annual_workforce_ml_dataset(
    annual_wf_df: pd.DataFrame | None = None,
    train_end_target_year: int = 2022,
    val_target_year: int = 2023,
    test_target_year: int = 2024,
) -> ChronologicalDataset:
    """
    Build strictly chronological next-year (y -> y+1) dataset for Model D
    (Annual Workforce Pressure / Burnout Audit) on exact Q4 annual survey waves.
    """
    if annual_wf_df is None:
        _, annual_wf_df = load_processed_panels()

    df = annual_wf_df.sort_values(["system_id", "survey_year"]).reset_index(drop=True).copy()
    g = df.groupby("system_id", sort=False)

    df["target_year"] = g["survey_year"].shift(-1)
    df["target_burnout_index"] = g["burnout_index"].shift(-1)

    df["burnout_index_lag1"] = g["burnout_index"].shift(1)
    df["burnout_index_diff1"] = df["burnout_index"] - df["burnout_index_lag1"]
    df["vacancy_rate_pct_lag1"] = g["vacancy_rate_pct"].shift(1)
    df["vacancy_rate_pct_diff1"] = df["vacancy_rate_pct"] - df["vacancy_rate_pct_lag1"]
    df["icu_occupancy_pct_lag1"] = g["icu_occupancy_pct"].shift(1)
    df["icu_occupancy_pct_diff1"] = df["icu_occupancy_pct"] - df["icu_occupancy_pct_lag1"]
    df["is_oecd_member_int"] = df["is_oecd_member"].astype(int)
    df["is_eu_member_int"] = df["is_eu_member"].astype(int)

    assert_no_leakage_features(
        ANNUAL_WORKFORCE_NUMERIC_FEATURES + ANNUAL_WORKFORCE_CATEGORICAL_FEATURES,
        allow_exact_workforce=True,
    )

    supervised = df.loc[df["target_year"].notna()].copy()
    assert (supervised["target_year"] == supervised["survey_year"] + 1).all(), (
        "Non-contiguous annual target detected in panel_annual_workforce."
    )

    train_df = supervised.loc[supervised["target_year"] <= train_end_target_year].reset_index(drop=True)
    val_df = supervised.loc[supervised["target_year"] == val_target_year].reset_index(drop=True)
    test_df = supervised.loc[supervised["target_year"] == test_target_year].reset_index(drop=True)

    max_year = int(df["survey_year"].max())
    live_df = df.loc[df["survey_year"] == max_year].reset_index(drop=True)

    assert int(train_df["target_year"].max()) < int(val_df["target_year"].min())
    assert int(val_df["target_year"].max()) < int(test_df["target_year"].min())

    metadata = {
        "panel": "panel_annual_workforce",
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "test_rows": int(len(test_df)),
        "live_rows": int(len(live_df)),
        "train_target_years": [int(train_df["target_year"].min()), int(train_df["target_year"].max())],
        "val_target_year": int(val_target_year),
        "test_target_year": int(test_target_year),
        "live_feature_year": max_year,
        "live_forecast_horizon": str(max_year + 1),
    }

    return ChronologicalDataset(
        train=train_df,
        val=val_df,
        test=test_df,
        live_inference=live_df,
        numeric_features=list(ANNUAL_WORKFORCE_NUMERIC_FEATURES),
        categorical_features=list(ANNUAL_WORKFORCE_CATEGORICAL_FEATURES),
        strain_bounds=None,
        metadata=metadata,
    )


def build_preprocessor(
    numeric_features: list[str],
    categorical_features: list[str],
    scale_numeric: bool = True,
) -> ColumnTransformer:
    num_steps: list[tuple[str, Any]] = [("imputer", SimpleImputer(strategy="median"))]
    if scale_numeric:
        num_steps.append(("scaler", StandardScaler()))

    cat_steps: list[tuple[str, Any]] = [
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ]

    return ColumnTransformer(
        transformers=[
            ("num", Pipeline(num_steps), numeric_features),
            ("cat", Pipeline(cat_steps), categorical_features),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )
