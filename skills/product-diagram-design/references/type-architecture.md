# Type — Architecture（产品 / AI 架构图）v1.1

面向：模块、层、边界、与 Agent/Tool/Data 的关系。**静态结构（含少量交互方向）。**

> **Architecture = v1.1，产品/系统分等级**（根 `SKILL.md` 相应声明）：
> **Product Capability Matrix = production**：RC3.2 已闭环 Semantic IR 全保真真源
> （`render_product_from_ir()` 仅凭 IR 无损重建 SVG，round-trip 逐字节一致；2 Golden + 3 Unseen + 2 Generalization Probes + 1 Negative 共 8 例）、2/4 列与不等卡数泛化、
> 4 向 capability bbox + rail semantic alignment + rail item identity 真值守卫（Product Mutation 22/22 ALL-KILLED），
> 且这 8 张最终 PNG 已逐张视觉盲审无 Must Fix。
> **System / AI Architecture = experimental baseline**：交付前仍必须人工视觉盲审（见 §5 门槛）。
> IR 走 `references/semantic-ir.md §6` (`diagram.type: architecture`)，`presentation_grammar` 路由决定用哪套 Renderer/QA。
> 与 Flowchart/Swimlane (v1.0 Frozen) 完全隔离。

## 0. 两套图型语法（RC3 分叉）——别再让一条 `rel()` 同时画三种图

`5545f1e` 之前的问题是：所谓的 "Product Architecture" 仍是**节点+依赖线**（System Renderer + 把关系数从 30 砍到 8 的假收紧）。
RC3 按你上传的图 1/图 2 重新定义了最终 Grammar，`diagram.presentation_grammar` 三选一：

| presentation_grammar | 图型物种 | 默认 architecture_mode | Renderer / QA |
|---|---|---|---|
| `capability_matrix`（**新增**） | **Layered Capability Matrix / 产品能力分层总览**：大层容器 × A/B/C 能力域 × 能力卡 × 右侧治理 Rail | `product_capability` | `scripts/build_product.py` / `scripts/qa_product.py` |
| `dependency_graph` | Layered Dependency Graph：节点 + 正交依赖线（Technical/AI 依赖链） | `system_ai` | `scripts/build_arch.py` / `scripts/qa_arch.py` |
| `system_boundary` | Boundary + Interface Graph：边界盒 + 接口 | `system_ai` | `scripts/build_arch.py` / `scripts/qa_arch.py` |

### Product Overview（capability_matrix）的铁律

- **默认 0 条业务依赖线**。出现 `Agent→RAG→VectorDB` 这类依赖线即 **wrong diagram grammar → Hard Fail**（对应 NEG-P01）。
- 层间最多只有 `layer_count-1` 个**很轻的 ↓ 层级递进符号**，不是依赖边。
- **cross-cutting = 右侧纵向 Rail**（图1/图2 同源），不是底部横向 band。`rail_palette` 区分
  `governance`（安全与治理，图1）/ `product_rule`（产品业务治理规则，图2 的 6 大转人工）。
- 每层 2–4 个能力域纵列（A/B/C）、每组 2–4 张能力卡，同层严格等宽（列宽差 ≤2px）。
- 3–5 层；可选底部 Mechanism Strip（动静解耦 / 上下文工程 / 人机协同等设计机制）。
- 目标档 `product_surfaces`：**不支持 deck**；`proposal`/`prd`/`readme` 缩放后高不得超目标盒。
- 与系统工程实现架构图互为承接：产品 Overview 说"有哪些能力"，技术 Drill-down 才说"谁调谁"。

## 1. 结构风格（按需选，不要千篇一律）

| 风格 | 适用 | 布局 | IR `style` |
|---|---|---|---|
| layered（分层） | 标准后端/前端栈 | 横向层带，自上而下 | `layered` |
| nested（嵌套/圈地） | 模块含子模块、系统边界 | 大框套小框 | `nested` |
| system boundary（系统边界） | 多方系统交互 | 虚线边界盒 + 交互线 | `system_boundary` |

**规则**：同一份内容至少考虑 ≥2 种风格再定；给 IA 评审看 layered，给工程边界看 system_boundary。RC2 起 Benchmark 必须真实覆盖 layered / nested / system_boundary 三种，不允许全部退化成横向层带。

## 2. 信息语法（dual grammar）

两种模式信息设计语言不同，**不要把产品架构画成系统依赖图**：

| IR `architecture_mode` | 核心问题 | 表达优先 | 关系预算 |
|---|---|---|---|
| `product_capability` | 产品由哪些能力分层/能力域组成 | **Capability Matrix**：层 × A/B/C 能力域 × 能力卡，**0 依赖线**（见 §0） | **0**（仅层间 ↓ 递进） |
| `system_ai` | 系统之间如何依赖/调用 | Agent → Tool → Model/Data 调用链 | ≤30 |

## 3. 绘制规则

- **层级/边界用位置与容器表达，不用颜色。**
- 层带（layer band）= 横向色带 + 左侧标题（`svgkit.add_layer_band`）；组件 = 白卡 + 语义边框。
- 系统边界 = 虚线盒（`svgkit.add_container(kind='system')`）；模块 = 实线框（`module`）；弱组 = 点线（`group`）。
- **global 标题/副标题**（`diagram.title/subtitle`）必须真渲染到顶部预留区；跨层无标题=信息层级缺失。
- 依赖/数据流方向一致：**自上而下默认 forward**；回升（backward）/同层（sideways）在图上显式标注方向。
- **法向进出（anchor normality）**：top/bottom 锚点最后一段**竖直**进出、left/right 锚点**水平**进出；禁止"沿节点顶边/左边横着切线蹭进去"，禁止同层节点用大回环绕过去（应 facing-port 直连）。
- 连接线不穿越无关容器（Hard Fail）。
- **cross-cutting（安全/可观测/治理）用横切带或跨层标注表达，绝不画成普通一层**（否则它会显示成与业务层平级 → FAIL）。RC2 起必须真渲染到底部/侧栏（`data-cross-cutting` + `data-spans`），IR 写了图里必须有（QA 硬检查）。

## 4. AI / Agent 架构（分层骨架）

```text
体验层        → Web / App / 入口
产品能力层     → 核心域 API / 工作台
Agent 编排层   → Agent / 规划 / 记忆 / 上下文 / Tool 调度
业务服务层     → 规则引擎 / 计费 / 风控 / 服务编排
数据与外部系统  → 知识库 / 向量库 / 业务 DB / 外部 API
```

绘制注意：
- 每个 Agent/Tool 带职责（动词+宾语），不堆黑话。
- tool/data/rule 用 `kind` 区分，但不用颜色当唯一区分。
- 编排箭头从 Agent 指向 Tool/Data，标 "调用 / 读取 / 写入"（`relations.kind`）。
- cross-cutting 单独用 `cross_cutting.items` 声明其 `spans`，画成竖向侧栏/横切带。

## 5. 排版与密度

- 单层组件 ≤6，总组件 ≤24；过密分层内容下沉或拆"支撑层详图"。
- 组件标题 ≤12 全宽字/行。
- 与边界/容器关联的文本不遮其它组件。
- Architecture 不强制全程 `proposal`；Benchmark 至少分散到 deck1100 / prd1100 / proposal1200（README900 作 nice-to-have）。若 1100 读不过，**不能缩字硬过**——优先缩画布宽、减关系、减节点、拆 Detail。

## 6. 验收（Phase D 门槛）

- Golden 2/2（1 product_capability + 1 system_ai）、Negative 2/2、Unseen 3/3 全过 `qa_arch + qa_geometry + surface gate`。
- **Product Golden 2/2（图1 运营 Agent + 图2 智能客服）、Product Unseen 3/3（企业RAG/AI质检/AI投研）全过 `qa_product`（实现于 `build_product.py`/`qa_product.py`）；NEG-P01（产品画成依赖图）必须 FAIL。**
- layered / nested / system_boundary 三种风格各有真实 Golden 或 Unseen 背书。
- cross-cutting 的 `spans` 在 SVG 中真实渲染（IR↔SVG 一致）；Product 的横切用右侧 Rail。
- anchor normality 0 问题（top/bottom 竖直、left/right 水平法则向进出）。
- 触发"坏图必须死"：`arch_mutation_runner` 12/12 ALL-KILLED + `product_mutation_runner` **22/22** ALL-KILLED 进 CI（P01–P16 视觉/泛化守卫 + P17 卡横向越界 4 向 bbox + P18 rail sub 折行溢出 + P19 治理卡丢失 / P20 治理卡身份重复 + P21 层引用完整性 / P22 超长能力文本）。
- **RC3.1 Product Visual Closure**：`qa_product` 增加 6 个视觉/泛化 guard（`pill_alignment / text_bbox_containment / bottom_padding / group_bbox_containment / capability_bbox_containment / rail_semantic_alignment`），对应突变 P11-P16；Product renderer 支持 2/3/4 列等宽、每层独立高度、Mechanism 描述自动 `<tspan>` 换行（卡高 128-136 + 底部留白 ≥28）、Group Header Row 光学对齐（Pill 中心 = 标题字形中心）、十字字体栈、Governance Rail 按 `anchor_layer/span_layers` 落到相应层、删除 item 流程连线（非 Timeline）。
- 视觉盲审无 Must Fix：RC3.2 对 **2 Golden + 3 Unseen + 2 Generalization Probes + 1 Negative 共 8 张最终 PNG 逐张盲审**，7 正例 + 1 负例均无硬性缺陷（rail 锚定序号、tag 配色等为既定设计，非缺陷）。
- **RC3.2 IR Truth + Generalization + Release Guard（Product → production 门槛）**：
  - IR 全保真化：`_spec_to_ir()` 完整保存 capabilities / tag / rail items + `anchor_layer/span_layers` / mechanism title+desc；新增正式生产入口 `render_product_from_ir(ir)`；`build_product.py` 的 G01/G02/Unseen 仅作 fixture；round-trip = IR 仅可无损重建 SVG（8 例逐字节一致）。
  - Geometry Truth：`capability_bbox_containment` 升级为 4 向（card ∈ [col_left,col_right]×[body_top,body_bottom]）；rail 期望锚点由 IR + Layer SVG bbox 独立解析（不取 renderer 自报 `anchor_cy` 为 Oracle）；新增 P17/P18 突变。
  - Generalization：新增正例探针 GP01（2 列 × 2/4 卡混合）/ GP02（4 列层 + 不等卡数），真实出 SVG+PNG 且 `qa_product=0`。
  - 根 `SKILL.md` 已据此把 **Product Capability Matrix 升级为 production**；**System / AI Architecture 保持 experimental**。
- **RC3.2.1 Production Contract Closure（Release Truth Patch，冻结前最后一收口）**：
  - Skill metadata（frontmatter）：Production = Flowchart + Swimlane + Product Capability Matrix；Experimental = System/AI；Sequence/State/DataFlow/BPMN 归 roadmap。
  - `semantic-ir.md §6` 拆分：§6.1 Product Capability Matrix IR（与 `pg01.ir.yaml` 逐字段一致，`capability_matrix => dependency_edges=0`，surface 限 `prd|proposal|readme` 禁 deck）；§6.2 System/AI Architecture IR。
  - 一键生产入口 `build_product.py --from-ir <ir.yaml> --out <prefix>`：验证 IR → 渲染 SVG → qa_product → contract surface 宽度 → 目标尺寸 PNG，调用方不再自己拼链路；宽度 SSOT 改读 `diagram-contract.yaml` 的 `product_surfaces`。
  - QA 新增 `rail_item_identity_consistency`（IR↔SVG rail item count / title 唯一 / title set 1:1，丢失或重复 Hard Fail），对应突变 P19/P20；P21/P22 分别覆盖层引用完整性与超长能力文本 → Product Mutation **22/22**。
  - Release 文案：全仓统一为 **2 Golden + 3 Unseen + 2 Generalization Probes + 1 Negative**。
