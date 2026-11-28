import json
from pathlib import Path
import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from ml.allocator import run_jev_allocator
from ml.train_models import train_all

app = FastAPI(
    title="Fusion Health — AI Capacity & Zero-Waste Operations Copilot",
    description="10Alytics Global Hackathon 2026 (Track 1: Health) — Team Fusion",
    version="1.0.0",
)

templates = Jinja2Templates(directory="app/templates")
ARTIFACTS = Path("artifacts")

if not (ARTIFACTS / "panel.pkl").exists():
    train_all()

PANEL = pd.read_pickle(ARTIFACTS / "panel.pkl")
REGIONS = pd.read_pickle(ARTIFACTS / "regions_2024.pkl")
METRICS = json.loads((ARTIFACTS / "metrics.json").read_text())
COUNTRIES = sorted(REGIONS["country_name"].unique().tolist())


class AllocateRequest(BaseModel):
    country: str = Field(default="ALL", description="Country name or ALL")
    total_budget: float = Field(default=1000.0, gt=10.0, le=50000.0)
    cap_multiplier: float = Field(default=1.6, gt=1.05, le=4.0)
    floor_multiplier: float = Field(default=0.4, ge=0.05, lt=0.95)


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request, "index.html",
        {"request": request, "countries": COUNTRIES, "metrics": METRICS},
    )


@app.get("/api/overview")
def api_overview(country: str = Query(default="ALL")):
    df = PANEL if country == "ALL" else PANEL[PANEL["country_name"] == country]
    r24 = REGIONS if country == "ALL" else REGIONS[REGIONS["country_name"] == country]
    if r24.empty:
        raise HTTPException(status_code=404, detail="Country not found")

    q = (
        df.groupby(["date_id", "year_quarter", "pandemic_phase", "country_name"], as_index=False)[
            ["icu_occupancy_pct", "ed_4hr_pct", "elective_wait_weeks", "respiratory_illness_pct"]
        ]
        .mean()
        .groupby(["date_id", "year_quarter", "pandemic_phase"], as_index=False)[
            ["icu_occupancy_pct", "ed_4hr_pct", "elective_wait_weeks", "respiratory_illness_pct"]
        ]
        .mean()
        .sort_values("date_id")
    )

    uk_yr = PANEL[PANEL["country_name"] == "United Kingdom"].groupby("year", as_index=False).agg(
        uk_wait=("elective_wait_weeks", "mean"),
        uk_spend=("health_spend_per_capita_usd", "mean"),
        uk_vacancy=("vacancy_rate_pct", "mean"),
        uk_burnout=("burnout_index", "mean"),
    )
    eu_yr = (
        PANEL[PANEL["is_eu_member"] == True]
        .groupby(["year", "country_name"], as_index=False)[
            ["elective_wait_weeks", "health_spend_per_capita_usd", "vacancy_rate_pct", "burnout_index"]
        ]
        .mean()
        .groupby("year", as_index=False)[
            ["elective_wait_weeks", "health_spend_per_capita_usd", "vacancy_rate_pct", "burnout_index"]
        ]
        .mean()
        .rename(columns={
            "elective_wait_weeks": "eu_wait",
            "health_spend_per_capita_usd": "eu_spend",
            "vacancy_rate_pct": "eu_vacancy",
            "burnout_index": "eu_burnout",
        })
    )
    uk_eu = uk_yr.merge(eu_yr, on="year").round(2)

    wf_q4 = df[df["quarter"] == 4][
        ["system_name", "country_name", "year", "income_group", "vacancy_rate_pct", "burnout_index"]
    ].round(2)

    lb = (
        REGIONS.groupby(["country_name", "income_group", "who_region"], as_index=False)
        .agg(
            efficiency_score=("efficiency_score", "mean"),
            strain_score=("strain_score", "mean"),
            spend_usd=("health_spend_per_capita_usd", "mean"),
            elective_wait=("elective_wait_weeks", "mean"),
            alos=("avg_length_of_stay_days", "mean"),
            avoidable_co2_tonnes=("avoidable_co2_tonnes", "sum"),
        )
        .sort_values("efficiency_score", ascending=False)
        .round(2)
    )

    arch = (
        REGIONS.groupby("archetype", as_index=False)
        .agg(
            regions=("system_id", "count"),
            avg_strain=("strain_score", "mean"),
            avg_efficiency=("efficiency_score", "mean"),
            avg_alos=("avg_length_of_stay_days", "mean"),
            avg_wait_delta=("wait_recovery_delta", "mean"),
        )
        .round(2)
    )

    kpis = {
        "regions_count": int(len(r24)),
        "avg_icu_2024": round(float(r24["icu_occupancy_pct"].mean()), 1),
        "avg_wait_2024": round(float(r24["elective_wait_weeks"].mean()), 1),
        "avg_strain_2024": round(float(r24["strain_score"].mean()), 1),
        "avg_efficiency_2024": round(float(r24["efficiency_score"].mean()), 1),
        "avoidable_bed_days_m": round(float(r24["avoidable_bed_days"].sum() / 1e6), 2),
        "avoidable_co2_kt": round(float(r24["avoidable_co2_tonnes"].sum() / 1e3), 1),
        "avoidable_waste_kt": round(float(r24["avoidable_waste_tonnes"].sum() / 1e3), 1),
    }

    return {
        "kpis": kpis,
        "quarterly": q.round(2).to_dict(orient="records"),
        "uk_eu": uk_eu.to_dict(orient="records"),
        "workforce_scatter": wf_q4.to_dict(orient="records"),
        "leaderboard": lb.to_dict(orient="records"),
        "archetypes": arch.to_dict(orient="records"),
        "metrics": METRICS,
        "forecasts": r24.sort_values("pred_strain_2025q1", ascending=False)[
            [
                "system_name", "country_name", "area_type", "archetype",
                "icu_occupancy_pct", "pred_icu_2025q1",
                "elective_wait_weeks", "pred_wait_2025q1",
                "strain_score", "pred_strain_2025q1", "efficiency_score",
            ]
        ].round(2).to_dict(orient="records"),
    }


@app.post("/api/allocate")
def api_allocate(req: AllocateRequest):
    sub = REGIONS if req.country == "ALL" else REGIONS[REGIONS["country_name"] == req.country]
    if sub.empty:
        raise HTTPException(status_code=404, detail="Country not found")
    try:
        return run_jev_allocator(
            sub,
            total_budget=req.total_budget,
            cap_multiplier=req.cap_multiplier,
            floor_multiplier=req.floor_multiplier,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))