# Platform Launch Gate (卫星 Skill)

> 定位：**Versioned Rule Provider**（版本化平台发布规则提供者）

---

## 1. 与主 Skill 的职责分工

| 维度 | 主 Skill (`ai-product-lifecycle`) | 卫星 Skill (`platform-launch-gate`) |
|---|---|---|
| **核心职责** | 持有问题：负责生命周期门禁判断、跨阶段编排、PRD 契约绑定与事实/推断证据标签 | 持有答案：负责提供目标发布平台当前有效的硬性规则、类目资质要求、避坑黑名单与来源依据 |
| **产物归属** | 生成 `platform_admission_check` (F06S) 与 `platform_submission_readiness` (F14) 决策产物 | 提供带版本与哈希的只读规则包（如 `wechat-miniprogram-launch-pack`） |
| **状态机联动** | 当规则提供者不可用时，门禁检查项停在 `blocked`，禁止凭记忆主观放行 | 当缺少可核验的官方来源时，显式声明 `provisional_tutorial_only` 或 `blocked_unverified` |

---

## 2. Validator 校验器能力边界声明 (P1⑧)

`scripts/validate_rules.py` 的职责是离线校验规则文件的 **Schema 完整性、日期格式、字段齐全度、来源外键可达性、Authority Tier 一致性、Claim 证据字段齐全度与 rule_id/source_id 唯一性**，并输出三个确定性哈希：`rule_pack_hash`（规则文件）、`source_registry_hash`（来源注册表）和 `provider_snapshot_hash`（两者组合）。

- **不提供来源主体身份认证**：校验器无法替代真人对官方域名的核查；
- **不提供语义或法律合规裁决**：`authority_tier: official` 的真实有效性仍需通过官方渠道核对与人工来源审阅确认；
- **Claim 级纪律**：`claim_support_status=verified` 表示该 statement 已对照官方页面**原文**完成人工核对（含章节级 `support_locator`），URL 可达（200）本身不构成 verified——两者是不同的证据层级；只有 `authority_tier=official` 且 `claim_support_status=verified` 的规则可作为主 Skill Gate 2 提审就绪的 official evidence；
- **规则事实唯一真源**：所有平台规则的当前事实文本（statement、scope、authority\_tier 等）以 `references/platform-rules/` 下的 canonical rule pack 为唯一来源；`admission-matrix.md`、`qualification-pipeline.md`、`submission-checklist.md` 只提供结构框架、使用方式与 rule\_id 引用，不复制或改写具体规则内容——避免出现多个文档持有同一规则的不同版本。

- **快照失效**：规则文本或来源注册表任一变化都会改变 `provider_snapshot_hash`，旧 Gate 产物绑定的快照即告过期；本 Skill 为按需执行工作流，每次 Gate 执行时重新获取当前 hash 并与 binding 比较。
- **与主 Skill 纪律同构**：正如主 Skill 中“本地 JSON 无法证明真人验收”，本工具中的 JSON 规则校验通过亦不等于平台官方的上线承诺。

---

## 3. 目录结构与使用

```bash
python3 scripts/validate_rules.py --json
python3 -m pytest tests -q
```
