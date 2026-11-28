from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import ensure_project_dirs, get_settings

PROCUREMENT_REQUIRED_COLUMNS = [
    "purchase_order_id",
    "system_code",
    "order_date",
    "item_code",
    "item_category",
    "quantity_ordered",
    "quantity_received",
    "unit_price_usd",
    "total_order_value_usd",
    "supplier_name",
    "expected_delivery_date",
    "actual_delivery_date",
]

UNAVAILABLE_PROCUREMENT_MESSAGE = (
    "Direct procurement transaction records are not included in the supplied challenge dataset. "
    "Upload purchase-order CSV records using the schema template to activate measured procurement analysis."
)


def _procurement_dir() -> Path:
    settings = ensure_project_dirs(get_settings())
    out = settings.outputs_dir / "procurement"
    out.mkdir(parents=True, exist_ok=True)
    return out


def validate_and_analyze_procurement_csv(
    csv_source: str | Path | io.StringIO,
    source_filename: str = "uploaded_procurement.csv",
    save_outputs: bool = True,
) -> dict[str, Any]:
    """
    Validate uploaded procurement purchase-order records and compute:
    - Ordered vs received quantities & unfulfilled quantities
    - Procurement expenditure & observed unit price dispersion
    - Delivery delays & supplier on-time delivery performance
    - Supplier procurement concentration (HHI)
    Never claims intervention cost savings without a validated comparison baseline.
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
            "message": UNAVAILABLE_PROCUREMENT_MESSAGE,
            "validation": {"is_valid": False, "errors": [f"CSV parsing error: {exc}"], "warnings": []},
        }

    errors: list[str] = []
    warnings: list[str] = []

    missing_cols = [c for c in PROCUREMENT_REQUIRED_COLUMNS if c not in raw_df.columns]
    if missing_cols:
        errors.append(f"Missing required columns: {', '.join(missing_cols)}")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_PROCUREMENT_MESSAGE,
            "validation": {
                "is_valid": False,
                "errors": errors,
                "warnings": warnings,
                "rows_submitted": int(len(raw_df)),
                "valid_rows": 0,
            },
        }

    if raw_df.empty:
        errors.append("Uploaded procurement CSV contains zero data rows.")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_PROCUREMENT_MESSAGE,
            "validation": {"is_valid": False, "errors": errors, "warnings": warnings, "rows_submitted": 0, "valid_rows": 0},
        }

    df = raw_df.copy()
    num_cols = ["quantity_ordered", "quantity_received", "unit_price_usd", "total_order_value_usd"]
    for col in num_cols:
        coerced = pd.to_numeric(df[col], errors="coerce")
        if (df[col].notna() & coerced.isna()).any():
            errors.append(f"Column '{col}' contains non-numeric entries.")
        if (coerced < 0).any():
            errors.append(f"Column '{col}' contains negative values.")
        df[col] = coerced

    dup_count = int(df.duplicated(subset=["purchase_order_id", "item_code"], keep=False).sum())
    if dup_count > 0:
        warnings.append(f"Detected {dup_count} duplicate (purchase_order_id, item_code) records; deduplicated first occurrence before aggregation.")
        df = df.drop_duplicates(subset=["purchase_order_id", "item_code"], keep="first").copy()

    valid_mask = (
        df[["purchase_order_id", "system_code", "item_code"]].notna().all(axis=1)
        & df["quantity_ordered"].notna()
        & (df["quantity_ordered"] >= 0)
        & df["quantity_received"].notna()
        & (df["quantity_received"] >= 0)
        & df["unit_price_usd"].notna()
        & (df["unit_price_usd"] >= 0)
    )
    valid_df = df.loc[valid_mask].copy()
    if valid_df.empty:
        errors.append("No valid procurement rows remained after validation.")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_PROCUREMENT_MESSAGE,
            "validation": {
                "is_valid": False,
                "errors": errors,
                "warnings": warnings,
                "rows_submitted": int(len(raw_df)),
                "valid_rows": 0,
            },
        }

    valid_df["expected_order_value_usd"] = (valid_df["quantity_ordered"] * valid_df["unit_price_usd"]).round(2)
    valid_df["effective_order_value_usd"] = np.where(
        valid_df["total_order_value_usd"].notna() & (valid_df["total_order_value_usd"] >= 0),
        valid_df["total_order_value_usd"],
        valid_df["expected_order_value_usd"],
    )
    val_mismatch = (valid_df["effective_order_value_usd"] - valid_df["expected_order_value_usd"]).abs() > 0.05
    if val_mismatch.any():
        warnings.append(
            f"{int(val_mismatch.sum())} rows have total_order_value_usd differing from quantity_ordered * unit_price_usd."
        )

    valid_df["unfulfilled_quantity"] = (valid_df["quantity_ordered"] - valid_df["quantity_received"]).clip(lower=0.0)
    valid_df["fill_rate_pct"] = np.where(
        valid_df["quantity_ordered"] > 0,
        (valid_df["quantity_received"] / valid_df["quantity_ordered"] * 100.0).round(2),
        np.nan,
    )

    exp_dt = pd.to_datetime(valid_df["expected_delivery_date"], errors="coerce")
    act_dt = pd.to_datetime(valid_df["actual_delivery_date"], errors="coerce")
    valid_df["delivery_delay_days"] = (act_dt - exp_dt).dt.days
    valid_df["is_on_time"] = np.where(
        valid_df["delivery_delay_days"].notna(),
        valid_df["delivery_delay_days"] <= 0,
        np.nan,
    )

    # Observed unit price variance relative to item median across uploaded POs (not claimed savings)
    item_medians = valid_df.groupby("item_code")["unit_price_usd"].transform("median")
    valid_df["price_diff_vs_item_median_usd"] = (valid_df["unit_price_usd"] - item_medians).round(4)

    total_spend = float(valid_df["effective_order_value_usd"].sum())
    by_supplier = (
        valid_df.fillna({"supplier_name": "UNSPECIFIED"})
        .groupby("supplier_name", as_index=False)
        .agg(
            orders_count=("purchase_order_id", "count"),
            quantity_ordered=("quantity_ordered", "sum"),
            quantity_received=("quantity_received", "sum"),
            unfulfilled_quantity=("unfulfilled_quantity", "sum"),
            total_expenditure_usd=("effective_order_value_usd", "sum"),
            mean_fill_rate_pct=("fill_rate_pct", "mean"),
            mean_delay_days=("delivery_delay_days", "mean"),
            on_time_rate_pct=("is_on_time", lambda s: float(s.dropna().mean() * 100.0) if s.notna().any() else np.nan),
        )
        .round(2)
    )
    if total_spend > 0:
        by_supplier["expenditure_share_pct"] = (by_supplier["total_expenditure_usd"] / total_spend * 100.0).round(2)
        hhi_concentration = round(float((by_supplier["expenditure_share_pct"] ** 2).sum()), 2)
    else:
        by_supplier["expenditure_share_pct"] = 0.0
        hhi_concentration = 0.0
    by_supplier = by_supplier.sort_values("total_expenditure_usd", ascending=False)

    valid_df["order_month"] = pd.to_datetime(valid_df["order_date"], errors="coerce").dt.to_period("M").astype(str)
    expenditure_trends = (
        valid_df.groupby("order_month", as_index=False)
        .agg(
            orders_count=("purchase_order_id", "count"),
            expenditure_usd=("effective_order_value_usd", "sum"),
            quantity_ordered=("quantity_ordered", "sum"),
            quantity_received=("quantity_received", "sum"),
            unfulfilled_quantity=("unfulfilled_quantity", "sum"),
            mean_delay_days=("delivery_delay_days", "mean"),
        )
        .sort_values("order_month")
        .round(2)
    )

    by_category = (
        valid_df.groupby("item_category", as_index=False)
        .agg(
            orders_count=("purchase_order_id", "count"),
            quantity_ordered=("quantity_ordered", "sum"),
            quantity_received=("quantity_received", "sum"),
            unfulfilled_quantity=("unfulfilled_quantity", "sum"),
            expenditure_usd=("effective_order_value_usd", "sum"),
            mean_unit_price_usd=("unit_price_usd", "mean"),
            min_unit_price_usd=("unit_price_usd", "min"),
            max_unit_price_usd=("unit_price_usd", "max"),
        )
        .round(2)
        .to_dict(orient="records")
    )

    delivered_delays = valid_df["delivery_delay_days"].dropna()
    summary = {
        "source_filename": source_filename,
        "analyzed_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_valid_orders": int(len(valid_df)),
        "total_expenditure_usd": round(total_spend, 2),
        "total_quantity_ordered": round(float(valid_df["quantity_ordered"].sum()), 2),
        "total_quantity_received": round(float(valid_df["quantity_received"].sum()), 2),
        "total_unfulfilled_quantity": round(float(valid_df["unfulfilled_quantity"].sum()), 2),
        "overall_fill_rate_pct": round(
            float(valid_df["quantity_received"].sum() / valid_df["quantity_ordered"].sum() * 100.0), 2
        )
        if valid_df["quantity_ordered"].sum() > 0
        else None,
        "delivered_orders_evaluated": int(len(delivered_delays)),
        "mean_delivery_delay_days": round(float(delivered_delays.mean()), 2) if len(delivered_delays) > 0 else None,
        "on_time_delivery_rate_pct": round(float((delivered_delays <= 0).mean() * 100.0), 2)
        if len(delivered_delays) > 0
        else None,
        "supplier_concentration_hhi": hhi_concentration,
        "savings_claim_notice": "No procurement savings claimed: no validated pre-intervention baseline prices were supplied.",
    }

    preview_cols = [
        "purchase_order_id",
        "system_code",
        "order_date",
        "item_code",
        "item_category",
        "quantity_ordered",
        "quantity_received",
        "unfulfilled_quantity",
        "effective_order_value_usd",
        "supplier_name",
        "delivery_delay_days",
    ]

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
            "duplicate_rows": dup_count,
        },
        "summary": summary,
        "expenditure_trends": expenditure_trends.replace({np.nan: None}).to_dict(orient="records"),
        "by_supplier": by_supplier.replace({np.nan: None}).to_dict(orient="records"),
        "by_category": by_category,
        "preview_rows": valid_df.head(15)[preview_cols].replace({np.nan: None}).to_dict(orient="records"),
    }

    if save_outputs:
        pdir = _procurement_dir()
        valid_df.to_csv(pdir / "procurement_analyzed_records.csv", index=False)
        (pdir / "procurement_analysis_latest.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    return result


def get_procurement_status() -> dict[str, Any]:
    pdir = _procurement_dir()
    latest_path = pdir / "procurement_analysis_latest.json"
    if latest_path.exists():
        return json.loads(latest_path.read_text(encoding="utf-8"))
    return {
        "has_measured_data": False,
        "provenance": "UNAVAILABLE_MEASUREMENT",
        "provenance_label": "Unavailable measurement",
        "message": UNAVAILABLE_PROCUREMENT_MESSAGE,
        "required_columns": PROCUREMENT_REQUIRED_COLUMNS,
    }
