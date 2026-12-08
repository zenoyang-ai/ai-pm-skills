# Negative 03 — 七阶段端到端全景（旧图）

`before/` 是旧实现（1400×1560 的单张全景网格）；`after/` 是用本 Skill 重画后的**拆图**结果：
一张 Overview + 指向详图 A / 详图 B（详图 A = neg-01 的 after，详图 B = neg-02 的 after）。

## FAIL
- **Overview 与 Detail 混在一张**：既想给全景，又想给每一步的完整动作 + 全部异常。
- **网格过载**：1400×1560、7 × 4 lane、几十个节点全塞一张，拥挤。
- **字号过小**：为塞更多内容把字越缩越小，缩放后不可读（Hard Fail）。
- **维度过载**：阶段 / Lane / 状态机 / 异常 / 规则 / 图例 全叠在同一张。

## WHY
- 违反"复杂即拆图"：`Complexity/Split Gate` 远超阈值（>25）却没拆。
- 违反"Overview 每阶段只留 1~2 个关键动作"。
- 违反"禁止靠缩字号硬塞"，以及"叙述异构要多图分工"。

## FIX（本 Skill 如何解决）
- **Storyboard 强制拆图**（见 storyboard-and-splitting）：
  - **Figure 0 · Overview**：7 个阶段各 1~2 个关键动作 + 一句话阶段目标，
    阶段 4 / 阶段 6 标注 `→ 见详图 A / B`。干净、可缩放、一眼看全。
  - **Figure A · 决策与风控**：即 neg-01 的 after（Flowchart + Rule Group）。
  - **Figure B · 执行·回读·回滚**：即 neg-02 的 after（有脊柱的泳道图）。
- 每张图只做一件事，字号不再缩小。
- 拆图元信息记录在 IR（`narrative` / `ref_to`）。

## 验收
- `check_diagram.py after/after_neg03_overview.svg --ir ... --release` → 自动门 PASS。
- 详图 A / B 复用 neg-01 / neg-02 的 after，同样 PASS。
- 旧图 1560px 高的一张全景，被拆成 3 张各自干净、可读的图。
