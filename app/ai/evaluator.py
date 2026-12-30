"""自动化 QMS 评测套件：量化验证 SPC 判异准确率、晶圆空间模式分类准确率与 8D 关键数值零幻觉率。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.ai.report_8d import create_8d_draft
from app.qms.spc import analyze_equipment_spc
from app.qms.wafer_spatial import analyze_wafer_spatial
from app.qms.yield_analysis import yield_drilldown


def run_qms_eval(db_path: Path | None = None) -> dict[str, Any]:
    # 1. SPC 判异评测（WB-01 应为 IN_CONTROL，WB-02 应为 OUT_OF_CONTROL）
    spc_wb01 = analyze_equipment_spc("WB-01", db_path=db_path)
    spc_wb02 = analyze_equipment_spc("WB-02", db_path=db_path)
    spc_checks = [
        spc_wb01.get("status") == "IN_CONTROL",
        spc_wb02.get("status") == "OUT_OF_CONTROL" and spc_wb02.get("alert_count", 0) > 0,
    ]
    spc_accuracy = round(100.0 * sum(spc_checks) / len(spc_checks), 1)

    # 2. Wafer Map 空间模式评测（WAFER-001: RANDOM, WAFER-002: EDGE_RING, WAFER-003: CLUSTER）
    expected_wafers = {
        "WAFER-001": "RANDOM",
        "WAFER-002": "EDGE_RING",
        "WAFER-003": "CLUSTER",
    }
    wafer_hits = 0
    for wid, exp in expected_wafers.items():
        res = analyze_wafer_spatial(wid, db_path=db_path)
        if res and res["defect_pattern"] == exp:
            wafer_hits += 1
    wafer_accuracy = round(100.0 * wafer_hits / len(expected_wafers), 1)

    # 3. 根因机台定位命中率（最低良率机台应为 WB-02）
    drill = yield_drilldown(db_path=db_path)
    worst_eqp = (drill.get("suspect_summary", {}).get("lowest_yield_equipment") or {}).get("group_key")
    root_cause_eqp_hit = worst_eqp == "WB-02"

    # 4. 8D 报告零幻觉校验 + HITL 安全门禁校验（绝不可自动 APPROVED）
    draft = create_8d_draft(eqp_id="WB-02", wafer_id="WAFER-002", db_path=db_path)
    zero_hallucination = bool(draft["hallucination_check"]["passed"])
    hitl_enforced = draft["status"] == "DRAFT"

    return {
        "spc_detection_accuracy_pct": spc_accuracy,
        "wafer_spatial_classification_pct": wafer_accuracy,
        "root_cause_equipment_hit": root_cause_eqp_hit,
        "report_8d_zero_hallucination": zero_hallucination,
        "hitl_gate_enforced": hitl_enforced,
        "overall_passed": all([spc_accuracy == 100.0, wafer_accuracy == 100.0, root_cause_eqp_hit, zero_hallucination, hitl_enforced]),
    }
