# Swimlane Routing Contract — 生产级泳道图专项规则

这份文件解决一个具体问题：已经确定要用泳道图之后，如何让“谁负责什么、
哪里交接、分支怎样展开、结果怎样回来”在一张图里读得清楚。

它是通用规则，不是某个项目的坐标模板。几何数值以
`references/diagram-contract.yaml` 为唯一真源；F11 To-Be V1 只能作为 Golden
示例，不能把它的 lane 名称、节点坐标或回传方向复制成默认答案。

## 1. 先守住问题本身

泳道图的第一性原理不是“每个角色占一列”，而是：

```text
真实责任 Owner
→ 真实交接
→ 可追溯的执行/数据/异常关系
→ 在目标展示尺寸下仍能读懂
```

进入布局前先确认：

- `diagram.type: swimlane`，且至少存在两个真实 Owner/Lane，责任边界、跨 Owner 关系或交接是核心阅读信息；
  通常至少有一个有意义的跨 Lane 关系，但不以固定 handoff 数量作为路由硬门槛；
- `lanes[]` 的顺序来自读者的责任阅读顺序，不是自动按名称排序；
- 每个节点只归属一个 lane，节点不能为了凑版式跨泳道；
- `handoff: true` 只表示责任转移，不把单纯的数据传输误写成交接；
- 分支组显式声明是 `serial_required`、`independent_reorderable` 还是
  `parallel`。只有确实要表达运行时并发时，才声明 `concurrency_claim: declared`；
- 图上只表达当前范围。非本图范围写在 IR/图注，不要在主流程顶部堆免责声明。

### 1.1 术语真源：只复用 Semantic IR

路由文档不另造一套字段。下表是当前 Semantic IR 的 canonical 名称，布局器、QA 和示例都必须
沿用它们：

| 概念 | Semantic IR 真源 | 约束 |
|---|---|---|
| Lane / Owner | `lanes[].id`、`lanes[].owner`、`nodes[].lane` | 节点只引用已声明的 lane；Owner 写在 lane 上 |
| 责任交接 | `edges[].handoff` | 只有责任转移才为 `true`；数据回传不自动算 Handoff |
| 分支执行方式 | `diagram.branch_groups[].execution` | 只用 `serial_required`、`independent_reorderable`、`parallel` |
| 并发声明 | `diagram.branch_groups[].concurrency_claim` | 只用 `none`、`declared`；`parallel` 必须为 `declared` |
| 关系类型 | `edges[].type` | 只用 IR 已定义的 `control`、`data`、`exception`、`timeout`、`message` |
| 路径角色 | `nodes[].path_role`、`edges[].path_role` | 共用 `happy_path`、`secondary`、`exception`、`rollback`、`retry`、`async`、`feedback`；边级优先 |

`independent_reorderable` 只表示分支之间可以调整顺序，不等于运行时同时执行；只有
`execution: parallel` 且 `concurrency_claim: declared` 才能对外声称并发。不要另造
`reorderable`、`independent`、`relation_type` 等别名。

`edges[].type` 与 `path_role` 是两个维度：前者说明关系是控制、数据、异常、超时还是消息，
后者说明该关系应进入主、次级还是外围走廊。Renderer/Layout 必须按
`edge.path_role > 可安全推导的 edge.type > source/target context` 的顺序取路由角色。
同一节点存在不同走廊的多条出边时，发布级 IR 必须给这些出边显式写 `path_role`，不能只靠节点角色猜。
完全没有边级 `path_role` 的历史 IR 只有在 `relation_traceability: optional` 的兼容模式下放行；
严格发布模式遇到混合走廊多出口时，即使一条边都没有填写，也必须失败。迁移一个多出口图时，
不得只补其中一条边，应把同一混合多出口的全部边一次补齐。独立的 `feedback` 回传边不得在
中段互相穿越；若多条回传有意汇入同一个汇总节点，可以作为 fan-in 收口，但仍要保持各自走廊可读。

如果把所有 Owner 叠回一条线，信息几乎没有损失，就应该回到 Flowchart；不要为了
“看起来像企业流程”而使用泳道。

## 2. 端口与连线的共同语言

### 2.1 默认端口

所有矩形、胶囊节点只从四边中点出入：`TopCenter`、`BottomCenter`、`LeftCenter`、
`RightCenter`；菱形只从四个顶点出入；圆形事件从圆周接入。

默认采用“相向端口”：

- 目标在下方：源 `BottomCenter` → 目标 `TopCenter`；
- 目标在右方：源 `RightCenter` → 目标 `LeftCenter`；
- 目标在左方：源 `LeftCenter` → 目标 `RightCenter`；
- 目标在上方：源 `TopCenter` → 目标 `BottomCenter`。

只有为了明确的外围回传、异常走廊或人工接管，才允许显式覆盖默认端口。覆盖时要
能说明“为什么这个端口面向走廊”，不能把某个项目里好用的 `RightCenter` 固定成
所有回传的规则。

### 2.2 几何 Junction

扇出/汇入需要的纯几何接头不是业务事件：

- 只为改变线的方向服务的 Junction 默认不可见；
- 不要画一个圆，再用多条线绕圆制造“看起来很专业”的结构；
- 真正代表业务事件、队列、等待或状态变化的节点才渲染成可见形状；
- 语义关系仍要留在 IR 中，不能为了不显示 Junction 而删除可追溯关系。

所有连线保持正交，首段/末段不要刚离开节点就急转弯。几何检查通过后，仍需人工
看一遍是否出现短狗腿、线穿文字或线贴着节点边缘擦过的情况。

如果图中声明了不可见的几何 T 接头，可在 SVG 中使用
`data-t-junction`、`data-x`、`data-y` 和逗号分隔的 `data-edges` 关系 ID；
QA 会要求所有被声明的边在允许断距内经过该点。没有声明时，不为旧图凭空增加 T 接头假设。

## 3. 三个可复用路由模板

### 3.1 判断节点

标准结构是：

```text
上游
  ↓
菱形判断
  ↓（条件标签放在线段中部偏外侧）
下一节点
```

要求：

- 菱形下尖到下一节点上边保留契约中的最小呼吸距离；优先使用契约的推荐区间；
- `是/否/确认结果` 标签放在所属线段中部，不放在菱形尖角、箭头头部或目标框上；
- 标签和箭头不能互相遮挡。线段很短时，移动标签或拉开节点，不要把标签硬塞在线上；
- 每条 decision 出口都要有条件，出口不超过三个；
- 失败、拒绝、等待要进入明确的异常/等待终态，不能只画一条“看起来回去了”的线。

### 3.2 扇出 / Fan-out

推荐唯一主干模板：

```text
分流节点
  ↓
一条连续竖向主干
  ├──→ 分支 A
  ├──→ 分支 B
  └──→ 分支 C
```

- 主干从来源节点下方直出，再以 T 形横向送出分支；
- 分支顺序按 IR 或业务阅读顺序固定，不由渲染器随机重排；
- 三条分支如果只是“可以并行设计”，写成“独立分支/顺序可调”，不要暗示已实现
  真实并发；
- 只有当调度器、执行状态和评测都支持同时运行时，才写“并行执行”；
- 主干在最后一条分支处结束，不留一截无业务意义的尾巴；
- 不要让三条线从源节点同一个侧边挤出，也不要让源节点先右拐再回到同一列。

### 3.3 扇入 / Fan-in 与结果回传

推荐结构是“分支各自处理，统一回传，单点收口”：

```text
分支 A ─┐
分支 B ─┼→ 外围回传走廊 → 汇总节点
分支 C ─┘
```

- 每个分支的成功结果从计算/检查节点面向回传走廊的一侧离开；
- 所有回传先进入一条共享走廊，再由一条最终可见箭头进入汇总节点；
- 回传走廊放在碰撞最少的一侧，可以是左侧、右侧或下方，不能预设方向；
- 回传线使用辅助数据/反馈语义，颜色要比主控制流弱但不能淡到看不见；
- 分支失败在本分支就地落到“暂不生成建议/转人工”等明确终态，不要把失败线混进
  成功回传；
- 不要为每条反馈都画一条阶梯线进入汇总，也不要把多条反馈线画成没有主次的线团。

## 4. 人工确认闭环

把业务风险和技术路径分开表达：

```text
汇总结果
  ↓
是否超出运营处理范围？
  ├─ 否 → 运营确认 → 记录结果
  └─ 是 → 主管确认
             ├─ 否 → 待主管处理
             └─ 是 → 记录结果
```

- 正常范围的确认应尽量回到运营 Owner；
- 超阈值/高风险应进入主管 Owner，并在主管泳道内完成确认；
- 主管拒绝/未确认直接进入等待终态，避免绕一大圈再回到等待框；
- 主管通过应从面向记录节点的一侧进入记录，优先短正交路径；
- `确认结果` 只标记真实的确认关系，不要把同一个标签复制到多条不相关的线；
- 记录节点要保留异常、人工调整、版本或反馈等追溯信息，但不要把日志字段堆在
  主流程图上，字段细节放契约/PRD。

## 5. 视觉收口规则

### 5.1 信息层级

- 泳道 Owner 名称与副标题水平、垂直居中；
- 所有节点文字在自己的框内水平、垂直居中，不因一行/两行切换而偏上；
- 主控制流最醒目；反馈/数据回传次之；异常用红色但只强调阻断，不抢走主路径；
- 标题只说明这张图表达什么。边界、版本和“不在本图表达”的内容优先放图注或 IR；
- 不用红框、箭头或额外批注替代流程本身。审查标注属于评审层，不应进入成品图。

### 5.2 空间关系

- 节点之间先拉开呼吸，再考虑缩小；
- 标签与线段保持稳定偏移，标签盒不盖住箭头头部；
- 线从节点中部进入/离开，不从角落或已有线段中间“抽头”；
- 主干、分支、回传和异常各有走廊；不为了省一点宽度把它们压成一束；
- 出现一个局部线团时，优先重排节点或改成共享主干/共享回传，不靠继续加折点解决。

## 6. 规则等级：HARD / SOFT / VISUAL

三种等级要先分清“是否阻断发布”和“由谁判断”，避免把审美偏好误写成硬门禁：

### HARD（发布阻断）

一旦发现就不能发布，必须修复后重跑 QA。包括：Owner/Lane 错误、业务路径断裂、非中心锚点、
连线穿节点、标签遮住箭头或节点、错误的主管/等待归属、可见的纯几何 Junction、反馈线穿过主路径。
其中能被脚本证明的由机器阻断；脚本无法可靠证明的必须在视觉审查中按 Hard Fail 处理，不能写成
“机器已通过”。

### SOFT（质量警告）

默认不直接阻断，但应在不损害语义的前提下修复：折点略多、回传走廊不是几何最近、泳道留白不均、
Header 对比度偏弱、局部密度不理想。不能把“折点越少越好”硬编码成“超过一折必错”。

### VISUAL（目标尺寸复核）

必须在最终 PNG 的目标展示尺寸下由人或视觉模型判断：文字实际可读性、主线是否压过反馈线、Owner
是否一眼可辨、扇出/汇入是否容易跟读、标签是否贴对线段。机器通过不等于视觉通过；视觉复核未完成时，
只能标记为 `visual_review: pending`。

## 7. 对抗性 QA：按问题域审查

交付前按以下顺序审查。严重度只使用本文件第 6 节的 `HARD / SOFT / VISUAL`，不再引入
单一严重度命名：

### Semantic / Responsibility

- `[HARD]` Owner 错、handoff 虚构、分支顺序改变业务含义；
- `[HARD]` 失败没有终态，人工确认没有闭环，汇总提前成功；
- `[HARD]` 把“设计上可并行”写成“已经真实并发”；
- `[HARD]` 把 V2 写回、回滚或未确认能力混进当前 V1。

### Geometry / Routing

- `[HARD]` 非中心锚点、斜线、线穿节点、节点重叠、目标错侧进入；
- `[HARD]` 扇出 T 接头断裂、主干悬空、扇入没有唯一收口、反馈线横切主路径；
- `[HARD]` 可见的纯几何 Junction；
- `[SOFT]` 菱形与下一框间距偏紧，分支主干有短狗腿，回传走廊不是几何最近。

### Visual / Editorial

- `[VISUAL]` 标签挡箭头、挡菱形、贴错线，或小字在目标展示宽度下不可读；
- `[SOFT]` 每个项目都重新发明颜色、标签盒和泳道 Header；
- `[SOFT]` 为了一个案例把项目坐标写进 Skill，导致其他拓扑不能泛化；
- `[VISUAL]` 只检查 SVG/机器 QA，不看目标尺寸 PNG。

## 8. 发布回执与当前自动化边界

当前 Skill 已能自动检查语义、锚点、正交、重叠、溢出、标签碰撞、lane 内边距、
走廊和关系追踪；全局最优弯折数、阅读速度和“这条线是否最自然”仍需要目标尺寸的
视觉审查。

发布级泳道图在 QA JSON 之外，应在审查报告留下一个最小视觉回执，记录 SVG/PNG 的
`sha256` 和目标尺寸检查结果，例如：

```yaml
visual_review:
  status: pass                 # pass | fail | pending
  target_surface: proposal    # prd | deck | readme | proposal
  source_svg_sha256: "..."     # 当前 check_diagram.py 输入 SVG 的 sha256
  reviewed_asset_path: "final.png"
  reviewed_asset_sha256: "..." # 实际查看资产的 sha256
  checks:
    owner_readability: pass
    happy_path: pass
    fanout_readability: pass
    feedback_readability: pass
    decision_and_labels: pass
    line_dominance: pass
delivery_ready: true           # release_ready + 当前 SVG/审阅资产绑定 + 完整 checks + pass
```

计算关系为：`delivery_ready = release_ready AND visual_receipt_bound_to_current_artifact
AND required_visual_checks_complete AND visual_review.status == pass`。其中
`release_ready` 由机器发布门禁产生；pass 回执必须引用当前输入 SVG 的 `source_svg_sha256`、
实际查看过的 `reviewed_asset_path` 及其 `reviewed_asset_sha256`，并补齐当前图型的 canonical
检查项。没有视觉回执、回执绑定失败或检查项不完整时，只能保留
`delivery_ready: false`，不能靠机器 QA 推断。

这份回执是人工/视觉层的证据，不替代 `check_diagram.py --release` 的机器门禁，也不能把
`release_ready: true` 或 `delivery_ready: true` 解读成已经完成真实用户验收或生产验证。

后续如果继续演进，优先顺序是：

1. 将标签遮箭头、决定节点间距过小、T 接头断裂、悬空主干、反馈线交叉、可见纯几何
   Junction、错误 lane 归属等真实 Badcase 固化为负例；
2. 保持 Golden 与不同拓扑 Unseen 的回归，新增样例前先确认它覆盖了新拓扑而不是只换文案；
3. 再考虑把“折点预算”和“标签在线段中部”做成软警告，避免过早硬编码导致合法图误报。

不要现在引入大型自动布局器、更多图型、图标系统或 F11 专属规则；它们会扩大复杂度，
但不能直接解决“业务语义、责任归属和最短可读路径”这三个根因。
