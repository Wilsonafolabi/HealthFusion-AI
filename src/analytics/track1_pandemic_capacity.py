from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from scipy import stats

from src.analytics.common import (
    AREA_ORDER,
    INCOME_ORDER,
    PALETTE,
    PHASE_ORDER,
    add_synthetic_footer,
    configure_plot_style,
)
from src.config import SYNTHETIC_DATA_DISCLOSURE


def run_track1(
    quarterly_df: pd.DataFrame,
    tables_dir: Path,
    figures_dir: Path,
) -> dict[str, Any]:
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    metrics = [
        "icu_occupancy_pct",
        "ed_4hr_pct",
        "elective_wait_weeks",
        "excess_mortality_per_100k",
        "respiratory_illness_pct",
        "avg_length_of_stay_days",
        "strain_score",
    ]

    # Country-equal-weighted quarterly trajectories
    country_q = (
        quarterly_df.groupby(["date_id", "year_quarter", "pandemic_phase", "country_name"], as_index=False)[metrics]
        .mean()
    )
    quarterly_traj = (
        country_q.groupby(["date_id", "year_quarter", "pandemic_phase"], as_index=False)[metrics]
        .mean()
        .sort_values("date_id")
        .round(3)
    )
    quarterly_traj.to_csv(tables_dir / "track1_quarterly_trajectory.csv", index=False)

    # Phase x Income Group summary (country-equal-weighted)
    country_phase = (
        quarterly_df.groupby(["pandemic_phase", "income_group", "country_name"], as_index=False)[metrics]
        .mean()
    )
    phase_income = (
        country_phase.groupby(["pandemic_phase", "income_group"], as_index=False)[metrics]
        .mean()
    )
    phase_income["pandemic_phase"] = pd.Categorical(phase_income["pandemic_phase"], categories=PHASE_ORDER, ordered=True)
    phase_income["income_group"] = pd.Categorical(phase_income["income_group"], categories=INCOME_ORDER, ordered=True)
    phase_income = phase_income.sort_values(["pandemic_phase", "income_group"]).round(3)
    phase_income.to_csv(tables_dir / "track1_phase_income_summary.csv", index=False)

    # Overall phase summary
    phase_overall = (
        country_phase.groupby("pandemic_phase", as_index=False)[metrics]
        .mean()
    )
    phase_overall["pandemic_phase"] = pd.Categorical(phase_overall["pandemic_phase"], categories=PHASE_ORDER, ordered=True)
    phase_overall = phase_overall.sort_values("pandemic_phase").round(3)
    phase_overall.to_csv(tables_dir / "track1_phase_summary.csv", index=False)

    # Area type disparity across phases
    area_phase = (
        quarterly_df.groupby(["pandemic_phase", "area_type"], as_index=False)[metrics]
        .mean()
    )
    area_phase["pandemic_phase"] = pd.Categorical(area_phase["pandemic_phase"], categories=PHASE_ORDER, ordered=True)
    area_phase["area_type"] = pd.Categorical(area_phase["area_type"], categories=AREA_ORDER, ordered=True)
    area_phase = area_phase.sort_values(["pandemic_phase", "area_type"]).round(3)
    area_phase.to_csv(tables_dir / "track1_area_disparity.csv", index=False)

    # Paired Wilcoxon signed-rank tests across all 212 systems:
    # (1) Pre-Pandemic vs Acute Pandemic, (2) Pre-Pandemic vs Post-Pandemic (scarring effect)
    sys_phase = quarterly_df.groupby(["system_id", "pandemic_phase"])[metrics].mean().unstack("pandemic_phase")
    stat_tests: dict[str, Any] = {
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
        "paired_system_tests_n212": {},
    }
    for m in ["icu_occupancy_pct", "ed_4hr_pct", "elective_wait_weeks", "excess_mortality_per_100k", "strain_score"]:
        pre = sys_phase[(m, "Pre-Pandemic")]
        acute = sys_phase[(m, "Acute Pandemic")]
        post = sys_phase[(m, "Post-Pandemic")]

        w_acute, p_acute = stats.wilcoxon(acute - pre)
        w_post, p_post = stats.wilcoxon(post - pre)
        stat_tests["paired_system_tests_n212"][m] = {
            "pre_mean": round(float(pre.mean()), 3),
            "acute_mean": round(float(acute.mean()), 3),
            "post_mean": round(float(post.mean()), 3),
            "acute_minus_pre": round(float((acute - pre).mean()), 3),
            "acute_wilcoxon_p": float(p_acute),
            "post_minus_pre_scar": round(float((post - pre).mean()), 3),
            "post_wilcoxon_p": float(p_post),
        }

    (tables_dir / "track1_statistical_tests.json").write_text(
        json.dumps(stat_tests, indent=2), encoding="utf-8"
    )

    # Figure: 2x2 Pandemic Capacity & Recovery Trajectories
    configure_plot_style()
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 8.2), sharex=True)
    x = range(len(quarterly_traj))
    labels = quarterly_traj["year_quarter"].tolist()
    acute_idx = quarterly_traj.index[quarterly_traj["pandemic_phase"] == "Acute Pandemic"].tolist()
    a_start, a_end = min(acute_idx), max(acute_idx)

    panels = [
        (axes[0, 0], "icu_occupancy_pct", "ICU Occupancy (%)", PALETTE["accent"], 85.0, "85% Surge Threshold"),
        (axes[0, 1], "elective_wait_weeks", "Elective Wait Time (Weeks)", PALETTE["primary"], None, None),
        (axes[1, 0], "ed_4hr_pct", "ED 4-Hour Target Compliance (%)", PALETTE["teal"], 95.0, "95% Target"),
        (axes[1, 1], "excess_mortality_per_100k", "Excess Mortality (per 100k)", PALETTE["purple"], 0.0, "Baseline (0)"),
    ]
    for ax, col, title, color, ref_val, ref_label in panels:
        ax.axvspan(a_start, a_end, color="#FEE2E2", alpha=0.55, label="Acute Pandemic")
        ax.plot(x, quarterly_traj[col], color=color, linewidth=2.4, marker="o", markersize=4)
        if ref_val is not None:
            ax.axhline(ref_val, color="#64748B", linestyle=":", linewidth=1.3, label=ref_label)
        ax.set_title(title)
        ax.legend(loc="best", fontsize=8.5)

    tick_pos = list(range(0, len(labels), 4))
    for ax in axes[1]:
        ax.set_xticks(tick_pos)
        ax.set_xticklabels([labels[i] for i in tick_pos], rotation=30, ha="right")

    fig.suptitle(
        "Track 1: Global Health System Pandemic Shock & Post-Pandemic Capacity Scarring (2018–2024)",
        fontsize=13.5,
        fontweight="bold",
        y=0.98,
    )
    fig.tight_layout(rect=[0, 0.03, 1, 0.95])
    add_synthetic_footer(fig)
    fig_path = figures_dir / "fig_track1_pandemic_trajectories.png"
    fig.savefig(fig_path, dpi=180)
    plt.close(fig)

    peak_icu_row = quarterly_traj.loc[quarterly_traj["icu_occupancy_pct"].idxmax()]
    peak_wait_row = quarterly_traj.loc[quarterly_traj["elective_wait_weeks"].idxmax()]
    return {
        "peak_icu_quarter": str(peak_icu_row["year_quarter"]),
        "peak_icu_pct": round(float(peak_icu_row["icu_occupancy_pct"]), 2),
        "peak_wait_quarter": str(peak_wait_row["year_quarter"]),
        "peak_wait_weeks": round(float(peak_wait_row["elective_wait_weeks"]), 2),
        "post_vs_pre_wait_scar_weeks": stat_tests["paired_system_tests_n212"]["elective_wait_weeks"]["post_minus_pre_scar"],
        "post_vs_pre_ed4hr_scar_pp": stat_tests["paired_system_tests_n212"]["ed_4hr_pct"]["post_minus_pre_scar"],
        "figure": str(fig_path),
    }
