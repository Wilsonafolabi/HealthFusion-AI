from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from src.config import ensure_project_dirs, get_settings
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
    error_message: str | None = None
    evidence_packet: dict[str, Any]


def run_deterministic_prechecks(packet: DecisionEvidencePacket) -> list[str]:
    """Local deterministic policy & constraint sanity flags recorded alongside JEV."""
    flags: list[str] = []
    c_ver = packet.constraint_verification
    if c_ver.get("is_feasible") is False:
        flags.append("CONSTRAINT_VIOLATION_DETECTED")
    if c_ver.get("is_feasible") is None:
        flags.append("NO_QUANTITATIVE_ALLOCATION_ATTACHED")
    if "burnout" in packet.proposed_intervention.lower():
        flags.append("ADVISORY_ONLY_MODEL_D_CONTEXT_NOTE")
    if "synthetic" not in packet.synthetic_data_disclosure.lower():
        flags.append("MISSING_SYNTHETIC_DATA_DISCLOSURE")
    return flags


def verify_and_log_decision(
    packet: DecisionEvidencePacket,
    client_override: Any | None = None,
    audit_log_path: str | Path | None = None,
) -> DecisionVerificationRecord:
    """
    Execute independent TypeSafe JEV verification on a DecisionEvidencePacket,
    enforce deterministic safety guards (never allow VERIFIED if constraints failed
    or JEV is unavailable), and append to the JSONL audit trail.
    """
    settings = ensure_project_dirs(get_settings())
    log_path = Path(audit_log_path) if audit_log_path is not None else (settings.outputs_reports_dir / "jev_decision_audit_log.jsonl")
    log_path.parent.mkdir(parents=True, exist_ok=True)

    flags = run_deterministic_prechecks(packet)
    raw: JEVRawVerificationResult = verify_packet_with_typesafe_jev(packet, client_override=client_override)

    if not raw.available or raw.verdict_choice not in ALLOWED_JEV_VERDICTS:
        status = "VERIFICATION_UNAVAILABLE"
        is_verified = False
    else:
        status = str(raw.verdict_choice)
        # Deterministic guardrail: never permit VERIFIED if hard constraint check failed
        if "CONSTRAINT_VIOLATION_DETECTED" in flags and status == "VERIFIED":
            status = "REJECTED"
            flags.append("DOWNGRADED_FROM_VERIFIED_DUE_TO_INFEASIBLE_CONSTRAINTS")
        is_verified = status == "VERIFIED"

    record = DecisionVerificationRecord(
        decision_id=packet.decision_id,
        verified_at_utc=datetime.now(timezone.utc).isoformat(),
        target_scope=packet.target_scope,
        target_id=packet.target_id,
        target_name=packet.target_name,
        decision_type=packet.decision_type,
        proposed_intervention=packet.proposed_intervention,
        strategy_used=packet.strategy_used,
        jev_service_available=raw.available,
        verification_status=status,
        is_verified=is_verified,
        sdk_version=raw.sdk_version,
        model_requested=raw.model_requested,
        model_resolved=raw.model_resolved,
        verdict_confidence=raw.verdict_confidence,
        verdict_probabilities=raw.verdict_probabilities,
        evidence_sufficient_prob=raw.evidence_sufficient_prob,
        constraints_valid_prob=raw.constraints_valid_prob,
        audit_readiness_score=raw.audit_readiness_score,
        deterministic_precheck_flags=flags,
        error_message=raw.error_message,
        evidence_packet=packet.model_dump(),
    )

    with log_path.open("a", encoding="utf-8") as f:
        f.write(record.model_dump_json() + "\n")

    return record


def load_decision_audit_history(
    audit_log_path: str | Path | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    settings = get_settings()
    log_path = Path(audit_log_path) if audit_log_path is not None else (settings.outputs_reports_dir / "jev_decision_audit_log.jsonl")
    if not log_path.exists():
        return []
    lines = [ln.strip() for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    records = [json.loads(ln) for ln in lines[-limit:]]
    return list(reversed(records))
