from __future__ import annotations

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

    md_path = settings.outputs_reports_dir / "board_executive_report.md"
    json_path = settings.outputs_reports_dir / "board_executive_report.json"
    assert md_path.exists() and md_path.stat().st_size > 400
    assert json_path.exists() and json_path.stat().st_size > 400

    api_resp = client.get("/api/reporting/board-report")
    assert api_resp.status_code == 200
    assert api_resp.json()["coverage"]["health_systems"] == 212


def test_frontend_spa_served_and_documentation_complete() -> None:
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "HealthResilience AI" in root_resp.text

    project_root = Path(__file__).resolve().parent.parent
    for doc in ["README.md", "MODEL_CARD.md", "JEV_INTEGRATION.md", "OPTIMISATION_METHODOLOGY.md", "PHASE_COMPLETION_REPORT.md"]:
        p = project_root / doc
        assert p.exists() and p.stat().st_size > 250, f"Missing or empty doc: {doc}"
