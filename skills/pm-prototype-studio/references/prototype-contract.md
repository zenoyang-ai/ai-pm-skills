# Prototype Spec 契约

`prototype-spec.yaml` 是唯一 SSOT，记录产品与设计决策，不记录完整 CSS 实现。

最小结构：

```yaml
spec_version: "0.1.0"
project:
  name: "Example"
  platform: web
  viewport: {width: 1440, height: 900}
  primary_user: "Product manager"
  primary_task: "Review the main flow"
review_mode: {type: standard}
screens:
  - id: home
    purpose: "Overview"
    states: [default]
    components: [sidebar]
    entry: true
    exit: true
flow: {primary_path: [home]}
design: {tokens: {}, typography: {}, spacing: {}}
components:
  - id: sidebar
    provenance: local_new
    reason: "No supplied library component"
references: []
acceptance:
  required_states: [default]
  required_interactions: []
  primary_path: [home]
```

状态只在业务逻辑需要时声明，例如设置页可以是 `default/saving/saved/error`，数据表可以是 `loading/empty/loaded/error`。

重要决策在 Figma 中修改后，先回写 Spec，再重建派生产物。用 `spec_version`、构建哈希和 Manifest 绑定版本。

## Starter 与交付包

需要一个无构建依赖的起点时，复制 `assets/prototype-starter/index.html` 和
`assets/prototype-starter/prototype-spec.example.yaml` 到项目的 `source/`，再按项目 Spec 替换内容。
Starter 只演示结构、Token、可访问焦点和一个状态转移，不代表任何真实业务结果。

标准输出目录如下：

```text
prototype-output/
├── manifest.json
├── prototype-spec.yaml
├── screen-map.md
├── decision-log.md
├── source/
├── dist/index.html
├── prototype.html
├── package.json
├── package-lock.json
├── flow.json
├── browser-smoke.json
├── test-results/
├── screenshots/reference/
├── screenshots/baseline/
├── screenshots/actual/
├── screenshots/diff/
├── test-report.html
├── figma-handoff.md
└── modao-checklist.md
```

`prototype.html` 可以作为便携预览，但 `dist/index.html` 才是 HTML passed 的校验入口。
截图目录分别表示外部参考、G1/G2 基线、当前实际结果和差异图，不能混用。
主流程只有在依赖锁、完整复跑命令和原始 JSON 结果都随包交付时才能标为 `passed`；Manifest 至少保存 Spec 与 HTML 的 SHA-256，避免旧报告继续为新页面背书。
