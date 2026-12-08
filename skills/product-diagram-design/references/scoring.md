# Scoring & 验收门槛

用于 Golden 回归 + Unseen 打分。**总 100 分，≥88 且无 Hard Fail 才通过。**

## 1. 评分卡

| 维度 | 分值 | 判据 |
|---|---:|---|
| Semantic correctness | 25 | Owner 对、Decision 闭合、路径不缺、Rollback 对 |
| Diagram type / Story | 15 | 图型选对、Storyboard 对、该拆已拆 |
| Primary path | 15 | 主路径一眼可寻、未被打断、未蛇形 |
| Edge / topology | 15 | 锚点正确、正交、交叉≈0、异常走外围 |
| Visual hierarchy | 10 | 层级清晰、语义色克制、主次分明 |
| Density / spacing | 10 | 不挤不空、密度均衡、行距合理 |
| Typography / color | 5 | 字号可读、中性色主导、badge≤3 |
| Delivery / editability | 5 | 有可编辑源 + SVG + PNG + IR |

**通过线**：`≥ 88`。
- 87 及以下但 ≥82：自动优化一轮。
- <82：重新 Storyboard / Layout（不许微调坐标）。

## 2. Hard Fail（任何一条即失败，不可用总分抵消）

```text
1. Owner 错              （节点放错 lane / 责任归错）
2. 业务路径缺失           （漏了关键动作/分支）
3. Decision 断路          （判断出边不闭合 / 无终态）
4. Rollback 错            （回滚目标错 / 触发者错）
5. Edge 穿 Node           （连线穿过无关节点）
6. 文字溢出               （文本超出卡片或预算）
7. 目标尺寸不可读          （缩放后字号 <11pt 或太挤）
8. BPMN strict 语义错误    （符号误用）
```

Hard Fail 出现 → **本轮 0 分，必须修复或重做再评**。

## 2a. 规则等级

为避免把工程门禁、启发式提示和人眼判断混在一起，所有规则按下面三类记录：

- **HARD**：违反即阻断发布，例如 Owner/Lane 错、业务路径断裂、连线穿节点、锚点错误、
  标签遮挡关键箭头或错误的人工接管归属。
- **SOFT**：质量警告，不单独阻断，例如折点略多、走廊不是几何最短、局部留白不均；需要结合
  语义和视觉结果判断，不能把“越少越好”变成“一律禁止”。
- **VISUAL**：必须在目标尺寸 PNG 上由人或视觉模型确认，例如实际可读性、主次线层级、扇出/汇入
  是否易跟读。机器 QA 通过不等于 VISUAL 通过。

报告还应标明每条 HARD 规则是 `machine` 还是 `review` 发现；未完成 VISUAL 复核时，发布回执
只能是 `visual_review: pending`。

## 3. 打分流程

```text
1. 读该图 IR + SVG（+ 渲染 PNG 目检）。
2. 按 8 维度逐项打分，记分档与一句话理由。
3. 检查 8 条 Hard Fail。
4. 汇总：总分 + 是否通过 + 优化方向。
```

评分器可用 `evals/regression_runner.py` 辅助逐项记录，但**语义/故事/主路径/层级等
需要人眼或强模型判断**，脚本只做几何/结构硬检查。

## 4. 回归 / 未见泛化

- 每轮对 **Golden（正例）** 回归：不能退化。
- 对 **Unseen（未见）** 用例打分：≥88 且无 Hard Fail 才算泛化过关。
- 用例清单见 `evals/cases/`。
