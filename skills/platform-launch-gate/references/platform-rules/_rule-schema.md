# 平台规则 Schema 规范 (JSON Only)

本规范定义卫星 Skill `platform-launch-gate` 中所有平台规则文件的机器解析结构。规则块仅支持标准 Markdown 围栏内嵌 ```` ```json ```` 格式，使用标准 JSON 数组包裹规则对象，确保离线零第三方依赖解析。

---

## 字段规范

### 1. 通用规则必填字段

| 字段名 | 类型 | 允许取值 / 约束 | 说明 |
|---|---|---|---|
| `rule_id` | string | 稳定 ID（如 `WMP-ADM-001`） | 全局唯一规则标识 |
| `platform` | string | `wechat_miniprogram` 等 | 目标平台标识 |
| `scope` | string | `admission` \| `category` \| `payment` \| `permission` \| `content_safety` \| `submission_process` | 适用范围枚举 |
| `statement` | string | 非空陈述文本 | 规则要点与约束说明 |
| `authority_tier` | string | `official` \| `tutorial` \| `unverified` | 权威等级枚举 |
| `effective_date` / `verified_at` | string | ISO 8601 格式字符串（`YYYY-MM-DD` 或 `YYYY-MM-DDTHH:MM:SSZ`） | 二者至少存在其一 |
| `source_id` | string | 外键，必须存在于 `sources/source-registry.json` | 来源标识 |
| `claim_support_status` | string | `verified` \| `unverified` | claim 级证据状态：statement 是否已对照 source_id 指向的官方页面**原文**完成人工核对（URL 200 不等于内容支持） |
| `freshness_policy` | string | `check_before_use_30d` | 时效策略 |
| `verify_before_submission` | boolean | `true` | 提审前强制核验标识 |

### 2. Claim 级证据字段（`claim_support_status = "verified"` 时强制）

| 字段名 | 约束 | 说明 |
|---|---|---|
| `claim_verified_at` | 必填，ISO 8601 | 人工对照官方原文完成核对的日期 |
| `support_locator` | 必填非空 | 官方页内**具体章节号/标题/锚点**（如「运营规范 5.19」），不是仅域名级 URL |

Gate 2 判定规则：一条规则只有同时满足 `authority_tier=official` **且** `claim_support_status=verified` 才能作为 Gate 2 提审就绪的 official evidence；`claim_support_status=unverified` 是合法状态（允许诚实未核），但对应 release-critical 检查项不得 Ready。

### 2b. 来源政策状态与 supersession（`sources/source-registry.json`）

官方来源之间会互相取代（新政策覆盖旧条款，旧页面仍可访问）。每个 official 源应声明 `policy_status`：

| 字段 | 取值 | 含义 |
|---|---|---|
| `policy_status` | `current` \| `superseded` \| `unresolved`（official 源缺省视为 `unresolved`） | 该来源当前是否为有效政策 |
| `superseded_by` | `source_id`（superseded 时必填，须指向 registry 内存在的源） | 取代本来源的新来源 |
| `effective_from` | ISO 8601 日期（可选） | 当前政策生效日期 |

校验器强制行为：**引用 `superseded` 来源的规则直接 fail**（错误信息点名继承者）；`superseded` 源未声明有效 `superseded_by` 视为 registry 配置非法；`current`/`unresolved` 的 official 源可正常支撑规则。claim 支持性（statement 是否被页面原文支持）与政策时效性（该页面条款今天是否仍有效）是两个独立证据轴，后者由本机制承担。回归测试：test_13（superseded 引用必须失败 / current 引用通过）、test_14（悬空 superseded_by 必须失败）。

**Official source + verified claim 联合约束**：official 源仅当 `policy_status=current` 时可支撑 `claim_support_status=verified` 的规则；`policy_status=unresolved`（尚未确认时效性）或 `superseded` 的 official 源，对应规则的 claim 最多为 `unverified`，release-critical 检查项不得 Ready。回归测试：test_15（official + unresolved + verified → fail）。

### 3. 黑名单规则附加字段 (`rule_type: "blacklist"`)

当规则声明 `rule_type: "blacklist"` 时，以下四个字段缺一不可（否则校验器直接 fail）：
1. `rule_type`: 固定取值 `"blacklist"`
2. `prohibited_behavior`: 明令禁止的违规行为描述
3. `rejection_reason`: 平台拒绝/封禁的具体理由与法规风险
4. `safe_alternative`: 合规的安全替代方案

---

## Provider Snapshot Hash

校验器输出三个确定性 SHA-256 哈希：

| 字段 | 覆盖内容 | 用途 |
|---|---|---|
| `rule_pack_hash` | 所有规则 `.md` 文件（按文件名排序，跳过 `_` 前缀） | 独立追踪规则文本变化 |
| `source_registry_hash` | `source-registry.json` 单独 | 独立追踪来源注册表变化 |
| `provider_snapshot_hash` | 规则文件 + 来源注册表（组合） | 主 Skill Gate 产物 binding 的 recheck 比较值 |

三个哈希的关系：`provider_snapshot_hash` 覆盖 `rule_pack_hash` + `source_registry_hash` 的全部内容。主 Skill recheck 时只需比较 `provider_snapshot_hash`；调试或增量审计时可分别比对另外两个细粒度哈希。回归用例：`test_12_provider_snapshot_hash_covers_registry_and_rules`（验证 registry 变更和 rule 变更分别改变 `provider_snapshot_hash`，以及 `rule_pack_hash` 只随规则文件变化、`source_registry_hash` 只随 registry 变化）。

---

## 示例规则块

```json
[
  {
    "rule_id": "WMP-ADM-001",
    "platform": "wechat_miniprogram",
    "scope": "admission",
    "statement": "个人主体小程序的可用类目以官方类目库白名单为准，不含社交/电商平台/医疗/金融等类目。",
    "authority_tier": "official",
    "verified_at": "2026-08-27T00:00:00Z",
    "source_id": "WMP-OFFICIAL-CAT",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "服务类目页「个人主体」类目白名单",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  },
  {
    "rule_id": "WMP-BLK-001",
    "platform": "wechat_miniprogram",
    "scope": "submission_process",
    "rule_type": "blacklist",
    "statement": "严禁在提审期间通过接口动态隐藏未合规功能或开关，待过审后再行放开。",
    "prohibited_behavior": "提审版本与线上实际运行版本不一致，通过后端开关规避平台功能审核。",
    "rejection_reason": "平台明令打击的审核规避行为（运营规范 5.19），存在封禁接口、下架小程序及主体信用降级处罚风险。",
    "safe_alternative": "所有在线能力均如实申请对应服务类目并在代码中如实申报；功能开关仅用于安全灰度与降级，不做欺骗性过审。",
    "authority_tier": "official",
    "verified_at": "2026-08-27T00:00:00Z",
    "source_id": "WMP-OFFICIAL-OPER",
    "claim_support_status": "verified",
    "claim_verified_at": "2026-08-28T00:00:00Z",
    "support_locator": "运营规范 5.19",
    "freshness_policy": "check_before_use_30d",
    "verify_before_submission": true
  }
]
```
