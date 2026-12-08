# 产物与状态契约

## 项目目录

每个项目是一个独立目录，不要求使用 Git：

```text
project/
├── MASTER.md
├── state/
│   ├── project.json
│   ├── artifacts.json
│   ├── runs.jsonl
│   └── decisions.md
├── references/
│   └── stage-registry.json
├── artifacts/
├── diagrams/
├── evaluations/
└── audits/
```

`state/` 是机器状态，`artifacts/` 是可读产物，`audits/` 是审计输出。审计输出不能反向覆盖 canonical 产物。

## `project.json`

```json
{
  "schema_version": "1.0.0",
  "project_id": "example-project",
  "name": "项目名称",
  "route": "agent",
  "current_stage": "F00",
  "stage_status": "in_progress",
  "reconstruction_status": "partial",
  "evidence_status": "missing",
  "run_mode": "local_reconstruction",
  "input_version": "input-v1",
  "security_scope": null,
  "strict_experiment_status": "not_started",
  "real_user_value_status": "not_proven",
  "source_version_status": "unchecked",
  "lifecycle_status": "not_started",
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "last_run_id": null,
  "human_gate_required": true,
  "stage_history": {},
  "stage_gates": {}
}
```

允许的初始化 `route` 为 `auto`、`general`、`agent`、`rag`、`generation_workflow`、`ai_workbench`、`knowledge_graph`、`sft`。`auto` 只能表示尚未决策的初始化候选；阶段校验和人工门禁必须使用明确路线，不能让 `route=auto` 进入 `Go`。扫描器的路线命中也可能只是 `candidate` 或 `unresolved`；只有证据充分、人工/用户确认后的 resolved route 才能通过 `--set-route` 写回 canonical state。

## `artifacts.json`

文件顶层为数组。每条记录至少包含：

```json
{
  "artifact_id": "F00-fact-ledger-v1",
  "stage_id": "F00",
  "type": "fact_ledger",
  "title": "事实台账",
  "path": "artifacts/F00-fact-ledger-v1.md",
  "version": 1,
  "status": "draft",
  "evidence_tag": "reconstruction",
  "source_refs": ["source.md:12", "interviews/interview-2026-01-01.md#q3"],
  "input_artifacts": [],
  "method_refs": ["M01"],
  "example_refs": [],
  "source_boundary": "案例结构仅作参考，当前事实需重新取证",
  "traceability_refs": ["REQ-001", "AC-001"],
  "acceptance": {
    "required": true,
    "result": "pending",
    "checked_at": null,
    "notes": "等待事实确认"
  },
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z"
}
```

规则：

- `artifact_id` 在同一项目内稳定；修订通过 `version` 增长，不能静默覆盖旧版本。
- `path` 必须位于项目目录内，不能使用 `..` 穿越目录；对外输出项目证据时只使用相对于 `project_dir` 的路径。
- `source_refs` 是字符串数组；关键历史事实、数字、模型结果和角色归属至少有一个可定位来源。
- `evidence_tag` 必须是注册表中的五个固定标签之一。
- `status=draft`、`in_review` 或 `rejected` 不能满足阶段通过；`stale` 也不能满足。
- `accepted` 不表示生产或商业结果成立，只表示该产物通过当前阶段的人审门禁。
- 修改上游产物的版本、内容、证据标签或输入引用时，依赖它的下游记录必须变为 `stale`。
- `path` 必须指向项目内存在的 regular file；项目路径、artifact 文件和状态文件拒绝 symbolic link 与 hard link。
- 本地 `source_refs` 必须解析到项目内存在的 regular file；要求来源的阶段至少要有一个本地来源。`http(s)://` 等外部 URI 只记为 `external_unverified`，脚本不抓取，也不能单独满足 required evidence。
- JSON 重复 key、非法 JSON、缺失文件、越界路径和不匹配的 `stage_id` 都是失败关闭条件。
- `input_artifacts` 必须引用项目内已登记的产物，依赖图不得自引用或形成环；扫描器和阶段校验器都必须拒绝环上的 verified 产物。
- `method_refs`、`example_refs`、`source_boundary` 和 `traceability_refs` 是可选追溯元数据；存在时必须是可读、非占位的结构，但它们不能自动提升 artifact status、evidence tag 或阶段决定。
- `method_refs` 必须能在 Skill 的 `references/method-registry.json` 找到；`example_refs` 必须指向 Skill 内的 regular file。当前项目事实仍以 `source_refs`、证据标签、版本和人工验收为准。
- 回放输出中的 `project_evidence.status` 必须与只读 `scan_project.py --json` 绑定：只有扫描成功且 `invalid_artifacts=[]`、`unsafe_files=[]` 且所有列出的项目文件为 regular file 时才可为 `verified`；任一内容哈希、元数据、来源、路径或安全检查失败必须为 `invalid`，未读取项目或未完成扫描必须为 `not_available`。文件存在、`state/project.json.stage_status=passed`、旧 validator 或旧 receipt 不能单独升级证据状态，也不能支持 `Go`/`Archive`。

### 回放/报告中的项目证据路径

结构化回放结果可以把 `project_dir` 写成绝对项目目录，但 `artifact_paths`、`source_paths`、`state_paths`、`run_paths`、`validator_output_path` 和 `receipt_path` 必须是该目录下的相对路径，并且每一项都必须指向存在的 regular file。Go/Archive 不能只列目录或省略 `run_paths`；四类数组都必须非空。这样同一份结果可以脱离本机绝对路径复核，也避免把路径越界或另一个项目的文件误当证据。

### 严格产物匹配

阶段要求按 `stage_id + type` 匹配，不按类型名称“就近满足”。同一阶段/类型的多个版本中，只有最新版本能满足要求；最新版本如果是 `stale`、`rejected` 或 `superseded`，旧版本不能绕过它。

每次校验会把以下内容纳入当前 `input_hash`：artifact 元数据、regular file 内容、metric claim、本地 source 内容哈希、项目 `input_version`、`run_mode`、`security_scope` 以及注册表内容哈希。使用 schema `1.1.0` 或 canonical route/profile 字段的项目还会绑定 artifact 的完整 `acceptance`、`covered_requirements` 和 `not_applicable` 元数据，防止只改覆盖范围、验收结果或 N/A 解释而复用旧 gate。因此修改任一上游事实或契约后，旧 gate 不再匹配。

## `runs.jsonl`

每行一个运行记录：

```json
{
  "run_id": "run-20260101T000000Z-f00",
  "mode": "start",
  "stage_id": "F00",
  "route": "agent",
  "input_hash": "sha256:...",
  "prompt_version": "ai-product-lifecycle@1.0.0",
  "route_version": "agent@1.0.0",
  "runtime_mode": "local_reconstruction",
  "output_refs": ["F00-fact-ledger-v1"],
  "candidate_decision": "Iterate",
  "decision": "Iterate",
  "error_code": null,
  "human_confirmation": "pending",
  "scope_hash": null,
  "check_id": null,
  "recheck_reason": null,
  "checked_at": null,
  "created_at": "2026-01-01T00:00:00Z"
}
```

`runtime_mode` 必须来自注册表的固定 `runtime_modes`：`historical_record`、`local_reconstruction`、`new_validation`、`fake_offline`、`replay_only`、`live_blocked`、`live_unverified`、`internal_use`、`pilot_uat`、`production_verified`。项目 `run_mode` 与运行记录 `runtime_mode` 使用同一枚举；运行模式是事实的一部分，不得省略。

`candidate_decision` 是确定性检查的候选结果；最终 `decision=Go` 或 `Archive` 必须同时满足当前 `input_hash` 匹配、`human_confirmation=accepted` 和以下 receipt 字段：

对 Go/Archive 的结构化输出，validator 记录还必须同时提供目标 `stage`、`exit_code=0`、非空原始输出 `raw_output`、项目相对 `raw_output_path`、匹配文件的 `raw_output_hash`、项目 `input_hash` 和 `state/project.json.last_run_id` 对应的 `run_id`。receipt 的 `validator_output_path`、`receipt_path` 同样使用项目相对路径，并与这些哈希和 gate 决策绑定。

阶段 gate 如果提供 `status`/`gate_status`，只能使用已注册状态
`pending`、`in_progress`、`accepted`、`approved`、`complete`、`completed`、
`passed`、`stale`、`rejected`、`blocked`、`superseded` 或 `invalid`；未知状态必须失败关闭。
其中只有 `accepted`、`approved`、`complete`、`completed`、`passed` 是终态，
`pending`/`in_progress`/失效态不能满足 `Go` 或 `Archive`。
`confirmation_id` 与 `confirmed_by` 也不能使用 `unknown`、`pending`、`todo` 等占位值。

```json
{
  "stage_id": "F00",
  "route": "general",
  "project_id": "example-project",
  "input_hash": "sha256:...",
  "candidate_decision": "Go",
  "decision": "Go",
  "human_confirmation": "accepted",
  "confirmation_id": "receipt-from-human-control-plane",
  "confirmed_by": "reviewer-id",
  "confirmed_at": "2026-01-01T00:00:00Z"
}
```

本地 JSON validator 只能校验 receipt 的字段、时间、范围和哈希一致性，不能证明 `confirmed_by` 确实是人，也不能提供身份认证。个人本地项目可以把本地 receipt 作为“形状已具备”的候选证据，但不能将其表述为真人验收。团队、受监管或 release-controlled 项目必须让 `confirmation_id` 来自有 ACL、签名或人工操作日志的可信外部系统；单独手写 JSON 不能作为人审真实性边界。

受监管 profile 或明确要求真实发布的项目，还必须绑定 `approval_system`、`approval_event_id`、`approver_role`、`approval_signature`、`evidence_uri`、`evidence_path` 和 `evidence_sha256`。validator 会拒绝 `local_json`、`self_generated`、`manual_json`、`fixture` 等自生成控制面，并重新计算相对 `evidence_path` 文件的 SHA-256；证据缺失、路径越界、软链接/硬链接或哈希不一致都不能满足 `release_ready`。

F06S 的安全重检记录还必须携带 `scope_manifest`、`scope_hash`、`check_id`、`recheck_reason`、`checked_at`、`run_id`、`input_version` 和当前项目/route/input 绑定，并由同一运行记录和人工 receipt 共同确认：

```json
{
  "security_scope": {"tenant": "example", "data_domains": ["support"], "actions": ["read"]},
  "scope_manifest": {"tenant": "example", "data_domains": ["support"], "actions": ["read"]},
  "scope_hash": "sha256:<sha256(canonical scope_manifest)>",
  "check_id": "f06s-recheck-20260101",
  "recheck_reason": "new source version",
  "checked_at": "2026-01-01T00:00:00Z",
  "review_due_at": "2026-01-31T00:00:00Z",
  "run_id": "run-20260101-f06s",
  "input_version": "input-v2"
}
```

`scope_hash` 不是任意合法 SHA-256 字符串，而必须等于对非空 `security_scope` 进行 UTF-8、递归 key 排序、紧凑 JSON 序列化后的 SHA-256。新增数据源、Provider、索引、Prompt/训练、日志留存、权限 scope、发布或回滚时，要生成新的检查记录。

注册表的顶层 `security_review_policy` 定义 F06S 安全重检有效期和失效事件；默认策略为：

```json
{
  "security_review_policy": {
    "max_age_days": 30,
    "invalidate_on": [
      "data_source_changed",
      "permission_changed",
      "model_provider_changed",
      "external_action_changed",
      "deployment_scope_changed"
    ]
  }
}
```

项目可以在 `state/project.json` 中提供 `security_review_policy` 覆盖其中字段；没有配置时使用 registry 默认策略。`max_age_days` 必须是正整数，`invalidate_on` 必须是非空且无重复事件名的列表，未知字段或错误类型都必须以结构化错误拒绝。项目的 `security_review_events`（缺失时为空）必须是事件名列表；与 `invalidate_on` 有交集时，F06S 的候选和最终决定都必须为 `Iterate`。

`review_due_at` 是 gate 和对应 `runs.jsonl` 记录中的可选兼容字段；存在时必须是带时区的 ISO-8601 时间戳、不得晚于 `checked_at + max_age_days`，并绑定到同一重检记录。旧项目没有该字段时，validator 使用 `checked_at + max_age_days` 推导截止时间。当前时间超过 `review_due_at`，即使旧 gate 的 `input_hash` 和人工 receipt 仍匹配，也不得返回 `Go`。`input_hash`、项目/route 绑定和人工 receipt 的原有校验仍然有效；过期或事件失效后必须重新安全重检并取得新的人工 receipt。

项目还应显式维护以下双轴与结果字段：

- `reconstruction_status`: `complete` 或 `partial`，只表示复盘结构是否走完。
- `evidence_status`: `direct`、`partial`、`reconstructed` 或 `missing`，表示历史/运行/评测/业务证据强度。
- `strict_experiment_status`: `not_started`、`planned`、`directional`、`verified` 或 `not_applicable`。
- `real_user_value_status`: `not_proven`、`internal_signal`、`validated` 或 `not_applicable`。
- `source_version_status`: `unchecked`、`consistent` 或 `conflict`；版本元数据冲突时不能静默选择来源。

涉及结果的产物另附 `metric_claim` 对象：

```json
{
  "metric_claim_status": "pending_assumption",
  "metric_scope": "客服平均处理时长",
  "statistical_object": "客服平均处理时长",
  "formula": "(before - after) / before",
  "baseline": null,
  "comparison_value": null,
  "numerator": null,
  "denominator": null,
  "window": null,
  "sample_size": null,
  "quality_guardrail": null,
  "period": null,
  "sample": null,
  "data_source": "pending",
  "confounders": ["知识治理", "人工核验", "流程变化"],
  "attribution": "system_and_process",
  "allowed_usage": "限定性项目口径，非严格实验"
}
```

当 `evidence_tag=result_claim` 或类型为 `metric_claim_card` 时，`baseline`、`comparison_value`、`numerator`、`denominator`、`window`、`sample_size`、`data_source`、`attribution`、`period`、`sample`、`formula` 等字段必须非空、非占位；`denominator` 与 `sample_size` 必须是正数。未知值请保留 `pending_assumption`，不要伪装成结果主张。

## 状态迁移

产物的正常路径是：

```text
draft -> in_review -> accepted
draft -> rejected -> draft
accepted -> stale -> in_review -> accepted
accepted -> archived
```

阶段的正常路径是：

```text
not_started -> in_progress -> draft -> passed
in_progress -> blocked
draft -> stale -> in_progress
passed -> stale -> in_progress
passed -> archived
```

`Go` 只表示当前阶段产物和门禁满足；`Iterate` 表示可继续修改；`Stop` 表示风险/证据/价值不足，继续推进没有依据；`Archive` 表示项目或路线被明确收档。模型不得自行把 `Iterate`、`Stop` 或 `draft` 改成 `Go`。

## 依赖失效算法

## 1.1 路线、材料和不适用产物

新项目状态可同时包含 primary_route、兼容 route、capability_overlays、assurance_profile 和 source_manifest。旧项目只有 route 时按 primary_route 读取；迁移脚本不会覆盖既有 artifacts、gates 或 runs。capability_overlays 必须是 retrieval、generation、agent_actions、graph、training、workbench 的去重列表。assurance_profile 必须是 personal-local、team 或 regulated，并参与当前输入哈希。

材料入口由 normalize_materials.py 维护 state/source-manifest.json。每条 source 记录 original_locator、source_id、sha256、media_type、extraction_status、normalized_path、source_ref 和 locations。外部 URI 只记录 external_unverified，图片只记录 visual_pending；没有规范化副本就不能把它当作本地事实来源。

状态为 not_applicable 的 artifact 必须提供 not_applicable 对象，包括 reason、confirmed_by、confirmation_id、impact、`reopen_when` 和布尔 blocking。只有 assurance profile 的显式类型 allowlist 与阶段 requirement 同时允许时，not_applicable 才能满足 required artifact；文本字段不得是占位值。一个合并产物可以覆盖多个 stage_id/type，但必须在 artifact metadata 中逐项列出覆盖关系，不能由文件名推断。

1. 找到被修改的 `artifact_id` 和新版本。
2. 在所有产物的 `input_artifacts` 中递归查找它的直接和间接下游。
3. 将仍为 `accepted`、`in_review` 或 `draft` 的下游标记为 `stale`，保留旧版本和失效原因。
4. 将项目 `stage_status` 退回 `in_progress`，`current_stage` 设为最早受影响的阶段。
5. 只有重新执行该阶段并获得人工确认后，才允许继续下游。

这套机制是状态脚本的职责，不应依赖模型记忆“哪些结论可能受影响”。当前实现通过显式命令执行：

```bash
python3 <skill_root>/scripts/validate_stage.py <project_dir> \
  --invalidate-from <artifact_id> --json
```

该命令只在明确传入 `--invalidate-from` 时修改 `state/artifacts.json` 和必要的项目状态；普通阶段校验保持只读。
