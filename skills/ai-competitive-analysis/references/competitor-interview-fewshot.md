# 竞品分析面试回答范式 (Interview Few-shot Claim Ledger)

> [!NOTE]
> **结构示范声明**：本案例仅用于展示在面试、述职或答辩场景中，如何清晰、有逻辑、有证据地阐述一次 AI 竞品分析全流程。
> **防虚构红线**：严禁诱导用户虚构项目经历。若用户在实际项目中缺少真实运行数据，对应字段必须标记为 `[待验证]`、`[团队估算]`、`[课程结构示例]` 或 `[复盘建议]`，绝不能把本示范中的占位符包装成用户的真实历史成果。

---

## 一、标准 9 段式面试回答结构 (9-Segment Architecture)

```text
[背景与目的] → [选品理由与逻辑] → [直接/间接/潜在分类] → [六维度深度对比] → [数据来源与时效]
    → [使用的辅助分析框架] → [核心关键发现] → [差异化突破机会] → [最终产出物与落地决策]
```

---

## 二、示范回答断言账本 (Claim Ledger & Structure Demonstration)

### 1. 背景与目的

- `claim_id: C01_BACKGROUND_OBJECTIVE`
- `content_class: course_structure_example`
- `evidence_status: [课程结构示例]`
- `source_refs: [source_ref]`
- `allowed_as_structure_only: true`
- **示范表达骨架**：“在启动 `[业务或项目名称]` 时，团队面临核心决策：`[是自研核心 Agent 与工作流编排，还是采购成熟 SaaS，或是在开源底座上做定制开发]`。本次竞品分析的目的是明确市场主流产品的 `[能力边界]`、`[真实成本]` 与 `[迁移难度]`，为后续的产品定位和做买选型决策提供证据支持（`evidence_status: [课程结构示例]`, `source_refs: [source_ref]`）。”

---

### 2. 选品理由与逻辑

- `claim_id: C02_SELECTION_LOGIC`
- `content_class: course_structure_example`
- `evidence_status: [课程结构示例]`
- `source_refs: [source_ref]`
- `allowed_as_structure_only: true`
- **示范表达骨架**：“根据 `[目标客群]`、`[核心 JTBD 场景]` 和 `[部门预算归属]` 建立结构化筛选漏斗（`evidence_status: [课程结构示例]`）：
  - 选取 `[产品 A]`：独立垂直 SaaS 标杆，考察核心工作流专业深度与交互体验（`evidence_status: [课程结构示例]`, `source_refs: [source_ref]`）；
  - 选取 `[产品 B]`：平台套件内置功能代表，考察生态协同粘性与打包采购成本（`evidence_status: [课程结构示例]`, `source_refs: [source_ref]`）；
  - 选取 `[产品 C]`：轻量级端侧工具代表，考察极简交互与本地隐私支持（`evidence_status: [课程结构示例]`, `source_refs: [source_ref]`）；
  - 排除 `[通用单点工具]`：`exclusion_reason: [缺乏上下文关联与多角色协同能力]`（`evidence_status: [课程结构示例]`）。”

---

### 3. 竞品分类（直接 / 间接 / 潜在）

- `claim_id: C03_CANDIDATE_CLASSIFICATION`
- `content_class: course_structure_example`
- `evidence_status: [课程结构示例]`
- `source_refs: [source_ref]`
- `allowed_as_structure_only: true`
- **示范表达骨架**：“将候选对象严格分类并明确替代路径（`evidence_status: [课程结构示例]`）：
  - **直接竞品**：`[产品 A]`（争夺相同场景与席位预算，构成直接替代关系，`source_refs: [source_ref]`, `evidence_status: [课程结构示例]`）；
  - **间接竞品**：`[产品 B]`（属于平台大套件内置子功能，用户可能无需独立采购但定制受限，`source_refs: [source_ref]`, `evidence_status: [课程结构示例]`）；
  - **潜在竞品**：`[产品 D]`（当前作为通用底座，`future_threat_trigger: [一旦开放垂直场景 API 并预置标准工作流模板]`, `time_horizon: [待定时间窗口]`, `evidence_status: [待验证]`）。”

---

### 4. 六维度深度对比

- `claim_id: C04_SIX_DIMENSIONS_COMPARISON`
- `content_class: course_structure_example`
- `evidence_status: [课程结构示例]`
- `source_refs: [source_ref]`
- `allowed_as_structure_only: true`
- **示范表达骨架**：“围绕核心六维度展开证据对比（`evidence_status: [课程结构示例]`）：
  1. **功能**：`[产品 A]` 覆盖核心任务链条（`source_refs: [source_ref]`, `evidence_status: [课程结构示例]`）；`[产品 B]` 协同分发流畅但在复杂异常处理上较弱（`evidence_status: [待验证]`）；`[产品 C]` 主打精简提炼（`evidence_status: [待验证]`）；
  2. **用户体验**：`[产品 C]` 采用低延迟即时交互，上手门槛低（`evidence_status: [待验证]`）；套件型工具配置权限较为繁琐（`evidence_status: [待验证]`）；
  3. **商业模式**：`[产品 A]` 按席位订阅（`[pricing_tier]`, `source_refs: [source_ref]`）；`[产品 B]` 绑定企业整体授权（`evidence_status: [待验证]`）；自建方案需测算 Token 消耗与运维 TCO（`evidence_status: [团队估算]`）；
  4. **获客与推广**：垂直工具多主打 PLG 自传播与社区推广（`evidence_status: [待验证]`）；套件工具依赖大客户直销与平台捆绑（`evidence_status: [待验证]`）；
  5. **团队背景**：考察各厂商在垂类算法积累、企业级资质与持续交付能力（`evidence_status: [待验证]`）；
  6. **企业战略**：平台型厂商将该功能作为生态护城河，垂直厂商则转向深度系统联动与私有化交付（`evidence_status: [待验证]`）。”

---

### 5. 数据来源与时效性

- `claim_id: C05_DATA_SOURCES_FRESHNESS`
- `content_class: course_structure_example`
- `evidence_status: [课程结构示例]`
- `source_refs: [source_ref]`
- `allowed_as_structure_only: true`
- **示范表达骨架**：“所有对比数据均保留证据账本（`evidence_status: [课程结构示例]`）：
  - 公开功能与定价参数来源于官方最新公开发布与定价页（`as_of_date: [as_of_date]`, `source_refs: [source_ref]`）；
  - 效果对比来源于受控测试集上的可复现观察（`runtime_status: [runtime_status]`, `evidence_status: [课程结构示例]`）；
  - 严格区分 `vendor_claim`、`user_supplied`、`inferred` 与 `hands_on_observed`，拒绝不可复现的营销宣称（`evidence_status: [课程结构示例]`）。”

---

### 6. 使用的辅助分析框架

- `claim_id: C06_AUXILIARY_FRAMEWORKS`
- `content_class: course_structure_example`
- `evidence_status: [课程结构示例]`
- `source_refs: [source_ref]`
- `allowed_as_structure_only: true`
- **示范表达骨架**：“在行业竞争层面使用波特五力评估平台型巨头的进入壁垒；在自身定位层面使用 SWOT/TOWS 推导落地策略（`evidence_status: [课程结构示例]`）：
  - **SO 策略**：利用团队熟悉垂直业务流程的优势，主打与业务系统的深度联动（`evidence_status: [课程结构示例]`）；
  - **WT 策略**：规避在通用基础大模型上重复投入，采用商用 API 或开源成熟底座封装，控制研发与维护成本（`evidence_status: [团队估算]`）。”

---

### 7. 核心关键发现

- `claim_id: C07_KEY_FINDINGS`
- `content_class: course_structure_example`
- `evidence_status: [待验证]`
- `source_refs: [source_ref]`
- `allowed_as_structure_only: true`
- **示范表达骨架**：“基于调研提炼待验证的关键发现（`evidence_status: [待验证]`）：
  1. 通用功能已高度同质化，但在‘深度业务上下文提取与跨系统自动化闭环’上仍存在明显体验断层（`evidence_status: [待验证]`）；
  2. 目标企业客户对数据隐私、合规审计与权限隔离存在硬性准入要求（`evidence_status: [待验证]`）。”

---

### 8. 差异化突破机会

- `claim_id: C08_DIFFERENTIATION_OPPORTUNITIES`
- `content_class: course_structure_example`
- `evidence_status: [课程结构示例]`
- `source_refs: [source_ref]`
- `allowed_as_structure_only: true`
- **示范表达骨架**：“锁定 `[轻量安全接入 + 垂直业务闭环]` 的差异化定位：不盲目做大而全的通用对话，而是主打特定工作流中的自动化派单、异常拦截与双向数据对齐（`evidence_status: [课程结构示例]`）。”

---

### 9. 最终产出与落地决策

- `claim_id: C09_DELIVERABLES_AND_DECISION`
- `content_class: course_structure_example`
- `evidence_status: [团队估算]`
- `source_refs: [source_ref]`
- `allowed_as_structure_only: true`
- **示范表达骨架**：“输出了标准的《竞品画布》、《做/买/自研选型决策报告》并同步回流至产品生命周期 F05 阶段（`evidence_status: [团队估算]`）：
  - **决策结论**：核心通用能力调用成熟 API，垂直上下文与工作流编排由内部自研（`evidence_status: [团队估算]`）；
  - **建议动作**：基于明确的选型逻辑避免盲目自研通用模型，将有限资源聚焦于核心差异化价值（`evidence_status: [课程结构示例]`）。”
