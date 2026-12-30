"""多维良率切片钻取引擎：按机台、腔室、班次精确统计良率并自动锁定短板元凶。"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from app.db import get_connection


def yield_drilldown(db_path: Path | None = None) -> dict[str, Any]:
    conn = get_connection(db_path)
    try:
        def _query_group(col: str) -> list[dict[str, Any]]:
            rows = conn.execute(
                f"""
                SELECT {col} AS group_key,
                       COUNT(*) AS total_dies,
                       SUM(is_pass) AS pass_dies,
                       ROUND(100.0 * SUM(is_pass) / COUNT(*), 2) AS yield_pct
                FROM wafer_dies
                GROUP BY {col}
                ORDER BY yield_pct ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

        by_eqp = _query_group("eqp_id")
        by_chamber = _query_group("chamber_id")
        by_shift = _query_group("shift")
        by_wafer = conn.execute(
            """
            SELECT wafer_id, lot_id, eqp_id, chamber_id, shift,
                   COUNT(*) AS total_dies,
                   SUM(is_pass) AS pass_dies,
                   ROUND(100.0 * SUM(is_pass) / COUNT(*), 2) AS yield_pct
            FROM wafer_dies
            GROUP BY wafer_id
            ORDER BY yield_pct ASC
            """
        ).fetchall()
        wafers = [dict(r) for r in by_wafer]

        worst_eqp = by_eqp[0] if by_eqp else None
        worst_chamber = by_chamber[0] if by_chamber else None

        return {
            "by_equipment": by_eqp,
            "by_chamber": by_chamber,
            "by_shift": by_shift,
            "by_wafer": wafers,
            "suspect_summary": {
                "lowest_yield_equipment": worst_eqp,
                "lowest_yield_chamber": worst_chamber,
            },
        }
    finally:
        conn.close()
