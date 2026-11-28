# Model Card ? HealthResilience AI Predictive Intelligence (2025 Q1)
> **Synthetic Data Disclosure:** All training and evaluation series are synthetic (2018 Q1 - 2024 Q4).

- **Temporal Split:** Training `2018 Q1 - 2023 Q4`, Held-Out Test `2024 Q1 - 2024 Q4` (848 observations), Causal Q4 workforce alignment (`_causal`).
- **Models A, B, C:** `active_forecast` (RandomForestRegressor, Calibrated LogisticRegression AUC 0.9102, GradientBoostingRegressor).
- **Model D (Workforce Burnout):** `advisory_only` (Ridge).
- **Explainability:** Non-causal global and per-system local SHAP attributions (`outputs/tables/ml_shap_*.csv`).
