"""
Wafer Map 二维空间良率分布与缺陷模式识别引擎（复用 GIS 空间邻域统计思想）：
- 自动区分三种典型晶圆失效模式：
  1. EDGE_RING（边缘环形失效：边缘区域不良率显著高于中心区域）
  2. CLUSTER（局部簇状聚集失效：失效芯片 8-邻域不良率显著高于全局不良率，呈现强空间自相关）
  3. RANDOM（随机分布正常失效）
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any
from app.db import get_connection


def analyze_wafer_spatial(wafer_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT wafer_id, lot_id, eqp_id, chamber_id, shift, x, y, bin_code, is_pass
            FROM wafer_dies
            WHERE wafer_id = ?
            ORDER BY y ASC, x ASC
            """,
            (wafer_id.upper(),),
        ).fetchall()
        if not rows:
            return None

        dies = [dict(r) for r in rows]
        total = len(dies)
        fail_dies = [d for d in dies if int(d["is_pass"]) == 0]
        fail_rate = len(fail_dies) / total if total else 0.0
        yield_pct = round((1.0 - fail_rate) * 100.0, 2)

        # 计算晶圆几何中心与最大半径
        xs = [d["x"] for d in dies]
        ys = [d["y"] for d in dies]
        cx = (min(xs) + max(xs)) / 2.0
        cy = (min(ys) + max(ys)) / 2.0
        max_r = max(math.hypot(d["x"] - cx, d["y"] - cy) for d in dies) or 1.0

        # 1. 边缘效应检测（r > 0.78 * max_r 为边缘环带）
        edge_dies = [d for d in dies if math.hypot(d["x"] - cx, d["y"] - cy) > 0.78 * max_r]
        center_dies = [d for d in dies if math.hypot(d["x"] - cx, d["y"] - cy) <= 0.78 * max_r]
        edge_fail_rate = (
            sum(1 for d in edge_dies if int(d["is_pass"]) == 0) / len(edge_dies) if edge_dies else 0.0
        )
        center_fail_rate = (
            sum(1 for d in center_dies if int(d["is_pass"]) == 0) / len(center_dies) if center_dies else 0.0
        )
        edge_to_center_ratio = round(edge_fail_rate / max(center_fail_rate, 0.005), 2)

        # 2. 8-邻域空间聚集检测（类 Moran's I 局部邻域不良占比）
        coord_map = {(d["x"], d["y"]): int(d["is_pass"]) for d in dies}
        neighbor_fail_ratios: list[float] = []
        clustered_fail_coords: list[tuple[int, int]] = []

        for d in fail_dies:
            x, y = d["x"], d["y"]
            neighbors = [
                coord_map[(x + dx, y + dy)]
                for dx in (-1, 0, 1)
                for dy in (-1, 0, 1)
                if not (dx == 0 and dy == 0) and (x + dx, y + dy) in coord_map
            ]
            if neighbors:
                nf_ratio = sum(1 for v in neighbors if v == 0) / len(neighbors)
                neighbor_fail_ratios.append(nf_ratio)
                if nf_ratio >= 0.45:
                    clustered_fail_coords.append((x, y))

        avg_neighbor_fail_ratio = (
            round(sum(neighbor_fail_ratios) / len(neighbor_fail_ratios), 3) if neighbor_fail_ratios else 0.0
        )
        cluster_enrichment = round(avg_neighbor_fail_ratio / max(fail_rate, 0.01), 2)

        # 确定性模式分类规则
        pattern = "RANDOM"
        pattern_reason = "不良芯片呈随机分散分布，无显著空间聚集或边缘效应"
        cluster_bbox = None

        if edge_fail_rate >= 0.25 and edge_to_center_ratio >= 3.0:
            pattern = "EDGE_RING"
            pattern_reason = (
                f"检测到显著边缘环形失效：边缘不良率 {edge_fail_rate*100:.1f}%，"
                f"为中心区 ({center_fail_rate*100:.1f}%) 的 {edge_to_center_ratio} 倍，疑似晶圆边缘刻蚀/温场/吸附不均"
            )
        elif len(clustered_fail_coords) >= 6 and avg_neighbor_fail_ratio >= 0.45 and cluster_enrichment >= 2.2:
            pattern = "CLUSTER"
            cxs = [c[0] for c in clustered_fail_coords]
            cys = [c[1] for c in clustered_fail_coords]
            cluster_bbox = {"x_min": min(cxs), "x_max": max(cxs), "y_min": min(cys), "y_max": max(cys)}
            pattern_reason = (
                f"检测到显著局部簇状聚集失效：聚集核心区 X∈[{min(cxs)},{max(cxs)}], Y∈[{min(cys)},{max(cys)}]，"
                f"不良芯片 8-邻域平均失效率达 {avg_neighbor_fail_ratio*100:.1f}%（全局的 {cluster_enrichment} 倍），疑似局部污染/喷嘴或腔室热点"
            )

        meta = dies[0]
        return {
            "wafer_id": meta["wafer_id"],
            "lot_id": meta["lot_id"],
            "eqp_id": meta["eqp_id"],
            "chamber_id": meta["chamber_id"],
            "shift": meta["shift"],
            "total_dies": total,
            "fail_dies": len(fail_dies),
            "yield_pct": yield_pct,
            "spatial_metrics": {
                "edge_fail_rate_pct": round(edge_fail_rate * 100.0, 2),
                "center_fail_rate_pct": round(center_fail_rate * 100.0, 2),
                "edge_to_center_ratio": edge_to_center_ratio,
                "avg_neighbor_fail_ratio": avg_neighbor_fail_ratio,
                "cluster_enrichment": cluster_enrichment,
                "cluster_bbox": cluster_bbox,
            },
            "defect_pattern": pattern,
            "pattern_reason": pattern_reason,
            "dies": [{"x": d["x"], "y": d["y"], "is_pass": d["is_pass"], "bin_code": d["bin_code"]} for d in dies],
        }
    finally:
        conn.close()
