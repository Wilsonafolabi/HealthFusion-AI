import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.preprocess import load_and_build_panel, minmax_norm

NUM_FEATURES = [
    "icu_occupancy_pct", "elective_wait_weeks", "ed_4hr_pct",
    "avg_length_of_stay_days", "readmission_30d_pct", "beds_per_1000",
    "health_spend_per_capita_usd", "doctors_per_1000", "nurses_per_1000",
    "vacancy_rate_pct", "burnout_index", "cardiovascular_prevalence_pct",
    "diabetes_prevalence_pct", "respiratory_illness_pct",
    "icu_occupancy_pct_lag1", "icu_occupancy_pct_lag4", "icu_occupancy_pct_roll4",
    "elective_wait_weeks_lag1", "elective_wait_weeks_lag4", "elective_wait_weeks_roll4",
    "ed_4hr_pct_lag1", "avg_length_of_stay_days_lag1", "strain_score", "strain_score_lag1",
    "quarter", "is_acute_pandemic",
]
CAT_FEATURES = ["income_group", "healthcare_model", "area_type"]


def train_all(data_dir: str = "data", out_dir: str = "artifacts") -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    df = load_and_build_panel(data_dir)
    g = df.groupby("system_id")
    df["target_icu_next_q"] = g["icu_occupancy_pct"].shift(-1)
    df["target_wait_next_q"] = g["elective_wait_weeks"].shift(-1)
    df["target_strain_next_q"] = g["strain_score"].shift(-1)

    model_df = df.dropna(subset=["target_icu_next_q", "icu_occupancy_pct_lag4"]).copy()
    train_mask = model_df["date_id"] <= 23
    test_mask = model_df["date_id"] >= 24

    X_train = model_df.loc[train_mask, NUM_FEATURES + CAT_FEATURES]
    X_test = model_df.loc[test_mask, NUM_FEATURES + CAT_FEATURES]

    pre = ColumnTransformer([
        ("num", "passthrough", NUM_FEATURES),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT_FEATURES),
    ])

    metrics = {}
    trained_models = {}
    targets = [
        ("icu", "target_icu_next_q", "icu_occupancy_pct"),
        ("wait", "target_wait_next_q", "elective_wait_weeks"),
        ("strain", "target_strain_next_q", "strain_score"),
    ]

    for key, target_col, base_col in targets:
        y_train = model_df.loc[train_mask, target_col]
        y_test = model_df.loc[test_mask, target_col]
        base_mae = mean_absolute_error(y_test, model_df.loc[test_mask, base_col])

        pipe = Pipeline([
            ("pre", pre),
            ("reg", HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_depth=5, random_state=42)),
        ])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)
        mae = mean_absolute_error(y_test, preds)

        metrics[key] = {
            "mae": round(float(mae), 3),
            "rmse": round(float(root_mean_squared_error(y_test, preds)), 3),
            "r2": round(float(r2_score(y_test, preds)), 3),
            "naive_mae": round(float(base_mae), 3),
            "improvement_pct": round(float((base_mae - mae) / base_mae * 100), 1),
        }
        pipe.fit(model_df[NUM_FEATURES + CAT_FEATURES], model_df[target_col])
        joblib.dump(pipe, out / f"forecast_{key}.joblib")
        trained_models[key] = pipe

    latest_q = df[df["date_id"] == df["date_id"].max()].copy()
    latest_q["pred_icu_2025q1"] = trained_models["icu"].predict(latest_q[NUM_FEATURES + CAT_FEATURES]).round(2)
    latest_q["pred_wait_2025q1"] = trained_models["wait"].predict(latest_q[NUM_FEATURES + CAT_FEATURES]).round(2)
    latest_q["pred_strain_2025q1"] = trained_models["strain"].predict(latest_q[NUM_FEATURES + CAT_FEATURES]).round(2)

    df24 = df[df["year"] == 2024].groupby(
        [
            "system_id", "system_name", "country_name", "iso3", "who_region",
            "income_group", "is_eu_member", "healthcare_model", "area_type",
            "population_thousands", "hospitals_count",
        ],
        as_index=False,
    ).agg(
        icu_occupancy_pct=("icu_occupancy_pct", "mean"),
        elective_wait_weeks=("elective_wait_weeks", "mean"),
        ed_4hr_pct=("ed_4hr_pct", "mean"),
        avg_length_of_stay_days=("avg_length_of_stay_days", "mean"),
        readmission_30d_pct=("readmission_30d_pct", "mean"),
        health_spend_per_capita_usd=("health_spend_per_capita_usd", "mean"),
        doctors_per_1000=("doctors_per_1000", "mean"),
        nurses_per_1000=("nurses_per_1000", "mean"),
        beds_per_1000=("beds_per_1000", "mean"),
        vacancy_rate_pct=("vacancy_rate_pct", "mean"),
        burnout_index=("burnout_index", "mean"),
        strain_score=("strain_score", "mean"),
        avoidable_bed_days=("avoidable_bed_days", "sum"),
        avoidable_co2_tonnes=("avoidable_co2_tonnes", "sum"),
        avoidable_waste_tonnes=("avoidable_waste_tonnes", "sum"),
    )

    df24["throughput_index"] = (
        0.30 * (100 - minmax_norm(df24["elective_wait_weeks"]) * 100)
        + 0.25 * minmax_norm(df24["ed_4hr_pct"]) * 100
        + 0.25 * (100 - minmax_norm(df24["avg_length_of_stay_days"]) * 100)
        + 0.20 * (100 - minmax_norm(df24["readmission_30d_pct"]) * 100)
    )

    eff_pipe = Pipeline([
        ("pre", ColumnTransformer([
            ("num", StandardScaler(), ["health_spend_per_capita_usd", "doctors_per_1000", "nurses_per_1000", "beds_per_1000"]),
            ("cat", OneHotEncoder(handle_unknown="ignore"), ["income_group"]),
        ])),
        ("reg", Ridge(alpha=1.0)),
    ])
    eff_pipe.fit(df24, df24["throughput_index"])
    df24["efficiency_residual"] = df24["throughput_index"] - eff_pipe.predict(df24)
    df24["efficiency_score"] = (minmax_norm(df24["efficiency_residual"]) * 100).round(2)
    joblib.dump(eff_pipe, out / "efficiency_model.joblib")

    pre19 = df[df["year"] == 2019].groupby("system_id", as_index=False).agg(
        wait_2019=("elective_wait_weeks", "mean"),
        strain_2019=("strain_score", "mean"),
    )
    df24 = df24.merge(pre19, on="system_id", how="left")
    df24["wait_recovery_delta"] = (df24["elective_wait_weeks"] - df24["wait_2019"]).round(2)
    df24["strain_recovery_delta"] = (df24["strain_score"] - df24["strain_2019"]).round(2)

    clust_cols = ["strain_score", "efficiency_score", "wait_recovery_delta", "avg_length_of_stay_days", "burnout_index"]
    km = KMeans(n_clusters=4, random_state=42, n_init=20)
    df24["cluster_id"] = km.fit_predict(StandardScaler().fit_transform(df24[clust_cols]))

    centroids = df24.groupby("cluster_id")[["avg_length_of_stay_days", "efficiency_score", "strain_score"]].mean()
    alos_cid = int(centroids["avg_length_of_stay_days"].idxmax())
    rem = centroids.drop(index=alos_cid)
    low_eff_cid = int(rem["efficiency_score"].idxmin())
    rem = rem.drop(index=low_eff_cid)
    high_eff_cid = int(rem["efficiency_score"].idxmax())
    mod_cid = int(rem.drop(index=high_eff_cid).index[0])

    label_map = {
        high_eff_cid: "Resilient High-Efficiency",
        mod_cid: "Moderate Recovery",
        low_eff_cid: "Chronic Backlog & Low Efficiency",
        alos_cid: "Extended-Stay Bottleneck",
    }
    df24["archetype"] = df24["cluster_id"].map(label_map)

    df24 = df24.merge(
        latest_q[["system_id", "pred_icu_2025q1", "pred_wait_2025q1", "pred_strain_2025q1"]],
        on="system_id",
        how="left",
    )

    df.to_pickle(out / "panel.pkl")
    df24.to_pickle(out / "regions_2024.pkl")
    with open(out / "metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

    print("Fusion Health ML training complete!")
    print(json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    train_all()