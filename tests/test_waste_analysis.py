from __future__ import annotations

from src.waste.waste_analysis import validate_and_analyze_waste_csv


def test_waste_rate_financial_waste_and_double_counting_guard() -> None:
    csv_text = (
        "system_code,reporting_date,item_code,item_category,quantity_purchased,quantity_consumed,"
        "quantity_expired,quantity_damaged,quantity_discarded,unit_cost_usd,waste_reason,disposal_method\n"
        "GBR-R01,2024-12-31,MED-01,Antibiotics,1000,850,40,10,50,20.0,Expired and damaged duplicate log,Incineration\n"
    )
    res = validate_and_analyze_waste_csv(csv_text, save_outputs=False)
    assert res["is_valid"] is True
    # Double-counting guard prevents counting 50 twice -> waste_quantity = 40 + 10 = 50
    assert res["validation"]["double_counted_rows_guarded"] == 1
    assert res["summary"]["total_waste_quantity"] == 50.0
    assert res["summary"]["overall_waste_rate_pct"] == 5.0
    assert res["summary"]["total_financial_waste_usd"] == 1000.0
    assert res["summary"]["overall_consumption_utilisation_pct"] == 85.0
