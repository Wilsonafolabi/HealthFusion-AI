from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from src.config import SYNTHETIC_DATA_DISCLOSURE, get_settings
from src.ml.predict import load_ml_registry, predict_next_quarter_system
from src.optimisation.allocation import AllocationResult
from src.optimisation.scenarios import HYPOTHETICAL_ASSUMPTION_DISCLOSURE, OptimisationProblemData
from src.resilience.hri import HRI_METHODOLOGY_DISCLOSURE


class DecisionEvidencePacket(BaseModel):
    decision_id: str = Field(default_factory=lambda: f"DEC-{uuid.uuid4().hex[:10].upper()}")
    created_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    target_scope: str  # "country" or "health_system"
    target_id: str
    target_name: str
    decision_type: str
    proposed_intervention: str
    strategy_used: str
    scenario_id: str
    historical_evidence: dict[str, Any]
    forecast_evidence: dict[str, Any]
    model_governance: dict[str, Any]
    resilience_evidence: dict[str, Any]
    optimisation_evidence: dict[str, Any]
    constraint_verification: dict[str, Any]
    budget_and_scenario_assumptions: dict[str, Any]
    decision_justification: str
    synthetic_data_disclosure: str = SYNTHETIC_DATA_DISCLOSURE
    methodology_disclosure: str = HRI_METHODOLOGY_DISCLOSURE
    assumption_disclosure: str = HYPOTHETICAL_ASSUMPTION_DISCLOSURE


def build_decision_evidence_packet(
    target_id: str,
    decision_type: str,
    proposed_intervention: str,
    decision_justification: str,
    allocation_result: AllocationResult | None = None,
    problem: OptimisationProblemData | None = None,
    scenario_id: str = "pandemic_surge",
) -> DecisionEvidencePacket:
    """
    Assemble a typed, grounded DecisionEvidencePacket from actual Stage 2-6
    datasets, trained ML models, HRI scores, and constraint-checked allocations.
    """
    settings = get_settings()
    registry = load_ml_registry(settings.models_dir)
    hri_sys = pd.read_csv(settings.outputs_tables_dir / "hri_systems_2024q4.csv")
    hri_cnt = pd.read_csv(settings.outputs_tables_dir / "hri_countries_2024q4.csv")

    clean_id = str(target_id).strip()
    sys_match = hri_sys.loc[
        (hri_sys["system_code"].str.upper() == clean_id.upper())
        | (hri_sys["system_id"].astype(str) == clean_id)
    ]

    if not sys_match.empty:
        row = sys_match.iloc[0]
        target_scope = "health_system"
        resolved_id = str(row["system_code"])
        target_name = str(row["system_name"])
        fc = predict_next_quarter_system(int(row["system_id"]), include_shap=True)

        historical_evidence = {
            "observation_quarter": str(row["year_quarter"]),
            "country_name": str(row["country_name"]),
            "iso3": str(row["iso3"]),
            "area_type": str(row["area_type"]),
            "population_thousands": float(row["population_thousands"]),
            "beds_per_1000": float(row["beds_per_1000"]),
            "icu_occupancy_pct": float(row["icu_occupancy_pct"]),
            "ed_4hr_pct": float(row["ed_4hr_pct"]),
            "elective_wait_weeks": float(row["elective_wait_weeks"]),
            "doctors_per_1000_causal": float(row["doctors_per_1000_causal"]),
            "nurses_per_1000_causal": float(row["nurses_per_1000_causal"]),
            "vacancy_rate_pct_causal": float(row["vacancy_rate_pct_causal"]),
            "burnout_index_causal": float(row["burnout_index_causal"]),
        }
        forecast_evidence = {
            "forecast_horizon": fc["forecast_horizon_quarterly"],
            "model_a_icu_occupancy": fc["model_a_icu_occupancy"],
            "model_b_icu_strain": fc["model_b_icu_strain"],
            "model_c_elective_wait": fc["model_c_elective_wait"],
            "model_d_workforce_burnout": fc["model_d_workforce_burnout"],
            "top_local_shap_drivers_model_b": fc.get("local_shap_drivers", {}).get("model_b_icu_strain", [])[:3],
        }
        resilience_evidence = {
            "system_rank_3p_of_212": int(row["system_rank_3p"]),
            "hri_3p_ces_score": float(row["hri_3p_ces_score"]),
            "hri_4d_score": float(row["hri_4d_score"]),
            "hri_vulnerability_adjusted": float(row["hri_vulnerability_adjusted"]),
            "pillar_capacity": float(row["hri_pillar_capacity"]),
            "pillar_workforce": float(row["hri_pillar_workforce"]),
            "pillar_flow_utilisation": float(row["hri_pillar_flow_utilisation"]),
            "resilience_tier": str(row["hri_resilience_tier"]),
        }
    else:
        cnt_match = hri_cnt.loc[
            (hri_cnt["iso3"].str.upper() == clean_id.upper())
            | (hri_cnt["country_name"].str.lower() == clean_id.lower())
        ]
        if cnt_match.empty:
            raise KeyError(f"Unknown health system or country identifier: '{target_id}'")
        crow = cnt_match.iloc[0]
        target_scope = "country"
        resolved_id = str(crow["iso3"])
        target_name = str(crow["country_name"])

        sub_sys = hri_sys.loc[hri_sys["iso3"] == resolved_id]
        fc_df = pd.read_csv(settings.outputs_tables_dir / "ml_forecasts_2025q1.csv")
        sub_fc = fc_df.loc[fc_df["iso3"] == resolved_id]

        historical_evidence = {
            "observation_quarter": "2024 Q4",
            "iso3": resolved_id,
            "who_region": str(crow["who_region"]),
            "income_group": str(crow["income_group"]),
            "n_systems": int(crow["n_systems"]),
            "total_population_thousands": float(crow["total_population_thousands"]),
            "mean_icu_occupancy_pct": round(float(sub_sys["icu_occupancy_pct"].mean()), 3),
            "mean_ed_4hr_pct": round(float(sub_sys["ed_4hr_pct"].mean()), 3),
            "mean_elective_wait_weeks": round(float(sub_sys["elective_wait_weeks"].mean()), 3),
            "mean_burnout_index_causal": round(float(sub_sys["burnout_index_causal"].mean()), 3),
        }
        forecast_evidence = {
            "forecast_horizon": "2025 Q1",
            "mean_pred_icu_occupancy_pct": round(float(sub_fc["pred_icu_occupancy_pct"].mean()), 3),
            "max_pred_icu_high_strain_prob": round(float(sub_fc["pred_icu_high_strain_prob"].max()), 4),
            "mean_pred_elective_wait_weeks": round(float(sub_fc["pred_elective_wait_weeks"].mean()), 3),
            "systems_elevated_or_high_risk": int(
                sub_fc[next((c for c in sub_fc.columns if "tier" in c.lower()), "pred_icu_high_strain_prob")]
                .astype(str).str.contains("Elevated|High", case=False, regex=True).sum()
            ) if any("tier" in c.lower() for c in sub_fc.columns) else int((sub_fc["pred_icu_high_strain_prob"] >= 0.35).sum()),
        }
        resilience_evidence = {
            "country_rank_3p_of_32": int(crow["country_rank_3p"]),
            "hri_3p_ces_score": float(crow["hri_3p_ces_score"]),
            "hri_4d_score": float(crow["hri_4d_score"]),
            "hri_vulnerability_adjusted": float(crow["hri_vulnerability_adjusted"]),
            "pillar_capacity": float(crow["hri_pillar_capacity"]),
            "pillar_workforce": float(crow["hri_pillar_workforce"]),
            "pillar_flow_utilisation": float(crow["hri_pillar_flow_utilisation"]),
        }

    model_governance = {
        model_key: {
            "selected_model": meta.get("selected_model"),
            "deployment_status": meta.get("deployment_status"),
            "test_metrics": meta.get("test_metrics"),
        }
        for model_key, meta in registry.get("models", {}).items()
    }

    if allocation_result is not None:
        unit_rows = allocation_result.unit_table.loc[
            allocation_result.unit_table["unit_code"].str.upper() == resolved_id.upper()
        ]
        unit_alloc = unit_rows.iloc[0].to_dict() if not unit_rows.empty else {}
        optimisation_evidence = {
            "strategy": allocation_result.strategy,
            "solver_status": allocation_result.solver_status,
            "solver_success": allocation_result.solver_success,
            "summary_metrics": allocation_result.summary_metrics,
            "unit_allocation": unit_alloc,
        }
        constraint_verification = allocation_result.validation.to_dict()
        budget_assumptions = {
            "total_budget_hypothetical": problem.total_budget if problem else allocation_result.validation.budget_limit,
            "min_allocation_per_unit": problem.min_allocation_per_unit if problem else None,
            "max_flow_pillar_budget_share": problem.max_flow_pillar_budget_share if problem else None,
            "scenario_id": scenario_id,
            "are_costs_and_effects_hypothetical": True,
        }
    else:
        optimisation_evidence = {"strategy": "none_submitted", "solver_success": None}
        constraint_verification = {"is_feasible": None, "note": "No quantitative allocation matrix attached."}
        budget_assumptions = {"scenario_id": scenario_id, "are_costs_and_effects_hypothetical": True}

    return DecisionEvidencePacket(
        target_scope=target_scope,
        target_id=resolved_id,
        target_name=target_name,
        decision_type=decision_type,
        proposed_intervention=proposed_intervention,
        strategy_used=allocation_result.strategy if allocation_result else "advisory_review",
        scenario_id=scenario_id,
        historical_evidence=historical_evidence,
        forecast_evidence=forecast_evidence,
        model_governance=model_governance,
        resilience_evidence=resilience_evidence,
        optimisation_evidence=optimisation_evidence,
        constraint_verification=constraint_verification,
        budget_and_scenario_assumptions=budget_assumptions,
        decision_justification=decision_justification,
    )

