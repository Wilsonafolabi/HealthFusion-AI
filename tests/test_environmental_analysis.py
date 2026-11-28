from __future__ import annotations

from src.environmental.environmental_analysis import validate_and_analyze_environmental_csv


def test_environmental_emissions_partial_footprint_and_intensities() -> None:
    csv_text = (
        "system_code,reporting_period,electricity_consumption_kwh,fuel_consumption_litres,water_consumption_m3,"
        "clinical_waste_kg,general_waste_kg,recycled_waste_kg,patient_activity,hospital_activity,"
        "emission_factor_electricity,emission_factor_fuel,emission_factor_waste,emission_factor_source\n"
        "GBR-R01,2024-Q4,100000,5000,2500,1200,3800,2500,10000,4500,0.20,2.68,,DEFRA 2024 UK GHG Factors\n"
    )
    res = validate_and_analyze_environmental_csv(csv_text, save_outputs=False)
    assert res["is_valid"] is True
    # Electricity: 100000 * 0.20 = 20000; Fuel: 5000 * 2.68 = 13400; Waste omitted because factor is null
    assert res["summary"]["electricity_emissions_kgco2e"] == 20000.0
    assert res["summary"]["fuel_emissions_kgco2e"] == 13400.0
    assert res["summary"]["waste_emissions_kgco2e"] == 0.0
    assert res["summary"]["total_measured_operational_emissions_kgco2e"] == 33400.0
    # Recycling rate: 2500 / (1200 + 3800 + 2500) = 33.33%
    assert res["summary"]["overall_recycling_rate_pct"] == 33.33
    assert "NOT a complete hospital" in res["summary"]["footprint_boundary_statement"]
