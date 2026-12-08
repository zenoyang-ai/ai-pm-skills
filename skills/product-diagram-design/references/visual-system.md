# Visual System — 默认视觉基线

目标：**专业的克制**。80%~90% 中性色 + 少量语义色。不做满屏彩色节点。

## 1. 色板

```yaml
canvas:     "#FAFAFB"   # 极浅灰
node:       "#FFFFFF"   # 白
border:     "#C7D0DC"   # 低对比灰（保证白底下仍能看清节点边界）
text:       "#1F2937"   # 深灰蓝（主文字）
muted:      "#374151"   # 深灰（小字号/浅色语义底上的次要文字）

# 语义色（只用于状态/强调，不做大面积填充）
blue:      {solid: "#1D4ED8", bg: "#EAF2FF", text: "#1D4ED8"}   # primary / 主路径
green:     {solid: "#16A34A", bg: "#F0FDF4", text: "#15803D"}   # success / pass
amber:     {solid: "#D97706", bg: "#FFFBEB", text: "#B45309"}   # human gate / attention
red:       {solid: "#DC2626", bg: "#FEF2F2", text: "#B91C1C"}   # failure / block
gray:      {solid: "#64748B", bg: "#EEF2F7", text: "#334155"}   # context / system
```

- 语义色**永远**带浅色底 + 深色描边/文字（浅底让大面色块不刺眼）。
- 主路径可整体用 blue 强调，异常/失败用 red，人工介入用 amber —— **但都只用在关键节点**。

## 2. 字体

```text
font-family: -apple-system, "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif
```

层级 ≤5 档：

| 档 | 字号(逻辑) | 用途 |
|---|---|---|
| T0 | 20–22 | 标题 / 主标题 |
| T1 | 14 | 节点主标题 |
| T2 | 11.5–12 | 节点描述 / lane 标题 |
| T3 | 10.5 | 边标签 / 辅助 |
| T4 | 10 | 注释（尽量少用） |

缩放后正文 ≥ 11pt 可读。**禁止**为了塞内容把 T1 变 10px。

## 3. 边框 / 圆角 / 阴影

- 边框：1–1.5px 低对比（`border` 色或语义色）。
- 圆角：task rx=8；胶囊 rx=半高；decision 菱形。
- 阴影：单一极浅投影（`rgba(15,23,42,0.06)`），全图统一，避免每个节点一个重影。

## 4. 节点填充

```
默认: 白底 + 灰边框
语义强调: 该语义的浅底 (blue.bg / green.bg / amber.bg / red.bg) + 同色描边
主路径动作: 可整组 blue.bg
异常/失败: red.bg
悬停类(如有): amber.bg
```

**不要**：随机给每个节点不同颜色。

## 5. Legend 默认关闭

```
legend: off   （默认）
```

仅当满足以下**任一**才开启：

- ≥3 种非标准线型（控制/数据/异常都出现）；
- 有特殊 icon（timer / human gate / error 等不直观的符号）；
- BPMN strict；
- 行业专用 notation（用户要求）。

**图不用 Legend 也能看懂时，不要显示。** 这是旧图"Legend 太大"负例的直接对策。

## 6. Badge 预算

- 一张图 **badge 类别 ≤3**。
- 冗余判定：如果 lane 已叫"确定性规则引擎"，节点上再贴"规则"就是冗余。
- 常见可用 badge：`⏸ 等待`、`→ 转人工`、`成功`、`回滚`、`超时`。选 ≤3。
- 状态机标注层只在确定需要时叠加（见 type-swimlane）。

## 7. "去 AI 味"措辞

- 图上文字用**具体业务词**，不用营销/包装词（"赋能""闭环""抓手""拉通"→ 改写）。
- 标题 = 动词+宾语；描述 = 补语。不带感叹号、不带口号。

## 8. 排版红线

- 所有文字不越节点/标签包围盒（文本预算见 layout-system §7）。
- 字重：标题 600，描述 400；不要满图加粗。
- 中文不斜体（中西文混排时英文可用斜体，中文保持正体）。
