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

from src.config import SYNTHETIC_DATA_DISCLOSURE, ensure_project_dirs, get_settings
from src.optimisation.allocation import (
    ALL_STRATEGIES,
    AllocationResult,
    _generate_correlated_shock_draws,
    evaluate_post_allocation_pillars,
    solve_allocation_strategy,
)
from src.optimisation.scenarios import (
    HYPOTHETICAL_ASSUMPTION_DISCLOSURE,
    STRESS_SCENARIOS,
    OptimisationProblemData,
    build_dataset_country_problem,
    build_demonstration_problem,
)
from src.resilience.hri import ces_aggregate


def evaluate_strategy_out_of_sample(
    alloc_result: AllocationResult,
    problem: OptimisationProblemData,
    scenario_id: str,
    test_shocks: np.ndarray,
) -> dict[str, Any]:
    """
    Evaluate a solved allocation against identical out-of-sample correlated
    shock draws (n_test_draws, n_units, 3).
    """
    sc = STRESS_SCENARIOS[scenario_id]
    df = problem.units_df
    pop = df["population_thousands"].to_numpy(dtype=float)
    pop_w = pop / np.sum(pop)
    beta = problem.diminishing_rate_beta
    surge_buf = float(sc["surge_buffer_effectiveness"])

    x = alloc_result.alloc_matrix
    p_post = evaluate_post_allocation_pillars(x, problem)
    mitigation = 1.0 - surge_buf * (1.0 - np.exp(-beta * x))
    effective_shocks = test_shocks * mitigation[None, :, :]

    p_shocked = np.clip(p_post[None, :, :] - effective_shocks, 1e-3, 100.0)
    n_draws, n_units, _ = p_shocked.shape
    h_flat = ces_aggregate(p_shocked.reshape(-1, 3), problem.pillar_weights, rho=problem.ces_rho)
    h_draws = h_flat.reshape(n_draws, n_units)

    sys_hri_draws = np.sum(h_draws * pop_w[None, :], axis=1)
    worst_unit_draws = np.min(h_draws, axis=1)
    q10 = float(np.quantile(sys_hri_draws, 0.10))
    tail = sys_hri_draws[sys_hri_draws <= q10]
    cvar_10 = float(np.mean(tail)) if len(tail) > 0 else q10

    failing_mask = h_draws < problem.critical_failure_threshold
    prob_any_unit_failure = float(np.mean(np.any(failing_mask, axis=1)))
    prob_systemic_majority_failure = float(np.mean(np.mean(failing_mask, axis=1) > 0.50))
    exposed_pop_draws = np.sum(failing_mask * pop[None, :], axis=1)

    return {
        "strategy": alloc_result.strategy,
        "scenario_id": scenario_id,
        "scenario_label": sc["label"],
        "expected_system_hri": round(float(np.mean(sys_hri_draws)), 4),
        "std_system_hri": round(float(np.std(sys_hri_draws)), 4),
        "cvar_10_system_hri": round(cvar_10, 4),
        "expected_worst_unit_hri": round(float(np.mean(worst_unit_draws)), 4),
        "prob_any_unit_below_threshold": round(prob_any_unit_failure, 4),
        "prob_majority_units_below_threshold": round(prob_systemic_majority_failure, 4),
        "expected_population_exposed_thousands": round(float(np.mean(exposed_pop_draws)), 2),
        "is_feasible": alloc_result.validation.is_feasible,
    }


def compare_strategies_under_scenario(
    problem: OptimisationProblemData,
    scenario_id: str = "pandemic_surge",
    strategies: tuple[str, ...] = ALL_STRATEGIES,
    train_seed: int = 42,
    test_seed: int = 1042,
    n_train_draws: int = 120,
    n_test_draws: int = 400,
) -> dict[str, Any]:
    """
    Solve all requested strategies and evaluate them on identical held-out
    test shock draws (distinct seed from training draws).
    """
    if train_seed == test_seed:
        raise ValueError("train_seed and test_seed must be distinct for out-of-sample Monte Carlo evaluation.")

    test_shocks = _generate_correlated_shock_draws(
        problem, scenario_id=scenario_id, n_draws=n_test_draws, seed=test_seed
    )

    results_by_strategy: dict[str, AllocationResult] = {}
    comp_rows: list[dict[str, Any]] = []
    alloc_tables: list[pd.DataFrame] = []

    for strat in strategies:
        res = solve_allocation_strategy(
            problem=problem,
            strategy=strat,
            scenario_id=scenario_id,
            train_seed=train_seed,
            n_train_draws=n_train_draws,
        )
        results_by_strategy[strat] = res
        oos = evaluate_strategy_out_of_sample(res, problem, scenario_id=scenario_id, test_shocks=test_shocks)
        comp_rows.append(
            {
                **res.summary_metrics,
                "expected_system_hri_oos": oos["expected_system_hri"],
                "cvar_10_system_hri_oos": oos["cvar_10_system_hri"],
                "expected_worst_unit_hri_oos": oos["expected_worst_unit_hri"],
                "prob_any_unit_below_threshold": oos["prob_any_unit_below_threshold"],
                "prob_majority_units_below_threshold": oos["prob_majority_units_below_threshold"],
                "expected_population_exposed_thousands": oos["expected_population_exposed_thousands"],
            }
        )
        alloc_tables.append(res.unit_table)

    comp_df = pd.DataFrame(comp_rows)
    alloc_df = pd.concat(alloc_tables, ignore_index=True)

    return {
        "config_type": problem.config_type,
        "scenario_id": scenario_id,
        "train_seed": train_seed,
        "test_seed": test_seed,
        "n_train_draws": n_train_draws,
        "n_test_draws": n_test_draws,
        "comparison_df": comp_df,
        "allocations_df": alloc_df,
        "results_by_strategy": results_by_strategy,
        "assumption_disclosure": HYPOTHETICAL_ASSUMPTION_DISCLOSURE,
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }


def run_stress_sensitivity_analysis(
    problem: OptimisationProblemData,
    test_seed: int = 1042,
    n_test_draws: int = 300,
) -> pd.DataFrame:
    """Test sensitivity to shock severity, inter-unit correlation, and failure threshold."""
    base_res = solve_allocation_strategy(problem, strategy="baseline")
    util_res = solve_allocation_strategy(problem, strategy="utilitarian")
    maximin_res = solve_allocation_strategy(problem, strategy="maximin")
    robust_res = solve_allocation_strategy(
        problem, strategy="stochastic_risk_robust", scenario_id="compound_shock", train_seed=42
    )

    test_shocks_base = _generate_correlated_shock_draws(
        problem, scenario_id="compound_shock", n_draws=n_test_draws, seed=test_seed
    )

    grid = [
        ("baseline_compound", 1.0, 45.0),
        ("mild_shock_0.7x", 0.70, 45.0),
        ("severe_shock_1.35x", 1.35, 45.0),
        ("strict_threshold_50", 1.0, 50.0),
        ("relaxed_threshold_40", 1.0, 40.0),
    ]

    rows: list[dict[str, Any]] = []
    for label, sev_mult, thresh in grid:
        scaled_shocks = test_shocks_base * sev_mult
        mod_problem = OptimisationProblemData(
            config_type=problem.config_type,
            units_df=problem.units_df,
            total_budget=problem.total_budget,
            diminishing_rate_beta=problem.diminishing_rate_beta,
            min_allocation_per_unit=problem.min_allocation_per_unit,
            max_flow_pillar_budget_share=problem.max_flow_pillar_budget_share,
            critical_failure_threshold=thresh,
            ces_rho=problem.ces_rho,
            pillar_weights=problem.pillar_weights,
        )
        for res in (base_res, util_res, maximin_res, robust_res):
            oos = evaluate_strategy_out_of_sample(res, mod_problem, "compound_shock", scaled_shocks)
            rows.append(
                {
                    "sensitivity_case": label,
                    "shock_multiplier": sev_mult,
                    "critical_threshold": thresh,
                    "strategy": res.strategy,
                    "expected_system_hri": oos["expected_system_hri"],
                    "cvar_10_system_hri": oos["cvar_10_system_hri"],
                    "expected_worst_unit_hri": oos["expected_worst_unit_hri"],
                    "prob_any_unit_below_threshold": oos["prob_any_unit_below_threshold"],
                    "expected_population_exposed_thousands": oos["expected_population_exposed_thousands"],
                }
            )
    return pd.DataFrame(rows)


def _plot_optimisation_summary(
    country_comp_df: pd.DataFrame,
    multi_scenario_df: pd.DataFrame,
    out_path: Path,
) -> Path:
    plt.rcParams.update({"font.size": 9.0, "axes.grid": True, "grid.alpha": 0.25})
    fig, axes = plt.subplots(1, 3, figsize=(16.0, 5.2))

    # Panel 1: Equity-Efficiency Frontier (Expected System HRI vs Worst-Country HRI)
    ax = axes[0]
    for _, row in country_comp_df.iterrows():
        ax.scatter(row["expected_system_hri_oos"], row["expected_worst_unit_hri_oos"], s=65, color="#0f766e")
        ax.annotate(
            str(row["strategy"]),
            (row["expected_system_hri_oos"], row["expected_worst_unit_hri_oos"]),
            textcoords="offset points",
            xytext=(4, 4),
            fontsize=7.8,
        )
    ax.set_title("Equity–Efficiency Frontier (Pandemic Surge OOS)", fontweight="bold")
    ax.set_xlabel("Expected Population-Weighted System HRI")
    ax.set_ylabel("Expected Worst-Country HRI")

    # Panel 2: Lower-Tail CVaR_10 across Strategies
    ax = axes[1]
    sub = country_comp_df.sort_values("cvar_10_system_hri_oos", ascending=True)
    colors = ["#64748b" if s == "baseline" else "#1d4ed8" for s in sub["strategy"]]
    ax.barh(sub["strategy"], sub["cvar_10_system_hri_oos"], color=colors, alpha=0.88)
    ax.set_title("Downside Tail Resilience (10% CVaR System HRI)", fontweight="bold")
    ax.set_xlabel("CVaR_10 HRI (higher = stronger tail protection)")

    # Panel 3: Multi-Scenario Expected System HRI across Key Strategies
    ax = axes[2]
    key_strats = ["baseline", "equal_allocation", "utilitarian", "maximin", "stochastic_risk_robust"]
    piv = multi_scenario_df[multi_scenario_df["strategy"].isin(key_strats)].pivot(
        index="scenario_id", columns="strategy", values="expected_system_hri_oos"
    )
    piv.plot(kind="bar", ax=ax, width=0.78)
    ax.set_title("Out-of-Sample System HRI Across 4 Stress Scenarios", fontweight="bold")
    ax.set_ylabel("Expected System HRI")
    ax.tick_params(axis="x", rotation=20)
    ax.legend(fontsize=7.5, loc="lower right")

    fig.suptitle(
        "Stage 6 Decision Optimisation & Monte Carlo Stress-Testing (32-Country Dataset Integration)",
        fontsize=12.5,
        fontweight="bold",
        y=0.99,
    )
    fig.text(0.5, 0.01, HYPOTHETICAL_ASSUMPTION_DISCLOSURE, ha="center", fontsize=7.6, color="#475569")
    fig.tight_layout(rect=[0.0, 0.04, 1.0, 0.94])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    return out_path


def run_stage6_optimisation_pipeline(save_outputs: bool = True) -> dict[str, Any]:
    """
    Execute the canonical Stage 6 optimisation and Monte Carlo stress-testing suite
    for both the 32-country dataset configuration and the 6-region demonstration.
    """
    settings = ensure_project_dirs(get_settings())
    sim_dir = settings.outputs_dir / "simulations"
    sim_dir.mkdir(parents=True, exist_ok=True)

    country_problem = build_dataset_country_problem(total_budget=320.0, min_allocation_per_unit=1.5)
    demo_problem = build_demonstration_problem(total_budget=100.0, min_allocation_per_unit=2.0)

    # Evaluate all 8 strategies across all 4 scenarios on the 32-country dataset problem
    scenario_tables: list[pd.DataFrame] = []
    pandemic_pack: dict[str, Any] | None = None
    for sc_id in STRESS_SCENARIOS:
        pack = compare_strategies_under_scenario(
            problem=country_problem,
            scenario_id=sc_id,
            train_seed=42,
            test_seed=1042,
            n_train_draws=120,
            n_test_draws=400,
        )
        df_sc = pack["comparison_df"].copy()
        df_sc.insert(0, "scenario_id", sc_id)
        scenario_tables.append(df_sc)
        if sc_id == "pandemic_surge":
            pandemic_pack = pack

    assert pandemic_pack is not None
    multi_scenario_df = pd.concat(scenario_tables, ignore_index=True)

    # Also run the separated 6-region demonstration configuration
    demo_pack = compare_strategies_under_scenario(
        problem=demo_problem,
        scenario_id="pandemic_surge",
        train_seed=42,
        test_seed=1042,
        n_train_draws=120,
        n_test_draws=400,
    )

    # Run shock & threshold sensitivity analysis
    sens_df = run_stress_sensitivity_analysis(country_problem, test_seed=1042, n_test_draws=300)

    # Constraint validation summary across all solved strategies
    validation_records = {
        strat: res.validation.to_dict()
        for strat, res in pandemic_pack["results_by_strategy"].items()
    }

    summary_payload: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "code_version": "stage6_v1.0",
        "train_shock_seed": 42,
        "test_shock_seed": 1042,
        "n_train_draws": 120,
        "n_test_draws": 400,
        "assumption_disclosure": HYPOTHETICAL_ASSUMPTION_DISCLOSURE,
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
        "methodology_note": (
            "A high probability of at least one unit falling below the critical resilience threshold "
            "is NOT equivalent to system-wide collapse (compare prob_any_unit_below_threshold vs "
            "prob_majority_units_below_threshold)."
        ),
        "dataset_country_config": {
            "n_countries": int(len(country_problem.units_df)),
            "total_budget": country_problem.total_budget,
            "min_allocation_per_unit": country_problem.min_allocation_per_unit,
            "max_flow_pillar_budget_share": country_problem.max_flow_pillar_budget_share,
            "critical_failure_threshold": country_problem.critical_failure_threshold,
            "all_strategies_feasible": all(v["is_feasible"] for v in validation_records.values()),
            "constraint_validation": validation_records,
            "pandemic_surge_comparison": pandemic_pack["comparison_df"].to_dict(orient="records"),
        },
        "demonstration_six_region_config": {
            "n_regions": int(len(demo_problem.units_df)),
            "total_budget": demo_problem.total_budget,
            "pandemic_surge_comparison": demo_pack["comparison_df"].to_dict(orient="records"),
        },
    }

    if save_outputs:
        pandemic_pack["comparison_df"].to_csv(
            settings.outputs_tables_dir / "opt_strategy_comparison_countries.csv", index=False
        )
        pandemic_pack["allocations_df"].to_csv(
            settings.outputs_tables_dir / "opt_country_allocations_2025q1.csv", index=False
        )
        multi_scenario_df.to_csv(
            sim_dir / "opt_monte_carlo_multi_scenario.csv", index=False
        )
        demo_pack["comparison_df"].to_csv(
            sim_dir / "opt_demonstration_six_regions.csv", index=False
        )
        sens_df.to_csv(
            sim_dir / "opt_stress_sensitivity.csv", index=False
        )

        fig_path = _plot_optimisation_summary(
            country_comp_df=pandemic_pack["comparison_df"],
            multi_scenario_df=multi_scenario_df,
            out_path=settings.outputs_figures_dir / "fig_opt_strategy_stress_comparison.png",
        )
        summary_payload["figure_path"] = str(fig_path.relative_to(settings.project_root))

        (sim_dir / "opt_validation_and_summary.json").write_text(
            json.dumps(summary_payload, indent=2), encoding="utf-8"
        )

    return {
        "country_comparison_df": pandemic_pack["comparison_df"],
        "country_allocations_df": pandemic_pack["allocations_df"],
        "multi_scenario_df": multi_scenario_df,
        "demo_comparison_df": demo_pack["comparison_df"],
        "sensitivity_df": sens_df,
        "summary": summary_payload,
    }


if __name__ == "__main__":
    out = run_stage6_optimisation_pipeline(save_outputs=True)
    comp = out["country_comparison_df"]
    print("=== Stage 6 Decision Optimisation & Stress-Testing Complete ===")
    print(f"All strategies feasible: {out['summary']['dataset_country_config']['all_strategies_feasible']}")
    print("\n32-Country Pandemic Surge Strategy Comparison (Out-of-Sample):")
    cols = [
        "strategy",
        "pop_weighted_hri_post",
        "min_unit_hri_post",
        "expected_system_hri_oos",
        "cvar_10_system_hri_oos",
        "expected_worst_unit_hri_oos",
        "prob_any_unit_below_threshold",
        "prob_majority_units_below_threshold",
    ]
    print(comp[cols].to_string(index=False))
