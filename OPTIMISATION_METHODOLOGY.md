# Constrained Resource Optimisation & Monte Carlo Stress-Testing Methodology
> **Hypothetical Scenario Assumption Disclosure:** All budget envelopes, per-unit caps, effectiveness coefficients, and shock distributions are hypothetical scenario parameters, not observed costs or clinical treatment effects.

- **Objective & Aggregation:** Concave diminishing-returns pillar response aggregated via 3-Pillar CES (`rho = -0.5`, weights `0.35, 0.35, 0.30`).
- **Hard Constraints:** Global budget cap, per-unit floor/cap, and operational flow-pillar share cap (`<= 45%` of budget), audited independently without post-hoc clipping.
- **Strategies & Stress Scenarios:** 8 strategies (`baseline`, `equal_allocation`, `population_proportional`, `vulnerability_based`, `utilitarian`, `atkinson_equity`, `maximin`, `stochastic_risk_robust`) evaluated out-of-sample across 4 correlated stress scenarios.
