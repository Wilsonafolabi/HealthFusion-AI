from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd


REQUIRED_FILES = {
    "country": ["country.csv"],
    "date": ["date.csv"],
    "health_system": ["health_system.csv"],
    "health_performance": ["fact_health_performance.csv", "health_performance.csv"],
    "workforce": ["workforce.csv"],
}


def resolve_csv(raw_dir: Path, candidates: list[str]) -> Path:
    for name in candidates:
        p = raw_dir / name
        if p.exists():
            return p
    raise FileNotFoundError(f"None of {candidates} found in {raw_dir}")


def load_raw_tables(raw_dir: str | Path = "data/raw") -> dict[str, pd.DataFrame]:
    base = Path(raw_dir)
    return {k: pd.read_csv(resolve_csv(base, v)) for k, v in REQUIRED_FILES.items()}


def run_data_audit(
    raw_dir: str | Path = "data/raw",
    output_dir: str | Path = "outputs/tables",
) -> dict[str, Any]:
    base = Path(raw_dir)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    tables = load_raw_tables(base)
    country = tables["country"]
    date = tables["date"]
    hs = tables["health_system"]
    perf = tables["health_performance"]
    wf = tables["workforce"]

    perf_m = perf.merge(hs[["system_id", "country_id"]], on="system_id", suffixes=("", "_hs"))
    wf_m = wf.merge(hs[["system_id", "country_id"]], on="system_id", suffixes=("", "_hs"))
    wf_d = wf.merge(date[["date_id", "year", "quarter"]], on="date_id")

    checks = {
        "pk_country_unique": bool(country["country_id"].is_unique and country["iso3"].is_unique),
        "pk_date_unique": bool(date["date_id"].is_unique and date["year_quarter"].is_unique),
        "pk_system_unique": bool(hs["system_id"].is_unique and hs["system_code"].is_unique),
        "pk_perf_unique": bool(perf["perf_id"].is_unique and not perf.duplicated(["system_id", "date_id"]).any()),
        "pk_wf_unique": bool(wf["workforce_id"].is_unique and not wf.duplicated(["system_id", "survey_year"]).any()),
        "fk_integrity_all": bool(
            hs["country_id"].isin(country["country_id"]).all()
            and perf["system_id"].isin(hs["system_id"]).all()
            and perf["country_id"].isin(country["country_id"]).all()
            and perf["date_id"].isin(date["date_id"]).all()
            and wf["system_id"].isin(hs["system_id"]).all()
            and wf["country_id"].isin(country["country_id"]).all()
            and wf["date_id"].isin(date["date_id"]).all()
        ),
        "country_path_consistent": bool(
            (perf_m["country_id"] == perf_m["country_id_hs"]).all()
            and (wf_m["country_id"] == wf_m["country_id_hs"]).all()
        ),
        "workforce_q4_aligned": bool((wf_d["quarter"] == 4).all() and (wf_d["survey_year"] == wf_d["year"]).all()),
        "balanced_panel_perf": bool(len(hs) * len(date) == len(perf)),
        "balanced_panel_wf": bool(len(hs) * wf["survey_year"].nunique() == len(wf)),
        "zero_nulls_all_tables": bool(all(df.isnull().sum().sum() == 0 for df in tables.values())),
        "zero_duplicates_all_tables": bool(all(df.duplicated().sum() == 0 for df in tables.values())),
        "pct_bounds_valid": bool(
            perf["icu_occupancy_pct"].between(0, 100).all()
            and perf["ed_4hr_pct"].between(0, 100).all()
            and wf["burnout_index"].between(0, 100).all()
            and wf["vacancy_rate_pct"].between(0, 100).all()
        ),
    }

    summary_rows = [
        {
            "table": name,
            "rows": int(len(df)),
            "columns": int(df.shape[1]),
            "null_cells": int(df.isnull().sum().sum()),
            "duplicate_rows": int(df.duplicated().sum()),
        }
        for name, df in tables.items()
    ]
    summary_df = pd.DataFrame(summary_rows)
    summary_csv = out / "dataset_audit_summary.csv"
    summary_df.to_csv(summary_csv, index=False)

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "synthetic_data_disclosure": "All performance, workforce, and spending values are synthetic; do not cite as real-world evidence.",
        "table_summary": summary_rows,
        "integrity_checks": checks,
        "all_checks_passed": all(checks.values()),
    }
    report_json = out / "dataset_audit_report.json"
    report_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    raw_dir = os.getenv("DATA_RAW_DIR", "data/raw")
    res = run_data_audit(raw_dir=raw_dir)
    print(json.dumps(res, indent=2))
    if not res["all_checks_passed"]:
        raise SystemExit(1)
