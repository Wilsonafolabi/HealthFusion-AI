from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

from src.config import get_settings
from src.verification.evidence import DecisionEvidencePacket

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class JEVRawVerificationResult:
    available: bool
    sdk_version: str
    model_requested: str
    model_resolved: str | None
    verdict_choice: str | None
    verdict_confidence: float | None
    verdict_probabilities: dict[str, float] | None
    evidence_sufficient_prob: float | None
    constraints_valid_prob: float | None
    audit_readiness_score: float | None
    usage: dict[str, Any] | None
    error_message: str | None


def verify_packet_with_typesafe_jev(
    packet: DecisionEvidencePacket,
    client_override: Any | None = None,
) -> JEVRawVerificationResult:
    """
    Call the official TypeSafe Python SDK (`typesafe_sdk.TypeSafeClient.system_one`)
    with typed Choice, Noul, and Score questions against the JEV model.

    If `TYPESAFE_API_KEY` is missing or the JEV API is unreachable, returns
    `available=False` and NEVER manufactures a VERIFIED verdict.
    """
    settings = get_settings()
    try:
        import typesafe_sdk
        from typesafe_sdk import Choice, Noul, Score, TypeSafeClient

        sdk_ver = getattr(typesafe_sdk, "__version__", "0.7.6")
    except Exception as exc:
        return JEVRawVerificationResult(
            available=False,
            sdk_version="unavailable",
            model_requested=settings.jev_model,
            model_resolved=None,
            verdict_choice=None,
            verdict_confidence=None,
            verdict_probabilities=None,
            evidence_sufficient_prob=None,
            constraints_valid_prob=None,
            audit_readiness_score=None,
            usage=None,
            error_message=f"typesafe_sdk import failed: {exc}",
        )

    if client_override is None and not settings.has_typesafe_key:
        return JEVRawVerificationResult(
            available=False,
            sdk_version=sdk_ver,
            model_requested=settings.jev_model,
            model_resolved=None,
            verdict_choice=None,
            verdict_confidence=None,
            verdict_probabilities=None,
            evidence_sufficient_prob=None,
            constraints_valid_prob=None,
            audit_readiness_score=None,
            usage=None,
            error_message="TYPESAFE_API_KEY is not configured; independent JEV verification unavailable.",
        )

    state_payload = {
        "decision_id": packet.decision_id,
        "target_scope": packet.target_scope,
        "target_id": packet.target_id,
        "target_name": packet.target_name,
        "decision_type": packet.decision_type,
        "proposed_intervention": packet.proposed_intervention,
        "decision_justification": packet.decision_justification,
        "historical_evidence": packet.historical_evidence,
        "forecast_evidence": packet.forecast_evidence,
        "model_governance": packet.model_governance,
        "resilience_evidence": packet.resilience_evidence,
        "optimisation_evidence": packet.optimisation_evidence,
        "constraint_verification": packet.constraint_verification,
        "budget_and_scenario_assumptions": packet.budget_and_scenario_assumptions,
        "disclosures": {
            "synthetic_data": packet.synthetic_data_disclosure,
            "methodology": packet.methodology_disclosure,
            "assumptions": packet.assumption_disclosure,
        },
    }

    questions = {
        "verification_verdict": Choice(
            instructions=(
                "Independently audit this healthcare resource allocation decision evidence packet. "
                "Verify data provenance, ML model validation status (noting Model D is advisory-only), "
                "optimisation constraint feasibility, and transparent disclosure of synthetic data and "
                "hypothetical budget assumptions."
            ),
            criteria={
                "VERIFIED": "Evidence is complete, models are validated, constraints are feasible, and disclosures are explicit.",
                "REQUIRES_REVIEW": "Evidence is valid but involves high uncertainty, advisory-only signals, or policy trade-offs requiring human sign-off.",
                "INSUFFICIENT_EVIDENCE": "Key quantitative forecasts, resilience metrics, or constraint checks are missing.",
                "REJECTED": "Constraints are infeasible, unsupported claims are made, or evidence contradicts the proposed intervention.",
            },
        ),
        "evidence_and_disclosures_valid": Noul(
            instructions=(
                "Are the historical observations, validated ML metrics, and explicit synthetic/hypothetical "
                "disclosures properly represented without fabricated claims?"
            )
        ),
        "constraints_satisfied": Noul(
            instructions=(
                "If a quantitative optimisation allocation is attached, did independent constraint verification "
                "confirm feasibility (is_feasible == true)?"
            )
        ),
        "governance_rigor": Score(
            instructions="Rate the methodological and audit rigor of this decision packet.",
            criteria=[
                "Weak: missing validation, failed constraints, or unlabelled assumptions",
                "Moderate: partial evidence or advisory-only model reliance requiring review",
                "Strong: validated ML/HRI evidence, feasible constraints, and full disclosures",
            ],
        ),
    }

    try:
        if client_override is not None:
            response = client_override.system_one(
                state=json.loads(json.dumps(state_payload, default=str)),
                questions=questions,
                model=settings.jev_model,
            )
        else:
            client_kwargs: dict[str, Any] = {"api_key": settings.typesafe_api_key}
            if settings.typesafe_base_url:
                client_kwargs["base_url"] = settings.typesafe_base_url.rstrip("/").removesuffix("/v1")
            with TypeSafeClient(**client_kwargs) as client:
                response = client.system_one(
                    state=json.loads(json.dumps(state_payload, default=str)),
                    questions=questions,
                    model=settings.jev_model,
                )

        v_choice = response.choices["verification_verdict"]
        ev_noul = response.nouls["evidence_and_disclosures_valid"]
        cn_noul = response.nouls["constraints_satisfied"]
        gov_score = response.scores["governance_rigor"]

        usage_obj = getattr(response, "usage", None)
        usage_dict = (
            usage_obj.model_dump()
            if hasattr(usage_obj, "model_dump")
            else (dict(usage_obj) if isinstance(usage_obj, dict) else None)
        )

        return JEVRawVerificationResult(
            available=True,
            sdk_version=sdk_ver,
            model_requested=settings.jev_model,
            model_resolved=str(getattr(response, "model", settings.jev_model)),
            verdict_choice=str(v_choice.choice),
            verdict_confidence=float(getattr(v_choice, "confidence", 0.0)),
            verdict_probabilities=dict(getattr(v_choice, "probabilities", {}) or {}),
            evidence_sufficient_prob=float(ev_noul.noul),
            constraints_valid_prob=float(cn_noul.noul),
            audit_readiness_score=float(gov_score.score),
            usage=usage_dict,
            error_message=None,
        )
    except Exception as exc:
        logger.warning("TypeSafe JEV verification call failed: %s", exc)
        return JEVRawVerificationResult(
            available=False,
            sdk_version=sdk_ver,
            model_requested=settings.jev_model,
            model_resolved=None,
            verdict_choice=None,
            verdict_confidence=None,
            verdict_probabilities=None,
            evidence_sufficient_prob=None,
            constraints_valid_prob=None,
            audit_readiness_score=None,
            usage=None,
            error_message=f"TypeSafe JEV API request error: {exc}",
        )

