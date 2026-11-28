from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr

from src.config import SYNTHETIC_DATA_DISCLOSURE, ensure_project_dirs, get_settings
from src.resilience.hri import (
    FOUR_DIMENSION_WEIGHTS,
    HRI_METHODOLOGY_DISCLOSURE,
    INDICATOR_SPECS,
    RECONCILIATION_SPEC,
    THREE_PILLAR_WEIGHTS,
    compute_hri_scores,
    fit_hri_bounds,
)
from src.resilience.sensitivity import run_hri_sensitivity_analysis


def _plot_resilience_overview(
    country_df: pd.DataFrame,
    traj_df: pd.DataFrame,
    sens_df: pd.DataFrame,
    out_path: Path,
) -> Path:
    plt.rcParams.update({"font.size": 9.0, "axes.grid": True, "grid.alpha": 0.25})
    fig, axes = plt.subplots(2, 2, figsize=(15.0, 9.5))

    # Panel 1: Top 8 & Bottom 8 Countries (2024 Q4 HRI 3-Pillar CES)
    ax = axes[0, 0]
    top8 = country_df.head(8)
    bot8 = country_df.tail(8)
    sub_c = pd.concat([top8, bot8], ignore_index=True).iloc[::-1]
    colors = ["#b91c1c" if v < 55.0 else "#0f766e" for v in sub_c["hri_3p_ces_score"]]
    ax.barh(sub_c["country_name"], sub_c["hri_3p_ces_score"], color=colors, alpha=0.88)
    ax.set_title("2024 Q4 Country Resilience Ranking (Top 8 vs Bottom 8, CES HRI)", fontweight="bold")
    ax.set_xlabel("HRI Score (0–100, higher = greater resilience)")

    # Panel 2: 4-Dimension vs 3-Pillar Reconciliation Scatter
    ax = axes[0, 1]
    ax.scatter(
        country_df["hri_4d_score"],
        country_df["hri_3p_ces_score"],
        s=42,
        alpha=0.80,
        color="#1d4ed8",
    )
    lo = min(country_df["hri_4d_score"].min(), country_df["hri_3p_ces_score"].min()) - 1.5
    hi = max(country_df["hri_4d_score"].max(), country_df["hri_3p_ces_score"].max()) + 1.5
    ax.plot([lo, hi], [lo, hi], "--", color="#475569", linewidth=1.2, label="4D = 3P Identity")
    ax.set_title("Formulation Reconciliation: 4-Dimension Linear vs 3-Pillar CES", fontweight="bold")
    ax.set_xlabel("4-Dimension Linear HRI")
    ax.set_ylabel("3-Pillar CES HRI (rho = -0.5)")
    ax.legend(loc="upper left", fontsize=8.5)

    # Panel 3: Longitudinal Resilience Trajectory by Income Group (2018 Q4 - 2024 Q4)
    ax = axes[1, 0]
    for ig, grp in traj_df.groupby("income_group"):
        grp_s = grp.sort_values("date_id")
        ax.plot(grp_s["year_quarter"], grp_s["mean_hri_3p"], marker="o", markersize=3, linewidth=1.8, label=str(ig))
    ticks = traj_df["year_quarter"].drop_duplicates().tolist()
    ax.set_xticks(ticks[::4])
    ax.tick_params(axis="x", rotation=30)
    ax.set_title("Longitudinal Resilience Trajectory by Income Group (2018 Q4–2024 Q4)", fontweight="bold")
    ax.set_ylabel("Mean 3-Pillar CES HRI")
    ax.legend(loc="lower right", fontsize=8.0)

    # Panel 4: Weighting & CES Sensitivity Stability
    ax = axes[1, 1]
    s_plot = sens_df.iloc[::-1]
    ax.barh(s_plot["scheme_id"], s_plot["spearman_r_vs_baseline"], color="#7c3aed", alpha=0.88)
    ax.set_xlim(0.75, 1.02)
    ax.set_title("Ranking Stability Across Alternative Weighting & CES Schemes", fontweight="bold")
    ax.set_xlabel("Spearman Rank Correlation vs Baseline")

    fig.suptitle(
        "Stage 5 Healthcare Resilience Engine: Reconciled HRI Scores, Trajectories & Sensitivity",
        fontsize=13.0,
        fontweight="bold",
        y=0.98,
    )
    fig.text(
        0.5,
        0.01,
        f"{HRI_METHODOLOGY_DISCLOSURE} {SYNTHETIC_DATA_DISCLOSURE}",
        ha="center",
        fontsize=7.8,
        color="#475569",
    )
    fig.tight_layout(rect=[0.0, 0.03, 1.0, 0.95])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    return out_path


def run_stage5_resilience_pipeline(save_outputs: bool = True) -> dict[str, Any]:
    """
    Compute longitudinal and 2024 Q4 Healthcare Resilience Index scores across all
    212 systems and 32 countries, reconcile 4D and 3P formulations, run sensitivity
    analysis, and persist outputs.
    """
    settings = ensure_project_dirs(get_settings())
    panel_path = settings.data_processed_dir / "panel_quarterly.pkl"
    quarterly = pd.read_pickle(panel_path)

    # Fit indicator scaling bounds on causal-observed panel rows (date_id >= 4)
    causal_ref = quarterly.loc[quarterly["date_id"] >= 4].copy()
    bounds = fit_hri_bounds(causal_ref)
    scored_panel = compute_hri_scores(quarterly, bounds=bounds)

    latest_date_id = int(scored_panel["date_id"].max())
    latest_quarter = str(scored_panel.loc[scored_panel["date_id"] == latest_date_id, "year_quarter"].iloc[0])
    latest_sys = (
        scored_panel.loc[scored_panel["date_id"] == latest_date_id]
        .sort_values("hri_3p_ces_score", ascending=False)
        .reset_index(drop=True)
    )
    latest_sys["system_rank_3p"] = np.arange(1, len(latest_sys) + 1)

    sys_cols = [
        "system_rank_3p",
        "system_id",
        "system_code",
        "system_name",
        "iso3",
        "country_name",
        "who_region",
        "income_group",
        "healthcare_model",
        "area_type",
        "year_quarter",
        "population_thousands",
        "hospitals_count",
        "beds_per_1000",
        "icu_occupancy_pct",
        "ed_4hr_pct",
        "elective_wait_weeks",
        "doctors_per_1000_causal",
        "nurses_per_1000_causal",
        "vacancy_rate_pct_causal",
        "burnout_index_causal",
        "hri_dim_capacity_resilience",
        "hri_dim_service_recovery",
        "hri_dim_workforce_resilience",
        "hri_dim_resource_utilisation",
        "hri_pillar_capacity",
        "hri_pillar_workforce",
        "hri_pillar_flow_utilisation",
        "hri_4d_score",
        "hri_3p_ces_score",
        "hri_reconciliation_gap",
        "vulnerability_index",
        "hri_vulnerability_adjusted",
        "hri_resilience_tier",
    ]
    systems_out = latest_sys[sys_cols].copy()

    # Country-level aggregation (population-weighted & simple mean)
    def _agg_country(grp: pd.DataFrame) -> pd.Series:
        w = grp["population_thousands"].to_numpy(dtype=float)
        w = w / w.sum()
        return pd.Series(
            {
                "n_systems": int(len(grp)),
                "total_population_thousands": round(float(grp["population_thousands"].sum()), 2),
                "hri_dim_capacity_resilience": round(float(grp["hri_dim_capacity_resilience"].mean()), 4),
                "hri_dim_service_recovery": round(float(grp["hri_dim_service_recovery"].mean()), 4),
                "hri_dim_workforce_resilience": round(float(grp["hri_dim_workforce_resilience"].mean()), 4),
                "hri_dim_resource_utilisation": round(float(grp["hri_dim_resource_utilisation"].mean()), 4),
                "hri_pillar_capacity": round(float(grp["hri_pillar_capacity"].mean()), 4),
                "hri_pillar_workforce": round(float(grp["hri_pillar_workforce"].mean()), 4),
                "hri_pillar_flow_utilisation": round(float(grp["hri_pillar_flow_utilisation"].mean()), 4),
                "hri_4d_score": round(float(grp["hri_4d_score"].mean()), 4),
                "hri_3p_ces_score": round(float(grp["hri_3p_ces_score"].mean()), 4),
                "hri_3p_pop_weighted": round(float(np.sum(w * grp["hri_3p_ces_score"].to_numpy(dtype=float))), 4),
                "hri_vulnerability_adjusted": round(float(grp["hri_vulnerability_adjusted"].mean()), 4),
                "vulnerability_index": round(float(grp["vulnerability_index"].mean()), 4),
            }
        )

    country_out = (
        systems_out.groupby(["iso3", "country_name", "who_region", "income_group", "healthcare_model"], as_index=False)
        .apply(_agg_country, include_groups=False)
        .sort_values("hri_3p_ces_score", ascending=False)
        .reset_index(drop=True)
    )
    country_out.insert(0, "country_rank_3p", np.arange(1, len(country_out) + 1))

    # Regional & income-group summary
    regional_out = (
        systems_out.groupby(["who_region", "income_group"], as_index=False)
        .agg(
            n_countries=("iso3", "nunique"),
            n_systems=("system_id", "count"),
            mean_hri_4d=("hri_4d_score", "mean"),
            mean_hri_3p_ces=("hri_3p_ces_score", "mean"),
            std_hri_3p_ces=("hri_3p_ces_score", "std"),
            mean_pillar_capacity=("hri_pillar_capacity", "mean"),
            mean_pillar_workforce=("hri_pillar_workforce", "mean"),
            mean_pillar_flow=("hri_pillar_flow_utilisation", "mean"),
        )
        .round(4)
        .sort_values("mean_hri_3p_ces", ascending=False)
        .reset_index(drop=True)
    )

    # Longitudinal trajectory (causal-observed quarters date_id >= 4)
    traj_out = (
        scored_panel.loc[scored_panel["date_id"] >= 4]
        .groupby(["date_id", "year", "quarter", "year_quarter", "pandemic_phase", "income_group"], as_index=False)
        .agg(
            n_systems=("system_id", "count"),
            mean_hri_4d=("hri_4d_score", "mean"),
            mean_hri_3p=("hri_3p_ces_score", "mean"),
            mean_pillar_capacity=("hri_pillar_capacity", "mean"),
            mean_pillar_workforce=("hri_pillar_workforce", "mean"),
            mean_pillar_flow=("hri_pillar_flow_utilisation", "mean"),
        )
        .round(4)
        .sort_values(["date_id", "income_group"])
        .reset_index(drop=True)
    )

    # Sensitivity analysis on 2024 Q4 snapshot
    sens_df, sens_summary = run_hri_sensitivity_analysis(latest_sys, bounds=bounds)

    # Reconciliation correlation between 4D and 3P formulations
    r_pearson, _ = pearsonr(systems_out["hri_4d_score"], systems_out["hri_3p_ces_score"])
    r_spearman, _ = spearmanr(systems_out["hri_4d_score"], systems_out["hri_3p_ces_score"])

    summary_payload: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_quarter": latest_quarter,
        "n_countries": int(country_out["iso3"].nunique()),
        "n_systems": int(len(systems_out)),
        "methodology_disclosure": HRI_METHODOLOGY_DISCLOSURE,
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
        "reconciliation": {
            **RECONCILIATION_SPEC,
            "system_level_pearson_r_4d_vs_3p": round(float(r_pearson), 4),
            "system_level_spearman_r_4d_vs_3p": round(float(r_spearman), 4),
            "mean_gap_4d_minus_3p": round(float(systems_out["hri_reconciliation_gap"].mean()), 4),
        },
        "indicator_specs": INDICATOR_SPECS,
        "normalization_bounds_p01_p99": bounds.to_dict(),
        "snapshot_summary": {
            "mean_hri_3p_ces": round(float(systems_out["hri_3p_ces_score"].mean()), 4),
            "std_hri_3p_ces": round(float(systems_out["hri_3p_ces_score"].std()), 4),
            "mean_hri_4d": round(float(systems_out["hri_4d_score"].mean()), 4),
            "tier_counts": systems_out["hri_resilience_tier"].value_counts().to_dict(),
            "top_5_countries": country_out.head(5)[
                ["country_rank_3p", "iso3", "country_name", "hri_3p_ces_score", "hri_4d_score"]
            ].to_dict(orient="records"),
            "bottom_5_countries": country_out.tail(5)[
                ["country_rank_3p", "iso3", "country_name", "hri_3p_ces_score", "hri_4d_score"]
            ].to_dict(orient="records"),
        },
        "sensitivity_summary": sens_summary,
    }

    if save_outputs:
        systems_out.to_csv(settings.outputs_tables_dir / "hri_systems_2024q4.csv", index=False)
        country_out.to_csv(settings.outputs_tables_dir / "hri_countries_2024q4.csv", index=False)
        regional_out.to_csv(settings.outputs_tables_dir / "hri_regional_summary_2024q4.csv", index=False)
        traj_out.to_csv(settings.outputs_tables_dir / "hri_longitudinal_trajectory.csv", index=False)
        sens_df.to_csv(settings.outputs_tables_dir / "hri_sensitivity_analysis.csv", index=False)

        fig_path = _plot_resilience_overview(
            country_df=country_out,
            traj_df=traj_out,
            sens_df=sens_df,
            out_path=settings.outputs_figures_dir / "fig_hri_resilience_overview.png",
        )
        summary_payload["figure_path"] = str(fig_path.relative_to(settings.project_root))

        summary_path = settings.outputs_tables_dir / "hri_methodology_summary.json"
        summary_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    return {
        "systems_df": systems_out,
        "countries_df": country_out,
        "regional_df": regional_out,
        "trajectory_df": traj_out,
        "sensitivity_df": sens_df,
        "summary": summary_payload,
    }


if __name__ == "__main__":
    res = run_stage5_resilience_pipeline(save_outputs=True)
    s = res["summary"]
    print("=== Stage 5 Healthcare Resilience Engine Complete ===")
    print(f"Snapshot: {s['snapshot_quarter']} | Countries: {s['n_countries']} | Systems: {s['n_systems']}")
    print(
        f"4D vs 3P CES reconciliation: Pearson r={s['reconciliation']['system_level_pearson_r_4d_vs_3p']}, "
        f"Spearman r={s['reconciliation']['system_level_spearman_r_4d_vs_3p']}, "
        f"mean gap={s['reconciliation']['mean_gap_4d_minus_3p']}"
    )
    print(f"Tier distribution: {s['snapshot_summary']['tier_counts']}")
    print(f"Sensitivity min Spearman r: {s['sensitivity_summary']['min_spearman_r']}")
    print("\nTop 5 Countries (2024 Q4 CES HRI):")
    for row in s["snapshot_summary"]["top_5_countries"]:
        print(f"  #{row['country_rank_3p']:2d} {row['country_name']:20s} CES={row['hri_3p_ces_score']:.2f} | 4D={row['hri_4d_score']:.2f}")
    print("\nBottom 5 Countries (2024 Q4 CES HRI):")
    for row in s["snapshot_summary"]["bottom_5_countries"]:
        print(f"  #{row['country_rank_3p']:2d} {row['country_name']:20s} CES={row['hri_3p_ces_score']:.2f} | 4D={row['hri_4d_score']:.2f}")
