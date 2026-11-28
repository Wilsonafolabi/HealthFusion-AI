# Model Card ? HealthResilience AI Predictive Intelligence (2025 Q1)
> **Synthetic Data Disclosure:** All training and evaluation series are synthetic (2018 Q1 - 2024 Q4).

- **Temporal Split:** Quarterly target training `2019 Q1 - 2022 Q4` (3,392 rows), validation `2023` (848 rows), held-out test `2024` (848 rows). Annual workforce target training `2019 - 2022` (848 rows), validation `2023` (212 rows), held-out test `2024` (212 rows). Workforce features are aligned to the survey year without using future observations.
- **Model A (ICU Occupancy):** RandomForest; held-out 2024 RMSE `3.9397` percentage points, 10.04% lower than persistence.
- **Model B (High ICU Strain):** LogisticRegression; held-out ROC-AUC `0.9102` vs `0.8729` for persistence. The 2024 test contained only 4 positive cases (precision `0.0714`, recall `0.25`), so treat it as a review signal, not an autonomous alert.
- **Model C (Elective Wait):** GradientBoosting; held-out 2024 RMSE `1.3425` weeks, 6.88% lower than persistence.
- **Model D (Workforce Burnout):** LightGBM selected by validation; it underperformed persistence on the held-out 2024 test (RMSE `8.9635` vs `5.3223`) and is advisory-only.
