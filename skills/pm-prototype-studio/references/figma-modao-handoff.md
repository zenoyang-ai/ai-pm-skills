# Figma / 墨刀交付

## 推荐顺序

```text
HTML Final
→ Figma Code-to-Canvas / generate_figma_design
→ Capture Reference
→ 组件替换
→ Token / Style 绑定
→ Auto Layout 校正
→ 图层命名
→ G4 Editable Gate
→ Figma Final
→ 墨刀导入或 Handoff
```

Capture Reference 是视觉参考层，不等于结构化 Figma Final。

## Figma 检查

- 先搜索正确的设计系统 Library。
- 复用已有 Component、Variant、Variable 和 Style。
- 缺失组件可以创建 `local_new`，记录原因、来源和可复用范围。
- 文本保持 Text；图标尽量保持 Vector/SVG；图片保持 Image；重复结构使用 Component。
- 在副本或 Draft 中操作，不修改用户原件。

如果没有 Full seat 或写入能力，把 `figma_status` 标为 `unavailable` 或 `capture_only`，交付 HTML、Spec、截图和 `figma-handoff.md`。

即使没有写入能力，也要额外交付：

- `design-handoff.json`：视口、布局、Token、组件、文本和交互的机器可读映射。
- `figma-prompt.md`：可复制给 Figma AI / Code-to-Canvas 的生成指令。
- `modao-prompt.md`：可复制给墨刀 AI / 搭建助手的生成指令。
- `figma-import.svg`：固定 viewBox 的分层 SVG 回退稿。源结构校验只能证明它是目标工具可消费的候选中间格式；文本、矢量、渐变、分组和编辑能力以 Figma/墨刀真实导入抽检为准。它不携带 HTML 点击逻辑、响应式约束或完整组件语义，也不等于任何目标工具的可编辑门禁已经通过。

## Figma 受限时的第一性原理回退

交付链的最小充分条件是：有一个能看的 Executable Baseline、有一个可复用的结构化 SSOT、有一个下游工具可消费的可编辑中间格式。Figma MCP 受限时，`figma-import.svg` 承担中间格式角色；`figma_status` 仍按真实 API 结果写 `unavailable` 或 `capture_only`，不要用 SVG 的存在冒充远端文件已写入。

## 墨刀检查

按交付目的选择路线：

1. 需要保留可点击流程、组件结构和后续原型编辑：优先使用墨刀的 HTML 转原型能力，输入 `dist/index.html` 或可访问的预览 URL。
2. 已经有原生 Figma 文件且希望保留页面、图层、文本和基础样式：导出 `.fig` 后使用墨刀设计的「导入设计稿」。
3. 只需要高保真视觉底稿，或 HTML/.fig 路线不可用：将 `figma-import.svg` 导入墨刀设计。SVG 主要承担矢量视觉中间格式，不假定按钮交互、变量、Auto Layout 或组件 Variant 会自动建立。

真实导入后按路线抽检：

- HTML：页面尺寸、文本/组件拆分、主流程点击、Hover/Focus、滚动与响应式。
- `.fig`：页面层级、文字、矢量、基础样式、Auto Layout、组件和变量。
- SVG：viewBox/画板尺寸、文本是否仍可编辑、渐变/描边、语义分组、文字遮挡和图标位置；交互与组件需在墨刀中重建。

未执行真实导入时保持 `handoff_only`；已导入但未完成上述抽检时使用 `imported_unverified`；只有导入及相应路线检查完成后才能标记 `imported_passed`。
