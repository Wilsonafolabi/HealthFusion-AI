from pathlib import Path
from src.data.audit import run_data_audit


def test_data_audit_passes(tmp_path: Path):
    report = run_data_audit(raw_dir="data/raw", output_dir=tmp_path)
    assert report["all_checks_passed"] is True, f"Failed checks: {report['integrity_checks']}"
    assert (tmp_path / "dataset_audit_summary.csv").exists()
    assert (tmp_path / "dataset_audit_report.json").exists()
