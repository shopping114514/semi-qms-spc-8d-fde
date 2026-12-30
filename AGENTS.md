# AGENTS.md — AI 协作交接指南（适用于 WorkBuddy / Antigravity 等编程助手）

> **致接手的 AI 助手（WorkBuddy 等）**：请先通读本文件与 `HANDOFF.md`、`GLOSSARY.md`，严格遵守以下业务背景、统计红线与分阶段验收标准。

## 1. 项目背景与求职目标
- **开发者背景**：2027 届地理信息科学（GIS）本科应届生，具备 SQL/Git 基础，目标岗位为 **半导体工业软件公司 FDE（前沿部署工程师，面向封测 / CIM 工业软件厂商）**。
- **项目核心价值**：
  1. 完整覆盖半导体 QMS 质量主线（SPC 控制图 + 良率分析 + 8D 报告）；
  2. 直接命中技术二面考题：**“给一份产线数据，看你从哪下手”**；
  3. 巧妙复用开发者的 **GIS 空间统计优势**——将晶圆（Wafer Map）二维坐标 `(x, y)` 的不良聚集/边缘效应分析做成项目亮点。

## 2. 不可妥协的工程红线（Hard Guardrails）
1. **数学统计与判异 100% 由确定性代码完成**：
   - 控制限（UCL/CL/LCL）、Cpk、Western Electric 判异规则、各机台良率统计、Wafer 边缘/簇状空间统计 **严禁交给大模型估算**，必须由 Python 精确计算。
2. **8D 报告关键数值零幻觉校验**：
   - 大模型生成的 8D 报告草稿（D1–D8）必须附带确定性数字核验器，校验报告中引用的良率、Cpk、异常机台号与统计事实一致；
   - 必须包含 **Human-in-the-Loop（人工签核）** 状态机（`DRAFT -> ENGINEER_REVIEWED -> APPROVED`），AI 绝不能直接将报告置为 `APPROVED`。
3. **零 Docker 依赖 + 离线 Mock 兜底**：
   - 存储使用 SQLite + CSV/JSON 文件，无需 Docker；
   - 所有大模型调用走 OpenAI 兼容 API，当 `USE_MOCK_LLM=true` 或未配置 `LLM_API_KEY` 时，必须能用确定性模板 Mock 跑通全链路与测试。
4. **代码清晰可讲解**：
   - 开发者需要面试深挖每一个统计公式与工程取舍，保持模块简洁、注释清晰、类型完整。

## 3. 技术栈约定
- Python 3.11+（本机已安装 Python 3.13 + `uv`）
- 后端：`FastAPI` + `Pydantic v2` + `SQLite`（纯 Python 标准库 + `numpy` / `pandas` 可选，保持轻量易装）
- 前端：单文件静态 Web 看板（HTML + Canvas/SVG 渲染 SPC 控制图与 Wafer Map 散点/热力图，由 FastAPI 挂载 `/`）
- 测试：`pytest`

## 4. 接手开发流程
1. 打开 `HANDOFF.md`，找到第一个未勾选 `[ ]` 的 Milestone。
2. 按规格实现代码与单测，运行 `uv run pytest` 全部通过后，在 `HANDOFF.md` 中勾选 `[x]`。
