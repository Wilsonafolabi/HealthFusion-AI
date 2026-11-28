from __future__ import annotations

from fastapi.testclient import TestClient

from src.api.main import app
from src.scenarios.resource_sustainability import (
    compare_sustainability_scenarios,
    run_sustainability_allocation_comparison,
    run_sustainability_scenario,
)
from src.supply.inventory_analysis import validate_and_analyze_supply_csv

client = TestClient(app)


def test_supply_csv_validation_reconciliation_coverage_and_stockouts() -> None:
    csv_text = (
        "country_code,system_code,reporting_date,item_code,item_name,item_category,"
        "opening_stock,quantity_received,quantity_consumed,quantity_expired,quantity_damaged,"
        "closing_stock,reorder_level,average_daily_consumption,supplier_lead_time_days,unit_cost_usd,supplier_name\n"
        "GBR,GBR-R01,2024-12-31,MED-01,Ceftriaxone 1g,Antibiotics,500,200,450,10,5,235,300,15,20,12.5,MedSupply UK\n"
        "GBR,GBR-R02,2024-12-31,PPE-02,N95 Respirators,PPE,1000,0,980,15,5,0,250,40,14,1.8,SafeCare Ltd\n"
    )
    res = validate_and_analyze_supply_csv(csv_text, save_outputs=False)
    assert res["is_valid"] is True
    assert res["provenance"] == "USER_SUPPLIED_OPERATIONAL_DATA"
    assert res["summary"]["reconciled_rows_count"] == 2
    assert res["summary"]["items_below_reorder_count"] == 2
    assert res["summary"]["stockout_events_count"] == 1
    assert res["summary"]["stockout_rate_pct"] == 50.0


def test_supply_rejects_negative_inventory_and_missing_columns() -> None:
    bad_cols = "system_code,item_code\nGBR-R01,MED-01\n"
    res1 = validate_and_analyze_supply_csv(bad_cols, save_outputs=False)
    assert res1["is_valid"] is False

    neg_csv = (
        "country_code,system_code,reporting_date,item_code,item_name,item_category,"
        "opening_stock,quantity_received,quantity_consumed,quantity_expired,quantity_damaged,"
        "closing_stock,reorder_level,average_daily_consumption,supplier_lead_time_days,unit_cost_usd,supplier_name\n"
        "GBR,GBR-R01,2024-12-31,MED-01,Ceftriaxone 1g,Antibiotics,-50,200,100,0,0,50,100,10,14,12.5,MedSupply UK\n"
    )
    res2 = validate_and_analyze_supply_csv(neg_csv, save_outputs=False)
    assert res2["is_valid"] is False


def test_scenario_reproducibility_and_allocation_constraints() -> None:
    r1 = run_sustainability_scenario({"scenario_id": "improved_stock_rotation"}, save_outputs=False)
    r2 = run_sustainability_scenario({"scenario_id": "improved_stock_rotation"}, save_outputs=False)
    assert r1["outcomes"] == r2["outcomes"]
    assert "SIMULATED SCENARIO" in r1["simulation_banner"]

    cmp_res = compare_sustainability_scenarios(save_outputs=False)
    assert len(cmp_res["comparison_table"]) == 8

    alloc_res = run_sustainability_allocation_comparison(total_budget=320.0, min_allocation_per_unit=1.5, save_outputs=False)
    for row in alloc_res["strategy_comparison"]:
        assert row["is_feasible"] is True
        assert row["budget_used"] <= 320.0001

    resp = client.get("/api/templates/supply_inventory_template.csv")
    assert resp.status_code == 200
