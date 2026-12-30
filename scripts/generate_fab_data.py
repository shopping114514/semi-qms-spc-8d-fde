"""
生成仿真半导体封测产线脏数据与晶圆良率数据，并通过确定性清洗管道导入 SQLite：
- WB-01: 正常稳定产线（Cpk >= 1.5, 无判异告警）
- WB-02: 第 16 组起出现缓慢向上工艺漂移，触发连续 7 点同侧、连续 6 点递增与超 3σ
- WB-03: 埋入空值、负值、重复记录等典型产线脏数据，验证 cleaner 拦截能力
- WAFER-001 (WB-01): 随机高良率 (~96%)
- WAFER-002 (WB-02): 边缘环形失效 (EDGE_RING)
- WAFER-003 (WB-02, CH-B): 局部簇状聚集失效 (CLUSTER)
"""

from __future__ import annotations

import csv
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import get_connection, init_db
from app.qms.cleaner import clean_spc_csv


def generate_and_seed(db_path: Path | None = None, data_dir: Path | None = None) -> dict:
    rng = random.Random(20261230)
    out_dir = data_dir or (ROOT / "data")
    out_dir.mkdir(parents=True, exist_ok=True)
    spc_csv = out_dir / "spc_measurements_raw.csv"

    # 1. 生成含脏数据的原始量测 CSV
    rows: list[list] = []
    header = ["eqp_id", "param_name", "subgroup_id", "sample_idx", "measured_value", "lsl", "usl", "target", "timestamp"]

    for eqp_id in ["WB-01", "WB-02", "WB-03"]:
        for sg in range(1, 26):
            ts = f"2026-12-30 {8 + sg // 4:02d}:{(sg % 4) * 15:02d}:00"
            for sample_idx in range(1, 6):
                if eqp_id == "WB-01":
                    val = round(9.0 + rng.gauss(0.0, 0.22), 3)
                elif eqp_id == "WB-02":
                    # 前 15 组稳态，第 16 组开始明显向上漂移
                    drift = 0.0 if sg < 16 else (sg - 15) * 0.16
                    val = round(9.0 + drift + rng.gauss(0.0, 0.18), 3)
                else:
                    val = round(9.05 + rng.gauss(0.0, 0.25), 3)
                rows.append([eqp_id, "wire_pull_gf", sg, sample_idx, val, 6.0, 12.0, 9.0, ts])

    # 在 WB-03 故意注入 3 类脏数据：空值、非法负值、重复行
    rows.append(["WB-03", "wire_pull_gf", 26, 1, "", 6.0, 12.0, 9.0, "2026-12-30 15:00:00"])
    rows.append(["WB-03", "wire_pull_gf", 26, 2, -5.2, 6.0, 12.0, 9.0, "2026-12-30 15:00:00"])
    rows.append(rows[0])  # 完全重复记录

    with spc_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)

    # 2. 通过确定性清洗管道清洗并写入 SQLite
    clean_rows, clean_report = clean_spc_csv(spc_csv)
    target = init_db(db_path)
    conn = get_connection(target)
    try:
        conn.execute("DELETE FROM spc_measurements")
        conn.execute("DELETE FROM wafer_dies")
        conn.execute("DELETE FROM reports_8d")

        conn.executemany(
            """
            INSERT INTO spc_measurements
                (eqp_id, param_name, subgroup_id, sample_idx, measured_value, lsl, usl, target, timestamp)
            VALUES (:eqp_id, :param_name, :subgroup_id, :sample_idx, :measured_value, :lsl, :usl, :target, :timestamp)
            """,
            clean_rows,
        )

        # 3. 生成 3 张 20x20 圆形晶圆良率数据（带二维坐标 x, y）
        wafer_specs = [
            ("WAFER-001", "LOT-2026-A01", "WB-01", "CH-A", "DAY", "RANDOM"),
            ("WAFER-002", "LOT-2026-A02", "WB-02", "CH-A", "NIGHT", "EDGE_RING"),
            ("WAFER-003", "LOT-2026-A03", "WB-02", "CH-B", "NIGHT", "CLUSTER"),
        ]
        wafer_rows = []
        cx, cy, radius = 9.5, 9.5, 9.8
        for wafer_id, lot_id, eqp_id, chamber_id, shift, mode in wafer_specs:
            for y in range(20):
                for x in range(20):
                    dist = math.hypot(x - cx, y - cy)
                    if dist > radius:
                        continue  # 圆形晶圆外区域
                    is_pass = 1
                    bin_code = 1
                    if mode == "RANDOM":
                        if rng.random() < 0.035:
                            is_pass, bin_code = 0, 5
                    elif mode == "EDGE_RING":
                        if dist > 0.80 * radius and rng.random() < 0.65:
                            is_pass, bin_code = 0, 8
                        elif rng.random() < 0.02:
                            is_pass, bin_code = 0, 5
                    elif mode == "CLUSTER":
                        if 11 <= x <= 15 and 9 <= y <= 13 and rng.random() < 0.85:
                            is_pass, bin_code = 0, 9
                        elif rng.random() < 0.02:
                            is_pass, bin_code = 0, 5
                    wafer_rows.append((wafer_id, lot_id, eqp_id, chamber_id, shift, x, y, bin_code, is_pass))

        conn.executemany(
            """
            INSERT INTO wafer_dies (wafer_id, lot_id, eqp_id, chamber_id, shift, x, y, bin_code, is_pass)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            wafer_rows,
        )
        conn.commit()
        print(f"[Antigravity] Generated QMS DB at {target} | Clean report: {clean_report}")
        return clean_report
    finally:
        conn.close()


if __name__ == "__main__":
    generate_and_seed()
