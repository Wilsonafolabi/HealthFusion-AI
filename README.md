# HealthResilience AI ? Team Fusion

**End-to-End Predictive Healthcare Capacity, Workforce Resilience, Supply & Sustainability Intelligence, Constrained Resource Optimisation, and Decision Governance Platform.**

> **Synthetic Data Disclosure:** All performance, workforce, epidemiological, and spending values in the supplied dataset (`32` countries, `212` regional health systems, `2018 Q1 ? 2024 Q4`) are synthetic; do not cite as official government or WHO statistics.

## Final Challenge Coverage Matrix

| Challenge requirement | Evidence source | Implementation | Status |
|---|---|---|---|
| Capacity | Existing challenge dataset (`2018 Q1 ? 2024 Q4`) | Existing 5-track descriptive analytics, 2025 Q1 ML forecasts, 3-Pillar CES HRI, and constrained optimiser (`src/analytics/*`, `src/ml/*`, `src/resilience/*`, `src/optimisation/*`) | Implemented and tested |
| Supply availability | Operational inventory upload (`data/templates/supply_inventory_template.csv`) / scenarios & 2024 Q4 capacity proxies | Module A (`src/supply/inventory_analysis.py`, `SupplyAvailabilityPage.tsx`) | Implemented, awaiting real data |
| Procurement | Purchase records (`data/templates/procurement_template.csv`) | Module B1 (`src/procurement/procurement_analysis.py`, `ProcurementWastePage.tsx`) | Implemented, awaiting real data |
| Wastage | Waste records (`data/templates/waste_tracking_template.csv`) | Module B2 (`src/waste/waste_analysis.py`, `ProcurementWastePage.tsx`) | Implemented, awaiting real data |
| Environmental impact | Energy, water, waste and emission-factor records (`data/templates/environmental_metrics_template.csv`) | Module C (`src/environmental/environmental_analysis.py`, `EnvironmentalImpactPage.tsx`) | Implemented, awaiting real data |
| Resource sustainability scenarios | Administrator hypothetical parameters (`src/scenarios/resource_sustainability.py`) | Module D (`SustainabilityScenariosPage.tsx` + constrained allocation extension) | Scenario simulation only |

## Quickstart & PowerShell Automation
- Setup directories & verify environment: `.\scripts\setup_challenge_gap_modules.ps1`
- Run automated tests: `.\scripts\test_challenge_gap_modules.ps1`
- Run scenario simulation outputs: `.\scripts\run_scenario_analysis.ps1`
- Launch web platform: `.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000`

## Local frontend demo (Linux/macOS)

Run both services from the repository root. The frontend uses the API on port 8000; without it, workspace pages cannot load their data. The landing atlas includes a bundled snapshot of the synthetic 2024 Q4 case-study tables.

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```
