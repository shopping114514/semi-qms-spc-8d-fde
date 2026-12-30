# HANDOFF.md — 详细需求规格与分阶段开发清单

本文档作为 **项目 B（Semi-QMS-SPC-8D-FDE）** 的权威交接蓝图，供 WorkBuddy 或其他协作者无缝接手开发。

---

## 一、目标目录结构

```text
semi-qms-spc-8d-fde/
├── README.md
├── AGENTS.md
├── HANDOFF.md
├── GLOSSARY.md
├── pyproject.toml
├── .env.example
├── .gitignore
├── app/
│   ├── main.py                 # FastAPI 入口 & 挂载静态质量看板
│   ├── config.py               # 读取 .env（LLM 配置 + USE_MOCK_LLM）
│   ├── db.py                   # SQLite 初始化（量测数据 / 晶圆数据 / 8D 报告表）
│   ├── qms/
│   │   ├── cleaner.py          # 产线脏数据清洗（缺失值、超限脏值、重复时间戳）
│   │   ├── spc.py              # Xbar-R 控制图、Cpk、Western Electric 判异规则
│   │   ├── yield_analysis.py   # 多维良率切片钻取（机台/腔室/班次）
│   │   └── wafer_spatial.py    # Wafer Map 二维空间分析（边缘效应 & 邻域簇状聚集检测）
│   ├── ai/
│   │   ├── llm_client.py       # OpenAI 兼容客户端 + 离线 Mock 兜底
│   │   ├── report_8d.py        # AI 生成 D1-D8 草稿 + 关键数值零幻觉校验 + HITL 签核
│   │   └── evaluator.py        # 自动化 Eval 脚本（判异准确率 / 根因命中率 / 零幻觉率）
│   └── static/
│       └── index.html          # 质量看板（SPC 折线图 / 机台良率对比 / Wafer Map 可视化 / 8D 审签）
├── scripts/
│   └── generate_fab_data.py    # 生成带真实漂移与空间聚集缺陷的产线仿真数据
└── tests/
    ├── test_spc.py
    ├── test_wafer_spatial.py
    └── test_report_8d.py
```

---

## 二、核心算法与业务规格

### 1. 产线仿真数据（`scripts/generate_fab_data.py`）
- **量测表 `spc_measurements.csv`**（模拟焊线拉力 `wire_pull_gf`，规格限 `LSL=6.0`, `USL=12.0`, 目标 `9.0`）：
  - 3 台机台：`WB-01`（正常稳定）、`WB-02`（第 18 组起出现**缓慢向上漂移**，触发连续 7 点在中心线上方 & 超 $3\sigma$）、`WB-03`（埋入少量脏数据：空值、负数、重复记录）。
- **晶圆良率表 `wafer_dies.csv`**（字段：`wafer_id, lot_id, eqp_id, chamber_id, shift, x, y, bin_code, is_pass`）：
  - 模拟 20×20 晶圆坐标网格：
    - `WAFER-001`（`WB-01`）：随机分布正常高良率（~96%）；
    - `WAFER-002`（`WB-02`）：明显**边缘环形失效（Edge Ring Defect）**，良率骤降至 ~78%；
    - `WAFER-003`（`WB-02`, `Chamber-B`）：局部**簇状聚集失效（Cluster Defect）**，集中在坐标 `(12..16, 10..14)`。

### 2. SPC 判异规则（`app/qms/spc.py`）
- 计算样本组均值 $\bar{X}$、极差 $R$、控制限（$UCL_{\bar{X}}, CL_{\bar{X}}, LCL_{\bar{X}}$）以及 $C_{pk} = \min\left(\frac{USL - \mu}{3\sigma}, \frac{\mu - LSL}{3\sigma}\right)$。
- 实现 3 条最经典确定性判异规则：
  - **Rule 1**：单点超出 $3\sigma$（高于 UCL 或低于 LCL）；
  - **Rule 2**：连续 7 点落在中心线（CL）同一侧；
  - **Rule 3**：连续 6 点持续上升或持续下降（明显工艺漂移）。

### 3. Wafer Map 空间分析（`app/qms/wafer_spatial.py`）
- **边缘效应指标**：计算距圆心半径 $r > 0.8R$ 的边缘区域不良率 vs 中心区域不良率，比值超过阈值（如 $\ge 2.5$）判定为 `EDGE_RING`。
- **局部簇状聚集指标**：计算不良芯片的 8-邻域不良邻居平均占比（空间自相关直觉），显著高于全局不良率时判定为 `CLUSTER` 并输出聚集中心坐标范围。

### 4. 核心 REST API 契约
- `POST /api/qms/spc/analyze`：按机台/参数运行 SPC 分析，返回控制限、Cpk、每个点的数值及触发的判异规则列表。
- `GET /api/qms/yield/drilldown`：返回按机台、腔室、班次汇总的良率排名与异常定位结论。
- `GET /api/qms/wafer/{wafer_id}`：返回该晶圆的 `(x, y, is_pass)` 坐标点阵与空间缺陷模式判定（`RANDOM` / `EDGE_RING` / `CLUSTER`）。
- `POST /api/qms/8d/draft`：输入异常事件参数（如 `eqp_id=WB-02`, `wafer_id=WAFER-002`），汇总 SPC + 良率 + 空间分析证据，调用 LLM（或 Mock）生成结构化 D1–D8 草稿，并附带数值核验结果（`hallucination_check: passed/failed`），状态初始为 `DRAFT`。
- `POST /api/qms/8d/{report_id}/approve`：人工审签接口（需传入审核人姓名与最终确认根因），将状态流转为 `APPROVED`。

---

## 三、分阶段开发任务清单（Antigravity 已全部实现并验证，WorkBuddy 可基于此对比/扩展）

> **版本状态**：`antigravity-v1.0` 已完成 Milestone 1–5，`uv run pytest` 4/4 全部通过（Eval 全绿）。

### Milestone 1：仿真脏数据生成与清洗管道
- [x] 完成 `app/config.py`、`app/db.py` 与 `scripts/generate_fab_data.py`
- [x] 实现 `app/qms/cleaner.py`：清洗缺失值、非法负值与重复记录，输出清洗质量报告（拦截条数与原因）
- [x] **验收标准**：运行 `uv run python scripts/generate_fab_data.py` 成功生成量测与晶圆仿真数据并导入 SQLite

### Milestone 2：SPC 判异引擎与多维良率钻取
- [x] 实现 `app/qms/spc.py`（Xbar-R、Cpk、Rule 1/2/3）与 `app/qms/yield_analysis.py`
- [x] 编写 `tests/test_spc.py`（验证 `WB-01` 正常、`WB-02` 准确触发漂移告警、`Cpk` 计算精确）
- [x] **验收标准**：`uv run pytest tests/test_spc.py` 全部通过

### Milestone 3：Wafer Map 二维空间缺陷模式识别（GIS 差异化亮点）
- [x] 实现 `app/qms/wafer_spatial.py`（区分 `RANDOM`、`EDGE_RING`、`CLUSTER`）
- [x] 编写 `tests/test_wafer_spatial.py`（验证 3 张仿真晶圆 100% 分类准确）
- [x] **验收标准**：`uv run pytest tests/test_wafer_spatial.py` 全部通过

### Milestone 4：AI 辅助 8D 报告生成、零幻觉校验与 Eval
- [x] 实现 `app/ai/llm_client.py`、`app/ai/report_8d.py`（含数值核验器 + HITL 状态机）
- [x] 实现 `app/ai/evaluator.py`：输出评测摘要（SPC 判异准确率、根因机台命中率、8D 关键数值零幻觉率）
- [x] 编写 `tests/test_report_8d.py`（验证未经人工审签不可自动 `APPROVED`）
- [x] **验收标准**：`uv run pytest` 全套通过

### Milestone 5：FastAPI 接口与 Web 质量分析看板
- [x] 完成 `app/main.py` 全部 API
- [x] 完成 `app/static/index.html`：支持查看 SPC 控制图（标红超限/漂移点）、机台良率对比条形图、Wafer Map 二维坐标点阵图、一键生成 8D 草稿并人工签核
- [x] **验收标准**：浏览器打开 `http://127.0.0.1:8002` 可完整演示全流程
