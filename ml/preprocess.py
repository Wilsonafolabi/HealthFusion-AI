from pathlib import Path
import numpy as np
import pandas as pd

WORKFORCE_COLS = [
    "doctors_per_1000",
    "nurses_per_1000",
    "vacancy_rate_pct",
    "burnout_index",
    "international_recruit_pct",
]


def minmax_norm(s: pd.Series) -> pd.Series:
    return (s - s.min()) / (s.max() - s.min() + 1e-9)


def load_and_build_panel(data_dir: str = "data") -> pd.DataFrame:
    d = Path(data_dir)
    country = pd.read_csv(d / "country.csv")
    date = pd.read_csv(d / "date.csv")
    hs = pd.read_csv(d / "health_system.csv").drop(columns=["country_id"])
    wf = pd.read_csv(d / "workforce.csv").drop(columns=["workforce_id", "country_id"])
    perf = pd.read_csv(d / "fact_health_performance.csv")

    df = (
        perf.merge(date, on="date_id", how="left")
        .merge(country, on="country_id", how="left")
        .merge(hs, on="system_id", how="left")
        .sort_values(["system_id", "date_id"])
        .reset_index(drop=True)
    )

    df = df.merge(
        wf[["system_id", "date_id"] + WORKFORCE_COLS],
        on=["system_id", "date_id"],
        how="left",
    )
    df[WORKFORCE_COLS] = df.groupby("system_id")[WORKFORCE_COLS].ffill().bfill()

    peer_bench = df.groupby("income_group").agg(
        alos_p25=("avg_length_of_stay_days", lambda s: np.percentile(s, 25)),
        readm_p25=("readmission_30d_pct", lambda s: np.percentile(s, 25)),
    ).reset_index()
    df = df.merge(peer_bench, on="income_group", how="left")

    df["total_beds"] = df["beds_per_1000"] * df["population_thousands"]
    df["quarterly_bed_days_est"] = df["total_beds"] * 91.25 * 0.80
    df["excess_alos_days"] = (df["avg_length_of_stay_days"] - df["alos_p25"]).clip(lower=0)
    df["excess_alos_share"] = df["excess_alos_days"] / df["avg_length_of_stay_days"]
    df["excess_readm_pct"] = (df["readmission_30d_pct"] - df["readm_p25"]).clip(lower=0) / 100.0

    df["avoidable_bed_days"] = df["quarterly_bed_days_est"] * (
        df["excess_alos_share"] + 0.5 * df["excess_readm_pct"]
    ).clip(upper=0.45)
    df["avoidable_co2_tonnes"] = df["avoidable_bed_days"] * 0.125
    df["avoidable_waste_tonnes"] = df["avoidable_bed_days"] * 0.0035

    df["strain_score"] = (
        0.30 * minmax_norm(df["icu_occupancy_pct"])
        + 0.25 * minmax_norm(df["elective_wait_weeks"])
        + 0.20 * minmax_norm(100 - df["ed_4hr_pct"])
        + 0.15 * minmax_norm(df["burnout_index"])
        + 0.10 * minmax_norm(df["avg_length_of_stay_days"])
    ) * 100.0

    g = df.groupby("system_id")
    for col in [
        "icu_occupancy_pct",
        "elective_wait_weeks",
        "ed_4hr_pct",
        "avg_length_of_stay_days",
        "readmission_30d_pct",
        "strain_score",
    ]:
        df[f"{col}_lag1"] = g[col].shift(1)
        df[f"{col}_lag4"] = g[col].shift(4)
        df[f"{col}_roll4"] = g[col].transform(lambda s: s.rolling(4, min_periods=1).mean())

    return df