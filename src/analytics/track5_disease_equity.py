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

from src.analytics.common import (
    AREA_ORDER,
    PALETTE,
    add_synthetic_footer,
    configure_plot_style,
    gini_coefficient,
)
from src.config import SYNTHETIC_DATA_DISCLOSURE


def run_track5(
    quarterly_df: pd.DataFrame,
    annual_wf_df: pd.DataFrame,
    tables_dir: Path,
    figures_dir: Path,
) -> dict[str, Any]:
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    disease_cols = [
        "cardiovascular_prevalence_pct",
        "diabetes_prevalence_pct",
        "cancer_incidence_per_100k",
        "respiratory_illness_pct",
        "mortality_per_1000",
        "excess_mortality_per_100k",
    ]
    equity_cols = [
        "beds_per_1000",
        "elective_wait_weeks",
        "ed_4hr_pct",
        "icu_occupancy_pct",
        "mortality_per_1000",
        "excess_mortality_per_100k",
        "strain_score",
    ]

    df24 = quarterly_df[quarterly_df["year"] == 2024].copy()
    wf24 = annual_wf_df[annual_wf_df["survey_year"] == 2024][
        ["system_id", "doctors_per_1000", "nurses_per_1000", "vacancy_rate_pct", "burnout_index"]
    ]

    sys24 = (
        df24.groupby(["system_id", "country_name", "who_region", "income_group", "area_type"], as_index=False)[
            list(dict.fromkeys(disease_cols + equity_cols))
        ]
        .mean()
        .merge(wf24, on="system_id", how="left")
    )

    # WHO region disease profile (country-equal-weighted)
    who_disease = (
        sys24.groupby(["who_region", "country_name"], as_index=False)[disease_cols]
        .mean()
        .groupby("who_region", as_index=False)[disease_cols]
        .mean()
        .sort_values("mortality_per_1000", ascending=False)
        .round(3)
    )
    who_disease.to_csv(tables_dir / "track5_who_region_disease_2024.csv", index=False)

    # Urban/Rural equity table across the 4 balanced area types (53 systems each)
    area_cols = equity_cols + ["doctors_per_1000", "nurses_per_1000", "vacancy_rate_pct", "burnout_index"]
    area_equity = sys24.groupby("area_type", as_index=False)[area_cols].mean()
    area_equity["area_type"] = pd.Categorical(area_equity["area_type"], categories=AREA_ORDER, ordered=True)
    area_equity = area_equity.sort_values("area_type").round(3)
    area_equity.to_csv(tables_dir / "track5_urban_rural_equity_2024.csv", index=False)

    # Rural vs Metropolitan Welch t-tests + Global Gini inequality across 212 systems
    metro = sys24[sys24["area_type"] == "Metropolitan"]
    rural = sys24[sys24["area_type"] == "Rural"]

    rural_metro_gaps: dict[str, Any] = {}
    for col in ["beds_per_1000", "doctors_per_1000", "nurses_per_1000", "elective_wait_weeks", "ed_4hr_pct", "mortality_per_1000", "strain_score"]:
        t_stat, p_val = stats.ttest_ind(rural[col], metro[col], equal_var=False)
        rural_metro_gaps[col] = {
            "metro_mean": round(float(metro[col].mean()), 3),
            "rural_mean": round(float(rural[col].mean()), 3),
            "rural_minus_metro": round(float(rural[col].mean() - metro[col].mean()), 3),
            "welch_p": round(float(p_val), 6),
        }

    gini_metrics = {
        col: round(gini_coefficient(sys24[col]), 4)
        for col in ["beds_per_1000", "doctors_per_1000", "nurses_per_1000", "elective_wait_weeks", "mortality_per_1000", "strain_score"]
    }

    inequality_payload = {
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
        "rural_vs_metropolitan_2024": rural_metro_gaps,
        "gini_across_212_systems_2024": gini_metrics,
    }
    (tables_dir / "track5_inequality_metrics.json").write_text(
        json.dumps(inequality_payload, indent=2), encoding="utf-8"
    )

    # Figure: 1x2 WHO Region Disease Burden + Urban-Rural Capacity & Wait Equity
    configure_plot_style()
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.4))

    short_who = who_disease["who_region"].str.replace(" Region", "", regex=False).str.replace("Region of the ", "", regex=False)
    y = np.arange(len(short_who))
    bar_h = 0.36
    axes[0].barh(y - bar_h / 2, who_disease["cardiovascular_prevalence_pct"], height=bar_h, color=PALETTE["accent"], label="Cardiovascular (%)")
    axes[0].barh(y + bar_h / 2, who_disease["diabetes_prevalence_pct"], height=bar_h, color=PALETTE["primary"], label="Diabetes (%)")
    axes[0].set_yticks(y)
    axes[0].set_yticklabels(short_who)
    axes[0].invert_yaxis()
    axes[0].set_title("2024 Chronic Disease Prevalence by WHO Region")
    axes[0].set_xlabel("Prevalence (%)")
    axes[0].legend(loc="best", fontsize=8.5)

    x_area = np.arange(len(area_equity))
    w = 0.35
    ax2 = axes[1]
    ax2_twin = ax2.twinx()
    b1 = ax2.bar(x_area - w / 2, area_equity["doctors_per_1000"], width=w, color=PALETTE["teal"], label="Doctors / 1,000")
    b2 = ax2_twin.bar(x_area + w / 2, area_equity["elective_wait_weeks"], width=w, color=PALETTE["amber"], label="Elective Wait (wks)")
    ax2.set_xticks(x_area)
    ax2.set_xticklabels(area_equity["area_type"])
    ax2.set_ylabel("Doctors per 1,000 Population", color=PALETTE["teal"])
    ax2_twin.set_ylabel("Elective Wait Time (Weeks)", color="#B7791F")
    ax2.set_title("2024 Sub-National Urban/Rural Workforce & Access Gradient")
    ax2_twin.grid(False)
    lines = [b1, b2]
    ax2.legend(lines, ["Doctors / 1,000", "Elective Wait (wks)"], loc="upper right", fontsize=8.5)

    fig.suptitle(
        "Track 5: Chronic Disease Burden & Sub-National Healthcare Equity (2024)",
        fontsize=13.5,
        fontweight="bold",
        y=0.98,
    )
    fig.tight_layout(rect=[0, 0.04, 1, 0.94])
    add_synthetic_footer(fig)
    fig_path = figures_dir / "fig_track5_disease_equity.png"
    fig.savefig(fig_path, dpi=180)
    plt.close(fig)

    return {
        "rural_minus_metro_doctors_per_1000": rural_metro_gaps["doctors_per_1000"]["rural_minus_metro"],
        "rural_minus_metro_wait_weeks": rural_metro_gaps["elective_wait_weeks"]["rural_minus_metro"],
        "rural_minus_metro_beds_per_1000": rural_metro_gaps["beds_per_1000"]["rural_minus_metro"],
        "gini_doctors_per_1000": gini_metrics["doctors_per_1000"],
        "gini_beds_per_1000": gini_metrics["beds_per_1000"],
        "highest_mortality_who_region": str(who_disease.iloc[0]["who_region"]),
        "figure": str(fig_path),
    }
