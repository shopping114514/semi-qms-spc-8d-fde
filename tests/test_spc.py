"""Unit tests for dirty data cleaner and deterministic SPC engine."""

from pathlib import Path
from app.qms.spc import analyze_equipment_spc
from scripts.generate_fab_data import generate_and_seed


def test_cleaner_rejects_dirty_rows_and_spc_detects_drift(tmp_path: Path) -> None:
    db = tmp_path / "qms.db"
    report = generate_and_seed(db_path=db, data_dir=tmp_path)
    assert report["total_rejected"] == 3
    assert report["rejected_breakdown"]["missing_or_nan"] == 1
    assert report["rejected_breakdown"]["out_of_physical_range"] == 1
    assert report["rejected_breakdown"]["duplicate_record"] == 1

    wb01 = analyze_equipment_spc("WB-01", db_path=db)
    assert wb01["status"] == "IN_CONTROL"
    assert wb01["stats"]["cpk"] >= 1.33

    wb02 = analyze_equipment_spc("WB-02", db_path=db)
    assert wb02["status"] == "OUT_OF_CONTROL"
    assert wb02["alert_count"] > 0
    rules_hit = {a["rule"] for a in wb02["alerts"]}
    assert "RULE_1_BEYOND_3SIGMA" in rules_hit
    assert "RULE_2_7_POINTS_ONE_SIDE" in rules_hit
