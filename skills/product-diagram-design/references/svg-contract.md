# SVG Contract — 生成器与校验器的单一真源

> 旧版的致命弱点：生成器、校验器、validator 各自硬编码同一批魔法数字与 class 名，
> 靠「约定」耦合，没有单一真源。本文件就是那个单一真源。
> **所有人工/自动生成的 SVG 都必须遵循本契约；`scripts/qa_*.py` 直接按本契约解析。**

## 1. 整体结构

```svg
<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="AUTO"
     viewBox="0 0 1400 AUTO" font-family="...">
  <defs> 箭头 markers / 阴影滤镜 </defs>
  <style> 类样式表 </style>
  <g id="background">...</g>
  <g id="edges">  <path class="edge ..."/> ...</g>
  <g id="nodes">  <g class="node" ...>...</g> ...</g>
</svg>
```

- 画布宽度固定 1400，`X_MIN=50, X_MAX=1350`，高度自适应。
- **节点画在 `edges` 之后**（线在下、卡在上，避免线穿节点时被卡盖住视觉断点）。
- 正式展示尺寸由 IR 的 `diagram.target_surface` 决定；Deck 除宽度外有最大内容高度
  `660px` 的二维展示框。超高时应重排或拆图，不能靠继续缩小文字通过。

## 2. 节点（%g class="node"）

```svg
<g class="node" data-id="n3" data-type="task" transform="translate(0,0)">
  <rect x="150" y="200" width="220" height="54" rx="8" class="n-box"/>
  <text x="260" y="222" class="n-title" text-anchor="middle">提交工单</text>
  <text x="260" y="240" class="n-desc"  text-anchor="middle">附截图与描述</text>
</g>
```

**字段**：
- `data-id`：节点 id（对应 IR 的 node.id，供语义/布局 QA 关联）。
- `data-type`：`task | decision | start | end | event | error | rule_group`。
- 形状：矩形 `<rect>`、菱形 `<polygon>`、圆 `<circle>`。
- 文本：`<text>`，行内可换行用多个 `<text>`（title/desc）。
- 标题超出两行预算时必须显式使用省略号，禁止静默丢弃未渲染文本。

**各类型形状建议**（可参数化，但 validator 只认形状，不认具体像素）：

| type | 建议形状 |
|---|---|
| task / rule_group | `<rect>` rx=8 |
| decision | `<polygon>`（菱形，4 顶点） |
| start / end | `<rect>` rx=半高（胶囊） |
| event / error | `<circle>` |

## 3. 连线（%path class="edge"）

```svg
<path class="edge" data-kind="control" marker-end="url(#a-blue)"
      d="M 260 200 L 260 160 L 590 160 L 590 200"/>
```

**字段**：
- `data-kind`：`control | data | exception | timeout | message`。
  - control → 实线（主流程/责任流转）
  - data / message → 灰虚线（数据回传，不改变流程）
  - exception / timeout → 红/橙虚线（异常、超时、回滚）
- `d`：`M x y L x y ...` 正交折线。每一段只能水平或垂直，**禁止斜线**。
- `marker-end`：箭头。每种 data-kind 对应一个箭头 marker（颜色区分）。
- 端点为 `M` 的起点和最后 `L` 的终点，**必须落在节点锚点 ±3px 内**。

## 4. 锚点（连线端点只能在这）

- 矩形/capsule：四条边**中点**（top = (x+w/2, y)，bottom = (x+w/2, y+h)，
  left = (x, y+h/2)，right = (x+w, y+h/2)）。
- 菱形：四个**顶点**。
- 圆：圆周（圆心 ± r，容差 ±3）。
- **禁止从角落 / 边中间偏位接。**

## 5. 类命名（validator 只认这些）

```text
node    → 所有节点的 <g>
edge    → 所有连线的 <path>
```

- 节点 `<g class="node">`、连线 `<path class="edge">` 是 validator 识别元素的**唯一依据**。
- `data-type` / `data-kind` 承载语义，供语义/布局 QA。
- 不做其他隐式约定（旧版的 `l-*` / `cg` / `filter=url(#cs)` 那类机器可读但无文档的约定，全部废弃）。

## 6. 样式建议（对应 visual-system）

```css
.n-box   { fill:#FFFFFF; stroke:#C7D0DC; stroke-width:1.2; }
.n-title { fill:#1F2937; font-size:14px; font-weight:600; }
.n-desc  { fill:#374151; font-size:11.5px; }
.n-box.primary   { fill:#EAF2FF; stroke:#1D4ED8; }
.n-box.exception { fill:#FEF2F2; stroke:#DC2626; }
.edge.control    { fill:none; stroke:#1D4ED8; stroke-width:1.6; }
.edge.data       { fill:none; stroke:#94A3B8; stroke-dasharray:5 3; }
.edge.exception  { fill:none; stroke:#DC2626; stroke-dasharray:5 3; }
```

发布级 SVG 的每条 `<path class="edge">` 还应带 `data-relation-id`、`data-from` 和
`data-to`，带文字的 `<rect data-role="edge-label">` 绑定同一个
`data-relation-id`。这些属性不是装饰，供 `scripts/qa_relations.py` 做 IR↔SVG 一一
对应检查；未开启关系追踪的旧图只能按兼容模式交付。

## 7. 文本预算（文字必须按 layout-system §7 预算，validator 会查）

```
每行全宽字符上限 = (形状宽 − 24) ÷ 字号
汉字=1.0、ASCII=0.55、符号(→|·▲✓✕⏸)=1.2
标题 ≤ 12 全宽字
```

## 8. 命名一致性建议

- 文件命名：`<主题>_<图型>_<版本>.svg`（如 `退款审批_swimlane_v1.svg`）。
- 每个图配一份 `同名.ir.yaml`（Semantic IR），供语义/布局 QA 与审查。

## 9. 用脚本自检（交付前必须）

```bash
python3 scripts/check_diagram.py 图.svg --ir 图.ir.yaml --release
```

通过（exit 0）后再 render + vision QA。`--release` 会要求提供 IR，并对生产
Flowchart/Swimlane 强制 `relation_traceability: required`；缺失或 optional 都失败。
通用入口不会为 Architecture 出具发布证明，Product Capability Matrix 应走
`scripts/build_product.py --from-ir`。没有 IR 时只能使用兼容的几何局部检查，不能作为发布通过。
