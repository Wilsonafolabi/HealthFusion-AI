from __future__ import annotations
from src.ml.drift import evaluate_model_drift
from src.verification.audit_store import get_linked_decision_bundle, query_audit_events, record_audit_event
from src.verification.decision_verification import verify_and_log_decision
from src.verification.evidence import build_decision_evidence_packet

import csv
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parents[2]
OUTPUTS_DIR = BASE_DIR / "outputs"
MODELS_DIR = BASE_DIR / "models"

router = APIRouter(prefix="/api/intelligence", tags=["Early Warning & Prescriptive Intelligence"])

_DISPATCH_LOG: List[Dict[str, Any]] = []
_ACKNOWLEDGED_IDS: set[str] = set()


def _read_csv(path: Path) -> List[Dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default if default is not None else {}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "":
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# 1. EARLY-WARNING ALERT DETECTION, HOSPITAL RISK TRACKING & NOTIFICATIONS
# ---------------------------------------------------------------------------
@router.get("/alerts")
def get_early_warning_alerts(country_iso3: Optional[str] = None) -> Dict[str, Any]:
    """Synthesizes multi-signal early warnings across 2025 Q1 forecasts, HRI, and supply."""
    forecasts = _read_csv(OUTPUTS_DIR / "tables" / "ml_forecasts_2025q1.csv")
    hri_systems = _read_csv(OUTPUTS_DIR / "tables" / "hri_systems_2024q4.csv")
    supply_latest = _read_json(OUTPUTS_DIR / "supply" / "supply_analysis_latest.json", {})

    hri_map = {row.get("system_code", ""): row for row in hri_systems}
    alerts: List[Dict[str, Any]] = []
    hospital_risk_tracker: List[Dict[str, Any]] = []

    for row in forecasts:
        sys_code = row.get("system_code", "")
        iso3 = row.get("iso3", "")
        if country_iso3 and iso3.upper() != country_iso3.upper():
            continue

        country_name = row.get("country_name", iso3)
        system_name = row.get("system_name", sys_code)
        icu_2024q4 = _safe_float(row.get("current_icu_occupancy_pct", 72.0))
        icu_pred = _safe_float(row.get("pred_icu_occupancy_pct", icu_2024q4))
        strain_prob = _safe_float(row.get("pred_icu_high_strain_prob", 0.0))
        wait_pred = _safe_float(row.get("pred_elective_wait_weeks", 11.0))
        burnout_pred = _safe_float(row.get("pred_burnout_index_2025", 65.0))

        hri_row = hri_map.get(sys_code, {})
        hri_score = _safe_float(hri_row.get("hri_3p_ces_score", 50.0))
        ed_4hr = _safe_float(hri_row.get("ed_4hr_pct", 75.0))
        hri_tier = hri_row.get("hri_resilience_tier", "Moderate Resilience")

        risk_score = round(
            min(
                100.0,
                0.40 * icu_pred
                + 0.25 * (strain_prob * 100.0)
                + 0.20 * min(100.0, wait_pred * 4.5)
                + 0.15 * max(0.0, 100.0 - hri_score),
            ),
            1,
        )

        if icu_pred >= 83.0 or strain_prob >= 0.32 or risk_score >= 75.5:
            tier = "Critical"
        elif icu_pred >= 78.5 or strain_prob >= 0.18 or wait_pred >= 14.5 or risk_score >= 66.0:
            tier = "Warning"
        else:
            tier = "Watch"

        hospital_risk_tracker.append({
            "system_code": sys_code,
            "system_name": system_name,
            "country_iso3": iso3,
            "country_name": country_name,
            "icu_2024q4_pct": round(icu_2024q4, 2),
            "icu_forecast_2025q1_pct": round(icu_pred, 2),
            "icu_delta_pp": round(icu_pred - icu_2024q4, 2),
            "strain_review_signal_pct": round(strain_prob * 100.0, 1),
            "elective_wait_2025q1_wks": round(wait_pred, 2),
            "burnout_advisory_2025": round(burnout_pred, 1),
            "ed_4hr_pct": round(ed_4hr, 1),
            "hri_ces_score": round(hri_score, 2),
            "hri_tier": hri_tier,
            "composite_risk_score": risk_score,
            "risk_tier": tier,
        })

        if tier in ("Critical", "Warning"):
            alert_id = f"ALT-CAP-{sys_code}"
            alerts.append({
                "alert_id": alert_id,
                "category": "Capacity & ICU Surge",
                "severity": tier,
                "system_code": sys_code,
                "country_name": country_name,
                "title": f"{sys_code} ({country_name}): Projected 2025 Q1 ICU Occupancy at {icu_pred:.1f}%",
                "detail": (
                    f"Forecasted ICU pressure {icu_pred:.1f}% ({icu_pred - icu_2024q4:+.1f} pp vs 2024 Q4); "
                    f"Model B strain review signal {strain_prob * 100:.1f}% (review signal only, low test base rate); "
                    f"elective wait {wait_pred:.1f} wks."
                ),
                "recommended_action": "Activate surge bed protocol & evaluate constrained allocation in Decision Workbench.",
                "provenance": "Trained ML Forecast (2025 Q1) + Synthetic Baseline",
                "acknowledged": alert_id in _ACKNOWLEDGED_IDS,
                "timestamp": "2025 Q1 Horizon",
            })

    # Add Supply-Shortage Early Warnings from operational supply diagnostics
    supply_rows = supply_latest.get("preview_rows", []) or supply_latest.get("reorder_items", [])
    for item in supply_rows:
        cov = _safe_float(item.get("stock_coverage_days", 99))
        if item.get("reorder_alert") or item.get("is_stockout") or cov < 12.0:
            sys_code = item.get("system_code", "GBR-R01")
            item_code = item.get("item_code", "SKU")
            alert_id = f"ALT-SUP-{sys_code}-{item_code}"
            alerts.append({
                "alert_id": alert_id,
                "category": "Essential Medical Supply",
                "severity": "Critical" if (item.get("is_stockout") or cov <= 7.0) else "Warning",
                "system_code": sys_code,
                "country_name": "Operational Facility Upload",
                "title": f"{item.get('item_name', item_code)} ({sys_code}): {cov:.1f} Days Stock Cover Remaining",
                "detail": (
                    f"Closing stock {item.get('closing_stock', 0)} units (reorder threshold breached). "
                    f"Projected stockout risk within replenishment lead window."
                ),
                "recommended_action": "Issue expedited replenishment PO or trigger regional hub stock transfer.",
                "provenance": "User-Supplied / Sample Operational Telemetry",
                "acknowledged": alert_id in _ACKNOWLEDGED_IDS,
                "timestamp": item.get("reporting_date", "Latest Cycle"),
            })

    alerts.sort(key=lambda a: (0 if a["severity"] == "Critical" else 1, a["system_code"]))
    hospital_risk_tracker.sort(key=lambda h: h["composite_risk_score"], reverse=True)
    active_alerts = [a for a in alerts if a["alert_id"] not in _ACKNOWLEDGED_IDS]

    return {
        "summary": {
            "total_alerts": len(active_alerts),
            "critical_count": sum(1 for a in active_alerts if a["severity"] == "Critical"),
            "warning_count": sum(1 for a in active_alerts if a["severity"] == "Warning"),
            "dispatched_count": len(_ACKNOWLEDGED_IDS),
            "systems_monitored": len(hospital_risk_tracker),
            "critical_systems": sum(1 for h in hospital_risk_tracker if h["risk_tier"] == "Critical"),
            "warning_systems": sum(1 for h in hospital_risk_tracker if h["risk_tier"] == "Warning"),
        },
        "alerts": active_alerts,
        "hospital_risk_tracker": hospital_risk_tracker,
        "recent_notifications": _DISPATCH_LOG[-12:][::-1],
        "disclosure": "Simulated early-warning alerts & dispatches grounded in synthetic case-study panel and sample operational schemas.",
    }


class NotifyRequest(BaseModel):
    channel: str = Field(default="Clinical Ops Pager + Email")
    recipient: str = Field(default="Regional Surge Duty Officer")


@router.post("/alerts/{alert_id}/notify")
def dispatch_mock_notification(alert_id: str, req: NotifyRequest) -> Dict[str, Any]:
    """Simulates automated multi-channel alert dispatch and records an auditable notification log."""
    digest = hashlib.sha1(f"{alert_id}{datetime.now(timezone.utc).isoformat()}".encode("utf-8")).hexdigest()[:8].upper()
    event = {
        "dispatch_id": f"NTF-{digest}",
        "alert_id": alert_id,
        "channel": req.channel,
        "recipient": req.recipient,
        "status": "DISPATCHED (SIMULATED)",
        "sent_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }
    _DISPATCH_LOG.append(event)
    _ACKNOWLEDGED_IDS.add(alert_id)
    return {"status": "ok", "notification": event}


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: str) -> Dict[str, Any]:
    _ACKNOWLEDGED_IDS.add(alert_id)
    return {"status": "acknowledged", "alert_id": alert_id}


# ---------------------------------------------------------------------------
# 2. SUPPLY-SHORTAGE PREDICTION + PROCUREMENT & WASTE RECOMMENDATIONS
# ---------------------------------------------------------------------------
@router.get("/prescriptive-ops")
def get_prescriptive_operations(surge_demand_multiplier: float = 1.15) -> Dict[str, Any]:
    """Predicts supply depletion runout and generates automated procurement & waste actions."""
    supply = _read_json(OUTPUTS_DIR / "supply" / "supply_analysis_latest.json", {})
    procurement = _read_json(OUTPUTS_DIR / "procurement" / "procurement_analysis_latest.json", {})
    waste = _read_json(OUTPUTS_DIR / "waste" / "waste_analysis_latest.json", {})

    shortage_predictions: List[Dict[str, Any]] = []
    procurement_recs: List[Dict[str, Any]] = []
    waste_recs: List[Dict[str, Any]] = []

    supply_rows = supply.get("preview_rows", []) or supply.get("reorder_items", [])
    for item in supply_rows:
        closing = _safe_float(item.get("closing_stock", 0))
        baseline_days = max(0.5, _safe_float(item.get("stock_coverage_days", 12.0)))
        daily_use = max(0.1, closing / baseline_days)
        lead_days = _safe_float(item.get("supplier_lead_time_days", 10.0))
        surge_days = closing / (daily_use * surge_demand_multiplier)
        target_buffer_units = (lead_days + 14.0) * (daily_use * surge_demand_multiplier)
        shortfall_units = max(0.0, target_buffer_units - closing)

        shortage_predictions.append({
            "system_code": item.get("system_code", "GBR-R01"),
            "item_code": item.get("item_code", "ITEM"),
            "item_name": item.get("item_name", "Medical Supply"),
            "category": item.get("item_category", "Essential Supplies"),
            "closing_stock": round(closing, 1),
            "baseline_runway_days": round(baseline_days, 1),
            "surge_runway_days": round(surge_days, 1),
            "assumed_lead_time_days": round(lead_days, 0),
            "stockout_before_delivery": surge_days < lead_days,
            "recommended_reorder_qty": round(shortfall_units),
        })

        if shortfall_units > 0:
            procurement_recs.append({
                "priority": "High" if surge_days < lead_days else "Medium",
                "system_code": item.get("system_code", "GBR-R01"),
                "item_name": item.get("item_name", "Medical Supply"),
                "action": f"Stage expedited PO for {round(shortfall_units):,} units to cover {lead_days:.0f}d lead time + 14d surge buffer.",
                "rationale": f"Under {surge_demand_multiplier:.2f}x demand stress, runway drops from {baseline_days:.1f}d to {surge_days:.1f}d.",
            })

        if baseline_days > 22.0:
            excess_units = max(10, round(closing - (18.0 * daily_use)))
            waste_recs.append({
                "priority": "Medium",
                "system_code": item.get("system_code", "GBR-R01"),
                "item_name": item.get("item_name", "Medical Supply"),
                "action": f"Transfer {excess_units:,} slower-moving units via FEFO protocol to higher-burn regional wards.",
                "rationale": f"Baseline stock cover ({baseline_days:.1f}d) exceeds 18-day rotation benchmark, creating expiry exposure.",
            })

    proc_summary = procurement.get("summary", {})
    hhi = _safe_float(proc_summary.get("supplier_concentration_hhi", 3699.28))
    if hhi > 2500:
        procurement_recs.append({
            "priority": "High",
            "system_code": "NETWORK-WIDE",
            "item_name": "Multi-Category Vendor Portfolio",
            "action": f"Reallocate 25% of order volume to secondary qualified vendors to reduce HHI ({hhi:,.0f}) below 2,500.",
            "rationale": f"On-time delivery is {_safe_float(proc_summary.get('on_time_delivery_rate_pct', 50.0)):.1f}% with {int(_safe_float(proc_summary.get('total_unfulfilled_quantity', 170)))} unfulfilled units.",
        })

    waste_summary = waste.get("summary", {})
    waste_units = _safe_float(waste_summary.get("total_waste_quantity", 285.0))
    waste_usd = _safe_float(waste_summary.get("total_financial_waste_usd", 6818.6))
    if waste_units > 0:
        waste_recs.append({
            "priority": "High",
            "system_code": "NETWORK-WIDE",
            "item_name": "Expired & Damaged Clinical Stock",
            "action": "Enforce 60-day FEFO shelf-life alerts and cold-chain intake checks (hypothetical 20-30% avoidable waste reduction target).",
            "rationale": f"Observed {waste_units:,.0f} wasted units (${waste_usd:,.2f} financial loss; {_safe_float(waste_summary.get('overall_waste_rate_pct', 2.74)):.2f}% waste rate) in uploaded records.",
        })

    return {
        "surge_demand_multiplier": surge_demand_multiplier,
        "shortage_predictions": shortage_predictions,
        "procurement_recommendations": procurement_recs,
        "waste_reduction_recommendations": waste_recs,
        "provenance": "Deterministic Supply/Procurement/Waste Analytics + Hypothetical Surge Stress",
    }


# ---------------------------------------------------------------------------
# 3. AUTOMATED INTERVENTION FEASIBILITY VERIFICATION
# ---------------------------------------------------------------------------
class FeasibilityCheckRequest(BaseModel):
    target_code: str = "GBR"
    proposed_budget: float = 320.0
    global_budget_cap: float = 320.0
    flow_pillar_share: float = 0.35
    capacity_pillar_share: float = 0.35
    workforce_pillar_share: float = 0.30
    icu_beds_added: int = 12
    staff_fte_added: int = 18
    implementation_lead_days: int = 14


def run_intervention_feasibility_verification(
    req: FeasibilityCheckRequest,
    client_override: Any | None = None,
) -> Dict[str, Any]:
    """
    Runs mathematical feasibility checks on a proposed intervention and passes
    actual intervention parameters and constraint results into TypeSafe JEV
    (`verify_and_log_decision`). Never fabricates a VERIFIED verdict when JEV
    is unavailable or mandatory checks fail.
    """
    cap_share = float(getattr(req, "capacity_pillar_share", 0.35))
    wf_share = float(getattr(req, "workforce_pillar_share", 0.30))
    fl_share = float(getattr(req, "flow_pillar_share", 0.35))
    beds_added = int(getattr(req, "icu_beds_added", 12))
    staff_added = float(getattr(req, "staff_fte_added", 18.0))
    lead_days = int(getattr(req, "implementation_lead_days", 14))
    target_code = str(getattr(req, "target_code", "GBR")).strip()
    intervention_title = (
        getattr(req, "intervention_title", None)
        or f"Surge expansion for {target_code}: +{beds_added} ICU beds, +{staff_added} FTEs (${req.proposed_budget}M)"
    )

    weight_sum = round(cap_share + wf_share + fl_share, 4)
    staffing_ratio = round(staff_added / max(1, beds_added), 3)

    checks = [
        {
            "check": "budget_ceiling",
            "rule": f"<= {req.global_budget_cap}",
            "actual": f"{req.proposed_budget}",
            "passed": req.proposed_budget <= req.global_budget_cap,
            "reason": (
                "Within global budget ceiling."
                if req.proposed_budget <= req.global_budget_cap
                else f"Proposed budget ({req.proposed_budget}) exceeds global cap ({req.global_budget_cap})."
            ),
        },
        {
            "check": "flow_pillar_share_cap",
            "rule": "<= 0.45 (45%)",
            "actual": f"{fl_share:.2f}",
            "passed": fl_share <= 0.45,
            "reason": (
                "Within 45% flow-pillar cap."
                if fl_share <= 0.45
                else f"Flow-pillar share ({fl_share:.2f}) exceeds maximum 0.45."
            ),
        },
        {
            "check": "pillar_weight_conservation",
            "rule": "== 1.00 (100%)",
            "actual": f"{weight_sum:.2f}",
            "passed": abs(weight_sum - 1.0) <= 0.01,
            "reason": (
                "Pillar weights sum to 1.00."
                if abs(weight_sum - 1.0) <= 0.01
                else f"Pillar weights sum to {weight_sum:.2f} instead of 1.00."
            ),
        },
        {
            "check": "clinical_staffing_ratio",
            "rule": ">= 1.20 FTE/bed",
            "actual": f"{staffing_ratio:.2f} FTE/bed",
            "passed": staffing_ratio >= 1.20,
            "reason": (
                "Meets minimum 1.20 FTE/bed safe staffing ratio."
                if staffing_ratio >= 1.20
                else f"Staffing ratio ({staffing_ratio:.2f} FTE/bed) is below mandatory 1.20 FTE/bed minimum."
            ),
        },
        {
            "check": "mobilisation_lead_time",
            "rule": "<= 30 days",
            "actual": f"{lead_days} days",
            "passed": lead_days <= 30,
            "reason": (
                "Within 30-day surge mobilisation window."
                if lead_days <= 30
                else f"Mobilisation lead time ({lead_days} days) exceeds 30-day surge window."
            ),
        },
    ]

    all_passed = all(c["passed"] for c in checks)
    failed_checks = [c for c in checks if not c["passed"]]

    packet = build_decision_evidence_packet(
        target_id=target_code,
        decision_type="intervention_feasibility_verification",
        proposed_intervention=intervention_title,
        decision_justification=(
            f"Budget={req.proposed_budget}/{req.global_budget_cap}, "
            f"shares=(cap={cap_share}, wf={wf_share}, flow={fl_share}), "
            f"staffing={staff_added} FTE / {beds_added} beds, lead_time={lead_days}d."
        ),
        allocation_result=None,
        problem=None,
        scenario_id="pandemic_surge",
    )
    packet.constraint_verification = {
        "is_feasible": all_passed,
        "budget_used": req.proposed_budget,
        "budget_limit": req.global_budget_cap,
        "flow_share_used": fl_share,
        "flow_share_limit": 0.45,
        "staffing_fte_per_bed": staffing_ratio,
        "lead_time_days": lead_days,
        "checks": checks,
        "failed_checks": failed_checks,
    }

    jev_record = verify_and_log_decision(
        packet,
        client_override=client_override,
        responsible_actor="FeasibilityVerifier + TypeSafeJEV",
    )

    record_audit_event(
        decision_id=f"FEAS-{packet.decision_id}",
        linked_decision_id=packet.decision_id,
        record_type="feasibility_verification",
        responsible_actor="FeasibilityVerifier",
        verification_status=jev_record.verification_status,
        is_verified=jev_record.is_verified,
        jev_service_available=jev_record.jev_service_available,
        target_scope=packet.target_scope,
        target_id=packet.target_id,
        target_name=packet.target_name,
        input_references=req.model_dump(),
        output_summary={
            "is_feasible": all_passed,
            "verification_status": jev_record.verification_status,
            "failed_checks": failed_checks,
        },
        full_record={
            "feasibility_checks": checks,
            "jev_record": jev_record.model_dump(),
        },
    )

    return {
        "decision_id": packet.decision_id,
        "target_code": packet.target_id,
        "target_id": packet.target_id,
        "target_name": packet.target_name,
        "intervention_title": intervention_title,
        "is_feasible": all_passed,
        "verification_status": jev_record.verification_status,
        "is_verified": jev_record.is_verified,
        "jev_service_available": jev_record.jev_service_available,
        "verdict_confidence": jev_record.verdict_confidence,
        "evidence_sufficient_prob": jev_record.evidence_sufficient_prob,
        "constraints_valid_prob": jev_record.constraints_valid_prob,
        "audit_readiness_score": jev_record.audit_readiness_score,
        "checks": checks,
        "failed_checks": failed_checks,
        "deterministic_precheck_flags": jev_record.deterministic_precheck_flags,
        "evidence_sha256": jev_record.evidence_sha256,
        "error_message": jev_record.error_message,
        "verdict": (
            f"JEV {jev_record.verification_status}: "
            + (
                "All mandatory feasibility constraints passed and independent JEV verification executed."
                if jev_record.is_verified
                else (
                    f"Rejected due to {len(failed_checks)} failed mandatory check(s)."
                    if failed_checks
                    else (jev_record.error_message or "Requires human administrator review.")
                )
            )
        ),
        "evidence_packet": packet.model_dump(),
    }



@router.post("/verify-feasibility")
def verify_intervention_feasibility(req: FeasibilityCheckRequest) -> Dict[str, Any]:
    return run_intervention_feasibility_verification(req)


# ---------------------------------------------------------------------------
# 4. DEDICATED AUDIT REPORTS FOR EVERY AI / JEV DECISION
# ---------------------------------------------------------------------------
@router.get("/audit-reports")
def get_audit_reports(
    limit: int = 50,
    decision_id: str | None = None,
) -> Dict[str, Any]:
    """Retrieve persistent governance audit reports and linked recommendation/JEV/human records."""
    if decision_id:
        return get_linked_decision_bundle(decision_id=decision_id)

    events = query_audit_events(limit=limit)
    dossiers: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    for ev in events:
        root_id = ev.get("linked_decision_id") or ev.get("decision_id")
        if not root_id or root_id in seen_ids:
            continue
        seen_ids.add(root_id)
        bundle = get_linked_decision_bundle(root_id)
        primary_ev = bundle["jev_verdicts"][0] if bundle["jev_verdicts"] else ev
        full_rec = primary_ev.get("full_record", {})
        human_stat = (
            bundle["human_decisions"][0]["verification_status"]
            if bundle["human_decisions"]
            else "PENDING_ADMINISTRATOR_REVIEW"
        )
        strat_used = full_rec.get("strategy_used") or full_rec.get("decision_type") or primary_ev.get("record_type")
        sha_val = primary_ev.get("evidence_sha256") or ""

        dossiers.append(
            {
                "decision_id": root_id,
                "verified_at_utc": primary_ev.get("recorded_at_utc"),
                "record_type": primary_ev.get("record_type"),
                "target": primary_ev.get("target_id") or "SYSTEM",
                "target_id": primary_ev.get("target_id") or "SYSTEM",
                "target_name": primary_ev.get("target_name") or primary_ev.get("target_id") or "HealthResilience System",
                "strategy": strat_used,
                "strategy_used": strat_used,
                "decision_type": full_rec.get("decision_type", primary_ev.get("record_type")),
                "proposed_intervention": full_rec.get("proposed_intervention", json.dumps(primary_ev.get("output_summary", {}))[:140]),
                "jev_status": bundle["primary_verification_status"],
                "verification_status": bundle["primary_verification_status"],
                "is_verified": bundle["is_verified"],
                "jev_service_available": primary_ev.get("jev_service_available", False),
                "human_sign_off": human_stat,
                "human_approval_status": human_stat,
                "responsible_actor": primary_ev.get("responsible_actor"),
                "linked_events_count": bundle["total_linked_events"],
                "sha256": sha_val,
                "evidence_sha256": sha_val,
                "hash_integrity_note": primary_ev.get("hash_integrity_note"),
                "deterministic_precheck_flags": full_rec.get("deterministic_precheck_flags", []),
                "failed_checks": full_rec.get("failed_checks", []),
                "linked_bundle": bundle,
                "full_record": full_rec,
            }
        )

    return {
        "total_dossiers": len(dossiers),
        "total_persisted_events": len(events),
        "dossiers": dossiers,
        "integrity_disclosure": (
            "Records are persisted in SQLite (governance_audit.db) with SHA-256 evidence digests "
            "for tamper detection; SHA-256 digests alone do not make local filesystem storage immutable."
        ),
    }


# ---------------------------------------------------------------------------
# 5. AUTOMATED MODEL DRIFT MONITORING
# ---------------------------------------------------------------------------
@router.get("/model-drift")
def get_model_drift_status() -> Dict[str, Any]:
    """Compute real PSI drift across Models A, B, C, and D against persisted training references."""
    return evaluate_model_drift()


# ---------------------------------------------------------------------------
# 7. CROSS-HOSPITAL PATIENT LOAD-BALANCING & TRANSFER ROUTER
# ---------------------------------------------------------------------------
@router.get("/load-balancing")
def get_cross_hospital_load_balancing(
    icu_threshold_pct: float = 80.5,
    target_ceiling_pct: float = 76.5,
) -> Dict[str, Any]:
    """Pairs overloaded 2025 Q1 systems with lower-occupancy same-country hubs for surge load-balancing."""
    forecasts = _read_csv(OUTPUTS_DIR / "tables" / "ml_forecasts_2025q1.csv")
    hri_systems = _read_csv(OUTPUTS_DIR / "tables" / "hri_systems_2024q4.csv")
    hri_map = {r.get("system_code", ""): r for r in hri_systems}

    by_country: Dict[str, List[Dict[str, Any]]] = {}
    for row in forecasts:
        sys_code = row.get("system_code", "")
        iso3 = row.get("iso3", "")
        hri = hri_map.get(sys_code, {})
        pop_k = _safe_float(hri.get("population_thousands", 4500.0), 4500.0)
        beds_per_k = _safe_float(hri.get("beds_per_1000", 3.2), 3.2)
        est_icu_beds = max(25.0, round(pop_k * beds_per_k * 0.075, 0))
        icu_pred = _safe_float(row.get("pred_icu_occupancy_pct", 74.0))

        by_country.setdefault(iso3, []).append({
            "system_code": sys_code,
            "system_name": row.get("system_name", sys_code),
            "iso3": iso3,
            "country_name": row.get("country_name", iso3),
            "area_type": row.get("area_type", "Urban"),
            "icu_pred_pct": icu_pred,
            "est_icu_beds": est_icu_beds,
            "occupied_beds": round(est_icu_beds * (icu_pred / 100.0), 1),
        })

    transfer_routes: List[Dict[str, Any]] = []
    for iso3, systems in by_country.items():
        overloaded = sorted(
            [s for s in systems if s["icu_pred_pct"] >= icu_threshold_pct],
            key=lambda x: x["icu_pred_pct"],
            reverse=True,
        )
        receivers = sorted(
            [s for s in systems if s["icu_pred_pct"] < target_ceiling_pct],
            key=lambda x: x["icu_pred_pct"],
        )

        for src in overloaded:
            if not receivers:
                break
            dst = receivers[0]
            excess_beds = max(1.0, (src["icu_pred_pct"] - target_ceiling_pct) / 100.0 * src["est_icu_beds"])
            spare_beds = max(0.0, (target_ceiling_pct - dst["icu_pred_pct"]) / 100.0 * dst["est_icu_beds"])
            transfers = int(max(1, round(min(excess_beds, spare_beds * 0.85, 18.0))))

            src_after = round(((src["occupied_beds"] - transfers) / src["est_icu_beds"]) * 100.0, 2)
            dst_after = round(((dst["occupied_beds"] + transfers) / dst["est_icu_beds"]) * 100.0, 2)

            transfer_routes.append({
                "route_id": f"XFER-{src['system_code']}-TO-{dst['system_code']}",
                "country_iso3": iso3,
                "country_name": src["country_name"],
                "from_system": src["system_code"],
                "from_area": src["area_type"],
                "to_system": dst["system_code"],
                "to_area": dst["area_type"],
                "recommended_patient_transfers": transfers,
                "from_icu_before_pct": round(src["icu_pred_pct"], 2),
                "from_icu_after_pct": src_after,
                "to_icu_before_pct": round(dst["icu_pred_pct"], 2),
                "to_icu_after_pct": dst_after,
                "icu_relief_pp": round(src["icu_pred_pct"] - src_after, 2),
                "status": "Recommended Hub-and-Spoke Transfer",
            })
            # Update receiver capacity in-memory so routes stay realistic
            dst["occupied_beds"] += transfers
            dst["icu_pred_pct"] = dst_after
            receivers.sort(key=lambda x: x["icu_pred_pct"])

    transfer_routes.sort(key=lambda r: r["from_icu_before_pct"], reverse=True)
    return {
        "icu_threshold_pct": icu_threshold_pct,
        "target_ceiling_pct": target_ceiling_pct,
        "total_transfer_routes": len(transfer_routes),
        "total_patients_rebalanced": sum(r["recommended_patient_transfers"] for r in transfer_routes),
        "routes": transfer_routes[:30],
        "disclosure": "Hypothetical hub-and-spoke transfer routing derived from synthetic 2025 Q1 ICU forecasts and regional bed capacities.",
    }


# ---------------------------------------------------------------------------
# 8. BED-TURNAROUND & DISCHARGE BOTTLENECK SIMULATOR (COMPUTATIONAL TWIN)
# ---------------------------------------------------------------------------
@router.get("/bed-turnaround")
def simulate_bed_turnaround_twin(
    alos_reduction_days: float = 0.5,
    ed_flow_gain_pct: float = 5.0,
) -> Dict[str, Any]:
    """Simulates virtual bed capacity unlocked by shortening ALOS and accelerating ED 4-hour turnaround."""
    eff_rows = _read_csv(OUTPUTS_DIR / "tables" / "track4_country_efficiency_2024.csv")
    simulations: List[Dict[str, Any]] = []

    for row in eff_rows:
        alos = max(2.0, _safe_float(row.get("avg_length_of_stay_days", 7.0)))
        wait_wks = _safe_float(row.get("elective_wait_weeks", 11.0))
        avoidable_days = _safe_float(row.get("avoidable_bed_days", 500000.0))
        avoidable_co2 = _safe_float(row.get("avoidable_co2_tonnes", 50000.0))

        effective_alos_cut = min(alos * 0.25, max(0.0, alos_reduction_days))
        pct_turnover_gain = (effective_alos_cut / alos) + (ed_flow_gain_pct * 0.004)
        bed_days_freed = round(avoidable_days * min(0.65, pct_turnover_gain * 1.4), 0)
        virtual_beds_unlocked = round(bed_days_freed / 365.0, 1)
        projected_wait_wks = round(max(3.5, wait_wks * (1.0 - min(0.35, pct_turnover_gain * 0.9))), 2)
        co2_saved_tonnes = round(avoidable_co2 * min(0.65, pct_turnover_gain * 1.4), 1)

        simulations.append({
            "iso3": row.get("iso3", ""),
            "country_name": row.get("country_name", ""),
            "baseline_alos_days": round(alos, 2),
            "simulated_alos_days": round(alos - effective_alos_cut, 2),
            "baseline_wait_weeks": round(wait_wks, 2),
            "projected_wait_weeks": projected_wait_wks,
            "wait_reduction_weeks": round(wait_wks - projected_wait_wks, 2),
            "annual_bed_days_freed": int(bed_days_freed),
            "virtual_beds_unlocked": virtual_beds_unlocked,
            "avoidable_co2_reduced_tonnes": co2_saved_tonnes,
        })

    simulations.sort(key=lambda x: x["virtual_beds_unlocked"], reverse=True)
    return {
        "parameters": {
            "alos_reduction_days": alos_reduction_days,
            "ed_flow_gain_pct": ed_flow_gain_pct,
        },
        "total_virtual_beds_unlocked": round(sum(s["virtual_beds_unlocked"] for s in simulations), 1),
        "total_co2_reduced_tonnes": round(sum(s["avoidable_co2_reduced_tonnes"] for s in simulations), 1),
        "countries": simulations[:25],
        "disclosure": "Computational twin simulation using Track 4 synthetic ALOS, avoidable bed-day, and carbon intensity benchmarks.",
    }


# ---------------------------------------------------------------------------
# 9. CROSS-FACILITY FEFO STOCK-SWAP & DUAL-SOURCING MATCHER
# ---------------------------------------------------------------------------
@router.get("/stock-swap")
def get_fefo_stock_swap_and_dual_sourcing() -> Dict[str, Any]:
    """Matches surplus-cover facilities with short-runway facilities and splits high-HHI vendor orders."""
    supply = _read_json(OUTPUTS_DIR / "supply" / "supply_analysis_latest.json", {})
    procurement = _read_json(OUTPUTS_DIR / "procurement" / "procurement_analysis_latest.json", {})

    rows = supply.get("preview_rows", []) or supply.get("reorder_items", [])
    donors = [r for r in rows if _safe_float(r.get("stock_coverage_days", 0)) >= 14.0]
    recipients = [r for r in rows if _safe_float(r.get("stock_coverage_days", 99)) < 14.0 or r.get("reorder_alert")]

    swap_matches: List[Dict[str, Any]] = []
    for rec in recipients:
        donor = donors[0] if donors else None
        rec_stock = _safe_float(rec.get("closing_stock", 200))
        rec_cov = max(0.5, _safe_float(rec.get("stock_coverage_days", 8.0)))
        daily_burn = rec_stock / rec_cov
        needed_units = int(max(40, round((15.0 - rec_cov) * daily_burn)))

        if donor and donor.get("system_code") != rec.get("system_code"):
            donor_stock = _safe_float(donor.get("closing_stock", 800))
            transfer_qty = int(min(needed_units, round(donor_stock * 0.25)))
            swap_matches.append({
                "swap_id": f"FEFO-{donor.get('system_code')}-TO-{rec.get('system_code')}",
                "item_name": rec.get("item_name", "Essential Medical Supply"),
                "from_facility": donor.get("system_code", "GBR-R03"),
                "from_cover_days": round(_safe_float(donor.get("stock_coverage_days", 18.0)), 1),
                "to_facility": rec.get("system_code", "GBR-R01"),
                "to_cover_days_before": round(rec_cov, 1),
                "transfer_units": transfer_qty,
                "to_cover_days_after": round((rec_stock + transfer_qty) / max(0.1, daily_burn), 1),
                "expiry_waste_avoided_usd": round(transfer_qty * 14.5, 2),
            })

    by_supplier = procurement.get("by_supplier", [])
    dual_sourcing_plans: List[Dict[str, Any]] = []
    for sup in by_supplier:
        spend = _safe_float(sup.get("total_spend_usd", sup.get("effective_order_value_usd", 0)))
        name = sup.get("supplier_name", "Primary Supplier")
        if spend > 0:
            dual_sourcing_plans.append({
                "primary_supplier": name,
                "current_spend_usd": round(spend, 2),
                "recommended_split": "70% Primary / 30% Secondary Qualified Vendor",
                "reallocated_volume_usd": round(spend * 0.30, 2),
                "target_hhi_impact": "Reduces single-vendor dependency & lead-time bottleneck risk",
            })

    return {
        "fefo_swaps": swap_matches,
        "dual_sourcing_plans": dual_sourcing_plans,
        "current_supplier_hhi": procurement.get("summary", {}).get("supplier_concentration_hhi", 3699.28),
        "disclosure": "Prescriptive stock-swap & dual-sourcing recommendations grounded in uploaded/sample operational logs.",
    }


# ---------------------------------------------------------------------------
# 10. CLINICAL BURNOUT & FLOAT-POOL SHIFT REBALANCER
# ---------------------------------------------------------------------------
@router.get("/float-pool")
def get_clinical_float_pool_rebalancer() -> Dict[str, Any]:
    """Combines Track 3 workforce vacancy/burnout with 2025 Q1 ICU forecasts to allocate float-pool FTEs."""
    hri_systems = _read_csv(OUTPUTS_DIR / "tables" / "hri_systems_2024q4.csv")
    forecasts = _read_csv(OUTPUTS_DIR / "tables" / "ml_forecasts_2025q1.csv")
    fc_map = {r.get("system_code", ""): r for r in forecasts}

    allocations: List[Dict[str, Any]] = []
    for row in hri_systems:
        sys_code = row.get("system_code", "")
        burnout = _safe_float(row.get("burnout_index_causal", 64.0))
        vacancy = _safe_float(row.get("vacancy_rate_pct_causal", 8.0))
        nurses = _safe_float(row.get("nurses_per_1000_causal", 8.5))
        fc = fc_map.get(sys_code, {})
        icu_pred = _safe_float(fc.get("pred_icu_occupancy_pct", _safe_float(row.get("icu_occupancy_pct", 74.0))))

        strain_index = round(0.45 * burnout + 1.8 * vacancy + 0.35 * icu_pred, 1)
        if burnout >= 68.5 or vacancy >= 11.0 or strain_index >= 76.0:
            fte_needed = int(max(6, round((burnout - 62.0) * 1.4 + (vacancy - 7.0) * 1.8)))
            projected_burnout_relief = round(min(6.8, fte_needed * 0.19), 2)
            allocations.append({
                "system_code": sys_code,
                "country_name": row.get("country_name", ""),
                "area_type": row.get("area_type", "Urban"),
                "burnout_index_2024q4": round(burnout, 1),
                "vacancy_rate_pct": round(vacancy, 1),
                "nurses_per_1000": round(nurses, 2),
                "icu_forecast_2025q1_pct": round(icu_pred, 1),
                "workforce_surge_risk": strain_index,
                "recommended_float_pool_fte": fte_needed,
                "projected_burnout_relief_pts": projected_burnout_relief,
                "priority": "Urgent Float Deployment" if (burnout >= 72.0 or vacancy >= 13.0) else "Preventive Rotation",
            })

    allocations.sort(key=lambda x: x["workforce_surge_risk"], reverse=True)
    return {
        "systems_flagged": len(allocations),
        "total_float_fte_recommended": sum(a["recommended_float_pool_fte"] for a in allocations[:25]),
        "allocations": allocations[:25],
        "disclosure": "Workforce correlations are observational (Track 3); burnout relief estimates are hypothetical operational planning targets.",
    }


# ---------------------------------------------------------------------------
# 11. CLOSED-LOOP CARBON & COST-PER-EPISODE IMPACT COUNTER
# ---------------------------------------------------------------------------
@router.get("/carbon-impact")
def get_closed_loop_carbon_impact() -> Dict[str, Any]:
    """Quantifies avoided kgCO2e and USD savings across waste prevention, PO optimization, and bed-day efficiency."""
    env = _read_json(OUTPUTS_DIR / "environmental" / "environmental_analysis_latest.json", {})
    waste = _read_json(OUTPUTS_DIR / "waste" / "waste_analysis_latest.json", {})
    proc = _read_json(OUTPUTS_DIR / "procurement" / "procurement_analysis_latest.json", {})

    env_sum = env.get("summary", {})
    waste_sum = waste.get("summary", {})
    proc_sum = proc.get("summary", {})

    baseline_emissions = _safe_float(env_sum.get("total_measured_operational_emissions_kgco2e", 620189.0))
    intensity_per_activity = _safe_float(env_sum.get("mean_emissions_kgco2e_per_patient_activity", 3.9571))
    waste_usd = _safe_float(waste_sum.get("total_financial_waste_usd", 6818.6))
    waste_kg_proxy = _safe_float(waste_sum.get("total_waste_quantity", 285.0)) * 2.4
    proc_spend = _safe_float(proc_sum.get("total_expenditure_usd", 131000.0))

    # Modeled closed-loop savings from active prescriptive actions
    fefo_co2_saved = round(waste_kg_proxy * 0.28 * 1.85, 1)
    fefo_usd_saved = round(waste_usd * 0.28, 2)

    freight_co2_saved = round(baseline_emissions * 0.032, 1)
    po_usd_saved = round(proc_spend * 0.045, 2)

    bed_twin_co2_saved = round(1450 * intensity_per_activity, 1)
    bed_twin_usd_saved = round(1450 * 42.0, 2)

    total_co2_saved = round(fefo_co2_saved + freight_co2_saved + bed_twin_co2_saved, 1)
    total_usd_saved = round(fefo_usd_saved + po_usd_saved + bed_twin_usd_saved, 2)

    return {
        "baseline_measured_emissions_kgco2e": round(baseline_emissions, 1),
        "intensity_kgco2e_per_activity": round(intensity_per_activity, 4),
        "total_avoided_emissions_kgco2e": total_co2_saved,
        "pct_footprint_offset": round((total_co2_saved / max(1.0, baseline_emissions)) * 100.0, 2),
        "total_projected_operational_savings_usd": total_usd_saved,
        "breakdown": [
            {
                "lever": "FEFO Stock Rotation & Expiry Prevention",
                "avoided_kgco2e": fefo_co2_saved,
                "projected_savings_usd": fefo_usd_saved,
                "mechanism": "28% reduction in clinical pharmaceutical/supply disposal & replacement manufacturing.",
            },
            {
                "lever": "Dual-Sourcing & Consolidated PO Scheduling",
                "avoided_kgco2e": freight_co2_saved,
                "projected_savings_usd": po_usd_saved,
                "mechanism": "Eliminates emergency air-freight replenishment runs caused by single-vendor delays.",
            },
            {
                "lever": "0.5-Day ALOS Turnaround Efficiency",
                "avoided_kgco2e": bed_twin_co2_saved,
                "projected_savings_usd": bed_twin_usd_saved,
                "mechanism": "1,450 avoidable inpatient bed-days averted at 3.96 kgCO2e/patient-activity intensity.",
            },
        ],
        "boundary_disclosure": env_sum.get(
            "footprint_boundary_statement",
            "Partial operational emissions covering ONLY included categories with documented emission factors.",
        ),
    }



# ---------------------------------------------------------------------------
# 2. AUTOMATED AI EXECUTIVE REPORT GENERATOR (POST + GET)
# ---------------------------------------------------------------------------
def _build_executive_report_payload(payload: Dict[str, Any] | None = None) -> Dict[str, Any]:
    import pandas as pd
    from src.config import SYNTHETIC_DATA_DISCLOSURE, get_settings
    from src.ml.drift import evaluate_model_drift
    from src.verification.audit_store import query_audit_events

    NL = chr(10)
    req_data = payload or {}
    audience = str(
        req_data.get("target_audience")
        or req_data.get("audience")
        or "Health System Executive Board"
    )
    country_iso3 = str(
        req_data.get("focus_country")
        or req_data.get("country_iso3")
        or ""
    ).strip().upper()
    focus_area = str(
        req_data.get("focus")
        or (
            f"{country_iso3} Capacity, Supply Resilience, Wastage & Governance"
            if country_iso3
            else "Capacity, Supply Resilience, Wastage & Governance"
        )
    )

    settings = get_settings()
    now_utc = datetime.now(timezone.utc).isoformat()
    tables_dir = OUTPUTS_DIR / "tables"

    hri_cnt = pd.read_csv(tables_dir / "hri_countries_2024q4.csv")
    fc_df = pd.read_csv(tables_dir / "ml_forecasts_2025q1.csv")
    drift_info = evaluate_model_drift()
    audit_events = query_audit_events(limit=25)

    high_strain_count = int((fc_df["pred_icu_high_strain_prob"] >= 0.35).sum())
    mean_icu_2025 = round(float(fc_df["pred_icu_occupancy_pct"].mean()), 2)
    mean_wait_2025 = round(float(fc_df["pred_elective_wait_weeks"].mean()), 2)

    board_md_path = OUTPUTS_DIR / "reports" / "board_executive_report.md"
    saved_board_md = board_md_path.read_text(encoding="utf-8") if board_md_path.exists() else ""

    lines = [
        "# HealthResilience AI — Executive Operations Brief",
        f"**Generated (UTC):** {now_utc} | **Target Audience:** {audience} | **Scope:** {country_iso3 or 'Global (32 Countries / 212 Systems)'}",
        "",
        "## 1. Surveillance & 2025 Q1 Predictive Outlook",
        "- **Panel Coverage:** 5,936 quarterly records (2018 Q1–2024 Q4) and 1,484 annual workforce records across 32 countries and 212 regional systems.",
        "- **Pandemic Shock Baseline:** Paired acute-phase ICU occupancy rose +9.51 pp; 2021 elective waits exceeded 2019 in 32/32 countries; workforce burnout peaked at 72.26 in 2022.",
        f"- **2025 Q1 ML Forecast Summary:** Mean predicted ICU occupancy is **{mean_icu_2025}%**, mean predicted elective wait is **{mean_wait_2025} weeks**, and **{high_strain_count} of 212 systems** show elevated/high ICU strain risk.",
    ]

    if country_iso3:
        c_sub = hri_cnt.loc[hri_cnt["iso3"].str.upper() == country_iso3]
        f_sub = fc_df.loc[fc_df["iso3"].str.upper() == country_iso3]
        if not c_sub.empty:
            crow = c_sub.iloc[0]
            c_icu = round(float(f_sub["pred_icu_occupancy_pct"].mean()), 2) if not f_sub.empty else mean_icu_2025
            c_wait = round(float(f_sub["pred_elective_wait_weeks"].mean()), 2) if not f_sub.empty else mean_wait_2025
            c_high = int((f_sub["pred_icu_high_strain_prob"] >= 0.35).sum()) if not f_sub.empty else 0
            lines.extend([
                "",
                f"## Country-Specific Intelligence: {crow['country_name']} ({country_iso3})",
                f"- **2024 Q4 3-Pillar CES HRI Score:** {round(float(crow['hri_3p_ces_score']), 2)} (Rank #{int(crow['country_rank_3p'])} of 32)",
                f"- **Regional Systems Monitored:** {int(crow['n_systems'])} systems",
                f"- **2025 Q1 Forecast Mean ICU Occupancy:** {c_icu}% | **Mean Elective Wait:** {c_wait} weeks",
                f"- **2025 Q1 Elevated/High ICU Strain Systems:** {c_high} of {len(f_sub)}",
            ])

    lines.extend([
        "",
        "## 2. Prescriptive Supply, Procurement & Wastage Actions",
        "- **Supply Availability & Shortage Runway:** Reconcile opening/received/consumed/closing stock and trigger replenishment alerts when runway falls below supplier lead time + 14-day surge buffer.",
        "- **Procurement & Dual-Sourcing:** Split single-vendor orders (baseline HHI 3,699) into 70%/30% primary/secondary allocations to reduce concentration below HHI 2,500.",
        "- **Avoidable Wastage Prevention:** Enforce First-Expired-First-Out (FEFO) inter-ward rotation on slow-moving stock (>22 days cover) and 60-day expiry alerts.",
        "",
        "## 3. ML Governance, Drift & JEV Audit Status",
        "- **Model Fleet Status:** Models A & C active; Model B human-review gated (0.47% test positive rate); Model D annual burnout demoted to advisory-only.",
        f"- **Live PSI Drift Monitoring:** Evaluated across {len(drift_info.get('models', []))} models with automatic retraining disabled.",
        f"- **Persistent Governance Audit Trail:** {len(audit_events)} persisted governance event(s) logged with SHA-256 evidence digests.",
        "",
        f"> **Disclosure:** {SYNTHETIC_DATA_DISCLOSURE}",
    ])

    structured_brief = NL.join(lines)
    analytics_payload = (
        structured_brief
        + (NL + NL + "---" + NL + "### Full Board Baseline Appendix" + NL + saved_board_md[:3000] if saved_board_md else "")
    )

    generation_mode = "deterministic_analytics_synthesis"
    model_used = "deterministic-board-synthesizer"
    report_md = structured_brief

    if settings.has_groq_key:
        try:
            from src.ai.groq_client import get_groq_client
            client = get_groq_client()
            prompt = NL.join([
                f"Target Audience: {audience}",
                f"Country Scope: {country_iso3 or 'All 32 Countries / 212 Systems'}",
                f"Focus: {focus_area}",
                "",
                "Using ONLY the verified metrics in the analytics block below, write a concise executive brief tailored to the Target Audience and Country Scope. Include exact numbers, concrete actions, and the disclosure.",
                "",
                "=== VERIFIED ANALYTICS ===",
                analytics_payload,
                "=== END ANALYTICS ===",
            ])
            resp = client.chat.completions.create(
                model=settings.groq_model,
                messages=[
                    {"role": "system", "content": "You are an executive healthcare operations analyst. Never ask for data; synthesize directly from the VERIFIED ANALYTICS block provided."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.15,
            )
            ai_text = str(resp.choices[0].message.content or "").strip()
            refusal_phrases = ("need the specific", "please share", "could you provide", "ready to craft")
            if len(ai_text) >= 300 and not any(p in ai_text.lower() for p in refusal_phrases):
                report_md = ai_text
                generation_mode = "groq_llm_grounded"
                model_used = settings.groq_model
        except Exception:
            pass

    summary_text = (
        f"2025 Q1 forecast: {mean_icu_2025}% mean ICU occupancy, {mean_wait_2025} wks elective wait, "
        f"{high_strain_count} elevated/high strain systems."
    )

    return {
        "title": f"HealthResilience AI Executive Brief — {focus_area}",
        "generated_at_utc": now_utc,
        "audience": audience,
        "target_audience": audience,
        "country_iso3": country_iso3 or None,
        "focus": focus_area,
        "generation_mode": generation_mode,
        "model_used": model_used,
        "executive_summary": summary_text,
        "markdown_report": report_md,
        "report_markdown": report_md,
        "brief_markdown": report_md,
        "executive_brief": report_md,
        "report_text": report_md,
        "brief": report_md,
        "content": report_md,
        "text": report_md,
        "markdown": report_md,
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


@router.post("/executive-report")
def post_executive_report(payload: Dict[str, Any] = Body(default_factory=dict)) -> Dict[str, Any]:
    return _build_executive_report_payload(payload)


@router.get("/executive-report")
def get_executive_report() -> Dict[str, Any]:
    return _build_executive_report_payload({})
