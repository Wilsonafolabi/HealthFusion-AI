from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

import pandas as pd

EXPECTED_COLUMNS: dict[str, list[str]] = {
    "country": [
        "country_id",
        "iso3",
        "country_name",
        "who_region",
        "income_group",
        "is_oecd_member",
        "is_eu_member",
        "healthcare_model",
        "population_millions",
    ],
    "date": [
        "date_id",
        "quarter_start_date",
        "quarter_end_date",
        "year",
        "quarter",
        "year_quarter",
        "uk_fiscal_year",
        "pandemic_phase",
        "is_acute_pandemic",
    ],
    "health_system": [
        "system_id",
        "country_id",
        "system_code",
        "system_name",
        "area_type",
        "population_thousands",
        "hospitals_count",
    ],
    "health_performance": [
        "perf_id",
        "system_id",
        "country_id",
        "date_id",
        "beds_per_1000",
        "icu_occupancy_pct",
        "ed_4hr_pct",
        "elective_wait_weeks",
        "excess_mortality_per_100k",
        "mortality_per_1000",
        "readmission_30d_pct",
        "avg_length_of_stay_days",
        "cardiovascular_prevalence_pct",
        "diabetes_prevalence_pct",
        "cancer_incidence_per_100k",
        "respiratory_illness_pct",
        "health_spend_per_capita_usd",
    ],
    "workforce": [
        "workforce_id",
        "system_id",
        "country_id",
        "date_id",
        "survey_year",
        "doctors_per_1000",
        "nurses_per_1000",
        "vacancy_rate_pct",
        "burnout_index",
        "international_recruit_pct",
    ],
}

PCT_COLS_PERF = [
    "icu_occupancy_pct",
    "ed_4hr_pct",
    "readmission_30d_pct",
    "cardiovascular_prevalence_pct",
    "diabetes_prevalence_pct",
    "respiratory_illness_pct",
]

PCT_COLS_WF = [
    "vacancy_rate_pct",
    "burnout_index",
    "international_recruit_pct",
]


@dataclass
class ValidationResult:
    passed: bool
    checks: dict[str, bool] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def validate_raw_tables(tables: Mapping[str, pd.DataFrame]) -> ValidationResult:
    checks: dict[str, bool] = {}
    errors: list[str] = []

    missing_tables = [t for t in EXPECTED_COLUMNS if t not in tables]
    checks["all_required_tables_present"] = len(missing_tables) == 0
    if missing_tables:
        errors.append(f"Missing required tables: {missing_tables}")
        return ValidationResult(passed=False, checks=checks, errors=errors)

    # Schema checks
    schema_ok = True
    for name, expected in EXPECTED_COLUMNS.items():
        actual = set(tables[name].columns)
        missing_cols = [c for c in expected if c not in actual]
        if missing_cols:
            schema_ok = False
            errors.append(f"Table '{name}' missing columns: {missing_cols}")
    checks["schema_columns_valid"] = schema_ok
    if not schema_ok:
        return ValidationResult(passed=False, checks=checks, errors=errors)

    country = tables["country"]
    date = tables["date"]
    hs = tables["health_system"]
    perf = tables["health_performance"]
    wf = tables["workforce"]

    checks["non_empty_tables"] = all(len(df) > 0 for df in tables.values())
    checks["zero_nulls"] = all(int(df.isna().sum().sum()) == 0 for df in tables.values())
    checks["zero_duplicates"] = all(int(df.duplicated().sum()) == 0 for df in tables.values())

    checks["pk_unique"] = bool(
        country["country_id"].is_unique
        and country["iso3"].is_unique
        and date["date_id"].is_unique
        and date["year_quarter"].is_unique
        and hs["system_id"].is_unique
        and hs["system_code"].is_unique
        and perf["perf_id"].is_unique
        and not perf.duplicated(["system_id", "date_id"]).any()
        and wf["workforce_id"].is_unique
        and not wf.duplicated(["system_id", "survey_year"]).any()
    )

    checks["fk_integrity"] = bool(
        hs["country_id"].isin(country["country_id"]).all()
        and perf["system_id"].isin(hs["system_id"]).all()
        and perf["country_id"].isin(country["country_id"]).all()
        and perf["date_id"].isin(date["date_id"]).all()
        and wf["system_id"].isin(hs["system_id"]).all()
        and wf["country_id"].isin(country["country_id"]).all()
        and wf["date_id"].isin(date["date_id"]).all()
    )

    perf_m = perf[["system_id", "country_id"]].merge(
        hs[["system_id", "country_id"]], on="system_id", suffixes=("", "_hs")
    )
    wf_m = wf[["system_id", "country_id"]].merge(
        hs[["system_id", "country_id"]], on="system_id", suffixes=("", "_hs")
    )
    checks["country_path_consistent"] = bool(
        (perf_m["country_id"] == perf_m["country_id_hs"]).all()
        and (wf_m["country_id"] == wf_m["country_id_hs"]).all()
    )

    wf_d = wf[["date_id", "survey_year"]].merge(date[["date_id", "year", "quarter"]], on="date_id")
    checks["workforce_q4_aligned"] = bool(
        (wf_d["quarter"] == 4).all() and (wf_d["survey_year"] == wf_d["year"]).all()
    )

    checks["balanced_panels"] = bool(
        len(perf) == len(hs) * len(date)
        and len(wf) == len(hs) * wf["survey_year"].nunique()
    )

    checks["percentage_bounds_valid"] = bool(
        all(perf[c].between(0, 100).all() for c in PCT_COLS_PERF)
        and all(wf[c].between(0, 100).all() for c in PCT_COLS_WF)
    )

    checks["positive_domains_valid"] = bool(
        (country["population_millions"] > 0).all()
        and (hs["population_thousands"] > 0).all()
        and (hs["hospitals_count"] > 0).all()
        and (perf["beds_per_1000"] > 0).all()
        and (perf["avg_length_of_stay_days"] > 0).all()
        and (perf["health_spend_per_capita_usd"] > 0).all()
        and (perf["elective_wait_weeks"] >= 0).all()
        and (wf["doctors_per_1000"] > 0).all()
        and (wf["nurses_per_1000"] > 0).all()
    )

    for k, ok in checks.items():
        if not ok:
            errors.append(f"Validation check failed: {k}")

    return ValidationResult(passed=all(checks.values()), checks=checks, errors=errors)


def assert_valid_raw_tables(tables: Mapping[str, pd.DataFrame]) -> ValidationResult:
    result = validate_raw_tables(tables)
    if not result.passed:
        raise ValueError("Raw dataset validation failed: " + "; ".join(result.errors))
    return result
