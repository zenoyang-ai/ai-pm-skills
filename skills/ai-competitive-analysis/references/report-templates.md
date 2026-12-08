# Competitor Report Templates

Read this file only after mode selection. The main Skill keeps the decision and evidence rules; this file supplies the standardized delivery templates.

---

## 1. Competitor Canvas (`competitor-canvas`)

适合直接交付生命周期 F05 的核心产物，结构化覆盖九大模块：

```markdown
# 竞品分析画布 (Competitor Canvas)

## 1. 产品所处阶段 (Product Stage)
- 当前阶段：[探索期 / 验证期 / 成长期 / 重构期]
- 核心资源与限制：[技术栈 / 人力 / 时间窗口 / 预算]
- 状态与置信度：`[verified | pending_assumption]`

## 2. 当前最大问题 (Core Problem)
- 业务瓶颈与核心矛盾：[痛点描述]
- 失败代价与量化影响：[业务损失 / 转化损耗]
- 状态与置信度：`[verified | pending_assumption]`

## 3. 本次竞品分析目标 (Analysis Objective)
- 决策目标：[定位差异化 / 采购选型 / 做买判断 / 定价策略]
- 预期产出：[交付物形态与下一步动作]

## 4. 候选竞品清单及分类 (Candidate Classification)
- 直接竞品 (Direct)：[竞品 A, 竞品 B] —— 争夺相同用户、核心任务与预算
- 间接竞品 (Indirect)：[竞品 C] —— 覆盖部分需求或作为更大套件功能
- 潜在竞品 (Potential)：[竞品 D] —— 触发条件：`[future_threat_trigger]`，时间窗口：`[time_horizon]`
- 非竞品 (Non-competitor)：[竞品 E] —— 排除理由：`[exclusion_reason]`

## 5. 选品理由与决策逻辑 (Selection Logic)
- 准入漏斗：[基于 JTBD、目标用户、预算归属的筛选依据]
- 排除逻辑：[为何未纳入其他表面同类产品]

## 6. 对比维度与统一评分 (Dimensions & Standardized Scoring)
- 核心六维：功能、用户体验、商业模式、获客推广、团队背景、企业战略
- 企业扩展层：安全隐私、部署方式、数据权限、TCO、迁移成本、SLA
- 打分基准：统一日期 [YYYY-MM-DD]、统一地区 [Region]、统一套餐级别 [Tier]
- 雷达图 / 热力图：[满足 6 大门禁则绘制雷达图，否则降级为表格/热力图]

## 7. SWOT/TOWS 综合分析 (SWOT/TOWS Matrix)
- 优势 (Strengths) & 劣势 (Weaknesses)
- 机会 (Opportunities) & 威胁 (Threats)
- SO 策略（增长）：[利用优势抓住机会]
- ST 策略（防御）：[利用优势抵御威胁]
- WO 策略（扭转）：[借助机会弥补劣势]
- WT 策略（化解）：[降低劣势与威胁组合风险]

## 8. 数据来源与证据账本 (Evidence Ledger)
- 事实出处列表：[URL / 文档 / 实测记录 / 访谈日志]
- 时效性与版本：[记录时间、版本号、数据保质期]
- 证据分类：[vendor_claim | user_supplied | inferred | hands_on_observed]
- 未决假设与缺口：`[unknowns / assumptions]`

## 9. 建议、总结与下一步决策 (Recommendation & Next Steps)
- 核心差异化定位与护城河：[我们的独特价值主张]
- 决策结论：`[Buy / Build / Partner / Don't-do]`
- 下一步行动计划：[回流 F05 / 启动 POC / 调整需求池]
```

---

## 2. Lean Internal Report (`lean-internal`)

适合团队内部快速对齐，默认包含**一张对比表 + 一张雷达/热力图 + 一段决策结论**：

```markdown
# 竞品快速对齐简报 (Lean Internal)

## 一、核心能力与特征对比表
| 比较维度 | 我方现状/规划 | 竞品 A (直接) | 竞品 B (间接) | 竞品 C (潜在) | 证据来源与时效 |
|---|---|---|---|---|---|
| 核心功能覆盖 | ... | ... | ... | ... | 官方文档 ([as_of_date]) |
| 用户体验与上手 | ... | ... | ... | ... | 试用观察 ([as_of_date]) |
| 商业定价/成本 | ... | ... | ... | ... | 官网定价 ([as_of_date]) |
| 部署与权限 | ... | ... | ... | ... | 白皮书 ([as_of_date]) |

## 二、综合能力画像 (雷达图 / 热力图)
> gate_status: [pending | passed | downgraded] (门禁校验状态：需在六大门禁维度、量纲、套餐与日期完全归一后标记为 passed，否则保持 pending)
[雷达图或定性热力图展示]

## 三、核心发现与决策建议
- **关键突破点**：[竞品薄弱而用户高频痛点所在]
- **决策结论**：[明确的做/买/自研建议，附带前置假设与触发条件]
```

---

## 3. Two-Slide Deck (`two-slide`)

适合向管理层进行两页汇报：

```markdown
# 竞品分析决策汇报 (Two-Slide Deck)

## Slide 1: 竞品格局与差距分析 (Landscape & Gaps)
- **市场格局**：直接竞品 [A, B] 主导头部，间接竞品 [C] 平台捆绑，潜在威胁 [D] 正在逼近
- **选品逻辑**：按 [目标用户 + 核心任务 + 采购预算] 筛选，排除 [E]
- **核心差距**：功能重合度高，但在 [高价值例外场景 / 垂直工作流集成] 存在市场空白
- **证据支撑**：基于 [as_of_date] 统一版本实测与公开数据

## Slide 2: 差异化破局与落地策略 (Differentiation & Action)
- **定位切入**：锁定 [差异化场景]，主打 [核心价值主张]
- **SWOT 行动**：SO 快速切入垂直场景，WT 规避基础模型重复造轮子
- **决策结论**：推荐 [Build/Buy/Partner]，附带前置假设
- **下一步**：回流产品生命周期 F05 阶段，启动 [POC 验证]
```

---

## 4. Standard Competitor Report (`standard-report`)

1. Executive Summary (执行摘要与决策结论)
2. Scope, Users, Tasks, Date, Region, and Assumptions (范围、目标用户、JTBD 与归一化假设)
3. Competitor Selection & Classification (选品逻辑与直接/间接/潜在分类)
4. Candidate Evidence Cards (竞品证据卡片与功能走查)
5. Six-Dimension & Enterprise Comparison (六维度与企业采购扩展层对比矩阵)
6. Hands-on Results, if run (受控实测结果，若有)
7. Pricing, TCO, and Migration Analysis (定价模式、3 年 TCO 与迁移成本)
8. SWOT/TOWS & Opportunity Discovery (SWOT 矩阵与差异化机会)
9. Recommendation with Alternatives and Conditions (带有取舍与条件的落地建议)
10. Source Ledger, Freshness, and Unknowns (证据账本、时效性标注与未决缺口)

---

## 5. Decision Report (`decision-report`)

面向高层采购/外购/自研/停做决策：
- 当 `explicit_draft_confirmation=false` 时，直接输出完整选型决策报告；
- 当 `explicit_draft_confirmation=true` 时，在成稿前必须先停在人审确认，出具证据账本、未决假设与推荐草案；确认后再输出正式决策报告。
- 包含：决策约束、推荐方案与被否决替代方案、决策敏感证据、TCO 与商业合同假设、迁移与数据解约方案、风险责任人、后续验证计划与复核触发器。

---

## 6. Interview Answer (`interview-answer`)

遵循标准 9 段式结构口头表达（详见 `references/competitor-interview-fewshot.md`）。
