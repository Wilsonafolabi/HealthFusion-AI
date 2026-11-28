from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from src.config import get_settings
from src.environmental.environmental_analysis import (
    get_environmental_status,
    validate_and_analyze_environmental_csv,
)
from src.procurement.procurement_analysis import (
    get_procurement_status,
    validate_and_analyze_procurement_csv,
)
from src.scenarios.resource_sustainability import (
    DEFAULT_SCENARIO_PARAMS,
    SCENARIO_PRESETS,
    compare_sustainability_scenarios,
    run_sustainability_allocation_comparison,
    run_sustainability_scenario,
)
from src.supply.inventory_analysis import (
    get_supply_status,
    validate_and_analyze_supply_csv,
)
from src.verification.operational_governance import verify_operational_sustainability_decision
from src.waste.waste_analysis import (
    get_waste_status,
    validate_and_analyze_waste_csv,
)

challenge_gap_router = APIRouter(prefix="/api", tags=["Challenge Gap Modules"])


class CsvUploadPayload(BaseModel):
    filename: str = "uploaded.csv"
    csv_content: str


class SustainabilityScenarioPayload(BaseModel):
    scenario_id: str = "existing_procurement_approach"
    available_supply_budget_usd: float = 350000.0
    opening_inventory_units: float = 3000.0
    expected_daily_demand_units: float = 110.0
    horizon_days: int = 90
    supplier_lead_time_days: float = 21.0
    reorder_threshold_units: float = 2200.0
    procurement_quantity_units: float = 10500.0
    unit_cost_usd: float = 25.0
    expected_expiry_pct: float = 6.5
    expected_damage_pct: float = 2.5
    recycling_rate_pct: float = 18.0
    hypothetical_intervention_cost_usd: float = 0.0
    hypothetical_intervention_effectiveness_pct: float = 0.0


class SustainabilityAllocationPayload(BaseModel):
    total_budget: float = 320.0
    min_allocation_per_unit: float = 1.5
    max_allocation_per_unit: float = 35.0
    user_weights: dict[str, float] = Field(default_factory=lambda: {"supply": 0.4, "demand": 0.35, "waste": 0.25})


class OperationalVerifyPayload(BaseModel):
    target_id: str = "GBR"
    proposed_intervention: str
    decision_justification: str
    strategy: str = "supply_priority"
    scenario_id: str = "improved_inventory_monitoring"
    total_budget: float = 320.0


ALLOWED_TEMPLATES = {
    "supply_inventory_template.csv",
    "procurement_template.csv",
    "waste_tracking_template.csv",
    "environmental_metrics_template.csv",
}


@challenge_gap_router.get("/templates/{template_name}")
def download_template(template_name: str):
    if template_name not in ALLOWED_TEMPLATES:
        raise HTTPException(status_code=404, detail="Template not found")
    settings = get_settings()
    tpath = settings.project_root / "data" / "templates" / template_name
    if not tpath.exists():
        raise HTTPException(status_code=404, detail="Template file missing on disk")
    return FileResponse(path=str(tpath), media_type="text/csv", filename=template_name)



SAMPLE_CSV_DATA: dict[str, str] = {
    "supply_inventory_template.csv": """country_code,system_code,reporting_date,item_code,item_name,item_category,opening_stock,quantity_received,quantity_consumed,quantity_expired,quantity_damaged,closing_stock,reorder_level,average_daily_consumption,supplier_lead_time_days,unit_cost_usd,supplier_name
GBR,GBR-R01,2024-11-01,MED-001,Meropenem 1g IV Vial,Antimicrobials,1200,800,1350,45,15,590,750,55,14,18.50,MedSupply UK
GBR,GBR-R02,2024-11-01,PPE-014,N95 Surgical Respirator Box,PPE & Consumables,4500,3000,4800,0,60,2640,2000,160,7,24.00,SafeCare Logistics
FRA,FRA-R01,2024-11-01,INS-009,Insulin Glargine Pen,Cold-Chain Biologics,900,400,1220,65,15,0,450,42,12,32.00,BioCold Europe
DEU,DEU-R01,2024-11-01,SRG-022,Sterile Sutures Kit,Surgical Supplies,2200,1500,1950,20,10,1720,1200,65,9,14.20,MediTech GmbH
GBR,GBR-R01,2024-12-01,MED-001,Meropenem 1g IV Vial,Antimicrobials,590,1400,1280,25,10,675,750,52,14,18.50,MedSupply UK
""",
    "procurement_template.csv": """purchase_order_id,system_code,order_date,item_code,item_category,quantity_ordered,quantity_received,unit_price_usd,total_order_value_usd,supplier_name,expected_delivery_date,actual_delivery_date
PO-2024-101,GBR-R01,2024-10-05,MED-001,Antimicrobials,1000,920,18.50,18500.00,MedSupply UK,2024-10-19,2024-10-23
PO-2024-102,GBR-R02,2024-10-12,PPE-014,PPE & Consumables,3000,3000,24.00,72000.00,SafeCare Logistics,2024-10-19,2024-10-18
PO-2024-103,FRA-R01,2024-11-02,INS-009,Cold-Chain Biologics,600,510,32.00,19200.00,BioCold Europe,2024-11-14,2024-11-19
PO-2024-104,DEU-R01,2024-11-10,SRG-022,Surgical Supplies,1500,1500,14.20,21300.00,MediTech GmbH,2024-11-19,2024-11-19
""",
    "waste_tracking_template.csv": """system_code,reporting_date,item_code,item_category,quantity_purchased,quantity_consumed,quantity_expired,quantity_damaged,quantity_discarded,unit_cost_usd,waste_reason,disposal_method
GBR-R01,2024-11-30,MED-001,Antimicrobials,1600,1350,45,15,10,18.50,Shelf-life expiry & vial breakage,Autoclave & Incineration
FRA-R01,2024-11-30,INS-009,Cold-Chain Biologics,1400,1220,65,15,12,32.00,Cold-chain excursion,Hazardous Pharma Disposal
GBR-R02,2024-11-30,PPE-014,PPE & Consumables,5200,4800,0,60,25,24.00,Damaged outer cartons,Recycled Packaging Stream
DEU-R01,2024-11-30,SRG-022,Surgical Supplies,2200,1950,20,10,8,14.20,Opened sterile tray unused,Regulated Medical Waste
""",
    "environmental_metrics_template.csv": """system_code,reporting_period,electricity_consumption_kwh,fuel_consumption_litres,water_consumption_m3,clinical_waste_kg,general_waste_kg,recycled_waste_kg,patient_activity,hospital_activity,emission_factor_electricity,emission_factor_fuel,emission_factor_waste,emission_factor_source
GBR-R01,2024-Q3,420000,18500,9800,14200,26500,11800,38500,14200,0.207,2.68,0.46,UK DESNZ 2024 Conversion Factors
GBR-R01,2024-Q4,405000,17200,9400,13100,24800,13600,39200,14600,0.207,2.68,0.46,UK DESNZ 2024 Conversion Factors
FRA-R01,2024-Q4,365000,14000,8900,11900,22100,14200,34800,12900,0.056,2.68,0.46,ADEME Base Carbone 2024
DEU-R01,2024-Q4,450000,19800,10400,15400,27900,15800,41200,15500,0.380,2.68,0.46,UBA Germany Grid Factors 2024
""",
}


@challenge_gap_router.get("/sample-data/{template_name}")
def get_sample_csv_data(template_name: str) -> dict[str, str]:
    if template_name not in SAMPLE_CSV_DATA:
        raise HTTPException(status_code=404, detail="Sample dataset not found")
    return {
        "filename": f"sample_{template_name}",
        "csv_content": SAMPLE_CSV_DATA[template_name],
    }


@challenge_gap_router.get("/supply/status")
def api_supply_status() -> dict[str, Any]:
    return get_supply_status()


@challenge_gap_router.post("/supply/upload")
def api_supply_upload(payload: CsvUploadPayload) -> dict[str, Any]:
    return validate_and_analyze_supply_csv(
        csv_source=payload.csv_content,
        source_filename=payload.filename,
        save_outputs=True,
    )


@challenge_gap_router.get("/procurement/status")
def api_procurement_status() -> dict[str, Any]:
    return get_procurement_status()


@challenge_gap_router.post("/procurement/upload")
def api_procurement_upload(payload: CsvUploadPayload) -> dict[str, Any]:
    return validate_and_analyze_procurement_csv(
        csv_source=payload.csv_content,
        source_filename=payload.filename,
        save_outputs=True,
    )


@challenge_gap_router.get("/waste/status")
def api_waste_status() -> dict[str, Any]:
    return get_waste_status()


@challenge_gap_router.post("/waste/upload")
def api_waste_upload(payload: CsvUploadPayload) -> dict[str, Any]:
    return validate_and_analyze_waste_csv(
        csv_source=payload.csv_content,
        source_filename=payload.filename,
        save_outputs=True,
    )


@challenge_gap_router.get("/environmental/status")
def api_environmental_status() -> dict[str, Any]:
    return get_environmental_status()


@challenge_gap_router.post("/environmental/upload")
def api_environmental_upload(payload: CsvUploadPayload) -> dict[str, Any]:
    return validate_and_analyze_environmental_csv(
        csv_source=payload.csv_content,
        source_filename=payload.filename,
        save_outputs=True,
    )


@challenge_gap_router.get("/scenarios/presets")
def api_scenario_presets() -> dict[str, Any]:
    return {
        "presets": SCENARIO_PRESETS,
        "default_params": DEFAULT_SCENARIO_PARAMS,
        "default_comparison": compare_sustainability_scenarios(save_outputs=False),
        "default_allocation": run_sustainability_allocation_comparison(save_outputs=False),
    }


@challenge_gap_router.post("/scenarios/simulate")
def api_scenario_simulate(payload: SustainabilityScenarioPayload) -> dict[str, Any]:
    params = payload.model_dump()
    single = run_sustainability_scenario(params, save_outputs=True)
    comparison = compare_sustainability_scenarios(base_params=params, save_outputs=True)
    return {
        "active_scenario": single,
        "comparison": comparison,
    }


@challenge_gap_router.post("/scenarios/compare-allocation")
def api_scenario_compare_allocation(payload: SustainabilityAllocationPayload) -> dict[str, Any]:
    return run_sustainability_allocation_comparison(
        total_budget=payload.total_budget,
        min_allocation_per_unit=payload.min_allocation_per_unit,
        max_allocation_per_unit=payload.max_allocation_per_unit,
        user_weights=payload.user_weights,
        save_outputs=True,
    )


@challenge_gap_router.post("/workbench/verify-operational")
def api_verify_operational(payload: OperationalVerifyPayload) -> dict[str, Any]:
    return verify_operational_sustainability_decision(
        target_id=payload.target_id,
        proposed_intervention=payload.proposed_intervention,
        decision_justification=payload.decision_justification,
        strategy=payload.strategy,
        scenario_id=payload.scenario_id,
        total_budget=payload.total_budget,
    )
