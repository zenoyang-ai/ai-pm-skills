# Type — Swimlane（泳道图）

面向：**谁负责什么、在哪里交接**。至少需要两个真实 Owner/Lane，且责任边界或跨 Lane 关系是
读者要理解的核心信息；通常至少有一个有意义的跨 Lane 关系，但不以固定 handoff 数量作为硬门槛
（见 diagram-routing）。

## 1. 核心原则

> **Lane = 责任 Owner，不是为了好看分列。**

- 一条 lane = 一个 Owner（角色/系统/部门）。
- Action 必须放在真正执行者的 lane。
- Handoff 必须代表**真实责任转移**。

泳道的具体端口、分支、回传、标签和视觉收口规则见
`references/swimlane-routing.md`。本文件负责“什么时候用泳道、Owner 如何归属”；
专项路由文件负责“已经决定用泳道后，怎样把关系画清楚”。

默认 Owner Header 的标题和副标题都以泳道中心对齐；除非有明确的阅读顺序理由，
不要把角色文字贴在左侧，造成不同泳道的视觉基线不一致。

## 2. Lane 纪律

**禁止：**
- 为了布局把节点放错 lane；
- 节点横跨两个 lane；
- 主路径不断左右蛇形；
- Exception 从图中心穿过去；
- 为了每条 lane 平均而人为复制步骤。

**推荐：**
- **3–6 条 lane**；超过 6–7 条先检查是否拆图。
- lane 不强制等宽，可按密度动态分配（如 1.0 / 1.2 / 1.4 权重）。
- 空 lane（无主路径节点的 lane）要么删掉，要么明确是"注释/上下文"。

## 3. 布局

```text
纵向:  阶段带（可选）横向分组
横向:  lane 从上到下：读者起点（如 用户/前端）放最上或最下，按责任流排

中心走廊: 每个 lane 内部的主线尽量竖直，跨 lane 走短的水平 Handoff
```

- 主路径优先布；次级/异常走 lane 内或外侧耳叉。
- 每个 lane 顶部有 42px 头部（Owner 名称 + 一句职责；数值来自 `diagram-contract.yaml.lane.header_height`，视觉主入口为 `svgkit.add_swimlane()`）。

### 5-a. Lane Visual Container（RC3/RC4 收口，机器由 `add_swimlane` + `qa_layout.lane_inner_padding` 强制）

- 每个 Owner 必须是一个**完整、连贯、可辨认的 Lane Panel**：淡底色 + 1px 完整边框 + Owner Header（独立白底）+ Header 底部分割线（数值 `diagram-contract.yaml.lane.border_width/header_height`）。
- 节点不仅要"不越出 Lane"，还要**明显待在 Lane 内部**：距 Lane 四边 `inner_padding ≥ 24px`，且顶边落在 Header 之下并与 Header 保持 `header_gap ≥ 20px`（任一违规 → Layout(lane-pad) Hard-Fail）。
- 相邻 Lane 的 `gutter`、Lane 内部 `header_gap` 是**视觉 Style Recommendation**（美学指导），不做 Hard-Fail——泳道完全可以共享边界，不必强制留缝。

## 4. Handoff（跨 lane 连线）

- 只有真实责任转移的跨 lane 边才标记/称为 Handoff；单纯数据传递不自动算交接。
- 对标记为 Handoff 的边，标签至少写明 **"交给谁 / 交什么 / 凭什么" 中的 2 项**。
- 若只有一个 Owner，或跨 Lane 关系对读者没有增量，再回 Router 评估是否应改用 Flowchart。

## 5. 阶段带（Phase Band，可选）

- 顶部横向色带把流程切成阶段（如"触发 / 审批 / 执行 / 归档"）。
- 每阶段带底部写一句**阶段目标**。
- 互斥分支（如"不同审批通道"）用阶段带或水平错位分隔，**避免同轴无间隔堆叠**（防"顺序错觉"）。

## 6. 状态机叠加层（可选，仅当确实需要）

- 等待点加 `⏸` 徽标（右上方）；
- 终态加小号终态字；
- Timer 用双圆（r≈13 + 指针），**不是菱形**；
- 需要时用 `⏸ 人工介入` 中断标记。
- **徽标类别 ≤3**。别把泳道图变成徽标墙。

## 7. Lane 计数与拆图

- 3–6 lane 最佳。
- lane 太多 → 先考虑拆成"子流程详图"而非硬塞。
- 复杂度遵循 storyboard Gate。

## 8. 图型选择自检

- 如果我拆掉泳道，把每个 Owner 上下叠成单一纵线也不损失信息 → **这不是真泳道**，用 Flowchart。
