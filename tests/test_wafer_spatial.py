"""Unit tests for GIS-inspired Wafer Map spatial defect pattern recognition."""

from pathlib import Path
from app.qms.wafer_spatial import analyze_wafer_spatial
from scripts.generate_fab_data import generate_and_seed


def test_wafer_spatial_classifies_all_three_patterns(tmp_path: Path) -> None:
    db = tmp_path / "wafer.db"
    generate_and_seed(db_path=db, data_dir=tmp_path)

    w1 = analyze_wafer_spatial("WAFER-001", db_path=db)
    w2 = analyze_wafer_spatial("WAFER-002", db_path=db)
    w3 = analyze_wafer_spatial("WAFER-003", db_path=db)

    assert w1 is not None and w1["defect_pattern"] == "RANDOM"
    assert w2 is not None and w2["defect_pattern"] == "EDGE_RING"
    assert w3 is not None and w3["defect_pattern"] == "CLUSTER"
    assert w3["spatial_metrics"]["cluster_bbox"] is not None
