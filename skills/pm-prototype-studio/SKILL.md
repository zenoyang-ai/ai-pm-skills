---
name: pm-prototype-studio
description: "从产品需求、PRD、参考截图、草图或已有原型生成可点击 HTML 原型，并按阶段验收、截图回归、Figma 可编辑整理和墨刀 Handoff 交付。用于产品经理做高保真复刻、需求转原型、多参考图混合设计、多页面流程、Figma/墨刀交接或既有原型迭代。"
---

# PM Prototype Studio

把需求变成可运行、可讨论、可编辑、可交接的原型。默认使用 `generation_workflow`，不要因为出现“Agent”字样就引入多 Agent 架构。

## 核心边界

- 只有 `prototype-spec.yaml` 是产品与设计决策的 SSOT。
- HTML 是 Executable Baseline；Figma 是派生的 Editable Design；墨刀是下游导入或 Handoff。
- 不能把截图、草稿、回放、内部使用、Figma Capture 或墨刀清单写成已上线或已交付的业务结果。
- 先解决任务和结构，再补交互，再做视觉；不要一句提示词直接猜完整高保真页。
- 发现冲突、缺失资料、权限不足或不可验证能力时停在事实边界，输出差异和下一步。

## 运行前检查

1. 识别输入：参考图复刻、需求生成、参考图+需求、已有原型迭代。
2. 读取当前项目文件和已有设计系统；不要凭空假设品牌、组件、字体或业务规则。
3. 读取 `references/input-modes.md` 和 `references/prototype-contract.md`。
4. 按需要读取：
   - 参考图/草图：`reference-decomposition.md`、`visual-review.md`
   - 纯需求：`product-patterns.md`、`style-routing.md`
   - Figma/墨刀：`figma-modao-handoff.md`
   - 阶段检查：`design-quality.md`、`qa-gates.md`
5. 先生成或更新 `prototype-spec.yaml`，再运行：

```bash
SKILL_DIR="<当前客户端已加载的 pm-prototype-studio 目录绝对路径>"
python3 "$SKILL_DIR/scripts/validate-spec.py" <prototype-spec.yaml> --json
```

校验失败时修复 Spec，不能直接进入生成。

## Spec 与证据

在参考分析中把属性标成 `observed`、`inferred` 或 `unknown`。图片看不清的内容保持 `unknown`，不要补写成事实。参考图复刻还必须测量关键几何锚点（Rail、Rail 内消息/创作/个人中心的纵向位置、二级侧栏、主网格左/右边缘、首行/次行高度、记录区起点），并检查主内容与相邻导航之间的呼吸区、固定 Rail/Sidebar 的底部安全区和视口裁切；按图片宽高归一化后写入 Spec 的 Token 或 `geometry-audit.json`。宽度、右边缘和主内容起点必须使用不同字段，统一以 CSS 视口左上角为坐标原点。实际值用 `measure-geometry.mjs` 从运行页面 DOM 采集，并用 SHA-256 绑定当前 `dist/index.html`；不要手填一份可以脱离页面继续通过的 actual。不要直接把 Retina 像素当成 CSS 尺寸。

每个组件声明来源：

- `library`：真实设计系统组件。
- `project_local`：项目已有组件。
- `local_new`：确实缺失后新建，必须写 `reason`。
- `primitive`：基础形状或原子元素。

## 生成与门禁顺序

严格按 `G0 → G1 → G2 → G3 → hard-failure fix → refinement ≤ 3 → G4 → G5` 执行：

- G0 Input：确认用户、任务、视口、输入模式、能力、权限和安全边界。
- G1 Structure：用低保真 HTML 验收页面、区域、比例、信息架构和主路径。
- G2 Functional：用可点击 HTML 验收主流程、交互、反馈、必需状态、控制台和资源错误。状态较多时把视图/Tab 状态与瞬时动作状态分开，增加快速连续动作、旧计时器回收、动作结束恢复当前视图的组合回归；ARIA Tab 还要检查 tabpanel 关联与方向键。
- G3 Visual & Content：验收字体、颜色、间距、图标、素材、文案、参考继承和视觉层级；特别检查标题、内容网格和下方列表是否共享稳定的左基线，以及底部工具/头像是否留在安全区内。
- Hard-failure fix：修复构建、JS、404、Overflow、不可点击等确定性错误，不占 refinement 轮次。
- Refinement：只对产品、交互、视觉做最多三轮优化；连续无实质改善或产生回归就停止。
- G4 Editable：Figma Capture 之后检查 Text、Vector/Image、Frame、Auto Layout、组件、Token 和图层命名。
- G5 Delivery：检查 HTML、报告、Manifest、Figma/MoDao 状态和未完成项。

Quality Gate 不等于每次都暂停。遵循 Spec 中的 `review_mode`：`fast` 自动到最后，`standard` 只在会改变方向的歧义上暂停，`strict` 逐 Gate 请求确认。

## Figma 与墨刀

优先派生路径：`HTML Final → Figma Code-to-Canvas/Capture Reference → 组件与 Token 校正 → Figma Editable Gate → 墨刀导入/清单`。墨刀单独按目标路由：要保留可点击流程与组件结构时优先使用 HTML 转原型；已有完整设计资产时优先导入 `.fig`；只需要高保真视觉底稿或前两条路线不可用时，再导入分层 SVG。

存在设计系统时先搜索并复用正确 Library；不存在时创建 `local_new` 并记录原因。Capture 成功不等于 Figma Final；没有权限或工具时标记 `unavailable`/`capture_only`，交付 HTML、Spec、截图和 Handoff，不要伪造链接或状态。

当 Figma MCP 因席位、调用额度或网络限制不可用时，不能停在一段 Prompt：同时生成 `figma-import.svg` 作为 Figma/墨刀可消费的分层 SVG 候选。它必须使用固定 viewBox、语义 `<g id>` 分组、真实 `<text>` 文本节点和 SVG 路径/矩形，禁止把整张截图嵌成唯一 `<image>`。`validate-svg-import.py` 只能证明 SVG 源结构符合约束；浏览器渲染也不能证明目标工具会保留文本、矢量、渐变、分组或编辑能力。只有分别完成真实导入抽检后，才能描述目标工具中的实际结果，不能据此把 Figma 标为 `structured_passed` 或把墨刀标为 `imported_passed`。

Figma 工具调用前先记录账号席位和目标文件；创建空文件成功但后续导入被限流时，Manifest 同时保留 `figma_file_url`、错误原因和 `figma_status: unavailable`，不能把空文件写成已生成页面。

读取 `references/figma-modao-handoff.md` 后再操作任何设计工具。

## 输出

输出目录应包含 `manifest.json`、`prototype-spec.yaml`、`screen-map.md`、`decision-log.md`、`source/`、`dist/`、`prototype.html`、`screenshots/reference|baseline|actual|diff/`、`test-report.html`、`figma-handoff.md` 和 `modao-checklist.md`。主流程标为 `passed` 时还要包含 `flow.json`、`browser-smoke.json`、固定依赖的 `package.json/package-lock.json` 和原始 `test-results/`；Manifest 的 artifacts 必须逐项存在，并至少用 SHA-256 绑定 Spec 与 HTML。参考图复刻还要交付由 DOM 采集的 `geometry-audit.json`；当 Figma/墨刀没有直接写入能力时，仍应生成 `design-handoff.json`、`figma-prompt.md`、`figma-import.svg` 和 `modao-prompt.md`。状态只能使用交付契约中定义的枚举。

用以下脚本做确定性检查：

```bash
SKILL_DIR="<当前客户端已加载的 pm-prototype-studio 目录绝对路径>"
python3 "$SKILL_DIR/scripts/validate-handoff.py" <prototype-output> --json
node "$SKILL_DIR/scripts/measure-geometry.mjs" --url <url> --geometry <prototype-output>/geometry-audit.json --html <prototype-output>/dist/index.html --out <prototype-output>/geometry-audit.json
python3 "$SKILL_DIR/scripts/validate-geometry.py" <prototype-output>/geometry-audit.json --json
python3 "$SKILL_DIR/scripts/validate-svg-import.py" <prototype-output>/figma-import.svg --json
node "$SKILL_DIR/scripts/capture-screens.mjs" --url <url> --out <dir> --name <screen>
node "$SKILL_DIR/scripts/verify-flows.mjs" <flow.json> --json
python3 "$SKILL_DIR/scripts/compare-screens.py" <reference> <actual> --out <diff.png> --json
python3 "$SKILL_DIR/scripts/run-evals.py" --output <prototype-output> --json
python3 -m unittest discover -s "$SKILL_DIR/tests" -p 'test_*.py' -v
```

`verify-flows.mjs` 的相对截图路径按 `flow.json` 所在目录解析，避免从不同工作目录运行时把证据写到错误位置。
Flow 还支持 `expect_attribute`，用于断言 `aria-current`、`aria-selected` 等交互状态语义。
当 Playwright 包与浏览器缓存版本不一致时，可传 `--executable-path '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'`，或设置 `PLAYWRIGHT_CHROME_PATH`；报告必须保留实际使用的浏览器路径，不能把浏览器启动失败误写成页面测试失败。

## 复杂度路由

默认 Vanilla/单页 HTML。满足两个以上条件才使用 React + TypeScript + Vite：三个以上 Screen、复杂共享状态、复杂表单、大量重复组件、路由、多 Drawer/Modal 或完整 Flow 测试。必须保证 `dist/index.html` 可运行；单文件 `prototype.html` 只有在不损害质量时才额外交付。

## 参考入口

- 输入与 Spec：`input-modes.md`、`prototype-contract.md`
- 参考复刻：`reference-decomposition.md`、`visual-review.md`
- 产品与视觉：`product-patterns.md`、`style-routing.md`、`design-quality.md`
- 交付与验收：`figma-modao-handoff.md`、`qa-gates.md`
