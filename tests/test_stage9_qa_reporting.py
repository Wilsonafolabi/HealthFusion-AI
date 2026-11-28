from __future__ import annotations

import json
from pathlib import Path
from fastapi.testclient import TestClient

from src.api.main import app
from src.config import get_settings
from src.reporting.board_report import generate_board_executive_report

client = TestClient(app)


def test_board_executive_report_generation_and_api() -> None:
    settings = get_settings()
    rep = generate_board_executive_report(save_outputs=True)
    assert rep["coverage"]["countries"] == 32
    assert rep["coverage"]["health_systems"] == 212
    assert "synthetic" in rep["disclosures"]["synthetic_data"].lower()
    assert "hypothetical" in rep["disclosures"]["optimisation_assumptions"].lower()
    assert "official who ranking" in rep["disclosures"]["hri_methodology"].lower()
    assert len(rep["headline_findings"]) == 5
    assert all(item["evidence"] and item["recommendation"] for item in rep["headline_findings"])
    assert len(rep["method_notes"]) >= 4
    assert len(rep["figures"]) == 5
    assert "no inventory" in rep["headline_findings"][-1]["evidence"].lower()
    model_d = rep["ml_model_governance"]["model_d_workforce_burnout"]
    assert model_d["selected_model"] == "LightGBM"
    assert model_d["deployment_status"] == "persistence_preferred_advisory_only"
    assert "only 4 positive test cases" in rep["markdown_report"]
    assert "RMSE 8.9635 vs persistence RMSE 5.3223" in rep["markdown_report"]
    assert "Analysis Figures" in rep["markdown_report"]
    assert "Supply, procurement, waste, and environmental impact" in rep["markdown_report"]

    md_path = settings.outputs_reports_dir / "board_executive_report.md"
    json_path = settings.outputs_reports_dir / "board_executive_report.json"
    assert md_path.exists() and md_path.stat().st_size > 400
    assert json_path.exists() and json_path.stat().st_size > 400
    saved_report = json.loads(json_path.read_text(encoding="utf-8"))
    saved_model_d = saved_report["ml_model_governance"]["model_d_workforce_burnout"]
    assert saved_model_d["selected_model"] == "LightGBM"
    assert saved_model_d["deployment_status"] == "persistence_preferred_advisory_only"

    api_resp = client.get("/api/reporting/board-report")
    assert api_resp.status_code == 200
    assert api_resp.json()["coverage"]["health_systems"] == 212
    assert len(api_resp.json()["headline_findings"]) == 5


def test_frontend_spa_served_and_documentation_complete() -> None:
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "HealthResilience AI" in root_resp.text

    project_root = Path(__file__).resolve().parent.parent
    for doc in ["README.md", "MODEL_CARD.md", "JEV_INTEGRATION.md", "OPTIMISATION_METHODOLOGY.md", "PHASE_COMPLETION_REPORT.md"]:
        p = project_root / doc
        assert p.exists() and p.stat().st_size > 250, f"Missing or empty doc: {doc}"
