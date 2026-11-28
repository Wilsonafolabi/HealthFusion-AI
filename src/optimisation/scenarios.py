from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import SYNTHETIC_DATA_DISCLOSURE, get_settings

HYPOTHETICAL_ASSUMPTION_DISCLOSURE = (
    "All budget envelopes, per-unit investment caps, pillar intervention effectiveness "
    "coefficients, and shock distributions are explicitly labelled hypothetical scenario "
    "assumptions for decision simulation — NOT observed costs, inventory, or proven clinical "
    "treatment effects from the dataset."
)

STRESS_SCENARIOS: dict[str, dict[str, Any]] = {
    "pandemic_surge": {
        "scenario_id": "pandemic_surge",
        "label": "Pandemic Surge (Acute Respiratory & ICU Wave)",
        "description": "Severe correlated demand spike hitting ICU/bed capacity and workforce burnout.",
        "pillar_shock_means": np.array([14.0, 11.0, 9.0], dtype=float),
        "pillar_shock_stds": np.array([4.5, 3.5, 3.0], dtype=float),
        "inter_unit_correlation": 0.55,
        "vulnerability_multiplier": 0.45,
        "surge_buffer_effectiveness": 0.35,
    },
    "supply_collapse": {
        "scenario_id": "supply_collapse",
        "label": "Medical Supply & Logistics Disruption (Scenario Assumption)",
        "description": "Hypothetical acute disruption to consumables, logistics, and elective throughput.",
        "pillar_shock_means": np.array([6.0, 5.0, 16.0], dtype=float),
        "pillar_shock_stds": np.array([2.5, 2.0, 5.0], dtype=float),
        "inter_unit_correlation": 0.40,
        "vulnerability_multiplier": 0.35,
        "surge_buffer_effectiveness": 0.30,
    },
    "climate_disaster": {
        "scenario_id": "climate_disaster",
        "label": "Extreme Climate / Infrastructure Disruption",
        "description": "Localised acute infrastructure and emergency access shock with moderate spatial correlation.",
        "pillar_shock_means": np.array([12.0, 6.0, 11.0], dtype=float),
        "pillar_shock_stds": np.array([5.5, 3.0, 4.5], dtype=float),
        "inter_unit_correlation": 0.25,
        "vulnerability_multiplier": 0.50,
        "surge_buffer_effectiveness": 0.25,
    },
    "compound_shock": {
        "scenario_id": "compound_shock",
        "label": "Compound Multi-Hazard Shock (Surge + Supply + Workforce)",
        "description": "Simultaneous high-correlation pressure across capacity, workforce, and operational flow.",
        "pillar_shock_means": np.array([15.0, 13.0, 14.0], dtype=float),
        "pillar_shock_stds": np.array([5.0, 4.0, 4.5], dtype=float),
        "inter_unit_correlation": 0.65,
        "vulnerability_multiplier": 0.55,
        "surge_buffer_effectiveness": 0.40,
    },
}

# Illustrative 6-region demonstration configuration (clearly separated from dataset records)
DEMONSTRATION_SIX_REGIONS: list[dict[str, Any]] = [
    {
        "unit_id": "DEMO-R1",
        "unit_code": "DEMO-R1",
        "unit_name": "Metro Core North (Illustrative)",
        "group_label": "Illustrative Demo",
        "population_thousands": 4200.0,
        "vulnerability_index": 0.38,
        "pillar_capacity": 62.0,
        "pillar_workforce": 58.0,
        "pillar_flow_utilisation": 60.0,
        "predicted_strain_prob": 0.22,
        "effectiveness_capacity": 0.52,
        "effectiveness_workforce": 0.50,
        "effectiveness_flow": 0.48,
        "max_cap_units": 30.0,
    },
    {
        "unit_id": "DEMO-R2",
        "unit_code": "DEMO-R2",
        "unit_name": "Industrial Belt East (Illustrative)",
        "group_label": "Illustrative Demo",
        "population_thousands": 3100.0,
        "vulnerability_index": 0.64,
        "pillar_capacity": 46.0,
        "pillar_workforce": 44.0,
        "pillar_flow_utilisation": 49.0,
        "predicted_strain_prob": 0.58,
        "effectiveness_capacity": 0.64,
        "effectiveness_workforce": 0.60,
        "effectiveness_flow": 0.56,
        "max_cap_units": 28.0,
    },
    {
        "unit_id": "DEMO-R3",
        "unit_code": "DEMO-R3",
        "unit_name": "Rural Highlands West (Illustrative)",
        "group_label": "Illustrative Demo",
        "population_thousands": 1450.0,
        "vulnerability_index": 0.78,
        "pillar_capacity": 38.0,
        "pillar_workforce": 35.0,
        "pillar_flow_utilisation": 42.0,
        "predicted_strain_prob": 0.71,
        "effectiveness_capacity": 0.70,
        "effectiveness_workforce": 0.68,
        "effectiveness_flow": 0.62,
        "max_cap_units": 25.0,
    },
    {
        "unit_id": "DEMO-R4",
        "unit_code": "DEMO-R4",
        "unit_name": "Coastal Port South (Illustrative)",
        "group_label": "Illustrative Demo",
        "population_thousands": 2750.0,
        "vulnerability_index": 0.52,
        "pillar_capacity": 54.0,
        "pillar_workforce": 51.0,
        "pillar_flow_utilisation": 47.0,
        "predicted_strain_prob": 0.41,
        "effectiveness_capacity": 0.58,
        "effectiveness_workforce": 0.55,
        "effectiveness_flow": 0.61,
        "max_cap_units": 28.0,
    },
    {
        "unit_id": "DEMO-R5",
        "unit_code": "DEMO-R5",
        "unit_name": "Suburban Ring Central (Illustrative)",
        "group_label": "Illustrative Demo",
        "population_thousands": 3600.0,
        "vulnerability_index": 0.44,
        "pillar_capacity": 66.0,
        "pillar_workforce": 61.0,
        "pillar_flow_utilisation": 63.0,
        "predicted_strain_prob": 0.19,
        "effectiveness_capacity": 0.48,
        "effectiveness_workforce": 0.47,
        "effectiveness_flow": 0.46,
        "max_cap_units": 30.0,
    },
    {
        "unit_id": "DEMO-R6",
        "unit_code": "DEMO-R6",
        "unit_name": "Border Frontier Basin (Illustrative)",
        "group_label": "Illustrative Demo",
        "population_thousands": 1150.0,
        "vulnerability_index": 0.82,
        "pillar_capacity": 34.0,
        "pillar_workforce": 32.0,
        "pillar_flow_utilisation": 37.0,
        "predicted_strain_prob": 0.79,
        "effectiveness_capacity": 0.72,
        "effectiveness_workforce": 0.70,
        "effectiveness_flow": 0.65,
        "max_cap_units": 25.0,
    },
]


@dataclass(frozen=True)
class OptimisationProblemData:
    config_type: str  # "dataset_countries" | "dataset_systems" | "demonstration_six_regions"
    units_df: pd.DataFrame
    total_budget: float
    diminishing_rate_beta: float
    min_allocation_per_unit: float
    max_flow_pillar_budget_share: float
    critical_failure_threshold: float
    ces_rho: float
    pillar_weights: np.ndarray
    assumption_disclosure: str = HYPOTHETICAL_ASSUMPTION_DISCLOSURE
    synthetic_data_disclosure: str = SYNTHETIC_DATA_DISCLOSURE


def build_demonstration_problem(
    total_budget: float = 100.0,
    min_allocation_per_unit: float = 2.0,
    max_flow_pillar_budget_share: float = 0.45,
) -> OptimisationProblemData:
    df = pd.DataFrame(DEMONSTRATION_SIX_REGIONS)
    return OptimisationProblemData(
        config_type="demonstration_six_regions",
        units_df=df,
        total_budget=float(total_budget),
        diminishing_rate_beta=0.085,
        min_allocation_per_unit=float(min_allocation_per_unit),
        max_flow_pillar_budget_share=float(max_flow_pillar_budget_share),
        critical_failure_threshold=45.0,
        ces_rho=-0.5,
        pillar_weights=np.array([0.35, 0.35, 0.30], dtype=float),
    )


def build_dataset_country_problem(
    total_budget: float = 320.0,
    min_allocation_per_unit: float = 1.5,
    max_flow_pillar_budget_share: float = 0.45,
    tables_dir: str | Path | None = None,
) -> OptimisationProblemData:
    """
    Build the canonical 32-country dataset-integrated optimisation problem from
    Stage 5 HRI country outputs and Stage 4 2025 Q1 ML risk forecasts.
    """
    settings = get_settings()
    base = Path(tables_dir) if tables_dir is not None else settings.outputs_tables_dir
    countries = pd.read_csv(base / "hri_countries_2024q4.csv")
    forecasts = pd.read_csv(base / "ml_forecasts_2025q1.csv")

    fc_country = (
        forecasts.groupby("iso3", as_index=False)
        .agg(
            predicted_strain_prob=("pred_icu_high_strain_prob", "mean"),
            pred_icu_occupancy_pct=("pred_icu_occupancy_pct", "mean"),
            pred_elective_wait_weeks=("pred_elective_wait_weeks", "mean"),
        )
    )
    merged = countries.merge(fc_country, on="iso3", how="left").sort_values("iso3").reset_index(drop=True)

    # Hypothetical scenario effectiveness & investment caps anchored transparently to headroom & vulnerability
    vuln = merged["vulnerability_index"].to_numpy(dtype=float)
    strain = merged["predicted_strain_prob"].fillna(0.05).to_numpy(dtype=float)

    df = pd.DataFrame(
        {
            "unit_id": merged["iso3"],
            "unit_code": merged["iso3"],
            "unit_name": merged["country_name"],
            "group_label": merged["who_region"],
            "income_group": merged["income_group"],
            "population_thousands": merged["total_population_thousands"].to_numpy(dtype=float),
            "vulnerability_index": vuln,
            "pillar_capacity": merged["hri_pillar_capacity"].to_numpy(dtype=float),
            "pillar_workforce": merged["hri_pillar_workforce"].to_numpy(dtype=float),
            "pillar_flow_utilisation": merged["hri_pillar_flow_utilisation"].to_numpy(dtype=float),
            "predicted_strain_prob": strain,
            # Hypothetical marginal responsiveness parameters (higher headroom -> stronger marginal gain)
            "effectiveness_capacity": np.round(0.45 + 0.25 * vuln, 4),
            "effectiveness_workforce": np.round(0.45 + 0.25 * vuln, 4),
            "effectiveness_flow": np.round(0.42 + 0.22 * vuln, 4),
            "max_cap_units": np.full(len(merged), 32.0, dtype=float),
        }
    )

    return OptimisationProblemData(
        config_type="dataset_countries",
        units_df=df,
        total_budget=float(total_budget),
        diminishing_rate_beta=0.075,
        min_allocation_per_unit=float(min_allocation_per_unit),
        max_flow_pillar_budget_share=float(max_flow_pillar_budget_share),
        critical_failure_threshold=45.0,
        ces_rho=-0.5,
        pillar_weights=np.array([0.35, 0.35, 0.30], dtype=float),
    )


def build_dataset_system_subset_problem(
    country_iso3: str | None = None,
    top_n_strained: int = 24,
    total_budget: float = 240.0,
    min_allocation_per_unit: float = 1.0,
    max_flow_pillar_budget_share: float = 0.45,
    tables_dir: str | Path | None = None,
) -> OptimisationProblemData:
    """
    Build a health-system-level optimisation problem (either all systems within a
    chosen country or the top-N most strained systems globally) for Workbench drilldowns.
    """
    settings = get_settings()
    base = Path(tables_dir) if tables_dir is not None else settings.outputs_tables_dir
    systems = pd.read_csv(base / "hri_systems_2024q4.csv")
    forecasts = pd.read_csv(base / "ml_forecasts_2025q1.csv")[
        ["system_id", "pred_icu_high_strain_prob", "pred_icu_occupancy_pct", "pred_elective_wait_weeks"]
    ]
    merged = systems.merge(forecasts, on="system_id", how="left")

    if country_iso3:
        sub = merged.loc[merged["iso3"].str.upper() == country_iso3.strip().upper()].copy()
        if sub.empty:
            raise KeyError(f"No health systems found for ISO3 '{country_iso3}'.")
    else:
        sub = merged.sort_values("hri_3p_ces_score", ascending=True).head(top_n_strained).copy()

    sub = sub.sort_values("system_id").reset_index(drop=True)
    vuln = sub["vulnerability_index"].to_numpy(dtype=float)

    df = pd.DataFrame(
        {
            "unit_id": sub["system_code"],
            "unit_code": sub["system_code"],
            "unit_name": sub["system_name"],
            "group_label": sub["country_name"],
            "income_group": sub["income_group"],
            "population_thousands": sub["population_thousands"].to_numpy(dtype=float),
            "vulnerability_index": vuln,
            "pillar_capacity": sub["hri_pillar_capacity"].to_numpy(dtype=float),
            "pillar_workforce": sub["hri_pillar_workforce"].to_numpy(dtype=float),
            "pillar_flow_utilisation": sub["hri_pillar_flow_utilisation"].to_numpy(dtype=float),
            "predicted_strain_prob": sub["pred_icu_high_strain_prob"].fillna(0.05).to_numpy(dtype=float),
            "effectiveness_capacity": np.round(0.45 + 0.25 * vuln, 4),
            "effectiveness_workforce": np.round(0.45 + 0.25 * vuln, 4),
            "effectiveness_flow": np.round(0.42 + 0.22 * vuln, 4),
            "max_cap_units": np.full(len(sub), max(25.0, total_budget / max(len(sub) * 0.4, 1.0)), dtype=float),
        }
    )

    return OptimisationProblemData(
        config_type="dataset_systems",
        units_df=df,
        total_budget=float(total_budget),
        diminishing_rate_beta=0.08,
        min_allocation_per_unit=float(min_allocation_per_unit),
        max_flow_pillar_budget_share=float(max_flow_pillar_budget_share),
        critical_failure_threshold=45.0,
        ces_rho=-0.5,
        pillar_weights=np.array([0.35, 0.35, 0.30], dtype=float),
    )
