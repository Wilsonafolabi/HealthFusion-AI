from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import SYNTHETIC_DATA_DISCLOSURE, ensure_project_dirs, get_settings
from src.data.preprocessing import build_annual_workforce_panel, build_quarterly_panel

PHASE_ORDER = ["Pre-Pandemic", "Acute Pandemic", "Recovery", "Post-Pandemic"]
INCOME_ORDER = ["High income", "Upper middle income", "Lower middle income", "Low income"]
AREA_ORDER = ["Metropolitan", "Urban", "Mixed", "Rural"]

PALETTE = {
    "primary": "#0F4C81",
    "accent": "#E05A47",
    "teal": "#1B998B",
    "amber": "#E8A838",
    "purple": "#6B5B95",
    "slate": "#4A5568",
    "light_bg": "#F8FAFC",
}


def configure_plot_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "#FAFBFC",
            "axes.edgecolor": "#CBD5E1",
            "axes.grid": True,
            "grid.color": "#E2E8F0",
            "grid.linestyle": "--",
            "grid.alpha": 0.7,
            "font.size": 10,
            "axes.titlesize": 11.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 10,
            "legend.frameon": True,
            "legend.facecolor": "white",
            "legend.edgecolor": "#CBD5E1",
        }
    )


def add_synthetic_footer(fig: plt.Figure) -> None:
    fig.text(
        0.5,
        0.008,
        f"Fusion Health Analytics | {SYNTHETIC_DATA_DISCLOSURE}",
        ha="center",
        va="bottom",
        fontsize=8,
        color="#64748B",
        style="italic",
    )


def load_panels(
    processed_dir: str | Path | None = None,
    raw_dir: str | Path | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    settings = ensure_project_dirs()
    pdir = Path(processed_dir) if processed_dir is not None else settings.data_processed_dir
    q_path = pdir / "panel_quarterly.pkl"
    w_path = pdir / "panel_annual_workforce.pkl"

    if q_path.exists() and w_path.exists():
        return pd.read_pickle(q_path), pd.read_pickle(w_path)

    return (
        build_quarterly_panel(raw_dir=raw_dir, validate=True),
        build_annual_workforce_panel(raw_dir=raw_dir, validate=True),
    )


def gini_coefficient(values: np.ndarray | pd.Series) -> float:
    arr = np.asarray(values, dtype=float)
    arr = arr[~np.isnan(arr)]
    if len(arr) == 0 or np.all(arr == 0):
        return 0.0
    if np.any(arr < 0):
        arr = arr - arr.min()
    arr = np.sort(arr)
    n = len(arr)
    idx = np.arange(1, n + 1)
    return float((2.0 * np.sum(idx * arr) / (n * np.sum(arr))) - (n + 1.0) / n)
