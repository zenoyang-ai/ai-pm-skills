# product-diagram-design

可复用的 AI 产品**图示 Skill**：让其他模型（Claude / Codex 等）稳定产出专业、不丑的
**流程图 / 泳道图 / 产品能力矩阵架构图**，并配一套**多层 QA**（几何 / 语义 / 布局 / 关系追踪 / 目标尺寸可读性）做自动守门。

**能力等级（与根 `SKILL.md` frontmatter 完全一致，别让两处打架）**：

| 状态 | 图型 |
|---|---|
| **Production** | Flowchart + Swimlane（v1.0 冻结）· **Product Capability Matrix**（v1.1，产品能力分层总览） |
| Experimental | System / AI Architecture（v1.1） |
| Roadmap（不自生成） | Sequence / State / Data Flow / BPMN strict |

---

## 1. Skill 是什么

| 项 | 内容 |
|---|---|
| 定位 | 生成图示的**规则 + 契约 + QA + 可执行生成库**，给其他模型当「画图工作台」 |
| 产出 | 可编辑源（`svgkit` 代码 / 结构化 IR）+ `*.svg` + `*.png` + `*.ir.yaml` |
| Production | **Flowchart + Swimlane + Product Capability Matrix**（三条生产路由，见 §3） |
| 本轮范围 | 不扩展 Sequence / State / Data-Flow / BPMN 严格模式（归 roadmap） |

## 2. 目录结构

```text
SKILL.md                     路由 + 黄金准则 + 管线 + 能力等级（production/experimental）+ 分工锁死
references/ (14)             全部规则：diagram-routing / semantic-ir(含 §6.1 Product IR) /
                             storyboard-and-splitting / layout-system / visual-system / notation-policy /
                             renderer-selection / svg-contract / type-flowchart / type-swimlane / swimlane-routing /
                             type-architecture / diagram-contract(SSOT) / scoring
scripts/
  svgkit.py                  生成库（实现 svg-contract，唯一渲染原语）
  build_golden.py / build_redrawn.py / build_unseen.py    Flowchart/Swimlane 示例与用例生成器
  build_product.py           产品能力矩阵渲染器 + 一键生产入口（--from-ir）
  build_arch.py              实验性 System/AI 架构渲染器（--validate）
  qa_product.py              产品能力矩阵专用 QA（含 rail_item_identity_consistency）
  qa_arch.py                 架构专用 QA（层/容器包含、跨层依赖、密度、边界）
  qa_geometry.py / qa_semantic.py / qa_layout.py / qa_relations.py / check_diagram.py
                              flowchart 自动 QA（发布级另含关系追踪）
  render_svg.py              rsvg-convert 渲染 PNG（含字号可读检查）
assets/
  golden/        Flowchart/Swimlane 正例 2 张
  negative/      Flowchart/Swimlane 反例 3 份（丑图 + why_bad + 重画版）
  unseen/        Flowchart/Swimlane 泛化 7 张（含审批/扇出回传等不同拓扑）
  architecture/  实验性 System/AI 架构图（2 Golden + 3 Unseen + NEG）
  product/       Product Capability Matrix：pg01/pg02（Golden）+ pu1/pu2/pu3（Unseen）
                 + gp01/gp02（Generalization Probes）+ neg_p01（Negative）
evals/
  regression_runner.py       v1 四层核心回归 + required 时 Relation QA
  swimlane_freeze_runner.py  Swimlane Production Freeze Guard（2 Unseen + 5 Negative）
  mutation_runner.py         v1 突变（16/16 ALL-KILLED）
  arch_mutation_runner.py    架构突变（12/12 ALL-KILLED）
  product_mutation_runner.py 产品能力矩阵突变（22/22 ALL-KILLED）
  surface_integration.py     表面尺寸契约集成（4 档宽度、Deck 高度框 + missing-IR）
  rubric.md                  评分卡 + Hard Fail 细则
```

## 3. 其他模型怎么用（把这段发给接手模型）

**三条可 Production 的路由，按图型选一条，别再让通用 IR + svgkit 手动拼。**

### 路由 A / B — Flowchart · Swimlane（v1.0 Frozen）

```text
SK=/path/to/product-diagram-design

1) 想画什么 → 读 references/diagram-routing.md 选图型（Flowchart / Swimlane）
   若选 Swimlane，再读 references/type-swimlane.md 与 references/swimlane-routing.md
2) 按 references/semantic-ir.md（第 1–5 节）写 *.ir.yaml（泳道节点用 lane 引用 lanes[].id；
   owner 只写在 lanes[]；类型/路径/handoff/rollback；
   务必写好 diagram.target_surface —— 它是渲染尺寸唯一真源；Deck 还会检查最大高度）
3) 用 scripts/svgkit.py 的 Diagram/Node/ortho 按 svg-contract 生成 *.svg（异常走外围走廊，
   happy path 布中央，参考 assets/golden 与 build_*.py 的写法）
4) 自检：python3 scripts/check_diagram.py a.svg --ir a.ir.yaml --release
   → Geometry / Semantic / Layout / Surface / Relation 必须全 PASS；生产 Flowchart/Swimlane 的 `relation_traceability` 必须为 `required`，缺失或 `optional` 直接 FAIL
   → 通用 `--release` 不接受 Architecture；Product Capability Matrix 必须走 `scripts/build_product.py --from-ir`
   → 不提供 IR 时仅做 Geometry 局部检查，结果不是发布就绪证明；--release 下缺 IR 直接失败
   → 带 IR 的普通检查即使 `status=pass` 也只表示 `validation_complete`，不会设置 `release_ready`
   → 可选 `--visual-receipt review.yaml` 校验实际视觉回执；`delivery_ready` 只有机器发布门禁与视觉回执都通过才为 true
5) 正式 PNG（生产入口，宽度由 IR 决定，别用 --width 硬编码）：
   python3 scripts/render_svg.py a.svg a.png --ir a.ir.yaml
   （等价于脚本内 svgkit.render_from_ir(a.svg, a.png, a.ir.yaml)；--width 仅供手工/测试 override）
6) 按 references/scoring.md 的评分卡核算 ≥88 且无 Hard Fail 才算交付
```

### 路由 C — Product Capability Matrix（v1.1 Production，最短 IR→成品命令）

产品能力分层总览属于不同图型语法（大层容器 × 能力域 × 能力卡 × 右侧治理 Rail），
**不**走通用 svgkit。正确做法是写一份 Product IR，然后调一键生产入口：

```text
SK=/path/to/product-diagram-design

1) 按 references/semantic-ir.md §6.1 写 product IR
   （presentation_grammar: capability_matrix；与 assets/product/pg01.ir.yaml 逐字段一致；
    dependency_edges 必须为空；target_surface 仅限 prd|proposal|readme，禁 deck）
2) 一键生产（内部自动完成：validate_product_ir → render_product_from_ir → qa_product
   → 读 diagram-contract.yaml 的 product_surfaces 宽度 → 目标尺寸 PNG）：
   python3 scripts/build_product.py --from-ir my-product.ir.yaml --out dist/my-product
3) QA 任一 issue → exit 非 0（Hard Fail），自行修 IR 后重跑
4) 输出 dist/my-product.svg + dist/my-product.png 即为成品
```

> Product Capability Matrix 不使用通用 `check_diagram.py --release` 作为生产入口；其
> 图型成熟度与成品 QA 由 `build_product.py --from-ir` 负责。

### 路由 D — System / AI Architecture（v1.1 Experimental）

```text
读完 references/semantic-ir.md §6.2 写 IR（presentation_grammar: dependency_graph|system_boundary），
调 python3 scripts/build_arch.py --validate 自校验；交付前必须人工视觉盲审。
```

铁律（任何模型都别改）：
- Happy Path 布中央、异常走外围走廊、复杂必拆图、Legend 默认关、badge ≤ 3
- Canvas 默认 1400 宽，x ∈ [50,1350]，连线只走正交，端点必须在节点锚点 ±3px
- 80% 中性色；交付 = Editable source + SVG + PNG + IR；最终 PNG 必须视觉 QA
- Product Capability Matrix 铁律：`dependency_edges = 0`（分层能力总览，不是依赖图）

## 4. 冻结 / 生产记录

| 版本 | 日期 | 状态 |
|---|---|---|
| v1 | 2026-08-18 | Flowchart + Swimlane 冻结 |
| v1.1 | 2026-08-20 | **Product Capability Matrix → production**；System/AI 保持 experimental |
| v1.0.1-flowchart-swimlane | 2026-08-27 | Release Contract Closure：CI、Relation QA 内容保真、截断提示、无 IR 局部状态 |
| v1.0.2-flowchart-swimlane | 2026-08-27 | Lane Contract Guard：泳道引用门禁、严格关系回归、Release CLI 门禁 |
| v1.0.3-flowchart-swimlane | 2026-08-27 | Release Maturity Guard：生产关系追踪强制、Architecture 发布入口拒绝、泳道 owner 与阶段引用门禁 |
| v1.0.4-flowchart-swimlane | 2026-08-27 | Release-Ready Truth Fix：区分 validation_complete 与 release_ready，消除普通检查发布假阳性 |
| v1.0.5-flowchart-swimlane | 2026-08-28 | Swimlane Freeze Truth Closure：strict edge role、视觉回执绑定、CI Freeze Guard、Negative Truth；已发布 |

**Flowchart/Swimlane 自动 QA 全 PASS（12 张）**：Golden ×2（`golden01_swimlane`、`golden02_duallink`）、
Negative 重画版 ×2（`neg01`、`neg03`；`neg02` 为阶段6 执行回读回滚）、Unseen ×7（u01–u07）。

**Product Capability Matrix RC3.2.1 Production 收口**：
- 8 例 = **2 Golden + 3 Unseen + 2 Generalization Probes + 1 Negative**（`assets/product/`）。
  `render_product_from_ir()` 仅凭 IR 无损重建 SVG（round-trip 逐字节一致），全保真真源。
- 泛化：2/4 列、不等卡数、GP01（2 列混合）/ GP02（4 列）真实出 SVG+PNG，`qa_product = 0`。
- QA：4 向 capability bbox + rail semantic alignment + **rail item identity**（count/唯一/title-set 1:1）
  + surface gate；Product Mutation **22/22 ALL-KILLED**。
- 一键入口 `build_product.py --from-ir`，宽度 SSOT 统一读 `diagram-contract.yaml` 不再重复硬编码。

**修复并固化的 QA 关键 bug（对评估有借鉴价值）**：锚点/正交契约、文本宽度预算、泳道背景误当节点、
数据回读线穿节点、font-family 双引号破坏 XML、YAML `?` 需引号、双路径误判蛇形、终态回滚误报、
Rail QA index 错位、NEG dependency_edges round-trip 丢失、rail sub 折行溢出、治理卡丢失/身份重复。

## 5. 运行回归

```bash
SK=/path/to/product-diagram-design
cd "$SK"
python3 scripts/check_diagram.py <svg> --ir <ir.yaml> --release   # Flowchart/Swimlane 发布级 QA（含 Surface/严格 Relation Gate）
python3 evals/regression_runner.py                       # v1 全量四层核心回归；required IR 条件加入 Relation QA
python3 -m unittest evals.test_contract_hardening -v      # 发布/schema 契约回归（当前 38 项）
python3 evals/swimlane_freeze_runner.py                 # 泳道 Production Freeze Guard：2 Unseen + 5 Negative
python3 evals/regression_runner.py --case u03            # 只跑某个 case
python3 scripts/build_product.py --validate              # Product 7/7 + NEG-P01 必须 FAIL
python3 evals/product_mutation_runner.py                 # Product 突变 22/22 ALL-KILLED
python3 scripts/build_product.py --from-ir assets/product/pg01.ir.yaml --out /tmp/pg01   # 生产 E2E
```

> 依赖：`python3` + `pyyaml` + `rsvg-convert`（macOS：`brew install librsvg`）；CI 另装 `fonts-noto-cjk`。
