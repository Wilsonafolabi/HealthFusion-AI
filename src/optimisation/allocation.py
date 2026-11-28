from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from src.optimisation.scenarios import STRESS_SCENARIOS, OptimisationProblemData
from src.optimisation.validation import ConstraintValidationReport, validate_allocation_constraints
from src.resilience.hri import ces_aggregate

ALL_STRATEGIES: tuple[str, ...] = (
    "baseline",
    "equal_allocation",
    "population_proportional",
    "vulnerability_based",
    "utilitarian",
    "atkinson_equity",
    "maximin",
    "stochastic_risk_robust",
)


@dataclass(frozen=True)
class AllocationResult:
    strategy: str
    solver_status: str
    solver_success: bool
    solver_message: str
    objective_value: float
    alloc_matrix: np.ndarray
    unit_table: pd.DataFrame
    summary_metrics: dict[str, Any]
    validation: ConstraintValidationReport


def evaluate_post_allocation_pillars(
    alloc_matrix: np.ndarray,
    problem: OptimisationProblemData,
) -> np.ndarray:
    """
    Concave diminishing-returns response function:
      P_post(i, p) = P_base(i, p) + alpha(i, p) * (1 - exp(-beta * x(i, p))) * (100 - P_base(i, p))
    At x = 0, gain is strictly 0. Marginal gain strictly decreases with x.
    """
    x = np.maximum(np.asarray(alloc_matrix, dtype=float), 0.0)
    df = problem.units_df
    p_base = df[["pillar_capacity", "pillar_workforce", "pillar_flow_utilisation"]].to_numpy(dtype=float)
    alpha = df[["effectiveness_capacity", "effectiveness_workforce", "effectiveness_flow"]].to_numpy(dtype=float)
    headroom = np.maximum(0.0, 100.0 - p_base)
    gain = alpha * (1.0 - np.exp(-problem.diminishing_rate_beta * x)) * headroom
    return np.clip(p_base + gain, 0.0, 100.0)


def evaluate_post_allocation_hri(
    alloc_matrix: np.ndarray,
    problem: OptimisationProblemData,
) -> np.ndarray:
    p_post = evaluate_post_allocation_pillars(alloc_matrix, problem)
    return ces_aggregate(p_post, problem.pillar_weights, rho=problem.ces_rho)


def _generate_correlated_shock_draws(
    problem: OptimisationProblemData,
    scenario_id: str,
    n_draws: int,
    seed: int,
) -> np.ndarray:
    """Generate correlated (n_draws, n_units, 3) positive shock draws."""
    if scenario_id not in STRESS_SCENARIOS:
        raise KeyError(f"Unknown stress scenario '{scenario_id}'.")
    sc = STRESS_SCENARIOS[scenario_id]
    df = problem.units_df
    n_units = len(df)
    rng = np.random.default_rng(seed)

    rho_spatial = float(sc["inter_unit_correlation"])
    vuln = df["vulnerability_index"].to_numpy(dtype=float)
    vuln_scale = 1.0 + float(sc["vulnerability_multiplier"]) * (vuln - 0.5)

    means = np.asarray(sc["pillar_shock_means"], dtype=float)
    stds = np.asarray(sc["pillar_shock_stds"], dtype=float)

    # Common global shock factor + idiosyncratic unit shock per pillar
    common = rng.standard_normal((n_draws, 1, 3))
    idio = rng.standard_normal((n_draws, n_units, 3))
    z = np.sqrt(rho_spatial) * common + np.sqrt(max(1.0 - rho_spatial, 0.0)) * idio

    shocks = means[None, None, :] + stds[None, None, :] * z
    shocks = np.maximum(0.0, shocks) * vuln_scale[None, :, None]
    return shocks


def _waterfill_unit_budgets(
    raw_weights: np.ndarray,
    total_budget: float,
    unit_floors: np.ndarray,
    unit_caps: np.ndarray,
) -> np.ndarray:
    """Exact feasible allocation of unit totals respecting floor <= u_i <= cap_i and sum(u) == B."""
    n = len(raw_weights)
    if np.sum(unit_floors) > total_budget + 1e-9:
        raise ValueError("Infeasible problem: sum of unit minimum floors exceeds total budget.")
    if np.sum(unit_caps) < total_budget - 1e-9:
        raise ValueError("Infeasible problem: sum of unit maximum caps is below total budget.")

    u = unit_floors.copy()
    rem = total_budget - float(np.sum(u))
    w = np.maximum(np.asarray(raw_weights, dtype=float), 1e-12)

    for _ in range(n + 5):
        if rem <= 1e-11:
            break
        free = (unit_caps - u) > 1e-11
        if not np.any(free):
            break
        w_free = np.where(free, w, 0.0)
        w_sum = float(np.sum(w_free))
        if w_sum <= 0.0:
            w_free = free.astype(float)
            w_sum = float(np.sum(w_free))
        step = rem * (w_free / w_sum)
        room = unit_caps - u
        actual_step = np.minimum(step, room)
        u += actual_step
        rem = total_budget - float(np.sum(u))
    return u


def _split_unit_totals_to_pillars(
    unit_totals: np.ndarray,
    problem: OptimisationProblemData,
    mode: str = "equal_pillars",
) -> np.ndarray:
    """Split each unit's budget across the 3 pillars while respecting the global flow-pillar cap."""
    df = problem.units_df
    n = len(df)
    p_base = df[["pillar_capacity", "pillar_workforce", "pillar_flow_utilisation"]].to_numpy(dtype=float)

    if mode == "equal_pillars":
        shares = np.full((n, 3), 1.0 / 3.0, dtype=float)
    elif mode == "deficit_weighted":
        deficits = np.maximum(1.0, 100.0 - p_base)
        shares = deficits / np.sum(deficits, axis=1, keepdims=True)
    else:
        raise ValueError(f"Unknown pillar split mode: {mode}")

    x = unit_totals[:, None] * shares
    flow_cap = problem.max_flow_pillar_budget_share * problem.total_budget
    flow_sum = float(np.sum(x[:, 2]))
    if flow_sum > flow_cap + 1e-9:
        excess = flow_sum - flow_cap
        scale = flow_cap / flow_sum
        removed = x[:, 2] * (1.0 - scale)
        x[:, 2] *= scale
        # Redistribute trimmed flow budget equally to capacity & workforce within each unit
        x[:, 0] += 0.5 * removed
        x[:, 1] += 0.5 * removed
    return x


def solve_allocation_strategy(
    problem: OptimisationProblemData,
    strategy: str,
    scenario_id: str = "pandemic_surge",
    train_seed: int = 42,
    n_train_draws: int = 120,
    atkinson_epsilon: float = 1.5,
    risk_penalty_lambda: float = 0.45,
) -> AllocationResult:
    """
    Solve or construct a validated resource allocation for a single strategy.
    Rejects any infeasible solution immediately via ConstraintValidationReport.
    """
    if strategy not in ALL_STRATEGIES:
        raise ValueError(f"Unknown strategy '{strategy}'. Expected one of {ALL_STRATEGIES}.")

    df = problem.units_df
    n = len(df)
    pop = df["population_thousands"].to_numpy(dtype=float)
    pop_w = pop / np.sum(pop)
    vuln = df["vulnerability_index"].to_numpy(dtype=float)
    unit_caps = df["max_cap_units"].to_numpy(dtype=float)
    unit_floors = np.full(n, problem.min_allocation_per_unit, dtype=float)

    hri_base = evaluate_post_allocation_hri(np.zeros((n, 3), dtype=float), problem)

    if strategy == "baseline":
        x_opt = np.zeros((n, 3), dtype=float)
        status, success, msg = "analytic_zero_baseline", True, "Zero-intervention baseline."
        enforce_floor = False
    elif strategy == "equal_allocation":
        u = _waterfill_unit_budgets(np.ones(n), problem.total_budget, unit_floors, unit_caps)
        x_opt = _split_unit_totals_to_pillars(u, problem, mode="equal_pillars")
        status, success, msg = "analytic_equal_feasible", True, "Equal per-unit allocation."
        enforce_floor = True
    elif strategy == "population_proportional":
        u = _waterfill_unit_budgets(pop_w, problem.total_budget, unit_floors, unit_caps)
        x_opt = _split_unit_totals_to_pillars(u, problem, mode="deficit_weighted")
        status, success, msg = "analytic_pop_feasible", True, "Population-proportional allocation."
        enforce_floor = True
    elif strategy == "vulnerability_based":
        risk_w = vuln * (100.0 - hri_base)
        u = _waterfill_unit_budgets(risk_w, problem.total_budget, unit_floors, unit_caps)
        x_opt = _split_unit_totals_to_pillars(u, problem, mode="deficit_weighted")
        status, success, msg = "analytic_vuln_feasible", True, "Vulnerability-weighted allocation."
        enforce_floor = True
    else:
        # Constrained non-linear optimization via SLSQP with multi-start verification
        enforce_floor = True
        p_base = df[["pillar_capacity", "pillar_workforce", "pillar_flow_utilisation"]].to_numpy(dtype=float)
        alpha = df[["effectiveness_capacity", "effectiveness_workforce", "effectiveness_flow"]].to_numpy(dtype=float)
        headroom = np.maximum(0.0, 100.0 - p_base)
        beta = problem.diminishing_rate_beta
        w_pillars = problem.pillar_weights
        rho = problem.ces_rho

        train_shocks = (
            _generate_correlated_shock_draws(problem, scenario_id=scenario_id, n_draws=n_train_draws, seed=train_seed)
            if strategy == "stochastic_risk_robust"
            else None
        )
        surge_buf = float(STRESS_SCENARIOS[scenario_id]["surge_buffer_effectiveness"])

        def _hri_vec(x_flat: np.ndarray) -> np.ndarray:
            x = x_flat.reshape(n, 3)
            p_post = np.clip(p_base + alpha * (1.0 - np.exp(-beta * x)) * headroom, 1e-3, 100.0)
            inner = np.sum(w_pillars[None, :] * (p_post ** rho), axis=1)
            return inner ** (1.0 / rho)

        def _objective(z: np.ndarray) -> float:
            if strategy == "maximin":
                x_flat = z[:-1]
                t_floor = z[-1]
                # Maximise worst-unit HRI with small utilitarian tie-breaker
                h = _hri_vec(x_flat)
                return -(t_floor + 0.02 * float(np.sum(pop_w * h)))

            h = _hri_vec(z)
            if strategy == "utilitarian":
                gain = h - hri_base
                return -float(np.sum(pop_w * gain))

            if strategy == "atkinson_equity":
                h_safe = np.maximum(h, 1.0)
                if abs(atkinson_epsilon - 1.0) < 1e-6:
                    welfare = float(np.sum(pop_w * np.log(h_safe)))
                else:
                    welfare = float(np.sum(pop_w * (h_safe ** (1.0 - atkinson_epsilon)) / (1.0 - atkinson_epsilon)))
                return -welfare

            if strategy == "stochastic_risk_robust":
                assert train_shocks is not None
                x = z.reshape(n, 3)
                p_post = evaluate_post_allocation_pillars(x, problem)
                # Mitigate shock proportionally to allocated buffer
                mitigation = 1.0 - surge_buf * (1.0 - np.exp(-beta * x))
                effective_shocks = train_shocks * mitigation[None, :, :]
                p_shocked = np.clip(p_post[None, :, :] - effective_shocks, 1e-3, 100.0)
                inner = np.sum(w_pillars[None, None, :] * (p_shocked ** rho), axis=2)
                h_draws = inner ** (1.0 / rho)  # (n_draws, n_units)
                sys_draws = np.sum(h_draws * pop_w[None, :], axis=1)
                expected_sys = float(np.mean(sys_draws))
                q10 = float(np.quantile(sys_draws, 0.10))
                tail = sys_draws[sys_draws <= q10]
                cvar10 = float(np.mean(tail)) if len(tail) > 0 else q10
                shortfall = max(0.0, problem.critical_failure_threshold - cvar10)
                return -(expected_sys - risk_penalty_lambda * shortfall)

            raise ValueError(f"Unhandled strategy: {strategy}")

        # Build feasible starting points (equal & vulnerability-weighted)
        u_eq = _waterfill_unit_budgets(np.ones(n), problem.total_budget, unit_floors, unit_caps)
        x0_eq = _split_unit_totals_to_pillars(u_eq, problem, mode="equal_pillars").ravel()

        u_vu = _waterfill_unit_budgets(vuln * (100.0 - hri_base), problem.total_budget, unit_floors, unit_caps)
        x0_vu = _split_unit_totals_to_pillars(u_vu, problem, mode="deficit_weighted").ravel()

        flow_limit = problem.max_flow_pillar_budget_share * problem.total_budget

        if strategy == "maximin":
            bounds = [(0.0, float(unit_caps[i])) for i in range(n) for _ in range(3)] + [(0.0, 100.0)]
            constraints: list[dict[str, Any]] = [
                {"type": "eq", "fun": lambda z: problem.total_budget - float(np.sum(z[:-1]))},
                {"type": "ineq", "fun": lambda z: flow_limit - float(np.sum(z[:-1].reshape(n, 3)[:, 2]))},
                {"type": "ineq", "fun": lambda z: unit_caps - np.sum(z[:-1].reshape(n, 3), axis=1)},
                {"type": "ineq", "fun": lambda z: np.sum(z[:-1].reshape(n, 3), axis=1) - unit_floors},
                {"type": "ineq", "fun": lambda z: _hri_vec(z[:-1]) - z[-1]},
            ]
            starts = [
                np.append(x0_eq, float(np.min(evaluate_post_allocation_hri(x0_eq.reshape(n, 3), problem)))),
                np.append(x0_vu, float(np.min(evaluate_post_allocation_hri(x0_vu.reshape(n, 3), problem)))),
            ]
        else:
            bounds = [(0.0, float(unit_caps[i])) for i in range(n) for _ in range(3)]
            constraints = [
                {"type": "eq", "fun": lambda z: problem.total_budget - float(np.sum(z))},
                {"type": "ineq", "fun": lambda z: flow_limit - float(np.sum(z.reshape(n, 3)[:, 2]))},
                {"type": "ineq", "fun": lambda z: unit_caps - np.sum(z.reshape(n, 3), axis=1)},
                {"type": "ineq", "fun": lambda z: np.sum(z.reshape(n, 3), axis=1) - unit_floors},
            ]
            starts = [x0_eq, x0_vu]

        best_res = None
        best_val = float("inf")
        for z0 in starts:
            res = minimize(
                _objective,
                z0,
                method="SLSQP",
                bounds=bounds,
                constraints=constraints,
                options={"maxiter": 350, "ftol": 1e-8},
            )
            cand_x = res.x[:-1].reshape(n, 3) if strategy == "maximin" else res.x.reshape(n, 3)
            # Clean numerical zero-noise (-1e-14) without altering feasible interior
            cand_x = np.where((cand_x < 0.0) & (cand_x > -1e-7), 0.0, cand_x)
            val_rep = validate_allocation_constraints(cand_x, problem, enforce_unit_floor=True, tol=1e-3)
            if val_rep.is_feasible and float(res.fun) < best_val:
                best_val = float(res.fun)
                best_res = (res, cand_x)

        if best_res is None:
            raise RuntimeError(f"Solver failed to find a feasible solution for strategy '{strategy}'.")

        opt_res, x_opt = best_res
        status = f"slsqp_status_{opt_res.status}"
        success = bool(opt_res.success)
        msg = str(opt_res.message)

    val_report = validate_allocation_constraints(x_opt, problem, enforce_unit_floor=enforce_floor, tol=1e-3)
    if not val_report.is_feasible:
        raise RuntimeError(f"Constraint validation failed for '{strategy}': {val_report.to_dict()}")

    p_post = evaluate_post_allocation_pillars(x_opt, problem)
    hri_post = ces_aggregate(p_post, problem.pillar_weights, rho=problem.ces_rho)
    hri_gain = hri_post - hri_base

    unit_table = df[
        [
            "unit_id",
            "unit_code",
            "unit_name",
            "group_label",
            "population_thousands",
            "vulnerability_index",
            "predicted_strain_prob",
        ]
    ].copy()
    unit_table["strategy"] = strategy
    unit_table["alloc_capacity"] = np.round(x_opt[:, 0], 4)
    unit_table["alloc_workforce"] = np.round(x_opt[:, 1], 4)
    unit_table["alloc_flow"] = np.round(x_opt[:, 2], 4)
    unit_table["alloc_total"] = np.round(np.sum(x_opt, axis=1), 4)
    unit_table["hri_baseline"] = np.round(hri_base, 4)
    unit_table["hri_post_allocation"] = np.round(hri_post, 4)
    unit_table["hri_gain"] = np.round(hri_gain, 4)

    pop_weighted_hri = float(np.sum(pop_w * hri_post))
    pop_weighted_gain = float(np.sum(pop_w * hri_gain))

    summary_metrics = {
        "strategy": strategy,
        "solver_status": status,
        "solver_success": success,
        "budget_allocated": round(float(np.sum(x_opt)), 4),
        "mean_hri_post": round(float(np.mean(hri_post)), 4),
        "pop_weighted_hri_post": round(pop_weighted_hri, 4),
        "pop_weighted_hri_gain": round(pop_weighted_gain, 4),
        "min_unit_hri_post": round(float(np.min(hri_post)), 4),
        "max_unit_hri_post": round(float(np.max(hri_post)), 4),
        "hri_std_across_units": round(float(np.std(hri_post)), 4),
        "units_below_critical_threshold": int(np.sum(hri_post < problem.critical_failure_threshold)),
        "is_feasible": val_report.is_feasible,
    }

    return AllocationResult(
        strategy=strategy,
        solver_status=status,
        solver_success=success,
        solver_message=msg,
        objective_value=round(pop_weighted_gain, 6),
        alloc_matrix=x_opt,
        unit_table=unit_table,
        summary_metrics=summary_metrics,
        validation=val_report,
    )
