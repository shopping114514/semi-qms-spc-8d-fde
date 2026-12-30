"""
确定性 SPC（统计过程控制）引擎：
- Xbar-R 控制图（UCL / CL / LCL）
- 过程能力指数 Cpk
- Western Electric / Nelson 判异规则（Rule 1 超 3σ、Rule 2 连续 7 点同侧、Rule 3 连续 6 点单调漂移）
"""

from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.db import get_connection


# 标准 Xbar-R 控制图系数表（按子组样本量 n=2..10）
XBAR_R_CONSTANTS: dict[int, tuple[float, float, float, float]] = {
    # n: (A2, D3, D4, d2)
    2: (1.880, 0.0, 3.267, 1.128),
    3: (1.023, 0.0, 2.574, 1.693),
    4: (0.729, 0.0, 2.282, 2.059),
    5: (0.577, 0.0, 2.114, 2.326),
    6: (0.483, 0.0, 2.004, 2.534),
}


def compute_spc_from_subgroups(
    subgroups: list[tuple[int, list[float]]],
    lsl: float,
    usl: float,
    target: float,
    baseline_count: int = 12,
) -> dict[str, Any]:
    """
    基于有序子组 [(subgroup_id, [v1, v2, ...]), ...] 计算 Xbar-R 控制限、Cpk 与判异规则。
    使用前 baseline_count 组建立稳态基线控制限，防止后期剧烈漂移把控制限撑大而掩盖异常。
    """
    if not subgroups:
        return {"error": "无可用量测数据"}

    n = len(subgroups[0][1])
    a2, d3, d4, d2 = XBAR_R_CONSTANTS.get(n, XBAR_R_CONSTANTS[5])

    points: list[dict[str, Any]] = []
    all_values: list[float] = []
    for sg_id, vals in subgroups:
        xbar = sum(vals) / len(vals)
        r_val = max(vals) - min(vals)
        all_values.extend(vals)
        points.append({"subgroup_id": sg_id, "xbar": round(xbar, 4), "r": round(r_val, 4), "violations": []})

    base = points[: min(baseline_count, len(points))]
    cl_xbar = sum(p["xbar"] for p in base) / len(base)
    cl_r = sum(p["r"] for p in base) / len(base)
    ucl_xbar = cl_xbar + a2 * cl_r
    lcl_xbar = cl_xbar - a2 * cl_r
    ucl_r = d4 * cl_r
    lcl_r = d3 * cl_r

    # 整体均值与标准差，计算 Cpk
    mean_all = sum(all_values) / len(all_values)
    variance = sum((v - mean_all) ** 2 for v in all_values) / max(1, len(all_values) - 1)
    sigma_overall = math.sqrt(variance) if variance > 0 else 1e-6
    cpk = min((usl - mean_all) / (3 * sigma_overall), (mean_all - lsl) / (3 * sigma_overall))

    # 确定性判异规则
    alerts: list[dict[str, Any]] = []

    # Rule 1: 单点超出 3σ（高于 UCL 或低于 LCL）
    for p in points:
        if p["xbar"] > ucl_xbar or p["xbar"] < lcl_xbar:
            msg = "RULE_1_BEYOND_3SIGMA"
            p["violations"].append(msg)
            alerts.append({"subgroup_id": p["subgroup_id"], "rule": msg, "xbar": p["xbar"]})

    # Rule 2: 连续 7 点落在中心线 CL 同一侧
    for idx in range(6, len(points)):
        window = points[idx - 6 : idx + 1]
        if all(w["xbar"] > cl_xbar for w in window) or all(w["xbar"] < cl_xbar for w in window):
            msg = "RULE_2_7_POINTS_ONE_SIDE"
            if msg not in points[idx]["violations"]:
                points[idx]["violations"].append(msg)
                alerts.append({"subgroup_id": points[idx]["subgroup_id"], "rule": msg, "xbar": points[idx]["xbar"]})

    # Rule 3: 连续 6 点持续递增或持续递减
    for idx in range(5, len(points)):
        window = [w["xbar"] for w in points[idx - 5 : idx + 1]]
        inc = all(window[i] < window[i + 1] for i in range(5))
        dec = all(window[i] > window[i + 1] for i in range(5))
        if inc or dec:
            msg = "RULE_3_6_POINTS_TREND"
            if msg not in points[idx]["violations"]:
                points[idx]["violations"].append(msg)
                alerts.append({"subgroup_id": points[idx]["subgroup_id"], "rule": msg, "xbar": points[idx]["xbar"]})

    in_control = len(alerts) == 0 and cpk >= 1.33
    return {
        "subgroup_size": n,
        "total_subgroups": len(points),
        "spec_limits": {"lsl": lsl, "target": target, "usl": usl},
        "control_limits": {
            "cl_xbar": round(cl_xbar, 4),
            "ucl_xbar": round(ucl_xbar, 4),
            "lcl_xbar": round(lcl_xbar, 4),
            "cl_r": round(cl_r, 4),
            "ucl_r": round(ucl_r, 4),
            "lcl_r": round(lcl_r, 4),
        },
        "stats": {
            "mean": round(mean_all, 4),
            "sigma": round(sigma_overall, 4),
            "cpk": round(cpk, 3),
        },
        "status": "IN_CONTROL" if in_control else "OUT_OF_CONTROL",
        "alert_count": len(alerts),
        "alerts": alerts,
        "points": points,
    }


def analyze_equipment_spc(
    eqp_id: str,
    param_name: str = "wire_pull_gf",
    db_path: Path | None = None,
) -> dict[str, Any]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT subgroup_id, measured_value, lsl, usl, target
            FROM spc_measurements
            WHERE eqp_id = ? AND param_name = ?
            ORDER BY subgroup_id ASC, sample_idx ASC
            """,
            (eqp_id.upper(), param_name),
        ).fetchall()
        if not rows:
            return {"eqp_id": eqp_id.upper(), "param_name": param_name, "error": "未找到该机台的量测数据"}

        grouped: dict[int, list[float]] = defaultdict(list)
        for r in rows:
            grouped[int(r["subgroup_id"])].append(float(r["measured_value"]))

        ordered = sorted(grouped.items(), key=lambda x: x[0])
        res = compute_spc_from_subgroups(
            subgroups=ordered,
            lsl=float(rows[0]["lsl"]),
            usl=float(rows[0]["usl"]),
            target=float(rows[0]["target"]),
        )
        res["eqp_id"] = eqp_id.upper()
        res["param_name"] = param_name
        return res
    finally:
        conn.close()
