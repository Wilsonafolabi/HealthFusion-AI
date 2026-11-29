from __future__ import annotations
from src.api.challenge_gap_routes import challenge_gap_router
from src.api.intelligence_hub import router as intelligence_router

import json
import math
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.ai.assistant import run_healthcare_assistant
from src.ai.tools import TOOL_REGISTRY
from src.config import SYNTHETIC_DATA_DISCLOSURE, ensure_project_dirs, get_settings
from src.ml.predict import load_ml_registry, predict_next_quarter_system
from src.optimisation.allocation import ALL_STRATEGIES, solve_allocation_strategy
from src.optimisation.scenarios import (
    HYPOTHETICAL_ASSUMPTION_DISCLOSURE,
    STRESS_SCENARIOS,
    build_dataset_country_problem,
    build_dataset_system_subset_problem,
)
from src.optimisation.simulation import compare_strategies_under_scenario
from src.resilience.hri import HRI_METHODOLOGY_DISCLOSURE
from src.verification.audit_store import get_linked_decision_bundle, record_audit_event
from src.verification.decision_verification import (
    load_decision_audit_history,
    verify_and_log_decision,
)
from src.verification.evidence import build_decision_evidence_packet

app = FastAPI(
    title="HealthResilience AI API",
    description="Predictive Healthcare Capacity, Workforce Resilience, Resource Optimisation & TypeSafe JEV Governance Platform (Team Fusion).",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _clean_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    clean = df.replace({np.nan: None, np.inf: None, -np.inf: None})
    records = clean.to_dict(orient="records")
    out: list[dict[str, Any]] = []
    for row in records:
        fixed: dict[str, Any] = {}
        for k, v in row.items():
            if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                fixed[k] = None
            else:
                fixed[k] = v
        out.append(fixed)
    return out


def _read_json(path: Path) -> Any:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _load_static_artefacts() -> dict[str, Any]:
    settings = ensure_project_dirs(get_settings())
    tdir = settings.outputs_tables_dir
    sdir = settings.outputs_dir / "simulations"
    return {
        "audit_report": _read_json(tdir / "dataset_audit_report.json"),
        "analytics_master": _read_json(tdir / "analytics_master_summary.json"),
        "track1_phase": pd.read_csv(tdir / "track1_phase_summary.csv"),
        "track1_phase_income": pd.read_csv(tdir / "track1_phase_income_summary.csv"),
        "track1_quarterly": pd.read_csv(tdir / "track1_quarterly_trajectory.csv"),
        "track1_area": pd.read_csv(tdir / "track1_area_disparity.csv"),
        "track1_tests": _read_json(tdir / "track1_statistical_tests.json"),
        "track2_uk_peers": pd.read_csv(tdir / "track2_uk_vs_peers_annual.csv"),
        "track2_uk_gaps": pd.read_csv(tdir / "track2_uk_2024_gap_tests.csv"),
        "track3_wf_year_income": pd.read_csv(tdir / "track3_workforce_by_year_income.csv"),
        "track3_corr": pd.read_csv(tdir / "track3_correlations.csv"),
        "track3_ols": _read_json(tdir / "track3_ols_summary.json"),
        "track4_eff_2024": pd.read_csv(tdir / "track4_country_efficiency_2024.csv"),
        "track4_model_comp": pd.read_csv(tdir / "track4_model_comparison_2024.csv"),
        "track4_pareto": pd.read_csv(tdir / "track4_pareto_waste_2024.csv"),
        "track4_tests": _read_json(tdir / "track4_statistical_tests.json"),
        "track5_who_2024": pd.read_csv(tdir / "track5_who_region_disease_2024.csv"),
        "track5_urban_rural": pd.read_csv(tdir / "track5_urban_rural_equity_2024.csv"),
        "track5_ineq": _read_json(tdir / "track5_inequality_metrics.json"),
        "ml_comparison": pd.read_csv(tdir / "ml_model_comparison.csv"),
        "ml_forecasts_2025q1": pd.read_csv(tdir / "ml_forecasts_2025q1.csv"),
        "ml_subgroup_errors": pd.read_csv(tdir / "ml_subgroup_errors.csv"),
        "shap_model_a": pd.read_csv(tdir / "ml_shap_importance_model_a_icu_occupancy.csv"),
        "shap_model_b": pd.read_csv(tdir / "ml_shap_importance_model_b_icu_strain.csv"),
        "shap_model_c": pd.read_csv(tdir / "ml_shap_importance_model_c_elective_wait.csv"),
        "shap_model_d": pd.read_csv(tdir / "ml_shap_importance_model_d_workforce_burnout.csv"),
        "hri_systems": pd.read_csv(tdir / "hri_systems_2024q4.csv"),
        "hri_countries": pd.read_csv(tdir / "hri_countries_2024q4.csv"),
        "hri_regional": pd.read_csv(tdir / "hri_regional_summary_2024q4.csv"),
        "hri_trajectory": pd.read_csv(tdir / "hri_longitudinal_trajectory.csv"),
        "hri_sensitivity": pd.read_csv(tdir / "hri_sensitivity_analysis.csv"),
        "hri_meta": _read_json(tdir / "hri_methodology_summary.json"),
        "opt_comp_default": pd.read_csv(tdir / "opt_strategy_comparison_countries.csv"),
        "opt_alloc_default": pd.read_csv(tdir / "opt_country_allocations_2025q1.csv"),
        "opt_mc_default": pd.read_csv(sdir / "opt_monte_carlo_multi_scenario.csv"),
        "opt_demo_default": pd.read_csv(sdir / "opt_demonstration_six_regions.csv"),
        "opt_sens_default": pd.read_csv(sdir / "opt_stress_sensitivity.csv"),
        "opt_meta": _read_json(sdir / "opt_validation_and_summary.json"),
    }


# --- Request Schemas ---

class WorkbenchOptimiseRequest(BaseModel):
    scope: str = Field(default="countries", description="'countries' (all 32 countries) or 'country_systems' (regional systems in country_iso3).")
    country_iso3: str | None = Field(default=None, description="Required when scope == 'country_systems', e.g. 'GBR'.")
    strategy: str = Field(default="atkinson_equity")
    scenario_id: str = Field(default="pandemic_surge")
    total_budget: float = Field(default=320.0, gt=10.0, le=5000.0)
    min_allocation_per_unit: float = Field(default=1.5, ge=0.0, le=50.0)


class WorkbenchVerifyRequest(BaseModel):
    target_id: str = Field(description="ISO3 country code (e.g. 'GBR') or health system code (e.g. 'GBR-R01').")
    decision_type: str = Field(default="resource_allocation")
    proposed_intervention: str = Field(min_length=5)
    decision_justification: str = Field(min_length=5)
    strategy: str = Field(default="atkinson_equity")
    scenario_id: str = Field(default="pandemic_surge")
    total_budget: float = Field(default=320.0, gt=10.0, le=5000.0)


class HumanDecisionRequest(BaseModel):
    decision_id: str
    administrator_name: str = Field(default="Healthcare Operations Director")
    human_status: str = Field(description="'APPROVED_BY_ADMINISTRATOR' or 'DEFERRED_BY_ADMINISTRATOR'")
    notes: str = Field(default="")


class AssistantChatRequest(BaseModel):
    query: str = Field(min_length=2)
    conversation_history: list[dict[str, Any]] = Field(default_factory=list)


# --- Health & Executive Overview ---

@app.get("/api/health")
def api_health() -> dict[str, Any]:
    settings = get_settings()
    return {
        "status": "ok",
        "project": "HealthResilience AI — Team Fusion",
        "groq_configured": settings.has_groq_key,
        "groq_model": settings.groq_model,
        "typesafe_jev_configured": settings.has_typesafe_key,
        "jev_model": settings.jev_model,
        "registered_tools_count": len(TOOL_REGISTRY),
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


@app.get("/api/overview")
def api_overview() -> dict[str, Any]:
    art = _load_static_artefacts()
    sys_df = art["hri_systems"]
    cnt_df = art["hri_countries"]
    fc_df = art["ml_forecasts_2025q1"]
    return {
        "kpis": {
            "countries_count": int(cnt_df["iso3"].nunique()),
            "systems_count": int(len(sys_df)),
            "quarterly_records": 5936,
            "annual_workforce_records": 1484,
            "coverage_span": "2018 Q1 – 2024 Q4 (Forecast: 2025 Q1)",
            "mean_icu_occupancy_2024q4": round(float(sys_df["icu_occupancy_pct"].mean()), 2),
            "mean_ed_4hr_2024q4": round(float(sys_df["ed_4hr_pct"].mean()), 2),
            "mean_elective_wait_2024q4": round(float(sys_df["elective_wait_weeks"].mean()), 2),
            "mean_burnout_2024q4": round(float(sys_df["burnout_index_causal"].mean()), 2),
            "mean_hri_3p_ces_2024q4": round(float(sys_df["hri_3p_ces_score"].mean()), 2),
            "systems_high_or_elevated_strain_2025q1": int((fc_df["pred_icu_high_strain_prob"] >= 0.35).sum()),
            "systems_critical_hri_tier": int((sys_df["hri_resilience_tier"] == "Critical Vulnerability").sum()),
        },
        "pandemic_phase_summary": _clean_records(art["track1_phase"]),
        "top_countries_hri": _clean_records(cnt_df.head(8)),
        "bottom_countries_hri": _clean_records(cnt_df.tail(8)),
        "analytics_master_summary": art["analytics_master"],
        "disclosures": {
            "synthetic_data": SYNTHETIC_DATA_DISCLOSURE,
            "hri_methodology": HRI_METHODOLOGY_DISCLOSURE,
            "optimisation_assumptions": HYPOTHETICAL_ASSUMPTION_DISCLOSURE,
        },
    }


# --- Pages 2–5: Descriptive Analytics Tracks ---

@app.get("/api/analytics/capacity")
def api_analytics_capacity(iso3: str | None = Query(default=None)) -> dict[str, Any]:
    art = _load_static_artefacts()
    sys_df = art["hri_systems"]
    if iso3:
        sys_df = sys_df.loc[sys_df["iso3"].str.upper() == iso3.strip().upper()]
    return {
        "phase_summary": _clean_records(art["track1_phase"]),
        "phase_income_summary": _clean_records(art["track1_phase_income"]),
        "quarterly_trajectory": _clean_records(art["track1_quarterly"]),
        "area_disparity": _clean_records(art["track1_area"]),
        "uk_vs_peers_annual": _clean_records(art["track2_uk_peers"]),
        "uk_2024_gap_tests": _clean_records(art["track2_uk_gaps"]),
        "statistical_tests": art["track1_tests"],
        "systems_2024q4": _clean_records(sys_df.sort_values("icu_occupancy_pct", ascending=False)),
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


@app.get("/api/analytics/workforce")
def api_analytics_workforce() -> dict[str, Any]:
    art = _load_static_artefacts()
    sys_df = art["hri_systems"].sort_values("burnout_index_causal", ascending=False)
    return {
        "workforce_by_year_income": _clean_records(art["track3_wf_year_income"]),
        "correlations": _clean_records(art["track3_corr"]),
        "ols_summary": art["track3_ols"],
        "systems_workforce_2024q4": _clean_records(sys_df),
        "methodological_note": "Workforce surveys are annual (Q4-aligned, n=1,484). Correlations and OLS slopes do not establish causation.",
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


@app.get("/api/analytics/spending")
def api_analytics_spending() -> dict[str, Any]:
    art = _load_static_artefacts()
    return {
        "country_efficiency_2024": _clean_records(art["track4_eff_2024"]),
        "model_comparison_2024": _clean_records(art["track4_model_comp"]),
        "pareto_waste_2024": _clean_records(art["track4_pareto"]),
        "statistical_tests": art["track4_tests"],
        "methodological_note": "Avoidable bed-days and environmental intensity proxies are modelled from ALOS and 30-day readmission benchmarks; direct electricity, water, carbon, and supply records are not in the dataset.",
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


@app.get("/api/analytics/disease")
def api_analytics_disease() -> dict[str, Any]:
    art = _load_static_artefacts()
    return {
        "who_region_disease_2024": _clean_records(art["track5_who_2024"]),
        "urban_rural_equity_2024": _clean_records(art["track5_urban_rural"]),
        "inequality_metrics": art["track5_ineq"],
        "methodological_note": "Higher recorded cancer incidence in high-income groups may reflect diagnostic screening and ascertainment rather than true underlying incidence.",
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


# --- Page 6: Predictive Intelligence & SHAP ---

@app.get("/api/ml/overview")
def api_ml_overview() -> dict[str, Any]:
    art = _load_static_artefacts()
    registry = load_ml_registry()
    return {
        "registry": registry,
        "model_comparison": _clean_records(art["ml_comparison"]),
        "subgroup_errors": _clean_records(art["ml_subgroup_errors"]),
        "forecasts_2025q1": _clean_records(art["ml_forecasts_2025q1"].sort_values("pred_icu_high_strain_prob", ascending=False)),
        "global_shap": {
            "model_a_icu_occupancy": _clean_records(art["shap_model_a"].head(12)),
            "model_b_icu_strain": _clean_records(art["shap_model_b"].head(12)),
            "model_c_elective_wait": _clean_records(art["shap_model_c"].head(12)),
            "model_d_workforce_burnout": _clean_records(art["shap_model_d"].head(12)),
        },
        "methodological_note": "SHAP values quantify local feature contributions to model predictions and must not be interpreted as causal effects. Model D (annual burnout) is retained as advisory-only.",
        "disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


@app.get("/api/ml/system/{system_identifier}")
def api_ml_system_detail(system_identifier: str) -> dict[str, Any]:
    ident: int | str = int(system_identifier) if system_identifier.isdigit() else system_identifier
    try:
        return predict_next_quarter_system(ident, include_shap=True)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# --- Page 7: Healthcare Resilience Index ---

@app.get("/api/resilience")
def api_resilience() -> dict[str, Any]:
    art = _load_static_artefacts()
    return {
        "methodology_summary": art["hri_meta"],
        "countries_2024q4": _clean_records(art["hri_countries"]),
        "systems_2024q4": _clean_records(art["hri_systems"]),
        "regional_summary_2024q4": _clean_records(art["hri_regional"]),
        "longitudinal_trajectory": _clean_records(art["hri_trajectory"]),
        "sensitivity_analysis": _clean_records(art["hri_sensitivity"]),
        "disclosure": f"{HRI_METHODOLOGY_DISCLOSURE} {SYNTHETIC_DATA_DISCLOSURE}",
    }


# --- Page 8: Healthcare Decision Workbench & TypeSafe JEV ---

@app.get("/api/workbench/defaults")
def api_workbench_defaults() -> dict[str, Any]:
    art = _load_static_artefacts()
    scenarios = [
        {
            "scenario_id": k,
            "label": v["label"],
            "description": v["description"],
            "inter_unit_correlation": v["inter_unit_correlation"],
        }
        for k, v in STRESS_SCENARIOS.items()
    ]
    return {
        "strategies": list(ALL_STRATEGIES),
        "scenarios": scenarios,
        "default_comparison": _clean_records(art["opt_comp_default"]),
        "default_allocations": _clean_records(art["opt_alloc_default"]),
        "multi_scenario_monte_carlo": _clean_records(art["opt_mc_default"]),
        "demonstration_six_regions": _clean_records(art["opt_demo_default"]),
        "stress_sensitivity": _clean_records(art["opt_sens_default"]),
        "audit_history": load_decision_audit_history(limit=30),
        "assumption_disclosure": HYPOTHETICAL_ASSUMPTION_DISCLOSURE,
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


@app.post("/api/workbench/optimise")
def api_workbench_optimise(req: WorkbenchOptimiseRequest) -> dict[str, Any]:
    if req.strategy not in ALL_STRATEGIES:
        raise HTTPException(status_code=400, detail=f"Invalid strategy '{req.strategy}'.")
    if req.scenario_id not in STRESS_SCENARIOS:
        raise HTTPException(status_code=400, detail=f"Invalid scenario_id '{req.scenario_id}'.")

    try:
        if req.scope == "country_systems":
            if not req.country_iso3:
                raise HTTPException(status_code=400, detail="country_iso3 is required when scope='country_systems'.")
            problem = build_dataset_system_subset_problem(
                country_iso3=req.country_iso3,
                total_budget=req.total_budget,
                min_allocation_per_unit=req.min_allocation_per_unit,
            )
        else:
            problem = build_dataset_country_problem(
                total_budget=req.total_budget,
                min_allocation_per_unit=req.min_allocation_per_unit,
            )

        selected_res = solve_allocation_strategy(
            problem=problem,
            strategy=req.strategy,
            scenario_id=req.scenario_id,
            train_seed=42,
            n_train_draws=45,
        )

        # Compare key reference strategies under identical held-out shock draws
        comp_strats = tuple(
            dict.fromkeys(["baseline", "equal_allocation", "utilitarian", "atkinson_equity", "maximin", req.strategy])
        )
        comp_pack = compare_strategies_under_scenario(
            problem=problem,
            scenario_id=req.scenario_id,
            strategies=comp_strats,
            train_seed=42,
            test_seed=1042,
            n_train_draws=45,
            n_test_draws=250,
        )

        return {
            "scope": req.scope,
            "country_iso3": req.country_iso3,
            "scenario_id": req.scenario_id,
            "selected_strategy": req.strategy,
            "summary_metrics": selected_res.summary_metrics,
            "constraint_validation": selected_res.validation.to_dict(),
            "unit_allocations": _clean_records(selected_res.unit_table.sort_values("alloc_total", ascending=False)),
            "strategy_comparison": _clean_records(comp_pack["comparison_df"]),
            "assumption_disclosure": HYPOTHETICAL_ASSUMPTION_DISCLOSURE,
            "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
        }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/workbench/verify")
def api_workbench_verify(req: WorkbenchVerifyRequest) -> dict[str, Any]:
    if req.strategy not in ALL_STRATEGIES:
        raise HTTPException(status_code=400, detail=f"Invalid strategy '{req.strategy}'.")
    if req.scenario_id not in STRESS_SCENARIOS:
        raise HTTPException(status_code=400, detail=f"Invalid scenario_id '{req.scenario_id}'.")

    try:
        clean_target = req.target_id.strip()
        if len(clean_target) == 3:
            problem = build_dataset_country_problem(total_budget=req.total_budget)
        else:
            iso3 = clean_target.split("-")[0]
            problem = build_dataset_system_subset_problem(country_iso3=iso3, total_budget=req.total_budget)

        alloc_res = solve_allocation_strategy(
            problem=problem,
            strategy=req.strategy,
            scenario_id=req.scenario_id,
            train_seed=42,
            n_train_draws=45,
        )
        packet = build_decision_evidence_packet(
            target_id=clean_target,
            decision_type=req.decision_type,
            proposed_intervention=req.proposed_intervention,
            decision_justification=req.decision_justification,
            allocation_result=alloc_res,
            problem=problem,
            scenario_id=req.scenario_id,
        )
        record = verify_and_log_decision(packet)
        return record.model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/workbench/human-decision")
def api_workbench_human_decision(req: HumanDecisionRequest) -> dict[str, Any]:
    if req.human_status not in {"APPROVED_BY_ADMINISTRATOR", "DEFERRED_BY_ADMINISTRATOR"}:
        raise HTTPException(status_code=400, detail="human_status must be APPROVED_BY_ADMINISTRATOR or DEFERRED_BY_ADMINISTRATOR.")
    settings = ensure_project_dirs(get_settings())
    human_log = settings.outputs_reports_dir / "human_decisions_log.jsonl"
    entry = {
        "decision_id": req.decision_id,
        "reviewed_at_utc": datetime.now(timezone.utc).isoformat(),
        "administrator_name": req.administrator_name,
        "human_status": req.human_status,
        "notes": req.notes,
    }
    with human_log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    stored = record_audit_event(
        decision_id=f"HUM-{req.decision_id}",
        linked_decision_id=req.decision_id,
        record_type="human_decision",
        responsible_actor=req.administrator_name,
        verification_status=req.human_status,
        is_verified=(req.human_status == "APPROVED_BY_ADMINISTRATOR"),
        jev_service_available=False,
        recorded_at_utc=entry["reviewed_at_utc"],
        input_references={"linked_decision_id": req.decision_id, "notes": req.notes},
        output_summary={"human_status": req.human_status, "administrator": req.administrator_name},
        full_record=entry,
    )
    entry["evidence_sha256"] = stored["evidence_sha256"]
    return entry


@app.get("/api/workbench/audit-history")
def api_workbench_audit_history() -> dict[str, Any]:
    settings = get_settings()
    jev_records = load_decision_audit_history(limit=50)
    human_log = settings.outputs_reports_dir / "human_decisions_log.jsonl"
    human_map: dict[str, dict[str, Any]] = {}
    if human_log.exists():
        for ln in human_log.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                item = json.loads(ln)
                human_map[item["decision_id"]] = item
    for rec in jev_records:
        if rec["decision_id"] in human_map:
            rec["human_approval_status"] = human_map[rec["decision_id"]]["human_status"]
            rec["human_review_details"] = human_map[rec["decision_id"]]
    return {"records": jev_records}


# --- Page 9: AI Healthcare Assistant (Groq + 15 Tools) ---

@app.post("/api/assistant/chat")
def api_assistant_chat(req: AssistantChatRequest) -> dict[str, Any]:
    resp = run_healthcare_assistant(
        user_query=req.query,
        conversation_history=req.conversation_history,
    )
    return resp.model_dump()



@app.get("/api/reporting/board-report")
def api_reporting_board_report() -> dict[str, Any]:
    from src.reporting.board_report import generate_board_executive_report
    return generate_board_executive_report(save_outputs=True)


app.include_router(challenge_gap_router)
app.include_router(intelligence_router)

# --- Serve Built React Frontend if Present ---

_FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=_FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        candidate = _FRONTEND_DIST / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_FRONTEND_DIST / "index.html")
