# Renderer Selection

**Renderer = 目标 × 复杂度 × 保真度 × 可编辑性。** 不是"泳道就该用 PlantUML"。

## 1. 决策表

| 使用场景 | Renderer | 理由 |
|---|---|---|
| 正式作品集 / PRD / PPT | **SVG / HTML-SVG / Draw.io** | 高保真、可编辑、可缩放 |
| 工程 Activity / Sequence | PlantUML | 文本建模快、版本友好 |
| README / Markdown | Mermaid + ELK | 内嵌渲染、零工具链 |
| Workshop 草图 | Excalidraw | 手绘感、快速协作 |

## 2. 选择维度

```text
- 目标 (surface): 交付给谁看？决定保真度优先级。
- 复杂度: 复杂图选可控布局的 renderer（SVG 手排 / Draw.io），
          简单图可 Mermaid。
- 保真度: 需要精确间距/排版 → SVG 手排；够用即可 → Mermaid。
- 可编辑性: 交付后对方要改 → Draw.io / 保留 .svg。
```

## 3. 关键提醒

- **默认偏 SVG/HTML-SVG**：它是本 Skill 几何契约（锚点/正交/预算）能精确保证的格式，
  且天然可编辑、可缩放到目标尺寸。
- PlantUML / Mermaid 由文本生成，**排版往往不可控** → 用于"结构建模"或"简单图"，复杂图
  不做保真保证就硬交付 = 不合格。
- 无论 renderer，交付都必须**渲染成真实 PNG 做视觉 QA**，且给出可编辑源。

## 4. 交付组合

```text
正式交付:
  - 可编辑源 (svg / drawio / html)
  - 渲染 PNG（目标尺寸）
  - IR yaml
```

## 5. 视觉 QA 对 renderer 的要求

- Mermaid：检查布局是否被引擎搞乱（交叉/串行错序），乱了就换 SVG 手排。
- SVG：检查锚点/正交/溢出/文本预算（跑 scripts/qa_*.py）。
- 所有 renderer：渲染 PNG 后目检（Visual QA），不做假。
