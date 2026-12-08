# 参考图拆解

按以下顺序观察，不要直接猜整页：

1. 画布尺寸、设备和视口。
2. 页面区域、导航和主内容比例。
3. 网格、对齐线、间距和信息密度；同时观察导航边界与主内容之间是否存在呼吸区。
4. 文本层级、长度和可读性。
5. 组件边界、重复模式和状态。
6. 颜色、字体、圆角、阴影和渐变。
7. 图标、图片、插画和可替换素材。
8. 可见的交互线索与未知状态。

参考复刻必须再做一次“几何锚点校准”：测量 Rail 宽度、Rail 内消息/创作/个人中心的纵向位置、二级侧栏宽度、主内容网格左右边缘、首行/次行卡片高度、记录区起点和关键按钮位置；额外计算 `main_left_gutter = main_content_left - sidebar_right`、`bottom_safe_area = viewport_height - bottom_utility_bottom`。将测量值除以参考图宽高得到比例，再映射到目标 CSS 视口。若设备缩放未知，保存原始像素和归一化比例，不能把图片像素直接当作 CSS px。

参考坐标不是审美的唯一裁决：当用户明确指出贴边、过密或裁切时，把调整记录为 `user-confirmed refinement`，保留未触碰的锚点，并在 `geometry-audit.json` 同时记录调整前事实、调整后实测和原因。不要为了机械贴图而牺牲可读性，也不要借“优化”之名随意漂移所有坐标。

为每条观察记录：

```yaml
property: "font_family"
value: "PingFang SC-like"
confidence: inferred
source: "reference-01"
```

复刻时先验证结构，再逐个组件，再替换图标和素材。低清或遮挡内容标为 `unknown`，不要把猜测传给后续阶段。
