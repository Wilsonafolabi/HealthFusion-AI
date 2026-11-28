from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from src.optimisation.scenarios import OptimisationProblemData


@dataclass(frozen=True)
class ConstraintValidationReport:
    is_feasible: bool
    budget_used: float
    budget_limit: float
    budget_residual: float
    max_unit_cap_violation: float
    max_unit_floor_violation: float
    max_nonnegativity_violation: float
    flow_share_used: float
    flow_share_limit: float
    flow_share_violation: float
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_feasible": self.is_feasible,
            "budget_used": round(self.budget_used, 6),
            "budget_limit": round(self.budget_limit, 6),
            "budget_residual": round(self.budget_residual, 6),
            "max_unit_cap_violation": round(self.max_unit_cap_violation, 8),
            "max_unit_floor_violation": round(self.max_unit_floor_violation, 8),
            "max_nonnegativity_violation": round(self.max_nonnegativity_violation, 8),
            "flow_share_used": round(self.flow_share_used, 6),
            "flow_share_limit": round(self.flow_share_limit, 6),
            "flow_share_violation": round(self.flow_share_violation, 8),
            "details": self.details,
        }


def validate_allocation_constraints(
    alloc_matrix: np.ndarray,
    problem: OptimisationProblemData,
    enforce_unit_floor: bool = True,
    tol: float = 1e-4,
) -> ConstraintValidationReport:
    """
    Independently audit every mathematical constraint on an (n_units, 3)
    allocation matrix without relying on solver claims or post-hoc clipping.
    """
    x = np.asarray(alloc_matrix, dtype=float)
    df = problem.units_df
    n_units = len(df)
    if x.shape != (n_units, 3):
        raise ValueError(f"Expected allocation matrix shape ({n_units}, 3), got {x.shape}.")
    if not np.isfinite(x).all():
        raise ValueError("Allocation matrix contains NaN or Inf values.")

    nonneg_viol = float(np.max(np.maximum(0.0, -x)))

    budget_used = float(np.sum(x))
    budget_limit = float(problem.total_budget)
    budget_resid = budget_used - budget_limit

    unit_totals = np.sum(x, axis=1)
    unit_caps = df["max_cap_units"].to_numpy(dtype=float)
    cap_viol = float(np.max(np.maximum(0.0, unit_totals - unit_caps)))

    if enforce_unit_floor and problem.min_allocation_per_unit > 0.0:
        floor_viol = float(np.max(np.maximum(0.0, problem.min_allocation_per_unit - unit_totals)))
    else:
        floor_viol = 0.0

    flow_total = float(np.sum(x[:, 2]))
    flow_limit = float(problem.max_flow_pillar_budget_share * budget_limit)
    flow_viol = max(0.0, flow_total - flow_limit)
    flow_share_used = flow_total / max(budget_limit, 1e-9)

    is_feasible = bool(
        nonneg_viol <= tol
        and budget_resid <= tol
        and cap_viol <= tol
        and floor_viol <= tol
        and flow_viol <= tol
    )

    return ConstraintValidationReport(
        is_feasible=is_feasible,
        budget_used=budget_used,
        budget_limit=budget_limit,
        budget_residual=budget_resid,
        max_unit_cap_violation=cap_viol,
        max_unit_floor_violation=floor_viol,
        max_nonnegativity_violation=nonneg_viol,
        flow_share_used=flow_share_used,
        flow_share_limit=float(problem.max_flow_pillar_budget_share),
        flow_share_violation=flow_viol,
        details={
            "tolerance": tol,
            "enforce_unit_floor": enforce_unit_floor,
            "n_units": n_units,
        },
    )
