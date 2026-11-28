from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.analytics.common import load_panels
from src.analytics.track1_pandemic_capacity import run_track1
from src.analytics.track2_uk_eu_benchmark import run_track2
from src.analytics.track3_workforce_burnout import run_track3
from src.analytics.track4_efficiency_sustainability import run_track4
from src.analytics.track5_disease_equity import run_track5
from src.config import SYNTHETIC_DATA_DISCLOSURE, ensure_project_dirs


def run_all_analytics(
    processed_dir: str | Path | None = None,
    raw_dir: str | Path | None = None,
    tables_dir: str | Path | None = None,
    figures_dir: str | Path | None = None,
) -> dict[str, Any]:
    settings = ensure_project_dirs()
    t_dir = Path(tables_dir) if tables_dir is not None else settings.outputs_tables_dir
    f_dir = Path(figures_dir) if figures_dir is not None else settings.outputs_figures_dir

    quarterly_df, annual_wf_df = load_panels(processed_dir=processed_dir, raw_dir=raw_dir)

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "synthetic_data_disclosure": SYNTHETIC_DATA_DISCLOSURE,
        "dataset_scope": {
            "quarterly_rows": int(len(quarterly_df)),
            "annual_workforce_rows": int(len(annual_wf_df)),
            "countries": int(quarterly_df["country_name"].nunique()),
            "health_systems": int(quarterly_df["system_id"].nunique()),
            "quarters": int(quarterly_df["date_id"].nunique()),
        },
        "tracks": {
            "track1_pandemic_capacity": run_track1(quarterly_df, t_dir, f_dir),
            "track2_uk_eu_benchmark": run_track2(quarterly_df, annual_wf_df, t_dir, f_dir),
            "track3_workforce_burnout": run_track3(annual_wf_df, t_dir, f_dir),
            "track4_efficiency_sustainability": run_track4(quarterly_df, t_dir, f_dir),
            "track5_disease_equity": run_track5(quarterly_df, annual_wf_df, t_dir, f_dir),
        },
    }

    master_path = t_dir / "analytics_master_summary.json"
    master_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    result = run_all_analytics()
    print(json.dumps(result, indent=2))
