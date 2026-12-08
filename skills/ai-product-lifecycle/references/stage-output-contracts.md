# 阶段初稿与产物内容契约

这份文件定义“有文件”与“有可继续使用的阶段材料”的区别。`state/artifacts.json` 只负责机器状态；正文质量必须按本契约和人工审阅检查。

## 统一阶段 dossier

每个 `drafts/Fxx-stage-dossier-v1.md` 必须包含：

1. 阶段目的与本阶段要改变的业务决策；
2. 已知事实、来源定位、证据标签和未验证内容；
3. 用户/任务/输入/动作/输出/失败代价；
4. 基线、指标公式、时间窗口、样本和归因边界（适用时）；
5. 每个必交 artifact 的独立小节；
6. 非目标、风险、冲突、降级和人工确认点；
7. 门禁检查、阻断项、确认问题和下一步命令。

空白项目只能生成结构和 `pending_assumption`，不能生成虚构历史事实、用户反馈、模型版本、运行结果或业务收益。

## 方法与追溯元数据

每个阶段 artifact 可选记录 `method_refs`、`example_refs`、`source_boundary` 和 `traceability_refs`。`method_refs` 必须来自方法注册表，并说明为什么适用；不适用时写出理由。`example_refs` 只指向 Skill 内部可读取的参考文件。上述元数据用于复核和回放，不会自动把产物从 `draft` 变为 `accepted`，也不会把 `reconstruction` 升级为 `historical_fact`。

需求、功能、字段、状态、权限、AI/规则/人工节点、验收、埋点和评测要能够双向追溯。对 PRD、架构和商业分析，至少满足：

- PRD：来源事实→用户/场景→问题→As-Is→产品判断→To-Be→功能→字段/状态/权限→AI/规则/人工→异常/降级→验收→埋点/评测→非目标/风险。
- 架构：说明受众、决策、业务/产品/系统/数据/AI 视图、组件边界、外部系统、权限和数据流；不强制固定层数。
- 商业分析：区分商业计划、成本估算、价格假设、单位经济、真实收入/ROI 和归因；时效性价格和模型能力必须重新验证。

## 阶段内容重点

| 阶段 | 必须回答的内容 |
|---|---|
| F00 | 事实台账、证据地图、时间线、角色边界；哪些是历史、重建、假设 |
| F01 | Problem Statement、目标/非目标、业务后果、约束和 BRD 假设 |
| F02 | 主用户、付费方、决策者、数据提供者、风险承担者和痛点 |
| F03 | 真实任务流程、访谈/观察/问卷来源、原话与例外；`current_workflow_and_tools`、`current_system_gaps`、`knowledge_seeking_path` |
| F04 | As-Is、基线、瓶颈、可干预节点和 AI/非 AI 介入点 |
| F05 | 竞品、人工/规则/外购/自建替代方案和做/买/不做决策 |
| F06 | AI 适用性、数据可用性、模型候选、成本/延迟/质量假设和数据路线图 |
| F06S | 数据权利、权限、隐私、删除、审计、降级、人工升级和 scope |
| F07 | 需求池、价值/成本/AI 贴合度、MVP 范围、路线图和停止条件 |
| F08 | 最小可证伪闭环、POC/MVP 假设、验证方法、成功阈值和退出条件 |
| F09 | As-Is/To-Be、业务数据、产品结构、架构边界和带权限的数据流 |
| F10 | 意图/槽位、Prompt、工具/检索契约、权限、状态机、异常和回滚 |
| F11 | PRD、页面流、原型、字段/状态、空态/异常态和可执行验收标准 |
| F12 | WBS、RACI、里程碑、风险、测试用例、Bug 分级和发布责任 |
| F13 | 评测集、标注规则、指标口径、Badcase、回归、UAT 与发布结论 |
| F14 | 灰度、监控触发动作、降级、回滚、反馈、版本和真实运行证据 |
| F15 | 价值归因、反事实/限制、失败复盘、个人贡献边界和面试表达 |

### 条件与专项产物

- F03：`structured_research_dossier` 仅在复杂 ToB、文档智能、合规审核 context tag 或 `regulated` assurance profile 下成为必交项；至少包含事实、解释、未知、决策影响、验证动作、反例、状态和来源引用。
- F10：RAG 路由必须生成 `retrieval_spec`；按项目实际适用性覆盖解析/OCR、分块、元数据/权限、索引、查询理解、路由、召回、融合、重排、证据充分性、引用/拒答、后处理和反馈更新，并写明不适用理由。
- F10：当 `context_tags` 含 `async_workflow`，或 PRD 明确包含异步/定时/自动/通知任务时，必须追加 `async_task_contract`；至少冻结任务 ID/trace ID/幂等键、状态生命周期、重试/超时/取消、权限快照、时区/去重、通知文案、晚到结果和人工接管。细节见 `async-task-contract.md`。
- F06/F10/F13/F14：启用 `multimodal` overlay 时分别补 `multimodal_data_profile`、`multimodal_contract`、`multimodal_evaluation_dimensions`、`multimodal_monitoring_plan`；每模态的质量、权限、人工复核和删除边界分开记录。
- F07/F14/F15：启用 `growth` overlay 时分别补 `pricing_experiment`（F07）、`acquisition_funnel`/`retention_cohort`/`distribution_channel_test`/`monetization_readiness`（F14）、`growth_metrics_review`/`monetization_review`（F15）。其中 `monetization_readiness` 必须覆盖：①所选通道对主体类型要求核对、②目标平台支付政策兼容性评估（主 Skill 问完成状态，具体政策指向卫星规则包）、③结算链路与退款/失败路径设计、④通道审批周期风险与备选方案、⑤提现与记账安排；关键项未决时产物必须 `status: blocked` 或 `in_review` 且 `acceptance.result: pending`，不得 accepted。`monetization_review` 必须包含实际运营复盘节四问（实际开通时间与凭证、实际发生收入口径与时间窗、计划与实际差异归因、哪条变现假设成立或不成立）。增长指标必须有分母、时间窗、渠道和归因；实验设计不等于已验证增长，细节见 `overlay-growth.md`。
- F06S/F14：当 `context_tags` 含 `platform_release` 时，F06S 追加 `platform_admission_check`（进入开发前冻结主体资质、类目归属、从卫星规则包生成的 prerequisite 列表与提审风险，佐证缺失标 `pending_assumption`，未决时 `status: blocked/in_review` 且 `acceptance.result: pending`），F14 追加 `platform_submission_readiness`（提交当日核验待提审版本、Gate 1 引用、变更集、release-critical 逐条核验；仅 tutorial 级支持的 critical 规则记 blocked，不得 Ready）。`platform_submission_readiness` 产物的 metadata `input_artifacts` 必须显式绑定最新有效 Gate 1 的 `artifact_id`。细节见 `platform-admission-contract.md`。
- F10/F13：启用 `voice_realtime` overlay（语音/实时形态扩展位）时补 `realtime_contract`（F10，延迟/打断/会话状态契约）与 `realtime_evaluation_dimensions`（F13，实时评测维度）；细节见 `overlay-voice-realtime.md`。
- F11：PRD 的核心章节不可被 route 或 overlay 删除；条件章节才按项目增加。
- F15：商业评估、个人贡献和面试表达必须通过 `metric_claim_card`、`attribution_card`、`portfolio_case` 和 `interview_story` 区分事实、估算、限制和个人边界，不能复制课程客户/数字/职位事实。

## 保障档位内容分轨

保障档位从"权限开关"升级为"内容分轨"：不同 profile 在同一阶段追加不同的条件产物，重型产物只有在显式类型 allowlist、阶段 requirement 和 `not_applicable` 回执同时满足时才可标不适用（`regulated` 除外）。N/A 回执必须包含 reason、confirmed_by、confirmation_id、impact、`reopen_when` 和 boolean blocking。

- `personal-local`：F12 追加 `delivery_checklist`（单人交付清单，通过 `covered_requirements` 合并满足 wbs/raci/milestones/risk_register/test_cases 五项，重型协作产物无需逐项交付；`bug_log` 不被合并覆盖，仍需独立交付）；F14 追加 `distribution_channel_test`（个人路径的渠道验证，不依赖是否启用 growth overlay）；F15 追加 `monetization_review`（真实收入/用量/成本/渠道实际 vs 计划，强化变现与作品集表达）。
- `team`：档位本身不追加产物。当 `context_tags` 含 `org_approval_chain` 时，F01 追加 `project_approval_narrative`、`budget_request`；F02 追加 `decision_chain`；F15 追加 `stakeholder_update`。该标签何时打：项目依赖预算批准/出资方/定期汇报决策（公司内团队、受监管项目、或接了带审批链合同活的个人项目）；何时不打：无审批链的个人项目、开源协作、无审批流程的团队。方法见 `method-org-narrative.md`。
- `regulated`：不追加轻量产物，维持高风险门禁、F14 真实运行证据和可信外部人审绑定；本地 JSON 只能作为形状检查，不能作为 release approval。

## F05 竞品画布与替代方案交付契约

F05 阶段接收来自 `ai-competitive-analysis` 专项的交付物或本地生成产物时，必须遵循以下规则：

1. **九项竞品画布 (`competitor_canvas`)**：
   - 必须包含 9 项标准字段：`product_stage`、`core_problem`、`analysis_objective`、`candidate_classification`（直接/间接/潜在分类及排除理由）、`selection_logic`（强制选品漏斗）、`dimensions_and_scoring`（统一口径打分）、`swot_tows_matrix`（SO/ST/WO/WT 全矩阵）、`evidence_ledger`（来源出处、日期与版本）、`recommendation_and_next_steps`（差异化护城河与行动）。
   - 每项内容必须记录状态：`status`、`content`、`evidence_refs`、`assumptions`、`unknowns`。
2. **替代方案与取舍决策 (`alternative_decision`)**：
   - 必须并列对比不做 AI、人工流程、确定性规则、工作流/RPA、外购成熟 SaaS 与自研方案的成本、风险与收益。
3. **MRD 交付边界防跨界声明**：
   - 一份竞品分析报告或竞品画布可以满足 `competitor_canvas` 与 `alternative_decision`，但**绝不能直接等同于完整 MRD**。
   - 完整的 `mrd` 还必须包含：市场规模与增长估算（TAM/SAM/SOM）、细分市场与目标客群画像、市场准入策略（GTM）与商业化收费假设。

## 内容审阅分数

每个关键 artifact 按 0—4 分审阅：

- 0：缺失或只有标题；
- 1：有结构但没有项目内容；
- 2：有项目内容但来源/口径/边界不完整；
- 3：可供下一阶段使用，缺口和风险明确；
- 4：可直接进入评审或开发，来源、状态、版本、验收和异常完整。

正式个人试用要求：F00、F01、F03、F06S、F09、F11、F13、F14 的关键 artifact 平均至少 3 分，且不得有安全/事实边界 0 分项。
