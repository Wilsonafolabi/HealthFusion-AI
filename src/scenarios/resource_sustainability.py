from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import ensure_project_dirs, get_settings
from src.supply.inventory_analysis import get_supply_status
from src.waste.waste_analysis import get_waste_status

SIMULATED_SCENARIO_BANNER = "SIMULATED SCENARIO ? NOT AN OBSERVED HISTORICAL RESULT."

SCENARIO_PRESETS: dict[str, dict[str, Any]] = {
    "existing_procurement_approach": {
        "label": "1. Existing Procurement Approach (Baseline Assumptions)",
        "description": "Unadjusted baseline ordering cadence, current lead times, and baseline expiry/damage assumptions.",
        "overrides": {},
    },
    "improved_inventory_monitoring": {
        "label": "2. Improved Inventory Monitoring",
        "description": "Real-time stock visibility reduces unmonitored over-stocking and trims expiry/damage losses.",
        "overrides": {
            "expected_expiry_pct": 3.5,
            "expected_damage_pct": 1.2,
            "hypothetical_intervention_cost_usd": 18000.0,
            "hypothetical_intervention_effectiveness_pct": 65.0,
        },
    },
    "earlier_reorder_thresholds": {
        "label": "3. Earlier Reorder Thresholds",
        "description": "Raises reorder buffer to cover supplier lead time plus safety stock to prevent stockouts.",
        "overrides": {
            "reorder_threshold_units": 4200.0,
            "hypothetical_intervention_cost_usd": 12000.0,
            "hypothetical_intervention_effectiveness_pct": 70.0,
        },
    },
    "reduced_over_procurement": {
        "label": "4. Reduced Over-Procurement",
        "description": "Aligns order quantities more tightly to expected quarterly demand to curb surplus expiry.",
        "overrides": {
            "procurement_quantity_units": 9200.0,
            "expected_expiry_pct": 3.0,
            "hypothetical_intervention_cost_usd": 10000.0,
            "hypothetical_intervention_effectiveness_pct": 60.0,
        },
    },
    "improved_stock_rotation": {
        "label": "5. Improved Stock Rotation (FEFO)",
        "description": "First-Expired-First-Out (FEFO) shelf rotation substantially lowers expiry waste without extra orders.",
        "overrides": {
            "expected_expiry_pct": 2.0,
            "hypothetical_intervention_cost_usd": 14000.0,
            "hypothetical_intervention_effectiveness_pct": 75.0,
        },
    },
    "reduced_expiry_and_damage": {
        "label": "6. Reduced Expiry and Damage",
        "description": "Cold-chain and handling upgrades lower both expiry and physical damage rates.",
        "overrides": {
            "expected_expiry_pct": 2.2,
            "expected_damage_pct": 0.8,
            "hypothetical_intervention_cost_usd": 25000.0,
            "hypothetical_intervention_effectiveness_pct": 80.0,
        },
    },
    "alternative_supplier_lead_times": {
        "label": "7. Alternative Supplier Lead Times",
        "description": "Dual-sourcing cuts replenishment lead time from 21 days to 9 days.",
        "overrides": {
            "supplier_lead_time_days": 9.0,
            "unit_cost_usd": 26.5,
            "hypothetical_intervention_cost_usd": 15000.0,
            "hypothetical_intervention_effectiveness_pct": 72.0,
        },
    },
    "improved_waste_segregation_recycling": {
        "label": "8. Improved Waste Segregation & Recycling",
        "description": "Increases non-hazardous recycling diversion from 18% to 45% to lower disposal burden.",
        "overrides": {
            "recycling_rate_pct": 45.0,
            "hypothetical_intervention_cost_usd": 16000.0,
            "hypothetical_intervention_effectiveness_pct": 68.0,
        },
    },
}

DEFAULT_SCENARIO_PARAMS: dict[str, Any] = {
    "scenario_id": "existing_procurement_approach",
    "available_supply_budget_usd": 350000.0,
    "opening_inventory_units": 3000.0,
    "expected_daily_demand_units": 110.0,
    "horizon_days": 90,
    "supplier_lead_time_days": 21.0,
    "reorder_threshold_units": 2200.0,
    "procurement_quantity_units": 10500.0,
    "unit_cost_usd": 25.0,
    "expected_expiry_pct": 6.5,
    "expected_damage_pct": 2.5,
    "recycling_rate_pct": 18.0,
    "hypothetical_intervention_cost_usd": 0.0,
    "hypothetical_intervention_effectiveness_pct": 0.0,
}


def _scenarios_dir() -> Path:
    settings = ensure_project_dirs(get_settings())
    out = settings.outputs_dir / "scenarios"
    out.mkdir(parents=True, exist_ok=True)
    return out


def run_sustainability_scenario(params: dict[str, Any] | None = None, save_outputs: bool = False) -> dict[str, Any]:
    """
    Deterministic day-by-day simulation driven strictly by user-entered hypothetical
    parameters. Reproducible across repeated runs with identical inputs.
    """
    merged = dict(DEFAULT_SCENARIO_PARAMS)
    if params:
        sid = params.get("scenario_id", merged["scenario_id"])
        if sid in SCENARIO_PRESETS:
            merged["scenario_id"] = sid
            merged.update(SCENARIO_PRESETS[sid]["overrides"])
        for k, v in params.items():
            if v is not None and k in merged:
                merged[k] = v

    horizon = max(1, int(merged["horizon_days"]))
    opening = max(0.0, float(merged["opening_inventory_units"]))
    daily_demand = max(0.0, float(merged["expected_daily_demand_units"]))
    lead_time = max(0, int(round(float(merged["supplier_lead_time_days"]))))
    reorder_thresh = max(0.0, float(merged["reorder_threshold_units"]))
    order_qty = max(0.0, float(merged["procurement_quantity_units"]))
    unit_cost = max(0.0, float(merged["unit_cost_usd"]))
    budget = max(0.0, float(merged["available_supply_budget_usd"]))
    eff_scale = max(0.0, min(100.0, float(merged["hypothetical_intervention_effectiveness_pct"]))) / 100.0

    # Effectiveness scales reduction from baseline loss rates when an intervention is active
    raw_exp_pct = max(0.0, min(100.0, float(merged["expected_expiry_pct"])))
    raw_dmg_pct = max(0.0, min(100.0, float(merged["expected_damage_pct"])))
    if merged["scenario_id"] != "existing_procurement_approach" and eff_scale > 0:
        base_exp = DEFAULT_SCENARIO_PARAMS["expected_expiry_pct"]
        base_dmg = DEFAULT_SCENARIO_PARAMS["expected_damage_pct"]
        eff_exp_pct = base_exp - eff_scale * (base_exp - raw_exp_pct) if raw_exp_pct < base_exp else raw_exp_pct
        eff_dmg_pct = base_dmg - eff_scale * (base_dmg - raw_dmg_pct) if raw_dmg_pct < base_dmg else raw_dmg_pct
    else:
        eff_exp_pct = raw_exp_pct
        eff_dmg_pct = raw_dmg_pct

    daily_exp_rate = (eff_exp_pct / 100.0) / horizon
    daily_dmg_rate = (eff_dmg_pct / 100.0) / horizon
    intervention_cost = max(0.0, float(merged["hypothetical_intervention_cost_usd"]))
    recycling_pct = max(0.0, min(100.0, float(merged["recycling_rate_pct"])))

    stock = opening
    pending_deliveries: dict[int, float] = {}
    total_procured = 0.0
    total_consumed = 0.0
    total_unmet_demand = 0.0
    total_expired = 0.0
    total_damaged = 0.0
    stockout_days = 0
    orders_placed = 0
    trajectory: list[dict[str, Any]] = []

    for day in range(1, horizon + 1):
        arrived = pending_deliveries.pop(day, 0.0)
        stock += arrived

        # Reorder check at start of day if no open order already in transit
        on_order = sum(pending_deliveries.values())
        if (stock + on_order) <= reorder_thresh and order_qty > 0:
            order_cost = order_qty * unit_cost
            if (total_procured * unit_cost + order_cost + intervention_cost) <= budget:
                arrival_day = day + lead_time
                if arrival_day <= horizon:
                    pending_deliveries[arrival_day] = pending_deliveries.get(arrival_day, 0.0) + order_qty
                total_procured += order_qty
                orders_placed += 1

        consumed_today = min(stock, daily_demand)
        unmet_today = max(0.0, daily_demand - consumed_today)
        stock -= consumed_today
        if unmet_today > 1e-6 or stock <= 1e-6:
            stockout_days += 1

        exp_today = stock * daily_exp_rate
        dmg_today = stock * daily_dmg_rate
        stock = max(0.0, stock - exp_today - dmg_today)

        total_consumed += consumed_today
        total_unmet_demand += unmet_today
        total_expired += exp_today
        total_damaged += dmg_today

        if day == 1 or day % 5 == 0 or day == horizon:
            trajectory.append(
                {
                    "day": day,
                    "closing_stock_units": round(stock, 2),
                    "cumulative_consumed_units": round(total_consumed, 2),
                    "cumulative_waste_units": round(total_expired + total_damaged, 2),
                    "stockout_days_to_date": stockout_days,
                }
            )

    total_waste_units = total_expired + total_damaged
    total_available_units = opening + total_procured
    simulated_waste_rate_pct = (total_waste_units / total_available_units * 100.0) if total_available_units > 0 else 0.0
    service_level_pct = (
        (total_consumed / (daily_demand * horizon) * 100.0) if (daily_demand * horizon) > 0 else 100.0
    )
    procurement_spend_usd = total_procured * unit_cost
    waste_loss_usd = total_waste_units * unit_cost
    total_program_cost_usd = procurement_spend_usd + intervention_cost
    budget_remaining_usd = budget - total_program_cost_usd
    recycled_waste_units = total_waste_units * (recycling_pct / 100.0)

    preset_meta = SCENARIO_PRESETS.get(
        merged["scenario_id"],
        {"label": merged["scenario_id"], "description": "Custom administrator scenario"},
    )

    result = {
        "simulation_banner": SIMULATED_SCENARIO_BANNER,
        "provenance": "SIMULATED_RESULT",
        "assumption_provenance": "HYPOTHETICAL_SCENARIO_ASSUMPTION",
        "provenance_label": "Simulated scenario ? NOT an observed historical result",
        "scenario_id": merged["scenario_id"],
        "scenario_label": preset_meta["label"],
        "scenario_description": preset_meta["description"],
        "parameters_used": merged,
        "outcomes": {
            "ending_stock_units": round(stock, 2),
            "total_procured_units": round(total_procured, 2),
            "orders_placed": orders_placed,
            "total_consumed_units": round(total_consumed, 2),
            "total_unmet_demand_units": round(total_unmet_demand, 2),
            "service_level_pct": round(service_level_pct, 2),
            "stockout_days": stockout_days,
            "expired_units": round(total_expired, 2),
            "damaged_units": round(total_damaged, 2),
            "total_waste_units": round(total_waste_units, 2),
            "simulated_waste_rate_pct": round(simulated_waste_rate_pct, 2),
            "recycled_waste_units": round(recycled_waste_units, 2),
            "procurement_spend_usd": round(procurement_spend_usd, 2),
            "intervention_cost_usd": round(intervention_cost, 2),
            "waste_financial_loss_usd": round(waste_loss_usd, 2),
            "total_program_cost_usd": round(total_program_cost_usd, 2),
            "budget_remaining_usd": round(budget_remaining_usd, 2),
            "within_budget": budget_remaining_usd >= -1e-6,
        },
        "trajectory": trajectory,
    }

    if save_outputs:
        sdir = _scenarios_dir()
        (sdir / f"scenario_{merged['scenario_id']}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    return result


def compare_sustainability_scenarios(
    base_params: dict[str, Any] | None = None,
    scenario_ids: list[str] | None = None,
    save_outputs: bool = True,
) -> dict[str, Any]:
    ids = scenario_ids or list(SCENARIO_PRESETS.keys())
    rows: list[dict[str, Any]] = []
    details: list[dict[str, Any]] = []
    for sid in ids:
        p = dict(base_params or {})
        p["scenario_id"] = sid
        res = run_sustainability_scenario(p, save_outputs=False)
        details.append(res)
        o = res["outcomes"]
        rows.append(
            {
                "scenario_id": sid,
                "scenario_label": res["scenario_label"],
                "service_level_pct": o["service_level_pct"],
                "stockout_days": o["stockout_days"],
                "total_waste_units": o["total_waste_units"],
                "simulated_waste_rate_pct": o["simulated_waste_rate_pct"],
                "waste_financial_loss_usd": o["waste_financial_loss_usd"],
                "total_program_cost_usd": o["total_program_cost_usd"],
                "recycled_waste_units": o["recycled_waste_units"],
                "within_budget": o["within_budget"],
            }
        )

    out = {
        "simulation_banner": SIMULATED_SCENARIO_BANNER,
        "provenance": "SIMULATED_RESULT",
        "assumption_provenance": "HYPOTHETICAL_SCENARIO_ASSUMPTION",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "comparison_table": rows,
        "scenario_details": details,
    }
    if save_outputs:
        sdir = _scenarios_dir()
        pd.DataFrame(rows).to_csv(sdir / "sustainability_scenario_comparison.csv", index=False)
        (sdir / "sustainability_scenario_comparison.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def run_sustainability_allocation_comparison(
    total_budget: float = 320.0,
    min_allocation_per_unit: float = 1.5,
    max_allocation_per_unit: float = 35.0,
    user_weights: dict[str, float] | None = None,
    save_outputs: bool = True,
) -> dict[str, Any]:
    """
    Extension to the Phase 3 constrained allocation framework comparing:
    - baseline
    - supply_priority
    - demand_based
    - waste_reduction
    - user_defined_scenario

    Uses actual uploaded supply/waste metrics ONLY when validated operational
    uploads exist; otherwise explicitly operates on hypothetical scenario weights
    without pretending real inventory was used.
    """
    settings = ensure_project_dirs(get_settings())
    hri_cnt = pd.read_csv(settings.outputs_tables_dir / "hri_countries_2024q4.csv").copy()
    supply_state = get_supply_status()
    waste_state = get_waste_status()

    has_real_supply = bool(supply_state.get("has_measured_data"))
    has_real_waste = bool(waste_state.get("has_measured_data"))
    data_mode = (
        "USER_SUPPLIED_OPERATIONAL_DATA"
        if (has_real_supply or has_real_waste)
        else "HYPOTHETICAL_SCENARIO_ASSUMPTION"
    )

    n = len(hri_cnt)
    budget = max(0.0, float(total_budget))
    floor = max(0.0, float(min_allocation_per_unit))
    cap = max(floor, float(max_allocation_per_unit))
    if floor * n > budget and n > 0:
        floor = budget / n

    # Distinct baseline strategy signals derived from observed 2024 Q4 country & system tables
    inv_hri = (100.0 - hri_cnt["hri_3p_ces_score"].clip(0, 100)).values
    supply_sig = (
        (100.0 - hri_cnt["hri_pillar_capacity"].clip(0, 100)).values
        if "hri_pillar_capacity" in hri_cnt.columns
        else inv_hri.copy()
    )
    waste_sig = (
        (100.0 - hri_cnt["hri_pillar_flow_utilisation"].clip(0, 100)).values
        if "hri_pillar_flow_utilisation" in hri_cnt.columns
        else inv_hri.copy()
    )

    hri_sys_path = settings.outputs_tables_dir / "hri_systems_2024q4.csv"
    if hri_sys_path.exists():
        sys_df = pd.read_csv(hri_sys_path)
        sys_df["_pressure"] = (
            0.45 * sys_df["icu_occupancy_pct"].clip(0, 100)
            + 0.35 * (100.0 - sys_df["ed_4hr_pct"].clip(0, 100))
            + 0.20 * (sys_df["elective_wait_weeks"].clip(0, 52) / 52.0 * 100.0)
        )
        cnt_pressure = sys_df.groupby("iso3")["_pressure"].mean().to_dict()
        fallback_vuln = hri_cnt["vulnerability_index"].values if "vulnerability_index" in hri_cnt.columns else inv_hri
        demand_sig = np.array(
            [cnt_pressure.get(iso, float(fb)) for iso, fb in zip(hri_cnt["iso3"], fallback_vuln)],
            dtype=float,
        )
    else:
        demand_sig = hri_cnt["vulnerability_index"].values if "vulnerability_index" in hri_cnt.columns else inv_hri.copy()

    # Incorporate uploaded country-level supply risk signals when present
    if has_real_supply:
        by_sys = pd.DataFrame(supply_state.get("by_system", []))
        if not by_sys.empty and "country_code" in by_sys.columns and "supply_risk_score" in by_sys.columns:
            cnt_risk = by_sys.groupby("country_code")["supply_risk_score"].mean().to_dict()
            supply_sig = np.array(
                [cnt_risk.get(iso, float(base)) for iso, base in zip(hri_cnt["iso3"], supply_sig)],
                dtype=float,
            )

    # Incorporate uploaded country-level waste intensity signals when present
    if has_real_waste:
        w_by_sys = pd.DataFrame(waste_state.get("by_system", []))
        if not w_by_sys.empty and "country_code" in w_by_sys.columns:
            metric_col = "waste_rate_pct" if "waste_rate_pct" in w_by_sys.columns else "waste_quantity"
            if metric_col in w_by_sys.columns:
                cnt_waste = w_by_sys.groupby("country_code")[metric_col].mean().dropna().to_dict()
                if cnt_waste:
                    max_w = max(max(cnt_waste.values()), 1e-6)
                    waste_sig = np.array(
                        [
                            min(100.0, (cnt_waste[iso] / max_w) * 100.0) if iso in cnt_waste else float(base)
                            for iso, base in zip(hri_cnt["iso3"], waste_sig)
                        ],
                        dtype=float,
                    )

    u_w = user_weights or {"supply": 0.4, "demand": 0.35, "waste": 0.25}
    user_sig = (
        float(u_w.get("supply", 0.4)) * supply_sig
        + float(u_w.get("demand", 0.35)) * demand_sig
        + float(u_w.get("waste", 0.25)) * waste_sig
    )

    def _project_capped_simplex(weights: np.ndarray, total_b: float, lo: float, hi: float) -> np.ndarray:
        if total_b <= 0 or len(weights) == 0:
            return np.zeros_like(weights, dtype=float)
        w = np.maximum(weights, 1e-6)
        alloc = np.full(len(w), lo, dtype=float)
        rem = total_b - alloc.sum()
        for _ in range(30):
            if rem <= 1e-7:
                break
            free = alloc < (hi - 1e-7)
            if not free.any():
                break
            sub_w = w[free] / w[free].sum()
            step = rem * sub_w
            alloc[free] = np.minimum(hi, alloc[free] + step)
            rem = total_b - alloc.sum()
        return np.round(alloc, 4)

    strategies = {
        "baseline": np.zeros(n, dtype=float),
        "supply_priority": _project_capped_simplex(supply_sig, budget, floor, cap),
        "demand_based": _project_capped_simplex(demand_sig, budget, floor, cap),
        "waste_reduction": _project_capped_simplex(waste_sig, budget, floor, cap),
        "user_defined_scenario": _project_capped_simplex(user_sig, budget, floor, cap),
    }

    summary_rows: list[dict[str, Any]] = []
    unit_rows: list[dict[str, Any]] = []
    base_hri = hri_cnt["hri_3p_ces_score"].values

    for sname, alloc in strategies.items():
        # Diminishing-returns simulated resilience gain
        hri_gain = 12.0 * (1.0 - np.exp(-0.08 * alloc)) * ((100.0 - base_hri) / 100.0)
        post_hri = np.minimum(100.0, base_hri + hri_gain)
        is_feasible = bool(
            (alloc.sum() <= budget + 1e-4)
            and (sname == "baseline" or ((alloc >= floor - 1e-4).all() and (alloc <= cap + 1e-4).all()))
        )
        summary_rows.append(
            {
                "strategy": sname,
                "budget_used": round(float(alloc.sum()), 2),
                "budget_limit": round(budget, 2),
                "is_feasible": is_feasible,
                "mean_hri_post": round(float(post_hri.mean()), 2),
                "min_unit_hri_post": round(float(post_hri.min()), 2),
                "mean_hri_gain": round(float((post_hri - base_hri).mean()), 2),
            }
        )
        for idx in range(n):
            unit_rows.append(
                {
                    "strategy": sname,
                    "iso3": hri_cnt.iloc[idx]["iso3"],
                    "country_name": hri_cnt.iloc[idx]["country_name"],
                    "allocation": round(float(alloc[idx]), 2),
                    "baseline_hri": round(float(base_hri[idx]), 2),
                    "simulated_post_hri": round(float(post_hri[idx]), 2),
                    "simulated_hri_gain": round(float(post_hri[idx] - base_hri[idx]), 2),
                }
            )

    out = {
        "simulation_banner": SIMULATED_SCENARIO_BANNER,
        "provenance": "SIMULATED_RESULT",
        "input_data_provenance": data_mode,
        "uses_uploaded_supply_data": has_real_supply,
        "uses_uploaded_waste_data": has_real_waste,
        "disclaimer": (
            "Uses uploaded operational supply/waste records where available; otherwise driven strictly by "
            "hypothetical scenario weights without claiming real inventory measurement."
        ),
        "constraints": {
            "total_budget": round(budget, 2),
            "budget_unit": "Stage-6 Cross-Country Allocation Units (separate from $350,000 USD facility sandbox budget)",
            "min_allocation_per_unit": round(floor, 2),
            "max_allocation_per_unit": round(cap, 2),
        },
        "strategy_comparison": summary_rows,
        "unit_allocations": unit_rows,
    }

    if save_outputs:
        sdir = _scenarios_dir()
        pd.DataFrame(summary_rows).to_csv(sdir / "sustainability_allocation_comparison.csv", index=False)
        (sdir / "sustainability_allocation_comparison.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    return out
