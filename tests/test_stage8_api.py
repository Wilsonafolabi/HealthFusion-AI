from __future__ import annotations

from fastapi.testclient import TestClient

from src.api.main import app

client = TestClient(app)


def test_health_and_overview_endpoints() -> None:
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    h_data = r_health.json()
    assert h_data["status"] == "ok"
    assert h_data["registered_tools_count"] == 15

    r_ov = client.get("/api/overview")
    assert r_ov.status_code == 200
    ov = r_ov.json()
    assert ov["kpis"]["countries_count"] == 32
    assert ov["kpis"]["systems_count"] == 212
    assert "synthetic" in ov["disclosures"]["synthetic_data"].lower()


def test_descriptive_analytics_and_ml_endpoints() -> None:
    for ep in (
        "/api/analytics/capacity",
        "/api/analytics/workforce",
        "/api/analytics/spending",
        "/api/analytics/disease",
        "/api/ml/overview",
        "/api/resilience",
        "/api/workbench/defaults",
    ):
        resp = client.get(ep)
        assert resp.status_code == 200, f"Failed endpoint {ep}: {resp.text}"

    r_sys = client.get("/api/ml/system/GBR-R01")
    assert r_sys.status_code == 200
    s_data = r_sys.json()
    assert s_data["system_code"] == "GBR-R01"
    assert "local_shap_drivers" in s_data


def test_workbench_optimise_and_human_decision_endpoints() -> None:
    r_opt = client.post(
        "/api/workbench/optimise",
        json={
            "scope": "country_systems",
            "country_iso3": "GBR",
            "strategy": "maximin",
            "scenario_id": "pandemic_surge",
            "total_budget": 120.0,
            "min_allocation_per_unit": 1.0,
        },
    )
    assert r_opt.status_code == 200
    opt = r_opt.json()
    assert opt["constraint_validation"]["is_feasible"] is True
    assert len(opt["unit_allocations"]) > 0
    assert len(opt["strategy_comparison"]) >= 5

    r_hum = client.post(
        "/api/workbench/human-decision",
        json={
            "decision_id": "DEC-TEST0001",
            "administrator_name": "Chief Medical Operations Officer",
            "human_status": "APPROVED_BY_ADMINISTRATOR",
            "notes": "Approved subject to quarterly workforce review.",
        },
    )
    assert r_hum.status_code == 200
    assert r_hum.json()["human_status"] == "APPROVED_BY_ADMINISTRATOR"
