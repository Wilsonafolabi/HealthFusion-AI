from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from src.config import ensure_project_dirs, get_settings
from src.verification.audit_store import record_audit_event
from src.verification.evidence import DecisionEvidencePacket
from src.verification.jev_client import JEVRawVerificationResult, verify_packet_with_typesafe_jev

ALLOWED_JEV_VERDICTS = {"VERIFIED", "REQUIRES_REVIEW", "INSUFFICIENT_EVIDENCE", "REJECTED"}


class DecisionVerificationRecord(BaseModel):
    decision_id: str
    verified_at_utc: str
    target_scope: str
    target_id: str
    target_name: str
    decision_type: str
    proposed_intervention: str
    strategy_used: str
    jev_service_available: bool
    verification_status: str  # VERIFIED | REQUIRES_REVIEW | INSUFFICIENT_EVIDENCE | REJECTED | VERIFICATION_UNAVAILABLE
    is_verified: bool
    human_approval_required: bool = True
    human_approval_status: str = "PENDING_ADMINISTRATOR_REVIEW"
    sdk_version: str
    model_requested: str
    model_resolved: str | None = None
    verdict_confidence: float | None = None
    verdict_probabilities: dict[str, float] | None = None
    evidence_sufficient_prob: float | None = None
    constraints_valid_prob: float | None = None
    audit_readiness_score: float | None = None
    deterministic_precheck_flags: list[str]
    failed_checks: list[dict[str, Any]] = []
    error_message: str | None = None
    evidence_sha256: str | None = None
    evidence_packet: dict[str, Any]


def evaluate_intervention_constraints(packet: DecisionEvidencePacket) -> tuple[list[str], list[dict[str, Any]]]:
    """
    Audit all mathematical and operational feasibility constraints attached to a
    DecisionEvidencePacket: budget ceiling, flow-pillar share, pillar weights,
    staffing-to-bed ratios, implementation timelines, and non-negativity.
    """
    flags: list[str] = []
    failed_checks: list[dict[str, Any]] = []
    c_ver = packet.constraint_verification or {}

    if c_ver.get("is_feasible") is False:
        flags.append("CONSTRAINT_VIOLATION_DETECTED")
    if c_ver.get("is_feasible") is None:
        flags.append("NO_QUANTITATIVE_ALLOCATION_ATTACHED")

    # Inspect structured check list if attached (e.g. from Intervention Feasibility Verifier)
    for chk in c_ver.get("checks", []):
        if not chk.get("passed", True):
            failed_checks.append(
                {
                    "check": chk.get("check", "unnamed_constraint"),
                    "rule": chk.get("rule", ""),
                    "actual": chk.get("actual", ""),
                    "reason": chk.get("reason") or f"Failed rule {chk.get('rule')}: actual={chk.get('actual')}",
                }
            )

    # Also inspect optimisation validation report fields directly
    budget_used = c_ver.get("budget_used")
    budget_limit = c_ver.get("budget_limit")
    if budget_used is not None and budget_limit is not None and float(budget_used) > float(budget_limit) + 1e-4:
        failed_checks.append(
            {
                "check": "budget_ceiling",
                "rule": f"<= {budget_limit}",
                "actual": str(budget_used),
                "reason": f"Proposed budget ({budget_used}) exceeds ceiling ({budget_limit}).",
            }
        )

    flow_used = c_ver.get("flow_share_used")
    flow_limit = c_ver.get("flow_share_limit")
    if flow_used is not None and flow_limit is not None and float(flow_used) > float(flow_limit) + 1e-4:
        failed_checks.append(
            {
                "check": "flow_pillar_share_cap",
                "rule": f"<= {flow_limit}",
                "actual": str(flow_used),
                "reason": f"Flow-pillar allocation share ({flow_used}) exceeds limit ({flow_limit}).",
            }
        )

    if failed_checks and "CONSTRAINT_VIOLATION_DETECTED" not in flags:
        flags.append("CONSTRAINT_VIOLATION_DETECTED")

    if "burnout" in packet.proposed_intervention.lower():
        flags.append("ADVISORY_ONLY_MODEL_D_CONTEXT_NOTE")
    if "synthetic" not in packet.synthetic_data_disclosure.lower():
        flags.append("MISSING_SYNTHETIC_DATA_DISCLOSURE")

    return flags, failed_checks


def run_deterministic_prechecks(packet: DecisionEvidencePacket) -> list[str]:
    """Backward-compatible wrapper returning deterministic precheck flag names."""
    flags, _ = evaluate_intervention_constraints(packet)
    return flags


def verify_and_log_decision(
    packet: DecisionEvidencePacket,
    client_override: Any | None = None,
    audit_log_path: str | Path | None = None,
    audit_db_path: str | Path | None = None,
    responsible_actor: str = "TypeSafe JEV + Deterministic Guardrail",
) -> DecisionVerificationRecord:
    """
    Execute independent TypeSafe JEV verification on a DecisionEvidencePacket,
    enforce deterministic safety guards (never allow VERIFIED if constraints failed
    or JEV is unavailable), and persist to both SQLite and JSONL audit trails.
    """
    settings = ensure_project_dirs(get_settings())
    log_path = (
        Path(audit_log_path)
        if audit_log_path is not None
        else (settings.outputs_reports_dir / "jev_decision_audit_log.jsonl")
    )
    log_path.parent.mkdir(parents=True, exist_ok=True)

    flags, failed_checks = evaluate_intervention_constraints(packet)
    raw: JEVRawVerificationResult = verify_packet_with_typesafe_jev(packet, client_override=client_override)

    if not raw.available or raw.verdict_choice not in ALLOWED_JEV_VERDICTS:
        if "CONSTRAINT_VIOLATION_DETECTED" in flags:
            status = "REJECTED"
            flags.append("REJECTED_DUE_TO_INFEASIBLE_CONSTRAINTS_WHILE_JEV_UNAVAILABLE")
        else:
            status = "VERIFICATION_UNAVAILABLE"
        is_verified = False
    else:
        status = str(raw.verdict_choice)
        if "CONSTRAINT_VIOLATION_DETECTED" in flags and status in ("VERIFIED", "REQUIRES_REVIEW"):
            status = "REJECTED"
            flags.append("DOWNGRADED_TO_REJECTED_DUE_TO_INFEASIBLE_CONSTRAINTS")
        is_verified = status == "VERIFIED"

    verified_at = datetime.now(timezone.utc).isoformat()
    record_dict = {
        "decision_id": packet.decision_id,
        "verified_at_utc": verified_at,
        "target_scope": packet.target_scope,
        "target_id": packet.target_id,
        "target_name": packet.target_name,
        "decision_type": packet.decision_type,
        "proposed_intervention": packet.proposed_intervention,
        "strategy_used": packet.strategy_used,
        "jev_service_available": raw.available,
        "verification_status": status,
        "is_verified": is_verified,
        "sdk_version": raw.sdk_version,
        "model_requested": raw.model_requested,
        "model_resolved": raw.model_resolved,
        "verdict_confidence": raw.verdict_confidence,
        "verdict_probabilities": raw.verdict_probabilities,
        "evidence_sufficient_prob": raw.evidence_sufficient_prob,
        "constraints_valid_prob": raw.constraints_valid_prob,
        "audit_readiness_score": raw.audit_readiness_score,
        "deterministic_precheck_flags": flags,
        "failed_checks": failed_checks,
        "error_message": raw.error_message,
        "evidence_packet": packet.model_dump(),
    }

    stored_event = record_audit_event(
        decision_id=packet.decision_id,
        record_type="jev_verification",
        responsible_actor=responsible_actor,
        verification_status=status,
        is_verified=is_verified,
        jev_service_available=raw.available,
        target_scope=packet.target_scope,
        target_id=packet.target_id,
        target_name=packet.target_name,
        recorded_at_utc=verified_at,
        input_references={
            "target_id": packet.target_id,
            "decision_type": packet.decision_type,
            "scenario_id": packet.scenario_id,
            "constraint_verification": packet.constraint_verification,
        },
        output_summary={
            "verification_status": status,
            "is_verified": is_verified,
            "jev_service_available": raw.available,
            "verdict_confidence": raw.verdict_confidence,
            "failed_checks": failed_checks,
            "flags": flags,
            "error_message": raw.error_message,
        },
        full_record=record_dict,
        db_path=audit_db_path,
    )

    record_dict["evidence_sha256"] = stored_event["evidence_sha256"]
    record = DecisionVerificationRecord(**record_dict)

    with log_path.open("a", encoding="utf-8") as f:
        f.write(record.model_dump_json() + "\n")

    return record


def load_decision_audit_history(
    audit_log_path: str | Path | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    settings = get_settings()
    log_path = (
        Path(audit_log_path)
        if audit_log_path is not None
        else (settings.outputs_reports_dir / "jev_decision_audit_log.jsonl")
    )
    if not log_path.exists():
        return []
    lines = [ln.strip() for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    records = [json.loads(ln) for ln in lines[-limit:]]
    return list(reversed(records))
