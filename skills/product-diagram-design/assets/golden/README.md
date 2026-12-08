# Golden Samples（正例）

这两张图是 `product-diagram-design` 的**示范基线**：它们演示了 Skill 想要的所有视觉/结构
纪律，并且通过几何、语义、布局和目标尺寸可读性自动 QA；未声明关系追踪的旧样本按兼容模式处理。

| 文件 | 图型 | 演示的关键纪律 |
|---|---|---|
| `golden01_swimlane.svg/.png/.ir.yaml` | 泳道图 | 责任 Lane、跨 Lane Handoff、Happy Path 脊柱、数据回传走底部走廊、严格关系追踪 |
| `golden02_duallink.svg/.png/.ir.yaml` | 流程图 | 双链路分流、低置信异常走外围、单起点单终点收敛 |

## Golden 01 — 泳道图（跨境运营 Agent 报价）

**Why golden**：
- **4 条责任 Lane**（用户 / 运营 Agent / 确定性引擎 / 数据服务），每条有 Owner + 一句职责。
- **Happy Path 脊柱**：a1→a2→a3→a4 在 Agent Lane 内竖直贯通，不蛇形。
- **跨 Lane Handoff 语义明确**：`是 → 交规则引擎`、`规则结果`、`提交需求`，标签写清交给谁/交什么。
- **数据回传（data 虚线）走底部走廊**，不横切主路径。
- **决策闭合**：`需调价？` 是 → 规则引擎试算 → 回生成方案；否 → 直接生成方案；都收敛到 `方案完成`。
- **语义色克制**：仅主路径用蓝浅底强调，其余中性，Legend 关闭。

## Golden 02 — 流程图（RAG + SQL 双链路客服）

**Why golden**：
- **双链路分叉清晰**：`问题类型？` 分流到左侧 RAG 链路、右侧 SQL 链路。
- **两列竖向主干**，信息不互相挤压。
- **低置信异常走外围**：从 RAG 侧引出 `低置信 → 转人工` 异常支路，不打断主流程。
- **单起点单终点收敛**：两条链路最终汇入 `答复用户`。
- **双路径是合法布局** —— 它演示了"双列不是蛇形"的边界案例。

## 验证方式

```bash
# 几何 + 语义 + 布局 + 目标尺寸可读性自动 QA
cd <skill 根目录>
python3 scripts/check_diagram.py assets/golden/golden01_swimlane.svg --ir assets/golden/golden01_swimlane.ir.yaml --release
python3 scripts/check_diagram.py assets/golden/golden02_duallink.svg  --ir assets/golden/golden02_duallink.ir.yaml
# → 自动门均 PASS；golden01 同时执行 Relation QA

# 渲染（目标显示尺寸从 IR.diagram.target_surface 读取）
python3 scripts/render_svg.py assets/golden/golden01_swimlane.svg assets/golden/golden01_swimlane.full.png --ir assets/golden/golden01_swimlane.ir.yaml
```

> 说明：golden01 因是直观泳道图，人眼阅读顺序即 Lane 顺序；PNG 已在 `assets/golden/`。
