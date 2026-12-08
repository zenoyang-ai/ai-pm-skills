---
name: platform-launch-gate
description: "Use when evaluating platform-specific admission, qualification prerequisites, mini-program/app store categories, payment policies, sensitive permission reviews, and pre-submission checklist requirements for WeChat MiniPrograms, iOS AppStore, Google Play, or Web. Acts as a Versioned Rule Provider for ai-product-lifecycle F06S/F14 dual gates."
---

# Platform Launch Gate

本 Skill 是面向发布平台的版本化规则提供者 (Versioned Rule Provider)，为 AI 产品全生命周期在 F06S（准入门禁）和 F14（提审就绪门禁）提供精确的平台规则与避坑依据。

---

## 交付红线 (Non-Negotiables)

1. **官方权威 > 教程经验**：`authority_tier: official > tutorial > unverified`。声明为 `supported_official` 的 Scope 严禁依赖 tutorial-only 规则。
2. **严禁教唆审核规避**：严禁提供任何利用动态接口隐藏违规功能、套壳过审或借用他人资质上架的违规方案。所有黑名单规则必须提供合规的 `safe_alternative`。
3. **前置时序不冻结静态天数**：备案与审批链路按 DAG 依赖表达，不硬编码具体自然日天数。
4. **校验器边界诚实**：本地校验只证明 Schema 与外键一致性，不宣称具备官方身份认证或语义拦截能力。

---

## 触发场景与路由

当宿主或主 Skill 满足以下条件时调用本 Skill：
- 需要查询目标平台（微信小程序等）的主体准入边界与经营范围要求；
- 需要排查服务类目是否需要前置行政许可或敏感能力申报；
- 需要核对平台支付政策（如 iOS 虚拟支付红线与商户号资质）；
- 需要获取提审前自检清单、拒审应对归类表或复审跟踪模板。

---

## 规则包与覆盖状态

| 平台规则包 | 对应文件 | 覆盖状态 (Coverage) | 规则条数 |
|---|---|---|---|
| 微信小程序发布包 (规则包 v1.1.0) | `references/platform-rules/wechat-miniprogram.md` | `supported_official` | 12 条（含 2 条黑名单合规替代） |
| iOS App Store | `references/platform-rules/ios-appstore.md` | `unsupported` | 待安装规则包 |
| Google Play | `references/platform-rules/google-play.md` | `unsupported` | 待安装规则包 |
| Web 独立站 | `references/platform-rules/web-standalone.md` | `unsupported` | 待安装规则包 |

> **版本说明**：Skill 版本（如当前 v0.1.3）与规则包版本（如微信小程序 v1.1.0）独立管理。Skill 版本随 Skill 架构与校验器能力演进而递增；规则包版本随具体平台规则更新而递增。
