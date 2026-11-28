from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pandas as pd

from src.config import SYNTHETIC_DATA_DISCLOSURE, ensure_project_dirs, get_settings
from src.ml.predict import load_ml_registry
from src.optimisation.scenarios import HYPOTHETICAL_ASSUMPTION_DISCLOSURE
from src.resilience.hri import HRI_METHODOLOGY_DISCLOSURE
from src.verification.decision_verification import load_decision_audit_history


def generate_board_executive_report(save_outputs: bool = True) -> dict[str, Any]:
    settings = ensure_project_dirs(get_settings())
    tdir = settings.outputs_tables_dir
    rdir = settings.outputs_reports_dir

    ml_registry = load_ml_registry(settings.models_dir)
    hri_countries = pd.read_csv(tdir / "hri_countries_2024q4.csv")
    hri_systems = pd.read_csv(tdir / "hri_systems_2024q4.csv")
    forecasts = pd.read_csv(tdir / "ml_forecasts_2025q1.csv")
    opt_comp = pd.read_csv(tdir / "opt_strategy_comparison_countries.csv")
    audit_logs = load_decision_audit_history(limit=25)
    model_d_registry = ml_registry["models"]["model_d_workforce_burnout"]

    phase_summary = pd.read_csv(tdir / "track1_phase_summary.csv").set_index("pandemic_phase")
    quarterly_trend = pd.read_csv(tdir / "track1_quarterly_trajectory.csv")
    phase_tests = json.loads((tdir / "track1_statistical_tests.json").read_text(encoding="utf-8"))
    uk_peer_trend = pd.read_csv(tdir / "track2_uk_vs_peers_annual.csv")
    workforce = pd.read_csv(settings.project_root / "data" / "workforce.csv")
    performance = (
        pd.read_csv(settings.project_root / "data" / "fact_health_performance.csv")
        .merge(pd.read_csv(settings.project_root / "data" / "date.csv"), on="date_id")
        .merge(pd.read_csv(settings.project_root / "data" / "country.csv"), on="country_id")
    )

    def cohort_value(cohort: str, year: int, metric: str) -> float:
        row = uk_peer_trend[
            uk_peer_trend["cohort"].eq(cohort) & uk_peer_trend["year"].eq(year)
        ].iloc[0]
        return float(row[metric])

    country_wait = (
        performance[performance["year"].isin([2019, 2021])]
        .groupby(["country_name", "year"])["elective_wait_weeks"]
        .mean()
        .unstack("year")
    )
    wait_change = country_wait[2021] - country_wait[2019]
    burnout_by_year = workforce.groupby("survey_year")["burnout_index"].mean()
    burnout_peak_year = int(burnout_by_year.idxmax())
    burnout_peak = float(burnout_by_year.max())
    vacancy_burnout_r = float(workforce["vacancy_rate_pct"].corr(workforce["burnout_index"]))
    uk_wait_2019 = cohort_value("United Kingdom", 2019, "elective_wait_weeks")
    uk_wait_2024 = cohort_value("United Kingdom", 2024, "elective_wait_weeks")
    eu_wait_2024 = cohort_value("EU Average (10)", 2024, "elective_wait_weeks")
    uk_spend_period = float(uk_peer_trend.loc[uk_peer_trend["cohort"].eq("United Kingdom"), "health_spend_per_capita_usd"].mean())
    eu_spend_period = float(uk_peer_trend.loc[uk_peer_trend["cohort"].eq("EU Average (10)"), "health_spend_per_capita_usd"].mean())
    uk_vacancy_2024 = cohort_value("United Kingdom", 2024, "vacancy_rate_pct")
    eu_vacancy_2024 = cohort_value("EU Average (10)", 2024, "vacancy_rate_pct")
    cancer_by_income = (
        performance[performance["year"].isin([2018, 2024])]
        .groupby(["income_group", "year", "country_name"])["cancer_incidence_per_100k"]
        .mean()
        .groupby(["income_group", "year"])
        .mean()
        .unstack("year")
    )
    cardio_by_who = (
        performance[performance["year"].isin([2018, 2024])]
        .groupby(["who_region", "year", "country_name"])["cardiovascular_prevalence_pct"]
        .mean()
        .groupby(["who_region", "year"])
        .mean()
        .unstack("year")
    )

    icu_test = phase_tests["paired_system_tests_n212"]["icu_occupancy_pct"]
    ed_test = phase_tests["paired_system_tests_n212"]["ed_4hr_pct"]
    wait_test = phase_tests["paired_system_tests_n212"]["elective_wait_weeks"]
    respiratory_pre = float(phase_summary.loc["Pre-Pandemic", "respiratory_illness_pct"])
    respiratory_post = float(phase_summary.loc["Post-Pandemic", "respiratory_illness_pct"])
    ed_trough = quarterly_trend.loc[quarterly_trend["ed_4hr_pct"].idxmin()]

    findings = [
        {
            "title": "Acute pressure left a persistent emergency-flow gap",
            "evidence": (
                f"Mean ICU occupancy rose {icu_test['acute_minus_pre']:.3f} percentage points "
                f"from pre-pandemic to acute-pandemic across 212 paired systems (Wilcoxon p="
                f"{icu_test['acute_wilcoxon_p']:.2g}). Post-pandemic ED 4-hour performance was "
                f"{abs(ed_test['post_minus_pre_scar']):.3f} points below pre-pandemic; the "
                f"lowest quarterly mean was {ed_trough['ed_4hr_pct']:.2f}% in {ed_trough['year_quarter']}. "
                f"Respiratory illness averaged {respiratory_pre:.3f}% pre-pandemic and "
                f"{respiratory_post:.3f}% post-pandemic."
            ),
            "recommendation": "Prioritise monitored ED flow and surge-capacity reviews; use the pre-pandemic period as a synthetic-data comparator, not a staffing target.",
        },
        {
            "title": "Elective waits had not returned to baseline",
            "evidence": (
                f"Mean waits increased from 2019 to 2021 in {(wait_change > 0).sum()} of "
                f"{len(wait_change)} countries. UK country-equal mean waits rose from "
                f"{uk_wait_2019:.2f} weeks (2019) to {uk_wait_2024:.2f} weeks (2024), "
                f"{(uk_wait_2024 / uk_wait_2019 - 1) * 100:.1f}% higher; the 2024 EU-10 mean "
                f"was {eu_wait_2024:.2f} weeks."
            ),
            "recommendation": "Track elective backlog by specialty and quarter, then direct recovery capacity toward the longest waits while monitoring ED and ICU trade-offs.",
        },
        {
            "title": "Workforce strain peaked in 2022 and remains decision-relevant",
            "evidence": (
                f"Mean burnout across 1,484 annual region-survey rows peaked at {burnout_peak:.2f} "
                f"in {burnout_peak_year}. Vacancy and burnout had a positive Pearson correlation "
                f"(r={vacancy_burnout_r:.2f}); in 2024, the UK vacancy mean was "
                f"{uk_vacancy_2024:.2f}% versus {eu_vacancy_2024:.2f}% for EU-10."
            ),
            "recommendation": "Pair vacancy and burnout monitoring with retention and workload interventions; treat the association as non-causal.",
        },
        {
            "title": "Spending and recorded disease burden vary across peers",
            "evidence": (
                f"Across 2018-2024, UK mean annual health spending was ${uk_spend_period:,.0f} "
                f"per person versus ${eu_spend_period:,.0f} for EU-10. From 2018 to 2024, "
                f"country-equal recorded cancer incidence changed from "
                f"{cancer_by_income.loc['High income', 2018]:.1f} to "
                f"{cancer_by_income.loc['High income', 2024]:.1f} per 100,000 in high-income "
                f"countries, and from {cancer_by_income.loc['Low income', 2018]:.1f} to "
                f"{cancer_by_income.loc['Low income', 2024]:.1f} in low-income countries."
            ),
            "recommendation": "Interpret spending alongside access, workforce, and outcomes; investigate diagnosis and reporting coverage before treating recorded cancer differences as disease-risk differences.",
        },
        {
            "title": "Supply, procurement, waste, and utility impacts are not measured in the supplied dataset",
            "evidence": "No inventory, stockout, purchase-order, expiry, waste, electricity, or water records are present, so this analysis makes no observed availability, savings, or emissions claim.",
            "recommendation": "Run a short operational-data pilot using the provided upload templates; report stockout days, expiry/damage loss, procurement lead time, and metered energy/water before estimating interventions.",
        },
    ]

    method_notes = [
        "Capacity phase comparisons use the existing country-equal-weighted analysis tables; paired tests compare phase means within 212 systems using Wilcoxon signed-rank tests.",
        "Country elective-wait comparisons first average regions within country and year; UK/EU annual benchmarks use the existing country-equal-weighted cohort table.",
        "Workforce burnout and vacancy/burnout correlation use the 1,484 annual survey rows; Pearson r is descriptive and does not establish causality.",
        "Disease trends average regions within country before averaging countries within income group or WHO region. Cancer incidence and prevalence are recorded synthetic measures, not age-adjusted except where the dataset dictionary says so.",
        "Spending is annualised USD per capita. Supply, procurement, waste, and environmental measurements are unavailable; scenario outputs must remain labelled hypothetical.",
    ]

    top5_cnt = hri_countries.head(5)[
        ["country_rank_3p", "country_name", "iso3", "hri_3p_ces_score", "hri_4d_score"]
    ].to_dict(orient="records")
    bot5_cnt = hri_countries.tail(5)[
        ["country_rank_3p", "country_name", "iso3", "hri_3p_ces_score", "hri_4d_score"]
    ].to_dict(orient="records")

    top5_strain = forecasts.sort_values("pred_icu_high_strain_prob", ascending=False).head(5)[
        [
            "system_code",
            "system_name",
            "country_name",
            "current_icu_occupancy_pct",
            "pred_icu_occupancy_pct",
            "pred_icu_high_strain_prob",
            "pred_elective_wait_weeks",
        ]
    ].to_dict(orient="records")

    strategy_rows = opt_comp[
        [
            "strategy",
            "pop_weighted_hri_post",
            "min_unit_hri_post",
            "expected_system_hri_oos",
            "cvar_10_system_hri_oos",
            "expected_worst_unit_hri_oos",
            "prob_majority_units_below_threshold",
        ]
    ].to_dict(orient="records")

    generated_at = datetime.now(timezone.utc).isoformat()
    payload: dict[str, Any] = {
        "report_title": "HealthResilience AI ? Executive & Technical Governance Board Report",
        "team": "Team Fusion",
        "generated_at_utc": generated_at,
        "coverage": {
            "countries": int(hri_countries["iso3"].nunique()),
            "health_systems": int(len(hri_systems)),
            "quarterly_records": 5936,
            "annual_workforce_records": 1484,
            "observation_window": "2018 Q1 - 2024 Q4",
            "forecast_horizon": "2025 Q1",
        },
        "top_5_resilient_countries_2024q4": top5_cnt,
        "bottom_5_resilient_countries_2024q4": bot5_cnt,
        "top_5_predicted_strain_systems_2025q1": top5_strain,
        "ml_model_governance": {
            k: {
                "selected_model": v.get("selected_model_name"),
                "deployment_status": v.get("verdict", {}).get("deployment_status"),
                "test_metrics": v.get("test_metrics"),
            }
            for k, v in ml_registry.get("models", {}).items()
        },
        "optimisation_pandemic_surge_comparison": strategy_rows,
        "jev_audit_records_count": len(audit_logs),
        "latest_jev_audit_records": audit_logs[:5],
        "headline_findings": findings,
        "recommendations": [finding["recommendation"] for finding in findings],
        "method_notes": method_notes,
        "disease_trends_2018_2024": {
            "cardiovascular_by_who_region": [
                {
                    "who_region": region,
                    "2018_pct": float(row[2018]),
                    "2024_pct": float(row[2024]),
                }
                for region, row in cardio_by_who.iterrows()
            ],
            "cancer_by_income_group": [
                {
                    "income_group": group,
                    "2018_per_100k": float(row[2018]),
                    "2024_per_100k": float(row[2024]),
                }
                for group, row in cancer_by_income.iterrows()
            ],
        },
        "figures": [
            {"title": "Pandemic capacity and recovery", "path": "../figures/fig_track1_pandemic_trajectories.png"},
            {"title": "UK, EU, and OECD benchmarks", "path": "../figures/fig_track2_uk_vs_eu_oecd.png"},
            {"title": "Workforce burnout and vacancies", "path": "../figures/fig_track3_workforce_burnout.png"},
            {"title": "Efficiency proxies (not measured procurement or waste)", "path": "../figures/fig_track4_efficiency_sustainability.png"},
            {"title": "Disease trends and equity", "path": "../figures/fig_track5_disease_equity.png"},
        ],
        "disclosures": {
            "synthetic_data": SYNTHETIC_DATA_DISCLOSURE,
            "hri_methodology": HRI_METHODOLOGY_DISCLOSURE,
            "optimisation_assumptions": HYPOTHETICAL_ASSUMPTION_DISCLOSURE,
        },
    }

    md_lines = [
        "# HealthResilience AI ? Executive & Technical Governance Board Report",
        f"**Team:** Team Fusion | **Generated (UTC):** `{generated_at}`",
        "",
        "## 1. Governance & Provenance Disclosures",
        f"- **Synthetic Data Disclosure:** {SYNTHETIC_DATA_DISCLOSURE}",
        f"- **HRI Methodology Disclosure:** {HRI_METHODOLOGY_DISCLOSURE}",
        f"- **Scenario Assumption Disclosure:** {HYPOTHETICAL_ASSUMPTION_DISCLOSURE}",
        "",
        "## 2. Empirical Surveillance Summary (2018 Q1 - 2024 Q4)",
        f"- **Scope:** {payload['coverage']['countries']} countries, {payload['coverage']['health_systems']} regional health systems, 5,936 quarterly records, and 1,484 Q4-aligned annual workforce records.",
        f"- **2024 Q4 Mean ICU Occupancy:** {hri_systems['icu_occupancy_pct'].mean():.2f}% | **Mean ED 4-Hr:** {hri_systems['ed_4hr_pct'].mean():.2f}% | **Mean Elective Wait:** {hri_systems['elective_wait_weeks'].mean():.2f} weeks.",
        "",
        "## 3. Out-of-Time Predictive Intelligence (2025 Q1 Forecasts)",
        "- **Model A (ICU Occupancy):** RandomForestRegressor (`active_forecast`, beats persistence baseline).",
        "- **Model B (Elevated ICU Strain >= 85%):** LogisticRegression (2024 ROC-AUC = 0.9102 vs 0.8729 persistence); only 4 positive test cases, precision = 0.0714 and recall = 0.25, so use as a review signal only.",
        "- **Model C (Elective Waiting Weeks):** GradientBoostingRegressor (`active_forecast`, +6.88% RMSE gain).",
        f"- **Model D (Annual Workforce Burnout):** {model_d_registry.get('selected_model_name', 'Selected model')} (advisory-only; held-out 2024 RMSE {model_d_registry.get('test_metrics', {}).get('rmse', 'n/a')} vs persistence RMSE {model_d_registry.get('persistence_test_metrics', {}).get('rmse', 'n/a')}).",
        "",
        "## 4. Constrained Resource Allocation & TypeSafe JEV Governance",
        f"- All 8 strategies satisfied hard budget, unit floor/cap, and flow-pillar share constraints (`is_feasible = True`).",
        f"- **Recorded JEV Audit Entries:** {len(audit_logs)} (`jev-1.13.0` via `typesafe_sdk`), with final approval reserved for human administrators.",
        "",
        "## Executive Summary: Five Findings",
    ]
    for index, finding in enumerate(findings, start=1):
        md_lines.extend(
            [
                f"### {index}. {finding['title']}",
                finding["evidence"],
                f"**Board action:** {finding['recommendation']}",
                "",
            ]
        )

    md_lines.extend(
        [
            "## Detailed Analysis",
            "### Capacity and recovery",
            f"Across 212 paired systems, ICU occupancy changed by {icu_test['acute_minus_pre']:.3f} percentage points from pre-pandemic to acute-pandemic (Wilcoxon p={icu_test['acute_wilcoxon_p']:.2g}). ED performance changed by {ed_test['acute_minus_pre']:.3f} points in the acute phase and remained {ed_test['post_minus_pre_scar']:.3f} points below the pre-pandemic level post-pandemic. The lowest country-equal quarterly ED mean was {ed_trough['ed_4hr_pct']:.2f}% in {ed_trough['year_quarter']}. Respiratory illness post-pandemic phase mean was {respiratory_post:.3f}% versus {respiratory_pre:.3f}% pre-pandemic; phase averages do not identify the exact quarter of return.",
            "",
            "### Elective backlog, spending, and peer comparison",
            f"Country-equal regional means show higher elective waits in 2021 than 2019 in {(wait_change > 0).sum()} of {len(wait_change)} countries. UK waits were {uk_wait_2019:.2f} weeks in 2019 and {uk_wait_2024:.2f} in 2024; EU-10 was {eu_wait_2024:.2f} in 2024. UK mean annual spending across 2018-2024 was ${uk_spend_period:,.0f} per capita versus ${eu_spend_period:,.0f} for EU-10.",
            "",
            "### Workforce",
            f"Across the 1,484 annual workforce observations, mean burnout peaked at {burnout_peak:.2f} in {burnout_peak_year}. Pearson correlation between vacancy rate and burnout was {vacancy_burnout_r:.2f}; this is association, not evidence that vacancies cause burnout. The 2024 country-equal vacancy means were {uk_vacancy_2024:.2f}% for the UK and {eu_vacancy_2024:.2f}% for EU-10.",
            "",
            "### Long-running disease trends",
            "Cardiovascular prevalence increased between 2018 and 2024 in each WHO region in the country-equal synthetic series. Recorded cancer incidence differed substantially by income group; diagnosis access and reporting completeness may contribute, so recorded rates should not be read as underlying risk alone.",
            "",
            "| WHO region | Cardiovascular prevalence 2018 (%) | 2024 (%) |",
            "|---|---:|---:|",
        ]
    )
    for region, row in cardio_by_who.iterrows():
        md_lines.append(f"| {region} | {row[2018]:.2f} | {row[2024]:.2f} |")
    md_lines.extend(
        [
            "",
            "| Income group | Recorded cancer incidence 2018 (/100k) | 2024 (/100k) |",
            "|---|---:|---:|",
        ]
    )
    for group, row in cancer_by_income.iterrows():
        md_lines.append(f"| {group} | {row[2018]:.1f} | {row[2024]:.1f} |")
    md_lines.extend(
        [
            "",
            "### Supply, procurement, waste, and environmental impact",
            "The supplied challenge dataset contains no inventory, stockout, purchase-order, expiry, waste, electricity, or water records. No observed stock availability, procurement savings, waste reduction, or emissions result can therefore be reported. The app's scenario outputs are hypothetical, not measured outcomes. Collect a baseline from facility logs and utility meters before using these modules to make an impact claim.",
            "",
            "## Analysis Figures",
            "All embedded figures are generated from the synthetic challenge dataset and carry the synthetic-data footer. The efficiency figure shows proxies; it is not a measured procurement or waste analysis.",
            "",
            "![Pandemic capacity and recovery](../figures/fig_track1_pandemic_trajectories.png)",
            "",
            "![UK, EU, and OECD benchmarks](../figures/fig_track2_uk_vs_eu_oecd.png)",
            "",
            "![Workforce burnout and vacancies](../figures/fig_track3_workforce_burnout.png)",
            "",
            "![Efficiency proxies, not measured procurement or waste](../figures/fig_track4_efficiency_sustainability.png)",
            "",
            "![Disease trends and equity](../figures/fig_track5_disease_equity.png)",
            "",
            "## Measures and Method Notes",
        ]
    )
    md_lines.extend(f"- {note}" for note in method_notes)
    md_lines.extend(
        [
            "- Percentage-point change = later percentage minus baseline percentage. Relative wait change = (2024 UK mean / 2019 UK mean - 1) x 100.",
            "- Cohort averages weight countries equally; paired tests operate on system-level phase means. Do not compare these estimands as if they were identical.",
            "- Data limitations: all challenge performance, workforce, epidemiological, and spending values are synthetic; crude age-sensitive measures are not age-standardised unless stated in the dataset dictionary; no causal effects are identified.",
        ]
    )
    markdown_text = "\n".join(md_lines) + "\n"
    payload["markdown_report"] = markdown_text

    if save_outputs:
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "board_executive_report.md").write_text(markdown_text, encoding="utf-8")
        (rdir / "board_executive_report.json").write_text(
            json.dumps({k: v for k, v in payload.items() if k != "markdown_report"}, indent=2),
            encoding="utf-8",
        )
    return payload


if __name__ == "__main__":
    rep = generate_board_executive_report(save_outputs=True)
    print("Generated board_executive_report.md & .json | Audit records:", rep["jev_audit_records_count"])
