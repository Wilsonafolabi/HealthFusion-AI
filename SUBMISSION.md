# HealthResilience AI

**Team:** Team Fusion  
**Track:** Health  
**Project type:** Healthcare operations decision-support prototype

## Executive Summary

HealthResilience AI helps health-system planners examine capacity pressure, service recovery, workforce strain, and potential resource-allocation choices in one decision-support workflow. It combines descriptive analysis of the hackathon case-study data, time-ordered machine-learning forecasts, an LLM assistant grounded in deterministic analytics tools, constrained scenario optimisation, and an auditable decision-review step.

The prototype analyses a supplied synthetic panel covering 32 countries, 212 fictional regional health systems, 5,936 quarterly performance records from 2018 Q1 to 2024 Q4, and 1,484 annual workforce survey records. Its headline scenario findings include a 9.506 percentage-point increase in mean ICU occupancy from pre-pandemic to acute-pandemic phases across paired systems, higher 2021 elective waits than 2019 in 32 of 32 countries, and mean burnout peaking at 72.26 in 2022.

These are results from the synthetic hackathon dataset, not estimates of real national health performance. The tool supports analysis and prioritisation; it does not itself create beds, recruit staff, or establish that a recommended intervention will improve patient outcomes.

## Problem

Health authorities must make capacity and workforce decisions while facing changing ICU demand, emergency-care delays, elective backlogs, staff vacancies, and burnout. These pressures interact, but leaders often need to compare multiple indicators, time periods, and peer systems before deciding where to investigate or direct limited resources.

The challenge asks how health systems absorbed the pandemic shock and recovered, and how providers can improve capacity and essential-supply availability while reducing avoidable procurement, waste, and environmental impact. The supplied case-study data supports historical capacity, workforce, spending, and disease-trend analysis. It does not contain observed inventory, procurement, waste, electricity, or water records.

## Solution

HealthResilience AI provides an interactive dashboard and downloadable board brief that:

- Compares ICU occupancy, emergency-department four-hour performance, elective waits, and respiratory illness across pandemic phases and countries.
- Benchmarks UK outcomes against EU and OECD cohorts and examines workforce, spending, and recorded disease trends.
- Forecasts selected ICU, high-strain, and elective-wait measures for the next quarter represented by the dataset.
- Identifies systems for review using a proposed, non-official resilience index.
- Compares constrained resource-allocation strategies under clearly disclosed hypothetical assumptions.
- Provides structured supply, procurement, waste, and environmental modules that accept operational records when available.
- Preserves evidence provenance, constraint checks, audit records, and human approval in the decision workflow.

The executive view presents measured findings and recommendations before supporting charts. The board brief contains an executive summary, detailed analysis, methods, visual references, and data limitations.

## Evidence From the Case Study

All figures below are calculated from the supplied synthetic scenario data:

1. Mean ICU occupancy increased by **9.506 percentage points** from the pre-pandemic phase to the acute-pandemic phase across 212 paired systems (Wilcoxon signed-rank p = 1.8e-36).
2. Mean elective waits increased from 2019 to 2021 in **32 of 32 countries**. UK country-equal mean waits were **7.80 weeks in 2019** and **15.49 weeks in 2024**; the 2024 EU-10 mean was **11.49 weeks**.
3. Mean burnout across annual workforce survey records peaked at **72.26 in 2022**. Vacancy rate and burnout were positively correlated (Pearson r = 0.58); this association is not causal evidence.
4. The UK mean annual health spending across 2018-2024 was **$4,781 per person**, compared with **$5,537** for the EU-10 cohort. Spending is interpreted alongside service and workforce measures, not as a standalone efficiency score.
5. Recorded cancer incidence differs by income group in the synthetic data. Differences in diagnosis access and reporting may affect recorded rates, so these numbers should not be read as underlying disease risk alone.

## Predictive Models

The model pipeline uses chronological splits to reduce temporal leakage. For quarterly models, the training target period is 2019 Q1-2022 Q4 (3,392 rows), validation is 2023 (848 rows), and the held-out test is 2024 (848 rows). The annual workforce model uses 848 training rows, 212 validation rows, and 212 held-out test rows. Models use lagged panel features; reported explanations are non-causal.

| Model | Selected model | Held-out result | Use |
|---|---|---|---|
| ICU occupancy regression | Random Forest | 2024 RMSE 3.9397 percentage points; 10.04% lower RMSE than persistence | Forecast candidate; display prediction interval and benchmark |
| High ICU strain classification (>=85%) | Logistic Regression | ROC-AUC 0.9102 vs 0.8729 for persistence; F1 0.1111 | Review signal only; the 2024 test has only four positive cases, with 7.14% precision and 25% recall |
| Elective waiting-time regression | Gradient Boosting | 2024 RMSE 1.3425 weeks; 6.88% lower RMSE than persistence | Forecast candidate; display prediction interval and benchmark |
| Workforce burnout regression | LightGBM selected by validation | Did not beat persistence on the 2024 test (RMSE 8.9635 vs 5.3223) | Advisory/audit only; not presented as a reliable operational forecast |

A strong ROC-AUC does not make the high-strain classifier an autonomous alert system: the held-out event count is very small and precision is low. Burnout is not promoted as a successful forecast because it underperforms the persistence baseline.

## LLM-Assisted Interpretation

The assistant uses a tool-calling LLM to translate user questions into calls to deterministic analytics functions, then explain the returned results in plain language. The system prompt requires numerical claims to come from tool outputs and requires the assistant to distinguish historical synthetic observations, model forecasts, hypothetical scenarios, and independent verification results. It also prohibits causal claims from correlations or SHAP explanations and prohibits describing the proposed resilience index as an official WHO ranking.

The LLM is an interpretation and orchestration layer, not the source of the measurements. If the language-model service is not configured, the assistant reports that it is unavailable; the underlying dashboard and deterministic analytics remain the evidence source.

## Decision Model and Governance

The resilience index is a proposed decision-support measure, not a validated clinical benchmark or official ranking. Its three-pillar CES aggregation uses capacity, workforce, and flow weights of 0.35, 0.35, and 0.30 with rho = -0.5 to penalise bottlenecks. A separate four-dimension score is available for comparison.

The constrained optimiser compares eight allocation strategies across four correlated stress scenarios. It enforces a global budget cap, per-system allocation floor and cap, and a flow-pillar share cap of 45%. Budgets, intervention-effectiveness coefficients, and stress distributions are hypothetical scenario inputs, not observed costs or proven treatment effects.

The JEV integration submits a structured evidence packet containing the proposed decision, supporting observations, model outputs, disclosures, and constraint results for independent review. Failed constraints cannot be overridden into a verified outcome, unavailable verification is recorded as unavailable rather than verified, and decisions remain pending human administrator approval. Audit records are written to the project report logs. JEV is a governance check, not clinical validation.

## Supply, Procurement, Waste, and Environment

The application includes validated upload workflows and analysis modules for inventory, purchase orders, waste records, and facility energy/water measures. The supplied hackathon dataset does not contain these operational records, so this submission makes **no observed claim** about stockout reduction, procurement savings, waste reduction, or emissions impact. Any scenario output in these areas is hypothetical and must be presented as such.

A real-world pilot would first collect facility-level stock balances and stockout days, order and delivery records, expiry/damage quantities and denominators, and metered energy/water use. Only then should observed baselines and intervention outcomes be reported.

## Impact and Limitations

The intended impact is to help regional authorities identify where closer review may be warranted, compare trade-offs transparently, and plan better-targeted operational data collection. The prototype demonstrates analytical workflow and governance controls; it has not been evaluated in a live health system and has not demonstrated causal or clinical impact.

Key limitations:

- Performance, workforce, disease, and spending values in the hackathon case study are synthetic.
- 2025 Q1 model outputs are forecasts based on data ending in 2024, not current live predictions.
- Rare high-strain cases make classification precision and recall unstable.
- Model D underperforms persistence and remains advisory-only.
- The resilience index and optimisation effectiveness assumptions are not externally validated.
- Inventory, procurement, waste, energy, and water outcomes cannot be measured from the supplied data.
- Correlation and SHAP feature attribution do not establish causality.

## How the Project Addresses Judging Criteria

| Criterion | Evidence in the prototype |
|---|---|
| Problem relevance | Directly analyses capacity, recovery, waiting-time, and workforce pressures in the Health Track scenario. |
| Innovation | Combines longitudinal benchmarking, predictive signals, a bottleneck-sensitive index, constrained scenario comparison, and evidence-grounded LLM interaction. |
| Technical implementation | Reproducible data pipeline, chronological model evaluation, persistence baselines, explanation outputs, API, React dashboard, automated tests, and decision audit trail. |
| Impact and scalability | Designed for regional-system review and extensible operational-data uploads; impact remains a potential until validated with real facility data. |
| User experience | Executive findings and recommendations appear before detailed charts; a downloadable board brief supports non-technical review. |
| Presentation | The demo moves from a quantified problem, to evidence, to a constrained decision workflow, then closes with limitations and a practical pilot plan. |

## Demonstration Script

1. **Problem (15 seconds):** “Health leaders need to see where capacity and workforce pressure persist, not just inspect disconnected charts.”
2. **Evidence (30 seconds):** Open the executive dashboard and show the ICU phase change, 32-of-32 elective-wait increase, and 2022 burnout peak. State clearly that the scenario data is synthetic.
3. **Prediction (20 seconds):** Show the ICU or elective-wait forecast, its held-out benchmark, and its uncertainty. Mention that the high-strain model is only a review signal because the test set has very few positive cases.
4. **Decision (25 seconds):** Demonstrate the constrained strategy comparison, explain the hypothetical assumptions, and show that the evidence packet is subject to governance review and human approval.
5. **Honest scope (15 seconds):** Explain that supply, procurement, waste, and environmental modules are ready for operational records, but this dataset contains none; propose a facility pilot to establish those baselines.

## Validation and Reproduction

The project test suite passes **38 tests**. The frontend production build completes successfully. To run locally from the project directory:

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
cd frontend
npm run dev
```

The Vite development server uses port 5173 and proxies `/api` requests to the backend on port 8000. Detailed evidence, methods, and figures are also available in `outputs/reports/board_executive_report.md`.
