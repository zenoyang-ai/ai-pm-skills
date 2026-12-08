# Diagram Routing — 先选对图型

**核心问题永远是**：*这张图最希望读者理解什么？* —— 不是"这个材料里有流程词"，也**不是"材料里有没有 Agent/Tool/Data"**。

> 结构类（`diagram.type: architecture`）的下级路由唯一看**读者想理解的问题**，绝不看材料里是否出现 Agent/RAG/Tool/数据。
> 你自己的 Product Capability Matrix（PG01）里照样有 Agent 编排、模型、RAG、数据、外部系统——它该画的仍是 `capability_matrix`（产品有哪些能力层/域），而不是 `dependency_graph`。

## 1. 主路由表

| 读者最想理解 | 图型 | 判据 |
|---|---|---|
| 一件事怎么一步步完成 | **Flowchart** | 单线执行序 + 判断分叉；责任交接不关键 |
| 谁负责什么、在哪里交接 | **Swimlane** | 至少两个真实 Owner/Lane，且责任边界或跨 Owner 关系是核心（通常有至少一个有意义交接） |
| 产品有哪些能力层 / 能力域 | **Product Capability Matrix**（`capability_matrix`） | 分层能力总览：大层容器 × 能力域 × 能力卡 × 右侧治理 Rail |
| 模块 / Agent / Tool / Data 之间谁调用谁 | **Dependency Graph**（`dependency_graph`） | 依赖/调用链、谁依赖谁 |
| 系统边界与接口 | **System Boundary**（`system_boundary`） | 边界盒、接口、系统间交互 |
| 系统调用顺序 | Sequence | 跨系统消息时序 |
| 一个对象如何改变状态 | State | 状态集合 + 转移 |
| 数据从哪里到哪里 | Data Flow | 数据流转/存储 |
| 正式企业流程 / Event | BPMN strict | 用户明确要 BPMN 2.0 |

## 2. 路由决策树（简化）

```
业务材料
 ├─ 是"这件事怎么做"（过程）?
 │    ├─ 至少两个真实 Owner/Lane，且责任边界是核心? → Swimlane
 │    └─ 单一 Owner 或责任边界无增量?              → Flowchart
 ├─ 是"由什么组成 / 谁依赖谁"（结构）?
 │    ├─ 读者想理解"产品有哪些能力层/能力域"     → capability_matrix（Product Capability Matrix）
 │    ├─ 读者想理解"模块/Agent/Tool/Data 谁调用谁" → dependency_graph
 │    └─ 读者想看清"系统边界与接口"             → system_boundary
 │    注：结构路由不看材料里有没有 Agent/RAG/Tool/Data —— 看的是读者到底想问哪种结构问题。
 ├─ 是"调用顺序"（时序）?             → Sequence
 ├─ 是"对象状态变化"?                 → State
 └─ 是"数据流转"?                     → Data Flow
```

## 2a. 三种结构图到底是哪个

| presentation_grammar | 回答的问题 | 上游（承接） | 反例（别画成） |
|---|---|---|---|
| `capability_matrix` | 产品有哪些能力层/能力域/治理规则 | 产品 Overview | 技术依赖线（`dependency_edges` 必须 = 0） |
| `dependency_graph` | 谁依赖谁、调用谁 | 技术 Drill-down | 分层能力总览 |
| `system_boundary` | 边界与接口 | 多方系统架构 | 满屏点线依赖图 |

> 承接关系：**产品 Overview（`capability_matrix`）说"有哪些能力"；技术 Drill-down（`dependency_graph`/`system_boundary`）才说"谁调谁"** —— 二者互为上下游，不是互斥替代，且后者是 experimental 基线。

## 3. 反规则（防"为专业而泳道"）

- 看到"流程"两个字，**不自动**画泳道。
- **泳道图前提**：至少两个真实 Owner/Lane，且责任边界、跨 Owner 关系或交接是核心阅读信息。
  通常至少有一个有意义的跨 Lane 关系，但不以固定 handoff 数量作为硬门槛。
- 单一 Owner 的规则链 → **Flowchart + 规则组**，不是泳道。
- "阶段 4 决策与风控"这类自审、自测、自控逻辑 → **Flowchart + Rule Group**（不是三泳道）。
- 在**过程类**里拿不准 Flowchart vs Swimlane 时，**默认 Flowchart**（容错最高）。
  这仅作用于过程类二选一；结构类是 capability_matrix / dependency_graph / system_boundary 三选一，不存在"默认 Flowchart"。否则容易把模糊的结构问题误读成流程图。

## 4. 有效交接判定

一个 edge 是"有效 Handoff"，需满足：

1. from 与 to 的 Owner 不同；
2. 责任确实转移（如 用户提交 → 系统处理）；不是只"传个数据"；
3. 标签能写明"交给谁 / 交什么 / 凭什么" 至少 2 项。

若一批动作本质是**同一个 Owner 内部的多个子步骤**，它们不是交接，不要拆成多泳道。

## 5. 输出

路由结果写入 IR：`diagram.type` + 一行 `rationale`（为什么是这个图型）。
输出 rationale 能逼自己在动手前想清楚，也方便审查。
