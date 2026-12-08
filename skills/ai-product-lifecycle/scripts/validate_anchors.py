#!/usr/bin/env python3
"""锚点红线校验（v2）：所有连线端点必须落在 边中点 / 菱形顶点 / 事件圆周 上，严禁角落或任意点。

连线识别放宽为三路并集（修复对 v2/v2.1 类名体系 l-* 的盲检）：
  1. class 命中 v3 系（cg/cb/co/cgn/erd/otd/dta）或 v2 系（l-* 前缀）；
  2. path 带 marker-end 属性（箭头线必是连线）；
  3. path 的 d 含 >=2 个 M/L 点且起止点落在任一已知节点几何锚点 ±3px 内。
图例区按"图例"文本 y 动态排除（无图例则全检查），不依赖特定画布高度。
"""
import re, sys

PATH = sys.argv[1]
src = open(PATH, encoding="utf-8").read()
TOL = 3.0

LEGACY_LINE_CLASSES = re.compile(r"^(?:cg|cb|co|cgn|erd|otd|dta)$")
V2_LINE_CLASSES = re.compile(r"^l-[A-Za-z0-9_-]+$")


def _cards_from(src):
    cards = []
    filtered = list(re.finditer(
        r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"[^>]*filter="url\(#cs\)"', src))
    if filtered:  # v3 系：filter 标记的卡片
        for m in filtered:
            x, y, w, h = map(float, m.groups())
            if 38 <= h <= 1500:
                cards.append((x, y, w, h))
    else:         # 无 filter 系：按尺寸回退（排除窄条与背景大块）
        for m in re.finditer(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', src):
            x, y, w, h = map(float, m.groups())
            if 38 <= h <= 200 and 100 <= w <= 340:
                cards.append((x, y, w, h))
    return cards


cards = _cards_from(src)
diamonds = []
for m in re.finditer(r'<polygon points="([^"]+)"', src):
    pts = [tuple(map(float, p.split(','))) for p in m.group(1).split()]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    if len(pts) == 4 and max(xs) - min(xs) > 60:
        diamonds.append((sum(xs) / 4, sum(ys) / 4, pts))
events = []
for m in re.finditer(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="1[13]"', src):
    events.append((float(m.group(1)), float(m.group(2)), 13 if 'r="13"' in m.group(0) else 11))


def anchor_ok(px, py):
    for x, y, w, h in cards:
        if abs(px - (x + w / 2)) <= TOL and (abs(py - y) <= TOL or abs(py - (y + h)) <= TOL):
            return "top/bottom-mid"
        if abs(py - (y + h / 2)) <= TOL and (abs(px - x) <= TOL or abs(px - (x + w)) <= TOL):
            return "left/right-mid"
    for cx, cy, pts in diamonds:
        for vx, vy in pts:
            if abs(px - vx) <= TOL and abs(py - vy) <= TOL:
                return "diamond-vertex"
    for cx, cy, r in events:
        if abs(((px - cx) ** 2 + (py - cy) ** 2) ** 0.5 - r) <= TOL + 2:
            return "event-circle"
    return None


def _first_legend_y(src):
    """'图例' 文本 y（类 lg 的图例标题）；无返回 None —— 动态排除图例区"""
    for m in re.finditer(r'<text\b[^>]*y="([\d.]+)"[^>]*>([^<]*)</text>', src):
        if '图例' in m.group(2):
            return float(m.group(1))
    return None


def _line_points(d):
    return re.findall(r'[ML]\s*([\d.]+)\s+([\d.]+)', d)


legend_y = _first_legend_y(src)
problems = []
checked = 0
for m in re.finditer(r'<path\b([^>]*)>', src):
    tag = m.group(1)
    dm = re.search(r'd="([^"]+)"', tag)
    if not dm:
        continue
    d = dm.group(1)
    if d.strip().endswith('z') or d.strip().endswith('Z'):  # 闭合图形（箭头/图标），非连线
        continue
    pts = _line_points(d)
    if len(pts) < 2:
        continue
    cls_m = re.search(r'class="([^"]+)"', tag)
    cls = cls_m.group(1) if cls_m else ''
    has_arrow = 'marker-end' in tag
    x0, y0 = map(float, pts[0])
    xn, yn = map(float, pts[-1])
    if legend_y is not None and y0 > legend_y and yn > legend_y:
        continue  # 图例区示意线
    is_line = bool(
        LEGACY_LINE_CLASSES.match(cls) or V2_LINE_CLASSES.match(cls)
        or has_arrow
        or (len(pts) >= 2 and anchor_ok(x0, y0) is not None and anchor_ok(xn, yn) is not None)
    )
    if not is_line:
        continue
    checked += 1
    for (px, py), side in (((x0, y0), "起点"), ((xn, yn), "终点")):
        if not anchor_ok(px, py):
            problems.append(f"{cls or '(nolabel)'} {side} ({px:.0f},{py:.0f}) 非法锚点（非边中点/菱形顶点/事件圆） d={d[:44]}")
    # 曼哈顿正交折线检查：禁止任何斜线段（每段必须水平或垂直）
    for i in range(len(pts) - 1):
        x_a, y_a = map(float, pts[i])
        x_b, y_b = map(float, pts[i + 1])
        if abs(x_a - x_b) > 1.5 and abs(y_a - y_b) > 1.5:
            problems.append(f"{cls or '(nolabel)'} 非正交斜线段: ({x_a:.0f},{y_a:.0f})->({x_b:.0f},{y_b:.0f}) 违背曼哈顿正交折线原则")

if problems:
    print(f"FAILED: {len(problems)} 处连线违规（共检查 {checked} 条连线）")
    for p in problems:
        print(" -", p)
    sys.exit(1)
print(f"PASS: {checked} 条连线全部正交折线且端点全在 边中点/菱形顶点/事件圆 上，零角落接线、零斜线")