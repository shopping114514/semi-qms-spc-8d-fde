"""AI 辅助 8D 报告生成 + 关键数值零幻觉校验 + HITL 人工签核状态机。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from app.ai.llm_client import LLMClient
from app.db import get_connection
from app.qms.spc import analyze_equipment_spc
from app.qms.wafer_spatial import analyze_wafer_spatial
from app.qms.yield_analysis import yield_drilldown


def verify_8d_zero_hallucination(report: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    """
    确定性零幻觉校验器：核对 8D 报告文本中是否正确引用了核心事实（机台号、Cpk、良率、空间缺陷模式）。
    """
    full_text = json.dumps(report, ensure_ascii=False)
    checks: dict[str, bool] = {}

    eqp_id = str(evidence.get("eqp_id", ""))
    checks["eqp_id_grounded"] = eqp_id in full_text

    spc_cpk = evidence.get("spc", {}).get("stats", {}).get("cpk")
    if spc_cpk is not None:
        checks["cpk_grounded"] = str(spc_cpk) in full_text

    wafer = evidence.get("wafer") or {}
    if wafer.get("yield_pct") is not None:
        checks["yield_pct_grounded"] = str(wafer["yield_pct"]) in full_text
    if wafer.get("defect_pattern"):
        checks["defect_pattern_grounded"] = str(wafer["defect_pattern"]) in full_text

    passed = all(checks.values()) if checks else True
    return {"passed": passed, "checks": checks}


def create_8d_draft(
    eqp_id: str,
    wafer_id: str | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    eqp_upper = eqp_id.strip().upper()
    spc_data = analyze_equipment_spc(eqp_upper, db_path=db_path)
    wafer_data = analyze_wafer_spatial(wafer_id.strip().upper(), db_path=db_path) if wafer_id else None
    drilldown = yield_drilldown(db_path=db_path)

    evidence = {
        "eqp_id": eqp_upper,
        "spc": {
            "status": spc_data.get("status"),
            "stats": spc_data.get("stats"),
            "alert_count": spc_data.get("alert_count"),
            "sample_alerts": (spc_data.get("alerts") or [])[:5],
        },
        "wafer": {
            "wafer_id": wafer_data["wafer_id"],
            "yield_pct": wafer_data["yield_pct"],
            "defect_pattern": wafer_data["defect_pattern"],
            "pattern_reason": wafer_data["pattern_reason"],
            "spatial_metrics": wafer_data["spatial_metrics"],
        }
        if wafer_data
        else None,
        "suspect_summary": drilldown.get("suspect_summary"),
    }

    client = LLMClient()
    draft = client.draft_8d_report(evidence)
    hallucination = verify_8d_zero_hallucination(draft, evidence)

    conn = get_connection(db_path)
    try:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur = conn.execute(
            """
            INSERT INTO reports_8d
                (eqp_id, wafer_id, status, hallucination_check, evidence_json, report_json, created_at)
            VALUES (?, ?, 'DRAFT', ?, ?, ?, ?)
            """,
            (
                eqp_upper,
                wafer_id.strip().upper() if wafer_id else None,
                "PASSED" if hallucination["passed"] else "FAILED",
                json.dumps(evidence, ensure_ascii=False),
                json.dumps(draft, ensure_ascii=False),
                now_str,
            ),
        )
        conn.commit()
        report_id = cur.lastrowid
        return {
            "report_id": report_id,
            "eqp_id": eqp_upper,
            "wafer_id": wafer_id.strip().upper() if wafer_id else None,
            "status": "DRAFT",
            "hallucination_check": hallucination,
            "evidence": evidence,
            "report": draft,
            "created_at": now_str,
        }
    finally:
        conn.close()


def approve_8d_report(
    report_id: int,
    approved_by: str,
    final_root_cause: str,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Human-in-the-Loop 人工审签接口：必须显式提供审核人与确认根因，方可从 DRAFT 流转为 APPROVED。"""
    if not approved_by.strip() or not final_root_cause.strip():
        raise ValueError("人工审签必须填写审核人姓名(approved_by)与最终确认根因(final_root_cause)")

    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM reports_8d WHERE id = ?", (report_id,)).fetchone()
        if not row:
            return None
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            UPDATE reports_8d
            SET status = 'APPROVED', approved_by = ?, final_root_cause = ?, approved_at = ?
            WHERE id = ?
            """,
            (approved_by.strip(), final_root_cause.strip(), now_str, report_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM reports_8d WHERE id = ?", (report_id,)).fetchone()
        return {
            "report_id": updated["id"],
            "eqp_id": updated["eqp_id"],
            "wafer_id": updated["wafer_id"],
            "status": updated["status"],
            "hallucination_check": updated["hallucination_check"],
            "approved_by": updated["approved_by"],
            "final_root_cause": updated["final_root_cause"],
            "approved_at": updated["approved_at"],
        }
    finally:
        conn.close()
