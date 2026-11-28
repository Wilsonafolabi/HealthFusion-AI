from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np
import pandas as pd

from src.config import SYNTHETIC_DATA_DISCLOSURE

HRI_METHODOLOGY_DISCLOSURE = (
    "Proposed decision-support index derived from synthetic hackathon data; "
    "not an official WHO ranking or validated clinical benchmark. "
    "Direct pharmaceutical inventory, medical supply stockouts, spare staffing capacity, "
    "and intervention costs are absent from the dataset and are not fabricated."
)

# 4-Dimension Research Formulation (Master Spec Section 8)
FOUR_DIMENSION_WEIGHTS: dict[str, float] = {
    "capacity_resilience": 0.30,
    "service_recovery": 0.25,
    "workforce_resilience": 0.25,
    "resource_utilisation": 0.20,
}

# 3-Pillar Phase 3 Formulation (aligned to Stage 6 Optimisation Engine)
THREE_PILLAR_WEIGHTS: dict[str, float] = {
    "pillar_capacity": 0.35,
    "pillar_workforce": 0.35,
    "pillar_flow_utilisation": 0.30,
}

# Indicator specifications: (column, higher_is_better, dimension, sub_weight, clinical_note)
INDICATOR_SPECS: list[dict[str, Any]] = [
    {
        "indicator": "beds_per_1000",
        "dimension": "capacity_resilience",
        "weight_in_dim": 0.45,
        "higher_is_better": True,
        "description": "Acute hospital bed capacity per 1,000 population",
    },
    {
        "indicator": "icu_headroom_pct",
        "dimension": "capacity_resilience",
        "weight_in_dim": 0.55,
        "higher_is_better": True,
        "description": "Available ICU spare headroom (100 - icu_occupancy_pct)",
    },
    {
        "indicator": "ed_4hr_pct",
        "dimension": "service_recovery",
        "weight_in_dim": 0.45,
        "higher_is_better": True,
        "description": "Emergency department 4-hour turnaround performance (%)",
    },
    {
        "indicator": "elective_wait_weeks",
        "dimension": "service_recovery",
        "weight_in_dim": 0.35,
        "higher_is_better": False,
        "description": "Elective procedure median waiting time (weeks)",
    },
    {
        "indicator": "excess_mortality_per_100k",
        "dimension": "service_recovery",
        "weight_in_dim": 0.20,
        "higher_is_better": False,
        "description": "Excess mortality per 100,000 population",
    },
    {
        "indicator": "doctors_per_1000_causal",
        "dimension": "workforce_resilience",
        "weight_in_dim": 0.25,
        "higher_is_better": True,
        "description": "Physicians per 1,000 population (strictly causal Q4 survey)",
    },
    {
        "indicator": "nurses_per_1000_causal",
        "dimension": "workforce_resilience",
        "weight_in_dim": 0.25,
        "higher_is_better": True,
        "description": "Nurses per 1,000 population (strictly causal Q4 survey)",
    },
    {
        "indicator": "vacancy_rate_pct_causal",
        "dimension": "workforce_resilience",
        "weight_in_dim": 0.25,
        "higher_is_better": False,
        "description": "Clinical staff vacancy rate % (strictly causal Q4 survey)",
    },
    {
        "indicator": "burnout_index_causal",
        "dimension": "workforce_resilience",
        "weight_in_dim": 0.25,
        "higher_is_better": False,
        "description": "Workforce burnout index (strictly causal Q4 survey)",
    },
    {
        "indicator": "avg_length_of_stay_days",
        "dimension": "resource_utilisation",
        "weight_in_dim": 0.50,
        "higher_is_better": False,
        "description": "Inpatient average length of stay (days; flow efficiency proxy)",
    },
    {
        "indicator": "readmission_30d_pct",
        "dimension": "resource_utilisation",
        "weight_in_dim": 0.50,
        "higher_is_better": False,
        "description": "30-day unplanned hospital readmission rate (%)",
    },
]

RECONCILIATION_SPEC: dict[str, Any] = {
    "summary": (
        "Explicit mathematical reconciliation between the 4-Dimension Research HRI "
        "(Section 8) and the 3-Pillar CES Optimisation HRI (Phase 3)."
    ),
    "four_dimension_weights": FOUR_DIMENSION_WEIGHTS,
    "three_pillar_weights": THREE_PILLAR_WEIGHTS,
    "pillar_mapping": {
        "pillar_capacity": "1.00 * capacity_resilience (beds_per_1000 + ICU headroom)",
        "pillar_workforce": "1.00 * workforce_resilience (causal doctors, nurses, vacancy, burnout)",
        "pillar_flow_utilisation": (
            "0.55 * service_recovery + 0.45 * resource_utilisation "
            "(ED 4hr, elective wait, excess mortality, ALOS, 30d readmission; "
            "direct medical supply/inventory is unavailable in the dataset and labelled scenario-only)"
        ),
    },
    "ces_rho_default": -0.5,
    "ces_elasticity_of_substitution": round(1.0 / (1.0 - (-0.5)), 4),
    "unavailable_indicators_not_fabricated": [
        "pharmaceutical_inventory",
        "medicine_expiry",
        "medical_supply_procurement",
        "spare_staffing_capacity",
        "intervention_unit_costs",
        "measured_electricity_water_carbon",
    ],
}


@dataclass(frozen=True)
class HRIBounds:
    bounds: dict[str, tuple[float, float]]

    def to_dict(self) -> dict[str, list[float]]:
        return {k: [round(v[0], 6), round(v[1], 6)] for k, v in self.bounds.items()}


def validate_weights(weights: Mapping[str, float], expected_keys: set[str] | None = None) -> dict[str, float]:
    clean = {str(k): float(v) for k, v in weights.items()}
    if expected_keys is not None and set(clean.keys()) != expected_keys:
        raise ValueError(f"Weight keys {set(clean.keys())} do not match expected {expected_keys}.")
    if any(v < 0.0 for v in clean.values()):
        raise ValueError("HRI weights must be non-negative.")
    total = sum(clean.values())
    if not np.isclose(total, 1.0, atol=1e-6):
        raise ValueError(f"HRI weights must sum to 1.0 (got {total:.6f}).")
    return clean


def prepare_hri_indicators(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    if "icu_headroom_pct" not in work.columns:
        work["icu_headroom_pct"] = (100.0 - work["icu_occupancy_pct"]).clip(lower=0.0, upper=100.0)
    return work


def fit_hri_bounds(ref_df: pd.DataFrame) -> HRIBounds:
    """Fit 1st-to-99th percentile robust min-max bounds on reference observations."""
    work = prepare_hri_indicators(ref_df)
    bounds: dict[str, tuple[float, float]] = {}
    for spec in INDICATOR_SPECS:
        col = spec["indicator"]
        if col not in work.columns:
            raise KeyError(f"Missing required HRI indicator column: '{col}'")
        s = work[col].dropna().to_numpy(dtype=float)
        if len(s) == 0:
            raise ValueError(f"Indicator '{col}' has no non-null values in reference data.")
        lo = float(np.percentile(s, 1.0))
        hi = float(np.percentile(s, 99.0))
        if hi - lo <= 1e-9:
            lo, hi = float(np.min(s)), float(np.max(s))
        bounds[col] = (lo, hi)
    return HRIBounds(bounds=bounds)


def ces_aggregate(
    pillars: np.ndarray,
    weights: np.ndarray,
    rho: float = -0.5,
    eps: float = 1e-3,
) -> np.ndarray:
    """
    Constant Elasticity of Substitution (CES) aggregation on [0, 100] pillar scores.
    For rho < 1 (default rho = -0.5), penalises imbalanced bottlenecks across pillars.
    """
    p = np.clip(np.asarray(pillars, dtype=float), eps, 100.0)
    w = np.asarray(weights, dtype=float)
    w = w / w.sum()
    if abs(rho) < 1e-8:
        # Cobb-Douglas limit (rho -> 0)
        return np.exp(np.sum(w * np.log(p), axis=1))
    inner = np.sum(w * (p ** rho), axis=1)
    return np.clip(inner ** (1.0 / rho), 0.0, 100.0)


def compute_hri_scores(
    df: pd.DataFrame,
    bounds: HRIBounds | None = None,
    dim_weights: Mapping[str, float] | None = None,
    pillar_weights: Mapping[str, float] | None = None,
    ces_rho: float = -0.5,
) -> pd.DataFrame:
    """
    Compute normalised indicator scores, 4-dimension HRI, 3-pillar CES HRI,
    vulnerability-adjusted HRI, and explicit reconciliation diagnostics.
    """
    d_weights = validate_weights(
        dim_weights or FOUR_DIMENSION_WEIGHTS,
        expected_keys=set(FOUR_DIMENSION_WEIGHTS.keys()),
    )
    p_weights = validate_weights(
        pillar_weights or THREE_PILLAR_WEIGHTS,
        expected_keys=set(THREE_PILLAR_WEIGHTS.keys()),
    )

    work = prepare_hri_indicators(df)
    active_bounds = bounds if bounds is not None else fit_hri_bounds(work)

    # Normalise each indicator to [0, 100] where 100 = highest resilience
    norm_cols: dict[str, pd.Series] = {}
    for spec in INDICATOR_SPECS:
        col = spec["indicator"]
        lo, hi = active_bounds.bounds[col]
        denom = (hi - lo) if (hi - lo) > 1e-9 else 1.0
        raw_scaled = ((work[col] - lo) / denom).clip(lower=0.0, upper=1.0)
        if not spec["higher_is_better"]:
            raw_scaled = 1.0 - raw_scaled
        norm_cols[col] = raw_scaled * 100.0

    # Aggregate into the 4 research dimensions with missing-value weight renormalisation
    dim_scores: dict[str, pd.Series] = {}
    for dim_name in FOUR_DIMENSION_WEIGHTS:
        specs_in_dim = [s for s in INDICATOR_SPECS if s["dimension"] == dim_name]
        num = pd.Series(0.0, index=work.index, dtype="float64")
        den = pd.Series(0.0, index=work.index, dtype="float64")
        for s in specs_in_dim:
            vals = norm_cols[s["indicator"]]
            w = float(s["weight_in_dim"])
            valid = vals.notna()
            num = num + vals.fillna(0.0) * w
            den = den + valid.astype(float) * w
        dim_scores[dim_name] = np.where(den > 0.0, num / den, np.nan)

    out = work.copy()
    for dim_name, series_vals in dim_scores.items():
        out[f"hri_dim_{dim_name}"] = np.round(series_vals, 4)

    # 4-Dimension weighted linear HRI (0-100)
    hri_4d_num = pd.Series(0.0, index=out.index, dtype="float64")
    hri_4d_den = pd.Series(0.0, index=out.index, dtype="float64")
    for dim_name, w in d_weights.items():
        s = out[f"hri_dim_{dim_name}"]
        valid = s.notna()
        hri_4d_num = hri_4d_num + s.fillna(0.0) * w
        hri_4d_den = hri_4d_den + valid.astype(float) * w
    out["hri_4d_score"] = np.round(np.where(hri_4d_den > 0.0, hri_4d_num / hri_4d_den, np.nan), 4)

    # Reconciled 3-Pillar Phase 3 scores
    out["hri_pillar_capacity"] = out["hri_dim_capacity_resilience"]
    out["hri_pillar_workforce"] = out["hri_dim_workforce_resilience"]
    out["hri_pillar_flow_utilisation"] = np.round(
        0.55 * out["hri_dim_service_recovery"] + 0.45 * out["hri_dim_resource_utilisation"],
        4,
    )

    valid_mask = (
        out["hri_pillar_capacity"].notna()
        & out["hri_pillar_workforce"].notna()
        & out["hri_pillar_flow_utilisation"].notna()
    )
    hri_3p_ces = np.full(len(out), np.nan, dtype=float)
    if valid_mask.any():
        pillar_mat = out.loc[
            valid_mask,
            ["hri_pillar_capacity", "hri_pillar_workforce", "hri_pillar_flow_utilisation"],
        ].to_numpy(dtype=float)
        w_vec = np.array(
            [
                p_weights["pillar_capacity"],
                p_weights["pillar_workforce"],
                p_weights["pillar_flow_utilisation"],
            ],
            dtype=float,
        )
        hri_3p_ces[valid_mask.to_numpy()] = ces_aggregate(pillar_mat, w_vec, rho=ces_rho)

    out["hri_3p_ces_score"] = np.round(hri_3p_ces, 4)
    out["hri_reconciliation_gap"] = np.round(out["hri_4d_score"] - out["hri_3p_ces_score"], 4)

    # Vulnerability index (0-1) derived from epidemiological burden + rurality
    epi_raw = (
        0.35 * out["cardiovascular_prevalence_pct"].rank(pct=True)
        + 0.35 * out["diabetes_prevalence_pct"].rank(pct=True)
        + 0.30 * out["respiratory_illness_pct"].rank(pct=True)
    )
    rural_bonus = np.where(out["area_type"].astype(str).str.lower() == "rural", 0.08, 0.0)
    out["vulnerability_index"] = np.round(np.clip(0.85 * epi_raw + rural_bonus, 0.05, 0.95), 4)
    out["hri_vulnerability_adjusted"] = np.round(
        out["hri_3p_ces_score"] * (1.0 - 0.15 * out["vulnerability_index"]),
        4,
    )

    out["hri_resilience_tier"] = pd.cut(
        out["hri_3p_ces_score"],
        bins=[-np.inf, 45.0, 58.0, 70.0, np.inf],
        labels=["Critical Vulnerability", "Strained", "Moderate Resilience", "High Resilience"],
    ).astype(str)
    out.loc[out["hri_3p_ces_score"].isna(), "hri_resilience_tier"] = "Insufficient Causal Data"

    return out
