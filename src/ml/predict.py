from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src.config import SYNTHETIC_DATA_DISCLOSURE, get_settings
from src.ml.explainability import explain_single_row
from src.ml.features import build_annual_workforce_ml_dataset, build_quarterly_ml_dataset

MODEL_KEYS = (
    "model_a_icu_occupancy",
    "model_b_icu_strain",
    "model_c_elective_wait",
    "model_d_workforce_burnout",
)


def load_ml_registry(models_dir: str | Path | None = None) -> dict[str, Any]:
    base = Path(models_dir) if models_dir is not None else get_settings().models_dir
    registry = json.loads((base / "ml_registry.json").read_text(encoding="utf-8"))
    for model in registry.get("models", {}).values():
        if isinstance(model.get("artifact_path"), str):
            model["artifact_path"] = model["artifact_path"].replace("\\", "/")
    for figure_name, figure_path in registry.get("figures", {}).items():
        if isinstance(figure_path, str):
            registry["figures"][figure_name] = figure_path.replace("\\", "/")
    return registry


@lru_cache(maxsize=8)
def _load_bundle_cached(path_str: str) -> dict[str, Any]:
    return joblib.load(path_str)


def load_model_bundle(model_key: str, models_dir: str | Path | None = None) -> dict[str, Any]:
    base = Path(models_dir) if models_dir is not None else get_settings().models_dir
    return _load_bundle_cached(str((base / f"{model_key}.joblib").resolve()))


@lru_cache(maxsize=1)
def _get_live_quarterly_df() -> pd.DataFrame:
    return build_quarterly_ml_dataset().live_inference.copy()


@lru_cache(maxsize=1)
def _get_live_annual_df() -> pd.DataFrame:
    return build_annual_workforce_ml_dataset().live_inference.copy()


def _next_quarter_label(year_quarter: str) -> str:
    parts = str(year_quarter).strip().split()
    if len(parts) == 2 and parts[1].upper().startswith("Q"):
        yr = int(parts[0])
        qtr = int(parts[1][1:])
        return f"{yr + 1} Q1" if qtr >= 4 else f"{yr} Q{qtr + 1}"
    return "Next Quarter"


def _next_annual_label(year_val: Any) -> str:
    try:
        return str(int(year_val) + 1)
    except (TypeError, ValueError):
        return "Next Year"


def _risk_tier(prob: float, threshold: float) -> str:
    critical_t = min(0.85, max(threshold * 1.75, 0.50))
    moderate_t = min(0.30, threshold * 0.50)
    if prob >= critical_t:
        return "Critical"
    if prob >= threshold:
        return "High"
    if prob >= moderate_t:
        return "Moderate"
    return "Low"


def predict_all_systems_next_quarter(save_csv: bool = True) -> pd.DataFrame:
    """Forecast next quarter (Models A, B, C) and next year (Model D) for all health systems."""
    settings = get_settings()
    q_live = _get_live_quarterly_df().copy()
    a_live = _get_live_annual_df().copy()

    b_a = load_model_bundle("model_a_icu_occupancy")
    b_b = load_model_bundle("model_b_icu_strain")
    b_c = load_model_bundle("model_c_elective_wait")
    b_d = load_model_bundle("model_d_workforce_burnout")

    pred_icu = np.clip(b_a["pipeline"].predict(q_live[b_a["feature_cols"]]), 0.0, 100.0)
    int_a = b_a["prediction_interval_90"]

    prob_strain = np.clip(b_b["pipeline"].predict_proba(q_live[b_b["feature_cols"]])[:, 1], 0.0, 1.0)
    t_b = float(b_b["decision_threshold"])

    pred_wait = np.clip(b_c["pipeline"].predict(q_live[b_c["feature_cols"]]), 0.0, None)
    int_c = b_c["prediction_interval_90"]

    pred_burn = np.clip(b_d["pipeline"].predict(a_live[b_d["feature_cols"]]), 0.0, 100.0)
    int_d = b_d["prediction_interval_90"]

    forecast_q = _next_quarter_label(str(q_live["year_quarter"].iloc[0]))

    out = q_live[
        [
            "system_id",
            "system_code",
            "system_name",
            "iso3",
            "country_name",
            "income_group",
            "healthcare_model",
            "area_type",
            "year_quarter",
            "icu_occupancy_pct",
            "elective_wait_weeks",
            "strain_score_train_bounded",
        ]
    ].copy()
    out = out.rename(
        columns={
            "year_quarter": "feature_quarter",
            "icu_occupancy_pct": "current_icu_occupancy_pct",
            "elective_wait_weeks": "current_elective_wait_weeks",
        }
    )
    out["forecast_quarter"] = forecast_q
    out["pred_icu_occupancy_pct"] = np.round(pred_icu, 3)
    out["pred_icu_ci90_low"] = np.round(np.clip(pred_icu + int_a["residual_q_low"], 0.0, 100.0), 3)
    out["pred_icu_ci90_high"] = np.round(np.clip(pred_icu + int_a["residual_q_high"], 0.0, 100.0), 3)

    out["pred_icu_high_strain_prob"] = np.round(prob_strain, 4)
    out["pred_icu_high_strain_flag"] = (prob_strain >= t_b).astype(int)
    out["strain_risk_tier"] = [_risk_tier(float(p), t_b) for p in prob_strain]

    out["pred_elective_wait_weeks"] = np.round(pred_wait, 3)
    out["pred_wait_ci90_low"] = np.round(np.clip(pred_wait + int_c["residual_q_low"], 0.0, None), 3)
    out["pred_wait_ci90_high"] = np.round(np.clip(pred_wait + int_c["residual_q_high"], 0.0, None), 3)

    burn_df = pd.DataFrame(
        {
            "system_id": a_live["system_id"].to_numpy(),
            "current_burnout_index_2024": np.round(a_live["burnout_index"].to_numpy(dtype=float), 3),
            "pred_burnout_index_2025": np.round(pred_burn, 3),
            "pred_burnout_ci90_low": np.round(np.clip(pred_burn + int_d["residual_q_low"], 0.0, 100.0), 3),
            "pred_burnout_ci90_high": np.round(np.clip(pred_burn + int_d["residual_q_high"], 0.0, 100.0), 3),
        }
    )
    out = out.merge(burn_df, on="system_id", how="left").sort_values("system_id").reset_index(drop=True)

    if save_csv:
        settings.outputs_tables_dir.mkdir(parents=True, exist_ok=True)
        tag = forecast_q.replace(" ", "").lower()
        out.to_csv(settings.outputs_tables_dir / f"ml_forecasts_{tag}.csv", index=False)

    return out


def predict_next_quarter_system(system_identifier: int | str, include_shap: bool = True) -> dict[str, Any]:
    """Return structured multi-model forecast and local SHAP drivers for a single health system."""
    registry = load_ml_registry()
    q_live = _get_live_quarterly_df()
    a_live = _get_live_annual_df()

    if isinstance(system_identifier, int) or str(system_identifier).isdigit():
        sid = int(system_identifier)
        q_row = q_live.loc[q_live["system_id"] == sid]
        a_row = a_live.loc[a_live["system_id"] == sid]
    else:
        key = str(system_identifier).strip().upper()
        q_row = q_live.loc[q_live["system_code"].str.upper() == key]
        if q_row.empty:
            q_row = q_live.loc[q_live["system_name"].str.upper() == key]
        if q_row.empty:
            raise KeyError(f"Health system '{system_identifier}' not found.")
        sid = int(q_row["system_id"].iloc[0])
        a_row = a_live.loc[a_live["system_id"] == sid]

    if q_row.empty:
        raise KeyError(f"Health system '{system_identifier}' not found.")

    b_a = load_model_bundle("model_a_icu_occupancy")
    b_b = load_model_bundle("model_b_icu_strain")
    b_c = load_model_bundle("model_c_elective_wait")
    b_d = load_model_bundle("model_d_workforce_burnout")

    pred_icu = float(np.clip(b_a["pipeline"].predict(q_row[b_a["feature_cols"]])[0], 0.0, 100.0))
    int_a = b_a["prediction_interval_90"]

    prob_strain = float(np.clip(b_b["pipeline"].predict_proba(q_row[b_b["feature_cols"]])[0, 1], 0.0, 1.0))
    t_b = float(b_b["decision_threshold"])

    pred_wait = float(np.clip(b_c["pipeline"].predict(q_row[b_c["feature_cols"]])[0], 0.0, None))
    int_c = b_c["prediction_interval_90"]

    pred_burn = float(np.clip(b_d["pipeline"].predict(a_row[b_d["feature_cols"]])[0], 0.0, 100.0))
    int_d = b_d["prediction_interval_90"]

    feature_q = str(q_row["year_quarter"].iloc[0])
    forecast_q = _next_quarter_label(feature_q)
    forecast_y = _next_annual_label(a_row["year"].iloc[0] if "year" in a_row.columns else feature_q.split()[0])

    payload: dict[str, Any] = {
        "system_id": sid,
        "system_code": str(q_row["system_code"].iloc[0]),
        "system_name": str(q_row["system_name"].iloc[0]),
        "country_name": str(q_row["country_name"].iloc[0]),
        "income_group": str(q_row["income_group"].iloc[0]),
        "area_type": str(q_row["area_type"].iloc[0]),
        "feature_quarter": feature_q,
        "forecast_horizon_quarterly": forecast_q,
        "forecast_horizon_annual": forecast_y,
        "model_a_icu_occupancy": {
            "selected_model": b_a["selected_model_name"],
            "current_value_pct": round(float(q_row["icu_occupancy_pct"].iloc[0]), 3),
            "predicted_next_quarter_pct": round(pred_icu, 3),
            "ci_90_pct": [
                round(float(np.clip(pred_icu + int_a["residual_q_low"], 0.0, 100.0)), 3),
                round(float(np.clip(pred_icu + int_a["residual_q_high"], 0.0, 100.0)), 3),
            ],
            "deployment_status": registry["models"]["model_a_icu_occupancy"]["verdict"]["deployment_status"],
        },
        "model_b_icu_strain": {
            "selected_model": b_b["selected_model_name"],
            "strain_threshold_icu_pct": b_b["strain_threshold_icu_pct"],
            "decision_threshold": t_b,
            "high_strain_probability": round(prob_strain, 4),
            "predicted_high_strain": bool(prob_strain >= t_b),
            "risk_tier": _risk_tier(prob_strain, t_b),
            "deployment_status": registry["models"]["model_b_icu_strain"]["verdict"]["deployment_status"],
        },
        "model_c_elective_wait": {
            "selected_model": b_c["selected_model_name"],
            "current_value_weeks": round(float(q_row["elective_wait_weeks"].iloc[0]), 3),
            "predicted_next_quarter_weeks": round(pred_wait, 3),
            "ci_90_weeks": [
                round(float(np.clip(pred_wait + int_c["residual_q_low"], 0.0, None)), 3),
                round(float(np.clip(pred_wait + int_c["residual_q_high"], 0.0, None)), 3),
            ],
            "deployment_status": registry["models"]["model_c_elective_wait"]["verdict"]["deployment_status"],
        },
        "model_d_workforce_burnout": {
            "selected_model": b_d["selected_model_name"],
            "current_2024_burnout_index": round(float(a_row["burnout_index"].iloc[0]), 3),
            "predicted_2025_burnout_index": round(pred_burn, 3),
            "ci_90_index": [
                round(float(np.clip(pred_burn + int_d["residual_q_low"], 0.0, 100.0)), 3),
                round(float(np.clip(pred_burn + int_d["residual_q_high"], 0.0, 100.0)), 3),
            ],
            "deployment_status": registry["models"]["model_d_workforce_burnout"]["verdict"]["deployment_status"],
        },
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
    }

    if include_shap:
        drivers: dict[str, Any] = {
            "model_a_icu_occupancy": explain_single_row(
                b_a["pipeline"], q_row, b_a["feature_cols"], b_a["background_sample"], top_k=5
            ),
            "model_b_icu_strain": explain_single_row(
                b_b["pipeline"], q_row, b_b["feature_cols"], b_b["background_sample"], top_k=5
            ),
            "model_c_elective_wait": explain_single_row(
                b_c["pipeline"], q_row, b_c["feature_cols"], b_c["background_sample"], top_k=5
            ),
        }
        if not a_row.empty:
            drivers["model_d_workforce_burnout"] = explain_single_row(
                b_d["pipeline"], a_row, b_d["feature_cols"], b_d["background_sample"], top_k=5
            )
        payload["local_shap_drivers"] = drivers

    return payload


if __name__ == "__main__":
    df_all = predict_all_systems_next_quarter(save_csv=True)
    print(f"Generated {df_all['forecast_quarter'].iloc[0]} forecasts for {len(df_all)} health systems.")
    sample = predict_next_quarter_system("GBR-R01", include_shap=True)
    print(json.dumps(sample, indent=2))
