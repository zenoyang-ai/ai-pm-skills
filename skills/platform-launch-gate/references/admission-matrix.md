# 平台准入矩阵与覆盖状态 (Admission Matrix)

本矩阵定义各发布平台在不同治理范围（Scope）下的能力边界与规则覆盖状态。矩阵本身不复制易变平台事实；所有具体规则表述以 canonical rule pack（`references/platform-rules/wechat-miniprogram.md`）为准。

---

## 规则覆盖状态定义 (Coverage Status)

- `supported_official`：该 Scope 存在 `authority_tier: official` 的官方权威规则，且已在规则包中通过外键校验；
- `provisional_tutorial_only`：该 Scope 仅有 `authority_tier: tutorial` 的经验教程支持，在做出 release-critical 决策前必须经人工/运行时官方渠道核验；
- `blocked_unverified`：暂无任何可核验的来源，当前处于阻断状态。

**判定原则（红线第 13 条）**：声明为 `supported_official` 的 Scope 严禁依赖 tutorial-only 规则。

---

## 微信小程序支持矩阵

| 平台 | Scope (治理范围) | 覆盖状态 (coverage_status) | 关联规则 ID |
|---|---|---|---|
| 微信小程序 | `admission` (主体准入) | `supported_official` | `WMP-ADM-001`, `WMP-BLK-002` |
| 微信小程序 | `category` (类目资质) | `supported_official` | `WMP-CAT-001`, `WMP-CAT-002` |
| 微信小程序 | `payment` (支付结算) | `supported_official` | `WMP-PAY-001`, `WMP-PAY-002` |
| 微信小程序 | `permission` (权限申报) | `supported_official` | `WMP-PRM-001` |
| 微信小程序 | `content_safety` (内容安全) | `supported_official` | `WMP-SAF-001` |
| 微信小程序 | `submission_process` (提审发布) | `supported_official` | `WMP-PRC-001`, `WMP-PRC-002`, `WMP-BLK-001` |

> **使用方式**：Gate 06S / Gate 14 执行时，从本表查出 scope 对应的规则 ID 列表，再从 `wechat-miniprogram.md` 取出每条规则的完整 statement、authority_tier 和 claim_support_status，据此做出准入判断。本表不承载任何规则事实文本。

---

## 其他平台状态

| 平台 | 状态声明 | 扩充说明 |
|---|---|---|
| `ios_appstore` | `unsupported / rule_pack_not_installed` | 待安装 `ios-appstore-launch-pack` 规则包扩展 |
| `google_play` | `unsupported / rule_pack_not_installed` | 待安装 `google-play-launch-pack` 规则包扩展 |
| `web_standalone` | `unsupported / rule_pack_not_installed` | 待安装 `web-standalone-launch-pack` 规则包扩展 |
