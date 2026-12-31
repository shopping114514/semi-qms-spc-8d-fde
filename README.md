# Semi-QMS-SPC-8D-FDE（Antigravity Edition）

> **实现版本**：`Antigravity Edition (v1.0.0-antigravity)`  
> **半导体 QMS 产线 SPC 工艺漂移监控、晶圆良率分析与 AI 辅助 8D 报告助手**  
> 面向半导体工业软件 FDE（前沿部署工程师）质量主线（QMS）交付与产线数据分析场景构建的生产级原型。

## 为什么做这个项目？
在半导体封测与晶圆制造厂，**质量（QMS）是产线的命门**，一线工程师日常面临三大挑战：
1. **工艺漂移难早发现**：海量产线量测数据（如焊线拉力、金球剪力、封装厚度）中存在缺失值、异常尖峰与缓慢漂移，需要实时用 **SPC 控制图与判异规则** 提前预警。
2. **良率骤降难定位**：一批芯片良率突降时，需要快速按机台、腔室、班次切片钻取，并结合 **晶圆空间良率图（Wafer Map）** 判断是边缘效应、簇状聚集还是随机失效。
3. **8D 客诉报告耗时且易错**：每次不良事件需人工汇总量测统计、追溯记录并起草 8D 报告，容易遗漏数据或口径不一致。

## 系统架构

```mermaid
flowchart LR
    A["产线原始脏数据 CSV / SQL<br/>(量测参数 + 晶圆坐标良率)"] --> B["数据清洗与质量校验<br/>(确定性规则)"]
    B --> C["SPC 判异引擎<br/>(Xbar-R + Nelson/WE 规则 + Cpk)"]
    B --> D["多维良率钻取 & Wafer Map<br/>空间聚集分析"]
    C --> E["AI 辅助 8D 报告草稿生成<br/>(严格绑定量化统计证据)"]
    D --> E
    E --> F["质量工程师人工签核 (HITL)<br/>(根因定责与放行不交AI)"]
    F --> G["Web 质量分析看板 & Eval 评测"]
```

## 核心特性
- **确定性 SPC 判异引擎**：实现标准 **Xbar-R 控制图**、**Cpk 过程能力指数**计算，以及经典 **Western Electric / Nelson 判异规则**（单点超 $3\sigma$、连续 7 点在中心线同侧、连续 6 点递增/递减）。
- **多维良率根因钻取 + 晶圆空间分布（Wafer Map）**：自动按机台/腔室/班次定位良率短板，并引入空间邻域聚集指数（如边缘失效率 vs 中心失效率、局部聚类检测）识别工艺缺陷模式。
- **人机边界清晰的 AI 8D 报告助手**：大模型基于确定性统计结果自动起草 **D1–D8 报告草稿**，所有数字严格绑定源数据；根因定责、临时围堵放行与最终签核强制由人工确认（HITL）。
- **自动化 Eval 校验**：验证 SPC 判异准确率 100%、根因机台 Top-1/Top-3 命中率以及 8D 报告关键数值零幻觉率。

## 运行效果预览与 UI 优化前后对比

> **v2.1 升级说明（基于 17 库四步法 UI 设计工作流）**：
> 1. **审美定调（`ui-ux-pro-max` + `taste-skill`）**：升级为深曜黑半导体洁净室精密仪表台（`#09090B` / `#111113` / `#27272A`），主操作键改用高对比纯白 `#FAFAFA`，消除传统亮蓝按钮与冗余编号标签。
> 2. **去嵌套与高信噪比（`impeccable` + `Lucide`）**：移除 4 个 KPI 卡片的彩色顶部粗条与嵌套框，重构为一体化 4 栏精密指标带（1px 竖线分隔 + `tabular-nums` 等宽对齐），全站接入统一 `1.65px` Lucide 线性图标。
> 3. **微交互与真机验收（`emil-design-eng` + `Sonner` + `Playwright`）**：按 `cubic-bezier(0.23, 1, 0.32, 1)` 规范打磨交互反馈并新增右下角 Sonner 轻提示；经 Playwright 真实浏览器验证桌面端/移动端零横向溢出、SPC 判异曲线与告警表清晰可读。

| 优化前（v1.0 基础原型） | 优化后（v2.1 半导体精密仪表台） |
| :---: | :---: |
| ![Before v1.0](docs/screenshots/demo_v1_before.png) | ![After v2.1](docs/screenshots/demo.png) |

## 快速开始

```bash
# 1. 复制环境变量配置（支持任意 OpenAI 兼容 API，默认支持离线 Mock 跑通）
cp .env.example .env

# 2. 使用 uv 安装依赖
uv sync

# 3. 生成模拟产线量测脏数据与晶圆良率数据
uv run python scripts/generate_fab_data.py

# 4. 启动 FastAPI 服务与 Web 质量看板
uv run uvicorn app.main:app --reload --port 8002
```

## 协作与交接文档（给 WorkBuddy / 协作者）
- [AGENTS.md](./AGENTS.md)：AI 编程助手交接规范、不可妥协的架构红线与代码约定
- [HANDOFF.md](./HANDOFF.md)：完整需求拆解、数据格式、SPC/Wafer 算法规格、API 契约与分阶段任务清单
- [GLOSSARY.md](./GLOSSARY.md)：半导体 QMS / SPC / 8D 领域核心术语表
