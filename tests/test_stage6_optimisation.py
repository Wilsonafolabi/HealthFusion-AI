from __future__ import annotations

import json

import numpy as np
import pytest

from src.config import get_settings
from src.optimisation.allocation import (
    ALL_STRATEGIES,
    evaluate_post_allocation_hri,
    solve_allocation_strategy,
)
from src.optimisation.scenarios import (
    build_dataset_country_problem,
    build_dataset_system_subset_problem,
    build_demonstration_problem,
)
from src.optimisation.simulation import compare_strategies_under_scenario, run_stage6_optimisation_pipeline
from src.optimisation.validation import validate_allocation_constraints


def test_zero_allocation_gives_zero_gain() -> None:
    prob = build_demonstration_problem()
    base = solve_allocation_strategy(prob, strategy="baseline")
    assert np.allclose(base.alloc_matrix, 0.0)
    assert np.isclose(base.objective_value, 0.0, atol=1e-6)


def test_all_strategies_satisfy_constraints_on_demo_and_dataset() -> None:
    for prob in (
        build_demonstration_problem(total_budget=100.0, min_allocation_per_unit=2.0),
        build_dataset_country_problem(total_budget=320.0, min_allocation_per_unit=1.5),
    ):
        base_hri = evaluate_post_allocation_hri(np.zeros((len(prob.units_df), 3)), prob)
        for strat in ALL_STRATEGIES:
            res = solve_allocation_strategy(prob, strategy=strat, scenario_id="pandemic_surge", train_seed=42)
            assert res.validation.is_feasible is True
            if strat != "baseline":
                assert np.isclose(res.summary_metrics["budget_allocated"], prob.total_budget, atol=1e-2)
                assert res.summary_metrics["pop_weighted_hri_post"] > float(np.mean(base_hri)) - 5.0


def test_validator_rejects_budget_and_flow_violations() -> None:
    prob = build_demonstration_problem(total_budget=100.0, min_allocation_per_unit=2.0, max_flow_pillar_budget_share=0.45)
    # Violates total budget (180 > 100) and flow cap (60 > 45)
    bad = np.full((6, 3), 10.0)
    rep = validate_allocation_constraints(bad, prob, enforce_unit_floor=True)
    assert rep.is_feasible is False
    assert rep.budget_residual > 0.0
    assert rep.flow_share_violation > 0.0


def test_out_of_sample_monte_carlo_reproducibility_and_seed_guard() -> None:
    prob = build_demonstration_problem()
    with pytest.raises(ValueError):
        compare_strategies_under_scenario(prob, train_seed=42, test_seed=42)

    p1 = compare_strategies_under_scenario(
        prob, scenario_id="compound_shock", strategies=("baseline", "utilitarian", "maximin"), train_seed=42, test_seed=1042, n_test_draws=100
    )
    p2 = compare_strategies_under_scenario(
        prob, scenario_id="compound_shock", strategies=("baseline", "utilitarian", "maximin"), train_seed=42, test_seed=1042, n_test_draws=100
    )
    assert p1["comparison_df"].equals(p2["comparison_df"])

    # Maximin should raise worst-region resilience relative to baseline
    c = p1["comparison_df"].set_index("strategy")
    assert c.loc["maximin", "min_unit_hri_post"] > c.loc["baseline", "min_unit_hri_post"]


def test_system_subset_problem_and_stage6_pipeline_outputs() -> None:
    sub_prob = build_dataset_system_subset_problem(country_iso3="GBR", total_budget=120.0, min_allocation_per_unit=1.0)
    res_gbr = solve_allocation_strategy(sub_prob, strategy="atkinson_equity")
    assert res_gbr.validation.is_feasible is True

    settings = get_settings()
    out = run_stage6_optimisation_pipeline(save_outputs=True)
    assert len(out["country_comparison_df"]) == 8
    assert len(out["multi_scenario_df"]) == 32  # 8 strategies x 4 scenarios

    expected = [
        settings.outputs_tables_dir / "opt_strategy_comparison_countries.csv",
        settings.outputs_tables_dir / "opt_country_allocations_2025q1.csv",
        settings.outputs_dir / "simulations" / "opt_monte_carlo_multi_scenario.csv",
        settings.outputs_dir / "simulations" / "opt_demonstration_six_regions.csv",
        settings.outputs_dir / "simulations" / "opt_stress_sensitivity.csv",
        settings.outputs_dir / "simulations" / "opt_validation_and_summary.json",
        settings.outputs_figures_dir / "fig_opt_strategy_stress_comparison.png",
    ]
    for fpath in expected:
        assert fpath.exists() and fpath.stat().st_size > 0

    meta = json.loads((settings.outputs_dir / "simulations" / "opt_validation_and_summary.json").read_text(encoding="utf-8"))
    assert meta["dataset_country_config"]["all_strategies_feasible"] is True
    assert "hypothetical" in meta["assumption_disclosure"].lower()
