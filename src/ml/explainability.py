from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import Pipeline

from src.config import SYNTHETIC_DATA_DISCLOSURE


def _extract_shap_2d(shap_values: Any) -> np.ndarray:
    """Normalize SHAP output across SHAP 0.4x/0.5x and binary/regression models to (n_samples, n_features)."""
    if isinstance(shap_values, list):
        arr = np.asarray(shap_values[-1], dtype=float)
    else:
        arr = np.asarray(shap_values, dtype=float)

    if arr.ndim == 3:
        # Binary classifier: (n_samples, n_features, 2) -> positive class index 1
        arr = arr[:, :, -1]
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    return arr


def _map_transformed_to_raw_feature(transformed_name: str, raw_features: list[str]) -> str:
    if transformed_name in raw_features:
        return transformed_name
    for raw in sorted(raw_features, key=len, reverse=True):
        if transformed_name.startswith(f"{raw}_"):
            return raw
    return transformed_name


def compute_shap_explanations(
    pipeline: Pipeline,
    X_background: pd.DataFrame,
    X_explain: pd.DataFrame,
    raw_feature_cols: list[str],
    max_explain_rows: int = 300,
    random_seed: int = 42,
) -> dict[str, Any]:
    """
    Compute real SHAP values (TreeExplainer for tree ensembles, LinearExplainer for linear models),
    returning both transformed-level and raw-feature aggregated global importance.
    """
    prep = pipeline.named_steps["prep"]
    estimator = pipeline.named_steps["model"]

    rng = np.random.default_rng(random_seed)
    bg_df = X_background[raw_feature_cols]
    if len(bg_df) > 250:
        bg_idx = np.sort(rng.choice(len(bg_df), size=250, replace=False))
        bg_df = bg_df.iloc[bg_idx]

    ex_df = X_explain[raw_feature_cols]
    if len(ex_df) > max_explain_rows:
        ex_idx = np.sort(rng.choice(len(ex_df), size=max_explain_rows, replace=False))
        ex_df = ex_df.iloc[ex_idx]

    X_bg_t = np.asarray(prep.transform(bg_df), dtype=float)
    X_ex_t = np.asarray(prep.transform(ex_df), dtype=float)
    feature_names = list(prep.get_feature_names_out())

    if isinstance(estimator, (Ridge, LogisticRegression)):
        masker = shap.maskers.Independent(X_bg_t, max_samples=len(X_bg_t))
        explainer = shap.LinearExplainer(estimator, masker)
        raw_sv = explainer.shap_values(X_ex_t)
        explainer_type = "LinearExplainer"
    else:
        explainer = shap.TreeExplainer(estimator)
        raw_sv = explainer.shap_values(X_ex_t)
        explainer_type = "TreeExplainer"

    sv = _extract_shap_2d(raw_sv)
    mean_abs = np.mean(np.abs(sv), axis=0)
    mean_signed = np.mean(sv, axis=0)

    # Aggregate one-hot categories back to raw input feature names
    raw_map = [_map_transformed_to_raw_feature(fn, raw_feature_cols) for fn in feature_names]
    agg_rows: dict[str, list[int]] = {}
    for idx, rname in enumerate(raw_map):
        agg_rows.setdefault(rname, []).append(idx)

    records: list[dict[str, Any]] = []
    for rname, idxs in agg_rows.items():
        grouped_sv = sv[:, idxs].sum(axis=1)
        records.append(
            {
                "feature": rname,
                "mean_abs_shap": round(float(np.mean(np.abs(grouped_sv))), 6),
                "mean_signed_shap": round(float(np.mean(grouped_sv)), 6),
                "std_shap": round(float(np.std(grouped_sv)), 6),
            }
        )

    imp_df = pd.DataFrame(records).sort_values("mean_abs_shap", ascending=False).reset_index(drop=True)
    imp_df["rank"] = np.arange(1, len(imp_df) + 1)

    return {
        "explainer_type": explainer_type,
        "n_explained": int(len(ex_df)),
        "transformed_feature_names": feature_names,
        "mean_abs_transformed": mean_abs.tolist(),
        "mean_signed_transformed": mean_signed.tolist(),
        "importance_df": imp_df[["rank", "feature", "mean_abs_shap", "mean_signed_shap", "std_shap"]],
    }


def explain_single_row(
    pipeline: Pipeline,
    X_row: pd.DataFrame,
    raw_feature_cols: list[str],
    X_background: pd.DataFrame | None = None,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Compute local top-k SHAP contributions for a single health-system prediction."""
    prep = pipeline.named_steps["prep"]
    estimator = pipeline.named_steps["model"]
    X_row_t = np.asarray(prep.transform(X_row[raw_feature_cols]), dtype=float)
    feature_names = list(prep.get_feature_names_out())

    if isinstance(estimator, (Ridge, LogisticRegression)):
        bg_t = (
            np.asarray(prep.transform(X_background[raw_feature_cols]), dtype=float)
            if X_background is not None
            else np.zeros_like(X_row_t)
        )
        masker = shap.maskers.Independent(bg_t, max_samples=len(bg_t))
        explainer = shap.LinearExplainer(estimator, masker)
        sv = _extract_shap_2d(explainer.shap_values(X_row_t))[0]
    else:
        explainer = shap.TreeExplainer(estimator)
        sv = _extract_shap_2d(explainer.shap_values(X_row_t))[0]

    raw_map = [_map_transformed_to_raw_feature(fn, raw_feature_cols) for fn in feature_names]
    contrib: dict[str, float] = {}
    for val, rname in zip(sv, raw_map):
        contrib[rname] = contrib.get(rname, 0.0) + float(val)

    ranked = sorted(contrib.items(), key=lambda kv: abs(kv[1]), reverse=True)[:top_k]
    out = []
    row_dict = X_row.iloc[0].to_dict()
    for feat, sval in ranked:
        fval = row_dict.get(feat)
        if isinstance(fval, (np.floating, float)):
            fval = round(float(fval), 4)
        elif isinstance(fval, (np.integer, int)):
            fval = int(fval)
        out.append(
            {
                "feature": feat,
                "feature_value": fval,
                "shap_contribution": round(float(sval), 4),
                "direction": "increases_prediction" if sval >= 0 else "decreases_prediction",
            }
        )
    return out


def plot_model_comparison(comparison_df: pd.DataFrame, out_path: Path) -> Path:
    """Save a 2x2 comparison chart comparing candidate ML models against persistence."""
    plt.rcParams.update({"font.size": 9.5, "axes.grid": True, "grid.alpha": 0.25})
    fig, axes = plt.subplots(2, 2, figsize=(14.0, 9.0))
    panels = [
        ("model_a_icu_occupancy", "rmse", "Model A: Next-Quarter ICU Occupancy (Test RMSE, lower is better)"),
        ("model_b_icu_strain", "roc_auc", "Model B: Next-Quarter ICU High Strain (Test ROC-AUC, higher is better)"),
        ("model_c_elective_wait", "rmse", "Model C: Next-Quarter Elective Wait (Test RMSE, lower is better)"),
        ("model_d_workforce_burnout", "rmse", "Model D: Next-Year Workforce Burnout Audit (Test RMSE, lower is better)"),
    ]

    for ax, (mkey, metric, title) in zip(axes.flat, panels):
        sub = comparison_df[(comparison_df["model_key"] == mkey) & (comparison_df["split"] == "test")].copy()
        if sub.empty:
            ax.set_visible(False)
            continue
        ascending = metric != "roc_auc"
        sub = sub.sort_values(metric, ascending=ascending)
        colors = [
            "#64748b" if "Persistence" in name else ("#0f766e" if sel else "#2563eb")
            for name, sel in zip(sub["candidate"], sub["selected_ml"])
        ]
        bars = ax.barh(sub["candidate"], sub[metric], color=colors, alpha=0.90)
        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_xlabel(metric.upper())
        for bar, val in zip(bars, sub[metric]):
            ax.text(
                bar.get_width() * 1.01,
                bar.get_y() + bar.get_height() / 2.0,
                f"{val:.4f}",
                va="center",
                fontsize=8.5,
            )

    fig.suptitle(
        "Stage 4 ML Pipeline: Held-Out 2024 Chronological Test Performance vs Persistence",
        fontsize=13.0,
        fontweight="bold",
        y=0.98,
    )
    fig.text(
        0.5,
        0.01,
        f"Teal = validation-selected ML model | Slate = Persistence baseline. {SYNTHETIC_DATA_DISCLOSURE}",
        ha="center",
        fontsize=8.0,
        color="#475569",
    )
    fig.tight_layout(rect=[0.0, 0.03, 1.0, 0.95])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    return out_path


def plot_shap_summary(shap_tables: dict[str, pd.DataFrame], out_path: Path) -> Path:
    """Save a 2x2 global SHAP feature importance chart for Models A, B, C, and D."""
    plt.rcParams.update({"font.size": 9.0, "axes.grid": True, "grid.alpha": 0.25})
    fig, axes = plt.subplots(2, 2, figsize=(14.5, 9.5))
    titles = [
        ("model_a_icu_occupancy", "Model A (ICU Occupancy) — Top 10 SHAP Drivers"),
        ("model_b_icu_strain", "Model B (High ICU Strain) — Top 10 SHAP Drivers"),
        ("model_c_elective_wait", "Model C (Elective Wait Weeks) — Top 10 SHAP Drivers"),
        ("model_d_workforce_burnout", "Model D (Workforce Burnout Audit) — Top 10 SHAP Drivers"),
    ]
    colors = ["#0f766e", "#b91c1c", "#1d4ed8", "#7c3aed"]

    for ax, color, (mkey, title) in zip(axes.flat, colors, titles):
        df = shap_tables.get(mkey)
        if df is None or df.empty:
            ax.set_visible(False)
            continue
        top10 = df.head(10).iloc[::-1]
        ax.barh(top10["feature"], top10["mean_abs_shap"], color=color, alpha=0.88)
        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_xlabel("Mean |SHAP value| (2024 Test Set)")

    fig.suptitle(
        "Stage 4 Explainability: Global SHAP Feature Importance Across All ML Models",
        fontsize=13.0,
        fontweight="bold",
        y=0.98,
    )
    fig.text(0.5, 0.01, SYNTHETIC_DATA_DISCLOSURE, ha="center", fontsize=8.0, color="#475569")
    fig.tight_layout(rect=[0.0, 0.03, 1.0, 0.95])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    return out_path


def plot_diagnostics(
    test_preds_df: pd.DataFrame,
    model_b_prob: np.ndarray,
    model_b_true: np.ndarray,
    out_path: Path,
) -> Path:
    """Save 1x3 diagnostic figure: Model A Actual vs Pred, Model C Actual vs Pred, Model B Calibration."""
    plt.rcParams.update({"font.size": 9.5, "axes.grid": True, "grid.alpha": 0.25})
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 5.0))

    # Panel 1: Model A
    ax = axes[0]
    ax.scatter(
        test_preds_df["actual_icu_occupancy_pct"],
        test_preds_df["pred_icu_occupancy_pct"],
        alpha=0.35,
        s=16,
        color="#0f766e",
    )
    lo = min(test_preds_df["actual_icu_occupancy_pct"].min(), test_preds_df["pred_icu_occupancy_pct"].min())
    hi = max(test_preds_df["actual_icu_occupancy_pct"].max(), test_preds_df["pred_icu_occupancy_pct"].max())
    ax.plot([lo, hi], [lo, hi], "--", color="#334155", linewidth=1.2)
    ax.set_title("Model A: 2024 Test ICU Occupancy (%)", fontweight="bold")
    ax.set_xlabel("Actual Next-Quarter ICU (%)")
    ax.set_ylabel("Predicted Next-Quarter ICU (%)")

    # Panel 2: Model C
    ax = axes[1]
    ax.scatter(
        test_preds_df["actual_elective_wait_weeks"],
        test_preds_df["pred_elective_wait_weeks"],
        alpha=0.35,
        s=16,
        color="#1d4ed8",
    )
    lo = min(test_preds_df["actual_elective_wait_weeks"].min(), test_preds_df["pred_elective_wait_weeks"].min())
    hi = max(test_preds_df["actual_elective_wait_weeks"].max(), test_preds_df["pred_elective_wait_weeks"].max())
    ax.plot([lo, hi], [lo, hi], "--", color="#334155", linewidth=1.2)
    ax.set_title("Model C: 2024 Test Elective Wait (Weeks)", fontweight="bold")
    ax.set_xlabel("Actual Next-Quarter Wait (Weeks)")
    ax.set_ylabel("Predicted Next-Quarter Wait (Weeks)")

    # Panel 3: Model B reliability/calibration curve (10 quantile bins)
    ax = axes[2]
    cal_df = pd.DataFrame({"prob": model_b_prob, "y": model_b_true})
    cal_df["bin"] = pd.qcut(cal_df["prob"].rank(method="first"), q=10, labels=False)
    grp = cal_df.groupby("bin", as_index=False).agg(mean_prob=("prob", "mean"), frac_pos=("y", "mean"))
    ax.plot([0, 1], [0, 1], "--", color="#334155", linewidth=1.2, label="Perfect calibration")
    ax.plot(grp["mean_prob"], grp["frac_pos"], marker="o", color="#b91c1c", linewidth=2.0, label="Model B")
    ax.set_title("Model B: 2024 Test Probability Calibration", fontweight="bold")
    ax.set_xlabel("Mean Predicted Strain Probability")
    ax.set_ylabel("Observed High-Strain Rate")
    ax.legend(loc="upper left", fontsize=8.5)

    fig.suptitle("Stage 4 Model Diagnostics on Held-Out 2024 Chronological Test Set", fontsize=12.5, fontweight="bold", y=0.99)
    fig.text(0.5, 0.01, SYNTHETIC_DATA_DISCLOSURE, ha="center", fontsize=8.0, color="#475569")
    fig.tight_layout(rect=[0.0, 0.04, 1.0, 0.94])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    return out_path
