from __future__ import annotations

import json
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import Pipeline

from src.config import SYNTHETIC_DATA_DISCLOSURE, ensure_project_dirs, get_settings
from src.ml.evaluate import (
    calibrate_residual_interval,
    classification_metrics,
    evaluate_interval_coverage,
    honest_classification_verdict,
    honest_regression_verdict,
    regression_metrics,
    subgroup_regression_errors,
    tune_classification_threshold,
)
from src.ml.explainability import (
    compute_shap_explanations,
    plot_diagnostics,
    plot_model_comparison,
    plot_shap_summary,
)
from src.ml.features import (
    ChronologicalDataset,
    build_annual_workforce_ml_dataset,
    build_preprocessor,
    build_quarterly_ml_dataset,
)

warnings.filterwarnings("ignore", category=UserWarning, module="lightgbm")

RIDGE_ALPHA_GRID = (0.5, 2.0, 5.0, 20.0, 100.0)
LOGREG_C_GRID = (0.005, 0.02, 0.05, 0.1, 0.5)


def _clip_preds(
    preds: np.ndarray,
    clip_bounds: tuple[float | None, float | None] | None,
) -> np.ndarray:
    arr = np.asarray(preds, dtype=float)
    if clip_bounds is None:
        return arr
    lo, hi = clip_bounds
    if lo is not None:
        arr = np.maximum(arr, lo)
    if hi is not None:
        arr = np.minimum(arr, hi)
    return arr


def _sample_background(df: pd.DataFrame, feature_cols: list[str], seed: int, max_rows: int = 200) -> pd.DataFrame:
    sub = df[feature_cols]
    if len(sub) <= max_rows:
        return sub.copy()
    rng = np.random.default_rng(seed)
    idx = np.sort(rng.choice(len(sub), size=max_rows, replace=False))
    return sub.iloc[idx].copy()


def _regression_tree_candidates(seed: int, include_gb: bool = True) -> list[tuple[str, Any, bool]]:
    candidates: list[tuple[str, Any, bool]] = [
        (
            "RandomForest",
            RandomForestRegressor(
                n_estimators=160,
                max_depth=10,
                min_samples_leaf=5,
                random_state=seed,
                n_jobs=-1,
            ),
            False,
        ),
    ]
    if include_gb:
        candidates.append(
            (
                "GradientBoosting",
                GradientBoostingRegressor(
                    n_estimators=160,
                    learning_rate=0.05,
                    max_depth=4,
                    subsample=0.85,
                    random_state=seed,
                ),
                False,
            )
        )
    candidates.append(
        (
            "LightGBM",
            LGBMRegressor(
                n_estimators=220,
                learning_rate=0.04,
                num_leaves=31,
                subsample_for_bin=5000,
                min_child_samples=15,
                random_state=seed,
                verbosity=-1,
                n_jobs=-1,
            ),
            False,
        )
    )
    return candidates


def _classification_tree_candidates(seed: int) -> list[tuple[str, Any, bool]]:
    return [
        (
            "RandomForest",
            RandomForestClassifier(
                n_estimators=180,
                max_depth=10,
                min_samples_leaf=5,
                random_state=seed,
                n_jobs=-1,
            ),
            False,
        ),
        (
            "LightGBM",
            LGBMClassifier(
                n_estimators=220,
                learning_rate=0.04,
                num_leaves=31,
                min_child_samples=15,
                random_state=seed,
                verbosity=-1,
                n_jobs=-1,
            ),
            False,
        ),
    ]


def _train_regression_task(
    model_key: str,
    target_col: str,
    persistence_col: str,
    dataset: ChronologicalDataset,
    seed: int,
    include_gb: bool = True,
    clip_bounds: tuple[float | None, float | None] | None = None,
) -> dict[str, Any]:
    X_train = dataset.train[dataset.feature_cols]
    y_train = dataset.train[target_col].to_numpy(dtype=float)

    X_val = dataset.val[dataset.feature_cols]
    y_val = dataset.val[target_col].to_numpy(dtype=float)
    p_val = dataset.val[persistence_col].to_numpy(dtype=float)

    X_test = dataset.test[dataset.feature_cols]
    y_test = dataset.test[target_col].to_numpy(dtype=float)
    p_test = dataset.test[persistence_col].to_numpy(dtype=float)

    pers_val_m = regression_metrics(y_val, p_val, p_val)
    pers_test_m = regression_metrics(y_test, p_test, p_test)

    leaderboard: list[dict[str, Any]] = [
        {"model_key": model_key, "candidate": "Persistence", "split": "val", "selected_ml": False, **pers_val_m},
        {"model_key": model_key, "candidate": "Persistence", "split": "test", "selected_ml": False, **pers_test_m},
    ]

    trained_models: dict[str, tuple[Pipeline, np.ndarray, np.ndarray, dict[str, float], dict[str, float]]] = {}
    tuned_params: dict[str, dict[str, Any]] = {}

    # Validation-tuned RidgeLinear
    best_ridge: tuple[Pipeline, np.ndarray, np.ndarray, dict[str, float], dict[str, float]] | None = None
    best_ridge_rmse = float("inf")
    best_alpha = RIDGE_ALPHA_GRID[0]
    for alpha in RIDGE_ALPHA_GRID:
        prep = build_preprocessor(dataset.numeric_features, dataset.categorical_features, scale_numeric=True)
        pipe = Pipeline([("prep", prep), ("model", Ridge(alpha=alpha))])
        pipe.fit(X_train, y_train)
        val_pred = _clip_preds(pipe.predict(X_val), clip_bounds)
        val_m = regression_metrics(y_val, val_pred, p_val)
        if val_m["rmse"] < best_ridge_rmse:
            best_ridge_rmse = val_m["rmse"]
            best_alpha = alpha
            test_pred = _clip_preds(pipe.predict(X_test), clip_bounds)
            test_m = regression_metrics(y_test, test_pred, p_test)
            best_ridge = (pipe, val_pred, test_pred, val_m, test_m)
    assert best_ridge is not None
    trained_models["RidgeLinear"] = best_ridge
    tuned_params["RidgeLinear"] = {"alpha": best_alpha}

    # Tree-based regression candidates
    for name, est, scale_num in _regression_tree_candidates(seed=seed, include_gb=include_gb):
        prep = build_preprocessor(dataset.numeric_features, dataset.categorical_features, scale_numeric=scale_num)
        pipe = Pipeline([("prep", prep), ("model", est)])
        pipe.fit(X_train, y_train)

        val_pred = _clip_preds(pipe.predict(X_val), clip_bounds)
        test_pred = _clip_preds(pipe.predict(X_test), clip_bounds)
        val_m = regression_metrics(y_val, val_pred, p_val)
        test_m = regression_metrics(y_test, test_pred, p_test)
        trained_models[name] = (pipe, val_pred, test_pred, val_m, test_m)

    best_name = min(trained_models, key=lambda k: trained_models[k][3]["rmse"])

    for name, (_, _, _, val_m, test_m) in trained_models.items():
        is_sel = name == best_name
        leaderboard.append({"model_key": model_key, "candidate": name, "split": "val", "selected_ml": is_sel, **val_m})
        leaderboard.append({"model_key": model_key, "candidate": name, "split": "test", "selected_ml": is_sel, **test_m})

    best_pipe, best_val_pred, best_test_pred, best_val_m, best_test_m = trained_models[best_name]
    interval_spec = calibrate_residual_interval(y_val, best_val_pred, alpha=0.10)
    interval_eval = evaluate_interval_coverage(y_test, best_test_pred, interval_spec)
    verdict = honest_regression_verdict(best_name, best_test_m, pers_test_m)
    subgroups = subgroup_regression_errors(dataset.test, y_test, best_test_pred, p_test, model_key=model_key)

    shap_out = compute_shap_explanations(
        pipeline=best_pipe,
        X_background=dataset.train,
        X_explain=dataset.test,
        raw_feature_cols=dataset.feature_cols,
        max_explain_rows=300,
        random_seed=seed,
    )

    return {
        "model_key": model_key,
        "task_type": "regression",
        "target_col": target_col,
        "persistence_col": persistence_col,
        "selected_model_name": best_name,
        "selected_hyperparams": tuned_params.get(best_name, {}),
        "pipeline": best_pipe,
        "val_metrics": best_val_m,
        "test_metrics": best_test_m,
        "persistence_val_metrics": pers_val_m,
        "persistence_test_metrics": pers_test_m,
        "prediction_interval_90": {**interval_spec, **interval_eval},
        "verdict": verdict,
        "leaderboard": leaderboard,
        "subgroups_df": subgroups,
        "test_predictions": best_test_pred,
        "shap": shap_out,
    }


def _train_classification_task(
    model_key: str,
    target_col: str,
    persistence_value_col: str,
    strain_threshold: float,
    dataset: ChronologicalDataset,
    seed: int,
) -> dict[str, Any]:
    X_train = dataset.train[dataset.feature_cols]
    y_train = dataset.train[target_col].to_numpy(dtype=int)

    X_val = dataset.val[dataset.feature_cols]
    y_val = dataset.val[target_col].to_numpy(dtype=int)
    val_icu = dataset.val[persistence_value_col].to_numpy(dtype=float)
    p_val_hard = (val_icu >= strain_threshold).astype(int)
    p_val_cont = np.clip(val_icu / 100.0, 0.0, 1.0)

    X_test = dataset.test[dataset.feature_cols]
    y_test = dataset.test[target_col].to_numpy(dtype=int)
    test_icu = dataset.test[persistence_value_col].to_numpy(dtype=float)
    p_test_hard = (test_icu >= strain_threshold).astype(int)
    p_test_cont = np.clip(test_icu / 100.0, 0.0, 1.0)

    # Honest Persistence: continuous current ICU occupancy for ranking (ROC-AUC / PR-AUC),
    # hard threshold indicator for binary classification & Brier calibration.
    pers_val_m = classification_metrics(y_val, p_val_hard.astype(float), threshold=0.5, y_pred_override=p_val_hard)
    pers_val_cont = classification_metrics(
        y_val, p_val_cont, threshold=strain_threshold / 100.0, y_pred_override=p_val_hard
    )
    pers_val_m["roc_auc"] = pers_val_cont["roc_auc"]
    pers_val_m["pr_auc"] = pers_val_cont["pr_auc"]

    pers_test_m = classification_metrics(y_test, p_test_hard.astype(float), threshold=0.5, y_pred_override=p_test_hard)
    pers_test_cont = classification_metrics(
        y_test, p_test_cont, threshold=strain_threshold / 100.0, y_pred_override=p_test_hard
    )
    pers_test_m["roc_auc"] = pers_test_cont["roc_auc"]
    pers_test_m["pr_auc"] = pers_test_cont["pr_auc"]

    leaderboard: list[dict[str, Any]] = [
        {
            "model_key": model_key,
            "candidate": "Persistence",
            "split": "val",
            "selected_ml": False,
            **{k: v for k, v in pers_val_m.items() if k != "confusion_matrix"},
        },
        {
            "model_key": model_key,
            "candidate": "Persistence",
            "split": "test",
            "selected_ml": False,
            **{k: v for k, v in pers_test_m.items() if k != "confusion_matrix"},
        },
    ]

    trained: dict[str, tuple[Pipeline, np.ndarray, np.ndarray, float, dict[str, Any], dict[str, Any]]] = {}
    tuned_params: dict[str, dict[str, Any]] = {}

    # Validation-tuned un-reweighted LogisticRegression (preserves calibrated probabilities)
    best_lr: tuple[Pipeline, np.ndarray, np.ndarray, float, dict[str, Any], dict[str, Any]] | None = None
    best_lr_key = (-1.0, -1.0)
    best_c = LOGREG_C_GRID[0]
    for c_val in LOGREG_C_GRID:
        prep = build_preprocessor(dataset.numeric_features, dataset.categorical_features, scale_numeric=True)
        pipe = Pipeline(
            [
                ("prep", prep),
                ("model", LogisticRegression(C=c_val, class_weight=None, max_iter=2000, random_state=seed)),
            ]
        )
        pipe.fit(X_train, y_train)
        val_prob = pipe.predict_proba(X_val)[:, 1]
        opt_t = tune_classification_threshold(y_val, val_prob)
        val_m = classification_metrics(y_val, val_prob, threshold=opt_t)
        val_key = (
            val_m["roc_auc"] if val_m["roc_auc"] is not None else -1.0,
            -(val_m["brier_score"] if val_m["brier_score"] is not None else 1.0),
        )
        if val_key > best_lr_key:
            best_lr_key = val_key
            best_c = c_val
            test_prob = pipe.predict_proba(X_test)[:, 1]
            test_m = classification_metrics(y_test, test_prob, threshold=opt_t)
            best_lr = (pipe, val_prob, test_prob, opt_t, val_m, test_m)
    assert best_lr is not None
    trained["LogisticRegression"] = best_lr
    tuned_params["LogisticRegression"] = {"C": best_c, "class_weight": None}

    # Un-reweighted tree-based classifiers
    for name, est, scale_num in _classification_tree_candidates(seed=seed):
        prep = build_preprocessor(dataset.numeric_features, dataset.categorical_features, scale_numeric=scale_num)
        pipe = Pipeline([("prep", prep), ("model", est)])
        pipe.fit(X_train, y_train)

        val_prob = pipe.predict_proba(X_val)[:, 1]
        test_prob = pipe.predict_proba(X_test)[:, 1]
        opt_t = tune_classification_threshold(y_val, val_prob)
        val_m = classification_metrics(y_val, val_prob, threshold=opt_t)
        test_m = classification_metrics(y_test, test_prob, threshold=opt_t)
        trained[name] = (pipe, val_prob, test_prob, opt_t, val_m, test_m)

    best_name = max(
        trained,
        key=lambda k: (
            trained[k][4]["roc_auc"] if trained[k][4]["roc_auc"] is not None else -1.0,
            -(trained[k][4]["brier_score"] if trained[k][4]["brier_score"] is not None else 1.0),
        ),
    )

    for name, (_, _, _, _, val_m, test_m) in trained.items():
        is_sel = name == best_name
        leaderboard.append(
            {
                "model_key": model_key,
                "candidate": name,
                "split": "val",
                "selected_ml": is_sel,
                **{k: v for k, v in val_m.items() if k != "confusion_matrix"},
            }
        )
        leaderboard.append(
            {
                "model_key": model_key,
                "candidate": name,
                "split": "test",
                "selected_ml": is_sel,
                **{k: v for k, v in test_m.items() if k != "confusion_matrix"},
            }
        )

    best_pipe, _, best_test_prob, best_t, best_val_m, best_test_m = trained[best_name]
    verdict = honest_classification_verdict(best_name, best_test_m, pers_test_m)

    shap_out = compute_shap_explanations(
        pipeline=best_pipe,
        X_background=dataset.train,
        X_explain=dataset.test,
        raw_feature_cols=dataset.feature_cols,
        max_explain_rows=300,
        random_seed=seed,
    )

    class_balance = {
        "train": {"positives": int(y_train.sum()), "n": int(len(y_train)), "rate": round(float(y_train.mean()), 6)},
        "val": {"positives": int(y_val.sum()), "n": int(len(y_val)), "rate": round(float(y_val.mean()), 6)},
        "test": {"positives": int(y_test.sum()), "n": int(len(y_test)), "rate": round(float(y_test.mean()), 6)},
    }

    return {
        "model_key": model_key,
        "task_type": "classification",
        "target_col": target_col,
        "strain_threshold_icu_pct": strain_threshold,
        "selected_model_name": best_name,
        "selected_hyperparams": tuned_params.get(best_name, {}),
        "decision_threshold": best_t,
        "class_balance_by_split": class_balance,
        "pipeline": best_pipe,
        "val_metrics": best_val_m,
        "test_metrics": best_test_m,
        "persistence_val_metrics": pers_val_m,
        "persistence_test_metrics": pers_test_m,
        "verdict": verdict,
        "leaderboard": leaderboard,
        "test_probabilities": best_test_prob,
        "shap": shap_out,
    }


def run_stage4_ml_pipeline() -> dict[str, Any]:
    """Train, evaluate, explain, and persist Models A, B, C, and D with zero leakage."""
    settings = ensure_project_dirs(get_settings())
    seed = settings.random_seed

    q_ds = build_quarterly_ml_dataset()
    a_ds = build_annual_workforce_ml_dataset()

    res_a = _train_regression_task(
        model_key="model_a_icu_occupancy",
        target_col="target_icu_occupancy_pct",
        persistence_col="icu_occupancy_pct",
        dataset=q_ds,
        seed=seed,
        include_gb=True,
        clip_bounds=(0.0, 100.0),
    )
    res_b = _train_classification_task(
        model_key="model_b_icu_strain",
        target_col="target_icu_high_strain",
        persistence_value_col="icu_occupancy_pct",
        strain_threshold=q_ds.metadata["icu_strain_threshold"],
        dataset=q_ds,
        seed=seed,
    )
    res_c = _train_regression_task(
        model_key="model_c_elective_wait",
        target_col="target_elective_wait_weeks",
        persistence_col="elective_wait_weeks",
        dataset=q_ds,
        seed=seed,
        include_gb=True,
        clip_bounds=(0.0, None),
    )
    res_d = _train_regression_task(
        model_key="model_d_workforce_burnout",
        target_col="target_burnout_index",
        persistence_col="burnout_index",
        dataset=a_ds,
        seed=seed,
        include_gb=False,
        clip_bounds=(0.0, 100.0),
    )

    all_results = {
        "model_a_icu_occupancy": (res_a, q_ds),
        "model_b_icu_strain": (res_b, q_ds),
        "model_c_elective_wait": (res_c, q_ds),
        "model_d_workforce_burnout": (res_d, a_ds),
    }

    # Save reproducible model bundles (.joblib)
    model_paths: dict[str, str] = {}
    shap_tables: dict[str, pd.DataFrame] = {}

    for mkey, (res, ds) in all_results.items():
        bundle = {
            "model_key": mkey,
            "task_type": res["task_type"],
            "selected_model_name": res["selected_model_name"],
            "selected_hyperparams": res.get("selected_hyperparams", {}),
            "pipeline": res["pipeline"],
            "feature_cols": ds.feature_cols,
            "numeric_features": ds.numeric_features,
            "categorical_features": ds.categorical_features,
            "strain_bounds": ds.strain_bounds,
            "prediction_interval_90": res.get("prediction_interval_90"),
            "decision_threshold": res.get("decision_threshold"),
            "strain_threshold_icu_pct": res.get("strain_threshold_icu_pct"),
            "background_sample": _sample_background(ds.train, ds.feature_cols, seed=seed, max_rows=200),
        }
        mpath = settings.models_dir / f"{mkey}.joblib"
        joblib.dump(bundle, mpath)
        model_paths[mkey] = mpath.relative_to(settings.project_root).as_posix()

        imp_df = res["shap"]["importance_df"]
        shap_tables[mkey] = imp_df
        imp_df.to_csv(settings.outputs_tables_dir / f"ml_shap_importance_{mkey}.csv", index=False)

    # Save leaderboards & subgroup audits
    comp_rows = res_a["leaderboard"] + res_b["leaderboard"] + res_c["leaderboard"] + res_d["leaderboard"]
    comp_df = pd.DataFrame(comp_rows)
    comp_df.to_csv(settings.outputs_tables_dir / "ml_model_comparison.csv", index=False)

    subgroup_df = pd.concat(
        [res_a["subgroups_df"], res_c["subgroups_df"], res_d["subgroups_df"]],
        ignore_index=True,
    )
    subgroup_df.to_csv(settings.outputs_tables_dir / "ml_subgroup_errors.csv", index=False)

    # Save 2024 held-out test predictions (quarterly Models A, B, C)
    test_preds = q_ds.test[
        [
            "system_id",
            "system_code",
            "system_name",
            "country_name",
            "income_group",
            "area_type",
            "year_quarter",
            "target_year_quarter",
        ]
    ].copy()
    test_preds["actual_icu_occupancy_pct"] = q_ds.test["target_icu_occupancy_pct"].to_numpy()
    test_preds["pred_icu_occupancy_pct"] = np.round(res_a["test_predictions"], 4)
    test_preds["persistence_icu_occupancy_pct"] = q_ds.test["icu_occupancy_pct"].to_numpy()
    test_preds["actual_icu_high_strain"] = q_ds.test["target_icu_high_strain"].to_numpy(dtype=int)
    test_preds["pred_icu_high_strain_prob"] = np.round(res_b["test_probabilities"], 4)
    test_preds["actual_elective_wait_weeks"] = q_ds.test["target_elective_wait_weeks"].to_numpy()
    test_preds["pred_elective_wait_weeks"] = np.round(res_c["test_predictions"], 4)
    test_preds["persistence_elective_wait_weeks"] = q_ds.test["elective_wait_weeks"].to_numpy()
    test_preds.to_csv(settings.outputs_tables_dir / "ml_test_predictions.csv", index=False)

    # Generate diagnostic & explainability figures
    fig_comp = plot_model_comparison(comp_df, settings.outputs_figures_dir / "fig_ml_model_comparison.png")
    fig_shap = plot_shap_summary(shap_tables, settings.outputs_figures_dir / "fig_ml_shap_summary.png")
    fig_diag = plot_diagnostics(
        test_preds_df=test_preds,
        model_b_prob=res_b["test_probabilities"],
        model_b_true=q_ds.test["target_icu_high_strain"].to_numpy(dtype=int),
        out_path=settings.outputs_figures_dir / "fig_ml_calibration_residuals.png",
    )

    # Build and save ml_registry.json
    registry: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "random_seed": seed,
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
        "datasets": {
            "quarterly": q_ds.metadata,
            "annual_workforce": a_ds.metadata,
        },
        "train_only_strain_bounds": q_ds.strain_bounds,
        "figures": {
            "model_comparison": fig_comp.relative_to(settings.project_root).as_posix(),
            "shap_summary": fig_shap.relative_to(settings.project_root).as_posix(),
            "diagnostics": fig_diag.relative_to(settings.project_root).as_posix(),
        },
        "models": {},
    }

    for mkey, (res, ds) in all_results.items():
        model_entry: dict[str, Any] = {
            "artifact_path": model_paths[mkey],
            "task_type": res["task_type"],
            "target_col": res["target_col"],
            "selected_model_name": res["selected_model_name"],
            "selected_hyperparams": res.get("selected_hyperparams", {}),
            "feature_count": len(ds.feature_cols),
            "val_metrics": res["val_metrics"],
            "test_metrics": res["test_metrics"],
            "persistence_val_metrics": res["persistence_val_metrics"],
            "persistence_test_metrics": res["persistence_test_metrics"],
            "prediction_interval_90": res.get("prediction_interval_90"),
            "decision_threshold": res.get("decision_threshold"),
            "strain_threshold_icu_pct": res.get("strain_threshold_icu_pct"),
            "verdict": res["verdict"],
            "shap_explainer": res["shap"]["explainer_type"],
            "top_5_shap_features": res["shap"]["importance_df"].head(5).to_dict(orient="records"),
        }
        if "class_balance_by_split" in res:
            model_entry["class_balance_by_split"] = res["class_balance_by_split"]
        registry["models"][mkey] = model_entry

    reg_path = settings.models_dir / "ml_registry.json"
    reg_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")
    return registry


if __name__ == "__main__":
    summary = run_stage4_ml_pipeline()
    print("=== Stage 4 ML Pipeline Complete ===")
    for mkey, info in summary["models"].items():
        print(
            f"\n[{mkey}] selected={info['selected_model_name']} | "
            f"status={info['verdict']['deployment_status']}"
        )
        if info.get("selected_hyperparams"):
            print(f"  Hyperparams:         {info['selected_hyperparams']}")
        print(f"  Test metrics:        {info['test_metrics']}")
        print(f"  Persistence (test):  {info['persistence_test_metrics']}")
        print(f"  Honest assessment:   {info['verdict']['honest_assessment']}")
