# evals / rubric.md — 回归与泛化打分细则

> 配套 `regression_runner.py`（只做几何/结构硬检查）。下列**人眼或强模型维度**需审查者
> 结合渲染 PNG 逐项判定，再按 `references/scoring.md` 累計。**总分 ≥88 且无 Hard Fail 才通过。**

## 0. 一次评图流程

```text
1. 运行自动 QA：    python3 scripts/check_diagram.py <svg> --ir <ir.yaml> --release
   - geometry / semantic / layout / target-surface readability（Deck 含高度框）均 PASS → 进入人工打分
   - 发布级 Flowchart/Swimlane 必须 `relation_traceability: required`，且 Relation QA 必须 PASS；optional/缺失直接 FAIL
   - Architecture 不由通用 `check_diagram.py --release` 出具发布证明；Product Capability Matrix 走 `build_product.py --from-ir`
   - 任一 FAIL → 先修到自动门全过（Hard Fail 处理：不可用总分抵消）
2. 渲染 PNG：       python3 scripts/render_svg.py <svg> <png> --ir <ir.yaml>
3. 逐项打分（下表 8 维），记录分档与一句话理由。
4. 逐条核对 8 条 Hard Fail。
5. 汇总：总分 + 是否通过 + 优化方向。
```

## 1. 评分卡（总分 100，≥88 通过；≥82 且 <88 自动优化一轮；<82 重做 Storyboard/Layout）

| # | 维度 | 分值 | 判据 | 分档参考 |
|---|---|---:|---|---|
| 1 | Semantic correctness | 25 | Owner 对 / Decision 闭合 / 路径不缺 / Rollback 对 | 全对 25；1 处标签缺 22；1 处语义错 18；多错 ≤12 |
| 2 | Diagram type / Story | 15 | 图型选对 / Storyboard 对 / 该拆已拆 | 对且拆得对 15；图型对但拆多余 12；选错 8 |
| 3 | Primary path | 15 | 主路径一眼可寻 / 未被打断 / 未蛇形 | 主轴清晰 15；可寻但有小抖动 12；需找 8 |
| 4 | Edge / topology | 15 | 锚点正确 / 正交 / 交叉≈0 / 异常走外围 | 全正交零穿越 15；1 处标签位差 12；1 处穿越 8 |
| 5 | Visual hierarchy | 10 | 层级清晰 / 语义色克制 / 主次分明 | 优秀 10；良好 7；一般 4 |
| 6 | Density / spacing | 10 | 不挤不空 / 密度均衡 / 行距合理 | 均衡 10；局部略挤 7；明显失衡 4 |
| 7 | Typography / color | 5 | 字号可读 / 中性色主导 / badge≤3 | 达标 5；1 处偏小 4；多处 2 |
| 8 | Delivery / editability | 5 | 有可编辑源 + SVG + PNG + IR | 齐 5；缺 PNG 4；缺 IR 2 |

## 2. Hard Fail（任一即本轮 0 分，必须先修复再评）

```text
1. Owner 错        节点放错 lane / 责任归错
2. 业务路径缺失     漏关键动作/分支
3. Decision 断路    判断出边不闭合 / 无终态
4. Rollback 错      回滚目标错 / 触发者错
5. Edge 穿 Node     连线穿过无关节点
6. 文字溢出         文本超出卡片或预算
7. 目标尺寸不可读    缩放后字号 <11pt、太挤或超出目标 surface 二维展示框
8. BPMN strict 错误 符号误用
```

## 3. 记录模板（每 case 一份）

```markdown
## <case_id> · <图型> · <场景一句话>
- 自动 QA：geometry □ PASS □ FAIL / semantic □ PASS □ FAIL / layout □ PASS □ FAIL /
  surface □ PASS □ FAIL / relation（若 required；含节点标题和边标签内容）□ PASS □ FAIL
- 主观打分：
  - Semantic(25)=__  理由：____
  - Type/Story(15)=__  理由：____
  - Primary path(15)=__  理由：____
  - Edge/topology(15)=__  理由：____
  - Visual hierarchy(10)=__  理由：____
  - Density/spacing(10)=__  理由：____
  - Typography/color(5)=__  理由：____
  - Delivery(5)=__  理由：____
- 总分 = __
- Hard Fail：□ 无 □ 有（____）
- 结论：□ 通过(≥88) □ 优化一轮(≥82) □ 重做(<82)
```

## 4. 用例清单

| case | 图型 | 场景 | 关键纪律 |
|---|---|---|---|
| u01_moderation | flowchart | 内容审核 | 异常走外围、接口超时降级 |
| u02_ingest | flowchart | RAG 入库 | 循环回切、外部服务失败出口 |
| u03_refund | flowchart | 退款回滚 | rollback 命名与目标 |
| u04_tools | swimlane | Tool Calling | 跨泳道 handoff、失败走廊 |
| u05_procure | flowchart | 采购 | rule_group 规则集收敛 |

> 每个 case 的详细背景见 `evals/cases/*.yaml`。
