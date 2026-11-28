from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import ensure_project_dirs, get_settings

ENVIRONMENTAL_REQUIRED_COLUMNS = [
    "system_code",
    "reporting_period",
    "electricity_consumption_kwh",
    "fuel_consumption_litres",
    "water_consumption_m3",
    "clinical_waste_kg",
    "general_waste_kg",
    "recycled_waste_kg",
    "patient_activity",
    "hospital_activity",
    "emission_factor_electricity",
    "emission_factor_fuel",
    "emission_factor_waste",
    "emission_factor_source",
]

UNAVAILABLE_ENVIRONMENTAL_MESSAGE = (
    "Direct hospital energy, water, clinical waste, and emissions records are not included in the supplied "
    "challenge dataset. Upload operational environmental records with documented emission factors to activate analysis."
)


def _environmental_dir() -> Path:
    settings = ensure_project_dirs(get_settings())
    out = settings.outputs_dir / "environmental"
    out.mkdir(parents=True, exist_ok=True)
    return out


def validate_and_analyze_environmental_csv(
    csv_source: str | Path | io.StringIO,
    source_filename: str = "uploaded_environmental.csv",
    factor_registry: list[dict[str, Any]] | None = None,
    save_outputs: bool = True,
) -> dict[str, Any]:
    """
    Validate uploaded environmental records and calculate ONLY supported operational
    emissions categories where both activity consumption and documented emission
    factors exist. Never invents emission factors or silently applies one country's
    factor to another. Never labels partial operational emissions as a complete
    hospital carbon footprint.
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
            "message": UNAVAILABLE_ENVIRONMENTAL_MESSAGE,
            "validation": {"is_valid": False, "errors": [f"CSV parsing error: {exc}"], "warnings": []},
        }

    errors: list[str] = []
    warnings: list[str] = []

    missing_cols = [c for c in ENVIRONMENTAL_REQUIRED_COLUMNS if c not in raw_df.columns]
    if missing_cols:
        errors.append(f"Missing required columns: {', '.join(missing_cols)}")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_ENVIRONMENTAL_MESSAGE,
            "validation": {
                "is_valid": False,
                "errors": errors,
                "warnings": warnings,
                "rows_submitted": int(len(raw_df)),
                "valid_rows": 0,
            },
        }

    if raw_df.empty:
        errors.append("Uploaded environmental CSV contains zero data rows.")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_ENVIRONMENTAL_MESSAGE,
            "validation": {"is_valid": False, "errors": errors, "warnings": warnings, "rows_submitted": 0, "valid_rows": 0},
        }

    df = raw_df.copy()
    num_cols = [
        "electricity_consumption_kwh",
        "fuel_consumption_litres",
        "water_consumption_m3",
        "clinical_waste_kg",
        "general_waste_kg",
        "recycled_waste_kg",
        "patient_activity",
        "hospital_activity",
        "emission_factor_electricity",
        "emission_factor_fuel",
        "emission_factor_waste",
    ]
    for col in num_cols:
        coerced = pd.to_numeric(df[col], errors="coerce")
        if (df[col].notna() & coerced.isna()).any():
            errors.append(f"Column '{col}' has non-numeric entries.")
        if (coerced < 0).any():
            errors.append(f"Column '{col}' has negative values.")
        df[col] = coerced

    dup_count = int(df.duplicated(subset=["system_code", "reporting_period"], keep=False).sum())
    if dup_count > 0:
        warnings.append(f"Detected {dup_count} duplicate rows on (system_code, reporting_period); deduplicated first occurrence before aggregation.")
        df = df.drop_duplicates(subset=["system_code", "reporting_period"], keep="first").copy()

    valid_mask = df[["system_code", "reporting_period"]].notna().all(axis=1)
    for col in num_cols:
        valid_mask = valid_mask & (df[col].isna() | (df[col] >= 0))

    valid_df = df.loc[valid_mask].copy()
    if valid_df.empty:
        errors.append("No valid environmental rows remained after validation.")
        return {
            "has_measured_data": False,
            "is_valid": False,
            "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
            "message": UNAVAILABLE_ENVIRONMENTAL_MESSAGE,
            "validation": {
                "is_valid": False,
                "errors": errors,
                "warnings": warnings,
                "rows_submitted": int(len(raw_df)),
                "valid_rows": 0,
            },
        }

    # Check emission factor source documentation (never silently invent or transfer factors)
    has_any_factor = valid_df[["emission_factor_electricity", "emission_factor_fuel", "emission_factor_waste"]].notna().any(axis=1)
    missing_source = has_any_factor & (
        valid_df["emission_factor_source"].isna()
        | (valid_df["emission_factor_source"].astype(str).str.strip() == "")
    )
    if missing_source.any():
        warnings.append(
            f"{int(missing_source.sum())} rows supply emission factors without documenting 'emission_factor_source'; "
            "excluded undocumented factors from emissions calculations."
        )
        valid_df.loc[missing_source, ["emission_factor_electricity", "emission_factor_fuel", "emission_factor_waste"]] = np.nan

    # Compute emissions ONLY where both consumption and factor are present
    valid_df["electricity_emissions_kgco2e"] = np.where(
        valid_df["electricity_consumption_kwh"].notna() & valid_df["emission_factor_electricity"].notna(),
        valid_df["electricity_consumption_kwh"] * valid_df["emission_factor_electricity"],
        np.nan,
    )
    valid_df["fuel_emissions_kgco2e"] = np.where(
        valid_df["fuel_consumption_litres"].notna() & valid_df["emission_factor_fuel"].notna(),
        valid_df["fuel_consumption_litres"] * valid_df["emission_factor_fuel"],
        np.nan,
    )
    non_recycled_waste_kg = valid_df["clinical_waste_kg"].fillna(0.0) + valid_df["general_waste_kg"].fillna(0.0)
    has_waste_qty = valid_df["clinical_waste_kg"].notna() | valid_df["general_waste_kg"].notna()
    valid_df["waste_emissions_kgco2e"] = np.where(
        has_waste_qty & valid_df["emission_factor_waste"].notna(),
        non_recycled_waste_kg * valid_df["emission_factor_waste"],
        np.nan,
    )

    em_cols = ["electricity_emissions_kgco2e", "fuel_emissions_kgco2e", "waste_emissions_kgco2e"]
    has_any_em = valid_df[em_cols].notna().any(axis=1)
    valid_df["total_measured_operational_emissions_kgco2e"] = np.where(
        has_any_em,
        valid_df[em_cols].fillna(0.0).sum(axis=1),
        np.nan,
    )

    included_sources: list[str] = []
    excluded_sources: list[str] = []
    if valid_df["electricity_emissions_kgco2e"].notna().any():
        included_sources.append("Electricity consumption (Scope 2 operational proxy)")
    else:
        excluded_sources.append("Electricity consumption (missing consumption or emission_factor_electricity)")

    if valid_df["fuel_emissions_kgco2e"].notna().any():
        included_sources.append("On-site fuel combustion (Scope 1 operational proxy)")
    else:
        excluded_sources.append("On-site fuel combustion (missing consumption or emission_factor_fuel)")

    if valid_df["waste_emissions_kgco2e"].notna().any():
        included_sources.append("Clinical & general waste treatment")
    else:
        excluded_sources.append("Waste treatment emissions (missing waste mass or emission_factor_waste)")

    # Always exclude unmeasured Scope 3 supply-chain / anaesthetic gas / travel categories explicitly
    excluded_sources.extend(
        [
            "Anaesthetic gases & metered-dose inhalers (not measured in template)",
            "Upstream pharmaceutical & medical device supply chain (Scope 3 not measured)",
            "Staff & patient travel (not measured)",
        ]
    )

    # Waste totals & recycling rate
    has_any_waste_col = valid_df[["clinical_waste_kg", "general_waste_kg", "recycled_waste_kg"]].notna().any(axis=1)
    valid_df["total_waste_kg"] = np.where(
        has_any_waste_col,
        valid_df["clinical_waste_kg"].fillna(0.0) + valid_df["general_waste_kg"].fillna(0.0) + valid_df["recycled_waste_kg"].fillna(0.0),
        np.nan,
    )
    valid_df["recycled_waste_pct"] = np.where(
        valid_df["total_waste_kg"] > 0,
        (valid_df["recycled_waste_kg"].fillna(0.0) / valid_df["total_waste_kg"] * 100.0).round(2),
        np.nan,
    )

    # Patient activity intensity metrics
    pa_pos = valid_df["patient_activity"].notna() & (valid_df["patient_activity"] > 0)
    valid_df["electricity_kwh_per_patient_activity"] = np.where(
        pa_pos & valid_df["electricity_consumption_kwh"].notna(),
        (valid_df["electricity_consumption_kwh"] / valid_df["patient_activity"]).round(4),
        np.nan,
    )
    valid_df["water_m3_per_patient_activity"] = np.where(
        pa_pos & valid_df["water_consumption_m3"].notna(),
        (valid_df["water_consumption_m3"] / valid_df["patient_activity"]).round(4),
        np.nan,
    )
    valid_df["waste_kg_per_patient_activity"] = np.where(
        pa_pos & (valid_df["total_waste_kg"] > 0),
        (valid_df["total_waste_kg"] / valid_df["patient_activity"]).round(4),
        np.nan,
    )
    valid_df["emissions_kgco2e_per_patient_activity"] = np.where(
        pa_pos & valid_df["total_measured_operational_emissions_kgco2e"].notna(),
        (valid_df["total_measured_operational_emissions_kgco2e"] / valid_df["patient_activity"]).round(4),
        np.nan,
    )

    trends = (
        valid_df.groupby("reporting_period", as_index=False)
        .agg(
            systems_reporting=("system_code", "nunique"),
            electricity_kwh=("electricity_consumption_kwh", "sum"),
            fuel_litres=("fuel_consumption_litres", "sum"),
            water_m3=("water_consumption_m3", "sum"),
            clinical_waste_kg=("clinical_waste_kg", "sum"),
            general_waste_kg=("general_waste_kg", "sum"),
            recycled_waste_kg=("recycled_waste_kg", "sum"),
            total_waste_kg=("total_waste_kg", "sum"),
            electricity_emissions_kgco2e=("electricity_emissions_kgco2e", "sum"),
            fuel_emissions_kgco2e=("fuel_emissions_kgco2e", "sum"),
            waste_emissions_kgco2e=("waste_emissions_kgco2e", "sum"),
            total_emissions_kgco2e=("total_measured_operational_emissions_kgco2e", "sum"),
            mean_emissions_intensity=("emissions_kgco2e_per_patient_activity", "mean"),
        )
        .sort_values("reporting_period")
        .round(2)
    )
    trends["recycled_waste_pct"] = np.where(
        trends["total_waste_kg"] > 0,
        (trends["recycled_waste_kg"] / trends["total_waste_kg"] * 100.0).round(2),
        0.0,
    )

    by_system = (
        valid_df.groupby("system_code", as_index=False)
        .agg(
            periods=("reporting_period", "count"),
            electricity_kwh=("electricity_consumption_kwh", "sum"),
            fuel_litres=("fuel_consumption_litres", "sum"),
            water_m3=("water_consumption_m3", "sum"),
            total_waste_kg=("total_waste_kg", "sum"),
            recycled_waste_kg=("recycled_waste_kg", "sum"),
            total_emissions_kgco2e=("total_measured_operational_emissions_kgco2e", "sum"),
            mean_emissions_intensity=("emissions_kgco2e_per_patient_activity", "mean"),
        )
        .round(2)
    )
    by_system["recycled_waste_pct"] = np.where(
        by_system["total_waste_kg"] > 0,
        (by_system["recycled_waste_kg"] / by_system["total_waste_kg"] * 100.0).round(2),
        0.0,
    )

    # Documented emission factor metadata table
    documented_sources = sorted(
        {str(s).strip() for s in valid_df["emission_factor_source"].dropna().tolist() if str(s).strip()}
    )
    factor_governance = factor_registry or [
        {
            "source_name": src,
            "reference": "User-supplied CSV emission_factor_source column",
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "units": "kgCO2e/kWh (electricity), kgCO2e/L (fuel), kgCO2e/kg (waste)",
            "geographic_applicability": "Applies strictly to systems explicitly tagged with this source in uploaded records",
        }
        for src in documented_sources
    ]

    tot_waste_all = float(valid_df["total_waste_kg"].sum())
    tot_recycled_all = float(valid_df["recycled_waste_kg"].fillna(0.0).sum())

    summary = {
        "source_filename": source_filename,
        "analyzed_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_valid_records": int(len(valid_df)),
        "systems_covered": int(valid_df["system_code"].nunique()),
        "total_electricity_kwh": round(float(valid_df["electricity_consumption_kwh"].fillna(0.0).sum()), 2),
        "total_fuel_litres": round(float(valid_df["fuel_consumption_litres"].fillna(0.0).sum()), 2),
        "total_water_m3": round(float(valid_df["water_consumption_m3"].fillna(0.0).sum()), 2),
        "total_clinical_waste_kg": round(float(valid_df["clinical_waste_kg"].fillna(0.0).sum()), 2),
        "total_general_waste_kg": round(float(valid_df["general_waste_kg"].fillna(0.0).sum()), 2),
        "total_recycled_waste_kg": round(tot_recycled_all, 2),
        "overall_recycling_rate_pct": round((tot_recycled_all / tot_waste_all * 100.0), 2) if tot_waste_all > 0 else 0.0,
        "electricity_emissions_kgco2e": round(float(valid_df["electricity_emissions_kgco2e"].fillna(0.0).sum()), 2),
        "fuel_emissions_kgco2e": round(float(valid_df["fuel_emissions_kgco2e"].fillna(0.0).sum()), 2),
        "waste_emissions_kgco2e": round(float(valid_df["waste_emissions_kgco2e"].fillna(0.0).sum()), 2),
        "total_measured_operational_emissions_kgco2e": round(
            float(valid_df["total_measured_operational_emissions_kgco2e"].fillna(0.0).sum()), 2
        ),
        "mean_emissions_kgco2e_per_patient_activity": round(
            float(valid_df["emissions_kgco2e_per_patient_activity"].dropna().mean()), 4
        )
        if valid_df["emissions_kgco2e_per_patient_activity"].notna().any()
        else None,
        "footprint_boundary_statement": (
            "Partial operational emissions covering ONLY included categories with documented emission factors ? "
            "NOT a complete hospital Scope 1/2/3 carbon footprint."
        ),
    }

    preview_cols = [
        "system_code",
        "reporting_period",
        "electricity_consumption_kwh",
        "fuel_consumption_litres",
        "water_consumption_m3",
        "total_waste_kg",
        "recycled_waste_pct",
        "total_measured_operational_emissions_kgco2e",
        "emissions_kgco2e_per_patient_activity",
        "emission_factor_source",
    ]

    result: dict[str, Any] = {
        "has_measured_data": True,
        "is_valid": len(errors) == 0,
        "provenance": "USER_SUPPLIED_OPERATIONAL_DATA",
        "factor_provenance": "EXTERNALLY_SOURCED_REFERENCE_DATA" if documented_sources else "UNAVAILABLE_MEASUREMENT",
        "provenance_label": "User-supplied operational data + documented emission factors",
        "boundary_disclosure": {
            "included_sources": included_sources,
            "excluded_sources": excluded_sources,
            "statement": summary["footprint_boundary_statement"],
        },
        "factor_governance": factor_governance,
        "validation": {
            "is_valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "rows_submitted": int(len(raw_df)),
            "valid_rows": int(len(valid_df)),
            "duplicate_rows": dup_count,
        },
        "summary": summary,
        "trends": trends.replace({np.nan: None}).to_dict(orient="records"),
        "by_system": by_system.replace({np.nan: None}).to_dict(orient="records"),
        "preview_rows": valid_df.head(15)[preview_cols].replace({np.nan: None}).to_dict(orient="records"),
    }

    if save_outputs:
        edir = _environmental_dir()
        valid_df.to_csv(edir / "environmental_analyzed_records.csv", index=False)
        (edir / "environmental_analysis_latest.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    return result


def get_environmental_status() -> dict[str, Any]:
    edir = _environmental_dir()
    latest_path = edir / "environmental_analysis_latest.json"
    if latest_path.exists():
        return json.loads(latest_path.read_text(encoding="utf-8"))
    return {
        "has_measured_data": False,
        "provenance": "UNAVAILABLE_MEASUREMENT",
        "provenance_label": "Unavailable measurement",
        "message": UNAVAILABLE_ENVIRONMENTAL_MESSAGE,
        "required_columns": ENVIRONMENTAL_REQUIRED_COLUMNS,
    }
