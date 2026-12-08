# 视觉回归与截图

固定浏览器、版本、操作系统、字体、视口和动画状态。Playwright 截图基线只在相同环境中比较。

目录语义：

```text
screenshots/reference/  # 参考输入
screenshots/baseline/   # 人工批准的版本
screenshots/actual/     # 当前构建
screenshots/diff/       # 差异图和统计
```

参考复刻比较 `reference` 与 `actual`；回归比较 `baseline` 与 `actual`。纯需求项目可以没有 reference；不要伪造 expected screenshot。
参考图和 actual 尺寸不一致时，先比较几何锚点的归一化比例，并在 `geometry-audit.json` 记录映射；不要为了得到一个可比的 `diff_ratio` 而无说明地拉伸图片。

视觉差异是证据，不是自动设计裁决。差异下降但产品逻辑变坏时，以产品门禁为准。
`compare-screens.py` 输出的 `diff_ratio` 仅代表 `pixel_difference`，不是视觉还原分数，也不能单独证明高保真通过。

当输出包含 `figma-import.svg` 时，先用 SVG 渲染器生成同一逻辑视口的 PNG，检查是否出现分组坐标错位、文字遮挡或记录区重叠，再把 SVG 交给下游导入。SVG 的结构校验通过不等于视觉校验通过。

自动 refinement 最多三轮。确定性 Bug 修复不占轮次；连续一轮无实质改善时输出差异报告并暂停。
