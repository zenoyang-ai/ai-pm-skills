# Storyboard & Splitting — 这一张图展示哪些事实

Semantic IR 回答"业务事实**是什么**"；**Storyboard 回答"这一张图展示哪些事实"**。
这是本 Skill 与"把所有信息塞进一张图"的旧能力最核心的区别。

## 1. 先做 Complexity / Split Gate

```
complexity =
  nodes
  + 1.5 × decisions
  + 1.5 × cross_lane_handoffs
  + 2   × backward_edges
  + 2.5 × exception_branches
  + 3   × rollback_loops

≤18        → 单图
19–25      → 必须 review 是否拆图（倾向拆）
>25        → 默认 Overview + Detail 分拆
```

- Gate 是**决策信号**，不是绝对真理；但 >25 必须拆，不能用"我要全景"硬扛。
- 若拆了，`diagram.set` 字段记录图集（figure0/1/2…）。

## 2. 拆图模板（每张图只做一件事）

```
Figure 0  Overview
	目的: 全貌与阶段流
	每阶段只留 1~2 个关键动作（primary）
	阶段节点标注 "→ 见详图 x"

Figure A  阶段子链路（第一组相关阶段）
	目的: 该子链路完整动作 + 条件 + 异常

Figure B  阶段子链路（第二组相关阶段）
	…

Figure C  其余
```

**拆分依据（哪些阶段放一起）**：业务耦合（共享输入/输出、同一 Owner、同一数据流）。

## 3. 经典负例 → 正确拆法

### 七阶段全景（旧负例）
> 7 Stage × 4 Lane × 所有异常路径 硬塞一张。
> **正确**：Figure 0 全景 Overview（每阶段 1~2 个关键动作）
> ＋ Figure A 需求→数据→计算 ＋ Figure B 决策→风控→人工审批 ＋ Figure C 执行→回读→回滚→归档。

### 阶段 4 决策与风控（旧负例）
> 明明是一个 Owner 内的规则判断链，却画成三泳道 → 错图型（应 Flowchart + Rule Group）。
> **正确**：Flowchart，R1…R5 聚合为"规则集"节点 + 单一出口判断。

## 4. 单图容量参考

- 单图节点（含决策/起止）**≤ 25**（overview ≤ 20）。
- 超过 → 走 Gate 拆图。
- 泳道 3–6 条；超过 6–7 条 → 先检查是否该拆。

## 5. 拆图的元信息

每个 figure 记录：
```yaml
narrative:  # 这一张图讲什么（一句）
from_ir:    # 它覆盖 IR 里哪些 node/edge id
ref_to:     # 关联的 overview/detail 交叉引用
```

## 6. 规则：宁可拆，不可塞

- 一张图塞不下 → **拆图或删信息**，**绝不优先缩字号**。
- 两轮视觉优化仍丑 → 回这里重新 Storyboard / 拆图，**不要继续微调坐标**。
