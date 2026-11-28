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
import statsmodels.formula.api as smf

from src.analytics.common import INCOME_ORDER, PALETTE, add_synthetic_footer, configure_plot_style
from src.config import SYNTHETIC_DATA_DISCLOSURE


def run_track3(
    annual_wf_df: pd.DataFrame,
    tables_dir: Path,
    figures_dir: Path,
) -> dict[str, Any]:
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    wf_metrics = [
        "doctors_per_1000",
        "nurses_per_1000",
        "vacancy_rate_pct",
        "burnout_index",
        "international_recruit_pct",
        "elective_wait_weeks",
        "ed_4hr_pct",
    ]

    # Annual trajectory by income group (strictly 1,484 Q4 rows, country-equal-weighted)
    by_year_income = (
        annual_wf_df.groupby(["survey_year", "income_group", "country_name"], as_index=False)[wf_metrics]
        .mean()
        .groupby(["survey_year", "income_group"], as_index=False)[wf_metrics]
        .mean()
    )
    by_year_income["income_group"] = pd.Categorical(by_year_income["income_group"], categories=INCOME_ORDER, ordered=True)
    by_year_income = by_year_income.sort_values(["survey_year", "income_group"]).round(3)
    by_year_income.to_csv(tables_dir / "track3_workforce_by_year_income.csv", index=False)

    # Pearson & Spearman correlations across exact 1,484 annual observations
    wf_drivers = ["vacancy_rate_pct", "burnout_index", "doctors_per_1000", "nurses_per_1000", "international_recruit_pct"]
    outcomes = ["elective_wait_weeks", "ed_4hr_pct", "icu_occupancy_pct", "readmission_30d_pct", "excess_mortality_per_100k"]

    corr_rows = []
    for drv in wf_drivers:
        for out in outcomes:
            pr, pp = stats.pearsonr(annual_wf_df[drv], annual_wf_df[out])
            sr, sp = stats.spearmanr(annual_wf_df[drv], annual_wf_df[out])
            corr_rows.append(
                {
                    "workforce_driver": drv,
                    "outcome_metric": out,
                    "pearson_r": round(float(pr), 4),
                    "pearson_p": round(float(pp), 6),
                    "spearman_rho": round(float(sr), 4),
                    "spearman_p": round(float(sp), 6),
                }
            )
    corr_df = pd.DataFrame(corr_rows)
    corr_df.to_csv(tables_dir / "track3_correlations.csv", index=False)

    # Panel OLS with income-group & year controls (HC3 robust standard errors)
    ols_wait = smf.ols(
        "elective_wait_weeks ~ burnout_index + vacancy_rate_pct + doctors_per_1000 + nurses_per_1000 + C(income_group) + C(survey_year)",
        data=annual_wf_df,
    ).fit(cov_type="HC3")

    ols_ed = smf.ols(
        "ed_4hr_pct ~ burnout_index + vacancy_rate_pct + doctors_per_1000 + nurses_per_1000 + C(income_group) + C(survey_year)",
        data=annual_wf_df,
    ).fit(cov_type="HC3")

    def _pack_ols(res) -> dict[str, Any]:
        return {
            "n_obs": int(res.nobs),
            "r2": round(float(res.rsquared), 4),
            "adj_r2": round(float(res.rsquared_adj), 4),
            "coefficients": {
                k: {
                    "beta": round(float(res.params[k]), 4),
                    "std_err": round(float(res.bse[k]), 4),
                    "p_value": round(float(res.pvalues[k]), 6),
                }
                for k in ["burnout_index", "vacancy_rate_pct", "doctors_per_1000", "nurses_per_1000"]
            },
        }

    ols_summary = {
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
        "panel_rows_exact_q4": int(len(annual_wf_df)),
        "elective_wait_weeks_model": _pack_ols(ols_wait),
        "ed_4hr_pct_model": _pack_ols(ols_ed),
    }
    (tables_dir / "track3_ols_summary.json").write_text(json.dumps(ols_summary, indent=2), encoding="utf-8")

    # Figure: 1x2 Burnout Trajectory + Vacancy vs Burnout Scatter (2024)
    configure_plot_style()
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.4))

    colors = [PALETTE["primary"], PALETTE["teal"], PALETTE["amber"], PALETTE["accent"]]
    for ig, color in zip(INCOME_ORDER, colors):
        sub = by_year_income[by_year_income["income_group"] == ig]
        axes[0].plot(sub["survey_year"], sub["burnout_index"], label=ig, color=color, marker="o", linewidth=2.2)
    axes[0].set_title("Annual Q4 Burnout Index by Income Group (2018–2024)")
    axes[0].set_xlabel("Survey Year")
    axes[0].set_ylabel("Burnout Index (0–100)")
    axes[0].legend(loc="best", fontsize=8.5)

    wf24 = annual_wf_df[annual_wf_df["survey_year"] == 2024]
    for ig, color in zip(INCOME_ORDER, colors):
        sub = wf24[wf24["income_group"] == ig]
        axes[1].scatter(
            sub["vacancy_rate_pct"],
            sub["burnout_index"],
            s=42,
            alpha=0.78,
            color=color,
            label=ig,
            edgecolors="white",
            linewidth=0.5,
        )
    # Trend line
    m, b = np.polyfit(wf24["vacancy_rate_pct"], wf24["burnout_index"], 1)
    xs = np.linspace(wf24["vacancy_rate_pct"].min(), wf24["vacancy_rate_pct"].max(), 50)
    r_vb, _ = stats.pearsonr(wf24["vacancy_rate_pct"], wf24["burnout_index"])
    axes[1].plot(xs, m * xs + b, color="#1E293B", linestyle="--", linewidth=1.8, label=f"OLS fit (r = {r_vb:.2f})")
    axes[1].set_title("2024 Clinical Vacancy Rate vs Burnout (n = 212 Systems)")
    axes[1].set_xlabel("Vacancy Rate (%)")
    axes[1].set_ylabel("Burnout Index (0–100)")
    axes[1].legend(loc="best", fontsize=8.5)

    fig.suptitle(
        "Track 3: Global Clinical Workforce Burnout & Vacancy Crisis (Exact Q4 Survey Panel)",
        fontsize=13.5,
        fontweight="bold",
        y=0.98,
    )
    fig.tight_layout(rect=[0, 0.04, 1, 0.94])
    add_synthetic_footer(fig)
    fig_path = figures_dir / "fig_track3_workforce_burnout.png"
    fig.savefig(fig_path, dpi=180)
    plt.close(fig)

    b18 = float(annual_wf_df[annual_wf_df["survey_year"] == 2018]["burnout_index"].mean())
    b24 = float(annual_wf_df[annual_wf_df["survey_year"] == 2024]["burnout_index"].mean())
    v18 = float(annual_wf_df[annual_wf_df["survey_year"] == 2018]["vacancy_rate_pct"].mean())
    v24 = float(annual_wf_df[annual_wf_df["survey_year"] == 2024]["vacancy_rate_pct"].mean())

    return {
        "n_q4_observations": int(len(annual_wf_df)),
        "burnout_mean_2018": round(b18, 2),
        "burnout_mean_2024": round(b24, 2),
        "vacancy_mean_2018": round(v18, 2),
        "vacancy_mean_2024": round(v24, 2),
        "vacancy_burnout_2024_r": round(float(r_vb), 3),
        "ols_wait_r2": ols_summary["elective_wait_weeks_model"]["r2"],
        "ols_ed4hr_r2": ols_summary["ed_4hr_pct_model"]["r2"],
        "figure": str(fig_path),
    }
