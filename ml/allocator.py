import numpy as np
import pandas as pd


def run_jev_allocator(
    regions_df: pd.DataFrame,
    total_budget: float = 1000.0,
    cap_multiplier: float = 1.6,
    floor_multiplier: float = 0.4,
) -> dict:
    n = len(regions_df)
    if n == 0:
        raise ValueError("No regions selected for allocation.")
    if floor_multiplier >= 1.0 or cap_multiplier <= 1.0:
        raise ValueError("Require floor_multiplier < 1.0 and cap_multiplier > 1.0.")

    avg_share = total_budget / n
    cap = cap_multiplier * avg_share
    floor = floor_multiplier * avg_share

    strain_col = "pred_strain_2025q1" if "pred_strain_2025q1" in regions_df.columns else "strain_score"
    demand = regions_df["population_thousands"].values * np.power(regions_df[strain_col].values / 100.0, 2.0)
    raw_alloc = total_budget * (demand / (demand.sum() + 1e-12))

    pre_waste_units = float(np.maximum(raw_alloc - cap, 0.0).sum())
    pre_starved = int((raw_alloc < floor).sum())

    lo, hi = -total_budget * 2.0, total_budget * 2.0
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if np.clip(raw_alloc + mid, floor, cap).sum() < total_budget:
            lo = mid
        else:
            hi = mid
    post_alloc = np.clip(raw_alloc + 0.5 * (lo + hi), floor, cap)

    pre_eff = np.minimum(raw_alloc, cap)
    post_eff = post_alloc
    qtr_avoidable = regions_df["avoidable_bed_days"].values / 4.0

    pre_days_freed = float((qtr_avoidable * 0.12 * (1.0 - np.exp(-0.8 * pre_eff / avg_share))).sum())
    post_days_freed = float((qtr_avoidable * 0.12 * (1.0 - np.exp(-0.8 * post_eff / avg_share))).sum())
    net_days_freed = post_days_freed - pre_days_freed

    table = regions_df[["system_id", "system_name", "country_name", "area_type", strain_col]].copy()
    table = table.rename(columns={strain_col: "strain_score"})
    table["strain_score"] = table["strain_score"].round(1)
    table["pre_jev_units"] = np.round(raw_alloc, 2)
    table["post_jev_units"] = np.round(post_alloc, 2)
    table["waste_prevented_units"] = np.round(np.maximum(raw_alloc - cap, 0.0), 2)
    table["status"] = np.where(
        raw_alloc > cap, "Capped (Waste Prevented)",
        np.where(raw_alloc < floor, "Protected (Floor Applied)", "Balanced")
    )
    table = table.sort_values("pre_jev_units", ascending=False)

    return {
        "summary": {
            "n_regions": int(n),
            "total_budget": round(float(total_budget), 1),
            "cap_per_region": round(float(cap), 2),
            "floor_per_region": round(float(floor), 2),
            "pre_waste_units": round(pre_waste_units, 1),
            "pre_waste_pct": round(pre_waste_units / total_budget * 100.0, 1),
            "post_waste_units": 0.0,
            "pre_starved_regions": int(pre_starved),
            "post_starved_regions": 0,
            "net_bed_days_freed_qtr": round(net_days_freed, 0),
            "net_co2_tonnes_saved_qtr": round(net_days_freed * 0.125, 0),
            "net_clinical_waste_tonnes_saved_qtr": round(net_days_freed * 0.0035, 1),
        },
        "allocations": table.to_dict(orient="records"),
    }