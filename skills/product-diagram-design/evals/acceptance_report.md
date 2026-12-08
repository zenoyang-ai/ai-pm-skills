# product-diagram-design — v1.0 FROZEN（Flowchart + Swimlane）

## v1.0.4 Release-Ready Truth Fix（2026-08-27）

- `check_diagram.py` 现在区分 `validation_complete` 与 `release_ready`：带 IR 的普通检查
  即使全部适用 QA 通过，也只返回 `status=pass`、`validation_complete=true`、
  `release_ready=false`；只有显式 `--release` 且 Production Gate 全部通过时才可为 true。
- 新增普通 Flowchart 与实验性 Architecture 两个反例，证明非发布检查不会颁发发布认证。
- 本地契约测试：**30/30 PASS**（含上一轮 28 项和本轮 2 项）。

## v1.0.3 Release Maturity Guard（2026-08-27）

本轮只收发布策略与 IR schema 的 fail-closed 缺口，不修改任何图稿、F04 资产或
Product Renderer。

- `check_diagram.py --release` 现在只为生产 Flowchart/Swimlane 出具发布通过；两类
  图必须声明 `relation_traceability: required`。缺失或 `optional` 会失败并阻断
  `release_ready`，不再以 `relations=skipped (optional)` 冒充发布通过。
- 通用 `--release` 会拒绝 Architecture：System / AI Architecture 保持 experimental；
  Product Capability Matrix 必须使用 `scripts/build_product.py --from-ir` 生产入口。
- `qa_semantic` 新增非空泳道 `owner` 检查，以及 `stages[].id` 唯一/非空和节点阶段引用
  检查；阶段字段整体仍为可选，以保持旧 IR 兼容。
- 新增 5 个发布/schema 回归场景；本地契约测试 **28/28 PASS**。
- 全量验证：Regression **17/17 PASS**；Geometry Mutation **16/16 ALL-KILLED**；
  Architecture Mutation **12/12 ALL-KILLED**；Product Mutation **22/22 ALL-KILLED**；
  Surface Integration **ALL PASS**。
- 已确认不涉及 `assets/`、F04 图稿或 Product Renderer；私有仓库分支保护仍受当前计划/API
  403 限制，不能宣称已启用 required status checks。

> 日期：2026-08-19　版本：**v1.0 FROZEN**（RC4-lite 封版收口，commit 见下）
> 范围：**Flowchart + Swimlane** 生产就绪、正式冻结；**Architecture = v1.1 experimental baseline**（不验收）。

## v1.0.2 Contract Guard Addendum（2026-08-27）

本节记录后续契约加固，不改写下面的历史 v1.0 验收数据。

- `qa_semantic` 现在要求泳道图声明非空且唯一的 `lanes[].id`，每个节点必须用
  `lane` 引用已有泳道；节点级 `owner` 不再作为泳道归属字段；同一泳道内的
  `handoff: true` 会失败。
- 新增 3 个泳道契约 Hardening Test；本地契约测试由 19 项增至 23 项。
- `golden01_swimlane` 与 `u04_tools` 已开启严格 Relation QA，真实回归输出
  `relations=PASS`；其构建脚本会持续生成稳定的 edge id/from/to 元数据。
- `check_diagram.py --release` 缺少 IR 时返回非零；不带 `--release` 的无 IR 行为
  仍保留为兼容的 Geometry-only partial。
- 旧 `neg03` 资产已把错误的泳道类型声明纠正为 Flowchart，并将首节点建模为显式
  start，确保 IR、图型和图形一致。
- GitHub `main` 分支保护已核对，但当前私有仓库计划/API 返回 403，无法启用
  required status checks；CI workflow 仍会在 push/PR 上执行完整校验。

## 0. v1.0 Frozen 状态定性（RC4-lite 最终收口，相对 RC3 commit `18455ef`）

RC3 三大块（swimlane 视觉容器 / route_between 相向路由 / 路由质量门）已真实入库并 10/10 + 13/13。
冻结点不在大改，而在三个封版级组件漏洞（anchor 精确 / label 定位 / surface 真闭环）。RC4-lite 只收这三件，
**不再触碰 Router / IR / Storyboard / route_between / NEG-02 / NEG-03**，修完即冻结。

| 项 | 结果 |
|---|---|
| Regression | **10/10 PASS** |
| Mutation | **16/16 ALL-KILLED**（RC3 的 13 + `off_center_anchor / edge_label_collision / source_egress`） |
| **P0-A Exact Anchor** | `qa_geometry._on_anchor()` 删除 `tol+12` 宽松 fallback；矩/胶囊=四边中点 ±3px、菱形=四顶点 ±3px、圆=圆周 ±3px，无任何放宽；新增 `off_center_anchor`（端点边界上但距中点>3px → FAIL） |
| **P0-B Edge Label** | `svgkit._label_default()` 弃 `pts[len//2]`，改取**最长线段几何中点**并垂直/水平偏移；新增 `label_collision` 检查（label bbox 与任一节点/另一 label 实质重叠 → FAIL）；NEG-01 的「无异常」「是」重建后落线段中点，不再压进右侧 End Node；新增 `edge_label_collision` |
| **P0-C Surface-aware Gate** | `render_svg_to_png(width=None, target_surface=…)` 从 `diagram-contract.yaml` 读真实宽度（proposal=1200 / prd=1100 / deck=1100 / readme=900），release/regression 不再统一 1240；不可读时须减内容/裁 canvas/拆图，禁止「1240 PASS 后再缩」；golden01/02、NEG-01/02/03、U04 全部按真实 surface 判读 |
| `source_egress` 对称 | `check_source_egress` 上线，与 `target_ingress` 对称（源 far-side 口反向折回穿源体 → FAIL）；mutation `source_egress` |
| 泳道 gutter | **如实降级**：`lane.gutter=20` 在 `type-swimlane.md` / 本报告 / `qa_layout` 仅作 **Style Recommendation**，不再谎称 hard check（泳道可共享边界） |

### RC4-lite 三 P0 的实现与验证

| P0 | 修法 | 验证 |
|---|---|---|
| **P0-A Exact Anchor** | `_on_anchor()` 移除 `abs(py-cy)<=tol+12` fallback；只对比精确锚点坐标 ±3 | mutation `off_center_anchor`（端点 (300,334) 边界上距中点 10px）→ Geometry(anchors) FAIL |
| **P0-B Edge Label** | `_label_default()` 逐段算曼哈顿长度取**最长段中点**；水平段 y−12、垂直段 x+14 偏移；`qa_geometry.check_edge_label_collision` 现解析 **`<rect data-role="edge-label">` 的 bbox**，与所有含 `data-id` 的节点 bbox 做碰撞判断（更保守、可独立于 IR 判定） | mutation `edge_label_collision`（label bbox 压节点 → FAIL）；NEG-01 重建后 `label_collision=[]`、`anchors=[]`、`target_ingress=[]` |
| **P0-C Actual Surface Gate** | `render_svg_to_png(target_surface=…)→_surface_width→contract.visual_gate.surfaces` | NEG-01/02、U04 在 proposal(1200px) 真实 surface 下 `check_readability=True` |

### RC4-lite 几何复查（对三张核心图逐点数字核验，纠正了视觉模型误判）

| 图 | 数字复查 | 结论 |
|---|---|---|
| NEG-01 | 「无异常」label bbox (692,167–748,183) 距最近节点 c 右缘(640) **52px**；「是」(692,657–748,673) 距 pd 右缘/ to5 左缘均 ≥52px；红色异常边 (710,807)→(800,807) 恰为 bk 右中点→e3 左中点、**水平且零偏差** | `label_collision=[]`、anchors 全中、水平贴合，**无几何问题** |
| NEG-02 | 灰回读 y745 / 红异常 y433 彻底分轨 | 已达标 |
| U04 | exception 横轨 **y430**、data 横轨 **y600**，垂直相隔 **170px**（视觉模型误称 10–15px 粘连）；e_exc/a4 入口分别恰落左中点 (456,497)/(180,497) | anchors 精确、线距充足，**无几何问题** |

> 说明：最终三图 PNG 盲审中，视觉模型对 label 间距（±52px 称"压线"）、异常横轨（170px 称"粘连"）、红色边（水平称"对角线"）存在像素级误判；以上全部以 `qa_geometry` 解析出的真实坐标为准复核，均不构成 Must Fix。

## 0a2. RC4.1 Surface Gate Wiring Patch（发布链路真闭环，commit 现为 6d0d8ed 之上）

> 目的：**不再新增任何视觉规则，也不改任何图片**。只把「IR 是 target_surface 唯一真源」
> 真正接到渲染与发布测试上，堵死 RC4-lite 遗留的三处旁路（builder 硬编码、静默 1240、
> regression 缺 Surface 层）。三张核心图 SVG/PNG hash 与此前完全一致（仅目标尺寸元数据维度）。

### 4 个 P0 的修法与验证

| P0 | 修法 | 验证 |
|---|---|---|
| **P0-1 IR 唯一真源** | 新增唯一入口 `svgkit.render_from_ir(svg_path, png_path, ir_path)`：读 `IR.diagram.target_surface` → 查契约 `visual_gate.surfaces` → 得目标宽 → `check_readability` → 渲染。三个 builder（golden/redrawn/unseen）全部改为**先生成/保存 IR、再经 `render_from_ir` 派生 PNG**；`render_svg_to_png(…, target_surface='proposal')` 这种 builder 侧硬编码已彻底移除。`target_surface` 只存在于 IR 一处 | 重跑三个 builder，assets(SVG/PNG) 与 6d0d8ed 提交版 **字节级一致**（`git diff --stat assets` 为空）；10/10 四层 regression 的 `visual_surface.target_surface` 均取自 IR |
| **P0-2 Surface Fail-Fast** | 删除 `surfaces.get(surface, 1240)` 静默 fallback；`_surface_width` 对 missing / unknown surface 一律 `raise ValueError`；`render_svg_to_png` 缺 `target_surface` 也无显式 width 时抛错，不再默认 1240 | `surface_integration`：`''`、`proposla`(typo)、无 surface 无 width、IR 缺 `target_surface`，四者全部 Hard-Fail |
| **P0-3 四层 Regression** | `regression_runner` 在 geometry/semantic/layout 后新增第四层 `visual_surface`：从对应 IR 读 `target_surface` → 契约宽 → `render_svg.check_readability`；`overall = geometry ∧ semantic ∧ layout ∧ visual_surface`；`run_summary.json` 记录 `target_surface / target_w / scale / 各文字角色最小 rendered px / threshold / pass` | `evals/run_summary.json` 每 case 含 `visual_surface`，golden01 记 `target_surface=proposal, target_w=1200, scale=0.857, node_title.min_rendered=12.0(≥11), edge_label=9.0(≥9), lane_sub=9.0(≥9)` → PASS。此后「10/10 PASS」= 几何+语义+布局+Surface Gate **四层**全过 |
| **P0-4 Surface 集成回归** | 新增 `evals/surface_integration.py`：用最小合成样例覆盖 **readme=900 / prd=1100 / deck=1100 / proposal=1200** 四 surface 都可解析且可读；missing/unknown 必 Hard-Fail；**IR 档位错配**（design 1400 但 IR 标 readme）必 FAIL、标 proposal 则 PASS。不扩任何视觉 mutation | `surface_integration.py` 退出码 0：ALL PASS |

### 其余收口

- `render_svg.py` CLI：必须显式给 `--width / --surface / --ir` 之一；`--ir` 从 IR 读 surface；裸默认 1240 已禁止（打印 ERROR 退出），不再构成旁路。
- `check_edge_label_collision` 文档表述已修正：真实实现为解析 `data-role="edge-label"` 的 rect bbox 与所有节点 bbox 碰撞判断，不是 data-id 严格匹配（保留保守语义，独立于 IR）。
- 上述完成后，本节对「Surface-aware regression 闭环」的声明才成立——此前（RC4-lite）仅完成 Gate 算法与三图判读，并未把 surface 接入 regression 与 builder 真源。

### v1.0 Final Release Guard（Repository 工程冻结收口，在 `70c9f77` 之上）

> 只封发布守卫，不再碰任何图 / 路由 / 视觉。三项全部通过后，`run_summary` 的「10/10」= 几何+语义+布局+Surface Gate 四层 + 缺失 IR 也必 FAIL。

1. **Regression 缺失 IR = Hard-Fail**：`regression_runner` 中 IR 文件不存在时，semantic/layout/visual_surface 全部置 `pass=False` 并记 `required IR missing`，整 case FAIL——不再 `pass=None` 被 `overall` 忽略、只留 Geometry 也判绿。
2. **Production Render Contract**：根 `SKILL.md` ⑩ 节新增 v1.0 渲染契约——`render_from_ir(svg,png,ir)` 为正式 PNG 唯一生产入口、`IR.diagram.target_surface` 唯一真源、Builder 禁硬编码 surface/width、`render_svg_to_png(width=…)`/`--width` 仅测试 override。
3. **Surface 集成测试卫生**：`surface_integration._chip` canvas 高度 300（容纳 end 底部 y=218）、raw SVG height 140（容纳 y=110 边标签）；missing/unknown surface 改为对**真实存在的 SVG fixture** 精确断言抛 `ValueError` 且消息含 `surface-gate`（不再 `except(ValueError,OSError)` 把文件缺失误判为通过）；并新增 missing-IR-file 集成断言 Regression 必 FAIL。
4. 顺手：`render_from_ir()` 改只传 `target_surface=surface` 给 `render_svg_to_png()`，让 provenance 显示 `surface:…` 而非 `explicit-width-override`。

验证：四层回归 10/10、mutation 16/16、surface 集成（4 档 + fail-fast + missing-IR）全 PASS、unknown/missing surface 必 `ValueError(surface-gate)`、assets 零 diff。三项收口后 **Flowchart + Swimlane v1.0 正式终结**；仅剩未来可选的 CI（GitHub Actions 跑三套 e2e），列为 P1 非阻塞。

## 0b. RC3 状态定性（历史，相对 RC2 commit `3add353`）

RC2 推荐冻结，但其自设前置条件「四图盲审」未通过——实际盲审暴露了组件级路由 Bug。本轮只做
**RC3 三个 P0**，不改方法论，只补上「Semantic 正确 → Layout 正确 → **Routing 正确**」的最后一层。

| 层 | 定性 | 依据 |
|---|---|---|
| 方法论（Router / Storyboard / 图形选择 / 视觉纪律） | **定稿，92+** | 同 RC1/RC2，无发散 |
| 泳道视觉容器（P0-1） | **已升级** | `add_swimlane` 完整 panel（淡底 + 1px 完整边框 + Owner Header + Header 分隔线）；节点不再仅「未越界」，而是**明显待在 Lane 内**（`inner_padding≥24px`、Header→首节点≥20px 硬检查已上线；Lane gutter 20–24px 为 **Style Recommendation**，不做硬检查） |
| 路由引擎（P0-2） | **已升级为 route_between()** | `_relative_ports` 按相对方向**自动选相向 facing 端口**（右→左/左→右/下→上/上→下），禁止手工 `a.right→b.right` 反向口；布局层横向配对**对齐 center-y**、纵向配对**对齐 center-x**（第一性原理：能靠节点对齐解决，不靠 Edge 加折点）；生成后 `_clean_pts` 统一去重 / 去零长 / 折叠共线 |
| 路由质量门（P0-3） | **已上线** | 新增 `target_ingress`（目标只能在最后一点被触碰，禁止 far-side 入框兜远锚点）、`micro_jog`（首/末 stub<24px 后立即转弯→Hard-Fail）、`edge_near_overlap`（平行长轨 <16px 挤团）、`zero_length`；layout 新增 `lane_inner_padding` |
| Mutation | **13/13 ALL-KILLED** | 相对 RC2 的 9 项新增强制覆盖 `wrong_side_target / micro_jog / edge_near_overlap / lane_inner_padding` |
| Regression | **10/10 PASS** | 全量 builders 迁移 `route_between` + `add_swimlane`，三张标红图红框问题消除 |
| 结论 | **可冻结 Flowchart + Swimlane v1.0** | 满足 RC3 验收表：10/10 + 13/13 + Anchor 合法 + Wrong-side ingress=0 + Zero-length=0 + Micro-jog=0 + Edge-near-overlap=0 + Lane-pad 全部达标 |

### RC3 三个 P0 的实现与验证

| P0 | 修法 | 验证 |
|---|---|---|
| **P0-1 Swimlane Visual Container v2** | `svgkit.add_swimlane()`：完整 panel（淡底 + 1px 边框 + Owner Header + Header 分隔线），`data-lane=<id>` 供 `qa_layout` 读取；`qa_layout` 新增 `lane_inner_padding`（节点距 Lane 四边≥24px，Header→首节点≥20px） | NEG-02 / U04 泳道节点全部满足内边距；新增 mutation `lane_inner_padding`（压边<24 → FAIL） |
| **P0-2 Route Engine v2** | 新增 `route_between(source,target,via=…)`：`_relative_ports` 自动 facing 口 + `_rotate2` 长段贴端 + `_clean_pts` 后处理（去重/零长/共线折叠）；**布局层配对节点 center-y/center-x 对齐**后走单水平/垂直线 | NEG-02 撤回→回滚、U04 需调用工具→并行调用、全部横向 handoff 均单直线；历史 U01/02/03/05 的 micro-jog 全部由节点对齐消除（回归 10/10） |
| **P0-3 Route Quality Gate** | `qa_geometry` 新增 `target_ingress / micro_jog / edge_near_overlap / zero_length`；`qa_layout` 新增 `lane_inner_padding` | U04 `t1.right→exc1.left` 正确相向入框、NEG-02 灰回读(底部 y745 / 左 x55 轨)与红异常(y433)彻底分离（无近重叠）；mutation 9→13 全捕捉 |

### RC3 三张标红图的具体整改

- **NEG-01（Flowchart）**：保持 Flowchart + Rule Group，**不强行改回泳道**。去掉入口/分支狗腿，决策三出线分 y 轨，横向/纵向配对对齐直连。
- **NEG-02（泳道）**：三 Lane 保留。灰「回读实价」改走**数据泳道右侧 gutter x1300 放下→底部走廊 y745→左 x55 轨→进入 a3.left**（避开 past 贴 hu 右边界 1220 的下穿）；红「失败/超时」走顶部 y433 直进 human；「撤回→回滚」节点 cy 对齐单水平直线（消除 13px 微折）。
- **U04（泳道）**：`需调用工具? → 并行调用工具/API` 两节点 center-y 对齐**横向直连**；`并行调用→重试后仍失败` `t1.right→exc1.left` 相向直线；「转人工接管」向 Lane 内缩至左右内边距=24px；灰色「返回结果」走底部轨道 y600、红色「重试已尽」走中部轨道 y430，完全分轨。

### 修复的 RC3 开发期缺陷
- **neg02 data 回读贯穿 hu**：原 `via=[(1300,745),(55,745),(55,433)]` + `source_port=right` 因 `_rotate2` 先竖直，在 x1220（hu 右边界）垂直下降 → 贴 hu 下穿。改为**先水平到 x1300 再下**（`via=[(1300,345),(1300,745),(55,745),(55,433)]`），干净落入右侧 gutter。
- **U01/02/03/05 micro-jog**：根因都是横向配对节点 center-y 未对齐 → `_rotate2` 竖直优先，末段水平 stub 短于 24px。按「能靠节点对齐解决」全部在布局层对齐 center 后消除；U02 `a2→aexc` 异常走廊降到 a2 中心高度之下再垂直入顶口，避免从错误一侧穿进目标 bbox。

---

# v1 Release Candidate（RC2）验收报告

> 日期：2026-08-19　版本：**v1 RC2（推荐冻结 Flowchart + Swimlane v1.0）** → 已被上方 RC3 取代
> 范围：**Flowchart + Swimlane** 生产就绪；**Architecture = v1.1 experimental baseline**（本版不验收）。

## 0. RC2 状态定性（本轮收口）

| 层 | 定性 | 依据 |
|---|---|---|
| 方法论（Router / Storyboard / 拆分 / 视觉纪律） | **定稿，92+** | 同 RC1，无发散 |
| 自动 QA 系统（Geometry/Semantic/Layout） | **收口** | **10/10 回归 + 9/9 mutation + 正控 PASS** |
| Surface-aware Visual Gate | **真闭环** | 生产渲染路径不再旁路；按角色分别判读（title/node_title/node_desc/edge_label/lane_sub） |
| Composition + Lane Container | **已装** | 内容 bbox 居中判读 + lane containment 硬检查；NEG-01 已 recenter、U04 节点全落泳道 |
| 能力声明 | **已诚实化** | SKILL metadata：Architecture=v1.1 experimental；未实现的 QA 宣称已改人工目检；SSOT 生产 fail-fast |
| 结论 | **可冻结 Flowchart + Swimlane v1.0** | 建议以本报告 + 四图盲审（NEG01/02/03 + U04）作为最后签字依据 |

### 本轮 3 项 P0（相对 RC1 commit `ca3d297`）的实现

| P0 | 修法 | 验证 |
|---|---|---|
| **P0-A Visual Gate 真闭环** | `svgkit.render_svg_to_png` 先 `check_readability` 再渲染，三个 builder 全部走同一门；`check_readability` 改**按角色**判读（阈值来自契约 `visual_gate.min_rendered_px`），不再只查正文 | 四图 @1240 全角色 `[ok]`；@800 触发任一角色 Hard-Fail；新增 mutation `small_label`（正文可读但 edge-label 不可读 → FAIL） |
| **P0-B Composition + Lane Container** | `qa_layout` 新增 lane containment（节点必须完全位于 Owner 泳道；容差方向修正）+ composition 居中/利用率 WARN；`NEG-01` 调 `Diagram.recenter()` 消除左重；`U04` 加 `data-lane`、节点全部重排落于泳道并避开数据回边穿透 | 10/10 回归含 U04 geometry/lane 全 PASS；NEG-01 内容中心=700 精确居中；新增 mutation `lane_containment`（节点落出泳道 → FAIL） |
| **P0-C 能力声明收口** | SKILL.md：Architecture 标 v1.1 experimental、Sequence/State/DataFlow 标 v1.2 路线图；删“交叉/弯数已实现”宣称改为人工目检兜底；`diagram_contract.py` 生产 fail-fast（允许测试兜底仅限显式 `allow_defaults=True`/环境变量） | 文档级改动，已随库提交 |

### 过程中修复的开发期缺陷（RC2 自检发现）
- `svgkit._shift_block`：path/points 正则错用 `group(1)`（字面量 `d=`）而非内容 `group(2)`，且 `d="` 被 `data-kind="` 的 `kind=` 误匹配、`shd` 丢前置空格导致属性非法 → 已修，negative 三图可正常渲染。
- `qa_layout` lane 容差方向写反（贴边节点被误报）→ 修正为“仅超出泳道边界大于容差才报警”。

---

# v1 Release Candidate（RC1）验收报告

> 日期：2026-08-18　版本：**v1 RC1**（非冻结） → 已被上方 RC2 取代
> 范围：**Flowchart + Swimlane** 生产就绪候选；**Architecture = v1.1 baseline**（本版不验收）。

## 0. 状态定性

| 层 | 定性 | 依据 |
|---|---|---|
| 方法论（Router / Storyboard / 拆分 / 视觉纪律） | **定稿，90+** | 图型选择、Overview+Details、泳道=Owner、异常走廊等已成规范 |
| 三张旧丑图重画方向 | 明显成功 | NEG-01/02/03 图型与信息结构已改对，不再是换皮 |
| 自动 QA 系统 | 已收口，待独立视觉确认 | 三层 QA + mutation 全捕捉；但"画对了没/画得好不好"仍需真人/独立 reviewer 复核 |
| 结论 | **v1 RC1** | Flowchart/Swimlane 仅差"独立视觉复核"这最后一关即可冻结构 |

## 1. 完结的 P0 收口（本 RC 相对 c55e6a6 的修复）

| P0 | 修法 |
|---|---|
| Y 轴溢出漏检 | `qa_geometry.check_overflow` 现检查 `y≥Y_MIN` 且 `y+h ≤ height-safe_bottom`，edge 所有点同检 |
| 死循环误 PASS | `qa_semantic` 改**从所有 End 反向可达**，不与 End 连通的成员一律 closure FAIL |
| 外部调用失败出口 | 外部/人工交互必须在该交互节点或**直接后继(确认/回读)节点**带 exception/timeout/失败；否则 failout FAIL |
| Layout 名存实亡 | `qa_layout` 用 **data-id ⇄ IR.id 关联**；实现异常穿主走廊 / handoff 跨度 / 反向回切；soft 项降为 Warning 并诚实标注实现边界 |
| SSOT 漂移 | 共享数值进 `references/diagram-contract.yaml`，`svgkit / qa_geometry / qa_layout / render_svg` 全部读契约 |
| 边标签不居中 | `svgkit` 标签背景宽 = 文字宽 + padding，文字=背景几何中心对齐 |
| 目标尺寸不可读 | `render_svg` 解析真实最小 font，正文 rendered pt < 契约 `visual_gate.min_body_pt`(11.0) → Hard-Fail |
| U04 Owner 错误 | 收敛为 Agent + 工具执行层两泳道；`重试后仍失败`归 tool、`转人工接管`归 agent(end)；SVG/PNG/IR 已重生成 |
| NEG-03 详图假 End | `→详图 A/B` 由 end 节点改为背景参考标记；IR 清除假 end |

## 2. 三层 QA 回归（evals/regression_runner.py，10/10 PASS）

| case | 图型 | 类别 | geometry | semantic | layout |
|---|---:|---|---:|---|---:|
| golden01_swimlane | swimlane | golden | PASS | PASS | PASS |
| golden02_duallink | flowchart | golden | PASS | PASS | PASS |
| neg01_flowchart | flowchart | negative | PASS | PASS | PASS |
| neg02_swimlane | swimlane | negative | PASS | PASS | PASS |
| neg03_overview | flowchart | negative | PASS | PASS | PASS |
| u01_moderation | flowchart | unseen | PASS | PASS | PASS |
| u02_ingest | flowchart | unseen | PASS | PASS | PASS |
| u03_refund | flowchart | unseen | PASS | PASS | PASS |
| u04_tools | swimlane | unseen | PASS | PASS | PASS |
| u05_procure | flowchart | unseen | PASS | PASS | PASS |

结果 JSON：`evals/run_summary.json`。
> 注：`layout` 层的 PASS 是**启发式硬检查**（snake/handoff 跨度软项以 Warning 呈现），不代表"审美已经全面通过"。

## 3. Mutation 测试（evals/mutation_runner.py，7/7 捕捉）

每种突变故意注入缺陷，证明 QA **不是无条件放行也不是无条件失败**（正控：未突变的 golden02 三层全 PASS）。

| 突变 | 期望 | 结果 |
|---|---:|---:|
| 节点压到画布底部安全区外 | Geometry FA | PASS(捕到) |
| 与 End 断开的纯死循环 | Semantic closure FAIL | PASS(捕到) |
| 边终点落在锚点之外 | Geometry anchors FAIL | PASS(捕到) |
| 边直穿无关节点 bbox | Geometry line_through FAIL | PASS(捕到) |
| 外部调用无任何失败出口 | Semantic failout FAIL | PASS(捕到) |
| 异常横段穿透主走廊 | Layout ≥ WARN/FAIL | PASS(捕到) |
| 目标尺寸下正文过小 | Visual Gate FAIL | PASS(捕到) |

## 4. 新旧对比（Negative → 重画）

| 原图 | 重画版 | 结果 |
|---|---|---|
| neg-01 阶段4 决策风控（决策臭长、规则爆开） | 归因→调价建议→**规则集 5 道收敛**→拦截出口 | 结构正确，PASS |
| neg-02 阶段6 执行回读（蛇形、跨层穿节点） | **三泳道有脊柱**，happy path 竖直、回读走底、回滚/转人工走外围 | 结构正确，PASS |
| neg-03 七阶段端到端（一图塞 7 阶段） | **七阶段 Overview**，每阶段 1 动作，阶段 4/6 指向详图标注 | 结构正确，PASS |

> 详图引用已从"业务终态"改为轻量参考标注，不再为过 QA 把引用建模成 End。

## 5. Unseen 泛化：可信评级（诚实声明）

五个 Unseen 全部通过三层结构回归。但**视觉/语义泛化的 96–97 分自评不被采信为冻结证据**——那是生成模型自评，非独立盲审。本轮改判：

> **结构回归通过（5/5）；视觉/语义泛化待独立 reviewer 按 PNG 盲审。**

数据仍受客观约束：所有 Unseen 在 `assets/unseen/*/`，U04 已修正 Owner，PNG 已在目标宽度 1100（正文 ≥ 11pt）重新渲染。

## 6. 文档可信度修正

- ✅ 示范图计数由「9」修正为**10**（2 Golden + 3 Negative + 5 Unseen）。
- ✅ Architecture 状态：本 SKILL 顶部声明与 `type-architecture.md` 统一为 **v1.0=Flowchart+Swimlane 候选、Architecture=v1.1 baseline**。
- ✅ Acceptance 不再宣称"确定性保证"覆盖所有审美维度；各 QA 层的真实能力已在其模块 docstring 中诚实声明。

## 7. 运行与复核

```bash
cd /path/to/product-diagram-design
python3 evals/regression_runner.py                    # 当前回归清单（含 Surface；strict IR 另含 Relation）
python3 evals/mutation_runner.py                      # 7 突变必须全部被捕捉
python3 scripts/render_svg.py assets/unseen/u04_tools/u04_tools.svg /tmp/u04.png --width 1100
```

## 8. 冻结前置（通过后才能把 v1 RC1 → v1.0）

1. 独立视觉 reviewer 盲审 NEG-01 / NEG-02 / NEG-03 + U04 四张 PNG，确认无组件级视觉 bug（边标签、底部/顶部安全边距、间距）。
2. 若通过 → Flowchart + Swimlane v1.0 定稿。
3. 之后另开 **v1.1 Architecture**：新增 Product/AI-Agent 架构，覆盖 layered / nested / system boundary / capability map，避免所有架构图退化成六层同心。
