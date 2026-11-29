from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd

from src.ai.assistant import run_healthcare_assistant
from fastapi.testclient import TestClient
from src.api.intelligence_hub import FeasibilityCheckRequest, run_intervention_feasibility_verification
from src.api.main import app
from src.config import get_settings
from src.ml.drift import build_or_load_reference_distributions, evaluate_model_drift
from src.ml.features import build_annual_workforce_ml_dataset, build_quarterly_ml_dataset
from src.verification.audit_store import get_linked_decision_bundle, query_audit_events, record_audit_event
from src.verification.decision_verification import verify_and_log_decision
from src.verification.evidence import build_decision_evidence_packet


def _make_mock_jev_client(verdict: str = "VERIFIED") -> Any:
    class MockTypeSafeClient:
        def __init__(self) -> None:
            self.called = False
            self.last_state: dict[str, Any] = {}
            self.last_model: str = ""

        def system_one(self, state: dict[str, Any], questions: dict[str, Any], model: str) -> Any:
            self.called = True
            self.last_state = state
            self.last_model = model
            return SimpleNamespace(
                model=model,
                usage={"total_tokens": 110},
                choices={
                    "verification_verdict": SimpleNamespace(
                        choice=verdict,
                        confidence=0.94,
                        probabilities={
                            "VERIFIED": 0.94 if verdict == "VERIFIED" else 0.02,
                            "REQUIRES_REVIEW": 0.04,
                            "INSUFFICIENT_EVIDENCE": 0.01,
                            "REJECTED": 0.94 if verdict == "REJECTED" else 0.01,
                        },
                    )
                },
                nouls={
                    "evidence_and_disclosures_valid": SimpleNamespace(noul=0.97),
                    "constraints_satisfied": SimpleNamespace(noul=0.95),
                },
                scores={
                    "governance_rigor": SimpleNamespace(score=0.92),
                },
            )

    return MockTypeSafeClient()


def test_jev_genuinely_called_during_intervention_verification() -> None:
    mock_jev = _make_mock_jev_client(verdict="VERIFIED")
    req = FeasibilityCheckRequest(
        target_code="GBR-R01",
        proposed_budget=280.0,
        global_budget_cap=320.0,
        capacity_pillar_share=0.35,
        workforce_pillar_share=0.35,
        flow_pillar_share=0.30,
        staff_fte_added=36,
        icu_beds_added=25,
        implementation_lead_days=14,
    )
    res = run_intervention_feasibility_verification(req, client_override=mock_jev)
    assert mock_jev.called is True
    assert mock_jev.last_model == get_settings().jev_model
    assert "GBR-R01" in mock_jev.last_state["proposed_intervention"]
    assert mock_jev.last_state["constraint_verification"]["is_feasible"] is True
    assert res["is_feasible"] is True
    assert res["verification_status"] == "VERIFIED"
    assert res["is_verified"] is True
    assert len(res["evidence_sha256"]) == 64


def test_failed_feasibility_checks_cannot_be_verified() -> None:
    # Even if JEV responds VERIFIED, deterministic guardrail MUST reject failed mandatory checks
    mock_jev = _make_mock_jev_client(verdict="VERIFIED")
    bad_req = FeasibilityCheckRequest(
        target_code="GBR-R01",
        proposed_budget=450.0,      # Exceeds 320.0 cap
        global_budget_cap=320.0,
        capacity_pillar_share=0.20,
        workforce_pillar_share=0.20,
        flow_pillar_share=0.60,     # Exceeds 0.45 cap
        staff_fte_added=10,
        icu_beds_added=25,          # 0.40 FTE/bed < 1.20 mandatory floor
        implementation_lead_days=45, # Exceeds 30 days
    )
    res = run_intervention_feasibility_verification(bad_req, client_override=mock_jev)
    assert mock_jev.called is True
    assert res["is_feasible"] is False
    assert res["is_verified"] is False
    assert res["verification_status"] == "REJECTED"
    failed_names = {c["check"] for c in res["failed_checks"]}
    assert {"budget_ceiling", "flow_pillar_share_cap", "clinical_staffing_ratio", "mobilisation_lead_time"} <= failed_names


def test_psi_changes_when_recent_feature_distribution_changes(tmp_path) -> None:
    ref_file = tmp_path / "ref.json"
    build_or_load_reference_distributions(reference_path=ref_file, force_rebuild=True)

    q_live = build_quarterly_ml_dataset().live_inference.copy()
    a_live = build_annual_workforce_ml_dataset().live_inference.copy()

    baseline_drift = evaluate_model_drift(
        recent_quarterly_df=q_live,
        recent_annual_df=a_live,
        reference_path=ref_file,
    )
    psi_a_before = next(m["psi"] for m in baseline_drift["models"] if m["model_id"] == "model_a_icu_occupancy")
    assert psi_a_before is not None

    # Introduce severe distribution shift into recent quarterly features
    shifted_q = q_live.copy()
    shifted_q["icu_occupancy_pct"] = np.clip(shifted_q["icu_occupancy_pct"] + 22.0, 0.0, 100.0)
    shifted_q["elective_wait_weeks"] = shifted_q["elective_wait_weeks"] * 2.1
    shifted_q["respiratory_illness_pct"] = shifted_q["respiratory_illness_pct"] + 15.0

    shifted_drift = evaluate_model_drift(
        recent_quarterly_df=shifted_q,
        recent_annual_df=a_live,
        reference_path=ref_file,
    )
    psi_a_after = next(m["psi"] for m in shifted_drift["models"] if m["model_id"] == "model_a_icu_occupancy")
    assert psi_a_after is not None
    assert psi_a_after > psi_a_before


def test_insufficient_monitoring_data_produces_unavailable_status(tmp_path) -> None:
    ref_file = tmp_path / "ref.json"
    build_or_load_reference_distributions(reference_path=ref_file, force_rebuild=True)

    tiny_q = build_quarterly_ml_dataset().live_inference.head(5).copy()
    empty_a = pd.DataFrame()

    drift = evaluate_model_drift(
        recent_quarterly_df=tiny_q,
        recent_annual_df=empty_a,
        reference_path=ref_file,
    )
    for m in drift["models"]:
        assert m["monitoring_available"] is False
        assert m["psi"] is None
        assert m["drift_severity"] == "Insufficient Data"
        assert m["auto_retrain_triggered"] is False


def test_audit_records_survive_restarts_and_link_decision_ids(tmp_path) -> None:
    db_file = tmp_path / "restart_audit.db"
    jsonl_file = tmp_path / "restart_audit.jsonl"

    packet = build_decision_evidence_packet(
        target_id="GBR",
        decision_type="resource_allocation",
        proposed_intervention="Stage UK regional surge buffer.",
        decision_justification="Persistent audit & linkage test.",
    )
    mock_jev = _make_mock_jev_client(verdict="VERIFIED")
    ver_rec = verify_and_log_decision(
        packet,
        client_override=mock_jev,
        audit_log_path=jsonl_file,
        audit_db_path=db_file,
    )

    # Link an AI recommendation and a human approval to the same decision_id
    record_audit_event(
        decision_id="REC-TEST0001",
        linked_decision_id=packet.decision_id,
        record_type="ai_recommendation",
        responsible_actor="Assistant:test",
        verification_status="ADVISORY_RECOMMENDATION_LOGGED",
        is_verified=False,
        jev_service_available=False,
        input_references={"query": "Verify UK surge allocation", "api_key": "sk-secret-should-redact"},
        output_summary={"summary": "Recommended UK surge allocation"},
        full_record={"decision_id": "REC-TEST0001"},
        db_path=db_file,
    )
    record_audit_event(
        decision_id=f"HUM-{packet.decision_id}",
        linked_decision_id=packet.decision_id,
        record_type="human_decision",
        responsible_actor="Clinical Operations Lead",
        verification_status="APPROVED_BY_ADMINISTRATOR",
        is_verified=True,
        jev_service_available=False,
        input_references={"decision_id": packet.decision_id},
        output_summary={"status": "APPROVED_BY_ADMINISTRATOR"},
        full_record={"approved": True},
        db_path=db_file,
    )

    # Simulate fresh process read directly from disk SQLite file
    events = query_audit_events(decision_id=packet.decision_id, db_path=db_file)
    assert len(events) == 3

    bundle = get_linked_decision_bundle(packet.decision_id, db_path=db_file)
    assert bundle["primary_verification_status"] == "VERIFIED"
    assert bundle["is_verified"] is True
    assert len(bundle["jev_verdicts"]) == 1
    assert len(bundle["ai_recommendations_and_tools"]) == 1
    assert len(bundle["human_decisions"]) == 1
    assert bundle["jev_verdicts"][0]["evidence_sha256"] == ver_rec.evidence_sha256
    # Verify secret redaction
    rec_ev = bundle["ai_recommendations_and_tools"][0]
    assert rec_ev["input_references"]["api_key"] == "[REDACTED]"


def test_audit_reports_and_drift_endpoints_return_persistent_records() -> None:
    client = TestClient(app)
    drift_res = client.get("/api/intelligence/model-drift")
    assert drift_res.status_code == 200
    drift_body = drift_res.json()
    assert drift_body["auto_retrain_enabled"] is False
    assert len(drift_body["models"]) == 4
    for m in drift_body["models"]:
        assert "psi" in m
        assert "drift_severity" in m
        assert "monitored_at_utc" in m

    audit_res = client.get("/api/intelligence/audit-reports")
    assert audit_res.status_code == 200
    audit_body = audit_res.json()
    assert "dossiers" in audit_body
    assert audit_body["total_persisted_events"] >= 1



def test_executive_report_endpoint_post_and_get() -> None:
    client = TestClient(app)
    r_post = client.post("/api/intelligence/executive-report", json={"audience": "Board", "focus": "Surge & Supply"})
    assert r_post.status_code == 200
    body = r_post.json()
    assert "report_markdown" in body and len(body["report_markdown"]) > 50

    r_get = client.get("/api/intelligence/executive-report")
    assert r_get.status_code == 200
