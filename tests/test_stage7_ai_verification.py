from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from src.ai.assistant import run_healthcare_assistant
from src.ai.tools import TOOL_REGISTRY, execute_registered_tool
from src.config import get_settings
from src.optimisation.allocation import solve_allocation_strategy
from src.optimisation.scenarios import build_dataset_country_problem
from src.optimisation.validation import ConstraintValidationReport
from src.verification.decision_verification import load_decision_audit_history, verify_and_log_decision
from src.verification.evidence import build_decision_evidence_packet


def test_all_15_required_tools_registered_and_executable() -> None:
    expected_tools = {
        "health_data_query",
        "capacity_analysis",
        "pandemic_recovery_analysis",
        "workforce_analysis",
        "spending_efficiency_analysis",
        "disease_trend_analysis",
        "forecast_health_strain",
        "forecast_elective_waits",
        "calculate_resilience",
        "explain_prediction",
        "optimise_resource_allocation",
        "run_scenario_simulation",
        "compare_allocation_strategies",
        "verify_decision",
        "generate_decision_report",
    }
    assert set(TOOL_REGISTRY.keys()) == expected_tools

    # Smoke-test deterministic execution on real dataset artefacts
    r1 = execute_registered_tool("capacity_analysis", {"country_or_iso3": "GBR", "top_n": 3})
    assert "highest_icu_pressure_systems" in r1 and len(r1["highest_icu_pressure_systems"]) == 3

    r2 = execute_registered_tool("forecast_health_strain", {"system_or_country": "GBR-R01"})
    assert r2["forecasts"][0]["system_code"] == "GBR-R01"

    r3 = execute_registered_tool("explain_prediction", {"system_identifier": "GBR-R01"})
    assert "local_shap_drivers" in r3

    r4 = execute_registered_tool("compare_allocation_strategies", {"scenario_id": "pandemic_surge"})
    assert len(r4["strategies"]) == 8


def test_jev_never_fabricates_verified_when_unavailable(tmp_path) -> None:
    prob = build_dataset_country_problem(total_budget=320.0)
    alloc = solve_allocation_strategy(prob, strategy="atkinson_equity")
    packet = build_decision_evidence_packet(
        target_id="GBR",
        decision_type="resource_allocation",
        proposed_intervention="Prioritise workforce and ICU headroom support in UK.",
        decision_justification="UK ranks #32 on 2024 Q4 CES HRI (36.83).",
        allocation_result=alloc,
        problem=prob,
    )
    audit_file = tmp_path / "audit.jsonl"
    # Even if TYPESAFE_API_KEY is unset or mocked unavailable, must NEVER return VERIFIED
    rec = verify_and_log_decision(packet, audit_log_path=audit_file)
    if not rec.jev_service_available:
        assert rec.verification_status == "VERIFICATION_UNAVAILABLE"
        assert rec.is_verified is False
    history = load_decision_audit_history(audit_log_path=audit_file)
    assert len(history) == 1
    assert history[0]["decision_id"] == packet.decision_id


def test_jev_typed_sdk_contract_and_constraint_guardrail(tmp_path) -> None:
    class MockTypeSafeClient:
        def __init__(self, verdict: str = "VERIFIED") -> None:
            self.verdict = verdict
            self.last_call: dict[str, Any] = {}

        def system_one(self, state: dict[str, Any], questions: dict[str, Any], model: str) -> Any:
            self.last_call = {"state": state, "questions": questions, "model": model}
            return SimpleNamespace(
                model=model,
                usage={"total_tokens": 142},
                choices={
                    "verification_verdict": SimpleNamespace(
                        choice=self.verdict,
                        confidence=0.93,
                        probabilities={"VERIFIED": 0.93, "REQUIRES_REVIEW": 0.05, "INSUFFICIENT_EVIDENCE": 0.01, "REJECTED": 0.01},
                    )
                },
                nouls={
                    "evidence_and_disclosures_valid": SimpleNamespace(noul=0.96),
                    "constraints_satisfied": SimpleNamespace(noul=0.98),
                },
                scores={
                    "governance_rigor": SimpleNamespace(score=0.91),
                },
            )

    prob = build_dataset_country_problem(total_budget=320.0)
    alloc = solve_allocation_strategy(prob, strategy="maximin")
    packet = build_decision_evidence_packet(
        target_id="GBR",
        decision_type="resource_allocation",
        proposed_intervention="Maximin resilience floor allocation for UK.",
        decision_justification="Raises minimum regional resilience under pandemic surge.",
        allocation_result=alloc,
        problem=prob,
    )
    mock_client = MockTypeSafeClient(verdict="VERIFIED")
    rec = verify_and_log_decision(packet, client_override=mock_client, audit_log_path=tmp_path / "jev.jsonl")
    assert rec.jev_service_available is True
    assert rec.verification_status == "VERIFIED"
    assert rec.is_verified is True
    assert mock_client.last_call["model"] == get_settings().jev_model
    assert set(mock_client.last_call["questions"].keys()) == {
        "verification_verdict",
        "evidence_and_disclosures_valid",
        "constraints_satisfied",
        "governance_rigor",
    }

    # Verify deterministic guardrail downgrades VERIFIED -> REJECTED if constraints failed
    broken_val = ConstraintValidationReport(
        is_feasible=False,
        budget_used=500.0,
        budget_limit=320.0,
        budget_residual=180.0,
        max_unit_cap_violation=0.0,
        max_unit_floor_violation=0.0,
        max_nonnegativity_violation=0.0,
        flow_share_used=0.3,
        flow_share_limit=0.45,
        flow_share_violation=0.0,
        details={},
    )
    broken_alloc = alloc.__class__(
        strategy=alloc.strategy,
        solver_status=alloc.solver_status,
        solver_success=False,
        solver_message="infeasible",
        objective_value=0.0,
        alloc_matrix=alloc.alloc_matrix,
        unit_table=alloc.unit_table,
        summary_metrics=alloc.summary_metrics,
        validation=broken_val,
    )
    bad_packet = build_decision_evidence_packet(
        target_id="GBR",
        decision_type="resource_allocation",
        proposed_intervention="Infeasible budget test.",
        decision_justification="Test guardrail.",
        allocation_result=broken_alloc,
        problem=prob,
    )
    rec2 = verify_and_log_decision(bad_packet, client_override=mock_client, audit_log_path=tmp_path / "jev.jsonl")
    assert rec2.verification_status == "REJECTED"
    assert rec2.is_verified is False


def test_groq_assistant_tool_orchestration_loop() -> None:
    class MockGroqCompletions:
        def __init__(self) -> None:
            self.calls = 0

        def create(self, **kwargs: Any) -> Any:
            self.calls += 1
            assert kwargs["model"] == get_settings().groq_model
            if self.calls == 1:
                tc = SimpleNamespace(
                    id="call_001",
                    function=SimpleNamespace(
                        name="calculate_resilience",
                        arguments=json.dumps({"target": "GBR"}),
                    ),
                )
                return SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[tc]))]
                )
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content="Based on the 2024 Q4 Healthcare Resilience Index tool output, the United Kingdom ranks #32 with a 3-pillar CES score of 36.83 (synthetic data).",
                            tool_calls=None,
                        )
                    )
                ]
            )

    mock_groq = SimpleNamespace(chat=SimpleNamespace(completions=MockGroqCompletions()))
    resp = run_healthcare_assistant("How does the UK rank on resilience?", client_override=mock_groq)
    assert resp.groq_available is True
    assert resp.model_used == "openai/gpt-oss-20b"
    assert len(resp.tool_calls_executed) == 1
    assert resp.tool_calls_executed[0]["tool_name"] == "calculate_resilience"
    assert "36.83" in resp.answer
