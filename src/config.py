from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

SYNTHETIC_DATA_DISCLOSURE = (
    "All performance, workforce, and spending values are synthetic; "
    "do not cite as real-world evidence."
)


def _resolve_path(root: Path, value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (root / p).resolve()


@dataclass(frozen=True)
class Settings:
    project_root: Path
    data_raw_dir: Path
    data_processed_dir: Path
    outputs_dir: Path
    outputs_tables_dir: Path
    outputs_figures_dir: Path
    outputs_reports_dir: Path
    models_dir: Path
    artifacts_dir: Path
    random_seed: int
    groq_api_key: str | None
    groq_model: str
    typesafe_api_key: str | None
    typesafe_base_url: str | None
    jev_model: str
    synthetic_data_disclosure: str = SYNTHETIC_DATA_DISCLOSURE

    @property
    def has_groq_key(self) -> bool:
        return bool(self.groq_api_key and not self.groq_api_key.startswith("your_"))

    @property
    def has_typesafe_key(self) -> bool:
        return bool(self.typesafe_api_key and not self.typesafe_api_key.startswith("your_"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    project_root = Path(__file__).resolve().parent.parent
    env_file = project_root / ".env"
    if env_file.exists():
        load_dotenv(env_file)

    data_raw_dir = _resolve_path(project_root, os.getenv("DATA_RAW_DIR", "data/raw"))
    data_processed_dir = _resolve_path(project_root, os.getenv("DATA_PROCESSED_DIR", "data/processed"))
    outputs_dir = _resolve_path(project_root, os.getenv("OUTPUTS_DIR", "outputs"))
    models_dir = _resolve_path(project_root, os.getenv("MODELS_DIR", "models"))
    artifacts_dir = _resolve_path(project_root, os.getenv("ARTIFACTS_DIR", "artifacts"))

    return Settings(
        project_root=project_root,
        data_raw_dir=data_raw_dir,
        data_processed_dir=data_processed_dir,
        outputs_dir=outputs_dir,
        outputs_tables_dir=outputs_dir / "tables",
        outputs_figures_dir=outputs_dir / "figures",
        outputs_reports_dir=outputs_dir / "reports",
        models_dir=models_dir,
        artifacts_dir=artifacts_dir,
        random_seed=int(os.getenv("RANDOM_SEED", "42")),
        groq_api_key=os.getenv("GROQ_API_KEY"),
        groq_model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        typesafe_api_key=os.getenv("TYPESAFE_API_KEY"),
        typesafe_base_url=os.getenv("TYPESAFE_BASE_URL"),
        jev_model=os.getenv("JEV_MODEL", "jev-1.13.0"),
    )


def ensure_project_dirs(settings: Settings | None = None) -> Settings:
    s = settings or get_settings()
    for path in (
        s.data_processed_dir,
        s.outputs_dir,
        s.outputs_tables_dir,
        s.outputs_figures_dir,
        s.outputs_reports_dir,
        s.models_dir,
        s.artifacts_dir,
    ):
        path.mkdir(parents=True, exist_ok=True)
    return s

