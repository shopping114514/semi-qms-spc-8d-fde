"""OpenAI 兼容大模型客户端（支持任意厂商 BASE_URL，并在无 Key 时提供确定性离线 Mock 兜底）。"""

from __future__ import annotations

import json
from typing import Any
from openai import OpenAI
from app.config import settings


class LLMClient:
    def __init__(self) -> None:
        self.use_mock = settings.use_mock_llm or not bool(settings.llm_api_key.strip())
        self._client: OpenAI | None = None
        if not self.use_mock:
            self._client = OpenAI(
                api_key=settings.llm_api_key,
                base_url=settings.llm_base_url,
                timeout=30.0,
            )

    def draft_8d_report(self, evidence: dict[str, Any]) -> dict[str, Any]:
        if self.use_mock or self._client is None:
            return self._mock_8d(evidence)

        system_prompt = (
            "你是一名资深半导体封测厂 QMS 质量工程师 AI 助手。"
            "请严格基于输入的 SPC、多维良率与 Wafer 空间分析证据起草 8D 报告 JSON（字段 d1..d8）。"
            "严禁编造任何未出现在证据中的良率、Cpk 或机台号；最终根因定责与结案放行必须标注需人工确认。"
        )
        try:
            resp = self._client.chat.completions.create(
                model=settings.llm_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(evidence, ensure_ascii=False)},
                ],
                response_format={"type": "json_object"},
                temperature=0.2,
            )
            data = json.loads(resp.choices[0].message.content or "{}")
            data["mode"] = f"live_api:{settings.llm_model}"
            return data
        except Exception as exc:
            fallback = self._mock_8d(evidence)
            fallback["mode"] = f"mock_fallback ({type(exc).__name__})"
            return fallback

    def _mock_8d(self, evidence: dict[str, Any]) -> dict[str, Any]:
        eqp = evidence["eqp_id"]
        spc = evidence.get("spc") or {}
        wafer = evidence.get("wafer") or {}
        cpk = spc.get("stats", {}).get("cpk", "N/A")
        alerts = spc.get("alert_count", 0)
        yield_pct = wafer.get("yield_pct", "N/A")
        pattern = wafer.get("defect_pattern", "UNKNOWN")
        pattern_reason = wafer.get("pattern_reason", "暂无晶圆空间分析数据")

        return {
            "mode": "offline_mock",
            "d1_team": f"由 FDE、工艺工程师(PE)、设备工程师(EE)及质量工程师(QE)组成 {eqp} 专项改善小组。",
            "d2_problem": (
                f"机台 {eqp} 焊线拉力 SPC 监控触发 {alerts} 条判异告警（Cpk={cpk}）；"
                f"关联晶圆 {wafer.get('wafer_id', 'N/A')} 良率降至 {yield_pct}%，空间模式识别为 {pattern}。"
            ),
            "d3_containment": (
                f"立即对 {eqp} 近期加工批次执行人工 Hold 隔离，并由 QE 复检同腔室近 3 批在制品（严禁 AI 自动放行）。"
            ),
            "d4_root_cause_hypothesis": (
                f"【待人工确认根因假设】{pattern_reason}；结合 {eqp} 的 SPC 漂移趋势，优先排查加热温场/夹具边缘受力与超声参数漂移。"
            ),
            "d5_permanent_actions": (
                f"建议在人工确认根因后，对 {eqp} 执行 PM 保养、重新校准边缘温场/键合参数，并收紧 SPC 预警阈值。"
            ),
            "d6_verification": "维修后连续跟踪 3 批首件量测数据，确认 Cpk 恢复至 >= 1.33 且晶圆边缘良率恢复至 >= 95%。",
            "d7_prevention": "将该故障特征与 SPC 判异规则同步沉淀至全厂 QMS 预警模板，推广至同型号机台预防再发生。",
            "d8_closure": "【待人工签核】本报告当前为 AI 草稿（DRAFT），须由质量工程师核实数据与根因并签核后方可结案。",
        }
