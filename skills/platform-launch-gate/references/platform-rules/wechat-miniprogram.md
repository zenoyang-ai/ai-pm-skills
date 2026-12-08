# 微信小程序平台规则包 (WeChat MiniProgram Launch Pack)

本规则包提供微信小程序平台在准入、类目、支付、权限、内容安全与提审流程中的硬性约束。所有规则均绑定具体官方规范原文，并通过机器校验器进行外键与一致性核验。

**Claim 级证据说明**：每条规则的 `claim_support_status` 记录该 statement 是否已对照 `source_id` 指向的官方页面原文完成人工核对；`support_locator` 指向官方页内具体章节号/标题，而非仅域名级 URL。仅 `authority_tier=official` 且 `claim_support_status=verified` 的规则可作为 Gate 2 的 official evidence；未经核对的规则一律 `unverified`，对应 release-critical 检查项不得 Ready。

---

## 规则清单 (JSON Only)

```json
[
  {
    "rule_id": "WMP-ADM-001",
    "platform": "wechat_miniprogram",
    "scope": "admission",
    "statement": "个人主体小程序的服务类目范围以官方类目库白名单为准：个人主体可用类目不含社交（UGC 发布/论坛）、电商平台、医疗服务、金融业等类目，因此个人主体实际不可开展 UGC 社区、开放平台电商与上述受监管业务；涉及此类业务必须升级为个体工商户或企业主体。",
    "authority_tier": "official",
    "verified_at": "2026-08-27T00:00:00Z",
    "source_id": "WMP-OFFICIAL-CAT",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "服务类目页「个人主体」类目白名单（不含社交/电商平台/医疗服务/金融业条目）",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  },
  {
    "rule_id": "WMP-CAT-001",
    "platform": "wechat_miniprogram",
    "scope": "category",
    "statement": "小程序服务范围必须与所选类目及实际提供的服务一致，不得超出平台类目库范围；类目选择后平台在提审时核验页面内容与所选类目的匹配度。",
    "authority_tier": "official",
    "verified_at": "2026-08-27T00:00:00Z",
    "source_id": "WMP-OFFICIAL-OPER",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "运营规范 3.4（服务范围与类目一致）、5.7（不得超出类目库范围）",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  },
  {
    "rule_id": "WMP-CAT-002",
    "platform": "wechat_miniprogram",
    "scope": "category",
    "statement": "特定行业类目需在类目申请时前置提交对应行业许可证件（如医疗《医疗机构执业许可证》、金融《金融许可证》、招聘《人力资源服务许可证》），未取得对应资质的主体不得选择该类目。",
    "authority_tier": "official",
    "verified_at": "2026-08-27T00:00:00Z",
    "source_id": "WMP-OFFICIAL-CAT",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "服务类目页医疗/金融/招聘各条目资质要求",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  },
  {
    "rule_id": "WMP-PAY-001",
    "platform": "wechat_miniprogram",
    "scope": "payment",
    "statement": "小程序内虚拟商品（虚拟代币、解锁功能、订阅内容、付费功能、打赏等）的购买和支付必须接入官方「小程序虚拟支付」能力；iOS 端虚拟支付已开放，需按官方接入指引完成额外开通与签约；主体须为企业/事业单位/个体工商户且已完成认证。",
    "authority_tier": "official",
    "verified_at": "2026-08-28T00:00:00Z",
    "source_id": "WMP-OFFICIAL-VPAY",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "虚拟支付接入指引（全终端接入义务、iOS 额外开通与适配流程、主体资质要求）",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true,
    "policy_notes": "iOS 虚拟支付政策于 2026-02-27 官方公告后全面开放（含 15% 优惠费率与全终端接入要求）。"
  },
  {
    "rule_id": "WMP-PAY-002",
    "platform": "wechat_miniprogram",
    "scope": "payment",
    "statement": "虚拟商品交易不得引导至 App、公众号、H5、个人号、网站或安卓支付等外部或非虚拟支付渠道完成交易，所有虚拟商品支付均须通过小程序虚拟支付能力闭环完成。",
    "authority_tier": "official",
    "verified_at": "2026-08-28T00:00:00Z",
    "source_id": "WMP-OFFICIAL-OPER",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "运营规范 5.13/14.6（虚拟商品均需接入小程序虚拟支付，禁止引导外部渠道）",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  },
  {
    "rule_id": "WMP-PAY-003",
    "platform": "wechat_miniprogram",
    "scope": "payment",
    "statement": "小游戏/小程序 iOS 端虚拟支付须按运营规范完成签约机制；未完成签约前 iOS 端不得展现任何充值、商城相关的功能、页面与按钮（即使实际不可用）。",
    "authority_tier": "official",
    "verified_at": "2026-08-28T00:00:00Z",
    "source_id": "WMP-OFFICIAL-OPER",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "运营规范 3.3（小游戏 iOS 签约机制与未签约展示禁令）",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  },
  {
    "rule_id": "WMP-PRM-001",
    "platform": "wechat_miniprogram",
    "scope": "permission",
    "statement": "隐私接口的使用必须在用户隐私保护指引中如实声明，提交审核版本的隐私接口调用情况与隐私协议不一致或协议为空时，平台在提审时拦截并要求更新；涉及最新隐私接口的版本须先通过隐私声明审核方可提审。手机号、地理位置等敏感接口另需按官方文档完成对应接口的权限申请或声明。",
    "authority_tier": "official",
    "verified_at": "2026-08-27T00:00:00Z",
    "source_id": "WMP-OFFICIAL-PRIV",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "用户隐私保护指引填写指南（隐私协议与调用一致性拦截、隐私声明先审后提审）",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  },
  {
    "rule_id": "WMP-SAF-001",
    "platform": "wechat_miniprogram",
    "scope": "content_safety",
    "statement": "小程序涉及用户生成内容的，必须设置过滤违法违规信息的机制，调用内容安全检测接口（msgSecCheck 校验文本、mediaCheckAsync 校验图片/音频）校验是否含有敏感内容，或辅以人工审核做好内容把关。",
    "authority_tier": "official",
    "verified_at": "2026-08-27T00:00:00Z",
    "source_id": "WMP-OFFICIAL-OPER",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "运营规范 5.18（必须调用内容安全检测接口）、10.2（内容安全 API/人工审核把关）、5.18.1（UGC 平台反例）",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  },
  {
    "rule_id": "WMP-PRC-001",
    "platform": "wechat_miniprogram",
    "scope": "submission_process",
    "statement": "小程序须依法完成小程序备案（基于 ICP 备案体系，提交至省通信管理局审核）方可进入版本发布流程；备案号下发代表备案完成，未备案不得从事互联网信息服务。",
    "authority_tier": "official",
    "verified_at": "2026-08-27T00:00:00Z",
    "source_id": "WMP-OFFICIAL-REC",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "备案操作指引（法规引用与备案完成后进入版本发布流程）",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  },
  {
    "rule_id": "WMP-PRC-002",
    "platform": "wechat_miniprogram",
    "scope": "submission_process",
    "statement": "备案信息与小程序实际信息不一致时须及时通过平台备案管理入口完成变更或注销，确保备案信息始终与小程序实际运营信息一致。",
    "authority_tier": "official",
    "verified_at": "2026-08-27T00:00:00Z",
    "source_id": "WMP-OFFICIAL-REC",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "备案操作指引（信息变更与注销流程）",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  },
  {
    "rule_id": "WMP-BLK-001",
    "platform": "wechat_miniprogram",
    "scope": "submission_process",
    "rule_type": "blacklist",
    "statement": "严禁在提审期间通过接口动态隐藏未合规功能或开关，待过审后再行放开。",
    "prohibited_behavior": "提审版本与实际发布运营版本不一致，或通过后端接口按审核员特征返回不同内容等方式绕开、规避或对抗平台审核监管。",
    "rejection_reason": "运营规范 5.19 明令禁止提交审核版本与实际运营版本不一致及各类对抗审核手段（截屏/IP/地域/人群对抗）；违者面临下架与主体处罚。",
    "safe_alternative": "所有在线能力均如实申请对应服务类目并在代码中如实申报；功能开关仅用于安全灰度与降级，不做欺骗性过审。",
    "authority_tier": "official",
    "verified_at": "2026-08-27T00:00:00Z",
    "source_id": "WMP-OFFICIAL-OPER",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "运营规范 5.19（绕开、规避或对抗平台审核监管的行为）",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  },
  {
    "rule_id": "WMP-BLK-002",
    "platform": "wechat_miniprogram",
    "scope": "admission",
    "rule_type": "blacklist",
    "statement": "严禁借用无实际关联的第三方主体资质或伪造前置审批文件代为上架敏感类目小程序。",
    "prohibited_behavior": "借用、买卖或挂靠非实际运营方的营业执照及行政许可资质进行小程序主体认证与类目提审。",
    "rejection_reason": "运营规范 1.3/4.2 要求提交资质材料真实、合法、有效，不得关联不具有完整合法权益的产品；5.7.1 禁止个人主体提供超出开放类目范围的服务；伪造材料将被拒绝受理并承担法律责任。",
    "safe_alternative": "由实际业务运营方依法办理个体工商户或企业执照，并以真实主体向主管机关申请相关行政许可与平台认证。",
    "authority_tier": "official",
    "verified_at": "2026-08-27T00:00:00Z",
    "source_id": "WMP-OFFICIAL-OPER",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "运营规范 1.3（合法权益关联）、4.2（资质真实合法有效）、5.7.1（主体范围）",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  }
]
```
