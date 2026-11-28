from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import ensure_project_dirs, get_settings

SUPPLY_REQUIRED_COLUMNS = [
    "country_code",
    "system_code",
    "reporting_date",
    "item_code",
    "item_name",
    "item_category",
    "opening_stock",
    "quantity_received",
    "quantity_consumed",
    "quantity_expired",
    "quantity_damaged",
    "closing_stock",
    "reorder_level",
    "average_daily_consumption",
    "supplier_lead_time_days",
    "unit_cost_usd",
    "supplier_name",
]

SUPPLY_NUMERIC_COLUMNS = [
    "opening_stock",
    "quantity_received",
    "quantity_consumed",
    "quantity_expired",
    "quantity_damaged",
    "closing_stock",
    "reorder_level",
    "average_daily_consumption",
    "supplier_lead_time_days",
    "unit_cost_usd",
]

UNAVAILABLE_SUPPLY_MESSAGE = (
    "Direct inventory data is not included in the supplied challenge dataset. "
    "Upload operational inventory records to activate measured supply analysis."
)


def _supply_dir() -> Path:
    settings = ensure_project_dirs(get_settings())
    out = settings.outputs_dir / "supply"
    out.mkdir(parents=True, exist_ok=True)
    return out


def get_existing_capacity_proxies(limit: int = 20) -> dict[str, Any]:
    """
    Extract indirect operational-pressure and capacity proxies from the existing
    2024 Q4 dataset. Never interprets bed availability or spending as direct
    medicine stock or stockout measurements.
    """
    settings = ensure_project_dirs(get_settings())
    hri_sys_path = settings.outputs_tables_dir / "hri_systems_2024q4.csv"
    if not hri_sys_path.exists():
        return {
            "provenance": "UNAVAILABLE_MEASUREMENT",
            "disclaimer": "Capacity proxy table not found.",
            "records": [],
        }

    df = pd.read_csv(hri_sys_path)
    df["operational_pressure_index"] = (
        0.45 * df["icu_occupancy_pct"].clip(0, 100)
        + 0.35 * (100.0 - df["ed_4hr_pct"].clip(0, 100))
        + 0.20 * (df["elective_wait_weeks"].clip(0, 52) / 52.0 * 100.0)
    ).round(2)

    cols = [
        c
        for c in [
            "system_code",
            "system_name",
            "country_name",
            "iso3",
            "beds_per_1000",
            "icu_occupancy_pct",
            "ed_4hr_pct",
            "elective_wait_weeks",
            "health_spending_per_capita_usd",
            "avg_length_of_stay_days",
            "readmission_rate_pct",
            "operational_pressure_index",
        ]
        if c in df.columns
    ]
    ranked = df.sort_values("operational_pressure_index", ascending=False).head(limit)[cols]
    return {
        "provenance": "OBSERVED_DATASET_RESULT",
        "proxy_classification": "Capacity and operational-pressure proxies only (NOT direct medical supply measurements)",
        "operational_pressure_methodology": {
            "formula": "0.45 * clip(icu_occupancy_pct, 0, 100) + 0.35 * (100 - clip(ed_4hr_pct, 0, 100)) + 0.20 * (clip(elective_wait_weeks, 0, 52) / 52 * 100)",
            "variables": ["icu_occupancy_pct", "ed_4hr_pct", "elective_wait_weeks"],
            "normalisation": "All three components mapped onto a bounded [0, 100] strain scale (ED 4-hr compliance inverted; elective wait scaled against a 52-week ceiling).",
            "weights": {"icu_occupancy_pct": 0.45, "ed_4hr_shortfall_pct": 0.35, "elective_wait_weeks_scaled": 0.20},
        },
        "disclaimer": (
            "These indicators reflect hospital bed capacity, patient throughput, and per-capita spending "
            "from the 2024 Q4 dataset. They do NOT measure medicine inventory, stockouts, or supply adequacy."
        ),
        "summary": {
            "systems_evaluated": int(len(df)),
            "mean_icu_occupancy_pct": round(float(df["icu_occupancy_pct"].mean()), 2),
            "mean_ed_4hr_pct": round(float(df["ed_4hr_pct"].mean()), 2),
            "mean_elective_wait_weeks": round(float(df["elective_wait_weeks"].mean()), 2),
            "mean_beds_per_1000": round(float(df["beds_per_1000"].mean()), 2) if "beds_per_1000" in df.columns else None,
            "mean_spending_per_capita_usd": round(float(df["health_spending_per_capita_usd"].mean()), 2)
            if "health_spending_per_capita_usd" in df.columns
            else None,
        },
        "top_operational_pressure_systems": ranked.to_dict(orient="records"),
    }


def validate_and_analyze_supply_csv(
    csv_source: str | Path | io.StringIO,
    source_filename: str = "uploaded_supply.csv",
    save_outputs: bool = True,
) -> dict[str, Any]:
    """
    Validate user-supplied medical supply CSV records and compute:
    - Closing stock reconciliation: opening + received - consumed - expired - damaged
    - Stock coverage days: closing_stock / average_daily_consumption
    - Reorder threshold & lead-time status
    - Stockout indicator (strictly on validated rows with measured closing_stock)
    """
    try:
        if isinstance(csv_source, Path):
            raw_df = pd.read_csv(csv_source)
            source_filename = csv_source.name
        elif isinstance(csv_source, str) and "\n" not in csv_source and Path(csv_source).exists():
            p = Path(csv_source)
            raw_df = pd.read_csv(p)
            source_filename = p.name
        elif isinstance(csv_source, str):
            raw_df = pd.read_csv(io.StringIO(csv_source))
        else:
            raw_df = pd.read_csv(csv_source)
    except Exception as exc:
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_SUPPLY_MESSAGE,
            "validation": {
                "is_valid": False,
                "errors": [f"CSV parsing error: {exc}"],
                "warnings": [],
                "rows_submitted": 0,
                "valid_rows": 0,
            },
        }

    errors: list[str] = []
    warnings: list[str] = []

    missing_cols = [c for c in SUPPLY_REQUIRED_COLUMNS if c not in raw_df.columns]
    if missing_cols:
        errors.append(f"Missing required columns: {', '.join(missing_cols)}")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_SUPPLY_MESSAGE,
            "validation": {
                "is_valid": False,
                "errors": errors,
                "warnings": warnings,
                "rows_submitted": int(len(raw_df)),
                "valid_rows": 0,
            },
        }

    if raw_df.empty:
        errors.append("Uploaded CSV contains headers but zero data rows.")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_SUPPLY_MESSAGE,
            "validation": {
                "is_valid": False,
                "errors": errors,
                "warnings": warnings,
                "rows_submitted": 0,
                "valid_rows": 0,
            },
        }

    df = raw_df.copy()
    for col in SUPPLY_NUMERIC_COLUMNS:
        coerced = pd.to_numeric(df[col], errors="coerce")
        non_num_mask = df[col].notna() & coerced.isna()
        if non_num_mask.any():
            errors.append(f"Column '{col}' has {int(non_num_mask.sum())} non-numeric values.")
        neg_mask = coerced < 0
        if neg_mask.any():
            errors.append(f"Column '{col}' has {int(neg_mask.sum())} negative values.")
        df[col] = coerced

    missing_key_mask = df[["system_code", "reporting_date", "item_code"]].isna().any(axis=1)
    if missing_key_mask.any():
        errors.append(f"{int(missing_key_mask.sum())} rows are missing system_code, reporting_date, or item_code.")

    dup_mask = df.duplicated(subset=["system_code", "reporting_date", "item_code"], keep=False)
    duplicate_count = int(dup_mask.sum())
    if duplicate_count > 0:
        warnings.append(f"Detected {duplicate_count} duplicate rows on (system_code, reporting_date, item_code); deduplicated first occurrence before aggregation.")
        df = df.drop_duplicates(subset=["system_code", "reporting_date", "item_code"], keep="first").copy()

    valid_mask = ~missing_key_mask
    for col in SUPPLY_NUMERIC_COLUMNS:
        valid_mask = valid_mask & (df[col].isna() | (df[col] >= 0))
    # Require core stock movement columns for reconciliation
    core_stock_cols = ["opening_stock", "quantity_received", "quantity_consumed", "quantity_expired", "quantity_damaged", "closing_stock"]
    valid_mask = valid_mask & df[core_stock_cols].notna().all(axis=1)

    valid_df = df.loc[valid_mask].copy()
    if valid_df.empty:
        errors.append("No valid rows remained after schema, non-negativity, and completeness checks.")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_SUPPLY_MESSAGE,
            "validation": {
                "is_valid": False,
                "errors": errors,
                "warnings": warnings,
                "rows_submitted": int(len(raw_df)),
                "valid_rows": 0,
                "duplicate_rows": duplicate_count,
            },
        }

    # 1. Closing stock reconciliation
    valid_df["expected_closing_stock"] = (
        valid_df["opening_stock"]
        + valid_df["quantity_received"]
        - valid_df["quantity_consumed"]
        - valid_df["quantity_expired"]
        - valid_df["quantity_damaged"]
    )
    valid_df["reconciliation_variance"] = (valid_df["closing_stock"] - valid_df["expected_closing_stock"]).round(4)
    valid_df["is_reconciled"] = valid_df["reconciliation_variance"].abs() <= 1e-6
    unreconciled_count = int((~valid_df["is_reconciled"]).sum())
    if unreconciled_count > 0:
        warnings.append(
            f"{unreconciled_count} rows have closing_stock discrepancies vs (opening + received - consumed - expired - damaged)."
        )

    # 2. Stock coverage days (only where average_daily_consumption > 0)
    valid_df["stock_coverage_days"] = np.where(
        valid_df["average_daily_consumption"] > 0,
        (valid_df["closing_stock"] / valid_df["average_daily_consumption"]).round(2),
        np.nan,
    )

    # 3. Reorder status
    valid_df["below_reorder_level"] = valid_df["reorder_level"].notna() & (valid_df["closing_stock"] <= valid_df["reorder_level"])
    valid_df["below_lead_time_coverage"] = (
        valid_df["stock_coverage_days"].notna()
        & valid_df["supplier_lead_time_days"].notna()
        & (valid_df["stock_coverage_days"] <= valid_df["supplier_lead_time_days"])
    )
    valid_df["reorder_alert"] = valid_df["below_reorder_level"] | valid_df["below_lead_time_coverage"]

    # 4. Stockout indicator (strictly from validated closing_stock <= 0)
    valid_df["is_stockout"] = valid_df["closing_stock"] <= 0
    valid_df["closing_stock_value_usd"] = (valid_df["closing_stock"] * valid_df["unit_cost_usd"]).round(2)

    # Aggregations for dashboard
    by_category = (
        valid_df.groupby("item_category", as_index=False)
        .agg(
            item_records=("item_code", "count"),
            opening_stock=("opening_stock", "sum"),
            quantity_received=("quantity_received", "sum"),
            quantity_consumed=("quantity_consumed", "sum"),
            quantity_expired=("quantity_expired", "sum"),
            quantity_damaged=("quantity_damaged", "sum"),
            closing_stock=("closing_stock", "sum"),
            closing_value_usd=("closing_stock_value_usd", "sum"),
            mean_coverage_days=("stock_coverage_days", "mean"),
            reorder_alerts=("reorder_alert", "sum"),
            stockout_events=("is_stockout", "sum"),
        )
        .round(2)
        .to_dict(orient="records")
    )

    by_system = (
        valid_df.groupby(["country_code", "system_code"], as_index=False)
        .agg(
            records=("item_code", "count"),
            total_closing_stock=("closing_stock", "sum"),
            closing_value_usd=("closing_stock_value_usd", "sum"),
            mean_coverage_days=("stock_coverage_days", "mean"),
            items_below_reorder=("reorder_alert", "sum"),
            stockout_events=("is_stockout", "sum"),
            unreconciled_rows=("is_reconciled", lambda s: int((~s).sum())),
        )
        .round(2)
    )
    by_system["supply_risk_score"] = (
        (by_system["items_below_reorder"] / by_system["records"] * 50.0)
        + (by_system["stockout_events"] / by_system["records"] * 50.0)
    ).round(1)
    by_system = by_system.sort_values("supply_risk_score", ascending=False)

    by_supplier = (
        valid_df.dropna(subset=["supplier_name"])
        .groupby("supplier_name", as_index=False)
        .agg(
            items_supplied=("item_code", "count"),
            total_received=("quantity_received", "sum"),
            mean_lead_time_days=("supplier_lead_time_days", "mean"),
            min_lead_time_days=("supplier_lead_time_days", "min"),
            max_lead_time_days=("supplier_lead_time_days", "max"),
        )
        .round(2)
        .to_dict(orient="records")
    )

    stockout_history = (
        valid_df.groupby("reporting_date", as_index=False)
        .agg(
            records_evaluated=("item_code", "count"),
            stockout_events=("is_stockout", "sum"),
            reorder_alerts=("reorder_alert", "sum"),
            closing_stock=("closing_stock", "sum"),
            quantity_consumed=("quantity_consumed", "sum"),
        )
        .sort_values("reporting_date")
    )
    stockout_history["stockout_rate_pct"] = (
        stockout_history["stockout_events"] / stockout_history["records_evaluated"] * 100.0
    ).round(2)

    reorder_items = (
        valid_df.loc[valid_df["reorder_alert"]]
        .sort_values(["is_stockout", "stock_coverage_days"], ascending=[False, True])
        .head(25)[
            [
                "country_code",
                "system_code",
                "reporting_date",
                "item_code",
                "item_name",
                "item_category",
                "closing_stock",
                "reorder_level",
                "stock_coverage_days",
                "supplier_lead_time_days",
                "is_stockout",
            ]
        ]
        .replace({np.nan: None})
        .to_dict(orient="records")
    )

    preview_cols = [
        "system_code",
        "reporting_date",
        "item_code",
        "item_name",
        "item_category",
        "opening_stock",
        "quantity_received",
        "quantity_consumed",
        "closing_stock",
        "expected_closing_stock",
        "is_reconciled",
        "stock_coverage_days",
        "reorder_alert",
        "is_stockout",
    ]
    preview_rows = valid_df.head(15)[preview_cols].replace({np.nan: None}).to_dict(orient="records")

    summary = {
        "source_filename": source_filename,
        "analyzed_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_valid_records": int(len(valid_df)),
        "systems_covered": int(valid_df["system_code"].nunique()),
        "items_covered": int(valid_df["item_code"].nunique()),
        "total_opening_stock": round(float(valid_df["opening_stock"].sum()), 2),
        "total_quantity_received": round(float(valid_df["quantity_received"].sum()), 2),
        "total_quantity_consumed": round(float(valid_df["quantity_consumed"].sum()), 2),
        "total_quantity_expired": round(float(valid_df["quantity_expired"].sum()), 2),
        "total_quantity_damaged": round(float(valid_df["quantity_damaged"].sum()), 2),
        "total_closing_stock": round(float(valid_df["closing_stock"].sum()), 2),
        "total_closing_value_usd": round(float(valid_df["closing_stock_value_usd"].sum()), 2),
        "mean_stock_coverage_days": round(float(valid_df["stock_coverage_days"].dropna().mean()), 2)
        if valid_df["stock_coverage_days"].notna().any()
        else None,
        "items_below_reorder_count": int(valid_df["reorder_alert"].sum()),
        "stockout_events_count": int(valid_df["is_stockout"].sum()),
        "stockout_rate_pct": round(float(valid_df["is_stockout"].mean() * 100.0), 2),
        "reconciled_rows_count": int(valid_df["is_reconciled"].sum()),
        "unreconciled_rows_count": unreconciled_count,
    }

    result: dict[str, Any] = {
        "has_measured_data": True,
        "is_valid": len(errors) == 0,
        "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
        "provenance_label": "User-supplied operational data",
        "validation": {
            "is_valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "rows_submitted": int(len(raw_df)),
            "valid_rows": int(len(valid_df)),
            "duplicate_rows": duplicate_count,
            "unreconciled_rows": unreconciled_count,
        },
        "summary": summary,
        "by_category": by_category,
        "by_system": by_system.to_dict(orient="records"),
        "by_supplier": by_supplier,
        "stockout_history": stockout_history.to_dict(orient="records"),
        "reorder_items": reorder_items,
        "preview_rows": preview_rows,
    }

    if save_outputs:
        sdir = _supply_dir()
        valid_df.to_csv(sdir / "supply_analyzed_records.csv", index=False)
        (sdir / "supply_analysis_latest.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    return result


def get_supply_status() -> dict[str, Any]:
    sdir = _supply_dir()
    latest_path = sdir / "supply_analysis_latest.json"
    proxies = get_existing_capacity_proxies()
    if latest_path.exists():
        data = json.loads(latest_path.read_text(encoding="utf-8"))
        data["capacity_proxies"] = proxies
        return data
    return {
        "has_measured_data": False,
        "provenance": "UNAVAILABLE_MEASUREMENT",
        "provenance_label": "Unavailable measurement",
        "message": UNAVAILABLE_SUPPLY_MESSAGE,
        "required_columns": SUPPLY_REQUIRED_COLUMNS,
        "capacity_proxies": proxies,
    }
