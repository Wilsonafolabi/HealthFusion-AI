# Fusion Health — Project Inventory (Stage 1 Ground Truth)

> **Synthetic Data Disclosure:** All performance, workforce, and spending values in this repository are synthetic and must not be cited as real-world clinical or policy evidence.

## 1. Verified Dataset Status (`data/raw/`)
Audited via `src/data/audit.py` (`outputs/tables/dataset_audit_report.json` — **13/13 checks passed**):

| Table | File | Rows | Columns | Nulls | Duplicates | Notes |
|---|---|---:|---:|---:|---:|---|
| `country` | `country.csv` | 32 | 9 | 0 | 0 | Unique `country_id`, `iso3` |
| `date` | `date.csv` | 28 | 9 | 0 | 0 | Unique `date_id`, `year_quarter` |
| `health_system` | `health_system.csv` | 212 | 7 | 0 | 0 | Unique `system_id`, `system_code` |
| `health_performance` | `fact_health_performance.csv` | 5,936 | 17 | 0 | 0 | Balanced panel (`212 × 28`) |
| `workforce` | `workforce.csv` | 1,484 | 10 | 0 | 0 | Annual Q4 panel (`212 × 7`), aligned to Q4 |

*Note:* Duplicate copies of the raw CSVs and `DATA_DICTIONARY.md` also exist in `data/` (used by the legacy `ml/` prototype). `data/raw/` is the canonical input source for `src/`.

## 2. Preserved Legacy Prototype (`ml/`, `app/`, `artifacts/`)
Retained intact for backwards compatibility and baseline comparison:
- `ml/preprocess.py`: Quarterly panel merger, avoidable bed-days / CO₂ / clinical waste estimators, composite strain score, lags/rolling means.
  - *Known limitations addressed in `src/data/preprocessing.py`:* uses `bfill()` on Q4 workforce surveys and full-panel min-max/percentile scaling (potential leakage if used directly in ML).
- `ml/train_models.py`: HistGradientBoosting next-quarter forecasters (`icu`, `wait`, `strain`), Ridge throughput efficiency model, KMeans(4) regional archetypes.
  - *Baseline test metrics (`artifacts/metrics.json`):* ICU MAE `3.005` (+14.1% vs naive), Wait MAE `0.961` (+12.2% vs naive), Strain MAE `2.286` (+10.2% vs naive).
- `ml/allocator.py`: Deterministic bounded water-filling allocator (`run_jev_allocator`) with floor/cap multipliers and sustainability savings estimates.
- `app/main.py` & `app/templates/index.html`: Working FastAPI + Jinja2 dashboard exposing `/`, `/api/overview`, and `/api/allocate`.

## 3. Environment & Tooling
- **Python:** 3.13.9 (`.venv`)
- **Installed Core Packages:** `pandas`, `numpy`, `scipy`, `statsmodels`, `scikit-learn`, `lightgbm`, `shap`, `ortools`, `matplotlib`, `seaborn`, `fastapi`, `uvicorn`, `pydantic`, `groq`, `langgraph`, `typesafe-sdk 0.7.6`, `pytest`, `httpx`, `python-docx`, `joblib`.
- **Frontend Tooling:** `Node v24.19.0`, `npm 11.17.0`.
- **Secrets:** `.env` not yet present locally (`.env.example` defines `GROQ_API_KEY`, `GROQ_MODEL`, `TYPESAFE_API_KEY`, `JEV_MODEL`). All `src/` AI & verification modules support deterministic offline fallback when keys are unset.

## 4. Target Modular Architecture (`src/`)
- `src/config.py`: Centralized settings, paths, seed, and synthetic disclosure.
- `src/data/`: `audit.py` (done), `validation.py` (Stage 2), `preprocessing.py` (Stage 2).
- `src/analytics/`: Five descriptive analytics tracks (Stage 3).
- `src/ml/`: Leakage-safe forecasting, LightGBM/HGB benchmarks, SHAP explainability, efficiency & archetypes (Stage 4).
- `src/resilience/`: Shock-absorption, recovery-velocity, and stress-testing metrics (Stage 5).
- `src/optimisation/`: OR-Tools capacity/resource allocation + equity & zero-waste constraints (Stage 6).
- `src/verification/`: TypeSafe JEV SDK verification wrapper + deterministic invariant guardrails (Stage 7).
- `src/ai/`: LangGraph + Groq operations copilot grounded in verified analytics/optimisation outputs (Stage 8).
- `src/api/` & `src/reporting/`: Unified FastAPI service, executive report generator (`python-docx`/MD), and frontend integration (Stage 9).