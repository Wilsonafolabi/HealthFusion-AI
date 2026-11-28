from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from src.analytics.common import PALETTE, add_synthetic_footer, configure_plot_style
from src.config import SYNTHETIC_DATA_DISCLOSURE


def _minmax(s: pd.Series) -> pd.Series:
    return (s - s.min()) / (s.max() - s.min() + 1e-9)


def run_track4(
    quarterly_df: pd.DataFrame,
    tables_dir: Path,
    figures_dir: Path,
) -> dict[str, Any]:
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    df24 = quarterly_df[quarterly_df["year"] == 2024].copy()

    # System-level 2024 summary
    sys24 = (
        df24.groupby(
            ["system_id", "system_name", "country_name", "iso3", "income_group", "who_region", "healthcare_model", "area_type"],
            as_index=False,
        )
        .agg(
            health_spend_per_capita_usd=("health_spend_per_capita_usd", "mean"),
            elective_wait_weeks=("elective_wait_weeks", "mean"),
            ed_4hr_pct=("ed_4hr_pct", "mean"),
            avg_length_of_stay_days=("avg_length_of_stay_days", "mean"),
            readmission_30d_pct=("readmission_30d_pct", "mean"),
            mortality_per_1000=("mortality_per_1000", "mean"),
            strain_score=("strain_score", "mean"),
            avoidable_bed_days=("avoidable_bed_days", "sum"),
            avoidable_co2_tonnes=("avoidable_co2_tonnes", "sum"),
            avoidable_waste_tonnes=("avoidable_waste_tonnes", "sum"),
        )
    )
    sys24["throughput_index"] = (
        0.30 * (100.0 - _minmax(sys24["elective_wait_weeks"]) * 100.0)
        + 0.25 * (_minmax(sys24["ed_4hr_pct"]) * 100.0)
        + 0.25 * (100.0 - _minmax(sys24["avg_length_of_stay_days"]) * 100.0)
        + 0.20 * (100.0 - _minmax(sys24["readmission_30d_pct"]) * 100.0)
    )
    sys24["throughput_per_1k_usd"] = sys24["throughput_index"] / (sys24["health_spend_per_capita_usd"] / 1000.0)

    # Country-level 2024 efficiency & sustainability leaderboard
    country24 = (
        sys24.groupby(["country_name", "iso3", "income_group", "who_region", "healthcare_model"], as_index=False)
        .agg(
            systems_count=("system_id", "count"),
            health_spend_per_capita_usd=("health_spend_per_capita_usd", "mean"),
            throughput_index=("throughput_index", "mean"),
            throughput_per_1k_usd=("throughput_per_1k_usd", "mean"),
            elective_wait_weeks=("elective_wait_weeks", "mean"),
            avg_length_of_stay_days=("avg_length_of_stay_days", "mean"),
            readmission_30d_pct=("readmission_30d_pct", "mean"),
            strain_score=("strain_score", "mean"),
            avoidable_bed_days=("avoidable_bed_days", "sum"),
            avoidable_co2_tonnes=("avoidable_co2_tonnes", "sum"),
            avoidable_waste_tonnes=("avoidable_waste_tonnes", "sum"),
        )
        .sort_values("throughput_index", ascending=False)
        .round(3)
    )
    country24.to_csv(tables_dir / "track4_country_efficiency_2024.csv", index=False)

    # Healthcare model comparison
    model24 = (
        sys24.groupby("healthcare_model", as_index=False)
        .agg(
            countries_count=("country_name", "nunique"),
            systems_count=("system_id", "count"),
            health_spend_per_capita_usd=("health_spend_per_capita_usd", "mean"),
            throughput_index=("throughput_index", "mean"),
            elective_wait_weeks=("elective_wait_weeks", "mean"),
            avg_length_of_stay_days=("avg_length_of_stay_days", "mean"),
            strain_score=("strain_score", "mean"),
            avoidable_bed_days=("avoidable_bed_days", "sum"),
            avoidable_co2_tonnes=("avoidable_co2_tonnes", "sum"),
        )
        .sort_values("throughput_index", ascending=False)
        .round(3)
    )
    model24.to_csv(tables_dir / "track4_model_comparison_2024.csv", index=False)

    # Kruskal-Wallis test across healthcare models (systems level)
    groups_tp = [g["throughput_index"].values for _, g in sys24.groupby("healthcare_model")]
    groups_wait = [g["elective_wait_weeks"].values for _, g in sys24.groupby("healthcare_model")]
    kw_tp_stat, kw_tp_p = stats.kruskal(*groups_tp)
    kw_wait_stat, kw_wait_p = stats.kruskal(*groups_wait)

    # Pareto concentration of avoidable bed-days across 212 systems
    pareto = sys24.sort_values("avoidable_bed_days", ascending=False)[
        ["system_id", "system_name", "country_name", "healthcare_model", "avoidable_bed_days", "avoidable_co2_tonnes", "avoidable_waste_tonnes"]
    ].reset_index(drop=True)
    total_abd = float(pareto["avoidable_bed_days"].sum())
    pareto["cum_avoidable_bed_days_share"] = (pareto["avoidable_bed_days"].cumsum() / (total_abd + 1e-9)).round(4)
    pareto["system_rank_pct"] = ((pareto.index + 1) / len(pareto)).round(4)
    pareto.round(3).to_csv(tables_dir / "track4_pareto_waste_2024.csv", index=False)

    top20_n = max(1, int(round(0.20 * len(pareto))))
    top20_share = float(pareto.iloc[top20_n - 1]["cum_avoidable_bed_days_share"])

    tests_payload = {
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
        "kruskal_wallis_models": {
            "throughput_index": {"H": round(float(kw_tp_stat), 3), "p_value": round(float(kw_tp_p), 6)},
            "elective_wait_weeks": {"H": round(float(kw_wait_stat), 3), "p_value": round(float(kw_wait_p), 6)},
        },
        "pareto_top_20pct_systems_share_of_waste": round(top20_share, 4),
    }
    (tables_dir / "track4_statistical_tests.json").write_text(json.dumps(tests_payload, indent=2), encoding="utf-8")

    # Figure: 1x2 Spend vs Throughput Frontier + Top 10 Avoidable CO2 Countries
    configure_plot_style()
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.4))

    models = sorted(country24["healthcare_model"].unique())
    m_colors = [PALETTE["primary"], PALETTE["teal"], PALETTE["amber"], PALETTE["accent"], PALETTE["purple"]]
    for m, c in zip(models, m_colors):
        sub = country24[country24["healthcare_model"] == m]
        axes[0].scatter(
            sub["health_spend_per_capita_usd"],
            sub["throughput_index"],
            s=85,
            color=c,
            alpha=0.85,
            label=m,
            edgecolors="white",
            linewidth=0.7,
        )
    for _, row in country24.nlargest(4, "throughput_index").iterrows():
        axes[0].annotate(row["iso3"], (row["health_spend_per_capita_usd"], row["throughput_index"]), xytext=(5, 3), textcoords="offset points", fontsize=8)
    for _, row in country24.nlargest(3, "health_spend_per_capita_usd").iterrows():
        axes[0].annotate(row["iso3"], (row["health_spend_per_capita_usd"], row["throughput_index"]), xytext=(5, -8), textcoords="offset points", fontsize=8)

    axes[0].set_title("2024 Spend vs Throughput Frontier by Healthcare Model")
    axes[0].set_xlabel("Health Spend per Capita (USD)")
    axes[0].set_ylabel("Composite Throughput Index (0–100)")
    axes[0].legend(loc="lower right", fontsize=8)

    top10_co2 = country24.nlargest(10, "avoidable_co2_tonnes").sort_values("avoidable_co2_tonnes")
    axes[1].barh(top10_co2["country_name"], top10_co2["avoidable_co2_tonnes"] / 1000.0, color=PALETTE["teal"], alpha=0.88)
    axes[1].set_title("Top 10 Countries by 2024 Avoidable Carbon Footprint")
    axes[1].set_xlabel("Avoidable CO2 Emissions (Thousand Tonnes)")

    fig.suptitle(
        "Track 4: Health Spending Efficiency, System Models & Zero-Waste Carbon Footprint (2024)",
        fontsize=13.5,
        fontweight="bold",
        y=0.98,
    )
    fig.tight_layout(rect=[0, 0.04, 1, 0.94])
    add_synthetic_footer(fig)
    fig_path = figures_dir / "fig_track4_efficiency_sustainability.png"
    fig.savefig(fig_path, dpi=180)
    plt.close(fig)

    return {
        "total_avoidable_bed_days_2024_m": round(total_abd / 1e6, 2),
        "total_avoidable_co2_2024_kt": round(float(sys24["avoidable_co2_tonnes"].sum()) / 1e3, 1),
        "total_avoidable_waste_2024_kt": round(float(sys24["avoidable_waste_tonnes"].sum()) / 1e3, 2),
        "pareto_top_20pct_waste_share_pct": round(top20_share * 100.0, 1),
        "top_throughput_model": str(model24.iloc[0]["healthcare_model"]),
        "kruskal_throughput_p": round(float(kw_tp_p), 6),
        "figure": str(fig_path),
    }
