# Semantic IR — 先建模，再画

**禁止** `自然语言 → SVG 坐标`。任何图必须先经过这一个结构化中间表示。
IR 是给布局器/生成器的"输入数据"，也是给审查者的"可检查事实清单"。

## 1. 顶层结构（YAML）

```yaml
diagram:
  purpose:            # 一句话：读者看完会知道什么。必填。
  audience:           # PM / 工程 / 决策者 / 面试官…
  target_surface:     # prd | deck | proposal | readme
  type:               # flowchart | swimlane | architecture | ...
  detail_level:       # overview | detail | technical
  notation_mode:      # editorial_product | bpmn_strict   （见 notation-policy）
  view_mode:           # 可选：as_is | to_be | comparison | architecture | workflow...
  evidence_scope:      # 可选：historical_fact | reconstruction | new_validation...
  relation_traceability: optional  # --release 的 Flowchart/Swimlane 必须为 required
  terminal_semantics: optional      # optional | required；严格模式逐个校验 end 的 terminal_role
  branch_groups:       # 可选：显式表达分支是串行、可换序还是声明并行
    - id: daily_checks
      entry: n1
      join: n9
      execution: independent_reorderable  # serial_required | independent_reorderable | parallel
      concurrency_claim: none              # none | declared
      branches:
        - id: inventory
          entry: n2
          exit: n3
        - id: ads
          entry: n4
          exit: n5

`branch_groups[].execution` 与 `branch_groups[].concurrency_claim` 是分支语义的 canonical
字段；允许值由 `scripts/qa_semantic.py` 校验。路由文档不得改名或新增别名：
`serial_required` 表示必须串行，`independent_reorderable` 表示可调整先后但不声明真实并发，
`parallel` 只有在 `concurrency_claim: declared` 时才表示运行时并发。边的关系类型使用
`edges[].type`，不是另造 `relation_type` 字段。

# 仅 swimlane / 多泳道
lanes:
  - id: user
    owner: 用户            # 一条 lane = 一个责任 Owner
stages:                  # 阶段带（可选，泳道图水平分组）
  - id: s1
    label: 触发
    goal:                # 该阶段目标

nodes:
  - id: n1
    lane: user           # 引用 lanes[].id；flowchart 无此字段
    stage: s1
    type: task           # task | decision | start | end | event | subprocess | rule_group
    title: 提交工单       # 动词+宾语，单行，≤12 全宽字
    detail: 附截图与描述  # 补充条件/输出；overview 可省略
    importance: primary  # primary | secondary | supporting
    path_role: happy_path # happy_path | secondary | exception | rollback | retry | async | feedback
    terminal_role: normal_complete | blocked | waiting | handoff_out | cancelled  # 仅 end
    collapsible: false   # 能否聚合进规则组

edges:
  - from: n1
    to: n2
    id: e1                 # relation_traceability=required 时必填且唯一
    type: control        # control | data | exception | timeout | message
    path_role: happy_path # 可选；与 nodes[].path_role 共用枚举，发布级多出口建议显式填写
    label: 已提交        # 决策出口必须标条件
    handoff: false       # 是否跨 Owner 责任转移
    priority: 1
```

泳道契约：diagram.type: swimlane 时必须声明非空且 id 唯一的 lanes[]，且每个 lane
必须有非空的可读 `owner`；每个节点必须有且只能用 `lane` 引用已有的 lanes[].id，
不能用节点级 owner 代替。`handoff: true` 只能表示责任转移，同一 lane 内的边不得
标记为 handoff；跨 lane 的数据回传不必然是 handoff。完全没有边级 `path_role` 的历史 IR 只在
`relation_traceability: optional` 的兼容模式下读取；严格发布模式的混合多出口即使一条边都没有
填写，也必须失败。迁移一个多出口图时，一旦开始填写边级角色，就应把同一混合多出口的全部边一起补齐。

阶段契约：`stages[]` 可选；但只要任一节点出现 `stage`，顶层就必须声明 `stages[]`，
每个阶段必须有唯一且非空的 `id`，节点只能引用已声明的阶段。没有任何节点使用阶段
时，可以省略 `stages[]`。

## 2. 两个关键字段

**importance（重要度）**
```text
primary      → 进主路径、占视觉中心、不可省略
secondary    → 说明性动作，可进次级走廊
supporting   → 背景/上下文，可折叠、可移入注释
```
作用：决定视觉层级和删减顺序，不直接定义某条边的路由走廊。

**path_role（路径角色）**
```text
happy_path   → 中心走廊
secondary    → 次级走廊
exception / rollback / retry / async / feedback → 外围走廊
```
作用：表达节点或边在流程中的路径角色。对连线而言，`edges[].path_role` 优先于节点上下文；
当一条节点同时有成功回传和失败出口时，必须用边级字段区分它们。

三个维度不得混用：

- `importance` = 节点的视觉重要度（primary / secondary / supporting）；
- `edges[].type` = 关系是什么（control / data / exception / timeout / message）；
- `path_role` = 节点或边在流程/路由中的角色（happy_path / secondary / exception /
  rollback / retry / async / feedback）。

**terminal_semantics / terminal_role（终点语义）**

默认 `terminal_semantics: optional`，兼容旧 IR。发布或回放图可声明
`terminal_semantics: required`，要求每个 `type: end` 节点填写以下之一：
`normal_complete`、`blocked`、`waiting`、`handoff_out`、`cancelled`。严格模式不要求
一定存在 `normal_complete`，也不改变“最多一个 primary end”的独立约束；它只是把
“完成、阻断、等待、交接、取消”这些终止含义显式交给 QA 检查。

## 3. 建模动作清单（进入布局前请自查）

- [ ] 是否有且仅有一个 `start`？一个主 `end`？
- [ ] 每个 `decision` 的每条出口都标了条件？出口 ≤3？
- [ ] 每个外部调用都有失败出口（重试带上限 → 降级/转人工 → 显式终态）？
- [ ] 若输入材料、SOP 或用户确认提供 SLA/timeout，是否显式建模 Timer/Timeout Edge？若没有依据，
      不得自行虚构超时；`terminal_role: waiting` 可以合法存在而没有 Timeout。
- [ ] 没有悬空节点：所有路径最终收敛到显式 End。
- [ ] `rollback` 都标出回滚到哪个节点、由谁触发。
- [ ] 每个 `handoff: true` 的边都写明"交给谁 / 交什么 / 凭什么"。
- [ ] 每条连续规则链（同 Owner/同输入/同输出）被聚合进 `rule_group`。
- [ ] 泳道的每个 `owner` 非空；节点 `lane` 和 `stage` 都引用已声明实体。
- [ ] 发布级 Flowchart/Swimlane 的 `relation_traceability` 为 `required`。

## 4. 粒度对照

| detail_level | title | detail | 说明 |
|---|---|---|---|
| overview | 动作标题 | 省略 | 每阶段 1~2 个关键动作 |
| detail | 动作标题 | 补充条件 / 输出 | 单步骤链路 |
| technical | 动作标题 | 字段 / API / Rule | 工程视角 |

**文字塞不下 → 删信息或拆图，禁止优先缩字号。**

## 6. Architecture IR（v1.1，`diagram.type: architecture`）

架构图描绘**静态结构 + 少量交互方向**（模块/层/边界/Agent/Tool/Data），与事件流的 `nodes/edges` 语义不同：**没有 start/end/decision/closure**，所以不套用第 3 节流程建模动作清单。

`diagram.presentation_grammar` 决定用哪套 IR 与 Renderer（三选一，不要混用）：

| `presentation_grammar` | 图型 | 生产状态 | IR 小节 | Renderer / QA |
|---|---|---|---|---|
| `capability_matrix` | 产品能力分层总览 | **v1.1 production** | §6.1 | `build_product.py` / `qa_product.py`，入口 `render_product_from_ir()` / `--from-ir` |
| `dependency_graph` | 分层系统依赖图 | v1.1 experimental | §6.2 | `build_arch.py` / `qa_arch.py` |
| `system_boundary` | 边界 + 接口图 | v1.1 experimental | §6.2 | `build_arch.py` / `qa_arch.py` |

### 6.1 Product Capability Matrix IR（`presentation_grammar: capability_matrix`）

**目标 surface 仅限 `prd | proposal | readme`，`deck` 一律禁用**（`qa_product.surface_gate` 硬拒）。
**铁律：`capability_matrix` 的 `dependency_edges` 必须为空（`= 0`）**——这是分层能力总览，不是依赖图；
出现任何 Agent→RAG→DB 业务依赖线即 `wrong grammar`（QA 硬 FAIL，NEG-P01）。

schema 与当前 `assets/product/pg01.ir.yaml` 逐字段一致，是唯一真源：

```yaml
diagram:
  type: architecture
  presentation_grammar: capability_matrix   # 必须，否则走错 Renderer
  architecture_mode: product_capability
  style: layered
  title: 电商运营 Agent · 产品架构总览
  subtitle: 四层业务视图 · 横切安全与治理
  target_surface: proposal                   # prd | proposal | readme（deck 禁用）
  category: golden

layers:                                     # 3–5 层，自上而下
  - id: L1
    title: L1 · 用户触达与交互层
    groups:                                 # 每层 2–4 列能力域
      - id: L1-A
        title: 运营工作台
        tag:                                # 能力域类型徽标（可空）
          text: 规则
          color: '#64748B'
        capabilities:                       # 每组 2–4 张能力卡
          - title: 核心经营指标看板
          - title: 库存与广告预算监控
          - title: 异常预警与待办通知

cross_cutting:                            # 右侧治理 Rail：产品 v1.1 必填且 ≥1 item（缺 Right Rail = QA 硬 FAIL）
  placement: right_rail
  kind: governance
  title: 安全与治理
  items:
    - title: 店铺级数据隔离
      anchor_layer: L1                      # 锚到单层（取该层几何中心）
    - title: 最小权限访问
      span_layers: [L1, L2]                # 跨层带（取 lo..hi 带）
      emph: true                            # 强调色（可空）
    - title: 敏感数据脱敏
      anchor_layer: L4
  # 注：每个 item 必须在 anchor_layer 与 span_layers 间「唯一二选一」，且引用的层 id 必须真实存在；
  #    非法引用 = validate_product_ir Hard Fail（禁止 Renderer 偷偷 fallback）。

mechanism:                                 # 底部核心设计机制卡（可空；存在时必须恰好 4 张，Renderer 按 /4 等分宽）
  title: 核心设计机制
  cards:
    - number: ①
      title: 动静解耦
      description: 确定性指标计算与 AI 生成严格分离

dependency_edges: []                        # 必须为空（capability_matrix 铁律）
```

**Production 一键入口（不自己拼 QA/PNG）：**
```bash
python scripts/build_product.py --from-ir my-product.ir.yaml --out dist/my-product
```
内部依次执行：`validate_product_ir → render_product_from_ir → qa_product → SURF[target_surface].width → 目标尺寸 PNG`；
QA 有任一 issue → exit 非 0（Hard Fail）。

**Product IR 建模自查：**
- [ ] `presentation_grammar: capability_matrix`；`target_surface` 非 `deck`。
- [ ] 每层 `groups` 2–4 列，且**列宽按 `len(groups)` 动态等分**（同层列宽差 ≤2px）；层数 3–5。
- [ ] 每组 `capabilities` 2–4 张，全保真（QA 4 向 bbox：卡 ∈ [列左,列右]×[层 body 顶,层 body 底]）。
- [ ] `cross_cutting.kind = governance/product_rule`，`item` 必须给 `anchor_layer` 或 `span_layers` **唯一一个**；
        且引用的层 id 必须真实存在（缺失层 = Hard Fail）；`cross_cutting` 本身必填且 ≥1 item。
- [ ] `mechanism` 存在时必须恰好 4 张卡（不 5+，v1.1 固定 4 卡布局）。
- [ ] `dependency_edges` 为空。
- [ ] 正确的 `style: layered`；`architecture_mode: product_capability`。

### 6.2 System / AI Architecture IR（`presentation_grammar: dependency_graph | system_boundary`）

```yaml
diagram:
  title:              # RC2：全局图标题（真渲染到顶部预留区）
  subtitle:           # RC2：副标题
  purpose:            # 读者看完会知道什么
  audience:
  target_surface:     # prd1100 | deck1100 | proposal1200 | readme900
  type: architecture
  presentation_grammar: dependency_graph   # dependency_graph | system_boundary
  style: layered      # layered | nested | system_boundary
  architecture_mode: system_ai             # product_capability → 走 §6.1，不要来这里
  layer_order: [体验层, 产品能力层, Agent 编排层, 业务服务层, 数据与外部系统]  # 自上而下

layers:               # layered / 含层带时必填；一条层带 = 一个抽象层
  - id: l_agent
    label: Agent 编排层
    note: 规划 · 记忆 · 上下文

containers:           # 嵌套 / 系统边界盒（任何风格皆可）→ 虚线边界盒 / 实线模块框
  - id: c_gateway
    kind: system      # system(虚线边界) | module(实线模块) | group(弱组)
    title: 网关
    parent: null      # 父容器 id；null = 顶层
                      # 注：container 可跨 Layer（如 Agent 系统边界横跨多层），
                      # 不必挂在单个 layer 上；只有 component 必须挂 layer。

components:           # 一个个可带职责的实体
  - id: n_agent
    title: 运营 Agent
    kind: agent       # agent | service | tool | data | ui | rule | governance
    layer: l_agent    # 所属层（必填，指向 layers）
    container: null   # 所属容器 id（可空）；容器内必有 ≥1 组件
    responsibility: 编排与决策   # 动词+宾语，不堆黑话
    importance: primary   # primary(视觉中心/主访) | secondary | supporting

relations:            # 结构关系，不是事件流
  - from: n_agent
    to: n_tool
    kind: call        # call | read | write | message | depends | auth
    label: 调用
    direction: forward  # forward(从高层到低层/顺依赖) | backward(回升) | sideways(同层)
    type: control     # control(调用) | data(读写) | exception(阻隔/越权)

cross_cutting:        # 横切关注项：误画成普通层 = FAIL
  items:
    - id: cc_sec
      label: 安全 · 权限 · 审计
      kind: governance  # security | observability | governance
      spans: [l_ux, l_data]   # 横跨的层/容器 id，必须真实存在（QA 硬检查）
```

**System/AI 架构建模自查（`qa_arch.py`）：**
- [ ] 每个 `component` 都指向一个存在的 `layer`；`container` 可跨层、可挂 `parent` 容器。
- [ ] 组件实际落在其 `container` 边界内、且落在其 `layer` 的纵向带内（几何 QA）。
- [ ] layered：`layer_order` 自上而下，组件 y 随层序递增；同一组件不被两层带夹住。
- [ ] 嵌套容器完全落在父容器内，不越界（`parent` 与实际几何一致）。
- [ ] 层级/边界用**位置与容器**表达；颜色不作唯一区分，不把 cross-cutting 画成普通层。
- [ ] `system_boundary` 风格必须 ≥1 个虚线边界盒包住其它元素。
- [ ] `architecture_mode=system_ai`：`relations` 按 System Architecture 契约（≤30，`max_relation_total`）；产品概览**不要**到这里来堆依赖。
- [ ] 每条 `relation` 的 `from`/`to` 必须是存在的组件（source_egress / target_ingress 合法）。
- [ ] 密度：单层组件 ≤6、总组件 ≤24；超限下沉或拆"支撑层详图"。
- [ ] 依赖/读写方向一致（自高层往低层 = forward）；`relation.direction` 与真实几何走向一致（QA 硬检查）。
- [ ] 连接线不穿越无关容器（几何 QA Hard Fail）。
- [ ] 法向进出（anchor normality）：top/bottom 锚点最后一段**竖直**进出、left/right 锚点**水平**进出，禁止沿节点边切线出入。
- [ ] global 标题（`diagram.title/subtitle`）与 cross-cutting（`data-cross-cutting`/`data-spans`）必须真正渲染到 SVG，IR 写了图里必须有（QA 硬检查）。

## 7. 审查钩子

IR 应交付出（`diagram.ir.yaml`），作用：
- 换一个模型/工具时，可直接据 IR 重排 SVG，不需要重读业务材料。
- 审查者据 IR 核对：图和业务事实是否一致（语义 QA 的第一输入）。
