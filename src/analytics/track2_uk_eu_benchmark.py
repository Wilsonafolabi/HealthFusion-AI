from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from scipy import stats

from src.analytics.common import PALETTE, add_synthetic_footer, configure_plot_style


def run_track2(
    quarterly_df: pd.DataFrame,
    annual_wf_df: pd.DataFrame,
    tables_dir: Path,
    figures_dir: Path,
) -> dict[str, Any]:
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    perf_cols = [
        "elective_wait_weeks",
        "ed_4hr_pct",
        "icu_occupancy_pct",
        "beds_per_1000",
        "avg_length_of_stay_days",
        "readmission_30d_pct",
        "health_spend_per_capita_usd",
        "strain_score",
    ]
    wf_cols = [
        "doctors_per_1000",
        "nurses_per_1000",
        "vacancy_rate_pct",
        "burnout_index",
        "international_recruit_pct",
    ]

    def _agg_cohort(qdf: pd.DataFrame, wdf: pd.DataFrame, cohort_name: str) -> pd.DataFrame:
        p = (
            qdf.groupby(["year", "country_name"], as_index=False)[perf_cols]
            .mean()
            .groupby("year", as_index=False)[perf_cols]
            .mean()
        )
        w = (
            wdf.groupby(["survey_year", "country_name"], as_index=False)[wf_cols]
            .mean()
            .groupby("survey_year", as_index=False)[wf_cols]
            .mean()
            .rename(columns={"survey_year": "year"})
        )
        merged = p.merge(w, on="year", how="left")
        merged.insert(0, "cohort", cohort_name)
        return merged

    cohorts = [
        ("United Kingdom", quarterly_df["country_name"] == "United Kingdom", annual_wf_df["country_name"] == "United Kingdom"),
        ("EU Average (10)", quarterly_df["is_eu_member"], annual_wf_df["is_eu_member"]),
        ("OECD Average (21)", quarterly_df["is_oecd_member"], annual_wf_df["is_oecd_member"]),
        (
            "Non-UK High Income",
            (quarterly_df["income_group"] == "High income") & (quarterly_df["country_name"] != "United Kingdom"),
            (annual_wf_df["income_group"] == "High income") & (annual_wf_df["country_name"] != "United Kingdom"),
        ),
    ]

    annual_bench = pd.concat(
        [_agg_cohort(quarterly_df[qm], annual_wf_df[wm], name) for name, qm, wm in cohorts],
        ignore_index=True,
    ).round(3)
    annual_bench.to_csv(tables_dir / "track2_uk_vs_peers_annual.csv", index=False)

    # 2024 System-level Welch t-tests: UK systems vs EU systems
    sys24_perf = (
        quarterly_df[quarterly_df["year"] == 2024]
        .groupby(["system_id", "country_name", "is_eu_member"], as_index=False)[perf_cols]
        .mean()
    )
    sys24_wf = annual_wf_df[annual_wf_df["survey_year"] == 2024][["system_id"] + wf_cols]
    sys24 = sys24_perf.merge(sys24_wf, on="system_id", how="left")

    uk24 = sys24[sys24["country_name"] == "United Kingdom"]
    eu24 = sys24[sys24["is_eu_member"]]

    gap_rows = []
    for col in perf_cols + wf_cols:
        t_stat, p_val = stats.ttest_ind(uk24[col], eu24[col], equal_var=False)
        gap_rows.append(
            {
                "metric": col,
                "uk_2024_mean": round(float(uk24[col].mean()), 3),
                "eu_2024_mean": round(float(eu24[col].mean()), 3),
                "uk_minus_eu": round(float(uk24[col].mean() - eu24[col].mean()), 3),
                "welch_t": round(float(t_stat), 3),
                "p_value": round(float(p_val), 6),
                "significant_p05": bool(p_val < 0.05),
            }
        )
    gap_df = pd.DataFrame(gap_rows)
    gap_df.to_csv(tables_dir / "track2_uk_2024_gap_tests.csv", index=False)

    # Figure: 2x2 UK vs EU vs OECD Comparison
    configure_plot_style()
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 8.2), sharex=True)
    styles = {
        "United Kingdom": (PALETTE["accent"], "-", "o", 2.8),
        "EU Average (10)": (PALETTE["primary"], "-", "s", 2.2),
        "OECD Average (21)": (PALETTE["teal"], "--", "^", 2.0),
    }

    panels = [
        (axes[0, 0], "elective_wait_weeks", "Elective Wait Time (Weeks)"),
        (axes[0, 1], "ed_4hr_pct", "ED 4-Hour Compliance (%)"),
        (axes[1, 0], "vacancy_rate_pct", "Clinical Vacancy Rate (%) — Annual Q4"),
        (axes[1, 1], "health_spend_per_capita_usd", "Health Spend per Capita (USD)"),
    ]
    for ax, col, title in panels:
        for cohort_name, (color, ls, marker, lw) in styles.items():
            sub = annual_bench[annual_bench["cohort"] == cohort_name]
            ax.plot(sub["year"], sub[col], label=cohort_name, color=color, linestyle=ls, marker=marker, linewidth=lw)
        ax.set_title(title)
        ax.legend(loc="best", fontsize=8.5)

    fig.suptitle(
        "Track 2: United Kingdom Structural Benchmark vs EU & OECD Peers (2018–2024)",
        fontsize=13.5,
        fontweight="bold",
        y=0.98,
    )
    fig.tight_layout(rect=[0, 0.03, 1, 0.95])
    add_synthetic_footer(fig)
    fig_path = figures_dir / "fig_track2_uk_vs_eu_oecd.png"
    fig.savefig(fig_path, dpi=180)
    plt.close(fig)

    uk_18 = annual_bench[(annual_bench["cohort"] == "United Kingdom") & (annual_bench["year"] == 2018)].iloc[0]
    eu_18 = annual_bench[(annual_bench["cohort"] == "EU Average (10)") & (annual_bench["year"] == 2018)].iloc[0]
    uk_24 = annual_bench[(annual_bench["cohort"] == "United Kingdom") & (annual_bench["year"] == 2024)].iloc[0]
    eu_24 = annual_bench[(annual_bench["cohort"] == "EU Average (10)") & (annual_bench["year"] == 2024)].iloc[0]

    return {
        "uk_systems_count": int(len(uk24)),
        "eu_systems_count": int(len(eu24)),
        "wait_gap_uk_minus_eu_2018_weeks": round(float(uk_18["elective_wait_weeks"] - eu_18["elective_wait_weeks"]), 2),
        "wait_gap_uk_minus_eu_2024_weeks": round(float(uk_24["elective_wait_weeks"] - eu_24["elective_wait_weeks"]), 2),
        "vacancy_gap_uk_minus_eu_2024_pp": round(float(uk_24["vacancy_rate_pct"] - eu_24["vacancy_rate_pct"]), 2),
        "spend_gap_uk_minus_eu_2024_usd": round(float(uk_24["health_spend_per_capita_usd"] - eu_24["health_spend_per_capita_usd"]), 1),
        "figure": str(fig_path),
    }
