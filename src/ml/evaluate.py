from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)


def regression_metrics(
    y_true: np.ndarray | pd.Series,
    y_pred: np.ndarray | pd.Series,
    y_persistence: np.ndarray | pd.Series | None = None,
) -> dict[str, float]:
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)

    mae = float(mean_absolute_error(yt, yp))
    rmse = float(np.sqrt(mean_squared_error(yt, yp)))
    r2 = float(r2_score(yt, yp))
    safe_denom = np.where(np.abs(yt) > 1e-6, np.abs(yt), np.nan)
    mape = float(np.nanmean(np.abs((yt - yp) / safe_denom)) * 100.0)

    out = {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4),
        "mape_pct": round(mape, 4),
    }
    if y_persistence is not None:
        ypers = np.asarray(y_persistence, dtype=float)
        p_mae = float(mean_absolute_error(yt, ypers))
        p_rmse = float(np.sqrt(mean_squared_error(yt, ypers)))
        out["mae_skill_vs_persistence"] = round(1.0 - (mae / max(p_mae, 1e-9)), 4)
        out["rmse_skill_vs_persistence"] = round(1.0 - (rmse / max(p_rmse, 1e-9)), 4)
    return out


def calibrate_residual_interval(
    y_val_true: np.ndarray | pd.Series,
    y_val_pred: np.ndarray | pd.Series,
    alpha: float = 0.10,
) -> dict[str, float]:
    """Empirical split-conformal / residual quantile interval calibrated strictly on validation."""
    residuals = np.asarray(y_val_true, dtype=float) - np.asarray(y_val_pred, dtype=float)
    q_low = float(np.quantile(residuals, alpha / 2.0))
    q_high = float(np.quantile(residuals, 1.0 - alpha / 2.0))
    return {
        "alpha": float(alpha),
        "nominal_coverage": round(1.0 - alpha, 4),
        "residual_q_low": round(q_low, 4),
        "residual_q_high": round(q_high, 4),
    }


def evaluate_interval_coverage(
    y_true: np.ndarray | pd.Series,
    y_pred: np.ndarray | pd.Series,
    interval_spec: dict[str, float],
) -> dict[str, float]:
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    lo = yp + interval_spec["residual_q_low"]
    hi = yp + interval_spec["residual_q_high"]
    coverage = float(np.mean((yt >= lo) & (yt <= hi)))
    avg_width = float(np.mean(hi - lo))
    return {
        "empirical_coverage": round(coverage, 4),
        "mean_interval_width": round(avg_width, 4),
    }


def tune_classification_threshold(
    y_val_true: np.ndarray | pd.Series,
    y_val_prob: np.ndarray | pd.Series,
) -> float:
    """Choose F1-maximizing probability threshold strictly on the validation split."""
    yt = np.asarray(y_val_true, dtype=int)
    yp = np.asarray(y_val_prob, dtype=float)
    best_t = 0.50
    best_f1 = -1.0
    for t in np.linspace(0.15, 0.85, 71):
        preds = (yp >= t).astype(int)
        score = float(f1_score(yt, preds, zero_division=0))
        if score > best_f1:
            best_f1 = score
            best_t = float(t)
    return round(best_t, 4)


def classification_metrics(
    y_true: np.ndarray | pd.Series,
    y_prob: np.ndarray | pd.Series,
    threshold: float = 0.50,
    y_pred_override: np.ndarray | None = None,
) -> dict[str, Any]:
    yt = np.asarray(y_true, dtype=int)
    yp = np.clip(np.asarray(y_prob, dtype=float), 0.0, 1.0)
    preds = (yp >= threshold).astype(int) if y_pred_override is None else np.asarray(y_pred_override, dtype=int)

    has_both_classes = len(np.unique(yt)) == 2
    roc_auc = float(roc_auc_score(yt, yp)) if has_both_classes else float("nan")
    pr_auc = float(average_precision_score(yt, yp)) if has_both_classes else float("nan")
    tn, fp, fn, tp = confusion_matrix(yt, preds, labels=[0, 1]).ravel()

    return {
        "roc_auc": round(roc_auc, 4) if np.isfinite(roc_auc) else None,
        "pr_auc": round(pr_auc, 4) if np.isfinite(pr_auc) else None,
        "f1": round(float(f1_score(yt, preds, zero_division=0)), 4),
        "precision": round(float(precision_score(yt, preds, zero_division=0)), 4),
        "recall": round(float(recall_score(yt, preds, zero_division=0)), 4),
        "accuracy": round(float(accuracy_score(yt, preds)), 4),
        "brier_score": round(float(brier_score_loss(yt, yp)), 4),
        "threshold": round(float(threshold), 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def subgroup_regression_errors(
    df: pd.DataFrame,
    y_true: np.ndarray | pd.Series,
    y_pred: np.ndarray | pd.Series,
    y_persistence: np.ndarray | pd.Series,
    model_key: str,
    group_cols: tuple[str, ...] = ("income_group", "area_type"),
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    work = df.copy()
    work["_y_true"] = np.asarray(y_true, dtype=float)
    work["_y_pred"] = np.asarray(y_pred, dtype=float)
    work["_y_pers"] = np.asarray(y_persistence, dtype=float)

    for gcol in group_cols:
        if gcol not in work.columns:
            continue
        for gval, sub in work.groupby(gcol):
            m = regression_metrics(sub["_y_true"], sub["_y_pred"], sub["_y_pers"])
            rows.append(
                {
                    "model_key": model_key,
                    "group_col": gcol,
                    "group_value": str(gval),
                    "n": int(len(sub)),
                    **m,
                }
            )
    return pd.DataFrame(rows)


def honest_regression_verdict(
    best_model_name: str,
    best_test_metrics: dict[str, float],
    persistence_test_metrics: dict[str, float],
) -> dict[str, Any]:
    beats_rmse = best_test_metrics["rmse"] < persistence_test_metrics["rmse"]
    beats_mae = best_test_metrics["mae"] < persistence_test_metrics["mae"]
    rmse_gain_pct = round(
        100.0 * (persistence_test_metrics["rmse"] - best_test_metrics["rmse"]) / max(persistence_test_metrics["rmse"], 1e-9),
        2,
    )
    mae_gain_pct = round(
        100.0 * (persistence_test_metrics["mae"] - best_test_metrics["mae"]) / max(persistence_test_metrics["mae"], 1e-9),
        2,
    )

    if beats_rmse and beats_mae and rmse_gain_pct >= 2.0:
        status = "recommended_over_persistence"
        note = (
            f"{best_model_name} outperforms persistence on held-out 2024 test "
            f"(RMSE {rmse_gain_pct:+.2f}%, MAE {mae_gain_pct:+.2f}%)."
        )
    elif beats_rmse or beats_mae:
        status = "marginal_gain_over_persistence"
        note = (
            f"{best_model_name} shows only marginal gain over persistence on 2024 test "
            f"(RMSE {rmse_gain_pct:+.2f}%, MAE {mae_gain_pct:+.2f}%); display alongside persistence benchmark."
        )
    else:
        status = "persistence_preferred_advisory_only"
        note = (
            f"{best_model_name} does NOT outperform persistence on 2024 test "
            f"(RMSE {rmse_gain_pct:+.2f}%, MAE {mae_gain_pct:+.2f}%); retain strictly as an analytical audit/advisory signal."
        )

    return {
        "beats_persistence_rmse": bool(beats_rmse),
        "beats_persistence_mae": bool(beats_mae),
        "rmse_improvement_pct": rmse_gain_pct,
        "mae_improvement_pct": mae_gain_pct,
        "deployment_status": status,
        "honest_assessment": note,
    }


def honest_classification_verdict(
    best_model_name: str,
    best_test_metrics: dict[str, Any],
    persistence_test_metrics: dict[str, Any],
) -> dict[str, Any]:
    best_auc = best_test_metrics.get("roc_auc") or 0.0
    pers_auc = persistence_test_metrics.get("roc_auc") or 0.0
    best_f1 = best_test_metrics.get("f1", 0.0)
    pers_f1 = persistence_test_metrics.get("f1", 0.0)

    beats_auc = best_auc > pers_auc
    beats_f1 = best_f1 > pers_f1
    if beats_auc and beats_f1:
        status = "recommended_over_persistence"
        note = (
            f"{best_model_name} beats persistence on 2024 test "
            f"(ROC-AUC {best_auc:.4f} vs {pers_auc:.4f}; F1 {best_f1:.4f} vs {pers_f1:.4f})."
        )
    elif beats_auc or beats_f1:
        status = "mixed_vs_persistence"
        note = (
            f"{best_model_name} shows mixed performance vs persistence on 2024 test "
            f"(ROC-AUC {best_auc:.4f} vs {pers_auc:.4f}; F1 {best_f1:.4f} vs {pers_f1:.4f})."
        )
    else:
        status = "persistence_preferred_advisory_only"
        note = (
            f"{best_model_name} does NOT beat persistence on 2024 test "
            f"(ROC-AUC {best_auc:.4f} vs {pers_auc:.4f}; F1 {best_f1:.4f} vs {pers_f1:.4f})."
        )
    return {
        "beats_persistence_roc_auc": bool(beats_auc),
        "beats_persistence_f1": bool(beats_f1),
        "deployment_status": status,
        "honest_assessment": note,
    }
