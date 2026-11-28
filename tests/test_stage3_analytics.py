from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.analytics.run_all import run_all_analytics
from src.config import SYNTHETIC_DATA_DISCLOSURE


EXPECTED_TABLES = [
    "track1_quarterly_trajectory.csv",
    "track1_phase_summary.csv",
    "track1_phase_income_summary.csv",
    "track1_area_disparity.csv",
    "track1_statistical_tests.json",
    "track2_uk_vs_peers_annual.csv",
    "track2_uk_2024_gap_tests.csv",
    "track3_workforce_by_year_income.csv",
    "track3_correlations.csv",
    "track3_ols_summary.json",
    "track4_country_efficiency_2024.csv",
    "track4_model_comparison_2024.csv",
    "track4_pareto_waste_2024.csv",
    "track4_statistical_tests.json",
    "track5_who_region_disease_2024.csv",
    "track5_urban_rural_equity_2024.csv",
    "track5_inequality_metrics.json",
    "analytics_master_summary.json",
]

EXPECTED_FIGURES = [
    "fig_track1_pandemic_trajectories.png",
    "fig_track2_uk_vs_eu_oecd.png",
    "fig_track3_workforce_burnout.png",
    "fig_track4_efficiency_sustainability.png",
    "fig_track5_disease_equity.png",
]


def test_run_all_analytics_end_to_end(tmp_path: Path):
    t_dir = tmp_path / "tables"
    f_dir = tmp_path / "figures"
    summary = run_all_analytics(tables_dir=t_dir, figures_dir=f_dir)

    assert summary["synthetic_data_disclosure"] == SYNTHETIC_DATA_DISCLOSURE
    assert summary["dataset_scope"]["quarterly_rows"] == 5936
    assert summary["dataset_scope"]["annual_workforce_rows"] == 1484

    for fname in EXPECTED_TABLES:
        p = t_dir / fname
        assert p.exists() and p.stat().st_size > 0, f"Missing table: {fname}"
        if fname.endswith(".csv"):
            df = pd.read_csv(p)
            assert len(df) > 0
            assert int(df.isna().sum().sum()) == 0, f"Unexpected NaNs in {fname}"

    for fname in EXPECTED_FIGURES:
        p = f_dir / fname
        assert p.exists() and p.stat().st_size > 10_000, f"Missing/tiny figure: {fname}"

    # Verify Track 3 strictly used 1,484 annual Q4 rows (no quarterly duplication)
    ols = json.loads((t_dir / "track3_ols_summary.json").read_text(encoding="utf-8"))
    assert ols["panel_rows_exact_q4"] == 1484
    assert ols["elective_wait_weeks_model"]["n_obs"] == 1484

    # Verify Track 4 Pareto covers all 212 systems and terminates at 1.0
    pareto = pd.read_csv(t_dir / "track4_pareto_waste_2024.csv")
    assert len(pareto) == 212
    assert abs(float(pareto["cum_avoidable_bed_days_share"].iloc[-1]) - 1.0) < 1e-3

    # Verify Track 5 covers all 4 area types and 6 WHO regions
    area = pd.read_csv(t_dir / "track5_urban_rural_equity_2024.csv")
    who = pd.read_csv(t_dir / "track5_who_region_disease_2024.csv")
    assert len(area) == 4
    assert len(who) == 6
