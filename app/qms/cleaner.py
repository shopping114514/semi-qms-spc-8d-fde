"""产线量测脏数据清洗管道（确定性规则，输出清洗质量报告）。"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any


def clean_spc_csv(csv_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    清洗原始产线量测 CSV：
    - 拦截缺失值/无法解析的数值
    - 拦截物理非法值（如拉力 <= 0 或 > 100gf 的极端传感脏值）
    - 拦截重复 (eqp_id, param_name, subgroup_id, sample_idx, timestamp) 记录
    """
    clean_rows: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, int, int, str]] = set()
    rejected: dict[str, int] = {
        "missing_or_nan": 0,
        "out_of_physical_range": 0,
        "duplicate_record": 0,
    }

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            eqp_id = (raw.get("eqp_id") or "").strip().upper()
            param_name = (raw.get("param_name") or "").strip()
            ts = (raw.get("timestamp") or "").strip()

            try:
                subgroup_id = int((raw.get("subgroup_id") or "").strip())
                sample_idx = int((raw.get("sample_idx") or "").strip())
                val = float((raw.get("measured_value") or "").strip())
                lsl = float((raw.get("lsl") or "6.0").strip())
                usl = float((raw.get("usl") or "12.0").strip())
                target = float((raw.get("target") or "9.0").strip())
            except ValueError:
                rejected["missing_or_nan"] += 1
                continue

            if not eqp_id or not param_name:
                rejected["missing_or_nan"] += 1
                continue

            if val <= 0.0 or val > 100.0:
                rejected["out_of_physical_range"] += 1
                continue

            dedup_key = (eqp_id, param_name, subgroup_id, sample_idx, ts)
            if dedup_key in seen_keys:
                rejected["duplicate_record"] += 1
                continue
            seen_keys.add(dedup_key)

            clean_rows.append(
                {
                    "eqp_id": eqp_id,
                    "param_name": param_name,
                    "subgroup_id": subgroup_id,
                    "sample_idx": sample_idx,
                    "measured_value": round(val, 4),
                    "lsl": lsl,
                    "usl": usl,
                    "target": target,
                    "timestamp": ts,
                }
            )

    report = {
        "total_clean": len(clean_rows),
        "total_rejected": sum(rejected.values()),
        "rejected_breakdown": rejected,
    }
    return clean_rows, report
