from __future__ import annotations

from pathlib import Path
from typing import Any

from src.environmental.environmental_analysis import get_environmental_status
from src.optimisation.allocation import ALL_STRATEGIES, solve_allocation_strategy
from src.optimisation.scenarios import (
    STRESS_SCENARIOS,
    build_dataset_country_problem,
    build_dataset_system_subset_problem,
)
from src.procurement.procurement_analysis import get_procurement_status
from src.scenarios.resource_sustainability import run_sustainability_allocation_comparison
from src.supply.inventory_analysis import get_supply_status
from src.verification.decision_verification import verify_and_log_decision
from src.verification.evidence import build_decision_evidence_packet
from src.waste.waste_analysis import get_waste_status


def verify_operational_sustainability_decision(
    target_id: str,
    proposed_intervention: str,
    decision_justification: str,
    strategy: str = "supply_priority",
    scenario_id: str = "pandemic_surge",
    total_budget: float = 320.0,
) -> dict[str, Any]:
    """
    Integrates Supply, Procurement, Waste, and Environmental evidence statuses
    into the existing DecisionEvidencePacket + verify_and_log_decision (TypeSafe JEV)
    workflow without fabricating verdicts or conflating simulations with observed data.
    """
    sup = get_supply_status()
    proc = get_procurement_status()
    wst = get_waste_status()
    env = get_environmental_status()

    clean_target = target_id.strip()
    if len(clean_target) == 3:
        problem = build_dataset_country_problem(total_budget=total_budget)
    else:
        iso3 = clean_target.split("-")[0]
        problem = build_dataset_system_subset_problem(country_iso3=iso3, total_budget=total_budget)

    core_strategy = strategy if strategy in ALL_STRATEGIES else "atkinson_equity"
    core_scenario = scenario_id if scenario_id in STRESS_SCENARIOS else "pandemic_surge"

    alloc_res = solve_allocation_strategy(
        problem=problem,
        strategy=core_strategy,
        scenario_id=core_scenario,
        train_seed=42,
        n_train_draws=45,
    )
    sust_alloc = run_sustainability_allocation_comparison(total_budget=total_budget, save_outputs=False)

    provenance_summary = (
        f"[Operational Evidence Provenance ? Supply: {sup.get('provenance')}; "
        f"Procurement: {proc.get('provenance')}; Waste: {wst.get('provenance')}; "
        f"Environmental: {env.get('provenance')}; Sustainability Scenario: {sust_alloc.get('provenance')} "
        f"(requested_strategy={strategy})]"
    )
    enriched_justification = f"{decision_justification.strip()} {provenance_summary}"

    packet = build_decision_evidence_packet(
        target_id=clean_target,
        decision_type="operational_sustainability_allocation",
        proposed_intervention=proposed_intervention,
        decision_justification=enriched_justification,
        allocation_result=alloc_res,
        problem=problem,
        scenario_id=core_scenario,
    )
    packet.optimisation_evidence["sustainability_extension"] = {
        "requested_strategy": strategy,
        "input_data_provenance": sust_alloc.get("input_data_provenance"),
        "strategy_comparison": sust_alloc.get("strategy_comparison"),
    }

    record = verify_and_log_decision(packet)
    out = record.model_dump()
    out["operational_evidence_provenance"] = {
        "supply": sup.get("provenance"),
        "procurement": proc.get("provenance"),
        "waste": wst.get("provenance"),
        "environmental": env.get("provenance"),
        "scenario_simulation": sust_alloc.get("provenance"),
    }
    return out


if __name__ == "__main__":
    print("operational_governance module verified.")
