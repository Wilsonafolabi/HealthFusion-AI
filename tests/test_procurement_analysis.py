from __future__ import annotations

from src.procurement.procurement_analysis import validate_and_analyze_procurement_csv


def test_procurement_calculations_delays_and_concentration() -> None:
    csv_text = (
        "purchase_order_id,system_code,order_date,item_code,item_category,quantity_ordered,quantity_received,"
        "unit_price_usd,total_order_value_usd,supplier_name,expected_delivery_date,actual_delivery_date\n"
        "PO-101,GBR-R01,2024-10-01,MED-01,Antibiotics,1000,900,10.0,10000.0,AlphaPharma,2024-10-10,2024-10-14\n"
        "PO-102,GBR-R01,2024-11-01,MED-01,Antibiotics,500,500,12.0,6000.0,BetaMed,2024-11-10,2024-11-08\n"
    )
    res = validate_and_analyze_procurement_csv(csv_text, save_outputs=False)
    assert res["is_valid"] is True
    assert res["summary"]["total_expenditure_usd"] == 16000.0
    assert res["summary"]["total_unfulfilled_quantity"] == 100.0
    assert res["summary"]["mean_delivery_delay_days"] == 1.0
    assert res["summary"]["on_time_delivery_rate_pct"] == 50.0
    assert res["summary"]["supplier_concentration_hhi"] > 5000.0
