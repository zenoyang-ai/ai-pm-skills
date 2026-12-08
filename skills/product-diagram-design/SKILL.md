---
name: product-diagram-design
description: >
  Professional product / AI diagram design skill. Takes business material and produces
  BOTH-logically-correct AND visually-polished diagrams. **Production = Flowchart +
  Swimlane (v1.0) + Product Capability Matrix (v1.1).** Experimental = System / AI
  Architecture (v1.1). Roadmap (not auto-produced) = Sequence / State / Data Flow /
  BPMN strict. Prevents the classic failure where logic is right but the picture is ugly.
  Routes to the right diagram type, enforces a Semantic IR → Storyboard → Layout → Render
  → QA pipeline, and auto-splits over-complex diagrams.
---

# product-diagram-design

面向 AI PM / B 端产品 / FDE / 解决方案场景的可复用产品图示 Skill。核心承诺：
**业务逻辑正确 + 视觉专业，两者缺一不可。** "逻辑没错但图很丑" 是硬失败，不是可接受的交付。

## 能力版本声明（翻译给调用方）

- **生产冻结 v1.0 = Flowchart + Swimlane**。这两类走完整 Pipeline + 几何/语义/布局/
  目标尺寸可读性自动 QA；发布级图再加 IR↔SVG 关系追踪，作为成品交付。
- **Architecture**
  - **Product Capability Matrix（产品能力分层总览）= v1.1 production**：走完整
    Semantic IR → Renderer → qa_product 脚本 QA → Target-size PNG 管线。已满足生产要求：
    IR 是全保真真源（`render_product_from_ir()` 可仅凭 IR 无损失重建 SVG；7 个 Positive ——
    2 Golden + 3 Unseen + 2 Generalization Probes —— round-trip 逐字节一致，1 个 Negative 必须被 QA 击杀）；
    面向 2/4 列、不等卡数泛化；QA 含 4 向 capability bbox、
    rail semantic alignment、rail item identity 等真值守卫（Mutation 22/22 ALL-KILLED）。渲染后用真实目标尺寸
    人工/脚本目检。
  - **System / AI Architecture = v1.1 experimental baseline**：有方法论文档
   （`type-architecture.md`）与 Router 路由，但交付前必须**人工视觉盲审**，且不可声称与
    Product Capability Matrix / Flowchart / Swimlane 同等成熟。
- **Sequence / State / Data Flow / BPMN strict**：v1.2 路线图上，当前只入 Router 表格，
  **不承诺自动产出**。需要时一律先人工评审图型和竞争力，再决定是否让本 Skill 生成。
- 下文凡未单独标注成熟度的规则，默认只对 Flowchart / Swimlane 生效。

## 何时使用

- 用户要求画 / 生成 / 绘制 / 完善：流程图、泳道图（**v1.0 生产**）、产品能力总览架构图（**v1.1 生产**）、
  系统/AI 架构图（**v1.1 实验**）、时序图 / 状态图 / 数据流图（**v1.2 路线图**）。
- 用户给了一段业务材料（PRD、需求、方案、口头描述），希望转成一张能放进作品集/PRD/PPT 的图。
- 已有图但"看着乱 / 丑 / 挤 / 全是彩色节点"，需要重做。

## 黄金准则（违反任一条 = 交付不合格）

1. **禁止自然语言直接进 SVG 坐标。** 先产出 Semantic IR，再谈布局。
2. **先选对图型，再画。** 不是所有流程都适合泳道图。先回答"读者最想理解什么"。
3. **Happy Path 优先。** 主路径放中央主线，异常/重试/回滚走外围走廊。
4. **复杂即拆图。** 一张图塞不下就要 Overview + Detail 分拆，绝不靠缩字号硬塞。
5. **Shape > Position > Line > Color。** 形状表达类型，位置/泳道表达责任，线表达关系，
   颜色只做状态和强调。禁止用颜色承担核心业务结构。
6. **80%~90% 中性色。** 语义色（蓝/绿/琥珀/红）只用于状态或强调，不做满屏彩虹。
7. **交付包含可编辑源**（.drawio / .svg / .html）+ 渲染后 PNG。禁止只给一张不可编辑的 PNG。
8. **最终必须视觉 QA。** SVG 合法 ≠ 好看。渲染成真 PNG，问自己：3 秒找到入口吗？
   5 秒找到主路径吗？是不是一边挤一边空？文字实际可读吗？
9. **受众可读性与防底层黑话越界。** 面向业务评审、对外产品能力展示或求职作品集交付时，
   核查节点文案是否混入超出产品规则层面的底层实现黑话；例如没有特殊后端协议要求时，
   用「版本比对防误覆盖」替代「乐观锁条件写」，保证图上术语与产品职责边界一致。

## 管线总览

```
业务材料
  → ① Diagram Router      选图型（问读者最想理解什么）
  → ② Semantic IR         业务事实结构化（含 importance / path_role）
  → ③ Storyboard          这一张图展示哪些事实；Complexity/Split Gate 拆图
  → ④ Layout Planner      Happy Path 布中央，异常走外围；锚点/正交/零溢出
  → ⑤ Renderer            SVG(HTML)/Draw.io/PlantUML/Mermaid 按目标选择
  → ⑥ Geometry QA         脚本校验锚点、正交、溢出、交叉、文本预算、悬空节点
  → ⑦ Target-size Render  缩放到目标显示尺寸
  → ⑧ Vision QA           渲染真 PNG 目检
  → ⑨ Editorial Deletion  还能删什么（冗余 legend/badge/终态）
  → ⑩ Deliver             Editable source + SVG + PNG
```

每一步的规则详见对应 references 文件。**不要在 SKILL.md 里重复实现细节**——按需加载。

## ① Diagram Router（选图型）

先想清楚：**这张图最希望读者理解什么？**

| 读者最想理解 | 图型 | 载入 |
|---|---|---|
| 一件事怎么一步步完成 | Flowchart（v1.0） | `references/type-flowchart.md` |
| 谁负责什么、在哪里交接 | Swimlane（v1.0） | `references/type-swimlane.md` |
| 产品由哪些能力层/能力域组成（Overview） | **Product Capability Matrix**（v1.1 生产） | `references/type-architecture.md` §0；`presentation_grammar: capability_matrix` |
| 模块/Agent 之间如何依赖调用（Drill-down） | System / AI Architecture（v1.1 实验） | `references/type-architecture.md` §0；`presentation_grammar: dependency_graph` |
| 系统边界与多方接口 | System Boundary Architecture（v1.1 实验） | `references/type-architecture.md` §0；`presentation_grammar: system_boundary` |
| 系统调用顺序 | Sequence | *v1.2 路线图，不承诺自动产出* |
| 一个对象如何改变状态 | State | *v1.2 路线图，不承诺自动产出* |
| 数据从哪里到哪里 | Data Flow | *v1.2 路线图，不承诺自动产出* |
| 正式企业流程 / Event | BPMN strict | `references/notation-policy.md`（人工评审） |

**Product Capability Matrix（v1.1 生产）适用边界（scope guard）：**
- **禁止为了满足右侧 Rail 结构而虚构治理/安全/权限内容**。`cross_cutting`（Right Rail）是强制结构，
  但其**内容必须来自输入材料、已有业务规则或用户确认**；若某产品真实材料里没有横切约束，
  应先澄清，而不是自行补造「权限治理/安全审计/数据脱敏」来凑 Rail ——
  Semantic correctness > visual completeness。
- **Known Scope（当前 Renderer 语义预算内）**：层数 3–5；每层能力域 2–4；每能力域 2–4 卡；
  层 id 必须为 canonical `L1..Ln`；Right Rail 必填且 ≥1 项；`mechanism` 可无，有则固定 4 张；
  `target_surface` = `prd | proposal | readme`（小写 enum，Deck 暂不支持）；超界输入由 `validate_product_ir` Hard Fail，
  不缩字、不重排蒙混。

**路由器反规则：**
- 看到"流程"两个字 **不自动** 画泳道。泳道图适用于至少两个真实 Owner/Lane，且责任边界、跨
  Owner 关系或交接是读者需要理解的核心信息；通常至少有一个有意义的跨 Lane 关系，但不以固定
  handoff 数量作为路由硬门槛。若责任边界对读者没有增量，才是"为专业而泳道"的负例。
- 单一 Owner 的规则链 → Flowchart + 规则组聚合，不是泳道。
- 在**过程类**里拿不准 Flowchart vs Swimlane 时，默认 Flowchart（容错最高），而非泳道。
  结构类（Product Capability Matrix / Dependency Graph / System Boundary）不适用该默认。

## ② Semantic IR（先建模，再画）

禁止 `自然语言 → SVG`。先产出此结构（YAML）：

```yaml
diagram:
  purpose:      # 一句话：读者看完会知道什么
  audience:
  target_surface:  # prd | deck | proposal | readme
  type:            # flowchart | swimlane | architecture
  detail_level:    # overview | detail | technical
  notation_mode:   # editorial_product | bpmn_strict
  terminal_semantics: optional  # optional | required（发布/回放图建议 required）
lanes:            # 仅 swimlane
  - id: user
    owner: 用户
stages:           # 仅 swimlane（阶段带）
  - id: s1
    label: 触发
nodes:
  - id: n1
    lane: user
    stage: s1
    type:   # task | decision | start | end | event | subprocess
    title:  # 动词+宾语，单行
    detail: # 补充条件/输出（overview 可省略）
    importance:   # primary | secondary | supporting
    path_role:    # happy_path | secondary | exception | rollback | retry | async | feedback
    terminal_role: # end 节点可选：normal_complete | blocked | waiting | handoff_out | cancelled
    collapsible:  # 可被聚合进规则组
edges:
  - id:                 # relation_traceability=required 时必填且唯一
    from: to:
    type:    # control | data | exception | timeout | message
    path_role: # 可选；与节点共用枚举，发布级多出口走不同走廊时显式填写
    label:   # 决策出口必须标条件
    handoff:  # 是否跨 Owner 责任转移 (true/false)
    priority:
```

泳道节点使用 `lane` 引用 `lanes[].id`；可读的 `owner` 只写在
`lanes[]` 实体上。Flowchart 节点不填写 `lane`，也不要用节点级 `owner`
替代泳道引用。

泳道契约还要求：`lanes[]` 非空、每个 `id` 唯一且每个 `owner` 非空；每个泳道节点
必须引用已声明的 lane。`stages[]` 不是必填字段，但一旦节点填写 `stage`，顶层必须
声明对应且唯一的非空 `stages[].id`，不能引用不存在的阶段。

图的边界与分支必须显式记录在 `diagram` 元数据中，而不是让布局器从标题或 SVG
边的排列顺序猜：

```yaml
diagram:
  view_mode: as_is                 # as_is | to_be | comparison | architecture | workflow
  evidence_scope: reconstruction   # historical_fact | reconstruction | new_validation |
                                    # result_claim | reference_example | proposal | mixed | unknown
  relation_traceability: required  # --release 下 Flowchart/Swimlane 必须 required；旧 IR 可 optional
  branch_groups:
    - id: daily_checks
      entry: n1
      join: n9
      execution: independent_reorderable  # serial_required | independent_reorderable | parallel
      concurrency_claim: none              # none | declared；parallel 时必须 declared
      branches:
        - id: inventory
          entry: n2
          exit: n3
        - id: ads
          entry: n4
          exit: n5
```

`independent_reorderable` 表示业务逻辑互不依赖、可按任务调整顺序；它不等于系统已经
并发执行。只有 `execution: parallel` 且 `concurrency_claim: declared` 才能声称并发。
`relation_traceability: required` 时，Renderer 必须把每条 IR edge 的 `id/from/to`
写到 SVG path，同时把节点标题和带文字的 edge label 绑定到同一份关系真源；QA 会检查
节点/标题、边/端点和标签集合一一对应。

**三个不可混用的字段：**
- `importance`（primary/secondary/supporting）→ 节点视觉层级和删减顺序。
- `edges[].type`（control/data/exception/timeout/message）→ 关系是什么。
- `path_role`（happy_path/secondary/exception/rollback/retry/async/feedback）→ 节点或边在流程中的角色；
  对连线优先读取 `edges[].path_role`，不要让 Renderer 从节点角色猜多出口的不同走廊。

完整字段与建模规则：`references/semantic-ir.md`。

## ③ Storyboard 与拆图（本 Skill 最核心的一层）

Semantic IR 回答"业务事实是什么"；**Storyboard 回答"这一张图展示哪些事实"**。

**Complexity / Split Gate：**

```
complexity =
  nodes
  + 1.5 × decisions
  + 1.5 × cross-lane_handoffs
  + 2   × backward_edges
  + 2.5 × exception_branches
  + 3   × rollback_loops

≤18        → 单图
19–25      → 必须 review 是否拆图（倾向拆）
>25        → 默认 Overview + Detail 分拆
```

拆图模板：每张图只做一件事。
- **Overview**：每阶段只留 1~2 个关键动作，标注"→ 见详图 x"。
- **Detail**：单阶段/单步骤链路的完整动作 + 条件 + 异常。

拆图规则与分镜模板：`references/storyboard-and-splitting.md`。

## ④ Layout Planner（布局）

```text
中心走廊    → 主业务路径 (happy_path)
次级走廊    → secondary 节点或次级动作
外围走廊    → exception / retry / rollback
```

**硬规则：**
- **锚点**：连线只从节点边缘中点 / 菱形顶点 / 事件圆出发，±3px。禁止从"角落"接线。
- **正交**：线只走水平/垂直线段，90° 转角，**禁止斜线**。
- **零溢出**：所有元素在画布边界内（默认 x∈[50,1350]，y 自适应）。
- **零悬空**：所有路径最终收敛到显式 End 终结节点。
- **交叉** 尽量为 0；异常回程沿统一外侧走廊回流，禁止红线横穿图中央。
- **标签归属**：标签必须贴近并绑定所属线段；不要用画布上的漂浮文字代替边标签。
- **跨 Lane relation**：只有 `handoff: true` 才表示责任转移；跨 Lane 的 data/message/feedback 不自动构成交接。
  只有真实 handoff 边才要求标签说明“交给谁 / 交什么 / 凭什么”中的至少 2 项。

共享几何契约与坐标系：`references/layout-system.md`。

### Swimlane Production Routing Contract（v1.0.4+）

确定使用泳道后，布局前必须额外读取
`references/swimlane-routing.md`。它把多轮泳道图复盘中反复出现的失败，提炼成
与项目无关的规则：中心锚点、相向端口、判断节点呼吸、单主干扇出、统一回传走廊、
不可见几何 Junction、人工确认闭环、线标签防遮挡和多角色对抗性视觉检查。

这份参考文件是通用路由契约，不把 F11 的 lane 名称、坐标或“回传一定在右侧”写死。
F11 只能作为 Golden 示例；回传走廊应由碰撞分析和阅读方向选择，不得套固定方向。

## ⑤ Renderer 选择

**Renderer = 目标 × 复杂度 × 保真度 × 可编辑性**，不是"泳道就该用 PlantUML"。

| 使用场景 | Renderer |
|---|---|
| 正式作品集 / PRD / PPT | SVG / HTML-SVG / Draw.io |
| 工程 Activity / Sequence | PlantUML |
| README / Markdown | Mermaid + ELK |
| Workshop 草图 | Excalidraw（可选） |

详细选择逻辑：`references/renderer-selection.md`。

## ⑥–⑨ QA（交付前强制）

有六层，每层都过：

1. **Semantic QA** — Owner 对吗？Decision 闭合吗？Rollback 对吗？漏业务路径了吗？
   → `scripts/qa_semantic.py`
2. **Geometry QA** — 脚本校验重叠/溢出/线穿节点/锚点/字体预算/画布溢出。
   → `scripts/qa_geometry.py`
   （RC3 起**路由质量缺陷已脚本化**：`target_ingress` 目标只能最后一点入框、`micro_jog` 首/末短棒<24px、`edge_near_overlap` 平行长轨<16px、`zero_length` 重复点/零长段，均 Hard-Fail。
   但**全局「交叉总数 / 弯度计数」的最优性指标仍未脚本化**——由 Layout QA 的走廊检查与人工目检共同兜底，不在文档里宣称已自动实现最优路由。）
3. **Layout QA** — Happy Path 走廊正确吗？异常在外围吗？密度平衡吗？
   → `scripts/qa_layout.py`
   `fan-out → branches → fan-in` 会按拓扑拆开 snake 检查，不把合法的并行布局当成
   主链蛇形；真正的单链蛇形仍会保留 WARN。
4. **Relation QA** — IR 与 SVG 的节点、节点标题、边、端点和边标签是否一一对应？标签是否
   贴近自己的线段？发布级 IR 必须通过 `scripts/qa_relations.py`。
5. **Visual QA** — 渲染真 PNG 目检：3 秒找入口？5 秒找主路径？一边挤一边空？异常抢主流程？蛇形？文字实际可读？
6. **Editorial QA** — 还能删什么：冗余 badge/legend/终态/阶段标题/可合并规则/过长 detail。

**视觉自动迭代：** Render → Geometry QA → Vision Review → Fix → 再 Render，最多 **2 轮**。
两轮后仍丑 → **不要继续微调坐标**，直接重新 Storyboard / 拆图。

评分卡与通过线：`references/scoring.md`。

## ⑩ 交付物

```
Editable source   (.drawio + .svg  或  .html/.svg)
+ 渲染 PNG         （最终显示尺寸，缩放后检查可读性）
+ 本图 IR          （记录 purpose/type/importance，方便复用与审查）
```

发布级 Flowchart / Swimlane 还应带 `relation_traceability: required`，并交付
`qa_relations` 的结果；没有关系追踪的旧 IR 只能标记为兼容模式，不能宣称机器已经
证明 IR 与 SVG 完全一致。

### v1.0.5 Swimlane Freeze Truth Contract（泳道冻结真值门禁）

发布级视觉回执不是一张“写了 pass 就算通过”的备注。`visual_review.status: pass`
必须绑定当前输入 SVG、实际查看过的资产、IR 的目标展示面，并填完整的图型检查项：

```yaml
visual_review:
  status: pass
  target_surface: proposal
  source_svg_sha256: "<当前输入 SVG 的 sha256>"
  reviewed_asset_path: "final.png"
  reviewed_asset_sha256: "<实际审阅资产的 sha256>"
  checks:
    owner_readability: pass
    happy_path: pass
    fanout_readability: pass
    feedback_readability: pass
    decision_and_labels: pass
    line_dominance: pass
```

对 Swimlane，六个 canonical key 必须全部出现；不适用的特性可以填
`not_applicable`，但不能省略字段或增加任意自定义 key。校验器会比较
`source_svg_sha256` 与当前 `check_diagram.py` 输入，重新计算审阅资产哈希，并要求
`target_surface == IR.diagram.target_surface`。任一绑定或检查项失败都不能产生
`delivery_ready: true`。这仍然是视觉证据层，不替代机器 Geometry / Semantic / Layout / Relation QA。

严格 `relation_traceability: required` 的混合走廊扇出，即使所有 outgoing edge 都没有
`path_role`，也必须被识别并失败；只有不带 strict 的 legacy/optional IR 保留兼容放行。

### v1.0.4 Release-Ready Truth Contract（发布状态真值门禁）

- `validation_complete` 表示带 IR 的适用检查全部通过；`release_ready` 表示正式发布认证
  全部通过。两者不是同一个状态。
- `release_ready: true` 只允许由显式 `--release` 且全部 Production Gate 通过时产生。
  普通兼容/开发检查即使 `status: pass`，也必须保持 `release_ready: false`。
- 无 IR 的 Geometry-only 检查与带 IR 但检查失败的结果，`validation_complete` 和
  `release_ready` 都必须为 `false`。
- `delivery_ready` 表示最终成品可交付，真值必须是：`release_ready == true`、视觉回执绑定
  当前成品、图型检查项完整，且 `visual_review.status == pass`。它不等于真实用户验收或生产结果。
- 计算关系是：`delivery_ready = release_ready AND visual_receipt_bound_to_current_artifact
  AND required_visual_checks_complete AND visual_review.status == pass`。
  若要声明成品可交付，使用 `--visual-receipt review.yaml` 提供实际查看过的 SVG/PNG、
  `sha256` 和视觉检查结果；没有视觉回执时只能保留 `delivery_ready: false`。

### v1.0.3 Release Maturity Contract（发布成熟度门禁）

- `scripts/check_diagram.py --release` 对 Flowchart/Swimlane 强制要求
  `diagram.relation_traceability: required`；缺失或 `optional` 都是失败，不得生成
  `release_ready: true`，也不会把 Relation QA 显示成可忽略的兼容跳过。
- 通用 `check_diagram.py --release` 不为 `diagram.type: architecture` 出具发布证明。
  System / AI Architecture 仍是 experimental；Product Capability Matrix 的生产入口
  是 `scripts/build_product.py --from-ir ... --out ...`。
- 上述策略只收紧 `--release`。不带 `--release` 的旧 IR 兼容检查仍可记录 optional
  Relation，但结果不代表发布就绪。

终点语义默认是 `optional`，以兼容旧 IR；需要发布或回放时可声明
`terminal_semantics: required`，此时每个 `type: end` 节点都必须填写合法的
`terminal_role`：`normal_complete`、`blocked`、`waiting`、`handoff_out` 或
`cancelled`。严格模式不强制必须存在 `normal_complete`，也不替代“至多一个 primary
end”的主路径约束；它只把不同终止含义显式化。

### v1.0 Production Render Contract（正式 PNG 的唯一生产入口）

> 这是 **Flowchart / Swimlane v1.0 发布守门**，接手的模型必须先读这里，别直接传 width。

1. **`IR.diagram.target_surface` 是最终展示尺寸的唯一真源**（`readme=900 / prd=1100 / deck=1100 / proposal=1200`，见 `references/diagram-contract.yaml`）；Deck 另按契约检查最大内容高度 `660px`。
2. **正式 PNG 一律调用 `scripts/svgkit.render_from_ir(svg_path, png_path, ir_path)`**：它读 IR → 查契约宽度与二维展示框 → 跑 role-aware Visual Gate → 渲染 PNG。任何 production Builder **禁止**自行硬编码 `target_surface` 或 `width` 传给 Renderer。
3. **`render_svg_to_png(width=…)` 与 `render_svg.py --width` 仅作手工/测试 override**；未知/缺失 surface 一律 `ValueError(surface-gate)` fail-fast，禁止静默落到 1240。
4. 基线回归（`evals/regression_runner.py`）覆盖 Geometry + Semantic + Layout + **Surface Visual Gate**；
   当 IR 声明 `relation_traceability: required` 时，回归器追加 Relation QA 并将其纳入 `overall`，
   关系缺失、节点标题或端点/标签不一致都会使发布回归失败。IR 文件缺失 = **Release Hard-Fail**，
   不得跳过语义、布局、关系或展示位检查；legacy `optional` 关系会明确记录为 `SKIP`，不阻断兼容回归。

## 视觉系统（默认基线）

```text
Canvas    极浅灰/白      Node  白         Border 低对比灰
Text      深灰蓝          Muted   中灰

Blue    Primary / Active(主路径)
Green   Success / Pass
Amber   Human Gate / Attention（人工介入）
Red     Failure / Block
Gray    Context
```

- Purple 默认不用，除非真有第五种关键业务语义。
- 字体层级 ≤5 档，字号 11–18px（Overview 可到 20）。
- **Legend 默认关闭**。仅当 ≥3 种非标准线型 / 特殊 icon / BPMN / 行业专用 notation 才开启。
- **Badge 类别 ≤3**。Lane 已叫"规则引擎"，节点就别再贴"规则"。冗余 = 噪音。

共享样式表与色板：`references/visual-system.md`。

## Notation：Editorial Product vs BPMN strict

```yaml
notation_mode:
  editorial_product   # 默认。Timer/Error/Human Gate/Success/Rollback 等"产品语义图形"
  bpmn_strict         # 仅当用户明确要求 BPMN 2.0 标准符号
```

- `editorial_product` 不要声称是 BPMN 标准。用户要严格 BPMN 才进 `bpmn_strict`
  （Event / Gateway / Boundary Event / Pool / Lane / Sequence Flow / Message Flow）。
- 完整差异与符号表：`references/notation-policy.md`。

## 标准调用流程

```text
1. 读取本 SKILL.md。
2. ① Router：定 diagram.type 与 rationale。
3. 若 swimlane → 载入 `type-swimlane.md` 与 `swimlane-routing.md`；flowchart → `type-flowchart.md`；架构 → `type-architecture.md`。
4. ② 产出 Semantic IR（yaml）。
5. ③ Storyboard + split gate，确定图集。
6. ④ 依据 layout-system 布局并生成 SVG。
7. ⑥⑦ 跑 scripts/qa_*.py，不通过就修（几何类直接改，语义类回 IR）；发布级图用
   `scripts/check_diagram.py 图.svg --ir 图.ir.yaml --release` 作为最终门禁。该门禁只
   接受带 `relation_traceability: required` 的 Flowchart/Swimlane；Architecture 会被
   拦截，Product Capability Matrix 必须改走 `scripts/build_product.py --from-ir`。
8. ⑧ 按 IR 的 `target_surface` 渲染 PNG，目检；若目标展示框超高，重排或拆图，不继续缩小文字硬塞。⑨ Editorial 删除冗余。
9. ⑩ 交付 Editable + SVG + PNG + IR。
```

## 与 ai-product-lifecycle 的分工（锁死）

- `ai-product-lifecycle` 负责：**什么时候需要什么图**（如第 10 阶段要 To-Be Flow）。
- `product-diagram-design` 负责：**这张图具体怎么画**。
- Lifecycle **只调用**本 Skill，不再自带 SVG 坐标 / Mermaid / 排版 / 线型规则。
- 禁止把绘图细节重新写回产品方法论 Skill。

## 验收门槛

用 `references/scoring.md` 的 100 分制：**≥88 且无 Hard Fail 才冻结 v1**。
Hard Fail（不可用总分抵消）：Owner 错 / 业务路径缺失 / Decision 断路 / Rollback 错 /
Edge 穿 Node / 文字溢出 / 目标尺寸不可读 / BPMN strict 语义错误。

## 测试与回归

- Golden / Negative 样本：`assets/golden/`、`assets/negative/`（各带 `README.md`）。
- 回归 + 未见用例打分：`evals/regression_runner.py`（用法见其 docstring）。
- 新用例：`evals/cases/*.yaml`。

## 文件索引

| 文件 | 用途 |
|---|---|
| `references/diagram-routing.md` | 路由决策细表 |
| `references/semantic-ir.md` | IR 字段定义与建模 |
| `references/storyboard-and-splitting.md` | 分镜与拆图 |
| `references/layout-system.md` | 几何契约/坐标系/走廊 |
| `references/visual-system.md` | 色板/字体/图例 |
| `references/notation-policy.md` | editorial vs BPMN |
| `references/renderer-selection.md` | Renderer 选择 |
| `references/type-flowchart.md` | 流程图规则 |
| `references/type-swimlane.md` | 泳道图规则 |
| `references/swimlane-routing.md` | 泳道生产级端口、扇出/汇入、回传、标签与视觉 QA 契约 |
| `references/type-architecture.md` | 架构图规则 |
| `references/scoring.md` | 评分卡 + Hard Fail |
| `scripts/qa_semantic.py` | 语义 QA |
| `scripts/qa_geometry.py` | 几何 QA |
| `scripts/qa_layout.py` | 布局 QA；按拓扑拆分线性 snake 检查 |
| `scripts/qa_relations.py` | IR↔SVG 节点/标题、边/端点和标签内容追踪 QA |
| `scripts/svgkit.py` | 建模/路由/渲染；**`render_from_ir()` = 生产 PNG 唯一入口** |
| `scripts/render_svg.py` | SVG→PNG 渲染（CLI，须显式 `--width/--surface/--ir`） |
| `scripts/check_diagram.py` | 一键 QA（语义+几何+布局+目标尺寸可读性；`--release` 对 Flowchart/Swimlane 强制严格关系追踪并拒绝 Architecture；无 IR 为局部检查） |
| `scripts/build_product.py` | **Product Capability Matrix 生产入口**（`validate_product_ir → render_product_from_ir → qa_product → surface → PNG`，出品 SVG+PNG+IR） |
| `scripts/qa_product.py` | Product 专属 QA（grammar/bbox/rail/text-budget/surface，22 类真值守卫） |
| `evals/product_mutation_runner.py` | Product Mutation（**22/22 ALL-KILLED** + 正控 0 issue） |
| `assets/product/` | Product 正例 / Generalization Probes 与 IR+SVG 资产 |
| `assets/golden` | 正例 |
| `assets/negative` | 反例 + why_bad.md |
| `evals/regression_runner.py` | 四层核心回归（Geom+Sem+Layout+Surface；required 时追加 Relation；IR 缺失=FAIL） |
| `evals/surface_integration.py` | Surface 集成回归（4 档、Deck 二维框 + fail-fast + missing-IR） |
