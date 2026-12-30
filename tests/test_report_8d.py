"""Unit tests for AI 8D draft zero-hallucination check, HITL gate, and Eval suite."""

from pathlib import Path
from app.ai.evaluator import run_qms_eval
from app.ai.report_8d import approve_8d_report, create_8d_draft
from scripts.generate_fab_data import generate_and_seed


def test_8d_draft_and_hitl_approval(tmp_path: Path) -> None:
    db = tmp_path / "report8d.db"
    generate_and_seed(db_path=db, data_dir=tmp_path)

    draft = create_8d_draft(eqp_id="WB-02", wafer_id="WAFER-002", db_path=db)
    assert draft["status"] == "DRAFT"  # AI 不可自动批准
    assert draft["hallucination_check"]["passed"] is True

    approved = approve_8d_report(
        report_id=draft["report_id"],
        approved_by="QE-Antigravity",
        final_root_cause="边缘温场漂移经人工复核确认",
        db_path=db,
    )
    assert approved is not None
    assert approved["status"] == "APPROVED"
    assert approved["approved_by"] == "QE-Antigravity"


def test_qms_eval_all_passed(tmp_path: Path) -> None:
    db = tmp_path / "eval.db"
    generate_and_seed(db_path=db, data_dir=tmp_path)

    summary = run_qms_eval(db_path=db)
    assert summary["overall_passed"] is True
    assert summary["spc_detection_accuracy_pct"] == 100.0
    assert summary["wafer_spatial_classification_pct"] == 100.0
    assert summary["report_8d_zero_hallucination"] is True
    assert summary["hitl_gate_enforced"] is True
