# Notation Policy — Editorial Product vs BPMN strict

旧图最大的问题之一：把"产品语义图形"当成 BPMN 标准符号宣传。这里把两套**分隔开**。

## 1. 两种模式

```yaml
notation_mode:
  editorial_product   # 默认
  bpmn_strict         # 仅用户明确要求 BPMN 2.0 标准
```

## 2. editorial_product（默认）

面向 PRD / 面试 / 作品集 / 方案。**使用产品语义图形**：

| 符号 | 用途 |
|---|---|
| 圆角矩形 | 动作 |
| 菱形 | 判断 |
| 胶囊 | 起止 |
| 双圆 `r≈13` + 指针 | Timer / 定时等待 |
| 圆 `r≈11` red | Error / 失败 |
| `⏸` 徽标 | 等待 / 人工介入 |
| `→ 转人工` | Human Gate |

**重要**：`editorial_product` 模式**不得声称**这些是 BPMN 2.0 标准符号。它们是"产品语义图形"，
一眼能懂即可。

## 3. bpmn_strict（仅显式要求）

用户明确说"BPMN / BPMN 2.0 / 标准 BPMN"时才进入。**严格使用 BPMN 2.0**：

| BPMN 元素 | 符号 |
|---|---|
| Start Event | 细圆环 |
| End Event | 粗圆环 |
| Intermediate / Timer Event | 双圆环（定时事件带钟面） |
| Task | 圆角矩形 |
| Gateway (exclusive) | 菱形 `X` (或空，XOR) |
| Gateway (parallel) | 菱形 `+` |
| Boundary Event | 附着在 Task 边界的圆环 |
| Pool / Lane | 泳道 |
| Sequence Flow | 实线箭头 |
| Message Flow | 虚线圆点箭头（跨 Pool） |
| Data Object / Store | 标准数据图标 |

- BPMN strict 下：**图例强制**（事件/网关/边界事件等需图例）。
- BPMN 语义错误是 **Hard Fail**（如把事件当任务、网关出口不闭合）。

## 4. 判定

- 用户说"泳道图 / 流程图 / 架构图" → **editorial_product**。
- 用户说"BPMN / 标准流程建模 / 流程引擎流程" → 可问一句是否要严格 BPMN；默认 editorial。
- 一旦选择 bpmn_strict，整张图符号必须自洽（不能半 BPMN 半产品图形）。
