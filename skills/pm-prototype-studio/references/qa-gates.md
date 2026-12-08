# QA Gate 与状态

## Review mode

- `fast`：自动运行并最终集中展示。
- `standard`：默认，只在会改变产品方向的歧义上暂停。
- `strict`：G1–G5 逐阶段人工确认。

## Manifest 状态

Figma：`not_requested`、`unavailable`、`capture_only`、`structured_passed`、`failed`。

墨刀：`not_requested`、`handoff_only`、`imported_unverified`、`imported_passed`、`failed`。

HTML：`not_started`、`failed`、`passed`、`passed_with_notes`。

主流程：`not_started`、`failed`、`passed`、`passed_with_notes`。

## 交付前清单

1. Spec 已通过 `validate-spec.py`；参考复刻的实际坐标必须由 `measure-geometry.mjs` 从 DOM 采集，`geometry-audit.json` 的合同视口与实测视口一致，并且 HTML SHA-256 仍匹配。
2. `dist/index.html` 在 HTML passed 时存在。
3. 主流程有固定依赖、可复现步骤、完整命令和原始 JSON；至少覆盖快速连续动作、异步回收后的状态恢复和组合状态。
4. reference/baseline/actual/diff 目录语义正确。
5. Figma 和墨刀状态与真实能力一致。
6. 失败、未知和未完成项写进 Manifest 与 Handoff。

## 必要的校验顺序

1. 先用 `validate-spec.py` 校验 SSOT；失败时不生成派生产物。
2. 再完成 G1/G2/G3，记录 HTML 结构、交互和视觉基线。
3. 确定性错误（构建失败、JS 报错、404、溢出、不可点击）单独修复，不占最多三轮 refinement。
4. 有 Playwright 时用 `capture-screens.mjs` 和 `verify-flows.mjs` 生成可复现证据，并用 `--out-json`/`--out` 保存实际 URL、浏览器路径、时间和逐步结果；没有时把能力标为 unavailable，不得写成通过。参考复刻还必须检查 Rail 三个导航锚点；官方 flow 的相对截图路径按 flow 文件目录解析。
   如果官方 flow 被浏览器权限、沙箱或会话中断打断，可用 in-app browser 逐步执行同一组步骤，逐项记录状态、反馈、恢复和控制台结果；此时 `primary_flow` 只能是 `passed_with_notes`，并在 `browser-smoke.json` 保留官方脚本的真实状态，不能把手工结果改写成 Playwright 自动通过。
5. 有 Pillow 时用 `compare-screens.py` 生成 `screenshots/diff/`；阈值由项目校准，不使用无依据的统一像素比例。
6. 最后用 `validate-handoff.py` 检查 Manifest 与文件状态一致。

对于带固定侧栏/Rail 的桌面原型，在 G3 前增加布局盒子断言：测量 Sidebar 右边缘与标题/主网格/下方列表左边缘的差值，确认它们共享同一 spacing token；测量最底部工具的下缘与视口下缘，确认安全区不小于 Spec；并断言外壳与固定导航高度不超过合同视口。先让断言在旧版本上失败，再修复到通过，避免只凭截图主观宣布完成。

Quality Gate 是证据检查点，不等于默认暂停。是否暂停由 `review_mode` 决定；但 strict 模式仍不能绕过确定性错误修复。

## Flow JSON 最小格式

`verify-flows.mjs` 接收一个 JSON 文件。`url` 可以是绝对地址；使用相对地址时必须同时传 `--base-url`。
定位优先使用 `test_id`、`label`、`placeholder` 或 `role + name`，避免依赖脆弱的 CSS 层级：

```json
{
  "url": "http://127.0.0.1:4173/",
  "viewport": {"width": 1440, "height": 900},
  "steps": [
    {"action": "click", "role": "button", "name": "新建任务"},
    {"action": "fill", "label": "输入消息", "value": "整理今天的重点"},
    {"action": "press", "label": "输入消息", "key": "Enter"},
    {"action": "expect_text", "text": "收到"},
    {"action": "screenshot", "path": "screenshots/actual/after-chat.png"}
  ]
}
```

步骤失败默认停止并返回非零状态；设置 `stop_on_failure: false` 可在需要时收集后续失败。

需要验证无障碍或状态语义时，可使用 `expect_attribute`，例如 `{"action":"expect_attribute","role":"button","name":"个人中心","attribute":"aria-current","value":"page"}`；断言属性不存在时将 `value` 设为 `null`。
异步竞态用 `{"action":"wait","ms":600}` 建立确定时间窗口，但优先断言状态而不是仅等待；Tab 组件还要验证 `aria-controls`、tabpanel 的 `aria-labelledby` 与左右方向键。

运行：

```bash
SKILL_DIR="<当前客户端已加载的 pm-prototype-studio 目录绝对路径>"
python3 "$SKILL_DIR/scripts/validate-handoff.py" <output> --json
```
