from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, spearmanr

from src.resilience.hri import (
    FOUR_DIMENSION_WEIGHTS,
    HRIBounds,
    THREE_PILLAR_WEIGHTS,
    compute_hri_scores,
)

WEIGHTING_SCHEMES: list[dict[str, Any]] = [
    {
        "scheme_id": "baseline_balanced",
        "label": "Baseline Balanced (4D Spec + 3P CES rho=-0.5)",
        "dim_weights": dict(FOUR_DIMENSION_WEIGHTS),
        "pillar_weights": dict(THREE_PILLAR_WEIGHTS),
        "ces_rho": -0.5,
    },
    {
        "scheme_id": "equal_weights",
        "label": "Equal Weights (25%x4 / 33.3%x3)",
        "dim_weights": {
            "capacity_resilience": 0.25,
            "service_recovery": 0.25,
            "workforce_resilience": 0.25,
            "resource_utilisation": 0.25,
        },
        "pillar_weights": {
            "pillar_capacity": 1.0 / 3.0,
            "pillar_workforce": 1.0 / 3.0,
            "pillar_flow_utilisation": 1.0 / 3.0,
        },
        "ces_rho": -0.5,
    },
    {
        "scheme_id": "capacity_heavy",
        "label": "Capacity-Prioritised (45% Capacity)",
        "dim_weights": {
            "capacity_resilience": 0.45,
            "service_recovery": 0.20,
            "workforce_resilience": 0.20,
            "resource_utilisation": 0.15,
        },
        "pillar_weights": {
            "pillar_capacity": 0.50,
            "pillar_workforce": 0.25,
            "pillar_flow_utilisation": 0.25,
        },
        "ces_rho": -0.5,
    },
    {
        "scheme_id": "workforce_heavy",
        "label": "Workforce-Prioritised (45% Workforce)",
        "dim_weights": {
            "capacity_resilience": 0.20,
            "service_recovery": 0.20,
            "workforce_resilience": 0.45,
            "resource_utilisation": 0.15,
        },
        "pillar_weights": {
            "pillar_capacity": 0.25,
            "pillar_workforce": 0.50,
            "pillar_flow_utilisation": 0.25,
        },
        "ces_rho": -0.5,
    },
    {
        "scheme_id": "linear_substitutable",
        "label": "Linear Substitutable CES (rho=+1.0, Arithmetic Mean)",
        "dim_weights": dict(FOUR_DIMENSION_WEIGHTS),
        "pillar_weights": dict(THREE_PILLAR_WEIGHTS),
        "ces_rho": 1.0,
    },
    {
        "scheme_id": "bottleneck_strict",
        "label": "Strict Bottleneck Penalty CES (rho=-2.0)",
        "dim_weights": dict(FOUR_DIMENSION_WEIGHTS),
        "pillar_weights": dict(THREE_PILLAR_WEIGHTS),
        "ces_rho": -2.0,
    },
]


def run_hri_sensitivity_analysis(
    snapshot_df: pd.DataFrame,
    bounds: HRIBounds,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """
    Compare country and system HRI rankings across alternative weighting
    and CES substitution schemes against the baseline specification.
    """
    base_scored = compute_hri_scores(snapshot_df, bounds=bounds)
    base_country = (
        base_scored.groupby(["iso3", "country_name"], as_index=False)
        .agg(
            base_3p=("hri_3p_ces_score", "mean"),
            base_4d=("hri_4d_score", "mean"),
        )
        .sort_values("base_3p", ascending=False)
        .reset_index(drop=True)
    )
    base_country["base_rank"] = np.arange(1, len(base_country) + 1)
    base_top5 = set(base_country.head(5)["iso3"])
    base_bot5 = set(base_country.tail(5)["iso3"])

    rows: list[dict[str, Any]] = []
    for scheme in WEIGHTING_SCHEMES:
        scored = compute_hri_scores(
            snapshot_df,
            bounds=bounds,
            dim_weights=scheme["dim_weights"],
            pillar_weights=scheme["pillar_weights"],
            ces_rho=float(scheme["ces_rho"]),
        )
        c_df = (
            scored.groupby(["iso3", "country_name"], as_index=False)
            .agg(
                alt_3p=("hri_3p_ces_score", "mean"),
                alt_4d=("hri_4d_score", "mean"),
            )
            .sort_values("alt_3p", ascending=False)
            .reset_index(drop=True)
        )
        c_df["alt_rank"] = np.arange(1, len(c_df) + 1)
        merged = base_country.merge(c_df, on=["iso3", "country_name"])

        rank_shift = np.abs(merged["base_rank"] - merged["alt_rank"])
        sp_r, _ = spearmanr(merged["base_3p"], merged["alt_3p"])
        kt_r, _ = kendalltau(merged["base_rank"], merged["alt_rank"])
        top5_overlap = len(base_top5 & set(c_df.head(5)["iso3"]))
        bot5_overlap = len(base_bot5 & set(c_df.tail(5)["iso3"]))

        rows.append(
            {
                "scheme_id": scheme["scheme_id"],
                "label": scheme["label"],
                "ces_rho": float(scheme["ces_rho"]),
                "mean_country_hri_3p": round(float(c_df["alt_3p"].mean()), 4),
                "std_country_hri_3p": round(float(c_df["alt_3p"].std()), 4),
                "spearman_r_vs_baseline": round(float(sp_r), 4),
                "kendall_tau_vs_baseline": round(float(kt_r), 4),
                "mean_abs_rank_shift": round(float(rank_shift.mean()), 4),
                "max_abs_rank_shift": int(rank_shift.max()),
                "top5_country_overlap_of_5": int(top5_overlap),
                "bottom5_country_overlap_of_5": int(bot5_overlap),
            }
        )

    sens_df = pd.DataFrame(rows)
    summary = {
        "n_schemes_evaluated": int(len(sens_df)),
        "min_spearman_r": round(float(sens_df["spearman_r_vs_baseline"].min()), 4),
        "min_kendall_tau": round(float(sens_df["kendall_tau_vs_baseline"].min()), 4),
        "max_mean_rank_shift": round(float(sens_df["mean_abs_rank_shift"].max()), 4),
        "min_bottom5_overlap": int(sens_df["bottom5_country_overlap_of_5"].min()),
    }
    return sens_df, summary
