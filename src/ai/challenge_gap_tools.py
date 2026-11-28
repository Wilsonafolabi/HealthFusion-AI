from __future__ import annotations

from typing import Any

from src.environmental.environmental_analysis import get_environmental_status
from src.procurement.procurement_analysis import get_procurement_status
from src.scenarios.resource_sustainability import (
    compare_sustainability_scenarios,
    run_sustainability_allocation_comparison,
    run_sustainability_scenario,
)
from src.supply.inventory_analysis import get_supply_status
from src.waste.waste_analysis import get_waste_status

CHALLENGE_GAP_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "supply_availability_analysis",
            "description": (
                "Inspect medical supply availability status, uploaded inventory reconciliation, stock coverage days, "
                "reorder alerts, stockouts (only if user-supplied records exist), and indirect 2024 Q4 capacity proxies."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "procurement_analysis",
            "description": (
                "Inspect purchase-order procurement expenditure, ordered vs received fill rates, delivery delays, "
                "and supplier concentration if user-supplied procurement records exist; otherwise reports unavailable state."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "waste_analysis",
            "description": (
                "Inspect clinical and inventory waste quantities, waste rates, financial waste value, and consumption "
                "utilisation if user-supplied waste tracking records exist; otherwise reports unavailable state."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "environmental_impact_analysis",
            "description": (
                "Inspect hospital electricity, fuel, water, recycling rate, and partial operational emissions where "
                "documented emission factors exist; explicitly distinguishes included vs excluded emissions sources."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "sustainability_scenario_simulation",
            "description": (
                "Run or compare hypothetical supply, procurement, and waste-reduction scenarios "
                "(existing_procurement_approach, improved_inventory_monitoring, earlier_reorder_thresholds, "
                "reduced_over_procurement, improved_stock_rotation, reduced_expiry_and_damage, "
                "alternative_supplier_lead_times, improved_waste_segregation_recycling)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "scenario_id": {"type": "string"},
                    "compare_all": {"type": "boolean"},
                    "total_budget": {"type": "number"},
                },
                "required": [],
            },
        },
    },
]


def execute_challenge_gap_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any] | None:
    args = arguments or {}
    if tool_name == "supply_availability_analysis":
        return get_supply_status()
    if tool_name == "procurement_analysis":
        return get_procurement_status()
    if tool_name == "waste_analysis":
        return get_waste_status()
    if tool_name == "environmental_impact_analysis":
        return get_environmental_status()
    if tool_name == "sustainability_scenario_simulation":
        if args.get("compare_all", True):
            cmp_res = compare_sustainability_scenarios(save_outputs=False)
            alloc_res = run_sustainability_allocation_comparison(
                total_budget=float(args.get("total_budget", 320.0)),
                save_outputs=False,
            )
            return {
                "scenario_comparison": cmp_res["comparison_table"],
                "allocation_comparison": alloc_res["strategy_comparison"],
                "simulation_banner": cmp_res["simulation_banner"],
                "input_data_provenance": alloc_res["input_data_provenance"],
            }
        return run_sustainability_scenario({"scenario_id": args.get("scenario_id", "existing_procurement_approach")})
    return None
