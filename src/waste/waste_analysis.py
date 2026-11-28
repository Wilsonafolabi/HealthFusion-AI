from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import ensure_project_dirs, get_settings

WASTE_REQUIRED_COLUMNS = [
    "system_code",
    "reporting_date",
    "item_code",
    "item_category",
    "quantity_purchased",
    "quantity_consumed",
    "quantity_expired",
    "quantity_damaged",
    "quantity_discarded",
    "unit_cost_usd",
    "waste_reason",
    "disposal_method",
]

UNAVAILABLE_WASTE_MESSAGE = (
    "Direct inventory and clinical waste records are not included in the supplied challenge dataset. "
    "Upload operational waste tracking CSV records to activate measured wastage analysis."
)


def _waste_dir() -> Path:
    settings = ensure_project_dirs(get_settings())
    out = settings.outputs_dir / "waste"
    out.mkdir(parents=True, exist_ok=True)
    return out


def validate_and_analyze_waste_csv(
    csv_source: str | Path | io.StringIO,
    source_filename: str = "uploaded_waste.csv",
    save_outputs: bool = True,
) -> dict[str, Any]:
    """
    Validate uploaded wastage records and compute:
    - Waste quantity = expired + damaged + discarded (with double-counting safeguard)
    - Waste rate = waste_quantity / validated denominator (explicitly disclosed)
    - Financial waste = waste_quantity * unit_cost_usd
    - Consumption utilisation = quantity_consumed / validated denominator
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
            "message": UNAVAILABLE_WASTE_MESSAGE,
            "validation": {"is_valid": False, "errors": [f"CSV parsing error: {exc}"], "warnings": []},
        }

    errors: list[str] = []
    warnings: list[str] = []

    missing_cols = [c for c in WASTE_REQUIRED_COLUMNS if c not in raw_df.columns]
    if missing_cols:
        errors.append(f"Missing required columns: {', '.join(missing_cols)}")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_WASTE_MESSAGE,
            "validation": {
                "is_valid": False,
                "errors": errors,
                "warnings": warnings,
                "rows_submitted": int(len(raw_df)),
                "valid_rows": 0,
            },
        }

    if raw_df.empty:
        errors.append("Uploaded waste tracking CSV contains zero data rows.")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_WASTE_MESSAGE,
            "validation": {"is_valid": False, "errors": errors, "warnings": warnings, "rows_submitted": 0, "valid_rows": 0},
        }

    df = raw_df.copy()
    num_cols = [
        "quantity_purchased",
        "quantity_consumed",
        "quantity_expired",
        "quantity_damaged",
        "quantity_discarded",
        "unit_cost_usd",
    ]
    for col in num_cols:
        coerced = pd.to_numeric(df[col], errors="coerce")
        if (df[col].notna() & coerced.isna()).any():
            errors.append(f"Column '{col}' contains non-numeric values.")
        if (coerced < 0).any():
            errors.append(f"Column '{col}' contains negative values.")
        df[col] = coerced

    dup_count = int(df.duplicated(subset=["system_code", "reporting_date", "item_code"], keep=False).sum())
    if dup_count > 0:
        warnings.append(f"Detected {dup_count} duplicate rows on (system_code, reporting_date, item_code); deduplicated first occurrence before aggregation.")
        df = df.drop_duplicates(subset=["system_code", "reporting_date", "item_code"], keep="first").copy()

    valid_mask = (
        df[["system_code", "reporting_date", "item_code"]].notna().all(axis=1)
        & df[["quantity_consumed", "quantity_expired", "quantity_damaged", "quantity_discarded"]].notna().all(axis=1)
        & (df[["quantity_consumed", "quantity_expired", "quantity_damaged", "quantity_discarded"]] >= 0).all(axis=1)
        & (df["quantity_purchased"].isna() | (df["quantity_purchased"] >= 0))
        & (df["unit_cost_usd"].isna() | (df["unit_cost_usd"] >= 0))
    )
    valid_df = df.loc[valid_mask].copy()
    if valid_df.empty:
        errors.append("No valid wastage rows remained after validation.")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_WASTE_MESSAGE,
            "validation": {
                "is_valid": False,
                "errors": errors,
                "warnings": warnings,
                "rows_submitted": int(len(raw_df)),
                "valid_rows": 0,
            },
        }

    # Safeguard against double-counting expired/damaged inside quantity_discarded
    reason_str = valid_df["waste_reason"].fillna("").astype(str).str.lower()
    exp_plus_dmg = valid_df["quantity_expired"] + valid_df["quantity_damaged"]
    overlap_mask = (
        (valid_df["quantity_discarded"] > 0)
        & (exp_plus_dmg > 0)
        & (
            (valid_df["quantity_discarded"] == exp_plus_dmg)
            & (reason_str.str.contains("expired") | reason_str.str.contains("damaged") | reason_str.str.contains("duplicate"))
        )
    )
    double_counted_rows = int(overlap_mask.sum())
    if double_counted_rows > 0:
        warnings.append(
            f"Double-counting safeguard triggered on {double_counted_rows} rows where quantity_discarded "
            "repeated quantity_expired + quantity_damaged; excluded duplicate discarded count."
        )
    valid_df["effective_discarded"] = np.where(overlap_mask, 0.0, valid_df["quantity_discarded"])
    valid_df["waste_quantity"] = (
        valid_df["quantity_expired"] + valid_df["quantity_damaged"] + valid_df["effective_discarded"]
    ).round(4)

    # Explicit denominator selection
    accounted_total = valid_df["quantity_consumed"] + valid_df["waste_quantity"]
    use_purchased = valid_df["quantity_purchased"].notna() & (valid_df["quantity_purchased"] >= accounted_total) & (valid_df["quantity_purchased"] > 0)
    valid_df["denominator_quantity"] = np.where(use_purchased, valid_df["quantity_purchased"], accounted_total)
    valid_df["denominator_source"] = np.where(
        use_purchased,
        "quantity_purchased",
        "quantity_consumed + waste_quantity",
    )

    inconsistent_purch = valid_df["quantity_purchased"].notna() & (valid_df["quantity_purchased"] > 0) & (valid_df["quantity_purchased"] < accounted_total)
    if inconsistent_purch.any():
        warnings.append(
            f"{int(inconsistent_purch.sum())} rows have quantity_consumed + waste_quantity exceeding quantity_purchased "
            "(likely prior-period opening stock); used (quantity_consumed + waste_quantity) as denominator."
        )

    valid_df["waste_rate_pct"] = np.where(
        valid_df["denominator_quantity"] > 0,
        (valid_df["waste_quantity"] / valid_df["denominator_quantity"] * 100.0).round(2),
        0.0,
    )
    valid_df["consumption_utilisation_pct"] = np.where(
        valid_df["denominator_quantity"] > 0,
        (valid_df["quantity_consumed"] / valid_df["denominator_quantity"] * 100.0).round(2),
        0.0,
    )
    valid_df["financial_waste_usd"] = (valid_df["waste_quantity"] * valid_df["unit_cost_usd"]).round(2)

    by_category = (
        valid_df.groupby("item_category", as_index=False)
        .agg(
            records=("item_code", "count"),
            quantity_purchased=("quantity_purchased", "sum"),
            quantity_consumed=("quantity_consumed", "sum"),
            quantity_expired=("quantity_expired", "sum"),
            quantity_damaged=("quantity_damaged", "sum"),
            effective_discarded=("effective_discarded", "sum"),
            waste_quantity=("waste_quantity", "sum"),
            denominator_quantity=("denominator_quantity", "sum"),
            financial_waste_usd=("financial_waste_usd", "sum"),
        )
        .round(2)
    )
    by_category["waste_rate_pct"] = np.where(
        by_category["denominator_quantity"] > 0,
        (by_category["waste_quantity"] / by_category["denominator_quantity"] * 100.0).round(2),
        0.0,
    )

    by_system = (
        valid_df.groupby("system_code", as_index=False)
        .agg(
            records=("item_code", "count"),
            quantity_consumed=("quantity_consumed", "sum"),
            quantity_expired=("quantity_expired", "sum"),
            quantity_damaged=("quantity_damaged", "sum"),
            waste_quantity=("waste_quantity", "sum"),
            denominator_quantity=("denominator_quantity", "sum"),
            financial_waste_usd=("financial_waste_usd", "sum"),
        )
        .round(2)
    )
    by_system["waste_rate_pct"] = np.where(
        by_system["denominator_quantity"] > 0,
        (by_system["waste_quantity"] / by_system["denominator_quantity"] * 100.0).round(2),
        0.0,
    )
    by_system = by_system.sort_values("financial_waste_usd", ascending=False)

    total_denom = float(valid_df["denominator_quantity"].sum())
    total_waste = float(valid_df["waste_quantity"].sum())
    total_consumed = float(valid_df["quantity_consumed"].sum())

    formula_metadata = {
        "waste_quantity_formula": "quantity_expired + quantity_damaged + effective_discarded (double-counting guarded)",
        "waste_rate_formula": "waste_quantity / validated_denominator * 100",
        "consumption_utilisation_formula": "quantity_consumed / validated_denominator * 100",
        "financial_waste_formula": "waste_quantity * unit_cost_usd",
        "denominator_breakdown": valid_df["denominator_source"].value_counts().to_dict(),
    }

    summary = {
        "source_filename": source_filename,
        "analyzed_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_valid_records": int(len(valid_df)),
        "total_quantity_purchased": round(float(valid_df["quantity_purchased"].sum()), 2) if valid_df["quantity_purchased"].notna().any() else None,
        "total_quantity_consumed": round(total_consumed, 2),
        "total_quantity_expired": round(float(valid_df["quantity_expired"].sum()), 2),
        "total_quantity_damaged": round(float(valid_df["quantity_damaged"].sum()), 2),
        "total_effective_discarded": round(float(valid_df["effective_discarded"].sum()), 2),
        "total_waste_quantity": round(total_waste, 2),
        "total_denominator_quantity": round(total_denom, 2),
        "overall_waste_rate_pct": round((total_waste / total_denom * 100.0), 2) if total_denom > 0 else 0.0,
        "overall_consumption_utilisation_pct": round((total_consumed / total_denom * 100.0), 2) if total_denom > 0 else 0.0,
        "total_financial_waste_usd": round(float(valid_df["financial_waste_usd"].sum()), 2),
    }

    preview_cols = [
        "system_code",
        "reporting_date",
        "item_code",
        "item_category",
        "quantity_consumed",
        "quantity_expired",
        "quantity_damaged",
        "effective_discarded",
        "waste_quantity",
        "denominator_source",
        "waste_rate_pct",
        "financial_waste_usd",
    ]

    result: dict[str, Any] = {
        "has_measured_data": True,
        "is_valid": len(errors) == 0,
        "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
        "provenance_label": "User-supplied operational data",
        "formula_metadata": formula_metadata,
        "validation": {
            "is_valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "rows_submitted": int(len(raw_df)),
            "valid_rows": int(len(valid_df)),
            "duplicate_rows": dup_count,
            "double_counted_rows_guarded": double_counted_rows,
        },
        "summary": summary,
        "by_category": by_category.to_dict(orient="records"),
        "by_system": by_system.to_dict(orient="records"),
        "preview_rows": valid_df.head(15)[preview_cols].replace({np.nan: None}).to_dict(orient="records"),
    }

    if save_outputs:
        wdir = _waste_dir()
        valid_df.to_csv(wdir / "waste_analyzed_records.csv", index=False)
        (wdir / "waste_analysis_latest.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    return result


def get_waste_status() -> dict[str, Any]:
    wdir = _waste_dir()
    latest_path = wdir / "waste_analysis_latest.json"
    if latest_path.exists():
        return json.loads(latest_path.read_text(encoding="utf-8"))
    return {
        "has_measured_data": False,
        "provenance": "UNAVAILABLE_MEASUREMENT",
        "provenance_label": "Unavailable measurement",
        "message": UNAVAILABLE_WASTE_MESSAGE,
        "required_columns": WASTE_REQUIRED_COLUMNS,
    }
