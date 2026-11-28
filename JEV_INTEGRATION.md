# TypeSafe JEV Decision Verification Integration (jev-1.13.0)
HealthResilience AI integrates `typesafe-sdk` (`TypeSafeClient.system_one`) against `jev-1.13.0` to audit structured evidence packets (historical observations, 2025 Q1 ML forecasts, HRI scores, constraint validation reports, and mandatory disclosures) prior to human administrator sign-off.
- Unconfigured keys or unreachable endpoints resolve to `VERIFICATION_UNAVAILABLE` (`is_verified = False`).
- Infeasible constraints (`is_feasible == False`) deterministically override to `REJECTED`.
- All decisions are logged to `outputs/reports/jev_decision_audit_log.jsonl` with `human_approval_required = True`.
