# 固定输出模板

每次运行都用下面的七个栏目，内容可以按项目规模扩展，但不能删除“证据状态、缺失/过期产物、门禁和确认问题”。

## 1. 模式、项目类型、当前阶段

```text
模式：start | continue | audit | repair | lifecycle
项目类型：general | agent | rag | generation_workflow | ai_workbench | knowledge_graph | sft
路线状态：resolved | candidate | unresolved（candidate/unresolved 不能写回 `route` 作为最终路线）
正式当前阶段：F00 ... F15 / F06S / unknown（只有 canonical state 才能确定）
材料成熟度：latest_supported_stage ... / latest_candidate_stage ...
修补入口：repair_entry_stage ...
运行模式：historical_record | local_reconstruction | new_validation | fake_offline | replay_only | live_blocked | live_unverified | internal_use | pilot_uat | production_verified
```

## 2. 已读取来源与证据状态

按来源列出路径/标题、读取范围、用途和证据标签。对关键事实使用：

```text
- [historical_fact] 来源：...；支持：...；限制：...
- [reconstruction] 来源：...；这是后来重建的：...
- [new_validation] 运行/样本/版本：...；观察到：...
- [pending_assumption] 尚未证实：...；需要：...
- [result_claim] 项目口径：...；缺失口径：...
```

## 3. 已有产物、缺失产物、过期产物

```text
已有：artifact_id / type / version / status / evidence_tag / evidence_level（verified | candidate）
候选线索：path / keyword_or_heading / 不能单独满足阶段门禁
缺失：stage_id / type / 为什么需要 / 最小输入
过期：artifact_id / 由哪个上游版本变化导致 / 影响哪些下游
冲突：来源、字段、数字或角色边界的冲突
```

## 4. 本轮生成或修改

只列实际写入或实际输出的内容。每项包含：文件/产物路径、版本、输入产物、证据标签、是否需要人工确认。审计模式默认为“未修改 canonical 内容”。

## 5. 阶段门禁结果

```text
结果：Go | Iterate | Stop | Archive
通过项：...
阻断项：...
脚本检查：命令、退出码、关键结果
人工门禁：pending | accepted | rejected
```

## 6. 需要用户确认的问题

只问会改变阶段决定的问题，例如历史事实、主用户、基线口径、权限/版权、模型/数据版本、真实运行模式、个人贡献和是否继续。不要用“请确认以上内容”替代具体问题。

## 7. 下一步入口

明确下一阶段、所需输入、最小动作和再验证命令。若为 `Stop` 或 `Archive`，说明重新开启条件或归档位置。

## 审计结果模板

```text
严重度：P0 / P1 / P2 / Info
问题：...
证据：文件/字段/运行记录...
影响：会导致哪一个阶段或结论失真
修复：最小修复动作
复验：命令或人工检查
```

## delivery_checklist（personal-local · F12 单人交付清单）

适用：`assurance_profile=personal-local` 的 F12。一张清单合并单人交付所需的计划、分工（自担）、里程碑、风险与测试要点。

清单正文必须包含五节：任务拆解（含预估与实际状态）、里程碑（日期+完成标准）、风险与对策（每条带触发条件）、测试要点（覆盖正常路径与至少一条失败路径）、bug 跟踪入口。

在 `state/artifacts.json` 中登记时必须声明 `covered_requirements`，使本清单满足 F12 的重型产物要求（wbs / raci / milestones / risk_register / test_cases）。注意 `status` 必须是 registry 允许的 `accepted`，且字段与普通 artifact 一样必须完整（见下例「必须字段」注解）：

```json
{
  "artifact_id": "F12-delivery_checklist-v1",
  "stage_id": "F12",
  "type": "delivery_checklist",
  "title": "单人交付清单",
  "path": "artifacts/F12-delivery_checklist-v1.md",
  "version": 1,
  "status": "accepted",
  "evidence_tag": "new_validation",
  "source_refs": ["artifacts/F12-delivery_checklist-v1.md:1"],
  "input_artifacts": ["F11-prd-v1"],
  "covered_requirements": [
    {"stage_id": "F12", "type": "wbs"},
    {"stage_id": "F12", "type": "raci"},
    {"stage_id": "F12", "type": "milestones"},
    {"stage_id": "F12", "type": "risk_register"},
    {"stage_id": "F12", "type": "test_cases"}
  ],
  "acceptance": {"required": true, "result": "accepted", "approver": "user", "at": "2026-01-01T00:00:00Z"}
}
```

- `covered_requirements` 的每一项必须是 `{"stage_id": "F12", "type": "<重型产物 type>"}` 这种对象。
- `covered_requirements` 生效的前提是 delivery_checklist 自身 `stage_id` 就是被覆盖要求所在的 `F12`，且 `status=accepted`、有合法 `source_refs` 和 `acceptance.result=accepted`。
- `bug_log` 仍需独立交付，不可被本清单覆盖。
