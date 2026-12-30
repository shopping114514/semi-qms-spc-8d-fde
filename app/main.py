"""FastAPI 主入口：QMS SPC 监控、良率钻取、Wafer 空间分析、8D 报告与 Web 看板。"""

from __future__ import annotations

from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.ai.evaluator import run_qms_eval
from app.ai.report_8d import approve_8d_report, create_8d_draft
from app.config import settings
from app.db import init_db
from app.qms.spc import analyze_equipment_spc
from app.qms.wafer_spatial import analyze_wafer_spatial
from app.qms.yield_analysis import yield_drilldown


app = FastAPI(
    title="Semi-QMS-SPC-8D-FDE (Antigravity Edition)",
    description="半导体 QMS 产线 SPC 工艺漂移监控、晶圆良率分析与 AI 辅助 8D 报告助手",
    version="1.0.0-antigravity",
)

STATIC_INDEX = Path(__file__).resolve().parent / "static" / "index.html"


@app.on_event("startup")
def _startup() -> None:
    init_db()


class SpcAnalyzeRequest(BaseModel):
    eqp_id: str = Field(default="WB-02")
    param_name: str = Field(default="wire_pull_gf")


class Draft8DRequest(BaseModel):
    eqp_id: str = Field(default="WB-02")
    wafer_id: str | None = Field(default="WAFER-002")


class Approve8DRequest(BaseModel):
    approved_by: str = Field(..., min_length=1)
    final_root_cause: str = Field(..., min_length=3)


@app.get("/", include_in_schema=False)
def serve_ui() -> FileResponse:
    return FileResponse(STATIC_INDEX)


@app.get("/api/health")
def health_check() -> dict:
    return {
        "status": "ok",
        "edition": settings.edition,
        "use_mock_llm": settings.use_mock_llm or not bool(settings.llm_api_key.strip()),
    }


@app.post("/api/qms/spc/analyze")
def api_spc_analyze(req: SpcAnalyzeRequest) -> dict:
    return analyze_equipment_spc(req.eqp_id, param_name=req.param_name)


@app.get("/api/qms/yield/drilldown")
def api_yield_drilldown() -> dict:
    return yield_drilldown()


@app.get("/api/qms/wafer/{wafer_id}")
def api_wafer_spatial(wafer_id: str) -> dict:
    res = analyze_wafer_spatial(wafer_id)
    if not res:
        raise HTTPException(status_code=404, detail=f"未找到晶圆 {wafer_id}")
    return res


@app.post("/api/qms/8d/draft")
def api_draft_8d(req: Draft8DRequest) -> dict:
    return create_8d_draft(eqp_id=req.eqp_id, wafer_id=req.wafer_id)


@app.post("/api/qms/8d/{report_id}/approve")
def api_approve_8d(report_id: int, req: Approve8DRequest) -> dict:
    try:
        res = approve_8d_report(report_id, req.approved_by, req.final_root_cause)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not res:
        raise HTTPException(status_code=404, detail=f"未找到 8D 报告 #{report_id}")
    return res


@app.get("/api/qms/eval")
def api_run_eval() -> dict:
    return run_qms_eval()
