# Negative 01 — 阶段 4 决策与风控（旧图）

`before/` 是旧实现；`after/` 是用本 Skill 重画后的正确版本。

## FAIL
- 图型选错：把**单一 Owner 的规则判断链**画成了三泳道（一线运营 / Agent / 确定性计算层）。
- 规则没有折叠：R1→R2→R3→R4→R5 五道检查被逐一画成连线链，视觉噪音大。
- 密度失衡：右侧规则列被 R1..R5 撑满，左侧几乎空。
- Legend 过大：为一张单 Owner 流程图配了大图例。

## WHY
- 本质是一段"同 Owner、同输入、同输出"的规则链 → 应聚合进 **Rule Group**，而不是拆成多条 Lane。
- 三条 Lane 里只有"确定性计算层"真正在执行判断，其余两 Lane 基本空转 → 不是真泳道。
- 用图例解释了所有符号，其实这张图不看图例也懂 → 违反"Legend 默认关闭"。

## FIX（本 Skill 如何解决）
- **Router 纠偏**：单 Owner 规则判断 → `Flowchart + Rule Group`，不是泳道（见 diagram-routing）。
- **规则聚合**：R1..R5（保本 / 竞品 / 方向 / 频控 / 幅度）聚合成一个 `调价风控规则集` 节点
  + 单一出口 `全部通过?`（见 type-flowchart §4、layout-system §9）。
- **决策闭合**：`归因结论类型?`（断货 / 价格问题 / 无异常）三个带条件出口，
  断货→补货建议、无异常→排查完成、价格问题→调价风控；全收敛到显式终态。
- **Legend 关闭**：控制流 / 数据 / 异常三类线型 + 少数状态，不配大图例。

## 验收
`check_diagram.py after/after_neg01.svg --ir after/after_neg01.ir.yaml` → 三层 PASS。
