# 平台准入与提审就绪双门禁契约 (Platform Admission Contract)

这是一个设计与发布阶段契约，适用于 `context_tags` 包含 `platform_release` 的项目。它定义在进入开发（F06S）与提交审核（F14）时必须冻结的平台准入与提审核验边界。主 Skill 负责生命周期决策与契约绑定，具体平台的易变规则由卫星 Skill `platform-launch-gate` 作为 Versioned Rule Provider 提供。

---

## 双层机器依赖纪律 (Dual-Layer Dependency)

1. **Stage 级依赖**：
   - 注册表在 `platform_submission_readiness` 声明 `input_artifacts: [{"type": "platform_admission_check", "stage_id": "F06S"}]`。
   - 当项目设置 `platform_release` 时，若未完成 F06S Gate 1（`platform_admission_check`），F14 校验必须失败。
2. **Artifact 级依赖 (硬约束)**：
   - `platform_submission_readiness` 产物元数据中的 `input_artifacts` 必须显式绑定当前最新且有效的 `platform_admission_check.artifact_id`。
   - 仅在正文文本中提及 Gate 1 的 ID 或 Hash 不构成规范依赖；上游 Gate 1 变更时，`--invalidate-from` 失效传播必须经此生效。

---

3. **Provider 快照失效 (硬约束)**：
   - Gate 产物的 `rule_provider_binding` 必须同时记录 `rule_pack_hash`（规则包快照）与 `source_registry_hash`（来源注册表快照）；卫星件 `validate_rules.py` 输出的 `provider_snapshot_hash` 同时覆盖两者。
   - 规则文本未变但来源注册表变化（URI 修正、权威等级调整、verified_at 更新、policy_status/supersession 调整）时，快照 hash 必然变化。
   - 失效语义：本 Skill 是按需执行的 Agent 工作流而非常驻服务，快照不提供后台自动失效推送——每次执行 Gate 1/Gate 2 校验或 recheck 时，必须重新获取当前 `provider_snapshot_hash` 并与产物 binding 中记录的值比较；不一致时该产物的 provider 证据视为过期，须重新核验并重出 Gate 结论，不得凭"规则没改"延续旧 binding。校验器指纹敏感性由卫星件测试锁定；"比较并拒绝过期绑定"由本契约的执行纪律承担。

## Gate 1: Early Admission (F06S 阶段准入门禁)

在正式进入开发前，必须冻结主体资质、类目归属、前置备案依赖草案与提审风险，暴露路线级不可行性。

### 必填字段结构

```yaml
platform_admission_check:
  contract_version: "platform-admission-contract-v1"
  stage_id: "F06S"
  target_platforms:
    - platform_name: "wechat_miniprogram" # wechat_miniprogram | ios_appstore | google_play | web_standalone
      entity_type: "individual"          # individual | sole_proprietorship | enterprise
      target_form: "miniprogram"
  entity_and_qualification_status:
    entity_verified: false               # true | false
    missing_licenses: ["<license_name or none>"]
    status: "in_review"                  # accepted | in_review | blocked
    evidence_tag: "pending_assumption"   # 佐证缺失一律标记 pending_assumption
  category_and_sensitive_capability:
    primary_category: "<category_name>"
    secondary_category: "<category_name>"
    sensitive_capabilities: ["<e.g. ugc_content, ai_generation, payment>"]
    qualification_required: true
  prerequisite_pipeline:
    # 从卫星规则包生成的 prerequisite 列表，不冻结具体天数链
    dag_nodes:
      - step_id: "icp_filing"
        depends_on: []
      - step_id: "miniprogram_filing"
        depends_on: ["icp_filing"]
      - step_id: "api_permission_apply"
        depends_on: ["miniprogram_filing"]
  rejection_risk_register:
    - risk_id: "RISK-01"
      trigger_scenario: "<scenario>"
      platform_rejection_reason: "<reason>"
      mitigation_plan: "<plan>"
  rule_provider_binding:
    rule_pack_id: "wechat-miniprogram-launch-pack"
    rule_pack_version: "v1.1.0"
    rule_pack_hash: "sha256:<64 hex characters>"
    source_registry_hash: "sha256:<64 hex characters>"
    provider_snapshot_hash: "sha256:<64 hex characters>"
    rule_ids_used: ["WMP-ADM-001", "WMP-CAT-001"]
    verified_at: "2026-08-27T00:00:00Z"
    rule_provider_status: "ready"        # ready | dependency_unavailable
    unavailable_reason: null
  recheck_policy:
    trigger_conditions:
      - "platform_policy_updated"
      - "product_category_adjusted"
      - "age_exceeds_max_days"
    max_age_days: 30                     # 对齐 security_review_policy
```

---

## Gate 2: Submission Readiness (F14 阶段提审就绪门禁)

在正式提交审核当日，核验本次待提交版本是否满足平台当前有效规则。

### 必填字段结构

```yaml
platform_submission_readiness:
  contract_version: "platform-admission-contract-v1"
  stage_id: "F14"
  submission_version_identifier: "v1.0.0-build102"
  gate1_reference:
    artifact_id: "F06S-platform_admission_check-v1"
    content_hash: "sha256:<64 hex characters>"
  changeset:
    feature_changes: ["<list of changed features since Gate 1>"]
    ui_name_materials_changes: ["<list of name/asset changes>"]
  release_critical_rule_verifications:
    - rule_id: "WMP-CAT-001"
      still_valid: true
      verification_method: "official_doc_recheck"
      verified_at: "2026-08-27T00:00:00Z"
      authority_tier: "official"         # official | tutorial | unverified
      status: "ready"                    # 仅 tutorial 支持的 critical 项记 blocked，不得 Ready
  delta_remediation_plan:
    remediation_action: "none"           # none | rectify | degrade | rerun_gate1
    details: "<remediation details if any>"
  rule_provider_binding:
    rule_pack_id: "wechat-miniprogram-launch-pack"
    rule_pack_version: "v1.1.0"
    rule_pack_hash: "sha256:<64 hex characters>"
    source_registry_hash: "sha256:<64 hex characters>"
    provider_snapshot_hash: "sha256:<64 hex characters>"
    rule_ids_used: ["WMP-ADM-001", "WMP-CAT-001", "WMP-BLK-001"]
    verified_at: "2026-08-27T00:00:00Z"
    rule_provider_status: "ready"
```

---

## 阻断与门禁决策语义 (Blocking Semantics)

- `pending_assumption` 仅表达事实证据强度，不承担阻断语义；
- 当核心资质未决、支付政策不兼容、提审规则冲突或 `rule_provider_status == dependency_unavailable` 时，产物状态必须为 `status: in_review` 或 `status: blocked`，`acceptance.result` 保持 `pending`，不得 `accepted`；
- 严禁凭主观猜测绕过卫星规则包放行 Gate。
