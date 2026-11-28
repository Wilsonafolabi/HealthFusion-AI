from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Callable

import pandas as pd
from pydantic import BaseModel, Field

from src.config import SYNTHETIC_DATA_DISCLOSURE, get_settings
from src.ml.predict import load_ml_registry, predict_next_quarter_system
from src.optimisation.allocation import ALL_STRATEGIES, solve_allocation_strategy
from src.optimisation.scenarios import (
    STRESS_SCENARIOS,
    build_dataset_country_problem,
    build_dataset_system_subset_problem,
)
from src.optimisation.simulation import compare_strategies_under_scenario
from src.verification.decision_verification import verify_and_log_decision
from src.verification.evidence import build_decision_evidence_packet

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _load_tables_cache() -> dict[str, Any]:
    settings = get_settings()
    tdir = settings.outputs_tables_dir
    sdir = settings.outputs_dir / "simulations"
    return {
        "panel": pd.read_pickle(settings.data_processed_dir / "panel_quarterly.pkl"),
        "hri_systems": pd.read_csv(tdir / "hri_systems_2024q4.csv"),
        "hri_countries": pd.read_csv(tdir / "hri_countries_2024q4.csv"),
        "hri_regional": pd.read_csv(tdir / "hri_regional_summary_2024q4.csv"),
        "hri_sensitivity": pd.read_csv(tdir / "hri_sensitivity_analysis.csv"),
        "forecasts": pd.read_csv(tdir / "ml_forecasts_2025q1.csv"),
        "track1_phase": pd.read_csv(tdir / "track1_phase_summary.csv"),
        "track2_uk_peers": pd.read_csv(tdir / "track2_uk_vs_peers_annual.csv"),
        "track3_wf": pd.read_csv(tdir / "track3_workforce_by_year_income.csv"),
        "track4_eff": pd.read_csv(tdir / "track4_country_efficiency_2024.csv"),
        "track5_dis": pd.read_csv(tdir / "track5_who_region_disease_2024.csv"),
        "opt_comp": pd.read_csv(tdir / "opt_strategy_comparison_countries.csv"),
        "opt_mc": pd.read_csv(sdir / "opt_monte_carlo_multi_scenario.csv"),
    }


# --- Pydantic Typed Input Models for all 15 Required Tools ---

class HealthDataQueryInput(BaseModel):
    country_or_iso3: str | None = Field(default=None, description="Country name or 3-letter ISO3 code (e.g. 'GBR', 'United Kingdom').")
    year_quarter: str | None = Field(default="2024 Q4", description="Quarter label such as '2024 Q4' or '2020 Q2'.")
    limit: int = Field(default=10, ge=1, le=50)


class CapacityAnalysisInput(BaseModel):
    country_or_iso3: str | None = Field(default=None, description="Optional country filter.")
    top_n: int = Field(default=10, ge=1, le=32)


class PandemicRecoveryInput(BaseModel):
    country_or_iso3: str | None = Field(default=None, description="Optional country filter.")


class WorkforceAnalysisInput(BaseModel):
    country_or_iso3: str | None = Field(default=None, description="Optional country filter.")
    top_n: int = Field(default=10, ge=1, le=32)


class SpendingEfficiencyInput(BaseModel):
    country_or_iso3: str | None = Field(default=None, description="Optional country filter.")
    top_n: int = Field(default=10, ge=1, le=32)


class DiseaseTrendInput(BaseModel):
    who_region: str | None = Field(default=None, description="Optional WHO region filter (e.g. 'Europe', 'Americas').")


class ForecastHealthStrainInput(BaseModel):
    system_or_country: str | None = Field(default=None, description="System code (e.g. 'GBR-R01'), system ID, or ISO3 country code.")
    top_n: int = Field(default=10, ge=1, le=30)


class ForecastElectiveWaitsInput(BaseModel):
    system_or_country: str | None = Field(default=None, description="System code (e.g. 'GBR-R01') or ISO3 country code.")
    top_n: int = Field(default=10, ge=1, le=30)


class CalculateResilienceInput(BaseModel):
    target: str | None = Field(default=None, description="System code (e.g. 'GBR-R01'), ISO3 code, or None for top/bottom country rankings.")
    top_n: int = Field(default=10, ge=1, le=32)


class ExplainPredictionInput(BaseModel):
    system_identifier: str = Field(description="Health system code (e.g. 'GBR-R01') or integer system_id.")


class OptimiseAllocationInput(BaseModel):
    strategy: str = Field(default="atkinson_equity", description=f"One of {list(ALL_STRATEGIES)}.")
    total_budget: float = Field(default=320.0, gt=10.0, le=5000.0)
    country_iso3: str | None = Field(default=None, description="Optional ISO3 code to optimise across regional systems within one country.")
    scenario_id: str = Field(default="pandemic_surge", description=f"One of {list(STRESS_SCENARIOS.keys())}.")


class RunScenarioSimulationInput(BaseModel):
    scenario_id: str = Field(default="pandemic_surge", description=f"One of {list(STRESS_SCENARIOS.keys())}.")
    strategy: str = Field(default="stochastic_risk_robust", description=f"One of {list(ALL_STRATEGIES)}.")
    total_budget: float = Field(default=320.0, gt=10.0, le=5000.0)


class CompareStrategiesInput(BaseModel):
    scenario_id: str = Field(default="pandemic_surge", description=f"One of {list(STRESS_SCENARIOS.keys())}.")


class VerifyDecisionInput(BaseModel):
    target_id: str = Field(description="Country ISO3 (e.g. 'GBR') or health system code (e.g. 'GBR-R01').")
    decision_type: str = Field(default="resource_allocation")
    proposed_intervention: str = Field(description="Description of the proposed operational intervention.")
    decision_justification: str = Field(description="Evidence-based rationale for the intervention.")
    strategy: str = Field(default="atkinson_equity")
    total_budget: float = Field(default=320.0, gt=10.0, le=5000.0)
    scenario_id: str = Field(default="pandemic_surge")


class GenerateDecisionReportInput(BaseModel):
    target_id: str = Field(description="Country ISO3 (e.g. 'GBR') or health system code (e.g. 'GBR-R01').")
    strategy: str = Field(default="atkinson_equity")
    scenario_id: str = Field(default="pandemic_surge")


# --- 15 Deterministic Tool Implementations ---

def tool_health_data_query(params: HealthDataQueryInput) -> dict[str, Any]:
    df = _load_tables_cache()["panel"]
    sub = df.copy()
    if params.year_quarter:
        sub = sub.loc[sub["year_quarter"].str.upper() == params.year_quarter.strip().upper()]
    if params.country_or_iso3:
        q = params.country_or_iso3.strip().lower()
        sub = sub.loc[(sub["iso3"].str.lower() == q) | (sub["country_name"].str.lower() == q)]
    cols = [
        "system_code", "system_name", "country_name", "iso3", "year_quarter",
        "icu_occupancy_pct", "ed_4hr_pct", "elective_wait_weeks", "beds_per_1000", "burnout_index_causal",
    ]
    return {
        "evidence_type": "observed_synthetic_dataset",
        "row_count": int(len(sub)),
        "records": sub[cols].head(params.limit).round(3).to_dict(orient="records"),
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


def tool_capacity_analysis(params: CapacityAnalysisInput) -> dict[str, Any]:
    sys_df = _load_tables_cache()["hri_systems"].copy()
    if params.country_or_iso3:
        q = params.country_or_iso3.strip().lower()
        sys_df = sys_df.loc[(sys_df["iso3"].str.lower() == q) | (sys_df["country_name"].str.lower() == q)]
    highest_icu = sys_df.sort_values("icu_occupancy_pct", ascending=False).head(params.top_n)[
        ["system_code", "system_name", "country_name", "icu_occupancy_pct", "ed_4hr_pct", "elective_wait_weeks", "beds_per_1000"]
    ]
    return {
        "evidence_type": "observed_2024q4_capacity",
        "highest_icu_pressure_systems": highest_icu.round(3).to_dict(orient="records"),
        "mean_icu_occupancy_pct": round(float(sys_df["icu_occupancy_pct"].mean()), 3),
        "mean_ed_4hr_pct": round(float(sys_df["ed_4hr_pct"].mean()), 3),
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


def tool_pandemic_recovery_analysis(params: PandemicRecoveryInput) -> dict[str, Any]:
    cache = _load_tables_cache()
    phase_df = cache["track1_phase"]
    uk_peers = cache["track2_uk_peers"]
    result: dict[str, Any] = {
        "evidence_type": "historical_pandemic_phase_summary",
        "pandemic_phase_summary": phase_df.round(3).to_dict(orient="records"),
        "uk_vs_eu_oecd_annual_trajectory": uk_peers.round(3).to_dict(orient="records"),
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }
    if params.country_or_iso3:
        q = params.country_or_iso3.strip().lower()
        p = cache["panel"]
        sub = p.loc[(p["iso3"].str.lower() == q) | (p["country_name"].str.lower() == q)]
        by_phase = (
            sub.groupby("pandemic_phase", as_index=False)[["icu_occupancy_pct", "ed_4hr_pct", "elective_wait_weeks"]]
            .mean()
            .round(3)
        )
        result["country_phase_breakdown"] = by_phase.to_dict(orient="records")
    return result


def tool_workforce_analysis(params: WorkforceAnalysisInput) -> dict[str, Any]:
    cache = _load_tables_cache()
    sys_df = cache["hri_systems"].copy()
    if params.country_or_iso3:
        q = params.country_or_iso3.strip().lower()
        sys_df = sys_df.loc[(sys_df["iso3"].str.lower() == q) | (sys_df["country_name"].str.lower() == q)]
    top_burnout = sys_df.sort_values("burnout_index_causal", ascending=False).head(params.top_n)[
        ["system_code", "system_name", "country_name", "burnout_index_causal", "vacancy_rate_pct_causal", "doctors_per_1000_causal", "nurses_per_1000_causal"]
    ]
    return {
        "evidence_type": "observed_annual_q4_workforce_survey",
        "highest_burnout_systems_2024q4": top_burnout.round(3).to_dict(orient="records"),
        "annual_income_group_trends": cache["track3_wf"].round(3).to_dict(orient="records"),
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


def tool_spending_efficiency_analysis(params: SpendingEfficiencyInput) -> dict[str, Any]:
    eff_df = _load_tables_cache()["track4_eff"].copy()
    if params.country_or_iso3:
        q = params.country_or_iso3.strip().lower()
        eff_df = eff_df.loc[(eff_df["iso3"].str.lower() == q) | (eff_df["country_name"].str.lower() == q)]
    return {
        "evidence_type": "descriptive_spending_and_proxy_efficiency_2024",
        "methodological_note": "Correlations and ALOS/readmission proxies do not establish causal efficiency or measured environmental totals.",
        "country_efficiency_records": eff_df.head(params.top_n).round(3).to_dict(orient="records"),
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


def tool_disease_trend_analysis(params: DiseaseTrendInput) -> dict[str, Any]:
    dis_df = _load_tables_cache()["track5_dis"].copy()
    if params.who_region:
        dis_df = dis_df.loc[dis_df["who_region"].str.lower() == params.who_region.strip().lower()]
    return {
        "evidence_type": "observed_2024_disease_prevalence_and_incidence",
        "methodological_note": "Crude cancer incidence differences across income groups may reflect diagnostic ascertainment.",
        "who_region_disease_summary": dis_df.round(3).to_dict(orient="records"),
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


def tool_forecast_health_strain(params: ForecastHealthStrainInput) -> dict[str, Any]:
    fc = _load_tables_cache()["forecasts"].copy()
    reg = load_ml_registry()
    if params.system_or_country:
        q = params.system_or_country.strip().upper()
        sub = fc.loc[
            (fc["system_code"].str.upper() == q)
            | (fc["iso3"].str.upper() == q)
            | (fc["system_id"].astype(str) == q)
        ]
    else:
        sub = fc.sort_values("pred_icu_high_strain_prob", ascending=False)
    tier_col = next((c for c in sub.columns if "tier" in c.lower()), None)
    base_cols = [
        "system_code", "system_name", "country_name", "iso3",
        "current_icu_occupancy_pct", "pred_icu_occupancy_pct",
        "pred_icu_ci90_low", "pred_icu_ci90_high",
        "pred_icu_high_strain_prob",
    ]
    if tier_col:
        base_cols.append(tier_col)
    cols = [c for c in base_cols if c in sub.columns]
    return {
        "evidence_type": "trained_ml_forecast_2025q1",
        "model_a_metrics": reg["models"]["model_a_icu_occupancy"]["test_metrics"],
        "model_b_metrics": reg["models"]["model_b_icu_strain"]["test_metrics"],
        "forecasts": sub[cols].head(params.top_n).round(4).to_dict(orient="records"),
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


def tool_forecast_elective_waits(params: ForecastElectiveWaitsInput) -> dict[str, Any]:
    fc = _load_tables_cache()["forecasts"].copy()
    reg = load_ml_registry()
    if params.system_or_country:
        q = params.system_or_country.strip().upper()
        sub = fc.loc[(fc["system_code"].str.upper() == q) | (fc["iso3"].str.upper() == q)]
    else:
        sub = fc.sort_values("pred_elective_wait_weeks", ascending=False)
    cols = [
        "system_code", "system_name", "country_name", "iso3",
        "current_elective_wait_weeks", "pred_elective_wait_weeks",
        "pred_elective_ci90_low", "pred_elective_ci90_high",
    ]
    return {
        "evidence_type": "trained_ml_forecast_2025q1",
        "model_c_metrics": reg["models"]["model_c_elective_wait"]["test_metrics"],
        "forecasts": sub[cols].head(params.top_n).round(4).to_dict(orient="records"),
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


def tool_calculate_resilience(params: CalculateResilienceInput) -> dict[str, Any]:
    cache = _load_tables_cache()
    sys_df = cache["hri_systems"]
    cnt_df = cache["hri_countries"]
    if params.target:
        q = params.target.strip().upper()
        s_match = sys_df.loc[sys_df["system_code"].str.upper() == q]
        if not s_match.empty:
            return {
                "evidence_type": "derived_hri_2024q4",
                "scope": "health_system",
                "record": s_match.iloc[0].to_dict(),
                "note": "Proposed decision-support index (3P CES rho=-0.5 reconciled with 4D linear); not an official WHO ranking.",
            }
        c_match = cnt_df.loc[(cnt_df["iso3"].str.upper() == q) | (cnt_df["country_name"].str.upper() == q)]
        if not c_match.empty:
            return {
                "evidence_type": "derived_hri_2024q4",
                "scope": "country",
                "record": c_match.iloc[0].to_dict(),
                "systems_in_country": sys_df.loc[sys_df["iso3"] == c_match.iloc[0]["iso3"]][
                    ["system_code", "system_name", "hri_3p_ces_score", "hri_4d_score", "hri_resilience_tier"]
                ].to_dict(orient="records"),
            }
    return {
        "evidence_type": "derived_hri_2024q4",
        "top_countries": cnt_df.head(params.top_n).to_dict(orient="records"),
        "bottom_countries": cnt_df.tail(params.top_n).to_dict(orient="records"),
        "sensitivity_summary": cache["hri_sensitivity"].to_dict(orient="records"),
    }


def tool_explain_prediction(params: ExplainPredictionInput) -> dict[str, Any]:
    ident: int | str = int(params.system_identifier) if params.system_identifier.isdigit() else params.system_identifier
    fc = predict_next_quarter_system(ident, include_shap=True)
    return {
        "evidence_type": "shap_feature_attribution_non_causal",
        "methodological_note": "SHAP values quantify local model feature contributions, NOT causal treatment effects.",
        "system_code": fc["system_code"],
        "system_name": fc["system_name"],
        "model_a_icu_occupancy": fc["model_a_icu_occupancy"],
        "model_b_icu_strain": fc["model_b_icu_strain"],
        "model_c_elective_wait": fc["model_c_elective_wait"],
        "model_d_workforce_burnout": fc["model_d_workforce_burnout"],
        "local_shap_drivers": fc["local_shap_drivers"],
    }


def tool_optimise_resource_allocation(params: OptimiseAllocationInput) -> dict[str, Any]:
    if params.country_iso3:
        prob = build_dataset_system_subset_problem(
            country_iso3=params.country_iso3, total_budget=params.total_budget
        )
    else:
        prob = build_dataset_country_problem(total_budget=params.total_budget)
    res = solve_allocation_strategy(prob, strategy=params.strategy, scenario_id=params.scenario_id)
    top_alloc = res.unit_table.sort_values("alloc_total", ascending=False).head(10)
    return {
        "evidence_type": "hypothetical_scenario_optimisation",
        "assumption_disclosure": prob.assumption_disclosure,
        "summary_metrics": res.summary_metrics,
        "constraint_validation": res.validation.to_dict(),
        "top_allocated_units": top_alloc.to_dict(orient="records"),
    }


def tool_run_scenario_simulation(params: RunScenarioSimulationInput) -> dict[str, Any]:
    prob = build_dataset_country_problem(total_budget=params.total_budget)
    pack = compare_strategies_under_scenario(
        problem=prob,
        scenario_id=params.scenario_id,
        strategies=("baseline", params.strategy),
        train_seed=42,
        test_seed=1042,
        n_train_draws=45,
        n_test_draws=250,
    )
    return {
        "evidence_type": "out_of_sample_monte_carlo_simulation",
        "assumption_disclosure": prob.assumption_disclosure,
        "scenario_id": params.scenario_id,
        "comparison": pack["comparison_df"].to_dict(orient="records"),
    }


def tool_compare_allocation_strategies(params: CompareStrategiesInput) -> dict[str, Any]:
    mc = _load_tables_cache()["opt_mc"]
    sub = mc.loc[mc["scenario_id"] == params.scenario_id]
    if sub.empty:
        raise KeyError(f"Scenario '{params.scenario_id}' not found.")
    return {
        "evidence_type": "canonical_strategy_comparison",
        "scenario_id": params.scenario_id,
        "strategies": sub.to_dict(orient="records"),
    }


def tool_verify_decision(params: VerifyDecisionInput) -> dict[str, Any]:
    if len(params.target_id.strip()) == 3:
        prob = build_dataset_country_problem(total_budget=params.total_budget)
    else:
        iso3 = params.target_id.strip().split("-")[0]
        prob = build_dataset_system_subset_problem(country_iso3=iso3, total_budget=params.total_budget)
    alloc_res = solve_allocation_strategy(prob, strategy=params.strategy, scenario_id=params.scenario_id)
    packet = build_decision_evidence_packet(
        target_id=params.target_id,
        decision_type=params.decision_type,
        proposed_intervention=params.proposed_intervention,
        decision_justification=params.decision_justification,
        allocation_result=alloc_res,
        problem=prob,
        scenario_id=params.scenario_id,
    )
    record = verify_and_log_decision(packet)
    return record.model_dump(exclude={"evidence_packet"})


def tool_generate_decision_report(params: GenerateDecisionReportInput) -> dict[str, Any]:
    prob = build_dataset_country_problem(total_budget=320.0)
    alloc_res = solve_allocation_strategy(prob, strategy=params.strategy, scenario_id=params.scenario_id)
    packet = build_decision_evidence_packet(
        target_id=params.target_id,
        decision_type="executive_decision_brief",
        proposed_intervention=f"Apply {params.strategy} allocation under {params.scenario_id}",
        decision_justification="Grounded in 2024 Q4 HRI pillar deficits and 2025 Q1 ML strain forecasts.",
        allocation_result=alloc_res,
        problem=prob,
        scenario_id=params.scenario_id,
    )
    return packet.model_dump()


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    input_model: type[BaseModel]
    handler: Callable[[Any], dict[str, Any]]

    def to_openai_tool_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.input_model.model_json_schema(),
            },
        }


TOOL_REGISTRY: dict[str, RegisteredTool] = {
    "health_data_query": RegisteredTool(
        name="health_data_query",
        description="Query observed quarterly health-system performance indicators (ICU occupancy, ED 4-hour, elective waits, beds, causal burnout).",
        input_model=HealthDataQueryInput,
        handler=tool_health_data_query,
    ),
    "capacity_analysis": RegisteredTool(
        name="capacity_analysis",
        description="Analyse 2024 Q4 hospital bed capacity, ICU occupancy pressure, and ED turnaround performance across systems or countries.",
        input_model=CapacityAnalysisInput,
        handler=tool_capacity_analysis,
    ),
    "pandemic_recovery_analysis": RegisteredTool(
        name="pandemic_recovery_analysis",
        description="Compare pre-pandemic, acute pandemic, and post-pandemic recovery trajectories across phases and UK vs EU/OECD peers.",
        input_model=PandemicRecoveryInput,
        handler=tool_pandemic_recovery_analysis,
    ),
    "workforce_analysis": RegisteredTool(
        name="workforce_analysis",
        description="Inspect annual Q4 clinician density, vacancy rates, and burnout trends across health systems and income groups.",
        input_model=WorkforceAnalysisInput,
        handler=tool_workforce_analysis,
    ),
    "spending_efficiency_analysis": RegisteredTool(
        name="spending_efficiency_analysis",
        description="Retrieve 2024 per-capita healthcare spending and length-of-stay / readmission proxy efficiency comparisons.",
        input_model=SpendingEfficiencyInput,
        handler=tool_spending_efficiency_analysis,
    ),
    "disease_trend_analysis": RegisteredTool(
        name="disease_trend_analysis",
        description="Examine cardiovascular prevalence, diabetes prevalence, and cancer incidence across WHO regions.",
        input_model=DiseaseTrendInput,
        handler=tool_disease_trend_analysis,
    ),
    "forecast_health_strain": RegisteredTool(
        name="forecast_health_strain",
        description="Retrieve trained ML 2025 Q1 forecasts for ICU occupancy (Model A) and elevated ICU strain probability >=85% (Model B).",
        input_model=ForecastHealthStrainInput,
        handler=tool_forecast_health_strain,
    ),
    "forecast_elective_waits": RegisteredTool(
        name="forecast_elective_waits",
        description="Retrieve trained ML 2025 Q1 forecasts and 90% prediction intervals for elective waiting weeks (Model C).",
        input_model=ForecastElectiveWaitsInput,
        handler=tool_forecast_elective_waits,
    ),
    "calculate_resilience": RegisteredTool(
        name="calculate_resilience",
        description="Retrieve reconciled 3-Pillar CES and 4-Dimension Healthcare Resilience Index scores, rankings, and sensitivity results.",
        input_model=CalculateResilienceInput,
        handler=tool_calculate_resilience,
    ),
    "explain_prediction": RegisteredTool(
        name="explain_prediction",
        description="Retrieve local SHAP feature contributions explaining a specific health system's 2025 Q1 forecasts (non-causal).",
        input_model=ExplainPredictionInput,
        handler=tool_explain_prediction,
    ),
    "optimise_resource_allocation": RegisteredTool(
        name="optimise_resource_allocation",
        description="Run constrained resource allocation optimisation across capacity, workforce, and flow pillars under hypothetical budget assumptions.",
        input_model=OptimiseAllocationInput,
        handler=tool_optimise_resource_allocation,
    ),
    "run_scenario_simulation": RegisteredTool(
        name="run_scenario_simulation",
        description="Run out-of-sample Monte Carlo stress simulation comparing a strategy against zero-intervention baseline.",
        input_model=RunScenarioSimulationInput,
        handler=tool_run_scenario_simulation,
    ),
    "compare_allocation_strategies": RegisteredTool(
        name="compare_allocation_strategies",
        description="Compare all 8 resource allocation strategies (baseline, equal, population, vulnerability, utilitarian, atkinson_equity, maximin, stochastic_risk_robust).",
        input_model=CompareStrategiesInput,
        handler=tool_compare_allocation_strategies,
    ),
    "verify_decision": RegisteredTool(
        name="verify_decision",
        description="Assemble a DecisionEvidencePacket and submit it to TypeSafe JEV for independent verification and audit logging.",
        input_model=VerifyDecisionInput,
        handler=tool_verify_decision,
    ),
    "generate_decision_report": RegisteredTool(
        name="generate_decision_report",
        description="Generate a structured, evidence-grounded decision brief combining historical, ML, HRI, and allocation evidence.",
        input_model=GenerateDecisionReportInput,
        handler=tool_generate_decision_report,
    ),
}


def execute_registered_tool(tool_name: str, raw_arguments: dict[str, Any] | str) -> dict[str, Any]:
    """Validate typed inputs, execute the deterministic tool, and return JSON-serializable output."""
    if tool_name not in TOOL_REGISTRY:
        from src.ai.challenge_gap_tools import execute_challenge_gap_tool
        args_dict = json.loads(raw_arguments) if isinstance(raw_arguments, str) else dict(raw_arguments or {})
        cg_res = execute_challenge_gap_tool(tool_name, args_dict)
        if cg_res is not None:
            return json.loads(json.dumps(cg_res, default=str))
        return {"error": f"Unknown tool '{tool_name}'.", "available_tools": list(TOOL_REGISTRY.keys())}
    tool = TOOL_REGISTRY[tool_name]
    try:
        args_dict = json.loads(raw_arguments) if isinstance(raw_arguments, str) else dict(raw_arguments or {})
        validated = tool.input_model.model_validate(args_dict)
        result = tool.handler(validated)
        return json.loads(json.dumps(result, default=str))
    except Exception as exc:
        logger.exception("Tool execution error in '%s'", tool_name)
        return {"error": f"Tool '{tool_name}' failed: {exc}"}

